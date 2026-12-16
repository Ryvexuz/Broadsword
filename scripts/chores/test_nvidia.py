from pathlib import Path
import shutil
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from .nvidia import _environment, _steps, nvidia_probe
from .test_usage import FIXTURES


class NvidiaTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def replay(self, name):
        return nvidia_probe(self.root, "target", recording=FIXTURES / name, log_dir=self.root)

    def test_cache_hit_requires_the_same_pipeline_in_this_recording(self):
        path = self.root / "timings"
        path.write_text("first.wgsl create_compute_pipeline 34.1 ms\n"
                        "first.wgsl create_compute_pipeline 60000.0 ms\n"
                        "other.wgsl create_compute_pipeline 34.2 ms\n"
                        "first.wgsl create_compute_pipeline 35.0 ms\nrc=0\n")
        result = self.replay(path)
        self.assertTrue(result["ok"], result)
        self.assertIn("create_compute_pipeline ms: 34.1, 60000.0 (cold compile), 34.2, "
                      "35.0 (driver shader-cache hit)", result["key_lines"])
        path.write_text("first.wgsl create_compute_pipeline 35.0 ms\nrc=0\n")
        self.assertIn("create_compute_pipeline ms: 35.0", self.replay(path)["key_lines"])

    def test_parity_recording(self):
        result = self.replay("NV1-tests.txt")
        self.assertTrue(result["ok"])
        self.assertIn("parity within tolerance", result["summary"])
        self.assertEqual(result["counts"]["passed"], 3)
        self.assertEqual(result["counts"]["wall_ms"], 63640)
        lines = "\n".join(result["key_lines"])
        for value in ("RTX 4050", "59884.6 (cold compile)", "34.3 (driver shader-cache hit)",
                      "35.4 (driver shader-cache hit)", "2.08492e-3", "5.98308e-3", "145.30"):
            self.assertIn(value, lines)
        self.assertIn("validation unconfirmed", lines)

    def test_interrupted_qualification(self):
        result = self.replay("NVQ.txt")
        self.assertFalse(result["ok"])
        counts = result["counts"]
        self.assertEqual((counts["rc"], counts["signal"], counts["max_rss_kb"]), (143, 15, 8155332))
        self.assertEqual(counts["wall_ms"], 318560)
        lines = "\n".join(result["key_lines"])
        self.assertIn("validation active, sync active", lines)
        self.assertNotIn("Loader Message", lines)
        self.assertIn("Loader Message", Path(result["log_path"]).read_text())

    def test_debug_zero_and_frame_hashes(self):
        result = self.replay("NV1-run.txt")
        self.assertIn("frame hashes match", result["summary"])
        self.assertIn("updated=2e1bfec4f79e1858", "\n".join(result["key_lines"]))
        first = (FIXTURES / "NV1-run.txt").read_text().split("=== probe-debug1")[0]
        (self.root / "first").write_text(first)
        part = self.replay(self.root / "first")
        self.assertEqual(part["counts"]["validation_seen"], 1)
        self.assertEqual(part["counts"]["sync_seen"], 0)

    def test_probe_plan(self):
        plan = list(_steps("probe", self.root, ["cargo"]))
        self.assertEqual(plan[0][1][-4:], ["--example", "rt_pipeline_probe", "--example", "mixed_geometry"])
        self.assertEqual([step[2]["WGPU_DEBUG"] for step in plan[1:3]], ["0", "1"])
        self.assertEqual(plan[3][1][-1], "--compute-only")
        self.assertEqual(len(list(_steps("qualification", self.root, ["cargo"]))), 2)
        env = _environment("probe", self.root)
        self.assertEqual(env["WGPU_VALIDATION"], "1")
        self.assertEqual(env["VK_KHRONOS_VALIDATION_VALIDATE_SYNC"], "1")
        self.assertEqual(env["__VK_LAYER_NV_optimus"], "NVIDIA_only")

    def test_guard_and_incomplete_output(self):
        path = self.root / "log"
        path.write_text("GUARD KILL pid=123 rss=7010 avail=3000\nrc=143\n")
        result = self.replay(path)
        self.assertFalse(result["ok"])
        self.assertIn("GUARD KILL", result["key_lines"][0])
        path.write_text("running 1 test")
        self.assertFalse(self.replay(path)["ok"])

    @unittest.skipUnless(sys.platform == "linux" and Path("/usr/bin/time").exists()
                         and shutil.which("timeout") and shutil.which("flock"), "needs Linux time/timeout/flock")
    def test_parity_process_and_failure(self):
        command = [sys.executable, "-c", """import os, subprocess, sys
args = sys.argv[1:]
assert args[0] == "test" and args[-4] == "--exact"
assert args[-2:] == ["--nocapture", "--test-threads=1"]
assert os.environ["FORGE_RT_TIMING"] == "1"
assert os.environ["VK_INSTANCE_LAYERS"] == "VK_LAYER_KHRONOS_validation"
assert subprocess.run(["flock", "-n", "lock", "true"]).returncode == 1
print("case", args[-3])
if "prototype" in args[-3]:
    sys.exit(7)
"""]
        result = nvidia_probe(self.root, "target", "parity", cargo=command, timeout_s=10,
                              lock_path=self.root / "lock", log_dir=self.root)
        self.assertFalse(result["ok"])
        self.assertEqual(result["counts"]["rc"], 7)
        self.assertIn("prototype", result["key_lines"][0])
        log = Path(result["log_path"]).read_text()
        self.assertEqual(log.count("case compute_rt_"), 3)
        self.assertEqual(log.count("rc=0"), 2)
        self.assertNotIn("nvidia-smi", log)
