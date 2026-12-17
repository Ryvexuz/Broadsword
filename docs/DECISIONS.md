# Decisions

## Decisions (Dec 16, 2026, Lazlo)

Approved by Lazlo on Dec 16, 2026, 7:13–7:15 PM PT.

- **Codecs.** Patent-encumbered codecs (H.264, HEVC, AAC) stay OFF in bundled SDKs. Long-term path: use OS/GPU decoders first (VA-API, NVDEC, Windows Media Foundation), keep royalty-free formats (AV1, VP9, Opus, FLAC) as the always-available fallback, and possibly use Cisco's prebuilt OpenH264 for basic H.264.
- **tools/vkval.** Rebuild from pinned source later (backlog item). It is currently a prebuilt Ubuntu package.
- **Old branches.** Keep CH4-r, CH4b-r, RC1-r and NE-01-r for now; do not delete them. They still hold unmerged work.
- **OCIO color bridge.** Astra will build it (backlog item). Keep the `/opt` placeholder paths in the build records.
- **Root Linux CI timeouts.** The root Linux CI job keeps its 10–15 minute per-step timeouts.
- **Nightly Windows failures.** Fix them one at a time as they come, not batched.
- **Forge CI.** Split into fast checks on push/PR plus a nightly full suite (already done).
