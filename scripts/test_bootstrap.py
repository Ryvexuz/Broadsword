"""Offline two-checkout bootstrap contracts and fault controls."""
import os
import subprocess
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

    def test_rebuild_after_unstaged_source_edit_refreshes_state(self):
        # Keep the Git index untouched between builds. A staged edit would
        # exercise the index watcher and hide a missing source dependency.
        env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
        env.setdefault("CARGO_TARGET_DIR", str(ROOT / "build"))
        env.pop("BROADSWORD_BUILD_STAMP", None)

        def run(*args):
            return subprocess.check_output(args, cwd=self.tmp, env=env, text=True,
                                           stdin=subprocess.DEVNULL, timeout=120).strip()

        run("git", "init", "-q")
        (self.tmp / "broadsword.toml").touch()
        (self.tmp / "src").mkdir()
        (self.tmp / "tests").mkdir()
        (self.tmp / "build.rs").write_bytes((ROOT / "crates/broadsword/build.rs").read_bytes())
        (self.tmp / "Cargo.toml").write_text(
            f'[workspace]\n[package]\nname="stamp-{self.tmp.name[-8:]}"\n'
            'version="0.1.0"\nedition="2021"\n', encoding="utf-8")
        source = self.tmp / "src/main.rs"
        original = 'fn main() { println!("{}", env!("BROADSWORD_GIT_DIRTY")); }\n'
        source.write_text(original, encoding="utf-8")
        run("cargo", "generate-lockfile", "--offline")
        run("git", "add", "Cargo.toml", "Cargo.lock", "build.rs", "broadsword.toml", "src/main.rs")
        run("git", "-c", "user.name=Bootstrap", "-c", "user.email=fixture@localhost",
            "-c", "commit.gpgsign=false", "commit", "-qm", "initial")
        for suffix, state in [("", "clean"), ("// changed\n", "dirty"), ("", "clean")]:
            with self.subTest(state=state):
                source.write_text(original + suffix, encoding="utf-8")
                self.assertEqual(run("cargo", "run", "--quiet", "--locked", "--offline", "-j1"), state)

    def test_provenance_rejects_stale_dirty_or_absent_stamp(self):
        head = "1" * 40
        subprocess.run(["git", "init", "-q"], cwd=self.tmp, check=True)
        source = self.tmp / "crates/broadsword/src/lib.rs"
        source.parent.mkdir(parents=True)
        source.write_text("pub const N: u8 = 1;", encoding="utf-8")
        stamp = bootstrap.build_stamp(self.tmp, head, "dirty")
        other = self.tmp / "other"
        copy = other / source.relative_to(self.tmp)
        copy.parent.mkdir(parents=True)
        copy.write_bytes(source.read_bytes())
        subprocess.run(["git", "init", "-q"], cwd=other, check=True)
        wrong_checkout = bootstrap.build_stamp(other, head, "dirty")
        source.write_text("pub const N: u8 = 2;", encoding="utf-8")
        edited = bootstrap.build_stamp(self.tmp, head, "dirty")
        expected = (head, "dirty", stamp)
        line = f"broadsword mcp: started, version 1, build 1 ({head}, dirty, built 2026-12-13T00:00:00Z)"
        valid = f"{line} bootstrap={stamp}, protocol versions 1"
        bootstrap.check_provenance(valid, expected)
        for output in (line, valid.replace(head, "0" * 40, 1), valid.replace("dirty", "clean"),
                       valid.replace(head, "unknown", 1), valid.replace("dirty", "unknown"),
                       valid.replace(stamp, wrong_checkout), valid.replace(stamp, edited),
                       valid + "\n" + valid, line + "\n" + valid, valid + "\n" + line,
                       "untrusted " + valid, ""):
            with self.subTest(output=output), self.assertRaisesRegex(bootstrap.Refused, "provenance mismatch"):
                bootstrap.check_provenance(output, expected)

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
