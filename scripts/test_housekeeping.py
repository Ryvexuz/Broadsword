#!/usr/bin/env python3
"""Unit and integration tests for scripts/housekeeping.py."""

from __future__ import annotations

import json
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import housekeeping as hk  # noqa: E402


def _make_old(path: Path, hours: float) -> None:
    ts = time.time() - hours * 3600.0
    os.utime(path, (ts, ts))


@contextmanager
def _held_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class HousekeepingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="hk_test_")
        self.root = Path(self._tmp.name)
        for d in (
            "scratch/logs",
            "scratch/usd-oracle-venv",
            "build/bin",
            "build/main.bins",
            "build/debug/build/demo",
            "build/tmp/run-1",
            "projects/demo",
            "evidence",
            "3d image test",
            "state",
            "shared/native/occt-8.0.2/Library/bin",
            "shared/native/proj-gdal-3.13.3/Library/bin",
            "worktrees",
            ".git",
        ):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        (self.root / "broadsword.toml").write_text(
            'disk_floor_gb = 20\nscratch_max_age_hours = 24\nsweep_older_than_days = 7\n',
            encoding="utf-8",
        )
        (self.root / "scratch/.gitkeep").write_text("", encoding="utf-8")
        (self.root / "build/bin/broadsword.exe").write_bytes(b"MZ_BIN")
        (self.root / "build/main.bins/demo.exe").write_bytes(b"MAIN_BIN")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_protected_paths_refused_by_validator(self) -> None:
        allowed = (self.root / "scratch", self.root / "build")
        protected_rel_paths = [
            ".git/HEAD",
            "projects/demo/Cargo.toml",
            "evidence/report.md",
            "3d image test/ref.png",
            "state/jobs/j1.rec",
            "docs/nodes/0.1.md",
            "native/manifest.toml",
            "shared/native/occt-8.0.2/Library/bin/zlib.dll",
            "LL/data.txt",
            "LRM/data.txt",
            "LGRM/data.txt",
            "broadsword.toml",
            "build/bin/broadsword.exe",
            "build/main.bins/demo.exe",
            "build/.rustc_info.json",
            "scratch/usd-oracle-venv/pyvenv.cfg",
            "scratch/usd_oracle_eval.py",
            "scratch/.gitkeep",
            "scratch",
            "build",
        ]
        for rel in protected_rel_paths:
            with self.subTest(rel=rel):
                with self.assertRaises(hk.SafetyError):
                    hk.validate_clean_path(self.root, Path(rel), allowed)

    def test_traversal_and_control_char_rejected(self) -> None:
        allowed = (self.root / "scratch",)
        for bad in ("scratch/../projects/demo", "../outside", "scratch/a\x00b", ""):
            with self.subTest(bad=bad):
                with self.assertRaises(hk.SafetyError):
                    hk.validate_clean_path(self.root, Path(bad), allowed)

        bad_toml = self.root / "broadsword.toml"
        bad_toml.write_text('scratch_dir = "../escape"\n', encoding="utf-8")
        with self.assertRaises(hk.SafetyError):
            hk.load_config(self.root)

    def test_reparse_junction_rejected_and_not_traversed(self) -> None:
        target_protected = self.root / "evidence"
        secret_file = target_protected / "do_not_delete.log"
        secret_file.write_text("evidence log", encoding="utf-8")
        _make_old(secret_file, 200)

        junction = self.root / "scratch/test-junction"
        if os.name == "nt":
            res = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(junction), str(target_protected)],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode != 0:
                self.skipTest(f"mklink /J unavailable: {res.stderr}")
        else:
            os.symlink(target_protected, junction)

        try:
            allowed = (self.root / "scratch",)
            with self.assertRaises(hk.SafetyError):
                hk.validate_clean_path(self.root, junction / "do_not_delete.log", allowed)

            report = hk.run_clean(self.root, apply=True, max_scratch_age_hours=1)
            self.assertGreaterEqual(report["symlinks_skipped"], 1)
            self.assertTrue(secret_file.exists(), "junction target must never be deleted")
            (self.root / "broadsword.toml").write_text('state_dir = "scratch/test-junction/locks"\n')
            with self.assertRaises(hk.SafetyError):
                hk.run_clean(self.root, apply=True, include_reproducible_build=True)
            self.assertFalse((target_protected / "locks").exists())
        finally:
            if junction.exists() or hk.is_link_or_reparse(junction):
                if os.name == "nt":
                    subprocess.run(["cmd", "/c", "rmdir", str(junction)], check=False)
                else:
                    junction.unlink()

    def test_dry_run_zero_deletion_invariant(self) -> None:
        old_log = self.root / "scratch/logs/old.log"
        old_log.write_bytes(b"A" * 4096)
        _make_old(old_log, 100)

        old_test_file = self.root / "scratch/test-123/artifact.bin"
        old_test_file.parent.mkdir(parents=True)
        old_test_file.write_bytes(b"B" * 2048)
        _make_old(old_test_file, 100)

        res = hk.run_clean(self.root, apply=False, max_scratch_age_hours=24)
        self.assertEqual(res["mode"], "dry-run")
        self.assertEqual(res["candidate_files"], 2)
        self.assertEqual(res["candidate_logical_bytes"], 6144)
        self.assertEqual(res["deleted_files"], 0)
        self.assertEqual(res["freed_logical_bytes"], 0)
        self.assertTrue(old_log.exists())
        self.assertTrue(old_test_file.exists())

    def test_uncertain_files_and_protected_entries_preserved(self) -> None:
        # Old disposable files (must be deleted)
        old_log = self.root / "scratch/logs/old.log"
        old_log.write_bytes(b"X" * 512)
        _make_old(old_log, 48)

        old_dump = self.root / "scratch/n13-tests.txt"
        old_dump.write_bytes(b"Y" * 1024)
        _make_old(old_dump, 48)

        old_temp_dir_file = self.root / "scratch/pg-run-1/out.dat"
        old_temp_dir_file.parent.mkdir(parents=True)
        old_temp_dir_file.write_bytes(b"Z" * 256)
        _make_old(old_temp_dir_file, 48)

        # Read-only git object file inside disposable test repo (Windows PermissionError case)
        ro_git_obj = self.root / "scratch/pg-run-1/.git/objects/ab/cdef01"
        ro_git_obj.parent.mkdir(parents=True)
        ro_git_obj.write_bytes(b"G" * 128)
        _make_old(ro_git_obj, 48)
        os.chmod(ro_git_obj, 0o444)

        # Fresh disposable file (must survive by age)
        fresh_log = self.root / "scratch/logs/fresh.log"
        fresh_log.write_bytes(b"F" * 100)

        # Protected venv + eval script (must survive even when very old)
        venv_file = self.root / "scratch/usd-oracle-venv/lib.py"
        venv_file.write_bytes(b"V" * 300)
        _make_old(venv_file, 500)
        eval_script = self.root / "scratch/usd_oracle_eval.py"
        eval_script.write_bytes(b"E" * 200)
        _make_old(eval_script, 500)

        # Uncertain / unclassified files and folders (must survive even when very old)
        uncertain_root = self.root / "scratch/important_notes.md"
        uncertain_root.write_bytes(b"U" * 400)
        _make_old(uncertain_root, 500)

        uncertain_script = self.root / "scratch/custom_tool.py"
        uncertain_script.write_bytes(b"P" * 300)
        _make_old(uncertain_script, 500)

        uncertain_dir_file = self.root / "scratch/user_bundle/notes.log"
        uncertain_dir_file.parent.mkdir(parents=True)
        uncertain_dir_file.write_bytes(b"D" * 500)
        _make_old(uncertain_dir_file, 500)

        uncertain_empty_dir = self.root / "scratch/user_empty_folder"
        uncertain_empty_dir.mkdir()

        # Explicit --preserve inside disposable category
        preserved_render = self.root / "scratch/character_render/keep.png"
        preserved_render.parent.mkdir(parents=True)
        preserved_render.write_bytes(b"R" * 700)
        _make_old(preserved_render, 500)

        res = hk.run_clean(
            self.root,
            apply=True,
            max_scratch_age_hours=24,
            preserve=["character_render"],
        )
        self.assertEqual(res["deleted_files"], 4)
        self.assertEqual(res["freed_logical_bytes"], 512 + 1024 + 256 + 128)
        self.assertFalse(old_log.exists())
        self.assertFalse(old_dump.exists())
        self.assertFalse(old_temp_dir_file.exists())
        self.assertFalse(ro_git_obj.exists())
        self.assertFalse(old_temp_dir_file.parent.exists(), "empty disposable subdir should be pruned")

        self.assertTrue(fresh_log.exists())
        self.assertTrue(venv_file.exists())
        self.assertTrue(eval_script.exists())
        self.assertTrue(uncertain_root.exists())
        self.assertTrue(uncertain_script.exists())
        self.assertTrue(uncertain_dir_file.exists())
        self.assertTrue(uncertain_empty_dir.exists())
        self.assertTrue(preserved_render.exists())
        self.assertEqual(res["preserved_uncertain"]["files"], 3)
        self.assertEqual(res["preserved_uncertain"]["logical_bytes"], 1200)

    def test_auto_if_below_gb_threshold(self) -> None:
        old_log = self.root / "scratch/logs/old.log"
        old_log.write_bytes(b"L" * 1024)
        _make_old(old_log, 100)

        gib = 1024 ** 3
        skipped = hk.run_clean(
            self.root,
            apply=True,
            max_scratch_age_hours=24,
            auto_if_below_gb=20.0,
            free_bytes_override=25 * gib,
        )
        self.assertTrue(skipped["skipped"])
        self.assertEqual(skipped["deleted_files"], 0)
        self.assertTrue(old_log.exists())

        triggered = hk.run_clean(
            self.root,
            apply=True,
            max_scratch_age_hours=24,
            auto_if_below_gb=20.0,
            free_bytes_override=15 * gib,
        )
        self.assertFalse(triggered["skipped"])
        self.assertEqual(triggered["deleted_files"], 1)
        self.assertFalse(old_log.exists())

    def test_reproducible_build_clean_protects_bin_and_main_bins(self) -> None:
        stale_obj = self.root / "build/debug/build/demo/old.rlib"
        stale_obj.write_bytes(b"R" * 2048)
        _make_old(stale_obj, 10 * 24)

        fresh_obj = self.root / "build/debug/build/demo/fresh.rlib"
        fresh_obj.write_bytes(b"N" * 1024)

        stale_tmp = self.root / "build/tmp/run-1/temp.txt"
        stale_tmp.write_bytes(b"T" * 512)
        _make_old(stale_tmp, 48)

        _make_old(self.root / "build/bin/broadsword.exe", 500)
        _make_old(self.root / "build/main.bins/demo.exe", 500)

        # Without --include-reproducible-build, build/ is untouched
        no_build = hk.run_clean(self.root, apply=True, max_scratch_age_hours=24, max_build_age_days=7)
        self.assertEqual(no_build["deleted_files"], 0)
        self.assertTrue(stale_obj.exists())
        self.assertTrue(stale_tmp.exists())

        # With --include-reproducible-build, stale build artifacts are removed while bin/main.bins/fresh survive
        with_build = hk.run_clean(
            self.root,
            apply=True,
            max_scratch_age_hours=24,
            max_build_age_days=7,
            include_reproducible_build=True,
        )
        self.assertEqual(with_build["deleted_files"], 2)
        self.assertFalse(stale_obj.exists())
        self.assertFalse(stale_tmp.exists())
        self.assertTrue(fresh_obj.exists())
        self.assertTrue((self.root / "build/bin/broadsword.exe").exists())
        self.assertTrue((self.root / "build/main.bins/demo.exe").exists())

    def test_build_clean_defers_while_a_worker_or_cargo_holds_a_lock(self) -> None:
        artifact = self.root / "build/debug/build/demo/old.rlib"
        for name in ("state/build.lock", "build/debug/.cargo-build-lock",
                     "build/custom/.cargo-lock", "build/release/.cargo-artifact-lock",
                     "build/x86_64-pc-windows-msvc/debug/.cargo-lock"):
            with _held_lock(self.root / name):
                artifact.parent.mkdir(parents=True, exist_ok=True)
                artifact.write_bytes(b"worktree output")
                _make_old(artifact, 10 * 24)
                report = hk.run_clean(self.root, apply=True, include_reproducible_build=True, prune_cargo_age=True)
                self.assertEqual(report["deleted_files"], 0)
                self.assertEqual(artifact.read_bytes(), b"worktree output")
                lock = str(self.root.resolve(strict=True) / name)
                self.assertIn(lock, report["errors"][0])
                self.assertEqual(report["cargo_unit_prune"]["active_locks"], [lock])
                self.assertIn(lock, report["cargo_unit_prune"]["errors"][0])
            unlocked = hk.run_clean(self.root, apply=True, include_reproducible_build=True)
            self.assertEqual(unlocked["deleted_files"], 1)
            self.assertFalse(artifact.exists())
        self.assertEqual((self.root / "build/bin/broadsword.exe").read_bytes(), b"MZ_BIN")

    def test_invalid_cargo_lock_refuses_cleanup_and_releases_build_lock(self) -> None:
        marker = self.root / "build/debug/.cargo-build-lock"
        marker.mkdir()
        with self.assertRaises(hk.SafetyError):
            hk.run_clean(self.root, apply=True, include_reproducible_build=True)
        marker.rmdir()
        with _held_lock(self.root / "state/build.lock"):
            report = hk.run_clean(self.root, apply=True, prune_cargo_age=True)
            self.assertIn("pruning skipped", report["errors"][0])

    def test_dry_run_never_creates_a_build_lock(self) -> None:
        artifact = self.root / "build/debug/build/demo/old.rlib"
        artifact.write_bytes(b"old")
        _make_old(artifact, 10 * 24)
        report = hk.run_clean(self.root, include_reproducible_build=True, prune_cargo_age=True)
        self.assertEqual(report["candidate_files"], 1)
        self.assertEqual(artifact.read_bytes(), b"old")
        self.assertFalse((self.root / "state/build.lock").exists())

    def test_audit_logical_allocated_duplicates_and_stray_target(self) -> None:
        # Identical DLL in two native bundles
        dll_bytes = b"MZ" + b"\xab" * 4094
        p1 = self.root / "shared/native/occt-8.0.2/Library/bin/zlib.dll"
        p2 = self.root / "shared/native/proj-gdal-3.13.3/Library/bin/zlib.dll"
        p1.write_bytes(dll_bytes)
        p2.write_bytes(dll_bytes)

        # Stray target/ inside projects/
        stray_file = self.root / "projects/demo/target/debug/out.bin"
        stray_file.parent.mkdir(parents=True)
        stray_file.write_bytes(b"S" * 1024)

        cargo_home = self.root / "fake_cargo"
        (cargo_home / "registry").mkdir(parents=True)
        (cargo_home / "registry/crate.crate").write_bytes(b"C" * 512)

        report = hk.run_audit(self.root, cargo_home=cargo_home)
        self.assertEqual(report["shared_native"]["total"]["files"], 2)
        self.assertEqual(report["shared_native"]["total"]["logical_bytes"], 8192)
        self.assertGreaterEqual(report["shared_native"]["total"]["allocated_bytes"], 0)
        self.assertIn("zlib.dll", report["shared_native"]["duplicate_dlls"])
        dup = report["shared_native"]["duplicate_dlls"]["zlib.dll"]
        self.assertTrue(dup["cross_bundle"])
        self.assertTrue(dup["same_sha256"])
        self.assertEqual(report["shared_native"]["cross_bundle_excess_logical_bytes"], 4096)

        self.assertEqual(len(report["stray_targets"]), 1)
        self.assertEqual(report["stray_targets"][0]["path"], "projects/demo/target")
        self.assertEqual(report["stray_targets"][0]["logical_bytes"], 1024)
        self.assertEqual(report["cargo_cache"]["registry"]["logical_bytes"], 512)

        # CLI --json smoke check
        cli_proc = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve().parent / "housekeeping.py"), "audit", "--root", str(self.root), "--json"],
            env={**os.environ, "USERPROFILE": str(self.root), "HOME": str(self.root)},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(cli_proc.returncode, 0, cli_proc.stderr)
        parsed = json.loads(cli_proc.stdout)
        self.assertEqual(parsed["disk"]["disk_floor_gb"], 20.0)
        self.assertIn("layout", parsed["build"])
        self.assertIn("cargo_sweep", parsed)

    def test_cargo_sweep_validation_dry_run_and_protected_preservation(self) -> None:
        (self.root / "Cargo.toml").write_text(
            '[package]\nname = "hk_demo"\nversion = "0.1.0"\nedition = "2021"\n\n[workspace]\n',
            encoding="utf-8",
        )
        (self.root / "src").mkdir(exist_ok=True)
        (self.root / "src/lib.rs").write_text("pub fn ok() -> i32 { 1 }\n", encoding="utf-8")

        # Create legacy cargo layout decoy artifact + uncertain scratch file
        fp_dir = self.root / "build/debug/.fingerprint/decoy-0123456789abcdef"
        fp_dir.mkdir(parents=True, exist_ok=True)
        fp_file = fp_dir / "lib-decoy"
        fp_file.write_text("x", encoding="utf-8")
        _make_old(fp_file, 30 * 24)
        deps_dir = self.root / "build/debug/deps"
        deps_dir.mkdir(parents=True, exist_ok=True)
        decoy_rlib = deps_dir / "libdecoy-0123456789abcdef.rlib"
        decoy_rlib.write_bytes(b"R" * 1024)
        _make_old(decoy_rlib, 30 * 24)

        uncertain_file = self.root / "scratch/keep_uncertain.dat"
        uncertain_file.write_bytes(b"U" * 128)
        _make_old(uncertain_file, 500)

        # Validation rejects traversal, bad maxsize, negative/NaN days, and missing Cargo.toml
        with self.assertRaises(hk.SafetyError):
            hk.run_cargo_sweep(self.root, manifests=[Path("../outside")])
        with self.assertRaises(hk.SafetyError):
            hk.run_cargo_sweep(self.root, manifests=[self.root / "projects/.."])
        with self.assertRaises(hk.SafetyError):
            hk.run_cargo_sweep(self.root, manifests=[Path("projects/demo")])
        with self.assertRaises(ValueError):
            hk.run_cargo_sweep(self.root, older_than_days=-1)
        with self.assertRaises(ValueError):
            hk.run_cargo_sweep(self.root, older_than_days=float("nan"))
        with self.assertRaises(ValueError):
            hk.run_cargo_sweep(self.root, max_size="10GB;rm")

        # Missing binary fails closed cleanly without deleting anything
        missing = hk.run_cargo_sweep(
            self.root,
            apply=True,
            cargo_sweep_bin=self.root / "no-such-cargo-sweep.exe",
        )
        self.assertFalse(missing["available"])
        self.assertFalse(missing["applied"])
        self.assertTrue(decoy_rlib.exists())

        # Dry-run with a fake sweep wrapper verifies flags and zero deletion
        log_file = self.root / "scratch/sweep-args.txt"
        wrapper_py = self.root / "scratch/fake_sweep.py"
        wrapper_py.write_text(
            f'#!/usr/bin/env python3\nimport os, sys\nopen(r"{log_file}", "a", encoding="utf-8").write(os.environ.get("CARGO_TARGET_DIR", "") + "|" + " ".join(sys.argv[1:]) + "\\n")\nprint("Would clean: 1024 bytes")\n',
            encoding="utf-8",
        )
        if os.name == "nt":
            wrapper = self.root / "scratch/fake_sweep.cmd"
            wrapper.write_text(f'@echo off\r\n"{sys.executable}" -I -B "{wrapper_py}" %*\r\n', encoding="utf-8")
        else:
            wrapper = wrapper_py
            os.chmod(wrapper, 0o755)

        dry = hk.run_cargo_sweep(
            self.root,
            apply=False,
            older_than_days=7,
            manifests=[self.root],
            cargo_sweep_bin=wrapper,
        )
        self.assertTrue(dry["available"])
        self.assertEqual(dry["mode"], "dry-run")
        self.assertFalse(dry["applied"])
        self.assertEqual(dry["errors"], [])
        recorded = log_file.read_text(encoding="utf-8")
        self.assertIn("--dry-run", recorded)
        self.assertIn("--time 7", recorded)
        self.assertEqual(dry["manifests"], [str(self.root.resolve(strict=True))])
        self.assertIn(str(self.root.resolve(strict=True) / "build"), recorded)
        self.assertTrue(decoy_rlib.exists())

        with _held_lock(self.root / "build/debug/.cargo-artifact-lock"):
            busy = hk.run_cargo_sweep(self.root, apply=True, manifests=[self.root], cargo_sweep_bin=wrapper)
            self.assertFalse(busy["applied"])
            self.assertEqual(busy["runs"], [])
            self.assertEqual(log_file.read_text(encoding="utf-8"), recorded)

        # If real cargo-sweep is installed, verify real dry-run preserves decoy and apply removes ONLY stale decoy
        real_sweep = hk.find_cargo_sweep()
        if real_sweep is not None:
            real_dry = hk.run_cargo_sweep(self.root, apply=False, older_than_days=7, manifests=[self.root])
            self.assertEqual(real_dry["errors"], [], real_dry)
            self.assertTrue(decoy_rlib.exists(), "dry-run must never delete")
            real_apply = hk.run_cargo_sweep(self.root, apply=True, older_than_days=7, manifests=[self.root])
            self.assertEqual(real_apply["errors"], [], real_apply)
            self.assertTrue(real_apply["applied"])
            self.assertFalse(decoy_rlib.exists(), "real cargo-sweep should remove stale legacy decoy")
            self.assertTrue((self.root / "build/bin/broadsword.exe").exists())
            self.assertTrue((self.root / "build/main.bins/demo.exe").exists())
            self.assertTrue(uncertain_file.exists())

        # CLI `sweep --json` smoke check
        sweep_cli = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve().parent / "housekeeping.py"), "sweep", "--root", str(self.root), "--dry-run", "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        expected_rc = 0 if real_sweep is not None else 1
        self.assertEqual(sweep_cli.returncode, expected_rc, sweep_cli.stderr)
        sweep_parsed = json.loads(sweep_cli.stdout)
        self.assertEqual(sweep_parsed["mode"], "dry-run")
        self.assertEqual(sweep_parsed["available"], real_sweep is not None)

    def test_references_evidence_protected_and_prune_cargo_age_respects_active_locks(self):
        # 1. Protected directories inside scratch (`references`, `evidence`, `3d image test`) must survive cleanup.
        for pdir in ("references", "evidence", "3d image test"):
            f = self.root / "scratch" / pdir / "asset.bin"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"PROTECTED" * 100)
            _make_old(f, 500)
        self.assertIn("references", hk.PROTECTED_ROOT_NAMES)

        # 2. Cargo 1.100 per-unit cache dirs: one wholly stale, one mixed-age (fresh out file), one fresh.
        old_unit = self.root / "build/debug/build/old_crate/0123456789abcdef"
        (old_unit / "out").mkdir(parents=True, exist_ok=True)
        old_fp = old_unit / "fingerprint"
        old_out = old_unit / "out/gen.rs"
        old_fp.write_text("fp", encoding="utf-8")
        old_out.write_text("gen" * 500, encoding="utf-8")
        _make_old(old_fp, 20 * 24)
        _make_old(old_out, 20 * 24)
        os.utime(old_unit, (time.time() - 20 * 86400, time.time() - 20 * 86400))

        mixed_unit = self.root / "build/debug/build/mixed_crate/abcdef0123456789"
        (mixed_unit / "out").mkdir(parents=True, exist_ok=True)
        mix_old = mixed_unit / "fingerprint"
        mix_new = mixed_unit / "out/active.rs"
        mix_old.write_text("fp", encoding="utf-8")
        mix_new.write_text("active", encoding="utf-8")
        _make_old(mix_old, 20 * 24)

        # Hold build.lock -> prune_cargo_age must skip cleanly with zero deletions.
        build_lock = self.root / "state/build.lock"
        with _held_lock(build_lock):
            locked_res = hk.run_clean(
                self.root,
                apply=True,
                max_scratch_age_hours=24,
                max_build_age_days=7,
                prune_cargo_age=True,
            )
            self.assertTrue(locked_res["cargo_unit_prune"]["skipped_active_lock"])
            self.assertTrue(old_unit.exists(), "must never prune while build.lock is held")

        # Unlock -> apply prunes ONLY the wholly stale unit dir, preserves mixed unit and protected scratch dirs.
        res = hk.run_clean(
            self.root,
            apply=True,
            max_scratch_age_hours=24,
            max_build_age_days=7,
            prune_cargo_age=True,
        )
        prune = res["cargo_unit_prune"]
        self.assertFalse(prune["skipped_active_lock"])
        self.assertEqual(prune["deleted_units"], 1)
        self.assertFalse(old_unit.exists())
        self.assertTrue(mix_old.exists(), "mixed-age unit must stay intact atomically")
        self.assertTrue(mix_new.exists())
        for pdir in ("references", "evidence", "3d image test"):
            self.assertTrue((self.root / "scratch" / pdir / "asset.bin").is_file())

    def test_protected_stage4_mitsuba_tools_and_workloads_survive_cleanup(self) -> None:
        protected_files = [
            "mitsuba-venv/Scripts/python.exe",
            "tools/blender/blender.exe",
            "broadsword_workloads_for_ll/workload.txt",
            "broadsword_workloads_for_ll.md",
            "stage4_ll_reconcile.md",
            "Stage4_Audit_Ledger.md",
        ]
        for rel in protected_files:
            p = self.root / "scratch" / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("keep", encoding="utf-8")
            _make_old(p, 500)
        empty_protected_dir = self.root / "scratch/mitsuba-venv/empty-sub"
        empty_protected_dir.mkdir(parents=True, exist_ok=True)
        stale_tmp = self.root / "scratch/stale.tmp"
        stale_tmp.write_text("drop", encoding="utf-8")
        _make_old(stale_tmp, 500)

        res = hk.run_clean(self.root, apply=True, max_scratch_age_hours=24, include_reproducible_build=False)
        self.assertEqual(res["deleted_files"], 1, res)
        self.assertFalse(stale_tmp.exists())
        self.assertTrue(empty_protected_dir.is_dir(), "empty dir inside protected scratch subdir must not be pruned")
        for rel in protected_files:
            self.assertTrue((self.root / "scratch" / rel).is_file(), f"protected scratch entry deleted: {rel}")
            with self.assertRaises(hk.SafetyError):
                hk.validate_clean_path(
                    self.root,
                    self.root / "scratch" / rel,
                    (self.root / "scratch", self.root / "build"),
                )

    def test_prune_keeps_nested_install_evidence_and_preserved_files(self) -> None:
        self._check_retained_outputs(prune=True)

    def test_build_clean_keeps_nested_install_evidence_and_preserved_files(self) -> None:
        self._check_retained_outputs(prune=False)

    def _check_retained_outputs(self, *, prune: bool) -> None:
        base = Path("build/debug/build/demo")
        install = base / "aa/bin"
        (self.root / "broadsword.toml").write_text(f'install_dir = "{install.as_posix()}"\n')
        saved = base / "cc/out/retain.txt"
        protected = [install / "broadsword.exe", base / "bb/out/evidence/run.log", saved]
        disposable = base / "dd/out/test.rlib"
        for rel in [*protected, disposable]:
            file = self.root / rel
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"retained")
            _make_old(file, 24 * 20)
            _make_old(self.root / base / rel.relative_to(base).parts[0], 24 * 20)
        report = hk.run_clean(
            self.root, apply=True, include_reproducible_build=not prune,
            prune_cargo_age=prune, preserve=[saved.as_posix()],
        )
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["deleted_files"], 1)
        self.assertFalse((self.root / disposable).exists())
        for rel in protected:
            self.assertEqual((self.root / rel).read_bytes(), b"retained")

    def test_enforces_20gb_floor_and_protects_custom_install_dir(self) -> None:
        (self.root / "broadsword.toml").write_text(
            'disk_floor_gb = 15\n', encoding="utf-8"
        )
        with self.assertRaises(hk.SafetyError):
            hk.load_config(self.root)

        (self.root / "broadsword.toml").write_text(
            'disk_floor_gb = 20\ninstall_dir = "custom_bin"\n', encoding="utf-8"
        )
        cfg = hk.load_config(self.root)
        self.assertEqual(cfg.disk_floor_gb, 20.0)
        self.assertEqual(cfg.install_dir, "custom_bin")
        custom_bin = self.root / "custom_bin/broadsword.exe"
        custom_bin.parent.mkdir(parents=True, exist_ok=True)
        custom_bin.write_bytes(b"BIN")
        with self.assertRaises(hk.SafetyError):
            hk.validate_clean_path(
                self.root,
                custom_bin,
                (self.root / "scratch", self.root / "build"),
                protected_paths=(Path(cfg.install_dir),),
            )
        with self.assertRaises(hk.SafetyError):
            hk.validate_clean_path(self.root, Path("tools/bin/broadsword.exe"), (self.root / "scratch",))


if __name__ == "__main__":
    unittest.main(verbosity=2)
