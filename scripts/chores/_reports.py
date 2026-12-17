"""Shared inputs and Markdown output for the local feed."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ._common import Location, Run
from ._ledger import DEFAULT_TARGET
from .usage import ledger_path

REVIEW = str(Path(DEFAULT_TARGET).parent)


def fold(value: Any) -> str:
    """Grouping key for agent names, job IDs and chore types written with mixed case."""
    return str(value or "").casefold()


class Folded(dict):
    """Groups keyed by fold(); each keeps the first spelling seen for display."""

    def __init__(self) -> None:
        super().__init__()
        self.names: dict[str, str] = {}

    def add(self, key: Any, item: Any) -> None:
        folded = fold(key)
        self.names.setdefault(folded, str(key or ""))
        self.setdefault(folded, []).append(item)

    def shown(self) -> dict[str, Any]:
        return {self.names[k]: v for k, v in self.items()}


def ledger(run: Run, target: Location | None) -> list[dict[str, Any]]:
    path = ledger_path(target)
    rows = []
    with path.open("rb") as src:
        for number, line in enumerate(src, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("expected a JSON object")
                rows.append(row)
            except ValueError as exc:
                # A writer may still be appending the final row.
                run.write(f"Skipped {path} line {number} ({exc})")
                run.counts["malformed"] = run.counts.get("malformed", 0) + 1
    return rows


def report(run: Run, output: Location, lines: list[str]) -> None:
    text = "\n".join(lines) + "\n"
    run.write(text)
    path = Path(output).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    run.lines.append(str(path))
