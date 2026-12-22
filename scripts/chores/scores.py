"""Compare observed job outcomes around each tool's first commit."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import shlex
from statistics import median
import subprocess
from typing import Any, NamedTuple

from ._common import ChoreResult, LOG_HELP, Location, Run, cli, header
from ._ledger import source_hash
from . import _rates
from . import _effort
from . import _adoption as _transcript_adoption
from ._ranges import RESAMPLES, SMALL, Range, bootstrap, median_range, rate_difference, wilson
from .usage import LIVE_TARGET
from ._reports import REVIEW, Folded, fold, ledger, report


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
                                     "--format=%aI", "--", path], repo, separate=True)
    dates = result.stdout.splitlines()
    return dates[-1] if dates else None


def _deduplicate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Live jobs may share a log. Prefer them over archived copies, then
    # prefer launch evidence and shallower paths over embedded receipts.
    paths, digests = set(), set()
    unique = []
    def priority(row):
        return (bool(row.get("backfilled")), row.get("exit_code") is None,
                len(Path(row.get("log_path") or "").parts))

    for row in sorted(rows, key=priority):
        path = Path(row["log_path"]).absolute() if row.get("log_path") else None
        digest = row.get("log_sha256")
        if path and not digest:
            try:
                digest = source_hash(path)
            except OSError:
                pass  # old receipts may no longer exist
        if row.get("backfilled") and (path in paths or digest in digests):
            continue
        if path:
            paths.add(path)
        if digest:
            digests.add(digest)
        unique.append(row)
    return unique


def _runs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each bs-cargo invocation creates one unique log shared by both phases."""
    runs = []
    phases = defaultdict(dict)
    for row in rows:
        if (row.get("chore_type") == "cargo-test" and row.get("log_path")
                and row.get("phase") in {"compile", "run"}):
            phases[row["log_path"]][row["phase"]] = row
        else:
            runs.append(row)
    for pair in phases.values():
        if len(pair) == 1:  # failed compilation or a partial ledger
            runs.extend(pair.values())
            continue
        build, test = pair["compile"], pair["run"]
        seconds = [build.get("wall_s"), test.get("wall_s")]
        runs.append(dict(test, wall_s=sum(seconds) if None not in seconds else None))
    return runs


def _outcome(row: dict[str, Any]) -> bool | None:
    verdict = (row.get("result") or "").lower()
    if row.get("exit_code"):
        return False
    if verdict in {"pass", "success", "ok", "fail", "failed", "error", "changes", "blocked"}:
        return verdict in {"pass", "success", "ok"}
    if not verdict and row.get("exit_code") == 0:
        return True
    return None


def _tokens(row: dict[str, Any]) -> int | None:
    usage = row.get("tokens") or {}
    if usage.get("input") is not None and usage.get("output") is not None:
        return usage["input"] + usage["output"]
    return None


def _whole(row: dict[str, Any]) -> dict[str, Any] | None:
    """transcript_tokens when the row carries it with input and output (log_job writes it for agy
    rows only: lead plus swarm members), else None."""
    whole = row.get("transcript_tokens")
    if isinstance(whole, dict) and whole.get("input") is not None and whole.get("output") is not None:
        return whole
    return None


def _usage(row: dict[str, Any]) -> dict[str, Any]:
    """The token counts the Window and Staged rollout sections score (MS0f): transcript_tokens on agy
    rows that carry it, else tokens. The default report keeps tokens."""
    return _whole(row) or row.get("tokens") or {}


def _scored(row: dict[str, Any]) -> dict[str, Any]:
    """The row with tokens replaced by _usage(row), for the Window and Staged rollout figures."""
    whole = _whole(row)
    return row if whole is None else dict(row, tokens=whole)


def _uncached(row: dict[str, Any]) -> int | None:
    usage = row.get("tokens") or {}
    if usage.get("input") is not None and usage.get("cached") is not None:
        # Rows logged before tokens.input included cached input (Dec 15-16) have input < cached.
        return usage["input"] - usage["cached"] if usage["input"] >= usage["cached"] else None
    return None


def _stats(kind: str, landed: str | None, period: str, rows: list[dict[str, Any]]) -> str:
    wall = [r["wall_s"] for r in rows if r.get("wall_s") is not None]
    tokens = [t for t in map(_tokens, rows) if t is not None]
    outcomes = [o for o in map(_outcome, rows) if o is not None]
    seconds = f"{median(wall):,.3f}" if wall else "—"
    total = f"{median(tokens):,}" if tokens else "—"
    rate = f"{sum(outcomes)/len(outcomes):.1%}" if outcomes else "—"
    return f"| {kind} | {landed or '—'} | {period} | {len(rows)} | {seconds} | {total} | {rate} |"


# Cost-weighted tokens and the rate used, set on agent job copies (_with_weights; see _rates.py).
_WEIGHTED = "_weighted_tokens"
_RATE = "_rate"
# Cost-weighted tokens at each _rates.SENSITIVITY cached weight (Codex and Gemini rows re-rated, others as is).
_SENSITIVE = "_weighted_sensitivity"
_WEIGHTED_OUT = "_weighted_with_output"  # cost-weighted tokens plus output x the rate's output weight


