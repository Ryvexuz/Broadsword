"""Stage 7: stale-observation report (read-only).

stale_report(job) reads one agent job's session log and lists tool results that were later
superseded inside the same job:

- reread: an earlier read of a file (Read / read_file, or a shell cat/head/tail/sed -n/nl/bs code read)
  whose line range overlaps a later read of the same file.
- build: earlier build/test/check/fmt output (cargo, bs-cargo, bs-verify, check_suite, rustfmt,
  pytest/unittest, ...) replaced by a later run of the same command kind (same tool, action,
  package/test selection; flags, env, target dir and wrappers ignored). Background runs count
  through their completion message (agy) or the later read of their output file (Claude).
- edit: an earlier edit/write confirmation superseded by a later edit/write of the same file or a
  later read of that file. Confirmations with no later touch are reported separately as
  "edit_carried_forward" (not counted as superseded).

For each superseded result: token size (ceil(chars/4) of the text as it entered the context),
carried_requests (later model requests in the job that carried it), lifetime_tokens
(size x carried_requests) and stale_lifetime_tokens (size x requests after it was superseded).
Logs: Claude Code sessions (~/.claude/projects/*/<session>.jsonl), agy transcripts
(~/.gemini/antigravity-cli/brain/<conversation>/.system_generated/logs/transcript_full.jsonl) and
Codex rollouts (~/.codex/sessions/*/*/*/rollout-*-<thread>.jsonl). Nothing is written or modified.

CLI: python3 -m scripts.chores.stale JOB [JOB ...] [--stage5-6] [--recent N] [--since ISO] [--json]
     [--markdown] [--items]   (JOB: job id in review/backlog-wave, a job .json, or a session log)
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime
import glob
import json
import os
from pathlib import Path
import posixpath
import re
import shlex
import statistics
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CATEGORIES = ("reread", "build", "edit")
_UUID = r"[0-9a-fA-F-]{8,64}"
WHOLE: tuple[int, int] = (1, 10**9)


def tokens_of(text: str) -> int:
    return (len(text) + 3) // 4


def _expand(p: str | Path) -> Path:
    return Path(os.path.expanduser(str(p)))


# ---------------------------------------------------------------- shell parsing

_ASSIGN = re.compile(r"^\w+=")
_WRAPPERS = {"timeout", "nice", "stdbuf", "env", "command", "time", "nohup", "sudo", "exec"}
_READERS = {"cat", "head", "tail", "nl", "less", "more", "bat"}

Range = tuple[int, int]  # inclusive 1-based lines; WHOLE = whole file; (-n, big) = last n lines


def _split_commands(raw: str) -> list[list[str]]:
    """Simple commands of a shell string (best effort; falls back to whitespace split)."""
    try:
        lex = shlex.shlex(raw.replace("\n", " ; "), posix=True, punctuation_chars=";&|()")
        lex.whitespace_split = True
        words = list(lex)
    except ValueError:
        words = raw.replace(";", " ; ").split()
    out: list[list[str]] = [[]]
    for w in words:
        if w and set(w) <= set(";&|()"):
            out.append([])
        else:
            out[-1].append(w)
    return [c for c in out if c]


def _strip(words: list[str]) -> list[str]:
    words = [w for w in words if not re.fullmatch(r"\d?>>?.*|\d?<.*", w)]
    while words:
        if _ASSIGN.match(words[0]):
            words.pop(0)
        elif words[0] in _WRAPPERS:
            words.pop(0)
            while words and (words[0].startswith("-") or _ASSIGN.match(words[0])
                             or re.fullmatch(r"[\d.]+[smhd]?", words[0])):
                words.pop(0)
        else:
            break
    return words


def _prog(word: str) -> str:
    return word.rsplit("/", 1)[-1]


def _norm_path(path: str, cwd: str | None) -> str:
    path = str(path).strip("'\"")
    if path.startswith("~"):
        path = os.path.expanduser(path)
    path = path.replace("\\", "/")
    if cwd:
        cwd = str(cwd).strip("'\"").replace("\\", "/")
    is_abs = path.startswith("/") or bool(re.match(r"^[A-Za-z]:/", path))
    if not is_abs and cwd:
        path = posixpath.join(cwd, path)
    return posixpath.normpath(path)


def _is_file_arg(w: str) -> bool:
    return bool(w) and not w.startswith("-") and w not in {"-", "/dev/null"} and not re.fullmatch(r"\d+", w)


@dataclass
class ShellInfo:
    reads: list[tuple[str, Range]] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    build_key: str | None = None
    log_reads: list[str] = field(default_factory=list)  # background output/log files read
    only_reads: bool = False


_CARGO_ACTIONS = {"test", "check", "build", "clippy", "fmt", "nextest", "doc", "bench"}
_FLAG_VALUE = {"--manifest-path", "--target-dir", "-j", "--jobs", "--target", "--profile", "--color",
               "--message-format", "-Z", "--config", "--edition"}


def _cargo_key(args: list[str]) -> str | None:
    i = 0
    while i < len(args) and args[i].startswith("+"):
        i += 1
    if i >= len(args) or args[i] not in _CARGO_ACTIONS:
        return None
    action = args[i]
    rest = args[i + 1:]
    if action == "nextest" and rest[:1] == ["run"]:
        rest = rest[1:]
    sel: list[str] = []
    filters: list[str] = []
    j = 0
    after_dd = False
    while j < len(rest):
        a = rest[j]
        if a == "--":
            after_dd = True
        elif a in {"-p", "--package", "--test", "--bin", "--example", "--bench"} and j + 1 < len(rest):
            sel.append(f"{a.lstrip('-')}={rest[j + 1]}")
            j += 1
        elif a.startswith(("--package=", "--test=", "--bin=", "--example=")):
            sel.append(a.lstrip("-"))
        elif a in {"--workspace", "--all", "--all-targets", "--lib", "--doc", "--tests", "--bins"}:
            sel.append(a.lstrip("-"))
        elif a in _FLAG_VALUE and not after_dd:
            j += 1
        elif not a.startswith("-") and not after_dd and action in {"test", "nextest"}:
            filters.append(a)
        j += 1
    if action == "nextest":
        action = "test"
    return " ".join(["cargo", action, *sorted(set(sel)), *sorted(set(filters))])


def build_key_for(words: list[str]) -> str | None:
    words = _strip(words)
    if not words:
        return None
    prog = _prog(words[0])
    args = words[1:]
    if prog == "cargo-slot.sh" or (prog.startswith("$") and args[:1] == ["cargo"]):
        return _cargo_key(args[1:] if args[:1] == ["cargo"] else args)
    if prog == "cargo":
        return _cargo_key(args)
    if prog == "bs-cargo":
        a = list(args)
        k = 0
        while k < len(a):
            if a[k] in {"--detach-after", "--job", "--target-dir", "--log-dir", "--timeout", "-C", "--cwd"}:
                del a[k:k + 2]
            elif a[k] == "--detach" or a[k].startswith("--detach-after="):
                del a[k]
            else:
                k += 1
        if a[:1] == ["cargo"]:
            a = a[1:]
        return _cargo_key(a)
    if prog == "bs-verify" or (prog in {"python", "python3"} and "scripts.chores.verify" in args):
        return None if {"--help", "-h"} & set(args) else "verify"
    if prog == "check_suite" or "check_suite" in args[:2]:
        return "check_suite"
    if prog == "rustfmt":
        files = sorted(_prog(a) for a in args if a.endswith(".rs"))
        return " ".join(["rustfmt", *files])
    if prog in {"pytest", "py.test"}:
        return "pytest " + " ".join(sorted(a for a in args if not a.startswith("-")))
    if prog in {"python", "python3"} and ("pytest" in args or "unittest" in args):
        mod = "pytest" if "pytest" in args else "unittest"
        rest = args[args.index(mod) + 1:]
        return mod + " " + " ".join(sorted(a for a in rest if not a.startswith("-")))
    if prog in {"npm", "pnpm", "yarn"} and args[:1] in (["test"], ["run"]):
        return " ".join([prog, *args[:2]])
    if prog == "make" and args[:1] in (["test"], ["check"]):
        return "make " + args[0]
    return None


def _sed_info(args: list[str]) -> tuple[Range, list[str], bool]:
    rng: Range = WHOLE
    files: list[str] = []
    inplace = False
    script_seen = False
    k = 0
    while k < len(args):
        a = args[k]
        if a == "-n":
            pass
        elif a == "-i" or a.startswith("-i"):
            inplace = True
        elif a in {"-e", "-f"}:
            script_seen = True
            k += 1
            if k < len(args):
                m = re.fullmatch(r"(\d+),(\d+)p", args[k])
                if m:
                    rng = (int(m.group(1)), int(m.group(2)))
        elif not script_seen and not a.startswith("-"):
            script_seen = True
            m = re.fullmatch(r"(\d+),(\d+)p", a)
            if m:
                rng = (int(m.group(1)), int(m.group(2)))
        elif _is_file_arg(a):
            files.append(a)
        k += 1
    return rng, files, inplace


def _head_tail(prog: str, args: list[str]) -> tuple[Range, list[str]]:
    n = 10
    files: list[str] = []
    k = 0
    while k < len(args):
        a = args[k]
        if a in {"-n", "-c"} and k + 1 < len(args):
            v = args[k + 1].lstrip("+")
            n = int(v) if v.isdigit() and a == "-n" else 10**9
            k += 1
        elif re.fullmatch(r"-\d+", a):
            n = int(a[1:])
        elif a.startswith("--lines="):
            v = a.split("=", 1)[1].lstrip("+")
            n = int(v) if v.isdigit() else 10**9
        elif _is_file_arg(a):
            files.append(a)
        k += 1
    if prog == "head":
        return (1, n), files
    return ((-n, 10**9) if n < 10**9 else WHOLE), files


def analyze_shell(raw: str, cwd: str | None = None) -> ShellInfo:
    info = ShellInfo()
    cur = cwd
    kinds: list[str] = []
    for cmd in _split_commands(raw):
        words = _strip(cmd)
        if not words:
            continue
        prog = _prog(words[0])
        args = words[1:]
        if prog == "cd" and args:
            cur = _norm_path(args[0], cur)
            continue
        bk = build_key_for(words)
        if bk and info.build_key is None:
            info.build_key = bk
            kinds.append("build")
            continue
        is_bs_read = (prog == "bs" and args[:2] == ["code", "read"]) or (prog == "bs-code" and args[:1] == ["read"]) \
            or (words[0].endswith("scripts.chores.code") and args[:1] == ["read"])
        if (prog in _READERS or prog in {"sed", "grep", "rg", "cut", "sort", "uniq", "wc", "awk"}) \
                and not any(_is_file_arg(a) for a in args) and not any(
                    a in {">", ">>"} for a in args):
            continue  # stdin filter in a pipe (e.g. cat f | head -5)
        if prog in _READERS or prog == "sed" or is_bs_read:
            if prog == "sed":
                rng, files, inplace = _sed_info(args)
                if inplace:
                    info.writes += [_norm_path(f, cur) for f in files]
                    kinds.append("edit")
                    continue
            elif prog in {"head", "tail"}:
                rng, files = _head_tail(prog, args)
            elif is_bs_read:
                a = args[2:] if prog == "bs" else args[1:]
                files, rng = [], WHOLE
                k = 0
                while k < len(a):
                    if a[k] == "--lines" and k + 1 < len(a):
                        m = re.fullmatch(r"(\d+):(\d+)", a[k + 1])
                        if m:
                            rng = (int(m.group(1)), int(m.group(2)))
                        k += 1
                    elif a[k] == "--symbol":
                        k += 1
                    elif _is_file_arg(a[k]):
                        files.append(a[k])
                    k += 1
            else:
                rng, files = WHOLE, [a for a in args if _is_file_arg(a)]
            for f in files:
                nf = _norm_path(f, cur)
                if ("/tasks/" in nf and nf.endswith(".output")) or nf.endswith(".log") or "/tool-results/" in nf:
                    info.log_reads.append(nf)
                else:
                    info.reads.append((nf, rng))
            kinds.append("read" if files else "other")
            continue
        wrote = False
        for k, w in enumerate(words):
            if w in {">", ">>"} and k + 1 < len(words) and words[k + 1] != "/dev/null":
                info.writes.append(_norm_path(words[k + 1], cur))
                wrote = True
            m = re.fullmatch(r"\d?>>?(.+)", w)
            if m and not m.group(1).startswith("&") and m.group(1) != "/dev/null" and not w.startswith(("<", ">", "&")) \
                    and not re.match(r"\d?>", w) is None and w not in {">", ">>"}:
                info.writes.append(_norm_path(m.group(1), cur))
                wrote = True
        if prog in {"python", "python3"} and re.search(r"open\([^)]*['\"][wa]['\"]|\.write_text\(", raw):
            for m in re.finditer(r"""(?:\bp|path|fp|target)\s*=\s*['\"]([^'\"]+)['\"]|open\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"][wa]""", raw):
                f = m.group(1) or m.group(2)
                if f:
                    info.writes.append(_norm_path(f, cur))
                    wrote = True
        if prog == "tee":
            info.writes += [_norm_path(a, cur) for a in args if _is_file_arg(a)]
            wrote = True
        if prog in {"head", "tail", "grep", "rg", "cut", "sort", "uniq", "wc", "awk", "sed"} and not wrote \
                and not any(_is_file_arg(a) for a in args):
            continue  # stdin filter in a pipe
        if prog in {"echo", "printf", "true", ":"} and not wrote:
            continue
        kinds.append("edit" if wrote else "other")
    info.only_reads = bool(info.reads) and all(k == "read" for k in kinds)
    return info


# ---------------------------------------------------------------- log model

@dataclass
class Item:
    """One tool result (or background completion) as it entered the model's context."""
    pos: int
    req_before: int            # model requests seen before it; carried from request req_before+1 on
    tool: str
    text: str
    kind: str = "other"        # read | build | edit | other
    reads: list[tuple[str, Range]] = field(default_factory=list)
    files: list[str] = field(default_factory=list)   # edited/written files
    build_key: str | None = None
    label: str = ""

    @property
    def tokens(self) -> int:
        return tokens_of(self.text)


