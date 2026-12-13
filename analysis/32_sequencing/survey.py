"""ana-02 audit, survey stage 1 (2026-12-12): the whole power-up, power-down and 12 V removal of the board, every rail and every
interface between parts on different rails, judged from the simulated rail waveforms of the tree model (powerup.py), with
the start-up of the bucks, U21 and U25 checked against figures outside the model.

Three commands:

    ./run --sim-batch python3 -u analysis/32_sequencing/survey.py --runs      the tree over the survey's corner set -> sim/survey_runs.json
    ./run --sim-batch python3 -u analysis/32_sequencing/survey.py --anchors   31's buck and U21 models at start-up -> sim/survey_anchors.json
    ./run --native python3 analysis/32_sequencing/survey.py                   the rows and the corner table -> sim/survey.json (no simulator)

--runs  The tree netlist of powerup.py (the board as built, no fix, IF off), the same netlist text and so the same cache entries
        (simcache.py) where a case is already in powerup.json: the typical case (nominal parts, 25 C), and the eight power corners
        of powerup.corners() with U39 as both models (nosink / ti), in the three temperature cases of startup.py (ambient 0 to
        70 C, local typical, local worst: each adjustable LD39200's divider corner taken from its own case), and the slow 12 V
        fall of a wall-switched adapter (seqdata.ADAPTER_C_UF) at the two extreme corners. From every waveform: each rail's
        ramp (10 % to 90 % of its settled value, and to 90 % of nominal as DS181 Table 7 reads it), the largest drop while it
        rises (monotonic), its overshoot and its fall after removal; for every driver rail and receiver rail of an interface
        the largest difference at power-up and after removal, and the time it is above the receiver's offset.
--anchors  The start-up of analysis/31_power's own behavioural models, run as committed (sim/sv_buck_u17_step.cir and the U18,
        U19 ones: the averaged peak-current-mode buck with L5 to L7, the derated output capacitance and the fitted loop, over
        the sheet's soft start) and 31's U21 model (sim/sv_ldo_u21_step.cir) with its reference ramped as the tree ramps it;
        only the `.step` line, the soft-start parameter and the stop time are set here (one model per part: these are not
        rewritten). Their ramps are compared with the tree's (powerup_sim BUCKD and X_TPS7A49) and with the sheets' own
        start-up plots (LMR51420 Figure 9-4 p20, TPS7A49 Figure 20 p10), read below with their reading error.
default  sim/survey.json: one record per row of coverage.yaml (typical, worst over tolerance and supply at 0 to 70 C, worst
        with the local temperature typical, worst with the local temperature worst, the corner of each, and the limit), the
        corner table (every worst-case factor and placeholder), and the anchors. A result that exists only in the local-worst
        case, where the dividers of the LD39200s are clamped at their 155 C rating and their raw local temperature is above it,
        is marked `above_rating` and is not the row's worst.
"""
from __future__ import annotations

import copy
import csv
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
SIM = HERE / "sim"
RUNS = SIM / "survey_runs.json"
ANCH = SIM / "survey_anchors.json"
OUT = SIM / "survey.json"

import seqdata as D  # noqa: E402
sys.path.insert(0, str(HERE))            # seqdata puts tools/ first, which has a limits.py of its own
import limits as LIM  # noqa: E402

# ---- the rails of the tree model and their nodes (powerup.NODE_ALL plus 5VF) --------------------------------------------------
RAIL_NODE = {"12V": "v12", "5V6": "v5v6", "3V8": "v3v8", "1V0": "v1v0", "1V8": "v1v8", "3V3D": "v3v3d", "3V3A": "v3v3a",
             "3V0": "v3v0", "3V0RF": "v3v0r", "5V": "v5v", "5VF": "v5f", "10V": "v10"}
TEMP_CASES = ("ambient", "local_typ", "local_worst")

# ---- every interface between two rails the netlist shows, as (driver node, receiver node): the receiver's limit is an offset
# above its own rail, from its sheet (sheet, page, what). The receiver pins of each are listed in coverage.yaml.
ADF, AMD, TLV, LP, TPS, LTC = ("adi-adf4158-datasheet", "amd-ds181-artix7-datasheet", "ti-tlv172-datasheet",
                               "ti-lp5907-datasheet", "ti-tps7a49-datasheet", "adi-ltc2293-2292-2291-datasheet")
PAIRS = {
    "d3v3d_over_3v3a": ("v3v3d", "v3v3a", 0.3, (ADF, 7, "Table 4: digital I/O and REFIN to GND -0.3 V to VDD + 0.3 V")),
    "d3v3a_over_3v3d": ("v3v3a", "v3v3d", LIM.FPGA_PIN_ABS_V[1], (AMD, 1, "Table 1: I/O input voltage -0.4 V to VCCO + 0.55 V")),
    "d3v3a_over_5v": ("v3v3a", "v5v", 0.3, (ADF, 7, "Table 4: VP to VDD -0.3 V to +5.8 V (VP not below VDD - 0.3 V)")),
    "d5v_over_10v": ("v5v", "v10", 0.5, (TLV, 7, "7.1: signal input (V-) - 0.5 V to (V+) + 0.5 V; note 2: a transient beyond "
                                                "it current-limited to 10 mA")),
    "dvcm_over_3v3a": ("vcm", "v3v3a", None, ("adi-lt6232-datasheet", 2, "no input-voltage row; input current +-40 mA (Note 2)")),
    "d3v3d_over_5v": ("v3v3d", "v5v", 0.0, ("qorvo-tqp5525-datasheet", 2, "recommended operating: control voltage high at most VCC1 "
                                                                          "(no absolute maximum for PA_EN)")),
    "d3v3d_over_3v0": ("v3v3d", "v3v0", 0.3, (LTC, 2, "the absolute maximum table is stated at OVDD = VDD; inputs VDD + 0.3 V")),
    "d3v0_over_3v8": ("v3v0", "v3v8", 0.3, (LP, 4, "note 2: VOUT at most VIN + 0.3 V")),
    "d3v0rf_over_3v8": ("v3v0r", "v3v8", 0.3, (LP, 4, "note 2: VOUT at most VIN + 0.3 V")),
    "d10v_over_12v": ("v10", "v12", 0.3, (TPS, 5, "OUT pin to IN pin -36 to +0.3 V")),
    "d5v_over_5v6": ("v5v", "v5v6", None, (D.LD, 9, "6.5: no reverse current OUT to IN (VOUT -0.3 to 7 V, p5)")),
    "d1v8_over_3v8": ("v1v8", "v3v8", None, (D.LD, 9, "6.5: no reverse current OUT to IN")),
    "d3v3a_over_3v8": ("v3v3a", "v3v8", None, (D.LD, 9, "6.5: no reverse current OUT to IN")),
    "d3v3d_over_3v8": ("v3v3d", "v3v8", None, (D.LD, 9, "6.5: no reverse current OUT to IN")),
    "d1v0_over_12v": ("v1v0", "v12", None, (D.LMR, 4, "SW -0.3 to 38 V; no rating of VOUT above VIN")),
    "d3v8_over_12v": ("v3v8", "v12", None, (D.LMR, 4, "SW -0.3 to 38 V; no rating of VOUT above VIN")),
    "d5v6_over_12v": ("v5v6", "v12", None, (D.LMR, 4, "SW -0.3 to 38 V; no rating of VOUT above VIN")),
}

