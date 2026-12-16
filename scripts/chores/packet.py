"""Assemble compact review material entirely from committed trees."""
from __future__ import annotations

import argparse
import fnmatch
import json
from pathlib import Path
import re
import subprocess

from ._common import ChoreResult, LOG_HELP, Location, Run, header

_GENERATED = re.compile(
    r"(?im)^\s*(?:[/*#!; -]|<!--)*(?:@generated\b|(?:code |machine[- ]|auto[- ]?)?generated\b"
    r"(?:\s+by\b|\s+file\b|.*do not (?:hand[- ])?edit|\s*$)|do not edit.*generated\b)")
_KNOWN = {"scripts/chores/INDEX.md", "scripts/chores/api.pyi"}


def _marked(repo: Path, oid: str) -> bool:
    # Read only the header. Large binary assets may have a two-line diff.
    with subprocess.Popen(["git", "cat-file", "blob", oid], cwd=repo,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        header = proc.stdout.read(4096)
        proc.stdout.close()
        if len(header) < 4096 and proc.wait():
            raise ValueError(proc.stderr.read().decode(errors="replace"))
    return bool(_GENERATED.search(header.decode("utf-8-sig", "replace")))


def _section(run: Run, packet: Path, repo: Path, revision: str, base: str | None,
             prefix: str) -> list[str]:
    def git(*args: str, stdin: str | None = None) -> str:
        result = run.command(args[0], ["git", "--literal-pathspecs", *args], repo, separate=True, stdin=stdin)
        if result.returncode:
            raise ValueError(f"git {args[0]} failed in {repo}")
        return result.stdout

    def resolve(ref: str) -> str:
        return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip()

    tip = resolve(revision)
    start = resolve(base) if base else git("merge-base", "origin/main", tip).strip()
    (packet / (prefix + "AGENTS.md")).write_text(git("show", tip + ":AGENTS.md"), encoding="utf-8", newline="")
    diff = ("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color")
    entries = git(*diff, "--raw", "--no-abbrev", "-z", start, tip, "--").split("\0")
    changes = {}
    for meta, path in zip(entries[:-1:2], entries[1::2], strict=True):
        old_mode, mode, old_oid, oid, status = meta.lstrip(":").split()
        changes[path] = (start, old_mode, old_oid) if status == "D" else (tip, mode, oid)
    generated = set()
    for tree in {tip, start}:
        paths = [p for p, change in changes.items() if change[0] == tree]
        if not paths:
            continue
        attrs = git("check-attr", "--source=" + tree, "-z", "--stdin", "linguist-generated", "generated",
                    stdin="\0".join(paths) + "\0").split("\0")
        generated.update(p for p, value in zip(attrs[::3], attrs[2::3]) if value in ("true", "set", "1"))
    included, omitted, files = [], [], []
    for path, (_, mode, oid) in changes.items():
        name = Path(path).name
        if name == "Cargo.lock" or fnmatch.fnmatchcase(name, "build-receipt*.json"):
            reason = "lockfile" if name == "Cargo.lock" else "build receipt"
        elif path in _KNOWN or path in generated or (mode.startswith("100") and _marked(repo, oid)):
            reason = "generated"
        else:
            reason = ""
        if reason:
            omitted.append(f"- `{path}` ({reason})")
            continue
        patch = git(*diff, start, tip, "--", path)
        hunks = len(re.findall("^@@ ", patch, re.M))
        included.append(path)
        safe = re.sub(r"[^\w.-]", "-", path)[:180]
        filename = f"diffs/{prefix}{len(included):02d}-{safe}.diff"
        (packet / filename).write_text(patch, encoding="utf-8", newline="")
        files.append(f"- [`{path}`]({filename}) · {hunks} hunk" + ("" if hunks == 1 else "s"))
        run.counts["hunks"] += hunks
    run.counts["files"] += len(files)
    run.counts["omitted"] += len(omitted)
    stat = git(*diff, "--stat", start, tip, "--", *included).rstrip() if included else "No included changes."
    title = "Forge" if prefix else "Broadsword"
    return [f"## {title}", "", f"Base `{start}` · tip `{tip}`", "", "```text", stat, "```", "",
            *files, "", "### Omitted", "", *(omitted or ["None."]), ""]


@header("Included files, hunks and omissions. Key lines give the packet index or first Git failure.",
        covers=("git diff", "git merge-base"), root_sha="Broadsword tip.", packet_dir="Destination directory.",
        forge_sha="Optional Forge tip before the directory on the CLI.", repo="Broadsword checkout.",
        forge_repo="Forge checkout, defaults to projects/forge under repo.",
        base="Root base. Defaults to the merge base with origin/main.",
        forge_base="Independent Forge base, same default.", result_json="check_suite result JSON.",
        handoff="Handoff path. Include its text and any check_suite summary.", log_dir=LOG_HELP)
def make_review_packet(root_sha: str, packet_dir: Location, *, forge_sha: str | None = None,
                       repo: Location = ".", forge_repo: Location | None = None,
                       base: str | None = None, forge_base: str | None = None,
                       result_json: Location | None = None, handoff: Location | None = None,
                       log_dir: Location | None = None) -> ChoreResult:
    """make-review-packet ROOT_SHA [FORGE_SHA] DIR writes one diff per included file and tip instructions."""
    run = Run("packet", log_dir)
    run.counts.update(files=0, hunks=0, omitted=0)
    packet = Path(packet_dir)
    try:
        (packet / "diffs").mkdir(parents=True, exist_ok=True)
        lines = ["# Review packet", ""]
        lines += _section(run, packet, Path(repo), root_sha, base, "")
        if forge_sha:
            forge = Path(forge_repo) if forge_repo else Path(repo) / "projects/forge"
            lines += _section(run, packet, forge, forge_sha, forge_base, "forge-")
        if result_json:
            data = json.loads(Path(result_json).read_text(encoding="utf-8"))
            result = data.get("check_suite", data)
            lines += ["## check_suite", "", result["summary"], "", *result.get("key_lines", []), ""]
        if handoff:
            lines += ["## Handoff", "", f"`{handoff}`", "", Path(handoff).read_text(encoding="utf-8")]
        index = packet / "INDEX.md"
        index.write_text("\n".join(lines), encoding="utf-8")
        run.lines.append(str(index))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        run.fail("packet", str(exc))
    return run.finish(f"{run.counts['files']} diffs | {run.counts['omitted']} omitted")


def main() -> None:
    parser = argparse.ArgumentParser(description=make_review_packet.__doc__)
    for param in make_review_packet.CHORE["parameters"]:
        name = param["name"]
        if name not in ("root_sha", "forge_sha", "packet_dir"):
            parser.add_argument("--" + name.replace("_", "-"), default=param["default"], help=param["meaning"])
    parser.add_argument("root_sha")
    parser.add_argument("forge_sha", nargs="?")
    parser.add_argument("packet_dir")
    print(json.dumps(make_review_packet(**vars(parser.parse_args()))))


if __name__ == "__main__":
    main()
