"""Low-conflict merge preflight, ADR 0005 4-layer DAG dependency check, and scoped test selector for forge.

Python 3.11+, stdlib only. Zero hardcoded absolute paths.
When running cargo checks via `affected --run` or `merge-batch --verify`, invokes
`build/bin/broadsword.exe` so builds share `build/` and honor `disk_floor_gb`.
"""

import sys

sys.dont_write_bytecode = True

import argparse
from collections import defaultdict, deque
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

GLOBAL_NAMES = frozenset({
    "cargo.lock",
    "broadsword.toml",
    "rust-toolchain",
    "rust-toolchain.toml",
})


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _norm_slash(raw: str) -> str:
    return raw.replace("\\", "/")


def _split_clean(raw: str) -> list[str]:
    norm = _norm_slash(raw).strip()
    return [p for p in norm.split("/") if p and p != "."]


def _resolve_norm_path(base_dir: str, rel_or_abs: str) -> str:
    """Lexically resolve `rel_or_abs` against `base_dir` across POSIX/Windows inputs."""
    b = _norm_slash(base_dir).rstrip("/")
    r = _norm_slash(rel_or_abs)
    if r.startswith("/") or (len(r) >= 2 and r[1] == ":" and r[0].isalpha()):
        combined = r
    else:
        combined = f"{b}/{r}" if b else r

    prefix = ""
    rest = combined
    if len(rest) >= 2 and rest[1] == ":" and rest[0].isalpha():
        prefix = rest[:2]
        rest = rest[2:]
    is_abs = rest.startswith("/")
    stack: list[str] = []
    for part in rest.split("/"):
        if not part or part == ".":
            continue
        if part == "..":
            if stack and stack[-1] != "..":
                stack.pop()
            elif not is_abs:
                stack.append("..")
        else:
            stack.append(part)
    joined = "/".join(stack)
    if prefix and is_abs:
        return f"{prefix}/{joined}"
    if prefix:
        return f"{prefix}{joined}"
    if is_abs:
        return f"/{joined}"
    return joined


def _is_under_root(path_norm: str, root_norm: str) -> bool:
    p = path_norm.rstrip("/")
    r = root_norm.rstrip("/")
    if not r:
        return True
    p_cmp = p.lower() if (len(p) >= 2 and p[1] == ":") or (len(r) >= 2 and r[1] == ":") else p
    r_cmp = r.lower() if (len(p) >= 2 and p[1] == ":") or (len(r) >= 2 and r[1] == ":") else r
    return p_cmp == r_cmp or p_cmp.startswith(f"{r_cmp}/")


def _rel_dir_components(manifest_path: str, workspace_root: str) -> list[str] | None:
    """Return path components of `manifest_path`'s directory relative to `workspace_root`."""
    root_norm = _resolve_norm_path("", workspace_root).rstrip("/")
    mf_norm = _resolve_norm_path("", manifest_path)
    pkg_dir = mf_norm.rsplit("/", 1)[0] if "/" in mf_norm else ""
    if not _is_under_root(pkg_dir, root_norm):
        return None
    suffix = pkg_dir[len(root_norm):].lstrip("/")
    return [c for c in suffix.split("/") if c and c != "."]


def classify_member(rel_manifest_dir: str) -> str | None:
    """Map ADR 0005 paths: `core/<c>` -> `'core'`, `platform/<c>` -> `'platform'`, `domains/<d>/<c>` -> `'domains/<d>'`, `host/<c>` -> `'host'`, else `None`."""
    parts = [p for p in _norm_slash(rel_manifest_dir).strip("/").split("/") if p]
    if any(p in (".", "..") for p in parts):
        return None
    if len(parts) == 2 and parts[0] == "core":
        return "core"
    if len(parts) == 2 and parts[0] == "platform":
        return "platform"
    if len(parts) == 3 and parts[0] == "domains":
        return f"domains/{parts[1]}"
    if len(parts) == 2 and parts[0] == "host":
        return "host"
    return None


def _workspace_member_map(metadata: dict) -> tuple[str, dict[str, dict], list[str]]:
    """Extract normalized workspace_root, member id -> package dict, and structural errors."""
    errors: list[str] = []
    ws_root = metadata.get("workspace_root")
    if not isinstance(ws_root, str) or not ws_root:
        return "", {}, ["cargo metadata missing `workspace_root`"]
    ws_root_norm = _resolve_norm_path("", ws_root).rstrip("/")

    packages = metadata.get("packages")
    members = metadata.get("workspace_members")
    if not isinstance(packages, list) or not isinstance(members, list):
        return ws_root_norm, {}, ["cargo metadata missing `packages` or `workspace_members`"]

    by_id: dict[str, dict] = {}
    for pkg in packages:
        pid = pkg.get("id") if isinstance(pkg, dict) else None
        if not isinstance(pid, str) or not pid or pid in by_id:
            errors.append(f"invalid or duplicate package id: {pid!r}")
            continue
        by_id[pid] = pkg

    member_pkgs: dict[str, dict] = {}
    dirs: dict[str, str] = {}
    names: set[str] = set()
    windows = ws_root_norm[1:2] == ":"
    for mid in members:
        if not isinstance(mid, str) or mid not in by_id:
            errors.append(f"workspace member id not found in `packages`: {mid!r}")
            continue
        pkg = by_id[mid]
        name, manifest = pkg.get("name"), pkg.get("manifest_path")
        if not isinstance(name, str) or not name or name in names:
            errors.append(f"invalid or duplicate workspace package name: {name!r}")
            continue
        if not isinstance(manifest, str) or not _norm_slash(manifest).endswith("/Cargo.toml"):
            errors.append(f"invalid manifest for {name}")
            continue
        folder = _resolve_norm_path("", manifest).rsplit("/", 1)[0]
        key = folder.lower() if windows else folder
        if key in dirs:
            errors.append(f"duplicate member directory: {folder}")
        dirs[key] = name
        names.add(name)
        member_pkgs[mid] = pkg
    for pkg in member_pkgs.values():
        deps = pkg.get("dependencies")
        if not isinstance(deps, list):
            errors.append(f"invalid dependencies for {pkg['name']}")
            continue
        parent = _norm_slash(pkg["manifest_path"]).rsplit("/", 1)[0]
        for dep in deps:
            if not isinstance(dep, dict) or not isinstance(dep.get("name"), str) or not dep["name"]:
                errors.append(f"invalid dependency for {pkg['name']}")
                continue
            path = dep.get("path")
            if path is None:
                continue
            if not isinstance(path, str) or not path:
                errors.append(f"invalid dependency path for {pkg['name']}")
                continue
            target = _resolve_norm_path(parent, path)
            if not _is_under_root(target, ws_root_norm):
                errors.append(f"{pkg['name']} dependency {dep['name']} path {path} escapes workspace_root")
            elif dirs.get(target.lower() if windows else target) != dep["name"]:
                errors.append(f"{pkg['name']} dependency {dep['name']} does not match {path}")
    return ws_root_norm, member_pkgs, errors


