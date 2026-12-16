import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from ._common import Run
from .suite import _counts, _suite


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

    @unittest.skipUnless(shutil.which("flock"), "requires flock")
    def test_lock_held_with_missing_layout(self):
        lock = str(self.root / "build.lock")
        step = [sys.executable, "-c", "import subprocess, sys; "
                "p = subprocess.run(['flock', '-n', sys.argv[1], 'true']); sys.exit(p.returncode != 1)", lock]
        result = _suite(Run("test", self.root), self.root, [("scripts", step)], None, False, True, lock)
        self.assertTrue(result["ok"], result)
        self.assertIn("projects/forge missing", result["key_lines"])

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
