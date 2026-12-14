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
    out["t_peak_ms"] = float(tu[int(np.argmax(yu))] * 1e3) if len(yu) else None
    # the tail (A2 of the 2026-12-13 audit): v_final is read 1 ms before the removal; a rail still rising there has not
    # settled and v_final is a truncated transient. The slope over the last millisecond, and the value the rail is heading to
    # by Aitken's extrapolation over the three levels 51, 26 and 1 ms before the removal (exact for one exponential; the value
    # at the removal when the tail is not one exponential)
    ya, yb, yc = (float(np.interp(t_off - d, t, y)) for d in (51e-3, 26e-3, 1e-3))
    out["slope_end_mv_per_ms"] = float((yc - float(np.interp(t_off - 2e-3, t, y))) * 1e3)
    d1, d2 = yb - ya, yc - yb
    r = d2 / d1 if abs(d1) > 1e-9 else 0.0
    out["v_asymptote"] = float(yc + d2 * r / (1.0 - r)) if 0.0 < r < 1.0 else yc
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
    rails = {r: rail_metrics(t, w[n], NOMINAL_SET[r], t_off) for r, n in RAIL_NODE.items()}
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


FIX_WORDS = {"none": "", "chosen": "with the chosen fixes", "all": "with all three fixes"}      # as built: no words


def corner_words(tag):
    """The words of a case tag (survey, powerup.json and port.json tags), every token of it (2026-12-13 audit A4: the
    corner text of each row comes from this, never typed). The words are the corner table's: "0 to 70 C" the ambient case,
    "local typical" / "local worst" the local-temperature cases (key temp), "wall switch-off" the adapter's capacitance left
    on 12 V at a wall switch-off (key adapter), "regulators slow / fast" the LDO flag of the power corner (key tss and capk)."""
    if not tag:
        return ""
    w = []
    if tag.startswith("typ"):
        w.append("nominal parts, 25 C")
    for tc, words in (("ambient", "0 to 70 C"), ("local_typ", "local typical"), ("local_worst", "local worst")):
        if tag.startswith(tc):
            w.append(words)
    for key, words in (("supEL_", "U50 early, U51 late"), ("supLE_", "U50 late, U51 early"), ("supE_", "both supervisors early"),
                       ("supL_", "both supervisors late")):
        if tag.startswith(key):
            w.append(words)
            break
    tokens = tag.split("_")
    for key, words in (("u17s", "U17 slow"), ("u17f", "U17 fast"), ("u18s", "U18 slow"), ("u18f", "U18 fast"),
                       ("ldos", "regulators slow"), ("ldof", "regulators fast"), ("wall", "wall switch-off"),
                       ("iffs", "IF at full scale"), ("ti", "U39 TI model")):
        if key in tokens:
            w.append(words)
    if len(tokens) > 4 and FIX_WORDS.get(tokens[-1]):
        w.append(FIX_WORDS[tokens[-1]])
    return ", ".join(w)


PHASE_WORDS = {"up": "power-up", "down": "12 V removal"}
# the state of the driver each interface row is judged in (the worse state: see the corner table, key drv and muxout)
PAIR_ASSUME = {"d3v3d_over_3v3a": ", the FPGA's and U6's pins high (pull-ups or driven)",
               "d3v3a_over_3v3d": ", MUXOUT at DVDD (its state before programming is not on the sheet)",
               "d3v3d_over_5v": ", PA_EN high"}
SIGN_LABEL = ("tolerance", "TCR", "tolerance", "TCR", "VADJ", "IADJ")


