"""Read-only Linux SDK identity check, called with pins from the build recipe."""

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

PLATFORM = "linux-x86_64"
RECEIPT = "build-receipt.json"


def installed_files(prefix: Path, package: str) -> list[dict]:
    """Use the same inventory for receipt creation, build reuse and offline checks."""
    def fail(error):
        raise error

    files = []
    for root, dirs, names in os.walk(prefix, onerror=fail, followlinks=False):
        base = Path(root)
        if package == "tools" and base == prefix:
            # Other tools can be installed alongside the staged bootstrap tree.
            dirs[:] = [d for d in dirs if d in ("bin", "include", "lib", "share")]
            names.clear()
        for name in list(dirs):
            if (base / name).is_symlink():
                dirs.remove(name)
                names.append(name)
        for name in names:
            path = base / name
            if path == prefix / RECEIPT:
                continue
            rel = path.relative_to(prefix).as_posix()
            st = path.lstat()
            if stat.S_ISLNK(st.st_mode):
                files.append({"path": rel, "kind": "symlink", "target": os.readlink(path)})
            elif stat.S_ISREG(st.st_mode):
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                files.append({
                    "path": rel, "kind": "file", "mode": f"{stat.S_IMODE(st.st_mode):04o}",
                    "size": st.st_size, "sha256": digest.hexdigest(),
                })
    return sorted(files, key=lambda item: item["path"])


def compare(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label} mismatch (got {actual!r}, expected {expected!r})")


def check_manifest(script, package, version, dirname, sources):
    # Reuse the staging reader's platform selection and broadsword.toml checks.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    try:
        import native_deps
    finally:
        sys.path.pop(0)

    try:
        manifest = native_deps.verify_manifest(target_platform=PLATFORM)
    except native_deps.NativeDepsError as exc:
        raise ValueError(str(exc)) from exc
    target = next((p for p in manifest.packages if p.id == package), None)
    if target is None and package in {"tools", "sdl3", "zlib", "xz", "expat", "vkval"}:
        return  # Standalone recipes without a staging manifest entry.
    if target is None:
        raise ValueError(f"missing Linux manifest target for {package}")
    compare("manifest platform", target.platform, PLATFORM)
    compare("manifest version", version, target.version)
    if target.kind == "source-build":
        compare("manifest build_script", f"native/build/{script.name}", target.build_script)
        compare("manifest install_prefix", dirname, target.install_prefix)
    # The manifest pins a subset. Multi-source target.sha256 is an aggregate,
    # whereas the receipt's top-level sha256 always identifies the first archive.
    for index, pin in enumerate(target.sources or (target,)):
        candidates = sources if index else sources[:1]
        if not any(s["url"] == pin.url and s["sha256"] == pin.sha256 for s in candidates):
            raise ValueError(f"manifest source/SHA-256 mismatch for {pin.url} (expected {pin.sha256})")


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate receipt key")
    return result


def check_pins(field, recorded, pins):
    if not isinstance(recorded, list):
        raise ValueError(f"missing or invalid {field} list")
    compare(f"{field} count", len(recorded), len(pins))
    for i, pin in enumerate(pins):
        label = f"{field}[{i}] ({pin['name']})"
        if not isinstance(recorded[i], dict):
            raise ValueError(f"invalid {label}")
        for key, value in pin.items():
            compare(f"{label} {key}", recorded[i].get(key), value)


def verify(prefix: Path, script: Path, package: str, version: str, sources: list[dict], patches=()):
    compare("recipe package", package, script.stem.split("-", 1)[-1])
    if package == "vkval":
        if prefix.parts[-3:] != ("tools", "vkval", "root"):
            raise ValueError(f"install directory mismatch (got {prefix!r}, expected .../tools/vkval/root)")
        dirname = "root"
    else:
        dirname = "tools" if package == "tools" else f"{package}-{version}-{PLATFORM}"
        compare("install directory", prefix.name, dirname)
    if not sources or any(not re.fullmatch("[0-9a-f]{64}", s["sha256"]) for s in sources):
        raise ValueError("missing or invalid recipe SHA-256 pin")
    check_manifest(script, package, version, dirname, sources)
    if prefix.is_symlink() or not prefix.is_dir():
        raise ValueError(f"missing or symlinked install directory {prefix}")
    path = prefix / RECEIPT
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or symlinked {path}")
    receipt = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(receipt, dict):
        raise ValueError(f"{RECEIPT} must be a JSON object")
    expected = {
        "package": package, "version": version, "platform": PLATFORM,
        "source_url": sources[0]["url"], "sha256": sources[0]["sha256"],
    }
    for key, value in expected.items():
        if key not in receipt:
            raise ValueError(f"missing {key} in {RECEIPT}")
        compare(key, receipt[key], value)
    check_pins("sources", receipt.get("sources"), sources)
    if patches or "patches" in receipt:
        check_pins("patches", receipt.get("patches"), patches)
    for patch in patches:
        path = script.parent / patch["name"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        compare(f"patch file {path.name} SHA-256", digest, patch["sha256"])

    files = installed_files(prefix, package)
    recorded = receipt.get("files")
    if not files or not isinstance(recorded, list):
        raise ValueError("missing or invalid installed files or receipt files list")
    compare("file_count", receipt.get("file_count"), len(files))
    compare("files count", len(recorded), len(files))
    for entry, actual in zip(recorded, files):
        compare(f"installed file {actual['path']}", actual, entry)


if __name__ == "__main__":
    script, package, version, prefix, *pins = sys.argv[1:]
    try:
        sources = []
        for pin in pins:
            name, url, sha256 = pin.split("|", 2)
            sources.append({"name": name, "url": url, "sha256": sha256})
        patches = []
        for pin in os.environ.get("BS_RCPT_PATCHES", "").splitlines():
            name, sha256, archive = pin.split("|", 2)
            patches.append({"name": name, "sha256": sha256, "applies_to": archive})
        verify(Path(prefix), Path(script), package, version, sources, patches)
    except (OSError, ValueError, RecursionError) as exc:
        sys.exit(f"[{package}] FAIL {prefix}: {exc}")
    print(f"[{package}] PASS {prefix} ({len(sources)} pinned archive{'s' if len(sources) != 1 else ''})")
