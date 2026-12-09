"""ana-02 step 2: the start-up of every regulator of the 2-RX as built, with the capacitors at their derated values.

What this file holds
  inputs()        the board facts the start-up needs, from the export of kicad/ (powerup_board.py): the feedback
                  dividers and the bypass capacitors C96, C97, C99 of the three adjustable LD39200 (U22, U23, U24),
                  the soft-start capacitor C95 and feed-forward C309 of the TPS7A4901 (U21), the capacitance on every
                  regulator output, each capacitor at its minimum / typical / maximum value (DC bias, tolerance,
                  temperature class), the temperature of each part (analysis/31_power/local_temperature.csv)
                  and the time constants and rise times worked out by hand from them. Written to sim/startup_inputs.json
                  (the sim image has LTspice but no kicad-cli, so the native run writes it and the simulator reads it).
  LD39ADJ         an LTspice behavioural model of the adjustable LD39200 with its ADJ pin brought out, so that the
                  divider R1 / R2 and the bypass capacitor CBYP from OUT to ADJ are the board's own parts, not a fitted
                  time constant. The reference rises as the fit of Figure 23 (no CBYP, st-ld39200-datasheet p.13); the
                  error amplifier drives the pass element to hold ADJ on the reference; CBYP couples the output step
                  into ADJ, so the output can only rise as CBYP is charged through R1.
  TPS7A49         the TPS7A4901 of U21: the output follows the NR/SS reference, which the capacitor C95 ramps in
                  tSS = 1.4 ms/nF x C (ti-tps7a49-datasheet p.12 equation 1).
  fig24 / board   the focused check: the model against Figures 23 and 24 of the sheet, then each board regulator alone
                  against the hand solution below.

The hand solution (the same equations are written again, independently, in tests/test_sequencing.py)
  CBYP across R1 and ADJ held on VREF by the loop:  C dVout/dt + (Vout - VREF) / R1 = VREF / R2
  so  Vout(t) = Vf - (Vf - VREF) exp(-t / tau),  Vf = VREF (1 + R1 / R2),  tau = R1 CBYP,
  and the time to a level V is  t(V) = tau ln((Vf - VREF) / (Vf - V)).
  Figure 24 (CBYP 470 nF, VOUT 3.3 V): R2 = 10 kohm and R1 = 56 kohm are the sheet's own noise-test divider (p.6,
  R1 = (VOUT - 0.5 V) x 20 kohm), tau = 26.3 ms, t(90 %) = 56.3 ms against 56.7 ms read from the figure.

Capacitors. A ceramic takes its tolerance (the letter of the Samsung part number), the temperature class of its
dielectric (X5R and X7R: +-15 % over the rated range, samsung-cl21a106kaynnne-sheet p.1, as ana-01; the
CL05A474KP5NNNC reference sheet, which has no manifest entry, says the same) and the
DC bias. The only DC-bias curve on file is the CL21A106KAYNNN (analysis/31_power/dcbias_cl21a106.csv, bucks.py); a
part with no curve counts nothing in the minimum that can be shown (as in ana-01), and carries a bound
(nominal less tolerance and class, no bias) beside it. The bypass capacitors C96, C97, C99 (CL05A474KP5NNNC, 470 nF,
10 V, X5R, 0402) have no curve on file: the fast corner is the model with no bypass, which is a bound (C >= 0) and
not a figure; what a 0402 470 nF part really keeps at 4.5 V is open (needs the vendor curve, raised in the report).

Commands, from the repo root
    ./run --native python3 analysis/32_sequencing/startup.py --inputs        write sim/startup_inputs.json and print
    ./run --sim sh -c "xvfb-run -a python3 -u analysis/32_sequencing/startup.py"      the focused check -> sim/startup.json
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import os
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
os.environ.setdefault("RX1_PU_WORK", "/tmp/ana02_sequencing_sim")
sys.path.insert(0, str(HERE))
import powerup_board as B  # noqa: E402
import powerup_sim as P  # noqa: E402

INPUTS = HERE / "sim" / "startup_inputs.json"
OUT = HERE / "sim" / "startup.json"
FIG24 = HERE / "ld39200_fig24.csv"
LOCAL_T = ROOT / "analysis" / "31_power" / "local_temperature.csv"

LD, TPS, LMR, LP = ("st-ld39200-datasheet", "ti-tps7a49-datasheet", "ti-lmr51420-datasheet", "ti-lp5907-datasheet")
SAMSUNG = "samsung-cl21a106kaynnne-sheet"    # the only Samsung sheet in the manifest: X5R +-15 % (p.1), as ana-01 bucks.py

# ---- datasheet numbers (manifest id, PDF page) ------------------------------------------------------------------
VREF_LD = 0.5                      # LD39200 VADJ typ (st-ld39200-datasheet p.6 Table 5)
VREF_LD_TOL = 0.02                 # +-2 % over TJ -40 to 125 C (p.6)
SENSE_TEST = dict(r2=10e3, r1=56e3, cbyp=470e-9, cout=10e-6, vin=3.7, iout=0.1, vout=3.3,
                  src="st-ld39200-datasheet p.6 (eN test: R2 10 kohm, R1 = (VOUT - 0.5) x 20 kohm) and Figure 24 p.13")
TSS_PER_NF_MS = 1.4                # TPS7A49 tSS (ms) = 1.4 x CNR/SS (nF), equation 1 (ti-tps7a49-datasheet p.12)
VFB_TPS = 1.185                    # TPS7A49 feedback voltage (p.5, p.6)
VIN_MIN_TPS = 3.0                  # operating input range 3 to 35 V (p.5)
VDO_TPS = (0.333, 0.600)           # dropout at 150 mA typ / max (p.6)
ILIM_TPS = 0.309                   # typ (p.6)
TAU_RC_FIG24_PX = (84.0, 40.0)     # 84 px per 40 ms division on the 400 dpi render (read_fig24.py)
CAP_TOL = {"K": 0.10, "M": 0.20, "J": 0.05}          # Samsung part-number letter, field 5
CLASS_TCC = 0.15                                     # X5R and X7R over the rated range (+-15 %)
CLASS_T_MAX = {"A": 85.0, "B": 125.0, "C": 125.0}    # X5R, X7R, C0G upper rated temperature
R_TCR = 100e-6                                       # dk-0402wgf6802tce p.6
R_TOL = {"F": 0.01, "J": 0.05}
NOM = dict(P.NOM, **{"5V": 5.0, "10V": 10.0, "3V0RF": 3.0})
RAIL_NET = {"12V": "/power/12V", "3V8": "/3V8", "5V6": "/power/5V6", "1V0": "/1V0", "3V0": "/fpga/adc/3V0",
            "3V3A": "/3V3A", "1V8": "/1V8", "3V3D": "/3V3D", "5V": "/5V", "10V": "/10V", "3V0RF": "/3V0"}
# the adjustable LD39200: regulator -> (top resistor, bottom resistor, bypass capacitor, output rail, input rail)
LDO_ADJ = {"U22": ("R43", "R44", "C96", "5V", "5V6"), "U23": ("R45", "R46", "C97", "1V8", "3V8"),
           "U24": ("R47", "R48", "C99", "3V3A", "3V8")}
TPS_PARTS = dict(reg="U21", top="R306", bot="R307", css="C95", cff="C309", rail="10V")


# ---- capacitors ---------------------------------------------------------------------------------------------------
def _bucks():
    """analysis/31_power/bucks.py (the DC-bias curve and the part temperatures of ana-01); needs kicad-cli."""
    if "ana01_bucks" in sys.modules:
        return sys.modules["ana01_bucks"]
    spec = importlib.util.spec_from_file_location("ana01_bucks", ROOT / "analysis" / "31_power" / "bucks.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["ana01_bucks"] = m
    spec.loader.exec_module(m)
    return m


def part_temps(ref: str):
    """(cold, hot) local temperature of a part, C, from analysis/31_power/local_temperature.csv."""
    with LOCAL_T.open() as f:
        for r in csv.DictReader(f):
            if r["refdes"] == ref:
                return float(r["t_local_min_c"]), float(r["t_local_max_c"])
    raise KeyError(ref)


def cap_record(nl, ref: str, v_dc: float) -> dict:
    """One ceramic capacitor: nominal, the derated minimum that the files on hand can show, the bound without a
    DC-bias curve, the typical (curve at bias where a curve exists) and the maximum, farad. `v_dc` is the DC voltage
    across it."""
    bk = _bucks()
    mpn = nl.comps[ref]["mpn"]
    c = B.NLM.farads(nl.comps[ref]["value"])
    m = re.match(r"CL\d\d([ABC])\d\d\d([KMJ])", mpn)
    tol = CAP_TOL[m.group(2)] if m else 0.20
    dielectric = m.group(1) if m else "A"
    has_curve = mpn == bk.BIAS_CURVE_MPN
    bias = bk.bias_change(v_dc) if has_curve else None
    t_lo, t_hi = part_temps(ref)
    rec = dict(ref=ref, mpn=mpn, nominal_f=c, tol=tol, dielectric={"A": "X5R", "B": "X7R", "C": "C0G"}[dielectric],
               v_dc=v_dc, bias_change=bias, has_curve=has_curve, tol_assumed=m is None,
               t_local_c=[t_lo, t_hi], t_rated_max_c=CLASS_T_MAX[dielectric],
               out_of_rating=bool(t_hi > CLASS_T_MAX[dielectric]))
    rec["bound_min_f"] = c * (1 - tol) * (1 - CLASS_TCC)                     # no bias applied: an upper bound of the minimum
    rec["min_f"] = (c * (1 + bias) * (1 - tol) * (1 - CLASS_TCC)) if has_curve else 0.0
    rec["typ_f"] = c * (1 + bias) if has_curve else c
    rec["max_f"] = c * (1 + tol) * (1 + CLASS_TCC)
    return rec


def rail_caps(nl, rail: str) -> dict:
    """Capacitance from the rail's net to GND, uF: min / typ / max over the capacitors of the export."""
    net, v = RAIL_NET[rail], NOM[rail]
    recs = []
    for ref, pin in nl.nets[net]:
        if ref.startswith("C") and ref in nl.comps and re.match(r"^\s*[0-9]", nl.comps[ref]["value"]) \
                and nl.byref[ref].get("2" if pin == "1" else "1") == "GND":
            recs.append(cap_record(nl, ref, v))
    recs.sort(key=lambda r: int(re.sub(r"\D", "", r["ref"])))
    return {"net": net, "v_dc": v, "refs": [r["ref"] for r in recs],
            "curve_refs": [r["ref"] for r in recs if r["has_curve"]],
            "out_of_rating": [r["ref"] for r in recs if r["out_of_rating"]],
            "uF": {k: sum(r[k + "_f"] for r in recs) * 1e6 for k in ("min", "typ", "max")},
            "uF_bound_min": sum(r["bound_min_f"] for r in recs) * 1e6,
            "caps": recs}


