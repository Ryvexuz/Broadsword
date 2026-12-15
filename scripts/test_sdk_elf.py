"""Exercise the SDK ELF audit without installed SDKs or Linux tools."""

import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "native" / "build" / "sdk_elf.py"
SPEC = importlib.util.spec_from_file_location("sdk_elf", SCRIPT)
sdk_elf = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sdk_elf)


class SdkElfTests(unittest.TestCase):
    def audit(self, readelf, ldd=None):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp).resolve() / "package"
            path = prefix / "lib" / "libsample.so"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"\x7fELF")

            # Only replace tool output. Run the real parsers and both GPL checks.
            outputs = {("readelf", "-dW", path): readelf}
            if ldd is not None:
                outputs[("ldd", path)] = ldd
            with patch.object(sdk_elf, "command", side_effect=lambda *args: outputs[args]):
                return sdk_elf.inspect(prefix)

    def test_absolute_runpath(self):
        with self.assertRaisesRegex(ValueError, "unsafe runtime path '/opt/sdk/lib'"):
            self.audit("(RUNPATH) Library runpath: [$ORIGIN:/opt/sdk/lib]")

    def test_runpath_escapes_package(self):
        with self.assertRaisesRegex(ValueError, r"unsafe runtime path '\$ORIGIN/\.\./\.\./tools/lib'"):
            self.audit("(RUNPATH) Library runpath: [$ORIGIN/../../tools/lib]")

    def test_braced_origin(self):
        with self.assertRaisesRegex(ValueError, r"unsafe runtime path '\$\{ORIGIN\}'"):
            self.audit("(RUNPATH) Library runpath: [${ORIGIN}]")

    def test_needed_with_slash(self):
        with self.assertRaisesRegex(ValueError, r"path in dynamic library name sub/libfoo\.so"):
            self.audit("(NEEDED) Shared library: [sub/libfoo.so]")

    def test_direct_gpl_dependency(self):
        with self.assertRaisesRegex(ValueError, r"disallowed GPL dependency libjbig\.so\.0"):
            self.audit("(NEEDED) Shared library: [libjbig.so.0]")

    def test_indirect_gpl_dependency(self):
        with self.assertRaisesRegex(ValueError, r"disallowed GPL dependency libjbig\.so\.0"):
            self.audit(
                "(NEEDED) Shared library: [libtiff.so.6]",
                ldd="\tlibjbig.so.0 => /usr/lib/libjbig.so.0 (0x00007f00)\n",
            )

    def test_package_relative_runpath(self):
        result = self.audit("(RUNPATH) Library runpath: [$ORIGIN/../lib]")
        tags = result["elf"][str(Path("lib") / "libsample.so")]
        self.assertEqual(tags["runpath"], ["$ORIGIN/../lib"])


if __name__ == "__main__":
    unittest.main()
