from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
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


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "usage-log.jsonl"
        self.logs = self.root / "logs"

    def rows(self):
        feed = self.root / "feed/usage-log.jsonl"
        self.assertTrue(feed.samefile(self.target))
        return [json.loads(line) for line in feed.read_text().splitlines()]

    def test_log_job_cli_and_schema(self):
        start = self.root / "epoch"
        end = self.root / "rc"
        start.write_text("1700000000")
        end.write_text("0")
        os.utime(end, (1700000170, 1700000170))
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "scripts.chores.usage", "log_job",
             "--job-id", "OP-47", "--agent", "opus", "--model", "opus", "--chore-type", "review",
             "--files", str(FIXTURES / "OP-47.json"), "--start-file", str(start), "--exit-file", str(end),
             "--commands", "claude -p", "--git-sha", "a6185734", "--wait-s", "1.5", "--hold-s", "2",
             "--target", str(self.target), "--log-dir", str(self.logs)],
            cwd=FIXTURES.parents[2], capture_output=True, text=True, check=True,
            # No transcript for this session: scripts_called and model_calls are unknown.
            env=dict(os.environ, BS_CLAUDE_PROJECTS=str(self.root / "no-projects")))
        result = json.loads(proc.stdout)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"], dict(appended=1, skipped=0))
        row, = self.rows()
        stamp = datetime.fromisoformat(row.pop("ts"))
        self.assertIsNotNone(stamp.utcoffset())
        self.assertEqual(stamp.timestamp(), 1700000170)
        self.assertEqual(row, dict(
            job_id="OP-47", agent="opus", model="opus", chore_type="review", commands=["claude -p"],
            wall_s=170, tokens=dict(input=813743, cached=743437, output=17314, reasoning=10908),
            tok_cache_write=70278, cost_usd=1.0573034, turns=24, result="CHANGES", exit_code=0,
            git_sha="a6185734", wait_s=1.5, hold_s=2, peak_rss_mb=None,
            log_path=str(FIXTURES / "OP-47.json"), backfilled=False, scripts_called=None, model_calls=None,
            tool_calls=None, behavior=None, cache_miss_full=None, gap_before_s=None, compaction_calls=None,
            compaction_tokens=None, session_id=None,
            effort=None, effort_source="unknown", fixed_overhead=None))  # Stage 12: no effort recorded or inferable

    def test_failed_process_without_usage(self):
        path = self.root / "failed.log"
        failed = subprocess.run([sys.executable, "-c", "raise SystemExit('no usage')"], capture_output=True)
        path.write_bytes(failed.stderr)
        path.with_suffix(".exit").write_text(str(failed.returncode))
        result = log_job(job_id="failed", agent="opus", model="opus", chore_type="review",
                         files=[path], target=self.target, log_dir=self.logs)
        self.assertTrue(result["ok"], result)
        row, = self.rows()
        self.assertEqual(row["exit_code"], 1)
        self.assertEqual(row["result"], "fail")
        self.assertEqual(row["tokens"], dict.fromkeys(["input", "cached", "output", "reasoning"]))
        self.assertIsNone(row["cost_usd"])

    def test_archive_and_retry(self):
        # Different threads can report the same usage under the same job name.
        turn = (FIXTURES / "W5B.jsonl").read_text()
        for wave in (1, 2):
            directory = self.root / f"team-wave{wave}"
            directory.mkdir()
            thread = dict(type="thread.started", thread_id=f"00000000-0000-0000-0000-{wave:012d}")
            (directory / "W5B.jsonl").write_text(json.dumps(thread) + "\n" + turn)
        shutil.copy(FIXTURES / "NE-01.json", self.root / "team-wave1")
        (self.root / "team-wave2/W5B.exit").write_text("1")
        first = backfill(self.root, target=self.target, log_dir=self.logs)
        self.assertTrue(first["ok"], first)
        self.assertEqual(first["counts"], dict(appended=3, skipped=0))
        before = self.target.read_bytes()
        second = backfill(self.root, target=self.target, log_dir=self.logs)
        self.assertEqual(second["counts"], dict(appended=0, skipped=3))
        self.assertEqual(self.target.read_bytes(), before)
        rows = {row["job_id"]: row for row in self.rows()}
        self.assertTrue(all(row["backfilled"] for row in rows.values()))
        self.assertEqual(rows["team-wave2/W5B"]["result"], "fail")
        self.assertEqual(rows["team-wave1/W5B"]["tokens"],
                         dict(input=12201849, cached=12042594, output=31207, reasoning=4995))
        self.assertEqual(rows["NE-01"]["tokens"],
                         dict(input=5422394, cached=5117189, output=54349, reasoning=26625))
        self.assertIsNone(rows["NE-01"]["cost_usd"])
        self.assertIsNone(rows["NE-01"]["tok_cache_write"])

    def test_nested_review_packet_copy_is_not_another_job(self):
        wave = self.root / "team-wave5"
        packet = wave / "OP-48"
        packet.mkdir(parents=True)
        original = wave / "OP-47.json"
        shutil.copy(FIXTURES / original.name, original)
        shutil.copy(original, packet / "OP-47-verdict.json")
        shutil.copy(FIXTURES / "OP-48.json", wave)
        scan = usage_scan(self.root, log_dir=self.logs)
        self.assertTrue(scan["ok"], scan)
        self.assertEqual(scan["counts"]["runs"], 2)
        result = backfill(self.root, target=self.target, log_dir=self.logs)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"], dict(appended=2, skipped=0))
        self.assertCountEqual([row["job_id"] for row in self.rows()], ["OP-47", "OP-48"])

    def test_concurrent_writers_and_backfill(self):
        # Prepare one receipt per job before both attempts at "old" race.
        turn = (FIXTURES / "W5B.jsonl").read_text()
        for number, job in enumerate(("old", "new", "live"), start=1):
            thread = dict(type="thread.started", thread_id=f"00000000-0000-0000-0000-{number:012d}")
            (self.root / f"{job}.jsonl").write_text(json.dumps(thread) + "\n" + turn)

        def write(job):
            return log_job(job_id=job, agent="astra", model="astra", chore_type="test",
                           files=[self.root / f"{job}.jsonl"], backfilled=job == "old",
                           target=self.target, log_dir=self.logs)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(write, ["old", "new", "old", "live"]))
        self.assertTrue(all(r["ok"] for r in results), results)
        self.assertEqual(sum(r["counts"]["skipped"] for r in results), 1)
        self.assertCountEqual([row["job_id"] for row in self.rows()], ["old", "new", "live"])
