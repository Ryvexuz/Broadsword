"""Exercise installed SDK identity without a compiler, network or installed SDK."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sdk_identity", ROOT / "native/build/sdk_identity.py")
identity = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(identity)
PACKAGES = tomllib.loads((ROOT / "native/manifest.toml").read_text(encoding="utf-8"))["packages"]


def install(root, package):
    target = next(p for p in PACKAGES if p["id"] == package)["targets"]["linux-x86_64"]
    prefix = root / target["install_prefix"]
    payload = prefix / "lib/sample"
    payload.parent.mkdir(parents=True)
    payload.write_bytes(package.encode())
    sources = [{"name": Path(pin["url"]).name, "url": pin["url"], "sha256": pin["sha256"]}
               for pin in target["sources"]]
    receipt = {
        "package": package, "version": target["version"], "platform": "linux-x86_64",
        "source_url": sources[0]["url"], "sha256": sources[0]["sha256"], "sources": sources,
        "file_count": 1, "files": [{
            "path": "lib/sample", "kind": "file", "size": payload.stat().st_size,
            "mode": f"{stat.S_IMODE(payload.stat().st_mode):04o}",
            "sha256": hashlib.sha256(payload.read_bytes()).hexdigest(),
        }],
    }
    (prefix / "build-receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    return prefix, ROOT / target["build_script"], package, target["version"], sources


class SdkIdentityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.args = install(self.root, "ffmpeg-lgpl")
        self.prefix = self.args[0]
        self.path = self.prefix / "build-receipt.json"
        self.original = self.path.read_text(encoding="utf-8")

    def reject(self, receipt, error):
        self.path.write_text(json.dumps(receipt), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, error):
            identity.verify(*self.args)

    def test_matching(self):
        identity.verify(*self.args)
        self.assertEqual(self.path.read_text(encoding="utf-8"), self.original)

    def test_directory_symlink_is_recorded_without_descending(self):
        (self.prefix / "alias").symlink_to("lib", target_is_directory=True)
        self.assertEqual(identity.installed_files(self.prefix, "ffmpeg-lgpl"), [
            {"path": "alias", "kind": "symlink", "target": "lib"},
            *json.loads(self.original)["files"],
        ])

    def test_tools_inventory_only_covers_bootstrap_directories(self):
        for folder in ("bin", "include", "lib", "share", "other"):
            (self.root / folder).mkdir()
            (self.root / folder / "sample").touch()
        (self.root / "unrelated").touch()
        files = identity.installed_files(self.root, "tools")
        self.assertEqual([entry["path"] for entry in files],
                         ["bin/sample", "include/sample", "lib/sample", "share/sample"])

    def test_only_root_receipt_is_excluded(self):
        (self.prefix / "lib" / self.path.name).touch()
        files = identity.installed_files(self.prefix, "ffmpeg-lgpl")
        self.assertEqual([entry["path"] for entry in files], ["lib/build-receipt.json", "lib/sample"])

    def test_directory_read_error_propagates(self):
        with self.assertRaises(FileNotFoundError):
            identity.installed_files(self.root / "missing", "ffmpeg-lgpl")

    def test_wrong_identity(self):
        for key, value in (("package", "occt"), ("version", "0.1"), ("platform", "linux-aarch64"),
                           ("sha256", "0" * 64), ("source_url", "wrong")):
            with self.subTest(key=key):
                self.reject({**json.loads(self.original), key: value}, key + " mismatch")

    def test_missing_fields(self):
        for key in ("package", "version", "platform", "sha256", "source_url", "sources", "files"):
            with self.subTest(key=key):
                receipt = json.loads(self.original)
                del receipt[key]
                self.reject(receipt, key)

    def test_each_archive_must_match(self):
        for i in range(len(self.args[-1])):
            with self.subTest(index=i):
                receipt = json.loads(self.original)
                receipt["sources"][i]["sha256"] = "0" * 64
                self.reject(receipt, rf"sources\[{i}\]")
        receipt = json.loads(self.original)
        receipt["sources"].pop()
        self.reject(receipt, "sources count")

    def test_declared_patch(self):
        prefix, script, package, version, sources = self.args
        recipe = self.root / script.name
        shutil.copyfile(script, recipe)
        path = recipe.with_name("sample.patch")
        path.write_bytes(b"@@ -1 +1 @@\n-before\n+after\n")
        patch = {"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                 "applies_to": sources[0]["name"]}
        self.args = prefix, recipe, package, version, sources, [patch]
        receipt = json.loads(self.original)
        self.reject(receipt, "missing or invalid patches list")
        receipt["patches"] = [patch]
        self.path.write_text(json.dumps(receipt), encoding="utf-8")
        identity.verify(*self.args)

        for key, value in (("sha256", "0" * 64), ("name", "wrong.patch"), ("applies_to", sources[1]["name"])):
            with self.subTest(key=key):
                self.reject({**receipt, "patches": [{**patch, key: value}]},
                            rf"patches\[0\] \(sample\.patch\) {key} mismatch")
        self.reject({**receipt, "patches": []}, "patches count mismatch")
        extra = {**patch, "name": "extra.patch"}
        self.reject({**receipt, "patches": [patch, extra]}, "patches count mismatch")

        path.write_bytes(b"locally edited")
        self.reject(receipt, r"patch file sample\.patch SHA-256 mismatch")

    def patched_recipe(self):
        _, script, package, version, sources = self.args
        # Keep the real verifier and manifest reader together, with LF even on Windows.
        for name in ("native/build/common.sh", "native/build/sdk_identity.py", "scripts/native_deps.py",
                     "native/manifest.toml", "broadsword.toml"):
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text((ROOT / name).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")

        recipe = self.root / "native/build" / script.name
        # Resolve python3 to the test interpreter even if it is named python.exe.
        lines = [shlex.join(["hash", "-p", Path(sys.executable).as_posix(), "python3"]),
                 "source native/build/common.sh", f"PKG_ID={package}", f"PKG_VERSION={version}",
                 'bs_parse_args "$@"']
        for source in sources:
            lines.append(shlex.join(["bs_fetch_source", source["name"], source["url"], source["sha256"]]))
        patches = []
        for name, source in zip(("first.patch", "second.patch"), sources):
            path = recipe.with_name(name)
            path.write_bytes(f"@@ -1 +1 @@\n-before\n+{name}\n".encode())
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            patches.append({"name": name, "sha256": digest, "applies_to": source["name"]})
            lines.append(f"BS_PATCHES+=('{name}|{digest}|{source['name']}')")
        lines.append("bs_print_plan")
        recipe.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        self.path.write_text(json.dumps({**json.loads(self.original), "patches": patches}), encoding="utf-8")
        return recipe, patches

    def check_recipe(self, recipe, *errors):
        # Use Git Bash on Windows, where bash on PATH may launch WSL.
        bash = Path(shutil.which("git")).parents[1] / "bin/bash.exe" if os.name == "nt" else "bash"
        result = subprocess.run(
            [bash, recipe.relative_to(self.root).as_posix(), "--verify-identity"],
            cwd=self.root, env={**os.environ, "BROADSWORD_SDK_PREFIX": ".", "BS_RCPT_PATCHES": ""},
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 1 if errors else 0, result.stderr + result.stdout)
        if errors:
            self.assertIn("[ffmpeg-lgpl] FAIL", result.stderr)
            for error in errors:
                self.assertIn(error, result.stderr)
        else:
            self.assertIn("[ffmpeg-lgpl] PASS", result.stdout)

    def test_missing_patch_file(self):
        recipe, patches = self.patched_recipe()
        path = recipe.with_name("second.patch")
        path.unlink()
        with self.assertRaises(FileNotFoundError) as caught:
            identity.verify(self.prefix, recipe, *self.args[2:], patches)
        self.assertEqual(Path(caught.exception.filename), path)
        self.check_recipe(recipe, f"[Errno {caught.exception.errno}]", path.name)

    def test_bash_forwards_declared_patches(self):
        recipe, patches = self.patched_recipe()
        self.check_recipe(recipe)
        receipt = self.path.read_text(encoding="utf-8")
        reversed_pins = {**json.loads(receipt), "patches": patches[::-1]}
        self.path.write_text(json.dumps(reversed_pins), encoding="utf-8")
        self.check_recipe(recipe, "patches[0] (first.patch) name mismatch")
        self.path.write_text(receipt, encoding="utf-8")
        recipe.with_name("second.patch").write_bytes(b"locally edited")
        self.check_recipe(recipe, "patch file second.patch SHA-256 mismatch")

    def test_no_declared_patches(self):
        receipt = json.loads(self.original)
        receipt["patches"] = []
        self.path.write_text(json.dumps(receipt), encoding="utf-8")
        identity.verify(*self.args)
        receipt["patches"].append({"name": "extra.patch", "sha256": "0" * 64, "applies_to": "extra.tar.gz"})
        self.reject(receipt, "patches count mismatch")

    def test_recipe_and_receipt_disagree_with_manifest(self):
        receipt = json.loads(self.original)
        receipt["sources"][1]["sha256"] = self.args[-1][1]["sha256"] = "0" * 64
        self.reject(receipt, "manifest source/SHA-256 mismatch")

    def test_recipe_and_directory_both_stale(self):
        _, script, package, _, sources = self.args
        stale = self.prefix.rename(self.root / "ffmpeg-lgpl-0.1-linux-x86_64")
        receipt = json.loads(self.original)
        receipt["version"] = "0.1"
        (stale / self.path.name).write_text(json.dumps(receipt), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "manifest version mismatch"):
            identity.verify(stale, script, package, "0.1", sources)

    def test_duplicate_identity_field(self):
        self.path.write_text('{"package": "other", ' + self.original[1:], encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate receipt key"):
            identity.verify(*self.args)

    def test_copied_receipt(self):
        other = install(self.root, "proj-gdal")
        identity.verify(*other)
        shutil.copyfile(other[0] / self.path.name, self.path)
        with self.assertRaisesRegex(ValueError, "package mismatch"):
            identity.verify(*self.args)

    def test_renamed_install(self):
        renamed = self.prefix.rename(self.root / "ffmpeg-lgpl-0.1-linux-x86_64")
        with self.assertRaisesRegex(ValueError, "install directory mismatch"):
            identity.verify(renamed, *self.args[1:])

    def test_changed_payload(self):
        (self.prefix / "lib/sample").write_bytes(b"other-bytes")
        with self.assertRaisesRegex(ValueError, "installed file lib/sample"):
            identity.verify(*self.args)

    def test_missing_receipt(self):
        self.path.unlink()
        with self.assertRaisesRegex(ValueError, "missing .*build-receipt.json"):
            identity.verify(*self.args)

    def test_receipt_neutralizes_host_paths_and_verifies_reuse(self):
        _, script, package, version, sources = self.args
        for name in ("native/build/common.sh", "native/build/sdk_identity.py", "native/build/sdk_elf.py",
                     "scripts/native_deps.py", "native/manifest.toml", "broadsword.toml"):
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text((ROOT / name).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        # Stub sdk_elf.py inside the temp copy only so the bash receipt test runs without an ELF binary.
        (self.root / "native/build/sdk_elf.py").write_text(
            'import json; print(json.dumps({"elf": {"lib/sample": {"needed": []}}}))\n',
            encoding="utf-8", newline="\n",
        )
        # Host A builds through a symlinked root (testing realpath mapping) and a random mktemp BUILD_ROOT.
        alice_real = self.root / "alice-real"
        install_a = alice_real / "sdk" / f"{package}-{version}-linux-x86_64"
        (install_a / "lib").mkdir(parents=True)
        (install_a / "lib/sample").write_bytes(b"payload")
        (alice_real / "build").mkdir(parents=True)
        (self.root / "alice-link").symlink_to(alice_real, target_is_directory=True)

        bash = Path(shutil.which("git")).parents[1] / "bin/bash.exe" if os.name == "nt" else "bash"
        # Exercise bs_receipt write with host A paths (symlink + realpath + mktemp BUILD_ROOT),
        # then verify reuse from host B paths with a different random mktemp BUILD_ROOT.
        harness = f"""
