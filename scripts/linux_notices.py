#!/usr/bin/env python3
"""Build a Linux third-party notice report from staged SDK `build-receipt.json` files.

Each package directory directly under `--sdk-root` that holds a `build-receipt.json` is
one entry. That covers the local SDK prefix (`~/.local/share/broadsword-sdk`, or
`$BROADSWORD_SDK_PREFIX`) and a staged `shared/native/`. For each receipt the tool:

* fails closed on a receipt that is unreadable, not schema 1, or missing its package,
  version, license, linkage or file list;
* applies the zero-GPL rule from `native_deps.validate_license_and_linkage` to every term
  of the license expression. A GPL term is a violation. An LGPL term is allowed only with
  `linkage = "dynamic-lgpl"`. Terms that are on neither allow-list (for example
  `LicenseRef-*`) are listed as unreviewed but are not violations;
* takes the license files from the `native/manifest.toml` Linux target when the package
  has one, or otherwise from license-like files the receipt lists, and checks that each
  is a regular file inside the package whose SHA-256 matches the receipt.

Output is deterministic: entries are sorted, and no timestamps or absolute paths are
written. The tool never edits `THIRD_PARTY_NOTICES.md` or changes `check_licenses.py`.

Modes:
  --summary        print one line per package and the totals (default)
  --write PATH     write the Markdown report to PATH (atomic; refuses THIRD_PARTY_NOTICES.md)
  --check PATH     fail unless PATH equals the report that would be written
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
import tomllib

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import native_deps  # noqa: E402

RECEIPT = "build-receipt.json"
TARGET = "linux-x86_64"
PROTECTED = REPO / "THIRD_PARTY_NOTICES.md"
LICENSE_NAME_RE = re.compile(r"^(LICEN[CS]E|COPYING|COPYRIGHT|NOTICE)([._-].*)?$", re.IGNORECASE)


class NoticeError(Exception):
    pass


@dataclass(frozen=True)
class ManifestTarget:
    package_id: str
    license_files: tuple[str, ...]
    sources: tuple[tuple[str, str, str, str], ...]  # (id, version, license, url)


@dataclass
class LicenseFile:
    path: str
    sha256: str
    text: str


@dataclass
class Entry:
    directory: str
    package: str = ""
    version: str = ""
    platform: str = ""
    license: str = ""
    linkage: str = ""
    source_url: str = ""
    source_sha256: str = ""
    manifest_id: str = ""
    manifest_sources: tuple[tuple[str, str, str, str], ...] = ()
    license_source: str = ""
    license_files: list[LicenseFile] = field(default_factory=list)
    gpl_violations: list[str] = field(default_factory=list)
    unreviewed: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- manifest


def load_manifest_targets(manifest: Path) -> dict[str, ManifestTarget]:
    """Map each Linux install directory name (install prefix and staged dir name) to its manifest target."""
    try:
        data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise NoticeError(f"cannot read manifest {manifest}: {exc}") from exc
    out: dict[str, ManifestTarget] = {}
    for pkg in data.get("packages", []):
        if not isinstance(pkg, dict) or not isinstance(pkg.get("id"), str):
            continue
        target = pkg.get("targets", {}).get(TARGET)
        if not isinstance(target, dict):
            continue
        version = str(target.get("version", pkg.get("version", "")))
        files = tuple(_safe_rel(f"{pkg['id']} license_file", p) for p in target.get("license_files", []))
        sources = tuple(
            (str(s.get("id", "")), str(s.get("version", "")), str(s.get("license", "")), str(s.get("url", "")))
            for s in target.get("sources", [])
            if isinstance(s, dict)
        )
        entry = ManifestTarget(pkg["id"], files, sources)
        names = {target.get("install_prefix") or f"{pkg['id']}-{version}-{TARGET}"}
        if isinstance(pkg.get("rel_dir"), str):
            names.add(PurePosixPath(pkg["rel_dir"]).name)
        for name in names:
            out[name] = entry
    return out


def _safe_rel(label: str, raw: object) -> str:
    if not isinstance(raw, str) or not raw or "\\" in raw or "\0" in raw:
        raise NoticeError(f"{label}: invalid path {raw!r}")
    p = PurePosixPath(raw)
    if p.is_absolute() or ".." in p.parts or p.parts[0].endswith(":"):
        raise NoticeError(f"{label}: path {raw!r} must stay relative without '..'")
    return p.as_posix()


# ---------------------------------------------------------------- license policy


def license_terms(expr: str) -> list[list[str]]:
    """Split an SPDX-style expression into AND groups of OR alternatives, with `WITH` exceptions dropped."""
    groups = []
    for and_part in re.split(r"\s+AND\s+", expr.replace("(", " ").replace(")", " ").strip()):
        alts = []
        for alt in re.split(r"\s+OR\s+", and_part.strip()):
            term = re.split(r"\s+WITH\s+", alt.strip())[0].strip()
            if term:
                alts.append(term)
        if alts:
            groups.append(alts)
    return groups


def classify_license(pkg: str, expr: str, linkage: str) -> tuple[list[str], list[str]]:
    """Return (gpl_violations, unreviewed_terms) for one receipt's license expression."""
    violations: list[str] = []
    unreviewed: list[str] = []
    groups = license_terms(expr)
    if not groups:
        return [f"{pkg}: empty license expression"], []
    for alts in groups:
        problems: list[str] = []
        unknown: list[str] = []
        accepted = False
        for term in alts:
            if term in native_deps.LGPL_LICENSES or "GPL" in term.upper():
                # Receipts use free-form linkage labels ("dynamic", "tool-process", ...). Only
                # "dynamic-lgpl" satisfies the LGPL rule; any other label is checked as a
                # non-LGPL linkage so the shared rule rejects it.
                checked = "dynamic-lgpl" if linkage == "dynamic-lgpl" else "tool-process"
                try:
                    native_deps.validate_license_and_linkage(pkg, term, checked)
                except native_deps.NativeDepsError as exc:
                    problems.append(str(exc))
                else:
                    accepted = True
            elif term in native_deps.PERMISSIVE_LICENSES:
                accepted = True
            else:
                unknown.append(term)
        if accepted:
            continue
        # No alternative is acceptable: every GPL problem counts, and unknown terms need review.
        violations.extend(problems)
        unreviewed.extend(unknown)
    return violations, sorted(set(unreviewed))


