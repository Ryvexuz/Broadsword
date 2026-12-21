"""Tests for Stage 6 handoffs (handoff_write / handoff_read, bs-handoff)."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from . import NAMES, handoff
from .handoff import HandoffError, handoff_read, handoff_write, parse_notes

ROOT = Path(__file__).resolve().parents[2]
BIN = Path(__file__).resolve().parent / "bin" / "bs-handoff"


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True,
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}).stdout


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "a.txt").write_text("a\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "init")
        self.first = git(self.repo, "rev-parse", "HEAD").strip()
        self.hdir = base / "handoffs"
        self.logs = base / "cache" / "logs"
        self.logs.mkdir(parents=True)
        (base / "cache" / "jobs").mkdir()
        self.jobs = base / "cache" / "jobs"
        self.other = base / "other"
        self.other.mkdir()

    def write(self, job="J1", **kw):
        kw.setdefault("worktree", self.repo)
        kw.setdefault("handoff_dir", self.hdir)
        kw.setdefault("log_dir", self.logs)
        return handoff_write(job, **kw)

    def read(self, ref):
        return handoff_read(ref, handoff_dir=self.hdir)

    def log(self, name, text, age=0):
        p = self.logs / name
        p.write_text(text)
        if age:
            t = time.time() - age
            os.utime(p, (t, t))
        return p

    def cli(self, *args, stdin=None):
        return subprocess.run([str(BIN), *args], capture_output=True, text=True, input=stdin, cwd=ROOT)

    # --- basics -----------------------------------------------------------
    def test_exported(self):
        self.assertIn("handoff_write", NAMES)
        self.assertIn("handoff_read", NAMES)
        from scripts.chores import handoff_read as r, handoff_write as w
        self.assertIs(w, handoff_write)
        self.assertIs(r, handoff_read)

    def test_write_returns_path_and_round_trips(self):
        path = self.write(notes="## Goal\nShip it\n")
        self.assertEqual(path, str(self.hdir / "J1.md"))
        self.assertTrue(Path(path).is_file())
        text = self.read("J1")
        self.assertEqual(text, Path(path).read_text())
        self.assertEqual(self.read(path), text)
        self.assertTrue(text.startswith("# Handoff J1\n"))

    def test_template_sections_in_order(self):
        text = self.read(self.write())
        order = ["## Goal", "## Done", "## Files changed (auto)", "## Last verify/check result (auto)",
                 "## Decisions", "## Pending failures", "## Next step", "## Open questions"]
        idx = [text.index(h) for h in order]
        self.assertEqual(idx, sorted(idx))

    def test_head_sha_and_branch_recorded(self):
        text = self.read(self.write())
        self.assertIn(f"- HEAD: {self.first}", text)
        self.assertIn("- branch: main", text)
        self.assertIn(f"- worktree: {self.repo.resolve()}", text)

    # --- notes --------------------------------------------------------------
    def test_notes_markdown_headings(self):
        notes = ("## Goal\nAdd parser\n\n## Done\nlexer\n\n## Decisions\n- use json\n\n"
                 "## Pending failures\ntest_x fails\n\n## Next step\nwrite tests\n\n## Open questions\nkeep API?\n")
        text = self.read(self.write(notes=notes))
        for piece in ("Add parser", "lexer", "- use json", "test_x fails", "write tests", "keep API?"):
            self.assertIn(piece, text)
        self.assertNotIn("(not given)", text)

    def test_notes_label_lines(self):
        notes = "Goal: fix bug\nDone: repro\nNext steps: patch\nOpen question: which branch?\n"
        text = self.read(self.write(notes=notes))
        self.assertIn("## Goal\n\nfix bug", text)
        self.assertIn("## Done\n\nrepro", text)
        self.assertIn("## Next step\n\npatch", text)
        self.assertIn("## Open questions\n\nwhich branch?", text)

    def test_notes_bold_labels(self):
        text = self.read(self.write(notes="**Goal:** bold goal\n**Decisions:**\n- d1\n"))
        self.assertIn("## Goal\n\nbold goal", text)
        self.assertIn("## Decisions\n\n- d1", text)

    def test_notes_from_file_path_string_and_path(self):
        f = Path(self.tmp.name) / "notes.md"
        f.write_text("## Goal\nfrom file\n")
        self.assertIn("from file", self.read(self.write("A", notes=str(f))))
        self.assertIn("from file", self.read(self.write("B", notes=f)))

    def test_missing_notes_path_object_errors(self):
        with self.assertRaises(HandoffError):
            self.write(notes=Path(self.tmp.name) / "missing.md")

    def test_unstructured_notes_kept(self):
        text = self.read(self.write(notes="just some free text\nwith paths src/lib.rs"))
        self.assertIn("## Notes\n\njust some free text\nwith paths src/lib.rs", text)

    def test_notes_cannot_override_auto_sections(self):
        text = self.read(self.write(notes="## Files changed\nfake\n## Last verify result\nfake result\n"))
        self.assertNotIn("fake", text)

    def test_rewrite_without_notes_keeps_sections(self):
        self.write(notes="## Goal\nkeep me\n\nNext step: later\n\nloose bit\n")
        (self.repo / "a.txt").write_text("changed\n")
        text = self.read(self.write())
        self.assertIn("keep me", text)
        self.assertIn("later", text)
        self.assertIn("loose bit", text)
        self.assertEqual(text.count("## Files changed (auto)"), 1)
        self.assertEqual(text.count("## Last verify/check result (auto)"), 1)
        self.assertIn("a.txt |", text)
        again = self.read(self.write())
        self.assertEqual(again.count("## Files changed (auto)"), 1)
        self.assertNotIn("## Notes\n\n# Handoff", again)

    def test_rewrite_with_notes_replaces_sections(self):
        self.write(notes="## Goal\nold goal\n")
        text = self.read(self.write(notes="## Goal\nnew goal\n"))
        self.assertIn("new goal", text)
        self.assertNotIn("old goal", text)

    def test_parse_notes_loose(self):
        sections, loose = parse_notes("intro\n## Done\nx\n")
        self.assertEqual(sections, {"done": "x"})
        self.assertEqual(loose, "intro")

    # --- auto files changed -------------------------------------------------
    def test_files_changed_uncommitted_staged_and_untracked(self):
        (self.repo / "a.txt").write_text("a\nb\n")
        (self.repo / "s.txt").write_text("s\n")
        git(self.repo, "add", "s.txt")
        (self.repo / "u.txt").write_text("u\n")
        text = self.read(self.write())
        self.assertIn("uncommitted (git diff --stat HEAD):", text)
        self.assertIn("a.txt |", text)
        self.assertIn("s.txt |", text)
        self.assertIn("untracked (1): u.txt", text)

    def test_files_changed_clean(self):
        text = self.read(self.write())
        self.assertIn("uncommitted (git diff --stat HEAD):\n(none)", text)
        self.assertNotIn("untracked", text)

    def test_base_lists_committed_changes(self):
        git(self.repo, "checkout", "-q", "-b", "feat")
        (self.repo / "b.txt").write_text("b\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "feat")
        text = self.read(self.write(base="main"))
        self.assertIn("committed since main (git diff --stat main...HEAD):", text)
        self.assertIn("b.txt |", text)

    def test_unknown_base_errors(self):
        with self.assertRaises(HandoffError):
            self.write(base="no-such-rev")

    def test_not_a_git_worktree(self):
        text = self.read(self.write(worktree=self.other))
        self.assertIn("(not a git worktree:", text)
        self.assertIn("- HEAD: (no commits)", text)

    def test_missing_worktree_errors(self):
        with self.assertRaises(HandoffError):
            self.write(worktree=Path(self.tmp.name) / "nope")

    # --- auto last verify/check --------------------------------------------
    def test_last_check_picks_newest_for_this_worktree(self):
        self.log("verify-old.log", f"[cargo] cwd={self.repo} target_dir=x\nVERIFY PASS | steps 3/3 | crates: all\n",
                 age=100)
        self.log("verify-new.log", f"[cargo] cwd={self.repo} target_dir=x\nVERIFY FAIL | steps 1/3 | crates: all\n"
                 "failed: fmt\na.txt:1: rustfmt would reformat\nlog: x\n", age=50)
        self.log("verify-other.log", f"[cargo] cwd={self.other} target_dir=x\nVERIFY PASS | steps 3/3 | crates: all\n")
        text = self.read(self.write())
        self.assertIn("VERIFY FAIL | steps 1/3", text)
        self.assertIn("failed: fmt", text)
        self.assertIn("a.txt:1: rustfmt would reformat", text)
        self.assertIn("verify-new.log", text)
        self.assertNotIn("verify-other.log", text)

    def test_last_check_pass_has_no_detail_lines(self):
        self.log("verify-p.log", f"[cargo] cwd={self.repo} target_dir=x\nVERIFY PASS | steps 3/3 | crates: all\n")
        text = self.read(self.write())
        self.assertIn("VERIFY PASS | steps 3/3", text)

    def test_last_check_detached_verify_uses_job_metadata(self):
        self.log("ver-ab12.log", "light scope\nsome output\nLIGHT FAIL | 1/2 steps | crates: all\n")
        (self.jobs / "ver-ab12.json").write_text(json.dumps(
            {"id": "ver-ab12", "module": "scripts.chores.verify", "args": [str(self.repo), "--scope", "changed"],
             "cwd": str(self.other)}))
        text = self.read(self.write())
        self.assertIn("ver-ab12.log", text)

    def test_last_check_scripts_only_matches_path_in_log(self):
        self.log("checks-light-zz.log", f"python failure {self.repo}/scripts/x.py\n[done] checks failed | 1\n")
        text = self.read(self.write())
        self.assertIn("checks-light-zz.log", text)
        self.assertIn("checks failed | 1", text)

    def test_last_check_none_found(self):
        self.log("verify-other.log", f"[cargo] cwd={self.other} target_dir=x\nVERIFY PASS | steps 3/3\n")
        text = self.read(self.write())
        self.assertIn("(no verify/check log found for", text)

    def test_last_check_no_log_dir(self):
        text = self.read(self.write(log_dir=Path(self.tmp.name) / "nologs"))
        self.assertIn("(no chores log directory:", text)

    # --- ids, dirs, read errors --------------------------------------------
    def test_invalid_job_ids(self):
        for bad in ("../x", "a/b", "", ".hidden", "a..b", "x" * 200, "a b"):
            with self.subTest(bad=bad), self.assertRaises(HandoffError):
                self.write(bad)

    def test_read_missing_raises(self):
        with self.assertRaises(FileNotFoundError):
            self.read("missing")

    def test_read_invalid_id(self):
        with self.assertRaises(HandoffError):
            self.read("..")

    def test_env_override_dir(self):
        env_dir = Path(self.tmp.name) / "envh"
        with patch.dict(os.environ, BS_HANDOFF_DIR=str(env_dir)):
            path = handoff_write("E1", notes="Goal: env", worktree=self.repo, log_dir=self.logs)
            self.assertEqual(path, str(env_dir / "E1.md"))
            self.assertIn("env", handoff_read("E1"))

    # --- CLI ----------------------------------------------------------------
    def test_cli_write_and_read(self):
        res = self.cli("write", "C1", "--notes", "Goal: cli", "--worktree", str(self.repo),
                       "--handoff-dir", str(self.hdir), "--log-dir", str(self.logs))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), str(self.hdir / "C1.md"))
        res = self.cli("read", "C1", "--handoff-dir", str(self.hdir))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("## Goal\n\ncli", res.stdout)
        res = self.cli("read", str(self.hdir / "C1.md"))
        self.assertEqual(res.returncode, 0)
        self.assertIn("# Handoff C1", res.stdout)

    def test_cli_notes_stdin(self):
        res = self.cli("write", "C2", "--notes", "-", "--worktree", str(self.repo),
                       "--handoff-dir", str(self.hdir), "--log-dir", str(self.logs), stdin="## Done\nstdin notes\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("stdin notes", self.read("C2"))

    def test_cli_errors(self):
        self.assertEqual(self.cli().returncode, 2)
        self.assertEqual(self.cli("read", "missing", "--handoff-dir", str(self.hdir)).returncode, 1)
        self.assertEqual(self.cli("write", "../bad", "--handoff-dir", str(self.hdir)).returncode, 2)
        res = self.cli("write", "C3", "--notes", "/no/such/notes.md", "--handoff-dir", str(self.hdir))
        self.assertEqual(res.returncode, 1)
        self.assertIn("notes file not found", res.stderr)
        self.assertEqual(self.cli("--help").returncode, 0)

    def test_module_cli(self):
        res = subprocess.run(["python3", "-B", "-m", "scripts.chores.handoff", "write", "M1", "--worktree",
                              str(self.repo), "--handoff-dir", str(self.hdir), "--log-dir", str(self.logs)],
                             capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((self.hdir / "M1.md").is_file())

    def test_nested_checkout_logs_do_not_count_for_enclosing_root(self):
        nested = self.repo / "worktrees" / "nested"
        nested.mkdir(parents=True)
        git(nested, "init", "-q")
        self.log("verify-nested.log", f"[cargo] cwd={nested} target_dir=x\nVERIFY FAIL | steps 0/2 | crates: none\n")
        self.assertIn("(no verify/check log found for", self.read(self.write()))
        self.assertIn("verify-nested.log", self.read(self.write("N", worktree=nested)))

    def test_nested_checkout_path_in_scripts_log_does_not_count(self):
        nested = self.repo / "worktrees" / "nested"
        nested.mkdir(parents=True)
        (nested / ".git").write_text("gitdir: elsewhere\n")
        self.log("checks-light-nn.log", f"failure {nested}/scripts/x.py\n")
        self.assertIn("(no verify/check log found for", self.read(self.write()))

    def test_subdir_of_worktree_counts(self):
        sub = self.repo / "scripts"
        sub.mkdir()
        self.log("verify-sub.log", f"[cargo] cwd={sub} target_dir=x\nVERIFY PASS | steps 3/3 | crates: all\n")
        self.assertIn("verify-sub.log", self.read(self.write()))

    def test_removed_nested_worktree_log_does_not_count_for_root(self):
        gone = self.repo / "worktrees" / "forge" / "IW6-A"
        self.log("verify-gone.log", f"[cargo] cwd={gone} target_dir=x\nVERIFY FAIL | steps 0/2 | crates: none\n"
                 f"{gone}/core/x.rs:1: rustfmt would reformat\n")
        self.assertIn("(no verify/check log found for", self.read(self.write()))


if __name__ == "__main__":
    unittest.main()
