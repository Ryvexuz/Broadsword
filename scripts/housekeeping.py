#!/usr/bin/env python3
"""Broadsword Stage 0 Storage Audit & Automated Housekeeping.

Std-only utility providing:
1. `audit`: Measures BOTH logical size (`st_size`) and actual on-disk allocated
   size (`GetCompressedFileSizeW` on Windows; `st_blocks * 512` fallback on POSIX)
   across `build/`, `scratch/`, `shared/native/` (including duplicate DLL
   detection), `worktrees/`, `state/`, `projects/` (with stray `target/`
   detection), `.git/`, and `%USERPROFILE%/.cargo`.
2. `clean`: Fail-closed housekeeping (`--dry-run` default, `--apply` explicit)
   operating ONLY inside verified `scratch/` and reproducible stale `build/`
   cache paths while preserving `build/bin/`, `build/main.bins/`, `evidence/`,
   `projects/`, `state/`, `shared/native/`, `3d image test/`,
   `scratch/usd-oracle-venv`, symlinks/reparse points, and uncertain files.

Integration note:
This complements `crates/broadsword/src/cleanup.rs` (`broadsword cleanup` /
`broadsword watch`, which runs `cargo sweep --time 7` + raw scratch expiry +
50 MB log capping) without requiring recompilation of `build/bin/broadsword.exe`.
"""

from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
from itertools import chain
import ctypes
from ctypes import wintypes
from dataclasses import dataclass, asdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time
import tomllib
from collections import defaultdict


# ---------------------------------------------------------------------------
# Immutable safety allowlists / denylists
# ---------------------------------------------------------------------------

FILE_ATTRIBUTE_REPARSE_POINT = 0x400

PROTECTED_ROOT_NAMES = frozenset({
    ".git",
    ".github",
    ".cargo",
    ".claude",
    ".vscode",
    "projects",
    "evidence",
    "references",
    "3d image test",
    "state",
    "docs",
    "native",
    "shared",
    "crates",
    "scripts",
    "clients",
    "bench",
    "templates",
    "tools",
    "worktrees",
    "LL",
    "LRM",
    "LGRM",
    "publish",
    "broadsword.toml",
    "Cargo.toml",
    "Cargo.lock",
    "AGENTS.md",
    "ROADMAP.md",
    "DEVELOPMENT_PLAN.md",
    "STATUS.md",
    "LAB_LOG.md",
    "PROGRESS.md",
    "README.md",
    "THIRD_PARTY_NOTICES.md",
    "LICENSE.PENDING_USER_AUTH.md",
})

MIN_DISK_FLOOR_GB = 20.0

PROTECTED_BUILD_SUBDIRS = frozenset({"bin", "main.bins"})
PROTECTED_BUILD_ROOT_FILES = frozenset({
    ".gitkeep",
    "CACHEDIR.TAG",
    ".rustc_info.json",
    ".cargo-lock",
    ".cargo-build-lock",
    ".cargo-artifact-lock",
})

PROTECTED_SCRATCH_NAMES = frozenset({
    "usd-oracle-venv",
    "usd_oracle_eval.py",
    "mitsuba-venv",
    "tools",
    "broadsword_workloads_for_ll",
    "broadsword_workloads_for_ll.md",
    "references",
    "evidence",
    "3d image test",
    ".gitkeep",
})
_PROTECTED_SCRATCH_LOWER = frozenset(name.casefold() for name in PROTECTED_SCRATCH_NAMES)


def is_protected_scratch_name(name: str) -> bool:
    low = name.casefold()
    return low in _PROTECTED_SCRATCH_LOWER or (low.startswith("stage4_") and low.endswith(".md"))


def has_protected_scratch_part(rel: Path) -> bool:
    return any(is_protected_scratch_name(part) for part in rel.parts)

DISPOSABLE_SCRATCH_DIR_EXACT = frozenset({
    "logs",
    "traces",
    "auto-agent",
    "character_render",
    "verify-pack",
    "path-tracer",
    "openusd-eval",
    "drive",
})

DISPOSABLE_SCRATCH_DIR_PREFIXES = (
    "test-",
    "test_",
    "git-",
    "pg-",
    "sec-",
    "queue-",
    "child-",
    "slot-",
    "tools-",
    "cli-",
    "jobs-",
    "bisect-",
    "train-",
    "wt-",
    "recover-",
    "perfgate-",
    "donecheck-",
    "install-",
    "buildsrc-",
    "affected-",
    "flake-",
    "mcp-",
    "secrets-",
    "tasks-",
    "worktrees-",
    "text14-",
    "v2d-",
    "color-",
)

DISPOSABLE_SCRATCH_DIR_RE = re.compile(r"^node\d+-.*$")

DISPOSABLE_SCRATCH_ROOT_EXTS = frozenset({
    ".log",
    ".tmp",
    ".bak",
    ".pdb",
    ".ppm",
    ".stderr",
    ".stdout",
    ".part",
})

DISPOSABLE_SCRATCH_ROOT_RES = (
    re.compile(r"^(?:n\d+|t\d+|a\d+|final)-.*\.(?:txt|bin|gltf)$"),
    re.compile(r"^crop_.*\.png$"),
    re.compile(r"^ref_\d+p\.png$"),
)

# Inside verified reproducible build subtrees only these subdirs may be swept.
CLEANABLE_BUILD_SUBDIRS = frozenset({
    "debug",
    "release",
    "tmp",
    "miri",
    "flycheck0",
    "x86_64-pc-windows-msvc",
})


class SafetyError(ValueError):
    """Raised when a path fails traversal, symlink, or protected-path checks."""


# ---------------------------------------------------------------------------
# OS size measurement (logical + allocated)
# ---------------------------------------------------------------------------

if os.name == "nt":
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _GetCompressedFileSizeW = _kernel32.GetCompressedFileSizeW
    _GetCompressedFileSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    _GetCompressedFileSizeW.restype = wintypes.DWORD

    _CreateFileW = _kernel32.CreateFileW
    _CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    _CreateFileW.restype = wintypes.HANDLE

    class _FILE_STANDARD_INFO(ctypes.Structure):
        _fields_ = [
            ("AllocationSize", ctypes.c_int64),
            ("EndOfFile", ctypes.c_int64),
            ("NumberOfLinks", wintypes.DWORD),
            ("DeletePending", ctypes.c_ubyte),
            ("Directory", ctypes.c_ubyte),
        ]

    _GetFileInformationByHandleEx = _kernel32.GetFileInformationByHandleEx
    _GetFileInformationByHandleEx.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    _GetFileInformationByHandleEx.restype = wintypes.BOOL
    _CloseHandle = _kernel32.CloseHandle
    _CloseHandle.argtypes = [wintypes.HANDLE]
    _CloseHandle.restype = wintypes.BOOL
    _INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
else:
    _GetCompressedFileSizeW = None
    _CreateFileW = None


def allocated_file_size(path: Path, stat_result: os.stat_result) -> int:
    """Return actual on-disk allocated bytes (NTFS AllocationSize/compressed, or POSIX blocks)."""
    if os.name == "nt" and _CreateFileW is not None:
        # FILE_SHARE_READ|WRITE|DELETE = 7, OPEN_EXISTING = 3, FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
        handle = _CreateFileW(str(path), 0, 7, None, 3, 0x02000000, None)
        if handle and handle != _INVALID_HANDLE_VALUE:
            try:
                info = _FILE_STANDARD_INFO()
                if _GetFileInformationByHandleEx(handle, 1, ctypes.byref(info), ctypes.sizeof(info)):
                    alloc = int(info.AllocationSize)
                    # Check sparse/NTFS-compressed files whose physical storage is smaller than AllocationSize
                    if _GetCompressedFileSizeW is not None and alloc > stat_result.st_size:
                        high = wintypes.DWORD(0)
                        ctypes.set_last_error(0)
                        low = _GetCompressedFileSizeW(str(path), ctypes.byref(high))
                        if not (low == 0xFFFFFFFF and ctypes.get_last_error() != 0):
                            comp = (high.value << 32) | low
                            if comp < stat_result.st_size:
                                return comp
                    return alloc
            finally:
                _CloseHandle(handle)
    if _GetCompressedFileSizeW is not None:
        high = wintypes.DWORD(0)
        ctypes.set_last_error(0)
        low = _GetCompressedFileSizeW(str(path), ctypes.byref(high))
        if low == 0xFFFFFFFF and ctypes.get_last_error() != 0:
            return stat_result.st_size
        return (high.value << 32) | low
    blocks = getattr(stat_result, "st_blocks", None)
    if blocks is not None:
        return int(blocks) * 512
    return stat_result.st_size


