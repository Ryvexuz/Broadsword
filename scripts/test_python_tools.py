"""Exercise the portable command metadata without requiring a package installation."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]


class LocalTools(unittest.TestCase):
    def test_commands_resolve_and_describe_their_real_arguments(self):
        config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        package = config["tool"]["setuptools"]
        commands = config["project"]["scripts"]
        flags = {
            "broadsword-move-check": "--max-other",
            "broadsword-shadow-report": "--open",
            "broadsword-shadow-adjudicate": "add",
            "broadsword-shadow-spotcheck": "--record",
        }
        self.assertEqual(commands.keys(), flags.keys())
        self.assertEqual(set(package["py-modules"]),
                         {entry.partition(":")[0] for entry in commands.values()})
        scratch = ROOT / "scratch"
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            for name, entry in commands.items():
                with self.subTest(name=name):
                    module, function = entry.split(":")
                    namespace, source = module.split(".")
                    path = ROOT / package["package-dir"][namespace] / (source + ".py")
                    # Load the declared function, as a console script would.
                    command = (
                        "import runpy, sys; path, fn = sys.argv[1:]; "
                        "sys.argv = [path, '--help']; sys.exit(runpy.run_path(path)[fn]())"
                    )
                    run = subprocess.run(
                        [sys.executable, "-I", "-B", "-c", command, str(path), function],
                        cwd=tmp, env=dict(os.environ, HOME=tmp, USERPROFILE=tmp),
                        capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertIn(flags[name], run.stdout)
                    self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
