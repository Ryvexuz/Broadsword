# Phase 7: time, video, colour, effects

Written 2026-12-25. Part of [METHODS.md](METHODS.md). Licences and dates read on GitHub that day. "Second hand" means I
saw it only in a search summary.

## Verdict

| Node | Judged | The one thing to do |
|---|---|---|
| 1.8 Timeline | Right; the cuts exist twice | One edit engine: slip, slide and ripple live in the NLE, not in the timeline crate |
| 1.9 Media | Right order of codecs, no 10-bit | **10-bit first; frames stay on the GPU** |
| 1.11 Colour | Right judge, loose picture | Exact shader instead of a table |
| 3.15 Compositor | **Right nodes, wrong place** | **Graph on the GPU, joined into few shaders** |
| 3.16 Editing | Right but unfinished | A player with a queue and sound as clock |
| 3.17 Motion graphics | Right but unfinished | Draw through the text and vector engine of phase 4 |
| 4.6 Media Studio | – | One graph for all pages |

**The main finding.** Compositor, grading, titles and the picture editor need the same machine: a graph of picture steps,
compiled to shaders, run only where something shows. Photoshop's new core is that ([phase 5](PHASE5.md#21-raster-image-engine)).
**Build it once.** Ours has a picture engine on the GPU, a compositor on the processor, and a grade of its own.

# 1.8 Timeline

| Rank | Method | Who uses it | Quality | Fits | Work |
|---|---|---|---|---|---|
| 1 | **Small atomic edits that can be undone (ours), all tools built from them** | Usual design in editors | Safe | Yes | S: move the NLE's slip, slide, ripple, insert, overwrite down |
| 2 | Take [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) as the model in memory | Film tools | Exchange for free, has edit algorithms | Apache-2.0, C++, 0.18 | M |
| 3 | Everything is a node graph | Fusion | Flexible, hard to cut in | Yes | L |