def _find_member_cycles(members: set[str], adj: dict[str, set[str]]) -> list[list[str]]:
    """Detect directed cycles across workspace members via deterministic DFS."""
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=visited
    seen_cycles: set[tuple[str, ...]] = set()
    cycles: list[list[str]] = []

    def _dfs(node: str, stack: list[str], on_stack: dict[str, int]) -> None:
        state[node] = 1
        on_stack[node] = len(stack)
        stack.append(node)
        for nxt in sorted(adj.get(node, ())):
            if nxt not in members:
                continue
            st = state.get(nxt, 0)
            if st == 1:
                cyc = stack[on_stack[nxt]:] + [nxt]
                body = cyc[:-1]
                min_idx = min(range(len(body)), key=lambda i: body[i])
                canon = tuple(body[min_idx:] + body[:min_idx])
                if canon not in seen_cycles:
                    seen_cycles.add(canon)
                    cycles.append(cyc)
            elif st == 0:
                _dfs(nxt, stack, on_stack)
        stack.pop()
        del on_stack[node]
        state[node] = 2

    for start in sorted(members):
        if state.get(start, 0) == 0:
            _dfs(start, [], {})
    return cycles


def check_workspace_deps(metadata: dict, strict_no_intra_group: bool = False) -> list[str]:
    """Validate ADR 0005 4-layer DAG layout, edge boundaries, L0 bedrock, relative paths, and acyclicity."""
    ws_root_norm, member_pkgs, errors = _workspace_member_map(metadata)
    if errors:
        return errors
    if not member_pkgs:
        return ["workspace contains zero members"]

    pkg_group: dict[str, str] = {}
    pkg_rel_dir: dict[str, str] = {}
    pkg_dir_norm: dict[str, str] = {}
    dir_to_pkg_name: dict[str, str] = {}
    by_name: dict[str, str] = {}
    id_to_name: dict[str, str] = {}

    for pkg in sorted(member_pkgs.values(), key=lambda p: str(p.get("name", ""))):
        name = pkg.get("name", "")
        pid = pkg.get("id", "")
        manifest = pkg.get("manifest_path", "")
        comps = _rel_dir_components(manifest, ws_root_norm)
        if comps is None:
            errors.append(f"member `{name}` manifest `{manifest}` escapes workspace_root `{ws_root_norm}`")
            continue
        rel_dir = "/".join(comps)
        grp = classify_member(rel_dir)
        if grp is None:
            errors.append(
                f"member `{name}` at `{rel_dir}` is outside `core/*`, `platform/*`, `domains/*/*`, and `host/*`"
            )
            continue
        full_dir = f"{ws_root_norm}/{rel_dir}".rstrip("/")
        pkg_group[name] = grp
        pkg_rel_dir[name] = rel_dir
        pkg_dir_norm[name] = full_dir
        dir_to_pkg_name[full_dir.lower() if (len(full_dir) >= 2 and full_dir[1] == ":") else full_dir] = name
        by_name[name] = grp
        if isinstance(pid, str):
            id_to_name[pid] = name

    adj: dict[str, set[str]] = defaultdict(set)

    for pkg in sorted(member_pkgs.values(), key=lambda p: str(p.get("name", ""))):
        from_name = pkg.get("name", "")
        if from_name not in pkg_group:
            continue
        from_grp = pkg_group[from_name]
        from_dir = pkg_dir_norm[from_name]
        is_foundation = pkg_rel_dir[from_name] == "core/foundation"
        for dep in pkg.get("dependencies", []):
            if not isinstance(dep, dict):
                continue
            dep_name = dep.get("name", "")
            dep_path = dep.get("path")
            dep_kind = dep.get("kind")

            if is_foundation:
                errors.append(
                    f"forbidden L0 bedrock edge: `{from_name}` (`core/foundation`) must have zero dependencies, found `{dep_name}`"
                )

            resolved_target_name = dep_name if dep_name in by_name else None

            if isinstance(dep_path, str):
                target_norm = _resolve_norm_path(from_dir, dep_path)
                if not _is_under_root(target_norm, ws_root_norm):
                    errors.append(
                        f"`{from_name}` dependency `{dep_name}` path `{dep_path}` escapes workspace_root"
                    )
                    continue
                target_key = target_norm.lower() if (len(target_norm) >= 2 and target_norm[1] == ":") else target_norm
                if resolved_target_name is None and target_key in dir_to_pkg_name:
                    resolved_target_name = dir_to_pkg_name[target_key]

            if resolved_target_name is None:
                continue
            if resolved_target_name == from_name:
                if dep_kind != "dev":
                    errors.append(f"dependency cycle detected: {from_name} -> {from_name}")
                continue

            adj[from_name].add(resolved_target_name)
            to_grp = by_name[resolved_target_name]

            if from_grp == "core":
                if to_grp != "core":
                    errors.append(
                        f"forbidden ADR 0005 edge: `{from_name}` (`core`) depends on `{resolved_target_name}` (`{to_grp}`)"
                    )
            elif from_grp == "platform":
                if to_grp not in ("core", "platform"):
                    errors.append(
                        f"forbidden ADR 0005 edge: `{from_name}` (`platform`) depends on `{resolved_target_name}` (`{to_grp}`)"
                    )
            elif from_grp.startswith("domains/"):
                if to_grp == "host":
                    errors.append(
                        f"forbidden ADR 0005 edge: `{from_name}` (`{from_grp}`) depends on `{resolved_target_name}` (`host`)"
                    )
                elif to_grp.startswith("domains/"):
                    if from_grp != to_grp:
                        errors.append(
                            f"forbidden ADR 0005 cross-domain edge: `{from_name}` (`{from_grp}`) depends on `{resolved_target_name}` (`{to_grp}`)"
                        )
                    elif strict_no_intra_group:
                        errors.append(
                            f"strict intra-group edge: `{from_name}` (`{from_grp}`) depends on `{resolved_target_name}` (`{to_grp}`)"
                        )
                elif to_grp not in ("core", "platform"):
                    errors.append(
                        f"forbidden ADR 0005 edge: `{from_name}` (`{from_grp}`) depends on `{resolved_target_name}` (`{to_grp}`)"
                    )
            elif from_grp == "host":
                # Layer 3 (host/*) may depend on core/*, platform/*, domains/*/*, and host/* (acyclic).
                pass

    graph, error = _resolved_edges(metadata, member_pkgs)
    if error:
        errors.append(error)
    for nid, deps in graph.items():
        if nid in id_to_name:
            for did in deps:
                if did in id_to_name and did != nid:
                    adj[id_to_name[nid]].add(id_to_name[did])

    for cyc in _find_member_cycles(set(pkg_group.keys()), adj):
        errors.append(f"dependency cycle detected: {' -> '.join(cyc)}")

    return errors


