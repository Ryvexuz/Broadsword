"""Mine local command histories without executing any recorded command."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from datetime import datetime
from fnmatch import fnmatchcase
import json
from pathlib import Path
import re
import shlex
from statistics import median
from typing import Any

from ._common import ChoreResult, LOG_HELP, Location, Run, cli, header
from ._reports import REVIEW, fold, report

_JOB = re.compile(r"\b(?:[A-Z]{2,5}-[A-Z0-9]+(?:-?r?\d+)?|[A-Z]{1,4}\d+[A-Z]?\d*(?:-r\d+)?)\b")
_CMD = re.compile(r"^(?:[\w.-]+=\S+ +)*(?:git|gh|ls|cat|rg|pwd|find|grep|free|du|df|tail|head|sed|"
                  r"cargo|rustfmt|flock|[.\w/-]+\.sh|python3?|bash|cp|mkdir|cd|diff|wc|date|echo)\b")
Event = tuple[str, float | None, int | None]


def _events(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8", errors="replace") as src:
        for line in src:
            if line.lstrip().startswith("{"):
                try:
                    event = json.loads(line)
                except ValueError:  # mixed text and interrupted writes
                    continue
                if isinstance(event, dict):
                    yield event


def _duration(obj: dict[str, Any]) -> float | None:
    for k, scale in (("wall_s", 1), ("duration_s", 1), ("duration_ms", .001), ("durationMs", .001)):
        if isinstance(obj.get(k), (int, float)):
            return obj[k] * scale
    return None


def _size(value: Any) -> int | None:
    if value is None:
        return None
    return len((value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)).encode())


def _codex(path: Path) -> Iterator[Event]:
    for event in _events(path):
        item = event.get("item") or {}
        if not isinstance(item, dict):
            continue
        if (event.get("type") == "item.completed" and item.get("type") == "command_execution"
                and item.get("command")):
            yield item["command"], _duration(item), _size(item.get("aggregated_output"))


def _claude(path: Path, seen: set[tuple[str, str]]) -> tuple[str, list[Event]]:
    calls = {}
    results = {}
    job = ""
    for event in _events(path):
        message = event.get("message")
        blocks = message.get("content") if isinstance(message, dict) else None
        if not isinstance(blocks, list):
            continue
        for block in blocks:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and block.get("name") == "Bash":
                command = block["input"].get("command")
                identity = (event.get("sessionId", path.stem), block["id"])
                if command and identity not in seen:
                    seen.add(identity)
                    calls[block["id"]] = (command, event.get("timestamp"))
                    if not job:
                        cwd = Path(event.get("cwd", ""))
                        job = next((s for s in reversed(cwd.parts) if _JOB.fullmatch(s)), "")
                        job = job or event.get("sessionId", path.stem)
            elif block.get("type") == "tool_result":
                meta = event.get("toolUseResult")
                wall = _duration(meta) if isinstance(meta, dict) else None
                results[block["tool_use_id"]] = (wall, _size(block.get("content")), event.get("timestamp"))
    commands = []
    for key, (cmd, start) in calls.items():
        wall, size, end = results.get(key, (None, None, None))
        if wall is None and start and end:
            wall = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
        commands.append((cmd, wall, size))
    return job, commands


def _markdown(path: Path) -> Iterator[tuple[str, list[Event]]]:
    for section in re.split(r"(?m)^## +", path.read_text(encoding="utf-8"))[1:]:
        title, _, body = section.partition("\n")
        match = _JOB.search(title)
        if not match:
            continue  # an unidentified heading is not evidence of another job
        commands = []
        listing = fenced = False
        for line in body.splitlines():
            if line.lstrip().startswith("```"):
                fenced = not fenced
                continue
            if re.match(r"(?i)^[-* ]*commands?\b", line):
                listing = True
                line = line.partition(":")[2]
            elif line.startswith(("- ", "* ")):
                listing = False
            inline = re.findall(r"`([^`]+)`", line)
            if not inline and (listing or fenced or line.lstrip().startswith("$")):
                inline = [re.sub(r"^\s*(?:\d+\. |[-*$] )?", "", line)]
            for command in inline:
                if _CMD.match(command.strip()) or (listing and command.strip() and " " not in command.strip()):
                    commands.extend((part, None, None) for part in _split(command))
        yield match[0], commands


def _split(raw: str) -> list[str]:
    # Codex uses /bin/bash -lc '...'. Keep separators in quoted arguments intact.
    try:
        if re.match(r"^(?:/\S*/)?(?:ba|z)?sh -\w*c ", raw):
            raw = shlex.split(raw)[2]
        raw = re.sub(r"(?ms)<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?^\1\s*$", " <heredoc>", raw)
        raw = re.sub(r"(?m)^\s*(?:function +)?[\w-]+\s*\(\)\s*\{[^{}\n]*\}", "", raw)
        lex = shlex.shlex(raw, posix=True, punctuation_chars=";&|\n")
        lex.whitespace = " \t\r"
        parts, words = [], []
        for token in lex:
            if token in ("|", "|&"):
                words.append(token)  # a pipeline is one command for ranking
            elif re.fullmatch(r"[;&|\n]+", token):
                if words:
                    parts.append(" ".join(words))
                    words = []
            else:
                words.append(token)
        if words:
            parts.append(" ".join(words))
        return parts
    except (ValueError, IndexError):
        return [raw]


def _normalize(command: str) -> str:
    command = re.sub(r"^(?:(?:env|\w+=\S+)\s+)+", "", command.strip())
    command = re.sub(r"^git -C \S+ ", "git ", command)
    command = re.sub(r"\bpython3\b", "python", command)
    command = re.sub(r"(?:/home/|/tmp/|~/|\$HOME/)\S+", "<path>", command)
    command = re.sub(r"worktrees/(?:forge|broadsword)/[^/\s]+", "worktrees/<job>", command)
    command = re.sub(r"\b[0-9a-fA-F]{7,40}\b", "<sha>", command)
    command = _JOB.sub("<job>", command)
    command = re.sub(r"\d+(?:\.\d+)?", "<n>", command)
    return " ".join(command.split())


def _coverage(index: Path) -> set[str]:
    commands = set()
    for line in index.read_text(encoding="utf-8").splitlines():
        if line.startswith(("Commands covered ", "CLI ", "Executable ")):
            for cmd in re.findall(r"`([^`]+)`", line):
                commands.add(cmd)
                if line.startswith("Executable "):
                    commands.add(Path(cmd).name)
    return commands


def _covered(command: str, tools: set[str]) -> bool:
    return any(fnmatchcase(command, pattern) or fnmatchcase(command, pattern + " *") for pattern in tools)


def _windows(events: list[Event], tools: set[str]) -> Iterator[tuple[tuple[str, ...], float, float]]:
    tail = []
    for raw, wall, size in events:
        parts = [_normalize(p) for p in _split(raw) if not p.startswith(("export ", "set "))
                 and not re.fullmatch(r"\w+=\S+", p)]
        for command in parts:
            if not command or _covered(command, tools):
                tail.clear()
                continue
            tail.append((command, 1 if wall is None else wall / len(parts),
                         1 if size is None else size / len(parts)))
            tail = tail[-6:]
            for n in range(2, len(tail) + 1):
                cmds, times, sizes = zip(*tail[-n:])
                yield cmds, sum(times), sum(sizes)


@header("Counts by source, qualifying sequences and reported sequences. Key lines give the Markdown path.",
        review_dir="Root for Codex logs and chore-log.md.", claude_dir="Read-only Claude transcript tree.",
        index="Generated chore index. Defaults to the package INDEX.md.",
        output="Markdown destination. Defaults to review_dir/feed/repeats.md.", log_dir=LOG_HELP)
def find_repeats(*, review_dir: Location = REVIEW, claude_dir: Location = "~/.claude/projects",
                 index: Location | None = None, output: Location | None = None,
                 log_dir: Location | None = None) -> ChoreResult:
    """Rank uncovered sequences of two to six commands shared by at least three jobs."""
    run = Run("find-repeats", log_dir)
    root = Path(review_dir).expanduser()
    samples = defaultdict(list)
    try:
        tools = _coverage(Path(index) if index else Path(__file__).with_name("INDEX.md"))

        def add(source: str, job: str, events: list[Event]) -> None:
            run.counts[source] = run.counts.get(source, 0) + len(events)
            for seq, wall, size in _windows(events, tools):
                samples[seq].append((job, wall, size))

        if not root.is_dir():
            raise ValueError(f"no review directory {root}")
        for path in sorted(root.rglob("*.log")):
            add("codex", path.stem if path.stem != "codex" else path.parent.name, list(_codex(path)))
        seen = set()
        for path in sorted(Path(claude_dir).expanduser().rglob("*.jsonl")):
            add("claude", *_claude(path, seen))
        if (root / "chore-log.md").exists():
            for job, events in _markdown(root / "chore-log.md"):
                add("markdown", job, events)
        ranked = []
        for seq, observations in samples.items():
            jobs, times, sizes = zip(*observations)
            distinct = {}
            for job in jobs:  # job IDs written with different case are one job
                distinct.setdefault(fold(job), job)
            if len(distinct) >= 3:
                wall, size = median(times), median(sizes)
                ranked.append((len(jobs) * wall * size, seq, len(jobs), wall, size, sorted(distinct.values())))
        ranked.sort(key=lambda row: (-row[0], row[1]))
        run.counts.update(qualifying=len(ranked), reported=min(15, len(ranked)))
        lines = ["# Repeated commands", "",
                 "Ranked by occurrences × median sequence seconds × median output bytes, across ≥3 job IDs "
                 "(compared without regard to case).",
                 "Claude uses Bash result duration or elapsed timestamps. Codex uses completed items. "
                 "Shared measurements are divided across shell commands. Missing durations and sizes "
                 "use unit weights per command. With equal time weights the ranking depends on "
                 "frequency and output size. Each pipeline counts as one command.",
                 "Covered commands break sequences. Markdown needs a job ID. Claude falls back to session IDs.", ""]
        for i, (score, seq, count, wall, size, jobs) in enumerate(ranked[:15], 1):
            lines += [f"## {i}. {count} occurrences in {len(jobs)} jobs", "",
                      f"Score {score:,.1f} · median time weight {wall:.3f} · median output weight {size:,.1f}",
                      "", "```sh", *seq, "```", "", "Jobs " + ", ".join(jobs), ""]
        report(run, output or root / "feed/repeats.md", lines)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        run.fail("find repeats", str(exc))
    return run.finish(f"{run.counts.get('reported', 0)} repeated sequences")


if __name__ == "__main__":
    cli(find_repeats)
