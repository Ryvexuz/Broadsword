"""wait_for: one blocking call that waits for a lock, a pid, a detached job, a log marker or an
agy background task, then prints one compact status line. It replaces log polling and empty
wait yields. It is a tool agents may call, never a rule, and it never kills anything.

agy background tasks (task_log=...). agy writes a task's stdout to
brain/<conversation>/.system_generated/tasks/task-N.log, but the log never says the task
finished: a running and a finished log look the same, and it holds no exit code. When a task
ends, agy writes a message file brain/<conversation>/.system_generated/messages/<uuid>.json
with sender "<conversation>/task-N" and content 'Task id "<conversation>/task-N" finished with
result:' (with "Command exited with code N." in the body or its truncated preview) or
'... was canceled with result:'. "Background command is still running after Ns" messages from
the same sender are progress notices, not completion. The same text reaches the transcript
(logs/transcript_full.jsonl) as a SYSTEM_MESSAGE "sender=<conversation>/task-N ..." once
delivered, which is the fallback when no message file matches. See test_wait.py and the
fixtures under fixtures/agy-tasks for the real records this is based on.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import argparse
import functools
import json
import math
import os
from pathlib import Path
import re
import signal
import sys
import time
from typing import Any
import urllib.parse
import urllib.request

from ._common import ChoreResult, LOG_HELP, Location, Run, header, lock_holders
from ._jobs import child_pid, exit_code, find_by_pid, new_id, process_args, read_job, resume, write_job
from .usage import append_live

# Claude Code's Bash tool kills a command after 120 s unless the call raises its timeout (max
# 600 s). Codex exec_command and agy run_command do not kill: Codex yields after yield_time_ms
# (default 10 s) and agy moves the command to the background after WaitMsBeforeAsync (at most
# 10 s). 110 s stays under the strictest default and leaves time to print the handle.
DEFAULT_TIMEOUT_S = 110.0
POLL_S = 0.5
DONE_EXIT, FAIL_EXIT, WAITING_EXIT, BAD_EXIT = 0, 1, 75, 125
_FAILED = re.compile(r"^\[done\] [^|]*? failed \| ")
_TASK = re.compile(r"(?:^|/)brain/([^/]+)/\.system_generated/tasks/(task-\d+)\.log$")
_EXITED = re.compile(r"Command exited with code (-?\d+)")
_PHASE = re.compile(r"\| wait ([\d.]+)s hold ([\d.]+)s")
_OUTPUT = ("One status line: DONE pass/fail with exit, waited seconds and lock wait/hold when known, or "
           "WAITING with a resumable handle and the waited seconds. On failure adds up to tail log lines and "
           "the log path. CLI exit 0 pass, 1 fail, 75 timeout or return-by (handle printed), 125 bad input "
           "or unknown handle; --json prints the ChoreResult instead. counts: code, waited_s, total_s, "
           "target_exit (-1 when unknown). Appends a usage-log row with chore_type wait_for and wait_s. "
           "Never kills or restarts the target.")


class BadInput(ValueError):
    pass


class _Stop(Exception):
    """SIGTERM/SIGINT while blocking (e.g. a CLI tool timeout): report WAITING, not a traceback."""


def parse_duration(value: str | float | int | None, *, allow_ms: bool = False) -> float | None:
    """Seconds from 780, "780", "780s", "13m", "1m30s" or "1h" (and "500ms" when allow_ms=True). None stays None."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise BadInput(f"duration {value!r} must be a positive number of seconds")
    if isinstance(value, (int, float)):
        seconds = float(value)
    elif isinstance(value, str):
        text = value.strip().lower()
        pattern = r"(\d+(?:\.\d+)?)\s*(ms|[hms]?)" if allow_ms else r"(\d+(?:\.\d+)?)\s*([hms]?)"
        parts = re.findall(pattern, text)
        if not text or re.sub(pattern, "", text).strip() or not parts:
            examples = "500ms, 8s, 1m30s" if allow_ms else "13m, 90s, 1m30s"
            raise BadInput(f"cannot read duration {value!r}; use seconds or forms like {examples}")
        if len(parts) > 1 and any(not unit for _, unit in parts):
            raise BadInput(f"cannot read duration {value!r}; give every part a unit, e.g. 1m30s")
        units = {"h": 3600, "m": 60, "s": 1, "ms": 0.001, "": 1}
        seconds = sum(float(n) * units[unit] for n, unit in parts)
    else:
        raise BadInput(f"cannot read duration {value!r}; expected seconds or a duration string")
    if not math.isfinite(seconds) or seconds <= 0:
        raise BadInput(f"duration {value!r} must be a positive number of seconds")
    return seconds


