"""CLK-01: the PLL loop of U1 (ADF4158), its loop filter, U7 (TLV172) and the VCO U10 (HMC431LP4), as fitted.

The loop, read from the netlist (`loop_parts()` asserts each connection):

    U1 CP (pin 24) --+-- C14 220 pF -- GND
                     +-- C10 2.2 nF --+-- R4 1 k -- GND
                     |                +-- R2 3.3 k -- U1 SW1 (pin 20, the fast-lock switch to GND; SW2 pin 21 open)
                     +-- U7 +IN (pin 1)
    U7 (TLV172 on 10V): OUT (pin 4) -- R6 4.7 k -- -IN (pin 3) -- R5 4.7 k -- GND; gain 1 + R6 / R5 = 2
    U7 OUT -- R7 0 ohm -- U10 VTUNE (pin 22); C29 (VTUNE to GND) not fitted
    U10 RFOUT -- coupler -- U1 RFIN; N = fVCO / fPFD

Open loop (phase, at the PFD):  T(s) = ICP * Kv * Z(s) * G(s) * P(s) * D(s) / (N * s)
  ICP   the charge-pump current, (code + 1) * 25.5 / RSET / 16 (CLK-02, `registers.icp`), code 14 and R1 5.49 k from the words and the netlist
  Z(s)  the filter impedance at CP: (C14 + U7's input capacitance) in parallel with C10 in series with R4 (or R4 || R2 with SW1 closed)
  G(s)  U7 as a non-inverting amplifier with a one-pole open-loop gain (A0, GBW), its open-loop output resistance and the tune-port load
  P(s)  the tune port's own network (sheet p4: 5.2 pF shunt, 7.5 nH and 150 ohm to a 16 to 18 pF varactor): varactor voltage over pin voltage
  D(s)  the sampling delay of the PFD, half a PFD period (A-PFD)
  Kv    the VCO gain in Hz/V at the tuning voltage the frequency needs, from the HMC431LP4 curves (sheet p2), over temperature (A-KV)
  N     fVCO / fPFD: 130 to 150 at 40 MHz over the as-built sweep, twice that at 20 MHz

The polarity: the phase detector is set positive (R3 DB6 = 1, CLK-02), U7 does not invert and Kv is positive, so the loop feeds back
negatively. The margin is searched (`search`), not taken at one point: over the frequencies of each span (the band 5.60 to 5.90 GHz of
REQ-01, and the as-built sweep 5.20 to 6.00 GHz), the VCO temperature, both readings of Kv (the sensitivity curve and the slope of the
frequency curve), the charge-pump tolerance, C14, C10, R4, R2, U7's gain resistors and U7's open-loop gain (min and typ).

There is no phase-margin requirement: neither the ADF4158 sheet nor a requirement of this board sets one. The margin is compared with a
45 degree reference (the value analysis/power uses for its loops, the usual target); below it the row is a flag, not a fail. A margin at
or below zero is unstable and fails. The 40 MHz PFD is the board as built (main); 20 MHz is a special case, never the board.
Nothing here is imported from a sibling domain.
"""
from __future__ import annotations

import itertools
import math
import pathlib
import sys
from typing import Any

import numpy as np
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import passives as PAS  # noqa: E402
from . import registers as REG  # noqa: E402

ADF = "adi-adf4158-datasheet"
HMC = "adi-hmc431lp4-datasheet"
TLV = "ti-tlv172-datasheet"
C14_SHEET = "dk-grm1555c1h221ja01d"
C10_SHEET = "dk-grm1555c1h222ga01d"
TABLE = AK.Constants()
c = TABLE.const

# ------------------------------------------------------------------------------------------------ ADF4158 (U1), Table 1 p4
ICP_VS_VCP_PCT = c("adf4158_icp_vs_vcp_pct", 2.0, ADF, 4, "ICP vs. VCP 2 % typ, 0.5 V < VCP < VP - 0.5 V", symbol="ICP vs. VCP")
ICP_VS_T_PCT = c("adf4158_icp_vs_temp_pct", 2.0, ADF, 4, "ICP vs. Temperature 2 % typ, VCP = VP/2", symbol="ICP vs. Temperature")
CP_EDGE_V = c("adf4158_cp_compliance_v", 0.5, ADF, 4, "Matching and ICP vs. VCP hold for 0.5 V < VCP < VP - 0.5 V", symbol="Matching")
VP_MAX_V = c("adf4158_vp_max_v", 5.5, ADF, 4, "VP AVDD to 5.5 V", symbol="VP")
FASTLOCK_PAGE = c("adf4158_fastlock_page", 32, ADF, 32, "Fast lock mode: 'the charge pump current is boosted', 'increased by 16 in wide "
                  "bandwidth mode'; SW1 shorted to ground during fast lock; 'the fast lock feature does not work in ramp mode'", source_kind="derived")

