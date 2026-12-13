"""Build and smoke-test the two local Windows checkouts without fetching or replacing a runner."""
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


class Refused(Exception):
    pass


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


def check_native(root, forge, sdk):
    manifest = native_deps.verify_manifest(root)
    _, _, settings, _ = native_deps.load_native_config(forge)
    for pkg in manifest.packages:
        rel = Path(pkg.rel_dir).relative_to(manifest.native_dir)
        path = sdk / rel
        missing = native_deps.verify_staged_tree(path, pkg)
        if settings.get(pkg.broadsword_key) != pkg.rel_dir:
            missing.append(f"forge.toml {pkg.broadsword_key} differs from root")
        if not missing and not native_deps._receipt_matches(path, pkg):
            missing.append("missing or stale package receipt")
        print(f"SDK {pkg.id} {pkg.version} {'optional' if pkg.optional else 'required'} "
              f"{path} {'; '.join(missing) if missing else 'staged'}")
        if missing and not pkg.optional:
            raise Refused(f"restore {pkg.id} {pkg.version} at {path} from a verified offline staged "
                          f"backup, including licenses and receipt ({missing[0]}). "
                          "Check FORGE_NATIVE_ROOT and run python -I -B scripts/native_deps.py status.")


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
    if os.name != "nt":
        raise Refused("this bootstrap currently qualifies Windows MSVC only")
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
    runner = local("install_dir") / "broadsword.exe"
    print(f"Python {sys.version.split()[0]} runner={runner} "
          f"sha256={digest(runner) if runner.is_file() else 'absent'}")
    env = dict(os.environ, CARGO_TARGET_DIR=str(target), FORGE_NATIVE_ROOT=str(sdk),
               CARGO_NET_OFFLINE="true", RUSTUP_AUTO_INSTALL="0", CARGO_BUILD_JOBS="2",
               TMP=str(scratch), TEMP=str(scratch), FORGE_SCRATCH_DIR=str(scratch))
    env.pop("FORGE_FFMPEG_DIR", None)
    scratch.mkdir(exist_ok=True)
    execute(ROOT, ["git", "--version"], env)
    sources = [(ROOT, "Broadsword"), (forge, "Forge")]
    snapshots = [checkout(folder, label, env) for folder, label in sources]
    head, state = snapshots[0][:2]
    # build.rs explicitly tracks this input, including between separate clones.
    stamp = build_stamp(ROOT, head, state)
    env["BROADSWORD_BUILD_STAMP"] = stamp
    check_native(ROOT, forge, sdk)
    rust = execute(ROOT, ["rustc", "-vV"], env)
    if "host: x86_64-pc-windows-msvc" not in rust:
        raise Refused("use the x86_64-pc-windows-msvc Rust toolchain with MSVC build tools")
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
        shutil.copyfile(target / "bootstrap" / runner.name, candidate)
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