# ---- resistors ----------------------------------------------------------------------------------------------------
def res_record(nl, ref: str) -> dict:
    """Resistor with its tolerance (the MPN code letter) and the span over its local temperature (TCR from 25 C)."""
    mpn = nl.comps[ref]["mpn"]
    r = B.NLM.ohms(nl.comps[ref]["value"])
    tol = R_TOL[mpn[6]]
    t_lo, t_hi = part_temps(ref)
    dt = max(abs(t_lo - 25.0), abs(t_hi - 25.0))
    lo, hi = r * (1 - tol) * (1 - R_TCR * dt), r * (1 + tol) * (1 + R_TCR * dt)
    return dict(ref=ref, mpn=mpn, ohm=r, tol=tol, t_local_c=[t_lo, t_hi], min_ohm=lo, max_ohm=hi)


# ---- hand solution ------------------------------------------------------------------------------------------------
def tau_bypass(r_top: float, c_byp: float) -> float:
    """tau = R1 CBYP, s."""
    return r_top * c_byp


def v_final(vref: float, r_top: float, r_bot: float) -> float:
    return vref * (1.0 + r_top / r_bot)


def t_to_level(v: float, vref: float, vf: float, tau: float) -> float:
    """Time for the output to reach `v` after the reference has settled, s (CBYP charging through R1)."""
    return tau * math.log((vf - vref) / (vf - v))


