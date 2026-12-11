#!/usr/bin/env python3
"""DINNERBELL Persistent Read-Only Discovery Watcher (Sections 19 & 20).

Watches both Public Technology Sources (`public_repo`, `crates_io`, `github_release`)
and Private Research Sources (`WARTHOG`, `LAZARUS`, `LAZARUS II`, `TEMPER`, `LL`,
`LARE`, `EVO-X3`) strictly in read-only mode, persisting SHA-256 content cursors
and emitting newly detected candidates solely into a `UNVERIFIED_DISCOVERY`
quarantine queue (`docs/dinnerbell_queue.json`).

Python 3.11+ stdlib only. Zero hardcoded machine paths.

Usage:
  python -I scripts/dinnerbell.py scan [--offline] [--json]
  python -I scripts/dinnerbell.py status [--json]
  python -I scripts/dinnerbell.py sources [--json]
  python -I scripts/dinnerbell.py quarantine [--json]
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
from datetime import datetime, timezone
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

DEFAULT_SOURCES_REL = Path("docs") / "dinnerbell_sources.json"
DEFAULT_QUEUE_REL = Path("docs") / "dinnerbell_queue.json"
ENV_RESEARCH_SOURCES = "BROADSWORD_RESEARCH_SOURCES"

DEFAULT_SEALED_PATTERNS: tuple[str, ...] = (
    "RESEARCH_INDEX.md",
    "RESEARCH_INHERITANCE.md",
    "MECHANISM_INVENTORY.json",
    "broadsword_inheritance_*.json",
    "*_summary.json",
    "EVOLUTION_LEDGER.jsonl",
)

DEFAULT_EXCLUDED_DIRS: frozenset[str] = frozenset({
    ".git",
    ".venv",
    "__pycache__",
    "bucket",
    "models_external",
    "node_modules",
    "scratch",
    "target",
    "temp",
    "tmp",
    "worktrees",
})

PUBLIC_KINDS: frozenset[str] = frozenset({"public_repo", "crates_io", "github_release"})
PRIVATE_KINDS: frozenset[str] = frozenset({"git_research_repo", "external_archive"})

_FORBIDDEN_SPDX_RE = re.compile(r"[\s(),;/+|]+")
_PERMISSIVE_TOKENS: frozenset[str] = frozenset({
    "MIT",
    "APACHE-2.0",
    "BSD-2-CLAUSE",
    "BSD-3-CLAUSE",
    "ISC",
    "ZLIB",
    "CC0-1.0",
    "CC-BY-3.0",
    "CC-BY-4.0",
    "MPL-2.0",
    "0BSD",
    "BSL-1.0",
    "UNLICENSE",
    "LLVM-EXCEPTION",
    "ARTISTIC-2.0",
})


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def classify_license_status(license_expr: str | None) -> str:
    """Classify SPDX license expression for quarantine hygiene."""
    if not license_expr or not license_expr.strip():
        return "UNKNOWN_VERIFY"
    raw_tokens = [t for t in _FORBIDDEN_SPDX_RE.split(license_expr.strip()) if t]
    tokens = [t.upper() for t in raw_tokens if t.upper() not in {"AND", "OR", "WITH"}]
    if not tokens:
        return "UNKNOWN_VERIFY"

    has_lgpl = False
    all_permissive = True
    for tok in tokens:
        if tok.startswith("LGPL"):
            has_lgpl = True
            all_permissive = False
            continue
        if tok.startswith(("GPL", "AGPL", "SSPL")) or re.search(r"(?:^|-)NC(?:$|-)", tok):
            return "FORBIDDEN_GPL_OR_NC"
        if tok not in _PERMISSIVE_TOKENS:
            all_permissive = False

    if has_lgpl:
        return "CONDITIONAL_LGPL"
    if all_permissive:
        return "PERMISSIVE"
    return "UNKNOWN_VERIFY"


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".dinnerbell_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_sources_config(sources_path: Path) -> dict[str, Any]:
    with open(sources_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError(f"invalid dinnerbell sources config: {sources_path}")
    return data


def load_queue(queue_path: Path) -> dict[str, Any]:
    if not queue_path.is_file():
        return {
            "schema_version": "broadsword-dinnerbell-queue-v1",
            "policy": "Section 20 mandatory quarantine: UNVERIFIED_DISCOVERY only; never auto-adopt.",
            "updated_utc": None,
            "cursors": {},
            "discoveries": [],
        }
    with open(queue_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"invalid dinnerbell queue file: {queue_path}")
    data.setdefault("schema_version", "broadsword-dinnerbell-queue-v1")
    data.setdefault("policy", "Section 20 mandatory quarantine: UNVERIFIED_DISCOVERY only; never auto-adopt.")
    data.setdefault("updated_utc", None)
    data.setdefault("cursors", {})
    data.setdefault("discoveries", [])
    return data


def parse_env_overrides(
    raw_env: str | None = None,
    cli_overrides: list[str] | None = None,
) -> dict[str, str]:
    """Parse BROADSWORD_RESEARCH_SOURCES and CLI overrides into {source_id: endpoint}."""
    overrides: dict[str, str] = {}
    env_val = raw_env if raw_env is not None else os.environ.get(ENV_RESEARCH_SOURCES, "")
    env_val = env_val.strip()
    if env_val:
        if env_val.startswith("{"):
            parsed = json.loads(env_val)
            if not isinstance(parsed, dict):
                raise ValueError(f"{ENV_RESEARCH_SOURCES} JSON must be an object")
            for k, v in parsed.items():
                if isinstance(v, dict) and isinstance(v.get("endpoint"), str):
                    overrides[str(k)] = v["endpoint"]
                elif isinstance(v, str):
                    overrides[str(k)] = v
        elif env_val.lower().endswith(".json") and Path(env_val).expanduser().is_file():
            with open(Path(env_val).expanduser(), "r", encoding="utf-8") as handle:
                parsed = json.load(handle)
            if isinstance(parsed, dict):
                src_map = parsed.get("sources") if isinstance(parsed.get("sources"), dict) else parsed
                if isinstance(src_map, dict):
                    for k, v in src_map.items():
                        if isinstance(v, str):
                            overrides[str(k)] = v
                        elif isinstance(v, dict) and isinstance(v.get("endpoint"), str):
                            overrides[str(k)] = v["endpoint"]
        else:
            for item in env_val.split(";"):
                item = item.strip()
                if not item or "=" not in item:
                    continue
                k, v = item.split("=", 1)
                if k.strip() and v.strip():
                    overrides[k.strip()] = v.strip()

    for entry in cli_overrides or []:
        if "=" not in entry:
            raise ValueError(f"invalid --source-override '{entry}'; expected ID=PATH_OR_URL")
        k, v = entry.split("=", 1)
        overrides[k.strip()] = v.strip()
    return overrides


def _expand_candidate_path(raw: str, root: Path) -> Path:
    if raw.startswith("file://"):
        parsed = urlparse(raw)
        path_str = unquote(parsed.path)
        if os.name == "nt" and len(path_str) >= 3 and path_str[0] == "/" and path_str[2] == ":":
            path_str = path_str[1:]
        return Path(path_str)
    if raw.startswith("~/") or raw.startswith("~\\") or raw == "~":
        return Path(raw).expanduser()
    p = Path(raw)
    if p.is_absolute():
        return p
    return (root / p).resolve()


def resolve_private_endpoint(
    source: Mapping[str, Any],
    root: Path,
    overrides: Mapping[str, str],
) -> tuple[Path | None, str]:
    """Resolve a private research source directory strictly read-only."""
    src_id = str(source["id"])
    candidates: list[str] = []
    if src_id in overrides:
        candidates.append(overrides[src_id])
    elif isinstance(source.get("endpoint"), str) and source["endpoint"]:
        candidates.append(str(source["endpoint"]))
    for rel in source.get("default_paths", []):
        if isinstance(rel, str) and rel.strip():
            candidates.append(rel.strip())

    for raw in candidates:
        cand = _expand_candidate_path(raw, root)
        try:
            if cand.is_dir():
                return cand, raw
        except OSError:
            continue
    return None, candidates[0] if candidates else ""


def _git_readonly(repo_dir: Path, *git_args: str) -> subprocess.CompletedProcess[str] | None:
    """Execute strictly read-only git inspection without acquiring .git/index.lock."""
    if not (repo_dir / ".git").exists():
        return None
    env = dict(os.environ)
    env["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        return subprocess.run(
            ["git", "-C", str(repo_dir), "--no-optional-locks", *git_args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _sha256_file_readonly(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _matches_sealed_pattern(filename: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatch(filename, pat) for pat in patterns)


def collect_sealed_manifests(
    repo_dir: Path,
    patterns: tuple[str, ...],
    excluded_dirs: frozenset[str],
) -> list[tuple[str, Path, str]]:
    """Walk repo_dir read-only, pruning unsealed/scratch dirs before descending."""
    matched: list[tuple[str, Path, str]] = []
    for dirpath, dirnames, filenames in os.walk(repo_dir, topdown=True, followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames if d not in excluded_dirs and not d.startswith(".")
        )
        for fname in sorted(filenames):
            if not _matches_sealed_pattern(fname, patterns):
                continue
            fpath = Path(dirpath) / fname
            try:
                if not fpath.is_file():
                    continue
                digest = _sha256_file_readonly(fpath)
                rel = fpath.relative_to(repo_dir).as_posix()
                matched.append((rel, fpath, digest))
            except OSError:
                continue
    matched.sort(key=lambda item: item[0])
    return matched


def _extract_max_round(manifests: list[tuple[str, Path, str]]) -> int | None:
    max_round: int | None = None
    for rel, fpath, _ in manifests:
        if rel.endswith("_summary.json"):
            try:
                with open(fpath, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("campaign_rounds_completed", "max_round"):
                        val = data.get(key)
                        if isinstance(val, int):
                            max_round = val if max_round is None else max(max_round, val)
                    elv = data.get("evolution_ledger_validation")
                    if isinstance(elv, dict) and isinstance(elv.get("max_round"), int):
                        val = elv["max_round"]
                        max_round = val if max_round is None else max(max_round, val)
            except (OSError, json.JSONDecodeError):
                pass
        elif fpath.name == "EVOLUTION_LEDGER.jsonl":
            try:
                with open(fpath, "r", encoding="utf-8") as handle:
                    for line in handle:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(rec, dict) and isinstance(rec.get("round_num"), int):
                            r = rec["round_num"]
                            max_round = r if max_round is None else max(max_round, r)
            except OSError:
                pass
    return max_round


def _extract_private_discoveries(
    source: Mapping[str, Any],
    manifests: list[tuple[str, Path, str]],
    commit_or_tag: str,
    cursor_sha256: str,
    max_round: int | None,
    detected_utc: str,
) -> list[dict[str, Any]]:
    src_id = str(source["id"])
    manifest_refs = [rel for rel, _, _ in manifests]
    discoveries: list[dict[str, Any]] = []

    # 1. Prefer explicit broadsword_inheritance_*.json packages if present
    for rel, fpath, _ in manifests:
        if fnmatch.fnmatch(fpath.name, "broadsword_inheritance_*.json"):
            try:
                with open(fpath, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, json.JSONDecodeError):
                continue
            pkgs = data.get("packages") if isinstance(data, dict) else None
            if isinstance(pkgs, list):
                for pkg in pkgs:
                    if not isinstance(pkg, dict):
                        continue
                    pkg_id = str(pkg.get("package_id") or pkg.get("id") or "PKG").strip()
                    title = str(pkg.get("title") or pkg.get("name") or pkg_id).strip()
                    notes = str(pkg.get("implementation_notes") or pkg.get("summary") or title).strip()
                    targets = pkg.get("target_broadsword_crates") or []
                    risk = str(pkg.get("adoption_risk") or "UNVERIFIED").strip()
                    rounds = pkg.get("origin_rounds") or []
                    disc_id = f"DISC-{src_id}-{pkg_id}"
                    discoveries.append({
                        "discovery_id": disc_id,
                        "source_id": src_id,
                        "source_category": "private_research",
                        "status": "UNVERIFIED_DISCOVERY",
                        "detected_utc": detected_utc,
                        "source_commit_or_tag": commit_or_tag,
                        "content_sha256": cursor_sha256,
                        "name": f"{pkg_id}: {title}",
                        "capabilities": notes,
                        "license_status": "INTERNAL_RESEARCH_REVIEW_REQUIRED",
                        "estimated_dev_avoided": f"Estimate: pending Stage 6 Forge workload ablation (origin rounds {rounds}, reported risk {risk})",
                        "prerequisites": [
                            "Stage 6 Forge workload benchmark",
                            "Negative probe & regression check",
                            "ADR 0003 / 0005 license & 4-layer DAG check",
                        ],
                        "target_domains": [str(t) for t in targets] if isinstance(targets, list) else [],
                        "manifest_refs": [rel],
                    })

    # 2. Fallback to MECHANISM_INVENTORY.json if no inheritance package files were found
    if not discoveries:
        for rel, fpath, _ in manifests:
            if fpath.name == "MECHANISM_INVENTORY.json":
                try:
                    with open(fpath, "r", encoding="utf-8") as handle:
                        data = json.load(handle)
                except (OSError, json.JSONDecodeError):
                    continue
                mechs = data.get("surviving_mechanisms") if isinstance(data, dict) else None
                if isinstance(mechs, list):
                    for mech in mechs:
                        if not isinstance(mech, dict):
                            continue
                        mid = str(mech.get("mechanism_id") or mech.get("id") or "MECH").strip()
                        mname = str(mech.get("name") or mid).strip()
                        effect = str(mech.get("causal_effect") or mname).strip()
                        caveat = str(mech.get("stage_c_caveat") or "").strip()
                        cap = f"{effect} (Caveat: {caveat})" if caveat else effect
                        discoveries.append({
                            "discovery_id": f"DISC-{src_id}-{mid}",
                            "source_id": src_id,
                            "source_category": "private_research",
                            "status": "UNVERIFIED_DISCOVERY",
                            "detected_utc": detected_utc,
                            "source_commit_or_tag": commit_or_tag,
                            "content_sha256": cursor_sha256,
                            "name": f"{mid}: {mname}",
                            "capabilities": cap,
                            "license_status": "INTERNAL_RESEARCH_REVIEW_REQUIRED",
                            "estimated_dev_avoided": "Estimate: TBD pending Stage 6 Forge workload evaluation",
                            "prerequisites": [
                                "Stage 6 Forge workload benchmark",
                                "ADR 0003 / 0005 license & DAG verification",
                            ],
                            "target_domains": [],
                            "manifest_refs": [rel],
                        })

    # 3. Fallback checkpoint-level discovery if repo has sealed manifests/commits without package/mechanism JSON
    if not discoveries and (manifests or commit_or_tag != "unknown"):
        round_note = f", max_round={max_round}" if max_round is not None else ""
        discoveries.append({
            "discovery_id": f"DISC-{src_id}-{cursor_sha256[:12]}",
            "source_id": src_id,
            "source_category": "private_research",
            "status": "UNVERIFIED_DISCOVERY",
            "detected_utc": detected_utc,
            "source_commit_or_tag": commit_or_tag,
            "content_sha256": cursor_sha256,
            "name": f"{source.get('name', src_id)} Checkpoint ({commit_or_tag})",
            "capabilities": f"Sealed research checkpoint detected ({len(manifests)} manifest(s){round_note}).",
            "license_status": "INTERNAL_RESEARCH_REVIEW_REQUIRED",
            "estimated_dev_avoided": "Estimate: TBD pending Stage 6 Forge workload evaluation",
            "prerequisites": [
                "Manual review of sealed manifests",
                "Stage 6 Forge workload benchmark",
                "ADR 0003 / 0005 license & DAG verification",
            ],
            "target_domains": [],
            "manifest_refs": manifest_refs,
        })

    return discoveries


def scan_private_source(
    source: Mapping[str, Any],
    root: Path,
    overrides: Mapping[str, str],
    patterns: tuple[str, ...],
    excluded_dirs: frozenset[str],
    existing_cursor: Mapping[str, Any] | None,
) -> dict[str, Any]:
    src_id = str(source["id"])
    resolved_dir, display_hint = resolve_private_endpoint(source, root, overrides)
    now = utc_now_iso()
    if resolved_dir is None:
        return {
            "source_id": src_id,
            "category": "private_research",
            "kind": source.get("kind", "git_research_repo"),
            "status": "OFFLINE",
            "endpoint": display_hint or "unconfigured",
            "reason": "endpoint not mounted or unreachable",
            "cursor": existing_cursor,
            "new_discoveries": [],
        }

    head_full = ""
    head_short = ""
    tags: list[str] = []
    if source.get("watch_git", True) and (resolved_dir / ".git").exists():
        res_head = _git_readonly(resolved_dir, "rev-parse", "HEAD")
        if res_head is not None and res_head.returncode == 0:
            head_full = res_head.stdout.strip()
        res_short = _git_readonly(resolved_dir, "rev-parse", "--short", "HEAD")
        if res_short is not None and res_short.returncode == 0:
            head_short = res_short.stdout.strip()
        res_tags = _git_readonly(resolved_dir, "tag", "--list")
        if res_tags is not None and res_tags.returncode == 0:
            tags = sorted(line.strip() for line in res_tags.stdout.splitlines() if line.strip())

    manifests = collect_sealed_manifests(resolved_dir, patterns, excluded_dirs)
    max_round = _extract_max_round(manifests)

    h = hashlib.sha256()
    h.update(f"head:{head_full}\n".encode("utf-8"))
    for tag in tags:
        h.update(f"tag:{tag}\n".encode("utf-8"))
    for rel, _, digest in manifests:
        h.update(f"manifest:{rel}:{digest}\n".encode("utf-8"))
    cursor_sha256 = h.hexdigest()

    tag_summary = f" (tags: {', '.join(tags[-3:])})" if tags else ""
    commit_or_tag = f"{head_short or 'no-git'}{tag_summary}"

    new_cursor = {
        "cursor_sha256": cursor_sha256,
        "git_head": head_full or None,
        "git_head_short": head_short or None,
        "tags": tags,
        "max_round": max_round,
        "manifests_count": len(manifests),
        "manifest_hashes": {rel: digest for rel, _, digest in manifests},
        "last_checked_utc": now,
        "last_status": "REACHABLE",
    }

    if existing_cursor and existing_cursor.get("cursor_sha256") == cursor_sha256:
        new_cursor["last_status"] = "UNCHANGED"
        return {
            "source_id": src_id,
            "category": "private_research",
            "kind": source.get("kind", "git_research_repo"),
            "status": "UNCHANGED",
            "endpoint": display_hint,
            "commit_or_tag": commit_or_tag,
            "max_round": max_round,
            "manifests_count": len(manifests),
            "cursor": new_cursor,
            "new_discoveries": [],
        }

    discoveries = _extract_private_discoveries(
        source=source,
        manifests=manifests,
        commit_or_tag=commit_or_tag,
        cursor_sha256=cursor_sha256,
        max_round=max_round,
        detected_utc=now,
    )
    return {
        "source_id": src_id,
        "category": "private_research",
        "kind": source.get("kind", "git_research_repo"),
        "status": "DISCOVERED",
        "endpoint": display_hint,
        "commit_or_tag": commit_or_tag,
        "max_round": max_round,
        "manifests_count": len(manifests),
        "cursor": new_cursor,
        "new_discoveries": discoveries,
    }


def default_http_fetch(url: str, timeout_s: float) -> tuple[bytes, str]:
    """Fetch JSON/text payload from HTTP(S) or file:// endpoint read-only."""
    parsed = urlparse(url)
    if parsed.scheme == "file":
        local_path = _expand_candidate_path(url, Path("."))
        data = local_path.read_bytes()
        return data, hashlib.sha256(data).hexdigest()
    req = Request(
        url,
        headers={
            "User-Agent": "broadsword-dinnerbell/1.0",
            "Accept": "application/json",
        },
        method="GET",
    )
    with urlopen(req, timeout=timeout_s) as resp:
        data = resp.read()
        return data, hashlib.sha256(data).hexdigest()


