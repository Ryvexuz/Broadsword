"""Shared process, result, and command-line support."""
from __future__ import annotations

import json
import math
import os
import re
import shlex
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO, NamedTuple, TypedDict, TypeVar

Location = str | Path
LOCK = "~/.cache/bs-locks/heavy-build.lock"
LOCK_FD = "BS_HEAVY_LOCK_FD"
LOCK_ID = "BS_HEAVY_LOCK_ID"
LOCK_CONFLICT = "flock conflict (stale or unverifiable BS_HEAVY_LOCK_FD or inherited shared lock)"
_TRY_FLOCK = ["flock", "-n", "-E", "125"]
LOCK_WAIT = "BS_LOCK_WAIT_S"  # Optional wait limit in seconds. Unset waits forever.
LOCK_REPORT = "BS_LOCK_REPORT_S"  # Seconds between "still waiting" lines, default 30.
# Set only by --detach (see _jobs.py): the first Run in the detached process logs to this exact
# path, so the DETACHED line can name the log up front. Run pops it so children never inherit it.
RUN_LOG = "BS_CHORES_RUN_LOG"
# Opt-in compact results (check_suite light v2 compact, verify) carry their CLI exit code in
# counts[COMPACT_EXIT]; cli() then prints key_lines as plain text and exits with that code.
# Results without it keep the JSON output and 0/1 exit.
COMPACT_EXIT = "exit_code"


class ChoreResult(TypedDict):
    ok: bool
    summary: str
    counts: dict[str, int]
    key_lines: list[str]
    wall_s: float
    log_path: str


Chore = Callable[..., ChoreResult]
_F = TypeVar("_F", bound=Chore)
CHORE: dict[str, dict[str, Any]] = {}


def _cleandoc(doc: str | None) -> str | None:
    if not doc:
        return None
    lines = doc.expandtabs().split("\n")
    margin = sys.maxsize
    for line in lines[1:]:
        content = len(line.lstrip(" "))
        if content:
            indent = len(line) - content
            if indent < margin:
                margin = indent
    if lines:
        lines[0] = lines[0].lstrip(" ")
    if margin < sys.maxsize:
        for i in range(1, len(lines)):
            lines[i] = lines[i][margin:]
    while lines and not lines[-1]:
        lines.pop()
    while lines and not lines[0]:
        lines.pop(0)
    return "\n".join(lines)


def _function_params(fn: Any, meanings: Mapping[str, str]) -> list[dict[str, Any]]:
    code = fn.__code__
    annotations = getattr(fn, "__annotations__", {})
    pos_count = code.co_argcount
    kw_count = code.co_kwonlyargcount
    names = code.co_varnames[:pos_count + kw_count]
    defaults = fn.__defaults__ or ()
    first_default = pos_count - len(defaults)
    kwdefaults = fn.__kwdefaults__ or {}
    params = []
    for i, name in enumerate(names):
        if i < pos_count:
            keyword_only = False
            required = i < first_default
            default = None if required else defaults[i - first_default]
        else:
            keyword_only = True
            required = name not in kwdefaults
            default = None if required else kwdefaults[name]
        params.append(dict(name=name, type=annotations.get(name), required=required,
                           keyword_only=keyword_only, default=default, meaning=meanings[name]))
    return params


def header(output: str, /, *, covers: tuple[str, ...] = (), **meanings: str) -> Callable[[_F], _F]:
    """Keep names, types and defaults in one place, the callable signature."""
    def describe(fn: _F) -> _F:
        params = _function_params(fn, meanings)
        CHORE[fn.__name__] = dict(name=fn.__name__, description=_cleandoc(fn.__doc__),
                                  parameters=params, output=output, covers=covers)
        setattr(fn, "CHORE", CHORE[fn.__name__])
        return fn
    return describe


LOG_HELP = "Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs."
LOCK_HELP = "Serialize heavy commands with flock."
PATH_HELP = "Path to the shared flock file."
WAIT_HELP = ("Give up after this many seconds if the lock stays busy, exit 125 naming the holder. "
             "Defaults to BS_LOCK_WAIT_S, else wait forever.")
