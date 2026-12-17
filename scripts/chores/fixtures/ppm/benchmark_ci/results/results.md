# PPM Pilot Piece 3 Benchmark Results

- **Benchmark version:** `1.0.0` (`test.failure_summary` v`1.0.0`)
- **Corpus:** 11 unseen `Ryvexuz/Broadsword` CI runs (30 jobs: 9 failed, 21 passing), strictly disjoint from the 11 runs in `scripts/chores/fixtures/ppm/ci/`.
- **Tokenizer:** `chars_div_4_ceil` (`o200k_base_exact=False`).
- **Cost unit:** `payload_tokens (chars_div_4_ceil)` (no paid model calls executed; model input/cached/output tokens are recorded as `null`/unknown in pilot accounting records, never `0`).
- **Latency sampling:** cold = fresh Python process including imports, gzip read, normalization, parsing, and JSON serialization (2 pass(es) x 30 jobs per path); warm = repeated in-process over preloaded logs (30 passes x 30 jobs per path).

## Identical Diagnosis-Correctness Rule

Applied identically to all three paths: a job diagnosis is `correct` iff (1) `reported_outcome` matches the GitHub job conclusion / exit status (`failure` when `conclusion != 'success'` or `exit_code != 0`, else `pass`) **and** (2) for failed jobs, every ground-truth failing test ID or Rust compiler error code in `expected_failure_ids` is present in `reported_failure_ids`.

## Per-Path Summary

| Path | Correct | Missed failures | False passes | Payload tokens (total) | Cost / correct diag (payload tok) | Cold p50 (ms) | Cold p95 (ms) | Warm p50 (ms) | Warm p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `current_agent` | 29/30 | 1 | 0 | 84,993 | 2930.8 | 84.10 | 90.96 | 0.266 | 1.423 |
| `one_off_parser` | 27/30 | 3 | 0 | 7,993 | 296.0 | 57.21 | 61.91 | 0.062 | 0.646 |
| `test_failure_summary` | 30/30 | 0 | 0 | 5,037 | 167.9 | 58.66 | 67.52 | 0.309 | 3.526 |

## Secondary Payload Size Breakdown

- Full normalized test-step logs (all 30 jobs): **213,270** `chars_div_4_ceil` tokens.
- Path (a) compact counts receipt only (status check; 0 multi-failure ID sets): **1,234** tokens.
- Path (a) bridge 20,000-char tail only: **83,760** tokens.
- Path (a) smart follow-up (compact receipt on passing jobs + tail only on failed jobs): **29,019** tokens (still misses 13/18 failure IDs on `49548188925`).
- Path (c) compact `test.failure_summary` receipt (primary): **5,037** tokens (**97.64%** less than full logs, **94.07%** less than Path (a)).
- Path (c) full `summarize_test_output()` JSON (written to local `log_path`, including all per-suite details): **29,565** tokens.

## Failed Jobs Breakdown (9 Failed Jobs Across 8 Unseen Runs)

| Run | Lane | Exit | Ground-truth IDs | `current_agent` | `one_off_parser` | `test_failure_summary` |
|---|---|---:|---:|---|---|---|
| `49688210506` | `python-scripts` | 1 | 1 | PASS (failure, 1/1 IDs) | PASS (failure, 1/1 IDs) | PASS (failure, 1/1 IDs) |
| `49687117329` | `python-scripts` | 1 | 1 | PASS (failure, 1/1 IDs) | PASS (failure, 1/1 IDs) | PASS (failure, 1/1 IDs) |
| `49582414995` | `python-scripts` | 1 | 1 | PASS (failure, 1/1 IDs) | PASS (failure, 1/1 IDs) | PASS (failure, 1/1 IDs) |
| `49573869987` | `python-scripts` | 1 | 1 | PASS (failure, 1/1 IDs) | PASS (failure, 1/1 IDs) | PASS (failure, 1/1 IDs) |
| `49548188925` | `python-scripts` | 1 | 18 | MISS (failure, 5/18 IDs) | PASS (failure, 18/18 IDs) | PASS (failure, 18/18 IDs) |
| `49948309339` | `linux` | 101 | 1 | PASS (failure, 1/1 IDs) | MISS (failure, 0/1 IDs) | PASS (failure, 1/1 IDs) |
| `49948309339` | `python-scripts` | 1 | 1 | PASS (failure, 1/1 IDs) | PASS (failure, 1/1 IDs) | PASS (failure, 1/1 IDs) |
| `46800218438` | `build-test` | 1 | 5 | PASS (failure, 5/5 IDs) | MISS (failure, 0/5 IDs) | PASS (failure, 5/5 IDs) |
| `46740943708` | `build-test` | 1 | 2 | PASS (failure, 2/2 IDs) | MISS (unknown, 0/2 IDs) | PASS (failure, 2/2 IDs) |

## Limitations

- No paid model calls were executed (no claude -p / agy -p / OpenAI API calls). For Path (a) (current_agent), we measured the exact payload handed to the agent (compact counts/error receipt + 20,000-character bridge tail) and whether that payload contains the evidence required for a correct diagnosis (outcome and all failing IDs visible). Model input/cached/output tokens and USD spend are recorded as null (unknown), never 0.
- Payload token counts use `chars_div_4_ceil` because neither Python `tiktoken` nor Node `js-tiktoken` is installed locally (on the 33 PPM1 CI logs, `chars_div_4_ceil` tracked `o200k_base` within 3.5% on full logs and 4.5% on 20k tails).
- Cost per correct diagnosis uses payload tokens as the cost unit (total payload tokens across all 30 job attempts divided by correct diagnoses). It excludes model turns, prompt caching, reasoning tokens, human review, and follow-up excerpt fetches.
- Cold latency measures end-to-end fresh Python process execution (`python -B -m scripts.chores.ppm_benchmark --cold-worker ...`), including interpreter startup, chore module imports, gzip decompression, normalization, parsing, and JSON serialization (`one_off_parser` shares the worker's chore imports with `test_failure_summary`, while `current_agent` additionally imports `clients.openai_mcp`). Warm latency measures repeated in-process normalization, parsing, and serialization over preloaded text.
- Rust `cargo test` jobs pass the repository's 23-suite expected inventory to `test.failure_summary` so passing runs verify suite completeness rather than returning `unknown` (`rust_inventory_unchecked`); failed Rust jobs still return `failure` even when stopped early before all suites run.
