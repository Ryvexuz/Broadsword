"""One Linux SDK preflight, build and relocation."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from ._common import ChoreResult, Location, LOCK, LOG_HELP, LOCK_HELP, PATH_HELP, Run, cli, header, locked


@header("Counts missing packages, build_ms (including lock wait), ELF files and system libraries. "
        "Key lines show missing apt packages, receipt SHA-256 or first failure.",
        covers=("native/build/build-*.sh", "native/build/test-relocation.sh", "readelf", "ldd"),
        lib="Recipe suffix, e.g. ffmpeg-lgpl.", worktree="Checkout with native/build.",
        jobs="Parallel build jobs.", check_only="Only run the recipe's --check preflight.",
        prefix="Installed package directory, defaults to the recipe's Install prefix.",
        lock=LOCK_HELP, lock_path=PATH_HELP, log_dir=LOG_HELP)
def sdk_build(lib: str, *, worktree: Location = ".", jobs: int = 4, check_only: bool = False,
              prefix: Location | None = None, lock: bool = True, lock_path: Location = LOCK,
              log_dir: Location | None = None) -> ChoreResult:
    """Run a native recipe, audit with sdk_elf.py and test the relocated package."""
    run = Run("sdk", log_dir)
    recipe = ["bash", f"native/build/build-{lib}.sh"]
    pre = run.command("preflight", locked(recipe + ["--check"], lock, lock_path), worktree)
    apt = re.search(r"apt-get install -y (.+)", pre.stdout)
    run.counts["missing_packages"] = len(apt[1].split()) if apt else 0
    if apt:
        run.lines.append("missing apt packages: " + apt[1].strip())
    if pre.returncode or check_only:
        return run.finish(f"{lib} preflight")

    run.command("memory before", ["free", "-m"], worktree)
    start = time.monotonic()
    # common.sh opens and locks a second descriptor. Use a private inner
    # lock while flock holds the shared lock around the entire recipe.
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, BROADSWORD_HEAVY_LOCK=str(Path(tmp) / "inner.lock")) if lock else None
        build = run.command("build", locked(recipe + ["--jobs", str(jobs)], lock, lock_path),
                            worktree, env=env)
    run.counts["build_ms"] = round((time.monotonic() - start) * 1000)
    run.command("memory after", ["free", "-m"], worktree)
    if build.returncode:
        return run.finish(lib)

    plan = re.search(r"Install prefix:\s*(.+)", pre.stdout + "\n" + build.stdout)
    if prefix is None and not plan:
        run.fail("receipt", "missing Install prefix in recipe output")
        return run.finish(lib)
    install = Path(worktree).resolve() / (prefix if prefix is not None else plan[1].strip())
    try:
        sha = hashlib.sha256((install / "build-receipt.json").read_bytes()).hexdigest()
        run.lines.append("receipt SHA-256 " + sha)
        run.write(run.lines[-1])
    except OSError as exc:
        run.fail("receipt", str(exc))
    audit = [sys.executable, "-I", "-B", "native/build/sdk_elf.py", str(install)]
    result = run.command("ELF audit", locked(audit, lock, lock_path), worktree, separate=True)
    if not result.returncode:
        try:
            data = json.loads(result.stdout)
            run.counts.update(elf=len(data["elf"]), system_libraries=len(data["system_libraries"]))
        except (ValueError, TypeError, KeyError) as exc:
            run.fail("ELF output", str(exc))
    relocate = ["bash", "native/build/test-relocation.sh", str(install)]
    run.command("relocation", locked(relocate, lock, lock_path), worktree)
    return run.finish(f"{lib} build {run.counts['build_ms'] / 1000:.2f}s | audit and relocation")


if __name__ == "__main__":
    cli(sdk_build)
