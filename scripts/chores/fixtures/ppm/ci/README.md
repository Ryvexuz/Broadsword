# Real CI Test-Step Fixtures (PPM Pilot)

Captured from `Ryvexuz/Broadsword` GitHub Actions runs listed in `docs/PPM_PILOT.md`:

- **Failed run (1 run, 3 jobs):** `49478411107` (`python-scripts` failed with 8 failures + 10 errors = 18 diagnostics; `build-test` and `python-clients` passed with partial coverage).
- **Development runs (6 runs, 18 jobs):** `49756054707`, `49759884360`, `49762910591`, `49767653884`, `49771267011`, `49774659395`. Includes the two Cargo heading-before-result ordering cases (`49756054707` `build-test` and `49759884360` `build-test`).
- **Held-out runs (4 runs, 12 jobs):** `49732893098`, `49744133914`, `49751187419`, `49753480748`.

Each `.log.gz` file contains the test step extracted from after its setup `##[group]Run ...` / `##[endgroup]` header through the line before post-job cleanup, retaining Actions timestamps so normalization is exercised end-to-end. `manifest.json` records run ID, attempt, head SHA, split, job ID, job name, lane, GitHub conclusion, exit code, and fixture filename.