set -euo pipefail
unset CFLAGS CXXFLAGS
{shlex.join(["hash", "-p", Path(sys.executable).as_posix(), "python3"])}
source native/build/common.sh
PKG_ID={shlex.quote(package)}
PKG_VERSION={shlex.quote(version)}
PKG_LICENSE=LGPL-3.0-or-later
PKG_LINKAGE=dynamic-lgpl
bs_parse_args
mkdir -p "$BUILD_ROOT"
BUILD_ROOT="$(mktemp -d "$BUILD_ROOT/${{MKTEMP_TAG}}.XXXXXXXX")"
bs_init_prefix_maps
real_install="$(python3 -I -B -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$INSTALL_PREFIX")"
BS_SOURCES_JSON_ITEMS=({ " ".join(shlex.quote(f"{s['name']}|{s['url']}|{s['sha256']}") for s in sources) })
CONFIGURE_FLAGS=(
    "-DCMAKE_INSTALL_PREFIX=$INSTALL_PREFIX"
    "-DREAL_INSTALL_PREFIX=$real_install"
    "-DTBB_DIR=$BS_TOOLS/lib/cmake/TBB"
    "-DISPC_EXECUTABLE=$BUILD_ROOT/ispc/bin/ispc"
    "--enable-shared"
)
if [[ "${{MODE}}" == write ]]; then
    # Re-calling bs_init_prefix_maps after mktemp must not stack duplicate maps or drop -O2.
    [[ "$BS_AUTOCONF_CFLAGS" == *"-O2"* && "$BS_AUTOCONF_CXXFLAGS" == *"-O2"* ]]
    map_count="$(printf '%s\\n' $CFLAGS | grep -c '^-ffile-prefix-map=' || true)"
    [[ "$map_count" -eq 5 ]]
    bs_write_receipt "2026-01-01T00:00:00Z" "2026-01-01T00:01:00Z" "${{CONFIGURE_FLAGS[@]}}"
