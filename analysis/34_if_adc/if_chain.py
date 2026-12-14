"""ana-04 step 1: the results of the IF chain model, from the LTspice stage (sim/if_sim.json) and the analytic model (if_model.py).

    ./run --native python3 analysis/34_if_adc/if_chain.py [--check] [--show]

Reads sim/if_sim.json (adc_input_sim.py, the LTspice runs), the netlist, the datasheet constants and the targets, and writes
sim/if_chain.json, the file the report, the deck and the later steps (noise, range, aliasing, headroom) read. `--check` rebuilds in
memory and compares with the committed file (writes nothing); `--show` prints the result tables.

Gain reference: V200, the voltage the mixer gives into its 200 ohm differential reference load (if_model docstring). Three cases are
reported for every figure, as the audit rules say: typical (nominal parts, 25 C); the worst over tolerance and the ambient range
(the corners if_cases.py found and LTspice ran, every part at the end of its tolerance and tempco at 0 and 70 C ambient); and the worst
with the local temperature of the part on top. The passives take their own local temperature (analysis/31_power/local_temperature.csv)
clamped at their rated maximum (if_model.local_temps) and their tempco there; the analytic shift against the ambient-only envelope is
added to the LTspice corners at every probe (probes[...].wt_lo_db, wt_hi_db). The amplifier U45 is the C grade, 0 to 70 C, so it is
clamped at the ambient maximum and its own corners do not move.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import adc_numbers as AN  # noqa: E402
import if_model as M  # noqa: E402
import targets as T  # noqa: E402

SIM = HERE / "sim"
OUT = SIM / "if_chain.json"
K_B = 1.380649e-23
LT = M.LT
LTC = AN.LTC


def interp_db(f, g, x):
    return float(np.interp(math.log10(x), np.log10(f), g))


def curve(c):
    return np.asarray(c["f"], float), np.asarray(c["gain_db"], float)


def noise_rms(f, on_nv, f1, f2):
    m = (f >= f1) & (f <= f2)
    y = (on_nv[m] * 1e-9) ** 2
    ff = f[m]
    return float(np.sqrt(np.sum(0.5 * (y[1:] + y[:-1]) * np.diff(ff)))) * 1e6


def derive():
    raw = json.loads((SIM / "if_sim.json").read_text())
    meta = raw["meta"]
    ts = T.load("default")
    p = T.params(ts)
    if_max, if_str = p["if_max_hz"]["value"], p["if_max_stretch_hz"]["value"]
    t_amb = [float(T.value(ts, k)) for k in ("ambient_min_c", "ambient_max_c")]
    nl = M.netlist()
    typ_vals = M.values("a", None, 25.0, nl)
    cor = {k: c for k, c in raw["corners"].items() if k not in ("b",)}
    out = {"source": "analysis/34_if_adc/if_chain.py (LTspice stage: sim/if_sim.json)", "ltspice_runs": raw["ltspice_runs"],
           "reference": "V200: the differential voltage the mixer gives into 200 ohm (adi-adl5802-datasheet p4 fn 4)"}
    out["corner_table"] = [
        {"group": "rin", "range": "R26 R28 R31 R38 +-%.0f %%" % (100 * M.tolerance("R28", nl)[0]), "source": "MPN 0402WGF1001TCE, F = 1 % (dk-0402wgf1001tce)"},
        {"group": "rf", "range": "R29 R30 R39 R40 +-%.0f %%" % (100 * M.tolerance("R30", nl)[0]), "source": "MPN 0402WGF1002TCE (dk-0402wgf1002tce)"},
        {"group": "pull", "range": "R51-R54 +-%.0f %%" % (100 * M.tolerance("R54", nl)[0]), "source": "MPN 0402WGF499JTCE (dk-0402wgf499jtce)"},
        {"group": "rser", "range": "R97-R100 +-%.0f %%" % (100 * M.tolerance("R97", nl)[0]), "source": "MPN 0402WGF499JTCE"},
        {"group": "cf", "range": "C33 C34 C39 C40 5 pF +-0.25 pF", "source": "MPN 0402CG5R0C500NT, C = +-0.25 pF (dk-0402cg5r0c500nt p5)"},
        {"group": "l", "range": "L12-L15 +-%.0f %%" % (100 * M.L_TOL), "source": "MPN CMI201209U2R2KT, K (dk-cmi201209u2r2kt p3); inductance against temperature is not on the sheet, none applied"},
        {"group": "cdiff", "range": "C13 C36 +-%.0f %%" % (100 * M.tolerance("C13", nl)[0]), "source": "MPN GRM1555C1H222GA01D, G (dk-grm1555c1h222ga01d p2)"},
        {"group": "cdc", "range": "C9 C16 C37 C38 +-%.0f %%" % (100 * M.tolerance("C16", nl)[0]), "source": "MPN GRM1555C1H103JE01D, J"},
        {"group": "cg, cx", "range": "C163-C168 +-%.0f %%" % (100 * M.tolerance("C163", nl)[0]), "source": "MPN 0402CG101J500NT, J (dk-0402cg101j500nt p5)"},
        {"group": "rint", "range": "mixer leg resistance %.1f / %.1f / %.1f ohm" % (M.R_INT_LEG_LOW, M.R_INT_LEG_TYP, M.R_INT_LEG_HIGH),
         "source": "adi-adl5802-datasheet p24 (100 ohm), p10 Fig 23 (255 ohm differential, +-10 read from the graph)"},
        {"group": "temperature", "range": "%g and %g C ambient, parts at their tempco from 25 C (R +-%g ppm/K, C0G +-%g ppm/K)" % (
            t_amb[0], t_amb[1], M.TCR_R_PPM, M.TCC_C0G_PPM), "source": "analysis/targets/default.yaml (REQ-05); dk-0402wgf499jtce p6; dk-0402cg101j500nt p5"},
        {"group": "worst case", "range": "every sign combination of the 11 groups at both temperatures (2**12 = 4096), the lowest and highest gain at each probe",
         "source": "if_model.envelope; legs of a group move together (tested against leg-independent draws)"},
    ]
    # ---- gain: LTspice at the probes, analytic beside it
    f_t, g_t = curve(cor["typ"])
    probes = meta["probes"]
    names = list(probes)
    base = {k: v for k, v in probes.items() if "fold" not in k}
    rows = {}
    for n, f0 in probes.items():
        gl = {k: interp_db(*curve(c), f0) for k, c in cor.items()}
        ana_typ = float(M.db(M.gain(typ_vals, f0, "a"))[0])
        rows[n] = {"f_hz": f0, "typ_db": gl["typ"], "worst_lo_db": min(gl.values()), "worst_hi_db": max(gl.values()),
                   "analytic_typ_db": ana_typ}
    out["probes"] = rows
    # ---- the third case: each passive at its own local temperature (ana-01), clamped at its rating, on top of tolerance. The analytic model
    # gives the shift against the ambient-only envelope at every probe; it is added to the LTspice corners (LTspice and the analytic model agree
    # to the tolerances of test_ltspice_agrees_with_the_analytic_model).
    loc = M.local_temps(nl)
    fp = np.array([probes[n] for n in names], float)
    env_a = M.envelope(fp, "a", nl=nl)
    env_l = M.envelope(fp, "a", nl=nl, local=loc)
    for i, n in enumerate(names):
        rows[n]["local_shift_lo_db"] = float(env_l["lo_db"][i] - env_a["lo_db"][i])
        rows[n]["local_shift_hi_db"] = float(env_l["hi_db"][i] - env_a["hi_db"][i])
        rows[n]["wt_lo_db"] = rows[n]["worst_lo_db"] + rows[n]["local_shift_lo_db"]
        rows[n]["wt_hi_db"] = rows[n]["worst_hi_db"] + rows[n]["local_shift_hi_db"]
    out["local_temperature"] = {
        "parts": {r: {"cold_c": v[0], "hot_c": v[1], "rated_max_c": v[2], "hotter_than_rating": bool(v[3])} for r, v in sorted(loc.items())},
        "note": "hot end = the part's local temperature clamped at its rated maximum; a part hotter than its rating is a thermal finding of the power analysis, not an electrical corner",
        "n_clamped": sum(1 for v in loc.values() if v[3]), "n_parts": len(loc)}
    ref = rows["100 kHz"]
    for n in base:
        for k in ("typ", "worst_lo", "worst_hi"):
            rows[n]["rolloff_%s_db" % k] = rows[n]["%s_db" % k] - ref["%s_db" % k]     # re the passband gain of the same case
    # -3 dB corners from the typical curve (high-pass of the DC block, low-pass of the filter and amplifier)
    gpk = float(g_t.max())
    fpk = float(f_t[int(np.argmax(g_t))])
    lo3 = float(f_t[np.argmax(g_t >= gpk - 3)])
    hi3 = float(f_t[len(g_t) - 1 - np.argmax(g_t[::-1] >= gpk - 3)])
    out["response"] = {"peak_db": gpk, "peak_hz": fpk, "f_minus3db_low_hz": lo3, "f_minus3db_high_hz": hi3,
                       "if_max_hz": if_max, "if_max_stretch_hz": if_str, "if_min_hz": p["if_min_hz"]["value"]}
    # the worst-case passband across corners (the lowest and highest curve at the passband peak)
    out["response"]["peak_worst_lo_db"] = min(float(curve(c)[1].max()) for c in cor.values())
    out["response"]["peak_worst_hi_db"] = max(float(curve(c)[1].max()) for c in cor.values())
    # ---- channels agree
    f_b, g_b = curve(raw["corners"]["b"])
    out["channel_b_minus_a_db_max"] = float(np.max(np.abs(g_b - g_t)))
    # ---- LTspice against the analytic model
    ff = np.logspace(3, 8, 300)
    an = M.db(M.gain(typ_vals, ff, "a"))
    ls = np.interp(np.log10(ff), np.log10(f_t), g_t)
    m2 = ff <= if_str
    out["model_vs_analytic"] = {"max_diff_db_to_if_max_stretch": float(np.max(np.abs(an - ls)[m2])),
                                "max_diff_db_to_1MHz": float(np.max(np.abs(an - ls)[ff <= 1e6])),
                                "diff_db_at_100MHz": float(abs(an[-1] - ls[-1]))}
    # ---- source impedance: one model, the choice shown
    f_s = np.array([1e5, 1e6, if_max])
    cases = {"ideal current source, 49.9 ohm alone (level plan of ana-03: the pull-up only)": 1e12,
             "analyses 11 and 16: 49.9 || 120 ohm per leg": M.R_OLD_MODELS_LEG,
             "this model: 49.9 || 127.5 ohm per leg (p10 Fig 23)": M.R_INT_LEG_TYP,
             "49.9 || 100 ohm per leg (p24 internal resistors)": M.R_INT_LEG_LOW}
    out["source_cases"] = [{"case": k, "rint_leg_ohm": r, "gain_db": [float(x) for x in M.db(M.gain(typ_vals, f_s, "a", rint_leg=r))],
                            "source_ohm": 1 / (1 / typ_vals[M.CH["a"]["p"]["pull"]] + 1 / r)} for k, r in cases.items()]
    out["source_cases_f_hz"] = f_s.tolist()
    # ---- fold bands: the highest analog gain in every band k*fs_out +- w, over the simulated corners
    folds = {}
    for tag, (fo, w) in meta["fs_out"].items():
        bands = []
        for k in range(1, int(100e6 // fo) + 1):
            lo, hi = k * fo - w, min(k * fo + w, 100e6)
            if lo >= 100e6:
                break
            best, bt = -1e9, None
            for kk, c in cor.items():
                f, g = curve(c)
                mm = (f >= lo) & (f <= hi)
                if mm.any() and g[mm].max() > best:
                    best, bt = float(g[mm].max()), kk
            ftyp = (f_t >= lo) & (f_t <= hi)
            bands.append({"k": k, "lo_hz": lo, "hi_hz": hi, "max_worst_db": best, "corner": bt, "max_typ_db": float(g_t[ftyp].max())})
        folds[tag] = {"fs_out_hz": fo, "w_hz": w, "bands": bands}
    out["folds"] = folds
    out["inband_ref"] = {"typ_100k_db": ref["typ_db"], "lowest_at_if_max_db": rows["if_max"]["worst_lo_db"],
                         "lowest_at_if_max_stretch_db": rows["if_max_stretch"]["worst_lo_db"]}
    # ---- noise at the ADC pins (the pins loaded with the ADC input network)
    nz = {}
    tk = {"typ": 25.0 + 273.15, raw["meta"]["noise_corner"]: raw["corners"][raw["meta"]["noise_corner"]]["T_c"] + 273.15}
    for k, c in raw["noise"].items():
        if k == "b":
            continue
        f = np.asarray(c["f"], float)
        on = np.asarray(c["onoise_nv"], float)
        fg, gg = curve(raw["corners"][k])
        g_lin = 10 ** (np.interp(np.log10(f), np.log10(fg), gg) / 20)
        rint = typ_vals["rint_leg"] if k == "typ" else M.values("a", {g: v for g, v in raw["corners"][k]["signs"].items()},
                                                                raw["corners"][k]["T_c"], nl)["rint_leg"]
        # the mixer's own leg resistance is part of the mixer, not of the IF stage: its thermal noise 4kT(2 Rint) enters through the
        # EMF path, gain re EMF = gain re V200 * 200 / (2 Rint + 200); the rest is the IF stage (pull-ups, filter, amplifier, ADC input network)
        ge = g_lin * M.V200_LOAD_OHM / (2 * rint + M.V200_LOAD_OHM)
        n_rint = np.sqrt(4 * K_B * tk[k] * 2 * rint) * ge * 1e9
        on_if = np.sqrt(np.maximum(on ** 2 - n_rint ** 2, 0))
        nz[k] = {"T_c": tk[k] - 273.15, "density_nv": {str(x): float(np.interp(math.log10(x), np.log10(f), on)) for x in (1e4, 1e5, 1e6)},
                 "rms_uv": {"to_1MHz": noise_rms(f, on, 1e3, 1e6), "to_if_max": noise_rms(f, on, 1e3, if_max),
                            "to_20MHz": noise_rms(f, on, 1e3, 20e6)},
                 "rms_ex_mixer_rint_uv": {"to_1MHz": noise_rms(f, on_if, 1e3, 1e6), "to_if_max": noise_rms(f, on_if, 1e3, if_max),
                                          "to_20MHz": noise_rms(f, on_if, 1e3, 20e6)},
                 "input_referred_v200_nv": float(np.interp(math.log10(1e5), np.log10(f), on / g_lin)),
                 "rint_leg_ohm": rint}
    out["noise"] = nz
    # ---- ADC common mode and pin limits
    ops = raw["op"]
    ib_typ, ib_max = M.LT_IB_TYP_A, M.LT_IB_MAX_A
    rf = typ_vals[M.CH["a"]["p"]["rf"]]
    cm = {k: v["pin_cm"] for k, v in ops.items()}
    cm_hand = {k: v["vcm"] + ib_typ * rf for k, v in ops.items()}
    cm_worst_hi = AN.v(AN.LTC2292, "vcm_max_v") + ib_max * rf * (1 + M.tolerance("R30", nl)[0])
    # third case: the feedback resistor at its local temperature (hot end, clamped at its rating) against the ambient maximum, its tempco on top
    # of the +tolerance; the bias current is the maximum. The low side has no passive in it (the converter's own VCM).
    rf_ref = M.CH["a"]["p"]["rf"]
    hot = {r: v[1] for r, v in loc.items()}
    rf_amb = M.values("a", {"rf": 1}, t_amb[1], nl)[rf_ref]
    rf_loc = M.values("a", {"rf": 1}, t_amb[1], nl, part_c=hot)[rf_ref]
    cm_worst_hi_wt = cm_worst_hi + ib_max * (rf_loc - rf_amb)
    cm_worst_lo = AN.v(AN.LTC2292, "vcm_min_v") + 0.0
    lim_lo, lim_hi = AN.v(AN.LTC2292, "vcm_in_min_v"), AN.v(AN.LTC2292, "vcm_in_max_v")
    out["common_mode"] = {"sim_pin_cm_v": cm, "hand_pin_cm_v": cm_hand, "worst_hi_v": cm_worst_hi, "worst_hi_local_temperature_v": cm_worst_hi_wt, "worst_lo_v": cm_worst_lo,
                          "limit_lo_v": lim_lo, "limit_hi_v": lim_hi, "margin_lo_v": cm_worst_lo - lim_lo, "margin_hi_v": lim_hi - cm_worst_hi,
                          "pin_diff_dc_mv_sim": max(abs(v["pin_diff_mv"]) for v in ops.values()),
                          "ib_typ_a": ib_typ, "ib_max_a": ib_max,
                          "note": "the op-amp bias current flows through R_f into the + side of the pin common mode (the sim carries the typical 5 uA); "
                                  "the worst high case takes 10 uA and R_f at +tolerance; offset voltage (350 uV max) shifts the differential, not the common mode"}
    # ---- swing (linear small-signal check at 3V3A typical, VDD at the sheet minimum: NOT the overdrive record) and settling.
    # ana-04 audit: the overdrive record is large_signal.py (LTspice, U45 saturating at the highest 3V3A, the limit on the real
    # 3V0 rail: pins 3.47 V against 3.24 V, finding I12); these swing rows are kept as the linear check they are
    vdd_min = AN.v(AN.LTC2292, "vdd_min_v")
    sw = raw["tran"]["swing"]
    abs_hi = vdd_min + AN.v(AN.LTC2292, "vin_absmax_over_vdd_v")
    span_half = AN.v(AN.LTC2292, "span_vpp") / 2
    out["swing"] = {k: {**v, "over_fs_db": 20 * math.log10(v["diff_peak_v"] / span_half),
                        "pin_max_margin_to_abs_v": abs_hi - v["pin_max_v"],
                        "pin_min_margin_to_abs_v": v["pin_min_v"] + AN.v(AN.LTC2292, "vin_absmax_over_vdd_v")}
                    for k, v in sw.items()}
    out["swing_meta"] = {"f_hz": meta["f_swing_hz"], "v200_peak_fs_v": meta["v200_peak_fs_v"], "supply_3v3a_v": meta["supply_3v3a_v"],
                         "abs_max_high_v": abs_hi, "abs_max_src": AN.src(AN.LTC2292, "vin_absmax_over_vdd_v"),
                         "vdd_min_v": vdd_min, "half_period_ns": 0.5e9 / AN.LTC2292_FS_MAX_HZ[0], "half_lsb_uv": 0.5 * AN.lsb_v() * 1e6}
    st = raw["tran"]["settling"]
    out["settling"] = [{k: v for k, v in s.items() if k != "window"} for s in st]
    out["settling_window"] = next((s["window"] for s in st if "window" in s), None)
    out["settled_half_lsb"] = all(s["nonlin_resid_lsb_max"] <= 0.5 for s in st if s["case"] in ("keep", "reset"))
    # ---- anchor: analysis 16's LTspice "today" case (the same ADC load and network, the older Thevenin source)
    try:
        old = json.loads((ROOT / "analysis" / "16_adc_2rx" / "sim" / "adc_input.json").read_text())["cases"]["today"]
        out["anchor_analysis16"] = {"pin_cm_v": old["pin_cm_v"], "settle_by_hold": old["settle_by_hold"],
                                    "noise_rms_to_20MHz_uv": {k: v["rms_to_20MHz_uv"] for k, v in old["noise"].items()},
                                    "gain_db_at": old["gain_db_at"]}
    except FileNotFoundError:
        out["anchor_analysis16"] = None
    out["validity"] = ("small signal 1 kHz to 100 MHz, one channel (channel B agrees to %.3f dB); the mixer as a Norton source with the "
                       "sheet's leg resistance (flat below 100 MHz, adl5802 p10); the ADC input network at the sheet's Figure 2 values "
                       "with an ASSUMED switch resistance of %g ohm (swept to %s) and an assumed charge state at the start of a track "
                       "phase (best: keeps the last sample, worst: 0 V); the op-amp is the LTspice LT6231 model, whose GBW at 3.3 V is "
                       "not on the sheet; the LTC2292's input bandwidth (575 MHz full power, p3) is not modelled beyond Figure 2; "
                       "nothing above 100 MHz is simulated" % (out["channel_b_minus_a_db_max"], M.RON, AN.RON_SWEEP_OHM))
    return out


def show(d):
    L = ["IF chain, differential V(ADC pins) / V200 (dB), LTspice; typical, lowest and highest corner, analytic typical beside it",
         "%-22s %10s %9s %9s %9s %9s" % ("probe", "f (kHz)", "typ", "lowest", "highest", "analytic")]
    for n, r in d["probes"].items():
        if "fold" in n and not n.endswith("fold 1 lo"):
            continue
        L.append("%-22s %10.0f %9.2f %9.2f %9.2f %9.2f" % (n, r["f_hz"] / 1e3, r["typ_db"], r["worst_lo_db"], r["worst_hi_db"], r["analytic_typ_db"]))
    r = d["response"]
    L.append("peak %.2f dB at %.0f kHz; -3 dB at %.1f kHz and %.2f MHz (typical)" % (r["peak_db"], r["peak_hz"] / 1e3, r["f_minus3db_low_hz"] / 1e3,
                                                                                  r["f_minus3db_high_hz"] / 1e6))
    L.append("model vs analytic: %.2f dB to 1 MHz, %.2f dB to the stretch limit" % (d["model_vs_analytic"]["max_diff_db_to_1MHz"],
                                                                                    d["model_vs_analytic"]["max_diff_db_to_if_max_stretch"]))
    L.append("source cases (gain at %s kHz, dB):" % ", ".join("%.0f" % (x / 1e3) for x in d["source_cases_f_hz"]))
    for c in d["source_cases"]:
        L.append("  %-62s %s  (source %.1f ohm)" % (c["case"], "  ".join("%.2f" % x for x in c["gain_db"]), c["source_ohm"]))
    for tag, f in d["folds"].items():
        b = f["bands"][0]
        L.append("fold, output %.2f MSPS (+-%.2f MHz): band 1 %.2f to %.2f MHz, highest gain %.2f dB (typical %.2f)" % (
            f["fs_out_hz"] / 1e6, f["w_hz"] / 1e6, b["lo_hz"] / 1e6, b["hi_hz"] / 1e6, b["max_worst_db"], b["max_typ_db"]))
    for k, n in d["noise"].items():
        L.append("noise %-4s at the ADC pins: %.1f nV/rtHz at 100 kHz; rms %.0f uV to 1 MHz, %.0f uV to %.0f MHz (%.0f uV without the mixer's leg resistance)" % (
            k, n["density_nv"]["100000.0"], n["rms_uv"]["to_1MHz"], n["rms_uv"]["to_if_max"], d["response"]["if_max_hz"] / 1e6,
            n["rms_ex_mixer_rint_uv"]["to_if_max"]))
    c = d["common_mode"]
    L.append("pin common mode %.3f V (sim, typical bias current), worst %.3f to %.3f V, limits %.1f to %.1f V" % (
        c["sim_pin_cm_v"]["vcm_typ"], c["worst_lo_v"], c["worst_hi_v"], c["limit_lo_v"], c["limit_hi_v"]))
    for k, s in d["swing"].items():
        L.append("swing %-6s (linear check, not the overdrive record: large_signal.py) peak %.3f V diff (%+.2f dB re full scale), pins %.2f to %.2f V" % (k, s["diff_peak_v"], s["over_fs_db"], s["pin_min_v"], s["pin_max_v"]))
    for s in d["settling"]:
        L.append("settling %-10s residual after the linear fit %.3f LSB, error %.2f LSB, kick %.1f mV" % (
            s["case"], s["nonlin_resid_lsb_max"], s["err_lsb_max"], s["kick_diff_mv_max"]))
    return "\n".join(L)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="rebuild in memory and compare with sim/if_chain.json; writes nothing")
    ap.add_argument("--show", action="store_true", help="print the result tables of the committed state")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="not available here: the LTspice cases come from the netlist; "
                    "change a part with `if_model.py --set` and rerun if_cases.py and adc_input_sim.py")
    a = ap.parse_args(argv)
    if a.set:
        ap.error("--set is not available on if_chain.py; see --help")
    if a.show:
        print(show(json.loads(OUT.read_text())))
        return 0
    d = derive()
    text = json.dumps(d, indent=1, sort_keys=False) + "\n"
    if a.check:
        old = json.loads(OUT.read_text())
        new = json.loads(text)
        if old != new:
            print("stale: sim/if_chain.json differs from what sim/if_sim.json and the model give now")
            return 1
        print("if_chain: sim/if_chain.json is current")
        return 0
    OUT.write_text(text)
    print(show(d))
    print("wrote %s" % OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
