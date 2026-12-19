"""SEQ-03: 12 V removal from the running state (`brd-03` step 4): fall order of the rails, OUT above IN on every regulator, ADJ below ground on U22 to U24.

The deck is the supply tree of `models/powerup.py` (`tree()`: the board's own dividers, bypass capacitors, output capacitance and loads, the behavioural blocks of
`analysis/_shared/sim/spice/regulators_seq.lib`, no vendor model, no TI PSpice model, none for the ST LD39200 on file: P36) behind a source block that can remove 12 V in two ways:

  adapter unplugged (`ad = U`)           the cable switch S2 opens at `T_REM`: the board keeps only its own 12 V capacitance (power.yaml `input_capacitance`: rail and jack)
  adapter switched off at the wall (`W`) the adapter's source opens at `T_REM` and its bulk capacitance `Cad` (A-ADAPTER, no value on file: 100 uF to 2200 uF, 1000 uF typical) discharges into the board through the
                                          cable resistance A-SRC; no hold-up time (A-HOLDUP = 0: the output starts to fall at the wall switch-off, which can only delay the fall) and no bleeder across `Cad`

Starting point: a valid operating point. The deck starts from the all-off state like the power-up deck, the 12 V rises in `T_RAMP`, the circuit runs until `T_REM` (0.6 s, longer than every power-up of
`models/powerup.py` takes), and the removal starts only from there: the window `pre` (the 0.1 s before `T_REM`) must show every rail at its power.yaml set point within the rated-bound band, settled to
`SETTLE_BAND` (checked, one row). Loads at low voltage (A-LOAD): `r` the current is proportional to the voltage (the load is Vnom / I: the slowest discharge of the two), `ci` the current is constant down to half
the nominal voltage and proportional below it (the fastest). A load that stops drawing at its own undervoltage lockout would hold its rail longer than `r`: not bounded by either, stated on the rows.

Paths the sheets do not show (`paths` = `lo`, `hi`; `none` is the sheets-only model): a diode OUT to IN on U17 to U19 (the high-side switch with the inductor), U20, U39 (LP5907) and U21 (TPS7A4901), and a clamp from
ground to each ADJ pin of U22 to U24 (A-DIODE: forward drop 0.45 V (`lo`) to 0.65 V (`hi`) at 10 mA, series resistance 0.1 to 1 ohm; A-CLAMP: 1 to 10 ohm). The LD39200 outputs U22 to U25 get no OUT-to-IN
diode: st-ld39200-datasheet p9 6.5 states the reverse current is blocked in any condition. Every such path is an assumption and every row that depends on one says so.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from analysis.sequencing import inputs as IN
from analysis.sequencing import parts_seq as P
from analysis.sequencing.models import powerup as PU

T_RAMP = 20e-3                 # s, the 12 V rise before the removal (the start of the deck is not the phenomenon: only the settled state at T_REM is)
T_REM = 0.6                    # s, the instant 12 V is removed
T_FALL = 10e-6                 # s, the opening of the switch (a contact break; A-UNPLUG)
T_STOP = 2.0
EPS_V = 0.008                  # V, thinning tolerance of the stored waveform (sim/tran.py): 8 mV, a tenth of the lowest crossing used (10 % of 1V0)
TMAX_S = 5e-6
PRE = (T_REM - 0.1, T_REM)
END_V = 0.020                  # settled: every rail below 20 mV with a deviation below 20 mV over the last 5 % of the run (stated criterion of this analysis)
CTL_C = 100e-12                # F on the supervisor nets nen and npg (numerical: see powerup.tree)
VT = 0.02585                   # V, kT/q at 300 K
CAD_RANGE = (100e-6, 1000e-6, 2200e-6)      # F, A-ADAPTER: low, typical, high
ADJ_REFS = ("U22", "U23", "U24")
PATH_REFS = {"U17": ("1V0", "12V"), "U18": ("3V8", "12V"), "U19": ("5V6", "12V"), "U21": ("10V", "12V"), "U20": ("3V0", "3V8"), "U39": ("ADC_3V0", "3V8")}       # the OUT-to-IN diodes
LD_OUT_IN = {"U22": ("5V", "5V6"), "U23": ("1V8", "3V8"), "U24": ("3V3A", "3V8"), "U25": ("3V3D", "3V8")}              # LD39200: blocked (sheet p9), no diode
OUT_IN = {**PATH_REFS, **LD_OUT_IN}
# A-DIODE and A-CLAMP: (forward drop at 10 mA, series resistance) of the low-drop and the high-drop corner
DIODE = {"lo": (0.45, 0.1), "hi": (0.65, 1.0)}
CLAMP = {"lo": (0.45, 1.0), "hi": (0.65, 10.0)}
NODE, RAILS = PU.NODE, PU.RAILS
OI_LIMIT_V = P.TPS_OUT_IN_ABS_MAX_V          # the threshold of the stored time-above for OUT minus IN: 0.3 V, the TPS7A4901 p5 figure (the LP5907's note (2) states the same 0.3 V, `P.LP_OUT_IN_ABS_V`); the rows' own limits are the per-part constants of views.py
FALL_FRAC = 0.10
A_LOAD = ("A-LOAD: a load's current at low voltage is bounded by `ci` (constant down to half the nominal voltage, then proportional: the fastest discharge), `r` (proportional to the voltage) and `h` (full current above 70 % of the "
          "nominal voltage, none below 50 %: a load that stops at its own undervoltage lockout, the rail keeps its charge: the slowest); `h` is applied to the FPGA rails (hd) or to the analog and RF rails (ha) in turn, not to all at once")
A_ADAPTER = ("A-ADAPTER: the adapter's bulk capacitance is not on file; 100 uF to 2200 uF (1000 uF typical) behind A-SRC (0.1 ohm), no bleeder, no hold-up time (A-HOLDUP = 0) for the wall switch-off; the unplugged case has no adapter capacitance")
A_PATH = ("A-DIODE: the sheets of U17 to U19, U20, U21 and U39 show no path from OUT to IN; a diode (0.45 to 0.65 V at 10 mA, series 0.1 to 1 ohm) stands for the high-side switch and inductor or the pass device's body diode; "
          "A-CLAMP: the LD39200 sheet shows no clamp on ADJ; a diode from ground (0.45 to 0.65 V at 10 mA, 1 to 10 ohm) bounds the pin")


HOLD_DIGITAL = {r: "h" for r in ("1V0", "1V8", "3V3D")}                    # the FPGA's rails: loads that stop at their own undervoltage lockout
HOLD_ANALOG = {r: "h" for r in ("3V3A", "5V", "3V0", "ADC_3V0", "10V")}   # the analog and RF rails
MODELS = {"r": "r", "ci": "ci", "hd": HOLD_DIGITAL, "ha": HOLD_ANALOG}


def _c(ad, v12="typ", s=0, caps="typ", load="typ", model="r", paths="none", cad=None, note="", pa="on"):
    return dict(ad=ad, v12=v12, tr=T_RAMP, s=s, caps=caps, load=load, sup={-1: "fast", 0: "typ", 1: "slow"}[s], model=model, paths=paths, cad=cad, note=note, pa=pa)


# Each corner sets every physical quantity once. s = +1: the slow side (lower UVLO falling threshold, later enable levels, larger R x C, longer soft start), s = -1 the fast side.
CORNERS_PA_ON: dict[str, dict[str, Any]] = {
    "un_typ_r": _c("U", note="adapter unplugged, typical parts at 12.0 V, resistive loads"),
    "un_typ_ci": _c("U", model="ci", note="adapter unplugged, typical parts at 12.0 V, constant-current loads (the fast discharge)"),
    "un_fast": _c("U", v12="min", s=-1, caps="min", load="max", model="ci", note="adapter unplugged, 12 V minimum, capacitance minimum, maximum loads, constant-current loads, every timing at its fast side"),
    "un_slow": _c("U", v12="max", s=1, caps="max", load="typ", model="r", note="adapter unplugged, 12 V maximum, capacitance maximum, resistive loads, every timing at its slow side (UVLO falling 3.35 V)"),
    "wall100": _c("W", cad=CAD_RANGE[0], note="switched off at the wall, 100 uF adapter capacitance, typical parts, resistive loads"),
    "wall1000": _c("W", cad=CAD_RANGE[1], note="switched off at the wall, 1000 uF adapter capacitance, typical parts, resistive loads"),
    "wall2200": _c("W", cad=CAD_RANGE[2], note="switched off at the wall, 2200 uF adapter capacitance, typical parts, resistive loads"),
    "wall1000_ci": _c("W", cad=CAD_RANGE[1], model="ci", note="switched off at the wall, 1000 uF, typical parts, constant-current loads"),
    "wall2200_slow": _c("W", cad=CAD_RANGE[2], v12="max", s=1, caps="max", note="switched off at the wall, 2200 uF, 12 V maximum, capacitance maximum, resistive loads, every timing at its slow side"),
    "wall100_fast": _c("W", cad=CAD_RANGE[0], v12="min", s=-1, caps="min", load="max", model="ci", note="switched off at the wall, 100 uF, 12 V minimum, capacitance minimum, maximum loads, constant-current loads, fast side"),
    "un_typ_hd": _c("U", model="hd", note="adapter unplugged, typical parts, the FPGA rails' loads stop below their lockout (the rails keep their charge), the others resistive"),
    "un_typ_ha": _c("U", model="ha", note="adapter unplugged, typical parts, the analog and RF rails' loads stop below their lockout, the others resistive"),
    "wall1000_hd": _c("W", cad=CAD_RANGE[1], model="hd", note="switched off at the wall, 1000 uF, the FPGA rails' loads stop below their lockout, the others resistive"),
    "wall1000_ha": _c("W", cad=CAD_RANGE[1], model="ha", note="switched off at the wall, 1000 uF, the analog and RF rails' loads stop below their lockout, the others resistive"),
    "un_typ_r_dlo": _c("U", paths="lo", note="adapter unplugged, typical, resistive loads, assumed paths at their low-drop corner"),
    "un_typ_r_dhi": _c("U", paths="hi", note="adapter unplugged, typical, resistive loads, assumed paths at their high-drop corner"),
    "un_typ_ci_dlo": _c("U", model="ci", paths="lo", note="adapter unplugged, typical, constant-current loads, assumed paths at their low-drop corner"),
    "un_fast_dlo": _c("U", v12="min", s=-1, caps="min", load="max", model="ci", paths="lo", note="adapter unplugged, fast corner, assumed paths at their low-drop corner"),
    "un_slow_dhi": _c("U", v12="max", s=1, caps="max", model="r", paths="hi", note="adapter unplugged, slow corner, assumed paths at their high-drop corner"),
    "wall1000_r_dlo": _c("W", cad=CAD_RANGE[1], paths="lo", note="switched off at the wall, 1000 uF, typical, resistive loads, assumed paths at their low-drop corner"),
    "wall2200_slow_dhi": _c("W", cad=CAD_RANGE[2], v12="max", s=1, caps="max", paths="hi", note="switched off at the wall, 2200 uF, slow corner, assumed paths at their high-drop corner"),
    "wall100_fast_dlo": _c("W", cad=CAD_RANGE[0], v12="min", s=-1, caps="min", load="max", model="ci", paths="lo", note="switched off at the wall, 100 uF, fast corner, assumed paths at their low-drop corner"),
}
# PA state. "On": the PA is enabled and draws its full current from 5V (power.yaml `u14_vcc`, A-PA), PA_EN is high: the ramp state of the firmware (control.vhd line 268). "Off" (`_pa0`): idle, PA_EN low, the PA draws only its shutdown
# current (8 uA, qorvo-qpa9501-datasheet p2, taken as 0) and 5V carries the mixer's current alone. Every corner of the first set is repeated for the second: "every removal" of this analysis is a removal from either state.
PA_OFF_NOTE = "; PA off (idle: PA_EN low, only the mixer's current on 5V)"
CORNERS: dict[str, dict[str, Any]] = {**CORNERS_PA_ON, **{f"{k}_pa0": {**v, "pa": "off", "note": v["note"] + PA_OFF_NOTE} for k, v in CORNERS_PA_ON.items()}}
SHEETS_ONLY = [k for k, v in CORNERS.items() if v["paths"] == "none"]
WITH_PATHS = [k for k, v in CORNERS.items() if v["paths"] != "none"]


def hold_cause(corner: str, rail: str) -> str:
    """Why a rail does not fall below 10 % in a corner, from the corner's own load model: `own_charge` when the rail's load stops at its undervoltage lockout (style `h`: no load below half the nominal voltage, so nothing discharges the rail and its input is already gone),
    `node` for the 10V rail (it shares its charge with the 12 V node, which the adapter capacitance or the held loads keep up: row seq03_tail_12v), else `other`."""
    m = MODELS[CORNERS[corner]["model"]]
    style = m if isinstance(m, str) else m.get(rail, "r")
    if rail == "10V":
        return "node"
    return "own_charge" if style == "h" else "other"


def PU_z(x: float) -> float:
    return 0.0 if abs(x) < 1e-6 else x            # a difference that stays at or below zero ends the run at numerical zero (1e-20)


def _f(x: float) -> str:
    return PU._f(x)


def _is(vf10: float) -> float:
    """Saturation current of a silicon junction (N = 1) that carries 10 mA at `vf10` volts."""
    return 0.01 * math.exp(-vf10 / VT)


def deck(name: str) -> str:
    c = CORNERS[name]
    k = PU.corner_values(c)
    ic = IN.input_caps()
    cin = {"min": "min_f", "typ": "typ_f", "max": "max_f"}[c["caps"]]
    wall = c["ad"] == "W"
    t1 = T_REM + T_FALL
    L = [f"* brd-03 SEQ-03 12 V removal, corner {name}: {c['note']}.",
         "* Generated by analysis/sequencing/models/removal.py. The run starts from the all-off state, the 12 V rises, the circuit settles to its operating point and 12 V is removed at t = 0.6 s.",
         ".include analysis/_shared/sim/spice/regulators_seq.lib", ".options method=gear reltol=1e-4 abstol=1e-9 vntol=1e-7 itl4=200",
         f"Vsrc src 0 PWL(0 0 {_f(T_RAMP)} {_f(k['v12'])})",
         f".model SWB SW(Vt=0.5 Vh=0.1 Ron=0.001 Roff=1e9)", f".model SWC SW(Vt=0.5 Vh=0.1 Ron={_f(PU.R_SRC_OHM)} Roff=1e9)",
         f"Vc1 c1 0 PWL(0 1 {_f(T_REM)} 1 {_f(t1)} {0 if wall else 1})", f"Vc2 c2 0 PWL(0 1 {_f(T_REM)} 1 {_f(t1)} {1 if wall else 0})",
         "S1 src nadp c1 0 SWB", "S2 nadp n12 c2 0 SWC", f"Resr_ad nadp nadpc 0.01", f"Cad nadpc 0 {_f(c['cad'] if c['cad'] else CAD_RANGE[1])}",
         f"Resr12 n12 n12c {_f(ic['rail']['esr_typ_ohm'])}", f"Cin12 n12c 0 {_f(ic['rail'][cin] + ic['jack'][cin])}"]
    L += PU.tree(c, k, load=MODELS[c["model"]], ctl_c=CTL_C)
    if c["paths"] != "none":
        vf, rs = DIODE[c["paths"]]
        for ref, (rail, vin) in PATH_REFS.items():
            L.append(f"XRP_{ref} {NODE[rail]} {NODE[vin]} 0 imon_{ref} REV_PATH PARAMS: IS={_f(_is(vf))} RS={_f(rs)}")
        vf, rs = CLAMP[c["paths"]]
        for ref in ADJ_REFS:
            L.append(f"XCL_{ref} 0 fb_{ref} 0 imon_cl_{ref} REV_PATH PARAMS: IS={_f(_is(vf))} RS={_f(rs)}")
    L.append(f".tran {_f(TMAX_S)} {_f(T_STOP)} 0 {_f(TMAX_S)}")
    return "\n".join(L) + "\n"


def probes(name: str) -> list[str]:
    p = ["n12", "nadp", *[NODE[r] for r in RAILS], "nen", "npg", *[f"fb_{r}" for r in (*ADJ_REFS, "U21")]]
    if CORNERS[name]["paths"] != "none":
        p += [f"imon_{r}" for r in PATH_REFS] + [f"imon_cl_{r}" for r in ADJ_REFS]
    return p


def pairs() -> list[tuple]:
    """Probe pairs whose difference the stored result keeps over the full run: OUT minus IN of every regulator (limit 0.3 V where a sheet states it) and the FPGA's VCCO minus VCCAUX."""
    out = [(NODE[o], NODE[i], OI_LIMIT_V) for o, i in OUT_IN.values()]
    from analysis.sequencing.models import cross_rail as CR
    return out + [(NODE["3V3D"], NODE["1V8"], P.FP_VCCO2AUX_V), ("fb_U21", "n12", P.TPS_FB_IN_ABS_MAX_V)] + CR.node_pairs(NODE)