# ------------------------------------------------------------------------------------------------ TLV172 (U7), Electrical Characteristics p9
U7_GBW_HZ = c("tlv172_gbw_hz", 10e6, TLV, 9, "GBP Gain bandwidth product 10 MHz typ", symbol="Gain bandwidth product")
U7_A0_TYP_DB = c("tlv172_aol_typ_db", 115.0, TLV, 9, "AOL open-loop voltage gain 115 dB typ, (V-) + 0.35 V < VO < (V+) - 0.35 V", symbol="Open-loop voltage gain")
U7_A0_MIN_DB = c("tlv172_aol_min_db", 97.0, TLV, 9, "AOL open-loop voltage gain 97 dB min, -40 to +125 C", symbol="Open-loop voltage gain")
U7_RO_OHM = c("tlv172_ro_ohm", 60.0, TLV, 9, "RO open-loop output resistance 60 ohm typ at 1 MHz", symbol="Open-loop output resistance")
U7_CIN_CM_F = c("tlv172_cin_cm_f", 4e-12, TLV, 9, "Input impedance, common-mode 6 x 10^13 ohm || 4 pF", symbol="Common-mode")
U7_SWING_V = c("tlv172_swing_from_rail_v", 0.095, TLV, 9, "VO voltage output swing from rail 95 mV, RL = 10 kOhm, -40 to +125 C", symbol="Voltage output swing from rail")
U7_VCM_HEAD_V = c("tlv172_vcm_headroom_v", 2.0, TLV, 9, "VCM common-mode voltage range (V-) - 0.1 V to (V+) - 2 V", symbol="Common-mode voltage range")
U7_CLOAD_F = c("tlv172_cload_max_f", 300e-12, TLV, 1, "stable with capacitive loads up to 300 pF", symbol="capacitive loads")

# ------------------------------------------------------------------------------------------------ HMC431LP4 (U10)
VCO_DRIFT_HZ_PER_C = 1e6 * c("hmc431_drift_mhz_per_c", 0.8, HMC, 1, "Frequency Drift Rate 0.8 MHz/C typ", symbol="Frequency Drift Rate")
VCO_VT_MAX_V = c("hmc431_vtune_max_v", 10.0, HMC, 1, "Tune Voltage (Vtune) 0 to 10 V", symbol="Tune Voltage")
VCO_T_MIN_C = c("hmc431_t_min_c", -40.0, HMC, 3, "Operating Temperature -40 to +85 C", symbol="Operating Temperature")
VCO_T_MAX_C = c("hmc431_t_max_c", 85.0, HMC, 3, "Operating Temperature -40 to +85 C", symbol="Operating Temperature")
# Pin 22 interface schematic (p4, a drawing): VTUNE -- 5.2 pF to GND; VTUNE -- 7.5 nH -- 150 ohm -- varactor Cj = 16 to 18 pF to GND
PORT_CSH_F = c("hmc431_port_cshunt_f", 5.2e-12, HMC, 4, "Pin 22 VTUNE interface schematic: 5.2 pF shunt", source_kind="curve")
PORT_L_H = c("hmc431_port_l_h", 7.5e-9, HMC, 4, "Pin 22 VTUNE interface schematic: 7.5 nH series", source_kind="curve")
PORT_R_OHM = c("hmc431_port_r_ohm", 150.0, HMC, 4, "Pin 22 VTUNE interface schematic: 150 ohm series", source_kind="curve")
PORT_CJ_F = c("hmc431_port_cj_f", (16e-12, 18e-12), HMC, 4, "Pin 22 VTUNE interface schematic: Cj = 16 to 18 pF", source_kind="curve")
# 'Frequency vs. Tuning Voltage, T = 25 C' (p2, top left; the Vcc 2.75, 3.0 and 3.25 V curves overlap): (Vtune V, f GHz), digitised at
# 300 dpi off the grid lines (column median of the drawn line; reading +-0.01 GHz). The frame is 0 to 10 V by 4.8 to 6.6 GHz.
FREQ_CURVE = c("hmc431_f_vs_vtune_25c", (
    (0.04, 5.095), (0.125, 5.125), (0.375, 5.202), (0.625, 5.289), (0.875, 5.371), (1.125, 5.433), (1.375, 5.475), (1.625, 5.516),
    (1.875, 5.558), (2.125, 5.595), (2.375, 5.624), (2.625, 5.660), (2.875, 5.689), (3.125, 5.718), (3.375, 5.744), (3.625, 5.775),
    (3.875, 5.802), (4.125, 5.824), (4.375, 5.851), (4.625, 5.876), (4.875, 5.900), (5.125, 5.925), (5.375, 5.945), (5.625, 5.965),
    (5.875, 5.987), (6.125, 6.011), (6.375, 6.033), (6.625, 6.049), (6.875, 6.071), (7.125, 6.091), (7.375, 6.107), (7.625, 6.131),
    (7.875, 6.147), (8.125, 6.164), (8.375, 6.180), (8.625, 6.198), (8.875, 6.218), (9.125, 6.233), (9.375, 6.249), (9.625, 6.264),
    (9.96, 6.289)), HMC, 2, "Frequency vs. Tuning Voltage, T = 25 C, digitised", source_kind="curve")
