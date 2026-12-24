"""Regenerate INDEX.md and api.pyi, or compare in memory with --check."""
import argparse
from pathlib import Path
import sys

if __package__:
    from . import NAMES, api
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from chores import NAMES, api


def render() -> dict[str, str]:
    docs = ['''# Broadsword chores

Prefer the in-process API from the repository root.

```python
from scripts.chores import check_suite, ci_status

result = check_suite(".", target_dir="build/chore-check")
print(result["summary"], result["log_path"])
```

For a quick local pass, `check_suite(".", light=True, target_dir="build/chore-check")`
(CLI `--light`) runs fmt,
Cargo clippy/`cargo build`/Rust tests only when Rust paths changed, and only the
Python test suites touched by changes since the merge base with origin/main. It
fails safe: unknown changes select every suite, and any changed path other than
Rust source, clients code or prose under docs/, evidence/ or review/ selects the
full scripts suite. It is an opt-in convenience, not a gate. The default full
suite and CI are unchanged. Light v2 flags (`scope="changed"`, `compact=True`,
`max_errors`, `lock_mode="none"`; CLI `--scope changed --compact`) narrow
fmt/Clippy/`cargo check`/Rust tests to the touched crates and print a short
PASS/FAIL summary, and `verify(".")` (CLI `python -m scripts.chores.verify`)
runs that in one call, stopping at the first failing step; both are opt-in
conveniences, not gates.

Each call returns a `ChoreResult` dictionary with `ok` (bool), `summary` (str),
`counts` (str to int), `key_lines` (list of str), `wall_s` (seconds elapsed)
and `log_path` (full output). Locations accept strings and pathlib paths.
The module CLIs print one JSON result and exit 0 on success or 1 when `ok` is false
(results without an `ok` field exit 0; `bs_cargo` and `bs_lock` preserve nonzero command,
setup and launch exit codes). Append `--help` for arguments.
Place `--gh` or `--claude` last. The remaining arguments form the command prefix,
including flags such as `python -c`. Full logs accumulate in `~/.cache/bs-chores/logs`
or the selected log directory. The tools do not prune them.
Run `python -B scripts/chores/gen_index.py` to refresh this index and the stub.
Use `--check` to compare without writing.

## Cargo targets

When run inside a Broadsword checkout, Cargo reads `.cargo/config.toml`.
Its relative `target-dir = "build"` already gives each worktree its own
`build/` with no override. This was also the previous default for
`bs-cargo`, `check_suite` and `pre_push_report`. Raw Cargo still works
that way. A nested checkout without its own config, such as a Forge
worktree under Broadsword, can pick up the enclosing checkout's `build/`.
Cargo looks up configuration from the invocation directory even when
`--manifest-path` points elsewhere. Broadsword itself previously sent
all jobs to one `build_dir`.

K05 moves automatic wrapper output for linked Git worktrees and Broadsword
task output outside the source tree to `~/.cache/bs-target-<name>-<hash>`.
The name uses up to 24 safe characters. The hash uses the first 16 hex
digits of SHA-256 of the resolved root, with Windows case and path prefixes
normalized. Subdirectories and branch changes reuse the cache. Moving a
tree changes the key. Existing worktree `build/` folders stay in place.

- `bs-cargo` uses the checkout containing `--manifest-path` when supplied,
  otherwise the caller's checkout. The suites use their `worktree` argument.
  On main they leave Cargo's configuration in effect. The example above
  keeps suite output separate from Broadsword's managed main artifacts.
- A Cargo `--target-dir DIR` or `--target-dir=DIR` before `--` wins for
  `bs-cargo`. A suite's `target_dir` wins for that suite. Next comes a
  nonempty `CARGO_TARGET_DIR`, then automatic selection. Both wrapper
  test phases use the same target. The wrapper's own `--target` selects
  the usage ledger.
- A target folder belongs to the first checkout that builds into it through
  a chore. The folder's `.worktree` file records the path. Another checkout
  is refused before Cargo runs, because Cargo would reuse the first one's
  binaries and report their results. To hand a folder over, run `touch` on
  every source file in the new checkout, then write its path to `.worktree`.
  Raw Cargo and Cargo's configured default folder are not checked.
- **Before merging K05, unset any shared launcher export** such as
  `CARGO_TARGET_DIR=~/.cache/bs-target-OCIO` and restart affected agents.
  That absolute path sends every inheriting wrapper, suite and raw Cargo
  invocation there unless overridden per call. It defeats both worktree
  defaults. Use `env -u CARGO_TARGET_DIR` for a single automatic invocation.
- Broadsword CLI and MCP jobs ignore the server's inherited
  `CARGO_TARGET_DIR`. Main uses `build_dir` from `broadsword.toml`. Only a
  direct Cargo argv in `run` can specify `--target-dir` before `--`. A task
  can select another target. A conflicting main flag fails before Cargo
  runs. Arbitrary shell commands can change their own output paths.

The chores use `~/.cache/bs-locks/heavy-build.lock`. Broadsword jobs use
`state/build.lock`. These locks are independent. Only Cargo's own locking
serializes Cargo writers from both paths to the same target. The chore log
and `bs-cargo` ledger record the selection. Broadsword records it in the job
record and `scratch/logs/jobs/` log.

Each job checks free space on the root and its selected target volume,
including explicit overrides. Outside jobs, status, watch, cleanup and
resume check the root and managed build volume. Explicit `broadsword cleanup`
lists `~/.cache/bs-target-*` and `<worktrees_dir>/<project>/<id>/build/` with
logical file sizes when available. It leaves those directories intact.
Package cleaning, `cargo sweep` and install provenance apply only to the
managed main build folder. The fresh-clone check also refuses a nonempty
`BROADSWORD_RUN_HOLDS_BUILD_LOCK` because a nested run can deadlock even
when the parent uses a private target.
''']
    stub = ['''# Generated by gen_index.py
from collections.abc import Sequence
from ._common import ChoreResult as ChoreResult, Location
''']
    for name in NAMES:
        fn = getattr(api, name)
        h = fn.CHORE
        module = fn.__module__.split(".")[-1]
        command = "python -m scripts.chores." + module
        if module in ("usage", "suite"):
            command += " " + name
        docs.extend([f"## {h['name']}", "", h["description"], "", h["output"], "",
                     f"CLI `{command}`", ""])
        wrapper = Path(__file__).with_name("bin") / name.replace("_", "-")
        if wrapper.is_file():
            docs.extend([f"Executable `scripts/chores/bin/{wrapper.name}`", ""])
        if h["covers"]:
            docs.extend(["Commands covered " + ", ".join(f"`{cmd}`" for cmd in h["covers"]), ""])
        docs.extend(["| Argument | Type | Default | Meaning |", "|---|---|---|---|"])
        args = []
        for p in h["parameters"]:
            if p["keyword_only"] and "*" not in args:
                args.append("*")
            default = "required" if p["required"] else repr(p["default"])
            kind = p["type"].replace("|", r"\|")
            docs.append(f"| `{p['name']}` | `{kind}` | `{default}` | {p['meaning']} |")
            suffix = "" if p["required"] else " = " + default
            args.append(f"{p['name']}: {p['type']}{suffix}")
        docs.append("")
        stub.append(f"def {name}({', '.join(args)}) -> ChoreResult: ...")
    return {"INDEX.md": "\n".join(docs), "api.pyi": "\n".join(stub) + "\n"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    stale = []
    for name, text in render().items():
        path = Path(__file__).with_name(name)
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
    if stale:
        print("Out of date:", ", ".join(stale))
    return int(bool(stale))


if __name__ == "__main__":
    sys.exit(main())
