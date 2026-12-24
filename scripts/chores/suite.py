"""Run local verification and optionally include the Git branch report."""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

from ._cargo_target import cargo_env, cargo_target, claim_target, log_target
from ._common import (COMPACT_EXIT, BadOption, ChoreResult, Location, LOCK, LOG_HELP, LOCK_HELP, PATH_HELP,
                      WAIT_HELP, Run, cli, diagnostic, done, header, locked, lock_wait_limit)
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


# ---- Light v2 (opt-in): changed-crate scope, compact output, lock modes heavy/none ----

SCOPES = ("workspace", "changed")
# "shared" (LOCK_SH for light fmt/lint/check) is Stage 11 and needs Lazlo's approval; it is not built.
LOCK_MODES = ("heavy", "none")
MAX_ERRORS = 10
# Changes that affect every crate: use workspace scope.
_WORKSPACE_FILES = ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "rust-toolchain")
EXIT_PASS, EXIT_FAIL, EXIT_RUNNING, EXIT_LOCK = 0, 1, 75, 125


def check_options(scope: str, lock_mode: str, max_errors: int) -> None:
    """Reject unknown light v2 values before any work starts."""
    if scope not in SCOPES:
        raise BadOption(f"scope must be one of {', '.join(SCOPES)}, got {scope!r}")
    if lock_mode == "shared":
        raise BadOption("lock_mode='shared' is not available: shared light locks are Stage 11 and need "
                        "Lazlo's approval. Use lock_mode='heavy' (default) or 'none'.")
    if lock_mode not in LOCK_MODES:
        raise BadOption(f"lock_mode must be one of {', '.join(LOCK_MODES)}, got {lock_mode!r}")
    if isinstance(max_errors, bool) or not isinstance(max_errors, int) or max_errors < 0:
        raise BadOption(f"max_errors must be an integer >= 0, got {max_errors!r}")


def _crate_manifests(worktree: Location) -> dict[str, dict[str, Any]]:
    """crates/<dir>/Cargo.toml parsed, by directory name. Unreadable manifests parse as {}."""
    import tomllib
    manifests = {}
    for manifest in sorted((Path(worktree) / "crates").glob("*/Cargo.toml")):
        try:
            manifests[manifest.parent.name] = tomllib.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            manifests[manifest.parent.name] = {}
    return manifests


def _changed_crates(worktree: Location, paths: list[str] | None) -> list[str] | None:
    """Cargo packages touched by paths, plus the crates that depend on them; None means workspace scope.

    Workspace scope (fail safe) for an unknown change set, the root Cargo.toml, Cargo.lock, .cargo/,
    the toolchain files, other paths light mode treats as Rust (native/manifest.toml, broadsword.toml),
    and paths under crates/ that do not belong to a crates/<name>/ with its own Cargo.toml.
    """
    if paths is None:
        return None
    manifests = _crate_manifests(worktree)
    touched: set[str] = set()
    for path in paths:
        if path in _WORKSPACE_FILES or path.startswith(".cargo/"):
            return None
        if path.startswith("crates/"):
            parts = path.split("/")
            if len(parts) < 3 or parts[1] not in manifests:
                return None
            touched.add(parts[1])
        elif path in _RUST_FILES or path.endswith("/Cargo.toml"):
            return None
    # Dependents by path dependency, transitively: a broadsword change pulls in broadsword-ui.
    users: dict[str, set[str]] = {}
    for directory, data in manifests.items():
        for table in ("dependencies", "dev-dependencies", "build-dependencies"):
            for spec in (data.get(table) or {}).values():
                if isinstance(spec, dict) and isinstance(spec.get("path"), str):
                    users.setdefault(Path(spec["path"]).name, set()).add(directory)
    pending = list(touched)
    while pending:
        for user in users.get(pending.pop(), ()):
            if user not in touched:
                touched.add(user)
                pending.append(user)
    names = set()
    for directory in touched:
        package = manifests[directory].get("package") or {}
        names.add(package.get("name") if isinstance(package.get("name"), str) else directory)
    return sorted(names)


