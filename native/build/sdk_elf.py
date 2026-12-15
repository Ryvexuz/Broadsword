"""Inspect every installed ELF, including plugins, without relying on its filename."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess


def command(*args):
    env = dict(os.environ, LC_ALL="C")
    env.pop("LD_LIBRARY_PATH", None)
    env.pop("LD_PRELOAD", None)
    return subprocess.check_output(args, text=True, env=env)


def dynamic(path):
    tags = {"runpath": [], "rpath": [], "needed": [], "soname": []}
    for line in command("readelf", "-dW", path).splitlines():
        match = re.search(r"\((RUNPATH|RPATH|NEEDED|SONAME)\).*?\[(.*)\]", line)
        if match:
            tag, value = match.groups()
            tags[tag.lower()].extend(value.split(":") if tag.endswith("PATH") else [value])
    return tags


# Backstop for both direct NEEDED entries and indirect host dependencies.
GPL_LIBRARY = re.compile(
    r"lib(?:jbig|poppler|mysqlclient|gsl|sfcgal|x264|x265|xvidcore|readline|postproc)",
    re.IGNORECASE,
)

# The loader falls back to /usr/lib when a SONAME is missing from a copy.
# Check these even when the local file or its symlink is gone.
PINNED_RUNTIMES = {"libz.so.1", "liblzma.so.5", "libexpat.so.1"}

# Canonical parents on Debian and Ubuntu, including split /usr installations.
# The /lib64 interpreter symlink resolves into a multiarch directory too.
SYSTEM_DIRS = {Path("/lib/x86_64-linux-gnu"), Path("/usr/lib/x86_64-linux-gnu")}
SYSTEM_LIBRARIES = {
    "ld-linux-x86-64.so.2",  # glibc's x86-64 dynamic loader.
    "libc.so.6",             # Host C runtime and system calls.
    "libm.so.6",             # glibc math functions.
    "libdl.so.2",            # glibc compatibility ABI for dynamic loading.
    "libpthread.so.0",       # glibc compatibility ABI for POSIX threads.
    "librt.so.1",            # glibc POSIX timers and shared memory.
    "libgcc_s.so.1",         # GCC exception unwinding and compiler support.
    "libstdc++.so.6",        # GNU C++ standard library and ABI.
}
PACKAGE_LIBRARIES = {
    "lldb-dap": {
        "libatomic.so.1",    # GCC atomic operations for LLVM's libc++.
        "libquadmath.so.0",  # GCC quad precision for the LLVM Flang tools.
    },
    "proj-gdal": {
        "libssl.so.3",     # curl's HTTPS transport for grids and datasets.
        "libcrypto.so.3",  # OpenSSL 3 certificate and cryptographic operations.
    },
    "occt": {
        "libGL.so.1",          # OpenGL interface for OCCT visualization.
        "libGLX.so.0",         # GLX contexts on the X11 display.
        "libGLdispatch.so.0",  # Dispatch to the host's OpenGL driver.
        "libX11.so.6",         # Xlib window and display access.
        "libxcb.so.1",         # X11 protocol transport for Xlib.
        "libXau.so.6",         # X authority credentials for XCB.
        "libXdmcp.so.6",       # X display manager protocol support for XCB.
    },
}


def allowed_libraries(package):
    return SYSTEM_LIBRARIES | PACKAGE_LIBRARIES.get(package, set())


def reject_gpl(path, name):
    if GPL_LIBRARY.match(name):
        raise ValueError(f"{path}: disallowed GPL dependency {name}")


def validate(path, prefix, tags):
    for name in tags["needed"] + tags["soname"]:
        if "/" in name:
            raise ValueError(f"{path}: path in dynamic library name {name}")
    for name in tags["needed"]:
        reject_gpl(path, name)
    for entry in tags["rpath"] + tags["runpath"]:
        origin, _, suffix = entry.partition("/")
        if origin != "$ORIGIN" or not (path.parent / suffix).resolve().is_relative_to(prefix):
            raise ValueError(f"{path}: unsafe runtime path {entry!r}")


def mappings(path):
    output = command("ldd", path)
    if "not found" in output:
        raise ValueError(f"{path}: unresolved runtime dependency\n{output}")
    for line in output.splitlines():
        line = line.strip()
        if not line or re.fullmatch(r"linux-vdso\.so\.1\s+\(0x[\da-fA-F]+\)", line):
            continue  # Kernel mapping without a file on disk.
        # The interpreter is normally printed as a bare absolute path.
        match = re.fullmatch(r"(?:(\S+)\s+=>\s+)?(/.+?)\s+\(0x[\da-fA-F]+\)", line)
        if not match:
            raise ValueError(f"{path}: unrecognized ldd result: {line}")
        yield match.groups()


def dependencies(path, prefix, needed=(), package=None, sonames=None):
    system = []
    missing = set(needed)
    allowed = allowed_libraries(package)
    if sonames is None:
        sonames = {}
    sdk_root = Path(os.environ.get("BROADSWORD_SDK_PREFIX", prefix.parent)).resolve()
    for requested, target in mappings(path):
        name = requested or Path(target).name
        missing.discard(name)
        reject_gpl(path, name)
        resolved = Path(target).resolve(strict=True)
        if resolved.is_relative_to(prefix):
            continue
        if name in PINNED_RUNTIMES or (prefix / "lib" / name).exists() or (path.parent / name).exists():
            raise ValueError(f"{path}: bundled {name} resolved to {target}")
        if resolved.is_relative_to(sdk_root) and sdk_root != Path("/"):
            raise ValueError(f"{path}: dependency outside package: {target}")
        if name not in allowed:
            raise ValueError(f"{path}: disallowed system library {name} for {package or 'unknown SDK'}: {target}")
        if resolved.parent not in SYSTEM_DIRS:
            raise ValueError(f"{path}: {name} outside system directories: {resolved}")
        if resolved not in sonames:
            sonames[resolved] = dynamic(resolved)["soname"]
        if sonames[resolved] != [name]:
            raise ValueError(f"{path}: expected SONAME {name} in {resolved}, got {sonames[resolved]}")
        # Keep the receipt's existing list of named ldd mappings.
        if requested:
            system.append(name)
    if missing:
        raise ValueError(f"{path}: DT_NEEDED absent from ldd: {sorted(missing)}")
    return system


def inspect(prefix, patchelf=None, package=None):
    prefix = prefix.resolve()
    # Relocated copies have arbitrary names. Read only the package ID, never
    # the list of permitted libraries, from their receipt.
    receipt = prefix / "build-receipt.json"
    if package is None and receipt.is_file():
        package = json.loads(receipt.read_text(encoding="utf-8"))["package"]
    records = {}
    system = set()
    sonames = {}
    for path in sorted(prefix.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            if stream.read(4) != b"\x7fELF":
                continue
        tags = dynamic(path)
        if patchelf and (tags["needed"] or tags["runpath"] or tags["rpath"]):
            # Preserve correct upstream paths, including LLVM's multiarch layout.
            if tags["rpath"] or not tags["runpath"] or any(
                not entry.startswith("$ORIGIN") for entry in tags["runpath"]
            ):
                relative = os.path.relpath(prefix / "lib", path.parent)
                search = "$ORIGIN"
                if not path.parent.is_relative_to(prefix / "lib"):
                    search += "/" + relative
                # LLVM ships some modules read-only. Restore their archive
                # permissions before hashing, including on patch failure.
                mode = stat.S_IMODE(path.stat().st_mode)
                try:
                    path.chmod(mode | stat.S_IWUSR)
                    command(patchelf, "--set-rpath", search, path)
                finally:
                    path.chmod(mode)
                tags = dynamic(path)
        validate(path, prefix, tags)
        records[str(path.relative_to(prefix))] = tags

    # Repair the entire tree before running ldd. An executable may need a
    # library whose own dependencies are sorted later in the tree.
    for relative, tags in records.items():
        if tags["needed"]:
            system.update(dependencies(prefix / relative, prefix, tags["needed"], package, sonames))
    return {"elf": records, "system_libraries": sorted(system)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("--package", help="Build package ID before a receipt exists")
    parser.add_argument("--patchelf", help="Repair installed search paths before auditing")
    args = parser.parse_args()
    audit = inspect(args.prefix, args.patchelf, args.package)
    if args.package:
        audit["allowed_system_libraries"] = sorted(allowed_libraries(args.package))
    print(json.dumps(audit))
