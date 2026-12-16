"""Shared inputs and Markdown output for the local feed."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ._common import Location, Run
from ._ledger import DEFAULT_TARGET

REVIEW = str(Path(DEFAULT_TARGET).parent)


def ledger(target: Location) -> list[dict[str, Any]]:
    with Path(target).expanduser().open(encoding="utf-8") as src:
        return [json.loads(line) for line in src if line.strip()]


def report(run: Run, output: Location, lines: list[str]) -> None:
    text = "\n".join(lines) + "\n"
    run.write(text)
    path = Path(output).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    run.lines.append(str(path))
