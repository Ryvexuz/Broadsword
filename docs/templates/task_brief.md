# Brief: <task-id> <short title>

**Board:**
Title: `<task-id>: <short title>`
Project: `<project>`
Risk: high
Model: gpt high
Prerequisites: none
Claims: `path/to/primary_file.rs`, `path/to/test_file.rs`

**Requirements:**
- Acceptance criteria: implement `<exact behavior>` behind `<existing interface>` without tautological tests or `unwrap_or_default()` masking.
- Negative & adversarial probes: reject `<malformed, non-finite, or unauthorized input>` fail-closed (`test_negative_control`, `test_adversarial_probe`).
- Comparator baseline (if perf, optimization, or accuracy claim): benchmark against `<strong comparator>` on matched work and precision; report all losing cases and headroom CV.
- Raw evidence & independent review: emit `broadsword-evidence-v1` JSON with exact SHAs, counts (`0` skips), artifact hashes, and independent reproduction.

**Hard cases:**
1. Negative control fails closed: `test_negative_control`
2. Adversarial input rejected without fallback: `test_adversarial_probe`

**Done check:**
1. `cargo test --locked -p <crate> -- test_negative_control test_adversarial_probe` passes (`ignored == 0`, `failed == 0`).
2. `python -I -B scripts/brief_lint.py --strict-verification --max-lines 30 --max-bullets 8 --max-files 2 --max-done-lines 10 --min-hard-cases 2 <brief.md>` passes.
3. `python -I -B scripts/brief_lint.py --verify-evidence <evidence.json>` passes (`broadsword-evidence-v1`).
