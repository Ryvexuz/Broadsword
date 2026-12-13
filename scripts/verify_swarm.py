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
from datetime import datetime, timezone
import functools
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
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
LARE_EXPERIMENT_SCHEMA = "broadsword-lare-experiment-v1"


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
_PY_RAN_RE = re.compile(r"\bRan\s+(?P<count>\d+)\s+tests?\s+in\b")
_PY_SKIPPED_RE = re.compile(r"\bskipped=(?P<skipped>\d+)\b")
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


_PATH_RUN_RE = re.compile(rb"(?:[A-Za-z]:[/\\]|[/\\]{2}\?[/\\]|/(?:Users|home|tmp|var|mnt)/)[A-Za-z0-9_./:\\-]{6,}")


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


def sanitize_foreign_build_artifacts(root: Path, target_dir: Path) -> list[str]:
    """Remove only `.exe`/`.d` (and companion `.pdb`) binaries referencing foreign worktrees.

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
                    data = p.read_bytes()
                except OSError:
                    continue
                if b"worktrees" not in data.lower():
                    continue
                contaminated = False
                for m in _PATH_RUN_RE.finditer(data):
                    candidate = m.group(0).decode("utf-8", errors="ignore")
                    if _is_foreign_worktree_ref(candidate, active_norm):
                        contaminated = True
                        break
                if not contaminated:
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


def _native_targets(root: Path) -> list[CommandSpec]:
    inventory = root / "projects/forge/native/integration_suites.json"
    try:
        suites = json.loads(inventory.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read native suite inventory {inventory}: {exc}") from exc
    if not isinstance(suites, list) or len(suites) < 9:
        raise ValueError("missing required native suites in inventory")

    targets: list[CommandSpec] = []
    seen: set[tuple[str, str]] = set()
    for row in suites:
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError(f"invalid native suite entry: {row!r}")
        package, test, minimum = row
        if not all(isinstance(s, str) and re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_-]*", s) for s in (package, test)):
            raise ValueError(f"invalid native suite name: {row!r}")
        if type(minimum) is not int or minimum < 1 or (package, test) in seen:
            raise ValueError(f"duplicate native suite or invalid minimum: {row!r}")
        seen.add((package, test))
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
    return targets


def default_lanes(root: Path, *, include_native: bool = True) -> dict[str, LaneSpec]:
    py = _norm_python()
    forge_manifest = "projects/forge/Cargo.toml"
    warp_env: dict[str, str] = {}
    if os.name == "nt":
        warp_env = {
            "WGPU_BACKEND": "dx12",
            "WGPU_ADAPTER_NAME": "Microsoft Basic Render Driver",
        }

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
                CommandSpec(argv=(py, "-I", "scripts/test_main_provenance.py")),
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
                    ),
                    env=warp_env,
                    require_path=forge_manifest,
                ),
            ),
            uses_cargo=True,
        ),
    }


def check_zero_skip(
    stdout: str,
    stderr: str,
    *,
    expect_tests: bool = True,
    allow_known_ignored: bool = False,
    native_min_passed: int | None = None,
) -> tuple[int, int, str | None]:
    """Parse Rust libtest / Python unittest output and enforce zero-skip policy."""
    combined = f"{stdout}\n{stderr}"
    if native_min_passed is not None:
        # Each invocation selects exactly one Rust test binary. A Python summary
        # or an aggregate across other binaries cannot satisfy its minimum.
        summaries = [m for line in stdout.splitlines() if (m := _RUST_SUMMARY_RE.match(line))]
        if len(summaries) != 1:
            return 0, 0, f"zero-skip violation: expected one native test summary, got {len(summaries)}"
        summary = summaries[0]
        passed, ignored = int(summary["passed"]), int(summary["ignored"])
        if (
            summary["status"] != "ok" or passed < native_min_passed or ignored
            or any(int(summary[key]) for key in ("failed", "measured", "filtered"))
        ):
            return passed, ignored, f"zero-skip violation: native minimum {native_min_passed}, {summary[0]}"
        return passed, ignored, None

    passed = 0
    skipped = 0
    saw_summary = False

    for m in _RUST_SUMMARY_RE.finditer(combined):
        saw_summary = True
        p = int(m.group("passed"))
        f = int(m.group("failed"))
        ig = int(m.group("ignored"))
        passed += p
        skipped += ig
        if f > 0:
            return passed, skipped, f"rust test summary reported {f} failed test(s)"
        if ig > 0 and not allow_known_ignored:
            return passed, skipped, f"zero-skip violation: rust test summary reported {ig} ignored test(s)"

    for m in _PY_RAN_RE.finditer(combined):
        saw_summary = True
        passed += int(m.group("count"))

    for m in _PY_SKIPPED_RE.finditer(combined):
        s = int(m.group("skipped"))
        skipped += s
        if s > 0 and not allow_known_ignored:
            return passed, skipped, f"zero-skip violation: python unittest reported {s} skipped test(s)"

    if expect_tests and not saw_summary:
        return passed, skipped, "zero-skip violation: expected test summary output, got none"
    if expect_tests and passed == 0:
        return passed, skipped, "zero-skip violation: 0 tests executed"

    return passed, skipped, None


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
            "tests_passed": 0,
            "tests_skipped": 0,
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
            record = {
                "argv": list(cmd.argv),
                "cwd": str(cwd),
                "returncode": None,
                "duration_s": 0.0,
                "tests_passed": 0,
                "tests_skipped": 0,
            }
            if cmd.native_min_passed is not None:
                record["native_min_passed"] = cmd.native_min_passed
            result["commands"].append(record)
            if dry_run:
                record.update(dry_run=True, returncode=0)
                continue

            env = dict(base_env)
            env.update(cmd.env)
            attempt = 0
            while True:
                record["retries"] = attempt
                started = time.monotonic()
                try:
                    res = exec_fn(cmd.argv, cwd, env)
                except BaseException as exc:
                    # No child exit code exists when the launch itself fails.
                    record["duration_s"] = round(time.monotonic() - started, 4)
                    record["error"] = (
                        f"command `{' '.join(cmd.argv)}` in `{cwd}`: {type(exc).__name__}: {exc}"
                    )
                    result.update(status="failed", error=record["error"])
                    return

                result["peak_rss_mib"] = max(result["peak_rss_mib"], res.peak_rss_mib)
                passed, skipped, zerr = check_zero_skip(
                    res.stdout,
                    res.stderr,
                    expect_tests=cmd.expect_tests,
                    allow_known_ignored=allow_known_ignored,
                    native_min_passed=cmd.native_min_passed,
                )
                if zerr and cmd.native_min_passed is not None:
                    detail = next((line for line in res.stderr.splitlines() if line.startswith("error:")), "")
                    zerr = f"{' '.join(cmd.argv)}: {zerr} {detail}".rstrip()
                cmd_ok = res.returncode == 0 and zerr is None
                if not cmd_ok and attempt < max_retries and (
                    retry_policy == "always"
                    or (retry_policy == "transient" and _is_transient_failure(res))
                ):
                    attempt += 1
                    result["retries"] += 1
                    continue

                result["tests_passed"] += passed
                result["tests_skipped"] += skipped
                record.update(
                    returncode=res.returncode,
                    duration_s=round(res.duration_s, 4),
                    peak_rss_mib=round(res.peak_rss_mib, 3),
                    tests_passed=passed,
                    tests_skipped=skipped,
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
    tests_passed = sum(r["tests_passed"] for r in lane_results.values())
    tests_skipped = sum(r["tests_skipped"] for r in lane_results.values())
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
        "verified_tests_per_s": round(tests_passed / wall_s, 4),
        "lanes_total": len(topo_order),
        "lanes_passed": lanes_passed,
        "lanes_failed": lanes_failed,
        "lanes_blocked": lanes_blocked,
        "tests_passed": tests_passed,
        "tests_skipped": tests_skipped,
        "zero_skip_violations": zero_skip_violations,
        "sanitized_foreign_artifacts": sanitized_artifacts,
        "order": topo_order,
        "lanes": [lane_results[n] for n in topo_order],
    }


EVIDENCE_SCHEMA_VERSION = "broadsword-evidence-v1"
VALID_VERDICTS: tuple[str, ...] = ("PASS", "PASS_WITH_CAVEATS", "FAIL")
VALID_CARGO_PROFILES: tuple[str, ...] = ("dev", "release")
_HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_PLACEHOLDER_RE = re.compile(r"<[^>]+>|REPLACE_WITH_|\b(?:TBD|TODO|XXX)\b", re.I)
_COMPARATOR_VERDICT_RE = re.compile(r"^(?:PASS|FAIL|MIXED|LOSS|EQUAL)(?:_[A-Z0-9]+)*$")
_PERF_CLAIM_RE = re.compile(
    r"\b(?:perf(?:ormance)?|bench(?:mark)?|speedup|optimi[sz](?:e|ation)|nedo|solver|render|accuracy|throughput|latency|headroom|compar(?:e|ator))\b",
    re.I,
)
_PERF_METRIC_KEYS = frozenset({
    "speedup",
    "throughput",
    "iterations",
    "flops",
    "cv_pct",
    "regression_pct",
    "tier0_speedup",
    "size_reduction_pct",
})
_SW_FALLBACK_GPU_RE = re.compile(
    r"(?:microsoft\s+basic\s+render\s+driver|\bllvmpipe\b|\bswiftshader\b|\bwarp\b|software[-_\s]emulation|software[-_\s]fallback|cpu[-_\s]fallback)",
    re.I,
)
_HW_GPU_METRIC_RE = re.compile(r"^(?:hardware_gpu_.*|gpu_hardware_.*|gpu_speedup)$", re.I)
_TAUTOLOGY_RE = re.compile(
    r"\b(?:tautolog\w*|mock[_\s-]*vs[_\s-]*mock|self[_\s-]*comparison|unwrap_or_default|skip[_\s-]*assert\w*|fake[_\s-]*pass|mock\s+test\s+only|always\s+pass)\b|assert!\(\s*true\s*\)",
    re.I,
)
_MD_JSON_FENCE_RE = re.compile(r"```json\s*\n(.*?)\n```", re.DOTALL | re.IGNORECASE)
_MIN_DISK_FLOOR_GB = 20.0


def _has_placeholder(val: object) -> bool:
    return not isinstance(val, str) or not val.strip() or bool(_PLACEHOLDER_RE.search(val))


def _is_finite_number(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _is_nonneg_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val >= 0


def _iter_strings(obj: object) -> Iterable[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, Mapping):
        for v in obj.values():
            yield from _iter_strings(v)
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            yield from _iter_strings(item)


def _is_safe_rel_path(rel_path: object) -> bool:
    if not isinstance(rel_path, str) or not rel_path or "\x00" in rel_path or "\\" in rel_path:
        return False
    if rel_path.startswith("/"):
        return False
    if len(rel_path) >= 2 and rel_path[1] == ":":
        return False
    parts = rel_path.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return False
    return True


def _resolve_under_root(root: Path, rel_path: str) -> Path | None:
    if not _is_safe_rel_path(rel_path):
        return None
    root_resolved = root.resolve()
    cand = (root_resolved / rel_path).resolve()
    try:
        cand.relative_to(root_resolved)
    except ValueError:
        return None
    return cand


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _git_head_sha(repo_dir: Path) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "--verify", "HEAD^{commit}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise ValueError(f"failed to resolve git HEAD in {repo_dir}: {res.stderr.strip()}")
    sha = res.stdout.strip().lower()
    if not _HEX40_RE.fullmatch(sha):
        raise ValueError(f"invalid git SHA in {repo_dir}: {sha!r}")
    return sha


def _git_dirty_files(repo_dir: Path, prefix: str = "") -> list[str]:
    res = subprocess.run(
        ["git", "-C", str(repo_dir), "status", "-z", "--porcelain", "-uall"],
        capture_output=True,
        check=False,
    )
    if res.returncode != 0:
        raise ValueError(
            f"failed to inspect git status in {repo_dir}: {res.stderr.decode('utf-8', errors='replace').strip()}"
        )
    entries = res.stdout.split(b"\0")
    out: list[str] = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        xy = entry[:2].decode("ascii", errors="replace")
        p = entry[3:].decode("utf-8", errors="replace").replace("\\", "/")
        out.append(f"{prefix}{p}" if prefix else p)
        if ("R" in xy or "C" in xy) and i < len(entries) and entries[i]:
            p2 = entries[i].decode("utf-8", errors="replace").replace("\\", "/")
            out.append(f"{prefix}{p2}" if prefix else p2)
            i += 1
    return sorted(set(out))


def collect_revisions(root: Path, forge_dir: Path | None = None) -> dict:
    root_path = root.resolve()
    forge_path = (forge_dir if forge_dir is not None else root_path / "projects" / "forge").resolve()
    broadsword_sha = _git_head_sha(root_path)
    forge_sha = _git_head_sha(forge_path)
    dirty = _git_dirty_files(root_path)
    if forge_path != root_path and (forge_path / ".git").exists():
        dirty.extend(_git_dirty_files(forge_path, prefix="projects/forge/"))
    return {
        "broadsword_root": broadsword_sha,
        "forge": forge_sha,
        "dirty_files": sorted(set(dirty)),
    }


def _detect_ram_gb() -> float:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", wintypes.DWORD),
                ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        if k32.GlobalMemoryStatusEx(ctypes.byref(st)) and st.ullTotalPhys > 0:
            return round(st.ullTotalPhys / float(1024**3), 2)
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    return round(int(parts[1]) / float(1024**2), 2)
    return 0.0


@functools.lru_cache(maxsize=1)
def _detect_rustc_version() -> str:
    try:
        res = subprocess.run(["rustc", "--version"], capture_output=True, text=True, check=False)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except OSError:
        pass
    return "unknown"


def collect_environment(*, cargo_profile: str = "dev") -> dict:
    if cargo_profile not in VALID_CARGO_PROFILES:
        raise ValueError(f"invalid cargo_profile `{cargo_profile}`; expected one of {VALID_CARGO_PROFILES}")
    ram_gb = _detect_ram_gb()
    if ram_gb <= 0.0:
        raise ValueError("unable to detect positive host RAM size")
    gpu = os.environ.get("WGPU_ADAPTER_NAME") or None
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})".strip(),
        "cpu": (platform.processor() or platform.machine() or "unknown").strip(),
        "gpu": gpu,
        "ram_gb": ram_gb,
        "rustc_version": _detect_rustc_version(),
        "python_version": platform.python_version(),
        "cargo_profile": cargo_profile,
    }


def compute_artifact_hashes(root: Path, rel_paths: Iterable[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in rel_paths:
        norm = str(raw).replace("\\", "/")
        resolved = _resolve_under_root(root, norm)
        if resolved is None:
            raise ValueError(f"unsafe or invalid relative artifact path: {raw!r}")
        if not resolved.is_file():
            raise ValueError(f"artifact file not found for hashing: {norm}")
        out[norm] = _sha256_file(resolved)
    return dict(sorted(out.items()))


def build_evidence_record(
    *,
    claim_or_gate_id: str,
    command: Sequence[str],
    counts: Mapping[str, int],
    metrics: Mapping[str, float | int],
    verdict: str,
    root: Path | None = None,
    forge_dir: Path | None = None,
    revisions: Mapping | None = None,
    environment: Mapping | None = None,
    repetitions: int = 1,
    artifact_paths: Iterable[str] = (),
    artifact_hashes_sha256: Mapping[str, str] | None = None,
    comparator_results: Iterable[Mapping] = (),
    timestamp_utc: str | None = None,
    cargo_profile: str = "dev",
    require_nonempty_hashes: bool = True,
    require_comparators: bool = False,
) -> dict:
    root_path = (root or repo_root()).resolve()
    rev_dict = dict(revisions) if revisions is not None else collect_revisions(root_path, forge_dir=forge_dir)
    env_dict = dict(environment) if environment is not None else collect_environment(cargo_profile=cargo_profile)

    if artifact_hashes_sha256 is not None:
        hashes = {str(k).replace("\\", "/"): str(v).lower() for k, v in artifact_hashes_sha256.items()}
    else:
        hashes = compute_artifact_hashes(root_path, artifact_paths)

    ts = timestamp_utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    record = {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "claim_or_gate_id": claim_or_gate_id,
        "timestamp_utc": ts,
        "revisions": rev_dict,
        "environment": env_dict,
        "command": list(command),
        "repetitions": repetitions,
        "counts": {
            "passed": counts.get("passed"),
            "failed": counts.get("failed"),
            "ignored": counts.get("ignored", 0),
            "skipped": counts.get("skipped", 0),
        },
        "metrics": dict(metrics),
        "artifact_hashes_sha256": hashes,
        "comparator_results": [dict(c) for c in comparator_results],
        "verdict": verdict,
    }
    errs = validate_evidence_record(
        record,
        root=root_path if artifact_paths and artifact_hashes_sha256 is None else None,
        require_nonempty_hashes=require_nonempty_hashes,
        require_comparators=require_comparators,
    )
    if errs:
        raise ValueError("invalid broadsword-evidence-v1 record: " + "; ".join(errs))
    return record


def swarm_report_to_evidence(
    report: Mapping,
    *,
    claim_or_gate_id: str = "verify_swarm",
    root: Path | None = None,
    forge_dir: Path | None = None,
    command: Sequence[str] = ("python", "-I", "-B", "scripts/verify_swarm.py"),
    artifact_paths: Iterable[str] = (),
    artifact_hashes_sha256: Mapping[str, str] | None = None,
    comparator_results: Iterable[Mapping] = (),
    revisions: Mapping | None = None,
    environment: Mapping | None = None,
) -> dict:
    passed = int(report.get("tests_passed", 0))
    skipped = int(report.get("tests_skipped", 0))
    failed = int(report.get("lanes_failed", 0)) + int(report.get("lanes_blocked", 0))
    ok = bool(report.get("ok", False))
    verdict = "PASS" if (ok and failed == 0 and skipped == 0) else "FAIL"
    return build_evidence_record(
        claim_or_gate_id=claim_or_gate_id,
        command=list(command),
        counts={"passed": passed, "failed": failed, "ignored": 0, "skipped": skipped},
        metrics={
            "wall_s": float(report.get("wall_s", 0.0)),
            "productive_s": float(report.get("productive_s", 0.0)),
            "blocked_s": float(report.get("blocked_s", 0.0)),
            "idle_s": float(report.get("idle_s", 0.0)),
            "peak_rss_mib": float(report.get("peak_rss_mib", 0.0)),
            "verified_throughput": float(report.get("verified_throughput", 0.0)),
        },
        verdict=verdict,
        root=root,
        forge_dir=forge_dir,
        revisions=revisions,
        environment=environment,
        repetitions=1,
        artifact_paths=artifact_paths,
        artifact_hashes_sha256=artifact_hashes_sha256,
        comparator_results=comparator_results,
        require_nonempty_hashes=bool(artifact_paths or artifact_hashes_sha256),
    )


def evidence_to_lare_record(
    evidence: Mapping,
    *,
    experiment_id: str,
    hypothesis: str,
    metric_name: str = "wall_s",
    baseline_value: float | None = None,
    comparator_label: str | None = None,
) -> dict:
    """Project a validated `broadsword-evidence-v1` record into a LARE-compatible experiment ledger entry.

    Strictly Broadsword-internal (`quarantine_scope = "broadsword-only"`): preserves `LL@93aa30c` read-only quarantine.
    """
    if not isinstance(experiment_id, str) or not experiment_id.strip():
        raise ValueError("experiment_id must be non-empty")
    if not isinstance(hypothesis, str) or not hypothesis.strip():
        raise ValueError("hypothesis must be non-empty")
    metrics = evidence.get("metrics") if isinstance(evidence.get("metrics"), Mapping) else {}
    if metric_name not in metrics:
        raise ValueError(f"metric `{metric_name}` not present in evidence.metrics")
    val = float(metrics[metric_name])
    if not math.isfinite(val):
        raise ValueError(f"metric `{metric_name}` must be finite")
    delta = (val - float(baseline_value)) if baseline_value is not None else None
    verdict = str(evidence.get("verdict") or "FAIL")
    decision = "KEEP" if (verdict == "PASS" and (delta is None or delta <= 0.0)) else ("NEEDS_TRIAGE" if verdict == "PASS" else "DISCARD")
    return {
        "schema_version": LARE_EXPERIMENT_SCHEMA,
        "quarantine_scope": "broadsword-only",
        "experiment_id": experiment_id.strip(),
        "hypothesis": hypothesis.strip(),
        "timestamp_utc": evidence.get("timestamp_utc"),
        "claim_or_gate_id": evidence.get("claim_or_gate_id"),
        "revisions": dict(evidence.get("revisions") or {}),
        "metric": {
            "name": metric_name,
            "value": val,
            "baseline": float(baseline_value) if baseline_value is not None else None,
            "delta": delta,
        },
        "comparator": comparator_label,
        "verdict": verdict,
        "decision": decision,
        "counts": dict(evidence.get("counts") or {}),
        "artifact_hashes_sha256": dict(evidence.get("artifact_hashes_sha256") or {}),
    }


def validate_evidence_record(
    record: object,
    *,
    root: Path | None = None,
    expected_broadsword_sha: str | None = None,
    expected_forge_sha: str | None = None,
    require_nonempty_hashes: bool = True,
    require_comparators: bool = False,
    allow_known_ignored: bool = False,
) -> list[str]:
    """Deterministically validate a `broadsword-evidence-v1` record; empty list means valid."""
    errors: list[str] = []
    if not isinstance(record, Mapping):
        return ["evidence record must be a JSON object"]

    if record.get("schema_version") != EVIDENCE_SCHEMA_VERSION:
        errors.append(
            f"schema_version must be {EVIDENCE_SCHEMA_VERSION!r}, got {record.get('schema_version')!r}"
        )

    cgid = record.get("claim_or_gate_id")
    if _has_placeholder(cgid):
        errors.append("claim_or_gate_id must be a non-empty string without placeholders")
        cgid_str = ""
    else:
        cgid_str = str(cgid)

    ts = record.get("timestamp_utc")
    if not isinstance(ts, str) or not ts.strip():
        errors.append("timestamp_utc must be a non-empty ISO-8601 string")
    else:
        ts_norm = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
        try:
            dt = datetime.fromisoformat(ts_norm)
            if dt.tzinfo is None:
                errors.append("timestamp_utc must include timezone offset or 'Z'")
        except ValueError:
            errors.append(f"timestamp_utc is not valid ISO-8601: {ts!r}")

    rev = record.get("revisions")
    if not isinstance(rev, Mapping):
        errors.append("revisions must be an object")
    else:
        bs_sha = rev.get("broadsword_root")
        fg_sha = rev.get("forge")
        if not isinstance(bs_sha, str) or not _HEX40_RE.fullmatch(bs_sha):
            errors.append(f"revisions.broadsword_root must be a 40-hex lowercase SHA, got {bs_sha!r}")
        elif expected_broadsword_sha is not None and bs_sha != expected_broadsword_sha.lower():
            errors.append(
                f"revisions.broadsword_root mismatch: got {bs_sha}, expected {expected_broadsword_sha.lower()}"
            )
        if not isinstance(fg_sha, str) or not _HEX40_RE.fullmatch(fg_sha):
            errors.append(f"revisions.forge must be a 40-hex lowercase SHA, got {fg_sha!r}")
        elif expected_forge_sha is not None and fg_sha != expected_forge_sha.lower():
            errors.append(
                f"revisions.forge mismatch: got {fg_sha}, expected {expected_forge_sha.lower()}"
            )
        dirty = rev.get("dirty_files")
        if not isinstance(dirty, list) or not all(isinstance(x, str) and bool(x) for x in dirty):
            errors.append("revisions.dirty_files must be a list of non-empty strings")

    env = record.get("environment")
    sw_fallback = False
    sw_token_found = False
    if not isinstance(env, Mapping):
        errors.append("environment must be an object")
    else:
        for k in ("os", "cpu", "rustc_version", "python_version"):
            val = env.get(k)
            if _has_placeholder(val):
                errors.append(f"environment.{k} must be a non-empty string without placeholders")
        gpu = env.get("gpu", "__MISSING__")
        if gpu == "__MISSING__" or (gpu is not None and _has_placeholder(gpu)):
            errors.append("environment.gpu must be null or a non-empty string")
        ram_gb = env.get("ram_gb")
        if not _is_finite_number(ram_gb) or float(ram_gb) <= 0.0:
            errors.append("environment.ram_gb must be a finite number > 0")
        prof = env.get("cargo_profile")
        if prof not in VALID_CARGO_PROFILES:
            errors.append(f"environment.cargo_profile must be one of {VALID_CARGO_PROFILES}, got {prof!r}")
        if "is_software_fallback" in env:
            if not isinstance(env["is_software_fallback"], bool):
                errors.append("environment.is_software_fallback must be boolean")
            else:
                sw_fallback = env["is_software_fallback"]

        # Software GPU / renderer token detection across environment + hardware metadata
        for src_label, src_val in (("environment", env), ("hardware", record.get("hardware"))):
            for s in _iter_strings(src_val):
                if _SW_FALLBACK_GPU_RE.search(s):
                    sw_token_found = True
                    break
        if sw_token_found:
            if "is_software_fallback" not in env or env.get("is_software_fallback") is not True:
                errors.append(
                    "software-emulation GPU/renderer detected: environment.is_software_fallback must be explicitly true"
                )
            sw_fallback = True

    cmd = record.get("command")
    if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) and bool(x.strip()) for x in cmd):
        errors.append("command must be a non-empty list of non-empty strings")
    else:
        joined_cmd = " ".join(cmd).strip().lower()
        if joined_cmd in {"true", "echo ok", "cmd /c echo ok", "powershell -c true"}:
            errors.append(f"command {cmd!r} is a trivial no-op, not real verification")

    reps = record.get("repetitions")
    if not _is_nonneg_int(reps) or int(reps) < 1:
        errors.append("repetitions must be an integer >= 1")

    counts = record.get("counts")
    if not isinstance(counts, Mapping):
        errors.append("counts must be an object")
    else:
        for ck in ("passed", "failed", "ignored", "skipped"):
            if not _is_nonneg_int(counts.get(ck)):
                errors.append(f"counts.{ck} must be a non-negative integer")

    metrics = record.get("metrics")
    metrics_ok: Mapping = {}
    if not isinstance(metrics, Mapping) or not metrics:
        errors.append("metrics must be a non-empty object")
    else:
        metrics_ok = metrics
        if not _is_finite_number(metrics.get("wall_s")) or float(metrics["wall_s"]) < 0.0:
            errors.append("metrics.wall_s must be a finite number >= 0")
        for mk, mv in metrics.items():
            if not isinstance(mk, str) or not mk:
                errors.append("metrics keys must be non-empty strings")
                continue
            if isinstance(mv, str) and _SW_FALLBACK_GPU_RE.search(mv):
                sw_token_found = True
                if not isinstance(env, Mapping) or env.get("is_software_fallback") is not True:
                    errors.append(
                        f"metrics.{mk} references software emulation ({mv!r}) without environment.is_software_fallback=true"
                    )
                sw_fallback = True
            elif not _is_finite_number(mv):
                errors.append(f"metrics.{mk} must be a finite number")

    if sw_fallback or sw_token_found:
        hw_metrics = [k for k in metrics_ok if _HW_GPU_METRIC_RE.match(str(k))]
        if hw_metrics:
            errors.append(
                f"software-fallback environment cannot claim hardware GPU acceleration metrics: {', '.join(sorted(hw_metrics))}"
            )

    hashes = record.get("artifact_hashes_sha256")
    if not isinstance(hashes, Mapping):
        errors.append("artifact_hashes_sha256 must be an object")
    else:
        if require_nonempty_hashes and not hashes:
            errors.append("artifact_hashes_sha256 must not be empty")
        for rel, digest in hashes.items():
            if not _is_safe_rel_path(rel):
                errors.append(f"artifact_hashes_sha256 contains unsafe path {rel!r}")
                continue
            if not isinstance(digest, str) or not _HEX64_RE.fullmatch(digest):
                errors.append(f"artifact_hashes_sha256[{rel!r}] must be 64-hex lowercase SHA-256")
                continue
            if root is not None:
                fpath = _resolve_under_root(root, rel)
                if fpath is None or not fpath.is_file():
                    errors.append(f"artifact missing on disk: {rel}")
                else:
                    actual = _sha256_file(fpath)
                    if actual != digest:
                        errors.append(f"artifact SHA-256 mismatch for {rel}: recorded {digest}, actual {actual}")

    comps = record.get("comparator_results")
    is_perf_claim = (
        require_comparators
        or bool(_PERF_CLAIM_RE.search(cgid_str))
        or any(k in metrics_ok for k in _PERF_METRIC_KEYS)
    )
    if not isinstance(comps, list):
        errors.append("comparator_results must be a list")
    else:
        if is_perf_claim and not comps:
            errors.append(
                "performance/optimization/benchmark/comparator claim requires non-empty comparator_results"
            )
        for idx, item in enumerate(comps):
            if not isinstance(item, Mapping):
                errors.append(f"comparator_results[{idx}] must be an object")
                continue
            cname = item.get("comparator")
            if _has_placeholder(cname):
                errors.append(f"comparator_results[{idx}].comparator must be a non-empty string without placeholders")
            elif cgid_str and str(cname).strip().lower() == cgid_str.strip().lower():
                errors.append(
                    f"comparator_results[{idx}].comparator ({cname!r}) cannot equal claim_or_gate_id (self-comparison)"
                )

            eq_basis = item.get("equivalence_basis")
            mw = item.get("matched_work")
            mp = item.get("matched_precision")
            has_eq = isinstance(eq_basis, str) and not _has_placeholder(eq_basis)
            has_matched = (
                isinstance(mw, str)
                and not _has_placeholder(mw)
                and isinstance(mp, str)
                and not _has_placeholder(mp)
            )
            if not (has_eq or has_matched):
                errors.append(
                    f"comparator_results[{idx}] must declare non-empty equivalence_basis or both matched_work and matched_precision"
                )

            for mkey in ("baseline_metrics", "candidate_metrics"):
                mval = item.get(mkey)
                if not isinstance(mval, Mapping) or not mval:
                    errors.append(f"comparator_results[{idx}].{mkey} must be a non-empty metrics object")
                else:
                    for k, v in mval.items():
                        if not isinstance(k, str) or not k or not _is_finite_number(v):
                            errors.append(
                                f"comparator_results[{idx}].{mkey}[{k!r}] must be a finite number"
                            )
                    if (sw_fallback or sw_token_found) and any(_HW_GPU_METRIC_RE.match(str(k)) for k in mval):
                        errors.append(
                            f"comparator_results[{idx}].{mkey} cannot report hardware GPU acceleration under software fallback"
                        )

            cverdict = item.get("verdict")
            if cverdict is None:
                cverdict = item.get("status") or item.get("outcome")
            if not isinstance(cverdict, str) or not _COMPARATOR_VERDICT_RE.fullmatch(cverdict.strip()):
                errors.append(
                    f"comparator_results[{idx}].verdict must be PASS/FAIL/MIXED/LOSS/EQUAL (got {cverdict!r})"
                )

            if "losing_cases" not in item or not isinstance(item["losing_cases"], list) or any(
                not isinstance(x, str) for x in item["losing_cases"]
            ):
                errors.append(
                    f"comparator_results[{idx}].losing_cases must be a list of strings (use [] if none)"
                )

    verdict = record.get("verdict")
    if verdict not in VALID_VERDICTS:
        errors.append(f"verdict must be one of {VALID_VERDICTS}, got {verdict!r}")
    elif isinstance(counts, Mapping):
        if verdict == "PASS":
            if _is_nonneg_int(counts.get("failed")) and int(counts["failed"]) > 0:
                errors.append("verdict cannot be PASS when counts.failed > 0")
            if not allow_known_ignored:
                if _is_nonneg_int(counts.get("ignored")) and int(counts["ignored"]) > 0:
                    errors.append("verdict cannot be PASS when counts.ignored > 0")
                if _is_nonneg_int(counts.get("skipped")) and int(counts["skipped"]) > 0:
                    errors.append("verdict cannot be PASS when counts.skipped > 0")
        if verdict in ("PASS", "PASS_WITH_CAVEATS") and _is_nonneg_int(counts.get("passed")) and int(counts["passed"]) == 0:
            is_bench_only = record.get("benchmark_only") is True and isinstance(comps, list) and len(comps) > 0
            if not is_bench_only:
                errors.append(
                    "counts.passed == 0 cannot pass unless benchmark_only=true with non-empty comparator_results"
                )

    # Anti-tautology marker scan
    scan_blobs = [cgid_str]
    if isinstance(cmd, list):
        scan_blobs.extend(str(x) for x in cmd)
    for key in ("notes", "summary", "assertion", "assertions"):
        if key in record:
            scan_blobs.append(json.dumps(record[key]))
    if isinstance(comps, list):
        scan_blobs.append(json.dumps(comps))
    for blob in scan_blobs:
        m = _TAUTOLOGY_RE.search(blob)
        if m:
            errors.append(f"tautological test/assertion marker detected: {m.group(0)!r}")
            break

    return errors


def load_evidence_payloads(path: Path) -> object:
    """Load JSON evidence file, or extract `broadsword-evidence-v1` JSON fences from a Markdown report."""
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() != ".md":
        return json.loads(raw)
    extracted: list[object] = []
    for match in _MD_JSON_FENCE_RE.finditer(raw):
        block = match.group(1).strip()
        if EVIDENCE_SCHEMA_VERSION not in block:
            continue
        parsed = json.loads(block)
        extracted.append(parsed)
    if not extracted:
        raise ValueError(f"no `{EVIDENCE_SCHEMA_VERSION}` JSON code blocks found in {path}")
    return extracted if len(extracted) > 1 else extracted[0]


def validate_evidence_bundle(
    payload: object,
    *,
    root: Path | None = None,
    expected_broadsword_sha: str | None = None,
    expected_forge_sha: str | None = None,
    require_nonempty_hashes: bool = True,
    require_comparators: bool = False,
    allow_known_ignored: bool = False,
) -> list[str]:
    """Validate either a single `broadsword-evidence-v1` record or a list/envelope of records."""
    records: list[tuple[str, object]] = []
    if isinstance(payload, list):
        if not payload:
            return ["evidence bundle list must not be empty"]
        records = [(f"[{idx}]", item) for idx, item in enumerate(payload)]
    elif isinstance(payload, Mapping):
        if "schema_version" in payload:
            records = [("record", payload)]
        else:
            for key in ("entries", "results", "records"):
                if key in payload:
                    items = payload[key]
                    if not isinstance(items, list) or not items:
                        return [f"evidence bundle `{key}` must be a non-empty list"]
                    records = [(f"{key}[{idx}]", item) for idx, item in enumerate(items)]
                    break
            else:
                return ["evidence payload missing schema_version and entries/results/records"]
    else:
        return ["evidence payload must be a JSON object or list"]

    errors: list[str] = []
    for label, rec in records:
        rec_errs = validate_evidence_record(
            rec,
            root=root,
            expected_broadsword_sha=expected_broadsword_sha,
            expected_forge_sha=expected_forge_sha,
            require_nonempty_hashes=require_nonempty_hashes,
            require_comparators=require_comparators,
            allow_known_ignored=allow_known_ignored,
        )
        for err in rec_errs:
            errors.append(f"{label}: {err}")
    return errors


def validate_headroom_gate(
    spec: object,
    samples: Mapping[str, Sequence[float]] | None = None,
    *,
    peak_rss_mib: float | None = None,
    disk_free_gb: float | None = None,
) -> list[str]:
    """Validate workload headroom gate spec and (if samples supplied) fail closed on CV/regression/headroom violations."""
    errors: list[str] = []
    if not isinstance(spec, Mapping):
        return ["headroom gate spec must be an object"]
    workloads = spec.get("workloads")
    if not isinstance(workloads, Mapping) or not workloads:
        return ["headroom gate spec must contain a non-empty `workloads` object"]

    if peak_rss_mib is not None and (not _is_finite_number(peak_rss_mib) or float(peak_rss_mib) < 0.0):
        errors.append("peak_rss_mib must be a finite number >= 0")
    if disk_free_gb is not None and (not _is_finite_number(disk_free_gb) or float(disk_free_gb) < 0.0):
        errors.append("disk_free_gb must be a finite number >= 0")

    for name, cfg in sorted(workloads.items()):
        if not isinstance(name, str) or not name.strip():
            errors.append("workload name must be a non-empty string")
            continue
        if not isinstance(cfg, Mapping):
            errors.append(f"workload `{name}` config must be an object")
            continue

        kind = cfg.get("kind", "suite")
        if kind not in ("suite", "micro"):
            errors.append(f"workload `{name}`.kind must be 'suite' or 'micro', got {kind!r}")
            min_allowed_reps = 3
        else:
            min_allowed_reps = 5 if kind == "micro" else 3

        min_reps = cfg.get("min_repetitions")
        if not _is_nonneg_int(min_reps) or int(min_reps) < min_allowed_reps:
            errors.append(
                f"workload `{name}`.min_repetitions must be an integer >= {min_allowed_reps} for kind={kind!r}"
            )

        max_reg = cfg.get("max_regression_pct")
        if not _is_finite_number(max_reg) or float(max_reg) < 0.0:
            errors.append(f"workload `{name}`.max_regression_pct must be a finite number >= 0")

        max_cv = cfg.get("max_cv_pct")
        if not _is_finite_number(max_cv) or float(max_cv) <= 0.0:
            errors.append(f"workload `{name}`.max_cv_pct must be a finite number > 0")

        req_hr = cfg.get("required_headroom_pct")
        if not _is_finite_number(req_hr) or float(req_hr) < 0.0 or float(req_hr) >= 100.0:
            errors.append(f"workload `{name}`.required_headroom_pct must be a finite number in [0, 100)")

        base_med = cfg.get("baseline_median_ms")
        if not _is_finite_number(base_med) or float(base_med) <= 0.0:
            errors.append(f"workload `{name}`.baseline_median_ms must be a finite number > 0")

        max_rss = cfg.get("max_rss_mib")
        if max_rss is not None and (not _is_finite_number(max_rss) or float(max_rss) <= 0.0):
            errors.append(f"workload `{name}`.max_rss_mib must be a finite number > 0 when present")

        disk_floor = cfg.get("disk_floor_gb", _MIN_DISK_FLOOR_GB)
        if not _is_finite_number(disk_floor) or float(disk_floor) < _MIN_DISK_FLOOR_GB:
            errors.append(f"workload `{name}`.disk_floor_gb must be a finite number >= {_MIN_DISK_FLOOR_GB}")

        if disk_free_gb is not None and _is_finite_number(disk_floor):
            if float(disk_free_gb) < float(disk_floor):
                errors.append(
                    f"workload `{name}` disk floor violated: free {float(disk_free_gb):.2f} GB < floor {float(disk_floor):.2f} GB"
                )

        if samples is None:
            continue

        if name not in samples:
            errors.append(f"workload `{name}` missing measured samples")
            continue
        vals_raw = samples[name]
        if not isinstance(vals_raw, Sequence) or isinstance(vals_raw, (str, bytes)):
            errors.append(f"workload `{name}` samples must be a numeric sequence")
            continue
        if any(not _is_finite_number(v) or float(v) <= 0.0 for v in vals_raw):
            errors.append(f"workload `{name}` samples must all be finite numbers > 0")
            continue
        vals = [float(v) for v in vals_raw]
        if _is_nonneg_int(min_reps) and len(vals) < int(min_reps):
            errors.append(f"workload `{name}` has {len(vals)} repetition(s), requires >= {int(min_reps)}")
            continue
        if not vals:
            errors.append(f"workload `{name}` has 0 samples")
            continue

        mean_ms = statistics.mean(vals)
        stdev_ms = statistics.stdev(vals) if len(vals) >= 2 else 0.0
        cv_pct = (stdev_ms / mean_ms) * 100.0 if mean_ms > 0.0 else float("inf")
        med_ms = statistics.median(vals)

        if _is_finite_number(max_cv) and cv_pct > float(max_cv):
            errors.append(
                f"workload `{name}` CV {cv_pct:.2f}% exceeds max_cv_pct {float(max_cv):.2f}%"
            )

        if _is_finite_number(base_med) and float(base_med) > 0.0 and _is_finite_number(max_reg):
            reg_pct = ((med_ms - float(base_med)) / float(base_med)) * 100.0
            if reg_pct > float(max_reg):
                errors.append(
                    f"workload `{name}` median {med_ms:.3f} ms regressed {reg_pct:.2f}% over baseline {float(base_med):.3f} ms (max {float(max_reg):.2f}%)"
                )

        if max_rss is not None and _is_finite_number(max_rss) and _is_finite_number(req_hr):
            if peak_rss_mib is None:
                errors.append(f"workload `{name}` specifies max_rss_mib but peak_rss_mib was not measured")
            elif _is_finite_number(peak_rss_mib):
                ceiling = float(max_rss) * (1.0 - float(req_hr) / 100.0)
                if float(peak_rss_mib) > ceiling:
                    errors.append(
                        f"workload `{name}` peak_rss_mib {float(peak_rss_mib):.2f} exceeds headroom-adjusted ceiling {ceiling:.2f} (max {float(max_rss):.2f} with {float(req_hr):.1f}% headroom)"
                    )

    return errors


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
    p.add_argument("--evidence-out", type=Path, default=None, help="Write broadsword-evidence-v1 JSON to path")
    p.add_argument(
        "--verify-evidence",
        action="store_true",
        help="Validate one or more broadsword-evidence-v1 JSON or Markdown files and exit",
    )
    p.add_argument(
        "--allow-historical-sha",
        action="store_true",
        help="Allow historical commit SHAs / artifact hashes when validating archival Stage 7 reports",
    )
    p.add_argument("--headroom-spec", type=Path, default=None, help="Optional headroom gate spec JSON to enforce")
    p.add_argument("--require-comparators", action="store_true", help="Require non-empty comparator_results during evidence validation")
    p.add_argument("files", nargs="*", type=Path, help="Evidence JSON or Markdown file(s) for --verify-evidence")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.verify_evidence:
        if not args.files:
            print("verify_swarm: --verify-evidence requires at least one evidence file path", file=sys.stderr)
            return 2
        root_path = (args.root or repo_root()).resolve()
        exp_bs = None
        exp_fg = None
        if not args.allow_historical_sha:
            try:
                revs = collect_revisions(root_path)
                exp_bs = revs["broadsword_root"]
                exp_fg = revs["forge"]
            except ValueError as exc:
                print(
                    f"verify_swarm: cannot resolve current git HEAD ({exc}); pass --allow-historical-sha for archival records",
                    file=sys.stderr,
                )
                return 1
        all_errs: list[str] = []
        for ev_path in args.files:
            try:
                payload = load_evidence_payloads(ev_path)
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                print(f"verify_swarm: failed reading evidence {ev_path}: {exc}", file=sys.stderr)
                return 2
            errs = validate_evidence_bundle(
                payload,
                root=None if args.allow_historical_sha else root_path,
                expected_broadsword_sha=exp_bs,
                expected_forge_sha=exp_fg,
                allow_known_ignored=args.allow_known_ignored,
                require_comparators=args.require_comparators,
            )
            for e in errs:
                all_errs.append(f"{ev_path}: {e}")
        if args.headroom_spec is not None:
            try:
                hr_spec = json.loads(args.headroom_spec.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                print(f"verify_swarm: failed reading headroom spec {args.headroom_spec}: {exc}", file=sys.stderr)
                return 2
            disk_free_gb = shutil.disk_usage(root_path).free / float(1024**3)
            all_errs.extend(validate_headroom_gate(hr_spec, disk_free_gb=disk_free_gb))
        if all_errs:
            for e in all_errs:
                print(f"EVIDENCE GATE FAILED: {e}", file=sys.stderr)
            return 1
        print("verify_swarm: evidence OK")
        return 0
    if args.files:
        print(f"verify_swarm: unexpected positional file arguments without --verify-evidence: {args.files}", file=sys.stderr)
        return 2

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

    payload = json.dumps(report, indent=2)
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(payload + "\n", encoding="utf-8")
    if args.evidence_out is not None:
        root_path = (args.root or repo_root()).resolve()
        artifact_rels: list[str] = []
        if args.json_out is not None:
            try:
                artifact_rels.append(args.json_out.resolve().relative_to(root_path).as_posix())
            except ValueError:
                pass
        try:
            ev = swarm_report_to_evidence(
                report,
                root=root_path,
                command=["python", "-I", "-B", "scripts/verify_swarm.py", *(argv or [])],
                artifact_paths=artifact_rels,
            )
        except ValueError as exc:
            print(f"verify_swarm: failed generating evidence: {exc}", file=sys.stderr)
            return 2
        args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
        args.evidence_out.write_text(json.dumps(ev, indent=2) + "\n", encoding="utf-8")
    print(payload)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
