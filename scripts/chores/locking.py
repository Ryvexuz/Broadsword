"""Time a command with a POSIX advisory lock and per-child resource accounting."""
from __future__ import annotations

import argparse
from collections.abc import Sequence
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

from ._common import (Chore, ChoreResult, DETACH_AFTER_HELP, DETACH_HELP, LOCK, LOCK_CONFLICT, LOCK_FD,
                      LOCK_ID, LOG_HELP, Location, PATH_HELP, WAIT_HELP, LockTimeout, Run, acquire,
                      cli_exit_code, diagnostic, header, done, inherited_lock, local_lock_file, lock_id,
                      lock_wait_limit, resume_hint)
from ._live import LIVE_TARGET, append_live

OPTIONS = dict(lock_path=PATH_HELP, target=LIVE_TARGET, log_dir=LOG_HELP, lock_wait_s=WAIT_HELP)
OUTPUT = ("Phase count and final exit_code. Key lines show timings or the first failure. "
          "The ledger records cmd, wait_s, hold_s, peak_rss_mb (largest child RSS) and "
          "MemAvailable_mb at command start. BS_JOB_ID, BS_JOB_AGENT and BS_JOB_MODEL identify the run. "
          "Without them job_id falls back to the calling agent's session (agy ANTIGRAVITY_SOURCE_METADATA "
          "rootConversationId, CODEX_THREAD_ID or CODEX_SESSION_ID, CLAUDE_CODE_SESSION_ID), then the git "
          "branch of the working directory, and agent to the branch's linux/<agent>/ segment, then the "
          "session's CLI (lowercased). job_source and branch record which was used. "
          "With none of these each log is a separate holder. Setup errors exit 125, launch errors 126 "
          "or 127 (command missing). A started command supplies its own exit status "
          "(128 + signal if terminated by a signal), or 1 if the "
          "command exited 0 but chore logging failed.")


def _available() -> float | None:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024
    except OSError:
        pass
    return None