def _parse_public_payload(
    source: Mapping[str, Any],
    raw_bytes: bytes,
    payload_sha256: str,
) -> dict[str, Any]:
    kind = str(source.get("kind", "public_repo"))
    expected_lic = str(source.get("expected_license") or "").strip()
    data = json.loads(raw_bytes.decode("utf-8"))

    version = ""
    license_expr = expected_lic
    artifact_sha256 = payload_sha256
    capabilities = str(source.get("notes") or source.get("name") or source["id"])
    release_cursor = ""

    if kind == "crates_io":
        crate_obj = data.get("crate") if isinstance(data, dict) else {}
        versions = data.get("versions") if isinstance(data, dict) else []
        top_ver = versions[0] if isinstance(versions, list) and versions else {}
        version = str(
            (crate_obj or {}).get("max_stable_version")
            or (crate_obj or {}).get("max_version")
            or (top_ver or {}).get("num")
            or ""
        )
        license_expr = str((top_ver or {}).get("license") or expected_lic)
        artifact_sha256 = str((top_ver or {}).get("checksum") or payload_sha256)
        desc = str((crate_obj or {}).get("description") or "").strip()
        if desc:
            capabilities = desc
        release_cursor = f"v{version}" if version else payload_sha256[:12]

    elif kind == "github_release":
        version = str(data.get("tag_name") or data.get("name") or "")
        lic_obj = data.get("license")
        if isinstance(lic_obj, dict) and lic_obj.get("spdx_id"):
            license_expr = str(lic_obj["spdx_id"])
        elif isinstance(data.get("spdx_license"), str):
            license_expr = str(data["spdx_license"])
        assets = data.get("assets") if isinstance(data.get("assets"), list) else []
        for asset in assets:
            if isinstance(asset, dict) and isinstance(asset.get("digest"), str):
                digest_val = asset["digest"]
                if digest_val.startswith("sha256:"):
                    artifact_sha256 = digest_val.split(":", 1)[1]
                    break
        if data.get("sha256"):
            artifact_sha256 = str(data["sha256"])
        body = str(data.get("name") or data.get("body") or "").strip()
        if body:
            capabilities = f"{capabilities} ({body[:180]})"
        release_cursor = version or str(data.get("target_commitish") or payload_sha256[:12])

    else:  # public_repo
        version = str(
            data.get("tag_name")
            or data.get("version")
            or data.get("default_branch")
            or ""
        )
        lic_obj = data.get("license")
        if isinstance(lic_obj, dict) and lic_obj.get("spdx_id"):
            license_expr = str(lic_obj["spdx_id"])
        elif isinstance(data.get("spdx_license"), str):
            license_expr = str(data["spdx_license"])
        if data.get("sha256"):
            artifact_sha256 = str(data["sha256"])
        desc = str(data.get("description") or "").strip()
        if desc:
            capabilities = desc
        pushed = str(data.get("pushed_at") or data.get("commit_sha") or "")
        release_cursor = f"{version}@{pushed}" if pushed else (version or payload_sha256[:12])

    return {
        "version": version or "unknown",
        "license": license_expr or "UNKNOWN",
        "artifact_sha256": artifact_sha256,
        "capabilities": capabilities,
        "release_cursor": release_cursor,
    }


