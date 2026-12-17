"""Tests for test.failure_summary against real CI logs, controlled Rust fixtures, and challenge cases."""
from __future__ import annotations

from collections import Counter
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import bs_cargo, test_failure_summary
from .failure_summary import (
    PROCEDURE_NAME,
    PROCEDURE_VERSION,
    normalize_lines,
    summarize_bs_cargo_receipt,
    summarize_test_output,
)

try:
    from ..verify_swarm import parse_test_counts
except ImportError:
    _scripts_dir = str(Path(__file__).resolve().parents[1])
    if _scripts_dir not in sys.path:
        sys.path.insert(0, _scripts_dir)
    from verify_swarm import parse_test_counts

PPM_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "ppm"
CI_DIR = PPM_FIXTURES / "ci"
RUST_DIR = PPM_FIXTURES / "rust"
BS_CARGO_DIR = PPM_FIXTURES / "bs_cargo"

EXPECTED_RUST_SUITES: tuple[str, ...] = (
    "unittests src/lib.rs",
    "unittests src/main.rs",
    "tests/affected.rs",
    "tests/artifact_provenance.rs",
    "tests/buildsrc.rs",
    "tests/checkpoint_secret.rs",
    "tests/cli.rs",
    "tests/deprule.rs",
    "tests/flake_rerun.rs",
    "tests/install.rs",
    "tests/install_other_checkout.rs",
    "tests/jobs.rs",
    "tests/mcp.rs",
    "tests/mcp_call.rs",
    "tests/python_parallel.rs",
    "tests/recovery.rs",
    "tests/scrub.rs",
    "tests/secrets.rs",
    "tests/tasks.rs",
    "tests/tools.rs",
    "tests/worktrees.rs",
    "tests/wtgit.rs",
    "Doc-tests broadsword",
)


def _read_ci(entry: dict) -> str:
    return gzip.decompress((CI_DIR / entry["file"]).read_bytes()).decode("utf-8", errors="replace")


class FailureSummaryRealCITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads((CI_DIR / "manifest.json").read_text(encoding="utf-8"))
        cls.texts = {e["file"]: _read_ci(e) for e in cls.manifest}

    def test_all_33_ci_jobs_and_held_out_zero_missed_zero_false_pass(self) -> None:
        self.assertEqual(len(self.manifest), 33)
        held_out = [e for e in self.manifest if e["split"] == "held_out"]
        self.assertEqual(len(held_out), 12)

        missed_failures = 0
        false_passes = 0

        for e in self.manifest:
            raw = self.texts[e["file"]]
            exp_suites = EXPECTED_RUST_SUITES if e["lane"] == "build-test" else None
            rec = summarize_test_output(
                raw,
                exit_status=e["exit_code"],
                expected_suites=exp_suites,
                job=str(e["job_id"]),
                lane=e["lane"],
                project="Broadsword",
                revision=e["head_sha"],
                run_id=str(e["run_id"]),
                attempt=e["run_attempt"],
            )
            # Provenance fields
            self.assertEqual(rec["procedure"], {"name": PROCEDURE_NAME, "version": PROCEDURE_VERSION})
            self.assertRegex(rec["input_sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(rec["context"]["run_id"], str(e["run_id"]))
            self.assertEqual(rec["context"]["job"], str(e["job_id"]))
            self.assertEqual(rec["context"]["lane"], e["lane"])
            self.assertEqual(rec["context"]["revision"], e["head_sha"])
            self.assertEqual(rec["context"]["attempt"], e["run_attempt"])

            # Exact agreement with verify_swarm.parse_test_counts
            norm_text = "\n".join(normalize_lines(raw))
            expected_counts, _ = parse_test_counts(
                norm_text, "", expect_tests=True, allow_known_ignored=True
            )
            self.assertEqual(rec["counts"], expected_counts, e["file"])

            if e["conclusion"] == "failure":
                if rec["outcome"] != "failure":
                    missed_failures += 1
                self.assertEqual(rec["outcome"], "failure", e["file"])
            else:
                self.assertEqual(rec["outcome"], "pass", e["file"])
                self.assertEqual(rec["coverage"], "partial", e["file"])
                self.assertEqual(rec["anomalies"], [], e["file"])
                if e["lane"] == "build-test":
                    self.assertEqual(len(rec["suites"]), 23, e["file"])
                    self.assertEqual(len(rec["skip_notices"]), 5, e["file"])
                    self.assertTrue(rec["expected_suites"]["complete"], e["file"])

            if e["conclusion"] != "success" and rec["outcome"] == "pass":
                false_passes += 1

        self.assertEqual(missed_failures, 0)
        self.assertEqual(false_passes, 0)

    def test_ordering_anomaly_dev_jobs_group_by_running_header(self) -> None:
        # Both dev logs print the next Cargo Running heading before the previous test result.
        for run_id in (49756054707, 49759884360):
            entry = next(
                e for e in self.manifest if e["run_id"] == run_id and e["lane"] == "build-test"
            )
            rec = summarize_test_output(
                self.texts[entry["file"]],
                exit_status=0,
                expected_suites=EXPECTED_RUST_SUITES,
                lane="build-test",
            )
            self.assertEqual(rec["outcome"], "pass")
            self.assertEqual(rec["coverage"], "partial")
            self.assertEqual(rec["anomalies"], [])
            self.assertEqual(len(rec["suites"]), 23)
            self.assertTrue(rec["expected_suites"]["complete"])
            self.assertEqual([s["suite"] for s in rec["suites"]], list(EXPECTED_RUST_SUITES))

    def test_failed_ci_job_extracts_all_18_diagnostics_with_line_refs(self) -> None:
        entry = next(
            e for e in self.manifest if e["run_id"] == 49478411107 and e["lane"] == "python-scripts"
        )
        raw = self.texts[entry["file"]]
        norm = normalize_lines(raw)
        rec = summarize_test_output(
            raw,
            exit_status=1,
            job=str(entry["job_id"]),
            lane=entry["lane"],
            run_id=str(entry["run_id"]),
        )
        self.assertEqual(rec["outcome"], "failure")
        self.assertEqual(rec["counts"]["failed"], 18)
        self.assertEqual(len(rec["failures"]), 18)
        kinds = Counter(f["kind"] for f in rec["failures"])
        self.assertEqual(kinds, {"error": 10, "fail": 8})
        for f in rec["failures"]:
            self.assertEqual(f["lane"], "python-scripts")
            self.assertTrue(f["suite"])
            self.assertGreaterEqual(f["line"], 1)
            self.assertLessEqual(f["line"], len(norm))
            line_text = norm[f["line"] - 1]
            self.assertTrue(
                line_text.startswith("ERROR: ") or line_text.startswith("FAIL: "),
                f"L{f['line']}: {line_text!r}",
            )
            self.assertIn(f["id"], line_text)

    def test_normalization_lf_crlf_ansi_and_timestamps_digest_invariant(self) -> None:
        entry = next(
            e for e in self.manifest if e["run_id"] == 49478411107 and e["lane"] == "python-scripts"
        )
        raw_lf = self.texts[entry["file"]]
        raw_crlf = "\ufeff" + raw_lf.replace("\n", "\r\n")
        raw_ansi = "\x1b[31m" + raw_lf.replace("ERROR:", "\x1b[1;31mERROR:\x1b[0m").rstrip("\n") + "\x1b[0m\n"

        r_lf = summarize_test_output(raw_lf, exit_status=1, lane="python-scripts")
        r_crlf = summarize_test_output(raw_crlf, exit_status=1, lane="python-scripts")
        r_ansi = summarize_test_output(raw_ansi, exit_status=1, lane="python-scripts")

        self.assertEqual(r_lf["input_sha256"], r_crlf["input_sha256"])
        self.assertEqual(r_lf["input_sha256"], r_ansi["input_sha256"])
        self.assertEqual(r_lf["failures"], r_crlf["failures"])
        self.assertEqual(r_lf["failures"], r_ansi["failures"])

    def test_chore_api_and_cli_on_real_ci_fixture(self) -> None:
        entry = next(
            e for e in self.manifest if e["run_id"] == 49478411107 and e["lane"] == "python-scripts"
        )
        fixture_path = CI_DIR / entry["file"]
        with tempfile.TemporaryDirectory() as tmp:
            res = test_failure_summary(
                fixture_path,
                exit_status=1,
                lane="python-scripts",
                job=str(entry["job_id"]),
                run_id=str(entry["run_id"]),
                log_dir=tmp,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["counts"]["failed"], 18)
            self.assertEqual(res["counts"]["failures_indexed"], 18)
            logged = json.loads(Path(res["log_path"]).read_text(encoding="utf-8"))
            self.assertEqual(logged["outcome"], "failure")
            self.assertEqual(len(logged["failures"]), 18)

            cli_proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "scripts.chores.failure_summary",
                    str(fixture_path),
                    "--exit-status",
                    "1",
                    "--lane",
                    "python-scripts",
                    "--log-dir",
                    tmp,
                ],
                cwd=Path(__file__).resolve().parents[2],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(cli_proc.stderr, "")
            cli_obj = json.loads(cli_proc.stdout)
            self.assertEqual(
                set(cli_obj), {"ok", "summary", "counts", "key_lines", "wall_s", "log_path"}
            )
            self.assertEqual(cli_obj["counts"]["failures_indexed"], 18)


class FailureSummaryControlledRustTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads((RUST_DIR / "manifest.json").read_text(encoding="utf-8"))
        cls.by_name = {e["name"]: e for e in cls.manifest}

    def _run_case(self, name: str, **kwargs) -> dict:
        entry = self.by_name[name]
        text = (RUST_DIR / entry["file"]).read_text(encoding="utf-8")
        if "expected_suites" not in kwargs:
            kwargs["expected_suites"] = ("unittests src/lib.rs",)
        rec = summarize_test_output(
            text,
            exit_status=kwargs.pop("exit_status", entry["exit_code"]),
            lane="rust-controlled",
            **kwargs,
        )
        norm_text = "\n".join(normalize_lines(text))
        expected_counts, _ = parse_test_counts(
            norm_text, "", expect_tests=True, allow_known_ignored=True
        )
        self.assertEqual(rec["counts"], expected_counts, name)
        return rec

    def test_eight_controlled_rust_fixtures(self) -> None:
        self.assertEqual(len(self.manifest), 8)

        clean = self._run_case("01_clean")
        self.assertEqual(clean["outcome"], "pass")
        self.assertEqual(clean["coverage"], "complete")
        self.assertEqual(clean["counts"], {"passed": 2, "failed": 0, "ignored": 0, "skipped": 0})
        self.assertEqual(clean["failures"], [])

        # Without suite inventory, a passing Rust log must NEVER return pass.
        clean_no_inv = self._run_case("01_clean", expected_suites=None)
        self.assertEqual(clean_no_inv["outcome"], "unknown")
        self.assertEqual(clean_no_inv["coverage"], "unknown")
        self.assertIn("rust_inventory_unchecked", clean_no_inv["anomalies"])

        one = self._run_case("02_one_failure")
        self.assertEqual(one["outcome"], "failure")
        self.assertEqual([f["id"] for f in one["failures"]], ["tests::beta_fails"])
        self.assertEqual(one["failures"][0]["crate"], "ppm_02_one_failure")
        self.assertEqual(one["failures"][0]["suite"], "unittests src/lib.rs")
        self.assertGreaterEqual(len(one["failures"][0]["evidence_lines"]), 2)

        # Known failure still returns failure even without suite inventory (coverage stays unknown).
        one_no_inv = self._run_case("02_one_failure", expected_suites=None)
        self.assertEqual(one_no_inv["outcome"], "failure")
        self.assertEqual(one_no_inv["coverage"], "unknown")
        self.assertIn("rust_inventory_unchecked", one_no_inv["anomalies"])

        two = self._run_case("03_two_failures")
        self.assertEqual(two["outcome"], "failure")
        self.assertEqual({f["id"] for f in two["failures"]}, {"tests::beta_fails", "tests::gamma_fails"})

        e0308 = self._run_case("04_compile_error_e0308", expected_suites=None)
        self.assertEqual(e0308["outcome"], "failure")
        self.assertEqual(e0308["coverage"], "unknown")
        self.assertEqual([f["id"] for f in e0308["failures"]], ["error[E0308]"])

        ignored = self._run_case("05_ignored_test")
        self.assertEqual(ignored["outcome"], "pass")
        self.assertEqual(ignored["coverage"], "partial")
        self.assertEqual(ignored["counts"]["ignored"], 1)

        zero = self._run_case("06_zero_tests")
        self.assertEqual(zero["outcome"], "unknown")
        self.assertEqual(zero["coverage"], "unknown")
        self.assertIn("zero_tests_executed", zero["anomalies"])

        long_panic = self._run_case("07_long_panic")
        self.assertEqual(long_panic["outcome"], "failure")
        self.assertEqual([f["id"] for f in long_panic["failures"]], ["tests::long_panic_test"])

        rerun = self._run_case("08_passing_rerun", previous_failures=one["failures"])
        self.assertEqual(rerun["outcome"], "pass")
        self.assertEqual(rerun["coverage"], "complete")
        self.assertEqual(rerun["previous_failures"], one["failures"])

    def test_nits_and_edge_cases(self) -> None:
        # Nit 7: importing this test module must not shadow the exported chore callable.
        import importlib
        chores_pkg = importlib.import_module(__package__)
        self.assertTrue(callable(chores_pkg.test_failure_summary))
        self.assertIs(chores_pkg.test_failure_summary, test_failure_summary)

        # Nit 1: Python separator check ignores stray ERROR/FAIL lines printed inside test stdout.
        py_with_stray = (
            "test_logging (test_demo.DemoTest) ... ERROR: fake_test (test_demo.DemoTest)\n"
            "ok\n"
            "----------------------------------------------------------------------\n"
            "Ran 1 test in 0.001s\n\n"
            "OK\n"
        )
        rec_py = summarize_test_output(py_with_stray, exit_status=0, lane="python-scripts")
        self.assertEqual(rec_py["outcome"], "pass")
        self.assertEqual(rec_py["failures"], [])

        # Nit 2: When multiple crates compile and artifact path does not identify the crate,
        # do not fall back to the last compiled dependency crate.
        multi_dep = (
            "   Compiling dep_alpha v0.1.0\n"
            "   Compiling dep_beta v0.2.0\n"
            "     Running tests/custom.rs (target/debug/deps/custom-deadbeef01)\n"
            "\n"
            "running 1 test\n"
            "test t1 ... FAILED\n"
            "test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out\n"
        )
        rec_dep = summarize_test_output(
            multi_dep, exit_status=101, expected_suites=("tests/custom.rs",), lane="build-test"
        )
        self.assertEqual(rec_dep["outcome"], "failure")
        self.assertIsNone(rec_dep["suites"][0]["crate"])
        self.assertIsNone(rec_dep["failures"][0]["crate"])

        # Compile error with multiple compiled crates uses Cargo's `could not compile` crate name.
        multi_ce = (
            "   Compiling dep_alpha v0.1.0\n"
            "   Compiling my_real_crate v0.1.0\n"
            "   Compiling dep_gamma v0.3.0\n"
            "error[E0308]: mismatched types\n"
            "error: could not compile `my_real_crate` (lib test) due to 1 previous error\n"
        )
        rec_ce = summarize_test_output(multi_ce, exit_status=101, lane="build-test")
        self.assertEqual(rec_ce["outcome"], "failure")
        self.assertEqual(rec_ce["failures"][0]["crate"], "my_real_crate")

        # Nit 3: Full GitHub Actions job logs with multiple distinct ##[group]Run steps
        # (including two non-test actions/checkout steps, as in ci.yml) parse cleanly.
        clean_text = (RUST_DIR / "01_clean.log").read_text(encoding="utf-8")
        full_job = (
            "##[group]Run actions/checkout@11bd7190\n"
            "checked out Broadsword\n"
            "##[endgroup]\n"
            "##[group]Run actions/checkout@11bd7190\n"
            "checked out Forge\n"
            "##[endgroup]\n"
            "##[group]Run cargo fmt --check\n"
            "##[endgroup]\n"
            "##[group]Run cargo test --lib\n"
            + clean_text
            + "\n##[endgroup]\n"
            "##[group]Run echo done\n"
            "done\n"
            "##[endgroup]\n"
        )
        rec_full = summarize_test_output(
            full_job, exit_status=0, expected_suites=("unittests src/lib.rs",), lane="build-test"
        )
        self.assertEqual(rec_full["outcome"], "pass")
        self.assertEqual(rec_full["coverage"], "complete")
        self.assertEqual(rec_full["anomalies"], [])

        # Nit 4: Test binary crash (SIGSEGV / signal 11) counts as concrete failure evidence.
        crash_log = (
            "   Compiling ppm_crash v0.1.0 (/tmp/ppm/crash)\n"
            "     Running unittests src/lib.rs (/tmp/target/debug/build/ppm_crash/abcdef1234/out/ppm_crash-abcdef1234)\n"
            "\n"
            "running 2 tests\n"
            "test tests::ok_first ... ok\n"
            "error: test failed, to rerun pass `--lib`\n\n"
            "Caused by:\n"
            "  process didn't exit successfully: `/tmp/target/debug/build/ppm_crash/abcdef1234/out/ppm_crash-abcdef1234` (signal: 11, SIGSEGV: invalid memory reference)\n"
        )
        rec_crash = summarize_test_output(
            crash_log, exit_status=101, expected_suites=("unittests src/lib.rs",), lane="build-test"
        )
        self.assertEqual(rec_crash["outcome"], "failure")
        self.assertEqual(rec_crash["coverage"], "unknown")
        self.assertEqual(len(rec_crash["failures"]), 1)
        self.assertEqual(rec_crash["failures"][0]["kind"], "crash")
        self.assertEqual(rec_crash["failures"][0]["crate"], "ppm_crash")
        self.assertEqual(rec_crash["failures"][0]["suite"], "unittests src/lib.rs")
        # Contradiction (exit_status=0 with a crash) returns unknown, never pass.
        rec_crash_zero = summarize_test_output(
            crash_log, exit_status=0, expected_suites=("unittests src/lib.rs",), lane="build-test"
        )
        self.assertEqual(rec_crash_zero["outcome"], "unknown")


class FailureSummaryChallengeTests(unittest.TestCase):
    """1,334 mechanically derived challenge inputs from the 33 real CI logs; none may return pass."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads((CI_DIR / "manifest.json").read_text(encoding="utf-8"))
        cls.texts = {e["file"]: _read_ci(e) for e in cls.manifest}

    def test_1334_mechanical_challenge_cases_never_return_pass(self) -> None:
        rust_entries = [e for e in self.manifest if e["lane"] == "build-test"]
        py_entries = [e for e in self.manifest if e["lane"] != "build-test"]
        self.assertEqual(len(rust_entries), 11)
        self.assertEqual(len(py_entries), 22)

        outcomes_by_category: dict[str, Counter[str]] = {}

        def record(cat: str, rec: dict, detail: str) -> None:
            outcomes_by_category.setdefault(cat, Counter())[rec["outcome"]] += 1
            self.assertNotEqual(rec["outcome"], "pass", f"{cat} returned pass: {detail}")

        # 1. 253 single missing Rust summaries (11 logs * 23 summaries)
        for e in rust_entries:
            lines = normalize_lines(self.texts[e["file"]])
            res_indices = [i for i, l in enumerate(lines) if l.startswith("test result:")]
            self.assertEqual(len(res_indices), 23)
            for idx in res_indices:
                damaged = "\n".join(lines[:idx] + lines[idx + 1:])
                rec = summarize_test_output(
                    damaged, expected_suites=EXPECTED_RUST_SUITES, lane="build-test"
                )
                record("missing_rust_summary", rec, f"{e['file']} drop L{idx + 1}")

        # 2. 242 mid-suite early stops (11 logs * 22 cut points right after `running N tests`)
        for e in rust_entries:
            lines = normalize_lines(self.texts[e["file"]])
            run_indices = [i for i, l in enumerate(lines) if re.match(r"^running \d+ tests?$", l)]
            self.assertEqual(len(run_indices), 23)
            for cut_idx in run_indices[1:]:
                # Stop right after the running header (leaves an unclosed suite).
                truncated_log = "\n".join(lines[: cut_idx + 1])
                rec = summarize_test_output(
                    truncated_log, expected_suites=EXPECTED_RUST_SUITES, lane="build-test"
                )
                record("early_stop_mid_suite", rec, f"{e['file']} cut L{cut_idx + 1}")

        # 2b. 242 suite-boundary cuts WITH inventory (11 logs * 22 cuts right after `test result: ok.`)
        # 2c. 242 suite-boundary cuts WITHOUT inventory (11 logs * 22 cuts right after `test result: ok.`)
        for e in rust_entries:
            lines = normalize_lines(self.texts[e["file"]])
            res_indices = [i for i, l in enumerate(lines) if l.startswith("test result: ok.")]
            self.assertEqual(len(res_indices), 23)
            for res_idx in res_indices[:-1]:
                boundary_log = "\n".join(lines[: res_idx + 1])
                rec_with = summarize_test_output(
                    boundary_log, expected_suites=EXPECTED_RUST_SUITES, lane="build-test"
                )
                record("early_stop_boundary_with_inventory", rec_with, f"{e['file']} boundary+inv L{res_idx + 1}")
                self.assertEqual(rec_with["coverage"], "unknown")

                rec_without = summarize_test_output(
                    boundary_log, expected_suites=None, lane="build-test"
                )
                record("early_stop_boundary_no_inventory", rec_without, f"{e['file']} boundary-noinv L{res_idx + 1}")
                self.assertEqual(rec_without["coverage"], "unknown")
                self.assertIn("rust_inventory_unchecked", rec_without["anomalies"])

        # 3. 231 single test outcomes flipped to FAILED with unchanged totals (11 logs * 21 non-empty suites)
        for e in rust_entries:
            lines = normalize_lines(self.texts[e["file"]])
            suite_ok_indices: list[int] = []
            in_suite = False
            picked = False
            for i, line in enumerate(lines):
                if re.match(r"^running \d+ tests?$", line):
                    in_suite = True
                    picked = False
                elif in_suite and not picked and re.match(r"^test .+ \.\.\. ok$", line):
                    suite_ok_indices.append(i)
                    picked = True
                elif line.startswith("test result:"):
                    in_suite = False
            self.assertEqual(len(suite_ok_indices), 21, e["file"])
            for idx in suite_ok_indices:
                mutated = list(lines)
                mutated[idx] = re.sub(r" \.\.\. ok$", " ... FAILED", mutated[idx])
                rec = summarize_test_output(
                    "\n".join(mutated), expected_suites=EXPECTED_RUST_SUITES, lane="build-test"
                )
                record("flipped_rust_outcome", rec, f"{e['file']} flip L{idx + 1}")
                self.assertTrue(rec["failures"], f"flipped failure ID missing for {e['file']} L{idx + 1}")

        # 4. 88 damaged Python reports (22 logs * 4 mechanical damages)
        for e in py_entries:
            lines = normalize_lines(self.texts[e["file"]])
            ran_idx = next(i for i, l in enumerate(lines) if re.match(r"^Ran \d+ tests? in ", l))
            stat_idx = next(
                i for i in range(ran_idx + 1, len(lines)) if re.match(r"^(OK|FAILED)\b", lines[i])
            )
            # Damage A: remove Ran line
            rec_a = summarize_test_output("\n".join(lines[:ran_idx] + lines[ran_idx + 1:]), lane=e["lane"])
            record("damaged_python", rec_a, f"{e['file']} drop Ran")
            # Damage B: remove OK/FAILED line
            rec_b = summarize_test_output("\n".join(lines[:stat_idx] + lines[stat_idx + 1:]), lane=e["lane"])
            record("damaged_python", rec_b, f"{e['file']} drop status")
            # Damage C: corrupt status line (missing closing paren or garbage)
            mut_c = list(lines)
            mut_c[stat_idx] = mut_c[stat_idx].rstrip(")") if ")" in mut_c[stat_idx] else mut_c[stat_idx] + " (broken"
            rec_c = summarize_test_output("\n".join(mut_c), lane=e["lane"])
            record("damaged_python", rec_c, f"{e['file']} corrupt status")
            # Damage D: zero tests reported
            mut_d = list(lines)
            mut_d[ran_idx] = re.sub(r"^Ran \d+ tests?", "Ran 0 tests", mut_d[ran_idx])
            rec_d = summarize_test_output("\n".join(mut_d), lane=e["lane"])
            record("damaged_python", rec_d, f"{e['file']} zero tests")

        # 5. 16 exit or transport inconsistencies
        sample_rust = self.texts[rust_entries[0]["file"]]
        sample_py_ok = self.texts[next(e for e in py_entries if e["conclusion"] == "success")["file"]]
        sample_py_fail = self.texts[next(e for e in py_entries if e["conclusion"] == "failure")["file"]]
        sample_clients = self.texts[next(e for e in py_entries if e["lane"] == "python-clients")["file"]]
        ctrl_one_fail = (RUST_DIR / "02_one_failure.log").read_text(encoding="utf-8")
        ctrl_e0308 = (RUST_DIR / "04_compile_error_e0308.log").read_text(encoding="utf-8")

        exit_transport_cases = [
            ("nonzero_exit_rust_ok", sample_rust, {"exit_status": 1, "expected_suites": EXPECTED_RUST_SUITES}),
            ("nonzero_exit_rust_101", sample_rust, {"exit_status": 101, "expected_suites": EXPECTED_RUST_SUITES}),
            ("nonzero_exit_py_ok", sample_py_ok, {"exit_status": 1}),
            ("nonzero_exit_clients_ok", sample_clients, {"exit_status": 2}),
            ("zero_exit_py_fail", sample_py_fail, {"exit_status": 0}),
            ("zero_exit_rust_fail", ctrl_one_fail, {"exit_status": 0}),
            ("zero_exit_compile_err", ctrl_e0308, {"exit_status": 0}),
            ("truncated_rust_no_inv", sample_rust, {"exit_status": 0, "truncated": True}),
            ("truncated_py_no_inv", sample_py_ok, {"exit_status": 0, "truncated": True}),
            ("truncated_clients_no_inv", sample_clients, {"exit_status": 0, "truncated": True}),
            ("banner_trunc_rust_no_inv", "[tool result truncated: only the last 20000 of 98000 characters are shown]\n" + sample_rust, {"exit_status": 0}),
            ("banner_trunc_py_no_inv", "[tool result truncated: only the last 20000 of 35000 characters are shown]\n" + sample_py_ok, {"exit_status": 0}),
            ("truncated_incomplete_inv", "\n".join(normalize_lines(sample_rust)[:-30]), {"exit_status": 0, "truncated": True, "expected_suites": EXPECTED_RUST_SUITES}),
            ("embedded_exit_1_rust", sample_rust + "\n##[error]Process completed with exit code 1.\n", {"exit_status": 0}),
            ("embedded_exit_1_py", sample_py_ok + "\n##[error]Process completed with exit code 1.\n", {"exit_status": 0}),
            ("embedded_exit_2_no_arg", sample_clients + "\n##[error]Process completed with exit code 2.\n", {}),
        ]
        self.assertEqual(len(exit_transport_cases), 16)
        for label, txt, kw in exit_transport_cases:
            record("exit_or_transport", summarize_test_output(txt, **kw), label)

        # 6. 20 focused cases including duplicates and mixed attempts
        ctrl_clean = (RUST_DIR / "01_clean.log").read_text(encoding="utf-8")
        ctrl_rerun = (RUST_DIR / "08_passing_rerun.log").read_text(encoding="utf-8")
        py_ok_norm = "\n".join(normalize_lines(sample_py_ok))
        py_fail_norm = "\n".join(normalize_lines(sample_py_fail))
        rust_norm_lines = normalize_lines(sample_rust)

        focused_cases = [
            ("dup_rust_clean", ctrl_clean + "\n" + ctrl_clean, {"exit_status": 0}),
            ("dup_rust_ci_suite", sample_rust + "\n     Running tests\\cli.rs (cli)\nrunning 1 test\ntest x ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\n", {"exit_status": 0}),
            ("dup_py_ok", py_ok_norm + "\n" + py_ok_norm, {"exit_status": 0, "lane": "python-scripts"}),
            ("dup_py_clients", sample_clients + "\n" + sample_clients, {"exit_status": 0, "lane": "python-clients"}),
            ("mixed_rust_fail_then_pass", ctrl_one_fail + "\n" + ctrl_rerun, {"exit_status": 0}),
            ("mixed_rust_pass_then_fail", ctrl_rerun + "\n" + ctrl_one_fail, {"exit_status": 101}),
            ("mixed_py_fail_then_pass", py_fail_norm + "\n" + py_ok_norm, {"exit_status": 0, "lane": "python-scripts"}),
            ("mixed_py_pass_then_fail", py_ok_norm + "\n" + py_fail_norm, {"exit_status": 1, "lane": "python-scripts"}),
            ("mixed_runners_single_lane", ctrl_clean + "\n" + py_ok_norm, {"exit_status": 0, "lane": "build-test"}),
            ("mixed_attempt_markers", "run_attempt: 1\n" + ctrl_clean + "\nrun_attempt: 2\n", {"exit_status": 0}),
            ("double_actions_run_group", "##[group]Run cargo test\n" + ctrl_clean + "\n##[group]Run cargo test\n", {"exit_status": 0}),
            ("conflicting_same_test_outcomes", "running 2 tests\ntest a ... FAILED\ntest a ... ok\ntest result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\n", {}),
            ("malformed_rust_summary", "running 1 test\ntest a ... ok\ntest result: ok. broken summary\n", {"exit_status": 0}),
            ("orphan_rust_summary", "test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\n", {"exit_status": 0}),
            ("rust_declared_mismatch", "running 3 tests\ntest a ... ok\ntest b ... ok\ntest result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\n", {"exit_status": 0}),
            ("py_ok_with_failures_detail", "Ran 5 tests in 0.01s\n\nOK (failures=1)\n", {"exit_status": 0}),
            ("py_skipped_exceeds_ran", "Ran 5 tests in 0.01s\n\nOK (skipped=99)\n", {"exit_status": 0}),
            ("py_failed_zero_counts", "Ran 5 tests in 0.01s\n\nFAILED (failures=0)\n", {"exit_status": 1}),
            ("py_headings_with_ok_summary", py_fail_norm.replace("FAILED (failures=8, errors=10)", "OK (skipped=0)"), {}),
            ("empty_log_exit_0", "", {"exit_status": 0}),
        ]
        self.assertEqual(len(focused_cases), 20)
        for label, txt, kw in focused_cases:
            record("focused_duplicates_mixed", summarize_test_output(txt, **kw), label)

        # 9. bs_cargo receipt-vs-log contradictions derived from real saved bs_cargo fixtures.
        bs_manifest = json.loads((BS_CARGO_DIR / "manifest.json").read_text(encoding="utf-8"))
        bs_clean_rcpt = json.loads((BS_CARGO_DIR / "01_clean.receipt.json").read_text(encoding="utf-8"))
        bs_clean_log = (BS_CARGO_DIR / "01_clean.log").read_text(encoding="utf-8")
        bs_clean_run_101 = bs_clean_log.replace("run exit 0 in", "run exit 101 in", 1)
        bs_clean_compile_101 = bs_clean_log.replace("compile exit 0 in", "compile exit 101 in", 1)
        self.assertNotEqual(bs_clean_run_101, bs_clean_log)
        self.assertNotEqual(bs_clean_compile_101, bs_clean_log)

        bs_contradiction_cases: list[tuple[str, dict, tuple[str, ...]]] = [
            (
                "bs_clean_log_run_exit_101",
                summarize_bs_cargo_receipt(
                    bs_clean_rcpt,
                    text=bs_clean_run_101,
                    expected_suites=("unittests src/lib.rs",),
                    lane="build-test",
                ),
                (
                    "receipt_key_lines_exit_mismatch:run:101!=0",
                    "receipt_failed_phase_contradiction:run",
                    "receipt_last_phase_exit_mismatch:101!=0",
                ),
            ),
            (
                "bs_clean_log_and_kl_run_exit_101_receipt_ok",
                summarize_bs_cargo_receipt(
                    {
                        **bs_clean_rcpt,
                        "key_lines": [
                            kl.replace("run exit 0 in", "run exit 101 in")
                            for kl in bs_clean_rcpt["key_lines"]
                        ],
                    },
                    text=bs_clean_run_101,
                    expected_suites=("unittests src/lib.rs",),
                    lane="build-test",
                ),
                (
                    "receipt_failed_phase_contradiction:run",
                    "receipt_last_phase_exit_mismatch:101!=0",
                ),
            ),
            (
                "bs_clean_log_run_exit_101_empty_kl",
                summarize_bs_cargo_receipt(
                    {**bs_clean_rcpt, "key_lines": []},
                    text=bs_clean_run_101,
                    expected_suites=("unittests src/lib.rs",),
                    lane="build-test",
                ),
                (
                    "receipt_failed_phase_contradiction:run",
                    "receipt_last_phase_exit_mismatch:101!=0",
                ),
            ),
            (
                "bs_clean_log_compile_exit_101",
                summarize_bs_cargo_receipt(
                    bs_clean_rcpt,
                    text=bs_clean_compile_101,
                    expected_suites=("unittests src/lib.rs",),
                    lane="build-test",
                ),
                (
                    "receipt_key_lines_exit_mismatch:compile:101!=0",
                    "receipt_failed_phase_contradiction:compile",
                ),
            ),
            (
                "bs_clean_kl_run_exit_101_log_ok",
                summarize_bs_cargo_receipt(
                    {
                        **bs_clean_rcpt,
                        "key_lines": [
                            kl.replace("run exit 0 in", "run exit 101 in")
                            for kl in bs_clean_rcpt["key_lines"]
                        ],
                    },
                    text=bs_clean_log,
                    expected_suites=("unittests src/lib.rs",),
                    lane="build-test",
                ),
                (
                    "receipt_key_lines_exit_mismatch:run:0!=101",
                    "receipt_failed_phase_contradiction:run",
                ),
            ),
            (
                "bs_clean_receipt_fail_101_log_exit_0",
                summarize_bs_cargo_receipt(
                    {
                        **bs_clean_rcpt,
                        "ok": False,
                        "summary": "run failed | cargo-test | exit 101",
                        "counts": {"phases": 2, "exit_code": 101},
                    },
                    text=bs_clean_log,
                    expected_suites=("unittests src/lib.rs",),
                    lane="build-test",
                ),
                ("receipt_last_phase_exit_mismatch:0!=101",),
            ),
            (
                "bs_clean_receipt_summary_failed_ok_true",
                summarize_bs_cargo_receipt(
                    {**bs_clean_rcpt, "summary": "run failed | cargo-test | exit 101"},
                    text=bs_clean_log,
                    expected_suites=("unittests src/lib.rs",),
                    lane="build-test",
                ),
                ("receipt_failed_phase_contradiction:run",),
            ),
            (
                "bs_clean_same_bytes_wrong_log_path",
                summarize_test_output(
                    bs_clean_log,
                    cargo_receipt=BS_CARGO_DIR / "01_clean.receipt.json",
                    log_path=BS_CARGO_DIR / "01_clean_other_run.log",
                    expected_suites=("unittests src/lib.rs",),
                    lane="build-test",
                ),
                ("receipt_log_path_mismatch",),
            ),
        ]
        # Pair every saved fixture's log with every OTHER fixture's receipt (4 * 3 = 12 cross-pairs).
        cross_expected: dict[tuple[str, str], tuple[str, ...]] = {
            ("01_clean", "02_no_run"): (
                "receipt_log_path_mismatch",
                "receipt_phase_count_mismatch:3!=1",
            ),
            ("01_clean", "03_failing_test"): (
                "receipt_log_path_mismatch",
                "receipt_key_lines_exit_mismatch:run:0!=101",
                "receipt_last_phase_exit_mismatch:0!=101",
            ),
            ("01_clean", "04_compile_error_e0308"): (
                "receipt_log_path_mismatch",
                "receipt_key_lines_exit_mismatch:compile:0!=101",
                "receipt_phase_count_mismatch:2!=1",
                "receipt_last_phase_exit_mismatch:0!=101",
            ),
            ("02_no_run", "01_clean"): (
                "receipt_log_path_mismatch",
                "receipt_phase_count_mismatch:3!=2",
            ),
            ("02_no_run", "03_failing_test"): (
                "receipt_log_path_mismatch",
                "receipt_phase_count_mismatch:3!=2",
                "receipt_last_phase_exit_mismatch:0!=101",
            ),
            ("02_no_run", "04_compile_error_e0308"): (
                "receipt_log_path_mismatch",
                "receipt_phase_count_mismatch:2!=1",
                "receipt_last_phase_exit_mismatch:0!=101",
            ),
            ("03_failing_test", "01_clean"): (
                "receipt_log_path_mismatch",
                "receipt_key_lines_exit_mismatch:run:101!=0",
                "receipt_failed_phase_contradiction:run",
                "receipt_last_phase_exit_mismatch:101!=0",
            ),
            ("03_failing_test", "02_no_run"): (
                "receipt_log_path_mismatch",
                "receipt_phase_count_mismatch:3!=1",
                "receipt_failed_phase_contradiction:run",
                "receipt_last_phase_exit_mismatch:101!=0",
            ),
            ("03_failing_test", "04_compile_error_e0308"): (
                "receipt_log_path_mismatch",
                "receipt_key_lines_exit_mismatch:compile:0!=101",
                "receipt_phase_count_mismatch:2!=1",
            ),
            ("04_compile_error_e0308", "01_clean"): (
                "receipt_log_path_mismatch",
                "receipt_key_lines_exit_mismatch:compile:101!=0",
                "receipt_failed_phase_contradiction:compile",
                "receipt_last_phase_exit_mismatch:101!=0",
            ),
            ("04_compile_error_e0308", "02_no_run"): (
                "receipt_log_path_mismatch",
                "receipt_phase_count_mismatch:2!=1",
                "receipt_failed_phase_contradiction:compile",
                "receipt_last_phase_exit_mismatch:101!=0",
            ),
            ("04_compile_error_e0308", "03_failing_test"): (
                "receipt_log_path_mismatch",
                "receipt_key_lines_exit_mismatch:compile:101!=0",
            ),
        }
        for log_entry in bs_manifest:
            log_file = BS_CARGO_DIR / log_entry["log_file"]
            log_txt = log_file.read_text(encoding="utf-8")
            for rcpt_entry in bs_manifest:
                if rcpt_entry["name"] == log_entry["name"]:
                    continue
                rcpt_file = BS_CARGO_DIR / rcpt_entry["receipt_file"]
                bs_contradiction_cases.append(
                    (
                        f"bs_cross_{log_entry['name']}_with_{rcpt_entry['name']}",
                        summarize_test_output(
                            log_txt,
                            cargo_receipt=rcpt_file,
                            log_path=log_file,
                            expected_suites=("unittests src/lib.rs",),
                            lane="build-test",
                        ),
                        cross_expected[(log_entry["name"], rcpt_entry["name"])],
                    )
                )
        self.assertEqual(len(bs_contradiction_cases), 20)
        for label, rec, expected_anomalies in bs_contradiction_cases:
            record("bs_cargo_receipt_contradictions", rec, label)
            self.assertEqual(rec["outcome"], "unknown", label)
            for anomaly in expected_anomalies:
                self.assertIn(anomaly, rec["anomalies"], f"{label}: {rec['anomalies']}")

        expected_category_outcomes = {
            "missing_rust_summary": {"unknown": 253},
            "early_stop_mid_suite": {"unknown": 242},
            "early_stop_boundary_with_inventory": {"unknown": 242},
            "early_stop_boundary_no_inventory": {"unknown": 242},
            "flipped_rust_outcome": {"failure": 231},
            "damaged_python": {"failure": 4, "unknown": 84},
            "exit_or_transport": {"unknown": 16},
            "focused_duplicates_mixed": {"failure": 2, "unknown": 18},
            "bs_cargo_receipt_contradictions": {"unknown": 20},
        }
        actual_category_outcomes = {k: dict(v) for k, v in outcomes_by_category.items()}
        self.assertEqual(actual_category_outcomes, expected_category_outcomes)

        total_cases = sum(sum(c.values()) for c in outcomes_by_category.values())
        self.assertEqual(total_cases, 1354)
        total_pass = sum(c["pass"] for c in outcomes_by_category.values())
        self.assertEqual(total_pass, 0)


class FailureSummaryBsCargoReceiptTests(unittest.TestCase):
    """Verify real bs_cargo compile (--no-run) vs run receipts via saved real runs (all OSes) and live runs (POSIX)."""

    def _stage_saved_bs_cargo_receipts(self, tmp_p: Path, *, crlf: bool = False) -> dict[str, dict]:
        """Copy real captured bs_cargo receipts/logs into tmp_p with OS-native absolute log_paths."""
        manifest = json.loads((BS_CARGO_DIR / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest), 4)
        staged: dict[str, dict] = {}
        stage_dir = tmp_p / ("saved_crlf" if crlf else "saved")
        stage_dir.mkdir(parents=True, exist_ok=True)
        for entry in manifest:
            rcpt = json.loads((BS_CARGO_DIR / entry["receipt_file"]).read_text(encoding="utf-8"))
            log_text = (BS_CARGO_DIR / entry["log_file"]).read_text(encoding="utf-8")
            if crlf:
                log_text = log_text.replace("\n", "\r\n")
            staged_log = stage_dir / entry["log_file"]
            staged_log.write_bytes(log_text.encode("utf-8"))
            rcpt["log_path"] = str(staged_log)
            staged[entry["name"]] = rcpt
        return staged

    def _assert_bs_cargo_receipt_suite(
        self,
        *,
        clean_rcpt: dict,
        norun_rcpt: dict,
        fail_rcpt: dict,
        e0308_rcpt: dict,
        logs: Path,
        tmp_p: Path,
    ) -> None:
        # 1. Clean 2-phase bs_cargo test (compile --no-run + run)
        self.assertTrue(clean_rcpt["ok"])
        self.assertEqual(clean_rcpt["counts"], {"phases": 2, "exit_code": 0})

        clean_sum = summarize_bs_cargo_receipt(
            clean_rcpt, expected_suites=("unittests src/lib.rs",), lane="build-test"
        )
        self.assertEqual(clean_sum["outcome"], "pass")
        self.assertEqual(clean_sum["coverage"], "complete")
        self.assertEqual(clean_sum["counts"], {"passed": 1, "failed": 0, "ignored": 0, "skipped": 0})
        self.assertEqual(clean_sum["evidence"]["log_path"], clean_rcpt["log_path"])
        cr = clean_sum["cargo_receipt"]
        self.assertEqual(cr["exit_code"], 0)
        self.assertEqual(cr["phases_count"], 2)
        self.assertEqual([p["name"] for p in cr["phases"]], ["compile", "run"])
        self.assertTrue(cr["phases"][0]["no_run"])
        self.assertFalse(cr["phases"][1]["no_run"])
        self.assertIsNone(cr["failed_phase"])
        self.assertFalse(cr["compile_only"])

        # Without expected_suites, even a clean bs_cargo receipt never returns pass.
        clean_no_inv = summarize_bs_cargo_receipt(clean_rcpt, lane="build-test")
        self.assertEqual(clean_no_inv["outcome"], "unknown")
        self.assertEqual(clean_no_inv["coverage"], "unknown")
        self.assertIn("rust_inventory_unchecked", clean_no_inv["anomalies"])

        # Direct in-process chore call accepting the bs_cargo ChoreResult dict itself.
        chore_clean = test_failure_summary(
            clean_rcpt, expected_suites=("unittests src/lib.rs",), log_dir=logs
        )
        self.assertTrue(chore_clean["ok"])
        self.assertEqual(chore_clean["counts"]["passed"], 1)
        self.assertEqual(
            json.loads(Path(chore_clean["log_path"]).read_text(encoding="utf-8"))["outcome"],
            "pass",
        )

        # 2. Compile-only bs_cargo test --no-run: must never return pass.
        self.assertTrue(norun_rcpt["ok"])
        self.assertEqual(norun_rcpt["counts"], {"phases": 1, "exit_code": 0})
        norun_sum = summarize_bs_cargo_receipt(
            norun_rcpt, expected_suites=("unittests src/lib.rs",), lane="build-test"
        )
        self.assertEqual(norun_sum["outcome"], "unknown")
        self.assertEqual(norun_sum["coverage"], "unknown")
        self.assertTrue(norun_sum["cargo_receipt"]["compile_only"])
        self.assertIn("compile_only_no_run", norun_sum["anomalies"])

        # 3. Failing test 2-phase bs_cargo test (compile exit 0, run exit 101).
        self.assertFalse(fail_rcpt["ok"])
        self.assertEqual(fail_rcpt["counts"], {"phases": 2, "exit_code": 101})
        fail_sum = summarize_bs_cargo_receipt(
            fail_rcpt, expected_suites=("unittests src/lib.rs",), lane="build-test"
        )
        self.assertEqual(fail_sum["outcome"], "failure")
        self.assertEqual(fail_sum["coverage"], "complete")
        self.assertEqual(fail_sum["cargo_receipt"]["failed_phase"], "run")
        self.assertEqual([p["exit_code"] for p in fail_sum["cargo_receipt"]["phases"]], [0, 101])
        self.assertEqual([f["id"] for f in fail_sum["failures"]], ["tests::beta_fails"])
        self.assertEqual(fail_sum["failures"][0]["crate"], "ppm_bs_fail")
        norm_fail_lines = normalize_lines(Path(fail_rcpt["log_path"]).read_text(encoding="utf-8"))
        self.assertIn("tests::beta_fails", norm_fail_lines[fail_sum["failures"][0]["line"] - 1])

        # Receipt JSON file via CLI (both as sole input and via --cargo-receipt alongside raw log).
        fail_rcpt_path = tmp_p / "fail_receipt.json"
        fail_rcpt_path.write_text(json.dumps(fail_rcpt), encoding="utf-8")
        repo_root = Path(__file__).resolve().parents[2]
        for argv in (
            [str(fail_rcpt_path), "--expected-suites", "unittests src/lib.rs", "--log-dir", str(logs)],
            [fail_rcpt["log_path"], "--cargo-receipt", str(fail_rcpt_path), "--expected-suites", "unittests src/lib.rs", "--log-dir", str(logs)],
        ):
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "scripts.chores.failure_summary", *argv],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(proc.stderr, "")
            cli_res = json.loads(proc.stdout)
            self.assertEqual(cli_res["counts"]["failed"], 1)
            self.assertEqual(cli_res["counts"]["failures_indexed"], 1)
            doc = json.loads(Path(cli_res["log_path"]).read_text(encoding="utf-8"))
            self.assertEqual(doc["outcome"], "failure")
            self.assertEqual(doc["cargo_receipt"]["failed_phase"], "run")
            self.assertEqual(doc["evidence"]["log_path"], fail_rcpt["log_path"])

        # 4. Compile error E0308 1-phase bs_cargo test (compile exit 101, run never starts).
        self.assertFalse(e0308_rcpt["ok"])
        self.assertEqual(e0308_rcpt["counts"], {"phases": 1, "exit_code": 101})
        e0308_sum = summarize_bs_cargo_receipt(e0308_rcpt, lane="build-test")
        self.assertEqual(e0308_sum["outcome"], "failure")
        self.assertEqual(e0308_sum["coverage"], "unknown")
        self.assertEqual(e0308_sum["cargo_receipt"]["failed_phase"], "compile")
        self.assertFalse(e0308_sum["cargo_receipt"]["compile_only"])
        self.assertEqual([f["id"] for f in e0308_sum["failures"]], ["error[E0308]"])
        self.assertEqual(e0308_sum["failures"][0]["crate"], "ppm_bs_e0308")

        # 5. Receipt contradictions never return pass.
        bad_exit = summarize_bs_cargo_receipt(
            fail_rcpt, exit_status=0, expected_suites=("unittests src/lib.rs",)
        )
        self.assertEqual(bad_exit["outcome"], "unknown")
        self.assertIn("receipt_exit_status_mismatch:0!=101", bad_exit["anomalies"])

        bad_ok = dict(clean_rcpt, ok=False)
        bad_ok_sum = summarize_bs_cargo_receipt(
            bad_ok, expected_suites=("unittests src/lib.rs",)
        )
        self.assertEqual(bad_ok_sum["outcome"], "unknown")
        self.assertIn("receipt_ok_exit_mismatch", bad_ok_sum["anomalies"])

        bad_phases = dict(norun_rcpt, counts={"phases": 2, "exit_code": 0})
        bad_phases_sum = summarize_bs_cargo_receipt(
            bad_phases, expected_suites=("unittests src/lib.rs",)
        )
        self.assertEqual(bad_phases_sum["outcome"], "unknown")
        self.assertIn("receipt_phase_count_mismatch:1!=2", bad_phases_sum["anomalies"])

    def test_saved_real_bs_cargo_receipts_compile_vs_run_and_cli(self) -> None:
        """Verify committed real bs_cargo receipts/logs on every OS (including Windows and CRLF)."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            logs = tmp_p / "logs"

            # Direct committed receipt files with relative sibling log_path resolve cleanly.
            direct_clean = summarize_bs_cargo_receipt(
                BS_CARGO_DIR / "01_clean.receipt.json",
                expected_suites=("unittests src/lib.rs",),
                lane="build-test",
            )
            self.assertEqual(direct_clean["outcome"], "pass")
            self.assertEqual(direct_clean["coverage"], "complete")

            direct_chore = test_failure_summary(
                BS_CARGO_DIR / "03_failing_test.receipt.json",
                expected_suites=("unittests src/lib.rs",),
                log_dir=logs,
            )
            self.assertTrue(direct_chore["ok"])
            self.assertEqual(direct_chore["counts"]["failed"], 1)

            # Full receipt suite with OS-native absolute log_paths (LF and CRLF).
            staged_lf = self._stage_saved_bs_cargo_receipts(tmp_p, crlf=False)
            self._assert_bs_cargo_receipt_suite(
                clean_rcpt=staged_lf["01_clean"],
                norun_rcpt=staged_lf["02_no_run"],
                fail_rcpt=staged_lf["03_failing_test"],
                e0308_rcpt=staged_lf["04_compile_error_e0308"],
                logs=logs,
                tmp_p=tmp_p,
            )

            staged_crlf = self._stage_saved_bs_cargo_receipts(tmp_p, crlf=True)
            for key in ("01_clean", "02_no_run", "03_failing_test", "04_compile_error_e0308"):
                lf_rec = summarize_bs_cargo_receipt(
                    staged_lf[key], expected_suites=("unittests src/lib.rs",), lane="build-test"
                )
                crlf_rec = summarize_bs_cargo_receipt(
                    staged_crlf[key], expected_suites=("unittests src/lib.rs",), lane="build-test"
                )
                self.assertEqual(lf_rec["input_sha256"], crlf_rec["input_sha256"], key)
                self.assertEqual(lf_rec["outcome"], crlf_rec["outcome"], key)
                self.assertEqual(lf_rec["failures"], crlf_rec["failures"], key)
                self.assertEqual(
                    lf_rec["cargo_receipt"]["phases"], crlf_rec["cargo_receipt"]["phases"], key
                )

    def test_bs_cargo_receipt_log_contradictions_and_path_mismatches(self) -> None:
        """Contradictory bs_cargo receipts/logs (phase exit, key_lines, log_path) always return unknown."""
        clean_rcpt = json.loads((BS_CARGO_DIR / "01_clean.receipt.json").read_text(encoding="utf-8"))
        clean_log = (BS_CARGO_DIR / "01_clean.log").read_text(encoding="utf-8")

        # 1. Log shows 'run exit 101' while libtest prints 'test result: ok' and receipt claims ok:true / exit_code:0.
        run_101_log = clean_log.replace("run exit 0 in", "run exit 101 in", 1)
        rec_run_101 = summarize_bs_cargo_receipt(
            clean_rcpt, text=run_101_log, expected_suites=("unittests src/lib.rs",), lane="build-test"
        )
        self.assertEqual(rec_run_101["outcome"], "unknown")
        self.assertEqual(rec_run_101["coverage"], "unknown")
        self.assertEqual(rec_run_101["cargo_receipt"]["failed_phase"], "run")
        self.assertIn("receipt_failed_phase_contradiction:run", rec_run_101["anomalies"])
        self.assertIn("receipt_last_phase_exit_mismatch:101!=0", rec_run_101["anomalies"])
        self.assertIn("receipt_key_lines_exit_mismatch:run:101!=0", rec_run_101["anomalies"])

        # Same contradiction even when key_lines also says run exit 101 (no key_lines/log disagreement).
        rcpt_kl_101 = {
            **clean_rcpt,
            "key_lines": [kl.replace("run exit 0 in", "run exit 101 in") for kl in clean_rcpt["key_lines"]],
        }
        rec_run_101_same_kl = summarize_bs_cargo_receipt(
            rcpt_kl_101, text=run_101_log, expected_suites=("unittests src/lib.rs",), lane="build-test"
        )
        self.assertEqual(rec_run_101_same_kl["outcome"], "unknown")
        self.assertIn("receipt_failed_phase_contradiction:run", rec_run_101_same_kl["anomalies"])
        self.assertIn("receipt_last_phase_exit_mismatch:101!=0", rec_run_101_same_kl["anomalies"])

        # 2. key_lines disagrees with log ('run exit 101' in key_lines vs 'run exit 0' in log).
        rec_kl_mismatch = summarize_bs_cargo_receipt(
            rcpt_kl_101, text=clean_log, expected_suites=("unittests src/lib.rs",), lane="build-test"
        )
        self.assertEqual(rec_kl_mismatch["outcome"], "unknown")
        self.assertEqual(rec_kl_mismatch["coverage"], "unknown")
        self.assertIn("receipt_key_lines_exit_mismatch:run:0!=101", rec_kl_mismatch["anomalies"])

        # 3. Receipt says ok:false / exit_code:101 while log's last phase exited 0.
        rcpt_fail_101 = {
            **clean_rcpt,
            "ok": False,
            "summary": "run failed | cargo-test | exit 101",
            "counts": {"phases": 2, "exit_code": 101},
        }
        rec_last_mismatch = summarize_bs_cargo_receipt(
            rcpt_fail_101, text=clean_log, expected_suites=("unittests src/lib.rs",), lane="build-test"
        )
        self.assertEqual(rec_last_mismatch["outcome"], "unknown")
        self.assertIn("receipt_last_phase_exit_mismatch:0!=101", rec_last_mismatch["anomalies"])

        # 4. log_path mismatch via --cargo-receipt CLI, chore file call, and dict path + cargo_receipt override.
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            logs = tmp_p / "logs"
            staged = self._stage_saved_bs_cargo_receipts(tmp_p, crlf=False)

            # Identical copy of 01_clean.log at a different path paired with 01_clean.receipt.json.
            copied_clean_log = tmp_p / "other_run_clean.log"
            copied_clean_log.write_text(clean_log, encoding="utf-8")
            chore_copied = test_failure_summary(
                copied_clean_log,
                cargo_receipt=BS_CARGO_DIR / "01_clean.receipt.json",
                expected_suites=("unittests src/lib.rs",),
                log_dir=logs,
            )
            doc_copied = json.loads(Path(chore_copied["log_path"]).read_text(encoding="utf-8"))
            self.assertEqual(doc_copied["outcome"], "unknown")
            self.assertEqual(doc_copied["coverage"], "unknown")
            self.assertIn("receipt_log_path_mismatch", doc_copied["anomalies"])

            # Dict path (01_clean) + cargo_receipt override (03_failing_test) and vice versa.
            for path_key, override_key in (
                ("01_clean", "03_failing_test"),
                ("03_failing_test", "01_clean"),
                ("04_compile_error_e0308", "03_failing_test"),
            ):
                chore_override = test_failure_summary(
                    staged[path_key],
                    cargo_receipt=staged[override_key],
                    expected_suites=("unittests src/lib.rs",),
                    log_dir=logs,
                )
                doc_override = json.loads(Path(chore_override["log_path"]).read_text(encoding="utf-8"))
                self.assertEqual(doc_override["outcome"], "unknown", (path_key, override_key))
                self.assertEqual(doc_override["coverage"], "unknown", (path_key, override_key))
                self.assertIn("receipt_log_path_mismatch", doc_override["anomalies"])

            # CLI --cargo-receipt pairing 01_clean.log with 03_failing_test.receipt.json.
            repo_root = Path(__file__).resolve().parents[2]
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "scripts.chores.failure_summary",
                    str(BS_CARGO_DIR / "01_clean.log"),
                    "--cargo-receipt",
                    str(BS_CARGO_DIR / "03_failing_test.receipt.json"),
                    "--expected-suites",
                    "unittests src/lib.rs",
                    "--log-dir",
                    str(logs),
                ],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(proc.stderr, "")
            cli_res = json.loads(proc.stdout)
            cli_doc = json.loads(Path(cli_res["log_path"]).read_text(encoding="utf-8"))
            self.assertEqual(cli_doc["outcome"], "unknown")
            self.assertEqual(cli_doc["coverage"], "unknown")
            self.assertIn("receipt_log_path_mismatch", cli_doc["anomalies"])

            # Matching relative --cargo-receipt pair still passes cleanly.
            chore_match = test_failure_summary(
                BS_CARGO_DIR / "01_clean.log",
                cargo_receipt=BS_CARGO_DIR / "01_clean.receipt.json",
                expected_suites=("unittests src/lib.rs",),
                log_dir=logs,
            )
            doc_match = json.loads(Path(chore_match["log_path"]).read_text(encoding="utf-8"))
            self.assertEqual(doc_match["outcome"], "pass")
            self.assertEqual(doc_match["coverage"], "complete")
            self.assertEqual(doc_match["anomalies"], [])

            # 5. OP-P3 #1: Caller-supplied phase-less text with a receipt whose key_lines have phase lines.
            raw_clean_rust_log = (RUST_DIR / "01_clean.log").read_text(encoding="utf-8")
            rec_phaseless_text = summarize_bs_cargo_receipt(
                clean_rcpt,
                text=raw_clean_rust_log,
                expected_suites=("unittests src/lib.rs",),
                lane="build-test",
            )
            self.assertEqual(rec_phaseless_text["outcome"], "unknown")
            self.assertEqual(rec_phaseless_text["coverage"], "unknown")
            self.assertIn("receipt_log_missing_phase_lines", rec_phaseless_text["anomalies"])

            rec_phaseless_direct = summarize_test_output(
                raw_clean_rust_log,
                cargo_receipt=clean_rcpt,
                expected_suites=("unittests src/lib.rs",),
                lane="build-test",
            )
            self.assertEqual(rec_phaseless_direct["outcome"], "unknown")
            self.assertEqual(rec_phaseless_direct["coverage"], "unknown")
            self.assertIn("receipt_log_missing_phase_lines", rec_phaseless_direct["anomalies"])

            # 6. OP-P3 #2: Receipt claims phases > 0 with zero phase evidence in both log and key_lines.
            empty_kl_rcpt = {**clean_rcpt, "key_lines": []}
            rec_zero_phase_ev = summarize_bs_cargo_receipt(
                empty_kl_rcpt,
                text=raw_clean_rust_log,
                expected_suites=("unittests src/lib.rs",),
                lane="build-test",
            )
            self.assertEqual(rec_zero_phase_ev["outcome"], "unknown")
            self.assertEqual(rec_zero_phase_ev["coverage"], "unknown")
            self.assertIn("receipt_phase_count_mismatch:0!=2", rec_zero_phase_ev["anomalies"])

            # 7. OP-P3 #3: Relative log_path resolves against receipt directory before CWD decoy.
            decoy_cwd = tmp_p / "decoy_cwd"
            decoy_cwd.mkdir()
            decoy_log = decoy_cwd / "01_clean.log"
            decoy_log.write_text(
                (BS_CARGO_DIR / "03_failing_test.log").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            prev_cwd = Path.cwd()
            try:
                os.chdir(decoy_cwd)
                resolved_real = summarize_bs_cargo_receipt(
                    BS_CARGO_DIR / "01_clean.receipt.json",
                    expected_suites=("unittests src/lib.rs",),
                    lane="build-test",
                )
                self.assertEqual(resolved_real["outcome"], "pass")
                self.assertEqual(resolved_real["coverage"], "complete")
                self.assertEqual(resolved_real["anomalies"], [])

                # Pairing the CWD decoy with the sibling-bearing receipt must fail safe as mismatch.
                chore_decoy = test_failure_summary(
                    decoy_log,
                    cargo_receipt=BS_CARGO_DIR / "01_clean.receipt.json",
                    expected_suites=("unittests src/lib.rs",),
                    log_dir=logs,
                )
                doc_decoy = json.loads(Path(chore_decoy["log_path"]).read_text(encoding="utf-8"))
                self.assertEqual(doc_decoy["outcome"], "unknown")
                self.assertIn("receipt_log_path_mismatch", doc_decoy["anomalies"])

                # Fallback to CWD still works when no sibling log exists next to the receipt.
                lonely_dir = tmp_p / "lonely_rcpt_dir"
                lonely_dir.mkdir()
                lonely_rcpt = lonely_dir / "01_clean.receipt.json"
                lonely_rcpt.write_text(json.dumps(clean_rcpt), encoding="utf-8")
                fallback_cwd = summarize_bs_cargo_receipt(
                    lonely_rcpt,
                    expected_suites=("unittests src/lib.rs",),
                    lane="build-test",
                )
                # Decoy file is 03_failing_test.log paired with 01_clean receipt -> contradiction unknown.
                self.assertEqual(fallback_cwd["outcome"], "unknown")
                self.assertIn("receipt_key_lines_exit_mismatch:run:101!=0", fallback_cwd["anomalies"])
            finally:
                os.chdir(prev_cwd)

            # 8. OP-P3 #4: Stdin ('-') + --cargo-receipt yields unknown and is documented in --help.
            help_proc = subprocess.run(
                [sys.executable, "-B", "-m", "scripts.chores.failure_summary", "--help"],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("stdin ('-') with --cargo-receipt always yields unknown", " ".join(help_proc.stdout.split()))

            stdin_proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "scripts.chores.failure_summary",
                    "-",
                    "--cargo-receipt",
                    str(BS_CARGO_DIR / "01_clean.receipt.json"),
                    "--expected-suites",
                    "unittests src/lib.rs",
                    "--log-dir",
                    str(logs),
                ],
                cwd=repo_root,
                input=clean_log,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(stdin_proc.stderr, "")
            stdin_doc = json.loads(Path(json.loads(stdin_proc.stdout)["log_path"]).read_text(encoding="utf-8"))
            self.assertEqual(stdin_doc["outcome"], "unknown")
            self.assertIn("receipt_log_path_mismatch", stdin_doc["anomalies"])

    def test_real_bs_cargo_receipts_compile_vs_run_and_cli(self) -> None:
        """Run live bs_cargo on POSIX; on non-POSIX (Windows) verify real exit-125 setup receipt plus real saved receipts."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            lock = tmp_p / "heavy.lock"
            usage = tmp_p / "usage.jsonl"
            logs = tmp_p / "logs"
            target_dir = tmp_p / "target"

            def make_crate(name: str, lib_rs: str) -> str:
                cdir = tmp_p / name
                (cdir / "src").mkdir(parents=True)
                (cdir / "Cargo.toml").write_text(
                    f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2021"\n',
                    encoding="utf-8",
                )
                (cdir / "src" / "lib.rs").write_text(lib_rs, encoding="utf-8")
                return str(cdir / "Cargo.toml")

            clean_manifest = make_crate(
                "ppm_bs_clean",
                "pub fn add(a: i32, b: i32) -> i32 { a + b }\n"
                "#[cfg(test)] mod tests { use super::*; #[test] fn ok() { assert_eq!(add(1, 2), 3); } }\n",
            )
            common = ["--target-dir", str(target_dir), "--offline", "-j", "1", "--lib"]

            if os.name == "posix":
                self.assertIsNotNone(
                    shutil.which("cargo"),
                    "cargo must be on PATH on POSIX to run live bs_cargo receipt tests",
                )
                fail_manifest = make_crate(
                    "ppm_bs_fail",
                    "#[cfg(test)] mod tests {\n"
                    "    #[test] fn alpha_ok() { assert_eq!(1, 1); }\n"
                    "    #[test] fn beta_fails() { assert_eq!(1, 2); }\n"
                    "}\n",
                )
                e0308_manifest = make_crate(
                    "ppm_bs_e0308",
                    'pub fn bad() -> i32 { "nope" }\n',
                )
                clean_rcpt = bs_cargo(
                    "test", ["--manifest-path", clean_manifest, *common],
                    lock_path=lock, target=usage, log_dir=logs,
                )
                norun_rcpt = bs_cargo(
                    "test", ["--no-run", "--manifest-path", clean_manifest, *common],
                    lock_path=lock, target=usage, log_dir=logs,
                )
                fail_rcpt = bs_cargo(
                    "test", ["--manifest-path", fail_manifest, *common],
                    lock_path=lock, target=usage, log_dir=logs,
                )
                e0308_rcpt = bs_cargo(
                    "test", ["--manifest-path", e0308_manifest, *common],
                    lock_path=lock, target=usage, log_dir=logs,
                )
                self._assert_bs_cargo_receipt_suite(
                    clean_rcpt=clean_rcpt,
                    norun_rcpt=norun_rcpt,
                    fail_rcpt=fail_rcpt,
                    e0308_rcpt=e0308_rcpt,
                    logs=logs,
                    tmp_p=tmp_p,
                )
            else:
                # Non-POSIX (Windows): scripts/chores/locking.phase() is POSIX-only (fcntl, pass_fds, os.wait4).
                # Verify that the real exit-125 setup-error receipt from bs_cargo on this platform is
                # classified honestly as unknown (never pass), then verify the full compile vs run
                # receipt suite against the real saved bs_cargo receipts captured from POSIX runs.
                setup_rcpt = bs_cargo(
                    "test", ["--manifest-path", clean_manifest, *common],
                    lock_path=lock, target=usage, log_dir=logs,
                )
                self.assertFalse(setup_rcpt["ok"])
                self.assertEqual(setup_rcpt["counts"]["phases"], 1)
                self.assertEqual(setup_rcpt["counts"]["exit_code"], 125)
                if os.name == "nt":
                    self.assertTrue(
                        any("fcntl" in line for line in setup_rcpt["key_lines"]),
                        setup_rcpt["key_lines"],
                    )
                setup_sum = summarize_bs_cargo_receipt(
                    setup_rcpt, expected_suites=("unittests src/lib.rs",), lane="build-test"
                )
                self.assertEqual(setup_sum["outcome"], "unknown")
                self.assertEqual(setup_sum["coverage"], "unknown")
                self.assertEqual(setup_sum["cargo_receipt"]["failed_phase"], "compile")
                self.assertEqual(
                    setup_sum["cargo_receipt"]["exit_code"], setup_rcpt["counts"]["exit_code"]
                )

                staged = self._stage_saved_bs_cargo_receipts(tmp_p, crlf=False)
                self._assert_bs_cargo_receipt_suite(
                    clean_rcpt=staged["01_clean"],
                    norun_rcpt=staged["02_no_run"],
                    fail_rcpt=staged["03_failing_test"],
                    e0308_rcpt=staged["04_compile_error_e0308"],
                    logs=logs,
                    tmp_p=tmp_p,
                )


if __name__ == "__main__":
    unittest.main()
