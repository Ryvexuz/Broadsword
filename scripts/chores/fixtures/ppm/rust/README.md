# Controlled Rust Test Fixtures (PPM Pilot)

Eight real `cargo test --offline -j 1 --lib` outputs captured from tiny standalone std-only crates built outside the repository (under `/tmp/ppm-fixtures` with shared `CARGO_TARGET_DIR=/tmp/ppm-fixtures/target`, `CARGO_TERM_COLOR=never`, `RUST_BACKTRACE=0`).

## Cases

| Fixture | Exit code | Scenario | Expected summary |
|---|---:|---|---|
| `01_clean.log` | 0 | 2 passing unit tests | `outcome=pass`, `coverage=complete`, 0 failures |
| `02_one_failure.log` | 101 | 1 passing, 1 failing (`tests::beta_fails`) | `outcome=failure`, failing ID `tests::beta_fails` with line refs |
| `03_two_failures.log` | 101 | 1 passing, 2 failing (`tests::beta_fails`, `tests::gamma_fails`) | `outcome=failure`, both failing IDs with line refs |
| `04_compile_error_e0308.log` | 101 | Rust compiler error `error[E0308]: mismatched types` | `outcome=failure` (or `unknown`, never `pass`) |
| `05_ignored_test.log` | 0 | 1 passing, 1 `#[ignore = "requires hardware"]` | `outcome=pass`, `coverage=partial` |
| `06_zero_tests.log` | 0 | Valid crate with 0 `#[test]` functions | `outcome=unknown` (zero tests executed) |
| `07_long_panic.log` | 101 | 1 passing, 1 failing with >25 KB panic output | `outcome=failure`, failing ID `tests::long_panic_test` preserved even when tail-truncated at 20,000 chars |
| `08_passing_rerun.log` | 0 | Passing rerun of `02_one_failure` after fix | `outcome=pass`, `coverage=complete` |

## Regeneration

Create a temporary workspace outside the repo (for example `/tmp/ppm-fixtures`) with a shared `CARGO_TARGET_DIR=/tmp/ppm-fixtures/target`, write each std-only `Cargo.toml` (`edition = "2021"`, zero dependencies) and `src/lib.rs` matching the scenarios above, run:

```bash
CARGO_TARGET_DIR=/tmp/ppm-fixtures/target CARGO_TERM_COLOR=never RUST_BACKTRACE=0 \
  cargo test --offline -j 1 --lib
```

Capture combined stdout+stderr to `<case>.log`, record the exit code and command in `manifest.json`, and remove `/tmp/ppm-fixtures` when done.
