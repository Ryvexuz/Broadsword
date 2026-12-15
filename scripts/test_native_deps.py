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
import stat
import subprocess
import tarfile
import tempfile
import unittest
from unittest import mock
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
_SCRIPT_OVERRIDE = os.environ.get("NATIVE_DEPS_SCRIPT", "").strip()
SCRIPT = Path(_SCRIPT_OVERRIDE).resolve() if _SCRIPT_OVERRIDE else (HERE / "native_deps.py")

SPEC = importlib.util.spec_from_file_location("native_deps", SCRIPT)
MOD = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules["native_deps"] = MOD
SPEC.loader.exec_module(MOD)

_HAS_ZSTD_SUPPORT = (
    MOD._stdlib_zstd is not None
    or shutil.which("zstd") is not None
    or (os.name == "nt" and "bsdtar" in MOD._tar_version_text(MOD._find_tar_bin()))
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _build_receipt_files_list(install_dir: Path) -> list[dict[str, object]]:
    """Build a NE-H `common.sh`-compatible `files[]` list for a source-build prefix."""
    entries: list[dict[str, object]] = []
    for root_dir, dirnames, filenames in os.walk(install_dir, followlinks=False):
        root_p = Path(root_dir)
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            dpath = root_p / dname
            if dpath.is_symlink():
                entries.append({
                    "path": dpath.relative_to(install_dir).as_posix(),
                    "kind": "symlink",
                    "target": os.readlink(dpath),
                })
            else:
                kept_dirs.append(dname)
        dirnames[:] = kept_dirs
        for fname in sorted(filenames):
            fpath = root_p / fname
            rel = fpath.relative_to(install_dir).as_posix()
            if rel == MOD.BUILD_RECEIPT_NAME:
                continue
            if fpath.is_symlink():
                entries.append({
                    "path": rel,
                    "kind": "symlink",
                    "target": os.readlink(fpath),
                })
            else:
                st = fpath.lstat()
                entries.append({
                    "path": rel,
                    "kind": "file",
                    "mode": f"{stat.S_IMODE(st.st_mode) & 0o777:04o}",
                    "size": st.st_size,
                    "sha256": _sha256_bytes(fpath.read_bytes()),
                })
    entries.sort(key=lambda item: str(item["path"]))
    return entries


def _make_zip_bytes(
    entries: dict[str, bytes],
    *,
    modes: dict[str, int] | None = None,
    symlinks: dict[str, str] | None = None,
) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            if modes and name in modes:
                zi = zipfile.ZipInfo(name)
                zi.create_system = 3
                zi.external_attr = (stat.S_IFREG | (modes[name] & 0o7777)) << 16
                zf.writestr(zi, data)
            else:
                zf.writestr(name, data)
        if symlinks:
            for link_name, target in symlinks.items():
                zi = zipfile.ZipInfo(link_name)
                zi.create_system = 3
                zi.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(zi, target.encode("utf-8"))
    return buf.getvalue()


def _make_tar_raw_bytes(
    entries: dict[str, bytes],
    *,
    modes: dict[str, int] | None = None,
    symlinks: dict[str, str] | None = None,
    hardlinks: dict[str, str] | None = None,
) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for name, data in entries.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            info.mode = (modes[name] if modes and name in modes else 0o644)
            tf.addfile(info, io.BytesIO(data))
        if symlinks:
            for link_name, target in symlinks.items():
                info = tarfile.TarInfo(name=link_name)
                info.type = tarfile.SYMTYPE
                info.linkname = target
                tf.addfile(info)
        if hardlinks:
            for link_name, target in hardlinks.items():
                info = tarfile.TarInfo(name=link_name)
                info.type = tarfile.LNKTYPE
                info.linkname = target
                tf.addfile(info)
    return buf.getvalue()


def _make_tar_gz_bytes(
    entries: dict[str, bytes],
    *,
    modes: dict[str, int] | None = None,
    symlinks: dict[str, str] | None = None,
    hardlinks: dict[str, str] | None = None,
    compression: str = "gz",
) -> bytes:
    buf = io.BytesIO()
    mode_str = f"w:{compression}" if compression else "w"
    with tarfile.open(fileobj=buf, mode=mode_str) as tf:
        for name, data in entries.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            info.mode = (modes[name] if modes and name in modes else 0o644)
            tf.addfile(info, io.BytesIO(data))
        if symlinks:
            for link_name, target in symlinks.items():
                info = tarfile.TarInfo(name=link_name)
                info.type = tarfile.SYMTYPE
                info.linkname = target
                tf.addfile(info)
        if hardlinks:
            for link_name, target in hardlinks.items():
                info = tarfile.TarInfo(name=link_name)
                info.type = tarfile.LNKTYPE
                info.linkname = target
                tf.addfile(info)
    return buf.getvalue()


def _compress_zstd_bytes(raw: bytes) -> bytes:
    if MOD._stdlib_zstd is not None:
        out = MOD._stdlib_zstd.compress(raw)
        assert out.startswith(b"\x28\xb5\x2f\xfd")
        return out
    zstd_bin = MOD._find_zstd_bin()
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        src = td_path / "payload.tar"
        dst = td_path / "payload.tar.zst"
        src.write_bytes(raw)
        if zstd_bin:
            cmd = [zstd_bin, "-q", str(src), "-o", str(dst)]
        else:
            tar_bin = MOD._find_tar_bin()
            if "bsdtar" not in MOD._tar_version_text(tar_bin):
                raise RuntimeError("zstd compression requires Python 3.14+, zstd CLI, or bsdtar")
            cmd = [tar_bin, "--zstd", "-cf", str(dst), f"@{src}"]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"failed to create .tar.zst fixture: {res.stderr}")
        out = dst.read_bytes()
        assert out.startswith(b"\x28\xb5\x2f\xfd")
        return out


