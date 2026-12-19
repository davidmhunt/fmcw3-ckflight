"""The capacitor model of `analysis/supply_noise/` (`brd-06` step 1): value at the bias the part sees, its ESR and ESL.

A ceramic capacitor on a supply net is a series R, L, C whose C depends on the DC voltage on it. Rules (the same as `power.yaml`'s `input_capacitance`, so
the 12 V input of the hand-over and the pins here agree: a test compares them for the six 12 V parts):

  typical   the nominal value less the DC-bias loss of the part at its rail voltage
  minimum   the nominal value less the tolerance, the bias loss (1.5 times the scaled loss for a part with no curve, at most 90 %) and the temperature loss at 70 C
  maximum   the nominal value plus the tolerance, at the bias of the lowest rail voltage

The DC-bias curve on file is the CL21A106KAYNNNE's own (`samsung-cl21a106kaynnne-sheet` p1, "DC Bias Characteristics", digitised at 400 dpi, +-0.4 %
of the reading). Every other class II part takes that curve at the same fraction of its own rated voltage (A-CBIAS); the generic X5R example of the
Samsung manual (10 uF, 6.3 V) is a second reading of the same behaviour and is not used. A class I part (C0G) has no bias loss.

ESR is the single 100 kHz value of the hand-over (`inputs.v12_input_caps()['jack']['esr_ohm']`, the Samsung sheet's own Frequency Characteristics, 6.6 mohm), passed in.
ESL has two values read from the same sheet's |Z| and ESR curves (p1, "Frequency Characteristics", network analyzer, digitised): the typical one from |Z| and ESR at 10 MHz
(the part is inductive there), the bound from the self-resonance at 2.02 MHz against the 8.2 uF the curve gives at 0.1 to 0.3 MHz. Both belong to a 10 uF 0805 part:
every other size takes them as an assumption (A-ESL, no |Z| curve on file; Murata's measured 0402 C0G parts give 0.36 to 0.43 nH, inside the pair). The pad and via
loop of the layout is not in either (A-MOUNT: no per-capacitor figure in `layout.yaml`).
"""
from __future__ import annotations

import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

SAM = "samsung-cl21a106kaynnne-sheet"
TABLE = AK.Constants()
c = TABLE.const

# DC bias curve of the CL21A106KAYNNNE (V, change of capacitance in % from the 0 V value), digitised from the sheet's plot (p1) at 400 dpi.
BIAS_CURVE = c("cl21a106_dc_bias_curve", (
    (0.0, 0.0), (0.5, -0.6), (1.0, -2.9), (1.5, -7.6), (2.0, -13.2), (2.5, -19.7), (3.0, -27.1), (3.5, -33.5), (4.0, -39.7), (5.0, -50.5), (6.0, -58.9),
    (8.0, -70.4), (10.0, -77.6), (12.0, -81.3), (16.0, -87.6), (20.0, -90.6), (25.0, -92.7)), SAM, 1, "DC Bias Characteristics curve (1 kHz, 1 Vrms), digitised", source_kind="curve")
TCC_70C = c("cl21a106_tcc_70c", -0.103, SAM, 1, "Temperature Characteristics of Capacitance curve at 70 C, about -10 % (digitised; the hand-over takes -10.3 %)", source_kind="curve")
C0_SMALL_SIGNAL_F = c("cl21a106_c_small_signal_f", 8.2e-6, SAM, 1, "Frequency Characteristics |Z| = 0.192 ohm at 0.1 MHz and 0.065 ohm at 0.3 MHz give 8.3 and 8.2 uF (digitised)", source_kind="curve")
SRF_HZ = c("cl21a106_srf_hz", 2.02e6, SAM, 1, "Frequency Characteristics: the |Z| minimum 4.3 mohm at 2.02 MHz (digitised)", source_kind="curve")
ESL_TYP_H = c("cl21a106_esl_typ_h", 0.289e-9, SAM, 1, "ESL from |Z| = 22 mohm and ESR = 14.9 mohm at 10 MHz: X = 18.1 mohm with the 8.2 uF reactance added back (digitised)", source_kind="derived")
ESL_BOUND_H = c("cl21a106_esl_bound_h", 1.0 / ((2 * math.pi * SRF_HZ) ** 2 * C0_SMALL_SIGNAL_F), SAM, 1, "ESL from the self-resonance: 1 / ((2 pi 2.02 MHz)^2 8.2 uF) = 0.757 nH", source_kind="derived")
NC_MIN_FACTOR = 1.5          # A-CBIAS: a part with no curve of its own takes 1.5 times the scaled loss at its minimum
NC_MAX_LOSS = 0.90

