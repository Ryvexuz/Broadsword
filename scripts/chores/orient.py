"""Compact orientation block for a worktree (Stage 4, opt-in, tools-only)."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time

from ._common import LOCK, ChoreResult, Location, header

STATE_ENV = "BS_ORIENT_STATE_DIR"
STATE_DIR = "~/.cache/bs-chores/orient"
AGENTS_CAP = 6000  # characters of AGENTS.md shown; the file is about 1.7 KB today

_OUTPUT = ("Compact plain text, not JSON. Lines: 'ORIENT <worktree> | <date time zone>', 'mem: ... | disk: ...', "
           "'git: <branch> | HEAD <sha> <subject> | dirty <n> | remote <url> | upstream <ref> <ahead/behind>', "
           "'toolchain: rustc ... | cargo ... | python ...', 'heavy lock: free|held by ...', and "
           "'AGENTS.md: unchanged since last orient ...' or the AGENTS.md text when its hash changed since "
           "this agent's last orient in this worktree (first call counts as changed). The in-process result "
           "has key_lines with these lines. CLI exit 0 ok, 1 not a directory, 2 invalid option. "
           "Executables scripts/chores/bin/bs-orient and 'scripts/chores/bin/bs orient'. An opt-in "
           "convenience that can replace free/df/date/git status/pwd style startup commands.")


def _git(worktree: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(["git", "--no-optional-locks", *args], cwd=worktree, capture_output=True,
                              text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


_VERSIONS: dict[str, str] = {}


def _version(argv: list[str]) -> str:
    if argv[0] in _VERSIONS:
        return _VERSIONS[argv[0]]
    _VERSIONS[argv[0]] = _version_uncached(argv)
    return _VERSIONS[argv[0]]


def _version_uncached(argv: list[str]) -> str:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return f"{argv[0]} n/a"
    text = (proc.stdout or proc.stderr).strip().splitlines()
    return text[0] if proc.returncode == 0 and text else f"{argv[0]} n/a"


def _memory() -> str:
    try:
        info = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, value = line.partition(":")
            info[key] = int(value.split()[0])
        return f"mem: {info['MemAvailable'] // 1024} MiB avail / {info['MemTotal'] // 1024} MiB total"
    except (OSError, KeyError, ValueError, IndexError):
        return "mem: n/a"


def _disk(path: Path) -> str:
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return "disk: n/a"
    gib = 1024 ** 3
    return f"disk: {usage.free / gib:.1f} GiB free / {usage.total / gib:.1f} GiB"


def _git_line(worktree: Path) -> str:
    if _git(worktree, "rev-parse", "--is-inside-work-tree") != "true":
        return "git: not a git worktree"
    branch = _git(worktree, "symbolic-ref", "--short", "-q", "HEAD") or "detached"
    head = _git(worktree, "log", "-1", "--format=%h %s") or "no commits"
    if len(head) > 90:
        head = head[:87] + "..."
    status = _git(worktree, "status", "--porcelain")
    dirty = "?" if status is None else str(len(status.splitlines()))
    remote = _git(worktree, "remote", "get-url", "origin")
    if remote is None:
        remotes = (_git(worktree, "remote") or "").split()
        remote = (_git(worktree, "remote", "get-url", remotes[0]) or "?") + f" ({remotes[0]})" if remotes else "none"
    remote = re.sub(r"(://)[^/@\s]+@", r"\1", remote)  # never echo credentials from a remote URL
    upstream = _git(worktree, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if upstream:
        counts = (_git(worktree, "rev-list", "--left-right", "--count", f"HEAD...{upstream}") or "").split()
        track = f" ahead {counts[0]} behind {counts[1]}" if len(counts) == 2 else ""
        upstream = f"{upstream}{track}"
    else:
        upstream = "none"
    top = _git(worktree, "rev-parse", "--show-toplevel") or str(worktree)
    return (f"git: {branch} | HEAD {head} | dirty {dirty} | remote {remote} | upstream {upstream} | "
            f"top {top}")


def lock_line(lock_path: Location = LOCK) -> str:
    path = Path(lock_path).expanduser()
    if not path.exists():
        return f"heavy lock: free (no lock file {path})"
    from ._common import _lock_held, lock_holders
    held = _lock_held(path)
    if held is False:
        return "heavy lock: free"
    try:
        holders = lock_holders(path)
    except Exception:  # read-only report; never fail orient over lock inspection
        holders = "holder unknown"
    if held is None:
        return f"heavy lock: unknown ({holders})"
    return f"heavy lock: held by {holders}"


def _agent_name(agent: str | None) -> str:
    name = agent or os.getenv("BS_AGENT") or os.getenv("USER") or "default"
    return re.sub(r"[^\w.-]+", "_", name.strip()) or "default"


def _state_dir(state_dir: Location | None) -> Path:
    return Path(state_dir or os.getenv(STATE_ENV) or STATE_DIR).expanduser()


def agents_block(worktree: Path, agent: str | None = None, *, state_dir: Location | None = None,
                 remember: bool = True, always: bool = False) -> tuple[list[str], str]:
    """Lines for AGENTS.md and a status word: changed, unchanged, missing or unreadable."""
    path = worktree / "AGENTS.md"
    if not path.is_file():
        top = _git(worktree, "rev-parse", "--show-toplevel")
        if top and (Path(top) / "AGENTS.md").is_file():
            path = Path(top) / "AGENTS.md"
        else:
            return ["AGENTS.md: none in this worktree"], "missing"
    try:
        data = path.read_bytes()
    except OSError as exc:
        return [f"AGENTS.md: unreadable ({exc.strerror})"], "unreadable"
    digest = hashlib.sha256(data).hexdigest()
    key = hashlib.sha256(str(worktree.resolve()).encode()).hexdigest()[:16]
    marker = _state_dir(state_dir) / key / f"{_agent_name(agent)}.sha256"
    try:
        previous = marker.read_text(encoding="utf-8").strip()
    except OSError:
        previous = ""
    if remember:
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            tmp = marker.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(digest + "\n", encoding="utf-8")
            os.replace(tmp, marker)
        except OSError:
            pass  # a read-only cache only means AGENTS.md is shown again next time
    if previous == digest and not always:
        return [f"AGENTS.md: unchanged since last orient ({path}, sha256 {digest[:12]})"], "unchanged"
    text = data.decode("utf-8", errors="replace").rstrip()
    why = "first orient here for this agent" if not previous else (
        "forced" if previous == digest else "changed since last orient")
    lines = [f"--- AGENTS.md ({path}, {why}, sha256 {digest[:12]}) ---"]
    if len(text) > AGENTS_CAP:
        lines += [text[:AGENTS_CAP].rstrip(), f"... [AGENTS.md truncated; read {path} for the rest]"]
    else:
        lines.append(text)
    lines.append("--- end AGENTS.md ---")
    return lines, "changed"


def orient_lines(worktree: Location = ".", *, agent: str | None = None, state_dir: Location | None = None,
                 remember: bool = True, always_agents: bool = False) -> tuple[list[str], dict[str, str]]:
    root = Path(worktree).expanduser()
    if not root.is_dir():
        raise NotADirectoryError(f"not a directory: {root}")
    root = root.resolve()
    now = datetime.now().astimezone()
    lines = [f"ORIENT {root} | {now:%Y-%m-%d %H:%M:%S %Z}".rstrip(),
             f"{_memory()} | {_disk(root)}",
             _git_line(root),
             f"toolchain: {_version(['rustc', '--version'])} | {_version(['cargo', '--version'])} | "
             f"python {platform.python_version()}",
             lock_line()]
    block, status = agents_block(root, agent, state_dir=state_dir, remember=remember, always=always_agents)
    lines += block
    return lines, {"agents_md": status}


@header(_OUTPUT,
        worktree="Worktree to describe (default: current directory).",
        agent=("Agent name for the AGENTS.md hash memory (default: $BS_AGENT, else $USER). Each agent and "
               "worktree remembers the AGENTS.md hash of its own last orient."))
def orient(worktree: Location = ".", *, agent: str | None = None) -> ChoreResult:
    """Print date, memory, disk, branch, HEAD, dirty count, remote, toolchains, heavy-lock holder and
    AGENTS.md only when it changed since this agent's last orient here. CLI bs-orient or 'bs orient'."""
    start = time.monotonic()
    try:
        lines, info = orient_lines(worktree, agent=agent)
        ok, summary = True, lines[0]
    except (OSError, ValueError) as exc:
        ok, lines, info, summary = False, [f"ORIENT ERROR | {exc}"], {}, f"orient: {exc}"
    return ChoreResult(ok=ok, summary=summary, counts={"lines": len(lines),
                                                      "agents_md_changed": int(info.get("agents_md") == "changed")},
                       key_lines=lines, wall_s=round(time.monotonic() - start, 4), log_path="")


def main(argv: list[str] | None = None) -> int:
    meanings = {p["name"]: p["meaning"] for p in orient.CHORE["parameters"]}  # type: ignore[attr-defined]
    parser = argparse.ArgumentParser(prog="orient", description=orient.__doc__)
    parser.add_argument("worktree", nargs="?", default=".", help=meanings["worktree"])
    parser.add_argument("--agent", help=meanings["agent"])
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    result = orient(args.worktree, agent=args.agent)
    print("\n".join(result["key_lines"]), flush=True)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
