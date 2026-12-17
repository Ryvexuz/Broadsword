"""Per-job accounting records for the PPM pilot, reusing _accounting.py helpers."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
import json
import os
from pathlib import Path
from typing import Any

from ._accounting import record as read_provider_record
from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header

SCHEMA_VERSION = "1.0.0"

_INT_COUNTER_FIELDS = (
    "uncached_input_tokens",
    "cached_input_tokens",
    "output_tokens",
)


def _opt_nonneg_int(value: Any, field: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative int or None, got {value!r}")
    return value


def _opt_nonneg_float(value: Any, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"{field} must be a non-negative number or None, got {value!r}")
    return float(value)


def _opt_bool(value: Any, field: str) -> bool | None:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a bool or None, got {value!r}")
    return value


def _split_input_tokens(all_input: int | None, cached: int | None) -> tuple[int | None, int | None]:
    """Return (uncached_input_tokens, cached_input_tokens); unavailable stays None, never 0."""
    if all_input is None or cached is None:
        return None, cached
    if all_input < cached:
        return None, cached
    return all_input - cached, cached


def _first_nonempty(*values: Any) -> str | None:
    for val in values:
        if val is None or isinstance(val, bool):
            continue
        text = str(val).strip()
        if text:
            return text
    return None


def _opt_str(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def make_pilot_record(
    *,
    task: str,
    run: str,
    attempt: int | None = None,
    model: str | None = None,
    uncached_input_tokens: int | None = None,
    cached_input_tokens: int | None = None,
    output_tokens: int | None = None,
    retries: int | None = None,
    wall_s: float | None = None,
    diagnosis_correct: bool | None = None,
    provider: str | None = None,
    source_path: str | None = None,
    ts: str | None = None,
) -> dict[str, Any]:
    """Build one normalized per-job pilot accounting record. Unavailable fields remain None."""
    if not isinstance(task, str) or not task.strip():
        raise ValueError("task must be a non-empty string")
    if not isinstance(run, str) or not run.strip():
        raise ValueError("run must be a non-empty string")
    att = _opt_nonneg_int(attempt, "attempt")
    if att is not None and att < 1:
        raise ValueError(f"attempt must be >= 1 when provided, got {att!r}")
    ret = _opt_nonneg_int(retries, "retries")
    if ret is None and att is not None:
        ret = att - 1
    model_val = _opt_str(model)
    src_val = _opt_str(source_path)
    ts_val = _opt_str(ts)
    attempt_ambiguous = att is None and ts_val is None and src_val is None
    return {
        "schema_version": SCHEMA_VERSION,
        "task": task.strip(),
        "run": run.strip(),
        "attempt": att,
        "attempt_ambiguous": attempt_ambiguous,
        "model": model_val,
        "uncached_input_tokens": _opt_nonneg_int(uncached_input_tokens, "uncached_input_tokens"),
        "cached_input_tokens": _opt_nonneg_int(cached_input_tokens, "cached_input_tokens"),
        "output_tokens": _opt_nonneg_int(output_tokens, "output_tokens"),
        "retries": ret,
        "wall_s": _opt_nonneg_float(wall_s, "wall_s"),
        "diagnosis_correct": _opt_bool(diagnosis_correct, "diagnosis_correct"),
        "provider": provider,
        "source_path": src_val,
        "ts": ts_val,
    }


def pilot_record_from_log(
    path: Location,
    *,
    task: str,
    run: str,
    attempt: int | None = 1,
    model: str | None = None,
    retries: int | None = None,
    diagnosis_correct: bool | None = None,
    start_file: Location | None = None,
    exit_file: Location | None = None,
    sessions: Location | None = None,
) -> dict[str, Any]:
    """Extract a pilot accounting record from a Claude/Codex/agy output log via _accounting.record."""
    log_path = Path(path)
    data = read_provider_record(
        log_path,
        start=Path(start_file) if start_file else None,
        end=Path(exit_file) if exit_file else None,
        sessions=Path(sessions) if sessions else None,
        finished=True,
    )
    if data is None:
        data = {"provider": None, "counts": {}, "model": None}
    counts = data.get("counts") or {}
    all_input = counts.get("all_input_tokens")
    cached = counts.get(
        "cached_input_tokens",
        counts.get("cache_read_input_tokens", counts.get("cache_read_tokens")),
    )
    uncached, cached = _split_input_tokens(all_input, cached)
    output_tokens = counts.get("output_tokens")
    wall_ms = counts.get("wall_ms")
    wall_s = round(wall_ms / 1000.0, 6) if isinstance(wall_ms, (int, float)) else None
    resolved_model = model or data.get("model")
    return make_pilot_record(
        task=task,
        run=run,
        attempt=attempt,
        model=resolved_model,
        uncached_input_tokens=uncached,
        cached_input_tokens=cached,
        output_tokens=output_tokens,
        retries=retries,
        wall_s=wall_s,
        diagnosis_correct=diagnosis_correct,
        provider=data.get("provider"),
        source_path=str(log_path),
    )


def pilot_record_from_usage_row(
    row: Mapping[str, Any],
    *,
    task: str | None = None,
    run: str | None = None,
    attempt: int | None = None,
    retries: int | None = None,
    diagnosis_correct: bool | None = None,
) -> dict[str, Any]:
    """Convert an existing review/usage-log.jsonl row into a pilot accounting record."""
    resolved_task = _first_nonempty(task, row.get("task"), row.get("job_id"))
    if resolved_task is None:
        raise ValueError("task must be a non-empty string (missing task and job_id in usage row)")
    resolved_run = _first_nonempty(run, row.get("run"), row.get("git_sha"), row.get("job_id"))
    if resolved_run is None:
        raise ValueError("run must be a non-empty string (missing run, git_sha, and job_id in usage row)")
    resolved_attempt = attempt if attempt is not None else row.get("attempt")
    tokens = row.get("tokens") if isinstance(row.get("tokens"), Mapping) else {}
    all_input = tokens.get("input") if isinstance(tokens.get("input"), int) and not isinstance(tokens.get("input"), bool) else None
    cached = tokens.get("cached") if isinstance(tokens.get("cached"), int) and not isinstance(tokens.get("cached"), bool) else None
    output_tokens = tokens.get("output") if isinstance(tokens.get("output"), int) and not isinstance(tokens.get("output"), bool) else None
    uncached, cached = _split_input_tokens(all_input, cached)
    wall_s = row.get("wall_s")
    if isinstance(wall_s, bool) or not isinstance(wall_s, (int, float)):
        wall_s = None
    return make_pilot_record(
        task=resolved_task,
        run=resolved_run,
        attempt=resolved_attempt,
        model=row.get("model"),
        uncached_input_tokens=uncached,
        cached_input_tokens=cached,
        output_tokens=output_tokens,
        retries=retries if retries is not None else row.get("retries"),
        wall_s=wall_s,
        diagnosis_correct=diagnosis_correct if diagnosis_correct is not None else row.get("diagnosis_correct"),
        provider=row.get("agent") or row.get("provider"),
        source_path=row.get("log_path") or row.get("source_path"),
        ts=row.get("ts") if isinstance(row.get("ts"), str) else None,
    )


def _is_attempt_ambiguous(rec: Mapping[str, Any]) -> bool:
    if rec.get("attempt") is not None:
        return False
    ts = _opt_str(rec.get("ts"))
    src = _opt_str(rec.get("source_path")) or _opt_str(rec.get("log_path"))
    return ts is None and src is None


def dedupe_key(rec: Mapping[str, Any]) -> tuple[Any, ...]:
    """Canonical deduplication key.

    - When `attempt` is present, key by `(task, run, attempt)`.
    - When `attempt` is missing and `ts` or `source_path` is present, key by
      `(task, run, ts, source_path)` so distinct reruns at the same `(task, run)`
      are never merged away while exact row replays still deduplicate.
    - When `attempt`, `ts`, and `source_path` are all missing (`attempt_ambiguous=True`),
      key by the full exact record payload (task, run, model, counters, retries,
      wall_s, diagnosis_correct, provider) so exact replays deduplicate without
      inflating counts. Note: exact-replay deduplication can merge distinct ambiguous
      runs whose recorded fields are all identical (e.g. usage rows where every metric
      is `None`), while still flagging them as `attempt_ambiguous=True`.
    """
    att = rec.get("attempt")
    if att is not None:
        return ("attempt", str(rec["task"]), str(rec["run"]), att)
    ts = _opt_str(rec.get("ts"))
    src = _opt_str(rec.get("source_path")) or _opt_str(rec.get("log_path"))
    if ts is not None or src is not None:
        return ("ts_src", str(rec["task"]), str(rec["run"]), ts, src)
    wall = rec.get("wall_s")
    wall_norm = (
        float(wall)
        if isinstance(wall, (int, float)) and not isinstance(wall, bool)
        else wall
    )
    diag = rec.get("diagnosis_correct")
    diag_norm = diag if isinstance(diag, bool) or diag is None else None
    return (
        "ambiguous_exact",
        str(rec["task"]),
        str(rec["run"]),
        _opt_str(rec.get("model")),
        rec.get("uncached_input_tokens"),
        rec.get("cached_input_tokens"),
        rec.get("output_tokens"),
        rec.get("retries"),
        wall_norm,
        diag_norm,
        (_opt_str(rec.get("provider")) or "").casefold() or None,  # "Astra" and "astra" are one agent
    )


def dedupe_records(records: Iterable[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Deduplicate pilot records and exact replays without merging away distinct reruns."""
    seen: set[tuple[Any, ...]] = set()
    unique: list[dict[str, Any]] = []
    skipped = 0
    for rec in records:
        key = dedupe_key(rec)
        if key in seen:
            skipped += 1
            continue
        seen.add(key)
        item = dict(rec)
        if "attempt_ambiguous" not in item:
            item["attempt_ambiguous"] = _is_attempt_ambiguous(item)
        unique.append(item)
    return unique, skipped


