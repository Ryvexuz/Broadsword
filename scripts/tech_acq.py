#!/usr/bin/env python3
"""Deterministic External Technology Acquisition Pipeline (Sections 23, 24, 29, 45-47).

Automates registry schema validation (16 Section 45 fields + SPDX Zero-GPL gate),
Stage 5 -> Section 45 lossless normalization, searchable Markdown regeneration,
fragment merging with ID deduplication, and LARE evidence / Section 29 scorecard
export separating measured counts from engineering estimates.

Python 3.11+ stdlib only. Zero hardcoded machine paths.

Usage:
  python -I scripts/tech_acq.py validate [--registry docs/tech_acquisition_registry.json]
  python -I scripts/tech_acq.py migrate [--registry docs/tech_acquisition_registry.json]
  python -I scripts/tech_acq.py render-md [--registry ...] [--markdown ...]
  python -I scripts/tech_acq.py merge-fragments [--inputs scratch/s6_discovery_*.json ...]
  python -I scripts/tech_acq.py export-lare [--output FILE]
  python -I scripts/tech_acq.py scorecard [--json]
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
from datetime import datetime, timezone
import glob
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Iterable, Mapping

DEFAULT_REGISTRY_REL = Path("docs") / "tech_acquisition_registry.json"
DEFAULT_MARKDOWN_REL = Path("docs") / "TECH_ACQUISITION_REGISTRY.md"
DEFAULT_QUEUE_REL = Path("docs") / "dinnerbell_queue.json"
DEFAULT_FRAGMENT_GLOB = "scratch/s6_discovery_*.json"

SECTION_45_FIELDS: tuple[str, ...] = (
    "id",
    "name",
    "source",
    "version",
    "license",
    "capabilities",
    "domains",
    "alternatives",
    "qualification_status",
    "decision",
    "evidence_refs",
    "integration_requirements",
    "known_limitations",
    "maintenance_considerations",
    "dev_avoidance_estimate",
    "future_opportunities",
)

ACTIVE_DECISIONS: frozenset[str] = frozenset({
    "ADOPT",
    "ADAPT",
    "EXTRACT",
    "OPTIONAL_BACKEND",
    "CONSOLIDATE",
    "REPLACE",
})

VALID_DECISIONS: frozenset[str] = ACTIVE_DECISIONS | frozenset({
    "REJECT",
    "DEFER",
    "EVALUATE",
    "UNVERIFIED_DISCOVERY",
})

STRATEGY_TO_DECISION: dict[str, str] = {
    "integrate": "ADOPT",
    "wrap c-abi": "ADOPT",
    "adapt algorithm": "ADAPT",
    "external isolated cli": "OPTIONAL_BACKEND",
    "extract": "EXTRACT",
    "optional_backend": "OPTIONAL_BACKEND",
    "consolidate": "CONSOLIDATE",
    "replace": "REPLACE",
    "reject": "REJECT",
    "defer": "DEFER",
    "evaluate": "EVALUATE",
}

_TOKEN_SPLIT_RE = re.compile(r"[\s(),;/+|]+")
_VERSION_PAREN_RE = re.compile(r"\(([^()]+)\)")
_MONTHS_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:[-–—]|to)\s*(\d+(?:\.\d+)?)\s*(?:eng(?:ineering)?[- ]*months?)", re.IGNORECASE)
_MONTHS_SINGLE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:eng(?:ineering)?[- ]*months?)", re.IGNORECASE)

BEGIN_MARKER = "<!-- BEGIN TECH_ACQ_REGISTRY -->"
END_MARKER = "<!-- END TECH_ACQ_REGISTRY -->"


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tech_acq_", suffix=".tmp", dir=str(path.parent))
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


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    _atomic_write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def load_registry(path: Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not isinstance(data.get("candidates"), list):
        raise ValueError(f"invalid tech acquisition registry JSON: {path}")
    return data


def _is_nonempty(val: Any) -> bool:
    if val is None:
        return False
    if isinstance(val, str):
        return bool(val.strip())
    if isinstance(val, (list, tuple, dict, set)):
        return len(val) > 0
    return True


def find_forbidden_license_tokens(license_expr: str) -> list[str]:
    """Return forbidden SPDX tokens (GPL, AGPL, SSPL, -NC). Allows LGPL."""
    tokens = [t for t in _TOKEN_SPLIT_RE.split(license_expr.strip()) if t]
    bad: list[str] = []
    for raw in tokens:
        up = raw.upper()
        if up in {"AND", "OR", "WITH"}:
            continue
        if up.startswith("LGPL"):
            continue
        if up.startswith(("GPL", "AGPL", "SSPL")) or re.search(r"(?:^|-)NC(?:$|-)", up):
            bad.append(raw)
    return bad


def classify_license_bucket(license_expr: str) -> str:
    if find_forbidden_license_tokens(license_expr):
        return "forbidden_gpl_agpl_sspl_nc"
    tokens = [t.upper() for t in _TOKEN_SPLIT_RE.split(license_expr.strip()) if t and t.upper() not in {"AND", "OR", "WITH"}]
    if any(t.startswith("LGPL") for t in tokens):
        return "conditional_lgpl"
    if any(t.startswith("MPL") for t in tokens):
        return "conditional_mpl"
    if tokens:
        return "permissive"
    return "unknown"


def _extract_clean_spdx(raw_license: str) -> str:
    """Extract clean SPDX expression from Stage 5 prose license_and_obligations."""
    text = raw_license.strip()
    # Strip parenthetical notes/warnings (e.g. "(Note: build WITHOUT GPL ...)", "(WARNING: ...)")
    text = re.sub(r"\((?:Note|WARNING|Do NOT)[^)]*\)", "", text, flags=re.IGNORECASE)
    # Strip trailing warning clauses outside parens
    text = re.sub(r"\bWARNING\s*:[^.;]*", "", text, flags=re.IGNORECASE)
    text = text.replace("zero GPL", "")

    # Ordered multi-word / compound SPDX patterns first
    if "Apache-2.0 WITH LLVM-exception" in text:
        return "Apache-2.0 WITH LLVM-exception"

    found: list[str] = []
    # Check multi-component patterns cleanly
    clause_patterns = (
        r"LGPL-3\.0\s+OR\s+Artistic-2\.0",
        r"MIT\s+OR\s+Apache-2\.0",
        r"Apache-2\.0\s+OR\s+MIT",
        r"BSD-3-Clause/MIT",
        r"LGPL-2\.1-or-later",
        r"LGPL-2\.1-only",
        r"LGPL-3\.0-or-later",
        r"LGPL-3\.0-only",
        r"LGPL-2\.1",
        r"LGPL-3\.0",
        r"AGPL-3\.0(?:-only|-or-later)?",
        r"SSPL-1\.0",
        r"GPL-3\.0(?:-only|-or-later)?",
        r"GPL-2\.0(?:-only|-or-later)?",
        r"CC-BY-NC-[A-Za-z0-9.-]+",
        r"CC0-1\.0",
        r"CC-BY-[34]\.0",
        r"BSD-3-Clause",
        r"BSD-2-Clause",
        r"Apache-2\.0",
        r"MPL-2\.0",
        r"Artistic-2\.0",
        r"\bISC\b",
        r"\bZlib\b",
        r"\bMIT\b",
    )
    # Walk text left-to-right scanning segments separated by ';' to keep natural order
    for seg in text.split(";"):
        seg_s = seg.strip()
        if not seg_s:
            continue
        # Match earliest non-overlapping tokens in segment
        seg_matches: list[tuple[int, str]] = []
        occupied: list[tuple[int, int]] = []
        for pat in clause_patterns:
            for m in re.finditer(pat, seg_s):
                s, e = m.span()
                if any(not (e <= os_ or s >= oe_) for os_, oe_ in occupied):
                    continue
                val = m.group(0).strip()
                if val == "BSD-3-Clause/MIT":
                    val = "(BSD-3-Clause OR MIT)"
                elif " OR " in val and len(text.split(";")) > 1:
                    val = f"({val})"
                seg_matches.append((s, val))
                occupied.append((s, e))
        seg_matches.sort(key=lambda x: x[0])
        for _, val in seg_matches:
            if val not in found:
                found.append(val)

    if not found:
        return raw_license.split(";")[0].strip() or "UNKNOWN"
    if len(found) == 1:
        single = found[0]
        if single.startswith("(") and single.endswith(")"):
            return single[1:-1]
        return single
    return " AND ".join(found)


def _split_source_and_version(raw: str) -> tuple[str, str]:
    text = raw.strip()
    if not text:
        return "unknown", "unknown"

    # Extract version-like tokens inside parentheses
    versions: list[str] = []
    non_version_parens = {"Zlib", "MIT OR Apache-2.0", "bevy_ecs"}

    def _collect(m: re.Match[str]) -> str:
        inner = m.group(1).strip()
        if inner not in non_version_parens:
            versions.append(inner)
            return ""
        if inner in {"Zlib", "MIT OR Apache-2.0"}:
            return ""
        return m.group(0)

    cleaned_src = _VERSION_PAREN_RE.sub(_collect, text)
    cleaned_src = re.sub(r"\[Note:[^\]]*\]", "", cleaned_src).strip()
    cleaned_src = re.sub(r"\s{2,}", " ", cleaned_src)
    cleaned_src = cleaned_src.strip(" /|")

    if not versions:
        # Check for trailing rolling/latest hints
        version = "rolling / latest"
    elif len(versions) == 1:
        version = versions[0]
    else:
        version = " / ".join(versions)
    return cleaned_src or text, version


def normalize_entry(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a Stage 5 or discovery entry to the 16 Section 45 fields without losing prior data."""
    out: dict[str, Any] = dict(raw)

    # 1. id & 2. name
    cid = str(out.get("id") or out.get("discovery_id") or "").strip()
    if not cid:
        raise ValueError("candidate entry missing 'id'")
    out["id"] = cid
    out["name"] = str(out.get("name") or cid).strip()

    # 3. source & 4. version
    if not _is_nonempty(out.get("source")) or not _is_nonempty(out.get("version")):
        src_raw = str(out.get("source_and_version") or out.get("source") or "").strip()
        parsed_src, parsed_ver = _split_source_and_version(src_raw)
        if not _is_nonempty(out.get("source")):
            out["source"] = parsed_src
        if not _is_nonempty(out.get("version")):
            out["version"] = parsed_ver

    # 5. license
    if not _is_nonempty(out.get("license")):
        lic_raw = str(out.get("license_and_obligations") or out.get("license_status") or "").strip()
        out["license"] = _extract_clean_spdx(lic_raw) if lic_raw else "UNKNOWN"

    # 6. capabilities
    if not _is_nonempty(out.get("capabilities")):
        out["capabilities"] = str(out.get("summary") or out.get("name") or cid).strip()

    # 7. domains
    if not _is_nonempty(out.get("domains")):
        doms: list[str] = []
        if _is_nonempty(out.get("domain")):
            doms.append(str(out["domain"]).strip())
        for crate in out.get("target_broadsword_crates") or out.get("target_domains") or []:
            c_str = str(crate).strip()
            if c_str and c_str not in doms:
                doms.append(c_str)
        out["domains"] = doms or ["general"]

    # 10. decision (resolve before alternatives/qualification_status so they can reference it)
    if not _is_nonempty(out.get("decision")):
        strat = str(out.get("recommended_adoption_strategy") or out.get("status") or "").strip()
        mapped = STRATEGY_TO_DECISION.get(strat.lower())
        if mapped:
            out["decision"] = mapped
        elif strat.upper() in VALID_DECISIONS:
            out["decision"] = strat.upper()
        else:
            out["decision"] = "UNVERIFIED_DISCOVERY"
    else:
        out["decision"] = str(out["decision"]).strip().upper()

    # 8. alternatives
    if not _is_nonempty(out.get("alternatives")):
        alts: list[str] = []
        perf = str(out.get("performance_evidence") or "")
        if "OpenFOAM" in perf or out["id"] == "TA-PHYS-07":
            alts.append("MFEM (TA-PHYS-03); OpenFOAM (rejected GPL-3.0)")
        elif out["id"] == "TA-PHYS-08":
            alts.append("SU2 (TA-PHYS-07, LGPL-2.1 CLI); MFEM (TA-PHYS-03, BSD-3-Clause)")
        elif out["id"] == "TA-ENG-06":
            alts.append("Ngspice / Yosys / Verilator (TA-ENG-05 isolated CLIs)")
        elif out["id"] == "TA-FOUND-02":
            alts.append("Packed SoA CSR + epoch revision tags (adopted in platform/nodegraph)")
        elif out["id"] == "TA-GFX-07":
            alts.append("Existing platform/vector2d CPU/wgpu path")
        else:
            alts.append(f"In-house Broadsword std/Rust implementation ({', '.join(out['domains'][:2])})")
        out["alternatives"] = alts

    # 9. qualification_status
    if not _is_nonempty(out.get("qualification_status")):
        s5 = str(out.get("stage5_verification_status") or out.get("status") or "").strip()
        if out["decision"] == "REJECT":
            out["qualification_status"] = "REJECTED_POLICY_INCOMPATIBLE"
        elif "Verified remotely" in s5:
            out["qualification_status"] = "STAGE5_VERIFIED_PENDING_WORKLOAD_BENCH"
        elif s5:
            out["qualification_status"] = s5
        else:
            out["qualification_status"] = "UNVERIFIED_DISCOVERY"

    # 11. evidence_refs
    if not _is_nonempty(out.get("evidence_refs")):
        refs: list[str] = []
        for k in ("performance_evidence", "stage5_verification_status", "source_commit_or_tag"):
            val = str(out.get(k) or "").strip()
            if val:
                refs.append(val)
        for mref in out.get("manifest_refs") or []:
            if str(mref).strip():
                refs.append(str(mref).strip())
        out["evidence_refs"] = refs or ["Pending Stage 6 empirical benchmark"]

    # 12. integration_requirements
    if not _is_nonempty(out.get("integration_requirements")):
        reqs: dict[str, Any] = {}
        for src_k, dst_k in (
            ("architecture", "architecture"),
            ("dependencies", "dependencies"),
            ("integration_complexity", "complexity"),
            ("storage_requirements", "storage"),
            ("license_and_obligations", "license_obligations"),
        ):
            if _is_nonempty(out.get(src_k)):
                reqs[dst_k] = out[src_k]
        if not reqs and _is_nonempty(out.get("prerequisites")):
            reqs["prerequisites"] = out["prerequisites"]
        out["integration_requirements"] = reqs or {"prerequisites": ["ADR 0003 / 0005 review"]}

    # 13. known_limitations
    if not _is_nonempty(out.get("known_limitations")):
        lims: list[str] = []
        if _is_nonempty(out.get("security")):
            lims.append(str(out["security"]).strip())
        s5 = str(out.get("stage5_verification_status") or "").strip()
        if s5:
            lims.append(s5)
        out["known_limitations"] = lims or ["Not yet benchmarked against Broadsword Forge workloads"]

    # 14. maintenance_considerations
    if not _is_nonempty(out.get("maintenance_considerations")):
        maint = str(out.get("maturity_maintenance") or "").strip()
        out["maintenance_considerations"] = maint or "Monitor upstream releases and lockfile/checksum pins via DINNERBELL."

    # 15. dev_avoidance_estimate
    if not _is_nonempty(out.get("dev_avoidance_estimate")):
        est = str(out.get("estimated_effort_avoided") or out.get("estimated_dev_avoided") or "").strip()
        if not est:
            est = "Estimate: TBD pending Stage 6 workload assessment"
        elif not est.lower().startswith("estimate"):
            est = f"Estimate: {est}"
        out["dev_avoidance_estimate"] = est

    # 16. future_opportunities
    if not _is_nonempty(out.get("future_opportunities")):
        if out["decision"] == "REJECT":
            out["future_opportunities"] = "None (forbidden license; keep as negative control only)."
        else:
            targets = out.get("target_broadsword_crates") or out.get("target_domains") or out["domains"]
            out["future_opportunities"] = (
                f"Stage 6 Forge workload evaluation & candidate integration for {', '.join(str(t) for t in targets)}."
            )

    return out


