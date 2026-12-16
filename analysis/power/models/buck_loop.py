"""PWR-04 and PWR-06 for the bucks U17-U19: loop phase margin, start-up peak and load step of each LMR51420.

The inner loop of the LMR51420 is not published (error amplifier, current-sense gain and slope ramp are internal; the TI
PSpice model is encrypted), so the loop is a behavioural peak-current-mode model built from the datasheet:

1. Model form: Ridley's averaged small-signal model of peak-current-mode control, the form the sheet names (Sec. 8.3.1,
   "fixed-frequency peak-current mode control" with "internal compensation"): modulator gain Fm = 1 / ((Sn + Se) Ts),
   sampling gain He(s) = 1 + s / (wn Qz) + s^2 / wn^2 (wn = pi fsw, Qz = -2 / pi), the output-voltage feedback of the
   ripple Ts / (2 L), and a transconductance error amplifier into Ro || (Rc + 1/sCc) || 1/sCp. With the current-sense gain
   normalised to 1 V/A only four numbers of the amplifier matter: K0 = gm Ro / Ri, KM = gm Rc / Ri, the zero FZ and the
   pole FP. The same equations run in Python (`loop_gain`, `zout_cl`, used for the fit and the corner search) and as
   the SPICE subcircuit LMR51420_SS of `analysis/_shared/sim/spice/regulators_ac.lib`; the reported numbers come from
   the SPICE decks, and the two must agree (they are the same model, so this checks the implementation, not the model).
2. Fit: K0, KM and FZ are fitted to the only measured loop response the sheet gives, the load transient of Figure 9-6
   (p20: the 500 kHz part at 12 V to 5 V, 10 uH, 44 uF, 0.5 to 1.5 A), read here from the page at 500 dpi. K0 follows
   from the DC shift of the output between the two loads, KM and FZ from the peak deviation, the time to the peak and the
   time back to within a fifth of it. The figure does not constrain the slope ramp or the amplifier pole: those are
   swept over stated ranges (A-SE, A-FP) and the fit is repeated for each, with the figure's effective capacitance (A-ANC).
3. The 1.1 MHz part on the board: the sheet gives no network for it. Three hypotheses are carried (A-EA): H1 the same
   network as the 500 kHz part (typical), H2 the gain and the pole scaled by 1.1 / 0.5, H3 the gain, zero and pole all
   scaled by 1.1 / 0.5. All three keep the sheet's own 1.1 MHz designs (Table 9-2) stable; the worst case is the least
   margin over the three.
4. Second method: a cycle-by-cycle switching model (LMR51420_SW: clock, latch, comparator, slope ramp, half bridge) with
   the same amplifier runs (a) the Figure 9-6 anchor, (b) each buck's load step at the typical and worst corners and
   (c) each buck's start-up with the sheet's soft start. It checks the averaged modulator (sampling, slopes, the 33 uH
   inductor) independently of the averaging; the start-up peak is taken from it, and checked against the averaged
   model's response to the reference ramp.

Named assumptions (published in the result):
  A-EA   the 1.1 MHz part's error amplifier relative to the 500 kHz part: H1 / H2 / H3 above
  A-SE   the slope ramp: KS = 0.5 to 1.0 times the down-slope Vout / L of the 12 V row of the sheet's L table for the
         part's frequency (Table 9-1 for 500 kHz, Table 9-2 for 1.1 MHz), the usual design range of a slope ramp
  A-FP   the amplifier's high-frequency pole: 125 to 500 kHz on the 500 kHz part (250 kHz typical)
  A-ANC  Figure 9-6's circuit: effective output capacitance 0.75 to 1.0 times the 44 uF (0.875 typical; the sheet names
         X7R 25 V parts, p19, but not their size), inductor resistance 30 mohm, load edge 1 us
  A-STEP the load step of a buck rail: from its typical to its maximum load (PWR-02), 1 us edge; 5V6 carries the PA
         enable step through U22 instead when that is larger (0 to the QPA9501 current, 0.4 us edge, QPA9501 p2)
  A-CLAMP the switching model limits the peak current at the typical high-side limit 3.5 A (p5) and clamps the amplifier
         output between the -1 A negative limit (p6) and 3.5 A plus the ramp (Sec. 8.3.6, p14: "a clamped maximum peak
         current threshold"); where the clamp sits inside the amplifier is not published. The small-signal model has no
         limits: a test checks the commanded current stays under the 2.7 A minimum limit in every reported step case.
  Minimum on-time (70 ns) is not modelled (PWR-03, P1).
Page numbers are 1-indexed PDF pages of datasheets/files/.
"""
from __future__ import annotations

import itertools
import math
import pathlib
import sys
from typing import Any

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import lmr51420 as LMR  # noqa: E402
from analysis._shared.sim.spice import runner as SIM_RUN  # noqa: E402
from . import bucks, output_caps  # noqa: E402

DOM = pathlib.Path(__file__).resolve().parents[1]
SIM_DIR = DOM / "sim"
CACHE_DIR = DOM / "build" / "sim_cache"
AC_LIB = ROOT / "analysis" / "_shared" / "sim" / "spice" / "regulators_ac.lib"
AC_LIB_REL = "../../_shared/sim/spice/regulators_ac.lib"

TABLE = AK.Constants()
c = TABLE.const
S = "ti-lmr51420-datasheet"
APS = "coilank-aps-series-datasheet"

