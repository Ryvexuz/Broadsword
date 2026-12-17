"""Offline two-checkout bootstrap contracts and fault controls."""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fresh_clone_check
import bootstrap
import native_deps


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
        if os.name != "nt":
            os.chmod(original, 0o755)
        self.assertTrue(bootstrap.install_new(original, target))
        self.assertFalse(bootstrap.install_new(replacement, target))
        self.assertEqual(target.read_bytes(), b"first candidate")
        if os.name != "nt":
            self.assertTrue(bool(target.stat().st_mode & stat.S_IXUSR))

    def test_qualify_host_supports_windows_and_linux_and_refuses_others(self):
        win = bootstrap.qualify_host("nt", "win32")
        self.assertEqual(win.target_platform, "windows-x86_64")
        self.assertEqual(win.host_triple, "x86_64-pc-windows-msvc")
        self.assertEqual(win.runner_name, "broadsword.exe")

        lin = bootstrap.qualify_host("posix", "linux")
        self.assertEqual(lin.target_platform, "linux-x86_64")
        self.assertEqual(lin.host_triple, "x86_64-unknown-linux-gnu")
        self.assertEqual(lin.runner_name, "broadsword")

        with self.assertRaisesRegex(bootstrap.Refused, "Windows x86_64 MSVC and Linux x86_64 GNU"):
            bootstrap.qualify_host("posix", "darwin")

    def test_check_rustc_host_validates_windows_and_linux_triples(self):
        win = bootstrap.qualify_host("nt", "win32")
        lin = bootstrap.qualify_host("posix", "linux")
        win_out = "rustc 1.100.0\nhost: x86_64-pc-windows-msvc\n"
        lin_out = "rustc 1.100.0\nhost: x86_64-unknown-linux-gnu\n"
        arm_out = "rustc 1.100.0\nhost: aarch64-unknown-linux-gnu\n"

        bootstrap.check_rustc_host(win_out, win)
        bootstrap.check_rustc_host(lin_out, lin)
        with self.assertRaisesRegex(bootstrap.Refused, "x86_64-pc-windows-msvc"):
            bootstrap.check_rustc_host(lin_out, win)
        with self.assertRaisesRegex(bootstrap.Refused, "x86_64-unknown-linux-gnu"):
            bootstrap.check_rustc_host(win_out, lin)
        with self.assertRaisesRegex(bootstrap.Refused, "x86_64-unknown-linux-gnu"):
            bootstrap.check_rustc_host(arm_out, lin)

    def _make_linux_pkg_and_tree(self):
        pkg_dir = self.tmp / "sdk-linux" / "demo-1.0"
        (pkg_dir / "lib").mkdir(parents=True)
        (pkg_dir / "bin").mkdir(parents=True)
        lic = pkg_dir / "LICENSE.txt"
        lic.write_text("MIT\n", encoding="utf-8")
        lib_real = pkg_dir / "lib" / "libdemo.so.1"
        lib_real.write_bytes(b"\x7fELFdemo-lib")
        tool = pkg_dir / "bin" / "demo"
        tool.write_bytes(b"\x7fELFdemo-bin")
        if os.name != "nt":
            os.chmod(lic, 0o644)
            os.chmod(lib_real, 0o644)
            os.chmod(tool, 0o755)
            os.symlink("libdemo.so.1", pkg_dir / "lib" / "libdemo.so")
        src_sha = "a" * 64
        pkg = native_deps.PackageSpec(
            id="demo",
            version="1.0",
            license="MIT",
            linkage="dynamic-permissive",
            broadsword_key="native_demo_dir",
            url="https://example.invalid/demo-1.0.tar.xz",
            sha256=src_sha,
            rel_dir="shared/native/demo-1.0",
            strip_prefix="",
            license_files=("LICENSE.txt",),
            required_paths=("bin/demo", "lib/libdemo.so") if os.name != "nt" else ("bin/demo", "lib/libdemo.so.1"),
            platform="linux-x86_64",
            kind="source-build",
            build_script="native/build/build-demo.sh",
            install_prefix="demo-1.0-linux-x86_64",
        )
        entries = []
        for rel, full in [
            ("LICENSE.txt", lic),
            ("bin/demo", tool),
            ("lib/libdemo.so.1", lib_real),
        ]:
            entries.append({
                "path": rel,
                "kind": "file",
                "sha256": hashlib.sha256(full.read_bytes()).hexdigest(),
                "mode": native_deps._file_mode_str(full),
                "size": full.stat().st_size,
            })
        if os.name != "nt":
            entries.append({"path": "lib/libdemo.so", "kind": "symlink", "target": "libdemo.so.1"})
        build_receipt = {
            "schema_version": 1,
            "package": "demo",
            "version": "1.0",
            "platform": "linux-x86_64",
            "source_url": pkg.url,
            "sha256": src_sha,
            "file_count": len(entries),
            "files": entries,
        }
        receipt_path = pkg_dir / native_deps.BUILD_RECEIPT_NAME
        receipt_path.write_text(json.dumps(build_receipt, indent=2) + "\n", encoding="utf-8")
        marker = {
            "package": "demo",
            "platform": "linux-x86_64",
            "source": str(pkg_dir),
            "receipt_sha256": bootstrap.digest(receipt_path),
            "files": sorted([e["path"] for e in entries] + [native_deps.BUILD_RECEIPT_NAME]),
        }
        (pkg_dir / bootstrap.LINUX_STAGE_MARKER).write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
        return pkg_dir, pkg

    def test_linux_receipt_check_accepts_staged_linux_sdk_and_fails_closed_on_tamper(self):
        pkg_dir, pkg = self._make_linux_pkg_and_tree()
        self.assertIsNone(bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64"))
        # Windows path must remain strict and reject Linux build-receipt-only packages.
        self.assertIsNotNone(bootstrap._check_package_receipt(pkg_dir, pkg, "windows-x86_64"))

        # Extra untracked file fails closed.
        extra = pkg_dir / "rogue.txt"
        extra.write_text("oops", encoding="utf-8")
        self.assertIn("unexpected file", bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64") or "")
        extra.unlink()
        self.assertIsNone(bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64"))

        # Required file content tamper fails closed.
        tool = pkg_dir / "bin" / "demo"
        orig = tool.read_bytes()
        tool.write_bytes(b"\x7fELFtampered")
        self.assertIn("SHA-256 mismatch", bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64") or "")
        tool.write_bytes(orig)

        # POSIX mode tamper fails closed.
        if os.name != "nt":
            os.chmod(tool, 0o644)
            self.assertIn("mode mismatch", bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64") or "")
            os.chmod(tool, 0o755)
            self.assertIsNone(bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64"))

        # Stage marker digest tamper fails closed.
        marker_path = pkg_dir / bootstrap.LINUX_STAGE_MARKER
        marker_orig = marker_path.read_text(encoding="utf-8")
        marker = json.loads(marker_orig)
        marker["receipt_sha256"] = "0" * 64
        marker_path.write_text(json.dumps(marker), encoding="utf-8")
        self.assertIn("receipt digest mismatch", bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64") or "")
        marker_path.write_text(marker_orig, encoding="utf-8")

        # Missing build-receipt.json fails closed.
        (pkg_dir / native_deps.BUILD_RECEIPT_NAME).unlink()
        self.assertIsNotNone(bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64"))

    def test_linux_receipt_check_accepts_staged_neutral_package_and_fails_closed_on_tamper(self):
        pkg_dir = self.tmp / "sdk-neutral" / "hdr-1.0"
        (pkg_dir / "include").mkdir(parents=True)
        (pkg_dir / "LICENSE").write_text("MIT\n", encoding="utf-8")
        (pkg_dir / "include" / "hdr.h").write_text("#pragma once\n", encoding="utf-8")
        pkg = native_deps.PackageSpec(
            id="hdr",
            version="1.0",
            license="MIT",
            linkage="header-only",
            broadsword_key="native_hdr_dir",
            url="https://example.invalid/hdr-1.0.zip",
            sha256="b" * 64,
            rel_dir="shared/native/hdr-1.0",
            strip_prefix="hdr-1.0",
            license_files=("LICENSE",),
            required_paths=("include/hdr.h",),
            platform="any",
        )
        legacy = {
            k: v for k, v in native_deps._build_receipt(pkg).items()
            if k not in ("extraction", "platform", "kind")
        }
        native_receipt = pkg_dir / native_deps.RECEIPT_NAME
        native_receipt.write_text(json.dumps(legacy, indent=2) + "\n", encoding="utf-8")
        marker = {
            "package": "hdr",
            "platform": "any",
            "source": str(pkg_dir),
            "receipt_sha256": bootstrap.digest(native_receipt),
            "files": sorted([native_deps.RECEIPT_NAME, "LICENSE", "include/hdr.h"]),
        }
        marker_path = pkg_dir / bootstrap.LINUX_STAGE_MARKER
        marker_path.write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")

        self.assertIsNone(bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64"))

        # Stale version in legacy receipt fails closed.
        bad = dict(legacy, version="0.9")
        native_receipt.write_text(json.dumps(bad), encoding="utf-8")
        self.assertIsNotNone(bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64"))
        native_receipt.write_text(json.dumps(legacy), encoding="utf-8")
        marker["receipt_sha256"] = bootstrap.digest(native_receipt)
        marker_path.write_text(json.dumps(marker), encoding="utf-8")
        self.assertIsNone(bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64"))

        # Missing stage marker fails closed.
        marker_path.unlink()
        self.assertIn("Linux stage marker", bootstrap._check_package_receipt(pkg_dir, pkg, "linux-x86_64") or "")


if __name__ == "__main__":
    unittest.main()
