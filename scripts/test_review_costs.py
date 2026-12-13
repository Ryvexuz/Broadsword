"""Offline queue review reports against synthetic saved headers."""
import contextlib
import io
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import review_costs


class ReviewCosts(unittest.TestCase):
    def setUp(self):
        scratch = pathlib.Path(__file__).resolve().parents[1] / "scratch"
        scratch.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)
        self.queue = self.root / "state" / "queue"
        self.queue.mkdir(parents=True)

    def review(self, attempt, verdict, price, *, day="20261213", hook="false", model="alpha"):
        entry = f"q-{day}-000000"
        (self.queue / f"{entry}.{attempt}.review").write_text(
            f"entry: {entry}\nattempt: {attempt}\ntest_hook: {hook}\nmodel: {model}\n"
            f"cost_usd: {price}\nverdict: {verdict}\nblocking:\n  cost_usd: 999\nminor:\n"
            "--- raw reviewer output (exactly as printed) ---\nverdict: PASS\ncost_usd: 999\n", encoding="utf-8")

    def report(self, *args):
        out = io.StringIO()
        with mock.patch.object(review_costs, "main_root", return_value=self.root), \
                mock.patch.object(sys, "argv", ["review_costs", *args]), contextlib.redirect_stdout(out):
            self.assertEqual(review_costs.main(), 0)
        return out.getvalue().splitlines()

    def test_attempts_unknown_prices_and_missing_verdict(self):
        self.review(1, "PASS (answer followed the format: yes)", "0.125")
        self.review(2, "FAIL (answer followed the format: yes)", "0.375")
        self.review(3, "PASSING", "unknown")
        self.review(4, "FAIL (answer followed the format: NO)", "nan")
        self.review(5, "PASS", "999", hook="true")
        self.review(6, "PASS", "999", day="20261212")
        lines = self.report("--since", "20261213")
        self.assertEqual(lines[1].split(), ["alpha", "4", "1", "1", "2", "2", "0.5000", "0.2500"])
        self.assertEqual(lines[2].split(), ["all", *lines[1].split()[1:]])
        self.assertIn("unpriced", lines[0])

    def test_no_price_is_distinct_from_zero(self):
        for i, price in enumerate(("-1", "inf", "unknown", "", "garbage")):
            self.review(i + 1, "FAIL", price)
        self.review(6, "PASS", "0", model="beta")
        lines = self.report()
        self.assertEqual(lines[1].split(), ["alpha", "5", "0", "5", "0", "5", "n/a", "n/a"])
        self.assertEqual(lines[2].split(), ["beta", "1", "1", "0", "0", "0", "0.0000", "0.0000"])
        self.assertEqual(lines[3].split(), ["all", "6", "1", "5", "0", "5", "0.0000", "0.0000"])

    def test_invalid_dates_fail_before_reading_reviews(self):
        for args in (("--since",), ("--since", "20260229"), ("--since", "2026-02-01")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                self.report(*args)
            self.assertEqual(exc.exception.code, 2)

    def test_empty_and_hook_only(self):
        self.review(1, "PASS", "12", hook="true")
        self.assertEqual(self.report(), ["no real reviews found"])