def validate_registry(data: Mapping[str, Any]) -> tuple[bool, list[str]]:
    """Validate all candidates against Section 45 (16 fields) and Zero-GPL policy."""
    errors: list[str] = []
    candidates = data.get("candidates")
    if not isinstance(candidates, list):
        return False, ["registry missing 'candidates' list"]

    seen_ids: set[str] = set()
    for idx, entry in enumerate(candidates):
        if not isinstance(entry, dict):
            errors.append(f"candidate[{idx}] is not a JSON object")
            continue
        cid = str(entry.get("id") or f"index-{idx}")
        if cid in seen_ids:
            errors.append(f"{cid}: duplicate candidate id")
        seen_ids.add(cid)

        missing = [f for f in SECTION_45_FIELDS if not _is_nonempty(entry.get(f))]
        if missing:
            errors.append(f"{cid}: missing or empty Section 45 field(s): {', '.join(missing)}")

        decision = str(entry.get("decision") or "").strip().upper()
        if decision and decision not in VALID_DECISIONS:
            errors.append(f"{cid}: invalid decision {decision!r}")

        lic = str(entry.get("license") or "")
        if decision in ACTIVE_DECISIONS:
            bad_tokens = find_forbidden_license_tokens(lic)
            if bad_tokens:
                errors.append(
                    f"{cid}: Zero-GPL violation! Active decision {decision} uses forbidden license token(s) {bad_tokens} in {lic!r}"
                )

    return len(errors) == 0, errors