def both() -> list[tuple]:
    """Time the PA enable (3V3D, as the FPGA drives it high) is above the PA's low level while 5V (its VCC) is below the PA's minimum VCC: the QPA9501 rule 'turn off PA enable prior to turning off VCC' is not met for that time."""
    return [(NODE["3V3D"], P.PA_EN_LOW_MAX_V, "above", NODE["5V"], P.PA_VCC_MIN_V, "below")]


def jobs() -> list[dict]:
    return [{"name": nm, "deck": deck(nm), "probes": probes(nm), "t_from": 0.0, "t_stop": T_STOP, "eps_v": EPS_V, "stats_from": T_REM, "meta": f"{nm}|{T_STOP}|{TMAX_S}|{T_REM}|{pairs()}|from{T_REM}|{both()}", "pairs": pairs(), "both": both(), "windows": [("pre", *PRE)],
             "over": [(f"fb_{r}", -0.3, "below") for r in ADJ_REFS] + [(f"imon_{r}", 1e-3, "above") for r in PATH_REFS if CORNERS[nm]["paths"] != "none"]} for nm in CORNERS]


# ----------------------------------------------------------------------------------------------------------------------- measurement
def fall_time(t: np.ndarray, v: np.ndarray, level: float, t0: float = T_REM):
    """Time after `t0` of the last downward crossing of `level` (the rail may start again: the last one counts), or None when the rail never falls through it."""
    last = None
    for i in range(1, len(t)):
        if t[i] > t0 and v[i - 1] > level >= v[i]:
            last = float(t[i - 1] + (t[i] - t[i - 1]) * (v[i - 1] - level) / (v[i - 1] - v[i]))
    return None if last is None else last - t0


