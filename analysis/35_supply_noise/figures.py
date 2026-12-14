"""Facts, tables, charts and deck.yaml of the supply-noise report (ana-05 step 7).

Run by tools/build_report.py with this folder as the working directory. Reads the committed results of the models (sim/*.json) through
supplydata.py and writes:

    build/facts.json            the numbers of writeup.md ({{fact:NAME}}) and of review.yaml ({NAME})
    build/facts_sources.csv     every fact to its data file, key, model and model line
    build/*.png, build/*.csv    the charts, calculation diagrams and tables of the deck and the report
    build/sources.csv           every number of every slide to its data key (written by tools/deckkit.py)
    deck.yaml                   the deck, built by tools/deckkit.py from review.yaml (edit that file, never deck.yaml)

Nothing here computes a result of the analysis: every number is read from the files of the models; the deck's words are in
review.yaml, the report's in writeup.md.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import matplotlib
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BUILD = HERE / "build"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tools"))
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch  # noqa: E402

import deckkit  # noqa: E402
import supplydata as R  # noqa: E402

NAVY, TEAL, RED, AMBER, GREEN, GREY, BLUE = "#012169", "#007a87", "#c0392b", "#f9a825", "#2e7d32", "#7f8c8d", "#1f5fbf"
MEETS, MARGINAL, GAP, NOTYET, DECIDE, INFO = "Meets", "Marginal", "Gap", "Not checked yet", "Decision needed", "Information"
STATUS_COL = {MEETS: GREEN, MARGINAL: AMBER, GAP: RED, NOTYET: GREY, DECIDE: BLUE, INFO: GREY,
              deckkit.ABOVE_REF: "#e67e22", deckkit.AT_REF: "#f2c14e", deckkit.BELOW_REF: "#8fa9c7"}
F = R.F
CASES = R.CASES
CASE_LABEL = {"typ": "typical", "ambient": "worst over tolerance and supply", "local_worst": "worst with the local temperature"}


def _power_methods():
    spec = importlib.util.spec_from_file_location("power_methods", REPO / "analysis" / "31_power" / "methods.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


block_diagram = _power_methods().block_diagram


# --------------------------------------------------------------------------------------------- the facts
def _row(effect: str, case: str) -> int:
    for i, r in enumerate(R.J("compare.json")["rows"]):
        if r["effect"] == effect and r["case"] == case:
            return i
    raise KeyError((effect, case))


def facts():
    cp, ef, ls, so, pt, op = ("compare.json", "effects.json", "loadstep.json", "sources.json", "paths.json", "options.json")
    # the reference floor and the effects against it (compare.json rows; the levels are at the antenna port)
    R.V("floor", cp, ("reference", "floor_dbm"))
    R.V("kt0", cp, ("reference", "kt0_dbm_hz"))
    R.V("nf_ref", cp, ("reference", "nf_db"), "{:.1f}")
    R.V("ramp_us", cp, ("reference", "ramp_s"), "{:.0f}", 1e6)
    for e in ("vco", "tune", "adc", "mixer", "ifamp", "pa_step"):
        for c, ck in CASES.items():
            i = _row(e, ck)
            R.V(f"{e}_dbm_{c}", cp, ("rows", i, "level_dbm"))
            R.V(f"{e}_dbfs_{c}", cp, ("rows", i, "level_dbfs"))
            R.V(f"{e}_m_{c}", cp, ("rows", i, "margin_db"))
            R.V(f"{e}_f_{c}", cp, ("rows", i, "f_hz"), "{:.2f}", 1e-6)
    R.V("pa_f_w_khz", cp, ("rows", _row("pa_step", "ambient"), "f_hz"), "{:.1f}", 1e-3)
    R.V("pa_f_typ_khz", cp, ("rows", _row("pa_step", "typ"), "f_hz"), "{:.1f}", 1e-3)
    R.V("mixer_bound", ef, ("effects", "mixer", "cases", "ambient", "rows", 1, "level_dbfs_bound"), "{:.0f}")    # the 1.1 MHz tone, no mismatch credit
    R.V("ifamp_f_w", cp, ("rows", _row("ifamp", "ambient"), "f_hz"), "{:.1f}", 1e-6)
    R.V("adc_f_w", cp, ("rows", _row("adc", "ambient"), "f_hz"), "{:.2f}", 1e-6)
    R.V("adc_credit", ef, ("effects", "adc", "credit_db"), "{:.0f}")
    # the IF amplifier supply: the worst tone over all tones (2.5 MHz, the Nyquist edge of the 5 MSPS output, outside the IF band) and the worst in the band
    for c, ck in (("w", "ambient"), ("wt", "local_worst")):
        wi = ("effects", "ifamp", "cases", ck, "worst_in_band")
        R.V(f"ifamp_in_dbm_{c}", ef, (*wi, "level_antenna_dbm"), "{:.1f}")
        R.D(f"ifamp_in_m_{c}", f"{R.get(cp, ('reference', 'floor_dbm')) - R.get(ef, (*wi, 'level_antenna_dbm')):.1f}",
            "reference floor minus the level at the antenna port of the worst tone inside the IF band (negative: above the floor)", cp, ef)
    R.V("ifamp_in_f_w", ef, ("effects", "ifamp", "cases", "ambient", "worst_in_band", "f_hz"), "{:.1f}", 1e-6)
    R.V("ifamp_gain_w", ef, ("effects", "ifamp", "cases", "ambient", "worst", "if_gain_at_output_db"), "{:.1f}")
    R.V("ifamp_nyq", ef, ("inputs", "output_rate_hz"), "{:.1f}", 0.5e-6)
    R.V("if_max_mhz", ef, ("inputs", "if_max_hz"), "{:.0f}", 1e-6)
    R.V("if_min_khz", ef, ("inputs", "if_min_hz"), "{:.0f}", 1e-3)
    R.V("if_stretch_mhz", ef, ("inputs", "if_max_stretch_hz"), "{:.0f}", 1e-6)
    R.V("out_rate_msps", ef, ("inputs", "output_rate_hz"), "{:.0f}", 1e-6)
    # sources (sources.json)
    for r in ("1V0", "3V8", "5V6"):
        R.V(f"pp_{r}_typ", so, ("summary", r, "pp_typ_mv"), "{:.2f}")
        R.V(f"pp_{r}_w", so, ("summary", r, "pp_worst_ambient_mv"), "{:.2f}")
    R.V("fsw_lo", so, ("fsw_hz", "min"), "{:.2f}", 1e-6)
    R.V("fsw_hi", so, ("fsw_hz", "max"), "{:.2f}", 1e-6)
    R.V("pp12_typ", so, ("summary", "input_12v", "typ", "pp_sum_mv"), "{:.0f}")
    R.V("pp12_w", so, ("summary", "input_12v", "ambient", "pp_sum_mv"), "{:.0f}")
    R.V("fold_f_lo", so, ("summary", "foldback_1v0", "f_low_mhz"), "{:.2f}")
    R.V("fold_f_hi", so, ("summary", "foldback_1v0", "f_fold_vin_max_mhz"), "{:.2f}")
    R.V("fold_di", so, ("summary", "foldback_1v0", "di_fold_ma"), "{:.0f}")
    # paths (paths.json)
    for k in ("10V", "3V0", "3V3A", "3V3D", "5V", "ADC3V0"):
        R.V(f"ncorner_{k}", pt, ("paths", k, "n_corners"), "{:.0f}")
    R.D("ncorner_total", f"{sum(int(R.get(pt, ('paths', k, 'n_corners'))) for k in R.J(pt)['paths'])}", "sum of n_corners over the six paths", pt)
    R.V("hold_mhz", pt, ("hold",), "{:.2f}")
    res = {(k, r["bead"]): r for k, v in R.J(pt)["paths"].items() for r in v["resonance"]}
    for nm, key in (("fb4", ("5V", "FB4")), ("fb2", ("5V", "FB2")), ("fb13", ("5V", "FB13")), ("fb1", ("3V3D", "FB1")), ("fb5", ("3V0", "FB5"))):
        r = res[key]
        i = [j for j, x in enumerate(R.J(pt)["paths"][key[0]]["resonance"]) if x["bead"] == key[1]][0]
        R.V(f"{nm}_peak", pt, ("paths", key[0], "resonance", i, "peak_gain_db"), "{:.1f}")
        R.V(f"{nm}_f", pt, ("paths", key[0], "resonance", i, "f_peak_hz"), "{:.0f}", 1e-3)
        R.V(f"{nm}_band", pt, ("paths", key[0], "resonance", i, "band_peak_db"), "{:.1f}")
    R.V("fb4_f_mhz", pt, ("paths", "5V", "resonance", 2, "f_peak_hz"), "{:.2f}", 1e-6)
    R.V("zout_damp", pt, ("paths", "5V", "resonance", 2, "zout_damps_ohm"), "{:.1f}")
    # effects detail (effects.json)
    w = ("effects", "tune", "cases", "ambient", "worst")
    R.V("tune_v_mv", ef, (*w, "v_ripple_v"), "{:.1f}", 1e3)
    R.V("tune_dev_mv", ef, (*w, "v_deviation_source_v"), "{:.2f}", 1e3)      # 0.286 mV: whole millivolts would print 0 (supplydata.V refuses that)
    R.V("tune_beta", ef, (*w, "beta"), "{:.3f}")                              # 0.034
    R.V("tune_sb_w", ef, (*w, "sideband_dbc"), "{:.0f}")
    R.V("tune_sb_typ", ef, ("effects", "tune", "cases", "typ", "worst", "sideband_dbc"), "{:.0f}")
    R.V("tune_v_typ_mv", ef, ("effects", "tune", "cases", "typ", "worst", "v_ripple_v"), "{:.2f}", 1e3)
    R.V("tune_gain", ef, ("inputs", "tune_gain"), "{:.0f}")
    R.V("tune_f_w", ef, (*w, "f_hz"), "{:.2f}", 1e-6)
    R.V("tune_i1_w", ef, (*w, "i_input_a"), "{:.3f}")
    R.V("tune_znode_w", ef, (*w, "z_node_ohm"), "{:.1f}", 1e3)
    R.V("tune_vnode_w", ef, (*w, "v_node_v"), "{:.1f}", 1e3)
    R.V("tune_u21_w", ef, (*w, "u21_gain_db"), "{:.1f}")
    R.V("tune_u7_w", ef, (*w, "tlv_psrr_db"), "{:.1f}")
    R.V("tune_dev_hz_w", ef, (*w, "deviation_hz"), "{:.0f}", 1e-3)
    R.V("tune_dbfs_w", ef, (*w, "spur_dbfs"), "{:.1f}")
    R.V("tune_u21_typ", ef, ("effects", "tune", "cases", "typ", "worst", "u21_gain_db"), "{:.1f}")
    R.V("tune_u7_typ", ef, ("effects", "tune", "cases", "typ", "worst", "tlv_psrr_db"), "{:.1f}")
    R.V("tune_bound_vnode_w", ef, ("effects", "tune", "local_capacitor_bound", "cases", "ambient", "worst", "v_local_bound_v"), "{:.0f}", 1e3)
    R.V("tune_bound_v_mv", ef, ("effects", "tune", "local_capacitor_bound", "cases", "ambient", "worst", "v_ripple_v"), "{:.1f}", 1e3)
    R.V("tune_bound_beta", ef, ("effects", "tune", "local_capacitor_bound", "cases", "ambient", "worst", "beta"), "{:.2f}")
    R.V("tune_bound_sb_w", ef, ("effects", "tune", "local_capacitor_bound", "cases", "ambient", "worst", "sideband_dbc"), "{:.0f}")
    R.V("tune_bound_dbm_w", cp, ("tune_bound", "cases", "ambient", "level_dbm"), "{:.0f}")
    R.V("tune_bound_dbfs_w", cp, ("tune_bound", "cases", "ambient", "level_dbfs"), "{:.0f}")
    R.V("tune_bound_m_w", cp, ("tune_bound", "cases", "ambient", "margin_db"), "{:.0f}")
    R.V("tune_bound_above", cp, ("tune_bound", "cases", "ambient", "above_model_db"), "{:.0f}")
    R.V("u21_unc", ef, ("inputs", "u21_read_err_db"), "{:.0f}")
    R.V("u7_read", ef, ("inputs", "u7_read_err_db"), "{:.0f}")
    R.V("u7_gbw", ef, ("inputs", "u7_gbw_spread_db"), "{:.0f}")
    R.V("u7_shift", ef, ("inputs", "u7_worst_shift_db"), "{:.0f}")
    R.V("lt_read", ef, ("inputs", "lt_read_err_db"), "{:.0f}")
    R.V("lt_gbw", ef, ("inputs", "lt_gbw_spread_db"), "{:.1f}")
    R.V("lt_shift", ef, ("inputs", "lt_worst_shift_db"), "{:.1f}")
    R.V("lt_match", ef, ("inputs", "lt_match_db"), "{:.0f}")
    R.D("n_bank12", f"{len(R.J(ef)['inputs']['bank_12v_refs'])}", "number of capacitors the netlist puts on /power/12V", ef)
    R.D("bank12", ", ".join(R.J(ef)["inputs"]["bank_12v_refs"]), "the capacitors of /power/12V in the model", ef)
    R.V("unc_tune", ef, ("uncertainty", "tune", "total_db"), "{:.0f}")
    R.V("unc_tune_rss", ef, ("uncertainty", "tune", "rss_db"), "{:.1f}")
    R.V("unc_tune_cap", ef, ("uncertainty", "tune", "capacitor_bound_db"), "{:.0f}")
    R.V("unc_ifamp", ef, ("uncertainty", "ifamp", "total_db"), "{:.0f}")
    R.V("unc_adc", ef, ("uncertainty", "adc", "total_db"), "{:.1f}")
    R.V("kv_typ", ef, ("inputs", "kv_typ_hz_per_v"), "{:.0f}", 1e-6)
    R.V("kv_w", ef, ("inputs", "kv_worst_hz_per_v"), "{:.0f}", 1e-6)
    R.V("push", ef, ("inputs", "push_hz_per_v"), "{:.0f}", 1e-6)
    R.V("clock_static", ef, ("effects", "clock", "static_hz_per_v"), "{:.0f}")
    R.V("pull_up_mm", ef, ("inputs", "pull_up_mismatch"), "{:.0f}", 100)
    # the PA load step (loadstep.json)
    R.V("pa_i_typ", ls, ("inputs", "i_pa_typ_a"), "{:.2f}")
    R.V("pa_i_max", ls, ("inputs", "i_pa_max_a"), "{:.2f}")
    R.V("pa_f0", ls, ("inputs", "f0_hz"), "{:.2f}", 1e-3)
    R.V("pa_ton", ls, ("inputs", "t_on_s"), "{:.0f}", 1e6)
    R.V("pa_toff", ls, ("inputs", "t_gap_s"), "{:.0f}", 1e6)
    R.V("pa_edge", ls, ("inputs", "edge_s"), "{:.0f}", 1e9)
    R.V("ls_ncorner", ls, ("inputs", "n_corners"), "{:.0f}")
    R.V("i12_step", ls, ("input_12v", "step_a"), "{:.2f}")
    R.V("iso_dip", ls, ("isolated_step", "rail_dip_v"), "{:.0f}", -1e3)
    R.V("ls_first_h", ls, ("inputs", "first_if_harmonic"), "{:.0f}")
    for n in ("rail", "mixer", "pa", "vp"):
        R.V(f"{n}_rmax", ls, ("nodes", n, "rec_max_v"), "{:.2f}")
        R.V(f"{n}_rmin", ls, ("nodes", n, "rec_min_v"), "{:.2f}")
        for c, ck in CASES.items():
            R.V(f"{n}_hi_{c}", ls, ("nodes", n, "cases", ck, "high_v"), "{:.2f}")
            R.V(f"{n}_lo_{c}", ls, ("nodes", n, "cases", ck, "low_v"), "{:.2f}")
            R.V(f"{n}_dip_{c}", ls, ("nodes", n, "cases", ck, "dip_v"), "{:.0f}", -1e3)
            R.V(f"{n}_over_{c}", ls, ("nodes", n, "cases", ck, "over_v"), "{:.0f}", 1e3)
        nd = ("nodes", n)
        R.D(f"{n}_hi_mm_w", f"{-R.get(ls, (*nd, 'cases', 'ambient', 'margin_high_v')) * 1000:.0f}", "minus margin_high_v (worst high over the recommended maximum), mV", ls)
        R.D(f"{n}_hi_mm_wt", f"{-R.get(ls, (*nd, 'cases', 'local_worst', 'margin_high_v')) * 1000:.0f}", "minus margin_high_v with the local temperature, mV", ls)
        R.D(f"{n}_lo_mm_wt", f"{-R.get(ls, (*nd, 'cases', 'local_worst', 'margin_low_v')) * 1000:.0f}", "minus margin_low_v with the local temperature, mV", ls)
        R.D(f"{n}_hi_room_wt", f"{R.get(ls, (*nd, 'cases', 'local_worst', 'margin_high_v')) * 1000:.0f}", "margin_high_v with the local temperature, mV (positive: inside the top)", ls)
        # the uncertainty of the U22 fit (loadstep.py `fit_unc_*`): mV for prose, V for the margin of a check
        R.V(f"{n}_unc_hi_wt_mv", ls, (*nd, "cases", "local_worst", "fit_unc_high_v"), "{:.1f}", 1e3)
        R.V(f"{n}_unc_lo_wt_mv", ls, (*nd, "cases", "local_worst", "fit_unc_low_v"), "{:.1f}", 1e3)
        R.V(f"{n}_unc_hi_wt", ls, (*nd, "cases", "local_worst", "fit_unc_high_v"), "{:.4f}")
        R.V(f"{n}_unc_lo_wt", ls, (*nd, "cases", "local_worst", "fit_unc_low_v"), "{:.4f}")
    R.V("rail_abs", ls, ("nodes", "rail", "abs_max_v"), "{:.0f}")
    # the top of the mixer supply: the worst of the three cases is not always the one with the local temperature (the worst case's regulator is in dropout)
    top = {ck: R.get(ls, ("nodes", "mixer", "cases", ck, "high_v")) for ck in CASES.values()}
    worst_ck = max(top, key=top.get)
    R.D("mixer_hi_max", f"{top[worst_ck]:.2f}", "the largest high_v of the three cases of the mixer supply", ls)
    R.D("mixer_hi_max_case", CASE_LABEL[worst_ck] + (", the regulator in dropout" if R.get(ls, ("nodes", "mixer", "cases", worst_ck, "state_high")) == "dropout" else ""),
        "the case of that largest high_v, with the regulator state of its corner", ls)
    R.D("mixer_hi_mm_max", f"{(top[worst_ck] - R.get(ls, ('nodes', 'mixer', 'rec_max_v'))) * 1000:.0f}", "that high_v minus the recommended maximum, mV", ls)
    # options (options.json)
    cl = R.J(op)["clock"]["variants"]
    byname = {v["name"]: i for i, v in enumerate(cl)}
    R.V("clk_asb_uv", op, ("clock", "variants", byname["as built"], "cases", "ambient", "level_v"), "{:.2f}", 1e6)
    R.V("clk_nobead_uv", op, ("clock", "variants", byname["fed from 3V3A, no bead"], "cases", "ambient", "level_v"), "{:.0f}", 1e6)
    R.V("clk_nobead_db", op, ("clock", "variants", byname["fed from 3V3A, no bead"], "delta_db", "ambient"), "{:.0f}")
    for r_ in ("1", "2.2", "4.7", "10", "22"):
        nm = f"RC, {r_} ohm"
        R.V(f"clk_rc{r_.replace('.', '_')}_db", op, ("clock", "variants", byname[nm], "delta_db", "ambient"), "{:+.1f}")
    R.V("clk_rc22_drop", op, ("clock", "variants", byname["RC, 22 ohm"], "dc_drop_v"), "{:.0f}", 1e3)
    R.V("clk_room", op, ("clock", "room_v", "U6"), "{:.0f}", 1e3)
    R.V("clk_imax", op, ("clock", "max_current_a"), "{:.1f}", 1e3)
    R.V("clk_rc10_corner", op, ("clock", "variants", byname["RC, 10 ohm"], "rc_corner_hz"), "{:.0f}", 1e-3)
    fb = R.J(op)["fb4"]["variants"]
    R.V("fb4_kg_hi", op, ("fb4", "variants", 0, "load_step", "pa", "local_worst", "high_v"), "{:.2f}")
    R.V("fb4_pg_hi", op, ("fb4", "variants", 1, "load_step", "pa", "local_worst", "high_v"), "{:.2f}")
    R.V("fb4_kg_tone", op, ("fb4", "variants", 0, "tone_v", "ambient"), "{:.0f}", 1e9)
    R.V("fb4_pg_tone", op, ("fb4", "variants", 1, "tone_v", "ambient"), "{:.0f}", 1e9)
    R.V("fb4_pg_peak", op, ("fb4", "variants", 1, "peak_gain_db"), "{:.1f}")
    R.V("fb4_pg_f", op, ("fb4", "variants", 1, "f_peak_hz"), "{:.0f}", 1e-3)
    R.V("fb4_kg_dc", op, ("fb4", "variants", 0, "fb4_dc_ohm"), "{:.0f}", 1e3)
    R.V("lp_v_mv", op, ("tune", "variants", 1, "cases", "ambient", "level_v"), "{:.1f}", 1e3)
    R.V("tps_v_mv", op, ("tune", "variants", 0, "cases", "ambient", "level_v"), "{:.1f}", 1e3)
    R.V("lp_delta", op, ("tune", "variants", 1, "cases", "ambient", "delta_db"), "{:.1f}")
    R.V("lp_m_w", op, ("tune", "variants", 1, "cases", "ambient", "margin_db"), "{:.1f}")
    R.V("tps_m_w", op, ("tune", "variants", 0, "cases", "ambient", "margin_db"), "{:.1f}")
    R.V("tps_noise_rad", op, ("tune", "variants", 0, "noise_phase_rms_rad", "worst"), "{:.4f}")
    R.V("lp_noise_rad", op, ("tune", "variants", 1, "noise_phase_rms_rad", "worst"), "{:.4f}")
    R.V("tps_noise_dbc", op, ("tune", "variants", 0, "noise_phase_dbc", "worst"), "{:.0f}")
    R.V("lp_noise_dbc", op, ("tune", "variants", 1, "noise_phase_dbc", "worst"), "{:.0f}")
    R.D("lp_m_delta", f"{R.get(op, ('tune', 'variants', 0, 'cases', 'ambient', 'margin_db')) - R.get(op, ('tune', 'variants', 1, 'cases', 'ambient', 'margin_db')):.1f}",
        "the as-built margin minus the LP2985A-10 margin, worst (the two worst tones are at different frequencies)", op)
    R.V("lp_f_w", op, ("tune", "variants", 1, "cases", "ambient", "f_hz"), "{:.2f}", 1e-6)
    R.V("tps_f_w", op, ("tune", "variants", 0, "cases", "ambient", "f_hz"), "{:.2f}", 1e-6)
    R.V("lp_unc", op, ("tune", "lp2985", "unc_db"), "{:.0f}")
    t = R.J(ef)["inputs"]["ambient_c"]
    R.D("t_cold", f"{t[0]:.0f}", "inputs.ambient_c[0]", ef)
    R.D("t_hot", f"{t[1]:.0f}", "inputs.ambient_c[1]", ef)
    R.D("margin_pa_w", f"{abs(float(F['pa_step_m_w'])):.0f}", "absolute margin of the PA tone, worst", cp)
    R.D("margin_tune_w", f"{abs(float(F['tune_m_w'])):.0f}", "absolute margin of the tune line, worst", cp)
    R.D("margin_adc_w", f"{abs(float(R.get(cp, ('rows', _row('adc', 'ambient'), 'margin_db')))):.1f}", "absolute margin of the ADC supply, worst", cp)
    R.D("margin_ifamp_w", f"{abs(float(F['ifamp_m_w'])):.0f}", "absolute margin of the IF amplifier supply, worst", cp)
    R.D("margin_tune_typ", f"{abs(float(F['tune_m_typ'])):.0f}", "absolute margin of the tune line, typical", cp)
    R.D("margin_pa_typ", f"{abs(float(F['pa_step_m_typ'])):.0f}", "absolute margin of the PA tone, typical", cp)


def deep_facts():
    """The deep dives of the survey's flagged rows (deep_dives.json, written by deep_dives.py; tune_board.json by tune_board.py)."""
    dd, tb = "deep_dives.json", "tune_board.json"
    # tune line
    R.V("dd_tune_typ", dd, ("tune", "typ"))
    R.V("dd_tune_w", dd, ("tune", "worst"))
    R.V("dd_tune_m", dd, ("tune", "margin_db"), "{:.0f}", neg=True)
    R.V("dd_tune_unc", dd, ("tune", "uncertainty_db"), "{:.1f}")
    R.V("dd_tune_unc_up", dd, ("tune", "uncertainty_with_trace_up_db"), "{:.1f}")
    R.V("dd_tune_unc_down", dd, ("tune", "uncertainty_with_trace_down_db"), "{:.1f}")
    R.V("dd_tune_unc_trace", dd, ("tune", "uncertainty_with_trace_db"), "{:.1f}")
    R.V("dd_ktr", dd, ("tune", "trace_range", "headline_nh_per_mm"), "{:.1f}")
    R.V("dd_trace_lo", dd, ("tune", "trace_range", "lo_dbm"))
    R.V("dd_trace_hi", dd, ("tune", "trace_range", "hi_dbm"))
    R.V("dd_trace_lo_at", dd, ("tune", "trace_range", "lo_at_nh_per_mm"), "{:.2f}")
    R.V("dd_trace_hi_at", dd, ("tune", "trace_range", "hi_at_nh_per_mm"), "{:.2f}")
    R.V("dd_trace_below", dd, ("tune", "trace_range", "below_headline_db"), "{:.1f}")
    R.V("dd_trace_above", dd, ("tune", "trace_range", "above_headline_db"), "{:.1f}")
    R.V("dd_trace_over_min", dd, ("tune", "trace_range", "min_over_floor_db"), "{:.0f}")
    R.V("dd_trace_typ_lo", dd, ("tune", "trace_range", "typ_lo_dbm"))
    R.V("dd_trace_typ_hi", dd, ("tune", "trace_range", "typ_hi_dbm"))
    R.V("dd_trace_typ_over_min", dd, ("tune", "trace_range", "typ_min_over_floor_db"), "{:.0f}")
    R.V("dd_ladder_res", dd, ("tune", "trace_range", "resonance_at_headline_hz"), "{:.2f}", 1e-6)
    R.V("dd_tune_load_old", dd, ("tune", "worst_typ_load"))
    R.V("dd_tune_load_db", dd, ("tune", "load_effect_db"), "{:.1f}")
    R.V("dd_load_17", dd, ("tune", "load_a", "17", "max"), "{:.3f}")
    R.V("dd_load_18", dd, ("tune", "load_a", "18", "max"), "{:.2f}")
    R.V("dd_load_19", dd, ("tune", "load_a", "19", "max"), "{:.3f}")
    R.V("dd_load_17t", dd, ("tune", "load_a", "17", "typ"), "{:.3f}")
    R.V("dd_load_18t", dd, ("tune", "load_a", "18", "typ"), "{:.3f}")
    R.V("dd_load_19t", dd, ("tune", "load_a", "19", "typ"), "{:.3f}")
    R.V("dd_tune_lt4", dd, ("tune", "case4_ltspice", "worst_chain", "worst", "spur_dbm"))
    R.V("dd_pfd_mhz", dd, ("tune", "loop", "firmware", "f_pfd_hz"), "{:.0f}", 1e-6)
    R.V("dd_pfd_max_mhz", dd, ("tune", "loop", "firmware", "f_pfd_max_hz"), "{:.0f}", 1e-6)
    R.V("dd_icp_code", dd, ("tune", "loop", "firmware", "icp_code"), "{:.0f}")
    R.V("dd_tune_10ns", dd, ("tune", "typ_10ns"))
    R.V("dd_tune_iso30", dd, ("tune", "worst_iso_low"))
    R.V("dd_tune_old_w", dd, ("tune", "earlier", "nodal_no_trace_worst"))
    R.V("dd_tune_old_typ", dd, ("tune", "earlier", "nodal_no_trace_typ"))
    R.V("dd_tune_pp", dd, ("tune", "earlier", "survey_pp_conversion"))
    R.V("dd_tune_f_w", dd, ("tune", "worst_row", "f_hz"), "{:.2f}", 1e-6)
    R.V("dd_tune_f_typ", dd, ("tune", "typ_row", "f_hz"), "{:.1f}", 1e-6)
    R.V("dd_tune_beta_w", dd, ("tune", "worst_row", "beta"), "{:.2f}")
    R.V("dd_tune_vin_w", dd, ("tune", "worst_row", "v_u21_in_v"), "{:.1f}", 1e3)
    R.V("dd_tune_vt_w", dd, ("tune", "worst_row", "v_tune_v"), "{:.1f}", 1e3)
    R.V("dd_tune_s_w", dd, ("tune", "worst_row", "loop_s_db"), "{:.1f}")
    R.V("dd_tune_lt2", dd, ("tune", "case2_ltspice", "worst_chain", "worst", "spur_dbm"))
    R.V("dd_tune_lt2_typ", dd, ("tune", "case2_ltspice", "typ_chain", "worst", "spur_dbm"))
    R.V("dd_loop_fc", dd, ("tune", "loop", "fc_typ_hz"), "{:.0f}", 1e-3)
    R.V("dd_loop_fc_hi", dd, ("tune", "loop", "fc_hi_hz"), "{:.0f}", 1e-3)
    R.V("dd_loop_pm", dd, ("tune", "loop", "pm_typ_deg"), "{:.0f}")
    R.V("dd_loop_pm_hi", dd, ("tune", "loop", "pm_hi_deg"), "{:.0f}")
    R.V("dd_loop_icp", dd, ("tune", "loop", "icp_a"), "{:.2f}", 1e3)
    R.V("dd_loop_s_typ", dd, ("tune", "loop", "s_db_at", "1.10", "typ"), "{:.1f}")             # at the 1.1 MHz fundamental
    R.V("dd_loop_s_22", dd, ("tune", "loop", "s_db_at", "2.20", "typ"), "{:.1f}")             # at the 2.2 MHz harmonic that sets the typical result
    R.V("dd_loop_s_hi", dd, ("tune", "loop", "s_db_at", "0.95", "hi"), "{:.1f}")
    R.V("dd_opt_rc", dd, ("tune", "options", "rc_u7", "atten_db"), "{:.0f}", neg=True)
    R.V("dd_opt_damp", dd, ("tune", "options", "damp_12v", "change_db"), "{:.1f}", neg=True)
    for c in ("1", "2", "3", "4"):
        R.V(f"tb_pp{c}", dd, ("tune", "methods_agree", c, "pp_mv"), "{:.1f}")
        for h in range(3):
            R.V(f"tb_h{h + 1}_{c}", dd, ("tune", "methods_agree", c, "h_mv_ltspice", h), "{:.1f}")
            R.V(f"tb_n{h + 1}_{c}", dd, ("tune", "methods_agree", c, "h_mv_nodal", h), "{:.1f}")
    ag = R.J(dd)["tune"]["methods_agree"]
    R.D("tb_agree", f"{max(abs(x) for c in ag.values() for x in c['diff_db_h1_h3']):.1f}",
        "largest |LTspice - nodal| of the first three harmonics over the three cases (dB)", dd)
    R.D("tb_gain_db", f"{20 * np.log10(ag['2']['h_mv_ltspice'][0] / ag['1']['h_mv_ltspice'][0]):.1f}",
        "20 log10 of case 2's fundamental at U21's pin over case 1's (one node, no trace)", dd)
    # PA keying
    R.V("dd_pa_typ", dd, ("pa_step", "typ"))
    R.V("dd_pa_w", dd, ("pa_step", "worst"))
    R.V("dd_pa_m", dd, ("pa_step", "margin_db"), "{:.0f}", neg=True)
    R.V("dd_pa_f_w", dd, ("pa_step", "worst_f_hz"), "{:.1f}", 1e-3)
    R.V("dd_pa_reg", dd, ("pa_step", "worst_regulated"))
    R.V("dd_pa_drop", dd, ("pa_step", "dropout_share_db"), "{:.1f}")
    R.V("dd_pa_unc", dd, ("pa_step", "buck_loop", 1, "ratio_db"), "{:.1f}")
    R.V("dd_pa_unc_typ", dd, ("pa_step", "buck_loop", 0, "ratio_db"), "{:.1f}")
    R.V("dd_pa_wloop", dd, ("pa_step", "worst_with_loop"))
    R.V("dd_pa_typloop", dd, ("pa_step", "typ_with_loop"))
    R.D("dd_pa_ltdiff", f"{max(abs(R.get(dd, ('pa_step', 'ltspice_vs_model_db'))), 0.01):.2f}",
        "|LTspice FFT - the model| in dB, rounded up to 0.01 (a bound: the stored difference is microdecibels)", dd)
    # IF amplifier
    R.V("dd_if_typ", dd, ("ifamp", "typ"))
    R.V("dd_if_w", dd, ("ifamp", "worst"))
    R.V("dd_if_m", dd, ("ifamp", "margin_db"), "{:.1f}", neg=True)
    R.V("dd_if_unc", dd, ("ifamp", "uncertainty_db"), "{:.1f}")
    R.V("dd_if_lt_w", dd, ("ifamp", "ltspice_worst"))
    R.V("dd_if_lt_typ", dd, ("ifamp", "ltspice_typ"))
    R.V("dd_if_f_w", dd, ("ifamp", "worst_corner", "f_hz"), "{:.1f}", 1e-6)
    R.V("dd_if_shift", dd, ("ifamp", "worst_corner", "shift_db"), "{:.1f}")
    R.V("dd_if_diff_w", dd, ("ifamp", "diff_at_worst_tone_db"), "{:.1f}")
    # ADC supply
    R.V("dd_adc_typ", dd, ("adc_supply", "typ"))
    R.V("dd_adc_w", dd, ("adc_supply", "worst"))
    R.V("dd_adc_m", dd, ("adc_supply", "margin_db"), "{:.1f}", neg=True)
    R.V("dd_adc_unc", dd, ("adc_supply", "uncertainty_db"), "{:.1f}")
    R.V("dd_adc_held", dd, ("adc_supply", "worst_held"))
    R.V("dd_adc_held_m", dd, ("adc_supply", "margin_held_db"), "{:.1f}")
    R.V("dd_adc_f", dd, ("adc_supply", "corner", "f_hz"), "{:.2f}", 1e-6)
    R.V("dd_adc_fout", dd, ("adc_supply", "corner", "f_out_hz"), "{:.2f}", 1e-6)
    R.V("dd_adc_hold_f", dd, ("adc_supply", "u39_last_reading", "f_hz"), "{:.1f}", 1e-6)
    R.V("dd_adc_hold_db", dd, ("adc_supply", "u39_last_reading", "db"), "{:.1f}")
    # gain blocks
    R.V("dd_gb_typ", dd, ("gain_blocks", "typ"))
    R.V("dd_gb_w", dd, ("gain_blocks", "worst"))
    R.V("dd_gb_m", dd, ("gain_blocks", "margin_db"), "{:.1f}", neg=True)
    R.V("dd_gb_unc", dd, ("gain_blocks", "uncertainty_db"), "{:.1f}")
    R.V("dd_gb_sens", dd, ("gain_blocks", "corner", "sens_db_per_v"), "{:.2f}")
    R.V("dd_gb_sens_floor", dd, ("gain_blocks", "sensitivity_on_floor_db_per_v"), "{:.2f}")
    R.V("dd_gb_iso30", dd, ("gain_blocks", "worst_iso_low"))
    R.D("dd_gb_iso30_over", f"{R.get(dd, ('gain_blocks', 'worst_iso_low')) - R.get(dd, ('gain_blocks', 'lim')):.1f}",
        "the gain blocks' worst at 30 dB isolation minus the floor (positive: above the floor), dB", dd)
    # rows of the survey that have a bottom-line row of their own (survey.json)
    sv = "survey.json"
    for nm, row in (("pas", "pa_supply"), ("lna", "lnas"), ("mam", "mixer_am")):
        R.V(f"sv_{nm}_typ", sv, ("rows", row, "typ"))
        R.V(f"sv_{nm}_w", sv, ("rows", row, "worst"))
        R.V(f"sv_{nm}_m", sv, ("rows", row, "margin_db"), "{:.0f}")
        R.V(f"sv_{nm}_iso30", sv, ("rows", row, "worst_iso_low"))
    R.V("sv_mpu_typ", sv, ("rows", "mixer_pullups", "typ"))
    R.V("sv_mpu_w", sv, ("rows", "mixer_pullups", "worst"))
    R.V("sv_pa_uv", sv, ("rows", "pll_avdd", "worst"), "{:.0f}")
    R.V("sv_pa_typ_uv", sv, ("rows", "pll_avdd", "typ"), "{:.1f}")
    R.V("sv_vp_uv", sv, ("rows", "pll_vp", "worst"), "{:.0f}")
    R.V("sv_vp_typ_uv", sv, ("rows", "pll_vp", "typ"), "{:.2f}")
    R.V("sv_b10_typ", sv, ("rows", "buck_1v0", "typ"), "{:.2f}")
    R.V("sv_b10_w", sv, ("rows", "buck_1v0", "worst"), "{:.2f}")
    R.V("sv_b10_lim", sv, ("rows", "buck_1v0", "lim"), "{:.0f}")
    R.D("sv_b10_room", f"{R.get(sv, ('rows', 'buck_1v0', 'lim')) - R.get(sv, ('rows', 'buck_1v0', 'worst')):.1f}", "limit minus worst, mV", sv)
    R.V("sv_u50_typ", sv, ("rows", "sup_u50", "typ"), "{:.3f}")
    R.V("sv_u50_w", sv, ("rows", "sup_u50", "worst"), "{:.3f}")
    R.V("sv_u50_lim", sv, ("rows", "sup_u50", "lim"), "{:.3f}")
    R.D("sv_u50_room", f"{(R.get(sv, ('rows', 'sup_u50', 'worst')) - R.get(sv, ('rows', 'sup_u50', 'lim'))) * 1e3:.0f}", "worst minus the threshold, mV", sv)
    R.D("ifamp_in_over_w", f"{abs(float(F['ifamp_in_m_w'])):.1f}", "absolute value of ifamp_in_m_w: the worst in-band tone is this far above the floor", "compare.json", "effects.json")
    R.V("dd_gb_v", dd, ("gain_blocks", "corner", "v_v"), "{:.1f}", 1e6)
    # DC rows
    R.V("dd_u23_total", dd, ("ldo_u23", "total_v"), "{:.3f}")
    R.V("dd_u23_dc", dd, ("ldo_u23", "dc_worst_v"), "{:.3f}")
    R.V("dd_u23_lim", dd, ("ldo_u23", "lim_v"), "{:.2f}")
    R.V("dd_u23_step", dd, ("ldo_u23", "step_v"), "{:.1f}", 1e3)
    R.V("dd_u23_iaux", dd, ("ldo_u23", "i_aux_max_ma"), "{:.0f}")
    R.D("dd_u23_over", f"{(R.get(dd, ('ldo_u23', 'total_v')) - R.get(dd, ('ldo_u23', 'lim_v'))) * 1e3:.0f}", "total minus the limit, mV", dd)
    R.V("dd_u51_total", dd, ("sup_u51", "total_v"), "{:.3f}")
    R.V("dd_u51_lim", dd, ("sup_u51", "lim_v"), "{:.3f}")
    R.V("dd_u51_m", dd, ("sup_u51", "margin_v"), "{:.0f}", 1e3)
    R.V("dd_u51_mdc", dd, ("sup_u51", "margin_dc_v"), "{:.0f}", 1e3)
    R.V("dd_ovdd_total", dd, ("adc_ovdd", "total_v"), "{:.3f}")
    R.V("dd_ovdd_lim", dd, ("adc_ovdd", "lim_v"), "{:.1f}")
    R.V("dd_ovdd_m", dd, ("adc_ovdd", "margin_v"), "{:.0f}", 1e3)
    R.V("dd_ovdd_pct", dd, ("adc_ovdd", "margin_pct"), "{:.1f}")
    R.V("dd_ovdd_step", dd, ("adc_ovdd", "step_v"), "{:.0f}", 1e3)
    R.V("dd_ripple_uv", dd, ("ldo_u23", "ripple_v"), "{:.0f}", 1e6)
    R.V("dd_u23_typ", "survey.json", ("rows", "ldo_u23", "typ_v_total"), "{:.3f}")
    R.V("dd_u51_typ", "survey.json", ("rows", "sup_u51", "typ"), "{:.3f}")
    R.V("dd_ovdd_typ", "survey.json", ("rows", "adc_ovdd", "typ"), "{:.3f}")


