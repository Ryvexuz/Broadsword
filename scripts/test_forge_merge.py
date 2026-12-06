"""Tests for scripts/forge_merge.py (pure rules, live forge check, and real Git merge-tree batches)."""

import sys

sys.dont_write_bytecode = True

from pathlib import Path
import shutil
import subprocess
import unittest
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import forge_merge


def _pkg(pid: str, name: str, manifest: str, deps: list[dict] | None = None) -> dict:
    return {
        "id": pid,
        "name": name,
        "manifest_path": manifest,
        "dependencies": deps or [],
    }


def _sample_metadata() -> dict:
    root = "C:/ws/forge"
    return {
        "workspace_root": root,
        "workspace_members": [
            "id-num",
            "id-scene",
            "id-cad",
            "id-img",
            "id-brush",
        ],
        "packages": [
            _pkg("id-num", "numerics", f"{root}/core/numerics/Cargo.toml", []),
            _pkg(
                "id-scene",
                "scene",
                f"{root}/core/scene/Cargo.toml",
                [{"name": "numerics", "path": "../numerics"}],
            ),
            _pkg(
                "id-cad",
                "constraint-sketch",
                f"{root}/groups/cad/constraint-sketch/Cargo.toml",
                [{"name": "numerics", "path": "../../core/numerics"}],
            ),
            _pkg(
                "id-img",
                "raster",
                f"{root}/groups/image/raster/Cargo.toml",
                [{"name": "scene", "path": "../../../core/scene"}],
            ),
            _pkg(
                "id-brush",
                "brush-engine",
                f"{root}/groups/image/brush-engine/Cargo.toml",
                [{"name": "raster", "path": "../raster"}],
            ),
        ],
    }


class TestDepRules(unittest.TestCase):
    def test_valid_edges_pass(self):
        meta = _sample_metadata()
        self.assertEqual(forge_merge.check_workspace_deps(meta), [])

    def test_strict_intra_group_catches_same_mode_dep(self):
        meta = _sample_metadata()
        errs = forge_merge.check_workspace_deps(meta, strict_no_intra_group=True)
        self.assertTrue(any("brush-engine" in e and "raster" in e for e in errs), errs)

    def test_core_to_group_forbidden(self):
        meta = _sample_metadata()
        meta["packages"][1]["dependencies"].append(
            {"name": "constraint-sketch", "path": "../../groups/cad/constraint-sketch"}
        )
        errs = forge_merge.check_workspace_deps(meta)
        self.assertTrue(any("forbidden ADR 0004 edge" in e and "scene" in e for e in errs), errs)

    def test_cross_group_forbidden(self):
        meta = _sample_metadata()
        meta["packages"][2]["dependencies"].append(
            {"name": "raster", "path": "../../image/raster"}
        )
        errs = forge_merge.check_workspace_deps(meta)
        self.assertTrue(
            any("cross-group" in e and "constraint-sketch" in e and "raster" in e for e in errs),
            errs,
        )

    def test_outside_layout_member_fails(self):
        meta = _sample_metadata()
        meta["workspace_members"].append("id-stray")
        meta["packages"].append(_pkg("id-stray", "stray", "C:/ws/forge/tools/stray/Cargo.toml"))
        errs = forge_merge.check_workspace_deps(meta)
        self.assertTrue(any("outside `core/*` and `groups/*/*`" in e for e in errs), errs)

    def test_escaping_path_dep_fails(self):
        meta = _sample_metadata()
        meta["packages"][2]["dependencies"].append({"name": "ext", "path": "../../../../outside"})
        errs = forge_merge.check_workspace_deps(meta)
        self.assertTrue(any("escapes workspace_root" in e for e in errs), errs)

    def test_live_forge_passes_check_deps(self):
        forge_dir = Path(__file__).resolve().parent.parent / "projects" / "forge"
        rc = forge_merge.main(["check-deps", "--forge", str(forge_dir)])
        self.assertEqual(rc, 0)