def scan_public_source(
    source: Mapping[str, Any],
    root: Path,
    overrides: Mapping[str, str],
    offline: bool,
    timeout_s: float,
    existing_cursor: Mapping[str, Any] | None,
    fetcher: Callable[[str, float], tuple[bytes, str]] = default_http_fetch,
) -> dict[str, Any]:
    src_id = str(source["id"])
    endpoint = overrides.get(src_id) or str(source.get("endpoint") or "")
    now = utc_now_iso()

    if not endpoint:
        return {
            "source_id": src_id,
            "category": "public_technology",
            "kind": source.get("kind", "public_repo"),
            "status": "OFFLINE",
            "endpoint": "unconfigured",
            "reason": "no endpoint configured",
            "cursor": existing_cursor,
            "new_discoveries": [],
        }

    parsed_url = urlparse(endpoint)
    is_remote = parsed_url.scheme in ("http", "https")

    if offline and is_remote:
        return {
            "source_id": src_id,
            "category": "public_technology",
            "kind": source.get("kind", "public_repo"),
            "status": "OFFLINE",
            "endpoint": endpoint,
            "reason": "offline mode (--offline)",
            "cursor": existing_cursor,
            "new_discoveries": [],
        }

    # Support local JSON file or local git checkout override cleanly offline
    if not is_remote and parsed_url.scheme != "file":
        local_cand = _expand_candidate_path(endpoint, root)
        if not local_cand.exists():
            return {
                "source_id": src_id,
                "category": "public_technology",
                "kind": source.get("kind", "public_repo"),
                "status": "OFFLINE",
                "endpoint": endpoint,
                "reason": "local override path not found",
                "cursor": existing_cursor,
                "new_discoveries": [],
            }
        if local_cand.is_file():
            raw_bytes = local_cand.read_bytes()
            payload_sha = hashlib.sha256(raw_bytes).hexdigest()
            meta = _parse_public_payload(source, raw_bytes, payload_sha)
        else:
            # Local git mirror for public_repo
            res_head = _git_readonly(local_cand, "rev-parse", "--short", "HEAD")
            res_tags = _git_readonly(local_cand, "tag", "--list")
            head = res_head.stdout.strip() if res_head and res_head.returncode == 0 else "local"
            tags = [t.strip() for t in res_tags.stdout.splitlines() if t.strip()] if res_tags and res_tags.returncode == 0 else []
            payload_obj = {
                "version": tags[-1] if tags else head,
                "commit_sha": head,
                "spdx_license": source.get("expected_license", "UNKNOWN"),
                "description": source.get("notes", ""),
            }
            raw_bytes = json.dumps(payload_obj, sort_keys=True).encode("utf-8")
            payload_sha = hashlib.sha256(raw_bytes).hexdigest()
            meta = _parse_public_payload(source, raw_bytes, payload_sha)
    else:
        try:
            raw_bytes, payload_sha = fetcher(endpoint, timeout_s)
            meta = _parse_public_payload(source, raw_bytes, payload_sha)
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
            return {
                "source_id": src_id,
                "category": "public_technology",
                "kind": source.get("kind", "public_repo"),
                "status": "OFFLINE",
                "endpoint": endpoint,
                "reason": f"unreachable ({type(exc).__name__})",
                "cursor": existing_cursor,
                "new_discoveries": [],
            }

    cursor_input = f"{meta['release_cursor']}|{meta['license']}|{meta['artifact_sha256']}".encode("utf-8")
    cursor_sha256 = hashlib.sha256(cursor_input).hexdigest()
    lic_status = classify_license_status(meta["license"])

    new_cursor = {
        "cursor_sha256": cursor_sha256,
        "version": meta["version"],
        "license": meta["license"],
        "license_status": lic_status,
        "artifact_sha256": meta["artifact_sha256"],
        "release_cursor": meta["release_cursor"],
        "last_checked_utc": now,
        "last_status": "REACHABLE",
    }

    if existing_cursor and existing_cursor.get("cursor_sha256") == cursor_sha256:
        new_cursor["last_status"] = "UNCHANGED"
        return {
            "source_id": src_id,
            "category": "public_technology",
            "kind": source.get("kind", "public_repo"),
            "status": "UNCHANGED",
            "endpoint": endpoint,
            "version": meta["version"],
            "license": meta["license"],
            "license_status": lic_status,
            "cursor": new_cursor,
            "new_discoveries": [],
        }

    disc_id = f"DISC-{src_id}-{meta['version']}"
    discovery = {
        "discovery_id": disc_id,
        "source_id": src_id,
        "source_category": "public_technology",
        "status": "UNVERIFIED_DISCOVERY",
        "detected_utc": now,
        "source_commit_or_tag": meta["release_cursor"],
        "content_sha256": meta["artifact_sha256"],
        "cursor_sha256": cursor_sha256,
        "name": f"{source.get('name', src_id)} {meta['version']}",
        "version": meta["version"],
        "capabilities": meta["capabilities"],
        "license": meta["license"],
        "license_status": lic_status,
        "estimated_dev_avoided": "Estimate: TBD pending Stage 6 evaluation",
        "prerequisites": [
            f"SPDX license check ({meta['license']} -> {lic_status})",
            "SHA-256 artifact checksum verification",
            "ADR 0003 / 0005 offline vendoring or C-ABI wrap validation",
        ],
        "target_domains": list(source.get("target_domains") or []),
        "manifest_refs": [endpoint],
    }

    return {
        "source_id": src_id,
        "category": "public_technology",
        "kind": source.get("kind", "public_repo"),
        "status": "DISCOVERED",
        "endpoint": endpoint,
        "version": meta["version"],
        "license": meta["license"],
        "license_status": lic_status,
        "cursor": new_cursor,
        "new_discoveries": [discovery],
    }