def rise_90(vnom: float, vref: float, r_top: float, r_bot: float, c_byp: float) -> float:
    """Enable to 90 % of the nominal output, s, apart from the reference's own ramp (Figure 23, 0.2 ms)."""
    return t_to_level(0.9 * vnom, vref, v_final(vref, r_top, r_bot), tau_bypass(r_top, c_byp))


def tss_tps(c_nf: float) -> float:
    """TPS7A49 soft-start time, s: 1.4 ms per nF (equation 1)."""
    return TSS_PER_NF_MS * c_nf * 1e-3


# ---- the inputs from the netlist ---------------------------------------------------------------------------------
def ldo_adj_record(nl, reg: str) -> dict:
    top, bot, byp, rail, rin = LDO_ADJ[reg]
    rt, rb = res_record(nl, top), res_record(nl, bot)
    cb = cap_record(nl, byp, NOM[rail] - VREF_LD)               # the bias across CBYP at the end of the rise
    vnom = NOM[rail]
    out = dict(reg=reg, rail=rail, in_rail=rin, top=rt, bot=rb, cbyp=cb, vnom_v=vnom,
               vf_typ_v=v_final(VREF_LD, rt["ohm"], rb["ohm"]))
    # corners of the time constant: fast = smallest R1 and the capacitance that can be shown (nothing without a
    # curve); slow = largest R1 and the largest capacitance; typ = nominal parts
    out["c_f"] = dict(fast=cb["min_f"], typ=cb["typ_f"], slow=cb["max_f"], bound_min=cb["bound_min_f"])
    out["r_top_ohm"] = dict(fast=rt["min_ohm"], typ=rt["ohm"], slow=rt["max_ohm"])
    out["tau_s"] = dict(fast=rt["min_ohm"] * cb["min_f"], typ=rt["ohm"] * cb["typ_f"], slow=rt["max_ohm"] * cb["max_f"],
                        bound_min=rt["min_ohm"] * cb["bound_min_f"])
    out["t90_s"] = {k: rise_90(vnom, VREF_LD, out["r_top_ohm"][k if k != "bound_min" else "fast"],
                              rb["ohm"], out["c_f"][k]) for k in ("fast", "typ", "slow", "bound_min")}
    return out