# ---- the lowest absolute maximum on each rail (the headroom a start-up overshoot may use), with its sheet and page ------------
NOMINAL = {"12V": 12.0, "5V6": 5.6, "3V8": 3.809, "1V0": 1.008, "1V8": 1.8, "3V3D": 3.3, "3V3A": 3.3, "3V0": 3.0, "3V0RF": 3.0,
           "5V": 5.0, "5VF": 5.0, "10V": 10.07}
HEADROOM = {
    "12V": (25.0, "dk-cl21a106kaynnne p1: 25 V rating of the 12 V capacitors (the lowest on the rail)"),
    "5V6": (7.0, "st-ld39200-datasheet p5: VIN -0.3 to 7 V (U22)"),
    "3V8": (6.0, "ti-lp5907-datasheet p4: VIN -0.3 to 6 V (U20, U39)"),
    "1V0": (1.1, "amd-ds181-artix7-datasheet p1: VCCINT and VCCBRAM absolute maximum 1.1 V"),
    "1V8": (2.0, "amd-ds181-artix7-datasheet p1: VCCAUX and VCCADC absolute maximum 2.0 V"),
    "3V3D": (3.6, "amd-ds181-artix7-datasheet p1: VCCO absolute maximum 3.6 V"),
    "3V3A": (4.0, "adi-adf4158-datasheet p7: VDD to GND -0.3 to +4 V (U1)"),
    "3V0": (4.0, "adi-ltc2293-2292-2291-datasheet p2: VDD 4 V (U8)"),
    "3V0RF": (3.5, "adi-hmc431lp4-datasheet p3: Vcc +3.5 V (U10)"),
    "5V": (5.8, "adi-adf4158-datasheet p7: VP to GND -0.3 to +5.8 V (U1 through FB2)"),
    "5VF": (5.5, "adi-adl5802-datasheet p5: supply voltage VPOS 5.5 V (U29)"),
    "10V": (11.0, "adi-hmc431lp4-datasheet p3: Vtune 0 to +11 V (U10, driven by U7 from 10V)"),
}
ADF_ICP_K = D.const("ADF_ICP_K", 25.5, "adi-adf4158-datasheet", 8,"ICP = 25.5 / RSET (the charge pump current setting)")
R1_OHM = 5490.0                       # R1 (RSET of U1), the netlist
C_IF_F = 10e-9                        # C9, C16, C37, C38: the IF coupling capacitors, the netlist

# ---- the sheets' own start-up figures (anchors outside the models), read from the plots -------------------------------------
# LMR51420 Figure 9-4 (p20, start-up by VIN; 12 V to 5 V, 500 kHz, 10 uH, 44 uF, 2 ms/div): VOUT rises as a straight line from
# the end of the VIN step to its final value in 4.2 +- 0.3 ms (75 px of 35.8 px/div, +- 5 px), no overshoot, no step back.
LMR_FIG94 = D.const("LMR_FIG94", dict(t_rise_ms=4.2, err_ms=0.3, shape="linear, monotonic, no overshoot"), D.LMR, 20,
                    "Figure 9-4 start-up by VIN: VOUT 0 to 5 V in about 4.2 ms at 2 ms/div (read +-0.3 ms)")
# TPS7A49 Figure 20 (p10, CNR/SS = 10 nF, VOUT 1.2 V, 100 mA, 10 uF, 5 ms/div): VOUT rises exponentially. The points are
# tps7a49_fig20.csv (seqdata.TPS_FIG20); startup.fit_fig20() fits tau, and the tree's U21 is that fit scaled with C95 (ana-02
# audit). Equation 1 (p12) gives tSS = 14 ms for the same 10 nF: where the curve ends (about four time constants).
TPS_ACC = D.const("TPS_ACC", 0.025, D.TPS, 6, "6.5 VOUT overall accuracy -2.5 to +2.5 % (VOUT(nom) + 1 V to 35 V, 1 to 150 mA)")
TPS_FIG20_ERR_MS = 0.3                # reading error of a time on the figure (+- 7 px of 112 px per 5 ms division)
# LD39200 Figure 22 (p13, VOUT = VREF, 1 A, 10 uF, no CBYP, 50 us/div): 90 % of 0.5 V about 36 us after EN. Not used in the tree
# (U22 to U24 have CBYP, U25 is the fixed part of Figure 23); kept as the second figure of the reference's own ramp.
LD_FIG22 = D.const("LD_FIG22", dict(t90_us=36.0, err_us=8.0), D.LD, 13,
                   "Figure 22 enable start-up VOUT = VREF, no CBYP: 90 % about 36 us after EN (read +-8 us)")


# ================================================================================================== waveform metrics
def rail_metrics(t, y, vnom, t_off):
    import numpy as np
    up = t < t_off
    tu, yu = t[up], y[up]
    vf = float(np.interp(t_off - 1e-3, t, y))

    def cross(tt, yy, thr, rising=True):
        idx = np.nonzero(yy >= thr)[0] if rising else np.nonzero(yy <= thr)[0]
        if not len(idx):
            return None
        i = idx[0]
        if i == 0:
            return float(tt[0])
        return float(tt[i - 1] + (tt[i] - tt[i - 1]) * (thr - yy[i - 1]) / (yy[i] - yy[i - 1]))

    out = {"v_final": vf, "peak_v": float(yu.max()) if len(yu) else None}
    t01, t10, t90f = cross(tu, yu, 0.01 * vnom), cross(tu, yu, 0.1 * vf), cross(tu, yu, 0.9 * vf)
    t90n = cross(tu, yu, 0.9 * vnom)
    out.update(t01_ms=None if t01 is None else t01 * 1e3, t10_ms=None if t10 is None else t10 * 1e3,
               t90_final_ms=None if t90f is None else t90f * 1e3, t90_nom_ms=None if t90n is None else t90n * 1e3,
               ramp_10_90_final_ms=None if (t10 is None or t90f is None) else (t90f - t10) * 1e3,
               ramp_01_90_nom_ms=None if (t01 is None or t90n is None) else (t90n - t01) * 1e3)
    # monotonic: the largest drop below the running maximum between 10 % and 98 % of the final value
    t98 = cross(tu, yu, 0.98 * vf)
    if t10 is not None and t98 is not None:
        m = (tu >= t10) & (tu <= t98)
        yy = yu[m]
        out["mono_drop_mv"] = float((np.maximum.accumulate(yy) - yy).max() * 1e3) if len(yy) else 0.0
    else:
        out["mono_drop_mv"] = None
    out["overshoot_pct"] = float(100.0 * (yu.max() / vf - 1.0)) if vf > 0.05 else None
    dn = t >= t_off
    td, yd = t[dn], y[dn]
    t10d = cross(td, yd, 0.1 * vf, rising=False)
    out["fall_10_ms"] = None if t10d is None else (t10d - t_off) * 1e3
    out["fall_bounce_mv"] = float((yd - np.minimum.accumulate(yd)).max() * 1e3) if len(yd) else 0.0
    return out


