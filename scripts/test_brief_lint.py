"""Tests for scripts/brief_lint.py: one test per rule shown failing, plus passing and CLI cases.

  python -I -B scripts/test_brief_lint.py -v
"""
import sys

sys.dont_write_bytecode = True

import contextlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = pathlib.Path(os.environ.get("BRIEF_LINT_UNDER_TEST", str(HERE / "brief_lint.py")))
spec = importlib.util.spec_from_file_location("brief_lint", SCRIPT)
bl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bl)

LIMITS = (30, 8, 2, 10)  # lines, bullets, files, done-check lines excluded from the line count

GOOD = """# Brief: small task

**Board:**
- Title: `t: small`
- Claims: `scripts/a.py` (new), `scripts/test_a.py` (new)

**Requirements:**
- does one thing
- does another thing

**Done check:**
1. `python -I scripts/test_a.py` shows OK.
2. `broadsword test crash-sim --task <id>` -> `test: ok`.
"""


def lint(text):
    return {r: (ok, msg) for r, ok, msg in bl.lint(text, *LIMITS)}


def run_cli(args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = bl.main(args)
    return code, out.getvalue(), err.getvalue()


class Rules(unittest.TestCase):
    def test_good_brief_passes_every_rule(self):
        res = lint(GOOD)
        self.assertEqual(set(res), {"lines", "bullets", "files", "donecheck"})
        for rule, (ok, msg) in res.items():
            self.assertTrue(ok, f"{rule}: {msg}")

    def test_lines_rule_fails_over_limit(self):
        filler = "".join(f"filler line {i}\n" for i in range(40))
        res = lint(GOOD.replace("**Requirements:**", filler + "**Requirements:**"))
        self.assertFalse(res["lines"][0])
        self.assertIn("non-blank lines", res["lines"][1])

    def test_lines_rule_ignores_a_short_done_check_block(self):
        # a done check of about 10 lines on top of GOOD's 8 other lines still passes the line count
        long_done = GOOD + "".join(f"{i}. `python -I x{i}.py`\n" for i in range(3, 11))
        res = lint(long_done)
        self.assertTrue(res["lines"][0], res["lines"][1])
        self.assertTrue(res["donecheck"][0], res["donecheck"][1])

    def test_bullets_rule_fails_over_limit(self):
        many = "".join(f"- requirement {i}\n" for i in range(9))
        res = lint(GOOD.replace("- does one thing\n- does another thing\n", many))
        self.assertFalse(res["bullets"][0])
        self.assertIn("10 requirement bullets", res["bullets"][1])  # 9 + the Board title bullet

    def test_bullets_rule_allows_exactly_the_limit_and_skips_nested(self):
        seven = "".join(f"- requirement {i}\n  - nested {i}\n" for i in range(7))  # + the Board title bullet = 8
        res = lint(GOOD.replace("- does one thing\n- does another thing\n", seven))
        self.assertTrue(res["bullets"][0], res["bullets"][1])

    def test_files_rule_fails_with_three_files_and_no_reason(self):
        res = lint(GOOD.replace("`scripts/test_a.py` (new)",
                                "`scripts/test_a.py` (new), `docs/A.md` (new)"))
        self.assertFalse(res["files"][0])
        self.assertIn("no reason stated", res["files"][1])

    def test_files_rule_accepts_three_files_with_a_reason(self):
        res = lint(GOOD.replace("`scripts/test_a.py` (new)",
                                "`scripts/test_a.py` (new), `docs/A.md` (new); reason: docs ship with it"))
        self.assertTrue(res["files"][0], res["files"][1])

    def test_files_rule_fails_closed_without_a_claims_line(self):
        res = lint(GOOD.replace("- Claims: `scripts/a.py` (new), `scripts/test_a.py` (new)\n", ""))
        self.assertFalse(res["files"][0])
        self.assertIn("no Claims line", res["files"][1])

    def test_donecheck_rule_fails_when_missing(self):
        res = lint(GOOD.split("**Done check:**")[0])
        self.assertFalse(res["donecheck"][0])
        self.assertIn("no Done check", res["donecheck"][1])

    def test_donecheck_rule_fails_when_an_item_is_not_a_command(self):
        res = lint(GOOD + "3. Real run without `--push`, output pasted.\n")
        self.assertFalse(res["donecheck"][0])
        self.assertIn("1 of 3", res["donecheck"][1])

    def test_donecheck_rule_fails_when_section_has_no_items(self):
        res = lint(GOOD.split("**Done check:**")[0] + "**Done check:**\n\nit works\n")
        self.assertFalse(res["donecheck"][0])
        self.assertIn("no items", res["donecheck"][1])

    def test_donecheck_inline_command_passes(self):
        text = "- Claim: `a.py`\n- Requirements: do it\n- Done check: `python -I scripts/test_a.py` passes\n"
        res = lint(text)
        self.assertTrue(res["donecheck"][0], res["donecheck"][1])
        self.assertTrue(res["files"][0], res["files"][1])

    def test_exe_path_command_is_a_command(self):
        self.assertTrue(bl.is_command("build/bin/broadsword.exe check x"))
        self.assertFalse(bl.is_command("OK"))
        self.assertFalse(bl.is_command("--push"))


HEAD = "# Brief: x\n\n- Claims: `scripts/a.py` (new)\n\n"
DONE = "\n**Done check:**\n1. `python -I scripts/test_a.py` shows OK.\n"
TWENTY = "".join(f"- requirement {i}\n" for i in range(20))
CLAIMS_GOOD = "- Claims: `scripts/a.py` (new), `scripts/test_a.py` (new)"


class Bypasses(unittest.TestCase):
    """One test per bypass found in review q-20261120-034119 (each failed before the fix)."""

    def test_requirements_heading_forms_are_all_counted(self):
        for heading in ("Requirements:", "## Requirements", "**Requirements**", "**Requirements:**",
                        "### Requirements:", "- Requirements:"):
            res = lint(HEAD + heading + "\n" + TWENTY + DONE)
            self.assertFalse(res["bullets"][0], f"{heading!r}: {res['bullets'][1]}")
            self.assertIn("requirement bullets", res["bullets"][1], heading)
            self.assertTrue(res["bullets"][1].startswith("20 "), f"{heading!r}: {res['bullets'][1]}")

    def test_bullets_without_a_requirements_heading_is_an_error_not_zero(self):
        res = lint(HEAD + "**What to build**\n" + TWENTY + DONE)
        self.assertFalse(res["bullets"][0])
        self.assertIn("no Requirements section", res["bullets"][1])

    def test_a_bullet_that_starts_with_a_listed_word_does_not_end_requirements(self):
        res = lint(HEAD + "**Requirements:**\n- Order: lint first\n" + TWENTY + DONE)
        self.assertFalse(res["bullets"][0])
        self.assertTrue(res["bullets"][1].startswith("21 "), res["bullets"][1])

    def test_a_real_bold_header_does_end_requirements(self):
        # The header still ends the section (round-1 rule); its bullets are counted anyway (round 2).
        res = lint(HEAD + "**Requirements:**\n- one\n- two\n**Notes:**\n- three\n- four\n" + DONE)
        self.assertTrue(res["bullets"][0], res["bullets"][1])
        self.assertTrue(res["bullets"][1].startswith("4 "), res["bullets"][1])

    def test_bullets_under_an_also_section_count_toward_the_limit(self):
        nine = "".join(f"- extra {i}\n" for i in range(9))
        res = lint(HEAD + "**Requirements:**\n- one\n**Also:**\n" + nine + DONE)
        self.assertFalse(res["bullets"][0], res["bullets"][1])
        self.assertTrue(res["bullets"][1].startswith("10 "), res["bullets"][1])

    def test_paths_after_a_bold_line_following_claims_are_counted(self):
        res = lint(HEAD + "**Also:**\n- `scripts/b.py`\n- `docs/c.md`\n" + DONE)
        self.assertFalse(res["files"][0], res["files"][1])
        self.assertTrue(res["files"][1].startswith("3 "), res["files"][1])

    def test_long_done_check_prose_cannot_hide_lines(self):
        res = lint(GOOD + "".join(f"prose line {i}\n" for i in range(200)))
        self.assertFalse(res["lines"][0], res["lines"][1])

    def test_unlisted_header_such_as_notes_counts_toward_the_lines(self):
        res = lint(GOOD + "**Notes:**\n" + "".join(f"note line {i}\n" for i in range(200)))
        self.assertFalse(res["lines"][0], res["lines"][1])

    def test_a_heading_ends_the_done_check_so_later_prose_counts(self):
        res = lint(GOOD + "## Background\n" + "".join(f"background {i}\n" for i in range(40)))
        self.assertFalse(res["lines"][0], res["lines"][1])

    def test_unbackticked_claims_are_counted(self):
        res = lint(GOOD.replace(CLAIMS_GOOD, "- Claims: scripts/a.py, scripts/b.py, docs/c.md"))
        self.assertFalse(res["files"][0])
        self.assertTrue(res["files"][1].startswith("3 "), res["files"][1])

    def test_several_paths_in_one_span_count_separately(self):
        res = lint(GOOD.replace(CLAIMS_GOOD, "- Claims: `scripts/a.py scripts/b.py docs/c.md`"))
        self.assertFalse(res["files"][0])
        self.assertTrue(res["files"][1].startswith("3 "), res["files"][1])

    def test_paths_listed_as_bullets_under_a_claims_header_are_counted(self):
        text = (HEAD.replace("- Claims: `scripts/a.py` (new)", "**Claims:**\n- scripts/a.py\n- b/c.rs\n- d/e.md")
                + "**Requirements:**\n- x\n" + DONE)
        res = lint(text)
        self.assertFalse(res["files"][0])
        self.assertTrue(res["files"][1].startswith("3 "), res["files"][1])

    def test_a_reason_is_still_accepted_with_unbackticked_paths(self):
        res = lint(GOOD.replace(CLAIMS_GOOD,
                                "- Claims: scripts/a.py, scripts/b.py, docs/c.md; reason: docs ship with it"))
        self.assertTrue(res["files"][0], res["files"][1])

    def test_a_path_named_reason_is_not_a_stated_reason(self):
        res = lint(GOOD.replace(CLAIMS_GOOD, "- Claims: scripts/reasons.py, scripts/b.py, docs/because.md"))
        self.assertFalse(res["files"][0], res["files"][1])

    def test_a_done_check_over_the_cap_counts_only_its_excess(self):
        # 8 other lines + a 41-line done check: 31 lines beyond the cap of 10 are counted, 39 > 30
        text = GOOD + "".join(f"{i}. `python -I x{i}.py`\n" for i in range(3, 41))
        res = lint(text)
        self.assertFalse(res["lines"][0], res["lines"][1])


class HiddenBullets(unittest.TestCase):
    def test_bullets_after_a_claims_line_are_counted(self):
        many = "".join(f"- req {i}\n" for i in range(20))
        text = "Requirements:\n- one\nClaims: a.py\n" + many + "Done check: `python t.py`\n"
        res = lint(text)
        self.assertFalse(res["bullets"][0], res["bullets"][1])

    def test_a_path_bullet_under_claims_is_not_a_requirement_bullet(self):
        text = "Requirements:\n- one\nClaims:\n" + "- a/b.py\n" * 9 + "Done check: `python t.py`\n"
        res = lint(text)
        self.assertTrue(res["bullets"][0], res["bullets"][1])

    def test_bullets_before_the_first_section_are_counted(self):
        many = "".join(f"- req {i}\n" for i in range(20))
        text = many + "Requirements:\n- one\nClaims: a.py\nDone check: `python t.py`\n"
        res = lint(text)
        self.assertFalse(res["bullets"][0], res["bullets"][1])


class SecondDoneCheck(unittest.TestCase):
    def test_more_than_one_done_check_section_is_an_error(self):
        many = "".join(f"- req {i}\n" for i in range(20))
        text = "Requirements:\n- one\nClaims: a.py\nDone check: `python t.py`\nDone check:\n" + many
        res = lint(text)
        self.assertFalse(res["donecheck"][0], res["donecheck"][1])
        self.assertIn("more than one Done check section", res["donecheck"][1])


def gaps(text, root=None):
    return [(r, lv, m) for r, lv, m in bl.claim_gaps(text, root)]


def brief(claims, req, done="`python -I scripts/test_a.py` shows OK.", extra=""):
    return (f"# Brief: x\n\n**Board:**\n- Claims: {claims}\n\n**Requirements:**\n{req}\n\n"
            f"**Done check:**\n1. {done}\n{extra}")


class HotFileRule(unittest.TestCase):
    """R6 (t-20261122-050730): a whole-file claim on a hot shared file needs a Hot file: line."""

    REQ = "- change the thing"
    REASON = "Hot file: the change is one function and cannot be split by key"

    def levels(self, text):
        return {(r, lv) for r, lv, _ in gaps(text)}

    def test_queue_rs_whole_file_fails_and_names_the_file(self):
        g = gaps(brief("`crates/broadsword/src/queue.rs`", self.REQ))
        self.assertIn(("R6", "FAIL"), {(r, lv) for r, lv, _ in g})
        msg = " ".join(m for r, _, m in g if r == "R6")
        self.assertIn("crates/broadsword/src/queue.rs", msg)
        self.assertIn("claim a #key", msg)
        self.assertIn("split the brief", msg)
        self.assertIn("Hot file:", msg)

    def test_queue_rs_with_hot_file_line_passes(self):
        text = brief("`crates/broadsword/src/queue.rs`", self.REQ, extra=self.REASON + "\n")
        self.assertNotIn(("R6", "FAIL"), self.levels(text))

    def test_short_hot_file_reason_still_fails(self):
        text = brief("`crates/broadsword/src/queue.rs`", self.REQ, extra="Hot file: because\n")
        self.assertIn(("R6", "FAIL"), self.levels(text))

    def test_toml_with_key_passes_and_whole_fails(self):
        self.assertNotIn(("R6", "FAIL"), self.levels(brief("`broadsword.toml#review_parallel`", self.REQ)))
        self.assertIn(("R6", "FAIL"), self.levels(brief("`broadsword.toml`", self.REQ)))

    def test_config_rs_and_support_mod_with_key_pass(self):
        for f in ("crates/broadsword/src/config.rs", "crates/broadsword/tests/support/mod.rs"):
            self.assertNotIn(("R6", "FAIL"), self.levels(brief(f"`{f}#k`", self.REQ)), f)
            self.assertIn(("R6", "FAIL"), self.levels(brief(f"`{f}`", self.REQ)), f)

    def test_queue_files_fail_even_with_a_key(self):
        self.assertIn(("R6", "FAIL"), self.levels(brief("`crates/broadsword/tests/queue.rs#x`", self.REQ)))

    def test_non_hot_claim_is_clean(self):
        self.assertNotIn(("R6", "FAIL"), self.levels(brief("`scripts/a.py`", self.REQ)))


class ReportClaimRules(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="test_brief_report_"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / "broadsword.toml").write_text("hotspot_lines = 3\n", encoding="utf-8")
        (self.root / "state").mkdir()

    def report(self, rows):
        (self.root / "state/hotspots.tsv").write_text(
            "project\tpath\tlines\tcommits\tclaims\twaited_tasks\twait_hours\tflag\n"
            + "".join(f"broadsword\t{path}\t4\t0\t0\t0\t0\t{flag}\n"
                      for path, flag in rows), encoding="utf-8")

    def check(self, claim, extra=""):
        return bl.claim_gaps(brief(claim, "- change the thing", extra=extra), str(self.root))

    def test_report_flags_require_reason_and_accept_split_first(self):
        for flag in ("split", "hot"):
            with self.subTest(flag=flag):
                self.report([("scripts/large.py", flag)])
                self.assertIn(("R6", "FAIL"), {(r, lv) for r, lv, _ in self.check("`scripts/large.py`")})
                for extra in ("Split first: t-20261123-224420\n",
                              HotFileRule.REASON + "\n"):
                    self.assertEqual(self.check("`scripts/large.py`", extra), [])
                self.assertIn(("R6", "FAIL"),
                              {(r, lv) for r, lv, _ in self.check("`scripts/large.py#key`")})
                self.assertEqual(self.check("`scripts/large.py#key`",
                                            "Split first: t-20261123-224420\n"), [])
        self.report([("scripts/large.py", "")])
        self.assertEqual(self.check("`scripts/large.py`"), [])

    def test_report_does_not_override_original_hot_rules(self):
        self.report([(path, "split") for path in bl.HOT])
        self.assertEqual(self.check("`broadsword.toml#key`"), [])
        result = self.check("`crates/broadsword/src/queue.rs#key`",
                            "Split first: t-20261123-224420\n")
        self.assertIn(("R6", "FAIL"), {(r, lv) for r, lv, _ in result})

    def test_missing_and_unreadable_report_keep_old_result(self):
        for unreadable in (False, True):
            if unreadable:
                (self.root / "state/hotspots.tsv").mkdir()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(self.check("`scripts/large.py`"), [])
            self.assertEqual(out.getvalue(), "hotspots: no report\n")

    def test_folder_claims_fail_but_individual_files_pass(self):
        for path in ("src", "tests", "src/", "tests///", "crates/broadsword/src",
                     "crates/broadsword/tests", "crates/broadsword/tests/",
                     "crates\\broadsword\\tests\\"):
            with self.subTest(path=path):
                result = self.check(f"`{path}`")
                self.assertIn(("R7", "FAIL"), {(r, lv) for r, lv, _ in result})
                self.assertIn("covers a whole src/ or tests/ folder; claim the files",
                              " ".join(m for _, _, m in result))
        self.assertEqual(self.check("`crates/broadsword/tests/tasks.rs`"), [])

    def test_bare_src_or_tests_word_in_prose_is_not_a_folder_claim(self):
        for line in ("scripts/x.py (plus the tests)", "scripts/x.py (and the src)",
                     "scripts/x.py, plus the tests", "scripts/x.py; see src for context"):
            with self.subTest(line=line):
                self.assertEqual(self.check(line), [])

    def test_bare_folder_claim_items_still_fail(self):
        for line in ("scripts/x.py, tests", "scripts/x.py, src (folder)", "tests, scripts/x.py",
                     "scripts/x.py, `tests`"):
            with self.subTest(line=line):
                self.assertIn(("R7", "FAIL"), {(r, lv) for r, lv, _ in self.check(line)})

    def test_size_warning_is_advisory_and_strictly_over_setting(self):
        self.report([])
        for count in (2, 3, 4):
            with self.subTest(count=count):
                (self.root / "large.py").write_text("x\n" * count, encoding="utf-8")
                result = self.check("`large.py`")
                expected = [] if count <= 3 else [
                    ("R8", "WARN", "warning: large.py has 4 lines; "
                     "put new code in a new module (PLAN.md R4)")]
                self.assertEqual(result, expected)
        self.assertEqual(self.check("`large.py#key`"), expected)

    def test_invalid_size_setting_is_reported(self):
        for value in ("0", "-1", "true", "inf", '"3"'):
            (self.root / "broadsword.toml").write_text(
                f"hotspot_lines = {value}\n", encoding="utf-8")
            result = self.check("`large.py`")
            self.assertTrue(any(r == "R8" and "hotspot_lines" in msg for r, _, msg in result))


class ClaimGapRules(unittest.TestCase):
    """R1-R5: one test per rule, each shown failing before the rule existed."""

    def levels(self, text, root=None):
        return {(r, lv) for r, lv, _ in gaps(text, root)}

    def test_clean_brief_has_no_gap(self):
        self.assertEqual(gaps(GOOD), [])

    def test_r1_path_in_requirements_not_claimed_fails(self):
        g = gaps(brief("`src/jobs.rs`", "- add an empty `src/jobs/graph.rs`"))
        self.assertIn(("R1", "FAIL"), {(r, lv) for r, lv, _ in g})
        self.assertIn("src/jobs/graph.rs", " ".join(m for _, _, m in g))

    def test_r1_prefix_and_basename_cover(self):
        text = brief("`src/` (folder), `crates/x/tests/y.rs`", "- edit `src/a/b.rs` and `y.rs`")
        self.assertEqual({(r, lv) for r, lv, _ in gaps(text)}, {("R7", "FAIL")})

    def test_r1_folder_is_not_covered_by_a_file_inside_it(self):
        text = brief("`src/jobs/mod.rs`", "- add the stubs under `src/jobs/`")
        self.assertIn(("R1", "FAIL"), self.levels(text))
        self.assertEqual(gaps(brief("`src/jobs/`", "- add the stubs under `src/jobs/`")), [])
        self.assertEqual({(r, lv) for r, lv, _ in
                          gaps(brief("`src/`", "- add the stubs under `src/jobs/`"))},
                         {("R7", "FAIL")})

    def test_r1_a_path_with_a_folder_is_not_covered_by_a_longer_claim_ending_the_same_way(self):
        self.assertIn(("R1", "FAIL"), self.levels(brief("`crates/x/src/jobs.rs`", "- edit `src/jobs.rs`")))

    def test_r1_text_after_a_parenthesised_other_task_marker_is_still_checked(self):
        req = "- Update the mod list (n20-47 updates `ROADMAP.md`) and add `src/jobs/graph.rs`"
        g = gaps(brief("`src/jobs.rs`", req))
        self.assertIn(("R1", "FAIL"), {(r, lv) for r, lv, _ in g})
        self.assertIn("src/jobs/graph.rs", g[0][2])
        self.assertNotIn("ROADMAP", g[0][2])

    def test_r1_other_task_clause_and_other_repo_paths_are_skipped(self):
        req = "- n20-47 copies a summary into Broadsword's `docs/nodes/x.md` and updates `ROADMAP.md`"
        self.assertEqual(gaps(brief("`src/a.rs`", req)), [])

    def test_r1_bare_reference_names_and_prose_slashes_are_skipped(self):
        self.assertEqual(gaps(brief("`src/a.rs`", "- see AGENTS.md; save/load round trip; `queue.lock`")), [])

    def test_r1_done_check_command_paths_are_reads_not_edits(self):
        self.assertEqual(gaps(brief("`src/a.rs`", "- x", done="`git check-attr -a tests/data/f.save` ok")), [])

    def test_r1_docs_or_output_folder_only_warns(self):
        self.assertEqual(self.levels(brief("`src/a.rs`", "- results saved in `state/out/`")), {("R1", "WARN")})

    def test_r1c_claim_instruction_in_a_note_fails(self):
        text = brief("`src/a.rs`", "- x") + "\n## Orchestrator note\nClaim src/collide.rs and src/main.rs here.\n"
        g = gaps(text)
        self.assertIn(("R1c", "FAIL"), {(r, lv) for r, lv, _ in g})
        self.assertIn("src/collide.rs", g[0][2])
        ok = text.replace("`src/a.rs`", "`src/a.rs`, `src/collide.rs`, `src/main.rs`")
        self.assertEqual(gaps(ok), [])

    def test_r1b_bench_example_without_examples_claim_warns(self):
        text = brief("`src/a.rs`", "- measured in a bench example, not a test")
        self.assertEqual(self.levels(text), {("R1b", "WARN")})
        self.assertEqual(gaps(text.replace("`src/a.rs`", "`src/a.rs`, `examples/b.rs`")), [])

    def test_r2_pub_mod_without_stub_fails(self):
        g = self.levels(brief("`src/jobs.rs`", "- leave `pub mod graph;` declared"))
        self.assertIn(("R2", "FAIL"), g)
        self.assertNotIn(("R2", "FAIL"), self.levels(brief("`src/jobs.rs`, `src/jobs/graph.rs`",
                                                          "- leave `pub mod graph;` declared")))

    def test_r2_submodule_names_need_stubs(self):
        req = "- leave a `binary` and a `migrate` submodule declared empty in `serial.rs`"
        g = gaps(brief("`src/serial.rs`", req))
        self.assertIn("binary, migrate", " ".join(m for r, _, m in g if r == "R2"))
        self.assertNotIn("R2", {r for r, _, _ in gaps(brief("`src/serial.rs`, `src/serial/binary.rs`, "
                                                            "`src/serial/migrate/mod.rs`", req))})

    def test_r3_new_flag_without_tools_rs_fails_and_plain_flag_warns(self):
        claims = "`crates/broadsword/src/jobs.rs`"
        self.assertEqual(self.levels(brief(claims, "- adds a new flag `--per-project` to queue run")),
                         {("R3", "FAIL")})
        self.assertEqual(self.levels(brief(claims, "- `recover --abandon <id>` is refused")), {("R3", "WARN")})
        self.assertEqual(gaps(brief(claims + ", `crates/broadsword/src/tools.rs`",
                                    "- adds a new flag `--per-project`")), [])
        self.assertEqual(gaps(brief("`src/a.rs`", "- adds a new flag `--x`")), [])  # not a broadsword brief

    def _parser_repo(self, source):
        d = pathlib.Path(tempfile.mkdtemp(prefix="test_brief_lint_r3_"))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        (d / "broadsword.toml").write_text("hotspot_lines = 1500\n", encoding="utf-8")
        f = d / "crates" / "broadsword" / "src" / "tools.rs"
        f.parent.mkdir(parents=True)
        f.write_text(source, encoding="utf-8")
        return str(d)

    def test_r3_with_root_a_flag_absent_from_the_parser_is_new_whatever_the_wording(self):
        claims = "`crates/broadsword/src/recover.rs`"
        root = self._parser_repo('["recover", "--all"] => ...')
        # no new/add word at all, as in the recovery brief: still FAIL because the parser has no --abandon
        req = "- `recover --abandon <id>` of a dead job must not be refused"
        self.assertEqual(self.levels(brief(claims, req), root), {("R3", "FAIL")})
        # a flag the parser already has stays advisory, even when the sentence says "add"
        self.assertEqual(self.levels(brief(claims, "- add a check to `recover --all`"), root), {("R3", "WARN")})
        # without --root the wording decides, as before
        self.assertEqual(self.levels(brief(claims, req)), {("R3", "WARN")})
        # an unreadable parser file is reported, not silently trusted
        g = gaps(brief(claims, req), str(pathlib.Path(root) / "nowhere"))
        self.assertIn("could not read", " ".join(m for _, _, m in g))

    def test_r3_and_r2_ignore_negated_sentences(self):
        claims = "`crates/broadsword/src/jobs.rs`"
        self.assertEqual(self.levels(brief(claims, "- do not add a `--force` flag")), {("R3", "WARN")})  # not FAIL
        self.assertEqual(gaps(brief("`src/a.rs`", "- no new `foo` submodule is needed")), [])

    def test_r4_new_required_key_needs_config_toml_and_support(self):
        req = "- a new required setting turns it on"
        g = gaps(brief("`crates/broadsword/src/jobs.rs`", req))
        self.assertIn(("R4", "FAIL"), {(r, lv) for r, lv, _ in g})
        self.assertIn("config.rs, broadsword.toml, tests/support/mod.rs", " ".join(m for _, _, m in g))
        full = ("`crates/broadsword/src/config.rs`, `broadsword.toml`, "
                "`crates/broadsword/tests/support/mod.rs`")
        self.assertNotIn("R4", {r for r, _, _ in gaps(brief(full, req))})

    def test_r5_lists_unclaimed_files_that_use_a_symbol(self):
        import subprocess
        d = pathlib.Path(tempfile.mkdtemp(prefix="test_brief_lint_r5_"))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        (d / "broadsword.toml").write_text("hotspot_lines = 1500\n", encoding="utf-8")
        (d / "a.rs").write_text("fn guard_refusal() {}\n", encoding="utf-8")
        (d / "b.rs").write_text("guard_refusal();\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(d), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(d), "add", "."], check=True)
        text = brief("`a.rs`", "- change `guard_refusal()`")
        g = gaps(text, str(d))
        self.assertEqual([(r, lv) for r, lv, _ in g], [("R5", "WARN")])
        self.assertIn("b.rs:1", g[0][2])  # git grep -n: file and line
        self.assertNotIn("a.rs", g[0][2])
        self.assertEqual(gaps(text), [])  # no --root: R5 is skipped


def make_repo(test, files):
    """A temp git repo whose `main` branch holds `files` ({path: text}); returns its path."""
    import subprocess
    d = pathlib.Path(tempfile.mkdtemp(prefix="test_brief_lint_pf_"))
    test.addCleanup(shutil.rmtree, d, ignore_errors=True)
    for name, text in files.items():
        f = d / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "-C", str(d), "init", "-q", "-b", "main"], check=True)
    subprocess.run(["git", "-C", str(d), "add", "."], check=True)
    subprocess.run(["git", "-C", str(d)] + ident + ["commit", "-q", "-m", "fixture"], check=True)
    return str(d)


