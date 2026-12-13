#!/usr/bin/env python3
"""Unit and integration tests for scripts/verify_swarm.py (offline, zero-skip)."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from concurrent.futures import Future
from dataclasses import replace
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPT = HERE / "verify_swarm.py"

SPEC = importlib.util.spec_from_file_location("verify_swarm", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
VS = importlib.util.module_from_spec(SPEC)
sys.modules["verify_swarm"] = VS
SPEC.loader.exec_module(VS)


def _rust_ok(passed: int = 3, ignored: int = 0, failed: int = 0) -> str:
    status = "FAILED" if failed else "ok"
    return (
        f"running {passed + ignored + failed} tests\n"
        f"test result: {status}. {passed} passed; {failed} failed; "
        f"{ignored} ignored; 0 measured; 0 filtered out; finished in 0.01s\n"
    )


class VerifySwarmTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="verify_swarm_test_")
        self.root = Path(self._tmp.name)
        (self.root / "build").mkdir(parents=True)
        (self.root / "scripts").mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_required_eight_lanes_and_dag_validation(self) -> None:
        lanes = VS.default_lanes(ROOT)
        for req in VS.REQUIRED_LANES:
            self.assertIn(req, lanes)
        dag_argvs = [" ".join(cmd.argv) for cmd in lanes["dag-license"].commands]
        self.assertTrue(any("scripts/tech_acq.py validate" in a for a in dag_argvs), dag_argvs)
        int_argvs = [" ".join(cmd.argv) for cmd in lanes["integration"].commands]
        self.assertTrue(any("scripts/test_dinnerbell.py" in a for a in int_argvs), int_argvs)
        self.assertTrue(any("scripts/test_tech_acq.py" in a for a in int_argvs), int_argvs)
        order = VS.validate_lane_graph(lanes, lanes.keys())
        self.assertEqual(len(order), len(lanes))
        pos = {name: idx for idx, name in enumerate(order)}
        for name, spec in lanes.items():
            for dep in spec.depends_on:
                self.assertLess(pos[dep], pos[name], f"{dep} must precede {name}")

        # Unknown lane rejected
        with self.assertRaises(ValueError):
            VS.validate_lane_graph(lanes, ["does-not-exist"])

        # Missing dependency rejected when excluded
        with self.assertRaises(ValueError):
            VS.validate_lane_graph(lanes, ["unit"])

        # Cycle rejected
        cyclic = {
            "a": VS.LaneSpec("a", ("b",), (VS.CommandSpec(("true",), expect_tests=False),)),
            "b": VS.LaneSpec("b", ("a",), (VS.CommandSpec(("true",), expect_tests=False),)),
        }
        with self.assertRaises(ValueError):
            VS.validate_lane_graph(cyclic, ["a", "b"])

    def test_license_gate_and_native_targets_are_scheduled(self) -> None:
        lanes = VS.default_lanes(ROOT)
        dag = lanes["dag-license"]
        self.assertTrue(any("scripts/check_licenses.py" in cmd.argv for cmd in dag.commands))
        native = lanes["native-zero-skip"]
        self.assertTrue(native.uses_cargo)
        self.assertEqual(native.commands[0].argv[-3:], ("scripts/native_deps.py", "status", "--strict"))
        targets = [cmd for cmd in native.commands if "--test" in cmd.argv]
        self.assertEqual(len(targets), 11)
        self.assertEqual(sum(cmd.native_min_passed for cmd in targets), 54)
        for cmd in targets:
            self.assertTrue(cmd.expect_tests)
            self.assertIn("--offline", cmd.argv)
            self.assertIn("--locked", cmd.argv)
        minima = {
            (c.argv[c.argv.index("-p") + 1], c.argv[c.argv.index("--test") + 1]): c.native_min_passed
            for c in targets
        }
        self.assertEqual(minima, {
            ("mediaio", "ffmpeg_native"): 5,
            ("audio-dsp", "plugin"): 8,
            ("debugger-profiler", "lldb_dap_e2e"): 6,
            ("debugger-profiler", "rust_debug"): 6,
            ("desktop-studio", "debug_panel"): 3,
            ("color", "ocio_native"): 6,
            ("brep-kernel", "occt_native"): 4,
            ("gis-core", "proj_gdal_native"): 5,
            ("scene", "openusd_bridge"): 4,
            ("mediaio", "denoise"): 4,
            ("path-tracer", "embree_adversarial"): 3,
        })

    def test_license_violation_blocks_native_execution(self) -> None:
        # Two empty workspaces have no notices or native manifests. Exercise the
        # real checker on them without changing either checkout.
        for workspace in (self.root, self.root / "projects/forge"):
            workspace.mkdir(parents=True, exist_ok=True)
            (workspace / "Cargo.toml").write_text("[workspace]\nmembers = []\n", encoding="utf-8")
        lanes = VS.default_lanes(ROOT)
        dag = lanes["dag-license"]
        check = next(c for c in dag.commands if "scripts/check_licenses.py" in c.argv)
        check = replace(check, argv=(*check.argv, "--root", str(self.root)))
        report = VS.run_swarm(
            root=ROOT,
            lanes={dag.name: replace(dag, commands=(check,)), "native-zero-skip": lanes["native-zero-skip"]},
            executor=VS.subprocess_executor,
            max_retries=0,
        )
        failed, blocked = report["lanes"]
        self.assertFalse(report["ok"])
        self.assertEqual(failed["status"], "failed")
        self.assertIn("LICENSE VIOLATION", failed["error"])
        self.assertEqual(blocked["status"], "blocked")
        self.assertEqual(blocked["commands"], [])

    def test_native_inventory_is_required_only_for_native_runs(self) -> None:
        path = Path("projects/forge/native/integration_suites.json")
        contents = json.loads((ROOT / path).read_text(encoding="utf-8"))
        inventory = self.root / path
        inventory.parent.mkdir(parents=True)
        VS.run_swarm(root=self.root, selected_lanes=["dag-license"], dry_run=True)
        with self.assertRaisesRegex(ValueError, "inventory"):
            VS.default_lanes(self.root)
        without_plugin = [row for row in contents if row[:2] != ["audio-dsp", "plugin"]]
        for invalid in (contents[:-1], contents + contents[:1], contents + [["mediaio", "extra", 0]],
                        without_plugin + [["audio-dsp", "automation", 8]],
                        without_plugin + [["audio-dsp", "plugin", 5], ["audio-dsp", "automation", 3]]):
            inventory.write_text(json.dumps(invalid), encoding="utf-8")
            with self.subTest(last=invalid[-1]), self.assertRaises(ValueError):
                VS.default_lanes(self.root)

    def test_missing_native_target_fails_the_lane(self) -> None:
        native = VS.default_lanes(ROOT)["native-zero-skip"]
        target = next((cmd for cmd in native.commands if "ffmpeg_native" in cmd.argv), None)
        self.assertIsNotNone(target, "Swarm must execute the FFmpeg integration target")
        argv = tuple("absent_native_suite" if arg == "ffmpeg_native" else arg for arg in target.argv)
        lane = replace(native, depends_on=(), commands=(replace(target, argv=argv),))
        report = VS.run_swarm(
            root=ROOT, lanes={lane.name: lane}, executor=VS.subprocess_executor, max_retries=0,
        )
        self.assertFalse(report["ok"])
        self.assertEqual(report["lanes_failed"], 1)
        record = report["lanes"][0]["commands"][0]
        self.assertEqual(record["returncode"], 101)
        self.assertIn("absent_native_suite", record["error"])
        self.assertIn("no test target", record["error"])

    def test_native_gate_rejects_incomplete_and_ambiguous_summaries(self) -> None:
        self.assertEqual(VS.check_zero_skip(_rust_ok(6), "", native_min_passed=5), (6, 0, None))
        # A second target cannot make up a shortfall, and the general ignore
        # switch must not relax the native zero-skip requirement.
        for output in (
            "", "Ran 5 tests in 0.1s", "diagnostic: " + _rust_ok(5).splitlines()[1],
            _rust_ok(4), _rust_ok(5, ignored=1), _rust_ok(5, failed=1),
            _rust_ok(2) + _rust_ok(3), _rust_ok(5).replace("0 filtered", "1 filtered"),
            _rust_ok(8).replace("0 filtered out", "0 filtered out; 1 skipped"),
            _rust_ok(8).replace("running 8 tests", "running 12 tests"),
            _rust_ok(8) + "test result: FAILED. 8 passed; 1 failed",
            _rust_ok(8).splitlines()[1],
            "running 8 tests\n" + _rust_ok(8),
            _rust_ok(8) + "test decode ... ignored",
        ):
            with self.subTest(output=output):
                _, _, error = VS.check_zero_skip(output, "", native_min_passed=5, allow_known_ignored=True)
                self.assertIsNotNone(error)
        split = _rust_ok(1).replace("running 1 tests", "running 1 test\ntest decode ... [matroska] warning\nok")
        self.assertEqual(VS.check_zero_skip(split, "", native_min_passed=1), (1, 0, None))
        self.assertIsNotNone(VS.check_zero_skip(
            _rust_ok(8), "test result: FAILED. 8 passed", native_min_passed=8
        )[2])

    def test_dependency_ordering_and_upstream_failure_blocks_downstream(self) -> None:
        events: list[tuple[str, str, float]] = []
        ev_lock = threading.Lock()

        lanes = {
            "dag-license": VS.LaneSpec(
                "dag-license",
                (),
                (VS.CommandSpec(("step", "dag-license"), expect_tests=False),),
            ),
            "unit": VS.LaneSpec(
                "unit",
                ("dag-license",),
                (VS.CommandSpec(("step", "unit")),),
                uses_cargo=True,
            ),
            "integration": VS.LaneSpec(
                "integration",
                ("unit",),
                (VS.CommandSpec(("step", "integration")),),
                uses_cargo=True,
            ),
            "security-clients": VS.LaneSpec(
                "security-clients",
                ("dag-license",),
                (VS.CommandSpec(("step", "security-clients")),),
            ),
        }

        def fake_exec(argv, cwd, env):
            lane_name = argv[1]
            t0 = time.monotonic()
            with ev_lock:
                events.append(("start", lane_name, t0))
            time.sleep(0.03)
            t1 = time.monotonic()
            with ev_lock:
                events.append(("end", lane_name, t1))
            if lane_name == "unit":
                return VS.ExecutionResult(101, _rust_ok(passed=1, failed=1), "", 0.03, 12.5)
            return VS.ExecutionResult(0, _rust_ok(passed=4), "", 0.03, 10.0)

        report = VS.run_swarm(
            root=self.root,
            build_dir=self.root / "build",
            lanes=lanes,
            max_workers=2,
            max_cargo_workers=1,
            cargo_build_jobs=4,
            max_retries=0,
            executor=fake_exec,
        )
        self.assertFalse(report["ok"])
        by_name = {item["name"]: item for item in report["lanes"]}
        self.assertEqual(by_name["dag-license"]["status"], "passed")
        self.assertEqual(by_name["unit"]["status"], "failed")
        self.assertEqual(by_name["integration"]["status"], "blocked")
        self.assertEqual(by_name["security-clients"]["status"], "passed")
        self.assertEqual(report["lanes_blocked"], 1)

        dag_end = next(t for kind, n, t in events if kind == "end" and n == "dag-license")
        unit_start = next(t for kind, n, t in events if kind == "start" and n == "unit")
        sec_start = next(t for kind, n, t in events if kind == "start" and n == "security-clients")
        self.assertGreaterEqual(unit_start, dag_end)
        self.assertGreaterEqual(sec_start, dag_end)

    def test_bounded_dynamic_concurrency_env_and_build_dir_preserved(self) -> None:
        sentinel = self.root / "build" / "cached_dep.rlib"
        sentinel.write_bytes(b"KEEP_ME")

        state_lock = threading.Lock()
        active_total = 0
        active_cargo = 0
        max_seen_total = 0
        max_seen_cargo = 0
        saw_envs: list[tuple[str | None, str | None]] = []

        lanes = {
            "c1": VS.LaneSpec("c1", (), (VS.CommandSpec(("cargo", "c1")),), uses_cargo=True),
            "c2": VS.LaneSpec("c2", (), (VS.CommandSpec(("cargo", "c2")),), uses_cargo=True),
            "p1": VS.LaneSpec("p1", (), (VS.CommandSpec(("py", "p1")),), uses_cargo=False),
            "p2": VS.LaneSpec("p2", (), (VS.CommandSpec(("py", "p2")),), uses_cargo=False),
        }

        def fake_exec(argv, cwd, env):
            nonlocal active_total, active_cargo, max_seen_total, max_seen_cargo
            is_cargo = argv[0] == "cargo"
            with state_lock:
                active_total += 1
                if is_cargo:
                    active_cargo += 1
                max_seen_total = max(max_seen_total, active_total)
                max_seen_cargo = max(max_seen_cargo, active_cargo)
                saw_envs.append((env.get("CARGO_BUILD_JOBS"), env.get("CARGO_TARGET_DIR")))
            time.sleep(0.05)
            with state_lock:
                active_total -= 1
                if is_cargo:
                    active_cargo -= 1
            return VS.ExecutionResult(0, _rust_ok(passed=2), "", 0.05, 8.0)

        report = VS.run_swarm(
            root=self.root,
            build_dir=self.root / "build",
            lanes=lanes,
            max_workers=2,
            max_cargo_workers=1,
            cargo_build_jobs=4,
            executor=fake_exec,
        )
        self.assertTrue(report["ok"])
        self.assertLessEqual(max_seen_total, 2)
        self.assertEqual(max_seen_total, 2, "expected non-cargo lane to run alongside cargo lane")
        self.assertLessEqual(max_seen_cargo, 1)
        for jobs, tdir in saw_envs:
            self.assertEqual(jobs, "4")
            self.assertEqual(tdir, str((self.root / "build").resolve()))
        self.assertTrue(sentinel.is_file())
        self.assertEqual(sentinel.read_bytes(), b"KEEP_ME")

    def test_zero_skip_enforcement(self) -> None:
        p, s, err = VS.check_zero_skip(_rust_ok(passed=5, ignored=0), "")
        self.assertEqual((p, s, err), (5, 0, None))

        _, s, err = VS.check_zero_skip(_rust_ok(passed=5, ignored=2), "")
        self.assertEqual(s, 2)
        self.assertIn("zero-skip violation", err or "")

        _, s, err = VS.check_zero_skip(_rust_ok(passed=5, ignored=2), "", allow_known_ignored=True)
        self.assertIsNone(err)
        self.assertEqual(s, 2)

        _, s, err = VS.check_zero_skip("", "Ran 10 tests in 0.02s\n\nOK (skipped=1)\n")
        self.assertEqual(s, 1)
        self.assertIn("zero-skip violation", err or "")

        _, _, err = VS.check_zero_skip("nothing here", "", expect_tests=True)
        self.assertIn("zero-skip violation", err or "")

        _, _, err = VS.check_zero_skip("check ok", "", expect_tests=False)
        self.assertIsNone(err)

    def test_retries_and_telemetry_fields(self) -> None:
        attempts = {"flaky": 0, "det": 0}
        lanes = {
            "flaky": VS.LaneSpec("flaky", (), (VS.CommandSpec(("cmd", "flaky")),)),
            "det": VS.LaneSpec("det", (), (VS.CommandSpec(("cmd", "det")),)),
        }

        def fake_exec(argv, cwd, env):
            name = argv[1]
            attempts[name] += 1
            if name == "flaky" and attempts[name] == 1:
                return VS.ExecutionResult(3, "", "build folder busy", 0.02, 5.0)
            if name == "det":
                return VS.ExecutionResult(1, "", "assertion failed", 0.02, 7.0)
            return VS.ExecutionResult(0, _rust_ok(passed=3), "", 0.03, 16.5)

        report = VS.run_swarm(
            root=self.root,
            build_dir=self.root / "build",
            lanes=lanes,
            max_workers=2,
            max_retries=2,
            retry_policy="transient",
            executor=fake_exec,
        )
        self.assertFalse(report["ok"])
        self.assertEqual(attempts["flaky"], 2)
        self.assertEqual(attempts["det"], 1, "deterministic failure must not retry under transient policy")
        self.assertEqual(report["retries"], 1)
        for key in (
            "productive_s",
            "blocked_s",
            "idle_s",
            "retries",
            "peak_rss_mib",
            "verified_throughput",
        ):
            self.assertIn(key, report)
        self.assertGreater(report["productive_s"], 0.0)
        self.assertGreaterEqual(report["blocked_s"], 0.0)
        self.assertGreaterEqual(report["idle_s"], 0.0)
        self.assertAlmostEqual(report["peak_rss_mib"], 16.5, places=2)
        self.assertGreater(report["verified_throughput"], 0.0)

    def _bounded_swarm(self, lanes, **options):
        # A lost worker must fail the test instead of hanging the test process.
        result = Future()

        def run():
            try:
                result.set_result(VS.run_swarm(root=self.root, lanes=lanes, **options))
            except BaseException as exc:
                result.set_exception(exc)

        threading.Thread(target=run, daemon=True).start()
        return result.result(timeout=5)

    def test_missing_binary_releases_worker_and_cargo_slot(self) -> None:
        ok = VS.CommandSpec((sys.executable, "-I", "-B", "-c", "pass"), expect_tests=False)
        absent = VS.CommandSpec((str(self.root / "missing-tool.exe"),))
        lanes = {
            "a": VS.LaneSpec("a", (), (ok, absent, ok), uses_cargo=True),
            "b": VS.LaneSpec("b", ("a",), (ok,)),
            "c": VS.LaneSpec("c", (), (ok,), uses_cargo=True),
        }
        report = self._bounded_swarm(lanes, max_workers=1, max_cargo_workers=1)
        self.assertFalse(report["ok"])
        failed, blocked, recovered = report["lanes"]
        self.assertEqual([item["status"] for item in report["lanes"]], ["failed", "blocked", "passed"])
        self.assertIn("upstream", blocked["error"])
        self.assertEqual(blocked["commands"], [])
        self.assertEqual(recovered["commands"][0]["returncode"], 0)
        first, missing = failed["commands"]
        self.assertEqual(first["returncode"], 0)
        self.assertEqual(missing["argv"], list(absent.argv))
        self.assertIsNone(missing["returncode"])
        self.assertIn("FileNotFoundError", failed["error"])
        self.assertIn("missing-tool.exe", failed["error"])
        self.assertEqual(missing["error"], failed["error"])

    def test_missing_cwd_aborts_ready_lane_but_allows_running_work_to_finish(self) -> None:
        argv = (sys.executable, "-I", "-B", "-c", "pass")
        absent = VS.CommandSpec(argv, cwd_rel="missing-dir", expect_tests=False)
        ok = VS.CommandSpec(argv, expect_tests=False)
        lanes = {
            "a": VS.LaneSpec("a", (), (absent,), uses_cargo=True),
            "b": VS.LaneSpec("b", (), (ok,), uses_cargo=True),
            "c": VS.LaneSpec("c", (), (ok,)),
        }
        report = self._bounded_swarm(lanes, max_workers=2, max_cargo_workers=1, fail_fast=True)
        failed, queued, running = report["lanes"]
        self.assertEqual(failed["status"], "failed")
        self.assertIn("missing-dir", failed["error"])
        self.assertRegex(failed["error"], "FileNotFoundError|NotADirectoryError")
        self.assertEqual(Path(failed["commands"][0]["cwd"]), (self.root / "missing-dir").resolve())
        self.assertIsNone(failed["commands"][0]["returncode"])
        self.assertEqual(queued["status"], "blocked")
        self.assertIn("fail-fast", queued["error"])
        self.assertEqual(queued["commands"], [])
        self.assertEqual(running["status"], "passed")
        self.assertEqual(running["commands"][0]["returncode"], 0)

    def test_fail_fast_blocks_ready_and_pending_lanes_after_nonzero_exit(self) -> None:
        fail = VS.CommandSpec((sys.executable, "-I", "-B", "-c", "raise SystemExit(7)"), expect_tests=False)
        touch = VS.CommandSpec(
            (sys.executable, "-I", "-B", "-c", "from pathlib import Path; Path('ran').touch()"),
            expect_tests=False,
        )
        lanes = {
            "a": VS.LaneSpec("a", (), (fail,)),
            "b": VS.LaneSpec("b", (), (touch,)),
            "c": VS.LaneSpec("c", ("b",), (touch,)),
        }
        report = self._bounded_swarm(lanes, max_workers=1, fail_fast=True)
        self.assertFalse((self.root / "ran").exists())
        self.assertEqual((report["lanes_failed"], report["lanes_blocked"]), (1, 2))
        failed, ready, pending = report["lanes"]
        self.assertEqual(failed["commands"][0]["returncode"], 7)
        self.assertIn("fail-fast", ready["error"])
        for lane in (ready, pending):
            self.assertEqual(lane["status"], "blocked")
            self.assertEqual(lane["commands"], [])

    def test_real_subprocess_rss_and_cli_json_out(self) -> None:
        script = self.root / "scripts" / "ok_probe.py"
        script.write_text(
            "import time\n"
            "buf = bytearray(2 * 1024 * 1024)\n"
            "time.sleep(0.08)\n"
            "print('Ran 2 tests in 0.08s\\n\\nOK')\n",
            encoding="utf-8",
        )
        dep_script = self.root / "scripts" / "dep_probe.py"
        dep_script.write_text(
            "print('Ran 1 test in 0.01s\\n\\nOK')\n",
            encoding="utf-8",
        )
        lanes = {
            "dag-license": VS.LaneSpec(
                "dag-license",
                (),
                (VS.CommandSpec((sys.executable, "-I", str(script))),),
            ),
            "unit": VS.LaneSpec(
                "unit",
                ("dag-license",),
                (VS.CommandSpec((sys.executable, "-I", str(dep_script))),),
            ),
        }
        report = VS.run_swarm(
            root=self.root,
            build_dir=self.root / "build",
            lanes=lanes,
            max_workers=2,
            cargo_build_jobs=4,
        )
        self.assertTrue(report["ok"], report)
        self.assertGreater(report["peak_rss_mib"], 1.0)
        self.assertGreater(report["productive_s"], 0.0)
        self.assertGreater(report["blocked_s"], 0.0)
        self.assertGreater(report["verified_throughput"], 0.0)
        self.assertEqual(report["tests_passed"], 3)
        self.assertEqual(report["tests_skipped"], 0)

        # CLI dry-run smoke check against real repo root
        json_out = self.root / "telemetry.json"
        res = subprocess.run(
            [
                sys.executable,
                "-I",
                str(SCRIPT),
                "--root",
                str(ROOT),
                "--dry-run",
                "--json-out",
                str(json_out),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(json_out.read_text(encoding="utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual(data["cargo_build_jobs"], 4)
        self.assertEqual(len(data["lanes"]), len(VS.REQUIRED_LANES))

    def _cargo_probe(self, folder: Path, *, poison_dep: bool = False) -> tuple[Path, dict]:
        # Use Cargo's own reported executable. The test signals execution with a file, even
        # if the orchestrator later rejects its output or the process fails.
        folder.mkdir(parents=True)
        package = f"swarm_provenance_probe_{os.getpid()}"
        (folder / "Cargo.toml").write_text(
            f'[workspace]\n[package]\nname = "{package}"\nversion = "0.0.0"\nedition = "2021"\n',
            encoding="utf-8",
        )
        (folder / "src").mkdir()
        (folder / "src/lib.rs").write_text(
            r"""
