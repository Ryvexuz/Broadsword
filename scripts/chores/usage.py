"""Extract agent accounting from saved runs, without replaying commands."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
import json
import os
import time
from pathlib import Path
from typing import Any

from ._accounting import record
from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header
from ._ledger import ARCHIVE, DEFAULT_TARGET, append_rows, job_row, receipt_key, source_hash

_SESSIONS = "Optional local Codex sessions directory to recover cache and output from plain logs by session ID."
_TARGET = f"Append-only JSONL destination. Defaults to BS_USAGE_LOG or {DEFAULT_TARGET}. Feed link in feed/."
_TOKENS = ("Input includes cache hits. Codex uses the last cumulative turn.completed input. "
           "Claude adds cache creation and reads to input. cached uses Codex cached_input_tokens, "
           "Claude cache_read_input_tokens or agy cache_read_tokens. agy adds cache reads to input "
           "and maps thinking_tokens to reasoning. Output already includes reasoning. "
           "Cache writes use Claude cache_creation_input_tokens or Codex cache_write_input_tokens. "
           "Unknown fields are null. Plain Codex totals exclude cache hits unless a matching session is supplied.")


@header("Provider fields, total_tokens, duration_ms and wall_ms when known. Cost in key_lines and JSON log. "
        + _TOKENS, path="One Claude/agy JSON or Codex JSONL/text log.", sessions=_SESSIONS, log_dir=LOG_HELP)
def usage_log(path: Location, *, sessions: Location | None = None, log_dir: Location | None = None) -> ChoreResult:
    """Read one agent run. wall_s times the parser, wall_ms times the agent."""
    run = Run("usage", log_dir)
    try:
        data = record(Path(path), sessions=Path(sessions) if sessions else None)
        if not data:
            raise ValueError("no recorded token usage")
        run.write(json.dumps(data))
        run.counts = data["counts"]
        if data["total_cost_usd"] is not None:
            run.lines.append(f"total_cost_usd={data['total_cost_usd']}")
        label = "uncached tokens" if "uncached_total_tokens" in run.counts else "tokens"
        return run.finish(f"{data['provider']} | {run.counts['total_tokens']:,} {label}")
    except (OSError, ValueError, TypeError) as exc:
        run.fail("usage", str(exc))
        return run.finish(Path(path).name)


def _records(run: Run, root: Path, paths: Iterable[Path],
             sessions: Location | None) -> Iterator[tuple[Path, dict[str, Any]]]:
    if not root.is_dir():
        run.fail("scan", f"no directory {root}")
        return
    # Review packets can embed a previous job's response under another name.
    # Prefer launch evidence, then shallower paths, even for sibling packets.
    candidates = (p for p in paths if p.suffix.lower() in {".json", ".jsonl", ".log", ".txt", ".out"}
                  and p.is_file())
    def priority(path: Path) -> tuple[bool, bool, int, Path]:
        return (not path.with_suffix(".exit").is_file(), not path.with_suffix(".start").is_file(),
                len(path.parts), path)

    originals: set[str] = set()
    for path in sorted(candidates, key=priority):
        name = path.relative_to(root).as_posix()
        try:
            data = record(path, sessions=Path(sessions) if sessions else None)
            if not data:
                continue
            digest = source_hash(path)
            key = receipt_key(path, digest)
            if key in originals:
                continue
            originals.add(key)
            data["log_sha256"] = digest
        except (OSError, ValueError, TypeError) as exc:
            run.write(json.dumps(dict(path=name, error=str(exc))))
            run.failure = "scan"
            if not run.lines:
                run.lines.append(f"{name}: {exc}")
            continue
        yield path, data


@header("Runs and total_tokens (all input plus output). Unresolved plain Codex totals appear separately "
        "as uncached_total_tokens. Read log_path as JSONL for each run's path, counts, timing and USD.",
        review_dir="Root to search recursively for .json, .jsonl, .log, .txt and .out runs.",
        sessions=_SESSIONS, log_dir=LOG_HELP)
def usage_scan(review_dir: Location, *, sessions: Location | None = None,
               log_dir: Location | None = None) -> ChoreResult:
    """Index recorded agent runs under review, including interrupted runs with usage."""
    run = Run("usage-scan", log_dir)
    root = Path(review_dir)
    totals = Counter(runs=0, total_tokens=0)
    for path, data in _records(run, root, root.rglob("*"), sessions):
        run.write(json.dumps(dict(path=path.relative_to(root).as_posix(), **data)))
        c = data["counts"]
        totals["runs"] += 1
        if "uncached_total_tokens" in c:
            totals["uncached_total_tokens"] += c["uncached_total_tokens"]
        else:
            totals["total_tokens"] += c["total_tokens"]
    run.counts = dict(totals)
    return run.finish(f"{totals['runs']} runs | breakdown in JSONL")


def ledger_path(target: Location | None) -> Path:
    return Path(target if target is not None else os.getenv("BS_USAGE_LOG") or DEFAULT_TARGET).expanduser()


def _append(run: Run, target: Location | None, rows: list[dict[str, Any]],
            *, explicit_job: str | None = None) -> None:
    path = ledger_path(target)
    written = append_rows(path, rows, explicit_job=explicit_job)
    run.counts.update(appended=written, skipped=len(rows) - written)
    run.lines.append(str(path))
    for row in rows:
        run.write(json.dumps(row))


LIVE_TARGET = "Usage JSONL. Defaults to BS_USAGE_LOG or " + DEFAULT_TARGET + "."


def append_live(run: Run, target: Location | None, chore_type: str, command: str, code: int,
                wall_s: float, *, agent: str = "", model: str = "", result: str | None = None,
                cost: float | None = None, git_sha: str | None = None,
                counts: dict[str, int] | None = None, **metrics: Any) -> None:
    """Use the archive schema without parsing arbitrary command output as agent usage."""
    data = dict(counts=counts or {}, finish=time.time(), total_cost_usd=cost)
    row = job_row(run.path, data, job_id=os.getenv("BS_JOB_ID") or run.path.stem,
                  agent=agent or os.getenv("BS_JOB_AGENT", ""), model=model or os.getenv("BS_JOB_MODEL", ""),
                  chore_type=chore_type, commands=[command], git_sha=git_sha,
                  result=result or ("fail" if code else "pass"))
    row.update(exit_code=code, wall_s=round(wall_s, 6), **metrics)
    try:
        append_rows(ledger_path(target), [row])
    except (OSError, ValueError) as exc:
        run.fail("usage log", str(exc))


@header("Appended and skipped rows. Key lines give the ledger path. " + _TOKENS,
        job_id="Agent job identifier.", agent="Agent name.", model="Model used.", chore_type="Job category.",
        files="Output files in preference order. Uses the first with usage. With only a result or exit "
        "code, logs the first file with null counters.",
        start_file="Start epoch file. Defaults to the .start sibling.", exit_file="Exit code and finish mtime. "
        "Defaults to the .exit sibling.", result="Override the verdict or exit-derived pass/fail.",
        git_sha="Tip revision if known.", commands="Short command descriptions. Defaults to provider command.",
        wait_s="Seconds waiting for a lock.", hold_s="Seconds holding the lock.", peak_rss_mb="Peak RSS in MB.",
        backfilled="Historical job. Skip a previously logged receipt. Different live jobs may share a log.",
        target=_TARGET, sessions=_SESSIONS,
        log_dir=LOG_HELP)
def log_job(*, job_id: str, agent: str, model: str, chore_type: str, files: Sequence[Location],
            start_file: Location | None = None, exit_file: Location | None = None,
            result: str | None = None, git_sha: str | None = None, commands: Sequence[str] = (),
            wait_s: float | None = None, hold_s: float | None = None, peak_rss_mb: float | None = None,
            backfilled: bool = False, target: Location | None = None,
            sessions: Location | None = None, log_dir: Location | None = None) -> ChoreResult:
    """Append a finished job to the usage ledger. ok describes logging, independent of the job verdict."""
    run = Run("log-job", log_dir)
    try:
        start = Path(start_file) if start_file else None
        end = Path(exit_file) if exit_file else None
        for file in files:
            path = Path(file)
            data = record(path, start, end, Path(sessions) if sessions else None)
            if data:
                break
        else:
            if not files:
                raise ValueError("no job files")
            path = Path(files[0])
            if not result and not (end or path.with_suffix(".exit")).is_file():
                raise ValueError("no recorded usage, result or exit code")
            data = record(path, start, end, finished=True)
            if data is None:
                raise ValueError("no job record")
        row = job_row(path, data, job_id=job_id, agent=agent, model=model, chore_type=chore_type,
                      commands=commands, exit_file=exit_file, result=result, git_sha=git_sha, wait_s=wait_s,
                      hold_s=hold_s, peak_rss_mb=peak_rss_mb, backfilled=backfilled)
        _append(run, target, [row], explicit_job=job_id)
        return run.finish(f"{job_id} | {row['result']} | {run.counts['appended']} appended")
    except (OSError, ValueError, TypeError) as exc:
        run.fail("log job", str(exc))
        return run.finish(job_id)


@header("Appended and skipped rows. Key lines give the ledger path. Same token definitions as log_job.",
        review_dir="Archive containing team-wave* and chores-wave1.", target=_TARGET,
        sessions=_SESSIONS, log_dir=LOG_HELP)
def backfill(review_dir: Location, *, target: Location | None = None,
             sessions: Location | None = None, log_dir: Location | None = None) -> ChoreResult:
    """Append team jobs, CH1 and OP-C1 once by path or SHA-256. Anonymous token summaries use path identity."""
    run = Run("backfill", log_dir)
    root = Path(review_dir)
    paths = list(root.glob("team-wave*/**/*"))
    paths.extend(root / "chores-wave1" / name for name in ("CH1.log", "OP-C1.json"))
    records = list(_records(run, root, paths, sessions))
    names = Counter(p.stem for p, _ in records)
    rows = []
    try:
        for path, data in records:
            job = path.stem if names[path.stem] == 1 else path.relative_to(root).with_suffix("").as_posix()
            agent, model, _ = ARCHIVE[data["provider"]]
            kind = "review" if agent == "opus" else "implementation"
            rows.append(job_row(path, data, job_id=job, agent=agent, model=data["model"] or model,
                                chore_type=kind, backfilled=True))
        _append(run, target, rows)
    except (OSError, ValueError, TypeError) as exc:
        run.fail("backfill", str(exc))
    return run.finish(f"{len(records)} jobs | {run.counts.get('appended', 0)} appended")


if __name__ == "__main__":
    cli(usage_log, usage_scan, log_job, backfill)
