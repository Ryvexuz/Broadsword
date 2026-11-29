# In-force register (BRIEF.md check 27; keeper copies the auditor's table here)

First table: audit-20261126-rca.md section 9 (2026-11-26 08:25Z).


| Item | Task / commit | Evidence checked | Status | Owner | Due |
|---|---|---|---|---|---|
| 11-22 split plan, src parts sp00-sp66 | 26 briefs / 52d3461ef ... b417768c9 | child files on main | LIVE (26/26) | - | - |
| queue-split test stages 5-8 | docs/queue-split.md | no tests/queue/ dir | MISSING | MAIN | pause, batch 1 |
| Hotspot report R3/R6 | 2f0a64e7a scripts/hotspots.py | no caller in tick/audit BRIEF/brief_lint | MERGED-NOT-LIVE | keeper | 12:00Z |
| brief_preflight B1-B4 | e5cfd44b7 | called only from brief_lint.py:94 when run by hand; start-gate reverted | PARTIAL | keeper | after start-gate |
| auto_agent.py (overdue audit/batch start) | 88e27d655, 4c1d41042 | no call in scratch/tick.ps1; audits still started by hand (log 05:59Z, 08:07Z) | MERGED-NOT-LIVE | MAIN (tick line) | 10:00Z |
| rule_check | dfbdb7a | scratch/tick.ps1:22; "RULE BROKEN" 03:49Z | LIVE | - | - |
| rules-fix-1 | 719d6ce94 | train 075037, main check pending | MERGED, check pending | MAIN | 09:00Z |
| Tracked tick.ps1 | t-20261121-201016 | live tick is scratch/tick.ps1 (untracked, wipeable); the copies differ in 15+ lines | MERGED-NOT-LIVE | MAIN | pause |
| Tracked slot_check.py (+claim-blame-1 be6c4b115) | scripts/slot_check.py | tick runs scratch/slot_check.py; the files differ | MERGED-NOT-LIVE (scratch copy LIVE) | MAIN | pause |
| drivers-1 | 8028ed0c9 | tick line 7 still calls scratch/start-driver.ps1 | MERGED-NOT-LIVE | MAIN | after main check |
| Watchdog / wake restart | - | wake_watcher heartbeat last_run None (audit 0559) | MISSING | MAIN | pause |
| orch-deadman | 020338 (running) | not on main | NOT MERGED | MAIN | after pause |
| coded-wait, start-gate, lint-r12, preflight-fix, test_parallel_binaries trial | reverted 5d2529499 | re-queued (074445-074457) / start-gate held | REVERTED | MAIN | after F5 |
| low-adv-1b | f4741019e | ships "off" by design | MERGED (off) | - | - |
| Board archive | a49f76854 | no tick or orchestrator caller for `task archive` | MERGED-NOT-LIVE | MAIN | pause |
| flake-1 rerun verdict module | 258a618c2 | `mod flake;` main.rs:26, no `flake::` use | MERGED-NOT-LIVE (wiring task not merged) | keeper | after pause |
| ready-52 flaky reruns | reverted bfd1ef605 (11-25) | - | REVERTED | - | - |
| stale_claims.py | 2205864ca | no caller | MERGED-NOT-LIVE | MAIN | 12:00Z |
| main-check plan | 8b429c1bd part 1 | postcheck.rs:71 decision only; part 2 234406 check_failed | PARTIAL (1 of 2) | MAIN | after pause |
| gha-1 gh_verify | 180658 | entry stale; not on main | NOT MERGED | MAIN | - |
| NEW-KEY / SCRIPT-KEY rules | text: state/process/script-key-rule.md | enforcer lint-r12 reverted | NOT IN FORCE (a wish) | keeper | replace via F3 |
| tpl-newfile (R4) | 6c36a3e70 | templates carry the rule | LIVE | - | - |
| retro-rows-1125 | 8e2e1fc70 | batch 9: 9 rows fail ledger_check | PARTIAL | keeper | 12:00Z |
| auto-install task | scheduled 18:04Z | INSTALL-EXE 22:36:08Z | LIVE | - | - |
| baselines.py / heartbeats.py | state/staging (untracked) | called each tick; heartbeats.json | LIVE, outside Git | MAIN | track in pause |
| lockprio-1, merge_train_lanes 1, py-glob | 063719, -, 032333 | open / not applied / open | NOT STARTED | MAIN | pause |

