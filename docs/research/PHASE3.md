# Phase 3: level editor, scripts, assets, agents

Written 2026-12-25. Part of [METHODS.md](METHODS.md). "Work": S = days, M = one to two weeks, L = more, for one agent.
Licences and dates of libraries were read on their GitHub pages on that day.

## Verdict

| Node | Judged | The one thing to do |
|---|---|---|
| 0.8 Scripting | Two script languages side by side | One command list; Luau, agents and buttons all call it |
| 4.2 Game editor | Right but unfinished | Blockout shapes, splines, snapping to surfaces |
| 5.1 Assets | Right | Import once, keep the result (this is where BC pictures belong) |
| 5.3 Agents | **Ahead of others in part** | Rules checked by code first, pictures second |

---

# 0.8 Scripting and automation

**The best product.** Blender: every button is an operator that scripts can call. Houdini has an object model over
everything ([docs](https://www.sidefx.com/docs/houdini/hom/index.html)). Unreal offers its tools through a registry
that an agent server reads ([docs](https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor?lang=en-US)).

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **One table of commands with typed inputs; menu, keys, Luau and agents all go through it** | Blender, Unreal's registry | A script can do all a button can, by construction | Each new button needs a typed entry | Yes: `platform/ui` has one command list, `reflect` has the types | M |
| 2 | Luau over the object model, commands besides | Houdini | More freedom | Two ways to do one thing | Yes | M |
| 3 | Embedded Python | Blender, Maya, Houdini, Nuke | All the world's libraries, artists know it | A second runtime to ship; no sandbox | [PyO3](https://github.com/PyO3/pyo3), MIT/Apache | L |

**Ours** is between: the desktop studio has a line script with about ten commands, the level editor its own command
list, games have Luau. Join them on 1. Python can come later as a *client* over the same server that agents use. Then
it needs no runtime inside Studio. **Trap:** names of commands become a promise. Give each a version from the start.
**Test:** a check that fails when a menu entry has no command. **Sure:** high.

---

# 4.2 Game editor

Our editor has levels, prefabs, ground brushes, plants, navigation, play in place, debugger, cut scenes, menus. From
its command list I miss what level designers do in the first hour:

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| **Rough shapes for a level** | **Grid cubes, pushed and pulled, with stairs and ramps**, as Unreal's CubeGrid ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/modeling-tools-in-unreal-engine)). Our `mesh-kernel` can carry it. M | Brushes added and cut, as TrenchBroom and Godot's CSG ([article](https://godotengine.org/article/godot-gets-csg-support)). [Manifold](https://github.com/elalish/manifold) (Apache-2.0, v4.0 of 2026-12) makes the cuts safe. M | Make it in another program. – | only blocking boxes |
| **Placing things** | **Snap to the surface under the cursor, to vertices and to the bounds of neighbours; drop to floor; align and spread out.** S | Physics settles the things. S | Steps on a grid. | 3 |
| **Many things** | **Paint and scatter with rules, any prefab** (we have it for plants). S | Graph of rules, as Unreal's PCG. L | Copy along a line. S | 1 for plants only |
| **Roads, fences, rivers** | **A spline as an object; pieces, ground and plants follow it.** M | Pieces that join at sockets. S | By hand. | none found |
| **Playing while editing** | **The game's own renderer and world in the editor; changes taken back or kept by choice** | Second process | Export first | 1 |
| **Working together** | **One file per object, text**, as Unreal ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/one-file-per-actor-in-unreal-engine)). M | One text file per level that merges line by line. | Live editing by several. L | 2. Enough for one person and agents; go to 1 when merges hurt |

**Why this order:** the proof for this node is a level built from nothing, timed against Unreal or Godot. Snapping,
rough shapes and splines decide that time, not more panels. I found no trusted time comparison between editors, only
forum opinions, so our own timing is the evidence.
**Trap:** a rough shape must turn into a real model without losing its place, name and scripts.
**Test:** the same small level from a drawing, in Godot and here, counted in minutes and clicks. **Sure:** high.

---

# 5.1 Asset database

**The best product.** Unreal's registry keeps facts about files it has not loaded, in memory, filled while the
editor starts ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/asset-registry-in-unreal-engine)).
Our store has contents by hash, dependencies, a cache for made data and a watcher. That is the same design.

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| **Search in 100,000 assets** | **All names and tags in memory, plain scan over several threads.** 100,000 names are a few megabytes, so a scan needs milliseconds (my estimate). S | [SQLite FTS5](https://sqlite.org/fts5.html) with three-letter pieces: search inside words, on disk, public domain. S | [Tantivy](https://github.com/quickwit-oss/tantivy), MIT, active: full search machine. For documents and code. M | close to 1; time it at 100,000 |
| **Made data** (BC, LODs, clusters, tiles) | **Key = hash of source + settings + version of the maker; shared by all projects on the machine** | Beside the source, as Godot and Unity do per project | Make it at each start | 1 exists, but LODs and clusters are still made at each load |
| **Which files changed** | [notify](https://github.com/notify-rs/notify), system events. S | **Size and time first, then hash** | Hash all | 2. Add 1 for speed |
| **Hash** | [BLAKE3](https://github.com/BLAKE3-team/BLAKE3), CC0/Apache: several threads, made for speed | SHA-256 | FNV: not safe against equal hashes | 2 with own code. Move only if a profile shows it |
| **Previews** | **The game's renderer on a thread, kept by hash** | From the file | Icons | 1 |

**The important part:** one import step with a kept result. It makes BC pictures, simpler models and clusters cost
nothing at load. That is change 1 of the whole list. **Sure:** high.

---

# 5.3 AI agent layer

**The best products.** Unreal 5.8 has an experimental server inside the editor with sets of tools and tool search
([docs](https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor?lang=en-US)). Unity offers an
assistant, generators and the same kind of server, in beta ([page](https://unity.com/products/ai)).

**How the agent checks its work** decides the quality:

| Rank | Method | Who | Quality | Cost | Work |
|---|---|---|---|---|---|
| 1 | **Rules in code first (floating, buried, blocked way, unreachable goal, too dark), then a picture judged by a second model** | [SceneSmith](https://arxiv.org/abs/2602.09153): designer, critic and a third agent, plus physics. [Function2Scene](https://arxiv.org/abs/2605.30819), from a search summary | Best in both papers' own tests | Rules cost nothing; one or two pictures per round | M |
| 2 | Rules in code only | [SceneCritic](https://arxiv.org/abs/2604.13035): judges by pictures change with view and wording | Steady, blind to beauty | Nothing | S |
| 3 | Pictures only | Most demos | Unsteady | Many tokens | – |

SceneCritic also reports that pictures were the better feedback for meaning and direction of things (from a search
summary). So use both, in this order. We already own the hard rules: navigation says whether the goal can be reached,
physics whether things float, the level rehearsal whether the game runs. **No other engine I found offers its agents a
rehearsed play of the level.** Build on that.

**Few tools or many.** Unreal lets the agent search among sets of tools. One tool that runs a script (`eval`), one
that looks, one that undoes, is the shorter way and is what our `agent-model` has. Prefer it for levels too: an agent
writes one Luau script instead of a hundred calls. This needs node 0.8 first.
**Safety:** every agent change is one undo step; the server listens only on this computer; no command for the shell.
[rmcp](https://github.com/modelcontextprotocol/rust-sdk), the official Rust library, is very active; ours is written by
hand. Switch when the protocol next changes. **Test:** twenty fixed briefs, rules counted, a blind reviewer.
**Sure:** high for the order, medium for the numbers in papers.

## Order in this phase

1. One command table (0.8). 2. Import step with kept results (5.1). 3. Snapping and rough shapes. 4. Splines.
5. Agent rules, then scripts as the agent's main tool.
