"""SEQ-06: a short 12 V dip and off-on into charged rails (`brd-03` step 7): supervisor re-trigger, regulator restart into a precharged output, FPGA power-on reset.

The deck is the removal deck of `models/removal.py` (the same supply tree of `models/powerup.py`: the board's own dividers, bypass capacitors, output capacitance and loads, the behavioural blocks of
`analysis/_shared/sim/spice/regulators_seq.lib`; no vendor model, no TI PSpice model, none for the ST LD39200: P36) with one change: the source switch opens at `T_REM` for `Tdip` and closes again, so the 12 V
comes back. Two sources, as in SEQ-03:

  `U`  the cable switch S2 opens and closes (a contact break, a bad plug): the board keeps only its own 12 V capacitance (power.yaml `input_capacitance`) while it is open
  `W`  the adapter's source S1 opens and closes (a mains dropout): the adapter's bulk capacitance `Cad` (A-ADAPTER: 1000 uF, a stated range 100 to 2200 uF in SEQ-03) sits behind the cable resistance A-SRC (0.1 ohm)

Starting point: a valid operating point, as SEQ-03: the deck starts from the all-off state, the 12 V rises in 20 ms, the circuit runs 0.6 s, and the window `pre` (0.1 s before `T_REM`) is checked settled to
0.1 % and inside the power.yaml band; the dip starts only from there. The run then lasts `T_REC` (0.6 s) after the 12 V is back, longer than every power-up of SEQ-01 including the 28 ms supervisor delay, and
the final state is checked settled: the last 5 % of the run within 0.1 % of its own mean, and each rail's final mean equal to its `pre` mean to 0.1 % (+ 0.5 mV: the regulator model's own loop error).

`Tdip` is the time from the start of the opening edge to the start of the closing edge; the edges are `T_EDGE` (2 us) long (a contact; A-RETURN: the 12 V returns as a step through A-SRC with no cable inductance,
so the inrush spike is 12 V / 0.1 ohm at most and the ringing of a hot plug, which is `brd-01`'s, is absent). The grid of `Tdip` is stated (`LENGTHS`): 10 us to 100 ms in steps of about 3 (the dip), and 0.3 s and 1 s (an
off-on after the rails have fallen: the loads that stop at their own lockout, 10V and 12V behind the adapter capacitance, are still charged). `DOUBLE` adds a second dip while the supervisor is counting its delay
(the re-trigger). The states the 12 V returns to are the SEQ-03 removal states: the same deck up to the opening edge (checked in the tests against the stored removal run, `un_typ_r`).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from analysis.sequencing import inputs as IN
from analysis.sequencing import parts_seq as P
from analysis.sequencing.models import powerup as PU
from analysis.sequencing.models import removal as RM

T_REM = RM.T_REM
T_RAMP = RM.T_RAMP
T_EDGE = 2e-6                  # s, the switch's opening and closing edge (A-RETURN)
T_REC = 0.6                    # s, the run after the closing edge
PRE = RM.PRE
EPS_V = 0.01                   # V, thinning tolerance of the stored waveform (sim/tran.py)
T_FROM = 0.5                   # s, the stored run starts here (the window `pre` is 0.5 to 0.6 s)
TMAX_S = 5e-6
SETTLE_BAND = 0.001            # final 5 % of the run within 0.1 % of its mean
RETURN_TOL = 0.001             # each rail's final mean within 0.1 % of its pre-dip mean ...
RETURN_FLOOR_V = 0.0005        # ... plus the regulator model's loop error (0.5 mV, as seq01_final)
RAILS, NODE = PU.RAILS, PU.NODE
KEEP = ["n12", "n1v0", "n1v8", "n3v3d", "nadc", "nen", "npg"]          # the waveforms stored (the FPGA and ADC rails, 12 V and the supervisor nets); every rail's statistics are of the full run
LENGTHS = {"10us": 10e-6, "30us": 30e-6, "100us": 100e-6, "300us": 300e-6, "1ms": 1e-3, "3ms": 3e-3, "10ms": 10e-3, "30ms": 30e-3, "100ms": 0.1, "300ms": 0.3, "1s": 1.0}
DIP_MAX_S = 0.1                # lengths up to here are `dips`; the longer ones are `off-on` into charged rails
FPGA = {"1V0": ("VCCINT and VCCBRAM", P.FP_VDRINT_V), "1V8": ("VCCAUX", P.FP_VDRI_V), "3V3D": ("VCCO", None)}
HOLD_FPGA = RM.HOLD_DIGITAL
# the 12 V node behind the sources, the supervisors' levels and the FPGA's rails are probed; the others are the removal's
A_RETURN = ("A-RETURN: the 12 V comes back as a step through the cable resistance (A-SRC 0.1 ohm) in 2 us, with no cable inductance and no adapter current limit: the inrush is bounded by 12 V / 0.1 ohm and the ringing of a hot plug "
            "(brd-01's) is not simulated")
A_POR = ("A-POR: the Artix-7 sheets give no power-on-reset threshold voltage (amd-ds181-artix7-datasheet p3 Table 3 gives data retention: VCCINT 0.75 V, VCCAUX 1.5 V, below which configuration data might be lost; "
         "amd-ug470-7series-config p80-81 says the supplies must ramp monotonically within the ramp time of Table 7 and that dips below those levels can lose the configuration); the configuration is taken as lost "
         "when VCCINT falls below 0.75 V or VCCAUX below 1.5 V, which is a stand-in for the POR threshold, not a sheet value")


def _c(ad, events, v12="typ", s=0, caps="typ", load="typ", model="r", cad=None, note=""):
    return dict(ad=ad, events=events, v12=v12, tr=T_RAMP, s=s, caps=caps, load=load, sup={-1: "fast", 0: "typ", 1: "slow"}[s], model=model, paths="none", cad=cad, note=note)


FAMILIES = {
    "u_typ": dict(ad="U", note="adapter side stays at 12 V, cable switch opened: typical parts at 12.0 V, resistive loads"),
    "u_fast": dict(ad="U", v12="min", s=-1, caps="min", load="max", model="ci", note="cable switch opened: 12 V minimum, capacitance minimum, maximum loads, constant-current loads, every timing at its fast side (the deepest and quickest fall)"),
    "u_slow": dict(ad="U", v12="max", s=1, caps="max", load="typ", model="r", note="cable switch opened: 12 V maximum, capacitance maximum, resistive loads, every timing at its slow side (UVLO falling 3.35 V, supervisor delay 28 ms)"),
    "w_typ": dict(ad="W", cad=RM.CAD_RANGE[1], note="adapter source opened (mains dropout), 1000 uF adapter capacitance (A-ADAPTER), typical parts, resistive loads"),
    "u_hd": dict(ad="U", model="hd", note="cable switch opened: the FPGA rails' loads stop below their own lockout (the rails keep their charge), the others resistive"),
}
# Two dips: a second 1 ms dip while the supervisors are counting their delay (the first dip's re-apply at +0, U50's release about 20 ms after 1V0 is back); gap = time from the end of the first dip to the start of the second
DOUBLE = {"dd15": 15e-3, "dd40": 40e-3}
DD_LEN = 1e-3


def _events(label: str) -> list[tuple[float, float]]:
    return [(0.0, LENGTHS[label])]


CORNERS: dict[str, dict[str, Any]] = {}
for _fam, _f in FAMILIES.items():
    for _lab, _len in LENGTHS.items():
        CORNERS[f"{_fam}_{_lab}"] = {**_c(_f["ad"], [(0.0, _len)], **{k: v for k, v in _f.items() if k not in ("ad", "note")}), "note": f"{_f['note']}; dip of {_len * 1e3:g} ms from the start of the opening edge to the start of the closing edge", "fam": _fam, "len": _len, "label": _lab}
for _name, _gap in DOUBLE.items():
    CORNERS[f"{_name}_u_typ"] = {**_c("U", [(0.0, DD_LEN), (DD_LEN + _gap, DD_LEN)]), "note": f"{FAMILIES['u_typ']['note']}; two 1 ms dips, the second {_gap * 1e3:g} ms after the first ends (the supervisor re-trigger)", "fam": "dd", "len": DD_LEN, "label": _name, "gap": _gap}
TYP = "u_typ_1ms"


def t_end(c: dict) -> float:
    """Time the 12 V is back for good, and the run's stop time."""
    last = c["events"][-1]
    return T_REM + last[0] + last[1] + T_EDGE