def _is_global_path(comps: list[str]) -> bool:
    # A member manifest can unify features for otherwise unrelated consumers.
    # Both developer tools include the Studio source as a CST fixture outside Cargo's DAG.
    if comps[-1].lower() == "cargo.toml" or "/".join(comps).lower() == "host/desktop-studio/src/lib.rs":
        return True
    for c in comps:
        low = c.lower()
        if low in GLOBAL_NAMES or low == ".cargo":
            return True
    return False


def _resolved_edges(metadata: dict, members: dict[str, dict]) -> tuple[dict[str, list[str]], str | None]:
    """Read both Cargo edge formats. Keep valid edges for diagnostics on partial graphs."""
    if "resolve" not in metadata:
        return {}, None  # Declaration-only input.
    resolve = metadata["resolve"]
    if not isinstance(resolve, dict) or not isinstance(resolve.get("nodes"), list):
        return {}, "invalid cargo resolve graph"
    fwd: dict[str, list[str]] = {}
    for node in resolve["nodes"]:
        nid = node.get("id") if isinstance(node, dict) else None
        if not isinstance(nid, str) or nid in fwd or not ("dependencies" in node or "deps" in node):
            return fwd, "invalid or duplicate cargo resolve node"
        plain, named = node.get("dependencies", []), node.get("deps", [])
        if not isinstance(plain, list) or not isinstance(named, list):
            return fwd, "invalid cargo resolve dependency lists"
        deps = plain + [item.get("pkg") if isinstance(item, dict) else None for item in named]
        if not all(isinstance(dep, str) for dep in deps):
            return fwd, "invalid cargo resolve dependency"
        fwd[nid] = deps
    if not members.keys() <= fwd.keys() or any(dep not in fwd for deps in fwd.values() for dep in deps):
        return fwd, "incomplete cargo resolve graph"
    return fwd, None


def _reverse_member_graph(metadata: dict, member_pkgs: dict[str, dict]) -> dict[str, set[str]] | None:
    """Build package-id reverse dependency map among workspace members."""
    reverse: dict[str, set[str]] = defaultdict(set)
    fwd, error = _resolved_edges(metadata, member_pkgs)
    if error:
        return None
    if fwd:
        # Transitive closure across resolve nodes (matches broadsword affected.rs),
        # recording member -> member reachability cleanly.
        for start_id in member_pkgs:
            seen = {start_id}
            q = deque([start_id])
            while q:
                cur = q.popleft()
                for nxt in fwd.get(cur, ()):
                    if nxt not in seen:
                        seen.add(nxt)
                        if nxt in member_pkgs and nxt != start_id:
                            reverse[nxt].add(start_id)
                        q.append(nxt)
    # Include declared member edges even when the active feature set omits them.
    name_to_id = {pkg.get("name", ""): mid for mid, pkg in member_pkgs.items()}
    for mid, pkg in member_pkgs.items():
        for dep in pkg.get("dependencies", []):
            if isinstance(dep, dict):
                dn = dep.get("name", "")
                if dn in name_to_id and name_to_id[dn] != mid:
                    reverse[name_to_id[dn]].add(mid)
    return reverse


def select_affected(metadata: dict, changed_files: list[str]) -> tuple[str, list[str], list[str], list[str]]:
    """Select SCOPED (direct, affected) or FULL with fail-closed reasons."""
    if not changed_files:
        return ("FULL", [], [], ["no changed files given"])

    ws_root_norm, member_pkgs, errors = _workspace_member_map(metadata)
    if errors or not member_pkgs:
        return ("FULL", [], [], errors or ["no workspace members found"])

    members: list[tuple[str, str, list[str]]] = []
    for mid, pkg in member_pkgs.items():
        comps = _rel_dir_components(pkg.get("manifest_path", ""), ws_root_norm)
        if comps is None:
            return ("FULL", [], [], [f"member `{pkg.get('name')}` escapes workspace root"])
        members.append((mid, pkg.get("name", ""), comps))

    full_reasons: list[str] = []
    direct_files: dict[str, list[str]] = defaultdict(list)

    for raw in changed_files:
        comps = _norm_slash(raw).split("/")
        if any(c in ("", ".", "..") for c in comps) or ":" in raw or not raw.isprintable():
            full_reasons.append(f"invalid or empty changed path: {raw!r}")
            continue
        if _is_global_path(comps):
            full_reasons.append(f"global file changed: {'/'.join(comps)}")
            continue
        owner = None
        for mid, name, mdir in members:
            if len(mdir) < len(comps) and comps[: len(mdir)] == mdir:
                if owner is None or len(mdir) > len(owner[2]):
                    owner = (mid, name, mdir)
        if owner is None:
            full_reasons.append(f"changed file maps to no workspace member: {'/'.join(comps)}")
        else:
            direct_files[owner[0]].append("/".join(comps))

    if full_reasons:
        return ("FULL", [], [], full_reasons)

    reverse = _reverse_member_graph(metadata, member_pkgs)
    if reverse is None:
        return ("FULL", [], [], ["incomplete cargo resolve graph"])
    id_to_name = {mid: name for mid, name, _ in members}
    direct_names = sorted(id_to_name[mid] for mid in direct_files)

    seen_ids = set(direct_files.keys())
    queue = deque(sorted(direct_files.keys()))
    reasons = [
        f"{id_to_name[mid]}: {', '.join(sorted(files)[:3])}"
        + (f" (+{len(files) - 3} more)" if len(files) > 3 else "")
        for mid, files in sorted(direct_files.items(), key=lambda kv: id_to_name[kv[0]])
    ]
    while queue:
        cur = queue.popleft()
        for up in sorted(reverse.get(cur, ())):
            if up not in seen_ids:
                seen_ids.add(up)
                queue.append(up)
                reasons.append(f"{id_to_name[up]}: depends on {id_to_name[cur]}")

    affected_names = sorted(id_to_name[mid] for mid in seen_ids)
    return ("SCOPED", direct_names, affected_names, reasons)