DETACH_HELP = ("Start the run in its own session and return at once with "
               "\"DETACHED | handle <id> | log <path>\". Wait on it with wait_for(job=<id>). "
               "The run survives the caller exiting; nothing restarts it.")
DETACH_AFTER_HELP = ("Start the run detached and wait up to DUR (seconds or forms like 500ms, 8s, 15s, 1m, 1m30s). "
                     "If it finishes in time, print the same result and exit code as a foreground run; otherwise "
                     "return \"DETACHED | handle <id> | log <path>\" (exit 0) while the run keeps going in its own "
                     "session. Cannot be combined with --detach.")


def cli_exit_code(result: Any) -> int:
    """Return 1 when a chore result mapping explicitly reports ok as falsy, else 0.

    Mappings without an "ok" key and non-mapping results return 0 so auxiliary
    or partial return values do not fail spuriously.
    """
    if isinstance(result, Mapping) and "ok" in result and not result["ok"]:
        return 1
    return 0


def cli(*functions: Chore) -> None:
    """Run a chore from CLI arguments, print its JSON result, and exit 1 if ok is false."""
    import argparse

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(required=True) if len(functions) > 1 else None
    for fn in functions:
        p = sub.add_parser(fn.__name__) if sub else parser
        p.description = fn.__doc__
        p.set_defaults(function=fn)
        for arg in CHORE[fn.__name__]["parameters"]:
            name, kind = arg["name"], arg["type"]
            options: dict[str, Any] = {"help": arg["meaning"]}
            if arg["keyword_only"] or not arg["required"]:
                name = "--" + name.replace("_", "-")
                options["required"] = arg["required"]
                options["default"] = arg["default"]
            if kind == "bool":
                options["action"] = argparse.BooleanOptionalAction
            elif kind in ("int", "int | None"):
                options["type"] = int
            elif kind in ("float", "float | None"):
                options["type"] = float
            elif kind.startswith("Sequence"):
                options["nargs"] = argparse.REMAINDER if name in ("--claude", "--gh") else "+"
            p.add_argument(name, **options)
    args = vars(parser.parse_args())
    fn = args.pop("function")
    try:
        result = fn(**args)
    except BadOption as exc:
        print(f"ERROR | {exc}", file=sys.stderr)
        sys.exit(2)
    compact = isinstance(result, Mapping) and COMPACT_EXIT in (result.get("counts") or {})
    if args.get("detach"):
        # --detach prints its compact handle lines, not JSON: 0 started, 125 could not start.
        # Compact runs (light v2) exit 75 once started: the run is still going, wait on the handle.
        print("\n".join(result["key_lines"] or [result["summary"]]))
        sys.exit((result["counts"][COMPACT_EXIT] if compact else 0) if result["ok"] else 125)
    if compact:
        print("\n".join(result["key_lines"]), flush=True)
        sys.exit(result["counts"][COMPACT_EXIT])
    print(json.dumps(result, ensure_ascii=True))
    if cli_exit_code(result):
        sys.exit(1)


# A flock belongs to an open file description. Never lend a sibling thread's
# descriptor to a child, even if its number happens to match a stale marker.
_local_fds: set[int] = set()
_fd_guard = threading.Lock()


@contextmanager
def local_lock_file(path: Path) -> Iterator[BinaryIO]:
    with _fd_guard:
        file = path.open("ab")
        fd = file.fileno()
        _local_fds.add(fd)
    try:
        yield file  # Never hold the registry mutex while waiting for flock.
    finally:
        with _fd_guard:
            _local_fds.remove(fd)
            file.close()  # LOCK_UN would also unlock the child's copy.


class LockState(NamedTuple):
    inherited: bool
    fd: int | None = None
    nonblocking: bool = False


def lock_id(info: os.stat_result) -> str:
    return f"{info.st_dev}:{info.st_ino}"