def _alive(pid: int) -> bool:
    """Whether pid still runs. Never sends a signal that could stop it."""
    if os.name == "nt":
        # os.kill(pid, 0) would call TerminateProcess on Windows. Ask for the exit code instead.
        import ctypes

        kernel32 = _kernel32()
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED: exists, not ours
        try:
            code = ctypes.wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    except OSError:
        return False
    try:  # A zombie has exited; only its parent has not reaped it yet.
        state = (Path("/proc") / str(pid) / "stat").read_bytes().rsplit(b")", 1)[1].split()[0]
        return state not in (b"Z", b"X")
    except (OSError, IndexError):
        return True


@functools.cache
def _kernel32() -> Any:
    """kernel32 with its own function prototypes: use_last_error so ctypes.get_last_error() reads the
    error of our call, and HANDLE-sized handles (a default c_int result truncates them on Win64)."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    return kernel32


def _file_url_path(url: str) -> str:
    """The local path of a file: URL as agy prints it: file:///home/a%20b/x.log -> /home/a b/x.log,
    file:///C:/Users/x.log -> C:\\Users\\x.log on Windows, file://server/share/x -> a UNC path."""
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc if parsed.netloc.lower() not in ("", "localhost") else ""
    return urllib.request.url2pathname(f"//{host}{parsed.path}" if host else parsed.path)


def _cmdline(pid: int) -> str:
    text = " ".join(process_args(pid) or [])
    return text if len(text) <= 120 else text[:117] + "..."


def _tail(path: Path | None, count: int, *, skip_done: bool = False) -> list[str]:
    if path is None or count <= 0:
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    lines = [line.rstrip() for line in lines if line.strip() and not (skip_done and line.startswith("[done] "))]
    return [line[:300] for line in lines[-count:]]


def _last_json(path: Path) -> dict[str, Any] | None:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        line = line.strip()
        if line.startswith("{"):
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if isinstance(data, dict):
                return data
    return None


_COMPACT = re.compile(r"^(?:VERIFY|LIGHT) (?:PASS|FAIL) \| ")


class Outcome:
    def __init__(self, passed: bool, what: str, *, target_exit: int | None = None, extra: list[str] | None = None,
                 log: Path | None = None, tail_from: Path | None = None, after: str = ""):
        self.passed, self.what, self.target_exit, self.after = passed, what, target_exit, after
        self.extra, self.log, self.tail_from = extra or [], log, tail_from or log


class Target:
    """One waitable thing. check() returns an Outcome when finished, else None. status() says why not."""
    kind = ""

    def handle_data(self) -> dict[str, Any]:
        raise NotImplementedError

    def check(self) -> Outcome | None:
        raise NotImplementedError

    def status(self) -> str:
        raise NotImplementedError

    def log(self) -> Path | None:
        return None


class LockTarget(Target):
    kind = "lock"

    def __init__(self, path: str):
        self.path = Path(path).expanduser().absolute()
        try:
            import fcntl  # noqa: F401  (POSIX only, as in locking.py)
        except ImportError:
            raise BadInput("lock waits need POSIX flock (fcntl), which this Python lacks (Windows). "
                           "Wait on the job handle or pid instead.") from None

    def handle_data(self) -> dict[str, Any]:
        return dict(lock=str(self.path))

    def check(self) -> Outcome | None:
        import fcntl

        try:
            file = self.path.open("rb")  # Read-only: never create the lock file.
        except FileNotFoundError:
            return Outcome(True, f"lock {self.path} free (no lock file)")
        except OSError as exc:
            raise BadInput(f"cannot open lock {self.path}: {exc.strerror}") from None
        with file:
            try:
                fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return None
            fcntl.flock(file, fcntl.LOCK_UN)  # Probe only: never hold it.
        return Outcome(True, f"lock {self.path} free")

    def status(self) -> str:
        return f"lock held by {lock_holders(self.path)}"


