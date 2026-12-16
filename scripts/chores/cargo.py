"""Cargo phase splitting."""
from __future__ import annotations

from collections.abc import Sequence

from ._common import ChoreResult, LOCK, Location, Run, header
from .locking import OPTIONS, OUTPUT, command_cli, phase


@header(OUTPUT, covers=("cargo test", "cargo build", "cargo check", "cargo clippy"),
        action="Cargo subcommand.", args="Remaining cargo arguments including test filters.", **OPTIONS)
def bs_cargo(action: str, args: Sequence[str] = (), *, lock_path: Location = LOCK,
             target: Location | None = None, log_dir: Location | None = None) -> ChoreResult:
    """bs-cargo runs cargo check, build, clippy or test. Only the test --no-run phase
    takes the lock. The unlocked run has null wait and hold times."""
    run = Run("bs-cargo", log_dir)
    argv = ["cargo", action, *args]
    label = "cargo-" + action
    options = argv[:argv.index("--")] if "--" in argv else argv
    if action == "test" and "--no-run" not in options:
        code = phase(run, label, ["cargo", "test", "--no-run", *args], lock_path, target, "compile")
        if not code:
            code = phase(run, label, argv, None, target, "run")
    else:
        code = phase(run, label, argv, lock_path, target, "locked")
    return run.finish(f"{label} | exit {code}")


if __name__ == "__main__":
    command_cli(bs_cargo)
