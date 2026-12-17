"""Per-member token and behaviour breakdown of agy (Neon) jobs, read-only (MS0g).

Each agy job in the usage ledger is mapped to its lead conversation and read with
_transcript.agy_members, the same walk log_job uses for transcript_tokens: the lead's
``<agy_dir>/<conversation_id>/.system_generated/logs/transcript_full.jsonl`` plus every swarm
member it added, each in its own conversation directory.
"""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
from typing import Any

from ._common import ChoreResult, LOG_HELP, Location, Run, cli, header
from ._reports import REVIEW, fold, ledger, report
from ._transcript import AGY_DIR, _UUID, _dir, agy_members
from .scores import _agent_job, _bounds, _deduplicate, _legacy, _stamp, _within
from .usage import LIVE_TARGET


def _agy(row: dict[str, Any]) -> bool:
    """An agent job run by agy: agent neon, a Gemini model, or a row carrying transcript_tokens."""
    return _agent_job(row) and (fold(row.get("agent")) == "neon" or fold(row.get("model")).startswith("gemini")
                                or isinstance(row.get("transcript_tokens"), dict))


def _conversation(row: dict[str, Any]) -> tuple[str | None, str]:
    """The lead conversation id and where it came from: conversation_id, session_id (log_job writes
    agy's conversation_id there), else the conversation_id in the agy JSON output at log_path."""
    for key in ("conversation_id", "session_id"):
        value = row.get(key)
        if isinstance(value, str) and _UUID.fullmatch(value):
            return value, key
    path = row.get("log_path")
    if isinstance(path, str) and path:
        try:
            with Path(path).expanduser().open(encoding="utf-8", errors="replace") as src:
                data = json.load(src)
        except (OSError, ValueError):
            data = None
        value = data.get("conversation_id") if isinstance(data, dict) else None
        if isinstance(value, str) and _UUID.fullmatch(value):
            return value, "log_path"
    return None, "—"


def _n(value: int) -> str:
    return format(value, ",")


def _ledger_check(row: dict[str, Any], totals: dict[str, int]) -> str:
    whole = row.get("transcript_tokens")
    if not isinstance(whole, dict):
        return "— (no transcript_tokens)"
    same = (whole.get("input") == totals["uncached"] + totals["cached"] and whole.get("cached") == totals["cached"]
            and whole.get("output") == totals["output"])
    return "yes" if same else "no (transcript changed since logging)"


_NOTE = ("One row per agy (Neon) agent job in the usage ledger: rows with agent neon, a Gemini model or "
         "transcript_tokens. Each job is mapped to its lead conversation by the row's conversation_id, then "
         "session_id (log_job stores agy's conversation_id there), then the conversation_id in the agy JSON "
         "output at log_path (legacy logger rows). Its transcripts are read as log_job reads them for "
         "transcript_tokens: the lead's .system_generated/logs/transcript_full.jsonl under the agy brain "
         "directory, plus each swarm member the lead added (a GENERIC step with status added names the "
         "member's conversation), each in its own conversation directory. Kind is swarm when the lead added at "
         "least one member whose transcript was found, else single; Members counts the lead. Uncached input "
         "is the planner steps' input_tokens, cached input their cache_read_tokens and output their "
         "output_tokens (agy reports no cache writes); model calls count PLANNER_RESPONSE steps; empty wait "
         "yields are planner steps with no tool call followed by a system message (a wake-up), as in "
         "_behavior.py. Lead share is the lead's uncached + cached + output over the job's. Ledger check "
         "compares the job totals with the row's transcript_tokens (input is uncached plus cached). "
         "The ledger and transcripts are only read.")


@header("Counts agy_jobs, swarm_jobs, single_jobs, members (conversations read, leads included), missing "
        "(agy jobs with no lead transcript) and legacy_logger rows among agy_jobs. Key lines give the report.",
        target="Read " + LIVE_TARGET,
        output="Markdown destination.",
        since="Window start (ISO date or timestamp, naive means UTC); rows finished at or after it.",
        until="Window end, exclusive. Same format as since.",
        agy_dir="agy brain directory, defaults to BS_AGY_BRAIN or " + AGY_DIR + ".",
        log_dir=LOG_HELP)
