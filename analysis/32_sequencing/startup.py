"""ana-02 step 2 (audit-corrected): the start-up of every regulator of the 2-RX as built, the capacitors at their derated values.

What this file holds
  inputs()        the board facts the start-up needs, from the export of kicad/ (powerup_board.py): the feedback dividers and
                  the bypass capacitors C96, C97, C99 of the three adjustable LD39200 (U22, U23, U24), the soft-start
                  capacitor C95 and feed-forward C309 of the TPS7A4901 (U21), the capacitance on every regulator output, each
                  capacitor at its minimum / typical / maximum value, the temperature of each part (analysis/31_power/
                  local_temperature.csv, clamped at the part's rated maximum as ana-12 does) and the corners of each
                  adjustable regulator found by searching every sign combination (adj_corners). Written to
                  sim/startup_inputs.json (the sim image has LTspice but no kicad-cli, so the native run writes it).
  LD39ADJ         an LTspice behavioural model of the adjustable LD39200 with its ADJ pin brought out, so that the divider
                  R1 / R2 and the bypass capacitor CBYP from OUT to ADJ are the board's own parts. The reference rises as the
                  fit of Figure 23 (no CBYP, st-ld39200-datasheet p.13); the error amplifier drives the pass element to hold
                  ADJ on the reference, up to the short-circuit current ISC (3.5 A typical, p.7: the only figure); CBYP couples
                  the output step into ADJ, so the output can only rise as CBYP is charged through R1. IADJ (100 nA typical,
                  p.6) is a current into the pin; an ESD diode from GND to ADJ (assumed, as the LTC2292 clamps) stands for the
                  pin's protection when CBYP pulls ADJ below ground at turn-off (audit item 7).
  TPS7A49         the TPS7A4901 of U21: the output follows the NR/SS reference, which C95 ramps exponentially with tau in
                  proportion to C (fitted to Figure 20, p10: fit_fig20; equation 1's tSS = 1.4 ms/nF x C is where it ends).
  fig24 / board   the focused check: the model against Figures 23 and 24 of the sheet, then each board regulator alone.

The hand solution (written again, independently, in tests/test_sequencing.py)
  CBYP across R1 and ADJ held on VREF by the loop:  C dVout/dt + (Vout - VREF) / R1 = VREF / R2 + IADJ
  so  Vout(t) = Vf - (Vf - VREF) exp(-t / tau),  Vf = VREF (1 + R1 / R2) + IADJ R1,  tau = R1 CBYP,
  and the time to a level V is  t(V) = tau ln((Vf - VREF) / (Vf - V)).  "t90" here is t(0.9 VNOM) from the moment the
  reference has settled (the reference itself takes the 0.18 ms of Figure 23); the ramp DS181 Table 7 judges (GND to 90 %)
  is that plus the reference's own rise.
  Figure 24 (CBYP 470 nF, VOUT 3.3 V): R2 = 10 kohm and R1 = 56 kohm are the sheet's own noise-test divider (p.6),
  tau = 26.3 ms, t(90 %) = 56.3 ms against 56.7 ms read from the figure.

Corners (the goal's audit rule: the worst corner is found, not assumed). For each adjustable regulator every sign combination
of R1 tolerance and TCR sign, R2 tolerance and TCR sign, VADJ (+-2 %), IADJ (+-100 nA), the capacitor (bounded minimum or
physical maximum) and the board temperature (cold or hot end of each part's local temperature, ana-12's clamp at the rated
maximum) is evaluated, 256 cases, for three temperature cases (bucks.CASES: ambient, local_typ, local_worst); the corner that
gives the slowest and the fastest 90 % time and the lowest and highest final value is kept, with its signs.

Capacitors. A ceramic takes its tolerance (the letter of the Samsung part number), its class (X5R and X7R: +-15 %, the part's
sheet) and the DC bias. The only DC-bias curve on file is the CL21A106KAYNNN (analysis/31_power/dcbias_cl21a106.csv). A part with
no curve takes the bounded loss of seqdata.CAP_BIAS_RULE (twice the curve's loss at the same fraction of the rated voltage, at
most 80 %), never zero capacitance; its typical value is the nominal (no loss known). The maximum of every class II part is the
nominal plus tolerance with no bias (seqdata.CAP_MAX_RULE): no +15 % above nominal.

Commands, from the repo root
    ./run --native python3 analysis/32_sequencing/startup.py --inputs            write sim/startup_inputs.json and print
    ./run --native python3 analysis/32_sequencing/startup.py --inputs --check    compare with the committed file; write nothing
    ./run --sim-batch python3 -u analysis/32_sequencing/startup.py               the focused check -> sim/startup.json
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import itertools
import json
import math
import os
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

os.environ.setdefault("RX1_PU_WORK", "/tmp/ana02_sequencing_sim")
sys.path.insert(0, str(HERE))
import powerup_board as B  # noqa: E402
import powerup_sim as P  # noqa: E402
import seqdata as D  # noqa: E402

DATA = whatif.data_dir(HERE)
INPUTS = DATA / "sim" / "startup_inputs.json"
OUT = DATA / "sim" / "startup.json"
FIG24 = HERE / "ld39200_fig24.csv"
LOCAL_T = ROOT / "analysis" / "31_power" / "local_temperature.csv"
DCBIAS = ROOT / "analysis" / "31_power" / "dcbias_cl21a106.csv"

# ---- datasheet numbers: seqdata.py (one definition with sheet and page) --------------------------------------------------
VREF_LD = D.LD_VADJ
VREF_LD_TOL = D.LD_VOUT_TOL
IADJ = D.LD_IADJ
SENSE_TEST = dict(r2=10e3, r1=56e3, cbyp=470e-9, cout=10e-6, vin=3.7, iout=0.1, vout=3.3,
                  src="st-ld39200-datasheet p.6 (eN test: R2 10 kohm, R1 = (VOUT - 0.5) x 20 kohm) and Figure 24 p.13")
TSS_PER_NF_MS = D.TPS_TSS_PER_NF_MS
VFB_TPS = D.TPS_VFB
VIN_MIN_TPS = D.TPS_VIN_OP[0]
VDO_TPS = (D.TPS_VDO["typ"], D.TPS_VDO["max"])
ILIM_TPS = D.TPS_ILIM
CAP_TOL = D.CAP_TOL_LETTER
CLASS_TCC = {"A": D.X5R_TCC, "B": D.X5R_TCC, "C": 0.0}               # X5R, X7R +-15 %; C0G +-30 ppm/C (counted as 0)
CLASS_T_MAX = {"A": D.X5R_MAX_C, "B": 125.0, "C": 125.0}
R_TCR = D.DS31.R_TCR
R_TOL = {"F": 0.01, "J": 0.05}
NOM = dict(P.NOM, **{"5V": 5.0, "10V": 10.0, "3V0RF": 3.0})
RAIL_NET = {"12V": "/power/12V", "3V8": "/3V8", "5V6": "/power/5V6", "1V0": "/1V0", "3V0": "/fpga/adc/3V0",
            "3V3A": "/3V3A", "1V8": "/1V8", "3V3D": "/3V3D", "5V": "/5V", "10V": "/10V", "3V0RF": "/3V0"}
# the adjustable LD39200: regulator -> (top resistor, bottom resistor, bypass capacitor, output rail, input rail)
LDO_ADJ = {"U22": ("R43", "R44", "C96", "5V", "5V6"), "U23": ("R45", "R46", "C97", "1V8", "3V8"),
           "U24": ("R47", "R48", "C99", "3V3A", "3V8")}
TPS_PARTS = dict(reg="U21", top="R306", bot="R307", css="C95", cff="C309", rail="10V")
CASES = ("ambient", "local_typ", "local_worst")
HEADLINE_CASE = "local_worst"


# ---- temperatures ------------------------------------------------------------------------------------------------------
def _bucks():
    """analysis/31_power/bucks.py (the DC-bias curve, the temperature cases and their clamp); needs kicad-cli."""
    if "ana01_bucks" in sys.modules:
        return sys.modules["ana01_bucks"]
    spec = importlib.util.spec_from_file_location("ana01_bucks", ROOT / "analysis" / "31_power" / "bucks.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["ana01_bucks"] = m
    spec.loader.exec_module(m)
    return m


TEMP_REFS = ("R15", "R43", "R44", "R45", "R46", "R47", "R48", "R306", "R307")   # stored in the inputs for the sim image


def part_temps(ref: str, case: str = HEADLINE_CASE):
    """(cold, hot) temperature of a part, C, in one of bucks.CASES, a resistor clamped at its rated maximum (ana-12).
    Natively from bucks.part_temps; in the sim image (no kicad-cli) from the table the native run stored in the inputs."""
    import shutil
    if shutil.which("kicad-cli"):
        return tuple(_bucks().part_temps(ref, case))
    return tuple(load_inputs()["part_temps"][ref][case])


def part_temps_raw(ref: str):
    """(cold, hot) local temperature of the worst-case board, unclamped (for the out-of-rating flags)."""
    with LOCAL_T.open() as f:
        for r in csv.DictReader(f):
            if r["refdes"] == ref:
                return float(r["t_local_min_c"]), float(r["t_local_max_c"])
    raise KeyError(ref)


# ---- capacitors ---------------------------------------------------------------------------------------------------------
def _curve():
    with DCBIAS.open() as f:
        rows = [(float(r["dc_volts"]), float(r["delta_c_percent"]) / 100.0) for r in csv.DictReader(f)]
    return [x for x, _ in rows], [y for _, y in rows]


def curve_loss(v: float, rated_v: float) -> float:
    """Loss (positive fraction) the one curve on file gives at the same fraction of its rating as v of rated_v."""
    xs, ys = _curve()
    return -float(np.interp(v / rated_v * D.CAP_BIAS_RULE["rated_ref_v"], xs, ys))


def bias_loss_bound(v: float, rated_v: float) -> float:
    """seqdata.CAP_BIAS_RULE: at most twice the curve's loss at the same fraction of the rating, never more than 80 %."""
    r = D.CAP_BIAS_RULE
    return min(r["cap"], r["scale"] * curve_loss(v, rated_v))


