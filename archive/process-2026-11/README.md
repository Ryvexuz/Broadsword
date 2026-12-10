# Process archive, November 2026

Archived 2026-11-29 on Lazlo's order ("Fix the mother fucker, meet the goals I wanted with it"; "Do whatever you need to")
to cut the process overhead that stalled the product (0 product commits 11-26 to 11-29; see the Greg audit).
Nothing here is in force. History is kept: tracked files were moved with `git mv` (`git log --follow` works).

- RETRO.md, SPEC_CHECKLIST.md: the retro ledger and review checklist (moved from the repo root).
- docs/RULES.toml, scripts/rule_check.py, scripts/test_rule_check.py: the per-tick rule register and its checker.
- docs/claude-memory/retro-after-each-milestone.md.
- state/: snapshot copies of gitignored runtime files (the originals stay in state/, which Git ignores):
  step-lessons.md, standing-orders.md, process-misses.md, ROLES.md, process/in-force.md (the rule-status register),
  and the retired PROCESS KEEPER role: process/handoff-keeper.md, process/keeper-digest.md, process/pk-wake.sh
  (its wake loop; the live copy was renamed state/process/pk-wake.sh.retired-20261129 so nothing re-arms it).

To restore any file: `git mv archive/process-2026-11/<path> <path>`.
Still in place but now without their inputs (run only by hand): scripts/sync_playbook.py and scripts/ledger_check.py
(read RETRO.md) and scripts/session_end_check.py (runs both).

## Additional cleanup (2026-12-10, Phase 4B-2)
Archived 20 unused November-2026 process/guard scripts and their broken/orphaned tests into `archive/process-2026-11/scripts/` via `git mv`:
- `abandon-stuck.ps1`, `drive.ps1`, `ff-reviewed.ps1`, `read-b-files.ps1`, `run-test-a.ps1`, `stop-driver.ps1`, `tick.ps1`, `venv-install.ps1`
- `archive_evidence.py`, `lane_dryrun.py`, `package_race.py`, `tomlwait.py`
- `test_archive_evidence.py`, `test_drive_ps1.py`, `test_guard_scripts.py`, `test_guard_scripts_2.py`, `test_lane_dryrun.py`, `test_package_race.py`, `test_tomlwait.py`, `test_venv_install.py`