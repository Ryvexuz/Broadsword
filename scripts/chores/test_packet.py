import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import make_review_packet, review_run
from .test_publish import git, init
from .test_usage import FIXTURES


class PacketTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.root / "root"
        self.packet = self.root / "packet"
        init(self.repo)
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.commit(self.repo, {"AGENTS.md": "tip instructions", "src/file name": "new",
                                "file": "changed", "Cargo.lock": "lock",
                                "out/build-receipt-sdk.json": "{}", "scripts/chores/INDEX.md": "index",
                                "scripts/chores/api.pyi": "stub", "auto": "// @generated\n",
                                ".gitattributes": "export.txt linguist-generated\n", "export.txt": "data"})
        (self.repo / "AGENTS.md").write_text("dirty")
        (self.repo / ".gitattributes").write_text("")

    def commit(self, repo, files):
        for path, body in files.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(body)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "tip")

    def test_both_repos_and_omissions(self):
        forge = self.root / "forge"
        init(forge)
        self.commit(forge, {"AGENTS.md": "forge", "file": "other"})
        checks = self.root / "result.json"
        checks.write_text(json.dumps({"summary": "five steps passed"}))
        handoff = self.root / "notes.md"
        handoff.write_text("review notes")
        p = subprocess.run([sys.executable, "-B", str(Path(__file__).parent / "bin/make-review-packet"),
                            "HEAD", "HEAD", str(self.packet), "--repo", str(self.repo), "--forge-repo",
                            str(forge), "--forge-base", "HEAD~", "--handoff", str(handoff),
                            "--result-json", str(checks), "--log-dir", str(self.root)],
                           check=True, capture_output=True, text=True)
        result = json.loads(p.stdout)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"], dict(files=6, omitted=6, hunks=6))
        self.assertEqual((self.packet / "AGENTS.md").read_text(), "tip instructions")
        self.assertEqual((self.packet / "forge-AGENTS.md").read_text(), "forge")
        index = (self.packet / "INDEX.md").read_text(encoding="utf-8")
        for text in ["auto", "export.txt", "Cargo.lock", "build-receipt-sdk.json", "scripts/chores/INDEX.md",
                     "api.pyi", "five steps passed", "review notes", str(handoff), "1 hunk", "src-file-name.diff"]:
            self.assertIn(text, index)
        diffs = list((self.packet / "diffs").glob("*.diff"))
        self.assertEqual(len(diffs), 6)
        self.assertEqual(sum(p.name.startswith("forge-") for p in diffs), 2)
        for path in diffs:
            self.assertEqual(path.read_text().count("diff --git "), 1)

    def test_review_cli_and_ledger(self):
        target = self.root / "usage.jsonl"
        cli = self.root / "claude.py"
        cli.write_text("""import json, os, pathlib, sys
pathlib.Path("seen.json").write_text(json.dumps([os.environ["CLAUDE_CODE_PROMPT_CACHE_TTL"], sys.argv[2:]]))
print(pathlib.Path(sys.argv[1]).read_text())
""")
        ttl = os.getenv("CLAUDE_CODE_PROMPT_CACHE_TTL")
        result = review_run(self.packet, worktree=self.repo, build_packet=True, cache_ttl="1h",
                            claude=[sys.executable, str(cli), str(FIXTURES / "OP-47.json")],
                            target=target, log_dir=self.root)
        self.assertTrue(result["ok"], result)
        self.assertEqual(os.getenv("CLAUDE_CODE_PROMPT_CACHE_TTL"), ttl)
        observed, args = json.loads((self.packet / "seen.json").read_text())
        self.assertEqual(observed, "1h")
        self.assertIn("--exclude-dynamic-system-prompt-sections", args)
        self.assertNotIn("--bare", args)
        self.assertTrue((self.packet / "INDEX.md").is_file())
        row = json.loads(target.read_text())
        self.assertEqual((row["agent"], row["chore_type"], row["result"]), ("opus", "review", "CHANGES"))
        self.assertEqual(row["git_sha"], git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(row["turns"], 24)
        self.assertEqual(row["cost_usd"], 1.0573034)
        self.assertEqual(row["tokens"], dict(input=813743, cached=743437, output=17314, reasoning=10908))

    def test_rebuild_omits_stale_diffs_and_preserves_other_files(self):
        params = dict(repo=self.repo, log_dir=self.root)
        first = make_review_packet("HEAD", self.packet, **params)
        self.assertTrue(first["ok"], first)
        foreign = self.packet / "diffs/99-other.diff"
        foreign.write_text("unrelated")
        second = make_review_packet("HEAD", self.packet, base="HEAD", **params)
        self.assertTrue(second["ok"], second)
        self.assertEqual(list(foreign.parent.iterdir()), [foreign])

    def test_missing_tip(self):
        result = make_review_packet("missing", self.packet, repo=self.repo, log_dir=self.root)
        self.assertFalse(result["ok"])
        self.assertIn("rev-parse", result["key_lines"][0])

    def test_missing_tip_cli_exits_nonzero(self):
        p = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).parent / "bin/make-review-packet"),
             "missing", str(self.packet), "--repo", str(self.repo), "--log-dir", str(self.root)],
            capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(p.stderr, "")
        result = json.loads(p.stdout)
        self.assertEqual(set(result), {"ok", "summary", "counts", "key_lines", "wall_s", "log_path"})
        self.assertFalse(result["ok"])
        self.assertIn("rev-parse", result["key_lines"][0])

    def test_generated_marker_only_in_header(self):
        self.commit(self.repo, {"manual.py": "def source():\n    # Generated by callers\n    return 1\n",
                                "output.py": "#!/usr/bin/python3\n# Generated by a tool\n"})
        result = make_review_packet("HEAD", self.packet, repo=self.repo, base="HEAD~", log_dir=self.root)
        self.assertTrue(result["ok"], result)
        index = (self.packet / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("manual.py.diff", index)
        self.assertIn("output.py` (generated)", index)

    def test_claude_package_launcher(self):
        script = """import pathlib, sys
pathlib.Path('arguments').write_text(' '.join(sys.argv[3:]))
print(pathlib.Path(sys.argv[1]).read_text())
"""
        for suffix in ("", "@latest"):
            command = [sys.executable, "-c", script, str(FIXTURES / "OP-47.json"),
                       "@anthropic-ai/claude-code" + suffix]
            result = review_run(self.packet, claude=command, log_dir=self.root, target=self.root / "usage")
            self.assertTrue(result["ok"], result)
            self.assertIn("--exclude-dynamic-system-prompt-sections", (self.packet / "arguments").read_text())
