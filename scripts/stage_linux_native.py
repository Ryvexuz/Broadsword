"""Stage the locally built Linux native SDKs into a Forge native root.

Forge resolves native packages at `<forge root>/shared/native/<pkg>` (or under
`FORGE_NATIVE_ROOT`) and rejects symlinks that leave that root. The Linux SDKs
are built under `~/.local/share/broadsword-sdk/<install-prefix>` by
`native/build/build-all.sh`. This tool hardlinks (or copies, across
filesystems) each verified SDK into the Forge package directory.
When staging into Forge, also build and seal its Linux C++ bridges
(`opencolorio`, `occt`, `openusd-native`). An explicit --native-root without a
checkout stages SDKs only.

The package mapping comes from `native/manifest.toml`: each package's
`rel_dir` names the Forge directory and its `[packages.targets.linux-x86_64]`
`install_prefix` (or `<id>-<version>-linux-x86_64` for archive targets) names
the SDK install. Platform-neutral packages (`platform = "any"`) are copied from
an existing native root such as the main checkout's `shared/native`.

Usage:
  python3 -I -B scripts/stage_linux_native.py [--forge PATH | --native-root PATH]
      [--sdk-root PATH] [--neutral-source PATH] [--manifest PATH]
      [--package ID ...] [--replace] [--dry-run]
"""

import sys

sys.dont_write_bytecode = True

import argparse
from dataclasses import dataclass, replace
import errno
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import native_deps
from chores.locking import bs_lock

TARGET = "linux-x86_64"
BUILD_RECEIPT = "build-receipt.json"
NATIVE_RECEIPT = native_deps.RECEIPT_NAME
STAGE_MARKER = ".broadsword-linux-stage.json"
BUILD_ALL = "native/build/build-all.sh"
ELF_MAGIC = b"\x7fELF"


class StageError(Exception):
    """A package cannot be staged; the message says how to fix the cause."""


@dataclass(frozen=True)
class Package:
    id: str
    rel_dir: str  # Forge path, e.g. shared/native/ffmpeg-lgpl-9.1
    neutral: bool
    install_name: str  # SDK install dir name ("" for neutral packages)
    version: str  # Linux target version ("" for neutral packages)
    build_script: str

    @property
    def pkg_dir(self) -> str:
        return PurePosixPath(self.rel_dir).name


@dataclass(frozen=True)
class BridgeSpec:
    package_id: str
    builder_rel: str
    source_names: tuple[str, ...]
    library_name: str
    sdk_env_var: str
    bridge_env_var: str
    lock_label: str
    tmp_prefix: str


BRIDGES: dict[str, BridgeSpec] = {
    spec.package_id: spec
    for spec in (
        BridgeSpec(
            package_id="opencolorio",
            builder_rel="platform/color/native/build_bridge.py",
            source_names=("ocio_c_bridge.cpp",),
            library_name="libocio_c_bridge.so",
            sdk_env_var="FORGE_OCIO_DIR",
            bridge_env_var="FORGE_OCIO_BRIDGE_DIR",
            lock_label="ocio-bridge",
            tmp_prefix=".ocio-",
        ),
        BridgeSpec(
            package_id="occt",
            builder_rel="domains/cad/brep-kernel/native/build_bridge.py",
            source_names=("occt_c_bridge.cpp",),
            library_name="libocct_c_bridge.so",
            sdk_env_var="FORGE_OCCT_DIR",
            bridge_env_var="FORGE_OCCT_BRIDGE_DIR",
            lock_label="occt-bridge",
            tmp_prefix=".occt-",
        ),
        BridgeSpec(
            package_id="openusd-native",
            builder_rel="core/scene/native/build_bridge.py",
            source_names=("pxr_usd_c_bridge.cpp", "bsw_usd_c_abi.h"),
            library_name="libpxr_usd_c_bridge.so",
            sdk_env_var="FORGE_OPENUSD_DIR",
            bridge_env_var="FORGE_OPENUSD_BRIDGE_DIR",
            lock_label="openusd-bridge",
            tmp_prefix=".openusd-",
        ),
    )
}


