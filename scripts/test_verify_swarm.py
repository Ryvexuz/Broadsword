#!/usr/bin/env python3
"""Unit and integration tests for scripts/verify_swarm.py (offline, zero-skip)."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import importlib.util
import json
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
        lanes = VS.default_lanes(self.root)
        for req in VS.REQUIRED_LANES:
            self.assertIn(req, lanes)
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