def is_link_or_reparse(path: Path, st: os.stat_result | None = None) -> bool:
    """Return True if path is a symlink or Windows reparse point/junction."""
    try:
        if st is None:
            st = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & FILE_ATTRIBUTE_REPARSE_POINT)


def validated_root(root: Path) -> Path:
    """Resolve and validate the workspace root."""
    p = Path(root)
    if is_link_or_reparse(p):
        raise SafetyError(f"root cannot be a symlink/reparse point: {p}")
    resolved = p.resolve(strict=True)
    if not resolved.is_dir():
        raise SafetyError(f"root is not a directory: {resolved}")
    return resolved


def validate_clean_path(
    root: Path,
    candidate: Path,
    allowed_bases: tuple[Path, ...],
    protected_paths: tuple[Path, ...] = (),
) -> Path:
    """Fail-closed validation for any deletion candidate or path argument.

    Refuses:
    - control chars / NUL / '..' components
    - symlinks or Windows reparse points on candidate or any ancestor up to root
    - protected root entries, build/bin, build/main.bins, protected scratch names
    - any path outside or equal to `allowed_bases`
    """
    raw = str(candidate)
    if not raw or "\0" in raw or any(ord(c) < 32 for c in raw):
        raise SafetyError(f"invalid control characters in path: {raw!r}")
    if ".." in Path(raw).parts:
        raise SafetyError(f"path traversal '..' rejected: {raw}")

    root_resolved = root.resolve(strict=True)
    # Build normalized path without resolving symlinks first so symlink check runs.
    joined = candidate if candidate.is_absolute() else (root_resolved / candidate)
    norm = Path(os.path.normpath(str(joined)))

    try:
        rel_root = norm.relative_to(root_resolved)
    except ValueError as exc:
        raise SafetyError(f"path escapes root: {candidate}") from exc

    if not rel_root.parts:
        raise SafetyError("cannot operate on root itself")

    # Check every existing ancestor from norm up to root for symlinks/reparse points.
    cur = norm
    while True:
        if cur == root_resolved:
            break
        if is_link_or_reparse(cur):
            raise SafetyError(f"symlink/reparse point rejected: {cur}")
        if cur.parent == cur:
            break
        cur = cur.parent

    top = rel_root.parts[0]
    if top in PROTECTED_ROOT_NAMES:
        raise SafetyError(f"protected root path refused: {rel_root}")

    if top == "build" and len(rel_root.parts) >= 2:
        if rel_root.parts[1] in PROTECTED_BUILD_SUBDIRS:
            raise SafetyError(f"protected build subdir refused: {rel_root}")
        if len(rel_root.parts) == 2 and rel_root.parts[1] in PROTECTED_BUILD_ROOT_FILES:
            raise SafetyError(f"protected build metadata refused: {rel_root}")

    if top == "scratch" and len(rel_root.parts) >= 2:
        if has_protected_scratch_part(Path(*rel_root.parts[1:])) or rel_root.name == ".gitkeep":
            raise SafetyError(f"protected scratch entry refused: {rel_root}")

    for prot in protected_paths:
        prot_norm = Path(os.path.normpath(str(prot if prot.is_absolute() else (root_resolved / prot))))
        if norm == prot_norm or norm.is_relative_to(prot_norm):
            raise SafetyError(f"configured protected path refused: {rel_root}")

    # Must lie strictly inside one of allowed_bases.
    allowed_resolved = [b.resolve() for b in allowed_bases]
    matched = False
    for base in allowed_resolved:
        if norm == base:
            raise SafetyError(f"cannot delete base directory itself: {norm}")
        if norm.is_relative_to(base):
            matched = True
            break
    if not matched:
        raise SafetyError(f"path outside allowed cleanup bases: {norm}")

    return norm


# ---------------------------------------------------------------------------
# Config reading
# ---------------------------------------------------------------------------

@dataclass
class ConfigValues:
    disk_floor_gb: float = MIN_DISK_FLOOR_GB
    scratch_max_age_hours: float = 24.0
    sweep_older_than_days: float = 7.0
    scratch_dir: str = "scratch"
    build_dir: str = "build"
    install_dir: str = "build/bin"
    projects_dir: str = "projects"
    state_dir: str = "state"
    worktrees_dir: str = "worktrees"
    native_dir: str = "shared/native"


def load_config(root: Path) -> ConfigValues:
    cfg = ConfigValues()
    toml_path = root / "broadsword.toml"
    if not toml_path.is_file() or is_link_or_reparse(toml_path):
        return cfg
    with toml_path.open("rb") as f:
        data = tomllib.load(f)
    if isinstance(data.get("disk_floor_gb"), (int, float)):
        cfg.disk_floor_gb = float(data["disk_floor_gb"])
    if cfg.disk_floor_gb < MIN_DISK_FLOOR_GB:
        raise SafetyError(
            f"disk_floor_gb ({cfg.disk_floor_gb}) in broadsword.toml cannot be below mandatory floor {MIN_DISK_FLOOR_GB:.0f} GB"
        )
    if isinstance(data.get("scratch_max_age_hours"), (int, float)):
        cfg.scratch_max_age_hours = float(data["scratch_max_age_hours"])
    if isinstance(data.get("sweep_older_than_days"), (int, float)):
        cfg.sweep_older_than_days = float(data["sweep_older_than_days"])
    for attr in ("scratch_dir", "build_dir", "install_dir", "projects_dir", "state_dir", "worktrees_dir", "native_dir"):
        val = data.get(attr)
        if isinstance(val, str) and val:
            p = Path(val)
            if p.anchor or not p.parts or ".." in p.parts or any(ord(c) < 32 for c in val):
                raise SafetyError(f"unsafe relative path in broadsword.toml {attr}={val!r}")
            setattr(cfg, attr, val)
    return cfg


# ---------------------------------------------------------------------------
# Tree scanning & Audit
# ---------------------------------------------------------------------------

@dataclass
class SizeStats:
    files: int = 0
    logical_bytes: int = 0
    allocated_bytes: int = 0
    symlinks_skipped: int = 0

    def add(self, logical: int, allocated: int) -> None:
        self.files += 1
        self.logical_bytes += logical
        self.allocated_bytes += allocated

    def merge(self, other: "SizeStats") -> None:
        self.files += other.files
        self.logical_bytes += other.logical_bytes
        self.allocated_bytes += other.allocated_bytes
        self.symlinks_skipped += other.symlinks_skipped


def scan_tree(path: Path) -> SizeStats:
    """Measure files, logical bytes, and allocated bytes without following links."""
    stats = SizeStats()
    if not path.exists() or is_link_or_reparse(path):
        if is_link_or_reparse(path):
            stats.symlinks_skipped += 1
        return stats
    if path.is_file():
        st = path.lstat()
        stats.add(st.st_size, allocated_file_size(path, st))
        return stats

    stack = [path]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    p = Path(entry.path)
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if is_link_or_reparse(p, st):
                        stats.symlinks_skipped += 1
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        stack.append(p)
                    elif stat.S_ISREG(st.st_mode):
                        stats.add(st.st_size, allocated_file_size(p, st))
        except OSError:
            continue
    return stats


