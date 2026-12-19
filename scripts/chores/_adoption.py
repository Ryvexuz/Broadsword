"""bs-cargo --detach-after adoption per job, from the commands the agent actually ran (V1b close-out).

scripts_called records only the command word (bs-cargo), so the scoreboard cannot tell from it whether
a job used --detach-after. This module reads each job's transcript instead and counts the bs-cargo
invocations among the shell commands the agent executed, with and without --detach-after. Prompt or
response text that merely mentions the flag is never counted, and neither is a command that only names
it (echo, grep, a heredoc body): only a simple command whose program is bs-cargo (by name or path,
$DIR/bs-cargo, python -m scripts.chores.cargo, or a shell variable the same command string assigned to
bs-cargo, such as BS=$(command -v bs-cargo || echo .../bs-cargo); "$BS" ...) counts. A cargo run is one
whose action is test, clippy, build or check; it uses the flag when one of bs-cargo's options before the
action is --detach-after <dur> or --detach-after=<dur>. Invocations that run no cargo action (--help/-h,
wait-for, other subcommands) are counted separately and never as runs without the flag.

Where the transcript is found, in order (every file that parses as a transcript counts, once):

- the row's source_files (a string or a list): absolute paths; relative paths such as
  runs/<JOB>/agent-output.json and bare names such as <JOB>.json or <JOB>-<agent>-<role>.json, tried
  under the wave-logs root (BS_WAVE_LOGS, default ~/broadsword-wave-logs) and its runs/ directory. A
  directory resolves to its agent-output.json.
- the row's log_path.

Transcript formats:

- Claude stream events: a JSON list (or JSONL) of events; assistant tool_use blocks named Bash (or
  PowerShell) carry input.command.
- Helium/agy stream: JSONL of {"event": "step_update", "step_update": {"step_index": ..., "tool_info":
  {"name": "run_command", "parameters": {"CommandLine": ...}}}}. The same step_index appears for ACTIVE
  and DONE, so each step_index counts once.
- A CLI result object (claude -p or agy -p JSON output, possibly several appended): it names the session
  (session_id or conversation_id), whose CLI transcript is read the way log_job reads it
  (_transcript: ~/.claude/projects/*/<id>.jsonl plus subagents, or the agy conversation plus its swarm
  members; BS_CLAUDE_PROJECTS and BS_AGY_BRAIN override the directories). The row's own session_id is
  used when the file names it; otherwise every session the file names.

A job with no readable transcript is unknown, never an error.
"""
from __future__ import annotations

from collections.abc import Iterable
import json
import os
from pathlib import Path
import re
from typing import Any

from . import _transcript

WAVE_LOGS = "~/broadsword-wave-logs"
BS_CARGO = {"bs-cargo", "python -m scripts.chores.cargo", "python -m chores.cargo"}
FLAG = "--detach-after"


def wave_roots(wave_logs: Any = None) -> list[Path]:
    root = Path(wave_logs if wave_logs is not None else os.getenv("BS_WAVE_LOGS") or WAVE_LOGS).expanduser()
    return [root, root / "runs"]


def _as_file(path: Path) -> Path | None:
    if path.is_dir():
        path = path / "agent-output.json"
    return path if path.is_file() else None


def candidates(row: dict[str, Any], wave_logs: Any = None) -> list[Path]:
    """Existing files that may hold the row's transcript, in lookup order, without duplicates."""
    sources = row.get("source_files")
    if isinstance(sources, str):
        sources = [sources]
    if not isinstance(sources, list):
        sources = []
    names = [s for s in sources if isinstance(s, str) and s.strip()]
    if isinstance(row.get("log_path"), str) and row["log_path"].strip():
        names.append(row["log_path"])
    found: dict[Path, None] = {}
    for name in names:
        path = Path(name).expanduser()
        options = [path] if path.is_absolute() else [root / path for root in wave_roots(wave_logs)]
        for option in options:
            try:
                file = _as_file(option)
            except OSError:
                file = None
            if file is not None:
                found.setdefault(file.resolve())
                break
    return list(found)


def _objects(text: str) -> list[Any]:
    """Every JSON value in the file, in order: one value (a list contributes its items), JSONL, or
    several appended objects, pretty-printed or not. A value that does not parse (an interrupted write)
    is skipped up to the next line."""
    decoder = json.JSONDecoder()
    out: list[Any] = []
    i, n = 0, len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        try:
            value, i = decoder.raw_decode(text, i)
        except ValueError:
            following = text.find("\n", i)
            if following < 0:
                break
            i = following + 1
            continue
        if isinstance(value, list):
            out.extend(value)
        else:
            out.append(value)
    return out


def claude_event_commands(events: Iterable[Any]) -> list[str]:
    """Bash commands of assistant tool_use blocks in Claude stream events."""
    commands = []
    for event in events:
        if not isinstance(event, dict) or event.get("type") != "assistant":
            continue
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else ():
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            data = block.get("input")
            if block.get("name") in {"Bash", "PowerShell"} and isinstance(data, dict):
                if isinstance(data.get("command"), str):
                    commands.append(data["command"])
    return commands


