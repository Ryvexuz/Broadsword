"""Callable Broadsword chores. Load modules lazily for python -m entry points."""
from typing import TYPE_CHECKING
from ._common import Chore, ChoreResult

if TYPE_CHECKING:
    from .api import *

NAMES = ("usage_log", "usage_scan", "log_job", "backfill", "check_suite", "pre_push_report", "sdk_build",
         "safe_commit_push", "review_run", "ci_status", "merge_main", "nvidia_probe",
         "scratch_clean", "bs_cargo", "bs_lock", "lock_stats", "make_review_packet", "find_repeats",
         "scoreboard", "swarm_breakdown", "test_failure_summary", "ppm_accounting", "run_ppm_benchmark",
         "wait_for", "bs_code", "verify", "handoff_write", "handoff_read")
__all__ = ["ChoreResult", *NAMES]


def __getattr__(name: str) -> Chore:
    if name not in NAMES:
        raise AttributeError(name)
    from . import api
    return getattr(api, name)


def isolated(tests):
    """Keep discovery and its child CLIs off the operator's usage ledger."""
    import os
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from unittest import TestSuite
    from unittest.mock import patch

    class ChoreSuite(TestSuite):
        def run(self, result, debug=False):
            with TemporaryDirectory() as directory:
                with patch.dict(os.environ, BS_USAGE_LOG=str(Path(directory) / "usage.jsonl")):
                    return super().run(result, debug)

    return ChoreSuite(tests)


def load_tests(loader, tests, pattern):
    # `discover -s scripts/chores` without `-t scripts` skips this hook;
    # _discover.adopt applies the same isolation per test module instead.
    from pathlib import Path
    discovered = loader.discover(str(Path(__file__).parent), pattern=pattern or "test*.py")
    return isolated([tests, discovered])
