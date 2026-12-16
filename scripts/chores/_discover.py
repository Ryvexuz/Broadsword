"""Let `python3 -I -B -m unittest discover -s scripts/chores` import the tests.

Without `-t scripts`, unittest makes scripts/chores its top level and imports
each test file as a plain module (`test_locks`, not `chores.test_locks`), so
the relative imports have no parent package. A test module imported that way
calls adopt() first. adopt() does what `-t scripts` would: it puts scripts on
sys.path, gives the module the spec of its package twin so relative imports
resolve inside the real chores package, and runs its tests under the package's
usage ledger isolation (see load_tests in __init__.py). Only ever imported as
a top-level module, never as part of the package.
"""
import importlib
import importlib.util
from pathlib import Path
import sys
from typing import Any

RIGHT = "python3 -I -B -m unittest discover -s scripts/chores -t scripts"


def adopt(module: dict[str, Any]) -> None:
    here = Path(module["__file__"]).resolve()
    top, package = str(here.parents[1]), here.parent.name
    if top not in sys.path:
        sys.path.insert(0, top)
    try:
        chores = importlib.import_module(package)
        spec = importlib.util.find_spec(f"{package}.{here.stem}")
    except ImportError as exc:
        raise ImportError(f"cannot import {here.name} inside package {package!r} ({exc}). Run: {RIGHT}") from exc
    if spec is None or spec.origin is None or Path(spec.origin).resolve() != here:
        raise ImportError(f"{package!r} on sys.path is not {here.parent}. Run: {RIGHT}")
    module.update(__package__=package, __spec__=spec,
                  load_tests=lambda loader, tests, pattern: chores.isolated(tests))
