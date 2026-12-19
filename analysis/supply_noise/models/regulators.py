"""Regulators and beads of `analysis/supply_noise/` (`brd-06` step 2): supply rejection from the datasheet curves, output impedance from the step response, beads from the vendor files.

Supply rejection. The curves of `sim/curves.json` (read from the datasheet PDFs by `sim/digitise.py`) are the single source; `rejection_db()` here is the same rule as the shared
library `analysis/_shared/sim/spice/regulators_ripple.lib` (a test regenerates the library and compares): a polyline in log frequency, held at the first point below it, and past the
last point

  MODE 0  held flat at the last value (the headline, the rule of the shared library),
  MODE 1  continued at the fall over the last decade of the curve,
  MODE 2  falling by the larger of 20 dB per decade and that slope (the bound).

Output impedance. None of the TPS7A4901, LP5907 or LD39200 sheets plots one (searched), so the library's ZOUT_LDO takes the peak and recovery of the power hand-over's step response:
RPK = peak deviation / load step (ohm) and TAU = recovery time to 20 % / ln 5 (s). The pair is a bound on the closed-loop impedance at and below the loop bandwidth, not a measured curve.

Beads. The vendor's own SPICE files (`datasheets/files/murata/*.mod`, `datasheets/files/tdk/mpz2012s101at000_p.mod`: valid 1 MHz to 3 GHz, 0 A bias, 25 C, small signal) are parsed as the
R/L/C networks they are and solved at a frequency here; the ngspice decks include the same files. A bead under DC current loses impedance (no bias curve is read here: A-BIAS-BEAD, stated in the rows).
"""
from __future__ import annotations

import json
import math
import pathlib
import re
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
CURVES = ROOT / "analysis" / "supply_noise" / "sim" / "curves.json"
LIB = ROOT / "analysis" / "_shared" / "sim" / "spice" / "regulators_ripple.lib"

# regulator reference -> the curve it takes (the library subcircuit names are in digitise.REG_TABLES)
CURVE_OF = {"U21": "u21", "U20": "ldo_lp5907", "U39": "ldo_lp5907", "U22": "ldo_ld39200", "U23": "ldo_ld39200", "U24": "ldo_ld39200", "U25": "ldo_ld39200",
            "U7": "u7_tlv172", "U45": "u45_lt6232"}
SUBCKT_OF = {"u21": "PSRR_TPS7A4901", "ldo_lp5907": "PSRR_LP5907", "ldo_ld39200": "PSRR_LD39200", "u7_tlv172": "PSRR_TLV172", "u45_lt6232": "PSRR_LT6232"}
BEAD_FILES = {"BLM18PG181SN1D": "datasheets/files/murata/blm18pg181sn1d.mod", "BLM18KG221SN1D": "datasheets/files/murata/blm18kg221sn1d.mod",
              "MPZ2012S101AT000": "datasheets/files/tdk/mpz2012s101at000_p.mod"}
BEAD_OF = {f"FB{i}": "BLM18PG181SN1D" for i in (1, 2, 3, 5, 6, 7, 8, 12, 13, 14)} | {"FB11": "MPZ2012S101AT000"}
FB4_PARTS = ("BLM18PG181SN1D", "BLM18KG221SN1D")          # the netlist value and the MPN of FB4 disagree: both are screened


def curves() -> dict[str, Any]:
    return json.loads(CURVES.read_text())["figures"]


def last_slope(points: list[list[float]]) -> float:
    """dB per decade the curve falls over its last decade (positive = falling rejection), the library's MODE 1 slope."""
    f1, v1 = points[-1]
    f0 = f1 / 10.0
    below = [p for p in points if p[0] <= f0]
    if not below or below[-1][0] == points[-1][0]:
        a, b = points[0], points[-1]
    else:
        a = below[-1]
        b = next(p for p in points if p[0] > a[0])
        v = a[1] + (b[1] - a[1]) * (math.log10(f0) - math.log10(a[0])) / (math.log10(b[0]) - math.log10(a[0]))
        a = [f0, v]
        b = points[-1]
    return (a[1] - b[1]) / (math.log10(b[0]) - math.log10(a[0])) if b[0] > a[0] else 0.0