def chart_tuneline():
    """Left: the harmonics at U21's pin, LTspice against the nodal solve, for the three cases of analysis 31's circuit. Right: the PLL
    loop's disturbance transfer |S| at the tones (the loop amplifies tune-line ripple near its crossover)."""
    d = R.J("deep_dives.json")["tune"]
    ag = d["methods_agree"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.6, 4.6))
    names = {"1": "one node, no trace", "2": "trace, in phase", "3": "trace, a third apart", "4": "trace, in phase, maximum loads"}
    for j, (c, col) in enumerate((("1", GREY), ("2", RED), ("3", TEAL), ("4", AMBER))):
        n = len(ag[c]["h_mv_ltspice"])
        x = np.arange(1, n + 1) + (j - 1.5) * 0.19
        a1.bar(x, ag[c]["h_mv_ltspice"], width=0.17, color=col, label=f"LTspice, {names[c]}")
        a1.plot(x, ag[c]["h_mv_nodal"], "k_", ms=10, mew=2)
    a1.plot([], [], "k_", ms=10, mew=2, label="nodal solve (second method)")
    a1.set_yscale("log")
    a1.set_xlabel("Harmonic of the 1.1 MHz switching frequency", fontsize=10)
    a1.set_ylabel("Amplitude at U21's input (mV peak)", fontsize=10)
    a1.set_title("12 V ripple at U21: analysis 31's circuit", fontsize=11, color=NAVY)
    a1.legend(fontsize=8, frameon=False)
    style(a1)
    fs = sorted(d["loop"]["s_db_at"], key=float)
    a2.plot([float(f) for f in fs], [d["loop"]["s_db_at"][f]["typ"] for f in fs], "o-", color=NAVY, label="Kv typical")
    a2.plot([float(f) for f in fs], [d["loop"]["s_db_at"][f]["hi"] for f in fs], "s--", color=RED, label="Kv high")
    a2.axhline(0, color=GREY, lw=0.8)
    a2.set_xlabel("Tone (MHz)", fontsize=10)
    a2.set_ylabel("Loop disturbance transfer |S| (dB)", fontsize=10)
    a2.set_title("PLL loop at the tones: above 0 dB amplifies (+%s dB at 1.1 MHz, +%s dB at 2.2 MHz)" % (F["dd_loop_s_typ"], F["dd_loop_s_22"]), fontsize=10, color=NAVY)
    a2.legend(fontsize=9, frameon=False)
    style(a2)
    save(fig, "m_tuneline.png")