def pair_metrics(t, a, b, offset, t_off):
    import numpy as np
    dt = np.diff(t, prepend=t[0])
    d = a - b
    out = {}
    for ph, m in (("up", t < t_off), ("down", t >= t_off)):
        k = int(np.argmax(d[m]))
        out[ph] = {"max_v": float(d[m][k]), "t_ms": float(t[m][k] * 1e3), "v_drv": float(a[m][k]), "v_rcv": float(b[m][k]),
                   "t_above_ms": None if offset is None else float(dt[m][d[m] > offset].sum() * 1e3)}
    return out


def case_metrics(w, t, t_off):
    import numpy as np
    nom = {"12V": 12.0, "5V6": 5.6, "3V8": 3.809, "1V0": 1.008, "1V8": 1.8, "3V3D": 3.3, "3V3A": 3.3, "3V0": 3.0, "3V0RF": 3.0,
           "5V": 5.0, "5VF": 5.0, "10V": 10.0}            # the set points (powerup_sim.NOM and startup.NOM)
    rails = {r: rail_metrics(t, w[n], nom[r], t_off) for r, n in RAIL_NODE.items()}
    w = dict(w, vcm=np.maximum(w["vcma"], w["vcmb"]))
    pairs = {k: pair_metrics(t, w[a], w[b], off, t_off) for k, (a, b, off, _) in PAIRS.items()}
    return {"rails": rails, "pairs": pairs, "v10_peak_v": float(w["v10"].max()), "v3v3d_peak_v": float(w["v3v3d"].max()),
            "slew_3v3d_v_per_ms": float(np.max(np.diff(w["v3v3d"]) / np.maximum(np.diff(t), 1e-12)) * 1e-3)}


# ================================================================================================== the runs
def jobs(PU, inp):
    """(tag, temperature case, params, inp) of every survey case."""
    cd = dict(PU.corners())
    inps = {}
    for tc in TEMP_CASES:
        x = copy.deepcopy(inp)
        for reg, rec in x["ldo_adj"].items():
            rec["corners"] = rec["by_case"][tc]
        inps[tc] = x
    J = [("typ_if0_nosink", "typ", PU.params(corner="typ"), inps["ambient"])]
    for tc in TEMP_CASES:
        for nm, kw in PU.corners():
            for mode in ("nosink", "ti"):
                J.append(("%s_%s_if0_%s" % (tc, nm, mode), tc, PU.params(**kw, u39=mode), inps[tc]))
        for nm in PU.TWO:
            J.append(("%s_wall_%s_if0_nosink" % (tc, nm), tc,
                      PU.params(**cd[nm], c_adapter_uF=D.ADAPTER_C_UF, tstop=PU.T_OFF_MS + 120.0), inps[tc]))
    J.append(("typ_wall_if0_nosink", "typ", PU.params(corner="typ", c_adapter_uF=D.ADAPTER_C_UF, tstop=PU.T_OFF_MS + 120.0),
              inps["ambient"]))
    # decision 2 of the audit fix: U21 with a reverse path OUT to IN (seqdata.U21_BODY, assumed), the typical case and the two
    # extreme corners at 0 to 70 C, unplugged and wall-switched. Kept apart from the rows' worst (survey row u21_body).
    for nm, kw in [("typ", dict(corner="typ"))] + [(n, cd[n]) for n in PU.TWO]:
        tc = "typ" if nm == "typ" else "ambient"
        J.append(("%s_%s_u21body_if0_nosink" % (tc, nm), tc, PU.params(**kw, u21_body=True), inps["ambient"]))
        J.append(("%s_wall_%s_u21body_if0_nosink" % (tc, nm), tc,
                  PU.params(**kw, u21_body=True, c_adapter_uF=D.ADAPTER_C_UF, tstop=PU.T_OFF_MS + 120.0), inps["ambient"]))
    return J


def runs(n_jobs: int = 3) -> int:
    os.environ.setdefault("RX1_PU_WORK", "/tmp/ana02_sequencing_sim")
    import numpy as np
    import powerup as PU
    import simcache
    nl, inp, vcm_c, v = PU.build_inputs()
    loads, ia, fit = PU.load_table(nl), PU.avdd_ma(), PU.P.fit_ld39200()
    J = jobs(PU, inp)
    print("survey runs: %d cases" % len(J), flush=True)

    def one(job):
        tag, tc, p, x = job
        text = PU.netlist(p, loads, fit, x, ia, v, vcm_c)[0]
        sim = simcache.run(text, None, ton_us=p["ton"], timeout=p["timeout_s"])
        low = {k.lower(): np.asarray(z, dtype=float) for k, z in sim.items() if k not in ("log_warn", "meas")}
        t = np.abs(low["t"])
        names = (set(RAIL_NODE.values()) - {"v5f"}) | {"vcma", "vcmb"}
        w = {n: low["v(%s)" % n] for n in names}
        w["v5f"] = np.clip(w["v5v"], 0.0, 5.0)      # the model's 5VF: Bv5f = min(max(V(v5v), 0), 5), FB13 as a short (not saved)
        m = case_metrics(w, t, p["t_off"] * 1e-3)
        m.update(temp_case=tc, corner=p["corner"], u39=p["u39"], wall=bool(p.get("c_adapter_uF")), log_warn=bool(sim["log_warn"]),
                 u21_body=bool(p.get("u21_body")))
        if p.get("u21_body"):
            i = low["i(dbody21)"]
            dn = t >= p["t_off"] * 1e-3
            q = float(np.sum(np.maximum(i[dn][1:], 0) * np.diff(t[dn])))
            m["u21_body_i"] = {"peak_ma": float(i[dn].max() * 1e3), "t_peak_ms": float(t[dn][int(np.argmax(i[dn]))] * 1e3),
                               "charge_uc": q * 1e6, "t_over_1ma_ms": float(np.sum(np.diff(t[dn])[i[dn][1:] > 1e-3]) * 1e3)}
        print("%-44s 1V8 ramp %6.2f ms  3V3D-3V3A down %+.3f V  3V3A-3V3D up %+.3f V  3V3A-5V %+.3f V" % (
            tag, m["rails"]["1V8"]["ramp_01_90_nom_ms"] or -1, m["pairs"]["d3v3d_over_3v3a"]["down"]["max_v"],
            m["pairs"]["d3v3a_over_3v3d"]["up"]["max_v"], max(m["pairs"]["d3v3a_over_5v"][ph]["max_v"] for ph in ("up", "down"))),
            flush=True)
        return tag, m

    done = dict(simcache.pmap(one, J, max(1, min(simcache.MAX_JOBS, n_jobs))))
    loads3 = {k: float(x) for k, x in loads.items()}
    RUNS.write_text(json.dumps({"source": "analysis/32_sequencing/survey.py --runs (powerup.py tree model, simcache)",
                                "t_off_ms": PU.T_OFF_MS, "loads_a": loads3, "cases": done}, indent=1, sort_keys=True) + "\n")
    print("wrote %s: %d cases; %s" % (RUNS.relative_to(ROOT), len(done), simcache.summary()))
    return 0