class TestAffectedSelection(unittest.TestCase):
    def test_single_crate_edit_is_scoped(self):
        meta = _sample_metadata()
        mode, direct, affected, _ = forge_merge.select_affected(
            meta, ["groups/cad/constraint-sketch/src/solver.rs"]
        )
        self.assertEqual(mode, "SCOPED")
        self.assertEqual(direct, ["constraint-sketch"])
        self.assertEqual(affected, ["constraint-sketch"])

    def test_core_edit_fans_out_transitively(self):
        meta = _sample_metadata()
        mode, direct, affected, _ = forge_merge.select_affected(meta, ["core/numerics/src/lib.rs"])
        self.assertEqual(mode, "SCOPED")
        self.assertEqual(direct, ["numerics"])
        self.assertEqual(
            affected,
            ["brush-engine", "constraint-sketch", "numerics", "raster", "scene"],
        )

    def test_global_and_unmapped_files_fail_closed_to_full(self):
        meta = _sample_metadata()
        for case in (
            [],
            ["Cargo.toml"],
            ["groups/image/raster/Cargo.lock"],
            [".cargo/config.toml"],
            ["README.md"],
        ):
            mode, direct, affected, reasons = forge_merge.select_affected(meta, case)
            self.assertEqual(mode, "FULL", f"case={case} reasons={reasons}")
            self.assertEqual(direct, [])
            self.assertEqual(affected, [])


class TestGitPreflightAndMergeBatch(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parent.parent
        self.repo = root / "scratch" / f"test_forge_merge_{uuid.uuid4().hex[:8]}"
        self.repo.mkdir(parents=True, exist_ok=True)
        self._git("init", "-b", "main")
        self._git("config", "user.name", "Forge Test")
        self._git("config", "user.email", "test@example.invalid")
        (self.repo / "crates").mkdir()
        (self.repo / "a.txt").write_text("base a\n", encoding="utf-8")
        (self.repo / "b.txt").write_text("base b\n", encoding="utf-8")
        self._git("add", ".")
        self._git("commit", "-m", "base")

    def tearDown(self):
        shutil.rmtree(self.repo, ignore_errors=True)

    def _git(self, *args: str) -> str:
        res = subprocess.run(
            ["git", "-C", str(self.repo), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0:
            raise AssertionError(f"git {args} failed: {res.stderr}\n{res.stdout}")
        return res.stdout.strip()

    def test_disjoint_branches_preflight_and_merge_batch(self):
        self._git("checkout", "-b", "feat-a")
        (self.repo / "a.txt").write_text("branch a\n", encoding="utf-8")
        self._git("commit", "-am", "edit a")

        self._git("checkout", "main")
        self._git("checkout", "-b", "feat-b")
        (self.repo / "b.txt").write_text("branch b\n", encoding="utf-8")
        self._git("commit", "-am", "edit b")

        self._git("checkout", "main")
        self.assertEqual(
            forge_merge.main(["preflight", "--forge", str(self.repo), "feat-a", "feat-b"]),
            0,
        )
        self.assertEqual((self.repo / "a.txt").read_text(encoding="utf-8"), "base a\n")

        self.assertEqual(
            forge_merge.main(["merge-batch", "--forge", str(self.repo), "feat-a", "feat-b"]),
            0,
        )
        self.assertEqual((self.repo / "a.txt").read_text(encoding="utf-8"), "branch a\n")
        self.assertEqual((self.repo / "b.txt").read_text(encoding="utf-8"), "branch b\n")

    def test_conflicting_branches_fail_preflight_without_touching_worktree(self):
        self._git("checkout", "-b", "feat-1")
        (self.repo / "a.txt").write_text("one\n", encoding="utf-8")
        self._git("commit", "-am", "one")

        self._git("checkout", "main")
        self._git("checkout", "-b", "feat-2")
        (self.repo / "a.txt").write_text("two\n", encoding="utf-8")
        self._git("commit", "-am", "two")

        self._git("checkout", "main")
        before_head = self._git("rev-parse", "HEAD")
        rc = forge_merge.main(["preflight", "--forge", str(self.repo), "feat-1", "feat-2"])
        self.assertEqual(rc, 1)
        self.assertEqual(self._git("rev-parse", "HEAD"), before_head)
        self.assertEqual(self._git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
