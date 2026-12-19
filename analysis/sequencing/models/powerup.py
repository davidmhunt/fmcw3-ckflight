"""SEQ-01: power-up ramps, overshoot and order of the FPGA and ADC rails (`brd-03` step 2).

The deck (`deck(corner)`) is the 2-RX board's own supply tree built from the netlist, the power hand-over and the datasheet constants, with the behavioural blocks of
`analysis/_shared/sim/spice/regulators_seq.lib` for U17 to U25, U39, U50 and U51 (no vendor model; none for the ST LD39200 is on file, P36, and no TI PSpice model is used):

  12 V source -> series resistance (A-SRC) -> the 12 V input capacitance of power.yaml (rail + jack) -> U17 (1V0), U18 (3V8), U19 (5V6), U21 (10V, soft start CNR/SS = C95)
  3V8 -> U20 (3V0), U39 (ADC_3V0), U24 (3V3A, ADJ network R47 R48 C99), U23 (1V8, ADJ network R45 R46 C97, EN from U50), U25 (3V3D, EN from the U23 PG net)
  5V6 -> U22 (5V, ADJ network R43 R44 C96).  U50 (3V8, senses 1V0) drives U23 EN (R308 pull-up); U51 (3V8, senses 1V8) and the U23 PG output share the net R104 pulls up, which is U25 EN.

Every adjustable output is set by the board's own divider on the regulator's reference: the start-up of U22, U23 and U24 with the 470 nF capacitor across the top resistor is the circuit's own
(`tau = Rtop x Cbyp`, the capacitor pulling ADJ up with the output until the divider settles). Rails are loaded by the hand-over's direct loads as resistances `Vnom / I` (A-LOAD: every
load on, current proportional to voltage; a bound for the PA and mixer, which are off at power-up) and capacitances from its `output_capacitance` (derated, min / typ / max).

The start from zero volts is the phenomenon: every source and node is at 0 V at t = 0 (the `.op` of the deck is the all-off state, not `uic`), the 12 V source then rises in `tr`.
Settling is checked: each rail's last 5 % of the run must stay within `SETTLE_BAND` of its final value, and the final values must equal the power hand-over's set points (typical) and lie inside its
`rated_bound` band over the tolerance corners.
"""
from __future__ import annotations

import math
import re
from typing import Any

import numpy as np

from analysis._shared import netlist as NL
from analysis._shared.parts import ld39200 as LD
from analysis._shared.parts import lmr51420 as LM
from analysis._shared.parts import lp5907 as LP
from analysis._shared.parts import tps7a49 as TP
from analysis.sequencing import inputs as IN
from analysis.sequencing import parts_seq as P

R_SRC_OHM = 0.1               # A-SRC: adapter cable and plug resistance in series with the 12 V source (no value on file; it limits inrush only)
TSTOP_S = 0.45
TMAX_S = 10e-6
OS_FLOOR_V = 1e-5              # an excess of the peak over the settled value below 10 uV is the settling window (a mean over the last 5 %), not an overshoot
SETTLE_BAND = 0.001           # final 5 % of the run within 0.1 % of the final value
SET_POINT_TOL_V = 0.002       # typical corner against power.yaml nominal
C_BYP_BIAS_LOSS = 0.40        # A-CBYP: bound on the bias loss of the 470 nF X5R 10 V capacitor (no bias curve of CL05A474KP5NNNC on file); the 25 V CL21A106 curve at the same share of rated voltage gives 31 %
DUTY_MAX = 0.98               # ti-lmr51420-datasheet p1: 98 % maximum duty cycle
LD_ILIM_A = P.LD_ISC_TYP_A    # st-ld39200-datasheet p7 Table 5: ISC typ 3.5 A, no min or max (P23)
RAILS = ("1V0", "3V8", "5V6", "10V", "5V", "1V8", "3V3A", "3V3D", "3V0", "ADC_3V0")
NODE = {"12V": "n12", "1V0": "n1v0", "3V8": "n3v8", "5V6": "n5v6", "10V": "n10v", "5V": "n5v", "1V8": "n1v8", "3V3A": "n3v3a", "3V3D": "n3v3d", "3V0": "n3v0", "ADC_3V0": "nadc"}
FPGA_RAILS = {"1V0": "VCCINT and VCCBRAM", "1V8": "VCCAUX", "3V3D": "VCCO (the 3.3 V HR banks)"}
ADC_RAILS = {"ADC_3V0": "LTC2292 U8 VDD (through U39)", "3V3D": "LTC2292 U8 OVDD (shared with the FPGA VCCO)", "3V3A": "U45 (LT6232) amplifier and PLL U1 AVDD"}
BUCKS = {"U17": "1V0", "U18": "3V8", "U19": "5V6"}
ADJ_LDOS = {"U22": ("5V6", "5V"), "U23": ("3V8", "1V8"), "U24": ("3V8", "3V3A")}
FIXED_LDOS = {"U20": ("3V8", "3V0"), "U39": ("3V8", "ADC_3V0"), "U25": ("3V8", "3V3D")}

