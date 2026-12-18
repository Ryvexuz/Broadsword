"""Opt-in source navigation. Search the working tree and index only matching files."""
from __future__ import annotations

import argparse
import base64
from bisect import bisect_right
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

from ._common import ChoreResult, Location, header
from ._symbols import Spans, Symbol, _before, _indent, language, parse


@contextmanager
def _index():
    path = Path.home() / ".cache/bs-chores/code-index"
    db = None
    try:
        try:
            path.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(path / "symbols.sqlite3", isolation_level=None)
            db.execute("CREATE TABLE IF NOT EXISTS symbols "
                       "(blob TEXT, lang TEXT, spans TEXT, PRIMARY KEY(blob, lang))")
        except (OSError, sqlite3.Error):
            if db:
                db.close()
            db = None
        yield db
    finally:
        if db:
            db.close()


def _spans(db, lang, data, text):
    if db is None or lang == "text":
        return parse(lang, text)
    # Hash the same bytes we parse, including untracked files and unstaged edits.
    blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()
    try:
        row = db.execute("SELECT spans FROM symbols WHERE blob=? AND lang=?", (blob, lang)).fetchone()
        if row:
            symbols, ignored = json.loads(row[0])
            return Spans([Symbol(*s) for s in symbols], [tuple(pair) for pair in ignored])
    except sqlite3.Error:
        return parse(lang, text)
    spans = parse(lang, text)
    try:
        db.execute("INSERT OR IGNORE INTO symbols VALUES (?,?,?)", (blob, lang, json.dumps(spans)))
    except sqlite3.Error:
        pass  # Busy or read-only cache. The current parse is still valid.
    return spans


class Source:
    def __init__(self, path, data, db, *, plain=False):
        self.path = path
        self.text = data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
        self.lang = language(path, data)
        self.starts = [0] if self.text else []
        self.starts.extend(m.end() for m in re.finditer("\n", self.text) if m.end() < len(self.text))
        self.total = len(self.starts)
        self.symbols, self.ignored = Spans([], []) if plain else _spans(db, self.lang, data, self.text)
        self.declarations = [s.decl for s in self.symbols]

    def line(self, pos):
        return bisect_right(self.starts, pos)

    def label(self, start, end):
        return f"{self.line(start)}-{self.line(end - 1)}"

    def render(self, spans, *, outline=False):
        # Count source lines with no displayed characters. Partial lines still
        # contribute omitted tokens, e.g. a one-line function body after sig.
        shown = last = pos = 0
        omitted = len(self.text)
        gaps = []
        for start, end in spans:
            a, b = self.line(start), self.line(end - 1)
            shown += b - max(a - 1, last)
            last = b
            if self.text[end-1] != "\n" and self.text.startswith("\n", end):
                end += 1
            omitted -= end - start
            if not outline and pos < start:
                gaps.append(self.gap(pos, start))
            pos = end
        if not outline and pos < len(self.text):
            gaps.append(self.gap(pos, len(self.text)))
        where = "outside signatures" if outline else ", ".join(gaps)
        return _omitted(self.total - shown, omitted, where)

    def gap(self, start, end):
        partial = (start and self.text[start-1] != "\n") or (end < len(self.text) and self.text[end-1] != "\n")
        return self.label(start, end) + (" incl. partial" if partial else "")

    def describe(self, symbol):
        return f"{self.path}:{self.line(symbol.start)} {symbol.kind} {symbol.name}"


def _omitted(lines, chars, where):
    tokens = (chars + 3) // 4
    suffix = f" ({where})" if where and chars else ""
    return f"omitted {lines} lines, ~{tokens} tokens{suffix}", {"omitted_lines": lines, "omitted_tokens": tokens}


def _display(source, spans):
    start, end = spans[0][0], spans[-1][1]
    label = source.label(start, end)
    body = [source.text[a:b].removesuffix("\n") for a, b in spans]
    note, counts = source.render(spans)
    return f"{source.path} lines {label} of {source.total} | {note}", "\n".join(body).split("\n"), counts


def _outline(source):
    rows, spans = [], []
    for s in source.symbols:
        sig = " ".join(source.text[s.decl:s.head].split())
        detail = "" if source.lang in ("markdown", "shell") else f" | {sig}"
        rows.append(f"{source.label(s.start, s.end)} {s.kind} {s.name}{detail}")
        spans.append((s.decl, s.head))
    note, counts = source.render(spans, outline=True)
    return f"{source.path} | {source.total} lines | {len(rows)} symbols | {note}", rows, counts


def _select(sources, query):
    matches = []
    for src in sources:
        for s in src.symbols:
            if (s.kind == "impl") != query.startswith("impl "):
                continue
            name = query.removeprefix("impl ")
            if s.name == name or s.name.endswith(("." + name, "::" + name)):
                matches.append((src, s))
    if not matches:
        raise ValueError(f"unknown symbol {query!r}")
    if len(matches) > 1:
        choices = ", ".join(src.describe(s) for src, s in matches)
        raise ValueError(f"ambiguous symbol {query!r} | {choices}")
    return matches[0]