def helium_step_commands(events: Iterable[Any]) -> list[str]:
    """run_command CommandLines of agy step_update events, each step_index once (ACTIVE and DONE repeat it)."""
    commands = []
    seen: set[Any] = set()
    for event in events:
        if not isinstance(event, dict) or event.get("event") != "step_update":
            continue
        step = event.get("step_update")
        if not isinstance(step, dict):
            continue
        info = step.get("tool_info")
        if not isinstance(info, dict) or info.get("name") != "run_command":
            continue
        parameters = info.get("parameters")
        command = parameters.get("CommandLine") if isinstance(parameters, dict) else None
        if not isinstance(command, str):
            continue
        index = step.get("step_index")
        if index is not None:
            if index in seen:
                continue
            seen.add(index)
        commands.append(command)
    return commands


def _session_commands(ids: list[tuple[str, str]], claude_dir: Any, agy_dir: Any,
                      read: dict[str, list[str]]) -> list[str] | None:
    """Commands of the CLI sessions named by a result object: (kind, id) with kind claude or agy, each pair
    once. read gets each transcript file used with its commands."""
    found = False
    for kind, sid in dict.fromkeys(ids):  # a file naming one session twice reads it once
        if kind == "claude":
            base = _transcript._dir(claude_dir, "BS_CLAUDE_PROJECTS", _transcript.CLAUDE_DIR)
            if not _transcript._UUID.fullmatch(sid):
                continue
            main = next(iter(sorted(base.glob(f"*/{sid}.jsonl"))), None)
            if main is None:
                continue
            found = True
            for file in [main, *sorted(main.with_suffix("").glob("subagents/*.jsonl"))]:
                read.setdefault(str(file), _transcript._claude(file)[0])
        else:
            brain = _transcript._dir(agy_dir, "BS_AGY_BRAIN", _transcript.AGY_DIR)
            members = _transcript.agy_members(sid, brain)
            if members is None:
                continue
            found = True
            for member in members:
                file = brain / member["conversation_id"] / ".system_generated" / "logs" / "transcript_full.jsonl"
                read.setdefault(str(file), list(member["commands"]))
    return [command for commands in read.values() for command in commands] if found else None


