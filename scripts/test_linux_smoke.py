"""Unit and integration tests for scripts/linux_smoke.py (report-only Linux E2E smoke runner).

Run:
  python3 -I -B -m unittest discover -s scripts -p "test_linux_smoke.py"
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("linux_smoke", ROOT / "scripts" / "linux_smoke.py")
ls = importlib.util.module_from_spec(_SPEC)
sys.modules["linux_smoke"] = ls
_SPEC.loader.exec_module(ls)

TEST_MANIFEST = """
schema_version = 1

[[packages]]
id = "ffmpeg-lgpl"
version = "9.1"
rel_dir = "shared/native/ffmpeg-lgpl-9.1"

[packages.targets.linux-x86_64]
kind = "source-build"
version = "9.1"
license_files = ["LICENSE.txt"]
required_paths = [
    "bin/ffmpeg",
    "bin/ffprobe",
    "lib/libavcodec.so.63",
    "lib/libavformat.so.63",
    "lib/libavutil.so.61",
]
health_checks = [
    ["bin/ffmpeg", "-version"],
    ["bin/ffprobe", "-version"],
]

[[packages]]
id = "opencolorio"
version = "2.6.0"
rel_dir = "shared/native/opencolorio-2.6.0"

[packages.targets.linux-x86_64]
kind = "source-build"
version = "2.6.0"
license_files = ["LICENSE.txt"]
required_paths = [
    "lib/libOpenColorIO.so.2.6",
    "bin/ociocheck",
]

[[packages]]
id = "occt"
version = "8.0.2"
rel_dir = "shared/native/occt-8.0.2"

[packages.targets.linux-x86_64]
kind = "source-build"
version = "8.0.2"
license_files = ["LICENSE.txt"]
required_paths = [
    "lib/libTKernel.so.8.0",
    "lib/libTKDESTEP.so.8.0",
    "share/opencascade/resources/XSTEPResource/STEP",
]

[[packages]]
id = "openusd-native"
version = "26.08"
rel_dir = "shared/native/openusd-26.08"

[packages.targets.linux-x86_64]
kind = "source-build"
version = "26.08"
license_files = ["LICENSE.txt"]
required_paths = [
    "lib/libusd_usd.so",
    "lib/usd/plugInfo.json",
]
"""


def _write_exec(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def _compile_so(c_source: str, out_path: Path) -> Path:
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        raise RuntimeError("C compiler (cc/gcc/clang) required for real .so dlopen tests")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bs-so-build-") as tmp:
        src = Path(tmp) / "stub.c"
        src.write_text(c_source, encoding="utf-8")
        proc = subprocess.run(
            [cc, "-shared", "-fPIC", "-O1", str(src), "-o", str(out_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"failed to compile {out_path.name}: {proc.stderr}")
    return out_path


def _run_main(argv: list[str], *, env: dict[str, str] | None = None) -> tuple[int, str, str]:
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        rc = ls.main(argv, env=env)
    return rc, out_buf.getvalue(), err_buf.getvalue()


def _make_fake_studio(bin_dir: Path, *, fail_mode: str | None = None, core_copies: int = 0, sculpt_refits: int = 1) -> Path:
    mode_map = {sid: expected for sid, _, expected, _ in ls.STUDIO_MODES}
    code = f"""#!{sys.executable}
import sys
MODE_MAP = {mode_map!r}
FAIL_MODE = {fail_mode!r}
CORE_COPIES = {core_copies!r}
SCULPT_REFITS = {sculpt_refits!r}
args = sys.argv[1:]
if len(args) == 2 and args[0] == "--smoke-frames":
    n = int(args[1])
    studios = min(n, 9)
    print(
        f'broadsword_studio: ok frames={{n}} studios={{studios}} distinct_hashes={{n}} '
        f'core_copies={{CORE_COPIES}} adaptive_tris=32768 far_voxels=4 sculpt_refits={{SCULPT_REFITS}} '
        f'gpu=true window=headless presenter_mode=headless-cpu adapter="headless-cpu" '
        f'ui_composite_ms=10.500 frame_p50_ms=25.000 frame_p95_ms=30.000 frame_p99_ms=32.000'
    )
    sys.exit(0)
