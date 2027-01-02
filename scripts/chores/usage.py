"""Extract agent accounting from saved runs, without replaying commands."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from ._accounting import record
from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header
from ._ledger import ARCHIVE, DEFAULT_TARGET, append_rows, job_row, source_hash
from ._transcript import AGY_DIR, CLAUDE_DIR, CODEX_DIR

_SESSIONS = "Optional local Codex sessions directory to recover cache and output from plain logs by session ID."
_TARGET = f"Append-only JSONL destination. Defaults to BS_USAGE_LOG or {DEFAULT_TARGET}. Feed link in feed/."
_TOKENS = ("Input includes cache hits. Codex uses the last cumulative turn.completed input. "
           "Claude adds cache creation and reads to input. cached uses Codex cached_input_tokens, "
           "Claude cache_read_input_tokens or agy cache_read_tokens. agy adds cache reads to input "
           "and maps thinking_tokens to reasoning. Output already includes reasoning. "
           "Cache writes use Claude cache_creation_input_tokens or Codex cache_write_input_tokens. "
           "Unknown fields are null. Plain Codex totals exclude cache hits unless a matching session is supplied. "
           "A Claude result with result_index > 0 (a later result of a resumed session) reports usage for its "
           "last segment only, so tokens come from modelUsage, matching total_cost_usd.")
_TRACE = ("scripts_called lists the distinct tools the job ran (first word of each shell command, "
          "python -m module, scripts/ path, bin wrapper name such as bs-cargo, mcp__server__tool), "
          "from the Claude session transcript with its subagents, the agy conversation with its swarm "
          "members, or Codex --json command items. null when no transcript is found or the log is plain "
          "Codex text. model_calls counts Claude assistant messages, agy planner steps or Codex "
          "token_usage_record entries in the thread's session rollout (null without a rollout). "
          "tool_calls counts every tool call (Codex: --json command, file change, MCP and web search "
          "items). behavior holds wait_calls, empty_wait_yields, reads_whole, reads_targeted, "
          "build_test_calls and orientation_calls; cache_miss_full, gap_before_s, compaction_calls and "
          "compaction_tokens follow (definitions in scripts/chores/_behavior.py). session_id is the CLI's "
          "session (Claude session_id, agy conversation_id, Codex thread_id), the job_id of bs-cargo rows "
          "run without BS_JOB_ID. turns stays the CLI's own count. agy's JSON usage covers the swarm lead only, so agy "
          "rows add transcript_tokens (input with cache reads, cached, output) summed over the lead and "
          "the swarm members it added. Agent names are lowercased.")
_CLAUDE = f"Claude projects directory for session transcripts. Defaults to BS_CLAUDE_PROJECTS or {CLAUDE_DIR}."
_AGY = f"agy brain directory for conversation transcripts. Defaults to BS_AGY_BRAIN or {AGY_DIR}."
_CODEX = (f"Codex sessions directory for rollouts of --json jobs (model_calls, cache misses, compactions). "
          f"Defaults to BS_CODEX_SESSIONS or {CODEX_DIR}.")


@header("Provider fields, total_tokens, duration_ms and wall_ms when known. Cost in key_lines and JSON log. "
        + _TOKENS, path="One Claude/agy JSON or Codex JSONL/text log.", sessions=_SESSIONS, log_dir=LOG_HELP)
def usage_log(path: Location, *, sessions: Location | None = None, log_dir: Location | None = None) -> ChoreResult:
    """Read one agent run. wall_s times the parser, wall_ms times the agent."""
    run = Run("usage", log_dir)
    try:
        data = record(Path(path), sessions=Path(sessions) if sessions else None)
        if not data:
            raise ValueError("no recorded token usage")
        run.write(json.dumps(data))
        run.counts = data["counts"]
        if data["total_cost_usd"] is not None:
            run.lines.append(f"total_cost_usd={data['total_cost_usd']}")
        label = "uncached tokens" if "uncached_total_tokens" in run.counts else "tokens"
        return run.finish(f"{data['provider']} | {run.counts['total_tokens']:,} {label}")
    except (OSError, ValueError, TypeError) as exc:
        run.fail("usage", str(exc))
        return run.finish(Path(path).name)


def _records(run: Run, root: Path, paths: Iterable[Path], sessions: Location | None,
             transcripts: dict[str, Any] | None = None) -> Iterator[tuple[Path, dict[str, Any]]]:
    if not root.is_dir():
        run.fail("scan", f"no directory {root}")
        return
    # Review packets can embed a previous job's response under another name.
    # Prefer launch evidence, then shallower paths, even for sibling packets.
    candidates = (p for p in paths if p.suffix.lower() in {".json", ".jsonl", ".log", ".txt", ".out"}
                  and p.is_file())
    def priority(path: Path) -> tuple[bool, bool, int, Path]:
        return (not path.with_suffix(".exit").is_file(), not path.with_suffix(".start").is_file(),
                len(path.parts), path)

    originals: set[str] = set()
    for path in sorted(candidates, key=priority):
        name = path.relative_to(root).as_posix()
        try:
            data = record(path, sessions=Path(sessions) if sessions else None, transcripts=transcripts)
            if not data:
                continue
            digest = source_hash(path)
            if digest in originals:
                continue
            originals.add(digest)
            data["log_sha256"] = digest
        except (OSError, ValueError, TypeError) as exc:
            run.write(json.dumps(dict(path=name, error=str(exc))))
            run.failure = "scan"
            if not run.lines:
                run.lines.append(f"{name}: {exc}")
            continue
        yield path, data


@header("Runs and total_tokens (all input plus output). Unresolved plain Codex totals appear separately "
        "as uncached_total_tokens. Read log_path as JSONL for each run's path, counts, timing and USD.",
        review_dir="Root to search recursively for .json, .jsonl, .log, .txt and .out runs.",
        sessions=_SESSIONS, log_dir=LOG_HELP)
def usage_scan(review_dir: Location, *, sessions: Location | None = None,
               log_dir: Location | None = None) -> ChoreResult:
    """Index recorded agent runs under review, including interrupted runs with usage."""
    run = Run("usage-scan", log_dir)
    root = Path(review_dir)
    totals = Counter(runs=0, total_tokens=0)
    for path, data in _records(run, root, root.rglob("*"), sessions):
        run.write(json.dumps(dict(path=path.relative_to(root).as_posix(), **data)))
        c = data["counts"]
        totals["runs"] += 1
        if "uncached_total_tokens" in c:
            totals["uncached_total_tokens"] += c["uncached_total_tokens"]
        else:
            totals["total_tokens"] += c["total_tokens"]
    run.counts = dict(totals)
    return run.finish(f"{totals['runs']} runs | breakdown in JSONL")


def ledger_path(target: Location | None) -> Path:
    return Path(target if target is not None else os.getenv("BS_USAGE_LOG") or DEFAULT_TARGET).expanduser()


def _append(run: Run, target: Location | None, rows: list[dict[str, Any]]) -> None:
    path = ledger_path(target)
    written = append_rows(path, rows)
    run.counts.update(appended=written, skipped=len(rows) - written)
    run.lines.append(str(path))
    for row in rows:
        run.write(json.dumps(row))


LIVE_TARGET = "Usage JSONL. Defaults to BS_USAGE_LOG or " + DEFAULT_TARGET + "."


# CLI name -> ledger agent name, as in ARCHIVE. Branches look like linux/<agent>/<JOB>-<suffix>.
_AGENTS = {"claude": ARCHIVE["Claude"][0], "codex": ARCHIVE["Codex"][0], "agy": ARCHIVE["agy"][0]}
# Branch segments that name an agent: ledger names and CLI names.
_KNOWN = set(_AGENTS) | set(_AGENTS.values())


def _branch(cwd: str) -> str | None:
    # Not cached: a long-lived caller may switch branches, and one git call is cheap.
    try:
        out = subprocess.run(["git", "symbolic-ref", "--short", "-q", "HEAD"], cwd=cwd, timeout=10,
                             capture_output=True, text=True, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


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
    match = re.fullmatch(r"[^/]+/([^/]+)/.+", branch or "")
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


@header("Appended and skipped rows. Key lines give the ledger path. " + _TOKENS + " " + _TRACE,
        job_id="Agent job identifier.", agent="Agent name.", model="Model used.", chore_type="Job category.",
        files="Output files in preference order. Uses the first with usage. With only a result or exit "
        "code, logs the first file with null counters.",
        start_file="Start epoch file. Defaults to the .start sibling.", exit_file="Exit code and finish mtime. "
        "Defaults to the .exit sibling.", result="Override the verdict or exit-derived pass/fail.",
        git_sha="Tip revision if known.", commands="Short command descriptions. Defaults to provider command.",
        wait_s="Seconds waiting for a lock.", hold_s="Seconds holding the lock.", peak_rss_mb="Peak RSS in MB.",
        backfilled="Historical job. Skip an existing log_path or matching receipt SHA-256 (log_sha256).",
        target=_TARGET, sessions=_SESSIONS, claude_dir=_CLAUDE, agy_dir=_AGY, codex_dir=_CODEX,
        effort="Stage 12 reasoning effort of the job (low, medium, high, xhigh, max, or provider default). "
               "Defaults to BS_EFFORT, else the model suffix, else the job transcript; null when unknown.",
        log_dir=LOG_HELP)
def log_job(*, job_id: str, agent: str, model: str, chore_type: str, files: Sequence[Location],
            start_file: Location | None = None, exit_file: Location | None = None,
            result: str | None = None, git_sha: str | None = None, commands: Sequence[str] = (),
            wait_s: float | None = None, hold_s: float | None = None, peak_rss_mb: float | None = None,
            backfilled: bool = False, target: Location | None = None,
            sessions: Location | None = None, claude_dir: Location | None = None,
            agy_dir: Location | None = None, log_dir: Location | None = None,
            codex_dir: Location | None = None, effort: str | None = None) -> ChoreResult:
    """Append a finished job to the usage ledger. ok describes logging, independent of the job verdict.
    effort (Stage 12) is written on the row with effort_source: the given effort or BS_EFFORT, else the
    model suffix, else the job's transcript (Claude session effort, Codex turn_context effort, agy model
    suffix); None when unknown. See scripts/chores/_effort.py."""
    run = Run("log-job", log_dir)
    try:
        start = Path(start_file) if start_file else None
        end = Path(exit_file) if exit_file else None
        traced = dict(claude_dir=claude_dir, agy_dir=agy_dir, codex_dir=codex_dir)
        for file in files:
            path = Path(file)
            data = record(path, start, end, Path(sessions) if sessions else None, transcripts=traced)
            if data:
                break
        else:
            if not files:
                raise ValueError("no job files")
            path = Path(files[0])
            if not result and not (end or path.with_suffix(".exit")).is_file():
                raise ValueError("no recorded usage, result or exit code")
            data = record(path, start, end, finished=True, transcripts=traced)
            if data is None:
                raise ValueError("no job record")
        row = job_row(path, data, job_id=job_id, agent=agent, model=model, chore_type=chore_type,
                      commands=commands, exit_file=exit_file, result=result, git_sha=git_sha, wait_s=wait_s,
                      hold_s=hold_s, peak_rss_mb=peak_rss_mb, backfilled=backfilled)
        from ._effort import effort_of
        row["effort"], row["effort_source"] = effort_of(
            [path, *files], model, explicit=effort, claude_dir=claude_dir, agy_dir=agy_dir, codex_dir=codex_dir)
        from ._overhead import fixed_overhead
        row["fixed_overhead"] = fixed_overhead(
            data["provider"], row.get("session_id"), claude_dir=claude_dir, agy_dir=agy_dir,
            codex_dir=codex_dir if codex_dir is not None else sessions)
        _append(run, target, [row])
        return run.finish(f"{job_id} | {row['result']} | {run.counts['appended']} appended")
    except (OSError, ValueError, TypeError) as exc:
        run.fail("log job", str(exc))
        return run.finish(job_id)


@header("Appended and skipped rows. Key lines give the ledger path. Same token and scripts_called "
        "definitions as log_job.",
        review_dir="Archive containing team-wave* and chores-wave1.", target=_TARGET,
        sessions=_SESSIONS, claude_dir=_CLAUDE, agy_dir=_AGY, codex_dir=_CODEX, log_dir=LOG_HELP)
def backfill(review_dir: Location, *, target: Location | None = None,
             sessions: Location | None = None, claude_dir: Location | None = None,
             agy_dir: Location | None = None, log_dir: Location | None = None,
             codex_dir: Location | None = None) -> ChoreResult:
    """Append team jobs, CH1 and OP-C1 once by log path or SHA-256. Qualify repeated names by wave."""
    run = Run("backfill", log_dir)
    root = Path(review_dir)
    paths = list(root.glob("team-wave*/**/*"))
    paths.extend(root / "chores-wave1" / name for name in ("CH1.log", "OP-C1.json"))
    records = list(_records(run, root, paths, sessions, dict(claude_dir=claude_dir, agy_dir=agy_dir,
                                                                codex_dir=codex_dir)))
    names = Counter(p.stem for p, _ in records)
    rows = []
    try:
        for path, data in records:
            job = path.stem if names[path.stem] == 1 else path.relative_to(root).with_suffix("").as_posix()
            agent, model, _ = ARCHIVE[data["provider"]]
            kind = "review" if agent == "opus" else "implementation"
            rows.append(job_row(path, data, job_id=job, agent=agent, model=data["model"] or model,
                                chore_type=kind, backfilled=True))
        _append(run, target, rows)
    except (OSError, ValueError, TypeError) as exc:
        run.fail("backfill", str(exc))
    return run.finish(f"{len(records)} jobs | {run.counts.get('appended', 0)} appended")


if __name__ == "__main__":
    cli(usage_log, usage_scan, log_job, backfill)