def cap_record(nl, ref: str, v_dc: float) -> dict:
    """One ceramic capacitor: nominal, minimum (tolerance, class and DC bias: the vendor curve, or the bounded loss of a part
    with no curve), typical (curve at bias, or nominal) and the physical maximum (nominal + tolerance, no bias), farad."""
    bk = _bucks()
    mpn = nl.comps[ref]["mpn"]
    c = B.NLM.farads(nl.comps[ref]["value"])
    m = re.match(r"CL\d\d([ABC])\d\d\d([KMJ])", mpn)
    tol = CAP_TOL[m.group(2)] if m else 0.20
    dielectric = m.group(1) if m else "A"
    rated = D.CAP_RATED_V.get(mpn)
    has_curve = mpn == bk.BIAS_CURVE_MPN
    if dielectric == "C":
        bias, loss_bound = 0.0, 0.0
    elif has_curve:
        bias = bk.bias_change(v_dc)
        loss_bound = -bias
    else:
        bias = None
        loss_bound = bias_loss_bound(v_dc, rated) if rated else D.CAP_BIAS_RULE["cap"]
    tcc = CLASS_TCC[dielectric]
    t_lo, t_hi = part_temps_raw(ref)
    rec = dict(ref=ref, mpn=mpn, nominal_f=c, tol=tol, dielectric={"A": "X5R", "B": "X7R", "C": "C0G"}[dielectric],
               rated_v=rated, v_dc=v_dc, bias_change=bias, has_curve=has_curve, tol_assumed=m is None,
               bias_loss_bound=loss_bound, t_local_c=[t_lo, t_hi], t_rated_max_c=CLASS_T_MAX[dielectric],
               out_of_rating=bool(t_hi > CLASS_T_MAX[dielectric]))
    rec["bound_min_f"] = c * (1 - tol) * (1 - tcc)                        # no bias: the old upper bound of the minimum
    rec["min_f"] = c * (1 - tol) * (1 - tcc) * (1 - loss_bound)
    rec["typ_f"] = c * (1 + bias) if bias is not None else c
    rec["max_f"] = c * (1 + tol)
    rec["min_rule"] = ("vendor curve" if has_curve else ("C0G: no bias" if dielectric == "C" else
                       "no curve on file: bounded loss %.0f %% (seqdata.CAP_BIAS_RULE)" % (100 * loss_bound)))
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


