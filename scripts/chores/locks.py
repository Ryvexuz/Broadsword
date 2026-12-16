"""Summarize observed lock contention."""
from __future__ import annotations

from collections import defaultdict
import math
from statistics import median

from ._common import ChoreResult, LOG_HELP, Location, Run, cli, header
from .usage import LIVE_TARGET
from ._reports import REVIEW, ledger, report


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
        jobs = defaultdict(list)
        types = defaultdict(list)
        all_pairs = []
        for row in ledger(run, target):
            if row.get("wait_s") is None or row.get("hold_s") is None:
                continue
            pair = (float(row["wait_s"]), float(row["hold_s"]))
            jobs[row["job_id"]].append(pair)
            types[row["chore_type"]].append(pair)
            all_pairs.append(pair)
        top = sorted(jobs, key=lambda j: (-sum(h for _, h in jobs[j]), j))[:10]
        lines = ["# Heavy build lock", "", "Measured holds only. P90 uses nearest rank.",
                 "Set BS_JOB_ID to group commands by job. Otherwise each wrapper log counts separately.", ""]
        if all_pairs:
            lines += _table("Overall", {"All": all_pairs})
        lines += _table("Top 10 holders by job", {j: jobs[j] for j in top})
        lines += _table("By chore type", dict(sorted(types.items())))
        run.counts.update(holds=len(all_pairs), jobs=len(jobs), types=len(types))
        report(run, output, lines)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        run.fail("lock stats", str(exc))
    return run.finish(f"{run.counts.get('holds', 0)} measured holds")


if __name__ == "__main__":
    cli(lock_stats)
