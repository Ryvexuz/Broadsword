import json
import os
from unittest.mock import patch
from pathlib import Path
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
import shutil

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import log_job, scoreboard
from .test_usage import FIXTURES
from .test_transcript import AGY, CLAUDE
from .test_publish import git, init


class ScoreTests(unittest.TestCase):
    def test_real_landing_and_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            init(repo)
            module = repo / "scripts/chores/cargo.py"
            module.parent.mkdir(parents=True)
            module.write_text('"""First version."""')
            git(repo, "add", "-A")
            with patch.dict(os.environ, GIT_AUTHOR_DATE="2020-05-01T01:00:00+00:00"):
                git(repo, "commit", "-qm", "cargo")
            stamp = datetime.fromisoformat(git(repo, "log", "-1", "--format=%aI"))
            target = root / "ledger"
            out = root / "scores.md"
            rows = [dict(chore_type="cargo-test", ts=(stamp + timedelta(seconds=i)).isoformat(),
                         wall_s=i+3, tokens=dict(input=100, output=i+5, cached=90),
                         result="pass" if i <= 0 else "fail") for i in [-1, 0, 1]]
            rows.append(dict(chore_type="review", ts=stamp.isoformat(), result="CHANGES", exit_code=0))
            rows.append(dict(chore_type="implementation", ts=stamp.isoformat(), result="pass"))
            target.write_text("".join(json.dumps(row) + "\n" for row in rows))
            params = dict(target=target, output=out, repo=repo, log_dir=root)
            result = scoreboard(**params, landed=json.dumps({"review": stamp.isoformat()}))
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["counts"], dict(runs=5, types=3, landed=2, duplicates=0))
            text = out.read_text(encoding="utf-8")
            self.assertIn("Before | 1 | 2.000 | 104 | 100.0%", text)
            self.assertIn("After | 2 | 3.500 | 105.5 | 50.0%", text)
            self.assertIn("After | 1 | — | — | 0.0%", text)
            self.assertIn("implementation | — | Unsplit | 1", text)
            overrides = root / "dates.json"
            overrides.write_text(json.dumps({"cargo-test": "2000-01-01"}))
            self.assertTrue(scoreboard(**params, landed=overrides)["ok"])
            self.assertIn("After | 3 | 3.000 | 105 | 66.7%", out.read_text(encoding="utf-8"))

    def test_live_then_historical_receipt_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            params = dict(agent="agent", model="model", chore_type="implementation",
                          target=root / "ledger", log_dir=root)
            for name, appended in [("W5B.jsonl", 1), ("OP-47.json", 0)]:
                files = [FIXTURES / name]
                live = log_job(job_id="live", files=files, **params)
                self.assertTrue(live["ok"], live)
                if name == "W5B.jsonl":
                    distinct = root / "old.jsonl"
                    thread = dict(type="thread.started", thread_id="00000000-0000-0000-0000-000000000008")
                    distinct.write_text(json.dumps(thread) + "\n" + files[0].read_text())
                    files = [distinct]
                old = log_job(job_id="old", files=files, backfilled=True, **params)
                self.assertEqual(old["counts"]["appended"], appended)
                retry = log_job(job_id="old", files=files, backfilled=True, **params)
                self.assertEqual(retry["counts"]["skipped"], 1)

    def test_same_path_and_moved_counter_are_duplicates_of_live_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = FIXTURES / "W5B.jsonl"
            moved = root / "copy.jsonl"
            moved.write_bytes(original.read_bytes())
            target = root / "ledger"
            rows = [dict(chore_type="implementation", ts="2026-01-01", job_id=job,
                         log_path=str(path), backfilled=job != "live")
                    for job, path in [("old", original), ("copy", moved), ("live", original)]]
            target.write_text("".join(json.dumps(r) + "\n" for r in rows))
            result = scoreboard(target=target, log_dir=root, output=root / "out",
                                landed={"implementation": "2025-01-01"})
            self.assertEqual(result["counts"], dict(runs=1, types=1, landed=1, duplicates=2))

    def test_interleaved_test_phases_and_failed_compilation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "ledger"
            rows = [dict(chore_type="cargo-test", ts="2026-01-01", job_id="same",
                         log_path=str(root / log), phase=phase, wall_s=seconds, exit_code=code)
                    for log, phase, seconds, code in [("a", "compile", 4, 0), ("b", "compile", 9, 101),
                                                       ("c", "compile", 1, 0), ("a", "run", 3, 1),
                                                       ("c", "run", 1, 0)]]
            target.write_text("".join(json.dumps(r) + "\n" for r in rows))
            result = scoreboard(target=target, log_dir=root, output=root / "out",
                                landed={"cargo-test": "2025-01-01"})
            self.assertEqual(result["counts"], dict(runs=3, types=1, landed=1, duplicates=0))
            self.assertIn("After | 3 | 7.000 | — | 33.3%", (root / "out").read_text(encoding="utf-8"))

    def test_incomplete_append_preserves_finished_jobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "ledger"
            target.write_text('{"ts":"2026-01-01","chore_type":"build"}\n{"ts":')
            result = scoreboard(target=target, output=root / "out.md", log_dir=root, landed={"build": "2025-01-01"})
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["counts"]["runs"], 1)
            self.assertEqual(result["counts"]["malformed"], 1)

    def test_archived_copy_and_failed_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "ledger"
            params = dict(target=target, output=root / "report", log_dir=root, landed={"review": "2025-01-01"})
            self.assertFalse(scoreboard(**params)["ok"])
            original = root / "review.json"
            copy = root / "packet/review.json"
            copy.parent.mkdir()
            rows = []
            for path in (original, copy):
                path.write_bytes(b"saved response")
                rows.append(dict(chore_type="review", ts="2026-01-01", log_path=str(path), backfilled=True))
            content = "".join(json.dumps(r) + "\n" for r in reversed(rows))
            target.write_text(content)
            result = scoreboard(**params)
            self.assertEqual(result["counts"], dict(runs=1, types=1, landed=1, duplicates=1))
            self.assertEqual(target.read_text(), content)


