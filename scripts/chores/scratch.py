"""Read-only inventory based on the wave 3 cleanup and the December 14 keep list."""
from __future__ import annotations

from collections.abc import Sequence
import csv
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import NamedTuple

from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header

# Only enumerate named parents. In particular, never walk review or discover worktrees.
_GROUPS = {
    "S1": ("build", "a02check a03check b03 bootstrap k02check k02control k02mutation k02original "
           "k03control k03mutation miri o03a o03b r01check stage7audit t01 tmp u01check u02check flycheck0",
           "one-off build"),
    "S2": ("build", "*.exe *.pdb *.rlib", "loose Windows binary"),
    "S3": ("scratch", "pg-* queue-bash-* flake-rerun-* python-parallel-* qu-* train-python-* scrub-* "
           "slot-gate-gone-* tools-python-* backup_status_test_* state-ignore-change-* state-prune-ckpts-* "
           "m3-test-* postcheck-build-fails-* install-mcp-* ra-qte589ns", "test sandbox"),
    "S4": ("scratch", "git-*", "Git sandbox"),
    "S5": ("scratch", "sec-*", "security test sandbox"),
    "S6": ("scratch", "test-codex-coder-* test_forge_merge_* test-fresh-clone-* test-roadmap-* "
           "test-sweep-busy-*", "test leftovers"),
    "S7": ("", "scratch/__pycache__ clients/__pycache__ scripts/__pycache__", "Python cache"),
    "S8": ("projects/forge/host/desktop-studio", "NVIDIA Corporation", "empty driver folder"),
    "S9": ("scratch", "hlsl_dump mediaio-tests native-downloads assets character_render stress_bench "
           "phased_render_evidence openusd_eval render_evidence_v3", "evidence under 100 KiB"),
    "L1": ("build", "debug", "debug builds"),
    "L2": ("build", "release", "release builds"),
    "L3": ("scratch", "dispatch-*", "old dispatch, evidence may reference inputs"),
    "L4": ("scratch", "deep-review-ea2104b dev-save-review evidence-integrity fem-accuracy fem-stress "
           "fem-view gap15 job-nesting media-clock native-coverage ng-reliability node31-acceptance "
           "nodegraph-force-full nodegraph-review-ab17c48 parallel-39 provenance-13 recovery-help "
           "rk-cholesky-fix roadmap-comparison-ea2104b root-solver-fix studio-fem swarm-launch delivery "
           "coder-bench conda-audit character_render_v4 render_evidence_v6 fresh-clone-20261213T140036Z.txt",
           "old review inputs"),
    "L5": ("projects", "scratch", "test exports"),
    "A1": ("scratch", "dispatch-*", "recent dispatch or open replay"),
    "A2": ("scratch/tools", "blender", "reference renderer"),
    "A3": ("scratch", "mitsuba-venv", "comparator environment"),
    "A4": ("scratch", "usd-oracle-venv usd_oracle_eval.py", "USD comparator"),
    "A5": ("shared/native", "*", "native packages and fixtures"),
    "A6": ("build/bin", "broadsword.exe", "installed Windows executable"),
    "A7": ("build", "main.bins", "last good builds"),
    "A8": ("scratch", "logs", "possibly live logs"),
    "A9": ("scratch", "stage7-audit storage-20261213", "verification history"),
    "A10": ("scripts", "qadd.ps1 queue-driver-project.ps1 restart-orch.ps1 start-driver.ps1",
            "PowerShell entry point"),
    "A11": ("build", "*.exp *.lib", "Windows exports and libraries, also S2"),
}
_RECENT = re.compile(r"dispatch-(39|40|41|42|h05|l04)")
_FIXTURE = re.compile(r"(git-.+|scrub-native-command|tools-python)-(\d+)$")


class Row(NamedTuple):
    group: str
    path: str
    bytes: int
    git_status: str
    label: str
    reason: str