class PidTarget(Target):
    kind = "pid"

    def __init__(self, pid: int):
        if pid <= 0:
            raise BadInput(f"pid must be positive, got {pid}")
        self.pid = pid
        self.command = _cmdline(pid)

    def handle_data(self) -> dict[str, Any]:
        return dict(pid=self.pid, command=self.command)

    def check(self) -> Outcome | None:
        if _alive(self.pid):
            return None
        # Not the parent, so the exit status is unknown.
        return Outcome(True, f"pid {self.pid} exited | exit n/a")

    def status(self) -> str:
        return f"pid {self.pid} running" + (f" ({self.command})" if self.command else "")


class LogTarget(Target):
    kind = "log"

    def __init__(self, path: str, marker: str, since: int | None):
        self.path = Path(path).expanduser().absolute()
        try:
            self.marker = re.compile(marker)
        except re.error as exc:
            raise BadInput(f"bad marker regex {marker!r}: {exc}") from None
        self.pattern = marker
        if since is None:
            try:
                since = self.path.stat().st_size  # Markers already written do not count.
            except FileNotFoundError:
                since = 0
            except OSError as exc:
                raise BadInput(f"cannot read log {self.path}: {exc.strerror}") from None
        if since < 0:
            raise BadInput(f"since must be a byte offset >= 0, got {since}")
        self.offset = since

    def handle_data(self) -> dict[str, Any]:
        return dict(log=str(self.path), marker=self.pattern, since=self.offset)

    def check(self) -> Outcome | None:
        try:
            with self.path.open("rb") as f:
                size = f.seek(0, os.SEEK_END)
                if size < self.offset:  # Truncated or rotated: start over.
                    self.offset = 0
                f.seek(self.offset)
                data = f.read()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise BadInput(f"cannot read log {self.path}: {exc.strerror}") from None
        end = data.rfind(b"\n") + 1  # Match whole lines; a partial last line waits for its newline.
        for line in data[:end].decode("utf-8", "replace").splitlines():
            if self.marker.search(line):
                self.offset += end
                failed = bool(_FAILED.match(line))
                return Outcome(not failed, f"marker matched in {self.path}", extra=[f"match: {line.strip()[:240]}"],
                               log=self.path)
        self.offset += end
        return None

    def status(self) -> str:
        return f"no {self.pattern!r} yet in {self.path}"

    def log(self) -> Path | None:
        return self.path


