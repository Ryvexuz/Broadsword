"""Lint a task brief against the measured first-pass rules. Read-only.

Usage:
    python -I scripts/brief_lint.py --max-lines N --max-bullets N --max-files N --max-done-lines N [--root <repo>] <brief.md> [...]

The four limits are required flags (nothing is hard-coded here; the settings rule). The
measured values (state/staging/selfcheck/NOTES.md) are 30, 8 and 2; the done-check cap is 10.
Optional claim-gap limits: --min-hard-cases N, --big-file-lines N, --min-pasted-lines N.
Each enables only its own rule; omitted limits leave R9-R11 off.

Rules, each printed as `PASS` or `FAIL` per brief:
  lines     non-blank lines at most --max-lines; the first --max-done-lines lines of the done check
            are not counted, any beyond that are
  bullets   top-level bullets anywhere outside the Done check (before the first section too; in
            Claims only bullets that name no path), at most --max-bullets; a brief with no
            Requirements section (any heading form) is a failure
  files     distinct path-like tokens on any line outside the Done check (backticked or not), at
            most --max-files unless the Claims text states a reason (the word "reason" or "because")
  donecheck a Done check section exists, has at least one item, and every item holds a
            backtick span that is a command (first word: broadsword, python, cargo, git, ...)

A brief with more than one Done check section fails the donecheck rule ("more than one Done
check section").

Claim-gap rules (printed after the four rules as `FAIL claimgap-Rn` or `WARN claimgap-Rn`; a brief
with no FAIL prints `PASS claimgap`). They compare what Requirements and the Done check name with
the Claims (a claim covers a path when it equals it, is a folder prefix of it, or ends with it):
  R1  FAIL  a repo path (has a file extension or ends in "/") named in Requirements or the Done
            check and not covered by a claim. A path after "Broadsword's" or in a clause whose
            subject is another task ("n20-47 copies ... updates `ROADMAP.md`") is skipped.
  R1c FAIL  a path after the word "Claim" in any other section (an orchestrator note such as
            "Claim src/a.rs and lift it") that Claims does not cover.
  R1b WARN  "bench example" or "example binary/program" in Requirements, nothing claimed under
            examples/.
  R2  FAIL  `pub mod X;` or a backticked `X` in a "submodule" sentence of Requirements, and no
            claimed X.rs or X/mod.rs stub.
  R3        a `--flag` in Requirements of a brief that claims crates/broadsword/ while the parser
            crates/broadsword/src/tools.rs is not claimed: FAIL when the sentence says the flag is
            new (new, add, introduce, accept), else WARN.
  R4  FAIL  "new required setting/key" in Requirements without config.rs, broadsword.toml and
            tests/support/mod.rs claimed.
  R5  WARN  only with --root: each backticked function or symbol (snake_case, `::` or `()`) of
            Requirements or the Done check, and the files `git grep` finds it in that are not claimed.
  R6  FAIL  hot whole-file claims need a Hot file: reason. With --root, flagged hotspot
            report entries also accept Split first: <task id>; original HOT rules take precedence.
  R7  FAIL  whole src/ or tests/ claims, at the root or under crates/<name>/.
  R8  WARN  with --root, claimed files over broadsword.toml's hotspot_lines; unreadable
            settings or files are reported as warnings.
  R9  FAIL  with --min-hard-cases, Risk: high in Board needs that many Hard cases list items,
            each naming a backticked snake_case test also named in the Done check.
  R10 FAIL  with --root and --big-file-lines, an existing claimed file over that newline
            count needs "wiring" in its own Claims bullet or a claimed (new) file
            anywhere in the same project (any folder).
            New files are not counted; outside-root or unreadable paths WARN.
  R11 FAIL  with --min-pasted-lines, a GPT Model in Board naming an outside-repo path
            needs a Pasted or Pasted protocol section with that many non-empty body lines.

Plan preflight (only with --root <repo> --preflight-ref <main branch>; `--queue-list <file>` holds
`broadsword queue list` output). Each rule prints `FAIL preflight-Pn` with the missing list; a brief with
none prints `PASS preflight`. A path counts as present when it is in the ref's tree, or is claimed
"(new)" (a file under a claimed new folder too). Paths under scratch/ state/ build/ worktrees/ projects/,
placeholders with `<` or `*`, and sentences saying "separate task" are not checked.
  P0  the tree of the ref cannot be read (bad ref or not a repo): fail closed
  P1  a path named anywhere in the brief (Done check commands included) missing from the ref
  P2  a .md doc the brief names (and does not claim) is read one level deep: its data/code paths
      (bsn rs py csv meta toml input json) missing from the ref, unless the brief claims them "(new)"
  P3  a test named as `test NAME ...` or `fn NAME` (in the brief or such a doc) found nowhere on the ref
      (git grep -w), unless the brief claims a new .rs or test file
  P4  a --flag in Requirements or the Done check (commands of broadsword, cargo and git excepted) found
      nowhere on the ref, unless its sentence says new/add/introduce/accept
  P5  a task id after "after", "needs", "requires", "depends on" or "blocked by" that has no line with
      status `merged` in the queue list; with no --queue-list at all it fails closed
  P6  a brief that claims a records file (under docs/ or evidence/, or PROGRESS.md, LAB_LOG.md, RETRO.md)
      must contain the line "Every number and claim is quoted from a file or command output."

Threat model: this lint is ADVISORY. Its inputs are our own agents' briefs, not an adversary's.
It catches honest mistakes and drift; making it bypass-proof is NOT a goal, and a deliberately
hand-crafted brief that defeats it is a known limit, not a defect.

A brief with no Claims line or no Done check section fails (fail closed).
Exit codes: 0 every brief passes, 1 some rule failed, 2 usage error or unreadable file.
"""
import argparse
import importlib.util
import csv
import io
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import tomllib

_bspec = importlib.util.spec_from_file_location("brief_preflight", pathlib.Path(__file__).with_name("brief_preflight.py"))
_brief = importlib.util.module_from_spec(_bspec)
_bspec.loader.exec_module(_brief)

COMMANDS = {"broadsword", "python", "python3", "cargo", "git", "pytest", "npm", "bash", "sh",
            "powershell", "pwsh"}
# Names the lint reads. A section starts at a heading line ("## X"), a bold line ("**X:**",
# "**X**") or, for these key names only, a plain or bullet line ("Claims: ...", "- Done check: ...").
# Only a heading, a bold line or a key-name line ends a section: "- Order: lint first" does not.
KEY_NAMES = {"requirements": "requirements", "requirement": "requirements", "claim": "claims",
             "claims": "claims", "done check": "done check"}
KEY_RE = re.compile(r"^(?:[-*]\s+)?([A-Za-z][A-Za-z -]*?)\s*:\s*(.*)$")
HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$")
BOLD_RE = re.compile(r"^\*\*\s*([^*]+?)\s*:?\s*\*\*\s*:?\s*(.*)$")
ITEM_RE = re.compile(r"^\s*(?:\d+[.)]|[-*])\s")
TICKS_RE = re.compile(r"`([^`]+)`")
PATH_RE = re.compile(r"^(?:[\w.-]+[/\\])+[\w.-]*$|^[\w-][\w.-]*\.[A-Za-z][A-Za-z0-9]{1,5}$")


class LintError(Exception):
    pass


def norm(name):
    return re.sub(r"[\s-]+", " ", name.replace("*", "").strip().rstrip(":").strip()).lower()


def section_of(line):
    """(name, rest) when the line opens a section, else None. Indented lines never do."""
    if line.startswith(" ") or line.startswith("\t") or not line.strip():
        return None
    m = HEADING_RE.match(line)
    if m:
        text = m.group(1)
        name, _, rest = text.partition(":")
        return norm(name), rest.strip()
    m = BOLD_RE.match(line.rstrip())
    if m:
        return norm(m.group(1)), m.group(2).strip()
    m = KEY_RE.match(line.replace("**", ""))
    if m and norm(m.group(1)) in KEY_NAMES:
        return norm(m.group(1)), m.group(2).strip()
    return None


def split_sections(lines):
    """List of (name, start, end_exclusive) for each section; line indexes into `lines`."""
    starts = []
    for i, ln in enumerate(lines):
        s = section_of(ln)
        if s:
            starts.append((KEY_NAMES.get(s[0], s[0]), i))
    out = []
    for k, (name, i) in enumerate(starts):
        end = starts[k + 1][1] if k + 1 < len(starts) else len(lines)
        out.append((name, i, end))
    return out