class RolloutTests(unittest.TestCase):
    """Window and Staged rollout sections over log_job rows from real recorded runs.

    Times are UTC on 2026-12-17. Stage 0 lands at 05:00 (its commit date), a
    test stage marked by rg lands at 06:00. The pre-MS0 GAP-06b row (06:49) has no
    scripts_called."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "ledger.jsonl"
        self.day = datetime(2026, 12, 17, tzinfo=timezone.utc)
        jobs = [("GAP-10.json", "GAP-10-pre.json", "Neon", "implementation", 5.5),
                ("GAP-10.json", "GAP-10.json", "Neon", "implementation", 6 + 1 / 6),
                ("OCIO2-codex.jsonl", "OCIO2.jsonl", "Astra", "implementation", 6 + 2 / 6),
                ("GAP-11.json", "GAP-11.json", "Opus", "writer-claude", 7),
                ("OP-G10.json", "OP-G10.json", "OPUS", "review", 8)]
        for source, name, agent, kind, hour in jobs:
            path = self.root / name
            shutil.copy(FIXTURES / source, path)
            end = path.with_suffix(".exit")
            end.write_text("0")
            stamp = (self.day + timedelta(hours=hour)).timestamp()
            os.utime(end, (stamp, stamp))
            result = log_job(job_id=name, agent=agent, model="model", chore_type=kind, files=[path],
                             target=self.target, log_dir=self.root, claude_dir=CLAUDE, agy_dir=AGY)
            self.assertTrue(result["ok"], result)
        with self.target.open("a") as out:
            out.write((FIXTURES / "ledger-before-ms0.jsonl").read_text())
        self.repo = self.root / "repo"
        init(self.repo)
        with patch.dict(os.environ, GIT_COMMITTER_DATE="2026-12-17T05:00:00+00:00"):
            git(self.repo, "commit", "-q", "--allow-empty", "-m", "Stage 0")
        self.sha = git(self.repo, "rev-parse", "HEAD")
        self.stages = [dict(stage="0", commit=self.sha, marks=[]),
                       dict(stage="rg test", landed_at="2026-12-17T06:00:00Z", marks=["rg"])]
        self.out = self.root / "scoreboard.md"

    def score(self, **options):
        result = scoreboard(target=self.target, repo=self.repo, output=self.out, log_dir=self.root, **options)
        self.assertTrue(result["ok"], result)
        return result, self.out.read_text(encoding="utf-8")

    def test_without_options_the_report_is_unchanged(self):
        result, text = self.score()
        self.assertEqual(set(result["counts"]), {"runs", "types", "landed", "duplicates"})
        self.assertNotIn("## Window", text)
        self.assertNotIn("## Staged rollout", text)

    def test_staged_rollout(self):
        result, text = self.score(stages=json.dumps(self.stages))
        self.assertEqual(result["counts"]["staged_jobs"], 6)
        rows = [line for line in text.splitlines() if line.startswith(("| 0 |", "| rg test |"))]
        self.assertEqual([r.split(" | ")[3:5] for r in rows],
                         [["baseline", "1"], ["used", "2"], ["not used", "2"], ["unknown", "1"]])
        cells = [row.split(" | ") for row in rows]
        self.assertEqual(cells[0][:6], ["| 0", self.sha[:12], "2026-12-17T05:00:00Z", "baseline", "1", "907,413"])
        # Used: GAP-10 907,413 and OCIO2 4,575,414 tokens, 1 turn each, wall 2,809 s (agy
        # duration; the copied Codex log has no start marker). Not used: OP-G10 774,951 and
        # the resumed GAP-11 session 21,810,804 tokens, 20 and 2 turns, wall 66.7 s (OP-G10;
        # a resumed session's duration_ms covers its last result only, so GAP-11 has none).
        used, other, unknown = cells[1], cells[2], cells[3]
        self.assertEqual(used[5:12], ["2,741,414", "110,298", "2,614,022", "17,094", "1.0", "2,809.0", "100.0%"])
        self.assertEqual(other[5:12], ["11,292,878", "287,464", "10,890,365", "115,048", "11.0", "66.7", "100.0%"])
        self.assertEqual(used[12:], ["-8,551,464 (-75.7%)", "-177,166 (-61.6%)", "-10.0 (-90.9%)",
                                     "+2,742.3 (+4113.3%)", "+0.0 pp |"])
        self.assertEqual(unknown[5], "1,763,286")  # GAP-06b, logged before scripts_called existed
        self.assertIn("[ideas-ledger.md](ideas-ledger.md)", text)

    def test_window_by_chore_type_and_agent(self):
        result, text = self.score(since="2026-12-17T06:00:00Z", window="3h", stages=self.stages)
        self.assertEqual(result["counts"]["window_jobs"], 5)
        self.assertIn("from 2026-12-17T06:00:00+00:00 to 2026-12-17T09:00:00+00:00", text)
        table = {tuple(line.split(" | ")[:3]): line.split(" | ") for line in text.splitlines()
                 if line.startswith("| ") and " | " in line}
        neon = table[("| implementation", "neon", "2")]
        # GAP-10 907,413 and GAP-06b 1,763,286 tokens; uncached 134,604 and 125,656.
        self.assertEqual(neon[3:5], ["1,335,350", "130,130"])
        self.assertIn(("| implementation", "astra", "1"), table)
        self.assertIn(("| implementation", "all", "3"), table)
        self.assertIn(("| review", "opus", "1"), table)
        self.assertEqual(table[("| writer-claude", "opus", "1")][7:9], ["2.0", "—"])  # turns; no wall
        self.assertIn(("| all agent jobs", "all", "5"), table)
        self.assertNotIn("writer-* (all writer types)", text)  # only one writer type
        # The stage 0 interval (05:00-06:00) lies outside this window.
        self.assertIn("| 0 | " + self.sha[:12], text)
        self.assertIn("| baseline | 0 |", text)
        _, until = self.score(until="2026-12-17T07:00:00Z", window="60m")
        self.assertIn("| all agent jobs | all | 3 |", until)  # GAP-11 at 07:00 is past the end
        for bad in (dict(since="2026-12-17T06:00:00Z", until="2026-12-17T07:00:00Z", window="1h"),
                    dict(window="4 hours")):
            result = scoreboard(target=self.target, repo=self.repo, output=self.out, log_dir=self.root, **bad)
            self.assertFalse(result["ok"])
            self.assertIn("window", result["key_lines"][0])
