"""Cost-weighted tokens for the scoreboard's Window and Staged rollout sections (MS0d).

A job's cost-weighted tokens are

    uncached input + cache writes x cache_write + cached input x cached (+ output x output)

in base-input-token units, so jobs of one model compare by what their input costs rather
than by raw counts, which cached re-sends dominate. weighted() leaves output out unless called
with output=True; the scoreboard then adds output x the rate's `output` weight (the provider's
output/input price ratio) for its "incl. output" figures, and keeps the input-only figure as its
own column. Default output weights (MS0f): Opus/Sonnet 5.5 and the unversioned Opus names x5
(Claude API price table; the ledger's cost_usd matches x5), Gemini 4 x5 and gpt/astra x5
(the providers' price pages below). Fable 5.2, the generic Claude fallback and Gemini 3.x have
no verified ratio, so their incl.-output figure is None; a rates override with `output` adds
one. Before MS0f an override's `output` weight went into the main figure. Cache writes count only where a
rate gives `cache_write` (Claude) and the row has `tok_cache_write`; otherwise they stay in
uncached input at weight 1. Claude defaults weight cache writes x2.0: Claude Code writes 1-hour
caches (W5N.json has only cacheCreationEphemeral1hInputTokens), and the ledger's own cost_usd
matches Opus 5.5 at cached x0.05 and writes x2.0 on 130 of 133 checkable Opus rows.

A row has no cost-weighted value (None) when a count is negative, not a number, or a bool, or
when input is less than cached plus cache writes: rows logged on Dec 15-16, before
`tokens.input` included cached input, would otherwise come out negative.

weighted() reads the row's `tokens` object (input includes cached input and, for Claude, cache
writes). Since MS0f the scoreboard passes agy (Neon) rows that carry `transcript_tokens` with
`tokens` replaced by it (lead plus swarm members), the same source as its token columns; other
rows keep `tokens`.

A rate matches a row when every key it gives matches: `model` is a case-folded prefix of
the row's model, `agent` equals the row's agent. The first match wins. Overrides (the
scoreboard's `rates` option, a JSON list or {"rates": [...]}, inline or in a file) come
before the defaults below, so an override with the same `model` or `agent` replaces a
default. Example:

    [{"model": "gpt-6", "cached": 0.25, "output": 4.0, "source": "provider price page, 2026-12-20"},
     {"agent": "opus", "cached": 0.05, "cache_write": 2.0, "output": 5.0}]

A wrapper must be a list or {"rates": [...]}; anything else ({"rate": ...}, {"rates": null},
{}, "", 0, false) is a ValueError, as are weights that are negative, NaN or infinite.

Unpriced defaults (V1b close-out): Helium (agent helium, model gemini-helium-high) has no documented
per-token price in this repository, review/token-savings or the stage specs; it runs on a subscription
or quota. Its default entries carry no cached weight, so a Helium row matches a named, sourced rate
but gets no cost-weighted value (None, shown as —), is not re-rated in the sensitivity tables and is
counted with the jobs that have no cost-weighted value. No price is assumed. A rates override with
cached gives Helium rows one. Overrides themselves must still give cached.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from ._reports import fold

_GEMINI = ("Google AI Studio pricing (https://aistudio.google.com/docs/pricing), verified 2026-12-17 01:0x PST "
           "by the orchestrator: Gemini 4 Neon input $3.00, context caching (implicit) $0.15, output incl. "
           "thinking $15.00 per 1M tokens, so cached x0.05 (output x5). Agrees with the AI Studio caching docs "
           "(95% discount; Idea/Lazlo, 2026-12-16)")
_GEMINI3 = ("Google AI Studio context-caching docs (https://aistudio.google.com/docs/caching), looked up "
            "2026-12-16 by Idea/Lazlo: Gemini 3.x bills cached input at a 90% discount")
_CLAUDE_TABLE = ("Claude API skill price table (cached 2026-11-03): Opus 5.5 $4 input, cache reads $0.20; "
                 "Sonnet 5.5 $2, cache reads $0.10; Fable 5.2 $8, cache reads $0.20 per MTok; output "
                 "x5 input for Opus and Sonnet 5.5 (Opus $20/$4)")
_CLAUDE = ("Claude API skill prompt-caching notes: cache reads ~0.1x and 1-hour cache writes 2x the base "
           "input price (model not identified, so the generic multipliers)")
_WRITES = ("; cache writes x2.0 as 1-hour writes: W5N.json has only 1h cache creation, and the ledger's "
           "cost_usd matches x2.0 on 130/133 checkable Opus rows (checked 2026-12-17)")
_OPUS = (_CLAUDE_TABLE + _WRITES + ". Unversioned Opus names (claude-opus, opus, agent opus) are the "
         "Broadsword launchers' Opus 5.5: their cost_usd matches the Opus 5.5 rates, not the generic ones")
_CODEX = ("OpenAI API pricing (https://platform.openai.com/docs/pricing), verified 2026-12-17 01:0x PST by "
          "the orchestrator: gpt-6.3-astra (Standard) input $8.00, cached input $0.40, output $40.00 per 1M "
          "tokens, so cached x0.05 (output x5). Replaces the unverified MS0d default of x0.10. The gpt prefix "
          "also covers other GPT models, whose prices were not checked")

_HELIUM = ("No documented per-token rate: Helium (gemini-helium-high) runs on a subscription/quota plan and "
           "no per-token price for it is recorded in this repository, review/token-savings or the stage specs "
           "(checked 2026-12-19), so it has no cached, cache-write or output weight and no cost-weighted value")

# Stage 12 measurement prerequisites (2026-12-21): candidate models for the model/effort matrix.
# Claude Opus 5.6 and Sonnet 5.6 rates come from Claude Code's own modelUsage costUSD in its session
# results (least-squares fit): Opus 5.6 $4.00 per MTok input over 15 single-model sessions, Sonnet 5.6
# $2.00 per MTok input over 9, both with cache writes x2.0 (1-hour writes), cache reads x0.05 and
# output x5, max relative error 0.0000. The ledger logs Sonnet 5.6 as "claude-sonnet" and its cost_usd
# matches the Sonnet 5.6 rates on all 9 rows (the generic "claude" fallback, cached x0.10, does not).
# Unversioned Opus names stay Opus 5.5 rates, which are the same ratios.
_S56 = ("Claude Code modelUsage costUSD fits, checked 2026-12-21: {name} input price {price} per MTok, cache "
        "writes x2.0, cache reads x0.05, output x5 (max relative error 0.0000 over {n} single-model sessions)")
_OPUS56 = _S56.format(name="Opus 5.6", price="$4.00", n=15)
_SONNET56 = _S56.format(name="Sonnet 5.6", price="$2.00", n=9)
_UNCONFIRMED = ("No confirmed per-token rate for Stage 12 candidate {name}: none in this repository, "
                "review/token-savings, the stage specs{extra} (checked 2026-12-21), so no cost-weighted value")
_HAIKU = _UNCONFIRMED.format(name="Haiku 5.5", extra="; Claude Code modelUsage costUSD fits were inconsistent "
                            "(best fit covered 204 of 252 files)")
_GPTX = _UNCONFIRMED.format(name="{name}", extra="")
_STAGE12: list[dict[str, Any]] = [
    dict(model="claude-opus-5-6", cached=0.05, cache_write=2.0, output=5.0, input_usd_per_mtok=4.0,
         verified=True, billing="api-equivalent", source=_OPUS56),
    dict(model="claude-sonnet-5-6", cached=0.05, cache_write=2.0, output=5.0, input_usd_per_mtok=2.0,
         verified=True, billing="api-equivalent", source=_SONNET56),
    dict(model="claude-sonnet", cached=0.05, cache_write=2.0, output=5.0, input_usd_per_mtok=2.0,
         verified=True, billing="api-equivalent",
         source=_SONNET56 + "; the ledger logs Sonnet 5.6 as claude-sonnet, and its cost_usd matches on 9/9 rows"),
    dict(model="claude-haiku-5-5", verified=False, source=_HAIKU),
    dict(model="gemini-helium", source=_HELIUM, verified=False),
] + [dict(model=p + n, verified=False, source=_GPTX.format(name="GPT " + n.title()))
     for n in ("sol", "luna", "terra") for p in ("gpt-6-", "gpt-6.1-", "gpt-6.2-", "gpt-5.6-")]

# Billing basis of each default rate, used only when its source names one. Claude Code costUSD is an
# API-equivalent estimate; the subscription plans themselves are flat-rate. Gemini 4 Neon and Codex rows
# use provider API prices. Unpriced models run on a subscription or quota with no confirmed per-token price.
_API_PRICE_USD = {"claude-opus-5-5": 4.0, "claude-sonnet-5-5": 2.0, "claude-fable-5-2": 8.0,
                  "claude-opus": 4.0, "opus": 4.0}

# Cached weights the scoreboard's cost-sensitivity tables re-rate Codex and Gemini rows at (MS0f;
# 0.05, the verified Codex and Gemini 4 default, added in MS0g so the labels compare all three).
SENSITIVITY = (0.05, 0.10, 0.25)

# Specific models first, then agent fallbacks for rows whose model names no version
# ("gemini", "claude-opus", "opus", "model"). Neon runs gemini-4-neon / gemini-4-neon-high;
# Astra runs Codex; Opus launchers log "claude-opus" or "opus" for Opus 5.5. The "claude-opus"
# prefix would also catch a versioned older Opus (none in the ledger); give it a rates override.
_BASE_RATES: list[dict[str, Any]] = [
    dict(model="claude-opus-5-5", cached=0.05, cache_write=2.0, output=5.0, source=_CLAUDE_TABLE + _WRITES),
    dict(model="claude-sonnet-5-5", cached=0.05, cache_write=2.0, output=5.0, source=_CLAUDE_TABLE + _WRITES),
    dict(model="claude-fable-5-2", cached=0.025, cache_write=2.0, source=_CLAUDE_TABLE + _WRITES),
    dict(model="claude-opus", cached=0.05, cache_write=2.0, output=5.0, source=_OPUS),
    dict(model="opus", cached=0.05, cache_write=2.0, output=5.0, source=_OPUS),
    dict(model="claude", cached=0.1, cache_write=2.0, source=_CLAUDE),
    dict(model="gemini-helium-high", source=_HELIUM),
    dict(model="gemini-4", cached=0.05, output=5.0, source=_GEMINI),
    dict(model="gemini-3", cached=0.1, source=_GEMINI3),
    dict(model="gpt", cached=0.05, output=5.0, source=_CODEX),
    dict(agent="neon", cached=0.05, output=5.0, source=_GEMINI + " (agent neon runs gemini-4-neon)"),
    dict(agent="helium", source=_HELIUM + " (agent helium runs gemini-helium-high)"),
    dict(agent="opus", cached=0.05, cache_write=2.0, output=5.0, source=_OPUS),
    dict(agent="astra", cached=0.05, output=5.0, source=_CODEX),
]

DEFAULT_RATES = _STAGE12 + _BASE_RATES
for _e in DEFAULT_RATES:
    if "verified" not in _e:
        _e["verified"] = _e.get("cached") is not None
    if not _e["verified"]:
        _e.setdefault("billing", "flat-rate/quota (no confirmed per-token price)")
    else:
        _e.setdefault("billing", "api-equivalent" if str(_e.get("model", "")).startswith(("claude", "opus"))
                      or _e.get("agent") == "opus" else "api price")
    _price = _e.get("input_usd_per_mtok", _API_PRICE_USD.get(_e.get("model")) if _e.get("model") else (4.0 if _e.get("agent") == "opus" else None))
    if _price is not None:
        _e["input_usd_per_mtok"] = _price
for _e in DEFAULT_RATES:
    if _e.get("model") == "gpt" or _e.get("agent") == "astra":
        _e["input_usd_per_mtok"] = 8.0
    if _e.get("model") == "gemini-4" or _e.get("agent") == "neon":
        _e["input_usd_per_mtok"] = 3.0

_KEYS = {"billing", "input_usd_per_mtok", "verified", "model", "agent", "cached", "cache_write", "output", "source"}


def _weight(entry: dict[str, Any], key: str) -> float | None:
    value = entry.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f"rates: {key} must be a finite number of at least 0, got {value!r}")
    return float(value)


def rate_table(overrides: Any = None) -> list[dict[str, Any]]:
    """Overrides (list, {"rates": list}, JSON text or a JSON file path) before the defaults."""
    if overrides is None:
        return list(DEFAULT_RATES)
    data: Any = overrides
    if isinstance(data, (str, Path)):
        text = str(data)
        if not text.strip():
            raise ValueError("rates: empty rates option; give a JSON list, {\"rates\": [...]} or a file path")
        if not text.lstrip().startswith(("{", "[")):
            text = Path(data).expanduser().read_text(encoding="utf-8")
        data = json.loads(text)
    if isinstance(data, dict):
        if set(data) != {"rates"}:
            raise ValueError(f"rates: expected {{\"rates\": [...]}}, got keys {sorted(data)}")
        data = data["rates"]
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


def priced(entry: dict[str, Any] | None) -> bool:
    """A rate with a cached weight. Unpriced defaults (Helium) have none and give no cost-weighted value."""
    return entry is not None and entry.get("cached") is not None


def resensitive(entry: dict[str, Any] | None) -> bool:
    """A priced Codex or Gemini rate (model gpt*/gemini*, or agent astra/neon), which the cost-sensitivity
    tables re-rate at each SENSITIVITY cached weight. Claude and unpriced (Helium) rates are left alone."""
    if not priced(entry):
        return False
    model, agent = fold(entry.get("model")), fold(entry.get("agent"))
    return model.startswith(("gpt", "gemini")) or (not model and agent in ("astra", "neon"))


def label(entry: dict[str, Any]) -> str:
    who = " and ".join(f"{k} {entry[k]}" for k in ("model", "agent") if entry.get(k))
    if not priced(entry):
        return f"{who}: no per-token price, no cost-weighted value ({entry['source']})"
    parts = [f"cached x{entry['cached']:g}"]
    if entry.get("cache_write") is not None:
        parts.append(f"cache writes x{entry['cache_write']:g}")
    parts.append(f"output x{entry['output']:g} in incl.-output figures" if entry.get("output") is not None
                 else "no output ratio")
    return f"{who}: {', '.join(parts)} ({entry['source']})"


def weighted(row: dict[str, Any], entry: dict[str, Any] | None, output: bool = False) -> float | None:
    """Cost-weighted tokens of one row; None without a priced rate, without valid input and cached counts,
    or on a legacy row whose input is less than cached plus cache writes. With output=True, adds
    output x the rate's output weight, and is None when the rate has none or output is invalid."""
    usage = row.get("tokens") or {}
    total, cached = usage.get("input"), usage.get("cached")
    if not priced(entry) or not _count(total) or not _count(cached):
        return None
    writes = row.get("tok_cache_write")
    if entry.get("cache_write") is None or writes is None:
        writes = 0
    elif not _count(writes):
        return None
    uncached = total - cached - writes
    if uncached < 0:
        return None
    value = uncached + cached * entry["cached"]
    if writes:
        value += writes * entry["cache_write"]
    if output:
        tokens = usage.get("output")
        if entry.get("output") is None or not _count(tokens):
            return None
        value += tokens * entry["output"]
    return float(value)


def _count(value: Any) -> bool:
    """A token count: a finite, non-negative int or float, not a bool."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)
