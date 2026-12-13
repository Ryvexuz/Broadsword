"""Offline two-checkout bootstrap contracts and fault controls."""
import os
import tempfile
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fresh_clone_check
import bootstrap


class TestBootstrap(unittest.TestCase):
    def test_readme_entry(self):
        self.assertEqual(fresh_clone_check.documented_command(ROOT),
                         ("README.md", "python -I -B scripts/bootstrap.py"))


    def setUp(self):
        scratch = ROOT / "scratch"
        scratch.mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=scratch, prefix="bootstrap controls ")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_missing_second_checkout_is_not_the_parent_git_root(self):
        folder = self.tmp / "projects/forge"
        folder.mkdir(parents=True)
        (folder / "Cargo.toml").write_text("[workspace]\n", encoding="utf-8")
        with self.assertRaisesRegex(bootstrap.Refused, "missing Forge checkout.*local backup"):
            bootstrap.checkout(folder, "Forge", os.environ)

    def test_missing_lockfile_names_recovery(self):
        (self.tmp / ".git").mkdir()
        (self.tmp / "Cargo.toml").write_text("[workspace]\n", encoding="utf-8")
        with self.assertRaisesRegex(bootstrap.Refused, "Cargo.lock.*Restore the tracked lockfile"):
            bootstrap.checkout(self.tmp, "Forge", os.environ)

    def test_missing_native_inputs_identify_package_and_how_to_restore_it(self):
        with self.assertRaisesRegex(bootstrap.Refused, "restore ffmpeg-lgpl .*verified offline.*FORGE_NATIVE_ROOT"):
            bootstrap.check_native(ROOT, ROOT, self.tmp)

    def test_invalid_smoke_evidence_is_refused(self):
        for output in ["", "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured;",
                       "test result: ok. 1 passed; 0 failed; 1 ignored; 0 measured;",
                       "test result: FAILED. 1 passed; 1 failed; 0 ignored; 0 measured;"]:
            with self.subTest(output=output), self.assertRaises(bootstrap.Refused):
                bootstrap.check_tests(output)

    def test_provenance_rejects_stale_dirty_or_absent_stamp(self):
        head = "1" * 40
        for actual, dirty in [("0" * 40, "clean"), (head, "dirty"), ("unknown", "unknown")]:
            line = f"started, version 1, build 1 ({actual}, {dirty}, built 2026-12-13)"
            with self.subTest(line=line), self.assertRaisesRegex(bootstrap.Refused, "provenance mismatch"):
                bootstrap.check_provenance(line, (head, "clean"))

    def test_first_install_never_replaces_an_existing_target(self):
        original = self.tmp / "first"
        replacement = self.tmp / "second"
        target = self.tmp / "build/bin/runner"
        original.write_bytes(b"first candidate")
        replacement.write_bytes(b"second candidate")
        self.assertTrue(bootstrap.install_new(original, target))
        self.assertFalse(bootstrap.install_new(replacement, target))
        self.assertEqual(target.read_bytes(), b"first candidate")


if __name__ == "__main__":
    unittest.main()
