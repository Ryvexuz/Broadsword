"""Cargo target selection shared by bs-cargo and the verification suites."""
from __future__ import annotations

from collections.abc import Sequence
import hashlib
import os
from pathlib import Path, PurePath, PureWindowsPath
import re

from ._common import Location, Run

# Inside a target folder, the checkout whose builds it holds.
OWNER_FILE = ".worktree"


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


def _checkout(start: Path) -> Path | None:
    """The nearest Git checkout, whether a main one or a linked worktree."""
    start = start.resolve()
    return next((root for root in (start, *start.parents) if (root / ".git").exists()), None)


def claim_target(worktree: Location, target: str | None, args: Sequence[str] = ()) -> str | None:
    """Record the checkout that builds into target. Return why it must not be
    used if another checkout already does.

    Cargo names outputs by workspace-relative path and judges freshness by
    file time, so two worktrees sharing a folder run each other's binaries."""
    start = Path(worktree)
    manifest = _option(args, "--manifest-path")
    root = _checkout((start / manifest).parent if manifest else start)
    if target is None or root is None:
        return None
    folder = start / target
    record = folder / OWNER_FILE
    try:
        owner = record.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        owner = None
    except OSError as exc:
        return f"cannot record which checkout uses {folder}: {exc}"
    if owner is None:
        import tempfile
        try:
            folder.mkdir(parents=True, exist_ok=True)
            # Write under a private name first, so a reader never sees half a path.
            with tempfile.NamedTemporaryFile("w", dir=folder, prefix=OWNER_FILE + "-", encoding="utf-8",
                                             delete=False) as f:
                f.write(f"{root}\n")
            try:
                os.link(f.name, record)
                return None
            except FileExistsError:
                owner = record.read_text(encoding="utf-8").strip()
            finally:
                os.unlink(f.name)
        except OSError as exc:
            return f"cannot record which checkout uses {folder}: {exc}"
    if owner and Path(owner) == root:
        return None
    return (f"{folder} holds builds of {owner or 'an unknown checkout'}, not {root}. Cargo could run the wrong "
            "binary and report a pass. Unset CARGO_TARGET_DIR and drop --target-dir to use this checkout's own folder.")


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