# ================================================================================================== the anchors (31's models)
P31 = ROOT / "analysis" / "31_power" / "sim"


def _set(text, old, new):
    assert old in text, old
    return text.replace(old, new)


def buck_text(ref, tss):
    text = (P31 / ("sv_buck_%s_step.cir" % ref.lower())).read_text()
    import re
    # the typical case only (31's step circuits run the typical corner, the worst loop corner and one more)
    text = re.sub(r"\.step param case 1 \d+ 1", ".param case=1", text, count=1)
    assert ".param case=1" in text
    # the soft start, and the load step moved after it (31 places it at 5.5 ms, inside the 5.4 ms ramp)
    text = re.sub(r"\.param tss=[0-9.e+-]+ t1=[0-9.e+-]+ t2=[0-9.e+-]+ ",
                  ".param tss=%g t1=%g t2=%g " % (tss, tss + 1.5e-3, tss + 2.5e-3), text)
    text = re.sub(r"\.tran 0 [0-9.e+-]+ ", ".tran 0 %g " % (tss + 2.9e-3), text)
    return text


def u21_text(tau_s):
    """31's U21 with its reference ramped as the tree ramps it now: exponential with the Figure 20 tau (startup.tau_tps)."""
    text = (P31 / "sv_ldo_u21_step.cir").read_text()
    text = _set(text, ".step param case 1 2 1", ".param case=1")
    text = _set(text, "Vref ref 0 1.185", "Bref ref 0 V=1.185*(1-exp(-time/%g))" % tau_s)
    text = _set(text, ".tran 0 600u 0 0.2u", ".tran 0 %g 0 5u" % (tau_s * 8.0))
    text = _set(text, "t1=300u", "t1=%g" % (tau_s * 7.0))
    return text


def anchors() -> int:
    import numpy as np
    import simcache
    out = {"buck": {}, "u21": {}}

    def ramp(t, v, t_end):
        m = t <= t_end
        t, v = t[m], v[m]
        vf = float(v[-1])
        r = rail_metrics(np.append(t, t_end + 2e-3), np.append(v, vf), vf, t_end + 1e-3)
        return {"v_final": vf, "ramp_10_90_ms": r["ramp_10_90_final_ms"], "t10_ms": r["t10_ms"], "t90_ms": r["t90_final_ms"],
                "mono_drop_mv": r["mono_drop_mv"], "overshoot_pct": r["overshoot_pct"]}

    for ref in ("U17", "U18", "U19"):
        for tss in D.LMR_TSS_MS:
            text = buck_text(ref, tss * 1e-3)
            sim = simcache.run(text, None)
            t = np.abs(np.asarray(sim["t"], dtype=float))
            v = np.asarray({k.lower(): x for k, x in sim.items()}["v(out)"], dtype=float)
            out["buck"]["%s_tss%.1f" % (ref, tss)] = dict(ramp(t, v, tss * 1e-3 + 1.3e-3), tss_ms=tss)
            print(ref, tss, out["buck"]["%s_tss%.1f" % (ref, tss)], flush=True)
    import startup as S
    inp = S.load_inputs()
    for k in ("fast", "typ", "slow"):
        tau = inp["tps"]["tau_s"][k]
        sim = simcache.run(u21_text(tau), None)
        t = np.abs(np.asarray(sim["t"], dtype=float))
        v = np.asarray({kk.lower(): x for kk, x in sim.items()}["v(out)"], dtype=float)
        out["u21"][k] = dict(ramp(t, v, tau * 6.5), tau_ms=tau * 1e3)
        print("U21", k, out["u21"][k], flush=True)
    out["source"] = ("analysis/31_power/sim/sv_buck_u1x_step.cir and sv_ldo_u21_step.cir as committed; .step -> case 1 (typical), "
                     "the soft start set (tss), U21's reference ramped exponentially with the Figure 20 tau as the tree ramps it")
    out["files_sha256"] = {f.name: __import__("hashlib").sha256(f.read_bytes()).hexdigest()
                           for f in sorted(P31.glob("sv_buck_u1?_step.cir")) + [P31 / "sv_ldo_u21_step.cir"]}
    ANCH.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print("wrote %s; %s" % (ANCH.relative_to(ROOT), simcache.summary()))
    return 0


# ================================================================================================== the rows (no simulator)
def _worst(cases, fn, pick=max):
    """(value, tag) of the worst over the cases for which fn gives a number."""
    vals = [(fn(m), tag) for tag, m in cases.items()]
    vals = [x for x in vals if x[0] is not None]
    return pick(vals, key=lambda x: x[0]) if vals else (None, None)


def _cols(R, fn, pick=max, wall=None):
    """typ, and the worst in each temperature case (wall: True only the slow-fall cases, False none, None both)."""
    cs = {k: m for k, m in R["cases"].items() if not m.get("u21_body")}      # the U21 reverse-path variant: row u21_body
    sel = lambda tc: {k: m for k, m in cs.items() if m["temp_case"] == tc and (wall is None or m["wall"] == wall)}
    typ = _worst({k: m for k, m in cs.items() if m["temp_case"] == "typ" and (wall is None or m["wall"] == wall)}, fn, pick)
    out = {"typ": typ[0], "typ_case": typ[1]}
    for tc in TEMP_CASES:
        v, tag = _worst(sel(tc), fn, pick)
        out[tc], out[tc + "_case"] = v, tag
    # the row's worst: over the ambient and local-typical cases (inside the parts' ratings); the local-worst case puts the
    # LD39200 dividers above their 155 C rating (startup_inputs part_temps: raw local temperature, clamped at 155 C)
    cand = [(out[tc], out[tc + "_case"], tc) for tc in ("typ", "ambient", "local_typ") if out[tc] is not None]
    if cand:
        v, tag, tc = pick(cand, key=lambda x: x[0])
        out["worst"], out["worst_case"], out["worst_temp"] = v, tag, tc
    # the local-worst case beside it: how far it moves the row beyond the worst inside the ratings (reported, not the worst)
    lw = out.get("local_worst")
    out["local_worst_beyond"] = (None if lw is None or out.get("worst") is None else
                                 (lw - out["worst"]) if pick is max else (out["worst"] - lw))
    return out


def corner_words(tag):
    if not tag:
        return ""
    w = []
    if tag.startswith("typ"):
        w.append("nominal parts, 25 C")
    for tc, words in (("ambient", "0 to 70 C ambient"), ("local_typ", "local temperature typical"),
                      ("local_worst", "local temperature worst")):
        if tag.startswith(tc):
            w.append(words)
    for key, words in (("u17s", "U17 slow"), ("u17f", "U17 fast"), ("u18s", "U18 slow"), ("u18f", "U18 fast"),
                       ("ldos", "regulators slow"), ("ldof", "regulators fast"), ("wall", "adapter switched off at the wall"),
                       ("_ti", "U39 TI model")):
        if key in tag:
            w.append(words)
    return ", ".join(w)