elif [[ "${{MODE}}" == verify ]]; then
    bs_receipt verify "" "" "${{CONFIGURE_FLAGS[@]}}"
elif [[ "${{MODE}}" == verify_changed ]]; then
    bs_receipt verify "" "" "${{CONFIGURE_FLAGS[@]}}" "--extra-drift"
fi
"""
        env_a = {
            **os.environ,
            "BROADSWORD_SDK_BUILD": "alice-link/build",
            "BROADSWORD_SDK_PREFIX": "alice-link/sdk",
            "MKTEMP_TAG": "randbuild-a",
            "MODE": "write",
        }
        res = subprocess.run([bash, "-c", harness], cwd=self.root, env=env_a, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

        receipt_path = install_a / "build-receipt.json"
        raw_receipt = receipt_path.read_text(encoding="utf-8")
        for leaked in ("alice-link", "alice-real", "randbuild-a"):
            self.assertNotIn(leaked, raw_receipt)
        self.assertNotIn(str(self.root), raw_receipt)
        receipt = json.loads(raw_receipt)
        self.assertEqual(receipt["configure_flags"], [
            f"-DCMAKE_INSTALL_PREFIX=/opt/broadsword-sdk/{package}-{version}-linux-x86_64",
            f"-DREAL_INSTALL_PREFIX=/opt/broadsword-sdk/{package}-{version}-linux-x86_64",
            "-DTBB_DIR=/opt/broadsword-sdk/tools/lib/cmake/TBB",
            f"-DISPC_EXECUTABLE=/opt/broadsword-build/{package}-{version}/ispc/bin/ispc",
            "--enable-shared",
        ])
        # Copy the install to host B's prefix and verify both sdk_identity.py and bs_receipt verify.
        install_b = self.root / "bob-host/sdk" / f"{package}-{version}-linux-x86_64"
        shutil.copytree(install_a, install_b)
        identity.verify(install_b, self.root / "native/build" / script.name, package, version, sources)

        env_b = {
            **os.environ,
            "BROADSWORD_SDK_BUILD": "bob-host/build",
            "BROADSWORD_SDK_PREFIX": "bob-host/sdk",
            "MKTEMP_TAG": "randbuild-b",
            "MODE": "verify",
        }
        res = subprocess.run([bash, "-c", harness], cwd=self.root, env=env_b, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

        env_b_changed = {**env_b, "MODE": "verify_changed"}
        res = subprocess.run([bash, "-c", harness], cwd=self.root, env=env_b_changed, capture_output=True, text=True)
        self.assertEqual(res.returncode, 1, res.stderr + res.stdout)
        self.assertIn("Receipt verify mismatch: configure_flags", res.stderr)

        # Also verify file payload drift fails specifically on files.
        (install_b / "lib/sample").write_bytes(b"tampered")
        res = subprocess.run([bash, "-c", harness], cwd=self.root, env=env_b, capture_output=True, text=True)
        self.assertEqual(res.returncode, 1, res.stderr + res.stdout)
        self.assertIn("Receipt verify mismatch: files", res.stderr)

    def test_vkval_standalone_identity_and_neutral_receipt(self):
        vkval_prefix = self.root / "tools/vkval/root"
        so = vkval_prefix / "usr/lib/x86_64-linux-gnu/libVkLayer_khronos_validation.so"
        so.parent.mkdir(parents=True)
        so.write_bytes(b"vkval-payload")
        sources = [{
            "name": "Vulkan-ValidationLayers-1.4.341.0.tar.gz",
            "url": "https://github.com/KhronosGroup/Vulkan-ValidationLayers/archive/refs/tags/vulkan-sdk-1.4.341.0.tar.gz",
            "sha256": "7f521490495e43561f70fe8b6317fd5cc13d4083413f1abf891f50cbabe12238",
        }]
        files = identity.installed_files(vkval_prefix, "vkval")
        receipt = {
            "package": "vkval", "version": "1.4.341.0", "platform": "linux-x86_64",
            "source_url": sources[0]["url"], "sha256": sources[0]["sha256"],
            "sources": sources, "file_count": len(files), "files": files,
        }
        (vkval_prefix / "build-receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
        script = ROOT / "native/build/build-vkval.sh"
        identity.verify(vkval_prefix, script, "vkval", "1.4.341.0", sources)

        bad_dir = self.root / "vkval-1.4.341.0-linux-x86_64"
        shutil.copytree(vkval_prefix, bad_dir)
        with self.assertRaisesRegex(ValueError, "install directory mismatch"):
            identity.verify(bad_dir, script, "vkval", "1.4.341.0", sources)

        # Verify common.sh bs_receipt neutralizes vkval paths identically across staging and final prefix.
        for name in ("native/build/common.sh", "native/build/sdk_identity.py"):
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text((ROOT / name).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        (self.root / "native/build/sdk_elf.py").write_text(
            'import json; print(json.dumps({"elf": {"usr/lib/x86_64-linux-gnu/libVkLayer_khronos_validation.so": {"needed": []}}}))\n',
            encoding="utf-8", newline="\n",
        )
        bash = Path(shutil.which("git")).parents[1] / "bin/bash.exe" if os.name == "nt" else "bash"
        harness = f"""
