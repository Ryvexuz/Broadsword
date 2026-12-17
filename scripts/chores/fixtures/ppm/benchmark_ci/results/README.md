# Rerunning the PPM Pilot Piece 3 Benchmark

This directory stores the committed benchmark artifacts produced from the 30 unseen real CI jobs (11 `Ryvexuz/Broadsword` runs) in `scripts/chores/fixtures/ppm/benchmark_ci/`:

- `results.json` — full structured benchmark output (per-path summaries, per-job provenance with procedure version, `input_sha256`, and 1-based evidence offsets, payload token/char/byte metrics, cold and warm p50/p95 latencies, and combined pilot accounting).
- `results.md` — human-readable Markdown summary table, failed-job breakdown, and limitations.
- `accounting.jsonl` — 90 deduplicated per-job PPM pilot accounting records (30 unseen jobs x 3 paths), directly consumable by `scripts.chores.pilot_accounting`.

## How to Rerun

### Read-only run (writes only to `~/.cache/bs-chores/logs` or `--log-dir`)
```bash
python3 -B -m scripts.chores.ppm_benchmark --warm-passes 30 --cold-passes 2
```

### Regenerate exported JSON, Markdown, and accounting JSONL
```bash
python3 -B -m scripts.chores.ppm_benchmark \
  --warm-passes 30 \
  --cold-passes 2 \
  --output-dir scripts/chores/fixtures/ppm/benchmark_ci/results
```

### Fast warm-only run (skips fresh-process cold latency subprocesses)
```bash
python3 -B -m scripts.chores.ppm_benchmark --warm-passes 20 --cold-passes 0
```

### Summarize `accounting.jsonl` with piece 2's accounting chore
```bash
python3 -B -m scripts.chores.pilot_accounting \
  scripts/chores/fixtures/ppm/benchmark_ci/results/accounting.jsonl
```

### Tokenizer selection
- Default `--tokenizer auto` uses local `tiktoken` (`o200k_base`) if installed, otherwise falls back deterministically to `chars_div_4_ceil` (`ceil(len(text) / 4)`).
- Pass `--tokenizer chars_div_4_ceil` or `--tokenizer o200k_base` to pin a specific measure.
