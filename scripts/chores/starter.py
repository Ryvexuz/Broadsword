"""Job starter packet (Stage 4, opt-in, tools-only): one file with the task, an orient block, the
files and symbols the task names with signatures, recent commits touching those files, and relevant
STATE / LESSONS / handoff lines. Full documents are listed by path, never inlined.

Kept apart from packet.py, whose 'python -m scripts.chores.packet' entry point is make-review-packet."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import sys
import time

from . import code as _code
from ._common import ChoreResult, Location, header
from .orient import _git, orient_lines

OUT_ENV = "BS_PACKET_DIR"
OUT_DIR = "~/.cache/bs-chores/packets"
DEFAULT_BUDGET = 4000
MIN_BUDGET = 200
MAX_FILES = 8
MAX_SYMBOLS = 12
COMMITS_PER_FILE = 3
DOC_LINES = 6
DOC_CAP = 400_000  # bytes of a notes document scanned
_SOURCE_SUFFIXES = {".rs", ".py", ".pyi", ".sh", ".bash", ".toml", ".md"}
_STOP = {"self", "true", "false", "none", "null", "test", "tests", "main", "mod", "pub", "use", "fn", "let",
         "impl", "struct", "enum", "trait", "crate", "super", "return", "with", "from", "import", "forge",
         "broadsword", "rust", "python", "cargo", "stage", "phase", "task", "file", "files", "the", "and",
         "for", "add", "fix", "new", "all", "not", "any", "src", "lib", "todo"}
_TICK = chr(96)

_OUTPUT = ("Prints the packet path on the first line, then 3-5 summary lines (task, orient, files/symbols, "
           "commits and notes, size vs budget). The packet file holds: task text, orient block, files and "
           "symbols named in the task with signatures (Stage 2 index), recent commits touching those files, "
           "relevant STATE/LESSONS/handoff lines, and a list by path of the full documents. The in-process "
           "result has the path as summary and the printed lines in key_lines. CLI exit 0 ok, 1 bad task or "
           "worktree, 2 invalid option. Executables scripts/chores/bin/bs-packet and "
           "'scripts/chores/bin/bs packet'. Opt-in: useful only if read instead of separate discovery.")


def _tokens(text: str) -> int:
    return (len(text) + 3) // 4


def _repos(worktree: Path, repo: str) -> list[tuple[str, Path]]:
    """(label, root) pairs to search. Forge is projects/forge under a Broadsword root, or the worktree
    itself when it is a Forge checkout."""
    if repo not in ("root", "forge", "both"):
        raise ValueError(f"repo must be root, forge or both, not {repo!r}")
    forge = worktree / "projects" / "forge"
    is_forge = (worktree / "forge.toml").is_file() or ((worktree / "Cargo.toml").is_file()
                                                        and (worktree / "host").is_dir() and not forge.is_dir())
    if repo == "root":
        return [("forge" if is_forge else "root", worktree)]
    if is_forge:
        return [("forge", worktree)]
    if not forge.is_dir():
        if repo == "forge":
            raise ValueError(f"no Forge checkout at {forge}")
        return [("root", worktree)]
    return [("forge", forge)] if repo == "forge" else [("root", worktree), ("forge", forge)]


def _task_text(task: str) -> tuple[str, str]:
    """(text, label). A task that names an existing file is read from it; anything else is literal text."""
    candidate = task.strip()
    if candidate and "\n" not in candidate and len(candidate) < 4096:
        try:
            path = Path(candidate).expanduser()
            if path.is_file():
                return path.read_text(encoding="utf-8", errors="replace"), str(path.resolve())
        except OSError:
            pass
    if not candidate:
        raise ValueError("empty task")
    return task, "inline text"


_PATH = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)*[\w.-]+\.(?:rs|py|pyi|sh|toml|md|json|txt|wgsl|usda))(?![\w/])")
_IDENT = re.compile(_TICK + r"([^" + _TICK + r"\n]{2,80})" + _TICK
                    + r"|\b([A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)+)\b|"
                    r"\b([A-Z][a-z0-9]+(?:[A-Z][a-z0-9]*)+)\b|\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\b")


def _names(task: str) -> tuple[list[str], list[str]]:
    paths = list(dict.fromkeys(m.group(1) for m in _PATH.finditer(task)))
    idents: list[str] = []
    for m in _IDENT.finditer(task):
        word = next(g for g in m.groups() if g is not None).strip()
        for part in re.split(r"[\s(),<>]+", word):
            part = part.strip(":.'\"")
            if not part or "/" in part or _PATH.fullmatch(part):
                continue  # paths and branch names are not symbols
            base = part.split("::")[-1]
            if len(base) < 4 or base.lower() in _STOP or (base.islower() and "_" not in base):
                continue  # short or plain lowercase words (out, usda) match too much
            if part not in idents:
                idents.append(part)
    return paths[:MAX_FILES], idents[:MAX_SYMBOLS * 2]


def _ls_files(root: Path) -> list[str]:
    out = _git(root, "ls-files", "-co", "--exclude-standard")
    return [line for line in (out or "").splitlines() if line]


def _find_paths(repos: list[tuple[str, Path]], paths: list[str]) -> list[tuple[str, Path, str]]:
    found: list[tuple[str, Path, str]] = []
    for label, root in repos:
        listing: list[str] | None = None
        for wanted in paths:
            direct = root / wanted
            if direct.is_file() and not direct.is_symlink():
                found.append((label, root, wanted))
                continue
            if listing is None:
                listing = _ls_files(root)
            for hit in [p for p in listing if p == wanted or p.endswith("/" + wanted)][:2]:
                if (root / hit).is_file():
                    found.append((label, root, hit))
    unique: list[tuple[str, Path, str]] = []
    for item in found:
        if all(not (item[1] == u[1] and item[2] == u[2]) for u in unique):
            unique.append(item)
    return unique[:MAX_FILES]


def _sig(source, s) -> str:
    sig = " ".join(source.text[s.decl:s.head].split())[:200]
    return f" | {sig}" if sig and source.lang not in ("markdown", "shell") else ""


def _signatures(repos: list[tuple[str, Path]], idents: list[str], files: list[tuple[str, Path, str]],
                db) -> tuple[list[str], list[tuple[str, Path, str]]]:
    """Signature lines for named symbols, and the files that define them."""
    lines: list[str] = []
    definers: list[tuple[str, Path, str]] = []
    for label, root, rel in files:
        path = root / rel
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data or path.suffix.lower() not in _SOURCE_SUFFIXES:
            continue
        try:
            source = _code.Source(Path(rel), data, db)
        except (SyntaxError, ValueError):
            continue
        wanted = [s for s in source.symbols
                  if any(i == s.name or i.split("::")[-1] == s.name.split("::")[-1] for i in idents)]
        if not wanted and not idents:
            wanted = [s for s in source.symbols if not s.kind.startswith("h")][:6]
        for s in wanted[:8]:
            lines.append(f"{label}:{rel}:{source.line(s.start)} {s.kind} {s.name}{_sig(source, s)}")
    for ident in idents:
        if len(lines) >= MAX_SYMBOLS * 2:
            break
        base = ident.split("::")[-1]
        for label, root in repos:
            try:
                sources = list(_code._sources(root, base, db, "sig"))
            except (OSError, ValueError):
                continue
            hits = 0
            for source in sources:
                rel = str(source.path)
                if label == "root" and rel.startswith("projects/forge/") and len(repos) > 1:
                    continue  # listed under forge instead
                for s in source.symbols:
                    if s.name.split("::")[-1] != base and s.name != ident:
                        continue
                    if "::" in ident and not (s.name == ident or s.name.endswith("::" + ident)):
                        continue
                    line = f"{label}:{rel}:{source.line(s.start)} {s.kind} {s.name}{_sig(source, s)}"
                    if line not in lines:
                        lines.append(line)
                        hits += 1
                    if (label, root, rel) not in definers and (label, root, rel) not in files:
                        definers.append((label, root, rel))
                    if hits >= 3:
                        break
                if hits >= 3:
                    break
    return lines, definers[:MAX_FILES]


def _commits(files: list[tuple[str, Path, str]]) -> list[str]:
    lines: list[str] = []
    for label, root, rel in files:
        out = _git(root, "log", f"-{COMMITS_PER_FILE}", "--format=%h %ad %s", "--date=short", "--", rel)
        if out:
            lines.append(f"{label}:{rel}")
            lines += ["  " + (row if len(row) <= 120 else row[:117] + "...") for row in out.splitlines()]
    return lines


def _broadsword_root(worktree: Path) -> Path | None:
    for candidate in [worktree, *worktree.parents]:
        if (candidate / "scripts" / "chores").is_dir() and (candidate / "review").is_dir():
            return candidate
    common = _git(worktree, "rev-parse", "--git-common-dir")
    if common:
        base = (worktree / common).resolve().parent
        if (base / "scripts" / "chores").is_dir():
            return base
    return None


def _doc_candidates(worktree: Path, repos: list[tuple[str, Path]], task_label: str) -> list[Path]:
    docs: list[Path] = []
    roots = [worktree, *(root for _, root in repos)]
    bs = _broadsword_root(worktree)
    if bs:
        roots.append(bs)
    for root in roots:
        for rel in ("STATE.md", "LESSONS.md", "review/LESSONS.md", "review/backlog-wave/STATE.md"):
            path = root / rel
            if path.is_file() and path not in docs:
                docs.append(path)
    wave = (bs / "review" / "backlog-wave") if bs else None
    if wave and wave.is_dir():
        stem = Path(task_label).name.replace(".prompt", "").replace(".md", "") if task_label != "inline text" else ""
        handoffs = sorted(wave.glob("*handoff*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        named = [p for p in handoffs if stem and p.name.startswith(stem)]
        for path in [*named, *handoffs[:2]]:
            if path not in docs:
                docs.append(path)
    return docs


def _doc_lines(docs: list[Path], terms: list[str]) -> list[str]:
    lines: list[str] = []
    terms = [t for t in dict.fromkeys(terms) if len(t) >= 3]
    if not terms:
        return lines
    pattern = re.compile("|".join(r"(?<!\w)" + re.escape(t) + r"(?!\w)" for t in terms))
    for doc in docs:
        try:
            text = doc.read_text(encoding="utf-8", errors="replace")[-DOC_CAP:]
        except OSError:
            continue
        hits: list[str] = []
        for row in reversed(text.splitlines()):  # newest notes tend to be last in STATE/LESSONS
            row = row.strip()
            if row and pattern.search(row) and row not in hits:
                hits.append(row if len(row) <= 220 else row[:217] + "...")
            if len(hits) >= DOC_LINES:
                break
        if hits:
            lines.append(f"{doc}")
            lines += ["  " + h for h in reversed(hits)]
    return lines


def _fit(sections: list[list], budget: int) -> tuple[str, bool]:
    """Sections are [title, lines, priority]. Trim or drop from the lowest priority (highest number)
    until within budget; the task (priority 0) is never dropped."""
    def render() -> str:
        out: list[str] = []
        for title, lines, _ in sections:
            if lines:
                out += [f"## {title}", *lines, ""]
        return "\n".join(out).rstrip() + "\n"
    text = render()
    trimmed = False
    guard = 0
    while _tokens(text) > budget and guard < 200:
        guard += 1
        options = [i for i, (_, lines, prio) in enumerate(sections) if prio > 0 and lines]
        if not options:
            break
        victim = max(options, key=lambda i: (sections[i][2], i))
        lines = sections[victim][1]
        if len(lines) > 3 and sections[victim][2] < 9:
            kept = lines[: max(2, len(lines) // 2)]
            if kept and kept[-1].startswith("... ["):
                kept = kept[:-1]
            sections[victim][1] = [*kept, f"... [trimmed to fit budget_tokens={budget}]"]
        else:
            sections[victim][1] = []
        trimmed = True
        text = render()
    return text, trimmed


@header(_OUTPUT,
        task="Task text, or a path to a file holding it (a prompt file works).",
        worktree="Worktree the job runs in (default: current directory).",
        repo="'root' (default), 'forge' or 'both': which checkout to search for named files and symbols.",
        budget_tokens=(f"Approximate token budget for the packet file, about 4 characters per token "
                       f"(default {DEFAULT_BUDGET}, minimum {MIN_BUDGET})."),
        out_dir="Directory for the packet file (default $BS_PACKET_DIR or ~/.cache/bs-chores/packets).",
        agent="Agent name for the orient block's AGENTS.md hash memory (default: $BS_AGENT, else $USER).")
def packet(task: str, worktree: Location = ".", *, repo: str = "root", budget_tokens: int = DEFAULT_BUDGET,
           out_dir: Location | None = None, agent: str | None = None) -> ChoreResult:
    """Write one starter packet file for a job and print its path plus a 3-5 line summary.
    CLI bs-packet or 'bs packet'."""
    start = time.monotonic()
    try:
        root = Path(worktree).expanduser()
        if not root.is_dir():
            raise NotADirectoryError(f"not a directory: {root}")
        root = root.resolve()
        if budget_tokens < MIN_BUDGET:
            raise ValueError(f"budget_tokens must be at least {MIN_BUDGET}")
        repos = _repos(root, repo)
        text, label = _task_text(task)
        paths, idents = _names(text)
        files = _find_paths(repos, paths)
        with _code._index() as db:
            sigs, definers = _signatures(repos, idents, files, db)
        touched = [*files, *[d for d in definers if d not in files]][:MAX_FILES]
        commits = _commits(touched)
        docs = _doc_candidates(root, repos, label)
        terms = [*[Path(rel).name for _, _, rel in touched], *[i.split("::")[-1] for i in idents]]
        if label != "inline text":
            terms.append(Path(label).name.replace(".prompt", ""))
        notes = _doc_lines(docs, terms)
        orient, _ = orient_lines(root, agent=agent, remember=False, always_agents=True)
        task_lines = text.strip().splitlines()
        # Fence the task so its own Markdown headings do not read as packet sections.
        fence = _TICK * 3
        while fence in text:
            fence += _TICK
        sections = [
            ["Task (" + label + ")", [fence + "text", *task_lines, fence], 0],
            ["Orient", orient, 1],
            ["Named in the task", [*(f"file {lb}:{r}" for lb, _, r in files),
                                   *([f"symbols looked up: {', '.join(idents)}"] if idents else []),
                                   *sigs] or ["nothing in the task matched a file or symbol"], 2],
            ["Recent commits touching those files", commits, 4],
            ["Relevant STATE / LESSONS / handoff lines", notes, 3],
            ["Full documents (by path, not inlined)", [str(d) for d in docs], 5],
        ]
        head_tokens = _tokens(f"# Starter packet | {root} | repo {repo} | budget {budget_tokens}") + 1
        body, trimmed = _fit(sections, max(MIN_BUDGET // 2, budget_tokens - head_tokens))
        directory = Path(out_dir or os.getenv(OUT_ENV) or OUT_DIR).expanduser()
        directory.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256((str(root) + "\0" + text).encode()).hexdigest()[:10]
        path = directory / f"packet-{time.strftime('%Y%m%d-%H%M%S')}-{digest}.md"
        head = f"# Starter packet | {root} | repo {repo} | ~{_tokens(body)} tokens | budget {budget_tokens}\n\n"
        path.write_text(head + body, encoding="utf-8")
        first = next((row.strip() for row in task_lines if row.strip()), "")
        summary_lines = [
            str(path),
            f"task: {label} | {len(task_lines)} lines | {first[:100]}",
            "orient: " + " | ".join(orient[1:3])[:220],
            (f"named: {len(files)} files, {len(sigs)} signature lines | commits: "
             f"{sum(1 for c in commits if not c.startswith('  '))} files | notes: "
             f"{sum(1 for n in notes if n.startswith('  '))} lines"),
            (f"size: ~{_tokens(head + body)} tokens (budget {budget_tokens}){' | trimmed' if trimmed else ''}"
             f" | docs listed: {len(docs)}"),
        ]
        ok = True
    except (OSError, ValueError) as exc:
        ok, summary_lines = False, [f"PACKET ERROR | {exc}"]
    return ChoreResult(ok=ok, summary=summary_lines[0], counts={"lines": len(summary_lines)},
                       key_lines=summary_lines, wall_s=round(time.monotonic() - start, 4),
                       log_path=summary_lines[0] if ok else "")


def main(argv: list[str] | None = None) -> int:
    meanings = {p["name"]: p["meaning"] for p in packet.CHORE["parameters"]}  # type: ignore[attr-defined]
    parser = argparse.ArgumentParser(prog="packet", description=packet.__doc__)
    parser.add_argument("task", help=meanings["task"])
    parser.add_argument("worktree", nargs="?", default=".", help=meanings["worktree"])
    parser.add_argument("--repo", choices=("root", "forge", "both"), default="root", help=meanings["repo"])
    parser.add_argument("--budget-tokens", type=int, default=DEFAULT_BUDGET, help=meanings["budget_tokens"])
    parser.add_argument("--out-dir", help=meanings["out_dir"])
    parser.add_argument("--agent", help=meanings["agent"])
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    result = packet(args.task, args.worktree, repo=args.repo, budget_tokens=args.budget_tokens,
                    out_dir=args.out_dir, agent=args.agent)
    print("\n".join(result["key_lines"]), flush=True)
    if not result["ok"] and "budget_tokens" in result["summary"]:
        return 2
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
