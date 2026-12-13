"""Tests for cold_move.py. Every test uses temp folders as the "internal" and "external" drives.

Run: python -I -B scripts/test_cold_move.py   (or python -I -m unittest scripts/test_cold_move.py -v)
"""
import atexit
import contextlib
import io
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cold_move  # noqa: E402

WINDOWS = os.name == "nt"

GIT_ENV = dict(
    os.environ,
    GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
    GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
)
OLD = time.time() - 100 * 86400


def git(cwd, *args):
    p = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, env=GIT_ENV)
    assert p.returncode == 0, p.stderr
    return p.stdout


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def age(path, when=OLD):
    for dirpath, _d, files in os.walk(path):
        for n in files:
            os.utime(Path(dirpath) / n, (when, when))
    os.utime(path, (when, when))


def build_fixture_repo(root):
    """The fixture repo, built with real git calls. Used once per run as a template."""
    root.mkdir()
    git(root, "init", "-q")
    put(root / "README.md", "hello")
    # a tracked folder under reference/
    put(root / "reference" / "tracked" / "a.txt", "tracked")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "init")
    # untracked cold items
    put(root / "cache" / "oldcache" / "x.bin", "x" * 1000)
    put(root / "cache" / "oldcache" / "sub" / "y.bin", "y" * 10)
    age(root / "cache" / "oldcache")
    put(root / "cache" / "newcache" / "z.bin", "fresh")
    put(root / "evidence" / "ev1" / "e.txt", "evidence")
    put(root / "reference" / "ref1" / "r.txt", "reference")
    (root / "state").mkdir()
    put(root / "state" / "records" / "rec.txt", "record")
    # worktrees
    for name in ("t-done", "t-run"):
        git(root, "worktree", "add", "-q", "-b", name, f"worktrees/proj/{name}")
    put(root / "state" / "board.tsv", "t-done\tdone\nt-run\trunning\n")


_TEMPLATE = {}


def template_root():
    """Build the template repo once per run (lazily); every test copies it, never shares it."""
    if "root" not in _TEMPLATE:
        tmp = tempfile.TemporaryDirectory()
        atexit.register(tmp.cleanup)
        _TEMPLATE["tmp"] = tmp
        root = Path(tmp.name).resolve() / "internal"
        build_fixture_repo(root)
        _TEMPLATE["root"] = root
    return _TEMPLATE["root"]


def copy_fixture_repo(root):
    """A private copy of the template at `root`. Git keeps absolute paths in the worktree links
    (.git/worktrees/<n>/gitdir and <worktree>/.git); they are rewritten to the new place."""
    src = template_root()
    shutil.copytree(src, root)
    link_files = list((root / ".git" / "worktrees").glob("*/gitdir"))
    link_files += list((root / "worktrees").glob("*/*/.git"))
    assert len(link_files) == 4, link_files
    for f in link_files:
        text = f.read_text(encoding="utf-8")
        new = text.replace(src.as_posix(), root.as_posix()).replace(str(src), str(root))
        assert new != text, f
        # opened "r+": Windows refuses "w" on a hidden file, and git hides its dot files
        with open(f, "r+", encoding="utf-8", newline="") as h:
            h.seek(0)
            h.write(new)
            h.truncate()


class GitPathSafety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "repo"
        self.root.mkdir()
        git(self.root, "init", "-q")

    def test_unicode_worktree_path_is_one_record(self):
        repo = self.root / "測試\u2028workspace"
        repo.mkdir()
        git(repo, "init", "-q")
        self.assertEqual(cold_move.worktree_records(repo), {repo: False})

    def test_literal_brackets_do_not_match_another_file(self):
        put(self.root / "file1", "tracked")
        git(self.root, "add", "file1")
        literal = self.root / "file[1]"
        put(literal, "untracked")
        self.assertFalse(cold_move.tracked_in(self.root, literal))
        git(self.root, "--literal-pathspecs", "add", "--", literal.name)
        self.assertTrue(cold_move.tracked_in(self.root, literal))

    def candidate(self):
        src = self.root / "evidence" / "one"
        put(src / "row.txt", "original")
        state = self.root / "state"
        guard = cold_move.RepoGuard(self.root, state, None, {self.root})
        item = cold_move.classify(None, self.root, self.root.parent / "target",
                                  state, "evidence", src, False, guard)
        self.assertIsNone(item.skip)
        return item

    def test_index_change_after_planning_prevents_copy(self):
        item = self.candidate()
        git(self.root, "add", "evidence/one/row.txt")
        # A blocked ancestor prevents even the unfixed implementation from moving data.
        put(self.root.parent / "target", "occupied")
        with self.assertRaisesRegex(cold_move.MoveFailed, "git-tracked"):
            cold_move.move_copy(item)
        self.assertEqual((item.src / "row.txt").read_bytes(), b"original")
        self.assertFalse(item.dst.exists())

    def test_index_change_after_publish_preserves_both_copies(self):
        item = self.candidate()
        rename = os.rename

        def stage_after_publish(src, dst):
            rename(src, dst)
            if dst == item.dst:
                git(self.root, "add", "evidence/one/row.txt")
                # Backstop for the old implementation's snapshot check.
                os.utime(item.src / "row.txt", (OLD, OLD))

        with mock.patch.object(cold_move.os, "rename", stage_after_publish):
            with self.assertRaisesRegex(cold_move.MoveFailed, "git-tracked"):
                cold_move.move_copy(item)
        for base in (item.src, item.dst):
            self.assertEqual((base / "row.txt").read_bytes(), b"original")
        self.assertTrue(cold_move.tracked_in(self.root, item.src))


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name).resolve()
        self.root = base / "internal"
        self.ext = base / "external"
        copy_fixture_repo(self.root)
        self.ext.mkdir()
        self.board = self.root / "state" / "board.tsv"
        self.approval = self.root / "state" / "cold-move-approved.txt"

    def argv(self, *extra, with_worktrees=True):
        a = [
            "--root", str(self.root), "--target", str(self.ext),
            "--trigger-gb", "1e9", "--state-dir", "state", "--cold-days", "30",
            "--cache-dir", "cache", "--evidence-dir", "evidence", "--reference-dir", "reference",
        ]
        if with_worktrees:
            a += ["--worktrees-dir", "worktrees", "--board-file", str(self.board)]
        return a + list(extra)

    def go(self, *extra, **kw):
        out = io.StringIO()
        args = cold_move.parse(self.argv(*extra, **kw))
        try:
            code = cold_move.run(args, out)
        except cold_move.Refusal as e:
            return 2, str(e)
        return code, out.getvalue()

    def approve(self, classes=cold_move.CLASSES, date=None):
        put(self.approval, f"APPROVED {date or cold_move.utc_today()} {','.join(classes)}\n")

    def used_approvals(self):
        return sorted(p.name for p in self.approval.parent.iterdir() if ".used-" in p.name)

    YES = ("--yes", "--approval-file", "state/cold-move-approved.txt")
    ALL = ("--class", "build-cache", "--class", "evidence", "--class", "reference", "--class", "worktree")

    def snapshot(self):
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*") if ".git" not in p.parts[len(self.root.parts):])


class DryRun(Fixture):
    def test_dry_run_moves_nothing_and_lists_each_item(self):
        before = self.snapshot()
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list(self.ext.iterdir()), [])
        for needle in ("build-cache", "oldcache", "evidence", "ev1", "reference", "ref1", "worktree", "t-done"):
            self.assertIn(needle, out)
        self.assertIn("1010", out)  # size of oldcache
        self.assertIn("dry run: 4 item(s)", out)  # oldcache, ev1, ref1, t-done


