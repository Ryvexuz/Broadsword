"""Stage 6: handoffs for writer jobs (opt-in). Write a compact handoff file, read it back in a follow-on job."""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from ._common import Location, header

HANDOFF_DIR = "~/.cache/bs-chores/handoffs"
SECTIONS = ("goal", "done", "decisions", "pending failures", "next step", "open questions")
AUTO_SECTIONS = ("files changed", "last verify/check result")
_ALIASES = {
    "goals": "goal", "objective": "goal",
    "completed": "done", "what is done": "done", "finished": "done",
    "decision": "decisions",
    "pending failure": "pending failures", "failures": "pending failures", "failing": "pending failures",
    "next steps": "next step", "next": "next step", "todo": "next step",
    "open question": "open questions", "questions": "open questions",
    "files changed": "files changed", "changed files": "files changed",
    "last verify/check result": "last verify/check result", "last verify result": "last verify/check result",
    "last check result": "last verify/check result", "verify": "last verify/check result",
}
_JOB_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_HEADING = re.compile(r"^\s{0,3}(?:#{1,6}\s*|\*\*)?\s*([A-Za-z][A-Za-z /_()-]*?)\s*(?:\*\*)?\s*:?\s*(?:\*\*)?\s*(?::\s*(.*))?$")
_INLINE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?\s*([A-Za-z][A-Za-z /_()-]*?)\s*(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.*)$")
_SUMMARY = re.compile(r"^(?:VERIFY|LIGHT) (?:PASS|FAIL) \| .*$")
_CWD = re.compile(r"^\[cargo\] cwd=(\S+)", re.M)
_MAX_STAT_LINES = 60
_MAX_RESULT_LINES = 12
_LOG_SCAN_BYTES = 4_000_000
_LOG_HEAD_BYTES = 16_384


class HandoffError(ValueError):
    """Invalid job id, notes or handoff reference."""


def handoff_dir(directory: Location | None = None) -> Path:
    return Path(directory or os.getenv("BS_HANDOFF_DIR") or HANDOFF_DIR).expanduser()


