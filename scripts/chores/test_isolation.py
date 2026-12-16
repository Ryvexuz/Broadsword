"""Exercise discovery and direct module runs, including the review CLI subprocess."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from ._ledger import DEFAULT_TARGET


class IsolationTests(unittest.TestCase):
    def test_discovery_redirects_writer_without_explicit_target(self):
        # Only the temporary package gets an untargeted writer. Even without
        # load_tests, both possible destinations are inside the temporary home.
        # "-s chores" alone imports test files as top-level modules, which
        # bypasses the package load_tests; _discover.adopt must isolate them.
        for args in ((), ("-s", "chores"), ("-s", "chores", "-t", ".")):
            with self.subTest(args=args):
                self.check_writer(args)

    def check_writer(self, args):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            package = home / "chores"
            shutil.copytree(Path(__file__).parent, package)
            (package / "test_writer.py").write_text("""import json, unittest
from pathlib import Path
if not __package__:
    __import__("_discover").adopt(globals())
from .usage import log_job

class Writer(unittest.TestCase):
    def test_write(self):
        fixture = Path(__file__).parent / "fixtures" / "OP-47.json"
        result = log_job(job_id="probe", agent="opus", model="opus", chore_type="review",
                         files=[fixture], log_dir=fixture.parent)
        self.assertTrue(result["ok"], result)
        ledger = Path(result["key_lines"][0])
        self.assertEqual(json.loads(ledger.read_text())["job_id"], "probe")
""")
            caller = home / "caller.jsonl"
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-m", "unittest", "discover", *args, "-p", "test_writer.py", "-v"],
                cwd=home, env=dict(os.environ, HOME=tmp, USERPROFILE=tmp, BS_USAGE_LOG=str(caller)),
                capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("test_write", proc.stderr)
            self.assertFalse(caller.exists())
            self.assertFalse((home / Path(DEFAULT_TARGET).relative_to("~")).exists())

    def test_review_discovery_leaves_default_and_caller_ledgers_alone(self):
        self.check_isolation("-I", "-B", "-m", "unittest", "discover", "-s", "scripts",
                             "-p", "test_review.py", "-v")

    def test_chores_discovery_with_or_without_top_level(self):
        # The command several briefs give. Without -t scripts unittest imports
        # each test file as a top-level module; _discover.adopt must resolve
        # the relative imports without import or deprecation warnings.
        for top in ((), ("-t", "scripts")):
            with self.subTest(top=top):
                stderr = self.check_isolation("-I", "-B", "-W", "error::ImportWarning", "-W",
                                              "error::DeprecationWarning", "-m", "unittest", "discover", "-s",
                                              "scripts/chores", *top, "-p", "test_review.py", "-v")
                self.assertNotIn("ImportError", stderr)
                self.assertRegex(stderr, r"\nOK\n?$")

    def test_direct_review_module_leaves_default_and_caller_ledgers_alone(self):
        self.check_isolation("-B", "-m", "unittest", "-v", "scripts.chores.test_review")

    def check_isolation(self, *args):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            default = home / Path(DEFAULT_TARGET).relative_to("~")
            caller = home / "caller.jsonl"
            env = dict(os.environ, HOME=tmp, USERPROFILE=tmp)
            for target in (None, caller):
                with self.subTest(target=target):
                    if target is None:
                        env.pop("BS_USAGE_LOG", None)
                    else:
                        env["BS_USAGE_LOG"] = str(target)
                    proc = subprocess.run(
                        [sys.executable, *args], cwd=Path(__file__).resolve().parents[2],
                        env=env, capture_output=True, text=True, timeout=60)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    self.assertIn("test_packet_and_opus_response", proc.stderr)
                    self.assertIn("test_failed_cli_retains_usage", proc.stderr)
                    self.assertFalse(default.exists())
                    self.assertFalse(caller.exists())
        return proc.stderr
