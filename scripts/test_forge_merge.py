"""Tests for scripts/forge_merge.py (ADR 0005 4-layer DAG rules, cycles, live forge check, and Git merge-tree batches)."""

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
            "id-found",
            "id-num",
            "id-scene",
            "id-gpu",
            "id-shell",
            "id-cad",
            "id-img",
            "id-brush",
            "id-studio-shell",
            "id-desktop",
        ],
        "packages": [
            _pkg("id-found", "foundation", f"{root}/core/foundation/Cargo.toml", []),
            _pkg(
                "id-num",
                "numerics",
                f"{root}/core/numerics/Cargo.toml",
                [{"name": "foundation", "path": "../foundation"}],
            ),
            _pkg(
                "id-scene",
                "scene",
                f"{root}/core/scene/Cargo.toml",
                [{"name": "numerics", "path": "../numerics"}],
            ),
            _pkg(
                "id-gpu",
                "gpu",
                f"{root}/platform/gpu/Cargo.toml",
                [{"name": "numerics", "path": "../../core/numerics"}],
            ),
            _pkg(
                "id-shell",
                "editor-shell",
                f"{root}/platform/editor-shell/Cargo.toml",
                [{"name": "gpu", "path": "../gpu"}],
            ),
            _pkg(
                "id-cad",
                "constraint-sketch",
                f"{root}/domains/cad/constraint-sketch/Cargo.toml",
                [
                    {"name": "numerics", "path": "../../../core/numerics"},
                    {"name": "gpu", "path": "../../../platform/gpu"},
                ],
            ),
            _pkg(
                "id-img",
                "raster",
                f"{root}/domains/image/raster/Cargo.toml",
                [
                    {"name": "scene", "path": "../../../core/scene"},
                    {"name": "gpu", "path": "../../../platform/gpu"},
                ],
            ),
            _pkg(
                "id-brush",
                "brush-engine",
                f"{root}/domains/image/brush-engine/Cargo.toml",
                [
                    {"name": "raster", "path": "../raster"},
                    {"name": "editor-shell", "path": "../../../platform/editor-shell"},
                ],
            ),
            _pkg(
                "id-studio-shell",
                "studio-shell",
                f"{root}/host/studio-shell/Cargo.toml",
                [
                    {"name": "scene", "path": "../../core/scene"},
                    {"name": "editor-shell", "path": "../../platform/editor-shell"},
                    {"name": "raster", "path": "../../domains/image/raster"},
                ],
            ),
            _pkg(
                "id-desktop",
                "desktop-studio",
                f"{root}/host/desktop-studio/Cargo.toml",
                [
                    {"name": "studio-shell", "path": "../studio-shell"},
                    {"name": "constraint-sketch", "path": "../../domains/cad/constraint-sketch"},
                ],
            ),
        ],
    }


