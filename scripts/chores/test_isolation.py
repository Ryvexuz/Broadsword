"""Exercise discovery and direct module runs, including the review CLI subprocess."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ._ledger import DEFAULT_TARGET


class IsolationTests(unittest.TestCase):
    def test_review_discovery_leaves_default_and_caller_ledgers_alone(self):
        self.check_isolation("-I", "-B", "-m", "unittest", "discover", "-s", "scripts",
                             "-p", "test_review.py", "-v")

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