@dataclass(frozen=True)
class Plan:
    package: Package
    source: Path
    receipt_sha256: str
    entries: tuple[dict, ...]  # files/symlinks to stage, relative to source
    sdk: native_deps.PackageSpec | None = None


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def default_sdk_root() -> Path:
    raw = os.environ.get("BROADSWORD_SDK_PREFIX", "").strip()
    if not raw:
        return Path.home() / ".local" / "share" / "broadsword-sdk"
    if "\0" in raw:
        raise StageError(f"BROADSWORD_SDK_PREFIX must not contain NUL bytes: {raw!r}")
    path = Path(raw)
    if not path.is_absolute():
        raise StageError(f"BROADSWORD_SDK_PREFIX must be an absolute directory path: {raw!r}")
    if ".." in path.parts or ".." in raw.replace("\\", "/").split("/"):
        raise StageError(f"BROADSWORD_SDK_PREFIX must not contain `..` traversal: {raw!r}")
    return path


def default_neutral_source(root: Path) -> Path:
    """Prefer this checkout's shared/native; fall back to the main checkout's (worktrees have none)."""
    local = root / "shared" / "native"
    if local.is_dir():
        return local
    try:
        common = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return local
    return Path(common).parent / "shared" / "native"


def _safe_rel(label: str, value: object) -> str:
    if not isinstance(value, str) or not value:
        raise StageError(f"{label}: expected a non-empty relative path, got {value!r}")
    path = PurePosixPath(value)
    if "\\" in value or path.is_absolute() or ".." in path.parts or "\0" in value:
        raise StageError(f"{label}: {value!r} must be a plain relative path without `..`")
    return value


def load_packages(manifest: Path) -> list[Package]:
    try:
        data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise StageError(f"cannot read manifest {manifest}: {exc}") from exc
    packages = []
    for raw in data.get("packages", []):
        pkg_id = raw.get("id")
        rel_dir = _safe_rel(f"manifest package {pkg_id!r} rel_dir", raw.get("rel_dir"))
        if raw.get("platform", "") == "any":
            packages.append(Package(pkg_id, rel_dir, True, "", "", ""))
            continue
        target = raw.get("targets", {}).get(TARGET)
        if target is None:
            continue  # No Linux build defined; nothing to stage.
        version = target.get("version", "")
        install = target.get("install_prefix") or f"{pkg_id}-{version}-{TARGET}"
        install = _safe_rel(f"manifest package {pkg_id!r} install_prefix", install)
        if "/" in install:
            raise StageError(f"manifest package {pkg_id!r}: install prefix {install!r} must be one directory")
        script = target.get("build_script", "")
        packages.append(Package(pkg_id, rel_dir, False, install, version, script))
    return packages


