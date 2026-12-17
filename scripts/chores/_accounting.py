"""Provider counters and time markers shared by review and usage tools."""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any


def _verdict(result: str) -> str:
    for line in result.splitlines():
        plain = line.strip(" #*_`")
        if re.search(r"(?i)\bverdict\b|\breview:|^(?:PASS|CHANGES|BLOCKED)\b", plain):
            match = re.search(r"\b(PASS|CHANGES|BLOCKED)\b(?! is cleared)", plain)
            if match:
                return match[1]
    return "UNKNOWN"


def model_counts(data: dict[str, Any]) -> dict[str, int]:
    """Retain native counters. Normalize totals to all input plus all output."""
    usage = data["usage"]
    counts = {k: v for k, v in usage.items() if k.endswith("_tokens") and type(v) is int}
    thinking = (usage.get("output_tokens_details") or {}).get("thinking_tokens")
    if isinstance(thinking, int):
        counts["thinking_tokens"] = thinking
    if "input_tokens" in counts and "output_tokens" in counts:
        # Codex cached_input_tokens is already a subset of input_tokens.
        counts["all_input_tokens"] = sum(counts.get(k, 0) for k in (
            "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "cache_read_tokens"))
        if "total_tokens" in counts:
            counts["provider_total_tokens"] = counts["total_tokens"]
        counts["total_tokens"] = counts["all_input_tokens"] + counts["output_tokens"]
    if "duration_ms" in data:
        counts["duration_ms"] = int(data["duration_ms"])
    elif "duration_seconds" in data:
        counts["duration_ms"] = round(data["duration_seconds"] * 1000)
    if isinstance(data.get("num_turns"), int):
        counts["turns"] = data["num_turns"]
    return counts


def _claude_session(data: dict[str, Any]) -> dict[str, Any]:
    """A Claude result after a background wakeup (result_index > 0) reports usage,
    duration_ms and num_turns for its last segment only. modelUsage and
    total_cost_usd cover the session. Wall time then needs the .start marker."""
    models = data.get("modelUsage")
    index = data.get("result_index")
    if not isinstance(index, int) or index <= 0 or not isinstance(models, dict) or not models:
        return data
    names = dict(input_tokens="inputTokens", output_tokens="outputTokens",
                 cache_read_input_tokens="cacheReadInputTokens",
                 cache_creation_input_tokens="cacheCreationInputTokens")
    usage: dict[str, Any] = {}
    for key, name in names.items():
        values = [m.get(name) for m in models.values() if isinstance(m, dict)]
        if values and all(type(v) is int for v in values):
            usage[key] = sum(values)
    thinking = [m.get("thinkingTokens") for m in models.values() if isinstance(m, dict)]
    if thinking and all(type(v) is int for v in thinking):
        usage["output_tokens_details"] = dict(thinking_tokens=sum(thinking))
    if "input_tokens" not in usage or "output_tokens" not in usage:
        return data
    session = dict(data, usage=usage)
    session.pop("duration_ms", None)
    return session


def _session_counts(text: str, sessions: Path) -> dict[str, int]:
    # Older plain-text Codex CLI summaries omit cache reads. Only look up
    # accounting in a matching local rollout when explicitly requested.
    match = re.search(r"(?m)^session id: ([0-9a-f-]{36})$", text)
    if not match:
        return {}
    for file in sessions.rglob(f"rollout-*-{match[1]}.jsonl"):
        usage = None
        turns = 0
        with file.open(encoding="utf-8") as src:
            for line in src:
                if '"token_count"' not in line and '"task_complete"' not in line:
                    continue
                event = json.loads(line)
                if event.get("type") != "event_msg":
                    continue
                payload = event["payload"]
                if payload.get("type") == "token_count" and payload.get("info"):
                    usage = payload["info"]["total_token_usage"]
                if payload.get("type") == "task_complete":
                    turns += 1
        if usage:
            return dict(model_counts({"usage": usage}), turns=turns)
    return {}


def _codex(text: str, sessions: Path | None) -> dict[str, int]:
    counts: dict[str, int] = {}
    turns = 0
    for line in text.splitlines():
        if "turn.completed" not in line or not line.lstrip().startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
            # A resumed thread reports its cumulative usage at each completion.
            turns += 1
            counts = model_counts(event)
            counts["turns"] = turns
    if counts:
        return counts
    totals = re.findall(r"(?im)^tokens used[:\s]+([\d,]+)\s*$", text)
    if not totals:
        return {}
    reported = int(totals[-1].replace(",", ""))
    if sessions:
        full = _session_counts(text, sessions)
        if full and full["total_tokens"] - full["cached_input_tokens"] == reported:
            return full
    return dict(total_tokens=reported, uncached_total_tokens=reported)


def _wall_ms(path: Path, start: Path, finish: float, duration: int | None) -> int | None:
    if start.exists():
        try:
            elapsed = finish - float(start.read_text().strip())
            if elapsed >= 0:
                return round(elapsed * 1000)
        except ValueError:
            pass
    if duration is not None:
        return duration
    marker = path.with_suffix(".pid")
    if marker.exists() and marker.stat().st_mtime <= finish:
        return round((finish - marker.stat().st_mtime) * 1000)
    return None


def record(path: Path, start: Path | None = None, end: Path | None = None,
           sessions: Path | None = None, *, finished: bool = False,
           transcripts: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """transcripts (claude_dir, agy_dir) also looks up the commands the job ran."""
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        obj = None
    verdict = None
    model = None
    cost = None
    if (isinstance(obj, dict) and isinstance(obj.get("usage"), dict)
            and obj.get("type") != "turn.completed"):
        provider = "agy" if "duration_seconds" in obj or "cache_read_tokens" in obj["usage"] else "Claude"
        counts = model_counts(_claude_session(obj) if provider == "Claude" else obj)
        cost = obj.get("total_cost_usd")
        model = obj.get("model") or next(iter(obj.get("modelUsage") or {}), None)
        if obj.get("is_error") or obj.get("status") == "ERROR":
            verdict = "fail"
        elif provider == "Claude":
            verdict = _verdict(obj.get("result") or "")
            if verdict == "UNKNOWN":
                verdict = None
        elif obj.get("status") == "SUCCESS":
            verdict = "pass" if obj.get("response") else "fail"
    else:
        provider = "Codex"
        counts = _codex(text, sessions)
        if match := re.search(r"(?m)^model: (\S+)$", text):
            model = match[1]
    # A launched job can fail before its provider reports usage. A scan has
    # no way to distinguish that file from unrelated logs, a caller does.
    if "total_tokens" not in counts and not finished:
        return None
    if start is None:
        start = path.with_suffix(".start")
        if path.name == "codex.log" and not start.exists():
            start = path.parent / "start.epoch"
    end = end or path.with_suffix(".exit")
    finish = (end if end.exists() else path).stat().st_mtime
    wall = _wall_ms(path, start, finish, counts.get("duration_ms"))
    if wall is not None:
        counts["wall_ms"] = wall
    data = dict(provider=provider, counts=counts, total_cost_usd=cost, model=model,
                verdict=verdict, finish=finish)
    if transcripts is not None:
        from ._transcript import trace

        data["trace"] = trace(provider, obj, text, **transcripts)
    return data
