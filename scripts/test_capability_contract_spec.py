"""Check that Broadsword and Forge share the same Stage 7 capability contract."""

from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent.parent
SPEC = "docs/stage7/CAPABILITY_CONTRACT_SPEC.json"


class CapabilityContractSpecTests(unittest.TestCase):
    def test_forge_mirror_in_sync(self, root_override: Path | None = None):
        base = ROOT if root_override is None else root_override
        forge_root = base / "projects" / "forge"
        self.assertTrue(
            forge_root.is_dir(),
            f"missing projects/forge directory at {forge_root}; contract mirror check cannot silently skip",
        )
        src = base / SPEC
        dst = forge_root / SPEC
        self.assertTrue(dst.is_file(), f"missing forge mirror file: {dst}")
        self.assertEqual(
            dst.read_bytes().replace(b"\r\n", b"\n"),
            src.read_bytes().replace(b"\r\n", b"\n"),
            f"forge mirror out of sync with root for {SPEC}",
        )

    def test_forge_mirror_check_fails_when_spec_differs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            src = base / SPEC
            dst = base / "projects" / "forge" / SPEC
            src.parent.mkdir(parents=True)
            dst.parent.mkdir(parents=True)
            src.write_bytes((ROOT / SPEC).read_bytes())
            dst.write_bytes(src.read_bytes() + b"\n")
            with self.assertRaisesRegex(AssertionError, "forge mirror out of sync with root"):
                self.test_forge_mirror_in_sync(root_override=base)