def t_stop(c: dict) -> float:
    return t_end(c) + T_REC


def _f(x: float) -> str:
    return PU._f(x)


def _pwl(c: dict) -> str:
    pts = [(0.0, 1), (T_REM, 1)]
    for t0, ln in c["events"]:
        a = T_REM + t0
        pts += [(a, 1), (a + T_EDGE, 0), (a + ln, 0), (a + ln + T_EDGE, 1)]
    return "PWL(" + " ".join(f"{_f(t)} {v}" for t, v in pts) + ")"


def sup_levels(k: dict) -> dict:
    """The supervisors' falling thresholds of a corner (VIT x (1 + sign x tolerance)): what the deck's SUP_SEQ blocks use."""
    return {"U50": P.SUP_VIT_G09_V * (1 + k["vit_sign"] * P.SUP_VIT_TOL), "U51": P.SUP_VIT_G18_V * (1 + k["vit_sign"] * P.SUP_VIT_TOL)}


def deck(name: str) -> str:
    c = CORNERS[name]
    k = PU.corner_values(c)
    ic = IN.input_caps()
    cin = {"min": "min_f", "typ": "typ_f", "max": "max_f"}[c["caps"]]
    wall = c["ad"] == "W"
    on, off = "1", _pwl(c)
    L = [f"* brd-03 SEQ-06 12 V dip, corner {name}: {c['note']}.",
         "* Generated by analysis/sequencing/models/dip.py. The run starts from the all-off state, the 12 V rises, the circuit settles to its operating point, the 12 V is interrupted at t = 0.6 s and returns.",
         ".include analysis/_shared/sim/spice/regulators_seq.lib", ".options method=gear reltol=1e-4 abstol=1e-9 vntol=1e-7 itl4=200",
         f"Vsrc src 0 PWL(0 0 {_f(T_RAMP)} {_f(k['v12'])})",
         ".model SWB SW(Vt=0.5 Vh=0.1 Ron=0.001 Roff=1e9)", f".model SWC SW(Vt=0.5 Vh=0.1 Ron={_f(PU.R_SRC_OHM)} Roff=1e9)",
         f"Vc1 c1 0 {off if wall else 'DC 1'}", f"Vc2 c2 0 {'DC 1' if wall else off}",
         "S1 src nadp c1 0 SWB", "S2 nadp n12 c2 0 SWC", "Resr_ad nadp nadpc 0.01", f"Cad nadpc 0 {_f(c['cad'] if c['cad'] else RM.CAD_RANGE[1])}",
         f"Resr12 n12 n12c {_f(ic['rail']['esr_typ_ohm'])}", f"Cin12 n12c 0 {_f(ic['rail'][cin] + ic['jack'][cin])}"]
    L += PU.tree(c, k, load=RM.MODELS[c["model"]], ctl_c=RM.CTL_C)
    L.append(f".tran {_f(TMAX_S)} {_f(t_stop(c))} 0 {_f(TMAX_S)}")
    return "\n".join(L) + "\n"


