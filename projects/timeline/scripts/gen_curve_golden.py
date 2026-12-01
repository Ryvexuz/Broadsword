#!/usr/bin/env python3
"""Independent curve golden. Standard library only.

Regenerate from the timeline crate root:

    python -I scripts/gen_curve_golden.py

Times are ticks. One-second pairs use span TICKS and sample i (0..1000)
at tick i * (TICKS // 1000). linear_neg uses a half-second span.
Bezier x is solved with 64 bisections, the same count as src/curve.rs.
Hermite tangents are value units per second, multiplied by the segment
duration in seconds (glTF CUBICSPLINE).
"""

import math
from pathlib import Path

TICKS = 254_016_000_000


def bezier(t, p0, p1, p2, p3):
    u = 1.0 - t
    return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3


def solve_bezier_x(x, x1, x2):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(64):
        mid = (lo + hi) / 2.0
        if bezier(mid, 0.0, x1, x2, 1.0) < x:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def hermite(u, p0, p1, m0, m1):
    u2 = u * u
    u3 = u2 * u
    return (
        (2 * u3 - 3 * u2 + 1) * p0
        + (u3 - 2 * u2 + u) * m0
        + (-2 * u3 + 3 * u2) * p1
        + (u3 - u2) * m1
    )


def value(kind, i):
    if kind == "linear_neg":
        time = i * ((TICKS // 2) // 1000)
        span = TICKS // 2
        u = float(time) / float(span)
        return -2.0 + 6.0 * u
    time = i * (TICKS // 1000)
    span = TICKS
    u = float(time) / float(span)
    if kind == "linear":
        return 10.0 * u
    if kind == "step":
        return 3.0 if time < TICKS else 9.0
    if kind == "bezier":
        s = solve_bezier_x(u, 0.25, 0.75)
        y = bezier(s, 0.0, 0.1, 1.2, 1.0)
        return y
    if kind == "hermite":
        dt = float(span) / float(TICKS)
        return hermite(u, 0.0, 1.0, 4.0 * dt, -2.0 * dt)
    raise SystemExit("unknown kind")


def main():
    out = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "curve_golden.csv"
    lines = ["pair,i,value"]
    for kind in ("linear", "step", "bezier", "hermite", "linear_neg"):
        for i in range(1001):
            lines.append(f"{kind},{i},{value(kind, i):.17g}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {out} ({len(lines) - 1} rows)")


if __name__ == "__main__":
    main()
