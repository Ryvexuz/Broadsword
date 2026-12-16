"""Commit selected paths from HEAD, then publish and compare both upstream tips."""
from __future__ import annotations

from collections.abc import Sequence
import os
from pathlib import Path
import re
import tempfile

from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header


class _GitError(Exception):
    pass


@header("Number of path arguments and temporary_git_dir (0 or 1). First error, commit and verified tips in key_lines.",
        covers=("git add", "git commit", "git push", "git ls-remote", "git write-tree", "git commit-tree"),
        repo="Local checkout root.", paths="Git paths relative to the repo root, staged against HEAD.",
        message="Commit message.",
        branch="Local and remote branch name.", remote="Named Git remote.", log_dir=LOG_HELP)
def safe_commit_push(repo: Location, paths: Sequence[Location], message: str, branch: str, *,
                     remote: str = "origin", log_dir: Location | None = None) -> ChoreResult:
    """Commit through a private index and push normally. The checkout index stays untouched."""
    run = Run("publish", log_dir)
    run.counts.update(paths=len(paths), temporary_git_dir=0)
    root = Path(repo).resolve()
    ref = "refs/heads/" + branch
    env = os.environ.copy()

    def git(*args: str, stdin: str | None = None) -> str:
        p = run.command("git " + args[0], ["git", *args], root, env=env, separate=True, stdin=stdin)
        if p.returncode:
            raise _GitError(p.stderr + p.stdout)
        return p.stdout.strip()

    def commit(parent: str) -> str:
        git("read-tree", "HEAD")
        git("add", "--", *map(os.fspath, paths))
        tree = git("write-tree")
        tip = git("commit-tree", tree, "-p", parent, stdin=message + "\n")
        existing = git("for-each-ref", "--format=%(refname)", ref).splitlines()
        git("update-ref", ref, tip, parent if ref in existing else "0" * len(parent))
        return tip

    with tempfile.TemporaryDirectory() as tmp:
        env["GIT_INDEX_FILE"] = str(Path(tmp) / "index")
        try:
            parent = git("rev-parse", "HEAD")
            try:
                tip = commit(parent)
            except _GitError as exc:
                if not re.search(r"read-only|permission denied|access is denied|insufficient permission",
                                 str(exc), re.I):
                    raise
                # Keep permission diagnostics on disk. Retry the entire local
                # transaction in independent metadata with read-only alternates.
                run.failure = ""
                run.lines.clear()
                run.lines.append("temporary GIT_DIR, original HEAD unchanged")
                run.counts["temporary_git_dir"] = 1
                objects = git("rev-parse", "--path-format=absolute", "--git-path", "objects")
                url = git("remote", "get-url", "--push", "--", remote)
                identities = {role: git("var", "GIT_" + role + "_IDENT") for role in ("AUTHOR", "COMMITTER")}
                metadata = str(Path(tmp) / "publish.git")
                git("init", "--quiet", "--bare", "--initial-branch=" + branch, metadata)
                env.update(GIT_DIR=metadata, GIT_WORK_TREE=str(root), GIT_ALTERNATE_OBJECT_DIRECTORIES=objects,
                           GIT_INDEX_FILE=str(Path(tmp) / "retry-index"))
                for role, ident in identities.items():
                    name, _, email = ident.partition(" <")
                    env["GIT_" + role + "_NAME"] = name
                    env["GIT_" + role + "_EMAIL"] = email.partition(">")[0]
                git("remote", "add", "--", remote, url)
                git("update-ref", ref, parent)
                tip = commit(parent)

            run.lines.append("commit " + tip)
            git("push", "-u", "--", remote, ref + ":" + ref)
            remote_tip = git("ls-remote", "--heads", "--", remote, ref).partition("\t")[0]
            upstream = git("rev-parse", "--verify", "--end-of-options", branch + "@{u}")
            if remote_tip != tip or upstream != tip:
                run.fail("verify", f"remote={remote_tip} upstream={upstream} expected={tip}")
            else:
                run.lines.append("ls-remote and @{u} match")
            return run.finish(f"{remote}/{branch} {tip}")
        except _GitError:
            return run.finish(f"{remote}/{branch}")


if __name__ == "__main__":
    cli(safe_commit_push)