def _scoped_steps(worktree: Location, paths: list[str], crates: list[str]) -> list[tuple[str, list[str]]]:
    """Light steps with fmt, Clippy, cargo check (not build) and Rust tests limited to crates.

    No touched crate: no Clippy, check or Rust tests (light mode selects none), fmt still runs.
    Python suite selection is light mode's, unchanged.
    """
    packages = [arg for crate in crates for arg in ("-p", crate)]
    if not packages:
        return _light_steps(worktree, paths)
    scoped = {
        "fmt": ("fmt", ["cargo", "fmt", "--check", *packages]),
        "clippy": ("clippy", ["cargo", "clippy", "--locked", "--all-targets", *packages, "--", "-D", "warnings"]),
        "build": ("check", ["cargo", "check", "--locked", "--offline", *packages]),
        "rust": ("rust", ["cargo", "test", "--locked", "--offline", *packages, "-j", "2"]),
    }
    return [scoped.get(name, (name, args)) for name, args in _light_steps(worktree, paths)]


_SHORT = re.compile(r"^(?P<file>[^\s:][^:]*?):(?P<line>\d+):(?:\d+:)? (?P<msg>(?:error|warning)(?:\[\w+\])?: .*)$")
_ERROR = re.compile(r"^error(?:\[\w+\])?: (?P<msg>.*)$")
_ARROW = re.compile(r"^\s*--> (?P<file>.+?):(?P<line>\d+)(?::\d+)?$")
_NOISE = re.compile(r"^(?:aborting due to|could not compile|test failed, to rerun|\d+ warnings? emitted|"
                    r"build failed|could not document)")
_TEST_FAILED = re.compile(r"^test (?P<name>\S+)(?: - .*)? \.\.\. FAILED$")
_PANIC = re.compile(r"^thread '(?P<name>[^']+)' panicked at (?P<file>[^\s:]+):(?P<line>\d+)(?::\d+)?:?(?P<rest>.*)$")
_DIFF = re.compile(r"^Diff in (?P<file>.+?)(?: at line |:)(?P<line>\d+)(?::\d+)?:?\s*$")
_UNITTEST = re.compile(r"^(?:FAIL|ERROR): \S.*$")


def error_lines(output: str) -> list[str]:
    """Compiler, rustfmt and test failures in output, as "file:line: message" or "FAILED <test>".

    Reads rustc short (--message-format=short) and human formats (error[...] followed by -->),
    Rust test "... FAILED" lines and panics, and unittest FAIL:/ERROR: headers. Order is the
    output's; duplicates are dropped.
    """
    found: list[str] = []
    lines = output.splitlines()
    for index, raw in enumerate(lines):
        line = raw.rstrip()
        text = line.strip()
        entry = ""
        if match := _SHORT.match(text):
            if match["msg"].startswith("error"):
                entry = f"{match['file']}:{match['line']}: {match['msg']}"
        elif match := _ERROR.match(line):
            message = match["msg"].strip()
            if _NOISE.match(message):
                continue
            label = line.split(":", 1)[0]
            where = ""
            for follow in lines[index + 1:index + 8]:
                if arrow := _ARROW.match(follow):
                    where = f"{arrow['file']}:{arrow['line']}: "
                    break
                if not follow.strip() or _ERROR.match(follow):
                    break
            entry = f"{where}{label}: {message}"
        elif match := _TEST_FAILED.match(text):
            entry = f"FAILED {match['name']}"
        elif match := _PANIC.match(text):
            detail = match["rest"].strip()
            if not detail and index + 1 < len(lines):
                detail = lines[index + 1].strip()
            entry = f"{match['file']}:{match['line']}: {match['name']} panicked" + (f": {detail}" if detail else "")
        elif match := _DIFF.match(text):
            entry = f"{match['file']}:{match['line']}: rustfmt would reformat"
        elif _UNITTEST.match(line):
            entry = line
        if entry and entry[:300] not in found:
            found.append(entry[:300])
    return found


