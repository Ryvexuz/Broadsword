"""Tests for scripts/stage_linux_native.py using temporary SDK, neutral and Forge trees."""

import sys

sys.dont_write_bytecode = True

import contextlib
from dataclasses import replace
import errno
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("stage_linux_native", ROOT / "scripts" / "stage_linux_native.py")
sln = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sln)

MANIFEST = """
schema_version = 1

[[packages]]
id = "ffmpeg-lgpl"
rel_dir = "shared/native/ffmpeg-lgpl-9.1"

[packages.targets.linux-x86_64]
kind = "source-build"
version = "9.1"
build_script = "native/build/build-ffmpeg-lgpl.sh"
install_prefix = "ffmpeg-lgpl-9.1-linux-x86_64"

[[packages]]
id = "lldb-dap"
rel_dir = "shared/native/lldb-dap-23.1.7"

[packages.targets.linux-x86_64]
kind = "archive"
version = "23.1.7"

[[packages]]
id = "clap"
platform = "any"
rel_dir = "shared/native/clap-1.2.11"

[[packages]]
id = "windows-only"
rel_dir = "shared/native/windows-only-1.0"
"""

FORGE_TOML = """
native_dir = "shared/native"
native_ffmpeg_dir = "shared/native/ffmpeg-lgpl-9.1"
native_lldb_dap_dir = "shared/native/lldb-dap-23.1.7"
native_clap_dir = "shared/native/clap-1.2.11"
"""

ELF = b"\x7fELF\x02\x01\x01" + b"\0" * 57


def pe_bytes() -> bytes:
    data = bytearray(b"MZ" + b"\0" * 126)
    data[0x3C:0x40] = (0x80).to_bytes(4, "little")
    return bytes(data) + b"PE\0\0" + b"\0" * 32


