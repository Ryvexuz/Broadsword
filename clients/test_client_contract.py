"""Recorded client protocol probes. No provider process, socket, user configuration or key lookup."""
import importlib.util
import io
import json
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("recorded_coder", HERE / "codex_coder.py")
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)
rv, oc = cc.rv, cc.oc

ANSWER = {"type": "item.completed", "item": {"type": "agent_message", "text": "done"}}
END = {"type": "turn.completed", "usage": {"input_tokens": 13, "output_tokens": 2}}
STATUS = {"name": "status", "inputSchema": {"type": "object", "properties": {}}}
CALL = {"id": "a", "type": "function", "function": {"name": "status", "arguments": "{}"}}


def reply(text="done", finish="stop", **fields):
    message = {"role": "assistant", "content": text, **fields}
    return io.BytesIO(json.dumps({"choices": [{"finish_reason": finish, "message": message}]}).encode())


class ClientContract(unittest.TestCase):
    def test_elapsed_time_limits_are_opt_in(self):
        cli = oc.build_parser()
        self.assertIsNone(cli.get_default("mcp_timeout"))
        self.assertIsNone(rv.settings_of({})[0])
        self.assertEqual(rv.settings_of({"OPENAI_REVIEW_TIMEOUT": "9", "OPENAI_REVIEW_CODEX_SHARE": "0.5"}), (9.0, 0.5))
        with self.assertRaisesRegex(rv.oc.Fail, "OPENAI_REVIEW_TIMEOUT"):
            rv.settings_of({"OPENAI_REVIEW_TIMEOUT": "-1"})


    def setUp(self):
        scratch = HERE.parent / "scratch"
        scratch.mkdir(exist_ok=True)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=scratch)))
        self.enterContext(patch.object(tempfile, "tempdir", str(self.root)))
        self.enterContext(patch.object(oc, "find_main_root", return_value=self.root))
        self.enterContext(patch.object(oc, "load_api_key", return_value=""))
        self.enterContext(patch.object(oc, "_REVIEW_MOD", rv))
        self.http = self.enterContext(patch.object(oc._OPENER, "open", side_effect=[]))
        self.enterContext(patch.object(rv, "find_codex", return_value="recorded"))
        self.enterContext(patch.object(rv, "codex_env", return_value={}))
        self.enterContext(patch.object(rv, "canary_gate"))
        self.enterContext(patch.object(cc, "coder_canary_gate"))
        self.process = self.enterContext(patch.object(rv, "run_with_deadline", side_effect=self.play))
        self.events = [ANSWER, END]
        self.trailing = ""
        self.edit = None
        self.wt = self.root / "trees" / "work"
        self.wt.mkdir(parents=True)
        metadata = self.root / "metadata"
        metadata.mkdir()
        (self.wt / ".git").write_text(f"gitdir: {metadata}", encoding="utf-8")
        (metadata / "gitdir").write_text(str(self.wt / ".git"), encoding="utf-8")
        (self.root / "broadsword.toml").write_text(
            'worktrees_dir="trees"\nstate_dir="state"\nscratch_dir="scratch"\n', encoding="utf-8")
        self.task = "t-20260101-000000"
        record = self.root / "state" / "tasks" / (self.task + ".task")
        record.parent.mkdir(parents=True)
        record.write_text(f"id = {self.task}\nproject = sample\nstatus = running\n"
                          "worktree = trees/work\nclaims = src\n", encoding="utf-8")
        self.brief = self.root / "brief.md"
        self.brief.write_text("Add tests.", encoding="utf-8")
        self.args = SimpleNamespace(task=self.task, brief=str(self.brief), model="gpt-5", effort="high",
                                    system_prompt="", max_turns=3, timeout=10, backoff=0,
                                    max_tool_chars=400, base_url="https://example.invalid")
        self.sent = []

    def play(self, cmd, prompt, *_):
        Path(cmd[cmd.index("-o") + 1]).write_text("done", encoding="utf-8")
        if self.edit:
            path = self.wt / self.edit
            path.parent.mkdir(exist_ok=True)
            path.write_text("change", encoding="utf-8")
        return 0, "\n".join(map(json.dumps, self.events)) + self.trailing, ""

    def review_cli(self):
        return rv.review_codex(self.args, "review", {}, time.monotonic() + 15, 15, 1)

    def review_api(self, data):
        self.http.side_effect = [data]
        return rv.review_api(self.args, "review", {}, 15, 15)

    def call_tool(self, name, arguments):
        self.sent.append((name, arguments))
        return {"content": [{"type": "text", "text": "recorded result"}]}

    def agent(self, *data):
        self.http.side_effect = data
        run = oc.Run()
        oc.run_agent(self.args, "", self, [STATUS], run, [{"role": "user", "content": "check"}], root=self.root)
        return run

    def test_coder_in_scope(self):
        self.edit = "src/change.rs"
        status, result = cc.run_coder(self.args, {})
        self.assertEqual(status, cc.EXIT_OK, result)
        self.assertIn("src/change.rs", str(result["changed_paths"]))
        prompt = self.process.call_args.args[1]
        for part in (self.task, "sample", "src", "Add tests."):
            self.assertIn(part, prompt)

    def test_outside_scope_even_on_cancel(self):
        self.edit = "unclaimed.txt"
        self.events = [{"type": "turn.cancelled"}]
        status, result = cc.run_coder(self.args, {})
        self.assertEqual(status, cc.EXIT_BREACH)
        self.assertIn("unclaimed.txt", str(result["outside_claim"]))
        self.assertTrue(result["is_error"])

    def test_missing_template(self):
        with patch.object(cc, "TEMPLATE", self.root / "missing"), self.assertRaises(cc.Refused):
            cc.run_coder(self.args, {})
        self.process.assert_not_called()

    def test_template_missing_claims(self):
        with patch.object(cc, "TEMPLATE", self.brief), self.assertRaises(cc.Refused):
            cc.run_coder(self.args, {})
        self.process.assert_not_called()

    def test_blank_brief(self):
        self.brief.write_text(" \n")
        with self.assertRaises(cc.Refused):
            cc.run_coder(self.args, {})
        self.process.assert_not_called()

    def test_blank_review(self):
        with self.assertRaises(oc.Fail):
            rv.review(self.args, " \n", {})
        self.process.assert_not_called()
        self.http.assert_not_called()

    def test_coder_failed_turn(self):
        self.events.insert(1, {"type": "turn.failed"})
        status, result = cc.run_coder(self.args, {})
        self.assertEqual(status, cc.EXIT_ERROR, result)
        self.assertIn("turn.failed", result["result"])

    def test_coder_partial_usage(self):
        self.events[-1] = {"type": "turn.completed", "usage": {"input_tokens": 1}}
        self.assertEqual(cc.run_coder(self.args, {})[0], cc.EXIT_ERROR)

    def test_coder_malformed_trailer(self):
        self.trailing = "\n{broken"
        status, result = cc.run_coder(self.args, {})
        self.assertEqual(status, cc.EXIT_ERROR)
        self.assertIn("unparseable", result["result"])

    def test_coder_interrupt_preserves_scope_judgment(self):
        def interrupt(*_):
            (self.wt / "outside.rs").write_text("change")
            raise KeyboardInterrupt
        self.process.side_effect = interrupt
        try:
            status, result = cc.run_coder(self.args, {})
        except KeyboardInterrupt:
            self.fail("interrupted coder did not return a scope judgment")
        self.assertEqual(status, cc.EXIT_BREACH)
        self.assertIn("outside.rs", str(result["outside_claim"]))
        self.assertIn("interrupted", result["result"])

    def test_coder_tool_outside_catalog(self):
        self.events.insert(0, {"type": "item.started", "item": {"type": "mcp_tool_call"}})
        status, result = cc.run_coder(self.args, {})
        self.assertEqual(status, cc.EXIT_ERROR)
        self.assertIn("mcp_tool_call", result["result"])

    def test_review_codex_notice_with_complete_answer(self):
        self.events.insert(0, {"type": "error", "message": "Falling back to HTTPS transport"})
        result = self.review_cli()
        self.assertFalse(result["is_error"])
        self.assertEqual(result["modelUsage"]["gpt-5"]["inputTokens"], 13)

    def test_review_codex_failed_turn(self):
        self.events.append({"type": "turn.failed"})
        with self.assertRaisesRegex(oc.Fail, "turn.failed"):
            self.review_cli()

    def test_review_cancel_before_completion_does_not_retry(self):
        self.events.insert(0, {"type": "turn.cancelled"})
        self.http.side_effect = [reply()]
        result = rv.review(self.args, "review", {})
        self.assertTrue(result["is_error"])
        self.assertIn("cancel", result["result"])
        self.http.assert_not_called()

    def test_review_malformed_trailer(self):
        self.trailing = "\n{not json"
        with self.assertRaisesRegex(oc.Fail, "unparseable"):
            self.review_cli()

    def test_review_unsupported_tool_request(self):
        self.args.tools = "shell"
        with self.assertRaisesRegex(oc.Fail, "tools"):
            rv.review(self.args, "review", {})
        self.process.assert_not_called()

    def test_review_codex_missing_message_event(self):
        self.events = [END]
        with self.assertRaises(oc.Fail):
            self.review_cli()

    def test_review_codex_unsupported_tool(self):
        self.events.insert(0, {"type": "item.started", "item": {"type": "command_execution"}})
        with self.assertRaisesRegex(oc.Fail, "command_execution"):
            self.review_cli()

    def test_review_api_complete(self):
        result = self.review_api(reply())
        self.assertFalse(result["is_error"])
        self.assertEqual(result["result"], "done")

    def test_review_api_refusal(self):
        self.assertTrue(self.review_api(reply(refusal="declined"))["is_error"])

    def test_review_api_tool_in_answer(self):
        self.assertTrue(self.review_api(reply(tool_calls=[CALL]))["is_error"])

    def test_review_api_wrong_role(self):
        self.assertTrue(self.review_api(reply(role="user"))["is_error"])

    def test_review_api_truncated(self):
        self.assertTrue(self.review_api(reply(finish="length"))["is_error"])

    def test_review_rate_limit_no_retry(self):
        with self.assertRaisesRegex(oc.Fail, "HTTP 429"):
            self.review_api(urllib.error.HTTPError("", 429, "limited", {}, io.BytesIO(b"{}")))
        self.assertEqual(self.http.call_count, 1)

    def test_schema_bad_root(self):
        with self.assertRaises(oc.Fail):
            oc.to_openai_tool({**STATUS, "inputSchema": ["invalid"]})

    def test_completed_tool_turn(self):
        run = self.agent(reply(None, "tool_calls", tool_calls=[CALL]), reply())
        self.assertEqual(self.sent, [("status", {})])
        self.assertEqual(run.final, "done")
        self.assertEqual(run.turns, 2)

    def test_tool_truncation_before_dispatch(self):
        with self.assertRaises(oc.Fail):
            self.agent(reply(None, "length", tool_calls=[CALL]), reply())
        self.assertEqual(self.sent, [])

    def test_tool_not_supported(self):
        unknown = {**CALL, "id": "b", "function": {"name": "unknown", "arguments": "{}"}}
        with self.assertRaises(oc.Fail):
            self.agent(reply(None, "tool_calls", tool_calls=[CALL, unknown]), reply())
        self.assertEqual(self.sent, [])

    def test_tool_type_invalid(self):
        with self.assertRaises(oc.Fail):
            self.agent(reply(None, "tool_calls", tool_calls=[{**CALL, "type": "custom"}]), reply())
        self.assertEqual(self.sent, [])

    def test_duplicate_tool_ids(self):
        with self.assertRaises(oc.Fail):
            self.agent(reply(None, "tool_calls", tool_calls=[CALL, CALL]), reply())
        self.assertEqual(self.sent, [])

    def test_non_string_tool_args_not_silently_converted(self):
        malformed = {**CALL, "function": {"name": "status", "arguments": {}}}
        run = self.agent(reply(None, "tool_calls", tool_calls=[malformed]), reply("corrected"))
        self.assertEqual(self.sent, [])
        self.assertTrue(run.events[1]["bad_arguments"])

    def test_malformed_tool_response(self):
        with patch.object(self, "call_tool", return_value={}), self.assertRaises(oc.Fail):
            self.agent(reply(None, "tool_calls", tool_calls=[CALL]), reply())

    def test_argument_recovery_without_dispatch(self):
        malformed = {**CALL, "function": {"name": "status", "arguments": "{bad"}}
        run = self.agent(reply(None, "tool_calls", tool_calls=[malformed]), reply("corrected"))
        self.assertEqual(self.sent, [])
        self.assertTrue(run.events[1]["bad_arguments"])
        self.assertEqual(run.final, "corrected")

    def test_agent_refusal(self):
        with self.assertRaises(oc.Fail):
            self.agent(reply(refusal="declined"))

    def test_agent_blank(self):
        with self.assertRaises(oc.Fail):
            self.agent(reply("  "))

    def test_agent_no_finish(self):
        with self.assertRaises(oc.Fail):
            self.agent(reply(finish=None))


if __name__ == "__main__":
    unittest.main()
