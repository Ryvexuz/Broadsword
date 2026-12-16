import hashlib
import os
from pathlib import Path
import platform
import shutil
import tempfile
import unittest
from unittest.mock import patch

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import sdk_build


@unittest.skipUnless(platform.system() == "Linux" and platform.machine() == "x86_64"
                     and all(shutil.which(cmd) for cmd in ("readelf", "ldd", "flock", "free", "bash")),
                     "Linux x86-64 SDK audit needs readelf, ldd, flock, free and bash")
class SdkTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        native = self.root / "native/build"
        native.mkdir(parents=True)
        shutil.copy(Path(__file__).resolve().parents[2] / "native/build/sdk_elf.py", native)
        self.recipe = native / "build-sample.sh"
        self.recipe.write_text("""set -euo pipefail
echo "[sample] Install prefix: $PWD/sdk"
if [[ $1 == --check ]]; then exit 0; fi
flock -n "$BROADSWORD_HEAVY_LOCK" true
[[ $1 == --jobs ]]
mkdir sdk
echo "$2" > sdk/jobs
cp /usr/bin/true sdk/program
echo '{"package":"sample"}' > sdk/build-receipt.json
""")
        (native / "test-relocation.sh").write_text("""set -euo pipefail
cp -r "$1" relocated
relocated/program
""")

    def build(self, **kwargs):
        return sdk_build("sample", worktree=self.root, lock_path=self.root / "lock",
                         log_dir=self.root, **kwargs)

    def test_preflight_and_build(self):
        self.assertTrue(self.build(check_only=True)["ok"])
        self.assertFalse((self.root / "sdk").exists())
        result = self.build(jobs=3)
        self.assertTrue(result["ok"], result)
        self.assertEqual((self.root / "relocated/jobs").read_text().strip(), "3")
        sha = hashlib.sha256((self.root / "sdk/build-receipt.json").read_bytes()).hexdigest()
        self.assertIn(sha, result["key_lines"][0])
        self.assertEqual(result["counts"]["elf"], 1)
        self.assertGreater(result["counts"]["system_libraries"], 0)
        self.assertEqual(Path(result["log_path"]).read_text().count("free -m"), 2)

    def test_recipe_keeps_caller_lock_without_outer_flock(self):
        shared = self.root / "caller.lock"
        with patch.dict(os.environ, BROADSWORD_HEAVY_LOCK=str(shared)):
            result = self.build(lock=False)
        self.assertTrue(result["ok"], result)
        self.assertTrue(shared.is_file())

    def test_package_error(self):
        self.recipe.write_text("echo 'sudo apt-get install -y nasm ninja-build' >&2; exit 1")
        result = self.build()
        self.assertFalse(result["ok"])
        self.assertIn("preflight", result["key_lines"][0])
        self.assertIn("nasm ninja-build", result["key_lines"][1])
        self.assertEqual(result["counts"]["missing_packages"], 2)
        self.assertFalse((self.root / "sdk").exists())

    def test_bad_elf_is_reported_even_if_relocation_succeeds(self):
        with self.recipe.open("a") as recipe:
            recipe.write("head -c 8 sdk/program > sdk/damaged\n")
        result = self.build()
        self.assertFalse(result["ok"])
        self.assertIn("ELF audit", result["key_lines"][0])
        log = Path(result["log_path"]).read_text()
        self.assertIn("damaged", log)
        self.assertIn("[relocation] exit 0", log)