def build() -> dict:
    R = json.loads(RUNS.read_text())
    A = json.loads(ANCH.read_text()) if ANCH.exists() else {}
    F = json.loads((SIM / "facts.json").read_text())
    UN = json.loads((SIM / "uncovered.json").read_text())
    ST = json.loads((SIM / "startup.json").read_text())
    INP = json.loads((SIM / "startup_inputs.json").read_text())
    rows = {}

    def rail_row(rid, rail, key, pick=max, wall=False):
        c = _cols(R, lambda m: m["rails"][rail][key], pick, wall=wall)
        c["corner"] = corner_words(c.get("worst_case"))
        rows[rid] = c
        return c

    # ---- every rail: ramp, monotonic, overshoot, fall --------------------------------------------------------------------------
    for rail in RAIL_NODE:
        k = rail.lower()
        rail_row("ramp_" + k, rail, "ramp_10_90_final_ms", max)
        rows["ramp_" + k]["fast"] = _cols(R, lambda m, r=rail: m["rails"][r]["ramp_10_90_final_ms"], min, wall=False)
        rows["ramp_" + k]["fast"]["corner"] = corner_words(rows["ramp_" + k]["fast"].get("worst_case"))
        rail_row("mono_" + k, rail, "mono_drop_mv", max)
        rail_row("over_" + k, rail, "overshoot_pct", max)
        rail_row("fall_" + k, rail, "fall_10_ms", max, wall=None)
        rail_row("final_" + k, rail, "v_final", min)
    # the FPGA rails as DS181 Table 7 reads them: 1 % to 90 % of nominal
    for rail in ("1V0", "1V8", "3V3D"):
        rail_row("t7_" + rail.lower(), rail, "ramp_01_90_nom_ms", max)
        rows["t7_" + rail.lower()]["fast"] = _cols(R, lambda m, r=rail: m["rails"][r]["ramp_01_90_nom_ms"], min, wall=False)
        rows["t7_" + rail.lower()]["fast"]["corner"] = corner_words(rows["t7_" + rail.lower()]["fast"].get("worst_case"))
    # ---- every interface: the largest difference, up and down, and the time above the offset ------------------------------------
    for pid, (a, b, off, src) in PAIRS.items():
        for ph in ("up", "down"):
            c = _cols(R, lambda m, p=pid, h=ph: m["pairs"][p][h]["max_v"], max, wall=None)
            c["corner"] = corner_words(c.get("worst_case"))
            if off is not None:
                c["over_v"] = None if c.get("worst") is None else c["worst"] - off
                ta = _cols(R, lambda m, p=pid, h=ph: m["pairs"][p][h]["t_above_ms"], max, wall=None)
                c["t_above_ms"] = ta.get("worst")
            c["offset_v"], c["source"] = off, list(src)
            rows["%s_%s" % (pid, ph)] = c
        both = max((rows["%s_%s" % (pid, ph)] for ph in ("up", "down")), key=lambda c: c["worst"])
        rows[pid] = dict(both, phase="up" if both is rows[pid + "_up"] else "down")
    # ---- each rail's start-up overshoot against the headroom to the lowest absolute maximum of the parts on it -------------------
    for rail, (vmax, src) in HEADROOM.items():
        c = rows["over_" + rail.lower()]
        c["lim"] = 100.0 * (vmax / NOMINAL[rail] - 1.0)
        c["abs_max_v"], c["abs_src"] = vmax, src
    # ---- interfaces judged by calculation from the runs ------------------------------------------------------------------------
    # U1 CP into U7 IN+ while 10V is under 5V: the current is the charge pump's, at most ICP = 25.5 / RSET (R1 5.49k), against the
    # 10 mA TLV172 note 2 allows for a transient beyond its input range
    rows["cp_current"] = {"typ": 0.0, "worst": ADF_ICP_K / R1_OHM * 1e3, "corner": "charge pump at its largest current "
                          "(25.5 / RSET), the whole of it into U7's input diode", "over_v": rows["d5v_over_10v"]["worst"] - 0.5}
    # the mixer IF pulled to 5VF through 49.9 ohm and AC-coupled (10 nF) into U45's 1 kohm inputs: the ramp of 5V couples a
    # current C dV/dt into the input, worst at the fastest 5V ramp
    fast5 = rows["ramp_5v"]["fast"]["worst"]
    typ5 = rows["ramp_5v"]["typ"]
    dvdt = lambda ms: 0.8 * NOMINAL["5V"] / (ms * 1e-3)
    rows["if_coupling"] = {"typ": C_IF_F * dvdt(typ5) * 1e3, "worst": C_IF_F * dvdt(fast5) * 1e3,
                           "corner": "the fastest 5V ramp (10 %% to 90 %% in %.1f ms)" % fast5}
    # VBUS into U33 BCBUS7 through R82 / R83 with 12 V (and so 3V3D) off: the divider of the netlist
    rows["usb_bcbus7"] = {"typ": 5.0 * 10e3 / (4.7e3 + 10e3), "worst": 5.25 * 10e3 / (4.7e3 + 10e3),
                          "corner": "VBUS 5.25 V (USB 2.0 maximum), 3V3D at 0"}
    rows["same_rail"] = {"typ": 0.0, "worst": 0.0, "corner": "both ends on one rail: no difference at any time"}
    v10 = _cols(R, lambda m: m["v10_peak_v"], max, wall=None)
    v10["corner"] = corner_words(v10.get("worst_case"))
    rows["v10_peak"] = v10
    # the deep dive of u10_vtune: the steady 10V at its worst set point (ti-tps7a49 p6: overall accuracy +-2.5 % of VOUT; R306,
    # R307 +-1 %, which move VOUT by 2 % x R306 / (R306 + R307)); U7's output can come no higher than its supply, so VTUNE
    # is bounded by the 10V maximum (the TLV172's swing from the rail, p7, only lowers it)
    # (ana-02 audit review fix: one value per quantity. The set point is analysis 31's U21 output at each temperature case,
    # sim/regulators.json: reference +-2.5 %, R306 and R307 +-1 % with 100 ppm/C at the local temperature of the dividers, the
    # feedback-pin current; the ripple on 10V is analysis 35's bound at the tune line, sim/effects.json (the 12 V ripple through
    # U21's rejection and U7, with the local capacitors' bound). Judged at the rated temperature (local typical); the local-worst
    # board is above the dividers' rating and is shown beside it. A test recomputes the set point by hand.)
    u21c = json.loads((ROOT / "analysis" / "31_power" / "sim" / "regulators.json").read_text())["regulators"]["U21"]["headroom"]["cases"]
    tune = json.loads((ROOT / "analysis" / "35_supply_noise" / "sim" / "effects.json").read_text())["effects"]["tune"]["cases"]
    trows = [r for c in tune.values() for r in c["rows"]]
    rip_typ, rip_bound = max(r["v_ripple_v"] for r in trows), max(r["v_local_bound_v"] for r in trows)
    rows["v10_setpoint"] = {
        "typ": u21c["typ"]["vout_v"], "typ_set_v": u21c["typ"]["vout_v"], "ripple_typ_v": rip_typ, "ripple_bound_v": rip_bound,
        "ambient": u21c["ambient"]["vout_v"] + rip_bound, "local_typ": u21c["local_typ"]["vout_v"] + rip_bound,
        "local_worst": u21c["local_worst"]["vout_v"] + rip_bound,
        "set_local_typ_v": u21c["local_typ"]["vout_v"], "set_local_worst_v": u21c["local_worst"]["vout_v"],
        "worst": u21c["local_typ"]["vout_v"] + rip_bound,
        "corner": "reference +2.5 %, R306 +1 %, R307 -1 % at the local typical temperature (analysis 31), plus the ripple bound at the "
                  "tune line (analysis 35); steady state, not a start-up effect"}
    # ---- U21 with a reverse path (seqdata.U21_BODY, assumed) beside the model with none ----------------------------------------
    body = {k: m for k, m in R["cases"].items() if m.get("u21_body")}
    if body:
        pick_i = max(body.items(), key=lambda kv: kv[1]["u21_body_i"]["peak_ma"])
        rows["u21_body"] = {
            "cases": sorted(body), "d10v_over_12v_down_max_v": max(m["pairs"]["d10v_over_12v"]["down"]["max_v"] for m in body.values()),
            "peak_ma": pick_i[1]["u21_body_i"]["peak_ma"], "peak_case": pick_i[0], "corner": corner_words(pick_i[0]),
            # each maximum with its own case (they come from different cases: the peak from the typical case, the charge from the
            # larger-capacitance slow case, the time over 1 mA from the slow wall-switched case)
            "charge_uc": max(m["u21_body_i"]["charge_uc"] for m in body.values()),
            "charge_case": max(body.items(), key=lambda kv: kv[1]["u21_body_i"]["charge_uc"])[0],
            "charge_corner": corner_words(max(body.items(), key=lambda kv: kv[1]["u21_body_i"]["charge_uc"])[0]),
            "t_over_1ma_ms": max(m["u21_body_i"]["t_over_1ma_ms"] for m in body.values()),
            "t_over_case": max(body.items(), key=lambda kv: kv[1]["u21_body_i"]["t_over_1ma_ms"])[0],
            "t_over_corner": corner_words(max(body.items(), key=lambda kv: kv[1]["u21_body_i"]["t_over_1ma_ms"])[0]),
            "fall_10v_ms": max(m["rails"]["10V"]["fall_10_ms"] or 0 for m in body.values()),
            "fall_12v_ms": max(m["rails"]["12V"]["fall_10_ms"] or 0 for m in body.values()),
            "c10v_uf": INP["rails"]["10V"]["uF"]}
    # ---- the FPGA's control pins into U8 (OEA, OEB, SHDNA, SHDNB), driven high through an LVCMOS output (powerup.RO_FPGA_HIGH, 40
    # ohm, assumed) beside the pulled-up case (90 to 330 uA before configuration): the clamp holds the pin at VDD plus a diode drop
    # either way, so the over-voltage differs only by the drop at the current, but the current is the output's, not the pull-up's
    # (powerup.json sweep_ctl_high against main, the cases as built, the four control pins)
    PUJ = json.loads((SIM / "powerup.json").read_text())["sets"]

    def ctl_worst(setname):
        best = None
        for tag, c in PUJ[setname].items():
            if not tag.endswith("_none"):
                continue
            for pin in ("oea", "oeb", "shdna", "shdnb"):
                d = c["down"][pin]
                if best is None or d["over_v"] > best["over_v"]:
                    best = {"over_v": d["over_v"], "i_ma": d["i_adc_ma"], "case": tag, "pin": pin}
        return best
    pu_c, dr_c = ctl_worst("main"), ctl_worst("sweep_ctl_high")
    rows["ctl_driven"] = {"typ": -pu_c["over_v"], "worst": -dr_c["over_v"], "pullup_over_v": pu_c["over_v"], "pullup_i_ma": pu_c["i_ma"],
                          "driven_over_v": dr_c["over_v"], "driven_i_ma": dr_c["i_ma"], "driven_case": dr_c["case"],
                          "ro_ohm": 40.0, "corner": "12 V removal, pin driven high through a 40 ohm output (assumed), " + corner_words(dr_c["case"])}
    # ---- U25 (3V3D) ramp: the non-circular checks ----------------------------------------------------------------------------
    # (1) the digitised Figure 23 itself (not the fit): 10 % to 90 % of its own final value
    pts = [(float(r["t_us"]), float(r["vout_v"])) for r in csv.DictReader((HERE / "ld39200_fig23.csv").open())]
    fig23 = None
    if pts:
        vf = pts[-1][1]
        cr = lambda thr: next(t0 + (t1 - t0) * (thr - v0) / (v1 - v0) for (t0, v0), (t1, v1) in zip(pts, pts[1:]) if v0 < thr <= v1)
        fig23 = {"t10_us": cr(0.1 * vf), "t90_us": cr(0.9 * vf), "v_final": vf}
        fig23["ramp_10_90_us"] = fig23["t90_us"] - fig23["t10_us"]
    # (2) the current U25 must give to follow its reference on the board, against ISC: if far under it, the ramp is set by the
    # reference (Figure 23's) and not by the board's capacitance, so the figure transfers to the board
    # Each run's steepest slope times that run's own 3V3D capacitance (fast corner: min, slow: max, typ: typ; powerup.CAPK), plus
    # the load; and, independent of the tree, Figure 23's own steepest slope (the digitised points) into the largest capacitance.
    c3 = INP["rails"]["3V3D"]["uF"]
    capk = {"fast": "min", "typ": "typ", "slow": "max"}
    i_load = R["loads_a"].get("3V3D", 0.0)
    cu = _cols(R, lambda m: m["slew_3v3d_v_per_ms"] * 1e3 * c3[capk[m["corner"]]] * 1e-6 + i_load, max, wall=False)
    s23 = max((v1 - v0) / (t1 - t0) for (t0, v0), (t1, v1) in zip(pts, pts[1:])) * 1e6        # V/s
    rows["u25_current"] = dict(cu, corner=corner_words(cu.get("worst_case")) + " (its own capacitance and load)",
                               isc_a=D.LD_ISC, c_max_uf=c3["max"], i_load_a=i_load, fig23=fig23,
                               fig23_slope_v_per_ms=s23 * 1e-3, fig23_i_cmax_a=s23 * c3["max"] * 1e-6 + i_load)
    # ---- start-up anchors -------------------------------------------------------------------------------------------------------
    anch = {}
    if A:
        tree = {r: rows["ramp_" + r.lower()] for r in ("1V0", "3V8", "5V6", "10V")}
        b = A["buck"]
        anch["buck"] = {ref: {"model31_ramp_ms": {t: b["%s_tss%.1f" % (ref, t)]["ramp_10_90_ms"] for t in D.LMR_TSS_MS},
                              "model31_mono_mv": max(b["%s_tss%.1f" % (ref, t)]["mono_drop_mv"] or 0 for t in D.LMR_TSS_MS),
                              "model31_over_pct": max(b["%s_tss%.1f" % (ref, t)]["overshoot_pct"] or 0 for t in D.LMR_TSS_MS)}
                        for ref in ("U17", "U18", "U19")}
        for ref, rail in (("U17", "1V0"), ("U18", "3V8"), ("U19", "5V6")):
            anch["buck"][ref]["tree_ramp_ms"] = {"fast": tree[rail]["fast"]["ambient"], "slow": tree[rail]["ambient"],
                                                 "typ": tree[rail]["typ"]}
        anch["buck"]["sheet_fig94_ramp_10_90_ms"] = 0.8 * LMR_FIG94["t_rise_ms"]
        anch["buck"]["sheet_fig94_err_ms"] = 0.8 * LMR_FIG94["err_ms"]
        anch["buck"]["sheet_tss_ms"] = list(D.LMR_TSS_MS)
        # the anchor of the typical: the tree's typical case (tSS 4.0 ms, the value Figure 9-4 is drawn at) against the figure
        anch["buck"]["tree_typ_minus_fig94_ms"] = {ref: anch["buck"][ref]["tree_ramp_ms"]["typ"] - anch["buck"]["sheet_fig94_ramp_10_90_ms"]
                                                   for ref in ("U17", "U18", "U19")}
        anch["buck"]["reproduces_fig94"] = all(abs(x) <= anch["buck"]["sheet_fig94_err_ms"]
                                               for x in anch["buck"]["tree_typ_minus_fig94_ms"].values())
        f20 = INP["tps"]["fig20"]
        anch["u21"] = {"model31_ramp_ms": {k: A["u21"][k]["ramp_10_90_ms"] for k in A["u21"]},
                       "tree_ramp_ms": {"typ": tree["10V"]["typ"], "slow": tree["10V"]["ambient"], "fast": tree["10V"]["fast"]["ambient"]},
                       "sheet_fig20_ramp_10_90_ms": f20["ramp_fig_ms"], "sheet_fig20_t90_ms": f20["t90_fig_ms"],
                       "sheet_fig20_err_ms": TPS_FIG20_ERR_MS, "fit_tau_ms": f20["tau_ms"], "fit_ramp_ms": f20["ramp_model_ms"],
                       "fit_rms_v": f20["rms_v"], "sheet_eq1_tss_ms": D.TPS_TSS_PER_NF_MS * f20["cnr_nf"],
                       "c95_nf": INP["tps"]["css"]["typ_f"] * 1e9, "tree_tau_ms": {k: x * 1e3 for k, x in INP["tps"]["tau_s"].items()}}
        # Figure 20 is drawn with FB on OUT (VOUT 1.2 V), no divider and no feed-forward capacitor: it is compared with the model
        # at those conditions (startup.tps_fig20_text, sim/startup.json#tps_fig20), as the absolute difference of the 10 to 90 %
        # times (two readings of +-0.3 ms). The board's 10V has R306, R307 and C309 (10 nF across R306), which lag it: the tree
        # is compared with analysis 31's U21 model, which has them too (ana-02 audit review fix, 2026-12-13).
        mf = ST.get("tps_fig20", {})
        anch["u21"]["model_fig20_ramp_ms"] = mf.get("ramp_10_90_ms")
        anch["u21"]["model_fig20_minus_sheet_ms"] = (abs(mf["ramp_10_90_ms"] - anch["u21"]["sheet_fig20_ramp_10_90_ms"])
                                                     if mf else None)
        anch["u21"]["tree_minus_model31_ms"] = abs(anch["u21"]["tree_ramp_ms"]["typ"] - anch["u21"]["model31_ramp_ms"]["typ"])
        anch["u21"]["tree_over_sheet"] = anch["u21"]["tree_ramp_ms"]["typ"] / anch["u21"]["sheet_fig20_ramp_10_90_ms"]
        anch["u21"]["model31_minus_sheet_ms"] = abs(anch["u21"]["model31_ramp_ms"]["typ"] - anch["u21"]["sheet_fig20_ramp_10_90_ms"])
        anch["u23_fig24"] = {k: ST.get("fig24", {}).get(k) for k in ("t90_model_ms", "t90_fig_ms", "rms_v")} if "fig24" in ST else {}
    # ---- the existing headline facts, carried with their source ------------------------------------------------------------------
    keep = {}
    for k in ("u51_margin_ambient_mv", "u51_margin_local_typ_mv", "u51_margin_local_worst_mv", "u51_release_max_v",
              "v1v8_final_min_local_worst_v", "ramp_1v8_none_hi_ms", "ramp_1v8_none_over_pct", "ramp_3v3d_none_lo_ms",
              "ramp_3v3d_none_hi_ms", "port_none_analog_up_margin_v", "port_none_analog_down_margin_v"):
        if k in F:
            keep[k] = F[k]
    out = {"source": "analysis/32_sequencing/survey.py (sim/survey_runs.json, sim/survey_anchors.json, sim/facts.json, "
                     "sim/uncovered.json, sim/startup.json)",
           "cases": len(R["cases"]), "rows": rows, "anchors": anch, "facts": keep,
           "uncovered_worst": UN.get("worst", {}).get("none", {}), "corners": corner_table(R, INP, F)}
    return out