# ---- resistors ----------------------------------------------------------------------------------------------------------
def res_record(nl, ref: str) -> dict:
    """Resistor with its tolerance (the MPN code letter), TCR and its temperatures in each case (clamped at 155 C)."""
    mpn = nl.comps[ref]["mpn"]
    r = B.NLM.ohms(nl.comps[ref]["value"])
    tol = R_TOL[mpn[6]]
    temps = {c: part_temps(ref, c) for c in CASES}
    t_lo, t_hi = temps[HEADLINE_CASE]
    dt = max(abs(t_lo - 25.0), abs(t_hi - 25.0))
    return dict(ref=ref, mpn=mpn, ohm=r, tol=tol, tcr=R_TCR, temps_c=temps, t_local_c=[t_lo, t_hi],
                t_local_raw_c=list(part_temps_raw(ref)),
                min_ohm=r * (1 - tol) * (1 - R_TCR * dt), max_ohm=r * (1 + tol) * (1 + R_TCR * dt))


def r_at(rec: dict, s_tol: int, s_tcr: int, t: float) -> float:
    """Resistance with the tolerance sign s_tol, the TCR sign s_tcr (|TCR| <= 100 ppm/C, either sign) at temperature t."""
    return rec["ohm"] * (1 + s_tol * rec["tol"]) * (1 + s_tcr * rec["tcr"] * (t - 25.0))


# ---- hand solution ------------------------------------------------------------------------------------------------------
def tau_bypass(r_top: float, c_byp: float) -> float:
    """tau = R1 CBYP, s."""
    return r_top * c_byp


def v_final(vref: float, r_top: float, r_bot: float, iadj: float = 0.0) -> float:
    return vref * (1.0 + r_top / r_bot) + iadj * r_top


def t_to_level(v: float, vref: float, vf: float, tau: float) -> float:
    """Time for the output to reach `v` after the reference has settled, s (CBYP charging through R1); inf if never."""
    if vf <= v:
        return math.inf
    return tau * math.log((vf - vref) / (vf - v))


def rise_90(vnom: float, vref: float, r_top: float, r_bot: float, c_byp: float, iadj: float = 0.0) -> float:
    """Reference settled to 90 % of the nominal output, s (the reference's own ramp, Figure 23, 0.18 ms, comes on top)."""
    return t_to_level(0.9 * vnom, vref, v_final(vref, r_top, r_bot, iadj), tau_bypass(r_top, c_byp))


def tss_tps(c_nf: float) -> float:
    """TPS7A49 soft-start time, s: 1.4 ms per nF (equation 1). Kept as the sheet's end of the ramp; the model ramps with
    tau_tps (Figure 20)."""
    return TSS_PER_NF_MS * c_nf * 1e-3


def fit_fig20() -> dict:
    """TPS7A49 Figure 20 (p10; CNR/SS 10 nF): the points of tps7a49_fig20.csv against VOUT = Vend (1 - exp(-t / tau)), tau
    by least squares on -ln(1 - v / Vend) between 5 % and 95 % (through the origin: no delay). Returns tau, tau per nF, the
    figure's own 10 % and 90 % times, the model's 10 to 90 % (tau ln 9) and the rms difference over every point."""
    fig = D.TPS_FIG20
    pts = [(float(r["t_ms"]), float(r["vout_v"])) for r in csv.DictReader((HERE / fig["csv"]).open())]
    vf = fig["vout_v"]
    s = [(t, -math.log(1.0 - v / vf)) for t, v in pts if 0.05 < v / vf < 0.95]
    tau = sum(t * t for t, _ in s) / sum(t * y for t, y in s)

    def cross(f):
        return next(t0 + (t1 - t0) * (f * vf - v0) / (v1 - v0) for (t0, v0), (t1, v1) in zip(pts, pts[1:]) if v0 < f * vf <= v1)
    rms = math.sqrt(sum((v - vf * (1 - math.exp(-t / tau))) ** 2 for t, v in pts) / len(pts))
    return dict(tau_ms=tau, tau_per_nf_ms=tau / fig["cnr_nf"], t10_fig_ms=cross(0.1), t90_fig_ms=cross(0.9),
                ramp_fig_ms=cross(0.9) - cross(0.1), ramp_model_ms=tau * math.log(9.0), rms_v=rms, vend_v=vf,
                n_points=len(pts), cnr_nf=fig["cnr_nf"])