def chart_trace():
    """Left: the worst-case spur and the typical against the trace inductance of the 12 V route (0.10 to 0.90 nH/mm), the headline's
    0.7 marked, the reference floor. Right: the ladder's resonance against the switching band."""
    d = R.J("deep_dives.json")["tune"]
    sw = d["trace_sweep"]
    k = np.array(sw["ktr_nh_per_mm"])
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.6, 4.5))
    a1.plot(k, sw["worst_dbm"], "o-", color=RED, label="worst case (searched at each point)")
    a1.plot(k, sw["typ_dbm"], "s-", color=NAVY, label="typical")
    a1.axhline(d["lim"], color=GREEN, lw=1.2, ls="--", label="reference floor")
    a1.axvline(d["trace_range"]["headline_nh_per_mm"], color=GREY, lw=1.0)
    a1.annotate("headline: analysis 31's 0.7 nH/mm\n(assumed)", (d["trace_range"]["headline_nh_per_mm"], d["worst"]), xytext=(0.5, -62), fontsize=9,
                arrowprops=dict(arrowstyle="->", color=GREY))
    a1.set_xlabel("Inductance of the 12 V route (nH per mm)", fontsize=10)
    a1.set_ylabel("Spur at the antenna port (dBm)", fontsize=10)
    a1.set_title("Tune-line spur against the trace inductance: above the floor in every case", fontsize=10, color=NAVY)
    a1.legend(fontsize=8.5, frameon=False, loc="center right")
    style(a1)
    res = [np.nan if x is None else x / 1e6 for x in sw["resonance_hz"]]
    a2.plot(k, res, "o-", color=TEAL, label="resonance of the 12 V ladder")
    a2.axhspan(0.95, 1.25, color=GREEN, alpha=0.18, label="switching frequency 0.95 to 1.25 MHz")
    a2.axhline(2.2, color=GREY, lw=0.8, ls=":")
    a2.axhline(3.3, color=GREY, lw=0.8, ls=":")
    a2.text(0.9, 2.25, "2nd harmonic", fontsize=8, ha="right")
    a2.text(0.9, 3.35, "3rd harmonic", fontsize=8, ha="right")
    a2.set_ylim(0, 3.8)
    a2.set_xlabel("Inductance of the 12 V route (nH per mm)", fontsize=10)
    a2.set_ylabel("Frequency (MHz)", fontsize=10)
    a2.set_title("Where the ladder resonates: the tones sit on its skirt", fontsize=10, color=NAVY)
    a2.legend(fontsize=8.5, frameon=False, loc="upper right")
    style(a2)
    save(fig, "m_tune_trace.png")