def probes() -> list[str]:
    return ["n12", *[NODE[r] for r in RAILS], "nen", "npg"]


def pairs() -> list[tuple]:
    return [(NODE["3V3D"], NODE["1V8"], P.FP_VCCO2AUX_V)]


def jobs() -> list[dict]:
    out = []
    for nm, c in CORNERS.items():
        k = PU.corner_values(c)
        sl = sup_levels(k)
        over = [(NODE["1V0"], P.FP_VDRINT_V, "below"), (NODE["1V8"], P.FP_VDRI_V, "below"), (NODE["1V0"], sl["U50"], "below"), (NODE["1V8"], sl["U51"], "below")]
        out.append({"name": nm, "deck": deck(nm), "probes": probes(), "keep": KEEP, "t_from": T_FROM, "t_stop": t_stop(c), "eps_v": EPS_V, "stats_from": T_REM, "meta": f"{nm}|{t_stop(c)}|{TMAX_S}|{pairs()}|{over}|from{T_REM}|keep{KEEP}|t{T_FROM}|eps{EPS_V}", "pairs": pairs(),
                    "windows": [("pre", *PRE)], "over": over})
    return out


# ----------------------------------------------------------------------------------------------------------------------- measurement
def _cross_up(t: np.ndarray, v: np.ndarray, level: float, after: float):
    for i in range(1, len(t)):
        if t[i] >= after and v[i - 1] < level <= v[i]:
            return float(t[i - 1] + (t[i] - t[i - 1]) * (level - v[i - 1]) / (v[i] - v[i - 1]))
    return None


