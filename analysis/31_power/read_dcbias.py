"""ana-01 step 2: read the DC-bias curve of the Samsung CL21A106KAYNNN one-page sheet into dcbias_cl21a106.csv.

The sheet (`samsung-cl21a106kaynnne-sheet`, datasheets/files/samsung/cl21a106kaynnne.pdf, gitignored) shows the
change of capacitance against DC voltage as a drawn curve, 1 kHz, 1 Vrms, 25 C, with no table. This reads the red
curve from a 400 dpi render of the page: the axes are calibrated on the grid lines (x: 0, 10, 20 V; y: 0, -20,
-40, -60, -80, -100 %), the curve's pixels are found by colour, and the change is taken every 0.5 V. Reading
error about +-2 % of nominal (line width 4 px = 0.9 % and calibration). Run once; the CSV is committed so the
models and tests do not need the PDF.

Run: ./run --native python3 analysis/31_power/read_dcbias.py PATH_TO_cl21a106kaynnne.pdf
(needs pdftoppm and numpy and PIL; the PDF is untrusted input: this only reads pixels from it).
"""
import pathlib
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "dcbias_cl21a106.csv"
DPI = 400
# panel of the page at 400 dpi (x, y, w, h), found on the 90 dpi render
CROP = (400, 2180, 1150, 880)


def main(pdf):
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-r", str(DPI), "-png", "-x", str(CROP[0]), "-y", str(CROP[1]),
                        "-W", str(CROP[2]), "-H", str(CROP[3]), pdf, f"{d}/p"], check=True)
        img = np.asarray(Image.open(f"{d}/p-1.png").convert("RGB")).astype(int)
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    red = (r > 200) & (g < 90) & (b < 90)
    dark = (r < 190) & (abs(r - g) < 12) & (abs(r - b) < 12)          # grey grid lines and axes
    # vertical grid lines (x = 0, 10, 20 V): columns with a long dark run
    cols = np.where(dark[100:700, :].sum(axis=0) > 450)[0]
    rows = np.where(dark[:, 220:1090].sum(axis=1) > 800)[0]

    def groups(idx):
        out, cur = [], [idx[0]]
        for i in idx[1:]:
            if i - cur[-1] <= 2:
                cur.append(i)
            else:
                out.append(np.mean(cur))
                cur = [i]
        out.append(np.mean(cur))
        return out
    gx, gy = groups(cols), groups(rows)
    # gx: x=0 (axis), 10, 20, 30(?) ; gy: +20 (top), 0, -20, -40, -60, -80, -100
    x0, x10 = gx[0], gx[1]
    y100 = gy[-1]                                # the -100 % axis; a 20 % step is the spacing of the last two
    y0 = y100 - 5 * (gy[-1] - gy[-2])
    sx = (x10 - x0) / 10.0
    sy = (y100 - y0) / 100.0
    ys, xs = np.where(red)
    rows_out = []
    for v in np.arange(0.0, 25.01, 0.5):
        px = x0 + v * sx
        sel = np.abs(xs - px) < 2
        if not sel.any():
            continue
        py = ys[sel].mean()
        rows_out.append((v, min(0.0, -(py - y0) / sy)))      # the curve starts at 0 %; clamp the line width
    OUT.write_text("dc_volts,delta_c_percent\n" + "".join(f"{v:.1f},{c:.1f}\n" for v, c in rows_out))
    print(f"wrote {OUT} ({len(rows_out)} points); grid x {gx}, y {gy}")


if __name__ == "__main__":
    main(sys.argv[1])