def forge_rel_dirs(forge_toml: Path) -> set[str]:
    """Return the package dirs Forge's forge.toml expects (native_*_dir keys)."""
    try:
        data = tomllib.loads(forge_toml.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise StageError(f"cannot read {forge_toml}: {exc}") from exc
    return {
        value for key, value in data.items()
        if key.startswith("native_") and key.endswith("_dir") and key != "native_dir" and isinstance(value, str)
    }


def _hint(pkg: Package) -> str:
    if pkg.neutral:
        return f"run `python3 -I scripts/native_deps.py fetch {pkg.id}` or pass --neutral-source"
    script = pkg.build_script or BUILD_ALL
    if script == BUILD_ALL:
        return f"run `{BUILD_ALL}`"
    return f"run `{script}` (or `{BUILD_ALL}`)"


def is_pe(path: Path) -> bool:
    """True when the file is a Windows PE image (MZ header pointing at a `PE\\0\\0` signature)."""
    try:
        with path.open("rb") as fh:
            head = fh.read(64)
            if len(head) < 64 or head[:2] != b"MZ":
                return False
            offset = int.from_bytes(head[0x3C:0x40], "little")
            fh.seek(offset)
            return fh.read(4) == b"PE\0\0"
    except OSError:
        return False


def _check_link_target(pkg: Package, rel: str, target: str) -> None:
    if not target or target.startswith("/") or "\\" in target:
        raise StageError(f"{pkg.id}: symlink {rel} -> {target!r} is not a relative in-tree link; {_hint(pkg)}")
    depth = len(PurePosixPath(rel).parts) - 1
    for part in PurePosixPath(target).parts:
        depth = depth - 1 if part == ".." else depth + (part != ".")
        if depth < 0:
            raise StageError(
                f"{pkg.id}: symlink {rel} -> {target!r} escapes the package; Forge rejects it. {_hint(pkg)}"
            )


def _walk(source: Path) -> dict[str, Path]:
    """Map every file and symlink below source to its relative POSIX path."""
    found = {}
    for top, dirs, files in os.walk(source):
        for name in files + [d for d in dirs if os.path.islink(os.path.join(top, d))]:
            full = Path(top, name)
            found[full.relative_to(source).as_posix()] = full
    return found


def _refuse_pe(pkg: Package, source: Path, rels) -> None:
    for rel in sorted(rels):
        full = source / rel
        if not full.is_symlink() and full.is_file() and is_pe(full):
            raise StageError(
                f"{pkg.id}: {full} is a Windows PE binary; Linux staging refuses it. "
                + ("Re-stage the platform-neutral package from a clean Linux checkout."
                   if pkg.neutral else f"Remove the Windows files from {source} and {_hint(pkg)}")
            )


def plan_linux(pkg: Package, sdk_root: Path) -> Plan:
    source = sdk_root / pkg.install_name
    if source.is_symlink():
        raise StageError(f"{pkg.id}: SDK install {source} is a symlink; {_hint(pkg)} to install a real prefix")
    if not source.is_dir():
        raise StageError(f"{pkg.id}: SDK install {source} not found; {_hint(pkg)}")
    receipt_path = source / BUILD_RECEIPT
    if receipt_path.is_symlink() or not receipt_path.is_file():
        raise StageError(f"{pkg.id}: {receipt_path} is missing, so the build is unverified; {_hint(pkg)}")
    raw = receipt_path.read_bytes()
    try:
        receipt = json.loads(raw)
    except ValueError as exc:
        raise StageError(f"{pkg.id}: {receipt_path} is not valid JSON ({exc}); {_hint(pkg)}") from exc
    if not isinstance(receipt, dict):
        raise StageError(f"{pkg.id}: {receipt_path} is not a JSON object; {_hint(pkg)}")
    if receipt.get("platform") != TARGET:
        raise StageError(
            f"{pkg.id}: {receipt_path} platform is {receipt.get('platform')!r}, not {TARGET!r}; "
            f"this is not a Linux build. {_hint(pkg)}"
        )
    if receipt.get("package") != pkg.id:
        raise StageError(f"{pkg.id}: {receipt_path} is for package {receipt.get('package')!r}; {_hint(pkg)}")
    if pkg.version and receipt.get("version") != pkg.version:
        raise StageError(
            f"{pkg.id}: {receipt_path} version {receipt.get('version')!r} != manifest {pkg.version!r}; {_hint(pkg)}"
        )
    entries = receipt.get("files")
    if not isinstance(entries, list) or not entries:
        raise StageError(f"{pkg.id}: {receipt_path} lists no files; {_hint(pkg)}")
    actual = _walk(source)
    actual.pop(BUILD_RECEIPT, None)
    listed = {}
    for entry in entries:
        rel = _safe_rel(f"{pkg.id}: receipt path", entry.get("path") if isinstance(entry, dict) else None)
        if PurePosixPath(rel).parts[:1] == (STAGE_MARKER,):
            raise StageError(
                f"{pkg.id}: receipt path {rel!r} collides with stage marker {STAGE_MARKER}; {_hint(pkg)}"
            )
        full = source / rel
        kind = entry.get("kind")
        if kind == "symlink":
            if not full.is_symlink() or os.readlink(full) != entry.get("target"):
                raise StageError(f"{pkg.id}: {full} does not match its receipt symlink; {_hint(pkg)}")
            _check_link_target(pkg, rel, entry["target"])
        elif kind == "file":
            if full.is_symlink() or not full.is_file():
                raise StageError(f"{pkg.id}: receipt file {full} is missing; {_hint(pkg)}")
            if "size" in entry and full.stat().st_size != entry["size"]:
                raise StageError(f"{pkg.id}: {full} size differs from its receipt; {_hint(pkg)}")
        else:
            raise StageError(f"{pkg.id}: receipt entry {rel} has unknown kind {kind!r}; {_hint(pkg)}")
        listed[rel] = entry
    extra = sorted(set(actual) - set(listed))
    if extra:
        raise StageError(f"{pkg.id}: {source} has files outside its receipt (e.g. {extra[0]}); {_hint(pkg)}")
    elf_entries = receipt.get("elf", {})
    if not isinstance(elf_entries, dict):
        raise StageError(f"{pkg.id}: {receipt_path} `elf` must be a JSON object; {_hint(pkg)}")
    for rel in elf_entries:
        try:
            rel = _safe_rel(f"{pkg.id}: receipt elf path", rel)
        except StageError as exc:
            raise StageError(f"{exc}; {_hint(pkg)}") from exc
        entry = listed.get(rel)
        if entry is None or entry.get("kind") != "file":
            raise StageError(
                f"{pkg.id}: {receipt_path} lists ELF {rel!r} which is not a listed file in `files`; {_hint(pkg)}"
            )
        full = source / rel
        try:
            with full.open("rb") as fh:
                magic = fh.read(4)
        except OSError as exc:
            raise StageError(f"{pkg.id}: cannot read ELF {full}: {exc}; {_hint(pkg)}") from exc
        if magic != ELF_MAGIC:
            raise StageError(f"{pkg.id}: {full} is listed as ELF but is not an ELF file; {_hint(pkg)}")
    _refuse_pe(pkg, source, listed)
    staged = tuple(listed.values()) + ({"path": BUILD_RECEIPT, "kind": "file"},)
    return Plan(pkg, source, hashlib.sha256(raw).hexdigest(), staged)


def plan_neutral(pkg: Package, neutral_root: Path) -> Plan:
    source = neutral_root / pkg.pkg_dir
    fix = _hint(pkg)
    if source.is_symlink() or not source.is_dir():
        raise StageError(f"{pkg.id}: platform-neutral package {source} not found; {fix}")
    receipt_path = source / NATIVE_RECEIPT
    if receipt_path.is_symlink() or not receipt_path.is_file():
        raise StageError(f"{pkg.id}: {receipt_path} is missing, so the package is unverified; {fix}")
    raw = receipt_path.read_bytes()
    try:
        receipt = json.loads(raw)
    except ValueError as exc:
        raise StageError(f"{pkg.id}: {receipt_path} is not valid JSON ({exc}); {fix}") from exc
    if not isinstance(receipt, dict) or receipt.get("id") != pkg.id:
        raise StageError(f"{pkg.id}: {receipt_path} does not describe package {pkg.id!r}; {fix}")
    if receipt.get("platform", "any") != "any":
        raise StageError(f"{pkg.id}: {receipt_path} platform is {receipt.get('platform')!r}, not 'any'; {fix}")
    actual = _walk(source)
    actual.pop(STAGE_MARKER, None)
    entries = []
    for rel, full in sorted(actual.items()):
        if full.is_symlink():
            target = os.readlink(full)
            _check_link_target(pkg, rel, target)
            entries.append({"path": rel, "kind": "symlink", "target": target})
        else:
            entries.append({"path": rel, "kind": "file", "size": full.stat().st_size})
    _refuse_pe(pkg, source, actual)
    return Plan(pkg, source, hashlib.sha256(raw).hexdigest(), tuple(entries))


def _marker_core(data: dict) -> dict:
    return {
        "package": data.get("package"),
        "platform": data.get("platform"),
        "source": data.get("source"),
        "receipt_sha256": data.get("receipt_sha256"),
    }


def _marker(plan: Plan) -> dict:
    files = [entry["path"] for entry in plan.entries]
    if plan.sdk:
        files.append(NATIVE_RECEIPT)
    return {
        "package": plan.package.id,
        "platform": "any" if plan.package.neutral else TARGET,
        "source": str(plan.source),
        "receipt_sha256": plan.receipt_sha256,
        "files": sorted(files),
    }


def _read_marker(dest: Path) -> dict | None:
    path = dest / STAGE_MARKER
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _matches(plan: Plan, dest: Path) -> bool:
    """True when dest was staged from this exact source and receipt and still holds every entry."""
    marker = _read_marker(dest)
    expected = _marker(plan)
    if marker is None or _marker_core(marker) != _marker_core(expected):
        return False
    if plan.sdk and not native_deps._receipt_matches(dest, plan.sdk):
        return False
    found = _walk(dest)
    found.pop(STAGE_MARKER, None)
    if set(found) != set(expected["files"]):
        return False
    for entry in plan.entries:
        full = dest / entry["path"]
        if entry["kind"] == "symlink":
            if not full.is_symlink() or os.readlink(full) != entry["target"]:
                return False
        else:
            src = (plan.source / entry["path"]).stat()
            if full.is_symlink() or not full.is_file() or full.stat().st_size != src.st_size:
                return False
    return True


def _write_marker(path: Path, data: dict) -> None:
    """Create staging metadata exclusively without following symlinks."""
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_BINARY", 0)
    )
    fd = os.open(path, flags, 0o644)
    try:
        with os.fdopen(fd, "wb") as fh:
            fd = -1
            fh.write((json.dumps(data, indent=2) + "\n").encode("utf-8"))
    finally:
        if fd >= 0:
            os.close(fd)


