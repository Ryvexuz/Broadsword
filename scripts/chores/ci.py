"""Inspect a GitHub Actions run without watching or polling."""
from __future__ import annotations

from collections.abc import Sequence
import json
import re

from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header


def _error(text: str) -> str:
    lines = re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines()
    for pattern in (r"panicked at", r"(?:^|Z )(?:error\b|FAIL:|fatal:|##\[error\])", r"\berror[:\[]"):
        for line in lines:
            if re.search(pattern, line, re.I):
                return line.strip()[:360]
    return ""


@header("Jobs, failed jobs, first failed job and step, first panic or error, run URL. "
        "Failed runs use gh's --exit-status. Pending runs set pending=1 and return immediately.",
        covers=("gh run list", "gh run view"),
        repo="Local checkout for gh.", branch="Branch to query, defaults to the current branch.",
        run_id="Explicit run ID instead of branch lookup.", gh="GitHub CLI argv prefix. Put last on CLI.",
        log_dir=LOG_HELP)
def ci_status(repo: Location, branch: str | None = None, *, run_id: int | None = None,
              gh: Sequence[str] = ("gh",), log_dir: Location | None = None) -> ChoreResult:
    """Report the latest run for a branch or one run by ID, saving failed logs."""
    run = Run("ci", log_dir)
    cmd = [gh] if isinstance(gh, str) else list(gh)
    try:
        if run_id is None:
            if branch is None:
                current = run.command("branch", ["git", "branch", "--show-current"], repo)
                if current.returncode:
                    return run.finish("CI lookup")
                branch = current.stdout.strip()
            listing = run.command("run list", [*cmd, "run", "list", "-b", branch, "--limit", "1",
                                  "--json", "databaseId,status,conclusion,url,headSha"], repo, separate=True)
            if listing.returncode:
                return run.finish(f"CI {branch}")
            runs = json.loads(listing.stdout)
            if not runs:
                run.counts["runs"] = 0
                return run.finish(f"No runs for {branch}")
            run_id = runs[0]["databaseId"]

        view = [*cmd, "run", "view", str(run_id)]
        info = run.command("run view", [*view, "--json", "jobs,status,conclusion,url"], repo, separate=True)
        if info.returncode:
            return run.finish(f"CI {run_id}")
        data = json.loads(info.stdout)
        jobs = data["jobs"]
        failed = [j for j in jobs if j.get("conclusion") in ("failure", "timed_out")]
        pending = not data.get("conclusion") and data.get("status") != "completed"
        run.counts.update(jobs=len(jobs), failed_jobs=len(failed), pending=int(pending))
        state = data.get("conclusion") or data.get("status") or "unknown"
        if failed or state in ("failure", "timed_out", "cancelled"):
            label = "workflow"
            if failed:
                job = failed[0]
                step = next((s["name"] for s in job.get("steps", []) if s["conclusion"] == "failure"), "")
                label = f"{job['name']} / {step}" if step else job["name"]
            logs = run.command("failed log", [*view, "--log-failed"], repo)
            # gh ignores --exit-status in both JSON and log modes.
            status = run.command(label, [*view, "--exit-status"], repo)
            error = _error(logs.stdout)
            if status.returncode and run.failure == label and error:
                run.lines[0] = f"{label}: {error}"
            else:
                run.lines.insert(0, label + (f": {error}" if error else ""))
        if data.get("url"):
            run.lines.append(data["url"])
        return run.finish(f"CI {run_id} {state} | {len(failed)}/{len(jobs)} jobs failed")
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        run.fail("gh output", str(exc))
        return run.finish("CI lookup")


if __name__ == "__main__":
    cli(ci_status)