class JobTarget(Target):
    kind = "job"

    def __init__(self, data: dict[str, Any]):
        self.data, self.id = data, data["id"]
        self.log_path = Path(data["log_path"]) if data.get("log_path") else None
        self.lost_since: float | None = None

    def handle_data(self) -> dict[str, Any]:
        return dict(job=self.id)

    def check(self) -> Outcome | None:
        code = exit_code(self.id)
        if code is None:
            pid = self.data.get("pid")
            if pid and _alive(int(pid)):
                self.lost_since = None
                return None
            # Supervisor gone without an exit file: allow one poll for the rename to land.
            now = time.monotonic()
            if self.lost_since is None:
                self.lost_since = now
                return None
            if now - self.lost_since < POLL_S:
                return None
            return Outcome(False, f"job {self.id} | supervisor pid {pid} gone without an exit file | exit n/a",
                           log=self.log_path)
        extra = []
        result = _last_json(Path(self.data["out_path"])) if self.data.get("out_path") else None
        if result and isinstance(result.get("summary"), str):
            extra.append(f"summary: {result['summary'][:240]}")
        elif self.data.get("out_path"):
            # Compact runs (verify, check_suite --compact) print text, not JSON: report their header line.
            compact = [line for line in _tail(Path(self.data["out_path"]), 200) if _COMPACT.match(line)]
            if compact:
                extra.append(f"summary: {compact[-1][:240]}")
        return Outcome(code == 0, f"job {self.id} | exit {code}", target_exit=code, extra=extra,
                       log=self.log_path, after=self._lock_line())

    def _lock_line(self) -> str:
        # bs-lock and bs-cargo write "| wait Xs hold Ys" per locked phase to the run log (and repeat
        # it in their JSON result). check_suite steps lock through the flock CLI and record neither.
        phases: list[tuple[float, float]] = []
        for path in (self.log_path, Path(self.data["out_path"]) if self.data.get("out_path") else None):
            try:
                text = path.read_text(encoding="utf-8", errors="replace") if path else ""
            except OSError:
                text = ""
            phases = [(float(w), float(h)) for w, h in _PHASE.findall(text)]
            if phases:
                break
        if not phases:
            return " | lock n/a"
        wait, hold = sum(w for w, _ in phases), sum(h for _, h in phases)
        return f" | lock wait {wait:.0f}s hold {hold:.0f}s"

    def status(self) -> str:
        pid = child_pid(self.id) or self.data.get("pid")
        line = f"job running pid {pid}"
        last = _tail(self.log_path, 1)
        if last and ("heavy lock busy" in last[0] or last[0].startswith("still waiting (")):
            lock = self.data.get("lock_path")
            line += f" | waiting for lock, held by {lock_holders(lock) if lock else 'another process'}"
        return line

    def log(self) -> Path | None:
        return self.log_path


class TaskTarget(Target):
    """An agy background task, identified by its task log path."""
    kind = "task_log"

    def __init__(self, path: str):
        text = _file_url_path(path) if path.lower().startswith("file:") else path
        self.path = Path(text).expanduser().absolute()
        match = _TASK.search(self.path.as_posix())
        if not match:
            raise BadInput(f"{path} is not an agy task log (.../brain/<conversation>/.system_generated/"
                           "tasks/task-N.log)")
        self.task_id = f"{match[1]}/{match[2]}"
        generated = self.path.parent.parent
        self.messages = [generated / "messages", generated / "messages" / "undelivered"]
        self.transcript = generated / "logs" / "transcript_full.jsonl"
        if not generated.is_dir():
            raise BadInput(f"agy conversation directory {generated} not found")
        self.seen: set[str] = set()
        self.transcript_offset = 0
        self.notices: set[str] = set()

    def handle_data(self) -> dict[str, Any]:
        return dict(task_log=str(self.path))

    def _outcome(self, content: str, source: str) -> Outcome | None:
        head = content.split("\n", 1)[0]
        if "still running after" in head:
            # The same notice can be read from a message file and later from the transcript.
            self.notices.add(head.strip())
            return None
        if "was canceled with result" in head:
            return Outcome(False, f"agy task {self.task_id} canceled | exit n/a", extra=[f"from: {source}"],
                           log=self.path)
        if "finished with result" not in head:
            return None
        found = _EXITED.search(content)
        extra = [f"from: {source}"]
        result = _last_json(self.path)
        if result and isinstance(result.get("summary"), str):
            extra.insert(0, f"summary: {result['summary'][:240]}")
        if not found:
            return Outcome(False, f"agy task {self.task_id} finished | exit n/a (no exit code in agy's message)",
                           extra=extra, log=self.path)
        code = int(found[1])
        return Outcome(code == 0, f"agy task {self.task_id} | exit {code}", target_exit=code, extra=extra,
                       log=self.path)

    def check(self) -> Outcome | None:
        for directory in self.messages:
            try:
                names = sorted(p.name for p in directory.iterdir() if p.suffix == ".json")
            except OSError:
                continue
            for name in names:
                if name in self.seen or name == "read.json":
                    continue
                path = directory / name
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue  # Being written: read it again on the next poll.
                self.seen.add(name)
                if isinstance(data, dict) and data.get("sender") == self.task_id:
                    outcome = self._outcome(str(data.get("content", "")), f"message {path}")
                    if outcome:
                        return outcome
        return self._from_transcript()

    def _from_transcript(self) -> Outcome | None:
        try:
            with self.transcript.open("rb") as f:
                f.seek(self.transcript_offset)
                data = f.read()
        except OSError:
            return None
        end = data.rfind(b"\n") + 1
        self.transcript_offset += end
        sender = re.compile(rf"sender={re.escape(self.task_id)}\s")
        for raw in data[:end].splitlines():
            if self.task_id.encode() not in raw:
                continue
            try:
                step = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(step, dict):
                continue
            content = step.get("content", "")
            if step.get("type") != "SYSTEM_MESSAGE" or not isinstance(content, str) or not sender.search(content):
                continue
            body = content.split("content=", 1)[1] if "content=" in content else content
            outcome = self._outcome(body, f"transcript {self.transcript} step {step.get('step_index')}")
            if outcome:
                return outcome
        return None

    def status(self) -> str:
        return f"agy task {self.task_id} running" + (f" ({len(self.notices)} still-running notices)" if self.notices else "")

    def log(self) -> Path | None:
        return self.path


