"""wait_for and --detach on real processes, locks, logs and recorded agy task records.

fixtures/agy-tasks holds excerpts of real agy runs, projected to the fields wait_for reads:
- brain/036a2ec7-.../.system_generated/tasks/task-153.log and task-167.log: the stdout agy kept
  for two background bs-cargo runs of 2026-12-16 (exit 0 and exit 101). The logs carry no
  completion marker or exit code.
- brain/036a2ec7-.../.system_generated/logs/transcript_full.jsonl: the two transcript steps for
  task-153 (step 153 "Tool is running as a background task", step 155 the SYSTEM_MESSAGE
  "sender=.../task-153 ... finished with result: ... Command exited with code 0.").
- messages/036a2ec7-.../: the message files agy wrote when task-153 and task-167 finished.
- messages/2a696ebb-.../: a "Background command is still running after 300s" notice and the
  later "finished with result" message whose output agy truncated (exit code in the preview).
- messages/1e62c827-.../: a "was canceled with result" message.
"""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import bs_cargo, bs_lock, check_suite, pre_push_report, wait_for
from ._common import Run, done
from ._jobs import find_by_pid, write_job
from .wait import DEFAULT_TIMEOUT_S, BadInput, parse_duration

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures" / "agy-tasks"
WRAPPER = HERE / "bin" / "wait-for"
ROOT = HERE.parents[1]
CONV = "036a2ec7-8149-49cc-93cc-6265268fbf66"
HOLD = ("import fcntl, sys\nf = open(sys.argv[1], 'ab')\nfcntl.flock(f, fcntl.LOCK_EX)\n"
        "print('held', flush=True)\nsys.stdin.read()\n")