# Rated voltage, tolerance and dielectric of every capacitor MPN on the supply nets (each sheet p1, its "Description" line; the Samsung part number codes of
# the CL10B105KA8NNNC, whose sheet has no text layer, are read from the same code table: B = X7R, A = 25 V, K = +-10 %).
SHEETS = {"CL21A106KAYNNNE": "dk-cl21a106kaynnne", "CL32A107MPVNNNE": "dk-cl32a107mpvnnne", "CL31A476MPHNNNE": "dk-cl31a476mphnnne", "CL10A475KO8NNNC": "dk-cl10a475ko8nnnc",
          "CL05A474KP5NNNC": "dk-cl05a474kp5nnnc", "CL05B104KO5NNNC": "dk-cl05b104ko5nnnc", "CL10A105KB8NNNC": "dk-cl10a105kb8nnnc", "CL10B105KA8NNNC": "dk-cl10b105ka8nnnc",
          "CL10B225KP8NNNC": "dk-cl10b225kp8nnnc", "CL05B103KB5NNNC": "dk-cl05b103kb5nnnc", "CL05C100JB5NNNC": "dk-cl05c100jb5nnnc"}
CAP_PARTS: dict[str, dict] = {
    "CL21A106KAYNNNE": dict(v=25.0, tol=0.10, cls=2, curve=True, txt="CAP, 10uF, 25V, +-10%, X5R, 0805"),
    "CL32A107MPVNNNE": dict(v=10.0, tol=0.20, cls=2, curve=False, txt="CAP, 100uF, 10V, +-20%, X5R, 1210"),
    "CL31A476MPHNNNE": dict(v=10.0, tol=0.20, cls=2, curve=False, txt="CAP, 47uF, 10V, +-20%, X5R, 1206"),
    "CL10A475KO8NNNC": dict(v=16.0, tol=0.10, cls=2, curve=False, txt="CAP, 4.7uF, 16V, +-10%, X5R, 0603"),
    "CL05A474KP5NNNC": dict(v=10.0, tol=0.10, cls=2, curve=False, txt="CAP, 470nF, 10V, +-10%, X5R, 0402"),
    "CL05B104KO5NNNC": dict(v=16.0, tol=0.10, cls=2, curve=False, txt="CAP, 100nF, 16V, +-10%, X7R, 0402"),
    "CL10A105KB8NNNC": dict(v=50.0, tol=0.10, cls=2, curve=False, txt="CAP, 1uF, 50V, +-10%, X5R, 0603"),
    "CL10B105KA8NNNC": dict(v=25.0, tol=0.10, cls=2, curve=False, txt="part number code table (no text layer on its page 1): B = X7R, 105 = 1 uF, K = +-10 %, A = 25 V"),
    "CL10B225KP8NNNC": dict(v=10.0, tol=0.10, cls=2, curve=False, txt="CAP, 2.2uF, 10V, +-10%, X7R, 0603"),
    "CL05B103KB5NNNC": dict(v=50.0, tol=0.10, cls=2, curve=False, txt="CAP, 10nF, 50V, +-10%, X7R, 0402"),
    "CL05C100JB5NNNC": dict(v=50.0, tol=0.05, cls=1, curve=False, txt="CAP, 10pF, 50V, +-5%, C0G, 0402"),
    "GRM1555C1H103JE01D": dict(v=50.0, tol=0.05, cls=1, curve=False, txt="GRM1555C1H103JE01: C0G, 50 V (1H), J = +-5 %"),
    "GRM1555C1H222GA01D": dict(v=50.0, tol=0.02, cls=1, curve=False, txt="GRM1555C1H222GA01: C0G, 50 V (1H), G = +-2 %"),
    "GRM1555C1H221JA01D": dict(v=50.0, tol=0.05, cls=1, curve=False, txt="GRM1555C1H221JA01: C0G, 50 V (1H), J = +-5 %"),
    "0402CG101J500NT": dict(v=50.0, tol=0.05, cls=1, curve=False, txt="0402CG101J500NT: C0G, 50 V (500), J = +-5 %"),
    "0402CG150J500NT": dict(v=50.0, tol=0.05, cls=1, curve=False, txt="0402CG150J500NT: C0G, 50 V (500), J = +-5 %"),
    "0402CG180J500NT": dict(v=50.0, tol=0.05, cls=1, curve=False, txt="0402CG180J500NT: C0G, 50 V (500), J = +-5 %"),
    "0402CG5R0C500NT": dict(v=50.0, tol=0.25e-12, cls=1, curve=False, txt="0402CG5R0C500NT: C0G, 50 V (500), C = +-0.25 pF (absolute)"),
    "GJM1555C1HR50WB01D": dict(v=50.0, tol=0.05e-12, cls=1, curve=False, txt="GJM1555C1HR50WB01: C0G, 50 V, W = +-0.05 pF (absolute)"),
}