# corners: each physical quantity takes one value per corner (s = +1 slows the start: larger R x C, later UVLO, longer tSS, heavier load, larger output capacitance)
CORNERS: dict[str, dict[str, Any]] = {
    "typ": dict(v12="typ", tr=1e-3, s=0, caps="typ", load="typ", sup="typ", note="typical parts at 12.0 V, 1 ms plug-in"),
    "v12min": dict(v12="min", tr=1e-3, s=0, caps="typ", load="typ", sup="typ", note="typical parts, 12 V at its power.yaml minimum"),
    "v12max": dict(v12="max", tr=1e-3, s=0, caps="typ", load="typ", sup="typ", note="typical parts, 12 V at its power.yaml maximum"),
    "slow": dict(v12="min", tr=1e-3, s=1, caps="max", load="max", sup="slow", note="12 V minimum, every start-up timing, UVLO, resistor, capacitor, load and supervisor value at its slow side"),
    "fast": dict(v12="max", tr=1e-4, s=-1, caps="min", load="typ", sup="fast", note="12 V maximum, 0.1 ms plug-in, every start-up value at its fast side"),
    "plug10": dict(v12="typ", tr=10e-3, s=0, caps="typ", load="typ", sup="typ", note="typical parts, 10 ms plug-in (A-PLUG)"),
    "plug100": dict(v12="typ", tr=100e-3, s=0, caps="typ", load="typ", sup="typ", note="typical parts, 100 ms plug-in (A-PLUG)"),
    "plug100_slow": dict(v12="min", tr=100e-3, s=1, caps="max", load="max", sup="slow", note="12 V minimum, 100 ms plug-in, every value at its slow side"),
    "ld_early": dict(v12="typ", tr=1e-3, s=0, caps="typ", load="typ", sup="typ", en=("early", "late"), note="typical parts; the LD39200 enable thresholds at their lowest (0.5 V) and the LP5907's at their highest (1.2 V): U22 to U25 start as early as they can ahead of U20 and U39"),
    "ld_late": dict(v12="typ", tr=1e-3, s=0, caps="typ", load="typ", sup="typ", en=("late", "early"), note="typical parts; the LD39200 enable thresholds at their highest (1.2 V) and the LP5907's at their lowest (0.4 V): U20 and U39 start as early as they can ahead of U22 to U25"),
    "tol_lo": dict(v12="typ", tr=1e-3, s=0, caps="typ", load="typ", sup="typ", tol=-1, note="final values at their lowest: references at their sheet minimum, dividers 1 % to lower the output"),
    "tol_hi": dict(v12="typ", tr=1e-3, s=0, caps="typ", load="typ", sup="typ", tol=1, note="final values at their highest: references at their sheet maximum, dividers 1 % to raise the output"),
}
PA_LOAD_IDS = ("u14_vcc",)     # power.yaml rail_load_current load of the PA on 5V (QPA9501 VCC1 to VCC3); left out of the deck when the PA is off (removal corners `_pa0`: PA_EN low, shutdown current 8 uA, qorvo-qpa9501-datasheet p2, taken as 0)
PLUG = "A-PLUG: the adapter's plug-in time and bulk capacitance are not on file; the 12 V rise time is stated as a range, 0.1 ms (a hard contact) to 100 ms (a slow, bouncing or soft-started supply)"


def _f(x: float) -> str:
    return f"{x:.9g}"


def _tols(c: dict) -> dict:
    """The tolerance knobs of a corner: sign of the output offset (-1 low, +1 high), 0 typical."""
    return {"tol": c.get("tol", 0)}


EN_HYS_V = 0.05               # A-ENHYS: no enable hysteresis is stated by the LD39200, LP5907 or TPS7A4901 sheets; 50 mV keeps the comparator from chattering and moves no time by more than the ramp slope allows
# enable threshold of each family: the sheet states only the two ends (low-level maximum, high-level minimum); the device switches somewhere between them
EN_RANGE = {"ld": (P.LD_EN_LOW_MAX_V, P.LD_EN_HIGH_MIN_V), "lp": (P.LP_VIL_V, P.LP_VIH_V), "tps": (P.TPS_EN_LOW_MAX_V, P.TPS_EN_HIGH_MIN_V)}