@dataclass
class Session:
    provider: str
    path: str
    items: list[Item] = field(default_factory=list)
    requests: list[dict[str, int]] = field(default_factory=list)  # per model request: input, cached
    model: str | None = None


def _text_of(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, str):
                parts.append(b)
            elif isinstance(b, dict):
                if isinstance(b.get("text"), str):
                    parts.append(b["text"])
                elif "content" in b:
                    parts.append(_text_of(b["content"]))
        return "\n".join(parts)
    if isinstance(content, dict):
        return json.dumps(content)
    return str(content)


def _int(x: Any) -> int | None:
    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        return x
    if isinstance(x, str) and x.isdigit():
        return int(x)
    return None


def _read_range(offset: Any, limit: Any) -> Range:
    start = _int(offset) or 1
    lim = _int(limit)
    return (start, start + lim - 1) if lim else (start, 10**9)


def _short(s: str, n: int = 120) -> str:
    return " ".join(str(s).split())[:n]


_CLAUDE_EDIT = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
_BG_FILE = re.compile(r"(?:/tasks/\w+\.output|/tool-results/\w+\.txt)")


def _classify_shell_item(it: Item, cmd: str, cwd: str | None, bg: dict[str, str | None]) -> ShellInfo:
    info = analyze_shell(cmd, cwd)
    it.label = f"{it.tool}: " + _short(cmd)
    if info.build_key:
        it.kind, it.build_key = "build", info.build_key
    elif info.log_reads and any(any(f.endswith(k) or k.endswith(f) for k in bg) for f in info.log_reads):
        key = next((bg[k] for f in info.log_reads for k in bg if f.endswith(k) or k.endswith(f)), None)
        it.kind, it.build_key = "build", key or "background"
    elif info.writes and not info.reads:
        it.kind, it.files = "edit", sorted(set(info.writes))
    elif info.only_reads:
        it.kind, it.reads = "read", info.reads
    return info