def bias_loss(v: float) -> float:
    """Fractional capacitance loss of the CL21A106KAYNNNE at DC bias v (linear between the digitised points, held at the last)."""
    pts = BIAS_CURVE
    if v <= pts[0][0]:
        return 0.0
    for (v0, p0), (v1, p1) in zip(pts, pts[1:]):
        if v <= v1:
            return -(p0 + (p1 - p0) * (v - v0) / (v1 - v0)) / 100.0
    return -pts[-1][1] / 100.0


def part_capacitance(mpn: str, c_nom: float, v_bias: float) -> dict[str, float]:
    """minimum / typical / maximum capacitance (F) of one part at DC bias `v_bias` (V): the rules of the module docstring."""
    p = CAP_PARTS.get(mpn)
    if p is None:
        raise KeyError(f"capacitor {mpn} has no rated voltage and tolerance in caps.CAP_PARTS")
    if p["cls"] == 1:
        d = p["tol"] if p["tol"] > 1e-6 else p["tol"] / c_nom         # an absolute tolerance (pF) as a fraction of the value
        return {"min": c_nom * (1 - d), "typ": c_nom, "max": c_nom * (1 + d)}
    loss = bias_loss(v_bias * CAP_PARTS["CL21A106KAYNNNE"]["v"] / p["v"])
    loss_min = loss if p["curve"] else min(NC_MAX_LOSS, NC_MIN_FACTOR * loss)
    return {"min": c_nom * (1 - p["tol"]) * (1 - loss_min) * (1 + TCC_70C), "typ": c_nom * (1 - loss), "max": c_nom * (1 + p["tol"]) * (1 - loss)}


def rlc(mpn: str, c_nom: float, v_bias: float, corner: str, esr_ohm: float) -> dict[str, float]:
    """The series RLC of one part for a corner: 'typ' (typical C and ESL) or 'min' (minimum C and the self-resonance ESL, the bound)."""
    cc = part_capacitance(mpn, c_nom, v_bias)
    return {"c": cc["typ"] if corner == "typ" else cc["min"], "esr": esr_ohm, "esl": ESL_TYP_H if corner == "typ" else ESL_BOUND_H}


def impedance(r: dict[str, float], f_hz: float) -> complex:
    w = 2 * math.pi * f_hz
    return complex(r["esr"], w * r["esl"] - 1.0 / (w * r["c"]))