# 'Sensitivity vs. Tuning Voltage, Vcc = +3V' (p2, middle left): (Vtune V, Kv MHz/V), the same way; below 1.5 V the -40, +25 and +85 C
# curves part by up to about 30 MHz/V and the column median sits among them; reading +-5 MHz/V.
SENS_CURVE = c("hmc431_kv_vs_vtune", (
    (0.04, 446.0), (0.125, 430.0), (0.375, 377.0), (0.625, 312.0), (0.875, 249.0), (1.125, 209.0), (1.375, 190.0), (1.625, 171.0),
    (1.875, 146.0), (2.125, 135.0), (2.375, 130.0), (2.625, 123.0), (2.875, 121.0), (3.125, 116.0), (3.375, 113.0), (3.625, 110.0),
    (3.875, 106.0), (4.125, 104.0), (4.375, 101.0), (4.625, 97.0), (4.875, 95.0), (5.125, 92.0), (5.375, 90.0), (5.625, 88.0),
    (5.875, 86.0), (6.125, 83.0), (6.375, 82.0), (6.625, 80.0), (6.875, 77.0), (7.125, 76.0), (7.375, 75.0), (7.625, 74.0),
    (7.875, 73.0), (8.125, 71.0), (8.375, 70.0), (8.625, 68.0), (8.875, 67.0), (9.375, 65.0), (9.625, 63.0), (9.96, 62.0)),
    HMC, 2, "Sensitivity vs. Tuning Voltage, Vcc = +3V, digitised", source_kind="curve")

# ------------------------------------------------------------------------------------------------ the loop-filter capacitors
C14_TOL = c("grm1555c1h221j_tol", 0.05, C14_SHEET, 9, "Capacitance Tolerance code J: +-5% (C14 GRM1555C1H221JA01D)", symbol="Capacitance Tolerance")
C10_TOL = c("grm1555c1h222g_tol", 0.02, C10_SHEET, 2, "Rated Value: Capacitance Tolerance +/-2% (C10 GRM1555C1H222GA01D)", symbol="Tolerance")
R_TOL = PAS.R0402_TOL                                   # 0402WGF code F +-1 % (analysis/_shared/parts/passives.py, dk-0402wgf6802tce p2)

PM_REFERENCE_DEG = 45.0
ICP_TOL = (REG.ICP_ACC_PCT + ICP_VS_VCP_PCT + ICP_VS_T_PCT) / 100.0 + R_TOL      # A-ICP
ASSUMPTIONS = [
    {"id": "A-ICP", "what": f"charge-pump current within +-{ICP_TOL * 100:.1f} %: the sheet's typical 2.5 % accuracy, 2 % over VCP and 2 % over "
     "temperature added, and R1's 1 %", "why": "the sheet gives these as typical values only, and the 2.5 % at RSET = 5.1 k (R1 is 5.49 k)"},
    {"id": "A-KV", "what": "VCO gain at a frequency: the 25 C curves of p2 shifted by the 0.8 MHz/C drift rate (p1) to -40 and +85 C; both the "
     "sensitivity curve and the slope of the frequency curve are searched", "why": "the curves are typical; the sheet gives no unit-to-unit spread"},
    {"id": "A-U7", "what": "U7's open-loop gain is one pole set by A0 (97 dB min, 115 dB typ) and the 10 MHz typical GBW; its 60 ohm output "
     "resistance drives the tune port", "why": "the sheet gives GBW and RO as typical values only"},
    {"id": "A-PFD", "what": "the phase detector samples: a delay of half a PFD period (12.5 ns at 40 MHz, 25 ns at 20 MHz)",
     "why": "the usual model of a sampled phase detector; the sheet gives none"},
    {"id": "A-LIN", "what": "the loop is linear: the charge pump inside its 0.5 V to VP - 0.5 V range and U7 inside its input and output ranges",
     "why": "the margin of a linear model; where the operating point leaves those ranges (`operating_points`) it does not hold"},
    {"id": "A-SW1", "what": "SW1 closed puts R2 in parallel with R4 at the programmed current (code 14) and at code 15, the largest the part "
     "has", "why": "the sheet's fast lock boosts the current 16 times in the fast-lock divider mode, which code 14 cannot take; the board "
     "selects the ramp divider and sets ramp-delay fast lock (CLK-02), and the sheet does not say what the part does then"},
]


