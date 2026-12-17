# Unseen Real CI Benchmark Fixtures (PPM Pilot Piece 3)

Captured from 11 real `Ryvexuz/Broadsword` GitHub Actions runs that are **disjoint** from all 11 runs in `scripts/chores/fixtures/ppm/ci/` (`49478411107`, `49732893098`, `49744133914`, `49751187419`, `49753480748`, `49756054707`, `49759884360`, `49762910591`, `49767653884`, `49771267011`, `49774659395`).

## Corpus Composition (11 Runs, 30 Jobs, ~261 KiB gzipped)

### Unseen Failed Runs (8 runs, 21 jobs: 9 failed + 12 passing sibling jobs)
- `49688210506` (`linux/astra/CH3b-r`, 3 jobs): `python-scripts` failed (1 unittest failure: `test_archive_and_retry`).
- `49687117329` (`linux/astra/CH1-r`, 3 jobs): `python-scripts` failed (1 unittest failure: `test_archive_and_retry`).
- `49582414995` (`main`, 3 jobs): `python-scripts` failed (1 unittest failure: `test_forge_mirror_in_sync`).
- `49573869987` (`linux/broadsword/pin-af8bd88b`, 3 jobs): `python-scripts` failed (1 unittest failure: `test_forge_mirror_in_sync`).
- `49548188925` (`linux/astra/AS-B-r`, 3 jobs): `python-scripts` failed with 18 diagnostics (8 failures + 10 errors; 61.7 KB log exceeding the 20,000-char bridge tail).
- `49948309339` (`linux/neon/PPM1-r`, 4 jobs): both `linux` (`Test broadsword`, 1 Rust test failure: `cancellation::k02_buffered_cancel_beats_handoff_after_active_cancellation`, exit 101) and `python-scripts` (1 unittest failure: `test_real_bs_cargo_receipts_compile_vs_run_and_cli`, exit 1) failed; `build-test` and `python-clients` passed.
- `46800218438` (`main`, 1 job): `build-test` failed in `Test` with 5 failing Rust integration tests (exit 1).
- `46740943708` (`cursor/windows-running-exe-d933`, 1 job): `build-test` failed in `Build` with Rust compiler errors (`error[E0364]` and `error[E0603]`, exit 1).

### Unseen Successful Runs (3 runs, 9 passing jobs)
- `49817482573` (`main`, `6a88454`, 3 jobs): `build-test`, `python-clients`, `python-scripts` all passed.
- `49773211369` (`main`, `063b1db`, 3 jobs): `build-test`, `python-clients`, `python-scripts` all passed.
- `49766050307` (`main`, `d56f6f0`, 3 jobs): `build-test`, `python-clients`, `python-scripts` all passed.

## Extraction & Sanitization

Each `.log.gz` contains the target test step (or failing `cargo build` step for `46740943708`) extracted from after its setup `##[group]Run ...` / `##[endgroup]` header through the line before post-job cleanup, retaining Actions timestamps so normalization (`normalize_lines`) runs end-to-end. All 30 logs were scanned for secret/credential patterns (0 hits). `manifest.json` records run ID, attempt, head SHA, head branch, split, job ID, job name, lane, step command, GitHub conclusion, exit code, fixture filename, ground-truth `expected_failure_ids`, and `expected_suites` (for Rust `cargo test` jobs).