def file_commands(path: Path, row: dict[str, Any] | None = None, *, claude_dir: Any = None,
                  agy_dir: Any = None, read: list[str] | None = None,
                  per_file: dict[str, list[str]] | None = None) -> list[str] | None:
    """Shell commands the agent ran according to one file, or None when it is not a readable transcript.
    read, when given, gets the session transcripts a CLI result file led to; per_file gets each of them
    with its own commands."""
    try:
        objects = _objects(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None
    dicts = [o for o in objects if isinstance(o, dict)]
    if any(o.get("event") == "step_update" for o in dicts):
        return helium_step_commands(dicts)
    if any(o.get("type") == "assistant" and isinstance(o.get("message"), dict) for o in dicts):
        return claude_event_commands(dicts)
    ids = []
    for obj in dicts:
        if isinstance(obj.get("session_id"), str) and obj["session_id"]:
            ids.append(("claude", obj["session_id"]))
        elif isinstance(obj.get("conversation_id"), str) and obj["conversation_id"]:
            ids.append(("agy", obj["conversation_id"]))
    own = (row or {}).get("session_id")
    mine = [pair for pair in ids if pair[1] == own]
    if not ids:
        return None
    files: dict[str, list[str]] = {}
    try:
        found = _session_commands(mine or ids, claude_dir, agy_dir, files)
    except OSError:
        return None
    if read is not None:
        read += list(files)
    if per_file is not None:
        per_file.update(files)
    return found


# bs-cargo's own options that take a value (locking.command_cli), its cargo actions, and help flags.
VALUE_OPTIONS = {"--lock-path", "--target", "--log-dir", "--lock-wait-s", FLAG}
ACTIONS = {"test", "clippy", "build", "check"}
HELP = {"-h", "--help"}
_ASSIGNMENT = re.compile(r"(?:^|(?<=[\s;&|({]))(?:(?:export|local|readonly|declare(?:\s+-\w+)?)\s+)?"
                         r"([A-Za-z_]\w*)=")
_NAMES_BS_CARGO = re.compile(r"(?:^|[\s/(`'\"=])bs-cargo(?=$|[\s)`'\"|;&])")


def _value(raw: str, i: int) -> str:
    """The assigned value starting at raw[i]: a $(...) or backquote substitution (balanced), a quoted string,
    or an unquoted word, possibly concatenated."""
    out, n = [], len(raw)
    while i < n and not raw[i].isspace() and raw[i] not in ";&|":
        if raw.startswith("$(", i):
            depth, j = 1, i + 2
            while j < n and depth:
                depth += {"(": 1, ")": -1}.get(raw[j], 0)
                j += 1
        elif raw[i] in "`'\"":
            j = raw.find(raw[i], i + 1)
            j = n if j < 0 else j + 1
        else:
            j = i + 1
        out.append(raw[i:j])
        i = j
    return "".join(out)


def bs_cargo_variables(raw: str) -> set[str]:
    """Shell variables a command string assigns to bs-cargo (BS=$(command -v bs-cargo || echo .../bs-cargo),
    B=/repo/scripts/chores/bin/bs-cargo, export BS_CARGO="..."), for invocations as $B, "$B" or ${B} later in
    the same string. A variable also assigned something else there does not count. Heredoc bodies are
    ignored, as in _transcript.simple_commands."""
    raw = re.sub(r"(?ms)<<-?\s*['\"]?(\w+)['\"]?([^\n]*)\n.*?^\s*\1\s*$", r"\2", raw)
    names: dict[str, bool] = {}
    for match in _ASSIGNMENT.finditer(raw):
        value = _value(raw, match.end())
        is_bs = bool(_NAMES_BS_CARGO.search(value))
        names[match[1]] = names.get(match[1], True) and is_bs
    return {name for name, is_bs in names.items() if is_bs}


def arguments(words: list[str], variables: set[str] = frozenset()) -> list[str] | None:
    """bs-cargo's arguments in one simple command, or None when it does not invoke bs-cargo (directly, by a
    path, as python -m scripts.chores.cargo, or through one of variables)."""
    stripped = _transcript.strip(words)
    if not stripped:
        return None
    first = stripped[0]
    match = re.fullmatch(r"\$\{?(\w+)\}?", first)
    if match:
        return stripped[1:] if match[1] in variables else None
    name = _transcript.program(words)
    if name not in BS_CARGO:
        return None
    if name == "bs-cargo":
        start = 1 if _transcript._tool(first) == "bs-cargo" else 2  # bash .../bs-cargo ...
        return stripped[start:]
    for i, word in enumerate(stripped):
        if word == "-m":
            return stripped[i + 2:]
        if word.startswith("-m") and len(word) > 2:
            return stripped[i + 1:]
    return stripped[1:]


def classify(args: list[str]) -> tuple[str, bool]:
    """(kind, uses --detach-after) of one bs-cargo invocation from its arguments. kind is run (a cargo test,
    clippy, build or check, or an action given by a variable) or other (--help/-h, wait-for or any other
    subcommand bs-cargo rejects, such as fmt, or no action).
    Only bs-cargo's own options before the action count, as its parser reads them."""
    detach = False
    i = 0
    while i < len(args):
        word = args[i]
        if word in HELP:
            return "other", detach
        if word == FLAG or word.startswith(FLAG + "="):
            detach = True
        if word in VALUE_OPTIONS:
            i += 2
            continue
        if word.startswith("-"):
            i += 1
            continue
        # bs-cargo accepts only the cargo actions, so an action from a variable ($a in a for loop over
        # test and clippy, "$@") is a cargo run.
        return ("run" if word in ACTIONS or word.startswith("$") else "other"), detach
    return "other", detach


def tally(commands: Iterable[str]) -> dict[str, int]:
    """runs (bs-cargo cargo runs), detach (those with --detach-after) and other (bs-cargo invocations that
    run no cargo action: --help, wait-for and the like) among executed shell commands."""
    out = dict(runs=0, detach=0, other=0)
    for raw in commands:
        variables = bs_cargo_variables(raw) if "=" in raw else set()
        for words in _transcript.simple_commands(raw):
            args = arguments(words, variables)
            if args is None:
                continue
            kind, detach = classify(args)
            if kind == "other":
                out["other"] += 1
                continue
            out["runs"] += 1
            out["detach"] += detach
    return out


def count(commands: Iterable[str]) -> tuple[int, int]:
    """(bs-cargo cargo runs, those with --detach-after) among executed shell commands; see tally."""
    found = tally(commands)
    return found["runs"], found["detach"]


def job(row: dict[str, Any], *, wave_logs: Any = None, claude_dir: Any = None,
        agy_dir: Any = None) -> dict[str, Any]:
    """transcripts (the files that gave commands), sources (the row files they came from),
    bs_cargo_calls, detach_after_calls and adopted (yes, no or unknown) of one job row."""
    commands: list[str] = []
    used: list[str] = []
    sources: list[str] = []
    for path in candidates(row, wave_logs):
        read: list[str] = []
        per_file: dict[str, list[str]] = {}
        found = file_commands(path, row, claude_dir=claude_dir, agy_dir=agy_dir, read=read, per_file=per_file)
        if found is None:
            continue
        sources.append(str(path))
        if not per_file:
            per_file = {str(path): found}
        for file, file_commands_ in per_file.items():
            if file in used:
                continue  # another source file already led to this transcript
            used.append(file)
            commands += file_commands_
    if not sources:
        return dict(transcripts=[], sources=[], bs_cargo_calls=None, detach_after_calls=None,
                    bs_cargo_other_calls=None, adopted="unknown")
    found_tally = tally(commands)
    return dict(transcripts=used, sources=sources, bs_cargo_calls=found_tally["runs"],
                detach_after_calls=found_tally["detach"], bs_cargo_other_calls=found_tally["other"],
                adopted="yes" if found_tally["detach"] else "no")