QUEUE = ("q-1\tmerged\tt-20261121-000001\tcrash-sim\thigh\topus\tcommit abc is on `main`\n"
         "q-2\trejected\tt-20261121-000002\tcrash-sim\thigh\topus\tthe reviewer FAILED it\n"
         "q-3\tmerged_check_failed\tt-20261121-000003\tcrash-sim\thigh\topus\tcheck did not pass\n")

# The m4 case of 2026-11-21: the brief sent a coder to a doc whose checks need files nobody had made yet.
M4_DOC = ("# Stage 6 m4\n"
          "4.2 `tests/validation_files.rs`: `test validation_wall_embeds_validation_car ... ok`\n"
          "4.3 `python -I -B validation/sweep.py --verify`\n"
          "The files: `scenarios/validation_car.bsn` and `scenarios/validation_car_b.bsn`; "
          "`scenarios/validation_wall_b.bsn (new)` is n20-08's.\n")
M4_BRIEF = ("# t-x: m4 calibration\n\nProject: crash-sim. Claims: `scenarios/validation_car.bsn`, "
            "`validation/CALIBRATION.md` (new).\n\n## Requirements\n"
            "Read `docs/STAGE6-M4-M5.md`, the m4 section, first.\n- Calibrate on test A.\n\n"
            "## Done check\n1. `python -I -B validation/sweep.py --verify` ends ok.\n")


