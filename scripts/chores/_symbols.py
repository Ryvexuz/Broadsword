"""Source spans for bs code. All offsets are half-open character offsets in LF text."""
from __future__ import annotations

import ast
from bisect import bisect_left
import io
import re
import tokenize
from typing import NamedTuple


class Symbol(NamedTuple):
    name: str                 # qualified
    kind: str
    start: int                # including docs, attributes and indentation
    decl: int                 # declaration without docs
    head: int                 # end of signature
    end: int
    doc_start: int = 0        # Python docstring follows the signature
    doc_end: int = 0


class Spans(NamedTuple):
    symbols: list[Symbol]
    ignored: list[tuple[int, int]]  # comments and literals, for reference lookup


def _indent(text, pos):
    line = text.rfind("\n", 0, pos) + 1
    return pos if text[line:pos].strip() else line


def _before(text, pos):
    while pos and text[pos-1].isspace():
        pos -= 1
    return pos


def _comments(text, pos):
    while pos and text[pos - 1] == "\n":
        line = text.rfind("\n", 0, pos - 1) + 1
        prev = text[line:pos].lstrip()
        if not prev.startswith("#") or prev.startswith("#!"):
            break
        pos = line
    return pos


def _python(text):
    tree = ast.parse(text)
    starts = [0, *(m.end() for m in re.finditer("\n", text))]
    raw = text.encode().split(b"\n")

    def offset(line, col):
        # AST columns count UTF-8 bytes. Tokenize columns count characters.
        return starts[line - 1] + len(raw[line - 1][:col].decode())

    ignored, colons, decorators = [], [], []
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type in (tokenize.STRING, tokenize.COMMENT) or tokenize.tok_name[token.type].endswith("STRING_MIDDLE"):
            ignored.append((starts[token.start[0]-1] + token.start[1], starts[token.end[0]-1] + token.end[1]))
        elif token.string == ":":
            colons.append(starts[token.start[0]-1] + token.start[1])
        elif token.string == "@":
            decorators.append(starts[token.start[0]-1] + token.start[1])

    symbols = []

    def decorated_start(node, decl):
        if getattr(node, "decorator_list", None):
            d = node.decorator_list[0]
            return decorators[bisect_left(decorators, offset(d.lineno, d.col_offset)) - 1]
        return decl

    def visit(node, scope):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            decl = offset(node.lineno, node.col_offset)
            first = node.body[0]
            body = offset(first.lineno, first.col_offset)
            head = colons[bisect_left(colons, decorated_start(first, body)) - 1] + 1
            start = _comments(text, _indent(text, decorated_start(node, decl)))
            end = offset(node.end_lineno, node.end_col_offset)
            if trailing := re.compile(r"[ \t]*#[^\n]*").match(text, end):
                end = trailing.end()
            doc = (body, offset(first.end_lineno, first.end_col_offset)) if ast.get_docstring(node) is not None else (0, 0)
            name = scope + node.name
            kind = "class" if isinstance(node, ast.ClassDef) else "def"
            symbols.append(Symbol(name, kind, start, decl, head, end, *doc))
            scope = name + "."
        for child in ast.iter_child_nodes(node):
            visit(child, scope)

    visit(tree, "")
    return Spans(symbols, ignored)


# Rust lifetimes are not character literals. Skip nested block comments separately.
_RUST_LITERAL = re.compile(
    r'//[^\n]*|/\*|(?:[bc]?r)(#*)".*?"\1|"(?:\\.|[^"\\])*"|'
    r"'(?:\\(?:x\w\w|u\{[\da-fA-F_]+\}|.)|[^'\\\n])'", re.S)
_RUST_ITEM = re.compile(
    r'\b(?:pub(?:\s*\([^)]*\))?\s+)?(?:(?:unsafe|async|default|extern|const)\s+)*'
    r'(?:(?P<kind>(?:fn|struct|enum|trait|mod|const)\b|macro_rules\s*!)\s*(?P<name>(?:r#)?\w+)'
    r'|(?P<impl>impl)\b)')


def _rust_mask(text):
    ignored, docs = [], {}
    pos = 0
    while m := _RUST_LITERAL.search(text, pos):
        pos = m.end()
        if m[0] == "/*":
            depth = 1
            for part in re.compile(r"/\*|\*/").finditer(text, pos):
                depth += 1 if part[0] == "/*" else -1
                if not depth:
                    pos = part.end()
                    break
            else:
                pos = len(text)
        ignored.append((m.start(), pos))
        if re.match(r"///(?!/)|/\*\*(?!\*)", text[m.start():m.start()+4]):
            docs[pos] = m.start()
    return _mask(text, ignored), ignored, docs


