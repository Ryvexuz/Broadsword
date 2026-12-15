"""Callable Broadsword chores. Load modules lazily for python -m entry points."""
from importlib import import_module
from ._common import Chore, ChoreResult

_MODULE = {"usage_log": "usage", "usage_scan": "usage",
           "check_suite": "suite", "pre_push_report": "suite", "sdk_build": "sdk",
           "safe_commit_push": "publish", "review_run": "review", "ci_status": "ci"}
__all__ = ["ChoreResult", *_MODULE]


def __getattr__(name: str) -> Chore:
    if name not in _MODULE:
        raise AttributeError(name)
    return getattr(import_module("." + _MODULE[name], __name__), name)
