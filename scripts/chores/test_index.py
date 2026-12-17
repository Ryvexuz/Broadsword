import ast
import inspect
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import NAMES, api
from ._common import cli_exit_code
from .gen_index import render


class IndexTests(unittest.TestCase):
    def test_render_real_headers_in_memory(self):
        output = render()
        functions = {f.name: f for f in ast.parse(output["api.pyi"]).body if isinstance(f, ast.FunctionDef)}
        self.assertEqual(set(functions), set(NAMES))
        for name in NAMES:
            fn = getattr(api, name)
            header = json.loads(json.dumps(fn.CHORE))
            self.assertEqual(header["name"], name)
            self.assertIn(header["description"], output["INDEX.md"])
            self.assertIn(header["output"], output["INDEX.md"])
            args = functions[name].args
            self.assertEqual([a.arg for a in args.args + args.kwonlyargs], list(inspect.signature(fn).parameters))
            defaults = ([None] * (len(args.args) - len(args.defaults)) + args.defaults + args.kw_defaults)
            for param, arg, default in zip(header["parameters"], args.args + args.kwonlyargs,
                                           defaults, strict=True):
                real = inspect.signature(fn).parameters[arg.arg]
                self.assertEqual(param["name"], arg.arg)
                self.assertIn(param["meaning"], output["INDEX.md"])
                self.assertEqual(param["type"], real.annotation)
                self.assertEqual(ast.unparse(arg.annotation), real.annotation)
                self.assertEqual(param["keyword_only"], real.kind == real.KEYWORD_ONLY)
                self.assertEqual(param["required"], real.default is real.empty)
                self.assertEqual(default is None, param["required"])
                value = ast.literal_eval(default) if default is not None else None
                self.assertEqual(value, None if param["required"] else real.default)
                self.assertEqual(param["default"], json.loads(json.dumps(value)))

    def test_json_cli(self):
        repo_root = Path(__file__).resolve().parents[2]
        expected_keys = {"ok", "summary", "counts", "key_lines", "wall_s", "log_path"}
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, "-B", "-m", "scripts.chores.usage", "usage_log",
                 "scripts/chores/fixtures/AS-01.txt", "--log-dir", tmp],
                cwd=repo_root, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            obj = json.loads(result.stdout)
            self.assertEqual(set(obj), expected_keys)
            self.assertTrue(obj["ok"])
            self.assertEqual(obj["counts"]["total_tokens"], 187076)

    def test_cli_exit_code_on_real_failures_and_bin_wrappers(self):
        repo_root = Path(__file__).resolve().parents[2]
        expected_keys = {"ok", "summary", "counts", "key_lines", "wall_s", "log_path"}
        with tempfile.TemporaryDirectory() as tmp:
            missing_dir = Path(tmp) / "no-such-worktree"
            suite_proc = subprocess.run(
                [sys.executable, "-B", "-m", "scripts.chores.suite", "check_suite",
                 str(missing_dir), "--no-lock", "--stop-on-failure", "--log-dir", tmp],
                cwd=repo_root, capture_output=True, text=True)
            self.assertEqual(suite_proc.returncode, 1)
            self.assertEqual(suite_proc.stderr, "")
            self.assertEqual(len(suite_proc.stdout.splitlines()), 1)
            suite_obj = json.loads(suite_proc.stdout)
            self.assertEqual(set(suite_obj), expected_keys)
            self.assertFalse(suite_obj["ok"])
            self.assertEqual(suite_obj["summary"], "fmt failed | 0/1 checks passed")
            self.assertEqual(suite_obj["counts"], {})
            self.assertTrue(suite_obj["key_lines"][0].startswith("fmt: "), suite_obj["key_lines"])

            usage_proc = subprocess.run(
                [sys.executable, "-B", "-m", "scripts.chores.usage", "usage_log",
                 str(Path(tmp) / "missing.txt"), "--log-dir", tmp],
                cwd=repo_root, capture_output=True, text=True)
            self.assertEqual(usage_proc.returncode, 1)
            self.assertEqual(usage_proc.stderr, "")
            usage_obj = json.loads(usage_proc.stdout)
            self.assertEqual(set(usage_obj), expected_keys)
            self.assertFalse(usage_obj["ok"])
            self.assertTrue(usage_obj["summary"].startswith("usage failed |"), usage_obj["summary"])

            # Verify runpy bin wrapper propagates exit 0 on ok:true and exit 1 on ok:false.
            wrapper = Path(__file__).parent / "bin" / "scoreboard"
            empty_ledger = Path(tmp) / "empty.jsonl"
            empty_ledger.write_text("", encoding="utf-8")
            ok_proc = subprocess.run(
                [sys.executable, "-B", str(wrapper), "--target", str(empty_ledger),
                 "--output", str(Path(tmp) / "board.md"), "--log-dir", tmp],
                cwd=repo_root, capture_output=True, text=True)
            self.assertEqual(ok_proc.returncode, 0, ok_proc.stderr)
            self.assertEqual(ok_proc.stderr, "")
            ok_obj = json.loads(ok_proc.stdout)
            self.assertEqual(set(ok_obj), expected_keys)
            self.assertTrue(ok_obj["ok"])

            bad_proc = subprocess.run(
                [sys.executable, "-B", str(wrapper), "--target", str(Path(tmp) / "missing.jsonl"),
                 "--output", str(Path(tmp) / "board2.md"), "--log-dir", tmp],
                cwd=repo_root, capture_output=True, text=True)
            self.assertEqual(bad_proc.returncode, 1)
            self.assertEqual(bad_proc.stderr, "")
            bad_obj = json.loads(bad_proc.stdout)
            self.assertEqual(set(bad_obj), expected_keys)
            self.assertFalse(bad_obj["ok"])

    def test_cli_exit_code_helper_and_missing_ok_field(self):
        self.assertEqual(cli_exit_code({"ok": True}), 0)
        self.assertEqual(cli_exit_code({"ok": False}), 1)
        self.assertEqual(cli_exit_code({"ok": 0}), 1)
        self.assertEqual(cli_exit_code({"ok": None}), 1)
        self.assertEqual(cli_exit_code({}), 0)
        self.assertEqual(cli_exit_code({"summary": "no ok key"}), 0)
        self.assertEqual(cli_exit_code(None), 0)
        self.assertEqual(cli_exit_code(["not", "a", "dict"]), 0)
