"""Tests for scripts/stage_linux_native.py using temporary SDK, neutral and Forge trees."""

import sys

sys.dont_write_bytecode = True

import contextlib
import errno
import importlib.util
import io
import json
import os
from pathlib import Path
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

    def make_sdk(self, pkg, name, version, files, links, *, elf=(), platform="linux-x86_64"):
        prefix = self.sdk / name
        entries = []
        for rel, data in files.items():
            (prefix / rel).parent.mkdir(parents=True, exist_ok=True)
            (prefix / rel).write_bytes(data)
            entries.append({"path": rel, "kind": "file", "mode": "0644", "size": len(data)})
        for rel, target in links.items():
            (prefix / rel).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(target, prefix / rel)
            entries.append({"path": rel, "kind": "symlink", "target": target})
        receipt = {"package": pkg, "version": version, "platform": platform, "files": entries,
                   "elf": {rel: {} for rel in elf}}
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


class StageLinuxNative(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))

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


if __name__ == "__main__":
    unittest.main()
