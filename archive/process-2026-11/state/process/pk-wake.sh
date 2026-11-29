#!/bin/bash
# PROCESS KEEPER wake source (state/process/, single writer). Run with run_in_background before ending every turn.
# Exits (re-invoking the keeper) when any DUE line appears or changes (AUDIT/BATCH/MINING), when a heartbeat job turns
# overdue, when state/process/inbox.md grows, or after MAX minutes (default 30). Writes state/process/heartbeat.txt.
# usage: bash state/process/pk-wake.sh [max_minutes]
cd /c/Users/MrComputer/Desktop/Broadsword || exit 2
max=${1:-30}
# signals-2 (audit 2050 fix 3, 20:5xZ): holds, FAILED ENTRY/CONFLICT lines and revert commits on main also wake me
events() {
  ls state/queue/hold-* 2>/dev/null
  python -I scratch/slot_check.py . 2>/dev/null | grep -Eo '^(FAILED ENTRY: [^ ]+ newest entry [^ ]+ is [a-z_]+|CONFLICT: [^ ]+|HOLD: [^ ]+)'
  git log -20 --format=%h%x20%s main 2>/dev/null | grep ' Revert' | head -3
}
sig() {
  { python -I scratch/slot_check.py . 2>/dev/null | grep -Eo '^(AUDIT DUE|BATCH DUE|MINING DUE|LOOP: [^ ]+)'
    python -I -c "import json;d=json.load(open('state/heartbeats.json'));print(sorted(k for k,v in d['jobs'].items() if v.get('overdue')))" 2>/dev/null
    wc -l < state/process/inbox.md
    events
  } | md5sum
}
audit_overdue() {
  a=$(ls -t state/staging/process-audit/audit-*.md 2>/dev/null | head -1)
  [ -n "$a" ] && [ $(( $(date +%s) - $(stat -c %Y "$a") )) -gt 21600 ] && echo "AUDIT DUE (keeper): $a is over 6 h old"
}
echo "$(date -u +%FT%TZ) pk-wake armed max=${max}m" > state/process/heartbeat.txt
sig_rest() {
  { python -I scratch/slot_check.py . 2>/dev/null | grep -Eo '^(AUDIT DUE|BATCH DUE|MINING DUE|LOOP: [^ ]+)'
    wc -l < state/process/inbox.md
    events
  } | md5sum
}
start=$(sig); start_rest=$(sig_rest); inbox_start=$(wc -l < state/process/inbox.md)
od_start=$(python -I -c "import json;d=json.load(open('state/heartbeats.json'));print(' '.join(sorted(k for k,v in d['jobs'].items() if v.get('overdue'))))" 2>/dev/null)
for i in $(seq 1 $((max*2))); do
  sleep 30
  if [ $((i % 10)) -eq 0 ]; then echo "$(date -u +%FT%TZ) pk-wake alive" > state/process/heartbeat.txt; fi
  ao=""; [ -z "$PK_AUDIT_RUNNING" ] && ao=$(audit_overdue)  # keeper19: PK_AUDIT_RUNNING=1 while an audit agent runs (it fired every 30 s at 06:15Z)
  if [ -n "$ao" ]; then echo "WAKE: $ao"; exit 0; fi
  # poll5 trial (keeper17 2026-11-27 19:0xZ, sweep-ALL TRIAL 3; backup drafts/run17/pk-wake-before-poll5.sh): inbox growth
  # is checked every 30 s, the slot_check/heartbeat signature only every 5 min. Baseline 24 h: 72 change wakes.
  if [ $((i % 10)) -ne 0 ]; then
    if [ "$(wc -l < state/process/inbox.md)" != "$inbox_start" ]; then echo "WAKE: inbox grew after $((i/2)) min"; printf '%s	change	%s	inbox
' "$(date -u +%FT%TZ)" "$((i/2))" >> state/process/wake-log.tsv; tail -3 state/process/inbox.md; exit 0; fi
    continue
  fi
  now=$(sig)
  # a heartbeat job that CLEARS (leaves the overdue set) is not a reason to wake: re-base and keep waiting
  od_now=$(python -I -c "import json;d=json.load(open('state/heartbeats.json'));print(' '.join(sorted(k for k,v in d['jobs'].items() if v.get('overdue'))))" 2>/dev/null)
  if [ "$now" != "$start" ] && [ "$(sig_rest)" = "$start_rest" ] && [ -z "$(comm -13 <(tr ' ' '
' <<<"$od_start" | sort) <(tr ' ' '
' <<<"$od_now" | sort) | grep .)" ]; then
    printf '%s	cleared	%s	%s
' "$(date -u +%FT%TZ)" "$((i/2))" "$od_now" >> state/process/wake-log.tsv; start=$now; od_start=$od_now; continue
  fi
  if [ "$now" != "$start" ]; then echo "WAKE: change after $((i/2)) min"; printf '%s	change	%s	%s
' "$(date -u +%FT%TZ)" "$((i/2))" "$(python -I -c "import json;d=json.load(open('state/heartbeats.json'));print(','.join(sorted(k for k,v in d['jobs'].items() if v.get('overdue'))))" 2>/dev/null)" >> state/process/wake-log.tsv; python -I scratch/slot_check.py . 2>/dev/null | grep -E '^(AUDIT|BATCH|MINING|LOOP|FAILED|CONFLICT|HOLD)'; ls state/queue/hold-* 2>/dev/null; tail -3 state/process/inbox.md; exit 0; fi
done
echo "WAKE: timer ($max min)"; printf '%s	timer	%s	-
' "$(date -u +%FT%TZ)" "$max" >> state/process/wake-log.tsv; python -I scratch/slot_check.py . 2>/dev/null | grep -E '^(AUDIT|BATCH|MINING|LOOP|slots)'
