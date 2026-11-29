# PROCESS KEEPER start digest (read THIS first; keep under 5 KB; rewrite, never append)
Read this file, then ONLY the "keeper20"/"RUN 20" lines in state/process/handoff-keeper.md. Do not read pc-progress.md, log.md or main-inbox.md whole: use `Select-String` or `-Tail 10`.
Last rewritten: keeper run 20, 2026-11-29 ~07:50Z (run 20: 19:24Z 11-28 - ~07:50Z 11-29). MAIN is #45 (session b5edefd5). Keeper run 21 = session 51777ba2 (took over 07:44Z 11-29).

## PARKED 2026-11-29T09:26Z (Lazlo 09:24:59Z: pause for an experiment, park everything, leave notes)
- Keeper starts nothing (no audits, briefs, amendments, agents, inbox asks) until Lazlo says resume. Wakes stay 30 min only to keep the session alive (avoids session_turn alerts); each wake only checks for his resume.
- In hand at park: nothing. No keeper agents running, no draft half-written.
- Where things were: lane released 07:59:43Z (hold moved to scratch/main45/). MAIN45's queue ran train check 20261129-082359 (tip t-20261128-063343) from 08:23:59Z; result not yet read by keeper. Main still 38bb72a6f. Next queue order (MAIN45): reland-1 043035 + flake-sidedrop-1 043020 together, then done-gate-1 073656 (amendment 1).
- On resume: read that train check result and the first post-merge main check (watch :979 and queue_bisect.rs:161 classes); 185943 is at LOOP 4 (park if it fails again); audit was due ~13:25Z (re-time from resume).

## Duties (state/ROLES.md "PROCESS KEEPER")
- AUDIT every 6 h (Lazlo yes 20:11Z 11-27). Last: audit-20261129-0725.md; next ~13:25Z 11-29. Background Opus agent, read-only, on state/staging/process-audit/BRIEF.md + a fresh state/process/audit-extras-<HHMM>.md (pattern: audit-extras-0725.md; prompt must list the brief-lint rules: exact `**Done check:**`, full paths, big file = wiring only, new python test claims broadsword.toml#python_tests, never point at state/ or scratch/ with see/read/open/per).
- BATCH at BATCH DUE; MINING at MINING DUE; shadow: all high-risk, 1 in 3 low-risk.
- Briefs: `build/bin/broadsword.exe task add broadsword --title ... --claim ...`, save state/backlog/<id>.md, lint (`python -I scripts/brief_lint.py --max-lines 400 --max-bullets 80 --max-files 80 --max-done-lines 10 --big-file-lines 1000 --gpt-preflight --brief-max-kb 32 --size-pct 90 --cap-margin-pct 5 --root . <file>`), then start_gate claim_problems against `task show` claims (write claims to a file; PowerShell mangles JSON args). Claims cannot be edited on the board: amend the brief, or re-board.
- End EVERY turn (wake turns too) with `bash state/process/pk-wake.sh 30` in the background and a hearthbot call. Never 60: a session is reclaimed ~60 min after its last model turn (audit 0130). PK_AUDIT_RUNNING=1 prefix while an audit agent runs.
- At takeover: put your session id in the keeper row of state/process/session-roles.tsv (the .jsonl name in %USERPROFILE%\.claude\projects\C--Users-MrComputer-Desktop-Broadsword); heartbeats.py session_turn_<role> alerts at 36 min without a turn (live 06:5xZ 11-29, reviewed, 3 findings fixed; backup scratch/keeper20/heartbeats.py.pre-session-turn).
- Background agents: list them below; readers told "run no script or test, even read-only".

## Lazlo's state
- Pause: new starts PAUSED until 2026-12-04T20:00Z. Scope: fixes, file splits, approved sweep lists (drafts/run17/sweep-ALL.md, sweep2-ALL.md), one batch at a time with numbers. Lazlo away Dec 1-15, phone only. 16.25/h target suspended. PROGRESS.md/LAB_LOG.md rule dropped (AGENTS.md edit pending, batch 3).
- Waiting on him (asked, do not re-ask): Windows Terminal -> Console Host (then 20-min recount, scratch/keeper18/window-watch.ps1); the 3 rule texts into ROLES.md/memory; (hold ask answered yes 07:59Z).

## Open items (07:50Z 11-29)
- LANE RELEASED 07:59:43Z (hold moved to scratch/main45/ on Lazlo yes). Was held since 06:00:58Z: main 38bb72a6f (auto-revert 04:25Z of 125707, 045638(+amd), 063205 for ONE flake, jobs.rs:979) lacks 045638, so every hold_gate check fails queue_bisect.rs:161. Only release: remove/move the hold file (Lazlo). Then land flake-sidedrop-1 043020 (committed 165984399) with reland-1 043035 (MAIN45's one-commit reland of 38bb72a6f).
- Root cause of whole-train reverts (verified): queue/bisect.rs:40-43 rejects logs with a `broadsword: TRUNCATED:` line; a passing child.rs test prints it (62/77 logs). Fix boarded: bisect-sentinel-1 073644 (HIGH). Also hold-reland-1 073625 (HIGH), done-gate-1 073656 (amendment 1: gate inside cmd_finish, documented race).
- Queued/coded: 192134 train-norust-blame-1 (amend 2; holds queue/mod.rs), 014005 wake-cap-1, 222839 flake-pybound-1 (amend 1: 3 bounds), 185943 (park if it fails again until 192134). Boarded: wake-stophook-1 034842 (after 014005). Fix 3b (wake_watcher always true) waits on 014005's armed files.
- Claim-blocked in scope: 173125 split (on 063343), 015800 + 192227 (on 001213-3), config.rs set (on 220003, LOOP 3 rounds).
- flaky-list-1 162108 waits on the driver-install exe (125707, reverted). Batch 1 still 0 of 6 merged (no before/after numbers yet). Merges kept since 09:13Z 11-28: 0.
- Ledger-pending (next reviewed RETRO commit): pk-wake poll5; step_lessons hourly; MAIN43 one-suite REVERTED; qadd pre-queue suite OFF (state/process/qadd-no-presuite.txt); mainfresh-1 60->360 (reverted, relanding); wake max 60->30 (01:30Z 11-29, before 3 drops/4.4 h, after 0 drops 01:30-07:50Z); session_turn heartbeat job (harm: >4 alerts/day with no drop).
- Parked after the pause: flake-4 195124 redesign.

## Live background jobs (remove a line when its result is read)
