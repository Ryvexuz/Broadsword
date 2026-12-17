"""Summarize observed lock contention."""
from __future__ import annotations

import math
from statistics import median

from ._common import ChoreResult, LOG_HELP, Location, Run, cli, header
from .usage import LIVE_TARGET
from ._reports import REVIEW, Folded, ledger, report


def _table(title: str, groups: dict[str, list[tuple[float, float]]]) -> list[str]:
    lines = [f"## {title}", "", "| Name | Holds | Total hold (s) | Median wait (s) | P90 wait (s) |",
             "|---|---:|---:|---:|---:|"]
    for name, pairs in groups.items():
        waits = sorted(w for w, _ in pairs)
        p90 = waits[math.ceil(.9 * len(waits)) - 1]
        total = sum(h for _, h in pairs)
        lines.append(f"| {name} | {len(pairs)} | {total:.3f} | {median(waits):.3f} | {p90:.3f} |")
    return lines + [""]


@header("Counts measured holds, distinct job IDs and chore types. Key lines give the Markdown path.",
        target="Read " + LIVE_TARGET, output="Markdown destination.", log_dir=LOG_HELP)
def lock_stats(*, target: Location | None = None, output: Location = REVIEW + "/feed/lock-stats.md",
               log_dir: Location | None = None) -> ChoreResult:
    """Report the ten jobs holding the lock longest and wait times by chore."""
    run = Run("lock-stats", log_dir)
    try:
        jobs, types, agents = Folded(), Folded(), Folded()
        all_pairs = []
        for row in ledger(run, target):
            if row.get("wait_s") is None or row.get("hold_s") is None:
                continue
            pair = (float(row["wait_s"]), float(row["hold_s"]))
            jobs.add(row["job_id"], pair)
            types.add(row["chore_type"], pair)
            agents.add(row.get("agent") or "unknown", pair)
            all_pairs.append(pair)
        top = sorted(jobs, key=lambda j: (-sum(h for _, h in jobs[j]), j))[:10]
        lines = ["# Heavy build lock", "", "Measured holds only. P90 uses nearest rank. "
                 "Job IDs, chore types and agents group without regard to case.",
                 "Set BS_JOB_ID to group commands by job. Otherwise bs-cargo and bs-lock use the calling "
                 "agent's session or the worktree branch, and failing that each wrapper log counts separately.", ""]
        if all_pairs:
            lines += _table("Overall", {"All": all_pairs})
        lines += _table("Top 10 holders by job", {jobs.names[j]: jobs[j] for j in top})
        lines += _table("By chore type", {types.names[k]: types[k] for k in sorted(types)})
        lines += _table("By agent", {agents.names[k]: agents[k] for k in sorted(agents)})
        run.counts.update(holds=len(all_pairs), jobs=len(jobs), types=len(types))
        report(run, output, lines)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        run.fail("lock stats", str(exc))
    return run.finish(f"{run.counts.get('holds', 0)} measured holds")


if __name__ == "__main__":
    cli(lock_stats)
