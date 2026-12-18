"""Tests for bs-cargo --detach-after <dur> (inline completion, detach on timeout/lock, validation)."""
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import bs_cargo, bs_lock, wait_for
from .cargo import _inline_result
from .wait import BadInput, parse_duration

HERE = Path(__file__).resolve().parent
BS_CARGO = HERE / "bin" / "bs-cargo"
BS_LOCK = HERE / "bin" / "bs-lock"
HOLD = ("import fcntl, sys\nf = open(sys.argv[1], 'ab')\nfcntl.flock(f, fcntl.LOCK_EX)\n"
        "print('held', flush=True)\nsys.stdin.read()\n")
RESULT_KEYS = {"ok", "summary", "counts", "key_lines", "wall_s", "log_path"}


class DetachAfterBase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.jobs = self.root / "jobs"
        self.logs = self.root / "logs"
        self.ledger = self.root / "usage.jsonl"
        self.lock = self.root / "heavy.lock"
        self.target = self.root / "target"
        home = Path.home()
        env = dict(
            BS_CHORES_JOB_DIR=str(self.jobs),
            BS_CHORES_LOG_DIR=str(self.logs),
            BS_USAGE_LOG=str(self.ledger),
            BS_JOB_ID="detach-after-test",
            BS_JOB_AGENT="test",
            CARGO_TARGET_DIR=str(self.target),
        )
        self.enterContext(patch.dict(os.environ, env))
        for key in ("BS_LOCK_WAIT_S", "BS_HEAVY_LOCK_FD", "BS_HEAVY_LOCK_ID"):
            os.environ.pop(key, None)
        for name, folder in (("RUSTUP_HOME", ".rustup"), ("CARGO_HOME", ".cargo")):
            os.environ.setdefault(name, str(home / folder))

    def run_cli(self, wrapper: Path, *args: str, cwd: Path | None = None,
                timeout: float = 60) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(wrapper), *args],
            cwd=cwd or self.root,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def job_files(self) -> list[str]:
        return sorted(p.name for p in self.jobs.iterdir()) if self.jobs.exists() else []

    def log_files(self) -> list[str]:
        return sorted(p.name for p in self.logs.iterdir()) if self.logs.exists() else []