def _target(lock: Location | None, pid: int | None, job: str | None, log: Location | None,
            marker: str | None, since: int | None, task_log: Location | None) -> tuple[Target, dict[str, Any] | None]:
    """The single target, plus the wait handle it was restored from."""
    given = [name for name, value in (("lock", lock), ("pid", pid), ("job", job), ("log", log),
                                      ("task_log", task_log)) if value is not None]
    if marker is not None and log is None:
        raise BadInput("marker needs log")
    if since is not None and log is None and job is None:
        raise BadInput("since needs log")
    if len(given) != 1:
        raise BadInput("give exactly one target: lock, pid, job, log with marker, or task_log"
                       + (f" (got {', '.join(given)})" if given else ""))
    if lock is not None:
        return LockTarget(str(lock)), None
    if pid is not None:
        detached = find_by_pid(pid, alive=_alive(pid))
        return (JobTarget(detached), None) if detached else (PidTarget(pid), None)
    if log is not None:
        if not marker:
            raise BadInput("log needs marker (a regex)")
        return LogTarget(str(log), marker, since), None
    if task_log is not None:
        return TaskTarget(str(task_log)), None
    data = read_job(str(job))
    if data is None:
        raise BadInput(f"unknown handle {job!r}")
    if data.get("kind") == "detach":
        return JobTarget(data), None
    saved = data.get("target") or {}
    if "lock" in saved:
        return LockTarget(saved["lock"]), data
    if "pid" in saved:
        return PidTarget(int(saved["pid"])), data
    if "log" in saved:
        return LogTarget(saved["log"], saved["marker"], saved["since"] if since is None else since), data
    if "task_log" in saved:
        return TaskTarget(saved["task_log"]), data
    if "job" in saved:
        inner = read_job(saved["job"])
        if inner is not None:
            return JobTarget(inner), data
    raise BadInput(f"handle {job!r} has no target")


@contextmanager
def _stoppable(enabled: bool) -> Iterator[None]:
    """In the CLI, turn SIGTERM into a WAITING report (a caller's tool timeout must not lose the handle)."""
    if not enabled or not hasattr(signal, "SIGTERM"):
        yield
        return

    def stop(signum: int, frame: Any) -> None:
        raise _Stop()

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


def _seconds(value: float) -> str:
    return f"{value:.0f}s" if value >= 10 else f"{value:.1f}".rstrip("0").rstrip(".") + "s"