def _run_cargo_metadata(forge_dir: Path, no_deps: bool) -> dict:
    cmd = [
        "cargo",
        "metadata",
        "--manifest-path",
        str(forge_dir / "Cargo.toml"),
        "--format-version",
        "1",
        "--offline",
    ]
    if no_deps:
        cmd.append("--no-deps")
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"cargo metadata failed: {res.stderr.strip() or res.stdout.strip()}")
    return json.loads(res.stdout)


def _run_git(forge_dir: Path, args: list[str], binary: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(forge_dir), *args],
        capture_output=True,
        text=not binary,
        check=False,
    )


def _parse_nul_list(raw: bytes) -> list[str]:
    return [chunk.decode("utf-8", errors="replace") for chunk in raw.split(b"\0") if chunk]


def _working_tree_and_diff_files(forge_dir: Path, base: str | None) -> list[str]:
    files: set[str] = set()
    if base:
        diff = _run_git(forge_dir, ["diff", "-z", "--name-only", "--no-renames", f"{base}...HEAD"], binary=True)
        if diff.returncode != 0:
            raise RuntimeError(
                f"git diff failed for {base}...HEAD: {diff.stderr.decode('utf-8', errors='replace').strip()}"
            )
        files.update(_parse_nul_list(diff.stdout))

    status = _run_git(forge_dir, ["status", "-z", "--porcelain", "-uall"], binary=True)
    if status.returncode != 0:
        raise RuntimeError(
            f"git status failed: {status.stderr.decode('utf-8', errors='replace').strip()}"
        )
    entries = status.stdout.split(b"\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        xy = entry[:2].decode("ascii", errors="replace")
        path = entry[3:].decode("utf-8", errors="replace")
        files.add(path)
        if "R" in xy or "C" in xy:
            if i < len(entries) and entries[i]:
                files.add(entries[i].decode("utf-8", errors="replace"))
            i += 1
    return sorted(files)


def _broadsword_exe(root: Path) -> Path:
    exe = root / "build" / "bin" / ("broadsword.exe" if os.name == "nt" else "broadsword")
    if not exe.is_file():
        raise RuntimeError(f"broadsword executable not found at {exe}")
    return exe


def _broadsword_project_name(root: Path, forge_dir: Path) -> str:
    default_forge = (root / "projects" / "forge").resolve()
    if forge_dir.resolve() == default_forge:
        return "forge"
    return forge_dir.resolve().name


# Conceptual duplication allowlists (ADR 0005 canonical owners + documented exceptions / pending waves).
MATH_WRAPPER_ALLOWLIST = frozenset({
    "core/mesh-kernel/src/vec3.rs",
    "core/mesh-kernel/src/broadphase.rs",
    "core/scene/src/math.rs",
    "domains/model/animation-core/src/math.rs",
    "domains/physics/rigid-body/src/lib.rs",
    "domains/render/path-tracer/src/math.rs",
})

MATH_DOMAIN_ALLOWLIST = {
    "domains/geo/gis-core/src/spatial.rs": "2D f64 Quadtree Aabb (distinct from 3D DAabb3)",
}

SHA256_PENDING_M5B2_ALLOWLIST = frozenset({
    "domains/physics/crash-sim/src/agent/mod.rs",
    "domains/physics/crash-sim/tests/format.rs",
})

JSON_WRAPPER_ALLOWLIST = frozenset({
    "core/agent-api/src/json.rs",
    "domains/dev/debugger-profiler/src/dap.rs",
})

JSON_PENDING_ALLOWLIST = {
    "domains/physics/crash-sim/tests/gltf_export.rs": "M5b-2 crash-sim split",
}

CREATE_WINDOW_CANONICAL = frozenset({
    "platform/window-input/src/win32.rs",
    "platform/window-input/src/desktop.rs",
})

CREATE_WINDOW_ALLOWLIST = {
    "platform/editor-shell/src/win32.rs": "zero-crate-dep invariant under editor-shell/tests/structure.rs",
    "platform/gpu/tests/gpu.rs": "M5c GPU surface test fixture",
}

LOAD_LIBRARY_ALLOWLIST = {
    "platform/editor-shell/src/plugin_dll.rs": "zero-crate-dep invariant under editor-shell/tests/structure.rs",
}

# Consolidated onto platform/gpu::GpuContext (only platform/gpu/src/ may call request_device).

_DUP_PATTERNS = {
    "struct_math": re.compile(r"\b(?:pub(?:\([^)]*\))?\s+)?struct\s+(Vec3|Quat|Mat3|Mat4|Aabb)\b"),
    "fn_hash": re.compile(r"\bfn\s+(crc32|adler32)\s*(?:<|\()"),
    "fn_sha256": re.compile(r"\bfn\s+(sha256(?:_hex|_reader|_digest)?)\s*(?:<|\()"),
    "fn_f16": re.compile(r"\bfn\s+(f16_(?:to_f32|bits_to_f32)|f32_to_f16)\s*(?:<|\()"),
    "fn_json": re.compile(r"\bfn\s+(parse_json(?:_with_options|_str)?)\s*(?:<|\()"),
    "win32_window": re.compile(r"\b(CreateWindowExW)\b"),
    "win32_dll": re.compile(r"\b(LoadLibrary(?:Ex)?W)\b"),
    "wgpu_device": re.compile(r"\b(request_device)\b"),
}


def _strip_line_comment(line: str) -> str:
    stripped = line.lstrip()
    if stripped.startswith("//"):
        return ""
    return line


def check_duplication(forge_dir: Path) -> list[str]:
    """Fail closed on unallowlisted conceptual duplicates across `forge_dir/{core,platform,domains,host}`."""
    violations: list[str] = []
    scan_roots = [forge_dir / d for d in ("core", "platform", "domains", "host")]
    rs_files: list[Path] = []
    for sr in scan_roots:
        if not sr.is_dir():
            continue
        for p in sorted(sr.rglob("*.rs")):
            rel = p.relative_to(forge_dir).as_posix()
            parts = rel.split("/")
            if any(seg in ("target", "build", ".git") for seg in parts):
                continue
            rs_files.append(p)

    for p in rs_files:
        rel = p.relative_to(forge_dir).as_posix()
        text = p.read_text(encoding="utf-8", errors="replace")
        has_foundation = "foundation::" in text
        has_foundation_json = "foundation::json" in text

        for idx, raw_line in enumerate(text.splitlines(), 1):
            line = _strip_line_comment(raw_line)
            if not line:
                continue

            m = _DUP_PATTERNS["struct_math"].search(line)
            if m:
                if rel.startswith("core/foundation/src/"):
                    pass
                elif rel in MATH_WRAPPER_ALLOWLIST:
                    if not has_foundation:
                        violations.append(
                            f"{rel}:{idx}: math compatibility wrapper `struct {m.group(1)}` no longer references `foundation::`"
                        )
                elif rel not in MATH_DOMAIN_ALLOWLIST:
                    violations.append(
                        f"{rel}:{idx}: unallowlisted duplicate math `struct {m.group(1)}` (canonical owner: core/foundation)"
                    )

            m = _DUP_PATTERNS["fn_hash"].search(line)
            if m and rel != "core/foundation/src/hash.rs":
                violations.append(
                    f"{rel}:{idx}: unallowlisted duplicate hash `{m.group(1)}` (canonical owner: core/foundation::hash)"
                )

            m = _DUP_PATTERNS["fn_sha256"].search(line)
            if m:
                if rel == "core/foundation/src/sha256.rs":
                    pass
                elif rel not in SHA256_PENDING_M5B2_ALLOWLIST:
                    violations.append(
                        f"{rel}:{idx}: unallowlisted duplicate `{m.group(1)}` (canonical owner: core/foundation::sha256)"
                    )

            m = _DUP_PATTERNS["fn_f16"].search(line)
            if m and rel != "core/foundation/src/f16.rs":
                violations.append(
                    f"{rel}:{idx}: unallowlisted duplicate `{m.group(1)}` (canonical owner: core/foundation::f16)"
                )

            m = _DUP_PATTERNS["fn_json"].search(line)
            if m:
                if rel == "core/foundation/src/json.rs":
                    pass
                elif rel in JSON_WRAPPER_ALLOWLIST:
                    if not has_foundation_json:
                        violations.append(
                            f"{rel}:{idx}: json adapter `{m.group(1)}` no longer references `foundation::json`"
                        )
                elif rel not in JSON_PENDING_ALLOWLIST:
                    violations.append(
                        f"{rel}:{idx}: unallowlisted duplicate JSON parser `{m.group(1)}` (canonical owner: core/foundation::json)"
                    )

            m = _DUP_PATTERNS["win32_window"].search(line)
            if m:
                if rel in CREATE_WINDOW_CANONICAL or rel in CREATE_WINDOW_ALLOWLIST:
                    pass
                else:
                    violations.append(
                        f"{rel}:{idx}: unallowlisted Win32 window `{m.group(1)}` (canonical owner: platform/window-input)"
                    )

            m = _DUP_PATTERNS["win32_dll"].search(line)
            if m:
                if rel == "core/foundation/src/dynlib.rs" or rel in LOAD_LIBRARY_ALLOWLIST:
                    pass
                else:
                    violations.append(
                        f"{rel}:{idx}: unallowlisted DLL loader `{m.group(1)}` (canonical owner: core/foundation::dynlib)"
                    )

            m = _DUP_PATTERNS["wgpu_device"].search(line)
            if m:
                if rel.startswith("platform/gpu/src/"):
                    pass
                else:
                    violations.append(
                        f"{rel}:{idx}: unallowlisted GPU device constructor `{m.group(1)}` (canonical owner: platform/gpu::GpuContext)"
                    )

    return violations


def cmd_check_deps(args: argparse.Namespace) -> int:
    forge_dir = Path(args.forge).resolve()
    meta = _run_cargo_metadata(forge_dir, no_deps=False)
    violations = check_workspace_deps(meta, strict_no_intra_group=args.strict_no_intra_group)
    dup_violations = check_duplication(forge_dir)
    all_violations = violations + dup_violations
    count = len(meta.get("workspace_members", []))
    if all_violations:
        for v in all_violations:
            print(f"VIOLATION: {v}", file=sys.stderr)
        return 1
    print(f"forge deps: ok ({count} crates, 0 violations, 0 unallowlisted duplicates)")
    return 0


def _same_features(forge_dir: Path, affected: list[str]) -> bool:
    """A smaller root set may activate different features on shared dependencies."""
    def features(flags: list[str]) -> dict[str, set[str]]:
        cmd = ["cargo", "tree", "--offline", "--locked", "--prefix", "none",
               "--charset", "ascii", "--format", "{p}\t{f}", *flags]
        result = subprocess.run(cmd, cwd=forge_dir, capture_output=True, check=True, encoding="utf-8")
        rows: dict[str, set[str]] = defaultdict(set)
        for line in result.stdout.splitlines():
            if line in ("", "[build-dependencies]", "[dev-dependencies]"):
                continue
            package, active = line.removesuffix(" (*)").split("\t")
            rows[package].add(active)
        return rows

    if not affected:
        return False
    try:
        whole = features(["--workspace"])
        scoped = features([arg for pkg in affected for arg in ("-p", pkg)])
    except (OSError, ValueError, subprocess.CalledProcessError):
        return False
    # Multiple feature sets for the same package can represent distinct host
    # and target builds. The flattened tree cannot prove which set goes where.
    return bool(scoped) and all(
        len(active) == 1 and whole.get(pkg) == active for pkg, active in scoped.items()
    )


def _run_scoped_cargo(root: Path, forge_dir: Path, mode: str, affected: list[str]) -> int:
    if mode == "SCOPED" and not _same_features(forge_dir, affected):
        print("running full workspace: scoped feature parity could not be established")
        mode = "FULL"
    exe = _broadsword_exe(root)
    proj = _broadsword_project_name(root, forge_dir)
    pkg_flags = ["--workspace"] if mode == "FULL" else [arg for pkg in affected for arg in ("-p", pkg)]
    clippy_cmd = [
        str(exe),
        "run",
        proj,
        "--",
        "cargo",
        "clippy",
        "--offline",
        *pkg_flags,
        "--all-targets",
        "--",
        "-D",
        "warnings",
    ]
    print(f"running: {' '.join(clippy_cmd)}")
    r1 = subprocess.run(clippy_cmd, cwd=str(root), check=False)
    if r1.returncode != 0:
        return r1.returncode

    test_cmd = [
        str(exe),
        "run",
        proj,
        "--",
        "cargo",
        "test",
        "--offline",
        *pkg_flags,
    ]
    print(f"running: {' '.join(test_cmd)}")
    r2 = subprocess.run(test_cmd, cwd=str(root), check=False)
    return r2.returncode


def cmd_affected(args: argparse.Namespace, root: Path) -> int:
    forge_dir = Path(args.forge).resolve()
    meta = _run_cargo_metadata(forge_dir, no_deps=False)
    changed = _working_tree_and_diff_files(forge_dir, args.base)
    mode, direct, affected, reasons = select_affected(meta, changed)
    print(f"mode: {mode}")
    print(f"direct ({len(direct)}): {', '.join(direct) if direct else '(none)'}")
    print(f"affected ({len(affected)}): {', '.join(affected) if affected else '(workspace)'}")
    for reason in reasons:
        print(f"  - {reason}")

    if not args.run:
        return 0
    violations = check_workspace_deps(meta)
    if violations:
        for v in violations:
            print(f"VIOLATION: {v}", file=sys.stderr)
        return 1
    return _run_scoped_cargo(root, forge_dir, mode, affected)


def _branch_files(forge_dir: Path, base: str, branch: str) -> list[str]:
    res = _run_git(forge_dir, ["diff", "-z", "--name-only", "--no-renames", f"{base}...{branch}"], binary=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"git diff failed for {base}...{branch}: {res.stderr.decode('utf-8', errors='replace').strip()}"
        )
    return _parse_nul_list(res.stdout)


def _map_files_to_crates(meta: dict | None, files: list[str]) -> set[str]:
    if not meta or not files:
        return set()
    ws_root_norm, member_pkgs, errors = _workspace_member_map(meta)
    if errors:
        return set()
    members = []
    for pkg in member_pkgs.values():
        comps = _rel_dir_components(pkg.get("manifest_path", ""), ws_root_norm)
        if comps is not None:
            members.append((pkg.get("name", ""), comps))
    touched: set[str] = set()
    for raw in files:
        comps = _split_clean(raw)
        owner = None
        for name, mdir in members:
            if len(mdir) < len(comps) and comps[: len(mdir)] == mdir:
                if owner is None or len(mdir) > len(owner[1]):
                    owner = (name, mdir)
        if owner:
            touched.add(owner[0])
    return touched


def _preflight_branches(
    forge_dir: Path, base: str, branches: list[str],
) -> tuple[str, list[str], str] | int:
    """Return the exact base commit, input commits and resulting tree, or a failure code."""
    base_res = _run_git(forge_dir, ["rev-parse", "--verify", f"{base}^{{commit}}"])
    if base_res.returncode != 0:
        print(f"preflight: invalid base ref '{base}': {base_res.stderr.strip()}", file=sys.stderr)
        return 2
    base_commit = base_res.stdout.strip()

    meta: dict | None = None
    if (forge_dir / "Cargo.toml").is_file():
        try:
            meta = _run_cargo_metadata(forge_dir, no_deps=True)
        except RuntimeError:
            meta = None

    file_owners: dict[str, list[str]] = defaultdict(list)
    crate_owners: dict[str, list[str]] = defaultdict(list)

    tips: list[str] = []
    for br in branches:
        chk = _run_git(forge_dir, ["rev-parse", "--verify", "--end-of-options", f"{br}^{{commit}}"])
        if chk.returncode != 0:
            print(f"preflight: invalid branch ref '{br}': {chk.stderr.strip()}", file=sys.stderr)
            return 2
        tips.append(chk.stdout.strip())
        files = _branch_files(forge_dir, base_commit, tips[-1])
        crates = sorted(_map_files_to_crates(meta, files))
        print(
            f"branch {br}: {len(files)} file(s)"
            + (f", crates=[{', '.join(crates)}]" if crates else "")
        )
        for f in files:
            file_owners[f].append(br)
        for c in crates:
            crate_owners[c].append(br)

    for path, brs in sorted(file_owners.items()):
        if len(brs) > 1:
            print(f"OVERLAP file {path}: {', '.join(brs)}")
    for crate, brs in sorted(crate_owners.items()):
        if len(brs) > 1:
            print(f"OVERLAP crate {crate}: {', '.join(brs)}")

    current_tree = base_commit
    for idx, (br, tip) in enumerate(zip(branches, tips), 1):
        mb_res = _run_git(forge_dir, ["merge-base", base_commit, tip])
        if mb_res.returncode != 0:
            print(f"preflight: no common merge-base for {base} and {br}", file=sys.stderr)
            return 2
        merge_base = mb_res.stdout.strip()
        mt = _run_git(
            forge_dir,
            [
                "merge-tree",
                "--write-tree",
                "-z",
                "--name-only",
                "--no-messages",
                f"--merge-base={merge_base}",
                current_tree,
                tip,
            ],
            binary=True,
        )
        if mt.returncode != 0:
            parts = _parse_nul_list(mt.stdout)
            conflicts = parts[1:] if len(parts) > 1 else []
            err = mt.stderr.decode("utf-8", errors="replace").strip()
            print(f"preflight: CONFLICT at step {idx} merging `{br}`:")
            for c in conflicts:
                print(f"  conflict: {c}")
            if err and not conflicts:
                print(f"  git: {err}")
            return 1
        out_parts = _parse_nul_list(mt.stdout)
        if not out_parts:
            print(f"preflight: unexpected empty output from git merge-tree for `{br}`", file=sys.stderr)
            return 2
        current_tree = out_parts[0].strip()

    print(f"preflight: CLEAN ({len(branches)} branch(es), final tree {current_tree})")
    return base_commit, tips, current_tree


def _materialize_tree(forge: Path, tree: str, dst: Path) -> None:
    """Read raw Git blobs only. No live files, index, checkout filters or export-ignore rules."""
    listing = _run_git(forge, ["ls-tree", "-rz", tree], binary=True)
    if listing.returncode:
        raise RuntimeError("cannot list prospective merge tree")
    files = []
    for row in listing.stdout.split(b"\0"):
        if not row:
            continue
        header, name = row.split(b"\t", 1)
        mode, kind, oid = header.split()
        path = (dst / name.decode("utf-8")).resolve()
        if kind != b"blob" or mode not in (b"100644", b"100755") or not path.is_relative_to(dst):
            raise RuntimeError(f"cannot safely materialize {name!r} for dependency preflight")
        files.append((oid, path))

    batch = subprocess.run(
        ["git", "-C", str(forge), "cat-file", "--batch"],
        input=b"".join(oid + b"\n" for oid, _ in files), capture_output=True,
    )
    if batch.returncode:
        raise RuntimeError("cannot read prospective merge blobs")
    data = io.BytesIO(batch.stdout)
    for oid, path in files:
        actual, kind, size = data.readline().split()
        content = data.read(int(size))
        if actual != oid or kind != b"blob" or len(content) != int(size) or data.read(1) != b"\n":
            raise RuntimeError(f"invalid Git blob for {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(content)


def _check_candidate(root: Path, forge: Path, tree: str) -> bool:
    scratch = root / "scratch"
    try:
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch, prefix="forge-merge-") as tmp:
            preview = Path(tmp).resolve()
            _materialize_tree(forge, tree, preview)
            if not (preview / "Cargo.toml").is_file():
                raise RuntimeError("missing Cargo.toml in the prospective Forge workspace")
            meta = _run_cargo_metadata(preview, no_deps=False)
            violations = check_workspace_deps(meta)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"merge-batch: dependency preflight failed for {tree}: {exc}", file=sys.stderr)
        return False
    for violation in violations:
        print(f"VIOLATION: {violation}", file=sys.stderr)
    return not violations