if len(args) == 2 and args[0] == "--script":
    lines = [l.strip() for l in open(args[1], encoding="utf-8") if l.strip()]
    queries = []
    mode = ""
    assets = 0
    for line in lines:
        parts = line.split()
        if parts[0] == "run_studio":
            sid = parts[1]
            if sid == FAIL_MODE:
                print(f"broadsword_studio: script failed: simulated failure in {{sid}}", file=sys.stderr)
                sys.exit(1)
            mode = MODE_MAP[sid]
            assets += 1
        elif parts[0] == "query":
            if parts[1] == "mode":
                queries.append(f"mode={{mode}}")
            elif parts[1] == "asset_count":
                queries.append(f"asset_count={{assets}}")
            elif parts[1] == "core_copies":
                queries.append(f"core_copies={{CORE_COPIES}}")
    print(f"broadsword_studio: script_ok cmds={{len(lines)}} core_copies={{CORE_COPIES}} queries=[{{','.join(queries)}}]")
    sys.exit(0)
print("unexpected args", args, file=sys.stderr)
sys.exit(1)
"""
    return _write_exec(bin_dir / "broadsword-studio", code)


def _make_fake_game(bin_dir: Path, *, ok: bool = True, adaptive_tris: int = 4096) -> Path:
    code = f"""#!{sys.executable}
import sys
args = sys.argv[1:]
if len(args) == 2 and args[0] == "--smoke-frames":
    if not {ok!r}:
        print("broadsword_game: error: simulated game failure", file=sys.stderr)
        sys.exit(1)
    n = int(args[1])
    print(
        f"broadsword_game: ok frames={{n}} score=1/3 dist_moved=4.50 "
        f"adaptive_tris={adaptive_tris} drones_moved=2 window=headless"
    )
    sys.exit(0)
print("bad args", args, file=sys.stderr)
sys.exit(1)
"""
    return _write_exec(bin_dir / "broadsword-game", code)


def _make_fake_habit(bin_dir: Path, *, fail_closed: bool = True, set_exec_bit: bool = True) -> Path:
    code = f"""#!{sys.executable}
import os, pathlib, shutil, stat, sys
args = sys.argv[1:]
if len(args) == 2 and args[0] == "--verify":
    d = pathlib.Path(args[1])
    if not (d / "level.habit").is_file():
        if {fail_closed!r}:
            print('Error: "level.habit: No such file or directory (os error 2)"', file=sys.stderr)
            sys.exit(1)
        print("verified empty (broken)")
        sys.exit(0)
    print("score=2/2 pickups=[10, 20]")
    sys.exit(0)
if len(args) == 3 and args[0] == "pack":
    src, dst = pathlib.Path(args[1]), pathlib.Path(args[2])
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / "level.habit", dst / "level.habit")
    target_exe = dst / "habit-player"
    shutil.copy2(sys.argv[0], target_exe)
    if {set_exec_bit!r}:
        target_exe.chmod(0o755)
    else:
        target_exe.chmod(0o644)
    print("score=2/2 pickups=[10, 20]")
    sys.exit(0)
if len(args) == 2 and args[0] == "--replay":
    out = pathlib.Path(args[1])
    out.mkdir(parents=True, exist_ok=True)
    (out / "first.bgra").write_bytes(b"1234")
    (out / "final.bgra").write_bytes(b"5678")
    (out / "mix.s16le").write_bytes(b"0000")
    print("replay ok")
    sys.exit(0)
print("usage error", file=sys.stderr)
sys.exit(1)
"""
    return _write_exec(bin_dir / "habit-player", code)


def _make_fake_package_habit(bin_dir: Path) -> Path:
    code = f"""#!{sys.executable}