def deep_tables():
    d = R.J("deep_dives.json")
    t = d["tune"]
    rows = []
    for nm, r in (("Typical (analysis 31's values)", t["typ_row"]), ("Worst, 0.7 nH/mm, loads searched (headline)", t["worst_row"]),
                  ("Worst, 0.7 nH/mm, loads held typical (first figure)", t["worst_typ_load_row"])):
        rows.append([nm, f"{r['f_hz'] / 1e6:.2f}", f"{r['v_u21_in_v'] * 1e3:.1f}", f"{r['u21_gain_db']:.1f}", f"{r['u7_psrr_db']:.1f}", f"{r['loop_s_db']:+.1f}",
                     f"{r['v_tune_v'] * 1e3:.2f}", f"{r['beta']:.3f}", f"{r['spur_dbm']:.1f}"])
    write_csv("dd_tune.csv", ["Case", "Tone (MHz)", "At U21 (mV)", "U21 (dB)", "U7 rejection (dB)", "Loop |S| (dB)", "Tune line (mV)", "Index",
                              "Spur (dBm)"], rows)
    sw = t["trace_sweep"]
    full = []
    for i, k in enumerate(sw["ktr_nh_per_mm"]):
        fr = sw["resonance_hz"][i]
        full.append([f"{k:.2f}", "none in range" if fr is None else f"{fr / 1e6:.2f}", f"{sw['worst_f_hz'][i] / 1e6:.2f}", f"{sw['worst_v_u21_v'][i] * 1e3:.1f}",
                     f"{sw['worst_dbm'][i]:.1f}", f"{sw['worst_dbm'][i] - d['reference_floor_dbm']:+.1f}", f"{sw['typ_dbm'][i]:.1f}"])
    head = ["Trace (nH/mm)", "Ladder resonance (MHz)", "Worst tone (MHz)", "At U21 (mV)", "Worst (dBm)", "Over the floor (dB)", "Typical (dBm)"]
    write_csv("dd_trace.csv", head, full)
    write_csv("dd_trace_deck.csv", head, [r for r in full if r[0] in ("0.10", "0.15", "0.20", "0.30", "0.35", "0.40", "0.50", "0.60", "0.70", "0.80", "0.90")])
    rows = [["IF amplifier U45 (datasheet curve, the record)", f"{d['ifamp']['typ']:.1f}", f"{d['ifamp']['worst']:.1f}", f"{-d['ifamp']['margin_db']:+.1f}",
             f"+{d['ifamp']['uncertainty_db']:.1f}", f"vendor model {d['ifamp']['ltspice_worst']:.1f}"],
            ["ADC supply (U39 held 1.25 x beyond its curve)", f"{d['adc_supply']['typ']:.1f}", f"{d['adc_supply']['worst']:.1f}",
             f"{-d['adc_supply']['margin_db']:+.1f}", f"-{d['adc_supply']['uncertainty_db']:.1f}", f"last reading held {d['adc_supply']['worst_held']:.1f}"],
            ["Gain blocks U9, U13 (AM, at 40 dB isolation)", f"{d['gain_blocks']['typ']:.1f}", f"{d['gain_blocks']['worst']:.1f}", f"{-d['gain_blocks']['margin_db']:+.1f}",
             f"-{d['gain_blocks']['uncertainty_db']:.1f}", f"on the floor at {d['gain_blocks']['sensitivity_on_floor_db_per_v']:.2f} dB/V"]]
    write_csv("dd_post.csv", ["Row", "Typical (dBm)", "Worst (dBm)", "Over the floor (dB)", "Uncertainty (dB, + higher or - lower)", "Second figure (dBm)"], rows)
    rows = []
    for nm, k, lim in (("VCCAUX at U23 (1V8)", "ldo_u23", "at most"), ("U51 sense (1V8)", "sup_u51", "at least"), ("OVDD of U8 (3V3D)", "adc_ovdd", "at most")):
        r = d[k]
        dc = r.get("dc_worst_v", r.get("dc_low_v", r.get("dc_high_v")))
        rows.append([nm, f"{dc:.3f}", f"{r['step_v'] * 1e3:.1f}", f"{r['ripple_v'] * 1e6:.0f}", f"{r['total_v']:.3f}", f"{lim} {r['lim_v']:.3f}"])
    write_csv("dd_dc.csv", ["Pin", "DC worst (V)", "Load step (mV)", "Ripple (uV)", "Total (V)", "Limit (V)"], rows)


