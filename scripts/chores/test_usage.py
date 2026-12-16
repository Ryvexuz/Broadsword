import json
import os
from pathlib import Path
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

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
        self.assertEqual(agy["provider_total_tokens"], 359554)
        self.assertEqual(agy["total_tokens"], 5476743)

    def test_multi_turn_and_scan(self):
        logs = self.tmp / "nested"
        logs.mkdir()
        run = logs / "job.log"
        # Two task_complete snapshots from one resumed codex_exec 0.177.4
        # rollout on 2026-12-14, projected into the CLI's turn.completed shape.
        snapshots = (FIXTURES / "codex-resume.jsonl").read_text().splitlines()
        with run.open("w") as out:
            for snapshot in snapshots:
                usage = json.loads(snapshot)
                del usage["total_tokens"]
                print(json.dumps(dict(type="turn.completed", usage=usage)), file=out)
        run.with_suffix(".start").write_text("1700000000\n")
        os.utime(run, (1700000010, 1700000010))
        data = usage_log(run, log_dir=self.tmp)["counts"]
        self.assertEqual(data["turns"], 2)
        self.assertEqual(data["total_tokens"], 9650583)
        self.assertEqual(data["cached_input_tokens"], 9305394)
        self.assertEqual(data["reasoning_output_tokens"], 11298)
        self.assertEqual(data["wall_ms"], 10000)
        end = run.with_suffix(".exit")
        end.write_text("0")
        os.utime(end, (1700000012, 1700000012))
        (logs / "text.log").write_bytes(b"tokens used\n1\n" + (FIXTURES / "AS-01.txt").read_bytes())
        (logs / "receipt.json").write_text('{"usage":{"input_tokens":23}}')
        result = usage_scan(logs.parent, log_dir=self.tmp)
        self.assertEqual(result["counts"], {"runs": 2, "total_tokens": 9650583,
                                           "uncached_total_tokens": 187076})
        records = [json.loads(s) for s in Path(result["log_path"]).read_text().splitlines()]
        self.assertEqual(records[0]["counts"]["wall_ms"], 12000)
        self.assertEqual({r["path"]: r["counts"]["total_tokens"] for r in records},
                         {"nested/job.log": 9650583, "nested/text.log": 187076})

    def test_plain_codex_session_and_pid(self):
        log = self.tmp / "AS-01.log"
        ident = "00000000-0000-0000-0000-000000000001"
        log.write_text("session id: " + ident + "\n" + (FIXTURES / "AS-01.txt").read_text())
        log.with_suffix(".prompt").touch()
        os.utime(log, (1700000010, 1700000010))
        os.utime(log.with_suffix(".prompt"), (1600000000, 1600000000))
        self.assertNotIn("wall_ms", usage_log(log, log_dir=self.tmp)["counts"])
        pid = log.with_suffix(".pid")
        pid.touch()
        os.utime(pid, (1700000000, 1700000000))
        session = self.tmp / f"rollout-scrubbed-{ident}.jsonl"
        session.write_bytes((FIXTURES / "AS-01-rollout.jsonl").read_bytes())
        data = usage_log(log, log_dir=self.tmp, sessions=self.tmp)["counts"]
        self.assertEqual(data["total_tokens"], 9290303)
        self.assertEqual(data["cached_input_tokens"], 9103227)
        self.assertEqual(data["wall_ms"], 10000)

    def test_missing_usage(self):
        path = self.tmp / "empty.log"
        path.write_text("still running")
        result = usage_log(path, log_dir=self.tmp)
        self.assertFalse(result["ok"])
        self.assertIn("no recorded", result["key_lines"][0])
