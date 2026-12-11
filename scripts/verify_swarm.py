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
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from typing import Callable, Iterable, Mapping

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


def default_lanes(root: Path) -> dict[str, LaneSpec]:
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
            commands=tuple(native_cmds),
            uses_cargo=False,
        ),
        "unit": LaneSpec(
            name="unit",
            depends_on=("dag-license",),
            commands=(
                CommandSpec(
                    argv=("cargo", "test", "--offline", "--locked", "-p", "broadsword", "--bin", "broadsword"),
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
) -> tuple[int, int, str | None]:
    """Parse Rust libtest / Python unittest output and enforce zero-skip policy."""
    combined = f"{stdout}\n{stderr}"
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
    lane_map = dict(lanes) if lanes is not None else default_lanes(root_path)

    excluded = set(exclude_lanes)
    if selected_lanes is None:
        chosen = [n for n in lane_map if n not in excluded]
    else:
        chosen = [n for n in selected_lanes if n not in excluded]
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

    def _run_one_lane(name: str) -> None:
        nonlocal active_workers, active_cargo, total_retries, peak_rss_mib, abort_new
        spec = lane_map[name]
        lane_start = time.monotonic()
        lane_retries = 0
        lane_peak_rss = 0.0
        lane_tests_passed = 0
        lane_tests_skipped = 0
        cmd_records: list[dict] = []
        lane_error: str | None = None
        lane_status = "passed"

        # Filter optional require_path commands
        cmds_to_run: list[CommandSpec] = []
        for cmd in spec.commands:
            if cmd.require_path is not None and not (root_path / cmd.require_path).exists():
                if not dry_run:
                    lane_status = "failed"
                    lane_error = f"missing required path `{cmd.require_path}` for lane `{name}`"
                    break
            cmds_to_run.append(cmd)

        if lane_status == "passed" and not cmds_to_run:
            lane_status = "failed"
            lane_error = f"lane `{name}` has no runnable commands"

        if lane_status == "passed" and dry_run:
            for cmd in cmds_to_run:
                cmd_records.append(
                    {
                        "argv": list(cmd.argv),
                        "cwd": str((root_path / cmd.cwd_rel).resolve()),
                        "dry_run": True,
                        "returncode": 0,
                        "duration_s": 0.0,
                        "tests_passed": 0,
                        "tests_skipped": 0,
                    }
                )
        elif lane_status == "passed":
            for cmd in cmds_to_run:
                cwd = (root_path / cmd.cwd_rel).resolve()
                env = dict(base_env)
                env.update(cmd.env)
                attempt = 0
                while True:
                    res = exec_fn(cmd.argv, cwd, env)
                    lane_peak_rss = max(lane_peak_rss, res.peak_rss_mib)
                    passed, skipped, zerr = check_zero_skip(
                        res.stdout,
                        res.stderr,
                        expect_tests=cmd.expect_tests,
                        allow_known_ignored=allow_known_ignored,
                    )
                    cmd_ok = (res.returncode == 0) and (zerr is None)
                    if cmd_ok:
                        lane_tests_passed += passed
                        lane_tests_skipped += skipped
                        cmd_records.append(
                            {
                                "argv": list(cmd.argv),
                                "cwd": str(cwd),
                                "returncode": res.returncode,
                                "duration_s": round(res.duration_s, 4),
                                "peak_rss_mib": round(res.peak_rss_mib, 3),
                                "tests_passed": passed,
                                "tests_skipped": skipped,
                                "retries": attempt,
                            }
                        )
                        break

                    should_retry = (
                        attempt < max_retries
                        and (
                            retry_policy == "always"
                            or (retry_policy == "transient" and _is_transient_failure(res))
                        )
                    )
                    if should_retry:
                        attempt += 1
                        lane_retries += 1
                        with lock:
                            total_retries += 1
                        continue

                    lane_status = "failed"
                    lane_tests_passed += passed
                    lane_tests_skipped += skipped
                    if zerr is not None:
                        lane_error = zerr
                    else:
                        tail = (res.stderr or res.stdout).strip().splitlines()
                        hint = tail[-1] if tail else f"exit code {res.returncode}"
                        lane_error = f"command `{ ' '.join(cmd.argv) }` failed ({res.returncode}): {hint}"
                    cmd_records.append(
                        {
                            "argv": list(cmd.argv),
                            "cwd": str(cwd),
                            "returncode": res.returncode,
                            "duration_s": round(res.duration_s, 4),
                            "peak_rss_mib": round(res.peak_rss_mib, 3),
                            "tests_passed": passed,
                            "tests_skipped": skipped,
                            "retries": attempt,
                            "error": lane_error,
                        }
                    )
                    break
                if lane_status != "passed":
                    break

        lane_duration = time.monotonic() - lane_start
        with cond:
            _account_interval(time.monotonic())
            active_workers -= 1
            if spec.uses_cargo:
                active_cargo -= 1
            peak_rss_mib = max(peak_rss_mib, lane_peak_rss)
            status[name] = lane_status
            if lane_status != "passed" and fail_fast:
                abort_new = True
            lane_results[name] = {
                "name": name,
                "status": lane_status,
                "depends_on": list(spec.depends_on),
                "uses_cargo": spec.uses_cargo,
                "duration_s": round(lane_duration, 4),
                "retries": lane_retries,
                "peak_rss_mib": round(lane_peak_rss, 3),
                "tests_passed": lane_tests_passed,
                "tests_skipped": lane_tests_skipped,
                "error": lane_error,
                "commands": cmd_records,
            }
            cond.notify_all()

    with cond:
        while True:
            now = time.monotonic()
            _account_interval(now)

            # Transition pending lanes whose dependencies settled.
            changed = True
            while changed:
                changed = False
                for name in topo_order:
                    if status[name] != "pending":
                        continue
                    deps = lane_map[name].depends_on
                    if any(status[d] in ("failed", "blocked") for d in deps):
                        status[name] = "blocked"
                        lane_results[name] = {
                            "name": name,
                            "status": "blocked",
                            "depends_on": list(deps),
                            "uses_cargo": lane_map[name].uses_cargo,
                            "duration_s": 0.0,
                            "retries": 0,
                            "peak_rss_mib": 0.0,
                            "tests_passed": 0,
                            "tests_skipped": 0,
                            "error": "upstream dependency failed or was blocked",
                            "commands": [],
                        }
                        changed = True
                    elif abort_new:
                        status[name] = "blocked"
                        lane_results[name] = {
                            "name": name,
                            "status": "blocked",
                            "depends_on": list(deps),
                            "uses_cargo": lane_map[name].uses_cargo,
                            "duration_s": 0.0,
                            "retries": 0,
                            "peak_rss_mib": 0.0,
                            "tests_passed": 0,
                            "tests_skipped": 0,
                            "error": "aborted due to fail-fast on prior failure",
                            "commands": [],
                        }
                        changed = True
                    elif all(status[d] == "passed" for d in deps):
                        status[name] = "ready"
                        ready_since[name] = now

            # Launch as many ready lanes as bounded concurrency permits (prefer non-cargo if cargo slot is full).
            for name in topo_order:
                if status[name] != "ready":
                    continue
                if active_workers >= max_workers:
                    break
                if lane_map[name].uses_cargo and active_cargo >= max_cargo_workers:
                    continue
                status[name] = "running"
                active_workers += 1
                if lane_map[name].uses_cargo:
                    active_cargo += 1
                t = threading.Thread(target=_run_one_lane, args=(name,), daemon=True)
                running_threads.append(t)
                t.start()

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


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="verify_swarm.py",
        description="Scalable Broadsword/Forge verification swarm orchestrator",
    )
    p.add_argument("--root", type=Path, default=None, help="Broadsword repo root")
    p.add_argument("--build-dir", type=Path, default=None, help="Shared CARGO_TARGET_DIR (default: <root>/build)")
    p.add_argument("--lanes", nargs="+", default=None, help="Subset of lanes to run")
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
    try:
        report = run_swarm(
            root=args.root,
            build_dir=args.build_dir,
            selected_lanes=args.lanes,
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
    print(payload)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
