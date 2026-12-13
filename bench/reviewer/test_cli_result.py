"""Headless receipt tests using local Python subprocesses, no providers."""
import importlib.util
import json
import pathlib
import sys
import unittest


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = pathlib.Path(__file__).resolve().parent
cli = load(HERE.parent / "cli_result.py")
api = load(HERE / "run_openai.py")


class Receipts(unittest.TestCase):
    def invoke(self, data, *, code=0, hang=False):
        program = (
            "import sys,time\n"
            "print('rate limit',file=sys.stderr,flush=True)\n"
            "print('Authorization: Bearer SYNTHETIC-MARKER',file=sys.stderr,flush=True)\n"
            "print('api_key=SYNTHETIC-MARKER',file=sys.stderr,flush=True)\n"
            f"print({data!r},flush=True)\n"
            f"time.sleep({10 if hang else 0})\n"
            f"sys.exit({code})"
        )
        return cli.call([sys.executable, "-I", "-B", "-c", program], timeout=1 if hang else 10)

    def test_complete_and_nonzero_exit(self):
        body = '{"result":"accepted","total_cost_usd":0.25}'
        reply, code = self.invoke(body)
        self.assertEqual((reply, code), (json.loads(body), 0))
        reply, code = self.invoke(body, code=9)
        self.assertEqual((code, reply["total_cost_usd"]), (9, 0.25))
        self.check_failure(reply)
        self.assertNotIn("accepted", reply["error"])

    def test_nonzero_status_keeps_structured_error_without_stderr(self):
        report = {"is_error": True, "result": "rate limited, token=SYNTHETIC-MARKER"}
        detail = cli.failure(report, 3)
        self.assertIn("exit code 3", detail)
        self.assertIn("rate limited", detail)
        self.assertNotIn("SYNTHETIC-MARKER", detail)

    def check_failure(self, reply):
        self.assertIs(reply["is_error"], True)
        self.assertEqual(reply["result"], "")
        self.assertIn("rate limit", reply["error"])
        self.assertNotIn("SYNTHETIC-MARKER", json.dumps(reply))

    def test_bad_receipts_do_not_expose_diagnostics_as_results(self):
        for data in ("SYNTHETIC-MARKER", "[]", "{}", '{"result":42}', '{"result":"  "}',
                     '{"result":"valid","error":"token=SYNTHETIC-MARKER"}',
                     '{"result":"valid","subtype":"error_max_turns"}',
                     '{"result":"valid","usage":{"input_tokens":false}}'):
            with self.subTest(data=data):
                reply, code = self.invoke(data)
                self.assertEqual(code, 0)
                self.check_failure(reply)

    def test_timeout_discards_partial_answer(self):
        reply, code = self.invoke('{"result":"accepted"}', hang=True)
        self.assertIsNone(code)
        self.assertIn("timed out", reply["error"])
        self.check_failure(reply)

    def test_incomplete_or_refused_messages_are_never_graded(self):
        text = {"type": "output_text", "text": "accepted"}
        for content in (42, [text, {"type": "refusal"}], [text, None]):
            value, error = api.parse_responses({"status": "completed", "output": [
                {"type": "message", "content": content}]})
            self.assertEqual(value, "")
            self.assertTrue(error)
        message = {"content": "accepted", "refusal": "declined"}
        value, error = api.parse_chat({"choices": [{"message": message, "finish_reason": "stop"}]})
        self.assertEqual(value, "")
        self.assertIn("refused", error)