def _with_weights(rows: list[dict[str, Any]], table: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        if not _agent_job(row):
            out.append(row)
            continue
        entry = _rates.match(row, table)
        value = _rates.weighted(_scored(row), entry)
        sensitive = {rate: (_rates.weighted(_scored(row), dict(entry, cached=rate)) if _rates.resensitive(entry)
                            else value) for rate in _rates.SENSITIVITY}
        out.append(dict(row, **{_WEIGHTED: value, _RATE: entry, _SENSITIVE: sensitive,
                                _WEIGHTED_OUT: _rates.weighted(_scored(row), entry, output=True)}))
    return out


def _weight_note(jobs: list[dict[str, Any]]) -> str:
    """How cost-weighted tokens were computed for these jobs, with each rate that matched one."""
    used: dict[int, dict[str, Any]] = {}
    for row in jobs:
        if row.get(_RATE) is not None:
            used.setdefault(id(row[_RATE]), row[_RATE])
    missing = sum(1 for r in jobs if r.get(_WEIGHTED) is None)
    text = ("Cost-weighted tokens are uncached input + cache writes x write rate + cached input x cached rate, "
            "in base-input-token units per model; output is excluded there and has its own column. "
            "Cost-weighted incl. output adds output x the rate's output weight (the provider's output/input "
            "price ratio: x5 for Opus/Sonnet 5.5, Gemini 4 and gpt-6.3-astra by default; the rates option "
            "key output overrides it), and is — for rates without one. Both come from the same counts as the token columns: "
            "transcript_tokens on agy (Neon) rows that carry it (whole swarm), else tokens. Claude cache writes (tok_cache_write) are part of input and are weighted "
            "separately; rows without the field keep them at weight 1. Compare cost-weighted figures within "
            "one agent only: rates differ by provider. Rates used: "
            + ("; ".join(_rates.label(e) for e in used.values()) or "none") + ".")
    if missing:
        text += (f" {missing} job(s) have no cost-weighted value (no matching rate, no valid input and cached "
                 "counts, an unpriced rate such as Helium's, or a Dec 15-16 row whose input does not include cached input); rates and defaults are in scripts/chores/_rates.py and the rates option overrides "
                 "them.")
    partial = sum(1 for r in jobs if r.get(_WEIGHTED) is not None and r.get(_WEIGHTED_OUT) is None)
    if partial:
        text += (f" {partial} job(s) have no cost-weighted incl. output value (their rate has no output ratio, "
                 "or the row has no output count).")
    return text


# Lock wait joined from bs-cargo and bs-lock rows onto agent job copies (_with_lock_wait).
_LOCK = "_lock_wait_s"
_LOCK_TOOLS = re.compile(r"^(?:bs-cargo|bs-lock)$|^python -m scripts\.chores\.(?:suite|cargo|locking|sdk)$"
                         r"|check_suite|bs_cargo|bs_lock|pre_push_report|sdk_build")
_SLACK_S = 60.0
_LOCK_NOTE = ("Lock wait is the summed wait_s of bs-cargo and bs-lock rows attributed to the job: rows whose "
              "job_id equals the job's job_id or session_id (BS_JOB_ID, or the agent session that ran bs-cargo), "
              "or whose branch ends in the job id (linux/<agent>/<JOB>-r), with the same or no agent. Rows must "
              f"fall inside the job's run (finish minus wall time, plus {_SLACK_S:.0f} s either side) when the "
              "job has a wall time; branch matches always need one. wait_for rows are not lock wait and never count. A job with no attributed rows counts 0 when "
              "its scripts_called shows no locking tool (bs-cargo, bs-lock, check_suite and the like), and is "
              "unknown otherwise.")


def _key(text: Any) -> str:
    return re.sub(r"[^0-9a-z]", "", fold(text))


def _branch_job(branch: str) -> str:
    """linux/opus/GAP11-r -> gap11; linux/astra/AS-99-f -> as99."""
    return _key(re.sub(r"-[A-Za-z]$", "", branch.rsplit("/", 1)[-1]))


def _with_lock_wait(rows: list[dict[str, Any]], receipts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Agent job rows become copies with _LOCK set (see _LOCK_NOTE). receipts are the rows
    before cargo test phases are merged, so both phases' waits count."""
    # wait_for rows also carry wait_s, but it is time spent blocking on a target (a build, a pid, an
    # agy task), not on the heavy lock: counting it would add whole build times as lock wait.
    locks = [r for r in receipts if not _agent_job(r) and r.get("chore_type") != "wait_for"
             and isinstance(r.get("wait_s"), (int, float)) and not isinstance(r.get("wait_s"), bool)]
    out = []
    for row in rows:
        if not _agent_job(row):
            out.append(row)
            continue
        ids = {fold(row.get("job_id")), fold(row.get("session_id"))} - {""}
        try:
            end: datetime | None = _stamp(row["ts"])
        except (KeyError, TypeError, ValueError):
            end = None
        wall = row.get("wall_s")
        start = stop = None
        if end is not None and isinstance(wall, (int, float)):
            start = end - timedelta(seconds=wall + _SLACK_S)
            stop = end + timedelta(seconds=_SLACK_S)
        agent, job = fold(row.get("agent")), _key(row.get("job_id"))
        waits, matched = 0.0, False
        for lock in locks:
            inside = start is not None and _within(lock, start, stop)
            same = fold(lock.get("job_id")) in ids and (start is None or inside)
            branch = (inside and bool(job) and isinstance(lock.get("branch"), str)
                      and _branch_job(lock["branch"]) == job and fold(lock.get("agent")) in {"", agent})
            if same or branch:
                waits += lock["wait_s"]
                matched = True
        called = row.get("scripts_called")
        value: float | None = waits if matched else None
        if not matched and isinstance(called, list) and not any(_LOCK_TOOLS.search(str(c)) for c in called):
            value = 0.0
        out.append(dict(row, **{_LOCK: value}))
    return out


# Agent job medians: name, value of one row, format. Success is a rate, not a median.
# Token measures read _scored(row): transcript_tokens on agy rows that carry it, else tokens.
_MEASURES: list[tuple[str, Callable[[dict[str, Any]], Any], str]] = [
    ("tokens", lambda r: _tokens(_scored(r)), ",.0f"), ("uncached", lambda r: _uncached(_scored(r)), ",.0f"),
    ("cached", lambda r: _usage(r).get("cached"), ",.0f"),
    ("output", lambda r: _usage(r).get("output"), ",.0f"),
    ("turns", lambda r: r.get("turns"), ",.1f"), ("wall_s", lambda r: r.get("wall_s"), ",.1f"),
    ("model_calls", lambda r: r.get("model_calls"), ",.1f"), ("tool_calls", lambda r: r.get("tool_calls"), ",.1f"),
    ("lock_wait_s", lambda r: r.get(_LOCK), ",.1f"),
    ("weighted", lambda r: r.get(_WEIGHTED), ",.0f"),
    ("weighted_out", lambda r: r.get(_WEIGHTED_OUT), ",.0f"),
    ("lead_tokens", _tokens, ",.0f")]
_FORMATS = ({name: fmt for name, _, fmt in _MEASURES}
            | {"success": ".1%", "per_success": ",.0f", "weighted_per_success": ",.0f",
               "weighted_out_per_success": ",.0f"})
_COLUMNS = ([name for name, _, _ in _MEASURES if name not in ("weighted", "weighted_out", "lead_tokens")]
            + ["success", "per_success", "weighted", "weighted_per_success", "weighted_out",
               "weighted_out_per_success", "lead_tokens"])
_DELTAS = ["tokens", "uncached", "turns", "wall_s", "model_calls", "tool_calls", "lock_wait_s", "success",
           "per_success", "weighted", "weighted_per_success", "weighted_out", "weighted_out_per_success"]
# Per-job behaviour counts (MS0c rows; definitions in _behavior.py): name, value of one row, heading.
_BEHAVIOR: list[tuple[str, Callable[[dict[str, Any]], Any], str]] = [
    *((name, (lambda key: lambda r: (r.get("behavior") or {}).get(key))(name), head) for name, head in (
        ("wait_calls", "Wait/poll calls"), ("empty_wait_yields", "Empty wait yields"),
        ("reads_whole", "Whole-file reads"), ("reads_targeted", "Targeted reads"),
        ("build_test_calls", "Build/test calls"), ("orientation_calls", "Orientation calls"))),
    ("cache_miss_full", lambda r: r.get("cache_miss_full"), "Full cache misses"),
    ("compaction_calls", lambda r: r.get("compaction_calls"), "Compactions")]
# Arms whose tokens-per-success ranges share at least this much of the narrower range are inconclusive.
HEAVY_OVERLAP = 0.5
_RANGES = (f"Brackets give 95% ranges. Medians use the distribution-free order-statistic range, success "
           f"uses the Wilson interval, and tokens per success and every delta (except success, which uses "
           f"Newcombe's interval) use a bootstrap of {RESAMPLES} resamples from a fixed seed, so a ledger "
           f"always gives the same report. Fewer than {SMALL} values give no 95% range and show "
           f"[n<{SMALL}]: such a figure is inconclusive, not a result.")


class _Measure(NamedTuple):
    value: float | None
    range: Range | None
    sample: list[Any]


def _numbers(rows: list[dict[str, Any]], value: Callable[[dict[str, Any]], Any]) -> list[float]:
    return [v for v in map(value, rows) if isinstance(v, (int, float)) and not isinstance(v, bool)]


def _pairs(rows: list[dict[str, Any]], value: Callable[[dict[str, Any]], Any] = _tokens) -> list[tuple[Any, bool]]:
    """(tokens, succeeded) of rows with both known: tokens per success uses one set of rows."""
    return [(t, o) for t, o in ((value(r), _outcome(r)) for r in rows) if t is not None and o is not None]


def _per_success(pairs: list[tuple[int, bool]]) -> float | None:
    wins = sum(o for _, o in pairs)
    return sum(t for t, _ in pairs) / wins if wins else None


def _per_success_gap(used: list[tuple[int, bool]], other: list[tuple[int, bool]]) -> float | None:
    a, b = _per_success(used), _per_success(other)
    return None if a is None or b is None else a - b


def _median_gap(used: list[float], other: list[float]) -> float:
    return median(used) - median(other)


def _summary(rows: list[dict[str, Any]]) -> dict[str, _Measure]:
    result = {}
    for name, value, _ in _MEASURES:
        values = _numbers(rows, value)
        result[name] = _Measure(median(values) if values else None, median_range(values), values)
    outcomes = [o for o in map(_outcome, rows) if o is not None]
    result["success"] = _Measure(sum(outcomes) / len(outcomes) if outcomes else None,
                                 wilson(sum(outcomes), len(outcomes)), outcomes)
    pairs = _pairs(rows, lambda r: _tokens(_scored(r)))
    result["per_success"] = _Measure(_per_success(pairs), bootstrap(_per_success, pairs), pairs)
    pairs = _pairs(rows, lambda r: r.get(_WEIGHTED))
    result["weighted_per_success"] = _Measure(_per_success(pairs), bootstrap(_per_success, pairs), pairs)
    pairs = _pairs(rows, lambda r: r.get(_WEIGHTED_OUT))
    result["weighted_out_per_success"] = _Measure(_per_success(pairs), bootstrap(_per_success, pairs), pairs)
    return result


def _span(span: Range | None, n: int, fmt: str) -> str:
    if span:
        return f" [{format(span[0], fmt)} to {format(span[1], fmt)}]"
    return f" [n<{SMALL}]" if n < SMALL else " [no range]"


def _cells(stats: dict[str, _Measure]) -> list[str]:
    return ["—" if m.value is None else format(m.value, _FORMATS[name]) + _span(m.range, len(m.sample), _FORMATS[name])
            for name, m in ((name, stats[name]) for name in _COLUMNS)]


def _difference(name: str, used: dict[str, _Measure], other: dict[str, _Measure]) -> tuple[str, Range | None]:
    """Used minus not used, with its 95% range."""
    a, b = used[name], other[name]
    if a.value is None or b.value is None:
        return "—", None
    gap = a.value - b.value
    if name == "success":
        span = rate_difference(sum(a.sample), len(a.sample), sum(b.sample), len(b.sample))
        if span is None:
            return "—", None
        return f"{gap * 100:+.1f} pp [{span[0] * 100:+.1f} to {span[1] * 100:+.1f}]", span
    if name in ("per_success", "weighted_per_success", "weighted_out_per_success"):
        span = bootstrap(_per_success_gap, a.sample, b.sample)
    else:
        span = bootstrap(_median_gap, a.sample, b.sample)
    fmt = "+" + _FORMATS[name]
    text = format(gap, fmt) + (f" ({gap / b.value:+.1%})" if b.value else "")
    return text + _span(span, min(len(a.sample), len(b.sample)), fmt), span


def _overlap(a: Range | None, b: Range | None) -> float | None:
    """Shared length of two ranges as a share of the narrower one (1.0 when one is a point inside the other)."""
    if not a or not b:
        return None
    shared = min(a[1], b[1]) - max(a[0], b[0])
    if shared < 0:
        return 0.0
    narrow = min(a[1] - a[0], b[1] - b[0])
    return 1.0 if narrow <= 0 else shared / narrow


def _read(used: dict[str, _Measure], other: dict[str, _Measure], spans: dict[str, Range | None]) -> str:
    """Plain reading of tokens per success (the ledger's headline measure) and success."""
    if min(len(used["per_success"].sample), len(other["per_success"].sample)) < SMALL:
        return f"inconclusive: under {SMALL} jobs with tokens and outcome in an arm"
    shared = _overlap(used["per_success"].range, other["per_success"].range)
    if shared is not None and shared >= HEAVY_OVERLAP:
        return f"inconclusive: arm ranges overlap heavily ({shared:.0%} of the narrower range)"
    span = spans["per_success"]
    if span is None:
        return "inconclusive: no range for tokens per success"
    text = ("fewer tokens per success when used" if span[1] < 0 else
            "more tokens per success when used" if span[0] > 0 else
            "inconclusive: tokens per success range includes 0")
    rate = spans["success"]
    if rate and (rate[0] > 0 or rate[1] < 0):
        text += "; success " + ("higher" if rate[0] > 0 else "lower") + " when used"
    return text


_SENSITIVITY_HEADS = ("Median cost-weighted tokens | " + " | ".join(f"at cached {r:.2f}" for r in _rates.SENSITIVITY)
                      + " | Cost-weighted tokens per success | "
                      + " | ".join(f"at cached {r:.2f}" for r in _rates.SENSITIVITY))
_SENSITIVITY_NOTE = ("Cost-weighted tokens (input only, as in the main table) with the cached weight of every "
                     "Codex (model gpt*, agent astra) and Gemini (model gemini*, agent neon) rate set to "
                     + ", ".join(f"{r:.2f}" for r in _rates.SENSITIVITY[:-1]) + f" and {_rates.SENSITIVITY[-1]:.2f}, each provider's other "
                     "weights kept; Claude rows keep their rates. The default columns use the rates named "
                     "above (Codex and Gemini 4: cached 0.05 from the providers' price pages), so they match "
                     "the 0.05 columns unless a rates option changes a Codex or Gemini cached weight. Re-rated "
                     "counts the jobs whose rate was changed and that have a cost-weighted value (rows without "
                     "usable token counts are left out). Figures are point values without ranges.")


def _sensitivity_values(rows: list[dict[str, Any]]) -> list[float | None]:
    """Median and per-success cost-weighted tokens at the default rates, then at each SENSITIVITY weight."""
    getters = [lambda r: r.get(_WEIGHTED)] + [
        (lambda rate: lambda r: (r.get(_SENSITIVE) or {}).get(rate))(rate) for rate in _rates.SENSITIVITY]
    medians = []
    for value in getters:
        values = _numbers(rows, value)
        medians.append(median(values) if values else None)
    return medians + [_per_success(_pairs(rows, value)) for value in getters]


def _sensitivity_cells(rows: list[dict[str, Any]]) -> list[str]:
    re_rated = sum(1 for r in rows if _rates.resensitive(r.get(_RATE)) and r.get(_WEIGHTED) is not None)
    return [str(re_rated)] + ["—" if v is None else format(v, ",.0f") for v in _sensitivity_values(rows)]


# Output/input price ratio the break-even cached rate assumes (Opus/Sonnet 5.5, Gemini 4, gpt-6.3-astra).
_BREAK_EVEN_OUTPUT = 5.0
_CACHE_LABELS = ("cache-sensitive: win@0.05, lose@0.10/0.25", "lose@0.05, win@higher", "flips 0.10→0.25", "stable")
_CACHE_NOTE = (
    "Flip labels each stratum from the sign of its cost-weighted per-success delta (used minus not used, input "
    "only, as in the table) at cached 0.05, 0.10 and 0.25: a win is a negative delta (fewer cost-weighted tokens "
    "per success when used), and anything else, including a tie at exactly 0, is a lose. The label is "
    f"{_CACHE_LABELS[0]} (win at 0.05 only), {_CACHE_LABELS[1]} (lose at 0.05, win at 0.10 and 0.25), "
    f"{_CACHE_LABELS[2]} (the result at 0.25 differs from 0.10, either way) or {_CACHE_LABELS[3]} (the same at "
    "all three). The delta is linear in the cached rate, so it changes sign at most once and exactly one label "
    f"applies. A label from an arm with under {SMALL} jobs with cost-weighted tokens and an outcome adds "
    f"\"inconclusive [n<{SMALL}]\" and is not a result; — means an arm has no per-success figure. Break-even r* is "
    "the cached rate at which the arms cost the same per success including output: r* = -(Δuncached + "
    f"{_BREAK_EVEN_OUTPUT:g}·Δoutput) / Δcached, with each Δ the used-minus-not-used per-success sum (tokens "
    "over the jobs with uncached, cached and output counts and an outcome, divided by their successes; "
    "uncached is input minus cached, so Claude cache writes count at weight 1). It assumes output costs "
    f"{_BREAK_EVEN_OUTPUT:g}x input (the verified ratio for Codex, Gemini 4 and Opus/Sonnet 5.5), so it can "
    "differ from the sign change of the input-only deltas. It is shown only when cached tokens rise "
    "(Δcached > 0): using the tool then wins below r* and loses above it. Otherwise r* is —.")


def _flip_label(gaps: list[float]) -> str:
    """One of _CACHE_LABELS from the per-success deltas at cached 0.05, 0.10 and 0.25 (see _CACHE_NOTE)."""
    low, mid, high = (g < 0 for g in gaps)  # a win is strictly fewer tokens; a tie is a lose
    if low == mid == high:
        return _CACHE_LABELS[3]
    if low and not mid and not high:
        return _CACHE_LABELS[0]
    if not low and mid and high:
        return _CACHE_LABELS[1]
    return _CACHE_LABELS[2]


def _components(rows: list[dict[str, Any]]) -> tuple[float, float, float] | None:
    """Per-success uncached, cached and output tokens (scored counts) over rows with all three and an outcome."""
    sums, wins = [0.0, 0.0, 0.0], 0
    for row in rows:
        usage, outcome = _usage(row), _outcome(row)
        parts = (_uncached(_scored(row)), usage.get("cached"), usage.get("output"))
        if outcome is None or not all(_rates._count(v) for v in parts):
            continue
        sums = [a + b for a, b in zip(sums, parts)]
        wins += outcome
    return (sums[0] / wins, sums[1] / wins, sums[2] / wins) if wins else None


def _break_even(used: list[dict[str, Any]], other: list[dict[str, Any]]) -> str:
    a, b = _components(used), _components(other)
    if a is None or b is None or a[1] - b[1] <= 0:
        return "—"
    uncached, cached, output = (x - y for x, y in zip(a, b))
    return format(round(-(uncached + _BREAK_EVEN_OUTPUT * output) / cached, 3) or 0.0, ".3f")  # no "-0.000"


def _sensitivity_deltas(used: list[dict[str, Any]], other: list[dict[str, Any]]) -> list[str]:
    """Used minus not used of each sensitivity figure, the Flip label and the break-even cached rate."""
    a, b = _sensitivity_values(used), _sensitivity_values(other)
    gaps = [None if x is None or y is None else x - y for x, y in zip(a, b)]
    cells = ["—" if g is None else format(g, "+,.0f") for g in gaps]
    width = 1 + len(_rates.SENSITIVITY)
    at = dict(zip(_rates.SENSITIVITY, gaps[width + 1:]))  # per success at each re-rated weight
    picked = [at.get(rate) for rate in (0.05, 0.10, 0.25)]
    if any(g is None for g in picked):
        flip = "—"
    else:
        flip = _flip_label(picked)  # type: ignore[arg-type]
        counted = min(len(_pairs(group, lambda r: r.get(_WEIGHTED))) for group in (used, other))
        if counted < SMALL:
            flip += f"; inconclusive [n<{SMALL}]"
    return cells + [flip, _break_even(used, other)]


_LEGACY_PATH = re.compile(r"(?:^|[\\/])backlog-wave[\\/]")
_LEGACY_NOTE = ("Legacy logger rows are agent rows written directly by review/backlog-wave/logjob.py before "
                "Stage 0 reached it: a row with legacy_logger true, or one with no scripts_called key at all "
                "whose job_id starts with backlog- and whose log_path lies under a backlog-wave directory. "
                "They lack the Stage 0 fields (scripts_called, model_calls, tool_calls, behaviour), so they "
                "count in Jobs and in the Legacy logger rows column but are left out of every median, range, "
                "success rate, per-success figure, delta, adoption and coverage figure. log_job rows with "
                "scripts_called null (no transcript) are not legacy. The ledger is not changed.")


def _legacy(row: dict[str, Any]) -> bool:
    """A row written by review/backlog-wave/logjob.py, which lacks the Stage 0 fields (see _LEGACY_NOTE)."""
    if row.get("legacy_logger") is True:
        return True
    return ("scripts_called" not in row and str(row.get("job_id") or "").startswith("backlog-")
            and bool(_LEGACY_PATH.search(str(row.get("log_path") or ""))))


def _agent_job(row: dict[str, Any]) -> bool:
    """A model run, as opposed to a bs-cargo or bs-lock command row."""
    return "scripts_called" in row or _tokens(row) is not None


def _duration(text: str) -> timedelta:
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([smhd])\s*", str(text))
    if not match:
        raise ValueError(f"window {text!r}: expected a number and s, m, h or d, such as 4h")
    return timedelta(**{dict(s="seconds", m="minutes", h="hours", d="days")[match[2]]: float(match[1])})


def _bounds(since: str | None, until: str | None, window: str | None) -> tuple[datetime | None, datetime | None]:
    start = _stamp(since) if since else None
    end = _stamp(until) if until else None
    if window:
        if start and end:
            raise ValueError("give at most two of since, until and window")
        if start:
            end = start + _duration(window)
        else:
            end = end or datetime.now(timezone.utc)
            start = end - _duration(window)
    return start, end


def _within(row: dict[str, Any], start: datetime | None, end: datetime | None) -> bool:
    try:
        stamp = _stamp(row["ts"])
    except (KeyError, TypeError, ValueError):
        return False
    return (start is None or stamp >= start) and (end is None or stamp < end)


# Strata labels merged in every rendered grouping (V1b close-out); the ledger keeps what was logged.
# Opus launchers log agent opus for the same Claude Opus runs that newer launchers log as claude, and
# writer jobs are implementation jobs under an older chore_type.
AGENT_STRATA = {"opus": "claude"}
CHORE_STRATA = {"writer": "implementation"}
_STRATA_NOTE = ("Strata labels are normalized for grouping: agent opus counts as claude and chore type writer "
                "as implementation (the usage log is not changed).")


def _agent_key(value: Any) -> str:
    """Folded agent grouping key with AGENT_STRATA applied."""
    agent = fold(value)
    return AGENT_STRATA.get(agent, agent)


def _chore_key(value: Any) -> str:
    """Folded chore type grouping key with CHORE_STRATA applied."""
    kind = fold(value)
    return CHORE_STRATA.get(kind, kind)


def _chore_name(row: dict[str, Any]) -> str:
    """Display name of the row's chore type: the normalized label when CHORE_STRATA renames it."""
    kind = fold(row.get("chore_type"))
    return CHORE_STRATA[kind] if kind in CHORE_STRATA else (row.get("chore_type") or "unknown")


def _stratum(row: dict[str, Any]) -> tuple[str, str]:
    return _chore_key(row.get("chore_type")) or "unknown", _agent_key(row.get("agent")) or "—"


_MEDIAN_HEADS = ("Median tokens | Median uncached | Median cached | Median output | Median turns "
                 "| Median wall (s) | Median model requests | Median tool calls | Median lock wait (s) "
                 "| Success | Tokens per success | Median cost-weighted tokens | Cost-weighted tokens per success "
                 "| Median cost-weighted incl. output | Cost-weighted incl. output per success "
                 "| Median lead-only tokens")
_MEASURE_NOTE = ("Model requests are model_calls (Claude assistant messages, agy planner steps, Codex "
                 "rollout requests) and tool calls are tool_calls, both from the job's transcript; use them "
                 "rather than turns, which is the CLI's own count (1 per agy or Codex job).")
_SOURCE_NOTE = ("Token source: agy (Neon) rows that carry transcript_tokens are scored on it (lead plus swarm "
                "members, summed from the transcripts), because agy's JSON usage covers the swarm lead only; "
                "every other row uses tokens. This applies to the token, uncached, cached and output medians, "
                "tokens per success, the cost-weighted figures and the Read. Median lead-only tokens is the "
                "ledger's tokens field (input plus output) for every row: the lead only on agy rows, the same "
                "as Median tokens elsewhere, and the figure Median tokens showed before MS0f.")
_BEHAVIOR_HEADS = " | ".join(head for _, _, head in _BEHAVIOR)
_BEHAVIOR_NOTE = ("Medians per job over rows that carry the counts (written since MS0c), with the same 95% "
                  "ranges. Definitions are in scripts/chores/_behavior.py: wait/poll calls (sleep, tail -f, "
                  "ScheduleWakeup, manage_task status, swarm_wait, Codex write_stdin ...), empty wait yields "
                  "(a request with no tool call that is then woken by a background task or wake-up), whole-file "
                  "vs targeted reads (offset/limit or line ranges), build/test calls, orientation calls before "
                  "the first edit, full cache misses (at most 5% of 4,096+ input tokens cached, after a "
                  "conversation's first request) and compactions (Codex and Claude; agy logs none).")


def _behavior_cells(group: list[dict[str, Any]]) -> list[str]:
    cells = [str(sum(1 for r in group if isinstance(r.get("behavior"), dict)))]
    for _, value, _ in _BEHAVIOR:
        values = _numbers(group, value)
        cells.append(format(median(values), ",.1f") + _span(median_range(values), len(values), ",.1f")
                     if values else "—")
    return cells


def _window(rows: list[dict[str, Any]], start: datetime | None, end: datetime | None) -> list[str]:
    jobs = [r for r in rows if _agent_job(r) and _within(r, start, end)]
    legacy = sum(map(_legacy, jobs))
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    names: dict[str, str] = {}
    for row in jobs:
        kind, agent = _stratum(row)
        names.setdefault(kind, _chore_name(row))
        groups[(kind, agent)].append(row)
        groups[(kind, "all")].append(row)
        if kind.startswith("writer"):
            groups[("writer-*", agent)].append(row)
            groups[("writer-*", "all")].append(row)
        groups[("all", "all")].append(row)
    names.update({"writer-*": "writer-* (all writer types)", "all": "all agent jobs"})
    span = f"{start.isoformat() if start else 'start of ledger'} to {end.isoformat() if end else 'now'}"
    lines = ["", "## Window", "",
             f"Agent jobs (rows with token counts or scripts_called) from {span}, end exclusive. "
             "Chore types and agents group without regard to case. Tokens are input plus output; uncached "
             "is input minus cached; output already includes reasoning. Tokens per success is the sum of "
             "tokens over jobs with both tokens and a known outcome, divided by those jobs' successes. "
             "Rows that pool agents or chore types mix CLIs whose turns differ in meaning. " + _STRATA_NOTE, "",
             _MEASURE_NOTE + " " + _LOCK_NOTE, "",
             _SOURCE_NOTE, "",
             _LEGACY_NOTE + f" This window has {legacy} legacy logger row(s).", "",
             _weight_note([r for r in jobs if not _legacy(r)]), "",
             _RANGES, "",
             f"| Chore | Agent | Jobs | {_MEDIAN_HEADS} | Legacy logger rows |",
             "|---|---|---:|" + "---:|" * (len(_COLUMNS) + 1)]
    behaviour = ["", "### Window: behaviour per job", "", _BEHAVIOR_NOTE, "",
                 f"| Chore | Agent | Jobs with counts | {_BEHAVIOR_HEADS} |",
                 "|---|---|---:|" + "---:|" * len(_BEHAVIOR)]
    sensitivity = ["", "### Window: cost sensitivity to the cached rate", "", _SENSITIVITY_NOTE, "",
                   f"| Chore | Agent | Jobs | Re-rated | {_SENSITIVITY_HEADS} |",
                   "|---|---|---:|---:|" + "---:|" * 2 * (1 + len(_rates.SENSITIVITY))]
    def order(key: tuple[str, str]) -> tuple[int, str, int, str]:
        kind, agent = key
        return (kind == "all", "~" if kind == "writer-*" else kind, agent == "all", agent)
    for (kind, agent), members in sorted(groups.items(), key=lambda item: order(item[0])):
        if agent == "all" and kind != "all" and len({_agent_key(r.get("agent")) for r in members}) < 2:
            continue  # the single agent row already shows it
        if kind == "writer-*" and len({_chore_key(r.get("chore_type")) for r in members}) < 2:
            continue  # the single writer type row already shows it
        scored = [r for r in members if not _legacy(r)]
        lines.append(f"| {names[kind]} | {agent} | {len(members)} | " + " | ".join(_cells(_summary(scored)))
                     + f" | {len(members) - len(scored)} |")
        behaviour.append(f"| {names[kind]} | {agent} | " + " | ".join(_behavior_cells(scored)) + " |")
        sensitivity.append(f"| {names[kind]} | {agent} | {len(scored)} | "
                           + " | ".join(_sensitivity_cells(scored)) + " |")
    return lines + behaviour + sensitivity


def _load(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    text = str(value)
    if not text.lstrip().startswith(("{", "[")):
        text = Path(value).expanduser().read_text(encoding="utf-8")
    return json.loads(text)


def _commit_date(run: Run, repo: Location, commit: str) -> str | None:
    """Committer date of commit in repo. None when repo lacks it (not fetched, or another
    repository's commit): the stage then shows as pending and the run still succeeds."""
    argv = ["git", "show", "-s", "--format=%cI", "--end-of-options", commit, "--"]
    run.write(f"\n[stage landing] $ {shlex.join(argv)}")
    try:
        out = subprocess.run(argv, cwd=repo, capture_output=True, text=True, timeout=60,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        run.write(str(exc))
        return None
    run.write((out.stdout + out.stderr).rstrip() + f"\n[stage landing] exit {out.returncode}")
    return (out.stdout.strip() or None) if out.returncode == 0 else None


def _stage_list(run: Run, repo: Location, stages: Any) -> list[dict[str, Any]]:
    data = _load(stages)
    if isinstance(data, dict):
        data = data.get("stages")
    if not isinstance(data, list) or not all(isinstance(s, dict) and s.get("stage") is not None for s in data):
        raise ValueError("stages: expected a list of objects with stage, commit, landed_at and marks")
    result = []
    for position, spec in enumerate(data):
        marks = spec.get("marks") or []
        if isinstance(marks, str):
            marks = [marks]
        landed = spec.get("landed_at")
        commit = spec.get("commit")
        unresolved = False
        if not landed and commit:
            landed = _commit_date(run, repo, str(commit))
            unresolved = landed is None
        result.append(dict(spec, marks=[str(m) for m in marks], landed_at=landed, unresolved=unresolved,
                           position=position, start=_stamp(landed) if landed else None))
    result.sort(key=lambda s: (s["start"] is None, s["start"] or datetime.min.replace(tzinfo=timezone.utc)))
    return result


def _uses(row: dict[str, Any], marks: list[str]) -> bool | None:
    called = row.get("scripts_called")
    if not isinstance(called, list):
        return None
    names = {fold(c) for c in called}
    return any(fold(m) in names or any(n.startswith(fold(m) + " ") for n in names) for m in marks)


def _coverage(group: list[dict[str, Any]]) -> str:
    """Jobs with scripts_called (any list, even empty) out of all jobs."""
    known = sum(1 for r in group if isinstance(r.get("scripts_called"), list))
    return f"scripts_called {known}/{len(group)}"


def _adoption(used: int, known: int) -> str:
    if not known:
        return "—"
    span = wilson(used, known)
    return f"{used}/{known} = {used / known:.1%}" + (f" [{span[0]:.1%} to {span[1]:.1%}]" if span else "")


def _staged(run: Run, repo: Location, stages: Any, rows: list[dict[str, Any]],
            start: datetime | None, end: datetime | None) -> list[str]:
    plan = _stage_list(run, repo, stages)
    jobs = [r for r in rows if _agent_job(r) and _within(r, start, end)]
    names: dict[str, str] = {}
    for row in jobs:
        names.setdefault(_stratum(row)[0], _chore_name(row))
    order = "; ".join(f"{s['stage']}" + (f" {s['name']}" if s.get("name") else "")
                      for s in sorted(plan, key=lambda s: s["position"]))
    lines = ["", "## Staged rollout", "",
             "Stages use the final Stage 0 to Stage 12 numbering of [stage-specs.md](../stage-specs.md), which "
             "supersedes earlier orders (including the revised stage order in the ideas ledger); ideas and "
             f"variations: [ideas-ledger.md](ideas-ledger.md). Stage order in this plan file: {order}.", "",
             "Each stage covers agent jobs from its landing until the next stage lands, inside any window. "
             "Rows are per chore type and agent, because CLIs count turns differently and job types differ "
             "by an order of magnitude. Used means scripts_called names one of the stage's marks; unknown "
             "means the row has no scripts_called (older rows, or no transcript). A stage without marks, "
             "such as Stage 0 (measurement), is the baseline and has no used split. Deltas are used minus "
             "not used within one chore type and agent; there is no pooled delta. Tokens per success is "
             "the sum of tokens over jobs with both tokens and a known outcome, divided by their successes. "
             "Pending means the stage has no landing yet; pending (commit not found) means its commit is "
             "not in this repository. Adoption, on the used row, is the share of the stratum's jobs with "
             "scripts_called that called one of the stage's marks (Wilson range); a baseline row shows how "
             "many jobs have scripts_called at all. Read is inconclusive when an arm has under "
             f"{SMALL} jobs, when the arms' tokens-per-success ranges overlap by at least "
             f"{HEAVY_OVERLAP:.0%} of the narrower range, or when the delta's range includes 0. Read uses raw "
             "tokens per success; the cost-weighted columns and deltas sit beside it. " + _STRATA_NOTE, "",
             _MEASURE_NOTE + " " + _LOCK_NOTE, "",
             _SOURCE_NOTE, "",
             _LEGACY_NOTE, "",
             _weight_note([r for r in jobs if not _legacy(r)
                           and any(s["start"] and _within(r, s["start"], None) for s in plan)]), "",
             _RANGES, "",
             f"| Stage | Commit | Landed | Chore | Agent | Group | Jobs | Adoption | {_MEDIAN_HEADS} "
             "| Legacy logger rows | Δ tokens "
             "| Δ uncached | Δ turns | Δ wall (s) | Δ model requests | Δ tool calls | Δ lock wait (s) | Δ success "
             "| Δ tokens per success | Δ cost-weighted tokens | Δ cost-weighted per success "
             "| Δ cost-weighted incl. output | Δ cost-weighted incl. output per success | Read |",
             "|---|---|---|---|---|---|---:|---:|" + "---:|" * (len(_COLUMNS) + 1) + "---:|" * len(_DELTAS) + "---|"]
    behaviour = ["", "### Staged rollout: behaviour per job", "", _BEHAVIOR_NOTE, "",
                 f"| Stage | Chore | Agent | Group | Jobs with counts | {_BEHAVIOR_HEADS} |",
                 "|---|---|---|---|---:|" + "---:|" * len(_BEHAVIOR)]
    width = 2 * (1 + len(_rates.SENSITIVITY))
    sensitivity = ["", "### Staged rollout: cost sensitivity to the cached rate", "", _SENSITIVITY_NOTE + (
                       " Deltas are used minus not used, in the order of the figures (median at the default rates "
                       "and each weight, then per success likewise). " + _CACHE_NOTE), "",
                   f"| Stage | Chore | Agent | Group | Jobs | Re-rated | {_SENSITIVITY_HEADS} | "
                   + " | ".join(["Δ median"] + [f"Δ median at {r:.2f}" for r in _rates.SENSITIVITY]
                                + ["Δ per success"] + [f"Δ per success at {r:.2f}" for r in _rates.SENSITIVITY])
                   + " | Flip | Break-even cached rate r* |",
                   "|---|---|---|---|---:|---:|" + "---:|" * 2 * width + "---|---:|"]
    none = ["—"] * len(_COLUMNS)
    blank = ["—"] * (len(_DELTAS) + 1)
    def line(head: str, kind: str, agent: str, label: str, group: list[Any], cells: list[str], tail: list[str],
             adoption: str = "—", other: list[Any] | None = None, legacy: int | None = None) -> str:
        """group excludes legacy logger rows; legacy counts them (None: no stratum)."""
        if group:  # an empty arm gets no all-dash row; its stratum's other arm shows no deltas
            deltas = (_sensitivity_deltas(group, other) if other
                      else ["—"] * (width + 2))
            sensitivity.append(" | ".join([f"| {stage['stage']}", kind, agent, label, str(len(group))]
                                          + _sensitivity_cells(group) + deltas) + " |")
        if group:
            behaviour.append(" | ".join([f"| {stage['stage']}", kind, agent, label] + _behavior_cells(group)) + " |")
        jobs = len(group) + (legacy or 0)
        return " | ".join([head, kind, agent, label, str(jobs), adoption] + cells
                          + ["—" if legacy is None else str(legacy)] + tail) + " |"
    for i, stage in enumerate(plan):
        landed = stage["landed_at"] or ("pending (commit not found)" if stage["unresolved"] else "pending")
        head = f"| {stage['stage']} | {str(stage.get('commit') or '—')[:12]} | {landed}"
        if stage["start"] is None:
            lines.append(line(head, "—", "—", "—", [], none, blank))
            continue
        later = next((s["start"] for s in plan[i + 1:] if s["start"] and s["start"] > stage["start"]), None)
        members = [r for r in jobs if _within(r, stage["start"], later)]
        run.counts["staged_jobs"] = run.counts.get("staged_jobs", 0) + len(members)
        strata: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for row in members:
            strata[_stratum(row)].append(row)
        if not strata:
            lines.append(line(head, "—", "—", "baseline" if not stage["marks"] else "—", [], none, blank))
        for (kind, agent), whole in sorted(strata.items()):
            group = [r for r in whole if not _legacy(r)]
            if not stage["marks"]:
                lines.append(line(head, names[kind], agent, "baseline", group, _cells(_summary(group)), blank,
                                  _coverage(group), legacy=len(whole) - len(group)))
                continue
            split: dict[bool | None, list[dict[str, Any]]] = {True: [], False: [], None: []}
            old: dict[bool | None, int] = {True: 0, False: 0, None: 0}
            for row in whole:
                arm = _uses(row, stage["marks"])
                if _legacy(row):
                    old[arm] += 1
                else:
                    split[arm].append(row)
            used, other = _summary(split[True]), _summary(split[False])
            tail = blank[:-1] + ["inconclusive: an arm has no jobs"]
            if split[True] and split[False]:
                spans: dict[str, Range | None] = {}
                texts = []
                for name in _DELTAS:
                    text, spans[name] = _difference(name, used, other)
                    texts.append(text)
                tail = texts + [_read(used, other, spans)]
            lines.append(line(head, names[kind], agent, "used", split[True], _cells(used), tail,
                              _adoption(len(split[True]), len(split[True]) + len(split[False])), split[False],
                              old[True]))
            lines.append(line(head, names[kind], agent, "not used", split[False], _cells(other), blank,
                              legacy=old[False]))
            if split[None] or old[None]:
                lines.append(line(head, names[kind], agent, "unknown", split[None], _cells(_summary(split[None])),
                                  blank, legacy=old[None]))
        if not stage["marks"] and len(strata) > 1:
            scored = [r for r in members if not _legacy(r)]
            lines.append(line(head, "all agent jobs", "all", "baseline", scored, _cells(_summary(scored)), blank,
                              _coverage(scored), legacy=len(members) - len(scored)))
    return lines + behaviour + sensitivity


_ARMS = ("yes", "no", "unknown")


def _v1b_bounds(plan: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, datetime | None]:
    """The V1b stage (stage V1b, or the stage whose marks name detach-after) and the next later landing."""
    for i, stage in enumerate(plan):
        if fold(stage["stage"]) == "v1b" or any("detach-after" in fold(m).replace("_", "-") for m in stage["marks"]):
            later = (next((s["start"] for s in plan[i + 1:] if s["start"] and s["start"] > stage["start"]), None)
                     if stage["start"] else None)
            return stage, later
    return None, None


def _detach_adoption(run: Run, plan: list[dict[str, Any]], rows: list[dict[str, Any]],
                     start: datetime | None, end: datetime | None) -> tuple[list[str], dict[str, Any] | None]:
    """The V1b --detach-after adoption section and its per-job payload (None without a V1b stage)."""
    stage, later = _v1b_bounds(plan)
    if stage is None:
        return [], None
    rule = ("V1b jobs are the agent jobs (rows with token counts or scripts_called) logged from the V1b stage's "
            "landing in the stages plan until the next stage lands (end exclusive), inside any window. A job "
            "used --detach-after when a shell command it executed (from its transcript, not prompt text) "
            "invokes bs-cargo with --detach-after; not used means its transcript was read and no bs-cargo "
            "command had the flag (split by whether it ran bs-cargo at all); unknown means no readable "
            "transcript. bs-cargo calls are cargo runs (test, clippy, build or check), including through a "
            "shell variable assigned to bs-cargo in the same command; --help and wait-for are counted "
            "apart. Transcripts come from source_files (absolute, runs/<JOB>/..., or bare names under "
            "the wave-logs root or its runs/; a directory means its agent-output.json), then log_path; a CLI "
            "result file leads to its session transcript (see scripts/chores/_adoption.py). Agents and chore "
            "types are normalized as elsewhere. Legacy logger rows are included: adoption needs only the "
            "transcript.")
    lines = ["", "## V1b --detach-after adoption (from transcripts)", "", rule, ""]
    payload: dict[str, Any] = dict(stage=str(stage["stage"]), rule=rule, landed_at=stage["landed_at"],
                                   until=later.isoformat() if later else None, jobs=[])
    if stage["start"] is None:
        lines.append("The V1b stage has no landing yet (pending), so there are no V1b jobs.")
        return lines, payload
    jobs = [r for r in rows if _agent_job(r) and _within(r, stage["start"], later) and _within(r, start, end)]
    results = []
    for row in sorted(jobs, key=lambda r: str(r.get("ts"))):
        found = _transcript_adoption.job(row)
        kind, agent = _stratum(row)
        results.append(dict(job=row.get("job_id"), ts=row.get("ts"), agent=agent, chore_type=_chore_name(row),
                            raw_agent=row.get("agent"), raw_chore_type=row.get("chore_type"),
                            transcript=found["transcripts"][0] if len(found["transcripts"]) == 1
                            else (found["transcripts"] or None),
                            source=found["sources"][0] if len(found["sources"]) == 1 else (found["sources"] or None),
                            bs_cargo_calls=found["bs_cargo_calls"], detach_after_calls=found["detach_after_calls"],
                            bs_cargo_other_calls=found["bs_cargo_other_calls"], adopted=found["adopted"]))
    payload["jobs"] = results
    tally = {arm: sum(1 for r in results if r["adopted"] == arm) for arm in _ARMS}
    payload["totals"] = dict(jobs=len(results), used=tally["yes"], not_used=tally["no"], unknown=tally["unknown"],
                             bs_cargo_calls=sum(r["bs_cargo_calls"] or 0 for r in results),
                             detach_after_calls=sum(r["detach_after_calls"] or 0 for r in results),
                             bs_cargo_other_calls=sum(r["bs_cargo_other_calls"] or 0 for r in results))
    run.counts.update(v1b_jobs=len(results), v1b_detach_used=tally["yes"], v1b_detach_not_used=tally["no"],
                      v1b_detach_unknown=tally["unknown"])
    span = f"{stage['landed_at']} to {later.isoformat() if later else 'now'}"
    lines += [f"V1b window: {span}. Jobs: {len(results)}; used: {tally['yes']}; not used: {tally['no']}; "
              f"unknown (no transcript): {tally['unknown']}. bs-cargo calls: {payload['totals']['bs_cargo_calls']}, "
              f"of which with --detach-after: {payload['totals']['detach_after_calls']}. Other bs-cargo "
              f"invocations (--help, wait-for; not cargo runs): {payload['totals']['bs_cargo_other_calls']}.", ""]

    def table(title: str, key: Callable[[dict[str, Any]], str]) -> list[str]:
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for result in results:
            groups[key(result)].append(result)
        out = [f"### V1b --detach-after adoption by {title}", "",
               f"| {title.capitalize()} | Jobs | Used | Not used (ran bs-cargo) | Not used (no bs-cargo) | Unknown "
               "| Adoption of known | bs-cargo calls | with --detach-after | without |",
               "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for name, group in sorted(groups.items()) + [("all", results)]:
            used = sum(1 for r in group if r["adopted"] == "yes")
            plain = sum(1 for r in group if r["adopted"] == "no" and r["bs_cargo_calls"])
            none = sum(1 for r in group if r["adopted"] == "no" and not r["bs_cargo_calls"])
            unknown = sum(1 for r in group if r["adopted"] == "unknown")
            calls = sum(r["bs_cargo_calls"] or 0 for r in group)
            detach = sum(r["detach_after_calls"] or 0 for r in group)
            out.append(f"| {name} | {len(group)} | {used} | {plain} | {none} | {unknown} | "
                       f"{_adoption(used, used + plain + none)} | {calls} | {detach} | {calls - detach} |")
        return out + [""]

    lines += (table("agent", lambda r: r["agent"]) + table("chore type", lambda r: r["chore_type"])
              + table("agent and chore type", lambda r: f"{r['agent']} / {r['chore_type']}"))
    return lines[:-1], payload



_EFFORT_ORDER = ("none", "low", "medium", "high", "xhigh", "max", "ultra", "persistent", "provider default",
                 "mixed", "unknown")


def _p90(values: list[float]) -> float | None:
    """Nearest-rank 90th percentile."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.9 * len(ordered)) - 1)]


def _effort_speed(rows: list[dict[str, Any]], start: datetime | None, end: datetime | None,
                  windowed: bool) -> list[str]:
    """Stage 12 section: agent jobs by chore type, agent and effort, with median and P90 wall_s and
    full cache misses. Effort is the row's logged effort (rows logged since Stage 12), else the effort
    suffix of its model, else the job transcript, else unknown. Legacy logger rows are left out, as in the other window tables."""
    jobs = [r for r in rows if _agent_job(r) and not _legacy(r) and (not windowed or _within(r, start, end))]
    effort_cache: dict[tuple[str, str], str | None] = {}
    groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in jobs:
        kind, agent = _stratum(row)
        effort = _effort.row_effort(row)
        if effort == "unknown":
            effort = _effort.backfill_effort(row, effort_cache) or "unknown"
        groups[(kind, agent, effort)].append(row)
        groups[(kind, agent, "all")].append(row)
    span = (f" from {start.isoformat() if start else 'start of ledger'} to {end.isoformat() if end else 'now'}, end exclusive"
            if windowed else " over the whole ledger")
    lines = ["", "## Effort and speed (Stage 12)", "",
             f"Agent jobs{span}, grouped by chore type, agent and reasoning effort. Effort is the row's logged "
             "effort field (written by log_job since Stage 12: --effort or BS_EFFORT, else the model suffix, else "
             "the Claude session, Codex rollout or agy model in the job's transcript), else the effort suffix of "
             "the row's model (older rows), else the effort recorded in the job's transcript (older rows, found by "
             "the row's session_id or log_path), else unknown. Median wall (s) and P90 wall (s) (nearest rank) cover "
             "jobs with wall_s. Full cache misses sums cache_miss_full over jobs that carry it; misses per job "
             "divides by those jobs; jobs with a miss counts jobs with cache_miss_full above 0.", "",
             "| Chore | Agent | Effort | Jobs | Median wall (s) | P90 wall (s) | Jobs with cache-miss counts "
             "| Full cache misses | Misses per job | Jobs with a miss |",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    def order(key):
        kind, agent, effort = key
        rank = _EFFORT_ORDER.index(effort) if effort in _EFFORT_ORDER else len(_EFFORT_ORDER)
        return (kind, agent, effort == "all", rank, effort)
    for (kind, agent, effort), members in sorted(groups.items(), key=lambda item: order(item[0])):
        wall = [float(r["wall_s"]) for r in members if isinstance(r.get("wall_s"), (int, float))
                and not isinstance(r.get("wall_s"), bool)]
        misses = [r["cache_miss_full"] for r in members if isinstance(r.get("cache_miss_full"), (int, float))
                  and not isinstance(r.get("cache_miss_full"), bool)]
        lines.append(f"| {kind} | {agent} | {effort} | {len(members)} | "
                     f"{format(median(wall), ',.1f') if wall else '—'} | "
                     f"{format(_p90(wall), ',.1f') if wall else '—'} | {len(misses)} | "
                     f"{format(sum(misses), ',d') if misses else '—'} | "
                     f"{format(sum(misses) / len(misses), ',.2f') if misses else '—'} | "
                     f"{sum(1 for m in misses if m > 0) if misses else '—'} |")
    return lines

@header("Counts included runs, chore types, known landing dates and archived duplicates, plus window_jobs, "
        "window_legacy_logger (legacy logger rows among window_jobs) and staged_jobs when those sections are "
        "requested, and v1b_jobs, v1b_detach_used, v1b_detach_not_used and v1b_detach_unknown when stages has a "
        "V1b stage. Key lines give the report.",
        target="Read " + LIVE_TARGET, repo="Broadsword checkout for git log.",
        landed="Override chore types with ISO dates or timestamps in a JSON object or JSON file.",
        output="Markdown destination.",
        since="Window start (ISO date or timestamp, naive means UTC). Adds a Window section with medians "
        "by chore type and agent with 95% ranges, and limits the Staged rollout section.",
        until="Window end, exclusive. Same format as since.",
        window="Window length such as 4h, 90m or 1d. Counts back from until (default now), or forward from since.",
        stages="Staged rollout plan: a JSON list, or an object with a stages list, inline or in a file. "
        "Each stage has stage, commit, landed_at (defaults to the commit date in repo) and marks: "
        "scripts_called names (such as find-repeats or python -m scripts.chores.ci) that show a job used it. "
        "No marks makes a baseline row. Rows are per chore type and agent, with 95% ranges, "
        "tokens per success and a plain reading; an unresolvable commit shows as pending.",
        rates="Cost-weighted token rates (Window and Staged rollout): a JSON list, or an object with a rates "
        "list, inline or in a file. Each rate has model (prefix) and/or agent, cached (weight of cached "
        "input, such as 0.05), optional cache_write and output weights, and source. output is the output/input "
        "price ratio used only by the incl.-output figures. They take precedence over the defaults in "
        "scripts/chores/_rates.py.",
        detach_adoption_json="V1b close-out: write the per-job bs-cargo --detach-after adoption (job, agent, "
        "chore_type, transcript, bs_cargo_calls (cargo runs), detach_after_calls, bs_cargo_other_calls "
        "(--help, wait-for), adopted yes/no/unknown) to this JSON file. "
        "Needs stages with a V1b stage (stage V1b, or marks naming detach-after); the scoreboard then also renders "
        "a V1b --detach-after adoption section from the jobs' transcripts.",
        log_dir=LOG_HELP)
def scoreboard(*, target: Location | None = None, repo: Location = ".",
               landed: dict[str, str] | Location | None = None, output: Location = REVIEW + "/feed/scoreboard.md",
               since: str | None = None, until: str | None = None, window: str | None = None,
               stages: list[Any] | dict[str, Any] | Location | None = None,
               rates: list[Any] | dict[str, Any] | Location | None = None,
               detach_adoption_json: Location | None = None,
               log_dir: Location | None = None) -> ChoreResult:
    """Report runs, median seconds and tokens, and success rates before and after each module landed.
    Optional sections summarize agent jobs over a time window and per rollout stage."""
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
        receipts = _deduplicate(raw)
        rows = _runs(receipts)
        folded = Folded()
        for row in rows:
            folded.add(_chore_name(row), row)
        groups = folded.shown()
        duplicates = len(raw) - len(receipts)
        run.counts.update(runs=len(rows), types=len(groups), landed=0, duplicates=duplicates)
        lines = ["# Chore scoreboard", "",
                 "After includes the first module commit’s author date or supplied landing timestamp. Naive dates use UTC. "
                 "Unsplit means no known landing date. Cargo test phases sharing a log count once with combined wall time.",
                 "Tokens are input plus output. Medians omit missing measurements. Success counts pass, success or ok "
                 "with no failing exit. CHANGES and BLOCKED count as unsuccessful. Unknown outcomes are omitted.",
                 f"Excluded {duplicates} backfill copies by path or SHA-256. The ledger is unchanged. " + _STRATA_NOTE, "",
                 "| Chore | Landed | Period | Runs | Median wall (s) | Median tokens | Success |",
                 "|---|---|---|---:|---:|---:|---:|"]
        overrides = {fold(k): v for k, v in (landed or {}).items()}
        for kind, jobs in sorted(groups.items()):
            date = _landing(run, repo, fold(kind), overrides)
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
        start, end = _bounds(since, until, window)
        if since or until or window or stages is not None:
            rows = _with_weights(_with_lock_wait(rows, receipts), _rates.rate_table(rates))
        if since or until or window:
            lines += _window(rows, start, end)
            run.counts["window_jobs"] = sum(1 for r in rows if _agent_job(r) and _within(r, start, end))
            run.counts["window_legacy_logger"] = sum(1 for r in rows if _agent_job(r) and _within(r, start, end)
                                                     and _legacy(r))
        adoption = None
        if stages is not None:
            lines += _staged(run, repo, stages, rows, start, end)
            section, adoption = _detach_adoption(run, _stage_list(run, repo, stages), rows, start, end)
            lines += section
        lines += _effort_speed(rows, start, end, bool(since or until or window))
        if detach_adoption_json is not None:
            if adoption is None:
                raise ValueError("detach_adoption_json needs stages with a V1b stage (stage V1b, or marks "
                                 "naming detach-after)")
            path = Path(detach_adoption_json).expanduser()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(adoption, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            run.write(f"V1b --detach-after adoption: {path}")
        report(run, output, lines)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        run.fail("scoreboard", str(exc))
    return run.finish(f"{run.counts.get('runs', 0)} runs | {run.counts.get('types', 0)} chore types")


if __name__ == "__main__":
    cli(scoreboard)
