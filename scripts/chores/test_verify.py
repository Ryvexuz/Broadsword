"""check_suite light v2 (crate scope, compact output, lock modes) and verify, with a fake cargo on PATH."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import NAMES, _common, api, suite
from ._common import COMPACT_EXIT, BadOption, ChoreResult, Run, _win_command
from ._jobs import read_job
from .suite import _changed_crates, _light_steps, _scoped_steps, check_suite, compact_report, error_lines
from .test_publish import git, init
from .verify import main as verify_main, verify
from .wait import wait_for

ROOT = Path(__file__).resolve().parents[2]

# Records each invocation, then fails the subcommand named by FAKE_CARGO_FAIL with FAKE_CARGO_OUT[_FILE].
FAKE_CARGO = """import json, os, pathlib, sys
with open(os.environ["FAKE_CARGO_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1:2] == [os.environ.get("FAKE_CARGO_FAIL", "")]:
    out_file = os.environ.get("FAKE_CARGO_OUT_FILE", "")
    text = (pathlib.Path(out_file).read_text(encoding="utf-8")
            if out_file and os.path.isfile(out_file) else os.environ.get("FAKE_CARGO_OUT", ""))
    sys.stdout.write(text)
    sys.exit(101)
"""

HOLD = ("import fcntl, sys\nf = open(sys.argv[1], 'ab')\nfcntl.flock(f, fcntl.LOCK_EX)\n"
        "print('held', flush=True)\nsys.stdin.read()\n")

CLIPPY_HUMAN = """    Checking broadsword v0.1.0
error: unused variable: `x`
 --> crates/broadsword/src/lib.rs:3:9
  |
3 |     let x = 1;
  |         ^ help: if this is intentional, prefix it with an underscore: `_x`
  |
  = note: `-D unused-variables` implied by `-D warnings`

error[E0308]: mismatched types
  --> crates/broadsword-ui/src/main.rs:10:5
   |
10 |     1u8
   |     ^^^ expected `()`, found `u8`

error: could not compile `broadsword` (lib) due to 2 previous errors
"""

CHECK_SHORT = """crates/broadsword/src/lib.rs:3:9: error[E0425]: cannot find value `y` in this scope
crates/broadsword/src/lib.rs:4:1: warning: unused import: `std::fs`
error: could not compile `broadsword` (lib) due to 1 previous error
"""

TEST_FAILURES = """running 3 tests
test a::ok ... ok
test a::bad ... FAILED
test b::worse ... FAILED

failures:

---- a::bad stdout ----

thread 'a::bad' panicked at crates/broadsword/src/a.rs:12:5:
assertion `left == right` failed

failures:
    a::bad
    b::worse

test result: FAILED. 1 passed; 2 failed; 0 ignored; 0 measured; 0 filtered out

error: test failed, to rerun pass `-p broadsword --lib`
"""

UNITTEST_FAILURES = """F.E
======================================================================
ERROR: test_error (pkg.test_x.T.test_error)
----------------------------------------------------------------------
Traceback (most recent call last):
ValueError: bad
======================================================================
FAIL: test_failure (pkg.test_x.T.test_failure)
----------------------------------------------------------------------
AssertionError: broken
----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (failures=1, errors=1)
"""

FMT_DIFF = """Diff in /work/crates/broadsword/src/lib.rs:7:
-fn  x() {}
+fn x() {}
Diff in /work/crates/broadsword/src/b.rs at line 2:
"""

VERIFY_HEAD = r"^VERIFY (PASS|FAIL) \| steps \d+/\d+ \| crates: \S+ \| \d+s \| lock wait \d+s$"
LIGHT_HEAD = r"^LIGHT (PASS|FAIL) \| \d+/\d+ steps \| crates: \S+ \| \d+s \| lock (heavy|none) wait \d+s$"


class Base(unittest.TestCase):
    """A two-crate workspace like Broadsword's (broadsword-ui depends on broadsword) and a fake cargo."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.root / "repo"
        init(self.repo)
        (self.repo / "Cargo.toml").write_text(
            '[workspace]\nmembers = ["crates/broadsword", "crates/broadsword-ui"]\n')
        (self.repo / "Cargo.lock").write_text("# lock\n")
        for crate, deps in (("broadsword", ""), ("broadsword-ui", 'broadsword = { path = "../broadsword" }\n')):
            (self.repo / "crates" / crate / "src").mkdir(parents=True)
            (self.repo / "crates" / crate / "Cargo.toml").write_text(
                f'[package]\nname = "{crate}"\nversion = "0.1.0"\n\n[dependencies]\n{deps}')
            (self.repo / "crates" / crate / "src" / "lib.rs").write_text("pub fn f() {}\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "workspace")
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        if os.name == "nt":
            cargo_py = bin_dir / "fake_cargo.py"
            cargo_py.write_text(FAKE_CARGO, encoding="utf-8")
            cargo = bin_dir / "cargo.cmd"
            cargo.write_text(f'@echo off\r\n"{sys.executable}" -I -B "{cargo_py}" %*\r\nexit /b %ERRORLEVEL%\r\n',
                             encoding="utf-8")
        else:
            cargo = bin_dir / "cargo"
            cargo.write_text(f"#!{sys.executable}\n{FAKE_CARGO}", encoding="utf-8")
            cargo.chmod(0o755)
        self.calls = self.root / "cargo-calls.jsonl"
        self.fake_out = self.root / "fake-cargo-out.txt"
        self.logs = self.root / "logs"
        env = {k: v for k, v in os.environ.items()
               if k not in ("BS_HEAVY_LOCK_FD", "BS_HEAVY_LOCK_ID", "BS_LOCK_WAIT_S", "FAKE_CARGO_FAIL",
                            "FAKE_CARGO_OUT", "FAKE_CARGO_OUT_FILE", "CARGO_TARGET_DIR")}
        env.update(PATH=str(bin_dir) + os.pathsep + env.get("PATH", ""), FAKE_CARGO_LOG=str(self.calls),
                   BS_CHORES_JOB_DIR=str(self.root / "jobs"), BS_CHORES_LOG_DIR=str(self.logs),
                   BS_USAGE_LOG=str(self.root / "usage.jsonl"))
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.lock = self.root / "heavy.lock"

    def touch(self, *paths):
        for path in paths:
            target = self.repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("// changed\n")

    def cargo_calls(self):
        if not self.calls.exists():
            return []
        return [json.loads(line) for line in self.calls.read_text().splitlines()]

    def cargo_fails(self, subcommand, output=""):
        self.fake_out.write_text(output, encoding="utf-8")
        os.environ.update(FAKE_CARGO_FAIL=subcommand, FAKE_CARGO_OUT_FILE=str(self.fake_out))

    def cli(self, module, *args):
        return subprocess.run([sys.executable, "-B", "-m", module, *args], cwd=ROOT, capture_output=True,
                              text=True, env=os.environ.copy(), timeout=120)


class CrateScopeTests(Base):
    def test_crate_mapping(self):
        self.assertEqual(_changed_crates(self.repo, ["crates/broadsword-ui/src/lib.rs"]), ["broadsword-ui"])
        self.assertEqual(_changed_crates(self.repo, ["crates/broadsword/src/lib.rs"]),
                         ["broadsword", "broadsword-ui"])
        self.assertEqual(_changed_crates(self.repo, ["crates/broadsword/Cargo.toml", "docs/x.md"]),
                         ["broadsword", "broadsword-ui"])
        self.assertEqual(_changed_crates(self.repo, ["docs/x.md", "scripts/chores/suite.py"]), [])
        for path in ("Cargo.lock", "Cargo.toml", ".cargo/config.toml", "rust-toolchain.toml", "rust-toolchain",
                     "native/manifest.toml", "broadsword.toml", "crates/gone/src/lib.rs", "crates/README.md"):
            with self.subTest(path=path):
                self.assertIsNone(_changed_crates(self.repo, ["crates/broadsword-ui/src/lib.rs", path]))
        self.assertIsNone(_changed_crates(self.repo, None))

    def test_scoped_commands(self):
        paths = ["crates/broadsword-ui/src/lib.rs"]
        self.assertEqual(_scoped_steps(self.repo, paths, ["broadsword-ui"]), [
            ("fmt", ["cargo", "fmt", "--check", "-p", "broadsword-ui"]),
            ("clippy", ["cargo", "clippy", "--locked", "--all-targets", "-p", "broadsword-ui", "--", "-D", "warnings"]),
            ("check", ["cargo", "check", "--locked", "--offline", "-p", "broadsword-ui"]),
            ("rust", ["cargo", "test", "--locked", "--offline", "-p", "broadsword-ui", "-j", "2"]),
        ])
        both = _scoped_steps(self.repo, ["crates/broadsword/src/lib.rs"], ["broadsword", "broadsword-ui"])
        self.assertEqual(both[3][1], ["cargo", "test", "--locked", "--offline", "-p", "broadsword",
                                      "-p", "broadsword-ui", "-j", "2"])
        # No crate touched: no Clippy/check/Rust tests, fmt still runs; Python selection is light mode's.
        docs = ["docs/notes.md"]
        self.assertEqual(_scoped_steps(self.repo, docs, []), _light_steps(self.repo, docs))
        self.assertEqual([name for name, _ in _scoped_steps(self.repo, docs, [])], ["fmt"])

    def test_check_suite_changed_scope_runs_scoped_cargo(self):
        self.touch("crates/broadsword-ui/src/lib.rs")
        result = check_suite(self.repo, light=True, scope="changed", lock=False, log_dir=self.logs)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.cargo_calls(), [
            ["fmt", "--check", "-p", "broadsword-ui"],
            ["clippy", "--locked", "--all-targets", "-p", "broadsword-ui", "--", "-D", "warnings"],
            ["check", "--locked", "--offline", "-p", "broadsword-ui"],
            ["test", "--locked", "--offline", "-p", "broadsword-ui", "-j", "2"],
        ])
        self.assertIn("light scope: crates broadsword-ui", result["key_lines"])
        self.assertNotIn(COMPACT_EXIT, result["counts"])  # Not compact: the usual result.

    def test_lockfile_change_uses_workspace_commands(self):
        (self.repo / "Cargo.lock").write_text("# changed\n")
        self.touch("crates/broadsword-ui/src/lib.rs")
        result = check_suite(self.repo, light=True, scope="changed", lock=False, log_dir=self.logs)
        self.assertIn("light scope: workspace", result["key_lines"])
        calls = self.cargo_calls()
        self.assertEqual(calls[:4], [["fmt", "--check"], ["clippy", "--locked", "--all-targets", "--", "-D", "warnings"],
                                     ["build", "--locked", "--offline", "-p", "broadsword", "-j", "2"],
                                     ["test", "--locked", "--offline", "-p", "broadsword", "-j", "2"]])

    def test_workspace_scope_is_todays_light_mode(self):
        self.touch("crates/broadsword-ui/src/lib.rs")
        default = check_suite(self.repo, light=True, lock=False, log_dir=self.logs)
        default_calls = self.cargo_calls()
        self.calls.unlink()
        explicit = check_suite(self.repo, light=True, scope="workspace", lock=False, log_dir=self.logs)
        self.assertEqual(self.cargo_calls(), default_calls)
        self.assertEqual(default_calls[2], ["build", "--locked", "--offline", "-p", "broadsword", "-j", "2"])
        self.assertEqual(explicit["key_lines"], default["key_lines"])
        self.assertFalse(any(line.startswith("light scope") for line in default["key_lines"]))


class ErrorLineTests(unittest.TestCase):
    def test_compiler_errors_human_and_short(self):
        self.assertEqual(error_lines(CLIPPY_HUMAN), [
            "crates/broadsword/src/lib.rs:3: error: unused variable: `x`",
            "crates/broadsword-ui/src/main.rs:10: error[E0308]: mismatched types",
        ])
        self.assertEqual(error_lines(CHECK_SHORT), [
            "crates/broadsword/src/lib.rs:3: error[E0425]: cannot find value `y` in this scope",
        ])
        # An error without a location keeps its message; summary noise is dropped.
        self.assertEqual(error_lines("error: no matching package named `nope` found\n"
                                     "error: aborting due to 1 previous error\n"),
                         ["error: no matching package named `nope` found"])

    def test_test_failures(self):
        self.assertEqual(error_lines(TEST_FAILURES), [
            "FAILED a::bad", "FAILED b::worse",
            "crates/broadsword/src/a.rs:12: a::bad panicked: assertion `left == right` failed",
        ])
        self.assertEqual(error_lines(UNITTEST_FAILURES), ["ERROR: test_error (pkg.test_x.T.test_error)",
                                                          "FAIL: test_failure (pkg.test_x.T.test_failure)"])

    def test_rustfmt_diff(self):
        self.assertEqual(error_lines(FMT_DIFF), ["/work/crates/broadsword/src/lib.rs:7: rustfmt would reformat",
                                                 "/work/crates/broadsword/src/b.rs:2: rustfmt would reformat"])


class CompactTests(Base):
    def compact(self, **kwargs):
        return check_suite(self.repo, light=True, scope="changed", compact=True, lock_mode="none",
                           log_dir=self.logs, **kwargs)

    def test_compact_pass(self):
        self.touch("crates/broadsword-ui/src/lib.rs")
        result = self.compact()
        self.assertTrue(result["ok"], result)
        lines = result["key_lines"]
        self.assertRegex(lines[0], LIGHT_HEAD)
        self.assertTrue(lines[0].startswith("LIGHT PASS | 4/4 steps | crates: broadsword-ui | "), lines)
        self.assertTrue(lines[0].endswith("| lock none wait 0s"), lines)
        self.assertEqual(lines[1:], [f"log: {result['log_path']}"])
        self.assertEqual(result["counts"][COMPACT_EXIT], 0)
        self.assertEqual(result["summary"], "4/4 checks passed | Rust 0 passed, 0 failed, 0 ignored")
        # The full output stays in the log, which ends with the compact lines.
        log = Path(result["log_path"]).read_text()
        self.assertIn("[clippy] $ cargo clippy", log)
        self.assertEqual(log.rstrip().splitlines()[-2:], lines)

    def test_compact_fail_runs_all_steps_without_stop(self):
        self.touch("crates/broadsword/src/lib.rs")
        self.cargo_fails("clippy", CLIPPY_HUMAN)
        result = self.compact()
        self.assertFalse(result["ok"])
        self.assertEqual(result["key_lines"], [
            result["key_lines"][0], "failed: clippy",
            "crates/broadsword/src/lib.rs:3: error: unused variable: `x`",
            "crates/broadsword-ui/src/main.rs:10: error[E0308]: mismatched types",
            f"log: {result['log_path']}"])
        self.assertTrue(result["key_lines"][0].startswith("LIGHT FAIL | 3/4 steps | crates: broadsword,broadsword-ui"))
        self.assertEqual(result["counts"][COMPACT_EXIT], 1)
        self.assertEqual(len(self.cargo_calls()), 4)

    def test_max_errors_truncation(self):
        self.touch("crates/broadsword/src/lib.rs")
        self.cargo_fails("test", "".join(f"test t::case{i} ... FAILED\n" for i in range(7)))
        result = self.compact(max_errors=3)
        self.assertEqual(result["key_lines"][1:], ["failed: rust", "FAILED t::case0", "FAILED t::case1",
                                                   "FAILED t::case2", "+4 more error lines in log",
                                                   f"log: {result['log_path']}"])
        none = self.compact(max_errors=0)
        self.assertEqual(none["key_lines"][1:], ["failed: rust", "+7 more error lines in log",
                                                 f"log: {none['log_path']}"])

    def test_unparseable_failure_uses_step_diagnostic(self):
        run = Run("t", self.logs)
        run.step_results = [("fmt", 0, ""), ("clippy", 3, "boom happened\n")]
        run.fail("clippy", "boom happened")
        result = ChoreResult(ok=False, summary="", counts={}, key_lines=[], wall_s=1.4, log_path="L")
        lines, code = compact_report("LIGHT", result, run, total=4, crates="workspace", lock_mode="heavy",
                                     max_errors=10)
        self.assertEqual(lines, ["LIGHT FAIL | 1/4 steps | crates: workspace | 1s | lock heavy wait 0s",
                                 "failed: clippy", "clippy: boom happened", "log: L"])
        self.assertEqual(code, 1)

    def test_compact_cli_plain_text_and_exit_codes(self):
        self.touch("crates/broadsword-ui/src/lib.rs")
        base = ["check_suite", str(self.repo), "--light", "--compact", "--scope", "changed", "--lock-mode", "none",
                "--log-dir", str(self.logs)]
        passed = self.cli("scripts.chores.suite", *base)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertRegex(passed.stdout.splitlines()[0], LIGHT_HEAD)
        self.assertTrue(passed.stdout.splitlines()[-1].startswith("log: "))
        self.cargo_fails("check", CHECK_SHORT)
        failed = self.cli("scripts.chores.suite", *base)
        self.assertEqual(failed.returncode, 1, failed.stderr)
        self.assertEqual(failed.stdout.splitlines()[1:3], [
            "failed: check", "crates/broadsword/src/lib.rs:3: error[E0425]: cannot find value `y` in this scope"])
        # Lock setup error (a bad BS_LOCK_WAIT_S) exits 125.
        setup = subprocess.run([sys.executable, "-B", "-m", "scripts.chores.suite", *base[:-4], "--lock-mode", "heavy",
                                "--lock-path", str(self.lock), "--log-dir", str(self.logs)], cwd=ROOT,
                               capture_output=True, text=True, env={**os.environ, "BS_LOCK_WAIT_S": "soon"}, timeout=120)
        self.assertEqual(setup.returncode, 125, setup.stdout + setup.stderr)
        self.assertEqual(setup.stdout.splitlines()[1:3], [
            "failed: lock wait", "lock wait: BS_LOCK_WAIT_S='soon' is not a number of seconds; unset it to wait forever"])

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("flock"), "requires Linux flock")
    def test_lock_give_up_exits_125_with_resume_line(self):
        holder = subprocess.Popen([sys.executable, "-c", HOLD, str(self.lock)], stdin=subprocess.PIPE,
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
        self.touch("crates/broadsword-ui/src/lib.rs")
        with redirect_stderr(io.StringIO()):
            result = check_suite(self.repo, light=True, scope="changed", compact=True, lock_path=self.lock,
                                 lock_wait_s=0, stop_on_failure=True, log_dir=self.logs)
        self.assertEqual(result["counts"][COMPACT_EXIT], 125, result)
        lines = result["key_lines"]
        self.assertTrue(lines[0].startswith("LIGHT FAIL | 1/4 steps | crates: broadsword-ui |"), lines)
        self.assertRegex(lines[0], r"\| lock heavy wait \d+s$")
        self.assertEqual(lines[1], "failed: clippy")
        self.assertTrue(lines[2].startswith("clippy: gave up after "), lines)
        self.assertTrue(lines[3].startswith("resume: wait_for(lock="), lines)
        self.assertEqual(self.cargo_calls(), [["fmt", "--check", "-p", "broadsword-ui"]])

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("flock"), "requires Linux flock")
    def test_lock_wait_is_reported(self):
        import threading
        holder = subprocess.Popen([sys.executable, "-c", HOLD, str(self.lock)], stdin=subprocess.PIPE,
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
        release = threading.Timer(1.6, holder.stdin.close)  # EOF on stdin: the holder exits, releasing the lock.
        release.start()

        def cancel_release():
            release.cancel()
            release.join()
        self.addCleanup(cancel_release)
        self.touch("crates/broadsword-ui/src/lib.rs")
        with redirect_stderr(io.StringIO()):
            result = check_suite(self.repo, light=True, scope="changed", compact=True, lock_path=self.lock,
                                 log_dir=self.logs)
        self.assertTrue(result["ok"], result)
        waited = int(re.search(r"\| lock heavy wait (\d+)s$", result["key_lines"][0])[1])
        self.assertGreaterEqual(waited, 1, result["key_lines"])
        self.assertLess(waited, 30, result["key_lines"])

    def test_detach_compact_exits_75_and_default_detach_argv_unchanged(self):
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "n.md").write_text("x\n")
        out = self.cli("scripts.chores.suite", "check_suite", str(self.repo), "--light", "--compact",
                       "--lock-mode", "none", "--detach", "--log-dir", str(self.logs))
        self.assertEqual(out.returncode, 75, out.stderr)
        handle = re.match(r"^DETACHED \| handle (chk-\w+) \| log ", out.stdout)[1]
        self.assertIn("--compact", read_job(handle)["args"])
        done = wait_for(job=handle, timeout_s=120)
        self.assertTrue(done["ok"], done)
        self.assertRegex(done["key_lines"][0], r"^summary: LIGHT PASS \| 1/1 steps \| crates: workspace \|")
        plain = check_suite(self.repo, light=True, lock=False, detach=True, log_dir=self.logs)
        self.assertNotIn(COMPACT_EXIT, plain["counts"])
        args = read_job(plain["summary"].split()[3])["args"]
        self.assertFalse({"--compact", "--scope", "--max-errors", "--lock-mode"} & set(args), args)
        wait_for(job=plain["summary"].split()[3], timeout_s=120)


class DefaultsUnchangedTests(Base):
    def test_light_default_result_and_json_cli(self):
        self.touch("crates/broadsword-ui/src/lib.rs")
        result = check_suite(self.repo, light=True, lock=False, log_dir=self.logs)
        self.assertEqual(set(result), {"ok", "summary", "counts", "key_lines", "wall_s", "log_path"})
        self.assertEqual(result["summary"], "4/4 checks passed | Rust 0 passed, 0 failed, 0 ignored")
        self.assertEqual(result["counts"], {"light_changed": 1, "rust_passed": 0, "rust_failed": 0, "rust_ignored": 0})
        self.assertRegex(result["key_lines"][0], r"^light: fmt, clippy, build, rust \(base [0-9a-f]{12}\)$")
        self.cargo_fails("clippy", CLIPPY_HUMAN)
        out = self.cli("scripts.chores.suite", "check_suite", str(self.repo), "--light", "--no-lock",
                       "--log-dir", str(self.logs))
        self.assertEqual(out.returncode, 1)
        obj = json.loads(out.stdout)
        self.assertEqual(obj["summary"], "clippy failed | 3/4 checks passed | Rust 0 passed, 0 failed, 0 ignored")
        self.assertNotIn(COMPACT_EXIT, obj["counts"])

    def test_v2_flags_ignored_without_light(self):
        calls = []
        with patch.object(suite, "_suite", lambda run, worktree, steps, *rest: calls.append((run, steps, rest)) or {}):
            check_suite(self.repo, log_dir=self.logs)
            check_suite(self.repo, log_dir=self.logs, compact=True, scope="changed", lock_mode="none", max_errors=3)
        (plain_run, plain_steps, plain_rest), (run, steps, rest) = calls
        self.assertEqual(steps, plain_steps)
        self.assertEqual(rest, plain_rest)  # Same lock, target and wait arguments.
        self.assertEqual(plain_run.lines, [])
        self.assertEqual(run.lines, ["light v2 options ignored without light: compact, max_errors=3, "
                                     "scope='changed', lock_mode='none'"])

    def test_invalid_options_rejected(self):
        for kwargs in (dict(scope="crate"), dict(lock_mode="shared"), dict(lock_mode="light"),
                       dict(max_errors=-1)):
            with self.subTest(**kwargs), self.assertRaises(BadOption):
                check_suite(self.repo, light=True, log_dir=self.logs, **kwargs)
        with self.assertRaisesRegex(BadOption, "Lazlo"):
            check_suite(self.repo, light=True, lock_mode="shared")
        with self.assertRaises(BadOption):
            verify(self.repo, scope="everything")
        self.assertEqual(self.cargo_calls(), [])
        out = self.cli("scripts.chores.suite", "check_suite", str(self.repo), "--light", "--lock-mode", "shared")
        self.assertEqual(out.returncode, 2)
        self.assertEqual(out.stdout, "")
        self.assertIn("ERROR | lock_mode='shared' is not available", out.stderr)
        bad = self.cli("scripts.chores.verify", str(self.repo), "--scope", "crate")
        self.assertEqual(bad.returncode, 2)
        bad = self.cli("scripts.chores.verify", str(self.repo), "--max-errors", "-2")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("ERROR | max_errors", bad.stderr)


class VerifyTests(Base):
    def test_exported(self):
        self.assertIn("verify", NAMES)
        self.assertIs(api.verify, verify)

    def test_pass_header_and_log(self):
        self.touch("crates/broadsword-ui/src/lib.rs")
        result = verify(self.repo, lock=False, log_dir=self.logs)
        self.assertTrue(result["ok"], result)
        self.assertRegex(result["summary"], VERIFY_HEAD)
        self.assertTrue(result["summary"].startswith("VERIFY PASS | steps 4/4 | crates: broadsword-ui | "))
        self.assertEqual(result["key_lines"], [result["summary"], f"log: {result['log_path']}"])
        self.assertEqual(result["counts"][COMPACT_EXIT], 0)
        self.assertTrue(Path(result["log_path"]).name.startswith("verify-"))
        self.assertEqual(Path(result["log_path"]).read_text().rstrip().splitlines()[-2:], result["key_lines"])

    def test_stops_at_first_failing_step(self):
        self.touch("crates/broadsword/src/lib.rs")
        self.cargo_fails("clippy", CLIPPY_HUMAN)
        result = verify(self.repo, lock=False, log_dir=self.logs, max_errors=1)
        self.assertFalse(result["ok"])
        self.assertEqual(result["key_lines"][0].split(" | ")[:3],
                         ["VERIFY FAIL", "steps 1/4", "crates: broadsword,broadsword-ui"])
        self.assertEqual(result["key_lines"][1:], [
            "failed: clippy", "crates/broadsword/src/lib.rs:3: error: unused variable: `x`",
            "+1 more error lines in log", f"log: {result['log_path']}"])
        self.assertEqual([call[0] for call in self.cargo_calls()], ["fmt", "clippy"])

    def test_test_failure_and_workspace_scope(self):
        self.touch("crates/broadsword-ui/src/lib.rs")
        self.cargo_fails("test", TEST_FAILURES)
        result = verify(self.repo, scope="workspace", lock=False, log_dir=self.logs)
        self.assertTrue(result["summary"].startswith("VERIFY FAIL | steps 3/4 | crates: workspace | "), result)
        self.assertEqual(result["key_lines"][1:5], ["failed: rust", "FAILED a::bad", "FAILED b::worse",
                                                    "crates/broadsword/src/a.rs:12: a::bad panicked: "
                                                    "assertion `left == right` failed"])
        self.assertEqual(self.cargo_calls()[-1], ["test", "--locked", "--offline", "-p", "broadsword", "-j", "2"])

    def test_no_light_runs_full_suite_steps(self):
        self.cargo_fails("fmt", FMT_DIFF)
        result = verify(self.repo, light=False, lock=False, log_dir=self.logs)
        self.assertTrue(result["summary"].startswith("VERIFY FAIL | steps 0/5 | crates: workspace | "), result)
        self.assertEqual(result["key_lines"][1:3], ["failed: fmt", "/work/crates/broadsword/src/lib.rs:7: "
                                                                   "rustfmt would reformat"])

    def test_cli_exit_codes(self):
        self.touch("crates/broadsword-ui/src/lib.rs")
        args = [str(self.repo), "--no-lock", "--log-dir", str(self.logs)]
        passed = self.cli("scripts.chores.verify", *args)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertRegex(passed.stdout.splitlines()[0], VERIFY_HEAD)
        self.cargo_fails("fmt", FMT_DIFF)
        failed = self.cli("scripts.chores.verify", *args)
        self.assertEqual(failed.returncode, 1, failed.stderr)
        self.assertEqual(failed.stdout.splitlines()[1], "failed: fmt")
        bin_verify = str(ROOT / "scripts" / "chores" / "bin" / "bs-verify")
        wrapper_cmd = [sys.executable, "-B", bin_verify, *args] if os.name == "nt" else [bin_verify, *args]
        wrapper = subprocess.run(wrapper_cmd, capture_output=True, text=True, timeout=120)
        self.assertEqual(wrapper.returncode, 1)
        self.assertEqual(wrapper.stdout.splitlines()[1], "failed: fmt")
        os.environ["BS_LOCK_WAIT_S"] = "-1"
        locked = self.cli("scripts.chores.verify", str(self.repo), "--lock-path", str(self.lock),
                          "--log-dir", str(self.logs))
        self.assertEqual(locked.returncode, 125, locked.stdout + locked.stderr)
        self.assertEqual(locked.stdout.splitlines()[1], "failed: lock wait")
        del os.environ["BS_LOCK_WAIT_S"]
        out = io.StringIO()
        with redirect_stdout(out):
            code = verify_main([*args[:1], "--detach", "--no-lock", "--log-dir", str(self.logs)])
        self.assertEqual(code, 75)
        handle = re.match(r"^DETACHED \| handle (ver-\w+) \| log ", out.getvalue())[1]
        self.assertEqual(wait_for(job=handle, timeout_s=120)["counts"]["target_exit"], 1)

    def test_detach_handle_and_log_ends_with_summary(self):
        self.touch("crates/broadsword-ui/src/lib.rs")
        self.cargo_fails("check", CHECK_SHORT)
        started = verify(self.repo, detach=True, lock=False, log_dir=self.logs)
        self.assertTrue(started["ok"], started)
        self.assertEqual(started["counts"][COMPACT_EXIT], 75)
        match = re.match(r"^DETACHED \| handle (ver-\w+) \| log (.+)$", started["summary"])
        self.assertIsNotNone(match, started)
        handle, log = match[1], Path(match[2])
        self.assertEqual(started["key_lines"][1], f'resume: wait_for(job="{handle}") | wait-for --job {handle}')
        done = wait_for(job=handle, timeout_s=120)
        self.assertFalse(done["ok"])
        self.assertEqual(done["counts"]["target_exit"], 1)
        self.assertTrue(done["key_lines"][0].startswith("summary: VERIFY FAIL | steps 2/4 | crates: broadsword-ui"),
                        done)
        tail = log.read_text().rstrip().splitlines()[-4:]
        self.assertTrue(tail[0].startswith("VERIFY FAIL | steps 2/4 | crates: broadsword-ui | "), tail)
        self.assertEqual(tail[1:], ["failed: check",
                                    "crates/broadsword/src/lib.rs:3: error[E0425]: cannot find value `y` in this scope",
                                    f"log: {log}"])

    def test_win_command_resolves_bare_name_from_env_path(self):
        calls = []

        def fake_which(cmd, path=None):
            calls.append((cmd, path))
            return r"C:\tmp\bin\cargo.cmd" if cmd == "cargo" else None

        with patch.object(_common.os, "name", "nt"), \
                patch.object(_common.shutil, "which", side_effect=fake_which):
            self.assertEqual(
                _win_command(["cargo", "fmt", "--check"], {"Path": r"C:\tmp\bin"}),
                [r"C:\tmp\bin\cargo.cmd", "fmt", "--check"],
            )
            self.assertEqual(calls, [("cargo", r"C:\tmp\bin")])
            # Commands that already carry a directory component are left untouched.
            rel = ["sub/cargo", "fmt"]
            self.assertEqual(_win_command(rel, {"PATH": r"C:\tmp\bin"}), rel)
            self.assertEqual(len(calls), 1)
            # Missing commands fall through unchanged so Popen reports FileNotFoundError as usual.
            self.assertEqual(_win_command(["nope", "--version"], None), ["nope", "--version"])
            self.assertEqual(calls[-1], ("nope", None))


if __name__ == "__main__":
    unittest.main()
