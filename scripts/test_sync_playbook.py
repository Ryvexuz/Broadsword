"""Tests for scripts/sync_playbook.py in a scratch folder with its own home (never the real ~/.claude)."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
RETRO = "# Retro\n\n## Portable lessons, for any project\n\nIntro.\n\n**1. Keep it small.** Lesson text.\n\n---\n"


class SyncPlaybookTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(self._tmp.name)
        self.repo, self.home = base / "bs", base / "home"
        (self.repo / "scripts").mkdir(parents=True)
        self.home.mkdir()
        shutil.copy(HERE / "sync_playbook.py", self.repo / "scripts" / "sync_playbook.py")

    def tearDown(self):
        self._tmp.cleanup()

    def run_sync(self, *args):
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        return subprocess.run([sys.executable, "-I", "-B", str(self.repo / "scripts" / "sync_playbook.py"), *args],
                              capture_output=True, text=True, timeout=60, env=env)

    def test_absent_retro_is_not_an_error(self):
        for args in ((), ("--check",)):
            res = self.run_sync(*args)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("nothing to sync", res.stdout)
        self.assertFalse((self.home / ".claude").exists())

    def test_help_and_invalid_arguments_never_write(self):
        (self.repo / "RETRO.md").write_text(RETRO, encoding="utf-8")
        for flag, code in (("--help", 0), ("--che", 2), ("--checkk", 2)):
            with self.subTest(flag=flag):
                result = self.run_sync(flag)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertIn("usage:", result.stdout + result.stderr)
                self.assertFalse((self.home / ".claude").exists())

    def test_archived_retro_is_the_source(self):
        arch = self.repo / "archive" / "process-2026-11"
        arch.mkdir(parents=True)
        (arch / "RETRO.md").write_text(RETRO, encoding="utf-8")
        self.assertEqual(self.run_sync("--check").returncode, 1)
        res = self.run_sync()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("Keep it small", (self.home / ".claude" / "AI_DEV_PLAYBOOK.md").read_text(encoding="utf-8"))
        self.assertEqual(self.run_sync("--check").returncode, 0)

    def test_root_retro_still_works(self):
        (self.repo / "RETRO.md").write_text(RETRO, encoding="utf-8")
        self.assertEqual(self.run_sync().returncode, 0)
        self.assertEqual(self.run_sync("--check").returncode, 0)


if __name__ == "__main__":
    unittest.main()
