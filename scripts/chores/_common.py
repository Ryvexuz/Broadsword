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
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, TypedDict, TypeVar

Location = str | Path
LOCK = "~/.cache/bs-locks/heavy-build.lock"
LOCK_FD = "BS_HEAVY_LOCK_FD"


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


def inherited_lock(path: Path) -> int | None:
    """Reuse only a descriptor for this lock, never a marker for another path."""
    try:
        wanted = path.stat()
    except FileNotFoundError:
        return None
    marker = os.getenv(LOCK_FD)
    if marker:
        try:
            fd = int(marker)
            if os.path.samestat(wanted, os.fstat(fd)):
                return fd
        except (OSError, ValueError, OverflowError):
            pass
    # Plain flock(1) passes its descriptor without setting our marker. On
    # Linux fdinfo distinguishes an exclusive flock from an ordinary open.
    try:
        entries = list(Path("/proc/self/fdinfo").iterdir())
    except OSError:
        return None
    for entry in entries:
        try:
            fd = int(entry.name)
            if os.path.samestat(wanted, os.fstat(fd)) and re.search(
                    r"(?m)^lock:\s+\d+: FLOCK\s+ADVISORY\s+WRITE\b", entry.read_text()):
                return fd
        except (OSError, ValueError):
            continue  # descriptors can close during enumeration
    return None


def locked(argv: list[str], lock: bool, lock_path: Location) -> list[str]:
    if not lock:
        return argv
    path = Path(lock_path).expanduser().absolute()
    if inherited_lock(path) is not None:
        return argv
    path.parent.mkdir(parents=True, exist_ok=True)
    return ["flock", str(path), *argv]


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
            self.fail(step, diagnostic(result.stderr or result.stdout) or f"exit {result.returncode}")
        return result

    def finish(self, summary: str) -> ChoreResult:
        if self.failure:
            summary = f"{self.failure} failed | {summary}"
        return ChoreResult(ok=not self.failure, summary=summary, counts=self.counts,
                           key_lines=self.lines, wall_s=round(time.monotonic() - self.start, 4),
                           log_path=str(self.path))
