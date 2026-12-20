"""Stage 4 orient and starter packet: compact output, AGENTS.md hash memory, packet contents, budgets, CLIs."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if not __package__:  # See _discover.py for discovery without -t scripts.
    __import__("_discover").adopt(globals())

from . import NAMES, orient as orient_mod, starter
from .orient import orient
from .starter import _names, packet
from .test_publish import git, init

BIN = Path(__file__).resolve().parent / "bin"
ROOT = BIN.parents[2]
TICK = chr(96)

LIB = '''pub struct ModelError;

impl ModelError {
    pub fn code(&self) -> u8 { 0 }
}

pub fn fixed_edge_hit(a: u8) -> bool {
    a > 0
}
'''


class Stage4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.tmp / "state"
        self.out = self.tmp / "packets"
        self.enterContext(patch.dict(os.environ, BS_ORIENT_STATE_DIR=str(self.state), BS_PACKET_DIR=str(self.out)))
        self.repo = self.tmp / "repo"
        init(self.repo)
        (self.repo / "AGENTS.md").write_text("# Rules\n\n- Be careful.\n", encoding="utf-8")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "lib.rs").write_text(LIB, encoding="utf-8")
        (self.repo / "LESSONS.md").write_text("- old note\n- fixed_edge_hit overflow fixed in review\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "init")

    def cli(self, *args, name="bs-orient"):
        return subprocess.run([str(BIN / name), *args], cwd=ROOT, capture_output=True, text=True,
                              env={**os.environ})

    def test_orient_compact_lines(self):
        result = orient(self.repo, agent="t")
        self.assertTrue(result["ok"])
        lines = result["key_lines"]
        self.assertTrue(lines[0].startswith("ORIENT "))
        self.assertTrue(lines[1].startswith("mem: "))
        self.assertIn("disk: ", lines[1])
        self.assertIn("git: ", lines[2])
        self.assertIn("dirty 0", lines[2])
        self.assertTrue(lines[3].startswith("toolchain: "))
        self.assertTrue(lines[4].startswith("heavy lock: "))
        self.assertIn("--- AGENTS.md", lines[5])
        self.assertIn("Be careful.", "\n".join(lines))

    def test_agents_md_only_when_hash_changed_per_agent(self):
        orient(self.repo, agent="a")
        again = orient(self.repo, agent="a")["key_lines"]
        self.assertTrue(again[-1].startswith("AGENTS.md: unchanged since last orient"))
        other = orient(self.repo, agent="b")["key_lines"]
        self.assertIn("first orient here", other[5])
        (self.repo / "AGENTS.md").write_text("# Rules\n\n- Changed.\n", encoding="utf-8")
        changed = orient(self.repo, agent="a")["key_lines"]
        self.assertIn("changed since last orient", changed[5])
        self.assertIn("Changed.", "\n".join(changed))

    def test_orient_dirty_count_and_non_git(self):
        (self.repo / "new.txt").write_text("x", encoding="utf-8")
        self.assertIn("dirty 1", orient(self.repo, agent="t")["key_lines"][2])
        plain = self.tmp / "plain"
        plain.mkdir()
        self.assertEqual(orient(plain)["key_lines"][2], "git: not a git worktree")

    def test_orient_cli_exit_codes(self):
        ok = self.cli(str(self.repo), "--agent", "cli")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertTrue(ok.stdout.startswith("ORIENT "))
        self.assertEqual(self.cli(str(self.tmp / "missing")).returncode, 1)
        self.assertEqual(self.cli("--bogus").returncode, 2)
        self.assertEqual(self.cli("--help").returncode, 0)
        via_bs = subprocess.run([str(BIN / "bs"), "orient", str(self.repo)], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(via_bs.returncode, 0, via_bs.stderr)
        self.assertTrue(via_bs.stdout.startswith("ORIENT "))

    def test_names_skip_paths_and_plain_words(self):
        task = "Edit src/lib.rs: fixed_edge_hit and " + TICK + "ModelError" + TICK + "; branch feat/x-y, out usda"
        paths, idents = _names(task)
        self.assertEqual(paths, ["src/lib.rs"])
        self.assertIn("fixed_edge_hit", idents)
        self.assertIn("ModelError", idents)
        self.assertNotIn("out", idents)
        self.assertFalse(any("/" in i for i in idents))

    def test_packet_contents(self):
        result = packet("Fix fixed_edge_hit in src/lib.rs and ModelError", self.repo, agent="t")
        self.assertTrue(result["ok"], result["summary"])
        self.assertEqual(len(result["key_lines"]), 5)
        path = Path(result["key_lines"][0])
        self.assertTrue(path.is_file())
        self.assertEqual(path.parent, self.out)
        text = path.read_text(encoding="utf-8")
        for needle in ("## Task (inline text)", "Fix fixed_edge_hit", "## Orient", "ORIENT ", "## Named in the task",
                       "file root:src/lib.rs", "fn fixed_edge_hit", "struct ModelError",
                       "## Recent commits touching those files", "init", "fixed_edge_hit overflow fixed",
                       "## Full documents (by path, not inlined)", "LESSONS.md"):
            self.assertIn(needle, text)
        self.assertNotIn("- old note", text)

    def test_packet_from_task_file_and_budget(self):
        task = self.tmp / "task.prompt"
        task.write_text("# Title\n\n" + "\n".join(f"line {i} about ModelError" for i in range(400)), encoding="utf-8")
        result = packet(str(task), self.repo, budget_tokens=600)
        self.assertTrue(result["ok"], result["summary"])
        text = Path(result["key_lines"][0]).read_text(encoding="utf-8")
        self.assertIn("trimmed", result["key_lines"][4])
        self.assertIn("## Task (", text)
        # The task itself is never dropped, so a task larger than the budget stays whole;
        # everything else is trimmed away.
        self.assertIn("line 399 about ModelError", text)
        self.assertNotIn("## Orient", text)
        self.assertNotIn("## Named in the task", text)
        small = packet("ModelError", self.repo, budget_tokens=100)
        self.assertFalse(small["ok"])

    def test_packet_does_not_touch_orient_memory(self):
        orient(self.repo, agent="p")
        packet("ModelError", self.repo, agent="p")
        self.assertIn("AGENTS.md: unchanged", orient(self.repo, agent="p")["key_lines"][-1])

    def test_packet_errors_and_cli(self):
        self.assertFalse(packet("", self.repo)["ok"])
        self.assertFalse(packet("x", self.tmp / "missing")["ok"])
        self.assertFalse(packet("x", self.repo, repo="nope")["ok"])
        ok = self.cli("ModelError in src/lib.rs", str(self.repo), name="bs-packet")
        self.assertEqual(ok.returncode, 0, ok.stderr + ok.stdout)
        self.assertEqual(len(ok.stdout.strip().splitlines()), 5)
        self.assertEqual(self.cli("", str(self.repo), name="bs-packet").returncode, 1)
        self.assertEqual(self.cli("x", str(self.repo), "--budget-tokens", "50", name="bs-packet").returncode, 2)
        self.assertEqual(self.cli("x", str(self.repo), "--repo", "nope", name="bs-packet").returncode, 2)
        via_bs = subprocess.run([str(BIN / "bs"), "packet", "ModelError", str(self.repo)], cwd=ROOT,
                                capture_output=True, text=True)
        self.assertEqual(via_bs.returncode, 0, via_bs.stderr)
        review = subprocess.run([sys.executable, "-m", "scripts.chores.packet", "--help"], cwd=ROOT,
                                capture_output=True, text=True)
        self.assertIn("ROOT_SHA", review.stdout + review.stderr)

    def test_repo_forge_resolution(self):
        forge = self.repo / "projects" / "forge"
        forge.parent.mkdir(parents=True)
        init(forge)
        (forge / "forge.toml").write_text("", encoding="utf-8")
        (forge / "forge.toml").write_text("", encoding="utf-8")
        (forge / "a.rs").write_text("pub fn forge_only_symbol() {}\n", encoding="utf-8")
        git(forge, "add", "-A")
        git(forge, "commit", "-q", "-m", "forge init")
        self.assertEqual(starter._repos(self.repo, "forge"), [("forge", forge)])
        self.assertEqual([lb for lb, _ in starter._repos(self.repo, "both")], ["root", "forge"])
        self.assertEqual(starter._repos(forge, "root"), [("forge", forge)])
        result = packet("change forge_only_symbol in a.rs", self.repo, repo="forge")
        text = Path(result["key_lines"][0]).read_text(encoding="utf-8")
        self.assertIn("forge:a.rs", text)
        self.assertIn("fn forge_only_symbol", text)

    def test_exported(self):
        self.assertIn("orient", NAMES)
        self.assertIn("packet", NAMES)
        from . import api
        lazy_orient, lazy_packet = api.orient, api.packet
        self.assertIs(lazy_orient, orient)
        self.assertIs(lazy_packet, packet)
        self.assertIs(orient_mod.orient, orient)