def tps_record(nl) -> dict:
    p = TPS_PARTS
    rt, rb = res_record(nl, p["top"]), res_record(nl, p["bot"])
    css = cap_record(nl, p["css"], VFB_TPS)                      # the NR/SS pin ends at VREF = 1.19 V
    cff = cap_record(nl, p["cff"], NOM["10V"] - VFB_TPS)
    vout = VFB_TPS * (1.0 + rt["ohm"] / rb["ohm"])
    tss = {"fast": tss_tps(css["bound_min_f"] * 1e9), "typ": tss_tps(css["typ_f"] * 1e9), "slow": tss_tps(css["max_f"] * 1e9)}
    return dict(reg=p["reg"], top=rt, bot=rb, css=css, cff=cff, vout_typ_v=vout, tss_s=tss,
                tau_cff_s=rt["ohm"] * cff["typ_f"],
                note="the sheet gives the equation (typical) and no spread of tSS; the fast corner is the capacitor's "
                     "tolerance and class bound (no DC-bias curve on file, at most 1.2 V across it)")


def inputs(nl=None) -> dict:
    nl = nl or B.read()
    rails = {r: rail_caps(nl, r) for r in RAIL_NET}
    d = {"source": "kicad/fmcw3.kicad_sch via analysis/31_power/netlist.py; DC-bias curve analysis/31_power/dcbias_cl21a106.csv; "
                   "temperatures analysis/31_power/local_temperature.csv",
         "rails": rails, "ldo_adj": {reg: ldo_adj_record(nl, reg) for reg in LDO_ADJ}, "tps": tps_record(nl),
         "nom_v": NOM}
    return d