# --------------------------------------------------------------------------------------------- charts
def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=10)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(BUILD / name, dpi=170)
    plt.close(fig)


def write_csv(name, head, rows):
    with open(BUILD / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


PATHS = [("3V0", "VCO, LNAs and gain blocks (3V0)"), ("3V3A", "PLL and IF amplifier (3V3A)"), ("3V3D", "Clock (3V3D, FB1)"),
         ("ADC3V0", "ADC supply"), ("5V", "Mixer, PLL pump and PA (5 V)"), ("10V", "Tune-line amplifier (10 V)")]


def chart_paths():
    """The transfer impedance of each path to each tap, typical and worst, with the buck tone band."""
    p = R.J("paths.json")
    f = np.array(p["grid_hz"])
    fig, axs = plt.subplots(2, 3, figsize=(13.0, 6.2), sharex=True)
    cols = [NAVY, TEAL, RED, AMBER, GREEN, BLUE, GREY, "#8e44ad"]
    for ax, (k, title) in zip(axs.flat, PATHS):
        for j, (net, t) in enumerate(p["paths"][k]["taps"].items()):
            c = cols[j % len(cols)]
            lab = "/".join(t["refs"][:2])
            ax.plot(f / 1e6, t["tf_typ_db"], color=c, lw=1.4, label=lab)
            ax.plot(f / 1e6, t["tf_worst_db"], color=c, lw=1.0, ls="--")
        ax.axvspan(float(F["fsw_lo"]), float(F["fsw_hi"]), color=GREEN, alpha=0.15)
        ax.set_xscale("log")
        ax.set_xlim(0.001, 100)
        ax.set_title(title, fontsize=10, color=NAVY)
        ax.legend(fontsize=7.5, frameon=False, loc="best", ncol=2)
        style(ax)
    for ax in axs[1]:
        ax.set_xlabel("Frequency (MHz)", fontsize=10)
    for ax in axs[:, 0]:
        ax.set_ylabel("Pin ripple per ampere (dB ohm)", fontsize=8)
    save(fig, "m_paths.png")


def chart_sources():
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.2, 4.4), gridspec_kw={"width_ratios": [1.2, 1]})
    names = ["1V0", "3V8", "5V6"]
    x = np.arange(3)
    a.bar(x - 0.18, [float(F[f"pp_{n}_typ"]) for n in names], 0.36, color=NAVY, label="typical")
    a.bar(x + 0.18, [float(F[f"pp_{n}_w"]) for n in names], 0.36, color=RED, label="worst over tolerance and supply")
    a.set_xticks(x, ["1.0 V buck", "3.8 V buck", "5.6 V buck"], fontsize=10)
    a.set_ylabel("Ripple at the buck output, peak to peak (mV)", fontsize=10)
    a.legend(fontsize=9, frameon=False)
    style(a)
    b.bar([0 - 0.18, 0 + 0.18], [float(F["pp12_typ"]), float(F["pp12_w"])], 0.36, color=[NAVY, RED])
    b.set_xticks([0], ["12 V input, three bucks in phase\n(local capacitors only: a bound)"], fontsize=10)
    b.set_xlim(-0.8, 0.8)
    b.set_ylabel("Ripple at the 12 V input (mV peak to peak)", fontsize=10)
    style(b)
    save(fig, "m_sources.png")


