"""Cost-weighted tokens for the scoreboard's Window and Staged rollout sections (MS0d).

A job's cost-weighted tokens are

    uncached input + cache writes x cache_write + cached input x cached (+ output x output)

in base-input-token units, so jobs of one model compare by what their input costs rather
than by raw counts, which cached re-sends dominate. Output is left out (weight 0) unless a
rate gives an `output` weight: output prices relative to input are not documented locally
for every model, and output already has its own column. Cache writes count only where a
rate gives `cache_write` (Claude) and the row has `tok_cache_write`; otherwise they stay in
uncached input at weight 1.

Rows use the ledger's `tokens` object (input includes cached input and, for Claude, cache
writes). agy (Neon) rows therefore use the swarm lead's JSON usage, the same source as the
raw token columns, not `transcript_tokens`.

A rate matches a row when every key it gives matches: `model` is a case-folded prefix of
the row's model, `agent` equals the row's agent. The first match wins. Overrides (the
scoreboard's `rates` option, a JSON list or {"rates": [...]}, inline or in a file) come
before the defaults below, so an override with the same `model` or `agent` replaces a
default. Example:

    [{"model": "gpt-6", "cached": 0.25, "source": "provider price page, 2026-12-20"},
     {"agent": "opus", "cached": 0.1, "cache_write": 2.0, "output": 5.0}]
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ._reports import fold

_GEMINI = ("Google AI Studio context-caching docs (https://aistudio.google.com/docs/caching), looked up "
           "2026-12-16 by Idea/Lazlo: Gemini 4 bills cached input at a 95% discount")
_GEMINI3 = ("Google AI Studio context-caching docs (https://aistudio.google.com/docs/caching), looked up "
            "2026-12-16 by Idea/Lazlo: Gemini 3.x bills cached input at a 90% discount")
_CLAUDE_TABLE = ("Claude API skill price table (cached 2026-11-03): Opus 5.5 $4 input, cache reads $0.20; "
                 "Sonnet 5.5 $2, cache reads $0.10; Fable 5.2 $8, cache reads $0.20 per MTok")
_CLAUDE = ("Claude API skill prompt-caching notes: cache reads ~0.1x and 5-minute cache writes ~1.25x the "
           "base input price (model not identified, so the generic multipliers)")
_CODEX = ("DEFAULT, not verified: no OpenAI/Codex price for gpt-6.3-astra in local docs. Assumes the 90% "
          "cached-input discount OpenAI has published for recent GPT models; override with a rates file")

# Specific models first, then agent fallbacks for rows whose model names no version
# ("gemini", "model"). Neon runs gemini-4-neon / gemini-4-neon-high; Astra runs Codex.
DEFAULT_RATES: list[dict[str, Any]] = [
    dict(model="claude-opus-5-5", cached=0.05, cache_write=1.25, source=_CLAUDE_TABLE),
    dict(model="claude-sonnet-5-5", cached=0.05, cache_write=1.25, source=_CLAUDE_TABLE),
    dict(model="claude-fable-5-2", cached=0.025, cache_write=1.25, source=_CLAUDE_TABLE),
    dict(model="claude", cached=0.1, cache_write=1.25, source=_CLAUDE),
    dict(model="gemini-4", cached=0.05, source=_GEMINI),
    dict(model="gemini-3", cached=0.1, source=_GEMINI3),
    dict(model="gpt", cached=0.1, source=_CODEX),
    dict(agent="neon", cached=0.05, source=_GEMINI + " (agent neon runs gemini-4-neon)"),
    dict(agent="opus", cached=0.1, cache_write=1.25, source=_CLAUDE),
    dict(agent="astra", cached=0.1, source=_CODEX),
]

_KEYS = {"model", "agent", "cached", "cache_write", "output", "source"}


def _weight(entry: dict[str, Any], key: str) -> float | None:
    value = entry.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"rates: {key} must be a number of at least 0, got {value!r}")
    return float(value)


def rate_table(overrides: Any = None) -> list[dict[str, Any]]:
    """Overrides (list, {"rates": list}, JSON text or a JSON file path) before the defaults."""
    data: Any = overrides
    if isinstance(data, (str, Path)):
        text = str(data)
        if not text.lstrip().startswith(("{", "[")):
            text = Path(data).expanduser().read_text(encoding="utf-8")
        data = json.loads(text)
    if isinstance(data, dict):
        data = data.get("rates")
    data = data or []
    if not isinstance(data, list) or not all(isinstance(e, dict) for e in data):
        raise ValueError("rates: expected a list of objects with model or agent, and cached")
    table = []
    for entry in data:
        unknown = set(entry) - _KEYS
        if unknown:
            raise ValueError(f"rates: unknown keys {sorted(unknown)}")
        if not entry.get("model") and not entry.get("agent"):
            raise ValueError("rates: each rate needs model or agent")
        if _weight(entry, "cached") is None:
            raise ValueError("rates: each rate needs cached")
        _weight(entry, "cache_write")
        _weight(entry, "output")
        table.append(dict(entry, source=entry.get("source") or "rates option"))
    return table + DEFAULT_RATES


def match(row: dict[str, Any], table: list[dict[str, Any]]) -> dict[str, Any] | None:
    model, agent = fold(row.get("model")), fold(row.get("agent"))
    for entry in table:
        if entry.get("model") and not model.startswith(fold(entry["model"])):
            continue
        if entry.get("agent") and fold(entry["agent"]) != agent:
            continue
        return entry
    return None


def label(entry: dict[str, Any]) -> str:
    who = " and ".join(f"{k} {entry[k]}" for k in ("model", "agent") if entry.get(k))
    parts = [f"cached x{entry['cached']:g}"]
    if entry.get("cache_write") is not None:
        parts.append(f"cache writes x{entry['cache_write']:g}")
    parts.append(f"output x{entry['output']:g}" if entry.get("output") is not None else "output excluded")
    return f"{who}: {', '.join(parts)} ({entry['source']})"


def weighted(row: dict[str, Any], entry: dict[str, Any] | None) -> float | None:
    """Cost-weighted tokens of one row, None without a rate or without input and cached counts."""
    usage = row.get("tokens") or {}
    total, cached = usage.get("input"), usage.get("cached")
    if entry is None or not isinstance(total, (int, float)) or not isinstance(cached, (int, float)):
        return None
    writes = row.get("tok_cache_write")
    if entry.get("cache_write") is None or not isinstance(writes, (int, float)) or isinstance(writes, bool):
        writes = 0
    value = total - cached - writes + cached * entry["cached"]
    if writes:
        value += writes * entry["cache_write"]
    if entry.get("output") is not None:
        output = usage.get("output")
        if not isinstance(output, (int, float)):
            return None
        value += output * entry["output"]
    return float(value)