# ---- the sheet ---------------------------------------------------------------------------------------------------
FSW_X_HZ = c("lmr51420_fsw1_typ_hz", 500e3, S, 5, "fSW1(CCM) 500-kHz trim option typ 500 kHz", symbol="500-kHz")
RDS_HS = c("lmr51420_rdson_hs_ohm", 0.12, S, 5, "RDSON(HS) high-side MOSFET on-resistance typ at 25 C", symbol="RDSON(HS)")
RDS_LS = c("lmr51420_rdson_ls_ohm", 0.07, S, 5, "RDSON(LS) low-side MOSFET on-resistance typ at 25 C", symbol="RDSON(LS)")
TSS_MIN_S = 1e-3 * c("lmr51420_tss_min_ms", 3.2, S, 5, "tSS internal fixed soft-start time min 3.2 ms", symbol="tSS")
TSS_TYP_S = 1e-3 * c("lmr51420_tss_typ_ms", 4.0, S, 5, "tSS internal fixed soft-start time typ 4.0 ms", symbol="tSS")
IHS_MIN_A = bucks.IHS_PK_MIN_A
IHS_TYP_A = bucks.IHS_PK_TYP_A
ILS_NEG_A = c("lmr51420_ils_noc_a", -1.0, S, 6, "ILS(NOC) low-side negative current limit, FPWM only, typ -1 A", symbol="ILS(NOC)")
CLAMP_PAGE = c("lmr51420_clamp_page", 14, S, 14, "Sec. 8.3.6: peak current limited by a clamped maximum peak current threshold", source_kind="derived")
L_TABLE_X_12V_H = c("lmr51420_tab91_l_12v_h", 22e-6, S, 16, "Table 9-1 (500 kHz) VOUT 12 V row: L 22 uH", symbol="Table 9-1")
L_TABLE_Y = {3.3: c("lmr51420_tab92_l_3v3_h", 3.3e-6, S, 16, "Table 9-2 (1100 kHz) VOUT 3.3 V row: L 3.3 uH, 2 x 10 uF, RFBB 22.1 k", symbol="Table 9-2"),
             5.0: c("lmr51420_tab92_l_5v_h", 4.7e-6, S, 16, "Table 9-2 (1100 kHz) VOUT 5 V row: L 4.7 uH, 2 x 10 uF, RFBB 13.7 k", symbol="Table 9-2"),
             12.0: c("lmr51420_tab92_l_12v_h", 8.2e-6, S, 16, "Table 9-2 (1100 kHz) VOUT 12 V row: L 8.2 uH, 2 x 10 uF / 25 V, RFBB 5.23 k", symbol="Table 9-2")}
TABLE_Y_RFBB = {3.3: 22.1e3, 5.0: 13.7e3, 12.0: 5.23e3}
TABLE_Y_COUT_F = 20e-6
RFBT_ANCHOR = c("lmr51420_rfbt_ohm", 100e3, S, 17, "Sec. 9.2.2.2: RFBT standard value 100 kOhm", symbol="RFBT")
RFBB_ANCHOR = c("lmr51420_rfbb_ohm", 13.7e3, S, 17, "Sec. 9.2.2.2: RFBB 13.7 kOhm", symbol="RFBB")
ESR_ANCHOR = c("lmr51420_cout_esr_ohm", 0.005, S, 19, "Sec. 9.2.2.5: two 22-uF, 25-V, X7R ceramic capacitors with 5-mOhm ESR", symbol="ESR")
COUT_ANCHOR_F = c("lmr51420_fig_cout_f", 44e-6, S, 20, "Sec. 9.2.3 conditions: VIN 12 V, VOUT 5 V, fSW 500 kHz, L 10 uH, COUT 44 uF", symbol="COUT")
L_ANCHOR_H = c("lmr51420_fig_l_h", 10e-6, S, 20, "Sec. 9.2.3 conditions: L = 10 uH", symbol="L")
VIN_ANCHOR = 12.0
VOUT_ANCHOR = 5.0
STEP_HI_A = c("lmr51420_step_hi_a", 1.5, S, 17, "Table 9-3: output overshoot and undershoot 0.5 A to 1.5 A", symbol="1.5")
STEP_LO_A = c("lmr51420_step_lo_a", 0.5, S, 17, "Table 9-3: output overshoot and undershoot 0.5 A to 1.5 A", symbol="0.5")
# Figure 9-6 (p20), read at 500 dpi from the page: 200 mV/div (130.5 px), 200 us/div (163.2 px); the trace centre line.
# The trace is 19 px (29 mV) wide (switching ripple and noise), so the reading error is about half of that.
FIG96 = {
    "over_mv": c("lmr51420_fig96_over_mv", 222.0, S, 20, "Figure 9-6: overshoot at the 1.5 to 0.5 A step, trace centre", source_kind="curve"),
    "under_mv": c("lmr51420_fig96_under_mv", 225.0, S, 20, "Figure 9-6: undershoot at the 0.5 to 1.5 A step, trace centre", source_kind="curve"),
    "t_peak_us": c("lmr51420_fig96_tpeak_us", 20.0, S, 20, "Figure 9-6: step edge to the peak, 21 us (over) and 18 us (under)", source_kind="curve"),
    "t20_us": c("lmr51420_fig96_t20_us", 56.0, S, 20, "Figure 9-6: step edge to within a fifth of the peak, 59 us (over) and 53 us (under)", source_kind="curve"),
    "dc_mv": c("lmr51420_fig96_dc_mv", 14.0, S, 20, "Figure 9-6: output 14 mV higher at 0.5 A than at 1.5 A", source_kind="curve"),
}
FIG96_ERR = {"peak_mv": 15.0, "t_peak_us": 3.0, "t20_us": 8.0, "dc_mv": 5.0}
DCR_MAX_OHM = c("aps0650m330a_dcr_max_ohm", 0.178, APS, 6, "APS0650M330A DC resistance 178 mOhm max", symbol="Resistance")
QPA = "qorvo-qpa9501-datasheet"
PA_EDGE_S = 1e-6 * c("qpa9501_rise_us", 0.4, QPA, 2, "Rise/Fall Time typ 0.4 us (max 0.8 us, by design)", symbol="Rise/Fall Time")

# ---- the named assumptions ---------------------------------------------------------------------------------------
KS = (0.5, 0.75, 1.0)                      # A-SE
FP_X = (125e3, 250e3, 500e3)               # A-FP (500 kHz part)
ANC_CFAC = (0.75, 0.875, 1.0)              # A-ANC
ANC_DCR = 0.030
LOAD_EDGE_S = 1e-6                          # A-STEP and A-ANC
Y_SCALE = 1.1e6 / 500e3
HYPOTHESES = {"H1": "same network as the 500 kHz part",
              "H2": "gain and pole scaled by 1.1/0.5",
              "H3": "gain, zero and pole scaled by 1.1/0.5"}
