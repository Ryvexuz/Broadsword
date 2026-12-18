"""Detached chore runs (--detach) and the job files wait_for reads.

A detached run is a small supervisor process in its own session (POSIX
start_new_session, Windows DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP). It
starts the chore's own CLI with the caller's cwd and environment, waits for
it and writes the exit code. So the run survives the agent's tool call, its
shell and its process group, and wait_for can read the real exit status
without being the parent.

Files under BS_CHORES_JOB_DIR or ~/.cache/bs-chores/jobs, per handle <id>:
  <id>.json  {id, kind, module, args, argv, cwd, pid, log_path, start_offset, lock_path, started, out_path}
             kind "detach" for --detach runs, "wait" for wait_for handles (target, since, started).
  <id>.pid   the chore process pid, written by the supervisor once it starts.
  <id>.out   the chore CLI's stdout and stderr (its JSON result is the last JSON line).
  <id>.exit  the chore CLI's exit code, written atomically when it finishes.
Nothing here deletes, prunes or kills anything.
"""
from __future__ import annotations

from collections.abc import Sequence
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
import threading
import time
from typing import Any

from ._common import RUN_LOG, ChoreResult, Location

JOB_DIR = "BS_CHORES_JOB_DIR"
ROOT = Path(__file__).resolve().parents[2]
DETACH_HELP = ("Start the run in its own session and return at once with "
               "\"DETACHED | handle <id> | log <path>\". Wait on it with wait_for(job=<id>). "
               "The run survives the caller exiting; nothing restarts it.")
DETACH_AFTER_HELP = ("Start the run detached and wait up to DUR (seconds or forms like 500ms, 8s, 15s, 1m, 1m30s). "
                     "If it finishes in time, print the same result and exit code as a foreground run; otherwise "
                     "return \"DETACHED | handle <id> | log <path>\" (exit 0) while the run keeps going in its own "
                     "session. Cannot be combined with --detach.")
# Pin the detached code to this checkout: put ROOT ahead of the caller's cwd on sys.path.
_RUNNER = ("import runpy, sys; sys.path.insert(0, sys.argv[1]); module = sys.argv[2]; "
           "sys.argv = [module, *sys.argv[3:]]; runpy.run_module(module, run_name='__main__', alter_sys=True)")
_SUPERVISOR = ("import sys; sys.path.insert(0, sys.argv[1]); "
               "from scripts.chores._jobs import supervise; supervise(sys.argv[2])")


def job_dir() -> Path:
    path = Path(os.getenv(JOB_DIR) or "~/.cache/bs-chores/jobs").expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_dir(value: Location | None) -> Path:
    path = Path(value or os.getenv("BS_CHORES_LOG_DIR") or "~/.cache/bs-chores/logs").expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path.absolute()


def new_id(prefix: str) -> str:
    """Reserve a short unused handle by creating its json exclusively."""
    directory = job_dir()
    size = 2
    while True:
        handle = f"{prefix}-{secrets.token_hex(size)}"
        try:
            with (directory / f"{handle}.json").open("x", encoding="utf-8") as f:
                f.write("{}")
            return handle
        except FileExistsError:
            size += 1


