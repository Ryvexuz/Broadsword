"""Exercise real linked checkouts, Cargo, the shared lock and both test phases."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if not __package__:
    __import__("_discover").adopt(globals())

from ._cargo_target import OWNER_FILE, cache_name, cargo_target, claim_target
from ._common import Run
from .suite import _suite
from .test_publish import git, init
from .wait import wait_for


class CargoTargetTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.repo = self.root / "main"
        init(self.repo)
        (self.repo / "src").mkdir()
        (self.repo / "Cargo.toml").write_text('[package]\nname="wttest"\nversion="0.1.0"\nedition="2021"\n')
        (self.repo / "src/lib.rs").write_text("""
#[test]
fn checkout() {
    assert_eq!(env!("CARGO_MANIFEST_DIR"), std::env::current_dir().unwrap().to_str().unwrap());
    assert_eq!(env!("CARGO_TARGET_DIR"), std::env::var("CARGO_TARGET_DIR").unwrap());
}
""")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "crate")
        self.a = self.root / "a" / "same name"
        self.b = self.root / "b" / "same name"
        for wt in (self.a, self.b):
            git(self.repo, "worktree", "add", "-q", "--detach", str(wt))
        self.ledger = self.root / "usage.jsonl"
        self.lock = self.root / "heavy.lock"
        home = Path.home()
        self.enterContext(patch.dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root),
                                     BS_CHORES_JOB_DIR=str(self.root / "jobs"),
                                     BS_CHORES_LOG_DIR=str(self.root), BS_USAGE_LOG=str(self.ledger)))
        for key in ("CARGO_TARGET_DIR", "BS_HEAVY_LOCK_FD", "BS_HEAVY_LOCK_ID"):
            os.environ.pop(key, None)
        for name, folder in (("RUSTUP_HOME", ".rustup"), ("CARGO_HOME", ".cargo")):
            os.environ.setdefault(name, str(home / folder))

    def test_roots_and_manifests(self):
        self.assertIsNone(cargo_target(self.repo / "src"))
        self.assertIsNone(cargo_target(self.root))
        a = cargo_target(self.a)
        self.assertEqual(a, str(self.root / ".cache" / cache_name(self.a)))
        self.assertNotEqual(a, cargo_target(self.b))
        self.assertEqual(a, cargo_target(self.a / "src"))
        self.assertEqual(a, cargo_target(self.b, ["--manifest-path", str(self.a / "Cargo.toml")]))
        self.assertEqual(a, cargo_target(self.root, ["--manifest-path=a/same name/Cargo.toml"]))
        self.assertEqual(a, cargo_target(self.a, ["--", "--target-dir=filter", "--manifest-path=wrong"]))
        git(self.a, "switch", "-qc", "renamed")
        self.assertEqual(a, cargo_target(self.a))
        self.assertNotIn("CARGO_TARGET_DIR", os.environ)

    def test_windows_and_posix_keys_match_rust(self):
        # Windows case vectors use ASCII. Python and Rust may ship different
        # Unicode versions, so non-ASCII lowercase mappings need not agree.
        self.assertEqual(cache_name(PurePosixPath("/repo trees/One A")), "bs-target-One_A-bdde41c5df8e5323")
        expected = "bs-target-one_a-1dc52ec0594a4096"
        for name in (r"C:\Repo Trees\One A", r"\\?\C:\Repo Trees\One A", "c:/repo trees/ONE A"):
            self.assertEqual(cache_name(PureWindowsPath(name)), expected)
        self.assertEqual(cache_name(PureWindowsPath(r"\\?\UNC\Host\Share\WT")),
                         cache_name(PureWindowsPath(r"\\host\share\wt")))

    def test_config_follows_the_checkout_that_contains_it(self):
        def configured(wt):
            out = subprocess.run(["cargo", "metadata", "--offline", "--no-deps", "--format-version=1"],
                                 cwd=wt, check=True, capture_output=True, timeout=30)
            return Path(json.loads(out.stdout)["target_directory"]).resolve()

        # Like Broadsword, each checkout with a local config already has its own build/.
        for wt in (self.repo, self.a, self.b):
            (wt / ".cargo").mkdir()
            (wt / ".cargo/config.toml").write_text('[build]\ntarget-dir = "build"\n')
            self.assertEqual(configured(wt), wt / "build")
        # A linked checkout with no local config can pick up the enclosing
        # checkout's build/. The wrapper keys it to its own Git root instead.
        nested = self.repo / "worktrees" / "nested"
        git(self.repo, "worktree", "add", "-q", "--detach", str(nested))
        self.assertEqual(configured(nested), self.repo / "build")
        self.assertEqual(cargo_target(nested), str(self.root / ".cache" / cache_name(nested)))

    def test_empty_inherited_target_uses_config_on_main_and_cache_in_worktree(self):
        os.environ["CARGO_TARGET_DIR"] = ""
        self.assertIsNone(cargo_target(self.repo))
        private = self.root / ".cache" / cache_name(self.a)
        self.assertEqual(cargo_target(self.a), str(private))
        args = ["check", "--offline", "-j1"]
        for wt, expected in ((self.repo, self.repo / "build"), (self.a, private)):
            (wt / ".cargo").mkdir()
            (wt / ".cargo/config.toml").write_text('[build]\ntarget-dir = "build"\n')
            result = _suite(Run("suite", self.root), wt, [("build", ["cargo", *args])],
                            None, True, False, self.lock)
            self.assertTrue(result["ok"], Path(result["log_path"]).read_text())
            self.assertTrue((expected / "debug").is_dir())
            if os.name == "posix":
                wrapper = Path(__file__).parent / "bin/bs-cargo"
                proc = subprocess.run([sys.executable, "-B", str(wrapper), "--lock-path", str(self.lock), *args],
                                      cwd=wt, capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, 0, proc)
                row = json.loads(self.ledger.read_text().splitlines()[-1])
                self.assertEqual(row.get("cargo_target_dir"), cargo_target(wt))
        self.assertFalse((self.a / "build").exists())
        self.assertEqual(os.environ["CARGO_TARGET_DIR"], "")

    def test_precedence_and_suite_worktree(self):
        env = r"D:\external cache\one"
        os.environ["CARGO_TARGET_DIR"] = env
        self.assertEqual(cargo_target(self.a), env)
        self.assertEqual(cargo_target(self.a, ["--", "--target-dir", "filter"]), env)
        self.assertEqual(cargo_target(self.a, ["--target-dir", "my dir"]), "my dir")
        self.assertEqual(cargo_target(self.a, ["--target-dir=my dir"]), "my dir")
        for option, want in ((Path("explicit"), "explicit"), (None, env),
                             (None, str(self.root / ".cache" / cache_name(self.b)))):
            if want != env and option is None:
                os.environ.pop("CARGO_TARGET_DIR")
            run = Run("suite", self.root)
            probe = [sys.executable, "-c", "import os; print('got=' + os.environ['CARGO_TARGET_DIR'])"]
            result = _suite(run, self.b, [("build", probe)], option, True, False, self.lock)
            self.assertTrue(result["ok"], result)
            self.assertIn("got=" + want, run.path.read_text().splitlines())

    def test_cargo_in_linked_trees(self):
        base = ["--offline", "-j1", "--lib"]
        for wt in (self.a, self.b):
            target = Path(cargo_target(wt))
            if os.name == "posix":
                wrapper = Path(__file__).parent / "bin/bs-cargo"
                argv = [sys.executable, "-B", str(wrapper), "--lock-path", str(self.lock),
                        "--lock-wait-s", "0", "test", *base]
                # Every worktree must contend for the same compilation lock.
                import fcntl
                with self.lock.open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    busy = subprocess.run(argv, cwd=wt, capture_output=True, timeout=10)
                    self.assertEqual(busy.returncode, 125, busy)
                    # The folder is claimed at once, but nothing was built in it.
                    self.assertEqual([p.name for p in target.iterdir()], [OWNER_FILE])
                proc = subprocess.run(argv, cwd=wt, capture_output=True, timeout=60)
                result = json.loads(proc.stdout)
                rows = [json.loads(line) for line in self.ledger.read_text().splitlines()][-2:]
                self.assertEqual([row["phase"] for row in rows], ["compile", "run"], result)
                self.assertEqual([row["cargo_target_dir"] for row in rows], [str(target)] * 2)
                self.assertGreater(rows[0]["hold_s"], 0)
                self.assertIsNone(rows[1]["hold_s"])
            else:
                # The suite is also available without the POSIX flock wrapper.
                result = _suite(Run("suite", self.root), wt, [("rust", ["cargo", "test", *base])],
                                None, True, False, self.lock)
            log = Path(result["log_path"]).read_text()
            self.assertTrue(result["ok"], log)
            self.assertIn(f"target_dir={target}", log)
            self.assertIn("1 passed", log)
            self.assertTrue((target / "debug").is_dir())
            self.assertFalse((wt / "target").exists())
        self.assertNotIn("CARGO_TARGET_DIR", os.environ)

    def test_one_folder_serves_one_checkout(self):
        shared = self.root / "shared"
        self.assertIsNone(claim_target(self.a / "src", str(shared)))
        self.assertIsNone(claim_target(self.a, str(shared)))
        self.assertIsNone(claim_target(self.root, str(shared), ["--manifest-path=a/same name/Cargo.toml"]))
        for wt, args in ((self.b, []), (self.repo, []), (self.a, ["--manifest-path", str(self.b / "Cargo.toml")])):
            refusal = claim_target(wt, str(shared), args)
            self.assertIn(f"holds builds of {self.a}, not ", refusal)
        self.assertEqual([p.name for p in shared.iterdir()], [OWNER_FILE])
        # Without a checkout or an explicit folder there is nothing to compare.
        self.assertIsNone(claim_target(self.root, str(shared)))
        self.assertIsNone(claim_target(self.repo, None))
        (shared / OWNER_FILE).write_text(f"{self.b}\n")
        self.assertIsNone(claim_target(self.b, str(shared)))

    def test_simultaneous_claims_have_one_winner(self):
        for attempt in range(20):
            shared = str(self.root / f"race {attempt}")
            with ThreadPoolExecutor(8) as pool:
                results = list(pool.map(lambda i: claim_target((self.a, self.b)[i % 2], shared), range(8)))
            self.assertEqual(sum(r is None for r in results), 4, results)

    def test_a_shared_folder_is_refused_before_cargo_can_pass_the_wrong_code(self):
        (self.b / "src/lib.rs").write_text("#[test]\nfn checkout() { panic!(\"b is broken\"); }\n")
        # Unlike the shared fixture, a's code does not mention its own path, which
        # would make Cargo notice the move.
        (self.a / "src/lib.rs").write_text("#[test]\nfn checkout() {}\n")
        # Make b's source older than a's build, as in any long-lived worktree.
        os.utime(self.b / "src/lib.rs", (1, 1))
        os.environ["CARGO_TARGET_DIR"] = str(self.root / "shared")
        args = ["test", "--offline", "-j1", "--lib"]

        def run(wt):
            return _suite(Run("suite", self.root), wt, [("rust", ["cargo", *args])], None, True, False, self.lock)

        self.assertTrue(run(self.a)["ok"])
        # Cargo alone runs a's test here and reports success for b.
        self.assertEqual(subprocess.run(["cargo", *args], cwd=self.b, capture_output=True, timeout=60).returncode, 0)
        result = run(self.b)
        self.assertFalse(result["ok"])
        self.assertIn("target folder failed", result["summary"])
        self.assertNotIn("test result", Path(result["log_path"]).read_text())
        if os.name == "posix":
            wrapper = Path(__file__).parent / "bin/bs-cargo"
            proc = subprocess.run([sys.executable, "-B", str(wrapper), "--lock-path", str(self.lock), *args],
                                  cwd=self.b, capture_output=True, text=True, timeout=60)
            self.assertEqual((proc.returncode, proc.stderr), (125, ""), proc)
            self.assertIn("Unset CARGO_TARGET_DIR", proc.stdout)
        # In its own folder b fails, as it should.
        os.environ.pop("CARGO_TARGET_DIR")
        result = run(self.b)
        self.assertFalse(result["ok"])
        self.assertIn("b is broken", Path(result["log_path"]).read_text())

    def test_overrides_reach_the_real_build_from_another_checkout(self):
        inherited = self.root / "from env"
        supplied = self.root / "from flag"
        os.environ["CARGO_TARGET_DIR"] = str(inherited)
        for extra, target in [([], inherited), ([f"--target-dir={supplied}"], supplied)]:
            args = ["--manifest-path", str(self.a / "Cargo.toml"), "--offline", "-j1", *extra]
            if os.name == "posix":
                wrapper = Path(__file__).parent / "bin/bs-cargo"
                proc = subprocess.run([sys.executable, "-B", str(wrapper), "--lock-path", str(self.lock),
                                       "--detach", "check", *args], cwd=self.repo, check=True,
                                      capture_output=True, text=True, timeout=10)
                handle = proc.stdout.split()[3]
                result = wait_for(job=handle, timeout_s=60, log_dir=self.root)
            else:
                result = _suite(Run("suite", self.root), self.repo, [("build", ["cargo", "check", *args])],
                                target, True, False, self.lock)
            self.assertTrue(result["ok"], result)
            self.assertTrue((target / "debug").is_dir(), target)
        self.assertFalse((self.root / ".cache" / cache_name(self.a)).exists())
        self.assertEqual(os.environ["CARGO_TARGET_DIR"], str(inherited))