def claim_paths(text):
    """Distinct path-like tokens in `text` (backticks or not), each path of a span on its own."""
    paths = set()
    for tok in re.split(r"[\s,;()\[\]`'\"]+", text):
        tok = re.sub(r"[/\\]{2,}", "/", tok.strip().rstrip(".:"))
        if tok and PATH_RE.match(tok):
            paths.add(tok.replace("\\", "/"))
    # A bare src/tests is a claim only as a whole backticked span or as the first word of a
    # comma/semicolon/line item; elsewhere ("plus the tests") it is prose.
    bare = {"src", "tests"}
    for span in re.findall(r"`([^`]*)`", text):
        if span.strip() in bare:
            paths.add(span.strip())
    for item in re.split(r"[,;\n]", text):
        item = re.sub(r"^[\s*_>#-]*(?:claims?\s*:[\s*_]*)?", "", item, flags=re.I)
        words = item.split()
        if words and words[0].strip("`.:") in bare:
            paths.add(words[0].strip("`.:"))
    return paths


def is_command(span):
    words = span.strip().split()
    if not words:
        return False
    first = re.split(r"[\\/]", words[0])[-1].lower()
    if first.endswith(".exe"):
        first = first[:-4]
    return first in COMMANDS


def lint(text, max_lines, max_bullets, max_files, max_done_lines):
    """Return a list of (rule, ok, message) for the four rules."""
    lines = text.splitlines()
    secs = split_sections(lines)
    results = []

    done = [s for s in secs if s[0] == "done check"]
    done_n = sum(1 for _, a, b in done for ln in lines[a:b] if ln.strip())
    total = sum(1 for ln in lines if ln.strip())
    n = total - min(done_n, max_done_lines)
    msg = f"{n} non-blank lines (max {max_lines}); done check {done_n} lines, first {max_done_lines} excluded"
    results.append(("lines", n <= max_lines, msg))

    # Bullets in every section except Done check and Claims count (an unlisted section such as
    # "Also" or "Notes" cannot hold bullets the limit never sees). A Requirements heading line that
    # carries text counts as one bullet.
    reqs = [s for s in secs if s[0] == "requirements"]
    if not reqs:
        results.append(("bullets", False, "no Requirements section found (accepted forms: "
                        "'Requirements:', '## Requirements', '**Requirements**')"))
    else:
        bullets = 0
        first = secs[0][1] if secs else len(lines)
        for ln in lines[:first]:
            if ITEM_RE.match(ln) and not ln.startswith((" ", "	")):
                bullets += 1
        for name, a, b in secs:
            if name == "done check":
                continue
            if name == "requirements" and section_of(lines[a])[1]:
                bullets += 1
            for ln in lines[a + 1:b]:
                if ITEM_RE.match(ln) and not ln.startswith((" ", "	")):
                    # In Claims a bullet that names a path is a claimed file, not a requirement.
                    if name == "claims" and claim_paths(ln):
                        continue
                    bullets += 1
        results.append(("bullets", bullets <= max_bullets,
                        f"{bullets} requirement bullets (max {max_bullets}; all sections but "
                        "Claims and Done check count)"))

    claims = [s for s in secs if s[0] == "claims"]
    if not claims:
        results.append(("files", False, "no Claims line found"))
    else:
        _, a, b = claims[0]
        rest = section_of(lines[a])[1]
        if rest:
            block = [rest] + [ln for ln in lines[a + 1:b] if ln.startswith((" ", "\t")) and ln.strip()]
        else:
            block = [ln for ln in lines[a + 1:b] if ln.strip()]
        joined = "\n".join(block)
        # Paths on any line outside the Done check count, so a bold line after Claims hides none.
        in_done = {i for _, x, y in done for i in range(x, y)}
        files = claim_paths(joined) | claim_paths(chr(10).join(
            ln for i, ln in enumerate(lines) if i not in in_done))
        prose = " ".join(t for t in re.split(r"[\s,;()\[\]`'\"]+", joined)
                         if t.strip().rstrip(".:").replace("\\", "/") not in files).lower()
        has_reason = "reason" in prose or "because" in prose
        ok = len(files) <= max_files or has_reason
        msg = f"{len(files)} claimed files (max {max_files} unless a reason is stated)"
        if len(files) > max_files:
            msg += "; reason stated" if has_reason else "; no reason stated"
        results.append(("files", ok, msg))

    if not done:
        results.append(("donecheck", False, "no Done check section found"))
    elif len(done) > 1:
        results.append(("donecheck", False, "more than one Done check section"))
    else:
        _, a, b = done[0]
        head = section_of(lines[a])[1]
        items = []
        if head.strip():
            items.append(head)
        for ln in lines[a + 1:b]:
            if not ln.strip():
                continue
            if ITEM_RE.match(ln) and not ln.startswith((" ", "\t")):
                items.append(ln)
            elif items:
                items[-1] += " " + ln.strip()
        bad = [it for it in items if not any(is_command(s) for s in TICKS_RE.findall(it))]
        if not items:
            results.append(("donecheck", False, "Done check has no items"))
        elif bad:
            results.append(("donecheck", False,
                            f"{len(bad)} of {len(items)} done-check items hold no command: "
                            + "; ".join(b_[:60] for b_ in bad)))
        else:
            results.append(("donecheck", True, f"{len(items)} done-check items, all commands"))
    return results