# ------------------------------------------------------------------------------------------------ the parts as fitted
def loop_parts() -> dict[str, Any]:
    """Values of the loop parts, with the topology of the module docstring asserted against the netlist."""
    nl = NL.read()
    cp = nl.net("U1", "24")
    assert {nl.net("C14", "1"), nl.net("C10", "1"), nl.net("U7", "1")} == {cp} and nl.net("C14", "2") == "GND"
    zn = nl.net("C10", "2")
    assert nl.net("R4", "1") == zn and nl.net("R4", "2") == "GND"
    assert nl.net("R2", "1") == zn and nl.net("R2", "2") == nl.net("U1", "20")
    assert len(nl.nets[nl.net("U1", "21")]) == 1                                   # SW2 open
    inm, out = nl.net("U7", "3"), nl.net("U7", "4")
    assert nl.net("R5", "1") == inm and nl.net("R5", "2") == "GND" and nl.net("R6", "2") == inm and nl.net("R6", "1") == out
    assert nl.net("U7", "5") == "/10V" and nl.net("U7", "2") == "GND"
    assert nl.net("R7", "2") == out and nl.net("R7", "1") == nl.net("U10", "22") == nl.net("C29", "1")
    assert nl.comps["C29"]["value"] == "DNP" and nl.r("R7") == 0.0
    assert nl.net("U1", "22") == nl.net("FB2", "2") and nl.net("FB2", "1") == "/5V"   # VP from 5V
    return dict(c14=NL.farads(nl.value("C14")), c10=NL.farads(nl.value("C10")), r4=nl.r("R4"), r2=nl.r("R2"), r5=nl.r("R5"),
                r6=nl.r("R6"), r7=nl.r("R7"), rset=nl.r("R1"), vp_net="/5V", u7_supply_net="/10V")


# ------------------------------------------------------------------------------------------------ the VCO curves
_FV = np.array(FREQ_CURVE)
_SV = np.array(SENS_CURVE)


def f25_ghz(v):
    return np.interp(v, _FV[:, 0], _FV[:, 1])


def vtune_at(f_ghz, t_c: float = 25.0):
    """Tuning voltage for a frequency at a VCO temperature (A-KV: f_T(V) = f_25(V) - 0.8 MHz/C x (T - 25)); NaN outside the curve."""
    g = np.asarray(f_ghz, dtype=float) + VCO_DRIFT_HZ_PER_C * (t_c - 25.0) / 1e9
    v = np.interp(g, _FV[:, 1], _FV[:, 0])
    return np.where((g < _FV[0, 1]) | (g > _FV[-1, 1]), np.nan, v)


def kv_sens(v):
    """Kv in Hz/V from the sensitivity curve."""
    return np.interp(v, _SV[:, 0], _SV[:, 1]) * 1e6


def kv_slope(v):
    """Kv in Hz/V from the slope of the frequency curve (central difference over +-0.25 V)."""
    v = np.asarray(v, dtype=float)
    lo, hi = np.clip(v - 0.25, _FV[0, 0], _FV[-1, 0]), np.clip(v + 0.25, _FV[0, 0], _FV[-1, 0])
    return (f25_ghz(hi) - f25_ghz(lo)) / (hi - lo) * 1e9


# ------------------------------------------------------------------------------------------------ the transfer functions
def z_filter(s, c1: float, c2: float, r: float):
    """Impedance at CP: c1 (C14 + U7's input) in parallel with c2 in series with r."""
    return 1.0 / (s * c1 + 1.0 / (r + 1.0 / (s * c2)))


def z_port(s, cj: float):
    """The tune port of U10 (sheet p4) seen from the pin."""
    return 1.0 / (s * PORT_CSH_F + 1.0 / (s * PORT_L_H + PORT_R_OHM + 1.0 / (s * cj)))


def port_ratio(s, cj: float):
    """Varactor voltage over pin voltage."""
    return (1.0 / (s * cj)) / (s * PORT_L_H + PORT_R_OHM + 1.0 / (s * cj))


def u7_gain(s, r5: float, r6: float, a0_db: float, gbw: float = U7_GBW_HZ, ro: float = U7_RO_OHM, cj: float | None = None, r7: float = 0.0):
    """U7 as fitted: pin voltage at VTUNE over its +IN voltage. A one-pole open loop, RO into R5 + R6 in parallel with the tune port."""
    a0 = 10 ** (a0_db / 20.0)
    a = a0 / (1.0 + s * a0 / (2 * math.pi * gbw))
    beta = r5 / (r5 + r6)
    zl = 1.0 / (1.0 / (r5 + r6) + 1.0 / (r7 + z_port(s, cj if cj is not None else PORT_CJ_F[0])))
    k = zl / (ro + zl)
    return a * k / (1.0 + a * k * beta)


def shape(f, p: dict[str, Any], *, ideal: bool = False):
    """T(s) / K with K = ICP * Kv / N: everything of the open loop but the scalar gain. `ideal` leaves out U7's dynamics, the port and
    the PFD delay (the classic passive loop with a gain of 1 + R6 / R5), for the test's second method."""
    s = 2j * np.pi * np.asarray(f, dtype=float)
    r = p["r4"] if not p.get("sw1") else 1.0 / (1.0 / p["r4"] + 1.0 / p["r2"])
    c1 = p["c14"] + (0.0 if ideal else U7_CIN_CM_F)
    z = z_filter(s, c1, p["c10"], r)
    if ideal:
        return z * (1.0 + p["r6"] / p["r5"]) / s
    g = u7_gain(s, p["r5"], p["r6"], p["a0_db"], cj=p["cj"], r7=p.get("r7", 0.0))
    d = np.exp(-s / (2.0 * p["pfd_hz"]))
    return z * g * port_ratio(s, p["cj"]) * d / s