class Approval(Fixture):
    def test_yes_without_approval_file_is_refused_and_moves_nothing(self):
        before = self.snapshot()
        code, out = self.go(*self.YES, *self.ALL)
        self.assertEqual(code, 2)
        self.assertIn("approval file", out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list(self.ext.iterdir()), [])

    def test_approval_file_wrong_content_is_refused(self):
        put(self.approval, "yes please\n")
        code, out = self.go(*self.YES, *self.ALL)
        self.assertEqual(code, 2)
        self.assertEqual(list(self.ext.iterdir()), [])

    def test_yes_needs_a_class(self):
        self.approve()
        code, _ = self.go(*self.YES)
        self.assertEqual(code, 2)

    def test_approval_file_must_be_in_state(self):
        put(self.root / "elsewhere.txt", "APPROVED\n")
        code, out = self.go("--yes", "--approval-file", "elsewhere.txt", *self.ALL)
        self.assertEqual(code, 2)
        self.assertIn("state folder", out)


class Moves(Fixture):
    def test_yes_with_approval_moves_all_listed_classes(self):
        self.approve()
        code, out = self.go(*self.YES, *self.ALL)
        self.assertEqual(code, 0, out)
        moved = self.ext / "build-cache" / "cache" / "oldcache"
        self.assertEqual((moved / "x.bin").read_text(), "x" * 1000)
        self.assertEqual((moved / "sub" / "y.bin").read_text(), "y" * 10)
        self.assertFalse((self.root / "cache" / "oldcache").exists())
        self.assertTrue((self.ext / "evidence" / "evidence" / "ev1" / "e.txt").is_file())
        self.assertTrue((self.ext / "reference" / "reference" / "ref1" / "r.txt").is_file())
        self.assertFalse((self.root / "evidence" / "ev1").exists())
        # retired worktree moved with git, and git knows the new place
        newwt = self.ext / "worktree" / "worktrees" / "proj" / "t-done"
        self.assertTrue((newwt / "README.md").is_file())
        self.assertFalse((self.root / "worktrees" / "proj" / "t-done").exists())
        listing = git(self.root, "worktree", "list", "--porcelain").replace("\\", "/")
        self.assertIn(newwt.as_posix(), listing)

    def test_only_named_classes_move(self):
        self.approve()
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 0, out)
        self.assertFalse((self.root / "evidence" / "ev1").exists())
        self.assertTrue((self.root / "cache" / "oldcache").exists())
        self.assertTrue((self.root / "reference" / "ref1").exists())
        self.assertTrue((self.root / "worktrees" / "proj" / "t-done").exists())

    def test_checksum_mismatch_keeps_source_and_removes_bad_copy(self):
        self.approve()
        real_copy = cold_move.copy_item

        def corrupting(src, dst):
            real_copy(src, dst)
            files = [dst] if dst.is_file() else [q for q in dst.rglob("*") if q.is_file()]
            files[0].write_bytes(b"CORRUPT" + files[0].read_bytes()[7:])  # same size, other bytes

        with mock.patch.object(cold_move, "copy_item", corrupting):
            code, out = self.go(*self.YES, "--class", "build-cache", "--class", "evidence")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED", out)
        self.assertEqual((self.root / "cache" / "oldcache" / "x.bin").read_text(), "x" * 1000)
        self.assertTrue((self.root / "evidence" / "ev1" / "e.txt").is_file())
        self.assertFalse((self.ext / "build-cache" / "cache" / "oldcache").exists())

    def test_size_mismatch_keeps_source(self):
        self.approve()
        real_copy = cold_move.copy_item

        def truncating(src, dst):
            real_copy(src, dst)
            q = next(p for p in dst.rglob("x.bin"))
            q.write_bytes(b"short")

        with mock.patch.object(cold_move, "copy_item", truncating):
            code, out = self.go(*self.YES, "--class", "build-cache")
        self.assertEqual(code, 1, out)
        self.assertTrue((self.root / "cache" / "oldcache" / "x.bin").is_file())

    def test_existing_target_is_never_overwritten(self):
        put(self.ext / "evidence" / "evidence" / "ev1" / "e.txt", "already here")
        self.approve()
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 0, out)
        self.assertIn("target already exists", out)
        self.assertEqual((self.ext / "evidence" / "evidence" / "ev1" / "e.txt").read_text(), "already here")
        self.assertTrue((self.root / "evidence" / "ev1" / "e.txt").is_file())


class Safety(Fixture):
    """Deletion safety: a run only ever removes what it created itself."""

    EV_DST = ("evidence", "evidence", "ev1")

    def ev_dst(self):
        return self.ext.joinpath(*self.EV_DST)

    def test_dst_created_after_planning_is_never_removed(self):
        self.approve()
        real_plan = cold_move.build_plan

        def plan_then_other_run_wins(*a, **k):
            items = real_plan(*a, **k)
            put(self.ev_dst() / "e.txt", "other run's verified copy")
            return items

        with mock.patch.object(cold_move, "build_plan", plan_then_other_run_wins):
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual((self.ev_dst() / "e.txt").read_text(), "other run's verified copy")
        self.assertTrue((self.root / "evidence" / "ev1" / "e.txt").is_file())
        self.assertIn("FAILED", out)

    def test_copy_error_removes_only_its_own_temp_path(self):
        self.approve()
        real_copy = cold_move.copy_item

        def other_run_creates_dst_then_copy_fails(src, dst):
            real_copy(src, dst)  # our partial copy, at whatever name the mover chose
            put(self.ev_dst() / "e.txt", "other run's verified copy")
            raise OSError("disk went away")

        with mock.patch.object(cold_move, "copy_item", other_run_creates_dst_then_copy_fails):
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 1, out)
        self.assertEqual((self.ev_dst() / "e.txt").read_text(), "other run's verified copy")
        self.assertTrue((self.root / "evidence" / "ev1" / "e.txt").is_file())
        # our own partial copy is gone: only the other run's folder is left beside it
        self.assertEqual([p.name for p in self.ev_dst().parent.iterdir()], ["ev1"])

    def test_source_gone_before_copy_is_failed_and_touches_no_target(self):
        self.approve()
        real_plan = cold_move.build_plan

        def plan_then_source_vanishes(*a, **k):
            items = real_plan(*a, **k)
            import shutil
            shutil.rmtree(self.root / "evidence" / "ev1")
            return items

        with mock.patch.object(cold_move, "build_plan", plan_then_source_vanishes):
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 1, out)
        self.assertIn("FAILED", out)
        self.assertFalse(self.ev_dst().exists())

    def test_held_run_lock_refuses_and_is_left_alone(self):
        self.approve()
        lock = self.root / "state" / cold_move.LOCK_NAME
        put(lock, "pid of another run\n")
        before = self.snapshot()
        code, out = self.go(*self.YES, *self.ALL)
        self.assertEqual(code, 2, out)
        self.assertIn("lock", out)
        self.assertTrue(lock.is_file())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list(self.ext.iterdir()), [])

    def test_lock_is_released_after_a_run(self):
        self.approve()
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 0, out)
        self.assertFalse((self.root / "state" / cold_move.LOCK_NAME).exists())
        self.approve()  # a new yes; the first approval was used up
        code, out = self.go(*self.YES, "--class", "reference")  # a second run is not blocked
        self.assertEqual(code, 0, out)

    def test_worktree_board_change_after_planning_keeps_source(self):
        self.approve()
        real_plan = cold_move.build_plan

        def plan_then_task_reopened(*a, **k):
            items = real_plan(*a, **k)
            put(self.board, "t-done\trunning\nt-run\trunning\n")
            return items

        with mock.patch.object(cold_move, "build_plan", plan_then_task_reopened):
            code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 1, out)
        self.assertIn("board status is now running", out)
        self.assertTrue((self.root / "worktrees" / "proj" / "t-done" / "README.md").is_file())
        self.assertFalse((self.ext / "worktree").exists())

    def test_worktree_dst_appearing_after_planning_keeps_both(self):
        self.approve()
        real_plan = cold_move.build_plan
        dst = self.ext / "worktree" / "worktrees" / "proj" / "t-done"

        def plan_then_dst_appears(*a, **k):
            items = real_plan(*a, **k)
            put(dst / "other.txt", "someone else's")
            return items

        with mock.patch.object(cold_move, "build_plan", plan_then_dst_appears):
            code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 1, out)
        self.assertIn("target appeared after planning", out)
        self.assertEqual((dst / "other.txt").read_text(), "someone else's")
        self.assertTrue((self.root / "worktrees" / "proj" / "t-done" / "README.md").is_file())


