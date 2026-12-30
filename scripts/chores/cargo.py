"""Cargo phase splitting."""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
import time
from typing import Any

from ._cargo_target import cargo_env, cargo_target, claim_target, log_target
from ._common import (ChoreResult, DETACH_AFTER_HELP, DETACH_HELP, LOCK, Location, Run, cli_exit_code,
                      done, header)
from .locking import OPTIONS, OUTPUT, command_cli, detach_args, phase

_DETACH_AFTER_POLL_S = 0.025
_RESULT_KEYS = ("ok", "summary", "counts", "key_lines", "wall_s", "log_path")


def _is_chore_result(data: dict[str, Any] | None) -> bool:
    if not isinstance(data, dict) or not all(k in data for k in _RESULT_KEYS):
        return False
    counts = data["counts"]
    return (isinstance(data["ok"], bool)
            and isinstance(data["summary"], str)
            and isinstance(counts, dict)
            and isinstance(counts.get("exit_code"), int)
            and not isinstance(counts.get("exit_code"), bool)
            and isinstance(data["key_lines"], list)
            and isinstance(data["log_path"], str))


def _inline_result(action: str, handle: str, out_path: Path, log_path: str, code: int,
                   start: float) -> ChoreResult:
    from .wait import _last_json, _tail
    data = _last_json(out_path)
    if _is_chore_result(data):
        assert data is not None
        child_code = data["counts"]["exit_code"]
        if child_code < 0:
            child_code = 128 - child_code
        if (child_code or cli_exit_code(data)) == code:
            return ChoreResult(ok=data["ok"], summary=data["summary"], counts=data["counts"],
                               key_lines=data["key_lines"], wall_s=data["wall_s"],
                               log_path=data["log_path"])
        counts = dict(data["counts"], exit_code=code)
        return ChoreResult(ok=False, summary=f"detached failed | cargo-{action} | exit {code}",
                           counts=counts, key_lines=list(data["key_lines"]),
                           wall_s=data["wall_s"], log_path=data["log_path"])
    lines = _tail(out_path, 5)
    if not lines:
        lines = [f"job {handle} exited {code} without result JSON"]
    return ChoreResult(ok=False, summary=f"detached failed | cargo-{action} | exit {code}",
                       counts={"phases": 0, "exit_code": code}, key_lines=lines,
                       wall_s=round(time.monotonic() - start, 4), log_path=log_path)


def _run_detach_after(action: str, args: Sequence[str], *, lock_path: Location,
                      target: Location | None, log_dir: Location | None,
                      lock_wait_s: float | None, limit: float) -> ChoreResult:
    from ._jobs import exit_code, job_dir, launch, read_job
    from .wait import _alive
    start = time.monotonic()
    deadline = start + limit
    started = launch("cargo", "scripts.chores.cargo",
                     detach_args(lock_path, target, lock_wait_s, [action, *args]),
                     logs=log_dir, lock_path=lock_path)
    if not started["ok"]:
        return started
    handle = started["summary"].split(" | ")[1].split()[1]
    job = read_job(handle)
    out_path = Path(job["out_path"]) if job and job.get("out_path") else job_dir() / f"{handle}.out"
    pid = started["counts"].get("pid")
    lost_since: float | None = None
    while True:
        code = exit_code(handle)
        if code is not None:
            return _inline_result(action, handle, out_path, started["log_path"], code, start)
        if pid and not _alive(int(pid)):
            code = exit_code(handle)
            if code is not None:
                return _inline_result(action, handle, out_path, started["log_path"], code, start)
            now = time.monotonic()
            if lost_since is None:
                lost_since = now
            elif now - lost_since >= 0.2:
                return ChoreResult(
                    ok=False,
                    summary=f"detached failed | cargo-{action} | supervisor pid {pid} gone without an exit file",
                    counts={"phases": 0, "exit_code": 125},
                    key_lines=[f"job {handle} | supervisor pid {pid} gone without an exit file"],
                    wall_s=round(now - start, 4),
                    log_path=started["log_path"],
                )
        else:
            lost_since = None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(_DETACH_AFTER_POLL_S, remaining))
    code = exit_code(handle)
    if code is not None:
        return _inline_result(action, handle, out_path, started["log_path"], code, start)
    return ChoreResult(ok=started["ok"], summary=started["summary"], counts=started["counts"],
                       key_lines=started["key_lines"], wall_s=round(time.monotonic() - start, 4),
                       log_path=started["log_path"])