def _enable_levels(c: dict, s: int) -> dict:
    """Rising and falling enable thresholds of the three LDO families in a corner: `early` the lowest the sheet allows, `late` the highest, `mid` halfway (no typical is stated)."""
    ld_k, lp_k = c.get("en", ({-1: "early", 0: "mid", 1: "late"}[s],) * 2)
    out = {}
    for fam, kind in (("ld", ld_k), ("lp", lp_k), ("tps", ld_k)):
        lo, hi = EN_RANGE[fam]
        r = {"early": lo, "mid": (lo + hi) / 2, "late": hi}[kind]
        out[f"{fam}_en_r"], out[f"{fam}_en_f"] = r, r - EN_HYS_V
    return out


def corner_values(c: dict) -> dict:
    """Numbers of a corner from the sources: 12 V, regulator timings, supervisor thresholds, all with their page in `parts_seq.py`, `_shared/parts` and the hand-overs."""
    s, tol = c["s"], c.get("tol", 0)
    v12 = {"typ": IN.rail_v("12V", "typ")["nom"], "min": IN.rail_v("12V", "ambient")["min"], "max": IN.rail_v("12V", "ambient")["max"]}[c["v12"]]
    pick = lambda lo, typ, hi: lo if s < 0 else (hi if s > 0 else typ)          # noqa: E731
    sup_slow = {"slow": 1, "fast": -1, "typ": 0}[c["sup"]]
    vit_sign = tol if tol else sup_slow
    return {
        "v12": v12, "tr": c["tr"],
        "tss": pick(P.LMR_TSS_MIN_S, P.LMR_TSS_TYP_S, P.LMR_TSS_MAX_S),
        "ur": pick(P.LMR_UVLO_R_TYP_V, P.LMR_UVLO_R_TYP_V, P.LMR_UVLO_R_MAX_V),
        "uf": pick(P.LMR_UVLO_F_TYP_V, P.LMR_UVLO_F_TYP_V, P.LMR_UVLO_F_MIN_V),
        "vfb": {-1: LM.VFB_MIN_V, 0: LM.VFB_TYP_V, 1: LM.VFB_MAX_V}[tol],
        "vadj": LD.VADJ_TYP_V * (1 + tol * LD.VADJ_TOL_TEMP),
        "vtps": TP.VFB_TYP_V * (1 + tol * TP.VOUT_TOL_TEMP),
        "fixed_tol": tol * LD.VOUT_FIXED_TOL_TEMP,
        "r_sign": tol if tol else s, "c_sign": s,
        **_enable_levels(c, s),
        "td": {"slow": P.SUP_TD_MAX_S, "typ": P.SUP_TD_TYP_S, "fast": P.SUP_TD_MIN_S}[c["sup"]],
        "vit_sign": vit_sign, "hys": {1: P.SUP_VHYS_MAX, 0: P.SUP_VHYS_TYP, -1: 0.0}[vit_sign],
        "ld_tau": P.LD_T90_FIG23_S / math.log(10), "lp_tau": P.LP_TON_TYP_S / math.log(20) if s <= 0 else P.LP_TON_MAX_S / math.log(20),
    }


def _cap_f(ref: str, caps: str) -> float:
    return IN.output_caps()[ref][{"min": "min_f", "typ": "typ_f", "max": "max_f"}[caps]]


def deck(name: str) -> str:
    """The ngspice deck of one corner."""
    c = CORNERS[name]
    k = corner_values(c)
    L = [f"* brd-03 SEQ-01 power-up, corner {name}: {c['note']}.",
         "* Generated by analysis/sequencing/models/powerup.py. All nodes are 0 V at t = 0 (the start from zero is the phenomenon): the .op is the all-off state, no uic.",
         ".include analysis/_shared/sim/spice/regulators_seq.lib", f".options method=gear reltol=1e-4 abstol=1e-9 vntol=1e-7 itl4=200",
         f"Vsrc src 0 PWL(0 0 {_f(k['tr'])} {_f(k['v12'])})", f"Rsrc src n12 {_f(R_SRC_OHM)}"]
    ic = IN.input_caps()
    cin = {"min": "min_f", "typ": "typ_f", "max": "max_f"}[c["caps"]]
    L += [f"Resr12 n12 n12c {_f(ic['rail']['esr_typ_ohm'])}", f"Cin12 n12c 0 {_f(ic['rail'][cin] + ic['jack'][cin])}"]
    L += tree(c, k)
    L += [f".tran {_f(TMAX_S)} {_f(TSTOP_S)} 0 {_f(TMAX_S)}"]
    return "\n".join(L) + "\n"


