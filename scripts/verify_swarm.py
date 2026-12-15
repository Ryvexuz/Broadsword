#!/usr/bin/env python3
"""Scalable Verification Swarm Orchestrator (Section 4).

Orchestrates specialized verification lanes (`dag-license`, `unit`, `integration`,
`native-zero-skip`, `physics`, `render-warp`, `security-clients`, `regression`)
with dependency ordering, bounded dynamic concurrency (`CARGO_BUILD_JOBS=4`),
zero-skip enforcement, real process-tree RSS measurement, and structured JSON
telemetry (`productive_s`, `blocked_s`, `idle_s`, `retries`, `peak_rss_mib`,
`verified_throughput`).

Never deletes the whole shared `build/` directory.
Python 3.11+ stdlib only. Zero hardcoded absolute paths.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
from dataclasses import dataclass, field
import functools
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from typing import Callable, Iterable, Mapping, Sequence

REQUIRED_LANES: tuple[str, ...] = (
    "dag-license",
    "unit",
    "integration",
    "native-zero-skip",
    "physics",
    "render-warp",
    "security-clients",
    "regression",
)

VERIFICATION_TIERS: dict[str, tuple[str, ...]] = {
    "tier-0": ("dag-license", "unit"),
    "tier-1": ("dag-license", "native-zero-skip", "unit", "security-clients"),
    "tier-2": ("dag-license", "native-zero-skip", "unit", "integration", "security-clients"),
    "tier-3": REQUIRED_LANES,
    "tier-4": REQUIRED_LANES,
}


def lanes_for_tier(tier: str) -> tuple[str, ...]:
    if tier not in VERIFICATION_TIERS:
        raise ValueError(f"unknown verification tier `{tier}`; expected one of {tuple(VERIFICATION_TIERS)}")
    return VERIFICATION_TIERS[tier]


_RUST_SUMMARY_RE = re.compile(
    r"test result:\s+(?P<status>ok|FAILED)\.\s+"
    r"(?P<passed>\d+)\s+passed;\s+"
    r"(?P<failed>\d+)\s+failed;\s+"
    r"(?P<ignored>\d+)\s+ignored;\s+"
    r"(?P<measured>\d+)\s+measured;\s+"
    r"(?P<filtered>\d+)\s+filtered out"
)
_NATIVE_SUMMARY_RE = re.compile(_RUST_SUMMARY_RE.pattern + r"(?:; finished in \d+(?:\.\d+)?s)?")
_NATIVE_OUTCOME_RE = re.compile(r"(?:test .+? \.\.\. )?(?:ignored|FAILED|skipped)\b")
_PY_SUMMARY_RE = re.compile(
    r"^Ran (?P<count>\d+) tests? in [^\r\n]*\r?\n(?:[ \t]*\r?\n)*"
    r"(?P<status>OK|FAILED)(?: \((?P<details>[^)\r\n]*)\))?[ \t]*\r?$",
    re.MULTILINE,
)
_TRANSIENT_MARKERS: tuple[str, ...] = (
    "build folder busy",
    "blocking waiting for file lock",
    "waiting for file lock on",
    "text file busy",
    "resource temporarily unavailable",
)


@dataclass(frozen=True)
class CommandSpec:
    argv: tuple[str, ...]
    cwd_rel: str = "."
    env: Mapping[str, str] = field(default_factory=dict)
    expect_tests: bool = True
    require_path: str | None = None
    native_min_passed: int | None = None


@dataclass(frozen=True)
class LaneSpec:
    name: str
    depends_on: tuple[str, ...]
    commands: tuple[CommandSpec, ...]
    uses_cargo: bool = False
    allow_empty_when_missing: bool = False


@dataclass
class ExecutionResult:
    returncode: int
    stdout: str
    stderr: str
    duration_s: float
    peak_rss_mib: float


# Do not parse the end of an http:// URL as a Windows drive prefix.
_PATH_RUN_RE = re.compile(
    rb"(?:[/\\]{2}\?[/\\])?(?:[A-Za-z]:(?!//)[/\\]|/(?:Users|home|tmp|var|mnt)/)"
    rb"(?:(?![A-Za-z]:[/\\])[A-Za-z0-9_./\\ +@()\x80-\xff-]){6,}"
)


def _norm_fs_path(raw: str) -> str:
    s = raw.replace("\\", "/")
    if s.startswith("//?/"):
        s = s[4:]
    return s.lower() if os.name == "nt" else s


def _is_foreign_worktree_ref(raw_path: str, active_root_norm: str) -> bool:
    p = _norm_fs_path(raw_path)
    if "/worktrees/" not in p and not p.endswith("/worktrees"):
        return False
    if "/.cargo/" in p or "/.rustup/" in p or "/rustc/" in p:
        return False
    root_clean = active_root_norm.rstrip("/")
    # If Broadsword itself sits inside `.gemini/.../worktrees/...`, allow its own crates/projects/scripts
    # while rejecting nested `root/worktrees/...` or sibling `.gemini/.../worktrees/<other>/...`.
    if p.startswith(root_clean + "/worktrees/"):
        return True
    if p.startswith(root_clean + "/"):
        return False
    return True


def _foreign_source(artifact: Path, active_norm: str) -> str | None:
    data = artifact.read_bytes()
    if b"worktrees" not in data.lower():
        return None
    if artifact.suffix == ".d":
        # Split adjacent dependency paths, preserving rustc's backslash-escaped spaces.
        data = re.sub(rb"(?<!\\)[ \t]+", b"\n", data).replace(b"\\ ", b" ")
    for match in _PATH_RUN_RE.finditer(data):
        candidate = match.group().decode("utf-8", errors="replace")
        if _is_foreign_worktree_ref(candidate, active_norm):
            return candidate
    return None


@functools.cache
def _host_target(root: Path) -> str:
    return subprocess.check_output(["rustc", "--print", "host-tuple"], cwd=root, text=True).strip()


def _guarded_test_argv(argv: tuple[str, ...], root: Path) -> tuple[str, ...]:
    # Cargo supplies the actual executable and libtest arguments to its target runner.
    # This covers fresh builds, cached artifacts and new output layouts without a second build.
    runner = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--cargo-test-runner", str(root)]
    # A generic cfg(all()) runner loses to a target-specific runner in Cargo's configuration.
    config = f"target.{_host_target(root)}.runner=" + json.dumps(runner, ensure_ascii=False)
    return (*argv[:2], "--config", config, *argv[2:])


def _run_checked_test(root: Path, executable: str, *args: str) -> int:
    exe = Path(executable)
    try:
        target = Path(os.environ["CARGO_TARGET_DIR"]).resolve(strict=True)
        active = _norm_fs_path(str(root.resolve()))
        for artifact in (exe, exe.with_suffix(".d")):
            try:
                resolved = artifact.resolve(strict=True)
            except FileNotFoundError:
                if artifact != exe and not artifact.is_symlink():
                    continue  # some Cargo targets have no companion dep-info
                raise
            if not resolved.is_relative_to(target) or not resolved.is_file():
                raise ValueError(f"unexpected Cargo artifact {artifact} outside {target} or not a file")
            foreign = _foreign_source(resolved, active)
            if foreign:
                raise ValueError(f"{artifact} references a foreign worktree: {foreign}")
    except (KeyError, OSError, RuntimeError, ValueError) as exc:
        print(f"error: artifact provenance rejected {exe}: {exc}", file=sys.stderr)
        return 1
    print(f"provenance checked: {exe}", file=sys.stderr, flush=True)
    return subprocess.run([executable, *args]).returncode


def sanitize_foreign_build_artifacts(root: Path, target_dir: Path) -> list[str]:
    """Remove only `.exe`/`.d` (and companion `.pdb`) binaries referencing foreign worktrees.

    Limit cleanup to top-level and legacy deps outputs. The Cargo runner checks selected
    test executables in place, including nested per-unit out directories.
    Never deletes dependencies (`.rlib`), `build/bin/`, or clean binaries compiled from `root`.
    """
    active_norm = _norm_fs_path(str(root.resolve()))
    removed: list[str] = []
    for profile in ("debug", "release"):
        for folder in (target_dir / profile, target_dir / profile / "deps"):
            if not folder.is_dir():
                continue
            try:
                entries = list(folder.iterdir())
            except OSError:
                continue
            for p in entries:
                if not p.is_file():
                    continue
                suf = p.suffix.lower()
                if suf not in (".d", ".exe"):
                    continue
                try:
                    if not _foreign_source(p, active_norm):
                        continue
                except OSError:
                    continue
                targets = [p]
                stem = p.stem
                for ext in (".exe", ".d", ".pdb"):
                    cand = p.with_name(f"{stem}{ext}")
                    if cand != p and cand.is_file():
                        targets.append(cand)
                for tgt in targets:
                    try:
                        tgt.unlink()
                        removed.append(str(tgt))
                    except OSError:
                        pass
    return sorted(set(removed))


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _norm_python() -> str:
    return sys.executable or "python"


# Keep the local gate independent of the selected checkout's inventory.
_NATIVE_FLOORS = {
    ("mediaio", "ffmpeg_native"): 5,
    ("audio-dsp", "plugin"): 8,
    ("debugger-profiler", "lldb_dap_e2e"): 6,
    ("debugger-profiler", "rust_debug"): 6,
    ("desktop-studio", "debug_panel"): 3,
    ("color", "ocio_native"): 6,
    ("brep-kernel", "occt_native"): 4,
    ("gis-core", "proj_gdal_native"): 5,
    ("scene", "openusd_bridge"): 4,
    ("mediaio", "denoise"): 4,
    ("path-tracer", "embree_adversarial"): 3,
}


def _native_targets(root: Path) -> list[CommandSpec]:
    inventory = root / "projects/forge/native/integration_suites.json"
    try:
        suites = json.loads(inventory.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read native suite inventory {inventory}: {exc}") from exc
    if not isinstance(suites, list):
        raise ValueError("missing required native suites in inventory")

    targets: list[CommandSpec] = []
    seen: set[tuple[str, str]] = set()
    for row in suites:
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError(f"invalid native suite entry: {row!r}")
        package, test, minimum = row
        if not all(isinstance(s, str) and re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_-]*", s) for s in (package, test)):
            raise ValueError(f"invalid native suite name: {row!r}")
        key = package, test
        if type(minimum) is not int or minimum < _NATIVE_FLOORS.get(key, 1) or key in seen:
            raise ValueError(f"duplicate native suite or invalid minimum: {row!r}")
        seen.add(key)
        targets.append(
            CommandSpec(
                argv=(
                    "cargo", "test", "--offline", "--locked",
                    "--manifest-path", "projects/forge/Cargo.toml", "-p", package, "--test", test,
                ),
                env={"FORGE_NATIVE_ROOT": str((root / "shared/native").resolve())},
                native_min_passed=minimum,
            )
        )
    if missing := _NATIVE_FLOORS.keys() - seen:
        raise ValueError(f"missing required native suites in inventory: {sorted(missing)}")
    return targets


def default_lanes(root: Path, *, include_native: bool = True) -> dict[str, LaneSpec]:
    py = _norm_python()
    forge_manifest = "projects/forge/Cargo.toml"
    warp_env = {"FORGE_REPORT_ADAPTER": "1"}
    if os.name == "nt":
        warp_env.update(WGPU_BACKEND="dx12", WGPU_ADAPTER_NAME="Microsoft Basic Render Driver")

    dag_cmds: list[CommandSpec] = [
        CommandSpec(
            argv=(py, "-I", "scripts/check_ci_workflow.py"),
            expect_tests=False,
        ),
        CommandSpec(
            argv=(py, "-I", "scripts/native_deps.py", "verify-manifest"),
            expect_tests=False,
            require_path="native/manifest.toml",
        ),
        CommandSpec(
            argv=(py, "-I", "scripts/forge_merge.py", "check-deps"),
            expect_tests=False,
            require_path=forge_manifest,
        ),
        CommandSpec(
            argv=(py, "-I", "scripts/check_licenses.py"),
            expect_tests=False,
            require_path="scripts/check_licenses.py",
        ),
        CommandSpec(
            argv=(py, "-I", "scripts/tech_acq.py", "validate"),
            expect_tests=False,
            require_path="docs/tech_acquisition_registry.json",
        ),
    ]

    native_cmds: list[CommandSpec] = [
        CommandSpec(
            argv=(py, "-I", "scripts/native_deps.py", "status", "--strict"),
            expect_tests=False,
            require_path="shared/native",
        ),
        CommandSpec(argv=(py, "-I", "scripts/test_native_deps.py")),
        CommandSpec(argv=(py, "-I", "scripts/test_check_ci_workflow.py")),
        CommandSpec(argv=(py, "-I", "scripts/test_forge_merge.py")),
    ]

    return {
        "dag-license": LaneSpec(
            name="dag-license",
            depends_on=(),
            commands=tuple(dag_cmds),
            uses_cargo=False,
        ),
        "native-zero-skip": LaneSpec(
            name="native-zero-skip",
            depends_on=("dag-license",),
            commands=(*native_cmds, *_native_targets(root)) if include_native else (),
            uses_cargo=True,
        ),
        "unit": LaneSpec(
            name="unit",
            depends_on=("dag-license",),
            commands=(
                CommandSpec(
                    argv=("cargo", "test", "--offline", "--locked", "-p", "broadsword", "--lib"),
                ),
            ),
            uses_cargo=True,
        ),
        "integration": LaneSpec(
            name="integration",
            depends_on=("unit",),
            commands=(
                CommandSpec(
                    argv=(
                        "cargo",
                        "test",
                        "--offline",
                        "--locked",
                        "-p",
                        "broadsword",
                        "--test",
                        "jobs",
                        "--test",
                        "cli",
                        "--test",
                        "install",
                        "--test",
                        "tools",
                        "--test",
                        "mcp",
                    ),
                ),
                CommandSpec(argv=(py, "-I", "scripts/test_housekeeping.py")),
                CommandSpec(argv=(py, "-I", "scripts/test_dinnerbell.py")),
                CommandSpec(argv=(py, "-I", "scripts/test_tech_acq.py")),
            ),
            uses_cargo=True,
        ),
        "regression": LaneSpec(
            name="regression",
            depends_on=("unit",),
            commands=(
                CommandSpec(
                    argv=(
                        "cargo",
                        "test",
                        "--offline",
                        "--locked",
                        "-p",
                        "broadsword",
                        "--test",
                        "buildsrc",
                        "--test",
                        "artifact_provenance",
                        "--test",
                        "worktrees",
                    ),
                ),
                CommandSpec(argv=(py, "-I", "scripts/test_fresh_clone_check.py")),
            ),
            uses_cargo=True,
        ),
        "security-clients": LaneSpec(
            name="security-clients",
            depends_on=("dag-license",),
            commands=(
                CommandSpec(
                    argv=(py, "-I", "-m", "unittest", "discover", "-s", "clients", "-p", "test_openai*.py"),
                ),
                CommandSpec(
                    argv=(
                        "cargo",
                        "test",
                        "--offline",
                        "--locked",
                        "-p",
                        "broadsword",
                        "--test",
                        "scrub",
                        "--test",
                        "secrets",
                        "--test",
                        "checkpoint_secret",
                    ),
                ),
            ),
            uses_cargo=True,
        ),
        "physics": LaneSpec(
            name="physics",
            depends_on=("dag-license", "native-zero-skip"),
            commands=(
                CommandSpec(
                    argv=(
                        "cargo",
                        "test",
                        "--offline",
                        "--locked",
                        "--manifest-path",
                        forge_manifest,
                        "-p",
                        "crash-sim",
                        "--test",
                        "structural_validation",
                    ),
                    require_path=forge_manifest,
                ),
                CommandSpec(
                    argv=(
                        "cargo",
                        "test",
                        "--offline",
                        "--locked",
                        "--manifest-path",
                        forge_manifest,
                        "-p",
                        "rigid-body",
                        "--lib",
                    ),
                    require_path=forge_manifest,
                ),
            ),
            uses_cargo=True,
        ),
        "render-warp": LaneSpec(
            name="render-warp",
            depends_on=("dag-license", "native-zero-skip"),
            commands=(
                CommandSpec(
                    argv=(
                        "cargo",
                        "test",
                        "--offline",
                        "--locked",
                        "--manifest-path",
                        forge_manifest,
                        "-p",
                        "gpu",
                        "--test",
                        "compute_rt",
                        "--",
                        "--show-output",
                    ),
                    env=warp_env,
                    require_path=forge_manifest,
                ),
                CommandSpec(
                    argv=(
                        "cargo",
                        "test",
                        "--offline",
                        "--locked",
                        "--manifest-path",
                        forge_manifest,
                        "-p",
                        "path-tracer",
                        "--test",
                        "dcc_integration",
                        "--",
                        "--show-output",
                    ),
                    env=warp_env,
                    require_path=forge_manifest,
                ),
                CommandSpec(
                    argv=(
                        "cargo",
                        "test",
                        "--offline",
                        "--locked",
                        "--manifest-path",
                        forge_manifest,
                        "-p",
                        "studio-render",
                        "--",
                        "--show-output",
                    ),
                    env=warp_env,
                    require_path=forge_manifest,
                ),
            ),
            uses_cargo=True,
        ),
    }


_OUTCOMES = ("passed", "failed", "ignored", "skipped")


def parse_test_counts(
    stdout: str,
    stderr: str,
    *,
    expect_tests: bool = True,
    allow_known_ignored: bool = False,
    native_min_passed: int | None = None,
) -> tuple[dict[str, int], str | None]:
    """Count final test outcomes, independent of the process exit and lane status."""
    counts = dict.fromkeys(_OUTCOMES, 0)
    combined = f"{stdout}\n{stderr}"
    rust = [m for line in combined.splitlines() if (m := _RUST_SUMMARY_RE.match(line))]
    if native_min_passed is not None:
        # Count every summary marker, including malformed or contradictory repeats.
        lines = combined.splitlines()
        markers = [i for i, line in enumerate(lines) if line.lstrip().startswith("test result:")]
        runs = [i for i, line in enumerate(lines) if line.lstrip().startswith("running ")]
        if len(markers) != 1 or markers[0] >= len(stdout.splitlines()):
            return counts, f"zero-skip violation: expected one native test summary, got {len(markers)}"
        summary = _NATIVE_SUMMARY_RE.fullmatch(lines[markers[0]])
        if not summary or len(runs) != 1 or runs[0] >= markers[0]:
            return counts, "zero-skip violation: incomplete native run or malformed summary"
        declared = re.fullmatch(r"running (\d+) tests?", lines[runs[0]])
        for key in ("passed", "failed", "ignored"):
            counts[key] = int(summary[key])
        if (
            summary["status"] != "ok" or counts["passed"] < native_min_passed
            or any(int(summary[key]) for key in ("failed", "ignored", "measured", "filtered"))
            or not declared or int(declared[1]) != counts["passed"]
            or any(_NATIVE_OUTCOME_RE.match(line.lstrip()) for line in lines)
        ):
            return counts, f"zero-skip violation: native minimum {native_min_passed}, {summary[0]}"
        return counts, None

    for summary in rust:
        for key in ("passed", "failed", "ignored"):
            counts[key] += int(summary[key])

    python = list(_PY_SUMMARY_RE.finditer(combined))
    for summary in python:
        outcomes = {key.strip(): int(n) for key, n in re.findall(r"([\w ]+)=(\d+)", summary["details"] or "")}
        failed = sum(outcomes.get(k, 0) for k in ("failures", "errors", "unexpected successes"))
        skipped = outcomes.get("skipped", 0)
        ignored = outcomes.get("expected failures", 0)
        # More than one failing subtest can be reported for one test method.
        counts["passed"] += max(0, int(summary["count"]) - failed - skipped - ignored)
        counts["failed"] += failed
        counts["skipped"] += skipped
        counts["ignored"] += ignored

    if counts["failed"] or any(s["status"] == "FAILED" for s in rust + python):
        return counts, f"test summary reported failure ({counts['failed']} failed)"
    if not allow_known_ignored and (counts["ignored"] or counts["skipped"]):
        return counts, f"zero-skip violation: {counts['ignored']} ignored, {counts['skipped']} skipped"
    if expect_tests and not rust and not python:
        return counts, "zero-skip violation: expected test summary output, got none"
    if expect_tests and not counts["passed"]:
        return counts, "zero-skip violation: 0 tests executed"
    return counts, None


def check_zero_skip(
    stdout: str,
    stderr: str,
    **options,
) -> tuple[int, int, str | None]:
    """Compatibility view for callers that only need the zero-skip gate."""
    counts, error = parse_test_counts(stdout, stderr, **options)
    return counts["passed"], counts["skipped"] + counts["ignored"], error


def _observed_adapters(output: str) -> list[dict]:
    adapters = []
    for line in output.splitlines():
        if not line.startswith("FORGE_ADAPTER\t"):
            continue
        fields = line.split("\t")
        if len(fields) != 4 or fields[2] not in ("true", "false") or not fields[3].strip():
            continue
        _, backend, software, name = fields
        item = {"backend": backend, "name": name, "is_software_fallback": software == "true"}
        if item not in adapters:
            adapters.append(item)
    return adapters


def _sample_process_tree_rss_bytes(root_pid: int) -> int:
    """Measure RSS (WorkingSet / VmRSS) in bytes for `root_pid` and all descendant processes."""
    if os.name == "nt":
        return _sample_win32_tree_rss_bytes(root_pid)
    return _sample_posix_tree_rss_bytes(root_pid)


def _sample_win32_tree_rss_bytes(root_pid: int) -> int:
    import ctypes
    from ctypes import wintypes

    TH32CS_SNAPPROCESS = 0x00000002
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    PROCESS_VM_READ = 0x0010
    MAX_PATH = 260

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_void_p),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * MAX_PATH),
        ]

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == ctypes.c_void_p(-1).value:
        return 0
    children: dict[int, list[int]] = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if k32.Process32FirstW(snap, ctypes.byref(entry)):
            while True:
                children.setdefault(entry.th32ParentProcessID, []).append(entry.th32ProcessID)
                if not k32.Process32NextW(snap, ctypes.byref(entry)):
                    break
    finally:
        k32.CloseHandle(snap)

    pids: set[int] = set()
    stack = [root_pid]
    while stack:
        pid = stack.pop()
        if pid in pids:
            continue
        pids.add(pid)
        stack.extend(children.get(pid, ()))

    total_rss = 0
    for pid in pids:
        handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ, False, pid)
        if not handle:
            handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            continue
        try:
            pmc = PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
            if k32.K32GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                total_rss += max(int(pmc.WorkingSetSize), int(pmc.PeakWorkingSetSize))
        finally:
            k32.CloseHandle(handle)
    return total_rss


def _sample_posix_tree_rss_bytes(root_pid: int) -> int:
    proc_dir = Path("/proc")
    if not proc_dir.is_dir():
        return 0
    children: dict[int, list[int]] = {}
    rss_kb_map: dict[int, int] = {}
    for entry in proc_dir.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            status = (entry / "status").read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        ppid = None
        rss_kb = 0
        for line in status.splitlines():
            if line.startswith("PPid:"):
                ppid = int(line.split(":", 1)[1].strip())
            elif line.startswith("VmRSS:") or line.startswith("VmHWM:"):
                parts = line.split(":", 1)[1].strip().split()
                if parts and parts[0].isdigit():
                    rss_kb = max(rss_kb, int(parts[0]))
        if ppid is not None:
            children.setdefault(ppid, []).append(pid)
        rss_kb_map[pid] = rss_kb
    total_kb = 0
    seen: set[int] = set()
    stack = [root_pid]
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        total_kb += rss_kb_map.get(pid, 0)
        stack.extend(children.get(pid, ()))
    return total_kb * 1024


def subprocess_executor(
    argv: tuple[str, ...],
    cwd: Path,
    env: Mapping[str, str],
) -> ExecutionResult:
    t0 = time.monotonic()
    proc = subprocess.Popen(
        list(argv),
        cwd=str(cwd),
        env=dict(env),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out_chunks: list[str] = []
    err_chunks: list[str] = []

    def _drain(stream, sink: list[str]) -> None:
        try:
            sink.append(stream.read())
        finally:
            stream.close()

    t_out = threading.Thread(target=_drain, args=(proc.stdout, out_chunks), daemon=True)
    t_err = threading.Thread(target=_drain, args=(proc.stderr, err_chunks), daemon=True)
    t_out.start()
    t_err.start()

    peak_bytes = 0
    while proc.poll() is None:
        peak_bytes = max(peak_bytes, _sample_process_tree_rss_bytes(proc.pid))
        time.sleep(0.05)
    peak_bytes = max(peak_bytes, _sample_process_tree_rss_bytes(proc.pid))

    t_out.join()
    t_err.join()
    duration_s = time.monotonic() - t0
    return ExecutionResult(
        returncode=proc.returncode if proc.returncode is not None else 1,
        stdout="".join(out_chunks),
        stderr="".join(err_chunks),
        duration_s=duration_s,
        peak_rss_mib=peak_bytes / (1024.0 * 1024.0),
    )


def validate_lane_graph(lanes: Mapping[str, LaneSpec], selected: Iterable[str]) -> list[str]:
    """Validate selected lane names, dependencies, and acyclicity; return topological order."""
    selected_set = set(selected)
    for name in selected_set:
        if name not in lanes:
            raise ValueError(f"unknown lane `{name}`; known: {', '.join(sorted(lanes))}")
        for dep in lanes[name].depends_on:
            if dep not in lanes:
                raise ValueError(f"lane `{name}` depends on unknown lane `{dep}`")
            if dep not in selected_set:
                raise ValueError(f"lane `{name}` depends on `{dep}`, which is excluded from selection")

    state: dict[str, int] = {}  # 0=visiting, 1=done
    order: list[str] = []

    def visit(n: str) -> None:
        st = state.get(n)
        if st == 0:
            raise ValueError(f"dependency cycle involving lane `{n}`")
        if st == 1:
            return
        state[n] = 0
        for dep in lanes[n].depends_on:
            visit(dep)
        state[n] = 1
        order.append(n)

    for name in sorted(selected_set):
        visit(name)
    return order


def _is_transient_failure(res: ExecutionResult) -> bool:
    if res.returncode == 3:  # broadsword EXIT_BUSY
        return True
    low = f"{res.stdout}\n{res.stderr}".lower()
    return any(marker in low for marker in _TRANSIENT_MARKERS)


Executor = Callable[[tuple[str, ...], Path, Mapping[str, str]], ExecutionResult]


def run_swarm(
    *,
    root: Path | None = None,
    build_dir: Path | None = None,
    lanes: Mapping[str, LaneSpec] | None = None,
    selected_lanes: Iterable[str] | None = None,
    exclude_lanes: Iterable[str] = (),
    max_workers: int = 4,
    max_cargo_workers: int = 1,
    cargo_build_jobs: int = 4,
    max_retries: int = 1,
    retry_policy: str = "transient",
    allow_known_ignored: bool = False,
    dry_run: bool = False,
    fail_fast: bool = False,
    executor: Executor | None = None,
    retain_output: bool = False,
) -> dict:
    """Schedule lanes until each has passed, failed, or been blocked.

    Fail-fast stops new dispatch after a failure. Already running lanes finish.
    A command that could not launch has a null returncode and an error message.
    """
    if max_workers < 1:
        raise ValueError("max_workers must be >= 1")
    if max_cargo_workers < 1:
        raise ValueError("max_cargo_workers must be >= 1")
    if cargo_build_jobs < 1:
        raise ValueError("cargo_build_jobs must be >= 1")
    if max_retries < 0:
        raise ValueError("max_retries must be >= 0")
    if retry_policy not in ("transient", "always", "never"):
        raise ValueError(f"invalid retry_policy `{retry_policy}`")

    root_path = (root or repo_root()).resolve()
    target_dir = (build_dir or (root_path / "build")).resolve()
    excluded = set(exclude_lanes)
    available = lanes if lanes is not None else REQUIRED_LANES
    chosen = [n for n in (available if selected_lanes is None else selected_lanes) if n not in excluded]
    lane_map = dict(lanes) if lanes is not None else default_lanes(
        root_path, include_native="native-zero-skip" in chosen
    )
    if not chosen:
        raise ValueError("no lanes selected")

    topo_order = validate_lane_graph(lane_map, chosen)
    exec_fn = executor or subprocess_executor
    sanitized_artifacts = (
        sanitize_foreign_build_artifacts(root_path, target_dir)
        if (not dry_run and executor is None)
        else []
    )

    base_env = os.environ.copy()
    base_env["CARGO_TARGET_DIR"] = str(target_dir)
    base_env["CARGO_BUILD_JOBS"] = str(cargo_build_jobs)

    # Telemetry & scheduling state
    t_start = time.monotonic()
    last_tick = t_start
    lock = threading.Lock()
    cond = threading.Condition(lock)

    status: dict[str, str] = {n: "pending" for n in topo_order}
    ready_since: dict[str, float | None] = {n: None for n in topo_order}
    lane_results: dict[str, dict] = {}

    running_threads: list[threading.Thread] = []
    active_workers = 0
    active_cargo = 0
    abort_new = False

    productive_s = 0.0
    blocked_s = 0.0
    idle_s = 0.0
    total_retries = 0
    peak_rss_mib = 0.0

    def _account_interval(now: float) -> None:
        nonlocal last_tick, productive_s, blocked_s, idle_s
        dt = max(0.0, now - last_tick)
        last_tick = now
        if dt == 0.0:
            return
        productive_s += active_workers * dt
        ready_waiting = sum(1 for n in topo_order if status[n] == "ready")
        dep_waiting = sum(1 for n in topo_order if status[n] == "pending")
        blocked_s += (ready_waiting + dep_waiting) * dt
        unused_slots = max(0, max_workers - active_workers)
        idle_s += unused_slots * dt

    def _lane_result(name: str, state: str, error: str | None = None) -> dict:
        spec = lane_map[name]
        return {
            "name": name,
            "status": state,
            "depends_on": list(spec.depends_on),
            "uses_cargo": spec.uses_cargo,
            "duration_s": 0.0,
            "retries": 0,
            "peak_rss_mib": 0.0,
            **{f"tests_{key}": 0 for key in _OUTCOMES},
            "error": error,
            "commands": [],
        }

    def _execute_lane(name: str, result: dict) -> None:
        spec = lane_map[name]
        if not spec.commands:
            result.update(status="failed", error=f"lane `{name}` has no runnable commands")
            return
        if not dry_run:
            for cmd in spec.commands:
                if cmd.require_path is not None and not (root_path / cmd.require_path).exists():
                    result.update(
                        status="failed",
                        error=f"missing required path `{cmd.require_path}` for lane `{name}`",
                    )
                    return

        for cmd in spec.commands:
            cwd = (root_path / cmd.cwd_rel).resolve()
            argv = cmd.argv
            guard = not dry_run and argv[:2] == ("cargo", "test")
            if guard:
                argv = _guarded_test_argv(argv, root_path)
            record = {
                "argv": list(argv),
                "cwd": str(cwd),
                "returncode": None,
                "duration_s": 0.0,
                **{f"tests_{key}": 0 for key in _OUTCOMES},
            }
            if cmd.native_min_passed is not None:
                record["native_min_passed"] = cmd.native_min_passed
            result["commands"].append(record)
            if dry_run:
                record.update(dry_run=True, returncode=0)
                continue

            env = dict(base_env)
            env.update(cmd.env)
            if env.get("FORGE_REPORT_ADAPTER"):
                record["requested_adapter"] = env.get("WGPU_ADAPTER_NAME")
                record["requested_backend"] = env.get("WGPU_BACKEND")
                record["observed_adapters"] = []
            attempt = 0
            while True:
                record["retries"] = attempt
                started = time.monotonic()
                try:
                    res = exec_fn(argv, cwd, env)
                except BaseException as exc:
                    # No child exit code exists when the launch itself fails.
                    record["duration_s"] = round(time.monotonic() - started, 4)
                    record["error"] = (
                        f"command `{' '.join(cmd.argv)}` in `{cwd}`: {type(exc).__name__}: {exc}"
                    )
                    result.update(status="failed", error=record["error"])
                    return

                result["peak_rss_mib"] = max(result["peak_rss_mib"], res.peak_rss_mib)
                counts, zerr = parse_test_counts(
                    res.stdout,
                    res.stderr,
                    expect_tests=cmd.expect_tests,
                    allow_known_ignored=allow_known_ignored,
                    native_min_passed=cmd.native_min_passed,
                )
                if zerr and cmd.native_min_passed is not None:
                    detail = next((line for line in res.stderr.splitlines() if line.startswith("error:")), "")
                    zerr = f"{' '.join(cmd.argv)}: {zerr} {detail}".rstrip()
                if guard:
                    lines = res.stderr.splitlines()
                    checked = [line.removeprefix("provenance checked: ") for line in lines
                               if line.startswith("provenance checked: ")]
                    record["checked_executables"] = checked
                    rejection = next((line for line in lines if line.startswith("error: artifact provenance")), None)
                    if rejection:
                        zerr = rejection
                    elif res.returncode == 0 and not checked:
                        zerr = "artifact provenance: Cargo did not use the test runner"
                if "observed_adapters" in record:
                    record["observed_adapters"] = _observed_adapters(f"{res.stdout}\n{res.stderr}")
                if retain_output:
                    record.setdefault("attempts", []).append({
                        "returncode": res.returncode, "counts": counts, "duration_s": res.duration_s,
                        "stdout": res.stdout, "stderr": res.stderr,
                        "observed_adapters": record.get("observed_adapters", []),
                    })
                cmd_ok = res.returncode == 0 and zerr is None
                if not cmd_ok and attempt < max_retries and (
                    retry_policy == "always"
                    or (retry_policy == "transient" and _is_transient_failure(res))
                ):
                    attempt += 1
                    result["retries"] += 1
                    continue

                for key, count in counts.items():
                    record[f"tests_{key}"] = count
                    result[f"tests_{key}"] += count
                record.update(
                    returncode=res.returncode,
                    duration_s=round(res.duration_s, 4),
                    peak_rss_mib=round(res.peak_rss_mib, 3),
                )
                if cmd_ok:
                    break
                if zerr is None:
                    tail = (res.stderr or res.stdout).strip().splitlines()
                    hint = tail[-1] if tail else f"exit code {res.returncode}"
                    zerr = f"command `{' '.join(cmd.argv)}` failed ({res.returncode}): {hint}"
                record["error"] = zerr
                result.update(status="failed", error=zerr)
                return
        result["status"] = "passed"

    def _finish_lane(name: str, result: dict) -> None:
        # Caller holds cond. Release both reservations and publish the terminal
        # state before the scheduler can dispatch another lane.
        nonlocal active_workers, active_cargo, total_retries, peak_rss_mib, abort_new
        _account_interval(time.monotonic())
        active_workers -= 1
        if lane_map[name].uses_cargo:
            active_cargo -= 1
        total_retries += result["retries"]
        peak_rss_mib = max(peak_rss_mib, result["peak_rss_mib"])
        result["peak_rss_mib"] = round(result["peak_rss_mib"], 3)
        status[name] = result["status"]
        if status[name] == "failed" and fail_fast:
            abort_new = True
        lane_results[name] = result
        cond.notify_all()

    def _run_one_lane(name: str) -> None:
        start = time.monotonic()
        result = _lane_result(name, "failed")
        try:
            _execute_lane(name, result)
        except BaseException as exc:
            # Even a worker exiting during preparation or result parsing must
            # leave a failure report and wake the scheduler.
            result.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        finally:
            result["duration_s"] = round(time.monotonic() - start, 4)
            with cond:
                _finish_lane(name, result)

    with cond:
        while True:
            now = time.monotonic()
            _account_interval(now)

            # Topological order settles blocked dependencies in a single pass.
            for name in topo_order:
                if status[name] not in ("pending", "ready"):
                    continue
                deps = lane_map[name].depends_on
                if any(status[d] in ("failed", "blocked") for d in deps):
                    reason = "upstream dependency failed or was blocked"
                elif abort_new:
                    reason = "aborted due to fail-fast on prior failure"
                else:
                    if status[name] == "pending" and all(status[d] == "passed" for d in deps):
                        status[name] = "ready"
                        ready_since[name] = now
                    continue
                status[name] = "blocked"
                lane_results[name] = _lane_result(name, "blocked", reason)

            # Launch as many ready lanes as bounded concurrency permits (prefer non-cargo if cargo slot is full).
            for name in topo_order:
                if status[name] != "ready":
                    continue
                if abort_new or active_workers >= max_workers:
                    break
                if lane_map[name].uses_cargo and active_cargo >= max_cargo_workers:
                    continue
                status[name] = "running"
                active_workers += 1
                if lane_map[name].uses_cargo:
                    active_cargo += 1
                try:
                    t = threading.Thread(target=_run_one_lane, args=(name,), daemon=True)
                    t.start()
                except Exception as exc:
                    error = f"worker start failed: {type(exc).__name__}: {exc}"
                    _finish_lane(name, _lane_result(name, "failed", error))
                else:
                    running_threads.append(t)

            if all(status[n] in ("passed", "failed", "blocked") for n in topo_order):
                break
            cond.wait(timeout=0.05)

    for t in running_threads:
        t.join()

    wall_s = max(1e-6, time.monotonic() - t_start)
    lanes_passed = sum(1 for r in lane_results.values() if r["status"] == "passed")
    lanes_failed = sum(1 for r in lane_results.values() if r["status"] == "failed")
    lanes_blocked = sum(1 for r in lane_results.values() if r["status"] == "blocked")
    totals = {
        f"tests_{key}": sum(r[f"tests_{key}"] for r in lane_results.values()) for key in _OUTCOMES
    }
    zero_skip_violations = sum(
        1
        for r in lane_results.values()
        if isinstance(r.get("error"), str) and "zero-skip violation" in r["error"]
    )
    verified_throughput = round(lanes_passed / wall_s * 60.0, 4)

    return {
        "ok": lanes_failed == 0 and lanes_blocked == 0,
        "dry_run": dry_run,
        "root": str(root_path),
        "build_dir": str(target_dir),
        "cargo_build_jobs": cargo_build_jobs,
        "max_workers": max_workers,
        "max_cargo_workers": max_cargo_workers,
        "wall_s": round(wall_s, 4),
        "productive_s": round(productive_s, 4),
        "blocked_s": round(blocked_s, 4),
        "idle_s": round(idle_s, 4),
        "retries": total_retries,
        "peak_rss_mib": round(peak_rss_mib, 3),
        "verified_throughput": verified_throughput,
        "verified_lanes_per_s": round(lanes_passed / wall_s, 4),
        "verified_tests_per_s": round(totals["tests_passed"] / wall_s, 4),
        "lanes_total": len(topo_order),
        "lanes_passed": lanes_passed,
        "lanes_failed": lanes_failed,
        "lanes_blocked": lanes_blocked,
        **totals,
        "zero_skip_violations": zero_skip_violations,
        "sanitized_foreign_artifacts": sanitized_artifacts,
        "order": topo_order,
        "lanes": [lane_results[n] for n in topo_order],
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="verify_swarm.py",
        description="Scalable Broadsword/Forge verification swarm orchestrator",
    )
    p.add_argument("--root", type=Path, default=None, help="Broadsword repo root")
    p.add_argument("--build-dir", type=Path, default=None, help="Shared CARGO_TARGET_DIR (default: <root>/build)")
    p.add_argument("--lanes", nargs="+", default=None, help="Subset of lanes to run")
    p.add_argument("--tier", choices=tuple(VERIFICATION_TIERS), default=None, help="Verification tier preset (tier-0..tier-4)")
    p.add_argument("--exclude", nargs="+", default=(), help="Lanes to exclude")
    p.add_argument("--max-workers", type=int, default=4, help="Max concurrent verification lanes")
    p.add_argument("--max-cargo-workers", type=int, default=1, help="Max concurrent Cargo lanes")
    p.add_argument("--cargo-build-jobs", type=int, default=4, help="CARGO_BUILD_JOBS value")
    p.add_argument("--max-retries", type=int, default=1, help="Max retries per command on transient failure")
    p.add_argument(
        "--retry-policy",
        choices=("transient", "always", "never"),
        default="transient",
        help="When failed commands may be retried",
    )
    p.add_argument("--allow-known-ignored", action="store_true", help="Allow ignored/skipped tests")
    p.add_argument("--fail-fast", action="store_true", help="Stop scheduling new lanes after first failure")
    p.add_argument("--dry-run", action="store_true", help="Plan and emit telemetry without running commands")
    p.add_argument("--json-out", type=Path, default=None, help="Write structured telemetry JSON to path")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    report_path = args.json_out
    try:
        selected_lanes = args.lanes if args.lanes is not None else (list(lanes_for_tier(args.tier)) if args.tier else None)
        report = run_swarm(
            root=args.root,
            build_dir=args.build_dir,
            selected_lanes=selected_lanes,
            exclude_lanes=args.exclude,
            max_workers=args.max_workers,
            max_cargo_workers=args.max_cargo_workers,
            cargo_build_jobs=args.cargo_build_jobs,
            max_retries=args.max_retries,
            retry_policy=args.retry_policy,
            allow_known_ignored=args.allow_known_ignored,
            dry_run=args.dry_run,
            fail_fast=args.fail_fast,
        )
    except ValueError as exc:
        print(f"verify_swarm: {exc}", file=sys.stderr)
        return 2

    try:
        if report_path is not None:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError) as exc:
        print(f"verify_swarm: failed writing report: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    if sys.argv[1:2] == ["--cargo-test-runner"]:
        if len(sys.argv) < 4:
            raise SystemExit("expected a checkout root and Cargo test executable")
        raise SystemExit(_run_checked_test(Path(sys.argv[2]), *sys.argv[3:]))
    raise SystemExit(main())
