#!/usr/bin/env python3
"""Unit and integration tests for scripts/tech_acq.py (offline, zero-skip)."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPT = HERE / "tech_acq.py"

SPEC = importlib.util.spec_from_file_location("tech_acq", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
TA = importlib.util.module_from_spec(SPEC)
sys.modules["tech_acq"] = TA
SPEC.loader.exec_module(TA)


def _sample_16_entry(**overrides) -> dict:
    base = {
        "id": "TA-TEST-01",
        "name": "SampleLib",
        "source": "https://github.com/example/samplelib",
        "version": "v1.2.3",
        "license": "MIT",
        "capabilities": "Fast deterministic mesh utilities.",
        "domains": ["core/mesh-kernel"],
        "alternatives": ["In-house implementation"],
        "qualification_status": "STAGE6_BENCHMARKED",
        "decision": "ADOPT",
        "evidence_refs": ["bench/sample_w1.json"],
        "integration_requirements": {"complexity": "Low"},
        "known_limitations": ["CPU only"],
        "maintenance_considerations": "Active upstream releases.",
        "dev_avoidance_estimate": "Estimate: 3-6 engineering months",
        "future_opportunities": "Integrate with core/mesh-kernel.",
    }
    base.update(overrides)
    return base


class TechAcqTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="tech_acq_test_")
        self.root = Path(self._tmp.name)
        (self.root / "docs").mkdir(parents=True)
        (self.root / "scratch").mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_real_registry_passes_16_fields_and_preserves_stage5_keys(self) -> None:
        reg_path = ROOT / "docs" / "tech_acquisition_registry.json"
        data = TA.load_registry(reg_path)
        self.assertGreaterEqual(len(data["candidates"]), 36)
        ok, errs = TA.validate_registry(data)
        self.assertTrue(ok, errs)
        legacy_keys = (
            "domain",
            "target_broadsword_crates",
            "source_and_version",
            "license_and_obligations",
            "recommended_adoption_strategy",
            "estimated_effort_avoided",
            "stage5_verification_status",
        )
        for cand in data["candidates"][:36]:
            for f in TA.SECTION_45_FIELDS:
                self.assertIn(f, cand, f"{cand.get('id')} missing {f}")
            for lk in legacy_keys:
                self.assertIn(lk, cand, f"{cand.get('id')} lost Stage 5 key {lk}")

    def test_validate_rejects_missing_section45_field(self) -> None:
        bad = _sample_16_entry()
        del bad["future_opportunities"]
        ok, errs = TA.validate_registry({"candidates": [bad]})
        self.assertFalse(ok)
        self.assertTrue(any("future_opportunities" in e for e in errs), errs)

    def test_zero_gpl_gate_enforced_across_active_decisions_and_allows_lgpl_or_reject(self) -> None:
        for decision in sorted(TA.ACTIVE_DECISIONS):
            for bad_lic in ("GPL-3.0-only", "GPL-2.0", "AGPL-3.0", "SSPL-1.0", "CC-BY-NC-4.0"):
                entry = _sample_16_entry(id=f"BAD-{decision}-{bad_lic}", decision=decision, license=bad_lic)
                ok, errs = TA.validate_registry({"candidates": [entry]})
                self.assertFalse(ok, f"expected Zero-GPL failure for {decision} + {bad_lic}")
                self.assertTrue(any("Zero-GPL violation" in e for e in errs), errs)

        # Allowed: LGPL dynamic and REJECT negative controls
        ok, errs = TA.validate_registry({
            "candidates": [
                _sample_16_entry(id="LGPL-OK", decision="ADOPT", license="LGPL-2.1-or-later"),
                _sample_16_entry(id="GPL-REJECTED", decision="REJECT", license="GPL-3.0"),
            ]
        })
        self.assertTrue(ok, errs)

    def test_normalize_legacy_stage5_entry_is_lossless(self) -> None:
        legacy = {
            "id": "TA-LEG-01",
            "name": "LegacyCrate",
            "domain": "1. Computational Foundations",
            "target_broadsword_crates": ["core/numerics"],
            "source_and_version": "https://github.com/example/legacy (v2.0.1)",
            "license_and_obligations": "BSD-3-Clause; retain notice. (Note: exclude optional GPL plugin).",
            "capabilities": "Fast sparse solver.",
            "architecture": "Pure Rust",
            "dependencies": "None",
            "maturity_maintenance": "Active",
            "security": "Safe Rust",
            "performance_evidence": "2.5x speedup on W1.",
            "integration_complexity": "Low",
            "estimated_effort_avoided": "Estimate: 4-6 engineering months",
            "storage_requirements": "< 2 MB",
            "recommended_adoption_strategy": "integrate",
            "stage5_verification_status": "Verified remotely.",
        }
        norm = TA.normalize_entry(legacy)
        self.assertEqual(norm["license"], "BSD-3-Clause")
        self.assertEqual(norm["decision"], "ADOPT")
        self.assertEqual(norm["version"], "v2.0.1")
        self.assertEqual(norm["source_and_version"], legacy["source_and_version"])
        ok, errs = TA.validate_registry({"candidates": [norm]})
        self.assertTrue(ok, errs)

    def test_render_md_preserves_headers_and_is_idempotent(self) -> None:
        header_doc = (
            "# Registry Title\n\n"
            "## 1. Already-Adopted Baseline\nKeep me.\n\n"
            "## 2. Executive Priorities\nKeep me too.\n\n"
            "## 3. Old Table\n| a | b |\n|---|---|\n| 1 | 2 |\n\n"
            "## 4. Open Assets\nKeep assets.\n\n"
            "## 5. Research Campaigns\nKeep campaigns.\n"
        )
        reg = {"candidates": [_sample_16_entry()]}
        first = TA.render_registry_markdown(reg, header_doc)
        self.assertIn("## 1. Already-Adopted Baseline\nKeep me.", first)
        self.assertIn("## 2. Executive Priorities\nKeep me too.", first)
        self.assertIn("## 4. Open Assets\nKeep assets.", first)
        self.assertIn("## 5. Research Campaigns\nKeep campaigns.", first)
        self.assertIn("`TA-TEST-01`", first)
        self.assertNotIn("Old Table", first)

        second = TA.render_registry_markdown(reg, first)
        self.assertEqual(first, second)

    def test_merge_fragments_deduplicates_by_id(self) -> None:
        reg = {"schema_version": "broadsword-tech-acquisition-registry-v2", "candidates": [_sample_16_entry()]}
        frag1 = self.root / "scratch" / "s6_discovery_a.json"
        frag2 = self.root / "scratch" / "s6_discovery_b.json"
        frag1.write_text(
            json.dumps([
                _sample_16_entry(id="TA-TEST-01", version="v9.9.9"),
                _sample_16_entry(id="TA-TEST-02", name="SecondLib", version="v0.5.0"),
            ]),
            encoding="utf-8",
        )
        frag2.write_text(
            json.dumps({"discoveries": [_sample_16_entry(id="TA-TEST-02", version="v0.6.0")]}),
            encoding="utf-8",
        )

        merged_skip, sum_skip = TA.merge_fragments(reg, [frag1, frag2], on_conflict="skip")
        self.assertEqual(sum_skip["added"], ["TA-TEST-02"])
        self.assertEqual(sum_skip["skipped_duplicates"], ["TA-TEST-01", "TA-TEST-02"])
        by_id = {c["id"]: c for c in merged_skip["candidates"]}
        self.assertEqual(by_id["TA-TEST-01"]["version"], "v1.2.3")
        self.assertEqual(by_id["TA-TEST-02"]["version"], "v0.5.0")

        merged_upd, sum_upd = TA.merge_fragments(reg, [frag1, frag2], on_conflict="update")
        self.assertEqual(sum_upd["added"], ["TA-TEST-02"])
        self.assertEqual(sum_upd["updated"], ["TA-TEST-01", "TA-TEST-02"])
        by_id_upd = {c["id"]: c for c in merged_upd["candidates"]}
        self.assertEqual(by_id_upd["TA-TEST-01"]["version"], "v9.9.9")
        self.assertEqual(by_id_upd["TA-TEST-02"]["version"], "v0.6.0")

    def test_export_lare_and_scorecard_separate_measured_from_estimates(self) -> None:
        reg_path = self.root / "docs" / "tech_acquisition_registry.json"
        queue_path = self.root / "docs" / "dinnerbell_queue.json"
        lare_path = self.root / "scratch" / "lare_evidence.json"

        reg = {
            "schema_version": "broadsword-tech-acquisition-registry-v2",
            "policy_basis": ["docs/adr/0003-dependency-policy.md"],
            "already_adopted_baseline": {
                "rust_crates_in_forge": ["wgpu", "rapier3d"],
                "native_packages_in_manifest": ["occt"],
            },
            "candidates": [
                _sample_16_entry(id="TA-1", decision="ADOPT", dev_avoidance_estimate="Estimate: 4-8 engineering months"),
                _sample_16_entry(id="TA-2", decision="REJECT", license="GPL-3.0", dev_avoidance_estimate="Estimate: 0 (disallowed)"),
            ],
        }
        reg_path.write_text(json.dumps(reg, indent=2), encoding="utf-8")
        queue_path.write_text(
            json.dumps({"discoveries": [{"discovery_id": "D1", "status": "UNVERIFIED_DISCOVERY"}]}),
            encoding="utf-8",
        )

        res_val = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "validate", "--root", str(self.root), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_val.returncode, 0, res_val.stderr)
        self.assertTrue(json.loads(res_val.stdout)["ok"])

        res_lare = subprocess.run(
            [
                sys.executable,
                "-I",
                str(SCRIPT),
                "export-lare",
                "--root",
                str(self.root),
                "--output",
                str(lare_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_lare.returncode, 0, res_lare.stderr)
        lare = json.loads(lare_path.read_text(encoding="utf-8"))
        self.assertEqual(lare["schema_version"], "broadsword-acq-evidence-v1")
        self.assertEqual(lare["measured_counts"]["measurement_kind"], "MEASURED_EXACT_COUNTS")
        self.assertEqual(lare["measured_counts"]["total_candidates"], 2)
        self.assertEqual(lare["measured_counts"]["quarantine_queue_total"], 1)
        self.assertEqual(lare["engineering_estimates"]["measurement_kind"], "ENGINEERING_ESTIMATES_NOT_MEASURED")
        self.assertEqual(lare["engineering_estimates"]["estimated_eng_months_avoided_range"], {"min_months": 4.0, "max_months": 8.0})

        res_sc = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "scorecard", "--root", str(self.root), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_sc.returncode, 0, res_sc.stderr)
        sc = json.loads(res_sc.stdout)
        self.assertTrue(sc["zero_gpl_compliant"])
        self.assertIn("measured_counts", sc)
        self.assertIn("engineering_estimates", sc)


if __name__ == "__main__":
    unittest.main(verbosity=2)