def tau_tps(c_nf: float) -> float:
    """TPS7A49 reference time constant, s: Figure 20's fitted tau scaled in proportion to CNR/SS (as equation 1 scales)."""
    return fit_fig20()["tau_per_nf_ms"] * c_nf * 1e-3


SIGN_NAMES = ("R1 tol", "R1 TCR", "R2 tol", "R2 TCR", "VADJ", "IADJ")


def adj_cases(rt: dict, rb: dict, cb: dict, case: str, cmin_f=None, cmax_f=None):
    """Every combination (2^6 signs x 2 capacitors x 2 board temperatures) of an adjustable LD39200, as parameter dicts."""
    cmin = cb["min_f"] if cmin_f is None else cmin_f
    cmax = cb["max_f"] if cmax_f is None else cmax_f
    out = []
    for s in itertools.product((-1, 1), repeat=6):
        for ci, c in (("min", cmin), ("max", cmax)):
            for ti in (0, 1):
                t1, t2 = rt["temps_c"][case][ti], rb["temps_c"][case][ti]
                r1, r2 = r_at(rt, s[0], s[1], t1), r_at(rb, s[2], s[3], t2)
                vref = VREF_LD * (1 + s[4] * VREF_LD_TOL)
                out.append(dict(r1=r1, r2=r2, vref=vref, iadj=s[5] * IADJ, c=c, signs=list(s), c_end=ci,
                                board="cold" if ti == 0 else "hot", t1_c=t1, t2_c=t2))
    return out


def adj_corners(rt: dict, rb: dict, cb: dict, vnom: float, case: str = HEADLINE_CASE, cmin_f=None, cmax_f=None) -> dict:
    """The corners of one adjustable regulator found by evaluating every combination (adj_cases): slow / fast = longest /
    shortest t90, vf_min / vf_max = lowest / highest final value; typ = the nominal parts."""
    rows = adj_cases(rt, rb, cb, case, cmin_f, cmax_f)
    for r in rows:
        r["vf"] = v_final(r["vref"], r["r1"], r["r2"], r["iadj"])
        r["t90_s"] = t_to_level(0.9 * vnom, r["vref"], r["vf"], r["r1"] * r["c"])
    typ = dict(r1=rt["ohm"], r2=rb["ohm"], vref=VREF_LD, iadj=0.0, c=cb["typ_f"], signs=[0] * 6, c_end="typ", board="25 C")
    typ["vf"] = v_final(typ["vref"], typ["r1"], typ["r2"])
    typ["t90_s"] = t_to_level(0.9 * vnom, typ["vref"], typ["vf"], typ["r1"] * typ["c"])
    return {"typ": typ, "slow": max(rows, key=lambda r: r["t90_s"]), "fast": min(rows, key=lambda r: r["t90_s"]),
            "vf_min": min(rows, key=lambda r: r["vf"]), "vf_max": max(rows, key=lambda r: r["vf"]), "n_evaluated": len(rows)}


# ---- the inputs from the netlist -----------------------------------------------------------------------------------------
def ldo_adj_record(nl, reg: str) -> dict:
    top, bot, byp, rail, rin = LDO_ADJ[reg]
    rt, rb = res_record(nl, top), res_record(nl, bot)
    cb = cap_record(nl, byp, NOM[rail] - VREF_LD)               # the bias across CBYP at the end of the rise
    vnom = NOM[rail]
    out = dict(reg=reg, rail=rail, in_rail=rin, top=rt, bot=rb, cbyp=cb, vnom_v=vnom,
               vf_typ_v=v_final(VREF_LD, rt["ohm"], rb["ohm"]))
    out["by_case"] = {c: adj_corners(rt, rb, cb, vnom, c) for c in CASES}
    out["corners"] = out["by_case"][HEADLINE_CASE]
    k = out["corners"]
    out["c_f"] = dict(fast=k["fast"]["c"], typ=cb["typ_f"], slow=k["slow"]["c"], bound_min=cb["bound_min_f"])
    out["r_top_ohm"] = dict(fast=k["fast"]["r1"], typ=rt["ohm"], slow=k["slow"]["r1"])
    out["tau_s"] = {c: k[c]["r1"] * k[c]["c"] for c in ("fast", "typ", "slow")}
    out["t90_s"] = {c: k[c]["t90_s"] for c in ("fast", "typ", "slow")}
    out["t90_by_case_s"] = {c: {e: out["by_case"][c][e]["t90_s"] for e in ("fast", "slow")} for c in CASES}
    return out


def tps_record(nl) -> dict:
    p = TPS_PARTS
    rt, rb = res_record(nl, p["top"]), res_record(nl, p["bot"])
    css = cap_record(nl, p["css"], VFB_TPS)                      # the NR/SS pin ends at VREF = 1.19 V
    cff = cap_record(nl, p["cff"], NOM["10V"] - VFB_TPS)
    vout = VFB_TPS * (1.0 + rt["ohm"] / rb["ohm"])
    tss = {"fast": tss_tps(css["min_f"] * 1e9), "typ": tss_tps(css["typ_f"] * 1e9), "slow": tss_tps(css["max_f"] * 1e9)}
    tau = {"fast": tau_tps(css["min_f"] * 1e9), "typ": tau_tps(css["typ_f"] * 1e9), "slow": tau_tps(css["max_f"] * 1e9)}
    return dict(reg=p["reg"], top=rt, bot=rb, css=css, cff=cff, vout_typ_v=vout, tss_s=tss, tau_s=tau, fig20=fit_fig20(),
                tau_cff_s=rt["ohm"] * cff["typ_f"],
                note="the sheet gives the equation (typical) and no spread of tSS; the corners are the capacitor's: bounded "
                     "minimum (tolerance, class and the bounded DC-bias loss) and physical maximum (nominal + tolerance)")


