#!/usr/bin/env python3
"""Digitiser of the two LD39200 start-up oscillograms (`brd-03` step 1): st-ld39200-datasheet p.13, Figure 23 (no Cbyp, 200 us/div) and Figure 24 (Cbyp 470 nF, 40 ms/div).

    ./run --native python3 analysis/sequencing/sim/digitise.py          # render page 13 (mutool), print the EN-to-90 % times
    ./run --native python3 analysis/sequencing/sim/digitise.py --check  # compare with the constants of parts_seq.py, write nothing

A figure is a ten-division scope graticule: the vertical grid lines are found in the render (columns whose pixels are mostly the grid grey), so the scale is read from the page, not typed.
VOUT is the blue trace, VEN the red one; time zero is the EN edge, the level of 0 % is the first traced sample and 100 % its final plateau (the mean of the last 10 % of the trace
before EN falls, for Figure 23; of the trace after 0.8 of the window, for Figure 24). The time to 90 % is read by linear interpolation between samples (+-1 pixel, 3.05 us and 0.6 ms).
"""
from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[3]
PDF = ROOT / "datasheets/files/st/ld39200.pdf"
PAGE = 13
DPI = 310
# panels in the 110 dpi page image of p.13 (x0, y0, x1, y1): Figure 23 right-middle, Figure 24 left-bottom
PANELS = {"fig23": (497, 513, 845, 800, 200e-6), "fig24": (150, 848, 497, 1130, 40e-3)}


def render() -> np.ndarray:
    with tempfile.TemporaryDirectory() as d:
        out = pathlib.Path(d) / "p.png"
        subprocess.run(["mutool", "draw", "-r", str(DPI), "-o", str(out), str(PDF), str(PAGE)], check=True, capture_output=True)
        return np.array(Image.open(out).convert("RGB")).astype(int)


def _grid(mask: np.ndarray, axis: int, frac: float):
    n = mask.sum(axis)
    idx = np.where(n > frac * mask.shape[axis])[0]
    groups, cur = [], [idx[0]]
    for i in idx[1:]:
        if i - cur[-1] <= 3:
            cur.append(i)
        else:
            groups.append(float(np.mean(cur)))
            cur = [i]
    groups.append(float(np.mean(cur)))
    return groups


def measure(page: np.ndarray, key: str) -> dict:
    x0, y0, x1, y1, tdiv = PANELS[key]
    s = DPI / 110.0
    im = page[int(y0 * s):int(y1 * s), int(x0 * s):int(x1 * s)]
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    gray = (abs(r - g) < 25) & (abs(g - b) < 30) & (r < 235) & (r > 90)
    h = im.shape[0]
    vx = _grid(gray[int(0.15 * h):int(0.85 * h)], 0, 0.15)    # vertical grid lines (column sums over the plot rows)
    # keep the ten-division run of equally spaced lines
    best = None
    for i in range(len(vx)):
        for j in range(i + 1, len(vx)):
            step = (vx[j] - vx[i]) / (j - i)
            k = sum(1 for m in range(len(vx)) if abs(vx[m] - vx[i] - round((vx[m] - vx[i]) / step) * step) < 3)
            if j - i >= 9 and (best is None or k > best[0]):
                best = (k, vx[i], step)
    k, xl, step = best
    px_per_s = step / tdiv
    red = (r > 120) & ((r - g) > 45) & ((r - b) > 40)
    blue = ((b - r) >= 30) & ((b - g) >= 12) & (r < 200)
    cols = np.where(red.sum(0) >= 100)[0]                      # the EN edge is the first column with a long vertical red run (the 'VEN' label is shorter)
    x_en = float(cols[0])
    tr = []
    for x in range(int(xl), int(xl + 10 * step)):
        ys = [y for y in range(int(0.12 * h), int(0.82 * h)) if blue[y, x] and not (x < x_en + 15 and y < 0.45 * h)]   # the 'VOUT' label sits above the trace's start
        if ys:
            tr.append((x, float(np.median(ys))))
    return {"x_en": x_en, "step": step, "px_per_s": px_per_s, "trace": tr, "xl": xl, "im_h": im.shape[0]}


def t90(m: dict, final_from: float, y0: float | None = None) -> float:
    tr = m["trace"]
    xs = [p for p in tr if p[0] >= m["x_en"]]
    base = y0 if y0 is not None else tr[0][1]       # the first traced sample is on the 0 V line (the trace's first columns under the red EN trace are not blue)
    yf = float(np.mean([p[1] for p in tr if p[0] >= m["xl"] + final_from * 10 * m["step"]][:30]))
    yt = base + 0.9 * (yf - base)
    for (xa, ya), (xb, yb) in zip(xs, xs[1:]):
        if (ya - yt) * (yb - yt) <= 0 and ya != yb:
            return (xa + (xb - xa) * (yt - ya) / (yb - ya) - m["x_en"]) / m["px_per_s"]
    raise RuntimeError("no 90 % crossing")


def main(argv=None) -> int:
    page = render()
    m23, m24 = measure(page, "fig23"), measure(page, "fig24")
    v23, v24 = t90(m23, 0.4), t90(m24, 0.8)
    print(f"Figure 23 EN to 90 %: {v23 * 1e6:.1f} us (grid {m23['step']:.2f} px/div, EN edge at x {m23['x_en']:.1f})")
    print(f"Figure 24 EN to 90 %: {v24 * 1e3:.2f} ms (grid {m24['step']:.2f} px/div, EN edge at x {m24['x_en']:.1f})")
    if argv and "--check" in argv:
        sys.path.insert(0, str(ROOT))
        from analysis.sequencing import parts_seq as P
        ok = abs(v23 - P.LD_T90_FIG23_S) < 0.10 * P.LD_T90_FIG23_S and abs(v24 - P.LD_T90_FIG24_S) < 0.10 * P.LD_T90_FIG24_S
        print("matches parts_seq.py within 10 %:", ok)
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
