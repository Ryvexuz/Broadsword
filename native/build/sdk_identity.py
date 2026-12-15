"""Inventory files covered by Linux SDK build receipts."""

import hashlib
import os
from pathlib import Path
import stat

RECEIPT = "build-receipt.json"


def installed_files(prefix: Path, package: str) -> list[dict]:
    """Use the same inventory for receipt creation, build reuse and offline checks."""
    def fail(error):
        raise error

    files = []
    for root, dirs, names in os.walk(prefix, onerror=fail, followlinks=False):
        base = Path(root)
        if package == "tools" and base == prefix:
            # Other tools can be installed alongside the staged bootstrap tree.
            dirs[:] = [d for d in dirs if d in ("bin", "include", "lib", "share")]
            names.clear()
        for name in list(dirs):
            if (base / name).is_symlink():
                dirs.remove(name)
                names.append(name)
        for name in names:
            path = base / name
            if path == prefix / RECEIPT:
                continue
            rel = path.relative_to(prefix).as_posix()
            st = path.lstat()
            if stat.S_ISLNK(st.st_mode):
                files.append({"path": rel, "kind": "symlink", "target": os.readlink(path)})
            elif stat.S_ISREG(st.st_mode):
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                files.append({
                    "path": rel, "kind": "file", "mode": f"{stat.S_IMODE(st.st_mode):04o}",
                    "size": st.st_size, "sha256": digest.hexdigest(),
                })
    return sorted(files, key=lambda item: item["path"])
