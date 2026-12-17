#!/usr/bin/env python3
"""Tests for scripts/forge_pin_sync.py against disposable root and Forge Git checkouts."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import forge_pin_sync as fps  # noqa: E402
import verify_swarm  # noqa: E402

HAS_CARGO = shutil.which("cargo") is not None
HAS_GIT = shutil.which("git") is not None

CI_TEMPLATE = """\
name: ci
jobs:
  python-scripts:
    runs-on: windows-latest
    steps:
      - name: Check out Forge for workspace integration tests
        uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          repository: Ryvexuz/forge
          ref: {pin}
          path: projects/forge
          fetch-depth: 0
      - name: Unrelated checkout keeps its ref
        uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          ref: 0123456789abcdef0123456789abcdef01234567
          repository: Ryvexuz/other
  linux:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          ref: {pin}
          repository: Ryvexuz/forge
          path: projects/forge
"""

# Stand-in for the matrix generator. The real one needs a full Forge tree and a
# desktop-studio transcript; these tests cover how the sync tool drives it.
STUB_GENERATOR = """\
import argparse, pathlib, sys
p = argparse.ArgumentParser()
p.add_argument("--runtime", type=pathlib.Path, required=True)
p.add_argument("--write", action="store_true")
a = p.parse_args()
root = pathlib.Path(__file__).resolve().parents[1]
out = root / "docs/stage7/STUDIO_COMMAND_MATRIX.json"
want = a.runtime.read_text(encoding="utf-8")
if a.write:
    out.write_text(want, encoding="utf-8")
elif not out.is_file() or out.read_text(encoding="utf-8") != want:
    sys.exit("Studio matrix differs")