# ---------------------------------------------------------------- receipts


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _receipt_files(receipt: dict) -> dict[str, dict]:
    files = receipt.get("files")
    if not isinstance(files, list):
        raise NoticeError("receipt has no files[] list")
    out: dict[str, dict] = {}
    for item in files:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise NoticeError(f"receipt files[] entry is malformed: {item!r}")
        out[_safe_rel("receipt file", item["path"])] = item
    return out


def _resolve_in_receipt(rel: str, files: dict[str, dict]) -> tuple[str, dict]:
    """Follow receipt-recorded symlinks (inside the package) to the file entry."""
    seen = set()
    while True:
        item = files.get(rel)
        if item is None:
            raise NoticeError(f"license file {rel} is not listed in the receipt")
        if item.get("kind") != "symlink":
            return rel, item
        if rel in seen:
            raise NoticeError(f"license file {rel} is a symlink loop")
        seen.add(rel)
        target = item.get("target")
        if not isinstance(target, str):
            raise NoticeError(f"license symlink {rel} has no target")
        joined = PurePosixPath(rel).parent / target
        parts: list[str] = []
        for part in joined.parts:
            if part == "..":
                if not parts:
                    raise NoticeError(f"license symlink {rel} points outside the package")
                parts.pop()
            elif part != ".":
                parts.append(part)
        rel = "/".join(parts)


def _check_license_file(pkg_dir: Path, rel: str, files: dict[str, dict]) -> LicenseFile:
    real_rel, item = _resolve_in_receipt(rel, files)
    if item.get("kind", "file") != "file":
        raise NoticeError(f"license file {rel} is a {item.get('kind')!r}, not a file")
    path = pkg_dir / real_rel
    if path.is_symlink() or not path.is_file():
        raise NoticeError(f"license file {rel} is missing or not a regular file on disk")
    resolved = path.resolve()
    if not resolved.is_relative_to(pkg_dir.resolve()):
        raise NoticeError(f"license file {rel} resolves outside the package")
    digest = _sha256(path)
    want = item.get("sha256")
    if not isinstance(want, str) or not re.fullmatch(r"[0-9a-f]{64}", want):
        raise NoticeError(f"license file {rel} has no sha256 in the receipt")
    if digest != want:
        raise NoticeError(f"license file {rel} sha256 {digest} does not match the receipt ({want})")
    text = path.read_bytes().decode("utf-8", errors="replace")
    return LicenseFile(rel, digest, text)


