"""Run local verification and optionally include the Git branch report."""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

from ._cargo_target import cargo_target, log_target
from ._common import (ChoreResult, Location, LOCK, LOG_HELP, LOCK_HELP, PATH_HELP, WAIT_HELP, Run, cli, done,
                      header, locked, lock_wait_limit)
from ._jobs import DETACH_HELP, launch

_PARAMS = dict(worktree="Broadsword checkout.", target_dir="Override CARGO_TARGET_DIR.",
               stop_on_failure="Return after the first failed check.", lock=LOCK_HELP,
               lock_path=PATH_HELP, log_dir=LOG_HELP, lock_wait_s=WAIT_HELP, detach=DETACH_HELP)
_OUTPUT = ("Rust passed/failed/ignored, Python ran/failures/errors/skipped (combined and per suite). "
           "Key lines show the first failure and both layout probes. The log ends with \"[done] <summary>\". "
           "A lock give-up adds a wait_for resume line. With detach, returns at once: summary "
           "\"DETACHED | handle chk-xxxx | log <path>\" (pre-xxxx for pre_push_report), CLI exit 0.")


def _detach(prefix: str, name: str, worktree: Location, options: dict[str, Any]) -> ChoreResult:
    """Rerun this chore's CLI in a detached process with the same arguments (see _jobs.launch)."""
    args = [name, str(worktree)]
    for key, value in options.items():
        flag = "--" + key.replace("_", "-")
        if isinstance(value, bool):
            args.append(flag if value else "--no-" + flag[2:])
        elif value is not None:
            args += [flag, str(value)]
    return launch(prefix, "scripts.chores.suite", args, logs=options.get("log_dir"),
                  lock_path=options["lock_path"] if options.get("lock") else None)


def _steps() -> list[tuple[str, list[str]]]:
    return [
        ("fmt", ["cargo", "fmt", "--check"]),
        ("clippy", ["cargo", "clippy", "--locked", "--all-targets", "--", "-D", "warnings"]),
        ("rust", ["cargo", "test", "--locked", "--offline", "-p", "broadsword", "-j", "2"]),
        *((name, _unittest(name)) for name in ("scripts", "clients")),
    ]


_RUST_ROOTS = ("crates/", ".cargo/")
_RUST_FILES = ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "rust-toolchain",
               "native/manifest.toml", "broadsword.toml")
# The clients tests read broadsword.toml and the coder prompt template.
_CLIENTS = ("clients/", "templates/", "broadsword.toml")
# Markdown that no test reads: prose under these roots, minus the docs the scripts tests check.
_DOC_ROOTS = ("docs/", "evidence/", "review/")
_TESTED_DOCS = ("docs/nodes/", "docs/stage7/", "docs/MOVING.md")


def _rust_source(path: str) -> bool:
    """Rust source the scripts tests never read (they read manifests, lock files and build.rs)."""
    return path.startswith("crates/") and path.endswith(".rs") and not path.endswith("/build.rs")


def _doc_only(path: str) -> bool:
    return path.endswith(".md") and path.startswith(_DOC_ROOTS) and not path.startswith(_TESTED_DOCS)


def _scripts_package(worktree: Location, path: str) -> str:
    """The scripts/<pkg> whose own test*.py files cover path, or "" for the whole scripts suite."""
    parts = path.split("/")
    if len(parts) < 3:
        return ""
    package = Path(worktree) / "scripts" / parts[1]
    if (package / "__init__.py").is_file() and any(package.glob("test*.py")):
        return parts[1]
    return ""