class PortableDetachAfterTests(DetachAfterBase):
    """Cross-platform (POSIX + Windows CI) tests for duration parsing, validation, conflicts and bs-lock isolation."""

    def test_parse_duration_allow_ms_and_wait_compat(self):
        valid = [
            ("8s", 8.0),
            ("15s", 15.0),
            ("500ms", 0.5),
            ("500 ms", 0.5),
            ("500MS", 0.5),
            ("1m", 60.0),
            ("1m30s", 90.0),
            ("1s500ms", 1.5),
            ("1H30M", 5400.0),
            ("2.5", 2.5),
            ("0.25s", 0.25),
            (10, 10.0),
            (0.5, 0.5),
            (None, None),
        ]
        for raw, expected in valid:
            with self.subTest(raw=raw):
                result = parse_duration(raw, allow_ms=True)
                if expected is None:
                    self.assertIsNone(result)
                else:
                    self.assertAlmostEqual(result, expected)

        invalid = [
            "abc", "", "   ", "0", "0s", "0ms", "-3s", "-3", "nan", "NaN", "inf", "-inf",
            "1m30", "10s500", "ms", "s", "500mms", "500msx", 0, 0.0, -1, -0.5,
            float("nan"), float("inf"), float("-inf"), True, False,
        ]
        for bad in invalid:
            with self.subTest(bad=bad):
                with self.assertRaises(BadInput):
                    parse_duration(bad, allow_ms=True)

        # wait_for's default parse_duration(allow_ms=False) keeps rejecting "500ms" and booleans.
        with self.assertRaises(BadInput):
            parse_duration("500ms")
        with self.assertRaises(BadInput):
            parse_duration(True)
        self.assertEqual(parse_duration("1m30s"), 90.0)

    def test_invalid_durations_cli_and_api_start_no_job(self):
        for bad in ("abc", "", "   ", "0", "0s", "0ms", "-3s", "-3", "nan", "inf", "1m30"):
            for argv in (
                ("--lock-path", str(self.lock), "--detach-after", bad, "check"),
                ("--lock-path", str(self.lock), f"--detach-after={bad}", "check"),
            ):
                with self.subTest(argv=argv):
                    proc = self.run_cli(BS_CARGO, *argv)
                    self.assertEqual(proc.returncode, 2, proc)
                    self.assertEqual(proc.stdout, "")
                    self.assertTrue(proc.stderr.strip(), proc)
                    self.assertEqual(self.job_files(), [])
                    self.assertEqual(self.log_files(), [])
            with self.subTest(api_bad=bad):
                with self.assertRaises(BadInput):
                    bs_cargo("check", lock_path=self.lock, detach_after=bad)
                self.assertEqual(self.job_files(), [])
                self.assertEqual(self.log_files(), [])

    def test_detach_and_detach_after_conflict_cli_and_api(self):
        for argv in (
            ("--lock-path", str(self.lock), "--detach", "--detach-after", "5s", "check"),
            ("--lock-path", str(self.lock), "--detach-after", "5s", "--detach", "check"),
        ):
            with self.subTest(argv=argv):
                proc = self.run_cli(BS_CARGO, *argv)
                self.assertEqual(proc.returncode, 2, proc)
                self.assertEqual(proc.stdout, "")
                self.assertIn("--detach", proc.stderr)
                self.assertIn("--detach-after", proc.stderr)
                self.assertEqual(self.job_files(), [])
                self.assertEqual(self.log_files(), [])
        with self.assertRaises(ValueError):
            bs_cargo("check", lock_path=self.lock, detach=True, detach_after="5s")
        self.assertEqual(self.job_files(), [])
        self.assertEqual(self.log_files(), [])

    def test_bs_lock_unchanged_and_rejects_detach_after(self):
        self.assertNotIn("detach_after", inspect.signature(bs_lock).parameters)
        lock_help = self.run_cli(BS_LOCK, "--help")
        self.assertEqual(lock_help.returncode, 0, lock_help.stderr)
        self.assertNotIn("--detach-after", lock_help.stdout)

        cargo_help = self.run_cli(BS_CARGO, "--help")
        self.assertEqual(cargo_help.returncode, 0, cargo_help.stderr)
        self.assertIn("--detach-after", cargo_help.stdout)

        rejected = self.run_cli(BS_LOCK, "--lock-path", str(self.lock), "--detach-after", "5s",
                                "lbl", "--", sys.executable, "-c", "print('ran')")
        self.assertEqual(rejected.returncode, 2, rejected)
        self.assertEqual(rejected.stdout, "")
        self.assertIn("unrecognized arguments: --detach-after", rejected.stderr)
        self.assertEqual(self.job_files(), [])

    def test_inline_result_handles_stderr_noise_missing_json_and_exit_mismatch(self):
        # Noise before the final JSON line (e.g., lock-wait stderr) is ignored cleanly.
        noisy = self.root / "noisy.out"
        payload = {
            "ok": True,
            "summary": "cargo-check | exit 0",
            "counts": {"phases": 1, "exit_code": 0},
            "key_lines": ["locked exit 0 in 0.100s | wait 0.200s hold 0.100s"],
            "wall_s": 0.3,
            "log_path": str(self.logs / "cargo-a1b2.log"),
        }
        noisy.write_text("heavy lock busy: waiting\n" + json.dumps(payload) + "\n", encoding="utf-8")
        res = _inline_result("check", "cargo-a1b2", noisy, payload["log_path"], 0, time.monotonic())
        self.assertEqual(res, payload)

        # Missing JSON (e.g., supervisor failed to spawn runner with exit 126) does not crash.
        missing = self.root / "missing.out"
        missing.write_text("supervisor: Permission denied\n", encoding="utf-8")
        res_missing = _inline_result("check", "cargo-a1b2", missing, payload["log_path"], 126, time.monotonic())
        self.assertFalse(res_missing["ok"])
        self.assertEqual(res_missing["counts"], {"phases": 0, "exit_code": 126})
        self.assertIn("supervisor: Permission denied", res_missing["key_lines"])

        # Mismatched exit file vs JSON preserves the authoritative .exit code as a failure.
        res_mismatch = _inline_result("check", "cargo-a1b2", noisy, payload["log_path"], 137, time.monotonic())
        self.assertFalse(res_mismatch["ok"])
        self.assertEqual(res_mismatch["counts"]["exit_code"], 137)


