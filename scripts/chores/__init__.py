"""Callable Broadsword chores. Load modules lazily for python -m entry points."""
from typing import TYPE_CHECKING
from ._common import Chore, ChoreResult

if TYPE_CHECKING:
    from .api import *

NAMES = ("usage_log", "usage_scan", "log_job", "backfill", "check_suite", "pre_push_report", "sdk_build",
         "safe_commit_push", "review_run", "ci_status", "merge_main", "nvidia_probe", "scratch_clean")
         "safe_commit_push", "review_run", "ci_status", "bs_cargo", "bs_lock", "lock_stats")
__all__ = ["ChoreResult", *NAMES]


def __getattr__(name: str) -> Chore:
    if name not in NAMES:
        raise AttributeError(name)
    from . import api
    return getattr(api, name)
