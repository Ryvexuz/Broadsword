"""Read-only lookups of the commands an agent job ran, from its CLI transcript.

Claude: ``<claude_dir>/*/<session_id>.jsonl`` plus ``<session_id>/subagents/*.jsonl``.
Bash ``tool_use`` blocks give commands; ``mcp__*`` tool names are kept as tools.
Model calls count distinct assistant message ids.
agy: ``<agy_dir>/<conversation_id>/.system_generated/logs/transcript_full.jsonl`` plus
the transcripts of swarm members it added. ``run_command`` calls give commands.
Model calls count PLANNER_RESPONSE steps. Their per-step token counts give
transcript_tokens for the whole swarm, since agy's JSON usage covers the lead only.
Codex: ``codex exec --json`` logs carry ``command_execution`` items inline. Plain
text logs do not, so their commands stay unknown. The --json log has no per-request
record; model calls come from the thread's session rollout
``<codex_dir>/YYYY/MM/DD/rollout-<time>-<thread_id>.jsonl`` (one token_usage_record per
response id; in all 102 local rollouts these sum exactly to the thread total).
Tool calls and behaviour counts: see _behavior.py.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator
import json
import os
from pathlib import Path
import re
import shlex
from typing import Any

CLAUDE_DIR = "~/.claude/projects"
AGY_DIR = "~/.gemini/antigravity-cli/brain"
_UUID = re.compile(r"[0-9a-fA-F-]{8,64}")
_BUILTIN = {"cd", "export", "set", "unset", "true", "false", ":", "exit", "return", "shift", "local",
            "read", "wait", "echo", "printf", "[", "[[", "test", "for", "case", "esac", "done", "fi",
            "}", ")", "source", ".", "alias", "trap", "pushd", "popd", "declare", "eval", "else",
            "break", "continue", "type", "hash", "shopt", "umask", "ulimit", "let", "in"}
_KEYWORDS = {"if", "then", "elif", "do", "while", "until", "!", "{", "(", "time", "nohup", "command",
             "exec", "builtin", "sudo"}
_PYTHON = re.compile(r"(?i)python[\d.]*(?:\.exe)?|py(?:\.exe)?")


def _tool(word: str) -> str:
    word = word.replace("\\", "/")
    if "/" not in word:
        return word
    if "/bin/" in word or word.startswith("bin/"):
        return word.rsplit("/", 1)[1]
    match = re.search(r"(?:^|/)(scripts/\S+)$", word)
    if match:
        return match[1]
    if word.startswith(("/", "~", "$")) or re.match(r"^[A-Za-z]:/", word):
        return word.rsplit("/", 1)[1]
    return word.removeprefix("./")


def strip(words: list[str]) -> list[str]:
    """The command without leading assignments, control words and env/timeout/nice/stdbuf."""
    words = list(words)
    while words:
        first = words[0]
        if re.fullmatch(r"\w+=.*", first) or first in _KEYWORDS:
            words.pop(0)
        elif first == "env":
            words.pop(0)
            while words and (words[0].startswith("-") or "=" in words[0]):
                words.pop(0)
        elif first in {"timeout", "nice", "stdbuf"}:
            words.pop(0)
            while words and (words[0].startswith("-") or re.fullmatch(r"[\d.]+[smhd]?", words[0])):
                words.pop(0)
        else:
            break
    return words


_BS_SUBCOMMAND = re.compile(r"[a-z][a-z0-9_-]*")


def program(words: list[str]) -> str | None:
    """Tool name of one simple command, or None for shell builtins and control words."""
    words = strip(words)
    if (not words or words[0] in _BUILTIN or words[0].startswith(("#", "-", "<(", "`")) or "=" in words[0]
            or (words[0].startswith("$") and "/" not in words[0])):
        return None
    name = _tool(words[0])
    if _PYTHON.fullmatch(name.rsplit("/", 1)[-1]):
        args = words[1:]
        for i, arg in enumerate(args):
            if arg == "-m" and i + 1 < len(args):
                return "python -m " + args[i + 1]
            if arg.startswith("-m") and len(arg) > 2:
                return "python -m " + arg[2:]
            if arg in {"-c", "-"}:
                return "python"
            if not arg.startswith("-"):
                inner = _tool(arg)
                return _bs_subcommand(inner, args[i + 1:]) if inner == "bs" else inner
        return "python"
    if name in {"bash", "sh", "zsh"} and len(words) > 1 and not words[1].startswith("-"):
        inner = _tool(words[1])
        rest = words[2:]
        return _bs_subcommand(inner, rest) if inner == "bs" else inner
    return _bs_subcommand(name, words[1:]) if name == "bs" else name


def _bs_subcommand(name: str, rest: list[str]) -> str:
    """'bs <subcommand>' for the bs dispatcher, so 'bs code' (Stage 2) and 'bs run' (Stage 5) stay apart.

    scripts_called used to record only the command word 'bs'. A bare 'bs', 'bs --help' or an option
    before the subcommand is still recorded as 'bs'."""
    if rest and _BS_SUBCOMMAND.fullmatch(rest[0]):
        return f"{name} {rest[0]}"
    return name


_SEPARATORS = {";", ";;", "&", "&&", "|", "||", "|&", "(", ")", "\n"}


def _substitutions(word: str) -> Iterator[str]:
    """Bodies of $(...) and backquotes kept inside one quoted word."""
    i = 0
    while i < len(word):
        if word.startswith("$(", i) and not word.startswith("$((", i):
            depth, j = 1, i + 2
            while j < len(word) and depth:
                depth += {"(": 1, ")": -1}.get(word[j], 0)
                j += 1
            yield word[i + 2:j - 1]
            i = j
        elif word[i] == "`" and "`" in word[i + 1:]:
            j = word.index("`", i + 1)
            yield word[i + 1:j]
            i = j + 1
        else:
            i += 1


def simple_commands(raw: str, functions: set[str] | None = None,
                    ends: list[str] | None = None) -> Iterator[list[str]]:
    """Words of each simple command in a shell string, without running anything.
    ends, when given, gets the separator after each top-level command just before it is
    yielded ("" at the end). Commands inside $(...) add nothing to it."""
    functions = set() if functions is None else functions
    if re.match(r"^(?:/\S*/)?(?:ba|z)?sh -\w*c ", raw):
        try:
            parts = shlex.split(raw)
        except ValueError:
            parts = []
        if len(parts) == 3:  # Codex wraps commands in bash -lc '...'; anything chained after stays
            raw = parts[2]
    raw = re.sub(r"(?ms)<<-?\s*['\"]?(\w+)['\"]?([^\n]*)\n.*?^\s*\1\s*$", r"\2", raw)  # heredoc bodies
    raw = raw.replace("\\\n", " ")
    lex = shlex.shlex(raw, posix=True, punctuation_chars="();<>|&\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.commenters = ""
    words: list[str] = []
    case = 0          # nesting depth of case statements
    pattern = False   # inside a case pattern, up to its closing parenthesis
    skip = arithmetic = False
    try:
        for token in lex:
            if skip:
                skip = False
                continue
            if arithmetic or "((" in token:
                arithmetic = "))" not in token or token.startswith("((") and token.count(")") < 2
                continue
            if pattern:
                if token == ")":
                    pattern = False
                elif token == "esac":
                    pattern, case = False, case - 1
                continue
            if token and set(token) <= set("<>&") and ("<" in token or ">" in token):
                skip = True  # a redirection and its target
                if words and words[-1].isdigit():
                    words.pop()  # the redirected descriptor
                continue
            if words[:1] == ["case"] and token == "in":
                case, pattern, words = case + 1, True, []
                continue
            if token in _SEPARATORS or (token and set(token) <= set(";&|()\n")):
                if ";;" in token and case:
                    pattern = True
                if token.startswith("(") and len(words) == 1 and not words[0].endswith("$"):
                    functions.add(words[0])  # a function definition
                    words = []
                elif words:
                    if words[0] not in functions:
                        if ends is not None:
                            ends.append(token)
                        yield words
                    words = []
                continue
            if token == "esac":
                case = max(case - 1, 0)
                continue
            for body in _substitutions(token):
                yield from simple_commands(body, functions)
            words.append(token)
    except ValueError:  # unbalanced quotes in a truncated command
        pass
    if words and words[0] not in functions:
        if ends is not None:
            ends.append("")
        yield words


def pipelines(raw: str, nested: list[bool] | None = None) -> list[list[list[str]]]:
    """Simple commands grouped into pipelines (joined by | or |&). Commands inside
    $(...) or backquotes form pipelines of their own; nested, when given, gets True
    for those and False for top-level pipelines."""
    ends: list[str] = []
    out: list[list[list[str]]] = []
    joined, seen, depth = False, 0, 0
    for words in simple_commands(raw, ends=ends):
        if len(ends) == seen:
            out.append([words])  # quoted "$(...)": ends did not grow
            if nested is not None:
                nested.append(True)
            continue
        seen = len(ends)
        if joined and out:
            out[-1].append(words)
        else:
            out.append([words])
            if nested is not None:
                nested.append(depth > 0)
        end = ends[-1]
        joined = end in {"|", "|&"}
        if end.startswith("(") and words[-1].endswith("$"):
            depth += 1  # an unquoted $( ... ) follows
        elif end.startswith(")") and depth:
            depth -= 1
    return out


def tools(commands: Iterable[str]) -> list[str]:
    """Distinct tools in first-use order."""
    seen: dict[str, None] = {}
    for raw in commands:
        if raw.startswith("mcp__"):
            seen.setdefault(raw)
            continue
        for words in simple_commands(raw):
            name = program(words)
            if name:
                seen.setdefault(name)
    return list(seen)


def _jsonl(path: Path, needle: str) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8", errors="replace") as src:
        for line in src:
            if needle not in line:
                continue
            try:
                event = json.loads(line)
            except ValueError:  # an interrupted write
                continue
            if isinstance(event, dict):
                yield event


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _claude(path: Path, conv: Any = None) -> tuple[list[str], set[str]]:
    """Commands and assistant message ids. conv (a _behavior.Conversation) also gets
    every tool call, model request, wake-up and compact_boundary event."""
    commands, messages = [], set()
    last: list[Any] = []  # [message id, made a tool call] of the latest assistant message
    for event in _jsonl(path, '"type"'):
        kind = event.get("type")
        message = event.get("message")
        if kind == "system" and event.get("subtype") == "compact_boundary" and conv is not None:
            conv.compaction(None)
        if kind == "user" and isinstance(message, dict) and conv is not None:
            content = message.get("content")
            result = isinstance(content, list) and any(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in content)
            if not result and last and not last[1]:
                conv.empty_yield()  # woken by a task notification or a scheduled wake-up
            conv.trigger(event.get("timestamp"))
            last = []
        if kind != "assistant" or not isinstance(message, dict):
            continue
        mid = str(message.get("id") or event.get("uuid"))
        if mid not in messages and conv is not None:
            usage = message.get("usage") if isinstance(message.get("usage"), dict) else {}
            # An omitted or null cache_read_input_tokens is a full miss (0 cached), as for agy and Codex.
            conv.request(event.get("timestamp"),
                         sum(_int(usage.get(k)) for k in ("input_tokens", "cache_creation_input_tokens",
                                                          "cache_read_input_tokens")) if usage else None,
                         _int(usage.get("cache_read_input_tokens")) if usage else None)
        if not last or last[0] != mid:
            last = [mid, False]
        messages.add(mid)
        for block in message.get("content") or ():
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = block.get("name") or ""
            data = block.get("input") if isinstance(block.get("input"), dict) else {}
            last[1] = True
            command = data.get("command") if name in {"Bash", "PowerShell"} else None
            if isinstance(command, str):
                commands.append(command)
            elif name.startswith("mcp__"):
                commands.append(name)
            if conv is not None:
                conv.call(name, command=command if isinstance(command, str) else None,
                          targeted="offset" in data or "limit" in data)
    return commands, messages


def claude_trace(session_id: str, claude_dir: Path) -> dict[str, Any] | None:
    from ._behavior import Conversation, summarize

    if not _UUID.fullmatch(session_id):
        return None
    main = next(iter(sorted(claude_dir.glob(f"*/{session_id}.jsonl"))), None)
    if main is None:
        return None
    convs = [Conversation()]
    commands, messages = _claude(main, convs[0])
    for sub in sorted(main.with_suffix("").glob("subagents/*.jsonl")):
        convs.append(Conversation())
        more, ids = _claude(sub, convs[-1])
        commands += more
        messages |= ids
    return dict(scripts_called=tools(commands), model_calls=len(messages), **summarize(convs))


_ADDED = re.compile(r'\{[^{}]*"status":"added"[^{}]*\}')


def agy_members(conversation_id: str, agy_dir: Path) -> list[dict[str, Any]] | None:
    """Each conversation of an agy job, lead first, then the swarm members it added (breadth first):
    conversation_id, name ("lead", or the member name from the "added" result), parent, commands,
    model_calls, tokens (uncached input, cached input and output summed over PLANNER_RESPONSE steps)
    and conv (a _behavior.Conversation). None when the lead's transcript is missing; a member
    whose transcript is missing is left out, as in agy_trace."""
    from ._behavior import Conversation

    pending: list[tuple[str, str, str | None]] = [(conversation_id, "lead", None)]
    seen: set[str] = set()
    members = []
    while pending:
        cid, name, parent = pending.pop(0)
        if cid in seen or not _UUID.fullmatch(cid):
            continue
        seen.add(cid)
        path = agy_dir / cid / ".system_generated" / "logs" / "transcript_full.jsonl"
        if not path.is_file():
            continue
        conv = Conversation()
        commands: list[str] = []
        calls = 0
        tokens = dict(uncached=0, cached=0, output=0)
        idle = False  # the previous step was a planner step without tool calls
        for step in _jsonl(path, '"type"'):
            kind = step.get("type")
            if idle and kind == "SYSTEM_MESSAGE":
                conv.empty_yield()  # woken by a background task, the swarm board or a monitor tick
            idle = False
            if kind == "PLANNER_RESPONSE":
                calls += 1
                for key, field in (("uncached", "input_tokens"), ("cached", "cache_read_tokens"),
                                   ("output", "output_tokens")):
                    tokens[key] += _int(step.get(field))
                conv.request(step.get("created_at"),
                             _int(step.get("input_tokens")) + _int(step.get("cache_read_tokens")),
                             _int(step.get("cache_read_tokens")))
                idle = not step.get("tool_calls")
                for call in step.get("tool_calls") or ():
                    if not isinstance(call, dict):
                        continue
                    args = call.get("args")
                    if args is None:
                        args = {}  # a zero-argument tool call is still a tool call
                    if not isinstance(args, dict):
                        continue
                    tool = str(call.get("name", ""))
                    command = args.get("CommandLine") if tool == "run_command" else None
                    if isinstance(command, str):
                        commands.append(command)
                    elif tool.startswith("mcp"):
                        commands.append("mcp__" + tool.removeprefix("mcp").strip("_"))
                    conv.call(tool, command=command if isinstance(command, str) else None,
                              targeted=any(k in args for k in ("StartLine", "EndLine", "ByteOffset")),
                              wait=tool == "manage_task" and str(args.get("Action")).lower() != "kill")
                continue
            conv.trigger(step.get("created_at"))
            content = step.get("content")
            if kind == "GENERIC" and '"status":"added"' in str(content):
                # Swarm members run in their own conversations. Names come from flat "added" objects.
                names = {}
                for added in _ADDED.findall(str(content)):
                    found = re.search(r'"conversation_id":"([0-9a-fA-F-]+)"', added)
                    label = re.search(r'"name":"([^"\\]*)"', added)
                    if found and label:
                        names[found[1]] = label[1]
                pending += [(member, names.get(member, "member"), cid) for member in
                            re.findall(r'"conversation_id":"([0-9a-fA-F-]+)"', str(content))]
        members.append(dict(conversation_id=cid, name=name, parent=parent, commands=commands,
                            model_calls=calls, tokens=tokens, conv=conv))
    return members or None


def agy_trace(conversation_id: str, agy_dir: Path) -> dict[str, Any] | None:
    from ._behavior import summarize

    members = agy_members(conversation_id, agy_dir)
    if members is None:
        return None
    # agy's JSON usage covers the lead conversation only. Input includes cache reads,
    # as in the ledger's tokens.
    sums = dict(input=0, cached=0, output=0)
    for member in members:
        tokens = member["tokens"]
        sums["input"] += tokens["uncached"] + tokens["cached"]
        sums["cached"] += tokens["cached"]
        sums["output"] += tokens["output"]
    commands = [command for member in members for command in member["commands"]]
    return dict(scripts_called=tools(commands), model_calls=sum(m["model_calls"] for m in members),
                transcript_tokens=sums, **summarize([m["conv"] for m in members], compaction="none"))


def _codex_events(text: str) -> Iterator[dict[str, Any]]:
    for line in text.splitlines():
        if not line.lstrip().startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and str(event.get("type", "")).startswith(("thread.", "turn.", "item.")):
            yield event


def codex_commands(text: str) -> list[str] | None:
    """Commands from a ``codex exec --json`` log. None for plain text logs."""
    commands, structured = [], False
    for event in _codex_events(text):
        structured = True
        item = event.get("item")
        if (event.get("type") == "item.completed" and isinstance(item, dict)
                and item.get("type") == "command_execution" and isinstance(item.get("command"), str)):
            commands.append(item["command"])
        elif (event.get("type") == "item.completed" and isinstance(item, dict)
                and item.get("type") == "mcp_tool_call"):
            commands.append(f"mcp__{item.get('server', '')}__{item.get('tool', '')}")
    return commands if structured else None


CODEX_ITEMS = {"command_execution", "file_change", "mcp_tool_call", "web_search"}


def codex_rollouts(thread_id: str, codex_dir: Path) -> list[Path]:
    """Session rollouts of one thread: <codex_dir>/YYYY/MM/DD/rollout-<time>-<thread>.jsonl."""
    if not _UUID.fullmatch(thread_id) or not codex_dir.is_dir():
        return []
    return sorted(codex_dir.glob(f"*/*/*/rollout-*-{thread_id}.jsonl"))


def _codex_rollout(path: Path, conv: Any, responses: set[str]) -> None:
    """Model requests (token_usage_record), tool results, compactions and write_stdin polls."""
    previous = None  # input plus output of the request just before, if nothing came between
    for event in _jsonl(path, '"type"'):
        kind = event.get("type")
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        if kind == "token_usage_record":
            usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
            rid = str(payload.get("response_id") or event.get("ordinal"))
            if rid in responses:
                continue  # the same request in another file of a resumed thread
            responses.add(rid)
            conv.request(event.get("timestamp"), _int(usage.get("input_tokens")),
                         _int(usage.get("cached_input_tokens")))
            previous = _int(usage.get("input_tokens")) + _int(usage.get("output_tokens"))
        elif kind == "compacted":
            conv.compaction(previous)
            previous = None
        elif kind == "response_item":
            previous = None
            ptype = str(payload.get("type", ""))
            if ptype.endswith("_output") or payload.get("role") == "user":
                conv.trigger(event.get("timestamp"))
            elif ptype == "function_call" and payload.get("name") == "write_stdin":
                conv.counts["wait_calls"] += 1
            elif (ptype == "custom_tool_call" and payload.get("name") != "apply_patch"
                  and isinstance(payload.get("input"), str)):  # a patch may quote write_stdin(
                conv.counts["wait_calls"] += payload["input"].count("write_stdin(")


def codex_trace(text: str, codex_dir: Path) -> dict[str, Any] | None:
    """--json items give commands and tool calls. The session rollout, when found, gives
    model requests, cache misses and compactions."""
    from ._behavior import Conversation, summarize

    commands = codex_commands(text)
    if commands is None:
        return None
    conv, thread = Conversation(), None
    for event in _codex_events(text):
        item = event.get("item")
        if event.get("type") == "thread.started" and isinstance(event.get("thread_id"), str):
            thread = thread or event["thread_id"]
        if event.get("type") != "item.completed" or not isinstance(item, dict) or item.get("type") not in CODEX_ITEMS:
            continue
        kind = item["type"]
        if kind == "mcp_tool_call":
            kind = f"mcp__{item.get('server', '')}__{item.get('tool', '')}"
        command = item.get("command") if isinstance(item.get("command"), str) else None
        conv.call(kind, command=command, edit=kind == "file_change")
    responses: set[str] = set()
    rollouts = codex_rollouts(thread, codex_dir) if thread else []
    for path in rollouts:
        _codex_rollout(path, conv, responses)
    seen = bool(responses)
    return dict(scripts_called=tools(commands), model_calls=len(responses) if seen else None,
                **summarize([conv], requests=seen, compaction="tokens" if seen else "none", yields=False))


def _dir(value: Any, env: str, default: str) -> Path:
    return Path(value if value is not None else os.getenv(env) or default).expanduser()


CODEX_DIR = "~/.codex/sessions"


def trace(provider: str, obj: Any, text: str, *, claude_dir: Any = None,
          agy_dir: Any = None, codex_dir: Any = None) -> dict[str, Any]:
    """scripts_called, model_calls, tool_calls, behavior and the cache and compaction
    fields (see _behavior), each None when the transcript is unavailable."""
    from ._behavior import EMPTY

    found = None
    try:
        if provider == "Claude" and isinstance(obj, dict) and isinstance(obj.get("session_id"), str):
            found = claude_trace(obj["session_id"], _dir(claude_dir, "BS_CLAUDE_PROJECTS", CLAUDE_DIR))
        elif provider == "agy" and isinstance(obj, dict) and isinstance(obj.get("conversation_id"), str):
            found = agy_trace(obj["conversation_id"], _dir(agy_dir, "BS_AGY_BRAIN", AGY_DIR))
        elif provider == "Codex":
            found = codex_trace(text, _dir(codex_dir, "BS_CODEX_SESSIONS", CODEX_DIR))
    except OSError:
        found = None  # an unreadable transcript is unknown, not empty
    return dict(found or dict(scripts_called=None, model_calls=None, **EMPTY), session_id=session_id(provider, obj, text))


def session_id(provider: str, obj: Any, text: str) -> str | None:
    """The CLI's own session id: Claude session_id, agy conversation_id, Codex thread_id. bs-cargo and
    bs-lock rows record the same id as job_id when no BS_JOB_ID is set, so the scoreboard joins them."""
    key = {"Claude": "session_id", "agy": "conversation_id"}.get(provider)
    if key:
        value = obj.get(key) if isinstance(obj, dict) else None
        return value if isinstance(value, str) and value else None
    for event in _codex_events(text):
        if event.get("type") == "thread.started" and isinstance(event.get("thread_id"), str):
            return event["thread_id"]
    return None
