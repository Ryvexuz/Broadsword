# Timeline format

Text, `\n` line ends only, no blank lines. The first three records are required, in this order:

```
timeline-format 1
timebase 254016000000
fps <num> <den>
```

`timebase` must be 254016000000. That is [`TICKS_PER_SECOND`](../src/time.rs): one second in ticks. It divides 24, 25, 30, 50, 60, 24000/1001, 30000/1001 and 60000/1001 frames per second, and 44100 and 48000 samples per second. Any other rate is an error. Times in the file are integer tick counts. Values are fixed-point decimals with no exponent. `-0` is written as `0`.

Then, for each track, its clips and then its keys:

```
track <id> <kind> <name> <rate_num> <rate_den>
clip <track> <start> <len> <source> <source_offset> <source_len> <fade_in> <fade_out> <name>
key <track> <channel> <target> <time> <value> <interp> <handles>
```

Version 2 appends `<gain>` to each clip. Version 1 loads gain as 1. Writing version 1 when any gain is not 1 is `NeedsVersion2`. `migrate_v1_to_v2` parses version 1 and writes version 2 with gain 1.

`kind` is `animation`, `audio` or `video`, or another token a later mode registers. `interp` is `step`, `linear`, `bezier` or `hermite`. Handles are `-`, `bezier:x1,y1,x2,y2` (x in `[0, 1]`), or `hermite:in,out` (value units per second).

Names and sources are one token: no spaces, no backslash, no control characters. A `\` in a target is `BadName`. A `\r` anywhere is `Control`.

Clips on one track use half-open ranges `[start, start+len)` and must not overlap. `source_offset + len` must be `<= source_len`. Keys in a channel must be strictly increasing in time.

## Rounding

Audio clip edges use round-half-down on the track's sample rate (`Time::round_half_down_units`). With remainder `r` in `[0, ticks_per_sample)`, `2r > ticks_per_sample` rounds away from -infinity and `2r <= ticks_per_sample` stays at the lower index. An exact half stays down. The clip covers samples `start_index <= s < end_index`.

Video frame choice: the source frame whose half-open interval contains the timeline tick. A tick on a boundary belongs to the later frame, which is integer division of the source position by the source frame length. The source position is `source_offset + (tick - clip.start)`.

## Errors

`MissingHeader`, `UnknownVersion`, `Truncated`, `BadColumn`, `BadNumber`, `NonFinite`, `BadName`, `MissingTrack`, `BadRate`, `BadTimebase`, `InconsistentChannel`, `UnknownRecord`, `BadRecord`, `BadInterp`, `BadHandles`, `OutOfOrder`, `Overlap`, `Control`, `NeedsVersion2`. A bad file returns `Err` and no timeline.
