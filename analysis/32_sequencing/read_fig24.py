"""ana-02 step 2: read Figure 24 of st-ld39200-datasheet (enable start-up, Cbyp = 470 nF) into ld39200_fig24.csv.

The figure (page 13, bottom left) is an oscilloscope capture: VIN 3.7 V, VOUT 3.3 V, VEN 0 to 2 V, IOUT 100 mA,
CIN = COUT = 10 uF, CBYP = 470 nF. Its footer reads "M 40.0ms 25.0kS/s, 40.0us/pt": 10 horizontal divisions of 40 ms,
so 84 px per division on a 400 dpi render is 40 ms (the sample interval 40 us times the 10 000 points of the record
gives the same 400 ms span). The vertical scale is calibrated on the red VEN trace (0 V and 2 V) and the final level
of the blue VOUT trace is checked against 3.3 V. Reading error: about +-1 px in each axis (+-0.5 ms, +-6 mV) and the
width of the trace (3 px).

Run once; the CSV is committed so the models and tests do not need the PDF:
    ./run --native python3 analysis/32_sequencing/read_fig24.py PATH_TO_ld39200.pdf
(needs pdftoppm, numpy and PIL; the PDF is untrusted input: this only reads pixels from it).
"""
import pathlib
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "ld39200_fig24.csv"
CROP = (580, 3150, 1300, 1000)           # x, y, w, h at 400 dpi, page 13, found on the 100 dpi render
PX_PER_DIV, MS_PER_DIV = 84.0, 40.0
VEN_HIGH = 2.0                            # the caption: VEN from 0 to 2 V
VOUT_FINAL = 3.3


def main(pdf):
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["pdftoppm", "-r", "400", "-png", "-f", "13", "-l", "13", "-x", str(CROP[0]), "-y", str(CROP[1]),
                        "-W", str(CROP[2]), "-H", str(CROP[3]), pdf, f"{d}/p"], check=True)
        img = np.asarray(Image.open(next(pathlib.Path(d).glob("p-*.png"))).convert("RGB")).astype(int)
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    red = (r > 190) & (r - g > 50) & (r - b > 40)
    blue = (b - r >= 25) & (r < 215) & (b >= g) & (b > 150)
    # VEN: low level left of the edge, high level right of it (rows of the red trace)
    dark_red = (r > 110) & (r - g > 40) & (r - b > 30)           # the low level is drawn over the VOUT trace, darker
    rows_lo = np.where(dark_red[600:800, 160:205].sum(axis=1) > 20)[0] + 600
    rows_hi = np.where(red[300:450, 300:800].sum(axis=1) > 300)[0] + 300
    y_lo, y_hi = float(np.median(rows_lo)), float(np.median(rows_hi))
    edge = int(np.where(red[int(y_hi):int(y_hi) + 2, 150:400].any(axis=0))[0][0] + 150)
    px_per_v = (y_lo - y_hi) / VEN_HIGH
    pts = []
    for x in range(edge + 3, 560, 4):
        top = 200 if x < 235 else 130          # the "VOUT" label is drawn at the top left, above the trace
        ys = np.where(blue[top:835, x])[0] + top
        if len(ys):
            pts.append(((x - edge) * MS_PER_DIV / PX_PER_DIV, (y_lo - float(ys.mean())) / px_per_v))
    flat = [v for t, v in pts if t > 120]
    final = float(np.median(flat))
    OUT.write_text("t_ms,vout_v\n" + "".join(f"{t:.2f},{v:.3f}\n" for t, v in pts))
    print(f"wrote {OUT} ({len(pts)} points); VEN edge x={edge}, 0 V row {y_lo}, 2 V row {y_hi}, final VOUT {final:.3f} V "
          f"(caption 3.3 V)")


if __name__ == "__main__":
    main(sys.argv[1])