class TestDepRules(unittest.TestCase):
    def test_classify_member_four_layers_and_fail_closed(self):
        self.assertEqual(forge_merge.classify_member("core/foundation"), "core")
        self.assertEqual(forge_merge.classify_member("platform/gpu"), "platform")
        self.assertEqual(forge_merge.classify_member("domains/render/render"), "domains/render")
        self.assertEqual(forge_merge.classify_member("host/desktop-studio"), "host")
        for bad in (
            "",
            "core",
            "core/a/b",
            "platform",
            "platform/a/b",
            "domains/cad",
            "domains/cad/a/b",
            "groups/cad/constraint-sketch",
            "tools/stray",
            "../core/foundation",
        ):
            self.assertIsNone(forge_merge.classify_member(bad), f"expected None for {bad!r}")

    def test_valid_edges_pass(self):
        meta = _sample_metadata()
        self.assertEqual(forge_merge.check_workspace_deps(meta), [])

    def test_strict_intra_group_catches_same_domain_dep(self):
        meta = _sample_metadata()
        errs = forge_merge.check_workspace_deps(meta, strict_no_intra_group=True)
        self.assertEqual(len(errs), 1, errs)
        self.assertTrue("brush-engine" in errs[0] and "raster" in errs[0], errs)

    def test_core_to_platform_domain_or_host_forbidden(self):
        for idx, dep in [
            (2, {"name": "gpu", "path": "../../platform/gpu"}),
            (2, {"name": "constraint-sketch", "path": "../../domains/cad/constraint-sketch"}),
            (2, {"name": "studio-shell", "path": "../../host/studio-shell"}),
        ]:
            meta = _sample_metadata()
            meta["packages"][idx]["dependencies"].append(dep)
            errs = forge_merge.check_workspace_deps(meta)
            self.assertTrue(
                any("forbidden ADR 0005 edge" in e and "scene" in e for e in errs),
                f"dep={dep} errs={errs}",
            )

    def test_platform_to_domain_or_host_forbidden(self):
        for dep in [
            {"name": "raster", "path": "../../domains/image/raster"},
            {"name": "studio-shell", "path": "../../host/studio-shell"},
        ]:
            meta = _sample_metadata()
            meta["packages"][3]["dependencies"].append(dep)
            errs = forge_merge.check_workspace_deps(meta)
            self.assertTrue(
                any("forbidden ADR 0005 edge" in e and "gpu" in e for e in errs),
                f"dep={dep} errs={errs}",
            )

    def test_cross_domain_forbidden(self):
        meta = _sample_metadata()
        meta["packages"][5]["dependencies"].append(
            {"name": "raster", "path": "../../image/raster"}
        )
        errs = forge_merge.check_workspace_deps(meta)
        self.assertTrue(
            any("cross-domain" in e and "constraint-sketch" in e and "raster" in e for e in errs),
            errs,
        )

    def test_domain_to_host_forbidden(self):
        meta = _sample_metadata()
        meta["packages"][5]["dependencies"].append(
            {"name": "studio-shell", "path": "../../../host/studio-shell"}
        )
        errs = forge_merge.check_workspace_deps(meta)
        self.assertTrue(
            any("forbidden ADR 0005 edge" in e and "constraint-sketch" in e and "studio-shell" in e for e in errs),
            errs,
        )

    def test_foundation_l0_bedrock_forbids_internal_and_external_deps(self):
        meta = _sample_metadata()
        meta["packages"][0]["dependencies"].append({"name": "serde"})
        errs = forge_merge.check_workspace_deps(meta)
        self.assertTrue(any("L0 bedrock" in e and "serde" in e for e in errs), errs)

        meta2 = _sample_metadata()
        meta2["packages"][0]["dependencies"].append({"name": "numerics", "path": "../numerics"})
        errs2 = forge_merge.check_workspace_deps(meta2)
        self.assertTrue(any("L0 bedrock" in e and "numerics" in e for e in errs2), errs2)

    def test_outside_layout_member_fails(self):
        for stray_path in (
            "C:/ws/forge/tools/stray/Cargo.toml",
            "C:/ws/forge/groups/cad/legacy/Cargo.toml",
        ):
            meta = _sample_metadata()
            meta["workspace_members"].append("id-stray")
            meta["packages"].append(_pkg("id-stray", "stray", stray_path))
            errs = forge_merge.check_workspace_deps(meta)
            self.assertTrue(any("outside `core/*`, `platform/*`" in e for e in errs), errs)

    def test_escaping_path_dep_fails(self):
        meta = _sample_metadata()
        meta["packages"][5]["dependencies"].append({"name": "ext", "path": "../../../../outside"})
        errs = forge_merge.check_workspace_deps(meta)
        self.assertTrue(any("escapes workspace_root" in e for e in errs), errs)

    def test_cycle_detection_catches_same_layer_and_resolve_cycles(self):
        meta = _sample_metadata()
        # numerics -> scene -> numerics inside core/*
        meta["packages"][1]["dependencies"].append({"name": "scene", "path": "../scene"})
        errs = forge_merge.check_workspace_deps(meta)
        self.assertTrue(
            any("dependency cycle detected" in e and "numerics" in e and "scene" in e for e in errs),
            errs,
        )

        # 3-node cycle via resolve.nodes: text -> vector2d -> window-input -> text
        meta3 = _sample_metadata()
        root = meta3["workspace_root"]
        meta3["workspace_members"].extend(["id-text", "id-vec", "id-win"])
        meta3["packages"].extend([
            _pkg("id-text", "text", f"{root}/platform/text/Cargo.toml", []),
            _pkg("id-vec", "vector2d", f"{root}/platform/vector2d/Cargo.toml", []),
            _pkg("id-win", "window-input", f"{root}/platform/window-input/Cargo.toml", []),
        ])
        meta3["resolve"] = {
            "nodes": [
                {"id": "id-text", "dependencies": ["id-vec"]},
                {"id": "id-vec", "dependencies": ["id-win"]},
                {"id": "id-win", "dependencies": ["id-text"]},
            ]
        }
        errs3 = forge_merge.check_workspace_deps(meta3)
        self.assertTrue(
            any(
                "dependency cycle detected" in e
                and "text" in e
                and "vector2d" in e
                and "window-input" in e
                for e in errs3
            ),
            errs3,
        )

    @unittest.skipUnless(shutil.which("cargo") is not None, "requires cargo CLI")
    def test_live_forge_passes_check_deps(self):
        forge_dir = Path(__file__).resolve().parent.parent / "projects" / "forge"
        self.assertTrue(
            (forge_dir / "domains").is_dir(),
            f"expected post-M3 ADR 0005 domains/ layout in {forge_dir}",
        )
        rc = forge_merge.main(["check-deps", "--forge", str(forge_dir)])
        self.assertEqual(rc, 0)