def compact_report(kind: str, result: ChoreResult, run: Run, *, total: int, crates: str, lock_mode: str,
                   max_errors: int) -> tuple[list[str], int]:
    """Compact lines and CLI exit code for a light v2 (kind "LIGHT") or verify ("VERIFY") run.

    LIGHT: "LIGHT PASS|FAIL | <passed>/<total> steps | crates: <list|workspace> | <wall>s | lock <mode> wait <s>s"
    VERIFY: "VERIFY PASS|FAIL | steps <passed>/<total> | crates: ... | <wall>s | lock wait <s>s"
    Then, on failure, "failed: <steps>", up to max_errors error lines (and "+N more error lines in log"
    when cut), then "log: <path>". Exit 0 pass, 1 failed check, 125 lock give-up or lock setup error.
    """
    passed = sum(not code for _, code, _ in run.step_results)
    verdict = "PASS" if result["ok"] else "FAIL"
    wall, wait = f"{result['wall_s']:.0f}s", f"{run.lock_wait_s:.0f}s"
    if kind == "VERIFY":
        head = f"VERIFY {verdict} | steps {passed}/{total} | crates: {crates} | {wall} | lock wait {wait}"
    else:
        head = f"LIGHT {verdict} | {passed}/{total} steps | crates: {crates} | {wall} | lock {lock_mode} wait {wait}"
    lines = [head]
    if result["ok"]:
        code = EXIT_PASS
    else:
        code = EXIT_LOCK if run.lock_error else EXIT_FAIL
        failed = [name for name, status, _ in run.step_results if status] or [run.failure or "setup"]
        lines.append("failed: " + ", ".join(failed))
        errors: list[str] = []
        for name, status, output in run.step_results:
            if not status:
                continue
            found = error_lines(output)
            if not found:  # Nothing parseable (a lock give-up, a crash): the step's diagnostic line.
                keyed = [line for line in run.lines if line.startswith(name + ": ")]
                found = keyed[:1] or [f"{name}: {diagnostic(output) or f'exit {status}'}"]
            errors.extend(line for line in found if line not in errors)
        if not run.step_results and run.lines:
            errors.append(run.lines[0])  # Failed before any step, e.g. a bad BS_LOCK_WAIT_S.
        errors.extend(line for line in run.lines if line.startswith("resume: "))
        lines.extend(errors[:max_errors])
        if len(errors) > max_errors:
            lines.append(f"+{len(errors) - max_errors} more error lines in log")
    lines.append(f"log: {result['log_path']}")
    return lines, code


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
        run.lock_error = True  # A lock setup error: compact runs exit 125.
        return done(run, "0/0 checks run")
    output = cargo_target(worktree, override=target_dir)
    log_target(run, worktree, output)
    if any(args[0] == "cargo" for _, args in steps) and (refusal := claim_target(worktree, output)):
        run.fail("target folder", refusal)
        return done(run, "0/0 checks run")
    env = cargo_env(output)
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
        run.step_results.append((name, result.returncode, result.stdout))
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


_LIGHT_V2 = dict(
    compact=("Light mode only, opt-in: print a one-line PASS/FAIL summary plus the first max_errors error lines "
             "instead of JSON (\"LIGHT PASS|FAIL | <passed>/<total> steps | crates: <list|workspace> | <wall>s | "
             "lock <mode> wait <s>s\", then \"file:line: message\" or \"FAILED <test>\" lines, then "
             "\"log: <path>\"). The in-process result keeps the summary and puts these lines in key_lines. "
             "CLI exit 0 pass, 1 failed check, 125 lock give-up or lock setup error, 75 when detached. "
             "An opt-in convenience, not a gate."),
    max_errors="Compact mode: maximum error lines shown (default 10). The full output is always in log_path.",
    scope=("Light mode only: 'changed' scopes fmt, Clippy, cargo check (instead of cargo build) and Rust tests "
           "to the crates touched since base, plus the crates that depend on them; no touched crate skips "
           "Clippy, check and Rust tests. 'workspace' (default) keeps the current commands. Workspace-level "
           "changes (root Cargo.toml, Cargo.lock, .cargo/, toolchain files) and unknown changes use workspace "
           "scope."),
    lock_mode="Light mode only: 'heavy' (default) as today; 'none' skips the lock, like lock=False.",
)