**Count: 10 items merged but not live or only partly live** (8 MERGED-NOT-LIVE + 2 PARTIAL). Besides those: 5 reverted, 3 not merged, 2 missing, 1 rule in text only.

**Why it keeps happening:**
1. A task counts as done at merge. The wiring is a separate hand step for MAIN or a "part 2" that is never boarded.
2. The live tick, slot_check, auto_start, start-driver, heartbeats and baselines run from untracked copies in scratch/ and state/staging/, so a merged change does not reach the running system.
3. Audit check 16 looked only at its own window, so an item that was not live dropped out after one audit.

**Proposed definition of done for process work:** "merged, and confirmed in force". The task is closed only when its in-force row shows LIVE evidence (caller file:line on main, plus a log line or heartbeat within 3 h after the merge). A task that ships "off" is closed as OFF-BY-DESIGN, with its switch named. The tick must run tracked files only: scratch copies are retired in the pause.

## Table from audit-20261126-1138.md (2026-11-26 11:3xZ)

| Item | Task / commit | Evidence checked 11:3xZ | Status | Owner | Due |
|---|---|---|---|---|---|
| T000 full split pass S1-S7 (11 tasks) | see extra f | 0 of 11 merged; S3a rejected q-094541 | PARTIAL 0/11 | MAIN | pause |
| queue-split test stages 5-8 | docs/queue-split.md -> S2a-d | `git ls-tree main crates/broadsword/tests/` has no queue/ dir | MISSING (S2a-d boarded) | MAIN | pause |
| Hotspot report | 2f0a64e7a scripts/hotspots.py | no caller (grep tick, BRIEF, lint); state/hotspots.tsv missing | MERGED-NOT-LIVE | keeper | 12:00Z |
| brief_preflight B1-B4 + preflight-fix | e5cfd44b7, 19da062e6 (11:03Z) | caller only brief_lint.py:94, run by hand; start-gate not re-queued | PARTIAL, main check pending | keeper | after start-gate |
| auto_agent.py | 88e27d655, 4c1d41042 | `grep auto_agent scratch/tick.ps1` empty | MERGED-NOT-LIVE, **PAST DUE** (10:00Z) | LAZLO yes (T154, paid runs) | - |
| rule_check | dfbdb7a | scratch/tick.ps1:22; last "RULE BROKEN" 03:49Z (prints only on change) | LIVE | - | - |
| rules-fix-1 | 719d6ce94 reverted by dcbae29ed | task 041530 running, no entry since 09:26Z (slot_check FAILED ENTRY) | REVERTED, idle, **PAST DUE** (09:00Z) | MAIN | now |
| Tracked tick.ps1 | t-20261121-201016 | scratch vs scripts copy differ by 20 diff lines | MERGED-NOT-LIVE | LAZLO yes (T166) | - |
| Tracked slot_check.py | scripts/slot_check.py | differ by 321 diff lines; tick runs the scratch copy | MERGED-NOT-LIVE | LAZLO yes (T166) | - |
| drivers-1 | 8028ed0c9 reverted; fr2 981f56be4 at q-102716 | tick.ps1:7 still calls scratch/start-driver.ps1 | NOT MERGED, **PAST DUE** | MAIN | next train |
| Watchdog / wake_watcher | - | heartbeats wake_watcher last_run None | MISSING | MAIN | pause |
| orch-deadman | 020338 running | not on main | NOT MERGED | MAIN | after pause |
| coded-wait 032331, lint-r12 202644, test_parallel_binaries 215132, verify-prompt-tracked 070141 | reverted 5d2529499 / dcbae29ed | rebased, entries cancelled 09:25-09:26Z, not re-queued (2 h 12 min) | REVERTED, idle | MAIN | now |
| start-gate | 032331-2 | held for a fix round (q-041415 merged_check_failed) | REVERTED | MAIN | after lint-r12 |
| low-adv-1b | 202457 at q-092650 | reverted dcbae29ed; ships off | NOT MERGED (off by design) | MAIN | next train |
| Board archive | 090426 at q-093851 | a49f76854 reverted dcbae29ed | NOT MERGED | MAIN | next train |
| flake-1 rerun module | 258a618c2 | `git grep "flake::" main -- src` empty | MERGED-NOT-LIVE | keeper | after pause |
| stale_claims.py | 2205864ca | no caller in tick or slot_check | MERGED-NOT-LIVE | MAIN | 12:00Z |
| main-check plan | 8b429c1bd; part 2 234406 at q-112550 | postcheck.rs decision only | PARTIAL 1/2 | MAIN | after 043102 |
| gha-1 gh_verify | 0b8988e89, 5c8c1c085 (11:03Z) | no caller (grep); CI heartbeats overdue; billing T170 | MERGED-NOT-LIVE, check pending | MAIN | - |
| bs-prequeue (verifier = targeted + clippy) | 5ce286174, 867ec0973 (11:03Z) | templates/verifier-prompt.md read when used | MERGED, check pending | MAIN | 12:00Z |
| GPT coder "reads allowed" | e99c3c0d4, 402ad021b (11:03Z) | templates/coder-prompt-codex.md | MERGED, check pending | MAIN | 12:00Z |
| fast-off-bs (merge_fast_tests "") | 090507 at q-092454 | board title says "+mcp" but the diff sets ""; T169 also says mcp | NOT MERGED (record drift) | MAIN | next train |
| lockprio-1 / lockrefuse-1 / trainpy-1 / flake-wtgate / py-glob | 063719 / 084148 / 092003 / 094355 / 032333 | open; held by 094322, 202457+234406, nothing (free), 090426, - | NOT STARTED | MAIN | pause |
| merge_train_lanes 1 stopgap | - | broadsword.toml:75 = 2 | NOT APPLIED | MAIN | - |
| NEW-KEY / SCRIPT-KEY rules | state/process/script-key-rule.md | enforcer lint-r12 reverted | NOT IN FORCE | keeper | via F3 |
| retro-rows-1125 | 8e2e1fc70 | 9 rows fail ledger_check (batch 9) | PARTIAL | keeper | 12:00Z |
| auto-install | scheduled task | auto_install_task ran 11:05:56Z, but exe_install 778 min overdue; exe from 22:36Z with 10 driver commits after it | PARTIAL (runs, never installs) **PAST DUE** | MAIN | now |
| baselines.py / heartbeats.py | state/staging (untracked) | heartbeats.json fresh | LIVE, outside Git | MAIN | T166 |
| tpl-newfile R4 | 6c36a3e70 | in templates | LIVE | - | - |
| In-force register / TODO list | in-force.md, TODO.md | both exist; state/TODO-done.md missing | LIVE / PARTIAL | keeper | - |
Rows that leave the table: 11-22 split plan sp00-sp66 (LIVE 26/26, rca), ready-52 (REVERTED 11-25, dropped).
**Count: 31 rows. 4 LIVE, 1 LIVE/PARTIAL, 26 not LIVE: 6 MERGED-NOT-LIVE, 4 PARTIAL, 3 merged with the main check pending, 10 reverted / not merged / not started / not applied, 2 MISSING, 1 not in force. Merged-not-live or partial: 10 (6 + 4), unchanged from the rca's 10. Past due: 4 (auto_agent, rules-fix-1, drivers-1, auto-install).**