class WaitBase(unittest.TestCase):
    """Temp ledger, job and log dirs, and helpers shared by the test classes below."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.ledger = self.root / "usage.jsonl"
        env = dict(BS_USAGE_LOG=str(self.ledger), BS_CHORES_JOB_DIR=str(self.root / "jobs"),
                   BS_CHORES_LOG_DIR=str(self.root / "logs"), BS_JOB_ID="wait-test", BS_JOB_AGENT="test")
        saved = {k: os.environ.get(k) for k in (*env, "BS_LOCK_WAIT_S", "BS_HEAVY_LOCK_FD", "BS_HEAVY_LOCK_ID")}
        self.addCleanup(self.restore, saved)
        os.environ.update(env)
        for key in ("BS_LOCK_WAIT_S", "BS_HEAVY_LOCK_FD", "BS_HEAVY_LOCK_ID"):
            os.environ.pop(key, None)
        self.lock = self.root / "heavy.lock"

    @staticmethod
    def restore(saved):
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def hold(self, path=None):
        holder = subprocess.Popen([sys.executable, "-c", HOLD, str(path or self.lock)], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True)

        def stop():
            # Not communicate(): before 3.13 it flushes stdin and raises ValueError when a test has
            # already closed it to release the lock (CI runs 3.12). Closing twice is a no-op.
            if holder.poll() is None:
                holder.kill()
            holder.wait()
            holder.stdin.close()
            holder.stdout.close()
        self.addCleanup(stop)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        return holder

    def rows(self):
        return [json.loads(line) for line in self.ledger.read_text().splitlines()] if self.ledger.exists() else []

    def cli(self, *args, timeout=60):
        return subprocess.run([sys.executable, "-B", str(WRAPPER), *args], capture_output=True, text=True,
                              timeout=timeout)

    def wait_job_files(self, handle):
        return sorted(p.name for p in (self.root / "jobs").iterdir() if p.name.startswith(handle))

    def stale_job(self, handle, pid, *, started, code=0, child=None):
        """The files an earlier detached run left behind (job files are never pruned): after a reboot
        or pid wraparound its pid can belong to another process."""
        jobs = self.root / "jobs"
        jobs.mkdir(exist_ok=True)
        out = jobs / f"{handle}.out"
        out.write_text(json.dumps(dict(ok=code == 0, summary=f"old run | exit {code}")) + "\n")
        write_job(dict(id=handle, kind="detach", module="scripts.chores.locking", args=[], argv=[], cwd=str(self.root),
                       pid=pid, log_path=str(self.root / f"{handle}.log"), start_offset=0, lock_path=None,
                       started=started, out_path=str(out)))
        if child is not None:
            (jobs / f"{handle}.pid").write_text(str(child))
        if code is not None:
            (jobs / f"{handle}.exit").write_text(str(code))

    def brain(self, conv=CONV):
        dst = self.root / "brain"
        if not dst.exists():
            shutil.copytree(FIXTURES / "brain", dst)
        generated = dst / conv / ".system_generated"
        (generated / "messages").mkdir(parents=True, exist_ok=True)
        (generated / "tasks").mkdir(parents=True, exist_ok=True)
        return generated

    def deliver(self, conv, name, delay=0.0):
        target = self.root / "brain" / conv / ".system_generated" / "messages" / name

        def move():
            time.sleep(delay)
            tmp = target.with_suffix(".part")
            shutil.copyfile(FIXTURES / "messages" / conv / name, tmp)
            os.replace(tmp, target)
        if delay:
            threading.Thread(target=move).start()
        else:
            move()


class PortableWaitTests(WaitBase):
    """Run on Windows CI too: agy task records and file:// URLs, pids (OpenProcess there), durations."""

    def test_pid_exit_including_unreaped_child(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.8)"])
        self.addCleanup(child.wait)
        result = wait_for(pid=child.pid, timeout_s=20)  # The child stays a zombie: we never reap it here.
        self.assertTrue(result["ok"], result)
        self.assertRegex(result["summary"], rf"^DONE pass \| pid {child.pid} exited \| exit n/a \| waited ")
        self.assertEqual(result["counts"]["target_exit"], -1)

    def test_pid_running_times_out_without_signalling(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(lambda: (child.kill(), child.wait()))
        result = wait_for(pid=child.pid, timeout_s=0.3)
        self.assertEqual(result["counts"]["code"], 75, result)
        self.assertIn(f"| pid {child.pid} running", result["summary"])
        self.assertIsNone(child.poll())

    def test_task_log_waits_for_agy_finished_message(self):
        generated = self.brain()
        transcript = generated / "logs" / "transcript_full.jsonl"
        transcript.write_text(transcript.read_text().splitlines()[0] + "\n")  # Only "running as a background task".
        task_log = generated / "tasks" / "task-153.log"
        waiting = wait_for(task_log=task_log, timeout_s=0.3)
        self.assertEqual(waiting["counts"]["code"], 75, waiting)
        self.assertIn(f"agy task {CONV}/task-153 running", waiting["summary"])
        handle = waiting["summary"].split(" | ")[1].split()[1]
        self.deliver(CONV, "d983d531-e8b4-4031-9705-8bbc8c53efe0.json", delay=0.5)
        result = wait_for(job=handle, timeout_s=20)
        self.assertTrue(result["ok"], result)
        self.assertRegex(result["summary"], rf"^DONE pass \| agy task {CONV}/task-153 \| exit 0 \| waited \S+")
        self.assertEqual(result["key_lines"][0], "summary: cargo-test | exit 0")
        self.assertTrue(result["key_lines"][1].startswith("from: message "), result)
        self.assertEqual(result["counts"]["target_exit"], 0)

    def test_task_log_file_url_failure_and_transcript_fallback(self):
        generated = self.brain()
        self.deliver(CONV, "afbd37ad-dd80-4d18-a235-f35c6f4724ee.json")
        url = (generated / "tasks" / "task-167.log").as_uri()  # file:///C:/... on Windows
        failed = wait_for(task_log=url, timeout_s=5, tail=1)
        self.assertEqual(failed["counts"]["code"], 1, failed)
        self.assertTrue(failed["summary"].startswith(f"DONE fail | agy task {CONV}/task-167 | exit 101 | waited "))
        self.assertEqual(failed["counts"]["target_exit"], 101)
        self.assertEqual(failed["key_lines"][0], "summary: run failed | cargo-test | exit 101")
        self.assertEqual(failed["key_lines"][-1], f"log: {generated / 'tasks' / 'task-167.log'}")
        # task-153 has no message file here, only the delivered SYSTEM_MESSAGE in the transcript.
        fallback = wait_for(task_log=generated / "tasks" / "task-153.log", timeout_s=5)
        self.assertTrue(fallback["ok"], fallback)
        self.assertIn("from: transcript ", fallback["key_lines"][1])
        self.assertTrue(fallback["key_lines"][1].endswith("step 155"), fallback)

    def test_task_log_file_url_is_decoded(self):
        # agy prints file:// URLs; a percent-encoded space (as Path.as_uri writes it) must decode.
        spaced = self.root / "home dir" / "brain"
        shutil.copytree(FIXTURES / "brain", spaced)
        generated = spaced / CONV / ".system_generated"
        (generated / "messages").mkdir(exist_ok=True)
        shutil.copyfile(FIXTURES / "messages" / CONV / "afbd37ad-dd80-4d18-a235-f35c6f4724ee.json",
                        generated / "messages" / "afbd37ad-dd80-4d18-a235-f35c6f4724ee.json")
        task_log = generated / "tasks" / "task-167.log"
        for url in (task_log.as_uri(), "file://localhost" + task_log.as_uri()[len("file://"):]):
            self.assertIn("%20", url)
            failed = wait_for(task_log=url, timeout_s=5, tail=1)
            self.assertEqual(failed["counts"]["code"], 1, failed)
            self.assertEqual(failed["key_lines"][-1], f"log: {task_log}")

    def test_task_log_still_running_notice_then_truncated_finish(self):
        conv = "2a696ebb-206b-4b89-b4bc-94dbf087c372"
        generated = self.brain(conv)
        task_log = generated / "tasks" / "task-61.log"
        self.deliver(conv, "6155c6c0-f1d6-4f1c-b6f0-d1e867822e0b.json")
        # Once delivered, the same notice also reaches the transcript (same shape as the task-153
        # SYSTEM_MESSAGE step). It is one notice, not two.
        notice = json.loads((FIXTURES / "messages" / conv / "6155c6c0-f1d6-4f1c-b6f0-d1e867822e0b.json").read_text())
        (generated / "logs").mkdir(exist_ok=True)
        (generated / "logs" / "transcript_full.jsonl").write_text(json.dumps(dict(
            step_index=70, source="SYSTEM", type="SYSTEM_MESSAGE", status="DONE",
            content=("<SYSTEM_MESSAGE>\n[Message] timestamp=" + notice["timestamp"] + " sender=" + notice["sender"]
                     + " priority=" + notice["priority"] + " content=" + notice["content"]))) + "\n")
        waiting = wait_for(task_log=task_log, timeout_s=0.3)
        self.assertEqual(waiting["counts"]["code"], 75, waiting)
        self.assertIn(f"agy task {conv}/task-61 running (1 still-running notices)", waiting["summary"])
        self.deliver(conv, "2e734a10-87c5-4f9f-afa6-2ec9dcf596e7.json")
        result = wait_for(task_log=task_log, timeout_s=5)
        self.assertTrue(result["ok"], result)
        self.assertIn(f"agy task {conv}/task-61 | exit 0", result["summary"])

    def test_task_log_canceled_is_a_failure(self):
        conv = "1e62c827-ca2c-423f-bda1-fda736715999"
        generated = self.brain(conv)
        self.deliver(conv, "1e8b12e1-f322-41f3-9afd-b80f9a0f0aaa.json")
        result = wait_for(task_log=generated / "tasks" / "task-122.log", timeout_s=5)
        self.assertEqual(result["counts"]["code"], 1, result)
        self.assertIn(f"agy task {conv}/task-122 canceled | exit n/a", result["summary"])

    def test_task_log_rejects_other_paths(self):
        result = wait_for(task_log=self.root / "task-1.log")
        self.assertEqual(result["counts"]["code"], 125)
        self.assertTrue(result["summary"].startswith("ERROR | "), result)

    def test_parse_duration(self):
        self.assertEqual(parse_duration("13m"), 780)
        self.assertEqual(parse_duration("780"), 780)
        self.assertEqual(parse_duration("780s"), 780)
        self.assertEqual(parse_duration("1m30s"), 90)
        self.assertEqual(parse_duration("1h"), 3600)
        self.assertEqual(parse_duration(2.5), 2.5)
        self.assertIsNone(parse_duration(None))
        for bad in ("", "13x", "m", "0", "-5", "1m30", "inf"):
            with self.subTest(bad=bad):
                with self.assertRaises(BadInput):
                    parse_duration(bad)


@unittest.skipUnless(os.name == "posix", "flock and process-group checks are POSIX; Windows paths are noted in wait.py")
class WaitTests(WaitBase):
    # Lock ------------------------------------------------------------------------------------------

    def test_lock_waits_reports_holder_and_resumes_handle_without_holding(self):
        holder = self.hold()
        start = time.monotonic()
        result = wait_for(lock=self.lock, timeout_s=0.6)
        self.assertGreaterEqual(time.monotonic() - start, 0.6)
        self.assertFalse(result["ok"])
        self.assertEqual(result["counts"]["code"], 75)
        line = result["summary"]
        self.assertTrue(line.startswith("WAITING | handle wait-"), line)
        self.assertIn(f"lock held by pid {holder.pid} (", line)
        self.assertRegex(line, r"\| waited \d+(\.\d)?s \| timeout 0\.6s$")
        handle = line.split(" | ")[1].split()[1]
        self.assertEqual(result["key_lines"], [f'resume: wait_for(job="{handle}") | wait-for --job {handle}'])
        saved = json.loads((self.root / "jobs" / f"{handle}.json").read_text())
        self.assertEqual(saved["target"], {"lock": str(self.lock)})
        # The probe never holds the lock: the holder still owns it exclusively and nobody else does.
        self.assertIsNone(holder.poll())

        release = threading.Timer(0.8, holder.stdin.close)
        release.start()
        self.addCleanup(release.join)  # Runs before the holder's cleanup, so the two never overlap.
        resumed = wait_for(job=handle, timeout_s=20)
        self.assertTrue(resumed["ok"], resumed)
        self.assertRegex(resumed["summary"], rf"^DONE pass \| lock {self.lock} free \| waited \S+ \| total \S+$")
        self.assertGreaterEqual(resumed["counts"]["total_s"], 1)
        self.assertTrue(json.loads((self.root / "jobs" / f"{handle}.json").read_text())["done"])
        # Rows: one per call, chore_type wait_for with wait_s.
        rows = self.rows()
        self.assertEqual([r["chore_type"] for r in rows], ["wait_for", "wait_for"])
        self.assertEqual([r["result"] for r in rows], ["waiting", "pass"])
        self.assertEqual([r["exit_code"] for r in rows], [75, 0])
        self.assertGreaterEqual(rows[0]["wait_s"], 0.6)
        self.assertEqual(rows[1]["wait_target"], "lock")
        self.assertEqual(rows[1]["job_id"], "wait-test")

    def test_missing_lock_file_is_free_and_never_created(self):
        missing = self.root / "nothing" / "heavy.lock"
        result = wait_for(lock=missing)
        self.assertTrue(result["ok"])
        self.assertEqual(result["summary"], f"DONE pass | lock {missing} free (no lock file) | waited 0s")
        self.assertFalse(missing.exists())
        self.assertFalse(missing.parent.exists())

    def test_free_lock_file_is_left_in_place(self):
        self.lock.write_text("")
        result = wait_for(lock=self.lock)
        self.assertTrue(result["ok"])
        self.assertTrue(self.lock.exists())
        # A real exclusive lock still works right after the probe.
        holder = self.hold()
        self.assertIsNone(holder.poll())

    # Pid -------------------------------------------------------------------------------------------

    def test_pid_timeout_names_command_and_never_signals(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(lambda: (child.kill(), child.wait()))
        result = wait_for(pid=child.pid, timeout_s=0.3)
        self.assertEqual(result["counts"]["code"], 75)
        self.assertIn(f"pid {child.pid} running ({sys.executable} -c import time; time.sleep(30))", result["summary"])
        self.assertIsNone(child.poll())

    def test_pid_reused_by_live_process_never_maps_to_finished_job(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(lambda: (child.kill(), child.wait()))
        # An old finished job named this pid as its supervisor, another as its chore process.
        self.stale_job("lock-0ld1", child.pid, started=time.time() - 86400)
        self.stale_job("lock-0ld2", 1, started=time.time() - 3600, code=3, child=child.pid)
        self.assertIsNone(find_by_pid(child.pid, alive=True))
        result = wait_for(pid=child.pid, timeout_s=0.3)
        self.assertEqual(result["counts"]["code"], 75, result)
        self.assertIn(f"pid {child.pid} running (", result["summary"])
        self.assertIsNone(child.poll())
        # Once that pid is gone, the newest job that named it reports its real exit code.
        child.kill()
        child.wait()
        self.assertEqual(find_by_pid(child.pid, alive=False)["id"], "lock-0ld2")
        gone = wait_for(pid=child.pid, timeout_s=5)
        self.assertRegex(gone["summary"], r"^DONE fail \| job lock-0ld2 \| exit 3 \| ")

    def test_pid_prefers_the_active_job_over_older_finished_ones(self):
        started = bs_lock("t", [sys.executable, "-c", "import time; time.sleep(1.5)"], lock_path=self.lock,
                          detach=True)
        handle = started["summary"].split(" | ")[1].split()[1]
        pid = started["counts"]["pid"]
        # Older finished jobs that once had the same supervisor pid, one dated in the future so
        # that order alone would pick it: the live supervisor's argv names its own handle.
        self.stale_job("lock-0ld3", pid, started=time.time() - 86400, code=0)
        self.stale_job("lock-0ld4", pid, started=time.time() + 86400, code=0)
        self.assertEqual(find_by_pid(pid, alive=True)["id"], handle)
        result = wait_for(pid=pid, timeout_s=30)
        self.assertTrue(result["ok"], result)
        self.assertRegex(result["summary"], rf"^DONE pass \| job {handle} \| exit 0 \| ")
        # Without a live process, an active job (no exit file) still comes before finished ones,
        # and the newest finished job before older ones.
        self.stale_job("lock-0ld5", 2, started=time.time() - 7200, code=None)
        self.stale_job("lock-0ld6", 2, started=time.time() - 60, code=1)
        self.stale_job("lock-0ld7", 2, started=time.time() - 30, code=0)
        self.assertEqual(find_by_pid(2, alive=False)["id"], "lock-0ld5")
        (self.root / "jobs" / "lock-0ld5.exit").write_text("0")
        self.assertEqual(find_by_pid(2, alive=False)["id"], "lock-0ld7")

    # Log marker ------------------------------------------------------------------------------------

    def test_log_marker_ignores_old_lines_and_reads_new_ones(self):
        log = self.root / "checks.log"
        log.write_text("[fmt] exit 0 in 1s\n[done] 1/1 checks passed\n")

        def append():
            time.sleep(0.4)
            with log.open("a") as f:
                f.write("[rust] exit 0 in 2s\n[done] 5/5")  # Partial line: not matched yet.
                f.flush()
                time.sleep(0.6)
                f.write(" checks passed\n")
        thread = threading.Thread(target=append)
        thread.start()
        result = wait_for(log=log, marker=r"^\[done\] ", timeout_s=20)
        thread.join()
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["summary"].startswith(f"DONE pass | marker matched in {log} | waited "))
        self.assertEqual(result["key_lines"], ["match: [done] 5/5 checks passed"])

    def test_log_marker_failed_summary_and_truncation(self):
        log = self.root / "checks.log"
        log.write_text("x" * 200 + "\n")
        result = wait_for(log=log, marker=r"^\[done\] ", timeout_s=0.2)
        self.assertEqual(result["counts"]["code"], 75)
        handle = result["summary"].split(" | ")[1].split()[1]
        self.assertEqual(json.loads((self.root / "jobs" / f"{handle}.json").read_text())["target"]["since"], 201)
        # Truncated and rewritten: matching starts over from 0.
        log.write_text("[clippy] exit 101 in 3s\nerror: unused import\n[done] clippy failed | 1/2 checks passed\n")
        failed = wait_for(job=handle, timeout_s=5, tail=2)
        self.assertEqual(failed["counts"]["code"], 1, failed)
        self.assertTrue(failed["summary"].startswith(f"DONE fail | marker matched in {log}"), failed)
        self.assertEqual(failed["key_lines"], ["match: [done] clippy failed | 1/2 checks passed",
                                               "[clippy] exit 101 in 3s", "error: unused import", f"log: {log}"])

    # Detached jobs ---------------------------------------------------------------------------------

    def test_detached_bs_lock_resumes_without_restarting_and_reports_failure(self):
        count = self.root / "runs.txt"
        script = (f"import time; open({str(count)!r}, 'a').write('run\\n'); time.sleep(1.5); "
                  "print('compile error: boom', flush=True); raise SystemExit(3)")
        started = bs_lock("t", [sys.executable, "-c", script], lock_path=self.lock, detach=True)
        self.assertTrue(started["ok"], started)
        handle = started["summary"].split(" | ")[1].split()[1]
        log = Path(started["log_path"])
        self.assertEqual(started["summary"], f"DETACHED | handle {handle} | log {log}")
        self.assertTrue(handle.startswith("lock-"))
        self.assertEqual(started["key_lines"][1], f'resume: wait_for(job="{handle}") | wait-for --job {handle}')
        job = json.loads((self.root / "jobs" / f"{handle}.json").read_text())
        self.assertEqual(job["pid"], started["counts"]["pid"])
        self.assertEqual(job["lock_path"], str(self.lock))

        first = wait_for(job=handle, timeout_s=0.3)
        self.assertEqual(first["counts"]["code"], 75)
        self.assertTrue(first["summary"].startswith(f"WAITING | handle {handle} | job running pid "), first)
        second = wait_for(job=handle, timeout_s=0.3)
        self.assertEqual(second["counts"]["code"], 75)
        self.assertEqual(json.loads((self.root / "jobs" / f"{handle}.json").read_text())["pid"], job["pid"])
        final = wait_for(job=handle, timeout_s=30, tail=5)
        self.assertEqual(final["counts"]["code"], 1, final)
        self.assertEqual(final["counts"]["target_exit"], 3)
        self.assertRegex(final["summary"],
                         rf"^DONE fail \| job {handle} \| exit 3 \| waited \S+ \| total \S+ \| lock wait 0s hold [12]s$")
        self.assertEqual(final["key_lines"][0], "summary: locked failed | t | exit 3")
        self.assertIn("compile error: boom", final["key_lines"])
        self.assertEqual(final["key_lines"][-1], f"log: {log}")
        self.assertEqual(final["log_path"], str(log))
        self.assertEqual(count.read_text(), "run\n")  # Ran once across three waits.
        self.assertTrue(log.read_text().rstrip().endswith("[done] locked failed | t | exit 3"))
        # Waiting again on a finished job just reports it.
        again = wait_for(job=handle)
        self.assertEqual(again["counts"]["code"], 1)
        self.assertEqual(count.read_text(), "run\n")
        self.assertEqual(self.wait_job_files(handle), [f"{handle}.exit", f"{handle}.json", f"{handle}.out",
                                                       f"{handle}.pid"])

    def test_detached_bs_cargo_keeps_cwd_and_pid_target_uses_exit_file(self):
        project = self.root / "crate"
        project.mkdir()
        (project / "Cargo.toml").write_text('[package]\nname = "waitprobe"\nversion = "0.1.0"\nedition = "2021"\n')
        (project / "src").mkdir()
        (project / "src" / "lib.rs").write_text("pub fn one() -> u32 { 1 }\n")
        os.environ["CARGO_TARGET_DIR"] = str(self.root / "target")
        self.addCleanup(os.environ.pop, "CARGO_TARGET_DIR", None)
        cwd = os.getcwd()
        os.chdir(project)
        self.addCleanup(os.chdir, cwd)
        started = bs_cargo("check", ["--offline"], lock_path=self.lock, detach=True)
        handle = started["summary"].split(" | ")[1].split()[1]
        self.assertTrue(handle.startswith("cargo-"), started)
        job = json.loads((self.root / "jobs" / f"{handle}.json").read_text())
        self.assertEqual(job["cwd"], str(project))
        result = wait_for(pid=job["pid"], timeout_s=300)
        self.assertTrue(result["ok"], result)
        self.assertRegex(result["summary"], rf"^DONE pass \| job {handle} \| exit 0 \| waited \S+.* \| lock wait 0s hold \d+s$")
        self.assertEqual(result["key_lines"], ["summary: cargo-check | exit 0"])

    def test_detached_check_suite_light_logs_done_line(self):
        repo = self.root / "repo"
        repo.mkdir()
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        (repo / "notes.md").write_text("x\n")
        subprocess.run([*git, "add", "."], cwd=repo, check=True)
        subprocess.run([*git, "commit", "-qm", "init"], cwd=repo, check=True)
        started = check_suite(repo, light=True, base="HEAD", lock=False, detach=True)
        handle = started["summary"].split(" | ")[1].split()[1]
        self.assertTrue(handle.startswith("chk-"), started)
        log = Path(started["log_path"])
        result = wait_for(job=handle, timeout_s=120, tail=3)
        # cargo fmt --check fails outside a Cargo package (or cargo is missing): a real failed run.
        self.assertEqual(result["counts"]["code"], 1, result)
        self.assertRegex(result["summary"], rf"^DONE fail \| job {handle} \| exit 1 \| waited \S+.* \| lock n/a$")
        self.assertTrue(result["key_lines"][0].startswith("summary: fmt failed | 0/1 checks passed"), result)
        text = log.read_text()
        self.assertIn("light: fmt (base HEAD)", text)
        self.assertEqual(text.rstrip().splitlines()[-1], "[done] fmt failed | 0/1 checks passed")
        # A synchronous run writes the same marker, so wait_for(log=..., marker=...) can follow it.
        sync = check_suite(repo, light=True, base="HEAD", lock=False, log_dir=self.root / "logs")
        self.assertEqual(Path(sync["log_path"]).read_text().rstrip().splitlines()[-1], f"[done] {sync['summary']}")

    def test_pre_push_report_detach_handle_prefix(self):
        started = pre_push_report(self.root / "not-a-repo", lock=False, stop_on_failure=True, detach=True)
        handle = started["summary"].split(" | ")[1].split()[1]
        self.assertTrue(handle.startswith("pre-"), started)
        result = wait_for(job=handle, timeout_s=60)
        self.assertEqual(result["counts"]["code"], 1, result)
        self.assertTrue(Path(started["log_path"]).read_text().rstrip().endswith("[done] status failed | Git status"))

    def test_detached_run_survives_caller_and_its_process_group(self):
        marker = self.root / "finished.txt"
        script = f"import time; time.sleep(1.5); open({str(marker)!r}, 'w').write('ok')"
        caller = ("import sys; sys.path.insert(0, sys.argv[1]); from scripts.chores import bs_lock; "
                  "r = bs_lock('t', [sys.executable, '-c', sys.argv[2]], lock_path=sys.argv[3], detach=True); "
                  "print(r['summary'], flush=True); import time; time.sleep(30)")
        proc = subprocess.Popen([sys.executable, "-B", "-c", caller, str(ROOT), script, str(self.lock)],
                                stdout=subprocess.PIPE, text=True, start_new_session=True)
        line = proc.stdout.readline().strip()
        os.killpg(proc.pid, signal.SIGKILL)  # The agent's shell and everything in its group go away.
        proc.wait()
        proc.stdout.close()
        handle = line.split(" | ")[1].split()[1]
        result = wait_for(job=handle, timeout_s=30)
        self.assertTrue(result["ok"], result)
        self.assertEqual(marker.read_text(), "ok")

    def test_cli_detach_prints_handle_lines_not_json(self):
        proc = subprocess.run([sys.executable, "-B", str(HERE / "bin" / "bs-lock"), "--lock-path", str(self.lock),
                               "--detach", "t", "--", sys.executable, "-c", "print('hi')"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        first, second = proc.stdout.splitlines()
        self.assertRegex(first, r"^DETACHED \| handle lock-[0-9a-f]{4,} \| log /")
        handle = first.split(" | ")[1].split()[1]
        self.assertEqual(second, f'resume: wait_for(job="{handle}") | wait-for --job {handle}')
        done_run = self.cli("--job", handle, "--timeout-s", "30")
        self.assertEqual(done_run.returncode, 0, done_run.stdout + done_run.stderr)
        self.assertRegex(done_run.stdout, rf"^DONE pass \| job {handle} \| exit 0 \| waited ")

    # Synchronous lock give-up --------------------------------------------------------------------

    def test_sync_lock_give_up_adds_resume_hint(self):
        holder = self.hold()
        result = bs_lock("t", [sys.executable, "-c", "pass"], lock_path=self.lock, lock_wait_s=0.3)
        self.assertEqual(result["counts"]["exit_code"], 125)
        self.assertTrue(result["key_lines"][0].startswith("locked: gave up after "), result)
        hint = f'resume: wait_for(lock="{self.lock}") | wait-for --lock {self.lock}'
        self.assertIn(hint, result["key_lines"])
        # check_suite's heavy steps lock through the flock CLI and give the same hint.
        from .suite import _suite
        blocked = _suite(Run("rust", self.root), self.root, [("rust", [sys.executable, "-c", "pass"])],
                         None, False, True, self.lock, lock_wait_s=0.3)
        self.assertTrue(blocked["key_lines"][0].startswith("rust: gave up after "), blocked)
        self.assertIn(hint, blocked["key_lines"])
        self.assertIsNone(holder.poll())

    # Return-by keep-alive and defaults -----------------------------------------------------------

    def test_return_by_returns_early_with_handle_and_hint(self):
        holder = self.hold()
        start = time.monotonic()
        result = wait_for(lock=self.lock, timeout_s=60, return_by="0.5s")
        elapsed = time.monotonic() - start
        self.assertLess(elapsed, 5)
        self.assertGreaterEqual(elapsed, 0.5)
        self.assertEqual(result["counts"]["code"], 75)
        self.assertTrue(result["summary"].endswith("| return-by 0.5s"), result)
        handle = result["summary"].split(" | ")[1].split()[1]
        self.assertEqual(result["key_lines"][-1],
                         f'resume: wait_for(job="{handle}", return_by="0.5s") | wait-for --job {handle} --return-by 0.5s')
        row = self.rows()[-1]
        self.assertEqual((row["timeout_s"], row["return_by_s"]), (60, 0.5))
        self.assertIsNone(holder.poll())

    def test_return_by_alone_sets_the_block_time_and_default_is_unchanged(self):
        self.assertLess(DEFAULT_TIMEOUT_S, 120)
        self.lock.write_text("")
        wait_for(lock=self.lock)
        wait_for(lock=self.lock, return_by="13m")
        wait_for(lock=self.lock, timeout_s=30, return_by="13m")
        rows = self.rows()
        self.assertEqual([(r["timeout_s"], r["return_by_s"]) for r in rows],
                         [(DEFAULT_TIMEOUT_S, None), (780, 780), (30, 780)])
        holder = self.hold()
        late = wait_for(lock=self.lock, timeout_s=0.3, return_by="13m")  # Timeout comes first: labelled timeout.
        self.assertTrue(late["summary"].endswith("| timeout 0.3s"), late)
        alone = wait_for(lock=self.lock, return_by="0.3s")  # return-by alone set the limit: labelled return-by.
        self.assertTrue(alone["summary"].endswith("| return-by 0.3s"), alone)
        self.assertTrue(alone["key_lines"][-1].endswith("--return-by 0.3s"), alone)
        self.assertIsNone(holder.poll())

    # CLI -------------------------------------------------------------------------------------------

    def test_cli_exit_codes_and_compact_output(self):
        ok = self.cli("--lock", str(self.root / "free.lock"))
        self.assertEqual((ok.returncode, ok.stderr), (0, ""))
        self.assertEqual(ok.stdout, f"DONE pass | lock {self.root / 'free.lock'} free (no lock file) | waited 0s\n")
        bad = self.cli("--lock", "x", "--pid", "1")
        self.assertEqual(bad.returncode, 125)
        self.assertEqual(bad.stdout, "ERROR | give exactly one target: lock, pid, job, log with marker, or task_log "
                                     "(got lock, pid)\n")
        self.assertEqual(self.cli("--job", "missing-1").returncode, 125)
        self.assertEqual(self.cli("--log", "x").returncode, 125)
        self.assertEqual(self.cli("--bogus").returncode, 125)
        self.assertEqual(self.cli("wait_for", "--lock", str(self.root / "free.lock")).returncode, 0)
        as_json = self.cli("--lock", str(self.root / "free.lock"), "--json")
        self.assertEqual(set(json.loads(as_json.stdout)), {"ok", "summary", "counts", "key_lines", "wall_s",
                                                           "log_path"})
        holder = self.hold()
        busy = self.cli("--lock", str(self.lock), "--timeout-s", "0.3")
        self.assertEqual(busy.returncode, 75, busy.stdout)
        self.assertEqual(len(busy.stdout.splitlines()), 2)
        self.assertIsNone(holder.poll())

    def test_cli_sigterm_reports_waiting_with_handle(self):
        holder = self.hold()
        proc = subprocess.Popen([sys.executable, "-B", str(WRAPPER), "--lock", str(self.lock), "--timeout-s", "60"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(1.0)
        proc.terminate()
        out, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 75, out + err)
        self.assertRegex(out.splitlines()[0], r"^WAITING \| handle wait-\S+ \| lock held by .* \| interrupted$")
        self.assertIsNone(holder.poll())

    def test_cli_wrapper_is_registered(self):
        from . import NAMES
        self.assertIn("wait_for", NAMES)
        self.assertTrue(os.access(WRAPPER, os.X_OK))

    def test_done_helper_marks_log(self):
        run = Run("x", self.root / "logs")
        run.fail("fmt", "bad")
        result = done(run, "0/1 checks passed")
        self.assertEqual(run.path.read_text().splitlines()[-1], "[done] fmt failed | 0/1 checks passed")
        self.assertEqual(result["summary"], "fmt failed | 0/1 checks passed")


if __name__ == "__main__":
    unittest.main()