class Preflight(unittest.TestCase):
    """P1-P6: the plan preflight. Each test was run before the rule existed and failed."""

    def pf(self, text, files, queue=None):
        # brief()'s default done check runs scripts/test_a.py: it exists in every fixture unless a test says so
        root = make_repo(self, {"scripts/test_a.py": "x", **files})
        return [(r, lv, m) for r, lv, m in bl.preflight(text, root, "main", queue)]

    def fails(self, text, files, queue=None):
        return {r for r, lv, _ in self.pf(text, files, queue) if lv == "FAIL"}

    def test_p1_existing_and_claimed_new_paths_pass(self):
        text = brief("`src/a.rs`, `tools/new.md` (new)", "- edit `src/a.rs` and write `tools/new.md`")
        self.assertEqual(self.pf(text, {"src/a.rs": "x"}), [])

    def test_p1_path_missing_on_main_and_not_claimed_new_fails_with_the_list(self):
        text = brief("`src/a.rs`", "- edit `src/a.rs`, read `data/b.csv` and `tests/c.rs`")
        g = self.pf(text, {"src/a.rs": "x"})
        self.assertEqual({r for r, lv, _ in g if lv == "FAIL"}, {"P1"})
        self.assertIn("data/b.csv", g[0][2])
        self.assertIn("tests/c.rs", g[0][2])
        self.assertNotIn("src/a.rs", g[0][2])

    def test_p1_a_claim_without_new_does_not_excuse_a_missing_file(self):
        text = brief("`src/a.rs`", "- edit `src/a.rs`")
        self.assertEqual(self.fails(text, {"README.md": "x"}), {"P1"})

    def test_p1_a_file_under_a_claimed_new_folder_passes(self):
        text = brief("`src/jobs/` (new folder)", "- add `src/jobs/graph.rs`")
        self.assertEqual(self.pf(text, {"README.md": "x"}), [])

    def test_p1_scratch_state_build_and_placeholder_paths_are_not_checked(self):
        text = brief("`src/a.rs`", "- edit `src/a.rs`; save `scratch/out.txt`, `state/x/y.json`, `build/z/q.exe`, `a/<id>.md`")
        self.assertEqual(self.pf(text, {"src/a.rs": "x"}), [])

    def test_p1_path_in_a_done_check_command_must_exist_too(self):
        text = brief("`src/a.rs`", "- edit `src/a.rs`", done="`python -I scripts/gone.py` shows OK.")
        self.assertEqual(self.fails(text, {"src/a.rs": "x"}), {"P1"})

    def test_p2_a_doc_the_brief_names_is_followed_one_level(self):
        files = {"docs/STAGE6-M4-M5.md": M4_DOC, "scenarios/validation_car.bsn": "x", "validation/test.py": "x"}
        g = self.pf(M4_BRIEF, files)
        self.assertIn("P2", {r for r, lv, _ in g if lv == "FAIL"})
        msg = " ".join(m for r, _, m in g if r == "P2")
        for missing in ("tests/validation_files.rs", "scenarios/validation_car_b.bsn", "validation/sweep.py"):
            self.assertIn(missing, msg)
        self.assertIn("validation_wall_b.bsn", msg)  # the doc's own "(new)" does not excuse it
        self.assertNotIn("validation_car.bsn", msg.replace("validation_car_b.bsn", ""))  # exists on main
        mine = M4_BRIEF.replace("`validation/CALIBRATION.md` (new)",
                                "`validation/CALIBRATION.md` (new), `scenarios/validation_wall_b.bsn` (new)")
        msg = " ".join(m for r, _, m in self.pf(mine, files) if r == "P2")
        self.assertNotIn("validation_wall_b.bsn", msg)  # only the brief's own (new) claim excuses it

    def test_p2_passes_when_the_doc_inputs_exist(self):
        files = {"docs/STAGE6-M4-M5.md": M4_DOC, "scenarios/validation_car.bsn": "x",
                 "scenarios/validation_car_b.bsn": "x", "scenarios/validation_wall_b.bsn": "x",
                 "tests/validation_files.rs": "fn validation_wall_embeds_validation_car() {}",
                 "validation/sweep.py": "--verify"}
        self.assertEqual(self.fails(M4_BRIEF, files), set())

    def test_p3_test_name_missing_from_main_fails_and_present_passes(self):
        done = "`cargo test` shows `test engine_never_nans ... ok`."
        text = brief("`src/a.rs`", "- edit `src/a.rs`", done=done)
        self.assertEqual(self.fails(text, {"src/a.rs": "x"}), {"P3"})
        self.assertEqual(self.pf(text, {"src/a.rs": "#[test] fn engine_never_nans() {}"}), [])

    def test_p3_a_test_in_a_claimed_new_test_file_is_allowed(self):
        done = "`cargo test` shows `test engine_never_nans ... ok`."
        text = brief("`tests/engine.rs` (new)", "- add `tests/engine.rs`", done=done)
        self.assertEqual(self.pf(text, {"README.md": "x"}), [])

    def test_p3_doc_named_tests_get_the_new_test_file_excuse_too(self):
        files = {"docs/STAGE6-M4-M5.md": M4_DOC, "scenarios/validation_car.bsn": "x"}
        self.assertIn("P3", self.fails(M4_BRIEF, files))  # no new test file claimed: still fails
        fixed = M4_BRIEF.replace("`validation/CALIBRATION.md` (new)",
                                 "`validation/CALIBRATION.md` (new), `tests/validation_files.rs` (new)")
        g = self.pf(fixed, files)
        self.assertNotIn("P3", {r for r, _, _ in g})
        self.assertIn("P2", {r for r, _, _ in g})  # the other doc inputs are still reported
        msg = " ".join(m for r, _, m in self.pf(M4_BRIEF, files) if r == "P3")
        self.assertIn("(named by docs/STAGE6-M4-M5.md)", msg)  # doc-found names are labelled

    def test_p4_flag_absent_from_main_fails_unless_the_brief_adds_it(self):
        files = {"src/main.rs": 'args: "--known"'}
        text = brief("`src/main.rs`", "- `--known` is kept and `--ghost` is read")
        g = self.pf(text, files)
        self.assertEqual({r for r, lv, _ in g if lv == "FAIL"}, {"P4"})
        self.assertIn("--ghost", g[0][2])
        self.assertNotIn("--known", g[0][2])
        added = brief("`src/main.rs`", "- add a new flag `--ghost`")
        self.assertEqual(self.pf(added, files), [])

    def test_p4_flags_of_broadsword_cargo_and_git_commands_are_not_checked(self):
        text = brief("`src/a.rs`", "- x", done="`broadsword check x --task t` ok; `cargo run --release` ok")
        self.assertEqual(self.pf(text, {"src/a.rs": "x"}), [])

    def test_p5_prerequisite_not_merged_fails_and_merged_passes(self):
        base = brief("`src/a.rs`", "- edit `src/a.rs`. Runs after t-20261121-000001 and needs t-20261121-000002 merged, "
                                   "also after t-20261121-000003 and after t-20261121-999999.")
        g = self.pf(base, {"src/a.rs": "x"}, QUEUE)
        self.assertEqual({r for r, lv, _ in g if lv == "FAIL"}, {"P5"})
        msg = g[0][2]
        for bad in ("t-20261121-000002", "t-20261121-000003", "t-20261121-999999"):
            self.assertIn(bad, msg)  # rejected, merged_check_failed and unknown are not merged
        self.assertNotIn("t-20261121-000001", msg)
        ok = brief("`src/a.rs`", "- edit `src/a.rs`. Runs after t-20261121-000001.")
        self.assertEqual(self.pf(ok, {"src/a.rs": "x"}, QUEUE), [])

    def test_p5_prerequisite_without_a_queue_list_fails_closed(self):
        text = brief("`src/a.rs`", "- edit `src/a.rs`. Runs after t-20261121-000001.")
        self.assertEqual(self.fails(text, {"src/a.rs": "x"}, None), {"P5"})

    def test_p0_bad_ref_fails_closed(self):
        root = make_repo(self, {"src/a.rs": "x"})
        g = bl.preflight(brief("`src/a.rs`", "- edit `src/a.rs`"), root, "no-such-ref", None)
        self.assertEqual({(r, lv) for r, lv, _ in g}, {("P0", "FAIL")})

    def test_p6_records_claim_without_the_quoted_line_fails(self):
        line = "Every number and claim is quoted from a file or command output."
        for claims in ("`PROGRESS.md` (new)", "`docs/STAGE-NOTES.md` (new)", "`evidence/run-1.txt` (new)",
                       "`LAB_LOG.md` (new)"):
            text = brief(claims, "- write the record")
            self.assertEqual(self.fails(text, {"src/a.rs": "x"}), {"P6"}, claims)
            g = self.pf(text, {"src/a.rs": "x"})
            self.assertIn(line, [m for r, _, m in g if r == "P6"][0].split(": ", 1)[-1], claims)
            ok = text.replace("- write the record", "- write the record\n" + line)
            self.assertEqual(self.pf(ok, {"src/a.rs": "x"}), [], claims)

    def test_p6_code_only_brief_passes_without_the_line(self):
        text = brief("`src/a.rs`, `docs2/x.md` (new), `scripts/notes.py` (new)", "- edit `src/a.rs`")
        self.assertEqual(self.pf(text, {"src/a.rs": "x"}), [])

    def test_p6_names_the_claimed_records_file(self):
        g = self.pf(brief("`docs/` (new folder), `RETRO.md` (new)", "- write"), {"src/a.rs": "x"})
        msg = [m for r, _, m in g if r == "P6"][0]
        self.assertIn("docs/", msg)
        self.assertIn("RETRO.md", msg)

    def test_cli_preflight_flags_and_exit_codes(self):
        d = pathlib.Path(tempfile.mkdtemp(prefix="test_brief_lint_cli_"))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        root = make_repo(self, {"src/a.rs": "x", "scripts/test_a.py": "x", "docs/STAGE6-M4-M5.md": M4_DOC})
        (d / "q.txt").write_text(QUEUE, encoding="utf-8")
        (d / "m4.md").write_text(M4_BRIEF, encoding="utf-8")
        (d / "ok.md").write_text(brief("`src/a.rs`", "- edit `src/a.rs`"), encoding="utf-8")
        flags = Cli.FLAGS + ["--root", root, "--preflight-ref", "main", "--queue-list", str(d / "q.txt")]
        code, out, _ = run_cli(flags + [str(d / "m4.md")])
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL preflight-P2", out)
        code, out, _ = run_cli(flags + [str(d / "ok.md")])
        self.assertEqual(code, 0, out)
        self.assertIn("PASS preflight", out)
        for bad in (Cli.FLAGS + ["--preflight-ref", "main", str(d / "ok.md")],  # no --root
                    Cli.FLAGS + ["--root", root, "--queue-list", str(d / "q.txt"), str(d / "ok.md")],  # no ref
                    flags[:-1] + [str(d / "nope.txt"), str(d / "ok.md")]):  # unreadable list
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(bl.main(bad), 2, bad)