def sign_words(signs, top, bot):
    """The corner of an adjustable LD39200 (startup.adj_cases signs: R1 tol, R1 TCR, R2 tol, R2 TCR, VADJ, IADJ) in words."""
    pm = lambda x: "+" if x > 0 else "-"
    return ("%s %s1 %% TCR %s, %s %s1 %% TCR %s, VADJ %s2 %%, IADJ %s"
            % (top, pm(signs[0]), pm(signs[1]), bot, pm(signs[2]), pm(signs[3]), pm(signs[4]),
               "raising" if signs[5] > 0 else "lowering"))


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
        c = rail_row("t7_" + rail.lower(), rail, "ramp_01_90_nom_ms", max)
        f = rows["t7_" + rail.lower()]["fast"] = _cols(R, lambda m, r=rail: m["rails"][r]["ramp_01_90_nom_ms"], min, wall=False)
        f["corner"] = corner_words(f.get("worst_case"))
        for x in (c, f):          # the local-worst board beside the row, when it is further out (above the dividers' rating)
            if (x.get("local_worst_beyond") or 0) > 1e-3:
                x["corner"] += " (%.1f ms on the local-worst board, above the dividers' rating)" % x["local_worst"]
    # ---- every interface: the largest difference, up and down, and the time above the offset ------------------------------------
    for pid, (a, b, off, src) in PAIRS.items():
        for ph in ("up", "down"):
            c = _cols(R, lambda m, p=pid, h=ph: m["pairs"][p][h]["max_v"], max, wall=None)
            c["corner"] = PHASE_WORDS[ph] + ", " + corner_words(c.get("worst_case")) + PAIR_ASSUME.get(pid, "")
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
        if c.get("worst") is not None and c["worst"] < 0.005:     # no case overshoots: the worst case is not a corner
            c["corner"] = "every case (the largest overshoot is %.3f %%)" % c["worst"]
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
                          "ro_ohm": 40.0, "corner": "12 V removal, pin driven high through a 40 ohm output (assumed), " + corner_words(dr_c["case"]),
                          # the cases of the two numbers, for their traces (powerup.json sets and pins)
                          "worst_case": dr_c["case"], "worst_set": "sweep_ctl_high", "worst_pin": dr_c["pin"],
                          "typ_case": pu_c["case"], "typ_set": "main", "typ_pin": pu_c["pin"]}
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
    more_rows(rows, R, F, INP)
    # ---- start-up anchors -------------------------------------------------------------------------------------------------------
    anch = {}
    if A:
        tree = {r: rows["ramp_" + r.lower()] for r in ("1V0", "3V8", "5V6", "10V")}
        b = A["buck"]
        anch["buck"] = {ref: {"model31_ramp_ms": {t: b["%s_tss%.1f" % (ref, t)]["ramp_10_90_ms"] for t in D.LMR_TSS_MS},
                              "model31_mono_mv": max(b["%s_tss%.1f" % (ref, t)]["mono_drop_mv"] or 0 for t in D.LMR_TSS_MS),
                              "model31_over_pct": max(b["%s_tss%.1f" % (ref, t)]["overshoot_pct"] or 0 for t in D.LMR_TSS_MS)}
                        for ref in ("U17", "U18", "U19")}
        for ref in ("U17", "U18", "U19"):
            t_over = max(D.LMR_TSS_MS, key=lambda t: b["%s_tss%.1f" % (ref, t)]["overshoot_pct"] or 0)
            anch["buck"][ref]["over_corner"] = ("tSS %.1f ms, the largest overshoot of analysis 31's averaged buck over tSS %s ms"
                                               % (t_over, ", ".join("%.1f" % t for t in D.LMR_TSS_MS)))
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
           "uncovered_worst": UN.get("worst", {}).get("none", {}), "corners": corner_table(R, INP, F),
           "orders": orders(rows, R, F)}
    return out


# ---- model constants the U51 cross-check below explains (startup.LD39ADJ): the enable switch (Ron 1 ohm) into its 1 kohm load
# scales the reference by 1000 / 1001, and the error amplifier (gm 1000 A/V) holds ADJ low by the output current over gm
LD39ADJ_EN_SCALE = 1000.0 / 1001.0
LD39ADJ_GM = 1000.0


def _scan(sets: dict, fn, pick=max, sel=lambda t: True):
    """(value, tag) of the worst of fn over the cases of a stored set (powerup.json, port.json) that sel accepts."""
    vals = [(fn(s), t) for t, s in sets.items() if sel(t) and fn(s) is not None]
    return pick(vals, key=lambda x: x[0]) if vals else (None, None)


