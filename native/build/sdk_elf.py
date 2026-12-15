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


def dependencies(path, prefix):
    output = command("ldd", path)
    if "not found" in output:
        raise ValueError(f"{path}: unresolved runtime dependency\n{output}")
    system = []
    sdk_root = Path(os.environ.get("BROADSWORD_SDK_PREFIX", prefix.parent)).resolve()
    for name, target in re.findall(r"^\s*(\S+) => (/.+?) \(0x", output, re.M):
        reject_gpl(path, name)
        resolved = Path(target).resolve(strict=True)
        if resolved.is_relative_to(prefix):
            continue
        if name in PINNED_RUNTIMES or (prefix / "lib" / name).exists() or (path.parent / name).exists():
            raise ValueError(f"{path}: bundled {name} resolved to {target}")
        if resolved.is_relative_to(sdk_root) and sdk_root != Path("/"):
            raise ValueError(f"{path}: dependency outside package: {target}")
        system.append(name)
    return system


def inspect(prefix, patchelf=None):
    prefix = prefix.resolve()
    records = {}
    system = set()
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
            system.update(dependencies(prefix / relative, prefix))
    return {"elf": records, "system_libraries": sorted(system)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("--patchelf", help="Repair installed search paths before auditing")
    args = parser.parse_args()
    print(json.dumps(inspect(args.prefix, args.patchelf)))