def swarm_breakdown(*, target: Location | None = None, output: Location = REVIEW + "/feed/swarm-breakdown.md",
                    since: str | None = None, until: str | None = None, agy_dir: Location | None = None,
                    log_dir: Location | None = None) -> ChoreResult:
    """Break agy (Neon) jobs down by swarm member: swarm or single, member count, and per member uncached
    input, cached input, output, model calls and empty wait yields, lead first."""
    run = Run("swarm_breakdown", log_dir)
    try:
        start, end = _bounds(since, until, None)
        brain = _dir(agy_dir, "BS_AGY_BRAIN", AGY_DIR)
        jobs = [r for r in _deduplicate(ledger(run, target)) if _agy(r) and _within(r, start, end)]
        jobs.sort(key=lambda r: _stamp(r["ts"]))  # _within parsed every ts
        counts = dict(agy_jobs=len(jobs), swarm_jobs=0, single_jobs=0, members=0, missing=0,
                      legacy_logger=sum(map(_legacy, jobs)))
        span = (f"{datetime.isoformat(start) if start else 'start of ledger'} to "
                f"{datetime.isoformat(end) if end else 'now'}")
        lines = ["# agy swarm breakdown", "", f"Agy jobs finished from {span}, end exclusive.", "", _NOTE, "",
                 "## Jobs", "",
                 "| Job | Finished | Chore | Kind | Members | Conversation (source) | Uncached input "
                 "| Cached input | Output | Model calls | Empty wait yields | Lead share | Ledger check |",
                 "|---|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|"]
        detail = ["", "## Members", "",
                  "Lead first, then members in the order they were added. A swarm's job total follows its "
                  "members.", "",
                  "| Job | Kind | Members | Member | Conversation | Uncached input | Cached input | Output "
                  "| Model calls | Empty wait yields |",
                  "|---|---|---:|---|---|---:|---:|---:|---:|---:|"]
        for row in jobs:
            job = str(row.get("job_id") or "—") + (" (legacy logger)" if _legacy(row) else "")
            head = [job, str(row.get("ts") or "—"), str(row.get("chore_type") or "—")]
            cid, source = _conversation(row)
            members = agy_members(cid, brain) if cid else None
            if not members:
                counts["missing"] += 1
                where = f"{cid} ({source})" if cid else "not found"
                lines.append("| " + " | ".join(head + ["unknown (no transcript)", "—", where] + ["—"] * 6
                                               + ["—"]) + " |")
                continue
            kind = "swarm" if len(members) > 1 else "single"
            counts[f"{kind}_jobs"] += 1
            counts["members"] += len(members)
            totals = {key: sum(m["tokens"][key] for m in members) for key in ("uncached", "cached", "output")}
            calls = sum(m["model_calls"] for m in members)
            yields = sum(m["conv"].counts["empty_wait_yields"] for m in members)
            whole = sum(totals.values())
            lead = sum(members[0]["tokens"].values())
            share = f"{lead / whole:.1%}" if whole else "—"
            lines.append("| " + " | ".join(head + [kind, str(len(members)), f"{cid} ({source})"]
                                           + [_n(totals[k]) for k in ("uncached", "cached", "output")]
                                           + [_n(calls), _n(yields), share, _ledger_check(row, totals)]) + " |")
            for member in members:
                tokens = member["tokens"]
                detail.append("| " + " | ".join([job, kind, str(len(members)), member["name"],
                                                 member["conversation_id"]]
                                                + [_n(tokens[k]) for k in ("uncached", "cached", "output")]
                                                + [_n(member["model_calls"]),
                                                   _n(member["conv"].counts["empty_wait_yields"])]) + " |")
            if kind == "swarm":
                detail.append("| " + " | ".join([job, kind, str(len(members)), "**job total**", "—"]
                                                + [_n(totals[k]) for k in ("uncached", "cached", "output")]
                                                + [_n(calls), _n(yields)]) + " |")
        if not jobs:
            lines.append("| — | — | — | — | — | — | — | — | — | — | — | — | — |")
        run.counts.update(counts)
        report(run, output, lines + detail)
    except (OSError, TypeError, ValueError) as exc:
        run.fail("swarm_breakdown", str(exc))
    c = run.counts
    return run.finish(f"{c.get('agy_jobs', 0)} agy jobs | {c.get('swarm_jobs', 0)} swarm | "
                      f"{c.get('single_jobs', 0)} single | {c.get('missing', 0)} without transcript")


if __name__ == "__main__":
    cli(swarm_breakdown)