def inputs(nl=None) -> dict:
    nl = nl or B.read()
    rails = {r: rail_caps(nl, r) for r in RAIL_NET}
    return {"source": "kicad/fmcw3.kicad_sch via analysis/31_power/netlist.py; DC-bias curve analysis/31_power/dcbias_cl21a106.csv; "
                      "temperatures analysis/31_power/local_temperature.csv (clamped at the rated maximum, bucks.part_temps)",
            "rails": rails, "ldo_adj": {reg: ldo_adj_record(nl, reg) for reg in LDO_ADJ}, "tps": tps_record(nl),
            "nom_v": NOM, "cases": list(CASES), "headline_case": HEADLINE_CASE,
            "part_temps": {r: {c: list(part_temps(r, c)) for c in CASES} for r in TEMP_REFS},
            "cap_rules": {"min_no_curve": D.ASSUMED["CAP_BIAS_RULE"], "max": D.ASSUMED["CAP_MAX_RULE"]}}


def inputs_text(nl=None) -> str:
    return json.dumps(inputs(nl), separators=(",", ":"), default=float)


def write_inputs(nl=None) -> Path:
    INPUTS.parent.mkdir(parents=True, exist_ok=True)
    INPUTS.write_text(inputs_text(nl))
    return INPUTS


def check_inputs(nl=None) -> list:
    """Differences between the committed sim/startup_inputs.json and what the export gives now ([] when up to date)."""
    if not INPUTS.exists():
        return ["%s is missing" % INPUTS.relative_to(ROOT)]
    new = json.loads(inputs_text(nl))
    old = json.loads(INPUTS.read_text())
    bad = []

    def walk(a, b, path):
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                if k not in a or k not in b:
                    bad.append("%s.%s only in the %s" % (path, k, "committed file" if k in b else "export"))
                else:
                    walk(a[k], b[k], path + "." + str(k))
        elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b)):
                walk(x, y, "%s[%d]" % (path, i))
        elif isinstance(a, float) and isinstance(b, (int, float)):
            if not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-15):
                bad.append("%s: %r now, %r committed" % (path, a, b))
        elif a != b:
            bad.append("%s: %r now, %r committed" % (path, a, b))
    walk(new, old, "startup_inputs")
    return bad


def load_inputs() -> dict:
    """The inputs the last native run wrote (never rewritten here: `startup.py --inputs` regenerates them explicitly)."""
    if "d" not in _CACHE:
        _CACHE["d"] = json.loads(INPUTS.read_text())
    return _CACHE["d"]


_CACHE: dict = {}


def rail_caps_uF(inp: dict, k: str) -> dict:
    """Capacitance per rail, uF, for the corner k in min / typ / max."""
    return {r: v["uF"][k] for r, v in inp["rails"].items()}


# ---- the LTspice models -------------------------------------------------------------------------------------------------
LD39ADJ = """.subckt LD39ADJ in en out adj pg params: vref=0.5 vnom=3.3 td=30u tau=55u von=1.2 voff=0.5 vdo=0.25 ilim=3.5 vpgmin=1.25 vinmin=1.25 gm=1000 iadj=0
Vone one 0 1
Sen one enb en 0 SWEN
Ren enb 0 1k
.model SWEN SW(Ron=1 Roff=1G Vt={(von+voff)/2} Vh={(von-voff)/2})
Bd d 0 V=delay(V(enb)*limit((V(in)-vinmin)*20,0,1),{td})
Rt d r {tau/1u}
Cr r 0 1u
Cadj adj 0 1p
Biadj adj 0 I={iadj}
Bo in out I=limit({gm}*(vref*V(r)-V(adj)),0,{ilim})*limit((V(in)-vdo-V(out))/20m,0,1)
Spg pg x 0 out SWPG
Spg2 x 0 in 0 SWV
.model SWPG SW(Ron=%g Roff=1G Vt={-0.86*vnom} Vh={0.06*vnom})
.model SWV SW(Ron=0.1 Roff=1G Vt={vpgmin} Vh=0.01)
.ends
.model DADJ D(Is=1e-14 N=1 Rs=5 Cjo=0)
""" % P.PG_RON

# The TPS7A4901 regulates its FB pin to the NR/SS reference (vfb x the normalised reference r); the divider R306 / R307 and
# the feed-forward capacitor C309 (across R306) are board parts outside the subcircuit (ana-02 audit review fix: C309 was
# left out until 2026-12-13). The transconductance is gm x vset / vfb at FB, so the loop gain at OUT is gm whatever the divider.
TPS7A49 = """.subckt TPS7A49 in out fb params: vset=10.07 vfb=1.185 tau=3.35m vinmin=3 vdo=0.333 ilim=0.309 gm=10
Cr r 0 1u
Bq 0 r I=limit((V(in)-vinmin)*10,0,1)*max(1-V(r),0)*1u/{tau}-limit((vinmin-V(in))*10,0,1)*V(r)/1
Etgt tgt 0 VALUE={vfb*min(V(r),1)}
Bo in out I=limit({gm*vset/vfb}*(V(tgt)-V(fb)),0,{ilim})*limit((V(in)-vdo-V(out))/20m,0,1)
.ends
"""