set -euo pipefail
unset CFLAGS CXXFLAGS
{shlex.join(["hash", "-p", Path(sys.executable).as_posix(), "python3"])}
source native/build/common.sh
PKG_ID=vkval
PKG_VERSION=1.4.341.0
PKG_LICENSE="Apache-2.0 AND MIT"
PKG_LINKAGE=dynamic-permissive
bs_parse_args
INSTALL_PREFIX="$BS_TOOLS/vkval/root"
NEUTRAL_INSTALL_PREFIX="$BS_NEUTRAL_TOOLS/vkval/root"
bs_init_prefix_maps
BS_SOURCES_JSON_ITEMS=({shlex.quote(f"{sources[0]['name']}|{sources[0]['url']}|{sources[0]['sha256']}")})
CONFIGURE_FLAGS=(
    "CFLAGS=$CFLAGS"
    "-DCMAKE_INSTALL_PREFIX=$INSTALL_PREFIX/usr"
    "-DVULKAN_HEADERS_INSTALL_DIR=$BUILD_ROOT/deps"
)
if [[ "$MODE" == write ]]; then
    stage="$BS_TOOLS/vkval/root.staging"
    mkdir -p "$stage/usr/lib/x86_64-linux-gnu"
    printf 'vkval-payload' > "$stage/usr/lib/x86_64-linux-gnu/libVkLayer_khronos_validation.so"
    FINAL="$INSTALL_PREFIX"
    INSTALL_PREFIX="$stage"
    bs_write_receipt "2026-01-01T00:00:00Z" "2026-01-01T00:01:00Z" "${{CONFIGURE_FLAGS[@]}}"
    rm -rf "$FINAL"
    mv "$stage" "$FINAL"