def _unittest(start: str, top: str | None = None) -> list[str]:
    return [sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", start, *(["-t", top] if top else [])]


def _changed(worktree: Location, base: str | None) -> tuple[list[str] | None, str]:
    """Paths changed since base (default: merge base with origin/main), including untracked files."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=worktree, capture_output=True, text=True, check=True).stdout
    try:
        start = base or git("merge-base", "origin/main", "HEAD").strip()
        paths = git("diff", "--name-only", "--no-renames", "-z", start, "--").split("\0")
        paths += git("ls-files", "--others", "--exclude-standard", "-z").split("\0")
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        return None, (detail.strip().splitlines() or ["git failed"])[-1][:200]
    return sorted({path for path in paths if path}), start


_HEAVY_STEPS = frozenset({"clippy", "build", "rust"})
_HEAVY_CARGO = frozenset({"build", "check", "clippy", "test", "bench", "doc", "run"})


def _step_needs_lock(name: str, args: list[str]) -> bool:
    """Take the heavy lock only on Cargo build/clippy/test steps, not fmt or Python unittests."""
    if name in _HEAVY_STEPS:
        return True
    return len(args) >= 2 and Path(args[0]).name in ("cargo", "cargo.exe") and args[1] in _HEAVY_CARGO


def _light_steps(worktree: Location, paths: list[str] | None) -> list[tuple[str, list[str]]]:
    """Format check, Cargo clippy/build/test only when Rust changed, and touched Python suites.

    Fail safe: unknown changes (paths is None) select every suite (including
    Clippy and cargo build), and any path that is not Rust source, clients code
    or prose no test reads (Markdown under docs/, evidence/ or review/, minus
    the tested docs) selects the full scripts suite. Scripts changes confined
    to one package with its own test*.py files run that package's tests alone,
    unless another path needs the full suite.
    """
    full = _steps()
    build = ("build", ["cargo", "build", "--locked", "--offline", "-p", "broadsword", "-j", "2"])
    if paths is None:
        return [*full[:2], build, *full[2:]]
    rust = any(path.startswith(_RUST_ROOTS) or path in _RUST_FILES or path.endswith("/Cargo.toml")
               for path in paths)
    steps = [*full[:2], build, full[2]] if rust else [full[0]]
    # "" stands for the full scripts suite.
    packages = {_scripts_package(worktree, path) if path.startswith("scripts/") else ""
                for path in paths
                if not (_rust_source(path) or path.startswith("clients/") or _doc_only(path))}
    if len(packages) == 1 and "" not in packages:
        steps.append(("scripts", _unittest("scripts/" + packages.pop(), "scripts")))
    elif packages:
        steps.append(full[3])
    if any(path.startswith(_CLIENTS) for path in paths):
        steps.append(full[4])
    return steps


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
           lock_path: Location, lock_wait_s: float | None = None) -> ChoreResult:
    try:
        lock_wait_limit(lock_wait_s)  # Report a bad BS_LOCK_WAIT_S once, before any step.
    except ValueError as exc:
        run.fail("lock wait", str(exc))
        return done(run, "0/0 checks run")
    env = os.environ.copy()
    output = cargo_target(worktree, override=target_dir)
    log_target(run, worktree, output)
    if output is not None:
        env["CARGO_TARGET_DIR"] = output
    passed = total = 0
    for name, args in steps:
        if name == "scripts":
            for relative in ("build/bin/broadsword", "projects/forge"):
                path = Path(worktree) / relative
                found = path.exists() or (os.name == "nt" and path.with_suffix(".exe").is_file())
                line = f"{relative} {'present' if found else 'missing'}"
                run.lines.append(line)
                run.write(line)
        step_lock = lock and _step_needs_lock(name, args)
        result = run.command(name, locked(args, step_lock, lock_path, lock_wait_s), worktree, env=env)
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
    return done(run, summary)


@header(_OUTPUT + " Light mode adds light_changed and a key line naming the selected steps.",
        covers=("cargo fmt", "cargo build", "python -I -B -m unittest discover", "git diff"), **_PARAMS,
        light=("Opt-in quick subset: fmt, Cargo clippy/build/test only when Rust paths changed, and only the "
               "Python test suites touched by paths changed since base (both sides of renames), plus untracked "
               "files. Unknown changes select every suite; unclassified paths select the full scripts suite. "
               "Not a gate; the default runs the full suite."),
        base="Light mode diff base. Defaults to the merge base with origin/main.")
def check_suite(worktree: Location, *, target_dir: Location | None = None, stop_on_failure: bool = False,
                lock: bool = True, lock_path: Location = LOCK, log_dir: Location | None = None,
                light: bool = False, base: str | None = None, lock_wait_s: float | None = None,
                detach: bool = False) -> ChoreResult:
    """Run fmt, Clippy, offline Rust tests and both isolated Python suites, or a light subset."""
    if detach:
        return _detach("chk", "check_suite", worktree, dict(
            target_dir=target_dir, stop_on_failure=stop_on_failure, lock=lock, lock_path=lock_path,
            log_dir=log_dir, light=light, base=base, lock_wait_s=lock_wait_s))
    run = Run("checks-light" if light else "checks", log_dir)
    if not light:
        return _suite(run, worktree, _steps(), target_dir, stop_on_failure, lock, lock_path, lock_wait_s)
    paths, start = _changed(worktree, base)
    if paths is None:
        line = f"light: changed paths unknown ({start}), running every test suite"
        run.lines.append(line)
        run.write(line)
    else:
        run.counts["light_changed"] = len(paths)
    steps = _light_steps(worktree, paths)
    selected = [args[args.index("-s") + 1] if "-s" in args else name for name, args in steps]
    line = f"light: {', '.join(selected)}" + (f" (base {start[:12] if re.fullmatch('[0-9a-f]{40}', start) else start})" if paths is not None else "")
    run.lines.append(line)
    run.write(line)
    return _suite(run, worktree, steps, target_dir, stop_on_failure, lock, lock_path, lock_wait_s)


@header(_OUTPUT + " Adds branch, upstream, changed paths and ahead/behind when tracked.",
        covers=("git status",), **_PARAMS)
def pre_push_report(worktree: Location, *, target_dir: Location | None = None, stop_on_failure: bool = False,
                    lock: bool = True, lock_path: Location = LOCK, log_dir: Location | None = None,
                    lock_wait_s: float | None = None, detach: bool = False) -> ChoreResult:
    """Include local Git status with the same checks, without pushing."""
    if detach:
        return _detach("pre", "pre_push_report", worktree, dict(
            target_dir=target_dir, stop_on_failure=stop_on_failure, lock=lock, lock_path=lock_path,
            log_dir=log_dir, lock_wait_s=lock_wait_s))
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
        return done(run, "Git status")
    return _suite(run, worktree, _steps(), target_dir, stop_on_failure, lock, lock_path, lock_wait_s)


if __name__ == "__main__":
    cli(check_suite, pre_push_report)
