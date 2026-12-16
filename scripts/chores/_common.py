"""Shared process, result, and command-line support."""
from __future__ import annotations

import argparse
import inspect
import json
import os
import re
import shlex
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO, NamedTuple, TypedDict, TypeVar

Location = str | Path
LOCK = "~/.cache/bs-locks/heavy-build.lock"
LOCK_FD = "BS_HEAVY_LOCK_FD"
LOCK_ID = "BS_HEAVY_LOCK_ID"
LOCK_CONFLICT = "flock conflict (stale or unverifiable BS_HEAVY_LOCK_FD or inherited shared lock)"
_TRY_FLOCK = ["flock", "-n", "-E", "125"]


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


def header(output: str, /, *, covers: tuple[str, ...] = (), **meanings: str) -> Callable[[_F], _F]:
    """Keep names, types and defaults in one place, the callable signature."""
    def describe(fn: _F) -> _F:
        params = []
        for p in inspect.signature(fn).parameters.values():
            required = p.default is p.empty
            params.append(dict(name=p.name, type=p.annotation, required=required,
                               keyword_only=p.kind is p.KEYWORD_ONLY,
                               default=None if required else p.default, meaning=meanings[p.name]))
        CHORE[fn.__name__] = dict(name=fn.__name__, description=inspect.getdoc(fn),
                                  parameters=params, output=output, covers=covers)
        setattr(fn, "CHORE", CHORE[fn.__name__])
        return fn
    return describe


LOG_HELP = "Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs."
LOCK_HELP = "Serialize heavy commands with flock."
PATH_HELP = "Path to the shared flock file."


def cli(*functions: Chore) -> None:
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
    print(json.dumps(fn(**args), ensure_ascii=True))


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


def locked(argv: list[str], lock: bool, lock_path: Location) -> list[str]:
    if not lock:
        return argv
    path = Path(lock_path).expanduser().absolute()
    state = inherited_lock(path)
    if state.inherited:
        return argv
    path.parent.mkdir(parents=True, exist_ok=True)
    prefix = _TRY_FLOCK if state.nonblocking else ["flock"]
    return [*prefix, str(path), *argv]


def diagnostic(output: str) -> str:
    lines = output.strip().splitlines()
    for pattern in (r"^(?:FAIL|ERROR): ", r"panicked at", r"^error(?:\[E\d+\])?:",
                    r"(?i)^(?:FAIL|ERROR|fatal|Traceback|Diff in|.*\[rejected\])"):
        for line in lines:
            if re.search(pattern, line):
                return line.strip()[:300]
    return lines[-1][:300] if lines else ""


class Run:
    def __init__(self, name: str, log_dir: Location | None):
        self.start = time.monotonic()
        directory = Path(log_dir or os.getenv("BS_CHORES_LOG_DIR") or "~/.cache/bs-chores/logs").expanduser()
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=directory, prefix=name + "-", suffix=".log", delete=False) as f:
            self.path = Path(f.name).absolute()
        self.counts: dict[str, int] = {}
        self.lines: list[str] = []
        self.failure = ""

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
        try:
            # Keep build and test output visible on disk even during a long run.
            # JSON and patch consumers need stdout free of stderr diagnostics.
            with self.path.open("a+b") as log:
                start_pos = log.tell()
                proc = subprocess.run(
                    argv, cwd=cwd, env=env, input=stdin.encode() if stdin is not None else b"",
                    stdout=subprocess.PIPE if separate else log,
                    stderr=subprocess.PIPE if separate else subprocess.STDOUT,
                )
                if separate:
                    log.write(proc.stdout + proc.stderr)
                    out = proc.stdout.decode("utf-8", "replace")
                else:
                    log.seek(start_pos)
                    out = log.read().decode("utf-8", "replace")
            err = (proc.stderr or b"").decode("utf-8", "replace")
            result = subprocess.CompletedProcess(argv, proc.returncode, out, err)
        except OSError as exc:
            result = subprocess.CompletedProcess(argv, 127, "", str(exc))
            self.write(str(exc))
        self.write(f"\n[{step}] exit {result.returncode} in {time.monotonic() - start:.3f}s")
        if result.returncode:
            detail = diagnostic(result.stderr or result.stdout)
            if result.returncode == 125 and not detail and argv[:len(_TRY_FLOCK)] == _TRY_FLOCK:
                detail = LOCK_CONFLICT
            self.fail(step, detail or f"exit {result.returncode}")
        return result

    def finish(self, summary: str) -> ChoreResult:
        if self.failure:
            summary = f"{self.failure} failed | {summary}"
        return ChoreResult(ok=not self.failure, summary=summary, counts=self.counts,
                           key_lines=self.lines, wall_s=round(time.monotonic() - self.start, 4),
                           log_path=str(self.path))
