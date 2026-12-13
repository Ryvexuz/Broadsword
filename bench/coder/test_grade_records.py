"""Validate the grade used by both run termination and the score table."""
import importlib.util
import json
import pathlib
import tempfile
import unittest


def module(name):
    path = pathlib.Path(__file__).resolve().with_name(name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


run, score = module("run"), module("score")


class Records(unittest.TestCase):
    def test_pass_requires_a_complete_consistent_grade(self):
        row = dict(graded=True, compiles=True, total=3, passed=3, pass_at=2, attempts_made=2)
        self.assertTrue(run.fully_passed(row))
        self.assertEqual(score.pass_at(row), 2)
        for change in (dict(graded=False), dict(compiles=False), dict(passed=2), dict(passed=4),
                       dict(total=0, passed=0), dict(total=True, passed=True), dict(call_failed=True),
                       dict(total=-1, passed=-1), dict(format_failure=True), dict(is_error=True)):
            with self.subTest(change=change):
                self.assertFalse(run.fully_passed(row | change))
                self.assertIsNone(score.pass_at(row | change))

    def test_regrade_rejects_stale_files_before_resolving_a_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            path = root / "submission.json"
            path.with_suffix(".rs").write_text("// stale", encoding="utf-8")
            for key in ("is_error", "call_failed", "format_failure"):
                data = json.dumps({key: True, "task": "not-a-real-task"})
                path.write_text(data, encoding="utf-8")
                with self.assertRaisesRegex(SystemExit, "no result with a saved"):
                    run.regrade(root)
                self.assertEqual(path.read_text(encoding="utf-8"), data)