def classify_scratch_entry(scratch_root: Path, rel_path: Path) -> str:
    """Classify a scratch-relative path into a known category or 'uncertain'."""
    parts = rel_path.parts
    if not parts:
        return "uncertain"
    top = parts[0]
    if has_protected_scratch_part(rel_path) or rel_path.name == ".gitkeep":
        return "protected"
    if len(parts) == 1:
        # Top-level file directly inside scratch/
        ext = rel_path.suffix.lower()
        if ext in DISPOSABLE_SCRATCH_ROOT_EXTS:
            if ext == ".log":
                return "logs"
            return "captured_outputs" if ext == ".ppm" else "temp_artifacts"
        for rx in DISPOSABLE_SCRATCH_ROOT_RES:
            if rx.match(top):
                return "captured_outputs"
        return "uncertain"

    # Inside a subdirectory under scratch/
    if top == "character_render":
        return "character_render"
    if top == "logs":
        return "logs"
    if top == "traces" or top == "auto-agent" or top == "drive":
        return "temp_artifacts"
    if top in DISPOSABLE_SCRATCH_DIR_EXACT:
        return "temp_artifacts"
    if top.startswith("test-bins-"):
        return "test_binary_copies"
    if top.startswith(DISPOSABLE_SCRATCH_DIR_PREFIXES) or DISPOSABLE_SCRATCH_DIR_RE.match(top):
        return "test_binary_copies"
    return "uncertain"


def audit_build(build_dir: Path) -> dict:
    total = scan_tree(build_dir)
    sub_keys = {
        "debug": scan_tree(build_dir / "debug"),
        "release": scan_tree(build_dir / "release"),
        "incremental": SizeStats(),
        "deps": SizeStats(),
        "build_cache": SizeStats(),
        "examples": SizeStats(),
        "pdb": SizeStats(),
        "bin": scan_tree(build_dir / "bin"),
        "main_bins": scan_tree(build_dir / "main.bins"),
        "tmp": scan_tree(build_dir / "tmp"),
        "miri": scan_tree(build_dir / "miri"),
        "flycheck0": scan_tree(build_dir / "flycheck0"),
    }
    unit_hash_dirs = 0
    top_crates: list[dict] = []
    for prof in ("debug", "release"):
        pdir = build_dir / prof
        sub_keys["incremental"].merge(scan_tree(pdir / "incremental"))
        sub_keys["deps"].merge(scan_tree(pdir / "deps"))
        sub_keys["build_cache"].merge(scan_tree(pdir / "build"))
        sub_keys["examples"].merge(scan_tree(pdir / "examples"))
        broot = pdir / "build"
        if broot.is_dir() and not is_link_or_reparse(broot):
            try:
                for crate_dir in broot.iterdir():
                    if not crate_dir.is_dir() or is_link_or_reparse(crate_dir):
                        continue
                    c_stats = scan_tree(crate_dir)
                    hashes = 0
                    try:
                        for sub in crate_dir.iterdir():
                            if sub.is_dir() and not is_link_or_reparse(sub) and (
                                (sub / "fingerprint").is_dir() or (sub / "out").is_dir()
                            ):
                                hashes += 1
                    except OSError:
                        pass
                    unit_hash_dirs += hashes
                    if hashes > 0:
                        top_crates.append({
                            "profile": prof,
                            "crate": crate_dir.name,
                            "hash_dirs": hashes,
                            "logical_bytes": c_stats.logical_bytes,
                            "allocated_bytes": c_stats.allocated_bytes,
                        })
            except OSError:
                pass

    top_crates.sort(key=lambda x: x["logical_bytes"], reverse=True)
    layout = "build-dir-unit-cache" if (unit_hash_dirs > 0 and sub_keys["deps"].files == 0) else "legacy-deps"

    if build_dir.exists() and not is_link_or_reparse(build_dir):
        for dp, dns, fns in os.walk(build_dir, followlinks=False):
            dns[:] = [d for d in dns if not is_link_or_reparse(Path(dp) / d)]
            for fn in fns:
                if fn.lower().endswith(".pdb"):
                    fp = Path(dp) / fn
                    try:
                        st = fp.lstat()
                    except OSError:
                        continue
                    if not is_link_or_reparse(fp, st):
                        sub_keys["pdb"].add(st.st_size, allocated_file_size(fp, st))

    return {
        "total": asdict(total),
        "layout": layout,
        "unit_hash_dirs": unit_hash_dirs,
        "top_crates": top_crates[:10],
        "breakdown": {k: asdict(v) for k, v in sub_keys.items()},
    }


def audit_scratch(scratch_dir: Path) -> dict:
    total = SizeStats()
    categories: dict[str, SizeStats] = defaultdict(SizeStats)
    if scratch_dir.exists() and not is_link_or_reparse(scratch_dir):
        stack = [scratch_dir]
        while stack:
            cur = stack.pop()
            try:
                with os.scandir(cur) as it:
                    for entry in it:
                        p = Path(entry.path)
                        try:
                            st = entry.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        if is_link_or_reparse(p, st):
                            total.symlinks_skipped += 1
                            continue
                        if stat.S_ISDIR(st.st_mode):
                            stack.append(p)
                        elif stat.S_ISREG(st.st_mode):
                            rel = p.relative_to(scratch_dir)
                            cat = classify_scratch_entry(scratch_dir, rel)
                            al = allocated_file_size(p, st)
                            total.add(st.st_size, al)
                            categories[cat].add(st.st_size, al)
            except OSError:
                continue
    return {
        "total": asdict(total),
        "categories": {k: asdict(v) for k, v in sorted(categories.items())},
    }


def audit_native(native_dir: Path) -> dict:
    total = SizeStats()
    bundles: dict[str, dict] = {}
    dll_map: dict[str, list[dict]] = defaultdict(list)

    if native_dir.exists() and not is_link_or_reparse(native_dir):
        for entry in sorted(native_dir.iterdir(), key=lambda p: p.name):
            if is_link_or_reparse(entry):
                total.symlinks_skipped += 1
                continue
            if entry.is_dir():
                b_stats = SizeStats()
                for dp, dns, fns in os.walk(entry, followlinks=False):
                    dns[:] = [d for d in dns if not is_link_or_reparse(Path(dp) / d)]
                    for fn in fns:
                        fp = Path(dp) / fn
                        try:
                            st = fp.lstat()
                        except OSError:
                            continue
                        if is_link_or_reparse(fp, st):
                            b_stats.symlinks_skipped += 1
                            continue
                        al = allocated_file_size(fp, st)
                        b_stats.add(st.st_size, al)
                        if fn.lower().endswith(".dll"):
                            sha = hashlib.sha256(fp.read_bytes()).hexdigest()[:16]
                            dll_map[fn.lower()].append({
                                "bundle": entry.name,
                                "relative_path": str(fp.relative_to(native_dir)).replace("\\", "/"),
                                "logical_bytes": st.st_size,
                                "allocated_bytes": al,
                                "sha256_prefix": sha,
                            })
                bundles[entry.name] = asdict(b_stats)
                total.merge(b_stats)

    duplicates = {}
    cross_excess_l = 0
    cross_excess_a = 0
    for dll_name, occ in sorted(dll_map.items()):
        if len(occ) > 1:
            unique_bundles = {o["bundle"] for o in occ}
            unique_hashes = {o["sha256_prefix"] for o in occ}
            duplicates[dll_name] = {
                "count": len(occ),
                "cross_bundle": len(unique_bundles) > 1,
                "same_sha256": len(unique_hashes) == 1,
                "copies": occ,
            }
            if len(unique_bundles) > 1:
                cross_excess_l += sum(o["logical_bytes"] for o in occ[1:])
                cross_excess_a += sum(o["allocated_bytes"] for o in occ[1:])

    return {
        "total": asdict(total),
        "bundles": bundles,
        "duplicate_dlls": duplicates,
        "cross_bundle_excess_logical_bytes": cross_excess_l,
        "cross_bundle_excess_allocated_bytes": cross_excess_a,
    }