#[test]
fn probe() {
    std::hint::black_box("http://example.com/worktrees/x");
    std::fs::write("ran", env!("CARGO_MANIFEST_DIR")).unwrap();
}
#[test]
fn must_be_filtered() { panic!("lost the test arguments"); }
""",
            encoding="utf-8",
        )
        build = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "build")).resolve()
        args = ("cargo", "test", "--offline", "--lib", "--manifest-path", str(folder / "Cargo.toml"))
        if poison_dep:
            args += ("--release",)
        compile_run = subprocess.run(
            [*args, "--no-run", "--message-format=json"], cwd=self.root,
            env={**os.environ, "CARGO_TARGET_DIR": str(build)}, capture_output=True, text=True, check=True,
        )
        exe, = [Path(event["executable"]) for line in compile_run.stdout.splitlines()
                if (event := json.loads(line)).get("executable")]
        self.assertTrue(exe.is_file() and exe.is_relative_to(build))
        if poison_dep:
            dep = exe.with_suffix(".d")
            original = dep.read_bytes()
            foreign = self.root / "worktrees" / "other" / "src" / "lib.rs"
            escaped = str(foreign).replace(" ", "\\ ")
            dep.write_bytes(original + f"\n{exe}: {folder / 'src/lib.rs'} {escaped}\n".encode())
        try:
            # A target-specific runner takes precedence over a generic cfg(all()) runner.
            host = subprocess.check_output(["rustc", "--print", "host-tuple"], text=True).strip()
            runner_key = "CARGO_TARGET_" + host.upper().replace("-", "_") + "_RUNNER"
            command = VS.CommandSpec(
                (*args, "--", "--exact", "probe"), env={runner_key: "missing-runner"} if not poison_dep else {},
            )
            lane = VS.LaneSpec("probe", (), (command,), uses_cargo=True)
            report = VS.run_swarm(
                root=self.root, build_dir=build, lanes={"probe": lane}, max_retries=0,
                executor=VS.subprocess_executor, retain_output=True,
            )
        finally:
            # Do not leave the deliberately contaminated probe in the shared Cargo cache.
            subprocess.run(
                ["cargo", "clean", "--offline", "--target-dir", str(build), "-p", package,
                 "--profile", "release" if poison_dep else "dev"],
                cwd=folder, capture_output=True, check=True,
            )
            self.assertFalse(exe.exists(), f"probe still in shared build directory: {exe}")
        return exe, report

    def test_cargo_selected_executable_is_checked_and_arguments_survive(self) -> None:
        folder = self.root / "active project"
        exe, report = self._cargo_probe(folder)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["tests_passed"], 1)
        self.assertEqual(Path((folder / "ran").read_text()), folder)
        cmd = report["lanes"][0]["commands"][0]
        self.assertIn(f"provenance checked: {exe}", cmd["attempts"][0]["stderr"])
        self.assertEqual(cmd["checked_executables"], [str(exe)])

    def test_cargo_foreign_executable_stops_before_test_code(self) -> None:
        folder = self.root / "worktrees" / "other"
        exe, report = self._cargo_probe(folder)
        self.assertFalse((folder / "ran").exists(), "foreign executable ran")
        self.assertFalse(report["ok"])
        self.assertEqual(report["tests_passed"], 0)
        self.assertIn("artifact provenance", report["lanes"][0]["error"])
        self.assertIn(str(exe), report["lanes"][0]["error"])

    def test_cargo_stale_dep_info_stops_before_test_code(self) -> None:
        folder = self.root / "active"
        exe, report = self._cargo_probe(folder, poison_dep=True)
        self.assertFalse((folder / "ran").exists(), "stale dependency information was ignored")
        self.assertFalse(report["ok"])
        self.assertIn(str(exe.with_suffix(".d")), report["lanes"][0]["error"])

    def test_sanitize_foreign_build_artifacts_only_removes_stale_worktree_bins(self) -> None:
        deps = self.root / "build" / "debug" / "deps"
        deps.mkdir(parents=True)
        (self.root / "build" / "bin").mkdir(parents=True)
        clean_rlib = deps / "libkeep.rlib"
        clean_rlib.write_bytes(b"clean rlib cache " + b"C:\\worktrees\\unrelated_text")
        clean_exe = deps / "clean_bin-123.exe"
        clean_exe.write_bytes(str(self.root / "crates" / "broadsword" / "src" / "lib.rs").encode("utf-8"))
        broadsword_bin = self.root / "build" / "bin" / "broadsword.exe"
        broadsword_bin.write_bytes(b"keep runner binary")

        foreign_exe = deps / "checkpoint_secret-999.exe"
        foreign_pdb = deps / "checkpoint_secret-999.pdb"
        foreign_d = deps / "checkpoint_secret-999.d"
        foreign_path = r"C:\Users\setup\.gemini\antigravity\worktrees\uuid-1\swarm-killed\crates\broadsword\tests\checkpoint_secret.rs"
        foreign_exe.write_bytes(b"\x00stub.rdata\x00" + foreign_path.encode("utf-8") + b"\x00")
        foreign_pdb.write_bytes(b"pdb")
        foreign_d.write_text(f"{foreign_exe}: {foreign_path}\n", encoding="utf-8")

        removed = VS.sanitize_foreign_build_artifacts(self.root, self.root / "build")
        self.assertFalse(foreign_exe.exists())
        self.assertFalse(foreign_pdb.exists())
        self.assertFalse(foreign_d.exists())
        self.assertTrue(clean_rlib.exists(), ".rlib cache must never be deleted")
        self.assertTrue(clean_exe.exists(), "clean binary from active root must be kept")
        self.assertTrue(broadsword_bin.exists(), "build/bin/ runner must never be touched")
        self.assertIn(str(foreign_exe), removed)


class EvidenceAndHeadroomGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="evidence_gate_test_")
        self.root = Path(self._tmp.name)
        (self.root / "artifacts").mkdir(parents=True)
        self.artifact = self.root / "artifacts" / "raw.json"
        self.artifact.write_text('{"ok": true}\n', encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _sample_record(self, *, with_comparator: bool = True) -> dict:
        return VS.build_evidence_record(
            claim_or_gate_id="stage7.gate.m2b",
            command=["python", "-I", "-B", "scripts/verify_swarm.py"],
            counts={"passed": 12, "failed": 0, "ignored": 0, "skipped": 0},
            metrics={"wall_s": 1.25, "peak_rss_mib": 42.0},
            verdict="PASS",
            root=self.root,
            revisions={
                "broadsword_root": "a" * 40,
                "forge": "b" * 40,
                "dirty_files": [],
            },
            environment={
                "os": "Windows 11 (AMD64)",
                "cpu": "x86_64",
                "gpu": None,
                "ram_gb": 32.0,
                "rustc_version": "rustc 1.100.0",
                "python_version": "3.13.0",
                "cargo_profile": "dev",
            },
            repetitions=3,
            artifact_paths=["artifacts/raw.json"],
            comparator_results=(
                [
                    {
                        "comparator": "baseline_lbfgs",
                        "matched_work": "10k DOF fairing mesh, 1e-6 residual",
                        "matched_precision": "f64",
                        "baseline_metrics": {"wall_s": 1.80},
                        "candidate_metrics": {"wall_s": 1.25},
                        "verdict": "PASS",
                        "losing_cases": [],
                    }
                ]
                if with_comparator
                else []
            ),
            require_comparators=with_comparator,
        )

    def test_valid_evidence_record_and_hash_verification_passes(self) -> None:
        rec = self._sample_record(with_comparator=True)
        self.assertEqual(rec["schema_version"], "broadsword-evidence-v1")
        errs = VS.validate_evidence_record(
            rec,
            root=self.root,
            expected_broadsword_sha="a" * 40,
            expected_forge_sha="b" * 40,
            require_comparators=True,
        )
        self.assertEqual(errs, [])

    def test_negative_missing_or_mismatched_revision_rejected(self) -> None:
        rec = self._sample_record()
        bad_missing_rev = dict(rec)
        del bad_missing_rev["revisions"]
        errs = VS.validate_evidence_record(bad_missing_rev, root=self.root)
        self.assertTrue(any("revisions" in e for e in errs), errs)

        bad_sha_len = json.loads(json.dumps(rec))
        bad_sha_len["revisions"]["forge"] = "deadbeef"
        errs2 = VS.validate_evidence_record(bad_sha_len, root=self.root)
        self.assertTrue(any("revisions.forge" in e for e in errs2), errs2)

        errs3 = VS.validate_evidence_record(rec, root=self.root, expected_broadsword_sha="c" * 40)
        self.assertTrue(any("mismatch" in e and "broadsword_root" in e for e in errs3), errs3)

    def test_negative_missing_or_mismatched_artifact_hash_rejected(self) -> None:
        rec = self._sample_record()

        no_hashes = json.loads(json.dumps(rec))
        no_hashes["artifact_hashes_sha256"] = {}
        errs = VS.validate_evidence_record(no_hashes, root=self.root)
        self.assertTrue(any("artifact_hashes_sha256" in e for e in errs), errs)

        traversal = json.loads(json.dumps(rec))
        traversal["artifact_hashes_sha256"] = {"../escape.json": "0" * 64}
        errs_trav = VS.validate_evidence_record(traversal, root=self.root)
        self.assertTrue(any("unsafe path" in e for e in errs_trav), errs_trav)

        # Mutate artifact on disk -> SHA-256 mismatch must fail closed
        self.artifact.write_text('{"ok": false}\n', encoding="utf-8")
        errs_tamper = VS.validate_evidence_record(rec, root=self.root)
        self.assertTrue(any("SHA-256 mismatch" in e for e in errs_tamper), errs_tamper)

    def test_explicit_comparator_requires_evidence(self):
        self.assert_requires_evidence("--require-comparators")

    def test_explicit_headroom_requires_evidence(self):
        self.assert_requires_evidence("--headroom-spec", "missing.json")

    def assert_requires_evidence(self, *flags):
        report = self.root / "report.json"
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT), "--dry-run", "--lanes", "dag-license",
             *flags, "--json-out", str(report)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(f"{flags[0]} requires --verify-evidence", result.stderr)
        self.assertFalse(report.exists())

    def test_negative_missing_or_empty_comparator_rejected(self) -> None:
        rec = self._sample_record(with_comparator=True)
        missing_comp = dict(rec)
        del missing_comp["comparator_results"]
        errs = VS.validate_evidence_record(missing_comp, root=self.root)
        self.assertTrue(any("comparator_results" in e for e in errs), errs)

        empty_comp = self._sample_record(with_comparator=False)
        errs_req = VS.validate_evidence_record(empty_comp, root=self.root, require_comparators=True)
        self.assertTrue(any("comparator_results" in e for e in errs_req), errs_req)

    def test_negative_invalid_verdict_and_non_finite_metrics_rejected(self) -> None:
        rec = self._sample_record()
        bad_verdict = json.loads(json.dumps(rec))
        bad_verdict["counts"]["failed"] = 1
        errs = VS.validate_evidence_record(bad_verdict, root=self.root)
        self.assertTrue(any("PASS" in e and "failed" in e for e in errs), errs)

        bad_nan = json.loads(json.dumps(rec))
        bad_nan["metrics"]["wall_s"] = float("nan")
        errs_nan = VS.validate_evidence_record(bad_nan, root=self.root)
        self.assertTrue(any("metrics.wall_s" in e for e in errs_nan), errs_nan)

    def test_headroom_gate_passes_and_fails_closed(self) -> None:
        spec = {
            "workloads": {
                "suite_a": {
                    "kind": "suite",
                    "min_repetitions": 3,
                    "max_regression_pct": 10.0,
                    "max_cv_pct": 5.0,
                    "required_headroom_pct": 20.0,
                    "baseline_median_ms": 100.0,
                    "max_rss_mib": 1000.0,
                    "disk_floor_gb": 20.0,
                },
                "micro_b": {
                    "kind": "micro",
                    "min_repetitions": 5,
                    "max_regression_pct": 5.0,
                    "max_cv_pct": 5.0,
                    "required_headroom_pct": 10.0,
                    "baseline_median_ms": 10.0,
                },
            }
        }
        good_samples = {
            "suite_a": [101.0, 102.0, 103.0],
            "micro_b": [10.0, 10.1, 10.0, 9.9, 10.2],
        }
        self.assertEqual(
            VS.validate_headroom_gate(spec, good_samples, peak_rss_mib=700.0, disk_free_gb=25.0),
            [],
        )

        # Regression above max_regression_pct
        reg_samples = {**good_samples, "suite_a": [120.0, 121.0, 122.0]}
        errs_reg = VS.validate_headroom_gate(spec, reg_samples, peak_rss_mib=700.0, disk_free_gb=25.0)
        self.assertTrue(any("regressed" in e for e in errs_reg), errs_reg)

        # Noisy CV above max_cv_pct
        noisy_samples = {**good_samples, "suite_a": [50.0, 100.0, 150.0]}
        errs_cv = VS.validate_headroom_gate(spec, noisy_samples, peak_rss_mib=700.0, disk_free_gb=25.0)
        self.assertTrue(any("CV" in e for e in errs_cv), errs_cv)

        # Too few repetitions for micro-benchmark (< 5)
        short_micro = {**good_samples, "micro_b": [10.0, 10.0, 10.0]}
        errs_rep = VS.validate_headroom_gate(spec, short_micro, peak_rss_mib=700.0, disk_free_gb=25.0)
        self.assertTrue(any("repetition" in e for e in errs_rep), errs_rep)

        # RSS headroom violated (700 <= 800 passes; 850 > 800 fails)
        errs_rss = VS.validate_headroom_gate(spec, good_samples, peak_rss_mib=850.0, disk_free_gb=25.0)
        self.assertTrue(any("peak_rss_mib" in e for e in errs_rss), errs_rss)

        # Disk floor violated (< 20 GB)
        errs_disk = VS.validate_headroom_gate(spec, good_samples, peak_rss_mib=700.0, disk_free_gb=18.5)
        self.assertTrue(any("disk floor" in e for e in errs_disk), errs_disk)

    def test_historical_sha_does_not_bypass_artifact_integrity(self) -> None:
        record = self._sample_record()
        path = self.root / "evidence.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        archive = self.root / "archive"
        (archive / "artifacts").mkdir(parents=True)
        (archive / "artifacts/raw.json").write_bytes(self.artifact.read_bytes())
        self.artifact.write_bytes(b"changed")
        for cmd in ([str(SCRIPT), "--verify-evidence"], [str(HERE / "forge_merge.py"), "verify-evidence"]):
            argv = [sys.executable, "-I", "-B", *cmd, str(path), "--root", str(self.root), "--allow-historical-sha"]
            bad = subprocess.run(argv, capture_output=True, text=True)
            self.assertEqual(bad.returncode, 1, bad.stdout)
            self.assertIn("SHA-256 mismatch", bad.stderr)
            archived = subprocess.run([*argv, "--artifact-root", str(archive)], capture_output=True, text=True)
            self.assertEqual(archived.returncode, 0, archived.stderr)
        self.artifact.unlink()
        verify = [sys.executable, "-I", str(SCRIPT), "--verify-evidence", str(path), "--root", str(self.root)]
        missing = subprocess.run([*verify, "--allow-historical-sha"], capture_output=True, text=True)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("artifact missing", missing.stderr)
        schema = subprocess.run([*verify, "--schema-only"], capture_output=True, text=True)
        self.assertEqual(schema.returncode, 0, schema.stderr)
        self.assertIn("not verified", schema.stdout)
        self.assertNotIn("evidence OK", schema.stdout)

    def test_real_unittest_outcomes_are_not_lane_counts(self) -> None:
        program = """import unittest
