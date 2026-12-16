"""Run local verification and optionally include the Git branch report."""
from __future__ import annotations

import os
from pathlib import Path
import re
import sys

from ._common import ChoreResult, Location, LOCK, LOG_HELP, LOCK_HELP, PATH_HELP, Run, cli, header, locked

_PARAMS = dict(worktree="Broadsword checkout.", target_dir="Override CARGO_TARGET_DIR.",
               stop_on_failure="Return after the first failed check.", lock=LOCK_HELP,
               lock_path=PATH_HELP, log_dir=LOG_HELP)
_OUTPUT = ("Rust passed/failed/ignored, Python ran/failures/errors/skipped (combined and per suite). "
           "Key lines show the first failure and both layout probes.")


def _steps() -> list[tuple[str, list[str]]]:
    return [
        ("fmt", ["cargo", "fmt", "--check"]),
        ("clippy", ["cargo", "clippy", "--locked", "--all-targets", "--", "-D", "warnings"]),
        ("rust", ["cargo", "test", "--locked", "--offline", "-p", "broadsword", "-j", "2"]),
        *((name, [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", name])
          for name in ("scripts", "clients")),
    ]


def _counts(counts: dict[str, int], name: str, text: str) -> None:
    if name == "rust":
        for field in ("passed", "failed", "ignored"):
            counts["rust_" + field] = sum(int(n) for n in re.findall(
                rf"(?m)^test result: .*?\b(\d+) {field}\b", text))
    elif name in ("scripts", "clients"):
        report = re.search(r"(?m)^Ran (\d+) tests? in .+", text)
        if not report:
            return
        totals = dict(ran=int(report[1]), failures=0, errors=0, skipped=0)
        for line in text[report.end():].splitlines():
            if line.startswith(("OK", "FAILED")):
                for key, value in re.findall(r"(failures|errors|skipped)=(\d+)", line):
                    totals[key] = int(value)
        for key, value in totals.items():
            counts[name + "_" + key] = value
            counts["python_" + key] = counts.get("python_" + key, 0) + value


def _suite(run: Run, worktree: Location, steps: list[tuple[str, list[str]]],
           target_dir: Location | None, stop_on_failure: bool, lock: bool,
           lock_path: Location) -> ChoreResult:
    env = os.environ.copy()
    if target_dir is not None:
        env["CARGO_TARGET_DIR"] = os.fspath(target_dir)
    passed = total = 0
    for name, args in steps:
        if name == "scripts":
            for relative in ("build/bin/broadsword", "projects/forge"):
                path = Path(worktree) / relative
                found = path.exists() or (os.name == "nt" and path.with_suffix(".exe").is_file())
                line = f"{relative} {'present' if found else 'missing'}"
                run.lines.append(line)
                run.write(line)
        result = run.command(name, locked(args, lock, lock_path), worktree, env=env)
        _counts(run.counts, name, result.stdout)
        total += 1
        passed += int(result.returncode == 0)
        if result.returncode and stop_on_failure:
            break
    c = run.counts
    summary = f"{passed}/{total} checks passed"
    if "rust_passed" in c:
        summary += f" | Rust {c['rust_passed']} passed, {c['rust_failed']} failed, {c['rust_ignored']} ignored"
    if "python_ran" in c:
        summary += (f" | Python {c['python_ran']} ran, {c['python_failures']} failures, "
                    f"{c['python_errors']} errors, {c['python_skipped']} skipped")
    return run.finish(summary)


@header(_OUTPUT, covers=("cargo fmt", "python -I -B -m unittest discover"), **_PARAMS)
def check_suite(worktree: Location, *, target_dir: Location | None = None, stop_on_failure: bool = False,
                lock: bool = True, lock_path: Location = LOCK, log_dir: Location | None = None) -> ChoreResult:
    """Run fmt, Clippy, offline Rust tests and both isolated Python suites."""
    return _suite(Run("checks", log_dir), worktree, _steps(), target_dir, stop_on_failure, lock, lock_path)


@header(_OUTPUT + " Adds branch, upstream, changed paths and ahead/behind when tracked.",
        covers=("git status",), **_PARAMS)
def pre_push_report(worktree: Location, *, target_dir: Location | None = None, stop_on_failure: bool = False,
                    lock: bool = True, lock_path: Location = LOCK, log_dir: Location | None = None) -> ChoreResult:
    """Include local Git status with the same checks, without pushing."""
    run = Run("pre-push", log_dir)
    status = run.command("status", ["git", "status", "--porcelain=v2", "--branch"], worktree)
    if not status.returncode:
        lines = status.stdout.splitlines()
        run.counts["changed"] = sum(not line.startswith("#") for line in lines)
        run.lines.extend(line[9:] for line in lines if line.startswith(("# branch.head ", "# branch.upstream ")))
        match = re.search(r"(?m)^# branch.ab \+(\d+) -(\d+)", status.stdout)
        if match:
            run.counts.update(ahead=int(match[1]), behind=int(match[2]))
    elif stop_on_failure:
        return run.finish("Git status")
    return _suite(run, worktree, _steps(), target_dir, stop_on_failure, lock, lock_path)


if __name__ == "__main__":
    cli(check_suite, pre_push_report)
