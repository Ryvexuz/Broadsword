#!/usr/bin/env python3
"""Report-only Linux end-to-end smoke runner for Broadsword Studio, game binaries, and native SDKs/bridges.

Probes (never modifies the repo, board, shared/native, or CI gates):
  - Studio: headless `--smoke-frames` session + all 9 Studio modes (`dcc`, `image`, `cad`,
    `media`, `audio`, `sim`, `dev`, `eda`, `geo`) via `--script`.
  - Binaries: `broadsword-game` headless smoke (`--smoke-frames`) and `habit-player`
    executable/fail-closed CLI verification (plus full `pack`/`--verify`/`--replay` when
    `package_habit`, `--habit-source`, or `--habit-package` is available).
  - Native SDKs & C-ABI bridges: `ffmpeg`, `ocio` (+ `libocio_c_bridge.so`),
    `occt` (+ sealed `bridges/occt/libocct_c_bridge.so`, legacy `libbroadsword_occt.so`
    fallback), `openusd` (+ sealed `bridges/openusd-native/libpxr_usd_c_bridge.so`, legacy
    `bridges/openusd/libbsw_usd_bridge.so` fallback), `sdl3` (confined SDK load, no system
    `/usr/lib` fallback), and `audio-device` (SDL3 audio subsystem init + optional
    `devicecheck --case synthetic`/`playback` examples).
  - Opt-in (not part of a default run; select with `--only sdk`, `--only example`, exact
    probe IDs, or `--only all`):
  - Staged Linux SDKs (`sdk` category): `proj-gdal`, `lldb-dap`, `clap`, `oidn`, `embree`
    (tree + license check, then an isolated dlopen/version or `--version` health check).
  - Optional examples (`example` category): window-input `two_windows` and `latency`, and
    audio-device `devicecheck --case inspect` (headless dummy driver unless the caller sets one);
    reported as skipped when not built (or, for windows, when no display is available).

Usage:
  python3 -I -B scripts/linux_smoke.py [--root DIR] [--bin-dir DIR] [--native-root DIR]
      [--sdk-root DIR] [--forge DIR] [--manifest FILE] [--only FILTER ...]
      [--json] [--report-out FILE] [--timeout SECONDS]

Exit codes:
  0  all selected probes passed
  1  one or more probes failed (report is still printed in full)
  2  refused, invalid arguments, unreadable manifest, or non-Linux host
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess
import tempfile
import time
import tomllib
from typing import Any

SCHEMA_VERSION = 1
TARGET_PLATFORM = "linux-x86_64"
MIN_SDL_VERSION = 3_002_000  # SDL 3.2.0 (matches platform/window-input/src/linux/sdl3.rs)
SDL3_SONAME = "libSDL3.so.0"
SDL3_SDK_SUBDIRS = ("sdl3-3.4.22-linux-x86_64", "sdl3-3.4.22")
DEFAULT_TIMEOUT_S = 60

# (script_id, roadmap_node, expected_mode, display_title)
STUDIO_MODES: tuple[tuple[str, str, str, str], ...] = (
    ("dcc", "4.3", "model", "DCC Studio"),
    ("image", "4.4", "paint", "Image and Texture Studio"),
    ("cad", "4.5", "cad", "CAD Studio"),
    ("media", "4.6", "media", "Media Studio"),
    ("audio", "4.7", "audio", "Audio Studio"),
    ("sim", "4.8", "sim", "Sim and Analysis Studio"),
    ("dev", "4.9", "dev", "Dev Studio"),
    ("eda", "4.10", "eda", "EDA Studio"),
    ("geo", "4.11", "geo", "Geo Studio"),
)

# Default run (no --only): the original studio/binary/native probes. The `sdk` and `example`
# categories are opt-in (`--only sdk`, `--only example`, exact probe IDs, or `--only all`) so a
# default run keeps its pre-GAP2-02 probe set and outcome.
DEFAULT_CATEGORIES = ("studio", "binary", "native")
OPT_IN_CATEGORIES = ("sdk", "example")
ALL_CATEGORIES = DEFAULT_CATEGORIES + OPT_IN_CATEGORIES
# ALL_PROBE_IDS is the default-run probe set (unchanged from before GAP2-02).
ALL_PROBE_IDS: tuple[str, ...] = (
    "studio.smoke_session",
    *(f"studio.{sid}" for sid, _, _, _ in STUDIO_MODES),
    "binary.broadsword_game",
    "binary.habit_player",
    "native.ffmpeg",
    "native.ocio",
    "native.ocio_bridge",
    "native.occt",
    "native.occt_bridge",
    "native.openusd",
    "native.openusd_bridge",
    "native.sdl3",
    "native.audio_device",
)
OPT_IN_PROBE_IDS: tuple[str, ...] = (
    "sdk.proj_gdal",
    "sdk.lldb_dap",
    "sdk.clap",
    "sdk.oidn",
    "sdk.embree",
    "example.window_input",
    "example.audio_inspect",
)
KNOWN_PROBE_IDS: tuple[str, ...] = ALL_PROBE_IDS + OPT_IN_PROBE_IDS

# Canonical sealed bridge names first (GAP-01 `.broadsword-bridge.json` layout), legacy names kept
# as fallback so older staged trees still resolve. (subdir, library) pairs, searched in order.
OCCT_BRIDGE_CANDIDATES: tuple[tuple[str, str], ...] = (
    ("occt", "libocct_c_bridge.so"),
    ("occt", "libbroadsword_occt.so"),
)
OPENUSD_BRIDGE_CANDIDATES: tuple[tuple[str, str], ...] = (
    ("openusd-native", "libpxr_usd_c_bridge.so"),
    ("openusd", "libpxr_usd_c_bridge.so"),
    ("openusd", "libbsw_usd_bridge.so"),
)
WINDOW_LATENCY_EVENTS = 2000
WINDOW_LATENCY_P99_BUDGET_US = 5000  # matches platform/window-input/tests/linux_host.rs

_KV_RE = re.compile(r'([A-Za-z0-9_]+)=(?:"([^"]*)"|(\S+))')
_LOADER_ERROR_MARKERS = (
    "error while loading shared libraries",
    "cannot open shared object file",
    "exec format error",
    "no such file or directory: '/lib",
    "not a dynamic executable",
)


class SmokeConfigError(Exception):
    """Invalid configuration, arguments, or host preconditions (exit 2)."""


@dataclass(frozen=True)
class ProbeResult:
    id: str
    category: str
    status: str  # "pass" | "fail" | "skip"
    duration_ms: int
    detail: str
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LinuxPackageSpec:
    id: str
    rel_dir: str
    pkg_dir: str
    version: str
    required_paths: tuple[str, ...]
    license_files: tuple[str, ...]
    health_checks: tuple[tuple[str, ...], ...]


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def default_sdk_root(env: dict[str, str] | None = None) -> Path:
    source = os.environ if env is None else env
    raw = source.get("BROADSWORD_SDK_PREFIX", "").strip()
    if raw:
        return Path(raw).expanduser()
    home = source.get("HOME", "").strip()
    base = Path(home) if home else Path.home()
    return base / ".local" / "share" / "broadsword-sdk"


def main_checkout_of(path: Path) -> Path | None:
    """Return the main checkout root for a git worktree, or None if unavailable."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    out = proc.stdout.strip()
    if proc.returncode != 0 or not out:
        return None
    common = Path(out)
    return common.parent if common.name == ".git" else None


def _validate_rel_path(label: str, raw: object) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise SmokeConfigError(f"{label}: expected a non-empty relative path, got {raw!r}")
    if "\0" in raw or "\\" in raw:
        raise SmokeConfigError(f"{label}: invalid path {raw!r}")
    p = PurePosixPath(raw)
    if p.is_absolute() or ".." in p.parts:
        raise SmokeConfigError(f"{label}: path {raw!r} must stay relative without '..'")
    return raw


def load_linux_manifest(manifest_path: Path) -> dict[str, LinuxPackageSpec]:
    """Load Linux x86_64 package specs from native/manifest.toml."""
    try:
        data = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise SmokeConfigError(f"cannot read manifest {manifest_path}: {exc}") from exc
    specs: dict[str, LinuxPackageSpec] = {}
    for raw in data.get("packages", []):
        if not isinstance(raw, dict):
            continue
        pkg_id = raw.get("id")
        if not isinstance(pkg_id, str) or not pkg_id:
            continue
        rel_dir = _validate_rel_path(f"manifest package {pkg_id!r} rel_dir", raw.get("rel_dir"))
        target = raw.get("targets", {}).get(TARGET_PLATFORM)
        if not isinstance(target, dict):
            continue
        req = tuple(
            _validate_rel_path(f"{pkg_id} required_path", p)
            for p in target.get("required_paths", [])
        )
        lic = tuple(
            _validate_rel_path(f"{pkg_id} license_file", p)
            for p in target.get("license_files", [])
        )
        checks: list[tuple[str, ...]] = []
        for cmd in target.get("health_checks", []):
            if isinstance(cmd, list) and cmd and all(isinstance(part, str) for part in cmd):
                _validate_rel_path(f"{pkg_id} health_check", cmd[0])
                checks.append(tuple(cmd))
        specs[pkg_id] = LinuxPackageSpec(
            id=pkg_id,
            rel_dir=rel_dir,
            pkg_dir=PurePosixPath(rel_dir).name,
            version=str(target.get("version", raw.get("version", ""))),
            required_paths=req,
            license_files=lic,
            health_checks=tuple(checks),
        )
    return specs


def _is_confined_path(root: Path, candidate: Path) -> tuple[bool, str]:
    """Ensure candidate exists and its resolved target stays strictly inside resolved root."""
    try:
        resolved_root = root.resolve(strict=True)
    except OSError as exc:
        return False, f"root {root} unavailable: {exc}"
    try:
        candidate.lstat()
    except OSError as exc:
        return False, f"missing {candidate}: {exc}"
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        return False, f"broken link or unreadable path {candidate}: {exc}"
    try:
        resolved.relative_to(resolved_root)
    except ValueError:
        return False, f"{candidate} resolves outside root {resolved_root} (-> {resolved})"
    return True, str(resolved)


def _check_sdk_tree(pkg_dir: Path, spec: LinuxPackageSpec) -> list[str]:
    """Return list of missing/invalid required paths or license files under pkg_dir."""
    problems: list[str] = []
    if pkg_dir.is_symlink():
        return [f"SDK directory {pkg_dir} is a symlink (escaping links refused)"]
    if not pkg_dir.is_dir():
        return [f"SDK directory not found: {pkg_dir}"]
    seen: set[str] = set()
    for rel in (*spec.required_paths, *spec.license_files):
        if rel in seen:
            continue
        seen.add(rel)
        target = pkg_dir / rel
        ok, info = _is_confined_path(pkg_dir, target)
        if not ok:
            problems.append(f"{rel}: {info}")
            continue
        resolved = Path(info)
        if not resolved.is_file():
            problems.append(f"{rel}: not a regular file")
        elif resolved.stat().st_size == 0:
            problems.append(f"{rel}: empty file")
    return problems


