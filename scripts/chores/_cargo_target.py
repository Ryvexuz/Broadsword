"""Cargo target selection shared by bs-cargo and the verification suites."""
from __future__ import annotations

from collections.abc import Sequence
import hashlib
import os
from pathlib import Path, PurePath, PureWindowsPath
import re

from ._common import Location, Run


def cache_name(root: PurePath) -> str:
    """Key a resolved root, independent of branch, commit and invocation directory."""
    path = str(root)
    name = root.name
    if isinstance(root, PureWindowsPath):
        path = path.lower().removeprefix("\\\\?\\")
        if path.startswith("unc\\"):
            path = "\\\\" + path[4:]
        name = name.lower()
    digest = hashlib.sha256(os.fsencode(path)).hexdigest()[:16]
    label = re.sub("[^a-zA-Z0-9_-]", "_", name[:24])
    return f"bs-target-{label}-{digest}"


def _option(args: Sequence[str], flag: str) -> str | None:
    for i, arg in enumerate(args):
        if arg == "--":
            break
        if arg == flag and i + 1 < len(args):
            return args[i + 1]
        if arg.startswith(flag + "="):
            return arg[len(flag) + 1:]
    return None


def cargo_target(worktree: Location, args: Sequence[str] = (), override: Location | None = None) -> str | None:
    """Keep caller overrides verbatim. Let Cargo configure main and non-Git directories."""
    explicit = _option(args, "--target-dir")
    if explicit is not None:
        return explicit
    if override is not None:
        return os.fspath(override)
    if inherited := os.environ.get("CARGO_TARGET_DIR"):
        return inherited
    start = Path(worktree)
    manifest = _option(args, "--manifest-path")
    if manifest:
        start = (start / manifest).parent
    start = start.resolve()
    for root in (start, *start.parents):
        # Git worktrees use a gitfile. Stop at the nearest repo, even if nested
        # inside the main checkout. This also works without Git on PATH.
        git = root / ".git"
        if git.is_file():
            return str(Path.home() / ".cache" / cache_name(root))
        if git.is_dir():
            break
    return None


def cargo_env(target: str | None) -> dict[str, str]:
    """Apply the selection only to children. An empty inherited value also
    has to be removed for Cargo to read the checkout's configuration."""
    env = os.environ.copy()
    if target is None:
        env.pop("CARGO_TARGET_DIR", None)
    else:
        env["CARGO_TARGET_DIR"] = target
    return env


def log_target(run: Run, cwd: Location, target: str | None) -> None:
    path = Path(cwd).absolute()
    run.write(f"[cargo] cwd={path} target_dir={path / target if target is not None else 'Cargo default'}")