else
    bs_receipt verify "" "" "${{CONFIGURE_FLAGS[@]}}"
fi
"""
        env_a = {
            **os.environ,
            "BROADSWORD_SDK_BUILD": (self.root / "host-a/build").as_posix(),
            "BROADSWORD_SDK_PREFIX": (self.root / "host-a/sdk").as_posix(),
            "MODE": "write",
        }
        res = subprocess.run([bash, "-c", harness], cwd=self.root, env=env_a, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        installed_a = self.root / "host-a/sdk/tools/vkval/root"
        raw = (installed_a / "build-receipt.json").read_text(encoding="utf-8")
        for leaked in (str(self.root), self.root.as_posix(), self.root.name, "host-a", "root.staging"):
            self.assertNotIn(leaked, raw)
        parsed = json.loads(raw)
        self.assertEqual(parsed["configure_flags"], [
            "CFLAGS=" + " ".join([
                "-ffile-prefix-map=/opt/broadsword-build=/opt/broadsword-build",
                "-ffile-prefix-map=/opt/broadsword-sdk=/opt/broadsword-sdk",
                "-ffile-prefix-map=/opt/broadsword-sdk/tools=/opt/broadsword-sdk/tools",
                "-ffile-prefix-map=/opt/broadsword-sdk/tools/vkval/root=/opt/broadsword-sdk/tools/vkval/root",
                "-ffile-prefix-map=/opt/broadsword-build/vkval-1.4.341.0=/opt/broadsword-build/vkval-1.4.341.0",
            ]),
            "-DCMAKE_INSTALL_PREFIX=/opt/broadsword-sdk/tools/vkval/root/usr",
            "-DVULKAN_HEADERS_INSTALL_DIR=/opt/broadsword-build/vkval-1.4.341.0/deps",
        ])

        # Copy to a second host prefix and verify both sdk_identity.py and reuse check match exactly.
        installed_b = self.root / "host-b/sdk/tools/vkval/root"
        shutil.copytree(installed_a, installed_b)
        identity.verify(installed_b, script, "vkval", "1.4.341.0", sources)
        env_b = {
            **os.environ,
            "BROADSWORD_SDK_BUILD": (self.root / "host-b/build").as_posix(),
            "BROADSWORD_SDK_PREFIX": (self.root / "host-b/sdk").as_posix(),
            "MODE": "verify",
        }
        res = subprocess.run([bash, "-c", harness], cwd=self.root, env=env_b, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