def cmd_preflight(args: argparse.Namespace) -> int:
    if not args.branches:
        print("preflight: specify at least one branch", file=sys.stderr)
        return 2
    forge_dir = Path(args.forge).resolve()
    result = _preflight_branches(forge_dir, args.base, args.branches)
    return result if isinstance(result, int) else 0


def cmd_merge_batch(args: argparse.Namespace, root: Path) -> int:
    if not args.branches:
        print("merge-batch: specify at least one branch", file=sys.stderr)
        return 2
    forge_dir = Path(args.forge).resolve()

    if getattr(args, "require_comparators", False) and getattr(args, "evidence", None) is None:
        print("merge-batch: --require-comparators requires --evidence", file=sys.stderr)
        return 2
    if getattr(args, "headroom", None) is not None and getattr(args, "evidence", None) is None:
        print("merge-batch: --headroom requires --evidence", file=sys.stderr)
        return 2
    if getattr(args, "evidence", None) is not None:
        errs = check_evidence_gate(
            Path(args.evidence),
            root=root,
            forge_dir=forge_dir,
            headroom_path=Path(args.headroom) if getattr(args, "headroom", None) is not None else None,
            require_comparators=bool(getattr(args, "require_comparators", False)),
            check_live_revisions=not bool(getattr(args, "allow_historical_sha", False)),
            allow_historical_sha=bool(getattr(args, "allow_historical_sha", False)),
            artifact_root=getattr(args, "artifact_root", None),
        )
        if errs:
            for e in errs:
                print(f"EVIDENCE GATE FAILED: {e}", file=sys.stderr)
            return 1

    dirty = _run_git(forge_dir, ["status", "--porcelain", "-uall"])
    if dirty.returncode != 0 or dirty.stdout.strip():
        print("merge-batch: working tree must be clean before merging", file=sys.stderr)
        return 1

    head_branch = _run_git(forge_dir, ["rev-parse", "--abbrev-ref", "HEAD"])
    if head_branch.returncode != 0 or head_branch.stdout.strip() != args.base:
        actual = head_branch.stdout.strip() if head_branch.returncode == 0 else "?"
        print(
            f"merge-batch: HEAD must be on `{args.base}` (currently `{actual}`)",
            file=sys.stderr,
        )
        return 1

    result = _preflight_branches(forge_dir, args.base, args.branches)
    if isinstance(result, int):
        return result
    old_base, tips, tree = result
    if not _check_candidate(root, forge_dir, tree):
        return 1
    current = _run_git(forge_dir, ["rev-parse", "HEAD"])
    branch = _run_git(forge_dir, ["rev-parse", "--abbrev-ref", "HEAD"])
    status = _run_git(forge_dir, ["status", "--porcelain", "-uall"])
    if (current.returncode or branch.returncode or status.returncode or status.stdout.strip()
            or current.stdout.strip() != old_base or branch.stdout.strip() != args.base):
        print("merge-batch: checkout changed during dependency preflight", file=sys.stderr)
        return 1
    for br, tip in zip(args.branches, tips):
        m = _run_git(forge_dir, ["merge", "--no-edit", tip])
        if m.returncode != 0:
            _run_git(forge_dir, ["merge", "--abort"])
            print(f"merge-batch: failed merging `{br}`:\n{m.stdout}\n{m.stderr}", file=sys.stderr)
            return 1
        print(f"merged: {br}")

    if _run_git(forge_dir, ["rev-parse", "HEAD^{tree}"]).stdout.strip() != tree:
        print("merge-batch: merged tree differs from the dependency preflight", file=sys.stderr)
        return 1
    meta = _run_cargo_metadata(forge_dir, no_deps=False)
    violations = check_workspace_deps(meta)
    if violations:
        for v in violations:
            print(f"VIOLATION: {v}", file=sys.stderr)
        return 1
    print(f"forge deps: ok ({len(meta.get('workspace_members', []))} crates, 0 violations)")
    if args.verify:
        changed = _working_tree_and_diff_files(forge_dir, old_base)
        mode, direct, affected, reasons = select_affected(meta, changed)
        print(f"batch verify mode: {mode} (direct={direct}, affected={affected})")
        for reason in reasons:
            print(f"  - {reason}")
        return _run_scoped_cargo(root, forge_dir, mode, affected)

    return 0