def corner_table(R, INP, F) -> list:
    """Every worst-case factor and placeholder of the survey, with its range and source (the corner table of the writeup, and the
    deck's 'Corners: what varies' slide, which figures.py generates from it: one table;
    tests/test_sequencing_survey.py compares it with the factors in code). F: sim/facts.json, for the case counts."""
    n = {k: int(F[k]["value"]) for k in ("n_power_corners", "n_cases_if0", "n_cases_iffs", "n_cases_ti", "n_cases_sup", "n_sup_ends",
                                         "n_cases_main")}
    tc = INP["part_temps"]
    r45 = tc.get("R45", {})
    rows = [
        dict(parameter="LMR51420 soft start tSS (U17, U18, U19)", range="3.2 (fast corners) / 4.0 (typical: the table's typical, "
             "the value Figure 9-4 p20 is drawn at) / 5.4 ms (slow corners); %d power corners" % n["n_power_corners"],
             source="ti-lmr51420-datasheet p5, p20", used_in="buck ramps, the order of 1V0 against the rest", key="tss"),
        dict(parameter="LMR51420 UVLO rising and falling", range="3.89 to 4.5 V rising, 3.35 to 3.58 V falling",
             source="ti-lmr51420-datasheet p5", used_in="start and stop of each buck on 12 V", key="uvlo"),
        dict(parameter="LD39200 VADJ", range="0.5 V +-2 %", source="st-ld39200-datasheet p6", used_in="final value and ramp of 5V, 1V8, 3V3A",
             key="vadj"),
        dict(parameter="LD39200 IADJ", range="0 to 100 nA (typical only; no maximum on the sheet: placeholder)",
             source="st-ld39200-datasheet p6", used_in="final 1V8 against the U51 release", key="iadj"),
        dict(parameter="Divider resistors R43 to R48: tolerance and TCR", range="+-1 %, +-100 ppm/C, every sign combination",
             source="datasheets/files/digikey/0402wgf*.pdf (startup_inputs part records)", used_in="ramp and final value", key="rdiv"),
        dict(parameter="Bypass capacitors C96, C97, C99 (470 nF X5R 0402)",
             range="bounded minimum (tolerance, class, DC-bias bound) to nominal + 10 %",
             source="dk-cl05a474kp5nnnc p2; seqdata.CAP_BIAS_RULE (assumption)", used_in="ramp of 5V, 1V8, 3V3A", key="cbyp"),
        dict(parameter="Rail capacitance of every rail", range="min / typ / max of startup_inputs rails",
             source="the netlist's capacitors with their sheets; bounded DC-bias rule", used_in="ramps, falls, U25 current", key="capk"),
        dict(parameter="Temperature", range="25 C (typical); 0 to 70 C ambient; local typical (R45 %s C); local worst (clamped at 155 C)"
             % (r45.get("local_typ", ["", ""])[1]), source="analysis/31_power/local_temperature.csv", used_in="divider TCR", key="temp"),
        dict(parameter="TPS3808 threshold, hysteresis, delay (U50, U51)", range="VIT +-1.5 %%, VHYS 0 to 2.5 %%, td 12 / 20 / 28 ms; each "
             "end early (12 ms, lowest threshold) or late (28 ms, highest threshold and hysteresis): %d cases, %d combinations"
             % (n["n_cases_sup"], n["n_sup_ends"]), source="ti-tps3808-datasheet p6, p7", used_in="U23 and U25 enables", key="sup"),
        dict(parameter="LD39200 enable threshold", range="0.5 to 1.2 V", source="st-ld39200-datasheet p7", used_in="U22 to U25 start",
             key="von"),
        dict(parameter="LP5907 turn-on (U20, U39)", range="80 / 150 us (the TI model's ttrn)", source="ti-lp5907-datasheet; vendor model",
             used_in="3V0 and 3V0RF ramps", key="ton"),
        dict(parameter="U39 model", range="nosink (its output cannot sink current) / TI (the vendor's model sinks): %d cases each way"
             % n["n_cases_ti"], source="ti-lp5907-3p0-pspice", used_in="3V0 at removal", key="u39"),
        dict(parameter="IF drive (the IF amplifier U45's output into the converter's inputs)", range="off / the peak envelope of a "
             "full-scale IF (%d cases off, %d at full scale)" % (n["n_cases_if0"], n["n_cases_iffs"]),
             source="analysis 34 IF chain at full scale; powerup.py (the envelope, not the 200 kHz sine)",
             used_in="the clamp current and the analog pins at power-up and removal", key="if"),
        dict(parameter="ADC clamp diodes inside the LTC2292 (and the proposed BAT54C clamp)", range="weak / typical / strong diode (assumed "
             "Is and Rs: Note 3 says 'clamped by internal diodes' and gives no current against voltage); the proposed clamp at its "
             "datasheet's two ends; the worst of them decides", source="adi-ltc2293-2292-2291-datasheet p5 Note 3 (assumed); "
             "nexperia-bat54-datasheet p2, p3; powerup.py A1", used_in="the size of the over-voltage and clamp current at the ADC's pins "
             "(the sign of the over-voltage holds for all three)", key="clamp"),
        dict(parameter="TPS7A4901 soft start", range="exponential reference, tau = %.3f ms/nF x C95 (min / typ / max "
             "capacitance), fitted to Figure 20 (rms %.0f mV of 1.2 V); typical only, the sheet gives no spread"
             % (INP["tps"]["fig20"]["tau_per_nf_ms"], INP["tps"]["fig20"]["rms_v"] * 1e3),
             source="ti-tps7a49-datasheet p10 (Figure 20), p12 (equation 1 gives the end, 1.4 ms/nF)", used_in="10V ramp", key="tssk"),
        dict(parameter="TPS7A4901 reverse path OUT to IN", range="none (the sheet draws only a 'Pass Device', p12) / a body diode "
             "(Is 10 pA, Rs 0.3 ohm, assumed: seqdata.U21_BODY)", source="ti-tps7a49-datasheet p5 (OUT to IN +0.3 V absolute "
             "maximum), p12", used_in="10V against 12V at removal (rows u21_reverse, u21_body)", key="u21_body"),
        dict(parameter="ADF4158 MUXOUT at power-on (before programming)", range="low (DGND or three-state) / high (DVDD) "
             "(placeholder: no register default on the sheet; the row is judged high)", source="adi-adf4158-datasheet p12 "
             "(MUXOUT set by bits M4 to M1 of R0), p25 (initialization after power-up)", used_in="MUXOUT into FPGA K3 "
             "before VCCO (row i_adf_muxout)", key="muxout"),
        dict(parameter="U25 start-up (fixed LD39200)", range="Figure 23 only (one typical curve): start-up %.2f ms to 90 %% at every "
             "corner, no spread published (placeholder)" % F["ld_t90_tree_ms"]["value"],
             source="st-ld39200-datasheet p13", used_in="3V3D ramp", key="ld_t90"),
        dict(parameter="12 V rise at plug-in and removal", range="one 12 V level, rising in 1 ms (placeholder, not on file) and removed "
             "at once at %g ms" % F["asm_t_off_ms"]["value"], source="seqdata.TR12_MS (assumption)", used_in="start of every buck; every case (%d cases "
             "as built)" % n["n_cases_main"], key="tr12"),
        dict(parameter="Corner set of the cases as built", range="%d cases: %d power corners x IF off / full scale x U39 two ways, and "
             "%d supervisor-end cases" % (n["n_cases_main"], n["n_power_corners"], n["n_cases_sup"]),
             source="powerup.py (jobs_of, corners, sup_kw); sim/powerup.json", used_in="every verdict of the folder", key="cases"),
        dict(parameter="Adapter capacitance at a wall switch-off", range="0 (unplugged) or 1000 uF (placeholder)",
             source="seqdata.ADAPTER_C_UF (assumption)", used_in="slow 12 V fall", key="adapter"),
        dict(parameter="Loads of each rail", range="typical currents of analysis/31_power; the FPGA's power-on currents (DS181 Table 6) in "
             "two extra cases", source="analysis/31_power/sim/currents.json; amd-ds181-artix7-datasheet", used_in="ramps and falls",
             key="loads"),
        dict(parameter="FPGA pin driver at removal", range="the pin's pull-up (90 to 330 uA) or a driven output: the ADF4158, PA and "
             "MUXOUT rows take the pin high (the worse state, a driven output); the ADC's control pins are judged pulled up to VCCO and "
             "driven high (row i_adc_control)", source="amd-ds181 p3 IRPU",
             used_in="the level the ADF4158, LTC2292, mixer and PA pins see", key="drv"),
    ]
    return rows


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    jobs_n = int(argv[argv.index("--jobs") + 1]) if "--jobs" in argv else 3
    if "--runs" in argv:
        return runs(jobs_n)
    if "--anchors" in argv:
        return anchors()
    out = build()
    OUT.write_text(json.dumps(out, indent=1, sort_keys=True, default=float) + "\n")
    print("wrote %s: %d rows from %d cases" % (OUT.relative_to(ROOT), len(out["rows"]), out["cases"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