def tree(c: dict, k: dict, load: str = "r", ctl_c: float = 0.0) -> list[str]:
    """The supply tree below the 12 V node `n12` (regulators, their dividers, output capacitance, loads, supervisors and pull-ups) for the corner values `k`. `load` is the load model of every rail:
    `r` resistance Vnom / I (A-LOAD, current proportional to voltage) or `ci` constant current I down to half the nominal voltage and proportional below it (the faster discharge; used by SEQ-03), `h` full current above 70 % of the nominal voltage and none below 50 % (a load that stops at its own
    undervoltage lockout: the rail keeps its charge, the slow side). `load` may also be a dict rail -> style (the rest `r`).
    `ctl_c` is a capacitance (F) put on the two supervisor nets `nen` and `npg`: the removal deck has the supervisors' pull-down switch off while the pull-up rail collapses, and a node with no capacitance at all makes the
    solver's step collapse; the value (100 pF, the order of a gate input and its trace) is far below what moves a time in ms."""
    n = NL.read()
    adj = IN.adj_networks()
    rs, cs = k["r_sign"], k["c_sign"]
    L: list[str] = []
    # --- helper: output capacitance with its ESR and the direct load of a rail
    def rail_parts(ref: str, rail: str) -> list[str]:
        oc = IN.output_caps()[ref]
        node = NODE[rail]
        i = IN.direct_loads(rail, "typ" if c["load"] == "typ" else "max", exclude=PA_LOAD_IDS if c.get("pa", "on") == "off" else ())
        out = [f"Resr_{ref} {node} {node}c {_f(oc['esr_typ_ohm'])}", f"Cout_{ref} {node}c 0 {_f(_cap_f(ref, c['caps']))}"]
        style = load if isinstance(load, str) else load.get(rail, "r")
        if i > 0 and style == "r":
            out.append(f"Rld_{ref} {node} 0 {_f(IN.rail_v(rail, 'typ')['nom'] / i)}")
        elif i > 0 and style == "h":
            vn = IN.rail_v(rail, 'typ')['nom']
            out.append(f"Bld_{ref} {node} 0 I = {_f(i)}*min(1, max(0, (v({node}) - {_f(0.5 * vn)})/{_f(0.2 * vn)}))")
        elif i > 0:
            out.append(f"Bld_{ref} {node} 0 I = {_f(i)}*min(1, max(v({node}), 0)/{_f(0.5 * IN.rail_v(rail, 'typ')['nom'])})")
        return out

    # --- bucks (feedback divider is the board's own)
    for ref, rail in BUCKS.items():
        a = adj[ref]
        L += [f"X{ref} n12 {NODE[rail]} fb_{ref} 0 BUCK_SEQ PARAMS: VFB={_f(k['vfb'])} UR={_f(k['ur'])} UF={_f(k['uf'])} TSS={_f(k['tss'])} ILIM={_f(P.LMR_IHS_MIN_A)} ISINK={_f(P.LMR_ILS_NEG_A)} DMAX={DUTY_MAX}"
              f" ETA={_f(_eta(ref, rail))}",
              f"R_{a['top']} {NODE[rail]} fb_{ref} {_f(a['rtop_ohm'] * (1 + rs * a['rtop_tol']))}", f"R_{a['bot']} fb_{ref} 0 {_f(a['rbot_ohm'] * (1 - rs * a['rbot_tol']))}"] + rail_parts(ref, rail)
    # --- U21, 10V: TPS7A4901 linear soft start, EN tied to 12V; NR/SS capacitor C95 sets tSS = 1.4 ms/nF x C
    a = adj["U21"]
    css = NL.farads(n.comps["C95"]["value"])
    L += [f"XU21 n12 n12 {NODE['10V']} fb_U21 0 LDO_SEQ_RAMP PARAMS: VREF={_f(k['vtps'])} TSS={_f(P.TPS_TSS_MS_PER_NF * 1e-3 * css * 1e9)} ENR={_f(k['tps_en_r'])} ENF={_f(k['tps_en_f'])}"
          f" ILIM={_f(P.TPS_ILIM_TYP_A)} RDO={_f(TP.VDO_150MA_MAX_V / 0.15)}",
          f"R_{a['top']} {NODE['10V']} fb_U21 {_f(a['rtop_ohm'] * (1 + rs * a['rtop_tol']))}", f"R_{a['bot']} fb_U21 0 {_f(a['rbot_ohm'] * (1 - rs * a['rbot_tol']))}",
          f"C_{a['cap']} {NODE['10V']} fb_U21 {_f(a['cap_f'])}"] + rail_parts("U21", "10V")
    # --- fixed LDOs U20, U39 (LP5907, EN tied to VIN), U25 (LD39200 3.3 V, EN on the U23 PG net)
    for ref in ("U20", "U39"):
        vin, rail = FIXED_LDOS[ref]
        v = IN.fixed_vout(ref) * (1 + k["fixed_tol"] / LD.VOUT_FIXED_TOL_TEMP * LP.VOUT_TOL_TEMP)
        L += [f"X{ref} {NODE[vin]} {NODE[vin]} {NODE[rail]} {NODE[rail]} 0 LDO_SEQ PARAMS: VREF={_f(v)} TAU={_f(k['lp_tau'])} ENR={_f(k['lp_en_r'])} ENF={_f(k['lp_en_f'])}"
              f" ILIM={_f(P.LP_ISC_MIN_A)} RDO={_f(LP.VDO_SOT23_250MA_MAX_V / 0.25)} RDIS={_f(P.LP_RAD_OHM)}"] + rail_parts(ref, rail)
    v = IN.fixed_vout("U25") * (1 + k["fixed_tol"])
    L += [f"XU25 n3v8 npg n3v3d n3v3d 0 LDO_SEQ PARAMS: VREF={_f(v)} TAU={_f(k['ld_tau'])} ENR={_f(k['ld_en_r'])} ENF={_f(k['ld_en_f'])} ILIM={_f(LD_ILIM_A)} RDO={_f(LD.VDO_MAX_V / 2.0)}"] + rail_parts("U25", "3V3D")
    # --- adjustable LD39200: U22 (5V6 -> 5V), U23 (3V8 -> 1V8, EN from U50), U24 (3V8 -> 3V3A)
    for ref, (vin, rail) in ADJ_LDOS.items():
        a = adj[ref]
        en = "nen" if ref == "U23" else NODE[vin]            # U22 EN is on 5V6, U24 EN on 3V8 (netlist pin 6)
        cbyp = cbyp_f(a["cap_f"], cs)
        L += [f"X{ref} {NODE[vin]} {en} {NODE[rail]} fb_{ref} 0 LDO_SEQ PARAMS: VREF={_f(k['vadj'])} TAU={_f(k['ld_tau'])} ENR={_f(k['ld_en_r'])} ENF={_f(k['ld_en_f'])} ILIM={_f(LD_ILIM_A)} RDO={_f(LD.VDO_MAX_V / 2.0)}",
              f"R_{a['top']} {NODE[rail]} fb_{ref} {_f(a['rtop_ohm'] * (1 + rs * a['rtop_tol']))}", f"R_{a['bot']} fb_{ref} 0 {_f(a['rbot_ohm'] * (1 - rs * a['rbot_tol']))}",
              f"C_{a['cap']} {NODE[rail]} fb_{ref} {_f(cbyp)}"] + rail_parts(ref, rail)
    # --- supervisors and pull-ups
    for ref, sense, rail, net in (("U50", "1V0", "1V0", "nen"), ("U51", "1V8", "1V8", "npg")):
        vit = P.SUP_VIT_G09_V if ref == "U50" else P.SUP_VIT_G18_V
        vf = vit * (1 + k["vit_sign"] * P.SUP_VIT_TOL)
        L.append(f"X{ref} n3v8 {NODE[rail]} {net} 0 SUP_SEQ PARAMS: VREL={_f(vf * (1 + k['hys']))} VFALL={_f(vf)} TD={_f(k['td'])} ROL={_f(P.SUP_RESET_VOL_V / 1e-3)} VPOR={_f(P.SUP_VPOR_V)} VDDMIN={_f(P.SUP_VDD_MIN_V)}")
    L += [f"R_R308 n3v8 nen {_f(n.r('R308'))}", f"R_R104 n3v8 npg {_f(n.r('R104'))}",
          f"XPG23 n1v8 npg 0 PG_SEQ PARAMS: VR={_f(P.LD_PG_RISE * IN.rail_v('1V8', 'typ')['nom'])} VF={_f(P.LD_PG_FALL * IN.rail_v('1V8', 'typ')['nom'])} ROL={_f(P.LD_PG_VOL_V / P.LD_PG_ISINK_A)}"]
    if ctl_c:
        L += [f"C_nen nen 0 {_f(ctl_c)}", f"C_npg npg 0 {_f(ctl_c)}"]
    return L


