"""Stage 5 bs run: helpers, stdout-only output, errors, exit codes, spill, timeout, CLIs; bs marks stay apart."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

if not __package__:  # See _discover.py for discovery without -t scripts.
    __import__("_discover").adopt(globals())

from . import NAMES
from ._transcript import tools
from .run import compact, run
from .scores import _uses

BIN = Path(__file__).resolve().parent / "bin"
ROOT = BIN.parents[2]


class Stage5RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.logs = self.tmp / "logs"

    def script(self, text, name="s.py"):
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def cli(self, *args, name="bs-run", stdin=None, cwd=None):
        return subprocess.run([str(BIN / name), *args], cwd=cwd or self.tmp, capture_output=True, text=True,
                              input=stdin, env={**os.environ}, timeout=120)

    def test_registered(self):
        self.assertIn("run", NAMES)
        from scripts.chores import api
        self.assertTrue(callable(api.run))

    def test_only_stdout_and_helpers_preimported(self):
        s = self.script("print('a')\n"
                        "r = code.outline(__file__)\n"
                        "assert isinstance(r, dict) and 'summary' in r\n"
                        "assert callable(wait_for) and callable(verify) and callable(bs_cargo)\n"
                        "print(compact({'summary': 'S', 'key_lines': ['S', 'x']}))\n"
                        "show({'summary': 'T', 'key_lines': []})\n"
                        "import sys; print('to stderr', file=sys.stderr)\n")
        res = run(s, log_dir=self.logs)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["key_lines"], ["a", "S", "x", "T"])
        self.assertEqual(res["counts"]["exit_code"], 0)
        out = self.cli(str(s))
        self.assertEqual((out.returncode, out.stdout), (0, "a\nS\nx\nT\n"))

    def test_stdin_script_and_args(self):
        out = self.cli("-", "x", "y", stdin="import sys\nprint(sys.argv)\nprint(__name__)\n")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout, "['<stdin>', 'x', 'y']\n__main__\n")
        s = self.script("import sys\nprint(sys.argv[1:])\n")
        out = self.cli("run", str(s), "--", "--timeout", "3", name="bs")
        self.assertEqual((out.returncode, out.stdout), (0, "['--timeout', '3']\n"))

    def test_relative_script_from_other_cwd(self):
        self.script("print('rel')\n", "rel.py")
        out = self.cli("rel.py", cwd=self.tmp)
        self.assertEqual((out.returncode, out.stdout), (0, "rel\n"), out.stderr)

    def test_errors_are_compact_and_fail(self):
        out = self.cli("-", stdin="print('before')\n1/0\n")
        self.assertEqual(out.returncode, 1)
        self.assertTrue(out.stdout.startswith("before\nRUN ERROR | ZeroDivisionError"), out.stdout)
        self.assertIn("line 2", out.stdout)
        self.assertNotIn("Traceback (most recent call last)", out.stdout)
        out = self.cli("-", stdin="def (:\n")
        self.assertEqual(out.returncode, 1)
        self.assertIn("RUN ERROR | SyntaxError", out.stdout)
        out = self.cli("-", stdin="raise SystemExit(3)\n")
        self.assertEqual(out.returncode, 3)
        out = self.cli("-", stdin="raise SystemExit('bad input')\n")
        self.assertEqual(out.returncode, 1)
        self.assertIn("RUN ERROR | SystemExit: bad input", out.stdout)

    def test_invalid_options(self):
        self.assertEqual(self.cli().returncode, 2)
        self.assertEqual(self.cli(str(self.tmp / "missing.py")).returncode, 2)
        self.assertEqual(self.cli("-", "--timeout", "0", stdin="pass\n").returncode, 2)
        self.assertEqual(self.cli("-", "--spill-chars", "-1", stdin="pass\n").returncode, 2)
        self.assertEqual(self.cli("--help").returncode, 0)
        self.assertIn("Helpers pre-imported", self.cli("--help").stdout)
        self.assertIn("bs run", self.cli(name="bs").stderr)

    def test_spill_writes_log_and_pointer(self):
        out = self.cli("-", "--spill-chars", "4000", "--log-dir", str(self.logs),
                       stdin="for i in range(2000):\n    print('line', i, 'x' * 20)\n")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("spilled", out.stdout)
        self.assertLess(len(out.stdout), 4000)
        self.assertTrue(out.stdout.startswith("line 0 "))
        self.assertIn("line 1999", out.stdout)
        logs = list((self.logs / "run").glob("run-*.log"))
        self.assertEqual(len(logs), 1)
        self.assertIn(str(logs[0]), out.stdout)
        self.assertEqual(len(logs[0].read_text().splitlines()), 2000)
        small = self.cli("-", "--spill-chars", "4000", "--log-dir", str(self.logs), stdin="print('small')\n")
        self.assertEqual(small.stdout, "small\n")

    def test_timeout_kills_script_and_children(self):
        marker = self.tmp / "child-alive"
        s = self.script("import subprocess, sys, time\n"
                        f"subprocess.Popen([sys.executable, '-c', \"import time; time.sleep(8); open({str(marker)!r}, 'w').close()\"])\n"
                        "print('started', flush=True)\n"
                        "time.sleep(30)\n")
        start = time.monotonic()
        out = self.cli(str(s), "--timeout", "1")
        self.assertEqual(out.returncode, 124, out.stdout + out.stderr)
        self.assertIn("started", out.stdout)
        self.assertIn("RUN TIMEOUT | 1s", out.stdout)
        self.assertLess(time.monotonic() - start, 15)
        time.sleep(8)
        self.assertFalse(marker.exists(), "grandchild survived the timeout")

    def test_compact_helper(self):
        self.assertEqual(compact({"summary": "S", "key_lines": ["a", "b"]}), "a\nb")
        self.assertEqual(compact({"summary": "S", "key_lines": ["S ok", "b"]}), "S ok\nb")
        self.assertEqual(compact("plain"), "plain")


class BsMarkTests(unittest.TestCase):
    def test_scripts_called_keeps_bs_subcommand(self):
        self.assertEqual(tools(["bs code outline x"]), ["bs code"])
        self.assertEqual(tools(["scripts/chores/bin/bs run s.py"]), ["bs run"])
        self.assertEqual(tools(["python3 scripts/chores/bin/bs run -"]), ["bs run"])
        self.assertEqual(tools(["bash -lc 'bs code find y'"]), ["bs code"])
        self.assertEqual(tools(["scripts/chores/bin/bs-run s.py"]), ["bs-run"])
        self.assertEqual(tools(["bs"]), ["bs"])
        self.assertEqual(tools(["bs --help"]), ["bs"])

    def test_stage_marks_do_not_conflate_code_and_run(self):
        stage2 = ["bs", "bs-code", "python -m scripts.chores.code"]
        stage5 = ["bs-run", "bs run", "python -m scripts.chores.run", "scripts.chores.run"]
        cases = {
            ("bs",): (True, False),          # legacy rows: bare bs was Stage 2's bs code
            ("bs code",): (True, False),
            ("bs-code",): (True, False),
            ("bs run",): (False, True),
            ("bs-run",): (False, True),
            ("python -m scripts.chores.run",): (False, True),
            ("bs run", "bs code"): (True, True),
            ("bs orient",): (False, False),
            ("cargo",): (False, False),
        }
        for called, (s2, s5) in cases.items():
            row = {"scripts_called": list(called)}
            self.assertEqual(_uses(row, stage2), s2, called)
            self.assertEqual(_uses(row, stage5), s5, called)
        self.assertIsNone(_uses({}, stage5))
        self.assertTrue(_uses({"scripts_called": ["wait-for x"]}, ["wait-for"]))


if __name__ == "__main__":
    unittest.main()