class TestAffectedSelection(unittest.TestCase):
    def test_uncertain_member_information_cannot_shrink_selection(self):
        for fault in ("missing", "malformed", "duplicate id", "duplicate name", "duplicate path", "mismatch"):
            with self.subTest(fault=fault):
                meta = _sample_metadata()
                gpu = meta["packages"][3]
                if fault == "missing":
                    del gpu["dependencies"]
                elif fault == "malformed":
                    gpu["dependencies"] = [None]
                elif fault == "duplicate id":
                    meta["packages"].append(dict(gpu, dependencies=[]))
                elif fault == "duplicate name":
                    gpu["name"] = "scene"
                elif fault == "duplicate path":
                    gpu["manifest_path"] = meta["packages"][2]["manifest_path"]
                else:
                    gpu["dependencies"] = [{"name": "foundation", "path": "../../host/studio-shell"}]
                mode, _, _, reasons = forge_merge.select_affected(meta, ["core/numerics/src/lib.rs"])
                self.assertEqual(mode, "FULL", reasons)
                self.assertTrue(forge_merge.check_workspace_deps(meta), fault)

    def test_partial_resolve_cannot_hide_downstream_members(self):
        meta = _sample_metadata()
        meta["resolve"] = {"nodes": [{"id": "id-num", "dependencies": []}]}
        mode, _, _, reasons = forge_merge.select_affected(meta, ["core/numerics/src/lib.rs"])
        self.assertEqual(mode, "FULL", reasons)
        self.assertIn("resolve", " ".join(reasons))
        self.assertTrue(forge_merge.check_workspace_deps(meta))
        for key in ("dependencies", "deps"):
            meta["resolve"] = {"nodes": [{"id": "id-num", key: 42}]}
            self.assertTrue(forge_merge.check_workspace_deps(meta))
            self.assertEqual(forge_merge.select_affected(meta, ["core/numerics/src/lib.rs"])[0], "FULL")

    def test_declared_path_edges_survive_feature_filtering(self):
        meta = _sample_metadata()
        meta["resolve"] = {"nodes": [
            {"id": mid, "dependencies": []} for mid in meta["workspace_members"]
        ]}
        mode, _, affected, reasons = forge_merge.select_affected(
            meta, ["domains/cad/constraint-sketch/src/solver.rs"]
        )
        self.assertEqual(mode, "SCOPED", reasons)
        self.assertEqual(affected, ["constraint-sketch", "desktop-studio"])

    def test_single_crate_edit_is_scoped(self):
        meta = _sample_metadata()
        mode, direct, affected, _ = forge_merge.select_affected(
            meta, ["domains/cad/constraint-sketch/src/solver.rs"]
        )
        self.assertEqual(mode, "SCOPED")
        self.assertEqual(direct, ["constraint-sketch"])
        self.assertEqual(affected, ["constraint-sketch", "desktop-studio"])

    def test_core_edit_fans_out_transitively(self):
        meta = _sample_metadata()
        mode, direct, affected, _ = forge_merge.select_affected(meta, ["core/numerics/src/lib.rs"])
        self.assertEqual(mode, "SCOPED")
        self.assertEqual(direct, ["numerics"])
        self.assertEqual(
            affected,
            [
                "brush-engine",
                "constraint-sketch",
                "desktop-studio",
                "editor-shell",
                "gpu",
                "numerics",
                "raster",
                "scene",
                "studio-shell",
            ],
        )

    def test_global_and_unmapped_files_fail_closed_to_full(self):
        meta = _sample_metadata()
        for case in (
            [],
            ["Cargo.toml"],
            ["domains/image/raster/Cargo.lock"],
            [".cargo/config.toml"],
            ["README.md"],
            ["host/desktop-studio/src/lib.rs"],
            [r"host\desktop-studio\src\lib.rs"],
            ["platform/gpu/Cargo.toml"],
            ["platform/gpu/src//lib.rs"],
            ["platform/gpu/src/./lib.rs"],
            ["platform/gpu/src/lib.rs:extra"],
            ["platform/gpu/src/lib.rs\n"],
            ["/core/numerics/src/lib.rs"],
            ["core/numerics/../../host/desktop-studio/src/lib.rs"],
            ["core/numerics/src/lib.rs", "shared/native/changed.lib"],
        ):
            mode, direct, affected, reasons = forge_merge.select_affected(meta, case)
            self.assertEqual(mode, "FULL", f"case={case} reasons={reasons}")
            self.assertEqual(direct, [])
            self.assertEqual(affected, [])