def cbyp_f(nominal: float, sign: int) -> float:
    """470 nF X5R 10 V bypass capacitor (CL05A474KP5NNNC, +-10 %) at the slow (+1: tolerance up, no bias loss), typical (0: nominal) or fast (-1: tolerance down, `C_BYP_BIAS_LOSS` lost) side."""
    return nominal * (1 + sign * 0.10) * (1 if sign >= 0 else 1 - C_BYP_BIAS_LOSS)


def adj_tau() -> dict:
    """Time constant Rtop x Cbyp of the bypass capacitor across the top resistor (U22, U23, U24; U21 has C309 across R306), typical, slow (R +1 %, C +10 %) and fast."""
    out = {}
    for ref, a in IN.adj_networks().items():
        if not a["cap"]:
            continue
        out[ref] = {"top": a["top"], "cap": a["cap"], "typ_s": a["rtop_ohm"] * a["cap_f"], "slow_s": a["rtop_ohm"] * (1 + a["rtop_tol"]) * cbyp_f(a["cap_f"], 1), "fast_s": a["rtop_ohm"] * (1 - a["rtop_tol"]) * cbyp_f(a["cap_f"], -1)}
    return out


def _eta(ref: str, rail: str) -> float:
    """Buck efficiency implied by the power hand-over: output power at the typical load over the typical input current at the typical input (12 V)."""
    ri = IN.regulator_inputs()[ref]
    pout = IN.rail_v(rail, "typ")["nom"] * IN.rail_load(rail)["typ_a"]
    return pout / (IN.rail_v("12V", "typ")["nom"] * ri["typ_a"])