def parse_claude(path: Path) -> Session:
    s = Session("claude", str(path))
    uses: dict[str, tuple[str, dict[str, Any]]] = {}
    seen_ids: set[str] = set()
    cwd: str | None = None
    bg: dict[str, str | None] = {}
    pos = 0
    with open(path, errors="replace") as fh:
          for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict) or e.get("isSidechain"):
                continue
            t = e.get("type")
            m = e.get("message")
            if t == "assistant" and isinstance(m, dict):
                mid = m.get("id") or e.get("uuid")
                if mid not in seen_ids:
                    seen_ids.add(mid)
                    u = m.get("usage") or {}
                    s.requests.append({"input": int(u.get("input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
                                       + int(u.get("cache_read_input_tokens") or 0),
                                       "cached": int(u.get("cache_read_input_tokens") or 0)})
                    s.model = s.model or m.get("model")
                for b in m.get("content") or []:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        uses[b.get("id")] = (b.get("name") or "", b.get("input") or {})
            elif t == "user" and isinstance(m, dict):
                cwd = e.get("cwd") or cwd
                content = m.get("content")
                if not isinstance(content, list):
                    continue
                for b in content:
                    if not (isinstance(b, dict) and b.get("type") == "tool_result"):
                        continue
                    name, inp = uses.get(b.get("tool_use_id"), ("", {}))
                    pos += 1
                    it = Item(pos, len(s.requests), name, _text_of(b.get("content")), label=name)
                    if name == "Read":
                        it.kind = "read"
                        it.reads = [(_norm_path(inp.get("file_path") or "", cwd), _read_range(inp.get("offset"), inp.get("limit")))]
                        it.label = "Read " + str(inp.get("file_path") or "")
                    elif name in _CLAUDE_EDIT:
                        it.kind = "edit"
                        it.files = [_norm_path(inp.get("file_path") or inp.get("notebook_path") or "", cwd)]
                        it.label = f"{name} " + str(inp.get("file_path") or "")
                    elif name == "Bash":
                        info = _classify_shell_item(it, inp.get("command") or "", cwd, bg)
                        tur = e.get("toolUseResult")
                        blob = it.text + " " + (json.dumps(tur) if isinstance(tur, dict) else "")
                        head = it.text[:300]
                        if info.build_key and (inp.get("run_in_background") or "background" in head.lower()
                                               or "DETACHED" in head):
                            for f in _BG_FILE.findall(blob):
                                bg[f] = info.build_key
                            if "DETACHED" in head:
                                for f in re.findall(r"log (/[\w./-]+)", head):
                                    bg[f] = info.build_key
                    s.items.append(it)
    return s


_AGY_EDIT = {"edit_file", "write_file", "replace_file_content", "multi_replace_file_content", "create_file"}
_TASK_ID = re.compile(r"task id[:\s]+\"?([\w./-]+/task-\d+)")


def _agy_args(args: Any) -> dict[str, Any]:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return {}
    return args if isinstance(args, dict) else {}


def parse_agy(path: Path) -> Session:
    s = Session("agy", str(path))
    pending: list[tuple[str, dict[str, Any]]] = []
    tasks: dict[str, str | None] = {}
    pos = 0
    with open(path, errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            t = e.get("type")
            if t == "PLANNER_RESPONSE":
                s.requests.append({"input": int(e.get("input_tokens") or 0) + int(e.get("cache_read_tokens") or 0),
                                   "cached": int(e.get("cache_read_tokens") or 0)})
                s.model = s.model or e.get("model")
                pending = [(c.get("name") or "", _agy_args(c.get("args"))) for c in e.get("tool_calls") or []
                           if isinstance(c, dict)]
            elif t == "GENERIC":
                name, args = pending.pop(0) if pending else ("", {})
                text = e.get("content") or ""
                pos += 1
                it = Item(pos, len(s.requests), name, text, label=name)
                cwd = args.get("Cwd")
                if name in {"read_file", "view_file"}:
                    p = args.get("Path") or args.get("AbsolutePath") or args.get("path") or ""
                    start = _int(args.get("StartLine")) or 1
                    end = _int(args.get("EndLine")) or 10**9
                    m = re.search(r"Showing lines (\d+)-(\d+) of (\d+)", text)
                    if m:
                        start, end = int(m.group(1)), int(m.group(2))
                    it.kind = "read"
                    it.reads = [(_norm_path(p, cwd), (start, end))]
                    it.label = f"read_file {p}"
                elif name in _AGY_EDIT:
                    p = args.get("Path") or args.get("TargetFile") or args.get("path") or ""
                    if not p:
                        m = re.search(r"\b(?:in|file) (/\S+?)(?:\s|\(|$)", text)
                        p = m.group(1) if m else ""
                    it.kind, it.files = "edit", [_norm_path(p, cwd)] if p else []
                    it.label = f"{name} {p}"
                elif name == "run_command":
                    cmd = args.get("CommandLine") or ""
                    info = _classify_shell_item(it, cmd, cwd, {})
                    m = _TASK_ID.search(text)
                    if m and "background task" in text:
                        if info.build_key:
                            tasks[m.group(1)] = info.build_key
                        it.kind, it.build_key = "other", None
                elif name == "manage_task":
                    tid = args.get("TaskId") or ""
                    if tid in tasks and re.search(r"Status:\s*(DONE|FAILED|ERROR|COMPLETED|EXITED)", text, re.I):
                        it.kind, it.build_key = "build", tasks[tid] or "background"
                        it.label = f"manage_task {tid}"
                s.items.append(it)
            elif t == "SYSTEM_MESSAGE":
                text = e.get("content") or ""
                m = re.search(r'Task id "([\w./-]+/task-\d+)" finished', text)
                if m:
                    pos += 1
                    it = Item(pos, len(s.requests), "background_result", text, label="background " + m.group(1))
                    if m.group(1) in tasks:
                        it.kind, it.build_key = "build", tasks[m.group(1)] or "background"
                    s.items.append(it)
    return s


_BT = chr(96)
_CODEX_CMD = re.compile(
    r"""cmd\s*:\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|""" + _BT + r"(?:[^" + _BT + r"\\]|\\.)*" + _BT
    + r""")((?:\s*\+\s*"(?:[^"\\]|\\.)*")*)""")


def _codex_commands(name: str, raw: str) -> list[str]:
    if name in {"exec_command", "shell", "shell_command", "local_shell"}:
        try:
            a = json.loads(raw)
            c = a.get("cmd") or a.get("command")
            return [" ".join(c) if isinstance(c, list) else str(c)] if c else []
        except (ValueError, AttributeError):
            return [raw]
    cmds = []
    for m in _CODEX_CMD.finditer(raw):
        lit = m.group(1)
        try:
            c = json.loads(lit) if lit[0] == '"' else lit[1:-1]
        except ValueError:
            c = lit[1:-1]
        for extra in re.findall(r'\+\s*("(?:[^"\\]|\\.)*")', m.group(2) or ""):
            try:
                c += json.loads(extra)
            except ValueError:
                pass
        cmds.append(c)
    return cmds


def parse_codex(path: Path) -> Session:
    s = Session("codex", str(path))
    calls: dict[str, tuple[str, str]] = {}
    pos = 0
    cwd: str | None = None
    with open(path, errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            p = e.get("payload") or {}
            t = e.get("type")
            if t in {"session_meta", "turn_context"}:
                cwd = p.get("cwd") or cwd
            elif t == "token_usage_record":
                u = p.get("usage") or {}
                s.requests.append({"input": int(u.get("input_tokens") or 0), "cached": int(u.get("cached_input_tokens") or 0)})
                s.model = s.model or p.get("model")
            elif t == "response_item":
                pt = p.get("type")
                if pt in {"function_call", "custom_tool_call"}:
                    calls[p.get("call_id")] = (p.get("name") or "", p.get("arguments") or p.get("input") or "")
                elif pt in {"function_call_output", "custom_tool_call_output"}:
                    name, raw = calls.get(p.get("call_id"), ("", ""))
                    pos += 1
                    it = Item(pos, len(s.requests), name, _text_of(p.get("output")), label=name)
                    cmds = _codex_commands(name, raw)
                    infos = [analyze_shell(c, cwd) for c in cmds]
                    bk = next((i.build_key for i in infos if i.build_key), None)
                    reads = [r for i in infos for r in i.reads]
                    writes = [w for i in infos for w in i.writes]
                    if bk:
                        it.kind, it.build_key = "build", bk
                    elif name == "apply_patch" or "*** Begin Patch" in raw or (writes and not reads):
                        it.kind = "edit"
                        it.files = sorted(set(writes)) or [_norm_path(x.strip(), cwd) for x in
                                                           re.findall(r"\*\*\* (?:Update|Add|Delete) File: (.+)", raw)]
                    elif reads and all(i.only_reads or not (i.reads or i.writes or i.build_key) for i in infos):
                        it.kind, it.reads = "read", reads
                    if cmds:
                        it.label = f"{name}: " + _short(" ; ".join(cmds))
                    s.items.append(it)
    return s


def detect_provider(path: Path) -> str | None:
    try:
        with open(path, errors="replace") as fh:
            for _ in range(50):
                line = fh.readline()
                if not line:
                    break
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(e, dict):
                    continue
                if "step_index" in e and "source" in e:
                    return "agy"
                if e.get("type") in {"session_meta", "response_item", "event_msg", "token_usage_record"} and "payload" in e:
                    return "codex"
                if e.get("type") in {"user", "assistant", "attachment", "queue-operation", "session-owner", "api-request"}:
                    return "claude"
                if isinstance(e.get("conversation_id"), str):
                    return "agy-job"
                if isinstance(e.get("session_id"), str):
                    return "claude-job"
                if isinstance(e.get("thread_id"), str):
                    return "codex-job"
    except OSError:
        return None
    return None


# ---------------------------------------------------------------- job resolution

@dataclass
class JobRef:
    job: str
    provider: str | None
    log: Path | None
    family: str | None = None
    started: float | None = None
    reason: str | None = None


def _ledger_families(ledger: Path) -> dict[str, str]:
    fam: dict[str, str] = {}
    if not ledger.is_file():
        return fam
    with open(ledger, errors="replace") as fh:
      for line in fh:
          try:
              r = json.loads(line)
          except ValueError:
              continue
          j, a = r.get("job_id"), str(r.get("agent") or "").lower()
          if j and a:
              fam[str(j).removeprefix("backlog-")] = {"opus": "claude", "sonnet": "claude", "codex": "astra"}.get(a, a)
    return fam


def _family_from_model(model: str | None, provider: str | None) -> str | None:
    m = (model or "").lower()
    if "helium" in m:
        return "helium"
    if "neon" in m:
        return "neon"
    if "claude" in m or provider == "claude":
        return "claude"
    if "astra" in m or "gpt" in m or provider == "codex":
        return "astra"
    return None


class Resolver:
    def __init__(self, wave_dir: Any = None, claude_dir: Any = None, agy_dir: Any = None,
                 codex_dir: Any = None, ledger: Any = None):
        self.wave_dir = _expand(wave_dir or ROOT / "review" / "backlog-wave")
        self.claude_dir = _expand(claude_dir or os.getenv("BS_CLAUDE_PROJECTS") or "~/.claude/projects")
        self.agy_dir = _expand(agy_dir or os.getenv("BS_AGY_BRAIN") or "~/.gemini/antigravity-cli/brain")
        self.codex_dir = _expand(codex_dir or os.getenv("BS_CODEX_SESSIONS") or "~/.codex/sessions")
        self.families = _ledger_families(_expand(ledger or ROOT / "review" / "feed" / "usage-log.jsonl"))

    def resolve(self, job: str | Path) -> JobRef:
        p = Path(str(job))
        if p.is_file():
            prov = detect_provider(p)
            if prov in {"claude", "agy", "codex"}:
                return JobRef(p.name, prov, p, started=p.stat().st_mtime)
            if p.suffix in {".json", ".jsonl", ".log"}:
                return self._from_job_json(p.name.rsplit(".", 1)[0], p)
            return JobRef(p.name, None, None, reason="unrecognized log format")
        name = str(job)
        for suffix in (".json", ".jsonl", ".log"):
            jp = self.wave_dir / f"{name}{suffix}"
            if jp.is_file() and (suffix == ".json" or _has_id(jp)):
                return self._from_job_json(name, jp)
        hits = glob.glob(str(self.claude_dir / "*" / f"{name}.jsonl"))
        if hits:
            return JobRef(name, "claude", Path(hits[0]), "claude")
        ap = self.agy_dir / name / ".system_generated" / "logs" / "transcript_full.jsonl"
        if ap.is_file():
            return JobRef(name, "agy", ap)
        cp = glob.glob(str(self.codex_dir / "*" / "*" / "*" / f"rollout-*-{name}.jsonl"))
        if cp:
            return JobRef(name, "codex", Path(cp[0]), "astra")
        return JobRef(name, None, None, reason="job not found")

    def _from_job_json(self, name: str, jp: Path) -> JobRef:
        text = jp.read_text(errors="replace")
        start = jp.parent / f"{name}.start"
        started = start.stat().st_mtime if start.exists() else jp.stat().st_mtime
        fam = self.families.get(name)
        sid = re.search(r'"session_id"\s*:\s*"(' + _UUID + ')"', text)
        cid = re.search(r'"conversation_id"\s*:\s*"(' + _UUID + ')"', text)
        tid = re.search(r'"thread_id"\s*:\s*"(' + _UUID + ')"', text)
        if sid and not cid:
            hits = sorted(glob.glob(str(self.claude_dir / "*" / f"{sid.group(1)}.jsonl")))
            if hits:
                return JobRef(name, "claude", Path(hits[0]), fam or "claude", started)
            return JobRef(name, "claude", None, fam or "claude", started, "claude session log missing")
        if cid:
            ap = self.agy_dir / cid.group(1) / ".system_generated" / "logs" / "transcript_full.jsonl"
            if ap.is_file():
                return JobRef(name, "agy", ap, fam, started)
            return JobRef(name, "agy", None, fam, started, "agy transcript missing")
        if tid:
            cp = sorted(glob.glob(str(self.codex_dir / "*" / "*" / "*" / f"rollout-*-{tid.group(1)}.jsonl")))
            if cp:
                return JobRef(name, "codex", Path(cp[0]), fam or "astra", started)
            return JobRef(name, "codex", None, fam or "astra", started, "codex rollout missing")
        return JobRef(name, None, None, fam, started, "no session id in job log")


# ---------------------------------------------------------------- analysis

def _overlap(a: Range, b: Range) -> bool:
    # negative start = "last n lines": the end is unknown, so count it as overlapping.
    if a[0] < 0 or b[0] < 0:
        return True
    return a[0] <= b[1] and b[0] <= a[1]


def analyze(session: Session) -> dict[str, Any]:
    items = session.items
    total_req = len(session.requests)
    superseded: list[dict[str, Any]] = []
    carried_forward: list[dict[str, Any]] = []
    counts = {"reread": sum(1 for i in items if i.kind == "read"), "build": sum(1 for i in items if i.kind == "build"),
              "edit": sum(1 for i in items if i.kind == "edit")}
    for idx, it in enumerate(items):
        later = items[idx + 1:]
        sup: Item | None = None
        why = ""
        if it.kind == "read" and it.reads:
            for lt in later:
                if lt.kind != "read":
                    continue
                if any(f == g and _overlap(r, q) for f, r in it.reads for g, q in lt.reads):
                    ranged = any(r != WHOLE for _, r in it.reads)
                    sup, why = lt, "same file read again" + (" (overlapping range)" if ranged else "")
                    break
        elif it.kind == "build" and it.build_key:
            for lt in later:
                if lt.kind == "build" and lt.build_key == it.build_key:
                    sup, why = lt, f"later run of {it.build_key}"
                    break
        elif it.kind == "edit" and it.files:
            for lt in later:
                if lt.kind == "edit" and set(lt.files) & set(it.files):
                    sup, why = lt, "later edit of the same file"
                    break
                if lt.kind == "read" and {f for f, _ in lt.reads} & set(it.files):
                    sup, why = lt, "later read of the edited file"
                    break
        carried = max(0, total_req - it.req_before)
        row = {"category": "reread" if it.kind == "read" else it.kind, "tool": it.tool, "label": it.label,
               "files": sorted({f for f, _ in it.reads} | set(it.files)),
               "build_key": it.build_key, "tokens": it.tokens, "carried_requests": carried,
               "lifetime_tokens": it.tokens * carried}
        if sup is not None:
            after = max(0, total_req - sup.req_before)
            row.update({"superseded_by": sup.label, "reason": why, "stale_requests": after,
                        "stale_lifetime_tokens": it.tokens * after})
            superseded.append(row)
        elif it.kind == "edit":
            carried_forward.append(row)
    return {"requests": total_req, "input_tokens": sum(r["input"] for r in session.requests),
            "cached_tokens": sum(r["cached"] for r in session.requests), "tool_results": len(items),
            "category_results": counts, "superseded": superseded, "edit_carried_forward": carried_forward}


def _summ(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {"count": len(rows), "tokens": sum(r["tokens"] for r in rows),
            "lifetime_tokens": sum(r["lifetime_tokens"] for r in rows),
            "stale_lifetime_tokens": sum(r.get("stale_lifetime_tokens", 0) for r in rows)}


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 2) if whole else None


def stale_report(job: str | Path, *, include_items: bool = True, resolver: Resolver | None = None) -> dict[str, Any]:
    """Read-only stale-observation report for one job id, job .json, or session log path."""
    res = (resolver or Resolver()).resolve(job)
    out: dict[str, Any] = {"job": res.job, "provider": res.provider, "family": res.family,
                           "log": str(res.log) if res.log else None, "ok": False}
    if res.log is None or res.provider not in {"claude", "agy", "codex"}:
        out["reason"] = res.reason or "log missing"
        return out
    try:
        session = {"claude": parse_claude, "agy": parse_agy, "codex": parse_codex}[res.provider](res.log)
    except OSError as exc:
        out["reason"] = f"unreadable log: {exc}"
        return out
    a = analyze(session)
    if not out["family"]:
        out["family"] = _family_from_model(session.model, res.provider)
    out.update({"ok": True, "model": session.model, **{k: a[k] for k in
                ("requests", "input_tokens", "cached_tokens", "tool_results", "category_results")}})
    out["totals"] = _summ(a["superseded"])
    out["by_category"] = {c: _summ([r for r in a["superseded"] if r["category"] == c]) for c in CATEGORIES}
    out["edit_carried_forward"] = _summ(a["edit_carried_forward"])
    out["superseded_lifetime_pct_of_input"] = _pct(out["totals"]["lifetime_tokens"], a["input_tokens"])
    out["stale_lifetime_pct_of_input"] = _pct(out["totals"]["stale_lifetime_tokens"], a["input_tokens"])
    if include_items:
        out["items"] = a["superseded"]
        out["edit_carried_forward_items"] = a["edit_carried_forward"]
    return out


STAGE56 = re.compile(r"(^|-)(IW[5-8]|W9|W10|W12)(-|$)")


def _has_id(jp: Path) -> bool:
    try:
        t = jp.read_text(errors="replace")
    except OSError:
        return False
    return bool(re.search(r'"(session_id|conversation_id|thread_id)"\s*:', t))


def select_jobs(resolver: Resolver, *, stage56: bool = False, recent: int | None = None,
                since: str | None = None, waves: str | None = None) -> list[str]:
    jobs: list[tuple[float, str]] = []
    since_ts = datetime.fromisoformat(since).timestamp() if since else None
    wave_re = re.compile(r"(^|-)(" + waves + r")(-|$)") if waves else None
    for jp in resolver.wave_dir.glob("*.json"):
        name = jp.name[:-5]
        if stage56 and not STAGE56.search(name):
            continue
        if wave_re and not wave_re.search(name):
            continue
        if not _has_id(jp):
            continue
        st = resolver.wave_dir / f"{name}.start"
        t = st.stat().st_mtime if st.exists() else jp.stat().st_mtime
        if since_ts is not None and t < since_ts:
            continue
        jobs.append((t, name))
    jobs.sort()
    names = [n for _, n in jobs]
    return names[-recent:] if recent else names


def batch_report(jobs: list[str], *, include_items: bool = False, resolver: Resolver | None = None) -> dict[str, Any]:
    resolver = resolver or Resolver()
    reports = [stale_report(j, include_items=include_items, resolver=resolver) for j in jobs]
    ok = [r for r in reports if r["ok"]]
    fam: dict[str, dict[str, Any]] = {}
    for r in reports:
        f = r.get("family") or r.get("provider") or "unknown"
        d = fam.setdefault(f, {"jobs": 0, "parsed": 0, "missing": 0})
        d["jobs"] += 1
        d["parsed" if r["ok"] else "missing"] += 1
    sizes = [r["totals"]["tokens"] for r in ok]
    life = [r["totals"]["lifetime_tokens"] for r in ok]
    agg: dict[str, Any] = {
        "jobs_selected": len(reports), "jobs_parsed": len(ok), "jobs_missing": len(reports) - len(ok),
        "by_family": fam, "requests": sum(r["requests"] for r in ok),
        "input_tokens": sum(r["input_tokens"] for r in ok), "cached_tokens": sum(r["cached_tokens"] for r in ok),
        "superseded_count": sum(r["totals"]["count"] for r in ok), "superseded_tokens": sum(sizes),
        "superseded_tokens_median_per_job": statistics.median(sizes) if sizes else 0,
        "lifetime_tokens": sum(life),
        "lifetime_tokens_median_per_job": statistics.median(life) if life else 0,
        "stale_lifetime_tokens": sum(r["totals"]["stale_lifetime_tokens"] for r in ok),
        "by_category": {c: {k: sum(r["by_category"][c][k] for r in ok) for k in
                            ("count", "tokens", "lifetime_tokens", "stale_lifetime_tokens")} for c in CATEGORIES},
        "edit_carried_forward": {k: sum(r["edit_carried_forward"][k] for r in ok)
                                 for k in ("count", "tokens", "lifetime_tokens")},
    }
    ti = agg["input_tokens"]
    agg["lifetime_pct_of_input"] = _pct(agg["lifetime_tokens"], ti)
    agg["stale_lifetime_pct_of_input"] = _pct(agg["stale_lifetime_tokens"], ti)
    for c in CATEGORIES:
        agg["by_category"][c]["lifetime_pct_of_input"] = _pct(agg["by_category"][c]["lifetime_tokens"], ti)
    fam_tot: dict[str, Any] = {}
    for r in ok:
        d = fam_tot.setdefault(r.get("family") or "unknown", {"jobs": 0, "superseded_tokens": 0, "lifetime_tokens": 0,
                                                              "stale_lifetime_tokens": 0, "input_tokens": 0,
                                                              "per_job_tokens": []})
        d["jobs"] += 1
        d["superseded_tokens"] += r["totals"]["tokens"]
        d["lifetime_tokens"] += r["totals"]["lifetime_tokens"]
        d["stale_lifetime_tokens"] += r["totals"]["stale_lifetime_tokens"]
        d["input_tokens"] += r["input_tokens"]
        d["per_job_tokens"].append(r["totals"]["tokens"])
    for d in fam_tot.values():
        d["superseded_tokens_median_per_job"] = statistics.median(d.pop("per_job_tokens"))
        d["lifetime_pct_of_input"] = _pct(d["lifetime_tokens"], d["input_tokens"])
    agg["family_totals"] = fam_tot
    return {"summary": agg, "jobs": reports}


# ---------------------------------------------------------------- output

def _k(n: Any) -> str:
    return f"{n:,}" if isinstance(n, (int, float)) else str(n)


def job_text(r: dict[str, Any], items: bool = False) -> str:
    if not r["ok"]:
        return f"{r['job']}: no report ({r.get('reason')})"
    t = r["totals"]
    lines = [f"{r['job']} [{r.get('family') or r['provider']}, {r['provider']}] requests {r['requests']} | "
             f"input {_k(r['input_tokens'])} (cached {_k(r['cached_tokens'])}) | tool results {r['tool_results']}",
             f"  superseded {t['count']} results, {_k(t['tokens'])} tokens; lifetime carried {_k(t['lifetime_tokens'])} "
             f"({r['superseded_lifetime_pct_of_input']}% of input); after supersession {_k(t['stale_lifetime_tokens'])} "
             f"({r['stale_lifetime_pct_of_input']}%)"]
    for c in CATEGORIES:
        b = r["by_category"][c]
        lines.append(f"  {c:7s} {b['count']:3d} results  {_k(b['tokens']):>9s} tok  lifetime {_k(b['lifetime_tokens']):>11s}"
                     f"  stale-lifetime {_k(b['stale_lifetime_tokens']):>11s}")
    ec = r["edit_carried_forward"]
    lines.append(f"  edit confirmations carried forward, no later touch (not counted): {ec['count']} results, "
                 f"{_k(ec['tokens'])} tok, lifetime {_k(ec['lifetime_tokens'])}")
    if items and r.get("items") is not None:
        for it in r["items"]:
            what = it["build_key"] or ", ".join(_prog(f) for f in it["files"]) or it["label"]
            lines.append(f"    - {it['category']:6s} {_k(it['tokens']):>7s} tok x{it['carried_requests']:<3d} {what[:80]}  <- {it['reason']}")
    return "\n".join(lines)


NAMES_MD = {"reread": "Re-reads (same file read again)", "build": "Superseded build/test/check output",
            "edit": "Old edit/write confirmations"}


def batch_markdown(rep: dict[str, Any], title: str = "Stage 7 stale-observation report") -> str:
    s = rep["summary"]
    L = [f"# {title}", "",
         "Read-only report from `scripts/chores/stale.py` (`stale_report`). Token sizes are ceil(chars/4) of each tool "
         "result as it entered the model's context. **Lifetime carried** = size x later model requests in the same job "
         "that carried the result. **Stale lifetime** = size x requests after the result was superseded. "
         "Percentages use the jobs' total input tokens (uncached + cache writes + cache reads) summed over requests.", "",
         "## Coverage", "",
         f"- Jobs selected: {s['jobs_selected']}; parsed session logs: {s['jobs_parsed']}; missing/unparseable: {s['jobs_missing']}",
         "- By agent family (jobs / parsed): " + ", ".join(f"{f} {d['jobs']} / {d['parsed']}" for f, d in sorted(s["by_family"].items())),
         f"- Model requests: {_k(s['requests'])}; total input tokens: {_k(s['input_tokens'])} (cached {_k(s['cached_tokens'])})", "",
         "## Totals", "",
         f"- Superseded tool results: {_k(s['superseded_count'])}",
         f"- Superseded tokens: {_k(s['superseded_tokens'])} total; median {_k(s['superseded_tokens_median_per_job'])} per job",
         f"- Lifetime carried tokens of superseded results: {_k(s['lifetime_tokens'])} "
         f"({s['lifetime_pct_of_input']}% of total input); median {_k(s['lifetime_tokens_median_per_job'])} per job",
         f"- Stale lifetime (carried after supersession): {_k(s['stale_lifetime_tokens'])} ({s['stale_lifetime_pct_of_input']}% of total input)",
         f"- Edit confirmations carried forward with no later touch of the file (not counted as superseded): "
         f"{s['edit_carried_forward']['count']} results, {_k(s['edit_carried_forward']['tokens'])} tok, "
         f"lifetime {_k(s['edit_carried_forward']['lifetime_tokens'])}", "",
         "## By category", "",
         "| Category | Results | Tokens | Lifetime carried | Stale lifetime | Lifetime % of input |",
         "|---|---:|---:|---:|---:|---:|"]
    for c in CATEGORIES:
        b = s["by_category"][c]
        L.append(f"| {NAMES_MD[c]} | {b['count']} | {_k(b['tokens'])} | {_k(b['lifetime_tokens'])} | "
                 f"{_k(b['stale_lifetime_tokens'])} | {b['lifetime_pct_of_input']}% |")
    L += ["", "## By agent family", "",
          "| Family | Jobs parsed | Superseded tokens | Median per job | Lifetime carried | Stale lifetime | Lifetime % of input |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for f, d in sorted(s["family_totals"].items()):
        L.append(f"| {f} | {d['jobs']} | {_k(d['superseded_tokens'])} | {_k(d['superseded_tokens_median_per_job'])} | "
                 f"{_k(d['lifetime_tokens'])} | {_k(d['stale_lifetime_tokens'])} | {d['lifetime_pct_of_input']}% |")
    L += ["", "## Per job", "",
          "| Job | Family | Requests | Input tokens | Superseded results | Superseded tokens | Lifetime carried | Stale lifetime | Lifetime % |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rep["jobs"]:
        if not r["ok"]:
            L.append(f"| {r['job']} | {r.get('family') or ''} | - | - | - | - | - | - | {r.get('reason')} |")
            continue
        t = r["totals"]
        L.append(f"| {r['job']} | {r.get('family') or r['provider']} | {r['requests']} | {_k(r['input_tokens'])} | {t['count']} | "
                 f"{_k(t['tokens'])} | {_k(t['lifetime_tokens'])} | {_k(t['stale_lifetime_tokens'])} | "
                 f"{r['superseded_lifetime_pct_of_input']}% |")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="stale", description=__doc__.split("\n\n")[0])
    ap.add_argument("jobs", nargs="*", help="job ids, job .json files, or session log paths")
    ap.add_argument("--stage5-6", action="store_true", help="all IW5-IW8, W9, W10 and W12 jobs in the wave dir")
    ap.add_argument("--waves", help="regex of wave names to select, e.g. 'IW8|W9'")
    ap.add_argument("--recent", type=int, help="the N most recently started jobs in the wave dir")
    ap.add_argument("--since", help="jobs started at or after this ISO time")
    ap.add_argument("--wave-dir")
    ap.add_argument("--claude-dir")
    ap.add_argument("--agy-dir")
    ap.add_argument("--codex-dir")
    ap.add_argument("--ledger")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--items", action="store_true", help="list each superseded result")
    ap.add_argument("--title", default="Stage 7 stale-observation report")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if a.recent is not None and a.recent <= 0:
        print("stale: --recent must be positive", file=sys.stderr)
        return 2
    resolver = Resolver(a.wave_dir, a.claude_dir, a.agy_dir, a.codex_dir, a.ledger)
    jobs = list(a.jobs)
    batch = bool(a.stage5_6 or a.recent or a.since or a.waves)
    if batch:
        try:
            jobs += [j for j in select_jobs(resolver, stage56=a.stage5_6, recent=a.recent, since=a.since, waves=a.waves)
                     if j not in jobs]
        except (ValueError, re.error) as exc:
            print(f"stale: bad selection option: {exc}", file=sys.stderr)
            return 2
    if not jobs:
        print("stale: no jobs given or selected", file=sys.stderr)
        return 2
    if len(jobs) == 1 and not batch:
        r = stale_report(jobs[0], include_items=True, resolver=resolver)
        if a.json:
            print(json.dumps(r, indent=2))
        elif a.markdown:
            print(batch_markdown(batch_report(jobs, resolver=resolver), a.title), end="")
        else:
            print(job_text(r, items=a.items))
        return 0 if r["ok"] else 1
    rep = batch_report(jobs, include_items=a.items or a.json, resolver=resolver)
    if a.json:
        print(json.dumps(rep, indent=2))
    elif a.markdown:
        print(batch_markdown(rep, a.title), end="")
    else:
        for r in rep["jobs"]:
            print(job_text(r, items=a.items))
        s = rep["summary"]
        print(f"TOTAL {s['jobs_parsed']}/{s['jobs_selected']} jobs parsed | superseded {s['superseded_count']} results, "
              f"{_k(s['superseded_tokens'])} tok (median {_k(s['superseded_tokens_median_per_job'])}/job) | lifetime "
              f"{_k(s['lifetime_tokens'])} ({s['lifetime_pct_of_input']}% of input) | stale lifetime "
              f"{_k(s['stale_lifetime_tokens'])} ({s['stale_lifetime_pct_of_input']}%)")
    return 0 if rep["summary"]["jobs_parsed"] else 1


if __name__ == "__main__":
    sys.exit(main())