import pathlib, sys
dst = pathlib.Path(sys.argv[1])
dst.mkdir(parents=True, exist_ok=True)
(dst / "level.habit").write_text("HABIT 1\\n", encoding="utf-8")
"""
    return _write_exec(bin_dir / "examples" / "package_habit", code)


class ParserAndSchemaTests(unittest.TestCase):
    def test_parse_studio_smoke_output_valid_and_quoted_adapter(self):
        line = (
            'broadsword_studio: ok frames=9 studios=9 distinct_hashes=9 core_copies=0 '
            'adaptive_tris=32768 far_voxels=4 sculpt_refits=1 gpu=true window=wayland '
            'presenter_mode=wgpu-surface adapter="NVIDIA GeForce RTX 4090" '
            'ui_composite_ms=12.500 frame_p50_ms=8.100 frame_p95_ms=11.200 frame_p99_ms=13.400\n'
        )
        parsed, err = ls.parse_studio_smoke_output(line)
        self.assertEqual(err, "")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["frames"], 9)
        self.assertEqual(parsed["studios"], 9)
        self.assertEqual(parsed["adapter"], "NVIDIA GeForce RTX 4090")
        self.assertTrue(parsed["gpu"])
        self.assertAlmostEqual(parsed["frame_p99_ms"], 13.4)

    def test_parse_studio_smoke_output_fails_closed(self):
        parsed, err = ls.parse_studio_smoke_output("broadsword_studio: failed: boom\n")
        self.assertIsNone(parsed)
        self.assertIn("missing", err)

        parsed2, err2 = ls.parse_studio_smoke_output("broadsword_studio: ok frames=9 studios=9\n")
        self.assertIsNone(parsed2)
        self.assertIn("missing field", err2)

    def test_parse_studio_script_output_valid_and_malformed(self):
        out = "broadsword_studio: script_ok cmds=4 core_copies=0 queries=[mode=cad,asset_count=4,core_copies=0]\n"
        parsed, err = ls.parse_studio_script_output(out)
        self.assertEqual(err, "")
        self.assertEqual(parsed["cmds"], 4)
        self.assertEqual(parsed["queries"], [("mode", "cad"), ("asset_count", "4"), ("core_copies", "0")])

        bad, bad_err = ls.parse_studio_script_output("broadsword_studio: script_ok cmds=1 core_copies=0 queries=[broken]\n")
        self.assertIsNone(bad)
        self.assertIn("malformed", bad_err)

    def test_parse_game_smoke_output_valid_and_malformed(self):
        out = "broadsword_game: ok frames=8 score=2/3 dist_moved=5.12 adaptive_tris=16384 drones_moved=3 window=headless\n"
        parsed, err = ls.parse_game_smoke_output(out)
        self.assertEqual(err, "")
        self.assertEqual(parsed["frames"], 8)
        self.assertEqual(parsed["adaptive_tris"], 16384)
        self.assertEqual(parsed["window"], "headless")

        bad, bad_err = ls.parse_game_smoke_output("broadsword_game: error: boom\n")
        self.assertIsNone(bad)
        self.assertIn("missing", bad_err)

    def test_load_real_manifest_covers_required_linux_sdks(self):
        specs = ls.load_linux_manifest(ROOT / "native" / "manifest.toml")
        for pkg_id in ("ffmpeg-lgpl", "opencolorio", "occt", "openusd-native"):
            self.assertIn(pkg_id, specs)
            self.assertTrue(specs[pkg_id].required_paths)
            self.assertTrue(specs[pkg_id].license_files)

    def test_resolve_selected_probes_and_rejects_unknown(self):
        all_ids = ls.resolve_selected_probes([])
        self.assertEqual(all_ids, set(ls.ALL_PROBE_IDS))
        self.assertEqual(len(ls.STUDIO_MODES), 9)
        studio_only = ls.resolve_selected_probes(["studio"])
        self.assertEqual(len(studio_only), 10)
        self.assertIn("studio.smoke_session", studio_only)
        for sid, _, _, _ in ls.STUDIO_MODES:
            self.assertIn(f"studio.{sid}", studio_only)
        with self.assertRaises(ls.SmokeConfigError):
            ls.resolve_selected_probes(["nonexistent.probe"])

    def test_report_format_human_and_json_schema(self):
        probes = [
            ls.ProbeResult("studio.dcc", "studio", "pass", 120, "node=4.3 mode=model asset_count=3 core_copies=0"),
            ls.ProbeResult("native.sdl3", "native", "fail", 5, "libSDL3.so.0 not found"),
        ]
        report = ls.build_report(probes, {"root": "/tmp/r", "native_root": "/tmp/n", "sdk_root": "/tmp/s"})
        self.assertEqual(report["schema_version"], 1)
        self.assertTrue(report["report_only"])
        self.assertFalse(report["summary"]["ok"])
        self.assertEqual(report["summary"]["passed"], 1)
        self.assertEqual(report["summary"]["failed"], 1)
        self.assertEqual(report["summary"]["by_category"]["studio"]["passed"], 1)
        self.assertEqual(report["summary"]["by_category"]["native"]["failed"], 1)
        human = ls.format_human_report(report)
        self.assertIn("PASS  studio.dcc", human)
        self.assertIn("FAIL  native.sdl3", human)
        self.assertIn("1 passed, 1 failed, 0 skipped (2 total; report-only)", human)

    def test_sdl3_confinement_rejects_dynamic_api_and_missing_sdk(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty_native = Path(tmp) / "native"
            empty_sdk = Path(tmp) / "sdk"
            empty_native.mkdir()
            empty_sdk.mkdir()
            lib, _, err = ls.resolve_sdl3_library(empty_native, empty_sdk, env={"SDL3_DYNAMIC_API": "/tmp/evil.so"})
            self.assertIsNone(lib)
            self.assertIn("SDL3_DYNAMIC_API", err)

            lib2, _, err2 = ls.resolve_sdl3_library(empty_native, empty_sdk, env={})
            self.assertIsNone(lib2)
            self.assertIn("not found", err2)
            self.assertIn("forbidden", err2)

    def test_non_linux_host_refused_with_exit_2(self):
        with mock.patch.object(ls.sys, "platform", "win32"):
            rc, _out, err = _run_main([])
        self.assertEqual(rc, 2)
        self.assertIn("requires Linux", err)


@unittest.skipUnless(sys.platform == "linux", "Linux-only ELF/dlopen smoke integration tests")
class LinuxIntegrationAndNegativeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="bs-test-linux-smoke-")
        self.base = Path(self._tmp.name)
        self.root = self.base / "repo"
        self.root.mkdir()
        (self.root / "native").mkdir()
        self.manifest = self.root / "native" / "manifest.toml"
        self.manifest.write_text(TEST_MANIFEST, encoding="utf-8")
        self.native_root = self.root / "shared" / "native"
        self.native_root.mkdir(parents=True)
        self.sdk_root = self.base / "sdk"
        self.sdk_root.mkdir()
        self.bin_dir = self.base / "bin"
        self.bin_dir.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _populate_native_sdks(
        self,
        *,
        with_bridges: bool = True,
        ffmpeg_gpl: bool = False,
        ocio_bridge_ver: str = "2.6.0",
        sdl_version: int = 3_004_022,
        sdl_audio_live_ok: bool = True,
    ) -> None:
        # 1. FFmpeg
        ff = self.native_root / "ffmpeg-lgpl-9.1"
        (ff / "LICENSE.txt").parent.mkdir(parents=True, exist_ok=True)
        (ff / "LICENSE.txt").write_text("LGPL-3.0\n", encoding="utf-8")
        cfg = "--enable-gpl" if ffmpeg_gpl else "--disable-gpl --enable-shared"
        for tool in ("ffmpeg", "ffprobe"):
            _write_exec(
                ff / "bin" / tool,
                f"#!/bin/sh\necho '{tool} version 9.1 test'\necho 'configuration: {cfg}'\n",
            )
        _compile_so(
            "unsigned avutil_version(void) { return (61u<<16)|(19u<<8)|100u; }\n"
            "unsigned avcodec_version(void) { return (63u<<16)|(24u<<8)|100u; }\n"
            "unsigned avformat_version(void) { return (63u<<16)|(16u<<8)|100u; }\n",
            ff / "lib" / "libavutil.so.61",
        )
        shutil.copy2(ff / "lib" / "libavutil.so.61", ff / "lib" / "libavcodec.so.63")
        shutil.copy2(ff / "lib" / "libavutil.so.61", ff / "lib" / "libavformat.so.63")

        # 2. OCIO + optional bridge
        ocio = self.native_root / "opencolorio-2.6.0"
        (ocio / "LICENSE.txt").parent.mkdir(parents=True, exist_ok=True)
        (ocio / "LICENSE.txt").write_text("BSD-3-Clause\n", encoding="utf-8")
        _write_exec(ocio / "bin" / "ociocheck", "#!/bin/sh\necho 'Tests complete.'\nexit 0\n")
        _compile_so("int ocio_dummy_sym(void) { return 26; }\n", ocio / "lib" / "libOpenColorIO.so.2.6")
        if with_bridges:
            _compile_so(
                f'const char* bsw_ocio_version(void) {{ return "{ocio_bridge_ver}"; }}\n',
                self.native_root / "bridges" / "opencolorio" / "libocio_c_bridge.so",
            )

        # 3. OCCT + optional bridge
        occt = self.native_root / "occt-8.0.2"
        (occt / "LICENSE.txt").parent.mkdir(parents=True, exist_ok=True)
        (occt / "LICENSE.txt").write_text("LGPL-2.1\n", encoding="utf-8")
        step_res = occt / "share" / "opencascade" / "resources" / "XSTEPResource" / "STEP"
        step_res.parent.mkdir(parents=True, exist_ok=True)
        step_res.write_text("STEP_RESOURCE\n", encoding="utf-8")
        _compile_so("int occt_dummy_sym(void) { return 8; }\n", occt / "lib" / "libTKernel.so.8.0")
        shutil.copy2(occt / "lib" / "libTKernel.so.8.0", occt / "lib" / "libTKDESTEP.so.8.0")
        if with_bridges:
            _compile_so(
                '#include <stdint.h>\n'
                'const char* bsw_occt_version(int32_t* ma, int32_t* mi, int32_t* mt) {\n'
                '  if (ma) *ma = 8; if (mi) *mi = 0; if (mt) *mt = 2;\n'
                '  return "8.0.2";\n'
                '}\n',
                self.native_root / "bridges" / "occt" / "libbroadsword_occt.so",
            )

        # 4. OpenUSD + optional bridge
        usd = self.native_root / "openusd-26.08"
        (usd / "LICENSE.txt").parent.mkdir(parents=True, exist_ok=True)
        (usd / "LICENSE.txt").write_text("TOST-1.0\n", encoding="utf-8")
        plug = usd / "lib" / "usd" / "plugInfo.json"
        plug.parent.mkdir(parents=True, exist_ok=True)
        plug.write_text('{"Includes": []}\n', encoding="utf-8")
        _compile_so("int usd_dummy_sym(void) { return 2608; }\n", usd / "lib" / "libusd_usd.so")
        if with_bridges:
            _compile_so(
                "#include <stdint.h>\nuint32_t bsw_usd_abi_version(void) { return 1u; }\n",
                self.native_root / "bridges" / "openusd" / "libbsw_usd_bridge.so",
            )

        # 5. SDL3 (includes audio subsystem entrypoints for audio-device probe)
        sdl_lib = self.sdk_root / "sdl3-3.4.22-linux-x86_64" / "lib" / "libSDL3.so.0"
        live_c = "1" if sdl_audio_live_ok else "0"
        _compile_so(
            "#include <stdbool.h>\n"
            "#include <stdint.h>\n"
            "#include <stdlib.h>\n"
            "#include <string.h>\n"
            "static const char* g_drv = NULL;\n"
            f"int SDL_GetVersion(void) {{ return {sdl_version}; }}\n"
            "bool SDL_InitSubSystem(uint32_t flags) {\n"
            "  if ((flags & 0x10u) == 0u) return true;\n"
            "  const char* req = getenv(\"SDL_AUDIODRIVER\");\n"
            "  if (req && strcmp(req, \"dummy\") == 0) { g_drv = \"dummy\"; return true; }\n"
            f"  if ({live_c}) {{ g_drv = \"pipewire\"; return true; }}\n"
            "  g_drv = NULL; return false;\n"
            "}\n"
            "void SDL_QuitSubSystem(uint32_t flags) { (void)flags; g_drv = NULL; }\n"
            "const char* SDL_GetCurrentAudioDriver(void) { return g_drv; }\n"
            "const char* SDL_GetError(void) { return \"no live audio daemon\"; }\n",
            sdl_lib,
        )

    def test_studio_all_9_modes_and_smoke_pass(self):
        _make_fake_studio(self.bin_dir)
        rc, out, err = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--native-root", str(self.native_root),
            "--sdk-root", str(self.sdk_root),
            "--only", "studio",
            "--json",
        ], env={})
        self.assertEqual(rc, 0, err)
        data = json.loads(out)
        self.assertTrue(data["summary"]["ok"])
        self.assertEqual(data["summary"]["total"], 10)
        self.assertEqual(data["summary"]["passed"], 10)
        ids = [p["id"] for p in data["probes"]]
        self.assertEqual(ids[0], "studio.smoke_session")
        for sid, _, _, _ in ls.STUDIO_MODES:
            self.assertIn(f"studio.{sid}", ids)

    def test_studio_batched_failure_isolates_failing_mode(self):
        _make_fake_studio(self.bin_dir, fail_mode="cad")
        rc, out, _err = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--native-root", str(self.native_root),
            "--sdk-root", str(self.sdk_root),
            "--only", "studio",
            "--json",
        ], env={})
        self.assertEqual(rc, 1)
        data = json.loads(out)
        by_id = {p["id"]: p for p in data["probes"]}
        self.assertEqual(by_id["studio.cad"]["status"], "fail")
        self.assertIn("simulated failure in cad", by_id["studio.cad"]["detail"])
        for sid, _, _, _ in ls.STUDIO_MODES:
            if sid != "cad":
                self.assertEqual(by_id[f"studio.{sid}"]["status"], "pass")

    def test_studio_missing_binary_and_bad_invariants_fail_closed(self):
        # Missing binary -> all 10 studio probes fail closed.
        rc, out, _err = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--native-root", str(self.native_root),
            "--sdk-root", str(self.sdk_root),
            "--only", "studio",
            "--json",
        ], env={})
        self.assertEqual(rc, 1)
        data = json.loads(out)
        self.assertEqual(data["summary"]["failed"], 10)
        self.assertTrue(all("missing broadsword-studio" in p["detail"] for p in data["probes"]))

        # Non-zero core_copies / zero sculpt_refits -> fail closed.
        _make_fake_studio(self.bin_dir, core_copies=2, sculpt_refits=0)
        rc2, out2, _err2 = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--only", "studio.smoke_session",
            "--json",
        ], env={})
        self.assertEqual(rc2, 1)
        p = json.loads(out2)["probes"][0]
        self.assertEqual(p["status"], "fail")
        self.assertIn("core_copies=2", p["detail"])
        self.assertIn("sculpt_refits=0", p["detail"])

    def test_broadsword_game_pass_and_negative_controls(self):
        # Missing binary fails closed.
        rc0, out0, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--only", "binary.broadsword_game",
            "--json",
        ], env={})
        self.assertEqual(rc0, 1)
        self.assertIn("missing broadsword-game", json.loads(out0)["probes"][0]["detail"])

        # Valid binary passes.
        _make_fake_game(self.bin_dir, ok=True)
        rc1, out1, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--only", "binary.broadsword_game",
            "--json",
        ], env={})
        self.assertEqual(rc1, 0)
        self.assertEqual(json.loads(out1)["probes"][0]["status"], "pass")

        # Zero adaptive triangles fails closed.
        _make_fake_game(self.bin_dir, ok=True, adaptive_tris=0)
        rc2, out2, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--only", "binary.broadsword_game",
            "--json",
        ], env={})
        self.assertEqual(rc2, 1)
        self.assertIn("adaptive_tris=0", json.loads(out2)["probes"][0]["detail"])

    def test_habit_player_fail_closed_and_pack_verify_replay(self):
        # Missing binary fails closed.
        rc0, _, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--only", "binary.habit_player",
        ], env={})
        self.assertEqual(rc0, 1)

        # Broken habit-player that fails to reject empty --verify dir -> fails closed.
        _make_fake_habit(self.bin_dir, fail_closed=False)
        rc1, out1, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--only", "binary.habit_player",
            "--json",
        ], env={})
        self.assertEqual(rc1, 1)
        self.assertIn("did not fail closed", json.loads(out1)["probes"][0]["detail"])

        # Full pack + verify + replay with missing exec bit fails closed.
        _make_fake_habit(self.bin_dir, fail_closed=True, set_exec_bit=False)
        _make_fake_package_habit(self.bin_dir)
        rc2, out2, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--only", "binary.habit_player",
            "--json",
        ], env={})
        self.assertEqual(rc2, 1)
        self.assertIn("executable permission", json.loads(out2)["probes"][0]["detail"])

        # Full pack + exec-bit + verify + replay passes.
        _make_fake_habit(self.bin_dir, fail_closed=True, set_exec_bit=True)
        rc3, out3, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--only", "binary.habit_player",
            "--json",
        ], env={})
        self.assertEqual(rc3, 0)
        p3 = json.loads(out3)["probes"][0]
        self.assertEqual(p3["status"], "pass")
        self.assertEqual(p3["metrics"]["mode"], "pack_verify_replay")

    def test_native_sdks_and_bridges_all_pass_and_write_report_out(self):
        self._populate_native_sdks(with_bridges=True)
        _write_exec(
            self.bin_dir / "examples" / "devicecheck",
            "#!/bin/sh\necho 'synthetic: PASS offline transport only'\nexit 0\n",
        )
        _write_exec(
            self.bin_dir / "examples" / "playback",
            "#!/bin/sh\necho 'frames_written: 24000'\necho 'ContinuityReport { faults: [] }'\nexit 0\n",
        )
        report_file = self.base / "out" / "smoke.json"
        rc, out, err = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--native-root", str(self.native_root),
            "--sdk-root", str(self.sdk_root),
            "--only", "native",
            "--json",
            "--report-out", str(report_file),
        ], env={})
        self.assertEqual(rc, 0, f"stderr={err}\nstdout={out}")
        data = json.loads(out)
        self.assertTrue(data["summary"]["ok"])
        self.assertEqual(data["summary"]["total"], 9)
        self.assertEqual(data["summary"]["passed"], 9)
        self.assertTrue(report_file.is_file())
        self.assertEqual(json.loads(report_file.read_text(encoding="utf-8")), data)

    def test_native_missing_sdks_and_bridges_fail_closed(self):
        # Empty native_root and sdk_root -> all 9 native probes fail closed.
        rc, out, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--native-root", str(self.native_root),
            "--sdk-root", str(self.sdk_root),
            "--only", "native",
            "--json",
        ], env={})
        self.assertEqual(rc, 1)
        data = json.loads(out)
        self.assertEqual(data["summary"]["total"], 9)
        self.assertEqual(data["summary"]["failed"], 9)

        # Populated SDKs WITHOUT bridges -> SDKs pass, all 3 bridges fail closed.
        self._populate_native_sdks(with_bridges=False)
        rc2, out2, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--native-root", str(self.native_root),
            "--sdk-root", str(self.sdk_root),
            "--only", "native",
            "--json",
        ], env={})
        self.assertEqual(rc2, 1)
        by_id = {p["id"]: p for p in json.loads(out2)["probes"]}
        for ok_id in ("native.ffmpeg", "native.ocio", "native.occt", "native.openusd", "native.sdl3", "native.audio_device"):
            self.assertEqual(by_id[ok_id]["status"], "pass", by_id[ok_id])
        for bad_id in ("native.ocio_bridge", "native.occt_bridge", "native.openusd_bridge"):
            self.assertEqual(by_id[bad_id]["status"], "fail", by_id[bad_id])

    def test_native_gpl_ffmpeg_corrupt_so_wrong_versions_and_escaping_symlink_fail_closed(self):
        self._populate_native_sdks(with_bridges=True, ffmpeg_gpl=True, ocio_bridge_ver="2.5.1", sdl_version=3_001_000)
        # Corrupt libusd_usd.so with non-ELF garbage to verify isolated dlopen catches it without crashing.
        (self.native_root / "openusd-26.08" / "lib" / "libusd_usd.so").write_bytes(b"not-an-elf-binary")
        # Replace OCCT required file with an escaping symlink outside the SDK root.
        outside = self.base / "outside.txt"
        outside.write_text("escape\n", encoding="utf-8")
        step_file = self.native_root / "occt-8.0.2" / "share" / "opencascade" / "resources" / "XSTEPResource" / "STEP"
        step_file.unlink()
        step_file.symlink_to(outside)

        rc, out, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--native-root", str(self.native_root),
            "--sdk-root", str(self.sdk_root),
            "--only", "native",
            "--json",
        ], env={})
        self.assertEqual(rc, 1)
        by_id = {p["id"]: p for p in json.loads(out)["probes"]}
        self.assertEqual(by_id["native.ffmpeg"]["status"], "fail")
        self.assertIn("--enable-gpl", by_id["native.ffmpeg"]["detail"])
        self.assertEqual(by_id["native.ocio_bridge"]["status"], "fail")
        self.assertIn("2.5.1", by_id["native.ocio_bridge"]["detail"])
        self.assertEqual(by_id["native.occt"]["status"], "fail")
        self.assertIn("outside root", by_id["native.occt"]["detail"])
        self.assertEqual(by_id["native.openusd"]["status"], "fail")
        self.assertEqual(by_id["native.sdl3"]["status"], "fail")
        self.assertIn("< minimum 3.2.0", by_id["native.sdl3"]["detail"])
        self.assertEqual(by_id["native.audio_device"]["status"], "fail")

    def test_audio_device_dummy_fallback_and_example_failure_closes(self):
        self._populate_native_sdks(with_bridges=False, sdl_audio_live_ok=False)
        rc, out, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--native-root", str(self.native_root),
            "--sdk-root", str(self.sdk_root),
            "--only", "native.audio_device",
            "--json",
        ], env={})
        self.assertEqual(rc, 0)
        probe = json.loads(out)["probes"][0]
        self.assertEqual(probe["status"], "pass")
        self.assertTrue(probe["metrics"]["dummy_fallback"])
        self.assertEqual(probe["metrics"]["driver"], "dummy")

        # Broken devicecheck example must fail closed.
        _write_exec(self.bin_dir / "examples" / "devicecheck", "#!/bin/sh\necho 'synthetic: FAIL'\nexit 1\n")
        rc2, out2, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--native-root", str(self.native_root),
            "--sdk-root", str(self.sdk_root),
            "--only", "native.audio_device",
            "--json",
        ], env={})
        self.assertEqual(rc2, 1)
        self.assertIn("devicecheck", json.loads(out2)["probes"][0]["detail"])

    def test_explicit_bin_overrides_fail_closed_without_fallback(self):
        _make_fake_studio(self.bin_dir)
        _make_fake_game(self.bin_dir)
        _make_fake_habit(self.bin_dir)
        missing = self.base / "does-not-exist"
        rc, out, _ = _run_main([
            "--root", str(self.root),
            "--bin-dir", str(self.bin_dir),
            "--studio-bin", str(missing),
            "--game-bin", str(missing),
            "--habit-bin", str(missing),
            "--only", "studio.smoke_session",
            "--only", "binary",
            "--json",
        ], env={})
        self.assertEqual(rc, 1)
        data = json.loads(out)
        self.assertEqual(data["summary"]["total"], 3)
        self.assertEqual(data["summary"]["failed"], 3)

    def test_cli_subprocess_entrypoint_human_and_json(self):
        _make_fake_studio(self.bin_dir)
        _make_fake_game(self.bin_dir)
        _make_fake_habit(self.bin_dir)
        _make_fake_package_habit(self.bin_dir)
        self._populate_native_sdks(with_bridges=True)
        script = str(ROOT / "scripts" / "linux_smoke.py")
        clean_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.base)}
        proc = subprocess.run(
            [
                sys.executable, "-I", "-B", script,
                "--root", str(self.root),
                "--bin-dir", str(self.bin_dir),
                "--native-root", str(self.native_root),
                "--sdk-root", str(self.sdk_root),
            ],
            env=clean_env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("Broadsword Linux E2E Smoke Report (report-only,", proc.stdout)
        self.assertIn("21 passed, 0 failed, 0 skipped (21 total; report-only)", proc.stdout)


if __name__ == "__main__":
    unittest.main()
