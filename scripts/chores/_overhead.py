"""Estimate fixed harness overhead (system prompt and tool definitions) for a logged job.

All values are estimates; transcripts do not record a separate token count for the system prompt
or tools. Only numbers and the method name are stored, never transcript text.

Claude and Codex: the initial recorded system/developer instructions and tool definitions, divided
by all initial input content by UTF-8 size, scale the first model call's input tokens. Claude's
system and tools come from api-request-shape; Codex's from session_meta, developer messages and
additional_tools (duplicate base instructions are counted once). Codex tool definitions may be
deferred, so its estimate can be high.
agy: the JSONL transcript has no system prompt or tool definitions. The first call's input minus
the initial task text at four bytes per token estimates the harness overhead; this also includes
other initial context the harness injected.
The initial estimate is counted again for each model call, capped at that call's input.
Only the main conversation is measured (Claude subagents and agy swarm members are not included).
"""
from __future__ import annotations

from collections.abc import Iterator
import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

from ._transcript import AGY_DIR, CLAUDE_DIR, CODEX_DIR, _dir

_ID = re.compile(r"[0-9a-fA-F-]{8,64}")


def _n(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _size(value: Any) -> int:
    if isinstance(value, str):
        return len(value.encode("utf-8", errors="replace"))
    if isinstance(value, list):
        return sum(_size(v) for v in value)
    if isinstance(value, dict):
        if "text" in value:
            return _size(value["text"])
        if "content" in value:
            return _size(value["content"])
    return 0


def _json_size(value: Any) -> int:
    if not value:
        return 0
    return _size(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(_text(v) for v in value)
    if isinstance(value, dict):
        return _text(value.get("text", value.get("content", "")))
    return ""


def _events(path: Path, markers: tuple[str, ...]) -> Iterator[dict[str, Any]]:
    if path.suffix == ".zst":
        content = None
        try:
            from compression import zstd  # type: ignore[import-not-found,attr-defined]  # Python 3.14+
            content = zstd.decompress(path.read_bytes())
        except ImportError:
            exe = shutil.which("zstd")
            if exe:
                try:
                    content = subprocess.run([exe, "-dc", str(path)], capture_output=True, check=True,
                                             timeout=30).stdout
                except (subprocess.SubprocessError, OSError):
                    content = None
        except Exception:  # corrupt compressed transcript
            content = None
        if content is None:
            return
        lines = content.decode("utf-8", errors="replace").splitlines()
        for line in lines:
            if any(m in line for m in markers):
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict):
                    yield event
        return
    with path.open(encoding="utf-8", errors="replace") as src:
        for line in src:
            if not any(m in line for m in markers):
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                yield event


def _result(calls: list[int], fixed: float | None, method: str) -> dict[str, Any] | None:
    calls = [c for c in calls if c > 0]
    if not calls or fixed is None or fixed <= 0:
        return None
    per_call = min(calls[0], int(round(fixed)))
    parts = [min(c, per_call) for c in calls]
    total = sum(calls)
    return dict(estimated=True, method=method, model_calls=len(calls), tokens_per_call=per_call,
                total_tokens=sum(parts), input_tokens=total,
                input_share=round(sum(parts) / total, 4),
                mean_call_share=round(sum(p / c for p, c in zip(parts, calls)) / len(calls), 4))


def _claude(path: Path) -> dict[str, Any] | None:
    shapes: dict[str, dict[str, Any]] = {}
    requests: dict[str, str] = {}
    calls: dict[str, int] = {}
    first_shape: dict[str, Any] | None = None
    latest: dict[str, Any] | None = None
    user = 0
    attached = 0
    seen_user = False
    unsupported = False
    for e in _events(path, ('"api-request', '"assistant"', '"user"', '"attachment"', '"compact_boundary"')):
        if e.get("isSidechain"):
            continue
        kind = e.get("type")
        if kind == "api-request-shape" and isinstance(e.get("shape"), dict):
            latest = e["shape"]
            if isinstance(e.get("shapeHash"), str):
                shapes[e["shapeHash"]] = latest
        elif kind == "api-request" and isinstance(e.get("id"), str) and isinstance(e.get("shapeHash"), str):
            requests[e["id"]] = e["shapeHash"]
        elif kind == "assistant" and isinstance(e.get("message"), dict):
            m = e["message"]
            if m.get("model") == "<synthetic>":
                continue
            u = m.get("usage")
            if not isinstance(u, dict):
                if not calls:
                    return None
                continue
            tokens = sum(_n(u.get(k)) for k in ("input_tokens", "cache_creation_input_tokens",
                                                "cache_read_input_tokens"))
            if not tokens:
                continue
            if not calls:
                ref = e.get("requestRef")
                first_shape = shapes.get(requests.get(ref, "")) if isinstance(ref, str) else None
                first_shape = first_shape or latest
            calls[str(m.get("id") or e.get("uuid") or len(calls))] = tokens
        elif not calls:
            if kind == "system" and e.get("subtype") == "compact_boundary":
                return None
            if kind == "user" and isinstance(e.get("message"), dict):
                content = e["message"].get("content")
                if isinstance(content, list):
                    if any(isinstance(b, dict) and b.get("type") not in ("text",) for b in content):
                        unsupported = True
                user += _size(content)
                seen_user = True
            elif kind == "attachment":
                attached += _size(e.get("rendered"))
    if not calls or not seen_user or unsupported or not first_shape:
        return None
    system = _size(first_shape.get("system"))
    tools = _json_size(first_shape.get("tools"))
    fixed = system + tools
    values = list(calls.values())
    denominator = fixed + user + attached
    if not fixed or not denominator:
        return None
    result = _result(values, values[0] * fixed / denominator, "claude recorded system and tools")
    if result is not None:
        result["system_tokens_per_call"] = int(round(result["tokens_per_call"] * system / fixed))
        result["tool_tokens_per_call"] = result["tokens_per_call"] - result["system_tokens_per_call"]
    return result


def _codex(path: Path) -> dict[str, Any] | None:
    base = ""
    system = 0
    tools = 0
    user = 0
    developer_texts: set[str] = set()
    seen_user = False
    started = False
    records: dict[str, int] = {}
    fallback: list[int] = []
    last_total: Any = None
    unsupported = False
    for e in _events(path, ('"session_meta"', '"response_item"', '"token_usage_record"', '"token_count"',
                            '"compacted"')):
        kind = e.get("type")
        p = e.get("payload") if isinstance(e.get("payload"), dict) else {}
        if kind == "session_meta":
            if p.get("forked_from_id"):
                return None  # a forked thread starts with inherited parent history
            bi = p.get("base_instructions")
            if isinstance(bi, dict):
                base = _text(bi)
            elif isinstance(bi, str):
                base = bi
        elif kind == "token_usage_record":
            u = p.get("usage") if isinstance(p.get("usage"), dict) else {}
            rid = str(p.get("response_id") or e.get("ordinal") or len(records))
            records.setdefault(rid, _n(u.get("input_tokens")))
            started = True
        elif kind == "event_msg" and p.get("type") == "token_count":
            info = p.get("info") if isinstance(p.get("info"), dict) else {}
            last = info.get("last_token_usage")
            if isinstance(last, dict):
                total = info.get("total_token_usage")
                if total is None or total != last_total:
                    fallback.append(_n(last.get("input_tokens")))
                last_total = total
                started = True
        elif (kind == "response_item" and started and not records and not fallback
              and str(p.get("type", "")).endswith("_output")):
            return None  # earlier responses were not recorded; the first usage is not the first call
        elif kind == "response_item" and not started:
            role = p.get("role")
            if p.get("type") == "additional_tools":
                tools += _json_size(p.get("tools"))
            elif p.get("type") == "message" and role in ("developer", "system"):
                text = _text(p.get("content"))
                system += _size(text)
                developer_texts.add(text.strip())
            elif p.get("type") == "message" and role == "user":
                content = p.get("content")
                if isinstance(content, list) and any(
                        isinstance(b, dict) and b.get("type") not in ("input_text", "text") for b in content):
                    unsupported = True
                user += _size(content)
                seen_user = True
            elif p.get("role") == "assistant" or p.get("type") in ("reasoning", "function_call", "custom_tool_call",
                                                                    "local_shell_call", "web_search_call", "tool_search_call"):
                # Codex writes a response's output before that response's token usage record.
                if not seen_user:
                    return None
                started = True
            elif p.get("type") != "message":
                # The retained transcript starts after the conversation began.
                return None
        elif kind == "compacted" and not started:
            return None
    calls = list(records.values()) or fallback
    if not calls or not seen_user or unsupported:
        return None
    if base.strip() and base.strip() not in developer_texts:
        system += _size(base)
    fixed = system + tools
    denominator = fixed + user
    if not fixed or not denominator:
        return None
    first = next((c for c in calls if c > 0), 0)
    result = _result(calls, first * fixed / denominator, "codex recorded instructions and tools")
    if result is not None:
        result["system_tokens_per_call"] = int(round(result["tokens_per_call"] * system / fixed))
        result["tool_tokens_per_call"] = result["tokens_per_call"] - result["system_tokens_per_call"]
    return result


def _agy(path: Path) -> dict[str, Any] | None:
    initial = 0
    seen_initial = False
    calls: list[int] = []
    seen: set[str] = set()
    for e in _events(path, ('"type"',)):
        kind = e.get("type")
        if kind == "PLANNER_RESPONSE":
            tokens = _n(e.get("input_tokens")) + _n(e.get("cache_read_tokens"))
            rid = e.get("response_id")
            if isinstance(rid, str) and rid:
                if rid in seen:
                    continue
                seen.add(rid)
            if not tokens and not calls:
                return None
            calls.append(tokens)
        elif not calls:
            if kind in ("USER_INPUT", "SYSTEM_MESSAGE") and isinstance(e.get("content"), str):
                initial += _size(e["content"])
                seen_initial = True
            else:
                return None
        # Only the initial context is subtracted; later tool results grow the input.
    if not calls or not seen_initial:
        return None
    return _result(calls, calls[0] - initial / 4, "agy first input minus initial task")


def fixed_overhead(provider: str, session: Any, *, claude_dir: Any = None, agy_dir: Any = None,
                   codex_dir: Any = None) -> dict[str, Any] | None:
    """Estimate for one job, or None when its transcript does not allow one."""
    if not isinstance(session, str) or not _ID.fullmatch(session):
        return None
    try:
        if provider == "Claude":
            root = _dir(claude_dir, "BS_CLAUDE_PROJECTS", CLAUDE_DIR)
            path = next(iter(sorted(root.glob(f"*/{session}.jsonl"))), None)
            return _claude(path) if path else None
        if provider == "agy":
            root = _dir(agy_dir, "BS_AGY_BRAIN", AGY_DIR)
            path = root / session / ".system_generated" / "logs" / "transcript_full.jsonl"
            return _agy(path) if path.is_file() else None
        if provider == "Codex":
            root = _dir(codex_dir, "BS_CODEX_SESSIONS", CODEX_DIR)
            paths = sorted([*root.glob(f"*/*/*/rollout-*-{session}.jsonl"),
                            *root.glob(f"*/*/*/rollout-*-{session}.jsonl.zst")])
            return _codex(paths[0]) if paths else None
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    return None