class TestGitPreflightAndMergeBatch(unittest.TestCase):
    def test_scoped_check_detects_different_cargo_feature_activation(self):
        self.workspace()
        common = self.repo / "core/foundation/Cargo.toml"
        common.write_text(common.read_text() + '\n[features]\nwide=[]\n')
        panel = self.repo / "platform/ui/Cargo.toml"
        panel.write_text(panel.read_text() + '\n[dependencies]\nfoundation={path="../../core/foundation"}\n')
        subprocess.run(["cargo", "generate-lockfile", "--offline"], cwd=self.repo, check=True)
        self.assertTrue(forge_merge._same_features(self.repo, ["foundation"]))
        panel.write_text(panel.read_text().replace('foundation"}', 'foundation",features=["wide"]}'))
        self.assertFalse(forge_merge._same_features(self.repo, ["foundation"]))
        self.assertTrue(forge_merge._same_features(self.repo, ["ui"]))
        # Resolver 2 keeps the build dependency's features separate.
        panel.write_text(panel.read_text() + '\n[build-dependencies]\nfoundation={path="../../core/foundation"}\n')
        (panel.parent / "build.rs").write_text("fn main() {}\n")
        self.assertFalse(forge_merge._same_features(self.repo, ["ui"]))

    def test_committed_rename_selects_old_and_new_owners(self):
        self._git("config", "diff.renames", "true")
        old = "core/numerics/src/old.rs"
        new = "domains/cad/constraint-sketch/src/new.rs"
        for path in (old, new):
            (self.repo / path).parent.mkdir(parents=True)
        (self.repo / old).write_text("pub fn shared() -> u32 { 41 }\n", encoding="utf-8")
        self._git("add", old)
        self._git("commit", "-m", "before move")
        base = self._git("rev-parse", "HEAD")
        self._git("mv", old, new)
        self._git("commit", "-m", "move across packages")
        changed = forge_merge._working_tree_and_diff_files(self.repo, base)
        branch = forge_merge._branch_files(self.repo, base, "HEAD")
        self.assertEqual((sorted(changed), sorted(branch)), ([old, new], [old, new]))
        mode, direct, affected, reasons = forge_merge.select_affected(_sample_metadata(), changed)
        self.assertEqual(mode, "SCOPED", reasons)
        self.assertEqual(direct, ["constraint-sketch", "numerics"])
        self.assertIn("gpu", affected)
        self.assertIn("desktop-studio", affected)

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

    def test_explicit_comparator_requires_evidence(self):
        self.assert_requires_evidence("--require-comparators")

    def test_explicit_headroom_requires_evidence(self):
        self.assert_requires_evidence("--headroom", "missing.json")

    def assert_requires_evidence(self, *flags):
        self._git("checkout", "-b", "candidate")
        (self.repo / "a.txt").write_text("candidate version\n", encoding="utf-8")
        self._git("commit", "-am", "candidate")
        self._git("checkout", "main")
        before = self._git("rev-parse", "HEAD")
        result = subprocess.run(
            [sys.executable, "-I", "-B", forge_merge.__file__, "merge-batch",
             "--forge", str(self.repo), *flags, "candidate"],
            capture_output=True, text=True,
        )
        self.assertEqual(self._git("rev-parse", "HEAD"), before, result.stdout)
        self.assertEqual((self.repo / "a.txt").read_text(encoding="utf-8"), "base a\n")
        self.assertEqual(self._git("status", "--porcelain"), "")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(f"{flags[0]} requires --evidence", result.stderr)

    def workspace(self):
        (self.repo / "Cargo.toml").write_text(
            '[workspace]\nresolver = "2"\nmembers = ["core/foundation", "platform/ui"]\n',
            encoding="utf-8",
        )
        for member in ["core/foundation", "platform/ui"]:
            folder = self.repo / member
            (folder / "src").mkdir(parents=True)
            (folder / "src/lib.rs").write_text("pub fn value() -> i32 { 7 }\n", encoding="utf-8")
            (folder / "Cargo.toml").write_text(
                f'[package]\nname = "{folder.name}"\nversion = "0.1.0"\nedition = "2021"\n',
                encoding="utf-8",
            )
        subprocess.run(["cargo", "generate-lockfile", "--offline"], cwd=self.repo, check=True)
        self._git("add", ".")
        self._git("commit", "-m", "valid workspace")

    def assert_refused_before_merge(self, cause):
        self._git("checkout", "main")
        before = self._git("rev-parse", "HEAD", "HEAD^{tree}")
        result = subprocess.run(
            [sys.executable, "-I", "-B", forge_merge.__file__, "merge-batch",
             "--forge", str(self.repo), "first", "bad"],
            capture_output=True, text=True,
        )
        self.assertEqual(self._git("rev-parse", "HEAD", "HEAD^{tree}"), before, result.stdout)
        self.assertEqual(self._git("status", "--porcelain"), "")
        self.assertEqual((self.repo / "a.txt").read_text(encoding="utf-8"), "base a\n")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(cause, result.stderr)
        self.assertNotIn("merged:", result.stdout)

    def start_second_branch(self):
        self.workspace()
        self._git("checkout", "-b", "first")
        (self.repo / "a.txt").write_text("valid prefix\n", encoding="utf-8")
        self._git("commit", "-am", "valid first branch")
        self._git("checkout", "-b", "bad", "main")

    def test_preview_reads_tracked_blobs_without_export_filters_or_ignored_files(self):
        (self.repo / ".gitignore").write_text("local.txt\n", encoding="utf-8")
        (self.repo / ".gitattributes").write_text("a.txt export-ignore\n", encoding="utf-8")
        self._git("add", ".gitignore", ".gitattributes")
        self._git("commit", "-m", "export rules")
        tree = self._git("rev-parse", "HEAD^{tree}")
        (self.repo / "local.txt").write_text("ignored data", encoding="utf-8")
        (self.repo / "a.txt").write_text("working tree change", encoding="utf-8")
        preview = self.repo / "fixture-preview"
        preview.mkdir()
        forge_merge._materialize_tree(self.repo, tree, preview.resolve())
        self.assertEqual((preview / "a.txt").read_text(encoding="utf-8"), "base a\n")
        self.assertFalse((preview / "local.txt").exists())

    def test_dependency_failure_leaves_base_and_valid_prefix_untouched(self):
        self.start_second_branch()
        with (self.repo / "core/foundation/Cargo.toml").open("a", encoding="utf-8") as f:
            f.write('[dependencies]\nui = { path = "../../platform/ui" }\n')
        subprocess.run(["cargo", "generate-lockfile", "--offline"], cwd=self.repo, check=True)
        self._git("commit", "-am", "illegal upward edge")
        self.assert_refused_before_merge("forbidden ADR 0005 edge")

    def test_missing_merged_manifest_does_not_bypass_dependency_validation(self):
        self.start_second_branch()
        self._git("mv", "Cargo.toml", "Cargo.previous")
        self._git("commit", "-m", "move workspace manifest")
        self.assert_refused_before_merge("missing Cargo.toml")

    def test_disjoint_branches_preflight_and_merge_batch(self):
        self.workspace()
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