class Cases(unittest.TestCase):
    def test_math(self): self.assertEqual(sum(range(4)), 6)
    def test_skip(self): self.skipTest('control')
    def test_failure(self): self.fail('expected control failure')
    def test_error(self): raise RuntimeError('control error')
    def test_another_failure(self): self.fail('second control failure')
unittest.main()
"""
        cmd = VS.CommandSpec((sys.executable, "-I", "-B", "-c", program))
        lanes = {"a": VS.LaneSpec("a", (), (cmd,)), "b": VS.LaneSpec("b", ("a",), (cmd,))}
        report = VS.run_swarm(root=self.root, lanes=lanes, max_retries=0)
        self.assertEqual((report["lanes_failed"], report["lanes_blocked"]), (1, 1))
        self.assertEqual(report["tests_passed"], 1)
        fixture = self._sample_record()
        record = VS.swarm_report_to_evidence(
            report, root=self.root, revisions=fixture["revisions"], environment=fixture["environment"],
            artifact_paths=["artifacts/raw.json"], command=["python", "scripts/verify_swarm.py"],
        )
        self.assertEqual(record["counts"], dict(passed=1, failed=3, skipped=1, ignored=0))
        self.assertEqual(record["verdict"], "FAIL")
        self.assertEqual(report["lanes"][0]["commands"][0]["tests_failed"], 3)

    def test_rust_ignores_stay_separate_across_multiple_summaries(self) -> None:
        text = _rust_ok(3, ignored=1, failed=2) + _rust_ok(4, ignored=2)
        counts, err = VS.parse_test_counts(text, "")
        self.assertEqual(counts, dict(passed=7, failed=2, ignored=3, skipped=0))
        self.assertIsNotNone(err)

    def test_attempt_outputs_and_exit_codes_survive_retry(self) -> None:
        code = """from pathlib import Path