def rejection_db(key: str, f_hz: float, mode: int = 0, spread_db: float = 0.0) -> float:
    """Rejection (dB, positive) of one curve at f_hz in the given extrapolation mode."""
    pts = curves()[key]["points"]
    f_last, v_last = pts[-1]
    if f_hz > f_last:
        sx = 0.0 if mode == 0 else (last_slope(pts) if mode == 1 else max(20.0, last_slope(pts)))
        v = v_last - sx * math.log10(f_hz / f_last)
    else:
        lf = math.log10(max(f_hz, 1e3))
        v = pts[0][1]
        for (f0, v0), (f1, v1) in zip(pts, pts[1:]):
            if lf <= math.log10(f1):
                x0, x1 = math.log10(f0), math.log10(f1)
                v = v0 if x1 == x0 else v0 + (v1 - v0) * (lf - x0) / (x1 - x0)
                break
    return max(0.0, v - spread_db)


def zout_pair(step: dict[str, Any], case: str = "typ") -> dict[str, float]:
    """RPK (ohm) and TAU (s) of a regulator from the step response of `inputs.step()`; case 'typ' or 'worst'."""
    peak = step[f"peak_{case}_v"]
    t20 = step[f"t20_{case}_us"] * 1e-6
    rpk = peak / step["step_a"]
    tau = t20 / math.log(5.0)
    return {"rpk_ohm": rpk, "tau_s": tau, "corner_hz": 1.0 / (2 * math.pi * tau)}


# --------------------------------------------------------------------------------------------------------------------------- beads
def parse_mod(text: str) -> dict[str, Any]:
    """The elements of a vendor `.mod` (one .SUBCKT of R, L and C between nodes): [(name, node1, node2, value)]; the two ports are the first and last names on the .SUBCKT line."""
    els, ports = [], None
    for line in text.splitlines():
        t = line.strip()
        if not t or t.startswith("*"):
            continue
        if t.upper().startswith(".SUBCKT"):
            ports = t.split()[2:4]
        elif t[0].upper() in "RLC":
            n, a, b, v = t.split()[:4]
            els.append((n.upper(), a, b, float(v)))
    if ports is None or not els:
        raise ValueError("no .SUBCKT of R, L and C elements found")
    return {"ports": ports, "elements": els}


def bead_impedance(model: dict[str, Any], f_hz: float) -> complex:
    """Two-port series impedance port1 to port2 of a parsed model (nodal solve with port 2 grounded at 1 A in)."""
    import numpy as np
    w = 2 * math.pi * f_hz
    nodes = sorted({n for _, a, b, _ in model["elements"] for n in (a, b)} - {model["ports"][1]})
    idx = {n: i for i, n in enumerate(nodes)}
    Y = np.zeros((len(nodes), len(nodes)), complex)
    for name, a, b, v in model["elements"]:
        y = 1 / v if name[0] == "R" else (1 / (1j * w * v) if name[0] == "L" else 1j * w * v)
        for p, q in ((a, b), (b, a)):
            if p in idx:
                Y[idx[p], idx[p]] += y
                if q in idx:
                    Y[idx[p], idx[q]] -= y
    i = np.zeros(len(nodes), complex)
    i[idx[model["ports"][0]]] = 1.0
    return complex(np.linalg.solve(Y, i)[idx[model["ports"][0]]])


def bead(mpn: str) -> dict[str, Any]:
    return parse_mod((ROOT / BEAD_FILES[mpn]).read_text())


def bead_z(mpn: str, f_hz: float) -> complex:
    return bead_impedance(bead(mpn), f_hz)
