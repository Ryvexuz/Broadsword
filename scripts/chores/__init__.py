"""Callable Broadsword chores. Load modules lazily for python -m entry points."""
from importlib import import_module
from types import ModuleType
from typing import TYPE_CHECKING
from ._common import Chore, ChoreResult

if TYPE_CHECKING:
    from .api import *

NAMES = ("usage_log", "usage_scan", "log_job", "backfill", "check_suite", "pre_push_report", "sdk_build",
         "safe_commit_push", "review_run", "ci_status", "merge_main", "nvidia_probe", "scratch_clean")
__all__ = ["ChoreResult", *NAMES]


def __getattr__(name: str) -> Chore | ModuleType:
    if name != "api" and name not in NAMES:
        raise AttributeError(name)
    api = import_module(".api", __name__)
    from .merge import merge_main
    from .nvidia import nvidia_probe
    from .scratch import scratch_clean
    api.merge_main = merge_main
    api.nvidia_probe = nvidia_probe
    api.scratch_clean = scratch_clean
    return api if name == "api" else getattr(api, name)