def _flock_mode(entry: Path) -> str | None:
    match = re.search(r"(?m)^lock:\s+\d+: FLOCK\s+ADVISORY\s+(READ|WRITE)\b", entry.read_text())
    return match[1] if match else None


def _ancestor_holds(fd: int, wanted: os.stat_result, issuer: str) -> bool | None:
    # subprocess closes fds by default. Check the live parent's copy, then
    # its parents for deeper nesting. Never pass a remote fd number to Popen.
    pid = os.getppid()
    while pid > 0:
        proc = Path("/proc") / str(pid)
        try:
            if (os.path.samestat(wanted, (proc / "fd" / str(fd)).stat())
                    and _flock_mode(proc / "fdinfo" / str(fd)) == "WRITE"):
                return True
        except FileNotFoundError:
            pass
        except OSError:
            # An unreadable system ancestor (e.g. init) need not prevent
            # normal waiting after the wrapper that issued the marker exited.
            if str(pid) == issuer:
                return None
        try:
            pid = int((proc / "stat").read_bytes().rsplit(b")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return None
    return False


def inherited_lock(path: Path) -> LockState:
    """Distinguish a passed flock, an enclosing wrapper and a fresh acquisition."""
    try:
        wanted = path.stat()
    except FileNotFoundError:
        return LockState(False)
    raw = os.getenv(LOCK_FD)
    try:
        marker = int(raw) if raw else None
    except ValueError:
        marker = None
    identity, _, issuer = os.getenv(LOCK_ID, "").partition("@")
    if marker is not None and (marker < 0 or (identity and identity != lock_id(wanted))):
        marker = None

    with _fd_guard:
        # A number alone can still lead us to a verified older wrapper, but
        # only a matching file identity justifies a nonblocking fallback.
        nonblocking = marker is not None and bool(identity) and marker not in _local_fds
        try:
            entries = list(Path("/proc/self/fdinfo").iterdir())
        except OSError:
            # Outside Linux only the explicit marker can identify a lock.
            if marker is not None and marker not in _local_fds:
                try:
                    if os.path.samestat(wanted, os.fstat(marker)):
                        return LockState(True, marker)
                except (OSError, OverflowError):
                    pass
            return LockState(False, nonblocking=nonblocking)
        for entry in entries:
            try:
                fd = int(entry.name)
                if fd in _local_fds:
                    continue
                if not os.path.samestat(wanted, os.fstat(fd)):
                    continue
                mode = _flock_mode(entry)
                if mode == "WRITE":
                    return LockState(True, fd)
                if mode == "READ":
                    return LockState(False, nonblocking=True)
            except (OSError, ValueError):
                continue  # Unrelated descriptors can close during enumeration.
    if marker is not None:
        held = _ancestor_holds(marker, wanted, issuer)
        if held:
            return LockState(True)
        if held is None:
            return LockState(False, nonblocking=nonblocking)
    return LockState(False)


def _cmdline(pid: int) -> str:
    try:
        raw = (Path("/proc") / str(pid) / "cmdline").read_bytes()
    except OSError:
        return ""
    text = " ".join(" ".join(part.decode("utf-8", "replace").split()) for part in raw.split(b"\0") if part)
    return text if len(text) <= 240 else text[:237] + "..."


def _parent(pid: int) -> int:
    try:
        return int((Path("/proc") / str(pid) / "stat").read_bytes().rsplit(b")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def _proc_locks_rows(info: os.stat_result) -> list[str]:
    # "1: FLOCK  ADVISORY  WRITE 1234 08:02:5678 0 EOF"; waiters carry "->".
    # After the acquirer exits, an inherited lock may still show its PID on
    # the host, while a PID namespace can hide the row entirely.
    wanted = f"{os.major(info.st_dev):02x}:{os.minor(info.st_dev):02x}:{info.st_ino}"
    rows = []
    for line in Path("/proc/locks").read_text().splitlines():
        fields = line.split()
        if len(fields) >= 6 and fields[1] == "FLOCK" and fields[5] == wanted:
            rows.append(fields[4])
    return rows


def _proc_locks_holders(info: os.stat_result) -> list[int]:
    pids = [int(pid) for pid in _proc_locks_rows(info) if pid.isdigit()]
    return [pid for pid in pids if (Path("/proc") / str(pid)).exists()]


def _fdinfo_holders(info: os.stat_result) -> list[int]:
    # The acquirer may have exited while children keep the descriptor. Report
    # only the oldest holders, not every compiler sharing the description.
    holders = set()
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            for fd in (proc / "fd").iterdir():
                try:
                    if os.path.samestat(info, fd.stat()) and _flock_mode(proc / "fdinfo" / fd.name) == "WRITE":
                        holders.add(int(proc.name))
                        break
                except OSError:
                    continue
        except OSError:
            continue
    return sorted(pid for pid in holders if _parent(pid) not in holders)


def lock_holders(path: Location) -> str:
    """Name the processes holding an exclusive flock on path, for wait messages."""
    return _holders(path)[1]


def _lock_held(path: Path) -> bool | None:
    """Whether some process holds an exclusive flock on path now. Read-only; None when /proc cannot tell."""
    try:
        info = path.stat()
    except OSError:
        return None
    # A PID namespace can hide the row once the acquirer exits, even when a
    # child still holds the inherited lock. Its fdinfo retains the flock record.
    try:
        if _proc_locks_rows(info):
            return True
    except (OSError, ValueError):
        pass
    try:
        return bool(_fdinfo_holders(info))
    except (OSError, ValueError):
        return None


def _holders(path: Location) -> tuple[list[int], str]:
    try:
        info = Path(path).stat()
    except OSError as exc:
        return [], f"unknown holder ({exc.strerror})"
    pids: list[int] = []
    for finder in (_proc_locks_holders, _fdinfo_holders):
        try:
            pids = finder(info)
        except (OSError, ValueError):
            continue
        if pids:
            break
    source = "holder"
    if not pids:
        import shutil
        if shutil.which("fuser"):
            # Without /proc lock data fall back to every process with the file open.
            try:
                out = subprocess.run(["fuser", str(path)], capture_output=True, text=True, timeout=10).stdout
                pids, source = [int(p) for p in re.findall(r"\d+", out)], "open by (fuser)"
            except (OSError, subprocess.SubprocessError):
                pass
    if not pids:
        return [], "an unidentified process (no /proc/locks entry, fdinfo match or fuser result)"
    shown = [f"pid {pid} ({_cmdline(pid) or 'command line unreadable'})" for pid in pids[:3]]
    more = f" and {len(pids) - 3} more" if len(pids) > 3 else ""
    return pids, ("" if source == "holder" else source + " ") + "; ".join(shown) + more


def resume_hint(path: Location) -> str:
    """Key line after a run gives up on the lock: one blocking wait instead of rereading logs."""
    shown = str(Path(path).expanduser().absolute())
    return f'resume: wait_for(lock="{shown}") | wait-for --lock {shlex.quote(shown)}'


def lock_wait_limit(value: float | None = None) -> float | None:
    """An explicit limit wins, then BS_LOCK_WAIT_S. None means wait forever (the default)."""
    source = "lock wait limit"
    if value is None:
        raw = os.getenv(LOCK_WAIT, "").strip()
        if not raw:
            return None
        try:
            value = float(raw)
        except ValueError:
            raise ValueError(f"{LOCK_WAIT}={raw!r} is not a number of seconds; unset it to wait forever") from None
        source = f"{LOCK_WAIT}={raw!r}"
    if not math.isfinite(value):
        raise ValueError(f"{source} is not a finite number of seconds; omit it to wait forever")
    if value < 0:
        raise ValueError(f"{source} is negative; omit it to wait forever")
    return value


class LockTimeout(OSError):
    pass


class BadOption(ValueError):
    """An invalid chore option, reported before any work starts. The CLIs print it and exit 2."""


class LockWait:
    """Say who holds a busy lock, then repeat a short line every BS_LOCK_REPORT_S seconds."""

    def __init__(self, path: Path, limit: float | None, run: Run | None = None):
        self.path, self.limit, self.run = path, limit, run
        self.start = time.monotonic()
        try:
            interval = float(os.getenv(LOCK_REPORT) or 30)
        except ValueError:
            interval = 30.0
        self.interval = max(interval, 0.1) if math.isfinite(interval) else 30.0
        self.next = self.start + self.interval
        self.lines: list[str] = []
        self.acquired = False
        self.waited = 0.0  # Seconds spent waiting for the lock, as far as polling saw.

    def emit(self, line: str) -> None:
        print(line, file=sys.stderr, flush=True)
        self.lines.append(line)
        if self.run is not None:
            self.run.write(line)

    def busy(self) -> None:
        bound = (f"giving up after {self.limit:g}s" if self.limit is not None
                 else f"no limit (set {LOCK_WAIT} or --lock-wait-s to give up)")
        self.emit(f"heavy lock busy: {self.path} held by {lock_holders(self.path)}; waiting, {bound}")

    def tick(self) -> None:
        now = time.monotonic()
        if now >= self.next:
            self.next = now + self.interval
            self.emit(f"still waiting ({now - self.start:.0f}s), held by {lock_holders(self.path)}")

    def expired(self) -> bool:
        return self.limit is not None and time.monotonic() - self.start >= self.limit

    def timed_out(self) -> bool:
        """After a silent exit 125 from flock -w: was that flock giving up? Only if the
        limit has elapsed, the lock was not seen taken, and someone still holds it.
        Otherwise the 125 is the command's own exit status."""
        return not self.acquired and self.expired() and _lock_held(self.path) is not False

    def give_up(self) -> str:
        # Holder pids and guidance first: key lines keep only 300 characters, and
        # a deep lock path or long command line must not push them out. The log
        # and stderr keep the whole line.
        pids, holders = _holders(self.path)
        who = ("held by " + ", ".join(f"pid {pid}" for pid in pids[:3]) + (" and more" if len(pids) > 3 else "")
               if pids else "holder unidentified")
        line = (f"gave up after {time.monotonic() - self.start:.0f}s, {who}. Rerun when the holder finishes, "
                f"raise or unset {LOCK_WAIT}/--lock-wait-s, or stop a hung holder. Never delete the lock "
                f"file (two builds would run at once). {self.path} held by {holders}")
        self.emit(line)
        return line


def acquire(file: BinaryIO, path: Path, limit: float | None, run: Run | None = None) -> None:
    """Take an exclusive flock, reporting the holder while it is busy.
    Without a limit this blocks exactly like flock(LOCK_EX). A limit polls."""
    import fcntl

    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return
    except BlockingIOError:
        pass
    wait = LockWait(path, limit, run)
    wait.busy()
    if limit is None:
        done = threading.Event()

        def heartbeat() -> None:
            while not done.wait(max(wait.next - time.monotonic(), 0)):
                wait.tick()

        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        try:
            fcntl.flock(file, fcntl.LOCK_EX)
        finally:
            done.set()
            thread.join()
        return
    step = 0.005
    while True:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            pass
        if wait.expired():
            raise LockTimeout(wait.give_up())
        wait.tick()
        remaining = wait.start + limit - time.monotonic()
        if remaining > 0:
            time.sleep(min(step, remaining))
        step = min(step * 1.5, 0.05)


class LockedArgv(list):
    """A flock CLI command from locked(). Compares equal to the plain argv list."""
    path: Path
    limit: float | None = None


def locked(argv: list[str], lock: bool, lock_path: Location, wait_s: float | None = None) -> list[str]:
    if not lock:
        return argv
    path = Path(lock_path).expanduser().absolute()
    state = inherited_lock(path)
    if state.inherited:
        return argv
    path.parent.mkdir(parents=True, exist_ok=True)
    limit = None if state.nonblocking else lock_wait_limit(wait_s)
    if state.nonblocking:
        prefix = _TRY_FLOCK
    elif limit is not None:
        prefix = ["flock", "-w", f"{limit:g}", "-E", "125"]
    else:
        prefix = ["flock"]
    command = LockedArgv([*prefix, str(path), *argv])
    command.path, command.limit = path, limit
    return command


def _flock_acquired(pid: int, path: Path) -> bool | None:
    """Whether a flock CLI process holds path yet. None when /proc cannot tell."""
    try:
        wanted = path.stat()
        for fd in (Path("/proc") / str(pid) / "fd").iterdir():
            try:
                if os.path.samestat(wanted, fd.stat()):
                    return _flock_mode(Path("/proc") / str(pid) / "fdinfo" / fd.name) == "WRITE"
            except OSError:
                continue
    except OSError:
        return None
    return False


def diagnostic(output: str) -> str:
    lines = output.strip().splitlines()
    for pattern in (r"^(?:FAIL|ERROR): ", r"panicked at", r"^error(?:\[E\d+\])?:",
                    r"(?i)^(?:FAIL|ERROR|fatal|Traceback|Diff in|.*\[rejected\])"):
        for line in lines:
            if re.search(pattern, line):
                return line.strip()[:300]
    return lines[-1][:300] if lines else ""


def done(run: Run, summary: str) -> ChoreResult:
    """Finish and end the log with "[done] <summary>", so wait_for(log=..., marker=r"^\\[done\\] ")
    can tell a finished run. A failed run's summary starts "<step> failed | "."""
    result = run.finish(summary)
    run.write(f"[done] {result['summary']}")
    return result


def _win_command(argv: Sequence[str], env: Mapping[str, str] | None) -> Sequence[str]:
    """Resolve bare command names via PATHEXT/env PATH on Windows so .cmd/.bat shims work without shell=True."""
    if os.name != "nt" or not argv or os.path.dirname(argv[0]):
        return argv
    import shutil
    path = None
    if env is not None:
        for key, value in env.items():
            if key.upper() == "PATH":
                path = value
                break
    resolved = shutil.which(argv[0], path=path)
    return [resolved, *argv[1:]] if resolved else argv


class Run:
    def __init__(self, name: str, log_dir: Location | None):
        self.start = time.monotonic()
        fixed = os.environ.pop(RUN_LOG, None)
        if fixed:
            self.path = Path(fixed).absolute()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.touch()
        else:
            directory = Path(log_dir or os.getenv("BS_CHORES_LOG_DIR") or "~/.cache/bs-chores/logs").expanduser()
            directory.mkdir(parents=True, exist_ok=True)
            while True:
                candidate = directory / f"{name}-{os.urandom(4).hex()}.log"
                try:
                    fd = os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                except FileExistsError:
                    continue
                os.close(fd)
                self.path = candidate.absolute()
                break
        self.counts: dict[str, int] = {}
        self.lines: list[str] = []
        self.failure = ""
        self.lock_wait_s = 0.0  # Heavy-lock wait across commands (compact output reports it).
        self.lock_error = False  # A command gave up on the lock or hit a lock conflict (exit 125).
        self.step_results: list[tuple[str, int, str]] = []  # (step, exit code, output), filled by suites.

    def write(self, text: str) -> None:
        with self.path.open("a", encoding="utf-8", newline="") as f:
            f.write(text + "\n")

    def fail(self, step: str, detail: str) -> None:
        self.write(f"{step}: {detail}")
        if not self.failure:
            self.failure = step
            self.lines.insert(0, f"{step}: {detail[:300]}")

    def command(self, step: str, argv: Sequence[str], cwd: Location, *,
                env: dict[str, str] | None = None, separate: bool = False,
                stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        self.write(f"\n[{step}] $ {shlex.join(argv)}")
        start = time.monotonic()
        wait: LockWait | None = None
        try:
            # Keep build and test output visible on disk even during a long run.
            # JSON and patch consumers need stdout free of stderr diagnostics.
            with self.path.open("a+b") as log:
                start_pos = log.tell()
                with subprocess.Popen(
                    _win_command(argv, env), cwd=cwd, env=env, stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE if separate else log,
                    stderr=subprocess.PIPE if separate else subprocess.STDOUT,
                ) as proc:
                    try:
                        stdout, stderr, wait = self._communicate(proc, argv,
                                                                 stdin.encode() if stdin is not None else b"")
                    except BaseException:
                        proc.kill()  # As subprocess.run does, e.g. on KeyboardInterrupt.
                        raise
                if separate:
                    log.write(stdout + stderr)
                    out = stdout.decode("utf-8", "replace")
                else:
                    log.seek(start_pos)
                    out = log.read().decode("utf-8", "replace")
            err = (stderr or b"").decode("utf-8", "replace")
            result = subprocess.CompletedProcess(argv, proc.returncode, out, err)
            for line in wait.lines if wait is not None else ():
                self.write(line)
        except OSError as exc:
            result = subprocess.CompletedProcess(argv, 127, "", str(exc))
            self.write(str(exc))
        self.write(f"\n[{step}] exit {result.returncode} in {time.monotonic() - start:.3f}s")
        if result.returncode:
            detail = diagnostic(result.stderr or result.stdout)
            if result.returncode == 125 and not detail and argv[:len(_TRY_FLOCK)] == _TRY_FLOCK:
                detail = LOCK_CONFLICT
            gave_up = result.returncode == 125 and not detail and wait is not None and wait.timed_out()
            if gave_up:
                wait.waited = time.monotonic() - wait.start  # Gave up while still waiting: all wait.
                detail = wait.give_up()
            if gave_up or detail == LOCK_CONFLICT:
                self.lock_error = True
            self.fail(step, detail or f"exit {result.returncode}")
            if gave_up:
                self.lines.append(resume_hint(argv.path))
        if wait is not None:
            self.lock_wait_s += wait.waited
        return result

    def _communicate(self, proc: subprocess.Popen[bytes], argv: Sequence[str],
                     data: bytes) -> tuple[bytes, bytes, LockWait | None]:
        if not isinstance(argv, LockedArgv) or argv[:len(_TRY_FLOCK)] == _TRY_FLOCK:
            stdout, stderr = proc.communicate(data)
            return stdout or b"", stderr or b"", None
        # A blocking flock CLI child prints nothing while it waits. Name the
        # holder once it is clearly busy and repeat while the child waits.
        # Run.command logs these lines after the child's output, which it parses.
        # A short limit can expire before the first poll, so Run.command asks
        # wait.timed_out() rather than relying on a busy line having printed.
        wait, busy, step = LockWait(argv.path, argv.limit), False, 0.5
        first: bytes | None = data  # communicate() rejects input after its first call.
        while True:
            try:
                stdout, stderr = proc.communicate(first, timeout=step)
                return stdout or b"", stderr or b"", wait
            except subprocess.TimeoutExpired:
                first = None
            if proc.poll() is not None:
                continue  # Exited (a zombie has no fds): collect its output, it is not waiting.
            held = _flock_acquired(proc.pid, argv.path)
            if held is not False:  # Acquired, or /proc cannot tell: stop watching.
                wait.acquired = True
                if busy:
                    wait.waited = time.monotonic() - wait.start
                stdout, stderr = proc.communicate()
                return stdout or b"", stderr or b"", wait
            wait.waited = time.monotonic() - wait.start  # Still waiting: a lower bound so far.
            if not busy:
                busy = True
                wait.busy()
            else:
                wait.tick()

    def finish(self, summary: str) -> ChoreResult:
        if self.failure:
            summary = f"{self.failure} failed | {summary}"
        return ChoreResult(ok=not self.failure, summary=summary, counts=self.counts,
                           key_lines=self.lines, wall_s=round(time.monotonic() - self.start, 4),
                           log_path=str(self.path))