class ApprovalScope(Fixture):
    """Finding 1: an approval names its classes and date, and is used up by one --yes run."""

    def test_approval_for_one_class_does_not_cover_another(self):
        self.approve(["evidence"])
        before = self.snapshot()
        code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 2, out)
        self.assertIn("does not approve class worktree", out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list(self.ext.iterdir()), [])
        self.assertTrue(self.approval.is_file())  # a refused run uses nothing up

    def test_approval_must_name_every_requested_class(self):
        self.approve(["evidence"])
        code, out = self.go(*self.YES, "--class", "evidence", "--class", "reference")
        self.assertEqual(code, 2, out)
        self.assertIn("reference", out)
        self.assertTrue((self.root / "evidence" / "ev1").exists())

    def test_approval_with_old_date_is_refused(self):
        self.approve(date="2026-11-19" if cold_move.utc_today() != "2026-11-19" else "2026-11-18")
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 2, out)
        self.assertIn("not today", out)
        self.assertTrue((self.root / "evidence" / "ev1").exists())

    def test_old_free_text_approval_is_refused(self):
        put(self.approval, "APPROVED by Lazlo in chat\n")
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 2, out)
        self.assertTrue((self.root / "evidence" / "ev1").exists())

    def test_unknown_class_in_approval_is_refused(self):
        put(self.approval, f"APPROVED {cold_move.utc_today()} evidence,everything\n")
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 2, out)
        self.assertIn("unknown class", out)

    def test_yes_run_uses_up_the_approval_and_the_next_run_is_refused(self):
        self.approve(["evidence", "reference"])
        text = self.approval.read_text()
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.approval.exists())
        used = self.used_approvals()
        self.assertEqual(len(used), 1, used)
        self.assertEqual((self.approval.parent / used[0]).read_text(), text)  # renamed, not deleted
        # a later first run of another class, even one the old file named, needs a new yes
        code, out = self.go(*self.YES, "--class", "reference")
        self.assertEqual(code, 2, out)
        self.assertIn("does not exist", out)
        self.assertTrue((self.root / "reference" / "ref1").exists())

    def test_approval_rename_failure_moves_nothing(self):
        self.approve()
        real_rename = os.rename

        def no_rename_for_approval(a, b, *r, **k):
            if Path(a).name == self.approval.name:
                raise OSError("rename blocked")
            return real_rename(a, b, *r, **k)

        before = self.snapshot()
        with mock.patch.object(cold_move.os, "rename", no_rename_for_approval):
            code, out = self.go(*self.YES, *self.ALL)
        self.assertEqual(code, 2, out)
        self.assertIn("use up", out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list(self.ext.iterdir()), [])


class RepoGuardTests(Fixture):
    """Finding 2: a copy-class candidate that is, holds or sits in a repo or worktree never moves."""

    def guard(self, with_wdir=True):
        state = self.root / "state"
        wdir = (self.root / "worktrees") if with_wdir else None
        return cold_move.RepoGuard(self.root, state, wdir, cold_move.registered_worktrees(self.root))

    def test_plain_untracked_folder_passes(self):
        self.assertIsNone(cold_move.repo_guard(self.guard(), self.root / "evidence" / "ev1"))

    def test_nested_git_folder_at_depth_is_refused(self):
        put(self.root / "reference" / "clone" / "deep" / "er" / ".git" / "HEAD", "ref: x")
        why = cold_move.repo_guard(self.guard(), self.root / "reference" / "clone")
        self.assertIsNotNone(why)
        self.assertIn(".git", why)

    def test_nested_git_file_is_refused(self):
        put(self.root / "reference" / "wt" / "sub" / ".git", "gitdir: elsewhere")
        why = cold_move.repo_guard(self.guard(), self.root / "reference" / "wt")
        self.assertIsNotNone(why)
        self.assertIn(".git", why)

    def test_registered_worktree_is_refused_even_without_worktrees_dir(self):
        g = self.guard(with_wdir=False)
        why = cold_move.repo_guard(g, self.root / "worktrees" / "proj" / "t-done")
        self.assertIn("worktree", why)

    def test_folder_holding_a_registered_worktree_is_refused(self):
        g = self.guard(with_wdir=False)
        why = cold_move.repo_guard(g, self.root / "worktrees" / "proj")
        self.assertIn("holds a git worktree", why)

    def test_path_inside_a_registered_worktree_is_refused(self):
        g = self.guard(with_wdir=False)
        why = cold_move.repo_guard(g, self.root / "worktrees" / "proj" / "t-done" / "README.md")
        self.assertIn("sits inside a git worktree", why)

    def test_overlap_with_worktrees_dir_is_refused(self):
        put(self.root / "worktrees" / "stray" / "f.txt", "not registered, no .git")
        why = cold_move.repo_guard(self.guard(), self.root / "worktrees" / "stray")
        self.assertIn("worktrees folder", why)

    def test_overlap_with_state_is_refused(self):
        why = cold_move.repo_guard(self.guard(), self.root / "state" / "records")
        self.assertIn("state", why)

    def test_unreadable_walk_fails_closed(self):
        put(self.root / "reference" / "r2" / "a" / "f.txt", "x")
        real_walk = os.walk

        def failing_walk(top, *a, onerror=None, **k):
            if onerror is not None:
                onerror(PermissionError("denied"))
            yield from real_walk(top, *a, onerror=onerror, **k)

        with mock.patch.object(cold_move.os, "walk", failing_walk):
            with self.assertRaises(OSError):
                cold_move.repo_guard(self.guard(), self.root / "reference" / "r2")

    def test_reference_dir_over_worktrees_moves_nothing_end_to_end(self):
        self.approve()
        before = self.snapshot()
        code, out = self.go(*self.YES, "--class", "reference", "--reference-dir", "worktrees/proj",
                            "--reference-dir", "worktrees/proj/t-done")
        self.assertEqual(code, 0, out)
        self.assertNotIn("moved " + str(self.root / "worktrees"), out)
        self.assertTrue((self.root / "worktrees" / "proj" / "t-done" / "README.md").is_file())
        self.assertTrue((self.root / "worktrees" / "proj" / "t-run" / "README.md").is_file())
        self.assertFalse((self.ext / "reference" / "worktrees").exists())

    def test_nested_clone_end_to_end_is_skipped(self):
        clone = self.root / "evidence" / "clone"
        clone.mkdir(parents=True)
        git(clone, "init", "-q")
        put(clone / "work.txt", "untracked by the root repo")
        self.approve()
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 0, out)
        self.assertIn(".git", out)
        self.assertTrue((clone / "work.txt").is_file())
        self.assertFalse((self.ext / "evidence" / "evidence" / "clone").exists())

    def test_guard_runs_again_right_before_the_copy(self):
        self.approve()
        real_plan = cold_move.build_plan

        def plan_then_clone_appears(*a, **k):
            items = real_plan(*a, **k)
            put(self.root / "evidence" / "ev1" / "nested" / ".git" / "HEAD", "ref: x")
            return items

        with mock.patch.object(cold_move, "build_plan", plan_then_clone_appears):
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 1, out)
        self.assertIn("found right before the copy", out)
        self.assertTrue((self.root / "evidence" / "ev1" / "e.txt").is_file())
        self.assertFalse((self.ext / "evidence" / "evidence" / "ev1").exists())

    def test_retired_worktree_with_gitignored_env_is_never_moved(self):
        with open(self.root / ".git" / "info" / "exclude", "a", encoding="utf-8") as f:
            f.write("\n.env\n")
        put(self.root / "worktrees" / "proj" / "t-done" / ".env", "KEY=1")
        self.assertEqual(git(self.root / "worktrees" / "proj" / "t-done", "status", "--porcelain").strip(), "")
        self.approve()
        code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 0, out)
        self.assertIn("secret file", out)
        self.assertTrue((self.root / "worktrees" / "proj" / "t-done" / ".env").is_file())
        self.assertFalse((self.ext / "worktree").exists())


