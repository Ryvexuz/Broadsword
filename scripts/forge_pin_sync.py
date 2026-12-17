#!/usr/bin/env python3
"""Check or move the root CI Forge pin in one command (opt-in tool).

It runs the steps of a root-to-Forge pin bump (see the GAP2-01 handoff) in a fixed order:

1. Read every `ref:` line in `.github/workflows/ci.yml` that checks out `Ryvexuz/forge`.
   All of them must name the same 40-hex commit.
2. Check that the Forge checkout's HEAD is the target commit (the current pin for
   `--check`, `--sha` for `--sync`) and that its tracked files are clean.
3. Run `forge_merge.py check-deps` against the Forge checkout.
4. Compare the root mirrors with the Forge copies at the target commit:
   `native/manifest.toml` and `docs/stage7/CAPABILITY_CONTRACT_SPEC.json` must match
   byte for byte (CRLF normalised). Forge's `native/integration_suites.json` must pass the
   `verify_swarm` inventory rules. The summary counts in `CAPABILITY_CONTRACT_SPEC.md`
   must match the JSON.
5. Run `generate_studio_command_matrix.py --runtime <transcript>` to check (or, with
   `--write-matrix`, regenerate and then recheck) `STUDIO_COMMAND_MATRIX.json`. The
   transcript comes from a `command_matrix` test run, as described in
   `docs/stage7/CAPABILITY_CONTRACT_SPEC.md`.
6. `--sync` only: replace every Forge `ref:` line in `ci.yml` in one atomic write.

`--check` changes nothing. `--sync` writes nothing unless every step passes. If a later step
fails after `--adopt-forge-mirrors` copied a mirror, the original root mirrors are
restored. It never checks out, fetches or edits the Forge checkout.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent
CI_WORKFLOW = ".github/workflows/ci.yml"
FORGE_REPOSITORY = "Ryvexuz/forge"
MIRRORS = ("native/manifest.toml", "docs/stage7/CAPABILITY_CONTRACT_SPEC.json")
SPEC_JSON = "docs/stage7/CAPABILITY_CONTRACT_SPEC.json"
SPEC_MD = "docs/stage7/CAPABILITY_CONTRACT_SPEC.md"
SUITES = "native/integration_suites.json"
MATRIX_GENERATOR = "scripts/generate_studio_command_matrix.py"
MATRIX_CAPTURE_HINT = (
    "capture one with: bs-cargo test --offline --locked -j4 --manifest-path projects/forge/Cargo.toml "
    "-p desktop-studio --test command_matrix -- --nocapture --test-threads=1 "
    "(stage native SDKs first; see docs/stage7/CAPABILITY_CONTRACT_SPEC.md)"
)
SHA_RE = re.compile(r"[0-9a-f]{40}")
REPO_LINE_RE = re.compile(r"^(?P<indent>[ \t]*)repository:[ \t]*(?P<repo>\S+)[ \t]*$")
REF_LINE_RE = re.compile(r"^(?P<indent>[ \t]*)ref:[ \t]*(?P<ref>[^\s#]+)(?P<tail>[ \t]*(?:#.*)?)$")
MD_COUNTS_RE = re.compile(
    r"All `(?P<caps>\d+)` registered capabilities \(`(?P<backends>\d+)` backend descriptors "
    r"across `(?P<domains>\d+)` domains\) and all `(?P<providers>\d+)` Layer-3"
)


class SyncError(Exception):
    """A step failed; nothing more is written."""


@dataclass
class Report:
    lines: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    def ok(self, step: str, detail: str) -> None:
        self.lines.append(f"ok    {step}: {detail}")

    def skip(self, step: str, detail: str) -> None:
        self.lines.append(f"skip  {step}: {detail}")

    def fail(self, step: str, detail: str) -> None:
        self.lines.append(f"FAIL  {step}: {detail}")
        self.failures.append(f"{step}: {detail}")


# ---------------------------------------------------------------- ci.yml pins


@dataclass(frozen=True)
class PinLine:
    index: int  # 0-based line index in ci.yml
    sha: str


def _split_lines(raw: bytes) -> list[bytes]:
    return raw.splitlines(keepends=True)


def read_pins(ci_path: Path) -> list[PinLine]:
    """Return every `ref:` line that belongs to a `repository: Ryvexuz/forge` checkout step."""
    try:
        raw = ci_path.read_bytes()
    except OSError as exc:
        raise SyncError(f"cannot read {ci_path}: {exc}") from exc
    lines = [ln.decode("utf-8").rstrip("\r\n") for ln in _split_lines(raw)]
    pins: list[PinLine] = []
    for i, line in enumerate(lines):
        m = REPO_LINE_RE.match(line)
        if not m or m.group("repo") != FORGE_REPOSITORY:
            continue
        indent = m.group("indent")
        found = None
        # The ref belongs to the same `with:` mapping: same indentation, before the mapping ends.
        for j in range(i - 1, -1, -1):
            other = lines[j]
            if not other.strip():
                continue
            lead = other[: len(other) - len(other.lstrip())]
            if len(lead) < len(indent):
                break
            if lead == indent and REF_LINE_RE.match(other):
                found = j
                break
        if found is None:
            for j in range(i + 1, len(lines)):
                other = lines[j]
                if not other.strip():
                    continue
                lead = other[: len(other) - len(other.lstrip())]
                if len(lead) < len(indent):
                    break
                if lead == indent and REF_LINE_RE.match(other):
                    found = j
                    break
        if found is None:
            raise SyncError(f"{ci_path}:{i + 1}: Forge checkout has no `ref:` pin")
        ref = REF_LINE_RE.match(lines[found]).group("ref")
        if not SHA_RE.fullmatch(ref):
            raise SyncError(f"{ci_path}:{found + 1}: Forge pin {ref!r} is not a full 40-hex commit")
        pins.append(PinLine(found, ref))
    if not pins:
        raise SyncError(f"{ci_path}: no `repository: {FORGE_REPOSITORY}` checkout found")
    shas = sorted({p.sha for p in pins})
    if len(shas) != 1:
        where = ", ".join(f"line {p.index + 1}={p.sha[:12]}" for p in pins)
        raise SyncError(f"{ci_path}: Forge pins disagree ({where})")
    return pins


def rewrite_pins(ci_path: Path, pins: list[PinLine], new_sha: str) -> None:
    """Replace the SHA on each pin line and write the file atomically, keeping line endings and mode."""
    if not SHA_RE.fullmatch(new_sha):
        raise SyncError(f"refusing to write non-40-hex pin {new_sha!r}")
    raw = ci_path.read_bytes()
    lines = _split_lines(raw)
    for pin in pins:
        line = lines[pin.index]
        text = line.decode("utf-8")
        body = text.rstrip("\r\n")
        ending = text[len(body):]
        m = REF_LINE_RE.match(body)
        if not m or m.group("ref") != pin.sha:
            raise SyncError(f"{ci_path}:{pin.index + 1}: pin line changed while syncing")
        lines[pin.index] = f"{m.group('indent')}ref: {new_sha}{m.group('tail')}{ending}".encode("utf-8")
    _atomic_write(ci_path, b"".join(lines))
    after = read_pins(ci_path)
    if [p.index for p in after] != [p.index for p in pins] or {p.sha for p in after} != {new_sha}:
        raise SyncError(f"{ci_path}: pins did not read back as {new_sha}")


def _atomic_write(path: Path, data: bytes) -> None:
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


# ---------------------------------------------------------------- forge checkout


def _git(forge: Path, *args: str, binary: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(forge), *args],
        capture_output=True,
        text=not binary,
        check=False,
    )


def resolve_commit(forge: Path, ref: str) -> str:
    res = _git(forge, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    sha = res.stdout.strip() if res.returncode == 0 else ""
    if not SHA_RE.fullmatch(sha):
        raise SyncError(f"{forge}: {ref!r} is not a commit in this Forge checkout (fetch it first)")
    return sha


def check_forge_checkout(forge: Path, target: str) -> None:
    if not (forge / ".git").exists():
        raise SyncError(f"{forge} is not a Git checkout of Forge")
    head = resolve_commit(forge, "HEAD")
    if head != target:
        raise SyncError(
            f"{forge} HEAD is {head[:12]} but the target pin is {target[:12]}; "
            "check out the target in a detached Forge worktree first"
        )
    dirty = _git(forge, "status", "--porcelain", "--untracked-files=no")
    if dirty.returncode != 0:
        raise SyncError(f"{forge}: git status failed: {dirty.stderr.strip()}")
    if dirty.stdout.strip():
        first = dirty.stdout.strip().splitlines()[0]
        raise SyncError(f"{forge} has tracked changes ({first!r}); the check needs a clean checkout")


def forge_blob(forge: Path, sha: str, rel: str) -> bytes:
    res = _git(forge, "show", f"{sha}:{rel}", binary=True)
    if res.returncode != 0:
        raise SyncError(f"Forge {sha[:12]} has no {rel}")
    return res.stdout


# ---------------------------------------------------------------- steps


def run_check_deps(forge: Path) -> str:
    cmd = [sys.executable, "-I", "-B", str(HERE / "forge_merge.py"), "check-deps", "--forge", str(forge)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    out = (res.stdout.strip() + "\n" + res.stderr.strip()).strip()
    if res.returncode != 0:
        raise SyncError(f"forge_merge.py check-deps exited {res.returncode}: {out[-2000:]}")
    return out.splitlines()[-1] if out else "ok"


def _norm(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def mirror_drift(root: Path, forge: Path, sha: str) -> dict[str, bytes]:
    """Return {rel: forge_bytes} for every mirror whose root copy differs from Forge at `sha`."""
    drift: dict[str, bytes] = {}
    for rel in MIRRORS:
        theirs = forge_blob(forge, sha, rel)
        try:
            ours = (root / rel).read_bytes()
        except OSError:
            ours = None
        if ours is None or _norm(ours) != _norm(theirs):
            drift[rel] = theirs
    return drift


def check_integration_suites(forge: Path, sha: str) -> int:
    """Validate Forge's native suite inventory with verify_swarm's own rules; return the suite count."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import verify_swarm  # noqa: PLC0415  (loaded only when needed)

    blob = forge_blob(forge, sha, SUITES)
    with tempfile.TemporaryDirectory(prefix="forge_pin_sync_") as tmp:
        dst = Path(tmp) / "projects" / "forge" / SUITES
        dst.parent.mkdir(parents=True)
        dst.write_bytes(blob)
        try:
            return len(verify_swarm._native_targets(Path(tmp)))
        except ValueError as exc:
            raise SyncError(f"Forge {SUITES}: {exc}") from exc