PROBES = ["n12", *[NODE[r] for r in RAILS], "nen", "npg"]


def jobs() -> list[dict]:
    from analysis.sequencing.models import cross_rail as CR
    pairs = [(NODE["3V3D"], NODE["1V8"], P.FP_VCCO2AUX_V)] + CR.node_pairs(NODE)
    gated = CR.gated_pairs(NODE)
    return [{"name": nm, "deck": deck(nm), "probes": PROBES, "t_from": 0.0, "t_stop": TSTOP_S, "meta": f"{nm}|{TSTOP_S}|{TMAX_S}|{pairs}|{gated}", "pairs": pairs, "gated": gated} for nm in CORNERS]


# ----------------------------------------------------------------------------------------------------------------------- measurement
def crossing(t: np.ndarray, v: np.ndarray, level: float, after: float = 0.0):
    """First time at or after `after` that v rises through `level` (linear interpolation), or None."""
    for i in range(1, len(t)):
        if t[i] >= after and v[i - 1] < level <= v[i]:
            return float(t[i - 1] + (t[i] - t[i - 1]) * (level - v[i - 1]) / (v[i] - v[i - 1]))
    return None


def crossing_last(t: np.ndarray, v: np.ndarray, level: float):
    """Last time v rises through `level`: the crossing of the final, monotonic ramp (an earlier false start that fell back is not the ramp)."""
    for i in range(len(t) - 1, 0, -1):
        if v[i - 1] < level <= v[i]:
            return float(t[i - 1] + (t[i] - t[i - 1]) * (level - v[i - 1]) / (v[i] - v[i - 1]))
    return None


def measure_rail(t: np.ndarray, v: np.ndarray, st: dict | None = None) -> dict:
    """Final value, 1 %, 10 % and 90 % times, ramp time as DS181 Table 7 reads it (1 % to 90 %), overshoot over the final value and a settling check.
    `st` is the probe's statistics of the full run (`sim/tran.py`: final, largest deviation over the last 5 %, maximum); without it they are taken from the waveform given."""
    if st is None:
        m = t >= t[-1] * 0.95
        final = float(np.mean(v[m]))
        dev = float(np.max(np.abs(v[m] - final)))
        pk = float(np.max(v))
    else:
        final, dev, pk = st["final"], st["dev"], st["max"]
    t1, t10, t90 = (crossing_last(t, v, f * final) for f in (0.01, 0.10, 0.90))
    return {"final": final, "t1": t1, "t10": t10, "t90": t90, "ramp_1_90": None if t1 is None or t90 is None else t90 - t1,
            "ramp_10_90": None if t10 is None or t90 is None else (t90 - t10) / 0.8, "peak": pk, "overshoot_v": (pk - final) if pk - final > OS_FLOOR_V else 0.0, "overshoot_pct": 100.0 * ((pk - final) if pk - final > OS_FLOOR_V else 0.0) / final,
            "false_start_v": float(np.max(v[t < t1])) if t1 else 0.0, "settle_dev": dev, "settled": bool(dev <= SETTLE_BAND * final)}