class Skips(Fixture):
    def test_active_and_unknown_worktrees_are_skipped(self):
        git(self.root, "worktree", "add", "-q", "-b", "t-ghost", "worktrees/proj/t-ghost")
        self.approve()
        code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 0, out)
        self.assertIn("active worktree (board status running)", out)
        self.assertIn("not on the board", out)
        self.assertTrue((self.root / "worktrees" / "proj" / "t-run" / "README.md").is_file())
        self.assertTrue((self.root / "worktrees" / "proj" / "t-ghost" / "README.md").is_file())
        self.assertFalse((self.root / "worktrees" / "proj" / "t-done").exists())

    def test_dirty_retired_worktree_is_skipped(self):
        put(self.root / "worktrees" / "proj" / "t-done" / "wip.txt", "unsaved")
        self.approve()
        code, out = self.go(*self.YES, "--class", "worktree")
        self.assertIn("dirty", out)
        self.assertTrue((self.root / "worktrees" / "proj" / "t-done" / "wip.txt").is_file())

    def test_unreadable_board_refuses_the_run(self):
        self.board.unlink()
        self.approve()
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 2)
        self.assertIn("board", out)
        self.assertTrue((self.root / "evidence" / "ev1").exists())

    def test_git_tracked_folder_never_moves(self):
        self.approve()
        code, out = self.go(*self.YES, "--class", "reference")
        self.assertEqual(code, 0, out)
        self.assertIn("git-tracked", out)
        self.assertEqual((self.root / "reference" / "tracked" / "a.txt").read_text(), "tracked")
        self.assertFalse((self.ext / "reference" / "reference" / "tracked").exists())

    def test_folder_with_one_tracked_file_inside_never_moves(self):
        put(self.root / "evidence" / "mixed" / "keep.txt", "tracked inside")
        put(self.root / "evidence" / "mixed" / "other.txt", "untracked")
        git(self.root, "add", "-f", "evidence/mixed/keep.txt")
        git(self.root, "commit", "-q", "-m", "track one")
        self.approve()
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertTrue((self.root / "evidence" / "mixed" / "keep.txt").is_file())
        self.assertTrue((self.root / "evidence" / "mixed" / "other.txt").is_file())

    def test_not_cold_cache_is_skipped(self):
        self.approve()
        self.go(*self.YES, "--class", "build-cache")
        self.assertTrue((self.root / "cache" / "newcache" / "z.bin").is_file())

    def test_secret_file_folder_is_skipped(self):
        put(self.root / "evidence" / "sec" / ".env", "KEY=1")
        self.approve()
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertIn("secret file", out)
        self.assertTrue((self.root / "evidence" / "sec" / ".env").is_file())

    def test_symlink_folder_is_skipped(self):
        link = self.root / "evidence" / "lnk"
        try:
            os.symlink(self.root / "README.md", link)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not permitted here")
        self.approve()
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertTrue("symlink" in out or "contains a link" in out, out)
        self.assertTrue(link.is_symlink())

    def test_state_folder_is_never_a_source(self):
        code, out = self.go("--evidence-dir", "state")
        self.assertEqual(code, 2)
        self.assertIn("state", out)
        self.assertTrue((self.root / "state" / "records" / "rec.txt").is_file())


class Trigger(Fixture):
    def test_not_under_trigger_refuses(self):
        args = cold_move.parse(self.argv())
        args.trigger_gb = 0.0
        with self.assertRaises(cold_move.Refusal) as cm:
            cold_move.run(args, io.StringIO())
        self.assertIn("not running", str(cm.exception))

    def test_force_list_allows_dry_run_only(self):
        args = cold_move.parse(self.argv("--force-list"))
        args.trigger_gb = 0.0
        out = io.StringIO()
        self.assertEqual(cold_move.run(args, out), 0)
        self.assertIn("dry run", out.getvalue())
        self.approve()
        code, msg = self.go("--force-list", *self.YES, *self.ALL)
        self.assertEqual(code, 2)
        self.assertIn("dry run only", msg)

    def test_target_inside_root_refused(self):
        args = cold_move.parse(self.argv())
        args.target = str(self.root / "cache")
        with self.assertRaises(cold_move.Refusal):
            cold_move.run(args, io.StringIO())

    def test_bad_flags_refused(self):
        for bad in (["--trigger-gb", "nan"], ["--cold-days", "-1"]):
            argv = self.argv()
            i = argv.index(bad[0])
            argv[i + 1] = bad[1]
            with self.assertRaises(cold_move.Refusal):
                cold_move.run(cold_move.parse(argv), io.StringIO())
        with self.assertRaises(cold_move.Refusal):
            cold_move.run(cold_move.parse(self.argv("--cache-dir", "../x")), io.StringIO())

    def test_main_returns_2_on_refusal(self):
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            code = cold_move.main(self.argv(*self.YES, *self.ALL))
        self.assertEqual(code, 2)
        self.assertIn("refused", err.getvalue())


def tree_state(path):
    """{relative path: (size, mtime_ns, bytes)} for files, None for folders. Test-side, plain
    os.walk (the fixtures that use it hold no links), independent of cold_move.scan_tree."""
    out = {}
    for dirpath, dirnames, files in os.walk(path):
        for n in dirnames:
            out[(Path(dirpath) / n).relative_to(path).as_posix()] = None
        for n in files:
            q = Path(dirpath) / n
            st = q.stat()
            out[q.relative_to(path).as_posix()] = (st.st_size, st.st_mtime_ns, q.read_bytes())
    return out


def junction(link, target):
    """Make an NTFS junction (no admin right needed). Returns False when it cannot be made."""
    if os.name != "nt":
        return False
    link.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                       capture_output=True, text=True)
    return p.returncode == 0 and os.path.isjunction(link)


def read_only(path):
    os.chmod(path, stat.S_IREAD)


def is_read_only(path):
    return not os.stat(path).st_mode & stat.S_IWRITE