def write_inputs(nl=None) -> Path:
    INPUTS.parent.mkdir(exist_ok=True)
    INPUTS.write_text(json.dumps(inputs(nl), separators=(",", ":"), default=float))
    return INPUTS


def load_inputs() -> dict:
    """The inputs the last native run wrote; regenerated when kicad-cli is on PATH (so a changed schematic shows)."""
    import shutil
    if "d" not in _CACHE:
        if shutil.which("kicad-cli"):
            write_inputs()
        _CACHE["d"] = json.loads(INPUTS.read_text())
    return _CACHE["d"]


_CACHE: dict = {}


def rail_caps_uF(inp: dict, k: str) -> dict:
    """Capacitance per rail, uF, for the corner k in min / typ / max (the dict powerup.netlist wants)."""
    return {r: v["uF"][k] for r, v in inp["rails"].items()}


# ---- the LTspice models -------------------------------------------------------------------------------------------
LD39ADJ = """.subckt LD39ADJ in en out adj pg params: vref=0.5 vnom=3.3 td=30u tau=55u von=1.2 voff=0.5 vdo=0.25 ilim=3.5 vpgmin=1.25 vinmin=1.25 gm=1000
Vone one 0 1
Sen one enb en 0 SWEN
Ren enb 0 1k
.model SWEN SW(Ron=1 Roff=1G Vt={(von+voff)/2} Vh={(von-voff)/2})
Bd d 0 V=delay(V(enb)*limit((V(in)-vinmin)*20,0,1),{td})
Rt d r {tau/1u}
Cr r 0 1u
Cadj adj 0 1p
Bo in out I=limit({gm}*(vref*V(r)-V(adj)),0,{ilim})*limit((V(in)-vdo-V(out))/20m,0,1)
Spg pg x 0 out SWPG
Spg2 x 0 in 0 SWV
.model SWPG SW(Ron=%g Roff=1G Vt={-0.86*vnom} Vh={0.06*vnom})
.model SWV SW(Ron=0.1 Roff=1G Vt={vpgmin} Vh=0.01)
.ends
""" % P.PG_RON

TPS7A49 = """.subckt TPS7A49 in out params: vset=10.07 tss=14m vinmin=3 vdo=0.333 ilim=0.309 gm=10
Cr r 0 1u
Bq 0 r I=limit((V(in)-vinmin)*10,0,1)*limit((1-V(r))*1000,0,1)*1u/{tss}-limit((vinmin-V(in))*10,0,1)*V(r)/1
Etgt tgt 0 VALUE={vset*min(V(r),1)}
Bo in out I=limit({gm}*(V(tgt)-V(out)),0,{ilim})*limit((V(in)-vdo-V(out))/20m,0,1)
.ends
"""


