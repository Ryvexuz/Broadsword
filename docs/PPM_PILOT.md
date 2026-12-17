# BROADSWORD Permanent Procedural Memory (PPM) pilot

**Start with shared test evidence.** Pilot one read-only procedure, `test.failure_summary`, that answers “What failed in this run, and where is the evidence?” Keep the existing short summary for a status check. Build the failure index once per run and let a fresh agent retrieve selected evidence without reading the whole log.

This is a proposal for an opt-in experiment. It leaves builds, CI, permissions, reviewer decisions and Forge unchanged.

## Why start with test results?

In [one failed job](https://github.com/Ryvexuz/Broadsword/actions/runs/49478411107/job/152315582581), Python reported eight failures and ten errors. The last 20,000 characters showed only four of the 18 diagnostic headings. A 400-token report retained all 18 identifiers with line references. BROADSWORD's count parser already found all 18 in aggregate.

Across 33 jobs, adding those references and flagging partial coverage cost only **80 more tokens** than a compact rendering of the existing counts. The advantage is most useful to an agent diagnosing a failure. An agent checking CI status can already get a cheap answer.

### Offline replay

Tested [Broadsword 2f1e253](https://github.com/Ryvexuz/Broadsword/tree/2f1e2539bd737097ab5bb5882268f3016526b6db) with the CI-pinned [Forge 8108fb8](https://github.com/Ryvexuz/forge/tree/8108fb8e9b5250050e32598978292827b266be91). The replay covered all three test jobs in each of 11 Actions runs. Counts are totals across jobs, with each payload tokenized separately using `o200k_base` and `js-tiktoken` 1.0.21.

| Input to the agent | Rust | Python clients | Python scripts | Total |
|---|---:|---:|---:|---:|
| Full test-step output | 193,104 | 5,170 | 35,715 | 233,989 |
| Last 20,000 characters with the bridge's truncation notice | 58,367 | 5,170 | 28,503 | 92,040 |
| Simple filter for summaries, skips and failure headings | 11,108 | 198 | 726 | 12,032 |
| Existing parser counts, job, lane and error as compact JSON | 396 | 407 | 414 | 1,217 |
| Proposed summary with failure references | 330 | 297 | 670 | 1,297 |

The proposed report used **99.45% less context** than full output and **98.59% less** than the simulated bridge tail. The Rust jobs alone saved 99.83% against full output. A line filter was cheaper on the short Python client logs. On a separate local 273-test Rust run, `bs_cargo` already returned a 93-token receipt for a 9,153-token log.

| Follow-up behavior across the same 33 jobs | Total tokens |
|---|---:|
| Existing counts plus filtered headings and summaries for the failed job | 1,763 |
| Proposed summaries plus four lines for each of the 18 diagnostics | 2,621 |
| Proposed summaries plus the entire failed test step | 13,687 |

The last case still saved 94.15% against full output. These are payload measurements. They exclude model turns, cached pricing, computation, maintenance, and time to resolve a failure. The raw log comparison overstates the opportunity wherever agents already use short receipts. [Cloudflare's 99.9%](https://blog.cloudflare.com/code-mode-mcp/) describes API tool definitions. Project-wide cost savings remain unmeasured.

### What the checks found

- **CI replay.** The parser found the one failed job. It flagged partial coverage in the 32 successful jobs. Python reported skips, and each Rust job printed five explicit skip notices despite zero ignored tests in its totals. Success and complete coverage need separate fields. Only one historical job failed, so the sample gives limited evidence about failure detection.
- **Ordering.** Two logs printed the next Cargo heading before the previous result. The first parser returned unknown for both. The revised parser checks the expected suite inventory and groups events by libtest's `running N tests` lines. It matched all 12 subsequent held-out jobs, which were all successful. Their output fell from 81,451 to 336 tokens.
- **Controlled Rust runs.** Eight locally compiled fixtures covered a clean run, one and two failures, compiler error E0308, an ignored test, zero tests, a long panic and a passing rerun. The evaluator preserved the failing test IDs, labeled the ignored run partial and returned unknown for zero tests. The `BROADSWORD-PPM.zip` prototype's line counter reported zero errors on all three failing test executions. It also counted an error printed by a test fixture in all 11 successful Rust CI jobs.
- **Damaged or conflicting evidence.** Of 850 challenge inputs, 237 returned failure and 613 unknown. None returned pass. These are related variations on a limited set of jobs.
- **Latency.** Across 30 passes over 33 preloaded logs, local parsing and JSON serialization took 0.076 ms median and 4.97 ms p95, up from 0.070 and 0.71 ms for the existing count parser. This excludes startup and storage.
- **Registry.** The standalone PPM demo and handoff test passed. Ten workers made 100 submissions of five logs, each with LF and CRLF variants. The registry counted five distinct contents. One of ten competing approvals succeeded. Forty fresh processes recorded 40 uses. A separate negative control also qualified five unrelated text strings from one label, then accepted a second self-reported reviewer label. This disqualifies the ZIP's approval scheme for automatic use.

## Pilot design

1. **Measure the existing path.** Use [usage and repeat reports](../scripts/chores/INDEX.md) to find jobs where agents actually reread output. Establish a baseline with [CI status](../scripts/chores/ci.py), [Cargo receipts](../scripts/chores/cargo.py) and [verification counts](../scripts/verify_swarm.py). Record the task, run, attempt, uncached and cached input tokens, output, retries, wall time and whether the diagnosis was correct. Leave unavailable counters unknown.
2. **Index locally in observation mode.** Reuse the count parser and capture failure headings before the [bridge truncates output](../clients/openai_mcp.py). Store the project, revision, run and attempt, immutable procedure version, input digest and offsets into sanitized local evidence. Keep raw source, credentials and logs out of shared records. Record the process outcome separately from coverage, test counts, failed IDs and skip notices. Keep the previous failure visible after a successful retry.
3. **Check completeness.** Compare actual exit status, expected suite inventory, event totals, completion markers and the transport's truncation flag. Give known failures precedence. Return unknown for missing, contradictory or unsupported evidence. Require a fresh check when the source, configuration, toolchain, procedure or evidence changes. A summary never authorizes a merge or replaces a required test.
4. **Reuse through existing tools.** Start with direct, scoped lookup by run ID. Give another authorized agent a short receipt and expandable failure references. Check access again before returning excerpts. Keep the underlying artifact local and respect the existing disk floor and cleanup policy. Expired evidence requires revalidation. Do not add an arbitrary code executor.
5. **Qualify the procedure.** Use three distinct correct examples for nomination and five for review eligibility only. Count distinct runs after deduplicating retries. Include successful diagnoses of failed builds. Require an independently authenticated review against unseen failures, partial runs and reruns. Pin approved versions. Test cross-project denial, restart, revocation and rollback to the existing receipt.
6. **Decide on expansion.** Replay the same unseen work using the current agent, a small one-off parser and the shared procedure. Then shadow consenting live jobs. Divide the cost of all attempts by the number of correct diagnoses. Also track cost per accepted change. Include discovery, rereads, human review and maintenance. Report p50 and p95 latency for cold and warm runs. Expand only if the shared path beats the cheaper baseline with no missed failures or false passes on held-out cases. Otherwise keep the simpler path.

## Tool discovery is a separate experiment

The built CLI listed 28 tools. The default OpenAI bridge offered 11, matching the earlier reconstruction exactly. Those definitions used 4,740 tokens. Two proposed search and run definitions used 188 before any lookup. In a modeled exchange with one exact lookup, returning its full function schema and retaining it through the next turn, the average saving was 84% across the 11 tools. The model receives the two small definitions three times and the lookup exchange twice, compared with the default list twice. It excludes common messages and actual model output.

For a known test task, two requests with `--allow test` used 2,018 schema tokens versus 2,672 for the modeled discovery path. Requesting all 11 definitions through lookup also lost to the default. Prefer the existing allowlist for known work. The [Codex coder](../clients/codex_coder.py) already has a three-tool boundary. Leave it intact.

## Replay notes

- [Failed workflow](https://github.com/Ryvexuz/Broadsword/actions/runs/49478411107) plus development runs `49756054707`, `49759884360`, `49762910591`, `49767653884`, `49771267011` and `49774659395`. Held-out runs were `49732893098`, `49744133914`, `49751187419` and `49753480748`. These are related snapshots of the same suites. Actions logs can expire.
- For each job, take the test step after its setup group through the line before post-job cleanup. Remove Actions timestamps, carriage returns and ANSI color codes. Compare the full text, `truncate_tail(text, 20000)`, and lines beginning with `test result:`, `ERROR:`, `FAIL:`, `Ran `, `OK (`, `FAILED (` or `SKIPPED `. Call `parse_test_counts` with known ignores allowed for the count comparison. Render compact JSON with job ID and lane. For failure references use one-based normalized step lines. Compare with GitHub conclusions after parsing.
- Challenge cases comprised 253 single missing Rust summaries, 242 early stops, 231 single test outcomes changed to FAILED with unchanged totals, 88 damaged Python reports, 16 exit or transport inconsistencies and 20 focused cases including duplicates and mixed attempts.
- Local checks passed on Linux with Rust 1.100.0 and Python 3.12.14. They covered 273 library tests, 24 verification tests, 56 OpenAI MCP tests against the local server, and 17 CI, usage, repeat and scoreboard tests. No paid model calls or live development swarm were used. The experimental parser and test logs were kept outside the repository.