def more_rows(rows: dict, R: dict, F: dict, INP: dict) -> None:
    """The rows whose number is a hand calculation or a result of powerup.py / port.py, each with its case and its corner in
    words from the data (2026-12-13 audit: A2 U51, A3 U50, A4 the corner of every row, A5 USB back-power)."""
    TM = json.loads((SIM / "timing.json").read_text())
    # ---- U51: the lowest final 1V8 by hand (startup.adj_corners vf_min over every sign, timing.u51_margin) is the number of
    # record; the tree's 1V8 at the removal is still rising (U23 starts after U50's delay, tau = R45 C97 is 25 ms, the run is
    # removed at 150 ms), so its value there is a truncated transient. Its extrapolated asymptote differs from the hand value
    # only by the model's reference scale and loop error, worked here.
    m51, u23 = TM["u51_margin"], INP["ldo_adj"]["U23"]
    c51 = m51["cases"]
    hand = c51["local_typ"]["vf_min_v"]
    wc = rows["final_1v8"]["worst_case"]
    t18 = R["cases"][wc]["rails"]["1V8"]
    cc = u23["by_case"]["local_typ"]["vf_min"]
    ref_part = cc["vref"] * (1 + cc["r1"] / cc["r2"])
    off_ref = ref_part * (1 - LD39ADJ_EN_SCALE)
    off_gm = R["loads_a"]["1V8"] / LD39ADJ_GM * (1 + cc["r1"] / cc["r2"])
    rows["u51_release"] = {
        "typ": F["v1v8_final_typ_v"]["value"], "typ_case": "nominal parts, 25 C, IADJ 0",
        "ambient": c51["ambient"]["vf_min_v"], "local_typ": hand, "local_worst": c51["local_worst"]["vf_min_v"],
        "worst": hand, "worst_temp": "local_typ", "lim": m51["release_max_v"],
        "margin_mv": c51["local_typ"]["margin_mv"], "margin_no_iadj_mv": c51["local_typ"]["margin_no_iadj_mv"],
        "corner": (sign_words(c51["local_typ"]["signs"], "R45", "R46") + ", dividers hot at the local typical temperature "
                   "(local worst, above rating: %+.1f mV)" % c51["local_worst"]["margin_mv"]),
        "tree": {"case": wc, "corner": corner_words(wc), "v_at_removal": t18["v_final"],
                 "slope_end_mv_per_ms": t18["slope_end_mv_per_ms"], "v_asymptote": t18["v_asymptote"],
                 "removal_minus_hand_mv": (t18["v_final"] - hand) * 1e3,
                 "asymptote_minus_hand_mv": (t18["v_asymptote"] - hand) * 1e3,
                 "model_ref_scale_mv": -off_ref * 1e3, "model_loop_mv": -off_gm * 1e3,
                 "note": "the tree's 1V8 is still rising at the removal (truncated: not a steady state); its asymptote "
                         "(Aitken over the last 50 ms) is the hand value less the model's reference scale (enable switch "
                         "1 ohm into 1 kohm) and loop error (load over gm): the hand value is the number of record"}}
    rows["final_1v8"]["truncated"] = bool(abs(t18["slope_end_mv_per_ms"]) > 0.05)
    rows["final_1v8"]["note"] = ("at the removal, not settled (row u51_release: the hand value is the number of record; "
                                 "rows.u51_release.tree explains the difference)")
    # ---- U50: the lowest 1V0 is analysis 31's U17 set point at its lowest (VFB -1.5 %, R32 and R33 at their tolerance and TCR
    # at each temperature case; sim/bucks.json), against the highest release level (timing.u50_release). The tree's U17 holds
    # its nominal set point at every corner (less its 50 mohm source drop): the set point is varied here, not in the runs.
    B = json.loads((ROOT / "analysis" / "31_power" / "sim" / "bucks.json").read_text())
    b10 = B["rails"]["1V0"]["by_case"]
    vfb = B["lmr"]["vfb"]
    rows["u50_release"] = {
        "typ": b10["typ"]["vout_v"], "typ_case": "nominal parts, 25 C",
        "ambient": b10["ambient"]["vout_min_v"], "local_typ": b10["local_typ"]["vout_min_v"],
        "local_worst": b10["local_worst"]["vout_min_v"], "worst": b10["local_typ"]["vout_min_v"], "worst_temp": "local_typ",
        "lim": TM["u50_release"]["release_max_v"], "tree_final_v": rows["final_1v0"]["worst"],
        "corner": ("U17's lowest set point: VFB %.3f V, R32 and R33 at tolerance and TCR, local typical temperature "
                   "(analysis 31; local worst, above rating: %.4f V)" % (vfb["min"], b10["local_worst"]["vout_min_v"])),
        "source": "analysis/31_power/sim/bucks.json rails.1V0.by_case vout_min_v; sim/timing.json u50_release"}
    # ---- USB plugged with 12 V off: the most current VBUS can push through R82 into 3V3D (uncovered.hand usb)
    rows["usb_backpower"] = {
        "worst": F["usb_i_ma"]["value"], "vth_lo_v": F["usb_vth_lo_v"]["value"], "vth_hi_v": F["usb_vth_hi_v"]["value"],
        "corner": "VBUS 5.25 V (USB 2.0 maximum), 12 V off and 3V3D at 0 V: all of R82's current into 3V3D (BCBUS7 has no "
                  "clamp stated on the FT2232H sheet)", "source": "sim/facts.json usb_* (uncovered.hand usb)"}
    # ---- the results of powerup.py (every case of 'main') and port.py (variant none), with the case of each
    PU = json.loads((SIM / "powerup.json").read_text())["sets"]["main"]
    for reg in ("U22", "U23", "U24"):
        best = None
        for ph in ("up", "down"):
            v, tag = _scan(PU, lambda s, p=ph: s["adj"][reg][p]["min_v"], min)
            if best is None or v < best[0]:
                best = (v, tag, ph)
        rows["adj_" + reg.lower()] = {"worst": best[0], "worst_case": best[1], "phase": best[2],
                                      "corner": PHASE_WORDS[best[2]] + ", " + corner_words(best[1])}
    v, tag = _scan(PU, lambda s: s["vcco_minus_vccaux_max_v"], max, lambda t: t.endswith("_none"))
    rows["vcco_vccaux"] = {"worst": v, "worst_case": tag, "corner": corner_words(tag)}
    PT = json.loads((SIM / "port.json").read_text())["sets"]["none"]
    import port as PRT
    main_none = PRT.main_cases({"none": PT}, "none")
    for grp, ph in (("analog", "up"), ("clock", "down"), ("control", "down")):
        best = None
        for t, s_ in main_none.items():
            for n in PRT.PIN_GROUPS[grp]:
                if best is None or s_[ph][n]["over_v"] > best[0]:
                    best = (s_[ph][n]["over_v"], t, n)
        rows["port_%s_%s" % (grp, ph)] = {"worst": -best[0], "over_v": best[0], "worst_case": best[1], "pin": best[2],
                                          "corner": "%s, %s, pin %s" % (PHASE_WORDS[ph], corner_words(best[1]), best[2].upper())}
    # the flash: 3V3D's slowest ramp of the corner set (powerup.py, as built) plus the flash's tVSL
    import verdicts as V
    v, tag = _scan(PU, lambda s: V.case_row(s)["ramp_ms"]["3V3D"], max, lambda t: t.endswith("_none"))
    rows["flash"] = {"worst": F["flash_ready_ms"]["value"], "ramp_3v3d_ms": v, "worst_case": tag,
                     "corner": "3V3D's slowest ramp (%s) plus the flash's tVSL (20 us, p62)" % corner_words(tag)}


