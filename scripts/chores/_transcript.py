"""Read-only lookups of the commands an agent job ran, from its CLI transcript.

Claude: ``<claude_dir>/*/<session_id>.jsonl`` plus ``<session_id>/subagents/*.jsonl``.
Bash ``tool_use`` blocks give commands; ``mcp__*`` tool names are kept as tools.
Model calls count distinct assistant message ids.
agy: ``<agy_dir>/<conversation_id>/.system_generated/logs/transcript_full.jsonl`` plus
the transcripts of swarm members it added. ``run_command`` calls give commands.
Model calls count PLANNER_RESPONSE steps. Their per-step token counts give
transcript_tokens for the whole swarm, since agy's JSON usage covers the lead only.
Codex: ``codex exec --json`` logs carry ``command_execution`` items inline. Plain
text logs do not, so their commands stay unknown. Codex does not report model calls.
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


def program(words: list[str]) -> str | None:
    """Tool name of one simple command, or None for shell builtins and control words."""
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
                return _tool(arg)
        return "python"
    if name in {"bash", "sh", "zsh"} and len(words) > 1 and not words[1].startswith("-"):
        return _tool(words[1])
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


def simple_commands(raw: str, functions: set[str] | None = None) -> Iterator[list[str]]:
    """Words of each simple command in a shell string, without running anything."""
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
        yield words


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


def _claude(path: Path) -> tuple[list[str], set[str]]:
    commands, messages = [], set()
    for event in _jsonl(path, '"assistant"'):
        message = event.get("message")
        if event.get("type") != "assistant" or not isinstance(message, dict):
            continue
        messages.add(str(message.get("id") or event.get("uuid")))
        for block in message.get("content") or ():
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = block.get("name") or ""
            data = block.get("input") or {}
            if name in {"Bash", "PowerShell"} and isinstance(data.get("command"), str):
                commands.append(data["command"])
            elif name.startswith("mcp__"):
                commands.append(name)
    return commands, messages


def claude_trace(session_id: str, claude_dir: Path) -> dict[str, Any] | None:
    if not _UUID.fullmatch(session_id):
        return None
    main = next(iter(sorted(claude_dir.glob(f"*/{session_id}.jsonl"))), None)
    if main is None:
        return None
    commands, messages = _claude(main)
    for sub in sorted(main.with_suffix("").glob("subagents/*.jsonl")):
        more, ids = _claude(sub)
        commands += more
        messages |= ids
    return dict(scripts_called=tools(commands), model_calls=len(messages))


def agy_trace(conversation_id: str, agy_dir: Path) -> dict[str, Any] | None:
    pending, seen = [conversation_id], set()
    commands, calls, found = [], 0, False
    sums = dict(input=0, cached=0, output=0)
    while pending:
        cid = pending.pop(0)
        if cid in seen or not _UUID.fullmatch(cid):
            continue
        seen.add(cid)
        path = agy_dir / cid / ".system_generated" / "logs" / "transcript_full.jsonl"
        if not path.is_file():
            continue
        found = True
        for step in _jsonl(path, '"type"'):
            if step.get("type") == "PLANNER_RESPONSE":
                calls += 1
                for key, name in (("input", "input_tokens"), ("cached", "cache_read_tokens"),
                                  ("output", "output_tokens")):
                    try:
                        sums[key] += int(step.get(name) or 0)
                    except (TypeError, ValueError):
                        pass
                for call in step.get("tool_calls") or ():
                    args = call.get("args") if isinstance(call, dict) else None
                    if not isinstance(args, dict):
                        continue
                    if call.get("name") == "run_command" and isinstance(args.get("CommandLine"), str):
                        commands.append(args["CommandLine"])
                    elif str(call.get("name", "")).startswith("mcp"):
                        commands.append("mcp__" + call["name"].removeprefix("mcp").strip("_"))
            elif step.get("type") == "GENERIC" and '"status":"added"' in str(step.get("content")):
                # Swarm members run in their own conversations.
                pending += re.findall(r'"conversation_id":"([0-9a-fA-F-]+)"', step["content"])
    if not found:
        return None
    # agy's JSON usage covers the lead conversation only. Input includes cache reads,
    # as in the ledger's tokens.
    sums["input"] += sums["cached"]
    return dict(scripts_called=tools(commands), model_calls=calls, transcript_tokens=sums)


def codex_commands(text: str) -> list[str] | None:
    """Commands from a ``codex exec --json`` log. None for plain text logs."""
    commands, structured = [], False
    for line in text.splitlines():
        if not line.lstrip().startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or not str(event.get("type", "")).startswith(("thread.", "turn.", "item.")):
            continue
        structured = True
        item = event.get("item")
        if (event.get("type") == "item.completed" and isinstance(item, dict)
                and item.get("type") == "command_execution" and isinstance(item.get("command"), str)):
            commands.append(item["command"])
        elif (event.get("type") == "item.completed" and isinstance(item, dict)
                and item.get("type") == "mcp_tool_call"):
            commands.append(f"mcp__{item.get('server', '')}__{item.get('tool', '')}")
    return commands if structured else None


def _dir(value: Any, env: str, default: str) -> Path:
    return Path(value if value is not None else os.getenv(env) or default).expanduser()


def trace(provider: str, obj: Any, text: str, *, claude_dir: Any = None,
          agy_dir: Any = None) -> dict[str, Any]:
    """scripts_called and model_calls, each None when the transcript is unavailable."""
    found = None
    try:
        if provider == "Claude" and isinstance(obj, dict) and isinstance(obj.get("session_id"), str):
            found = claude_trace(obj["session_id"], _dir(claude_dir, "BS_CLAUDE_PROJECTS", CLAUDE_DIR))
        elif provider == "agy" and isinstance(obj, dict) and isinstance(obj.get("conversation_id"), str):
            found = agy_trace(obj["conversation_id"], _dir(agy_dir, "BS_AGY_BRAIN", AGY_DIR))
        elif provider == "Codex":
            commands = codex_commands(text)
            if commands is not None:
                found = dict(scripts_called=tools(commands), model_calls=None)
    except OSError:
        found = None  # an unreadable transcript is unknown, not empty
    return found or dict(scripts_called=None, model_calls=None)
