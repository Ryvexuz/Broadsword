"""Build and smoke-test the two local Windows or Linux checkouts without fetching or replacing a runner."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import native_deps

LINUX_STAGE_MARKER = ".broadsword-linux-stage.json"


@dataclass(frozen=True)
class HostProfile:
    target_platform: str
    host_triple: str
    runner_name: str
    toolchain_hint: str


class Refused(Exception):
    pass


def qualify_host(os_name=None, platform_name=None):
    """Return the qualified host profile for Windows x86_64 MSVC or Linux x86_64 GNU."""
    os_name = os.name if os_name is None else os_name
    platform_name = sys.platform if platform_name is None else platform_name
    if os_name == "nt":
        return HostProfile(
            target_platform="windows-x86_64",
            host_triple="x86_64-pc-windows-msvc",
            runner_name="broadsword.exe",
            toolchain_hint="use the x86_64-pc-windows-msvc Rust toolchain with MSVC build tools",
        )
    if os_name == "posix" and platform_name.startswith("linux"):
        return HostProfile(
            target_platform="linux-x86_64",
            host_triple="x86_64-unknown-linux-gnu",
            runner_name="broadsword",
            toolchain_hint="use the x86_64-unknown-linux-gnu Rust toolchain with a C/C++ linker",
        )
    raise Refused("this bootstrap currently qualifies Windows x86_64 MSVC and Linux x86_64 GNU only")


def check_rustc_host(rustc_output, host):
    """Verify `rustc -vV` matches the qualified host triple."""
    if f"host: {host.host_triple}" not in rustc_output:
        raise Refused(host.toolchain_hint)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def execute(cwd, args, env, *, quiet=False):
    print(f"cwd={cwd} argv={json.dumps(args)}", flush=True)
    p = subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = p.stdout.decode("utf-8", "replace")
    if not quiet or p.returncode:
        print(text.rstrip(), flush=True)
    print(f"exit={p.returncode}")
    if p.returncode:
        raise Refused(f"{args[0]} failed in {cwd}. Restore the pinned toolchain and offline "
                      "Cargo cache before retrying." if args[0] == "cargo" else f"{args[0]} failed in {cwd}")
    return text.strip()


def checkout(path, label, env):
    if not (path / ".git").exists() or not (path / "Cargo.toml").is_file():
        raise Refused(f"missing {label} checkout at {path}. Restore its separate Git repository "
                      "from your local backup, including Cargo.toml and Cargo.lock.")
    lock = path / "Cargo.lock"
    if not lock.is_file():
        raise Refused(f"missing {lock}. Restore the tracked lockfile from the matching {label} commit.")
    head = execute(path, ["git", "rev-parse", "--verify", "HEAD"], env)
    if not re.fullmatch("[0-9a-f]{40}", head):
        raise Refused(f"invalid {label} revision")
    status = execute(path, ["git", "status", "--porcelain", "--untracked-files=normal"], env, quiet=True)
    state = "dirty" if status else "clean"
    print(f"{label} {head} {state} {lock} sha256={digest(lock)}")
    return head, state, lock, digest(lock)


def _read_json_object(path, label):
    if path.is_symlink() or not path.is_file():
        return None, f"missing or invalid {label}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=native_deps._unique_fields)
    except (OSError, ValueError, RecursionError):
        return None, f"unreadable or malformed {label}"
    if not isinstance(data, dict):
        return None, f"malformed {label}"
    return data, None


def _linux_receipt_issue(path, pkg):
    """Verify a staged Linux or platform-neutral package receipt.

    Accepts a full `.broadsword-native.json` receipt first, then falls back to
    `stage_linux_native.py` staging metadata + `build-receipt.json` (for Linux
    target packages) or legacy `.broadsword-native.json` + stage marker (for
    platform-neutral packages).
    """
    if native_deps._receipt_matches(path, pkg):
        return None
    if path.is_symlink() or path.is_junction():
        return "invalid package link"

    if pkg.platform == "any":
        receipt_path = path / native_deps.RECEIPT_NAME
        receipt, err = _read_json_object(receipt_path, native_deps.RECEIPT_NAME)
        if err:
            return "missing or stale package receipt"
        expected_legacy = {
            k: v for k, v in native_deps._build_receipt(pkg).items()
            if k not in ("extraction", "platform", "kind")
        }
        if receipt != expected_legacy:
            return "missing or stale package receipt"
        marker_path = path / LINUX_STAGE_MARKER
        marker, err = _read_json_object(marker_path, LINUX_STAGE_MARKER)
        if err:
            return f"missing or stale Linux stage marker ({err})"
        if marker.get("package") != pkg.id or marker.get("platform") != "any":
            return "stale Linux stage marker (package/platform mismatch)"
        if marker.get("receipt_sha256") != digest(receipt_path):
            return "stale Linux stage marker (receipt digest mismatch)"
        files = marker.get("files")
        if not isinstance(files, list) or not files or not all(isinstance(f, str) for f in files):
            return "malformed Linux stage marker files list"
        try:
            regular_files, symlinks = native_deps._staged_entries(path, receipt_name=LINUX_STAGE_MARKER)
        except (native_deps.NativeDepsError, OSError) as exc:
            return f"staged tree integrity error ({exc})"
        if set(files) != set(regular_files) | set(symlinks):
            return "staged files do not match Linux stage marker"
        return None

    build_receipt = path / native_deps.BUILD_RECEIPT_NAME
    if build_receipt.is_symlink() or not build_receipt.is_file():
        return "missing or stale package receipt"
    try:
        expected_hashes, expected_modes, expected_symlinks = native_deps._verify_source_build_receipt(path, pkg)
        regular_files, symlinks = native_deps._staged_entries(path, receipt_name=native_deps.BUILD_RECEIPT_NAME)
    except (native_deps.NativeDepsError, OSError) as exc:
        return f"invalid Linux build receipt ({exc})"

    has_native_receipt = native_deps.RECEIPT_NAME in regular_files
    regular_files.pop(LINUX_STAGE_MARKER, None)
    regular_files.pop(native_deps.RECEIPT_NAME, None)

    if set(regular_files) != set(expected_hashes):
        extra = sorted(set(regular_files) - set(expected_hashes))
        missing_files = sorted(set(expected_hashes) - set(regular_files))
        detail = f"unexpected file {extra[0]}" if extra else f"missing file {missing_files[0]}"
        return f"staged tree does not match build-receipt.json ({detail})"
    if symlinks != expected_symlinks:
        return "staged symlinks do not match build-receipt.json"
    for rel, full in regular_files.items():
        if native_deps._file_mode_str(full) != expected_modes[rel]:
            return f"staged file mode mismatch for {rel}"

    pkg_resolved = path.resolve()
    for rel in (*pkg.license_files, *pkg.required_paths):
        resolved = (path / rel).resolve()
        if not resolved.is_file() or not resolved.is_relative_to(pkg_resolved):
            return f"required path invalid: {rel}"
        target_rel = resolved.relative_to(pkg_resolved).as_posix()
        expected_sha = expected_hashes.get(target_rel)
        if expected_sha is not None and digest(resolved) != expected_sha:
            return f"required file SHA-256 mismatch: {rel}"

    marker_path = path / LINUX_STAGE_MARKER
    if marker_path.exists() or marker_path.is_symlink():
        marker, err = _read_json_object(marker_path, LINUX_STAGE_MARKER)
        if err:
            return f"invalid Linux stage marker ({err})"
        if marker.get("package") != pkg.id or marker.get("platform") != pkg.platform:
            return "stale Linux stage marker (package/platform mismatch)"
        if marker.get("receipt_sha256") != digest(build_receipt):
            return "stale Linux stage marker (receipt digest mismatch)"
        files = marker.get("files")
        if not isinstance(files, list) or not files or not all(isinstance(f, str) for f in files):
            return "malformed Linux stage marker files list"
        expected_marker_files = set(expected_hashes) | set(expected_symlinks) | {native_deps.BUILD_RECEIPT_NAME}
        if has_native_receipt:
            expected_marker_files.add(native_deps.RECEIPT_NAME)
        if set(files) != expected_marker_files:
            return "staged files do not match Linux stage marker"
    return None


def _check_package_receipt(path, pkg, target_platform):
    if target_platform == "linux-x86_64":
        return _linux_receipt_issue(path, pkg)
    return None if native_deps._receipt_matches(path, pkg) else "missing or stale package receipt"


def check_native(root, forge, sdk, target_platform=None):
    manifest = native_deps.verify_manifest(root, target_platform=target_platform)
    _, _, settings, _ = native_deps.load_native_config(forge)
    for pkg in manifest.packages:
        rel = Path(pkg.rel_dir).relative_to(manifest.native_dir)
        path = sdk / rel
        missing = native_deps.verify_staged_tree(path, pkg)
        if settings.get(pkg.broadsword_key) != pkg.rel_dir:
            missing.append(f"forge.toml {pkg.broadsword_key} differs from root")
        if not missing:
            receipt_issue = _check_package_receipt(path, pkg, manifest.platform)
            if receipt_issue:
                missing.append(receipt_issue)
        print(f"SDK {pkg.id} {pkg.version} {'optional' if pkg.optional else 'required'} "
              f"{path} {'; '.join(missing) if missing else 'staged'}")
        if missing and not pkg.optional:
            hint = (
                "Check FORGE_NATIVE_ROOT and run python3 -I -B scripts/stage_linux_native.py or "
                "python3 -I -B scripts/native_deps.py status."
                if manifest.platform == "linux-x86_64"
                else "Check FORGE_NATIVE_ROOT and run python -I -B scripts/native_deps.py status."
            )
            raise Refused(f"restore {pkg.id} {pkg.version} at {path} from a verified offline staged "
                          f"backup, including licenses and receipt ({missing[0]}). {hint}")


def check_tests(output):
    rows = re.findall(r"^test result: ok\. (\d+) passed; (\d+) failed; (\d+) ignored; (\d+) measured;", output, re.M)
    if len(rows) != 1 or not int(rows[0][0]) or rows[0][1:] != ("0", "0", "0"):
        raise Refused("expected one nonempty passing smoke suite with no ignored tests")


def build_stamp(root, head, state):
    """Distinguish checkouts and successive dirty builds with the same revision."""
    root = root.resolve()
    inputs = ["Cargo.toml", "Cargo.lock", ".cargo/config.toml", "broadsword.toml",
              "native/manifest.toml", "crates/broadsword/Cargo.toml", "crates/broadsword/build.rs"]
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                             "--", "crates/broadsword/src", "crates/broadsword/tests"],
                            cwd=root, stdout=subprocess.PIPE)
    if listed.returncode:
        raise Refused("could not list bootstrap sources")
    inputs.extend(sorted(os.fsdecode(name) for name in listed.stdout.split(b"\0") if name.endswith(b".rs")))
    h = hashlib.sha256()
    for value in (str(root), head, state):
        h.update(value.encode("utf-8") + b"\0")
    for name in inputs:
        path = root / name
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise Refused(f"build input escapes checkout: {name}")
        value = digest(path) if path.is_file() else "missing"
        h.update(name.encode("utf-8") + b"\0" + value.encode("ascii") + b"\0")
    return h.hexdigest()


def check_provenance(output, expected):
    starts = [line for line in output.splitlines() if "started, version" in line]
    stamp = re.fullmatch(
        r"broadsword mcp: started, version [^,]+, build \S+ \(([0-9a-f]{40}), (clean|dirty), built "
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\) bootstrap=([a-f0-9]{64}), protocol versions [\d -]+",
        starts[0]) if len(starts) == 1 else None
    if not stamp or stamp.groups() != expected:
        raise Refused(f"runner provenance mismatch, expected {expected}. Rebuild from the intended checkout.")


def install_new(candidate, target):
    """Publish a tested copy only if the configured runner is still absent."""
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(candidate, target)
    except FileExistsError:
        if not target.is_file():
            raise
        print(f"existing runner preserved: {target}")
        return False
    return True


def main():
    host = qualify_host()
    if os.environ.get("BROADSWORD_RUN_HOLDS_BUILD_LOCK"):
        raise Refused("run bootstrap directly in a terminal outside a Broadsword job")
    cfg = tomllib.loads((ROOT / "broadsword.toml").read_text(encoding="utf-8"))

    def local(key):
        path = (ROOT / cfg[key]).resolve()
        if path == ROOT or ROOT not in path.parents:
            raise Refused(f"{key} must stay under {ROOT}")
        return path

    forge = local("projects_dir") / "forge"
    scratch = local("scratch_dir")
    target = local("build_dir")
    # The clean rehearsal uses the parent checkout's one shared Cargo folder.
    if os.environ.get("CARGO_TARGET_DIR"):
        target = Path(os.environ["CARGO_TARGET_DIR"]).resolve()
        if target != local("build_dir") and not (
                target.name == cfg["build_dir"] and ROOT.is_relative_to(target.parent / cfg["scratch_dir"])):
            raise Refused("unexpected CARGO_TARGET_DIR. Run directly with the shared build directory.")
    sdk = Path(os.environ.get("FORGE_NATIVE_ROOT", local("native_dir"))).resolve()
    runner = local("install_dir") / host.runner_name
    print(f"Python {sys.version.split()[0]} platform={host.target_platform} runner={runner} "
          f"sha256={digest(runner) if runner.is_file() else 'absent'}")
    env = dict(os.environ, CARGO_TARGET_DIR=str(target), FORGE_NATIVE_ROOT=str(sdk),
               CARGO_NET_OFFLINE="true", RUSTUP_AUTO_INSTALL="0", CARGO_BUILD_JOBS="2",
               TMP=str(scratch), TEMP=str(scratch), TMPDIR=str(scratch), FORGE_SCRATCH_DIR=str(scratch))
    env.pop("FORGE_FFMPEG_DIR", None)
    scratch.mkdir(exist_ok=True)
    execute(ROOT, ["git", "--version"], env)
    sources = [(ROOT, "Broadsword"), (forge, "Forge")]
    snapshots = [checkout(folder, label, env) for folder, label in sources]
    head, state = snapshots[0][:2]
    # build.rs explicitly tracks this input, including between separate clones.
    stamp = build_stamp(ROOT, head, state)
    env["BROADSWORD_BUILD_STAMP"] = stamp
    check_native(ROOT, forge, sdk, target_platform=host.target_platform)
    rust = execute(ROOT, ["rustc", "-vV"], env)
    check_rustc_host(rust, host)
    execute(ROOT, ["cargo", "--version"], env)
    target.mkdir(parents=True, exist_ok=True)
    for cwd, action, package, args in [
        (ROOT, "build", "broadsword", ["--bin", "broadsword"]),
        (ROOT, "test", "broadsword", ["--lib", "--", "json::tests::"]),
        (forge, "build", "mediaio", ["--lib"]),
        (forge, "test", "foundation", ["--test", "arena"]),
        (forge, "test", "mediaio", ["--test", "ffmpeg_native", "--", "--exact",
                                    "ffmpeg_native_versions_and_lgpl_guard"]),
    ]:
        if shutil.disk_usage(target).free < (max(cfg["disk_floor_gb"], 20) + cfg["job_disk_reserve_gb"]) * 2**30:
            raise Refused("insufficient space above disk floor and job reserve; no automatic cleanup")
        output = execute(cwd, ["cargo", action, "--offline", "--locked", "--profile", "bootstrap",
                               "--config", 'profile.bootstrap.inherits="dev"',
                               "--config", "profile.bootstrap.incremental=false",
                               "-p", package, *args], env)
        if action == "test":
            check_tests(output)
    for (folder, label), snapshot in zip(sources, snapshots):
        if checkout(folder, label, env) != snapshot:
            raise Refused(f"{label} revision, worktree state or lockfile changed during bootstrap")
    if build_stamp(ROOT, head, state) != stamp:
        raise Refused("Broadsword inputs changed during bootstrap")
    with tempfile.TemporaryDirectory(dir=scratch) as stage:
        candidate = Path(stage) / runner.name
        built = target / "bootstrap" / runner.name
        shutil.copyfile(built, candidate)
        shutil.copymode(built, candidate)
        check_provenance(execute(ROOT, [str(candidate), "mcp"], env), (head, state, stamp))
        tool = execute(ROOT, [str(candidate), "tools", "run", "--json"], env, quiet=True)
        if json.loads(tool).get("name") != "run":
            raise Refused("the new CLI did not report its run tool")
        print(f"tested runner sha256={digest(candidate)}")
        if install_new(candidate, runner):
            if digest(candidate) != digest(runner):
                raise Refused("first installation digest mismatch")
            print(f"first install {runner} sha256={digest(runner)}")
            execute(ROOT, [str(runner), "tools", "run", "--json"], env, quiet=True)
        else:
            print(f"preserved runner sha256={digest(runner)}")
    print("bootstrap OK")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        main()
    except (Refused, OSError, ValueError, KeyError, native_deps.NativeDepsError) as exc:
        print(f"bootstrap failed: {exc}", file=sys.stderr)
        sys.exit(2)
