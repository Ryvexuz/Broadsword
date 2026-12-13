"""Unit tests for scripts/native_deps.py (offline, temp-dir isolated, zero skips).

Run:
  python -I scripts/test_native_deps.py -v
"""

import sys

sys.dont_write_bytecode = True

import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPT = HERE / "native_deps.py"

SPEC = importlib.util.spec_from_file_location("native_deps", SCRIPT)
MOD = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules["native_deps"] = MOD
SPEC.loader.exec_module(MOD)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _make_zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _make_tar_gz_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data in entries.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _make_tar_zst_bytes(entries: dict[str, bytes], *, symlinks: dict[str, str] | None = None) -> bytes:
    tar_bin = MOD._find_tar_bin()
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        raw_tar = td_path / "payload.tar"
        zst_tar = td_path / "payload.tar.zst"
        with tarfile.open(raw_tar, mode="w") as tf:
            for name, data in entries.items():
                info = tarfile.TarInfo(name=name)
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
            if symlinks:
                for link_name, target in symlinks.items():
                    info = tarfile.TarInfo(name=link_name)
                    info.type = tarfile.SYMTYPE
                    info.linkname = target
                    tf.addfile(info)
        res = subprocess.run(
            [tar_bin, "--zstd", "-cf", str(zst_tar), "-C", str(td_path), raw_tar.name],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            pass
        # Create proper zstd-compressed tar directly from a staging tree (or tar entries via @raw_tar)
        tree = td_path / "tree"
        tree.mkdir()
        # Use bsdtar `@archive` syntax so slip paths like `../outside.txt` and symlinks are preserved verbatim
        res2 = subprocess.run(
            [tar_bin, "--zstd", "-cf", str(zst_tar), f"@{raw_tar}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res2.returncode != 0:
            raise RuntimeError(f"failed to create .tar.zst fixture: {res2.stderr}")
        return zst_tar.read_bytes()


def _make_conda_bytes(
    pkg_entries: dict[str, bytes],
    info_entries: dict[str, bytes] | None = None,
) -> bytes:
    pkg_zst = _make_tar_zst_bytes(pkg_entries)
    zip_entries: dict[str, bytes] = {"pkg-fixture-1.0-0.tar.zst": pkg_zst}
    if info_entries is not None:
        zip_entries["info-fixture-1.0-0.tar.zst"] = _make_tar_zst_bytes(info_entries)
    return _make_zip_bytes(zip_entries)


class NativeDepsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "native").mkdir(parents=True)
        (self.root / "shared" / "native").mkdir(parents=True)
        (self.root / "scratch").mkdir(parents=True)
        self._write_broadsword_toml()

    def _write_broadsword_toml(self, overrides: dict[str, str] | None = None):
        cfg = {
            "root": ".",
            "native_dir": "shared/native",
            "native_manifest": "native/manifest.toml",
            "native_ffmpeg_dir": "shared/native/ffmpeg-lgpl-9.1",
            "native_ocio_dir": "shared/native/opencolorio-2.6.0",
            "native_clap_dir": "shared/native/clap-1.2.11",
            "native_lldb_dap_dir": "shared/native/lldb-dap-23.1.7",
            "native_occt_dir": "shared/native/occt-8.0.2",
            "native_proj_gdal_dir": "shared/native/proj-gdal-3.13.3",
            "native_usd_fixtures_dir": "shared/native/openusd-fixtures",
            "native_openusd_dir": "shared/native/openusd-26.08",
            "native_oidn_dir": "shared/native/oidn-2.5.1",
            "native_embree_dir": "shared/native/embree-4.5.0",
        }
        if overrides:
            cfg.update(overrides)
        lines = [f"{k} = {json.dumps(v)}\n" for k, v in cfg.items()]
        (self.root / "broadsword.toml").write_text("".join(lines), encoding="utf-8")

    def _write_manifest(self, body: str):
        (self.root / "native" / "manifest.toml").write_text(body, encoding="utf-8")

    def _valid_pkg_toml(
        self,
        *,
        pkg_id: str = "clap",
        version: str = "1.2.11",
        lic: str = "MIT",
        linkage: str = "header-only",
        url: str = "https://example.invalid/clap.zip",
        sha256: str = "a" * 64,
        rel_dir: str = "shared/native/clap-1.2.11",
        strip_prefix: str = "clap-1.2.11",
        broadsword_key: str = "native_clap_dir",
        license_files: list[str] | None = None,
        required_paths: list[str] | None = None,
        include_paths: list[str] | None = None,
        optional: bool | None = None,
    ) -> str:
        lic_list = json.dumps(license_files if license_files is not None else ["LICENSE"])
        req_list = json.dumps(required_paths if required_paths is not None else ["include/clap/clap.h"])
        extra = f"include_paths = {json.dumps(include_paths)}\n" if include_paths is not None else ""
        if optional is not None:
            extra += f"optional = {'true' if optional else 'false'}\n"
        return (
            "schema_version = 1\n\n"
            "[[packages]]\n"
            f"id = {json.dumps(pkg_id)}\n"
            f"version = {json.dumps(version)}\n"
            f"license = {json.dumps(lic)}\n"
            f"linkage = {json.dumps(linkage)}\n"
            f"broadsword_key = {json.dumps(broadsword_key)}\n"
            f"url = {json.dumps(url)}\n"
            f"sha256 = {json.dumps(sha256)}\n"
            f"rel_dir = {json.dumps(rel_dir)}\n"
            f"strip_prefix = {json.dumps(strip_prefix)}\n"
            f"{extra}"
            f"license_files = {lic_list}\n"
            f"required_paths = {req_list}\n"
        )

    def test_repo_manifest_and_config_verify_cleanly(self):
        manifest = MOD.verify_manifest(root=ROOT)
        ids = [p.id for p in manifest.packages]
        self.assertEqual(
            ids,
            [
                "ffmpeg-lgpl",
                "clap",
                "lldb-dap",
                "opencolorio",
                "occt",
                "proj-gdal",
                "openusd-fixtures",
                "openusd-native",
                "oidn",
                "embree",
            ],
        )
        self.assertEqual(manifest.config_native_dirs["native_ocio_dir"], "shared/native/opencolorio-2.6.0")
        self.assertEqual(manifest.config_native_dirs["native_occt_dir"], "shared/native/occt-8.0.2")
        self.assertEqual(manifest.config_native_dirs["native_proj_gdal_dir"], "shared/native/proj-gdal-3.13.3")
        self.assertEqual(manifest.config_native_dirs["native_usd_fixtures_dir"], "shared/native/openusd-fixtures")
        self.assertEqual(manifest.config_native_dirs["native_openusd_dir"], "shared/native/openusd-26.08")
        self.assertEqual(manifest.config_native_dirs["native_oidn_dir"], "shared/native/oidn-2.5.1")
        self.assertEqual(manifest.config_native_dirs["native_embree_dir"], "shared/native/embree-4.5.0")
        opt_map = {p.id: p.optional for p in manifest.packages}
        self.assertTrue(opt_map["openusd-native"])
        self.assertTrue(opt_map["oidn"])
        self.assertTrue(opt_map["embree"])
        self.assertFalse(opt_map["openusd-fixtures"])

    def test_gpl_and_unknown_licenses_rejected(self):
        for bad_lic in (
            "GPL-3.0",
            "GPL-2.0-or-later",
            "AGPL-3.0-only",
            "LGPL-2.1-with-GPL",
            "GPL-2.0-or-later OR FIPL-1.0",
            "GPL-2.0-only OR FTL",
            "Proprietary",
        ):
            with self.subTest(license=bad_lic):
                self._write_manifest(
                    self._valid_pkg_toml(lic=bad_lic, linkage="dynamic-permissive")
                )
                with self.assertRaises(MOD.NativeDepsError):
                    MOD.verify_manifest(root=self.root)

    def test_newly_allowlisted_permissive_licenses_accepted(self):
        new_permissive = (
            "BSD-2-Clause",
            "Zlib",
            "zlib-acknowledgement",
            "0BSD",
            "ISC",
            "HPND",
            "blessing",
            "curl",
            "bzip2-1.0.6",
            "IJG",
            "TOST-1.0",
            "MPL-1.1",
            "MPL-2.0",
            "BSL-1.0",
            "FTL",
            "FIPL-1.0",
            "IJG AND BSD-3-Clause AND Zlib",
            "Apache-2.0 OR BSD-3-Clause",
        )
        for lic in new_permissive:
            with self.subTest(license=lic):
                self._write_manifest(
                    self._valid_pkg_toml(lic=lic, linkage="dynamic-permissive")
                )
                mf = MOD.verify_manifest(root=self.root)
                self.assertEqual(mf.packages[0].license, lic)

    def test_static_or_non_dynamic_lgpl_rejected(self):
        for bad_linkage in ("static", "static-lgpl", "header-only", "dynamic-permissive", "tool-process"):
            for lgpl in ("LGPL-2.1", "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0", "LGPL-3.0-or-later"):
                with self.subTest(license=lgpl, linkage=bad_linkage):
                    self._write_manifest(
                        self._valid_pkg_toml(
                            pkg_id="ffmpeg-lgpl",
                            broadsword_key="native_ffmpeg_dir",
                            rel_dir="shared/native/ffmpeg-lgpl-9.1",
                            lic=lgpl,
                            linkage=bad_linkage,
                        )
                    )
                    with self.assertRaises(MOD.NativeDepsError):
                        MOD.verify_manifest(root=self.root)

    def test_dynamic_lgpl_accepted_for_lgpl_licenses(self):
        for lgpl in ("LGPL-2.1", "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0", "LGPL-3.0-or-later"):
            with self.subTest(license=lgpl):
                self._write_manifest(
                    self._valid_pkg_toml(
                        pkg_id="ffmpeg-lgpl",
                        broadsword_key="native_ffmpeg_dir",
                        rel_dir="shared/native/ffmpeg-lgpl-9.1",
                        lic=lgpl,
                        linkage="dynamic-lgpl",
                    )
                )
                mf = MOD.verify_manifest(root=self.root)
                self.assertEqual(mf.packages[0].license, lgpl)

    def test_path_traversal_and_containment_rejected(self):
        bad_rel_dirs = [
            "../outside",
            "shared/native/../../evil",
            "/shared/native/clap-1.2.11",
            "C:/shared/native/clap-1.2.11",
            "shared\\native\\clap-1.2.11",
            "other/clap-1.2.11",
            "shared/native",
            ".",
            "",
        ]
        for bad in bad_rel_dirs:
            with self.subTest(rel_dir=bad):
                self._write_manifest(self._valid_pkg_toml(rel_dir=bad, broadsword_key=""))
                with self.assertRaises(MOD.NativeDepsError):
                    MOD.verify_manifest(root=self.root)

        for bad_req in ("../secret", "/abs.h", "C:/x.h", "include\\clap.h", ""):
            with self.subTest(required_path=bad_req):
                self._write_manifest(self._valid_pkg_toml(required_paths=[bad_req]))
                with self.assertRaises(MOD.NativeDepsError):
                    MOD.verify_manifest(root=self.root)

        self._write_broadsword_toml({"native_dir": "../escape"})
        self._write_manifest(self._valid_pkg_toml())
        with self.assertRaises(MOD.NativeDepsError):
            MOD.verify_manifest(root=self.root)

    def test_checksum_validation_rejects_mismatch_and_cleans_up(self):
        archive_bytes = _make_zip_bytes({
            "clap-1.2.11/LICENSE": b"MIT License\n",
            "clap-1.2.11/include/clap/clap.h": b"#pragma once\n",
        })
        archive_path = self.root / "scratch" / "clap.zip"
        archive_path.write_bytes(archive_bytes)
        wrong_sha = "0" * 64
        self._write_manifest(
            self._valid_pkg_toml(url=archive_path.as_uri(), sha256=wrong_sha)
        )
        mf = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        with self.assertRaises(MOD.NativeDepsError) as ctx:
            MOD.fetch_package(mf, mf.packages[0])
        self.assertIn("SHA-256 mismatch", str(ctx.exception))
        self.assertFalse((self.root / "shared" / "native" / "clap-1.2.11").exists())

    def test_fetch_stages_verifies_required_paths_and_caches(self):
        archive_bytes = _make_zip_bytes({
            "clap-1.2.11/LICENSE": b"MIT License\n",
            "clap-1.2.11/include/clap/clap.h": b"#pragma once\n",
        })
        archive_path = self.root / "scratch" / "clap.zip"
        archive_path.write_bytes(archive_bytes)
        sha = _sha256_bytes(archive_bytes)
        self._write_manifest(
            self._valid_pkg_toml(url=archive_path.as_uri(), sha256=sha)
        )
        mf = MOD.verify_manifest(root=self.root, allow_local_urls=True)

        msg1 = MOD.fetch_package(mf, mf.packages[0])
        self.assertIn("staged", msg1)
        staged = self.root / "shared" / "native" / "clap-1.2.11"
        self.assertTrue((staged / "LICENSE").is_file())
        self.assertTrue((staged / "include" / "clap" / "clap.h").is_file())
        self.assertTrue((staged / MOD.RECEIPT_NAME).is_file())

        msg2 = MOD.fetch_package(mf, mf.packages[0])
        self.assertIn("cached", msg2)

        rows = MOD.package_status(mf)
        self.assertEqual(rows[0]["state"], "staged")
        self.assertGreaterEqual(rows[0]["size_mb"], 0.0)

    def _stage_local_clap(self):
        archive = self.root / "scratch" / "clap.zip"
        archive.write_bytes(_make_zip_bytes({
            "clap-1.2.11/LICENSE": b"MIT\n",
            "clap-1.2.11/include/clap/clap.h": b"version 1.2.11",
            "clap-1.2.11/include/clap/extra.h": b"extra",
        }))
        self._write_manifest(self._valid_pkg_toml(
            url=archive.as_uri(), sha256=_sha256_bytes(archive.read_bytes())
        ))
        manifest = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        pkg = manifest.packages[0]
        MOD.fetch_package(manifest, pkg)
        self.assertEqual(MOD.package_status(manifest)[0]["state"], "staged")
        return manifest, pkg, self.root / pkg.rel_dir

    def test_same_length_license_header_and_extra_changes_require_verified_restage(self):
        manifest, pkg, target = self._stage_local_clap()
        for name, altered in [
            ("LICENSE", b"GPL\n"),
            ("include/clap/clap.h", b"version 1.2.10"),
            ("include/clap/extra.h", b"other"),
        ]:
            with self.subTest(name=name):
                original = (target / name).read_bytes()
                self.assertEqual(len(original), len(altered))
                (target / name).write_bytes(altered)
                self.assertNotEqual(MOD.package_status(manifest)[0]["state"], "staged")
                self.assertFalse(MOD._receipt_matches(target, pkg))
                self.assertIn("staged", MOD.fetch_package(manifest, pkg))
                self.assertEqual((target / name).read_bytes(), original)

    def test_added_and_missing_files_fail_even_outside_required_paths(self):
        manifest, pkg, target = self._stage_local_clap()
        extra = target / "include/clap/extra.h"
        extra.unlink()
        self.assertFalse(MOD._receipt_matches(target, pkg))
        extra.write_bytes(b"extra")
        self.assertTrue(MOD._receipt_matches(target, pkg))
        extra.with_suffix(".bak").write_bytes(b"extra")
        self.assertNotEqual(MOD.package_status(manifest)[0]["state"], "staged")

    def test_health_check_changing_verified_bytes_cannot_publish_new_receipt(self):
        manifest, pkg, target = self._stage_local_clap()
        receipt = (target / MOD.RECEIPT_NAME).read_bytes()

        def modify(staging: Path):
            (staging / "LICENSE").write_bytes(b"GPL\n")

        with self.assertRaisesRegex(MOD.NativeDepsError, "SHA-256 mismatch"):
            MOD.fetch_package(manifest, pkg, force=True, health_check=modify)
        self.assertEqual((target / "LICENSE").read_bytes(), b"MIT\n")
        self.assertEqual((target / MOD.RECEIPT_NAME).read_bytes(), receipt)

    def test_unreadable_or_malformed_receipts_fail_closed(self):
        manifest, pkg, target = self._stage_local_clap()
        path = target / MOD.RECEIPT_NAME
        original = path.read_bytes()
        path.unlink()
        self.assertFalse(MOD._receipt_matches(target, pkg))
        for bad in (b"[]", b"null", b"\xff", b"{", b'{"version":"bad",' + original[1:]):
            with self.subTest(receipt=bad[:15]):
                path.write_bytes(bad)
                self.assertFalse(MOD._receipt_matches(target, pkg))
                self.assertNotEqual(MOD.package_status(manifest)[0]["state"], "staged")

    def test_receipt_must_match_version_path_origin_and_archive_pin(self):
        manifest, pkg, target = self._stage_local_clap()
        path = target / MOD.RECEIPT_NAME
        original = json.loads(path.read_bytes())
        for key, value in (("version", "1.2.10"), ("rel_dir", "shared/native/other"),
                           ("url", "https://example.invalid/other.zip"), ("sha256", "0" * 64),
                           ("exclude_paths", 1), ("files_sha256", [])):
            with self.subTest(key=key):
                path.write_text(json.dumps({**original, key: value}), encoding="utf-8")
                self.assertFalse(MOD._receipt_matches(target, pkg))
                self.assertNotEqual(MOD.package_status(manifest)[0]["state"], "staged")

    def test_legacy_receipt_is_unverified_and_cannot_be_upgraded_by_sanitize(self):
        manifest, pkg, target = self._stage_local_clap()
        path = target / MOD.RECEIPT_NAME
        legacy = json.dumps({
            "id": "clap", "version": "1.2.11", "license": "MIT", "linkage": "header-only",
            "rel_dir": "shared/native/clap-1.2.11", "url": pkg.url, "sha256": pkg.sha256,
        }).encode()
        path.write_bytes(legacy)
        self.assertIn("unverified", MOD.package_status(manifest)[0]["state"])
        with self.assertRaises(MOD.NativeDepsError):
            MOD.sanitize_staged_package(manifest, pkg)
        self.assertEqual(path.read_bytes(), legacy)

    def test_empty_config_path_cannot_report_an_existing_package_staged(self):
        self._stage_local_clap()
        self._write_broadsword_toml({"native_clap_dir": ""})
        changed = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        self.assertIn("unstaged", MOD.package_status(changed)[0]["state"])

    def test_changed_extraction_recipe_invalidates_unchanged_archive(self):
        manifest, pkg, target = self._stage_local_clap()
        for field in ('strip_prefix = "other"', 'include_paths = ["LICENSE"]',
                      'info_paths = ["info/licenses/other"]'):
            with self.subTest(field=field):
                original = self._valid_pkg_toml(url=pkg.url, sha256=pkg.sha256)
                if field.startswith("strip_prefix"):
                    original = original.replace('strip_prefix = "clap-1.2.11"', field)
                else:
                    original += field + "\n"
                self._write_manifest(original)
                changed = MOD.verify_manifest(root=self.root, allow_local_urls=True)
                self.assertEqual(MOD.package_status(changed)[0]["state"], "stale")
                self.assertFalse(MOD._receipt_matches(target, changed.packages[0]))
        self.assertEqual(MOD.package_status(manifest)[0]["state"], "staged")

    def test_sanitize_cannot_reseal_changed_bytes_or_run_health_checks_on_them(self):
        manifest, pkg, target = self._stage_local_clap()
        receipt = (target / MOD.RECEIPT_NAME).read_bytes()
        (target / "LICENSE").write_bytes(b"GPL\n")
        (target / "bin").mkdir()
        (target / "bin/gendef.exe").write_bytes(b"forbidden")
        with self.assertRaises(MOD.NativeDepsError):
            MOD.sanitize_staged_package(manifest, pkg, health_check=lambda _: self.fail("unsafe check"))
        self.assertEqual((target / MOD.RECEIPT_NAME).read_bytes(), receipt)
        self.assertEqual((target / "bin/gendef.exe").read_bytes(), b"forbidden")

    def test_missing_required_path_or_zip_slip_fails_closed(self):
        # Missing required header after extraction fails staging
        incomplete = _make_zip_bytes({"clap-1.2.11/LICENSE": b"MIT\n"})
        inc_path = self.root / "scratch" / "incomplete.zip"
        inc_path.write_bytes(incomplete)
        self._write_manifest(
            self._valid_pkg_toml(url=inc_path.as_uri(), sha256=_sha256_bytes(incomplete))
        )
        mf = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        with self.assertRaises(MOD.NativeDepsError) as ctx:
            MOD.fetch_package(mf, mf.packages[0])
        self.assertIn("missing required/license files", str(ctx.exception))
        self.assertFalse((self.root / "shared" / "native" / "clap-1.2.11").exists())

        # Zip-slip member fails extraction
        slip_zip = _make_zip_bytes({"../outside.txt": b"pwned"})
        slip_path = self.root / "scratch" / "slip.zip"
        slip_path.write_bytes(slip_zip)
        with tempfile.TemporaryDirectory() as dest:
            with self.assertRaises(MOD.NativeDepsError):
                MOD.extract_archive(slip_path, Path(dest), "")

        # Tar-slip member fails extraction
        slip_tar = _make_tar_gz_bytes({"clap-1.2.11/../../outside.txt": b"pwned"})
        tar_path = self.root / "scratch" / "slip.tar.gz"
        tar_path.write_bytes(slip_tar)
        with tempfile.TemporaryDirectory() as dest:
            with self.assertRaises(MOD.NativeDepsError):
                MOD.extract_archive(tar_path, Path(dest), "clap-1.2.11")

    @unittest.skipUnless(os.name == "nt" or shutil.which("zstd") is not None, "requires Windows bsdtar or zstd CLI")
    def test_tar_zst_extraction_include_paths_and_slip_symlink_rejection(self):
        zst_bytes = _make_tar_zst_bytes({
            "clang64/bin/liblzma-5.dll": b"MZ-liblzma",
            "clang64/bin/xz.exe": b"MZ-gpl-tool",
            "clang64/share/licenses/xz/COPYING.0BSD": b"0BSD license\n",
            "clang64/share/licenses/xz/COPYING.GPLv2": b"GPLv2 text\n",
        })
        zst_path = self.root / "scratch" / "xz.pkg.tar.zst"
        zst_path.write_bytes(zst_bytes)

        with tempfile.TemporaryDirectory() as dest:
            dest_p = Path(dest)
            MOD.extract_archive(
                zst_path,
                dest_p,
                "",
                include_paths=("clang64/bin/liblzma-5.dll", "clang64/share/licenses/xz/COPYING.0BSD"),
            )
            self.assertTrue((dest_p / "clang64" / "bin" / "liblzma-5.dll").is_file())
            self.assertTrue((dest_p / "clang64" / "share" / "licenses" / "xz" / "COPYING.0BSD").is_file())
            self.assertFalse((dest_p / "clang64" / "bin" / "xz.exe").exists())
            self.assertFalse((dest_p / "clang64" / "share" / "licenses" / "xz" / "COPYING.GPLv2").exists())

        # Traversal in .tar.zst rejected before extraction
        slip_zst = self.root / "scratch" / "slip.tar.zst"
        slip_zst.write_bytes(_make_tar_zst_bytes({"../evil.txt": b"nope"}))
        with tempfile.TemporaryDirectory() as dest:
            with self.assertRaises(MOD.NativeDepsError):
                MOD.extract_archive(slip_zst, Path(dest), "")

        # Symlink in .tar.zst rejected before extraction
        sym_zst = self.root / "scratch" / "sym.tar.zst"
        sym_zst.write_bytes(_make_tar_zst_bytes({"a.txt": b"ok"}, symlinks={"escape": "../secret"}))
        with tempfile.TemporaryDirectory() as dest:
            with self.assertRaises(MOD.NativeDepsError):
                MOD.extract_archive(sym_zst, Path(dest), "")

    @unittest.skipUnless(os.name == "nt" or shutil.which("zstd") is not None, "requires Windows bsdtar or zstd CLI")
    def test_conda_extraction_and_info_license_staging(self):
        conda_bytes = _make_conda_bytes(
            {
                "Library/bin/geos_c.dll": b"MZ-geos",
                "Library/include/geos_c.h": b"/* geos */",
            },
            {
                "info/licenses/COPYING": b"LGPL-2.1-only\n",
                "info/recipe/ignored.txt": b"ignored\n",
            },
        )
        conda_path = self.root / "scratch" / "geos-3.15.1.conda"
        conda_path.write_bytes(conda_bytes)

        with tempfile.TemporaryDirectory() as dest:
            dest_p = Path(dest)
            MOD.extract_archive(
                conda_path,
                dest_p,
                "",
                info_paths=("info/licenses/COPYING",),
                comp_id="geos",
            )
            self.assertTrue((dest_p / "Library" / "bin" / "geos_c.dll").is_file())
            self.assertTrue((dest_p / "licenses" / "geos" / "COPYING").is_file())
            self.assertFalse((dest_p / "licenses" / "geos" / "recipe" / "ignored.txt").exists())

        # Conda archive containing tar.zst slip is rejected
        bad_conda = self.root / "scratch" / "bad.conda"
        bad_conda.write_bytes(_make_conda_bytes({"../escape.dll": b"bad"}))
        with tempfile.TemporaryDirectory() as dest:
            with self.assertRaises(MOD.NativeDepsError):
                MOD.extract_archive(bad_conda, Path(dest), "")

    @unittest.skipUnless(os.name == "nt" or shutil.which("zstd") is not None, "requires Windows bsdtar or zstd CLI")
    def test_bundle_staging_receipt_and_stale_detection(self):
        c1 = _make_conda_bytes(
            {"Library/bin/proj_9.dll": b"MZ-proj"},
            {"info/licenses/COPYING": b"MIT\n"},
        )
        c2 = _make_conda_bytes(
            {"Library/bin/geos_c.dll": b"MZ-geos"},
            {"info/licenses/COPYING": b"LGPL-2.1-only\n"},
        )
        p1 = self.root / "scratch" / "proj.conda"
        p2 = self.root / "scratch" / "geos.conda"
        p1.write_bytes(c1)
        p2.write_bytes(c2)
        sha1 = _sha256_bytes(c1)
        sha2 = _sha256_bytes(c2)

        def bundle_toml(s1: str, s2: str, c2_lic: str = "LGPL-2.1-only", c2_link: str = "dynamic-lgpl", pkg_link: str = "dynamic-lgpl") -> str:
            return (
                "schema_version = 1\n\n"
                "[[packages]]\n"
                'id = "proj-gdal"\n'
                'version = "9.9.0-3.13.3"\n'
                'license = "LGPL-2.1-only"\n'
                f'linkage = {json.dumps(pkg_link)}\n'
                'broadsword_key = "native_proj_gdal_dir"\n'
                'rel_dir = "shared/native/proj-gdal-3.13.3"\n'
                'license_files = ["licenses/proj/COPYING", "licenses/geos/COPYING"]\n'
                'required_paths = ["Library/bin/proj_9.dll", "Library/bin/geos_c.dll"]\n'
                "components = [\n"
                f'  {{ id = "proj", version = "9.9.0", license = "MIT", linkage = "dynamic-permissive", url = {json.dumps(p1.as_uri())}, sha256 = {json.dumps(s1)}, info_paths = ["info/licenses/COPYING"] }},\n'
                f'  {{ id = "geos", version = "3.15.1", license = {json.dumps(c2_lic)}, linkage = {json.dumps(c2_link)}, url = {json.dumps(p2.as_uri())}, sha256 = {json.dumps(s2)}, info_paths = ["info/licenses/COPYING"] }},\n'
                "]\n"
            )

        # Permissive bundle cannot sneak in a dynamic-lgpl component
        self._write_manifest(
            bundle_toml(sha1, sha2, pkg_link="dynamic-permissive").replace(
                'license = "LGPL-2.1-only"', 'license = "MIT"', 1
            )
        )
        with self.assertRaises(MOD.NativeDepsError):
            MOD.verify_manifest(root=self.root, allow_local_urls=True)

        # Component checksum mismatch cleans up and fails
        self._write_manifest(bundle_toml(sha1, "0" * 64))
        mf_bad = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        with self.assertRaises(MOD.NativeDepsError) as ctx:
            MOD.fetch_package(mf_bad, mf_bad.packages[0])
        self.assertIn("SHA-256 mismatch", str(ctx.exception))
        self.assertFalse((self.root / "shared" / "native" / "proj-gdal-3.13.3").exists())

        # Valid bundle stages, writes component receipts, and caches
        self._write_manifest(bundle_toml(sha1, sha2))
        mf = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        msg1 = MOD.fetch_package(mf, mf.packages[0])
        self.assertIn("2 components", msg1)
        staged = self.root / "shared" / "native" / "proj-gdal-3.13.3"
        receipt = json.loads((staged / MOD.RECEIPT_NAME).read_text(encoding="utf-8"))
        self.assertEqual([c["sha256"] for c in receipt["components"]], [sha1, sha2])
        self.assertIn("cached", MOD.fetch_package(mf, mf.packages[0]))
        self.assertEqual(MOD.package_status(mf)[0]["state"], "staged")

        # The aggregate archive pin alone does not describe the extracted bundle.
        self._write_manifest(bundle_toml(sha1, sha2).replace(
            'id = "geos",', 'id = "geos", exclude_paths = ["Library/bin/*"],'
        ))
        changed = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        self.assertEqual(changed.packages[0].sha256, mf.packages[0].sha256)
        self.assertEqual(MOD.package_status(changed)[0]["state"], "stale")

        # Updating a component SHA-256 marks bundle stale and triggers re-fetch
        c2_new = _make_conda_bytes(
            {"Library/bin/geos_c.dll": b"MZ-geos-v2"},
            {"info/licenses/COPYING": b"LGPL-2.1-only\n"},
        )
        p2.write_bytes(c2_new)
        sha2_new = _sha256_bytes(c2_new)
        self._write_manifest(bundle_toml(sha1, sha2_new))
        mf_updated = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        self.assertEqual(MOD.package_status(mf_updated)[0]["state"], "stale")
        msg2 = MOD.fetch_package(mf_updated, mf_updated.packages[0])
        self.assertIn("staged", msg2)
        self.assertEqual((staged / "Library" / "bin" / "geos_c.dll").read_bytes(), b"MZ-geos-v2")

    def test_optional_package_fetch_and_strict_status_behavior(self):
        req_zip = _make_zip_bytes({
            "clap-1.2.11/LICENSE": b"MIT\n",
            "clap-1.2.11/include/clap/clap.h": b"#pragma once\n",
        })
        opt_zip = _make_zip_bytes({
            "usd-26.08/LICENSE": b"TOST-1.0\n",
            "usd-26.08/bin/usd.dll": b"MZ-usd\n",
        })
        req_path = self.root / "scratch" / "req.zip"
        opt_path = self.root / "scratch" / "opt.zip"
        req_path.write_bytes(req_zip)
        opt_path.write_bytes(opt_zip)
        req_sha = _sha256_bytes(req_zip)
        opt_sha = _sha256_bytes(opt_zip)

        manifest_body = (
            "schema_version = 1\n\n"
            "[[packages]]\n"
            'id = "clap"\n'
            'version = "1.2.11"\n'
            'license = "MIT"\n'
            'linkage = "header-only"\n'
            'broadsword_key = "native_clap_dir"\n'
            f'url = {json.dumps(req_path.as_uri())}\n'
            f'sha256 = {json.dumps(req_sha)}\n'
            'rel_dir = "shared/native/clap-1.2.11"\n'
            'strip_prefix = "clap-1.2.11"\n'
            'license_files = ["LICENSE"]\n'
            'required_paths = ["include/clap/clap.h"]\n\n'
            "[[packages]]\n"
            'id = "openusd-native"\n'
            'version = "26.08"\n'
            'license = "TOST-1.0"\n'
            'linkage = "dynamic-permissive"\n'
            "optional = true\n"
            'broadsword_key = "native_openusd_dir"\n'
            f'url = {json.dumps(opt_path.as_uri())}\n'
            f'sha256 = {json.dumps(opt_sha)}\n'
            'rel_dir = "shared/native/openusd-26.08"\n'
            'strip_prefix = "usd-26.08"\n'
            'license_files = ["LICENSE"]\n'
            'required_paths = ["bin/usd.dll"]\n'
        )
        self._write_manifest(manifest_body)
        mf = MOD.verify_manifest(root=self.root, allow_local_urls=True)

        # `fetch all` skips optional by default (test via main() with https:// URL + urlopen mock)
        from unittest import mock

        https_manifest = manifest_body.replace(
            req_path.as_uri(), "https://example.invalid/req.zip"
        ).replace(opt_path.as_uri(), "https://example.invalid/opt.zip")
        self._write_manifest(https_manifest)

        def fake_urlopen(req, timeout=180):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            payload = req_zip if url.endswith("/req.zip") else opt_zip
            return io.BytesIO(payload)

        with mock.patch.object(MOD, "urlopen", side_effect=fake_urlopen):
            self.assertEqual(MOD.main(["--root", str(self.root), "fetch", "all"]), 0)
            self.assertTrue((self.root / "shared" / "native" / "clap-1.2.11" / "include" / "clap" / "clap.h").is_file())
            self.assertFalse((self.root / "shared" / "native" / "openusd-26.08").exists())

            # `status --strict` passes when required is staged and optional is absent
            self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

            # Corrupt/partial optional directory MUST fail `status --strict` loudly
            opt_dir = self.root / "shared" / "native" / "openusd-26.08"
            opt_dir.write_bytes(b"not a directory")
            self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)
            opt_dir.unlink()
            opt_dir.mkdir(parents=True)
            (opt_dir / "LICENSE").write_text("partial\n", encoding="utf-8")
            self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)

            # Explicitly fetching optional package stages it cleanly and passes `status --strict`
            self.assertEqual(MOD.main(["--root", str(self.root), "fetch", "openusd-native"]), 0)
            self.assertTrue((opt_dir / "bin" / "usd.dll").is_file())
            self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

            (opt_dir / "bin/usd.dll").write_bytes(b"MZ-bad\n")
            self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)
            (opt_dir / "bin/usd.dll").write_bytes(b"MZ-usd\n")
            self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

            # Stale receipt on staged optional package also fails `status --strict`
            (opt_dir / MOD.RECEIPT_NAME).write_text("{}", encoding="utf-8")
            self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)

            # `fetch all --include-optional` re-stages the stale optional package cleanly
            self.assertEqual(
                MOD.main(["--root", str(self.root), "fetch", "all", "--include-optional"]),
                0,
            )
            self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

        # Invalid non-boolean `optional` value is rejected
        self._write_manifest(https_manifest.replace("optional = true", 'optional = "yes"'))
        with self.assertRaises(MOD.NativeDepsError):
            MOD.verify_manifest(root=self.root)

    def test_exclude_globs_strip_gpl_and_cross_arch_and_rollback_preserves_good_install(self):
        payload_v1 = _make_zip_bytes(
            {
                "pkg-1.0/LICENSE.TXT": b"Apache-2.0\n",
                "pkg-1.0/bin/lldb-dap.exe": b"v1-dap",
                "pkg-1.0/busybox/LICENSE.txt": b"GPLv2",
                "pkg-1.0/busybox/bin/busybox.exe": b"gpl",
                "pkg-1.0/bin/mingw32-make.exe": b"gplv3",
                "pkg-1.0/bin/aarch64-w64-mingw32-gcc.exe": b"cross",
                "pkg-1.0/aarch64-w64-mingw32/lib/liba.a": b"crosslib",
            }
        )
        archive_path = self.root / "scratch" / "lldb.zip"
        archive_path.write_bytes(payload_v1)
        sha_v1 = _sha256_bytes(payload_v1)

        manifest_toml = (
            "schema_version = 1\n\n"
            "[[packages]]\n"
            'id = "lldb-dap"\n'
            'version = "1.0"\n'
            'license = "Apache-2.0-with-LLVM-exception"\n'
            'linkage = "tool-process"\n'
            'broadsword_key = "native_lldb_dap_dir"\n'
            f'url = {json.dumps(archive_path.as_uri())}\n'
            f'sha256 = {json.dumps(sha_v1)}\n'
            'rel_dir = "shared/native/lldb-dap-23.1.7"\n'
            'strip_prefix = "pkg-1.0"\n'
            'exclude_globs = ["busybox/*", "bin/*make*", "bin/aarch64-*", "aarch64-w64-mingw32/*"]\n'
            'license_files = ["LICENSE.TXT"]\n'
            'required_paths = ["bin/lldb-dap.exe"]\n'
        )
        self._write_manifest(manifest_toml)
        manifest = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        pkg = manifest.packages[0]
        res = MOD.fetch_package(manifest, pkg)
        self.assertIn("staged", res)

        # Switch manifest URL to https:// before invoking strict CLI status (CLI enforces https://).
        https_toml = manifest_toml.replace(archive_path.as_uri(), "https://example.invalid/lldb.zip")
        self._write_manifest(https_toml)
        manifest = MOD.verify_manifest(root=self.root)
        pkg = manifest.packages[0]

        target_dir = self.root / pkg.rel_dir
        # Changing the origin now invalidates the local file:// fixture receipt.
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)
        receipt_path = target_dir / MOD.RECEIPT_NAME
        receipt = json.loads(receipt_path.read_bytes())
        self.assertEqual(receipt["url"], archive_path.as_uri())
        receipt["url"] = pkg.url
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)
        self.assertTrue((target_dir / "bin" / "lldb-dap.exe").is_file())
        self.assertFalse((target_dir / "busybox").exists())
        self.assertFalse((target_dir / "bin" / "mingw32-make.exe").exists())
        self.assertFalse((target_dir / "aarch64-w64-mingw32").exists())
        self.assertEqual(MOD.verify_staged_tree(target_dir, pkg), [])

        # If an uncleaned GPL file appears on disk, strict status fails until sanitized.
        (target_dir / "bin" / "gendef.exe").write_bytes(b"gpl")
        self.assertNotEqual(MOD.verify_staged_tree(target_dir, pkg), [])
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)

        # Failed health check aborts atomic swap and keeps previous working install untouched.
        def failing_check(_staging_dir: Path) -> None:
            raise MOD.NativeDepsError("simulated health check failure")

        with self.assertRaises(MOD.NativeDepsError):
            MOD.sanitize_staged_package(manifest, pkg, health_check=failing_check)
        self.assertTrue((target_dir / "bin" / "lldb-dap.exe").is_file())

        # Passing sanitize removes forbidden files atomically and recovers interrupted backup.
        out = MOD.sanitize_staged_package(manifest, pkg)
        self.assertIn("sanitized", out)
        self.assertFalse((target_dir / "bin" / "gendef.exe").exists())
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

        # Simulated interrupted swap: target missing while .rollback-<id>-* backup exists.
        backup = target_dir.parent / f".rollback-{pkg.id}-99999"
        target_dir.rename(backup)
        self.assertFalse(target_dir.exists())
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)
        self.assertTrue(MOD.recover_interrupted_install(target_dir, pkg.id))
        self.assertTrue((target_dir / "bin" / "lldb-dap.exe").is_file())
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

    def test_forge_mirror_in_sync(self, root_override: Path | None = None):
        base = ROOT if root_override is None else root_override
        forge_root = base / "projects" / "forge"
        self.assertTrue(
            forge_root.is_dir(),
            f"missing projects/forge directory at {forge_root}; native mirror check cannot silently skip",
        )
        for rel in ("native/manifest.toml", "scripts/native_deps.py"):
            src = base / rel
            dst = forge_root / rel
            self.assertTrue(dst.is_file(), f"missing forge mirror file: {dst}")
            self.assertEqual(
                dst.read_bytes().replace(b"\r\n", b"\n"),
                src.read_bytes().replace(b"\r\n", b"\n"),
                f"forge mirror out of sync with root for {rel}",
            )

    def test_forge_mirror_check_fails_when_projects_forge_missing(self):
        empty_root = self.root / "no-forge"
        (empty_root / "native").mkdir(parents=True)
        (empty_root / "scripts").mkdir(parents=True)
        (empty_root / "native" / "manifest.toml").write_text("schema_version = 1\n", encoding="utf-8")
        (empty_root / "scripts" / "native_deps.py").write_text("# stub\n", encoding="utf-8")
        with self.assertRaises(AssertionError):
            self.test_forge_mirror_in_sync(root_override=empty_root)


if __name__ == "__main__":
    unittest.main()