## Table from audit-20261126-1450.md (2026-11-26 14:45Z)

| Item | Task / commit | Evidence 14:4xZ | Status | Owner | Due |
|---|---|---|---|---|---|
| T000 split S2a-d, S3a/b, S4a/b, S5, S6, S7 | see extra f | 0 of 11 merged | PARTIAL 0/11 | MAIN | pause |
| queue-split test stages | S2a-d | no tests/queue/ on main | MISSING | MAIN | after 043102 |
| Hotspot report | 2f0a64e7a | no caller | MERGED-NOT-LIVE **PAST DUE** (12:00Z) | keeper | - |
| brief_preflight B1-B4 / preflight-fix | e5cfd44b7 / 19da062e6 reverted 435337fd2 | brief_lint.py:94 by hand; 024429 held | PARTIAL | keeper | after hold |
| auto_agent.py | 88e27d655 | not in scratch/tick.ps1 | MERGED-NOT-LIVE **PAST DUE** | LAZLO T154 | - |
| rule_check | dfbdb7a | scratch/tick.ps1:22 | LIVE | - | - |
| rules-fix-1 / coded-wait / lint-r12 / test_parallel trial / verify-prompt-tracked | 041530 032331 202644 215132 070141 | held re-apply, no entry 2 h 56 min | REVERTED, held **PAST DUE** | MAIN | now |
| gha-1 / bs-prequeue / GPT reads-allowed | 180658 181320 074712; reverted 435337fd2 (flake) | held re-apply | REVERTED, held **PAST DUE** (12:00Z) | MAIN | now |
| Tracked tick.ps1 / slot_check.py | scripts/ copies | tick runs scratch copies | MERGED-NOT-LIVE | LAZLO T166 | - |
| drivers-1 | 063718 q-102716 | entry "running" since 10:27Z, slot_check FAILED ENTRY stale | NOT MERGED **PAST DUE** | MAIN | next train |
| bash-at-spawn | 115112 c1faae2ed (13:42Z) | live exe 22:36Z | MERGED-NOT-LIVE | MAIN | exe install |
| fix-03 donecheck plan / buildsrc main-build note | 27b5667ec / 345837469 | live exe 22:36Z | MERGED-NOT-LIVE | MAIN | exe install |
| Watchdog / wake_watcher | - | heartbeat last_run None | MISSING | MAIN | pause |
| orch-deadman | 020338 | conflict entry since 02:54Z | STRANDED | MAIN | now |
| start-gate | 032331-2 | merged_check_failed 04:14Z, idle | REVERTED, stranded | MAIN | now |
| low-adv-1b | 202457 | reverted 2af1f130a (innocent), solo train pending | NOT MERGED (off) | MAIN | after 132031 |
| Board archive + MCP_TOOL_COUNT | 124201 q-140000 | queued; const only on branch | NOT MERGED | MAIN | next train |
| fast-off-bs | 132031 q-143448 (090507 failed: config.rs:925 pin) | verify PASS bc99642c3 | NOT MERGED | MAIN | next train |
| flake-1 rerun module | 258a618c2 | `git grep "flake::" main -- crates` empty | MERGED-NOT-LIVE | keeper | fix 1 |
| stale_claims.py | 2205864ca | no caller | MERGED-NOT-LIVE **PAST DUE** (12:00Z) | MAIN | - |
| main-check plan | 8b429c1bd; 234406 check_failed 13:42Z | waits 043102 | PARTIAL 1/2 | MAIN | after 043102 |
| trainpy-1 | 092003 verify PASS 9edf80289 | held for 234406 | NOT MERGED | MAIN | after 234406 |
| lockprio-1 / lockrefuse-1 / flake-wtgate / py-glob | 063719 / 084148 / 094355 / 032333 | open, held by 094322 / 202457+234406+092003 / 124201 / 014202-2 | NOT STARTED | MAIN | pause |
| merge_train_lanes 1 stopgap | - | broadsword.toml:75 = 2 | NOT APPLIED | MAIN | - |
| NEW-KEY / SCRIPT-KEY rules + pinned-value rule | script-key-rule.md | lint-r12 held; no pin rule in brief_lint | NOT IN FORCE | keeper | extra a |
| retro-rows-1125 | 8e2e1fc70 | 9 rows fail ledger_check | PARTIAL **PAST DUE** (12:00Z) | keeper | - |
| auto-install | scheduled task | ran 14:06:03Z, exe 952 min old | PARTIAL **PAST DUE** | MAIN | fix 2 |
| baselines.py / heartbeats.py | state/staging | baselines.json written 14:40:07Z | LIVE, outside Git | MAIN | T166 |
| tpl-newfile R4 | 6c36a3e70 | templates | LIVE | - | - |
| In-force register / TODO list | in-force.md, TODO.md | TODO-done.md missing | LIVE / PARTIAL | keeper | - |
**Count: 30 rows; 4 LIVE (+1 partial), 26 not LIVE; merged-not-live or partial 12 (was 10); past due 8 (was 4): hotspot, auto_agent, 5 held re-applies, 3 held 11:03Z reverts, drivers-1, stale_claims, retro-rows, auto-install.**