# ---- the order each part asks for between its rails (2026-12-13 audit A1: the 2-RX table that replaces the 1-RX sequence.csv
# of sequence.py, which stays in this folder only as the record of analysis/15_rx1_powerup)
FPGA_ORDER = [  # (id, direction, earlier rail, later rail): DS181 p.8 recommends VCCINT, VCCBRAM, VCCAUX, VCCO and the reverse
    ("on_1v0_1v8", "on", "1V0", "1V8"), ("on_1v8_3v3d", "on", "1V8", "3V3D"), ("on_1v0_3v3d", "on", "1V0", "3V3D"),
    ("off_3v3d_1v8", "off", "3V3D", "1V8"), ("off_1v8_1v0", "off", "1V8", "1V0"), ("off_3v3d_1v0", "off", "3V3D", "1V0")]
ENFORCED = {
    "on_1v0_1v8": "U50 (TPS3808G09 on 1V0) holds U23's EN low through its RESET until 1V0 is up and its delay has run (design)",
    "on_1v8_3v3d": "U23's PG and U51 (TPS3808G18 on 1V8) hold U25's EN low until 1V8 is up and U51's delay has run (design)",
    "on_1v0_3v3d": "U50, U23 and U51 in series (design)",
    "off_3v3d_1v8": "nothing: after 12 V is removed each rail falls with its own load and capacitance (timing)",
    "off_1v8_1v0": "nothing (timing)", "off_3v3d_1v0": "nothing (timing)"}