class CrossDrive(Fixture):
    """Requirement 1: a worktree across drives is copied, verified, repaired, listed, then removed.

    A second drive is not available, so `git worktree move` is made to fail the way it does across
    drives on Windows, and the FORCE_WORKTREE_COPY hook (which may only make the guard stricter)
    sends the move down the copy path.
    """

    def setUp(self):
        super().setUp()
        self.wt = self.root / "worktrees" / "proj" / "t-done"
        self.new = self.ext / "worktree" / "worktrees" / "proj" / "t-done"
        self.calls = []

    def cross_drive(self, fail=None):
        """fail(args) -> CompletedProcess or None: a git call to fake. `worktree move` always fails."""
        real = cold_move.run_git

        def fake(root, *args):
            self.calls.append(args)
            if args[:2] == ("worktree", "move"):
                return subprocess.CompletedProcess(args, 128, "", "fatal: simulated cross-drive move failure")
            if fail is not None and (r := fail(args)) is not None:
                return r
            return real(root, *args)

        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(cold_move, "FORCE_WORKTREE_COPY", True, create=True))
        stack.enter_context(mock.patch.object(cold_move, "run_git", fake))
        return stack

    def listing(self):
        return git(self.root, "worktree", "list", "--porcelain").replace("\\", "/")

    def assert_source_untouched_and_no_copy(self, before, out):
        self.assertEqual(tree_state(self.wt), before, out)
        self.assertEqual(list(self.new.parent.iterdir()) if self.new.parent.exists() else [], [], out)
        self.assertIn(self.wt.as_posix(), self.listing())
        self.assertNotIn(self.new.as_posix(), self.listing())
        self.assertEqual(git(self.wt, "status", "--porcelain").strip(), "")

    def test_cross_drive_copy_verify_repair_list_then_remove(self):
        read_only(self.wt / "README.md")  # read-only files, as git objects are
        self.approve(["worktree"])
        with self.cross_drive():
            code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 0, out)
        self.assertNotIn(("worktree", "move"), [c[:2] for c in self.calls])
        self.assertIn(("worktree", "repair", str(self.new)), self.calls)
        self.assertEqual((self.new / "README.md").read_text(), "hello")
        self.assertTrue((self.new / ".git").read_text().startswith("gitdir:"))
        self.assertFalse(self.wt.exists())
        self.assertIn(self.new.as_posix(), self.listing())
        self.assertNotIn(self.wt.as_posix() + "\n", self.listing())
        self.assertEqual(git(self.new, "status", "--porcelain").strip(), "")
        self.assertEqual(list(self.new.parent.iterdir()), [self.new])  # no temp copy left

    def test_cross_drive_verify_failure_keeps_source_and_removes_the_copy(self):
        read_only(self.wt / "README.md")  # the partial copy then holds a read-only file too
        before = tree_state(self.wt)
        self.approve(["worktree"])
        real_copy = cold_move.copy_item

        def corrupting(src, dst):
            real_copy(src, dst)
            q = dst / "README.md"
            os.chmod(q, stat.S_IWRITE | stat.S_IREAD)
            q.write_text("HELLO")  # same size, other bytes
            read_only(q)

        with self.cross_drive(), mock.patch.object(cold_move, "copy_item", corrupting):
            code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 1, out)
        self.assertIn("step verify", out)
        self.assert_source_untouched_and_no_copy(before, out)

    def test_cross_drive_repair_failure_keeps_source_and_removes_the_copy(self):
        before = tree_state(self.wt)
        self.approve(["worktree"])

        def repair_fails(args):
            if args[:2] == ("worktree", "repair"):
                return subprocess.CompletedProcess(args, 1, "", "error: simulated repair failure")
            return None

        with self.cross_drive(repair_fails):
            code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 1, out)
        self.assertIn("step repair", out)
        self.assert_source_untouched_and_no_copy(before, out)

    def test_cross_drive_list_failure_points_git_back_and_keeps_source(self):
        before = tree_state(self.wt)
        self.approve(["worktree"])
        state = {"repaired": False}

        def list_fails_after_repair(args):
            if args[:2] == ("worktree", "repair") and str(self.new) in args:
                state["repaired"] = True
            if args[:2] == ("worktree", "list") and state["repaired"]:
                return subprocess.CompletedProcess(args, 1, "", "error: simulated list failure")
            return None

        with self.cross_drive(list_fails_after_repair):
            code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 1, out)
        self.assertIn("step list", out)
        self.assertIn("pointed back", out)
        # git's record was put back from its saved bytes, not by repairing (which would rewrite
        # the source's .git file): the source is byte- and mtime-identical, and git lists it again
        self.assertNotIn(("worktree", "repair", str(self.wt)), self.calls)
        self.assert_source_untouched_and_no_copy(before, out)

    def test_cross_drive_source_changed_after_verify_is_not_removed(self):
        self.approve(["worktree"])
        real_verify = cold_move.verify_copy

        def verify_then_someone_writes(src, dst):
            real_verify(src, dst)
            if src == self.wt:
                put(self.wt / "late.txt", "written after the verify")

        with self.cross_drive(), mock.patch.object(cold_move, "verify_copy", verify_then_someone_writes):
            code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 1, out)
        self.assertIn("changed after it was verified", out)
        self.assertEqual((self.wt / "late.txt").read_text(), "written after the verify")
        self.assertTrue((self.wt / "README.md").is_file())

    def test_cross_drive_board_flip_after_planning_keeps_source(self):
        before = tree_state(self.wt)
        self.approve(["worktree"])
        real_plan = cold_move.build_plan

        def plan_then_task_reopened(*a, **k):
            items = real_plan(*a, **k)
            put(self.board, "t-done\trunning\nt-run\trunning\n")
            return items

        with self.cross_drive(), mock.patch.object(cold_move, "build_plan", plan_then_task_reopened):
            code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 1, out)
        self.assertIn("board status is now running", out)
        self.assert_source_untouched_and_no_copy(before, out)
        self.assertTrue((self.root / "worktrees" / "proj" / "t-run" / "README.md").is_file())

    def test_same_drive_still_uses_git_worktree_move(self):
        real = cold_move.run_git

        def spy(root, *args):
            self.calls.append(args)
            return real(root, *args)

        self.approve(["worktree"])
        with mock.patch.object(cold_move, "run_git", spy):
            code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 0, out)
        self.assertIn(("worktree", "move"), [c[:2] for c in self.calls])
        self.assertIn(self.new.as_posix(), self.listing())

    def test_locked_worktree_is_skipped(self):
        git(self.root, "worktree", "lock", str(self.wt))
        self.approve(["worktree"])
        code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 0, out)
        self.assertIn("skipped: locked in git", out)
        self.assertTrue((self.wt / "README.md").is_file())
        self.assertFalse(self.new.exists())


class UsedApproval(Fixture):
    """Requirement 2: a used-up approval (.used-<UTC>) is never accepted again."""

    def test_used_approval_file_is_refused(self):
        used = self.root / "state" / "cold-move-approved.txt.used-20261120T000000Z-abcd1234"
        put(used, f"APPROVED {cold_move.utc_today()} evidence\n")
        code, out = self.go("--yes", "--approval-file", "state/" + used.name, "--class", "evidence")
        self.assertEqual(code, 2, out)
        self.assertIn("used-up approval", out)
        self.assertTrue((self.root / "evidence" / "ev1" / "e.txt").is_file())
        self.assertTrue(used.is_file())


