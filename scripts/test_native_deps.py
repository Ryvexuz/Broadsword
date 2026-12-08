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
from pathlib import Path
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
            "native_ocio_dir": "",
            "native_clap_dir": "shared/native/clap-1.2.11",
            "native_lldb_dap_dir": "shared/native/lldb-dap-23.1.7",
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
    ) -> str:
        lic_list = json.dumps(license_files if license_files is not None else ["LICENSE"])
        req_list = json.dumps(required_paths if required_paths is not None else ["include/clap/clap.h"])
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
            f"license_files = {lic_list}\n"
            f"required_paths = {req_list}\n"
        )

    def test_repo_manifest_and_config_verify_cleanly(self):
        manifest = MOD.verify_manifest(root=ROOT)
        ids = [p.id for p in manifest.packages]
        self.assertEqual(ids, ["ffmpeg-lgpl", "clap", "lldb-dap"])
        self.assertEqual(manifest.config_native_dirs["native_ocio_dir"], "")

    def test_gpl_and_unknown_licenses_rejected(self):
        for bad_lic in ("GPL-3.0", "GPL-2.0-or-later", "AGPL-3.0-only", "LGPL-2.1-with-GPL", "Proprietary"):
            with self.subTest(license=bad_lic):
                self._write_manifest(
                    self._valid_pkg_toml(lic=bad_lic, linkage="dynamic-permissive")
                )
                with self.assertRaises(MOD.NativeDepsError):
                    MOD.verify_manifest(root=self.root)

    def test_static_or_non_dynamic_lgpl_rejected(self):
        for bad_linkage in ("static", "static-lgpl", "header-only", "dynamic-permissive", "tool-process"):
            for lgpl in ("LGPL-2.1", "LGPL-2.1-or-later", "LGPL-3.0", "LGPL-3.0-or-later"):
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
        for lgpl in ("LGPL-2.1", "LGPL-2.1-or-later", "LGPL-3.0", "LGPL-3.0-or-later"):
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

    def test_forge_mirror_in_sync(self):
        forge_root = ROOT / "projects" / "forge"
        if not forge_root.is_dir():
            return
        for rel in ("native/manifest.toml", "scripts/native_deps.py"):
            src = ROOT / rel
            dst = forge_root / rel
            self.assertTrue(dst.is_file(), f"missing forge mirror file: {dst}")
            self.assertEqual(
                dst.read_bytes(),
                src.read_bytes(),
                f"forge mirror out of sync with root for {rel}",
            )


if __name__ == "__main__":
    unittest.main()
