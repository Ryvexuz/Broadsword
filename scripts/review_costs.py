"""Summarise what merge-queue reviews cost and caught, from state/queue/*.review, for the retro's cost section.

  python -I scripts/review_costs.py                  every review
  python -I scripts/review_costs.py --since 20261118  reviews whose entry id starts on or after that date (YYYYMMDD)

Coder tokens are not recorded by Broadsword; the orchestrator notes them from each agent's report.
"""
import argparse
import datetime
import math
import pathlib
import re
import subprocess
import sys
from collections import defaultdict


def main_root() -> pathlib.Path:
    """The main checkout, where state/ lives, even when this script runs from a task worktree.
    Exits loudly if it can't be found: a report read from the wrong folder would be silently wrong."""
    here = pathlib.Path(__file__).resolve().parent
    try:
        common = subprocess.run(["git", "-C", str(here), "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SystemExit(f"review_costs: cannot run git to find the main checkout ({e})")
    root = pathlib.Path(common).parent if common else None
    if root is None or not (root / "broadsword.toml").is_file() or not (root / "state" / "queue").is_dir():
        raise SystemExit(f"review_costs: no Broadsword main checkout with state/queue found (git said {common!r})")
    return root


def header(text: str) -> dict:
    out = {}
    for line in text.split("--- raw reviewer output", 1)[0].splitlines():
        if line in ("blocking:", "minor:"):
            break
        k, sep, v = line.partition(": ")
        if sep and not line.startswith(" "):
            out[k.strip()] = v.strip()
    return out


def _date(text):
    if not re.fullmatch(r"[0-9]{8}", text):
        raise argparse.ArgumentTypeError("use YYYYMMDD")
    datetime.datetime.strptime(text, "%Y%m%d")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", type=_date, metavar="YYYYMMDD")
    since = parser.parse_args().since
    root = main_root()
    rows = []
    for f in sorted((root / "state" / "queue").glob("*.review")):
        h = header(f.read_text(encoding="utf-8", errors="replace"))
        entry = h.get("entry", f.stem)
        if since and entry[2:10] < since:
            continue
        if h.get("test_hook") == "true":
            continue  # fake reviewer in tests, not a real call
        rows.append(h)
    if not rows:
        print("no real reviews found")
        return 0
    by = defaultdict(list)
    for h in rows:
        by[h.get("model") or "?"].append(h)
    print(f"{'model':<8} {'reviews':>7} {'pass':>5} {'fail':>5} {'unknown':>7} {'unpriced':>8} {'known $':>9} {'avg known $':>11}")
    for model, attempts in [*sorted(by.items()), ("all", rows)]:
        passed = failed = 0
        prices = []
        for h in attempts:
            verdict = re.fullmatch(r"(PASS|FAIL)(?: \(answer followed the format: yes\))?", h.get("verdict", ""))
            if verdict:
                passed += verdict[1] == "PASS"
                failed += verdict[1] == "FAIL"
            try:
                value = float(h.get("cost_usd", ""))
            except ValueError:
                continue
            if math.isfinite(value) and value >= 0:
                prices.append(value)
        n = len(attempts)
        total = math.fsum(prices)
        amount = f"{total:.4f}" if prices else "n/a"
        average = f"{total / len(prices):.4f}" if prices else "n/a"
        print(f"{model:<8} {n:>7} {passed:>5} {failed:>5} {n-passed-failed:>7} {n-len(prices):>8} {amount:>9} {average:>11}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