def chart_effects():
    """The six effects against the reference floor: margin in dB for each case (negative: above the floor)."""
    names = [("tune", "Tune line (10 V to the amplifier)"), ("pa_step", "PA keying tone"), ("adc", "ADC supply"), ("ifamp", "IF amplifier supply"),
             ("vco", "VCO supply"), ("mixer", "Mixer pull-up rail")]
    fig, ax = plt.subplots(figsize=(11.5, 4.6))
    y = np.arange(len(names))
    for k, (c, col, lab) in enumerate((("typ", NAVY, "typical"), ("w", RED, "worst over tolerance and supply"), ("wt", AMBER, "worst with the local temperature"))):
        ax.barh(y + (k - 1) * 0.26, [float(F[f"{e}_m_{c}"]) for e, _ in names], 0.26, color=col, label=lab)
    ax.axvline(0, color="black", lw=1)
    ax.set_yticks(y, [n for _, n in names], fontsize=10)
    ax.invert_yaxis()
    ax.set_xlabel("Margin under the reference floor at the antenna port (dB); negative is above it", fontsize=10)
    ax.legend(fontsize=9, frameon=False, loc="lower right")
    style(ax)
    save(fig, "m_effects.png")


def chart_loadstep():
    fig, axs = plt.subplots(1, 4, figsize=(13.0, 4.4))
    nodes = [("rail", "U22 input (5V6)"), ("mixer", "Mixer U29 (5 V)"), ("pa", "PA U14 (5 V)"), ("vp", "PLL pump U1 (VP)")]
    for ax, (n, title) in zip(axs, nodes):
        rmin, rmax = float(F[f"{n}_rmin"]), float(F[f"{n}_rmax"])
        ax.axhspan(rmin, rmax, color=GREEN, alpha=0.15, label="recommended range")
        for k, (c, col, lab) in enumerate((("typ", NAVY, "typical"), ("w", RED, "worst"), ("wt", AMBER, "worst, local temperature"))):
            ax.plot([k, k], [float(F[f"{n}_lo_{c}"]), float(F[f"{n}_hi_{c}"])], color=col, lw=7, solid_capstyle="butt", label=lab)
        ax.set_xlim(-0.6, 2.6)
        ax.set_xticks([])
        ax.set_title(title, fontsize=10, color=NAVY)
        ax.set_ylim(min(rmin, 4.0) - 0.2 if n != "rail" else 4.9, max(rmax, 6.3) + 0.1 if n in ("rail",) else rmax + 0.55)
        style(ax)
    axs[0].set_ylabel("Voltage with the load step (V)", fontsize=10)
    axs[0].legend(fontsize=7.5, frameon=False, loc="lower left")
    save(fig, "m_loadstep.png")


def chart_options():
    o = R.J("options.json")
    fig, axs = plt.subplots(1, 3, figsize=(13.0, 4.3))
    cl = o["clock"]["variants"]
    sel = [v for v in cl if v["name"].startswith("RC") or "no bead" in v["name"]]
    a = axs[0]
    a.barh(range(len(sel)), [v["delta_db"]["ambient"] for v in sel], color=[RED if v["delta_db"]["ambient"] > 0 else GREEN for v in sel])
    a.set_yticks(range(len(sel)), [v["name"].replace("fed from 3V3A, ", "3V3A, ") for v in sel], fontsize=9)
    a.invert_yaxis()
    a.axvline(0, color="black", lw=0.8)
    a.set_xlabel("Clock supply ripple against the bead, worst (dB)", fontsize=9)
    style(a)
    b = axs[1]
    fb = o["fb4"]["variants"]
    zs = sorted(float(z) for z in fb[0]["peak_db_vs_zout"])
    for v, col in zip(fb, (NAVY, TEAL)):
        b.plot(range(len(zs)), [v["peak_db_vs_zout"][str(z) if str(z) in v["peak_db_vs_zout"] else f"{z:g}"] for z in zs], marker="o", color=col, label=v["mpn"])
    b.set_xticks(range(len(zs)), [f"{z:g}" for z in zs], fontsize=9)
    b.axhline(0, color="black", lw=0.8)
    b.set_xlabel("Regulator output resistance (ohm)", fontsize=9)
    b.set_ylabel("Bead and capacitor resonance peak (dB)", fontsize=9)
    b.legend(fontsize=8.5, frameon=False)
    style(b)
    c = axs[2]
    tv = o["tune"]["variants"]
    labs = ["TPS7A4901\n(as built)", "LP2985A-10"]
    c.bar([0, 1], [float(tv[0]["cases"]["ambient"]["margin_db"]), float(tv[1]["cases"]["ambient"]["margin_db"])], color=[NAVY, RED])
    c.set_xticks([0, 1], labs, fontsize=9)
    c.set_ylabel("Margin to the reference floor, worst (dB)", fontsize=9)
    c.axhline(0, color="black", lw=0.8)
    style(c)
    save(fig, "m_options.png")


