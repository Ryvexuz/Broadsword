#!/usr/bin/env python3
"""Unit and adversarial tests for scripts/check_licenses.py (M6c supply-chain gate)."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import check_licenses as cl  # noqa: E402


class CheckLicensesUnitTests(unittest.TestCase):
    def test_spdx_zero_gpl_accepts_permissive_and_dual_licensed(self) -> None:
        for expr in (
            "MIT",
            "Apache-2.0",
            "MIT OR Apache-2.0",
            "MIT/Apache-2.0",
            "(MIT OR Apache-2.0) AND Unicode-3.0",
            "MIT OR Apache-2.0 OR LGPL-2.1-or-later",
            "Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT",
            "BSD-3-Clause",
            "0BSD OR MIT OR Apache-2.0",
        ):
            ok, reason = cl.is_spdx_zero_gpl(expr)
            self.assertTrue(ok, f"expected {expr!r} accepted, got {reason}")

    def test_spdx_zero_gpl_rejects_gpl_agpl_lgpl_only_and_nc(self) -> None:
        for bad in (
            None,
            "",
            "GPL-3.0-only",
            "GPL-2.0-or-later",
            "AGPL-3.0-only",
            "LGPL-2.1-only",
            "MIT AND GPL-3.0-only",
            "(MIT OR Apache-2.0) AND GPL-2.0",
            "CC-BY-NC-4.0",
            "SSPL-1.0",
            "UNKNOWN-PROPRIETARY",
        ):
            ok, _ = cl.is_spdx_zero_gpl(bad)
            self.assertFalse(ok, f"expected {bad!r} rejected")

    def test_unilateral_license_file_and_cargo_field_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            root = tmp / "root"
            forge = root / "projects" / "forge"
            (root / "crates" / "broadsword").mkdir(parents=True)
            forge.mkdir(parents=True)
            (root / "LICENSE.PENDING_USER_AUTH.md").write_text("pending\n", encoding="utf-8")
            (forge / "LICENSE.PENDING_USER_AUTH.md").write_text("pending\n", encoding="utf-8")
            (root / "Cargo.toml").write_text('[workspace]\nmembers = ["crates/broadsword"]\n', encoding="utf-8")
            (root / "crates" / "broadsword" / "Cargo.toml").write_text(
                '[package]\nname = "broadsword"\nversion = "0.1.0"\nedition = "2021"\n', encoding="utf-8"
            )
            (forge / "Cargo.toml").write_text('[workspace]\nmembers = []\n', encoding="utf-8")

            self.assertEqual(cl.check_no_unilateral_license(root, forge), [])

            # Negative control 1: planted LICENSE file at root
            (root / "LICENSE").write_text("MIT\n", encoding="utf-8")
            errs = cl.check_no_unilateral_license(root, forge)
            self.assertTrue(any("unilateral distribution license file" in e for e in errs), errs)
            (root / "LICENSE").unlink()

            # Negative control 2: planted license = "MIT" in Forge Cargo.toml
            (forge / "Cargo.toml").write_text(
                '[workspace]\nmembers = []\n[workspace.package]\nlicense = "MIT"\n', encoding="utf-8"
            )
            errs2 = cl.check_no_unilateral_license(root, forge)
            self.assertTrue(any("must not set `license`" in e for e in errs2), errs2)

    def test_missing_crate_or_gpl_crate_in_metadata_rejected(self) -> None:
        fake_meta = {
            "workspace_members": ["ws#0.1.0"],
            "packages": [
                {"id": "ws#0.1.0", "name": "ws", "version": "0.1.0", "license": None},
                {"id": "good#1.2.3", "name": "good", "version": "1.2.3", "license": "MIT"},
                {"id": "bad#0.9.9", "name": "bad", "version": "0.9.9", "license": "GPL-3.0-only"},
            ],
        }
        errs, count = cl.check_cargo_metadata_and_notices(
            "forge",
            fake_meta,
            [("forge/THIRD_PARTY_NOTICES.md", "| `good` | `1.2.3` | `MIT` |")],
        )
        self.assertEqual(count, 2)
        self.assertTrue(any("`bad 0.9.9`" in e and "GPL" in e for e in errs), errs)
        self.assertTrue(any("missing crate entry `bad` `0.9.9`" in e for e in errs), errs)


class CheckLicensesIntegrationTests(unittest.TestCase):
    def test_real_workspace_passes_supply_chain_gate(self) -> None:
        res = cl.run_check(ROOT)
        self.assertTrue(res["ok"], f"supply-chain gate failed: {res['errors']}")
        self.assertEqual(res["root_external_crates"], 0)
        self.assertGreaterEqual(res["forge_external_crates"], 300)
        self.assertEqual(res["native_bundles"], 10)


if __name__ == "__main__":
    unittest.main()