def _materialize(plan: Plan, tmp: Path) -> tuple[int, int]:
    """Build the package in tmp; return (hardlinked, copied) file counts."""
    linked = copied = 0
    tmp.mkdir()
    for entry in plan.entries:
        rel = entry["path"]
        dst = tmp / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if entry["kind"] == "symlink":
            os.symlink(entry["target"], dst)
            continue
        src = plan.source / rel
        try:
            os.link(src, dst, follow_symlinks=False)
            linked += 1
        except OSError as exc:
            if exc.errno not in (errno.EXDEV, errno.EPERM, errno.EMLINK, errno.ENOTSUP):
                raise
            shutil.copy2(src, dst, follow_symlinks=False)
            copied += 1
    _write_marker(tmp / STAGE_MARKER, _marker(plan))
    if plan.sdk:
        # Preserve the source hashes and account for both staging metadata files.
        hashes, modes, links = native_deps._verify_source_build_receipt(tmp, plan.sdk)
        hashes[BUILD_RECEIPT] = plan.receipt_sha256
        hashes[STAGE_MARKER] = hashlib.sha256((tmp / STAGE_MARKER).read_bytes()).hexdigest()
        for name in (BUILD_RECEIPT, STAGE_MARKER):
            modes[name] = native_deps._file_mode_str(tmp / name)
        native_deps._scan_tree_integrity(tmp, hashes, modes, links)
        receipt = native_deps._build_receipt(plan.sdk)
        receipt.update(files_sha256=hashes, files_mode=modes, symlinks=links)
        _write_marker(tmp / NATIVE_RECEIPT, receipt)
    return linked, copied


