from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import suite
from ._common import Run
from .suite import _changed, _counts, _light_steps, _step_needs_lock, _steps, _suite, check_suite
from .test_publish import git, init


_HOLD_LOCK = """import fcntl, sys
f = open(sys.argv[1], 'ab'); fcntl.flock(f, fcntl.LOCK_EX)
print('held', flush=True); sys.stdin.read()
"""


class SuiteTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_diagnostics_and_continue(self):
        steps = [
            ("fmt", [sys.executable, "-c", "raise SystemExit('format broken')"]),
            ("scripts", [sys.executable, "-c", "import os; print(os.environ['CARGO_TARGET_DIR'])"]),
        ]
        with patch.dict(os.environ, BS_CHORES_LOG_DIR=str(self.root)):
            run = Run("test", None)
        result = _suite(run, self.root, steps, "my-target", False, False, "unused")
        self.assertEqual(run.path.parent, self.root)
        self.assertFalse(result["ok"])
        self.assertEqual(result["key_lines"], ["fmt: format broken", "build/bin/broadsword missing",
                                               "projects/forge missing"])
        self.assertIn("my-target", run.path.read_text())
        stopped = _suite(Run("test", self.root), self.root, steps, None, True, False, "unused")
        self.assertFalse(stopped["ok"])
        self.assertNotIn("[scripts]", Path(stopped["log_path"]).read_text())

    def test_real_unittest_failure_and_error(self):
        (self.root / "test_sample.py").write_text(
            "import sys, unittest\nprint('fatal: git', file=sys.stderr)\n"
            "print('error: cargo', file=sys.stderr)\nclass Sample(unittest.TestCase):\n"
            "    def test_failure(self): self.fail('broken')\n"
            "    def test_error(self): raise ValueError('bad')\n")
        result = _suite(Run("test", self.root), self.root,
                        [("scripts", [sys.executable, "-I", "-B", "-m", "unittest", "discover"])],
                        None, False, False, "unused")
        self.assertFalse(result["ok"])
        self.assertIn("scripts: ERROR: test_error", result["key_lines"][0])
        self.assertEqual(result["counts"]["scripts_ran"], 2)
        self.assertEqual(result["counts"]["python_failures"], 1)
        self.assertEqual(result["counts"]["python_errors"], 1)

    def test_step_needs_lock_classification(self):
        self.assertFalse(_step_needs_lock("fmt", ["cargo", "fmt", "--check"]))
        self.assertFalse(_step_needs_lock("scripts", [sys.executable, "-m", "unittest"]))
        self.assertFalse(_step_needs_lock("clients", [sys.executable, "-m", "unittest"]))
        self.assertFalse(_step_needs_lock("custom", ["cargo", "fmt", "--check"]))
        self.assertTrue(_step_needs_lock("clippy", ["cargo", "clippy", "--locked"]))
        self.assertTrue(_step_needs_lock("build", ["cargo", "build", "--locked"]))
        self.assertTrue(_step_needs_lock("rust", ["cargo", "test", "--locked"]))
        self.assertTrue(_step_needs_lock("custom", ["cargo", "build", "-p", "broadsword"]))
        self.assertTrue(_step_needs_lock("custom", ["cargo", "clippy"]))
        self.assertTrue(_step_needs_lock("custom", ["cargo", "test"]))

    @unittest.skipUnless(shutil.which("flock"), "requires flock")
    def test_lock_held_only_on_heavy_steps_with_missing_layout(self):
        lock = str(self.root / "build.lock")
        probe = ("import subprocess, sys; "
                 "p = subprocess.run(['flock', '-n', sys.argv[1], 'true']); "
                 "sys.exit(p.returncode != int(sys.argv[2]))")
        steps = [
            ("fmt", [sys.executable, "-c", probe, lock, "0"]),
            ("clippy", [sys.executable, "-c", probe, lock, "1"]),
            ("build", [sys.executable, "-c", probe, lock, "1"]),
            ("rust", [sys.executable, "-c", probe, lock, "1"]),
            ("scripts", [sys.executable, "-c", probe, lock, "0"]),
            ("clients", [sys.executable, "-c", probe, lock, "0"]),
        ]
        result = _suite(Run("test", self.root), self.root, steps, None, False, True, lock)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["summary"], "6/6 checks passed | Rust 0 passed, 0 failed, 0 ignored")
        self.assertIn("projects/forge missing", result["key_lines"])
        unlocked = [(name, [sys.executable, "-c", probe, lock, "0"])
                    for name in ("clippy", "build", "rust")]
        no_lock_result = _suite(Run("test", self.root), self.root, unlocked, None, False, False, lock)
        self.assertTrue(no_lock_result["ok"], no_lock_result)

    @unittest.skipUnless(shutil.which("flock"), "requires flock")
    def test_non_heavy_steps_do_not_wait_on_busy_heavy_lock(self):
        lock = self.root / "heavy.lock"
        holder = subprocess.Popen([sys.executable, "-c", _HOLD_LOCK, str(lock)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        def stop():
            if holder.poll() is None:
                holder.kill()
            holder.communicate()
        self.addCleanup(stop)
        self.assertEqual(holder.stdout.readline().strip(), "held")

        clean_env = {k: v for k, v in os.environ.items()
                     if k not in ("BS_HEAVY_LOCK_FD", "BS_HEAVY_LOCK_ID", "BS_LOCK_WAIT_S")}
        with patch.dict(os.environ, clean_env, clear=True):
            pass_cmd = [sys.executable, "-c", "pass"]
            non_heavy = [("fmt", pass_cmd), ("scripts", pass_cmd), ("clients", pass_cmd)]
            ok_result = _suite(Run("non-heavy", self.root), self.root, non_heavy,
                               None, False, True, lock, lock_wait_s=0)
            self.assertTrue(ok_result["ok"], ok_result)
            self.assertEqual(ok_result["summary"], "3/3 checks passed")

            for name in ("clippy", "build", "rust"):
                with self.subTest(step=name):
                    with redirect_stderr(io.StringIO()):
                        blocked = _suite(Run(name, self.root), self.root, [(name, pass_cmd)],
                                         None, False, True, lock, lock_wait_s=0)
                    self.assertFalse(blocked["ok"], blocked)
                    if sys.platform == "linux":
                        self.assertTrue(blocked["key_lines"][0].startswith(f"{name}: gave up after "),
                                        blocked["key_lines"])
                        self.assertIn(f"held by pid {holder.pid}", blocked["key_lines"][0])

    def test_rust_diagnostics_before_noise(self):
        from ._common import diagnostic
        noise = "fatal: git\nTraceback (most recent call last):\n"
        self.assertEqual(diagnostic(noise + "error[E0308]: mismatched types"), "error[E0308]: mismatched types")
        self.assertEqual(diagnostic(noise + "error: test failed\nthread panicked at src/lib.rs"),
                         "thread panicked at src/lib.rs")

    def test_totals(self):
        counts = {}
        _counts(counts, "rust", "test result: ok. 4 passed; 0 failed; 1 ignored;\n"
                "test result: FAILED. 10 passed; 2 failed; 0 ignored;")
        self.assertEqual(counts, dict(rust_passed=14, rust_failed=2, rust_ignored=1))
        for suite in ("scripts", "clients"):
            _counts(counts, suite, "Ran 262 tests in 84.192s\n\nOK (skipped=19)\n")
        self.assertEqual(counts["python_ran"], 524)
        self.assertEqual(counts["python_skipped"], 38)


class LightModeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.root / "repo"
        init(self.repo)
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        for package in ("chores", "other"):
            (self.repo / "scripts" / package).mkdir(parents=True)
            (self.repo / "scripts" / package / "__init__.py").write_text("")
        # Only chores holds its own tests; other is a package whose tests live elsewhere.
        (self.repo / "scripts" / "chores" / "test_x.py").write_text("")
        (self.repo / "scripts" / "plain").mkdir()

    def names(self, paths):
        return [(name, args[args.index("-s") + 1:] if "-s" in args else args[:2])
                for name, args in _light_steps(self.repo, paths)]

    def test_default_steps_unchanged(self):
        self.assertEqual([name for name, _ in _steps()], ["fmt", "clippy", "rust", "scripts", "clients"])
        self.assertEqual(_steps()[3][1][-3:], ["discover", "-s", "scripts"])
        self.assertEqual(_steps()[4][1][-3:], ["discover", "-s", "clients"])

    def test_no_rust_skips_clippy_and_build(self):
        fmt_only = [("fmt", ["cargo", "fmt"])]
        self.assertEqual(self.names([]), fmt_only)
        doc_paths = ["docs/notes.md", "docs/adr/0001-x.md", "evidence/run.md", "review/team/NR.md"]
        self.assertEqual(self.names(doc_paths), fmt_only)
        for sample in ([], doc_paths, ["scripts/chores/suite.py"], ["clients/openai_mcp.py"]):
            with self.subTest(paths=sample):
                steps = _light_steps(self.repo, sample)
                names = [name for name, _ in steps]
                self.assertNotIn("clippy", names)
                self.assertNotIn("build", names)
                self.assertNotIn("rust", names)
                self.assertFalse(any(_step_needs_lock(name, args) for name, args in steps))

    def test_unclassified_paths_select_full_scripts(self):
        expected = [("fmt", ["cargo", "fmt"]), ("scripts", ["scripts"])]
        for path in ("native/build/sdk_identity.py", "native/build/sdk_elf.py",
                     "native/build/common.sh", "native/build/build-ffmpeg.sh", "native/build/x.patch",
                     "pyproject.toml", "THIRD_PARTY_NOTICES.md", "LICENSE.PENDING_USER_AUTH.md", "README.md",
                     "AGENTS.md", "ROADMAP.md", "STATUS.md", "docs/stage7/CAPABILITY_CONTRACT_SPEC.json",
                     "docs/stage7/CAPABILITY_CONTRACT_SPEC.md", "docs/dinnerbell_sources.json",
                     "docs/tech_acquisition_registry.json", "docs/nodes/0.1.md", "docs/MOVING.md",
                     "review/linux-native/NE-02-manifest.patch", "bench/reviewer/run.py", "shared/x",
                     ".github/workflows/ci.yml", ".gitignore", "new-top-level-file"):
            with self.subTest(path=path):
                self.assertEqual(self.names([path]), expected)

    def test_tested_config_selects_clients(self):
        self.assertEqual(self.names(["templates/coder-prompt-codex.md"]),
                         [("fmt", ["cargo", "fmt"]), ("scripts", ["scripts"]), ("clients", ["clients"])])
        self.assertEqual(self.names(["broadsword.toml"]),
                         [("fmt", ["cargo", "fmt"]), ("clippy", ["cargo", "clippy"]),
                          ("build", ["cargo", "build"]), ("rust", ["cargo", "test"]),
                          ("scripts", ["scripts"]), ("clients", ["clients"])])

    def test_rust_manifests_select_scripts(self):
        rust_and_scripts = [("fmt", ["cargo", "fmt"]), ("clippy", ["cargo", "clippy"]),
                            ("build", ["cargo", "build"]), ("rust", ["cargo", "test"]),
                            ("scripts", ["scripts"])]
        for path in ("Cargo.lock", "Cargo.toml", "crates/broadsword/Cargo.toml", "crates/broadsword/build.rs",
                     ".cargo/config.toml", "rust-toolchain.toml", "native/manifest.toml"):
            with self.subTest(path=path):
                self.assertEqual(self.names([path]), rust_and_scripts)
        self.assertEqual(self.names(["crates/broadsword/src/lib.rs", "crates/broadsword/tests/t.rs"]),
                         rust_and_scripts[:-1])

    def test_package_narrowing_needs_own_tests_and_no_full_path(self):
        fmt = [("fmt", ["cargo", "fmt"])]
        rust_prefix = [("fmt", ["cargo", "fmt"]), ("clippy", ["cargo", "clippy"]),
                       ("build", ["cargo", "build"]), ("rust", ["cargo", "test"])]
        chores = [("scripts", ["scripts/chores", "-t", "scripts"])]
        whole = [("scripts", ["scripts"])]
        self.assertEqual(self.names(["scripts/chores/suite.py", "docs/notes.md"]), [*fmt, *chores])
        self.assertEqual(self.names(["scripts/chores/suite.py", "crates/a/src/x.rs"]), [*rust_prefix, *chores])
        self.assertEqual(self.names(["scripts/chores/suite.py", "clients/y.py"]),
                         [*fmt, *chores, ("clients", ["clients"])])
        for other in ("native/build/sdk_elf.py", "pyproject.toml", "broadsword.toml", "native/manifest.toml", "Cargo.lock"):
            with self.subTest(other=other):
                selected = self.names(["scripts/chores/suite.py", other])
                self.assertIn(whole[0], selected)
                self.assertNotIn(chores[0], selected)
                self.assertEqual("clippy" in [n for n, _ in selected],
                                 other in ("broadsword.toml", "native/manifest.toml", "Cargo.lock"))
        # A package without its own test*.py files has its tests elsewhere in scripts/.
        self.assertEqual(self.names(["scripts/other/x.py"]), [*fmt, *whole])

    def test_affected_suites(self):
        fmt = [("fmt", ["cargo", "fmt"])]
        self.assertEqual(self.names(["crates/broadsword/src/main.rs"]),
                         [("fmt", ["cargo", "fmt"]), ("clippy", ["cargo", "clippy"]),
                          ("build", ["cargo", "build"]), ("rust", ["cargo", "test"])])
        self.assertEqual(self.names(["clients/openai_mcp.py"]), [*fmt, ("clients", ["clients"])])
        self.assertEqual(self.names(["scripts/chores/suite.py", "scripts/chores/INDEX.md"]),
                         [*fmt, ("scripts", ["scripts/chores", "-t", "scripts"])])
        whole = [*fmt, ("scripts", ["scripts"])]
        self.assertEqual(self.names(["scripts/chores/suite.py", "scripts/other/x.py"]), whole)
        self.assertEqual(self.names(["scripts/chores/suite.py", "scripts/hotspots.py"]), whole)
        self.assertEqual(self.names(["scripts/plain/tool.py"]), whole)
        self.assertEqual([name for name, _ in self.names(["crates/a.rs", "scripts/x.py", "clients/y.py"])],
                         ["fmt", "clippy", "build", "rust", "scripts", "clients"])

    def test_unknown_changes_select_every_suite(self):
        self.assertEqual([name for name, _ in self.names(None)],
                         ["fmt", "clippy", "build", "rust", "scripts", "clients"])

    def test_changed_paths_from_git(self):
        (self.repo / "crates").mkdir()
        (self.repo / "crates" / "lib.rs").write_text("committed")
        git(self.repo, "add", "crates/lib.rs")
        git(self.repo, "commit", "-qm", "tip")
        (self.repo / "file").write_text("dirty")
        (self.repo / "clients").mkdir()
        (self.repo / "clients" / "new file.py").write_text("untracked")
        paths, base = _changed(self.repo, None)
        self.assertEqual(base, git(self.repo, "rev-parse", "origin/main"))
        untracked = ["scripts/chores/__init__.py", "scripts/chores/test_x.py", "scripts/other/__init__.py"]
        self.assertEqual(paths, ["clients/new file.py", "crates/lib.rs", "file", *untracked])
        self.assertEqual(_changed(self.repo, "HEAD")[0], ["clients/new file.py", "file", *untracked])
        git(self.repo, "update-ref", "-d", "refs/remotes/origin/main")
        paths, detail = _changed(self.repo, None)
        self.assertIsNone(paths)
        self.assertTrue(detail)

    def test_renames_count_both_sides(self):
        (self.repo / "clients").mkdir()
        (self.repo / "clients" / "tool.py").write_text("print('a fairly long body so rename detection matches')\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "tool")
        git(self.repo, "config", "diff.renames", "true")
        git(self.repo, "mv", "clients/tool.py", "docs-tool.py")
        git(self.repo, "commit", "-qm", "move")
        paths, _ = _changed(self.repo, "HEAD~1")
        self.assertEqual(paths, ["clients/tool.py", "docs-tool.py"])
        self.assertIn("clients", [name for name, _ in _light_steps(self.repo, paths)])

    def captured(self, **kwargs):
        calls = []
        with patch.object(suite, "_suite", lambda run, worktree, steps, *rest: calls.append((run, steps)) or {}):
            check_suite(self.repo, log_dir=self.root / "logs", **kwargs)
        return calls[0]

    def test_check_suite_default_is_full(self):
        run, steps = self.captured()
        self.assertEqual(steps, _steps())
        self.assertEqual(run.lines, [])
        self.assertTrue(run.path.name.startswith("checks-") and not run.path.name.startswith("checks-light"))

    def test_check_suite_light_selects_and_reports(self):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "packages")
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        (self.repo / "scripts" / "chores" / "suite.py").write_text("")
        run, steps = self.captured(light=True)
        self.assertEqual([name for name, _ in steps], ["fmt", "scripts"])
        self.assertEqual(run.counts, {"light_changed": 1})
        self.assertRegex(run.lines[0], r"^light: fmt, scripts/chores \(base [0-9a-f]{12}\)$")
        (self.repo / "crates").mkdir()
        (self.repo / "crates" / "lib.rs").write_text("")
        run, steps = self.captured(light=True)
        self.assertEqual([name for name, _ in steps], ["fmt", "clippy", "build", "rust", "scripts"])
        self.assertEqual(run.counts, {"light_changed": 2})
        self.assertRegex(run.lines[0], r"^light: fmt, clippy, build, rust, scripts/chores \(base [0-9a-f]{12}\)$")
        git(self.repo, "update-ref", "-d", "refs/remotes/origin/main")
        run, steps = self.captured(light=True)
        self.assertEqual([name for name, _ in steps], ["fmt", "clippy", "build", "rust", "scripts", "clients"])
        self.assertTrue(run.lines[0].startswith("light: changed paths unknown"), run.lines)
        self.assertEqual(run.path.read_text().splitlines(), run.lines)

    @unittest.skipUnless(os.name == "posix" and shutil.which("flock"), "requires POSIX flock")
    def test_light_mode_python_and_doc_edits_take_zero_heavy_locks(self):
        (self.repo / "scripts" / "chores" / "test_x.py").write_text(
            "import unittest\nclass Ok(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "baseline")
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")

        # Fake cargo that only permits `cargo fmt --check`, failing closed if clippy/build/test runs.
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        cargo = bin_dir / "cargo"
        cargo.write_text(
            f"#!{sys.executable}\nimport sys\n"
            "if sys.argv[1:] != ['fmt', '--check']:\n"
            "    raise SystemExit(f'unexpected cargo invocation: {sys.argv[1:]}')\n")
        cargo.chmod(0o755)

        busy_lock = self.root / "busy-heavy.lock"
        holder = subprocess.Popen([sys.executable, "-c", _HOLD_LOCK, str(busy_lock)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        def stop():
            if holder.poll() is None:
                holder.kill()
            holder.communicate()
        self.addCleanup(stop)
        self.assertEqual(holder.stdout.readline().strip(), "held")

        env = {k: v for k, v in os.environ.items()
               if k not in ("BS_HEAVY_LOCK_FD", "BS_HEAVY_LOCK_ID", "BS_LOCK_WAIT_S")}
        env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")

        with patch.dict(os.environ, env, clear=True):
            # Doc-only edit: runs fmt only, 0 heavy locks, succeeds even while heavy lock is held.
            (self.repo / "docs").mkdir()
            (self.repo / "docs" / "notes.md").write_text("note\n")
            doc_res = check_suite(self.repo, light=True, lock=True, lock_path=busy_lock,
                                  lock_wait_s=0, log_dir=self.root / "logs")
            self.assertTrue(doc_res["ok"], doc_res)
            self.assertEqual(doc_res["summary"], "1/1 checks passed")
            self.assertEqual(doc_res["counts"], {"light_changed": 1})
            self.assertRegex(doc_res["key_lines"][0], r"^light: fmt \(base [0-9a-f]{12}\)$")
            self.assertNotIn("flock", Path(doc_res["log_path"]).read_text())

            # Python-only edit: runs fmt + scripts/chores unittest, 0 heavy locks, succeeds while held.
            (self.repo / "scripts" / "chores" / "helper.py").write_text("VALUE = 1\n")
            py_res = check_suite(self.repo, light=True, lock=True, lock_path=busy_lock,
                                 lock_wait_s=0, log_dir=self.root / "logs")
            self.assertTrue(py_res["ok"], py_res)
            self.assertIn("2/2 checks passed", py_res["summary"])
            self.assertEqual(py_res["counts"]["light_changed"], 2)
            self.assertEqual(py_res["counts"]["scripts_ran"], 1)
            self.assertRegex(py_res["key_lines"][0], r"^light: fmt, scripts/chores \(base [0-9a-f]{12}\)$")
            self.assertNotIn("flock", Path(py_res["log_path"]).read_text())

            # Fresh lock path is never even created on Python/doc edits.
            untouched_lock = self.root / "never-touched.lock"
            fresh_res = check_suite(self.repo, light=True, lock=True, lock_path=untouched_lock,
                                    log_dir=self.root / "logs")
            self.assertTrue(fresh_res["ok"], fresh_res)
            self.assertFalse(untouched_lock.exists())

            # Contrast: a Rust edit selects clippy/build/rust and DOES require the heavy lock.
            (self.repo / "crates" / "broadsword" / "src").mkdir(parents=True)
            (self.repo / "crates" / "broadsword" / "src" / "lib.rs").write_text("pub fn x() {}\n")
            with redirect_stderr(io.StringIO()):
                rust_res = check_suite(self.repo, light=True, stop_on_failure=True, lock=True,
                                       lock_path=busy_lock, lock_wait_s=0, log_dir=self.root / "logs")
            self.assertFalse(rust_res["ok"], rust_res)
            self.assertIn("clippy failed", rust_res["summary"])
            if sys.platform == "linux":
                self.assertTrue(rust_res["key_lines"][0].startswith("clippy: gave up after "),
                                rust_res["key_lines"])
                self.assertIn(f"held by pid {holder.pid}", rust_res["key_lines"][0])

    def test_light_result_shape_and_failure(self):
        steps = [("fmt", [sys.executable, "-c", "pass"]),
                 ("build", [sys.executable, "-c", "raise SystemExit('error: build broke')"])]
        result = _suite(Run("checks-light", self.root), self.repo, steps, None, False, False, "unused")
        self.assertEqual(set(result), {"ok", "summary", "counts", "key_lines", "log_path", "wall_s"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["summary"], "build failed | 1/2 checks passed")
        self.assertEqual(result["key_lines"], ["build: error: build broke"])

    def test_cli_flag(self):
        out = io.StringIO()
        with patch.object(sys, "argv", ["suite", "check_suite", "--help"]), redirect_stdout(out), \
                self.assertRaises(SystemExit):
            suite.cli(suite.check_suite, suite.pre_push_report)
        self.assertIn("--light", out.getvalue())
        self.assertIn("--base", out.getvalue())
        calls = []
        argv = ["suite", "check_suite", str(self.repo), "--light", "--base", "HEAD", "--no-lock"]
        with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()), \
                patch.object(suite, "_suite", lambda run, worktree, steps, *rest: calls.append((steps, rest)) or {}):
            suite.cli(suite.check_suite, suite.pre_push_report)
        (steps, (target, stop, lock, _, wait)), = calls
        self.assertEqual([name for name, _ in steps], ["fmt", "scripts"])
        self.assertEqual((target, stop, lock, wait), (None, False, False, None))
        calls.clear()
        with patch.object(sys, "argv", [*argv, "--lock-wait-s", "2.5"]), redirect_stdout(io.StringIO()), \
                patch.object(suite, "_suite", lambda run, worktree, steps, *rest: calls.append((steps, rest)) or {}):
            suite.cli(suite.check_suite, suite.pre_push_report)
        self.assertEqual(calls[0][1][-1], 2.5)