F_GRID = np.logspace(3, math.log10(300e6), 6000)


def margins_from(h: np.ndarray, k: np.ndarray, f: np.ndarray = F_GRID) -> dict[str, np.ndarray]:
    """Crossover (Hz), phase margin (deg) and gain margin (dB) of T = k x h for each gain k, at the first fall of |T| through 1; phase
    unwrapped from the low end (where it is -180 deg: two integrations)."""
    mag = np.abs(h)
    ph = np.unwrap(np.angle(h))
    ph = ph - 2 * np.pi * np.round((ph[0] + np.pi) / (2 * np.pi))          # start at -180 deg
    k = np.atleast_1d(np.asarray(k, dtype=float))
    lm = np.log(mag)[None, :] + np.log(k)[:, None]
    below = lm < 0.0
    i = np.argmax(below, axis=1) - 1
    ok = (i >= 0) & below.any(axis=1)
    i = np.clip(i, 0, len(f) - 2)
    a = lm[np.arange(len(k)), i] / (lm[np.arange(len(k)), i] - lm[np.arange(len(k)), i + 1])
    lf = np.log(f)
    fc = np.exp(lf[i] + a * (lf[i + 1] - lf[i]))
    phc = ph[i] + a * (ph[i + 1] - ph[i])
    pm = np.degrees(phc) + 180.0
    # gain margin: at the first fall of the phase through -180 deg after its peak (the phase does not depend on k); negative when the
    # margin is (the crossover then lies above that frequency)
    gm = np.full(len(k), np.inf)
    top = int(np.argmax(ph))
    cross = np.where((ph[top:-1] > -np.pi) & (ph[top + 1:] <= -np.pi))[0]
    if len(cross):
        q = top + int(cross[0])
        b = (ph[q] + np.pi) / (ph[q] - ph[q + 1])
        gm = -(lm[:, q] + b * (lm[:, q + 1] - lm[:, q])) * 20 / math.log(10)
    return dict(fc=np.where(ok, fc, np.nan), pm=np.where(ok, pm, np.nan), gm=gm)


# ------------------------------------------------------------------------------------------------ the cases
def load_spans() -> dict[str, dict[str, Any]]:
    """The two frequency spans of the search, from spec/chirp.yaml: the as-built sweep (asbuilt, and host250 with the same span) and the
    band of REQ-01 (the planning chirp)."""
    spec = yaml.safe_load(REG.CHIRP_YAML.read_text())
    out = {}
    for name, chirp in (("asbuilt", "asbuilt"), ("band", "planning")):
        ch = spec["chirps"][chirp]
        f0 = ch["start_ghz"]["value"]
        out[name] = dict(chirp=chirp, f_lo_ghz=f0, f_hi_ghz=f0 + ch["bandwidth_mhz"]["value"] / 1e3)
    return out


def pfd_cases() -> dict[str, dict[str, Any]]:
    """PFD rate and charge-pump code per PFD case, from the CLK-02 decode of the as-built chirp's words."""
    res = REG.analyse()
    spec = yaml.safe_load(REG.CHIRP_YAML.read_text())
    out = {}
    for name, pc in spec["pfd_cases"].items():
        fl = res["cases"][f"asbuilt@{name}"]["fields"]
        out[name] = dict(pfd_hz=fl["pfd_hz"], cp_code=fl["cp_code"], status=pc["status"], rset=res["rset_ohm"])
    return out


def nominal(parts: dict, pfd_hz: float, sw1: bool = False) -> dict[str, Any]:
    return dict(parts, a0_db=U7_A0_TYP_DB, cj=sum(PORT_CJ_F) / 2, pfd_hz=pfd_hz, sw1=sw1)


def corners(parts: dict, pfd_hz: float, sw1: bool) -> list[tuple[str, dict[str, Any]]]:
    """Every vertex of the part tolerances (C14, C10, R4, R2 when SW1 is closed, R6 / R5), U7's A0 min and typ, Cj 16 and 18 pF."""
    out = []
    keys = [("c14", C14_TOL), ("c10", C10_TOL), ("r4", R_TOL), ("r6", R_TOL)] + ([("r2", R_TOL)] if sw1 else [])
    for signs in itertools.product((-1, 1), repeat=len(keys)):
        for a0 in (U7_A0_MIN_DB, U7_A0_TYP_DB):
            for cj in PORT_CJ_F:
                p = dict(parts, a0_db=a0, cj=cj, pfd_hz=pfd_hz, sw1=sw1)
                lab = []
                for (k, tol), sg in zip(keys, signs):
                    p[k] = parts[k] * (1 + sg * tol)
                    lab.append(f"{k.upper()} {'+' if sg > 0 else '-'}{tol * 100:g}%")
                lab.append(f"A0 {a0:g} dB, Cj {cj * 1e12:g} pF")
                out.append((", ".join(lab), p))
    return out


