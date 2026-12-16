"""Report remote fast-forward readiness without updating the local main checkout."""
from __future__ import annotations

from collections.abc import Sequence
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import textwrap
import tomllib

from ._common import ChoreResult, Location, LOCK, LOG_HELP, PATH_HELP, Run, cli, header, locked
from .ci import ci_status
from .suite import check_suite


def _checkout_env() -> dict[str, str]:
    # A caller can have a private Git directory/index for the topic checkout.
    return {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}


def _overlap(run: Run, root: Path, changed: set[str], main_checkout: Location | None) -> None:
    if main_checkout is None:
        listing = run.command("worktrees", ["git", "worktree", "list", "--porcelain", "-z"], root)
        if listing.returncode:
            return
        for entry in listing.stdout.split("\0\0"):
            fields = entry.split("\0")
            if "branch refs/heads/main" in fields:
                main_checkout = fields[0].removeprefix("worktree ")
                break
    if main_checkout is None:
        run.lines.append("main not checked out, dirty overlap unavailable")
        return
    status = run.command("main status", ["git", "--no-optional-locks", "status", "--porcelain=v1", "-z",
                          "--no-renames", "--untracked-files=all"], main_checkout, env=_checkout_env())
    if not status.returncode:
        dirty = {p[3:] for p in status.stdout.split("\0") if p}
        overlap = sorted(dirty & changed)
        run.counts.update(dirty=len(dirty), overlapping_files=len(overlap))
        run.lines.append((f"main dirty {len(dirty)}, overlap {len(overlap)} " + ", ".join(overlap[:4])).rstrip())
        run.write("overlap\n" + "\n".join(overlap))


def _forge_file(run: Run, forge: Path, sha: str, path: str) -> str | None:
    # --batch distinguishes a missing path from an empty blob without treating
    # a file absent at one revision as a Git command failure.
    obj = run.command("Forge mirror", ["git", "cat-file", "--batch=%(objecttype)"], forge,
                      env=_checkout_env(), separate=True, stdin=f"{sha}:{path}\n")
    kind, _, content = obj.stdout.partition("\n")
    if obj.returncode or kind != "blob":
        return None
    return content.removesuffix("\n").replace("\r\n", "\n")


def _mirrors(run: Run, root: Path, tip: str) -> None:
    forge = root / "projects/forge"
    if not (forge / ".git").exists():
        run.lines.append("projects/forge unavailable, pin and mirror comparison unavailable")
        return
    workflow = run.command("workflow", ["git", "show", f"{tip}:.github/workflows/ci.yml"], root)
    match = re.search(r"repository:\s*\S+/forge\s+ref:\s*['\"]?([0-9a-f]{40})", workflow.stdout, re.I)
    pin = match[1].lower() if match else None
    env = _checkout_env()
    remote = run.command("Forge main", ["git", "ls-remote", "origin", "refs/heads/main"], forge,
                         env=env, separate=True)
    main = remote.stdout.split()[0] if remote.stdout else None
    run.lines.append(f"Forge pin {pin or 'unknown'}, origin/main {main or 'unavailable'}")
    if pin and main:
        run.counts["pin_match"] = int(pin == main)
        run.lines[-1] += " (match)" if pin == main else " (different)"

    # A pinned checkout may lack newer commits. Fetch only missing objects,
    # leaving the checkout, its tracking refs and FETCH_HEAD alone.
    revisions = {"pin": pin, "main": main}
    commits = {sha for sha in revisions.values() if sha}
    if commits:
        objects = run.command("Forge commits", ["git", "cat-file", "--batch-check=%(objectname)"], forge,
                              env=env, separate=True, stdin="\n".join(sorted(commits)) + "\n")
        missing = commits.difference(objects.stdout.splitlines())
        if missing:
            run.command("Forge fetch", ["git", "fetch", "--no-tags", "--no-write-fetch-head", "--refmap=",
                        "origin", *sorted(missing)], forge, env=env)

    for path in ("scripts/native_deps.py", "native/manifest.toml"):
        source = run.command(path, ["git", "show", f"{tip}:{path}"], root, separate=True)
        if source.returncode:
            continue
        expected = source.stdout.replace("\r\n", "\n")
        mirrors = {sha: _forge_file(run, forge, sha, path) for sha in commits}
        for label, sha in revisions.items():
            if not sha:
                continue
            actual = mirrors[sha]
            state = "unavailable at" if actual is None else "matches" if actual == expected else "differs from"
            run.lines.append(f"{path} {state} Forge {label}")
            key = f"{label}_mirrors_matched"
            run.counts[key] = run.counts.get(key, 0) + int(actual == expected)

        # Keep the original local diagnostic independent of both revision counts.
        local = forge / path
        try:
            same = local.is_file() and local.read_text(encoding="utf-8", errors="replace") == expected
        except OSError as exc:
            run.lines.append(f"Forge local checkout unavailable for {path}: {exc}")
            continue
        run.counts["mirrors_matched"] = run.counts.get("mirrors_matched", 0) + int(same)
    run.lines.append(f"Forge local checkout matches {run.counts.get('mirrors_matched', 0)}/2 files")


