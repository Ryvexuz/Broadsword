import csv
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from .scratch import scratch_clean
from .test_publish import git, init


class ScratchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.tmp / "root"
        init(self.root)
        self.out = self.tmp / "out"

    def plant(self, name, data=b"test"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def inventory(self, **args):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        result = scratch_clean(self.root, out_dir=self.out, log_dir=self.tmp, **args)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"]["deleted"], 0)
        for p, data in before.items():
            self.assertEqual(p.read_bytes(), data, p)
        with Path(result["key_lines"][-2]).open(encoding="utf-8", newline="") as stream:
            return {Path(row["path"]).name: row for row in csv.DictReader(stream, delimiter="\t")}

    def test_empty_driver_directory_survives_inventory(self):
        logs = self.root / "projects/forge/host/desktop-studio/NVIDIA Corporation/umdlogs"
        logs.mkdir(parents=True)
        rows = self.inventory()
        self.assertEqual(rows["NVIDIA Corporation"]["group"], "S8")
        self.assertTrue(logs.is_dir())
        self.assertEqual(list(logs.iterdir()), [])

    def test_inventory_and_keep_list(self):
        self.plant(".gitignore", b"/scratch/\n/build/\n")
        self.plant("state/build.lock", b"")
        self.plant("state/build.lock.run.id", f"job:{os.getpid()}".encode())
        for path in ("scratch/pg-one/a", "scratch/dispatch-38/a", "scratch/hlsl_dump/file",
                     "build/debug/debug.exe", "build/file.exe", "build/file.lib", "scripts/qadd.ps1",
                     "scratch/dispatch-39/a", "scratch/dispatch-h05-replay/a", "scratch/dispatch-l04/a",
                     "worktrees/a/scratch/pg-x/file", "review/scratch/pg-y/file", "sdk-mirror/build/a.exe",
                     "projects/render/file", "scratch/render_evidence_v4/keep", "3d image test/32k.png"):
            self.plant(path)
        self.plant("scratch/assets/blob", b"x" * 102400)
        (self.root / "projects/forge/host/desktop-studio/NVIDIA Corporation/umdlogs").mkdir(parents=True)
        git(self.root, "add", "scripts/qadd.ps1")
        rows = self.inventory()
        self.assertEqual(set(rows), {"pg-one", "dispatch-38", "dispatch-39", "dispatch-h05-replay",
                                    "dispatch-l04", "file.exe", "file.lib", "debug", "hlsl_dump",
                                    "qadd.ps1", "NVIDIA Corporation"})
        for key in ("dispatch-39", "dispatch-h05-replay", "dispatch-l04", "file.lib", "qadd.ps1"):
            self.assertEqual(rows[key]["label"], "needs_lazlo")
        self.assertEqual(rows["qadd.ps1"]["git_status"], "tracked")
        self.assertEqual(rows["dispatch-38"]["group"], "L3")
        self.assertEqual(rows["file.exe"]["bytes"], "4")
        self.assertEqual(rows["pg-one"]["git_status"], "ignored")
        self.assertEqual(rows["pg-one"]["label"], "candidate")
        pg = self.root / "scratch/pg-one"
        # GNU and uutils du differ on whether the directory inode contributes.
        expected = (int(subprocess.check_output(["du", "-sb", str(pg)]).split()[0])
                    if os.name != "nt" and shutil.which("du") else pg.stat().st_size + 4)
        self.assertEqual(int(rows["pg-one"]["bytes"]), expected)
        self.assertIn(f"PID {os.getpid()}", rows["debug"]["reason"])
        if os.name == "posix":
            self.assertIn("alive=yes", rows["debug"]["reason"])
        summary = (self.out / "summary.md").read_text(encoding="utf-8")
        self.assertIn("Top 10", summary)
        self.assertIn("needs_lazlo", summary)
        self.assertEqual(set(self.inventory(groups=["L3"])), {"dispatch-38"})

    def test_protected_root_and_nonempty_driver_folder(self):
        self.plant("review/build/debug/item")
        self.plant("projects/forge/host/desktop-studio/NVIDIA Corporation/logs/driver.log")
        self.assertEqual(self.inventory(), {})
        result = scratch_clean(self.root / "review", out_dir=self.out, log_dir=self.tmp)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["counts"]["inspected"], 0)

    def test_explicit_fixtures(self):
        wt = self.root / "worktrees/own"
        self.plant("worktrees/own/broadsword.toml")
        self.plant("worktrees/own/crates/broadsword/src/scrub.rs", b'const DOTENV_VALUE: &str = "value";')
        for name in ("git-good-21", "scrub-native-command-21", "tools-python-21", "git-other-22"):
            self.plant(f"worktrees/own/scratch/{name}/broadsword.toml")
        self.plant("worktrees/own/scratch/scrub-native-command-21/.env", b"SOME_SETTING=value\n")
        self.plant("worktrees/own/scratch/tools-python-21/extra")
        rows = self.inventory(worktree=wt, fixture_pids=[21])
        self.assertEqual(set(rows), {"git-good-21", "scrub-native-command-21", "tools-python-21"})
        self.assertTrue(all(r["label"] == "fixture" for r in rows.values()))
        self.assertIn("exact=True", rows["git-good-21"]["reason"])
        self.assertIn("exact=True", rows["scrub-native-command-21"]["reason"])
        self.assertIn("exact=False", rows["tools-python-21"]["reason"])

    @unittest.skipUnless(os.name == "posix", "requires unprivileged directory symlinks")
    def test_links_to_protected_paths(self):
        target = self.plant("review/keep/broadsword.toml").parent
        (self.root / "scratch").mkdir()
        for name in ("scratch/pg-link", "scratch/git-link-31", "build"):
            (self.root / name).symlink_to(target)
        rows = self.inventory()
        self.assertEqual(set(rows), {"git-link-31"})
        self.assertEqual(rows["git-link-31"]["label"], "inspect")
        self.assertIn("symlink=True, exact=False", rows["git-link-31"]["reason"])
        self.assertTrue((self.root / "scratch/git-link-31").is_symlink())

    def test_no_delete_calls(self):
        source = Path(__file__).with_name("scratch.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"\b(?:rm|unlink|rmtree|remove|rmdir|removedirs)\b|cargo\W+clean")
