"""Run with python3 -I -B native/build/test-ffmpeg-licenses.py <installed SDK prefix>."""

import ctypes
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
import unittest


# Compare against the original pinned archives in BROADSWORD_SDK_CACHE.
TEXTS = {
    "ffmpeg-9.1.tar.xz": {
        f"ffmpeg-9.1/{name}": f"ffmpeg/{name}"
        for name in ("COPYING.LGPLv3", "COPYING.GPLv3", "LICENSE.md")
    },
    "openh264-2.6.0.tar.gz": {"openh264-2.6.0/LICENSE": "openh264/LICENSE"},
    "zlib-1.4.tar.xz": {"zlib-1.4/LICENSE": "zlib.txt"},
    "xz-5.8.5.tar.xz": {"xz-5.8.5/COPYING.0BSD": "liblzma.txt"},
}
FFMPEG = {"avcodec", "avdevice", "avfilter", "avformat", "avutil", "swresample", "swscale"}
RUNTIMES = {"openh264", "z", "lzma"}
prefix = None


class FFmpegLicenses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if prefix is None:
            raise RuntimeError(__doc__)

    def setUp(self):
        self.receipt = json.loads((prefix / "build-receipt.json").read_text(encoding="utf-8"))
        self.licenses = prefix / "share/licenses"
        self.notice = (self.licenses / "ffmpeg/NOTICE").read_text(encoding="utf-8")
        flags = self.receipt["configure_flags"]
        self.flags = flags[:flags.index("--- zlib ---")]

    def test_configuration(self):
        def ffmpeg(option):
            return subprocess.check_output([prefix / "bin/ffmpeg", "-hide_banner", option], text=True)

        license_text = ffmpeg("-L")
        self.assertIn("GNU Lesser General Public License", license_text)
        self.assertIn("either version 3 of the License, or\n(at your option) any later version", license_text)
        # FFmpeg shell-quotes values containing commas in its configuration string.
        version = ffmpeg("-version").splitlines()
        config = next(s for s in version if s.startswith("configuration: "))
        self.assertEqual(shlex.split(config)[1:], self.flags)
        buildconf = ffmpeg("-buildconf").strip().removesuffix("\n\nExiting with exit code 0")
        self.assertEqual(shlex.split(buildconf), ["configuration:", *self.flags])
        # A relocated SDK still reports its original configure prefix.
        (build_prefix,) = (flag.removeprefix("--prefix=") for flag in self.flags
                           if flag.startswith("--prefix="))
        self.assertTrue(Path(build_prefix).is_absolute())
        notice_flags = [flag.replace(build_prefix, "${PREFIX}") for flag in self.flags]
        self.assertEqual([s for s in self.notice.splitlines() if s.startswith("--")], notice_flags)
        self.assertNotIn(build_prefix, self.notice)
        self.assertNotIn("/home/", self.notice)
        for flag in ("--enable-shared", "--disable-static", "--disable-gpl", "--disable-nonfree",
                     "--enable-version3", "--enable-libopenh264", "--enable-zlib", "--enable-lzma",
                     "--disable-filter=perlin,codecview"):
            self.assertIn(flag, self.flags)
        # 9.1 reports LGPL even when these filters pull GPL code into libavfilter.
        self.assertNotRegex(ffmpeg("-filters"), r"(?m)^\s*\S+\s+(?:perlin|codecview)\s")

    def test_shared_libraries(self):
        audit = Path(__file__).with_name("sdk_elf.py")
        elf = json.loads(subprocess.check_output([sys.executable, "-I", "-B", audit, prefix]))["elf"]
        self.assertEqual(elf, self.receipt["elf"])
        libs = {}
        for path, tags in elf.items():
            if path in ("bin/ffmpeg", "bin/ffprobe"):
                continue
            name = Path(path).name.partition(".so")[0]
            self.assertIn(name, self.notice)
            self.assertNotIn(name, libs)
            libs[name] = tags["soname"][0]
        self.assertEqual(set(libs), {"lib" + name for name in FFMPEG | RUNTIMES})
        self.assertFalse(list(prefix.rglob("*.a")))
        for name in FFMPEG:
            soname = libs["lib" + name]
            for binary in ("bin/ffmpeg", "bin/ffprobe"):
                self.assertIn(soname, elf[binary]["needed"])
            library = ctypes.CDLL(str(prefix / "lib" / soname))
            license_fn = getattr(library, f"{name}_license")
            config_fn = getattr(library, f"{name}_configuration")
            license_fn.restype = config_fn.restype = ctypes.c_char_p
            self.assertEqual(license_fn().decode(), "LGPL version 3 or later", name)
            self.assertEqual(shlex.split(config_fn().decode()), self.flags, name)
        codec = next(tags for path, tags in elf.items() if path.startswith("lib/libavcodec.so."))
        for name in RUNTIMES:
            self.assertIn(libs["lib" + name], codec["needed"])

    def test_notices(self):
        self.assertEqual(self.receipt["linkage"], "dynamic-lgpl")
        self.assertEqual(self.receipt["license"], "LGPL-3.0-or-later AND BSD-2-Clause AND Zlib AND 0BSD")
        self.assertIn(self.receipt["license"], self.notice)
        self.assertIn("LGPLv3 incorporates the terms", self.notice)
        self.assertIn("Independent JPEG Group", self.notice)
        self.assertIn("separately distributed binary does not cover this build", self.notice)
        third_party = self.licenses / "ffmpeg/THIRD_PARTY.txt"
        self.assertIn("libavcodec/jfdctfst.c", third_party.read_text(encoding="utf-8"))
        expected = {dest for files in TEXTS.values() for dest in files.values()}
        expected.update({"ffmpeg/NOTICE", "ffmpeg/THIRD_PARTY.txt"})
        actual = {p.relative_to(self.licenses).as_posix() for p in self.licenses.rglob("*") if p.is_file()}
        self.assertEqual(actual, expected)
        hashes = {f["path"]: f["sha256"] for f in self.receipt["files"] if f["kind"] == "file"}
        for path in [prefix / "LICENSE.txt", *(self.licenses / dest for dest in expected)]:
            rel = path.relative_to(prefix).as_posix()
            self.assertEqual(hashes[rel], hashlib.sha256(path.read_bytes()).hexdigest(), rel)
        lgpl = self.licenses / "ffmpeg/COPYING.LGPLv3"
        self.assertEqual((prefix / "LICENSE.txt").read_bytes(), lgpl.read_bytes())
        cache = Path(os.environ.get("BROADSWORD_SDK_CACHE", Path.home() / ".cache/bs-sdk-src"))
        self.assertCountEqual([s["name"] for s in self.receipt["sources"]], TEXTS)
        for source in self.receipt["sources"]:
            name = source["name"]
            self.assertIn("{name}\n{url}\nSHA-256 {sha256}\n".format(**source), self.notice)
            with (cache / name).open("rb") as archive:
                self.assertEqual(hashlib.file_digest(archive, "sha256").hexdigest(), source["sha256"])
            with tarfile.open(cache / name) as archive:
                for member, dest in TEXTS[name].items():
                    data = archive.extractfile(member).read()
                    self.assertEqual((self.licenses / dest).read_bytes(), data, dest)
                    if not dest.startswith("ffmpeg/"):
                        self.assertIn(data.decode(), self.notice)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    os.environ.pop("LD_LIBRARY_PATH", None)
    os.environ.pop("LD_PRELOAD", None)
    prefix = Path(sys.argv.pop(1)).resolve()
    unittest.main()
