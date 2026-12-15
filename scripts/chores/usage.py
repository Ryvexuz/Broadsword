"""Extract agent accounting from saved runs, without replaying commands."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header


def model_counts(data: dict[str, Any]) -> dict[str, int]:
    """Keep provider field names. Cached and reasoning counts can overlap totals."""
    counts = {k: v for k, v in data["usage"].items()
              if k.endswith("_tokens") and type(v) is int}
    # An input-only cache receipt does not establish the tokens used by a run.
    if "input_tokens" in counts and "output_tokens" in counts and "total_tokens" not in counts:
        counts["total_tokens"] = sum(counts.get(k, 0) for k in (
            "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
    if "duration_ms" in data:
        counts["duration_ms"] = int(data["duration_ms"])
    elif "duration_seconds" in data:
        counts["duration_ms"] = round(data["duration_seconds"] * 1000)
    return counts


def _parse(text: str) -> tuple[str, dict[str, int], float | None]:
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        obj = None
    if (isinstance(obj, dict) and isinstance(obj.get("usage"), dict)
            and obj.get("type") != "turn.completed"):
        provider = "agy" if "duration_seconds" in obj or "thinking_tokens" in obj["usage"] else "Claude"
        return provider, model_counts(obj), obj.get("total_cost_usd")

    counts: Counter[str] = Counter()
    for line in text.splitlines():
        if "turn.completed" in line and line.lstrip().startswith("{"):
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
                counts.update(model_counts(event))
                counts["turns"] += 1
    if not counts:
        totals = re.findall(r"(?im)^tokens used[:\s]+([\d,]+)\s*$", text)
        if totals:
            counts["total_tokens"] = int(totals[-1].replace(",", ""))
    return "Codex", dict(counts), None


def _wall_ms(path: Path, duration: int | None) -> int | None:
    start = path.with_suffix(".start")
    if path.name == "codex.log" and not start.exists():
        start = path.parent / "start.epoch"
    end = path.with_suffix(".exit")
    finish = (end if end.exists() else path).stat().st_mtime
    if start.exists():
        try:
            return round((finish - float(start.read_text().strip())) * 1000)
        except ValueError:
            pass
    if duration is not None:
        return duration
    # A single log mtime alone cannot tell us how long the run took.
    for suffix in (".pid", ".prompt"):
        marker = path.with_suffix(suffix)
        if marker.exists() and marker.stat().st_mtime <= finish:
            return round((finish - marker.stat().st_mtime) * 1000)
    return None


def _record(path: Path) -> dict[str, Any] | None:
    provider, counts, cost = _parse(path.read_text(encoding="utf-8-sig", errors="replace"))
    if "total_tokens" not in counts:
        return None
    wall = _wall_ms(path, counts.get("duration_ms"))
    if wall is None or wall < 0:
        wall = counts.get("duration_ms")
    if wall is not None:
        counts["wall_ms"] = wall
    return dict(provider=provider, counts=counts, total_cost_usd=cost)


@header("Provider token fields, total_tokens, duration_ms and wall_ms when known. Cost in key_lines and JSON log.",
        path="One Claude/agy JSON or Codex JSONL/text log.", log_dir=LOG_HELP)
def usage_log(path: Location, *, log_dir: Location | None = None) -> ChoreResult:
    """Read one agent run. wall_s times the parser, wall_ms times the agent."""
    run = Run("usage", log_dir)
    try:
        record = _record(Path(path))
        if not record:
            raise ValueError("no recorded token usage")
        run.write(json.dumps(record))
        run.counts = record["counts"]
        if record["total_cost_usd"] is not None:
            run.lines.append(f"total_cost_usd={record['total_cost_usd']}")
        return run.finish(f"{record['provider']} | {run.counts['total_tokens']:,} tokens")
    except (OSError, ValueError, TypeError) as exc:
        run.fail("usage", str(exc))
        return run.finish(Path(path).name)


@header("runs and token total by relative path. Read log_path as JSONL for each run's full counts, timing and USD.",
        review_dir="Root to search recursively for .json, .jsonl, .log, .txt and .out runs.", log_dir=LOG_HELP)
def usage_scan(review_dir: Location, *, log_dir: Location | None = None) -> ChoreResult:
    """Index recorded agent runs under review, including interrupted runs with usage."""
    run = Run("usage-scan", log_dir)
    root = Path(review_dir)
    if not root.is_dir():
        run.fail("scan", f"no directory {root}")
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() not in {".json", ".jsonl", ".log", ".txt", ".out"} or not path.is_file():
            continue
        name = path.relative_to(root).as_posix()
        try:
            record = _record(path)
        except (OSError, ValueError, TypeError) as exc:
            run.write(json.dumps(dict(path=name, error=str(exc))))
            run.failure = "scan"
            if not run.lines:
                run.lines.append(f"{name}: {exc}")
            continue
        if record:
            run.write(json.dumps(dict(path=name, **record)))
            run.counts[name] = record["counts"]["total_tokens"]
    run.counts["runs"] = len(run.counts)
    return run.finish(f"{run.counts['runs']} runs | breakdown in JSONL")


if __name__ == "__main__":
    cli(usage_log, usage_scan)
