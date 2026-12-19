"""Supply sensitivities and noise densities read from the datasheets (`brd-06` steps 5 and 7: SNS-03, SNS-06, SNS-08).

Every constant carries its manifest id and 1-indexed PDF page (`TABLE`, the `analysis_kit.Constants` convention of `caps.py`); a value read from a plot is `source_kind="curve"`.
The gain-against-supply curves of the TRF37A73 and ADL5802 are vertices of the vector plots (`sim/digitise_sens.py` writes `sim/sens.json`); the regulators' noise density plots
are read at the stated frequencies from the rendered pages (400 dpi crops), reading error about 10 %.

Where a sheet gives no supply sensitivity (QPA9501, SKY65404-31 and the oscillator and buffer at kHz to MHz), the functions here return a bound (gain proportional to supply) or an
estimate (edge timing) from a stated physical rule, and the rows say so; no number is invented for a typical value that the sheet does not give.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

TABLE = AK.Constants()
c = TABLE.const
DB_PER_NEPER = 20.0 / math.log(10.0)          # 8.686 dB per unit of ln(amplitude)

SENS = json.loads((ROOT / "analysis" / "supply_noise" / "sim" / "sens.json").read_text())

# VCO pushing: the sheet gives one typical figure at Vtune = 5 V, no minimum or maximum, none at other tuning voltages.
HMC = "adi-hmc431lp4-datasheet"
PUSH_HZ_PER_V = c("hmc431_pushing_hz_per_v", 12e6, HMC, 1, "Electrical Specifications: Pushing at Vtune = +5 V, typical 12 MHz/V (Vcc 3 V, 25 C)", source_kind="table")
PUSH_VTUNE_V = c("hmc431_pushing_vtune_v", 5.0, HMC, 1, "the tuning voltage the pushing figure is given at", source_kind="table")

# TCXO static supply coefficient (the sheet's only supply figure: frequency against VCC, +-5 %).
EPSON = "epson-tg2520smn-datasheet"
TCXO_FV_PPM = c("tg2520_fvcc_ppm", 0.1, EPSON, 1, "Frequency / voltage coefficient fo-Vcc, +-0.1 x 10^-6 for VCC +-5 %", source_kind="table")
TCXO_FV_FRACTION = c("tg2520_fvcc_fraction", 0.05, EPSON, 1, "the supply change the coefficient is given for: VCC +-5 %", source_kind="table")

# Clock buffer output edge (the bound for a supply-to-timing sensitivity the sheet does not give).
PL133 = "microchip-pl133-37-datasheet"
PL133_RISE_TYP_S = c("pl133_rise_typ_s", 2e-9, PL133, 3, "Output Rise Time, 15 pF load, 10/90 % of VDD, VDD = 3.3 V, typical", source_kind="table")
PL133_RISE_MAX_S = c("pl133_rise_max_s", 3e-9, PL133, 3, "Output Rise Time, 15 pF load, 10/90 % of VDD, VDD = 3.3 V, maximum", source_kind="table")
PL133_ADD_JITTER_S = c("pl133_additive_jitter_s", 70e-15, PL133, 4, "Additive Phase Jitter 70 fs, 26 MHz, offsets 12 kHz to 5 MHz, VDD = 3.3 V (the buffer's own noise, not a supply sensitivity)", source_kind="table")

# QPA9501 supply minimum (the limit of the 5V node under the PA enable step): Recommended Operating Conditions, VCC1, VCC2, VCC3 minimum +3.15 V (PDF page 2).
QPA = "qorvo-qpa9501-datasheet"
QPA_VCC_MIN_V = c("qpa9501_vcc_min_v", 3.15, QPA, 2, "Recommended Operating Conditions: VCC1, VCC2, VCC3 minimum +3.15 V (typical +5 V, maximum +5.5 V)", source_kind="table")

# ADL5802 supply minimum (the binding limit of the 5V node behind FB13 under the PA enable step, round 2 G2): Table 1 Supply Voltage 4.75 to 5.25 V (PDF page 3).
ADL5802_VPOS_MIN_V = c("adl5802_vpos_min_v", 4.75, "adi-adl5802-datasheet", 3, "Table 1: Supply Voltage (VPOS) 4.75 V minimum, 5.25 V maximum", source_kind="table")
# ADF4158 charge-pump supply VP: Table 1 conditions "VP = AVDD to 5.5 V" (PDF page 4), AVDD of the board 3.3 V on 3V3A.
ADF4158_VP_MIN_V = c("adf4158_vp_min_v", 3.3, "adi-adf4158-datasheet", 4, "Table 1 conditions: VP = AVDD to 5.5 V, with AVDD at the board's 3.3 V (3V3A)", source_kind="derived")

# Noise density of the regulators at the kHz to MHz offsets, read from the plots (uV per root Hz).
TPS = "ti-tps7a49-datasheet"
TPS_NOISE = c("tps7a49_noise_density", ((1e3, 0.082), (1e4, 0.080), (2e4, 0.087), (3e4, 0.055), (5e4, 0.030), (1e5, 0.011)), TPS, 11,
              "Figure 27, VOUT(NOM) = 5 V curve (CNR/SS = CBYP = 10 nF, COUT = 10 uF, IOUT = 1 mA): the plateau 0.08 uV/rtHz from 1 kHz, 0.087 at its 20 kHz hump, then falling to 0.011 at the 100 kHz end", source_kind="curve")
LP5 = "ti-lp5907-datasheet"
LP5907_NOISE_TYP = c("lp5907_noise_typ", 0.020, LP5, 9, "Figure 5-17, 10 mA and 100 mA load curves: about 0.02 uV/rtHz from 10 kHz to 1 MHz", source_kind="curve")
LP5907_NOISE_MAX = c("lp5907_noise_max", 0.030, LP5, 9, "Figure 5-17, highest point of any load curve between 10 kHz and 1 MHz (the 1 mA load curve's hump at 100 kHz)", source_kind="curve")
LD = "st-ld39200-datasheet"
LD39200_NOISE = c("ld39200_noise_density", ((1e2, 2.34), (1e3, 1.56), (3e3, 0.85), (1e4, 0.29), (3e4, 0.06)), LD, 12,
                  "Figure 18 (no Cbyp), VIN 3.7 V, VOUT 3.3 V, ILOAD 0.7 A curve, vertices of the vector plot; the curve ends below the plot's resolution (0.05) at 100 kHz", source_kind="curve")
BUCK_NOISE_PLACEHOLDER = None                  # the bucks' switching noise is the tones of paths.py; no broadband density is read here


def _at(curve: list, x: float) -> float:
    """Linear interpolation on a polyline sorted by x, held at its ends."""
    if x <= curve[0][0]:
        return float(curve[0][1])
    for (a, va), (b, vb) in zip(curve, curve[1:]):
        if a <= x <= b:
            return float(va + (vb - va) * (x - a) / (b - a)) if b > a else float(vb)
    return float(curve[-1][1])


def trf37a73_db_per_v(f_mhz: float) -> dict:
    """Gain change against VCC of the TRF37A73 (Figure 1, p6): typical = the slope between the 3.0 V and 3.15 V curves at f_mhz (the board's 3V0 rail sits on the lowest curve), bound = the
    steepest slope of any pair of curves at any vertex frequency of the plot (0.3 to 5.9 GHz)."""
    cv = SENS["trf37a73"]["curves_by_vcc_v"]
    g = lambda v, f: _at(cv[v], f)  # noqa: E731
    typ = abs(g("3.15", f_mhz) - g("3.0", f_mhz)) / 0.15
    worst = max(max(abs(g("3.45", x) - g("3.0", x)) / 0.45, abs(g("3.45", x) - g("3.15", x)) / 0.30, abs(g("3.3", x) - g("3.0", x)) / 0.30, abs(g("3.15", x) - g("3.0", x)) / 0.15)
                for x, _ in cv["3.0"])
    return {"typ": typ, "worst": worst, "sheet": SENS["trf37a73"]["sheet"], "page": SENS["trf37a73"]["page"], "figure": SENS["trf37a73"]["figure"], "range_v": [3.0, 3.45]}


def adl5802_db_per_v() -> dict:
    """Conversion gain change against VPOS of the ADL5802 (Figure 8, p7, VSET 4 V): typical = the 25 C curve end to end (4.75 to 5.25 V), bound = the steepest of its segments over the
    three temperatures."""
    cv = SENS["adl5802"]["curves_by_temp_c"]
    c25 = cv["25"]
    typ = abs(c25[2][1] - c25[0][1]) / (c25[2][0] - c25[0][0])
    worst = max(abs(k[i + 1][1] - k[i][1]) / (k[i + 1][0] - k[i][0]) for k in cv.values() for i in range(2))
    return {"typ": typ, "worst": worst, "sheet": SENS["adl5802"]["sheet"], "page": SENS["adl5802"]["page"], "figure": SENS["adl5802"]["figure"], "range_v": [4.75, 5.25]}


VSET_V_AT_5VF = 1.0           # R49 (2 kohm) from 5VF to the VSET pin with R50 (DNP) not fitted and no capacitor on the net: the VSET pin follows 5VF's ripple one to one (the sheet gives no VSET input impedance: no RC credit)


def adl5802_vset_db_per_v() -> dict:
    """Conversion gain change against VSET of the ADL5802 (Figure 5 p7, 900 and 1900 MHz, and Figure 29 p12, 2.5 GHz balun; VSET 2 to 5 V), per volt of ripple on 5VF (`VSET_V_AT_5VF`, 1 on this board):
    typical = the largest slope of the last segment (4.5 to 5 V, where the board's VSET = 5VF less the drop of R49 sits) over the three curves; bound = the steepest segment of any of them over 2 to 5 V."""
    cv = SENS["adl5802"]["vset"]["curves"]
    seg = lambda k, i: abs(k[i + 1][1] - k[i][1]) / (k[i + 1][0] - k[i][0])  # noqa: E731
    typ = max(seg(k, len(k) - 2) for k in cv.values())
    worst = max(seg(k, i) for k in cv.values() for i in range(len(k) - 1))
    return {"typ": typ * VSET_V_AT_5VF, "worst": worst * VSET_V_AT_5VF, "sheet": SENS["adl5802"]["vset"]["sheet"], "page": 7, "figure": "Figures 5 (p7) and 29 (p12), gain against VSET, 2 to 5 V", "range_v": [2.0, 5.0]}


def proportional_db_per_v(v_rail: float) -> float:
    """The bound for a part whose sheet gives no gain against supply: gain proportional to the supply voltage, 20 log10(1 + dV / V) per volt = 8.686 / V dB per volt."""
    return DB_PER_NEPER / v_rail


def tcxo_coeff_per_v(vcc_v: float) -> float:
    """Fractional frequency change per volt of the TCXO from the sheet's static coefficient: 0.1 ppm for VCC +-5 %."""
    return TCXO_FV_PPM * 1e-6 / (TCXO_FV_FRACTION * vcc_v)


def edge_timing_s_per_v(rise_s: float, vdd_v: float) -> float:
    """Shift of the 50 % crossing of a clock edge per volt of supply change at a receiver threshold that does not move: the edge swings 0.8 VDD in the 10/90 % rise time, a supply change dV
    moves the level at the threshold by dV / 2, so dt = rise x (dV / 2) / (0.8 VDD) = rise dV / (1.6 VDD). An estimate of the order of a CMOS edge's supply sensitivity, neither a sheet figure (the sheet gives the rise time only) nor a proven bound: the rows say a bench reading is needed."""
    return rise_s / (1.6 * vdd_v)


def noise_density_uv(curve: tuple, f_hz: float, beyond: str = "last") -> float:
    """uV per root Hz of a regulator at f_hz from its read points (log-frequency polyline). Past the last point `beyond` = 'last' holds the last value (typical), 'max' holds the
    largest value of the curve (the bound); below the first point the first value."""
    pts = [(math.log10(f), v) for f, v in curve]
    lf = math.log10(f_hz)
    if lf > pts[-1][0]:
        return pts[-1][1] if beyond == "last" else max(v for _, v in pts)
    return _at(pts, lf)