def ldo_adj_lines(reg: str, rec: dict, corner: str, fit: dict, p: dict, vin: str, en: str, out: str, pg: str,
                  ld_t90_ms: float, vref_scale: float = 1.0) -> list:
    """The netlist lines of one adjustable LD39200 with its divider and bypass capacitor, from the board values at the
    corner (`fast` / `typ` / `slow`). The reference ramp is Figure 23's fit scaled to `ld_t90_ms`."""
    top, bot, byp, _, _ = LDO_ADJ[reg]
    k = ld_t90_ms * 1e3 / fit["t90_us"]
    td, tau = fit["td_us"] * k, fit["tau_us"] * k
    adj = "adj" + reg[1:]
    lines = ["X%s %s %s %s %s %s LD39ADJ PARAMS: vref=%g vnom=%g td=%gu tau=%gu von=%g voff=%g vdo=%g ilim=%g vpgmin=%g" % (
        reg, vin, en, out, adj, pg, VREF_LD * vref_scale, rec["vnom_v"], td, tau, p["von"], P.EN_VIL, P.VDO, P.ILIM_LDO,
        p["vpgmin"]),
        "%s %s %s %.6g" % (top, out, adj, rec["r_top_ohm"][corner]),
        "%s %s 0 %.6g" % (bot, adj, rec["bot"]["ohm"])]
    c = rec["c_f"][corner]
    if c > 0:
        lines.append("%s %s %s %.6g" % (byp, out, adj, c))
    return lines


# ---- the focused check (runs in the sim image) -----------------------------------------------------------------
def read_fig24():
    rows = list(csv.DictReader(open(FIG24)))
    return np.array([float(r["t_ms"]) for r in rows]), np.array([float(r["vout_v"]) for r in rows])


def _single_ldo_text(reg_lines: list, vin_v: float, load_r: float, cout_uf: float, vout_nom: float, t_stop_ms: float,
                     en_hi: float = 2.0) -> str:
    return "\n".join(["* ana-02 step 2: one adjustable LD39200 alone", P.LD39, LD39ADJ,
                      "Vin vin 0 %g" % vin_v, "Ven en 0 PWL(0 0 10u 0 11u %g)" % en_hi,
                      "Cout out 0 %gu" % cout_uf, "Rload out 0 %g" % load_r] + reg_lines +
                     [".options plotwinsize=0 gmin=1e-12 abstol=1e-10 method=gear",
                      ".tran 0 %gm 0 %gu" % (t_stop_ms, min(20.0, t_stop_ms * 5.0)), ".end", ""])


LOAD_A = {"U22": 0.220, "U23": 0.097, "U24": 0.036}      # load of each regulator alone, A (ana-01)
VIN_V = {"U22": 5.6, "U23": 3.81, "U24": 3.81}            # its input, held steady, V


def ldo_bench_text(rec_like: dict, corner: str, fit: dict, vin_v: float, load_a: float, cout_uf: float,
                   t_stop_ms: float, reg: str = "U24") -> str:
    """The netlist of one adjustable LD39200 alone (EN steps at 10 us): what sim_one_ldo runs and circuits.py commits."""
    p = dict(von=P.EN_VIL, vpgmin=1.25)
    lines = ldo_adj_lines(reg, rec_like, corner, fit, p, "vin", "en", "out", "pg", ld_t90_ms=P.T90_LD_MS[0] * 1.8)
    return _single_ldo_text(lines, vin_v, rec_like["vnom_v"] / load_a, cout_uf, rec_like["vnom_v"], t_stop_ms)


def board_ldo_text(inp: dict, fit: dict, reg: str, corner: str) -> str:
    """The bench of a board regulator (U22, U23, U24) at a corner: the divider and capacitors of the export, derated."""
    rec = inp["ldo_adj"][reg]
    cout = inp["rails"][rec["rail"]]["uF"]["typ"]
    return ldo_bench_text(rec, corner, fit, VIN_V[reg], LOAD_A[reg], cout, max(60.0, rec["t90_s"]["slow"] * 1e3 * 2.5 + 20), reg=reg)