def _checks(worktree: Location, *, light: bool, scope: str, base: str | None, target_dir: Location | None,
            stop_on_failure: bool, lock: bool, lock_path: Location, lock_wait_s: float | None,
            log_dir: Location | None, ignored: list[str] = (),
            name: str | None = None) -> tuple[ChoreResult, Run, int, str]:
    """Run the full suite or light mode (optionally crate-scoped). Returns the result, its Run,
    the number of selected steps and the crates label for compact output."""
    run = Run(name or ("checks-light" if light else "checks"), log_dir)
    if ignored:
        line = f"light v2 options ignored without light: {', '.join(ignored)}"
        run.lines.append(line)
        run.write(line)
    if not light:
        steps = _steps()
        return _suite(run, worktree, steps, target_dir, stop_on_failure, lock, lock_path, lock_wait_s), \
            run, len(steps), "workspace"
    paths, start = _changed(worktree, base)
    if paths is None:
        line = f"light: changed paths unknown ({start}), running every test suite"
        run.lines.append(line)
        run.write(line)
    else:
        run.counts["light_changed"] = len(paths)
    crates = _changed_crates(worktree, paths) if scope == "changed" else None
    if crates is None:
        steps, label = _light_steps(worktree, paths), "workspace"
    else:
        steps, label = _scoped_steps(worktree, paths, crates), ",".join(crates) or "none"
    if scope == "changed":
        line = f"light scope: {'crates ' + label if crates is not None else 'workspace'}"
        run.lines.append(line)
        run.write(line)
    selected = [args[args.index("-s") + 1] if "-s" in args else name for name, args in steps]
    line = f"light: {', '.join(selected)}" + (f" (base {start[:12] if re.fullmatch('[0-9a-f]{40}', start) else start})" if paths is not None else "")
    run.lines.append(line)
    run.write(line)
    result = _suite(run, worktree, steps, target_dir, stop_on_failure, lock, lock_path, lock_wait_s)
    return result, run, len(steps), label


@header(_OUTPUT + " Light mode adds light_changed and a key line naming the selected steps. Light v2 "
        "(opt-in: scope, compact, lock_mode) adds a \"light scope\" key line; compact replaces key_lines with "
        "the compact text and adds counts.exit_code.",
        covers=("cargo fmt", "cargo build", "cargo check", "python -I -B -m unittest discover", "git diff"),
        **_PARAMS,
        light=("Opt-in quick subset: fmt, Cargo clippy/build/test only when Rust paths changed, and only the "
               "Python test suites touched by paths changed since base (both sides of renames), plus untracked "
               "files. Unknown changes select every suite; unclassified paths select the full scripts suite. "
               "Not a gate; the default runs the full suite."),
        base="Light mode diff base. Defaults to the merge base with origin/main.", **_LIGHT_V2)
def check_suite(worktree: Location, *, target_dir: Location | None = None, stop_on_failure: bool = False,
                lock: bool = True, lock_path: Location = LOCK, log_dir: Location | None = None,
                light: bool = False, base: str | None = None, lock_wait_s: float | None = None,
                detach: bool = False, compact: bool = False, max_errors: int = MAX_ERRORS,
                scope: str = "workspace", lock_mode: str = "heavy") -> ChoreResult:
    """Run fmt, Clippy, offline Rust tests and both isolated Python suites, or a light subset."""
    check_options(scope, lock_mode, max_errors)
    v2 = dict(compact=compact, max_errors=max_errors, scope=scope, lock_mode=lock_mode)
    changed = {key: value for key, value in v2.items()
               if value != dict(compact=False, max_errors=MAX_ERRORS, scope="workspace", lock_mode="heavy")[key]}
    if detach:
        options = dict(target_dir=target_dir, stop_on_failure=stop_on_failure, lock=lock, lock_path=lock_path,
                       log_dir=log_dir, light=light, base=base, lock_wait_s=lock_wait_s)
        options.update(changed)  # Only non-default v2 flags, so existing detached argv stay the same.
        result = _detach("chk", "check_suite", worktree, options)
        if light and compact and result["ok"]:
            result["counts"][COMPACT_EXIT] = EXIT_RUNNING
        return result
    if not light:
        ignored = [f"{key}={value!r}" if not isinstance(value, bool) else key for key, value in changed.items()]
        return _checks(worktree, light=False, scope="workspace", base=base, target_dir=target_dir,
                       stop_on_failure=stop_on_failure, lock=lock, lock_path=lock_path, lock_wait_s=lock_wait_s,
                       log_dir=log_dir, ignored=ignored)[0]
    result, run, total, label = _checks(
        worktree, light=True, scope=scope, base=base, target_dir=target_dir, stop_on_failure=stop_on_failure,
        lock=lock and lock_mode != "none", lock_path=lock_path, lock_wait_s=lock_wait_s, log_dir=log_dir)
    if not compact:
        return result
    mode = "heavy" if lock and lock_mode != "none" else "none"
    lines, code = compact_report("LIGHT", result, run, total=total, crates=label, lock_mode=mode,
                                 max_errors=max_errors)
    for line in lines:
        run.write(line)
    return ChoreResult(ok=result["ok"], summary=result["summary"], counts={**result["counts"], COMPACT_EXIT: code},
                       key_lines=lines, wall_s=result["wall_s"], log_path=result["log_path"])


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