def _cross_up_last(t: np.ndarray, v: np.ndarray, level: float, after: float):
    out = None
    for i in range(1, len(t)):
        if t[i] >= after and v[i - 1] < level <= v[i]:
            out = float(t[i - 1] + (t[i] - t[i - 1]) * (level - v[i - 1]) / (v[i] - v[i - 1]))
    return out


def rail_restart(t: np.ndarray, v: np.ndarray, t_on: float, final: float, pre: float) -> dict:
    """What a rail does after the dip: its lowest value, whether it fell below 90 % of its pre-dip value at all (`dipped`), the ramp of its last rise from the start of that rise (the last time within 2 % of the final value
    above the lowest value) to 90 % of the final value, scaled to GND to 90 % (the sheet's definition of the ramp time, Table 7, read for a restart from a nonzero rail: the time a linear ramp from 0 takes at the same slope),
    the largest fall back on the way up (a monotonic ramp: UG470 p80) and the time of 90 % after `t_on`."""
    m = t > T_REM
    vm, tm = v[m], t[m]
    imin = int(np.argmin(vm))
    vmin, tmin = float(vm[imin]), float(tm[imin])
    dipped = vmin < 0.9 * pre
    out: dict[str, Any] = {"vmin": vmin, "t_min": tmin - T_REM, "v_at_on": float(np.interp(t_on, t, v)), "dipped": bool(dipped), "t90": None, "ramp_eq": None, "fallback_v": 0.0, "v_start": None}
    if not dipped:
        return out
    t90 = _cross_up_last(t, v, 0.9 * final, tmin)
    if t90 is None:
        return out
    seg = (t >= tmin) & (t <= t90)
    ts, vs = t[seg], v[seg]
    low = vs <= vmin + 0.02 * final
    t_start = float(ts[np.flatnonzero(low)[-1]])
    v_start = float(np.interp(t_start, t, v))
    out["t90"] = t90 - t_on
    out["v_start"] = v_start
    out["ramp_eq"] = (t90 - t_start) * 0.9 / max(0.9 - v_start / final, 1e-6)
    run = np.maximum.accumulate(vs[ts >= t_start])
    out["fallback_v"] = float(np.max(run - vs[ts >= t_start]))
    return out