BARE_EXTS = {"rs", "toml", "py"}
# A missing claim is a FAIL for code and config paths; docs, data and output folders only WARN
# (they are often read, or written outside the task: scratch, evidence, state).
CODE_PATH_RE = re.compile(r"^(?:(?:src|tests|examples|scripts|crates|templates)/.*|[^/]*|.*\.(?:rs|toml|py))$")
PATH_EXT_RE =re.compile(r"(?:/|\.[A-Za-z0-9]{1,6})$")
OTHER_TASK_RE = re.compile(r"\bn\d+-\d+[a-z]?\s+(?:copies|updates|edits|creates|writes|owns)\b")
OTHER_REPO_RE = re.compile(r"Broadsword's\s+`?[^\s`]+`?")
FLAG_RE = re.compile(r"(?<![\w-])--[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
NEW_WORD_RE = re.compile(r"\b(?:new|add|adds|adding|added|introduce|introduces|accept|accepts)\b", re.I)
NEGATED_RE = re.compile(r"\b(?:no|not|never|without)\b|n't\b", re.I)
CONFIG_KEY_RE = re.compile(r"\bnew\s+required\s+(?:config(?:uration)?\s+)?(?:setting|key)s?\b", re.I)
SYMBOL_RE = re.compile(r"^[A-Za-z_]\w*(?:::\w+)*(?:\(\))?$")
SENT_RE = re.compile(r"(?<=[.!?])\s+|;\s+|\n")
TOOLS_RS = "crates/broadsword/src/tools.rs"
CONFIG_NEEDS = ("config.rs", "broadsword.toml", "tests/support/mod.rs")


def section_text(lines, secs, names):
    """Text of every section whose name is in `names` (the heading line's own text included)."""
    out = []
    for name, a, b in secs:
        if name in names:
            out.append(section_of(lines[a])[1])
            out.extend(lines[a + 1:b])
    return "\n".join(out)


def claim_blocks(lines, secs):
    """Raw text of every Claims block: the Claims section, plus each inline 'Claims: ...' line."""
    blocks = []
    for name, a, b in secs:
        if name == "claims":
            rest = section_of(lines[a])[1]
            if rest:
                block = [rest] + [ln for ln in lines[a + 1:b] if ln.startswith((" ", "	")) and ln.strip()]
            else:
                block = [ln for ln in lines[a + 1:b] if ln.strip()]
            blocks.append("\n".join(block))
    for ln in lines:
        m = re.search(r"Claims?:\s*(.*)", ln)
        if m:
            blocks.append(re.split(r"\.\s+[A-Z]", m.group(1))[0])
    return blocks


def claimed_paths(lines, secs):
    """Paths in the Claims section, plus those of an inline 'Claims: ...' on any line."""
    found = set()
    for block in claim_blocks(lines, secs):
        found |= claim_paths(block)
    return found


# Hot shared files (task t-20261122-050730: one task holding these blocked 31 to 42 of 42 open
# tasks). Value: True when a claim with a #key suffix is NOT hot, False when the file is hot even then.
HOT = {
    "crates/broadsword/src/queue.rs": False,
    "crates/broadsword/tests/queue.rs": False,
    "broadsword.toml": True,
    "crates/broadsword/src/config.rs": True,
    "crates/broadsword/tests/support/mod.rs": True,
}
HOT_REASON_RE = re.compile(r"^\s*(?:[-*]\s+)?Hot file:\s*(.*\S)\s*$")
HOT_REASON_MIN = 20


def report_hot(root):
    """Read the report's flagged paths; absence is advisory, never a lint failure."""
    try:
        with open(pathlib.Path(root) / "state" / "hotspots.tsv", encoding="utf-8", newline="") as f:
            return {row["path"].replace("\\", "/") for row in csv.DictReader(f, delimiter="\t")
                    if row.get("flag") in {"split", "hot"} and row.get("path")}
    except (OSError, UnicodeError, KeyError, csv.Error):
        print("hotspots: no report")
        return set()


def hot_claims(lines, secs, reported=()):
    """Hot files claimed as a whole file, sorted."""
    hot = set()
    for block in claim_blocks(lines, secs):
        for tok in re.split(r"[\s,;()\[\]`'\"]+", block):
            tok = tok.strip().rstrip(".:").replace("\\", "/")
            base, sep, _ = tok.partition("#")
            if (base in HOT and not (sep and HOT[base])) or (
                    base not in HOT and base in reported):
                hot.add(base)
    return sorted(hot)


def covers(claims, tok):
    t = tok.rstrip("/")
    for c in claims:
        c2 = c.rstrip("/")
        # Equal, or under a claimed folder, or (a bare file name only) the name of a claimed file.
        # A folder named in a brief is never covered by a file inside it, and a path with a folder
        # is never covered by a different path that merely ends the same way.
        if c2 == t or t.startswith(c2 + "/") or ("/" not in t and c2.endswith("/" + t)):
            return True
    return False


def named_paths(text):
    """Repo paths named in `text`, skipping other-task clauses and other repos' paths."""
    out = []
    for sent in SENT_RE.split(text):
        sent = OTHER_REPO_RE.sub("", sent)
        m = OTHER_TASK_RE.search(sent)
        if m:
            before = sent[:m.start()]
            close = sent.find(")", m.start())
            if before.rfind("(") > before.rfind(")") and close != -1:
                # The marker sits inside parentheses: skip only up to the closing one.
                sent = before + sent[close + 1:]
            else:
                sent = before
        for p in sorted(claim_paths(sent)):
            # A bare name (no folder) counts only for source and config files: "AGENTS.md" and
            # "queue.lock" in prose are references, not edits.
            bare_ok = "/" in p or p.rsplit(".", 1)[-1] in BARE_EXTS
            if PATH_EXT_RE.search(p) and bare_ok and "<" not in p and p not in out:
                out.append(p)
    return out


def claim_gaps(text, root=None, reported=None, *, min_hard_cases=None, big_file_lines=None,
               min_pasted_lines=None):
    """Return [(rule, level, message)] for R1-R11; level is FAIL or WARN. Empty when clean."""
    for name, value in (("min_hard_cases", min_hard_cases), ("big_file_lines", big_file_lines),
                        ("min_pasted_lines", min_pasted_lines)):
        if value is not None and (type(value) is not int or value < 1):
            raise ValueError(f"{name} must be a positive integer")
    lines = text.splitlines()
    secs = split_sections(lines)
    claims = claimed_paths(lines, secs)
    req = section_text(lines, secs, {"requirements"})
    dn = section_text(lines, secs, {"done check"})
    done_text = dn
    res = []

    # A command in the Done check reads and runs paths; it does not edit them.
    dn = TICKS_RE.sub(lambda m: "" if is_command(m.group(1)) else m.group(0), dn)
    miss = [p for p in named_paths(req + "\n" + dn) if not covers(claims, p)]
    code = [p for p in miss if CODE_PATH_RE.match(p)]
    if code:
        res.append(("R1", "FAIL", "named in Requirements or Done check but not claimed: " + ", ".join(code)))
    other_miss = [p for p in miss if p not in code]
    if other_miss:
        res.append(("R1", "WARN", "docs, data or output paths named but not claimed (read-only, or a gap?): "
                    + ", ".join(other_miss)))

    other = "\n".join(section_text(lines, secs, {n}) for n in {s[0] for s in secs}
                      - {"requirements", "done check", "claims"})
    miss = []
    for sent in SENT_RE.split(other):
        m = re.search(r"\bclaim\s+(.*)", sent, re.I)
        if m:
            for p in named_paths(m.group(1)):
                if not covers(claims, p) and p not in miss:
                    miss.append(p)
    if miss:
        res.append(("R1c", "FAIL", "told to claim in a note but not in Claims: " + ", ".join(miss)))

    if re.search(r"\b(?:bench(?:mark)?|speedup|demo)\s+example\b|\bexample\s+(?:binary|program)\b", req, re.I) \
            and not any(c.startswith("examples/") or "/examples/" in c for c in claims):
        res.append(("R1b", "WARN", "Requirements name an example but nothing under examples/ is claimed"))

    names = set(re.findall(r"\bpub\s+mod\s+(\w+)\s*;", req))
    for sent in SENT_RE.split(req):
        if re.search(r"\bsubmodules?\b", sent, re.I) and not NEGATED_RE.search(sent):
            names |= {t for t in TICKS_RE.findall(sent) if re.fullmatch(r"\w+", t)}
    miss = sorted(n for n in names
                  if not any(re.search(rf"(?:^|/){re.escape(n)}(?:/mod)?\.\w+$", c) for c in claims))
    if miss:
        res.append(("R2", "FAIL", "module declared but no claimed stub file (X.rs or X/mod.rs): "
                    + ", ".join(miss)))

    if any(c.startswith("crates/broadsword/") for c in claims) and not covers(claims, TOOLS_RS):
        flags = []
        word_new = set()
        for sent in SENT_RE.split(req):
            for f in FLAG_RE.findall(sent):
                if f not in flags:
                    flags.append(f)
                if NEW_WORD_RE.search(sent) and not NEGATED_RE.search(sent):
                    word_new.add(f)
        parser = None
        if root and flags:
            try:
                with open(os.path.join(root, TOOLS_RS), encoding="utf-8") as fh:
                    parser = fh.read()
            except (OSError, UnicodeDecodeError) as e:
                res.append(("R3", "WARN", f"could not read {TOOLS_RS} under --root to tell new flags from "
                            f"existing ones, judging by wording only: {e}"))
        if parser is not None:
            # With the parser source at hand, "new" means "not in it today", whatever the wording.
            fresh = [f for f in flags if not re.search(rf"(?<![\w-]){re.escape(f)}(?![\w-])", parser)]
        else:
            fresh = sorted(word_new)
        old = [f for f in flags if f not in fresh]
        if fresh:
            how = "absent from the current parser" if parser is not None else "worded as new"
            res.append(("R3", "FAIL", f"new flag(s) {', '.join(sorted(fresh))} ({how}) but {TOOLS_RS} "
                        "(the parser) is not claimed"))
        if old:
            res.append(("R3", "WARN", f"flag(s) {', '.join(sorted(old))} named in Requirements; "
                        f"{TOOLS_RS} (the parser) is not claimed: does a parser or call site there change?"))

    if reported is None:
        reported = report_hot(root) if root else set()
    hot = hot_claims(lines, secs, reported)
    reason = any((m := HOT_REASON_RE.match(ln)) and len(m.group(1)) >= HOT_REASON_MIN for ln in lines)
    split_first = any(re.fullmatch(r"\s*(?:[-*]\s+)?Split first:\s+t-\d{8}-\d{6}\s*", ln)
                      for ln in lines)
    # The original HOT entries retain their existing reason and key-claim rules.
    blocked = [path for path in hot if not reason and (path in HOT or not split_first)]
    if blocked:
        res.append(("R6", "FAIL", "whole-file claim on hot shared file(s) " + ", ".join(blocked)
                    + ": claim a #key, split the brief, or add a 'Hot file:' line with a reason "
                    + f"of at least {HOT_REASON_MIN} characters; report entries also accept Split first: <task id>"))

    for path in sorted(claims):
        if re.fullmatch(r"(?:crates/[^/]+/)?(?:src|tests)/*", path):
            res.append(("R7", "FAIL", f"folder claim {path} covers a whole src/ or tests/ folder; claim the files"))

    if root:
        res.extend(size_warnings(claim_blocks(lines, secs), root))

    if CONFIG_KEY_RE.search(req):
        miss = [n for n in CONFIG_NEEDS if not any(c == n or c.endswith("/" + n) for c in claims)]
        if miss:
            res.append(("R4", "FAIL", "a new required config key needs these claimed too: " + ", ".join(miss)))

    if root:
        syms = []
        for t in TICKS_RE.findall(req + "\n" + dn):
            t = t.strip()
            if SYMBOL_RE.match(t) and ("_" in t or "::" in t or t.endswith("()")) and not is_command(t):
                s = t[:-2] if t.endswith("()") else t
                s = s.split("::")[-1]
                if s not in syms:
                    syms.append(s)
        for s in syms:
            try:
                r = subprocess.run(["git", "-C", root, "grep", "-n", "-w", "-F", "--", s],
                                   capture_output=True, text=True, encoding="utf-8")
            except OSError as e:
                res.append(("R5", "WARN", f"git grep for `{s}` could not run: {e}"))
                continue
            if r.returncode > 1:
                res.append(("R5", "WARN", f"git grep for `{s}` failed: {r.stderr.strip()[:80]}"))
                continue
            hits = {}
            for ln in r.stdout.splitlines():
                m = re.match(r"(.+?):(\d+):", ln)
                if m and not covers(claims, m.group(1)):
                    hits.setdefault(m.group(1), m.group(2))
            if hits:
                res.append(("R5", "WARN", f"`{s}` is defined or used in unclaimed: "
                            + ", ".join(f"{f}:{n}" for f, n in hits.items())))
    board = board_fields(lines)
    if min_hard_cases is not None and any(
            re.match(r"high\b", v, re.I) for v in board.get("risk", [])):
        hard = section_text(lines, secs, {"hard cases"})
        items = []
        for ln in hard.splitlines():
            if ITEM_RE.match(ln):
                items.append(ln)
            elif items and ln.strip():
                items[-1] += " " + ln.strip()
        untied = []
        for i, item in enumerate(items, 1):
            names = [s for s in TICKS_RE.findall(item)
                     if re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+", s)]
            if not any(re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", done_text)
                       for n in names):
                untied.extend(names or [f"item {i} (no test name)"])
        if len(items) < min_hard_cases or untied:
            res.append(("R9", "FAIL", f"hard cases: need >= {min_hard_cases} items each naming "
                        f"a test from the Done check (found {len(items)}, "
                        f"untied: {', '.join(untied) or 'none'})"))
    if big_file_lines is not None and root is not None:
        res.extend(big_claim_gaps(lines, secs, root, big_file_lines))
    if min_pasted_lines is not None and any(
            "gpt" in v.lower() for v in board.get("model", [])):
        outside = re.search(r"(?<![\w./\\])\.\.[/\\]\S+", text) or any(
            any(marker in p for marker in ("STAGE7", "PROTOCOL", "protocol.md"))
            for span in TICKS_RE.findall(text) for p in claim_paths(span))
        pasted = max((sum(bool(ln.strip()) for ln in lines[a + 1:b])
                      for name, a, b in secs if name in {"pasted", "pasted protocol"}), default=0)
        if outside and pasted < min_pasted_lines:
            res.append(("R11", "FAIL", f"pasted protocol: GPT brief names an outside-repo path; "
                        f"need >= {min_pasted_lines} non-empty Pasted lines (found {pasted})"))
    return res


def board_fields(lines):
    """Read Board/Board block fields without treating its Claims bullet as a new block."""
    fields = {}
    active = False
    for ln in lines:
        sec = section_of(ln)
        if sec and sec[0] in {"board", "board block"}:
            active = True
            continue
        field = KEY_RE.match(ln.replace("**", ""))
        if sec and not ITEM_RE.match(ln) and (
                HEADING_RE.match(ln) or sec[0] not in {"claims", "risk", "model", "title", "project"}):
            active = False
        if active and field:
            fields.setdefault(norm(field.group(1)), []).append(field.group(2).strip())
    return fields


def big_claim_gaps(lines, secs, root, limit):
    """R10: require local wiring or a local new file; count literal newlines in existing files."""
    blocks = claim_blocks(lines, secs)
    items = []
    for block in blocks:
        current = ""
        for ln in block.splitlines():
            if ITEM_RE.match(ln) or not ln.startswith((" ", "\t")):
                if current:
                    items.append(current)
                current = ln
            else:
                current += " " + ln.strip()
        if current:
            items.append(current)
    paths = {}
    new = set()
    new_files = set()
    for item in items:
        named = claim_paths(item)
        named |= {s.replace("\\", "/") for s in TICKS_RE.findall(item)
                  if re.fullmatch(r"[\w./\\:#-]+", s)}
        # claim_paths intentionally ignores drive letters and absolute POSIX paths for R1-R8.
        named |= {t.replace("\\", "/") for t in re.split(r"[\s,;()\[\]`'\"]+", item)
                  if t and (pathlib.PureWindowsPath(t).drive or t.startswith("/"))}
        for path in named:
            paths[path] = paths.get(path, False) or bool(re.search(r"\bwiring\b", item, re.I))
            # Exact markers only (r4, opus finding at q-20261124-120557): "(new)" or "(new folder)", right after the
            # path, and the path must start at a boundary so `a.py` is not matched inside `x/a.py/`. A descriptive
            # note such as "(new parser fn)" is not a marker.
            marker = re.search(r"(?:^|[\s,;(\[`'\"])" + re.escape(path) + r"[`'\"]*\s*\((new|new folder)\)",
                               item.replace("\\", "/"), re.I)
            if marker:
                new.add(path)
                if not path.endswith("/") and marker.group(1).lower() != "new folder":
                    new_files.add(path)
    res = []
    try:
        base = pathlib.Path(root).resolve()
    except (OSError, ValueError, RuntimeError) as e:
        return [("R10", "WARN", f"cannot resolve root: {e}")]
    new_targets = set()
    for path in sorted(new_files):
        try:
            target = (base / path).resolve()
            win = pathlib.PureWindowsPath(path)
            if (win.drive and os.name != "nt") or not target.is_relative_to(base):
                res.append(("R10", "WARN", f"claimed path outside root: {path}"))
                continue
            new_targets.add(target)
        except (OSError, ValueError, RuntimeError) as e:
            res.append(("R10", "WARN", f"cannot resolve new claim {path}: {e}"))
    for path, wiring in sorted(paths.items()):
        if path in new:
            continue
        try:
            win = pathlib.PureWindowsPath(path)
            target = (base / path).resolve()
            if (win.drive and os.name != "nt") or not target.is_relative_to(base):
                res.append(("R10", "WARN", f"cannot count claimed path outside root: {path}"))
                continue
            try:
                target.stat()
            except FileNotFoundError:
                continue
            if not target.is_file():
                continue
            with target.open("rb") as f:
                count = sum(chunk.count(b"\n")
                            for chunk in iter(lambda: f.read(io.DEFAULT_BUFFER_SIZE), b""))
        except (OSError, ValueError, RuntimeError) as e:
            res.append(("R10", "WARN", f"cannot count {path}: {e}"))
            continue
        if count > limit and not wiring and not new_targets:
            res.append(("R10", "FAIL", f"{path} has {count} lines (over {limit}); "
                        "claim wiring only or a (new) file for the new module"))
    return res


def size_warnings(blocks, root):
    """Count claimed files by streaming; never read a path outside the supplied root."""
    base = pathlib.Path(root).resolve()
    try:
        with open(base / "broadsword.toml", "rb") as f:
            limit = tomllib.load(f)["hotspot_lines"]
        if type(limit) is not int or limit < 1:
            raise ValueError("hotspot_lines must be a positive integer")
    except (OSError, ValueError, KeyError) as e:
        return [("R8", "WARN", f"cannot read hotspot_lines: {e}")]
    paths = claim_paths("\n".join(blocks))
    # Key claims still name files for the size advisory.
    paths |= {tok.split("#", 1)[0].replace("\\", "/")
              for block in blocks for tok in re.split(r"[\s,;()\[\]`'\"]+", block)
              if "#" in tok and PATH_RE.fullmatch(tok.split("#", 1)[0])}
    warnings = []
    for path in sorted(paths):
        target = (base / path).resolve()
        if not target.is_relative_to(base):
            warnings.append(("R8", "WARN", f"cannot count claimed path outside root: {path}"))
            continue
        if not target.is_file():
            continue
        try:
            with target.open("rb") as f:
                count = sum(1 for _ in f)
        except OSError as e:
            warnings.append(("R8", "WARN", f"cannot count {path}: {e}"))
            continue
        if count > limit:
            warnings.append(("R8", "WARN", f"warning: {path} has {count} lines; "
                             "put new code in a new module (PLAN.md R4)"))
    return warnings


PF_SKIP_RE = re.compile(r"^(?:scratch|state|build|worktrees|projects)/")
PF_SKIP_SENT_RE = re.compile(r"\bseparate task\b|\bafter this one\b", re.I)
DOC_EXTS = {"bsn", "rs", "py", "csv", "meta", "toml", "input", "json"}
TEST_NAME_RE = re.compile(r"\btest\s+([A-Za-z_][A-Za-z0-9_]{3,})\s+\.\.\.|`fn\s+([A-Za-z_]\w{3,})`")
PREREQ_RE = re.compile(r"\b(?:after|needs?|requires?|depends\s+on|blocked\s+by)\s+"
                       r"((?:t-\d{8}-\d{6}(?:-\d+)?(?:\s*(?:,|and)\s*)?)+)", re.I)
TASK_ID_RE = re.compile(r"t-\d{8}-\d{6}(?:-\d+)?")
PF_CMD_FLAGLESS = {"broadsword", "cargo", "git"}
RECORDS_DIRS = ("docs/", "evidence/")
RECORDS_FILES = {"PROGRESS.md", "LAB_LOG.md", "RETRO.md"}
RECORDS_LINE = "Every number and claim is quoted from a file or command output."


def _git(root, args):
    r = subprocess.run(["git", "-C", root] + args, capture_output=True, text=True, encoding="utf-8")
    return r


def new_claim_paths(lines, secs):
    """Claimed paths the Claims text marks new: `p (new)`, `p (new folder)`, `p (new, reason)`."""
    out = set()
    texts = []
    for name, a, b in secs:
        if name == "claims":
            texts.append(section_of(lines[a])[1])
            texts.extend(lines[a + 1:b])
    for ln in lines:
        m = re.search(r"\bClaims?:\s*(.*)", ln)
        if m:
            texts.append(m.group(1))
    text = "\n".join(texts).replace("\\", "/")
    for p in claim_paths(text):
        if re.search(re.escape(p) + r"[`'\"]*\s*\((?:[^)]*\b)?new\b", text):
            out.add(p)
    return out


def preflight(text, root, ref, queue_text):
    """Plan preflight: [(rule, 'FAIL', message)] for inputs a brief names that are not on `ref` of the
    repo at `root` and not claimed as new, and for prerequisite tasks not merged. Empty when clean.
      P0 the tree of `ref` cannot be read          P3 a named test missing   P5 a prerequisite not merged
      P1 a path named in the brief missing         P4 a named flag missing
      P2 a path or test named by a doc the brief names (read one level deep) missing"""
    r = _git(root, ["ls-tree", "-r", "--name-only", ref])
    if r.returncode != 0:
        return [("P0", "FAIL", f"cannot read the tree of {ref} under --root: {r.stderr.strip()[:120]}")]
    tree = set(r.stdout.splitlines())
    prefix = os.path.basename(os.path.abspath(root)).lower()

    def on_main(p):
        if p in tree or any(f.startswith(p.rstrip("/") + "/") for f in tree):
            return True
        return "/" not in p and any(f.endswith("/" + p) for f in tree)

    def trim(p):
        q = re.sub(rf"^projects/{re.escape(prefix)}/", "", p, flags=re.I)
        return None if (PF_SKIP_RE.match(q) or "<" in q or "*" in q) else q

    def grep(term):
        # Docs are excluded: a doc that names a test or flag does not prove it exists.
        g = _git(root, ["grep", "-q", "-w", "-F", "-e", term, ref, "--", ":!*.md"])
        return g.returncode == 0

    lines = text.splitlines()
    secs = split_sections(lines)
    claims = claimed_paths(lines, secs)
    newc = new_claim_paths(lines, secs)
    fresh = lambda p: covers(newc, p)
    res = []

    body = "\n".join(s for s in SENT_RE.split(text) if not PF_SKIP_SENT_RE.search(s))
    miss = []
    for p in named_paths(body):
        q = trim(p)
        if q and not on_main(q) and not fresh(q) and q not in miss:
            miss.append(q)
    if miss:
        res.append(("P1", "FAIL", "named in the brief, not on " + ref + " and not claimed as new: " + ", ".join(miss)))

    # Docs the brief names (and that exist on ref) are read one level deep: what they say to run needs
    # its inputs too. Only the brief's own "(new)" claims excuse a missing file, not the doc's wording.
    dmiss, tmiss, seen = [], [], set()
    for p in named_paths(body):
        q = trim(p)
        if not (q and q.endswith(".md") and q in tree) or covers(claims, q):
            continue
        d = _git(root, ["show", f"{ref}:{q}"])
        if d.returncode != 0:
            continue
        dtext = d.stdout
        for tok in re.split(r"[\s,;()\[\]`'\"]+", dtext):
            tok = tok.strip().rstrip(".:")
            # A token with a backslash is a regex or an escape in a command, not a path.
            if not tok or "\\" in tok or not claim_paths(tok) or tok.rsplit(".", 1)[-1] not in DOC_EXTS:
                continue
            t = trim(tok)
            if t and not on_main(t) and not fresh(t) and t not in seen:
                seen.add(t)
                dmiss.append(f"{t} (named by {q})")
        for m in TEST_NAME_RE.finditer(dtext):
            n = m.group(1) or m.group(2)
            if not grep(n) and n not in tmiss:
                tmiss.append(f"{n} (named by {q})")
    if dmiss:
        res.append(("P2", "FAIL", "named by a doc the brief reads, not on " + ref + ": " + ", ".join(dmiss)))

    new_test_file = any(re.search(r"(?:^|/)tests?/.*\.\w+$|(?:^|/)test_\w+\.\w+$|\.rs$", c) for c in newc)
    tm = [m.group(1) or m.group(2) for m in TEST_NAME_RE.finditer(body)]
    # The one place P3 is decided: brief-named and doc-named tests get the same new-test-file excuse.
    tests = [] if new_test_file else [n for n in dict.fromkeys(tm) if not grep(n)] + tmiss
    if tests:
        res.append(("P3", "FAIL", "test(s) named, not on " + ref + " and no new test file claimed: " + ", ".join(tests)))

    flags = []
    for sent in SENT_RE.split(TICKS_RE.sub(lambda m: "" if is_command(m.group(1)) and
                                           m.group(1).split()[0].split("/")[-1].split("\\")[-1].lower()
                                           .removesuffix(".exe") in PF_CMD_FLAGLESS else m.group(0),
                                           section_text(lines, secs, {"requirements", "done check"}))):
        if NEW_WORD_RE.search(sent) and not NEGATED_RE.search(sent):
            continue
        for f in FLAG_RE.findall(sent):
            if f not in flags and not grep(f):
                flags.append(f)
    if flags:
        res.append(("P4", "FAIL", "flag(s) named, not on " + ref + " and not described as new: " + ", ".join(flags)))

    ids = []
    for m in PREREQ_RE.finditer(text):
        ids += TASK_ID_RE.findall(m.group(1))
    ids = list(dict.fromkeys(ids))
    if ids:
        if queue_text is None:
            res.append(("P5", "FAIL", "prerequisite task(s) named but no --queue-list given to check them: "
                        + ", ".join(ids)))
        else:
            merged = {f[2] for f in (ln.split("\t") for ln in queue_text.splitlines())
                      if len(f) > 2 and f[1] == "merged"}
            bad = [i for i in ids if i not in merged]
            if bad:
                res.append(("P5", "FAIL", "prerequisite task(s) not merged in queue list: " + ", ".join(bad)))

    # The one place P6 is decided: a records claim needs the quoted-claims line in the brief.
    recs = sorted(c for c in claims if c.startswith(RECORDS_DIRS) or c.rsplit("/", 1)[-1] in RECORDS_FILES)
    if recs and not any(re.sub(r"^(?:[-*]|\d+[.)])\s+", "", ln.strip()) == RECORDS_LINE for ln in lines):
        res.append(("P6", "FAIL", "claims records file(s) " + ", ".join(recs)
                    + " but the brief lacks the line: " + RECORDS_LINE))
    return res


HEX40_RE = re.compile(r"^[0-9a-fA-F]{40}$")
HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
ISO8601_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$")
PLACEHOLDER_RE = re.compile(r"<[^>]+>|REPLACE_WITH_|\b(?:TBD|TODO|XXX)\b", re.I)
PERF_CLAIM_RE = re.compile(
    r"\b(?:perf(?:ormance)?|bench(?:mark)?|speedup|optimi[sz](?:e|ation)|nedo|solver|render|accuracy|throughput|latency|headroom|compar(?:e|ator))\b",
    re.I,
)
PERF_BRIEF_RE = re.compile(
    r"\b(?:speedup|faster|benchmark|perf(?:ormance)?|optimi[sz](?:e|ation)|throughput|latency|accuracy\s+gain|converge(?:nce)?)\b",
    re.I,
)
TAUTOLOGY_RE = re.compile(
    r"\b(?:tautolog\w*|mock[_\s-]*vs[_\s-]*mock|self[_\s-]*comparison|unwrap_or_default|skip[_\s-]*assert\w*|fake[_\s-]*pass|mock\s+test\s+only|always\s+pass)\b|assert!\(\s*true\s*\)",
    re.I,
)
V_NEG_TAUT_RE = re.compile(
    r"\b(?:no|not|never|without|zero|ban(?:ned)?|forbid(?:den)?|reject(?:ing)?|prohibit(?:ed)?|avoid(?:ing)?|eliminate)\b|n't\b",
    re.I,
)
SW_FALLBACK_GPU_RE = re.compile(
    r"(?:microsoft\s+basic\s+render\s+driver|\bllvmpipe\b|\bswiftshader\b|\bwarp\b|software[-_\s]emulation|software[-_\s]fallback|cpu[-_\s]fallback)",
    re.I,
)
HW_GPU_METRIC_RE = re.compile(r"^(?:hardware_gpu_.*|gpu_hardware_.*|gpu_speedup)$", re.I)
COMPARATOR_VERDICT_RE = re.compile(r"^(?:PASS|FAIL|MIXED|LOSS|EQUAL)(?:_[A-Z0-9]+)*$")
MD_JSON_FENCE_RE = re.compile(r"```json\s*\n(.*?)\n```", re.DOTALL | re.IGNORECASE)
EVIDENCE_REF_RE = re.compile(
    r"\b(?:broadsword-evidence-v1|raw\s+evidence|sha-?256|verify-evidence|ignored\s*==\s*0|zero[- ]skip)\b",
    re.I,
)
NEG_PROBE_RE = re.compile(
    r"\b(?:negative|adversarial|fail[- ]closed|reject|refuse|malformed|invalid|unauthorized|non-finite|nan|inf|mutation|fault[- ]injection)\b",
    re.I,
)
COMPARATOR_RE = re.compile(
    r"\b(?:comparator|baseline|l-?bfgs|ncg|pcg|amg|chebyshev|rapier3d|faer|mitsuba|blender|a/b)\b",
    re.I,
)
LOSING_CASE_RE = re.compile(
    r"\b(?:losing|failing\s+case|regression|worst[- ]case|headroom|cv\b|coefficient\s+of\s+variation)\b",
    re.I,
)
INDEP_REPRO_RE = re.compile(
    r"\b(?:independent|reproduc|distinct\s+reviewer|cross[- ]family|broadsword-evidence-v1|sha-?256)\b",
    re.I,
)


def _is_finite_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _is_nonneg_int(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _is_pos_int(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 1


def _has_placeholder(s):
    return not isinstance(s, str) or not s.strip() or bool(PLACEHOLDER_RE.search(s))


def _iter_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _iter_strings(v)
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            yield from _iter_strings(item)


def verify_evidence(data, require_comparators=False):
    """Validate `broadsword-evidence-v1` JSON object; returns [(rule, 'FAIL', msg)]."""
    res = []
    if not isinstance(data, dict):
        return [("E1", "FAIL", "evidence root must be a JSON object")]

    if data.get("schema_version") != "broadsword-evidence-v1":
        res.append(("E1", "FAIL", f"schema_version must be 'broadsword-evidence-v1', got {data.get('schema_version')!r}"))

    claim_id = data.get("claim_or_gate_id")
    if _has_placeholder(claim_id):
        res.append(("E1", "FAIL", "claim_or_gate_id is missing or contains placeholder text"))
        claim_id_str = ""
    else:
        claim_id_str = claim_id

    ts = data.get("timestamp_utc")
    if not isinstance(ts, str) or not ISO8601_RE.match(ts):
        res.append(("E1", "FAIL", f"timestamp_utc must be an ISO-8601 timestamp, got {ts!r}"))

    verdict = data.get("verdict")
    if verdict not in {"PASS", "PASS_WITH_CAVEATS", "FAIL"}:
        res.append(("E1", "FAIL", f"verdict must be PASS, PASS_WITH_CAVEATS, or FAIL; got {verdict!r}"))

    rev = data.get("revisions")
    if not isinstance(rev, dict):
        res.append(("E2", "FAIL", "revisions must be an object with broadsword_root, forge, and dirty_files"))
    else:
        for key in ("broadsword_root", "forge"):
            val = rev.get(key)
            if not isinstance(val, str) or not HEX40_RE.match(val):
                res.append(("E2", "FAIL", f"revisions.{key} must be a 40-hex commit SHA, got {val!r}"))
        dirty = rev.get("dirty_files")
        if not isinstance(dirty, list) or any(not isinstance(x, str) for x in dirty):
            res.append(("E2", "FAIL", "revisions.dirty_files must be a list of strings"))

    env = data.get("environment")
    sw_fallback = False
    sw_token_found = False
    gpu_val = None
    if not isinstance(env, dict):
        res.append(("E3", "FAIL", "environment must be an object"))
    else:
        for key in ("os", "cpu", "rustc_version", "python_version"):
            if _has_placeholder(env.get(key)):
                res.append(("E3", "FAIL", f"environment.{key} is missing or placeholder"))
        gpu_val = env.get("gpu")
        if gpu_val is not None and _has_placeholder(gpu_val):
            res.append(("E3", "FAIL", "environment.gpu must be null or a non-empty adapter string"))
        ram = env.get("ram_gb")
        if not _is_finite_num(ram) or ram <= 0:
            res.append(("E3", "FAIL", f"environment.ram_gb must be a positive finite number, got {ram!r}"))
        prof = env.get("cargo_profile")
        if prof not in {"dev", "release"}:
            res.append(("E3", "FAIL", f"environment.cargo_profile must be 'dev' or 'release', got {prof!r}"))
        if "is_software_fallback" in env:
            if not isinstance(env["is_software_fallback"], bool):
                res.append(("E3", "FAIL", "environment.is_software_fallback must be boolean"))
            else:
                sw_fallback = env["is_software_fallback"]
        for src in (env, data.get("hardware")):
            for s in _iter_strings(src):
                if SW_FALLBACK_GPU_RE.search(s):
                    sw_token_found = True
                    break
        if sw_token_found:
            if "is_software_fallback" not in env or env.get("is_software_fallback") is not True:
                res.append(("E3", "FAIL", f"software-emulation GPU/renderer detected ({gpu_val!r}); environment.is_software_fallback must be true"))
            sw_fallback = True

    cmd = data.get("command")
    if not isinstance(cmd, list) or not cmd or any(not isinstance(x, str) or not x.strip() for x in cmd):
        res.append(("E4", "FAIL", "command must be a non-empty argv list of non-empty strings"))
    else:
        joined_cmd = " ".join(cmd).strip().lower()
        if joined_cmd in {"true", "echo ok", "cmd /c echo ok", "powershell -c true"}:
            res.append(("E7", "FAIL", f"command {cmd!r} is a trivial no-op, not real verification"))

    reps = data.get("repetitions")
    if not _is_pos_int(reps):
        res.append(("E4", "FAIL", f"repetitions must be an integer >= 1, got {reps!r}"))

    counts = data.get("counts")
    if not isinstance(counts, dict):
        res.append(("E4", "FAIL", "counts must be an object with passed, failed, ignored, skipped"))
    else:
        missing_c = [k for k in ("passed", "failed", "ignored", "skipped") if not _is_nonneg_int(counts.get(k))]
        if missing_c:
            res.append(("E4", "FAIL", f"counts missing or invalid non-negative integer(s): {', '.join(missing_c)}"))
        else:
            if counts["failed"] > 0 and verdict != "FAIL":
                res.append(("E4", "FAIL", f"counts.failed={counts['failed']} > 0 requires verdict='FAIL', got {verdict!r}"))
            if (counts["ignored"] > 0 or counts["skipped"] > 0) and verdict == "PASS":
                res.append(("E4", "FAIL", "non-zero ignored/skipped counts cannot have verdict='PASS'"))

    metrics = data.get("metrics")
    if not isinstance(metrics, dict) or not metrics:
        res.append(("E5", "FAIL", "metrics must be a non-empty object containing raw measurements (e.g. wall_s)"))
        metrics_ok = {}
    else:
        metrics_ok = metrics
        if "wall_s" not in metrics or not _is_finite_num(metrics["wall_s"]) or metrics["wall_s"] < 0:
            res.append(("E5", "FAIL", f"metrics.wall_s must be a non-negative finite number, got {metrics.get('wall_s')!r}"))
        for k, v in metrics.items():
            if isinstance(v, str) and SW_FALLBACK_GPU_RE.search(v):
                sw_token_found = True
                if not isinstance(env, dict) or env.get("is_software_fallback") is not True:
                    res.append(("E3", "FAIL", f"metrics.{k} reports software emulation ({v!r}) without environment.is_software_fallback=true"))
                sw_fallback = True
            elif not _is_finite_num(v):
                res.append(("E5", "FAIL", f"metrics.{k} must be a finite number"))
        if "min_repetitions" in metrics and _is_pos_int(reps) and _is_pos_int(metrics["min_repetitions"]):
            if reps < metrics["min_repetitions"]:
                res.append(("E5", "FAIL", f"repetitions={reps} below metrics.min_repetitions={metrics['min_repetitions']}"))
        if _is_finite_num(metrics.get("cv_pct")) and _is_finite_num(metrics.get("max_cv_pct")):
            if metrics["cv_pct"] > metrics["max_cv_pct"]:
                res.append(("E5", "FAIL", f"metrics.cv_pct={metrics['cv_pct']} exceeds max_cv_pct={metrics['max_cv_pct']}"))
        if _is_finite_num(metrics.get("regression_pct")) and _is_finite_num(metrics.get("max_regression_pct")):
            if metrics["regression_pct"] > metrics["max_regression_pct"]:
                res.append(("E5", "FAIL", f"metrics.regression_pct={metrics['regression_pct']} exceeds max_regression_pct={metrics['max_regression_pct']}"))

    hashes = data.get("artifact_hashes_sha256")
    if not isinstance(hashes, dict):
        res.append(("E5", "FAIL", "artifact_hashes_sha256 must be an object mapping relative paths to 64-hex SHA-256"))
    else:
        if not hashes:
            res.append(("E5", "FAIL", "artifact_hashes_sha256 must not be empty"))
        for rel, digest in hashes.items():
            if not isinstance(rel, str) or not rel.strip() or rel.startswith(("/", "\\")) or ".." in re.split(r"[/\\]", rel) or (len(rel) >= 2 and rel[1] == ":"):
                res.append(("E5", "FAIL", f"artifact_hashes_sha256 key {rel!r} must be a safe relative path"))
            if not isinstance(digest, str) or not HEX64_RE.match(digest):
                res.append(("E5", "FAIL", f"artifact_hashes_sha256[{rel!r}] must be a 64-hex SHA-256 digest, got {digest!r}"))

    comps = data.get("comparator_results")
    is_perf_claim = require_comparators or bool(PERF_CLAIM_RE.search(claim_id_str)) or any(
        k in metrics_ok for k in ("speedup", "throughput", "iterations", "flops", "cv_pct", "regression_pct", "tier0_speedup", "size_reduction_pct")
    )
    if not isinstance(comps, list):
        res.append(("E6", "FAIL", "comparator_results must be a list"))
    else:
        if is_perf_claim and not comps:
            res.append(("E6", "FAIL", "performance/optimization/accuracy claim requires non-empty comparator_results"))
        for i, entry in enumerate(comps):
            if not isinstance(entry, dict):
                res.append(("E6", "FAIL", f"comparator_results[{i}] must be an object"))
                continue
            cname = entry.get("comparator")
            if _has_placeholder(cname):
                res.append(("E6", "FAIL", f"comparator_results[{i}].comparator is missing or placeholder"))
            elif claim_id_str and cname.strip().lower() == claim_id_str.strip().lower():
                res.append(("E7", "FAIL", f"comparator_results[{i}].comparator ({cname!r}) equals claim_or_gate_id (self-comparison)"))
            eq_basis = entry.get("equivalence_basis")
            has_eq = isinstance(eq_basis, str) and not _has_placeholder(eq_basis)
            has_matched = not _has_placeholder(entry.get("matched_work")) and not _has_placeholder(entry.get("matched_precision"))
            if not (has_eq or has_matched):
                res.append(("E6", "FAIL", f"comparator_results[{i}] must declare non-empty matched_work and matched_precision (or equivalence_basis)"))
            for mkey in ("baseline_metrics", "candidate_metrics"):
                mval = entry.get(mkey)
                if not isinstance(mval, dict) or not mval:
                    res.append(("E6", "FAIL", f"comparator_results[{i}].{mkey} must be a non-empty metrics object"))
                else:
                    for mk, mv in mval.items():
                        if not isinstance(mk, str) or not mk or not _is_finite_num(mv):
                            res.append(("E6", "FAIL", f"comparator_results[{i}].{mkey}[{mk!r}] must be a finite number"))
                    if (sw_fallback or sw_token_found) and any(HW_GPU_METRIC_RE.match(str(k)) for k in mval):
                        res.append(("E7", "FAIL", f"comparator_results[{i}].{mkey} cannot claim hardware GPU acceleration under software fallback"))
            cverdict = entry.get("verdict")
            if cverdict is None:
                cverdict = entry.get("status") or entry.get("outcome")
            if not isinstance(cverdict, str) or not COMPARATOR_VERDICT_RE.fullmatch(cverdict.strip()):
                res.append(("E6", "FAIL", f"comparator_results[{i}].verdict must be PASS/FAIL/MIXED/LOSS/EQUAL, got {cverdict!r}"))
            if "losing_cases" not in entry or not isinstance(entry["losing_cases"], list) or any(
                not isinstance(x, str) for x in entry["losing_cases"]
            ):
                res.append(("E6", "FAIL", f"comparator_results[{i}].losing_cases must be a list of strings (use [] if none)"))

    if isinstance(counts, dict) and _is_nonneg_int(counts.get("passed")) and counts["passed"] == 0 and verdict in {"PASS", "PASS_WITH_CAVEATS"}:
        is_bench_only = data.get("benchmark_only") is True and isinstance(comps, list) and len(comps) > 0
        if not is_bench_only:
            res.append(("E4", "FAIL", "counts.passed == 0 cannot pass unless benchmark_only=true with non-empty comparator_results"))

    # Anti-tautology & hardware-mislabeling checks
    if (sw_fallback or sw_token_found) and any(HW_GPU_METRIC_RE.match(str(k)) for k in metrics_ok):
        res.append(("E7", "FAIL", "software fallback environment cannot report hardware GPU acceleration metrics"))
    scan_blobs = [claim_id_str]
    if isinstance(cmd, list):
        scan_blobs.extend(str(x) for x in cmd)
    for key in ("notes", "summary", "assertion", "assertions"):
        if key in data:
            scan_blobs.append(json.dumps(data[key]))
    if isinstance(comps, list):
        scan_blobs.append(json.dumps(comps))
    for blob in scan_blobs:
        m = TAUTOLOGY_RE.search(blob)
        if m:
            res.append(("E7", "FAIL", f"tautological test/assertion marker detected: {m.group(0)!r}"))
            break

    return res


def verify_evidence_file(path, require_comparators=False):
    """Read JSON or Markdown report (`broadsword-evidence-v1` code blocks) and run verify_evidence."""
    try:
        with open(path, encoding="utf-8") as f:
            raw = f.read()
    except (OSError, UnicodeDecodeError) as e:
        return [], str(e)
    if str(path).lower().endswith(".md"):
        blocks = []
        for idx, m in enumerate(MD_JSON_FENCE_RE.finditer(raw), 1):
            text = m.group(1).strip()
            if "broadsword-evidence-v1" not in text:
                continue
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as e:
                return [("E0", "FAIL", f"evidence block #{idx} invalid JSON: {e}")], None
            blocks.append((idx, parsed))
        if not blocks:
            return [("E0", "FAIL", "no broadsword-evidence-v1 JSON code blocks found in markdown file")], None
        combined = []
        for idx, parsed in blocks:
            for rule, level, msg in verify_evidence(parsed, require_comparators=require_comparators):
                combined.append((rule, level, f"block #{idx}: {msg}"))
        return combined, None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        return [("E0", "FAIL", f"invalid JSON: {e}")], None
    return verify_evidence(data, require_comparators=require_comparators), None


def verification_checks(text):
    """Strict 4-part verification checks on a task brief (--strict-verification)."""
    lines = text.splitlines()
    secs = split_sections(lines)
    res = []

    req = section_text(lines, secs, {"requirements"})
    dn = section_text(lines, secs, {"done check"})
    hard = section_text(lines, secs, {"hard cases"})
    ver = section_text(lines, secs, {"verification", "verification & evidence", "evidence"})
    all_check_text = "\n".join(p for p in (req, ver, hard, dn) if p)

    # V1: raw evidence / mechanical command verification; no NOT RUN / manual-only verification
    if re.search(r"\bNOT\s+RUN\b|\bmanual\s+(?:check\s+)?only\b|\bunverified\s+placeholder\b", all_check_text, re.I):
        res.append(("V1", "FAIL", "verification/evidence contains NOT RUN or manual-only/unverified placeholder"))
    elif not ver.strip() and not EVIDENCE_REF_RE.search(all_check_text):
        res.append(("V1", "FAIL", "brief must specify raw evidence / verification criteria (broadsword-evidence-v1, SHA-256, zero-skip, or Verification section)"))

    # V2: negative/adversarial controls required; unnegated tautological test requests forbidden
    taut_hits = []
    for sent in SENT_RE.split(all_check_text):
        m = TAUTOLOGY_RE.search(sent)
        if m and not V_NEG_TAUT_RE.search(sent):
            taut_hits.append(m.group(0))
    if taut_hits:
        res.append(("V2", "FAIL", f"tautological/stubbed test pattern requested: {', '.join(taut_hits)}"))
    hard_items = [ln for ln in hard.splitlines() if ITEM_RE.match(ln)]
    if not hard_items and not NEG_PROBE_RE.search(req + "\n" + dn):
        res.append(("V2", "FAIL", "brief must include negative/adversarial probes or Hard cases"))

    # V3: perf/opt/accuracy claims require comparator baseline AND losing-case / headroom reporting
    if PERF_BRIEF_RE.search(req):
        if not COMPARATOR_RE.search(all_check_text):
            res.append(("V3", "FAIL", "performance/optimization/accuracy brief must name a strong comparator or baseline"))
        if not LOSING_CASE_RE.search(all_check_text):
            res.append(("V3", "FAIL", "performance/optimization/accuracy brief must require reporting losing/failing cases or regression/CV headroom"))

    # V4: high-risk or records claims require independent reproduction / exact quoting
    board = board_fields(lines)
    claims = claimed_paths(lines, secs)
    is_high = any(re.match(r"high\b", v, re.I) for v in board.get("risk", []))
    has_records = any(c.startswith(RECORDS_DIRS) or c.rsplit("/", 1)[-1] in RECORDS_FILES for c in claims)
    if (is_high or has_records) and not INDEP_REPRO_RE.search(text) and RECORDS_LINE not in text:
        res.append(("V4", "FAIL", "high-risk or records brief must state independent reproduction / raw-evidence provenance requirement"))

    return res


def positive(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return n


def main(argv):
    p = argparse.ArgumentParser(prog="brief_lint.py")
    p.add_argument("--max-lines", type=positive, default=None)
    p.add_argument("--max-bullets", type=positive, default=None)
    p.add_argument("--max-files", type=positive, default=None)
    p.add_argument("--max-done-lines", type=positive, default=None)
    p.add_argument("--min-hard-cases", type=positive, help="enable R9 with this minimum item count")
    p.add_argument("--big-file-lines", type=positive, help="enable R10 with --root and this newline limit")
    p.add_argument("--min-pasted-lines", type=positive, help="enable R11 with this minimum body line count")
    p.add_argument("--gpt-preflight", action="store_true", help="enable B1 and B3")
    p.add_argument("--brief-max-kb", type=positive, help="B2 byte cap, requires --size-pct")
    p.add_argument("--size-pct", type=positive, help="B2 cap percentage")
    p.add_argument("--cap-margin-pct", type=positive, help="B4 cap margin, requires --root")
    p.add_argument("--strict-verification", action="store_true",
                   help="enable 4-part verification checks V1-V4 on briefs")
    p.add_argument("--verify-evidence", action="store_true",
                   help="validate broadsword-evidence-v1 JSON or Markdown files")
    p.add_argument("--require-comparators", action="store_true",
                   help="require non-empty comparator_results in --verify-evidence")
    p.add_argument("--root", default=None, help="repo to search for R5 (git grep); omit to skip R5")
    p.add_argument("--preflight-ref", default=None,
                   help="git ref (the main branch) of --root; turns on the plan preflight P0-P5")
    p.add_argument("--queue-list", default=None,
                   help="file holding `broadsword queue list` output; P5 reads merged prerequisites from it")
    p.add_argument("briefs", nargs="*")
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    evidence_paths = []
    brief_paths = list(a.briefs)
    if a.verify_evidence:
        if not any((a.max_lines, a.max_bullets, a.max_files, a.max_done_lines)):
            evidence_paths = brief_paths
            brief_paths = []
        else:
            evidence_paths = [x for x in brief_paths if x.lower().endswith(".json")]
            brief_paths = [x for x in brief_paths if not x.lower().endswith(".json")]
    if a.require_comparators and not evidence_paths:
        print("brief_lint: --require-comparators requires --verify-evidence with an evidence file "
              "(.json when also linting briefs)", file=sys.stderr)
        return 2
    if not brief_paths and not evidence_paths:
        print("brief_lint: provide at least one brief or --verify-evidence <file>", file=sys.stderr)
        return 2
    if brief_paths and any(x is None for x in (a.max_lines, a.max_bullets, a.max_files, a.max_done_lines)):
        print("brief_lint: --max-lines, --max-bullets, --max-files, and --max-done-lines are required when linting briefs",
              file=sys.stderr)
        return 2
    if a.preflight_ref and not a.root:
        print("brief_lint: --preflight-ref needs --root", file=sys.stderr)
        return 2
    if a.queue_list and not a.preflight_ref:
        print("brief_lint: --queue-list needs --preflight-ref", file=sys.stderr)
        return 2
    queue_text = None
    if ((a.brief_max_kb is None) != (a.size_pct is None) or
            (a.cap_margin_pct is not None and not a.root)):
        print("brief_lint: --brief-max-kb and --size-pct need each other; --cap-margin-pct needs --root", file=sys.stderr)
        return 2
    if a.queue_list:
        try:
            with open(a.queue_list, encoding="utf-8") as f:
                queue_text = f.read()
        except (OSError, UnicodeDecodeError) as e:
            print(f"brief_lint: cannot read {a.queue_list}: {e}", file=sys.stderr)
            return 2
    failed = 0
    reported = report_hot(a.root) if a.root else set()
    for path in brief_paths:
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError) as e:
            print(f"brief_lint: cannot read {path}: {e}", file=sys.stderr)
            return 2
        res = lint(text, a.max_lines, a.max_bullets, a.max_files, a.max_done_lines)
        gaps = claim_gaps(text, a.root, reported, min_hard_cases=a.min_hard_cases,
                          big_file_lines=a.big_file_lines, min_pasted_lines=a.min_pasted_lines)
        pre = preflight(text, a.root, a.preflight_ref, queue_text) if a.preflight_ref else []
        bs = _brief.check(text, path, a, split_sections, claimed_paths, claim_blocks, claim_paths)
        ver = verification_checks(text) if a.strict_verification else []
        bad = [r for r in res if not r[1]] + [g for g in gaps if g[1] == "FAIL"] + pre + bs + ver
        print(f"{path}: {'ok' if not bad else str(len(bad)) + ' rule(s) failed'}")
        for rule, ok, msg in res:
            print(f"  {'PASS' if ok else 'FAIL'} {rule}: {msg}")
        for rule, level, msg in gaps:
            print(f"  {level} claimgap-{rule}: {msg}")
        if not any(g[1] == "FAIL" for g in gaps):
            print("  PASS claimgap")
        for rule, level, msg in bs:
            print(f"  {level} brief-{rule}: {msg}")
        if not bs and (a.gpt_preflight or a.brief_max_kb or a.cap_margin_pct):
            print("  PASS brief")
        if a.strict_verification:
            for rule, level, msg in ver:
                print(f"  {level} verification-{rule}: {msg}")
            if not ver:
                print("  PASS verification")
        if a.preflight_ref:
            for rule, level, msg in pre:
                print(f"  {level} preflight-{rule}: {msg}")
            if not pre:
                print("  PASS preflight")
        failed += bool(bad)
    for ev_path in evidence_paths:
        ev_res, io_err = verify_evidence_file(ev_path, require_comparators=a.require_comparators)
        if io_err is not None:
            print(f"brief_lint: cannot read {ev_path}: {io_err}", file=sys.stderr)
            return 2
        print(f"{ev_path}: {'ok' if not ev_res else str(len(ev_res)) + ' rule(s) failed'}")
        for rule, level, msg in ev_res:
            print(f"  {level} evidence-{rule}: {msg}")
        if not ev_res:
            print("  PASS evidence")
        failed += bool(ev_res)
    if brief_paths:
        print("brief_lint: ok" if not failed else f"brief_lint: {failed} brief(s) failed")
    else:
        print("brief_lint: ok" if not failed else f"brief_lint: {failed} evidence file(s) failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