@contextmanager
def _temp_lock_dir():
    base = Path(os.environ.get("TMPDIR") or os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
    base.mkdir(parents=True, exist_ok=True)
    while True:
        path = base / f"bs-lock-{os.getpid()}-{os.urandom(4).hex()}"
        try:
            os.mkdir(path, 0o700)
            break
        except FileExistsError:
            continue
    try:
        yield str(path)
    finally:
        try:
            for entry in os.scandir(path):
                if entry.is_dir(follow_symlinks=False):
                    import shutil
                    shutil.rmtree(path, ignore_errors=True)
                    return
                try:
                    os.unlink(entry.path)
                except OSError:
                    pass
            os.rmdir(path)
        except OSError:
            pass


def phase(run: Run, label: str, argv: Sequence[str], lock_path: Location | None,
          target: Location | None, name: str, lock_wait_s: float | None = None, *,
          cargo_environment: dict[str, str] | None = None) -> int:
    cmd = shlex.join(argv)
    run.write(f"[{name}] $ {cmd}")
    start = time.monotonic()
    wait = hold = rss = memory = acquired = None
    code = 125
    try:
        import fcntl

        with ExitStack() as stack:
            log = stack.enter_context(run.path.open("a+b"))
            env = os.environ.copy() if cargo_environment is None else cargo_environment.copy()
            pass_fds = ()
            if lock_path is not None:
                path = Path(lock_path).expanduser()
                path.parent.mkdir(parents=True, exist_ok=True)
                state = inherited_lock(path)
                fd = state.fd
                inner = stack.enter_context(_temp_lock_dir())
                env["BROADSWORD_HEAVY_LOCK"] = str(Path(inner) / "native.lock")
                if not state.inherited:
                    lock = stack.enter_context(local_lock_file(path))
                    before = time.monotonic()
                    if state.nonblocking:
                        try:
                            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        except BlockingIOError as exc:
                            raise OSError(LOCK_CONFLICT) from exc
                    else:
                        acquire(lock, path, lock_wait_limit(lock_wait_s), run)
                    acquired = time.monotonic()
                    wait = acquired - before
                    fd = lock.fileno()
                if fd is not None:
                    env[LOCK_FD] = str(fd)
                    env[LOCK_ID] = f"{lock_id(os.fstat(fd))}@{os.getpid()}"
                    pass_fds = (fd,)
            try:
                memory = _available()
                # Lock-wait lines went to the log above; diagnose only the command's own output.
                offset = log.seek(0, os.SEEK_END)
                try:
                    child = subprocess.Popen(argv, env=env, pass_fds=pass_fds,
                                             stdout=log, stderr=subprocess.STDOUT)
                except OSError as exc:
                    code = 127 if isinstance(exc, FileNotFoundError) else 126
                    raise
                with child as proc:
                    # wait4 isolates this phase from earlier high-water marks in the calling agent.
                    _, status, usage = os.wait4(proc.pid, 0)
                    proc.returncode = os.waitstatus_to_exitcode(status)
                    code = proc.returncode if proc.returncode >= 0 else 128 - proc.returncode
                    rss = usage.ru_maxrss / (1024**2 if sys.platform == "darwin" else 1024)
            finally:
                if acquired is not None:
                    hold = time.monotonic() - acquired
            if code:
                log.seek(offset)
                run.fail(name, diagnostic(log.read().decode(errors="replace")) or f"exit {code}")
    except (ImportError, OSError, ValueError) as exc:
        run.fail(name, str(exc))
        if isinstance(exc, LockTimeout) and lock_path is not None:
            run.lines.append(resume_hint(lock_path))
    wall = time.monotonic() - start
    line = f"{name} exit {code} in {wall:.3f}s"
    if hold is not None:
        line += f" | wait {wait:.3f}s hold {hold:.3f}s"
    run.write(line)
    run.lines.append(line)
    run.counts.update(phases=run.counts.get("phases", 0) + 1, exit_code=code)
    cargo_target_dir = cargo_environment.get("CARGO_TARGET_DIR") if cargo_environment is not None else None
    append_live(run, target, label, cmd, code, wall, cmd=cmd, phase=name, wait_s=wait,
                hold_s=hold, peak_rss_mb=rss, MemAvailable_mb=memory, identify=True,
                **({"cargo_target_dir": cargo_target_dir} if cargo_target_dir is not None else {}))
    return code


def detach_args(lock_path: Location, target: Location | None, lock_wait_s: float | None,
                tail: Sequence[str]) -> list[str]:
    """CLI arguments that rerun bs_lock or bs_cargo in a detached process (see command_cli)."""
    args = ["--lock-path", str(Path(lock_path).expanduser().absolute())]
    if target is not None:
        args += ["--target", str(Path(target).expanduser().absolute())]
    if lock_wait_s is not None:
        args += ["--lock-wait-s", repr(float(lock_wait_s))]
    return [*args, *tail]


@header(OUTPUT + " With detach, returns at once: summary \"DETACHED | handle lock-xxxx | log <path>\".",
        covers=("flock",), label="Chore type for this command.", command="Command argv after --.",
        **OPTIONS, detach=DETACH_HELP)
def bs_lock(label: str, command: Sequence[str], *, lock_path: Location = LOCK,
            target: Location | None = None, log_dir: Location | None = None,
            lock_wait_s: float | None = None, detach: bool = False) -> ChoreResult:
    """bs-lock LABEL -- COMMAND takes the flock itself. Invoke it directly.
    BS_HEAVY_LOCK_FD names the inherited descriptor and BS_HEAVY_LOCK_ID
    records device:inode@wrapper_pid. Only the outer holder records wait and hold.
    If a subprocess drops the descriptor, Linux can verify an ancestor's
    exclusive flock via /proc. Protection then lasts only while that ancestor
    keeps the lock. An unrelated marker or a completed search with no holder
    allows normal waiting. If inspection is unavailable for a matching marker
    or a shared lock is inherited, a nonblocking conflict returns 125.
    For portable nesting pass_fds=(int(os.environ["BS_HEAVY_LOCK_FD"]),)
    preserves the lock across Python subprocesses. Plain flock nesting needs
    Linux fdinfo and a preserved exclusive descriptor.
    A daemon retaining the descriptor prolongs the lock and its descendants
    can reuse it without waiting for each other. Start daemons outside the
    wrapper or close the descriptor and unset both markers before launch.
    Native build scripts reopen BROADSWORD_HEAVY_LOCK, so the child gets
    a private inner lock.
    While the lock is busy stderr names the holder (pid and command line)
    and repeats a "still waiting" line every BS_LOCK_REPORT_S seconds (30).
    The default waits forever. --lock-wait-s or BS_LOCK_WAIT_S gives up with
    exit 125 and says how to proceed, with a wait_for resume line."""
    if detach:
        from ._jobs import launch
        return launch("lock", "scripts.chores.locking",
                      detach_args(lock_path, target, lock_wait_s, [label, "--", *command]),
                      logs=log_dir, lock_path=lock_path)
    run = Run("bs-lock", log_dir)
    code = phase(run, label, command, lock_path, target, "locked", lock_wait_s)
    return done(run, f"{label} | exit {code}")


def command_cli(fn: Chore) -> None:
    parser = argparse.ArgumentParser(description=fn.__doc__, allow_abbrev=False)
    for key, help_text in OPTIONS.items():
        parser.add_argument("--" + key.replace("_", "-"), default=LOCK if key == "lock_path" else None,
                            type=float if key == "lock_wait_s" else None, help=help_text)
    parser.add_argument("--detach", action="store_true", help=DETACH_HELP)
    if fn is not bs_lock:
        parser.add_argument("--detach-after", metavar="DUR", help=DETACH_AFTER_HELP)
    # Parse the entire tail together so cargo test -- FILTER retains its separator.
    parser.add_argument("tail", nargs=argparse.REMAINDER, metavar="LABEL -- COMMAND" if fn is bs_lock else "ACTION ARGS")
    args = vars(parser.parse_args())
    if fn is not bs_lock:
        if args["detach"] and args["detach_after"] is not None:
            parser.error("--detach and --detach-after cannot be used together")
        if args["detach_after"] is not None:
            from .wait import BadInput, parse_duration
            try:
                parse_duration(args["detach_after"], allow_ms=True)
            except BadInput as exc:
                parser.error(str(exc))
    tail = args.pop("tail")
    if not tail:
        parser.error("expected a label or Cargo subcommand")
    label, *command = tail
    if fn is bs_lock:
        if command[:1] == ["--"]:
            command.pop(0)
        if not command:
            parser.error("expected a command after the label")
    elif label not in ("test", "clippy", "build", "check"):
        parser.error("expected test, clippy, build or check")
    result = fn(label, command, **args)
    if args["detach"] or (args.get("detach_after") is not None and "exit_code" not in result["counts"]):
        print("\n".join(result["key_lines"] or [result["summary"]]))
        sys.exit(0 if result["ok"] else 125)
    print(json.dumps(result))
    code = result["counts"]["exit_code"]
    if code < 0:
        code = 128 - code
    sys.exit(code or cli_exit_code(result))


if __name__ == "__main__":
    command_cli(bs_lock)