def _mask(text, spans):
    chars = list(text)
    for start, end in spans:
        chars[start:end] = re.sub(r"[^\n]", " ", text[start:end])
    return "".join(chars)


def _pairs(code):
    pairs, stack = {}, []
    for m in re.finditer(r"[(){}\[\]]", code):
        if m[0] in "([{":
            stack.append((m[0], m.start()))
        elif stack and stack[-1][0] == {")": "(", "]": "[", "}": "{"}[m[0]]:
            _, begin = stack.pop()
            pairs[begin] = m.start()
    return pairs


def _rust_end(code, pairs, pos, kind):
    # Jump over array types, parameter lists, const expressions and macro bodies.
    head, angles = None, 0
    while pos < len(code):
        c = code[pos]
        if c == ";":
            return head if head is not None else pos, pos + 1
        if c == "<" and kind != "value":
            angles += 1
        elif c == ">" and angles and code[pos-1] != "-":
            angles -= 1
        if c == "=" and kind == "const" and not angles:
            head = pos
            kind = "value"
        if (c == "{" and not angles and kind not in ("const", "value")) or (kind == "macro_rules" and c in "(["):
            if pos not in pairs:
                break
            end = pairs[pos] + 1
            if kind == "macro_rules" and code.startswith(";", end):
                end += 1
            return pos, end
        if c == "}":
            break
        pos = pairs.get(pos, pos) + 1
    raise ValueError(f"unclosed Rust declaration at line {code.count(chr(10), 0, pos) + 1}")


def _impl_type(header):
    # impl<'a> path::Trait<T> for path::Type<'a> where ...
    depth, name = 0, ""
    for token in re.findall(r"\w+|[<>]", header):
        if token == "<":
            depth += 1
        elif token == ">":
            depth -= 1
        elif not depth:
            if token == "where":
                break
            name = token
    return name


def _rust(text):
    code, ignored, docs = _rust_mask(text)
    pairs = _pairs(code)
    for attr in re.finditer(r"#\s*\[", code):
        if attr.end() - 1 in pairs:
            docs[pairs[attr.end() - 1] + 1] = attr.start()
    symbols, parents = [], []
    pos = 0
    while m := _RUST_ITEM.search(code, pos):
        pos = m.end()
        kind = "impl" if m["impl"] else m["kind"].rstrip("! ").strip()
        prev = _before(code, m.start())
        if prev and code[prev-1] not in ";{}]":
            continue  # impl Trait or *const T in a type position
        head, end = _rust_end(code, pairs, pos, kind)
        name = _impl_type(code[pos:head]) if kind == "impl" else m["name"]
        while parents and parents[-1].end <= m.start():
            parents.pop()
        if parents:
            name = parents[-1].name + "::" + name
        begin = m.start()
        while (before := _before(text, begin)) in docs:
            begin = docs[before]
        symbol = Symbol(name, kind, _indent(text, begin), m.start(), head, end)
        symbols.append(symbol)
        pos = end
        if kind in ("impl", "trait", "mod", "fn") and code[head] == "{":
            parents.append(symbol)
            pos = head + 1
    return Spans(symbols, ignored)


_SHELL_FUNCTION = re.compile(
    r"(?m)^[ \t]*(?:function\s+(?P<fn>[\w.:-]+)(?:\s*\(\s*\))?|"
    r"(?P<name>[\w.:-]+)\s*\(\s*\))\s*(?P<body>[{(])")
_HERE = re.compile(r"""(?<!<)<<(?!<)(-?)[ \t]*['"\\]?([\w.-]+)['"]?""")


