from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import bs_lock, lock_stats
from . import _common
from ._common import LockWait, Run, lock_wait_limit, locked


class LockTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.lock = self.root / "outer"
        self.target = self.root / "usage.jsonl"
        self.env = dict(os.environ, BS_JOB_ID="my-job", BS_JOB_AGENT="test", BS_CHORES_LOG_DIR=str(self.root),
                        BS_USAGE_LOG=str(self.target), CARGO_TARGET_DIR=str(self.root / "target"),
                        OUTER=str(self.lock))
        self.env.pop("BS_HEAVY_LOCK_FD", None)
        self.env.pop("BS_HEAVY_LOCK_ID", None)

    def wrapper(self, name, path=None):
        return [sys.executable, "-B", str(Path(__file__).parent / "bin" / name), "--lock-path", str(path or self.lock)]

    def rows(self):
        return [json.loads(line) for line in self.target.read_text().splitlines()]

    @unittest.skipUnless(os.name == "posix" and shutil.which("flock"), "needs POSIX flock CLI")
    def test_contended_flock_and_native_relock(self):
        with subprocess.Popen(["flock", str(self.lock), sys.executable, "-c",
                               "print('held', flush=True); input()"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as holder:
            self.assertEqual(holder.stdout.readline().strip(), "held")
            script = """import os, subprocess, sys
subprocess.run(['flock', '-n', os.environ['BROADSWORD_HEAVY_LOCK'], 'true'], check=True)
assert subprocess.run(['flock', '-n', os.environ['OUTER'], 'true']).returncode == 1
sys.exit(23)
"""
            with subprocess.Popen([*self.wrapper("bs-lock"), "native", "--", sys.executable, "-c", script],
                                  env=self.env, stdout=subprocess.PIPE, text=True) as waiter:
                try:
                    deadline = time.monotonic() + 10
                    while not any(self.root.glob("bs-lock-*.log")) and time.monotonic() < deadline:
                        time.sleep(.01)
                    time.sleep(.15)
                    self.assertIsNone(waiter.poll())
                finally:
                    holder.communicate("\n", timeout=5)
                result = json.loads(waiter.communicate(timeout=10)[0])
                self.assertEqual(waiter.returncode, 23)
        self.assertFalse(result["ok"])
        row, = self.rows()
        self.assertEqual((row["exit_code"], row["agent"], row["job_id"]), (23, "test", "my-job"))
        self.assertGreater(row["wait_s"], .05)
        self.assertGreater(row["hold_s"], 0)
        self.assertGreater(row["peak_rss_mb"], 0)
        self.assertIn("MemAvailable_mb", row)
        self.assertEqual(row["commands"], [row["cmd"]])

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("flock"), "needs Linux flock fdinfo")
    def test_dropped_unrelated_and_stale_markers_wait_for_contention(self):
        marker = self.root / "marker"
        save = """import json, os, pathlib, sys
keys = ['BS_HEAVY_LOCK_FD', 'BS_HEAVY_LOCK_ID']
pathlib.Path(sys.argv[1]).write_text(json.dumps({k: os.environ[k] for k in keys}))
"""
        for source in (self.root / "other", self.lock):
            with self.subTest(source=source):
                subprocess.run([*self.wrapper("bs-lock", source), "save", "--",
                                sys.executable, "-c", save, str(marker)], env=self.env,
                               check=True, capture_output=True, timeout=10)
                logs = self.root / (source.name + "-logs")
                env = dict(self.env, BS_CHORES_LOG_DIR=str(logs), **json.loads(marker.read_text()))
                self.assertEqual(env["BS_HEAVY_LOCK_ID"].partition("@")[0],
                                 f"{source.stat().st_dev}:{source.stat().st_ino}")
                with subprocess.Popen(["flock", str(self.lock), sys.executable, "-c",
                                       "print('held', flush=True); input()"], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, text=True) as holder:
                    self.assertEqual(holder.stdout.readline().strip(), "held")
                    with patch.dict(os.environ, env):
                        self.assertEqual(locked(["true"], True, self.lock), ["flock", str(self.lock), "true"])
                    with subprocess.Popen([*self.wrapper("bs-lock"), "waiter", "--", "true"],
                                          env=env, stdout=subprocess.PIPE) as waiter:
                        try:
                            deadline = time.monotonic() + 10
                            while not any(logs.glob("bs-lock-*.log")) and time.monotonic() < deadline:
                                time.sleep(.01)
                            time.sleep(.15)
                            self.assertIsNone(waiter.poll())
                        finally:
                            holder.communicate("\n", timeout=5)
                        output, _ = waiter.communicate(timeout=10)
                        self.assertEqual(waiter.returncode, 0, output)
                self.assertGreater(self.rows()[-1]["wait_s"], .05)

    @unittest.skipUnless(os.name == "posix", "needs POSIX flock")
    def test_cargo_compile_and_run(self):
        crate = self.root / "crate"
        crate.mkdir()
        if shutil.which("cargo"):
            (crate / "Cargo.toml").write_text('[package]\nname="tiny"\nversion="0.1.0"\nedition="2021"\n')
            (crate / "src").mkdir()
            for path, expected in [("build.rs", False), ("src/lib.rs", True)]:
                entry = "#[test] fn unlocked()" if expected else "fn main()"
                (crate / path).write_text(entry + """ {
    use std::fs::File;
    let f = File::open(std::env::var("OUTER").unwrap()).unwrap();
    assert_eq!(f.try_lock().is_ok(), """ + str(expected).lower() + """);
}
""")
        else:
            cargo = self.root / "cargo"
            cargo.write_text(f"""#!{sys.executable}
import fcntl, os, sys
with open(os.environ['OUTER']) as f:
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        locked = False
    except BlockingIOError:
        locked = True
    assert locked == ('--no-run' in sys.argv)
    print(sys.argv)
""")
            cargo.chmod(0o755)
            self.env["PATH"] = str(self.root) + os.pathsep + self.env["PATH"]
        p = subprocess.run([*self.wrapper("bs-cargo"), "test", "--offline", "-j", "2", "--", "unlocked"],
                           cwd=crate, env=self.env, capture_output=True, text=True, timeout=60)
        result = json.loads(p.stdout)
        self.assertEqual(p.returncode, 0, Path(result["log_path"]).read_text())
        build, test = self.rows()
        self.assertGreater(build["hold_s"], 0)
        self.assertIsNone(test["hold_s"])
        self.assertIsNone(test["wait_s"])
        self.assertEqual(build["cmd"], "cargo test --no-run --offline -j 2 -- unlocked")
        self.assertEqual(test["cmd"], "cargo test --offline -j 2 -- unlocked")
        if shutil.which("cargo"):
            self.assertIn("1 passed", Path(result["log_path"]).read_text())

    @unittest.skipUnless(os.name == "posix" and shutil.which("cargo"), "needs Cargo and POSIX flock")
    def test_doc_only_runs_rustdoc_once_under_lock(self):
        crate = self.root / "doctests"
        (crate / "src").mkdir(parents=True)
        (crate / "Cargo.toml").write_text('[package]\nname="docs_probe"\nversion="0.1.0"\nedition="2021"\n')
        (crate / "src/lib.rs").write_text("/// ```\n/// assert_eq!(docs_probe::answer(), 42);\n/// ```\npub fn answer() -> i32 { 42 }\n")
        proc = subprocess.run([*self.wrapper("bs-cargo"), "test", "--offline", "--doc"],
                              cwd=crate, env=self.env, capture_output=True, text=True, timeout=60)
        log = Path(json.loads(proc.stdout)["log_path"]).read_text()
        self.assertEqual(proc.returncode, 0, log)
        self.assertIn("1 passed", log)
        row, = self.rows()
        self.assertEqual(row["cmd"], "cargo test --offline --doc")
        self.assertGreater(row["hold_s"], 0)

    @unittest.skipUnless(os.name == "posix" and shutil.which("cargo"), "needs Cargo and POSIX flock")
    def test_compile_error_stops_before_unlocked_phase(self):
        crate = self.root / "broken"
        crate.mkdir()
        (crate / "Cargo.toml").write_text('[package]\nname="broken"\nversion="0.1.0"\nedition="2021"\n')
        (crate / "src").mkdir()
        (crate / "src/lib.rs").write_text('compile_error!("intentional compile error");')
        proc = subprocess.run([*self.wrapper("bs-cargo"), "test", "--offline", "-j", "2"],
                              cwd=crate, env=self.env, capture_output=True, text=True, timeout=60)
        result = json.loads(proc.stdout)
        self.assertFalse(result["ok"])
        self.assertIn("intentional compile error", result["key_lines"][0])
        row, = self.rows()
        self.assertEqual(row["phase"], "compile")
        self.assertEqual(row["exit_code"], 101)
        self.assertEqual(proc.returncode, row["exit_code"])

    @unittest.skipUnless(os.name == "posix" and shutil.which("flock"), "needs POSIX flock CLI")
    def test_nested_wrapper_and_sdk_reuse_only_the_matching_lock(self):
        outer = [*self.wrapper("bs-lock"), "outer", "--"]
        nested = [*self.wrapper("bs-lock"), "inner", "--"]
        probe = """import os, subprocess
from scripts.chores._common import locked
assert locked(['true'], True, os.environ['OUTER']) == ['true']
assert locked(['true'], True, os.environ['OUTER'] + '.other')[0] == 'flock'
assert subprocess.run(['flock', '-n', os.environ['OUTER'], 'true']).returncode == 1
"""
        subprocess.run([*outer, *nested, sys.executable, "-B", "-c", probe],
                       cwd=Path(__file__).resolve().parents[2], env=self.env,
                       timeout=10, check=True, capture_output=True)
        inside, outside = self.rows()
        self.assertIsNone(inside["hold_s"])
        self.assertIsNone(inside["wait_s"])
        self.assertGreater(outside["hold_s"], 0)

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("flock"), "needs Linux flock fdinfo")
    def test_plain_flock_inheritance(self):
        cmd = ["flock", "-F", str(self.lock), *self.wrapper("bs-lock"), "inner", "--",
               "flock", "-n", str(self.lock), "true"]
        proc = subprocess.run(cmd, env=self.env, capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 1)
        row, = self.rows()
        self.assertIsNone(row["hold_s"])
        self.assertEqual(row["exit_code"], 1)

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("flock"), "needs Linux flock fdinfo")
    def test_locked_reuses_verified_ancestor_after_descriptor_drop(self):
        middle = "import subprocess, sys; subprocess.run(sys.argv[1:], check=True, timeout=5)"
        probe = """import os, subprocess
from scripts.chores._common import locked
path = os.environ["OUTER"]
argv = locked(["flock", "-n", path, "true"], True, path)
assert subprocess.run(argv, timeout=3).returncode == 1
"""
        command = [*self.wrapper("bs-lock"), "outer", "--", sys.executable, "-c", middle,
                   sys.executable, "-B", "-c", probe]
        proc = subprocess.run(command, cwd=Path(__file__).resolve().parents[2], env=self.env,
                              capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 0, Path(json.loads(proc.stdout)["log_path"]).read_text())

    @unittest.skipUnless(os.name == "posix" and shutil.which("flock"), "needs POSIX flock CLI")
    def test_child_holds_lock_after_wrapper_is_killed(self):
        ready = self.root / "ready"
        script = "import pathlib, sys; pathlib.Path(sys.argv[1]).touch(); input()"
        with subprocess.Popen([*self.wrapper("bs-lock"), "outer", "--", sys.executable, "-c",
                               script, str(ready)], env=dict(self.env, TMPDIR=str(self.root)),
                              stdin=subprocess.PIPE) as wrapper:
            try:
                deadline = time.monotonic() + 10
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                wrapper.kill()
                wrapper.wait(timeout=5)
                self.assertEqual(subprocess.run(["flock", "-n", str(self.lock), "true"]).returncode, 1)
            finally:
                wrapper.stdin.close()
        subprocess.run(["flock", "-w", "5", str(self.lock), "true"], check=True)

    @unittest.skipUnless(os.name == "posix", "needs POSIX flock")
    def test_setup_error_and_missing_command_have_distinct_codes(self):
        cmd = [*self.wrapper("bs-lock"), "check", "--", str(self.root / "missing")]
        for expected in (127, 125):
            proc = subprocess.run(cmd, capture_output=True, env=self.env)
            self.assertEqual(proc.returncode, expected)
            self.assertEqual(self.rows()[-1]["exit_code"], expected)
            if expected == 127:
                self.lock.unlink()
                self.lock.mkdir()

    @unittest.skipUnless(os.name == "posix", "needs POSIX flock")
    def test_sibling_threads_wait_even_with_a_matching_marker(self):
        ready = self.root / "ready"
        release = self.root / "release"
        holder = """import os, pathlib, sys, time
pathlib.Path(sys.argv[1]).write_text(os.environ['BS_HEAVY_LOCK_FD'])
deadline = time.monotonic() + 10
while not pathlib.Path(sys.argv[2]).exists():
    if time.monotonic() >= deadline:
        raise TimeoutError('holder was never released')
    time.sleep(.01)
"""
        opts = dict(lock_path=self.lock, target=self.target, log_dir=self.root)
        with ThreadPoolExecutor(max_workers=2) as pool:
            command = [sys.executable, "-c", holder, str(ready), str(release)]
            futures = [pool.submit(bs_lock, "holder", command, **opts)]
            try:
                deadline = time.monotonic() + 5
                while not (ready.exists() and ready.stat().st_size) and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                # Both the plain fdinfo fallback and a stale marker that now
                # names the other thread's descriptor must require a new flock.
                self.assertEqual(locked(["true"], True, self.lock)[0], "flock")
                identity = f"{self.lock.stat().st_dev}:{self.lock.stat().st_ino}@{os.getpid()}"
                with patch.dict(os.environ, BS_HEAVY_LOCK_FD=ready.read_text(), BS_HEAVY_LOCK_ID=identity):
                    self.assertEqual(locked(["true"], True, self.lock)[0], "flock")
                    second = pool.submit(bs_lock, "waiter", [sys.executable, "-c",
                                         "import pathlib, sys; sys.exit(not pathlib.Path(sys.argv[1]).exists())",
                                         str(release)], **opts)
                    futures.append(second)
                    with self.assertRaises(TimeoutError):
                        second.result(timeout=.2)
            finally:
                release.touch()
            for future in futures:
                result = future.result(timeout=5)
                self.assertTrue(result["ok"], result)
        rows = {row["chore_type"]: row for row in self.rows()}
        self.assertGreater(rows["waiter"]["wait_s"], .05)
        self.assertGreater(rows["waiter"]["hold_s"], 0)

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("cargo"), "needs Linux fdinfo and Cargo")
    def test_python_drops_descriptor_before_nested_cargo(self):
        (self.root / "Cargo.toml").write_text('[package]\nname="nested"\nversion="0.1.0"\nedition="2021"\n')
        (self.root / "src").mkdir()
        (self.root / "src/lib.rs").touch()
        (self.root / "build.rs").write_text("""fn main() {
    let file = std::fs::File::open(std::env::var("OUTER").unwrap()).unwrap();
    assert!(matches!(file.try_lock(), Err(std::fs::TryLockError::WouldBlock)));
}
""")
        middle = """import os, subprocess, sys
assert os.path.samefile(int(os.environ["BS_HEAVY_LOCK_FD"]), os.environ["OUTER"])
subprocess.run(sys.argv[1:], timeout=30, check=True)
"""
        command = [*self.wrapper("bs-lock"), "outer", "--", sys.executable, "-c", middle,
                   *self.wrapper("bs-cargo"), "check", "--offline", "-j", "2"]
        proc = subprocess.run(command, cwd=self.root, env=self.env, capture_output=True, text=True, timeout=45)
        result = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0, Path(result["log_path"]).read_text())
        nested, outer = self.rows()
        self.assertEqual(nested["exit_code"], 0)
        self.assertIsNone(nested["hold_s"])
        self.assertGreater(outer["hold_s"], 0)

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("flock"), "needs Linux flock fdinfo")
    def test_shared_flock_does_not_deadlock_or_run_without_exclusivity(self):
        command = ["flock", "-s", str(self.lock), *self.wrapper("bs-lock"), "nested", "--", "true"]
        proc = subprocess.run(command, env=self.env, capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 125)
        self.assertIn("shared", json.loads(proc.stdout)["key_lines"][0])
        self.assertIsNone(self.rows()[0]["hold_s"])

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("flock"), "needs Linux flock fdinfo")
    def test_locked_reports_nonblocking_conflict_as_setup_failure(self):
        import fcntl

        with self.lock.open("ab") as file:
            fcntl.flock(file, fcntl.LOCK_SH)
            run = Run("conflict", self.root)
            argv = locked(["true"], True, self.lock)
            self.assertEqual(argv[:4], ["flock", "-n", "-E", "125"])
            step = run.command("probe", argv, self.root)
            self.assertEqual(step.returncode, 125)
            result = run.finish("probe")
            self.assertFalse(result["ok"])
            self.assertIn("BS_HEAVY_LOCK_FD", result["key_lines"][0])
            self.assertIn("shared", result["key_lines"][0])

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("flock"), "needs Linux flock fdinfo")
    def test_unlocked_marker_still_takes_a_real_lock(self):
        with self.lock.open("ab") as file:
            command = [*self.wrapper("bs-lock"), "fresh", "--", "flock", "-n", str(self.lock), "true"]
            proc = subprocess.run(command, env=dict(self.env, BS_HEAVY_LOCK_FD=str(file.fileno())),
                                  pass_fds=(file.fileno(),), capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 1)
        self.assertGreater(self.rows()[0]["hold_s"], 0)

    def test_stats(self):
        rows = [dict(job_id=str(i), chore_type="check", wait_s=i, hold_s=i) for i in range(11)]
        rows.extend([dict(job_id="1", chore_type="build", wait_s=5, hold_s=20), dict(hold_s=None)])
        self.target.write_text("".join(json.dumps(r) + "\n" for r in rows))
        out = self.root / "stats.md"
        result = lock_stats(target=self.target, output=out, log_dir=self.root)
        self.assertEqual(result["counts"], dict(holds=12, jobs=11, types=2))
        text = out.read_text()
        self.assertIn("| check | 11 | 55.000 | 5.000 | 9.000 |", text)
        self.assertLess(text.index("| 1 | 2 | 21.000"), text.index("| 10 | 1 | 10.000"))
        self.assertNotIn("| 0 | 1 |", text)

    def test_stats_fold_agent_case(self):
        # Real rows: CH4 as "astra" (Dec 15), OCIO as "Astra" (Dec 16).
        fixture = Path(__file__).with_name("fixtures") / "ledger-agent-case.jsonl"
        self.target.write_text(fixture.read_text())
        out = self.root / "stats.md"
        result = lock_stats(target=self.target, output=out, log_dir=self.root)
        self.assertEqual(result["counts"], dict(holds=3, jobs=2, types=3))
        text = out.read_text(encoding="utf-8")
        agents = text[text.index("## By agent"):]
        self.assertIn("| astra | 3 | 7.658 | 0.000 | 50.195 |", agents)
        self.assertNotIn("| Astra |", agents)

    @unittest.skipUnless(os.name == "posix", "needs POSIX flock")
    def test_bs_lock_usage_log_failure_exits_nonzero(self):
        bad_target = self.root / "not-a-file"
        bad_target.mkdir()
        proc = subprocess.run(
            [*self.wrapper("bs-lock"), "--target", str(bad_target), "--log-dir", str(self.root),
             "ok-cmd", "--", sys.executable, "-c", "pass"],
            env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 1)
        result = json.loads(proc.stdout)
        self.assertEqual(set(result), {"ok", "summary", "counts", "key_lines", "wall_s", "log_path"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["counts"]["exit_code"], 0)
        self.assertTrue(result["summary"].startswith("usage log failed |"), result["summary"])


# Multi-line on purpose: holder messages must stay on one line.
HOLD = """import fcntl, sys
f = open(sys.argv[1], 'ab'); fcntl.flock(f, fcntl.LOCK_EX)
print('held', flush=True); sys.stdin.read()
"""

# The acquirer takes the lock, starts a child that inherits it, then exits. The
# /proc/locks row can vanish or retain the dead PID. Only fdinfo finds the child.
ORPHAN = """import fcntl, subprocess, sys
f = open(sys.argv[1], 'ab'); fcntl.flock(f, fcntl.LOCK_EX)
child = 'import os, sys; print(os.getpid(), flush=True); sys.stdin.read()'
subprocess.Popen([sys.executable, '-c', child, sys.argv[2]], pass_fds=[f.fileno()])
"""


@unittest.skipUnless(sys.platform == "linux" and shutil.which("flock"), "holder lookup reads Linux /proc")
class LockWaitTests(unittest.TestCase):
    """A busy heavy lock names its holder, keeps reporting and only gives up when asked."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.lock = self.root / "heavy.lock"
        self.ran = self.root / "ran"
        self.env = dict(os.environ, BS_CHORES_LOG_DIR=str(self.root), BS_USAGE_LOG=str(self.root / "usage.jsonl"),
                        BS_LOCK_REPORT_S="0.3")
        for name in ("BS_HEAVY_LOCK_FD", "BS_HEAVY_LOCK_ID", "BS_LOCK_WAIT_S"):
            self.env.pop(name, None)
        self.enterContext(patch.dict(os.environ, self.env, clear=True))

    def hold(self):
        holder = subprocess.Popen([sys.executable, "-c", HOLD, str(self.lock), "W5P-holder-marker"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        def stop():
            if holder.poll() is None:
                holder.kill()
            holder.communicate()
        self.addCleanup(stop)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        return holder

    def release_later(self, holder, delay):
        def release():
            time.sleep(delay)
            holder.communicate(timeout=5)
        thread = threading.Thread(target=release)
        thread.start()
        self.addCleanup(thread.join)

    def touch(self):
        return [sys.executable, "-c", "import pathlib, sys; pathlib.Path(sys.argv[1]).touch()", str(self.ran)]

    def assert_names_holder(self, text, holder):
        self.assertIn(f"held by pid {holder.pid} (", text)
        self.assertIn("W5P-holder-marker", text)

    def test_lock_held_uses_fdinfo_when_proc_locks_omits_holder(self):
        holder = self.hold()
        with patch.object(_common, "_proc_locks_rows", return_value=[]):
            self.assertIs(_common._lock_held(self.lock), True)
            holder.communicate(timeout=5)
            self.assertIs(_common._lock_held(self.lock), False)

    def test_bs_lock_reports_holder_while_waiting_forever(self):
        holder = self.hold()
        self.release_later(holder, 1.5)
        proc = subprocess.run([sys.executable, "-B", str(Path(__file__).parent / "bin" / "bs-lock"),
                               "--lock-path", str(self.lock), "wait", "--", *self.touch()],
                              env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(self.ran.exists())
        first, *rest = proc.stderr.splitlines()
        self.assertTrue(first.startswith(f"heavy lock busy: {self.lock} held by pid {holder.pid} ("), first)
        self.assert_names_holder(first, holder)
        self.assertIn("no limit (set BS_LOCK_WAIT_S or --lock-wait-s to give up)", first)
        ticks = [line for line in rest if line.startswith("still waiting (")]
        self.assertGreaterEqual(len(ticks), 2, proc.stderr)
        self.assert_names_holder(ticks[0], holder)
        log = Path(json.loads(proc.stdout)["log_path"]).read_text()
        self.assertIn("heavy lock busy:", log)

    def test_bs_lock_wait_limit_gives_up_with_next_steps(self):
        holder = self.hold()
        start = time.monotonic()
        proc = subprocess.run([sys.executable, "-B", str(Path(__file__).parent / "bin" / "bs-lock"),
                               "--lock-path", str(self.lock), "--lock-wait-s", "0.8", "wait", "--", *self.touch()],
                              env=self.env, capture_output=True, text=True, timeout=30)
        elapsed = time.monotonic() - start
        self.assertEqual(proc.returncode, 125, proc.stderr)
        self.assertFalse(self.ran.exists())
        self.assertLess(elapsed, 10)
        self.assertIsNone(holder.poll())
        result = json.loads(proc.stdout)
        self.assertFalse(result["ok"])
        detail = result["key_lines"][0]
        self.assertTrue(detail.startswith("locked: gave up after "), detail)
        self.assertIn("raise or unset BS_LOCK_WAIT_S/--lock-wait-s", detail)
        self.assertIn("Never delete the lock file", detail)
        self.assertIn(f"held by pid {holder.pid}", detail)
        self.assertIn("giving up after 0.8s", proc.stderr)
        gave_up, = [line for line in proc.stderr.splitlines() if line.startswith("gave up after ")]
        self.assert_names_holder(gave_up, holder)
        self.assertIn(gave_up, Path(result["log_path"]).read_text())

    def test_flock_cli_path_reports_holder_and_keeps_default_argv(self):
        holder = self.hold()
        argv = locked(self.touch(), True, self.lock)
        self.assertEqual(argv, ["flock", str(self.lock), *self.touch()])
        self.release_later(holder, 1.5)
        run = Run("wait", self.root)
        err = io.StringIO()
        with redirect_stderr(err):
            result = run.command("touch", argv, self.root)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(self.ran.exists())
        text = err.getvalue()
        self.assertIn(f"heavy lock busy: {self.lock} held by pid {holder.pid} (", text)
        self.assert_names_holder(text, holder)
        self.assertRegex(text, r"still waiting \(\d+s\), held by pid ")
        self.assertIn("heavy lock busy:", run.path.read_text())

    def test_flock_cli_path_env_wait_limit(self):
        holder = self.hold()
        os.environ["BS_LOCK_WAIT_S"] = "0.8"
        argv = locked(self.touch(), True, self.lock)
        self.assertEqual(argv[:6], ["flock", "-w", "0.8", "-E", "125", str(self.lock)])
        run = Run("wait", self.root)
        with redirect_stderr(io.StringIO()):
            result = run.command("touch", argv, self.root)
        self.assertEqual(result.returncode, 125)
        self.assertFalse(self.ran.exists())
        self.assertIsNone(holder.poll())
        finished = run.finish("x")
        self.assertTrue(finished["key_lines"][0].startswith("touch: gave up after "), finished)
        self.assertIn(f"held by pid {holder.pid}", finished["key_lines"][0])
        self.assert_names_holder(run.path.read_text(), holder)

    def test_flock_cli_path_short_limits_still_name_holder(self):
        # flock -w gives up before the first 0.5 s poll, so the busy line never printed.
        for value, lock in (("0", "heavy0.lock"), ("0.2", "heavy02.lock")):
            with self.subTest(BS_LOCK_WAIT_S=value):
                self.lock = self.root / lock
                holder = self.hold()
                os.environ["BS_LOCK_WAIT_S"] = value
                argv = locked(self.touch(), True, self.lock)
                run = Run("wait", self.root)
                err = io.StringIO()
                with redirect_stderr(err):
                    result = run.command("touch", argv, self.root)
                self.assertEqual(result.returncode, 125)
                self.assertFalse(self.ran.exists())
                detail = run.finish("x")["key_lines"][0]
                self.assertTrue(detail.startswith("touch: gave up after "), detail)
                self.assertIn(f"held by pid {holder.pid}", detail)
                self.assertIn("Never delete the lock file", detail)
                self.assert_names_holder(err.getvalue(), holder)

    def test_flock_cli_path_gives_up_when_acquirer_left_lock_to_child(self):
        # /proc/locks names the exited acquirer; the lock is still held by its child.
        for value, lock in (("0", "orphan0.lock"), ("0.2", "orphan02.lock"), ("0.8", "orphan08.lock")):
            with self.subTest(BS_LOCK_WAIT_S=value):
                self.lock = self.root / lock
                acquirer = subprocess.Popen([sys.executable, "-c", ORPHAN, str(self.lock), "W5P-orphan-marker"],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                child = int(acquirer.stdout.readline())
                def stop(child=child, acquirer=acquirer):
                    acquirer.stdin.close()  # The child shares this pipe and exits on EOF.
                    try:
                        os.kill(child, 9)
                    except ProcessLookupError:
                        pass
                    acquirer.stdout.close()
                self.addCleanup(stop)
                acquirer.wait(timeout=10)
                self.assertFalse(Path(f"/proc/{acquirer.pid}").exists())
                self.assertEqual(subprocess.run(["flock", "-n", str(self.lock), "true"]).returncode, 1)
                os.environ["BS_LOCK_WAIT_S"] = value
                run = Run("wait", self.root)
                err = io.StringIO()
                with redirect_stderr(err):
                    result = run.command("touch", locked(self.touch(), True, self.lock), self.root)
                self.assertEqual(result.returncode, 125)
                self.assertFalse(self.ran.exists())
                detail = run.finish("x")["key_lines"][0]
                self.assertTrue(detail.startswith("touch: gave up after "), detail)
                self.assertIn(f"held by pid {child}", detail)
                self.assertNotIn(f"pid {acquirer.pid}", detail)
                self.assertIn("Never delete the lock file", detail)
                gave_up, = [line for line in err.getvalue().splitlines() if line.startswith("gave up after ")]
                self.assertIn("W5P-orphan-marker", gave_up)

    def test_flock_cli_path_child_exit_125_is_not_a_lock_timeout(self):
        # The lock is free: a 125 comes from the command itself, even with a limit of 0.
        silent_125 = [sys.executable, "-c", "raise SystemExit(125)"]
        for value in ("0", "5"):
            with self.subTest(BS_LOCK_WAIT_S=value):
                os.environ["BS_LOCK_WAIT_S"] = value
                run = Run("wait", self.root)
                err = io.StringIO()
                with redirect_stderr(err):
                    result = run.command("child", locked(silent_125, True, self.lock), self.root)
                self.assertEqual(result.returncode, 125)
                self.assertEqual(run.finish("x")["key_lines"], ["child: exit 125"])
                self.assertEqual(err.getvalue(), "")

    def test_flock_cli_path_exited_child_is_not_reported_busy(self):
        # A child that exits right after a poll timeout is a zombie with no fds; it is not waiting.
        class Exited:
            pid, returncode, calls = 2**22 + 1, 0, 0

            def communicate(self, data=None, timeout=None):
                Exited.calls += 1
                if Exited.calls == 1:
                    raise subprocess.TimeoutExpired("flock", timeout)
                return b"", b""

            def poll(self):
                return 0

        argv = locked(self.touch(), True, self.lock)
        err = io.StringIO()
        with redirect_stderr(err), patch.object(_common, "_flock_acquired", return_value=False) as probe:
            _, _, wait = Run("wait", self.root)._communicate(Exited(), argv, b"")
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(wait.lines, [])
        probe.assert_not_called()

    def test_bs_lock_failure_after_wait_reports_command_output(self):
        # The wait lines share the log with the command but are not its output.
        holder = self.hold()
        self.release_later(holder, 0.8)
        err = io.StringIO()
        with redirect_stderr(err):
            result = bs_lock("fail", [sys.executable, "-c", "raise SystemExit(2)"], lock_path=self.lock,
                             log_dir=self.root)
        self.assertIn("heavy lock busy:", err.getvalue())
        self.assertEqual(result["key_lines"][0], "locked: exit 2")
        self.assertIn("heavy lock busy:", Path(result["log_path"]).read_text())

    def test_give_up_keeps_holder_pid_in_key_line_with_long_path(self):
        deep = self.root / ("d" * 200) / ("e" * 200)
        deep.mkdir(parents=True)
        self.lock = deep / "heavy.lock"
        holder = self.hold()
        os.environ["BS_LOCK_WAIT_S"] = "0.8"
        run = Run("wait", self.root)
        with redirect_stderr(io.StringIO()):
            run.command("touch", locked(self.touch(), True, self.lock), self.root)
        detail = run.finish("x")["key_lines"][0]
        self.assertIn(f"held by pid {holder.pid}", detail)
        self.assertIn("Never delete the lock file", detail)
        self.assertIn(str(self.lock), run.path.read_text())

    def test_non_finite_values_are_rejected_or_ignored(self):
        for raw in ("nan", "inf", "-inf"):
            with self.subTest(raw=raw):
                os.environ["BS_LOCK_WAIT_S"] = raw
                with self.assertRaisesRegex(ValueError, "BS_LOCK_WAIT_S"):
                    locked(["true"], True, self.lock)
                with self.assertRaisesRegex(ValueError, "finite"):
                    lock_wait_limit(float(raw))
        os.environ.pop("BS_LOCK_WAIT_S")
        for raw in ("nan", "inf", "-inf"):
            with self.subTest(BS_LOCK_REPORT_S=raw):
                os.environ["BS_LOCK_REPORT_S"] = raw
                self.assertEqual(LockWait(self.lock, None).interval, 30.0)

    def test_bad_or_negative_limits_are_reported(self):
        os.environ["BS_LOCK_WAIT_S"] = "soon"
        with self.assertRaisesRegex(ValueError, "BS_LOCK_WAIT_S='soon' is not a number"):
            locked(["true"], True, self.lock)
        with self.assertRaisesRegex(ValueError, "negative"):
            lock_wait_limit(-1)
        os.environ["BS_LOCK_WAIT_S"] = ""
        self.assertIsNone(lock_wait_limit())

    def test_free_lock_prints_nothing(self):
        err = io.StringIO()
        with redirect_stderr(err):
            result = bs_lock("free", self.touch(), lock_path=self.lock, log_dir=self.root)
        self.assertTrue(result["ok"], result)
        self.assertEqual(err.getvalue(), "")