def tps_lines(tp: dict, corner: str, vin: str, out: str, fb: str) -> list:
    """U21 with its divider and feed-forward capacitor at a corner (fast / typ / slow): the reference's tau from C95 and C309
    at the same end of their range (min / typ / max), R306 and R307 nominal (the set point is not what the start-up checks)."""
    cff = tp["cff"][{"fast": "min_f", "typ": "typ_f", "slow": "max_f"}[corner]]
    return ["XU21 %s %s %s TPS7A49 PARAMS: vset=%g vfb=%g tau=%gm vinmin=%g vdo=%g ilim=%g" % (
                vin, out, fb, tp["vout_typ_v"], VFB_TPS, tp["tau_s"][corner] * 1e3, VIN_MIN_TPS, VDO_TPS[0], ILIM_TPS),
            "%s %s %s %.6g" % (TPS_PARTS["top"], out, fb, tp["top"]["ohm"]),
            "%s %s 0 %.6g" % (TPS_PARTS["bot"], fb, tp["bot"]["ohm"]),
            "%s %s %s %.6g" % (TPS_PARTS["cff"], out, fb, cff)]


def ldo_adj_lines(reg: str, rec: dict, corner: str, fit: dict, p: dict, vin: str, en: str, out: str, pg: str,
                  ld_t90_ms: float) -> list:
    """The netlist lines of one adjustable LD39200 with its divider and bypass capacitor at a corner of rec["corners"]
    (typ, fast, slow, vf_min, vf_max: R1, R2, VADJ, IADJ and CBYP of that corner). The reference ramp is Figure 23's fit
    scaled to `ld_t90_ms`."""
    top, bot, byp, _, _ = LDO_ADJ[reg]
    k = ld_t90_ms * 1e3 / fit["t90_us"]
    td, tau = fit["td_us"] * k, fit["tau_us"] * k
    adj = "adj" + reg[1:]
    cc = rec["corners"][corner]
    lines = ["X%s %s %s %s %s %s LD39ADJ PARAMS: vref=%.6g vnom=%g td=%gu tau=%gu von=%g voff=%g vdo=%g ilim=%g vpgmin=%g iadj=%g" % (
        reg, vin, en, out, adj, pg, cc["vref"], rec["vnom_v"], td, tau, p["von"], P.EN_VIL, P.VDO, D.LD_ISC,
        p["vpgmin"], cc["iadj"]),
        "%s %s %s %.6g" % (top, out, adj, cc["r1"]),
        "%s %s 0 %.6g" % (bot, adj, cc["r2"]),
        "Dadj%s 0 %s DADJ" % (reg, adj)]           # the ADJ pin's ESD diode to GND (assumed; the sheet shows none)
    if cc["c"] > 0:
        lines.append("%s %s %s %.6g" % (byp, out, adj, cc["c"]))
    return lines


# ---- the focused check (runs in the sim image) ------------------------------------------------------------------------
def read_fig24():
    rows = list(csv.DictReader(open(FIG24)))
    return np.array([float(r["t_ms"]) for r in rows]), np.array([float(r["vout_v"]) for r in rows])


def _single_ldo_text(reg_lines: list, vin_v: float, load_r: float, cout_uf: float, vout_nom: float, t_stop_ms: float,
                     en_hi: float = 2.0) -> str:
    return "\n".join(["* ana-02 step 2: one adjustable LD39200 alone", P.LD39, LD39ADJ,
                      "Vin vin 0 %g" % vin_v, "Ven en 0 PWL(0 0 10u 0 11u %g)" % en_hi,
                      "Cout out 0 %gu" % cout_uf, "Rload out 0 %g" % load_r] + reg_lines +
                     [".options plotwinsize=0 gmin=1e-12 abstol=1e-10 method=gear",
                      ".save V(out) V(adj%s)" % reg_lines[0].split()[0][2:],
                      ".tran 0 %gm 0 %gu" % (t_stop_ms, min(20.0, t_stop_ms * 5.0)), ".end", ""])


LOAD_A = {"U22": 0.220, "U23": 0.097, "U24": 0.036}      # load of each regulator alone, A (ana-01)
VIN_V = {"U22": 5.6, "U23": 3.81, "U24": 3.81}            # its input, held steady, V
FIG23_T90_MS = None                                       # Figure 23's 90 % time, from the fit (powerup_sim.fit_ld39200)


def fig23_t90_ms(fit=None) -> float:
    """Figure 23's typical 90 % time of the reference (no CBYP), ms, from the fit of the read points: the only start-up time
    the sheet gives (0.18 ms); the corner set uses it for every LD39200 (no spread is published)."""
    fit = fit or P.fit_ld39200()
    return fit["t90_us"] * 1e-3


def ldo_bench_text(rec_like: dict, corner: str, fit: dict, vin_v: float, load_a: float, cout_uf: float,
                   t_stop_ms: float, reg: str = "U24") -> str:
    """The netlist of one adjustable LD39200 alone (EN steps at 10 us): what sim_one_ldo runs and circuits.py commits."""
    p = dict(von=P.EN_VIL, vpgmin=1.25)
    lines = ldo_adj_lines(reg, rec_like, corner, fit, p, "vin", "en", "out", "pg", ld_t90_ms=fig23_t90_ms(fit))
    return _single_ldo_text(lines, vin_v, rec_like["vnom_v"] / load_a, cout_uf, rec_like["vnom_v"], t_stop_ms)


def board_ldo_text(inp: dict, fit: dict, reg: str, corner: str) -> str:
    """The bench of a board regulator (U22, U23, U24) at a corner: the divider and capacitors of the export, derated."""
    rec = inp["ldo_adj"][reg]
    cout = inp["rails"][rec["rail"]]["uF"]["typ"]
    return ldo_bench_text(rec, corner, fit, VIN_V[reg], LOAD_A[reg], cout, max(60.0, rec["t90_s"]["slow"] * 1e3 * 2.5 + 20), reg=reg)