## Table from audit-20261126-1750.md (2026-11-26 17:4xZ)

| Item | Task / commit | Evidence 17:4xZ | Status | Owner | Due |
|---|---|---|---|---|---|
| T000 split S2a-d, S3a/b, S4a/b, S5, S6, S7 | extra f | 0 of 11 merged; S2a q-164701 running | PARTIAL 0/11 | MAIN | pause |
| Hotspot report | 2f0a64e7a | no caller | MERGED-NOT-LIVE **PAST DUE** | keeper | - |
| brief_preflight B1-B4 / preflight-fix | e5cfd44b7 / 024429 | 024429 shadow REAL brief_preflight.py:9 (rejects-1312) | PARTIAL, fix round | keeper | now |
| auto_agent.py | 88e27d655 | not in scratch/tick.ps1 | MERGED-NOT-LIVE | LAZLO T154 | - |
| rule_check | dfbdb7a | scratch/tick.ps1:22 | LIVE | - | - |
| rules-fix-1 / coded-wait / lint-r12 / test_parallel trial / verify-prompt-tracked | 041530 032331 202644 215132 070141 | innocent (dcbae29ed, 023321's tool count); no entry since 09:22Z | REVERTED, held **PAST DUE** | MAIN | now |
| gha-1 / bs-prequeue / GPT reads-allowed | 180658 181320 074712 | innocent (435337fd2 flake); 181320 needs fast-off-bs live (batch-1445) | REVERTED, held **PAST DUE** | MAIN | after 132031 |
| Tracked tick.ps1 / slot_check.py | scripts/ copies | tick runs scratch copies | MERGED-NOT-LIVE | LAZLO T166 | - |
| drivers-1 | 063718 4e61255ff | scratch/tick.ps1:7 calls scripts/start-driver.ps1 (pc-progress.md:4165) | LIVE | - | - |
| bash-at-spawn / fix-03 donecheck / buildsrc note | c1faae2ed 27b5667ec 345837469 | exe of 89cef4d4d installed 16:08:38Z (:4178) | LIVE | - | - |
| Exe install at boundary | T175 | hand-run orch36-install-boundary.sh; auto_install_task 17:35:57Z installs nothing | PARTIAL **PAST DUE** | MAIN | fix 3 (tree diff) |
| Watchdog / wake_watcher | - | heartbeat last_run None | MISSING | MAIN | pause |
| orch-deadman | 020338 | conflict since 05:09Z; waits q-150431 | STRANDED-with-plan | MAIN | after 014202-2 |
| start-gate | 032331-2 | REAL (rejects-0759 q-041415); no entry since 07:43Z | REVERTED, fix round | MAIN | now |
| low-adv-1b | 202457 | innocent (2af1f130a); orch37-after-234406.sh | NOT MERGED | MAIN | next train |
| Board archive + MCP_TOOL_COUNT | 124201 | innocent in 5baee4523; q-174107 queued | REVERTED, re-queued | MAIN | next train |
| fast-off-bs | 132031 | innocent in 5baee4523; q-174103 queued | REVERTED, re-queued | MAIN | next train (alone, fix 2) |
| flake-buildlock / flake-F3 | 052620 / 175306-3 | innocent; q-174113 / q-174116 | REVERTED, re-queued | MAIN | next train |
| flake-1 rerun module | 258a618c2 | `git grep "flake::" main -- crates` empty | MERGED-NOT-LIVE | keeper | fix 1 |
| flake-2c | 211640 | status open, never started | NOT STARTED | MAIN | pause-allowed |
| stale_claims.py | 2205864ca | no caller | MERGED-NOT-LIVE **PAST DUE** | MAIN | - |
| main-check plan | 8b429c1bd; part 2 -> 173442 | 173442 open | PARTIAL 1/2 | MAIN | after 132031 |
| trainpy-1 | 092003 | held by orch37-after-234406.sh | NOT MERGED | MAIN | after 202457 |
| lockprio-1 / lockrefuse-1 / flake-wtgate / py-glob | 063719 / 084148 / 094355 / 032333 | open | NOT STARTED | MAIN | pause |
| merge_train_lanes 1 stopgap | - | broadsword.toml:75 = 2 | NOT APPLIED | MAIN | - |
| Pinned-value rule R13 | T173 | none in scripts/brief_lint.py | NOT IN FORCE | keeper | fix 2 |
| STRANDED / LOOP-innocent lines | T178 | `grep STRANDED scratch/slot_check.py` empty | NOT IN FORCE | keeper | fix 3 |
| retro-rows-1125 | 8e2e1fc70 | 9 rows fail ledger_check | PARTIAL **PAST DUE** | keeper | - |
| pk-wake cleared rule | pk-wake.sh 16:11Z | code present (pk-wake.sh:34-38); 0 'cleared' rows yet | PRESENT, unproven | keeper | next audit |
| baselines.py / heartbeats.py | state/staging | baselines.json 17:41:15Z | LIVE, outside Git | MAIN | T166 |
| tpl-newfile R4 | 6c36a3e70 | templates | LIVE | - | - |
| In-force register / TODO list | in-force.md, TODO.md | TODO-done.md missing | LIVE / PARTIAL | keeper | - |
**Count: 32 rows; 7 LIVE, 25 not LIVE; past due 7 (hotspot, 5 held re-applies, 3 held 435337fd2 re-applies, exe install, stale_claims, retro-rows: counted as 7 rows).**

## Table from audit-20261126-2050.md (2026-11-26 20:4xZ)

| Item | Task / commit | Evidence 20:4xZ | Status | Owner | Due |
|---|---|---|---|---|---|
| T000 split S2a-d, S3a/b, S4a/b, S5, S6, S7 | extra f | S2a 3d230b4d2 merged; S3a reverted (flake); S2b, S6 coding | PARTIAL 1/11 | MAIN | pause-allowed |
| Exe install at boundary | T175 | auto-install.log 20:35:55Z exit=0 (ac7d4390b) | **LIVE** | - | - |
| fast-off-bs | 132031 | q-174103 conflict 19:22Z (toml vs f598c73eb); toml:85 unchanged | MISSING on main **PAST DUE** | MAIN | now (rebase, train alone) |
| main-check plan | 8b429c1bd + 14fdb5595/8999fb965 | in exe of ac7d4390b | LIVE (T183 test gap) | - | - |
| Board archive / flake-buildlock / flake-F3 | 124201 052620 175306-3 | in exe of ac7d4390b | LIVE | - | - |
| readiness.py (ready-check-2) | 81d340b36 | no caller; REAL :90 (batch-1821) | MERGED-NOT-LIVE | MAIN | 182359 first |
| train-bisect-1 / pin-gate-1a / 1b | 180814 / 180816 / 180817 | status open | NOT STARTED **PAST DUE** (180814) | MAIN | now (fix 1) |
| async-single-1 / readiness-claims-1 | 182400 / 182359 | status open | NOT STARTED | MAIN | after 180814 |
| flake-2c / qcheck-A | 211640 / 220003 | status open (qcheck-A 22.6 h) | NOT STARTED **PAST DUE** | MAIN | pause-allowed |
| low-adv-1b | 202457 | innocent 13:03Z; chain dropped it 19:22Z | NOT MERGED **PAST DUE** | MAIN | fix 2 |
| 9 innocent re-applies (180658 181320 041530 070141 074712 202644 215132 032331 + S3a/trainpy-1) | - | no entry; trainpy-1/S3a flake 19:31Z/20:24Z | REVERTED, held **PAST DUE** | MAIN | fix 2 |
| hold registration in pauses.tsv | header rule | hold-broadsword has no row | NOT IN FORCE | keeper | fix 3 |
| STRANDED / LOOP-innocent / HOLD / CONFLICT lines | T178b | `grep -c "STRANDED\|HOLD:" scratch/slot_check.py` = 0 | NOT IN FORCE | keeper | fix 3 |
| drivers-1, bash-at-spawn, rule_check, tpl-newfile R4 | as 1750 | as 1750 | LIVE | - | - |
| Hotspot report, stale_claims.py, auto_agent, tracked tick/slot_check, flake-1 module, watchdog, orch-deadman, start-gate, preflight-fix, retro-rows-1125, lockprio/lockrefuse/wtgate/py-glob, R13, merge_train_lanes 1 | as 1750 | unchanged | as 1750 (MERGED-NOT-LIVE / MISSING / NOT STARTED) | as 1750 | as 1750 |
| pk-wake cleared rule | pk-wake.sh | 0 'cleared' rows since 16:11Z | PRESENT, unproven | keeper | next audit |
**Count: 33 rows (1750's 32 + readiness.py + train-bisect/pin-gate; minus merged items); LIVE 9; not LIVE 24; past due 13 (1750's 7 + fast-off-bs, train-bisect-1, flake-2c/qcheck-A, 202457, S3a/trainpy-1 re-applies).**

## Table from audit-20261127-0000.md (2026-11-27 00:0xZ; changes vs 2050, other rows as 2050)
| Item | Task / commit | Evidence | Status | Owner | Due |
|---|---|---|---|---|---|
| T000 split pass | S2a 3d230b4d2, S3a aec9b27cd | S3a merged 22:55Z; S2b ec35b7e32 and S6 b60f1be11 verified PASS, not queued | PARTIAL 2/11 | MAIN | pause-allowed |
| T188 MAIN-alive | heartbeats.py:85 | overdue 21:25:53Z; watchdog 21:38:35Z (stale-json latency) | **LIVE** | - | - |
| pk-wake events() | pk-wake.sh:9-13 | wake-log 23:32:47Z change, revert at 23:32:12Z | **LIVE** | - | - |
| fast-off-bs + fast-tests-mcp | 132031 / ee2f5d4d7 | merged 23:13Z, reverted fd8b50cfd; re-queued q-235155 | MISSING on main **PAST DUE** | MAIN | after hold |
| train-bisect-1 to 1b | 180814 abandoned 23:26:44Z / 210554 | status open; held by 202457 mod.rs | NOT STARTED **PAST DUE** | MAIN | now (fix 1) |
| flake-2c | 211640 | started 23:26:52Z (gpt-6.2-sol) | RUNNING | MAIN | - |
| reapply-1 / signals-2 slot_check | 205950 / 205956 | status open (205956 held by 002533) | NOT STARTED | MAIN | fix 3 |
| readiness-claims-1 | 182359 | verify PASS 22:21Z (7542f2b3a), no entry | NOT MERGED | MAIN | after chain2 |
| hold rows in pauses.tsv | by hand | no END row for the 22:08:45Z clear | NOT IN FORCE | keeper | signals-2 |
| Exe install at boundary | auto-install.ps1 | 4 commits stale; exe_install overdue 234 min | PARTIAL | keeper | fix 2 |
| 202457 + 9 innocent re-applies + trainpy-1 | - | S3a done; the rest have no entry | NOT MERGED **PAST DUE** | MAIN | fix 3 |
**Count: 36 rows (2050's 33 + T188, pk-wake events(), fast-tests-mcp). LIVE 11, not LIVE 25. Past due 13 (2050's 13, less S3a's re-apply; flake-2c is now running but stays past due; qcheck-A 220003 still open).**