class Links(Fixture):
    """Requirement 3: an item that is or holds a junction or symlink is skipped, never followed."""

    def setUp(self):
        super().setUp()
        self.outside = Path(self.tmp.name).resolve() / "outside"
        put(self.outside / "keep.txt", "not ours")
        read_only(self.outside / "keep.txt")
        self.addCleanup(os.chmod, self.outside / "keep.txt", stat.S_IWRITE | stat.S_IREAD)

    def link(self, at):
        if not junction(at, self.outside):
            self.skipTest("cannot make an NTFS junction here")

    def assert_outside_untouched(self):
        self.assertEqual((self.outside / "keep.txt").read_text(), "not ours")
        self.assertTrue(is_read_only(self.outside / "keep.txt"))  # never chmod'ed
        self.assertEqual(sorted(p.name for p in self.outside.iterdir()), ["keep.txt"])

    def test_junction_inside_an_item_is_skipped(self):
        self.link(self.root / "evidence" / "ev1" / "sub" / "j")
        self.approve(["evidence"])
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 0, out)
        self.assertIn("skipped: contains a link (sub/j)", out)
        self.assertTrue((self.root / "evidence" / "ev1" / "e.txt").is_file())
        self.assertTrue(os.path.isjunction(self.root / "evidence" / "ev1" / "sub" / "j"))
        self.assertFalse((self.ext / "evidence" / "evidence" / "ev1").exists())
        self.assert_outside_untouched()

    def test_item_that_is_a_junction_is_skipped(self):
        self.link(self.root / "evidence" / "jtop")
        self.approve(["evidence"])
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 0, out)
        self.assertIn("skipped: contains a link (.)", out)
        self.assertTrue(os.path.isjunction(self.root / "evidence" / "jtop"))
        self.assertFalse((self.ext / "evidence" / "evidence" / "jtop").exists())
        self.assert_outside_untouched()

    def test_worktree_holding_a_junction_is_skipped(self):
        with open(self.root / ".git" / "info" / "exclude", "a", encoding="utf-8") as f:
            f.write("\njl\n")
        wt = self.root / "worktrees" / "proj" / "t-done"
        self.link(wt / "jl")
        self.approve(["worktree"])
        code, out = self.go(*self.YES, "--class", "worktree")
        self.assertEqual(code, 0, out)
        self.assertIn("skipped: contains a link (jl)", out)
        self.assertTrue((wt / "README.md").is_file())
        self.assertFalse((self.ext / "worktree").exists())
        self.assert_outside_untouched()

    def test_junction_appearing_after_the_verify_stops_the_removal(self):
        self.approve(["evidence"])
        real_verify = cold_move.verify_copy
        ev1 = self.root / "evidence" / "ev1"

        def verify_then_link_appears(src, dst):
            real_verify(src, dst)
            if src == ev1:
                self.link(ev1 / "j")

        with mock.patch.object(cold_move, "verify_copy", verify_then_link_appears):
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 1, out)
        self.assertIn("link", out)
        self.assertTrue((ev1 / "e.txt").is_file())
        self.assertTrue(os.path.isjunction(ev1 / "j"))
        self.assert_outside_untouched()

    def test_delete_tree_refuses_a_link_and_deletes_nothing(self):
        d = self.root / "evidence" / "ev1"
        snap = cold_move.scan_tree(d)
        self.link(d / "j")
        with self.assertRaises(cold_move.LinkFound):
            cold_move.delete_tree(d, snap)
        self.assertTrue((d / "e.txt").is_file())
        self.assert_outside_untouched()

    def test_delete_tree_refuses_a_changed_tree_and_deletes_nothing(self):
        d = self.root / "evidence" / "ev1"
        snap = cold_move.scan_tree(d)
        put(d / "new.txt", "added after the snapshot")
        with self.assertRaises(cold_move.TreeChanged):
            cold_move.delete_tree(d, snap)
        self.assertTrue((d / "e.txt").is_file())
        self.assertTrue((d / "new.txt").is_file())


class ReadOnly(Fixture):
    """Requirement 4: a source with read-only files is removed; nothing outside it is chmod'ed."""

    def test_read_only_files_in_a_copied_source_are_removed(self):
        ev1 = self.root / "evidence" / "ev1"
        put(ev1 / "objects" / "ab" / "obj", "git object")
        read_only(ev1 / "objects" / "ab" / "obj")
        read_only(ev1 / "e.txt")
        other = self.root / "reference" / "ref1" / "r.txt"
        read_only(other)  # another item, not moved in this run: must stay read-only
        self.addCleanup(os.chmod, other, stat.S_IWRITE | stat.S_IREAD)
        self.approve(["evidence"])
        code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(code, 0, out)
        self.assertFalse(ev1.exists(), out)
        dst = self.ext / "evidence" / "evidence" / "ev1"
        self.assertEqual((dst / "objects" / "ab" / "obj").read_text(), "git object")
        self.assertTrue(is_read_only(dst / "e.txt"))  # the copy keeps the attribute
        self.assertTrue(is_read_only(other))


class Quarantine(Fixture):
    """Review q-20261120-221758: a junction swapped in between the scan and the delete is never
    followed, and a removal that fails part-way leaves a quarantined leftover, never a
    half-deleted source at its own path."""

    def setUp(self):
        super().setUp()
        self.ev1 = self.root / "evidence" / "ev1"
        put(self.ev1 / "sub" / "f.txt", "inside data")
        self.outside = Path(self.tmp.name).resolve() / "outside_sw"
        put(self.outside / "f.txt", "outside data")  # same name as the file under sub/
        self.dst = self.ext / "evidence" / "evidence" / "ev1"

    def swap_sub_for_junction(self, tree):
        """Replace tree/sub by a junction to outside_sw (which holds an f.txt of its own)."""
        os.rename(tree / "sub", tree / "sub-moved-away")
        if not junction(tree / "sub", self.outside):
            self.skipTest("cannot make an NTFS junction here")

    def leftovers(self):
        return [p for p in self.ev1.parent.iterdir() if ".cold-quarantine-" in p.name]

    def assert_outside_and_copy_untouched(self, out):
        self.assertEqual((self.outside / "f.txt").read_text(), "outside data", out)
        self.assertEqual((self.dst / "sub" / "f.txt").read_text(), "inside data", out)
        self.assertEqual((self.dst / "e.txt").read_text(), "evidence", out)

    def run_with_swap(self, when):
        """Swap sub/ for a junction right after the scan_tree call that `when(path)` picks,
        once the copy has been verified (so the swap lands between the scan and the delete)."""
        real_scan, real_verify = cold_move.scan_tree, cold_move.verify_copy
        state = {"verified": False, "done": False}

        def verify(src, dst):
            real_verify(src, dst)
            state["verified"] = True

        def scan(top):
            result = real_scan(top)
            if state["verified"] and not state["done"] and when(Path(top)):
                state["done"] = True
                self.swap_sub_for_junction(Path(top))
            return result

        self.approve(["evidence"])
        with mock.patch.object(cold_move, "verify_copy", verify), \
                mock.patch.object(cold_move, "scan_tree", scan):
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertTrue(state["done"], out)
        return code, out

    def test_junction_swapped_in_after_the_source_scan_is_never_followed(self):
        code, out = self.run_with_swap(lambda p: p == self.ev1)
        self.assert_outside_and_copy_untouched(out)  # behaviour first, then the report
        self.assertFalse(self.ev1.exists(), out)  # never half-live at the source path
        self.assertEqual(len(self.leftovers()), 1, out)
        self.assertEqual(code, 1, out)
        self.assertIn("at step remove: leftover kept at", out)

    def test_junction_swapped_in_after_the_quarantine_scan_is_caught_by_the_ancestor_check(self):
        code, out = self.run_with_swap(lambda p: ".cold-quarantine-" in p.name)
        self.assertEqual(code, 1, out)
        self.assertIn("at step remove: leftover kept at", out)
        self.assert_outside_and_copy_untouched(out)
        self.assertFalse(self.ev1.exists(), out)
        (left,) = self.leftovers()
        self.assertTrue(os.path.isjunction(left / "sub"), out)  # the junction itself is left too

    def failing_unlink(self, name):
        """Make the removal of the entry `name` fail: by path (os.unlink, the non-Windows and
        older code) and by handle (_w_delete, the Windows code; create=True so the hook also
        loads against a script without it)."""
        real_unlink = os.unlink
        real_w_delete = getattr(cold_move, "_w_delete", None)

        def unlink(p, *a, **k):
            if Path(p).name == name:
                raise PermissionError(13, "simulated: file is locked")
            return real_unlink(p, *a, **k)

        def w_delete(h, what):
            if Path(what).name == name:
                raise PermissionError(13, "simulated: file is locked")
            return real_w_delete(h, what)

        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(cold_move.os, "unlink", unlink))
        stack.enter_context(mock.patch.object(cold_move, "_w_delete", w_delete, create=True))
        return stack

    def test_removal_failing_part_way_leaves_a_quarantined_leftover(self):
        self.approve(["evidence"])
        with self.failing_unlink("f.txt"):  # e.txt (sorted first) is gone by then
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertFalse(self.ev1.exists(), out)  # no half-deleted source at its path
        (left,) = self.leftovers()
        self.assertEqual((left / "sub" / "f.txt").read_text(), "inside data")
        self.assert_outside_and_copy_untouched(out)
        self.assertEqual(code, 1, out)
        self.assertIn("at step remove: leftover kept at", out)
        self.assertIn(str(left), out)

    @unittest.skipUnless(sys.platform == "win32", "Windows file-lock semantics: POSIX allows unlinking open files")
    def test_held_open_file_never_leaves_a_half_deleted_source(self):
        put(self.ev1 / "z.lock", "held open")  # sorts after e.txt: unlinked last
        self.approve(["evidence"])
        before = tree_state(self.ev1)
        with open(self.ev1 / "z.lock", "rb"):  # Windows: no delete or rename while open
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual((self.dst / "z.lock").read_text(), "held open")
        if self.ev1.exists():  # the quarantine rename was refused: nothing deleted
            self.assertEqual(tree_state(self.ev1), before, out)
            self.assertEqual(self.leftovers(), [], out)
        else:  # renamed, then the delete failed: the leftover is under the quarantine name
            self.assertEqual(len(self.leftovers()), 1, out)
        self.assertEqual(code, 1, out)
        self.assertIn("at step remove", out)

    def test_worktree_removal_failure_keeps_copy_and_git_record(self):
        wt = self.root / "worktrees" / "proj" / "t-done"
        new = self.ext / "worktree" / "worktrees" / "proj" / "t-done"
        put(wt / "zz.txt", "x")  # untracked file would make it dirty: commit it in the worktree
        git(wt, "add", "zz.txt")
        git(wt, "commit", "-q", "-m", "zz")
        real = cold_move.run_git

        def fake(root, *args):
            if args[:2] == ("worktree", "move"):
                return subprocess.CompletedProcess(args, 128, "", "fatal: simulated cross-drive")
            return real(root, *args)

        self.approve(["worktree"])
        with mock.patch.object(cold_move, "FORCE_WORKTREE_COPY", True, create=True), \
                mock.patch.object(cold_move, "run_git", fake), self.failing_unlink("zz.txt"):
            code, out = self.go(*self.YES, "--class", "worktree")
        self.assertFalse(wt.exists(), out)  # behaviour first, then the report
        self.assertEqual(code, 1, out)
        self.assertIn("at step remove: leftover kept at", out)
        self.assertEqual((new / "zz.txt").read_text(), "x")
        listing = git(self.root, "worktree", "list", "--porcelain").replace("\\", "/")
        self.assertIn(new.as_posix(), listing)
        self.assertEqual(git(new, "status", "--porcelain").strip(), "")
        self.assertEqual(len([p for p in wt.parent.iterdir() if ".cold-quarantine-" in p.name]), 1)


