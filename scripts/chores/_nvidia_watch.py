"""Optional Linux monitor for a single GNU timeout process and its descendants."""
from pathlib import Path
import re
import subprocess
import sys
import time


def _rss(pid: int) -> int:
    root = Path(f"/proc/{pid}")
    try:
        match = re.search(r"VmRSS:\s+(\d+)", (root / "status").read_text())
        children = (root / f"task/{pid}/children").read_text().split()
    except (FileNotFoundError, ProcessLookupError):
        return 0
    return int(match[1] if match else 0) + sum(_rss(int(p)) for p in children)


def watch(guard: bool, sample: bool, command: list[str]) -> int:
    next_sample = 0.0
    # GNU timeout owns its process group and forwards TERM to that group.
    with subprocess.Popen(command) as proc:
        while proc.poll() is None:
            if guard:
                available = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1])
                rss = _rss(proc.pid)
                if rss > 7000 * 1024 or available < 2500 * 1024:
                    print(f"GUARD KILL pid={proc.pid} rss={rss // 1024} avail={available // 1024}", flush=True)
                    proc.terminate()
                    break
            if sample and time.monotonic() >= next_sample:
                try:
                    subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used",
                                    "--format=csv,noheader"], timeout=3)
                except (OSError, subprocess.TimeoutExpired) as exc:
                    print(f"nvidia-smi: {exc}", flush=True)
                next_sample = time.monotonic() + 10
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        rc = proc.wait()
    if rc < 0:
        print(f"Command terminated by signal {-rc}")
        return 128 - rc
    return rc


if __name__ == "__main__":
    sys.exit(watch(sys.argv[1] == "1", sys.argv[2] == "1", sys.argv[3:]))
