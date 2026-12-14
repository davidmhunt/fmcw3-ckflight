"""Stackups for rf-02 (step 3): loads `stackups.yaml` and cross-checks `zcalc.py` against JLCPCB's calculator.

`./run uv run python analysis/18_impedance/stackups.py` prints the cross-check table (JLC06161H-3313, every
calculator row of docs/references/jlc-impedance-2026-12-02.md: JLC's width, the width zcalc gives for the same
target, gap and stackup, the difference, and the impedance zcalc gives at JLC's width) and writes
`data/jlc_crosscheck.csv` and `data/jlc_crosscheck.json`.

Why the two differ, and which one the fab-facing widths use, is in `EXPLANATION` and the runbook: JLC's
calculator is the reference for widths given to the fab (JLC builds and tests to it); `zcalc.py` is the
independent formula and is used for losses, for the board-file stackup and for comparing like with like.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import zcalc  # noqa: E402

TOLERANCE_MM = 0.01  # a difference above this is explained (directive rf-02, step 3)
FREQ = 5.8e9

EXPLANATION = (
    "zcalc.py gives a wider track than JLC's calculator for the same target, gap and stackup. Every microstrip "
    "row differs by 0.033 to 0.035 mm, a near-constant offset equal to the 0.035 mm outer copper thickness; "
    "the coplanar rows by 0.064 to 0.075 mm, about twice that. A constant offset of the order of the copper "
    "thickness is what an etched trapezoid track gives (JLC reports the top width, the formulas take a "
    "rectangle), together with the solder mask JLC models and zcalc does not. The mask alone cannot account "
    "for it: the 0.6 mil (0.015 mm) mask over the trace and 1.2 mil on the laminate, Er 3.8, are thinner than "
    "and no more permittive than the 0.0994 mm, Er 4.1 prepreg, while matching JLC by permittivity alone "
    "would need Er 5.3. JLC's model is not published, so the split between trapezoid, mask and any other "
    "term cannot be shown; JLC's calculator is the reference for fab-facing widths."
)


def load() -> dict:
    return yaml.safe_load((HERE / "stackups.yaml").read_text())


def rf_outer(name: str = "jlc06161h_3313") -> dict:
    """Outer-layer geometry for the formulas: dielectric height h to the plane below, Er, loss tangent,
    outer copper thickness (all mm / relative)."""
    return load()[name]["rf_outer"]


def crosscheck(name: str = "jlc06161h_3313", freq: float = FREQ) -> list[dict]:
    """One row per JLC calculator row of the stackup `name`."""
    st = load()[name]
    g = st["rf_outer"]
    out = []
    for r in st["calculator_rows"]:
        kw = dict(h=g["h"], er=g["er"], t=g["t_outer"], freq=freq, tand=g["tand"])
        if r["type"] == "coplanar":
            w = zcalc.cpw_width(r["target_ohm"], r["gap_mm"], **kw)
            z_at_jlc = zcalc.cpw(r["width_mm"], r["gap_mm"], **kw).z0
        else:
            w = zcalc.microstrip_width(r["target_ohm"], **kw)
            z_at_jlc = zcalc.microstrip(r["width_mm"], **kw).z0
        diff = w - r["width_mm"]
        out.append({
            "type": r["type"], "target_ohm": r["target_ohm"], "gap_mm": r["gap_mm"],
            "jlc_width_mm": r["width_mm"], "zcalc_width_mm": round(w, 4),
            "difference_mm": round(diff, 4), "exceeds_0p01_mm": abs(diff) > TOLERANCE_MM,
            "zcalc_z0_at_jlc_width_ohm": round(z_at_jlc, 2),
        })
    return out


def jlc_microstrip_z(width_mm: float) -> float:
    """Impedance JLC's calculator implies for a microstrip of `width_mm` on JLC06161H-3313 L1/L2, by linear
    interpolation (extrapolation at the ends) between its three rows (45, 50, 55 ohm). An interpolation of
    three points, to read a layout width against JLC's calculator; the order's TDR coupon is the check."""
    rows = sorted(((r["width_mm"], r["target_ohm"]) for r in load()["jlc06161h_3313"]["calculator_rows"]
                   if r["type"] == "microstrip"))
    pts = rows
    if width_mm <= pts[0][0]:
        (x0, y0), (x1, y1) = pts[0], pts[1]
    elif width_mm >= pts[-1][0]:
        (x0, y0), (x1, y1) = pts[-2], pts[-1]
    else:
        i = max(k for k in range(len(pts) - 1) if pts[k][0] <= width_mm)
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
    return y0 + (y1 - y0) * (width_mm - x0) / (x1 - x0)


def main() -> None:
    rows = crosscheck()
    (HERE / "data").mkdir(exist_ok=True)
    with open(HERE / "data" / "jlc_crosscheck.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (HERE / "data" / "jlc_crosscheck.json").write_text(json.dumps(
        {"stackup": "JLC06161H-3313", "source": "docs/references/jlc-impedance-2026-12-02.md",
         "freq_hz": FREQ, "tolerance_mm": TOLERANCE_MM, "rows": rows, "explanation": EXPLANATION}, indent=1) + "\n")
    print("JLC06161H-3313, L1 over L2: JLC width, zcalc width for the same target and gap, difference")
    for r in rows:
        gap = "-" if r["gap_mm"] is None else f"{r['gap_mm']:.2f}"
        print(f"{r['type']:10s} {r['target_ohm']:3d} ohm gap {gap:>4s}  JLC {r['jlc_width_mm']:.4f}  "
              f"zcalc {r['zcalc_width_mm']:.4f}  diff {r['difference_mm']:+.4f} mm  "
              f"(zcalc Z0 at JLC width {r['zcalc_z0_at_jlc_width_ohm']:.1f} ohm)")
    print(EXPLANATION)


if __name__ == "__main__":
    main()