def analyse_run(res: dict, name: str) -> dict:
    t = np.array(res["t_s"])
    st = res["stats"]
    c = CORNERS[name]
    te = t_end(c)
    out: dict[str, Any] = {"rails": {}, "t_on": te - T_REM}
    pre = st["windows"]["pre"]
    k = PU.corner_values(c)
    for r in RAILS:
        node = NODE[r]
        v = np.array(res["v"][node]) if node in res["v"] else None
        p0, pr = pre[node]["mean"], st["probes"][node]
        rr = {"pre": p0, "pre_dev": pre[node]["dev"], "final": pr["final"], "final_dev": pr["dev"], "max": pr["max"], "min": pr["min"],
              "overshoot_v": max(0.0, pr["max"] - max(p0 + pre[node]["dev"], pr["final"])), "returned": abs(pr["final"] - p0) <= RETURN_TOL * abs(p0) + RETURN_FLOOR_V}
        if v is not None:
            rr.update(rail_restart(t, v, te, pr["final"], p0))
        else:                                                                    # a rail whose waveform is not stored: its extremes are the full run's
            rr.update({"vmin": pr["min"], "t_min": None, "v_at_on": None, "dipped": bool(pr["min"] < 0.9 * p0), "t90": None, "ramp_eq": None, "fallback_v": 0.0, "v_start": None})
        out["rails"][r] = rr
    out["pre12"] = pre["n12"]["mean"]
    out["v12_min"] = st["probes"]["n12"]["min"]
    sl = sup_levels(k)
    nen, npg = (np.array(res["v"][x]) for x in ("nen", "npg"))
    tw = P.SUP_SENSE_TW_S
    dw0, dw1 = st["over"][f"{NODE['1V0']}|{sl['U50']}|below"], st["over"][f"{NODE['1V8']}|{sl['U51']}|below"]
    out["sup"] = {"U50": {"dwell_s": dw0, "asserted": bool(dw0 >= tw), "level": sl["U50"]}, "U51": {"dwell_s": dw1, "asserted": bool(dw1 >= tw), "level": sl["U51"]}}
    out["sup"]["U50"]["t_release_s"] = (lambda x: None if x is None else x - te)(_cross_up_last(t, nen, P.LD_EN_HIGH_MIN_V, te))
    out["sup"]["U51"]["t_release_s"] = (lambda x: None if x is None else x - te)(_cross_up_last(t, npg, P.LD_EN_HIGH_MIN_V, te))
    out["retention"] = {"1V0": {"dwell_s": st["over"][f"{NODE['1V0']}|{P.FP_VDRINT_V}|below"], "min": out["rails"]["1V0"]["min"]},
                        "1V8": {"dwell_s": st["over"][f"{NODE['1V8']}|{P.FP_VDRI_V}|below"], "min": out["rails"]["1V8"]["min"]}}
    out["config_lost"] = bool(out["retention"]["1V0"]["min"] < P.FP_VDRINT_V or out["retention"]["1V8"]["min"] < P.FP_VDRI_V)
    pf = st["pairs"][f"{NODE['3V3D']}-{NODE['1V8']}"]
    out["vcco_minus_vccaux"] = {"max": pf["max"], "t_over": pf["t_over"]}
    # FPGA ready: the last of its three supplies at 90 % of its final value, then TPOR
    t90 = [out["rails"][r]["t90"] for r in FPGA if out["rails"][r]["t90"] is not None]          # a rail that never fell below 90 % has none: it does not delay the FPGA
    out["fpga_t90_last_s"] = (max(t90) if t90 else 0.0) if out["config_lost"] else None
    out["final_dev_max_v"] = max(out["rails"][r]["final_dev"] / abs(out["rails"][r]["final"]) for r in RAILS if abs(out["rails"][r]["final"]) > 0.1)
    out["settled"] = bool(out["final_dev_max_v"] <= SETTLE_BAND)
    out["returned"] = all(out["rails"][r]["returned"] for r in RAILS)
    out["return_err_v"] = max(abs(out["rails"][r]["final"] - out["rails"][r]["pre"]) for r in RAILS)
    out["return_err_rail"] = max(RAILS, key=lambda r: abs(out["rails"][r]["final"] - out["rails"][r]["pre"]))
    out["return_ratio"] = max(abs(out["rails"][r]["final"] - out["rails"][r]["pre"]) / (RETURN_TOL * abs(out["rails"][r]["pre"]) + RETURN_FLOOR_V) for r in RAILS)
    return out


def analyse() -> dict:
    from analysis.sequencing.sim import dip as SIM
    runs = {j["name"]: analyse_run(SIM.load(j), j["name"]) for j in jobs()}
    return {"runs": runs, "summary": summarise(runs), "corners": {k: {"note": v["note"], "fam": v["fam"], "len": v["len"], "label": v["label"], "ad": v["ad"]} for k, v in CORNERS.items()},
            "assumptions": {"return": A_RETURN, "por": A_POR, "load": RM.A_LOAD, "adapter": RM.A_ADAPTER}, "lengths": LENGTHS, "t_rem": T_REM}


