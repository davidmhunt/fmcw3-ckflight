#!/usr/bin/env python3
"""Digitise the datasheet gain-against-supply curves of `analysis/supply_noise/` (`brd-06` step 5, SNS-03) from the vector paths of the PDF pages.

    ./run --native python3 analysis/supply_noise/sim/digitise_sens.py --write     # needs `mutool`; writes sim/sens.json

Same method as `digitise.py`: each curve is a polyline of the page's own drawing, so the value at a vertex is the vertex; the axes are calibrated from the plot frame
(the frame's corners are the axis end values, read off the rendered page). Two figures:
  TRF37A73  ti-trf37a73-datasheet p6 Figure 1 (gain against frequency, VCC curves 3.0, 3.15, 3.3, 3.45 V at 25 C, Pin -10 dBm): frame x 0 to 6000 MHz, y 17 to 7 dB
  ADL5802   adi-adl5802-datasheet p7 Figure 8 (power conversion gain against supply voltage, TA -40, +25, +85 C; VSET 4 V): frame x 4.7 to 5.3 V, y 2.5 to 0 dB
  ADL5802   the same sheet's gain against VSET (round 2, G3): p7 Figure 5 (900 and 1900 MHz, VS 5 V, VSET 2 to 5 V, frame x 0 to 6 V, y 0 to 3 dB) and p12 Figure 29 (2.5 GHz balun,
            frame x 0 to 6 V, y -5 to +5 dB)
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import digitise as D  # noqa: E402

OUT = HERE / "sens.json"
TRF = {"#ff0000": 3.45, "#00b050": 3.3, "#0070c0": 3.15, "#7f7f7f": 3.0}
ADL = {"#0a347d": -40, "#db0029": 25, "#66b48c": 85}


def _svg(pdf: str, page: int) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        dest = pathlib.Path(tmp) / "p.svg"
        subprocess.run(["mutool", "draw", "-q", "-F", "svg", "-o", str(dest), str(ROOT / pdf), str(page)], check=True, capture_output=True)
        return next(pathlib.Path(tmp).glob("p*.svg")).read_text()


def trf37a73() -> dict:
    svg = _svg("datasheets/files/ti/trf37a73.pdf", 6)
    cur = {}
    for p in D._paths(svg):
        pg = D._apply(p["mat"], D._points(p["d"]))
        if len(pg) == 29 and p["stroke"] in TRF and all(104 <= q[0] <= 290 and 100 <= q[1] <= 235 for q in pg):
            cur[str(TRF[p["stroke"]])] = [[round((q[0] - 104) / (287 - 104) * 6000, 1), round(17 - (q[1] - 106) / (230 - 106) * 10, 3)] for q in sorted(pg)]
    if len(cur) != 4:
        raise RuntimeError(f"TRF37A73 Figure 1: {len(cur)} curves found")
    return {"sheet": "ti-trf37a73-datasheet", "page": 6, "figure": "Figure 1 (Gain vs Frequency, VCC curves)", "conditions": "Temp 25 C, Pin -10 dBm, LOUT 100 nH",
            "x_unit": "MHz", "y_unit": "dB", "frame": {"x": [104, 287, 0, 6000], "y": [106, 230, 17, 7]}, "curves_by_vcc_v": cur}


def adl5802() -> dict:
    svg = _svg("datasheets/files/adi/adl5802.pdf", 7)
    cur = {}
    for p in D._paths(svg):
        pg = D._apply(p["mat"], D._points(p["d"]))
        if len(pg) == 3 and p["stroke"] in ADL and 520 < min(q[1] for q in pg) < 700 and 380 < pg[0][0] < 395:
            cur[str(ADL[p["stroke"]])] = [[round(4.7 + (q[0] - 372) / (551 - 372) * 0.6, 3), round((679 - q[1]) / (679 - 536) * 2.5, 3)] for q in pg]
    if len(cur) != 3:
        raise RuntimeError(f"ADL5802 Figure 8: {len(cur)} curves found")
    return {"sheet": "adi-adl5802-datasheet", "page": 7, "figure": "Figure 8 (Power Conversion Gain vs Supply Voltage)", "conditions": "VSET 4 V, IF 153 MHz, 900 MHz RF, TA as listed (C)",
            "x_unit": "V", "y_unit": "dB", "frame": {"x": [372, 551, 4.7, 5.3], "y": [536, 679, 2.5, 0.0]}, "curves_by_temp_c": cur}


def adl5802_vset() -> dict:
    """Gain against VSET of the ADL5802: Figure 5 (p7, 900 and 1900 MHz, frame 81.9 to 261.3 pt = 0 to 6 V, 679.3 to 535.9 pt = 0 to 3 dB) and Figure 29 (p12, frame 62.0 to 241.4 pt = 0 to 6 V,
    460.7 to 317.3 pt = -5 to +5 dB); each curve has seven vertices, VSET 2 to 5 V in 0.5 V steps."""
    out = {}
    svg = _svg("datasheets/files/adi/adl5802.pdf", 7)
    for p in D._paths(svg):
        pg = D._apply(p["mat"], D._points(p["d"]))
        if len(pg) == 7 and p["stroke"] in ("#000080", "#db0029") and all(135 < q[0] < 240 and 595 < q[1] < 620 for q in pg):
            name = "fig5_900mhz" if p["stroke"] == "#000080" else "fig5_1900mhz"
            out[name] = [[round((q[0] - 81.9) / (261.3 - 81.9) * 6.0, 3), round((679.3 - q[1]) / (679.3 - 535.9) * 3.0, 3)] for q in sorted(pg)]
    svg = _svg("datasheets/files/adi/adl5802.pdf", 12)
    for p in D._paths(svg):
        pg = D._apply(p["mat"], D._points(p["d"]))
        if len(pg) == 7 and p["stroke"] == "#000000" and all(115 < q[0] < 215 and 390 < q[1] < 402 for q in pg):
            out["fig29_2p5ghz"] = [[round((q[0] - 62.0) / (241.4 - 62.0) * 6.0, 3), round(5.0 - (q[1] - 317.3) / (460.7 - 317.3) * 10.0, 3)] for q in sorted(pg)]
    if len(out) != 3:
        raise RuntimeError(f"ADL5802 gain against VSET: {sorted(out)} found")
    return {"sheet": "adi-adl5802-datasheet", "figures": "Figure 5 (p7) and Figure 29 (p12), power conversion gain against VSET", "x_unit": "V", "y_unit": "dB", "curves": out}


def main() -> int:
    if "--write" not in sys.argv:
        print(__doc__)
        return 0
    OUT.write_text(json.dumps({"method": "vertices of the vector plot paths of the datasheet page (mutool draw -F svg), axes calibrated by the plot frame", "trf37a73": trf37a73(), "adl5802": {**adl5802(), "vset": adl5802_vset()}}, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