class ScanSwap(Fixture):
    """Review q-20261120-224242: a folder swapped for a junction after scan_tree queued it and
    before it is listed is never listed through. These test the path-based scan
    (_scan_tree_path, the non-Windows code), called directly; the Windows handle scan has its
    own test in RaceClosed."""

    def setUp(self):
        super().setUp()
        self.ev1 = self.root / "evidence" / "ev1"
        put(self.ev1 / "sub" / "f.txt", "inside data")
        self.outside = Path(self.tmp.name).resolve() / "outside_ls"
        put(self.outside / "o.txt", "outside data")

    def swap_after_listing(self, parent):
        """Patch os.scandir: the listing of `parent` is taken, then (once) parent/sub is swapped
        for a junction to outside_ls, so sub is queued as a plain folder but is a junction by
        the time it is listed."""
        real_scandir = os.scandir
        state = {"done": False}

        @contextlib.contextmanager
        def listed(entries):
            yield iter(entries)

        def scandir(path="."):
            if not state["done"] and Path(path) == parent:
                with real_scandir(path) as it:
                    entries = list(it)
                state["done"] = True
                os.rename(parent / "sub", parent / "sub-moved-away")
                if not junction(parent / "sub", self.outside):
                    self.skipTest("cannot make an NTFS junction here")
                return listed(entries)
            return real_scandir(path)

        return state, mock.patch.object(cold_move.os, "scandir", scandir)

    def test_scan_tree_refuses_a_folder_swapped_after_it_was_queued(self):
        state, patch = self.swap_after_listing(self.ev1)
        with patch:
            try:
                result = cold_move._scan_tree_path(self.ev1)
            except cold_move.LinkFound as e:
                result = e
        self.assertTrue(state["done"])
        self.assertIsInstance(result, cold_move.LinkFound, f"listed through the junction: {result}")
        self.assertEqual(result.where, "sub")

    def test_folder_swapped_after_its_first_lstat_is_caught_before_listing(self):
        """The swap lands after the lstat that records sub's (st_dev, st_ino) and before the
        lstat right before its os.scandir, so only that pre-listing check can catch it."""
        real_lstat = os.lstat
        sub = self.ev1 / "sub"
        state = {"done": False}

        def lstat(path, *a, **k):
            result = real_lstat(path, *a, **k)
            if not state["done"] and Path(path) == sub:
                state["done"] = True
                os.rename(sub, self.ev1 / "sub-moved-away")
                if not junction(sub, self.outside):
                    self.skipTest("cannot make an NTFS junction here")
            return result

        with mock.patch.object(cold_move.os, "lstat", lstat):
            with self.assertRaises(cold_move.LinkFound) as cm:
                cold_move._scan_tree_path(self.ev1)
        self.assertTrue(state["done"])
        self.assertEqual(cm.exception.where, "sub")