def chart_system(marks, status, legend):
    """The supply tree of the record: the 12 V input and the three bucks, the seven regulators, every supply-sensitive load, and the
    worst case of each from the survey (survey.json) and the deep dives (deep_dives.json), with the bottom-line rows where the findings sit."""
    sv, dd = R.J("survey.json")["rows"], R.J("deep_dives.json")
    floor = dd["reference_floor_dbm"]

    def lvl(x, short=False):
        m = x - floor
        dist = f"{abs(m):.0f}" if abs(m) >= 1.0 else f"{abs(m):.1f}"
        return f"{x:.1f} dBm ({dist} dB {'above' if m > 0 else 'below'})" if short else f"{x:.1f} dBm, {dist} dB {'above' if m > 0 else 'below'} the floor"

    def uv(x):
        return f"{x:.2f}" if x < 1 else f"{x:.0f}" 
    t, tr = dd["tune"], dd["tune"]["trace_range"]
    u23, u51, ov = dd["ldo_u23"], dd["sup_u51"], dd["adc_ovdd"]
    # (row key, regulator group, what is supplied, the worst case of the record)
    rows = [("tune", "U21", "Tune-line amplifier U7 (VCO tune pin)", f"{lvl(t['worst'])}; {tr['lo_dbm']:.1f} to {tr['hi_dbm']:.1f} dBm over the trace"),
            ("vco", "U20", "VCO U10 (bead FB3)", lvl(sv["vco"]["worst"])),
            ("gainblocks", "U20", "Gain blocks U9, U13 (FB5, FB7)", lvl(dd["gain_blocks"]["worst"]) + " (at the floor)"),
            ("lnas", "U20", "LNAs U11, U16 (FB6, FB8)", lvl(sv["lnas"]["worst"])),
            ("pll_avdd", "U24", "PLL U1 analog and digital supply", f"not checked yet: {uv(sv['pll_avdd']['worst'])} uV at the pins, to ana-06"),
            ("ifamp", "U24", "IF amplifier U45", lvl(dd["ifamp"]["worst"]) + " (at the floor)"),
            ("clock", "U25", "TCXO Y2 and buffer U6 (FB1)", f"not checked yet: {uv(sv['clock']['worst'])} uV at the pins, to ana-06"),
            ("ovdd", "U25", "OVDD of converter U8; USB PHY U33", f"OVDD {ov['total_v']:.3f} V, {ov['margin_v'] * 1e3:.0f} mV under its {ov['lim_v']:.1f} V maximum"),
            ("adc", "U39", "Converter U8 supply", lvl(dd["adc_supply"]["worst"]) + " (at the floor)"),
            ("u23", "U23", "FPGA VCCAUX, supervisor U51", f"VCCAUX {u23['total_v']:.3f} V, {(u23['total_v'] - u23['lim_v']) * 1e3:.0f} mV over {u23['lim_v']:.2f} V; "
                                                          f"U51 {u51['margin_v'] * 1e3:.0f} mV over its threshold"),
            ("vp", "U22", "PLL charge-pump supply VP (FB2)", f"not checked yet: {uv(sv['pll_vp']['worst'])} uV at the pin, to ana-06"),
            ("mixer", "U22", "Mixer U29 (FB13): pull-ups and gain", f"pull-up ripple {lvl(sv['mixer_pullups']['worst'], True)}; gain change {sv['mixer_am']['worst']:.0f} dBm"),
            ("pa", "U22", "PA U14 (FB4); the keying step", f"supply {lvl(sv['pa_supply']['worst'], True)}; keying tone {lvl(dd['pa_step']['worst'], True)}"),
            ("vccint", "U17", "FPGA VCCINT, supervisor U50", f"{sv['buck_1v0']['worst']:.2f} mV ripple against {sv['buck_1v0']['lim']:.0f} mV room")]
    fig, ax = plt.subplots(figsize=(13.0, 6.4))
    ax.set_xlim(0, 13)
    ax.set_ylim(-1.5, 6.55)
    ax.axis("off")
    n = len(rows)
    ys = {r[0]: 5.7 - i * 0.40 for i, r in enumerate(rows)}

    def box(x, y, w, h, title, sub, fs=8.6):
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.06", fc="#f4f6fa", ec=NAVY, lw=1.2))
        if sub:
            ax.text(x, y + 0.075, title, ha="center", va="center", fontsize=fs, weight="bold", color=NAVY)
            ax.text(x, y - 0.12, sub, ha="center", va="center", fontsize=fs - 1.0, color="#333333")
        else:
            ax.text(x, y, title, ha="center", va="center", fontsize=fs, weight="bold", color=NAVY)

    def arrow(x0, y0, x1, y1):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", color="#555555", lw=0.8, shrinkA=0, shrinkB=0))

    def mark(key, x, y):
        for k, nr in enumerate(marks.get(key, [])):
            cx = x - 0.2 * k
            ax.add_patch(Circle((cx, y), 0.125, color=STATUS_COL[status[nr]], zorder=5))
            ax.text(cx, y, str(nr), ha="center", va="center", fontsize=7.5, color="white", weight="bold", zorder=6)
    # regulators, each centred on its loads
    groups = {}
    for key, g, *_ in rows:
        groups.setdefault(g, []).append(ys[key])
    regs = {"U21": ("U21 TPS7A4901", "10 V"), "U20": ("U20 LP5907", "3V0"), "U24": ("U24 LD39200", "3V3A"), "U25": ("U25 LD39200", "3V3D"),
            "U39": ("U39 LP5907", "ADC 3V0"), "U23": ("U23 LD39200", "1V8"), "U22": ("U22 LD39200", "5 V"), "U17": ("U17 buck", "1.0 V")}
    rx, ry = 4.05, {}
    for g, yl in groups.items():
        y = sum(yl) / len(yl)
        ry[g] = y
        box(rx, y, 1.75, 0.37, regs[g][0], regs[g][1] + (" (from U18)" if g in ("U20", "U24", "U25", "U39", "U23") else (" (from U19)" if g == "U22" else (" (from 12 V)" if g == "U21" else ""))), fs=8.2)
    # sources
    sx = 1.15
    src = {"12": (ry["U21"], "12 V input", f"{R.J('survey.json')['rows']['node_12v']['worst']:.0f} mV p-p at U21 (31's case 2)"),
           "U18": (sum(ry[g] for g in ("U20", "U24", "U25", "U39", "U23")) / 5, "U18 3.8 V buck", f"{sv['buck_3v8']['worst']:.2f} mV p-p"),
           "U19": (ry["U22"], "U19 5.6 V buck", f"{sv['buck_5v6']['worst']:.2f} mV p-p"),
           "U17": (ry["U17"] - 0.0, "U17 1.0 V buck", f"{sv['buck_1v0']['worst']:.2f} mV p-p")}
    for k, (y, ttl, sub) in src.items():
        box(sx, y, 2.0, 0.62, ttl, sub, fs=8.4)
    arrow(sx + 1.0, src["12"][0], rx - 0.875, ry["U21"])
    for g in ("U20", "U24", "U25", "U39", "U23"):
        arrow(sx + 1.0, src["U18"][0], rx - 0.875, ry[g])
    arrow(sx + 1.0, src["U19"][0], rx - 0.875, ry["U22"])
    arrow(sx + 1.0, src["U17"][0], rx - 0.875, ry["U17"])
    # loads and the record
    lx = 7.45
    for key, g, what, res in rows:
        y = ys[key]
        arrow(rx + 0.875, ry[g], lx - 1.725, y)
        box(lx, y, 3.45, 0.31, what, "", fs=7.6)
        ax.text(lx + 1.95, y, res, fontsize=7.6, va="center", color="#222222")
        mark(key, lx + 1.78, y)
    ax.text(0.1, 6.4, "Supply paths of the 2-RX board: worst case of the record, against the reference floor of %.1f dBm at the antenna port" % floor,
            fontsize=10, weight="bold", color=NAVY)
    for i, (nr, text) in enumerate(legend):
        cx = 0.3 + (i % 3) * 4.3
        cy = -0.55 - (i // 3) * 0.4
        ax.add_patch(Circle((cx, cy), 0.12, color=STATUS_COL[status[nr]]))
        ax.text(cx, cy, str(nr), ha="center", va="center", fontsize=8, color="white", weight="bold")
        ax.text(cx + 0.25, cy, text, va="center", fontsize=9, color="#333333")
    fig.tight_layout(pad=0.2)
    fig.savefig(BUILD / "supply_tree.png", dpi=170)
    plt.close(fig)


# --------------------------------------------------------------------------------------------- calculation diagrams
def diagrams():
    block_diagram(BUILD / "m_calc_sources.png", [
        ("Inputs", ["Output and input capacitors of the three bucks at their derated value (netlist, vendor curve), their series resistance bound",
                    f"Inductor 20 % tolerance, switching frequency {F['fsw_lo']} to {F['fsw_hi']} MHz (datasheet), 12 V input of 11.4 to 12.6 V",
                    "Minimum on-time of the 1.0 V buck for the fold-back case"]),
        ("Calculation", ["Inductor ripple current through the capacitor impedance at each harmonic",
                         "Fold-back: the buck skips pulses when the on-time would be under its minimum",
                         f"Three input tones in phase at the 12 V rail ({F['pp12_w']} mV worst; the converters' local capacitors alone, a bound)"]),
        ("Values used", [f"3.8 V buck {F['pp_3V8_typ']} mV typical, {F['pp_3V8_w']} mV worst peak to peak",
                         f"5.6 V buck {F['pp_5V6_typ']} / {F['pp_5V6_w']} mV; 1.0 V buck {F['pp_1V0_typ']} / {F['pp_1V0_w']} mV",
                         f"Fold-back of the 1.0 V buck moves its tone to {F['fold_f_lo']} to {F['fold_f_hi']} MHz"])])
    block_diagram(BUILD / "m_calc_paths.png", [
        ("Inputs", ["Regulator rejection and output impedance from the datasheet curves; capacitors derated by the vendor curve with ESR and ESL",
                    "Vendor models of the beads (small signal), scaled over their spread",
                    "Every tolerance corner of every capacitor and bead, solved at each tone"]),
        ("Calculation", ["Nodal solve of the netlist's network from the regulator pin to each load pin at every tone and harmonic",
                         "A second solve in LTspice of the same circuit (netlist and schematic committed)",
                         "Resonance of each bead with the capacitors behind it"]),
        ("Values used", [f"{F['ncorner_total']} corners over six paths",
                         f"FB4: peak {F['fb4_peak']} dB at {F['fb4_f']} kHz; in the tone band {F['fb4_band']} dB",
                         f"Tone at the tune-line amplifier {F['tune_v_mv']} mV worst"])])
    block_diagram(BUILD / "m_calc_effects.png", [
        ("Inputs", [f"VCO pushing {F['push']} MHz per volt (worst taken twice), tuning gain {F['kv_typ']} to {F['kv_w']} MHz per volt",
                    "Supply rejection of the tune-line amplifier, the IF amplifier and the mixer pull-ups from their sheets (graph readings)",
                    "The IF gain of the IF chain analysis to the ADC; TX leakage as the carrier of the sidebands"]),
        ("Calculation", ["Ripple at each pin through its sensitivity to a frequency or amplitude modulation, to a level at the antenna port",
                         f"Compared with the reference floor: thermal density, the noise figure of {F['nf_ref']} dB and the {F['ramp_us']} microsecond ramp",
                         "The worst of the typical and the worst corner per tone"]),
        ("Values used", [f"Tune line {F['tune_dbm_w']} dBm worst, {F['tune_dbm_typ']} dBm typical",
                         f"ADC supply {F['adc_dbm_w']} dBm worst with {F['adc_credit']} dB credited",
                         f"IF amplifier supply {F['ifamp_dbm_w']} dBm worst; floor {F['floor']} dBm"])])
    block_diagram(BUILD / "m_calc_loadstep.png", [
        ("Inputs", [f"PA current {F['pa_i_typ']} A typical, {F['pa_i_max']} A maximum, keyed {F['pa_ton']} microseconds on and {F['pa_toff']} off ({F['pa_f0']} kHz)",
                    "5V6 buck as an averaged lag from its datasheet rule, U22 by its load-transient figure, beads from vendor models",
                    f"Edge of {F['pa_edge']} ns assumed, sensitivity at 1 and 4 microseconds"]),
        ("Calculation", [f"Transient solve over {F['ls_ncorner']} corners, excursions against the periodic average",
                         "Static corners of the power analysis added to the dynamic excursion, worst to worst",
                         "Harmonics of the keying rate in the IF band through the IF model"]),
        ("Values used", [f"U22 input up to {F['rail_hi_w']} V against {F['rail_rmax']} V",
                         f"PA supply {F['pa_lo_w']} to {F['pa_hi_w']} V; mixer {F['mixer_lo_w']} to {F['mixer_hi_w']} V",
                         f"Tone {F['pa_step_dbfs_w']} dBFS at {F['pa_f_w_khz']} kHz"])])
    block_diagram(BUILD / "m_calc_options.png", [
        ("Inputs", ["The path model of the same netlist with one part replaced in memory", "The clock supply, FB4 and the 10 V regulator options of the directive"]),
        ("Variants", ["Clock: second source, no bead, resistors of 1 to 22 ohm in place of the bead",
                      "FB4: the part the schematic names against the part fitted", "10 V: the LP2985A-10 against the TPS7A4901"]),
        ("Deltas against the as-built row", [f"Resistor of 22 ohm: {F['clk_rc22_db']} dB at the clock, {F['clk_rc22_drop']} mV of drop",
                                             f"Swap of FB4: PA supply top {F['fb4_pg_hi']} V against {F['fb4_kg_hi']} V",
                                             f"LP2985A-10: tune-line ripple {F['lp_delta']} dB worse"])])


# --------------------------------------------------------------------------------------------- tables
def tables():
    cp, p, ls, op = (R.J(n) for n in ("compare.json", "paths.json", "loadstep.json", "options.json"))
    rows = []
    for r in cp["rows"]:
        rows.append([r["text"], CASE_LABEL[r["case"]], f"{r['f_hz'] / 1e6:.2f}", f"{r['level_dbfs']:.1f}", f"{r['level_dbm']:.1f}", f"{r['margin_db']:+.1f}"])
    write_csv("effects.csv", ["Effect", "Case", "Tone (MHz)", "Level (dBFS)", "At the antenna port (dBm)", "Margin under the floor (dB)"], rows)
    rows = []
    for k, pa in p["paths"].items():
        for net, t in pa["taps"].items():
            c = t["cases"]
            rows.append([k, ", ".join(t["refs"][:3]), f"{c['typ']['level_v'] * 1e6:.3g}", f"{c['ambient']['level_v'] * 1e6:.3g}", f"{c['local_worst']['level_v'] * 1e6:.3g}"])
    write_csv("taps.csv", ["Path", "Parts at the tap", "Typical (uV)", "Worst (uV)", "Worst, local temperature (uV)"], rows)
    rows = []
    for n, nm in (("rail", "U22 input"), ("mixer", "Mixer U29"), ("pa", "PA U14"), ("vp", "PLL pump U1")):
        d = ls["nodes"][n]
        for c, ck in CASES.items():
            x = d["cases"][ck]
            rows.append([nm, ck.replace("ambient", "worst").replace("local_worst", "worst, local temperature").replace("typ", "typical"), f"{x['low_v']:.2f}", f"{x['high_v']:.2f}",
                         f"{d['rec_min_v']:.2f} to {d['rec_max_v']:.2f}", f"{x['margin_low_v'] * 1e3:+.0f}", f"{x['margin_high_v'] * 1e3:+.0f}"])
    write_csv("loadstep.csv", ["Node", "Case", "Low (V)", "High (V)", "Recommended (V)", "Margin low (mV)", "Margin high (mV)"], rows)
    rows = []
    for v in op["clock"]["variants"]:
        rows.append([v["name"], f"{v['cases']['ambient']['level_v'] * 1e6:.2f}", f"{v['delta_db']['ambient']:+.1f}",
                     "" if v["dc_drop_v"] is None else f"{v['dc_drop_v'] * 1e3:.0f}"])
    write_csv("clock.csv", ["Variant", "Ripple at the clock pins, worst (uV)", "Against the bead (dB)", "DC drop at the maximum current (mV)"], rows)
    rows = []
    for k, pa in p["paths"].items():
        for r in pa["resonance"]:
            rows.append([k, r["bead"], r["mpn"], f"{r['peak_gain_db']:.1f}", f"{r['f_peak_hz'] / 1e3:.0f}", f"{r['band_peak_db']:.1f}"])
    write_csv("beads.csv", ["Path", "Bead", "Model", "Resonance peak (dB)", "At (kHz)", "In the tone band (dB)"], rows)


# --------------------------------------------------------------------------------------------- the deck
CHECK_MARKS = {"tune": ["tune"], "vco": ["vco"], "gainblocks": ["gainblocks"], "lnas": ["lnas"], "pll_avdd": ["pllavdd"], "ifamp": ["ifamp"],
               "clock": ["clock"], "ovdd": ["ovdd"], "adc": ["adc"], "u23": ["u23", "u51"], "vp": ["pllvp"], "mixer": ["mixer", "mixeram"],
               "pa": ["pasupply", "patone", "u22top", "fb4"], "vccint": ["buck1v0"]}
LEGEND = [("tune", "Tune-line ripple"), ("patone", "PA keying tone"), ("u22top", "Supply excursions at the PA step"), ("u23", "VCCAUX set point"),
          ("u51", "U51 sense level"), ("ovdd", "OVDD of the converter"), ("clock", "Clock supply"), ("pllavdd", "PLL supplies"), ("pllvp", "PLL pump supply")]


def system_hook(rows: dict, status: dict) -> None:
    legend, seen = [], set()
    for cid, text in LEGEND:
        n = rows[cid]
        if n not in seen:
            seen.add(n)
            legend.append((n, text))
    chart_system({part: sorted({rows[c] for c in ids}) for part, ids in CHECK_MARKS.items()}, status, legend)


def main():
    BUILD.mkdir(exist_ok=True)
    facts()
    deep_facts()
    chart_tuneline()
    chart_trace()
    deep_tables()
    chart_paths(), chart_sources(), chart_effects(), chart_loadstep(), chart_options()
    tables()
    diagrams()
    import coverage                                                     # tools/coverage.py: the survey (coverage.yaml)
    for k, v in coverage.for_writeup(HERE, {k: str(v) for k, v in F.items()}).items():   # survey facts, build/coverage*.csv
        F[k] = R.D(k, v, "a count of the survey (tools/coverage.py facts)", "coverage.yaml")
    R.write_sources(BUILD / "facts_sources.csv")
    (BUILD / "facts.json").write_text(json.dumps({k: str(v) for k, v in F.items()}, indent=1))
    try:
        deck, builder = deckkit.write_deck(HERE, hooks={"system": system_hook})
    except deckkit.DeckError as e:
        raise SystemExit(f"35_supply_noise: review.yaml: {e}")
    F["n_slides"] = str(len(deck["slides"]))
    (BUILD / "facts.json").write_text(json.dumps({k: str(v) for k, v in F.items()}, indent=1))
    print(f"35_supply_noise: {len(deck['slides'])} slides, {len(F)} facts; build/sources.csv")


if __name__ == "__main__":
    main()
