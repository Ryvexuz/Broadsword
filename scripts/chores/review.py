"""Prepare a review packet or use a supplied one and collect Claude's response."""
from __future__ import annotations

from collections.abc import Sequence
import json
from pathlib import Path
import re
import shutil

from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header
from .usage import model_counts


def _verdict(result: str) -> str:
    for line in result.splitlines():
        plain = line.strip(" #*_`")
        if re.search(r"(?i)\bverdict\b|\breview:|^(?:PASS|CHANGES|BLOCKED)\b", plain):
            match = re.search(r"\b(PASS|CHANGES|BLOCKED)\b(?! is cleared)", plain)
            if match:
                return match[1]
    return "UNKNOWN"


@header("Token fields and duration_ms. Key lines include verdict, USD and saved JSON. "
        "A reviewer's verdict is informational, including CHANGES and BLOCKED.",
        packet_dir="Existing packet or destination, defaults to a unique directory beside the log.",
        prompt="Prompt passed to claude -p.", worktree="Source checkout and Claude --add-dir.",
        base="Base revision for the three-dot diff.", tip="Tip revision.",
        handoff="Handoff file to copy.", extra_files="Additional files to copy.",
        claude="Claude executable or argv prefix.", log_dir=LOG_HELP)
def review_run(packet_dir: Location | None = None, prompt: str = "Review this packet. Return PASS, CHANGES or BLOCKED.",
               *, worktree: Location | None = None, base: str | None = None, tip: str = "HEAD",
               handoff: Location | None = None, extra_files: Sequence[Location] = (),
               claude: Sequence[str] = ("claude",), log_dir: Location | None = None) -> ChoreResult:
    """Run a read-only Opus review from the packet directory."""
    run = Run("review", log_dir)
    packet = Path(packet_dir).resolve() if packet_dir else run.path.with_suffix(".packet")
    try:
        packet.mkdir(parents=True, exist_ok=True)
        files = list(extra_files)
        if handoff:
            files.append(handoff)
        if worktree is not None:
            files.append(Path(worktree) / "AGENTS.md")
            if base is not None:
                diff = run.command("diff", ["git", "diff", "--no-ext-diff", "--end-of-options",
                                            f"{base}...{tip}", "--"], worktree, separate=True)
                if diff.returncode:
                    return run.finish("review packet")
                (packet / "changes.diff").write_text(diff.stdout, encoding="utf-8", newline="")
        for source in files:
            if Path(source).resolve() != packet / Path(source).name:
                shutil.copy2(source, packet)
        tools = "Read,Grep,Glob"
        argv = [claude] if isinstance(claude, str) else list(claude)
        argv.extend(["-p", prompt, "--model", "opus", "--permission-mode", "dontAsk",
                     "--tools", tools, "--allowedTools", tools])
        if worktree is not None:
            argv.extend(["--add-dir", str(Path(worktree).resolve())])
        argv.extend(["--strict-mcp-config", "--output-format", "json"])
        output = run.command("claude", argv, packet, separate=True)
        saved = run.path.with_suffix(".json")
        saved.write_text(output.stdout, encoding="utf-8", newline="")
        run.lines.append(f"JSON {saved}")
        if output.returncode:
            return run.finish("Opus review")
        data = json.loads(output.stdout)
        verdict = _verdict(data["result"])
        run.lines.insert(0, "verdict " + verdict)
        if "usage" in data:
            run.counts = model_counts(data)
        if "total_cost_usd" in data:
            run.lines.append(f"total_cost_usd={data['total_cost_usd']}")
        if data.get("is_error"):
            run.fail("claude", data["result"])
        return run.finish(f"Opus {verdict} | {packet.name}")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        run.fail("review", str(exc))
        return run.finish(packet.name)


if __name__ == "__main__":
    cli(review_run)
