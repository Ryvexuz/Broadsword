#!/usr/bin/env python3
"""Deterministic Zero-GPL Supply-Chain & Notice Completeness Gate (M6c / ADR 0003).

Python 3.11+, stdlib only. Zero hardcoded absolute paths.
Checks:
1. No unilateral distribution license (`LICENSE*` files or Cargo `license = ...` fields);
   `LICENSE.PENDING_USER_AUTH.md` present in both Broadsword root and `projects/forge`.
2. All resolved Cargo crates (`cargo metadata --format-version 1 --offline --locked`) in
   both root and Forge use allow-listed permissive SPDX licenses (with `OR`-selectable
   permissive fallback when dual-licensed, e.g., `MIT OR Apache-2.0 OR LGPL-2.1-or-later`)
   and appear in `THIRD_PARTY_NOTICES.md`.
3. All `shared/native/` bundles in `native/manifest.toml` pass `native_deps.verify_manifest`,
   contain zero GPL binaries (`libx264`/`libx265`/`x264`/`--enable-gpl`), and appear in
   `THIRD_PARTY_NOTICES.md`.
4. Embedded NeDO weights (`zhojyu/nedo`, `jethac/nedo-strix`, full Apache-2.0 text) and
   open artist assets (`AvatarSample_A.vrm` CC0-1.0, `LeePerrySmith.glb` CC-BY-3.0, Khronos
   fixtures CC-BY-4.0) are attributed in `THIRD_PARTY_NOTICES.md` with zero GPL/NC terms.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tomllib

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import native_deps  # noqa: E402

PERMISSIVE_SPDX = frozenset({
    "0BSD",
    "Apache-2.0",
    "Apache-2.0 WITH LLVM-exception",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "BSL-1.0",
    "CC0-1.0",
    "CDLA-Permissive-2.0",
    "IJG",
    "ISC",
    "MIT",
    "MIT-0",
    "MPL-2.0",
    "NCSA",
    "Unicode-3.0",
    "Unicode-DFS-2016",
    "Unlicense",
    "Zlib",
})

FORBIDDEN_LICENSE_TOKENS = (
    "GPL",
    "AGPL",
    "SSPL",
    "CC-BY-NC",
    "WTFPL",
)


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _split_top_level(expr: str, op: str) -> list[str]:
    """Split an SPDX expression on `op` (`AND` / `OR` / `/`) outside parentheses."""
    parts: list[str] = []
    depth = 0
    buf: list[str] = []
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch == "(":
            depth += 1
            buf.append(ch)
            i += 1
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
            i += 1
        elif depth == 0:
            if op == "/" and ch == "/":
                parts.append("".join(buf).strip())
                buf = []
                i += 1
                continue
            if op in ("AND", "OR") and expr[i:].startswith(f" {op} "):
                parts.append("".join(buf).strip())
                buf = []
                i += len(op) + 2
                continue
            buf.append(ch)
            i += 1
        else:
            buf.append(ch)
            i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _strip_outer_parens(expr: str) -> str:
    s = expr.strip()
    while s.startswith("(") and s.endswith(")"):
        depth = 0
        wraps_all = True
        for idx, ch in enumerate(s):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and idx < len(s) - 1:
                    wraps_all = False
                    break
        if wraps_all and depth == 0:
            s = s[1:-1].strip()
        else:
            break
    return s


def is_spdx_zero_gpl(expr: str | None) -> tuple[bool, str]:
    """Return (ok, reason) verifying that every AND-clause has a permissive OR-option."""
    if not expr or not isinstance(expr, str) or not expr.strip():
        return False, "missing SPDX license expression"
    s = _strip_outer_parens(expr)
    if s in PERMISSIVE_SPDX:
        return True, "permissive"

    or_parts = _split_top_level(s, "OR")
    if len(or_parts) > 1:
        reasons = []
        for part in or_parts:
            ok, reason = is_spdx_zero_gpl(part)
            if ok:
                return True, f"OR branch accepted ({part})"
            reasons.append(f"{part}: {reason}")
        return False, "; ".join(reasons)

    slash_parts = _split_top_level(s, "/")
    if len(slash_parts) > 1:
        for part in slash_parts:
            ok, _ = is_spdx_zero_gpl(part)
            if ok:
                return True, f"slash dual-license accepted ({part})"
        return False, f"no permissive branch in slash expression {expr!r}"

    and_parts = _split_top_level(s, "AND")
    if len(and_parts) > 1:
        for part in and_parts:
            ok, reason = is_spdx_zero_gpl(part)
            if not ok:
                return False, f"AND branch rejected ({part}: {reason})"
        return True, "all AND branches permissive"

    upper = s.upper()
    if "LGPL" in upper:
        return False, f"LGPL-only crate {expr!r} requires explicit dynamic exception"
    for bad in FORBIDDEN_LICENSE_TOKENS:
        if bad in upper:
            return False, f"forbidden license token {bad!r} in {expr!r}"
    return False, f"license {expr!r} is not in PERMISSIVE_SPDX allow-list"


def _collect_cargo_manifests(root: Path, forge: Path) -> list[Path]:
    seen: set[Path] = set()
    manifests: list[Path] = []

    def _add(p: Path) -> None:
        if p.is_file():
            rp = p.resolve()
            if rp not in seen:
                seen.add(rp)
                manifests.append(p)

    _add(root / "Cargo.toml")
    _add(forge / "Cargo.toml")
    skip_dirs = frozenset({"target", "build", ".git", "worktrees", "scratch"})
    for base in (root / "crates", forge):
        if not base.is_dir():
            continue
        for dp, dns, fns in os.walk(base, followlinks=False):
            dns[:] = sorted(d for d in dns if d not in skip_dirs and not Path(dp, d).is_symlink())
            if "Cargo.toml" in fns:
                _add(Path(dp) / "Cargo.toml")

    if shutil.which("cargo") is not None:
        for top in (root / "Cargo.toml", forge / "Cargo.toml"):
            if not top.is_file():
                continue
            try:
                res = subprocess.run(
                    ["cargo", "metadata", "--manifest-path", str(top), "--no-deps", "--format-version", "1", "--offline", "--locked"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                )
                if res.returncode == 0:
                    meta = json.loads(res.stdout)
                    ws_ids = set(meta.get("workspace_members") or [])
                    for pkg in meta.get("packages", []):
                        if pkg.get("id") in ws_ids and isinstance(pkg.get("manifest_path"), str):
                            _add(Path(pkg["manifest_path"]))
            except OSError:
                pass
    return manifests


def check_no_unilateral_license(root: Path, forge: Path) -> list[str]:
    errors: list[str] = []
    for label, base in (("root", root), ("forge", forge)):
        placeholder = base / "LICENSE.PENDING_USER_AUTH.md"
        if not placeholder.is_file() or placeholder.stat().st_size == 0:
            errors.append(f"{label}: missing non-empty {placeholder.name}")
        for forbidden_name in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"):
            if (base / forbidden_name).exists():
                errors.append(
                    f"{label}: unilateral distribution license file `{forbidden_name}` found (Rule R1 forbids selecting license without user authorization)"
                )

    manifests = _collect_cargo_manifests(root, forge)

    for mf in manifests:
        if "target" in mf.parts or not mf.is_file():
            continue
        data = tomllib.loads(mf.read_text(encoding="utf-8"))
        pkg = data.get("package") or {}
        if "license" in pkg or "license-file" in pkg:
            errors.append(f"{mf}: `[package]` must not set `license` or `license-file` without user auth")
        ws_pkg = (data.get("workspace") or {}).get("package") or {}
        if "license" in ws_pkg or "license-file" in ws_pkg:
            errors.append(f"{mf}: `[workspace.package]` must not set `license` or `license-file` without user auth")

    return errors


def _load_cargo_metadata(manifest_path: Path) -> dict:
    res = subprocess.run(
        [
            "cargo",
            "metadata",
            "--manifest-path",
            str(manifest_path),
            "--format-version",
            "1",
            "--offline",
            "--locked",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"cargo metadata failed for {manifest_path}: {res.stderr.strip()}")
    return json.loads(res.stdout)


def check_cargo_metadata_and_notices(
    label: str,
    metadata: dict,
    notices_texts: list[tuple[str, str]],
) -> tuple[list[str], int]:
    errors: list[str] = []
    ws_ids = set(metadata.get("workspace_members") or [])
    ext_pkgs = [p for p in metadata.get("packages", []) if p.get("id") not in ws_ids]
    for p in ext_pkgs:
        name = p.get("name", "<unknown>")
        ver = p.get("version", "<unknown>")
        lic = p.get("license")
        ok, reason = is_spdx_zero_gpl(lic)
        if not ok:
            errors.append(f"{label} crate `{name} {ver}` failed zero-GPL check: {reason}")
        row_pat = re.compile(
            rf"^\s*\|\s*`{re.escape(str(name))}`\s*\|\s*`{re.escape(str(ver))}`\s*\|",
            re.MULTILINE,
        )
        for n_label, n_text in notices_texts:
            if not row_pat.search(n_text):
                errors.append(f"{n_label}: missing same-row crate entry `{name}` `{ver}`")
    return errors, len(ext_pkgs)


def check_native_supply_chain(
    root: Path,
    forge: Path,
    notices_texts: list[tuple[str, str]],
) -> tuple[list[str], int]:
    errors: list[str] = []
    pkg_count = 0
    for label, base in (("root", root), ("forge", forge)):
        try:
            mf = native_deps.verify_manifest(root=base)
            pkg_count = len(mf.packages)
        except native_deps.NativeDepsError as exc:
            errors.append(f"{label} native manifest verification failed: {exc}")
            continue
        for pkg in mf.packages:
            for n_label, n_text in notices_texts:
                if f"`{pkg.id}`" not in n_text:
                    errors.append(f"{n_label}: missing native bundle `{pkg.id}`")

    native_dir = root / "shared" / "native"
    if native_dir.is_symlink():
        errors.append("forbidden symlink at shared/native")
    elif native_dir.is_dir():
        for dp, dns, fns in os.walk(native_dir, followlinks=False):
            kept_dns: list[str] = []
            for d in dns:
                dp_child = Path(dp, d)
                if dp_child.is_symlink():
                    rel = dp_child.relative_to(native_dir).as_posix()
                    errors.append(f"forbidden symlink directory in shared/native: {rel}")
                else:
                    kept_dns.append(d)
            dns[:] = kept_dns
            for fn in fns:
                fp = Path(dp, fn)
                if fp.is_symlink():
                    rel = fp.relative_to(native_dir).as_posix()
                    errors.append(f"forbidden symlink file in shared/native: {rel}")
                    continue
                low = fn.lower()
                if any(bad in low for bad in ("libx264", "x264", "libx265", "xvid")):
                    rel = fp.relative_to(native_dir).as_posix()
                    errors.append(f"forbidden GPL codec binary present in shared/native: {rel}")

        ffmpeg_exe = native_dir / "ffmpeg-lgpl-9.1" / "bin" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        if ffmpeg_exe.is_file():
            res = subprocess.run(
                [str(ffmpeg_exe), "-version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            out = res.stdout + "\n" + res.stderr
            if res.returncode != 0:
                errors.append(f"ffmpeg -version failed with exit {res.returncode}")
            else:
                if "--enable-gpl" in out:
                    errors.append("ffmpeg build configuration contains forbidden `--enable-gpl`")
                if "--disable-libx264" not in out:
                    errors.append("ffmpeg build configuration missing `--disable-libx264`")
                if "--enable-libopenh264" not in out:
                    errors.append("ffmpeg build configuration missing `--enable-libopenh264`")
    return errors, pkg_count


def check_assets_and_weights(
    root: Path,
    forge: Path,
    notices_texts: list[tuple[str, str]],
) -> list[str]:
    errors: list[str] = []
    nedo_notice = forge / "core" / "numerics" / "assets" / "nedo" / "NOTICE"
    if not nedo_notice.is_file():
        errors.append(f"missing NeDO NOTICE file: {nedo_notice}")

    required_attributions = [
        "zhojyu/nedo",
        "jethac/nedo-strix",
        "Apache License",
        "Version 2.0, January 2004",
        "AvatarSample_A.vrm",
        "CC0-1.0",
        "LeePerrySmith.glb",
        "CC-BY-3.0",
        "Box.glb",
        "MetalRoughSpheres.glb",
        "CC-BY-4.0",
    ]
    for n_label, n_text in notices_texts:
        for req in required_attributions:
            if req not in n_text:
                errors.append(f"{n_label}: missing required attribution/license marker `{req}`")

    # Verify checked-in asset provenance files do not declare NC or GPL asset licenses.
    for pat in ("**/LICENSES.md", "**/SOURCE.md", "**/PROVENANCE.md"):
        for doc in sorted(forge.glob(pat)):
            if "target" in doc.parts:
                continue
            txt = doc.read_text(encoding="utf-8", errors="replace")
            if re.search(r"\bCC-BY-NC|\bGPLv[23]\b|\bGPL-3\.0|\bAGPL", txt, re.IGNORECASE):
                errors.append(f"forbidden NC/GPL license reference in asset metadata: {doc}")
    return errors


def run_check(root: Path, *, check_cargo: bool = True) -> dict:
    root = root.resolve()
    forge = root / "projects" / "forge"
    errors: list[str] = []

    errors.extend(check_no_unilateral_license(root, forge))

    notices_texts: list[tuple[str, str]] = []
    for label, path in (
        ("root/THIRD_PARTY_NOTICES.md", root / "THIRD_PARTY_NOTICES.md"),
        ("forge/THIRD_PARTY_NOTICES.md", forge / "THIRD_PARTY_NOTICES.md"),
    ):
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"missing non-empty {label}")
        else:
            notices_texts.append((label, path.read_text(encoding="utf-8")))

    root_crates = 0
    forge_crates = 0
    if check_cargo and notices_texts:
        root_meta = _load_cargo_metadata(root / "Cargo.toml")
        r_errs, root_crates = check_cargo_metadata_and_notices(
            "root", root_meta, [("root/THIRD_PARTY_NOTICES.md", notices_texts[0][1])]
        )
        errors.extend(r_errs)

        forge_meta = _load_cargo_metadata(forge / "Cargo.toml")
        f_errs, forge_crates = check_cargo_metadata_and_notices(
            "forge", forge_meta, notices_texts
        )
        errors.extend(f_errs)

    native_errs, native_bundles = check_native_supply_chain(root, forge, notices_texts)
    errors.extend(native_errs)

    if notices_texts:
        errors.extend(check_assets_and_weights(root, forge, notices_texts))

    return {
        "ok": len(errors) == 0,
        "root_external_crates": root_crates,
        "forge_external_crates": forge_crates,
        "native_bundles": native_bundles,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify zero-GPL supply chain and third-party notices")
    parser.add_argument("--root", type=Path, default=repo_root(), help="Broadsword root path")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = parser.parse_args(argv)

    result = run_check(args.root)
    if args.json:
        print(json.dumps(result, indent=2))
    elif result["ok"]:
        print(
            f"licenses: ok (root_ext={result['root_external_crates']}, "
            f"forge_ext={result['forge_external_crates']}, "
            f"native_bundles={result['native_bundles']}, 0 GPL/notice violations)"
        )
    else:
        for err in result["errors"]:
            print(f"LICENSE VIOLATION: {err}", file=sys.stderr)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
