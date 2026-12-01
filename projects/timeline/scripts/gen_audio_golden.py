#!/usr/bin/env python3
"""Independent audio golden. Standard library only.

    python -I scripts/gen_audio_golden.py

48_000 Hz, 48_000 little-endian f32 samples.
Track A: 1000 Hz, amplitude 0.5, samples [0, 48000), fade in 128, fade out 256.
Track B: 440 Hz, amplitude 0.25, samples [12000, 40000), fade in 64, fade out 64.
k is the index inside the clip (source offset 0). Fade gain is 0 at the
first sample of a fade-in. The two tracks are summed, then cast to float32.
"""

import math
import struct
from pathlib import Path

RATE = 48000
N = 48000


def fade(inside, length, fade_in, fade_out):
    g = 1.0
    if fade_in > 0 and inside < fade_in:
        g *= inside / fade_in
    if fade_out > 0 and inside >= length - fade_out:
        g *= (length - inside) / fade_out
    return g


def tone(freq, amp, k):
    return amp * math.sin(2.0 * math.pi * freq * k / RATE)


def mix(i):
    acc = 0.0
    if 0 <= i < 48000:
        acc += tone(1000.0, 0.5, i) * fade(i, 48000, 128, 256)
    if 12000 <= i < 40000:
        k = i - 12000
        acc += tone(440.0, 0.25, k) * fade(k, 28000, 64, 64)
    return acc


def main():
    out = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "audio_golden.bin"
    buf = bytearray()
    for i in range(N):
        buf += struct.pack("<f", mix(i))
    out.write_bytes(buf)
    print(f"wrote {out} ({len(buf)} bytes)")


if __name__ == "__main__":
    main()