def gains(span: dict, pfd_hz: float, icp_a: float, n_f: int = 61) -> list[dict[str, Any]]:
    """Every K = ICP * Kv / N of the search over a span: frequency, VCO temperature, Kv reading and charge-pump tolerance."""
    out = []
    for f in np.linspace(span["f_lo_ghz"], span["f_hi_ghz"], n_f):
        n = f * 1e9 / pfd_hz
        for t in (VCO_T_MIN_C, 25.0, VCO_T_MAX_C):
            v = float(vtune_at(f, t))
            if math.isnan(v):
                continue
            for src, kv in (("sens", float(kv_sens(v))), ("slope", float(kv_slope(v)))):
                for fac in (1 - ICP_TOL, 1.0, 1 + ICP_TOL):
                    out.append(dict(f_ghz=float(f), t_c=t, vtune=v, kv=kv, src=src, icp_fac=fac, n=n, k=icp_a * fac * kv / n))
    return out


def search(parts: dict, pfd: dict, span: dict, sw1: bool, code: int | None = None) -> dict[str, Any]:
    """Typical (nominal parts, 25 C, the sensitivity curve, nominal current) and worst margin over the span and every corner."""
    code = pfd["cp_code"] if code is None else code
    icp = REG.icp(code, parts["rset"])
    g = gains(span, pfd["pfd_hz"], icp)
    ks = np.array([x["k"] for x in g])
    typ_i = [j for j, x in enumerate(g) if x["t_c"] == 25.0 and x["src"] == "sens" and x["icp_fac"] == 1.0]
    m0 = margins_from(shape(F_GRID, nominal(parts, pfd["pfd_hz"], sw1)), ks)
    t_pm = m0["pm"][typ_i]
    jt = typ_i[int(np.nanargmin(t_pm))]
    typ = dict(pm=float(m0["pm"][jt]), fc=float(m0["fc"][jt]), gm=float(m0["gm"][jt]), at=g[jt],
               fc_range=(float(np.nanmin(m0["fc"][typ_i])), float(np.nanmax(m0["fc"][typ_i]))),
               pm_range=(float(np.nanmin(t_pm)), float(np.nanmax(t_pm))))
    worst = dict(pm=math.inf)
    fc_all = [math.inf, -math.inf]
    pm_hi = -math.inf
    gm_lo = math.inf
    for lab, p in corners(parts, pfd["pfd_hz"], sw1):
        m = margins_from(shape(F_GRID, p), ks)
        j = int(np.nanargmin(m["pm"]))
        fc_all = [min(fc_all[0], float(np.nanmin(m["fc"]))), max(fc_all[1], float(np.nanmax(m["fc"])))]
        pm_hi = max(pm_hi, float(np.nanmax(m["pm"])))
        gm_lo = min(gm_lo, float(np.min(m["gm"])))
        if m["pm"][j] < worst["pm"]:
            worst = dict(pm=float(m["pm"][j]), fc=float(m["fc"][j]), gm=float(m["gm"][j]), at=g[j], parts=lab)
    worst.update(fc_range=tuple(fc_all), pm_max=pm_hi, gm_min=gm_lo)
    return dict(icp_a=icp, code=code, k_range=(float(ks.min()), float(ks.max())), n_gains=len(g), typ=typ, worst=worst)


def corner_text(w: dict) -> str:
    a = w["at"]
    return (f"{a['f_ghz']:.3f} GHz, VCO {a['t_c']:g} C (Vtune {a['vtune']:.2f} V, Kv {a['kv'] / 1e6:.0f} MHz/V from the {a['src']} curve), "
            f"N {a['n']:.1f}, ICP x{a['icp_fac']:.3f}; {w['parts']}")


# ------------------------------------------------------------------------------------------------ operating points
def operating_points(span: dict, vp_min: float, v10_min: float) -> list[dict[str, Any]]:
    """Where the linear model holds over a span: VCP = Vtune / (1 + R6 / R5) against 0.5 V to VP - 0.5 V (ICP spec), U7's input range
    (V+ - 2 V) and its output swing (95 mV from each rail). VP and 10V at their lowest (power.yaml, ambient case)."""
    parts = loop_parts()
    gain = 1 + parts["r6"] / parts["r5"]
    out = []
    for f in (span["f_lo_ghz"], (span["f_lo_ghz"] + span["f_hi_ghz"]) / 2, span["f_hi_ghz"]):
        for t in (VCO_T_MIN_C, 25.0, VCO_T_MAX_C):
            v = float(vtune_at(f, t))
            row = dict(f_ghz=f, t_c=t, vtune=v, vcp=v / gain if not math.isnan(v) else math.nan)
            row["in_tune_range"] = not math.isnan(v)
            row["cp_linear"] = bool(row["in_tune_range"] and CP_EDGE_V < row["vcp"] < vp_min - CP_EDGE_V)
            row["u7_linear"] = bool(row["in_tune_range"] and row["vcp"] < v10_min - U7_VCM_HEAD_V and U7_SWING_V < v < v10_min - U7_SWING_V)
            out.append(row)
    return out


