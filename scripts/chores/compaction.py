"""Stage 8: auto-compaction visibility report (read-only).

compaction_report(job | session_log) finds context compactions in a job's session log and reports,
per compaction: the request index, context before and after, summary size, the compaction call's
tokens, and the lifetime tokens of the re-sent compacted context (and of the summary) afterwards.

What each CLI logs (checked on MrLaptop, Dec 21, 2026):
- Codex rollouts: a `compacted` record whose payload carries `latest_token_usage_record`, the
  compaction call itself (input, cached and output tokens). That call is NOT included in Codex's
  thread `total_token_usage`, so it is missing from ledger totals. The summary is stored encrypted in
  `replacement_history` (type `compaction`), so its size is estimated as the next request's input
  minus the retained messages (chars/4) that `replacement_history` keeps in plain text.
- Claude Code sessions: a `system`/`compact_boundary` record with `compactMetadata` (trigger,
  preTokens, postTokens, durationMs), followed by an `isCompactSummary` user message with the summary
  text. The compaction call's own usage is not logged.
- agy transcripts: no compaction marker or field, and no large context drop was found in 1,156 local
  transcripts.

`settings` lists the compaction settings each CLI exposes (read-only inspection; nothing is changed).

CLI: python3 -m scripts.chores.compaction [JOB ...] [--stage5-6] [--waves RE] [--recent N] [--since ISO]
     [--all-rollouts] [--settings] [--json] [--markdown]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

from .stale import Resolver, select_jobs, _expand


def _tok(chars: int) -> int:
    return (chars + 3) // 4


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


def _claude_context(msg: dict[str, Any]) -> int:
    u = msg.get("usage") if isinstance(msg.get("usage"), dict) else {}
    return sum(_int(u.get(k)) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))


def scan_codex(path: Path) -> dict[str, Any]:
    rows = _rows(path)
    turs = [(i, e) for i, e in enumerate(rows) if e.get("type") == "token_usage_record"]
    events = []
    for i, e in enumerate(rows):
        if e.get("type") != "compacted":
            continue
        pl = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        before_idx = [k for k, (pos, _) in enumerate(turs) if pos < i]
        call = pl.get("latest_token_usage_record") if isinstance(pl.get("latest_token_usage_record"), dict) else None
        call_pos = turs[before_idx[-1]][0] if before_idx else None
        call_usage = (call or {}).get("usage") if call else None
        if call_usage is None and call_pos is not None:
            call_usage = turs[before_idx[-1]][1].get("payload", {}).get("usage")
        call_usage = call_usage or {}
        # the compaction call is itself a token_usage_record right before `compacted`
        normal_before = [k for k in before_idx if turs[k][0] != call_pos] if call_pos is not None else before_idx
        ctx_before = None
        if normal_before:
            ctx_before = _int(turs[normal_before[-1]][1].get("payload", {}).get("usage", {}).get("input_tokens"))
        after = [(k, pos, t) for k, (pos, t) in enumerate(turs) if pos > i]
        ctx_after = _int(after[0][2].get("payload", {}).get("usage", {}).get("input_tokens")) if after else None
        rh = pl.get("replacement_history") if isinstance(pl.get("replacement_history"), list) else []
        retained_chars = 0
        enc_chars = 0
        for it in rh:
            if not isinstance(it, dict):
                continue
            if it.get("type") == "message" and isinstance(it.get("content"), list):
                retained_chars += sum(len(b.get("text", "")) for b in it["content"] if isinstance(b, dict))
            elif it.get("type") == "compaction":
                enc_chars = len(str(it.get("encrypted_content") or ""))
        summary = max(0, ctx_after - _tok(retained_chars)) if ctx_after is not None else None
        later = len(after)
        events.append({
            "provider": "codex", "timestamp": e.get("timestamp"),
            "request_index": len(before_idx),  # compaction call counted as request len(before_idx)
            "context_before": ctx_before, "context_after": ctx_after,
            "summary_tokens": summary, "summary_measure": "estimate: context_after - retained messages (chars/4); summary stored encrypted",
            "summary_encrypted_chars": enc_chars, "retained_message_tokens": _tok(retained_chars),
            "compaction_call_tokens": _int(call_usage.get("input_tokens")) + _int(call_usage.get("output_tokens"))
            if call_usage else None,
            "compaction_call_input": _int(call_usage.get("input_tokens")) if call_usage else None,
            "compaction_call_cached": _int(call_usage.get("cached_input_tokens")) if call_usage else None,
            "compaction_call_output": _int(call_usage.get("output_tokens")) if call_usage else None,
            "requests_after": later,
            "compacted_context_lifetime_tokens": (ctx_after or 0) * later,
            "summary_lifetime_tokens": (summary or 0) * later,
        })
    return {"provider": "codex", "requests": len(turs), "events": events, "marker": "compacted"}


def scan_claude(path: Path) -> dict[str, Any]:
    rows = _rows(path)
    req_at: list[tuple[int, int]] = []  # (row index, context tokens) per distinct assistant message
    seen: set[str] = set()
    for i, e in enumerate(rows):
        m = e.get("message")
        if e.get("type") == "assistant" and isinstance(m, dict) and not e.get("isSidechain"):
            mid = str(m.get("id") or e.get("uuid"))
            if mid not in seen:
                seen.add(mid)
                req_at.append((i, _claude_context(m)))
    events = []
    for i, e in enumerate(rows):
        if not (e.get("type") == "system" and e.get("subtype") == "compact_boundary") or e.get("isSidechain"):
            continue
        meta = e.get("compactMetadata") if isinstance(e.get("compactMetadata"), dict) else {}
        before = [c for pos, c in req_at if pos < i]
        after = [c for pos, c in req_at if pos > i]
        summary_chars = None
        for j in range(i + 1, len(rows)):
            r = rows[j]
            if r.get("isCompactSummary"):
                m = r.get("message") if isinstance(r.get("message"), dict) else {}
                c = m.get("content")
                text = c if isinstance(c, str) else "".join(
                    b.get("text", "") for b in c if isinstance(b, dict)) if isinstance(c, list) else ""
                summary_chars = len(text)
                break
            if r.get("type") == "assistant":
                break
        summary = _tok(summary_chars) if summary_chars is not None else None
        ctx_after = _int(meta.get("postTokens")) if meta.get("postTokens") is not None else (after[0] if after else None)
        events.append({
            "provider": "claude", "timestamp": e.get("timestamp"), "trigger": meta.get("trigger"),
            "request_index": len(before),
            "context_before": _int(meta.get("preTokens")) if meta.get("preTokens") is not None else (before[-1] if before else None),
            "context_after": ctx_after,
            "summary_tokens": summary, "summary_measure": "chars/4 of the isCompactSummary message",
            "compaction_call_tokens": None, "compaction_duration_ms": meta.get("durationMs"),
            "requests_after": len(after),
            "compacted_context_lifetime_tokens": (ctx_after or 0) * len(after),
            "summary_lifetime_tokens": (summary or 0) * len(after),
        })
    return {"provider": "claude", "requests": len(req_at), "events": events, "marker": "system/compact_boundary"}


def scan_agy(path: Path) -> dict[str, Any]:
    rows = _rows(path)
    n = sum(1 for e in rows if e.get("type") == "PLANNER_RESPONSE")
    return {"provider": "agy", "requests": n, "events": [], "marker": None,
            "note": "agy transcripts log no compaction marker; compaction cannot be detected"}


def compaction_report(job: str | Path, *, resolver: Resolver | None = None) -> dict[str, Any]:
    """Read-only compaction report for one job id, job .json/.log, or session log path."""
    res = (resolver or Resolver()).resolve(job)
    out: dict[str, Any] = {"job": res.job, "provider": res.provider, "family": res.family,
                           "log": str(res.log) if res.log else None, "ok": False}
    if res.log is None or res.provider not in {"claude", "agy", "codex"}:
        out["reason"] = res.reason or "log missing"
        return out
    try:
        scan = {"claude": scan_claude, "agy": scan_agy, "codex": scan_codex}[res.provider](res.log)
    except OSError as exc:
        out["reason"] = f"unreadable log: {exc}"
        return out
    out.update({"ok": True, **scan})
    ev = scan["events"]
    out["compaction_calls"] = len(ev) if res.provider != "agy" else None
    calls = [x["compaction_call_tokens"] for x in ev if x.get("compaction_call_tokens") is not None]
    out["compaction_tokens"] = sum(calls) if res.provider == "codex" else None
    out["summary_lifetime_tokens"] = sum(x.get("summary_lifetime_tokens") or 0 for x in ev)
    out["compacted_context_lifetime_tokens"] = sum(x.get("compacted_context_lifetime_tokens") or 0 for x in ev)
    return out


# ---------------------------------------------------------------- settings (read-only)

def _binary(name: str) -> Path | None:
    p = shutil.which(name)
    return Path(os.path.realpath(p)) if p else None


def _strings_have(binary: Path | None, needles: list[str]) -> dict[str, bool]:
    found = {n: False for n in needles}
    if not binary or not binary.is_file():
        return found
    try:
        data = binary.read_bytes()
    except OSError:
        return found
    for n in needles:
        found[n] = n.encode() in data
    return found


def _help(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.SubprocessError):
        return ""


def _version(cmd: list[str]) -> str | None:
    t = _help(cmd).strip().splitlines()
    return t[0] if t else None


def compaction_settings() -> dict[str, Any]:
    """Read-only list of compaction settings the installed CLIs expose. Changes nothing."""
    out: dict[str, Any] = {}
    # Claude Code
    ch = _help(["claude", "--help"])
    cb = _binary("claude")
    cs = _strings_have(cb, ["CLAUDE_CODE_AUTO_COMPACT_WINDOW", "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE", "DISABLE_COMPACT",
                            "autoCompactWindow"])
    flag = re.search(r"--autocompact <[^>]+>\s+(.*(?:\n\s{10,}.*)*)", ch)
    settings_files = {}
    for p in ("~/.claude/settings.json",): 
        f = _expand(p)
        if f.is_file():
            try:
                d = json.loads(f.read_text())
                settings_files[str(f)] = {k: v for k, v in d.items() if "compact" in k.lower()} if isinstance(d, dict) else {}
            except ValueError:
                pass
    out["claude"] = {
        "version": _version(["claude", "--version"]),
        "flags": ["--autocompact <auto|tokens>: " + (" ".join(flag.group(1).split()) if flag else "Auto-compact window size")]
        if "--autocompact" in ch else [],
        "env": [n for n in ("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE", "DISABLE_COMPACT") if cs[n]],
        "settings_keys": ["autoCompactWindow"] if cs["autoCompactWindow"] else [],
        "current": {"env": {k: os.environ.get(k) for k in ("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE",
                                                        "DISABLE_COMPACT") if os.environ.get(k) is not None},
                    "settings_files": settings_files},
    }
    # Codex
    cx = _binary("codex")
    xs = _strings_have(cx, ["model_auto_compact_token_limit", "model_auto_compact_token_limit_scope", "model_context_window",
                            "compact_prompt", "experimental_compact_prompt_file"])
    feats = [l.strip() for l in _help(["codex", "features", "list"]).splitlines() if "compact" in l.lower()]
    cfg = _expand("~/.codex/config.toml")
    cfg_lines = []
    if cfg.is_file():
        cfg_lines = [l.strip() for l in cfg.read_text(errors="replace").splitlines() if "compact" in l.lower()]
    out["codex"] = {
        "version": _version(["codex", "--version"]),
        "flags": [],
        "config_keys": [k for k, v in xs.items() if v],
        "features": feats,
        "current": {"config_lines": cfg_lines},
        "note": "no compaction flag in codex --help; keys are config.toml settings (read from the binary's strings)",
    }
    # agy
    ah = _help(["agy", "--help"])
    conv = _help(["agy", "conversations", "--help"])
    out["agy"] = {
        "version": _version(["agy", "--version"]),
        "flags": [l.strip() for l in ah.splitlines() if "compact" in l.lower()],
        "subcommands": [l.strip() for l in conv.splitlines() if "compact" in l.lower()],
        "note": "no model-context compaction setting found; 'agy conversations compact' only shrinks saved conversations on disk",
    }
    return out


def settings_text(s: dict[str, Any]) -> str:
    L = ["Compaction settings exposed by the installed CLIs (read-only inspection; nothing changed):"]
    for cli, d in s.items():
        L.append(f"- {cli} ({d.get('version')})")
        for key in ("flags", "env", "settings_keys", "config_keys", "features", "subcommands"):
            if d.get(key):
                L.append(f"    {key}: " + "; ".join(str(x) for x in d[key]))
        cur = d.get("current")
        if cur:
            L.append(f"    current: {json.dumps(cur)}")
        if d.get("note"):
            L.append(f"    note: {d['note']}")
    return "\n".join(L)


# ---------------------------------------------------------------- output

def _k(n: Any) -> str:
    return f"{n:,}" if isinstance(n, (int, float)) else ("?" if n is None else str(n))


def job_text(r: dict[str, Any]) -> str:
    if not r["ok"]:
        return f"{r['job']}: no report ({r.get('reason')})"
    head = (f"{r['job']} [{r.get('family') or r['provider']}, {r['provider']}] requests {r['requests']} | compactions "
            f"{r['compaction_calls'] if r['compaction_calls'] is not None else 'unknown (no marker)'}")
    if r["events"]:
        head += f" | compaction call tokens {_k(r['compaction_tokens'])} | summary lifetime {_k(r['summary_lifetime_tokens'])}"
    lines = [head]
    for e in r["events"]:
        lines.append(f"  request {e['request_index']}: context {_k(e['context_before'])} -> {_k(e['context_after'])} | summary "
                     f"~{_k(e['summary_tokens'])} | compaction call {_k(e['compaction_call_tokens'])} | requests after "
                     f"{e['requests_after']} | compacted context lifetime {_k(e['compacted_context_lifetime_tokens'])} | "
                     f"summary lifetime {_k(e['summary_lifetime_tokens'])}")
    return "\n".join(lines)


def batch(reports: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [r for r in reports if r["ok"]]
    by: dict[str, dict[str, int]] = {}
    for r in reports:
        d = by.setdefault(r.get("provider") or "unknown", {"jobs": 0, "parsed": 0, "jobs_with_compaction": 0,
                                                         "compactions": 0, "compaction_tokens": 0})
        d["jobs"] += 1
        if r["ok"]:
            d["parsed"] += 1
            n = r.get("compaction_calls") or 0
            d["compactions"] += n
            d["jobs_with_compaction"] += 1 if n else 0
            d["compaction_tokens"] += r.get("compaction_tokens") or 0
    return {"jobs": len(reports), "parsed": len(ok), "compactions": sum(len(r["events"]) for r in ok),
            "compaction_call_tokens": sum(r.get("compaction_tokens") or 0 for r in ok),
            "summary_lifetime_tokens": sum(r.get("summary_lifetime_tokens") or 0 for r in ok), "by_provider": by}


def batch_markdown(reports: list[dict[str, Any]], title: str, settings: dict[str, Any] | None = None) -> str:
    s = batch(reports)
    L = [f"# {title}", "",
         "Read-only report from `scripts/chores/compaction.py` (`compaction_report`). Codex: `compacted` records; the "
         "compaction call is the `token_usage_record` embedded as `latest_token_usage_record`, which Codex leaves out of "
         "its thread total and so out of ledger totals. Claude Code: `system`/`compact_boundary` records (compaction call "
         "usage not logged). agy: no compaction marker.", "",
         f"- Jobs: {s['jobs']} selected, {s['parsed']} parsed; compactions found: {s['compactions']}; compaction call tokens "
         f"(Codex): {_k(s['compaction_call_tokens'])}; summary lifetime tokens: {_k(s['summary_lifetime_tokens'])}",
         "- By provider: " + ", ".join(f"{p} {d['parsed']}/{d['jobs']} parsed, {d['compactions']} compactions in "
                                      f"{d['jobs_with_compaction']} jobs" for p, d in sorted(s["by_provider"].items())), ""]
    ev = [(r, e) for r in reports if r["ok"] for e in r["events"]]
    if ev:
        L += ["| Job | Provider | Request | Context before | Context after | Summary tokens | Compaction call tokens | Requests after | Compacted context lifetime | Summary lifetime |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for r, e in ev:
            L.append(f"| {r['job']} | {e['provider']} | {e['request_index']} | {_k(e['context_before'])} | {_k(e['context_after'])} | "
                     f"{_k(e['summary_tokens'])} | {_k(e['compaction_call_tokens'])} | {e['requests_after']} | "
                     f"{_k(e['compacted_context_lifetime_tokens'])} | {_k(e['summary_lifetime_tokens'])} |")
        L.append("")
    if settings:
        L += ["## Compaction settings", "", "```", settings_text(settings), "```", ""]
    return "\n".join(L) + "\n"


def _all_rollouts(codex_dir: Path) -> list[str]:
    return sorted(glob.glob(str(codex_dir / "*" / "*" / "*" / "rollout-*.jsonl")))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="compaction", description=__doc__.split("\n\n")[0])
    ap.add_argument("jobs", nargs="*")
    ap.add_argument("--stage5-6", action="store_true")
    ap.add_argument("--waves")
    ap.add_argument("--recent", type=int)
    ap.add_argument("--since")
    ap.add_argument("--all-rollouts", action="store_true", help="every local Codex session rollout")
    ap.add_argument("--settings", action="store_true", help="list compaction settings the CLIs expose (read-only)")
    ap.add_argument("--wave-dir")
    ap.add_argument("--claude-dir")
    ap.add_argument("--agy-dir")
    ap.add_argument("--codex-dir")
    ap.add_argument("--ledger")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--title", default="Stage 8 compaction report")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    resolver = Resolver(a.wave_dir, a.claude_dir, a.agy_dir, a.codex_dir, a.ledger)
    jobs = list(a.jobs)
    batch_mode = bool(a.stage5_6 or a.recent or a.since or a.waves or a.all_rollouts)
    if a.stage5_6 or a.recent or a.since or a.waves:
        try:
            jobs += [j for j in select_jobs(resolver, stage56=a.stage5_6, recent=a.recent, since=a.since, waves=a.waves)
                     if j not in jobs]
        except (ValueError, re.error) as exc:
            print(f"compaction: bad selection option: {exc}", file=sys.stderr)
            return 2
    if a.all_rollouts:
        jobs += _all_rollouts(resolver.codex_dir)
    if not jobs:
        if a.settings:
            s = compaction_settings()
            print(json.dumps(s, indent=2) if a.json else settings_text(s))
            return 0
        print("compaction: no jobs given or selected", file=sys.stderr)
        return 2
    reports = [compaction_report(j, resolver=resolver) for j in jobs]
    settings = compaction_settings() if a.settings else None
    if a.json:
        print(json.dumps({"summary": batch(reports), "jobs": reports, **({"settings": settings} if settings else {})},
                         indent=2))
    elif a.markdown:
        print(batch_markdown(reports, a.title, settings), end="")
    else:
        for r in reports:
            print(job_text(r))
        if len(reports) > 1:
            s = batch(reports)
            print(f"TOTAL {s['parsed']}/{s['jobs']} parsed | compactions {s['compactions']} | compaction call tokens "
                  f"{_k(s['compaction_call_tokens'])} | summary lifetime {_k(s['summary_lifetime_tokens'])}")
        if settings:
            print(settings_text(settings))
    return 0 if any(r["ok"] for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
