import json
import os
from unittest.mock import patch
from pathlib import Path
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
import shutil

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from statistics import median

from . import log_job, scoreboard, scores, wait_for
from ._common import Run
from .scores import _overlap
from ._rates import DEFAULT_RATES, match, rate_table, weighted
from .usage import append_live
from ._ranges import bootstrap, median_range, rate_difference, wilson
from .test_usage import FIXTURES
from .test_transcript import AGY, CLAUDE, CODEX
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

    def test_landing_ignores_case_of_chore_type_and_override(self):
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
            target, out = root / "ledger", root / "scores.md"
            rows = [dict(chore_type="Cargo-Test", ts="2021-01-01T00:00:00Z", result="pass"),
                    dict(chore_type="Review", ts="2021-01-01T00:00:00Z", result="pass")]
            target.write_text("".join(json.dumps(row) + "\n" for row in rows))
            result = scoreboard(target=target, output=out, repo=repo, log_dir=root,
                                landed={"REVIEW": "2020-06-01"})
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["counts"]["landed"], 2)
            text = out.read_text(encoding="utf-8")
            stamp = git(repo, "log", "-1", "--format=%aI")
            self.assertIn(f"| Cargo-Test | {stamp} | After | 1 |", text)
            self.assertIn("| Review | 2020-06-01 | After | 1 |", text)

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
    scripts_called: review/backlog-wave/logjob.py wrote it, so it is a legacy logger row."""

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
                             target=self.target, log_dir=self.root, claude_dir=CLAUDE, agy_dir=AGY,
                             codex_dir=CODEX)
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
        self.assertNotIn("ost-weighted", text)

    def test_staged_rollout(self):
        result, text = self.score(stages=json.dumps(self.stages))
        self.assertEqual(result["counts"]["staged_jobs"], 6)
        main, behaviour = text.split("### Staged rollout: behaviour per job")
        rows = [line.split(" | ") for line in main.splitlines() if line.startswith(("| 0 |", "| rg test |"))]
        # One row group per chore type and agent; no stratum has both arms, so no delta is pooled.
        self.assertEqual([r[3:7] for r in rows],
                         [["implementation", "neon", "baseline", "1"],
                          ["implementation", "astra", "used", "1"], ["implementation", "astra", "not used", "0"],
                          ["implementation", "neon", "used", "1"], ["implementation", "neon", "not used", "0"],
                          ["implementation", "neon", "unknown", "1"],
                          ["review", "claude", "used", "0"], ["review", "claude", "not used", "1"],
                          ["writer-claude", "claude", "used", "0"], ["writer-claude", "claude", "not used", "1"]])
        self.assertEqual(rows[0][:3], ["| 0", self.sha[:12], "2026-12-17T05:00:00Z"])
        # GAP-10-pre (agy) is scored on transcript_tokens, lead plus swarm member: 1,034,325 input +
        # 20,634 output = 1,054,959 tokens, 1,034,325 - 822,472 cached = 211,853 uncached. Its lead-only
        # tokens (agy's JSON usage) stay in their own column: 907,413. One job has no 95% median range.
        self.assertEqual(rows[0][8:10], ["1,054,959 [n<6]", "211,853 [n<6]"])
        self.assertEqual(rows[0][17:19], ["100.0% [20.7% to 100.0%]", "1,054,959 [n<6]"])  # Wilson for 1 of 1
        self.assertEqual(rows[0][23], "907,413 [n<6]")
        # Incl. output (Gemini 4 output x5): 252,976.6 + 5 x 20,634 = 356,146.6.
        self.assertEqual(rows[0][21:23], ["356,147 [n<6]", "356,147 [n<6]"])
        self.assertEqual(rows[0][7], "scripts_called 1/1")  # Stage 0 baseline: coverage
        # Cost-weighted (agent neon, model "model": Gemini 4, cached x0.05) on transcript_tokens:
        # 211,853 + 0.05 x 822,472 = 252,976.6.
        self.assertEqual(rows[0][19:21], ["252,977 [n<6]", "252,977 [n<6]"])
        # GAP-10: 19 planner steps (lead and member), 38 tool calls; no bs-cargo, so no lock wait.
        self.assertEqual(rows[0][14:17], ["19.0 [n<6]", "38.0 [n<6]", "0.0 [n<6]"])
        self.assertEqual(rows[1][7], "1/1 = 100.0% [20.7% to 100.0%]")  # astra adoption of rg
        self.assertEqual(rows[2][7], "—")  # the not-used row
        # Astra (OCIO2, 4,575,414 tokens) uses rg; GAP-10 (neon) too. GAP-06b predates scripts_called and
        # is a legacy logger row: counted in Jobs and Legacy logger rows, left out of every figure.
        self.assertEqual(rows[1][8], "4,575,414 [n<6]")
        self.assertEqual((rows[5][6], rows[5][8], rows[5][17], rows[5][24]), ("1", "—", "—", "1"))
        self.assertEqual([r[24] for r in rows[:5]], ["0"] * 5)
        self.assertEqual(rows[1][23], "4,575,414 [n<6]")  # no transcript_tokens: lead-only = tokens
        # Codex without a rollout: no model requests; GAP-06b predates tool_calls and behaviour.
        self.assertEqual(rows[1][14:16], ["—", "5.0 [n<6]"])
        self.assertEqual(rows[5][14:16], ["—", "—"])
        brows = [line.split(" | ") for line in behaviour.splitlines() if line.startswith("| rg test |")]
        self.assertEqual(brows[0][1:5], ["implementation", "astra", "used", "1"])
        self.assertEqual(brows[0][5:13], ["0.0 [n<6]", "0.0 [n<6]", "4.0 [n<6]", "0.0 [n<6]", "0.0 [n<6]",
                                          "2.0 [n<6]", "—", "— |"])  # no rollout: cache and compaction unknown
        # GAP-06b, the only unknown neon job, is a legacy logger row: no behaviour row.
        self.assertNotIn("| rg test | implementation | neon | unknown |", behaviour)
        self.assertEqual(rows[1][-1], "inconclusive: an arm has no jobs |")
        self.assertNotIn("%) [", text)  # no delta was computed
        self.assertIn("[ideas-ledger.md](ideas-ledger.md)", text)
        self.assertIn("final Stage 0 to Stage 12 numbering of [stage-specs.md](../stage-specs.md)", text)
        self.assertNotIn("(Revised stage order)", text)
        self.assertIn("Stage order in this plan file: 0; rg test.", text)

    def test_unresolved_stage_commit_is_pending(self):
        stages = [dict(stage="0", name="Measurement", commit="0" * 40, marks=[]),
                  dict(stage="1", name="Blocking waits", commit=None, marks=["wait_for"])]
        result, text = self.score(stages=stages)
        self.assertNotIn("staged_jobs", result["counts"])
        self.assertIn("| 0 | 000000000000 | pending (commit not found) | — |", text)
        self.assertIn("| 1 | — | pending | — |", text)
        self.assertIn("Stage order in this plan file: 0 Measurement; 1 Blocking waits.", text)

    def test_window_by_chore_type_and_agent(self):
        result, text = self.score(since="2026-12-17T06:00:00Z", window="3h", stages=self.stages)
        self.assertEqual(result["counts"]["window_jobs"], 5)
        self.assertEqual(result["counts"]["window_legacy_logger"], 1)  # GAP-06b
        self.assertIn("This window has 1 legacy logger row(s).", text)
        self.assertIn("from 2026-12-17T06:00:00+00:00 to 2026-12-17T09:00:00+00:00", text)
        main = text.split("### Window: behaviour per job")[0]
        table = {tuple(line.split(" | ")[:3]): line.split(" | ") for line in main.splitlines()
                 if line.startswith("| ") and " | " in line}
        neon = table[("| implementation", "neon", "2")]
        # Two neon jobs, but GAP-06b is a legacy logger row, so the figures are GAP-10's alone:
        # 1,054,959 tokens (transcript_tokens, whole swarm), 211,853 uncached, lead-only 907,413.
        self.assertEqual(neon[3:5], ["1,054,959 [n<6]", "211,853 [n<6]"])
        self.assertEqual(neon[18:20], ["907,413 [n<6]", "1 |"])
        # Incl. output x5: 252,976.6 + 5 x 20,634 = 356,146.6.
        self.assertEqual(neon[16:18], ["356,147 [n<6]", "356,147 [n<6]"])
        self.assertEqual(table[("| implementation", "astra", "1")][19], "0 |")
        self.assertIn(("| implementation", "astra", "1"), table)
        self.assertIn(("| implementation", "all", "3"), table)
        self.assertIn(("| review", "claude", "1"), table)
        self.assertEqual(table[("| writer-claude", "claude", "1")][7:9], ["2.0 [n<6]", "—"])  # turns; no wall
        # GAP-11: 6 model requests and 6 tool calls in the excerpt; no locking tool, so 0 lock wait.
        self.assertEqual(table[("| writer-claude", "claude", "1")][9:12], ["6.0 [n<6]", "6.0 [n<6]", "0.0 [n<6]"])
        self.assertIn("| writer-claude | claude | 1 | 0.0 [n<6] |", text)  # the behaviour table
        self.assertIn(("| all agent jobs", "all", "5"), table)
        # Cost-weighted: GAP-10 252,976.6 (agent neon; GAP-06b is legacy). GAP-11 (agent opus, Opus 5.5
        # defaults): 322 uncached + 505,545 cache
        # writes x 2.0 + 21,081,722 cached x 0.05 = 2,065,498.1. OCIO2 (astra): 85,991 + 0.05 x 4,475,065.
        self.assertEqual(neon[14], "252,977 [n<6]")
        claude = table[("| writer-claude", "claude", "1")]
        self.assertEqual(claude[14:16], ["2,065,498 [n<6]", "2,065,498 [n<6]"])
        self.assertEqual(claude[16], "3,181,573 [n<6]")  # + 5 x 223,215 output (Opus 5.5 output x5)
        self.assertEqual(table[("| implementation", "astra", "1")][14], "309,744 [n<6]")
        self.assertIn("transcript_tokens on agy (Neon) rows that carry it (whole swarm), else tokens", text)
        self.assertIn("Token source: agy (Neon) rows that carry transcript_tokens are scored on it", text)
        # GAP-06b (model gemini-4-neon-high) is a legacy logger row, so only the agent neon rate is used.
        self.assertIn("agent neon: cached x0.05, output x5 in incl.-output figures (Google AI Studio pricing", text)
        self.assertNotIn("model gemini-4:", text.split("## Staged rollout")[0])
        self.assertIn("agent opus: cached x0.05, cache writes x2, output x5 in incl.-output figures", text)
        self.assertNotIn("have no cost-weighted value", text.split("## Staged rollout")[0])
        # Overrides beat the defaults: Opus 5.5 rates with output x5 (inline), Gemini 3 for neon (file).
        rates = self.root / "rates.json"
        rates.write_text(json.dumps({"rates": [dict(agent="neon", cached=0.1, source="test file")]}))
        for option in (rates, str(rates)):
            _, alt = self.score(since="2026-12-17T06:00:00Z", window="3h", rates=option)
            self.assertIn("| implementation | neon | 2 |", alt)
            row = next(line.split(" | ") for line in alt.splitlines() if line.startswith("| implementation | neon | 2 |"))
            # Overrides come before every default, so GAP-10 takes x0.1: 211,853 + 82,247.2.
            self.assertEqual(row[14], "294,100 [n<6]")
            self.assertIn("agent neon: cached x0.1, no output ratio (test file)", alt)
            self.assertEqual(row[16:18], ["—", "—"])  # the override gives neon no output ratio
            self.assertIn("1 job(s) have no cost-weighted incl. output value", alt)
        _, alt = self.score(since="2026-12-17T06:00:00Z", window="3h", rates=json.dumps(
            [dict(agent="opus", cached=0.05, cache_write=1.25, output=5)]))
        claude = next(line.split(" | ") for line in alt.splitlines() if line.startswith("| writer-claude | claude |"))
        # The main figure stays input only: 632,253.25 + 0.05 x 21,081,722; incl. output adds 5 x 223,215.
        self.assertEqual(claude[14], "1,686,339 [n<6]")
        self.assertEqual(claude[16], "2,802,414 [n<6]")
        self.assertIn("output x5 in incl.-output figures (rates option)", alt)
        for bad in ([dict(agent="opus")], [dict(cached=0.1)], [dict(agent="opus", cached=-1)],
                    [dict(agent="opus", cached=0.1, price=3)], '{"rate": [{"agent": "opus", "cached": 0.1}]}',
                    [dict(agent="opus", cached=float("nan"))]):
            result = scoreboard(target=self.target, repo=self.repo, output=self.out, log_dir=self.root,
                                window="3h", rates=bad)
            self.assertFalse(result["ok"])
            self.assertIn("rates", result["key_lines"][0])
        # Cost sensitivity: Codex and Gemini rows re-rated at cached 0.05, 0.10 and 0.25, Claude rows kept.
        # At the default rates (Codex and Gemini 4 cached 0.05) the 0.05 column equals the default column.
        sens = {tuple(line.split(" | ")[:2]): line.split(" | ")[2:] for line in
                text.split("### Window: cost sensitivity to the cached rate")[1].split("## Staged rollout")[0]
                .splitlines() if line.startswith("| ") and " | " in line}
        self.assertIn("rate set to 0.05, 0.10 and 0.25, each", text)
        # OCIO2: 85,991 + 4,475,065 x 0.05 / 0.10 / 0.25 = 309,744.25 / 533,497.5 / 1,204,757.25.
        self.assertEqual(sens[("| implementation", "astra")][:6],
                         ["1", "1", "309,744", "309,744", "533,498", "1,204,757"])
        # GAP-10 at 0.10 is the x0.1 override figure below (294,100); 211,853 + 0.25 x 822,472 at 0.25.
        # Jobs and Re-rated leave out GAP-06b, a legacy logger row.
        self.assertEqual(sens[("| implementation", "neon")][:6],
                         ["1", "1", "252,977", "252,977", "294,100", "417,471"])
        self.assertEqual(sens[("| writer-claude", "claude")][:6],
                         ["1", "0", "2,065,498", "2,065,498", "2,065,498", "2,065,498"])
        self.assertEqual(sens[("| all agent jobs", "all")][:2], ["4", "2"])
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


class LegacyLoggerTests(unittest.TestCase):
    """Real usage-log rows of 2026-12-17 (fixtures/ledger-backlog-wave.jsonl): backlog-OP-G12b and
    backlog-GAP-12b, written by review/backlog-wave/logjob.py without the Stage 0 fields, and
    backlog-GAP-07w, written by log_job with them (and transcript_tokens for the whole swarm)."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "ledger.jsonl"
        self.rows = {r["job_id"]: r for r in map(json.loads, (FIXTURES / "ledger-backlog-wave.jsonl").read_text().splitlines())}

    def test_rule(self):
        rows = self.rows
        self.assertTrue(scores._legacy(rows["backlog-OP-G12b"]))
        self.assertTrue(scores._legacy(rows["backlog-GAP-12b"]))
        self.assertFalse(scores._legacy(rows["backlog-GAP-07w"]))  # log_job: scripts_called present
        # scripts_called null (no transcript) is a log_job row, not legacy.
        self.assertFalse(scores._legacy(dict(rows["backlog-OP-G12b"], scripts_called=None)))
        windows = dict(rows["backlog-OP-G12b"], log_path="C:\\Broadsword\\review\\backlog-wave\\OP-G12b.json")
        self.assertTrue(scores._legacy(windows))
        self.assertFalse(scores._legacy(dict(rows["backlog-OP-G12b"], job_id="OP-G12b")))
        self.assertFalse(scores._legacy(dict(rows["backlog-OP-G12b"], log_path="/review/dispatch-22/OP-G12b.json")))
        self.assertTrue(scores._legacy(dict(rows["backlog-GAP-07w"], legacy_logger=True)))

    def test_window_counts_legacy_rows_but_scores_without_them(self):
        # A log_job row from the same backlog-wave directory with no transcript: scripts_called null.
        wave = self.root / "backlog-wave"
        wave.mkdir()
        path = wave / "GAP-10n.json"
        shutil.copy(FIXTURES / "GAP-10.json", path)
        path.with_suffix(".exit").write_text("0")
        stamp = datetime(2026, 12, 17, 9, 30, tzinfo=timezone.utc).timestamp()
        os.utime(path.with_suffix(".exit"), (stamp, stamp))
        result = log_job(job_id="backlog-GAP-10n", agent="neon", model="gemini-4-neon-high",
                         chore_type="implementation", files=[path], target=self.target, log_dir=self.root,
                         claude_dir=self.root / "none", agy_dir=self.root / "none", codex_dir=self.root / "none")
        self.assertTrue(result["ok"], result)
        logged = json.loads(self.target.read_text().splitlines()[-1])
        self.assertIsNone(logged["scripts_called"])
        with self.target.open("a", encoding="utf-8") as out:
            out.write((FIXTURES / "ledger-backlog-wave.jsonl").read_text())
        before = self.target.read_text()
        out = self.root / "scoreboard.md"
        result = scoreboard(target=self.target, repo=self.root, output=out, log_dir=self.root,
                            landed={"implementation": "2026-12-18", "review": "2026-12-18"},
                            since="2026-12-17T08:00:00Z", window="2h")
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.target.read_text(), before)  # the ledger is not rewritten
        self.assertEqual((result["counts"]["window_jobs"], result["counts"]["window_legacy_logger"]), (4, 2))
        text = out.read_text(encoding="utf-8")
        self.assertIn("This window has 2 legacy logger row(s).", text)
        main = text.split("### Window: behaviour per job")[0]
        table = {tuple(line.split(" | ")[:2]): line.split(" | ") for line in main.splitlines()
                 if line.startswith("| ") and " | " in line}
        neon = table[("| implementation", "neon")]
        # Jobs 3 (GAP-07w, GAP-10n, legacy GAP-12b); figures from GAP-07w and GAP-10n only.
        # GAP-07w: transcript_tokens 30,973,266 + 163,220 = 31,136,486; GAP-10n: 887,582 + 19,831 = 907,413.
        self.assertEqual((neon[2], neon[-1]), ("3", "1 |"))
        self.assertEqual(neon[3].split(" [")[0], "16,021,950")
        self.assertEqual(neon[12], "100.0% [34.2% to 100.0%]")  # Wilson for 2 of 2, not 3 of 3
        # Lead-only: GAP-07w 437,725 + 13,719 = 451,444 and 907,413.
        self.assertEqual(neon[18].split(" [")[0], "679,428")
        # Scoring legacy GAP-12b (12,253,818 lead tokens) too would have made that lead-only median 907,413
        # (the middle of 451,444, 907,413 and 12,253,818).
        opus = table[("| review", "claude")]
        self.assertEqual(opus[2:4] + opus[12:13] + opus[-1:], ["1", "—", "—", "1 |"])
        self.assertEqual(table[("| all agent jobs", "all")][-1], "2 |")
        # Default report: the legacy rows still count as runs.
        self.assertIn("| implementation | 2026-12-18 | Before | 3 |", text)