def tps_bench_text(inp: dict, corner: str) -> str:
    """U21 (TPS7A4901) alone: 12 V rising in 1 ms, FB follows the NR/SS reference (exponential, tau fitted to Figure 20 and
    scaled with C95) through the board's R306, R307 and C309."""
    tp = inp["tps"]
    cout = inp["rails"]["10V"]["uF"]["typ"]
    return "\n".join(["* ana-02 step 2: TPS7A4901 alone with R306, R307 and C309", TPS7A49, "Vin vin 0 PWL(0 0 1m 12)"]
                     + tps_lines(tp, corner, "vin", "out", "fb") +
                     ["Cout out 0 %gu" % cout, "Rload out 0 %g" % (tp["vout_typ_v"] / 1.66e-3),
                      ".options plotwinsize=0 gmin=1e-12 abstol=1e-10 method=gear", ".save V(out)",
                      ".tran 0 %gm 0 20u" % (tp["tau_s"][corner] * 1e3 * 8 + 5), ".end", ""])


def tps_fig20_text(inp: dict) -> str:
    """The model at Figure 20's own conditions (p10: CNR/SS 10 nF, VIN 3 V, VOUT = VFB with FB on OUT, no divider and no
    feed-forward capacitor, 100 mA, COUT 10 uF): what the figure can be compared with (the board's 10V cannot: it has C309)."""
    f = D.TPS_FIG20
    tau = tau_tps(f["cnr_nf"])
    return "\n".join(["* ana-02 audit: TPS7A4901 at Figure 20's conditions (FB on OUT, no divider, no C309)", TPS7A49,
                      "Vin vin 0 PWL(0 0 10u 3)",
                      # the figure is drawn at VIN 3 V, the bottom of the operating range (the model's vinmin): the
                      # input gate is set below it here so the reference ramps as the figure shows it does
                      "XU21 vin out out TPS7A49 PARAMS: vset=%g vfb=%g tau=%gm vinmin=%g vdo=%g ilim=%g" % (
                          VFB_TPS, VFB_TPS, tau * 1e3, 1.5, VDO_TPS[0], ILIM_TPS),
                      "Cout out 0 10u", "Rload out 0 %g" % (VFB_TPS / 0.1),
                      ".options plotwinsize=0 gmin=1e-12 abstol=1e-10 method=gear", ".save V(out)",
                      ".tran 0 %gm 0 20u" % (tau * 1e3 * 8), ".end", ""])


def fig_rec(cb: float) -> dict:
    ts = SENSE_TEST
    return dict(vnom_v=ts["vout"], corners={"typ": dict(r1=ts["r1"], r2=ts["r2"], vref=VREF_LD, iadj=0.0, c=cb)})


def sim_one_ldo(text: str, vnom: float) -> dict:
    """EN steps at 10 us; returns the time of 10 %, 90 % of vnom and the settled output."""
    import simcache
    r = simcache.run(text, ["V(out)"])
    t, y = np.abs(np.array(r["t"], dtype=float)), np.array(r["V(out)"], dtype=float)
    t0 = 10e-6
    k = max(1, len(t) // 600)                     # the stored trace only is thinned; the crossings use every point
    return {"t10_ms": (P.first_cross(t, y, 0.1 * vnom) - t0) * 1e3, "t90_ms": (P.first_cross(t, y, 0.9 * vnom) - t0) * 1e3,
            "v_end": float(y[-1]), "trace_t_ms": ((t[::k] - t0) * 1e3).round(3).tolist(), "trace_v": y[::k].round(4).tolist()}


def sim_main(jobs: int) -> int:
    import simcache
    inp = load_inputs()
    fit = P.fit_ld39200()
    res = {"source": "analysis/32_sequencing/startup.py", "fit_fig23": fit, "board": {}, "fig24": {}, "tps": {}}
    ts = SENSE_TEST
    J = []
    for tag, cb in (("fig23", 0.0), ("fig24", ts["cbyp"])):
        J.append((("fig", tag), ldo_bench_text(fig_rec(cb), "typ", fit, ts["vin"], ts["iout"], ts["cout"] * 1e6,
                                               160.0 if cb else 2.0), ts["vout"]))
    for reg, rec in inp["ldo_adj"].items():
        for corner in ("fast", "typ", "slow"):
            J.append((("board", reg, corner), board_ldo_text(inp, fit, reg, corner), rec["vnom_v"]))
    out = simcache.pmap(lambda j: (j[0], sim_one_ldo(j[1], j[2])), J, jobs)
    for key, r in out:
        if key[0] == "fig":
            res[key[1]] = r
        else:
            res["board"].setdefault(key[1], {})[key[2]] = dict(r, t90_hand_ms=inp["ldo_adj"][key[1]]["t90_s"][key[2]] * 1e3)
    t_fig, v_fig = read_fig24()
    i90 = int(np.argmax(v_fig >= 0.9 * 3.3))
    res["fig24"]["t90_figure_ms"] = float(t_fig[i90])
    res["fig24"]["t90_hand_ms"] = rise_90(3.3, VREF_LD, ts["r1"], ts["r2"], ts["cbyp"]) * 1e3
    res["fig24"]["rms_vs_figure_v"] = float(np.sqrt(np.mean(
        (np.interp(t_fig, res["fig24"]["trace_t_ms"], res["fig24"]["trace_v"]) - v_fig) ** 2)))
    tp = inp["tps"]

    def one_tps(corner):
        r = simcache.run(tps_bench_text(inp, corner), ["V(out)"])
        t, y = np.abs(np.array(r["t"], dtype=float)), np.array(r["V(out)"], dtype=float)
        v = tp["vout_typ_v"]
        t10, t90 = P.first_cross(t, y, 0.1 * v), P.first_cross(t, y, 0.9 * v)
        return corner, {"tss_hand_ms": tp["tss_s"][corner] * 1e3, "tau_hand_ms": tp["tau_s"][corner] * 1e3,
                        "t10_ms": t10 * 1e3, "t90_ms": t90 * 1e3,
                        "ramp_10_90_ms": (t90 - t10) * 1e3, "v_end": float(y[-1])}
    res["tps"] = dict(simcache.pmap(one_tps, ("fast", "typ", "slow"), jobs))
    # the model at Figure 20's conditions (FB on OUT, no C309): the comparison with the figure (ana-02 audit review fix)
    r = simcache.run(tps_fig20_text(inp), ["V(out)"])
    t, y = np.abs(np.array(r["t"], dtype=float)), np.array(r["V(out)"], dtype=float)
    # 10 and 90 % of the settled output, as the figure is read (the 100 mA load leaves the model's loop 10 mV low)
    t10, t90 = P.first_cross(t, y, 0.1 * float(y[-1])), P.first_cross(t, y, 0.9 * float(y[-1]))
    res["tps_fig20"] = {"t10_ms": t10 * 1e3, "t90_ms": t90 * 1e3, "ramp_10_90_ms": (t90 - t10) * 1e3, "v_end": float(y[-1]),
                        "tau_ms": tau_tps(D.TPS_FIG20["cnr_nf"]) * 1e3}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, separators=(",", ":"), default=float))
    f = res["fig24"]
    print("Figure 23 model t90 %.3f ms; Figure 24 model t90 %.2f ms, hand %.2f ms, figure %.2f ms, rms %.3f V" % (
        res["fig23"]["t90_ms"], f["t90_ms"], f["t90_hand_ms"], f["t90_figure_ms"], f["rms_vs_figure_v"]))
    for reg, d in res["board"].items():
        print(reg, {k: (round(x["t90_ms"], 2), round(x["t90_hand_ms"], 2)) for k, x in d.items()})
    print("U21", {k: (round(x["ramp_10_90_ms"], 2), round(math.log(9.0) * x["tau_hand_ms"], 2)) for k, x in res["tps"].items()},
          "at Figure 20's conditions %.2f ms" % res["tps_fig20"]["ramp_10_90_ms"])
    print("wrote", OUT.relative_to(ROOT) if OUT.is_relative_to(ROOT) else OUT)
    return 0