def analyse_run(res: dict) -> dict:
    t = np.array(res["t_s"])
    out = {"rails": {}}
    for r in RAILS:
        out["rails"][r] = measure_rail(t, np.array(res["v"][NODE[r]]), res["stats"]["probes"][NODE[r]])
    out["v12_final"] = res["stats"]["probes"]["n12"]["final"]
    n38 = np.array(res["v"][NODE["3V8"]])
    out["v3v8_at_t10"] = {r: (None if out["rails"][r]["t10"] is None else float(np.interp(out["rails"][r]["t10"], t, n38))) for r in ("3V3A", "ADC_3V0")}
    nen, npg = np.array(res["v"]["nen"]), np.array(res["v"]["npg"])
    out["t_en_u23"] = crossing(t, nen, P.LD_EN_HIGH_MIN_V)          # U50 RESET released: U23 EN passes its 1.2 V high threshold
    out["t_pg_net"] = crossing(t, npg, P.LD_EN_HIGH_MIN_V)           # U51 released and U23 PG good: U25 EN
    out["nen_peak_early"] = float(np.max(nen[t < (out["t_en_u23"] or t[-1]) - 1e-3])) if out["t_en_u23"] else None       # EN excursion before U50's release (VPOR window)
    out["npg_peak_early"] = float(np.max(npg[t < (out["t_pg_net"] or t[-1]) - 1e-3])) if out["t_pg_net"] else None
    pr = res["stats"]["pairs"][f"{NODE['3V3D']}-{NODE['1V8']}"]          # on the full run, not the thinned waveform
    out["vcco_minus_vccaux_max"] = pr["max"]
    out["t_vcco_over_2v625"] = pr["t_over"]
    order = sorted((r for r in RAILS if out["rails"][r]["t90"] is not None), key=lambda r: out["rails"][r]["t90"])
    out["order_t90"] = order
    return out


def analyse() -> dict:
    """Every corner's measurements, from the stored ngspice results (`sim/powerup.py --run` makes them)."""
    from analysis.sequencing.sim import powerup as SIM
    runs = {}
    for j in jobs():
        runs[j["name"]] = analyse_run(SIM.load(j))
    out: dict[str, Any] = {"adj_tau": adj_tau(), "summary": summarise(runs), "runs": runs, "corners": {k: {"note": v["note"], **corner_values(v)} for k, v in CORNERS.items()}, "plug": PLUG}
    out["set_points"] = {r: {"typ_v": IN.rail_v(r)["nom"], "band": [IN.rail_v(r, "rated_bound")["min"], IN.rail_v(r, "rated_bound")["max"]]} for r in RAILS}
    return out


