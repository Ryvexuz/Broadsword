"""Append job rows using a shared file lock for the backfill read/append pair."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from ._common import Location

DEFAULT_TARGET = "~/Desktop/Broadsword/review/usage-log.jsonl"
# Launchers used for the team archives, when the receipt omits the model.
ARCHIVE = {"Claude": ("opus", "opus", "claude -p"),
           "Codex": ("astra", "gpt-6.3-astra", "codex exec"),
           "agy": ("neon", "gemini-4-neon-high", "agy -p")}


def source_hash(path: Path) -> str:
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def job_row(path: Path, data: dict[str, Any], *, job_id: str, agent: str, model: str,
            chore_type: str, commands: Sequence[str] = (), exit_file: Location | None = None,
            result: str | None = None, git_sha: str | None = None, wait_s: float | None = None,
            hold_s: float | None = None, peak_rss_mb: float | None = None,
            backfilled: bool = False) -> dict[str, Any]:
    """Agent names are lowercased. A traced record adds scripts_called and model_calls,
    each None when the transcript is unavailable."""
    c = data["counts"]
    end = Path(exit_file) if exit_file else path.with_suffix(".exit")
    code = int(end.read_text().strip()) if end.is_file() else None
    if result is None:
        result = "fail" if code else data["verdict"]
        if result is None and code == 0:
            result = "pass"
    row = dict(
        ts=datetime.fromtimestamp(data["finish"]).astimezone().isoformat(timespec="milliseconds"),
        job_id=job_id, agent=agent.lower(), model=model, chore_type=chore_type,
        commands=list(commands) or ([ARCHIVE[data["provider"]][2]] if "total_tokens" in c else []),
        wall_s=c["wall_ms"] / 1000 if "wall_ms" in c else None,
        tokens=dict(input=c.get("all_input_tokens"),
                    cached=c.get("cached_input_tokens", c.get("cache_read_input_tokens", c.get("cache_read_tokens"))),
                    output=c.get("output_tokens"), reasoning=c.get("reasoning_output_tokens", c.get("thinking_tokens"))),
        tok_cache_write=c.get("cache_creation_input_tokens", c.get("cache_write_input_tokens")),
        cost_usd=data["total_cost_usd"], turns=c.get("turns"), result=result, exit_code=code,
        git_sha=git_sha, wait_s=wait_s, hold_s=hold_s, peak_rss_mb=peak_rss_mb,
        log_path=str(path.absolute()), backfilled=backfilled)
    if "trace" in data:
        row.update(scripts_called=data["trace"]["scripts_called"], model_calls=data["trace"]["model_calls"])
    if backfilled:
        # Keep the identity even if the archive is moved before the next scan.
        row["log_sha256"] = data.get("log_sha256") or source_hash(path)
    return row


def _feed(target: Path) -> None:
    link = target.parent / "feed" / target.name
    link.parent.mkdir(exist_ok=True)
    try:
        if os.name == "nt":
            # Creating a symlink on Windows can require extra privileges.
            os.link(target, link)
        else:
            link.symlink_to(Path("..") / target.name)
    except FileExistsError:
        if not link.samefile(target):
            raise


def _sources(lines: bytes, hashes: dict[Path, str]) -> tuple[set[Path], set[str]]:
    paths: set[Path] = set()
    digests: set[str] = set()
    for line in lines.splitlines():
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(row, dict) or not isinstance(row.get("log_path"), str) or not row["log_path"]:
            continue
        path = Path(row["log_path"]).absolute()
        paths.add(path)
        digest = row.get("log_sha256")
        if isinstance(digest, str):
            digests.add(digest)
        else:
            # Live and older rows have only a path. Reuse hashes from this scan.
            try:
                if path not in hashes and path.is_file():
                    hashes[path] = source_hash(path)
            except (OSError, ValueError):
                continue
            if path in hashes:
                digests.add(hashes[path])
    return paths, digests


def append_rows(target: Path, rows: Sequence[dict[str, Any]]) -> int:
    """One O_APPEND write per row. Closing the handle releases the lock."""
    target.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with target.open("a+b", buffering=0) as file:
        _feed(target)
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX)
        hashes = {Path(row["log_path"]): row["log_sha256"] for row in rows if row["backfilled"]}
        paths, digests = _sources(file.read(), hashes) if hashes else (set(), set())
        prefix = b""
        if file.seek(0, os.SEEK_END):
            file.seek(-1, os.SEEK_END)
            if file.read(1) != b"\n":
                prefix = b"\n"
        for row in rows:
            if row["backfilled"]:
                path, digest = Path(row["log_path"]), row["log_sha256"]
                if path in paths or digest in digests:
                    continue
                paths.add(path)
                digests.add(digest)
            payload = prefix + (json.dumps(row, allow_nan=False) + "\n").encode()
            if file.write(payload) != len(payload):
                raise OSError("short usage log write")
            prefix = b""
            written += 1
    return written
