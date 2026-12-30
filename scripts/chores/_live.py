"""Lightweight live usage-log helpers for bs-lock, bs-cargo, wait-for and review."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Any

from ._common import Location, Run
from ._ledger import ARCHIVE, DEFAULT_TARGET, append_rows, job_row

LIVE_TARGET = "Usage JSONL. Defaults to BS_USAGE_LOG or " + DEFAULT_TARGET + "."

# CLI name -> ledger agent name, as in ARCHIVE. Branches look like linux/<agent>/<JOB>-<suffix>.
_AGENTS = {"claude": ARCHIVE["Claude"][0], "codex": ARCHIVE["Codex"][0], "agy": ARCHIVE["agy"][0]}
# Branch segments that name an agent: ledger names and CLI names.
_KNOWN = set(_AGENTS) | set(_AGENTS.values())
_OWNER_RE = re.compile(r"[^/]+/([^/]+)/.+")


def ledger_path(target: Location | None) -> Path:
    return Path(target if target is not None else os.getenv("BS_USAGE_LOG") or DEFAULT_TARGET).expanduser()


def _branch_via_git(cwd: str) -> str | None:
    try:
        out = subprocess.run(["git", "symbolic-ref", "--short", "-q", "HEAD"], cwd=cwd, timeout=10,
                             capture_output=True, text=True, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def _branch(cwd: str) -> str | None:
    """Read the checked-out local branch name without spawning git on the common path."""
    if os.environ.get("GIT_DIR") or os.environ.get("GIT_CEILING_DIRECTORIES"):
        return _branch_via_git(cwd)
    try:
        start = Path(cwd).resolve()
    except OSError:
        return None
    git_dir: Path | None = None
    for root in (start, *start.parents):
        dot_git = root / ".git"
        if dot_git.is_dir():
            git_dir = dot_git
            break
        if dot_git.is_file():
            try:
                text = dot_git.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return _branch_via_git(cwd)
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("gitdir:"):
                    raw = line[7:].strip()
                    p = Path(raw)
                    git_dir = p if p.is_absolute() else (root / p)
                    break
            break
    if git_dir is None:
        return None
    try:
        head = (git_dir / "HEAD").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return _branch_via_git(cwd)
    if head.startswith("ref: refs/heads/"):
        branch = head[16:].strip()
        return branch or None
    if head.startswith("ref: "):
        return _branch_via_git(cwd)
    return None


def _sessions(env: dict[str, str]) -> list[tuple[str, str, str]]:
    """(cli, variable, id) of every agent session in the environment. An orchestrating session's
    variables leak into the jobs it launches, so more than one may be present."""
    found = []
    meta = env.get("ANTIGRAVITY_SOURCE_METADATA")
    if meta:
        try:
            data = json.loads(meta)
            # Swarm members share the lead's rootConversationId, the agy job's conversation_id.
            conversation = data.get("rootConversationId") or data.get("conversationId") or data["tool"]["conversationId"]
            if isinstance(conversation, str) and conversation:
                found.append(("agy", "ANTIGRAVITY_SOURCE_METADATA", conversation))
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    for cli_name, name in (("codex", "CODEX_THREAD_ID"), ("codex", "CODEX_SESSION_ID"),
                           ("claude", "CLAUDE_CODE_SESSION_ID")):
        if env.get(name):
            found.append((cli_name, name, env[name]))
    return found


def _owner(branch: str | None) -> str | None:
    """Ledger agent named by a linux/<agent>/<JOB> branch; None unless the segment is a known agent or CLI."""
    match = _OWNER_RE.fullmatch(branch or "")
    segment = match[1].lower() if match else None
    return _AGENTS.get(segment, segment) if segment in _KNOWN else None


def caller(env: dict[str, str] | None = None, cwd: str | None = None) -> dict[str, str]:
    """Job and agent of the process calling a chore. job_id: BS_JOB_ID, then the agent's session
    (agy root conversation, Codex thread, Claude session), then the git branch of cwd. agent:
    BS_JOB_AGENT, then the branch's agent segment (a known agent or CLI name), then the session's
    CLI. When the branch (or else BS_JOB_AGENT) names an agent, the session of that agent's CLI is
    used and others (an outer orchestrator's) are ignored. Without one, the first of agy, Codex, Claude is used. Empty when unknown."""
    env = dict(os.environ if env is None else env)
    found: dict[str, str] = {}
    branch = None
    if not env.get("BS_JOB_ID") or not env.get("BS_JOB_AGENT"):
        branch = _branch(cwd or os.getcwd())
    owner = _owner(branch)
    named = (env.get("BS_JOB_AGENT") or "").lower()
    # BS_JOB_AGENT picks the session too when the branch names no agent (main, fix/...).
    want = owner or (_AGENTS.get(named, named) if named in _KNOWN else None)
    sessions = _sessions(env)
    if want:
        sessions = [s for s in sessions if _AGENTS[s[0]] == want]
    session = sessions[0] if sessions else None
    if env.get("BS_JOB_ID"):
        found.update(job_id=env["BS_JOB_ID"], job_source="BS_JOB_ID")
    elif session:
        found.update(job_id=session[2], job_source=session[1])
    elif branch:
        found.update(job_id=branch, job_source="branch")
    agent = env.get("BS_JOB_AGENT") or owner or (_AGENTS[session[0]] if session else "")
    if agent:
        found["agent"] = agent.lower()
    if branch:
        found["branch"] = branch
    return found


def append_live(run: Run, target: Location | None, chore_type: str, command: str, code: int,
                wall_s: float, *, agent: str = "", model: str = "", result: str | None = None,
                cost: float | None = None, git_sha: str | None = None,
                counts: dict[str, int] | None = None, identify: bool = False, **metrics: Any) -> None:
    """Use the archive schema without parsing arbitrary command output as agent usage.
    identify fills job_id and agent from caller() and records job_source and branch."""
    data = dict(counts=counts or {}, finish=time.time(), total_cost_usd=cost)
    who = caller() if identify else {}
    job_id = os.getenv("BS_JOB_ID") or who.get("job_id") or run.path.stem
    agent = agent or os.getenv("BS_JOB_AGENT", "") or who.get("agent", "")
    row = job_row(run.path, data, job_id=job_id, agent=agent, model=model or os.getenv("BS_JOB_MODEL", ""),
                  chore_type=chore_type, commands=[command], git_sha=git_sha,
                  result=result or ("fail" if code else "pass"))
    row.update(exit_code=code, wall_s=round(wall_s, 6), **metrics)
    row.update({k: who[k] for k in ("job_source", "branch") if k in who})
    try:
        append_rows(ledger_path(target), [row])
    except (OSError, ValueError) as exc:
        run.fail("usage log", str(exc))