@unittest.skipUnless(os.name == "posix", "bs-cargo and bs-lock require POSIX flock/wait4")
class PosixCargoDetachAfterTests(DetachAfterBase):
    def make_crate(self, name: str, lib_rs: str) -> Path:
        crate = self.root / name
        (crate / "src").mkdir(parents=True)
        (crate / "Cargo.toml").write_text(
            f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2021"\n',
            encoding="utf-8",
        )
        (crate / "src" / "lib.rs").write_text(lib_rs, encoding="utf-8")
        return crate

    def hold_lock(self) -> subprocess.Popen[str]:
        holder = subprocess.Popen(
            [sys.executable, "-c", HOLD, str(self.lock)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

        def stop() -> None:
            if holder.poll() is None:
                holder.kill()
            holder.wait()
            if holder.stdin:
                holder.stdin.close()
            if holder.stdout:
                holder.stdout.close()

        self.addCleanup(stop)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        return holder

    def test_inline_fast_success_check_and_two_phase_test(self):
        crate = self.make_crate("fast_ok", "#[test]\nfn works() { assert_eq!(2 + 2, 4); }\n")

        # 1-phase check finishes inline with compact JSON ChoreResult + exit 0.
        proc = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "--detach-after", "30s",
                            "check", "--offline", "-j1", cwd=crate)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertEqual(len(proc.stdout.splitlines()), 1, proc.stdout)
        obj = json.loads(proc.stdout)
        self.assertEqual(set(obj), RESULT_KEYS)
        self.assertTrue(obj["ok"], obj)
        self.assertEqual(obj["summary"], "cargo-check | exit 0")
        self.assertEqual(obj["counts"], {"phases": 1, "exit_code": 0})

        # Verify job .exit and .log remain consistent.
        log_path = Path(obj["log_path"])
        handle = log_path.stem
        self.assertTrue(handle.startswith("cargo-"), handle)
        self.assertEqual((self.jobs / f"{handle}.exit").read_text(encoding="utf-8").strip(), "0")
        self.assertEqual(log_path.read_text(encoding="utf-8").rstrip().splitlines()[-1],
                         "[done] cargo-check | exit 0")

        # 2-phase cargo test finishes inline with both compile + run phases recorded.
        proc_test = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "--detach-after", "30s",
                                 "test", "--offline", "-j1", "--lib", cwd=crate)
        self.assertEqual(proc_test.returncode, 0, proc_test.stdout + proc_test.stderr)
        self.assertEqual(proc_test.stderr, "")
        obj_test = json.loads(proc_test.stdout)
        self.assertTrue(obj_test["ok"], obj_test)
        self.assertEqual(obj_test["summary"], "cargo-test | exit 0")
        self.assertEqual(obj_test["counts"], {"phases": 2, "exit_code": 0})

    def test_inline_fast_failure_compile_and_test(self):
        # Compile error (1 phase, exit 101).
        bad_compile = self.make_crate("bad_compile", 'pub fn broken() -> u32 { "nope" }\n')
        proc = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "--detach-after", "30s",
                            "check", "--offline", "-j1", cwd=bad_compile)
        self.assertEqual(proc.returncode, 101, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertEqual(len(proc.stdout.splitlines()), 1, proc.stdout)
        obj = json.loads(proc.stdout)
        self.assertEqual(set(obj), RESULT_KEYS)
        self.assertFalse(obj["ok"])
        self.assertEqual(obj["summary"], "locked failed | cargo-check | exit 101")
        self.assertEqual(obj["counts"], {"phases": 1, "exit_code": 101})
        log_path = Path(obj["log_path"])
        handle = log_path.stem
        self.assertEqual((self.jobs / f"{handle}.exit").read_text(encoding="utf-8").strip(), "101")
        self.assertEqual(log_path.read_text(encoding="utf-8").rstrip().splitlines()[-1],
                         "[done] locked failed | cargo-check | exit 101")

        # Test failure (2 phases: compile ok, run exit 101).
        bad_test = self.make_crate("bad_test", '#[test]\nfn fails() { panic!("boom"); }\n')
        proc_t = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "--detach-after", "30s",
                              "test", "--offline", "-j1", "--lib", cwd=bad_test)
        self.assertEqual(proc_t.returncode, 101, proc_t.stdout + proc_t.stderr)
        self.assertEqual(proc_t.stderr, "")
        obj_t = json.loads(proc_t.stdout)
        self.assertFalse(obj_t["ok"])
        self.assertEqual(obj_t["summary"], "run failed | cargo-test | exit 101")
        self.assertEqual(obj_t["counts"], {"phases": 2, "exit_code": 101})

    def test_timeout_detach_keeps_running_and_wait_for_reports_completion(self):
        marker = self.root / "slow_ran.txt"
        crate = self.make_crate(
            "slow_ok",
            f"""
use std::fs::OpenOptions;
use std::io::Write;
use std::thread;
use std::time::Duration;

#[test]
fn slow_test() {{
    thread::sleep(Duration::from_millis(1500));
    let mut f = OpenOptions::new().create(true).append(true).open({json.dumps(str(marker))}).unwrap();
    writeln!(f, "done").unwrap();
}}
""",
        )
        # Pre-compile once so the test run phase (1.5s) deterministically outlasts --detach-after 300ms.
        pre = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "test", "--no-run", "--offline", "-j1",
                           "--lib", cwd=crate)
        self.assertEqual(pre.returncode, 0, pre.stdout + pre.stderr)

        t0 = time.monotonic()
        proc = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "--detach-after", "300ms",
                            "test", "--offline", "-j1", "--lib", cwd=crate)
        elapsed = time.monotonic() - t0
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertGreaterEqual(elapsed, 0.25)
        self.assertLess(elapsed, 1.3, f"blocked too long past 300ms deadline: {elapsed:.3f}s")

        lines = proc.stdout.splitlines()
        self.assertEqual(len(lines), 2, proc.stdout)
        self.assertRegex(lines[0], r"^DETACHED \| handle cargo-[0-9a-f]{4,} \| log /")
        handle = lines[0].split(" | ")[1].split()[1]
        log_path = Path(lines[0].split(" | log ", 1)[1])
        self.assertEqual(lines[1], f'resume: wait_for(job="{handle}") | wait-for --job {handle}')
        self.assertFalse((self.jobs / f"{handle}.exit").exists(), "should still be running at detach")

        # Detached job continues in its own session and wait_for(job=handle) reports its completion.
        done = wait_for(job=handle, timeout_s=30)
        self.assertTrue(done["ok"], done)
        self.assertEqual(done["counts"]["code"], 0)
        self.assertEqual(done["counts"]["target_exit"], 0)
        self.assertRegex(done["summary"], rf"^DONE pass \| job {handle} \| exit 0 \| ")
        self.assertEqual(done["key_lines"], ["summary: cargo-test | exit 0"])
        self.assertEqual(marker.read_text(encoding="utf-8"), "done\n")
        self.assertEqual((self.jobs / f"{handle}.exit").read_text(encoding="utf-8").strip(), "0")
        self.assertEqual(log_path.read_text(encoding="utf-8").rstrip().splitlines()[-1],
                         "[done] cargo-test | exit 0")

    def test_lock_queued_detach_completes_after_lock_released(self):
        crate = self.make_crate("queued_ok", "pub fn val() -> u32 { 7 }\n")
        holder = self.hold_lock()

        t0 = time.monotonic()
        proc = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "--detach-after", "300ms",
                            "check", "--offline", "-j1", cwd=crate)
        elapsed = time.monotonic() - t0
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertGreaterEqual(elapsed, 0.25)
        self.assertLess(elapsed, 2.0)

        lines = proc.stdout.splitlines()
        self.assertEqual(len(lines), 2, proc.stdout)
        self.assertRegex(lines[0], r"^DETACHED \| handle cargo-[0-9a-f]{4,} \| log /")
        handle = lines[0].split(" | ")[1].split()[1]
        log_path = Path(lines[0].split(" | log ", 1)[1])
        self.assertEqual(lines[1], f'resume: wait_for(job="{handle}") | wait-for --job {handle}')
        self.assertFalse((self.jobs / f"{handle}.exit").exists())

        # Release the heavy lock; the queued detached job acquires it and completes.
        holder.stdin.close()
        holder.wait(timeout=10)

        done = wait_for(job=handle, timeout_s=60)
        self.assertTrue(done["ok"], done)
        self.assertEqual(done["counts"]["code"], 0)
        self.assertEqual(done["counts"]["target_exit"], 0)
        self.assertRegex(done["summary"], rf"^DONE pass \| job {handle} \| exit 0 \| .* \| lock wait \d+s hold \d+s$")
        log_text = log_path.read_text(encoding="utf-8")
        self.assertIn("heavy lock busy:", log_text)
        self.assertEqual(log_text.rstrip().splitlines()[-1], "[done] cargo-check | exit 0")

    def test_deadline_boundary_race_and_python_api(self):
        crate = self.make_crate(
            "edge_ok",
            """
use std::thread;
use std::time::Duration;

#[test]
fn brief() {
    thread::sleep(Duration::from_millis(200));
}
""",
        )
        # Pre-compile once so runtime is near the 250ms boundary.
        pre = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "test", "--no-run", "--offline", "-j1",
                           "--lib", cwd=crate)
        self.assertEqual(pre.returncode, 0, pre.stdout + pre.stderr)

        proc = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "--detach-after", "250ms",
                            "test", "--offline", "-j1", "--lib", cwd=crate)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, "")
        if proc.stdout.startswith("DETACHED | "):
            handle = proc.stdout.splitlines()[0].split(" | ")[1].split()[1]
            done = wait_for(job=handle, timeout_s=30)
            self.assertTrue(done["ok"], done)
            self.assertEqual(done["counts"]["target_exit"], 0)
        else:
            obj = json.loads(proc.stdout)
            self.assertTrue(obj["ok"], obj)
            self.assertEqual(obj["counts"], {"phases": 2, "exit_code": 0})

        # Python API: inline completion and lock-queued detach.
        cwd = os.getcwd()
        os.chdir(crate)
        self.addCleanup(os.chdir, cwd)
        inline = bs_cargo("check", ["--offline", "-j1"], lock_path=self.lock, detach_after="30s")
        self.assertTrue(inline["ok"], inline)
        self.assertEqual(inline["counts"], {"phases": 1, "exit_code": 0})

        holder = self.hold_lock()
        detached = bs_cargo("check", ["--offline", "-j1"], lock_path=self.lock, detach_after=0.25)
        self.assertTrue(detached["ok"], detached)
        self.assertRegex(detached["summary"], r"^DETACHED \| handle cargo-[0-9a-f]{4,} \| log /")
        handle = detached["summary"].split(" | ")[1].split()[1]
        holder.stdin.close()
        holder.wait(timeout=10)
        finished = wait_for(job=handle, timeout_s=60)
        self.assertTrue(finished["ok"], finished)

    def test_foreground_plain_detach_and_bs_lock_unchanged(self):
        crate = self.make_crate("compat_ok", "pub fn ok() -> bool { true }\n")

        # Foreground bs-cargo unchanged.
        fg = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "check", "--offline", "-j1", cwd=crate)
        self.assertEqual(fg.returncode, 0, fg.stdout + fg.stderr)
        self.assertEqual(fg.stderr, "")
        fg_obj = json.loads(fg.stdout)
        self.assertEqual(set(fg_obj), RESULT_KEYS)
        self.assertTrue(fg_obj["ok"])
        self.assertEqual(fg_obj["summary"], "cargo-check | exit 0")
        self.assertEqual(fg_obj["counts"], {"phases": 1, "exit_code": 0})

        # Plain --detach bs-cargo unchanged.
        det = self.run_cli(BS_CARGO, "--lock-path", str(self.lock), "--detach", "check", "--offline", "-j1", cwd=crate)
        self.assertEqual(det.returncode, 0, det.stdout + det.stderr)
        self.assertEqual(det.stderr, "")
        d1, d2 = det.stdout.splitlines()
        self.assertRegex(d1, r"^DETACHED \| handle cargo-[0-9a-f]{4,} \| log /")
        handle = d1.split(" | ")[1].split()[1]
        self.assertEqual(d2, f'resume: wait_for(job="{handle}") | wait-for --job {handle}')
        self.assertTrue(wait_for(job=handle, timeout_s=60)["ok"])

        # bs-lock foreground and --detach unchanged.
        lock_fg = self.run_cli(BS_LOCK, "--lock-path", str(self.lock), "lbl", "--",
                               sys.executable, "-c", "print('hello')")
        self.assertEqual(lock_fg.returncode, 0, lock_fg.stdout + lock_fg.stderr)
        self.assertEqual(lock_fg.stderr, "")
        lock_obj = json.loads(lock_fg.stdout)
        self.assertEqual(set(lock_obj), RESULT_KEYS)
        self.assertTrue(lock_obj["ok"])
        self.assertEqual(lock_obj["summary"], "lbl | exit 0")
        self.assertEqual(lock_obj["counts"], {"phases": 1, "exit_code": 0})

        lock_det = self.run_cli(BS_LOCK, "--lock-path", str(self.lock), "--detach", "lbl", "--",
                                sys.executable, "-c", "print('hello')")
        self.assertEqual(lock_det.returncode, 0, lock_det.stdout + lock_det.stderr)
        self.assertEqual(lock_det.stderr, "")
        ld1, ld2 = lock_det.stdout.splitlines()
        self.assertRegex(ld1, r"^DETACHED \| handle lock-[0-9a-f]{4,} \| log /")
        lhandle = ld1.split(" | ")[1].split()[1]
        self.assertEqual(ld2, f'resume: wait_for(job="{lhandle}") | wait-for --job {lhandle}')
        self.assertTrue(wait_for(job=lhandle, timeout_s=30)["ok"])


if __name__ == "__main__":
    unittest.main()