import sys
marker = Path('retry')
if not marker.exists():
    marker.write_text('recovered')
    print('busy', file=sys.stderr)
    sys.exit(3)
print(marker.read_text())
"""
        cmd = VS.CommandSpec((sys.executable, "-I", "-B", "-c", code), expect_tests=False)
        report = VS.run_swarm(
            root=self.root, lanes={"retry": VS.LaneSpec("retry", (), (cmd,))}, retain_output=True,
        )
        self.assertTrue(report["ok"], report)
        first, second = report["lanes"][0]["commands"][0]["attempts"]
        self.assertEqual((first["returncode"], second["returncode"]), (3, 0))
        self.assertEqual(first["stderr"].strip(), "busy")
        self.assertEqual(second["stdout"].strip(), "recovered")
        self.assertEqual(report["tests_failed"], 0)

    def test_requested_adapter_without_observation_is_unknown(self) -> None:
        cmd = VS.CommandSpec(
            (sys.executable, "-I", "-B", "-c", "print(sum(range(4)))"),
            env={"FORGE_REPORT_ADAPTER": "1", "WGPU_ADAPTER_NAME": "Microsoft Basic Render Driver"},
            expect_tests=False,
        )
        report = VS.run_swarm(root=self.root, lanes={"cpu": VS.LaneSpec("cpu", (), (cmd,))})
        result = report["lanes"][0]["commands"][0]
        self.assertEqual(result["returncode"], 0)
        self.assertEqual(result["requested_adapter"], "Microsoft Basic Render Driver")
        self.assertEqual(result["observed_adapters"], [])
        with self.assertRaisesRegex(ValueError, "artifact_hashes_sha256 must not be empty"):
            sample = self._sample_record()
            VS.swarm_report_to_evidence(
                report, revisions=sample["revisions"], environment=sample["environment"],
            )

    def test_evidence_cli_retains_invocation_and_hashes_default_report(self) -> None:
        evidence = self.root / "evidence.json"
        # Match the real two-repository layout, but isolate the missing prerequisites.
        for repo in (self.root, self.root / "projects/forge"):
            repo.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "-C", str(repo), "init", "-b", "main"], check=True, capture_output=True)
            subprocess.run(
                ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@e.invalid",
                 "commit", "--allow-empty", "-m", "fixture"], check=True, capture_output=True,
            )
        argv = [sys.executable, "-I", str(SCRIPT), "--root", str(self.root), "--tier", "tier-0",
                "--exclude", "unit", "--fail-fast", "--evidence-out", str(evidence)]
        run = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(run.returncode, 1, run.stderr)
        record = json.loads(evidence.read_text())
        self.assertEqual(record["command"], argv)
        self.assertEqual(record["verdict"], "FAIL")
        self.assertEqual(record["counts"]["failed"], 0)
        self.assertEqual(record["exit_code"], 1)
        self.assertEqual(VS.validate_evidence_record(record, root=self.root), [])
        (rel,) = record["artifact_hashes_sha256"]
        raw = self.root / rel
        self.assertEqual(json.loads(raw.read_text())["lanes_failed"], 1)
        for edit in ({"command": argv[:-1]}, {"counts": dict(record["counts"], failed=2)}, {"exit_code": 0}):
            errors = VS.validate_evidence_record({**record, **edit}, root=self.root)
            self.assertTrue(any("swarm_report" in error and "mismatch" in error for error in errors), errors)
        raw.write_bytes(b"tampered")
        self.assertTrue(any("mismatch" in e for e in VS.validate_evidence_record(record, root=self.root)))

    def test_cli_verify_evidence_and_forge_merge_gate(self) -> None:
        rec = self._sample_record(with_comparator=True)
        ev_file = self.root / "evidence.json"
        ev_file.write_text(json.dumps(rec, indent=2), encoding="utf-8")

        res_ok = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(SCRIPT),
                "--root",
                str(self.root),
                "--verify-evidence",
                "--allow-historical-sha",
                str(ev_file),
                "--require-comparators",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)

        fm_script = HERE / "forge_merge.py"
        fm_ok = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(fm_script),
                "verify-evidence",
                str(ev_file),
                "--root",
                str(self.root),
                "--allow-historical-sha",
                "--require-comparators",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(fm_ok.returncode, 0, fm_ok.stderr)

        # Without --allow-historical-sha, non-git root / mismatched SHA must fail closed (exit 1)
        res_strict = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(SCRIPT),
                "--root",
                str(self.root),
                "--verify-evidence",
                str(ev_file),
                "--require-comparators",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_strict.returncode, 1, res_strict.stdout + res_strict.stderr)

        # Real git repo: matching HEAD + matching disk hash passes; tampered artifact fails closed
        subprocess.run(["git", "-C", str(self.root), "init", "-b", "main"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.name", "t"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.email", "t@e.invalid"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.root), "add", "artifacts/raw.json"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "init"], check=True, capture_output=True)
        head_sha = subprocess.run(
            ["git", "-C", str(self.root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        forge_dir = self.root / "projects" / "forge"
        forge_dir.mkdir(parents=True)
        subprocess.run(["git", "-C", str(forge_dir), "init", "-b", "main"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(forge_dir), "config", "user.name", "t"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(forge_dir), "config", "user.email", "t@e.invalid"], check=True, capture_output=True)
        (forge_dir / "Cargo.toml").write_text("[workspace]\nmembers = []\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(forge_dir), "add", "Cargo.toml"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(forge_dir), "commit", "-m", "forge init"], check=True, capture_output=True)
        forge_sha = subprocess.run(
            ["git", "-C", str(forge_dir), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

        live_rec = json.loads(json.dumps(rec))
        live_rec["revisions"]["broadsword_root"] = head_sha
        live_rec["revisions"]["forge"] = forge_sha
        live_ev_file = self.root / "live_evidence.json"
        live_ev_file.write_text(json.dumps(live_rec, indent=2), encoding="utf-8")

        fm_live_ok = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(fm_script),
                "verify-evidence",
                str(live_ev_file),
                "--root",
                str(self.root),
                "--require-comparators",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(fm_live_ok.returncode, 0, fm_live_ok.stdout + fm_live_ok.stderr)

        # Stale SHA fails without --allow-historical-sha
        stale_rec = json.loads(json.dumps(live_rec))
        stale_rec["revisions"]["broadsword_root"] = "d" * 40
        stale_ev_file = self.root / "stale_evidence.json"
        stale_ev_file.write_text(json.dumps(stale_rec, indent=2), encoding="utf-8")
        res_stale = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(SCRIPT),
                "--root",
                str(self.root),
                "--verify-evidence",
                str(stale_ev_file),
                "--require-comparators",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_stale.returncode, 1, res_stale.stdout + res_stale.stderr)
        self.assertIn("mismatch", res_stale.stderr)

        # Tamper artifact -> forge_merge verify-evidence must fail closed (exit 1)
        self.artifact.write_text('{"tampered": true}\n', encoding="utf-8")
        fm_bad = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(fm_script),
                "verify-evidence",
                str(live_ev_file),
                "--root",
                str(self.root),
                "--require-comparators",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(fm_bad.returncode, 1, fm_bad.stdout + fm_bad.stderr)
        self.assertIn("SHA-256 mismatch", fm_bad.stderr)

    def test_negative_challenger_bypasses_software_gpu_zero_passed_and_auto_comparators(self) -> None:
        # Bypass 1: software GPU tokens with is_software_fallback omitted/false or hardware_gpu_ms metric
        for gpu_tok in ("Microsoft Basic Render Driver", "WARP", "llvmpipe", "SwiftShader"):
            rec = self._sample_record(with_comparator=True)
            rec["environment"]["gpu"] = gpu_tok
            errs_omitted = VS.validate_evidence_record(rec, root=self.root)
            self.assertTrue(any("is_software_fallback" in e for e in errs_omitted), (gpu_tok, errs_omitted))

            rec_false = json.loads(json.dumps(rec))
            rec_false["environment"]["is_software_fallback"] = False
            errs_false = VS.validate_evidence_record(rec_false, root=self.root)
            self.assertTrue(any("is_software_fallback" in e for e in errs_false), (gpu_tok, errs_false))

            rec_hw_claim = json.loads(json.dumps(rec))
            rec_hw_claim["environment"]["is_software_fallback"] = True
            rec_hw_claim["metrics"]["hardware_gpu_ms"] = 1.2
            rec_hw_claim["verdict"] = "PASS_WITH_CAVEATS"
            errs_hw = VS.validate_evidence_record(rec_hw_claim, root=self.root)
            self.assertTrue(any("hardware GPU" in e for e in errs_hw), (gpu_tok, errs_hw))

        # Bypass 2: counts.passed == 0 rejected unless benchmark_only=true + non-empty comparator_results
        zero_passed = self._sample_record(with_comparator=True)
        zero_passed["counts"]["passed"] = 0
        errs_zero = VS.validate_evidence_record(zero_passed, root=self.root)
        self.assertTrue(any("counts.passed == 0" in e for e in errs_zero), errs_zero)

        zero_passed["benchmark_only"] = True
        self.assertEqual(VS.validate_evidence_record(zero_passed, root=self.root), [])

        # Bypass 3: auto-require comparator_results on perf/speedup/benchmark claims without --require-comparators
        perf_no_comp = self._sample_record(with_comparator=False)
        perf_no_comp["claim_or_gate_id"] = "perf-solver-speedup"
        perf_no_comp["metrics"]["speedup"] = 2.5
        errs_perf = VS.validate_evidence_record(perf_no_comp, root=self.root, require_comparators=False)
        self.assertTrue(any("comparator_results" in e for e in errs_perf), errs_perf)

        # Unified comparator schema rejects missing baseline_metrics/candidate_metrics/losing_cases/verdict
        for bad_key in ("baseline_metrics", "candidate_metrics", "losing_cases", "verdict"):
            bad_comp = self._sample_record(with_comparator=True)
            del bad_comp["comparator_results"][0][bad_key]
            errs_comp = VS.validate_evidence_record(bad_comp, root=self.root)
            self.assertTrue(any(bad_key in e for e in errs_comp), (bad_key, errs_comp))

    def test_tiers_unit_lib_and_lare_experiment_projection(self) -> None:
        lanes = VS.default_lanes(ROOT)
        unit_argv = lanes["unit"].commands[0].argv
        self.assertIn("--lib", unit_argv)
        self.assertNotIn("--bin", unit_argv)
        self.assertEqual(VS.lanes_for_tier("tier-0"), ("dag-license", "unit"))
        self.assertEqual(VS.lanes_for_tier("tier-3"), VS.REQUIRED_LANES)
        with self.assertRaises(ValueError):
            VS.lanes_for_tier("tier-99")

        rec = self._sample_record(with_comparator=True)
        lare = VS.evidence_to_lare_record(
            rec,
            experiment_id="m6a-tier0-bench",
            hypothesis="Tier-0 --lib completes under 90s",
            metric_name="wall_s",
            baseline_value=120.0,
            comparator_label="baseline-monolithic-suite",
        )
        self.assertEqual(lare["schema_version"], VS.LARE_EXPERIMENT_SCHEMA)
        self.assertEqual(lare["quarantine_scope"], "broadsword-only")
        self.assertEqual(lare["decision"], "KEEP")
        self.assertLess(lare["metric"]["delta"], 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
