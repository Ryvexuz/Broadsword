"""Tests for estimated fixed harness overhead in the usage log."""
import json
from pathlib import Path
import tempfile
import unittest

if not __package__:
    __import__("_discover").adopt(globals())

from ._overhead import fixed_overhead
from .usage import log_job

ID = "11111111-2222-3333-4444-555555555555"


class FixedOverheadTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dirs = dict(claude_dir=self.root / "claude", agy_dir=self.root / "agy", codex_dir=self.root / "codex")
        self.paths = {
            "Claude": self.root / "claude" / "proj" / f"{ID}.jsonl",
            "agy": self.root / "agy" / ID / ".system_generated" / "logs" / "transcript_full.jsonl",
            "Codex": self.root / "codex" / "2027" / "01" / "01" / f"rollout-2027-01-01T00-00-00-{ID}.jsonl",
        }

    def write(self, provider, rows):
        p = self.paths[provider]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    @staticmethod
    def cx(payload):
        return {"type": "response_item", "payload": payload}

    def codex_rows(self):
        return [
            {"type": "session_meta", "payload": {"id": ID, "base_instructions": {"text": "s" * 200}}},
            self.cx({"type": "additional_tools", "role": "developer", "tools": [{"name": "t" * 187}]}),
            self.cx({"type": "message", "role": "developer", "content": [{"type": "input_text", "text": "s" * 200}]}),
            self.cx({"type": "message", "role": "user", "content": [{"type": "input_text", "text": "u" * 400}]}),
            self.cx({"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "ok"}]}),
            self.cx({"type": "custom_tool_call", "name": "exec", "input": "ls"}),
            {"type": "token_usage_record", "payload": {"response_id": "r1", "usage": {"input_tokens": 1000}}},
            {"type": "token_usage_record", "payload": {"response_id": "r1", "usage": {"input_tokens": 1000}}},
            {"type": "event_msg", "payload": {"type": "token_count", "info": {
                "last_token_usage": {"input_tokens": 1000}, "total_token_usage": {"input_tokens": 1000}}}},
            {"type": "token_usage_record", "payload": {"response_id": "r2", "usage": {"input_tokens": 3000}}},
        ]

    def test_claude_uses_recorded_shape_and_deduplicates_calls(self):
        tool = {"name": "t" * 187}  # 11 + 187 + 2 (array brackets) = 200 bytes
        first = {"type": "assistant", "requestRef": "q1", "message": {
            "id": "m1", "usage": {"input_tokens": 100, "cache_creation_input_tokens": 300,
                                  "cache_read_input_tokens": 600}}}
        self.write("Claude", [
            {"type": "user", "message": {"content": "u" * 300}},
            {"type": "attachment", "rendered": [{"content": "a" * 100}]},
            {"type": "api-request-shape", "shapeHash": "h", "shape": {
                "system": [{"type": "text", "text": "s" * 200}], "tools": [tool]}},
            {"type": "api-request", "id": "q1", "shapeHash": "h"},
            first, first,
            {"type": "assistant", "isSidechain": True, "message": {"id": "sub", "usage": {"input_tokens": 9000}}},
            {"type": "assistant", "message": {"id": "m2", "usage": {"input_tokens": 3000}}},
        ])
        o = fixed_overhead("Claude", ID, **self.dirs)
        self.assertEqual((o["model_calls"], o["tokens_per_call"], o["total_tokens"], o["input_tokens"]),
                         (2, 500, 1000, 4000))
        self.assertEqual((o["system_tokens_per_call"], o["tool_tokens_per_call"]), (250, 250))
        self.assertEqual(o["input_share"], 0.25)
        self.assertEqual(o["mean_call_share"], round((0.5 + 500 / 3000) / 2, 4))
        self.assertTrue(o["estimated"])

    def test_codex_counts_duplicate_base_instructions_once(self):
        self.write("Codex", self.codex_rows())
        o = fixed_overhead("Codex", ID, **self.dirs)
        self.assertEqual((o["model_calls"], o["tokens_per_call"], o["input_tokens"]), (2, 500, 4000))
        self.assertEqual(o["input_share"], 0.25)

    def test_codex_fork_is_unknown(self):
        rows = self.codex_rows()
        rows[0]["payload"]["forked_from_id"] = "parent"
        self.write("Codex", rows)
        self.assertIsNone(fixed_overhead("Codex", ID, **self.dirs))

    def test_codex_inherited_history_is_unknown(self):
        rows = self.codex_rows()
        rows.insert(6, self.cx({"type": "custom_tool_call_output", "output": "previous output"}))
        self.write("Codex", rows)
        self.assertIsNone(fixed_overhead("Codex", ID, **self.dirs))

    def test_agy_subtracts_initial_task_and_caps_later_calls(self):
        self.write("agy", [
            {"type": "USER_INPUT", "content": "u" * 1600},
            {"type": "PLANNER_RESPONSE", "input_tokens": 600, "cache_read_tokens": 400},
            {"type": "GENERIC", "content": "tool output"},
            {"type": "PLANNER_RESPONSE", "input_tokens": 100, "cache_read_tokens": 200},
        ])
        o = fixed_overhead("agy", ID, **self.dirs)
        self.assertEqual((o["model_calls"], o["tokens_per_call"], o["total_tokens"], o["input_tokens"]),
                         (2, 600, 900, 1300))

    def test_unknown_when_transcript_is_missing_or_incomplete(self):
        for provider in self.paths:
            self.assertIsNone(fixed_overhead(provider, ID, **self.dirs))
        self.assertIsNone(fixed_overhead("Claude", "../../etc", **self.dirs))
        self.write("agy", [{"type": "PLANNER_RESPONSE", "input_tokens": 1000}])
        self.assertIsNone(fixed_overhead("agy", ID, **self.dirs))
        self.write("Claude", [
            {"type": "user", "message": {"content": "hello"}},
            {"type": "assistant", "message": {"id": "m", "usage": {"input_tokens": 100}}},
        ])
        self.assertIsNone(fixed_overhead("Claude", ID, **self.dirs))

    def test_log_job_records_estimate_without_transcript_text(self):
        self.write("agy", [
            {"type": "USER_INPUT", "content": "private task prompt"},
            {"type": "PLANNER_RESPONSE", "input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 2},
        ])
        job = self.root / "job.json"
        job.write_text(json.dumps({"conversation_id": ID, "status": "SUCCESS", "response": "ok",
                                   "duration_seconds": 1,
                                   "usage": {"input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 2}}))
        target = self.root / "usage.jsonl"
        result = log_job(job_id="J", agent="neon", model="gemini-4-neon-low", chore_type="review",
                         files=[job], target=target, log_dir=self.root, **self.dirs)
        self.assertTrue(result["ok"], result)
        text = target.read_text()
        row = json.loads(text.splitlines()[-1])
        self.assertEqual(row["fixed_overhead"]["tokens_per_call"], 995)
        self.assertNotIn("private task prompt", text)