def _read(source, symbol, lines):
    if symbol is not None:
        _, s = _select([source], symbol)
        return _display(source, [(s.start, s.end)])
    m = re.fullmatch(r"(\d+):(\d+)", lines or "")
    if not m or not 1 <= int(m[1]) <= int(m[2]) <= source.total:
        raise ValueError(f"expected --lines a:b within 1-{source.total}")
    a, b = map(int, m.groups())
    end = source.starts[b] if b < source.total else len(source.text)
    return _display(source, [(source.starts[a - 1], end)])


def _files(root, query):
    if shutil.which("rg"):
        # Stream candidate files. Recheck hits against the indexed snapshot so
        # offsets cannot shift underneath us if the working copy is being edited.
        cmd = ["rg", "--no-config", "--json", "-F", "--", query, "."]
        with tempfile.TemporaryFile() as errors, subprocess.Popen(
                cmd, cwd=root, stdout=subprocess.PIPE, stderr=errors) as proc:
            for line in proc.stdout:
                event = json.loads(line)
                if event["type"] == "begin":
                    path = event["data"]["path"]
                    name = path.get("text")
                    yield root / (name if name is not None else os.fsdecode(base64.b64decode(path["bytes"])))
            if proc.wait() not in (0, 1):
                errors.seek(0)
                raise ValueError(errors.read().decode(errors="replace").strip() or f"rg exited {proc.returncode}")
        return
    # Offline CI may have Git but no ripgrep. Respect ignores in each checkout.
    if shutil.which("git"):
        proc = subprocess.run(["git", "ls-files", "-coz", "--exclude-standard", "--", "."],
                              cwd=root, capture_output=True)
        if not proc.returncode:
            for name in proc.stdout.split(b"\0"):
                if name:
                    yield root / os.fsdecode(name)
            return
    for directory, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if not name.startswith("."):
                yield Path(directory) / name


def _sources(root, query, db, action):
    paths = set(_files(root, query))
    forge = root / "projects/forge"
    if forge.is_dir():
        paths.update(_files(forge, query))
    for path in sorted(paths):
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data or query.encode() not in data:
            continue
        relative = path.relative_to(root)
        if action != "find" and language(path, data) == "text":
            continue
        try:
            yield Source(relative, data, db)
        except (SyntaxError, ValueError):
            # A broken file can still contain grep hits, never infer a definition.
            if action == "find":
                yield Source(relative, data, db, plain=True)


def _kind(src, start, end):
    i = bisect_right(src.ignored, (start, len(src.text) + 1)) - 1
    if i >= 0 and start < src.ignored[i][1]:
        return "comment"
    i = bisect_right(src.declarations, start) - 1
    if i >= 0:
        s = src.symbols[i]
        if start < s.head:
            if s.kind == "impl":
                return "impl"
            name = s.name if src.lang == "markdown" else re.split(r"::|\.", s.name)[-1]
            match = re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", src.text[s.decl:s.head])
            if match and start < s.decl + match.end() and s.decl + match.start() < end:
                return "def"
    if src.lang in ("text", "markdown"):
        return "comment"
    return "call"


def _reference(src, start, pos, target):
    owner, symbol = target
    prefix = src.text[start:pos]
    if src.lang != owner.lang:
        return False
    if src.lang == "shell":
        return re.search(r"(?:^|[;&|(]|\b(?:then|do|if|while|until))\s*!?\s*$", prefix)
    separator = "::" if src.lang == "rust" else "."
    scope, _, _ = symbol.name.rpartition(separator)
    if not scope:
        return True
    parent = scope.split(separator)[-1]
    # Resolve explicit types, self/cls, and simple annotations or constructors.
    container = next((s for s in owner.symbols if s.name == scope and s.start <= symbol.decl < s.end), None)
    inside = src is owner and container and container.start <= pos < container.end
    receiver = re.search(r"(\w+)(?:\([^()]*\))?\s*(?:\.|::)\s*$", prefix)
    if not receiver:
        return inside or (container and container.kind == "mod")
    var = receiver[1]
    if var == parent:
        return True
    if var in ("self", "Self", "cls"):
        return any(s.name == scope and s.start <= pos < s.end for s in src.symbols)
    context = max((s.decl for s in src.symbols if s.decl <= pos < s.end and s.kind in ("fn", "def")), default=0)
    binding = re.compile(r"\b" + re.escape(var) + r"\s*(?::\s*&?(?:mut\s+)?|=\s*)(\w+)")
    types = binding.findall(src.text[context:pos])
    return bool(types and types[-1] == parent)


def _matches(src, pattern, target):
    hits = {}
    for m in pattern.finditer(src.text):
        pos = m.start()
        label = _kind(src, pos, m.end())
        line = src.line(pos)
        start = src.starts[line - 1]
        end = src.starts[line] if line < src.total else len(src.text)
        if target and (label != "call" or not _reference(src, start, pos, target)):
            continue
        priority = ("def", "impl", "call", "comment").index(label)
        if line not in hits or priority < hits[line][0]:
            hits[line] = priority, f"{src.path}:{line} {label} {src.text[start:end].strip()}"
    return hits.values()


