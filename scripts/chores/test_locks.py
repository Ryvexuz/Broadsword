from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from . import bs_lock, lock_stats
from ._common import Run, locked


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
