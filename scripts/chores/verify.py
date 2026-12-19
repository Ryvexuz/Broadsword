"""One-call fmt, lint/check and touched tests with compact output (check_suite light v2 underneath)."""
from __future__ import annotations

import argparse
import sys

from ._common import COMPACT_EXIT, LOCK, LOCK_HELP, LOG_HELP, PATH_HELP, WAIT_HELP, BadOption, ChoreResult, \
    Location, header
from ._jobs import launch
from .suite import EXIT_LOCK, EXIT_RUNNING, MAX_ERRORS, _checks, check_options, compact_report

_OUTPUT = ("Compact text, not JSON. First line \"VERIFY PASS|FAIL | steps <passed>/<total> | crates: "
           "<list|workspace|none> | <wall>s | lock wait <s>s\"; on failure \"failed: <step>\", then up to "
           "max_errors lines \"file:line: message\" or \"FAILED <test>\" (\"+N more error lines in log\" when "
           "cut), then \"log: <path>\". The in-process result has the first line as summary, all lines in "
           "key_lines and counts.exit_code. CLI exit 0 pass, 1 a check failed, 75 detached (still running), "
           "125 lock give-up or lock setup error, 2 invalid option. With detach, returns at once with "
           "\"DETACHED | handle ver-xxxx | log <path>\"; the run's log ends with the compact summary and "
           "wait_for(job=...) reports it. Executable `scripts/chores/bin/bs-verify`. An opt-in convenience, "
           "not a gate: the full check_suite and CI are unchanged.")


@header(_OUTPUT, covers=("cargo fmt", "cargo clippy", "cargo check", "cargo test",
                         "python -I -B -m unittest discover", "git diff"),
        worktree="Broadsword checkout (default: current directory).",
        scope=("'changed' (default) scopes fmt, Clippy, cargo check and Rust tests to the crates touched since "
               "base plus their dependents (check_suite light v2); 'workspace' uses light mode's current "
               "commands. Workspace-level and unknown changes fall back to workspace scope."),
        light=("True (default): check_suite light selection (fmt, Rust steps only when Rust changed, touched "
               "Python suites). False: the full check_suite steps; scope is then ignored."),
        detach=("Start the run in its own session and return at once with \"DETACHED | handle <id> | log "
                "<path>\" (CLI exit 75). Wait on it with wait_for(job=<id>)."),
        max_errors="Maximum error lines shown (default 10). The full output is always in the log.",
        base="Diff base for changed paths. Defaults to the merge base with origin/main.",
        log_dir=LOG_HELP, target_dir="Override CARGO_TARGET_DIR.", lock=LOCK_HELP, lock_path=PATH_HELP,
        lock_wait_s=WAIT_HELP)
def verify(worktree: Location = ".", *, scope: str = "changed", light: bool = True, detach: bool = False,
           max_errors: int = MAX_ERRORS, base: str | None = None, log_dir: Location | None = None,
           target_dir: Location | None = None, lock: bool = True, lock_path: Location = LOCK,
           lock_wait_s: float | None = None) -> ChoreResult:
    """Run fmt, lint/check and the touched tests in sequence, stopping at the first failing step."""
    check_options(scope, "heavy", max_errors)
    if detach:
        args = [str(worktree), "--scope", scope, "--light" if light else "--no-light", "--max-errors",
                str(max_errors), "--lock-path", str(lock_path)]
        args += ["--lock"] if lock else ["--no-lock"]
        for flag, value in (("--base", base), ("--log-dir", log_dir), ("--target-dir", target_dir),
                            ("--lock-wait-s", lock_wait_s)):
            if value is not None:
                args += [flag, str(value)]
        result = launch("ver", "scripts.chores.verify", args, logs=log_dir, lock_path=lock_path if lock else None)
        result["counts"][COMPACT_EXIT] = EXIT_RUNNING if result["ok"] else EXIT_LOCK
        return result
    result, run, total, label = _checks(
        worktree, light=light, scope=scope if light else "workspace", base=base, target_dir=target_dir,
        stop_on_failure=True, lock=lock, lock_path=lock_path, lock_wait_s=lock_wait_s, log_dir=log_dir,
        name="verify")
    lines, code = compact_report("VERIFY", result, run, total=total, crates=label,
                                 lock_mode="heavy" if lock else "none", max_errors=max_errors)
    for line in lines:
        run.write(line)  # The log ends with the compact summary, for wait_for and later reads.
    return ChoreResult(ok=result["ok"], summary=lines[0], counts={**result["counts"], COMPACT_EXIT: code},
                       key_lines=lines, wall_s=result["wall_s"], log_path=result["log_path"])


def main(argv: list[str] | None = None) -> int:
    meanings = {p["name"]: p["meaning"] for p in verify.CHORE["parameters"]}  # type: ignore[attr-defined]
    parser = argparse.ArgumentParser(prog="verify", description=verify.__doc__)
    parser.add_argument("worktree", nargs="?", default=".", help=meanings["worktree"])
    parser.add_argument("--scope", choices=("changed", "workspace"), default="changed", help=meanings["scope"])
    parser.add_argument("--light", action=argparse.BooleanOptionalAction, default=True, help=meanings["light"])
    parser.add_argument("--detach", action="store_true", help=meanings["detach"])
    parser.add_argument("--max-errors", type=int, default=MAX_ERRORS, help=meanings["max_errors"])
    parser.add_argument("--base", help=meanings["base"])
    parser.add_argument("--log-dir", help=meanings["log_dir"])
    parser.add_argument("--target-dir", help=meanings["target_dir"])
    parser.add_argument("--lock", action=argparse.BooleanOptionalAction, default=True, help=meanings["lock"])
    parser.add_argument("--lock-path", default=LOCK, help=meanings["lock_path"])
    parser.add_argument("--lock-wait-s", type=float, help=meanings["lock_wait_s"])
    try:
        args = vars(parser.parse_args(sys.argv[1:] if argv is None else argv))
    except SystemExit as exc:
        return 2 if exc.code else 0
    worktree = args.pop("worktree")
    try:
        result = verify(worktree, **args)
    except BadOption as exc:
        print(f"ERROR | {exc}", file=sys.stderr)
        return 2
    print("\n".join(result["key_lines"]), flush=True)
    return result["counts"][COMPACT_EXIT]


if __name__ == "__main__":
    sys.exit(main())
