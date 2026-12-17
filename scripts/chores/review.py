"""Prepare a review packet or use a supplied one and collect Claude's response."""
from __future__ import annotations

from collections.abc import Sequence
import json
import os
import re
import time
from pathlib import Path
import shutil

from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header
from .packet import make_review_packet
from .usage import LIVE_TARGET, append_live
from ._accounting import _claude_session, _verdict, model_counts
from ._transcript import trace


@header("Token fields and duration_ms. Key lines include verdict, USD and saved JSON. "
        "A reviewer's verdict is informational, including CHANGES and BLOCKED.",
        covers=("claude -p",), build_packet="Build indexed per-file diffs from worktree or the current repo.",
        forge_sha="Optional Forge tip for indexed packets.", forge_repo="Forge checkout.",
        forge_base="Override the Forge merge base.", result_json="check_suite result for indexed packets.",
        cache_ttl="Optional CLAUDE_CODE_PROMPT_CACHE_TTL in the child environment.", target=LIVE_TARGET,
        packet_dir="Existing packet or destination, defaults to a unique directory beside the log.",
        prompt="Prompt passed to claude -p.", worktree="Source checkout and Claude --add-dir.",
        base="Base revision for the three-dot diff.", tip="Tip revision.",
        handoff="Handoff file to copy.", extra_files="Additional files to copy.",
        claude="Claude argv prefix. Put last on CLI. Claude and @anthropic-ai/claude-code get dynamic "
        "prompt exclusion. Other launchers keep their flags unless using cache_ttl or build_packet.", log_dir=LOG_HELP)
def review_run(packet_dir: Location | None = None, prompt: str = "Review this packet. Return PASS, CHANGES or BLOCKED.",
               *, worktree: Location | None = None, base: str | None = None, tip: str = "HEAD",
               handoff: Location | None = None, extra_files: Sequence[Location] = (),
               build_packet: bool = False, forge_sha: str | None = None, forge_repo: Location | None = None,
               forge_base: str | None = None, result_json: Location | None = None, cache_ttl: str | None = None,
               target: Location | None = None, claude: Sequence[str] = ("claude",), log_dir: Location | None = None) -> ChoreResult:
    """Run a read-only Opus review from the packet directory."""
    run = Run("review", log_dir)
    packet = Path(packet_dir).resolve() if packet_dir else run.path.with_suffix(".packet")
    output = None
    data = {}
    verdict = "UNKNOWN"
    sha = tip if re.fullmatch(r"[0-9a-fA-F]{7,40}", tip) else None
    try:
        packet.mkdir(parents=True, exist_ok=True)
        files = list(extra_files)
        if handoff and not build_packet:
            files.append(handoff)
        if worktree is not None or build_packet:
            rev = run.command("tip", ["git", "rev-parse", "--verify", "--end-of-options", tip + "^{commit}"],
                              worktree or ".", separate=True)
            if rev.returncode:
                return run.finish("review packet")
            sha = rev.stdout.strip()
        elif (packet / "INDEX.md").is_file():
            index = (packet / "INDEX.md").read_text(encoding="utf-8")
            match = re.search(r"tip `([0-9a-f]{40})`", index)
            sha = match[1] if match else sha
        if build_packet:
            built = make_review_packet(sha, packet, repo=worktree or ".", base=base, handoff=handoff,
                                       forge_sha=forge_sha, forge_repo=forge_repo, forge_base=forge_base,
                                       result_json=result_json, log_dir=log_dir)
            run.write("Packet log " + built["log_path"])
            if not built["ok"]:
                run.fail("packet", built["key_lines"][0])
                return run.finish("review packet")
        elif worktree is not None:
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
        # Existing custom launchers can implement a strict subset of the Claude CLI.
        argv = [claude] if isinstance(claude, str) else list(claude)
        claude_cli = any(Path(part).stem == "claude" or
                         re.fullmatch(r"@anthropic-ai/claude-code(?:@.+)?", part) for part in argv)
        argv.extend(["-p", prompt, "--model", "opus", "--permission-mode", "dontAsk",
                     "--tools", tools, "--allowedTools", tools])
        if worktree is not None:
            argv.extend(["--add-dir", str(Path(worktree).resolve())])
        if claude_cli or build_packet or cache_ttl is not None:
            argv.append("--exclude-dynamic-system-prompt-sections")
        argv.extend(["--strict-mcp-config", "--output-format", "json"])
        env = os.environ.copy()
        if cache_ttl is not None:
            env["CLAUDE_CODE_PROMPT_CACHE_TTL"] = cache_ttl
        started = time.monotonic()
        output = run.command("claude", argv, packet, separate=True, env=env)
        saved = run.path.with_suffix(".json")
        saved.write_text(output.stdout, encoding="utf-8", newline="")
        run.lines.append(f"JSON {saved}")
        response = json.loads(output.stdout)
        if not isinstance(response, dict):
            raise ValueError("expected a Claude JSON object")
        data = response
        if output.returncode and not output.stderr.strip():
            run.lines[0] = f"claude: exit {output.returncode}"
        if "usage" in data:
            run.counts = model_counts(_claude_session(data))
        if "total_cost_usd" in data:
            run.lines.append(f"total_cost_usd={data['total_cost_usd']}")
        verdict = _verdict(data.get("result") or "")
        run.lines.insert(int(bool(run.failure)), "verdict " + verdict)
        if data.get("is_error"):
            run.fail("claude", data.get("result") or data.get("subtype") or "review error")
        elif "result" not in data and not output.returncode:
            run.fail("review", "missing result")

    except (OSError, ValueError, TypeError, KeyError) as exc:
        run.fail("review", str(exc))
    if output is not None:
        model = data.get("model") or next(iter(data.get("modelUsage") or {}), "opus")
        append_live(run, target, "review", "claude -p", output.returncode, time.monotonic() - started,
                    agent="opus", model=model, result=verdict if not run.failure or verdict != "UNKNOWN" else "fail",
                    git_sha=sha, cost=data.get("total_cost_usd"), counts=run.counts,
                    **trace("Claude", data, ""))
    return run.finish(f"Opus {verdict} | {packet.name}")


if __name__ == "__main__":
    cli(review_run)
