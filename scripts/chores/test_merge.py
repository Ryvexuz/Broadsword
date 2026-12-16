from pathlib import Path
import sys
import tempfile
import unittest

from .merge import _crates, _ratchet, merge_main
from .test_publish import git, init
from .test_usage import FIXTURES


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.tmp / "work"
        self.remote = self.tmp / "remote.git"
        init(self.repo)
        self.base = git(self.repo, "rev-parse", "HEAD")
        git(self.tmp, "init", "--bare", "--initial-branch=main", str(self.remote))
        git(self.repo, "remote", "add", "origin", str(self.remote))
        git(self.repo, "push", "origin", "HEAD:refs/heads/main")
        self.main = self.tmp / "main"
        git(self.repo, "worktree", "add", "-b", "main", str(self.main), self.base)
        (self.repo / "file").write_text("topic")
        git(self.repo, "commit", "-am", "topic")
        self.tip = git(self.repo, "rev-parse", "HEAD")
        self.gh = [sys.executable, "-c", """import json, sys
args = sys.argv[1:]
if args[:2] != ["run", "list"]:
    sys.exit("unexpected gh call")
if "--commit" in args:
    print(json.dumps([dict(headSha=args[args.index("--commit")+1], databaseId=2468)]))
else:
    print("[]")
"""]

    def report(self, repo="forge", **kwargs):
        return merge_main(repo, self.repo, gh=self.gh, log_dir=self.tmp, prepush=False, **kwargs)

    def test_dry_run_and_dirty_overlap(self):
        (self.main / "file").write_text("dirty")
        (self.main / "untracked").write_text("unrelated")
        result = self.report()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"]["overlapping_files"], 1)
        self.assertEqual(result["counts"]["dirty"], 2)
        self.assertEqual(result["counts"]["ahead"], 1)
        self.assertEqual(result["counts"]["behind"], 0)
        self.assertEqual(git(self.remote, "rev-parse", "main"), self.base)
        self.assertEqual((self.main / "file").read_text(), "dirty")
        log = Path(result["log_path"]).read_text()
        self.assertIn("run list -b main", log)
        self.assertIn("run list -b work", log)
        self.assertNotIn("git push", log)

    def test_failed_branch_ci_is_visible(self):
        self.gh = [sys.executable, "-c", """import json, pathlib, sys
fixtures = pathlib.Path(sys.argv[1])
args = sys.argv[2:]
if args[:2] == ['run', 'list']:
    print('[]' if 'main' in args else json.dumps([dict(databaseId=49478411107)]))
elif args[:3] == ['run', 'view', '49478411107']:
    if '--exit-status' in args:
        sys.exit(1)
    name = "failed.txt" if "--log-failed" in args else "jobs-failed.json"
    print((fixtures / name).read_text())
else:
    sys.exit('unexpected command')
""", str(FIXTURES)]
        result = self.report()
        self.assertFalse(result["ok"])
        self.assertIn("work: python-scripts / Test scripts", result["key_lines"][0])
        self.assertIn("test_real_workspace", result["key_lines"][0])
        self.assertEqual(git(self.remote, "rev-parse", "main"), self.base)

    def test_ff_verified(self):
        result = self.report(push=True)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"]["pushed"], 1)
        self.assertEqual(result["counts"]["run_id"], 2468)
        self.assertEqual(git(self.remote, "rev-parse", "main"), self.tip)
        self.assertEqual(git(self.main, "rev-parse", "HEAD"), self.base)
        log = Path(result["log_path"]).read_text()
        self.assertIn("git ls-remote", log)
        self.assertNotIn("--force", log)

    def test_divergence(self):
        peer = git(self.repo, "commit-tree", "HEAD^{tree}", "-p", self.base, "-m", "peer")
        git(self.repo, "push", "origin", peer + ":refs/heads/main")
        result = self.report(push=True)
        self.assertTrue(result["ok"], result)
        self.assertIn("push skipped (non-ff)", result["summary"])
        self.assertEqual(result["counts"]["behind"], 1)
        self.assertEqual(git(self.remote, "rev-parse", "main"), peer)
        self.assertNotIn("git push", Path(result["log_path"]).read_text())

    def test_bad_head_is_not_a_refspec(self):
        result = self.report(head="+HEAD", push=True)
        self.assertFalse(result["ok"])
        self.assertIn("resolve", result["key_lines"][0])
        self.assertEqual(git(self.remote, "rev-parse", "main"), self.base)

    def test_root_pin_and_native_mirrors(self):
        forge = self.repo / "projects/forge"
        git(self.repo, "clone", str(self.remote), str(forge))
        for rel in ("native/manifest.toml", "scripts/native_deps.py"):
            for checkout in (self.repo, forge):
                (checkout / rel).parent.mkdir(parents=True, exist_ok=True)
                (checkout / rel).write_text("fixture\n")
        workflow = self.repo / ".github/workflows/ci.yml"
        workflow.parent.mkdir(parents=True)
        workflow.write_text(f"repository: owner/forge\nref: {self.base}\n")
        git(self.repo, "add", ".github", "native", "scripts")
        git(self.repo, "commit", "-m", "mirrors")
        result = self.report("root")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"]["pin_match"], 1)
        self.assertEqual(result["counts"]["mirrors_matched"], 2)
        (forge / "scripts/native_deps.py").write_text("changed")
        self.assertEqual(self.report("root")["counts"]["mirrors_matched"], 1)

    def test_forge_inputs(self):
        package = self.repo / "platform/gpu"
        package.mkdir(parents=True)
        (package / "Cargo.toml").write_text('[package]\nname = "gpu"\n')
        self.assertEqual(_crates(self.repo, {"platform/gpu/src/lib.rs", "platform/gpu/test.rs", "README"}), ["gpu"])
        workflow = self.repo / ".github/workflows/ci.yml"
        workflow.parent.mkdir(parents=True)
        workflow.write_text("jobs:\n  clippy-ratchet:\n    run: |\n      @'\n      import sys\n      '@ | python -I -\n")
        self.assertEqual(_ratchet(self.repo), "import sys\n")
