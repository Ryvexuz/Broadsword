# Phase 10: construction, circuits, simulation, maps, programming tools

Written 2026-12-25. Part of [METHODS.md](METHODS.md). Short on purpose. Licences and dates read on GitHub that day.
"Second hand" means I saw it only in a search summary.

## The honest view of this phase

These fifteen areas are fifteen companies. Each best product has decades of work inside. **No method makes that up.** What can
work: use the strong open kernels, make them pleasant and reachable by agents, and pick the few that serve the game and
the workshop. My order by use for the project: CAD sketch and parts → FEM → code tools → maps → circuits → the rest.

| Node | Judged | The one thing to do |
|---|---|---|
| 2.8 Numerics | Right | Stiff solver with events: take diffsol |
| 2.9 Sketcher | Right maths, too few rules | Solve small groups; 6 rules → 20 |
| 2.10, 4.9 Code editor | Right | Finish search, errors, terminal; do not chase VS Code |
| 3.10 Solid kernel | Right (OCCT) | Repair and checks around OCCT |
| 3.11 Feature tree | Right | Names of faces that survive edits: test them hard |
| 3.12 Drawings | Right | PDF, sections |
| 3.13 CAM | Right but unfinished | Height map of the rest material |
| 3.14 Circuits | Right but unfinished | Judge with KiCad's own checker |
| 3.19 FEM | Right but unfinished | Mesh of real parts, then contact |
| 3.20 Flow | **Right in 2D, wrong for real shapes** | Lattice method in 3D on the GPU |
| 3.21 Coupling | Right but narrow | Couple solvers, do not write a general one |
| 3.22 Block diagrams | Right but unfinished | Events and stiff solver; FMI |
| 3.23 Matrix language | Right idea, endless goal | Fixed list of functions, not "MATLAB unchanged" |
| 3.24 Maps | Right (GDAL, PROJ) | GeoRust for overlay; one tile format |
| 3.25 Debugger | Right (lldb-dap) | Show what exists |
| 3.26 Code index | **Partly doubled** | Let rust-analyzer do it |