def _remove_path(path: Path) -> None:
    """Remove a file, symlink, or directory tree if present."""
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def _prev_staged_paths(dest: Path, marker: dict) -> set[str]:
    """Return paths previously staged into dest, from the stage marker or prior build-receipt.json."""
    recorded = marker.get("files")
    if isinstance(recorded, list) and all(isinstance(p, str) for p in recorded):
        return set(recorded)
    receipt_path = dest / BUILD_RECEIPT
    if receipt_path.is_symlink() or not receipt_path.is_file():
        return set()
    try:
        raw = receipt_path.read_bytes()
    except OSError:
        return set()
    if hashlib.sha256(raw).hexdigest() != marker.get("receipt_sha256"):
        return set()
    try:
        receipt = json.loads(raw)
    except ValueError:
        return set()
    if not isinstance(receipt, dict) or not isinstance(receipt.get("files"), list):
        return set()
    paths = {BUILD_RECEIPT}
    for entry in receipt["files"]:
        if isinstance(entry, dict) and isinstance(entry.get("path"), str):
            paths.add(entry["path"])
    return paths


def _extra_files(plan: Plan, dest: Path, marker: dict) -> list[str]:
    """Return files/symlinks in dest that belong to neither plan nor dest's prior staged files."""
    if not dest.is_dir():
        return []
    found = _walk(dest)
    found.pop(STAGE_MARKER, None)
    known = {entry["path"] for entry in plan.entries} | _prev_staged_paths(dest, marker)
    return sorted(set(found) - known)


