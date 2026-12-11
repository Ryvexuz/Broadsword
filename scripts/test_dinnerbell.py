#!/usr/bin/env python3
"""Unit and integration tests for scripts/dinnerbell.py (offline, zero-skip)."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPT = HERE / "dinnerbell.py"

SPEC = importlib.util.spec_from_file_location("dinnerbell", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
DB = importlib.util.module_from_spec(SPEC)
sys.modules["dinnerbell"] = DB
SPEC.loader.exec_module(DB)


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        check=True,
    )


class DinnerbellTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="dinnerbell_test_")
        self.root = Path(self._tmp.name)
        (self.root / "docs").mkdir(parents=True)
        self.sources_path = self.root / "docs" / "dinnerbell_sources.json"
        self.queue_path = self.root / "docs" / "dinnerbell_queue.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write_sources(self, sources: list[dict]) -> None:
        payload = {
            "schema_version": "broadsword-dinnerbell-sources-v1",
            "sealed_manifest_patterns": list(DB.DEFAULT_SEALED_PATTERNS),
            "excluded_dirs": sorted(DB.DEFAULT_EXCLUDED_DIRS),
            "sources": sources,
        }
        self.sources_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def test_no_hardcoded_machine_paths_in_shipped_files(self) -> None:
        for rel in ("scripts/dinnerbell.py", "docs/dinnerbell_sources.json"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("C:\\Users\\", text, rel)
            self.assertNotIn("C:/Users/", text, rel)
            self.assertNotIn("/Users/", text, rel)
            self.assertNotIn("/home/", text, rel)

    def test_license_classifier_zero_gpl_and_lgpl(self) -> None:
        self.assertEqual(DB.classify_license_status("MIT OR Apache-2.0"), "PERMISSIVE")
        self.assertEqual(DB.classify_license_status("Apache-2.0 WITH LLVM-exception"), "PERMISSIVE")
        self.assertEqual(DB.classify_license_status("MPL-2.0"), "PERMISSIVE")
        self.assertEqual(DB.classify_license_status("LGPL-2.1-only"), "CONDITIONAL_LGPL")
        self.assertEqual(DB.classify_license_status("LGPL-3.0-or-later"), "CONDITIONAL_LGPL")
        self.assertEqual(DB.classify_license_status("GPL-3.0-only"), "FORBIDDEN_GPL_OR_NC")
        self.assertEqual(DB.classify_license_status("AGPL-3.0"), "FORBIDDEN_GPL_OR_NC")
        self.assertEqual(DB.classify_license_status("SSPL-1.0"), "FORBIDDEN_GPL_OR_NC")
        self.assertEqual(DB.classify_license_status("CC-BY-NC-4.0"), "FORBIDDEN_GPL_OR_NC")
        self.assertEqual(DB.classify_license_status(""), "UNKNOWN_VERIFY")

    def test_env_override_parsing_variants(self) -> None:
        json_env = json.dumps({"LL": "./ll_mirror", "EVO-X3": {"endpoint": "./evo"}})
        self.assertEqual(
            DB.parse_env_overrides(raw_env=json_env),
            {"LL": "./ll_mirror", "EVO-X3": "./evo"},
        )
        semi_env = "LL=./a; TEMPER=./b"
        self.assertEqual(
            DB.parse_env_overrides(raw_env=semi_env, cli_overrides=["TEMPER=./c"]),
            {"LL": "./a", "TEMPER": "./c"},
        )
        cfg_file = self.root / "override.json"
        cfg_file.write_text(json.dumps({"LAZARUS": "./laz"}), encoding="utf-8")
        self.assertEqual(
            DB.parse_env_overrides(raw_env=str(cfg_file)),
            {"LAZARUS": "./laz"},
        )

    def test_offline_mode_skips_network_and_unmounted_sources(self) -> None:
        self._write_sources([
            {
                "id": "TEMPER",
                "name": "TEMPER",
                "category": "private_research",
                "kind": "git_research_repo",
                "default_paths": ["does_not_exist/TEMPER"],
            },
            {
                "id": "EVO-X3",
                "name": "EVO-X3",
                "category": "private_research",
                "kind": "external_archive",
                "default_paths": ["does_not_exist/EVO-X3"],
            },
            {
                "id": "crates_io:parry3d",
                "name": "parry3d",
                "category": "public_technology",
                "kind": "crates_io",
                "endpoint": "https://crates.io/api/v1/crates/parry3d",
                "expected_license": "Apache-2.0",
            },
            {
                "id": "github_release:RenderKit/embree",
                "name": "Embree",
                "category": "public_technology",
                "kind": "github_release",
                "endpoint": "https://api.github.com/repos/RenderKit/embree/releases/latest",
                "expected_license": "Apache-2.0",
            },
            {
                "id": "public_repo:elalish/manifold",
                "name": "Manifold",
                "category": "public_technology",
                "kind": "public_repo",
                "endpoint": "https://api.github.com/repos/elalish/manifold",
                "expected_license": "Apache-2.0",
            },
        ])

        def fail_if_called(url: str, timeout_s: float):
            raise AssertionError(f"network must not be called in offline mode: {url}")

        res = DB.run_scan(
            root=self.root,
            sources_path=self.sources_path,
            queue_path=self.queue_path,
            offline=True,
            fetcher=fail_if_called,
        )
        self.assertEqual(res["sources_scanned"], 5)
        self.assertEqual(res["offline_skipped"], 5)
        self.assertEqual(res["new_quarantine_entries"], 0)
        for item in res["results"]:
            self.assertEqual(item["status"], "OFFLINE")

    def test_private_git_research_repo_readonly_cursor_and_scratch_exclusion(self) -> None:
        repo = self.root / "research_ll"
        repo.mkdir()
        _git(repo, "init")
        _git(repo, "config", "user.email", "test@example.com")
        _git(repo, "config", "user.name", "Test")

        (repo / "RESEARCH_INDEX.md").write_text("# Index\n", encoding="utf-8")
        (repo / "experiments" / "records").mkdir(parents=True)
        (repo / "experiments" / "results").mkdir(parents=True)
        (repo / "scratch").mkdir(parents=True)
        (repo / "experiments" / "bucket").mkdir(parents=True)

        pkg_manifest = {
            "packages": [
                {
                    "package_id": "BS-INHERIT-TEST-01",
                    "title": "Packed CSR Test Mechanism",
                    "target_broadsword_crates": ["platform/nodegraph"],
                    "adoption_risk": "LOW",
                    "origin_rounds": ["R1", "R10"],
                    "implementation_notes": "Contiguous CSR nodegraph optimization.",
                }
            ]
        }
        (repo / "experiments" / "records" / "broadsword_inheritance_test.json").write_text(
            json.dumps(pkg_manifest, indent=2),
            encoding="utf-8",
        )
        (repo / "experiments" / "results" / "test_summary.json").write_text(
            json.dumps({"campaign_rounds_completed": 10}),
            encoding="utf-8",
        )
        (repo / "scratch" / "unsealed_round_11.json").write_text(
            json.dumps({"in_flight": True}),
            encoding="utf-8",
        )
        (repo / "experiments" / "bucket" / "unsealed_broadsword_inheritance_trap.json").write_text(
            json.dumps({"packages": [{"package_id": "TRAP-UNSEALED", "title": "Should never be read"}]}),
            encoding="utf-8",
        )

        _git(repo, "add", ".")
        _git(repo, "commit", "-m", "initial research checkpoint")
        _git(repo, "tag", "bucket-r10")

        self._write_sources([
            {
                "id": "LL",
                "name": "Project LL",
                "category": "private_research",
                "kind": "git_research_repo",
                "default_paths": [str(repo)],
                "watch_git": True,
            },
            {
                "id": "TEMPER",
                "name": "TEMPER",
                "category": "private_research",
                "kind": "git_research_repo",
                "default_paths": ["missing/TEMPER"],
            },
        ])

        first = DB.run_scan(
            root=self.root,
            sources_path=self.sources_path,
            queue_path=self.queue_path,
            offline=True,
        )
        self.assertEqual(first["discovered"], 1)
        self.assertEqual(first["offline_skipped"], 1)
        self.assertEqual(first["new_quarantine_entries"], 1)
        self.assertFalse((repo / ".git" / "index.lock").exists())

        queue = DB.load_queue(self.queue_path)
        self.assertEqual(len(queue["discoveries"]), 1)
        disc = queue["discoveries"][0]
        self.assertEqual(disc["status"], "UNVERIFIED_DISCOVERY")
        self.assertEqual(disc["discovery_id"], "DISC-LL-BS-INHERIT-TEST-01")
        self.assertNotIn("TRAP-UNSEALED", json.dumps(queue))
        self.assertEqual(queue["cursors"]["LL"]["max_round"], 10)
        self.assertIn("bucket-r10", queue["cursors"]["LL"]["tags"])

        # Mutate unsealed scratch & bucket files; cursor MUST remain UNCHANGED
        (repo / "scratch" / "unsealed_round_11.json").write_text("{\"mutated\": true}", encoding="utf-8")
        (repo / "experiments" / "bucket" / "unsealed_broadsword_inheritance_trap.json").write_text(
            "{\"mutated\": true}",
            encoding="utf-8",
        )
        second = DB.run_scan(
            root=self.root,
            sources_path=self.sources_path,
            queue_path=self.queue_path,
            offline=True,
        )
        self.assertEqual(second["unchanged"], 1)
        self.assertEqual(second["new_quarantine_entries"], 0)
        self.assertFalse((repo / ".git" / "index.lock").exists())

    def test_public_sources_local_http_server_and_quarantine_dedup(self) -> None:
        state = {"version": "0.31.1"}
        checksum_a = hashlib.sha256(b"parry3d-0.31.1").hexdigest()
        checksum_b = hashlib.sha256(b"parry3d-0.32.0").hexdigest()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def do_GET(self):  # noqa: N802
                if self.path == "/crates/parry3d":
                    ver = state["version"]
                    csum = checksum_a if ver == "0.31.1" else checksum_b
                    body = json.dumps({
                        "crate": {"max_stable_version": ver, "description": "3D collision library"},
                        "versions": [{"num": ver, "license": "Apache-2.0", "checksum": csum}],
                    }).encode("utf-8")
                elif self.path == "/gh/release":
                    body = json.dumps({
                        "tag_name": "v4.5.0",
                        "name": "Embree 4.5.0",
                        "license": {"spdx_id": "Apache-2.0"},
                        "assets": [{"digest": "sha256:" + ("a" * 64)}],
                    }).encode("utf-8")
                elif self.path == "/gh/repo":
                    body = json.dumps({
                        "default_branch": "main",
                        "tag_name": "v3.5.5",
                        "pushed_at": "2026-12-01T00:00:00Z",
                        "license": {"spdx_id": "GPL-3.0-only"},
                        "description": "Negative control GPL repo",
                    }).encode("utf-8")
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            self._write_sources([
                {
                    "id": "crates_io:parry3d",
                    "name": "parry3d",
                    "category": "public_technology",
                    "kind": "crates_io",
                    "endpoint": f"http://127.0.0.1:{port}/crates/parry3d",
                },
                {
                    "id": "github_release:RenderKit/embree",
                    "name": "Embree",
                    "category": "public_technology",
                    "kind": "github_release",
                    "endpoint": f"http://127.0.0.1:{port}/gh/release",
                },
                {
                    "id": "public_repo:neg_gpl",
                    "name": "GPL Negative Control",
                    "category": "public_technology",
                    "kind": "public_repo",
                    "endpoint": f"http://127.0.0.1:{port}/gh/repo",
                },
                {
                    "id": "public_repo:unreachable",
                    "name": "Unreachable Endpoint",
                    "category": "public_technology",
                    "kind": "public_repo",
                    "endpoint": f"http://127.0.0.1:{port}/missing_404",
                },
            ])

            r1 = DB.run_scan(
                root=self.root,
                sources_path=self.sources_path,
                queue_path=self.queue_path,
                offline=False,
            )
            self.assertEqual(r1["discovered"], 3)
            self.assertEqual(r1["offline_skipped"], 1)
            self.assertEqual(r1["new_quarantine_entries"], 3)

            queue = DB.load_queue(self.queue_path)
            by_id = {d["discovery_id"]: d for d in queue["discoveries"]}
            self.assertEqual(by_id["DISC-crates_io:parry3d-0.31.1"]["license_status"], "PERMISSIVE")
            self.assertEqual(by_id["DISC-github_release:RenderKit/embree-v4.5.0"]["content_sha256"], "a" * 64)
            self.assertEqual(by_id["DISC-public_repo:neg_gpl-v3.5.5"]["license_status"], "FORBIDDEN_GPL_OR_NC")

            # Unchanged second scan skips re-emission
            r2 = DB.run_scan(
                root=self.root,
                sources_path=self.sources_path,
                queue_path=self.queue_path,
                offline=False,
            )
            self.assertEqual(r2["unchanged"], 3)
            self.assertEqual(r2["new_quarantine_entries"], 0)

            # Bump version -> new quarantine entry emitted
            state["version"] = "0.32.0"
            r3 = DB.run_scan(
                root=self.root,
                sources_path=self.sources_path,
                queue_path=self.queue_path,
                offline=False,
            )
            self.assertEqual(r3["discovered"], 1)
            self.assertEqual(r3["unchanged"], 2)
            self.assertEqual(r3["new_quarantine_entries"], 1)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_subcommands_end_to_end(self) -> None:
        self._write_sources([
            {
                "id": "LAZARUS",
                "name": "LAZARUS",
                "category": "private_research",
                "kind": "git_research_repo",
                "default_paths": ["absent/LAZARUS"],
            },
            {
                "id": "crates_io:rkyv",
                "name": "rkyv",
                "category": "public_technology",
                "kind": "crates_io",
                "endpoint": "https://crates.io/api/v1/crates/rkyv",
            },
        ])
        base = [
            sys.executable,
            "-I",
            str(SCRIPT),
        ]
        common = [
            "--root",
            str(self.root),
            "--sources",
            str(self.sources_path),
            "--queue",
            str(self.queue_path),
            "--json",
        ]
        res_dry = subprocess.run([*base, "scan", "--offline", "--dry-run", *common], capture_output=True, text=True, check=False)
        self.assertEqual(res_dry.returncode, 0, res_dry.stderr)
        self.assertEqual(json.loads(res_dry.stdout)["offline_skipped"], 2)
        self.assertFalse(self.queue_path.exists(), "--dry-run must not write queue file")

        res_scan = subprocess.run([*base, "scan", "--offline", *common], capture_output=True, text=True, check=False)
        self.assertEqual(res_scan.returncode, 0, res_scan.stderr)
        scan_data = json.loads(res_scan.stdout)
        self.assertEqual(scan_data["offline_skipped"], 2)
        self.assertTrue(self.queue_path.exists())

        res_status = subprocess.run([*base, "status", *common], capture_output=True, text=True, check=False)
        self.assertEqual(res_status.returncode, 0, res_status.stderr)
        self.assertEqual(json.loads(res_status.stdout)["sources_count"], 2)

        res_sources = subprocess.run([*base, "sources", *common], capture_output=True, text=True, check=False)
        self.assertEqual(res_sources.returncode, 0, res_sources.stderr)
        self.assertEqual(len(json.loads(res_sources.stdout)["sources"]), 2)

        res_quar = subprocess.run(
            [*base, "quarantine", "--root", str(self.root), "--queue", str(self.queue_path), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_quar.returncode, 0, res_quar.stderr)
        self.assertEqual(json.loads(res_quar.stdout)["count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
