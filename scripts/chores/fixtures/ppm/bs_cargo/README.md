# Real `bs_cargo` Receipt & Phase-Log Fixtures (PPM Pilot)

Four real `bs_cargo` `ChoreResult` receipts (`*.receipt.json`) and their raw phase logs (`*.log`) captured from live `bs_cargo("test", ...)` runs on tiny standalone std-only crates (`--offline -j 1 --lib`) on Linux POSIX (`scripts/chores/cargo.py` + `scripts/chores/locking.py`).

## Why these saved fixtures exist

`scripts/chores/locking.py` (`phase()`) is POSIX-only: it imports `fcntl`, passes lock file descriptors via `subprocess.Popen(..., pass_fds=...)`, and collects child RSS with `os.wait4`. On Windows runners (such as GitHub Actions `python-scripts` on `windows-latest`), `bs_cargo` fails at phase setup with `exit_code = 125` (`No module named 'fcntl'`).

Committing real captured `bs_cargo` receipts alongside their raw phase logs lets `scripts/chores/test_failure_summary_chore.py` verify real `bs_cargo` compile (`--no-run`) vs `run` receipt parsing, chore API, CLI, and contradiction handling on every OS (including Windows) without skipping tests, while POSIX runners also run live `bs_cargo` invocations.

## Cases

| Fixture | `ok` | `counts` | Scenario |
|---|---|---|---|
| `01_clean.receipt.json` / `01_clean.log` | `true` | `{"phases": 2, "exit_code": 0}` | Clean 2-phase `bs_cargo test` (`compile --no-run` + `run`) |
| `02_no_run.receipt.json` / `02_no_run.log` | `true` | `{"phases": 1, "exit_code": 0}` | Compile-only 1-phase `bs_cargo test --no-run` (`locked`) |
| `03_failing_test.receipt.json` / `03_failing_test.log` | `false` | `{"phases": 2, "exit_code": 101}` | Failing 2-phase `bs_cargo test` (`compile` exit 0, `run` exit 101) |
| `04_compile_error_e0308.receipt.json` / `04_compile_error_e0308.log` | `false` | `{"phases": 1, "exit_code": 101}` | Compile error 1-phase `bs_cargo test` (`error[E0308]`, `compile` exit 101) |