def detect_stray_targets(root: Path, subdirs: tuple[str, ...]) -> list[dict]:
    """Detect any `target/` directories under projects/ or worktrees/."""
    found = []
    for sub in subdirs:
        base = root / sub
        if not base.exists() or is_link_or_reparse(base):
            continue
        for dp, dns, _ in os.walk(base, followlinks=False):
            dns[:] = [d for d in dns if d != ".git" and not is_link_or_reparse(Path(dp) / d)]
            if "target" in dns:
                tpath = Path(dp) / "target"
                stats = scan_tree(tpath)
                found.append({
                    "path": str(tpath.relative_to(root)).replace("\\", "/"),
                    **asdict(stats),
                })
                dns.remove("target")
    return found


def audit_git(git_dir: Path) -> dict:
    total = scan_tree(git_dir)
    pack = scan_tree(git_dir / "objects" / "pack")
    objects = scan_tree(git_dir / "objects")
    loose_logical = max(0, objects.logical_bytes - pack.logical_bytes)
    loose_alloc = max(0, objects.allocated_bytes - pack.allocated_bytes)
    return {
        "total": asdict(total),
        "pack": asdict(pack),
        "loose_objects_logical_bytes": loose_logical,
        "loose_objects_allocated_bytes": loose_alloc,
    }


def audit_cargo_home(cargo_home: Path | None = None) -> dict:
    ch = cargo_home if cargo_home is not None else (Path.home() / ".cargo")
    total = scan_tree(ch)
    return {
        "path": str(ch),
        "total": asdict(total),
        "registry": asdict(scan_tree(ch / "registry")),
        "git": asdict(scan_tree(ch / "git")),
        "bin": asdict(scan_tree(ch / "bin")),
    }


def run_audit(root: Path, *, cargo_home: Path | None = None) -> dict:
    root = validated_root(root)
    cfg = load_config(root)
    du = shutil.disk_usage(root)
    free_gib = du.free / (1024 ** 3)
    return {
        "root": str(root),
        "disk": {
            "total_bytes": du.total,
            "used_bytes": du.used,
            "free_bytes": du.free,
            "free_gib": round(free_gib, 3),
            "free_gb_decimal": round(du.free / 1_000_000_000, 3),
            "disk_floor_gb": cfg.disk_floor_gb,
            "below_floor": free_gib < cfg.disk_floor_gb,
        },
        "build": audit_build(root / cfg.build_dir),
        "scratch": audit_scratch(root / cfg.scratch_dir),
        "shared_native": audit_native(root / cfg.native_dir),
        "worktrees": asdict(scan_tree(root / cfg.worktrees_dir)),
        "state": asdict(scan_tree(root / cfg.state_dir)),
        "projects": asdict(scan_tree(root / cfg.projects_dir)),
        "stray_targets": detect_stray_targets(root, (cfg.projects_dir, cfg.worktrees_dir)),
        "git": audit_git(root / ".git"),
        "cargo_cache": audit_cargo_home(cargo_home),
        "cargo_sweep": cargo_sweep_info(),
    }


_MAXSIZE_RE = re.compile(r"^\d+(?:\.\d+)?(?:[KMG]?B)?$", re.IGNORECASE)


def find_cargo_sweep(cargo_sweep_bin: Path | None = None) -> Path | None:
    """Locate cargo-sweep safely without following symlinks/reparse points."""
    candidates: list[Path] = []
    if cargo_sweep_bin is not None:
        candidates.append(Path(cargo_sweep_bin))
    else:
        which = shutil.which("cargo-sweep")
        if which:
            candidates.append(Path(which))
        cargo_home = Path(os.environ.get("CARGO_HOME") or (Path.home() / ".cargo"))
        exe_name = "cargo-sweep.exe" if os.name == "nt" else "cargo-sweep"
        candidates.append(cargo_home / "bin" / exe_name)

    for cand in candidates:
        if is_link_or_reparse(cand):
            raise SafetyError(f"cargo-sweep binary cannot be a symlink/reparse point: {cand}")
        if cand.is_file():
            return cand
    return None


