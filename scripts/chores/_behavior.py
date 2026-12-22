"""Per-job behaviour counts from CLI transcripts (Stage 0, MS0c). Read-only, best effort.

The transcript readers in _transcript.py feed one Conversation per Claude session or
subagent, agy lead or swarm member, or Codex thread. Job adds them up. Definitions:

- tool_calls: every tool call the model made (Claude tool_use blocks, agy tool_calls,
  Codex --json command_execution, file_change, mcp_tool_call and web_search items).
- wait_calls: calls that wait for or poll something else: Claude ScheduleWakeup,
  TaskOutput, BashOutput, Monitor; agy swarm_wait, schedule and manage_task other than
  kill; Codex write_stdin (from the session rollout); any shell call that runs sleep,
  wait, watch, inotifywait, pgrep, kill -0, tail -f/-F/--follow, gh run watch or wait-for.
- empty_wait_yields: model requests that end without a tool call and are followed by a
  wake-up rather than the end of the job. agy: a planner step with no tool calls
  followed by a SYSTEM_MESSAGE (background task done or still running, swarm board,
  monitor tick). Claude: an assistant message with no tool_use followed by a user
  message that is not a tool result (task-notification or scheduled wake-up).
  codex exec cannot yield to a background task, so Codex jobs report 0.
- reads_whole / reads_targeted: Claude Read without / with offset or limit; agy
  read_file without / with StartLine, EndLine or ByteOffset; shell: a lone cat, bat,
  nl or Get-Content with a file is whole; head, tail (not following), sed -n,
  awk with NR, Get-Content -TotalCount/-Tail/-Head, or cat/nl piped into head, tail,
  sed or awk is targeted. cat piped into anything else (grep, wc, jq ...) is not a read.
  Counted per read command, not per file.
- build_test_calls: calls that build or test: cargo, bs-cargo, cargo-nextest, pytest,
  python -m pytest/unittest/scripts.chores.suite/scripts.chores.cargo, ctest, make,
  ninja, meson, cmake --build, msbuild, dotnet, go build/test, npm/pnpm/yarn
  test/build/run, gradle, mvn, tox, nox, *build*.sh / *test*.sh / *check*.sh scripts, and
  any call naming check_suite, pre_push_report, bs_cargo or sdk_build (MCP or python -c).
- orientation_calls: calls before the conversation's first edit (Claude Edit, Write,
  MultiEdit, NotebookEdit; agy edit_file, write_file; Codex file_change; shell
  apply_patch, sed -i, git apply/commit) that run ls, tree, find, fd, pwd, rg --files,
  git status/log/branch/remote/rev-parse/worktree/ls-files, or Claude Glob.
  A job that never edits counts the whole job.
- cache_miss_full: model requests after a conversation's first whose input (with cache
  reads and writes) is at least 4,096 tokens with at most 5% read from cache.
- gap_before_s: for each full miss, seconds from the previous model request in the same
  conversation to the event that triggered the missed request (its tool result or
  wake-up), or to the request itself when no trigger is logged.
- compaction_calls / compaction_tokens: Codex `compacted` rollout events, and the input
  plus output of the request just before each (the compaction call; Codex leaves it out of
  its thread token totals, so ledger totals do not include it). Claude compact_boundary system events, tokens unknown.
  agy logs no compaction marker, so agy reports null.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
import re
from typing import Any

from . import _transcript as shell

WAIT_TOOLS = {"ScheduleWakeup", "TaskOutput", "BashOutput", "Monitor", "swarm_wait", "schedule",
              "write_stdin"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "edit_file", "write_file", "file_change"}
READ_TOOLS = {"Read", "read_file"}
_BUILD = {"cargo", "bs-cargo", "cargo-nextest", "pytest", "py.test", "ctest", "make", "ninja", "msbuild",
          "dotnet", "gradle", "mvn", "tox", "nox", "check-suite"}
_BUILD_MODULES = {"pytest", "unittest", "scripts.chores.suite", "scripts.chores.cargo", "scripts.chores.sdk"}
_BUILD_NAMES = re.compile(r"check_suite|pre_push_report|bs_cargo|sdk_build")
_WAIT = {"sleep", "watch", "inotifywait", "pgrep", "wait-for", "wait_for"}
_ORIENT = {"ls", "tree", "find", "fd", "pwd", "dir", "get-childitem"}  # matched case-folded
_ORIENT_GIT = {"status", "log", "branch", "remote", "rev-parse", "worktree", "ls-files"}
_WHOLE = {"cat", "bat", "nl", "get-content", "gc"}  # matched case-folded (PowerShell)
_RANGE = {"head", "tail", "sed", "awk"}


def _args(words: list[str]) -> list[str]:
    """Words after the program name, as found by _transcript.program."""
    return words[1:] if words else []


def _files(args: list[str]) -> list[str]:
    """Operands, without options and bare counts such as head -n 50."""
    return [a for a in args if a and not a.startswith("-") and not a.isdigit()]


def _following(args: list[str]) -> bool:
    return any(a in {"-f", "-F", "--follow"} or (re.fullmatch(r"-\w*[fF]\w*", a) and not a.startswith("-n"))
               for a in args)


def _read(stage: list[str], name: str, later: list[str]) -> str | None:
    """'whole', 'targeted' or None for the first stage of a pipeline."""
    args = _args(shell.strip(stage))
    if name.lower() in _WHOLE:
        lower = [a.lower() for a in args]
        if name.lower() in {"get-content", "gc"} and any(a in {"-totalcount", "-tail", "-head", "-first", "-last"}
                                                  for a in lower):
            return "targeted"
        files = [a for a in _files(args) if not a.startswith("-")]
        if not files:
            return None
        if not later:
            return "whole"
        return "targeted" if later[0] in _RANGE else None
    if name in {"head", "tail"} and not _following(args) and _files(args):
        return "targeted"
    if name == "sed" and "-n" in args and not any(a.startswith("-i") for a in args) and len(_files(args)) >= 2:
        return "targeted"
    if name == "awk" and any("NR" in a for a in args) and len(_files(args)) >= 2:
        return "targeted"
    return None


def classify(raw: str) -> dict[str, int]:
    """Flags (wait, build, orient, edit) and read counts for one shell tool call."""
    out = dict(wait=0, build=0, orient=0, edit=0, whole=0, targeted=0)
    nested: list[bool] = []
    for pipe, inner in zip(shell.pipelines(raw, nested), nested):
        names = [shell.program(words) or "" for words in pipe]
        for words, name in zip(pipe, names):
            args = _args(shell.strip(words))
            if (name in _WAIT or shell.strip(words)[:1] == ["wait"] or (name == "tail" and _following(args))
                    or (name == "kill" and args[:1] == ["-0"]) or (name == "gh" and args[:2] == ["run", "watch"])):
                out["wait"] = 1
            if (name in _BUILD or (name.startswith("python -m ") and name[10:] in _BUILD_MODULES)
                    or (name == "cmake" and "--build" in args) or (name == "meson" and args[:1] in (["compile"], ["test"]))
                    or (name == "go" and args[:1] in (["build"], ["test"]))
                    or (name in {"npm", "pnpm", "yarn"} and args[:1] in (["test"], ["run"], ["build"]))
                    or re.search(r"(?:^|[-_/])(?:build|test|check)[\w-]*\.(?:sh|ps1)$", name)
                    or any(_BUILD_NAMES.search(w) for w in words)):
                out["build"] = 1
            if (name.lower() in _ORIENT or (name == "git" and _git_sub(args) in _ORIENT_GIT)
                    or (name == "rg" and "--files" in args)):
                out["orient"] = 1
            if (name == "apply_patch" or (name == "sed" and any(a.startswith("-i") for a in args))
                    or (name == "git" and _git_sub(args) in {"apply", "commit", "am"})):
                out["edit"] = 1
        kind = _read(pipe[0], names[0], names[1:]) if pipe and not inner else None  # $(cat f) feeds the shell
        if kind:
            out[kind] += 1
    return out


def _git_sub(args: list[str]) -> str | None:
    i = 0
    while i < len(args):
        if args[i] in {"-C", "-c", "--git-dir", "--work-tree"}:
            i += 2
        elif args[i].startswith("-"):
            i += 1
        else:
            return args[i]
    return None


def _ts(value: Any) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


class Conversation:
    """One model conversation. Feed it in log order."""

    def __init__(self) -> None:
        self.tool_calls = 0
        self.counts = dict(wait_calls=0, empty_wait_yields=0, reads_whole=0, reads_targeted=0,
                           build_test_calls=0, orientation_calls=0)
        self.edited = False
        self.requests = 0
        self.misses: list[float | None] = []
        self.last_ts: float | None = None
        self.trigger_ts: float | None = None
        self.compactions = 0
        self.compaction_tokens = 0

    def call(self, name: str, *, command: str | None = None, targeted: bool | None = None,
             edit: bool = False, wait: bool = False) -> None:
        """One tool call. command: its shell text. targeted: for a file read tool."""
        self.tool_calls += 1
        flags = classify(command) if command else dict(wait=0, build=0, orient=0, edit=0, whole=0, targeted=0)
        if wait or name in WAIT_TOOLS:
            flags["wait"] = 1
        if _BUILD_NAMES.search(name):
            flags["build"] = 1
        if name in {"Glob", "LS"}:
            flags["orient"] = 1
        if name in READ_TOOLS and targeted is not None:
            flags["targeted" if targeted else "whole"] += 1
        self.counts["wait_calls"] += flags["wait"]
        self.counts["build_test_calls"] += flags["build"]
        self.counts["reads_whole"] += flags["whole"]
        self.counts["reads_targeted"] += flags["targeted"]
        if flags["orient"] and not self.edited:
            self.counts["orientation_calls"] += 1
        if edit or name in EDIT_TOOLS or flags["edit"]:
            self.edited = True

    def empty_yield(self) -> None:
        self.counts["empty_wait_yields"] += 1

    def trigger(self, ts: Any) -> None:
        """A tool result or wake-up that the next model request answers."""
        when = _ts(ts)
        if when is not None:
            self.trigger_ts = when

    def request(self, ts: Any, input_tokens: int | None, cached: int | None) -> None:
        """One model request. input_tokens includes cache reads and writes."""
        when = _ts(ts)
        self.requests += 1
        if (self.requests > 1 and isinstance(input_tokens, int) and isinstance(cached, int)
                and input_tokens >= 4096 and cached <= 0.05 * input_tokens):
            gap = None
            if self.last_ts is not None:
                start = self.trigger_ts if self.trigger_ts is not None and self.trigger_ts >= self.last_ts else when
                gap = round(start - self.last_ts, 1) if start is not None else None
            self.misses.append(gap)
        if when is not None:
            self.last_ts = when
        self.trigger_ts = None

    def compaction(self, tokens: int | None) -> None:
        self.compactions += 1
        self.compaction_tokens += tokens or 0


def summarize(conversations: Iterable[Conversation], *, requests: bool = True, compaction: str = "count",
              yields: bool = True) -> dict[str, Any]:
    """Job fields. requests False: the log has no per-request usage (cache fields null).
    compaction 'count' (count only), 'tokens' (count and tokens) or 'none' (no marker: null)."""
    convs = list(conversations)
    counts = {k: sum(c.counts[k] for c in convs) for k in convs[0].counts} if convs else None
    if counts is not None and not yields:
        counts["empty_wait_yields"] = 0
    misses = [gap for c in convs for gap in c.misses]
    return dict(
        tool_calls=sum(c.tool_calls for c in convs),
        behavior=counts,
        cache_miss_full=len(misses) if requests else None,
        gap_before_s=[g for g in misses] if requests else None,
        compaction_calls=sum(c.compactions for c in convs) if compaction != "none" else None,
        compaction_tokens=sum(c.compaction_tokens for c in convs) if compaction == "tokens" else None)


EMPTY = dict(tool_calls=None, behavior=None, cache_miss_full=None, gap_before_s=None,
             compaction_calls=None, compaction_tokens=None)
