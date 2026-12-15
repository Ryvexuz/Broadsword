from pathlib import Path
import sys
import tempfile
import unittest

from . import ci_status
from .ci import _error
from .test_usage import FIXTURES


class CiTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.gh = [sys.executable, "-c", """import pathlib, sys
root, *args = sys.argv[1:]
if args[:2] == ['run', 'list']:
    name = 'runs.json'
elif args[:3] == ['run', 'view', '49484002452']:
    name = 'jobs.json'
elif args[:3] == ['run', 'view', '49478411107']:
    if '--exit-status' in args:
        sys.exit(1)
    name = 'failed.txt' if '--log-failed' in args else 'jobs-failed.json'
else:
    sys.exit('unexpected command')
print((pathlib.Path(root) / name).read_text())
""", str(FIXTURES)]

    def test_branch(self):
        result = ci_status(self.root, "topic", gh=self.gh, log_dir=self.root)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"], dict(jobs=3, failed_jobs=0))
        log = Path(result["log_path"]).read_text()
        self.assertIn("run list -b topic", log)
        self.assertNotIn("run view 49484002452 --log-failed", log)

    def test_failed_run(self):
        result = ci_status(self.root, run_id=49478411107, gh=self.gh, log_dir=self.root)
        self.assertFalse(result["ok"])
        self.assertEqual(result["counts"]["failed_jobs"], 1)
        self.assertIn("python-scripts / Test scripts", result["key_lines"][0])
        self.assertIn("ERROR: test_real_workspace", result["key_lines"][0])
        self.assertIn((FIXTURES / "failed.txt").read_text(), Path(result["log_path"]).read_text())

    def test_panic_and_gh_failure(self):
        self.assertIn("panicked at", _error("error: test failed\n" + (FIXTURES / "panic.txt").read_text()))
        result = ci_status(self.root, run_id=1, gh=self.gh, log_dir=self.root)
        self.assertFalse(result["ok"])
        self.assertIn("run view: unexpected command", result["key_lines"][0])