PM_REFERENCE_DEG = 45.0
ASSUMPTIONS = [
    {"id": "A-EA", "what": "the 1.1 MHz part's error amplifier against the fitted 500 kHz part: H1 same network (typical), H2 gain and pole x2.2, H3 gain, zero and pole x2.2",
     "why": "the sheet gives one load transient (500 kHz part) and no network for either part"},
    {"id": "A-SE", "what": "slope ramp 0.5 to 1.0 times Vout / L of the 12 V row of the part's L table (Table 9-1 at 500 kHz, Table 9-2 at 1.1 MHz), 0.75 typical",
     "why": "the slope ramp is internal and Figure 9-6 hardly depends on it"},
    {"id": "A-FP", "what": "error-amplifier pole 125 to 500 kHz on the 500 kHz part (250 kHz typical)", "why": "not in the sheet; Figure 9-6 hardly depends on it"},
    {"id": "A-ANC", "what": "Figure 9-6 circuit: output capacitance 0.75 to 1.0 of 44 uF (0.875 typical), inductor 30 mohm, load edge 1 us",
     "why": "the sheet names X7R 25 V capacitors but not their size, nor the inductor or the load slew"},
    {"id": "A-STEP", "what": "load step of each rail: typical to maximum load (PWR-02) in 1 us; 5V and 5V6: the PA enable, 0 to the QPA9501 current in 0.4 us (QPA9501 p2), when larger",
     "why": "no load sequence of the firmware is fixed; the PA current is assumption A-PA of PWR-02"},
    {"id": "A-CLAMP", "what": "switching model: peak current limited at 3.5 A typical, amplifier output clamped between -1 A and 3.5 A plus the ramp",
     "why": "the sheet says the peak threshold is clamped (Sec. 8.3.6) but not where; the small-signal model has no limits"},
]


# ---- the model in Python (the same equations as LMR51420_SS) --------------------------------------------------------
def _he(p: dict[str, float], s):
    wn = math.pi * p["fsw"]
    return 1.0 + s / (wn * (-2.0 / math.pi)) + s * s / wn ** 2


def _parts(p: dict[str, float], cmp: dict[str, float], s):
    ts = 1.0 / p["fsw"]
    sn = (p["vin"] - p["vo"]) / p["l"]
    fm = 1.0 / ((sn + p["se"]) * ts)
    kr = ts / (2.0 * p["l"])
    zcap = p["esr"] + 1.0 / (s * p["c"])
    z = 1.0 / (1.0 / p["rload"] + 1.0 / zcap)
    cc = 1.0 / (2 * math.pi * cmp["km"] * cmp["fz"])
    cp = 1.0 / (2 * math.pi * cmp["km"] * cmp["fp"])
    zea = 1.0 / (1.0 / cmp["k0"] + 1.0 / (cmp["km"] + 1.0 / (s * cc)) + s * cp)
    return fm, kr, z, zea


def loop_gain(p: dict[str, float], cmp: dict[str, float], f):
    """Loop gain T(f) broken at the top of the divider (positive at low frequency for negative feedback)."""
    s = 2j * np.pi * np.asarray(f, dtype=float)
    fm, kr, z, zea = _parts(p, cmp, s)
    gvc = z * p["vin"] * fm / (s * p["l"] + p["rdc"] + p["vin"] * fm * _he(p, s) - p["vin"] * fm * kr * z + z)
    return p["beta"] * zea * gvc


def zout_cl(p: dict[str, float], cmp: dict[str, float], s):
    """Closed-loop output impedance (V per A of load current)."""
    fm, kr, z, zea = _parts(p, cmp, s)
    y = (1.0 + p["vin"] * fm * (p["beta"] * zea - kr)) / (s * p["l"] + p["rdc"] + p["vin"] * fm * _he(p, s))
    return z / (1.0 + y * z)


def ref_to_out(p: dict[str, float], cmp: dict[str, float], s):
    """Output per volt of reference (the reference enters at the amplifier like the divider tap)."""
    fm, kr, z, zea = _parts(p, cmp, s)
    den = s * p["l"] + p["rdc"] + p["vin"] * fm * _he(p, s) - p["vin"] * fm * kr * z + z
    g = z * p["vin"] * fm / den               # output per ampere of current command
    return zea * g / (1.0 + p["beta"] * zea * g)


_F = np.logspace(1, math.log10(3e6), 900)


def margins(p: dict[str, float], cmp: dict[str, float]) -> tuple[float | None, float | None]:
    """(crossover Hz, phase margin deg) at the first fall of |T| through 1; phase unwrapped from 10 Hz."""
    t = loop_gain(p, cmp, _F)
    mag = np.abs(t)
    ph = np.unwrap(np.angle(t))
    idx = np.where((mag[:-1] >= 1.0) & (mag[1:] < 1.0))[0]
    if len(idx) == 0:
        return None, None
    i = int(idx[0])
    a = math.log(mag[i]) / (math.log(mag[i]) - math.log(mag[i + 1]))
    fc = math.exp(math.log(_F[i]) + a * (math.log(_F[i + 1]) - math.log(_F[i])))
    phc = math.degrees(ph[i] + a * (ph[i + 1] - ph[i]))
    pm = (phc + 180.0 + 180.0) % 360.0 - 180.0
    return fc, pm


def step_response(p: dict[str, float], cmp: dict[str, float], di: float, edge_s: float, *, dt: float = 10e-9,
                  n: int = 2 ** 16) -> tuple[np.ndarray, np.ndarray]:
    """Output deviation (V) after a load increase di (A) with a linear edge edge_s (s), from the closed-loop impedance."""
    f = np.fft.rfftfreq(n, dt)
    s = 2j * np.pi * np.where(f > 0, f, 1e-3)
    ramp = np.where(f > 0, (1.0 - np.exp(-s * edge_s)) / (s * edge_s), 1.0)
    h = np.fft.irfft(zout_cl(p, cmp, s) * ramp, n) / dt
    return np.arange(n) * dt, -np.cumsum(h) * dt * di


def ramp_response(p: dict[str, float], cmp: dict[str, float], vref: float, tss: float, *, dt: float = 0.2e-6,
                  n: int = 2 ** 15) -> tuple[np.ndarray, np.ndarray]:
    """Output (V) for a reference rising linearly from 0 to vref in tss (the soft start), from zero."""
    f = np.fft.rfftfreq(n, dt)
    s = 2j * np.pi * np.where(f > 0, f, 1e-3)
    ramp = np.where(f > 0, (1.0 - np.exp(-s * tss)) / (s * tss), 1.0)
    h = np.fft.irfft(ref_to_out(p, cmp, s) * ramp, n) / dt
    return np.arange(n) * dt, np.cumsum(h) * dt * vref


def step_metrics(t: np.ndarray, v: np.ndarray, edge_s: float) -> dict[str, float]:
    i = int(np.argmax(np.abs(v)))
    fin = float(v[-1])
    dev = float(v[i])
    band = 0.2 * abs(dev - fin)
    after = np.where(np.abs(v[i:] - fin) < band)[0]
    t20 = float(t[i + after[0]]) if len(after) else float(t[-1])
    return {"peak_v": abs(dev), "t_peak_s": float(t[i]) - edge_s / 2, "t20_s": t20 - edge_s / 2, "final_v": fin}


