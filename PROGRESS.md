# Progress

Rewritten 2026-11-30 for the graphics v2 session. The previous snapshot (2026-11-21) is in git history.

## Working

- Stage 4 v1 stays tagged `stage-4-v1-done`. `Renderer::render` is still Lambert with one hard shadow map, and its golden images were not regenerated.
- Graphics v2 is committed on the render history as `52f66a7` (branch `cursor/graphics-v2-pbr-785a`, based on `render-master` / `9e1060b`). `Renderer::render_pbr` does Cook-Torrance metallic-roughness, linear light, sRGB, Khronos PBR Neutral tonemapping, hemispherical ambient, a split-sum procedural sky, PCF shadows, and optional 2× supersampling. `load_gltf` reads glTF 2.0 via `gltf` 1.4.1. The call crash-sim would make is `projects/render/docs/API.md`.
- `cargo test --offline` in that checkout: 97 passed, 0 failed. The Windows-only window tests compile to an empty binary on Linux, as they did before.

## Unfinished

- Node 2.5 is not done. There is no TAA, bloom, GPU path, captured HDR, or comparison with the Khronos sample viewer.
- Crash-sim's viewport still draws the trajectory CSV as lines. It does not call this rasterizer.
- The dielectric BRDF uses the spec's `(1 - F)` mix, which Appendix B.3.6.3 says is not energy conserving. The directional-albedo test caps that case at 1.12; the measured peak on the 48² grid is about 1.08. Metals stay at or under 1.02.
- Rough metals are single-scatter, so a rough gold sphere is darker than a multi-scatter reference.

## Failed

- `image` 0.25.10 does not build on Rust 1.83 (it pulls `moxcms`, which needs edition 2024). Pinned `image` to 0.25.2.

## Next step

Review and merge the render PR first (`cursor/graphics-v2-pbr-785a` into `render-master`). Do not merge it from this session. After that, a crash-sim viewport can call `Renderer::render_pbr` as `docs/API.md` describes, starting from `projects/render/src/pbr.rs`.
