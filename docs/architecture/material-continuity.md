# One hero material across Image Studio, DCC and the game

[H01](../DELIVERY_PLAN.md#h01) · Interface decision for [5.1](../nodes/5.1.md) · 13 December 2026

Image Studio owns edits to the hero's base color. The DCC preview and the running game consume the same committed texture. The host owns the selected material and connects both consumers to the active document. This is the implementation target for the first material workflow. It does not certify either live view.

## What exists at Forge `f23b8f9`

| Boundary | Observed behavior |
| --- | --- |
| [Document](../../projects/forge/host/desktop-studio/src/studio_shell/shell.rs) and [viewport cache](../../projects/forge/host/desktop-studio/src/live_viewport.rs) | `SharedCoreContext` creates a `LiveDocument`. Its `workspace.context.doc.db` owns the painted asset. `StudioAssetSync` opens a separate watcher database and can start empty on read failure. Never use that fallback for the authored document. |
| [Graph, hero and session](../../projects/forge/host/desktop-studio/src/lib.rs) and [session format](../../projects/forge/host/desktop-studio/src/session.rs) | The graph evaluates with the brush tint. The active hero can refresh directly and GLB export reads canvas pixels. `capture_session` saves blend and solid luminance. `BSSESSION 1` lacks a restorable painted material. |
| [Canvas](../../projects/forge/host/desktop-studio/src/studio_shell/interactive.rs) and [presets](../../projects/forge/host/desktop-studio/src/studio_shell/studios.rs) | `commit_to_asset_db` publishes raw RGBA. `export_png_and_publish` puts encoded PNG at the same URI. The Image preset also publishes there. The DCC preset snapshots pixels and depends on the mesh alone. |
| [Asset records](../../projects/forge/core/asset-db/src/lib.rs) and [store](../../projects/forge/core/asset-db/src/store.rs) | Both constructors now allocate from 1. `upsert` compares kind, metadata and FNV-1a hash. Transitive events carry the dependent's own version and hash. Removal can emit the old version. |
| [Game runtime](../../projects/forge/domains/game/game-runtime/src/lib.rs) | Explicit `bind_live_document` and `sync_live_assets` update matching entity versions and hashes. The manual control proves delivery of metadata only. A visible material update needs a render submission. |

## Interface and ownership

- **A02/A03 · Storage.** Keep the existing logical key `textures://hero/painted_albedo.png` for the editable source. A binding names the store, nonzero `AssetId`, URI, source version, kind, dimensions, encoding, color and alpha conventions, and payload SHA-256. Validate them together against the committed manifest. IDs are local to one store. A recreated URI with a different ID requires explicit rebinding. Use the fast hash as a hint only. Before treating an FNV match as unchanged, compare payload bytes or SHA-256 and all binding metadata. A format change can invalidate identical bytes.
- **S01–S03 and U01 · Authoring.** Graph apply, paint, undo, redo and the Image preset use one publisher. For this base color use tightly packed, top-left row-major RGBA8, sRGB color and straight alpha. Check nonzero dimensions and checked `width × height × 4` against the exact payload length. The URI suffix does not select a decoder. Publish PNG separately at `exports://hero/painted_albedo.png`. Preserve the source version on export. Have `export_image_png_to_scratch` identify the exported URI separately from the active source binding. Record the source binding on that PNG, `dcc://hero/albedo_preview` and `dcc://hero/character_rig.glb`.
- **H · Host.** Maintain one active document generation and material slot. Own the shared edits to `host/desktop-studio/src/lib.rs`, adapter registration and manifests. S owns the session and Studio shell modules. G owns the game binding and render consumer. Keep domain-to-domain composition in the host. Land one adapter at a time.
- **S03 and G01/G02 · Consumers.** Subscribe before fetching the initial source snapshot. Register `add_dependency(preview, source)` alongside the mesh edge. On invalidation read the current source again, even for a repeated version. A missing record invalidates the binding. A transitive event does not establish that a derived texture is current. Do not write derived output back to the source.

For each change, carry the document generation, slot, source ID, version and digest through decode, upload and publication. Coalesce identical pending work. At completion compare the entire binding with the current request. Drop old results, including completions from a previous load with the same numeric IDs. For a missing or invalid source, expose the error and stale state. Never acknowledge a fallback as a successful update.

| Step | Source trace | Both consumers must show |
| --- | --- | --- |
| Bind graph result A | generation 1, ID i, v1, digest A | A on first draw, with no later event required |
| Commit paint B and save | 1, i, v2, B | B automatically. A delayed v1 cannot replace it. |
| Undo, then redo | 1, i, v3, A then 1, i, v4, B | A then B. Undo publishes a new version. |
| Load saved B over a later edit | generation 2, i, saved v2, B | B even if generation 1 completes afterward. A second entity bound to an unrelated texture is unchanged. |

## Save and failure behavior

1. Capture one immutable revision of the selected material, graph identities and parameters including the tint used at evaluation, editable paint state, composed texture and binding. The current brush color can change after graph evaluation. Store it separately. A concurrent edit remains dirty if the saved revision is older.
2. Stage the session and verified store together. Publish the project reference last through atomic replacement. Preserve the previous readable revision and dirty draft on failure. Reject corrupt or incomplete data, including zero IDs. A01 provides no migration for old invalid stores.
3. Load and validate a candidate before swapping any live state. On success advance the document generation, rebind, and refresh both consumers. A legacy settings-only session must identify itself and offer settings-only import without silently replacing artwork or claiming restoration.

## Acceptance checks

- **S01/S02.** Start with graph-only and painted saves. In the 64 × 64 audit, a 52-pixel edit produced identical sessions. Reopening the painted save lost all 4,096 pixels in a fresh instance and retained 48 wrong pixels over a later edit. Require distinct saved revisions and zero mismatches in source bytes, canvas, decoded PNG and GLB base color in both cases.
- **S03/G01/G02.** The original preview stayed at v1 after source v2, with 52 mismatches. Rerunning the preset cleared them. Require zero without manual refresh. Freeze camera, light and animation. Compare a textured crop from each submitted frame with the corresponding A or B reference and check an unrelated crop. Record the actual adapter and frame revision. A version bump alone cannot pass.
- **S04/H03.** Repeat across restart and a second edit. Delay a completion, delete and recreate the source, interrupt save, tamper with a blob and try a mismatched manifest. Verify the last good project is still readable, failures are visible, and neither stale data nor a failed load replaces a valid workspace. Have a separate reviewer repeat the workflow before promoting 5.1.