def run_scan(
    *,
    root: Path,
    sources_path: Path,
    queue_path: Path,
    offline: bool = False,
    source_ids: list[str] | None = None,
    overrides: Mapping[str, str] | None = None,
    timeout_s: float = 10.0,
    fetcher: Callable[[str, float], tuple[bytes, str]] = default_http_fetch,
    write_queue: bool = True,
) -> dict[str, Any]:
    cfg = load_sources_config(sources_path)
    queue = load_queue(queue_path)
    eff_overrides = dict(overrides or {})
    patterns = tuple(cfg.get("sealed_manifest_patterns") or DEFAULT_SEALED_PATTERNS)
    excluded = frozenset(cfg.get("excluded_dirs") or DEFAULT_EXCLUDED_DIRS)

    selected_filter = set(source_ids) if source_ids else None
    cursors: dict[str, Any] = dict(queue.get("cursors") or {})
    discoveries: list[dict[str, Any]] = list(queue.get("discoveries") or {})
    seen_ids = {str(d.get("discovery_id")) for d in discoveries if isinstance(d, dict)}

    results: list[dict[str, Any]] = []
    added_count = 0

    for src in cfg["sources"]:
        if not isinstance(src, dict):
            continue
        sid = str(src.get("id", ""))
        if selected_filter is not None and sid not in selected_filter:
            continue
        category = str(src.get("category") or "")
        existing_cursor = cursors.get(sid)

        if category == "public_technology" or src.get("kind") in PUBLIC_KINDS:
            res = scan_public_source(
                source=src,
                root=root,
                overrides=eff_overrides,
                offline=offline,
                timeout_s=timeout_s,
                existing_cursor=existing_cursor,
                fetcher=fetcher,
            )
        else:
            res = scan_private_source(
                source=src,
                root=root,
                overrides=eff_overrides,
                patterns=patterns,
                excluded_dirs=excluded,
                existing_cursor=existing_cursor,
            )

        if res.get("cursor") is not None:
            cursors[sid] = res["cursor"]

        for disc in res.get("new_discoveries", []):
            did = str(disc["discovery_id"])
            if did not in seen_ids:
                discoveries.append(disc)
                seen_ids.add(did)
                added_count += 1

        results.append({k: v for k, v in res.items() if k != "cursor"})

    now = utc_now_iso()
    queue["updated_utc"] = now
    queue["cursors"] = cursors
    queue["discoveries"] = discoveries
    if write_queue:
        _atomic_write_json(queue_path, queue)

    summary = {
        "schema_version": "broadsword-dinnerbell-scan-v1",
        "scanned_utc": now,
        "offline": offline,
        "sources_scanned": len(results),
        "discovered": sum(1 for r in results if r["status"] == "DISCOVERED"),
        "unchanged": sum(1 for r in results if r["status"] == "UNCHANGED"),
        "offline_skipped": sum(1 for r in results if r["status"] == "OFFLINE"),
        "new_quarantine_entries": added_count,
        "total_quarantine_entries": len(discoveries),
        "queue_path": str(queue_path),
        "results": results,
    }
    return summary