def print_inputs(d: dict) -> None:
    for reg, r in d["ldo_adj"].items():
        k = r["corners"]
        print("%s %s: R1 %s %.4g ohm, CBYP %s %.4g nF (%s), t90 typ %.1f ms; worst (%s) fast %.1f / slow %.1f ms; Vf %.4f to %.4f V" % (
            reg, r["rail"], r["top"]["ref"], r["top"]["ohm"], r["cbyp"]["ref"], r["cbyp"]["nominal_f"] * 1e9,
            r["cbyp"]["min_rule"], k["typ"]["t90_s"] * 1e3, d["headline_case"], k["fast"]["t90_s"] * 1e3,
            k["slow"]["t90_s"] * 1e3, k["vf_min"]["vf"], k["vf_max"]["vf"]))
        print("      slow corner signs (%s): %s, C %s, board %s" % (", ".join(SIGN_NAMES), k["slow"]["signs"],
                                                                   k["slow"]["c_end"], k["slow"]["board"]))
    t = d["tps"]
    print("U21: Vout %.2f V, tau typ %.2f ms (%.2f to %.2f; Figure 20 fit), equation 1 tSS typ %.1f ms" % (
        t["vout_typ_v"], t["tau_s"]["typ"] * 1e3, t["tau_s"]["fast"] * 1e3, t["tau_s"]["slow"] * 1e3, t["tss_s"]["typ"] * 1e3))
    for r, v in d["rails"].items():
        print("%-5s %9.3f / %9.3f / %9.3f uF (min / typ / max)  out of rating: %s" % (
            r, v["uF"]["min"], v["uF"]["typ"], v["uF"]["max"], " ".join(v["out_of_rating"]) or "-"))


def main(argv=None) -> int:
    ap = whatif.parser(__doc__)
    ap.add_argument("--inputs", action="store_true", help="the board facts (native, needs kicad-cli) -> sim/startup_inputs.json")
    ap.add_argument("--jobs", type=int, default=3, help="parallel LTspice runs (at most 4)")
    a = ap.parse_args(argv)
    if a.inputs:
        if a.check:
            bad = check_inputs()
            for b in bad[:30]:
                print("stale:", b)
            print("startup_inputs: %s" % ("up to date (nothing written)" if not bad else "%d differences; run "
                  "`./run --native python3 analysis/32_sequencing/startup.py --inputs` to regenerate" % len(bad)))
            return 1 if bad else 0
        if a.show:
            print_inputs(json.loads(inputs_text()))
            return 0
        p = write_inputs()
        print_inputs(json.loads(p.read_text()))
        print("wrote", p)
        return 0
    if a.show:
        d = json.loads(OUT.read_text())
        print(json.dumps({k: d[k] for k in ("fig23", "fig24")}, default=float)[:2000])
        return 0
    return sim_main(min(4, a.jobs))


if __name__ == "__main__":
    whatif.early(__doc__)
    sys.exit(main())