def _format_cell(val: Any, max_len: int = 160) -> str:
    if isinstance(val, list):
        text = "; ".join(str(x) for x in val)
    elif isinstance(val, dict):
        text = "; ".join(f"{k}: {v}" for k, v in val.items())
    else:
        text = str(val)
    text = text.replace("\n", " ").replace("|", "\\|").strip()
    if len(text) > max_len:
        text = text[: max_len - 3].rstrip() + "..."
    return text


def render_registry_markdown(data: Mapping[str, Any], existing_md: str | None = None) -> str:
    """Render searchable Section 3 tables in TECH_ACQUISITION_REGISTRY.md preserving headers."""
    candidates = [normalize_entry(c) for c in data.get("candidates", [])]
    total = len(candidates)
    active = sum(1 for c in candidates if c["decision"] in ACTIVE_DECISIONS)
    rejected = sum(1 for c in candidates if c["decision"] == "REJECT")
    ok, _ = validate_registry({"candidates": candidates})

    lines: list[str] = [
        BEGIN_MARKER,
        "## 3. Domain-by-Domain Technology Acquisition Registry (16 Section 45 Fields)",
        "",
        f"> **Registry Snapshot:** `{total}` candidates (`{active}` active evaluation/adoption paths, `{rejected}` rejected negative controls; **Zero-GPL Gate:** `{'PASS' if ok else 'FAIL'}`). Generated deterministically by `scripts/tech_acq.py render-md`.",
        "",
        "### Searchable Master Index",
        "",
        "| ID | Name | Primary Domain | Version | License | Decision | Qualification Status | Dev Avoidance (Estimate) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in candidates:
        primary_dom = c["domains"][0] if isinstance(c["domains"], list) and c["domains"] else _format_cell(c["domains"], 48)
        lines.append(
            f"| `{_format_cell(c['id'], 32)}` "
            f"| {_format_cell(c['name'], 48)} "
            f"| {_format_cell(primary_dom, 48)} "
            f"| `{_format_cell(c['version'], 36)}` "
            f"| `{_format_cell(c['license'], 44)}` "
            f"| **{c['decision']}** "
            f"| {_format_cell(c['qualification_status'], 48)} "
            f"| {_format_cell(c['dev_avoidance_estimate'], 64)} |"
        )

    # Group by primary domain preserving order of first appearance
    grouped: dict[str, list[dict[str, Any]]] = {}
    for c in candidates:
        dom = str(c["domains"][0]) if isinstance(c["domains"], list) and c["domains"] else "General"
        grouped.setdefault(dom, []).append(c)

    for dom, items in grouped.items():
        lines.extend(["", f"### {dom}", ""])
        # Render 16-field transposed tables in chunks of up to 5 items per table for readability
        for start in range(0, len(items), 5):
            chunk = items[start : start + 5]
            header = "| Section 45 Field | " + " | ".join(f"`{it['id']}`: {it['name']}" for it in chunk) + " |"
            sep = "|---|" + "|".join("---" for _ in chunk) + "|"
            lines.append(header)
            lines.append(sep)
            for field_name in SECTION_45_FIELDS:
                if field_name in ("id", "name"):
                    continue
                row_vals = [_format_cell(it.get(field_name, ""), 180) for it in chunk]
                lines.append(f"| **{field_name}** | " + " | ".join(row_vals) + " |")
            lines.append("")

    lines.append(END_MARKER)
    generated_block = "\n".join(lines)

    if not existing_md:
        return (
            "# Stage 5 External Technology Acquisition Registry & Open Character Asset Selection\n\n"
            + generated_block
            + "\n"
        )

    if BEGIN_MARKER in existing_md and END_MARKER in existing_md:
        pre, rest = existing_md.split(BEGIN_MARKER, 1)
        _, post = rest.split(END_MARKER, 1)
        return pre.rstrip() + "\n\n" + generated_block + "\n\n" + post.lstrip()

    # First-time replacement between `## 3. ` and `## 4. ` while keeping all narrative policy headers
    m3 = re.search(r"^## 3\.\s+.*$", existing_md, flags=re.MULTILINE)
    if m3:
        pre = existing_md[: m3.start()].rstrip()
        m4 = re.search(r"^## 4\.\s+.*$", existing_md[m3.end() :], flags=re.MULTILINE)
        if m4:
            post = existing_md[m3.end() + m4.start() :].lstrip()
            return pre + "\n\n" + generated_block + "\n\n" + post
        return pre + "\n\n" + generated_block + "\n"

    return existing_md.rstrip() + "\n\n" + generated_block + "\n"


def _load_fragment_entries(path: Path) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for key in ("candidates", "discoveries", "entries", "packages"):
            if isinstance(data.get(key), list):
                return [x for x in data[key] if isinstance(x, dict)]
        if "id" in data or "discovery_id" in data:
            return [data]
    raise ValueError(f"unrecognized fragment structure in {path}")


def merge_fragments(
    registry: Mapping[str, Any],
    fragment_paths: Iterable[Path],
    *,
    on_conflict: str = "skip",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Deterministically merge fragment entries into registry, deduplicating by id."""
    out = dict(registry)
    existing_list = [normalize_entry(c) for c in registry.get("candidates", [])]
    by_id: dict[str, int] = {c["id"]: i for i, c in enumerate(existing_list)}

    added: list[str] = []
    updated: list[str] = []
    skipped: list[str] = []
    files_read: list[str] = []

    for fpath in sorted(fragment_paths, key=lambda p: str(p)):
        files_read.append(str(fpath))
        for raw_entry in _load_fragment_entries(fpath):
            norm = normalize_entry(raw_entry)
            cid = norm["id"]
            if cid in by_id:
                if on_conflict == "update":
                    existing_list[by_id[cid]] = norm
                    updated.append(cid)
                else:
                    skipped.append(cid)
            else:
                by_id[cid] = len(existing_list)
                existing_list.append(norm)
                added.append(cid)

    out["candidates"] = existing_list
    out["schema_version"] = "broadsword-tech-acquisition-registry-v2"
    ok, errs = validate_registry(out)
    if not ok:
        raise ValueError("merged registry failed validation: " + "; ".join(errs))

    summary = {
        "files_processed": len(files_read),
        "added": added,
        "updated": updated,
        "skipped_duplicates": skipped,
        "total_candidates": len(existing_list),
    }
    return out, summary


def _parse_estimate_months(est_text: str) -> tuple[float, float] | None:
    m_range = _MONTHS_RANGE_RE.search(est_text)
    if m_range:
        return float(m_range.group(1)), float(m_range.group(2))
    m_single = _MONTHS_SINGLE_RE.search(est_text)
    if m_single:
        v = float(m_single.group(1))
        return v, v
    return None


def build_scorecard_and_lare(
    registry: Mapping[str, Any],
    *,
    queue_path: Path | None = None,
) -> dict[str, Any]:
    """Build Section 24 LARE evidence payload + Section 29 measured vs estimate scorecard."""
    candidates = [normalize_entry(c) for c in registry.get("candidates", [])]
    ok, errs = validate_registry({"candidates": candidates})

    by_decision: dict[str, int] = {}
    by_qual: dict[str, int] = {}
    by_license_class: dict[str, int] = {}
    by_domain: dict[str, int] = {}

    per_candidate_estimates: list[dict[str, Any]] = []
    min_months_sum = 0.0
    max_months_sum = 0.0
    parsed_est_count = 0
    unparsed_est_count = 0

    lare_candidates: list[dict[str, Any]] = []
    for c in candidates:
        dec = c["decision"]
        by_decision[dec] = by_decision.get(dec, 0) + 1

        qst = str(c["qualification_status"])
        by_qual[qst] = by_qual.get(qst, 0) + 1

        lcls = classify_license_bucket(str(c["license"]))
        by_license_class[lcls] = by_license_class.get(lcls, 0) + 1

        dom = str(c["domains"][0]) if isinstance(c["domains"], list) and c["domains"] else str(c["domains"])
        by_domain[dom] = by_domain.get(dom, 0) + 1

        est_str = str(c["dev_avoidance_estimate"])
        per_candidate_estimates.append({
            "id": c["id"],
            "name": c["name"],
            "decision": dec,
            "dev_avoidance_estimate": est_str,
            "is_estimate": True,
        })
        if dec in ACTIVE_DECISIONS:
            parsed = _parse_estimate_months(est_str)
            if parsed is not None:
                min_months_sum += parsed[0]
                max_months_sum += parsed[1]
                parsed_est_count += 1
            else:
                unparsed_est_count += 1

        lare_candidates.append({
            "id": c["id"],
            "name": c["name"],
            "source": c["source"],
            "version": c["version"],
            "license": c["license"],
            "license_bucket": lcls,
            "domains": c["domains"],
            "alternatives": c["alternatives"],
            "qualification_status": c["qualification_status"],
            "decision": dec,
            "evidence_refs": c["evidence_refs"],
            "integration_requirements": c["integration_requirements"],
            "known_limitations": c["known_limitations"],
            "maintenance_considerations": c["maintenance_considerations"],
            "dev_avoidance_estimate": est_str,
            "future_opportunities": c["future_opportunities"],
            "estimate_only_fields": ["dev_avoidance_estimate"],
        })

    quarantine_counts: dict[str, int] = {}
    quarantine_total = 0
    if queue_path is not None and queue_path.is_file():
        with open(queue_path, "r", encoding="utf-8") as handle:
            qdata = json.load(handle)
        for item in qdata.get("discoveries", []):
            quarantine_total += 1
            st = str(item.get("status") or "UNKNOWN")
            quarantine_counts[st] = quarantine_counts.get(st, 0) + 1

    baseline = registry.get("already_adopted_baseline") or {}
    crates_n = len(baseline.get("rust_crates_in_forge") or [])
    native_n = len(baseline.get("native_packages_in_manifest") or [])

    return {
        "schema_version": "broadsword-acq-evidence-v1",
        "generated_utc": utc_now_iso(),
        "registry_schema_version": registry.get("schema_version"),
        "policy_basis": registry.get("policy_basis", []),
        "zero_gpl_compliant": ok,
        "validation_errors": errs,
        "measured_counts": {
            "measurement_kind": "MEASURED_EXACT_COUNTS",
            "total_candidates": len(candidates),
            "active_candidates": sum(by_decision.get(d, 0) for d in ACTIVE_DECISIONS),
            "rejected_candidates": by_decision.get("REJECT", 0),
            "by_decision": dict(sorted(by_decision.items())),
            "by_qualification_status": dict(sorted(by_qual.items())),
            "by_license_class": dict(sorted(by_license_class.items())),
            "by_domain": dict(sorted(by_domain.items())),
            "adopted_baseline_rust_crates": crates_n,
            "adopted_baseline_native_packages": native_n,
            "quarantine_queue_total": quarantine_total,
            "quarantine_queue_by_status": dict(sorted(quarantine_counts.items())),
            "zero_gpl_violations": len(errs),
        },
        "engineering_estimates": {
            "measurement_kind": "ENGINEERING_ESTIMATES_NOT_MEASURED",
            "disclaimer": "Non-measured engineering effort-avoidance estimates (Section 29). Do not treat as benchmarked telemetry.",
            "active_candidates_parsed_count": parsed_est_count,
            "active_candidates_unparsed_count": unparsed_est_count,
            "estimated_eng_months_avoided_range": {
                "min_months": round(min_months_sum, 2),
                "max_months": round(max_months_sum, 2),
            },
            "per_candidate_estimates": per_candidate_estimates,
        },
        "candidates": lare_candidates,
    }


def _resolve_path(root: Path, rel_or_abs: Path) -> Path:
    return rel_or_abs if rel_or_abs.is_absolute() else (root / rel_or_abs)


def _cmd_validate(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    reg_path = _resolve_path(root, args.registry)
    data = load_registry(reg_path)
    ok, errors = validate_registry(data)
    if args.json:
        print(json.dumps({
            "ok": ok,
            "registry": str(reg_path),
            "candidates_count": len(data.get("candidates", [])),
            "errors": errors,
        }, indent=2))
    else:
        if ok:
            print(f"tech_acq validate: OK ({len(data['candidates'])} candidates, 16 Section 45 fields + Zero-GPL verified)")
        else:
            print(f"tech_acq validate: FAILED ({len(errors)} error(s)):", file=sys.stderr)
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
    return 0 if ok else 1


def _cmd_migrate(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    reg_path = _resolve_path(root, args.registry)
    data = load_registry(reg_path)
    migrated = [normalize_entry(c) for c in data["candidates"]]
    data["candidates"] = migrated
    data["schema_version"] = "broadsword-tech-acquisition-registry-v2"
    ok, errors = validate_registry(data)
    if not ok:
        for err in errors:
            print(f"migration error: {err}", file=sys.stderr)
        return 1
    if not args.dry_run:
        _atomic_write_json(reg_path, data)
    print(f"tech_acq migrate: normalized {len(migrated)} entries to 16-field Section 45 schema (dry_run={args.dry_run})")
    return 0


def _cmd_render_md(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    reg_path = _resolve_path(root, args.registry)
    md_path = _resolve_path(root, args.markdown)
    data = load_registry(reg_path)
    existing = md_path.read_text(encoding="utf-8") if md_path.is_file() else None
    rendered = render_registry_markdown(data, existing)
    if not args.dry_run:
        _atomic_write_text(md_path, rendered)
    print(f"tech_acq render-md: rendered {len(data['candidates'])} candidates to {md_path} (dry_run={args.dry_run})")
    return 0


def _cmd_merge_fragments(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    reg_path = _resolve_path(root, args.registry)
    data = load_registry(reg_path)

    patterns = args.inputs or [DEFAULT_FRAGMENT_GLOB]
    frag_paths: list[Path] = []
    for pat in patterns:
        p = Path(pat)
        if p.is_absolute() and p.is_file():
            frag_paths.append(p)
        else:
            matches = sorted(Path(m) for m in glob.glob(str(root / pat) if not p.is_absolute() else pat))
            frag_paths.extend(m for m in matches if m.is_file())

    merged, summary = merge_fragments(data, frag_paths, on_conflict=args.on_conflict)
    if not args.dry_run:
        _atomic_write_json(reg_path, merged)
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"tech_acq merge-fragments: processed={summary['files_processed']} "
            f"added={len(summary['added'])} updated={len(summary['updated'])} "
            f"skipped={len(summary['skipped_duplicates'])} total={summary['total_candidates']}"
        )
    return 0


def _cmd_export_lare(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    reg_path = _resolve_path(root, args.registry)
    queue_path = _resolve_path(root, args.queue)
    data = load_registry(reg_path)
    payload = build_scorecard_and_lare(data, queue_path=queue_path)
    if args.output:
        out_path = _resolve_path(root, args.output)
        _atomic_write_json(out_path, payload)
        print(f"tech_acq export-lare: wrote {out_path} (schema_version={payload['schema_version']})")
    else:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if payload["zero_gpl_compliant"] else 1


def _cmd_scorecard(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    reg_path = _resolve_path(root, args.registry)
    queue_path = _resolve_path(root, args.queue)
    data = load_registry(reg_path)
    payload = build_scorecard_and_lare(data, queue_path=queue_path)
    scorecard_view = {
        "schema_version": payload["schema_version"],
        "zero_gpl_compliant": payload["zero_gpl_compliant"],
        "measured_counts": payload["measured_counts"],
        "engineering_estimates": {
            k: v for k, v in payload["engineering_estimates"].items() if k != "per_candidate_estimates"
        },
    }
    if args.json:
        print(json.dumps(scorecard_view, indent=2, ensure_ascii=False))
    else:
        mc = payload["measured_counts"]
        ee = payload["engineering_estimates"]
        rng = ee["estimated_eng_months_avoided_range"]
        print("=== Broadsword Tech Acquisition Scorecard (Section 29) ===")
        print(f"Zero-GPL Compliance: {'PASS' if payload['zero_gpl_compliant'] else 'FAIL'}")
        print("[Measured Counts]")
        print(f"  Candidates: {mc['total_candidates']} total (active={mc['active_candidates']}, rejected={mc['rejected_candidates']})")
        print(f"  By decision: {mc['by_decision']}")
        print(f"  By license class: {mc['by_license_class']}")
        print(f"  Adopted baseline: {mc['adopted_baseline_rust_crates']} crates, {mc['adopted_baseline_native_packages']} native pkgs")
        print(f"  Quarantine queue: {mc['quarantine_queue_total']} ({mc['quarantine_queue_by_status']})")
        print("[Engineering Estimates -- Non-Measured]")
        print(f"  Parsed active candidates: {ee['active_candidates_parsed_count']} (unparsed={ee['active_candidates_unparsed_count']})")
        print(f"  Estimated eng-months avoided sum: {rng['min_months']}--{rng['max_months']} months (ESTIMATE)")
    return 0 if payload["zero_gpl_compliant"] else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tech_acq.py",
        description="Deterministic Broadsword External Technology Acquisition Pipeline",
    )
    sub = p.add_subparsers(dest="command", required=True)

    def add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--root", type=Path, default=repo_root(), help="Broadsword repo root")
        sp.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_REL, help="Registry JSON path")

    p_val = sub.add_parser("validate", help="Validate 16 Section 45 fields and SPDX Zero-GPL policy")
    add_common(p_val)
    p_val.add_argument("--json", action="store_true", help="Emit JSON output")
    p_val.set_defaults(func=_cmd_validate)

    p_mig = sub.add_parser("migrate", help="Normalize Stage 5 entries to 16-field Section 45 schema")
    add_common(p_mig)
    p_mig.add_argument("--dry-run", action="store_true", help="Do not write changes")
    p_mig.set_defaults(func=_cmd_migrate)

    p_md = sub.add_parser("render-md", help="Regenerate searchable Markdown tables in TECH_ACQUISITION_REGISTRY.md")
    add_common(p_md)
    p_md.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN_REL, help="Target Markdown path")
    p_md.add_argument("--dry-run", action="store_true", help="Do not write changes")
    p_md.set_defaults(func=_cmd_render_md)

    p_merge = sub.add_parser("merge-fragments", help="Merge discovery fragment JSON files deduplicating by id")
    add_common(p_merge)
    p_merge.add_argument("--inputs", nargs="+", default=None, help="Fragment files or glob patterns")
    p_merge.add_argument("--on-conflict", choices=("skip", "update"), default="skip", help="Duplicate ID policy")
    p_merge.add_argument("--dry-run", action="store_true", help="Do not write changes")
    p_merge.add_argument("--json", action="store_true", help="Emit JSON summary")
    p_merge.set_defaults(func=_cmd_merge_fragments)

    p_lare = sub.add_parser("export-lare", help="Emit LARE-ready acquisition evidence JSON (broadsword-acq-evidence-v1)")
    add_common(p_lare)
    p_lare.add_argument("--queue", type=Path, default=DEFAULT_QUEUE_REL, help="DINNERBELL queue JSON path")
    p_lare.add_argument("--output", type=Path, default=None, help="Optional output file path")
    p_lare.set_defaults(func=_cmd_export_lare)

    p_sc = sub.add_parser("scorecard", help="Emit Section 29 scorecard separating measured counts from estimates")
    add_common(p_sc)
    p_sc.add_argument("--queue", type=Path, default=DEFAULT_QUEUE_REL, help="DINNERBELL queue JSON path")
    p_sc.add_argument("--json", action="store_true", help="Emit JSON output")
    p_sc.set_defaults(func=_cmd_scorecard)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
