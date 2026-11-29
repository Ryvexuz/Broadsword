# Orchestrator roles (trial from 2026-11-25 18:10Z)

Lazlo "sure" 2026-11-25 18:09:59Z (cmsg_019Gy38ApTnA8WHdHwRbXZzHE7DjZUpQtomNUr4rmX73jD) to splitting orchestration into focused agents, as a measured trial. Revert to one orchestrator if the numbers below do not improve.

## Roles

| Role | Owns | Never does |
|---|---|---|
| MAIN | the queue (qadd, trains, holds), coder slots and starts, merges, exe installs, worktrees, Lazlo's thread replies about those | design rounds for crash physics; audits |
| PROCESS KEEPER | 3-hourly audits, batch reviews (BATCH DUE), daily drift sweep, heartbeats/watchdog/ntfy alerts, reject mining, shadow adjudication, process-task briefs | starting coders or queueing (it asks MAIN via state/main-inbox.md) |
| CRASH LEAD | crash-sim physics design rounds (diagnosis, amendments, Astra reviews of design values), tuning sweeps (`crash-sim tune`), crash briefs in state/backlog/ | queueing or starting coders (asks MAIN); editing broadsword process files |

All three keep AGENTS.md, state/standing-orders.md and the playbook rules. Only Lazlo's own words approve anything that stays his.

## State ownership (single writer)

| Path | Writer | Others |
|---|---|---|
| state/pc-progress.md | MAIN | read only; tick-loop lines end "(tick-loop)" |
| state/process/ (log.md, notes) | PROCESS KEEPER | read only |
| state/crash/ (log.md, notes) | CRASH LEAD | read only |
| state/staging/process-audit/, batch-review/, heartbeats.py, watchdog.ps1 | PROCESS KEEPER | read only |
| state/heartbeats.json, state/process-misses.md | heartbeats.py (tick) | read only |
| state/backlog/<id>.md | the role that wrote the brief; amendments by the same role | read only |
| the board (`broadsword task add`) | any role may ADD a task (append-only); only MAIN starts, fails or finishes tasks | |
| state/queue/ | MAIN (through qadd / queue tools) | read only |
| state/staging/decisions-for-lazlo.md | append-only, any role | |
| main checkouts | nobody edits tracked files there (merge queue only) | |
| state/TODO.md | any role (rules below) | |

## The TODO list (Lazlo 2026-11-26 08:15:58Z, cmsg_019Gy38ApTnA8WHdHwRbXZzHQZSc7roQ1W7oKJbrKnoBfq: "Write in a file things that need to get done, remove them once they are done, add to it when it needs to be added to")

state/TODO.md is the one list of everything still to do: every Lazlo ask, every plan not finished (all its parts), every fix merged but not yet in force, everything held or parked. state/process/in-force.md stays the evidence table; TODO.md is the to-do list.
- Every role reads TODO.md at startup and before writing a handoff. A handoff never carries an ask that is not on TODO.md.
- New asks go on the list in the turn they arrive: a Lazlo message, an inbox request that becomes work, a plan's parts not yet started, a fix that needs wiring. One row: id, the ask in plain words, source (Lazlo message time + cmsg id, or file:line), owner, status, last progress UTC.
- A row is removed only with evidence that it is done AND in force (commit on main plus the call site, log line or heartbeat that shows it live; a plan counts only when every part is). Move the row with its evidence to state/TODO-done.md; never just delete it.
- Edit only your own rows' status; to change another role's row, ask its owner in their inbox. Update "last progress" whenever a row moves.
- The 3-hourly audit flags every row older than 24 h with no progress (BRIEF.md check 28).

## Inboxes (append-only)

state/main-inbox.md, state/process/inbox.md, state/crash/inbox.md. A request is one line: `<UTC> <from role>: <request>`. The owner appends ` DONE <UTC> <result>` to that line's request in its own log (it does not edit the inbox line of another role). MAIN reads its inbox at every wake.

## Baseline (2026-11-25 18:10Z) and trial measure

- merges/h: 2.09 over the last 20 ended entries (q-20261125-085648..q-20261125-163725, throughput_alarm.py); 41 main commits in the 24 h before (17 broadsword, 24 crash-sim).
- process misses: 7 lines in state/process-misses.md (all from the first heartbeat run 17:49Z).
- orchestrator handoffs: 3 on 2026-11-25 (handoff-2026-11-25a, b, c), 17 over 2026-11-23..25.
- Measure after 24 h: merges/h (higher is better), process misses per day (lower), handoffs/day per role, and the longest gap between MAIN steps. REVERT (back to one orchestrator) if merges/h does not rise or misses do not fall.