# ---- the anchor and the fit -------------------------------------------------------------------------------------
def anchor_case(ks: float, cfac: float) -> dict[str, float]:
    vo = VOUT_ANCHOR
    d = vo / VIN_ANCHOR
    return {"vin": VIN_ANCHOR, "vo": vo, "l": L_ANCHOR_H, "rdc": ANC_DCR + d * RDS_HS + (1 - d) * RDS_LS, "fsw": FSW_X_HZ,
            "se": ks * VIN_ANCHOR / L_TABLE_X_12V_H, "c": cfac * COUT_ANCHOR_F, "esr": ESR_ANCHOR / 2, "rload": vo / STEP_HI_A,
            "beta": RFBB_ANCHOR / (RFBT_ANCHOR + RFBB_ANCHOR)}


def fit_anchor(ks: float, fp: float, cfac: float) -> dict[str, Any]:
    """K0 from the DC shift; KM and FZ by a grid search, then two refinements, on the peak and the two times."""
    p = anchor_case(ks, cfac)
    di = STEP_HI_A - STEP_LO_A
    k0 = di / (p["beta"] * FIG96["dc_mv"] * 1e-3)
    peak = 0.5 * (FIG96["over_mv"] + FIG96["under_mv"])

    def cost(km, fz):
        t, v = step_response(p, {"k0": k0, "km": km, "fz": fz, "fp": fp}, di, LOAD_EDGE_S, dt=20e-9, n=2 ** 14)
        m = step_metrics(t, v, LOAD_EDGE_S)
        e = (((m["peak_v"] * 1e3 - peak) / FIG96_ERR["peak_mv"]) ** 2
             + ((m["t_peak_s"] * 1e6 - FIG96["t_peak_us"]) / FIG96_ERR["t_peak_us"]) ** 2
             + ((m["t20_s"] * 1e6 - FIG96["t20_us"]) / FIG96_ERR["t20_us"]) ** 2)
        return e, m

    best = None
    for km in np.geomspace(10.0, 80.0, 13):
        for fz in np.geomspace(1e3, 40e3, 13):
            e, m = cost(km, fz)
            if best is None or e < best[0]:
                best = (e, km, fz, m)
    for span in (1.25, 1.08):
        _, km0, fz0, _ = best
        for km in km0 * np.geomspace(1 / span, span, 7):
            for fz in fz0 * np.geomspace(1 / span, span, 7):
                e, m = cost(km, fz)
                if e < best[0]:
                    best = (e, km, fz, m)
    e, km, fz, m = best
    cmp = {"k0": k0, "km": float(km), "fz": float(fz), "fp": fp}
    fc, pm = margins(p, cmp)
    return {"ks": ks, "fp_x": fp, "cfac": cfac, "comp": cmp, "cost": e, "model_peak_mv": m["peak_v"] * 1e3,
            "model_t_peak_us": m["t_peak_s"] * 1e6, "model_t20_us": m["t20_s"] * 1e6, "model_dc_mv": abs(m["final_v"]) * 1e3,
            "anchor_fc_hz": fc, "anchor_pm_deg": pm}


def fit_sets() -> list[dict[str, Any]]:
    """The typical fit (KS 0.75, FP 250 kHz, 0.875 of 44 uF) and each assumption at its two ends, one at a time."""
    sets = [("typ", 0.75, 250e3, 0.875)]
    sets += [(f"ks{ks}", ks, 250e3, 0.875) for ks in (KS[0], KS[2])]
    sets += [(f"fp{int(fp / 1e3)}k", 0.75, fp, 0.875) for fp in (FP_X[0], FP_X[2])]
    sets += [(f"c{cf}", 0.75, 250e3, cf) for cf in (ANC_CFAC[0], ANC_CFAC[2])]
    out = []
    for name, ks, fp, cf in sets:
        r = fit_anchor(ks, fp, cf)
        r["name"] = name
        out.append(r)
    return out


def y_comp(cmp: dict[str, float], hyp: str) -> dict[str, float]:
    """The 1.1 MHz part's amplifier under a hypothesis of A-EA."""
    if hyp == "H1":
        return dict(cmp)
    if hyp == "H2":
        return {"k0": cmp["k0"] * Y_SCALE, "km": cmp["km"] * Y_SCALE, "fz": cmp["fz"], "fp": cmp["fp"] * Y_SCALE}
    return {"k0": cmp["k0"] * Y_SCALE, "km": cmp["km"] * Y_SCALE, "fz": cmp["fz"] * Y_SCALE, "fp": cmp["fp"] * Y_SCALE}