def rail_minima() -> dict[str, float]:
    """The lowest 5V (VP through FB2) and 10V (U7) of the power hand-over's ambient case."""
    pw = yaml.safe_load((ROOT / "analysis" / "_shared" / "handover" / "power.yaml").read_text())
    rails = pw["quantities"]["rail_setpoints"]["value"]
    return dict(vp_min=rails["5V"]["cases"]["ambient"]["min_v"], v10_min=rails["10V"]["cases"]["ambient"]["min_v"])


# ------------------------------------------------------------------------------------------------ transfer curves for the hand-over
def transfers(pfd_case: str = "main", f_ghz: float = 5.75, t_c: float = 25.0, f=F_GRID, sw1: bool = False) -> dict[str, Any]:
    """Open loop T, closed loop reference to output N T / (1 + T), VCO noise to output 1 / (1 + T) and the tune line (U7 output) to the
    output phase 2 pi Kv / s / (1 + T) (rad/V), at one frequency of the band, nominal parts."""
    parts = loop_parts()
    pfd = pfd_cases()[pfd_case]
    v = float(vtune_at(f_ghz, t_c))
    kv = float(kv_sens(v))
    n = f_ghz * 1e9 / pfd["pfd_hz"]
    k = REG.icp(pfd["cp_code"], parts["rset"]) * kv / n
    p = nominal(parts, pfd["pfd_hz"], sw1)
    t = k * shape(f, p)
    s = 2j * np.pi * np.asarray(f)
    return dict(f=np.asarray(f), open=t, closed=n * t / (1 + t), vco=1 / (1 + t), tune=2 * np.pi * kv / s * port_ratio(s, p["cj"]) / (1 + t),
                kv=kv, n=n, vtune=v, k=k)


# ------------------------------------------------------------------------------------------------ the analysis
def _row(case: str, key: str, name: str, value: Any, unit: str, limit: str, page: int | None, status: str, note: str, **extra) -> dict:
    return dict(case=case, id=key, field=name, value=value, unit=unit, limit=limit, page=page, status=status, note=note, **extra)


