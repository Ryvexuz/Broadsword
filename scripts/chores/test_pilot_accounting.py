"""Tests for PPM pilot accounting records using real Claude/Codex/agy fixtures and usage-log rows."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import ppm_accounting
from .pilot_accounting import (
    append_pilot_records,
    dedupe_records,
    make_pilot_record,
    pilot_record_from_log,
    pilot_record_from_usage_row,
    summarize_pilot_records,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"

# Real usage-log.jsonl style rows representing Claude, Codex, and agy jobs.
REAL_USAGE_ROWS = [
    {
        "ts": "2026-12-14T21:51:53.897-08:00",
        "job_id": "AS-01",
        "agent": "astra",
        "model": "gpt-6.3-astra",
        "chore_type": "implementation",
        "commands": ["codex exec"],
        "wall_s": 924.674,
        "tokens": {"input": 9257746, "cached": 9103227, "output": 32557, "reasoning": 11987},
        "tok_cache_write": 0,
        "cost_usd": None,
        "turns": 1,
        "result": "pass",
        "exit_code": 0,
        "git_sha": "6dc0e9f",
        "log_path": "/review/team-wave1/AS-01.log",
        "backfilled": True,
    },
    {
        "ts": "2026-12-14T22:03:20.121-08:00",
        "job_id": "OP-05",
        "agent": "opus",
        "model": "claude-opus-5-5",
        "chore_type": "review",
        "commands": ["claude -p"],
        "wall_s": 102.294,
        "tokens": {"input": 220472, "cached": 171059, "output": 10333, "reasoning": 6676},
        "tok_cache_write": 49401,
        "cost_usd": 0.6361278,
        "turns": 11,
        "result": "CHANGES",
        "exit_code": 0,
        "git_sha": "6dc0e9f",
        "log_path": "/review/team-wave2/OP-05.json",
        "backfilled": True,
    },
    {
        "ts": "2026-12-15T01:12:00.000-08:00",
        "job_id": "NE-01",
        "agent": "neon",
        "model": "gemini-4-neon-high",
        "chore_type": "implementation",
        "commands": ["agy -p"],
        "wall_s": 639.181,
        "tokens": {"input": 5422394, "cached": 5117189, "output": 54349, "reasoning": 26625},
        "tok_cache_write": None,
        "cost_usd": None,
        "turns": 1,
        "result": "pass",
        "exit_code": 0,
        "git_sha": "2f1e253",
        "log_path": "/review/team-wave2/NE-01.json",
        "backfilled": True,
    },
]


class PilotAccountingTests(unittest.TestCase):
    def test_real_provider_fixtures_claude_codex_agy(self) -> None:
        claude = pilot_record_from_log(
            FIXTURES / "OP-47.json",
            task="PPM-diag-1",
            run="49478411107",
            attempt=1,
            model="claude-opus-5-5",
            diagnosis_correct=True,
        )
        # Claude: all_input=813743, cache_read=743437 => uncached = 28 + 70278 = 70306
        self.assertEqual(claude["uncached_input_tokens"], 70306)
        self.assertEqual(claude["cached_input_tokens"], 743437)
        self.assertEqual(claude["output_tokens"], 17314)
        self.assertEqual(claude["wall_s"], 160.025)
        self.assertEqual(claude["retries"], 0)
        self.assertIs(claude["diagnosis_correct"], True)
        self.assertEqual(claude["model"], "claude-opus-5-5")

        agy = pilot_record_from_log(
            FIXTURES / "NE-01.json",
            task="PPM-diag-2",
            run="49478411107",
            attempt=1,
            model="gemini-4-neon-high",
            diagnosis_correct=True,
        )
        # agy: all_input=5422394, cache_read=5117189 => uncached=305205
        self.assertEqual(agy["uncached_input_tokens"], 305205)
        self.assertEqual(agy["cached_input_tokens"], 5117189)
        self.assertEqual(agy["output_tokens"], 54349)
        self.assertEqual(agy["wall_s"], 639.181)

        codex = pilot_record_from_log(
            FIXTURES / "W5B.jsonl",
            task="PPM-diag-3",
            run="49478411107",
            attempt=1,
            model="gpt-6.3-astra",
            diagnosis_correct=False,
        )
        # Codex: input=12201849 (includes cached=12042594) => uncached=159255; wall unavailable => None
        self.assertEqual(codex["uncached_input_tokens"], 159255)
        self.assertEqual(codex["cached_input_tokens"], 12042594)
        self.assertEqual(codex["output_tokens"], 31207)
        self.assertIsNone(codex["wall_s"])
        self.assertIs(codex["diagnosis_correct"], False)

    def test_unavailable_counters_are_null_never_zero(self) -> None:
        # Plain Codex text summary omits cache/output split and wall time.
        plain_codex = pilot_record_from_log(
            FIXTURES / "AS-01.txt",
            task="PPM-plain",
            run="r1",
            attempt=None,
        )
        self.assertIsNone(plain_codex["model"])
        self.assertIsNone(plain_codex["uncached_input_tokens"])
        self.assertIsNone(plain_codex["cached_input_tokens"])
        self.assertIsNone(plain_codex["output_tokens"])
        self.assertIsNone(plain_codex["wall_s"])
        self.assertIsNone(plain_codex["retries"])
        self.assertIsNone(plain_codex["diagnosis_correct"])

        # Receipt with no usage block at all (OP-08.json) keeps every counter null.
        no_usage = pilot_record_from_log(
            FIXTURES / "OP-08.json",
            task="PPM-empty",
            run="r2",
            attempt=None,
        )
        for field in (
            "model",
            "uncached_input_tokens",
            "cached_input_tokens",
            "output_tokens",
            "wall_s",
            "retries",
            "diagnosis_correct",
        ):
            self.assertIsNone(no_usage[field], field)

        # Missing counters in a usage-log.jsonl row also remain null.
        sparse_row = pilot_record_from_usage_row(
            {"job_id": "J1", "model": "", "wall_s": None, "tokens": {"input": 500, "cached": None, "output": None}}
        )
        self.assertIsNone(sparse_row["model"])
        self.assertIsNone(sparse_row["uncached_input_tokens"])
        self.assertIsNone(sparse_row["cached_input_tokens"])
        self.assertIsNone(sparse_row["output_tokens"])
        self.assertIsNone(sparse_row["wall_s"])
        self.assertIsNone(sparse_row["retries"])
        self.assertIsNone(sparse_row["diagnosis_correct"])

    def test_usage_log_rows_and_retry_deduplication(self) -> None:
        r_codex = pilot_record_from_usage_row(
            REAL_USAGE_ROWS[0], task="T-fail-1", run="49478411107", attempt=1, diagnosis_correct=False
        )
        r_claude = pilot_record_from_usage_row(
            REAL_USAGE_ROWS[1], task="T-fail-1", run="49478411107", attempt=2, diagnosis_correct=True
        )
        r_agy = pilot_record_from_usage_row(
            REAL_USAGE_ROWS[2], task="T-fail-2", run="49756054707", attempt=1, diagnosis_correct=True
        )

        # Verify exact uncached = input - cached from real usage-log rows.
        self.assertEqual(r_codex["uncached_input_tokens"], 9257746 - 9103227)
        self.assertEqual(r_claude["uncached_input_tokens"], 220472 - 171059)
        self.assertEqual(r_agy["uncached_input_tokens"], 5422394 - 5117189)

        # Replay/duplicate submissions of the exact same (task, run, attempt) must NOT inflate counts.
        stream = [r_codex, r_codex, r_claude, r_claude, r_claude, r_agy, r_agy]
        deduped, skipped = dedupe_records(stream)
        self.assertEqual(len(deduped), 3)
        self.assertEqual(skipped, 4)

        summary = summarize_pilot_records(stream)
        # T-fail-1 had 2 attempts (1 retry); T-fail-2 had 1 attempt (0 retries) => 2 distinct runs, 1 total retry.
        self.assertEqual(summary["distinct_runs"], 2)
        self.assertEqual(summary["deduped_attempts"], 3)
        self.assertEqual(summary["duplicates_skipped"], 4)
        self.assertEqual(summary["total_retries"], 1)
        self.assertEqual(summary["diagnosis"], {"correct": 2, "incorrect": 0, "unknown": 0})

        job1 = next(j for j in summary["jobs"] if j["task"] == "T-fail-1")
        self.assertEqual(job1["retries"], 1)
        self.assertEqual(job1["attempts"], [1, 2])
        self.assertIs(job1["diagnosis_correct"], True)
        self.assertEqual(
            job1["uncached_input_tokens"],
            r_codex["uncached_input_tokens"] + r_claude["uncached_input_tokens"],
        )
        self.assertEqual(
            job1["output_tokens"],
            r_codex["output_tokens"] + r_claude["output_tokens"],
        )
        self.assertAlmostEqual(job1["wall_s"], 924.674 + 102.294, places=3)

    def test_exact_replay_folds_agent_case(self) -> None:
        # The real OCIO bs-lock row was written with agent "Astra"; other rows use "astra".
        rows = [json.loads(line) for line in (FIXTURES / "ledger-agent-case.jsonl").read_text().splitlines()]
        row = {k: v for k, v in rows[1].items() if k not in ("ts", "log_path")}
        upper = pilot_record_from_usage_row(row)
        lower = pilot_record_from_usage_row(dict(row, agent="astra"))
        self.assertTrue(upper["attempt_ambiguous"])
        self.assertEqual(dedupe_records([upper, lower])[1], 1)
        other = pilot_record_from_usage_row(dict(row, agent="neon"))
        self.assertEqual(dedupe_records([upper, other])[1], 0)

    def test_missing_counter_in_one_attempt_keeps_aggregate_null(self) -> None:
        a1 = make_pilot_record(
            task="T-partial",
            run="R1",
            attempt=1,
            model="gpt-6.3-astra",
            uncached_input_tokens=100,
            cached_input_tokens=200,
            output_tokens=50,
            wall_s=None,  # unavailable on attempt 1
            diagnosis_correct=False,
        )
        a2 = make_pilot_record(
            task="T-partial",
            run="R1",
            attempt=2,
            model="gpt-6.3-astra",
            uncached_input_tokens=150,
            cached_input_tokens=300,
            output_tokens=75,
            wall_s=12.5,
            diagnosis_correct=True,
        )
        summary = summarize_pilot_records([a1, a2])
        self.assertEqual(summary["distinct_runs"], 1)
        self.assertEqual(summary["total_retries"], 1)
        self.assertEqual(summary["totals"]["uncached_input_tokens"], 250)
        self.assertEqual(summary["totals"]["cached_input_tokens"], 500)
        self.assertEqual(summary["totals"]["output_tokens"], 125)
        # wall_s was unavailable on attempt 1 => must stay null, never 0 + 12.5
        self.assertIsNone(summary["totals"]["wall_s"])
        self.assertIsNone(summary["jobs"][0]["wall_s"])

    def test_append_jsonl_dedupes_across_writes_and_chore_cli(self) -> None:
        r1 = pilot_record_from_log(
            FIXTURES / "OP-47.json",
            task="T-cli",
            run="49478411107",
            attempt=1,
            model="claude-opus-5-5",
            diagnosis_correct=False,
        )
        r2 = pilot_record_from_log(
            FIXTURES / "NE-01.json",
            task="T-cli",
            run="49478411107",
            attempt=2,
            model="gemini-4-neon-high",
            diagnosis_correct=True,
        )
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "pilot-accounting.jsonl"
            w1, s1 = append_pilot_records(ledger, [r1, r1, r2])
            self.assertEqual((w1, s1), (2, 1))
            # Second append with overlapping (task, run, attempt) writes 0 and skips 2.
            w2, s2 = append_pilot_records(ledger, [r1, r2])
            self.assertEqual((w2, s2), (0, 2))

            res = ppm_accounting(ledger, log_dir=tmp)
            self.assertTrue(res["ok"])
            self.assertEqual(res["counts"]["distinct_runs"], 1)
            self.assertEqual(res["counts"]["retries"], 1)
            self.assertEqual(res["counts"]["diagnosis_correct"], 1)

            cli_proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "scripts.chores.pilot_accounting",
                    str(ledger),
                    "--log-dir",
                    tmp,
                ],
                cwd=Path(__file__).resolve().parents[2],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(cli_proc.stderr, "")
            obj = json.loads(cli_proc.stdout)
            self.assertEqual(obj["counts"]["distinct_runs"], 1)
            self.assertEqual(obj["counts"]["retries"], 1)
            logged = json.loads(Path(obj["log_path"]).read_text(encoding="utf-8"))
            self.assertEqual(logged["distinct_runs"], 1)
            self.assertEqual(logged["total_retries"], 1)

    def test_missing_attempt_reruns_same_job_id_and_git_sha_not_merged(self) -> None:
        # Two real usage-log rows for the same job_id and git_sha with no `attempt` field.
        row_first = dict(REAL_USAGE_ROWS[0])
        row_rerun = {
            **REAL_USAGE_ROWS[0],
            "ts": "2026-12-14T22:15:04.512-08:00",
            "wall_s": 312.5,
            "tokens": {"input": 1500000, "cached": 1400000, "output": 12000, "reasoning": 4000},
            "log_path": "/review/team-wave1/AS-01-rerun.log",
        }
        rec1 = pilot_record_from_usage_row(row_first, diagnosis_correct=False)
        rec2 = pilot_record_from_usage_row(row_rerun, diagnosis_correct=True)
        self.assertIsNone(rec1["attempt"])
        self.assertIsNone(rec2["attempt"])
        self.assertFalse(rec1["attempt_ambiguous"])
        self.assertFalse(rec2["attempt_ambiguous"])
        self.assertEqual(rec1["task"], rec2["task"])
        self.assertEqual(rec1["run"], rec2["run"])

        # Real reruns must NOT be merged away as duplicates.
        deduped, skipped = dedupe_records([rec1, rec2])
        self.assertEqual(len(deduped), 2)
        self.assertEqual(skipped, 0)

        # Exact replays of those same rows still deduplicate cleanly.
        deduped_replay, skipped_replay = dedupe_records([rec1, rec1, rec2, rec2])
        self.assertEqual(len(deduped_replay), 2)
        self.assertEqual(skipped_replay, 2)

        summary = summarize_pilot_records([rec1, rec1, rec2])
        self.assertEqual(summary["distinct_runs"], 1)
        self.assertEqual(summary["deduped_attempts"], 2)
        self.assertEqual(summary["duplicates_skipped"], 1)
        self.assertEqual(summary["ambiguous_records"], 0)
        self.assertEqual(summary["total_retries"], 1)
        job = summary["jobs"][0]
        self.assertEqual(job["retries"], 1)
        self.assertFalse(job["attempt_ambiguous"])
        self.assertIs(job["diagnosis_correct"], True)
        self.assertEqual(
            job["uncached_input_tokens"],
            (9257746 - 9103227) + (1500000 - 1400000),
        )
        self.assertEqual(job["output_tokens"], 32557 + 12000)
        self.assertAlmostEqual(job["wall_s"], 924.674 + 312.5, places=3)

        # Even if log_path is identical, distinct timestamps still prevent false merging.
        row_same_log_later = {**row_first, "ts": "2026-12-14T22:40:00.000-08:00"}
        rec_same_log = pilot_record_from_usage_row(row_same_log_later)
        d2, s2 = dedupe_records([rec1, rec_same_log])
        self.assertEqual((len(d2), s2), (2, 0))

        # File-locked JSONL append preserves both reruns and skips exact replays.
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "reruns.jsonl"
            self.assertEqual(append_pilot_records(ledger, [rec1, rec2]), (2, 0))
            self.assertEqual(append_pilot_records(ledger, [rec1, rec2]), (0, 2))

    def test_missing_task_never_becomes_string_none_and_ambiguous_attempt_flagged(self) -> None:
        # Missing task/job_id must raise ValueError instead of str(None) -> "None".
        with self.assertRaises(ValueError):
            pilot_record_from_usage_row({"git_sha": "6dc0e9f", "wall_s": 10.0})
        with self.assertRaises(ValueError):
            pilot_record_from_usage_row({"task": None, "job_id": "   ", "git_sha": "6dc0e9f"})
        with self.assertRaises(ValueError):
            pilot_record_from_usage_row({})

        # When attempt, ts, and source_path are all missing, records are flagged ambiguous
        # and are NOT silently merged away as duplicates.
        amb1 = make_pilot_record(
            task="T-amb",
            run="6dc0e9f",
            attempt=None,
            uncached_input_tokens=100,
            cached_input_tokens=50,
            output_tokens=20,
            wall_s=5.0,
        )
        amb2 = make_pilot_record(
            task="T-amb",
            run="6dc0e9f",
            attempt=None,
            uncached_input_tokens=200,
            cached_input_tokens=80,
            output_tokens=40,
            wall_s=7.0,
        )
        self.assertTrue(amb1["attempt_ambiguous"])
        self.assertTrue(amb2["attempt_ambiguous"])
        summary = summarize_pilot_records([amb1, amb2])
        self.assertEqual(summary["deduped_attempts"], 2)
        self.assertEqual(summary["duplicates_skipped"], 0)
        self.assertEqual(summary["ambiguous_records"], 2)
        self.assertTrue(summary["jobs"][0]["attempt_ambiguous"])
        self.assertEqual(summary["jobs"][0]["uncached_input_tokens"], 300)
        self.assertEqual(summary["jobs"][0]["retries"], 1)

        # Exact replays of ambiguous records deduplicate cleanly without inflating counts
        # or merging away distinct ambiguous runs.
        replay_summary = summarize_pilot_records([amb1, dict(amb1), amb2, dict(amb2)])
        self.assertEqual(replay_summary["deduped_attempts"], 2)
        self.assertEqual(replay_summary["duplicates_skipped"], 2)
        self.assertEqual(replay_summary["ambiguous_records"], 2)
        self.assertEqual(replay_summary["jobs"][0]["uncached_input_tokens"], 300)
        self.assertEqual(replay_summary["jobs"][0]["retries"], 1)

        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "ambiguous.jsonl"
            self.assertEqual(append_pilot_records(ledger, [amb1, amb2]), (2, 0))
            self.assertEqual(append_pilot_records(ledger, [amb1, amb2]), (0, 2))


if __name__ == "__main__":
    unittest.main()
