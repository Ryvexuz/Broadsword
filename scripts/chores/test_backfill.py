import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import backfill, log_job, usage_scan
from .test_usage import FIXTURES


class BackfillTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "ledger.jsonl"
        self.logs = self.root / "logs"

    def receipt(self, name, fixture):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy(FIXTURES / fixture, path)
        return path

    def check_backfill(self, appended, skipped):
        result = backfill(self.root, target=self.target, log_dir=self.logs)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"], dict(appended=appended, skipped=skipped))

    def test_neighbouring_and_same_folder_copies_preserve_launch_markers(self):
        original = self.receipt("team-wave5/OP-47.json", "OP-47.json")
        original.with_suffix(".exit").write_text("0")
        self.receipt("team-wave4/copy.json", "OP-47.json")
        self.receipt("team-wave5/embedded.json", "OP-47.json")
        self.receipt("team-wave6/packet/verdict.json", "OP-47.json")
        scan = usage_scan(self.root, log_dir=self.logs)
        self.assertTrue(scan["ok"], scan)
        self.assertEqual(scan["counts"]["runs"], 1)
        self.check_backfill(1, 0)
        row = json.loads(self.target.read_bytes())
        self.assertEqual(row["log_path"], str(original))
        self.assertEqual(row["exit_code"], 0)
        self.assertEqual(row["result"], "CHANGES")

    def test_label_changes_and_unrelated_source_with_same_label(self):
        first = self.receipt("team-wave1/X.json", "OP-47.json")
        self.check_backfill(1, 0)
        second = self.receipt("team-wave2/X.json", "OP-48.json")
        self.check_backfill(1, 1)
        rows = list(map(json.loads, self.target.read_bytes().splitlines()))
        self.assertEqual([r["job_id"] for r in rows], ["X", "team-wave2/X"])
        self.assertEqual([r["log_path"] for r in rows], [str(first), str(second)])
        first.unlink()
        second.unlink()
        self.receipt("team-wave3/X.json", "NE-01.json")
        self.receipt("team-wave4/moved.json", "OP-47.json")
        self.check_backfill(1, 1)
        self.check_backfill(0, 2)

    def test_legacy_source_outside_scan_and_unterminated_json(self):
        source = self.receipt("other/OP-47.json", "OP-47.json")
        self.receipt("team-wave1/copy.json", "OP-47.json")
        self.receipt("team-wave2/OP-47.json", "OP-48.json")
        old = json.dumps(dict(job_id="OP-47", log_path=str(source))).encode()
        self.target.write_bytes(old)
        self.check_backfill(1, 1)
        previous, added = self.target.read_bytes().splitlines()
        self.assertEqual(previous, old)
        self.assertEqual(json.loads(added)["result"], "PASS")

    def test_malformed_lines_and_missing_verdict_via_environment(self):
        self.receipt("team-wave1/partial.jsonl", "W5B.jsonl")
        broken = b'\xff\n[1]\nnull\n{"log_path":42}\n{"incomplete":'
        self.target.write_bytes(broken)
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "scripts.chores.usage", "backfill", str(self.root),
             "--log-dir", str(self.logs)], env=dict(os.environ, BS_USAGE_LOG=str(self.target)),
            cwd=FIXTURES.parents[2], capture_output=True, text=True, check=True)
        result = json.loads(proc.stdout)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"], dict(appended=1, skipped=0))
        after = self.target.read_bytes()
        self.assertTrue(after.startswith(broken + b"\n"))
        row = json.loads(after.splitlines()[-1])
        self.assertIsNone(row["exit_code"])
        self.assertIsNone(row["result"])
        self.check_backfill(0, 1)
        self.assertEqual(self.target.read_bytes(), after)

    def test_explicit_success_then_same_source_with_changed_contents(self):
        path = self.receipt("team-wave1/job.jsonl", "W5B.jsonl")
        path.with_suffix(".exit").write_text("0")
        result = log_job(job_id="original", agent="astra", model="astra", chore_type="test",
                         files=[path], target=self.target, log_dir=self.logs, backfilled=True)
        self.assertTrue(result["ok"], result)
        before = self.target.read_bytes()
        self.assertEqual(json.loads(before)["result"], "pass")
        shutil.copy(FIXTURES / "AS-01.txt", path)
        self.check_backfill(0, 1)
        self.assertEqual(self.target.read_bytes(), before)
