import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import review_run
from .review import _verdict
from .test_publish import git, init
from .test_usage import FIXTURES


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "usage.jsonl"

    def test_packet_and_opus_response(self):
        repo = self.root / "work"
        init(repo)
        (repo / "AGENTS.md").write_text("instructions")
        git(repo, "add", "AGENTS.md")
        git(repo, "commit", "-qm", "instructions")
        handoff = self.root / "handoff.md"
        handoff.write_text("handoff")
        packet = self.root / "packet"
        command = [sys.executable, "-c", """import sys, json, pathlib
pathlib.Path('args.json').write_text(json.dumps(sys.argv[2:]))
print('review stderr', file=sys.stderr)
print(pathlib.Path(sys.argv[1]).read_text())
""", str(FIXTURES / "OP-47.json")]
        result = review_run(packet, "inspect me", worktree=repo, base="HEAD~", handoff=handoff,
                            extra_files=[repo / "file"], claude=command, log_dir=self.root, target=self.target)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["key_lines"][0], "verdict CHANGES")
        self.assertEqual(result["counts"]["duration_ms"], 160025)
        self.assertEqual(result["counts"]["cache_read_input_tokens"], 743437)
        self.assertEqual((packet / "handoff.md").read_text(), "handoff")
        self.assertEqual((packet / "file").read_text(), "original")
        self.assertEqual((packet / "AGENTS.md").read_text(), "instructions")
        self.assertIn("+instructions", (packet / "changes.diff").read_text())
        self.assertEqual(json.loads((packet / "args.json").read_text()), [
            "-p", "inspect me", "--model", "opus", "--permission-mode", "dontAsk",
            "--tools", "Read,Grep,Glob", "--allowedTools", "Read,Grep,Glob", "--add-dir", str(repo.resolve()),
            "--strict-mcp-config", "--output-format", "json"])
        log = Path(result["log_path"])
        self.assertIn("review stderr", log.read_text())
        self.assertEqual(json.loads(log.with_suffix(".json").read_text())["total_cost_usd"], 1.0573034)

    def test_existing_packet_and_error(self):
        result = review_run(self.root, "review", log_dir=self.root, target=self.target,
                            claude=[sys.executable, "-c", "raise SystemExit('review unavailable')"])
        self.assertFalse(result["ok"])
        self.assertIn("claude: review unavailable", result["key_lines"][0])

    def test_failed_cli_retains_usage(self):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "scripts.chores.review", "--packet-dir", str(self.root),
             "--log-dir", str(self.root), "--target", str(self.target), "--claude", sys.executable, "-c",
             "import sys, pathlib; print(pathlib.Path(sys.argv[1]).read_text()); sys.exit(2)",
             str(FIXTURES / "OP-47.json")],
            cwd=FIXTURES.parents[2], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        obj = json.loads(result.stdout)
        self.assertFalse(obj["ok"])
        self.assertIn("claude:", obj["key_lines"][0])
        self.assertEqual(obj["counts"]["total_tokens"], 831057)
        self.assertIn("total_cost_usd=1.0573034", obj["key_lines"])

    def test_verdict(self):
        for job, expected in [("OP-08", "CHANGES"), ("OP-37", "PASS"), ("OP-48", "PASS")]:
            text = json.loads((FIXTURES / (job + ".json")).read_text())["result"]
            self.assertEqual(_verdict(text), expected)
        self.assertEqual(_verdict("## Verdict: BLOCKED\nPASS when fixed"), "BLOCKED")
        self.assertEqual(_verdict("Tests PASS locally."), "UNKNOWN")