@header(_OUTPUT, covers=("tail -f", "while sleep", "sleep; cat", "flock --wait", "manage_task status",
                         "write_stdin poll"),
        lock="Flock file to wait on until it is free. Probed with a shared nonblocking lock and never held "
             "or created. POSIX only; on Windows wait on a job handle or pid.",
        pid="Process id to wait on until it exits (exit code unknown unless it is a detached job's pid).",
        job="Handle from --detach or an earlier WAITING result. Restores the target, offset and start time; "
            "never restarts the target.",
        log="Log file to watch for marker.",
        marker=r"Regex; done when it matches a line written after since. A matched '[done] <step> failed | ' "
               "line counts as a failure. Chore logs end with '[done] <summary>', so marker '^\\[done\\] ' works.",
        since="Byte offset to start matching from. Defaults to the log size when the wait starts.",
        task_log="agy background task log (.../brain/<conversation>/.system_generated/tasks/task-N.log, or the "
                 "file:// URL agy prints). Done when agy records the task finished or canceled (its messages "
                 "file, else the transcript); the exit code comes from that record.",
        timeout_s=f"Seconds to block before returning WAITING with a handle. Default {DEFAULT_TIMEOUT_S:g} "
                  "(under Claude Code's 120 s Bash default), or return_by when only that is given.",
        return_by="Opt-in keep-alive: return WAITING with the handle after this long (seconds or forms like "
                  "13m, 90s, 1m30s) even if timeout_s is longer, so the agent wakes before a prompt cache "
                  "expires. Unset changes nothing.",
        tail="Log lines shown on failure (default 20).",
        detach="Return a handle immediately instead of blocking.",
        log_dir=LOG_HELP)
def wait_for(*, lock: Location | None = None, pid: int | None = None, job: str | None = None,
             log: Location | None = None, marker: str | None = None, since: int | None = None,
             task_log: Location | None = None, timeout_s: float | None = None, return_by: str | None = None,
             tail: int = 20, detach: bool = False, log_dir: Location | None = None) -> ChoreResult:
    """Block until a lock is free, a pid exits, a detached job or agy background task finishes, or a log
    marker appears, then report once. On timeout print a handle; wait_for(job=handle) resumes the same wait."""
    return _wait(lock=lock, pid=pid, job=job, log=log, marker=marker, since=since, task_log=task_log,
                 timeout_s=timeout_s, return_by=return_by, tail=tail, detach=detach, log_dir=log_dir)


def _wait(*, stoppable: bool = False, **kw: Any) -> ChoreResult:
    run = Run("wait-for", kw["log_dir"])
    start_wall = time.time()
    start = time.monotonic()
    lines: list[str] = []
    counts = dict(code=BAD_EXIT, waited_s=0, total_s=0, target_exit=-1)
    metrics: dict[str, Any] = {}
    log_path: Path | None = None
    desc = " ".join(f"{k}={v}" for k, v in kw.items() if k in ("lock", "pid", "job", "log", "marker", "task_log",
                                                               "timeout_s", "return_by", "detach") and v not in (None, False))
    try:
        return_by_s = parse_duration(kw["return_by"])
        timeout = kw["timeout_s"]
        if timeout is None:
            timeout = return_by_s if return_by_s is not None else DEFAULT_TIMEOUT_S
        if not math.isfinite(timeout) or timeout < 0:
            raise BadInput(f"timeout_s must be a finite number >= 0, got {timeout!r}")
        if kw["tail"] < 0:
            raise BadInput("tail must be >= 0")
        limit = min(timeout, return_by_s) if return_by_s is not None else timeout
        # Labelled return-by when it set the limit: shorter than timeout_s, or given without one.
        keepalive = return_by_s is not None and (kw["timeout_s"] is None or return_by_s < timeout)
        target, saved = _target(kw["lock"], kw["pid"], kw["job"], kw["log"], kw["marker"], kw["since"], kw["task_log"])
        started = float(saved["started"]) if saved and saved.get("started") else (
            float(target.data["started"]) if isinstance(target, JobTarget) and target.data.get("started") else start_wall)
        metrics.update(wait_target=target.kind, timeout_s=timeout, return_by_s=return_by_s)
        outcome = None
        stopped = False
        with _stoppable(stoppable):
            try:
                while not kw["detach"]:
                    outcome = target.check()
                    if outcome is not None:
                        break
                    remaining = limit - (time.monotonic() - start)
                    if remaining <= 0:
                        break
                    time.sleep(min(POLL_S, remaining))
            except _Stop:
                stopped = True
        waited = time.monotonic() - start
        total = max(time.time() - started, waited)
        counts.update(waited_s=round(waited), total_s=round(total))
        # A resumed handle or a detached job also reports the time since the wait or job began.
        span = f"waited {_seconds(waited)}" + (f" | total {_seconds(total)}" if started < start_wall - 0.05 else "")
        if outcome is not None:
            code = DONE_EXIT if outcome.passed else FAIL_EXIT
            counts.update(code=code, target_exit=-1 if outcome.target_exit is None else outcome.target_exit)
            lines.append(f"DONE {'pass' if outcome.passed else 'fail'} | {outcome.what} | {span}{outcome.after}")
            lines.extend(outcome.extra)
            log_path = outcome.log
            if not outcome.passed:
                lines.extend(_tail(outcome.tail_from, kw["tail"], skip_done=True))
                if outcome.log:
                    lines.append(f"log: {outcome.log}")
            if saved:
                saved.update(done=True, finished=time.time())
                write_job(saved)
        else:
            code = WAITING_EXIT
            counts["code"] = code
            if isinstance(target, JobTarget):
                handle = target.id
            else:
                data = saved or dict(id=new_id("wait"), kind="wait", started=started)
                data.update(target=target.handle_data(), updated=time.time())
                write_job(data)
                handle = data["id"]
            why = ("interrupted" if stopped else "detached" if kw["detach"]
                   else f"return-by {_seconds(limit)}" if keepalive else f"timeout {_seconds(limit)}")
            lines.append(f"WAITING | handle {handle} | {target.status()} | {span} | {why}")
            log_path = target.log()
            if log_path:
                lines.append(f"log: {log_path}")
            lines.append(resume(handle, kw["return_by"] and str(kw["return_by"])))
            metrics["handle"] = handle
    except BadInput as exc:
        code = BAD_EXIT
        lines = [f"ERROR | {exc}"]
    summary, extra = lines[0], lines[1:]
    for line in lines:
        run.write(line)
    result_word = {DONE_EXIT: "pass", FAIL_EXIT: "fail", WAITING_EXIT: "waiting"}.get(code, "error")
    append_live(run, None, "wait_for", "wait_for " + desc, code, time.monotonic() - start, result=result_word,
                identify=True, wait_s=round(time.monotonic() - start, 3), total_wait_s=counts["total_s"],
                **metrics)
    if run.failure:
        extra.append(run.lines[0])  # The usage log could not be written; the wait result stands.
    return ChoreResult(ok=code == DONE_EXIT, summary=summary, counts=counts, key_lines=extra,
                       wall_s=round(time.monotonic() - start, 4), log_path=str(log_path or run.path))


