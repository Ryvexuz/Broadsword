# Progress

Rewritten 2026-12-01 for the agent-layer slice. The previous snapshot (timeline, same day) is in git history.

## Working

- Node 5.3 has a headless agent session in crash-sim, commit `b9474bf` on branch `cursor/agent-sim-api-358c`. Pull request: https://github.com/Ryvexuz/crash-sim/pull/23. It is not merged.
- `crash-sim agent` is JSON-RPC over stdio. `crash-sim agent --mcp` exposes `scenario_describe`, `sim_run`, `results_read`, `compare_reference`, and `compare_runs`. The contract is `docs/AGENT.md` in that repo, and the note here is `docs/nodes/5.3.md`.
- On Linux, Rust 1.100.1: `cargo test --test agent` 15 passed, `cargo test --lib agent::tests` 1 passed.
- The cube CSV from `sim_run` matches the library `to_csv` for the same `Config`. Comparing `validation/test-a.pulse.csv` with itself scores pass with errors of 0. No Stage 6 margin literal was changed.

## Unfinished

- Node 5.3 is not done. An agent still cannot build a playable level. Wheels, the CFC pulse report, and the rapier solver are not behind these tools.
- The crash-sim pull request needs an independent review. Do not merge it from this session.
- Node 1.8 (timeline) and node 2.5 (graphics v2) are still the previous sessions' open branches. This session did not merge them.

## Failed

- The first push to crash-sim was rejected (403, `cursor[bot]`). Access to `Ryvexuz/crash-sim` was granted and the retry pushed `cursor/agent-sim-api-358c`.
- `cargo fmt` was invoked in a way that reformatted unrelated crash-sim files. Those edits were reverted before the commit. The commit touches the agent session, its tests, the lockfile, and the README section only.

## Next step

Review https://github.com/Ryvexuz/crash-sim/pull/23. Do not merge until that review approves. The file to resume from is `src/agent/mod.rs` in crash-sim at `b9474bf`.
