"""Run or replay Forge's mixed geometry qualification, pipeline probe and RT parity tests."""
from __future__ import annotations

from collections.abc import Sequence
import os
from pathlib import Path
import re
import sys

from ._common import ChoreResult, Location, LOCK, LOCK_HELP, LOG_HELP, PATH_HELP, Run, cli, header, locked

_TIMEOUTS = {"qualification": 1200, "probe": 900, "parity": 1500}
_TESTS = ("compute_rt_hw_ray_query_vs_compute_bvh_parity_and_benchmark",
          "compute_rt_prototype_blas_and_tlas_instancing_parity",
          "compute_rt_dielectric_rough_absorption_nested_ior_and_shadow_parity")


def _steps(mode: str, target: Path, cargo: Sequence[str]):
    if mode == "parity":
        for name in _TESTS:
            yield name, [*cargo, "test", "--offline", "--locked", "-p", "gpu", "-j", "2", "--test",
                         "compute_rt", "--", "--exact", name, "--nocapture", "--test-threads=1"], {}
        return
    yield "build", [*cargo, "build", "--release", "--offline", "-p", "gpu", "-j", "4",
                    "--example", "rt_pipeline_probe", "--example", "mixed_geometry"], {}
    examples = target / "release/examples"
    mixed = str(examples / "mixed_geometry")
    if mode == "probe":
        for level in ("0", "1"):
            yield "probe-debug" + level, [str(examples / "rt_pipeline_probe")], {"WGPU_DEBUG": level}
        yield "mixed-compute-only", [mixed, "--compute-only"], {}
    yield "mixed-default", [mixed], {}


def _environment(mode: str, target: Path) -> dict[str, str]:
    v = Path.home() / ".local/share/broadsword-sdk/tools/vkval/root"
    env = dict(os.environ, CARGO_TARGET_DIR=str(target), VK_ADD_LAYER_PATH=str(v / "usr/share/vulkan/explicit_layer.d"),
               LD_LIBRARY_PATH=str(v / "usr/lib/x86_64-linux-gnu"), VK_INSTANCE_LAYERS="VK_LAYER_KHRONOS_validation",
               __NV_PRIME_RENDER_OFFLOAD="1", __VK_LAYER_NV_optimus="NVIDIA_only", FORGE_REPORT_ADAPTER="1",
               LC_ALL="C")
    if mode == "parity":
        env.update(FORGE_RT_TIMING="1", WGPU_ADAPTER_NAME="NVIDIA")
    else:
        env.update(VK_KHRONOS_VALIDATION_VALIDATE_SYNC="1")
    if mode == "probe":
        env.update(WGPU_ADAPTER_NAME="NVIDIA", WGPU_VALIDATION="1")
    return env


def _parse(run: Run, output: str) -> ChoreResult:
    c = run.counts
    codes = [int(n) for n in re.findall(r"(?m)^(?:run )?rc=(-?\d+)", output)]
    signals = re.findall(r"Command terminated by signal (\d+)", output)
    kills = re.findall(r"GUARD KILL[^\n]*", output)
    rc = next((n for n in codes if n), 0)
    if signals:
        c["signal"] = int(signals[0])
        rc = rc or 128 + c["signal"]
    if kills:
        run.lines.extend(kills if run.failure else kills[1:])
    if rc or kills:
        run.fail("NVIDIA", kills[0] if kills else f"rc={rc}")
    elif not codes:
        run.fail("NVIDIA", "missing exit status")
    rss = re.findall(r"(?:Maximum resident set size \(kbytes\):\s*|maxrss )(\d+)", output)
    wall = sum(float(n) for n in re.findall(r"time: wall ([\d.]+) s", output))
    for stamp in re.findall(r"Elapsed \(wall clock\).*?\):\s*([\d.:]+)", output):
        wall += sum(float(n) * 60**i for i, n in enumerate(reversed(stamp.split(":"))))
    c.update(rc=rc, guard_kills=len(kills), max_rss_kb=max(map(int, rss), default=0),
             wall_ms=round(wall * 1000))
    for field in ("passed", "failed", "ignored"):
        c[field] = sum(map(int, re.findall(rf"test result: .*?\b(\d+) {field}", output)))
    adapters = list(dict.fromkeys(re.findall(r"FORGE_ADAPTER[^\n]+", output)))
    run.lines.extend(adapters)
    validation = bool(re.search(r"Khronos Validation Layer Active|InstanceFlags\([^)]*\bVALIDATION\b", output))
    sync = "VK_VALIDATION_FEATURE_ENABLE_SYNCHRONIZATION_VALIDATION_EXT" in output
    c.update(validation_seen=int(validation), sync_seen=int(sync))
    run.lines.append(f"validation {'active' if validation else 'unconfirmed'}, "
                     f"sync {'active' if sync else 'unconfirmed'}")
    errors = re.findall(r"(?im)^.*(?:VALIDATION \[ERROR|Validation Error:|VUID-).*", output)
    if errors:
        run.lines.append(errors[0][:300])
    # The parity tests identify the pipeline by tag, the probe by WGSL filename.
    compiled: set[str] = set()
    times = []
    for pipeline, value in re.findall(r"(?:(\S+)[ \t]+)?create_compute_pipeline[= ]([\d.]+) ms", output):
        ms = float(value)
        label = ""
        if pipeline and 55000 <= ms <= 65000:
            compiled.add(pipeline)
            label = " (cold compile)"
        elif pipeline in compiled and 34 <= ms < 36:
            label = " (driver shader-cache hit)"
        times.append(f"{ms:.1f}{label}")
    if times:
        run.lines.append("create_compute_pipeline ms: " + ", ".join(times))
    for field, pattern in (("hdr_rmse", r"hdr_rmse=([\d.eE+-]+)"), ("Mrays/s", r"([\d.]+) Mrays/s")):
        values = re.findall(pattern, output)
        if values:
            run.lines.append(field + ": " + ", ".join(values))
    hashes: dict[str, dict[str, str]] = {}
    consistent = True
    for backend, frame, value in re.findall(r"(?m)^(cpu|compute|hardware) (\w+) hdr_fnv1a64=([a-fA-F0-9]+)", output):
        frames = hashes.setdefault(backend, {})
        if frame in frames and frames[frame] != value:
            consistent = False
        frames[frame] = value
    for backend, frames in hashes.items():
        run.lines.append(backend + " hdr_fnv1a64 " + " ".join(f"{k}={v}" for k, v in frames.items()))
    summary = f"rc={rc}, {c['passed']} passed, {c['failed']} failed, {wall:.2f}s, peak {c['max_rss_kb']} KB"
    if signals:
        summary += f", signal {c['signal']}"
    if not run.failure and not c["failed"]:
        if consistent and len(hashes) > 1 and all(frames == next(iter(hashes.values())) for frames in hashes.values()):
            summary += " | frame hashes match"
        elif c["passed"] and ("compute_rt_" in output or "hdr_rmse=" in output):
            summary += " | parity within tolerance"
    return run.finish(summary)