def analyse() -> dict[str, Any]:
    """The margin search for each PFD case (main 40 MHz as built, special 20 MHz), each span (asbuilt 5.20 to 6.00 GHz, band 5.60 to 5.90
    GHz) and SW1 open (the loop in the ramp) and closed (the fast-lock path)."""
    parts = loop_parts()
    pfds = pfd_cases()
    spans = load_spans()
    rails = rail_minima()
    out: dict[str, Any] = dict(parts=parts, assumptions=ASSUMPTIONS, icp_tol=ICP_TOL, pm_reference_deg=PM_REFERENCE_DEG, rails=rails,
                               cases={}, rows=[], operating_points={})
    for sname, span in spans.items():
        out["operating_points"][sname] = operating_points(span, rails["vp_min"], rails["v10_min"])
    for pname, pfd in pfds.items():
        label = "40 MHz as built" if pname == "main" else "20 MHz special (not the board as built)"
        for sname, span in spans.items():
            for sw1 in (False, True):
                codes = (pfd["cp_code"],) if not sw1 else (pfd["cp_code"], 15)
                for code in codes:
                    key = f"{sname}{'_sw1' if sw1 else ''}{'_code15' if code == 15 and sw1 else ''}@{pname}"
                    r = search(parts, pfd, span, sw1, code)
                    r.update(pfd_case=pname, span=sname, sw1=sw1, pfd_hz=pfd["pfd_hz"], status=pfd["status"], span_ghz=(span["f_lo_ghz"], span["f_hi_ghz"]))
                    out["cases"][key] = r
                    w, t = r["worst"], r["typ"]
                    state = "SW1 open (the loop in the ramp)" if not sw1 else f"SW1 closed, R2 || R4, code {code} (fast-lock path, A-SW1)"
                    st = "fail" if w["pm"] <= 0 else ("pass" if w["pm"] >= PM_REFERENCE_DEG else "flag")
                    out["rows"].append(_row(
                        key, "pm", f"Phase margin over {span['f_lo_ghz']:.2f} to {span['f_hi_ghz']:.2f} GHz, {state}", round(w["pm"], 1), "deg",
                        f"> 0 deg (stable); {PM_REFERENCE_DEG:g} deg reference, no sheet or requirement sets one", None, st,
                        f"{label}: typical {t['pm']:.1f} deg (least over the span at nominal parts, 25 C; {t['pm_range'][0]:.1f} to "
                        f"{t['pm_range'][1]:.1f} deg), worst {w['pm']:.1f} deg at {corner_text(w)}",
                        typ=round(t["pm"], 1), worst=round(w["pm"], 1), corner=corner_text(w), pfd_status=pfd["status"]))
                    out["rows"].append(_row(
                        key, "fc", f"Crossover over {span['f_lo_ghz']:.2f} to {span['f_hi_ghz']:.2f} GHz, {state}", round(t["fc"] / 1e3, 0), "kHz",
                        "a crossover exists; no sheet or requirement limits it, so it is reported with fPFD / fc", None, "pass" if all(math.isfinite(x) for x in w["fc_range"]) else "fail",
                        f"{label}: {t['fc_range'][0] / 1e3:.0f} to {t['fc_range'][1] / 1e3:.0f} kHz typical, {w['fc_range'][0] / 1e3:.0f} to "
                        f"{w['fc_range'][1] / 1e3:.0f} kHz over every corner; fPFD / fc at least {pfd['pfd_hz'] / w['fc_range'][1]:.0f}",
                        typ=round(t["fc"] / 1e3, 1), worst=round(w["fc_range"][1] / 1e3, 1), corner="largest crossover over every corner",
                        pfd_status=pfd["status"]))
                    out["rows"].append(_row(
                        key, "gm", f"Gain margin, {state}", round(w["gm_min"], 1), "dB", "> 0 dB (stable)", None,
                        "pass" if w["gm_min"] > 0 else "fail",
                        f"{label}: at the phase crossing above fc, set by U7, the tune port and the PFD delay; {t['gm']:.1f} dB typical",
                        typ=round(t["gm"], 1), worst=round(w["gm_min"], 1), corner="least over every corner", pfd_status=pfd["status"]))
    # rows shared by both PFD cases
    for sname, ops in out["operating_points"].items():
        bad = [o for o in ops if not (o["cp_linear"] and o["u7_linear"])]
        for pname in pfds:
            out["rows"].append(_row(
                f"{sname}@{pname}", "linear_range", f"Operating point inside the linear ranges over the {sname} span", len(bad), "points",
                f"VCP {CP_EDGE_V:g} V to VP - {CP_EDGE_V:g} V (ADF4158 p4); U7 input <= V+ - {U7_VCM_HEAD_V:g} V, output {U7_SWING_V * 1e3:.0f} mV "
                "from the rails (TLV172 p9)", 4, "pass" if not bad else "flag",
                ("every edge and the middle at -40, 25 and 85 C is inside" if not bad else
                 "outside at " + "; ".join(f"{o['f_ghz']:.2f} GHz {o['t_c']:g} C (" + ("no tuning voltage on the curve" if not o["in_tune_range"]
                                                                                    else f"Vtune {o['vtune']:.2f} V, VCP {o['vcp']:.2f} V") + ")" for o in bad)
                 + "; there the charge pump is out of its specified range and the margin of the linear model does not hold (CLK-03)"),
                pfd_status=pfds[pname]["status"]))
    for pname, pfd in pfds.items():
        out["rows"].append(_row(f"loop@{pname}", "polarity", "Loop sign: PD polarity, U7, Kv", "negative feedback", "",
                                "positive PD polarity with a non-inverting amplifier and a positive Kv (ADF4158 p17)", 17, "pass",
                                "R3 DB6 = 1 (CLK-02); U7 non-inverting, gain 2; Kv > 0 over the whole curve (HMC431 p2)", pfd_status=pfd["status"]))
        out["rows"].append(_row(f"loop@{pname}", "u7_cload", "U7 capacitive load: the tune port", (PORT_CSH_F + PORT_CJ_F[1]) * 1e12, "pF",
                                f"<= {U7_CLOAD_F * 1e12:g} pF (TLV172 p1)", 1, "pass" if PORT_CSH_F + PORT_CJ_F[1] <= U7_CLOAD_F else "fail",
                                "5.2 pF and the 16 to 18 pF varactor behind 150 ohm (HMC431 p4); C29 not fitted, R7 0 ohm", pfd_status=pfd["status"]))
    return out


if __name__ == "__main__":
    res = analyse()
    for k, v in res["cases"].items():
        print(f"{k:28s} ICP {v['icp_a'] * 1e3:.3f} mA  typ PM {v['typ']['pm']:.1f} fc {v['typ']['fc'] / 1e3:.0f} kHz  worst PM {v['worst']['pm']:.1f} "
              f"fc {v['worst']['fc'] / 1e3:.0f} kHz GMmin {v['worst']['gm_min']:.1f}  fc {v['worst']['fc_range'][0] / 1e3:.0f}-{v['worst']['fc_range'][1] / 1e3:.0f}")
    for r in res["rows"]:
        if r["status"] != "pass":
            print("   ", r["status"].upper(), r["case"], r["id"], r["value"], r["note"][:160])