def _search(action, query, root, kind, limit, db):
    needle = query if action == "find" else re.split(r"::|\.", query.removeprefix("impl "))[-1]
    if not needle or "\n" in needle:
        raise ValueError("expected a nonempty single-line query")
    sources = _sources(root, needle, db, action)
    target = None
    pattern = re.compile(re.escape(needle))
    if action != "find":
        sources = list(sources)
        target = src, s = _select(sources, query)
        if action == "sig":
            spans = [(s.start, _before(src.text, s.head))]
            if s.doc_end:
                spans.append((_indent(src.text, s.doc_start), s.doc_end))
            return _display(src, spans)
        word = r"[\w.-]" if src.lang == "shell" else r"\w"
        pattern = re.compile(f"(?<!{word})" + re.escape(needle) + f"(?!{word})")
    hits = [hit for src in sources for hit in _matches(src, pattern, target)]
    hits.sort(key=lambda hit: hit[0])
    rows = [row for priority, row in hits if kind == "any" or priority == 0]
    cut = len(rows) if limit is None else limit
    rest = rows[cut:]
    where = ""
    if rest:
        first = re.split(r" (?:def|impl|call|comment) ", rest[0], maxsplit=1)[0]
        where = f"matches from {first} onward"
    note, counts = _omitted(len(rest), sum(len(row) + 1 for row in rest), where)
    title = f"{len(rows[:cut])} of {len(rows)} matches"
    if target:
        title += f" for {target[0].describe(target[1])}"
    return f"{title} | {note}", rows[:cut], counts


@header("Plain text or --json. Omission counts cover source outside displayed spans, or matching lines "
        "beyond --limit. Tokens are estimated at four characters each. No usage ledger or log writes.",
        covers=("bs code", "rg --json"),
        action="outline, read, find, callers or sig.",
        target="File for outline/read, literal query for find, symbol for sig/callers.",
        symbol="Read one name, e.g. Type::method, Class.method or 'impl Type'.",
        lines="Read an inclusive 1-based range a:b.",
        kind="Find any matches or just def lines. Strings and prose are labelled comment.",
        limit="Show this many matching lines after sorting definitions first. Unset shows all.",
        root="Search directory, including projects/forge when present. File arguments are relative to it.")
def bs_code(action: str, target: Location, *, symbol: str | None = None, lines: str | None = None,
            kind: str = "any", limit: int | None = None, root: Location = ".") -> ChoreResult:
    """Use `scripts/chores/bin/bs code` or `bs-code` for Rust, Python, shell and Markdown.
    Try `bs code outline FILE`, `read FILE --symbol NAME`, `read FILE --lines A:B`,
    `find QUERY [--kind def] [--limit N]`, `callers NAME` or `sig NAME`.
    Callers resolves a unique definition and checks lexical references without type inference."""
    start = time.monotonic()
    try:
        with _index() as db:
            if action in ("outline", "read"):
                path = Path(root) / target
                source = Source(Path(target), path.read_bytes(), db, plain=lines is not None)
                if action == "read" and (symbol is None) == (lines is None):
                    raise ValueError("read requires exactly one of --symbol or --lines")
                result = _outline(source) if action == "outline" else _read(source, symbol, lines)
            elif action in ("find", "sig", "callers"):
                if kind not in ("any", "def") or (limit is not None and limit < 0):
                    raise ValueError("expected kind any or def and a nonnegative limit")
                result = _search(action, str(target), Path(root), kind, limit, db)
            else:
                raise ValueError(f"unknown action {action!r}")
        summary, rows, counts = result
        ok = True
    except (OSError, SyntaxError, ValueError) as exc:
        ok, summary, rows, counts = False, f"bs code: {exc}", [], {}
    return ChoreResult(ok=ok, summary=summary, key_lines=rows, counts=counts,
                       wall_s=round(time.monotonic() - start, 4), log_path="")


def main():
    parser = argparse.ArgumentParser(prog="bs code", description=bs_code.__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action, target in (("outline", "file"), ("read", "file"), ("find", "query"),
                           ("callers", "symbol"), ("sig", "symbol")):
        cmd = sub.add_parser(action)
        cmd.add_argument("target", metavar=target)
        cmd.add_argument("--json", action="store_true")
        if action == "read":
            select = cmd.add_mutually_exclusive_group(required=True)
            select.add_argument("--lines", metavar="a:b")
            select.add_argument("--symbol")
        if action == "find":
            cmd.add_argument("--kind", choices=("def", "any"), default="any")
            cmd.add_argument("--limit", type=int)
    args = vars(parser.parse_args())
    as_json = args.pop("json")
    result = bs_code(**args)
    if as_json:
        print(json.dumps(result))
    else:
        stream = sys.stdout if result["ok"] else sys.stderr
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
        print("\n".join([result["summary"], *result["key_lines"]]), file=stream)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
