"""Stage 9: cache-miss diagnosis (read-only).

cache_report(job | session_log) lists every model request in a job's session log with its timestamp,
the gap since the previous request, input / cached / uncached tokens, whether the logged prefix
(system prompt, tools, model) changed, and the type of event that preceded it. It marks full cache
misses and classifies each one as prefix-change, idle-gap or unknown.

Definitions
- Request: Claude Code assistant message (one per distinct message.id; input = input + cache
  creation + cache read, cached = cache read), agy PLANNER_RESPONSE step (input = input_tokens +
  cache_read_tokens, cached = cache_read_tokens), Codex token_usage_record (input = input_tokens,
  cached = cached_input_tokens). Codex compaction calls are left out and a compacted event starts a
  new cache epoch.
- Full cache miss: a request after the first cached request of its epoch whose input is at least
  4,096 tokens and whose cached tokens are 0. Near miss (reported separately): cached tokens above 0
  but at most 5% of input (the Stage 0 cache_miss_full rule also counts these).
- Prefix changed: true when a logged prefix marker differs from the previous request: Claude
  api-request shapeHash (hash of system prompt and tools), model name, or a compaction between the
  requests; Codex model, turn_context comp_hash, a new additional_tools item or a compaction; agy
  model name (agy logs no system/tools hash, so agy prefix changes other than model switches cannot
  be seen). None when nothing comparable is logged.
- Preceding event, from the records between the previous request and this one:
  bg_notification (agy SYSTEM_MESSAGE about a background task, or a Claude task notification),
  lock_wait (a background notification or tool result that mentions waiting on a lock),
  wait_yield (the previous request ended its turn with no tool call and nothing woke it but time),
  user_message (a new user prompt), long_tool (a normal tool result after a gap of at least
  --long-tool seconds), normal_call (anything else).
- Classification of a full miss: prefix-change when the prefix changed; else idle-gap when the gap is
  at least --idle-gap seconds (default 60); else unknown.

CLI: python3 -m scripts.chores.cache_report [JOB ...] [--stage5-6] [--waves RE] [--recent N] [--since ISO]
     [--requests] [--idle-gap S] [--long-tool S] [--json] [--markdown] [--writes]

--writes (opt-in, read-only): adds a cache read/write section. Cache reads are the cached tokens of each
request. Cache writes are the logged write counters: Claude cache_creation_input_tokens (split into the
5-minute and 1-hour tiers when cache_creation is logged) and Codex cache_write_input_tokens. agy logs no
write counter, so for agy the write is estimated: the growth of cache reads from this request to the next
one in the same epoch (next cached - this cached, not below 0), capped at this request's uncached input;
None when there is no next request or the next request is a full miss. Between consecutive requests in a
session it flags:
- prefix-change: a logged prefix marker changed (as in the diagnosis above).
- marker-dropped: the cache read fell well below the previous request's cache read plus its uncached input
  (below DROP_SHARE of it, and by at least MIN_INPUT tokens) while no logged prefix marker changed. The
  previous prompt was not read back although nothing logged says the prompt prefix changed, which is what a
  dropped cache marker or an unlogged prefix change looks like. marker-dropped requests are split by gap:
  short-gap (below --idle-gap) or after-idle-gap.
- partial-reread: the cache read fell below the previous cache read by at least MIN_INPUT tokens, but not
  enough to count as marker-dropped.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import statistics
import sys
from typing import Any

from .stale import Resolver, select_jobs, _family_from_model

MIN_INPUT = 4096
NEAR_MISS_SHARE = 0.05
GAP_BUCKETS = [0, 30, 60, 90, 120, 150, 180, 240, 300, 600]
DROP_SHARE = 0.5
LOCK_RE = re.compile(r"\.lock\b|\bflock\b|waiting (?:for|on) (?:the |a )?(?:heavy[- ]build |build )?lock|lock wait [1-9]",
                     re.IGNORECASE)


def _int(x: Any) -> int:
    return int(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else 0


def _rows(path: Path) -> list[dict[str, Any]]:
    out = []
    with open(path, errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                out.append(e)
    return out


def _ts(s: Any) -> float | None:
    if not isinstance(s, str) or not s:
        return None
    from datetime import datetime
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _text(c: Any) -> str:
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(_text(b.get("text", b.get("content", ""))) if isinstance(b, dict) else str(b) for b in c)
    if isinstance(c, dict):
        return json.dumps(c)
    return ""


def _finish(reqs: list[dict[str, Any]], *, idle_gap: float) -> dict[str, Any]:
    """Fill gap, miss flags and classification."""
    cached_seen = False
    misses = []
    for i, q in enumerate(reqs):
        prev = reqs[i - 1] if i else None
        if q.get("new_epoch"):
            cached_seen = False
        q["gap_s"] = (round(q["t"] - prev["t"], 1)
                      if prev is not None and q.get("t") is not None and prev.get("t") is not None else None)
        q["index"] = i + 1
        q["uncached_tokens"] = max(0, q["input_tokens"] - q["cached_tokens"])
        full = bool(prev is not None and cached_seen and q["input_tokens"] >= MIN_INPUT and q["cached_tokens"] == 0)
        near = bool(prev is not None and cached_seen and q["input_tokens"] >= MIN_INPUT and 0 < q["cached_tokens"]
                    <= NEAR_MISS_SHARE * q["input_tokens"])
        q["full_miss"] = full
        q["near_miss"] = near
        q["classification"] = None
        if full:
            if q.get("prefix_changed"):
                q["classification"] = "prefix-change"
            elif q["gap_s"] is not None and q["gap_s"] >= idle_gap:
                q["classification"] = "idle-gap"
            else:
                q["classification"] = "unknown"
            misses.append(q)
        if q["cached_tokens"] > 0:
            cached_seen = True
    return {"misses": misses}


# ---------------------------------------------------------------- parsers

def _event_from(between: list[dict[str, Any]], prev_tools: bool, gap: float | None, long_tool: float) -> tuple[str, str | None]:
    """Preceding event type and a short detail."""
    sys_texts = [b["text"] for b in between if b["kind"] == "system"]
    if sys_texts:
        t = sys_texts[-1]
        detail = ("still running" if "still running" in t else "finished" if "finished" in t else None)
        if any(LOCK_RE.search(x) for x in sys_texts):
            return "lock_wait", detail
        return "bg_notification", detail
    if any(b["kind"] == "user" for b in between):
        return "user_message", None
    if any(b["kind"] == "compact" for b in between):
        return "compaction", None
    if not prev_tools:
        return "wait_yield", None
    results = " ".join(b["text"] for b in between if b["kind"] == "tool")
    if results and LOCK_RE.search(results) and gap is not None and gap >= long_tool:
        return "lock_wait", None
    if gap is not None and gap >= long_tool:
        return "long_tool", None
    return "normal_call", None


def scan_agy(path: Path, *, long_tool: float) -> dict[str, Any]:
    rows = _rows(path)
    reqs: list[dict[str, Any]] = []
    between: list[dict[str, Any]] = []
    prev_tools = True
    model = None
    for e in rows:
        t = e.get("type")
        if t == "PLANNER_RESPONSE":
            m = e.get("model") or model
            model = m
            reqs.append({"timestamp": e.get("created_at"), "t": _ts(e.get("created_at")),
                         "input_tokens": _int(e.get("input_tokens")) + _int(e.get("cache_read_tokens")),
                         "cached_tokens": _int(e.get("cache_read_tokens")), "model": m, "_between": between,
                         "_prev_tools": prev_tools,
                         "cache_write_tokens": (_int(e["cache_write_tokens"]) if e.get("cache_write_tokens") is not None else None),
                         "cache_write_source": "logged" if e.get("cache_write_tokens") is not None else "not logged"})
            prev_tools = bool(e.get("tool_calls"))
            between = []
        elif t == "SYSTEM_MESSAGE":
            between.append({"kind": "system", "text": _text(e.get("content"))})
        elif t in ("GENERIC", "ERROR_MESSAGE"):
            between.append({"kind": "tool", "text": _text(e.get("content"))})
        elif t == "USER_INPUT" and reqs:
            between.append({"kind": "user", "text": ""})
    for i, q in enumerate(reqs):
        b = q.pop("_between")
        pt = q.pop("_prev_tools")
        gap = (q["t"] - reqs[i - 1]["t"]) if i and q["t"] is not None and reqs[i - 1]["t"] is not None else None
        q["preceding_event"], q["event_detail"] = ("start", None) if i == 0 else _event_from(b, pt, gap, long_tool)
        if i and q["model"] and reqs[i - 1]["model"]:
            q["prefix_changed"] = q["model"] != reqs[i - 1]["model"]
        else:
            q["prefix_changed"] = None if i else False
        q["prefix_source"] = "model name only (agy logs no system/tools hash)"
    return {"provider": "agy", "model": model, "requests_detail": reqs}


def scan_claude(path: Path, *, long_tool: float) -> dict[str, Any]:
    rows = _rows(path)
    reqs: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    between: list[dict[str, Any]] = []
    shape: str | None = None
    pending_shape: list[str | None] = []
    compacted = False
    model = None
    for e in rows:
        t = e.get("type")
        if e.get("isSidechain"):
            continue
        if t == "api-request":
            pending_shape.append(e.get("shapeHash"))
            pm = (e.get("params") or {}).get("model") if isinstance(e.get("params"), dict) else None
            if pm:
                model = pm
            continue
        m = e.get("message") if isinstance(e.get("message"), dict) else {}
        if t == "assistant":
            mid = str(m.get("id") or e.get("uuid"))
            u = m.get("usage") if isinstance(m.get("usage"), dict) else {}
            if mid in by_id:
                q = by_id[mid]
            else:
                if pending_shape:  # the latest api-request before this message describes it
                    shape = pending_shape[-1] if pending_shape[-1] is not None else shape
                    pending_shape = []
                q = {"timestamp": e.get("timestamp"), "t": _ts(e.get("timestamp")), "input_tokens": 0,
                     "cached_tokens": 0, "model": m.get("model") or model, "shape": shape, "_between": between,
                     "new_epoch": compacted, "_tools": False}
                compacted = False
                by_id[mid] = q
                reqs.append(q)
                between = []
            q["input_tokens"] = max(q["input_tokens"], sum(_int(u.get(k)) for k in (
                "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")))
            q["cached_tokens"] = max(q["cached_tokens"], _int(u.get("cache_read_input_tokens")))
            if u.get("cache_creation_input_tokens") is not None:
                q["cache_write_tokens"] = max(q.get("cache_write_tokens") or 0, _int(u.get("cache_creation_input_tokens")))
                q["cache_write_source"] = "logged"
                cc = u.get("cache_creation")
                if isinstance(cc, dict):
                    q["cache_write_5m_tokens"] = max(q.get("cache_write_5m_tokens") or 0,
                                                    _int(cc.get("ephemeral_5m_input_tokens")))
                    q["cache_write_1h_tokens"] = max(q.get("cache_write_1h_tokens") or 0,
                                                    _int(cc.get("ephemeral_1h_input_tokens")))
            content = m.get("content")
            if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_use" for b in content):
                q["_tools"] = True
            continue
        if t == "system" and e.get("subtype") == "compact_boundary":
            compacted = True
            between.append({"kind": "compact", "text": ""})
            continue
        if t == "user":
            content = m.get("content")
            txt = _text(content)
            is_result = isinstance(content, list) and any(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in content)
            if e.get("isCompactSummary"):
                continue
            if "task-notification" in txt:
                between.append({"kind": "system", "text": txt})
            elif is_result:
                between.append({"kind": "tool", "text": txt})
            elif reqs:
                between.append({"kind": "user", "text": txt})
    prev_tools = True
    for i, q in enumerate(reqs):
        b = q.pop("_between")
        gap = (q["t"] - reqs[i - 1]["t"]) if i and q["t"] is not None and reqs[i - 1]["t"] is not None else None
        q["preceding_event"], q["event_detail"] = ("start", None) if i == 0 else _event_from(b, prev_tools, gap, long_tool)
        prev_tools = q.pop("_tools")
        if i == 0:
            q["prefix_changed"] = False
        elif q.get("new_epoch"):
            q["prefix_changed"] = True
        else:
            a, c = reqs[i - 1].get("shape"), q.get("shape")
            if a and c:
                q["prefix_changed"] = a != c or (q.get("model") != reqs[i - 1].get("model"))
            elif q.get("model") and reqs[i - 1].get("model"):
                q["prefix_changed"] = q["model"] != reqs[i - 1]["model"]
            else:
                q["prefix_changed"] = None
        q["prefix_source"] = "api-request shapeHash (system + tools)" if q.get("shape") else "model name only"
    return {"provider": "claude", "model": model, "requests_detail": reqs}


def scan_codex(path: Path, *, long_tool: float) -> dict[str, Any]:
    rows = _rows(path)
    reqs: list[dict[str, Any]] = []
    between: list[dict[str, Any]] = []
    model = None
    comp_hash = None
    call_ids: set[str] = set()
    comp_call_ids: set[str] = set()
    for e in rows:
        if e.get("type") == "compacted":
            pl = e.get("payload") if isinstance(e.get("payload"), dict) else {}
            if pl.get("compaction_response_id"):
                comp_call_ids.add(str(pl["compaction_response_id"]))
    compacted = False
    tools_added = False
    for e in rows:
        t = e.get("type")
        pl = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        if t == "turn_context":
            model = pl.get("model") or model
            comp_hash = pl.get("comp_hash") or comp_hash
        elif t == "token_usage_record":
            rid = str(pl.get("response_id") or e.get("ordinal"))
            if rid in call_ids:
                continue
            call_ids.add(rid)
            if rid in comp_call_ids:
                continue
            u = pl.get("usage") if isinstance(pl.get("usage"), dict) else {}
            reqs.append({"timestamp": e.get("timestamp"), "t": _ts(e.get("timestamp")),
                         "input_tokens": _int(u.get("input_tokens")), "cached_tokens": _int(u.get("cached_input_tokens")),
                         "model": model, "comp_hash": comp_hash, "_between": between, "_tools_added": tools_added,
                         "new_epoch": compacted,
                         "cache_write_tokens": (_int(u["cache_write_input_tokens"])
                                                if u.get("cache_write_input_tokens") is not None else None),
                         "cache_write_source": ("logged" if u.get("cache_write_input_tokens") is not None
                                                else "not logged")})
            between, compacted, tools_added = [], False, False
        elif t == "compacted":
            compacted = True
            between.append({"kind": "compact", "text": ""})
        elif t == "response_item":
            pt = str(pl.get("type", ""))
            if pt == "additional_tools" and reqs:
                tools_added = True
            elif pt.endswith("_output"):
                between.append({"kind": "tool", "text": _text(pl.get("output"))})
            elif pt == "message" and pl.get("role") == "user" and reqs:
                between.append({"kind": "user", "text": _text(pl.get("content"))})
    for i, q in enumerate(reqs):
        b = q.pop("_between")
        added = q.pop("_tools_added")
        gap = (q["t"] - reqs[i - 1]["t"]) if i and q["t"] is not None and reqs[i - 1]["t"] is not None else None
        q["preceding_event"], q["event_detail"] = ("start", None) if i == 0 else _event_from(b, True, gap, long_tool)
        if i == 0:
            q["prefix_changed"] = False
        else:
            p = reqs[i - 1]
            q["prefix_changed"] = bool(q.get("new_epoch") or added
                                       or (q["model"] and p["model"] and q["model"] != p["model"])
                                       or (q["comp_hash"] and p["comp_hash"] and q["comp_hash"] != p["comp_hash"]))
        q["prefix_source"] = "model, turn_context comp_hash, additional_tools, compaction"
    return {"provider": "codex", "model": model, "requests_detail": reqs}


# ---------------------------------------------------------------- cache reads / writes (opt-in --writes)

_WRITE_KEYS = ("cache_write_tokens", "cache_write_source", "cache_write_5m_tokens", "cache_write_1h_tokens",
               "cache_read_tokens", "cache_flag", "cache_flag_detail")


def writes_detail(reqs: list[dict[str, Any]], *, idle_gap: float) -> dict[str, Any]:
    """Per-request cache reads, cache writes and consecutive-call flags. Does not change the diagnosis."""
    cached_seen = False
    for i, q in enumerate(reqs):
        q.setdefault("cache_write_tokens", None)
        q.setdefault("cache_write_source", "not logged")
        q["cache_read_tokens"] = q["cached_tokens"]
        if q["cache_write_tokens"] is None:
            nxt = reqs[i + 1] if i + 1 < len(reqs) else None
            if nxt is not None and not nxt.get("new_epoch") and not nxt["full_miss"]:
                grown = max(0, nxt["cached_tokens"] - q["cached_tokens"])
                q["cache_write_tokens"] = min(grown, q["uncached_tokens"])
                q["cache_write_source"] = "estimated from next request's cache read"
            else:
                q["cache_write_source"] = "not logged, not estimable"
        q["cache_flag"] = None
        q["cache_flag_detail"] = None
        if q.get("new_epoch"):
            cached_seen = False
        if i == 0 or q.get("new_epoch"):
            if q["cached_tokens"] > 0:
                cached_seen = True
            continue
        prev = reqs[i - 1]
        seen_before = cached_seen
        if q["cached_tokens"] > 0:
            cached_seen = True
        if q.get("prefix_changed"):
            q["cache_flag"] = "prefix-change"
            continue
        expected = prev["cached_tokens"] + prev["uncached_tokens"]
        drop = expected - q["cached_tokens"]
        if seen_before and expected >= MIN_INPUT and drop >= MIN_INPUT \
                and q["cached_tokens"] < DROP_SHARE * expected:
            q["cache_flag"] = "marker-dropped"
            q["cache_flag_detail"] = ("after-idle-gap" if q["gap_s"] is not None and q["gap_s"] >= idle_gap
                                      else "short-gap")
        elif prev["cached_tokens"] - q["cached_tokens"] >= MIN_INPUT:
            q["cache_flag"] = "partial-reread"
    logged = all(q["cache_write_source"] == "logged" for q in reqs) if reqs else False
    flags = [q for q in reqs if q["cache_flag"]]
    return {
        "cache_read_tokens": sum(q["cache_read_tokens"] for q in reqs),
        "cache_write_tokens": sum(q["cache_write_tokens"] or 0 for q in reqs),
        "cache_write_known_requests": sum(1 for q in reqs if q["cache_write_tokens"] is not None),
        "cache_write_logged": logged,
        "cache_write_5m_tokens": sum(q.get("cache_write_5m_tokens") or 0 for q in reqs),
        "cache_write_1h_tokens": sum(q.get("cache_write_1h_tokens") or 0 for q in reqs),
        "flags": {f: sum(1 for q in flags if q["cache_flag"] == f)
                  for f in ("prefix-change", "marker-dropped", "partial-reread")},
        "marker_dropped_by_gap": {g: sum(1 for q in flags if q["cache_flag"] == "marker-dropped"
                                         and q["cache_flag_detail"] == g)
                                  for g in ("short-gap", "after-idle-gap")},
        "marker_dropped_full_misses": sum(1 for q in flags if q["cache_flag"] == "marker-dropped" and q["full_miss"]),
    }


def cache_report(job: str | Path, *, resolver: Resolver | None = None, idle_gap: float = 60.0,
                 long_tool: float = 60.0, writes: bool = False) -> dict[str, Any]:
    """Read-only cache-miss diagnosis for one job id, job .json, or session log path."""
    res = (resolver or Resolver()).resolve(job)
    out: dict[str, Any] = {"job": res.job, "provider": res.provider, "family": res.family,
                           "log": str(res.log) if res.log else None, "ok": False}
    if res.log is None or res.provider not in {"claude", "agy", "codex"}:
        out["reason"] = res.reason or "log missing"
        return out
    try:
        scan = {"claude": scan_claude, "agy": scan_agy, "codex": scan_codex}[res.provider](res.log, long_tool=long_tool)
    except OSError as exc:
        out["reason"] = f"unreadable log: {exc}"
        return out
    reqs = scan["requests_detail"]
    fin = _finish(reqs, idle_gap=idle_gap)
    if not out["family"]:
        out["family"] = _family_from_model(scan.get("model"), res.provider)
    out.update({"ok": True, "provider": scan["provider"], "model": scan.get("model"), "requests": len(reqs),
                "input_tokens": sum(q["input_tokens"] for q in reqs),
                "cached_tokens": sum(q["cached_tokens"] for q in reqs),
                "uncached_tokens": sum(q["uncached_tokens"] for q in reqs),
                "full_misses": len(fin["misses"]),
                "full_miss_uncached_tokens": sum(q["uncached_tokens"] for q in fin["misses"]),
                "near_misses": sum(1 for q in reqs if q["near_miss"]),
                "near_miss_uncached_tokens": sum(q["uncached_tokens"] for q in reqs if q["near_miss"]),
                "by_class": {c: sum(1 for q in fin["misses"] if q["classification"] == c)
                             for c in ("idle-gap", "prefix-change", "unknown")},
                "requests_detail": reqs})
    if writes:  # opt-in for Python callers too
        out["writes"] = writes_detail(reqs, idle_gap=idle_gap)
    else:
        for q in reqs:
            for k in _WRITE_KEYS:
                q.pop(k, None)
    return out


# ---------------------------------------------------------------- aggregation

def _bucket(g: float | None) -> str:
    if g is None:
        return "n/a"
    for lo, hi in zip(GAP_BUCKETS, GAP_BUCKETS[1:]):
        if lo <= g < hi:
            return f"{lo}-{hi}s"
    return f"{GAP_BUCKETS[-1]}s+"


def aggregate(reports: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [r for r in reports if r["ok"]]
    fams: dict[str, dict[str, Any]] = {}
    for r in ok:
        f = r.get("family") or r["provider"]
        d = fams.setdefault(f, {"jobs": 0, "jobs_with_full_miss": 0, "requests": 0, "input_tokens": 0,
                                "cached_tokens": 0, "uncached_tokens": 0, "full_misses": 0,
                                "full_miss_uncached_tokens": 0, "near_misses": 0, "near_miss_uncached_tokens": 0,
                                "by_class": {"idle-gap": 0, "prefix-change": 0, "unknown": 0},
                                "by_event": {}, "miss_gaps_s": [], "events": {}})
        d["jobs"] += 1
        d["jobs_with_full_miss"] += 1 if r["full_misses"] else 0
        for k in ("requests", "input_tokens", "cached_tokens", "uncached_tokens", "full_misses",
                  "full_miss_uncached_tokens", "near_misses", "near_miss_uncached_tokens"):
            d[k] += r[k]
        reqs = r["requests_detail"]
        for i, q in enumerate(reqs):
            if i == 0 or q["gap_s"] is None:
                continue
            ev = q["preceding_event"]
            e = d["events"].setdefault(ev, {"requests": 0, "full_misses": 0, "buckets": {}})
            e["requests"] += 1
            b = e["buckets"].setdefault(_bucket(q["gap_s"]), {"requests": 0, "full_misses": 0, "hit_gaps": [],
                                                             "miss_gaps": []})
            b["requests"] += 1
            if q["full_miss"]:
                e["full_misses"] += 1
                b["full_misses"] += 1
                b["miss_gaps"].append(q["gap_s"])
            elif q["cached_tokens"] > 0:
                b["hit_gaps"].append(q["gap_s"])
        for q in reqs:
            if q["full_miss"]:
                d["by_class"][q["classification"]] += 1
                be = d["by_event"].setdefault(q["preceding_event"], {"full_misses": 0, "uncached_tokens": 0})
                be["full_misses"] += 1
                be["uncached_tokens"] += q["uncached_tokens"]
                if q["gap_s"] is not None:
                    d["miss_gaps_s"].append(q["gap_s"])
    for r in ok:
        w = r.get("writes")
        if not w:
            continue
        f = r.get("family") or r["provider"]
        d = fams[f].setdefault("writes", {"cache_read_tokens": 0, "cache_write_tokens": 0, "cache_write_logged_jobs": 0,
                                          "cache_write_estimated_jobs": 0, "cache_write_5m_tokens": 0,
                                          "cache_write_1h_tokens": 0, "prefix-change": 0, "marker-dropped": 0,
                                          "partial-reread": 0, "marker_dropped_short_gap": 0,
                                          "marker_dropped_after_idle_gap": 0, "marker_dropped_full_misses": 0,
                                          "marker_dropped_by_event": {}})
        for k in ("cache_read_tokens", "cache_write_tokens", "cache_write_5m_tokens", "cache_write_1h_tokens",
                  "marker_dropped_full_misses"):
            d[k] += w[k]
        d["cache_write_logged_jobs" if w["cache_write_logged"] else "cache_write_estimated_jobs"] += 1
        for k in ("prefix-change", "marker-dropped", "partial-reread"):
            d[k] += w["flags"][k]
        d["marker_dropped_short_gap"] += w["marker_dropped_by_gap"]["short-gap"]
        d["marker_dropped_after_idle_gap"] += w["marker_dropped_by_gap"]["after-idle-gap"]
        for q in r["requests_detail"]:
            if q.get("cache_flag") == "marker-dropped":
                ev = q["preceding_event"] + (f" ({q['event_detail']})" if q.get("event_detail") else "")
                b = d["marker_dropped_by_event"].setdefault(ev, {"requests": 0, "full_misses": 0, "uncached_tokens": 0})
                b["requests"] += 1
                b["full_misses"] += 1 if q["full_miss"] else 0
                b["uncached_tokens"] += q["uncached_tokens"]
    for d in fams.values():
        d["cached_share"] = round(d["cached_tokens"] / d["input_tokens"], 4) if d["input_tokens"] else None
        g = sorted(d["miss_gaps_s"])
        d["miss_gap_min_s"] = g[0] if g else None
        d["miss_gap_median_s"] = statistics.median(g) if g else None
        d["miss_gap_max_s"] = g[-1] if g else None
        th = {}
        for ev, e in d["events"].items():
            mg = [x for b in e["buckets"].values() for x in b["miss_gaps"]]
            hg = [x for b in e["buckets"].values() for x in b["hit_gaps"]]
            th[ev] = {"misses": len(mg), "smallest_miss_gap_s": min(mg) if mg else None,
                      "largest_hit_gap_s": max(hg) if hg else None,
                      "hits_at_or_above_smallest_miss_gap": (sum(1 for x in hg if x >= min(mg)) if mg else None)}
        d["thresholds"] = th
    return {"jobs": len(reports), "parsed": len(ok), "by_family": fams}


# ---------------------------------------------------------------- output

def _k(n: Any) -> str:
    if isinstance(n, float):
        return f"{n:,.1f}"
    return f"{n:,}" if isinstance(n, int) else ("-" if n is None else str(n))


def job_text(r: dict[str, Any], requests: bool = False) -> str:
    if not r["ok"]:
        return f"{r['job']}: no report ({r.get('reason')})"
    L = [f"{r['job']} [{r.get('family') or r['provider']}, {r['provider']}] requests {r['requests']} | input "
         f"{_k(r['input_tokens'])} cached {_k(r['cached_tokens'])} | full misses {r['full_misses']} "
         f"({_k(r['full_miss_uncached_tokens'])} uncached) | near misses {r['near_misses']} | "
         + ", ".join(f"{c} {n}" for c, n in r["by_class"].items())]
    for q in r["requests_detail"]:
        if requests or q["full_miss"]:
            L.append(f"  #{q['index']:<4d} {q.get('timestamp') or '-'} gap {_k(q['gap_s']):>8s}s in {_k(q['input_tokens']):>9s} "
                     f"cached {_k(q['cached_tokens']):>9s} prefix_changed {q['prefix_changed']} "
                     f"after {q['preceding_event']}{' (' + q['event_detail'] + ')' if q.get('event_detail') else ''}"
                     f"{'  FULL MISS ' + q['classification'] if q['full_miss'] else ('  near miss' if q['near_miss'] else '')}")
    return "\n".join(L)


def markdown(reports: list[dict[str, Any]], title: str, *, idle_gap: float = 60.0) -> str:
    agg = aggregate(reports)
    labels = [_bucket(b) for b in GAP_BUCKETS[:-1]] + [f"{GAP_BUCKETS[-1]}s+"]
    L = [f"# {title}", "",
         "Read-only diagnosis from `scripts/chores/cache_report.py` (`cache_report`). **Full cache miss**: a request after "
         "the first cached request of its cache epoch with input >= 4,096 tokens and cached tokens = 0. **Near miss**: "
         "cached tokens > 0 but <= 5% of input. **Classification**: `prefix-change` when a logged prefix marker (Claude "
         "`api-request.shapeHash` of system prompt and tools, model name, Codex `comp_hash`/tools/compaction) differs from "
         f"the previous request; otherwise `idle-gap` when the gap since the previous request is >= {idle_gap:g} s; otherwise "
         "`unknown`. agy logs no system/tools hash, so for agy only a model switch shows as a prefix change. "
         "**Preceding event**: `bg_notification` (background task still-running or finished message), `lock_wait` (such a "
         "message or a long tool result mentioning a lock), `wait_yield` (previous turn ended with no tool call), "
         "`user_message`, `long_tool` (normal tool result after >= 60 s), `normal_call`.", "",
         f"Jobs: {agg['jobs']} selected, {agg['parsed']} parsed.", "",
         "## By agent family", "",
         "| Family | Jobs | Jobs with full miss | Requests | Input tokens | Cached share | Full misses | Uncached tokens in full misses | Near misses | idle-gap | prefix-change | unknown | Miss gap min / median / max (s) |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for f, d in sorted(agg["by_family"].items()):
        L.append(f"| {f} | {d['jobs']} | {d['jobs_with_full_miss']} | {_k(d['requests'])} | {_k(d['input_tokens'])} | "
                 f"{d['cached_share']} | {d['full_misses']} | {_k(d['full_miss_uncached_tokens'])} | {d['near_misses']} | "
                 f"{d['by_class']['idle-gap']} | {d['by_class']['prefix-change']} | {d['by_class']['unknown']} | "
                 f"{_k(d['miss_gap_min_s'])} / {_k(d['miss_gap_median_s'])} / {_k(d['miss_gap_max_s'])} |")
    L += ["", "## Full misses by preceding event", "",
          "| Family | Preceding event | Full misses | Uncached tokens |", "|---|---|---:|---:|"]
    for f, d in sorted(agg["by_family"].items()):
        for ev, b in sorted(d["by_event"].items()):
            L.append(f"| {f} | {ev} | {b['full_misses']} | {_k(b['uncached_tokens'])} |")
    L += ["", "## Gap distribution (full misses / requests) by preceding event", ""]
    for f, d in sorted(agg["by_family"].items()):
        L += [f"### {f}", "", "| Preceding event | " + " | ".join(labels) + " |",
              "|---|" + "---:|" * len(labels)]
        for ev, e in sorted(d["events"].items()):
            cells = []
            for lab in labels:
                b = e["buckets"].get(lab)
                cells.append(f"{b['full_misses']}/{b['requests']}" if b else "-")
            L.append(f"| {ev} | " + " | ".join(cells) + " |")
        L.append("")
        L += ["| Preceding event | Full misses | Smallest miss gap (s) | Largest hit gap (s) | Hits at or above smallest miss gap |",
              "|---|---:|---:|---:|---:|"]
        for ev, t in sorted(d["thresholds"].items()):
            L.append(f"| {ev} | {t['misses']} | {_k(t['smallest_miss_gap_s'])} | {_k(t['largest_hit_gap_s'])} | "
                     f"{_k(t['hits_at_or_above_smallest_miss_gap'])} |")
        L.append("")
    L += ["## Every full miss", "",
          "| Job | Family | Request | Gap (s) | Input | Cached | Prefix changed | Preceding event | Class |",
          "|---|---|---:|---:|---:|---:|---|---|---|"]
    for r in reports:
        if not r["ok"]:
            continue
        for q in r["requests_detail"]:
            if q["full_miss"]:
                L.append(f"| {r['job']} | {r.get('family') or r['provider']} | {q['index']} | {_k(q['gap_s'])} | "
                         f"{_k(q['input_tokens'])} | {_k(q['cached_tokens'])} | {q['prefix_changed']} | "
                         f"{q['preceding_event']}{' (' + q['event_detail'] + ')' if q.get('event_detail') else ''} | "
                         f"{q['classification']} |")
    missing = [r for r in reports if not r["ok"]]
    if missing:
        L += ["", "Not parsed: " + ", ".join(f"{r['job']} ({r.get('reason')})" for r in missing)]
    return "\n".join(L) + "\n"


def writes_markdown(reports: list[dict[str, Any]], *, idle_gap: float = 60.0) -> str:
    agg = aggregate(reports)
    L = ["", "## Cache reads and writes (opt-in `--writes`)", "",
         "Read-only. **Cache reads**: cached tokens. **Cache writes**: logged counters (Claude "
         "`cache_creation_input_tokens`, Codex `cache_write_input_tokens`); agy logs none, so its writes are estimated "
         "from the growth of the next request's cache reads. **prefix-change**: a logged prefix marker changed. "
         "**marker-dropped**: the cache read fell below half of the previous request's cache read plus its uncached "
         f"input (by at least {MIN_INPUT:,} tokens) with no logged prefix change; split into short-gap (< {idle_gap:g} s) "
         f"and after-idle-gap (>= {idle_gap:g} s). **partial-reread**: cache reads fell by at least {MIN_INPUT:,} tokens "
         "from the previous request without meeting that test. agy logs no system/tools hash, so for agy a "
         "marker-dropped flag cannot tell a dropped marker from an unlogged prefix change.", "",
         "| Family | Jobs | Cache reads | Cache writes | Write source (jobs logged / estimated) | Claude 5m / 1h writes | prefix-change | marker-dropped | short-gap | after-idle-gap | marker-dropped full misses | partial-reread |",
         "|---|---:|---:|---:|---|---|---:|---:|---:|---:|---:|---:|"]
    for f, d in sorted(agg["by_family"].items()):
        w = d.get("writes")
        if not w:
            continue
        L.append(f"| {f} | {d['jobs']} | {_k(w['cache_read_tokens'])} | {_k(w['cache_write_tokens'])} | "
                 f"{w['cache_write_logged_jobs']} / {w['cache_write_estimated_jobs']} | "
                 f"{_k(w['cache_write_5m_tokens'])} / {_k(w['cache_write_1h_tokens'])} | {w['prefix-change']} | "
                 f"{w['marker-dropped']} | {w['marker_dropped_short_gap']} | {w['marker_dropped_after_idle_gap']} | "
                 f"{w['marker_dropped_full_misses']} | {w['partial-reread']} |")
    L += ["", "### marker-dropped by preceding event", "",
          "| Family | Preceding event | marker-dropped | of which full misses | Uncached tokens |",
          "|---|---|---:|---:|---:|"]
    for f, d in sorted(agg["by_family"].items()):
        for ev, b in sorted((d.get("writes") or {}).get("marker_dropped_by_event", {}).items()):
            L.append(f"| {f} | {ev} | {b['requests']} | {b['full_misses']} | {_k(b['uncached_tokens'])} |")
    L += ["", "### Every prefix-change, marker-dropped or partial-reread", "",
          "| Job | Family | Request | Gap (s) | Input | Cache read | Cache write | Write source | Prev cache read + uncached | Flag | Detail | Preceding event | Full miss |",
          "|---|---|---:|---:|---:|---:|---:|---|---:|---|---|---|---|"]
    for r in reports:
        if not r["ok"]:
            continue
        reqs = r["requests_detail"]
        for i, q in enumerate(reqs):
            if q.get("cache_flag"):
                prev = reqs[i - 1]
                L.append(f"| {r['job']} | {r.get('family') or r['provider']} | {q['index']} | {_k(q['gap_s'])} | "
                         f"{_k(q['input_tokens'])} | {_k(q['cache_read_tokens'])} | {_k(q.get('cache_write_tokens'))} | "
                         f"{q.get('cache_write_source')} | {_k(prev['cached_tokens'] + prev['uncached_tokens'])} | "
                         f"{q['cache_flag']} | {q.get('cache_flag_detail') or '-'} | {q['preceding_event']}"
                         f"{' (' + q['event_detail'] + ')' if q.get('event_detail') else ''} | "
                         f"{q['classification'] or '-'} |")
    return "\n".join(L) + "\n"


def writes_text(r: dict[str, Any], requests: bool = False) -> str:
    if not r["ok"]:
        return ""
    w = r["writes"]
    L = [f"  reads {_k(w['cache_read_tokens'])} | writes {_k(w['cache_write_tokens'])} "
         f"({'logged' if w['cache_write_logged'] else 'estimated where possible'}) | "
         + ", ".join(f"{k} {v}" for k, v in w["flags"].items())]
    for q in r["requests_detail"]:
        if requests or q.get("cache_flag"):
            L.append(f"    #{q['index']:<4d} read {_k(q['cache_read_tokens']):>9s} write {_k(q.get('cache_write_tokens')):>9s} "
                     f"{q.get('cache_flag') or ''}{' ' + q['cache_flag_detail'] if q.get('cache_flag_detail') else ''}")
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cache_report", description=__doc__.split("\n\n")[0])
    ap.add_argument("jobs", nargs="*")
    ap.add_argument("--stage5-6", action="store_true")
    ap.add_argument("--waves")
    ap.add_argument("--recent", type=int)
    ap.add_argument("--since")
    ap.add_argument("--requests", action="store_true", help="list every request, not only full misses")
    ap.add_argument("--idle-gap", type=float, default=60.0)
    ap.add_argument("--long-tool", type=float, default=60.0)
    ap.add_argument("--wave-dir")
    ap.add_argument("--claude-dir")
    ap.add_argument("--agy-dir")
    ap.add_argument("--codex-dir")
    ap.add_argument("--ledger")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--title", default="Stage 9 cache-miss diagnosis")
    ap.add_argument("--writes", action="store_true",
                    help="opt-in: add cache reads vs writes and prefix-change / marker-dropped flags")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    resolver = Resolver(a.wave_dir, a.claude_dir, a.agy_dir, a.codex_dir, a.ledger)
    jobs = list(a.jobs)
    if a.stage5_6 or a.recent or a.since or a.waves:
        try:
            jobs += [j for j in select_jobs(resolver, stage56=a.stage5_6, recent=a.recent, since=a.since, waves=a.waves)
                     if j not in jobs]
        except (ValueError, re.error) as exc:
            print(f"cache_report: bad selection option: {exc}", file=sys.stderr)
            return 2
    if not jobs:
        print("cache_report: no jobs given or selected", file=sys.stderr)
        return 2
    reports = [cache_report(j, resolver=resolver, idle_gap=a.idle_gap, long_tool=a.long_tool, writes=a.writes)
               for j in jobs]
    if a.json:
        print(json.dumps({"summary": aggregate(reports), "jobs": reports}, indent=2))
    elif a.markdown:
        text = markdown(reports, a.title, idle_gap=a.idle_gap)
        if a.writes:
            text += writes_markdown(reports, idle_gap=a.idle_gap)
        print(text, end="")
    else:
        for r in reports:
            print(job_text(r, a.requests))
            if a.writes and r["ok"]:
                print(writes_text(r, a.requests))
        if len(reports) > 1:
            agg = aggregate(reports)
            for f, d in sorted(agg["by_family"].items()):
                print(f"{f}: {d['jobs']} jobs | full misses {d['full_misses']} ({_k(d['full_miss_uncached_tokens'])} uncached) | "
                      + ", ".join(f"{c} {n}" for c, n in d["by_class"].items()))
    return 0 if any(r["ok"] for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
