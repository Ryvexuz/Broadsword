# Phase 4: window, vector pictures, text, interface

Written 2026-12-25. Part of [METHODS.md](METHODS.md). Licences and dates read on GitHub that day. "Work" as before.

## Verdict

| Node | Judged | The one thing to do |
|---|---|---|
| 1.1 Window and input | Right on Linux; **two code paths** | SDL3 on Windows too |
| 1.3 Vector pictures | **Should be a library** | Try Vello CPU and GPU against ours |
| 1.4 Text | Right, but on an archived part | HarfRust; colour emoji |
| 1.5, 5.4 Interface | Right | Move old screens to `platform/ui`, drop `editor-shell` |
| 1.6 Properties | Right | Use it everywhere |

# 1.1 Window and input

| Rank | Method | Who uses it | Quality | Fits | Work |
|---|---|---|---|---|---|
| 1 | **SDL3 on both systems** | Very many games. [Zlib, 3.5.2 of 2026-12-19](https://github.com/libsdl-org/SDL) | Controllers, vibration, pen, touch, text entry, drag and drop | Yes, C | M |
| 2 | [winit](https://github.com/rust-windowing/winit), Apache-2.0, 0.31 still in beta | Bevy, egui | Windows good; controllers need another library; pen young | Yes, Rust | M |
| 3 | Own Win32 code (ours on Windows) | – | What we wrote | Every new thing twice | – |

**Ours is 1 on Linux and 3 on Windows.** Two paths mean each fault is found twice, and nobody here has Windows with a
real card to look. Move Windows to SDL3 and keep our Win32 code only for pen data that SDL lacks. Load SDL
dynamically as now. **Test:** SDL's own test programs, then ours, on both. **Needs a person:** real tablet.
**Sure:** high.

# 1.3 2D vector renderer

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **[Vello CPU](https://raw.githubusercontent.com/linebender/vello/main/README.md)** now, **Vello GPU** when ripe | Linebender; Skia's source server mirrors it | Both share one design. Makers: CPU version is the riper one; GPU version has a wgpu backend and needs no compute | Multi-threaded, SIMD | MIT/Apache, Rust, v0.12 of 2026-12 | M |
| 2 | Skia | Chrome, Android, Flutter | The measure of all | Large C++ build, own GPU backends beside wgpu | BSD-3 | L |
| 3 | Own renderer (ours) | – | Exact, small | Filters, GPU text, SVG parts still to write | Yes | L to reach parity |

For SVG files: [resvg](https://github.com/linebender/resvg) (MIT/Apache, very active) covers static SVG with filters and
brings its own large test set. **Ours is 3.** The missing list of this node (filters, SVG parts, GPU text) is what 1 and
resvg already have. Keep our scene format and put Vello behind it; keep ours as the exact reference for tests.
[ThorVG](https://github.com/thorvg/thorvg) (MIT, active) is the choice if we want Lottie files.
**I found no fair speed table of 2026 between Vello and Skia**, so measure: our SVG set, three renderers.
**Sure:** medium-high. **Would change my mind:** Vello GPU missing layers with masks and blend modes we need.

# 1.4 Text and fonts

| Rank | Method | Who uses it | Quality | Fits | Work |
|---|---|---|---|---|---|
| 1 | **[HarfRust](https://raw.githubusercontent.com/harfbuzz/harfrust/main/README.md) + [fontations](https://github.com/googlefonts/fontations)**, our own layout above | HarfBuzz's own group; Google Fonts | HarfBuzz's shaping, variable fonts, colour | MIT / Apache, active | S–M |
| 2 | [Parley](https://github.com/linebender/parley) for layout too | Linebender | Line breaking, editing, mixed styles | MIT/Apache, active | M |
| 3 | rustybuzz + ttf-parser (ours) | – | Good today, **[archived](https://github.com/harfbuzz/rustybuzz)** | Will miss new Unicode | none |

Emoji: [Noto Color Emoji](https://github.com/googlefonts/noto-emoji), fonts under OFL, Unicode 18 since 2026-09. The
newer COLRv1 form is vector and smaller than pictures. Wide coverage: Noto fonts, per script, taken as needed from the
system first; all of them together would swell the download (my estimate, not measured). **Test:** HarfBuzz's public shaping tests. **Sure:** high.

# 1.5 and 5.4 Interface and studio shell

egui is decided, and `platform/ui` on top has what this node asks for: tree, table, docking, floating windows, screen
readers. So: how to do it best.

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Speed | **Draw only when something changes; lists lay out only what is in view.** egui's makers warn of long scroll areas ([README](https://raw.githubusercontent.com/emilk/egui/main/README.md)) and name 1–2 ms per frame as usual | Cache parts as pictures | Retained toolkit | 1 |
| Look | **One theme in tokens, icons on whole pixels, real fonts** | Per screen | System look | 1 |
| Two shells | **All studios on `platform/ui`** | Both kept | – | 2: `editor-shell` with its own painter still exists. Remove when the last screen has moved |
| Screen readers | [AccessKit](https://github.com/AccessKit/accesskit), MIT/Apache | – | – | 1 |

If egui ever fails us: [Slint](https://github.com/slint-ui/slint) is GPL, royalty-free with conditions, or paid, so
Lazlo would have to choose; Zed's GPUI and [iced](https://github.com/iced-rs/iced) (MIT) are the free ones. I see no
reason to leave. **DaVinci's lesson** (5.4): few pages in the order of work, the same panels at the same place, and
one key to go to each. Eleven modes are many; group them: Game, Art, Film, Sound, Engineering, Code.
**Test:** 60 frames a second with a table of 100,000 rows and a 3D view; all by keyboard. **Sure:** high.

# 1.6 Reflection and properties

| Rank | Method | Who uses it | Quality | Work |
|---|---|---|---|---|
| 1 | **Our derive macros and registry**, drives panels, files, scripts, undo | As Unreal's property system | One truth | S per screen |
| 2 | [bevy_reflect](https://github.com/bevyengine/bevy) (MIT/Apache) | Bevy | Similar, more types | M to switch, no gain |
| 3 | serde and hand-written panels | Most Rust tools | Drifts apart | – |

**Ours is 1.** What makes such panels good: ranges, units, groups, a name that differs from the field's, "advanced"
hidden, and an override mark against the prefab. Add those as attributes, then count the hand-written panels down to
zero. **Sure:** high.
