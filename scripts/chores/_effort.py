"""Stage 12 prerequisite: the reasoning effort of a logged job (usage-log.jsonl field "effort").

effort_of() returns (effort, effort_source) for one job row, in this order:
1. explicit: the log_job "effort" option (--effort) or the BS_EFFORT environment variable, when given.
2. model: an effort suffix on the logged model or on the model the job's own output names
   (agy model names carry it: gemini-4-neon-high, gemini-helium-medium, gpt-6.3-astra-xhigh).
3. transcript: Claude Code session logs record the effort of each request (assistant "effort" and
   api-request params.output_config.effort); Codex rollouts record turn_context "effort".
4. unknown: effort None. Nothing is guessed; a provider default is only recorded when it is given
   explicitly as "provider default".

Values are lower-cased. Known levels: none, low, medium, high, xhigh, max, ultra, persistent, and
"provider default". "mixed" is recorded when one transcript shows more than one effort.
"""
from __future__ import annotations

import glob
import json
import os
from pathlib import Path
import re
from typing import Any

LEVELS = ("none", "low", "medium", "high", "xhigh", "max", "ultra", "persistent")
PROVIDER_DEFAULT = "provider default"
_SUFFIX = re.compile(r"-(" + "|".join(LEVELS) + r")$", re.IGNORECASE)
_THREAD = re.compile(r'"thread_id"\s*:\s*"([0-9a-fA-F-]{36})"')


def normalize(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower().replace("_", " ")
    if text in ("default", "provider default", "provider-default"):
        return PROVIDER_DEFAULT
    return text or None


def from_model(model: Any) -> str | None:
    m = _SUFFIX.search(str(model or "").strip())
    return m.group(1).lower() if m else None


def _first_obj(path: Path) -> tuple[dict[str, Any], str]:
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return {}, ""
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj, text
    except ValueError:
        pass
    for line in text.splitlines():
        if line.lstrip().startswith("{"):
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                return obj, text
    return {}, text


def _jsonl(path: Path):
    try:
        with open(path, errors="replace") as fh:
            for line in fh:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict):
                    yield e
    except OSError:
        return


def _one(values: set[str]) -> str | None:
    if not values:
        return None
    return next(iter(values)) if len(values) == 1 else "mixed"


def _claude_effort(session_id: str, claude_dir: Path) -> tuple[str | None, str | None]:
    hits = sorted(glob.glob(str(claude_dir / "*" / f"{session_id}.jsonl")))
    efforts: set[str] = set()
    models: set[str] = set()
    for h in hits:
        for e in _jsonl(Path(h)):
            if e.get("isSidechain"):
                continue
            if e.get("type") == "assistant" and isinstance(e.get("effort"), str):
                efforts.add(e["effort"].lower())
                m = (e.get("message") or {}).get("model") if isinstance(e.get("message"), dict) else None
                if isinstance(m, str):
                    models.add(m)
            elif e.get("type") == "api-request":
                params = e.get("params") if isinstance(e.get("params"), dict) else {}
                oc = params.get("output_config") if isinstance(params.get("output_config"), dict) else {}
                if isinstance(oc.get("effort"), str):
                    efforts.add(oc["effort"].lower())
    return _one(efforts), _one(models)


def _agy_model(conversation_id: str, agy_dir: Path) -> str | None:
    path = agy_dir / conversation_id / ".system_generated" / "logs" / "transcript_full.jsonl"
    models = {e["model"] for e in _jsonl(path) if e.get("type") == "PLANNER_RESPONSE" and isinstance(e.get("model"), str)}
    return _one(models)


