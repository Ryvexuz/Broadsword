"""Compare observed job outcomes around each tool's first commit."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from statistics import median
from typing import Any

from ._common import ChoreResult, LOG_HELP, Location, Run, cli, header
from .usage import LIVE_TARGET
from ._reports import REVIEW, ledger, report


def _stamp(text: str) -> datetime:
    stamp = datetime.fromisoformat(text)
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def _module(kind: str) -> str:
    from . import api

    name = kind.replace("-", "_")
    if name in {"cargo_test", "cargo_clippy", "cargo_build", "cargo_check"}:
        return "cargo"
    fn = getattr(api, name, None)
    return fn.__module__.split(".")[-1] if callable(fn) else name


def _landing(run: Run, repo: Location, kind: str, overrides: dict[str, str]) -> str | None:
    if kind in overrides:
        return overrides[kind]
    path = "scripts/chores/" + _module(kind) + ".py"
    result = run.command("landing", ["git", "--literal-pathspecs", "log", "--diff-filter=A",
                                     "--format=%cI", "--", path], repo, separate=True)
    dates = result.stdout.splitlines()
    return dates[-1] if dates else None


def _deduplicate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Older backfills could count a review packet's embedded verdict again.
    # Only discard a nested copy verified against an ancestor's archived bytes.
    originals = set()
    unique = []
    for row in sorted(rows, key=lambda r: len(Path(r.get("log_path") or "").parts)):
        if row.get("backfilled") and row.get("log_path"):
            path = Path(row["log_path"])
            try:
                with path.open("rb") as f:
                    digest = hashlib.file_digest(f, "sha256").digest()
            except OSError:
                pass
            else:
                if any((base, digest) in originals for base in path.parent.parents):
                    continue
                originals.add((path.parent, digest))
        unique.append(row)
    return unique


def _stats(kind: str, landed: str | None, period: str, rows: list[dict[str, Any]]) -> str:
    wall = [r["wall_s"] for r in rows if r.get("wall_s") is not None]
    tokens = []
    outcomes = []
    for row in rows:
        usage = row.get("tokens") or {}
        if usage.get("input") is not None and usage.get("output") is not None:
            tokens.append(usage["input"] + usage["output"])
        verdict = (row.get("result") or "").lower()
        if row.get("exit_code"):
            outcomes.append(False)
        elif verdict in {"pass", "success", "ok", "fail", "failed", "error", "changes", "blocked"}:
            outcomes.append(verdict in {"pass", "success", "ok"})
        elif not verdict and row.get("exit_code") == 0:
            outcomes.append(True)
    seconds = f"{median(wall):,.3f}" if wall else "—"
    total = f"{median(tokens):,}" if tokens else "—"
    rate = f"{sum(outcomes)/len(outcomes):.1%}" if outcomes else "—"
    return f"| {kind} | {landed or '—'} | {period} | {len(rows)} | {seconds} | {total} | {rate} |"


@header("Counts included runs, chore types, known landing dates and archived duplicates. Key lines give the report.",
        target="Read " + LIVE_TARGET, repo="Broadsword checkout for git log.",
        landed="Override chore types with ISO dates or timestamps in a JSON object or JSON file.",
        output="Markdown destination.", log_dir=LOG_HELP)
def scoreboard(*, target: Location | None = None, repo: Location = ".",
               landed: dict[str, str] | Location | None = None, output: Location = REVIEW + "/feed/scoreboard.md",
               log_dir: Location | None = None) -> ChoreResult:
    """Report runs, median seconds and tokens, and success rates before and after each module landed."""
    run = Run("scoreboard", log_dir)
    try:
        if landed is not None and not isinstance(landed, dict):
            text = str(landed)
            if not text.lstrip().startswith("{"):
                text = Path(landed).expanduser().read_text(encoding="utf-8")
            landed = json.loads(text)
            if not isinstance(landed, dict):
                raise ValueError("expected a chore-to-date map")
        raw = ledger(run, target)
        rows = _deduplicate(raw)
        groups = defaultdict(list)
        for row in rows:
            groups[row.get("chore_type") or "unknown"].append(row)
        duplicates = len(raw) - len(rows)
        run.counts.update(runs=len(rows), types=len(groups), landed=0, duplicates=duplicates)
        lines = ["# Chore scoreboard", "",
                 "After includes the first module commit or supplied landing timestamp. Naive dates use UTC. "
                 "Unsplit means no known landing date. Each row in the ledger counts as a run, including phases.",
                 "Tokens are input plus output. Medians omit missing measurements. Success counts pass, success or ok "
                 "with no failing exit. CHANGES and BLOCKED count as unsuccessful. Unknown outcomes are omitted.",
                 f"Excluded {duplicates} byte-identical nested backfill copies. The ledger is unchanged.", "",
                 "| Chore | Landed | Period | Runs | Median wall (s) | Median tokens | Success |",
                 "|---|---|---|---:|---:|---:|---:|"]
        for kind, jobs in sorted(groups.items()):
            date = _landing(run, repo, kind, landed or {})
            if not date:
                lines.append(_stats(kind, None, "Unsplit", jobs))
                continue
            run.counts["landed"] += 1
            cutoff = _stamp(date)
            before, after = [], []
            for row in jobs:
                (before if _stamp(row["ts"]) < cutoff else after).append(row)
            lines.append(_stats(kind, date, "Before", before))
            lines.append(_stats(kind, date, "After", after))
        report(run, output, lines)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        run.fail("scoreboard", str(exc))
    return run.finish(f"{run.counts.get('runs', 0)} runs | {run.counts.get('types', 0)} chore types")


if __name__ == "__main__":
    cli(scoreboard)
