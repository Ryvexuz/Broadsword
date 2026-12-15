import json
import os
from pathlib import Path
import tempfile
import unittest

from . import usage_log, usage_scan

FIXTURES = Path(__file__).with_name("fixtures")


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_provider_fields(self):
        opus = usage_log(FIXTURES / "OP-47.json", log_dir=self.tmp)
        self.assertTrue(opus["ok"])
        self.assertEqual(opus["counts"]["cache_creation_input_tokens"], 70278)
        self.assertEqual(opus["counts"]["total_tokens"], 831057)
        self.assertIn("total_cost_usd=1.0573034", opus["key_lines"])
        agy = usage_log(FIXTURES / "NE-01.json", log_dir=self.tmp)["counts"]
        self.assertEqual(agy["thinking_tokens"], 26625)
        self.assertEqual(agy["cache_read_tokens"], 5117189)
        self.assertEqual(agy["duration_ms"], 639181)
        self.assertEqual(agy["total_tokens"], 359554)

    def test_multi_turn_and_scan(self):
        logs = self.tmp / "nested"
        logs.mkdir()
        run = logs / "job.log"
        run.write_bytes(b'{"type":"turn.started"}\n' + (FIXTURES / "W5B.jsonl").read_bytes() * 2)
        run.with_suffix(".start").write_text("1700000000\n")
        os.utime(run, (1700000010, 1700000010))
        data = usage_log(run, log_dir=self.tmp)["counts"]
        self.assertEqual(data["turns"], 2)
        self.assertEqual(data["cached_input_tokens"], 24085188)
        self.assertEqual(data["reasoning_output_tokens"], 9990)
        self.assertEqual(data["wall_ms"], 10000)
        end = run.with_suffix(".exit")
        end.write_text("0")
        os.utime(end, (1700000012, 1700000012))
        (logs / "text.log").write_bytes(b"tokens used\n1\n" + (FIXTURES / "AS-01.txt").read_bytes())
        (logs / "receipt.json").write_text('{"usage":{"input_tokens":23}}')
        result = usage_scan(logs.parent, log_dir=self.tmp)
        self.assertEqual(result["counts"], {"runs": 2, "nested/job.log": 24466112,
                                           "nested/text.log": 187076})
        records = [json.loads(s) for s in Path(result["log_path"]).read_text().splitlines()]
        self.assertEqual(records[0]["counts"]["wall_ms"], 12000)

    def test_missing_usage(self):
        path = self.tmp / "empty.log"
        path.write_text("still running")
        result = usage_log(path, log_dir=self.tmp)
        self.assertFalse(result["ok"])
        self.assertIn("no recorded", result["key_lines"][0])