def contract_counts(spec_json: bytes) -> dict[str, int]:
    try:
        data = json.loads(spec_json)
        caps = data["capabilities"]
        descriptors = [c["descriptor"] for c in caps.values()]
        counts = {
            "caps": len(caps),
            "backends": sum(len(d["backends"]) for d in descriptors),
            "domains": len({d["domain"] for d in descriptors}),
            "providers": sum(len(c["provider_contracts"]) for c in caps.values()),
        }
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SyncError(f"{SPEC_JSON} is not a capability contract: {exc}") from exc
    if data.get("capability_count") != counts["caps"] or data.get("provider_count") != counts["providers"]:
        raise SyncError(
            f"{SPEC_JSON}: capability_count/provider_count ({data.get('capability_count')}/"
            f"{data.get('provider_count')}) disagree with its entries ({counts['caps']}/{counts['providers']})"
        )
    return counts


def check_spec_md(root: Path) -> dict[str, int]:
    counts = contract_counts((root / SPEC_JSON).read_bytes())
    try:
        text = (root / SPEC_MD).read_text(encoding="utf-8")
    except OSError as exc:
        raise SyncError(f"cannot read {SPEC_MD}: {exc}") from exc
    m = MD_COUNTS_RE.search(text)
    if not m:
        raise SyncError(f"{SPEC_MD}: summary count sentence not found")
    stated = {k: int(v) for k, v in m.groupdict().items()}
    if stated != counts:
        raise SyncError(f"{SPEC_MD} states {stated} but {SPEC_JSON} has {counts}; update the doc")
    return counts