def summarise(runs: dict) -> dict:
    """Per rail: typical (the `typ` corner), the worst over the corners (and which), as `views.py` states them."""
    S: dict[str, Any] = {"rails": {}}
    for r in RAILS:
        rr = {k: v["rails"][r] for k, v in runs.items()}
        ramp = {k: v["ramp_1_90"] for k, v in rr.items()}
        r1090 = {k: v["ramp_10_90"] for k, v in rr.items()}
        band = [IN.rail_v(r, "rated_bound")["min"], IN.rail_v(r, "rated_bound")["max"]]
        fin = {k: v["final"] for k, v in rr.items()}
        inside = {k: min(f - band[0], band[1] - f) for k, f in fin.items()}
        S["rails"][r] = {
            "ramp_typ": ramp["typ"], "ramp_max": max(ramp.values()), "ramp_max_corner": max(ramp, key=ramp.get), "ramp_min": min(ramp.values()), "ramp_min_corner": min(ramp, key=ramp.get),
            "ramp10_typ": r1090["typ"], "ramp10_max": max(r1090.values()), "ramp10_min": min(r1090.values()),
            "t90_typ": rr["typ"]["t90"], "t90_max": max(v["t90"] for v in rr.values()), "t90_max_corner": max(rr, key=lambda k: rr[k]["t90"]),
            "final_typ": fin["typ"], "final_lo": fin["tol_lo"], "final_hi": fin["tol_hi"], "band": band, "nominal": IN.rail_v(r)["nom"],
            "inside_typ": inside["typ"], "inside_worst": min(inside.values()), "inside_corner": min(inside, key=inside.get), "settled": all(v["settled"] for v in rr.values()),
            "overshoot_typ_v": rr["typ"]["overshoot_v"], "overshoot_max_v": max(v["overshoot_v"] for v in rr.values()), "overshoot_max_corner": max(rr, key=lambda k: rr[k]["overshoot_v"]),
            "peak_max_v": max(v["peak"] for v in rr.values()), "false_typ_v": rr["typ"]["false_start_v"], "false_max_v": max(v["false_start_v"] for v in rr.values()),
            "false_max_corner": max(rr, key=lambda k: rr[k]["false_start_v"])}

    def gap(a, b):
        g = {k: v["rails"][b]["t90"] - v["rails"][a]["t90"] for k, v in runs.items()}
        q = {k: v["rails"][b]["t90"] / v["rails"][a]["t90"] for k, v in runs.items()}
        return {"typ": g["typ"], "min": min(g.values()), "min_corner": min(g, key=g.get), "max": max(g.values()), "max_corner": max(g, key=g.get),
                "ratio_typ": q["typ"], "ratio_min": min(q.values()), "ratio_min_corner": min(q, key=q.get)}
    S["order"] = {"aux_after_int": gap("1V0", "1V8"), "vcco_after_aux": gap("1V8", "3V3D"), "ovdd_after_vdd": gap("ADC_3V0", "3V3D")}
    S["vcco_minus_vccaux"] = {"typ": runs["typ"]["vcco_minus_vccaux_max"], "worst": max(v["vcco_minus_vccaux_max"] for v in runs.values()), "corner": max(runs, key=lambda k: runs[k]["vcco_minus_vccaux_max"]),
                              "time_over_s": max(v["t_vcco_over_2v625"] for v in runs.values())}
    lead = {k: v["rails"]["ADC_3V0"]["t10"] - v["rails"]["3V3A"]["t10"] for k, v in runs.items()}          # positive: 3V3A passes 10 % before the ADC's own supply
    gate_lp, gate_ld = P.LP_VIN_MIN_V, P.LD_VIN_OP_MIN_V          # 3V8 must be at or above these for U39 (LP5907) and U24 (LD39200) to be inside their specified input range
    at = {k: v["v3v8_at_t10"] for k, v in runs.items()}
    in_range = [k for k, a in at.items() if a["ADC_3V0"] >= gate_lp and a["3V3A"] >= gate_ld]
    S["lead_3v3a"] = {"typ": lead["typ"], "max": max(lead.values()), "max_corner": max(lead, key=lead.get), "min": min(lead.values()), "min_corner": min(lead, key=lead.get),
                      "gate_lp_v": gate_lp, "gate_ld_v": gate_ld, "v3v8_3v3a_min": min(a["3V3A"] for a in at.values()), "v3v8_3v3a_max": max(a["3V3A"] for a in at.values()),
                      "v3v8_adc_min": min(a["ADC_3V0"] for a in at.values()), "v3v8_adc_max": max(a["ADC_3V0"] for a in at.values()), "v3v8_at_max_corner": at[max(lead, key=lead.get)],
                      "n_in_range": len(in_range), "n": len(at), "n_adc_in_range": sum(1 for a in at.values() if a["ADC_3V0"] >= gate_lp), "n_3v3a_in_range": sum(1 for a in at.values() if a["3V3A"] >= gate_ld)}
    t1 = {k: v["rails"]["1V0"]["t1"] for k, v in runs.items()}
    S["start"] = {"typ": t1["typ"], "max": max(t1.values()), "max_corner": max(t1, key=t1.get), "min": min(t1.values()), "min_corner": min(t1, key=t1.get)}
    en = {k: v["t_en_u23"] for k, v in runs.items()}
    pg = {k: v["t_pg_net"] for k, v in runs.items()}
    S["enable"] = {"t_en_typ": en["typ"], "t_en_max": max(en.values()), "t_en_max_corner": max(en, key=en.get), "t_pg_typ": pg["typ"], "t_pg_max": max(pg.values()), "t_pg_max_corner": max(pg, key=pg.get),
                   "t_pg_min": min(pg.values()), "en_early_typ": runs["typ"]["nen_peak_early"], "en_early_max": max(v["nen_peak_early"] for v in runs.values()), "en_early_corner": max(runs, key=lambda k: runs[k]["nen_peak_early"])}
    return S
