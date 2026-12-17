#!/usr/bin/env python3
"""Tests for scripts/linux_notices.py using disposable SDK prefixes and receipts."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import unittest.mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import linux_notices as ln  # noqa: E402

MANIFEST = """\
schema_version = 1

[[packages]]
id = "widget"
version = "1.0"
license = "MIT"
linkage = "dynamic-permissive"
rel_dir = "shared/native/widget-1.0"
license_files = ["LICENSE"]

[packages.targets.linux-x86_64]
kind = "source-build"
version = "1.0"
install_prefix = "widget-1.0-linux-x86_64"
sources = [
    { id = "widget", version = "1.0", license = "MIT", linkage = "dynamic-permissive", url = "https://example.invalid/widget-1.0.tar.gz", sha256 = "00" },
]
license_files = ["share/doc/widget/LICENSE", "share/doc/widget/NOTICE.md"]
"""


def _can_symlink() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        try:
            os.symlink("target", Path(tmp) / "link")
        except (OSError, NotImplementedError):
            return False
    return True


CAN_SYMLINK = _can_symlink()
NO_SYMLINK = "this platform/user cannot create symlinks (Windows without Developer Mode)"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class SdkFixture:
    def __init__(self, base: Path) -> None:
        self.root = base / "sdk"
        self.root.mkdir(parents=True)
        self.manifest = base / "manifest.toml"
        self.manifest.write_text(MANIFEST, encoding="utf-8")

    def package(
        self,
        name: str,
        *,
        package: str | None = None,
        license: str = "MIT",
        linkage: str = "dynamic-permissive",
        files: dict[str, bytes] | None = None,
        symlinks: dict[str, str] | None = None,
        **overrides: object,
    ) -> Path:
        pkg = self.root / name
        pkg.mkdir()
        files = {"share/licenses/" + name + ".txt": f"{name} license\n".encode(), "lib/lib.so": b"\x7fELF"} \
            if files is None else files
        entries = []
        for rel, data in sorted(files.items()):
            path = pkg / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            entries.append({"path": rel, "kind": "file", "mode": "0644", "size": len(data), "sha256": _sha(data)})
        for rel, target in sorted((symlinks or {}).items()):
            path = pkg / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(target, path)
            entries.append({"path": rel, "kind": "symlink", "target": target})
        receipt = {
            "schema_version": 1,
            "package": package or name.split("-")[0],
            "version": "1.0",
            "platform": "linux-x86_64",
            "license": license,
            "linkage": linkage,
            "source_url": f"https://example.invalid/{name}.tar.gz",
            "sha256": "ab" * 32,
            "files": entries,
        }
        receipt.update(overrides)
        (pkg / ln.RECEIPT).write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        return pkg

    def receipt(self, name: str) -> dict:
        return json.loads((self.root / name / ln.RECEIPT).read_text(encoding="utf-8"))

    def save_receipt(self, name: str, data: dict) -> None:
        (self.root / name / ln.RECEIPT).write_text(json.dumps(data), encoding="utf-8")


class LinuxNoticesTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="test_linux_notices_")
        self.base = Path(self._tmp.name)
        self.sdk = SdkFixture(self.base)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_tool(self, *args: str, sdk: SdkFixture | None = None) -> tuple[int, str]:
        sdk = sdk or self.sdk
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = ln.main(["--sdk-root", str(sdk.root), "--manifest", str(sdk.manifest), *args])
        return rc, out.getvalue()

    # policy
    def test_license_policy_terms(self) -> None:
        cases = {
            ("MIT", "dynamic-permissive"): ([], []),
            ("Apache-2.0 WITH LLVM-exception AND Zlib", "tool-process"): ([], []),
            ("LGPL-2.1-only WITH OCCT-exception-1.0 AND MIT", "dynamic-lgpl"): ([], []),
            ("MIT OR GPL-2.0-only", "dynamic"): ([], []),
            ("(MIT OR Apache-2.0) AND 0BSD", "dynamic"): ([], []),
            ("MIT AND LicenseRef-ncurses", "tool-process"): ([], ["LicenseRef-ncurses"]),
        }
        for (expr, linkage), (viol, unrev) in cases.items():
            with self.subTest(expr=expr):
                got_v, got_u = ln.classify_license("p", expr, linkage)
                self.assertEqual((got_v, got_u), (viol, unrev))
        for expr, linkage in (("GPL-3.0-or-later", "dynamic-permissive"),
                              ("MIT AND GPL-2.0-only", "tool-process"),
                              ("AGPL-3.0-only", "dynamic"),
                              ("LGPL-3.0-or-later", "dynamic"),
                              ("LGPL-2.1-only AND MIT", "static"),
                              ("GPL-2.0-only OR LicenseRef-unknown", "dynamic")):
            with self.subTest(expr=expr, linkage=linkage):
                got_v, _ = ln.classify_license("p", expr, linkage)
                self.assertTrue(got_v, f"{expr} with {linkage} must be a GPL violation")

    # happy path and determinism
    def test_clean_prefix_summarises_writes_and_checks_deterministically(self) -> None:
        self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        self.sdk.package("widget-1.0-linux-x86_64", files={
            "share/doc/widget/LICENSE": b"widget license\n",
            "share/doc/widget/NOTICE.md": b"widget notice\n",
            "share/licenses/ignored.txt": b"not declared by the manifest\n",
        })
        rc, out = self.run_tool("--summary")
        self.assertEqual(rc, 0, out)
        self.assertIn("2 receipts, 0 GPL violations, 0 errors, 0 unreviewed terms", out)
        self.assertIn("widget-1.0-linux-x86_64: widget 1.0 [MIT] dynamic-permissive; 2 license file(s) from manifest", out)

        report = self.base / "out" / "NOTICES.linux.md"
        rc, out = self.run_tool("--write", str(report))
        self.assertEqual(rc, 0, out)
        text = report.read_text(encoding="utf-8")
        self.assertIn("Bundled source `widget` 1.0: `MIT`", text)
        self.assertIn(f"`share/doc/widget/LICENSE` sha256 `{_sha(b'widget license' + bytes([10]))}`", text)
        self.assertNotIn("ignored.txt", text)
        self.assertNotIn(str(self.base), text)
        self.assertLess(text.index("## widget-1.0"), text.index("## zlib-1.4"))

        # An identical prefix at another path renders byte-identical output.
        other = SdkFixture(self.base / "copy")
        other.package("widget-1.0-linux-x86_64", files={
            "share/doc/widget/LICENSE": b"widget license\n",
            "share/doc/widget/NOTICE.md": b"widget notice\n",
            "share/licenses/ignored.txt": b"not declared by the manifest\n",
        })
        other.package("zlib-1.4-linux-x86_64", license="Zlib")
        report2 = self.base / "out" / "again.md"
        rc, out = self.run_tool("--write", str(report2), sdk=other)
        self.assertEqual(rc, 0, out)
        self.assertEqual(report.read_bytes(), report2.read_bytes())

        rc, out = self.run_tool("--check", str(report))
        self.assertEqual(rc, 0, out)
        report.write_text(text.replace("Zlib", "MIT", 1), encoding="utf-8")
        rc, out = self.run_tool("--check", str(report))
        self.assertEqual(rc, 1, out)
        self.assertIn("out of date", out)

    def test_staged_shared_native_names_map_to_the_manifest_too(self) -> None:
        self.sdk.package("widget-1.0", package="widget", files={
            "share/doc/widget/LICENSE": b"l\n", "share/doc/widget/NOTICE.md": b"n\n"})
        rc, out = self.run_tool()
        self.assertEqual(rc, 0, out)
        self.assertIn("2 license file(s) from manifest", out)

    def test_include_texts_embeds_license_text(self) -> None:
        self.sdk.package("xz-5.8.5-linux-x86_64", license="0BSD",
                         files={"share/licenses/xz/COPYING.0BSD": b"```\nzero clause\n"})
        report = self.base / "n.md"
        rc, out = self.run_tool("--write", str(report), "--include-texts")
        self.assertEqual(rc, 0, out)
        text = report.read_text(encoding="utf-8")
        self.assertIn("### xz-5.8.5-linux-x86_64/share/licenses/xz/COPYING.0BSD", text)
        self.assertIn("````text\n```\nzero clause\n````", text)

    @unittest.skipUnless(CAN_SYMLINK, NO_SYMLINK)
    def test_receipt_symlink_to_license_inside_package_is_followed(self) -> None:
        self.sdk.package("sdl3-3.4.22-linux-x86_64", license="Zlib", linkage="dynamic",
                         files={"share/doc/sdl3/LICENSE.txt": b"zlib\n"},
                         symlinks={"share/licenses/sdl3.txt": "../doc/sdl3/LICENSE.txt"})
        rc, out = self.run_tool()
        self.assertEqual(rc, 0, out)
        self.assertIn("2 license file(s) from receipt", out)

    # fail closed
    def assert_fails(self, needle: str, *args: str) -> str:
        report = self.base / "never.md"
        rc, out = self.run_tool("--write", str(report), *args)
        self.assertEqual(rc, 1, out)
        self.assertIn(needle, out)
        self.assertIn("nothing written", out)
        self.assertFalse(report.exists())
        return out

    def test_gpl_receipt_fails_closed(self) -> None:
        self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        self.sdk.package("readline-8-linux-x86_64", license="GPL-3.0-or-later")
        out = self.assert_fails("GPL / non-allowlisted copyleft license 'GPL-3.0-or-later' is forbidden")
        self.assertIn("1 GPL violations", out)

    def test_static_lgpl_receipt_fails_closed(self) -> None:
        self.sdk.package("ffmpeg-9-linux-x86_64", license="LGPL-3.0-or-later AND BSD-2-Clause", linkage="static")
        self.assert_fails("requires linkage = 'dynamic-lgpl'")

    def test_unreviewed_terms_are_reported_but_do_not_fail(self) -> None:
        self.sdk.package("lldb-23-linux-x86_64", license="Apache-2.0 WITH LLVM-exception AND LicenseRef-ncurses",
                         linkage="tool-process")
        rc, out = self.run_tool()
        self.assertEqual(rc, 0, out)
        self.assertIn("unreviewed LicenseRef-ncurses", out)
        self.assertIn("1 unreviewed terms", out)

    def test_corrupt_receipts_fail_closed(self) -> None:
        mutations = {
            "garbage": None,
            "schema": {"schema_version": 2},
            "nolicense": {"license": ""},
            "nolinkage": {"linkage": None},
            "nofiles": {"files": "lib/lib.so"},
            "badentry": {"files": [{"kind": "file"}]},
            "escape": {"files": [{"path": "../outside", "kind": "file", "sha256": "00" * 32}]},
            "platform": {"platform": "windows-x86_64"},
        }
        for i, (label, change) in enumerate(mutations.items()):
            with self.subTest(label=label):
                sdk = SdkFixture(self.base / f"c{i}")
                sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
                if change is None:
                    (sdk.root / "zlib-1.4-linux-x86_64" / ln.RECEIPT).write_text("{not json", encoding="utf-8")
                else:
                    data = sdk.receipt("zlib-1.4-linux-x86_64")
                    data.update(change)
                    sdk.save_receipt("zlib-1.4-linux-x86_64", data)
                rc, out = self.run_tool("--summary", sdk=sdk)
                self.assertEqual(rc, 1, out)
                self.assertIn("1 errors", out)

    def test_tampered_license_file_fails_closed(self) -> None:
        pkg = self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        (pkg / "share/licenses/zlib-1.4-linux-x86_64.txt").write_bytes(b"edited\n")
        self.assert_fails("does not match the receipt")

    def test_missing_declared_license_file_fails_closed(self) -> None:
        self.sdk.package("widget-1.0-linux-x86_64", files={"share/doc/widget/LICENSE": b"l\n"})
        self.assert_fails("license file share/doc/widget/NOTICE.md is not listed in the receipt")

    def test_license_file_deleted_from_disk_fails_closed(self) -> None:
        pkg = self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        (pkg / "share/licenses/zlib-1.4-linux-x86_64.txt").unlink()
        self.assert_fails("missing or not a regular file on disk")

    @unittest.skipUnless(CAN_SYMLINK, NO_SYMLINK)
    def test_license_symlink_escaping_the_package_fails_closed(self) -> None:
        outside = self.base / "outside.txt"
        outside.write_text("x\n", encoding="utf-8")
        self.sdk.package("evil-1-linux-x86_64", files={"lib/a.so": b"a"},
                         symlinks={"share/licenses/evil.txt": "../../../../outside.txt"})
        self.assert_fails("points outside the package")

    @unittest.skipUnless(CAN_SYMLINK, NO_SYMLINK)
    def test_on_disk_symlink_where_receipt_says_file_fails_closed(self) -> None:
        pkg = self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        lic = pkg / "share/licenses/zlib-1.4-linux-x86_64.txt"
        data = lic.read_bytes()
        lic.unlink()
        real = self.base / "elsewhere.txt"
        real.write_bytes(data)
        os.symlink(real, lic)
        self.assert_fails("missing or not a regular file on disk")

    def test_package_without_any_license_file_fails_closed(self) -> None:
        self.sdk.package("bare-1-linux-x86_64", files={"lib/a.so": b"a"})
        self.assert_fails("no license files declared")

    def test_empty_or_missing_prefix_is_an_error(self) -> None:
        rc, out = self.run_tool()
        self.assertEqual(rc, 2, out)
        self.assertIn("no */build-receipt.json", out)
        out_io = io.StringIO()
        with contextlib.redirect_stderr(out_io), contextlib.redirect_stdout(out_io):
            rc = ln.main(["--sdk-root", str(self.base / "absent"), "--manifest", str(self.sdk.manifest)])
        self.assertEqual(rc, 2)

    def test_refuses_to_overwrite_third_party_notices(self) -> None:
        self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        before = ln.PROTECTED.read_bytes() if ln.PROTECTED.exists() else None
        rc, out = self.run_tool("--write", str(ln.PROTECTED))
        self.assertEqual(rc, 2, out)
        self.assertIn("refusing to overwrite THIRD_PARTY_NOTICES.md", out)
        after = ln.PROTECTED.read_bytes() if ln.PROTECTED.exists() else None
        self.assertEqual(before, after)

    # GAP3-03b (NR-G303 BLOCKING 1, 3, 4 and NIT 3)
    @unittest.skipUnless(CAN_SYMLINK, NO_SYMLINK)
    def test_write_refuses_a_symlink_destination_and_keeps_its_target(self) -> None:
        self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        victim = self.base / "victim.md"
        victim.write_bytes(b"keep\n")
        link = self.base / "report.md"
        os.symlink(victim, link)
        rc, out = self.run_tool("--write", str(link))
        self.assertEqual(rc, 2, out)
        self.assertIn("it is a symlink or junction", out)
        self.assertTrue(link.is_symlink())
        self.assertEqual(victim.read_bytes(), b"keep\n")

    @unittest.skipUnless(CAN_SYMLINK, NO_SYMLINK)
    def test_write_refuses_a_symlinked_ancestor_directory(self) -> None:
        self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        outside = self.base / "outside"
        outside.mkdir()
        os.symlink(outside, self.base / "linked", target_is_directory=True)
        for dest in (self.base / "linked" / "report.md", self.base / "linked" / "new" / "report.md"):
            with self.subTest(dest=dest):
                rc, out = self.run_tool("--write", str(dest))
                self.assertEqual(rc, 2, out)
                self.assertIn("is a symlink or junction", out)
                self.assertEqual(list(outside.iterdir()), [])

    def test_write_refuses_a_directory_destination(self) -> None:
        self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        folder = self.base / "a-dir"
        folder.mkdir()
        rc, out = self.run_tool("--write", str(folder))
        self.assertEqual(rc, 2, out)
        self.assertIn("it is not a regular file", out)
        self.assertEqual(list(folder.iterdir()), [])

    @unittest.skipUnless(CAN_SYMLINK, NO_SYMLINK)
    def test_check_refuses_a_symlinked_report(self) -> None:
        self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        report = self.base / "real.md"
        rc, out = self.run_tool("--write", str(report))
        self.assertEqual(rc, 0, out)
        link = self.base / "link.md"
        os.symlink(report, link)
        rc, out = self.run_tool("--check", str(link))
        self.assertEqual(rc, 1, out)
        self.assertIn("it is a symlink or junction", out)

    def test_check_does_not_load_an_oversized_report(self) -> None:
        self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        report = self.base / "real.md"
        rc, out = self.run_tool("--write", str(report))
        self.assertEqual(rc, 0, out)
        crlf = report.read_bytes().replace(b"\n", b"\r\n")
        report.write_bytes(crlf)
        rc, out = self.run_tool("--check", str(report))
        self.assertEqual(rc, 0, out)
        report.write_bytes(crlf + b"x" * (len(crlf) + 1))
        rc, out = self.run_tool("--check", str(report))
        self.assertEqual(rc, 1, out)
        self.assertIn("out of date", out)

    @unittest.skipUnless(CAN_SYMLINK, NO_SYMLINK)
    def test_symlinked_package_directories_are_not_scanned(self) -> None:
        self.sdk.package("opencolorio-2.6.0-linux-x86_64", license="BSD-3-Clause")
        os.symlink("opencolorio-2.6.0-linux-x86_64", self.sdk.root / "opencolorio-2.6.0", target_is_directory=True)
        escaped = SdkFixture(self.base / "elsewhere")
        escaped.package("evil-1-linux-x86_64", license="GPL-3.0-only")
        os.symlink(escaped.root / "evil-1-linux-x86_64", self.sdk.root / "evil-1-linux-x86_64",
                   target_is_directory=True)
        rc, out = self.run_tool()
        self.assertEqual(rc, 0, out)
        self.assertIn("linux notices: 1 receipts", out)
        self.assertEqual([e.directory for e in ln.scan(self.sdk.root, self.sdk.manifest)],
                         ["opencolorio-2.6.0-linux-x86_64"])

    @unittest.skipUnless(CAN_SYMLINK, NO_SYMLINK)
    def test_symlinked_receipt_fails_closed(self) -> None:
        pkg = self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        real = self.base / "receipt-elsewhere.json"
        (pkg / ln.RECEIPT).rename(real)
        os.symlink(real, pkg / ln.RECEIPT)
        self.assert_fails(f"{ln.RECEIPT} is a symlink or junction")

    def test_non_regular_receipt_fails_closed(self) -> None:
        pkg = self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        (pkg / ln.RECEIPT).unlink()
        (pkg / ln.RECEIPT).mkdir()
        (pkg / ln.RECEIPT / "x").write_text("{}", encoding="utf-8")
        self.assert_fails("missing or not a regular file")

    def test_oversized_receipt_and_license_fail_closed(self) -> None:
        pkg = self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        size = (pkg / ln.RECEIPT).stat().st_size
        with unittest.mock.patch.object(ln, "MAX_RECEIPT_BYTES", size - 1):
            self.assert_fails(f"is larger than {size - 1} bytes")
        with unittest.mock.patch.object(ln, "MAX_LICENSE_BYTES", 4):
            self.assert_fails("is larger than 4 bytes")

    @unittest.skipUnless(CAN_SYMLINK, NO_SYMLINK)
    def test_license_file_under_a_symlinked_directory_fails_closed(self) -> None:
        # The receipt records a regular file, but share/licenses on disk is a link (here back into
        # the package, so the resolved path alone would still look in-package).
        pkg = self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib", files={
            "share/licenses/zlib.txt": b"zlib\n", "share/doc/zlib.txt": b"zlib\n"})
        os.replace(pkg / "share/licenses/zlib.txt", pkg / "share/doc/zlib.txt")
        (pkg / "share/licenses").rmdir()
        os.symlink("doc", pkg / "share/licenses", target_is_directory=True)
        self.assert_fails("traverses symlink ancestor 'licenses'")

    def test_receipt_symlink_targets_are_bounded_and_validated(self) -> None:
        chain = {f"l{i}": {"kind": "symlink", "target": f"l{i + 1}"} for i in range(ln.MAX_SYMLINK_HOPS + 1)}
        chain[f"l{ln.MAX_SYMLINK_HOPS + 1}"] = {"kind": "file", "sha256": "00" * 32}
        with self.assertRaisesRegex(ln.NoticeError, f"exceeds {ln.MAX_SYMLINK_HOPS} hops"):
            ln._resolve_in_receipt("l0", chain)
        short = {k: v for k, v in chain.items() if int(k[1:]) >= 2}
        self.assertEqual(ln._resolve_in_receipt("l2", short)[0], f"l{ln.MAX_SYMLINK_HOPS + 1}")
        for target in ("/etc/passwd", "..\\x", "a\0b", "C:x", ""):
            with self.subTest(target=target), self.assertRaises(ln.NoticeError):
                ln._resolve_in_receipt("a/lic", {"a/lic": {"kind": "symlink", "target": target},
                                                 "etc/passwd": {"kind": "file"}})

    def test_license_text_is_loaded_only_with_include_texts(self) -> None:
        self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        plain = ln.scan(self.sdk.root, self.sdk.manifest)
        self.assertEqual([lf.text for e in plain for lf in e.license_files], [""])
        texts = ln.scan(self.sdk.root, self.sdk.manifest, include_texts=True)
        self.assertEqual([lf.text for e in texts for lf in e.license_files], ["zlib-1.4-linux-x86_64 license\n"])

    def test_with_exceptions_are_checked(self) -> None:
        cases = {
            ("MIT WITH GPL-3.0-only", "dynamic"): (True, []),
            ("Apache-2.0 WITH Classpath-GPL-exception AND Zlib", "dynamic"): (True, []),
            ("MIT WITH proprietary-restriction", "dynamic"): (False, ["MIT WITH proprietary-restriction"]),
            ("MIT WITH", "dynamic"): (False, ["MIT WITH"]),
            ("Apache-2.0 WITH LLVM-exception", "tool-process"): (False, []),
            ("MIT WITH proprietary-restriction OR Zlib", "dynamic"): (False, []),
        }
        for (expr, linkage), (violates, unreviewed) in cases.items():
            with self.subTest(expr=expr):
                got_v, got_u = ln.classify_license("p", expr, linkage)
                self.assertEqual((bool(got_v), got_u), (violates, unreviewed))
        self.sdk.package("evil-1-linux-x86_64", license="MIT WITH GPL-3.0-only")
        self.assert_fails("is GPL-named and not a reviewed exception")

    # GAP3-03c (NR-G303b BLOCKING 1): an unknown exception must not hide the base term's check.
    def test_unknown_exception_still_checks_gpl_and_lgpl_base_terms(self) -> None:
        violating = [
            ("GPL-3.0-only WITH GCC-exception-3.1", "dynamic"),
            ("GPL-2.0-only WITH Classpath-exception-2.0", "dynamic"),
            ("AGPL-3.0-only WITH foo", "dynamic"),
            ("GPL-3.0-only WITH foo", "tool-process"),
            ("LGPL-3.0-only WITH foo", "static"),
            ("LGPL-2.1-only WITH foo", "static"),
            ("LGPL-2.1-or-later WITH foo", "dynamic"),
            ("GPL-3.0-only WITH foo OR LGPL-3.0-only WITH bar", "static"),
            ("Zlib AND GPL-3.0-only WITH foo", "dynamic"),
        ]
        for expr, linkage in violating:
            with self.subTest(expr=expr, linkage=linkage):
                got_v, got_u = ln.classify_license("p", expr, linkage)
                self.assertTrue(got_v, (expr, linkage, got_v, got_u))
        # With the allowed linkage an allow-listed LGPL term is fine, but the unknown exception
        # still needs review.
        self.assertEqual(ln.classify_license("p", "LGPL-2.1-only WITH foo", "dynamic-lgpl"),
                         ([], ["LGPL-2.1-only WITH foo"]))
        # An unknown exception on an unknown term is reported once, as the whole label.
        self.assertEqual(ln.classify_license("p", "Foo WITH bar", "dynamic"), ([], ["Foo WITH bar"]))
        # Known exceptions keep working.
        self.assertEqual(ln.classify_license("p", "Apache-2.0 WITH LLVM-exception", "dynamic"), ([], []))
        self.sdk.package("gccrt-1-linux-x86_64", license="GPL-3.0-only WITH GCC-exception-3.1", linkage="dynamic")
        self.assert_fails("GPL / non-allowlisted copyleft license 'GPL-3.0-only' is forbidden")
        self.sdk.package("lgstatic-1-linux-x86_64", license="LGPL-2.1-only WITH foo", linkage="static")
        self.assert_fails("static or non-dynamic LGPL is forbidden")

    # GAP3-03c (NR-G303b NIT 1)
    @unittest.skipUnless(CAN_SYMLINK, NO_SYMLINK)
    def test_write_to_a_symlink_loop_is_a_clean_refusal(self) -> None:
        self.sdk.package("zlib-1.4-linux-x86_64", license="Zlib")
        loop = self.base / "loop.md"
        os.symlink(loop, loop)
        rc, out = self.run_tool("--write", str(loop))
        self.assertEqual(rc, 2, out)
        self.assertIn("is a symlink or junction", out)
        self.assertTrue(loop.is_symlink())

    def test_include_texts_fence_outgrows_any_backtick_run(self) -> None:
        self.sdk.package("xz-5.8.5-linux-x86_64", license="0BSD",
                         files={"share/licenses/xz/COPYING": b"a ```` b\n`````\n"})
        report = self.base / "n.md"
        rc, out = self.run_tool("--write", str(report), "--include-texts")
        self.assertEqual(rc, 0, out)
        self.assertIn("``````text\na ```` b\n`````\n``````\n", report.read_text(encoding="utf-8"))


class StagedSdkTests(unittest.TestCase):
    """Zero-GPL check over the real staged Linux SDK prefix on a machine that has one."""

    SDK = ln.default_sdk_root()

    @unittest.skipUnless(any(SDK.glob(f"*/{ln.RECEIPT}")) if SDK.is_dir() else False,
                         f"no staged Linux SDK receipts under {SDK} (built by native/build/*.sh)")
    def test_staged_receipts_have_no_gpl_violations(self) -> None:
        entries = ln.scan(self.SDK, ln.REPO / "native" / "manifest.toml")
        self.assertTrue(entries)
        self.assertEqual([v for e in entries for v in e.gpl_violations], [])


if __name__ == "__main__":
    unittest.main()