def _atomic(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    for attempt in range(50):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            # Windows refuses to replace a file another process has open (a reader of <id>.json).
            if os.name != "nt" or attempt == 49:
                raise
            time.sleep(0.02)


def write_job(data: dict[str, Any]) -> None:
    _atomic(job_dir() / f"{data['id']}.json", json.dumps(data))


def read_job(handle: str) -> dict[str, Any] | None:
    if not handle or "/" in handle or "\\" in handle or handle.startswith("."):
        return None
    try:
        data = json.loads((job_dir() / f"{handle}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("id") == handle else None


def _read_int(path: Path) -> int | None:
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def exit_code(handle: str) -> int | None:
    return _read_int(job_dir() / f"{handle}.exit")


def child_pid(handle: str) -> int | None:
    return _read_int(job_dir() / f"{handle}.pid")


def process_args(pid: int) -> list[str] | None:
    """pid's argv from /proc, or None where that is unavailable (not Linux, gone, no access)."""
    try:
        raw = (Path("/proc") / str(pid) / "cmdline").read_bytes()
    except OSError:
        return None
    return [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part] or None


def _owns(data: dict[str, Any], pid: int, args: list[str]) -> bool:
    """Whether the live process with argv args is this job's supervisor or chore process."""
    if pid == data.get("pid") and data["id"] in args:
        return True  # The supervisor's argv ends with the handle.
    return pid == child_pid(data["id"]) and bool(data.get("module")) and data["module"] in args


def find_by_pid(pid: int, *, alive: bool) -> dict[str, Any] | None:
    """The detached job whose supervisor or chore process has this pid, if any. alive says whether
    pid runs now. Job files are never pruned, so after pid reuse several jobs can name the pid:
    active jobs (no exit file) come first, newest first. A live pid never maps to a finished job,
    since that job's processes have exited, except the supervisor itself in the moment between
    writing the exit file and exiting. Where /proc shows the live process's argv, a job whose
    processes it is not (a reused pid) is skipped too."""
    matches = []
    for path in job_dir().glob("*.json"):
        data = read_job(path.stem)
        if data and data.get("kind") == "detach" and pid in (data.get("pid"), child_pid(path.stem)):
            matches.append((exit_code(path.stem) is None, float(data.get("started") or 0), path.stem, data))
    args = process_args(pid) if alive else None
    for active, _, _, data in sorted(matches, key=lambda m: m[:3], reverse=True):
        if not alive:
            return data
        if args is not None:
            if _owns(data, pid, args):
                return data
        elif active:
            return data
    return None


def _detached() -> dict[str, Any]:
    if os.name == "nt":
        flags = getattr(subprocess, "DETACHED_PROCESS", 0x8) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
        return dict(creationflags=flags)
    return dict(start_new_session=True)


def launch(prefix: str, module: str, args: Sequence[str], *, logs: Location | None = None,
           lock_path: Location | None = None) -> ChoreResult:
    """Start `python -m <module> <args>` detached. Returns at once with the handle and log path."""
    start = time.monotonic()
    handle = new_id(prefix)
    log = log_dir(logs) / f"{handle}.log"
    log.touch()
    out = job_dir() / f"{handle}.out"
    data = dict(id=handle, kind="detach", module=module, args=list(args),
                argv=[sys.executable, "-m", module, *args], cwd=os.getcwd(), pid=None,
                log_path=str(log), start_offset=0,
                lock_path=str(Path(lock_path).expanduser().absolute()) if lock_path else None,
                started=time.time(), out_path=str(out))
    write_job(data)
    try:
        with out.open("ab") as sink:
            proc = subprocess.Popen([sys.executable, "-B", "-c", _SUPERVISOR, str(ROOT), handle],
                                    stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT,
                                    **_detached())
    except OSError as exc:
        line = f"detach failed: {exc}"
        return ChoreResult(ok=False, summary=line, counts={}, key_lines=[line],
                           wall_s=round(time.monotonic() - start, 4), log_path=str(log))
    # Reap the supervisor when it exits, so an in-process caller keeps no zombie and Popen never
    # warns that it was dropped while running. The thread only waits; it never signals.
    threading.Thread(target=proc.wait, name=f"reap-{handle}", daemon=True).start()
    data["pid"] = proc.pid
    write_job(data)
    line = f"DETACHED | handle {handle} | log {log}"
    return ChoreResult(ok=True, summary=line, counts={"pid": proc.pid},
                       key_lines=[line, resume(handle)], wall_s=round(time.monotonic() - start, 4),
                       log_path=str(log))


def resume(handle: str, return_by: str | None = None) -> str:
    extra = f', return_by="{return_by}"' if return_by else ""
    flag = f" --return-by {shlex.quote(return_by)}" if return_by else ""
    return f'resume: wait_for(job="{handle}"{extra}) | wait-for --job {handle}{flag}'


def supervise(handle: str) -> None:
    """Run a detached job's chore CLI and record its exit code. Started by launch()."""
    data = read_job(handle)
    directory = job_dir()
    code = 125
    try:
        if data is None:
            raise OSError(f"job {handle} not found in {directory}")
        env = os.environ.copy()
        env[RUN_LOG] = data["log_path"]
        env["BS_DETACHED_JOB"] = handle
        with open(data["out_path"], "ab") as out:
            child = subprocess.Popen([sys.executable, "-B", "-c", _RUNNER, str(ROOT), data["module"], *data["args"]],
                                     cwd=data["cwd"], env=env, stdin=subprocess.DEVNULL, stdout=out,
                                     stderr=subprocess.STDOUT)
            _atomic(directory / f"{handle}.pid", str(child.pid))
            code = child.wait()
        if code < 0:
            code = 128 - code
    except OSError as exc:
        code = 127 if isinstance(exc, FileNotFoundError) else 126
        print(f"supervisor: {exc}", flush=True)
    finally:
        _atomic(directory / f"{handle}.exit", str(code))