def _run_subprocess(
    argv: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT_S,
) -> tuple[int | None, str, str, str | None]:
    """Run argv cleanly with timeout; returns (returncode, stdout, stderr, error_tag)."""
    try:
        proc = subprocess.run(
            argv,
            cwd=str(cwd) if cwd is not None else None,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, proc.stdout, proc.stderr, None
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return None, out, err, f"timed out after {timeout}s"
    except OSError as exc:
        return None, "", "", f"could not execute {argv[0]}: {exc}"


def _run_dlopen_probe(
    script: str,
    args: list[str],
    *,
    env_extra: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT_S,
) -> tuple[bool, dict[str, Any], str]:
    """Execute a ctypes probe in an isolated child Python interpreter so C/C++ faults cannot crash us."""
    env = dict(os.environ)
    if env_extra:
        for k, v in env_extra.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = v
    rc, stdout, stderr, err_tag = _run_subprocess(
        [sys.executable, "-I", "-B", "-c", script, *args],
        env=env,
        timeout=timeout,
    )
    if err_tag is not None:
        return False, {}, err_tag
    if rc != 0:
        detail = (stderr.strip() or stdout.strip() or f"child exited with code {rc}")
        return False, {}, f"dlopen probe failed (exit {rc}): {detail}"
    raw = stdout.strip()
    try:
        data = json.loads(raw)
    except ValueError as exc:
        return False, {}, f"invalid JSON from dlopen probe ({exc}): {raw[:200]!r}"
    if not isinstance(data, dict) or not data.get("ok"):
        return False, data if isinstance(data, dict) else {}, str(data.get("error", "probe returned not ok"))
    return True, data, ""


def _parse_kv_tokens(text: str) -> dict[str, str]:
    return {m.group(1): (m.group(2) if m.group(2) is not None else m.group(3)) for m in _KV_RE.finditer(text)}


def parse_studio_smoke_output(stdout: str) -> tuple[dict[str, Any] | None, str]:
    """Parse `broadsword_studio: ok ...` output line."""
    match_line = None
    for line in stdout.splitlines():
        s = line.strip()
        if s.startswith("broadsword_studio: ok "):
            match_line = s[len("broadsword_studio: ok "):]
    if match_line is None:
        return None, "missing 'broadsword_studio: ok ...' summary line"
    raw = _parse_kv_tokens(match_line)
    parsed: dict[str, Any] = {}
    int_fields = ("frames", "studios", "distinct_hashes", "core_copies", "adaptive_tris", "far_voxels", "sculpt_refits")
    float_fields = ("ui_composite_ms", "frame_p50_ms", "frame_p95_ms", "frame_p99_ms")
    for key in int_fields:
        if key not in raw:
            return None, f"missing field '{key}' in broadsword_studio smoke output"
        try:
            parsed[key] = int(raw[key])
        except ValueError:
            return None, f"non-integer field '{key}'={raw[key]!r}"
    for key in float_fields:
        if key in raw:
            try:
                parsed[key] = float(raw[key])
            except ValueError:
                return None, f"non-float field '{key}'={raw[key]!r}"
    parsed["gpu"] = raw.get("gpu") == "true"
    parsed["window"] = raw.get("window", "")
    parsed["presenter_mode"] = raw.get("presenter_mode", "")
    parsed["adapter"] = raw.get("adapter", "")
    return parsed, ""


def parse_studio_script_output(stdout: str) -> tuple[dict[str, Any] | None, str]:
    """Parse `broadsword_studio: script_ok cmds=N core_copies=M queries=[k=v,...]` output line."""
    for line in stdout.splitlines():
        s = line.strip()
        m = re.fullmatch(
            r"broadsword_studio: script_ok cmds=(\d+) core_copies=(\d+) queries=\[(.*)\]",
            s,
        )
        if not m:
            continue
        cmds = int(m.group(1))
        core_copies = int(m.group(2))
        q_raw = m.group(3).strip()
        queries: list[tuple[str, str]] = []
        if q_raw:
            for item in q_raw.split(","):
                if "=" not in item:
                    return None, f"malformed query token {item!r}"
                k, v = item.split("=", 1)
                queries.append((k.strip(), v.strip()))
        return {"cmds": cmds, "core_copies": core_copies, "queries": queries}, ""
    return None, "missing 'broadsword_studio: script_ok ...' summary line"


def parse_game_smoke_output(stdout: str) -> tuple[dict[str, Any] | None, str]:
    """Parse `broadsword_game: ok ...` output line."""
    match_line = None
    for line in stdout.splitlines():
        s = line.strip()
        if s.startswith("broadsword_game: ok "):
            match_line = s[len("broadsword_game: ok "):]
    if match_line is None:
        return None, "missing 'broadsword_game: ok ...' summary line"
    raw = _parse_kv_tokens(match_line)
    parsed: dict[str, Any] = {}
    for key in ("frames", "adaptive_tris", "drones_moved"):
        if key not in raw:
            return None, f"missing field '{key}' in broadsword_game smoke output"
        try:
            parsed[key] = int(raw[key])
        except ValueError:
            return None, f"non-integer field '{key}'={raw[key]!r}"
    if "score" in raw:
        parsed["score"] = raw["score"]
    if "dist_moved" in raw:
        try:
            parsed["dist_moved"] = float(raw["dist_moved"])
        except ValueError:
            return None, f"non-float field 'dist_moved'={raw['dist_moved']!r}"
    parsed["window"] = raw.get("window", "")
    return parsed, ""


def _is_executable_file(path: Path | None) -> bool:
    return path is not None and path.is_file() and os.access(path, os.X_OK)


def discover_bin_dirs(root: Path, profile: str) -> list[Path]:
    """Candidate build output directories under root (and main checkout when in a worktree)."""
    profiles = (profile, "release" if profile == "debug" else "debug")
    bases = [root]
    main_co = main_checkout_of(root)
    if main_co is not None and main_co.resolve() != root.resolve():
        bases.append(main_co)
    dirs: list[Path] = []
    seen: set[Path] = set()
    for base in bases:
        for sub in (*(f"build/{p}" for p in profiles), "build/bin"):
            cand = base / sub
            if cand.is_dir():
                resolved = cand.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    dirs.append(cand)
    return dirs


def resolve_binary(
    name: str,
    *,
    explicit_bin: Path | None,
    explicit_bin_dir: Path | None,
    discovered_dirs: list[Path],
) -> tuple[Path | None, list[str]]:
    """Resolve binary path; explicit overrides fail closed without fallback."""
    searched: list[str] = []
    if explicit_bin is not None:
        searched.append(str(explicit_bin))
        return (explicit_bin if _is_executable_file(explicit_bin) else None), searched
    if explicit_bin_dir is not None:
        cand = explicit_bin_dir / name
        searched.append(str(cand))
        return (cand if _is_executable_file(cand) else None), searched
    for d in discovered_dirs:
        cand = d / name
        searched.append(str(cand))
        if _is_executable_file(cand):
            return cand, searched
    return None, searched


def resolve_example_binary(
    name: str,
    *,
    explicit_bin_dir: Path | None,
    discovered_dirs: list[Path],
) -> Path | None:
    dirs = [explicit_bin_dir] if explicit_bin_dir is not None else discovered_dirs
    for d in dirs:
        if d is None:
            continue
        cand = d / "examples" / name
        if _is_executable_file(cand):
            return cand
    return None


def resolve_native_root(
    root: Path,
    *,
    explicit_native_root: Path | None,
    forge: Path | None,
    env: dict[str, str] | None = None,
) -> Path:
    """Resolve native SDK root. Explicit --native-root never falls back."""
    if explicit_native_root is not None:
        return explicit_native_root.expanduser()
    source = os.environ if env is None else env
    env_root = source.get("FORGE_NATIVE_ROOT", "").strip()
    if env_root:
        p = Path(env_root).expanduser()
        nested = p / "shared" / "native"
        return nested if nested.is_dir() else p
    local = root / "shared" / "native"
    if local.is_dir():
        return local
    if forge is not None and (forge / "shared" / "native").is_dir():
        return forge / "shared" / "native"
    return local


def resolve_sdl3_library(
    native_root: Path,
    sdk_root: Path,
    *,
    env: dict[str, str] | None = None,
) -> tuple[Path | None, Path | None, str]:
    """Confined SDL3 library discovery matching platform/window-input/src/linux/sdl3.rs.

    Returns (lib_path, confinement_root, error_message). Never falls back to /usr/lib.
    """
    source = os.environ if env is None else env
    for key in ("SDL3_DYNAMIC_API", "SDL_DYNAMIC_API"):
        if source.get(key, "").strip():
            return None, None, f"unset {key} to probe confined SDL3 SDK"

    override = source.get("FORGE_SDL3_DIR", "").strip()
    if override:
        raw_dir = Path(override)
        if not raw_dir.is_absolute():
            return None, None, f"FORGE_SDL3_DIR must be an absolute directory, got {override!r}"
        cand = raw_dir / SDL3_SONAME
        ok, info = _is_confined_path(raw_dir, cand)
        if not ok:
            return None, None, f"FORGE_SDL3_DIR confined lookup failed: {info}"
        return cand, raw_dir, ""

    candidates: list[tuple[Path, Path]] = []
    for base in (native_root, sdk_root):
        if not base.is_absolute():
            base = base.resolve()
        for sub in SDL3_SDK_SUBDIRS:
            candidates.append((base, base / sub / "lib"))
            candidates.append((base, base / sub))

    searched: list[str] = []
    for root, lib_dir in candidates:
        cand = lib_dir / SDL3_SONAME
        try:
            cand.lstat()
        except FileNotFoundError:
            searched.append(str(lib_dir))
            continue
        except OSError as exc:
            return None, None, f"cannot inspect {cand}: {exc}"
        ok, info = _is_confined_path(root, cand)
        if not ok:
            return None, None, f"SDL3 confinement violation: {info}"
        return cand, root, ""

    return (
        None,
        None,
        f"{SDL3_SONAME} not found in configured SDK folders (searched: {', '.join(searched)}); "
        "system /usr/lib fallback is forbidden",
    )


def _resolve_package_dir(
    native_root: Path,
    spec: LinuxPackageSpec,
    env_var: str,
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
) -> tuple[Path | None, str]:
    """Resolve package directory from env override (when --native-root not forced) or native_root."""
    if not explicit_native_root:
        override = env.get(env_var, "").strip()
        if override:
            try:
                rel = _validate_rel_path(env_var, override)
            except SmokeConfigError as exc:
                return None, str(exc)
            cand = root / rel
            ok, info = _is_confined_path(root, cand)
            if not ok:
                return None, f"{env_var} invalid: {info}"
            return cand, ""
    return native_root / spec.pkg_dir, ""


def _resolve_bridge_file(
    lib_name: str,
    bridge_subdir: str,
    pkg_dir: Path,
    native_root: Path,
    forge: Path | None,
    *,
    env: dict[str, str],
    dir_env_var: str,
    file_env_var: str | None = None,
    extra_pkg_subdirs: tuple[str, ...] = ("lib",),
) -> tuple[Path | None, list[str], str]:
    """Locate a C-ABI bridge .so under configured native/bridge dirs. Returns (path, searched, error)."""
    searched: list[str] = []
    if file_env_var:
        raw_file = env.get(file_env_var, "").strip()
        if raw_file:
            p = Path(raw_file).expanduser()
            searched.append(str(p))
            if not p.is_file():
                return None, searched, f"{file_env_var}={raw_file!r} not found"
            return p, searched, ""
    raw_dir = env.get(dir_env_var, "").strip()
    if raw_dir:
        base_dir = Path(raw_dir).expanduser()
        if not base_dir.is_absolute():
            anchor = forge if forge is not None else native_root.parent
            try:
                rel = _validate_rel_path(dir_env_var, raw_dir)
            except SmokeConfigError as exc:
                return None, searched, str(exc)
            base_dir = anchor / rel
        cand = base_dir / lib_name
        searched.append(str(cand))
        if not cand.is_file():
            return None, searched, f"{dir_env_var} missing {lib_name} at {cand}"
        return cand, searched, ""

    candidates: list[tuple[Path, Path]] = [
        (native_root, native_root / "bridges" / bridge_subdir / lib_name),
    ]
    if forge is not None:
        forge_native = forge / "shared" / "native"
        if forge_native.resolve() != native_root.resolve():
            candidates.append((forge_native, forge_native / "bridges" / bridge_subdir / lib_name))
    for sub in extra_pkg_subdirs:
        candidates.append((pkg_dir, pkg_dir / sub / lib_name))

    for confine_root, cand in candidates:
        searched.append(str(cand))
        try:
            cand.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            return None, searched, f"cannot inspect {cand}: {exc}"
        ok, info = _is_confined_path(confine_root, cand)
        if not ok:
            return None, searched, f"bridge confinement violation: {info}"
        return cand, searched, ""

    return None, searched, f"{lib_name} not found (searched: {', '.join(searched)})"


def _resolve_bridge_candidates(
    candidates: tuple[tuple[str, str], ...],
    pkg_dir: Path,
    native_root: Path,
    forge: Path | None,
    *,
    env: dict[str, str],
    dir_env_var: str,
    file_env_var: str | None = None,
    extra_pkg_subdirs: tuple[str, ...] = ("lib",),
) -> tuple[Path | None, list[str], str]:
    """Locate a bridge trying canonical sealed names before legacy names.

    Order: explicit file override, explicit dir override (each name in order), then every
    `(subdir, name)` pair under native_root/forge `bridges/`, then the SDK package subdirs.
    Confinement violations fail closed immediately instead of falling through to a legacy name.
    """
    names: list[str] = []
    for _sub, name in candidates:
        if name not in names:
            names.append(name)
    if file_env_var and env.get(file_env_var, "").strip():
        sub, name = candidates[0]
        return _resolve_bridge_file(
            name, sub, pkg_dir, native_root, forge, env=env, dir_env_var=dir_env_var, file_env_var=file_env_var
        )
    searched: list[str] = []
    if env.get(dir_env_var, "").strip():
        errors: list[str] = []
        for name in names:
            path, s, err = _resolve_bridge_file(
                name, candidates[0][0], pkg_dir, native_root, forge, env=env, dir_env_var=dir_env_var
            )
            searched.extend(s)
            if path is not None:
                return path, searched, ""
            errors.append(err)
        return None, searched, "; ".join(errors)

    roots: list[Path] = [native_root]
    if forge is not None:
        forge_native = forge / "shared" / "native"
        if forge_native.resolve() != native_root.resolve():
            roots.append(forge_native)
    ordered: list[tuple[Path, Path]] = []
    for sub, name in candidates:
        for base in roots:
            ordered.append((base, base / "bridges" / sub / name))
    for name in names:
        for sub in extra_pkg_subdirs:
            ordered.append((pkg_dir, pkg_dir / sub / name))

    for confine_root, cand in ordered:
        searched.append(str(cand))
        try:
            cand.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            return None, searched, f"cannot inspect {cand}: {exc}"
        ok, info = _is_confined_path(confine_root, cand)
        if not ok:
            return None, searched, f"bridge confinement violation: {info}"
        return cand, searched, ""
    return None, searched, f"{' / '.join(names)} not found (searched: {', '.join(searched)})"


def _read_bridge_seal(bridge_path: Path) -> dict[str, Any] | None:
    """Return the sealed-bridge metadata next to bridge_path (report-only), or None if absent/invalid."""
    seal = bridge_path.parent / ".broadsword-bridge.json"
    try:
        data = json.loads(seal.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    files = data.get("files_sha256")
    return {
        "sdk_id": data.get("sdk_id"),
        "sdk_version": data.get("sdk_version"),
        "sealed_digest": files.get(bridge_path.name) if isinstance(files, dict) else None,
    }


def _probe_env(base_env: dict[str, str], native_root: Path, sdk_root: Path) -> dict[str, str]:
    env = dict(base_env)
    env["FORGE_NATIVE_ROOT"] = str(native_root)
    env["BROADSWORD_SDK_PREFIX"] = str(sdk_root)
    return env


def probe_studio_smoke_session(
    studio_bin: Path | None,
    searched: list[str],
    *,
    frames: int,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    if studio_bin is None:
        return ProbeResult(
            id="studio.smoke_session",
            category="studio",
            status="fail",
            duration_ms=int((time.monotonic() - t0) * 1000),
            detail=f"missing broadsword-studio binary (searched: {', '.join(searched) or 'none'})",
        )
    rc, stdout, stderr, err_tag = _run_subprocess(
        [str(studio_bin), "--smoke-frames", str(frames)],
        env=env,
        timeout=timeout,
    )
    dt_ms = int((time.monotonic() - t0) * 1000)
    if err_tag is not None:
        return ProbeResult("studio.smoke_session", "studio", "fail", dt_ms, err_tag)
    if rc != 0:
        msg = stderr.strip() or stdout.strip() or f"exit {rc}"
        return ProbeResult("studio.smoke_session", "studio", "fail", dt_ms, f"exit {rc}: {msg}")
    parsed, err = parse_studio_smoke_output(stdout)
    if parsed is None:
        return ProbeResult("studio.smoke_session", "studio", "fail", dt_ms, f"{err}; stdout={stdout.strip()[:200]!r}")

    expected_studios = min(frames, len(STUDIO_MODES))
    min_hashes = min(frames, 4)
    failures: list[str] = []
    if parsed["frames"] != frames:
        failures.append(f"frames={parsed['frames']} != {frames}")
    if parsed["studios"] < expected_studios:
        failures.append(f"studios={parsed['studios']} < {expected_studios}")
    if parsed["distinct_hashes"] < min_hashes:
        failures.append(f"distinct_hashes={parsed['distinct_hashes']} < {min_hashes}")
    if parsed["core_copies"] != 0:
        failures.append(f"core_copies={parsed['core_copies']} != 0")
    if parsed["sculpt_refits"] < 1:
        failures.append(f"sculpt_refits={parsed['sculpt_refits']} < 1")
    if failures:
        return ProbeResult("studio.smoke_session", "studio", "fail", dt_ms, "; ".join(failures), metrics=parsed)

    detail = (
        f"frames={parsed['frames']} studios={parsed['studios']}/9 distinct_hashes={parsed['distinct_hashes']} "
        f"core_copies={parsed['core_copies']} sculpt_refits={parsed['sculpt_refits']} "
        f"gpu={str(parsed['gpu']).lower()} window={parsed['window']} presenter={parsed['presenter_mode']}"
    )
    return ProbeResult("studio.smoke_session", "studio", "pass", dt_ms, detail, metrics=parsed)


def _run_single_studio_script(
    studio_bin: Path,
    sid: str,
    node: str,
    expected_mode: str,
    *,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix=f"bs-smoke-{sid}-") as tmp:
        script_file = Path(tmp) / f"{sid}.bs"
        script_file.write_text(
            f"run_studio {sid}\nquery mode\nquery asset_count\nquery core_copies\n",
            encoding="utf-8",
        )
        rc, stdout, stderr, err_tag = _run_subprocess(
            [str(studio_bin), "--script", str(script_file)],
            env=env,
            timeout=timeout,
        )
    dt_ms = int((time.monotonic() - t0) * 1000)
    probe_id = f"studio.{sid}"
    if err_tag is not None:
        return ProbeResult(probe_id, "studio", "fail", dt_ms, err_tag, metrics={"node": node})
    if rc != 0:
        msg = stderr.strip() or stdout.strip() or f"exit {rc}"
        return ProbeResult(probe_id, "studio", "fail", dt_ms, f"exit {rc}: {msg}", metrics={"node": node})
    parsed, err = parse_studio_script_output(stdout)
    if parsed is None:
        return ProbeResult(probe_id, "studio", "fail", dt_ms, err, metrics={"node": node})
    q = dict(parsed["queries"])
    mode = q.get("mode", "")
    try:
        asset_count = int(q.get("asset_count", "-1"))
        core_copies = int(q.get("core_copies", "-1"))
    except ValueError:
        return ProbeResult(probe_id, "studio", "fail", dt_ms, f"non-integer query output: {q}", metrics={"node": node})
    metrics = {"node": node, "mode": mode, "asset_count": asset_count, "core_copies": core_copies}
    if mode != expected_mode:
        return ProbeResult(probe_id, "studio", "fail", dt_ms, f"mode={mode!r} != expected {expected_mode!r}", metrics=metrics)
    if asset_count < 1:
        return ProbeResult(probe_id, "studio", "fail", dt_ms, f"asset_count={asset_count} < 1", metrics=metrics)
    if core_copies != 0 or parsed["core_copies"] != 0:
        return ProbeResult(probe_id, "studio", "fail", dt_ms, f"core_copies={core_copies} != 0", metrics=metrics)
    return ProbeResult(
        probe_id,
        "studio",
        "pass",
        dt_ms,
        f"node={node} mode={mode} asset_count={asset_count} core_copies={core_copies}",
        metrics=metrics,
    )


def probe_studio_modes(
    studio_bin: Path | None,
    searched: list[str],
    selected_ids: set[str],
    *,
    env: dict[str, str],
    timeout: int,
) -> list[ProbeResult]:
    """Probe selected Studio modes; batches all selected modes in one --script call with per-mode fallback."""
    chosen = [m for m in STUDIO_MODES if f"studio.{m[0]}" in selected_ids]
    if not chosen:
        return []
    if studio_bin is None:
        msg = f"missing broadsword-studio binary (searched: {', '.join(searched) or 'none'})"
        return [
            ProbeResult(f"studio.{sid}", "studio", "fail", 0, msg, metrics={"node": node})
            for sid, node, _, _ in chosen
        ]

    if len(chosen) == 1:
        sid, node, expected_mode, _ = chosen[0]
        return [_run_single_studio_script(studio_bin, sid, node, expected_mode, env=env, timeout=timeout)]

    # Fast path: run all chosen studios in one broadsword-studio --script invocation.
    t0 = time.monotonic()
    lines: list[str] = []
    for sid, _, _, _ in chosen:
        lines.extend((f"run_studio {sid}", "query mode", "query asset_count", "query core_copies"))
    with tempfile.TemporaryDirectory(prefix="bs-smoke-all-studios-") as tmp:
        script_file = Path(tmp) / "all_studios.bs"
        script_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        rc, stdout, _stderr, err_tag = _run_subprocess(
            [str(studio_bin), "--script", str(script_file)],
            env=env,
            timeout=timeout,
        )
    total_ms = int((time.monotonic() - t0) * 1000)

    if err_tag is None and rc == 0:
        parsed, _err = parse_studio_script_output(stdout)
        if (
            parsed is not None
            and parsed["cmds"] == 4 * len(chosen)
            and parsed["core_copies"] == 0
            and len(parsed["queries"]) == 3 * len(chosen)
        ):
            results: list[ProbeResult] = []
            per_ms = max(1, total_ms // len(chosen))
            all_valid = True
            for idx, (sid, node, expected_mode, _title) in enumerate(chosen):
                chunk = parsed["queries"][idx * 3 : (idx + 1) * 3]
                if [k for k, _ in chunk] != ["mode", "asset_count", "core_copies"]:
                    all_valid = False
                    break
                mode = chunk[0][1]
                try:
                    asset_count = int(chunk[1][1])
                    core_copies = int(chunk[2][1])
                except ValueError:
                    all_valid = False
                    break
                metrics = {
                    "node": node,
                    "mode": mode,
                    "asset_count": asset_count,
                    "core_copies": core_copies,
                    "batched": True,
                }
                if mode == expected_mode and asset_count >= 1 and core_copies == 0:
                    results.append(
                        ProbeResult(
                            f"studio.{sid}",
                            "studio",
                            "pass",
                            per_ms,
                            f"node={node} mode={mode} asset_count={asset_count} core_copies={core_copies}",
                            metrics=metrics,
                        )
                    )
                else:
                    results.append(
                        ProbeResult(
                            f"studio.{sid}",
                            "studio",
                            "fail",
                            per_ms,
                            f"node={node} mode={mode!r} (expected {expected_mode!r}) asset_count={asset_count} core_copies={core_copies}",
                            metrics=metrics,
                        )
                    )
            if all_valid:
                return results

    # Fallback: isolate each studio in its own process so exact failing studios are reported.
    return [
        _run_single_studio_script(studio_bin, sid, node, expected_mode, env=env, timeout=timeout)
        for sid, node, expected_mode, _ in chosen
    ]


def probe_broadsword_game(
    game_bin: Path | None,
    searched: list[str],
    *,
    frames: int,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    if game_bin is None:
        return ProbeResult(
            id="binary.broadsword_game",
            category="binary",
            status="fail",
            duration_ms=int((time.monotonic() - t0) * 1000),
            detail=f"missing broadsword-game binary (searched: {', '.join(searched) or 'none'})",
        )
    rc, stdout, stderr, err_tag = _run_subprocess(
        [str(game_bin), "--smoke-frames", str(frames)],
        env=env,
        timeout=timeout,
    )
    dt_ms = int((time.monotonic() - t0) * 1000)
    if err_tag is not None:
        return ProbeResult("binary.broadsword_game", "binary", "fail", dt_ms, err_tag)
    if rc != 0:
        msg = stderr.strip() or stdout.strip() or f"exit {rc}"
        return ProbeResult("binary.broadsword_game", "binary", "fail", dt_ms, f"exit {rc}: {msg}")
    parsed, err = parse_game_smoke_output(stdout)
    if parsed is None:
        return ProbeResult("binary.broadsword_game", "binary", "fail", dt_ms, f"{err}; stdout={stdout.strip()[:200]!r}")
    if parsed["frames"] != frames:
        return ProbeResult(
            "binary.broadsword_game",
            "binary",
            "fail",
            dt_ms,
            f"frames={parsed['frames']} != {frames}",
            metrics=parsed,
        )
    if parsed["adaptive_tris"] <= 0:
        return ProbeResult(
            "binary.broadsword_game",
            "binary",
            "fail",
            dt_ms,
            f"adaptive_tris={parsed['adaptive_tris']} <= 0",
            metrics=parsed,
        )
    detail = (
        f"frames={parsed['frames']} score={parsed.get('score', '?')} "
        f"adaptive_tris={parsed['adaptive_tris']} drones_moved={parsed['drones_moved']} "
        f"window={parsed['window']}"
    )
    return ProbeResult("binary.broadsword_game", "binary", "pass", dt_ms, detail, metrics=parsed)


def probe_habit_player(
    habit_bin: Path | None,
    searched: list[str],
    *,
    package_habit_bin: Path | None,
    habit_source: Path | None,
    habit_package: Path | None,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    if habit_bin is None:
        return ProbeResult(
            id="binary.habit_player",
            category="binary",
            status="fail",
            duration_ms=int((time.monotonic() - t0) * 1000),
            detail=f"missing habit-player binary (searched: {', '.join(searched) or 'none'})",
        )

    # 1. Always verify binary launches cleanly and fails closed on an empty package dir.
    with tempfile.TemporaryDirectory(prefix="bs-smoke-habit-") as tmp:
        empty_dir = Path(tmp) / "empty"
        empty_dir.mkdir()
        rc, stdout, stderr, err_tag = _run_subprocess(
            [str(habit_bin), "--verify", str(empty_dir)],
            env=env,
            timeout=timeout,
        )
        combined = (stdout + "\n" + stderr).strip()
        if err_tag is not None:
            return ProbeResult("binary.habit_player", "binary", "fail", int((time.monotonic() - t0) * 1000), err_tag)
        if rc is None or rc < 0:
            return ProbeResult(
                "binary.habit_player",
                "binary",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"habit-player terminated by signal {-rc if rc else '?'}: {combined[:200]}",
            )
        low = combined.lower()
        if any(marker in low for marker in _LOADER_ERROR_MARKERS):
            return ProbeResult(
                "binary.habit_player",
                "binary",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"loader failure: {combined[:200]}",
            )
        if rc == 0:
            return ProbeResult(
                "binary.habit_player",
                "binary",
                "fail",
                int((time.monotonic() - t0) * 1000),
                "habit-player --verify accepted an empty directory (did not fail closed)",
            )
        if "level.habit" not in combined:
            return ProbeResult(
                "binary.habit_player",
                "binary",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"unexpected --verify failure on empty dir (exit {rc}): {combined[:200]}",
            )

        # 2. If an explicit package dir was given, verify it.
        if habit_package is not None:
            rc2, out2, err2, tag2 = _run_subprocess(
                [str(habit_bin), "--verify", str(habit_package)],
                env=env,
                timeout=timeout,
            )
            dt_ms = int((time.monotonic() - t0) * 1000)
            if tag2 is not None or rc2 != 0:
                msg = tag2 or (err2.strip() or out2.strip() or f"exit {rc2}")
                return ProbeResult("binary.habit_player", "binary", "fail", dt_ms, f"--verify {habit_package}: {msg}")
            return ProbeResult(
                "binary.habit_player",
                "binary",
                "pass",
                dt_ms,
                f"fail-closed empty check ok; --verify {habit_package} ok ({out2.strip()[:120]})",
                metrics={"mode": "verify_package", "binary": str(habit_bin)},
            )

        # 3. If a Habit source dir or package_habit example is available, test pack + verify + replay.
        src_dir = habit_source
        if src_dir is None and package_habit_bin is not None:
            gen_dir = Path(tmp) / "source"
            rc_g, out_g, err_g, tag_g = _run_subprocess(
                [str(package_habit_bin), str(gen_dir)],
                env=env,
                timeout=timeout,
            )
            if tag_g is not None or rc_g != 0:
                dt_ms = int((time.monotonic() - t0) * 1000)
                msg = tag_g or (err_g.strip() or out_g.strip() or f"exit {rc_g}")
                return ProbeResult("binary.habit_player", "binary", "fail", dt_ms, f"package_habit failed: {msg}")
            src_dir = gen_dir

        if src_dir is not None:
            pkg_dir = Path(tmp) / "portable"
            rc_p, out_p, err_p, tag_p = _run_subprocess(
                [str(habit_bin), "pack", str(src_dir), str(pkg_dir)],
                env=env,
                timeout=timeout,
            )
            if tag_p is not None or rc_p != 0:
                dt_ms = int((time.monotonic() - t0) * 1000)
                msg = tag_p or (err_p.strip() or out_p.strip() or f"exit {rc_p}")
                return ProbeResult("binary.habit_player", "binary", "fail", dt_ms, f"pack failed: {msg}")
            packaged_exe = pkg_dir / "habit-player"
            if not _is_executable_file(packaged_exe):
                dt_ms = int((time.monotonic() - t0) * 1000)
                return ProbeResult(
                    "binary.habit_player",
                    "binary",
                    "fail",
                    dt_ms,
                    f"packaged {packaged_exe} missing or lacks executable permission",
                )
            rc_v, out_v, err_v, tag_v = _run_subprocess(
                [str(habit_bin), "--verify", str(pkg_dir)],
                env=env,
                timeout=timeout,
            )
            if tag_v is not None or rc_v != 0:
                dt_ms = int((time.monotonic() - t0) * 1000)
                msg = tag_v or (err_v.strip() or out_v.strip() or f"exit {rc_v}")
                return ProbeResult("binary.habit_player", "binary", "fail", dt_ms, f"--verify packed failed: {msg}")
            cap_dir = Path(tmp) / "capture"
            rc_r, out_r, err_r, tag_r = _run_subprocess(
                [str(packaged_exe), "--replay", str(cap_dir)],
                cwd=pkg_dir,
                env=env,
                timeout=timeout,
            )
            dt_ms = int((time.monotonic() - t0) * 1000)
            if tag_r is not None or rc_r != 0:
                msg = tag_r or (err_r.strip() or out_r.strip() or f"exit {rc_r}")
                return ProbeResult("binary.habit_player", "binary", "fail", dt_ms, f"--replay failed: {msg}")
            return ProbeResult(
                "binary.habit_player",
                "binary",
                "pass",
                dt_ms,
                f"pack + exec-bit + verify + replay ok ({out_v.strip()[:120]})",
                metrics={"mode": "pack_verify_replay", "binary": str(habit_bin)},
            )

    dt_ms = int((time.monotonic() - t0) * 1000)
    return ProbeResult(
        "binary.habit_player",
        "binary",
        "pass",
        dt_ms,
        "executable ok; --verify fails closed on missing level.habit (pass --habit-source or build package_habit for full pack/replay)",
        metrics={"mode": "cli_fail_closed", "binary": str(habit_bin)},
    )


def probe_ffmpeg(
    native_root: Path,
    manifest: dict[str, LinuxPackageSpec],
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    spec = manifest.get("ffmpeg-lgpl")
    if spec is None:
        return ProbeResult("native.ffmpeg", "native", "fail", 0, "ffmpeg-lgpl missing from Linux manifest")
    pkg_dir, err = _resolve_package_dir(
        native_root, spec, "FORGE_FFMPEG_DIR", root=root, explicit_native_root=explicit_native_root, env=env
    )
    if pkg_dir is None:
        return ProbeResult("native.ffmpeg", "native", "fail", int((time.monotonic() - t0) * 1000), err)
    problems = _check_sdk_tree(pkg_dir, spec)
    if problems:
        return ProbeResult(
            "native.ffmpeg",
            "native",
            "fail",
            int((time.monotonic() - t0) * 1000),
            f"SDK incomplete at {pkg_dir}: {'; '.join(problems[:3])}",
        )

    lib_dir = pkg_dir / "lib"
    cmd_env = dict(env)
    prev_ld = cmd_env.get("LD_LIBRARY_PATH", "")
    cmd_env["LD_LIBRARY_PATH"] = f"{lib_dir}:{prev_ld}" if prev_ld else str(lib_dir)

    version_line = ""
    for check_cmd in spec.health_checks:
        exe = pkg_dir / check_cmd[0]
        rc, out, stderr, tag = _run_subprocess([str(exe), *check_cmd[1:]], env=cmd_env, timeout=timeout)
        if tag is not None or rc != 0:
            msg = tag or (stderr.strip() or out.strip() or f"exit {rc}")
            return ProbeResult(
                "native.ffmpeg",
                "native",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"{check_cmd[0]} failed: {msg}",
            )
        if "--enable-gpl" in out:
            return ProbeResult(
                "native.ffmpeg",
                "native",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"{check_cmd[0]} reports --enable-gpl (LGPL-only required)",
            )
        if not version_line and out.strip():
            version_line = out.splitlines()[0].strip()

    dl_script = (
        "import ctypes, json, sys\n"
        "lib_dir = sys.argv[1]\n"
        "res = {}\n"
        "for lib_name, sym in [('libavutil.so.61', 'avutil_version'), "
        "('libavcodec.so.63', 'avcodec_version'), ('libavformat.so.63', 'avformat_version')]:\n"
        "    lib = ctypes.CDLL(lib_dir + '/' + lib_name)\n"
        "    fn = getattr(lib, sym)\n"
        "    fn.restype = ctypes.c_uint\n"
        "    v = int(fn())\n"
        "    res[sym] = f'{(v >> 16) & 0xff}.{(v >> 8) & 0xff}.{v & 0xff}'\n"
        "print(json.dumps({'ok': True, 'versions': res}))\n"
    )
    ok, data, dl_err = _run_dlopen_probe(dl_script, [str(lib_dir)], env_extra={"LD_LIBRARY_PATH": cmd_env["LD_LIBRARY_PATH"]}, timeout=timeout)
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("native.ffmpeg", "native", "fail", dt_ms, dl_err)
    versions = data.get("versions", {})
    detail = (
        f"{version_line or 'ffmpeg ' + spec.version}; LGPL ok; "
        f"avcodec={versions.get('avcodec_version')} avformat={versions.get('avformat_version')} "
        f"avutil={versions.get('avutil_version')}"
    )
    return ProbeResult("native.ffmpeg", "native", "pass", dt_ms, detail, metrics={"path": str(pkg_dir), "versions": versions})


def probe_ocio(
    native_root: Path,
    manifest: dict[str, LinuxPackageSpec],
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
    timeout: int,
) -> tuple[ProbeResult, Path | None]:
    t0 = time.monotonic()
    spec = manifest.get("opencolorio")
    if spec is None:
        return ProbeResult("native.ocio", "native", "fail", 0, "opencolorio missing from Linux manifest"), None
    pkg_dir, err = _resolve_package_dir(
        native_root, spec, "FORGE_OCIO_DIR", root=root, explicit_native_root=explicit_native_root, env=env
    )
    if pkg_dir is None:
        return ProbeResult("native.ocio", "native", "fail", int((time.monotonic() - t0) * 1000), err), None
    problems = _check_sdk_tree(pkg_dir, spec)
    if problems:
        return (
            ProbeResult(
                "native.ocio",
                "native",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"SDK incomplete at {pkg_dir}: {'; '.join(problems[:3])}",
            ),
            pkg_dir,
        )

    lib_dir = pkg_dir / "lib"
    cmd_env = dict(env)
    prev_ld = cmd_env.get("LD_LIBRARY_PATH", "")
    cmd_env["LD_LIBRARY_PATH"] = f"{lib_dir}:{prev_ld}" if prev_ld else str(lib_dir)

    ocio_builtin = "ocio://studio-config-v5.0.0_aces-v2.1_ocio-v2.6"
    rc, out, stderr, tag = _run_subprocess(
        [str(pkg_dir / "bin" / "ociocheck"), "-i", ocio_builtin],
        env=cmd_env,
        timeout=timeout,
    )
    if tag is not None or rc != 0:
        msg = tag or (stderr.strip() or out.strip() or f"exit {rc}")
        return ProbeResult("native.ocio", "native", "fail", int((time.monotonic() - t0) * 1000), f"ociocheck failed: {msg}"), pkg_dir

    dl_script = (
        "import ctypes, json, sys\n"
        "ctypes.CDLL(sys.argv[1])\n"
        "print(json.dumps({'ok': True}))\n"
    )
    runtime_so = lib_dir / "libOpenColorIO.so.2.6"
    ok, _data, dl_err = _run_dlopen_probe(dl_script, [str(runtime_so)], env_extra={"LD_LIBRARY_PATH": cmd_env["LD_LIBRARY_PATH"]}, timeout=timeout)
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("native.ocio", "native", "fail", dt_ms, dl_err), pkg_dir
    return (
        ProbeResult(
            "native.ocio",
            "native",
            "pass",
            dt_ms,
            f"SDK {spec.version} ok; libOpenColorIO.so.2.6 loaded; ociocheck ({ocio_builtin}) ok",
            metrics={"path": str(pkg_dir), "version": spec.version, "builtin_config": ocio_builtin},
        ),
        pkg_dir,
    )


def probe_ocio_bridge(
    ocio_dir: Path | None,
    native_root: Path,
    forge: Path | None,
    *,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    if ocio_dir is None or not (ocio_dir / "lib" / "libOpenColorIO.so.2.6").exists():
        return ProbeResult(
            "native.ocio_bridge",
            "native",
            "fail",
            int((time.monotonic() - t0) * 1000),
            "OCIO runtime libOpenColorIO.so.2.6 unavailable",
        )
    bridge_path, _searched, err = _resolve_bridge_file(
        "libocio_c_bridge.so",
        "opencolorio",
        ocio_dir,
        native_root,
        forge,
        env=env,
        dir_env_var="FORGE_OCIO_BRIDGE_DIR",
    )
    if bridge_path is None:
        return ProbeResult("native.ocio_bridge", "native", "fail", int((time.monotonic() - t0) * 1000), err)

    dl_script = (
        "import ctypes, json, sys\n"
        "ctypes.CDLL(sys.argv[1], mode=ctypes.RTLD_GLOBAL)\n"
        "bridge = ctypes.CDLL(sys.argv[2])\n"
        "fn = bridge.bsw_ocio_version\n"
        "fn.restype = ctypes.c_char_p\n"
        "raw = fn()\n"
        "ver = raw.decode('utf-8', 'replace') if raw else ''\n"
        "print(json.dumps({'ok': bool(ver), 'version': ver}))\n"
    )
    lib_dir = ocio_dir / "lib"
    ok, data, dl_err = _run_dlopen_probe(
        dl_script,
        [str(lib_dir / "libOpenColorIO.so.2.6"), str(bridge_path)],
        env_extra={"LD_LIBRARY_PATH": str(lib_dir)},
        timeout=timeout,
    )
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("native.ocio_bridge", "native", "fail", dt_ms, dl_err)
    ver = str(data.get("version", ""))
    if not ver.startswith("2.6."):
        return ProbeResult(
            "native.ocio_bridge",
            "native",
            "fail",
            dt_ms,
            f"unexpected bsw_ocio_version={ver!r} (expected 2.6.x)",
            metrics={"bridge": str(bridge_path), "version": ver},
        )
    return ProbeResult(
        "native.ocio_bridge",
        "native",
        "pass",
        dt_ms,
        f"libocio_c_bridge.so loaded; bsw_ocio_version={ver}",
        metrics={"bridge": str(bridge_path), "version": ver},
    )


def probe_occt(
    native_root: Path,
    manifest: dict[str, LinuxPackageSpec],
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
    timeout: int,
) -> tuple[ProbeResult, Path | None]:
    t0 = time.monotonic()
    spec = manifest.get("occt")
    if spec is None:
        return ProbeResult("native.occt", "native", "fail", 0, "occt missing from Linux manifest"), None
    pkg_dir, err = _resolve_package_dir(
        native_root, spec, "FORGE_OCCT_DIR", root=root, explicit_native_root=explicit_native_root, env=env
    )
    if pkg_dir is None:
        return ProbeResult("native.occt", "native", "fail", int((time.monotonic() - t0) * 1000), err), None
    problems = _check_sdk_tree(pkg_dir, spec)
    if problems:
        return (
            ProbeResult(
                "native.occt",
                "native",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"SDK incomplete at {pkg_dir}: {'; '.join(problems[:3])}",
            ),
            pkg_dir,
        )

    lib_dir = pkg_dir / "lib"
    dl_script = (
        "import ctypes, json, sys\n"
        "lib_dir = sys.argv[1]\n"
        "ctypes.CDLL(lib_dir + '/libTKernel.so.8.0', mode=ctypes.RTLD_GLOBAL)\n"
        "ctypes.CDLL(lib_dir + '/libTKDESTEP.so.8.0')\n"
        "print(json.dumps({'ok': True}))\n"
    )
    ok, _data, dl_err = _run_dlopen_probe(dl_script, [str(lib_dir)], env_extra={"LD_LIBRARY_PATH": str(lib_dir)}, timeout=timeout)
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("native.occt", "native", "fail", dt_ms, dl_err), pkg_dir
    return (
        ProbeResult(
            "native.occt",
            "native",
            "pass",
            dt_ms,
            f"SDK {spec.version} ok; libTKernel.so.8.0 & libTKDESTEP.so.8.0 loaded; XSTEP resources present",
            metrics={"path": str(pkg_dir), "version": spec.version},
        ),
        pkg_dir,
    )


def probe_occt_bridge(
    occt_dir: Path | None,
    native_root: Path,
    forge: Path | None,
    *,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    if occt_dir is None or not (occt_dir / "lib" / "libTKernel.so.8.0").exists():
        return ProbeResult(
            "native.occt_bridge",
            "native",
            "fail",
            int((time.monotonic() - t0) * 1000),
            "OCCT runtime libTKernel.so.8.0 unavailable",
        )
    bridge_path, _searched, err = _resolve_bridge_candidates(
        OCCT_BRIDGE_CANDIDATES,
        occt_dir,
        native_root,
        forge,
        env=env,
        dir_env_var="FORGE_OCCT_BRIDGE_DIR",
    )
    if bridge_path is None:
        return ProbeResult("native.occt_bridge", "native", "fail", int((time.monotonic() - t0) * 1000), err)

    dl_script = (
        "import ctypes, json, sys\n"
        "lib = ctypes.CDLL(sys.argv[1])\n"
        "fn = lib.bsw_occt_version\n"
        "fn.argtypes = [ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32)]\n"
        "fn.restype = ctypes.c_char_p\n"
        "maj, mn, mt = ctypes.c_int32(0), ctypes.c_int32(0), ctypes.c_int32(0)\n"
        "raw = fn(ctypes.byref(maj), ctypes.byref(mn), ctypes.byref(mt))\n"
        "ver = raw.decode('utf-8', 'replace') if raw else ''\n"
        "print(json.dumps({'ok': maj.value >= 8 and bool(ver), 'major': maj.value, 'minor': mn.value, 'maint': mt.value, 'version': ver}))\n"
    )
    lib_dir = occt_dir / "lib"
    ok, data, dl_err = _run_dlopen_probe(
        dl_script,
        [str(bridge_path)],
        env_extra={"LD_LIBRARY_PATH": str(lib_dir)},
        timeout=timeout,
    )
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("native.occt_bridge", "native", "fail", dt_ms, dl_err)
    return ProbeResult(
        "native.occt_bridge",
        "native",
        "pass",
        dt_ms,
        f"{bridge_path.name} loaded; bsw_occt_version={data.get('version')}",
        metrics={"bridge": str(bridge_path), "version": data.get("version"), "seal": _read_bridge_seal(bridge_path)},
    )


def probe_openusd(
    native_root: Path,
    manifest: dict[str, LinuxPackageSpec],
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
    timeout: int,
) -> tuple[ProbeResult, Path | None]:
    t0 = time.monotonic()
    spec = manifest.get("openusd-native")
    if spec is None:
        return ProbeResult("native.openusd", "native", "fail", 0, "openusd-native missing from Linux manifest"), None
    pkg_dir, err = _resolve_package_dir(
        native_root, spec, "FORGE_OPENUSD_DIR", root=root, explicit_native_root=explicit_native_root, env=env
    )
    if pkg_dir is None:
        return ProbeResult("native.openusd", "native", "fail", int((time.monotonic() - t0) * 1000), err), None
    problems = _check_sdk_tree(pkg_dir, spec)
    if problems:
        return (
            ProbeResult(
                "native.openusd",
                "native",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"SDK incomplete at {pkg_dir}: {'; '.join(problems[:3])}",
            ),
            pkg_dir,
        )

    plug_info = pkg_dir / "lib" / "usd" / "plugInfo.json"
    try:
        json.loads(plug_info.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return (
            ProbeResult(
                "native.openusd",
                "native",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"invalid plugInfo.json: {exc}",
            ),
            pkg_dir,
        )

    lib_dir = pkg_dir / "lib"
    dl_script = (
        "import ctypes, json, sys\n"
        "ctypes.CDLL(sys.argv[1])\n"
        "print(json.dumps({'ok': True}))\n"
    )
    ok, _data, dl_err = _run_dlopen_probe(
        dl_script,
        [str(lib_dir / "libusd_usd.so")],
        env_extra={"LD_LIBRARY_PATH": str(lib_dir)},
        timeout=timeout,
    )
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("native.openusd", "native", "fail", dt_ms, dl_err), pkg_dir
    return (
        ProbeResult(
            "native.openusd",
            "native",
            "pass",
            dt_ms,
            f"SDK {spec.version} ok; libusd_usd.so loaded; plugInfo.json valid",
            metrics={"path": str(pkg_dir), "version": spec.version},
        ),
        pkg_dir,
    )


def probe_openusd_bridge(
    openusd_dir: Path | None,
    native_root: Path,
    forge: Path | None,
    *,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    if openusd_dir is None or not (openusd_dir / "lib" / "libusd_usd.so").exists():
        return ProbeResult(
            "native.openusd_bridge",
            "native",
            "fail",
            int((time.monotonic() - t0) * 1000),
            "OpenUSD runtime libusd_usd.so unavailable",
        )
    bridge_path, _searched, err = _resolve_bridge_candidates(
        OPENUSD_BRIDGE_CANDIDATES,
        openusd_dir,
        native_root,
        forge,
        env=env,
        dir_env_var="FORGE_OPENUSD_BRIDGE_DIR",
        file_env_var="BSW_USD_BRIDGE_LIB",
        extra_pkg_subdirs=("lib", "bin"),
    )
    if bridge_path is None:
        return ProbeResult("native.openusd_bridge", "native", "fail", int((time.monotonic() - t0) * 1000), err)

    dl_script = (
        "import ctypes, json, sys\n"
        "lib = ctypes.CDLL(sys.argv[1])\n"
        "fn = lib.bsw_usd_abi_version\n"
        "fn.restype = ctypes.c_uint32\n"
        "abi = int(fn())\n"
        "print(json.dumps({'ok': abi > 0, 'abi_version': abi}))\n"
    )
    lib_dir = openusd_dir / "lib"
    ok, data, dl_err = _run_dlopen_probe(
        dl_script,
        [str(bridge_path)],
        env_extra={"LD_LIBRARY_PATH": str(lib_dir)},
        timeout=timeout,
    )
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("native.openusd_bridge", "native", "fail", dt_ms, dl_err)
    return ProbeResult(
        "native.openusd_bridge",
        "native",
        "pass",
        dt_ms,
        f"{bridge_path.name} loaded; bsw_usd_abi_version={data.get('abi_version')}",
        metrics={"bridge": str(bridge_path), "abi_version": data.get("abi_version"), "seal": _read_bridge_seal(bridge_path)},
    )


def probe_sdl3(
    native_root: Path,
    sdk_root: Path,
    *,
    env: dict[str, str],
    timeout: int,
) -> tuple[ProbeResult, Path | None]:
    t0 = time.monotonic()
    sdl_lib, _root, err = resolve_sdl3_library(native_root, sdk_root, env=env)
    if sdl_lib is None:
        return ProbeResult("native.sdl3", "native", "fail", int((time.monotonic() - t0) * 1000), err), None

    dl_script = (
        "import ctypes, json, sys\n"
        "lib = ctypes.CDLL(sys.argv[1])\n"
        "fn = lib.SDL_GetVersion\n"
        "fn.restype = ctypes.c_int\n"
        "v = int(fn())\n"
        "print(json.dumps({'ok': True, 'version_num': v, "
        "'version': f'{v // 1000000}.{(v // 1000) % 1000}.{v % 1000}'}))\n"
    )
    ok, data, dl_err = _run_dlopen_probe(dl_script, [str(sdl_lib)], timeout=timeout)
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("native.sdl3", "native", "fail", dt_ms, dl_err), None
    vnum = int(data.get("version_num", 0))
    ver = str(data.get("version", ""))
    if vnum < MIN_SDL_VERSION:
        return (
            ProbeResult(
                "native.sdl3",
                "native",
                "fail",
                dt_ms,
                f"SDL3 version {ver} ({vnum}) < minimum 3.2.0 ({MIN_SDL_VERSION})",
                metrics={"path": str(sdl_lib), "version": ver, "version_num": vnum},
            ),
            None,
        )
    return (
        ProbeResult(
            "native.sdl3",
            "native",
            "pass",
            dt_ms,
            f"libSDL3.so.0 loaded ({ver}) from {sdl_lib.parent}",
            metrics={"path": str(sdl_lib), "version": ver, "version_num": vnum},
        ),
        sdl_lib,
    )


def probe_audio_device(
    sdl_lib: Path | None,
    *,
    devicecheck_bin: Path | None,
    playback_bin: Path | None,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    if sdl_lib is None:
        return ProbeResult(
            "native.audio_device",
            "native",
            "fail",
            int((time.monotonic() - t0) * 1000),
            "SDL3 SDK unavailable; cannot initialize Linux audio-device backend",
        )

    audio_script = (
        "import ctypes, json, sys\n"
        "lib = ctypes.CDLL(sys.argv[1])\n"
        "lib.SDL_InitSubSystem.argtypes = [ctypes.c_uint32]\n"
        "lib.SDL_InitSubSystem.restype = ctypes.c_bool\n"
        "lib.SDL_QuitSubSystem.argtypes = [ctypes.c_uint32]\n"
        "lib.SDL_GetCurrentAudioDriver.restype = ctypes.c_char_p\n"
        "lib.SDL_GetError.restype = ctypes.c_char_p\n"
        "ok = bool(lib.SDL_InitSubSystem(0x10))\n"
        "if not ok:\n"
        "    err = lib.SDL_GetError()\n"
        "    print(json.dumps({'ok': False, 'error': err.decode('utf-8', 'replace') if err else 'SDL_InitSubSystem(audio) failed'}))\n"
        "else:\n"
        "    drv = lib.SDL_GetCurrentAudioDriver()\n"
        "    name = drv.decode('utf-8', 'replace') if drv else ''\n"
        "    lib.SDL_QuitSubSystem(0x10)\n"
        "    print(json.dumps({'ok': bool(name), 'driver': name}))\n"
    )

    ok, data, err = _run_dlopen_probe(audio_script, [str(sdl_lib)], timeout=timeout)
    used_dummy_fallback = False
    if not ok and not env.get("SDL_AUDIODRIVER"):
        ok2, data2, err2 = _run_dlopen_probe(
            audio_script, [str(sdl_lib)], env_extra={"SDL_AUDIODRIVER": "dummy"}, timeout=timeout
        )
        if ok2:
            ok, data, err = ok2, data2, ""
            used_dummy_fallback = True
        else:
            err = f"live audio init failed ({err}); dummy fallback failed ({err2})"
    if not ok:
        return ProbeResult("native.audio_device", "native", "fail", int((time.monotonic() - t0) * 1000), err)

    driver = str(data.get("driver", ""))
    details = [f"sdl3_audio_driver={driver}" + (" (dummy fallback)" if used_dummy_fallback else "")]
    metrics: dict[str, Any] = {
        "driver": driver,
        "dummy_fallback": used_dummy_fallback,
        "sdl_lib": str(sdl_lib),
    }

    # Optional built audio-device examples: run if present, fail closed if broken.
    example_env = dict(env)
    example_env["FORGE_SDL3_DIR"] = str(sdl_lib.parent)
    if devicecheck_bin is not None:
        rc, out, stderr, tag = _run_subprocess([str(devicecheck_bin), "--case", "synthetic"], env=example_env, timeout=timeout)
        if tag is not None or rc != 0 or "synthetic: PASS" not in out:
            msg = tag or (stderr.strip() or out.strip() or f"exit {rc}")
            return ProbeResult(
                "native.audio_device",
                "native",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"devicecheck --case synthetic failed: {msg[:200]}",
                metrics=metrics,
            )
        details.append("devicecheck(synthetic)=ok")
        metrics["devicecheck_synthetic"] = True

    if playback_bin is not None:
        pb_env = dict(example_env)
        pb_env["SDL_AUDIODRIVER"] = "dummy"
        rc, out, stderr, tag = _run_subprocess([str(playback_bin), "--play"], env=pb_env, timeout=timeout)
        if tag is not None or rc != 0 or "faults: []" not in out or "frames_written: 24000" not in out:
            msg = tag or (stderr.strip() or out.strip() or f"exit {rc}")
            return ProbeResult(
                "native.audio_device",
                "native",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"playback --play (dummy) failed: {msg[:200]}",
                metrics=metrics,
            )
        details.append("playback(dummy,24000f)=ok")
        metrics["playback_dummy"] = True

    dt_ms = int((time.monotonic() - t0) * 1000)
    return ProbeResult("native.audio_device", "native", "pass", dt_ms, "; ".join(details), metrics=metrics)


def probe_audio_inspect(
    devicecheck_bin: Path | None,
    sdl_lib: Path | None,
    *,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    """Optional GAP-04 `devicecheck --case inspect` (SDL3 endpoint listing)."""
    t0 = time.monotonic()
    if devicecheck_bin is None:
        return ProbeResult(
            "example.audio_inspect", "example", "skip", 0,
            "audio-device example devicecheck not built (cargo build --examples -p audio-device)",
        )
    if sdl_lib is None:
        return ProbeResult(
            "example.audio_inspect", "example", "fail", 0, "SDL3 SDK unavailable; devicecheck inspect needs libSDL3.so.0"
        )
    run_env = dict(env)
    run_env["FORGE_SDL3_DIR"] = str(sdl_lib.parent)
    # Headless by default so the result is deterministic; an explicit caller driver is honoured.
    if not (env.get("SDL_AUDIO_DRIVER", "").strip() or env.get("SDL_AUDIODRIVER", "").strip()):
        run_env["SDL_AUDIO_DRIVER"] = "dummy"
        run_env["SDL_AUDIODRIVER"] = "dummy"
    rc, out, stderr, tag = _run_subprocess([str(devicecheck_bin), "--case", "inspect"], env=run_env, timeout=timeout)
    dt_ms = int((time.monotonic() - t0) * 1000)
    combined = f"{out}\n{stderr}"
    if tag is None and rc == 2 and "usage:" in combined and "inspect: " not in combined:
        return ProbeResult(
            "example.audio_inspect", "example", "skip", dt_ms,
            "this devicecheck build has no --case inspect (pre-GAP-04); rebuild audio-device examples",
        )
    if tag is not None or rc != 0 or "inspect: PASS" not in combined:
        msg = tag or (stderr.strip() or out.strip() or f"exit {rc}")
        return ProbeResult(
            "example.audio_inspect", "example", "fail", dt_ms, f"devicecheck --case inspect failed: {msg[:240]}"
        )
    pass_line = next(ln.strip() for ln in combined.splitlines() if "inspect: PASS" in ln)
    endpoints = sum(1 for ln in combined.splitlines() if ln.startswith(("inspect playback", "inspect recording")))
    return ProbeResult(
        "example.audio_inspect", "example", "pass", dt_ms, f"{pass_line}; endpoints={endpoints}",
        metrics={
            "inspect": pass_line,
            "endpoints": endpoints,
            "driver": run_env.get("SDL_AUDIO_DRIVER") or run_env.get("SDL_AUDIODRIVER"),
        },
    )


def load_portable_spec(manifest_path: Path, pkg_id: str) -> LinuxPackageSpec | None:
    """Load a platform-independent (`platform = "any"`) package such as header-only `clap`.

    Such packages carry no `targets.linux-x86_64` table, so load_linux_manifest skips them.
    """
    try:
        data = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise SmokeConfigError(f"cannot read manifest {manifest_path}: {exc}") from exc
    for raw in data.get("packages", []):
        if not isinstance(raw, dict) or raw.get("id") != pkg_id:
            continue
        target = raw.get("targets", {}).get(TARGET_PLATFORM)
        source = target if isinstance(target, dict) else raw
        if not isinstance(target, dict) and raw.get("platform") != "any":
            return None
        rel_dir = _validate_rel_path(f"manifest package {pkg_id!r} rel_dir", raw.get("rel_dir"))
        return LinuxPackageSpec(
            id=pkg_id,
            rel_dir=rel_dir,
            pkg_dir=PurePosixPath(rel_dir).name,
            version=str(source.get("version", raw.get("version", ""))),
            required_paths=tuple(
                _validate_rel_path(f"{pkg_id} required_path", p) for p in source.get("required_paths", [])
            ),
            license_files=tuple(
                _validate_rel_path(f"{pkg_id} license_file", p)
                for p in source.get("license_files", [])
                if isinstance(p, str)
            ),
            health_checks=tuple(
                (_validate_rel_path(f"{pkg_id} health_check", cmd[0]), *cmd[1:])
                for cmd in source.get("health_checks", [])
                if isinstance(cmd, list) and cmd and all(isinstance(x, str) for x in cmd)
            ),
        )
    return None


def _sdk_preflight(
    probe_id: str,
    spec: LinuxPackageSpec | None,
    pkg_label: str,
    env_var: str,
    native_root: Path,
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
    t0: float,
) -> tuple[ProbeResult | None, Path | None]:
    """Shared SDK resolution + tree/license check. Returns (failure, pkg_dir)."""
    if spec is None:
        return ProbeResult(probe_id, "sdk", "fail", 0, f"{pkg_label} missing from Linux manifest"), None
    pkg_dir, err = _resolve_package_dir(
        native_root, spec, env_var, root=root, explicit_native_root=explicit_native_root, env=env
    )
    if pkg_dir is None:
        return ProbeResult(probe_id, "sdk", "fail", int((time.monotonic() - t0) * 1000), err), None
    problems = _check_sdk_tree(pkg_dir, spec)
    if problems:
        return (
            ProbeResult(
                probe_id,
                "sdk",
                "fail",
                int((time.monotonic() - t0) * 1000),
                f"SDK incomplete at {pkg_dir}: {'; '.join(problems[:3])}",
            ),
            pkg_dir,
        )
    return None, pkg_dir


def probe_proj_gdal(
    native_root: Path,
    manifest: dict[str, LinuxPackageSpec],
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    spec = manifest.get("proj-gdal")
    fail, pkg_dir = _sdk_preflight(
        "sdk.proj_gdal", spec, "proj-gdal", "FORGE_PROJ_GDAL_DIR", native_root,
        root=root, explicit_native_root=explicit_native_root, env=env, t0=t0,
    )
    if fail is not None:
        return fail
    assert spec is not None and pkg_dir is not None
    lib_dir = pkg_dir / "lib"
    dl_script = (
        "import ctypes, json, sys\n"
        "lib_dir = sys.argv[1]\n"
        "class PJ_INFO(ctypes.Structure):\n"
        "    _fields_ = [('major', ctypes.c_int), ('minor', ctypes.c_int), ('patch', ctypes.c_int),\n"
        "                ('release', ctypes.c_char_p), ('version', ctypes.c_char_p),\n"
        "                ('searchpath', ctypes.c_char_p), ('paths', ctypes.c_void_p), ('path_count', ctypes.c_size_t)]\n"
        "proj = ctypes.CDLL(lib_dir + '/libproj.so.25', mode=ctypes.RTLD_GLOBAL)\n"
        "proj.proj_info.restype = PJ_INFO\n"
        "info = proj.proj_info()\n"
        "gdal = ctypes.CDLL(lib_dir + '/libgdal.so.39')\n"
        "gdal.GDALVersionInfo.argtypes = [ctypes.c_char_p]\n"
        "gdal.GDALVersionInfo.restype = ctypes.c_char_p\n"
        "rel = gdal.GDALVersionInfo(b'RELEASE_NAME')\n"
        "gdal.GDALAllRegister()\n"
        "gdal.GDALGetDriverCount.restype = ctypes.c_int\n"
        "n = int(gdal.GDALGetDriverCount())\n"
        "gv = rel.decode('utf-8', 'replace') if rel else ''\n"
        "pv = f'{info.major}.{info.minor}.{info.patch}'\n"
        "print(json.dumps({'ok': bool(gv) and info.major > 0 and n > 0, 'proj': pv, 'gdal': gv, 'drivers': n}))\n"
    )
    ok, data, dl_err = _run_dlopen_probe(
        dl_script, [str(lib_dir)], env_extra={"LD_LIBRARY_PATH": str(lib_dir)}, timeout=timeout
    )
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("sdk.proj_gdal", "sdk", "fail", dt_ms, dl_err)
    metrics = {"path": str(pkg_dir), "proj": data.get("proj"), "gdal": data.get("gdal"), "drivers": data.get("drivers")}
    want_proj, want_gdal = (spec.version.split("-", 1) + [""])[:2] if "-" in spec.version else ("", spec.version)
    if (want_gdal and data.get("gdal") != want_gdal) or (want_proj and data.get("proj") != want_proj):
        return ProbeResult(
            "sdk.proj_gdal",
            "sdk",
            "fail",
            dt_ms,
            f"version mismatch: proj={data.get('proj')} gdal={data.get('gdal')} (manifest {spec.version})",
            metrics=metrics,
        )
    return ProbeResult(
        "sdk.proj_gdal",
        "sdk",
        "pass",
        dt_ms,
        f"SDK {spec.version} ok; PROJ {data.get('proj')} + GDAL {data.get('gdal')} loaded; {data.get('drivers')} GDAL drivers",
        metrics=metrics,
    )


def probe_lldb_dap(
    native_root: Path,
    manifest: dict[str, LinuxPackageSpec],
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    spec = manifest.get("lldb-dap")
    fail, pkg_dir = _sdk_preflight(
        "sdk.lldb_dap", spec, "lldb-dap", "FORGE_LLDB_DAP_DIR", native_root,
        root=root, explicit_native_root=explicit_native_root, env=env, t0=t0,
    )
    if fail is not None:
        return fail
    assert spec is not None and pkg_dir is not None
    cmd_env = dict(env)
    prev_ld = cmd_env.get("LD_LIBRARY_PATH", "")
    lib_dir = pkg_dir / "lib"
    cmd_env["LD_LIBRARY_PATH"] = f"{lib_dir}:{prev_ld}" if prev_ld else str(lib_dir)
    checks = spec.health_checks or (("bin/lldb-dap", "--version"),)
    ran: list[str] = []
    dap_line = ""
    for cmd in checks:
        exe = pkg_dir / cmd[0]
        rc, out, stderr, tag = _run_subprocess([str(exe), *cmd[1:]], env=cmd_env, timeout=timeout)
        text = f"{out}\n{stderr}"
        if tag is not None or rc != 0:
            msg = tag or (stderr.strip() or out.strip() or f"exit {rc}")
            return ProbeResult(
                "sdk.lldb_dap", "sdk", "fail", int((time.monotonic() - t0) * 1000),
                f"{' '.join(cmd)} failed: {msg[:200]}",
            )
        if spec.version and spec.version not in text:
            return ProbeResult(
                "sdk.lldb_dap", "sdk", "fail", int((time.monotonic() - t0) * 1000),
                f"{' '.join(cmd)} did not report version {spec.version}",
            )
        if cmd[0].endswith("lldb-dap") and not dap_line:
            dap_line = next((ln.strip() for ln in text.splitlines() if spec.version in ln), "")
        ran.append(PurePosixPath(cmd[0]).name)
    dt_ms = int((time.monotonic() - t0) * 1000)
    return ProbeResult(
        "sdk.lldb_dap",
        "sdk",
        "pass",
        dt_ms,
        f"SDK {spec.version} ok; --version ok for {', '.join(ran)}",
        metrics={"path": str(pkg_dir), "version": spec.version, "checks": ran, "lldb_dap": dap_line},
    )


_CLAP_VERSION_RE = re.compile(r"^\s*#\s*define\s+CLAP_VERSION_(MAJOR|MINOR|REVISION)\s+(\d+)\b", re.MULTILINE)


def probe_clap(
    native_root: Path,
    spec: LinuxPackageSpec | None,
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
) -> ProbeResult:
    t0 = time.monotonic()
    fail, pkg_dir = _sdk_preflight(
        "sdk.clap", spec, "clap", "FORGE_CLAP_DIR", native_root,
        root=root, explicit_native_root=explicit_native_root, env=env, t0=t0,
    )
    if fail is not None:
        return fail
    assert spec is not None and pkg_dir is not None
    header = pkg_dir / "include" / "clap" / "version.h"
    ok, info = _is_confined_path(pkg_dir, header)
    if not ok:
        return ProbeResult("sdk.clap", "sdk", "fail", int((time.monotonic() - t0) * 1000), f"version.h: {info}")
    try:
        text = Path(info).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return ProbeResult("sdk.clap", "sdk", "fail", int((time.monotonic() - t0) * 1000), f"cannot read version.h: {exc}")
    parts = {m.group(1): m.group(2) for m in _CLAP_VERSION_RE.finditer(text)}
    dt_ms = int((time.monotonic() - t0) * 1000)
    if set(parts) != {"MAJOR", "MINOR", "REVISION"}:
        return ProbeResult("sdk.clap", "sdk", "fail", dt_ms, "version.h lacks CLAP_VERSION_MAJOR/MINOR/REVISION")
    found = f"{parts['MAJOR']}.{parts['MINOR']}.{parts['REVISION']}"
    metrics = {"path": str(pkg_dir), "version": found}
    if spec.version and found != spec.version:
        return ProbeResult("sdk.clap", "sdk", "fail", dt_ms, f"CLAP headers report {found}, manifest {spec.version}", metrics=metrics)
    return ProbeResult("sdk.clap", "sdk", "pass", dt_ms, f"SDK {found} ok; header-only (version.h matches manifest)", metrics=metrics)


def _encode_version(version: str, scale: int) -> int | None:
    """`2.5.1` -> 20501 (scale=100) / `4.5.0` -> 40500. None if not a.b.c integers."""
    parts = version.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    a, b, c = (int(p) for p in parts)
    return (a * scale + b) * scale + c


def probe_oidn(
    native_root: Path,
    manifest: dict[str, LinuxPackageSpec],
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    spec = manifest.get("oidn")
    fail, pkg_dir = _sdk_preflight(
        "sdk.oidn", spec, "oidn", "FORGE_OIDN_DIR", native_root,
        root=root, explicit_native_root=explicit_native_root, env=env, t0=t0,
    )
    if fail is not None:
        return fail
    assert spec is not None and pkg_dir is not None
    lib_dir = pkg_dir / "lib"
    dl_script = (
        "import ctypes, json, sys\n"
        "lib = ctypes.CDLL(sys.argv[1])\n"
        "lib.oidnNewDevice.argtypes = [ctypes.c_int]\n"
        "lib.oidnNewDevice.restype = ctypes.c_void_p\n"
        "lib.oidnCommitDevice.argtypes = [ctypes.c_void_p]\n"
        "lib.oidnGetDeviceError.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_char_p)]\n"
        "lib.oidnGetDeviceError.restype = ctypes.c_int\n"
        "lib.oidnGetDeviceInt.argtypes = [ctypes.c_void_p, ctypes.c_char_p]\n"
        "lib.oidnGetDeviceInt.restype = ctypes.c_int\n"
        "lib.oidnReleaseDevice.argtypes = [ctypes.c_void_p]\n"
        "dev = lib.oidnNewDevice(1)\n"  # OIDN_DEVICE_TYPE_CPU
        "if not dev:\n"
        "    print(json.dumps({'ok': False, 'error': 'oidnNewDevice(CPU) returned NULL'})); sys.exit(0)\n"
        "lib.oidnCommitDevice(dev)\n"
        "msg = ctypes.c_char_p()\n"
        "code = int(lib.oidnGetDeviceError(dev, ctypes.byref(msg)))\n"
        "ver = int(lib.oidnGetDeviceInt(dev, b'version'))\n"
        "lib.oidnReleaseDevice(dev)\n"
        "err = msg.value.decode('utf-8', 'replace') if msg.value else ''\n"
        "print(json.dumps({'ok': code == 0 and ver > 0, 'version_num': ver, 'error': err or f'device error {code}'}))\n"
    )
    ok, data, dl_err = _run_dlopen_probe(
        dl_script, [str(lib_dir / "libOpenImageDenoise.so.2")], env_extra={"LD_LIBRARY_PATH": str(lib_dir)}, timeout=timeout
    )
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("sdk.oidn", "sdk", "fail", dt_ms, dl_err)
    vnum = int(data.get("version_num", 0))
    want = _encode_version(spec.version, 100)
    metrics = {"path": str(pkg_dir), "version_num": vnum}
    if want is not None and vnum != want:
        return ProbeResult("sdk.oidn", "sdk", "fail", dt_ms, f"OIDN device version {vnum} != manifest {spec.version} ({want})", metrics=metrics)
    return ProbeResult("sdk.oidn", "sdk", "pass", dt_ms, f"SDK {spec.version} ok; CPU device committed (version={vnum})", metrics=metrics)


def probe_embree(
    native_root: Path,
    manifest: dict[str, LinuxPackageSpec],
    *,
    root: Path,
    explicit_native_root: bool,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    t0 = time.monotonic()
    spec = manifest.get("embree")
    fail, pkg_dir = _sdk_preflight(
        "sdk.embree", spec, "embree", "FORGE_EMBREE_DIR", native_root,
        root=root, explicit_native_root=explicit_native_root, env=env, t0=t0,
    )
    if fail is not None:
        return fail
    assert spec is not None and pkg_dir is not None
    lib_dir = pkg_dir / "lib"
    dl_script = (
        "import ctypes, json, sys\n"
        "lib = ctypes.CDLL(sys.argv[1])\n"
        "lib.rtcNewDevice.argtypes = [ctypes.c_char_p]\n"
        "lib.rtcNewDevice.restype = ctypes.c_void_p\n"
        "lib.rtcGetDeviceProperty.argtypes = [ctypes.c_void_p, ctypes.c_int]\n"
        "lib.rtcGetDeviceProperty.restype = ctypes.c_ssize_t\n"
        "lib.rtcReleaseDevice.argtypes = [ctypes.c_void_p]\n"
        "dev = lib.rtcNewDevice(None)\n"
        "if not dev:\n"
        "    print(json.dumps({'ok': False, 'error': 'rtcNewDevice returned NULL'})); sys.exit(0)\n"
        "ver = int(lib.rtcGetDeviceProperty(dev, 0))\n"  # RTC_DEVICE_PROPERTY_VERSION
        "lib.rtcReleaseDevice(dev)\n"
        "print(json.dumps({'ok': ver > 0, 'version_num': ver}))\n"
    )
    ok, data, dl_err = _run_dlopen_probe(
        dl_script, [str(lib_dir / "libembree4.so.4")], env_extra={"LD_LIBRARY_PATH": str(lib_dir)}, timeout=timeout
    )
    dt_ms = int((time.monotonic() - t0) * 1000)
    if not ok:
        return ProbeResult("sdk.embree", "sdk", "fail", dt_ms, dl_err)
    vnum = int(data.get("version_num", 0))
    want = _encode_version(spec.version, 100)
    metrics = {"path": str(pkg_dir), "version_num": vnum}
    if want is not None and vnum != want:
        return ProbeResult("sdk.embree", "sdk", "fail", dt_ms, f"Embree device version {vnum} != manifest {spec.version} ({want})", metrics=metrics)
    return ProbeResult("sdk.embree", "sdk", "pass", dt_ms, f"SDK {spec.version} ok; rtcNewDevice ok (version={vnum})", metrics=metrics)


def probe_window_input(
    two_windows_bin: Path | None,
    latency_bin: Path | None,
    *,
    env: dict[str, str],
    timeout: int,
) -> ProbeResult:
    """Optional GAP-05 window-input examples. Skipped (not failed) when not built or no display."""
    t0 = time.monotonic()
    if two_windows_bin is None and latency_bin is None:
        return ProbeResult(
            "example.window_input", "example", "skip", 0,
            "window-input examples two_windows/latency not built (cargo build --examples -p window-input)",
        )
    if not (env.get("DISPLAY", "").strip() or env.get("WAYLAND_DISPLAY", "").strip()):
        return ProbeResult(
            "example.window_input", "example", "skip", 0,
            "no display (DISPLAY/WAYLAND_DISPLAY unset); window examples need a real window system",
        )
    details: list[str] = []
    metrics: dict[str, Any] = {}
    if two_windows_bin is not None:
        rc, out, stderr, tag = _run_subprocess([str(two_windows_bin)], env=env, timeout=timeout)
        if tag is None and rc != 0 and "WindowHost::new failed: Unsupported" in f"{out}\n{stderr}":
            return ProbeResult(
                "example.window_input", "example", "skip", int((time.monotonic() - t0) * 1000),
                "this two_windows build has no Linux WindowHost (pre-GAP-05); rebuild window-input examples",
            )
        if tag is not None or rc != 0 or "two_windows: ok" not in out:
            msg = tag or (out.strip() or stderr.strip() or f"exit {rc}")
            return ProbeResult(
                "example.window_input", "example", "fail", int((time.monotonic() - t0) * 1000),
                f"two_windows failed: {msg[:200]}", metrics=metrics,
            )
        line = next(ln.strip() for ln in out.splitlines() if "two_windows: ok" in ln)
        details.append(line)
        metrics["two_windows"] = line
    if latency_bin is not None:
        rc, out, stderr, tag = _run_subprocess(
            [
                str(latency_bin),
                "--events", str(WINDOW_LATENCY_EVENTS),
                "--p99-max-us", str(WINDOW_LATENCY_P99_BUDGET_US),
            ],
            env=env,
            timeout=timeout,
        )
        if tag is None and rc != 0 and "WindowHost::new failed: Unsupported" in f"{out}\n{stderr}":
            return ProbeResult(
                "example.window_input", "example", "skip", int((time.monotonic() - t0) * 1000),
                "this latency build has no Linux WindowHost (pre-GAP-05); rebuild window-input examples",
                metrics=metrics,
            )
        if tag is not None or rc != 0 or "latency: ok" not in out:
            msg = tag or (out.strip() or stderr.strip() or f"exit {rc}")
            return ProbeResult(
                "example.window_input", "example", "fail", int((time.monotonic() - t0) * 1000),
                f"latency failed: {msg[:200]}", metrics=metrics,
            )
        line = next(ln.strip() for ln in out.splitlines() if "latency: ok" in ln)
        details.append(line)
        metrics["latency"] = line
    return ProbeResult(
        "example.window_input", "example", "pass", int((time.monotonic() - t0) * 1000), "; ".join(details), metrics=metrics
    )


def resolve_selected_probes(filters: list[str]) -> set[str]:
    """Expand --only filters (category names, exact probe IDs, or `all`) into a set of probe IDs.

    No filters selects the default probe set (studio/binary/native). The opt-in `sdk`/`example`
    probes run only when requested by category, exact ID, or `all`, and then fail closed.
    """
    if not filters:
        return set(ALL_PROBE_IDS)
    selected: set[str] = set()
    valid_ids = set(KNOWN_PROBE_IDS)
    for item in filters:
        if item == "all":
            selected.update(KNOWN_PROBE_IDS)
        elif item in ALL_CATEGORIES:
            selected.update(pid for pid in KNOWN_PROBE_IDS if pid.startswith(item + "."))
        elif item in valid_ids:
            selected.add(item)
        else:
            raise SmokeConfigError(
                f"unknown --only filter {item!r}; expected 'all', one of categories {ALL_CATEGORIES} or probe IDs"
            )
    return selected


def build_report(probes: list[ProbeResult], paths: dict[str, str | None]) -> dict[str, Any]:
    by_category: dict[str, dict[str, int]] = {}
    for p in probes:
        bucket = by_category.setdefault(p.category, {"total": 0, "passed": 0, "failed": 0, "skipped": 0})
        bucket["total"] += 1
        if p.status == "pass":
            bucket["passed"] += 1
        elif p.status == "fail":
            bucket["failed"] += 1
        else:
            bucket["skipped"] += 1
    total = len(probes)
    passed = sum(1 for p in probes if p.status == "pass")
    failed = sum(1 for p in probes if p.status == "fail")
    skipped = sum(1 for p in probes if p.status == "skip")
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "linux_smoke",
        "report_only": True,
        "platform": f"{sys.platform}-{platform.machine()}",
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "paths": paths,
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "ok": failed == 0,
            "by_category": by_category,
        },
        "probes": [asdict(p) for p in probes],
    }


def format_human_report(report: dict[str, Any]) -> str:
    lines = [
        f"Broadsword Linux E2E Smoke Report (report-only, {report['platform']})",
    ]
    for label, key in (
        ("root", "root"),
        ("native_root", "native_root"),
        ("sdk_root", "sdk_root"),
        ("forge", "forge"),
        ("bin_dir", "bin_dir"),
    ):
        val = report["paths"].get(key)
        if val:
            lines.append(f"  {label:11s}: {val}")
    current_cat: str | None = None
    for probe in report["probes"]:
        cat = probe["category"]
        if cat != current_cat:
            lines.append("")
            lines.append(f"[{cat}]")
            current_cat = cat
        badge = probe["status"].upper()
        lines.append(f"  {badge:4s}  {probe['id']:24s} ({probe['duration_ms']:5d} ms) {probe['detail']}")
    summary = report["summary"]
    lines.append("")
    lines.append(
        f"linux_smoke: {summary['passed']} passed, {summary['failed']} failed, "
        f"{summary['skipped']} skipped ({summary['total']} total; report-only)"
    )
    return "\n".join(lines)


def run_smoke(args: argparse.Namespace, *, env: dict[str, str] | None = None) -> dict[str, Any]:
    base_env = dict(os.environ if env is None else env)
    root = args.root.expanduser().resolve()
    manifest_path = (args.manifest or (root / "native" / "manifest.toml")).expanduser()
    manifest = load_linux_manifest(manifest_path)

    forge: Path | None = args.forge.expanduser() if args.forge is not None else None
    if forge is None and (root / "projects" / "forge" / "forge.toml").is_file():
        forge = root / "projects" / "forge"

    explicit_native_root = args.native_root is not None
    native_root = resolve_native_root(root, explicit_native_root=args.native_root, forge=forge, env=base_env)
    sdk_root = (args.sdk_root.expanduser() if args.sdk_root is not None else default_sdk_root(base_env))
    selected = resolve_selected_probes(args.only)

    explicit_bin_dir = args.bin_dir.expanduser() if args.bin_dir is not None else None
    discovered_dirs = [] if explicit_bin_dir is not None else discover_bin_dirs(root, args.profile)

    studio_bin, studio_searched = resolve_binary(
        "broadsword-studio",
        explicit_bin=args.studio_bin.expanduser() if args.studio_bin else None,
        explicit_bin_dir=explicit_bin_dir,
        discovered_dirs=discovered_dirs,
    )
    game_bin, game_searched = resolve_binary(
        "broadsword-game",
        explicit_bin=args.game_bin.expanduser() if args.game_bin else None,
        explicit_bin_dir=explicit_bin_dir,
        discovered_dirs=discovered_dirs,
    )
    habit_bin, habit_searched = resolve_binary(
        "habit-player",
        explicit_bin=args.habit_bin.expanduser() if args.habit_bin else None,
        explicit_bin_dir=explicit_bin_dir,
        discovered_dirs=discovered_dirs,
    )
    package_habit_bin = resolve_example_binary(
        "package_habit", explicit_bin_dir=explicit_bin_dir, discovered_dirs=discovered_dirs
    )
    devicecheck_bin = resolve_example_binary(
        "devicecheck", explicit_bin_dir=explicit_bin_dir, discovered_dirs=discovered_dirs
    )
    playback_bin = resolve_example_binary(
        "playback", explicit_bin_dir=explicit_bin_dir, discovered_dirs=discovered_dirs
    )
    two_windows_bin = resolve_example_binary(
        "two_windows", explicit_bin_dir=explicit_bin_dir, discovered_dirs=discovered_dirs
    )
    latency_bin = resolve_example_binary(
        "latency", explicit_bin_dir=explicit_bin_dir, discovered_dirs=discovered_dirs
    )

    child_env = _probe_env(base_env, native_root, sdk_root)
    timeout = args.timeout
    probes: list[ProbeResult] = []

    if "studio.smoke_session" in selected:
        probes.append(
            probe_studio_smoke_session(
                studio_bin, studio_searched, frames=args.studio_frames, env=child_env, timeout=timeout
            )
        )
    probes.extend(probe_studio_modes(studio_bin, studio_searched, selected, env=child_env, timeout=timeout))

    if "binary.broadsword_game" in selected:
        probes.append(
            probe_broadsword_game(game_bin, game_searched, frames=args.game_frames, env=child_env, timeout=timeout)
        )
    if "binary.habit_player" in selected:
        probes.append(
            probe_habit_player(
                habit_bin,
                habit_searched,
                package_habit_bin=package_habit_bin,
                habit_source=args.habit_source.expanduser() if args.habit_source else None,
                habit_package=args.habit_package.expanduser() if args.habit_package else None,
                env=child_env,
                timeout=timeout,
            )
        )

    if "native.ffmpeg" in selected:
        probes.append(
            probe_ffmpeg(
                native_root,
                manifest,
                root=root,
                explicit_native_root=explicit_native_root,
                env=base_env,
                timeout=timeout,
            )
        )

    ocio_dir: Path | None = None
    if "native.ocio" in selected or "native.ocio_bridge" in selected:
        ocio_res, ocio_dir = probe_ocio(
            native_root,
            manifest,
            root=root,
            explicit_native_root=explicit_native_root,
            env=base_env,
            timeout=timeout,
        )
        if "native.ocio" in selected:
            probes.append(ocio_res)
        if "native.ocio_bridge" in selected:
            probes.append(probe_ocio_bridge(ocio_dir, native_root, forge, env=base_env, timeout=timeout))

    occt_dir: Path | None = None
    if "native.occt" in selected or "native.occt_bridge" in selected:
        occt_res, occt_dir = probe_occt(
            native_root,
            manifest,
            root=root,
            explicit_native_root=explicit_native_root,
            env=base_env,
            timeout=timeout,
        )
        if "native.occt" in selected:
            probes.append(occt_res)
        if "native.occt_bridge" in selected:
            probes.append(probe_occt_bridge(occt_dir, native_root, forge, env=base_env, timeout=timeout))

    openusd_dir: Path | None = None
    if "native.openusd" in selected or "native.openusd_bridge" in selected:
        usd_res, openusd_dir = probe_openusd(
            native_root,
            manifest,
            root=root,
            explicit_native_root=explicit_native_root,
            env=base_env,
            timeout=timeout,
        )
        if "native.openusd" in selected:
            probes.append(usd_res)
        if "native.openusd_bridge" in selected:
            probes.append(probe_openusd_bridge(openusd_dir, native_root, forge, env=base_env, timeout=timeout))

    sdl_lib: Path | None = None
    if "native.sdl3" in selected or "native.audio_device" in selected or "example.audio_inspect" in selected:
        sdl_res, sdl_lib = probe_sdl3(native_root, sdk_root, env=base_env, timeout=timeout)
        if "native.sdl3" in selected:
            probes.append(sdl_res)
        if "native.audio_device" in selected:
            probes.append(
                probe_audio_device(
                    sdl_lib,
                    devicecheck_bin=devicecheck_bin,
                    playback_bin=playback_bin,
                    env=child_env,
                    timeout=timeout,
                )
            )

    sdk_kwargs = {"root": root, "explicit_native_root": explicit_native_root, "env": base_env}
    if "sdk.proj_gdal" in selected:
        probes.append(probe_proj_gdal(native_root, manifest, timeout=timeout, **sdk_kwargs))
    if "sdk.lldb_dap" in selected:
        probes.append(probe_lldb_dap(native_root, manifest, timeout=timeout, **sdk_kwargs))
    if "sdk.clap" in selected:
        probes.append(probe_clap(native_root, load_portable_spec(manifest_path, "clap"), **sdk_kwargs))
    if "sdk.oidn" in selected:
        probes.append(probe_oidn(native_root, manifest, timeout=timeout, **sdk_kwargs))
    if "sdk.embree" in selected:
        probes.append(probe_embree(native_root, manifest, timeout=timeout, **sdk_kwargs))
    if "example.window_input" in selected:
        probes.append(probe_window_input(two_windows_bin, latency_bin, env=child_env, timeout=timeout))
    if "example.audio_inspect" in selected:
        probes.append(probe_audio_inspect(devicecheck_bin, sdl_lib, env=child_env, timeout=timeout))

    resolved_bin_dir = (
        str(explicit_bin_dir)
        if explicit_bin_dir is not None
        else (str(discovered_dirs[0]) if discovered_dirs else None)
    )
    return build_report(
        probes,
        paths={
            "root": str(root),
            "native_root": str(native_root),
            "sdk_root": str(sdk_root),
            "forge": str(forge) if forge is not None else None,
            "manifest": str(manifest_path),
            "bin_dir": resolved_bin_dir,
        },
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="linux_smoke.py",
        description="Report-only Linux E2E smoke runner for Studio modes, game binaries, and native SDKs/bridges.",
    )
    parser.add_argument("--root", type=Path, default=repo_root(), help="Broadsword checkout root")
    parser.add_argument("--forge", type=Path, default=None, help="Optional Forge checkout root")
    parser.add_argument("--bin-dir", type=Path, default=None, help="Explicit directory containing built binaries")
    parser.add_argument(
        "--profile",
        choices=("debug", "release"),
        default="debug",
        help="Build profile preferred during auto-discovery (default: debug)",
    )
    parser.add_argument("--studio-bin", type=Path, default=None, help="Explicit broadsword-studio binary path")
    parser.add_argument("--game-bin", type=Path, default=None, help="Explicit broadsword-game binary path")
    parser.add_argument("--habit-bin", type=Path, default=None, help="Explicit habit-player binary path")
    parser.add_argument("--habit-source", type=Path, default=None, help="Optional Habit portable source dir")
    parser.add_argument("--habit-package", type=Path, default=None, help="Optional packed Habit package dir to --verify")
    parser.add_argument("--native-root", type=Path, default=None, help="Explicit shared/native root directory")
    parser.add_argument("--sdk-root", type=Path, default=None, help="Explicit Linux SDK prefix root")
    parser.add_argument("--manifest", type=Path, default=None, help="Path to native/manifest.toml")
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        help="Run only this category (studio, binary, native; opt-in: sdk, example), exact probe ID, "
        "or 'all' (repeatable). Default: studio, binary, native",
    )
    parser.add_argument("--studio-frames", type=int, default=9, help="Frames for broadsword-studio --smoke-frames")
    parser.add_argument("--game-frames", type=int, default=30, help="Frames for broadsword-game --smoke-frames")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S, help="Per-probe timeout in seconds")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit structured JSON report to stdout")
    parser.add_argument("--report-out", type=Path, default=None, help="Write structured JSON report to this file")
    args = parser.parse_args(argv)
    if args.studio_frames < 1:
        raise SmokeConfigError("--studio-frames must be >= 1")
    if args.game_frames < 1:
        raise SmokeConfigError("--game-frames must be >= 1")
    if args.timeout < 1:
        raise SmokeConfigError("--timeout must be >= 1")
    return args


def main(argv: list[str] | None = None, *, env: dict[str, str] | None = None) -> int:
    reconf = getattr(sys.stdout, "reconfigure", None)
    if reconf is not None:
        try:
            reconf(errors="replace")
        except (ValueError, OSError):
            pass
    try:
        args = parse_args(argv)
        if sys.platform != "linux":
            raise SmokeConfigError(f"linux_smoke.py requires Linux (detected sys.platform={sys.platform!r})")
        report = run_smoke(args, env=env)
    except SmokeConfigError as exc:
        print(f"linux_smoke: error: {exc}", file=sys.stderr)
        return 2

    if args.report_out is not None:
        out_path = args.report_out.expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        print(format_human_report(report))

    return 0 if report["summary"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