def tps_bench_text(inp: dict, corner: str) -> str:
    """U21 (TPS7A4901) alone: 12 V rising in 1 ms, the output ramps with the NR/SS reference over tSS."""
    tp = inp["tps"]
    cout = inp["rails"]["10V"]["uF"]["typ"]
    return "\n".join(["* ana-02 step 2: TPS7A4901 alone", TPS7A49, "Vin vin 0 PWL(0 0 1m 12)",
                      "XU21 vin out TPS7A49 PARAMS: vset=%g tss=%gm vinmin=%g vdo=%g ilim=%g" % (
                          tp["vout_typ_v"], tp["tss_s"][corner] * 1e3, VIN_MIN_TPS, VDO_TPS[0], ILIM_TPS),
                      "Cout out 0 %gu" % cout, "Rload out 0 %g" % (tp["vout_typ_v"] / 1.66e-3),
                      ".options plotwinsize=0 gmin=1e-12 abstol=1e-10 method=gear",
                      ".tran 0 %gm 0 20u" % (tp["tss_s"][corner] * 1e3 * 1.6 + 5), ".end", ""])


def sim_one_ldo(tag: str, rec_like: dict, corner: str, fit: dict, vin_v: float, load_a: float, cout_uf: float,
                t_stop_ms: float, reg: str = "U24") -> dict:
    """EN steps at 10 us; returns the time of 10 %, 90 % of vnom and the settled output."""
    text = ldo_bench_text(rec_like, corner, fit, vin_v, load_a, cout_uf, t_stop_ms, reg)
    raw, _ = P.run(text, tag, timeout=300)
    t = P.time_axis(raw)
    y = P.wave(raw, "V(out)")
    v = rec_like["vnom_v"]
    t0 = 10e-6
    return {"t10_ms": (P.first_cross(t, y, 0.1 * v) - t0) * 1e3, "t90_ms": (P.first_cross(t, y, 0.9 * v) - t0) * 1e3,
            "v_end": float(y[-1]), "trace_t_ms": ((t - t0) * 1e3)[::40].round(3).tolist(), "trace_v": y[::40].round(4).tolist()}