def _lock(root: Path) -> str:
    lock = root / "state/build.lock"
    if lock.parent.is_symlink() or lock.is_symlink():
        return "state/build.lock symlink, PID unknown"
    if not lock.exists():
        return "state/build.lock absent"
    for file in (lock, lock.with_suffix(".lock.run.id")):
        if file.is_symlink() or not file.is_file():
            continue
        match = re.search(rb"(?:^|:|pid[=: ]+)([1-9]\d*)\s*$", file.read_bytes(), re.I)
        if match:
            pid = int(match[1])
            # os.kill(pid, 0) can terminate processes on Windows.
            alive = "unknown"
            if os.name == "posix":
                try:
                    os.kill(pid, 0)
                    alive = "yes"
                except PermissionError:
                    alive = "yes"
                except (ProcessLookupError, OverflowError):
                    alive = "no"
            return f"state/build.lock present, PID {pid} alive={alive}"
    return "state/build.lock present, PID unknown"


def _exact(base: Path, path: Path) -> bool:
    if path.is_symlink() or not path.is_dir():
        return False
    config = base / "broadsword.toml"
    if config.is_symlink() or not config.is_file():
        return False
    expected = {"broadsword.toml": config.read_bytes()}
    if path.name.startswith("scrub-native-command-"):
        source = base / "crates/broadsword/src/scrub.rs"
        if source.resolve() != source or not source.is_file():
            return False
        value = re.search(rb'const DOTENV_VALUE: &str = "([^"]+)"', source.read_bytes())
        if not value:
            return False
        expected[".env"] = b"SOME_SETTING=" + value[1] + b"\n"
    return ({p.name for p in path.iterdir()} == expected.keys()
            and all(not (path / n).is_symlink() and (path / n).is_file()
                    and (path / n).read_bytes() == data for n, data in expected.items()))


def _size(run: Run, path: Path) -> int:
    if os.name == "nt" or not shutil.which("du"):
        if path.is_symlink():
            return path.lstat().st_size
        return path.lstat().st_size + sum(p.lstat().st_size for p in path.rglob("*"))
    result = run.command("size", ["du", "-sb", "--", str(path)], path.parent, separate=True)
    return int(result.stdout.split()[0]) if not result.returncode else 0