def _codex_effort(thread_id: str, codex_dir: Path) -> tuple[str | None, str | None]:
    efforts: set[str] = set()
    models: set[str] = set()
    for h in sorted(glob.glob(str(codex_dir / "*" / "*" / "*" / f"rollout-*-{thread_id}.jsonl"))):
        for e in _jsonl(Path(h)):
            if e.get("type") == "turn_context" and isinstance(e.get("payload"), dict):
                pl = e["payload"]
                if isinstance(pl.get("effort"), str):
                    efforts.add(pl["effort"].lower())
                if isinstance(pl.get("model"), str):
                    models.add(pl["model"])
    return _one(efforts), _one(models)


def _expand(p: Any, env: str, default: str) -> Path:
    return Path(os.path.expanduser(str(p or os.getenv(env) or default)))


def effort_of(files: list[Any], model: str | None, *, explicit: Any = None, claude_dir: Any = None,
              agy_dir: Any = None, codex_dir: Any = None) -> tuple[str | None, str]:
    """(effort, source) for a job; see the module docstring."""
    given = normalize(explicit)
    if given is None and os.getenv("BS_EFFORT"):
        given = normalize(os.getenv("BS_EFFORT"))
        if given is not None:
            return given, "env BS_EFFORT"
    elif given is not None:
        return given, "explicit"
    suffix = from_model(model)
    if suffix:
        return suffix, "model suffix"
    cdir = _expand(claude_dir, "BS_CLAUDE_PROJECTS", "~/.claude/projects")
    adir = _expand(agy_dir, "BS_AGY_BRAIN", "~/.gemini/antigravity-cli/brain")
    xdir = _expand(codex_dir, "BS_CODEX_SESSIONS", "~/.codex/sessions")
    for f in files:
        path = Path(f)
        if not path.is_file():
            continue
        obj, text = _first_obj(path)
        sid = obj.get("session_id")
        cid = obj.get("conversation_id")
        if isinstance(cid, str):
            m = _agy_model(cid, adir)
            eff = from_model(m) if m and m != "mixed" else None
            if eff:
                return eff, "transcript model"
            continue
        if isinstance(sid, str) and not cid:
            eff, m = _claude_effort(sid, cdir)
            if eff:
                return eff, "transcript"
            continue
        tm = _THREAD.search(text)
        if tm:
            eff, m = _codex_effort(tm.group(1), xdir)
            if eff:
                return eff, "transcript"
            suffix = from_model(m)
            if suffix:
                return suffix, "transcript model"
    return None, "unknown"


def row_effort(row: dict[str, Any]) -> str:
    """Effort label of a ledger row for the scoreboard: the logged effort, else the model suffix, else unknown."""
    if "effort" in row:
        return normalize(row.get("effort")) or "unknown"
    return from_model(row.get("model")) or "unknown"


def backfill_effort(row: dict[str, Any], cache: dict[tuple[str, str], str | None] | None = None) -> str | None:
    """Effort of an older row that has no effort field, read from the job's transcript: the Claude session
    or agy conversation named by the row's session_id, else the job output at log_path. None when unknown.
    Rows that already carry an effort field are not looked up."""
    if "effort" in row:
        return normalize(row.get("effort"))
    if from_model(row.get("model")):
        return from_model(row.get("model"))
    sid = row.get("session_id")
    agent = str(row.get("agent") or "").lower()
    eff = None
    if isinstance(sid, str) and sid:
        key = (agent, sid)
        if cache is not None and key in cache:
            eff = cache[key]
        else:
            try:
                if agent in ("claude", "opus", "sonnet"):
                    eff = _claude_effort(sid, _expand(None, "BS_CLAUDE_PROJECTS", "~/.claude/projects"))[0]
                elif agent in ("neon", "helium", "agy"):
                    m = _agy_model(sid, _expand(None, "BS_AGY_BRAIN", "~/.gemini/antigravity-cli/brain"))
                    eff = from_model(m) if m and m != "mixed" else None
            except OSError:
                eff = None
            if cache is not None:
                cache[key] = eff
    if eff is None and row.get("log_path"):
        eff = effort_of([row["log_path"]], row.get("model"))[0]
    return eff