def _shell_mask(text):
    # Resume double quotes after $(...). Queue heredocs until the command's newline.
    ignored, pending, resume = [], [], []
    quote, pos = "", 0
    while pos < len(text):
        c = text[pos]
        if c == "\n" and pending:
            pos += 1
            for marker in pending:
                end = marker.search(text, pos)
                stop = end.end() if end else len(text)
                ignored.append((pos, stop))
                pos = stop
            pending.clear()
        elif not quote and c == "#" and (not pos or text[pos-1] in " \t\n;|&("):
            end = text.find("\n", pos)
            end = end if end >= 0 else len(text)
            ignored.append((pos, end))
            pos = end
        elif not quote and (m := _HERE.match(text, pos)):
            pending.append(re.compile(r"(?m)^" + (r"\t*" if m[1] else "") + re.escape(m[2]) + r"$(?:\n)?"))
            pos = m.end()
        elif not quote and c == "'":
            end = text.find("'", pos + 1)
            end = end + 1 if end >= 0 else len(text)
            ignored.append((pos, end))
            pos = end
        elif c == "\\":
            ignored.append((pos, min(pos + 2, len(text))))
            pos += 2
        elif c == '"':
            quote = "" if quote else '"'
            pos += 1
        elif text.startswith("$(", pos) or (not quote and c == "("):
            resume.append(quote)
            quote = ""
            pos += 2 if c == "$" else 1
        elif not quote and c == ")" and resume:
            quote = resume.pop()
            pos += 1
        elif quote:
            end = pos + 1
            while end < len(text) and text[end] not in '"\\$':
                end += 1
            ignored.append((pos, end))
            pos = end
        else:
            pos += 1
    return _mask(text, ignored), ignored


def _shell(text):
    code, ignored = _shell_mask(text)
    # Braces are reserved words only when separate from arguments and expansions.
    # Case patterns can close with ')' without a corresponding '('.
    pairs, stack = {}, []
    for m in re.finditer(r"(?<![^\s;()&|])[{}](?=[\s;)&|]|$)|(?<!\S)(?:case|esac)\b|[()]", code):
        word = m[0]
        if word in ("case", "{", "("):
            stack.append((word, m.start()))
        elif stack and stack[-1][0] == {"esac": "case", "}": "{", ")": "("}[word]:
            _, begin = stack.pop()
            pairs[begin] = m.start()
    symbols, parents = [], []
    for m in _SHELL_FUNCTION.finditer(code):
        head = m.start("body")
        if head not in pairs:
            raise ValueError(f"unclosed shell function {m[0].strip()}")
        while parents and parents[-1].end <= m.start():
            parents.pop()
        name = m["fn"] or m["name"]
        if parents:
            name = parents[-1].name + "." + name
        decl = m.start() + len(m[0]) - len(m[0].lstrip())
        symbol = Symbol(name, "function", _comments(text, m.start()), decl, head, pairs[head] + 1)
        parents.append(symbol)
        symbols.append(symbol)
    return Spans(symbols, ignored)


def _markdown(text):
    symbols, stack = [], []
    fence, previous = None, None
    pos = 0
    for line in text.splitlines(keepends=True):
        begin = pos
        pos += len(line)
        if fence:
            if fence.fullmatch(line):
                fence = None
            continue
        if m := re.match(r" {0,3}(`{3,}|~{3,})", line):
            fence = re.compile(r" {0,3}" + m[1][0] + "{%d,}" % len(m[1]) + r"\s*")
            previous = None
            continue
        if m := re.match(r" {0,3}(#{1,6})\s+(.+)", line):
            level, name = len(m[1]), re.sub(r"\s+#+\s*$", "", m[2]).strip()
        elif previous and (m := re.fullmatch(r" {0,3}(=+|-+)\s*", line)):
            begin, name = previous
            level = 1 if m[1][0] == "=" else 2
        else:
            previous = (begin, line.strip()) if line.strip() else None
            continue
        previous = None
        while stack and stack[-1][0] >= level:
            _, index = stack.pop()
            symbols[index] = symbols[index]._replace(end=begin)
        stack.append((level, len(symbols)))
        symbols.append(Symbol(name, f"h{level}", begin, begin, pos, len(text)))
    return Spans(symbols, [])


def language(path, data):
    suffix = path.suffix.lower()
    first = data.partition(b"\n")[0] if data.startswith(b"#!") else b""
    if suffix in (".py", ".pyi") or b"python" in first:
        return "python"
    if suffix in (".sh", ".bash", ".zsh") or b"sh" in first:
        return "shell"
    if suffix == ".rs":
        return "rust"
    if suffix in (".md", ".markdown"):
        return "markdown"
    return "text"


def parse(lang, text):
    if lang == "text":
        return Spans([], [])
    return {"rust": _rust, "python": _python, "shell": _shell, "markdown": _markdown}[lang](text)
