# Phase 8: sound

Written 2026-12-25. Part of [METHODS.md](METHODS.md). Licences and dates read on GitHub that day. "Second hand" means I
saw it only in a search summary.

## Verdict

| Node | Judged | The one thing to do |
|---|---|---|
| 1.10 Device | Right for playing, not for recording | A second way in: PipeWire and WASAPI direct |
| 2.7 Sound engine, plugins | Right but unfinished; **plugins run inside our process** | Host in a second process; VST3 is now MIT |
| 3.18 DAW | Right but unfinished | Work ahead of time on all cores; time stretching |
| 4.7 Audio Studio | – | Edit, mix and piano roll views |

**News that changes the plan: the VST3 kit is under the MIT licence since version 3.8**
([its readme](https://raw.githubusercontent.com/steinbergmedia/vst3sdk/master/README.md)). Before, it was GPL or a contract.
ASIO did not follow: it is [GPLv3 or Steinberg's own contract](https://librearts.org/2025/11/steinberg-relicenses-vst3-and-asio/).

# 1.10 Sound device

**The best product.** On Windows, music programs use ASIO drivers of the maker of the box. On Linux, JACK or PipeWire.
**Ours** plays through SDL3. SDL is made for games: it chooses the buffer itself and has no ASIO.

| Rank | Method | Who uses it | Delay | Fits | Work |
|---|---|---|---|---|---|
| 1 | **[cpal](https://github.com/RustAudio/cpal) 0.18 for the studio, SDL3 stays for the game** | Rust audio programs | PipeWire, JACK, ALSA; WASAPI; ASIO as an option | Apache-2.0, Rust, active | S |
| 2 | Own thin code on PipeWire and WASAPI exclusive | – | The least that the system allows | Yes | M, if 1 fails the test |
| 3 | [miniaudio](https://github.com/mackron/miniaudio) | Games, tools | WASAPI exclusive, JACK, ALSA; no PipeWire and no ASIO in its list | Public domain or MIT-0, one C file | S |

JUCE is **AGPL or paid** ([forum of the maker](https://forum.juce.com/t/juce-9-no-pricing-or-eula-changes/69000), second hand): no.

**What delay is possible?** 128 samples at 48,000 are 2.7 ms; a round trip has at least two of them plus the converters.
One user measured 7 to 8 ms with a cheap USB box at 128 (second hand). So under 10 ms is reachable with 64 to 128 samples, a
real sound box, and a thread with real-time rights. With the laptop's own sound chip, maybe not. PipeWire's "Pro Audio"
profile is said to equal JACK (second hand).
**Windows:** Microsoft builds a free USB driver with ASIO into Windows; its page still says
["no public release"](https://raw.githubusercontent.com/microsoft/low-latency-audio/main/README.md). Until then WASAPI
exclusive. **ASIO needs a signed contract with Steinberg: Lazlo decides.** MIDI: [midir](https://github.com/Boddlnagg/midir), MIT, Rust, active.
**Test:** a cable from output to input, an impulse, count the samples; then an hour with a drop-out counter.
**Sure:** high; **would change my mind:** cpal's callbacks being uneven on PipeWire.

# 2.7 Sound engine and plugins

**The best product.** REAPER works out tracks
[slightly ahead of time, out of order, on all cores](https://www.soundonsound.com/techniques/running-multiple-plug-ins);
only what is being recorded goes the short way. Its default is 200 ms ahead (second hand).
**Ours** has the graph, delay compensation, filters, spectra and a CLAP host, all in our process.

| Rank | Where a plugin runs | Who uses it | Safety | Cost | Work |
|---|---|---|---|---|---|
| 1 | **A second process for all plugins, sound through shared memory, one hand-over per block; plugins being recorded through may be moved inside** | Bitwig offers such choices (second hand) | A crash costs the sound for a second, never the song | Two switches of process per block | M |
| 2 | One process per plugin | Bitwig's strictest mode (second hand) | Best | Many switches. Ardour's makers: [does not scale to 100 tracks at 5 ms](https://ardour.org/plugins-in-process.html) | S after 1 |
| 3 | Inside our process (ours) | Ardour, most others | One bad plugin ends the program | None | have it |

**Why 1.** Ardour's argument is about a switch per plugin. One helper process with the whole plugin graph has two switches
in total. And with work done ahead (200 ms) the switch cost no longer matters. We already have out-of-process plugins in node 0.7: same idea.

| Rank | Plugin format | Licence | Note |
|---|---|---|---|
| 1 | **CLAP** ([kit](https://github.com/free-audio/clap)) | MIT | Clean C, thread rules written down. Have it. [clack](https://github.com/prokopyl/clack) (MIT/Apache) is a safe Rust host; its author says things may still change |
| 2 | **VST3** ([kit](https://github.com/steinbergmedia/vst3sdk) 3.8.1) | **MIT** | Most plugins that people own. C++ interfaces; write a small C layer around it |
| 3 | [LV2](https://github.com/lv2/lv2) | ISC | Only for Linux fans: later |

Leave VST2: its kit is no longer licensed. Windows plugins on Linux go through yabridge, which is GPL: users may install
it themselves; we ship nothing.
**No allocation while playing:** run tests with an allocator that stops the program when called on the sound thread.
**Good free parts:** [Airwindows](https://github.com/airwindows/airwindows) (MIT, hundreds of effects),
[Mutable Instruments](https://github.com/pichenettes/eurorack) (MIT, synth voices), [Faust](https://github.com/grame-cncm/faust) for own effects.
**Test:** free CLAP and VST3 plugins, an hour each, compared with REAPER's render. Mind their licences: run, never ship.
**Sure:** high.

# 3.18 DAW

| Rank | Time stretching | Licence | Quality | Work |
|---|---|---|---|---|
| 1 | **[Signalsmith Stretch](https://github.com/Signalsmith-Audio/signalsmith-stretch)** 1.4 (2026-09) | MIT, header-only C++ | Its author: [best between 0.75 and 1.5 times](https://raw.githubusercontent.com/Signalsmith-Audio/signalsmith-stretch/main/README.md); large pitch changes are fine | S |
| 2 | [Bungee](https://github.com/bungee-audio-stretch/bungee) 2.4 (2026-12) | MPL-2.0 | Fast; also backwards and standing still: good for scrubbing | S |
| 3 | Rubber Band | **GPL or paid: no** without a contract | Known as the best open one | – |

The paid élastique is what the big programs use. The only comparison I found is
[by Bungee's own maker](https://bungee.parabolaresearch.com/compare): **listen yourselves.** Put both free ones behind one switch.

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Playing many tracks | **Ahead of time on all cores, live tracks apart** | One block at a time, cores wait for each other | One thread | 2 or 3 |
| Loudness | **EBU R128 meter** (have it in the editor) | – | – | 1 |
| Instruments | **[sfizz](https://github.com/sfztools/sfizz)** (BSD-2) with SFZ files | FluidSynth, LGPL-2.1, dynamic | Own synth from Mutable's parts | none |
| Sounds to ship | **[VSCO 2 Community](https://versilian-studios.com/vsco-community/)**: a whole orchestra, **CC0** | Own recordings | – | none |
| Takes | **List of takes per clip, choose pieces, fade between** | – | – | started |
| Automation | Ours, exact to the sample | – | – | 1 |

**What is hard:** delay compensation while recording: shift the take back by the measured round trip, never by what the
driver says. **90 % for 10 %:** no notation, no video in the first version, no surround.
**Test:** a song with 40 tracks played for an hour at 128 samples; export twice, same bytes; null test against REAPER.
**Songs:** [Cambridge-MT](https://cambridge-mt.com/rs2/bkg) offers many for practice (second hand); no clear licence found, so do not ship them.

# 4.7 Audio Studio

Three views on one session: arrange, mix, piano roll. The meters and waves should be drawn on the GPU from ready-made
minimum/maximum pyramids (one value pair per 256 samples, then halved again): then length does not matter. **Sure:** high.