def orders(rows: dict, R: dict, F: dict) -> list:
    """One record per ordering rule of the FPGA (DS181 p.8), the LTC2292 (p.2, inputs and OVDD against VDD) and the ADF4158
    (p.7), with its margin over the survey cases and its verdict. FPGA rows: the later rail's 90 % time (of nominal) minus the
    earlier's at power-up, the earlier-off rail's fall to 10 % minus the later-off rail's at removal (positive: in order).
    The pin rules are the survey rows' own numbers (the `row` each one is judged on), so the two cannot disagree."""
    out = []
    for oid, d, a, b in FPGA_ORDER:
        if d == "on":
            fn = lambda m, a=a, b=b: (None if m["rails"][a]["t90_nom_ms"] is None or m["rails"][b]["t90_nom_ms"] is None
                                      else m["rails"][b]["t90_nom_ms"] - m["rails"][a]["t90_nom_ms"])
            req = "%s up before %s (90 %% of nominal)" % (a, b)
        else:   # a should fall first, b later: b's fall to 10 % minus a's
            fn = lambda m, a=a, b=b: (None if m["rails"][a]["fall_10_ms"] is None or m["rails"][b]["fall_10_ms"] is None
                                      else m["rails"][b]["fall_10_ms"] - m["rails"][a]["fall_10_ms"])
            req = "%s down before %s at 12 V removal (fall to 10 %%)" % (a, b)
        c = _cols(R, fn, min, wall=None if d == "off" else False)
        cs = [m for m in R["cases"].values() if not m.get("u21_body") and m["temp_case"] != "local_worst"
              and (d == "off" or not m["wall"])]
        vals = [fn(m) for m in cs if fn(m) is not None]
        bad = sum(1 for x in vals if x < 0)
        out.append({"id": oid, "direction": d, "requirement": req, "source": "amd-ds181-artix7-datasheet p.8 (a recommendation)",
                    "enforced_by": ENFORCED[oid], "unit": "ms", "margin_worst": c["worst"], "margin_typ": c["typ"],
                    "worst_case": c["worst_case"], "corner": corner_words(c["worst_case"]), "row": None,
                    "n_cases": len(vals), "n_wrong": bad,
                    "verdict": "in order in every case" if bad == 0 else "wrong order in %d of %d cases" % (bad, len(vals))})
    pins = [  # (id, requirement, source, row of coverage.yaml, worst margin, typical margin, unit, corner)
        ("ltc_ovdd", "LTC2292 OVDD (3V3D) at most VDD (3V0) + 0.3 V", "adi-ltc2293-2292-2291-datasheet p.2 (table at OVDD = VDD)",
         "u8_ovdd", 0.3 - rows["d3v3d_over_3v0"]["worst"], 0.3 - rows["d3v3d_over_3v0"]["typ"], rows["d3v3d_over_3v0"]["corner"]),
        ("ltc_analog", "LTC2292 analog inputs at most VDD + 0.3 V", "adi-ltc2293-2292-2291-datasheet p.2", "i_adc_analog",
         rows["port_analog_up"]["worst"], None, rows["port_analog_up"]["corner"]),
        ("ltc_clock", "LTC2292 CLK and MUX at most VDD + 0.3 V", "adi-ltc2293-2292-2291-datasheet p.2", "i_adc_clock",
         rows["port_clock_down"]["worst"], None, rows["port_clock_down"]["corner"]),
        ("ltc_control", "LTC2292 OE and SHDN at most VDD + 0.3 V", "adi-ltc2293-2292-2291-datasheet p.2", "i_adc_control",
         rows["ctl_driven"]["worst"], rows["ctl_driven"]["typ"], rows["ctl_driven"]["corner"]),
        ("adf_vp", "ADF4158 VP (5V) not below AVDD (3V3A) - 0.3 V", "adi-adf4158-datasheet p.7", "u1_vp",
         0.3 - rows["d3v3a_over_5v"]["worst"], 0.3 - rows["d3v3a_over_5v"]["typ"], rows["d3v3a_over_5v"]["corner"]),
        ("adf_io", "ADF4158 digital inputs at most its supply (3V3A) + 0.3 V", "adi-adf4158-datasheet p.7", "i_fpga_adf",
         0.3 - rows["d3v3d_over_3v3a_down"]["worst"], 0.3 - rows["d3v3d_over_3v3a_down"]["typ"],
         rows["d3v3d_over_3v3a_down"]["corner"]),
        ("fpga_vcco_vccaux", "Artix-7 VCCO - VCCAUX at most 2.625 V", "amd-ds181-artix7-datasheet p.8 (a lifetime requirement)",
         "u30_vcco_vccaux", 2.625 - rows["vcco_vccaux"]["worst"], None, rows["vcco_vccaux"]["corner"]),
    ]
    for oid, req, src, row, mw, mt, corner in pins:
        out.append({"id": oid, "direction": "pins", "requirement": req, "source": src, "enforced_by": "see row " + row,
                    "unit": "V", "margin_worst": mw, "margin_typ": mt, "worst_case": None, "corner": corner, "row": row,
                    "verdict": "inside" if mw >= 0 else "over by %.2f V" % -mw})
    return out


# ================================================================================================== the rows' traces (A7)
TRACES = SIM / "survey_traces.json"
TRACE_N = 600                 # samples per window at most: the simulator's own points when fewer, else a uniform grid


def _trace_keys() -> dict:
    """{survey key (or key.fast): [coverage row ids]} for every row whose typical or worst is a waveform result of the survey
    runs, of powerup.py or of port.py (sim/survey.json#rows.*)."""
    import re
    import yaml
    cov = yaml.safe_load((HERE / "coverage.yaml").read_text())
    out = {}
    for r in cov["rows"]:
        for col in ("typ", "worst"):
            ref = ((r.get("result") or {}).get(col) or {}).get("data", "")
            m = re.match(r"sim/survey\.json#rows\.([a-z0-9_]+?)(\.fast)?\.(typ|worst)$", ref)
            if m and (m.group(1) in WAVE_KEYS or any(m.group(1).startswith(p) for p in RAIL_PREFIX) or _pair_of(m.group(1))):
                out.setdefault(m.group(1) + (m.group(2) or ""), set()).add(r["id"])
        # a row whose number is a fact of powerup.py or port.py names its survey row by its corner (rows.adj_u22.corner)
        cref = (r.get("result") or {}).get("corner")
        m = re.match(r"sim/survey\.json#rows\.([a-z0-9_]+)\.corner$", cref.get("data", "")) if isinstance(cref, dict) else None
        if m and m.group(1) in WAVE_KEYS:
            out.setdefault(m.group(1), set()).add(r["id"])
    return {k: sorted(v) for k, v in out.items()}


RAIL_PREFIX = ("t7_", "ramp_", "over_", "mono_", "fall_", "final_")
WAVE_KEYS = {"v10_peak", "u25_current", "adj_u22", "adj_u23", "adj_u24", "vcco_vccaux", "port_analog_up", "port_clock_down",
             "port_control_down", "ctl_driven"}


def _pair_of(key):
    for ph in ("_up", "_down", ""):
        if key.endswith(ph) and key[: len(key) - len(ph)] in PAIRS:
            return key[: len(key) - len(ph)], (ph[1:] or None)
    return None