def _load_verify_swarm():
    mod_name = "verify_swarm"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    script = Path(__file__).resolve().parent / "verify_swarm.py"
    spec = importlib.util.spec_from_file_location(mod_name, script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load verify_swarm from {script}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def check_evidence_gate(
    evidence_path: Path,
    *,
    root: Path,
    forge_dir: Path | None = None,
    headroom_path: Path | None = None,
    require_comparators: bool = False,
    check_live_revisions: bool = True,
    allow_historical_sha: bool = False,
    artifact_root: Path | None = None,
    allow_known_ignored: bool = False,
) -> list[str]:
    """Validate `broadsword-evidence-v1` artifact/revision integrity and optional headroom gate."""
    vs = _load_verify_swarm()
    try:
        payload = vs.load_evidence_payloads(evidence_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return [f"cannot read evidence file `{evidence_path}`: {exc}"]

    exp_bs = None
    exp_fg = None
    if check_live_revisions and not allow_historical_sha:
        try:
            revs = vs.collect_revisions(root, forge_dir=forge_dir)
            exp_bs = revs["broadsword_root"]
            exp_fg = revs["forge"]
        except ValueError as exc:
            return [f"cannot resolve live git revisions: {exc}"]

    if artifact_root is not None and not allow_historical_sha:
        return ["--artifact-root requires --allow-historical-sha"]
    errs = vs.validate_evidence_bundle(
        payload,
        root=artifact_root or root,
        expected_broadsword_sha=exp_bs,
        expected_forge_sha=exp_fg,
        require_comparators=require_comparators,
        allow_known_ignored=allow_known_ignored,
    )

    if headroom_path is not None:
        try:
            hr_payload = json.loads(headroom_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errs.append(f"cannot read headroom spec `{headroom_path}`: {exc}")
            return errs
        samples = hr_payload.get("samples") if isinstance(hr_payload, dict) else None
        peak_rss = hr_payload.get("peak_rss_mib") if isinstance(hr_payload, dict) else None
        disk_free_gb = shutil.disk_usage(root).free / float(1024**3)
        errs.extend(
            vs.validate_headroom_gate(
                hr_payload,
                samples=samples,
                peak_rss_mib=peak_rss,
                disk_free_gb=disk_free_gb,
            )
        )
    return errs


def cmd_verify_evidence(args: argparse.Namespace, root: Path) -> int:
    root_dir = Path(args.root).resolve() if args.root else root
    forge_dir = Path(args.forge).resolve() if args.forge else (root_dir / "projects" / "forge")
    allow_hist = bool(args.allow_historical_sha)
    errs = check_evidence_gate(
        Path(args.evidence),
        root=root_dir,
        forge_dir=forge_dir,
        headroom_path=Path(args.headroom) if args.headroom else None,
        require_comparators=args.require_comparators,
        check_live_revisions=not allow_hist,
        allow_historical_sha=allow_hist,
        artifact_root=args.artifact_root,
    )
    if errs:
        for e in errs:
            print(f"EVIDENCE GATE FAILED: {e}", file=sys.stderr)
        return 1
    print("forge evidence: ok")
    return 0


def build_parser(default_forge: Path) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="forge_merge.py",
        description="ADR 0005 4-layer DAG dependency validation, affected-crate selection, and zero-checkout merge preflight",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_deps = sub.add_parser("check-deps", help="Validate workspace layout and ADR 0005 4-layer DAG boundaries")
    p_deps.add_argument("--forge", default=str(default_forge), help="Path to forge workspace")
    p_deps.add_argument(
        "--strict-no-intra-group",
        action="store_true",
        help="Also flag dependencies between two crates in the same domains/<domain>",
    )

    p_aff = sub.add_parser("affected", help="Select direct & transitive affected crates")
    p_aff.add_argument("--forge", default=str(default_forge), help="Path to forge workspace")
    p_aff.add_argument("--base", default=None, help="Git ref to diff against HEAD (plus working tree)")
    p_aff.add_argument(
        "--run",
        action="store_true",
        help="Run check-deps plus clippy and tests for affected packages via build/bin/broadsword",
    )

    p_pre = sub.add_parser("preflight", help="In-memory git merge-tree check for a batch of branches")
    p_pre.add_argument("--forge", default=str(default_forge), help="Path to forge workspace")
    p_pre.add_argument("--base", default="main", help="Base branch/ref (default: main)")
    p_pre.add_argument("branches", nargs="+", help="Branches to simulate merging in order")

    p_mb = sub.add_parser("merge-batch", help="Check the prospective Forge DAG, merge pinned tips, recheck dependencies and optionally verify")
    p_mb.add_argument("--forge", default=str(default_forge), help="Path to forge workspace")
    p_mb.add_argument("--base", default="main", help="Base branch (HEAD must match; default: main)")
    p_mb.add_argument("--verify", action="store_true", help="Run affected --run once on the merged batch")
    p_mb.add_argument("--evidence", default=None, help="Optional broadsword-evidence-v1 JSON gate file")
    p_mb.add_argument("--headroom", default=None, help="Workload headroom gate JSON (requires --evidence)")
    p_mb.add_argument("--require-comparators", action="store_true", help="Require non-empty comparator_results in --evidence")
    p_mb.add_argument("--check-live-revisions", action="store_true", help="Verify evidence SHAs match live HEAD (default)")
    p_mb.add_argument("--allow-historical-sha", action="store_true", help="Allow older revisions, still verify hashes")
    p_mb.add_argument("--artifact-root", type=Path, help="Archived artifact tree for --allow-historical-sha")
    p_mb.add_argument("branches", nargs="+", help="Branches to merge into --base")

    p_ev = sub.add_parser("verify-evidence", help="Validate broadsword-evidence-v1 JSON/Markdown and optional headroom gate")
    p_ev.add_argument("evidence", help="Path to evidence JSON or Markdown file")
    p_ev.add_argument("--root", default=None, help="Broadsword repo root for artifact SHA-256 verification")
    p_ev.add_argument("--forge", default=None, help="Path to forge workspace (defaults to <root>/projects/forge)")
    p_ev.add_argument("--headroom", default=None, help="Optional headroom gate spec JSON")
    p_ev.add_argument("--require-comparators", action="store_true", help="Require non-empty comparator_results")
    p_ev.add_argument("--check-live-revisions", action="store_true", help="Verify SHAs match live git HEAD (default)")
    p_ev.add_argument("--allow-historical-sha", action="store_true", help="Allow older revisions, still verify hashes")
    p_ev.add_argument("--artifact-root", type=Path, help="Archived artifact tree for --allow-historical-sha")

    return parser


def main(argv: list[str] | None = None) -> int:
    root = repo_root()
    parser = build_parser(root / "projects" / "forge")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-deps":
            return cmd_check_deps(args)
        if args.cmd == "affected":
            return cmd_affected(args, root)
        if args.cmd == "preflight":
            return cmd_preflight(args)
        if args.cmd == "merge-batch":
            return cmd_merge_batch(args, root)
        if args.cmd == "verify-evidence":
            return cmd_verify_evidence(args, root)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