def _make_tar_zst_bytes(
    entries: dict[str, bytes],
    *,
    modes: dict[str, int] | None = None,
    symlinks: dict[str, str] | None = None,
) -> bytes:
    raw = _make_tar_raw_bytes(entries, modes=modes, symlinks=symlinks)
    return _compress_zstd_bytes(raw)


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

    @unittest.skipUnless(_HAS_ZSTD_SUPPORT, "requires Python 3.14+ compression.zstd, zstd CLI, or Windows bsdtar")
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

    @unittest.skipUnless(_HAS_ZSTD_SUPPORT, "requires Python 3.14+ compression.zstd, zstd CLI, or Windows bsdtar")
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

    @unittest.skipUnless(_HAS_ZSTD_SUPPORT, "requires Python 3.14+ compression.zstd, zstd CLI, or Windows bsdtar")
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

    def test_per_platform_target_selection_and_wrong_platform_rejection(self):
        win_sha = "1" * 64
        lin_sha = "2" * 64
        any_sha = "3" * 64
        manifest_body = (
            "schema_version = 1\n\n"
            "[[packages]]\n"
            'id = "lldb-dap"\n'
            'version = "23.1.7-win"\n'
            'license = "Apache-2.0-with-LLVM-exception"\n'
            'linkage = "tool-process"\n'
            'broadsword_key = "native_lldb_dap_dir"\n'
            'rel_dir = "shared/native/lldb-dap-23.1.7"\n'
            'url = "https://example.invalid/lldb-win.zip"\n'
            f'sha256 = "{win_sha}"\n'
            'license_files = ["LICENSE.TXT"]\n'
            'required_paths = ["bin/lldb-dap.exe"]\n\n'
            "[packages.targets.linux-x86_64]\n"
            'kind = "archive"\n'
            'version = "23.1.7"\n'
            'url = "https://example.invalid/LLVM-23.1.7-Linux-X64.tar.xz"\n'
            f'sha256 = "{lin_sha}"\n'
            'strip_prefix = "LLVM-23.1.7-Linux-X64"\n'
            'license_files = ["LICENSE.TXT"]\n'
            'required_paths = ["bin/lldb-dap"]\n\n'
            "[[packages]]\n"
            'id = "clap"\n'
            'version = "1.2.11"\n'
            'platform = "any"\n'
            'license = "MIT"\n'
            'linkage = "header-only"\n'
            'broadsword_key = "native_clap_dir"\n'
            'rel_dir = "shared/native/clap-1.2.11"\n'
            'url = "https://example.invalid/clap.zip"\n'
            f'sha256 = "{any_sha}"\n'
            'strip_prefix = "clap-1.2.11"\n'
            'license_files = ["LICENSE"]\n'
            'required_paths = ["include/clap/clap.h"]\n'
        )
        self._write_manifest(manifest_body)

        mf_lin = MOD.verify_manifest(root=self.root, target_platform="linux-x86_64")
        self.assertEqual(mf_lin.platform, "linux-x86_64")
        self.assertEqual(mf_lin.packages[0].platform, "linux-x86_64")
        self.assertEqual(mf_lin.packages[0].version, "23.1.7")
        self.assertEqual(mf_lin.packages[0].sha256, lin_sha)
        self.assertEqual(mf_lin.packages[0].required_paths, ("bin/lldb-dap",))
        self.assertEqual(mf_lin.packages[1].platform, "any")

        mf_win = MOD.verify_manifest(root=self.root, target_platform="windows-x86_64")
        self.assertEqual(mf_win.packages[0].platform, "windows-x86_64")
        self.assertEqual(mf_win.packages[0].version, "23.1.7-win")
        self.assertEqual(mf_win.packages[0].sha256, win_sha)
        self.assertEqual(mf_win.packages[0].required_paths, ("bin/lldb-dap.exe",))
        self.assertEqual(mf_win.packages[1].platform, "any")

        # Missing target for macos-aarch64 fails closed
        with self.assertRaisesRegex(MOD.NativeDepsError, "no target defined for platform 'macos-aarch64'"):
            MOD.verify_manifest(root=self.root, target_platform="macos-aarch64")

        # Explicit top-level platform mismatch fails closed
        self._write_manifest(
            self._valid_pkg_toml() + 'platform = "windows-x86_64"\n'
        )
        with self.assertRaisesRegex(MOD.NativeDepsError, "does not match host platform 'linux-x86_64'"):
            MOD.verify_manifest(root=self.root, target_platform="linux-x86_64")

        # Unknown platform key rejected
        self._write_manifest(
            manifest_body.replace("[packages.targets.linux-x86_64]", "[packages.targets.dos-i386]")
        )
        with self.assertRaisesRegex(MOD.NativeDepsError, "invalid platform"):
            MOD.verify_manifest(root=self.root, target_platform="linux-x86_64")

        # Staged receipt stamped with wrong platform fails status --strict
        manifest, pkg, target = self._stage_local_clap()
        receipt_path = target / MOD.RECEIPT_NAME
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["platform"], MOD.host_platform())
        receipt["platform"] = "windows-x86_64" if MOD.host_platform() != "windows-x86_64" else "linux-x86_64"
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        state = MOD.package_status(manifest)[0]["state"]
        self.assertIn("wrong platform", state)
        self.assertFalse(MOD._receipt_matches(target, pkg))

    def test_source_build_staging_verifies_build_receipt_and_stages_prefix(self):
        src_sha = "a" * 64
        proj_sha = "b" * 64
        gdal_sha = "c" * 64
        prefix_root = self.root / "sdk-prefix"
        prefix_root.mkdir(parents=True)

        manifest_body = (
            "schema_version = 1\n\n"
            "[[packages]]\n"
            'id = "ffmpeg-lgpl"\n'
            'version = "9.1-win"\n'
            'license = "LGPL-3.0-or-later"\n'
            'linkage = "dynamic-lgpl"\n'
            'broadsword_key = "native_ffmpeg_dir"\n'
            'rel_dir = "shared/native/ffmpeg-lgpl-9.1"\n'
            'url = "https://example.invalid/ffmpeg-win.zip"\n'
            f'sha256 = "{"d" * 64}"\n'
            'license_files = ["LICENSE.txt"]\n'
            'required_paths = ["bin/avcodec-63.dll"]\n\n'
            "[packages.targets.linux-x86_64]\n"
            'kind = "source-build"\n'
            'version = "9.1"\n'
            'source_url = "https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz"\n'
            f'sha256 = "{src_sha}"\n'
            'build_script = "native/build/build-ffmpeg-lgpl.sh"\n'
            'install_prefix = "ffmpeg-lgpl-9.1-linux-x86_64"\n'
            'license_files = ["LICENSE.txt"]\n'
            'required_paths = ["bin/ffmpeg", "lib/libavcodec.so.63", "include/libavcodec/avcodec.h"]\n\n'
            "[[packages]]\n"
            'id = "proj-gdal"\n'
            'version = "9.9.0-3.13.3"\n'
            'license = "LGPL-2.1-only"\n'
            'linkage = "dynamic-lgpl"\n'
            'broadsword_key = "native_proj_gdal_dir"\n'
            'rel_dir = "shared/native/proj-gdal-3.13.3"\n'
            'license_files = ["share/doc/proj/COPYING"]\n'
            'required_paths = ["lib/libproj.so.25", "lib/libgdal.so.39"]\n\n'
            "[packages.targets.linux-x86_64]\n"
            'kind = "source-build"\n'
            'build_script = "native/build/build-proj-gdal.sh"\n'
            'install_prefix = "proj-gdal-9.9.0-3.13.3-linux-x86_64"\n'
            "sources = [\n"
            f'  {{ id = "proj", version = "9.9.0", license = "MIT", linkage = "dynamic-permissive", url = "https://download.osgeo.org/proj/proj-9.9.0.tar.gz", sha256 = "{proj_sha}" }},\n'
            f'  {{ id = "gdal", version = "3.13.3", license = "MIT", linkage = "dynamic-permissive", url = "https://download.osgeo.org/gdal/3.13.3/gdal-3.13.3.tar.xz", sha256 = "{gdal_sha}" }},\n'
            "]\n"
        )
        self._write_manifest(manifest_body)
        mf = MOD.verify_manifest(root=self.root, target_platform="linux-x86_64")
        ff_pkg, pg_pkg = mf.packages

        with mock.patch.dict(os.environ, {"BROADSWORD_SDK_PREFIX": str(prefix_root)}):
            # Missing install prefix fails with build script hint
            with self.assertRaisesRegex(MOD.NativeDepsError, "build-ffmpeg-lgpl.sh"):
                MOD.fetch_package(mf, ff_pkg)

            # Populate install prefix for ffmpeg-lgpl
            ff_install = prefix_root / "ffmpeg-lgpl-9.1-linux-x86_64"
            (ff_install / "bin").mkdir(parents=True)
            (ff_install / "lib").mkdir(parents=True)
            (ff_install / "include" / "libavcodec").mkdir(parents=True)
            (ff_install / "LICENSE.txt").write_text("LGPL-3.0-or-later\n", encoding="utf-8")
            ff_bin = ff_install / "bin" / "ffmpeg"
            ff_bin.write_text("#!/bin/sh\necho ffmpeg 9.1\n", encoding="utf-8")
            if os.name != "nt":
                os.chmod(ff_bin, 0o755)
            (ff_install / "lib" / "libavcodec.so.63.0.0").write_bytes(b"ELF-avcodec")
            if os.name != "nt":
                os.symlink("libavcodec.so.63.0.0", ff_install / "lib" / "libavcodec.so.63")
            else:
                (ff_install / "lib" / "libavcodec.so.63").write_bytes(b"ELF-avcodec")
            (ff_install / "include" / "libavcodec" / "avcodec.h").write_text("// header\n", encoding="utf-8")

            # Missing build-receipt.json fails closed
            with self.assertRaisesRegex(MOD.NativeDepsError, "missing build-receipt.json"):
                MOD.fetch_package(mf, ff_pkg)

            # Wrong SHA-256 in build-receipt.json fails closed
            (ff_install / MOD.BUILD_RECEIPT_NAME).write_text(
                json.dumps({
                    "package": "ffmpeg-lgpl",
                    "platform": "linux-x86_64",
                    "source_url": "https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz",
                    "sha256": "0" * 64,
                }),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(MOD.NativeDepsError, "SHA-256 mismatch"):
                MOD.fetch_package(mf, ff_pkg)

            # Wrong platform in build-receipt.json fails closed
            (ff_install / MOD.BUILD_RECEIPT_NAME).write_text(
                json.dumps({
                    "package": "ffmpeg-lgpl",
                    "platform": "windows-x86_64",
                    "source_url": "https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz",
                    "sha256": src_sha,
                }),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(MOD.NativeDepsError, "platform mismatch"):
                MOD.fetch_package(mf, ff_pkg)

            # Missing `files` list in build-receipt.json fails closed
            (ff_install / MOD.BUILD_RECEIPT_NAME).write_text(
                json.dumps({
                    "package": "ffmpeg-lgpl",
                    "platform": "linux-x86_64",
                    "source_url": "https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz",
                    "sha256": src_sha,
                    "configure_flags": ["--disable-gpl", "--enable-shared"],
                }),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(MOD.NativeDepsError, "files"):
                MOD.fetch_package(mf, ff_pkg)

            # Valid build-receipt.json (with files[] matching prefix) stages cleanly and caches
            ff_files = _build_receipt_files_list(ff_install)
            (ff_install / MOD.BUILD_RECEIPT_NAME).write_text(
                json.dumps({
                    "package": "ffmpeg-lgpl",
                    "platform": "linux-x86_64",
                    "source_url": "https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz",
                    "sha256": src_sha,
                    "configure_flags": ["--disable-gpl", "--enable-shared"],
                    "file_count": len(ff_files),
                    "files": ff_files,
                }),
                encoding="utf-8",
            )
            msg = MOD.fetch_package(mf, ff_pkg)
            self.assertIn("source-build", msg)
            staged_ff = self.root / ff_pkg.rel_dir
            self.assertFalse((staged_ff / MOD.BUILD_RECEIPT_NAME).exists())
            self.assertTrue((staged_ff / "bin" / "ffmpeg").is_file())
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE((staged_ff / "bin" / "ffmpeg").lstat().st_mode), 0o755)
                self.assertTrue((staged_ff / "lib" / "libavcodec.so.63").is_symlink())
            receipt = json.loads((staged_ff / MOD.RECEIPT_NAME).read_text(encoding="utf-8"))
            self.assertEqual(receipt["kind"], "source-build")
            self.assertEqual(receipt["platform"], "linux-x86_64")
            self.assertEqual(receipt["build_script"], "native/build/build-ffmpeg-lgpl.sh")
            self.assertEqual(receipt["install_prefix"], "ffmpeg-lgpl-9.1-linux-x86_64")
            self.assertIn("cached", MOD.fetch_package(mf, ff_pkg))

            # Multi-source source-build (proj-gdal) verifies both pinned sources and files[]
            pg_install = prefix_root / "proj-gdal-9.9.0-3.13.3-linux-x86_64"
            (pg_install / "lib").mkdir(parents=True)
            (pg_install / "share" / "doc" / "proj").mkdir(parents=True)
            (pg_install / "share" / "doc" / "proj" / "COPYING").write_text("MIT\n", encoding="utf-8")
            (pg_install / "lib" / "libproj.so.25").write_bytes(b"ELF-proj")
            (pg_install / "lib" / "libgdal.so.39").write_bytes(b"ELF-gdal")
            pg_files = _build_receipt_files_list(pg_install)
            (pg_install / MOD.BUILD_RECEIPT_NAME).write_text(
                json.dumps({
                    "package": "proj-gdal",
                    "platform": "linux-x86_64",
                    "sources": [
                        {"url": "https://download.osgeo.org/proj/proj-9.9.0.tar.gz", "sha256": proj_sha},
                        {"url": "https://download.osgeo.org/gdal/3.13.3/gdal-3.13.3.tar.xz", "sha256": gdal_sha},
                    ],
                    "file_count": len(pg_files),
                    "files": pg_files,
                }),
                encoding="utf-8",
            )
            self.assertIn("source-build", MOD.fetch_package(mf, pg_pkg))
            self.assertEqual(
                MOD.main(["--root", str(self.root), "--platform", "linux-x86_64", "status", "--strict"]),
                0,
            )

        # Traversal in build_script or install_prefix rejected by verify_manifest
        self._write_manifest(manifest_body.replace("native/build/build-ffmpeg-lgpl.sh", "../evil.sh"))
        with self.assertRaises(MOD.NativeDepsError):
            MOD.verify_manifest(root=self.root, target_platform="linux-x86_64")
        self._write_manifest(manifest_body.replace("ffmpeg-lgpl-9.1-linux-x86_64", "../escape"))
        with self.assertRaises(MOD.NativeDepsError):
            MOD.verify_manifest(root=self.root, target_platform="linux-x86_64")

    def test_source_build_staging_rejects_changed_byte_and_extra_file_in_prefix(self):
        src_sha = "a" * 64
        prefix_root = self.root / "sdk-prefix-verify"
        ff_install = prefix_root / "ffmpeg-lgpl-9.1-linux-x86_64"
        (ff_install / "bin").mkdir(parents=True)
        (ff_install / "lib").mkdir(parents=True)
        (ff_install / "include" / "libavcodec").mkdir(parents=True)
        (ff_install / "LICENSE.txt").write_text("LGPL-3.0-or-later\n", encoding="utf-8")
        ff_bin = ff_install / "bin" / "ffmpeg"
        ff_bin.write_text("#!/bin/sh\necho ffmpeg 9.1\n", encoding="utf-8")
        if os.name != "nt":
            os.chmod(ff_bin, 0o755)
        avcodec_real = ff_install / "lib" / "libavcodec.so.63.0.0"
        avcodec_real.write_bytes(b"ELF-avcodec-v1")
        avcodec_link = ff_install / "lib" / "libavcodec.so.63"
        if os.name != "nt":
            os.symlink("libavcodec.so.63.0.0", avcodec_link)
        else:
            avcodec_link.write_bytes(b"ELF-avcodec-v1")
        header = ff_install / "include" / "libavcodec" / "avcodec.h"
        header.write_text("// header\n", encoding="utf-8")

        files_list = _build_receipt_files_list(ff_install)
        (ff_install / MOD.BUILD_RECEIPT_NAME).write_text(
            json.dumps({
                "package": "ffmpeg-lgpl",
                "version": "9.1",
                "platform": "linux-x86_64",
                "source_url": "https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz",
                "sha256": src_sha,
                "file_count": len(files_list),
                "files": files_list,
            }),
            encoding="utf-8",
        )

        self._write_manifest(
            "schema_version = 1\n\n"
            "[[packages]]\n"
            'id = "ffmpeg-lgpl"\n'
            'version = "9.1"\n'
            'license = "LGPL-3.0-or-later"\n'
            'linkage = "dynamic-lgpl"\n'
            'broadsword_key = "native_ffmpeg_dir"\n'
            'rel_dir = "shared/native/ffmpeg-lgpl-9.1"\n'
            'url = "https://example.invalid/ffmpeg-win.zip"\n'
            f'sha256 = "{"d" * 64}"\n'
            'license_files = ["LICENSE.txt"]\n'
            'required_paths = ["bin/avcodec-63.dll"]\n\n'
            "[packages.targets.linux-x86_64]\n"
            'kind = "source-build"\n'
            'version = "9.1"\n'
            'source_url = "https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz"\n'
            f'sha256 = "{src_sha}"\n'
            'build_script = "native/build/build-ffmpeg-lgpl.sh"\n'
            'install_prefix = "ffmpeg-lgpl-9.1-linux-x86_64"\n'
            'license_files = ["LICENSE.txt"]\n'
            'required_paths = ["bin/ffmpeg", "lib/libavcodec.so.63", "include/libavcodec/avcodec.h"]\n'
        )
        mf = MOD.verify_manifest(root=self.root, target_platform="linux-x86_64")
        ff_pkg = mf.packages[0]
        staged_dir = self.root / ff_pkg.rel_dir

        with mock.patch.dict(os.environ, {"BROADSWORD_SDK_PREFIX": str(prefix_root)}):
            # 1. Single changed byte (same file length) in prefix MUST fail closed
            avcodec_real.write_bytes(b"ELF-avcodec-v2")
            with self.assertRaisesRegex(MOD.NativeDepsError, "SHA-256 mismatch"):
                MOD.fetch_package(mf, ff_pkg)
            self.assertFalse(staged_dir.exists())
            avcodec_real.write_bytes(b"ELF-avcodec-v1")

            # 2. Extra unrecorded file in prefix MUST fail closed
            extra = ff_install / "lib" / "leftover_untracked.so"
            extra.write_bytes(b"unexpected-bytes")
            with self.assertRaisesRegex(MOD.NativeDepsError, "unexpected staged file"):
                MOD.fetch_package(mf, ff_pkg)
            self.assertFalse(staged_dir.exists())
            extra.unlink()

            # 3. Missing file recorded in files[] MUST fail closed
            header.unlink()
            with self.assertRaisesRegex(MOD.NativeDepsError, "missing staged file"):
                MOD.fetch_package(mf, ff_pkg)
            self.assertFalse(staged_dir.exists())
            header.write_text("// header\n", encoding="utf-8")

            if os.name != "nt":
                # 4. Changed Unix mode (0755 -> 0644) MUST fail closed
                os.chmod(ff_bin, 0o644)
                with self.assertRaisesRegex(MOD.NativeDepsError, "mode mismatch"):
                    MOD.fetch_package(mf, ff_pkg)
                self.assertFalse(staged_dir.exists())
                os.chmod(ff_bin, 0o755)

                # 5. Changed symlink target MUST fail closed
                avcodec_link.unlink()
                os.symlink("../LICENSE.txt", avcodec_link)
                with self.assertRaisesRegex(MOD.NativeDepsError, "symlink target mismatch"):
                    MOD.fetch_package(mf, ff_pkg)
                self.assertFalse(staged_dir.exists())
                avcodec_link.unlink()
                os.symlink("libavcodec.so.63.0.0", avcodec_link)

            # 6. Exact match succeeds and passes strict status
            self.assertIn("source-build", MOD.fetch_package(mf, ff_pkg))
            self.assertEqual(MOD.package_status(mf)[0]["state"], "staged")

    @unittest.skipIf(os.name == "nt", "POSIX symlink health check test")
    def test_health_check_preserves_symlink_argv0_and_enforces_containment(self):
        # Simulate LLVM's `bin/ld.lld -> lld` multi-call binary: fails if invoked as `lld`.
        lld_script = (
            b"#!/bin/sh\n"
            b'name=$(basename "$0")\n'
            b'if [ "$name" != "ld.lld" ]; then\n'
            b'  echo "lld is a generic driver; got argv[0]=$0" >&2\n'
            b"  exit 1\n"
            b"fi\n"
            b'case "$0" in\n'
            b"  */bin/ld.lld) echo \"LLD 23.1.7 ($0)\" ;;\n"
            b'  *) echo "unexpected path $0" >&2; exit 2 ;;\n'
            b"esac\n"
        )
        payload = _make_tar_gz_bytes(
            {
                "llvm-23/LICENSE.TXT": b"Apache-2.0-with-LLVM-exception\n",
                "llvm-23/bin/lld": lld_script,
            },
            modes={"llvm-23/LICENSE.TXT": 0o644, "llvm-23/bin/lld": 0o755},
            symlinks={"llvm-23/bin/ld.lld": "lld"},
            compression="gz",
        )
        arc_path = self.root / "scratch" / "llvm-multicall.tar.gz"
        arc_path.write_bytes(payload)
        self._write_manifest(
            "schema_version = 1\n\n"
            "[[packages]]\n"
            'id = "lldb-dap"\n'
            'version = "23.1.7"\n'
            'license = "Apache-2.0-with-LLVM-exception"\n'
            'linkage = "tool-process"\n'
            'broadsword_key = "native_lldb_dap_dir"\n'
            f'url = {json.dumps(arc_path.as_uri())}\n'
            f'sha256 = {json.dumps(_sha256_bytes(payload))}\n'
            'rel_dir = "shared/native/lldb-dap-23.1.7"\n'
            'strip_prefix = "llvm-23"\n'
            'license_files = ["LICENSE.TXT"]\n'
            'required_paths = ["bin/ld.lld"]\n'
            'health_checks = [["bin/ld.lld", "--version"]]\n'
        )
        mf = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        pkg = mf.packages[0]
        msg = MOD.fetch_package(mf, pkg)
        self.assertIn("staged", msg)
        self.assertEqual(MOD.package_status(mf)[0]["state"], "staged")

        # Containment check must still reject an escaping symlink target without executing it.
        marker = self.root / "scratch" / "escaped_ran"
        outside_tool = self.root / "scratch" / "outside_lld"
        outside_tool.write_text(f"#!/bin/sh\ntouch {marker}\nexit 0\n", encoding="utf-8")
        os.chmod(outside_tool, 0o755)
        fake_stage = self.root / "scratch" / "escape_stage"
        (fake_stage / "bin").mkdir(parents=True)
        os.symlink(str(outside_tool), fake_stage / "bin" / "ld.lld")
        with self.assertRaisesRegex(MOD.NativeDepsError, "health check executable missing in staged tree"):
            MOD._run_pkg_health_checks(fake_stage, pkg)
        self.assertFalse(marker.exists())

    def test_pre_platform_receipt_reports_unverified_not_wrong_platform(self):
        manifest, pkg, target = self._stage_local_clap()
        receipt_path = target / MOD.RECEIPT_NAME
        current = json.loads(receipt_path.read_text(encoding="utf-8"))
        # Simulate base-version Windows/pre-NE-02 receipt: has files_sha256 & extraction, no platform/files_mode
        pre_platform = {
            k: v
            for k, v in current.items()
            if k not in ("platform", "files_mode", "symlinks")
        }
        raw_bytes = (json.dumps(pre_platform, indent=2) + "\n").encode("utf-8")
        receipt_path.write_bytes(raw_bytes)

        state = MOD.package_status(manifest)[0]["state"]
        self.assertEqual(state, "unverified (receipt predates platform/files_mode; re-fetch)")
        self.assertNotIn("wrong platform", state)
        self.assertFalse(MOD._receipt_matches(target, pkg))
        with self.assertRaisesRegex(MOD.NativeDepsError, "predates platform/files_mode"):
            MOD.sanitize_staged_package(manifest, pkg)
        self.assertEqual(receipt_path.read_bytes(), raw_bytes)
        # Re-fetch upgrades cleanly to staged
        self.assertIn("staged", MOD.fetch_package(manifest, pkg))
        self.assertEqual(MOD.package_status(manifest)[0]["state"], "staged")

    @unittest.skipIf(os.name == "nt", "POSIX execute-bit preservation test")
    def test_zip_and_tar_preserve_execute_bits_and_strict_status_catches_mode_drift(self):
        script_bytes = b"#!/bin/sh\necho ok\n"
        entries = {
            "pkg-1.0/LICENSE": b"MIT\n",
            "pkg-1.0/bin/tool": script_bytes,
            "pkg-1.0/bin/setuid_tool": script_bytes,
        }
        modes = {
            "pkg-1.0/LICENSE": 0o644,
            "pkg-1.0/bin/tool": 0o755,
            "pkg-1.0/bin/setuid_tool": 0o4755,
        }
        archives = [
            ("pkg.zip", _make_zip_bytes(entries, modes=modes)),
            ("pkg.tar.gz", _make_tar_gz_bytes(entries, modes=modes, compression="gz")),
            ("pkg.tar.xz", _make_tar_gz_bytes(entries, modes=modes, compression="xz")),
        ]
        if _HAS_ZSTD_SUPPORT:
            archives.append(("pkg.tar.zst", _make_tar_zst_bytes(entries, modes=modes)))

        for fname, payload in archives:
            with self.subTest(archive=fname):
                arc_path = self.root / "scratch" / fname
                arc_path.write_bytes(payload)
                sha = _sha256_bytes(payload)
                self._write_manifest(
                    "schema_version = 1\n\n"
                    "[[packages]]\n"
                    'id = "clap"\n'
                    'version = "1.2.11"\n'
                    'license = "MIT"\n'
                    'linkage = "tool-process"\n'
                    'broadsword_key = "native_clap_dir"\n'
                    f'url = {json.dumps(arc_path.as_uri())}\n'
                    f'sha256 = {json.dumps(sha)}\n'
                    'rel_dir = "shared/native/clap-1.2.11"\n'
                    'strip_prefix = "pkg-1.0"\n'
                    'license_files = ["LICENSE"]\n'
                    'required_paths = ["bin/tool"]\n'
                    'health_checks = [["bin/tool"]]\n'
                )
                mf = MOD.verify_manifest(root=self.root, allow_local_urls=True)
                MOD.fetch_package(mf, mf.packages[0], force=True)
                staged = self.root / "shared" / "native" / "clap-1.2.11"
                tool_path = staged / "bin" / "tool"
                setuid_path = staged / "bin" / "setuid_tool"
                self.assertEqual(stat.S_IMODE(tool_path.lstat().st_mode), 0o755)
                # Setuid bit must be stripped while execute bits are preserved
                self.assertEqual(stat.S_IMODE(setuid_path.lstat().st_mode), 0o755)
                receipt = json.loads((staged / MOD.RECEIPT_NAME).read_text(encoding="utf-8"))
                self.assertEqual(receipt["files_mode"]["bin/tool"], "0755")
                self.assertEqual(receipt["files_mode"]["LICENSE"], "0644")
                self.assertEqual(MOD.package_status(mf)[0]["state"], "staged")

                # Stripping +x after staging MUST fail status --strict
                os.chmod(tool_path, 0o644)
                state = MOD.package_status(mf)[0]["state"]
                self.assertIn("staged file mode mismatch: bin/tool", state)
                self.assertFalse(MOD._receipt_matches(staged, mf.packages[0]))

                # Restoring 0755 restores green state
                os.chmod(tool_path, 0o755)
                self.assertEqual(MOD.package_status(mf)[0]["state"], "staged")

    @unittest.skipIf(os.name == "nt", "POSIX symlink staging and mutation controls")
    def test_relative_in_tree_symlinks_allowed_and_escaping_or_absolute_rejected(self):
        entries = {
            "sdk-1.0/LICENSE": b"Apache-2.0\n",
            "sdk-1.0/lib/libfoo.so.1.2.3": b"ELF-libfoo",
        }
        good_links = {
            "sdk-1.0/lib/libfoo.so.1": "libfoo.so.1.2.3",
            "sdk-1.0/lib/libfoo.so": "libfoo.so.1",
            "sdk-1.0/bin/libfoo_alias": "../lib/libfoo.so.1.2.3",
        }
        good_archives = [
            ("good.tar.gz", _make_tar_gz_bytes(entries, symlinks=good_links, compression="gz")),
            ("good.zip", _make_zip_bytes(entries, symlinks=good_links)),
        ]
        if _HAS_ZSTD_SUPPORT:
            good_archives.append(("good.tar.zst", _make_tar_zst_bytes(entries, symlinks=good_links)))

        for fname, payload in good_archives:
            with self.subTest(good_archive=fname):
                arc_path = self.root / "scratch" / fname
                arc_path.write_bytes(payload)
                self._write_manifest(
                    self._valid_pkg_toml(
                        url=arc_path.as_uri(),
                        sha256=_sha256_bytes(payload),
                        strip_prefix="sdk-1.0",
                        required_paths=["lib/libfoo.so", "lib/libfoo.so.1", "bin/libfoo_alias"],
                    )
                )
                mf = MOD.verify_manifest(root=self.root, allow_local_urls=True)
                MOD.fetch_package(mf, mf.packages[0], force=True)
                staged = self.root / mf.packages[0].rel_dir
                self.assertTrue((staged / "lib" / "libfoo.so").is_symlink())
                self.assertEqual(os.readlink(staged / "lib" / "libfoo.so"), "libfoo.so.1")
                self.assertEqual((staged / "lib" / "libfoo.so").read_bytes(), b"ELF-libfoo")
                receipt = json.loads((staged / MOD.RECEIPT_NAME).read_text(encoding="utf-8"))
                self.assertEqual(
                    receipt["symlinks"],
                    {
                        "lib/libfoo.so.1": "libfoo.so.1.2.3",
                        "lib/libfoo.so": "libfoo.so.1",
                        "bin/libfoo_alias": "../lib/libfoo.so.1.2.3",
                    },
                )
                self.assertEqual(MOD.package_status(mf)[0]["state"], "staged")

                # Post-staging symlink tampering controls (including an actual outside file target)
                outside_file = staged.parent / "outside"
                outside_file.write_bytes(b"secret-outside")
                sym = staged / "lib" / "libfoo.so"
                for bad_target, expected_err in (
                    ("/etc/passwd", "absolute symlink"),
                    ("../../outside", "escapes staged tree"),
                    ("libfoo.so.1.2.3", "symlink target mismatch"),
                ):
                    sym.unlink()
                    os.symlink(bad_target, sym)
                    state = MOD.package_status(mf)[0]["state"]
                    self.assertIn(expected_err, state)
                    self.assertIn(expected_err, MOD._receipt_state(staged, mf.packages[0]))
                outside_file.unlink(missing_ok=True)
                # Restore good symlink, then test unexpected added symlink
                sym.unlink()
                os.symlink("libfoo.so.1", sym)
                self.assertEqual(MOD.package_status(mf)[0]["state"], "staged")
                extra_sym = staged / "lib" / "libextra.so"
                os.symlink("libfoo.so.1.2.3", extra_sym)
                self.assertIn("unexpected staged symlink", MOD.package_status(mf)[0]["state"])
                extra_sym.unlink()

        # Archive-level rejection of escaping, absolute, cyclic, dir-escape, and hardlink entries
        bad_cases = [
            ("esc.tar.gz", _make_tar_gz_bytes({"a.txt": b"x"}, symlinks={"lib/bad": "../../outside"})),
            ("abs.tar.gz", _make_tar_gz_bytes({"a.txt": b"x"}, symlinks={"lib/abs": "/etc/passwd"})),
            ("cyc.tar.gz", _make_tar_gz_bytes({"a.txt": b"x"}, symlinks={"a": "b", "b": "a"})),
            ("lnk.tar.gz", _make_tar_gz_bytes({"a.txt": b"x"}, hardlinks={"b.txt": "a.txt"})),
            ("esc.zip", _make_zip_bytes({"a.txt": b"x"}, symlinks={"lib/bad": "../../outside"})),
            ("abs.zip", _make_zip_bytes({"a.txt": b"x"}, symlinks={"lib/abs": "/etc/passwd"})),
        ]
        # Directory symlink escape: create `sub -> ..` then write `sub/pwn.txt`
        dir_esc_buf = io.BytesIO()
        with tarfile.open(fileobj=dir_esc_buf, mode="w:gz") as tf:
            s_info = tarfile.TarInfo(name="sub")
            s_info.type = tarfile.SYMTYPE
            s_info.linkname = ".."
            tf.addfile(s_info)
            f_info = tarfile.TarInfo(name="sub/pwn.txt")
            f_info.size = 3
            tf.addfile(f_info, io.BytesIO(b"bad"))
        bad_cases.append(("dir_esc.tar.gz", dir_esc_buf.getvalue()))

        for fname, payload in bad_cases:
            with self.subTest(bad_archive=fname):
                p = self.root / "scratch" / fname
                p.write_bytes(payload)
                with tempfile.TemporaryDirectory() as dest:
                    with self.assertRaises(MOD.NativeDepsError):
                        MOD.extract_archive(p, Path(dest), "")

    def test_7z_handling_cli_and_missing_extractor_fail_clearly(self):
        dummy_7z = self.root / "scratch" / "sample.7z"
        dummy_7z.write_bytes(b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32)

        # When neither 7z/7za/7zz nor py7zr is installed, fail clearly
        with (
            mock.patch.object(MOD, "_find_7z_bin", return_value=None),
            mock.patch.object(MOD.importlib.util, "find_spec", return_value=None),
            mock.patch.object(MOD.os, "name", "posix"),
        ):
            with tempfile.TemporaryDirectory() as dest:
                with self.assertRaisesRegex(MOD.NativeDepsError, "no 7z extractor found"):
                    MOD.extract_archive(dummy_7z, Path(dest), "")

        if os.name == "nt":
            return

        # Exercise real 7zz CLI subprocess path (`l -slt` with realistic Attributes output + `x -y -o<dir>`)
        # using a real executable helper script backed by a zip payload.
        fake_bin = self.root / "scratch" / "bin7z"
        fake_bin.mkdir(parents=True)
        extract_marker = self.root / "scratch" / "7zz_extract_invoked"
        helper_7zz = fake_bin / "7zz"
        helper_7zz.write_text(
            f"#!{sys.executable}\n"
            "import os, stat, sys, zipfile\n"
            "from pathlib import Path\n"
            "cmd = sys.argv[1]\n"
            "arc = Path(sys.argv[-1])\n"
            "try:\n"
            "    zf = zipfile.ZipFile(arc, 'r')\n"
            "except Exception as e:\n"
            "    print(f'ERROR: {e}', file=sys.stderr)\n"
            "    sys.exit(2)\n"
            "if cmd == 'l':\n"
            "    print('----------')\n"
            "    for info in zf.infolist():\n"
            "        print(f'Path = {info.filename}')\n"
            "        mode = (info.external_attr >> 16) & 0o177777\n"
            "        if stat.S_IFMT(mode) == stat.S_IFLNK:\n"
            "            print('Attributes = L_ lrwxrwxrwx')\n"
            "        else:\n"
            "            print(f'Attributes = A_ {stat.filemode(stat.S_IFREG | (mode & 0o777 or 0o644))}')\n"
            "        print()\n"
            "elif cmd == 'x':\n"
            f"    Path({str(extract_marker)!r}).write_text('ran', encoding='utf-8')\n"
            "    out = Path([a[2:] for a in sys.argv if a.startswith('-o')][0])\n"
            "    for info in zf.infolist():\n"
            "        dst = out / info.filename\n"
            "        dst.parent.mkdir(parents=True, exist_ok=True)\n"
            "        mode = (info.external_attr >> 16) & 0o177777\n"
            "        if stat.S_IFMT(mode) == stat.S_IFLNK:\n"
            "            os.symlink(zf.read(info).decode(), dst)\n"
            "        else:\n"
            "            dst.write_bytes(zf.read(info))\n"
            "            if mode & 0o777:\n"
            "                os.chmod(dst, mode & 0o777)\n",
            encoding="utf-8",
        )
        os.chmod(helper_7zz, 0o755)

        good_7z = self.root / "scratch" / "good.7z"
        good_7z.write_bytes(
            _make_zip_bytes(
                {"pkg/bin/run": b"#!/bin/sh\necho hi\n", "pkg/lib/libx.so.1": b"ELF"},
                modes={"pkg/bin/run": 0o755, "pkg/lib/libx.so.1": 0o644},
            )
        )
        corrupt_7z = self.root / "scratch" / "corrupt.7z"
        corrupt_7z.write_bytes(b"not a valid archive")

        with mock.patch.object(MOD, "_find_7z_bin", return_value=str(helper_7zz)):
            with tempfile.TemporaryDirectory() as dest:
                dest_p = Path(dest)
                MOD.extract_archive(good_7z, dest_p, "pkg")
                self.assertEqual(stat.S_IMODE((dest_p / "bin" / "run").lstat().st_mode), 0o755)
                self.assertEqual((dest_p / "lib" / "libx.so.1").read_bytes(), b"ELF")
            with tempfile.TemporaryDirectory() as dest:
                with self.assertRaisesRegex(MOD.NativeDepsError, "failed to inspect 7z archive"):
                    MOD.extract_archive(corrupt_7z, Path(dest), "pkg")

    def test_7z_rejects_symlinks_from_attributes_and_py7zr_without_extracting(self):
        if os.name != "nt":
            fake_bin = self.root / "scratch" / "bin7z_sym"
            fake_bin.mkdir(parents=True)
            extract_marker = self.root / "scratch" / "7zz_sym_extract_invoked"
            helper_7zz = fake_bin / "7zz"
            helper_7zz.write_text(
                f"#!{sys.executable}\n"
                "import stat, sys, zipfile\n"
                "from pathlib import Path\n"
                "cmd = sys.argv[1]\n"
                "arc = Path(sys.argv[-1])\n"
                "zf = zipfile.ZipFile(arc, 'r')\n"
                "if cmd == 'l':\n"
                "    print('----------')\n"
                "    for info in zf.infolist():\n"
                "        print(f'Path = {info.filename}')\n"
                "        mode = (info.external_attr >> 16) & 0o177777\n"
                "        if stat.S_IFMT(mode) == stat.S_IFLNK:\n"
                "            # Real 7zz prints Attributes without a Symbolic Link target line\n"
                "            print('Attributes = L_ lrwxrwxrwx')\n"
                "        else:\n"
                "            print('Attributes = A_ -rw-r--r--')\n"
                "        print()\n"
                "elif cmd == 'x':\n"
                f"    Path({str(extract_marker)!r}).write_text('ran', encoding='utf-8')\n",
                encoding="utf-8",
            )
            os.chmod(helper_7zz, 0o755)

            # Both in-tree symlinks and symlinked-parent writes must be rejected BEFORE 7zz x runs.
            sym_in_tree = self.root / "scratch" / "sym_in_tree.7z"
            sym_in_tree.write_bytes(
                _make_zip_bytes({"pkg/lib/libx.so.1": b"ELF"}, symlinks={"pkg/lib/libx.so": "libx.so.1"})
            )
            sym_parent_escape = self.root / "scratch" / "sym_parent.7z"
            sym_parent_escape.write_bytes(
                _make_zip_bytes({"pkg/sub/pwn.txt": b"evil"}, symlinks={"pkg/sub": ".."})
            )

            with mock.patch.object(MOD, "_find_7z_bin", return_value=str(helper_7zz)):
                for arc in (sym_in_tree, sym_parent_escape):
                    extract_marker.unlink(missing_ok=True)
                    with self.subTest(archive=arc.name), tempfile.TemporaryDirectory() as dest:
                        dest_p = Path(dest)
                        with self.assertRaisesRegex(MOD.NativeDepsError, "7z archive symlink"):
                            MOD.extract_archive(arc, dest_p, "pkg")
                        self.assertFalse(
                            extract_marker.exists(),
                            f"7zz x must not be invoked when {arc.name} contains a symlink",
                        )
                        self.assertEqual(list(dest_p.iterdir()), [])

        # Also verify py7zr fallback rejects symlinks before calling extractall()
        extracted_flag = {"called": False}

        class _FakeFileInfo:
            def __init__(self, filename: str, is_symlink: bool = False):
                self.filename = filename
                self.is_symlink = is_symlink

        class _FakeSevenZipFile:
            def __init__(self, path, mode="r"):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def list(self):
                return [_FakeFileInfo("pkg/a.txt", False), _FakeFileInfo("pkg/sub", True)]

            def extractall(self, path):
                extracted_flag["called"] = True

        fake_py7zr = type("FakePy7zr", (), {"SevenZipFile": _FakeSevenZipFile})
        dummy_7z = self.root / "scratch" / "py7zr_sym.7z"
        dummy_7z.write_bytes(b"7z")
        with (
            mock.patch.object(MOD, "_find_7z_bin", return_value=None),
            mock.patch.object(MOD.importlib.util, "find_spec", return_value=object()),
            mock.patch.dict(sys.modules, {"py7zr": fake_py7zr}),
            tempfile.TemporaryDirectory() as dest,
        ):
            with self.assertRaisesRegex(MOD.NativeDepsError, "7z archive symlink"):
                MOD.extract_archive(dummy_7z, Path(dest), "pkg")
        self.assertFalse(extracted_flag["called"])

    def test_separate_bridge_output_layer_keeps_strict_status_green_and_catches_tampering(self):
        archive = self.root / "scratch" / "ocio.zip"
        payload_v1 = _make_zip_bytes({
            "ocio-2.6.0/LICENSE": b"BSD-3-Clause\n",
            "ocio-2.6.0/include/OpenColorIO/OpenColorIO.h": b"// ocio v1\n",
        })
        archive.write_bytes(payload_v1)
        sha_v1 = _sha256_bytes(payload_v1)
        manifest_tmpl = (
            "schema_version = 1\n\n"
            "[[packages]]\n"
            'id = "opencolorio"\n'
            'version = "2.6.0"\n'
            'license = "BSD-3-Clause"\n'
            'linkage = "dynamic-permissive"\n'
            'broadsword_key = "native_ocio_dir"\n'
            'url = "https://example.invalid/ocio.zip"\n'
            'sha256 = "{sha}"\n'
            'rel_dir = "shared/native/opencolorio-2.6.0"\n'
            'strip_prefix = "ocio-2.6.0"\n'
            'license_files = ["LICENSE"]\n'
            'required_paths = ["include/OpenColorIO/OpenColorIO.h"]\n'
        )
        self._write_manifest(manifest_tmpl.format(sha=sha_v1))
        with mock.patch.object(MOD, "urlopen", side_effect=lambda req, timeout=180: io.BytesIO(payload_v1)):
            self.assertEqual(MOD.main(["--root", str(self.root), "fetch", "opencolorio"]), 0)
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

        # Dropping a bridge inside the staged SDK tree MUST fail status --strict
        sdk_dir = self.root / "shared" / "native" / "opencolorio-2.6.0"
        intruder = sdk_dir / "libocio_c_bridge.so"
        intruder.write_bytes(b"ELF-bridge")
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)
        intruder.unlink()
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

        # Build/seal bridge into separate hashed output layer outside SDK tree
        compiled_bridge = self.root / "scratch" / "libocio_c_bridge.so"
        compiled_bridge.write_bytes(b"ELF-bridge-v1")
        if os.name != "nt":
            os.chmod(compiled_bridge, 0o755)
        self.assertEqual(
            MOD.main([
                "--root", str(self.root), "seal-bridge", "opencolorio",
                "--artifact", str(compiled_bridge),
            ]),
            0,
        )
        mf = MOD.verify_manifest(root=self.root)
        bdir = MOD.bridge_output_dir(mf, "opencolorio")
        self.assertFalse(bdir.is_relative_to(sdk_dir))
        self.assertTrue((bdir / "libocio_c_bridge.so").is_file())
        self.assertTrue((bdir / MOD.BRIDGE_RECEIPT_NAME).is_file())
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

        # Tampering with bridge bytes fails status --strict
        (bdir / "libocio_c_bridge.so").write_bytes(b"ELF-bridge-XX")
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)
        (bdir / "libocio_c_bridge.so").write_bytes(b"ELF-bridge-v1")
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

        # Tampering with bridge Unix mode fails status --strict on POSIX
        if os.name != "nt":
            os.chmod(bdir / "libocio_c_bridge.so", 0o644)
            self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)
            os.chmod(bdir / "libocio_c_bridge.so", 0o755)
            self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

        # Updating underlying SDK marks bridge layer stale until re-sealed
        payload_v2 = _make_zip_bytes({
            "ocio-2.6.0/LICENSE": b"BSD-3-Clause\n",
            "ocio-2.6.0/include/OpenColorIO/OpenColorIO.h": b"// ocio v2\n",
        })
        sha_v2 = _sha256_bytes(payload_v2)
        self._write_manifest(manifest_tmpl.format(sha=sha_v2))
        with mock.patch.object(MOD, "urlopen", side_effect=lambda req, timeout=180: io.BytesIO(payload_v2)):
            self.assertEqual(MOD.main(["--root", str(self.root), "fetch", "opencolorio"]), 0)
        mf2 = MOD.verify_manifest(root=self.root)
        self.assertEqual(MOD.verify_bridge_layer(mf2, mf2.packages[0]), "stale bridge")
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 1)
        # Re-sealing against updated SDK makes status --strict green again
        self.assertEqual(MOD.main(["--root", str(self.root), "seal-bridge", "opencolorio"]), 0)
        self.assertEqual(MOD.main(["--root", str(self.root), "status", "--strict"]), 0)

    def test_corrupted_and_truncated_archives_fail_closed_and_preserve_rollback(self):
        # 1. Truncated archives across zip, tar.gz, tar.xz, and tar.zst
        sample = {"clap-1.2.11/LICENSE": b"MIT License " * 64, "clap-1.2.11/include/clap/clap.h": b"#pragma once\n" * 64}
        good_zip = _make_zip_bytes(sample)
        good_tgz = _make_tar_gz_bytes(sample, compression="gz")
        good_txz = _make_tar_gz_bytes(sample, compression="xz")
        trunc_cases = [
            ("trunc.zip", good_zip[: len(good_zip) // 2]),
            ("trunc.tar.gz", good_tgz[: len(good_tgz) // 2]),
            ("trunc.tar.xz", good_txz[: len(good_txz) // 2]),
        ]
        if _HAS_ZSTD_SUPPORT:
            good_zst = _make_tar_zst_bytes(sample)
            trunc_cases.append(("trunc.tar.zst", good_zst[: len(good_zst) // 2]))
            # Valid zstd wrapper around corrupted inner tar header checksum
            raw_tar = bytearray(_make_tar_raw_bytes(sample))
            raw_tar[10] ^= 0xFF
            trunc_cases.append(("bad_inner_hdr.tar.zst", _compress_zstd_bytes(bytes(raw_tar))))
            # Corrupted zstd frame payload
            bad_zst = bytearray(good_zst)
            bad_zst[-4] ^= 0xFF
            bad_zst[-5] ^= 0xFF
            trunc_cases.append(("bad_frame.tar.zst", bytes(bad_zst)))
            # Corrupted inner pkg-*.tar.zst inside .conda
            trunc_cases.append(("bad_inner.conda", _make_zip_bytes({"pkg-fixture-1.0-0.tar.zst": bytes(bad_zst)})))

        # Corrupted zip CRC (flip compressed payload byte)
        corrupt_zip = bytearray(good_zip)
        corrupt_zip[len(good_zip) // 3] ^= 0xFF
        trunc_cases.append(("bad_crc.zip", bytes(corrupt_zip)))

        for fname, bad_bytes in trunc_cases:
            with self.subTest(corrupt_archive=fname):
                p = self.root / "scratch" / fname
                p.write_bytes(bad_bytes)
                with tempfile.TemporaryDirectory() as dest:
                    with self.assertRaises(MOD.NativeDepsError):
                        MOD.extract_archive(p, Path(dest), "clap-1.2.11")

        # 2. Rollback preservation: force-fetch a corrupt archive (whose SHA-256 matches manifest)
        # over a valid staged install -> fails closed and keeps prior valid install intact!
        manifest, pkg, target = self._stage_local_clap()
        orig_license = (target / "LICENSE").read_bytes()
        orig_receipt = (target / MOD.RECEIPT_NAME).read_bytes()
        bad_arc = self.root / "scratch" / "corrupt_clap.zip"
        bad_payload = good_zip[: len(good_zip) // 2]
        bad_arc.write_bytes(bad_payload)
        self._write_manifest(
            self._valid_pkg_toml(url=bad_arc.as_uri(), sha256=_sha256_bytes(bad_payload))
        )
        mf_bad = MOD.verify_manifest(root=self.root, allow_local_urls=True)
        with self.assertRaises(MOD.NativeDepsError):
            MOD.fetch_package(mf_bad, mf_bad.packages[0], force=True)
        self.assertEqual((target / "LICENSE").read_bytes(), orig_license)
        self.assertEqual((target / MOD.RECEIPT_NAME).read_bytes(), orig_receipt)
        self.assertEqual(MOD.package_status(manifest)[0]["state"], "staged")

    def _verify_linux_and_windows_manifest_copy(
        self, label: str, manifest_src: Path, patch_path: Path
    ) -> tuple[Path, bool]:
        patched_root = self.root / f"patched-repo-{label}"
        (patched_root / "native").mkdir(parents=True)
        shutil.copy2(ROOT / "broadsword.toml", patched_root / "broadsword.toml")
        copied_manifest = patched_root / "native" / "manifest.toml"
        shutil.copy2(manifest_src, copied_manifest)

        already_has_linux = "[packages.targets.linux-x86_64]" in copied_manifest.read_text(encoding="utf-8")
        applied_patch = False
        if not already_has_linux:
            self.assertTrue(patch_path.is_file(), f"missing proposed manifest patch at {patch_path}")
            if shutil.which("patch") is None:
                self.fail("`patch` CLI is required to verify NE-02-manifest.patch")
            res = subprocess.run(
                ["patch", "-p1", "-i", str(patch_path)],
                cwd=patched_root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"patch failed: {res.stdout}\n{res.stderr}")
            applied_patch = True

        mf_linux = MOD.verify_manifest(root=patched_root, target_platform="linux-x86_64")
        self.assertEqual(len(mf_linux.packages), 10)
        by_id = {p.id: p for p in mf_linux.packages}
        for src_id in ("ffmpeg-lgpl", "opencolorio", "occt", "proj-gdal", "openusd-native", "oidn", "embree"):
            p = by_id[src_id]
            self.assertEqual(p.kind, "source-build")
            self.assertEqual(p.platform, "linux-x86_64")
            self.assertEqual(p.build_script, f"native/build/build-{src_id}.sh")
            self.assertEqual(p.install_prefix, f"{src_id}-{p.version}-linux-x86_64")
        self.assertCountEqual(
            [(source.id, source.sha256) for source in by_id["proj-gdal"].sources],
            [
                ("proj", "791a0610547eeabb17006cfd49cdbd2034f3240f47ed5e88a1031811f4e2bcf3"),
                ("gdal", "a3348c2102dd91962290007d7c293b467bb1b0cd89f086f24bb97b9b653a9804"),
                ("sqlite", "a3db587a1b92ee5ddac2f66b3edb41b26f9c867275782d46c3a088977d6a5b18"),
                ("tiff", "b92017489bdc1db3a4c97191aa4b75366673cb746de0dce5d7a749d5954681ba"),
                ("curl", "40df79166e74aa20149365e11ee4c798a46ad57c34e4f68fd13100e2c9a91946"),
                ("geos", "3c20919cda9a505db07b5216baa980bacdaa0702da715b43f176fb07eff7e716"),
            ],
        )
        self.assertEqual(by_id["lldb-dap"].kind, "archive")
        self.assertIn("LLVM-23.1.7-Linux-X64.tar.xz", by_id["lldb-dap"].url)
        self.assertEqual(by_id["clap"].platform, "any")
        self.assertEqual(by_id["openusd-fixtures"].platform, "any")

        # Existing Windows targets remain valid and intact
        mf_win = MOD.verify_manifest(root=patched_root, target_platform="windows-x86_64")
        self.assertEqual(len(mf_win.packages), 10)
        win_by_id = {p.id: p for p in mf_win.packages}
        self.assertEqual(win_by_id["ffmpeg-lgpl"].platform, "windows-x86_64")
        self.assertEqual(win_by_id["ffmpeg-lgpl"].kind, "archive")
        self.assertEqual(win_by_id["clap"].platform, "any")

        # Unsupported platform fails closed
        with self.assertRaisesRegex(MOD.NativeDepsError, "no target defined for platform 'macos-aarch64'"):
            MOD.verify_manifest(root=patched_root, target_platform="macos-aarch64")
        return copied_manifest, applied_patch

    def test_manifest_patch_applies_and_validates_on_linux_and_windows(self):
        patch_path = ROOT / "review" / "linux-native" / "NE-02-manifest.patch"
        repo_manifest = ROOT / "native" / "manifest.toml"
        repo_already_patched = "[packages.targets.linux-x86_64]" in repo_manifest.read_text(encoding="utf-8")

        # State 1: real repo manifest (applies patch before merge; skips patch once already applied)
        result_manifest, applied = self._verify_linux_and_windows_manifest_copy(
            "repo", repo_manifest, patch_path
        )
        self.assertEqual(applied, not repo_already_patched)

        # State 2: already-applied manifest must skip `patch` and still pass all assertions
        with self.subTest(state="already-applied-manifest"):
            _, applied_second = self._verify_linux_and_windows_manifest_copy(
                "already-applied", result_manifest, patch_path
            )
            self.assertFalse(applied_second)


if __name__ == "__main__":
    unittest.main()