def _include(run: Run, label: str, result: ChoreResult) -> None:
    run.write(f"[{label}] {result['summary']}\n{Path(result['log_path']).read_text(encoding='utf-8', errors='replace')}")
    run.lines.append(f"{label} · {result['summary']}")
    if not result["ok"]:
        detail = next(iter(result["key_lines"]), result["summary"])
        run.fail(label, detail)
        if run.failure != label:
            run.lines.append(detail)


def _crates(root: Path, changed: set[str]) -> list[str]:
    names = set()
    for path in changed:
        for parent in (root / path).parents:
            manifest = parent / "Cargo.toml"
            if manifest.is_file():
                name = tomllib.loads(manifest.read_text(encoding="utf-8")).get("package", {}).get("name")
                if name:
                    names.add(name)
                    break
            if parent == root:
                break
    return sorted(names)


def _ratchet(root: Path) -> str:
    # Reuse the actual Forge job so the warning ceilings cannot drift.
    workflow = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    job = workflow.partition("\n  clippy-ratchet:")[2]
    script = re.search(r"(?ms)^ +@'\n(.*?)^ +'@ \| python -I -", job)
    if not script:
        raise ValueError("could not locate Forge's Python ratchet in ci.yml")
    return textwrap.dedent(script[1])


def _prepush(run: Run, repo: str, root: Path, changed: set[str], lock_path: Location) -> None:
    def check(label: str, args: list[str], stdin: str | None = None) -> None:
        result = run.command(label, locked(args, True, lock_path), root, stdin=stdin,
                             env=dict(os.environ, CARGO_BUILD_JOBS="4"))
        run.counts["checks_failed" if result.returncode else "checks_passed"] += 1

    if repo == "root":
        check("build", ["cargo", "build", "--locked", "-p", "broadsword", "-j", "4"])
        result = check_suite(root, lock_path=lock_path, log_dir=run.path.parent)
        _include(run, "root suite", result)
        counts = re.search(r"(\d+)/(\d+) checks passed", result["summary"])
        if counts:
            run.counts["checks_passed"] += int(counts[1])
            run.counts["checks_failed"] += int(counts[2]) - int(counts[1])
        return
    check("workspace", ["cargo", "check", "--locked", "--workspace", "--exclude", "desktop-studio", "--all-targets"])
    check("studio", ["cargo", "check", "--locked", "-p", "desktop-studio", "--lib", "--bins"])
    check("ratchet", [sys.executable, "-I", "-"], _ratchet(root))
    for name in _crates(root, changed):
        check(f"test {name}", ["cargo", "test", "--locked", "-p", name, "-j", "2"])
        check(f"clippy {name}", ["cargo", "clippy", "--locked", "-p", name, "--all-targets"])


def _run_id(run: Run, root: Path, gh: Sequence[str], tip: str, branch: str | None = None) -> int | None:
    # A newly pushed commit may not yet have a run. Do not attribute an older run to it.
    selector = ["-b", branch] if branch else []
    listing = run.command("commit CI", [*gh, "run", "list", *selector, "--workflow", "ci.yml",
                          "--commit", tip, "--limit", "1",
                          "--json", "databaseId,headSha"], root, separate=True)
    if listing.returncode:
        run.lines.append(f"CI lookup failed for {tip}")
        return None
    runs = json.loads(listing.stdout)
    if runs and runs[0].get("headSha") == tip:
        return int(runs[0]["databaseId"])
    run.lines.append(f"{branch or 'detached'} · no CI run for {tip}")
    return None


def _report_ci(run: Run, root: Path, gh: Sequence[str], scope: str, label: str,
               tip: str, branch: str | None) -> None:
    run_id = _run_id(run, root, gh, tip, branch)
    run.counts[f"{scope}_ci_missing"] = int(run_id is None)
    run.counts[f"{scope}_ci_pending"] = 0
    if run_id is None:
        return
    result = ci_status(root, run_id=run_id, gh=gh, log_dir=run.path.parent)
    run.counts[f"{scope}_ci_run_id"] = run_id
    run.counts[f"{scope}_ci_pending"] = result["counts"].get("pending", 0)
    run.counts["ci_failed"] += int(not result["ok"])
    _include(run, label, result)


def _publish(run: Run, root: Path, remote: str, tip: str, gh: Sequence[str]) -> None:
    ref = "refs/heads/main"
    push = run.command("push", ["git", "push", "--", remote, f"{tip}:{ref}"], root)
    if push.returncode:
        return
    verify = run.command("verify", ["git", "ls-remote", "--", remote, ref], root, separate=True)
    if verify.stdout.split() != [tip, ref]:
        run.fail("verify", f"expected {tip}, got {verify.stdout.strip()}")
        return
    run.counts["pushed"] = 1
    run.lines.append(f"verified {remote}/main {tip}")
    run_id = _run_id(run, root, gh, tip, "main")
    if run_id is not None:
        run.counts["run_id"] = run_id
        run.lines.append(f"main run {run_id}")