class RaceClosed(Fixture):
    """Lazlo's option 1 (2026-11-21): the path races are closed on Windows by handle-relative
    operations. Each test swaps a folder for a junction at one point, in the existing hook
    style, with hooks for both the older path code and the handle code (create=True where the
    name is new), so each test runs against either script."""

    def setUp(self):
        super().setUp()
        if not WINDOWS:
            self.skipTest("the handle-relative code is Windows-only")
        self.ev1 = self.root / "evidence" / "ev1"
        put(self.ev1 / "sub" / "a.txt", "inside a")
        put(self.ev1 / "sub" / "deeper" / "f.txt", "inside data")
        self.outside = Path(self.tmp.name).resolve() / "outside_rc"
        put(self.outside / "deeper" / "f.txt", "outside data")  # same names as under sub/
        put(self.outside / "f.txt", "outside data")
        self.dst = self.ext / "evidence" / "evidence" / "ev1"

    def swap(self, folder):
        """Move folder away and put a junction to outside_rc in its place."""
        os.rename(folder, folder.parent / (folder.name + "-moved-away"))
        if not junction(folder, self.outside):
            self.skipTest("cannot make an NTFS junction here")

    def assert_outside_untouched(self, out=""):
        self.assertEqual((self.outside / "f.txt").read_text(), "outside data", out)
        self.assertEqual((self.outside / "deeper" / "f.txt").read_text(), "outside data", out)

    def test_ancestor_swapped_during_the_copy_is_never_read_through(self):
        """sub/ is swapped for a junction after sub/a.txt was copied and before
        sub/deeper/f.txt is: the copy must never hold outside data."""
        state = {"done": False, "copied": None, "copying": False}
        real_copy2 = shutil.copy2
        real_open_child = getattr(cold_move, "_w_open_child", None)
        real_verify = cold_move.verify_copy
        real_copy_item = cold_move.copy_item

        def copy_item(src, dst):  # gate: only the copy step, not the planning scans
            state["copying"] = src == self.ev1
            try:
                return real_copy_item(src, dst)
            finally:
                state["copying"] = False

        def copy2(src, dst, *a, **k):  # the older path code: right after sub/a.txt is copied
            r = real_copy2(src, dst, *a, **k)
            if state["copying"] and not state["done"] and Path(dst).name == "a.txt":
                state["done"] = True
                self.swap(self.ev1 / "sub")
            return r

        def open_child(parent, name, access, what):
            # the handle code: after sub/a.txt was copied and its handle closed, right before
            # sub/deeper is opened (Windows refuses to rename a folder while a handle to
            # something inside it is open, so this is the remaining window)
            if (state["copying"] and not state["done"] and name == "deeper"
                    and Path(what).parent.parent == self.ev1):
                state["done"] = True
                self.swap(self.ev1 / "sub")
            return real_open_child(parent, name, access, what)

        def verify(src, dst):
            f = dst / "sub" / "deeper" / "f.txt"
            if src == self.ev1 and state["copied"] is None and f.is_file():
                state["copied"] = f.read_text()
            return real_verify(src, dst)

        self.approve(["evidence"])
        with mock.patch.object(cold_move, "copy_item", copy_item), \
                mock.patch.object(cold_move.shutil, "copy2", copy2), \
                mock.patch.object(cold_move, "_w_open_child", open_child, create=True), \
                mock.patch.object(cold_move, "verify_copy", verify):
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertTrue(state["done"], out)
        self.assertEqual(state["copied"], "inside data", out)  # read from the original folder
        self.assert_outside_untouched(out)
        self.assertEqual(code, 1, out)  # the verify re-scan meets the junction: source kept
        self.assertTrue((self.ev1 / "e.txt").is_file(), out)
        self.assertTrue(os.path.isjunction(self.ev1 / "sub"), out)  # the swap did happen
        self.assertFalse(self.dst.exists(), out)

    def test_entry_swapped_between_its_check_and_its_delete_is_never_deleted_through(self):
        """In the quarantine, sub/deeper/ is swapped for a junction (to a folder holding its own
        f.txt) between the checks of sub/deeper/f.txt and its delete: the outside f.txt must
        survive. The older path code is hooked after its _plain_entry check, right before its
        unlink; the handle code right before f.txt is opened relative to the deeper/ handle it
        already holds (once f.txt is open, Windows refuses to rename the folders above it)."""
        state = {"done": False}
        real_writable = cold_move._make_writable
        real_open_child = getattr(cold_move, "_w_open_child", None)

        def due(p):
            return not state["done"] and p.name == "f.txt" and ".cold-quarantine-" in str(p)

        def writable(path, st):  # the older path code
            real_writable(path, st)
            if due(Path(path)):
                state["done"] = True
                self.swap(Path(path).parent)  # <quarantine>/sub/deeper

        def open_child(parent, name, access, what):  # the handle code, in its delete walk
            if access & 0x00010000 and due(Path(what)):  # DELETE access: not the scan
                state["done"] = True
                self.swap(Path(what).parent)
            return real_open_child(parent, name, access, what)

        self.approve(["evidence"])
        with mock.patch.object(cold_move, "_make_writable", writable), \
                mock.patch.object(cold_move, "_w_open_child", open_child, create=True):
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertTrue(state["done"], out)
        self.assert_outside_untouched(out)
        self.assertEqual((self.dst / "sub" / "deeper" / "f.txt").read_text(), "inside data")
        self.assertEqual(code, 1, out)  # the junction left in the quarantine stops the last rmdir
        self.assertIn("at step remove: leftover kept at", out)
        (left,) = [p for p in self.ev1.parent.iterdir() if ".cold-quarantine-" in p.name]
        self.assertTrue(os.path.isjunction(left / "sub" / "deeper"), out)  # the swap did happen

    def test_read_only_source_is_deleted_without_any_chmod(self):
        for f in (self.ev1 / "e.txt", self.ev1 / "sub" / "deeper" / "f.txt"):
            read_only(f)
        calls = []
        real_chmod = os.chmod

        def chmod(path, *a, **k):
            if Path(path).resolve().is_relative_to(self.root):
                calls.append(str(path))
                raise PermissionError(13, "simulated: chmod inside the source is not allowed")
            return real_chmod(path, *a, **k)  # the copy, on the external side, may set it

        self.approve(["evidence"])
        with mock.patch.object(cold_move.os, "chmod", chmod):
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertEqual(calls, [], out)
        self.assertEqual(code, 0, out)
        self.assertFalse(self.ev1.exists(), out)
        self.assertEqual([p for p in self.ev1.parent.iterdir() if "cold-quarantine" in p.name], [])
        self.assertTrue(is_read_only(self.dst / "e.txt"))

    def test_file_replaced_after_the_quarantine_scan_is_not_deleted(self):
        """After the quarantine scan, e.txt is replaced by another file with the same name and
        content (a new file id, new mtime): the delete must refuse it, not remove it."""
        state = {"done": False}
        real_scan = cold_move.scan_tree

        def scan(top):
            result = real_scan(top)
            p = Path(top)
            if not state["done"] and ".cold-quarantine-" in p.name and p.parent == self.ev1.parent:
                state["done"] = True
                os.unlink(p / "e.txt")
                put(p / "e.txt", "evidence")
            return result

        self.approve(["evidence"])
        with mock.patch.object(cold_move, "scan_tree", scan):
            code, out = self.go(*self.YES, "--class", "evidence")
        self.assertTrue(state["done"], out)
        left = [p for p in self.ev1.parent.iterdir() if ".cold-quarantine-" in p.name]
        self.assertEqual(len(left), 1, out)
        self.assertEqual((left[0] / "e.txt").read_text(), "evidence", out)  # kept, not deleted
        self.assertEqual(code, 1, out)
        self.assertIn("not the verified file", out)

    def test_item_reached_through_a_link_above_it_is_refused(self):
        """The item's own path goes through a junction (a folder above it was swapped): the
        final-path check on the item's handle refuses it; nothing is scanned through the link."""
        real = Path(self.tmp.name).resolve() / "real_parent"
        put(real / "item" / "x.txt", "x")
        via = self.root / "evidence" / "via"
        if not junction(via, real):
            self.skipTest("cannot make an NTFS junction here")
        with self.assertRaises(OSError) as cm:
            cold_move.scan_tree(via / "item")
        self.assertIn("a folder above it is a link", str(cm.exception))

    def test_handle_scan_never_lists_a_folder_swapped_after_its_parent_was_listed(self):
        """The Windows scan: sub/ is swapped after the root was listed and before sub is opened.
        Opening sub relative to the root handle opens the junction itself, which is refused."""
        real_listdir = cold_move._w_listdir
        state = {"done": False}

        def listdir(h, what):
            names = real_listdir(h, what)
            if not state["done"] and Path(what) == self.ev1:
                state["done"] = True
                self.swap(self.ev1 / "sub")
            return names

        with mock.patch.object(cold_move, "_w_listdir", listdir):
            with self.assertRaises(cold_move.LinkFound) as cm:
                cold_move.scan_tree(self.ev1)
        self.assertTrue(state["done"])
        self.assertEqual(cm.exception.where, "sub")


if __name__ == "__main__":
    unittest.main()