def _format_extra(extra: list[str]) -> str:
    return ", ".join(extra[:3]) + (f" (+{len(extra) - 3} more)" if len(extra) > 3 else "")


def stage(plan: Plan, native_root: Path, *, replace: bool, dry_run: bool) -> str:
    dest = native_root / plan.package.pkg_dir
    if dest.is_symlink():
        raise StageError(
            f"{plan.package.id}: {dest} is a symlink; Forge rejects links that leave its root. "
            "Remove the link and rerun this tool."
        )
    if plan.source.resolve() == dest.resolve():
        flag = "--neutral-source" if plan.package.neutral else "--sdk-root"
        raise StageError(
            f"{plan.package.id}: source {plan.source} and destination {dest} are the same directory; "
            f"pass a different {flag} or target root"
        )
    exists = dest.exists()
    if exists and _matches(plan, dest):
        return f"{plan.package.id}: up to date at {dest}"
    marker = _read_marker(dest) if exists else None
    if exists and marker is None and not replace:
        raise StageError(
            f"{plan.package.id}: {dest} exists and was not staged by this tool (it may be a Windows build); "
            "move it aside or rerun with --replace"
        )
    extra = _extra_files(plan, dest, marker) if exists and marker is not None else []
    if extra and not replace:
        bridge_ids = ", ".join(BRIDGES)
        bridge_envs = " / ".join(spec.bridge_env_var for spec in BRIDGES.values())
        raise StageError(
            f"{plan.package.id}: {dest} has extra non-SDK file(s) ({_format_extra(extra)}); "
            "refusing to delete them. Move them aside or rerun with --replace to discard them. "
            f"Staging {bridge_ids} with --forge <checkout> builds bridges outside the SDK "
            f"automatically ({bridge_envs} select custom bridge directories)."
        )
    action = "replace" if exists else "stage"
    extra_note = ""
    if extra:
        verb = "would discard" if dry_run else "discarded"
        extra_note = f"; {verb} {len(extra)} extra non-SDK file(s): {_format_extra(extra)}"
    if dry_run:
        return (
            f"{plan.package.id}: would {action} {dest} from {plan.source} "
            f"({len(plan.entries)} entries){extra_note}"
        )
    native_root.mkdir(parents=True, exist_ok=True)
    tmp = native_root / f".{plan.package.pkg_dir}.staging-{os.getpid()}"
    old = native_root / f".{plan.package.pkg_dir}.old-{os.getpid()}"
    for leftover in (tmp, old):
        _remove_path(leftover)
    try:
        linked, copied = _materialize(plan, tmp)
        if exists:
            dest.rename(old)
        tmp.rename(dest)
    except BaseException:
        try:
            _remove_path(tmp)
        except OSError:
            pass
        if (old.is_symlink() or old.exists()) and not dest.exists():
            old.rename(dest)
        raise
    if exists:
        _remove_path(old)
    return (
        f"{plan.package.id}: {action}d {dest} from {plan.source} "
        f"({linked} hardlinked, {copied} copied){extra_note}"
    )


def plan_bridge_sdk(plan: Plan, manifest: native_deps.ManifestData) -> Plan:
    """Verify the installed SDK against the target checkout before issuing a native receipt."""
    pkg_id = plan.package.id
    sdk = next((p for p in manifest.packages if p.id == pkg_id), None)
    if not sdk or sdk.rel_dir != plan.package.rel_dir or sdk.version != plan.package.version:
        raise StageError(f"{pkg_id}: sync the Forge and Broadsword Linux native manifests")
    expected = native_deps._verify_source_build_receipt(plan.source, sdk)
    native_deps._scan_tree_integrity(plan.source, *expected, receipt_name=BUILD_RECEIPT)
    missing = native_deps.verify_staged_tree(plan.source, sdk)
    if missing:
        raise StageError(f"{pkg_id}: invalid SDK paths {missing}; {_hint(plan.package)}")
    return replace(plan, sdk=sdk)


plan_ocio_sdk = plan_bridge_sdk