@header("Counts ahead/behind, overlapping_files when main is checked out, checks_passed/failed, "
        "main_ci_pending/missing and branch_ci_pending/missing, CI run IDs, ci_failed, "
        "pin_mirrors_matched, main_mirrors_matched and local mirrors_matched, "
        "verified pushes and post-push run ID when available. "
        "Key lines report CI for each commit, overlap, Forge pin and native mirrors.",
        covers=("git fetch", "git rev-parse", "git merge-base", "git rev-list", "git diff", "git push",
                "git ls-remote", "git worktree list", "git status", "git --no-optional-locks status",
                "git show", "git cat-file", "gh run list", "gh run view"),
        repo="root or forge.", worktree="Topic checkout for the selected repository.",
        head="Commit to compare and optionally publish. Checks run on the supplied worktree.",
        remote="Named Git remote.", push="Request a plain fast-forward push to main.",
        prepush="Run the selected repository's local checks.", main_checkout="Override main worktree discovery.",
        gh="GitHub CLI executable or argv prefix. Put last on CLI.", lock_path=PATH_HELP, log_dir=LOG_HELP)
def merge_main(repo: str, worktree: Location, head: str = "HEAD", remote: str = "origin", *,
               push: bool = False, prepush: bool = True, main_checkout: Location | None = None,
               gh: Sequence[str] = ("gh",), lock_path: Location = LOCK,
               log_dir: Location | None = None) -> ChoreResult:
    """Compare a topic with remote main, report CI and optionally fast-forward the remote."""
    run = Run("merge", log_dir)
    root = Path(worktree).expanduser().absolute()
    run.counts.update(checks_passed=0, checks_failed=0, pushed=0, ci_failed=0)
    if repo not in ("root", "forge"):
        run.fail("repo", "expected root or forge")
        return run.finish("merge")
    gh = [gh] if isinstance(gh, str) else gh
    try:
        if run.command("fetch", ["git", "fetch", "--", remote], root).returncode:
            return run.finish("merge")
        revisions = run.command("resolve", ["git", "rev-parse", "--revs-only", "--end-of-options",
                                f"refs/remotes/{remote}/main^{{commit}}", f"{head}^{{commit}}"], root)
        if revisions.returncode or len(revisions.stdout.split()) != 2:
            run.fail("resolve", f"cannot resolve {remote}/main and {head}")
            return run.finish("merge")
        main, tip = revisions.stdout.split()
        argv = ["git", "merge-base", "--is-ancestor", main, tip]
        ancestor = subprocess.run(argv, cwd=root, capture_output=True, text=True)
        run.write(f"{argv} exit {ancestor.returncode}\n{ancestor.stdout}{ancestor.stderr}")
        if ancestor.returncode not in (0, 1):
            run.fail("merge-base", ancestor.stderr)
            return run.finish("merge")
        distance = run.command("distance", ["git", "rev-list", "--left-right", "--count", f"{main}...{tip}"], root)
        behind, ahead = map(int, distance.stdout.split())
        run.counts.update(ahead=ahead, behind=behind)
        ff = ancestor.returncode == 0
        summary = f"{'ff' if ff else 'non-ff, rebase needed'} | {ahead} ahead, {behind} behind"
        diff = run.command("diff", ["git", "diff", "--name-only", "-z", main, tip, "--"], root)
        changed = set(diff.stdout.split("\0")) - {""}
        _overlap(run, root, changed, main_checkout)
        branch = run.command("branch", ["git", "rev-parse", "--verify", "--abbrev-ref", "--end-of-options", head], root)
        name = branch.stdout.strip().removeprefix(remote + "/")
        _report_ci(run, root, gh, "main", f"{remote}/main", main, "main")
        topic = name if name and name != "HEAD" else None
        _report_ci(run, root, gh, "branch", topic or tip[:12], tip, topic)
        if repo == "root":
            _mirrors(run, root, tip)
        if prepush:
            checkout = run.command("checked commit", ["git", "rev-parse", "HEAD"], root)
            if checkout.stdout.strip() != tip:
                run.lines.append(f"checks run on checkout {checkout.stdout.strip()}, requested tip {tip}")
            _prepush(run, repo, root, changed, lock_path)
        if push and ff:
            _publish(run, root, remote, tip, gh)
            summary += " | push verified" if run.counts["pushed"] else " | push unverified"
        else:
            summary += " | push skipped (non-ff)" if push else " | dry run"
        return run.finish(summary)
    except (OSError, KeyError, IndexError, TypeError, ValueError) as exc:
        run.fail("merge", str(exc))
        return run.finish("merge")


if __name__ == "__main__":
    cli(merge_main)