def _status(run: Run, base: Path, path: Path) -> str:
    if not (base / ".git").exists():
        return "no repo"
    name = path.relative_to(base).as_posix()
    tracked = run.command("tracked", ["git", "--literal-pathspecs", "ls-files", "-z", "--", name], base)
    if tracked.returncode:
        return "unknown"
    if tracked.stdout:
        return "tracked"
    # Exit 1 means unignored, not a command failure.
    args = ["git", "check-ignore", "--", name]
    check = subprocess.run(args, cwd=base, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    run.write(f"{args} exit {check.returncode}\n{check.stdout.decode('utf-8', 'replace')}")
    if check.returncode not in (0, 1):
        run.fail("check-ignore", name)
        return "unknown"
    return "ignored" if check.returncode == 0 else "untracked"


def _paths(base: Path, group: str, parent: str, patterns: str):
    for spec in ([patterns] if group == "S8" else patterns.split()):
        pattern = Path(parent) / spec
        directory = base
        for part in pattern.parent.parts:
            directory /= part
            if directory.is_symlink():
                break
        else:
            for path in sorted(directory.glob(pattern.name)):
                if path.name.startswith((".git", "worktrees", "sdk-mirror")):
                    continue
                if group in ("A1", "L3") and bool(_RECENT.match(path.name)) != (group == "A1"):
                    continue
                yield path


def _protected(base: Path) -> bool:
    if any(part in ("review", "state", ".git") or part.startswith(("worktrees", "sdk-mirror"))
           for part in base.parts):
        return True
    home = Path.home()
    return (str(base).startswith((str(home / ".cache"), str(home / ".local/share/broadsword-sdk")))
            or any(base.is_relative_to(parent / keep) for parent in base.parents
                   for keep in ("projects/foundation", "projects/render", "projects/crash-sim",
                                "scratch/render_evidence_v4", "scratch/render_evidence_v5")))


def _inventory(run: Run, root: Path, worktree: Path | None, pids: set[str],
               groups: Sequence[str]) -> list[Row]:
    rows = []
    protected = _protected(root)
    lock = "protected root" if protected else _lock(root)
    run.lines.append(lock)
    for group, (parent, patterns, reason) in _GROUPS.items():
        if groups and group not in groups:
            continue
        bases = [] if protected else [root]
        if worktree and worktree not in bases and group in ("S3", "S4"):
            bases.append(worktree)
        for base in bases:
            for path in _paths(base, group, parent, patterns):
                fixture = _FIXTURE.fullmatch(path.name)
                if (protected or base != root) and not fixture:
                    continue
                if fixture and pids and fixture[2] not in pids:
                    continue
                link = path.is_symlink()
                if link and not fixture:
                    continue
                if group == "S8" and (not path.is_dir() or any(
                        p.is_symlink() or not p.is_dir() for p in path.rglob("*"))):
                    continue
                size = _size(run, path)
                if group == "S9" and (not path.is_dir() or size >= 102400):
                    continue
                repo = base / "projects/forge" if group == "S8" else base
                status = _status(run, repo, path)
                detail = reason
                label = "needs_lazlo" if group.startswith("A") else "candidate"
                if group in ("L1", "L2"):
                    detail += ", " + lock
                if status in ("tracked", "unknown") and label == "candidate":
                    label = "inspect"
                if fixture:
                    exact = _exact(base, path)
                    detail += f", symlink={link}, exact={exact}"
                    if not exact:
                        label = "inspect"
                if protected or base != root:
                    label = "fixture"
                rows.append(Row(group, str(path), size, status, label, detail))
    return rows


@header("Counts candidates, candidate bytes, needs_lazlo and deleted (always zero). "
        "Key lines give build lock state and TSV and Markdown paths.",
        covers=("du -sb", "git ls-files", "git --literal-pathspecs ls-files", "git check-ignore"),
        root="Broadsword root.", worktree="Optional explicit checkout for fixture inspection only.",
        fixture_pids="Restrict PID-named fixtures to these process IDs.",
        groups="Group codes S1-S9, L1-L5 and A1-A11. Empty selects all.",
        out_dir="Report directory, defaults to a unique directory beside the log.", log_dir=LOG_HELP)
def scratch_clean(root: Location, worktree: Location | None = None, *,
                  fixture_pids: Sequence[int] = (), groups: Sequence[str] = (),
                  out_dir: Location | None = None, log_dir: Location | None = None) -> ChoreResult:
    """List scratch candidates and items for Lazlo without changing the inspected files."""
    run = Run("scratch", log_dir)
    run.counts["deleted"] = 0
    try:
        base = Path(root).expanduser().resolve(strict=True)
        wt = Path(worktree).expanduser().resolve(strict=True) if worktree else None
        if not base.is_dir() or (wt and not wt.is_dir()):
            raise NotADirectoryError("expected checkout directory")
        rows = _inventory(run, base, wt, set(map(str, fixture_pids)), groups)
        candidates = [r for r in rows if r.label == "candidate"]
        needs_lazlo = [r for r in rows if r.label == "needs_lazlo"]
        size = sum(r.bytes for r in candidates)
        run.counts.update(candidates=len(candidates), bytes=size, needs_lazlo=len(needs_lazlo),
                          inspected=len(rows))
        summary = f"{len(candidates)} candidates ({size:,} bytes), {len(needs_lazlo)} need Lazlo, 0 deleted"
        out = Path(out_dir).expanduser().absolute() if out_dir else run.path.with_suffix("")
        out.mkdir(parents=True, exist_ok=True)
        tsv, md = out / "candidates.tsv", out / "summary.md"
        if any(os.path.lexists(p) for p in (tsv, md)):
            tsv, md = out / (run.path.stem + ".tsv"), out / (run.path.stem + ".md")
        with tsv.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(Row._fields)
            writer.writerows(rows)
        lines = ["# Scratch inventory", "", summary, "", *run.lines, "", "## Top 10 largest paths", ""]
        for row in sorted(rows, key=lambda r: -r.bytes)[:10]:
            lines.append(f"- {row.bytes:,} bytes · {row.group} ({row.label}) `{row.path}`")
        lines.extend(["", "## needs_lazlo", ""])
        lines.extend(f"- {r.group} `{r.path}` — {r.reason}" for r in needs_lazlo)
        with md.open("x", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")
        run.lines.extend([str(tsv), str(md)])
        run.write("\n".join(run.lines))
        return run.finish(summary)
    except (OSError, ValueError) as exc:
        run.fail("inventory", str(exc))
        return run.finish("0 deleted")


if __name__ == "__main__":
    cli(scratch_clean)
