#!/usr/bin/env python3
"""Independent animation golden. Standard library only.

    python -I scripts/gen_anim_golden.py

150 frames at 30 fps (frame f starts at tick f * TICKS / 30), clip local
time equal to that tick (clip starts at 0, source offset 0).

Channels:
  car/body/position_y   linear  0 -> 2 over 5 seconds
  car/wheel_fl/rotation_y  step  0 until 2 seconds, then 10 until 5 seconds
  car/body/scale_x      hermite 1 -> 3 over 5 seconds, out-tangent 0.5, in-tangent 0
"""

from pathlib import Path

TICKS = 254_016_000_000
PER = TICKS // 30
FIVE = 5 * TICKS
TWO = 2 * TICKS


def hermite(u, p0, p1, m0, m1):
    u2 = u * u
    u3 = u2 * u
    return (
        (2 * u3 - 3 * u2 + 1) * p0
        + (u3 - 2 * u2 + u) * m0
        + (-2 * u3 + 3 * u2) * p1
        + (u3 - u2) * m1
    )


def channels(frame):
    t = frame * PER
    pos = 2.0 * float(t) / float(FIVE)
    if t < TWO:
        rot = 0.0
    elif t < FIVE:
        rot = 10.0
    else:
        rot = 40.0
    u = float(t) / float(FIVE)
    dt = float(FIVE) / float(TICKS)
    scale = hermite(u, 1.0, 3.0, 0.5 * dt, 0.0 * dt)
    return [
        ("car/body/position_y", pos),
        ("car/wheel_fl/rotation_y", rot),
        ("car/body/scale_x", scale),
    ]


def main():
    out = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "anim_golden.csv"
    lines = ["frame,target,value"]
    for frame in range(150):
        for target, value in channels(frame):
            lines.append(f"{frame},{target},{value:.17g}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {out} ({len(lines) - 1} rows)")


if __name__ == "__main__":
    main()