def run_matrix(root: Path, forge: Path, runtime: Path, write: bool) -> str:
    expected_forge = (root / "projects" / "forge").resolve()
    if forge.resolve() != expected_forge:
        raise SyncError(
            f"the matrix generator reads {expected_forge}; point --forge there "
            f"(got {forge.resolve()})"
        )
    generator = root / MATRIX_GENERATOR
    if not generator.is_file():
        raise SyncError(f"missing {generator}")
    if not runtime.is_file():
        raise SyncError(f"runtime transcript {runtime} not found; {MATRIX_CAPTURE_HINT}")
    passes = [["--write"], []] if write else [[]]
    out = ""
    for extra in passes:
        res = subprocess.run(
            [sys.executable, "-I", "-B", str(generator), "--runtime", str(runtime.resolve()), *extra],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        out = (res.stdout.strip() + "\n" + res.stderr.strip()).strip()
        if res.returncode != 0:
            mode = "write" if extra else "check"
            raise SyncError(f"{MATRIX_GENERATOR} ({mode}) exited {res.returncode}: {out[-2000:]}")
    return out.splitlines()[-1] if out else "ok"


# ---------------------------------------------------------------- driver


def run(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    forge = Path(args.forge).resolve() if args.forge else root / "projects" / "forge"
    ci_path = root / CI_WORKFLOW
    report = Report()
    restore: dict[str, bytes | None] = {}
    wrote = False
    try:
        pins = read_pins(ci_path)
        current = pins[0].sha
        report.ok("ci.yml pins", f"{len(pins)} Forge ref line(s) at {current}")

        if args.sync:
            target = resolve_commit(forge, args.sha)
            if target != current:
                anc = _git(forge, "merge-base", "--is-ancestor", current, target)
                if anc.returncode == 1 and not args.allow_non_descendant:
                    raise SyncError(
                        f"{target[:12]} does not descend from the current pin {current[:12]}; "
                        "pass --allow-non-descendant to move the pin sideways or back"
                    )
                if anc.returncode not in (0, 1):
                    raise SyncError(f"current pin {current[:12]} is not in {forge}; fetch it first")
        else:
            target = current
        check_forge_checkout(forge, target)
        report.ok("forge checkout", f"{forge} at {target[:12]}, tracked files clean")

        report.ok("check-deps", run_check_deps(forge))

        drift = mirror_drift(root, forge, target)
        if drift and not (args.sync and args.adopt_forge_mirrors):
            hint = " (pass --sync --adopt-forge-mirrors to copy the Forge versions)" if args.sync else ""
            raise SyncError(f"root mirrors differ from Forge {target[:12]}: {', '.join(sorted(drift))}{hint}")
        for rel, theirs in sorted(drift.items()):
            path = root / rel
            restore[rel] = path.read_bytes() if path.exists() else None
            path.parent.mkdir(parents=True, exist_ok=True)
            _atomic_write(path, theirs)
            report.ok("mirror", f"{rel} copied from Forge {target[:12]}")
        for rel in MIRRORS:
            if rel not in drift:
                report.ok("mirror", f"{rel} matches Forge {target[:12]}")

        report.ok("integration suites", f"{check_integration_suites(forge, target)} native suites valid")
        counts = check_spec_md(root)
        report.ok(
            "contract doc",
            f"{counts['caps']} capabilities, {counts['backends']} backends, "
            f"{counts['domains']} domains, {counts['providers']} providers",
        )

        if args.runtime:
            write = bool(args.sync and args.write_matrix)
            if write:
                restore.setdefault("docs/stage7/STUDIO_COMMAND_MATRIX.json", _read_or_none(
                    root / "docs/stage7/STUDIO_COMMAND_MATRIX.json"))
            report.ok("studio matrix", run_matrix(root, forge, Path(args.runtime), write))
        elif args.sync and not args.skip_matrix:
            raise SyncError(f"--sync needs --runtime <transcript> (or --skip-matrix); {MATRIX_CAPTURE_HINT}")
        else:
            report.skip("studio matrix", "not verified (no --runtime transcript)")

        if args.sync:
            if target == current:
                report.ok("ci.yml", f"already pinned to {target}; not rewritten")
            else:
                rewrite_pins(ci_path, pins, target)
                wrote = True
                report.ok("ci.yml", f"{len(pins)} pin line(s) {current[:12]} -> {target}")
    except (SyncError, OSError) as exc:
        report.fail("pin sync", str(exc))
        for rel, data in restore.items():
            path = root / rel
            if data is None:
                path.unlink(missing_ok=True)
            else:
                _atomic_write(path, data)
        if restore:
            report.lines.append(f"      restored {', '.join(sorted(restore))}")
    for line in report.lines:
        print(line)
    if report.failures:
        print("forge pin sync: FAILED", file=sys.stderr)
        return 1
    print("forge pin sync: ok" + (" (ci.yml updated)" if wrote else ""))
    return 0


def _read_or_none(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="forge_pin_sync.py",
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Verify the current pin and mirrors; write nothing")
    mode.add_argument("--sync", action="store_true", help="Verify --sha and move the ci.yml pin to it")
    parser.add_argument("--sha", help="Target Forge commit for --sync (must be HEAD of --forge)")
    parser.add_argument("--forge", help="Forge checkout (default: <root>/projects/forge)")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="Broadsword root (default: this repo)")
    parser.add_argument("--runtime", help="command_matrix test transcript for the Studio matrix step")
    parser.add_argument("--write-matrix", action="store_true",
                        help="With --sync --runtime: regenerate STUDIO_COMMAND_MATRIX.json, then recheck it")
    parser.add_argument("--skip-matrix", action="store_true",
                        help="With --sync: move the pin without a matrix transcript (reported as skipped)")
    parser.add_argument("--adopt-forge-mirrors", action="store_true",
                        help="With --sync: copy drifted mirror files from Forge into root")
    parser.add_argument("--allow-non-descendant", action="store_true",
                        help="With --sync: allow a target that does not descend from the current pin")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.sync and not args.sha:
        parser.error("--sync needs --sha <commit>")
    if args.check and (args.sha or args.write_matrix or args.skip_matrix
                       or args.adopt_forge_mirrors or args.allow_non_descendant):
        parser.error("--sha, --write-matrix, --skip-matrix, --adopt-forge-mirrors and "
                     "--allow-non-descendant only apply to --sync")
    if args.write_matrix and not args.runtime:
        parser.error("--write-matrix needs --runtime")
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