def build_status_report(
    *,
    root: Path,
    sources_path: Path,
    queue_path: Path,
    overrides: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    cfg = load_sources_config(sources_path)
    queue = load_queue(queue_path)
    eff_overrides = dict(overrides or {})
    cursors = queue.get("cursors") or {}
    discoveries = queue.get("discoveries") or []

    status_counts: dict[str, int] = {}
    for d in discoveries:
        st = str(d.get("status") or "UNKNOWN")
        status_counts[st] = status_counts.get(st, 0) + 1

    sources_summary: list[dict[str, Any]] = []
    for src in cfg["sources"]:
        sid = str(src.get("id", ""))
        cat = str(src.get("category", ""))
        if cat == "private_research" or src.get("kind") in PRIVATE_KINDS:
            resolved, hint = resolve_private_endpoint(src, root, eff_overrides)
            reach = "REACHABLE" if resolved is not None else "OFFLINE"
        else:
            endpoint = eff_overrides.get(sid) or str(src.get("endpoint") or "")
            hint = endpoint
            reach = "CONFIGURED_NETWORK" if endpoint.startswith(("http://", "https://")) else "LOCAL"
        cur = cursors.get(sid) or {}
        sources_summary.append({
            "id": sid,
            "category": cat,
            "kind": src.get("kind"),
            "reachability": reach,
            "endpoint": hint,
            "cursor_sha256": cur.get("cursor_sha256"),
            "last_checked_utc": cur.get("last_checked_utc"),
            "last_status": cur.get("last_status"),
        })

    return {
        "schema_version": "broadsword-dinnerbell-status-v1",
        "updated_utc": queue.get("updated_utc"),
        "sources_count": len(sources_summary),
        "quarantine_total": len(discoveries),
        "quarantine_by_status": status_counts,
        "sources": sources_summary,
    }


def _cmd_scan(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    sources_path = args.sources if args.sources.is_absolute() else (root / args.sources)
    queue_path = args.queue if args.queue.is_absolute() else (root / args.queue)
    overrides = parse_env_overrides(cli_overrides=args.source_override)
    summary = run_scan(
        root=root,
        sources_path=sources_path,
        queue_path=queue_path,
        offline=args.offline,
        source_ids=args.source or None,
        overrides=overrides,
        timeout_s=args.timeout,
        write_queue=not getattr(args, "dry_run", False),
    )
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"DINNERBELL scan ({'offline' if args.offline else 'online'}): "
            f"{summary['sources_scanned']} sources | "
            f"discovered={summary['discovered']} unchanged={summary['unchanged']} "
            f"offline={summary['offline_skipped']} | "
            f"new_quarantine={summary['new_quarantine_entries']} total_quarantine={summary['total_quarantine_entries']}"
        )
        for r in summary["results"]:
            extra = r.get("commit_or_tag") or r.get("version") or r.get("reason") or ""
            print(f"  - [{r['status']}] {r['source_id']} ({r['kind']}): {extra}")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    sources_path = args.sources if args.sources.is_absolute() else (root / args.sources)
    queue_path = args.queue if args.queue.is_absolute() else (root / args.queue)
    overrides = parse_env_overrides(cli_overrides=args.source_override)
    report = build_status_report(
        root=root,
        sources_path=sources_path,
        queue_path=queue_path,
        overrides=overrides,
    )
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"DINNERBELL status: {report['sources_count']} sources, "
            f"{report['quarantine_total']} quarantined ({report['quarantine_by_status']}), "
            f"last_scan={report['updated_utc']}"
        )
        for s in report["sources"]:
            cur = (s["cursor_sha256"] or "-")[:12]
            print(f"  - {s['id']} [{s['category']}/{s['kind']}] reach={s['reachability']} cursor={cur}")
    return 0