def _window(t, y, lo, hi, extra=(), n=TRACE_N):
    """The samples of a window: the simulator's own points when there are at most n, else a uniform grid of n; with the
    instants of the measured values (crossings, peak) added, so the chart passes through each measured point."""
    import numpy as np
    m = (t >= lo) & (t <= hi)
    raw = m.sum() <= n
    g = t[m] if raw else np.linspace(lo, hi, n)
    g = np.unique(np.concatenate([g, [x for x in extra if x is not None and lo <= x <= hi]]))
    how = ("simulator points" if raw else "uniform grid of %d points" % n) + ", plus the instants of the measured values"
    return g, {k: np.interp(g, t, v) for k, v in y.items()}, how


def traces() -> int:
    """sim/survey_traces.json: for every survey key a coverage row reads, the waveform of its worst case and of its typical
    case, in a window around the feature judged, with the values measured on the full simulator output beside the samples
    (and checked against the stored result). Cache hits only: a miss stops (it would launch LTspice)."""
    import numpy as np
    import powerup as PU
    import simcache
    SV = json.loads(OUT.read_text())
    rows = SV["rows"]
    Rr = json.loads(RUNS.read_text())
    nl, inp, vcm_c, v = PU.build_inputs()
    loads, ia, fit = PU.load_table(nl), PU.avdd_ma(), PU.P.fit_ld39200()
    jobs_s = {j[0]: j for j in jobs(PU, inp)}
    jobs_m = {(st, tag): p for st, tag, p, _ in PU.jobs_of()}

    def sim_of(tag, st="main"):
        if tag in jobs_s:
            _, tc, p, x = jobs_s[tag]
        else:
            p, x = jobs_m[(st, tag)], inp
        text, pins, _ = PU.netlist(p, loads, fit, x, ia, v, vcm_c)
        if simcache.cached(text, ton_us=p["ton"]) is None:
            raise SystemExit("cache miss for %s: run `./run --sim-batch python3 -u analysis/32_sequencing/survey.py --runs` "
                             "(or powerup.py) first; this step never launches LTspice" % tag)
        s = simcache.run(text, None, ton_us=p["ton"], timeout=p["timeout_s"])
        low = {k.lower(): np.asarray(z, dtype=float) for k, z in s.items() if k not in ("log_warn", "meas")}
        return np.abs(low["t"]), low, pins, p["t_off"] * 1e-3

    out = {"source": "analysis/32_sequencing/survey.py --traces (the survey runs and powerup.py's, through simcache.py)",
           "n_max": TRACE_N, "rows": {}, "traces": {}}
    keys = _trace_keys()
    for key, row_ids in sorted(keys.items()):
        base, sub = (key[:-5], "fast") if key.endswith(".fast") else (key, None)
        row = rows[base][sub] if sub else rows[base]
        rec = {"survey_key": base, "column": (sub + "." if sub else "") + "worst", "coverage_rows": row_ids, "cases": {}}
        for role in ("worst", "typ"):
            tag = row.get(role + "_case") or (row.get("worst_case") if role == "worst" else None)
            if not tag or tag.startswith("nominal"):
                continue
            t, low, pins, t_off = sim_of(tag, row.get(role + "_set", "main"))
            names = {n: low["v(%s)" % n] for n in set(RAIL_NODE.values()) - {"v5f"} | {"vcma", "vcmb"} if "v(%s)" % n in low}
            names["v5f"] = np.clip(low["v(v5v)"], 0.0, 5.0)
            names["vcm"] = np.maximum(names["vcma"], names["vcmb"])
            meas, nodes, (lo, hi) = _feature(base, t, names, low, pins, t_off, row, tag, Rr, role)
            inst = [meas.get(k) for k in ("t01_ms", "t10_ms", "t90_final_ms", "t90_nom_ms", "t_peak_ms", "t_ms")]
            tt, yy, how = _window(t, {n: (names[n] if n in names else low["v(%s)" % n]) for n in nodes}, lo, hi,
                                  [None if x is None else x * 1e-3 for x in inst])
            dt = np.diff(t[(t >= lo) & (t <= hi)]) * 1e6
            rec["cases"][role] = {"case": tag, "corner": corner_words(tag), "nodes": nodes, "sampling": how,
                                  "sim_dt_us": [float(dt.min()) if len(dt) else None, float(dt.max()) if len(dt) else None],
                                  "window_ms": [lo * 1e3, hi * 1e3], "t_ms": (tt * 1e3).round(5).tolist(),
                                  **{n: yy[n].round(5).tolist() for n in nodes}, "measured": meas}
        tkey = key.replace(".", "_")      # no dot in a key: the cards address it by a dotted path
        out["traces"][tkey] = rec
        for rid in row_ids:
            out["rows"][rid] = tkey
        print("%-26s %-48s %s" % (key, rec["cases"].get("worst", {}).get("case"), ", ".join(row_ids)), flush=True)
    TRACES.write_text(json.dumps(out, separators=(",", ":"), sort_keys=True) + "\n")
    print("wrote %s: %d keys; %s" % (TRACES.relative_to(ROOT), len(out["traces"]), simcache.summary()))
    return 0