def _sum_optional_ints(values: Sequence[int | None]) -> int | None:
    if not values or any(v is None for v in values):
        return None
    return sum(v for v in values if v is not None)


def _sum_optional_floats(values: Sequence[float | None]) -> float | None:
    if not values or any(v is None for v in values):
        return None
    return round(sum(v for v in values if v is not None), 6)


def summarize_pilot_records(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Deduplicate by (task, run, attempt) and summarize per distinct (task, run) job."""
    deduped, duplicates_skipped = dedupe_records(records)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for rec in deduped:
        grouped.setdefault((rec["task"], rec["run"]), []).append(rec)

    jobs: list[dict[str, Any]] = []
    for (task, run_id), group in grouped.items():
        group_sorted = sorted(
            group,
            key=lambda r: (
                r["attempt"] is None,
                r["attempt"] if r["attempt"] is not None else 0,
                r.get("ts") or "",
                r.get("source_path") or "",
            ),
        )
        attempts = [r["attempt"] for r in group_sorted if r["attempt"] is not None]
        explicit_retries = [r["retries"] for r in group_sorted if r["retries"] is not None]
        if attempts or explicit_retries or len(group_sorted) > 1:
            computed = max(0, len(group_sorted) - 1)
            retries: int | None = max([computed, *explicit_retries])
        else:
            retries = None

        models = list(dict.fromkeys(r["model"] for r in group_sorted if r.get("model")))
        latest = group_sorted[-1]
        jobs.append({
            "task": task,
            "run": run_id,
            "attempt": latest["attempt"],
            "attempts": attempts,
            "attempt_ambiguous": any(_is_attempt_ambiguous(r) for r in group_sorted),
            "model": models[-1] if len(models) == 1 else (models if models else None),
            "uncached_input_tokens": _sum_optional_ints([r["uncached_input_tokens"] for r in group_sorted]),
            "cached_input_tokens": _sum_optional_ints([r["cached_input_tokens"] for r in group_sorted]),
            "output_tokens": _sum_optional_ints([r["output_tokens"] for r in group_sorted]),
            "retries": retries,
            "wall_s": _sum_optional_floats([r["wall_s"] for r in group_sorted]),
            "diagnosis_correct": latest["diagnosis_correct"],
        })

    correct = sum(1 for j in jobs if j["diagnosis_correct"] is True)
    incorrect = sum(1 for j in jobs if j["diagnosis_correct"] is False)
    unknown_diag = sum(1 for j in jobs if j["diagnosis_correct"] is None)
    ambiguous_records = sum(1 for r in deduped if _is_attempt_ambiguous(r))

    return {
        "schema_version": SCHEMA_VERSION,
        "distinct_runs": len(jobs),
        "deduped_attempts": len(deduped),
        "duplicates_skipped": duplicates_skipped,
        "ambiguous_records": ambiguous_records,
        "total_retries": _sum_optional_ints([j["retries"] for j in jobs]),
        "diagnosis": {
            "correct": correct,
            "incorrect": incorrect,
            "unknown": unknown_diag,
        },
        "totals": {
            "uncached_input_tokens": _sum_optional_ints([j["uncached_input_tokens"] for j in jobs]),
            "cached_input_tokens": _sum_optional_ints([j["cached_input_tokens"] for j in jobs]),
            "output_tokens": _sum_optional_ints([j["output_tokens"] for j in jobs]),
            "wall_s": _sum_optional_floats([j["wall_s"] for j in jobs]),
        },
        "jobs": jobs,
    }


def append_pilot_records(target: Location, records: Sequence[Mapping[str, Any]]) -> tuple[int, int]:
    """Append pilot accounting records to JSONL under flock, deduplicating via `dedupe_key`.

    Note: for ambiguous records lacking `attempt`, `ts`, and `source_path`, exact-replay
    deduplication can merge distinct runs whose recorded fields are all identical (e.g.
    usage rows where every metric is `None`), while still flagging them as ambiguous.
    """
    path = Path(target).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    skipped = 0
    with path.open("a+b", buffering=0) as file:
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX)
        existing: set[tuple[Any, ...]] = set()
        for raw_line in file.read().splitlines():
            try:
                row = json.loads(raw_line)
            except ValueError:
                continue
            if isinstance(row, dict) and "task" in row and "run" in row:
                existing.add(dedupe_key(row))
        prefix = b""
        if file.seek(0, os.SEEK_END):
            file.seek(-1, os.SEEK_END)
            if file.read(1) != b"\n":
                prefix = b"\n"
        for rec in records:
            key = dedupe_key(rec)
            if key in existing:
                skipped += 1
                continue
            existing.add(key)
            payload = prefix + (json.dumps(rec, allow_nan=False) + "\n").encode("utf-8")
            if file.write(payload) != len(payload):
                raise OSError("short pilot accounting write")
            prefix = b""
            written += 1
    return written, skipped


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        if not isinstance(obj, dict):
            continue
        if "task" in obj and "run" in obj and "schema_version" in obj:
            rows.append(obj)
        else:
            rows.append(pilot_record_from_usage_row(obj))
    return rows


@header(
    "Deduplicated per-job PPM pilot accounting summary (distinct runs, retries, diagnosis counts, "
    "and null-preserving token/wall totals written as JSON to log_path).",
    path="JSONL file of pilot accounting records or usage-log.jsonl rows.",
    log_dir=LOG_HELP,
)
def ppm_accounting(path: Location, *, log_dir: Location | None = None) -> ChoreResult:
    """Summarize PPM pilot accounting JSONL after deduplicating by task, run, and attempt."""
    run = Run("ppm-accounting", log_dir)
    try:
        rows = _load_jsonl(Path(path))
        summary = summarize_pilot_records(rows)
        run.write(json.dumps(summary, ensure_ascii=True))
        run.counts = {
            "distinct_runs": summary["distinct_runs"],
            "deduped_attempts": summary["deduped_attempts"],
            "duplicates_skipped": summary["duplicates_skipped"],
            "diagnosis_correct": summary["diagnosis"]["correct"],
            "diagnosis_incorrect": summary["diagnosis"]["incorrect"],
            "diagnosis_unknown": summary["diagnosis"]["unknown"],
        }
        if summary["total_retries"] is not None:
            run.counts["retries"] = summary["total_retries"]
        for field in _INT_COUNTER_FIELDS:
            val = summary["totals"][field]
            if val is not None:
                run.counts[field] = val
        run.lines.append(
            f"runs={summary['distinct_runs']} attempts={summary['deduped_attempts']} "
            f"skipped_dupes={summary['duplicates_skipped']} retries={summary['total_retries']}"
        )
        return run.finish(
            f"{summary['distinct_runs']} distinct runs | "
            f"{summary['duplicates_skipped']} duplicates skipped | "
            f"{summary['diagnosis']['correct']} correct"
        )
    except (OSError, ValueError, TypeError, KeyError) as exc:
        run.fail("ppm_accounting", str(exc))
        return run.finish(str(path))


if __name__ == "__main__":
    cli(ppm_accounting)