class RateTests(unittest.TestCase):
    def test_default_rates_by_model_then_agent(self):
        table = rate_table()
        self.assertEqual(table, DEFAULT_RATES)
        cases = [("gemini-4-neon-high", "neon", 0.05), ("Gemini-4-Neon", "", 0.05), ("gemini-3.1-pro", "neon", 0.1),
                 ("gemini", "neon", 0.05), ("claude-opus-5-5", "opus", 0.05), ("claude-sonnet-5-5", "", 0.05),
                 ("claude-fable-5-2", "", 0.025), ("gpt-6.3-astra-high", "astra", 0.05), ("model", "astra", 0.05),
                 # gpt-6.3-astra: $8 input, $0.40 cached (OpenAI pricing page, verified 2026-12-17).
                 # The launchers' unversioned Opus names are Opus 5.5 (their cost_usd matches its rates).
                 ("claude-opus", "opus", 0.05), ("opus", "opus", 0.05), ("opus", "", 0.05), ("", "OPUS", 0.05),
                 ("claude-haiku-4-5", "", 0.1)]
        for model, agent, rate in cases:
            self.assertEqual(match(dict(model=model, agent=agent), table)["cached"], rate, (model, agent))
        for model, agent in (("claude-opus", "opus"), ("opus", "opus"), ("claude-opus-5-5", ""), ("claude", "")):
            self.assertEqual(match(dict(model=model, agent=agent), table)["cache_write"], 2.0, (model, agent))
        self.assertIsNone(match(dict(model="llama", agent="other"), table))

    def test_default_rates_match_ledger_cost(self):
        # Real launcher row (usage-log.jsonl, backlog-OP-G10, 2026-12-16): model "claude-opus", and the
        # CLI's own cost_usd 0.8298096. Opus 5.5 is $4/MTok input and 5x that for output, so the default
        # rates (cached x0.05, 1-hour writes x2.0) plus output x5 reproduce it; the old x0.1 / x1.25 do not.
        row = dict(job_id="backlog-OP-G10", model="claude-opus", agent="opus", tok_cache_write=69031,
                   tokens=dict(input=768069, cached=699008, output=6882), cost_usd=0.8298096)
        cost = 4e-6 * (weighted(row, match(row, rate_table())) + 5 * 6882)
        self.assertAlmostEqual(cost, row["cost_usd"], places=6)
        # The default output weight (x5) gives the same through output=True.
        self.assertAlmostEqual(4e-6 * weighted(row, match(row, rate_table()), output=True), row["cost_usd"], places=6)
        old = dict(agent="opus", cached=0.1, cache_write=1.25, source="MS0d default")
        self.assertGreater(abs(4e-6 * (weighted(row, old) + 5 * 6882) - row["cost_usd"]), 0.05)

    def test_weighted_tokens(self):
        table = rate_table()
        # Real ledger rows (usage-log.jsonl, 2026-12-16): Opus 5.5 with cache writes, Neon, Astra.
        opus = dict(model="claude-opus-5-5", agent="opus", tok_cache_write=49401,
                    tokens=dict(input=220472, cached=171059, output=10333))
        self.assertAlmostEqual(weighted(opus, match(opus, table)), 12 + 49401 * 2.0 + 171059 * 0.05)
        neon = dict(model="gemini-4-neon-high", agent="neon", tok_cache_write=None,
                    tokens=dict(input=9453168, cached=9000510, output=80474))
        self.assertAlmostEqual(weighted(neon, match(neon, table)), 452658 + 9000510 * 0.05)
        astra = dict(model="gpt-6.3-astra", agent="astra", tok_cache_write=0,
                     tokens=dict(input=516949, cached=487185, output=3205))
        self.assertAlmostEqual(weighted(astra, match(astra, table)), 29764 + 487185 * 0.05)
        # Without tok_cache_write, writes stay in uncached input at weight 1.
        self.assertAlmostEqual(weighted(dict(opus, tok_cache_write=None), match(opus, table)), 49413 + 171059 * 0.05)
        self.assertIsNone(weighted(dict(neon, tokens=dict(input=5, output=1)), match(neon, table)))
        self.assertIsNone(weighted(neon, None))
        first = rate_table([dict(model="gemini-4", cached=0.5, output=2, source="test")])[0]
        self.assertEqual(match(neon, rate_table([first])), first)
        self.assertAlmostEqual(weighted(neon, first), 452658 + 9000510 * 0.5)  # output only on request
        self.assertAlmostEqual(weighted(neon, first, output=True), 452658 + 9000510 * 0.5 + 80474 * 2)
        # Defaults: Gemini 4 and gpt-6.3-astra output x5 (price pages); no ratio for Gemini 3 or Fable 5.2.
        self.assertAlmostEqual(weighted(neon, match(neon, table), output=True), 902683.5 + 80474 * 5)
        self.assertAlmostEqual(weighted(astra, match(astra, table), output=True), 54123.25 + 3205 * 5)
        for model in ("gemini-3.1-pro", "claude-fable-5-2"):
            other = dict(neon, model=model, agent="")
            self.assertIsNotNone(weighted(other, match(other, table)))
            self.assertIsNone(weighted(other, match(other, table), output=True), model)

    def test_weighted_rejects_legacy_and_bad_counts(self):
        table = rate_table()
        # Real Dec 16 rows logged before tokens.input included cached input and cache writes.
        legacy_opus = dict(job_id="dup-audit-OP-DUP1", model="opus", agent="opus", tok_cache_write=260620,
                           tokens=dict(input=186, cached=13206228, output=52219))
        self.assertIsNone(weighted(legacy_opus, match(legacy_opus, table)))
        legacy_neon = dict(job_id="progress-ideas-neon", model="gemini-4-neon-high", agent="neon",
                           tok_cache_write=None, tokens=dict(input=439517, cached=3357621, output=36819))
        self.assertIsNone(weighted(legacy_neon, match(legacy_neon, table)))
        self.assertIsNone(scores._uncached(legacy_neon))
        self.assertEqual(scores._uncached(dict(tokens=dict(input=10, cached=10))), 0)
        # Input that covers cached but not cached + writes is legacy too.
        self.assertIsNone(weighted(dict(legacy_opus, tokens=dict(input=13206228, cached=13206228)),
                                   match(legacy_opus, table)))
        good = dict(model="gpt-6.3-astra", agent="astra", tok_cache_write=0,
                    tokens=dict(input=516949, cached=487185, output=3205))
        entry = match(good, table)
        for tokens in (dict(input=-1, cached=0), dict(input=10, cached=-1), dict(input=True, cached=0),
                       dict(input=10, cached=False), dict(input=float("nan"), cached=0)):
            self.assertIsNone(weighted(dict(good, tokens=tokens), entry), tokens)
        claude = dict(model="claude-opus-5-5", agent="opus", tokens=dict(input=10, cached=2, output=1))
        for writes in (True, -3, "5"):
            self.assertIsNone(weighted(dict(claude, tok_cache_write=writes), match(claude, table)), writes)
        with_output = dict(entry, output=2.0)
        for output in (-1, True, None):
            self.assertIsNone(weighted(dict(good, tokens=dict(good["tokens"], output=output)), with_output,
                                       output=True))

    def test_rate_table_rejects_malformed_overrides(self):
        self.assertEqual(rate_table(None), DEFAULT_RATES)
        self.assertEqual(rate_table([]), DEFAULT_RATES)
        self.assertEqual(rate_table({"rates": []}), DEFAULT_RATES)
        self.assertEqual(rate_table('{"rates": []}'), DEFAULT_RATES)
        rate = dict(agent="opus", cached=0.1)
        for bad in ({"rate": [rate]}, {"rates": None}, {}, "", "  ", 0, False, {"rates": [rate], "extra": 1},
                    '{"rates": null}', "{}", '[{"agent": "opus", "cached": NaN}]', [dict(rate, cached=float("nan"))],
                    [dict(rate, cache_write=float("inf"))], [dict(rate, output=-float("inf"))],
                    [dict(rate, cached=True)]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                rate_table(bad)


class RangeTests(unittest.TestCase):
    def test_known_values(self):
        self.assertIsNone(median_range([1, 2, 3, 4, 5]))  # min..max covers only 93.75%
        self.assertEqual(median_range([6, 1, 5, 2, 4, 3]), (1, 6))  # 96.9%
        self.assertEqual(median_range(list(range(1, 11))), (2, 9))  # 97.9%
        low, high = wilson(5, 10)
        self.assertAlmostEqual(low, 0.2366, places=4)
        self.assertAlmostEqual(high, 0.7634, places=4)
        low, high = wilson(0, 10)
        self.assertEqual(low, 0.0)
        self.assertAlmostEqual(high, 0.2775, places=4)
        self.assertIsNone(wilson(0, 0))
        # Newcombe (1998) example 1: 56/70 vs 48/80 gives -> 0.0524 to 0.3339.
        low, high = rate_difference(56, 70, 48, 80)
        self.assertAlmostEqual(low, 0.0524, places=4)
        self.assertAlmostEqual(high, 0.3339, places=4)
        self.assertIsNone(bootstrap(lambda a: sum(a), [1, 2, 3, 4, 5]))
        span = bootstrap(lambda a, b: median(a) - median(b), list(range(10, 16)), list(range(20, 26)))
        self.assertEqual(span, bootstrap(lambda a, b: median(a) - median(b), list(range(10, 16)), list(range(20, 26))))
        self.assertTrue(-15 <= span[0] <= span[1] <= -5, span)


class StratifiedRolloutTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "ledger.jsonl"
        rows = []
        def job(minute, agent, tokens, called, **extra):
            row = dict(ts=f"2026-12-17T06:{minute:02d}:00Z", chore_type="implementation", agent=agent,
                       scripts_called=called, result="pass", exit_code=0, turns=10, wall_s=100.0)
            if tokens is not None:
                row["tokens"] = dict(input=tokens, cached=tokens - 100, output=0)
            rows.append(dict(row, **extra))
        for i in range(6):
            job(i, "astra", 1000 + 10 * i, ["rg", "git"])
            job(10 + i, "astra", 2000 + 10 * i, ["git"])
            job(20 + i, "neon", 50_000, ["git"])  # another agent without rg: must not move astra's delta
        job(30, "astra", None, ["rg"])  # succeeded but logged no tokens
        self.target.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.stages = [dict(stage="1", landed_at="2026-12-17T06:00:00Z", marks=["rg"])]

    def report(self):
        out = self.root / "scoreboard.md"
        result = scoreboard(target=self.target, repo=self.root, output=out, log_dir=self.root,
                            landed={"implementation": "2026-12-17T06:00:00Z"}, stages=self.stages)
        self.assertTrue(result["ok"], result)
        return out.read_text(encoding="utf-8")

    def test_ranges_deltas_and_read_within_a_stratum(self):
        text = self.report()
        self.assertEqual(text, self.report())  # the bootstrap is seeded
        rows = {tuple(line.split(" | ")[4:6]): line.split(" | ") for line in text.splitlines()
                if line.startswith("| 1 | — |")}
        used, other = rows[("astra", "used")], rows[("astra", "not used")]
        self.assertEqual(used[6], "7")
        self.assertEqual(used[7], "7/13 = 53.8% [29.1% to 76.8%]")  # adoption of rg among astra's 13 jobs
        self.assertEqual(used[8], "1,025 [1,000 to 1,050]")  # order-statistic range of 6 values
        self.assertEqual(other[8], "2,025 [2,000 to 2,050]")
        self.assertEqual(used[17], "100.0% [64.6% to 100.0%]")  # Wilson, 7 of 7
        # Tokens per success uses only rows with tokens and an outcome: 6,150 / 6, not / 7.
        self.assertEqual(used[18].split(" [")[0], "1,025")
        # Cost-weighted tokens (astra: the Codex default, cached x0.05): 100 uncached + 0.05 x (900 + 10 i).
        self.assertEqual(used[19], "146 [145 to 148]")
        self.assertEqual(other[19], "196 [195 to 198]")
        self.assertEqual(used[20].split(" [")[0], "146")  # per success: 877.5 / 6
        self.assertEqual(used[21:23], used[19:21])  # incl. output equals input only here: output is 0
        self.assertEqual(used[23], "1,025 [1,000 to 1,050]")  # lead-only: no transcript_tokens
        self.assertEqual(used[24], "0")  # no legacy logger rows
        delta = used[25]
        self.assertTrue(delta.startswith("-1,000 (-49.4%) ["), delta)
        low, high = (float(x.replace(",", "")) for x in delta.split(" [")[1].rstrip("]").split(" to "))
        self.assertTrue(-1050 <= low <= high <= -950, delta)  # within the arms' median ranges
        self.assertTrue(used[32].startswith("+0.0 pp ["), used[32])
        self.assertTrue(used[33].startswith("-1,000 (-49.4%) ["), used[33])
        for cell in used[34:38]:  # cost-weighted median and per-success deltas: -50 of 196.25
            self.assertTrue(cell.startswith("-50 (-25.5%) ["), cell)
            low, high = (float(x.replace(",", "")) for x in cell.split(" [")[1].rstrip("]").split(" to "))
            self.assertTrue(-52.5 <= low <= high <= -47.5, cell)
        self.assertEqual(used[38], "fewer tokens per success when used |")
        self.assertEqual(rows[("neon", "used")][38], "inconclusive: an arm has no jobs |")
        self.assertIn("Rates used: agent astra: cached x0.05, output x5 in incl.-output figures (OpenAI API pricing", text)
        # Re-rated leaves out the used arm's job with no token counts (06:30): 6 of its 7 jobs.
        sens = text.split("### Staged rollout: cost sensitivity to the cached rate")[1]
        row = next(line.split(" | ") for line in sens.splitlines() if line.startswith("| 1 | implementation | astra | used"))
        self.assertEqual(row[4:6], ["7", "6"])

    def sensitivity_rows(self, used, other, jobs=6):
        """Staged sensitivity rows of a gpt-6.3-astra stratum whose arms repeat one job each:
        used and other are (uncached, cached, output)."""
        rows = []
        for i in range(jobs):
            for minute, called, (uncached, cached, output) in ((i, ["rg"], used), (10 + i, ["git"], other)):
                rows.append(dict(ts=f"2026-12-17T06:{minute:02d}:00Z", chore_type="implementation", agent="astra",
                                 model="gpt-6.3-astra", scripts_called=called, result="pass", exit_code=0,
                                 tokens=dict(input=uncached + cached, cached=cached, output=output)))
        self.target.write_text("".join(json.dumps(r) + "\n" for r in rows))
        text = self.report().split("### Staged rollout: cost sensitivity to the cached rate")[1]
        return {arm: next(line.split(" | ") for line in text.splitlines()
                          if line.startswith(f"| 1 | implementation | astra | {arm} |"))
                for arm in ("used", "not used")}

    def test_cost_sensitivity_flags_a_flip(self):
        # Used: 200 uncached, nothing cached. Not used: 100 uncached + 600 cached. The per-success delta is
        # 100 - 600 c: +70 at 0.05, +40 at 0.10 (lose) and -50 at 0.25 (win): the result flips 0.10 -> 0.25.
        rows = self.sensitivity_rows((200, 0, 0), (100, 600, 0))
        used, other = rows["used"], rows["not used"]
        # Jobs, Re-rated, median at the defaults (cached 0.05), 0.05, 0.10, 0.25, then per success likewise.
        self.assertEqual(used[4:14], ["6", "6"] + ["200"] * 8)
        self.assertEqual(other[6:10], ["130", "130", "160", "250"])
        self.assertEqual(used[14:22], ["+70", "+70", "+40", "-50", "+70", "+70", "+40", "-50"])
        self.assertEqual(used[22], "flips 0.10→0.25")
        self.assertEqual(used[23], "— |")  # cached tokens fall when used (0 - 600): no break-even
        self.assertEqual(other[14:], ["—"] * 9 + ["— |"])  # deltas sit on the used row only

    def test_cost_sensitivity_labels_and_break_even(self):
        cases = [
            # Used caches 1,000 more and saves 60 uncached: -60 + 1,000 c is -10, +40, +190, so it wins only at
            # 0.05. r* = -(-60 + 5 x 0) / 1,000 = 0.060.
            ((100, 1000, 0), (160, 0, 0), ["-10", "+40", "+190"], "cache-sensitive: win@0.05, lose@0.10/0.25",
             "0.060 |"),
            # Same, but the used arm writes 10 more output: the input-only label is unchanged and
            # r* = -(-60 + 5 x 10) / 1,000 = 0.010 counts output at 5x input.
            ((100, 1000, 10), (160, 0, 0), ["-10", "+40", "+190"], "cache-sensitive: win@0.05, lose@0.10/0.25",
             "0.010 |"),
            # The other arm caches: 70 - 1,000 c is +20, -30, -180.
            ((200, 0, 0), (130, 1000, 0), ["+20", "-30", "-180"], "lose@0.05, win@higher", "— |"),
            # A tie (exactly 0 at 0.10) is a lose: -100 + 1,000 c is -50, 0, +150. r* = 100 / 1,000.
            ((100, 1000, 0), (200, 0, 0), ["-50", "+0", "+150"], "cache-sensitive: win@0.05, lose@0.10/0.25",
             "0.100 |"),
            # Cheaper at every rate (the stratified setUp shape): 100 + 900 c vs 100 + 1,900 c.
            ((100, 900, 0), (100, 1900, 0), ["-50", "-100", "-250"], "stable", "— |"),
            # Same uncached, used caches 1,000 more: r* = -0 / 1,000 prints as 0.000, not -0.000.
            ((100, 1000, 0), (100, 0, 0), ["+50", "+100", "+250"], "stable", "0.000 |"),
        ]
        for used, other, deltas, label, break_even in cases:
            with self.subTest(used=used, other=other):
                row = self.sensitivity_rows(used, other)["used"]
                self.assertEqual(row[19:22], deltas)
                self.assertEqual(row[22], label)
                self.assertEqual(row[23], break_even)

    def test_cost_sensitivity_label_with_small_arms_is_inconclusive(self):
        row = self.sensitivity_rows((200, 0, 0), (100, 600, 0), jobs=5)["used"]
        self.assertEqual(row[4], "5")
        self.assertEqual(row[22], "flips 0.10→0.25; inconclusive [n<6]")

    def test_empty_used_arm_has_no_sensitivity_row(self):
        # No job calls rg: the not used arm has a row with no deltas, the used arm none (not a row of dashes).
        self.target.write_text("".join(line.replace('"rg", ', "") + "\n"
                                       for line in self.target.read_text().splitlines()
                                       if '"tokens"' in line))
        text = self.report().split("### Staged rollout: cost sensitivity to the cached rate")[1]
        arms = [line.split(" | ")[3] for line in text.splitlines() if line.startswith("| 1 | implementation | astra |")]
        self.assertEqual(arms, ["not used"])
        main = self.report().split("### Staged rollout: behaviour per job")[0]
        used = next(line.split(" | ") for line in main.splitlines()
                    if line.startswith("| 1 | — | 2026-12-17T06:00:00Z | implementation | astra | used"))
        self.assertEqual(used[6:8], ["0", "0/12 = 0.0% [0.0% to 24.2%]"])  # the main table keeps adoption

    def test_small_arms_are_inconclusive(self):
        self.target.write_text("".join(line + "\n" for line in self.target.read_text().splitlines()
                                       if 'T06:0' not in line or 'T06:05' in line))
        text = self.report()
        row = next(line.split(" | ") for line in text.splitlines() if line.startswith("| 1 | — | 2026-12-17T06:00:00Z | implementation | astra | used"))
        self.assertTrue(row[25].endswith("[n<6]"), row[25])
        self.assertEqual(row[38], "inconclusive: under 6 jobs with tokens and outcome in an arm |")


class LockWaitTests(unittest.TestCase):
    """bs-cargo/bs-lock rows written by append_live(identify=True), the path locking.phase
    uses, joined onto log_job rows of real recorded runs."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "ledger.jsonl"
        self.now = time.time()
        self.enterContext(patch.dict(os.environ, BS_USAGE_LOG=str(self.target)))
        for name in ("BS_JOB_ID", "BS_JOB_AGENT", "BS_JOB_MODEL", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID",
                     "CODEX_SESSION_ID", "ANTIGRAVITY_SOURCE_METADATA"):
            self.enterContext(patch.dict(os.environ, {name: ""}))
            del os.environ[name]

    def lock_row(self, branch, wait_s, **env):
        repo = self.root / branch.replace("/", "_")
        if not repo.exists():
            init(repo)
            git(repo, "checkout", "-qb", branch)
        here = os.getcwd()
        os.chdir(repo)
        try:
            with patch.dict(os.environ, env):
                append_live(Run("bs-cargo", self.root), self.target, "cargo-test", "cargo test", 0, 1.0,
                            identify=True, wait_s=wait_s, hold_s=1.0)
        finally:
            os.chdir(here)

    def job(self, source, name, agent, kind, start, end, **options):
        path = self.root / name
        shutil.copy(FIXTURES / source, path)
        path.with_suffix(".start").write_text(str(start))
        path.with_suffix(".exit").write_text("0")
        os.utime(path.with_suffix(".exit"), (end, end))
        params = dict(claude_dir=CLAUDE, agy_dir=AGY, codex_dir=CODEX) | options
        result = log_job(job_id=name.split(".")[0], agent=agent, model="model", chore_type=kind, files=[path],
                         target=self.target, log_dir=self.root, **params)
        self.assertTrue(result["ok"], result)

    def test_lock_wait_by_session_branch_and_job_id(self):
        session = "70087fcb-5f18-4d93-aa67-cfe4c983d8f9"  # GAP-11's Claude session
        # A Codex orchestrator's thread leaks in; the opus branch picks the Claude session.
        self.lock_row("linux/opus/GAP11-r", 12.5, CLAUDE_CODE_SESSION_ID=session,
                      CODEX_THREAD_ID="01a2823f-d65a-7152-a35e-b07f1eb213ac")
        self.lock_row("linux/neon/GAP10-r", 30.0)  # no session: the branch is the job id
        self.lock_row("main", 2.0, BS_JOB_ID="OP-G10")
        rows = [json.loads(line) for line in self.target.read_text().splitlines()]
        self.assertEqual([(r["job_id"], r.get("job_source")) for r in rows],
                         [(session, "CLAUDE_CODE_SESSION_ID"), ("linux/neon/GAP10-r", "branch"), ("OP-G10", "BS_JOB_ID")])
        now = self.now
        self.job("GAP-11.json", "GAP-11.json", "Opus", "writer-claude", now - 600, now + 300)
        self.job("GAP-10.json", "GAP-10.json", "Neon", "implementation", now - 600, now + 300)
        # The same branch an hour earlier: its run does not cover the lock row. No bs-cargo in
        # its scripts_called, so its lock wait is 0.
        self.job("GAP-10.json", "GAP10b.json", "Neon", "implementation", now - 7200, now - 3600)
        self.job("OP-G10.json", "OP-G10.json", "Opus", "review", now - 600, now + 300)
        self.job("OCIO2-codex.jsonl", "OCIO2.jsonl", "Astra", "implementation", now - 600, now + 300)
        # No transcript: scripts_called is unknown, so no lock wait can be inferred.
        self.job("GAP-11.json", "GAP11c.json", "Opus", "writer-claude", now - 600, now + 300,
                 claude_dir=self.root / "none")
        out = self.root / "scoreboard.md"
        since = datetime.fromtimestamp(now - 3 * 3600, timezone.utc).isoformat()
        result = scoreboard(target=self.target, repo=self.root / "main", output=out, log_dir=self.root,
                            since=since, window="4h")
        self.assertTrue(result["ok"], result)
        main = out.read_text(encoding="utf-8").split("### Window: behaviour per job")[0]
        table = {tuple(line.split(" | ")[:2]): line.split(" | ") for line in main.splitlines()
                 if line.startswith("| ") and " | " in line}
        self.assertEqual(table[("| writer-claude", "claude")][2], "2")
        self.assertEqual(table[("| writer-claude", "claude")][11], "12.5 [n<6]")  # GAP11c is unknown
        self.assertEqual(table[("| implementation", "neon")][11], "15.0 [n<6]")  # median of 30 and 0
        self.assertEqual(table[("| review", "claude")][11], "2.0 [n<6]")
        self.assertEqual(table[("| implementation", "astra")][11], "0.0 [n<6]")

    def test_wait_for_rows_are_not_lock_wait(self):
        """wait_for rows carry wait_s (time blocked on a build, pid or agy task) and no hold_s.
        They must not add to the job's lock wait (NR-S1 finding 1)."""
        self.lock_row("main", 2.0, BS_JOB_ID="OP-G10")
        log = self.root / "build.log"
        log.write_text("compiling\n")
        with patch.dict(os.environ, BS_JOB_ID="OP-G10", BS_CHORES_JOB_DIR=str(self.root / "jobs")):
            waited = wait_for(log=log, marker=r"^\[done\] ", timeout_s=1.2, log_dir=self.root)
        self.assertEqual(waited["counts"]["code"], 75, waited)
        rows = [json.loads(line) for line in self.target.read_text().splitlines()]
        self.assertEqual([(r["chore_type"], r["job_id"]) for r in rows], [("cargo-test", "OP-G10"), ("wait_for", "OP-G10")])
        self.assertGreaterEqual(rows[1]["wait_s"], 1.2)
        self.assertIsNone(rows[1].get("hold_s"))
        now = self.now
        self.job("OP-G10.json", "OP-G10.json", "Opus", "review", now - 600, now + 300)
        out = self.root / "scoreboard.md"
        since = datetime.fromtimestamp(now - 3 * 3600, timezone.utc).isoformat()
        result = scoreboard(target=self.target, repo=self.root / "main", output=out, log_dir=self.root,
                            since=since, window="4h")
        self.assertTrue(result["ok"], result)
        main = out.read_text(encoding="utf-8").split("### Window: behaviour per job")[0]
        table = {tuple(line.split(" | ")[:2]): line.split(" | ") for line in main.splitlines()
                 if line.startswith("| ") and " | " in line}
        self.assertEqual(table[("| review", "claude")][11], "2.0 [n<6]")
        # Directly: the job copy sums only the bs-cargo row.
        receipts = [json.loads(line) for line in self.target.read_text().splitlines()]
        job = next(r for r in receipts if r.get("chore_type") == "review")
        scored = scores._with_lock_wait([job], receipts)
        self.assertEqual(scored[0][scores._LOCK], 2.0)


class OverlapTests(unittest.TestCase):
    def test_heavy_overlap(self):
        self.assertEqual(_overlap((0, 10), (5, 15)), 0.5)
        self.assertEqual(_overlap((0, 10), (20, 30)), 0.0)
        self.assertEqual(_overlap((0, 10), (2, 4)), 1.0)
        self.assertIsNone(_overlap(None, (0, 1)))

    def test_read_marks_heavily_overlapping_arms_inconclusive(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        target = root / "ledger.jsonl"
        rows = []
        for i in range(8):
            for minute, called, tokens in ((i, ["rg"], 1000 + 40 * i), (20 + i, ["git"], 1030 + 40 * i)):
                rows.append(dict(ts=f"2026-12-17T06:{minute:02d}:00Z", chore_type="implementation", agent="astra",
                                 scripts_called=called, result="pass", exit_code=0,
                                 tokens=dict(input=tokens, cached=0, output=0)))
        target.write_text("".join(json.dumps(r) + "\n" for r in rows))
        out = root / "scoreboard.md"
        result = scoreboard(target=target, repo=root, output=out, log_dir=root,
                            landed={"implementation": "2026-12-17T06:00:00Z"}, stages=[dict(stage="1", landed_at="2026-12-17T06:00:00Z", marks=["rg"])])
        self.assertTrue(result["ok"], result)
        used = next(line for line in out.read_text(encoding="utf-8").splitlines()
                    if line.startswith("| 1 | — |") and "| used |" in line)
        self.assertRegex(used, r"inconclusive: arm ranges overlap heavily \(\d+% of the narrower range\) \|$")