@header(OUTPUT + " With detach, returns at once: summary \"DETACHED | handle cargo-xxxx | log <path>\". "
        "With detach_after, waits up to that duration and returns the foreground result if done, "
        "or the detached handle otherwise.",
        covers=("cargo test", "cargo build", "cargo check", "cargo clippy"),
        action="Cargo subcommand.", args="Remaining cargo arguments including test filters.", **OPTIONS,
        detach=DETACH_HELP, detach_after=DETACH_AFTER_HELP)
def bs_cargo(action: str, args: Sequence[str] = (), *, lock_path: Location = LOCK,
             target: Location | None = None, log_dir: Location | None = None,
             lock_wait_s: float | None = None, detach: bool = False,
             detach_after: str | float | int | None = None) -> ChoreResult:
    """bs-cargo takes the flock itself for check, build, clippy and test --no-run.
    Invoke directly. An outer bs-lock or flock holds through both test phases.
    Nested chores reuse BS_HEAVY_LOCK_FD. See bs_lock for Python pass_fds,
    Linux ancestor verification and stale markers. Plain flock nesting needs
    Linux fdinfo and a preserved exclusive descriptor. After a descriptor is
    dropped, protection depends on the verified ancestor keeping its lock.
    Only the outer holder records wait and hold. Daemons retaining the fd
    prolong the lock and their descendants can reuse it concurrently. Start
    them outside bs-cargo or close the fd and unset BS_HEAVY_LOCK_FD and
    BS_HEAVY_LOCK_ID before launch.
    The standalone run phase is unlocked, including rustdoc compiling doctests.
    Only compilation sets a private BROADSWORD_HEAVY_LOCK, so build scripts
    watching that variable may trigger an unlocked rebuild in the run phase."""
    if detach and detach_after is not None:
        raise ValueError("cannot combine detach and detach_after")
    if detach:
        from ._jobs import launch
        return launch("cargo", "scripts.chores.cargo", detach_args(lock_path, target, lock_wait_s, [action, *args]),
                      logs=log_dir, lock_path=lock_path)
    if detach_after is not None:
        from .wait import parse_duration
        limit = parse_duration(detach_after, allow_ms=True)
        assert limit is not None
        return _run_detach_after(action, args, lock_path=lock_path, target=target, log_dir=log_dir,
                                 lock_wait_s=lock_wait_s, limit=limit)
    run = Run("bs-cargo", log_dir)
    argv = ["cargo", action, *args]
    label = "cargo-" + action
    options = argv[:argv.index("--")] if "--" in argv else argv
    cwd = Path.cwd()
    output = cargo_target(cwd, options)
    log_target(run, cwd, output)
    if refusal := claim_target(cwd, output, options):
        run.fail("target folder", refusal)
        run.counts.update(phases=0, exit_code=125)  # Cargo never started, as for a lock error.
        return done(run, f"{label} | not run")
    env = cargo_env(output)
    if action == "test" and "--no-run" not in options:
        code = phase(run, label, ["cargo", "test", "--no-run", *args], lock_path, target, "compile", lock_wait_s,
                     cargo_environment=env)
        if not code:
            code = phase(run, label, argv, None, target, "run", cargo_environment=env)
    else:
        code = phase(run, label, argv, lock_path, target, "locked", lock_wait_s, cargo_environment=env)
    return done(run, f"{label} | exit {code}")


if __name__ == "__main__":
    command_cli(bs_cargo)