def _first_len(runs: dict, fam: str, pred) -> float | None:
    """Shortest dip length of a family for which `pred(run)` holds (None when none does)."""
    for lab, ln in LENGTHS.items():
        if pred(runs[f"{fam}_{lab}"]):
            return ln
    return None


def summarise(runs: dict) -> dict:
    S: dict[str, Any] = {}
    sing = [k for k, c in CORNERS.items() if c["fam"] != "dd"]
    # starting point: the pre window of every run inside the power.yaml rated-bound band
    bands = {r: [IN.rail_v(r, "rated_bound")["min"], IN.rail_v(r, "rated_bound")["max"]] for r in RAILS}
    dist = {r: {k: min(v["rails"][r]["pre"] - bands[r][0], bands[r][1] - v["rails"][r]["pre"]) for k, v in runs.items()} for r in RAILS}
    wr = min(RAILS, key=lambda r: min(dist[r].values()))
    S["pre"] = {"worst_rail": wr, "inside_worst": min(dist[wr].values()), "corner": min(dist[wr], key=dist[wr].get), "inside_typ": dist[wr][TYP],
                "dev_max": max(v["rails"][r]["pre_dev"] / abs(v["rails"][r]["pre"]) for v in runs.values() for r in RAILS if abs(v["rails"][r]["pre"]) > 0.1)}
    # final state
    S["final"] = {"typ": runs[TYP]["return_err_v"], "worst": max(v["return_err_v"] for v in runs.values()), "corner": max(runs, key=lambda k: runs[k]["return_err_v"]),
                  "rail": runs[max(runs, key=lambda k: runs[k]["return_err_v"])]["return_err_rail"], "ratio_typ": runs[TYP]["return_ratio"], "ratio_worst": max(v["return_ratio"] for v in runs.values()),
                  "ratio_corner": max(runs, key=lambda k: runs[k]["return_ratio"]), "dev_worst": max(v["final_dev_max_v"] for v in runs.values()), "dev_corner": max(runs, key=lambda k: runs[k]["final_dev_max_v"]),
                  "unsettled": sorted(k for k, v in runs.items() if not v["settled"]), "not_returned": sorted(k for k, v in runs.items() if not v["returned"]), "n": len(runs)}
    # ride-through: shortest dip that takes the rails below the data-retention levels
    lens = {}
    for fam in FAMILIES:
        lens[fam] = {"config": _first_len(runs, fam, lambda r: r["config_lost"]),
                     "u50": _first_len(runs, fam, lambda r: r["sup"]["U50"]["asserted"]), "u51": _first_len(runs, fam, lambda r: r["sup"]["U51"]["asserted"]),
                     "dip_rail": _first_len(runs, fam, lambda r: any(r["rails"][x]["dipped"] for x in RAILS))}
    S["shortest"] = lens
    for key in ("config", "u50", "u51", "dip_rail"):
        d = {f: v[key] for f, v in lens.items() if v[key] is not None}
        S[f"shortest_{key}"] = {"typ": lens["u_typ"][key], "min": min(d.values()), "min_family": min(d, key=d.get), "all": lens}
    # supervisor release after the 12 V is back: the latest U50 and U51 release in any run where it asserted; and the re-trigger
    for ref, key in (("U50", "t_release_s"), ("U51", "t_release_s")):
        d = {k: v["sup"][ref][key] for k, v in runs.items() if v["sup"][ref]["asserted"] and v["sup"][ref][key] is not None}
        S[f"release_{ref}"] = {"typ": runs[TYP]["sup"][ref][key] if runs[TYP]["sup"][ref]["asserted"] else None, "worst": max(d.values()), "corner": max(d, key=d.get), "best": min(d.values()), "best_corner": min(d, key=d.get), "n": len(d),
                               "never": sorted(k for k, v in runs.items() if v["sup"][ref]["asserted"] and v["sup"][ref][key] is None)}
    dd = {k: runs[k] for k in runs if CORNERS[k]["fam"] == "dd"}
    ref_rel = runs[TYP]["sup"]["U50"]["t_release_s"]
    S["retrigger"] = {k: {"gap": CORNERS[k]["gap"], "u50_dwell": v["sup"]["U50"]["dwell_s"], "u50_release": v["sup"]["U50"]["t_release_s"], "u51_release": v["sup"]["U51"]["t_release_s"],
                          "u50_asserted": v["sup"]["U50"]["asserted"], "single_release": ref_rel, "config_lost": v["config_lost"]} for k, v in dd.items()}
    S["retrigger"]["single_1ms"] = {"u50_release": ref_rel, "u51_release": runs[TYP]["sup"]["U51"]["t_release_s"], "u50_asserted": runs[TYP]["sup"]["U50"]["asserted"]}
    # restart into a precharged output: peak above the pre-dip value (SEQ-01's headroom rows), over every run
    S["overshoot"] = {}
    for r in RAILS:
        d = {k: v["rails"][r]["overshoot_v"] for k, v in runs.items()}
        S["overshoot"][r] = {"typ": d[TYP], "worst": max(d.values()), "corner": max(d, key=d.get), "final_hi": max(v["rails"][r]["final"] for v in runs.values())}
    # FPGA ramp on a restart from a nonzero rail
    S["ramp"] = {}
    for r in FPGA:
        d = {k: v["rails"][r]["ramp_eq"] for k, v in runs.items() if v["rails"][r]["ramp_eq"] is not None}
        fb = {k: v["rails"][r]["fallback_v"] for k, v in runs.items() if v["rails"][r]["dipped"]}
        S["ramp"][r] = {"typ": runs[TYP]["rails"][r]["ramp_eq"], "min": min(d.values()), "min_corner": min(d, key=d.get), "max": max(d.values()), "max_corner": max(d, key=d.get), "n": len(d),
                        "start_frac_max": max(v["rails"][r]["v_start"] / v["rails"][r]["final"] for v in runs.values() if v["rails"][r]["v_start"] is not None), "start_frac_corner": max((k for k, v in runs.items() if v["rails"][r]["v_start"] is not None), key=lambda k: runs[k]["rails"][r]["v_start"] / runs[k]["rails"][r]["final"]), "fallback_max": max(fb.values()), "fallback_corner": max(fb, key=fb.get), "fallback_typ": runs[TYP]["rails"][r]["fallback_v"],
                        "vmin_at_min_ramp": runs[min(d, key=d.get)]["rails"][r]["vmin"], "final_typ": runs[TYP]["rails"][r]["final"]}
    fm = {k: v["vcco_minus_vccaux"]["max"] for k, v in runs.items()}
    ft = {k: v["vcco_minus_vccaux"]["t_over"] for k, v in runs.items()}
    pre_d = runs[TYP]["rails"]["3V3D"]["pre"] - runs[TYP]["rails"]["1V8"]["pre"]
    S["vcco_aux"] = {"typ": fm[TYP], "worst": max(fm.values()), "corner": max(fm, key=fm.get), "t_over_max": max(ft.values()), "t_over_corner": max(ft, key=ft.get), "pre_typ": pre_d}
    # FPGA power-on reset after a configuration loss: the last supply at 90 % plus TPOR
    lost = {k: v for k, v in runs.items() if v["config_lost"]}
    t90 = {k: v["fpga_t90_last_s"] for k, v in lost.items()}
    S["por"] = {"n_lost": len(lost), "n": len(runs), "t90_last_typ": runs[TYP]["fpga_t90_last_s"], "t90_last_max": max(t90.values()), "t90_last_corner": max(t90, key=t90.get), "t90_last_min": min(t90.values()),
                "tpor_min_s": P.FP_TPOR_MIN_S, "tpor_max_s": P.FP_TPOR_MAX_50MS_S, "tpor_max_1ms_s": P.FP_TPOR_MAX_1MS_S}
    return S