# Construction (2.9, 3.10–3.13, 4.5)

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Solid kernel | **[OCCT](https://github.com/Open-Cascade-SAS/OCCT) 8.0.2** (2026-11), LGPL-2.1 with an exception, dynamic | [truck](https://github.com/ricosjp/truck), Apache-2.0, Rust: clean, much smaller | Parasolid: what SolidWorks uses, paid | 1 + simple own fallback |
| Sketch solver | **Own Gauss-Newton with QR + splitting into small groups + dragging as a soft wish** | [planegcs](https://github.com/Salusoft89/planegcs) 1.3 (2026-10): FreeCAD's solver alone, LGPL-2.1, dynamic | SolveSpace: GPL, **no** | 1 without splitting |
| Lasting names | **Name a face by how it was made (feature, sketch line, neighbours), look it up again after each change** | FreeCAD 1.0's way, called a mitigation by its own notes (second hand) | OCCT's TNaming | 1 has begun (`resolve_semantic_face`) |
| Assemblies | **The sketch solver with rigid parts in 3D** | Physics joints | – | own |
| Drawings | **OCCT's hidden lines, exact** + PDF through our vector engine | – | – | own hidden lines, DXF |
| Tool paths | **Own: rest height map, waterline, constant load; tested by cutting voxels** | [OpenCAMLib](https://github.com/aewallin/opencamlib), LGPL-2.1, last release 2023: drop cutter, waterline | FreeCAD's CAM as example, LGPL | 1 started |

- **Kernel.** Fillets are OCCT's known weak point; I found only user reports, no fair test against Parasolid. Wrap each call: check the solid
  after, retry with a slightly different size, then say plainly which edge failed. OCCT may crash: run heavy imports in a second process.
- **Sketch.** We have 6 rules: together, distance, angle, parallel, tangent, fixed. Add horizontal, vertical, equal, middle, symmetric, on
  curve, radius, right angle, concentric; arcs, ellipses, splines. Splitting keeps each system under some 20 unknowns: then 60 updates a second is easy.
  **If our own takes over two weeks, take planegcs**: that is the "90 % for 10 %".
- **5 axes, turning:** I found no free library that is good. Do 3 axes and 3 + 2. Leave the rest.
- **Free data:** [NIST's test parts with STEP files](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-validation):
  free. The [ABC set](https://deep-geometry.github.io/abc-dataset/) of a million models belongs to its makers: test with it, never ship.
- **Test:** 1,000 STEP files in, edited, out; FreeCAD (headless) measures the volume. A tree of 100 features, a sketch size changed 50 times.

# Circuits (3.14, 4.10)

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Judge | **KiCad's command line checks our board**, run as a program (GPL is fine that way) | Factory's own check | Our rules | 3 |
| Routing | **[tscircuit's router](https://github.com/tscircuit/tscircuit-autorouter)**, MIT, very active, TypeScript: read and port | Own grid router with rip-up (ours) | Freerouting, GPL: only as a separate program | 2 |
| Parts | **[KiCad's libraries](https://www.kicad.org/libraries/license/)**: CC-BY-SA 4.0 **with an exception for finished boards** | Own | – | – |
| Files | **Read and write KiCad's format** | Gerber, IPC-D-356 (have) | – | 2 |

Pushing tracks aside by hand is worth more to people than an autorouter. KiCad's libraries may be shipped only as they are, with
their licence; **Lazlo decides**. KiCad 9 and later can also be [driven by another program](https://dev-docs.kicad.org/en/apis-and-binding/ipc-api/for-addon-developers/).
**90 % for 10 %:** our agents drive KiCad, and we show the board in 3D. A board editor of Altium's class is not in reach of a small team.

# Simulation (2.8, 3.19–3.23, 4.8)

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Dense and sparse maths | **[faer](https://github.com/sarah-quinones/faer-rs)** 0.24, MIT, Rust | SuiteSparse: fast, but parts are GPL | [PETSc](https://github.com/petsc/petsc), BSD-2: for clusters | 1 |
| Stiff equations, events | **[diffsol](https://github.com/martinjrobins/diffsol)** 0.20 (2026-12), MIT, Rust: BDF, SDIRK, events | [SUNDIALS](https://github.com/LLNL/sundials) 7.9, BSD-3, C: the standard | Own backward Euler (ours): first order, far too weak | 3 |
| Best under limits | **[Clarabel](https://github.com/oxfordcontrol/Clarabel.rs)** (Apache-2.0, Rust), [HiGHS](https://github.com/ERGO-Code/HiGHS) (MIT) | Ipopt, EPL-2.0 | Own | own basics |
| FEM | **Own code (Tet10 there), add plasticity, then contact** | [MFEM](https://github.com/mfem/mfem) 4.10, BSD-3, C++: high order, partly on GPUs | [CalculiX](https://www.calculix.de/), GPL: a judge, run apart | 1 |
| Mesh from a part | **[Netgen](https://github.com/NGSolve/netgen)**, LGPL-2.1, reads OCCT shapes | [fTetWild](https://github.com/wildmeshing/fTetWild), MPL-2.0: never fails, moves edges a little | Gmsh: GPL, **no** in our process | voxels, `.msh` files |
| 3D flow | **Lattice Boltzmann on the GPU, own WGSL** | Finite volumes on real meshes, as OpenFOAM (GPL: judge only) | [SU2](https://github.com/su2code/SU2), LGPL-2.1: for wings, as a program | 2D of several kinds |
| Coupling | **Exchange fields between our solvers, repeat until calm** | [preCICE](https://github.com/precice/precice), LGPL-3.0 | One great equation system | own pairs |
| Diagrams | **Compile the diagram to one function; solver from line 2; find the moments of change exactly** | Import and export of [FMI 3](https://fmi-standard.org/) blocks | OpenModelica as a program | fixed and adaptive steps |

- **Meshing decides FEM.** With voxels the stress at a rounded corner is wrong, whatever the solver. Netgen first (S to M), it already speaks OCCT.
- **Flow.** The lattice method takes any shape without a mesh and runs well on GPUs; limits: slow air (under a third of the speed of sound), and thin layers at
  the wall need a model. [FluidX3D](https://raw.githubusercontent.com/ProjectPhysX/FluidX3D/master/LICENSE.md) shows what is possible, but its licence
  **forbids commercial use and even training AI on it: do not read its code.** The papers are free. 14 GB of shared memory hold about 50 to 100 million cells (my estimate).
- **Matrix language.** "Public MATLAB examples unchanged" has no end. Better: a list of the 300 most used functions, checked against GNU Octave run as a
  program. Compiling to machine code: Cranelift (Apache-2.0) later. **Lazlo should decide who would use this**; Python through a cell in the same notebook gives more for less.
- **Tests:** NAFEMS problems: values are published in other codes' manuals, for example
  [LE10: −5.38 MPa](https://www.seamplex.com/feenox/tests/nafems/le10/README.pdf); the original book is sold. Flow: lid-driven cavity (have), a cylinder, then the Ahmed car body.

# Maps (3.24, 4.11)

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Files, projections | **[GDAL](https://github.com/OSGeo/gdal) and PROJ**, MIT-style | – | – | 1 |
| Overlay | **[geo](https://github.com/georust/geo)** 0.34 (2026-11), MIT/Apache, Rust | [GEOS](https://github.com/libgeos/geos) 3.14, LGPL-2.1, dynamic | [DuckDB spatial](https://github.com/duckdb/duckdb-spatial), MIT: great for huge tables | little |
| Drawing | **Own, on our renderer, tiles from [PMTiles](https://protomaps.com/) files** | [MapLibre Native](https://github.com/maplibre/maplibre-native), BSD-2: complete styles, own GPU code | – | tile cache |
| Laser scans | **COPC files: a tree inside one LAZ file, load what is seen** | [PDAL](https://github.com/PDAL/PDAL) for filters, BSD | – | none |
| Watersheds | **Fill pits, then flow down, in tiles** | Read [WhiteboxTools](https://github.com/jblindsay/whitebox-tools), MIT, Rust | – | none |

**Data:** [Overture](https://overturemaps.org/download/) (mixed: read the licence per theme), OpenStreetMap (ODbL: name it, share changed data), Copernicus heights.
**90 % for 10 %:** terrain, roads and buildings for the game. That serves the project; a rival to ArcGIS does not. **Sure:** high.

# Programming tools (2.10, 3.25, 3.26, 4.9)

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Rust knowledge | **[rust-analyzer](https://github.com/rust-lang/rust-analyzer) over LSP**, MIT/Apache, run beside us | Own index for fast name search | Own refactoring | 1, 2 **and** 3 |
| Text store | **Rope: [ropey](https://github.com/cessen/ropey)**, MIT | Piece table (VS Code) | One string | own buffer; measure at 100 MB |
| Terminal | **[alacritty_terminal](https://github.com/alacritty/alacritty)**, Apache-2.0 | WezTerm's parts, MIT | – | none |
| Debugger | **lldb-dap** through DAP, for Rust and C++ | GDB's own DAP: GPL, run apart | Own | 1 |
| Sampling | **[samply](https://github.com/mstange/samply)**, MIT/Apache, Linux and Windows | Linux `perf` | Own (ours) | 3 |
| Git | **The `git` program** for writing, [gitoxide](https://github.com/GitoxideLabs/gitoxide), MIT/Apache, for reading | libgit2: GPL with a linking exception | – | – |

**Extract, inline and change signature are in rust-analyzer already.** Our own refactoring repeats years of work; keep our index for search across
languages and for agents. **Leave** Zed's editor code: GPL. **90 % for 10 %:** people will keep their editor. The reason to open ours is
agents, live scene and code side by side. Build that, not a copy. **Test:** "a week of work in it" stays the best test. **Sure:** high.