def table_y_check(fits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The sheet's own 1.1 MHz designs (Table 9-2) under every fit and hypothesis: they must keep a positive margin."""
    rows = []
    for vo, l_h in L_TABLE_Y.items():
        vin = 24.0 if vo > 10 else 12.0
        d = vo / vin
        worst = None
        for fs in fits:
            for hyp in HYPOTHESES:
                p = {"vin": vin, "vo": vo, "l": l_h, "rdc": 0.02 + d * RDS_HS + (1 - d) * RDS_LS, "fsw": LMR.FSW_TYP_HZ,
                     "se": fs["ks"] * 12.0 / L_TABLE_Y[12.0], "c": TABLE_Y_COUT_F * (1 - output_caps.bias_loss(vo)),
                     "esr": ESR_ANCHOR / 2, "rload": vo / 1.0, "beta": TABLE_Y_RFBB[vo] / (100e3 + TABLE_Y_RFBB[vo])}
                fc, pm = margins(p, y_comp(fs["comp"], hyp))
                if pm is not None and (worst is None or pm < worst[0]):
                    worst = (pm, fc, fs["name"], hyp)
        rows.append({"vout": vo, "l_uh": l_h * 1e6, "pm_min_deg": round(worst[0], 1), "fc_hz": round(worst[1]),
                     "fit": worst[2], "hyp": worst[3]})
    return rows


# ---- the board --------------------------------------------------------------------------------------------------
def board_case(b: dict[str, Any], *, vin: float, fsw: float, lfac: float, ckey: str, load: float, ks: float) -> dict[str, Any]:
    d = b["vo"] / vin
    return {"vin": vin, "vo": b["vo"], "l": b["l_nom"] * lfac, "rdc": DCR_MAX_OHM + d * RDS_HS + (1 - d) * RDS_LS,
            "fsw": fsw, "se": ks * 12.0 / L_TABLE_Y[12.0], "c": b["caps"][f"{ckey}_f"], "esr": b["caps"]["esr_ohm"],
            "rload": b["vo"] / max(load, 1e-3), "beta": b["beta"],
            "corner": {"vin": vin, "fsw_mhz": fsw / 1e6, "l_uh": round(b["l_nom"] * lfac * 1e6, 2), "cout": ckey,
                       "load_a": round(load, 4), "ks": ks}}


def corner_text(p: dict[str, Any], fs: dict[str, Any], hyp: str) -> str:
    k = p["corner"]
    return (f"{hyp} ({HYPOTHESES[hyp]}), fit {fs['name']}, {k['vin']:.1f} V, {k['fsw_mhz']:.2f} MHz, {k['l_uh']:.1f} uH, "
            f"COUT {k['cout']} ({p['c'] * 1e6:.1f} uF), load {k['load_a']:.3f} A, KS {k['ks']}")


def _cmd_current(p: dict[str, Any], load: float) -> float:
    """Peak current command at an operating point: load + half the ripple (the slope ramp is subtracted inside)."""
    d = p["vo"] / p["vin"]
    return load + 0.5 * p["vo"] * (1 - d) / (p["l"] * p["fsw"])


def survey_buck(b: dict[str, Any], fits: list[dict[str, Any]], vin: tuple[float, float, float]) -> dict[str, Any]:
    """Corner search in Python: least phase margin, largest step deviation, typical case."""
    fs_typ = fits[0]
    fsw3 = (LMR.FSW_MIN_HZ, LMR.FSW_TYP_HZ, LMR.FSW_MAX_HZ)
    typ_p = board_case(b, vin=vin[1], fsw=fsw3[1], lfac=1.0, ckey="typ", load=b["i_typ"], ks=fs_typ["ks"])
    typ_cmp = y_comp(fs_typ["comp"], "H1")
    fc_t, pm_t = margins(typ_p, typ_cmp)
    worst = None
    n = 0
    for fs, hyp in itertools.product(fits, HYPOTHESES):
        cmp = y_comp(fs["comp"], hyp)
        for v, f, lf, ck, ld in itertools.product(vin, fsw3, (1 - bucks.L_TOL, 1.0, 1 + bucks.L_TOL), ("min", "typ", "max"),
                                                 (b["i_typ"], b["i_max"])):
            p = board_case(b, vin=v, fsw=f, lfac=lf, ckey=ck, load=ld, ks=fs["ks"])
            fc, pm = margins(p, cmp)
            n += 1
            key = -1e9 if pm is None else pm
            if worst is None or key < worst[0]:
                worst = (key, fc, p, cmp, fs, hyp)
    pm_w, fc_w, p_w, cmp_w, fs_w, hyp_w = worst
    # the step: typical, and the largest deviation over the corners that move it (least capacitance)
    st = b["step"]
    t, v = step_response(typ_p, typ_cmp, st["typ_a"], st["edge_s"])
    m_typ = step_metrics(t, v, st["edge_s"])
    sworst = None
    for fs, hyp in itertools.product(fits, HYPOTHESES):
        cmp = y_comp(fs["comp"], hyp)
        for v_, f, lf in itertools.product((vin[0], vin[2]), (fsw3[0], fsw3[2]), (1 - bucks.L_TOL, 1.0, 1 + bucks.L_TOL)):
            p = board_case(b, vin=v_, fsw=f, lfac=lf, ckey="min", load=b["i_typ"], ks=fs["ks"])
            if margins(p, cmp)[1] is None:
                continue
            t, v = step_response(p, cmp, st["max_a"], st["edge_s"])
            m = step_metrics(t, v, st["edge_s"])
            if sworst is None or m["peak_v"] > sworst[0]["peak_v"]:
                sworst = (m, p, cmp, fs, hyp)
    t, v = step_response(p_w, cmp_w, st["max_a"], st["edge_s"])
    m_pmw = step_metrics(t, v, st["edge_s"])
    if m_pmw["peak_v"] > sworst[0]["peak_v"]:
        sworst = (m_pmw, p_w, cmp_w, fs_w, hyp_w)
    # the start-up (averaged model, the check of the switching start-up)
    t, vr = ramp_response(typ_p, typ_cmp, LMR.VFB_TYP_V, TSS_TYP_S)
    fin_t = LMR.VFB_TYP_V * float(np.real(ref_to_out(typ_p, typ_cmp, 2j * math.pi * 1e-3)))
    t, vw = ramp_response(p_w, cmp_w, LMR.VFB_TYP_V, TSS_MIN_S)
    fin_w = LMR.VFB_TYP_V * float(np.real(ref_to_out(p_w, cmp_w, 2j * math.pi * 1e-3)))
    return {
        "n_corners": n,
        "typ": {"p": typ_p, "cmp": typ_cmp, "fc_hz": fc_t, "pm_deg": pm_t, "fit": fs_typ["name"], "hyp": "H1",
                "corner": corner_text(typ_p, fs_typ, "H1")},
        "worst": {"p": p_w, "cmp": cmp_w, "fc_hz": fc_w, "pm_deg": pm_w, "fit": fs_w["name"], "hyp": hyp_w,
                  "corner": corner_text(p_w, fs_w, hyp_w)},
        "step_typ": {**m_typ, "p": typ_p, "cmp": typ_cmp, "corner": corner_text(typ_p, fs_typ, "H1")},
        "step_worst": {**sworst[0], "p": sworst[1], "cmp": sworst[2], "corner": corner_text(sworst[1], sworst[3], sworst[4])},
        "start_avg": {"typ_over_v": float(vr.max()) - fin_t, "worst_over_v": float(vw.max()) - fin_w},
    }


# ---- SPICE decks ------------------------------------------------------------------------------------------------
def _g(x: float) -> str:
    return f"{x:.6g}"


def _ss_instance(tag: str, b: dict[str, Any], p: dict[str, Any], cmp: dict[str, float], di: float, edge: float, t0: float) -> list[str]:
    return [
        f"* {tag}: {p['corner']}",
        f"X{tag} fb_{tag} y_{tag} 0 LMR51420_SS VIN={_g(p['vin'])} VO={_g(p['vo'])} L={_g(p['l'])} RDC={_g(p['rdc'])} "
        f"FSW={_g(p['fsw'])} SE={_g(p['se'])} K0={_g(cmp['k0'])} KM={_g(cmp['km'])} FZ={_g(cmp['fz'])} FP={_g(cmp['fp'])}",
        f"C{tag} y_{tag} e_{tag} {_g(p['c'])}",
        f"Re{tag} e_{tag} 0 {_g(p['esr'])}",
        f"Rl{tag} y_{tag} 0 {_g(p['rload'])}",
        f"Vi{tag} x_{tag} y_{tag} DC 0 AC 1",
        f"Rt{tag} x_{tag} fb_{tag} {_g(b['rt'])}",
        f"Rb{tag} fb_{tag} 0 {_g(b['rb'])}",
    ] + ([f"Is{tag} y_{tag} 0 PULSE(0 {_g(di)} {_g(t0)} {_g(edge)} {_g(edge)} 1 2)"] if di > 0 else [])


SS_END = 300e-6


def ss_deck(b: dict[str, Any], sv: dict[str, Any], lib: str) -> str:
    """Small-signal deck: loop gain (AC, injection at the top of the divider) and the load step, typical and worst."""
    st = b["step"]
    t0 = 20e-6
    lines = [f"* {b['ref']} ({b['rail']}) LMR51420 averaged small-signal loop and load step: typical (t) and worst (w) corners",
             "* generated by analysis/power/models/buck_loop.py from the live netlist; node voltages are deviations",
             f".include {lib}"]
    lines += _ss_instance("t", b, sv["typ"]["p"], sv["typ"]["cmp"], st["typ_a"], st["edge_s"], t0)
    # the least-margin corner gets the AC run only: if its margin were negative its transient would grow without bound
    lines += _ss_instance("w", b, sv["worst"]["p"], sv["worst"]["cmp"], 0.0, st["edge_s"], t0)
    lines += _ss_instance("s", b, sv["step_worst"]["p"], sv["step_worst"]["cmp"], st["max_a"], st["edge_s"], t0)
    lines += [".control", "set noaskquit", "ac dec 200 10 3meg"]
    for tag in ("t", "w"):
        lines += [f"let tg{tag} = -v(y_{tag})/v(x_{tag})", f"let tm{tag} = mag(tg{tag})", f"let tp{tag} = 180/pi*cph(tg{tag})",
                  f"meas ac fc{tag} when tm{tag}=1 fall=1", f"meas ac ph{tag} find tp{tag} at=fc{tag}"]
    lines += [f"tran 5n {_g(SS_END)}"]
    for tag in ("t", "s"):
        lines += [f"meas tran dip{tag} min v(y_{tag}) from={_g(t0)} to={_g(SS_END)}"]
    lines += [".endc", ".end", ""]
    return "\n".join(lines)


def _sw_instance(tag: str, b: dict[str, Any], p: dict[str, Any], cmp: dict[str, float], *, tss: float, vc0: float,
                 step: tuple[float, float, float, float] | None) -> list[str]:
    d = p["vo"] / p["vin"]
    out = [
        f"* {tag}: {p['corner']}",
        f"Vin{tag} vin_{tag} 0 {_g(p['vin'])}",
        f"X{tag} vin_{tag} fb_{tag} y_{tag} 0 LMR51420_SW FSW={_g(p['fsw'])} SE={_g(p['se'])} K0={_g(cmp['k0'])} KM={_g(cmp['km'])} "
        f"FZ={_g(cmp['fz'])} FP={_g(cmp['fp'])} L={_g(p['l'])} RDC={_g(DCR_MAX_OHM if p['l'] > 20e-6 else ANC_DCR)} "
        f"RDS={_g(d * RDS_HS + (1 - d) * RDS_LS)} VREF={_g(LMR.VFB_TYP_V)} TSS={_g(tss)} VC0={_g(vc0)} "
        f"ILIM={_g(IHS_TYP_A)} VCMIN={_g(ILS_NEG_A)} VCMAX={_g(IHS_TYP_A + p['se'] / p['fsw'])}",
        f"C{tag} y_{tag} e_{tag} {_g(p['c'])}",
        f"Re{tag} e_{tag} 0 {_g(p['esr'])}",
        f"Rl{tag} y_{tag} 0 {_g(p['rload'])}",
        f"Rt{tag} y_{tag} fb_{tag} {_g(b['rt'])}",
        f"Rb{tag} fb_{tag} 0 {_g(b['rb'])}",
    ]
    if step is not None:
        di, t1, t2, edge = step
        out.append(f"Is{tag} y_{tag} 0 PULSE(0 {_g(di)} {_g(t1)} {_g(edge)} {_g(edge)} {_g(t2 - t1)} 1)")
    return out


def _vc0(p: dict[str, Any], load: float) -> float:
    """The amplifier output at the operating point: the peak-current command plus the slope ramp at the duty."""
    d = p["vo"] / p["vin"]
    return _cmd_current(p, load) + p["se"] * d / p["fsw"]


SW_T1, SW_T2, SW_END = 250e-6, 500e-6, 750e-6


def sw_step_deck(b: dict[str, Any], cases: dict[str, tuple[dict[str, Any], dict[str, float], float]], lib: str) -> str:
    """Switching model: from the operating point, a load increase at T1 and its release at T2, for each case."""
    lines = [f"* {b['ref']} ({b['rail']}) LMR51420 cycle-by-cycle switching model: load step (second method)",
             "* generated by analysis/power/models/buck_loop.py; the run starts at the operating point (uic, the inductor current,",
             "* the output and the amplifier set to it) and the two windows before T1 prove it has settled", f".include {lib}"]
    for tag, (p, cmp, di) in cases.items():
        load0 = p["vo"] / p["rload"]
        lines += _sw_instance(tag, b, p, cmp, tss=1e-6, vc0=_vc0(p, load0), step=(di, SW_T1, SW_T2, b["step"]["edge_s"]))
        lines += [f".ic v(y_{tag})={_g(p['vo'])}"]
    lines += [".control", "set noaskquit", f"tran 4n {_g(SW_END)} 0 4n uic"]
    for tag, (p, _cmp, _di) in cases.items():
        per = 1.0 / p["fsw"]
        w = 20 * per
        lines += [f"meas tran pa{tag} avg v(y_{tag}) from={_g(SW_T1 - 2 * w)} to={_g(SW_T1 - w)}",
                  f"meas tran pb{tag} avg v(y_{tag}) from={_g(SW_T1 - w)} to={_g(SW_T1)}",
                  f"meas tran dip{tag} min v(y_{tag}) from={_g(SW_T1)} to={_g(SW_T2)}",
                  f"meas tran mid{tag} avg v(y_{tag}) from={_g(SW_T2 - w)} to={_g(SW_T2)}",
                  f"meas tran ovr{tag} max v(y_{tag}) from={_g(SW_T2)} to={_g(SW_END)}",
                  f"meas tran end{tag} avg v(y_{tag}) from={_g(SW_END - w)} to={_g(SW_END)}"]
    lines += [".endc", ".end", ""]
    return "\n".join(lines)


def sw_start_deck(b: dict[str, Any], cases: dict[str, tuple[dict[str, Any], dict[str, float], float]], lib: str) -> str:
    """Switching model: start-up from zero with the soft-start reference ramp (tss per case)."""
    tend = max(tss for _p, _c, tss in cases.values()) + 1.0e-3
    lines = [f"* {b['ref']} ({b['rail']}) LMR51420 cycle-by-cycle switching model: start-up with the soft start",
             "* generated by analysis/power/models/buck_loop.py; starts from zero (uic: the start-up is the phenomenon)",
             f".include {lib}"]
    for tag, (p, cmp, tss) in cases.items():
        lines += _sw_instance(tag, b, p, cmp, tss=tss, vc0=0.0, step=None)
        lines += [f".ic v(y_{tag})=0"]
    lines += [".control", "set noaskquit", f"tran 5n {_g(tend)} 0 5n uic"]
    for tag, (p, _cmp, tss) in cases.items():
        w = 100 * (1.0 / p["fsw"])
        lines += [f"meas tran pk{tag} max v(y_{tag}) from={_g(0.5 * tss)} to={_g(tend)}",
                  f"meas tran fa{tag} avg v(y_{tag}) from={_g(tend - 2 * w)} to={_g(tend - w)}",
                  f"meas tran fb{tag} avg v(y_{tag}) from={_g(tend - w)} to={_g(tend)}"]
    lines += [".endc", ".end", ""]
    return "\n".join(lines)


def anchor_sw_deck(fs: dict[str, Any], lib: str) -> str:
    """Switching model of the Figure 9-6 circuit with the typical fit: 1.5 A, down to 0.5 A at T1, back at T2."""
    p = anchor_case(fs["ks"], fs["cfac"])
    p["corner"] = "Figure 9-6 circuit, typical fit"
    b = {"ref": "anchor", "rail": "Figure 9-6", "rt": RFBT_ANCHOR, "rb": RFBB_ANCHOR, "step": {"edge_s": LOAD_EDGE_S}}
    di = -(STEP_HI_A - STEP_LO_A)
    deck = sw_step_deck(b, {"a": (p, fs["comp"], di)}, lib).replace("load step (second method)", "Figure 9-6 anchor (second method)")
    extra = [f"meas tran hia max v(y_a) from={_g(SW_T1)} to={_g(SW_T2)}",
             f"meas tran loa min v(y_a) from={_g(SW_T2)} to={_g(SW_END)}"]
    return deck.replace(".endc", "\n".join(extra) + "\n.endc")


def _run(deck: str) -> dict[str, float]:
    return SIM_RUN.run_ngspice_op(deck, cwd=SIM_DIR, cache_dir=CACHE_DIR, extra_files=[AC_LIB], timeout=240.0)["nodes"]


def _settled(a: float, b_: float, what: str, tol: float = 1e-3) -> float:
    if abs(a - b_) > tol:
        raise RuntimeError(f"{what}: not settled before the step ({a:.5f} V then {b_:.5f} V)")
    return abs(a - b_)


# ---- the evaluation ----------------------------------------------------------------------------------------------
def evaluate(nl: NL.Netlist, rails: dict[str, dict[str, Any]], loadres: dict[str, Any], pin_rows: list[dict[str, Any]], *,
             vin_min_v: float, vin_nom_v: float, vin_max_v: float, write_files: bool = False) -> dict[str, Any]:
    """PWR-04 and PWR-06 of U17-U19."""
    fits = fit_sets()
    tab = table_y_check(fits)
    lib_abs = AC_LIB.resolve().as_posix()
    vin = (vin_min_v, vin_nom_v, vin_max_v)
    pa = next(r for r in loadres["rows"] if r["id"] == "u14_vcc")
    out: dict[str, Any] = {"fits": [{k: v for k, v in f.items()} for f in fits], "table_y": tab, "assumptions": ASSUMPTIONS,
                           "bucks": {}}
    files: dict[pathlib.Path, str] = {}

    # the anchor by the switching model
    deck = anchor_sw_deck(fits[0], lib_abs)
    files[SIM_DIR / "buck_sw_anchor.cir"] = anchor_sw_deck(fits[0], AC_LIB_REL)
    r = _run(deck)
    _settled(r["paa"], r["pba"], "Figure 9-6 anchor")
    # the load falls at T1 (overshoot) and rises at T2 (undershoot), as in the figure
    out["anchor_sw"] = {"over_mv": (r["hia"] - r["pba"]) * 1e3, "under_mv": (r["mida"] - r["loa"]) * 1e3,
                        "dc_mv": (r["mida"] - r["pba"]) * 1e3, "fig_over_mv": FIG96["over_mv"], "fig_under_mv": FIG96["under_mv"], "fig_dc_mv": FIG96["dc_mv"]}

    for bd in bucks.BUCK_DEFS:
        rail = bd["rail"]
        rt_ref, rb_ref = bucks.find_divider(nl, bd["fb_net"], bd["vout_net"])
        rt, rb = nl.r(rt_ref), nl.r(rb_ref)
        vo = rails[rail]["cases"]["typ"]["nom"]
        lr = loadres["rails"][rail]
        caps = output_caps.rail_capacitance(nl, bd["vout_net"], vo)
        i_typ, i_max = lr["typ_a"], lr["max_a"]
        step = {"typ_a": i_max - i_typ, "max_a": i_max - i_typ, "edge_s": LOAD_EDGE_S, "what": "typical to maximum load of the rail (PWR-02)"}
        if rail == "5V6" and pa["typ_a"] > step["typ_a"]:
            step = {"typ_a": pa["typ_a"], "max_a": pa["max_a"], "edge_s": PA_EDGE_S,
                    "what": "PA enable through U22: 0 to the QPA9501 current (A-PA of PWR-02)"}
        b = {"ref": bd["ref"], "rail": rail, "net": bd["vout_net"], "inductor": bd["inductor"], "rt": rt, "rb": rb, "rt_ref": rt_ref,
             "rb_ref": rb_ref, "vo": vo, "beta": rb / (rt + rb), "l_nom": NL.henries(nl.value(bd["inductor"])), "caps": caps,
             "i_typ": i_typ, "i_max": i_max, "step": step}
        sv = survey_buck(b, fits, vin)
        u = bd["ref"].lower()

        # (1) the averaged small-signal deck: loop gain and step
        files[SIM_DIR / f"buck_ss_{u}.cir"] = ss_deck(b, sv, AC_LIB_REL)
        r = _run(ss_deck(b, sv, lib_abs))
        pm_t, pm_w = r["pht"] + 180.0, r["phw"] + 180.0
        dip_t, dip_s = -r["dipt"], -r["dips"]
        # (2) the switching deck: the same two steps. One deck per case: two converters at different switching
        # frequencies in one transient share every edge of both and run many times slower than the two apart.
        cases = {"t": (sv["step_typ"]["p"], sv["step_typ"]["cmp"], step["typ_a"]),
                 "w": (sv["step_worst"]["p"], sv["step_worst"]["cmp"], step["max_a"])}
        rs: dict[str, float] = {}
        for tag, cs in cases.items():
            files[SIM_DIR / f"buck_sw_step_{u}_{tag}.cir"] = sw_step_deck(b, {tag: cs}, AC_LIB_REL)
            rs.update(_run(sw_step_deck(b, {tag: cs}, lib_abs)))
        for tag in ("t", "w"):
            _settled(rs[f"pa{tag}"], rs[f"pb{tag}"], f"{bd['ref']} switching step {tag}")
        sw_dip = {tag: rs[f"pb{tag}"] - rs[f"dip{tag}"] for tag in ("t", "w")}
        sw_over = {tag: rs[f"ovr{tag}"] - rs[f"mid{tag}"] for tag in ("t", "w")}
        # (3) the switching start-up: typical (tSS typ) and at the least-margin corner (tSS min)
        scases = {"t": (sv["typ"]["p"], sv["typ"]["cmp"], TSS_TYP_S), "w": (sv["worst"]["p"], sv["worst"]["cmp"], TSS_MIN_S)}
        rst: dict[str, float] = {}
        for tag, cs in scases.items():
            files[SIM_DIR / f"buck_sw_start_{u}_{tag}.cir"] = sw_start_deck(b, {tag: cs}, AC_LIB_REL)
            rst.update(_run(sw_start_deck(b, {tag: cs}, lib_abs)))
        start = {}
        for tag in ("t", "w"):
            settled = abs(rst[f"fa{tag}"] - rst[f"fb{tag}"]) <= 2e-3
            if tag == "t" and not settled:
                raise RuntimeError(f"{bd['ref']} start-up at the typical corner has not settled ({rst['fat']:.4f} then {rst['fbt']:.4f} V)")
            # at the least-margin corner an unsettled output is a result (the loop rings or oscillates): its peak is then
            # taken against the set point, not against the average of the last windows
            final = rst[f"fb{tag}"] if settled else vo
            start[tag] = {"peak_v": rst[f"pk{tag}"], "final_v": final, "over_v": rst[f"pk{tag}"] - final, "settled": settled}

        # the commanded current stays under the minimum current limit (the model has no current limit)
        cmd = max(_cmd_current(sv["step_worst"]["p"], i_typ + step["max_a"]), _cmd_current(sv["worst"]["p"], i_max))
        out["bucks"][rail] = {
            "ref": bd["ref"], "rail": rail, "inductor": bd["inductor"], "divider": [rt_ref, rb_ref], "vo": vo, "beta": b["beta"],
            "caps": {k: caps[k] for k in ("min_f", "typ_f", "max_f", "esr_ohm", "n_bulk")}, "cap_parts": caps["parts"],
            "i_typ_a": i_typ, "i_max_a": i_max, "step": step, "n_corners": sv["n_corners"],
            "pm": {"typ_deg": pm_t, "worst_deg": pm_w, "fc_typ_hz": r["fct"], "fc_worst_hz": r["fcw"],
                   "py_typ_deg": sv["typ"]["pm_deg"], "py_worst_deg": sv["worst"]["pm_deg"],
                   "corner_typ": sv["typ"]["corner"], "corner_worst": sv["worst"]["corner"]},
            "step_resp": {"typ_v": dip_t, "worst_v": dip_s, "py_typ_v": sv["step_typ"]["peak_v"], "py_worst_v": sv["step_worst"]["peak_v"],
                          "t_peak_typ_us": sv["step_typ"]["t_peak_s"] * 1e6, "t20_typ_us": sv["step_typ"]["t20_s"] * 1e6,
                          "t20_worst_us": sv["step_worst"]["t20_s"] * 1e6,
                          "sw_dip_typ_v": sw_dip["t"], "sw_dip_worst_v": sw_dip["w"], "sw_over_typ_v": sw_over["t"],
                          "sw_over_worst_v": sw_over["w"], "corner_typ": sv["step_typ"]["corner"], "corner_worst": sv["step_worst"]["corner"]},
            "start": {"typ_over_v": start["t"]["over_v"], "worst_over_v": max(start["w"]["over_v"], start["t"]["over_v"]), "typ_final_v": start["t"]["final_v"],
                      "worst_final_v": start["w"]["final_v"], "worst_settled": start["w"]["settled"], "avg_typ_over_v": sv["start_avg"]["typ_over_v"],
                      "avg_worst_over_v": sv["start_avg"]["worst_over_v"], "tss_typ_s": TSS_TYP_S, "tss_worst_s": TSS_MIN_S,
                      "corner_typ": sv["typ"]["corner"] + f", tSS {TSS_TYP_S * 1e3:.1f} ms",
                      "corner_worst": sv["worst"]["corner"] + f", tSS {TSS_MIN_S * 1e3:.1f} ms"},
            "cmd_max_a": cmd, "ilim_min_a": IHS_MIN_A,
        }
    if write_files:
        SIM_DIR.mkdir(parents=True, exist_ok=True)
        for pth, txt in files.items():
            if not pth.is_file() or pth.read_text() != txt:
                pth.write_text(txt)
    out["decks"] = sorted(str(p_.relative_to(DOM)) for p_ in files)
    return out
