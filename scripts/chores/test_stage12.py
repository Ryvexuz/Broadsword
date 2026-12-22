"""Tests for the Stage 12 measurement prerequisites: effort logging, the scoreboard's effort and
speed section, and verified vs unconfirmed rates."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

if not __package__:
    __import__("_discover").adopt(globals())

from . import _effort
from . import _rates
from . import scores
from .usage import log_job

SID = "11111111-2222-3333-4444-555555555555"
CID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
TID = "99999999-8888-7777-6666-555555555555"


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


class EffortOfTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.claude = self.root / "claude"
        self.agy = self.root / "agy"
        self.codex = self.root / "codex"
        self.dirs = dict(claude_dir=self.claude, agy_dir=self.agy, codex_dir=self.codex)
        self.enterContext(mock.patch.dict(os.environ, {}, clear=False))
        os.environ.pop("BS_EFFORT", None)

    def claude_job(self, efforts):
        job = self.root / "C.json"
        job.write_text(json.dumps({"session_id": SID, "result": "ok"}))
        write_jsonl(self.claude / "proj" / f"{SID}.jsonl",
                    [{"type": "assistant", "effort": e, "message": {"model": "claude-opus-5-6"}} for e in efforts])
        return job

    def test_normalize_and_model_suffix(self):
        self.assertEqual(_effort.normalize("HIGH"), "high")
        self.assertEqual(_effort.normalize("default"), "provider default")
        self.assertIsNone(_effort.normalize(""))
        self.assertEqual(_effort.from_model("gemini-4-neon-medium"), "medium")
        self.assertEqual(_effort.from_model("gpt-6.3-astra-xhigh"), "xhigh")
        self.assertIsNone(_effort.from_model("claude-opus"))
        self.assertIsNone(_effort.from_model(None))

    def test_explicit_beats_env_and_suffix(self):
        with mock.patch.dict(os.environ, {"BS_EFFORT": "low"}):
            self.assertEqual(_effort.effort_of([], "gemini-4-neon-high", explicit="medium", **self.dirs),
                             ("medium", "explicit"))
            self.assertEqual(_effort.effort_of([], "gemini-4-neon-high", **self.dirs), ("low", "env BS_EFFORT"))
        self.assertEqual(_effort.effort_of([], "gemini-helium-high", **self.dirs), ("high", "model suffix"))

    def test_claude_transcript_effort(self):
        job = self.claude_job(["medium", "medium"])
        self.assertEqual(_effort.effort_of([job], "claude-opus", **self.dirs), ("medium", "transcript"))
        job = self.claude_job(["medium", "high"])
        self.assertEqual(_effort.effort_of([job], "claude-opus", **self.dirs)[0], "mixed")

    def test_agy_transcript_model_suffix(self):
        job = self.root / "N.json"
        job.write_text(json.dumps({"conversation_id": CID}))
        write_jsonl(self.agy / CID / ".system_generated" / "logs" / "transcript_full.jsonl",
                    [{"type": "PLANNER_RESPONSE", "model": "gemini-4-neon-low"}])
        self.assertEqual(_effort.effort_of([job], "gemini", **self.dirs), ("low", "transcript model"))

    def test_codex_turn_context_effort(self):
        job = self.root / "K.jsonl"
        write_jsonl(job, [{"type": "thread.started", "thread_id": TID}])
        write_jsonl(self.codex / "2026" / "12" / "21" / f"rollout-2026-12-21T10-00-00-{TID}.jsonl",
                    [{"type": "turn_context", "payload": {"model": "gpt-6.3-astra", "effort": "xhigh"}}])
        self.assertEqual(_effort.effort_of([job], "gpt-6.3-astra", **self.dirs), ("xhigh", "transcript"))

    def test_unknown_is_not_guessed(self):
        self.assertEqual(_effort.effort_of([self.root / "missing.json"], "claude-opus", **self.dirs),
                         (None, "unknown"))
        job = self.claude_job([])
        self.assertEqual(_effort.effort_of([job], "claude-opus", **self.dirs), (None, "unknown"))

    def test_row_effort_and_backfill(self):
        self.assertEqual(_effort.row_effort({"effort": "Medium", "model": "gemini-4-neon-high"}), "medium")
        self.assertEqual(_effort.row_effort({"effort": None, "model": "gemini-4-neon-high"}), "unknown")
        self.assertEqual(_effort.row_effort({"model": "gemini-helium-high"}), "high")
        self.assertEqual(_effort.row_effort({"model": "claude-opus"}), "unknown")
        self.claude_job(["high"])
        with mock.patch.dict(os.environ, {"BS_CLAUDE_PROJECTS": str(self.claude)}):
            self.assertEqual(_effort.backfill_effort({"agent": "claude", "model": "claude-opus", "session_id": SID}),
                             "high")
            self.assertIsNone(_effort.backfill_effort({"agent": "claude", "model": "claude-opus"}))


class LogJobEffortTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "usage-log.jsonl"
        os.environ.pop("BS_EFFORT", None)
        self.enterContext(mock.patch.dict(os.environ, {"BS_CLAUDE_PROJECTS": str(self.root / "none")}))

    def log(self, model, **options):
        job = self.root / "job.json"
        if not job.exists():
            job.write_text(json.dumps({"result": "ok", "usage": {"input_tokens": 10, "output_tokens": 2}}))
        result = log_job(job_id="J", agent="claude", model=model, chore_type="review", files=[job],
                         target=self.target, log_dir=self.root, **options)
        self.assertTrue(result["ok"], result)
        return json.loads(self.target.read_text().splitlines()[-1])

    def test_effort_option_is_logged(self):
        row = self.log("claude-opus", effort="medium")
        self.assertEqual((row["effort"], row["effort_source"]), ("medium", "explicit"))

    def test_model_suffix_is_logged(self):
        row = self.log("gemini-4-neon-high")
        self.assertEqual((row["effort"], row["effort_source"]), ("high", "model suffix"))

    def test_unknown_effort_is_none(self):
        row = self.log("claude-opus")
        self.assertIsNone(row["effort"])
        self.assertEqual(row["effort_source"], "unknown")

    def test_provider_default_is_kept(self):
        row = self.log("claude-opus", effort="provider default")
        self.assertEqual(row["effort"], "provider default")


def job(kind, agent, model, wall, miss=None, **extra):
    row = dict(ts="2026-12-20T10:00:00Z", job_id=f"backlog-{kind}-{agent}-{wall}", agent=agent, model=model,
               chore_type=kind, wall_s=wall, commands=["x"], tokens=dict(input=10, cached=5, output=1))
    if miss is not None:
        row["cache_miss_full"] = miss
    row.update(extra)
    return row


class EffortSpeedSectionTests(unittest.TestCase):
    def test_p90_nearest_rank(self):
        self.assertIsNone(scores._p90([]))
        self.assertEqual(scores._p90([5]), 5)
        self.assertEqual(scores._p90(list(range(1, 11))), 9)
        self.assertEqual(scores._p90([3, 1, 2]), 3)

    def test_groups_by_effort_with_median_p90_and_misses(self):
        rows = [job("review", "neon", "gemini-4-neon-high", 100, 0),
                job("review", "neon", "gemini-4-neon-high", 200, 2),
                job("review", "neon", "gemini-4-neon-high", 300, 0),
                job("review", "neon", "gemini-4-neon-medium", 50, 1),
                job("review", "claude", "claude-opus", 40, 0, effort="medium"),
                job("review", "claude", "claude-opus", 60, 0, effort=None),
                dict(ts="2026-12-20T10:00:00Z", chore_type="build", wall_s=1.0)]
        lines = scores._effort_speed(rows, None, None, False)
        table = {tuple(l.split(" | ")[:3]): [c.strip() for c in l.split(" | ")] for l in lines if l.startswith("| ")}
        neon_high = table[("| review", "neon", "high")]
        self.assertEqual(neon_high[3:6], ["3", "200.0", "300.0"])
        self.assertEqual(neon_high[6:], ["3", "2", "0.67", "1 |"])
        self.assertEqual(table[("| review", "neon", "medium")][3:6], ["1", "50.0", "50.0"])
        self.assertEqual(table[("| review", "neon", "all")][3], "4")
        self.assertEqual(table[("| review", "claude", "medium")][3], "1")
        self.assertEqual(table[("| review", "claude", "unknown")][3], "1")
        self.assertNotIn(("| build", "", "unknown"), table)
        self.assertIn("## Effort and speed (Stage 12)", lines)


class Stage12RatesTests(unittest.TestCase):
    def setUp(self):
        self.table = _rates.rate_table()

    def entry(self, model, agent=""):
        return _rates.match(dict(model=model, agent=agent), self.table)

    def test_verified_sonnet_and_opus_5_6(self):
        for model, price in (("claude-sonnet", 2.0), ("claude-sonnet-5-6", 2.0), ("claude-opus-5-6", 4.0)):
            e = self.entry(model, "claude")
            self.assertTrue(_rates.priced(e), model)
            self.assertTrue(e["verified"], model)
            self.assertEqual((e["cached"], e["cache_write"], e["output"]), (0.05, 2.0, 5.0), model)
            self.assertEqual(e["input_usd_per_mtok"], price, model)
            self.assertEqual(e["billing"], "api-equivalent", model)

    def test_sonnet_ledger_cost_matches_verified_rate(self):
        # Real ledger row (claude-sonnet): cost_usd 0.3509892. Sonnet 5.6 rates reproduce it; x0.10 reads do not.
        row = None
        ledger = Path(__file__).resolve().parents[2] / "review" / "feed" / "usage-log.jsonl"
        if ledger.is_file():
            for line in ledger.read_text().splitlines():
                r = json.loads(line)
                if r.get("model") == "claude-sonnet" and r.get("cost_usd"):
                    row = r
                    break
        if row is None:
            self.skipTest("no claude-sonnet ledger row available")
        e = self.entry("claude-sonnet", "claude")
        self.assertAlmostEqual(2e-6 * _rates.weighted(row, e, output=True), row["cost_usd"], places=6)

    def test_unconfirmed_candidates_stay_unpriced(self):
        for model in ("gemini-helium-high", "gemini-helium-medium", "claude-haiku-5-5", "gpt-6.2-sol",
                      "gpt-6-luna", "gpt-6.1-terra", "gpt-5.6-sol"):
            e = self.entry(model)
            self.assertIsNotNone(e, model)
            self.assertFalse(_rates.priced(e), model)
            self.assertFalse(e["verified"], model)
            self.assertIn("flat-rate", e["billing"], model)
            self.assertIsNone(_rates.weighted(dict(tokens=dict(input=100, cached=50)), e), model)
            self.assertIn("no cost-weighted value", _rates.label(e), model)

    def test_existing_rates_unchanged(self):
        self.assertEqual(self.entry("claude-haiku-4-5")["cached"], 0.1)
        self.assertEqual(self.entry("gpt-6.3-astra-high", "astra")["cached"], 0.05)
        self.assertEqual(self.entry("gemini-4-neon-high", "neon")["input_usd_per_mtok"], 3.0)
        self.assertEqual(self.entry("claude-opus", "claude")["cached"], 0.05)

    def test_overrides_accept_billing_keys(self):
        table = _rates.rate_table([{"model": "gemini-helium", "cached": 0.05, "billing": "api price",
                                    "verified": True, "input_usd_per_mtok": 1.0}])
        self.assertEqual(table[0]["billing"], "api price")
