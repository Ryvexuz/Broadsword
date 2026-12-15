"""Exercise the SDK ELF audit without installed SDKs or Linux tools."""

import importlib.util
import json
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

    def test_missing_runtime_cannot_fall_back_to_host(self):
        # Exercise the indirect case too. ldd can succeed even if a copy
        # lost its bundled dependency, and readelf alone won't show it.
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            root = Path(tmp).resolve()
            prefix = root / "package"
            (prefix / "lib").mkdir(parents=True)

            def dependencies(target):
                # Format the loader's POSIX path even on a Windows CI host.
                path = target.as_posix().removeprefix(target.drive)
                output = f"\t{target.name} => {path} (0x00007f00)\n"
                with patch.object(sdk_elf, "command", return_value=output):
                    return sdk_elf.dependencies(prefix / "tool", prefix)

            for name in ("libz.so.1", "liblzma.so.5", "libexpat.so.1"):
                with self.subTest(name=name):
                    host = root / name
                    host.touch()
                    with self.assertRaisesRegex(ValueError, "bundled .* resolved to"):
                        dependencies(host)
                    local = prefix / "lib" / name
                    local.touch()
                    self.assertEqual(dependencies(local), [])

    def test_package_relative_runpath(self):
        result = self.audit("(RUNPATH) Library runpath: [$ORIGIN/../lib]")
        tags = result["elf"][str(Path("lib") / "libsample.so")]
        self.assertEqual(tags["runpath"], ["$ORIGIN/../lib"])


class SystemLibraryTests(unittest.TestCase):
    def setUp(self):
        # Use real paths and stand in for the two Linux tools on Windows CI.
        tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.prefix = root / "sdks" / "relocated"
        self.prefix.mkdir(parents=True)
        self.host = root / "system libs"
        self.host.mkdir()
        self.tool = self.prefix / "tool"
        self.tool.write_bytes(b"\x7fELF")
        self.outputs = {}
        self.lines = []
        self.enterContext(patch.object(sdk_elf, "SYSTEM_DIRS", {self.host}))
        self.enterContext(patch.object(sdk_elf, "command", side_effect=lambda *args: self.outputs[args]))

    def resolve(self, name, *, directory=None, soname=None, bare=False, link_to=None):
        target = (directory or self.host) / name
        if link_to is None:
            target.touch()
        else:
            link_to.touch()
            target.symlink_to(link_to)
        # ldd reports the link, but the audit reads the underlying ELF.
        path = target.as_posix().removeprefix(target.drive)
        mapping = "" if bare else f"{name} => "
        self.lines.append(f"\t{mapping}{path} (0x00007f00)")
        resolved = target.resolve(strict=True)
        self.outputs["readelf", "-dW", resolved] = f"(SONAME) Library soname: [{soname or name}]"

    def audit(self, *needed, package=None):
        self.outputs["readelf", "-dW", self.tool] = "\n".join(
            f"(NEEDED) Shared library: [{name}]" for name in needed
        )
        self.outputs["ldd", self.tool] = "\n".join(self.lines)
        return sdk_elf.inspect(self.prefix, package=package)

    def test_relocated_curl_and_interpreter(self):
        (self.prefix / "build-receipt.json").write_text(json.dumps({"package": "proj-gdal"}))
        self.lines.append("\tlinux-vdso.so.1 (0x00007f00)")
        self.resolve("libcurl.so.4", directory=self.prefix)
        self.resolve("libssl.so.3")
        self.resolve("libcrypto.so.3")
        self.resolve("ld-linux-x86-64.so.2", bare=True)
        result = self.audit("libcurl.so.4", "ld-linux-x86-64.so.2")
        self.assertEqual(result["system_libraries"], ["libcrypto.so.3", "libssl.so.3"])

    def test_unlisted_system_library_direct_and_indirect(self):
        self.resolve("libc.so.6")
        self.resolve("libsqlite3.so.0")
        for direct in ("libc.so.6", "libsqlite3.so.0"):
            with self.subTest(direct=direct), self.assertRaisesRegex(
                ValueError, r"disallowed system library libsqlite3\.so\.0"
            ):
                self.audit(direct, package="proj-gdal")

    def test_package_exceptions_do_not_leak(self):
        for package, name in (
            ("proj-gdal", "libssl.so.3"),
            ("proj-gdal", "libcrypto.so.3"),
            ("occt", "libGL.so.1"),
            ("lldb-dap", "libatomic.so.1"),
        ):
            with self.subTest(name=name):
                self.lines.clear()
                self.resolve(name)
                self.assertEqual(self.audit(name, package=package)["system_libraries"], [name])
                # A copied or stale list in a receipt cannot authorize a library.
                (self.prefix / "build-receipt.json").write_text(json.dumps({
                    "package": "sdl3", "allowed_system_libraries": [name],
                }))
                with self.assertRaisesRegex(ValueError, "disallowed system library"):
                    self.audit(name)

    def test_allowed_name_outside_system_directories(self):
        self.resolve("libc.so.6", directory=self.host.parent)
        with self.assertRaisesRegex(ValueError, "outside system directories"):
            self.audit("libc.so.6")

    def test_symlink_out_of_system_directory(self):
        self.resolve("libc.so.6", link_to=self.host.parent / "libc.so.6")
        with self.assertRaisesRegex(ValueError, "outside system directories"):
            self.audit("libc.so.6")

    def test_symlink_into_system_directory(self):
        self.resolve("libc.so.6", directory=self.host.parent, link_to=self.host / "libc.so.6")
        self.assertEqual(self.audit("libc.so.6")["system_libraries"], ["libc.so.6"])

    def test_library_in_system_subdirectory(self):
        sub = self.host / "sub"
        sub.mkdir()
        self.resolve("libc.so.6", directory=sub)
        with self.assertRaisesRegex(ValueError, "outside system directories"):
            self.audit("libc.so.6")

    def test_bare_loader_outside_system_directories(self):
        self.resolve("libc.so.6")
        self.resolve("ld-linux-x86-64.so.2", directory=self.host.parent, bare=True)
        with self.assertRaisesRegex(ValueError, "outside system directories"):
            self.audit("libc.so.6")

    def test_wrong_soname_in_system_directory(self):
        self.resolve("libm.so.6", soname="libother.so.1")
        with self.assertRaisesRegex(ValueError, "expected SONAME"):
            self.audit("libm.so.6")

    def test_missing_soname_in_system_directory(self):
        self.resolve("libc.so.6")
        self.outputs["readelf", "-dW", self.host / "libc.so.6"] = (
            "(NEEDED) Shared library: [ld-linux-x86-64.so.2]"
        )
        with self.assertRaisesRegex(ValueError, r"expected SONAME libc\.so\.6 .*got \[\]"):
            self.audit("libc.so.6")

    def test_missing_direct_mapping(self):
        self.resolve("libc.so.6")
        with self.assertRaisesRegex(ValueError, r"DT_NEEDED absent from ldd: .*libfoo"):
            self.audit("libc.so.6", "libfoo.so.1")

    def test_unparsed_indirect_mapping(self):
        self.resolve("libc.so.6")
        self.lines.append("libfoo.so.1 => relative/libfoo.so.1 (0x00007f00)")
        with self.assertRaisesRegex(ValueError, "unrecognized ldd result"):
            self.audit("libc.so.6")


if __name__ == "__main__":
    unittest.main()