def _cmd_sources(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    sources_path = args.sources if args.sources.is_absolute() else (root / args.sources)
    overrides = parse_env_overrides(cli_overrides=args.source_override)
    cfg = load_sources_config(sources_path)
    out: list[dict[str, Any]] = []
    for src in cfg["sources"]:
        sid = str(src.get("id", ""))
        cat = str(src.get("category", ""))
        if cat == "private_research" or src.get("kind") in PRIVATE_KINDS:
            resolved, hint = resolve_private_endpoint(src, root, overrides)
            reach = "REACHABLE" if resolved is not None else "OFFLINE"
        else:
            hint = overrides.get(sid) or str(src.get("endpoint") or "")
            reach = "NETWORK" if hint.startswith(("http://", "https://")) else "LOCAL"
        out.append({
            "id": sid,
            "name": src.get("name"),
            "category": cat,
            "kind": src.get("kind"),
            "reachability": reach,
            "endpoint": hint,
        })
    if args.json:
        print(json.dumps({"sources": out}, indent=2))
    else:
        for item in out:
            print(f"{item['id']} | {item['category']} | {item['kind']} | {item['reachability']} | {item['endpoint']}")
    return 0


def _cmd_quarantine(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    queue_path = args.queue if args.queue.is_absolute() else (root / args.queue)
    queue = load_queue(queue_path)
    items = list(queue.get("discoveries") or [])
    if args.status:
        items = [d for d in items if d.get("status") == args.status]
    if args.json:
        print(json.dumps({"count": len(items), "discoveries": items}, indent=2))
    else:
        print(f"Quarantine entries ({len(items)}):")
        for d in items:
            print(
                f"  - {d.get('discovery_id')} [{d.get('status')}] "
                f"src={d.get('source_id')} ref={d.get('source_commit_or_tag')} "
                f"lic={d.get('license_status')} :: {d.get('name')}"
            )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="dinnerbell.py",
        description="DINNERBELL persistent read-only discovery watcher (Sections 19-20)",
    )
    sub = p.add_subparsers(dest="command", required=True)

    def add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--root", type=Path, default=repo_root(), help="Broadsword repo root")
        sp.add_argument("--sources", type=Path, default=DEFAULT_SOURCES_REL, help="Sources JSON path")
        sp.add_argument("--queue", type=Path, default=DEFAULT_QUEUE_REL, help="Quarantine queue JSON path")
        sp.add_argument("--source-override", action="append", default=[], help="Override endpoint ID=PATH_OR_URL")
        sp.add_argument("--json", action="store_true", help="Emit structured JSON output")

    p_scan = sub.add_parser("scan", help="Read-only scan of configured sources")
    add_common(p_scan)
    p_scan.add_argument("--offline", action="store_true", help="Skip network endpoints cleanly as OFFLINE")
    p_scan.add_argument("--dry-run", "--no-write", dest="dry_run", action="store_true", help="Evaluate scan without writing queue state")
    p_scan.add_argument("--source", action="append", default=[], help="Scan specific source ID(s)")
    p_scan.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout in seconds")
    p_scan.set_defaults(func=_cmd_scan)

    p_status = sub.add_parser("status", help="Show cursor and quarantine summary")
    add_common(p_status)
    p_status.set_defaults(func=_cmd_status)

    p_sources = sub.add_parser("sources", help="List configured discovery sources")
    add_common(p_sources)
    p_sources.set_defaults(func=_cmd_sources)

    p_quar = sub.add_parser("quarantine", help="Inspect quarantined UNVERIFIED_DISCOVERY entries")
    add_common(p_quar)
    p_quar.add_argument("--status", default=None, help="Filter by discovery status")
    p_quar.set_defaults(func=_cmd_quarantine)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