def _compiler_identity(pkg_id: str = "opencolorio") -> bytes:
    # Match build_bridge.py's Unix compiler selection, including upgrades in place.
    cxx = os.environ.get("CXX") or shutil.which("c++")
    if not cxx:
        raise StageError(f"{pkg_id}: C++ compiler not found on PATH, set CXX")
    try:
        version = subprocess.check_output([cxx, "--version"], stderr=subprocess.STDOUT)
    except subprocess.CalledProcessError as exc:
        raise StageError(f"{pkg_id}: {cxx} --version failed with exit code {exc.returncode}") from exc
    return os.fsencode(cxx) + b"\0" + version


def _resolve_openusd_tbb_include_dir(staged_sdk: Path, sdk_root: Path | None) -> Path:
    marker = Path("tbb/enumerable_thread_specific.h")
    sdk_include = staged_sdk / "include"
    if (sdk_include / marker).is_file():
        return sdk_include.resolve()
    candidates = [staged_sdk.parent / "tools" / "include"]
    prefix_root = sdk_root.expanduser() if sdk_root is not None else default_sdk_root()
    candidates.append(prefix_root.resolve() / "tools" / "include")
    for cand in candidates:
        if (cand / marker).is_file():
            return cand.resolve()
    searched = ", ".join(str(c) for c in (sdk_include, *candidates))
    raise StageError(
        f"openusd-native: bundled oneTBB headers ({marker}) not found (searched: {searched}); "
        "refusing to build against system /usr/include/tbb"
    )


def stage_bridge(
    manifest: native_deps.ManifestData,
    sdk: native_deps.PackageSpec,
    *,
    dry_run: bool,
    sdk_root: Path | None = None,
) -> str:
    spec = BRIDGES.get(sdk.id)
    if spec is None:
        raise StageError(f"{sdk.id}: no Linux bridge specification defined")
    forge = manifest.root
    out = native_deps.bridge_output_dir(manifest, sdk.id)
    if out != forge / manifest.native_dir / native_deps.BRIDGES_SUBDIR / sdk.id:
        raise StageError(f"{sdk.id}: refusing redirected bridge output {out}")
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise StageError(f"{sdk.id}: invalid bridge output directory {out}")
    library = out / spec.library_name
    stamp = out / ".inputs.sha256"
    receipt = out / native_deps.BRIDGE_RECEIPT_NAME
    if out.exists():
        for path in out.iterdir():
            if (path not in (library, stamp, receipt) or path.is_symlink()
                    or not path.is_file() or path.stat().st_nlink > 1):
                raise StageError(f"{sdk.id}: move unexpected or linked bridge file aside: {path}")
    builder = forge / spec.builder_rel
    sources = (builder.read_bytes(), *(builder.with_name(name).read_bytes() for name in spec.source_names))
    if dry_run:
        return f"{sdk.id}: would verify or build and seal {library}"
    extra_stamp_parts: list[bytes] = []
    extra_env: list[str] = []
    if sdk.id == "openusd-native":
        tbb_include_dir = _resolve_openusd_tbb_include_dir(forge / sdk.rel_dir, sdk_root)
        extra_stamp_parts.append(b"tbb_include_dir=" + os.fsencode(tbb_include_dir))
        extra_stamp_parts.append(
            b"tbb_marker=" + (tbb_include_dir / "tbb" / "enumerable_thread_specific.h").read_bytes()
        )
        tools_receipt = tbb_include_dir.parent / BUILD_RECEIPT
        if tools_receipt.is_file():
            extra_stamp_parts.append(b"tools_receipt=" + tools_receipt.read_bytes())
        if sdk_root is not None:
            extra_env.append(f"BROADSWORD_SDK_PREFIX={sdk_root.expanduser().resolve()}")
    inputs = hashlib.sha256(
        b"\0".join((*sources, _compiler_identity(sdk.id), *extra_stamp_parts))
    ).hexdigest()
    if (library.is_file() and stamp.is_file() and stamp.read_bytes() == inputs.encode()
            and native_deps.verify_bridge_layer(manifest, sdk) == "staged"):
        return f"{sdk.id}: sealed bridge up to date at {library}"

    # Compile beside the destination so a compiler failure leaves the previous bridge intact.
    # Pin both paths even when the caller has overrides for another checkout.
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=spec.tmp_prefix) as tmp:
        command = [
            "env",
            f"{spec.sdk_env_var}={sdk.rel_dir}",
            *extra_env,
            sys.executable,
            "-I",
            "-B",
            str(builder),
            "--output-dir",
            str(Path(tmp).relative_to(forge)),
        ]
        result = bs_lock(spec.lock_label, command)
        if not result["ok"]:
            raise StageError(f"{sdk.id}: {result['summary']}; see {result['log_path']}")
        # If interrupted after replacement, the next run rebuilds unless both the
        # input stamp and the seal still match the installed library and SDK.
        (Path(tmp) / library.name).replace(library)
    stamp.write_text(inputs, encoding="ascii")
    native_deps.seal_bridge_layer(manifest, sdk)
    return f"{sdk.id}: built and sealed {library}"