def _git(worktree: Path, *args: str) -> str | None:
    try:
        done = subprocess.run(["git", "-C", str(worktree), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def _check_job_id(job_id: str) -> str:
    if not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id) or ".." in job_id:
        raise HandoffError(f"invalid job id {job_id!r}: use letters, digits, '.', '_' or '-' (no slashes)")
    return job_id


def _notes_text(notes: Location | None) -> str:
    if notes is None:
        return ""
    if isinstance(notes, Path):
        if not notes.is_file():
            raise HandoffError(f"notes file not found: {notes}")
        return notes.read_text(encoding="utf-8", errors="replace")
    text = str(notes)
    if "\n" not in text and len(text) < 4096:
        candidate = Path(text).expanduser()
        try:
            if candidate.is_file():
                return candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass
    return text


def _canon(label: str) -> str | None:
    key = re.sub(r"\s+", " ", label.strip().lower().replace("_", " "))
    key = re.sub(r"\s*\(auto(?:-filled)?\)$", "", key)  # our own "(auto)" headings on re-read
    if key == "notes":
        return "notes"
    if key in SECTIONS or key in AUTO_SECTIONS:
        return key
    return _ALIASES.get(key)


def parse_notes(text: str) -> tuple[dict[str, str], str]:
    """Split notes into template sections. Returns (sections, leftover text without a known heading)."""
    found: dict[str, list[str]] = {}
    loose: list[str] = []
    current: str | None = None
    for line in text.splitlines():
        name = None
        rest = ""
        m = _INLINE.match(line)
        if m and _canon(m.group(1)):
            name, rest = _canon(m.group(1)), m.group(2)
        else:
            m = _HEADING.match(line)
            stripped = line.strip()
            looks_heading = stripped.startswith("#") or stripped.startswith("**") or stripped.endswith(":")
            if m and looks_heading and _canon(m.group(1)):
                name = _canon(m.group(1))
        if name is not None:
            current = name
            found.setdefault(current, [])
            if rest:
                found[current].append(rest)
            continue
        (found[current] if current else loose).append(line)
    sections = {k: "\n".join(v).strip() for k, v in found.items()}
    return sections, "\n".join(loose).strip()


def _files_changed(worktree: Path, base: str | None) -> str:
    top = _git(worktree, "rev-parse", "--show-toplevel")
    if top is None:
        return f"(not a git worktree: {worktree})"
    root = Path(top.strip())
    head = _git(root, "rev-parse", "--verify", "-q", "HEAD")
    lines: list[str] = []
    if base:
        if _git(root, "rev-parse", "--verify", "-q", f"{base}^{{commit}}") is None:
            raise HandoffError(f"unknown base revision: {base}")
        stat = _git(root, "diff", "--stat", f"{base}...HEAD") or ""
        lines.append(f"committed since {base} (git diff --stat {base}...HEAD):")
        lines += [s for s in stat.rstrip().splitlines()] or ["(none)"]
    if head is None:
        stat = (_git(root, "diff", "--stat", "--cached") or "")
        label = "uncommitted (no commits yet, git diff --stat --cached):"
    else:
        stat = _git(root, "diff", "--stat", "HEAD") or ""
        label = "uncommitted (git diff --stat HEAD):"
    lines.append(label)
    body = stat.rstrip().splitlines()
    if len(body) > _MAX_STAT_LINES:
        body = body[:_MAX_STAT_LINES] + [f"... {len(body) - _MAX_STAT_LINES} more lines"]
    lines += body or ["(none)"]
    others = _git(root, "ls-files", "--others", "--exclude-standard") or ""
    untracked = [s for s in others.splitlines() if s.strip()]
    if untracked:
        shown = untracked[:_MAX_STAT_LINES]
        more = f" ... {len(untracked) - len(shown)} more" if len(untracked) > len(shown) else ""
        lines.append(f"untracked ({len(untracked)}): " + ", ".join(shown) + more)
    return "\n".join(lines)


def _log_dir(log_dir: Location | None) -> Path:
    return Path(log_dir or os.getenv("BS_CHORES_LOG_DIR") or "~/.cache/bs-chores/logs").expanduser()


_NESTED_ROOTS = ("worktrees", "projects")  # Broadsword keeps task worktrees and nested projects here


_TOPLEVEL_CACHE: dict[str, Path | None] = {}
_SAME_CACHE: dict[tuple[str, str], bool] = {}


def _toplevel(path: Path) -> Path | None:
    key = str(path)
    if key not in _TOPLEVEL_CACHE:
        _TOPLEVEL_CACHE[key] = _toplevel_uncached(path)
    return _TOPLEVEL_CACHE[key]


def _toplevel_uncached(path: Path) -> Path | None:
    out = _git(path, "rev-parse", "--show-toplevel")
    return Path(out.strip()).resolve() if out and out.strip() else None


def _same_worktree(candidate: Path, root: Path, root_top: Path | None = None) -> bool:
    """True when candidate is the worktree root or a subdirectory belonging to the same checkout.

    An existing directory is compared by git toplevel, so nested checkouts (worktrees/..., projects/forge)
    do not count for the enclosing root. A directory that no longer exists counts only if it is not under
    root/worktrees/ or root/projects/."""
    try:
        candidate = candidate.resolve()
    except OSError:
        pass
    key = (str(candidate), str(root))
    if key not in _SAME_CACHE:
        _SAME_CACHE[key] = _same_worktree_uncached(candidate, root, root_top)
    return _SAME_CACHE[key]


def _same_worktree_uncached(candidate: Path, root: Path, root_top: Path | None) -> bool:
    if candidate == root:
        return True
    if root not in candidate.parents:
        return False
    probe = candidate
    while not probe.is_dir() and probe != root:
        probe = probe.parent
    if probe.is_dir() and probe != root:
        top = _toplevel(probe)
        if top is not None:
            if root_top is None:
                root_top = _toplevel(root) or root
            if top != root_top:
                return False
    parts = candidate.relative_to(root).parts
    if parts and parts[0] in _NESTED_ROOTS:
        return False
    probe = candidate if candidate.is_dir() else candidate.parent
    while probe != root:
        if (probe / ".git").exists():
            return False
        probe = probe.parent
    return True


def _belongs(log: Path, text: str, root: Path, jobs_dir: Path, *, head_only: bool = False) -> bool | None:
    """Whether a verify/check log belongs to worktree root; None when only the full text can tell."""
    cwds = _CWD.findall(text)
    if cwds:
        return any(_same_worktree(Path(c), root) for c in cwds)
    meta = jobs_dir / (log.stem + ".json")
    if meta.is_file():
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        args = [str(a) for a in data.get("args", [])]
        positional = next((a for a in args if not a.startswith("-")), None)
        where = positional if positional and data.get("module") == "scripts.chores.verify" else data.get("cwd")
        if where:
            p = Path(where)
            if not p.is_absolute() and data.get("cwd"):
                p = Path(data["cwd"]) / p
            try:
                p = p.resolve()
            except OSError:
                pass
            return _same_worktree(p, root)
    if head_only:
        return None
    # No cwd recorded: look for paths under root, skipping paths inside nested checkouts.
    prefix = str(root) + os.sep
    root_top = _toplevel(root) or root
    for m in re.finditer(re.escape(prefix) + r"[^\s'\"]*", text):
        hit = Path(m.group(0).rstrip(":,;)"))
        if hit.is_relative_to(root) and _same_worktree(hit, root, root_top):
            return True
    return False


def _last_check(worktree: Path, log_dir: Location | None) -> str:
    logs = _log_dir(log_dir)
    if not logs.is_dir():
        return f"(no chores log directory: {logs})"
    top = _git(worktree, "rev-parse", "--show-toplevel")
    root = Path(top.strip()).resolve() if top else worktree.resolve()
    jobs_dir = logs.parent / "jobs"
    candidates = [p for pat in ("verify-*.log", "ver-*.log", "checks*.log") for p in logs.glob(pat)]
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    _TOPLEVEL_CACHE.clear()
    _SAME_CACHE.clear()
    for log in candidates:
        try:
            # Decide from the head (the "[cargo] cwd=" line) or job metadata first, reading the body only
            # for the matching log or when the head cannot tell.
            with log.open("rb") as f:
                head = f.read(_LOG_HEAD_BYTES).decode("utf-8", "replace")
            verdict = _belongs(log, head, root, jobs_dir, head_only=True)
            text = None
            if verdict is None:
                with log.open("rb") as f:
                    size = f.seek(0, 2)
                    f.seek(max(0, size - _LOG_SCAN_BYTES))
                    text = f.read().decode("utf-8", "replace")
                verdict = _belongs(log, text, root, jobs_dir)
            if not verdict:
                continue
            if text is None:
                with log.open("rb") as f:
                    size = f.seek(0, 2)
                    f.seek(max(0, size - _LOG_SCAN_BYTES))
                    text = f.read().decode("utf-8", "replace")
        except OSError:
            continue
        lines = text.splitlines()
        summary = next((s for s in reversed(lines) if _SUMMARY.match(s.strip())), None)
        when = _dt.datetime.fromtimestamp(log.stat().st_mtime).astimezone().strftime("%Y-%m-%d %H:%M %Z")
        idx = None
        if summary is None:
            done = next((s for s in reversed(lines) if s.startswith("[done] ")), None)
            summary = done[7:] if done else "(no compact summary; run unfinished or plain check_suite)"
        else:
            idx = max(i for i, s in enumerate(lines) if _SUMMARY.match(s.strip()))
        out = [f"{summary.strip()}  ({log.name}, {when})", f"log: {log}"]
        if idx is not None and " FAIL " in summary:
            extra = []
            for s in lines[idx + 1:]:
                if s.startswith("log: "):
                    break
                extra.append(s)
                if len(extra) >= _MAX_RESULT_LINES:
                    extra.append("...")
                    break
            out[1:1] = extra
        return "\n".join(out)
    return f"(no verify/check log found for {root})"


_WRITE_OUTPUT = ("Returns the path of the handoff file as a string. The file is Markdown: a header with job id, "
                 "worktree, branch and HEAD SHA, then the sections Goal, Done, Files changed (auto-filled git "
                 "diff --stat), Last verify/check result (auto-filled from the newest verify/check_suite log of "
                 "this worktree), Decisions, Pending failures, Next step, Open questions. Written to "
                 "<handoff dir>/<job_id>.md (handoff dir: BS_HANDOFF_DIR or ~/.cache/bs-chores/handoffs). "
                 "CLI: python -m scripts.chores.handoff write JOB_ID [--notes FILE|TEXT]; executable "
                 "scripts/chores/bin/bs-handoff. Opt-in, for writer jobs; splitting work is the "
                 "orchestrator's or agent's choice.")


@header(_WRITE_OUTPUT, covers=("git diff --stat", "git rev-parse HEAD"),
        job_id="Job id; names the file <job_id>.md. Letters, digits, '.', '_' and '-' only.",
        notes=("Notes as text, or a path to a notes file. Sections are taken from Markdown headings or "
               "'Label:' lines named goal, done, decisions, pending failures, next step, open questions; "
               "text without a known heading is kept under Notes. None keeps the sections of an earlier "
               "handoff for this job id, if any."),
        worktree="Git worktree whose diff, HEAD and last check are recorded (default: current directory).",
        base="Optional revision: also list files committed since the merge base with it (git diff --stat base...HEAD).",
        handoff_dir="Directory for handoff files. Defaults to BS_HANDOFF_DIR or ~/.cache/bs-chores/handoffs.",
        log_dir="Directory of chores logs searched for the last verify/check result. Defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs.")
def handoff_write(job_id: str, *, notes: Location | None = None, worktree: Location = ".",
                  base: str | None = None, handoff_dir: Location | None = None,
                  log_dir: Location | None = None) -> str:
    """Write a compact handoff for a writer job, auto-filling files changed, HEAD SHA and the last verify/check result."""
    job_id = _check_job_id(job_id)
    wt = Path(worktree).expanduser()
    if not wt.is_dir():
        raise HandoffError(f"worktree is not a directory: {worktree}")
    directory = globals()["handoff_dir"](handoff_dir)
    path = directory / f"{job_id}.md"
    text = _notes_text(notes)
    sections, loose = parse_notes(text)
    if notes is None and path.is_file():
        old, _ = parse_notes(path.read_text(encoding="utf-8", errors="replace"))
        sections = {k: v for k, v in old.items() if k in SECTIONS}
        loose = old.get("notes", "")
        sections = {k: ("" if v == "(not given)" else v) for k, v in sections.items()}
    head = (_git(wt, "rev-parse", "HEAD") or "").strip() or "(no commits)"
    branch = (_git(wt, "rev-parse", "--abbrev-ref", "HEAD") or "").strip() or "(unknown)"
    top = (_git(wt, "rev-parse", "--show-toplevel") or str(wt.resolve())).strip()
    now = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
    out = [f"# Handoff {job_id}", "",
           f"- written: {now}",
           f"- worktree: {top}",
           f"- branch: {branch}",
           f"- HEAD: {head}",
           ""]
    titles = [("goal", "Goal"), ("done", "Done"), ("files changed", "Files changed (auto)"),
              ("last verify/check result", "Last verify/check result (auto)"), ("decisions", "Decisions"),
              ("pending failures", "Pending failures"), ("next step", "Next step"),
              ("open questions", "Open questions")]
    for key, title in titles:
        if key == "files changed":
            body = _files_changed(wt, base)
        elif key == "last verify/check result":
            body = _last_check(wt, log_dir)
        else:
            body = sections.get(key) or "(not given)"
        out += [f"## {title}", "", body, ""]
    if loose:
        out += ["## Notes", "", loose, ""]
    directory.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text("\n".join(out), encoding="utf-8")
    tmp.replace(path)
    return str(path)


_READ_OUTPUT = ("Returns the handoff file text (compact Markdown). A job id reads <handoff dir>/<job_id>.md; "
                "a path (containing a path separator, ending in .md, or an existing file) is read directly. "
                "CLI: python -m scripts.chores.handoff read JOB_ID|PATH; executable "
                "scripts/chores/bin/bs-handoff. Raises FileNotFoundError when there is no such handoff.")


@header(_READ_OUTPUT,
        ref="Job id, or a path to a handoff file.",
        handoff_dir="Directory for handoff files. Defaults to BS_HANDOFF_DIR or ~/.cache/bs-chores/handoffs.")
def handoff_read(ref: str, *, handoff_dir: Location | None = None) -> str:
    """Read a handoff written by handoff_write, by job id or by path."""
    ref = str(ref)
    direct = Path(ref).expanduser()
    if os.sep in ref or ref.endswith(".md") or direct.is_file():
        path = direct
    else:
        path = globals()["handoff_dir"](handoff_dir) / f"{_check_job_id(ref)}.md"
    if not path.is_file():
        raise FileNotFoundError(f"no handoff at {path}")
    return path.read_text(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bs-handoff", description="Stage 6 handoffs (opt-in): write or read a "
                                     "compact handoff for a writer job.")
    sub = parser.add_subparsers(dest="action")
    w = sub.add_parser("write", help="write <handoff dir>/<job_id>.md and print its path")
    w.add_argument("job_id")
    w.add_argument("--notes", help="notes file, or notes text; '-' reads notes from stdin")
    w.add_argument("--worktree", default=".", help="git worktree to record (default: current directory)")
    w.add_argument("--base", help="also list files committed since the merge base with this revision")
    w.add_argument("--handoff-dir", help=f"default BS_HANDOFF_DIR or {HANDOFF_DIR}")
    w.add_argument("--log-dir", help="chores log directory for the last verify/check result")
    r = sub.add_parser("read", help="print a handoff by job id or path")
    r.add_argument("ref")
    r.add_argument("--handoff-dir", help=f"default BS_HANDOFF_DIR or {HANDOFF_DIR}")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if args.action is None:
        parser.print_usage(sys.stderr)
        return 2
    try:
        if args.action == "write":
            notes: Location | None = args.notes
            if notes == "-":
                notes = sys.stdin.read()
            elif notes is not None and "\n" not in notes and not Path(notes).expanduser().is_file() \
                    and re.search(r"[/\\]", notes):
                print(f"HANDOFF ERROR | notes file not found: {notes}", file=sys.stderr)
                return 1
            print(handoff_write(args.job_id, notes=notes, worktree=args.worktree, base=args.base,
                                handoff_dir=args.handoff_dir, log_dir=args.log_dir))
        else:
            sys.stdout.write(handoff_read(args.ref, handoff_dir=args.handoff_dir))
    except HandoffError as exc:
        print(f"HANDOFF ERROR | {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"HANDOFF ERROR | {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

