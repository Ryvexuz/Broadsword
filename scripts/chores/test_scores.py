import json
import os
from unittest.mock import patch
from pathlib import Path
import tempfile
import unittest
from datetime import datetime, timedelta

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import log_job, scoreboard
from .test_usage import FIXTURES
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