def _feature(key, t, w, low, pins, t_off, row, tag, Rr, role="worst"):
    """(measured values, nodes, window in s) of the feature a survey key judges, measured on the full simulator output with
    the survey's own functions; the value the row stores for this case is checked against it."""
    import numpy as np
    pair = _pair_of(key)
    if pair:
        pid, ph = pair
        a, b, off, _ = PAIRS[pid]
        pm = pair_metrics(t, w[a], w[b], off, t_off)
        if ph is None:
            ph = row.get("phase", "up")
        x = dict(pm[ph], offset_v=off, phase=ph, excess_v=None if off is None else pm[ph]["max_v"] - off)
        if tag in Rr["cases"]:
            assert abs(Rr["cases"][tag]["pairs"][pid][ph]["max_v"] - x["max_v"]) < 1e-9, (key, tag)
        tm = x["t_ms"] * 1e-3
        lo, hi = (0.0, t_off) if ph == "up" else (t_off, t[-1])
        return x, [a, b], (max(lo, tm - 5e-3), min(hi, tm + 5e-3))
    if key.startswith(RAIL_PREFIX) or key in ("v10_peak", "u25_current"):
        rail = {"v10_peak": "10V", "u25_current": "3V3D"}.get(key) or {r.lower(): r for r in RAIL_NODE}[key.split("_", 1)[1]]
        x = rail_metrics(t, w[RAIL_NODE[rail]], NOMINAL_SET[rail], t_off)
        if tag in Rr["cases"]:
            st = Rr["cases"][tag]["rails"][rail]
            for k in ("t90_nom_ms", "t90_final_ms", "peak_v", "v_final", "fall_10_ms"):
                assert st[k] == x[k] or abs(st[k] - x[k]) < 1e-9, (key, tag, k)
        x = dict(x, rail=rail, nominal_v=NOMINAL_SET[rail])
        n = [RAIL_NODE[rail]]
        ms = lambda k: None if x[k] is None else x[k] * 1e-3
        if key.startswith("t7_"):
            lo, hi = ms("t01_ms"), ms("t90_nom_ms")
        elif key.startswith(("ramp_", "mono_")) or key == "u25_current":
            lo, hi = ms("t10_ms"), ms("t90_final_ms")
        elif key.startswith("over_") or key == "v10_peak":
            lo, hi = ms("t10_ms"), ms("t_peak_ms")
            hi = min(t_off, hi + max(1e-3, hi - lo)) if hi is not None else None
        elif key.startswith("fall_"):
            lo, hi = t_off, t_off + (ms("fall_10_ms") or 0.0)
        else:                                 # final_: the last 60 ms before the removal
            lo, hi = t_off - 60e-3, t_off
        if lo is None or hi is None:
            lo, hi = 0.0, t_off
        pad = max(0.1 * (hi - lo), 20e-6)
        return x, n, (max(0.0, lo - pad), min(t[-1], hi + pad))
    if key.startswith("adj_"):
        reg = key[4:].upper()
        node = "adj" + reg[1:]
        y = low["v(%s)" % node]
        k = int(np.argmin(y))
        x = {"min_v": float(y[k]), "t_ms": float(t[k] * 1e3), "limit_v": -0.3, "excess_v": -0.3 - float(y[k])}
        assert abs(x["min_v"] - row["worst"]) < 1e-6, (key, tag)
        return x, [node, RAIL_NODE[{"U22": "5V", "U23": "1V8", "U24": "3V3A"}[reg]]], (max(0.0, t[k] - 3e-3), t[k] + 5e-3)
    if key == "vcco_vccaux":
        d = w["v3v3d"] - w["v1v8"]
        k = int(np.argmax(d))
        x = {"max_v": float(d[k]), "t_ms": float(t[k] * 1e3), "limit_v": 2.625, "excess_v": float(d[k]) - 2.625}
        return x, ["v3v3d", "v1v8"], (max(0.0, t[k] - 5e-3), min(t[-1], t[k] + 5e-3))
    if key.startswith("port_") or key == "ctl_driven":
        pin = row["pin"] if key.startswith("port_") else row[role + "_pin"]
        node = pins[pin]
        d = low["v(%s)" % node] - (w["v3v0"] + 0.3)
        m = (t < t_off) if key.endswith("_up") else (t >= t_off)       # ctl_driven: 12 V removal
        k = int(np.nonzero(m)[0][np.argmax(d[m])])
        x = {"pin": pin, "over_v": float(d[k]), "t_ms": float(t[k] * 1e3), "v_pin": float(low["v(%s)" % node][k]),
             "v_vdd": float(w["v3v0"][k]), "limit": "VDD + 0.3 V"}
        return x, [node, "v3v0"], (max(0.0, t[k] - 5e-3), min(t[-1], t[k] + 5e-3))
    raise KeyError(key)