def main(argv: list[str] | None = None) -> int:
    args_in = list(sys.argv[1:] if argv is None else argv)
    if args_in[:1] == ["wait_for"]:
        args_in.pop(0)
    parser = argparse.ArgumentParser(prog="wait-for", description=wait_for.__doc__, allow_abbrev=False)
    meanings = {p["name"]: p["meaning"] for p in wait_for.CHORE["parameters"]}  # type: ignore[attr-defined]
    parser.add_argument("--lock", help=meanings["lock"])
    parser.add_argument("--pid", type=int, help=meanings["pid"])
    parser.add_argument("--job", help=meanings["job"])
    parser.add_argument("--log", help=meanings["log"])
    parser.add_argument("--marker", help=meanings["marker"])
    parser.add_argument("--since", type=int, help=meanings["since"])
    parser.add_argument("--task-log", help=meanings["task_log"])
    parser.add_argument("--timeout-s", type=float, help=meanings["timeout_s"])
    parser.add_argument("--return-by", help=meanings["return_by"])
    parser.add_argument("--tail", type=int, default=20, help=meanings["tail"])
    parser.add_argument("--detach", action="store_true", help=meanings["detach"])
    parser.add_argument("--log-dir", help=meanings["log_dir"])
    parser.add_argument("--json", action="store_true", help="Print the ChoreResult JSON instead of status lines.")
    try:
        args = vars(parser.parse_args(args_in))
    except SystemExit as exc:
        return BAD_EXIT if exc.code else 0
    as_json = args.pop("json")
    result = _wait(stoppable=True, **args)
    if as_json:
        print(json.dumps(result, ensure_ascii=True))
    else:
        print("\n".join([result["summary"], *("  " + line for line in result["key_lines"])]), flush=True)
    return result["counts"]["code"]


if __name__ == "__main__":
    sys.exit(main())
