"""Tests for the Stage 8 read-only compaction report (scripts/chores/compaction.py)."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

if not __package__:
    __import__("_discover").adopt(globals())

from . import compaction, log_job
from .test_usage import FIXTURES


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def codex_request(rid, inp, cached, out):
    return {"type": "token_usage_record", "payload": {"response_id": rid, "usage": {
        "input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out}}}


def codex_rollout(compact=True):
    rows = [{"type": "session_meta", "payload": {"id": "t"}},
            codex_request("r1", 100_000, 90_000, 500),
            {"type": "response_item", "payload": {"type": "function_call_output"}},
            codex_request("r2", 245_001, 243_596, 300)]
    if compact:
        rows += [codex_request("c1", 245_203, 244_973, 5_110),
                 {"type": "compacted", "payload": {
                     "compaction_response_id": "c1",
                     "latest_token_usage_record": {"response_id": "c1", "usage": {
                         "input_tokens": 245_203, "cached_input_tokens": 244_973, "output_tokens": 5_110}},
                     "replacement_history": [
                         {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "x" * 37_868}]},
                         {"type": "compaction", "encrypted_content": "e" * 1000}]}}]
    rows += [codex_request("r3", 19_265, 9_472, 200),
             {"type": "response_item", "payload": {"type": "function_call_output"}},
             codex_request("r4", 20_000, 19_000, 100)]
    return rows


def claude_assistant(mid, inp=2, cw=10, cr=100):
    return {"type": "assistant", "message": {"id": mid, "role": "assistant", "content": [{"type": "text", "text": "ok"}],
            "usage": {"input_tokens": inp, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr}}}


def claude_session(compact=True):
    rows = [claude_assistant("m1"), claude_assistant("m1"),  # same message id: one request
            claude_assistant("m2", 2, 862, 364_834)]
    if compact:
        rows += [{"type": "system", "subtype": "compact_boundary", "compactMetadata": {
                      "trigger": "auto", "preTokens": 366_958, "postTokens": 17_394, "durationMs": 54_003}},
                 {"type": "data-flow-records"},
                 {"type": "user", "isCompactSummary": True,
                  "message": {"role": "user", "content": "s" * 16_264}}]
    rows += [claude_assistant("m3", 1, 30_261, 13_978), claude_assistant("m4")]
    return rows


def agy_transcript():
    return [{"step_index": i, "source": "MODEL", "type": t, "input_tokens": 1000 * (i + 1), "cache_read_tokens": 500}
            for i, t in enumerate(["USER_INPUT", "PLANNER_RESPONSE", "GENERIC", "PLANNER_RESPONSE"])]


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.wave = self.root / "wave"
        self.wave.mkdir()
        self.claude = self.root / "claude"
        self.agy = self.root / "agy"
        self.codex = self.root / "codex"
        self.ledger = self.root / "usage-log.jsonl"
        self.ledger.write_text("")

    def tearDown(self):
        self.tmp.cleanup()

    def resolver(self):
        return compaction.Resolver(self.wave, self.claude, self.agy, self.codex, self.ledger)

    def codex_job(self, job, compact=True, tid=None):
        tid = tid or f"01a27db3-0000-0000-0000-{sum(map(ord, job)):012x}"
        write_jsonl(self.codex / "2026" / "12" / "15" / f"rollout-2026-12-15T23-14-19-{tid}.jsonl", codex_rollout(compact))
        (self.wave / f"{job}.json").write_text(json.dumps({"thread_id": tid}))
        return tid

    def claude_job(self, job, compact=True):
        sid = f"{sum(map(ord, job)):08x}-0000-0000-0000-000000000000"
        write_jsonl(self.claude / "-w" / f"{sid}.jsonl", claude_session(compact))
        (self.wave / f"{job}.json").write_text(json.dumps({"session_id": sid}))
        return sid

    def agy_job(self, job):
        cid = "aaaa1111-0000-0000-0000-000000000000"
        write_jsonl(self.agy / cid / ".system_generated" / "logs" / "transcript_full.jsonl", agy_transcript())
        (self.wave / f"{job}.json").write_text(json.dumps({"conversation_id": cid}))

    def report(self, job):
        return compaction.compaction_report(job, resolver=self.resolver())

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        argv = ["--wave-dir", str(self.wave), "--claude-dir", str(self.claude), "--agy-dir", str(self.agy),
                "--codex-dir", str(self.codex), "--ledger", str(self.ledger), *args]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = compaction.main(argv)
        return code, out.getvalue(), err.getvalue()


class CompactionReportTests(Fixture):
    def test_codex_compaction_event(self):
        self.codex_job("CX1")
        r = self.report("CX1")
        self.assertTrue(r["ok"])
        self.assertEqual((r["provider"], r["requests"], r["compaction_calls"]), ("codex", 5, 1))
        e = r["events"][0]
        self.assertEqual(e["request_index"], 3)  # r1, r2 and the compaction call c1
        self.assertEqual((e["context_before"], e["context_after"]), (245_001, 19_265))
        self.assertEqual(e["retained_message_tokens"], 9_467)
        self.assertEqual(e["summary_tokens"], 19_265 - 9_467)
        self.assertEqual((e["compaction_call_tokens"], e["compaction_call_cached"]), (245_203 + 5_110, 244_973))
        self.assertEqual(e["requests_after"], 2)
        self.assertEqual(e["compacted_context_lifetime_tokens"], 19_265 * 2)
        self.assertEqual(r["compaction_tokens"], 250_313)

    def test_codex_rollout_path_and_no_compaction(self):
        tid = self.codex_job("CX2", compact=False)
        path = next(self.codex.glob(f"*/*/*/rollout-*-{tid}.jsonl"))
        r = self.report(path)
        self.assertTrue(r["ok"])
        self.assertEqual((r["compaction_calls"], r["events"], r["compaction_tokens"]), (0, [], 0))

    def test_claude_compact_boundary(self):
        self.claude_job("CL1")
        r = self.report("CL1")
        self.assertEqual((r["provider"], r["requests"], r["compaction_calls"]), ("claude", 4, 1))
        e = r["events"][0]
        self.assertEqual(e["request_index"], 2)
        self.assertEqual((e["context_before"], e["context_after"], e["trigger"]), (366_958, 17_394, "auto"))
        self.assertEqual(e["summary_tokens"], 4_066)
        self.assertIsNone(e["compaction_call_tokens"])  # Claude does not log the compaction call
        self.assertIsNone(r["compaction_tokens"])
        self.assertEqual(e["requests_after"], 2)
        self.assertEqual(e["summary_lifetime_tokens"], 4_066 * 2)

    def test_claude_sidechain_boundary_ignored_and_zero(self):
        rows = claude_session(False)
        rows.insert(1, {"type": "system", "subtype": "compact_boundary", "isSidechain": True,
                        "compactMetadata": {"preTokens": 1, "postTokens": 1}})
        sid = "bbbb2222-0000-0000-0000-000000000000"
        write_jsonl(self.claude / "-w" / f"{sid}.jsonl", rows)
        (self.wave / "CL2.json").write_text(json.dumps({"session_id": sid}))
        r = self.report("CL2")
        self.assertEqual((r["compaction_calls"], r["events"]), (0, []))

    def test_agy_has_no_marker(self):
        self.agy_job("AG1")
        r = self.report("AG1")
        self.assertTrue(r["ok"])
        self.assertEqual((r["provider"], r["requests"], r["events"]), ("agy", 2, []))
        self.assertIsNone(r["compaction_calls"])
        self.assertIn("no compaction marker", r["note"])

    def test_missing_job(self):
        r = self.report("NOPE")
        self.assertFalse(r["ok"])
        code, _, err = self.run_cli("NOPE")
        self.assertEqual(code, 1)

    def test_cli_batch_json_and_markdown(self):
        self.codex_job("CX1")
        self.claude_job("CL1")
        self.agy_job("AG1")
        code, out, _ = self.run_cli("CX1", "CL1", "AG1")
        self.assertEqual(code, 0)
        self.assertIn("TOTAL 3/3 parsed | compactions 2", out)
        code, out, _ = self.run_cli("CX1", "CL1", "AG1", "--json")
        data = json.loads(out)
        self.assertEqual(data["summary"]["compactions"], 2)
        self.assertEqual(data["summary"]["compaction_call_tokens"], 250_313)
        code, out, _ = self.run_cli("CX1", "--markdown")
        self.assertIn("| CX1 | codex | 3 | 245,001 | 19,265 |", out)
        code, _, err = self.run_cli()
        self.assertEqual(code, 2)


class SettingsTests(unittest.TestCase):
    def test_settings_are_read_only_listing(self):
        s = compaction.compaction_settings()
        self.assertEqual(set(s), {"claude", "codex", "agy"})
        text = compaction.settings_text(s)
        self.assertIn("nothing changed", text)


class LedgerFieldsTests(unittest.TestCase):
    """usage.py log_job writes compaction_calls / compaction_tokens as separate fields and leaves totals alone."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "usage-log.jsonl"

    def log(self, name, **options):
        params = dict(job_id=name, agent="Astra", model="model", chore_type="implementation",
                      files=[FIXTURES / name], target=self.target, log_dir=self.root,
                      claude_dir=FIXTURES / "claude-projects", agy_dir=FIXTURES / "agy-brain",
                      codex_dir=FIXTURES / "codex-sessions")
        params.update(options)
        result = log_job(**params)
        self.assertTrue(result["ok"], result)
        return json.loads(self.target.read_text().splitlines()[-1])

    def test_codex_compaction_fields_separate_from_totals(self):
        row = self.log("UI1-codex.jsonl")
        self.assertEqual((row["compaction_calls"], row["compaction_tokens"]), (1, 245_203 + 5_110))
        # Ledger totals are Codex's thread totals, which leave the compaction call out (checked on the
        # UI1 rollout: summed token_usage_record input exceeds the final total by the call's 245,203).
        self.assertEqual(row["tokens"], dict(input=25_163_210, cached=24_851_610, output=85_524, reasoning=13_381))
        rollouts = list((FIXTURES / "codex-sessions").glob("*/*/*/rollout-*-01a27db3-b686-7890-971d-9db8a0022acc.jsonl"))
        self.assertEqual(len(rollouts), 1)
        rep = compaction.compaction_report(rollouts[0])
        e = rep["events"][0]
        self.assertEqual((e["request_index"], e["context_before"], e["context_after"]), (146, 245_001, 19_265))
        self.assertEqual(e["compaction_call_tokens"], row["compaction_tokens"])
        self.assertEqual((e["requests_after"], e["compacted_context_lifetime_tokens"]), (57, 1_098_105))

    def test_zero_compaction_rows_keep_fields(self):
        row = self.log("W5N.json", agent="Opus", chore_type="writer-claude")
        self.assertEqual(row["compaction_calls"], 0)
        self.assertIsNone(row["compaction_tokens"])
        self.assertIn("input", row["tokens"])
        agy = self.log("W5O.json", agent="Neon")
        self.assertIsNone(agy["compaction_calls"])
        self.assertIsNone(agy["compaction_tokens"])


if __name__ == "__main__":
    unittest.main()