NOMINAL_SET = {"12V": 12.0, "5V6": 5.6, "3V8": 3.809, "1V0": 1.008, "1V8": 1.8, "3V3D": 3.3, "3V3A": 3.3, "3V0": 3.0,
               "3V0RF": 3.0, "5V": 5.0, "5VF": 5.0, "10V": 10.0}      # case_metrics' set points (powerup_sim.NOM, startup.NOM)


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


def table_data() -> dict:
    """The tables of the cards that were slides of the old deck, as data (sim/survey_tables.json): the worst case of each
    result (corner words from the case tags of sim/facts.json), the limits used (limits.table), and the correction note of
    docs/board-changes.md (each earlier power-up statement, old and new)."""
    F = json.loads((SIM / "facts.json").read_text())

    def v(k):
        return F[k]["value"]
    pin_dn = max(-v("port_none_analog_down_margin_v"), -v("port_none_clock_down_margin_v"), -v("port_none_control_down_margin_v"))
    wc = [
        ("Longest 1V8 ramp", "worst_ramp_1v8_hi_case", v("ramp_1v8_none_hi_ms"), "ms", "50 ms", "local-worst board (dividers above their rating)"),
        ("Shortest 1V8 ramp", "worst_ramp_1v8_lo_case", v("ramp_1v8_none_lo_ms"), "ms", "0.2 ms", "local-worst board (dividers above their rating)"),
        ("Shortest 3V3D ramp", "worst_ramp_3v3d_lo_case", v("ramp_3v3d_none_lo_ms"), "ms", "0.2 ms", "as built"),
        ("Longest 1V0 ramp", "worst_ramp_1v0_hi_case", v("ramp_1v0_none_hi_ms"), "ms", "50 ms", "as built"),
        ("Smallest gap, 1V0 to 1V8 (90 % points)", "worst_gap_up_case", v("gap_1v0_1v8_min_none_ms"), "ms", "more than 0", "as built"),
        ("1V8 longest up after 1V0 at removal", "worst_off_1v8_case", v("off_1v8_after_1v0_none_ms"), "ms", "0 (1V0 last)", "as built"),
        ("Largest VCCO minus VCCAUX", "worst_vcco_case", v("vcco_minus_vccaux_max_none_v"), "V", "2.625 V", "as built"),
        ("Analog pins over the limit, power-up", "worst_pin_up_case", -v("port_none_analog_up_margin_v"), "V", "0 V", "as built"),
        ("Pins over the limit at removal", "worst_pin_down_case", pin_dn, "V", "0 V", "as built"),
        ("Lowest ADJ at removal", "worst_adj_case", v("adj_u24_min_v"), "V", "-0.3 V", "as built"),
        ("Cases where 3V3D never comes up", "worst_never_up_case", v("never_up_none"), "of %d cases" % v("n_cases_main"), "none", "as built"),
    ]
    worst = [dict(result=r, corner=corner_words(F[k]["value"]), value=val, unit=u, against=ag, board=b) for r, k, val, u, ag, b in wc]
    limits = [dict(zip(("limit", "value", "unit", "source", "status", "type"), (str(x).strip() for x in r))) for r in LIM.table()]
    text = (ROOT / "docs" / "board-changes.md").read_text()
    note = text.split("## Correction note, 2026-12-09 (ana-02)", 1)[1].split("\n## ", 1)[0]
    corr = []
    for ln in note.splitlines():
        if ln.startswith("| ") and not ln.startswith("| Row above") and not ln.startswith("|---"):
            c = [x.strip() for x in ln.strip().strip("|").split("|")]
            corr.append(dict(row=c[0], statement=c[1], was=c[2], now=c[3]))
    return {"source": "survey.py table_data: sim/facts.json worst_* cases, limits.table(), docs/board-changes.md correction note",
            "worst": worst, "limits": limits, "corrections": corr}


def tables(check: bool = False) -> int:
    path = SIM / "survey_tables.json"
    text = json.dumps(table_data(), indent=1, sort_keys=True, default=float) + "\n"
    if check:
        ok = path.exists() and path.read_text() == text
        print(("ok   " if ok else "FAIL ") + "survey.py --tables --check (sim/survey_tables.json)")
        return 0 if ok else 1
    path.write_text(text)
    print("wrote %s" % path.relative_to(ROOT))
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    jobs_n = int(argv[argv.index("--jobs") + 1]) if "--jobs" in argv else 3
    if "--runs" in argv:
        return runs(jobs_n)
    if "--anchors" in argv:
        return anchors()
    if "--tables" in argv:
        return tables("--check" in argv)
    if "--traces" in argv:
        return traces()
    out = build()
    OUT.write_text(json.dumps(out, indent=1, sort_keys=True, default=float) + "\n")
    print("wrote %s: %d rows from %d cases" % (OUT.relative_to(ROOT), len(out["rows"]), out["cases"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
