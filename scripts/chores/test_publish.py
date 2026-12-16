import os
from pathlib import Path
import subprocess
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import safe_commit_push


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, stderr=subprocess.STDOUT, text=True).strip()


def init(repo):
    repo.mkdir()
    git(repo, "init", "-q", "--initial-branch=work")
    git(repo, "config", "user.email", "agent@example.org")
    git(repo, "config", "user.name", "Agent")
    (repo / "file").write_text("original")
    git(repo, "add", "file")
    git(repo, "commit", "-qm", "base")


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.root / "work"
        self.remote = self.root / "remote.git"
        init(self.repo)
        git(self.root, "init", "--bare", "--initial-branch=work", str(self.remote))
        git(self.repo, "remote", "add", "origin", str(self.remote))
        (self.repo / "file").write_text("change")

    def publish(self, branch="work"):
        return safe_commit_push(self.repo, ["file"], "message with 'quotes'", branch, log_dir=self.root)

    def test_private_index_and_upstream(self):
        (self.repo / "other").write_text("unrelated")
        git(self.repo, "add", "other")
        index = self.repo / ".git/index"
        before = index.read_bytes()
        result = self.publish("topic/one")
        self.assertTrue(result["ok"], result)
        self.assertEqual(index.read_bytes(), before)
        self.assertEqual(git(self.repo, "rev-parse", "topic/one@{u}"),
                         git(self.remote, "rev-parse", "topic/one"))
        self.assertEqual(git(self.remote, "ls-tree", "--name-only", "topic/one"), "file")
        self.assertEqual(git(self.remote, "show", "topic/one:file"), "change")

    def test_diverged_remote_survives(self):
        git(self.repo, "push", "-q", "origin", "work")
        parent = git(self.remote, "rev-parse", "work")
        peer = git(self.repo, "commit-tree", "HEAD^{tree}", "-p", parent, "-m", "peer")
        git(self.repo, "push", "-q", "origin", peer + ":refs/heads/work")
        result = self.publish()
        self.assertFalse(result["ok"])
        self.assertIn("git push", result["key_lines"][0])
        self.assertIn("non-fast-forward", Path(result["log_path"]).read_text())
        self.assertEqual(git(self.remote, "rev-parse", "work"), peer)

    @unittest.skipUnless(os.name == "posix" and os.geteuid() != 0,
                         "requires non-root POSIX directory permissions")
    def test_read_only_refs(self):
        head = git(self.repo, "rev-parse", "HEAD")
        refs = self.repo / ".git/refs/heads"
        mode = refs.stat().st_mode
        refs.chmod(0o555)
        try:
            result = self.publish()
        finally:
            refs.chmod(mode)
        self.assertTrue(result["ok"], Path(result["log_path"]).read_text())
        self.assertEqual(result["counts"]["temporary_git_dir"], 1)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), head)
        self.assertEqual(git(self.remote, "show", "work:file"), "change")
        git(self.remote, "fsck", "--full")