def rise_after(t: np.ndarray, v: np.ndarray, t_fall: float, frac_of: float) -> float:
    """Largest value after the rail's own fall time (a restart of the rail shows as a rise again)."""
    m = t > T_REM + t_fall
    return float(np.max(v[m])) if m.any() else 0.0


def analyse_run(res: dict, name: str) -> dict:
    t = np.array(res["t_s"])
    st = res["stats"]
    c = CORNERS[name]
    out: dict[str, Any] = {"rails": {}, "pre_ok": True}
    pre = st["windows"]["pre"]
    for r in RAILS:
        v = np.array(res["v"][NODE[r]])
        p0 = pre[NODE[r]]["mean"]
        rr = {"pre": p0, "pre_dev": pre[NODE[r]]["dev"]}
        for tag, frac in (("t90", 0.9), ("t50", 0.5), ("t10", FALL_FRAC)):
            rr[tag] = fall_time(t, v, frac * p0)
        rr["restart_v"] = rise_after(t, v, rr["t10"], p0) if rr["t10"] is not None else None
        rr["final"] = st["probes"][NODE[r]]["final"]
        rr["final_dev"] = st["probes"][NODE[r]]["dev"]
        rr["max_after"] = float(np.max(v[t > T_REM])) if (t > T_REM).any() else 0.0
        out["rails"][r] = rr
    v12 = np.array(res["v"]["n12"])
    out["pre12"] = pre["n12"]["mean"]
    uf = PU.corner_values(c)["uf"]
    out["t12_uvlo"] = fall_time(t, v12, uf)
    out["t12_5v"] = fall_time(t, v12, 5.0)
    out["v12_min_after"] = float(np.min(v12[t > T_REM]))
    out["out_in"] = {}
    for ref, (o, i) in OUT_IN.items():
        pr = st["pairs"][f"{NODE[o]}-{NODE[i]}"]
        out["out_in"][ref] = {"max": PU_z(pr["max"]), "t_over": pr["t_over"]}
    pf = st["pairs"][f"{NODE['3V3D']}-{NODE['1V8']}"]
    out["vcco_minus_vccaux"] = {"max": pf["max"], "t_over": pf["t_over"]}
    out["pa_en_vs_vcc_s"] = st["both"][f"{NODE['3V3D']}|{P.PA_EN_LOW_MAX_V}|above&{NODE['5V']}|{P.PA_VCC_MIN_V}|below"]
    out["adj"] = {r: {"min": st["probes"][f"fb_{r}"]["min"], "t_min": st["probes"][f"fb_{r}"]["t_min"] - T_REM, "t_below": st["over"][f"fb_{r}|-0.3|below"], "pre": pre[f"fb_{r}"]["mean"]} for r in ADJ_REFS}
    pf21 = st["pairs"]["fb_U21-n12"]
    out["fb_u21"] = {"pre": pre["fb_U21"]["mean"], "min": st["probes"]["fb_U21"]["min"], "over_in_max": pf21["max"], "t_over": pf21["t_over"]}
    # tail of the run: the 12 V node and 10V rail may still be decaying (first order: the slowest quantity); time constant from two points of the thinned waveform
    for r, key in (("12V", "n12"), ("10V", "n10v")):
        v = np.array(res["v"][key])
        va, vb = float(np.interp(0.8 * T_STOP, t, v)), float(np.interp(T_STOP, t, v))
        tau = (0.2 * T_STOP) / math.log(va / vb) if va > vb > 1e-3 else None
        out.setdefault("tail", {})[r] = {"v_end": vb, "v_80": va, "tau_s": tau, "t_to_end_v": None if tau is None else tau * math.log(max(vb, END_V) / END_V)}
    if c["paths"] != "none":
        out["path_i"] = {r: {"max": st["probes"][f"imon_{r}"]["max"], "t_over_1ma": st["over"][f"imon_{r}|0.001|above"]} for r in PATH_REFS}
        out["clamp_i"] = {r: {"max": st["probes"][f"imon_cl_{r}"]["max"]} for r in ADJ_REFS}
    out["held"] = {r: out["rails"][r]["final"] for r in RAILS if abs(out["rails"][r]["final"]) > END_V}
    out["final_max_v"] = max(abs(out["rails"][r]["final"]) for r in RAILS)
    out["final_dev_max_v"] = max(out["rails"][r]["final_dev"] for r in RAILS)
    out["settled"] = bool(out["final_max_v"] <= END_V and out["final_dev_max_v"] <= END_V)
    return out


