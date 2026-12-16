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
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, "-B", "-m", "scripts.chores.usage", "usage_log",
                 "scripts/chores/fixtures/AS-01.txt", "--log-dir", tmp],
                cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, check=True)
            self.assertEqual(result.stderr, "")
            obj = json.loads(result.stdout)
            self.assertEqual(set(obj), {"ok", "summary", "counts", "key_lines", "wall_s", "log_path"})
            self.assertEqual(obj["counts"]["total_tokens"], 187076)
