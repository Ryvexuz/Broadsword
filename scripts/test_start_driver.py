"""Windows process tests for the queue driver and its launcher, using isolated roots.

Run through Broadsword:
  broadsword run broadsword --task <id> -- python -I -B scripts/test_start_driver.py
"""

import sys

sys.dont_write_bytecode = True

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
import uuid


HERE = pathlib.Path(__file__).resolve().parent
POWERSHELL = shutil.which("powershell")


class StartDriverTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(POWERSHELL, "Windows PowerShell is required")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name).resolve() / "root"
        (self.root / "scripts").mkdir(parents=True)
        self.script = self.root / "scripts" / "start-driver.ps1"
        shutil.copyfile(HERE / "start-driver.ps1", self.script)
        self.name = "sd-test-" + uuid.uuid4().hex[:8]
        self.cmd = pathlib.Path(os.environ["SystemRoot"]) / "System32" / "cmd.exe"
        self.fake = self.root / "build" / "bin" / "broadsword.exe"
        self.fake.parent.mkdir(parents=True)
        shutil.copyfile(self.cmd, self.fake)

    def stop_process(self, process):
        # Kill only trees rooted at our own Popen pids, before removing the temp root.
        if process.poll() is None:
            result = subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        process.wait(timeout=15)

    def spawn(self, args):
        process = subprocess.Popen(
            args, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.addCleanup(self.stop_process, process)
        # Wait for CIM visibility rather than assuming Popen implies enumeration readiness.
        ready = subprocess.run(
            [
                POWERSHELL, "-NoProfile", "-Command",
                "$ErrorActionPreference = 'Stop'; "
                "for ($i = 0; $i -lt 100; $i++) { "
                f"$p = Get-CimInstance Win32_Process -Filter 'ProcessId={process.pid}'; "
                "if ($p -and $p.ExecutablePath -and $p.CommandLine) { "
                "Write-Output ('ready pid ' + $p.ProcessId); exit 0 }; "
                "Start-Sleep -Milliseconds 100 }; "
                "Write-Error 'process metadata did not become readable'; exit 1",
            ],
            capture_output=True, text=True, timeout=25,
        )
        self.assertEqual(ready.returncode, 0, ready.stdout + ready.stderr)
        self.assertEqual(ready.stdout.strip(), f"ready pid {process.pid}")
        self.assertIsNone(process.poll(), "fixture process exited before the check")
        return process

    def queue(self, name, exe=None, quoted=False):
        args = [
            str(exe or self.fake), "/d", "/c",
            "ping -n 30 127.0.0.1 >nul & rem",
            "queue", "run", "--all", "--project",
        ]
        if quoted:
            # list2cmdline would omit quotes for this name; force actual double quotes.
            return self.spawn(subprocess.list2cmdline(args) + ' "' + name + '"')
        return self.spawn(args + [name])

    def dry(self):
        result = subprocess.run(
            [
                POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", str(self.script), self.name, "-DryRun",
            ],
            cwd=self.tmp.name, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=25,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stderr.strip(), "", result.stderr)
        return result.stdout.strip()

    def test_queue_run_of_the_project_under_this_root_counts_as_its_driver(self):
        process = self.queue(self.name)
        output = self.dry()
        self.assertEqual(
            output,
            f"driver for {self.name} already running (queue run pid {process.pid})",
        )
        self.assertNotIn("would start", output)

    def test_queue_run_with_quoted_or_differently_cased_project_counts(self):
        for quoted in (True, False):
            with self.subTest(quoted=quoted):
                process = self.queue(self.name.upper(), quoted=quoted)
                self.assertEqual(
                    self.dry(),
                    f"driver for {self.name} already running (queue run pid {process.pid})",
                )
                self.stop_process(process)

    def test_queue_run_of_another_project_or_a_prefix_does_not_count(self):
        self.queue(self.name + "2")
        self.queue(self.name[:-1])
        self.assertEqual(self.dry(), f"dry run: would start driver for {self.name}")

    def test_queue_run_from_an_exe_outside_this_root_does_not_count(self):
        self.queue(self.name, exe=self.cmd)
        # Also exercise the root-separator boundary with the correct executable name.
        outside = self.root.with_name("root-sibling") / "broadsword.exe"
        outside.parent.mkdir()
        shutil.copyfile(self.cmd, outside)
        self.queue(self.name, exe=outside)
        self.assertEqual(self.dry(), f"dry run: would start driver for {self.name}")

    def test_driver_script_process_counts_from_scripts_or_scratch(self):
        for folder in ("scripts", "scratch"):
            with self.subTest(folder=folder):
                # Whitespace before -Command's closing quote satisfies the kept
                # script-driver pattern's explicit whitespace-or-end boundary.
                process = self.spawn([
                    POWERSHELL, "-NoProfile", "-Command",
                    f"Start-Sleep 30 # {folder}/queue-driver-project.ps1 {self.name} ",
                ])
                self.assertEqual(
                    self.dry(),
                    f"driver for {self.name} already running (pid {process.pid})",
                )
                self.stop_process(process)

    def test_dry_run_with_no_driver_starts_nothing_and_writes_nothing(self):
        def snapshot():
            return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))

        before = snapshot()
        self.assertEqual(self.dry(), f"dry run: would start driver for {self.name}")
        self.assertEqual(snapshot(), before)

    def test_tracked_driver_has_git_bash_path_and_priority_lines(self):
        lines = (HERE / "queue-driver-project.ps1").read_text(encoding="utf-8").splitlines()
        self.assertIn(
            "try { (Get-Process -Id $PID).PriorityClass = 'AboveNormal' } catch {}",
            lines,
        )
        self.assertIn(
            "if (-not (Get-Command bash -ErrorAction SilentlyContinue) "
            "-and (Test-Path 'C:\\Program Files\\Git\\bin\\bash.exe')) "
            "{ $env:Path = 'C:\\Program Files\\Git\\bin;' + $env:Path }",
            lines,
        )

    def test_tracked_driver_refuses_missing_bash_before_queue_run(self):
        lines = (HERE / "queue-driver-project.ps1").read_text(encoding="utf-8").splitlines()
        fallback = next(
            i for i, line in enumerate(lines)
            if line.startswith("if (-not (Get-Command bash ") and "Test-Path" in line
        )
        refusal = [
            "if (-not (Get-Command bash -ErrorAction SilentlyContinue)) {",
            "    [Console]::Error.WriteLine('queue driver: bash not found on PATH "
            "(Git for Windows bin); not starting')",
            "    exit 2",
            "}",
        ]
        self.assertEqual(lines[fallback + 1:fallback + 1 + len(refusal)], refusal)
        queue_runs = [
            i for i, line in enumerate(lines)
            if line.lstrip().startswith("& build/bin/broadsword.exe queue run ")
        ]
        self.assertTrue(queue_runs, "no queue run invocation found")
        self.assertLess(fallback + len(refusal), min(queue_runs))

    def test_driver_auto_installs_once_in_a_successful_stale_gap(self):
        # Substitute only the queue executable boundary. The driver loop and its
        # Python and PowerShell calls run normally against isolated staging files.
        source = (HERE / "queue-driver-project.ps1").read_text(encoding="utf-8")
        driver = source.replace("& build/bin/broadsword.exe ", "& Invoke-QueueFixture ")
        harness = r"""
$ErrorActionPreference = 'Stop'
function bash { throw 'The driver should only look up bash' }
$global:fixtureRuns = 0
$global:LASTEXITCODE = 0
function Invoke-QueueFixture {
    switch ($args[1]) {
        'list' {
            Add-Content trace.txt 'list'
            "fixture`tqueued`tcheck`tlane`t"
        }
        'run' {
            Add-Content trace.txt 'run begin'
            $global:fixtureRuns++
            if ($fixtureRuns -gt 1) {
                $global:LASTEXITCODE = 2
            } elseif ($env:QUEUE_RC -ne 'None') {
                $global:LASTEXITCODE = [int]$env:QUEUE_RC
            }
            Add-Content trace.txt 'run end'
        }
        default { throw "Unexpected queue arguments: $args" }
    }
}
& "$PSScriptRoot/scripts/queue-driver-project.ps1" lane
exit 0
"""
        # name, queue rc, checker rc, installer rc, python present, gap trace, gap log
        cases = [
            ("stale", 0, 2, 0, True, ["check", "install"], "rc=0"),
            ("install-failed", 0, 2, 1, True, ["check", "install"], "rc=1"),
            ("current", 0, 0, 0, True, ["check"], None),
            ("check-failed", 0, 1, 0, True, ["check"],
             "skipped: staleness check did not succeed (rc=1)"),
            ("no-installer", 0, 2, None, True, ["check"], "skipped: installer not found"),
            ("no-checker", 0, None, 0, True, [], "skipped: staleness check not found"),
            ("no-python", 0, 2, 0, False, [], "skipped: python not found"),
            ("other-queue-error", 1, 2, 0, True, [], None),
            ("no-queue-exit-code", None, 2, 0, True, [], None),
            ("refused", 2, 2, 0, True, [], None),
            ("busy", 4, 2, 0, True, [], None),
            ("main-failed", 6, 2, 0, True, [], None),
        ]
        cycle = ["list", "run begin", "run end"]
        for name, queue_rc, check_rc, install_rc, has_python, gap, gap_log in cases:
            with self.subTest(case=name):
                root = self.root / name
                staging = root / "state" / "staging"
                staging.mkdir(parents=True)
                (root / "scripts").mkdir()
                (root / "scratch").mkdir()
                (root / "scripts" / "queue-driver-project.ps1").write_text(
                    driver, encoding="utf-8",
                )
                (root / "harness.ps1").write_text(harness, encoding="utf-8")
                if check_rc is not None:
                    (staging / "exe_staleness.py").write_text(
                        "import sys\n"
                        "assert sys.flags.isolated and sys.argv[1:] == ['.']\n"
                        "with open('trace.txt', 'a', encoding='ascii') as trace:\n"
                        "    trace.write('check\\n')\n"
                        f"raise SystemExit({check_rc})\n",
                        encoding="utf-8",
                    )
                if install_rc is not None:
                    (staging / "auto-install.ps1").write_text(
                        f"Add-Content trace.txt 'install'\nexit {install_rc}\n",
                        encoding="utf-8",
                    )
                paths = [str(pathlib.Path(POWERSHELL).parent), str(self.cmd.parent)]
                if has_python:
                    paths.insert(0, str(pathlib.Path(sys.executable).parent))
                result = subprocess.run(
                    [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass",
                     "-File", str(root / "harness.ps1")],
                    cwd=root, env=dict(os.environ, PATH=os.pathsep.join(paths),
                                       QUEUE_RC=str(queue_rc)),
                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=25,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stderr.strip(), "", result.stderr)
                stops_on_first_run = queue_rc in (2, 4, 6)
                stop = queue_rc if stops_on_first_run else 2
                expected_trace = cycle if stops_on_first_run else cycle + gap + cycle
                trace = (root / "trace.txt").read_text(encoding="ascii").splitlines()
                self.assertEqual(trace, expected_trace)
                log = (root / "scratch" / "queue-driver-lane.log").read_text(encoding="ascii")
                self.assertIn(f"(exit {stop})", log.splitlines()[-1])
                install_lines = [line for line in log.splitlines() if "AUTO-INSTALL" in line]
                if gap_log is None:
                    self.assertEqual(install_lines, [])
                else:
                    self.assertEqual(len(install_lines), 1, install_lines)
                    self.assertRegex(
                        install_lines[0], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ AUTO-INSTALL ",
                    )
                    self.assertEqual(install_lines[0].split(" AUTO-INSTALL ", 1)[1], gap_log)


if __name__ == "__main__":
    unittest.main()
