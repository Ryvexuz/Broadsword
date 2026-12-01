# What this slice is, and what it is not

Node 3.6's done-when line is: a procedural building or terrain generator saves as a reusable asset with exposed parameters. This crate builds a stack of closed boxes, saves that graph, and a second process loads it and changes the width. It is not a Houdini file and not a booleaned solid.

## Validated on this machine

`cargo test --offline --manifest-path projects/procedural/Cargo.toml` on Linux, Rust 1.83: 5 tests, 0 failed. `material = a..b` reaches the `..` check. `material = ../secret` is still rejected, by the `/` check.

- Width 10, depth 8, floor height 3, 3 floors: 24 vertices, 36 triangles. Every undirected edge is shared by two triangles. Floor 0's 12 faces are `stone`. The other faces are `plaster`. A corner of the top floor is `[10, 9, 8]`.
- Changing the width of one box reruns that box, the repeat, and the tag (3 calls). A second box that was not edited stays cached, and its vertex x is still 4.
- A move of dx 5 turns `[0, 0, 0]` into `[5, 0, 0]`.
- `node36_check --width 20` in a fresh process printed a line containing `NODE36 asset PASS width=20 verts=16 tris=24` for a 2-floor asset. Setting width to 6 afterwards produces an x of 6 and not 20.
- The script `material = if floor == 0 then stone else plaster` returns those two words. A script containing `..` is `ScriptError::Forbidden`. Width 0 and 17 floors are errors. A file that is not an asset fails to load.

## Not validated

- No window and no human looked at a building. The human check in the node plan was not run.
- Boxes are separate closed components. There is no boolean union and no node 2.3 mesh kernel. The half-edge type is not used.
- The script cannot loop, call a function, or read a file. It is not node 0.8's MCP server and not an embedded language runtime.
- Dimensions are integers from 1 to 1000. Floors are 1 to 16. A real building outside that band is rejected, not clamped.
- The asset is this crate's text format wrapped around the node-graph file. It is not an `.hda`.
- Sanitizers were not run. There is no `unsafe`.