class TestDuplicationLint(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parent.parent
        self.forge = root / "scratch" / f"test_forge_dup_{uuid.uuid4().hex[:8]}"
        (self.forge / "core" / "foundation" / "src").mkdir(parents=True, exist_ok=True)
        (self.forge / "domains" / "render" / "sample" / "src").mkdir(parents=True, exist_ok=True)
        (self.forge / "core" / "foundation" / "src" / "lib.rs").write_text(
            "// canonical foundation\n", encoding="utf-8"
        )

    def tearDown(self):
        shutil.rmtree(self.forge, ignore_errors=True)

    def test_clean_tree_with_canonical_files_passes(self):
        (self.forge / "core" / "foundation" / "src" / "hash.rs").write_text(
            "pub fn crc32(_d: &[u8]) -> u32 { 0 }\npub fn adler32(_d: &[u8]) -> u32 { 1 }\n",
            encoding="utf-8",
        )
        (self.forge / "core" / "foundation" / "src" / "sha256.rs").write_text(
            "pub fn sha256(_d: &[u8]) -> [u8; 32] { [0; 32] }\n",
            encoding="utf-8",
        )
        (self.forge / "core" / "foundation" / "src" / "dynlib.rs").write_text(
            "extern \"system\" { fn LoadLibraryExW(); }\n",
            encoding="utf-8",
        )
        (self.forge / "domains" / "render" / "sample" / "src" / "lib.rs").write_text(
            "pub fn ok() -> u32 { 42 }\n",
            encoding="utf-8",
        )
        self.assertEqual(forge_merge.check_duplication(self.forge), [])

    def test_rejects_planted_duplicate_concepts(self):
        bad_file = self.forge / "domains" / "render" / "sample" / "src" / "bad.rs"
        cases = [
            ("struct Vec3", "pub struct Vec3 { pub x: f32, pub y: f32, pub z: f32 }\n"),
            ("fn crc32", "pub fn crc32(data: &[u8]) -> u32 { data.len() as u32 }\n"),
            ("fn adler32", "pub fn adler32(data: &[u8]) -> u32 { data.len() as u32 }\n"),
            ("fn sha256", "pub fn sha256_hex(data: &[u8]) -> String { String::new() }\n"),
            ("fn f16_to_f32", "pub fn f16_to_f32(b: u16) -> f32 { b as f32 }\n"),
            ("fn parse_json", "pub fn parse_json(s: &str) -> Result<(), ()> { Ok(()) }\n"),
            ("CreateWindowExW", "extern \"system\" { fn CreateWindowExW(); }\n"),
            ("LoadLibraryW", "extern \"system\" { fn LoadLibraryW(); }\n"),
            ("request_device", "let _ = adapter.request_device(&desc, None);\n"),
        ]
        for label, body in cases:
            bad_file.write_text(body, encoding="utf-8")
            errs = forge_merge.check_duplication(self.forge)
            self.assertTrue(
                any(label.split()[-1] in e for e in errs),
                f"expected lint failure for {label}, got {errs}",
            )

    @unittest.skipUnless(shutil.which("cargo") is not None, "requires cargo CLI")
    def test_check_deps_cli_fails_closed_on_planted_duplicate(self):
        (self.forge / "Cargo.toml").write_text(
            '[workspace]\nmembers = ["core/foundation", "domains/render/sample"]\nresolver = "2"\n',
            encoding="utf-8",
        )
        (self.forge / "core" / "foundation" / "Cargo.toml").write_text(
            '[package]\nname = "foundation"\nversion = "0.1.0"\nedition = "2024"\n',
            encoding="utf-8",
        )
        (self.forge / "domains" / "render" / "sample" / "Cargo.toml").write_text(
            '[package]\nname = "sample"\nversion = "0.1.0"\nedition = "2024"\n[dependencies]\nfoundation = { path = "../../../core/foundation" }\n',
            encoding="utf-8",
        )
        (self.forge / "domains" / "render" / "sample" / "src" / "lib.rs").write_text(
            "pub struct Vec3 { pub x: f64, pub y: f64, pub z: f64 }\n"
            "pub fn crc32(d: &[u8]) -> u32 { d.len() as u32 }\n"
            "extern \"system\" { fn CreateWindowExW(); fn LoadLibraryW(); }\n",
            encoding="utf-8",
        )
        rc = forge_merge.main(["check-deps", "--forge", str(self.forge)])
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
