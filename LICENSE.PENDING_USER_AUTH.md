# Distribution License Pending Explicit User Authorization

**Status:** UNDECIDED / PENDING EXPLICIT USER AUTHORIZATION  
**Scope:** Broadsword Engineering Harness (`crates/broadsword`, `scripts/`, `clients/`, `bench/`, `docs/`) and integrated Forge workspace (`projects/forge`).

## Policy Notice

No outbound distribution license (such as `MIT`, `Apache-2.0`, `MIT OR Apache-2.0`, `BSL-1.0`, or proprietary/source-available terms) has been selected or committed for Broadsword or Forge.

Per Broadsword Governance Rule **R1 (No Unilateral License Selection)**:
- Automated agents and contributors **MUST NOT** create a top-level `LICENSE` file or populate `package.license` in `Cargo.toml` for Broadsword or Forge without explicit written authorization from the repository owner.
- Until the repository owner selects and authorizes an outbound distribution license, all first-party Broadsword and Forge source code remains **all rights reserved by default** for outbound redistribution, while internal and third-party dependencies remain governed by their respective upstream licenses documented in [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md).

## What Requires Explicit User Authorization

1. **Outbound License Selection for Broadsword Harness (`crates/broadsword`, `scripts/`, `clients/`):**
   - Choice of permissive open-source (`MIT`, `Apache-2.0`, `MIT OR Apache-2.0`) vs source-available / proprietary licensing.
2. **Outbound License Selection for Forge Workspace (`projects/forge`):**
   - Choice of matching or distinct outbound license for `core/*`, `platform/*`, `domains/*/*`, and `host/*` crates.
   - Note: `Cargo.toml` manifests intentionally keep `publish = false` and omit `package.license` until authorized.
3. **Distribution Packaging of Dynamic LGPL Native Bundles:**
   - All staged native packages under `shared/native/` comply with ADR 0003 Option B2 / ADR 0005 (**zero GPL linkage**; permissive static/header/dynamic or unmodified dynamic LGPL only). Any future distribution archive bundling dynamic LGPL libraries (`ffmpeg-lgpl`, `occt`, `proj-gdal`) must preserve unmodified shared libraries and ship the corresponding `THIRD_PARTY_NOTICES.md` and `shared/native/*/LICENSE*` texts.

## Verified Third-Party Compliance

- Complete crate, native SDK, ML weight, and open artist asset attributions are maintained in [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md) and [`projects/forge/THIRD_PARTY_NOTICES.md`](./projects/forge/THIRD_PARTY_NOTICES.md).
- Automated zero-GPL supply-chain checks are enforced via `python -I -B scripts/check_licenses.py` and `python -I -B scripts/native_deps.py verify-manifest`.