@header("Test counts, first nonzero rc, signal, peak RSS in KB, summed timed wall_ms, validation/sync "
        "evidence and guard kills. Key lines show adapter, compile times, RMSE, throughput and frame hashes.",
        covers=("nvidia-smi", "/usr/bin/time", "timeout", "cargo build", "cargo test", "flock"),
        worktree="Forge checkout.", cargo_target_dir="Cargo target, relative to the checkout or absolute.",
        mode="qualification, probe or parity.", timeout_s="Seconds per step, defaults to 1200/900/1500 by mode.",
        use_lock=LOCK_HELP, lock_path=PATH_HELP, sample="Sample nvidia-smi during runs.",
        memory_guard="Stop this run if RSS exceeds 7000 MiB or available RAM falls below 2500 MiB.",
        recording="Replay a saved log without starting any commands.", cargo="Cargo executable or argv prefix.",
        log_dir=LOG_HELP)
def nvidia_probe(worktree: Location, cargo_target_dir: Location, mode: str = "qualification", *,
                 timeout_s: int | None = None, use_lock: bool = True, lock_path: Location = LOCK,
                 sample: bool = False, memory_guard: bool = False, recording: Location | None = None,
                 cargo: Sequence[str] = ("cargo",), log_dir: Location | None = None) -> ChoreResult:
    """Run NVIDIA qualification, probe or parity, or parse a recording offline."""
    run = Run("nvidia", log_dir)
    if recording is not None:
        try:
            text = Path(recording).expanduser().read_text(encoding="utf-8", errors="replace")
            run.write(text)
            return _parse(run, text)
        except (OSError, ValueError, OverflowError) as exc:
            run.fail("recording", str(exc))
            return run.finish("replay")
    if mode not in _TIMEOUTS:
        run.fail("mode", mode)
        return run.finish("NVIDIA")
    limit = str(_TIMEOUTS[mode] if timeout_s is None else timeout_s)
    root = Path(worktree).expanduser().absolute()
    target = root / Path(cargo_target_dir).expanduser()
    env = _environment(mode, target)
    output = []
    for name, args, extra in _steps(mode, target, [cargo] if isinstance(cargo, str) else cargo):
        cmd = ["timeout", "--kill-after=10", limit, *args]
        if (memory_guard or sample) and name != "build":
            cmd = [sys.executable, "-I", "-B", str(Path(__file__).with_name("_nvidia_watch.py").absolute()),
                   str(int(memory_guard)), str(int(sample)), *cmd]
        proc = run.command(name, locked(["/usr/bin/time", "-v", *cmd], use_lock, lock_path),
                           root, env=env | extra)
        run.write(f"rc={proc.returncode}")
        output.extend([proc.stdout, f"rc={proc.returncode}"])
        if proc.returncode and name == "build":
            break
    return _parse(run, "\n".join(output))


if __name__ == "__main__":
    cli(nvidia_probe)