class Fixture:
    def __init__(self, base: Path):
        self.base = base
        self.manifest = base / "manifest.toml"
        self.manifest.write_text(MANIFEST, encoding="utf-8")
        self.sdk = base / "sdk"
        self.neutral = base / "neutral"
        self.forge = base / "forge"
        self.forge.mkdir()
        (self.forge / "forge.toml").write_text(FORGE_TOML, encoding="utf-8")
        self.native = self.forge / "shared" / "native"
        self.make_sdk("ffmpeg-lgpl", "ffmpeg-lgpl-9.1-linux-x86_64", "9.1",
                      {"lib/libavcodec.so.63": ELF, "include/libavcodec/avcodec.h": b"/* h */\n"},
                      {"lib/libavcodec.so": "libavcodec.so.63"}, elf=["lib/libavcodec.so.63"])
        self.make_sdk("lldb-dap", "lldb-dap-23.1.7-linux-x86_64", "23.1.7",
                      {"bin/lldb-dap": ELF}, {}, elf=["bin/lldb-dap"])
        clap = self.neutral / "clap-1.2.11"
        (clap / "include" / "clap").mkdir(parents=True)
        (clap / "include" / "clap" / "clap.h").write_text("/* clap */\n", encoding="utf-8")
        (clap / ".broadsword-native.json").write_text(json.dumps({"id": "clap"}), encoding="utf-8")

    def make_sdk(self, pkg, name, version, files, links, *, elf=(), platform="linux-x86_64", **metadata):
        prefix = self.sdk / name
        entries = []
        for rel, data in files.items():
            (prefix / rel).parent.mkdir(parents=True, exist_ok=True)
            (prefix / rel).write_bytes(data)
            entries.append({"path": rel, "kind": "file", "mode": f"{(prefix / rel).stat().st_mode & 0o777:04o}",
                            "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        for rel, target in links.items():
            (prefix / rel).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(target, prefix / rel)
            entries.append({"path": rel, "kind": "symlink", "target": target})
        receipt = {"package": pkg, "version": version, "platform": platform, "files": entries,
                   "elf": {rel: {} for rel in elf}, **metadata}
        (prefix / "build-receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
        return prefix

    def add_receipt_file(self, name, rel, data):
        prefix = self.sdk / name
        (prefix / rel).parent.mkdir(parents=True, exist_ok=True)
        (prefix / rel).write_bytes(data)
        receipt = json.loads((prefix / "build-receipt.json").read_text(encoding="utf-8"))
        receipt["files"].append({"path": rel, "kind": "file", "size": len(data)})
        (prefix / "build-receipt.json").write_text(json.dumps(receipt), encoding="utf-8")

    def run(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        argv = ["--forge", str(self.forge), "--sdk-root", str(self.sdk), "--neutral-source", str(self.neutral),
                "--manifest", str(self.manifest), *extra]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sln.main(argv)
        return code, out.getvalue(), err.getvalue()


@unittest.skipUnless(os.name == "posix", "Linux bridge staging uses POSIX flock")
class OcioStaging(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fx = Fixture(base)
        forge = self.fx.forge
        # Use the real Linux package, including all source pins and required paths.
        self.fx.manifest = forge / "native/manifest.toml"
        self.fx.manifest.parent.mkdir()
        shutil.copyfile(ROOT / "native/manifest.toml", self.fx.manifest)
        shutil.copyfile(ROOT / "broadsword.toml", forge / "forge.toml")
        self.manifest = sln.native_deps.verify_manifest(forge, target_platform=sln.TARGET)
        self.sdk = sdk = next(p for p in self.manifest.packages if p.id == "opencolorio")
        files = {rel: rel.encode() for rel in (*sdk.license_files, *sdk.required_paths)}
        files.pop("lib/libOpenColorIO.so")
        files["lib/libOpenColorIO.so.2.6"] = ELF
        self.prefix = self.fx.make_sdk(
            sdk.id, sdk.install_prefix, sdk.version, files, {"lib/libOpenColorIO.so": "libOpenColorIO.so.2.6"},
            elf=["lib/libOpenColorIO.so.2.6"],
            sources=[{"url": src.url, "sha256": src.sha256} for src in sdk.sources],
            cmake_args=[f"-DCMAKE_INSTALL_PREFIX=/opt/broadsword-sdk/{sdk.install_prefix}"],
        )
        self.dest = forge / sdk.rel_dir
        self.builder = forge / "platform/color/native/build_bridge.py"
        self.builder.parent.mkdir(parents=True)
        self.source = self.builder.with_name("ocio_c_bridge.cpp")
        self.source.write_text("// fixture\n")
        self.builder.write_text("""
import argparse, os
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--output-dir", required=True)
forge = Path(__file__).resolve().parents[3]
out = forge / parser.parse_args().output_dir
sdk = forge / os.environ["FORGE_OCIO_DIR"]
if not (sdk / ".broadsword-native.json").is_file():
    raise RuntimeError("SDK must be staged before building")
with (forge / "builds").open("a") as log:
    log.write("built\\n")
(out / "libocio_c_bridge.so").write_bytes(Path(__file__).with_name("ocio_c_bridge.cpp").read_bytes())
""")
        self.cxx = base / "cxx"
        self.cxx.write_text('#!/bin/sh\ntest "$1" = --version || exit 1\necho version-1\n')
        self.cxx.chmod(0o755)
        self.enterContext(mock.patch.dict(os.environ, HOME=str(base), CXX=str(self.cxx),
                                          BS_CHORES_LOG_DIR=str(base), BS_USAGE_LOG=str(base / "usage.jsonl")))

    def stage_ocio(self):
        code, out, err = self.fx.run("--package", self.sdk.id)
        self.assertEqual(code, 0, err)
        return out

    def test_forge_staging_preserves_build_receipt_and_reuses_verified_sdk(self):
        original = (self.prefix / sln.BUILD_RECEIPT).read_bytes()
        self.assertIn(b"/opt/broadsword-sdk/", original)
        self.assertIn("opencolorio: staged", self.stage_ocio())
        marker = json.loads((self.dest / sln.STAGE_MARKER).read_bytes())
        self.assertIn(sln.NATIVE_RECEIPT, marker["files"])
        self.assertTrue(sln.native_deps._receipt_matches(self.dest, self.sdk))
        self.assertEqual(sln.native_deps.verify_staged_tree(self.dest, self.sdk), [])
        self.assertIn("opencolorio: up to date", self.stage_ocio())
        self.assertEqual((self.dest / sln.BUILD_RECEIPT).read_bytes(), original)
        self.assertEqual((self.prefix / sln.BUILD_RECEIPT).read_bytes(), original)

        # A matching stage marker alone must not allow a damaged native receipt.
        (self.dest / sln.NATIVE_RECEIPT).write_bytes(b"{}")
        self.assertIn("opencolorio: replaced", self.stage_ocio())
        self.assertTrue(sln.native_deps._receipt_matches(self.dest, self.sdk))

    def test_bridge_reuse_rebuild_and_seal_repair(self):
        out = self.fx.native / "bridges/opencolorio"
        library = out / "libocio_c_bridge.so"
        seal = out / sln.native_deps.BRIDGE_RECEIPT_NAME
        builds = self.fx.forge / "builds"

        def check_build(count):
            self.assertIn("opencolorio: built and sealed", self.stage_ocio())
            self.assertEqual(builds.read_text(), "built\n" * count)
            self.assertEqual(library.read_bytes(), self.source.read_bytes())
            self.assertEqual(sln.native_deps.verify_bridge_layer(self.manifest, self.sdk), "staged")

        check_build(1)
        self.assertIn("sealed bridge up to date", self.stage_ocio())
        self.assertEqual(builds.read_text(), "built\n")
        self.builder.write_text(self.builder.read_text() + "# changed\n")
        check_build(2)
        self.source.write_text("// changed\n")
        check_build(3)
        # Replace the receipt without writing through the staged hardlink.
        receipt = self.prefix / sln.BUILD_RECEIPT
        new_receipt = receipt.read_bytes() + b"\n"
        receipt.unlink()
        receipt.write_bytes(new_receipt)
        check_build(4)
        self.assertEqual((self.dest / sln.BUILD_RECEIPT).read_bytes(), new_receipt)
        library.write_bytes(b"corrupt")
        check_build(5)
        seal.write_bytes(b"{")
        check_build(6)
        seal.unlink()
        check_build(7)
        other = self.cxx.rename(self.cxx.with_name("other-cxx"))
        os.environ["CXX"] = str(other)
        check_build(8)
        other.write_text(other.read_text().replace("version-1", "version-2"))
        check_build(9)


class StageLinuxNative(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))

    def test_ocio_bridge_rejects_output_redirected_into_sdk(self):
        manifest = sln.native_deps.verify_manifest(ROOT, target_platform=sln.TARGET)
        manifest = replace(manifest, root=self.fx.forge.resolve())
        sdk = next(pkg for pkg in manifest.packages if pkg.id == "opencolorio")
        lib = manifest.root / sdk.rel_dir / "lib"
        lib.mkdir(parents=True)
        bridges = self.fx.native / "bridges"
        bridges.mkdir()
        (bridges / sdk.id).symlink_to(lib, target_is_directory=True)
        with self.assertRaisesRegex(sln.native_deps.NativeDepsError, "escapes"):
            sln.stage_ocio_bridge(manifest, sdk, dry_run=False)
        self.assertEqual(list(lib.iterdir()), [])

    def test_ocio_bridge_refuses_hardlinked_seal(self):
        manifest = sln.native_deps.verify_manifest(ROOT, target_platform=sln.TARGET)
        manifest = replace(manifest, root=self.fx.forge.resolve())
        sdk = next(pkg for pkg in manifest.packages if pkg.id == "opencolorio")
        out = sln.native_deps.bridge_output_dir(manifest, sdk.id)
        out.mkdir(parents=True)
        original = self.fx.manifest.read_bytes()
        os.link(self.fx.manifest, out / sln.native_deps.BRIDGE_RECEIPT_NAME)
        with self.assertRaisesRegex(sln.StageError, "linked bridge file"):
            sln.stage_ocio_bridge(manifest, sdk, dry_run=False)
        self.assertEqual(self.fx.manifest.read_bytes(), original)

    def test_stages_hardlinks_symlinks_receipt_and_neutral_package(self):
        code, out, err = self.fx.run()
        self.assertEqual(code, 0, err)
        self.assertIn("3 of 3 package(s) ok", out)
        ffmpeg = self.fx.native / "ffmpeg-lgpl-9.1"
        src = self.fx.sdk / "ffmpeg-lgpl-9.1-linux-x86_64"
        self.assertTrue((ffmpeg / "lib" / "libavcodec.so.63").samefile(src / "lib" / "libavcodec.so.63"))
        self.assertEqual(os.stat(ffmpeg / "lib" / "libavcodec.so.63").st_ino,
                         os.stat(src / "lib" / "libavcodec.so.63").st_ino)
        self.assertEqual(os.readlink(ffmpeg / "lib" / "libavcodec.so"), "libavcodec.so.63")
        self.assertTrue((ffmpeg / "build-receipt.json").is_file())
        marker = json.loads((ffmpeg / sln.STAGE_MARKER).read_text(encoding="utf-8"))
        self.assertEqual(marker["platform"], "linux-x86_64")
        self.assertTrue((self.fx.native / "lldb-dap-23.1.7" / "bin" / "lldb-dap").is_file())
        self.assertTrue((self.fx.native / "clap-1.2.11" / "include" / "clap" / "clap.h").is_file())
        self.assertTrue((self.fx.native / "clap-1.2.11" / ".broadsword-native.json").is_file())
        self.assertFalse((self.fx.native / "windows-only-1.0").exists())
        self.assertEqual(sorted(p.name for p in self.fx.native.iterdir()),
                         ["clap-1.2.11", "ffmpeg-lgpl-9.1", "lldb-dap-23.1.7"])

    def test_second_run_is_idempotent(self):
        self.assertEqual(self.fx.run()[0], 0)
        target = self.fx.native / "ffmpeg-lgpl-9.1"
        before = target.stat().st_ino
        code, out, err = self.fx.run()
        self.assertEqual(code, 0, err)
        self.assertEqual(out.count("up to date"), 3, out)
        self.assertEqual(target.stat().st_ino, before)

    def test_changed_receipt_restages(self):
        self.assertEqual(self.fx.run()[0], 0)
        self.fx.add_receipt_file("ffmpeg-lgpl-9.1-linux-x86_64", "lib/libswscale.so.10", ELF)
        code, out, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 0, err)
        self.assertIn("ffmpeg-lgpl: replaced", out)
        self.assertTrue((self.fx.native / "ffmpeg-lgpl-9.1" / "lib" / "libswscale.so.10").is_file())
        self.assertEqual([p.name for p in self.fx.native.iterdir() if p.name.startswith(".")], [])

    def test_dry_run_writes_nothing(self):
        code, out, err = self.fx.run("--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("would stage", out)
        self.assertFalse((self.fx.forge / "shared").exists())

    def test_negative_control_pe_binary_is_refused(self):
        self.fx.add_receipt_file("ffmpeg-lgpl-9.1-linux-x86_64", "bin/avcodec-63.dll", pe_bytes())
        code, _, err = self.fx.run()
        self.assertEqual(code, 1)
        self.assertIn("Windows PE binary", err)
        self.assertIn("avcodec-63.dll", err)
        self.assertFalse((self.fx.native / "ffmpeg-lgpl-9.1").exists())
        # Other valid packages are still staged.
        self.assertTrue((self.fx.native / "lldb-dap-23.1.7").is_dir())

    def test_negative_control_pe_in_neutral_source_is_refused(self):
        (self.fx.neutral / "clap-1.2.11" / "clap.dll").write_bytes(pe_bytes())
        code, _, err = self.fx.run("--package", "clap")
        self.assertEqual(code, 1)
        self.assertIn("Windows PE binary", err)
        self.assertFalse((self.fx.native / "clap-1.2.11").exists())

    def test_negative_control_missing_receipt_says_how_to_fix(self):
        (self.fx.sdk / "ffmpeg-lgpl-9.1-linux-x86_64" / "build-receipt.json").unlink()
        code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 1)
        self.assertIn("build-receipt.json is missing", err)
        self.assertIn("native/build/build-ffmpeg-lgpl.sh", err)
        self.assertIn("native/build/build-all.sh", err)
        self.assertFalse((self.fx.native / "ffmpeg-lgpl-9.1").exists())

    def test_missing_sdk_install_says_how_to_fix(self):
        os.rename(self.fx.sdk / "lldb-dap-23.1.7-linux-x86_64", self.fx.base / "moved")
        code, _, err = self.fx.run("--package", "lldb-dap")
        self.assertEqual(code, 1)
        self.assertIn("not found; run `native/build/build-all.sh`", err)

    def test_windows_receipt_is_refused(self):
        receipt_path = self.fx.sdk / "ffmpeg-lgpl-9.1-linux-x86_64" / "build-receipt.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["platform"] = "windows-x86_64"
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 1)
        self.assertIn("not a Linux build", err)

    def test_elf_entry_that_is_not_elf_is_refused(self):
        prefix = self.fx.sdk / "lldb-dap-23.1.7-linux-x86_64"
        (prefix / "bin" / "lldb-dap").write_bytes(b"#!/bin/sh\n" + b"\0" * 54)
        code, _, err = self.fx.run("--package", "lldb-dap")
        self.assertEqual(code, 1)
        self.assertIn("not an ELF file", err)

    def test_files_outside_receipt_are_refused(self):
        (self.fx.sdk / "lldb-dap-23.1.7-linux-x86_64" / "bin" / "stray").write_bytes(b"x")
        code, _, err = self.fx.run("--package", "lldb-dap")
        self.assertEqual(code, 1)
        self.assertIn("outside its receipt", err)

    def test_escaping_symlink_is_refused(self):
        prefix = self.fx.sdk / "lldb-dap-23.1.7-linux-x86_64"
        os.symlink("../../outside", prefix / "bin" / "escape")
        receipt = json.loads((prefix / "build-receipt.json").read_text(encoding="utf-8"))
        receipt["files"].append({"path": "bin/escape", "kind": "symlink", "target": "../../outside"})
        (prefix / "build-receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
        code, _, err = self.fx.run("--package", "lldb-dap")
        self.assertEqual(code, 1)
        self.assertIn("escapes the package", err)

    def test_existing_unstaged_dir_requires_replace(self):
        windows = self.fx.native / "ffmpeg-lgpl-9.1" / "bin"
        windows.mkdir(parents=True)
        (windows / "avcodec-63.dll").write_bytes(pe_bytes())
        code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 1)
        self.assertIn("--replace", err)
        self.assertTrue((windows / "avcodec-63.dll").exists())
        code, out, err = self.fx.run("--package", "ffmpeg-lgpl", "--replace")
        self.assertEqual(code, 0, err)
        self.assertFalse((windows / "avcodec-63.dll").exists())
        self.assertTrue((self.fx.native / "ffmpeg-lgpl-9.1" / "lib" / "libavcodec.so.63").is_file())

    def test_cross_filesystem_falls_back_to_copy(self):
        def no_link(*_args, **_kwargs):
            raise OSError(errno.EXDEV, "Invalid cross-device link")

        with mock.patch.object(sln.os, "link", no_link):
            code, out, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 0, err)
        self.assertIn("0 hardlinked, 3 copied", out)
        staged = self.fx.native / "ffmpeg-lgpl-9.1" / "lib" / "libavcodec.so.63"
        src = self.fx.sdk / "ffmpeg-lgpl-9.1-linux-x86_64" / "lib" / "libavcodec.so.63"
        self.assertFalse(staged.samefile(src))
        self.assertEqual(staged.read_bytes(), src.read_bytes())

    def test_forge_dir_missing_from_manifest_is_an_error(self):
        (self.fx.forge / "forge.toml").write_text(FORGE_TOML + 'native_new_dir = "shared/native/new-1"\n',
                                                  encoding="utf-8")
        code, _, err = self.fx.run()
        self.assertEqual(code, 2)
        self.assertIn("shared/native/new-1", err)
        self.assertIn("sync native/manifest.toml", err)

    def test_real_manifest_maps_sdk_installs_to_forge_dirs(self):
        packages = {p.id: p for p in sln.load_packages(ROOT / "native" / "manifest.toml")}
        expected = {
            "ffmpeg-lgpl": ("ffmpeg-lgpl-9.1", "ffmpeg-lgpl-9.1-linux-x86_64"),
            "opencolorio": ("opencolorio-2.6.0", "opencolorio-2.6.0-linux-x86_64"),
            "lldb-dap": ("lldb-dap-23.1.7", "lldb-dap-23.1.7-linux-x86_64"),
            "occt": ("occt-8.0.2", "occt-8.0.2-linux-x86_64"),
            "proj-gdal": ("proj-gdal-3.13.3", "proj-gdal-9.9.0-3.13.3-linux-x86_64"),
            "openusd-native": ("openusd-26.08", "openusd-native-26.08-linux-x86_64"),
            "oidn": ("oidn-2.5.1", "oidn-2.5.1-linux-x86_64"),
            "embree": ("embree-4.5.0", "embree-4.5.0-linux-x86_64"),
            "clap": ("clap-1.2.11", ""),
            "openusd-fixtures": ("openusd-fixtures", ""),
        }
        self.assertEqual({k: (p.pkg_dir, p.install_name) for k, p in packages.items()}, expected)
        self.assertTrue(packages["clap"].neutral and packages["openusd-fixtures"].neutral)

    def test_is_pe_detects_only_real_pe_headers(self):
        path = Path(self._tmp.name) / "probe"
        path.write_bytes(pe_bytes())
        self.assertTrue(sln.is_pe(path))
        path.write_bytes(b"MZ is also how this text file starts" + b"\0" * 64)
        self.assertFalse(sln.is_pe(path))
        path.write_bytes(ELF)
        self.assertFalse(sln.is_pe(path))

    def test_neutral_source_marker_is_excluded_and_stays_idempotent(self):
        # Stage once into self.fx.forge so it now holds a neutral package with STAGE_MARKER.
        code, _, err = self.fx.run("--package", "clap")
        self.assertEqual(code, 0, err)
        src_marker = self.fx.native / "clap-1.2.11" / sln.STAGE_MARKER
        original_text = src_marker.read_text(encoding="utf-8")
        original_ino = src_marker.stat().st_ino

        # Stage a second Forge checkout using the first staged native root as --neutral-source.
        forge2 = self.fx.base / "forge2"
        forge2.mkdir()
        (forge2 / "forge.toml").write_text(FORGE_TOML, encoding="utf-8")
        out, err_buf = io.StringIO(), io.StringIO()
        argv = ["--forge", str(forge2), "--sdk-root", str(self.fx.sdk),
                "--neutral-source", str(self.fx.native), "--manifest", str(self.fx.manifest),
                "--package", "clap"]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err_buf):
            code = sln.main(argv)
        self.assertEqual(code, 0, err_buf.getvalue())
        dst_marker = forge2 / "shared" / "native" / "clap-1.2.11" / sln.STAGE_MARKER
        # Source marker must not be overwritten through a hardlink.
        self.assertEqual(src_marker.read_text(encoding="utf-8"), original_text)
        self.assertEqual(src_marker.stat().st_ino, original_ino)
        self.assertNotEqual(dst_marker.stat().st_ino, original_ino)

        # Second run into forge2 must be idempotent.
        out2, err_buf2 = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out2), contextlib.redirect_stderr(err_buf2):
            code2 = sln.main(argv)
        self.assertEqual(code2, 0, err_buf2.getvalue())
        self.assertIn("up to date", out2.getvalue())

    def test_refuses_when_source_equals_dest(self):
        # Neutral source == native root (with and without --replace, and via a symlinked parent).
        clap_h = self.fx.neutral / "clap-1.2.11" / "include" / "clap" / "clap.h"
        for extra in ((), ("--replace",), ("--dry-run",)):
            out, err_buf = io.StringIO(), io.StringIO()
            argv = ["--native-root", str(self.fx.neutral), "--sdk-root", str(self.fx.sdk),
                    "--neutral-source", str(self.fx.neutral), "--manifest", str(self.fx.manifest),
                    "--package", "clap", *extra]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err_buf):
                code = sln.main(argv)
            self.assertEqual(code, 1, f"expected refusal for {extra}, got stdout={out.getvalue()!r}")
            self.assertIn("same directory", err_buf.getvalue())
            self.assertTrue(clap_h.is_file())

        # Symlinked parent dir resolving to the same directory is also refused.
        alias = self.fx.base / "neutral-alias"
        os.symlink(self.fx.neutral, alias)
        out, err_buf = io.StringIO(), io.StringIO()
        argv = ["--native-root", str(alias), "--sdk-root", str(self.fx.sdk),
                "--neutral-source", str(self.fx.neutral), "--manifest", str(self.fx.manifest),
                "--package", "clap", "--replace"]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err_buf):
            code = sln.main(argv)
        self.assertEqual(code, 1)
        self.assertIn("same directory", err_buf.getvalue())
        self.assertTrue(clap_h.is_file())

    def test_invalid_receipt_elf_entries_give_fix_hint(self):
        prefix = self.fx.sdk / "ffmpeg-lgpl-9.1-linux-x86_64"
        receipt_path = prefix / "build-receipt.json"
        base_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))

        cases = [
            ("non-dict int", 123),
            ("non-dict list", ["lib/libavcodec.so.63"]),
            ("absolute path", {"/bin/sh": {}}),
            ("parent traversal", {"../outside": {}}),
            ("unlisted file", {"lib/missing.so": {}}),
            ("listed symlink", {"lib/libavcodec.so": {}}),
        ]
        for label, bad_elf in cases:
            with self.subTest(label):
                bad = dict(base_receipt, elf=bad_elf)
                receipt_path.write_text(json.dumps(bad), encoding="utf-8")
                code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
                self.assertEqual(code, 1, f"{label}: expected exit 1, stderr={err!r}")
                self.assertIn("native/build/build-ffmpeg-lgpl.sh", err, label)
                self.assertFalse((self.fx.native / "ffmpeg-lgpl-9.1").exists(), label)

    def test_replace_handles_non_directory_dest_and_file_leftovers(self):
        self.fx.native.mkdir(parents=True, exist_ok=True)
        dest = self.fx.native / "lldb-dap-23.1.7"
        dest.write_text("not a directory\n", encoding="utf-8")

        # Without --replace, regular file dest is refused and preserved.
        code, _, err = self.fx.run("--package", "lldb-dap")
        self.assertEqual(code, 1)
        self.assertIn("--replace", err)
        self.assertTrue(dest.is_file())

        # File leftovers matching this pid's staging/old names are also cleaned up.
        pid = os.getpid()
        stale_tmp = self.fx.native / f".lldb-dap-23.1.7.staging-{pid}"
        stale_old = self.fx.native / f".lldb-dap-23.1.7.old-{pid}"
        stale_tmp.write_text("stale tmp\n", encoding="utf-8")
        stale_old.write_text("stale old\n", encoding="utf-8")

        code, out, err = self.fx.run("--package", "lldb-dap", "--replace")
        self.assertEqual(code, 0, err)
        self.assertIn("lldb-dap: replaced", out)
        self.assertTrue((dest / "bin" / "lldb-dap").is_file())
        self.assertFalse(stale_tmp.exists())
        self.assertFalse(stale_old.exists())

    def test_neutral_escaping_symlink_hint_names_native_deps_fetch(self):
        clap = self.fx.neutral / "clap-1.2.11"
        for name, target in (("escape", "../../outside"), ("abs", "/etc/hosts")):
            link = clap / "include" / name
            os.symlink(target, link)
            try:
                code, _, err = self.fx.run("--package", "clap")
                self.assertEqual(code, 1)
                self.assertIn("native_deps.py fetch clap", err)
                self.assertIn("--neutral-source", err)
                self.assertNotIn("build-all.sh", err)
            finally:
                link.unlink()

    def test_extra_non_sdk_bridge_file_is_detected_and_not_deleted_silently(self):
        code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 0, err)
        bridge = self.fx.native / "ffmpeg-lgpl-9.1" / "lib" / "libocio_c_bridge.so"
        bridge.write_bytes(ELF)

        # Rerun without --replace must refuse and keep the bridge file intact.
        code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 1)
        self.assertIn("lib/libocio_c_bridge.so", err)
        self.assertIn("--forge", err)
        self.assertIn("FORGE_OCIO_BRIDGE_DIR", err)
        self.assertIn("--replace", err)
        self.assertEqual(bridge.read_bytes(), ELF)

        # --dry-run without --replace also refuses and leaves the file alone.
        code, _, err = self.fx.run("--package", "ffmpeg-lgpl", "--dry-run")
        self.assertEqual(code, 1)
        self.assertIn("lib/libocio_c_bridge.so", err)
        self.assertTrue(bridge.is_file())

        # --dry-run --replace reports what would be discarded without deleting it.
        code, out, err = self.fx.run("--package", "ffmpeg-lgpl", "--dry-run", "--replace")
        self.assertEqual(code, 0, err)
        self.assertIn("would replace", out)
        self.assertIn("lib/libocio_c_bridge.so", out)
        self.assertTrue(bridge.is_file())

        # Explicit --replace succeeds and names the discarded extra file.
        code, out, err = self.fx.run("--package", "ffmpeg-lgpl", "--replace")
        self.assertEqual(code, 0, err)
        self.assertIn("replaced", out)
        self.assertIn("lib/libocio_c_bridge.so", out)
        self.assertFalse(bridge.exists())

    def test_sdk_upgrade_removing_old_file_restages_cleanly_while_guarding_extra_files(self):
        code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 0, err)

        # Rebuild SDK removing include/libavcodec/avcodec.h and adding lib/libswscale.so.10.
        prefix = self.fx.sdk / "ffmpeg-lgpl-9.1-linux-x86_64"
        (prefix / "include" / "libavcodec" / "avcodec.h").unlink()
        (prefix / "lib" / "libswscale.so.10").write_bytes(ELF)
        receipt = json.loads((prefix / "build-receipt.json").read_text(encoding="utf-8"))
        receipt["files"] = [e for e in receipt["files"] if e["path"] != "include/libavcodec/avcodec.h"]
        receipt["files"].append({"path": "lib/libswscale.so.10", "kind": "file", "size": len(ELF)})
        (prefix / "build-receipt.json").write_text(json.dumps(receipt), encoding="utf-8")

        # First, plant an extra bridge file: upgrade must refuse and report only the extra bridge file.
        bridge = self.fx.native / "ffmpeg-lgpl-9.1" / "lib" / "libcustom_bridge.so"
        bridge.write_bytes(ELF)
        code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 1)
        self.assertIn("lib/libcustom_bridge.so", err)
        self.assertNotIn("avcodec.h", err)
        self.assertTrue(bridge.is_file())

        # Remove the bridge file: now the SDK upgrade (with a removed old SDK file) restages without --replace.
        bridge.unlink()
        code, out, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 0, err)
        self.assertIn("ffmpeg-lgpl: replaced", out)
        self.assertFalse((self.fx.native / "ffmpeg-lgpl-9.1" / "include" / "libavcodec" / "avcodec.h").exists())
        self.assertTrue((self.fx.native / "ffmpeg-lgpl-9.1" / "lib" / "libswscale.so.10").is_file())

    def test_receipt_marker_symlink_or_file_is_refused_without_touching_sdk(self):
        prefix = self.fx.sdk / "ffmpeg-lgpl-9.1-linux-x86_64"
        elf_path = prefix / "lib" / "libavcodec.so.63"
        receipt_path = prefix / "build-receipt.json"
        base_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        staged_dir = self.fx.native / "ffmpeg-lgpl-9.1"

        # Case 1: receipt lists STAGE_MARKER as an in-tree symlink to the SDK ELF.
        with self.subTest("receipt symlink to ELF"):
            marker_link = prefix / sln.STAGE_MARKER
            os.symlink("lib/libavcodec.so.63", marker_link)
            try:
                bad = dict(base_receipt, files=list(base_receipt["files"]) + [
                    {"path": sln.STAGE_MARKER, "kind": "symlink", "target": "lib/libavcodec.so.63"},
                ])
                receipt_path.write_text(json.dumps(bad), encoding="utf-8")
                code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
                self.assertEqual(elf_path.read_bytes(), ELF)
                self.assertEqual(code, 1, f"expected refusal, stderr={err!r}")
                self.assertIn("native/build/build-ffmpeg-lgpl.sh", err)
                self.assertIn(sln.STAGE_MARKER, err)
                self.assertFalse(staged_dir.exists())
            finally:
                if staged_dir.exists():
                    shutil.rmtree(staged_dir)
                marker_link.unlink()
                elf_path.write_bytes(ELF)
                receipt_path.write_text(json.dumps(base_receipt), encoding="utf-8")

        # Case 2: receipt lists STAGE_MARKER (plain or ./-prefixed) as a regular file.
        sentinel = b"sdk-marker-sentinel\n"
        for rel in (sln.STAGE_MARKER, f"./{sln.STAGE_MARKER}"):
            with self.subTest(f"receipt file {rel}"):
                (prefix / sln.STAGE_MARKER).write_bytes(sentinel)
                try:
                    bad = dict(base_receipt, files=list(base_receipt["files"]) + [
                        {"path": rel, "kind": "file", "size": len(sentinel)},
                    ])
                    receipt_path.write_text(json.dumps(bad), encoding="utf-8")
                    code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
                    self.assertEqual((prefix / sln.STAGE_MARKER).read_bytes(), sentinel)
                    self.assertEqual(code, 1, f"{rel}: expected refusal, stderr={err!r}")
                    self.assertIn("native/build/build-ffmpeg-lgpl.sh", err)
                    self.assertFalse(staged_dir.exists())
                finally:
                    if staged_dir.exists():
                        shutil.rmtree(staged_dir)
                    (prefix / sln.STAGE_MARKER).unlink()
                    receipt_path.write_text(json.dumps(base_receipt), encoding="utf-8")

        # Case 3: _materialize itself refuses to write the marker through an existing symlink or file.
        with self.subTest("materialize symlink defense-in-depth"):
            pkg = next(p for p in sln.load_packages(self.fx.manifest) if p.id == "ffmpeg-lgpl")
            plan = sln.Plan(
                package=pkg,
                source=prefix,
                receipt_sha256="0" * 64,
                entries=(
                    {"path": "lib/libavcodec.so.63", "kind": "file", "size": len(ELF)},
                    {"path": sln.STAGE_MARKER, "kind": "symlink", "target": "lib/libavcodec.so.63"},
                ),
            )
            tmp = self.fx.base / "materialize-probe"
            try:
                with self.assertRaises(OSError):
                    sln._materialize(plan, tmp)
                self.assertEqual(elf_path.read_bytes(), ELF)
            finally:
                elf_path.write_bytes(ELF)

    def test_legacy_four_key_marker_upgrade_uses_prior_receipt(self):
        code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 0, err)

        # Rewrite stage marker to the legacy 4-key format (no "files" key).
        dest = self.fx.native / "ffmpeg-lgpl-9.1"
        marker_path = dest / sln.STAGE_MARKER
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        marker.pop("files", None)
        marker_path.write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")

        # Rerun before SDK change is still up to date.
        code, out, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 0, err)
        self.assertIn("up to date", out)

        # Upgrade SDK via atomic replacement (unlink/replace receipt so dest's prior receipt inode stays intact).
        prefix = self.fx.sdk / "ffmpeg-lgpl-9.1-linux-x86_64"
        (prefix / "include" / "libavcodec" / "avcodec.h").unlink()
        (prefix / "lib" / "libswscale.so.10").write_bytes(ELF)
        receipt_path = prefix / "build-receipt.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt["files"] = [e for e in receipt["files"] if e["path"] != "include/libavcodec/avcodec.h"]
        receipt["files"].append({"path": "lib/libswscale.so.10", "kind": "file", "size": len(ELF)})
        receipt_path.unlink()
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

        # With an extra bridge file, legacy fallback reads the prior receipt: reports only the bridge file.
        bridge = dest / "lib" / "liblegacy_bridge.so"
        bridge.write_bytes(ELF)
        code, _, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 1)
        self.assertIn("lib/liblegacy_bridge.so", err)
        self.assertNotIn("avcodec.h", err)
        self.assertTrue(bridge.is_file())

        # Remove bridge file: upgrade restages cleanly using the prior receipt and writes "files" into marker.
        bridge.unlink()
        code, out, err = self.fx.run("--package", "ffmpeg-lgpl")
        self.assertEqual(code, 0, err)
        self.assertIn("ffmpeg-lgpl: replaced", out)
        self.assertFalse((dest / "include" / "libavcodec" / "avcodec.h").exists())
        self.assertTrue((dest / "lib" / "libswscale.so.10").is_file())
        upgraded_marker = json.loads(marker_path.read_text(encoding="utf-8"))
        self.assertIn("lib/libswscale.so.10", upgraded_marker["files"])


if __name__ == "__main__":
    unittest.main()