def _discovered_license_files(files: dict[str, dict]) -> list[str]:
    found = []
    for rel, item in files.items():
        if item.get("kind", "file") not in ("file", "symlink"):
            continue
        p = PurePosixPath(rel)
        if rel.startswith("share/licenses/") or LICENSE_NAME_RE.match(p.name):
            found.append(rel)
    return sorted(found)


def read_entry(pkg_dir: Path, manifest: dict[str, ManifestTarget]) -> Entry:
    entry = Entry(directory=pkg_dir.name)
    try:
        try:
            receipt = json.loads((pkg_dir / RECEIPT).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise NoticeError(f"unreadable {RECEIPT}: {exc}") from exc
        if not isinstance(receipt, dict):
            raise NoticeError(f"{RECEIPT} is not a JSON object")
        if receipt.get("schema_version") != 1:
            raise NoticeError(f"unsupported schema_version {receipt.get('schema_version')!r}")
        for key in ("package", "version", "license", "linkage"):
            if not isinstance(receipt.get(key), str) or not receipt[key].strip():
                raise NoticeError(f"receipt field {key!r} is missing or empty")
        entry.package = receipt["package"]
        entry.version = receipt["version"]
        entry.platform = str(receipt.get("platform", ""))
        entry.license = receipt["license"]
        entry.linkage = receipt["linkage"]
        entry.source_url = str(receipt.get("source_url", ""))
        entry.source_sha256 = str(receipt.get("sha256", ""))
        if entry.platform and entry.platform != TARGET:
            raise NoticeError(f"receipt platform {entry.platform!r} is not {TARGET}")
        files = _receipt_files(receipt)
        entry.gpl_violations, entry.unreviewed = classify_license(entry.package, entry.license, entry.linkage)

        target = manifest.get(pkg_dir.name)
        if target and target.license_files:
            entry.manifest_id = target.package_id
            entry.manifest_sources = target.sources
            entry.license_source = "manifest"
            wanted = list(target.license_files)
        else:
            if target:
                entry.manifest_id = target.package_id
                entry.manifest_sources = target.sources
            entry.license_source = "receipt"
            wanted = _discovered_license_files(files)
        if not wanted:
            raise NoticeError("no license files declared in the manifest or listed in the receipt")
        for rel in wanted:
            try:
                entry.license_files.append(_check_license_file(pkg_dir, rel, files))
            except (NoticeError, OSError) as exc:
                entry.errors.append(str(exc))
    except NoticeError as exc:
        entry.errors.append(str(exc))
    return entry


def scan(sdk_root: Path, manifest_path: Path) -> list[Entry]:
    if not sdk_root.is_dir():
        raise NoticeError(f"SDK root {sdk_root} is not a directory")
    manifest = load_manifest_targets(manifest_path)
    dirs = sorted(p for p in sdk_root.iterdir() if p.is_dir() and (p / RECEIPT).exists())
    if not dirs:
        raise NoticeError(f"no */{RECEIPT} under {sdk_root}")
    return [read_entry(d, manifest) for d in dirs]


# ---------------------------------------------------------------- output


def _md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render(entries: list[Entry], include_texts: bool) -> str:
    out = [
        "# Linux SDK third-party notices",
        "",
        "Generated by `scripts/linux_notices.py` from staged `build-receipt.json` files. Do not edit by hand.",
        "License-file hashes match each package's build receipt.",
        "",
        "| Directory | Package | Version | License | Linkage |",
        "| --- | --- | --- | --- | --- |",
    ]
    for e in entries:
        out.append(f"| `{e.directory}` | {_md_cell(e.package)} | {_md_cell(e.version)} | "
                   f"`{_md_cell(e.license)}` | `{_md_cell(e.linkage)}` |")
    for e in entries:
        out += ["", f"## {e.directory}", ""]
        out.append(f"- Package: `{e.package}` {e.version} ({e.platform or 'unknown platform'})")
        out.append(f"- License: `{e.license}`")
        out.append(f"- Linkage: `{e.linkage}`")
        if e.source_url:
            out.append(f"- Source: <{e.source_url}> (sha256 `{e.source_sha256}`)")
        if e.manifest_id:
            out.append(f"- Manifest package: `{e.manifest_id}`")
        for sid, sver, slic, surl in e.manifest_sources:
            out.append(f"  - Bundled source `{sid}` {sver}: `{slic}` <{surl}>")
        if e.unreviewed:
            out.append(f"- Unreviewed license terms: {', '.join(f'`{t}`' for t in e.unreviewed)}")
        out.append(f"- License files (from {e.license_source}):")
        for lf in e.license_files:
            out.append(f"  - `{lf.path}` sha256 `{lf.sha256}`")
        if include_texts:
            for lf in e.license_files:
                fence = "````" if "```" in lf.text else "```"
                out += ["", f"### {e.directory}/{lf.path}", "", fence + "text", lf.text.rstrip("\n"), fence]
    return "\n".join(out) + "\n"


def problems(entries: list[Entry]) -> tuple[int, int]:
    return sum(len(e.gpl_violations) for e in entries), sum(len(e.errors) for e in entries)


def print_summary(entries: list[Entry]) -> None:
    for e in entries:
        state = "FAIL" if e.gpl_violations or e.errors else "ok"
        extra = f"; unreviewed {', '.join(e.unreviewed)}" if e.unreviewed else ""
        print(f"{state:4}  {e.directory}: {e.package} {e.version} [{e.license}] {e.linkage}; "
              f"{len(e.license_files)} license file(s) from {e.license_source}{extra}")
        for v in e.gpl_violations:
            print(f"      GPL violation: {v}")
        for err in e.errors:
            print(f"      error: {err}")
    gpl, errs = problems(entries)
    unreviewed = sum(len(e.unreviewed) for e in entries)
    print(f"linux notices: {len(entries)} receipts, {gpl} GPL violations, {errs} errors, "
          f"{unreviewed} unreviewed terms")


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def default_sdk_root() -> Path:
    raw = os.environ.get("BROADSWORD_SDK_PREFIX", "").strip()
    return Path(raw) if raw else Path.home() / ".local" / "share" / "broadsword-sdk"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="linux_notices.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--sdk-root", type=Path, default=None,
                        help="Directory of staged packages (default: $BROADSWORD_SDK_PREFIX or ~/.local/share/broadsword-sdk)")
    parser.add_argument("--manifest", type=Path, default=REPO / "native" / "manifest.toml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--summary", action="store_true", help="Print the per-package summary (default)")
    mode.add_argument("--write", type=Path, metavar="PATH", help="Write the Markdown report")
    mode.add_argument("--check", type=Path, metavar="PATH", help="Compare PATH with the report")
    parser.add_argument("--include-texts", action="store_true", help="Embed each license file's text")
    args = parser.parse_args(argv)
    sdk_root = (args.sdk_root or default_sdk_root()).expanduser()
    try:
        entries = scan(sdk_root, args.manifest)
    except NoticeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print_summary(entries)
    gpl, errs = problems(entries)
    if gpl or errs:
        print("linux notices: FAILED (fix the receipts or packages above; nothing written)", file=sys.stderr)
        return 1
    report = render(entries, args.include_texts).encode("utf-8")
    if args.write:
        dest = args.write.expanduser().resolve()
        if dest == PROTECTED.resolve():
            print(f"error: refusing to overwrite {PROTECTED.name}; write a separate file", file=sys.stderr)
            return 2
        _atomic_write(dest, report)
        print(f"wrote {dest}")
    elif args.check:
        try:
            current = args.check.expanduser().read_bytes()
        except OSError as exc:
            print(f"error: cannot read {args.check}: {exc}", file=sys.stderr)
            return 1
        if current.replace(b"\r\n", b"\n") != report:
            print(f"linux notices: {args.check} is out of date; rerun with --write", file=sys.stderr)
            return 1
        print(f"{args.check} is up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