def cargo_sweep_info(cargo_sweep_bin: Path | None = None) -> dict:
    """Return read-only cargo-sweep availability and version metadata."""
    try:
        exe = find_cargo_sweep(cargo_sweep_bin)
    except SafetyError as exc:
        return {"available": False, "path": None, "version": None, "error": str(exc)}
    if exe is None:
        return {"available": False, "path": None, "version": None}
    version = None
    try:
        proc = subprocess.run(
            [str(exe), "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode == 0:
            version = proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return {"available": True, "path": str(exe), "version": version}


def _validate_manifest_dir(root: Path, candidate: Path) -> Path:
    raw = str(candidate)
    if not raw or "\0" in raw or any(ord(c) < 32 for c in raw):
        raise SafetyError(f"invalid control characters in manifest path: {raw!r}")
    if ".." in Path(raw).parts:
        raise SafetyError(f"path traversal '..' rejected in manifest path: {raw}")
    root_resolved = root.resolve(strict=True)
    joined = candidate if candidate.is_absolute() else (root_resolved / candidate)
    norm = Path(os.path.normpath(str(joined)))
    try:
        norm.relative_to(root_resolved)
    except ValueError as exc:
        raise SafetyError(f"manifest path escapes root: {candidate}") from exc
    cur = norm
    while True:
        if cur == root_resolved:
            break
        if is_link_or_reparse(cur):
            raise SafetyError(f"symlink/reparse point rejected in manifest path: {cur}")
        if cur.parent == cur:
            break
        cur = cur.parent
    if not (norm / "Cargo.toml").is_file() or is_link_or_reparse(norm / "Cargo.toml"):
        raise SafetyError(f"manifest directory lacks regular Cargo.toml: {norm}")
    return norm


def run_cargo_sweep(
    root: Path,
    *,
    apply: bool = False,
    older_than_days: float | None = None,
    max_size: str | None = None,
    manifests: list[Path] | None = None,
    cargo_sweep_bin: Path | None = None,
) -> dict:
    """Run cargo-sweep fail-closed against verified workspace manifests (--dry-run default)."""
    supplied_root = root.absolute()
    root = validated_root(root)
    cfg = load_config(root)
    days = cfg.sweep_older_than_days if older_than_days is None else float(older_than_days)
    if not math.isfinite(days) or days < 0:
        raise ValueError(f"older_than_days must be finite and >= 0, got {days!r}")
    if max_size is not None and not _MAXSIZE_RE.match(max_size.strip()):
        raise ValueError(f"invalid --maxsize format: {max_size!r}")

    build_dir = Path(os.path.normpath(str(root / cfg.build_dir)))
    try:
        build_dir.relative_to(root)
    except ValueError as exc:
        raise SafetyError(f"build_dir escapes root: {build_dir}") from exc
    if is_link_or_reparse(build_dir):
        raise SafetyError(f"build_dir cannot be a symlink/reparse point: {build_dir}")

    if manifests is None:
        manifest_dirs: list[Path] = []
        for cand in (root, root / cfg.projects_dir / "forge"):
            if (cand / "Cargo.toml").is_file() and not is_link_or_reparse(cand):
                manifest_dirs.append(_validate_manifest_dir(root, cand))
    else:
        manifest_dirs = []
        for manifest in manifests:
            # Windows may expand an 8.3 root (e.g. RUNNER~1) during validation.
            # Rebase only that prefix, leaving traversal and links visible to the validator.
            if manifest.is_relative_to(supplied_root):
                manifest = manifest.relative_to(supplied_root)
            manifest_dirs.append(_validate_manifest_dir(root, manifest))

    exe = find_cargo_sweep(cargo_sweep_bin)
    mode = "apply" if apply else "dry-run"
    if exe is None:
        return {
            "available": False,
            "mode": mode,
            "applied": False,
            "older_than_days": days,
            "max_size": max_size,
            "build_dir": str(build_dir),
            "manifests": [str(m) for m in manifest_dirs],
            "runs": [],
            "errors": ["cargo-sweep binary not found"],
        }
    if not manifest_dirs:
        return {
            "available": True,
            "path": str(exe),
            "mode": mode,
            "applied": False,
            "older_than_days": days,
            "max_size": max_size,
            "build_dir": str(build_dir),
            "manifests": [],
            "runs": [],
            "errors": ["no Cargo.toml manifest directories found under root"],
        }

    # Note Cargo 1.100+ unit-dir build layout vs legacy .fingerprint/deps layout expected by cargo-sweep 0.8.
    build_info = audit_build(build_dir)
    layout = build_info.get("layout", "legacy-deps")

    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(build_dir)

    runs: list[dict] = []
    errors: list[str] = []
    # cargo-sweep only supports integer days for --time; clamp sub-day positive values cleanly.
    days_int = int(days) if days >= 1 or days == 0 else 1

    with _build_cleanup_lock(root, cfg, apply) as busy:
        if busy:
            errors.append(f"cargo-sweep skipped, build lock unavailable: {busy}")
        else:
            for mdir in manifest_dirs:
                cmd = [str(exe), "sweep"]
                if not apply:
                    cmd.append("--dry-run")
                if max_size is not None:
                    cmd.extend(["--maxsize", max_size.strip()])
                else:
                    cmd.extend(["--time", str(days_int)])
                cmd.append(str(mdir))
                proc = subprocess.run(
                    cmd,
                    cwd=str(root),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                )
                run_rec = {
                    "manifest": str(mdir),
                    "command": cmd,
                    "returncode": proc.returncode,
                    "stdout": proc.stdout.strip(),
                    "stderr": proc.stderr.strip(),
                }
                runs.append(run_rec)
                if proc.returncode != 0:
                    errors.append(f"cargo-sweep exited {proc.returncode} for {mdir}: {proc.stderr.strip() or proc.stdout.strip()}")

    layout_note = None
    if layout == "build-dir-unit-cache":
        layout_note = (
            "build/ uses Cargo per-unit layout (<profile>/build/<crate>/<hash>/{fingerprint,out} with 0 files in <profile>/deps); "
            "cargo-sweep 0.8.x only sweeps legacy <profile>/{.fingerprint,deps}, so use --include-reproducible-build to prune stale unit caches."
        )

    return {
        "available": True,
        "path": str(exe),
        "mode": mode,
        "applied": bool(apply and not errors),
        "older_than_days": days_int,
        "max_size": max_size,
        "build_dir": str(build_dir),
        "build_layout": layout,
        "layout_note": layout_note,
        "manifests": [str(m) for m in manifest_dirs],
        "runs": runs,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Cleanup selection & execution
# ---------------------------------------------------------------------------

def _is_preserved(rel_from_area: Path, area_name: str, preserve_set: set[str]) -> bool:
    if not preserve_set:
        return False
    norm_rel = str(rel_from_area).replace("\\", "/")
    full_rel = f"{area_name}/{norm_rel}"
    if norm_rel in preserve_set or full_rel in preserve_set:
        return True
    for part in rel_from_area.parts:
        if part in preserve_set:
            return True
    return False


def _keep_build_entry(rel: Path, cfg: ConfigValues, preserve_set: set[str]) -> bool:
    return (is_protected_scratch_name(rel.name)
            or (Path(cfg.build_dir) / rel).is_relative_to(cfg.install_dir)
            or _is_preserved(rel, cfg.build_dir, preserve_set))


def collect_cleanup_candidates(
    root: Path,
    cfg: ConfigValues,
    *,
    now: float | None = None,
    max_scratch_age_hours: float,
    max_build_age_days: float,
    include_reproducible_build: bool,
    preserve: list[str] | None = None,
) -> dict:
    """Identify verified disposable candidates without mutating the filesystem."""
    now_ts = time.time() if now is None else now
    preserve_set = {p.replace("\\", "/").strip("/") for p in (preserve or []) if p.strip()}

    scratch_dir = root / cfg.scratch_dir
    build_dir = root / cfg.build_dir
    allowed_bases: list[Path] = []
    if scratch_dir.exists() and not is_link_or_reparse(scratch_dir):
        allowed_bases.append(scratch_dir)
    if include_reproducible_build and build_dir.exists() and not is_link_or_reparse(build_dir):
        allowed_bases.append(build_dir)
    allowed_tuple = tuple(allowed_bases)

    candidates: list[dict] = []
    preserved_uncertain = SizeStats()
    preserved_protected = SizeStats()
    symlinks_skipped = 0

    scratch_cutoff = now_ts - max_scratch_age_hours * 3600.0
    build_cutoff = now_ts - max_build_age_days * 86400.0

    # 1. Scratch candidates
    if scratch_dir.exists() and not is_link_or_reparse(scratch_dir):
        for dp, dns, fns in os.walk(scratch_dir, followlinks=False):
            dp_path = Path(dp)
            kept_dns = []
            for d in dns:
                sub = dp_path / d
                if is_link_or_reparse(sub):
                    symlinks_skipped += 1
                    continue
                rel_dir = sub.relative_to(scratch_dir)
                if is_protected_scratch_name(d) or _is_preserved(rel_dir, cfg.scratch_dir, preserve_set):
                    preserved_protected.merge(scan_tree(sub))
                    continue
                kept_dns.append(d)
            dns[:] = kept_dns

            for fn in fns:
                fp = dp_path / fn
                try:
                    st = fp.lstat()
                except OSError:
                    continue
                if is_link_or_reparse(fp, st):
                    symlinks_skipped += 1
                    continue
                rel = fp.relative_to(scratch_dir)
                if _is_preserved(rel, cfg.scratch_dir, preserve_set):
                    preserved_protected.add(st.st_size, allocated_file_size(fp, st))
                    continue
                cat = classify_scratch_entry(scratch_dir, rel)
                al = allocated_file_size(fp, st)
                if cat == "protected":
                    preserved_protected.add(st.st_size, al)
                    continue
                if cat == "uncertain":
                    preserved_uncertain.add(st.st_size, al)
                    continue
                if st.st_mtime < scratch_cutoff:
                    validate_clean_path(root, fp, allowed_tuple)
                    candidates.append({
                        "path": str(fp),
                        "rel": str(fp.relative_to(root)).replace("\\", "/"),
                        "area": "scratch",
                        "category": cat,
                        "logical_bytes": st.st_size,
                        "allocated_bytes": al,
                    })

    # 2. Reproducible stale build cache candidates (only when opted in)
    if include_reproducible_build and build_dir.exists() and not is_link_or_reparse(build_dir):
        for entry in sorted(build_dir.iterdir(), key=lambda p: p.name):
            if is_link_or_reparse(entry):
                symlinks_skipped += 1
                continue
            if entry.is_file():
                # Never touch build root files (.gitkeep, CACHEDIR.TAG, .rustc_info.json, locks)
                continue
            if entry.name in PROTECTED_BUILD_SUBDIRS or entry.name not in CLEANABLE_BUILD_SUBDIRS:
                continue
            if _is_preserved(Path(entry.name), cfg.build_dir, preserve_set):
                continue

            cutoff = scratch_cutoff if entry.name == "tmp" else build_cutoff
            for dp, dns, fns in os.walk(entry, followlinks=False):
                dp_path = Path(dp)
                kept_dns = []
                for d in dns:
                    sub = dp_path / d
                    if is_link_or_reparse(sub):
                        symlinks_skipped += 1
                        continue
                    rel_sub = sub.relative_to(build_dir)
                    if _keep_build_entry(rel_sub, cfg, preserve_set):
                        continue
                    kept_dns.append(d)
                dns[:] = kept_dns

                for fn in fns:
                    fp = dp_path / fn
                    try:
                        st = fp.lstat()
                    except OSError:
                        continue
                    if is_link_or_reparse(fp, st):
                        symlinks_skipped += 1
                        continue
                    rel_file = fp.relative_to(build_dir)
                    if _keep_build_entry(rel_file, cfg, preserve_set):
                        continue
                    if fn in PROTECTED_BUILD_ROOT_FILES:
                        continue
                    if st.st_mtime < cutoff:
                        validate_clean_path(root, fp, allowed_tuple)
                        candidates.append({
                            "path": str(fp),
                            "rel": str(fp.relative_to(root)).replace("\\", "/"),
                            "area": "build",
                            "category": f"build/{entry.name}",
                            "logical_bytes": st.st_size,
                            "allocated_bytes": allocated_file_size(fp, st),
                        })

    return {
        "candidates": candidates,
        "preserved_uncertain": asdict(preserved_uncertain),
        "preserved_protected": asdict(preserved_protected),
        "symlinks_skipped": symlinks_skipped,
        "allowed_bases": allowed_tuple,
    }


def _prune_empty_dirs(
    root: Path,
    base: Path,
    *,
    protected_top: frozenset[str],
    preserve_set: set[str],
    area_name: str,
    keep_dirs: frozenset[str],
    only_disposable_scratch: bool = False,
) -> int:
    """Remove empty subdirectories inside `base` bottom-up, never touching links or protected dirs."""
    if not base.exists() or is_link_or_reparse(base):
        return 0
    pruned = 0
    for dp, dns, _ in os.walk(base, topdown=False, followlinks=False):
        dp_path = Path(dp)
        if dp_path == base or is_link_or_reparse(dp_path):
            continue
        rel = dp_path.relative_to(base)
        if rel.parts[0] in protected_top or (only_disposable_scratch and has_protected_scratch_part(rel)):
            continue
        if len(rel.parts) == 1 and rel.parts[0] in keep_dirs:
            continue
        if _is_preserved(rel, area_name, preserve_set):
            continue
        if only_disposable_scratch and classify_scratch_entry(base, rel / "_probe") == "uncertain":
            continue
        try:
            if not any(dp_path.iterdir()):
                dp_path.rmdir()
                pruned += 1
        except OSError:
            pass
    return pruned


def _cargo_lock_paths(directory: Path, depth: int = 2):
    # Cargo places locks at <profile> or <target>/<profile>, including custom profiles.
    for entry in directory.iterdir():
        if is_link_or_reparse(entry):
            raise SafetyError(f"linked Cargo output: {entry}")
        if entry.name in (".cargo-lock", ".cargo-build-lock", ".cargo-artifact-lock"):
            yield entry
        elif depth and entry.is_dir():
            yield from _cargo_lock_paths(entry, depth - 1)


@contextmanager
def _build_cleanup_lock(root: Path, cfg: ConfigValues, enabled: bool):
    """Hold the same OS locks through selection and deletion. A dry run never creates lock files."""
    if not enabled:
        yield None
        return
    with ExitStack() as held:
        path = root / cfg.state_dir / "build.lock"
        build = root / cfg.build_dir
        try:
            for directory in (path.parent, build):
                if (directory == root or not directory.is_relative_to(root)
                        or directory.resolve() != directory or is_link_or_reparse(directory)):
                    raise SafetyError(f"unsafe lock directory: {directory}")
            path.parent.mkdir(parents=True, exist_ok=True)
            paths = _cargo_lock_paths(build) if build.is_dir() else ()
            for path in chain((path,), paths):
                if is_link_or_reparse(path) or (path.exists() and not path.is_file()):
                    raise SafetyError(f"unsafe lock file: {path}")
                handle = held.enter_context(path.open("a+b" if path.name == "build.lock" else "r+b"))
                if os.name == "nt":
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield str(path)
            return
        yield None


def prune_cargo_unit_cache(
    root: Path,
    cfg: ConfigValues,
    *,
    apply: bool = False,
    max_build_age_days: float,
    now: float | None = None,
    preserve: list[str] | None = None,
) -> dict:
    """Safely prune stale Cargo 1.100+ per-unit cache dirs (`<profile>/build/<crate>/<hash>`) after lock checks."""
    now_ts = time.time() if now is None else now
    cutoff = now_ts - max_build_age_days * 86400.0
    preserve_set = {p.replace("\\", "/").strip("/") for p in (preserve or []) if p.strip()}
    build_dir = root / cfg.build_dir
    if not build_dir.is_dir() or is_link_or_reparse(build_dir):
        return {
            "mode": "apply" if apply else "dry-run",
            "skipped_active_lock": False,
            "active_locks": [],
            "unit_candidates": 0,
            "deleted_units": 0,
            "deleted_files": 0,
            "logical_bytes": 0,
            "allocated_bytes": 0,
            "freed_logical_bytes": 0,
            "freed_allocated_bytes": 0,
            "errors": [],
        }

    with _build_cleanup_lock(root, cfg, apply) as busy:
        if busy:
            return {
                "mode": "apply",
                "skipped_active_lock": True,
                "active_locks": [busy],
                "unit_candidates": 0,
                "deleted_units": 0,
                "deleted_files": 0,
                "logical_bytes": 0,
                "allocated_bytes": 0,
                "freed_logical_bytes": 0,
                "freed_allocated_bytes": 0,
                "errors": [f"cargo unit pruning skipped, lock unavailable: {busy}"],
            }
        return _prune_units(root, cfg, build_dir, apply, cutoff, preserve_set)


def _prune_units(root: Path, cfg: ConfigValues, build_dir: Path, apply: bool,
                 cutoff: float, preserve_set: set[str]) -> dict:
    allowed_tuple = (build_dir,)
    stale_units: list[dict] = []
    for profile_dir in sorted(build_dir.iterdir(), key=lambda p: p.name):
        if is_link_or_reparse(profile_dir) or not profile_dir.is_dir():
            continue
        if profile_dir.name in PROTECTED_BUILD_SUBDIRS or profile_dir.name not in CLEANABLE_BUILD_SUBDIRS:
            continue
        unit_root = profile_dir / "build"
        if not unit_root.is_dir() or is_link_or_reparse(unit_root):
            continue
        for crate_dir in sorted(unit_root.iterdir(), key=lambda p: p.name):
            if is_link_or_reparse(crate_dir) or not crate_dir.is_dir():
                continue
            for hash_dir in sorted(crate_dir.iterdir(), key=lambda p: p.name):
                if is_link_or_reparse(hash_dir) or not hash_dir.is_dir():
                    continue
                rel_unit = hash_dir.relative_to(build_dir)
                if any(_keep_build_entry(rel, cfg, preserve_set)
                       for rel in (rel_unit, *rel_unit.parents)):
                    continue
                try:
                    newest = hash_dir.lstat().st_mtime
                except OSError:
                    continue
                stats = SizeStats()
                has_unsafe = False
                for dp, dns, fns in os.walk(hash_dir, followlinks=False):
                    dp_path = Path(dp)
                    # rmtree would also remove an installation or retained file nested in the unit.
                    if (any(is_link_or_reparse(dp_path / d) for d in dns)
                            or any(_keep_build_entry(dp_path.relative_to(build_dir) / name, cfg, preserve_set)
                                   for name in chain(dns, fns))):
                        has_unsafe = True
                        break
                    for fn in fns:
                        fp = dp_path / fn
                        try:
                            st = fp.lstat()
                        except OSError:
                            has_unsafe = True
                            continue
                        if is_link_or_reparse(fp, st) or fn in PROTECTED_BUILD_ROOT_FILES:
                            has_unsafe = True
                            continue
                        newest = max(newest, st.st_mtime)
                        stats.add(st.st_size, allocated_file_size(fp, st))
                if not has_unsafe and newest < cutoff:
                    validate_clean_path(root, hash_dir, allowed_tuple)
                    stale_units.append({
                        "path": str(hash_dir),
                        "crate_dir": str(crate_dir),
                        "rel": str(hash_dir.relative_to(root)).replace("\\", "/"),
                        "files": stats.files,
                        "logical_bytes": stats.logical_bytes,
                        "allocated_bytes": stats.allocated_bytes,
                    })

    deleted_units = 0
    deleted_files = 0
    freed_logical = 0
    freed_alloc = 0
    errors: list[str] = []

    if apply and stale_units:
        for u in stale_units:
            uh = Path(u["path"])
            try:
                validate_clean_path(root, uh, allowed_tuple)
                shutil.rmtree(uh)
                deleted_units += 1
                deleted_files += u["files"]
                freed_logical += u["logical_bytes"]
                freed_alloc += u["allocated_bytes"]
                cd = Path(u["crate_dir"])
                if cd.is_dir() and not any(cd.iterdir()):
                    cd.rmdir()
            except (OSError, SafetyError) as exc:
                errors.append(f"{u['rel']}: {exc}")

    return {
        "mode": "apply" if apply else "dry-run",
        "skipped_active_lock": False,
        "active_locks": [],
        "unit_candidates": len(stale_units),
        "deleted_units": deleted_units,
        "deleted_files": deleted_files,
        "logical_bytes": sum(u["logical_bytes"] for u in stale_units),
        "allocated_bytes": sum(u["allocated_bytes"] for u in stale_units),
        "freed_logical_bytes": freed_logical,
        "freed_allocated_bytes": freed_alloc,
        "errors": errors,
    }


def run_clean(
    root: Path,
    *,
    apply: bool = False,
    max_scratch_age_hours: float | None = None,
    max_build_age_days: float | None = None,
    include_reproducible_build: bool = False,
    include_cargo_sweep: bool = False,
    prune_cargo_age: bool = False,
    cargo_sweep_bin: Path | None = None,
    auto_if_below_gb: float | None = None,
    preserve: list[str] | None = None,
    now: float | None = None,
    free_bytes_override: int | None = None,
) -> dict:
    root = validated_root(root)
    cfg = load_config(root)
    scratch_hours = cfg.scratch_max_age_hours if max_scratch_age_hours is None else max_scratch_age_hours
    build_days = cfg.sweep_older_than_days if max_build_age_days is None else max_build_age_days

    du_before = shutil.disk_usage(root)
    free_before_bytes = du_before.free if free_bytes_override is None else free_bytes_override
    free_before_gib = free_before_bytes / (1024 ** 3)

    if auto_if_below_gb is not None and free_before_gib >= auto_if_below_gb:
        return {
            "mode": "apply" if apply else "dry-run",
            "skipped": True,
            "skip_reason": f"free space {free_before_gib:.3f} GiB >= threshold {auto_if_below_gb:.3f} GiB",
            "free_before_bytes": free_before_bytes,
            "free_after_bytes": free_before_bytes,
            "candidate_files": 0,
            "deleted_files": 0,
            "pruned_dirs": 0,
            "freed_logical_bytes": 0,
            "freed_allocated_bytes": 0,
            "errors": [],
        }

    with _build_cleanup_lock(root, cfg, apply and include_reproducible_build) as busy:
        plan = collect_cleanup_candidates(
            root,
            cfg,
            now=now,
            max_scratch_age_hours=scratch_hours,
            max_build_age_days=build_days,
            include_reproducible_build=include_reproducible_build and not busy,
            preserve=preserve,
        )
        candidates = plan["candidates"]
        allowed_tuple = plan["allowed_bases"]
        preserve_set = {p.replace("\\", "/").strip("/") for p in (preserve or []) if p.strip()}

        cand_logical = sum(c["logical_bytes"] for c in candidates)
        cand_alloc = sum(c["allocated_bytes"] for c in candidates)

        deleted_files = 0
        freed_logical = 0
        freed_allocated = 0
        pruned_dirs = 0
        errors = [f"build cleanup skipped, lock unavailable: {busy}"] if busy else []

        protected_paths = (Path(cfg.install_dir),)
        if apply:
            for item in candidates:
                fp = Path(item["path"])
                try:
                    validate_clean_path(root, fp, allowed_tuple, protected_paths=protected_paths)
                    try:
                        fp.unlink()
                    except PermissionError:
                        # Git objects in disposable test repos are marked read-only on Windows.
                        os.chmod(fp, stat.S_IWRITE | stat.S_IREAD)
                        fp.unlink()
                    deleted_files += 1
                    freed_logical += item["logical_bytes"]
                    freed_allocated += item["allocated_bytes"]
                except (OSError, SafetyError) as exc:
                    errors.append(f"{item['rel']}: {exc}")

            scratch_dir = root / cfg.scratch_dir
            pruned_dirs += _prune_empty_dirs(
                root,
                scratch_dir,
                protected_top=PROTECTED_SCRATCH_NAMES,
                preserve_set=preserve_set,
                area_name=cfg.scratch_dir,
                keep_dirs=frozenset({"logs", "character_render"}),
                only_disposable_scratch=True,
            )
            if include_reproducible_build and not busy:
                build_dir = root / cfg.build_dir
                pruned_dirs += _prune_empty_dirs(
                    root,
                    build_dir,
                    protected_top=PROTECTED_BUILD_SUBDIRS,
                    preserve_set=preserve_set,
                    area_name=cfg.build_dir,
                    keep_dirs=frozenset({"debug", "release", "tmp"}),
                )

    if include_cargo_sweep:
        sweep_res = run_cargo_sweep(
            root,
            apply=apply,
            older_than_days=build_days,
            cargo_sweep_bin=cargo_sweep_bin,
        )
        errors.extend(sweep_res.get("errors", []))
    else:
        sweep_res = None

    if prune_cargo_age:
        cargo_age_res = prune_cargo_unit_cache(
            root,
            cfg,
            apply=apply,
            max_build_age_days=build_days,
            now=now,
            preserve=preserve,
        )
        errors.extend(cargo_age_res.get("errors", []))
        if apply:
            deleted_files += cargo_age_res["deleted_files"]
            freed_logical += cargo_age_res["freed_logical_bytes"]
            freed_allocated += cargo_age_res["freed_allocated_bytes"]
    else:
        cargo_age_res = None

    du_after = shutil.disk_usage(root)
    free_after_bytes = du_after.free if free_bytes_override is None else free_bytes_override

    by_category: dict[str, dict] = defaultdict(lambda: {"files": 0, "logical_bytes": 0, "allocated_bytes": 0})
    for c in candidates:
        b = by_category[c["category"]]
        b["files"] += 1
        b["logical_bytes"] += c["logical_bytes"]
        b["allocated_bytes"] += c["allocated_bytes"]

    res = {
        "mode": "apply" if apply else "dry-run",
        "skipped": False,
        "max_scratch_age_hours": scratch_hours,
        "max_build_age_days": build_days,
        "include_reproducible_build": include_reproducible_build,
        "include_cargo_sweep": include_cargo_sweep,
        "prune_cargo_age": prune_cargo_age,
        "free_before_bytes": free_before_bytes,
        "free_before_gib": round(free_before_gib, 3),
        "free_after_bytes": free_after_bytes,
        "free_after_gib": round(free_after_bytes / (1024 ** 3), 3),
        "candidate_files": len(candidates),
        "candidate_logical_bytes": cand_logical,
        "candidate_allocated_bytes": cand_alloc,
        "deleted_files": deleted_files,
        "pruned_dirs": pruned_dirs,
        "freed_logical_bytes": freed_logical,
        "freed_allocated_bytes": freed_allocated,
        "by_category": dict(sorted(by_category.items())),
        "preserved_uncertain": plan["preserved_uncertain"],
        "preserved_protected": plan["preserved_protected"],
        "symlinks_skipped": plan["symlinks_skipped"],
        "errors": errors,
    }
    if sweep_res is not None:
        res["cargo_sweep"] = sweep_res
    if cargo_age_res is not None:
        res["cargo_unit_prune"] = cargo_age_res
    return res


# ---------------------------------------------------------------------------
# Human formatting
# ---------------------------------------------------------------------------

def _fmt_gib(n: int) -> str:
    return f"{n / (1024 ** 3):.3f} GiB"


def _fmt_mib(n: int) -> str:
    return f"{n / (1024 ** 2):.2f} MiB"


def print_audit_human(report: dict) -> None:
    d = report["disk"]
    print(f"Root: {report['root']}")
    print(
        f"Disk free: {d['free_gib']:.3f} GiB ({d['free_gb_decimal']:.2f} GB) "
        f"| floor={d['disk_floor_gb']} GB | below_floor={d['below_floor']}"
    )
    print("\n--- Directory Summary (Logical / Allocated) ---")
    rows = [
        ("build/", report["build"]["total"]),
        ("scratch/", report["scratch"]["total"]),
        ("shared/native/", report["shared_native"]["total"]),
        ("worktrees/", report["worktrees"]),
        ("state/", report["state"]),
        ("projects/", report["projects"]),
        (".git/", report["git"]["total"]),
        ("~/.cargo", report["cargo_cache"]["total"]),
    ]
    for name, s in rows:
        print(f"  {name:16s} files={s['files']:7d}  logical={_fmt_gib(s['logical_bytes']):>11s}  alloc={_fmt_gib(s['allocated_bytes']):>11s}")

    print("\n--- build/ Breakdown ---")
    print(f"  layout={report['build'].get('layout')}  unit_hash_dirs={report['build'].get('unit_hash_dirs', 0)}")
    for k, s in report["build"]["breakdown"].items():
        print(f"  {k:14s} files={s['files']:6d}  logical={_fmt_gib(s['logical_bytes']):>11s}  alloc={_fmt_gib(s['allocated_bytes']):>11s}")
    if report["build"].get("top_crates"):
        print("  Top crates in build/*/build/:")
        for c in report["build"]["top_crates"][:5]:
            print(f"    {c['profile']}/{c['crate']:20s} hashes={c['hash_dirs']:3d}  logical={_fmt_mib(c['logical_bytes']):>10s}")

    print("\n--- scratch/ Categories ---")
    for k, s in report["scratch"]["categories"].items():
        print(f"  {k:22s} files={s['files']:6d}  logical={_fmt_gib(s['logical_bytes']):>11s}  alloc={_fmt_gib(s['allocated_bytes']):>11s}")

    sn = report["shared_native"]
    print("\n--- shared/native/ Bundles & Duplicate DLLs ---")
    for b, s in sn["bundles"].items():
        print(f"  {b:22s} files={s['files']:5d}  logical={_fmt_mib(s['logical_bytes']):>10s}  alloc={_fmt_mib(s['allocated_bytes']):>10s}")
    print(
        f"  Duplicate DLL filenames: {len(sn['duplicate_dlls'])} "
        f"(cross-bundle excess: {_fmt_mib(sn['cross_bundle_excess_logical_bytes'])} logical / "
        f"{_fmt_mib(sn['cross_bundle_excess_allocated_bytes'])} alloc)"
    )

    stray = report["stray_targets"]
    print(f"\nStray target/ directories: {len(stray)}")
    for st in stray:
        print(f"  - {st['path']} (files={st['files']}, logical={_fmt_mib(st['logical_bytes'])})")


def print_clean_human(res: dict) -> None:
    print(f"Mode: {res['mode']}")
    if res["skipped"]:
        print(f"Skipped: {res['skip_reason']}")
        return
    print(
        f"Thresholds: scratch>{res['max_scratch_age_hours']}h, "
        f"build>{res['max_build_age_days']}d (include_build={res['include_reproducible_build']})"
    )
    print(
        f"Candidates: {res['candidate_files']} files "
        f"({_fmt_gib(res['candidate_logical_bytes'])} logical / {_fmt_gib(res['candidate_allocated_bytes'])} alloc)"
    )
    if res["mode"] == "apply":
        print(
            f"Deleted: {res['deleted_files']} files, {res['pruned_dirs']} empty dirs "
            f"(freed {_fmt_gib(res['freed_logical_bytes'])} logical / {_fmt_gib(res['freed_allocated_bytes'])} alloc)"
        )
    print(f"Disk free: {res['free_before_gib']:.3f} GiB -> {res['free_after_gib']:.3f} GiB")
    print(f"Preserved uncertain files: {res['preserved_uncertain']['files']} ({_fmt_mib(res['preserved_uncertain']['logical_bytes'])})")
    print(f"Preserved protected files: {res['preserved_protected']['files']} ({_fmt_mib(res['preserved_protected']['logical_bytes'])})")
    if res["by_category"]:
        print("By category:")
        for cat, s in res["by_category"].items():
            print(f"  {cat:22s} files={s['files']:6d}  logical={_fmt_mib(s['logical_bytes']):>10s}  alloc={_fmt_mib(s['allocated_bytes']):>10s}")
    if res["errors"]:
        print(f"Errors ({len(res['errors'])}):")
        for e in res["errors"][:10]:
            print(f"  ! {e}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Audit storage sizes, native DLL duplicates, and stray targets.")
    p_audit.add_argument("--root", type=Path, default=default_root)
    p_audit.add_argument("--json", action="store_true", help="Emit JSON report.")

    p_clean = sub.add_parser("clean", help="Clean expired disposable scratch and optional stale build cache.")
    p_clean.add_argument("--root", type=Path, default=default_root)
    mode = p_clean.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Report candidates without deleting (default).")
    mode.add_argument("--apply", action="store_true", help="Actually delete verified candidates.")
    p_clean.add_argument("--max-scratch-age-hours", type=float, default=None)
    p_clean.add_argument("--max-build-age-days", type=float, default=None)
    p_clean.add_argument("--include-reproducible-build", action="store_true")
    p_clean.add_argument("--cargo-sweep", action="store_true", help="Also run cargo-sweep against workspace manifests.")
    p_clean.add_argument("--prune-cargo-age", action="store_true", help="Safely prune stale Cargo 1.100+ unit cache dirs after active build-lock check.")
    p_clean.add_argument("--auto-if-below-gb", type=float, default=None)
    p_clean.add_argument("--preserve", action="append", default=[])
    p_clean.add_argument("--json", action="store_true", help="Emit JSON result.")

    p_sweep = sub.add_parser("sweep", help="Run cargo-sweep safely against build/ (--dry-run default).")
    p_sweep.add_argument("--root", type=Path, default=default_root)
    sweep_mode = p_sweep.add_mutually_exclusive_group()
    sweep_mode.add_argument("--dry-run", action="store_true", help="Preview without deleting (default).")
    sweep_mode.add_argument("--apply", action="store_true", help="Delete stale artifacts with cargo-sweep.")
    p_sweep.add_argument("--days", type=float, default=None, help="Delete artifacts older than N days (default: config).")
    p_sweep.add_argument("--maxsize", type=str, default=None, help="Limit target dir size (e.g. 12GB).")
    p_sweep.add_argument("--manifest", action="append", type=Path, default=None, help="Workspace dir with Cargo.toml.")
    p_sweep.add_argument("--json", action="store_true", help="Emit JSON result.")

    return parser


def print_sweep_human(res: dict) -> None:
    print(f"cargo-sweep mode: {res['mode']} | available={res['available']} | applied={res['applied']}")
    if res.get("path"):
        print(f"Binary: {res['path']}")
    print(f"Build dir: {res['build_dir']} (layout={res.get('build_layout', 'unknown')})")
    if res.get("layout_note"):
        print(f"Note: {res['layout_note']}")
    for r in res.get("runs", []):
        print(f"  [{r['returncode']}] {r['manifest']}: {r['stdout'] or r['stderr']}")
    for e in res.get("errors", []):
        print(f"  ! {e}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "audit":
            report = run_audit(args.root)
            if args.json:
                print(json.dumps(report, indent=2))
            else:
                print_audit_human(report)
            return 0

        if args.command == "clean":
            res = run_clean(
                args.root,
                apply=bool(args.apply),
                max_scratch_age_hours=args.max_scratch_age_hours,
                max_build_age_days=args.max_build_age_days,
                include_reproducible_build=bool(args.include_reproducible_build),
                include_cargo_sweep=bool(args.cargo_sweep),
                prune_cargo_age=bool(args.prune_cargo_age),
                auto_if_below_gb=args.auto_if_below_gb,
                preserve=list(args.preserve),
            )
            if args.json:
                print(json.dumps(res, indent=2))
            else:
                print_clean_human(res)
            return 1 if res.get("errors") else 0

        if args.command == "sweep":
            res = run_cargo_sweep(
                args.root,
                apply=bool(args.apply),
                older_than_days=args.days,
                max_size=args.maxsize,
                manifests=list(args.manifest) if args.manifest else None,
            )
            if args.json:
                print(json.dumps(res, indent=2))
            else:
                print_sweep_human(res)
            return 1 if res.get("errors") else 0
    except (OSError, SafetyError, ValueError) as exc:
        print(f"housekeeping: ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