print('{"stub": true}')
"""


def _suites_inventory() -> bytes:
    rows = [[pkg, test, floor] for (pkg, test), floor in sorted(verify_swarm._NATIVE_FLOORS.items())]
    return (json.dumps(rows, indent=2) + "\n").encode()


def _run(cmd: list[str], cwd: Path) -> str:
    res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise AssertionError(f"{cmd} failed: {res.stderr}\n{res.stdout}")
    return res.stdout.strip()


@unittest.skipUnless(HAS_GIT and HAS_CARGO, "requires the git and cargo CLIs (forge_merge check-deps runs cargo metadata)")
class PinSyncFixtureTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="test_forge_pin_sync_")
        self.root = Path(self._tmp.name) / "root"
        self.forge = self.root / "projects" / "forge"
        self.forge.mkdir(parents=True)
        # Root side: real mirror files from this repository.
        for rel in (*fps.MIRRORS, fps.SPEC_MD):
            dst = self.root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, dst)
        # Forge side: a minimal valid workspace plus the same mirrors.
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Pin Test")
        self.git("config", "user.email", "pin@example.invalid")
        self.git("config", "core.autocrlf", "false")
        (self.forge / "Cargo.toml").write_text(
            '[workspace]\nresolver = "2"\nmembers = ["core/foundation", "platform/ui"]\n', encoding="utf-8"
        )
        for member in ("core/foundation", "platform/ui"):
            folder = self.forge / member
            (folder / "src").mkdir(parents=True)
            (folder / "src/lib.rs").write_text("pub fn value() -> i32 { 7 }\n", encoding="utf-8")
            (folder / "Cargo.toml").write_text(
                f'[package]\nname = "{folder.name}"\nversion = "0.1.0"\nedition = "2021"\n', encoding="utf-8"
            )
        _run(["cargo", "generate-lockfile", "--offline"], self.forge)
        for rel in fps.MIRRORS:
            dst = self.forge / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, dst)
        (self.forge / fps.SUITES).write_bytes(_suites_inventory())
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")
        (self.forge / "notes.txt").write_text("next\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "next")
        self.next = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "--detach", self.base)
        self.write_ci(self.base)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # helpers
    def git(self, *args: str) -> str:
        return _run(["git", "-C", str(self.forge), *args], self.forge)

    def write_ci(self, pin: str, newline: str = "\n") -> None:
        ci = self.root / fps.CI_WORKFLOW
        ci.parent.mkdir(parents=True, exist_ok=True)
        ci.write_bytes(CI_TEMPLATE.format(pin=pin).replace("\n", newline).encode())

    def ci_bytes(self) -> bytes:
        return (self.root / fps.CI_WORKFLOW).read_bytes()

    def commit_forge(self, rel: str, data: bytes, msg: str) -> str:
        path = self.forge / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)
        return self.git("rev-parse", "HEAD")

    def tool(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = fps.main(["--root", str(self.root), *args])
        return rc, out.getvalue()

    def install_stub_generator(self) -> Path:
        gen = self.root / fps.MATRIX_GENERATOR
        gen.parent.mkdir(parents=True, exist_ok=True)
        gen.write_text(STUB_GENERATOR, encoding="utf-8")
        transcript = self.root.parent / "transcript.txt"
        transcript.write_text('{"matrix": 1}\n', encoding="utf-8")
        return transcript

    # --check
    def test_check_passes_on_aligned_checkouts_and_writes_nothing(self) -> None:
        before = self.ci_bytes()
        rc, out = self.tool("--check")
        self.assertEqual(rc, 0, out)
        self.assertIn("2 Forge ref line(s) at " + self.base, out)
        self.assertIn("forge deps: ok (2 crates", out)
        self.assertIn(f"{len(verify_swarm._NATIVE_FLOORS)} native suites valid", out)
        self.assertIn("skip  studio matrix", out)
        self.assertEqual(self.ci_bytes(), before)

    def test_check_fails_closed_on_mirror_drift(self) -> None:
        manifest = self.root / "native/manifest.toml"
        manifest.write_bytes(manifest.read_bytes() + b"# drift\n")
        rc, out = self.tool("--check")
        self.assertEqual(rc, 1, out)
        self.assertIn("root mirrors differ from Forge", out)
        self.assertIn("native/manifest.toml", out)
        self.assertTrue(manifest.read_bytes().endswith(b"# drift\n"))

    def test_check_treats_crlf_only_difference_as_in_sync(self) -> None:
        spec = self.root / fps.SPEC_JSON
        spec.write_bytes(spec.read_bytes().replace(b"\n", b"\r\n"))
        rc, out = self.tool("--check")
        self.assertEqual(rc, 0, out)

    def test_check_fails_when_contract_doc_counts_disagree(self) -> None:
        md = self.root / fps.SPEC_MD
        text = md.read_text(encoding="utf-8")
        self.assertRegex(text, fps.MD_COUNTS_RE)
        md.write_text(fps.MD_COUNTS_RE.sub("All `99` registered capabilities (`34` backend descriptors "
                                           "across `14` domains) and all `24` Layer-3", text), encoding="utf-8")
        rc, out = self.tool("--check")
        self.assertEqual(rc, 1, out)
        self.assertIn("update the doc", out)

    def test_check_fails_when_forge_head_is_not_the_pin(self) -> None:
        self.git("checkout", "-q", "--detach", self.next)
        rc, out = self.tool("--check")
        self.assertEqual(rc, 1, out)
        self.assertIn(f"HEAD is {self.next[:12]} but the target pin is {self.base[:12]}", out)

    def test_check_fails_when_forge_has_tracked_edits(self) -> None:
        (self.forge / "core/foundation/src/lib.rs").write_text("pub fn value() -> i32 { 8 }\n", encoding="utf-8")
        rc, out = self.tool("--check")
        self.assertEqual(rc, 1, out)
        self.assertIn("has tracked changes", out)

    def test_check_fails_when_ci_pins_disagree_or_are_not_full_shas(self) -> None:
        ci = self.root / fps.CI_WORKFLOW
        text = ci.read_text(encoding="utf-8")
        ci.write_text(text.replace(self.base, self.next, 1), encoding="utf-8")
        rc, out = self.tool("--check")
        self.assertEqual(rc, 1, out)
        self.assertIn("Forge pins disagree", out)
        ci.write_text(text.replace(self.base, "main"), encoding="utf-8")
        rc, out = self.tool("--check")
        self.assertEqual(rc, 1, out)
        self.assertIn("is not a full 40-hex commit", out)
        ci.write_text("name: ci\njobs: {}\n", encoding="utf-8")
        rc, out = self.tool("--check")
        self.assertEqual(rc, 1, out)
        self.assertIn("no `repository: Ryvexuz/forge` checkout found", out)

    def test_check_fails_when_forge_suite_inventory_is_invalid(self) -> None:
        rows = json.loads(_suites_inventory())
        bad = self.commit_forge(fps.SUITES, (json.dumps(rows[1:]) + "\n").encode(), "drop a suite")
        self.write_ci(bad)
        rc, out = self.tool("--check")
        self.assertEqual(rc, 1, out)
        self.assertIn("missing required native suites", out)

    def test_check_fails_when_forge_breaks_the_layer_dag(self) -> None:
        (self.forge / "core/foundation/Cargo.toml").write_text(
            '[package]\nname = "foundation"\nversion = "0.1.0"\nedition = "2021"\n\n'
            '[dependencies]\nui = { path = "../../platform/ui" }\n',
            encoding="utf-8",
        )
        _run(["cargo", "generate-lockfile", "--offline"], self.forge)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "core depends on platform")
        self.write_ci(self.git("rev-parse", "HEAD"))
        rc, out = self.tool("--check")
        self.assertEqual(rc, 1, out)
        self.assertIn("check-deps exited 1", out)

    # --sync
    def test_sync_moves_every_forge_pin_atomically_and_nothing_else(self) -> None:
        self.git("checkout", "-q", "--detach", self.next)
        before = self.ci_bytes()
        rc, out = self.tool("--sync", "--sha", self.next[:10], "--skip-matrix")
        self.assertEqual(rc, 0, out)
        self.assertIn("(ci.yml updated)", out)
        after = self.ci_bytes()
        self.assertEqual(after, before.replace(self.base.encode(), self.next.encode()))
        self.assertIn(b"ref: 0123456789abcdef0123456789abcdef01234567", after)
        self.assertEqual([p.sha for p in fps.read_pins(self.root / fps.CI_WORKFLOW)], [self.next, self.next])
        self.assertEqual(sorted(p.name for p in (self.root / ".github/workflows").iterdir()), ["ci.yml"])
        # Running it again is a no-op.
        rc, out = self.tool("--sync", "--sha", self.next, "--skip-matrix")
        self.assertEqual(rc, 0, out)
        self.assertIn("already pinned", out)
        self.assertEqual(self.ci_bytes(), after)

    def test_sync_keeps_crlf_line_endings(self) -> None:
        self.write_ci(self.base, newline="\r\n")
        self.git("checkout", "-q", "--detach", self.next)
        before = self.ci_bytes()
        rc, out = self.tool("--sync", "--sha", self.next, "--skip-matrix")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ci_bytes(), before.replace(self.base.encode(), self.next.encode()))

    def test_sync_refuses_a_target_that_is_not_forge_head(self) -> None:
        before = self.ci_bytes()
        rc, out = self.tool("--sync", "--sha", self.next, "--skip-matrix")
        self.assertEqual(rc, 1, out)
        self.assertIn("check out the target", out)
        self.assertEqual(self.ci_bytes(), before)

    def test_sync_refuses_unknown_commit(self) -> None:
        before = self.ci_bytes()
        rc, out = self.tool("--sync", "--sha", "f" * 40, "--skip-matrix")
        self.assertEqual(rc, 1, out)
        self.assertIn("is not a commit in this Forge checkout", out)
        self.assertEqual(self.ci_bytes(), before)

    def test_sync_refuses_non_descendant_unless_allowed(self) -> None:
        self.git("checkout", "-q", "--detach", self.next)
        self.write_ci(self.next)
        self.git("checkout", "-q", "--detach", self.base)
        before = self.ci_bytes()
        rc, out = self.tool("--sync", "--sha", self.base, "--skip-matrix")
        self.assertEqual(rc, 1, out)
        self.assertIn("does not descend from the current pin", out)
        self.assertEqual(self.ci_bytes(), before)
        rc, out = self.tool("--sync", "--sha", self.base, "--skip-matrix", "--allow-non-descendant")
        self.assertEqual(rc, 0, out)
        self.assertEqual([p.sha for p in fps.read_pins(self.root / fps.CI_WORKFLOW)], [self.base, self.base])

    def test_sync_needs_a_matrix_transcript_or_explicit_skip(self) -> None:
        self.git("checkout", "-q", "--detach", self.next)
        before = self.ci_bytes()
        rc, out = self.tool("--sync", "--sha", self.next)
        self.assertEqual(rc, 1, out)
        self.assertIn("--sync needs --runtime", out)
        self.assertEqual(self.ci_bytes(), before)

    def test_sync_adopts_forge_mirrors_only_when_asked(self) -> None:
        manifest = ROOT / "native/manifest.toml"
        new_manifest = manifest.read_bytes() + b"# forge moved on\n"
        target = self.commit_forge("native/manifest.toml", new_manifest, "manifest change")
        before_ci = self.ci_bytes()
        before_manifest = (self.root / "native/manifest.toml").read_bytes()
        rc, out = self.tool("--sync", "--sha", target, "--skip-matrix")
        self.assertEqual(rc, 1, out)
        self.assertIn("--adopt-forge-mirrors", out)
        self.assertEqual(self.ci_bytes(), before_ci)
        self.assertEqual((self.root / "native/manifest.toml").read_bytes(), before_manifest)
        rc, out = self.tool("--sync", "--sha", target, "--skip-matrix", "--adopt-forge-mirrors")
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.root / "native/manifest.toml").read_bytes(), new_manifest)
        self.assertEqual({p.sha for p in fps.read_pins(self.root / fps.CI_WORKFLOW)}, {target})

    def test_failed_matrix_restores_adopted_mirrors_and_leaves_the_pin(self) -> None:
        transcript = self.install_stub_generator()
        matrix = self.root / "docs/stage7/STUDIO_COMMAND_MATRIX.json"
        matrix.write_text('{"matrix": 0}\n', encoding="utf-8")
        new_manifest = (ROOT / "native/manifest.toml").read_bytes() + b"# forge moved on\n"
        target = self.commit_forge("native/manifest.toml", new_manifest, "manifest change")
        before_ci = self.ci_bytes()
        before_manifest = (self.root / "native/manifest.toml").read_bytes()
        rc, out = self.tool("--sync", "--sha", target, "--adopt-forge-mirrors", "--runtime", str(transcript))
        self.assertEqual(rc, 1, out)
        self.assertIn("Studio matrix differs", out)
        self.assertIn("restored native/manifest.toml", out)
        self.assertEqual(self.ci_bytes(), before_ci)
        self.assertEqual((self.root / "native/manifest.toml").read_bytes(), before_manifest)
        self.assertEqual(matrix.read_text(encoding="utf-8"), '{"matrix": 0}\n')

    def test_sync_regenerates_the_matrix_then_moves_the_pin(self) -> None:
        transcript = self.install_stub_generator()
        matrix = self.root / "docs/stage7/STUDIO_COMMAND_MATRIX.json"
        matrix.write_text('{"matrix": 0}\n', encoding="utf-8")
        self.git("checkout", "-q", "--detach", self.next)
        rc, out = self.tool("--sync", "--sha", self.next, "--runtime", str(transcript), "--write-matrix")
        self.assertEqual(rc, 0, out)
        self.assertIn('ok    studio matrix: {"stub": true}', out)
        self.assertEqual(matrix.read_text(encoding="utf-8"), '{"matrix": 1}\n')
        self.assertEqual({p.sha for p in fps.read_pins(self.root / fps.CI_WORKFLOW)}, {self.next})

    def test_matrix_step_refuses_a_forge_outside_the_root(self) -> None:
        transcript = self.install_stub_generator()
        other = Path(self._tmp.name) / "other-forge"
        _run(["git", "clone", "-q", str(self.forge), str(other)], Path(self._tmp.name))
        _run(["git", "-C", str(other), "checkout", "-q", "--detach", self.base], other)
        rc, out = self.tool("--check", "--forge", str(other), "--runtime", str(transcript))
        self.assertEqual(rc, 1, out)
        self.assertIn("the matrix generator reads", out)


class PinSyncCliTests(unittest.TestCase):
    def test_flags_that_only_apply_to_sync_are_rejected_with_check(self) -> None:
        for extra in (["--sha", "a" * 40], ["--skip-matrix"], ["--adopt-forge-mirrors"]):
            with self.subTest(extra=extra), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    fps.main(["--check", *extra])
                self.assertEqual(cm.exception.code, 2)

    def test_sync_without_sha_is_rejected(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            fps.main(["--sync"])
        self.assertEqual(cm.exception.code, 2)

    def test_rewrite_refuses_a_non_sha_pin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ci = Path(tmp) / "ci.yml"
            ci.write_text(CI_TEMPLATE.format(pin="a" * 40), encoding="utf-8")
            pins = fps.read_pins(ci)
            with self.assertRaisesRegex(fps.SyncError, "non-40-hex"):
                fps.rewrite_pins(ci, pins, "main")
            self.assertEqual(ci.read_text(encoding="utf-8"), CI_TEMPLATE.format(pin="a" * 40))


@unittest.skipUnless(HAS_GIT, "requires the git CLI")
class LiveRepositoryTests(unittest.TestCase):
    """Read-only checks of this repository against the Forge commit its CI pins."""

    def test_real_ci_pins_mirrors_suites_and_contract_doc_agree(self) -> None:
        pins = fps.read_pins(ROOT / fps.CI_WORKFLOW)
        self.assertGreaterEqual(len(pins), 2)
        counts = fps.check_spec_md(ROOT)
        self.assertGreater(counts["caps"], 0)
        forge = ROOT / "projects" / "forge"
        self.assertTrue(forge.is_dir(), f"missing projects/forge at {forge}; the mirror check cannot silently skip")
        pin = fps.resolve_commit(forge, pins[0].sha)
        self.assertEqual(fps.mirror_drift(ROOT, forge, pin), {})
        self.assertEqual(fps.check_integration_suites(forge, pin), len(verify_swarm._NATIVE_FLOORS))


if __name__ == "__main__":
    unittest.main()