def analyse() -> dict:
    from analysis.sequencing.sim import removal as SIM
    runs = {j["name"]: analyse_run(SIM.load(j), j["name"]) for j in jobs()}
    return {"runs": runs, "summary": summarise(runs), "corners": {k: {"note": v["note"], **{x: v[x] for x in ("ad", "cad", "model", "paths")}} for k, v in CORNERS.items()},
            "assumptions": {"load": A_LOAD, "adapter": A_ADAPTER, "path": A_PATH}, "t_rem": T_REM}


def _worst(vals: dict, fn=max):
    k = fn(vals, key=lambda x: vals[x])
    return vals[k], k


def summarise(runs: dict) -> dict:
    S: dict[str, Any] = {"pre": {}, "order": {}, "out_in": {}, "adj": {}, "paths": {}, "rails": {}}
    sh = {k: v for k, v in runs.items() if k in SHEETS_ONLY}
    bands = {r: [IN.rail_v(r, "rated_bound")["min"], IN.rail_v(r, "rated_bound")["max"]] for r in RAILS}
    dist = {r: {k: min(v["rails"][r]["pre"] - bands[r][0], bands[r][1] - v["rails"][r]["pre"]) for k, v in runs.items()} for r in RAILS}
    worst_rail = min(RAILS, key=lambda r: min(dist[r].values()))
    S["pre"] = {"worst_rail": worst_rail, "inside_worst": min(dist[worst_rail].values()), "corner": min(dist[worst_rail], key=dist[worst_rail].get), "inside_typ": dist[worst_rail]["un_typ_r"],
                "dev_max": max(v["rails"][r]["pre_dev"] / abs(v["rails"][r]["pre"]) for v in runs.values() for r in RAILS if abs(v["rails"][r]["pre"]) > 0.1),
                "per_rail": {r: {"typ": dist[r]["un_typ_r"], "worst": min(dist[r].values()), "corner": min(dist[r], key=dist[r].get), "nominal": IN.rail_v(r)["nom"], "pre_typ": runs["un_typ_r"]["rails"][r]["pre"]} for r in RAILS}}
    for r in RAILS:
        t10 = {k: v["rails"][r]["t10"] for k, v in runs.items()}
        t10_ok = {k: x for k, x in t10.items() if x is not None}
        S["rails"][r] = {"t10_typ": t10["un_typ_r"], "t10_min": min(t10_ok.values()), "t10_min_corner": min(t10_ok, key=t10_ok.get), "t10_max": max(t10_ok.values()), "t10_max_corner": max(t10_ok, key=t10_ok.get),
                         "never": sorted(k for k, x in t10.items() if x is None), "never_cause": {k: hold_cause(k, r) for k, x in t10.items() if x is None}, "restart": sorted(k for k, v in runs.items() if (v["rails"][r]["restart_v"] or 0) > 0.2 * abs(v["rails"][r]["pre"])),
                         "pre_typ": runs["un_typ_r"]["rails"][r]["pre"]}
    # order of the FPGA rails: the recommended order at power-off is the reverse of the power-on order (DS181 p8): VCCO (3V3D), VCCAUX (1V8), VCCINT (1V0)
    def gap(a, b):
        g = {k: v["rails"][b]["t10"] - v["rails"][a]["t10"] for k, v in runs.items() if v["rails"][a]["t10"] is not None and v["rails"][b]["t10"] is not None}         # a rail that has not fallen to 10 % in 2 s (a held rail) has no fall time
        return {"typ": g["un_typ_r"], "min": min(g.values()), "min_corner": min(g, key=g.get), "max": max(g.values()), "max_corner": max(g, key=g.get), "n_wrong": sum(1 for x in g.values() if x < 0), "n": len(g), "n_held": len(runs) - len(g), "all": g}
    S["order"] = {"int_after_aux": gap("1V8", "1V0"), "aux_after_vcco": gap("3V3D", "1V8"), "int_after_vcco": gap("3V3D", "1V0")}
    fm = {k: v["vcco_minus_vccaux"]["max"] for k, v in runs.items()}
    ft = {k: v["vcco_minus_vccaux"]["t_over"] for k, v in runs.items()}
    S["vcco_aux"] = {"typ": fm["un_typ_r"], "worst": max(fm.values()), "corner": max(fm, key=fm.get), "t_over_max": max(ft.values()), "t_over_corner": max(ft, key=ft.get), "pre_typ": runs["un_typ_r"]["rails"]["3V3D"]["pre"] - runs["un_typ_r"]["rails"]["1V8"]["pre"]}
    # OUT above IN
    for ref in OUT_IN:
        a = {k: v["out_in"][ref]["max"] for k, v in sh.items()}
        ta = {k: v["out_in"][ref]["t_over"] for k, v in sh.items()}
        w = {k: v["out_in"][ref]["max"] for k, v in runs.items() if k in WITH_PATHS}
        S["out_in"][ref] = {"typ": a["un_typ_r"], "worst": max(a.values()), "corner": max(a, key=a.get), "t_over_typ": ta["un_typ_r"], "t_over_max": max(ta.values()), "t_over_corner": max(ta, key=ta.get),
                            "with_path_max": max(w.values()) if ref in PATH_REFS else None, "with_path_corner": max(w, key=w.get) if ref in PATH_REFS else None}
        if ref in PATH_REFS:
            i = {k: v["path_i"][ref]["max"] for k, v in runs.items() if k in WITH_PATHS}
            ti = {k: v["path_i"][ref]["t_over_1ma"] for k, v in runs.items() if k in WITH_PATHS}
            S["paths"][ref] = {"i_typ": i["un_typ_r_dlo"], "i_max": max(i.values()), "i_corner": max(i, key=i.get), "t1ma_typ": ti["un_typ_r_dlo"], "t1ma_max": max(ti.values()), "t1ma_corner": max(ti, key=ti.get)}
    # ADJ pins
    for ref in ADJ_REFS:
        m = {k: v["adj"][ref]["min"] for k, v in sh.items()}
        tb = {k: v["adj"][ref]["t_below"] for k, v in sh.items()}
        mc = {k: v["adj"][ref]["min"] for k, v in runs.items() if k in WITH_PATHS}
        ic = {k: v["clamp_i"][ref]["max"] for k, v in runs.items() if k in WITH_PATHS}
        S["adj"][ref] = {"typ": m["un_typ_r"], "worst": min(m.values()), "corner": min(m, key=m.get), "t_below_typ": tb["un_typ_r"], "t_below_max": max(tb.values()), "t_below_corner": max(tb, key=tb.get),
                         "clamped_min": min(mc.values()), "clamped_corner": min(mc, key=mc.get), "clamp_i_max": max(ic.values()), "clamp_i_corner": max(ic, key=ic.get), "clamp_i_typ": ic["un_typ_r_dlo"], "pre": runs["un_typ_r"]["adj"][ref]["pre"],
                         "lower_bound": runs["un_typ_r"]["adj"][ref]["pre"] - runs["un_typ_r"]["rails"][{"U22": "5V", "U23": "1V8", "U24": "3V3A"}[ref]]["pre"]}
    fo = {k: v["fb_u21"]["over_in_max"] for k, v in sh.items()}
    S["fb_u21"] = {"typ": fo["un_typ_r"], "worst": max(fo.values()), "corner": max(fo, key=fo.get), "t_over_max": max(v["fb_u21"]["t_over"] for v in sh.values()), "pre": runs["un_typ_r"]["fb_u21"]["pre"]}
    tl = {k: v["tail"]["12V"]["v_end"] for k, v in runs.items()}
    S["tail"] = {"typ": tl["un_typ_r"], "worst_v12": max(tl.values()), "corner": max(tl, key=tl.get), "tau_s": runs[max(tl, key=tl.get)]["tail"]["12V"]["tau_s"], "t_to_end_s": runs[max(tl, key=tl.get)]["tail"]["12V"]["t_to_end_v"],
                 "v10_end": runs[max(tl, key=tl.get)]["tail"]["10V"]["v_end"]}
    # 12 V node
    for key in ("t12_uvlo", "t12_5v"):
        d = {k: v[key] for k, v in runs.items() if v[key] is not None}
        S[key] = {"typ": d["un_typ_r"], "min": min(d.values()), "min_corner": min(d, key=d.get), "max": max(d.values()), "max_corner": max(d, key=d.get), "wall": {k: x for k, x in d.items() if CORNERS[k]["ad"] == "W"}}
    # settling
    fm = {k: v["final_max_v"] for k, v in runs.items()}
    fd = {k: v["final_dev_max_v"] for k, v in runs.items()}
    S["final"] = {"typ": fm["un_typ_r"], "worst": max(fm.values()), "corner": max(fm, key=fm.get), "dev_worst": max(fd.values()), "dev_corner": max(fd, key=fd.get), "all_settled": all(v["settled"] for v in runs.values()),
                  "unsettled": sorted(k for k, v in runs.items() if not v["settled"]), "held": {k: {r: x for r, x in v["held"].items()} for k, v in runs.items() if not v["settled"]}}
    return S