Use 1, and OTIO only as a **file**: Premiere reads and writes it
([Adobe](https://community.adobe.com/announcements-732/now-released-otio-import-and-export-311699)) and so does Resolve
([guide](https://www.remotion.dev/docs/export-opentimeline)). It is JSON, so no library is needed. Time must be whole
numbers over a rate, never floats: 29.97 drifts otherwise. Nested sequences: a clip whose source is a sequence.
**Sure:** high.

# 1.9 Media in and out

**The best product.** FFmpeg 9.1 (2026-11). It now has
[ProRes, FFV1 and APV written as Vulkan compute](https://ffmpeg.org/index.html): editing formats at speed on any card
with Vulkan 1.3. **Ours** calls FFmpeg (LGPL, dynamic) for free formats, and the system's or card's chips for H.264 and HEVC.
That order is right, for patents and for speed.

| Rank | Way of a frame to the screen | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|
| 1 | **Decoded by the chip, handed over without copying** (VA-API → DMA-BUF → Vulkan texture; Windows: D3D12 texture) | Same | Nothing is copied; for us this is the difference between one and several 4K streams | wgpu 30 can wrap foreign and two-plane textures; **wgpu 31 adds the clean hand-over of ownership on Vulkan** ([changelog](https://raw.githubusercontent.com/gfx-rs/wgpu/trunk/CHANGELOG.md)) | L |
| 2 | Decoded by the chip, copied through memory (ours) | Same | A 4K 10-bit frame is 25 MB; at 60 a second 1.5 GB/s each way (my arithmetic) | Yes | have it |
| 3 | Decoded on processor threads | Same | Fine for 1080p and for editing formats | Yes | have it |

**Do 10-bit before 1.** I found P010 and wide colour nowhere in our reading path; without it HDR and log footage look banded.
Colour from YUV must be done in our own shader, in float, with the tags of the file.

| Format | Advice |
|---|---|
| H.264, HEVC | Chips only, as decided. The last US patents of H.264 are guessed to end about 2027, HEVC after 2030 (second hand, sources differ) |
| AV1 | [SVT-AV1](https://gitlab.com/AOMediaCodec/SVT-AV1) for files, chip for live. BSD-3-Clear with a [separate free patent licence](https://gitlab.com/AOMediaCodec/SVT-AV1/-/raw/master/PATENTS.md) of its makers, 4.3 of 2026-12. An outside patent pool (Sisvel) asks for money all the same (second hand) |
| ProRes | FFmpeg reads and writes it. [Apple warns against that and wants a contract](https://support.apple.com/en-us/118584); [Khronos calls it needed in practice](https://www.khronos.org/blog/video-encoding-and-decoding-with-vulkan-compute-shaders-in-ffmpeg). **Lazlo decides**; reading is the smaller risk |
| Own files between steps | FFV1 (lossless) and EXR: free |
| Subtitles | [libass](https://github.com/libass/libass), ISC licence |

**Test:** files of every sort against `ffmpeg` frame by frame; the same file in another player; HDR marks with `ffprobe`.
**Sure:** high; medium for Linux drivers, where each vendor lays pictures out in its own way.

# 1.11 Colour

**The best product.** OpenColorIO 2.6 (2026-10), BSD-3. We have it as judge, and draw through a table of 65³ with an
allowed error of 2 steps. The roadmap asks for 1.

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **OCIO's own shader text, turned to our shaders by naga** | Nuke, Blender, Maya use OCIO's shaders | As exact as OCIO's own GPU path | Some hundred instructions for ACES 2.0; fine for one picture | OCIO writes [GLSL for Vulkan, no WGSL](https://raw.githubusercontent.com/AcademySoftwareFoundation/OpenColorIO/main/include/OpenColorIO/OpenColorTypes.h); naga reads [GLSL 440+ with Vulkan rules](https://docs.rs/crate/naga/latest) | M |
| 2 | Table 65³ with a good curve before it (ours) | Games | 2 steps off at worst | One read | Yes | have it |
| 3 | Write each transform ourselves | – | Exact, but endless | – | Yes | L |

Use 1 in the studios, keep 2 in the game. **Try first (one day):** whether naga accepts OCIO's text as it is; I did not
test it, and textures joined with samplers may need rewriting. A cheaper step: tetrahedral instead of trilinear reading
of the table; it lies closer to the truth, above all on the grey line. **Test:** our 12 patches plus 10,000 random colours.

# 3.15 Compositor and grading

**The best product.** Nuke for graphs, Resolve for grading. Both work in 32-bit float; Resolve on the GPU
throughout. Neither maker writes about its inner design. What is known: Resolve
[keeps finished pieces on disk when the card is too slow](https://mixinglight.com/color-grading-tutorials/smart-render-cache-davinci-resolve-11) (second hand).

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Graph on the GPU; neighbouring per-pixel steps joined into one shader; only the needed rectangle; results kept by hash** | Photoshop's new core in idea | Half or full float | One 4K half-float picture = 66 MB. At 24 pictures a second each full pass moves about 3 GB/s there and back (my arithmetic). **So joining is what makes 4K possible on our card** | Yes | L |
| 2 | One GPU pass per node | Blender's compositor | Same | Ten nodes ≈ 30 GB/s: a large part of our memory's speed | Yes | M, first step to 1 |
| 3 | Tiles on processor threads (ours) | Natron, classic Nuke | The reference | Slow at 4K | Yes | have it, keep as judge |

Our tiles, cycle guard and "changed nodes only" are good and stay. **Trap:** Blender's manual warns that the
[driver resets when one step takes over 2 seconds](https://docs.blender.org/manual/en/4.5/compositing/limitations.html)
(second hand) and that the window stutters meanwhile: cut slow steps into tiles.

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Grade | **OCIO's primary, curve and hue nodes: live values, in every tool the same** | Own wheels (ours) | Tables from others (`.cube`) | 2 and 3 |
| Camera from footage | **[COLMAP](https://github.com/colmap/colmap)**, BSD; the fast GLOMAP way is now part of it | [ViPE](https://github.com/nv-tlabs/vipe), Apache-2.0 code: also with moving people; needs CUDA; its models have own licences | libmv: MIT, stopped in 2014 | none |
| Follow a flat patch | **Ours (correlation + homography)** | OpenCV 5, Apache-2.0 | – | 1 |
| Follow points | **[TAPNext, TAPIR](https://github.com/google-deepmind/tapnet)**, Apache-2.0 code, separate CC-BY part | Ours | CoTracker3: non-commercial, **no** | 2 |
| Cut out a person | **[BiRefNet](https://github.com/ZhengPeng7/BiRefNet)**, MIT, active | [SAM 2](https://github.com/facebookresearch/sam2), Apache-2.0: click, then follow | SAM 3: own licence of Meta with limits | none; roto by hand |
| Green screen | Ours is the right kind | – | – | 1 |

Learned models run beside the program and only write masks that a person can edit. [ONNX Runtime](https://github.com/microsoft/onnxruntime) (MIT) has had a WebGPU
add-on since 2026-11: maybe the way to run them on our card without CUDA. Not tested.
**Test for the camera:** a scene from our own path tracer with a known camera: exact truth, no licence question.
**Sure:** high.

# 3.16 Editing

**The best product.** Resolve 21 (2026) and Premiere. Resolve 21.1 lets AI programs drive it
([news](https://www.newsshooter.com/2026/09/07/blackmagic-design-davinci-resolve-21-1/)); our command layer is well placed for that.

| Rank | Playback | Who uses it | Quality | Work |
|---|---|---|---|---|
| 1 | **Sound is the clock; decoders run ahead; finished pictures wait in a queue; a late picture is dropped, never sound** | Browsers, open editors | Smooth | M |
| 2 | 1 + finished pieces on disk where the card is too slow | Resolve's smart cache | Plays anything | S after 1 |
| 3 | [MLT](https://github.com/mltframework/mlt) (LGPL-2.1, 7.42) or GStreamer's editing library | Shotcut, Kdenlive; Pitivi | Ready, but own effects and colour do not fit in | M |

**Why 1.** Preview and export must use one path, or they differ. Seeking: keep an index of key pictures per file, and
decode from the nearest one. Small copies (proxies) at 1080p: ours exist. Multicam: one clip with several sources and a
shared clock, matched by sound. **Exchange:** OTIO, EDL (have it), FCP7 XML in this order; AAF last, since free readers are
in Python only. **Test:** ten minutes with a counter burned into each picture; none missing, none double. **Sure:** high.

# 3.17 Motion graphics

**The best product.** After Effects. 2026 it got [focus blur in its GPU 3D renderer; motion blur there was still
missing](https://www.cgchannel.com/2026/06/adobe-releases-after-effects-26-3/) in June. It draws several pictures at once on many cores.

| Rank | Method | Who uses it | Quality | Fits | Work |
|---|---|---|---|---|---|
| 1 | **Own layers and keys (ours), drawn with Vello, joined by the graph of 3.15** | After Effects' model | Editable | Yes | M |
| 2 | Lottie files in and out: [velato](https://github.com/linebender/velato) (MIT/Apache, Rust, on Vello) or [ThorVG](https://github.com/thorvg/thorvg) (MIT, 1.1) | The web | Subset of After Effects | Yes | S, good for game menus too |
| 3 | [Rive's runtime](https://github.com/rive-app/rive-runtime) (MIT) | Apps, games | Live, reacts to input; made in Rive's paid editor | C++ | M |

Expressions: ours is a small language of its own. **Use Luau instead**: we have it, it is fast and safe, and people learn one
language only. 3D layers: use our renderer with a flat card per layer. Motion blur: average 8 to 16 moments, or stretch
along the motion in a shader. **Test:** a Lottie file set against another player. **Sure:** high.

# 4.6 Media Studio

One project, one graph, one export; pages are only views. Order: player → 10-bit → GPU graph → grading page → titles → multicam.
**90 % for 10 %:** leave out the cut page, cloud, noise reduction by AI and camera raw of single makers. Blackmagic's raw
kit is free to load, but I could not read its terms.
