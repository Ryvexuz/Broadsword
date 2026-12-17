"""Tests for the read-only three-path PPM pilot benchmark (scripts/chores/ppm_benchmark.py)."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import ppm_accounting, run_ppm_benchmark
from .pilot_accounting import append_pilot_records, summarize_pilot_records
from .ppm_benchmark import (
    DEFAULT_MANIFEST,
    PATH_ORDER,
    TokenCounter,
    evaluate_diagnosis,
    percentile,
    run_benchmark,
    write_benchmark_outputs,
)

PPM_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "ppm"
PPM1_MANIFEST = PPM_FIXTURES / "ci" / "manifest.json"
BENCH_DIR = PPM_FIXTURES / "benchmark_ci"

# Pinned ground-truth failing test/compiler-error IDs for all 9 failed jobs (31 IDs total).
EXPECTED_BENCHMARK_FAILURE_IDS: dict[tuple[int, str], list[str]] = {
    (49688210506, "python-scripts"): [
        "test_archive_and_retry (chores.test_ledger.LedgerTests.test_archive_and_retry)",
    ],
    (49687117329, "python-scripts"): [
        "test_archive_and_retry (chores.test_ledger.LedgerTests.test_archive_and_retry)",
    ],
    (49582414995, "python-scripts"): [
        "test_forge_mirror_in_sync (test_native_deps.NativeDepsTests.test_forge_mirror_in_sync)",
    ],
    (49573869987, "python-scripts"): [
        "test_forge_mirror_in_sync (test_native_deps.NativeDepsTests.test_forge_mirror_in_sync)",
    ],
    (49548188925, "python-scripts"): [
        "test_real_workspace_passes_supply_chain_gate (test_check_licenses.CheckLicensesIntegrationTests.test_real_workspace_passes_supply_chain_gate)",
        "test_dev_metrics (unittest.loader._FailedTest.test_dev_metrics)",
        "setUpClass (test_generate_studio_command_matrix.StudioMatrixTests)",
        "test_cargo_sweep_validation_dry_run_and_protected_preservation (test_housekeeping.HousekeepingTests.test_cargo_sweep_validation_dry_run_and_protected_preservation)",
        "test_license_gate_and_native_targets_are_scheduled (test_verify_swarm.VerifySwarmTests.test_license_gate_and_native_targets_are_scheduled)",
        "test_license_violation_blocks_native_execution (test_verify_swarm.VerifySwarmTests.test_license_violation_blocks_native_execution)",
        "test_missing_native_target_fails_the_lane (test_verify_swarm.VerifySwarmTests.test_missing_native_target_fails_the_lane)",
        "test_native_inventory_is_required_only_for_native_runs (test_verify_swarm.VerifySwarmTests.test_native_inventory_is_required_only_for_native_runs)",
        "test_required_eight_lanes_and_dag_validation (test_verify_swarm.VerifySwarmTests.test_required_eight_lanes_and_dag_validation)",
        "test_tiers_and_unit_lib (test_verify_swarm.VerifySwarmTests.test_tiers_and_unit_lib)",
        "test_live_forge_passes_check_deps (test_forge_merge.TestDepRules.test_live_forge_passes_check_deps)",
        "test_build_clean_defers_while_a_worker_or_cargo_holds_a_lock (test_housekeeping.HousekeepingTests.test_build_clean_defers_while_a_worker_or_cargo_holds_a_lock)",
        "test_forge_mirror_in_sync (test_native_deps.NativeDepsTests.test_forge_mirror_in_sync)",
        "test_real_roadmap_passes (test_roadmap_status.T.test_real_roadmap_passes)",
        "test_cargo_foreign_executable_stops_before_test_code (test_verify_swarm.VerifySwarmTests.test_cargo_foreign_executable_stops_before_test_code)",
        "test_cargo_stale_dep_info_stops_before_test_code (test_verify_swarm.VerifySwarmTests.test_cargo_stale_dep_info_stops_before_test_code)",
        "test_real_subprocess_rss_and_cli_json_out (test_verify_swarm.VerifySwarmTests.test_real_subprocess_rss_and_cli_json_out)",
        "test_retries_and_telemetry_fields (test_verify_swarm.VerifySwarmTests.test_retries_and_telemetry_fields)",
    ],
    (49948309339, "linux"): [
        "cancellation::k02_buffered_cancel_beats_handoff_after_active_cancellation",
    ],
    (49948309339, "python-scripts"): [
        "test_real_bs_cargo_receipts_compile_vs_run_and_cli (chores.test_failure_summary_chore.FailureSummaryBsCargoReceiptTests.test_real_bs_cargo_receipts_compile_vs_run_and_cli)",
    ],
    (46800218438, "build-test"): [
        "a_kept_copy_in_use_is_left_marked_stale_and_refreshed_by_the_next_main_build",
        "another_projects_worktree_with_only_the_same_bin_name_keeps_the_vouched_exe_before_writing_its_path",
        "another_projects_worktree_with_only_the_same_bin_name_refuses_while_the_stale_copy_is_in_use",
        "another_projects_worktree_with_the_same_package_name_keeps_the_vouched_exe_before_its_clean",
        "another_projects_worktree_with_the_same_package_name_refuses_while_the_stale_copy_is_in_use",
    ],
    (46740943708, "build-test"): [
        "error[E0364]",
        "error[E0603]",
    ],
}
EXPECTED_BENCHMARK_FAILURE_COUNTS: dict[tuple[int, str], int] = {
    key: len(ids) for key, ids in EXPECTED_BENCHMARK_FAILURE_IDS.items()
}


class PpmBenchmarkTests(unittest.TestCase):
    def test_unseen_corpus_disjoint_from_ppm1_and_ground_truth_valid(self) -> None:
        ppm1_entries = json.loads(PPM1_MANIFEST.read_text(encoding="utf-8"))
        bench_entries = json.loads(DEFAULT_MANIFEST.read_text(encoding="utf-8"))

        ppm1_runs = {int(e["run_id"]) for e in ppm1_entries}
        bench_runs = {int(e["run_id"]) for e in bench_entries}
        self.assertEqual(len(ppm1_runs), 11)
        self.assertEqual(len(bench_runs), 11)
        self.assertEqual(ppm1_runs & bench_runs, set(), "benchmark runs must be strictly unseen")
        self.assertEqual(len(bench_entries), 30)

        failed = [e for e in bench_entries if e["conclusion"] == "failure"]
        passing = [e for e in bench_entries if e["conclusion"] == "success"]
        self.assertEqual(len(failed), 9)
        self.assertEqual(len(passing), 21)

        total_gz_bytes = 0
        total_expected_ids = 0
        actual_failed_counts: dict[tuple[int, str], int] = {}
        for e in bench_entries:
            fpath = BENCH_DIR / e["file"]
            self.assertTrue(fpath.is_file(), f"missing fixture {fpath}")
            total_gz_bytes += fpath.stat().st_size
            key = (int(e["run_id"]), str(e["lane"]))
            if e["conclusion"] == "failure":
                self.assertIn(key, EXPECTED_BENCHMARK_FAILURE_IDS, f"unexpected failed job {key}")
                exp_ids = e["expected_failure_ids"]
                self.assertEqual(len(exp_ids), len(set(exp_ids)), f"duplicate expected IDs in {e['file']}")
                self.assertEqual(
                    set(exp_ids),
                    set(EXPECTED_BENCHMARK_FAILURE_IDS[key]),
                    f"ground-truth IDs drifted for {key}",
                )
                actual_failed_counts[key] = len(exp_ids)
                total_expected_ids += len(exp_ids)
            else:
                self.assertEqual(e["expected_failure_ids"], [], e["file"])
        self.assertEqual(actual_failed_counts, EXPECTED_BENCHMARK_FAILURE_COUNTS)
        self.assertEqual(total_expected_ids, 31)
        # Keep committed gzipped fixtures comfortably under ~2 MB total.
        self.assertLess(total_gz_bytes, 2 * 1024 * 1024)

    def test_evaluate_diagnosis_rule_applied_identically(self) -> None:
        # Correct pass
        d = evaluate_diagnosis(
            expected_conclusion="success",
            expected_exit_code=0,
            expected_failure_ids=[],
            reported_outcome="pass",
            reported_failure_ids=[],
        )
        self.assertTrue(d["diagnosis_correct"])
        self.assertFalse(d["missed_failure"])
        self.assertFalse(d["false_pass"])

        # Correct failure (all IDs present)
        d = evaluate_diagnosis(
            expected_conclusion="failure",
            expected_exit_code=1,
            expected_failure_ids=["test_a", "test_b"],
            reported_outcome="failure",
            reported_failure_ids=["test_b", "test_a"],
        )
        self.assertTrue(d["diagnosis_correct"])
        self.assertFalse(d["missed_failure"])
        self.assertFalse(d["false_pass"])

        # Missed failure IDs (outcome matched, missing 1 ID)
        d = evaluate_diagnosis(
            expected_conclusion="failure",
            expected_exit_code=1,
            expected_failure_ids=["test_a", "test_b"],
            reported_outcome="failure",
            reported_failure_ids=["test_a"],
        )
        self.assertFalse(d["diagnosis_correct"])
        self.assertTrue(d["missed_failure"])
        self.assertTrue(d["missed_failure_ids"])
        self.assertFalse(d["missed_failure_outcome"])
        self.assertFalse(d["false_pass"])
        self.assertEqual(d["missing_failure_ids"], ["test_b"])

        # False pass on failed job
        d = evaluate_diagnosis(
            expected_conclusion="failure",
            expected_exit_code=1,
            expected_failure_ids=["test_a"],
            reported_outcome="pass",
            reported_failure_ids=[],
        )
        self.assertFalse(d["diagnosis_correct"])
        self.assertTrue(d["missed_failure"])
        self.assertTrue(d["false_pass"])

        # Unknown outcome on failed job
        d = evaluate_diagnosis(
            expected_conclusion="failure",
            expected_exit_code=1,
            expected_failure_ids=["error[E0364]"],
            reported_outcome="unknown",
            reported_failure_ids=[],
        )
        self.assertFalse(d["diagnosis_correct"])
        self.assertTrue(d["missed_failure"])
        self.assertTrue(d["missed_failure_outcome"])
        self.assertFalse(d["false_pass"])

    def test_percentile_and_token_counter(self) -> None:
        self.assertIsNone(percentile([], 50.0))
        self.assertEqual(percentile([4.2], 95.0), 4.2)
        self.assertEqual(percentile([1.0, 2.0, 3.0, 4.0, 5.0], 50.0), 3.0)
        self.assertEqual(percentile([1.0, 2.0, 3.0, 4.0, 5.0], 95.0), 4.8)

        tc = TokenCounter("chars_div_4_ceil")
        self.assertEqual(tc.measure, "chars_div_4_ceil")
        self.assertFalse(tc.exact_o200k)
        self.assertEqual(tc.count(""), 0)
        self.assertEqual(tc.count("abcd"), 1)
        self.assertEqual(tc.count("abcde"), 2)

    def test_three_path_replay_on_30_unseen_jobs(self) -> None:
        report = run_benchmark(DEFAULT_MANIFEST, warm_passes=3, cold_passes=0, tokenizer="chars_div_4_ceil")
        meta = report["metadata"]
        self.assertEqual(meta["runs"], 11)
        self.assertEqual(meta["jobs"], 30)
        self.assertEqual(meta["failed_jobs"], 9)
        self.assertEqual(meta["passing_jobs"], 21)

        ca = report["paths"]["current_agent"]
        oo = report["paths"]["one_off_parser"]
        fs = report["paths"]["test_failure_summary"]

        # Exact verified outcomes on the 30 unseen real CI jobs.
        self.assertEqual(fs["correct_diagnoses"], 30)
        self.assertEqual(fs["missed_failures"], 0)
        self.assertEqual(fs["false_passes"], 0)
        self.assertEqual(fs["false_failures"], 0)

        self.assertEqual(ca["correct_diagnoses"], 29)
        self.assertEqual(ca["missed_failures"], 1)
        self.assertEqual(ca["false_passes"], 0)

        self.assertEqual(oo["correct_diagnoses"], 27)
        self.assertEqual(oo["missed_failures"], 3)
        self.assertEqual(oo["false_passes"], 0)

        # Confirm the specific missed jobs are genuine payload/filter limitations.
        ca_missed = [j for j in ca["jobs"] if j["diagnosis"]["missed_failure"]]
        self.assertEqual(len(ca_missed), 1)
        self.assertEqual(ca_missed[0]["run_id"], 49548188925)
        self.assertEqual(ca_missed[0]["lane"], "python-scripts")
        self.assertEqual(len(ca_missed[0]["diagnosis"]["missing_failure_ids"]), 13)

        oo_missed = sorted((j["run_id"], j["lane"]) for j in oo["jobs"] if j["diagnosis"]["missed_failure"])
        self.assertEqual(
            oo_missed,
            [(46740943708, "build-test"), (46800218438, "build-test"), (49948309339, "linux")],
        )

        # test.failure_summary beats both baselines on payload tokens and cost per correct diagnosis.
        self.assertLess(fs["payload_tokens_total"], oo["payload_tokens_total"])
        self.assertLess(oo["payload_tokens_total"], ca["payload_tokens_total"])
        self.assertLess(fs["cost_per_correct_diagnosis"], oo["cost_per_correct_diagnosis"])
        self.assertLess(oo["cost_per_correct_diagnosis"], ca["cost_per_correct_diagnosis"])

        # Provenance: procedure version, identical input_sha256 across all 3 paths, and evidence offsets.
        for idx in range(30):
            digests = {report["paths"][p]["jobs"][idx]["input_sha256"] for p in PATH_ORDER}
            self.assertEqual(len(digests), 1)
            digest = next(iter(digests))
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
            for p in PATH_ORDER:
                job = report["paths"][p]["jobs"][idx]
                self.assertIn("name", job["procedure"])
                self.assertIn("version", job["procedure"])
                self.assertIn("normalized_lines", job["evidence_offsets"])
                diag = job["diagnosis"]
                self.assertEqual(
                    diag["reported_failure_count"],
                    diag["matched_failure_count"],
                    f"{p} reported extra unexpected IDs on {(job['run_id'], job['lane'])}",
                )
            fs_job = fs["jobs"][idx]
            key = (int(fs_job["run_id"]), str(fs_job["lane"]))
            expected_id_set = set(EXPECTED_BENCHMARK_FAILURE_IDS.get(key, ()))
            fs_diag = fs_job["diagnosis"]
            self.assertEqual(fs_diag["expected_failure_count"], len(expected_id_set))
            self.assertEqual(fs_diag["reported_failure_count"], len(expected_id_set))
            self.assertEqual(fs_diag["matched_failure_count"], len(expected_id_set))
            self.assertEqual(fs_diag["missing_failure_ids"], [])
            reported_fs_ids = {fl["id"] for fl in fs_job["evidence_offsets"]["failure_lines"]}
            self.assertEqual(reported_fs_ids, expected_id_set, f"exact ID set mismatch for {key}")
            if fs_job["conclusion"] == "failure":
                self.assertTrue(fs_job["evidence_offsets"]["failure_lines"])
                for fl in fs_job["evidence_offsets"]["failure_lines"]:
                    self.assertGreaterEqual(fl["line"], 1)
            else:
                self.assertEqual(fs_job["evidence_offsets"]["failure_lines"], [])

        # Rendered markdown and limitations report dynamic corpus counts and required caveats.
        md = report["markdown"]
        self.assertIn("## Failed Jobs Breakdown (9 Failed Jobs Across 8 Unseen Runs)", md)
        self.assertIn("all 30 job attempts", md)
        self.assertIn("still misses 13/18 failure IDs on `49548188925`", md)
        self.assertIn("6.0x", md)
        self.assertIn("17.5x", md)
        lim_text = "\n".join(report["limitations"])
        self.assertIn("does not receive job exit codes", lim_text)
        self.assertIn("7-prefix line filter", lim_text)
        self.assertIn("test ... FAILED", lim_text)
        self.assertIn("error[", lim_text)
        self.assertIn("smart follow-up", lim_text)
        self.assertIn("only Path (c)", lim_text)
        self.assertIn("23-suite expected inventory", lim_text)
        self.assertIn("2 repeated failure-ID groups", lim_text)
        self.assertIn("49948309339", lim_text)
        self.assertIn("compact JSON", lim_text)

        # Warm latency recorded for every path; cold skipped cleanly when cold_passes=0.
        for p in PATH_ORDER:
            warm = report["paths"][p]["latency_ms"]["warm"]
            cold = report["paths"][p]["latency_ms"]["cold"]
            self.assertEqual(warm["samples"], 90)
            self.assertGreaterEqual(warm["p50"], 0.0)
            self.assertGreaterEqual(warm["p95"], warm["p50"])
            self.assertEqual(cold["samples"], 0)
            self.assertIsNone(cold["p50"])
            self.assertIsNone(cold["p95"])

    def test_accounting_records_null_counters_dedupe_and_ppm_accounting_integration(self) -> None:
        report = run_benchmark(DEFAULT_MANIFEST, warm_passes=1, cold_passes=0, tokenizer="chars_div_4_ceil")
        records = report["accounting_records"]
        self.assertEqual(len(records), 90)

        for rec in records:
            self.assertIsNone(rec["model"])
            self.assertIsNone(rec["uncached_input_tokens"])
            self.assertIsNone(rec["cached_input_tokens"])
            self.assertIsNone(rec["output_tokens"])
            self.assertEqual(rec["retries"], 0)
            self.assertIsNotNone(rec["wall_s"])
            self.assertIsInstance(rec["diagnosis_correct"], bool)

        # Replaying the exact same records twice must dedupe without inflating counts or retries.
        summary_once = summarize_pilot_records(records)
        summary_twice = summarize_pilot_records([*records, *records])
        self.assertEqual(summary_once["distinct_runs"], 90)
        self.assertEqual(summary_once["duplicates_skipped"], 0)
        self.assertEqual(summary_twice["distinct_runs"], 90)
        self.assertEqual(summary_twice["deduped_attempts"], 90)
        self.assertEqual(summary_twice["duplicates_skipped"], 90)
        self.assertEqual(summary_twice["total_retries"], 0)
        self.assertIsNone(summary_twice["totals"]["uncached_input_tokens"])
        self.assertIsNone(summary_twice["totals"]["cached_input_tokens"])
        self.assertIsNone(summary_twice["totals"]["output_tokens"])
        self.assertEqual(summary_twice["diagnosis"], {"correct": 86, "incorrect": 4, "unknown": 0})

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            written = write_benchmark_outputs(report, out)
            self.assertTrue(written["json"].is_file())
            self.assertTrue(written["markdown"].is_file())
            self.assertTrue(written["accounting"].is_file())

            # Appending the same records a second time to accounting.jsonl skips all 90 duplicates.
            w2, s2 = append_pilot_records(written["accounting"], records)
            self.assertEqual((w2, s2), (0, 90))

            # Piece 2's ppm_accounting consumes benchmark accounting.jsonl directly.
            acct_res = ppm_accounting(written["accounting"], log_dir=Path(tmp) / "logs")
            self.assertTrue(acct_res["ok"], acct_res)
            self.assertEqual(acct_res["counts"]["distinct_runs"], 90)
            self.assertEqual(acct_res["counts"]["duplicates_skipped"], 0)
            self.assertEqual(acct_res["counts"]["diagnosis_correct"], 86)
            self.assertEqual(acct_res["counts"]["diagnosis_incorrect"], 4)
            self.assertEqual(acct_res["counts"]["retries"], 0)
            self.assertNotIn("uncached_input_tokens", acct_res["counts"])
            self.assertNotIn("cached_input_tokens", acct_res["counts"])
            self.assertNotIn("output_tokens", acct_res["counts"])

    def test_cold_worker_and_cli_chore_end_to_end(self) -> None:
        full_manifest = json.loads(DEFAULT_MANIFEST.read_text(encoding="utf-8"))
        # Pick 2 real fixtures (1 multi-failure Python log + 1 passing Python client log) for a fast cold-process test.
        subset = [
            next(e for e in full_manifest if e["run_id"] == 49548188925 and e["lane"] == "python-scripts"),
            next(e for e in full_manifest if e["run_id"] == 49817482573 and e["lane"] == "python-clients"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fixture_dir = tmp_path / "mini"
            fixture_dir.mkdir()
            for entry in subset:
                shutil.copy2(BENCH_DIR / entry["file"], fixture_dir / entry["file"])
            mini_manifest = fixture_dir / "manifest.json"
            mini_manifest.write_text(json.dumps(subset, indent=2), encoding="utf-8")

            out_dir = tmp_path / "export"
            log_dir = tmp_path / "logs"

            # 1. Read-only in-process call (output_dir=None) writes nothing into fixture_dir.
            before_files = sorted(p.name for p in fixture_dir.iterdir())
            ro_res = run_ppm_benchmark(
                mini_manifest,
                warm_passes=2,
                cold_passes=0,
                tokenizer="chars_div_4_ceil",
                log_dir=log_dir,
            )
            self.assertTrue(ro_res["ok"], ro_res)
            self.assertEqual(sorted(p.name for p in fixture_dir.iterdir()), before_files)

            # 2. CLI call with cold_passes=1 exercises fresh-process cold timing + export.
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "scripts.chores.ppm_benchmark",
                    "--manifest",
                    str(mini_manifest),
                    "--warm-passes",
                    "2",
                    "--cold-passes",
                    "1",
                    "--tokenizer",
                    "chars_div_4_ceil",
                    "--output-dir",
                    str(out_dir),
                    "--log-dir",
                    str(log_dir),
                ],
                cwd=str(Path(__file__).resolve().parents[2]),
                capture_output=True,
                text=True,
                check=True,
                timeout=120,
            )
            self.assertEqual(proc.stderr, "")
            cli_obj = json.loads(proc.stdout)
            self.assertTrue(cli_obj["ok"], cli_obj)
            self.assertEqual(cli_obj["counts"]["jobs"], 2)
            self.assertEqual(cli_obj["counts"]["current_agent_correct"], 1)
            self.assertEqual(cli_obj["counts"]["one_off_correct"], 2)
            self.assertEqual(cli_obj["counts"]["failure_summary_correct"], 2)

            exported = json.loads((out_dir / "results.json").read_text(encoding="utf-8"))
            for p in PATH_ORDER:
                cold = exported["paths"][p]["latency_ms"]["cold"]
                self.assertEqual(cold["samples"], 2)
                self.assertGreater(cold["p50"], 0.0)
                self.assertGreaterEqual(cold["p95"], cold["p50"])
            md_text = (out_dir / "results.md").read_text(encoding="utf-8")
            self.assertIn("PPM Pilot Piece 3 Benchmark Results", md_text)
            self.assertIn("## Failed Jobs Breakdown (1 Failed Job Across 1 Unseen Run)", md_text)
            self.assertIn("all 2 job attempts", md_text)
            self.assertIn("still misses 13/18 failure IDs on `49548188925`", md_text)
            self.assertNotIn("9 Failed Jobs Across 8 Unseen Runs", md_text)
            self.assertNotIn("all 30 job attempts", md_text)
            self.assertNotIn("49948309339", md_text)

    def test_markdown_and_limitations_render_dynamically_for_alternate_subset(self) -> None:
        full_manifest = json.loads(DEFAULT_MANIFEST.read_text(encoding="utf-8"))
        # Pick 2 jobs excluding 49548188925: 1 Rust compile failure (Path (a) gets 2/2, Path (b) misses) + 1 passing job.
        subset = [
            next(e for e in full_manifest if e["run_id"] == 46740943708 and e["lane"] == "build-test"),
            next(e for e in full_manifest if e["run_id"] == 49817482573 and e["lane"] == "python-clients"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            fixture_dir = Path(tmp) / "alt_mini"
            fixture_dir.mkdir()
            for entry in subset:
                shutil.copy2(BENCH_DIR / entry["file"], fixture_dir / entry["file"])
            mini_manifest = fixture_dir / "manifest.json"
            mini_manifest.write_text(json.dumps(subset, indent=2), encoding="utf-8")

            report = run_benchmark(mini_manifest, warm_passes=1, cold_passes=0, tokenizer="chars_div_4_ceil")
            md = report["markdown"]
            self.assertIn("## Failed Jobs Breakdown (1 Failed Job Across 1 Unseen Run)", md)
            self.assertIn("all 2 job attempts", md)
            self.assertIn("0 missed failure diagnoses on this manifest", md)
            self.assertIn("1 failed job across 1 run, with 1 failed job separating the three paths", md)
            self.assertNotIn("13/18", md)
            self.assertNotIn("49548188925", md)
            self.assertNotIn("9 Failed Jobs Across 8 Unseen Runs", md)
            self.assertNotIn("all 30 job attempts", md)
            self.assertNotIn("49948309339", md)


if __name__ == "__main__":
    unittest.main()
