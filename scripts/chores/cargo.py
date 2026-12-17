"""Cargo phase splitting."""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from ._cargo_target import cargo_env, cargo_target, log_target
from ._common import ChoreResult, LOCK, Location, Run, done, header
from ._jobs import DETACH_HELP, launch
from .locking import OPTIONS, OUTPUT, command_cli, detach_args, phase


@header(OUTPUT + " With detach, returns at once: summary \"DETACHED | handle cargo-xxxx | log <path>\".",
        covers=("cargo test", "cargo build", "cargo check", "cargo clippy"),
        action="Cargo subcommand.", args="Remaining cargo arguments including test filters.", **OPTIONS,
        detach=DETACH_HELP)
def bs_cargo(action: str, args: Sequence[str] = (), *, lock_path: Location = LOCK,
             target: Location | None = None, log_dir: Location | None = None,
             lock_wait_s: float | None = None, detach: bool = False) -> ChoreResult:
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
    if detach:
        return launch("cargo", "scripts.chores.cargo", detach_args(lock_path, target, lock_wait_s, [action, *args]),
                      logs=log_dir, lock_path=lock_path)
    run = Run("bs-cargo", log_dir)
    argv = ["cargo", action, *args]
    label = "cargo-" + action
    options = argv[:argv.index("--")] if "--" in argv else argv
    cwd = Path.cwd()
    output = cargo_target(cwd, options)
    log_target(run, cwd, output)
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