class Cli(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="test_brief_lint_"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def test_scratch_dir_is_a_fresh_temp_directory_not_a_repo_folder(self):
        self.assertTrue(self.dir.parent.samefile(tempfile.gettempdir()), self.dir)

    def write(self, name, text):
        p = self.dir / name
        p.write_text(text, encoding="utf-8")
        return str(p)

    FLAGS = ["--max-lines", "30", "--max-bullets", "8", "--max-files", "2",
             "--max-done-lines", "10"]

    def test_explicit_comparator_requires_evidence(self):
        brief_path = self.write("task.md", GOOD)
        for extra in ([], ["--verify-evidence"]):
            code, out, err = run_cli(self.FLAGS + extra + ["--require-comparators", brief_path])
            self.assertEqual(code, 2, out)
            self.assertIn("--require-comparators requires --verify-evidence", err)

    def test_good_brief_exit_0(self):
        code, out, _ = run_cli(self.FLAGS + [self.write("g.md", GOOD)])
        self.assertEqual(code, 0, out)
        self.assertIn("brief_lint: ok", out)

    def test_bad_brief_exit_1_and_prints_each_failed_rule(self):
        bad = GOOD.split("**Done check:**")[0] + "".join(f"- r{i}\n" for i in range(9))
        code, out, _ = run_cli(self.FLAGS + [self.write("b.md", bad)])
        self.assertEqual(code, 1)
        self.assertIn("FAIL bullets", out)
        self.assertIn("FAIL donecheck", out)
        self.assertIn("PASS lines", out)

    def test_missing_file_exit_2_names_the_file(self):
        code, _, err = run_cli(self.FLAGS + [str(self.dir / "nope.md")])
        self.assertEqual(code, 2)
        self.assertIn("nope.md", err)

    def test_claim_gap_fail_exits_1_and_warn_alone_exits_0(self):
        fail = brief("`src/jobs.rs`", "- add `src/jobs/graph.rs`")
        code, out, _ = run_cli(self.FLAGS + [self.write("f.md", fail)])
        self.assertEqual(code, 1)
        self.assertIn("FAIL claimgap-R1", out)
        warn = brief("`src/a.rs`", "- results in `state/out/`", extra="")
        code, out, _ = run_cli(self.FLAGS + [self.write("w.md", warn)])
        self.assertIn("WARN claimgap-R1", out)
        self.assertEqual(code, 0, out)

    def test_limits_are_required_flags(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(bl.main([self.write("g.md", GOOD)]), 2)


class OptInClaimRules(unittest.TestCase):
    FLAGS = ["--min-hard-cases", "3", "--big-file-lines", "1000", "--min-pasted-lines", "10"]
    NAMES = ("test_edge_one", "test_edge_two", "test_edge_three")

    def text(self, risk="high", model="gpt high", count=3, heading="## Hard cases"):
        board = f"**Board:**\n- **Risk:** {risk}\n- **Model:** {model}"
        text = GOOD.replace("**Board:**", board)
        items = "".join(f"{i}. check `{name}`\n"
                        for i, name in enumerate(self.NAMES[:count], 1))
        text = text.replace("**Requirements:**", heading + "\n" + items + "\n**Requirements:**")
        return text.replace("1. `python -I scripts/test_a.py`",
                            "1. `python -m unittest " + " ".join(self.NAMES) + "`")

    def rules(self, text, root=None, **limits):
        values = dict(min_hard_cases=3, big_file_lines=1000, min_pasted_lines=10)
        values.update(limits)
        return [g for g in bl.claim_gaps(text, root, reported=set(), **values)
                if g[0] in {"R9", "R10", "R11"}]

    def test_r9_two_items_fail(self):
        self.assertEqual(self.rules(self.text(count=2)), [
            ("R9", "FAIL", "hard cases: need >= 3 items each naming a test from the Done check "
             "(found 2, untied: none)")])
        self.assertEqual(self.rules(self.text()), [])

    def test_r9_untied_item_fails(self):
        text = self.text().replace("check `test_edge_three`", "check `test_missing`")
        self.assertEqual(self.rules(text), [
            ("R9", "FAIL", "hard cases: need >= 3 items each naming a test from the Done check "
             "(found 3, untied: test_missing)")])

    def test_r9_prefix_name_is_not_tied(self):
        for name in ("test_edge_one_more", "prefix_test_edge_one", "9test_edge_one"):
            with self.subTest(name=name):
                text = self.text().replace("unittest test_edge_one ", f"unittest {name} ")
                self.assertEqual(self.rules(text), [
                    ("R9", "FAIL", "hard cases: need >= 3 items each naming a test from the Done check "
                     "(found 3, untied: test_edge_one)")])
        text = self.text().replace("unittest test_edge_one ", "unittest Suite.test_edge_one ")
        self.assertEqual(self.rules(text), [])

    def test_r9_headings_case_empty_and_missing_names(self):
        for heading in ("# Hard cases", "###### HARD CASES", "**Hard cases**"):
            with self.subTest(heading=heading):
                self.assertEqual(self.rules(self.text(risk="HIGH", heading=heading)), [])
                self.assertIn("found 0", self.rules(self.text(count=0, heading=heading))[0][2])
        text = self.text().replace("check `test_edge_two`", "check an edge")
        self.assertIn("item 2 (no test name)", self.rules(text)[0][2])
        self.assertIn("need >= 4", self.rules(self.text(), min_hard_cases=4)[0][2])
        plain = self.text(count=2).replace("**Risk:**", "rIsK:")
        self.assertEqual(self.rules(plain)[0][0], "R9")
        no_section = self.text(count=0).replace("## Hard cases\n", "")
        self.assertIn("found 0", self.rules(no_section)[0][2])
        huge = no_section + "\n## Notes\n" + "prose " * io.DEFAULT_BUFFER_SIZE
        self.assertIn("found 0", self.rules(huge)[0][2])

    def test_r9_low_missing_or_outside_board_risk_is_not_checked(self):
        for text in (self.text(risk="low", count=0),
                     self.text(count=0).replace("- **Risk:** high\n", ""),
                     self.text(risk="low", count=0) + "\n## Notes\n- Risk: high\n",
                     GOOD + "\n**Requirements:**\n- Risk: high\n- Model: gpt\n`../x/a.md`\n"):
            with self.subTest(text=text):
                self.assertEqual(self.rules(text), [])

    def root(self):
        root = pathlib.Path(tempfile.mkdtemp(prefix="test_brief_r10_"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        (root / "broadsword.toml").write_text("hotspot_lines = 10000\n", encoding="utf-8")
        (root / "large.py").write_bytes(b"x\r\n" * 1200)
        return root

    def claimed(self, claim):
        return GOOD.replace("`scripts/a.py` (new), `scripts/test_a.py` (new)", claim)

    def test_r10_wiring_claim_passes(self):
        root = self.root()
        for word in ("wiring only", "WIRING"):
            with self.subTest(word=word):
                self.assertEqual(self.rules(self.claimed(f"`large.py` ({word})"), root), [])
        self.assertEqual(self.rules(self.claimed("`large.py`"), root)[0][0], "R10")

    def test_r10_big_file_without_new_module_fails(self):
        root = self.root()
        text = self.claimed("`large.py`")
        self.assertEqual(self.rules(text, root), [
            ("R10", "FAIL", "large.py has 1200 lines (over 1000); "
             "claim wiring only or a (new) file for the new module")])
        self.assertEqual(self.rules(text), [])  # --root is required for R10.
        self.assertEqual(self.rules(text, root, big_file_lines=None), [])
        self.assertEqual(self.rules(self.claimed("`large.py`, `new_module.py` (new)"), root), [])
        self.assertEqual(self.rules(self.claimed("`large.py`, `Makefile` (new)"), root), [])

    def test_r10_wiring_stays_in_own_claim_bullet(self):
        root = self.root()
        text = self.claimed("\n- `large.py`\n- `small.py` (wiring only)")
        self.assertEqual(self.rules(text, root)[0][0], "R10")
        text = self.claimed("`large.py`") + "\n## Notes\nUse wiring only.\n"
        self.assertEqual(self.rules(text, root)[0][0], "R10")
        self.assertEqual(self.rules(self.claimed("`large.py`, `new/` (new folder)"), root)[0][0], "R10")

    def test_r10_new_file_in_another_folder_covers(self):
        root = self.root()
        (root / "crates" / "x" / "src").mkdir(parents=True)
        (root / "crates" / "x" / "src" / "big.rs").write_bytes(b"x\n" * 1200)
        for new_file in ("crates/x/tests/new_case.rs", "docs/other.md", "scripts2/part.py",
                         "crates/x/src/parts/p.rs"):
            with self.subTest(new_file=new_file):
                text = self.claimed(f"\n- `crates/x/src/big.rs`\n- `{new_file}` (new)")
                lines = text.splitlines()
                self.assertEqual(bl.big_claim_gaps(
                    lines, bl.split_sections(lines), root, 1000), [])
                self.assertEqual(self.rules(text, root), [])
        text = self.claimed("\n- `crates/x/src/big.rs`\n- `crates/x/tests/t.rs`")
        self.assertEqual(self.rules(text, root)[0][0], "R10")

    def test_r10_only_exact_new_markers_count(self):
        # r4 (opus q-20261124-120557): a descriptive "(new ...)" note is not a marker, and a path only
        # counts as marked where it starts at a boundary.
        root = self.root()
        for claim in ("`large.py` (new parser fn)", "`large.py` (new rules in claim_gaps)",
                      "`large.py`, `x/large.py/` (new folder)", "`large.py`, `other.py` (newer)"):
            with self.subTest(claim=claim):
                self.assertEqual(self.rules(self.claimed(claim), root)[0][0], "R10")
        for claim in ("`large.py`, `part.py` (new)", "`large.py`, `part.py` (NEW)",
                      "`large.py`, `part.py`(new)"):
            with self.subTest(claim=claim):
                self.assertEqual(self.rules(self.claimed(claim), root), [])

    def test_r10_literal_newlines_and_configurable_boundary(self):
        root = self.root()
        text = self.claimed("`large.py`")
        for count in (999, 1000, 1001):
            (root / "large.py").write_bytes(b"x\n" * count + b"unterminated")
            result = self.rules(text, root)
            self.assertEqual(bool(result), count > 1000, result)
        self.assertEqual(self.rules(text, root, big_file_lines=1001), [])
        (root / "large.py").write_bytes(b"x" * (io.DEFAULT_BUFFER_SIZE * 100) + b"\n")
        self.assertEqual(self.rules(text, root, big_file_lines=1), [])

    def test_r10_new_file_not_opened_and_unreadable_warns(self):
        root = self.root()
        for mark, expected in ((" (new)", []), ("", [("R10", "WARN")])):
            text = self.claimed("`large.py`" + mark)
            lines = text.splitlines()
            with mock.patch.object(pathlib.Path, "open", side_effect=PermissionError("denied")) as opened:
                result = bl.big_claim_gaps(lines, bl.split_sections(lines), root, 1000)
            self.assertEqual([(r, lv) for r, lv, _ in result], expected)
            self.assertEqual(opened.call_count, bool(expected))
            if expected:
                self.assertIn("denied", result[0][2])

    def test_r10_outside_paths_warn_without_opening(self):
        root = self.root()
        for path in ("../outside.py", "..\\outside.py", "Z:\\outside.py", "/outside.py"):
            text = self.claimed(f"`{path}`")
            lines = text.splitlines()
            with self.subTest(path=path), mock.patch.object(pathlib.Path, "open") as opened:
                result = bl.big_claim_gaps(lines, bl.split_sections(lines), root, 1000)
                self.assertEqual([(r, lv) for r, lv, _ in result], [("R10", "WARN")])
                self.assertIn("outside root", result[0][2])
                opened.assert_not_called()

    def test_r11_pasted_section(self):
        text = self.text() + "\n## Reference\nRead `../render/docs/STAGE7.md`.\n"
        for heading in ("## Pasted", "**Pasted protocol**"):
            for count in (3, 9, 10, 12):
                with self.subTest(heading=heading, count=count):
                    pasted = text + heading + "\n" + "protocol line\n\n" * count
                    result = self.rules(pasted)
                    self.assertEqual([(r, lv) for r, lv, _ in result],
                                     [("R11", "FAIL")] if count < 10 else [])
                    if count < 10:
                        self.assertIn(f"found {count}", result[0][2])
        self.assertEqual(self.rules(text + "## Pasted\n" + "line\n" * 10,
                                    min_pasted_lines=12)[0][0], "R11")

    def test_r11_path_triggers_and_non_gpt_exemption(self):
        for path in ("../render/docs/readme.md", "`docs/STAGE7.md`", "`docs/PROTOCOL.txt`",
                     "`protocol.md`", "`..\\render\\docs\\a.md`"):
            with self.subTest(path=path):
                text = self.text(model="GPT high") + "\n## Reference\n" + path
                self.assertEqual(self.rules(text)[0][0], "R11")
                self.assertEqual(self.rules(text.replace("GPT high", "opus")), [])
                self.assertEqual(self.rules(text.replace("- **Model:** GPT high\n", "")), [])
        self.assertEqual(self.rules(self.text() + "\n## Notes\nPROTOCOL is prose.\n"), [])
        self.assertEqual(self.rules(self.text() + "\n## Pasted\n\n"), [])

    def test_r11_lowercase_local_paths_do_not_trigger(self):
        for path in ("crates/foo/src/protocol.rs", "docs/stage7-notes.md"):
            with self.subTest(path=path):
                text = self.text(model="GPT high") + f"\n## Reference\nRead `{path}`.\n"
                self.assertEqual(self.rules(text), [])

    def test_r11_exact_token_path_triggers(self):
        text = self.text(model="GPT high") + "\n## Reference\nRead `docs/STAGE7.md`.\n"
        self.assertEqual([(r, lv) for r, lv, _ in self.rules(text)], [("R11", "FAIL")])

    def test_r9_r11_crlf_no_board_block(self):
        text = GOOD.replace("**Board:**", "## Metadata")
        text += "\n- Risk: high\n- Model: gpt\n`../render/docs/STAGE7.md`\n## Hard cases\n"
        self.assertEqual(self.rules(text.replace("\n", "\r\n")), [])
        self.assertEqual(self.rules(self.text().replace("\n", "\r\n")), [])
        guarded = self.text(count=2) + "\n## Reference\n`../render/docs/STAGE7.md`\n"
        self.assertEqual([r for r, _, _ in self.rules(guarded.replace("\n", "\r\n"))], ["R9", "R11"])

    def test_new_rules_default_off_and_validate_limits(self):
        text = self.text(count=0) + "\n## Reference\n`../render/docs/STAGE7.md`\n"
        self.assertEqual(bl.claim_gaps(text), [])
        for key in ("min_hard_cases", "big_file_lines", "min_pasted_lines"):
            for value in (0, -1, True, "", float("nan"), float("inf")):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    bl.claim_gaps(text, **{key: value})
        root = self.root()
        p = root / "brief.md"
        p.write_text(self.text(count=2), encoding="utf-8")
        code, out, _ = run_cli(Cli.FLAGS + ["--min-hard-cases", "3", str(p)])
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL claimgap-R9", out)
        p.write_text(self.text() + "\n## Reference\n`../a.md`\n", encoding="utf-8")
        code, out, _ = run_cli(Cli.FLAGS + ["--min-pasted-lines", "10", str(p)])
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL claimgap-R11", out)
        for flag in self.FLAGS[::2]:
            for value in ("0", "-1", "nan", "inf", "", "1.5"):
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(bl.main(Cli.FLAGS + [flag, value, str(p)]), 2)
        p.write_text(self.claimed("`large.py`"), encoding="utf-8")
        code, out, _ = run_cli(Cli.FLAGS + self.FLAGS + ["--root", str(root), str(p)])
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL claimgap-R10", out)


def valid_evidence(claim_id="gate-unit-suite"):
    return {
        "schema_version": "broadsword-evidence-v1",
        "claim_or_gate_id": claim_id,
        "timestamp_utc": "2026-12-11T18:50:00Z",
        "revisions": {
            "broadsword_root": "8371ca17641423426995de13634d47653d0f58f2",
            "forge": "3f4086e037040b86fa3f27f32cf3de54b125d799",
            "dirty_files": [],
        },
        "environment": {
            "os": "Windows 11 Home 10.0.26300",
            "cpu": "AMD Ryzen 7 7445HS (6C/12T)",
            "gpu": None,
            "is_software_fallback": False,
            "ram_gb": 15.27,
            "rustc_version": "rustc 1.100.0 (0ef1bc386 2026-11-09)",
            "python_version": "3.13.15",
            "cargo_profile": "release",
        },
        "command": ["python", "-I", "-B", "-m", "unittest", "discover", "-s", "scripts"],
        "repetitions": 1,
        "counts": {"passed": 10, "failed": 0, "ignored": 0, "skipped": 0},
        "metrics": {"wall_s": 1.25},
        "artifact_hashes_sha256": {
            "docs/stage7/VERIFICATION_METHODOLOGY.md": "a" * 64,
        },
        "comparator_results": [],
        "verdict": "PASS",
    }


def valid_perf_evidence():
    ev = valid_evidence("perf-solver-benchmark")
    ev["repetitions"] = 5
    ev["metrics"] = {"wall_s": 0.42, "cv_pct": 3.1, "max_cv_pct": 10.0, "min_repetitions": 5}
    ev["comparator_results"] = [
        {
            "comparator": "L-BFGS",
            "matched_work": "10k DOF fairing mesh, 1e-6 residual",
            "matched_precision": "f64",
            "baseline_metrics": {"wall_s": 0.38},
            "candidate_metrics": {"wall_s": 0.42},
            "verdict": "LOSS",
            "losing_cases": ["high-aspect-ratio beam mesh: 0.42s vs 0.38s"],
        }
    ]
    return ev


class VerificationEvidenceAndPolicyTests(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="test_brief_verif_"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def write_json(self, name, payload):
        p = self.dir / name
        p.write_text(json.dumps(payload), encoding="utf-8")
        return str(p)

    def test_valid_evidence_and_perf_evidence_pass(self):
        self.assertEqual(bl.verify_evidence(valid_evidence()), [])
        self.assertEqual(bl.verify_evidence(valid_perf_evidence(), require_comparators=True), [])
        p = self.write_json("ok.json", valid_perf_evidence())
        code, out, _ = run_cli(["--verify-evidence", p, "--require-comparators"])
        self.assertEqual(code, 0, out)
        self.assertIn("PASS evidence", out)

    def test_unfilled_evidence_template_fails_closed(self):
        tpl = HERE.parent / "docs" / "templates" / "verification_evidence.json"
        code, out, _ = run_cli(["--verify-evidence", str(tpl)])
        self.assertEqual(code, 1, out)
        self.assertIn("evidence-E1", out)
        self.assertIn("evidence-E2", out)

    def test_evidence_rejects_missing_revisions_metrics_comparators_and_tautologies(self):
        bad_rev = valid_evidence()
        bad_rev["revisions"]["forge"] = "short"
        self.assertIn("E2", [r for r, _, _ in bl.verify_evidence(bad_rev)])

        bad_metrics = valid_evidence()
        del bad_metrics["metrics"]["wall_s"]
        self.assertIn("E5", [r for r, _, _ in bl.verify_evidence(bad_metrics)])

        bad_cv = valid_perf_evidence()
        bad_cv["metrics"]["cv_pct"] = 18.0
        self.assertIn("E5", [r for r, _, _ in bl.verify_evidence(bad_cv)])

        bad_perf = valid_evidence("perf-nedo-speedup")
        self.assertIn("E6", [r for r, _, _ in bl.verify_evidence(bad_perf)])

        missing_losing = valid_perf_evidence()
        del missing_losing["comparator_results"][0]["losing_cases"]
        self.assertIn("E6", [r for r, _, _ in bl.verify_evidence(missing_losing)])

        taut_cmd = valid_evidence()
        taut_cmd["command"] = ["echo", "ok"]
        self.assertIn("E7", [r for r, _, _ in bl.verify_evidence(taut_cmd)])

        taut_note = valid_evidence()
        taut_note["notes"] = "verified via mock_vs_mock assert!(true)"
        self.assertIn("E7", [r for r, _, _ in bl.verify_evidence(taut_note)])

        self_comp = valid_perf_evidence()
        self_comp["comparator_results"][0]["comparator"] = self_comp["claim_or_gate_id"]
        self.assertIn("E7", [r for r, _, _ in bl.verify_evidence(self_comp)])

        sw_gpu = valid_evidence()
        sw_gpu["environment"]["gpu"] = "Microsoft Basic Render Driver"
        sw_gpu["environment"]["is_software_fallback"] = False
        self.assertIn("E3", [r for r, _, _ in bl.verify_evidence(sw_gpu)])

        sw_gpu_omitted = valid_evidence()
        del sw_gpu_omitted["environment"]["is_software_fallback"]
        sw_gpu_omitted["environment"]["gpu"] = "WARP software-emulation"
        self.assertIn("E3", [r for r, _, _ in bl.verify_evidence(sw_gpu_omitted)])

        sw_hw_metric = valid_evidence()
        sw_hw_metric["environment"]["gpu"] = "llvmpipe"
        sw_hw_metric["environment"]["is_software_fallback"] = True
        sw_hw_metric["metrics"]["hardware_gpu_ms"] = 1.5
        sw_hw_metric["verdict"] = "PASS_WITH_CAVEATS"
        self.assertIn("E7", [r for r, _, _ in bl.verify_evidence(sw_hw_metric)])

        zero_passed = valid_evidence()
        zero_passed["counts"]["passed"] = 0
        self.assertIn("E4", [r for r, _, _ in bl.verify_evidence(zero_passed)])

        empty_hashes = valid_evidence()
        empty_hashes["artifact_hashes_sha256"] = {}
        self.assertIn("E5", [r for r, _, _ in bl.verify_evidence(empty_hashes)])

        missing_comp_verdict = valid_perf_evidence()
        del missing_comp_verdict["comparator_results"][0]["verdict"]
        self.assertIn("E6", [r for r, _, _ in bl.verify_evidence(missing_comp_verdict)])

        bad_verdict = valid_evidence()
        bad_verdict["counts"]["failed"] = 1
        self.assertIn("E4", [r for r, _, _ in bl.verify_evidence(bad_verdict)])

        bad_skip = valid_evidence()
        bad_skip["counts"]["skipped"] = 2
        self.assertIn("E4", [r for r, _, _ in bl.verify_evidence(bad_skip)])

        bad_hash = valid_evidence()
        bad_hash["artifact_hashes_sha256"] = {"../escape.txt": "deadbeef"}
        self.assertEqual([r for r, _, _ in bl.verify_evidence(bad_hash)], ["E5", "E5"])

    def test_evidence_cli_error_codes(self):
        bad_json = self.dir / "bad.json"
        bad_json.write_text("{not json", encoding="utf-8")
        code, out, _ = run_cli(["--verify-evidence", str(bad_json)])
        self.assertEqual(code, 1, out)
        self.assertIn("evidence-E0", out)

        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(bl.main(["--verify-evidence", str(self.dir / "missing.json")]), 2)
            self.assertEqual(bl.main([]), 2)

    def test_strict_verification_checks_and_template(self):
        tpl = HERE.parent / "docs" / "templates" / "task_brief.md"
        code, out, _ = run_cli(Cli.FLAGS + ["--min-hard-cases", "2", "--strict-verification", str(tpl)])
        self.assertEqual(code, 0, out)
        self.assertIn("PASS verification", out)

        # Missing raw evidence (V1) and negative probes (V2)
        plain = brief("`scripts/a.py`", "- implement feature")
        rules = {r for r, _, _ in bl.verification_checks(plain)}
        self.assertEqual(rules, {"V1", "V2"})

        # Tautological test requested (V2), whereas negating tautology passes V2
        taut = brief("`scripts/a.py`", "- emit broadsword-evidence-v1\n- use assert!(true) mock vs mock\n- reject invalid input")
        self.assertIn("V2", {r for r, _, _ in bl.verification_checks(taut)})

        # Performance claim missing comparator and losing cases (V3)
        perf_bad = brief("`scripts/a.py`", "- optimize solver for 2x speedup\n- reject NaN input\n- emit broadsword-evidence-v1")
        v3_msgs = [m for r, _, m in bl.verification_checks(perf_bad) if r == "V3"]
        self.assertEqual(len(v3_msgs), 2)

        # Perf claim with strong comparator + losing cases + raw evidence passes
        perf_ok = brief(
            "`scripts/a.py`",
            "- optimize solver speedup vs L-BFGS baseline on matched work\n"
            "- reject NaN input and report all losing cases and CV headroom\n"
            "- emit broadsword-evidence-v1 with independent reproduction",
        )
        self.assertEqual(bl.verification_checks(perf_ok), [])

        # High-risk brief without independent reproduction fails V4
        high_no_indep = (
            "# Brief: x\n\n**Board:**\nRisk: high\nClaims: `scripts/a.py`\n\n"
            "**Requirements:**\n- reject invalid input (`test_neg`)\n- verify sha-256\n\n"
            "**Done check:**\n1. `python -I scripts/test_a.py`\n"
        )
        # sha-256 satisfies V1, and INDEP_REPRO_RE matches sha-256 too; test without sha-256:
        high_no_v4 = (
            "# Brief: x\n\n**Board:**\nRisk: high\nClaims: `scripts/a.py`\n\n"
            "**Requirements:**\n- reject invalid input (`test_neg`)\n\n"
            "**Verification:**\n- zero-skip run\n\n"
            "**Done check:**\n1. `python -I scripts/test_a.py`\n"
        )
        self.assertEqual({r for r, _, _ in bl.verification_checks(high_no_v4)}, {"V4"})

        # NOT RUN / manual-only in verification/donecheck fails V1 even with backtick commands present
        not_run_bypass = brief(
            "`scripts/a.py`",
            "- reject invalid input (`test_neg`)\n- emit broadsword-evidence-v1",
            done="`python -I scripts/test_a.py` passes; NOT RUN (manual)",
        )
        self.assertIn("V1", {r for r, _, _ in bl.verification_checks(not_run_bypass)})

        plain_not_run = brief(
            "`scripts/a.py`",
            "- reject invalid input (`test_neg`)\n- emit broadsword-evidence-v1\n- status: NOT RUN",
        )
        self.assertIn("V1", {r for r, _, _ in bl.verification_checks(plain_not_run)})


if __name__ == "__main__":
    unittest.main()