stage_ocio_bridge = stage_bridge


def main(argv: list[str] | None = None) -> int:
    root = repo_root()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--forge", type=Path, help="Forge checkout to stage into (default: projects/forge)")
    where.add_argument("--native-root", type=Path, help="Stage SDKs only into this directory (no Forge bridge build)")
    parser.add_argument("--sdk-root", type=Path, default=None,
                        help="Linux SDK installs (default: $BROADSWORD_SDK_PREFIX or ~/.local/share/broadsword-sdk)")
    parser.add_argument("--neutral-source", type=Path, default=None,
                        help="Native root holding platform-neutral packages (default: main checkout shared/native)")
    parser.add_argument("--manifest", type=Path, default=root / "native" / "manifest.toml",
                        help="Native manifest providing the name mapping")
    parser.add_argument("--package", action="append", default=[], help="Only stage this package id (repeatable)")
    parser.add_argument("--replace", action="store_true", help="Replace package dirs not staged by this tool")
    parser.add_argument("--dry-run", action="store_true", help="Verify and report without writing anything")
    args = parser.parse_args(argv)

    neutral_root = (args.neutral_source or default_neutral_source(root)).expanduser()
    try:
        sdk_root = (args.sdk_root or default_sdk_root()).expanduser()
        packages = load_packages(args.manifest)
        if args.native_root is not None:
            forge = None
            native_root = args.native_root.expanduser()
            wanted_dirs = None
        else:
            forge = (args.forge or root / "projects" / "forge").expanduser()
            forge_toml = forge / "forge.toml"
            if not forge_toml.is_file():
                raise StageError(f"{forge_toml} not found; pass --forge <Forge checkout> or --native-root")
            native_root = forge / "shared" / "native"
            wanted_dirs = forge_rel_dirs(forge_toml)
            unknown = sorted(wanted_dirs - {p.rel_dir for p in packages})
            if unknown:
                raise StageError(
                    f"{forge_toml} expects {', '.join(unknown)} but {args.manifest} has no such package; "
                    "sync native/manifest.toml with Forge"
                )
    except StageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if wanted_dirs is not None:
        packages = [p for p in packages if p.rel_dir in wanted_dirs]
    if args.package:
        unknown = sorted(set(args.package) - {p.id for p in packages})
        if unknown:
            print(f"error: unknown package id(s): {', '.join(unknown)}", file=sys.stderr)
            return 2
        packages = [p for p in packages if p.id in args.package]

    failures = 0
    forge_manifest: native_deps.ManifestData | None = None
    for pkg in packages:
        try:
            plan = plan_neutral(pkg, neutral_root) if pkg.neutral else plan_linux(pkg, sdk_root)
            manifest = None
            if pkg.id in BRIDGES and forge is not None:
                if forge_manifest is None:
                    forge_manifest = native_deps.verify_manifest(forge, target_platform=TARGET)
                manifest = forge_manifest
                plan = plan_bridge_sdk(plan, manifest)
            print(stage(plan, native_root, replace=args.replace, dry_run=args.dry_run))
            if manifest and plan.sdk:
                print(stage_bridge(manifest, plan.sdk, dry_run=args.dry_run, sdk_root=sdk_root))
        except (StageError, native_deps.NativeDepsError) as exc:
            failures += 1
            print(f"error: {exc}", file=sys.stderr)
        except OSError as exc:
            failures += 1
            print(f"error: {pkg.id}: {exc}", file=sys.stderr)
    print(f"{len(packages) - failures} of {len(packages)} package(s) ok"
          + (" (dry run)" if args.dry_run else "") + f"; native root {native_root}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