def sim_main() -> int:
    P.setup_wine()
    P.WORK.mkdir(parents=True, exist_ok=True)
    inp = load_inputs()
    fit = P.fit_ld39200()
    res = {"source": "analysis/32_sequencing/startup.py", "fit_fig23": fit, "board": {}, "fig24": {}, "tps": {}}
    # Figures 23 and 24 of the sheet: VIN 3.7 V, VOUT 3.3 V, 100 mA, CIN = COUT = 10 uF, CBYP 0 and 470 nF
    ts = SENSE_TEST
    for tag, cb in (("fig23", 0.0), ("fig24", ts["cbyp"])):
        rec = dict(vnom_v=ts["vout"], r_top_ohm=dict(typ=ts["r1"]), bot=dict(ohm=ts["r2"]), c_f=dict(typ=cb))
        r = sim_one_ldo("a02_" + tag, rec, "typ", fit, ts["vin"], ts["iout"], ts["cout"] * 1e6, 160.0 if cb else 2.0)
        res["fig24" if cb else "fig23"] = r
    t_fig, v_fig = read_fig24()
    i90 = int(np.argmax(v_fig >= 0.9 * 3.3))
    res["fig24"]["t90_figure_ms"] = float(t_fig[i90])
    res["fig24"]["t90_hand_ms"] = rise_90(3.3, VREF_LD, ts["r1"], ts["r2"], ts["cbyp"]) * 1e3
    res["fig24"]["rms_vs_figure_v"] = float(np.sqrt(np.mean(
        (np.interp(t_fig, res["fig24"]["trace_t_ms"], res["fig24"]["trace_v"]) - v_fig) ** 2)))
    # each board regulator alone at its corners: input steady, load from ana-01, capacitance derated
    for reg, rec in inp["ldo_adj"].items():
        res["board"][reg] = {}
        cout = inp["rails"][rec["rail"]]["uF"]["typ"]
        for corner in ("fast", "typ", "slow"):
            res["board"][reg][corner] = sim_one_ldo("a02_%s_%s" % (reg, corner), rec, corner, fit, VIN_V[reg], LOAD_A[reg], cout,
                                                    max(60.0, rec["t90_s"]["slow"] * 1e3 * 2.5 + 20), reg=reg)
            res["board"][reg][corner]["t90_hand_ms"] = rec["t90_s"][corner] * 1e3
    # U21 alone: 12 V rising in 1 ms, the output ramps with the NR/SS reference over tSS
    tp = inp["tps"]
    cout = inp["rails"]["10V"]["uF"]["typ"]
    for corner in ("fast", "typ", "slow"):
        text = tps_bench_text(inp, corner)
        raw, _ = P.run(text, "a02_tps_" + corner, timeout=300)
        t, y = P.time_axis(raw), P.wave(raw, "V(out)")
        v = tp["vout_typ_v"]
        t10, t90 = P.first_cross(t, y, 0.1 * v), P.first_cross(t, y, 0.9 * v)
        res["tps"][corner] = {"tss_hand_ms": tp["tss_s"][corner] * 1e3, "t10_ms": t10 * 1e3, "t90_ms": t90 * 1e3,
                              "ramp_10_90_ms": (t90 - t10) * 1e3, "v_end": float(y[-1])}
    OUT.write_text(json.dumps(res, separators=(",", ":"), default=float))
    f = res["fig24"]
    print("Figure 23 model t90 %.3f ms; Figure 24 model t90 %.2f ms, hand %.2f ms, figure %.2f ms, rms %.3f V" % (
        res["fig23"]["t90_ms"], f["t90_ms"], f["t90_hand_ms"], f["t90_figure_ms"], f["rms_vs_figure_v"]))
    for reg, d in res["board"].items():
        print(reg, {k: (round(x["t90_ms"], 2), round(x["t90_hand_ms"], 2)) for k, x in d.items()})
    print("U21", {k: (round(x["ramp_10_90_ms"], 2), round(0.8 * x["tss_hand_ms"], 2)) for k, x in res["tps"].items()})
    print("wrote", OUT.relative_to(ROOT))
    return 0


def main() -> int:
    if "--inputs" in sys.argv:
        p = write_inputs()
        d = json.loads(p.read_text())
        for reg, r in d["ldo_adj"].items():
            print("%s %s: R1 %s %.4g ohm, CBYP %s %.4g nF (bias curve: %s), tau typ %.2f ms (fast %.2f, slow %.2f, bound %.2f), "
                  "t90 typ %.1f ms (slow %.1f)" % (
                      reg, r["rail"], r["top"]["ref"], r["top"]["ohm"], r["cbyp"]["ref"], r["cbyp"]["nominal_f"] * 1e9,
                      "yes" if r["cbyp"]["has_curve"] else "none on file", r["tau_s"]["typ"] * 1e3, r["tau_s"]["fast"] * 1e3, r["tau_s"]["slow"] * 1e3,
                      r["tau_s"]["bound_min"] * 1e3, r["t90_s"]["typ"] * 1e3, r["t90_s"]["slow"] * 1e3))
        t = d["tps"]
        print("U21: Vout %.2f V, tSS typ %.1f ms (%.1f to %.1f)" % (t["vout_typ_v"], t["tss_s"]["typ"] * 1e3,
                                                                  t["tss_s"]["fast"] * 1e3, t["tss_s"]["slow"] * 1e3))
        for r, v in d["rails"].items():
            print("%-5s %9.3f / %9.3f / %9.3f uF (min / typ / max)  out of rating: %s" % (
                r, v["uF"]["min"], v["uF"]["typ"], v["uF"]["max"], " ".join(v["out_of_rating"]) or "-"))
        return 0
    return sim_main()


if __name__ == "__main__":
    sys.exit(main())
