"""Facts, tables, charts and deck.yaml of the RF chain report (ana-03 step 7).

Run by tools/build_report.py with this folder as the working directory. Reads the committed results of the models (tx.json,
overload.json, rx_path.json, splitter.json, coupler.json, level_plan.json, passives.json, stages.csv, levels.csv) through
rfdata.py, the findings register and the requirements, and writes:

    build/facts.json            the numbers of writeup.md ({{fact:NAME}}), each rounded to what its uncertainty allows
    build/facts_sources.csv     every fact to its data file, key, model and model line (rfdata.write_sources)
    build/uncertainty.json      the facts that are levels, with the uncertainty that sets their rounding (tests/test_rf_report.py)
    build/*.png, build/*.csv    the charts, schematic crops, board pictures and tables of the deck and the report
    build/sources.csv           every number of every slide to its data key, model line and inputs (written by tools/deckkit.py)
    deck.yaml                   the deck, built by tools/deckkit.py from review.yaml (edit that file, never deck.yaml)

Nothing here computes a result of the analysis: every number is read from the files of the models (rebuilt by
`./run --native python3 analysis/33_rf_chain/run.py`); the deck's words are in review.yaml, the report's in writeup.md.
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
import types
from pathlib import Path

import matplotlib
import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BUILD = HERE / "build"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tools"))
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch  # noqa: E402

import deckkit  # noqa: E402  (tools/deckkit.py: deck.yaml and build/sources.csv from review.yaml)
import methods  # noqa: E402  (the method pictures and calculation diagrams)
import rfdata as R  # noqa: E402  (the stored results and the fact recorder)

NAVY, TEAL, RED, AMBER, GREEN, GREY, BLUE = "#012169", "#007a87", "#c0392b", "#f9a825", "#2e7d32", "#7f8c8d", "#1f5fbf"
MEETS, MARGINAL, GAP, NOTYET, DECIDE, INFO = "Meets", "Marginal", "Gap", "Not checked yet", "Decision needed", "Information"
UNSETTLED = "Unsettled: PA compresses first"     # a table cell for a linear level past the PA's 1 dB point (not a deck status)
STATUS_COL = {MEETS: GREEN, MARGINAL: AMBER, GAP: RED, NOTYET: GREY, DECIDE: BLUE, INFO: GREY}
TEMPLATE = "reports/templates/CPSL@Duke_Template.pptx"



# --------------------------------------------------------------------------------------------- the data
TXJ, OVJ, RXJ, SPJ, CPJ, LPJ, PSJ = (R.J(n) for n in ("tx.json", "overload.json", "rx_path.json", "splitter.json", "coupler.json",
                                                      "level_plan.json", "passives.json"))
LP = LPJ["boards"]["2rx"]
ST = R.stages()
F = R.F
UNC: dict[str, float] = {}


def lv(scenario):
    return R.levels(scenario)


def decimals_for(unc: float) -> int:
    """Decimal places a level may carry when its uncertainty is `unc` dB: the place of the uncertainty's first significant digit
    (0.55 dB -> 1 decimal; 1.1 dB -> 0 decimals)."""
    return max(0, -int(math.floor(math.log10(abs(unc))))) if unc else 1


def L(name, file, path, unc, scale=1.0, neg=False):
    """A level or margin in dB or dBm, rounded to what its uncertainty `unc` (dB) allows, recorded with that uncertainty."""
    UNC[name] = float(unc)
    return R.V(name, file, path, "{:.%df}" % decimals_for(unc), scale, neg)


def ISO(file, name, path):
    """An isolation or a margin of the overload model: whole dB, as overload.json's uncertainty basis states (+-0.5 dB readings)."""
    UNC[name] = U_OV
    return R.V(name, file, path, "{:.0f}")


def g(x, nd=1):
    return f"{float(x):.{nd}f}"


# uncertainties (dB) that set the rounding of each family of levels, each read from its model
U_TX = TXJ["uncertainty"]["rss_db"]                                   # source disagreements of the TX cascade, in quadrature
U_OV = OVJ["inputs"]["uncertainty_db"]                                # the gain block's graph readings (overload)
U_CPL = CPJ["uncertainty"]["mesh_spread_coupling_db_5p8"]             # mesh spread of the field solve
U_DIR = CPJ["uncertainty"]["mesh_spread_directivity_db_5p8"]          # mesh spread of Z1's directivity (and so of its isolation)
U_LO = math.hypot(U_TX, U_CPL)                                        # LO = TX path to the PA output + Z1 coupling
U_RX = 0.5                                                            # receive gains and noise figures: graph readings of +-0.2 to 0.5 dB (stages.csv)


def facts():
    t = "tx.json"
    R.V("t_cold", t, ("inputs", "ambient_cold_c"), "{:.0f}")
    R.V("t_hot", t, ("inputs", "ambient_hot_c"), "{:.0f}")
    R.V("tx_clamp", t, ("inputs", "pa_local_clamped_c"), "{:.0f}")
    R.V("tx_req", t, ("inputs", "requirement_dbm"))
    R.V("tx_unc", t, ("uncertainty", "rss_db"), "{:.1f}")
    for k, c in (("tx_typ", "typ"), ("tx_min25", "min_25"), ("tx_max25", "max_25"), ("tx_tol_low", "tol_low"), ("tx_temp_low", "temp_low"),
                 ("tx_tol_high", "tol_high")):
        L(k, t, ("judged", c, "sma_dbm"), U_TX)
    L("tx_margin_typ", t, ("judged", "typ", "margin_db"), U_TX)
    L("tx_margin_hot", t, ("judged", "temp_low", "margin_db"), U_TX, neg=True)
    L("tx_margin_min25", t, ("judged", "min_25", "margin_db"), U_TX, neg=True)
    # the three cases of the audit rule: every extreme at once (datasheet corner, temperature, the splitter bound of R5)
    for k, c in (("tx_bound_min25", "bound_min_25"), ("tx_bound_tol_low", "bound_tol_low"), ("tx_bound_temp_low", "bound_temp_low")):
        L(k, t, ("judged", c, "sma_dbm"), U_TX)
    # the bound's high end: a linear level past the PA's 1 dB point (status unsettled), with the level at the PA's 1 dB output point
    bth = TXJ["judged"]["bound_tol_high"]
    L("tx_bound_high_lin", t, ("judged", "bound_tol_high", "sma_dbm"), U_TX)
    R.D("tx_bound_high_past", g(bth.get("pa_past_p1db_db", 0.0)), "judged.bound_tol_high.pa_past_p1db_db", t)
    if bth.get("linear_overstated"):
        R.D("tx_at_pa_p1db_lo", g(bth["sma_at_pa_op1db_dbm"][0]), "judged.bound_tol_high.sma_at_pa_op1db_dbm[0]", t)
        R.D("tx_at_pa_p1db_hi", g(bth["sma_at_pa_op1db_dbm"][1]), "judged.bound_tol_high.sma_at_pa_op1db_dbm[1]", t)
    L("tx_worst_amb", t, ("three_cases", "worst_ambient", "sma_dbm"), U_TX)
    L("tx_worst", t, ("three_cases", "worst_local", "sma_dbm"), U_TX)
    L("tx_margin_worst_amb", t, ("three_cases", "worst_ambient", "margin_db"), U_TX, neg=True)
    L("tx_margin_worst", t, ("three_cases", "worst_local", "margin_db"), U_TX, neg=True)
    R.V("tx_max_w", t, ("cases", "tol_high", "sma_w"), "{:.1f}")
    L("tx_s2p", t, ("variants", "pa_s2p_gain", "sma_dbm"), U_TX)
    L("tx_graph", t, ("variants", "pa_graph_gain", "sma_dbm"), U_TX)
    L("tx_z1", t, ("variants", "z1_openems", "sma_dbm"), U_TX)
    R.V("pa_gain_typ", t, ("cases", "typ", "pa_gain_db"), "{:.1f}")
    R.V("pa_gain_hot", t, ("cases", "temp_low", "pa_gain_db"), "{:.1f}")          # the minimum unit at the clamped local temperature
    R.V("pa_gain_min", t, ("cases", "min_25", "pa_gain_db"), "{:.1f}")
    R.V("pa_gain_graph", t, ("variants", "pa_graph_gain", "pa_gain_db"), "{:.1f}")  # the datasheet's typical curve at 25 C
    d_hot = TXJ["cases"]["temp_low"]["pa_gain_db"] - TXJ["cases"]["min_25"]["pa_gain_db"]
    R.D("pa_gain_curve_hot", g(TXJ["variants"]["pa_graph_gain"]["pa_gain_db"] + d_hot),
        "variants.pa_graph_gain.pa_gain_db + (cases.temp_low - cases.min_25).pa_gain_db: the typical curve at the clamped local temperature", t)
    # the PA input at its worst case: the highest over every case, the splitter bound included (the input is ahead of the PA, so the
    # linear cascade holds there even where the PA itself compresses)
    all_tx = {**TXJ["cases"], **TXJ["bound_cases"]}
    pa_hi = max(all_tx, key=lambda k: all_tx[k]["pa_in_dbm"])
    UNC.update(pa_in_worst=U_TX, pa_abs_margin=U_TX)
    R.D("pa_in_worst", f"{all_tx[pa_hi]['pa_in_dbm']:+.1f}", f"highest pa_in_dbm over cases and bound_cases ({pa_hi})", t)
    R.D("pa_abs_margin", g(min(c["pa_margin_abs_in_db"] for c in all_tx.values())), "lowest PA input margin to +5 dBm over cases and bound_cases", t)
    R.V("h2_dbc", t, ("harmonics", "h2", "ceiling_dbc"), "{:.0f}")
    R.V("h3_dbc", t, ("harmonics", "h3", "ceiling_dbc"), "{:.0f}")
    R.V("h2_vco", t, ("harmonics", "h2", "vco_harmonic_dbc"), "{:.0f}")
    R.V("h3_vco", t, ("harmonics", "h3", "vco_harmonic_dbc"), "{:.0f}")
    R.V("filter_budget", t, ("filter", "loss_budget_db"), "{:.1f}")
    # the level model: LO and PLL input (level_plan.json), the TX corners of the level model
    lpf = "level_plan.json"
    b = ("boards", "2rx")
    for k, c in (("lp_tx_typ", "typ_sma_dbm"), ("lp_tx_low", "low_sma_dbm"), ("lp_tx_high", "high_sma_dbm"), ("lp_tx_bound_low", "bound_low_sma_dbm"),
                 ("lp_tx_bound_high", "bound_high_sma_dbm")):
        L(k, lpf, b + ("tx", c), U_TX)
    bound_keys = tuple(("bound_" + c, "bound_" + c) for c in ("low", "low_hot", "low_local", "high", "high_cold"))
    for k, c in (("lo_typ", "typ"), ("lo_low", "low"), ("lo_low_hot", "low_hot"), ("lo_low_local", "low_local"), ("lo_high", "high"),
                 ("lo_high_cold", "high_cold"), *(("lo_" + a, c_) for a, c_ in bound_keys)):
        L(k, lpf, b + ("lo", "on", c, "p_mixer_pins_dbm"), U_LO)
        L(k + "_margin", lpf, b + ("lo", "on", c, "margin_db"), U_LO)
    for fam, node, unc in (("lo", "lo", U_LO), ("rfin", "pll", U_LO)):
        for k, case in (("worst_amb", "worst_ambient"), ("worst", "worst_local")):
            L(f"{fam}_{k}", lpf, b + (node, "three_cases", case, "value_dbm"), unc)
            L(f"{fam}_{k}_margin", lpf, b + (node, "three_cases", case, "margin_db"), unc)
    L("lo_off", lpf, b + ("lo", "off", "p_mixer_pins_dbm"), U_LO)
    R.V("lo_min", lpf, b + ("lo", "limits", "min_dbm"), "{:.0f}")
    R.V("lo_max", lpf, b + ("lo", "limits", "max_dbm"), "{:.0f}")
    L("lo_15db_typ", "overload.json", ("lo", "assumed_15db", "on_typ", "pins_dbm"), U_LO)
    for k, c in (("rfin_typ", "typ"), ("rfin_low", "low"), ("rfin_low_hot", "low_hot"), ("rfin_low_local", "low_local"), ("rfin_high", "high"),
                 ("rfin_high_cold", "high_cold"), *(("rfin_" + a, c_) for a, c_ in bound_keys)):
        L(k, lpf, b + ("pll", "corners", c, "rfin_dbm"), U_LO)
        L(k + "_margin", lpf, b + ("pll", "corners", c, "margin_db"), U_LO)
    # the PLL input's verdict at the worst case, in words, with its uncertainty: a crossing smaller than the uncertainty is said so
    wm = LP["pll"]["three_cases"]["worst_local"]["margin_db"]
    R.D("rfin_worst_verdict", verdict_words(wm, U_LO), "pll.three_cases.worst_local.margin_db against the LO-path uncertainty", lpf)
    lm = LP["lo"]["three_cases"]["worst_local"]["margin_db"]
    R.D("lo_worst_verdict", verdict_words(lm, U_LO), "lo.three_cases.worst_local.margin_db against the LO-path uncertainty", lpf)
    # the LO's high end with the bound: a linear figure with the PA past its 1 dB point, so the PA's saturated power caps it (not "over the maximum")
    hc = LP["lo"]["on"]["bound_high_cold"]
    mh = hc["margin_high_db"]
    lin = f"{abs(mh):.{decimals_for(U_LO)}f} dB " + ("inside" if mh >= 0 else "over") + " the maximum"
    if hc.get("linear_overstated"):
        R.D("lo_pa_past", g(hc["pa_past_p1db_db"]), "lo.on.bound_high_cold.pa_past_p1db_db", lpf)
        R.D("lo_at_pa_p1db_lo", g(hc["p_mixer_pins_at_pa_op1db_dbm"][0]), "lo.on.bound_high_cold.p_mixer_pins_at_pa_op1db_dbm[0] (PA at its minimum 1 dB point)", lpf)
        R.D("lo_at_pa_p1db_hi", g(hc["p_mixer_pins_at_pa_op1db_dbm"][1]), "lo.on.bound_high_cold.p_mixer_pins_at_pa_op1db_dbm[1] (PA at its typical 1 dB point)", lpf)
        words = (f"a linear figure {lin}, but the PA is {g(hc['pa_past_p1db_db'])} dB past its 1 dB point and compresses first (with the PA at its 1 dB "
                 f"output point the LO is {F['lo_at_pa_p1db_lo']} to {F['lo_at_pa_p1db_hi']} dBm); unsettled until the PA's saturated power or the bench gives it")
    else:
        words = lin + (", within the uncertainty" if abs(mh) < U_LO else "")
    R.D("lo_high_label", "linear, but the PA compresses first" if hc.get("linear_overstated") else "with the PA linear",
        "lo.on.bound_high_cold.linear_overstated", lpf)
    R.D("lo_high_words", words, "lo.on.bound_high_cold (margin_high_db, linear_overstated, pa_past_p1db_db) against the LO-path uncertainty", lpf)
    R.D("lo_unc", g(U_LO),"the LO-path uncertainty (TX cascade and Z1 mesh spread in quadrature), dB", lpf)
    R.V("rfin_min", lpf, b + ("pll", "limits", "min_dbm"), "{:.0f}")
    R.V("rfin_max", lpf, b + ("pll", "limits", "max_dbm"), "{:.0f}")
    L("rfin_term_typ", lpf, b + ("pll", "termination_option", "corners", "typ", "rfin_dbm"), U_LO)
    R.V("term_drive_db", lpf, b + ("pll", "termination_option", "drive_penalty_db"), "{:.1f}")
    # the splitter
    s = "splitter.json"
    R.V("split_typ", s, ("typical", "tx_db"), "{:.2f}")
    R.V("split_tx_lo", s, ("tx", "min_db"), "{:.1f}")
    R.V("split_tx_hi", s, ("tx", "max_db"), "{:+.1f}")
    R.V("split_pll_lo", s, ("pll", "min_db"), "{:.1f}")
    R.V("split_pll_hi", s, ("pll", "max_db"), "{:.1f}")
    R.D("split_spread", g(SPJ["tx"]["max_db"] - SPJ["tx"]["min_db"], 0), "TX arm maximum - minimum", s)
    term = {(r["pin_min_ohm"], r["termination"]): r for r in SPJ["termination"]}
    R.D("term_spread_100", g(term[(100.0, "51 ohm shunt")]["spread_db"]), "termination[pin 100 ohm, 51 ohm shunt].spread_db", s)
    R.D("bare_spread_100", g(term[(100.0, "none")]["spread_db"]), "termination[pin 100 ohm, none].spread_db", s)
    R.V("gamma_load", s, ("inputs", "gamma_load"), "{:g}")
    # the coupler
    c = "coupler.json"
    hc = CPJ["headline_case"]
    L("z1_cpl", c, ("cases", hc, "spots", "5.80", "coupling_db"), U_CPL)
    R.V("z1_band_lo", c, ("cases", hc, "coupling_band_5p6_5p9_db", 0), "{:.1f}")
    R.V("z1_band_hi", c, ("cases", hc, "coupling_band_5p6_5p9_db", 1), "{:.1f}")
    R.V("z1_mesh", c, ("uncertainty", "mesh_spread_coupling_db_5p8"), "{:.1f}")
    R.V("z1_mask_spread", c, ("uncertainty", "mask_spread_coupling_db_5p8"), "{:.1f}")
    L("z1_mask_thick", c, ("cases", "mask_thick", "spots", "5.80", "coupling_db"), U_CPL)
    L("z1_mask_thin", c, ("cases", "mask_thin", "spots", "5.80", "coupling_db"), U_CPL)
    R.V("z1_dir", c, ("cases", hc, "spots", "5.80", "directivity_db"), "{:.0f}")
    R.V("z1_dir_mask", c, ("cases", "mask_thick", "spots", "5.80", "directivity_db"), "{:.0f}")
    R.V("z1_through", c, ("cases", hc, "spots", "5.80", "through_loss_db"), "{:.1f}")
    R.V("z1_nominal", c, ("nominal_coupling_db",), "{:.0f}")
    R.V("z1_drop", c, ("lo_drop_from_pa_output_db", "5.80"), "{:.0f}")
    R.V("lo_route", c, ("lo_path", "total_db"), "{:.1f}")
    R.V("line_loss", c, ("line_loss", "db"), "{:.2f}")
    # Z1's coupled port with its line loss (stage table): typical and the range over mesh, mask and band, rounded to the mesh spread
    for k, col in (("z1_cpl_stage", "gain_db"), ("z1_cpl_stage_lo", "gain_min_db"), ("z1_cpl_stage_hi", "gain_max_db")):
        UNC[k] = U_CPL
        R.D(k, g(ST["coupler_cpl"][col], decimals_for(U_CPL)), f"stages.csv coupler_cpl {col}, to the coupler's mesh spread", "stages.csv")
    R.D("z1_vs_name", g(CPJ["lo_drop_from_pa_output_db"]["5.80"] - CPJ["nominal_coupling_db"], 0), "LO drop at 5.8 GHz - nominal coupling", c)
    # the receive path
    rp = "rx_path.json"
    p = RXJ["paths"]["rx_p1"]
    L("rx_gain_typ", rp, ("paths", "rx_p1", "typ", "gain_to_mixer_output_db"), U_RX)
    L("rx_nf_typ", rp, ("paths", "rx_p1", "typ", "nf_both_sidebands_db"), U_RX)
    L("rx_nf_single", rp, ("paths", "rx_p1", "typ", "nf_single_count_db"), U_RX)
    L("rx_bsb_add", rp, ("paths", "rx_p1", "typ", "both_minus_single_db"), U_RX)
    UNC.update(rx_gain_lo=U_RX, rx_gain_hi=U_RX, rx_nf_hi=U_RX)
    R.D("rx_gain_lo", g(min(v["gain_to_mixer_output_db"] for v in p.values())), "lowest gain_to_mixer_output_db over the cases", rp)
    R.D("rx_gain_hi", g(max(v["gain_to_mixer_output_db"] for v in p.values())), "highest gain_to_mixer_output_db over the cases", rp)
    R.D("rx_nf_hi", g(max(v["nf_both_sidebands_db"] for v in p.values())), "highest nf_both_sidebands_db over the cases", rp)
    R.V("rx_lo_assumed", rp, ("handover", "lo_assumption", "lo_dbm_assumed"), "{:.0f}")
    L("rx_lo_worst_nb", rp, ("handover", "lo_assumption", "analysis_lo_worst_no_bound_dbm"), U_LO)
    R.V("mix_dc_typ", rp, ("dc", "cases", "typ_shared", "v_out"), "{:.2f}")
    R.D("mix_dc_lo", g(min(v["v_out"] for k, v in RXJ["dc"]["cases"].items() if k.endswith("shared")), 2),
        "lowest dc.cases.*_shared.v_out", rp)
    R.V("mix_dc_min", rp, ("dc", "bias_range_v", 0), "{:.2f}")
    R.V("mix_5vf", rp, ("dc", "pin_5vf_v", "typ"), "{:.2f}")
    R.V("thev_ohm", rp, ("thevenin", "r_th_diff_ohm"), "{:.0f}")
    R.V("thev_step", rp, ("thevenin", "step_db"), "{:.1f}")
    R.V("leg_ma", rp, ("dc", "leg_current_ma"), "{:.0f}")
    R.D("pullup_mw", g(1000 * max(v["p_pullup_w"] for k, v in RXJ["dc"]["cases"].items() if k.endswith("shared")), 0),
        "highest dc.cases.*_shared.p_pullup_w x1000", rp)
    R.V("pullup_rating_mw", rp, ("dc", "rating_70c_w"), "{:.1f}", 1000)
    R.V("mix_nf_typ", rp, ("mixer_bounds", "typ", "nf_ssb_db"), "{:.0f}")
    R.V("mix_nf_hi", rp, ("mixer_bounds", "tol_low", "nf_ssb_db"), "{:.0f}")
    R.V("gb_pin_lo", rp, ("gain_blocks", "U9", "pin_v", "min"), "{:.2f}")
    R.V("gb_pin_hi", rp, ("gain_blocks", "U9", "pin_v", "max"), "{:.2f}")
    R.V("gb_dgain", rp, ("gain_blocks", "U9", "delta_at_min_pin", "gain_db"), "{:.1f}")
    # overload
    o = "overload.json"
    R.V("iso_placeholder", o, ("inputs", "isolation_db"), "{:.0f}")
    # isolation and its margins to 1 dB (overload.json inputs.uncertainty_basis: the gain block's graph readings, +-U_OV dB)
    ISO(o, "iso_typ", ("isolation", "typ", "at_margin_db"))
    ISO(o, "iso_worst", ("isolation", "tol_high", "at_margin_db"))
    ISO(o, "iso_derived", ("isolation", "tol_high", "derived_at_margin_db"))
    L("leak_typ", o, ("handover", "leak_at_antenna_port_dbm", "typ"), U_OV)
    L("leak_high", o, ("handover", "leak_at_antenna_port_dbm", "high"), U_OV)
    L("leak_low", o, ("handover", "leak_at_antenna_port_dbm", "low"), U_OV)
    L("ho_tx_low", o, ("handover", "tx_dbm", "low"), U_TX)
    L("ho_tx_high", o, ("handover", "tx_dbm", "high"), U_TX)
    L("ov_tx_high", o, ("leakage_p_tx_dbm", "tol_high"), U_TX)
    R.V("ov_pa_out_high", o, ("tx_max", "pa_out_dbm"), "{:.1f}")
    R.V("ov_tx_max_t", o, ("tx_max", "t_c"), "{:.0f}")
    if "no_bound" in OVJ["tx_max"]:
        L("ov_tx_nb", o, ("tx_max", "no_bound", "sma_dbm"), U_TX)
    else:
        L("ov_tx_nb", o, ("tx_max", "sma_dbm"), U_TX)
    R.V("tx_load_w", o, ("rules", "tx_load_w"), "{:.1f}")
    R.V("ov_margin", o, ("inputs", "margin_db"), "{:.0f}")
    R.V("ov_bound_pa_past", o, ("splitter_bound", "tx_bound_high_cold", "pa_past_p1db_db"), "{:.1f}")
    ISO(o, "u9_m_typ", ("rx", "rx_p1", "typ", "limiting_p1db", "margin_db"))
    ISO(o, "u9_m_worst", ("rx", "rx_p1", "tol_high", "limiting_p1db", "margin_db"))
    u9 = next(s_ for s_ in OVJ["rx"]["rx_p1"]["tol_high"]["stages"] if s_["refdes"] == "U9")
    UNC["u9_ip1_worst"] = U_OV
    R.D("u9_ip1_worst", g(u9["ip1db_in_dbm"]), "rx.rx_p1.tol_high.stages[U9].ip1db_in_dbm", o)
    lna = next(s_ for s_ in OVJ["rx"]["rx_p1"]["tol_high"]["stages"] if s_["refdes"] == "U11")
    UNC["lna_abs_margin"] = U_OV
    R.D("lna_abs_margin", g(lna["margin_abs_db"]), "rx.rx_p1.tol_high.stages[U11].margin_abs_db", o)
    R.V("lna_absmax", o, ("rules", "lna_abs_max_dbm"), "{:.0f}")
    R.V("att_absmax", o, ("rules", "attenuation_for_abs_max_db"), "{:.0f}")
    R.V("att_absmax_m", o, ("rules", "attenuation_for_abs_max_with_margin_db"), "{:.0f}")
    R.V("delay_typ", o, ("handover", "delay_ns", "typ"), "{:.0f}")
    R.V("delay_lo", o, ("handover", "delay_ns", "min"), "{:.1f}")
    R.V("delay_hi", o, ("handover", "delay_ns", "max"), "{:.0f}")
    R.V("esd_lna_v", o, ("esd", "rx", "hbm_v"), "{:.0f}")
    R.V("esd_kv", o, ("inputs", "esd_kv"), "{:g}")
    R.V("esd_ratio", o, ("esd", "rx", "stress", 0, "ratio_to_rating"), "{:.0f}")
    R.V("esd_pa_v", o, ("esd", "tx", "hbm_v_min"), "{:.0f}")
    R.V("stub_mm", o, ("options", "_stub", "length_mm"), "{:.1f}")
    for k, opt in (("stub_loss", "stub"), ("l22_loss", "L_22nh")):          # losses under 0.01 dB are quoted as a bound
        x = OVJ["options"][opt]["worst_loss_db"]
        R.D(k, f"{x:.2f}" if x >= 0.01 else "under 0.01", f"options.{opt}.worst_loss_db", o)
    R.V("c01_loss", o, ("options", "C_0.1pf", "worst_loss_db"), "{:.2f}")
    R.V("c05_loss", o, ("options", "C_0.5pf", "worst_loss_db"), "{:.1f}")
    R.S("pin9_net", TXJ["pin9"]["board"]["pin9_net"], "tx.json pin9.board.pin9_net")
    deck_facts()


def deck_facts():
    """The numbers review.yaml quotes that are a stage-table cell, a setup value of a model or a difference of two facts (ana-13 step 3):
    each is read or derived here, so the deck text holds no number of its own."""
    for name, sid, col in (("vco_min", "vco", "out_level_min_dbm"), ("vco_typ", "vco", "out_level_dbm"), ("pa_gain_min", "pa", "gain_min_db"),
                           ("pa_gain_max", "pa", "gain_max_db"), ("pa_gain_st", "pa", "gain_db"), ("pad3_min", "pad_tx", "gain_min_db"),
                           ("pad3_max", "pad_tx", "gain_max_db"), ("pad6_min", "pad_lo", "gain_min_db"), ("pad6_max", "pad_lo", "gain_max_db")):
        R.D(name, ST[sid][col], f"stages.csv {sid} {col}", "stages.csv")
    anch = TXJ["anchor"]
    R.D("anchor_typ", f"{anch['typ_sma_dbm']:.1f}", "tx.json anchor.typ_sma_dbm", "tx.json")
    R.D("anchor_minus", f"{abs(anch['minus_table_db']):.1f}", "tx.json anchor.minus_table_db, magnitude", "tx.json")
    R.D("z1_closed_form", "19", "the closed form of a 15 dB quarter-wave coupler with its 4 dB of line and route, as stated in coupler.json anchors", "coupler.json")
    R.D("z1_vs_closed", g(float(F["z1_cpl"]) - float(F["z1_closed_form"]), 0), "z1_cpl - the closed form", "coupler.json")
    R.D("vcg_core", f"{RXJ['cross_check']['vcg_core_gain_db']:.1f}", "rx_path.json cross_check.vcg_core_gain_db", "rx_path.json")
    R.D("core_gain_max", f"{round(RXJ['cross_check']['core_gain_max_db'], 1) + 0.0:.1f}", "rx_path.json cross_check.core_gain_max_db", "rx_path.json")
    R.D("lp_span", g(float(F["lp_tx_high"]) - float(F["lp_tx_low"]), 0), "level model TX maximum - minimum at the SMA", "level_plan.json")
    R.D("mix_dc_short", g(float(F["mix_dc_min"]) - float(F["mix_dc_typ"])), "mix_dc_min - mix_dc_typ", "rx_path.json")
    R.D("pullup_margin_mw", g(float(F["pullup_rating_mw"]) - float(F["pullup_mw"]), 0), "pullup_rating_mw - pullup_mw", "rx_path.json")
    R.D("z1_through_assumed", g(abs(float(ST["coupler"]["gain_db"]))), "the coupler loss the stage table's coupler row assumes (stages.csv coupler gain_db, magnitude)", "stages.csv")
    R.D("z1_through_margin", g(float(F["z1_through_assumed"]) - float(F["z1_through"])), "z1_through_assumed - z1_through", "coupler.json")
    R.D("iso_whatif", str(int(F["iso_worst"]) + 1), "the needed isolation + 1 dB (the what-if of the runbook)", "overload.json")
    sp = SPJ["inputs"]
    R.D("split_gamma_tx", f"{sp['gamma_tx']:.2f}", "splitter.json inputs.gamma_tx", "splitter.json")
    R.D("split_pa_s11", f"{sp['pa_s11_db']:.1f}", "splitter.json inputs.pa_s11_db", "splitter.json")
    R.D("split_gamma_vco", f"{sp['gamma_vco']:.2f}", "splitter.json inputs.gamma_vco", "splitter.json")
    R.D("split_arm_ohm", f"{sp['arms_ohm'][0]:g}", "splitter.json inputs.arms_ohm[0]", "splitter.json")
    s = CPJ["cases"][CPJ["headline_case"]]["setup"]
    for name, val, how in (("z1_sub_mm", s["substrate_mm"], "substrate_mm"), ("z1_er", s["substrate_er"], "substrate_er"), ("z1_mesh_step", s["mesh_step_mm"], "mesh_step_mm"),
                           ("z1_track_mm", s["track_mm"], "track_mm"), ("z1_cells_x", s["cells"][0], "cells[0]"), ("z1_cells_y", s["cells"][1], "cells[1]"),
                           ("z1_cells_z", s["cells"][2], "cells[2]")):
        R.D(name, f"{val:g}" if isinstance(val, float) else str(val), f"coupler.json cases.{CPJ['headline_case']}.setup.{how}", "coupler.json")
    R.D("pullup_ohm", f"{RXJ['dc']['r_pull_ohm']:g}", "rx_path.json dc.r_pull_ohm", "rx_path.json")


# --------------------------------------------------------------------------------------------- status of each row, from the data
def judge(margin, scale=3.0):
    """Gap below the limit, Marginal inside 3 dB of it, Meets otherwise (docs/design-review-decks.md)."""
    return GAP if margin < 0 else (MARGINAL if margin < scale else MEETS)


def verdict_words(margin, unc):
    """The status of a margin with the uncertainty beside it: a margin smaller than its uncertainty (either sign) is said to be within it."""
    word = judge(margin)
    return f"{word}, within the uncertainty" if abs(margin) < unc else word



# --------------------------------------------------------------------------------------------- charts of the item slides
def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=10)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(BUILD / name, dpi=170)
    plt.close(fig)


def chart_tx():
    cases = ["typ", "max_25", "min_25", "tol_low", "temp_low", "tol_high", "bound_temp_low"]
    words = ["typical\n25 C", "maximum\n25 C", "minimum\n25 C", f"minimum\n{F['t_hot']} C", f"minimum\n{F['tx_clamp']} C local", f"maximum\n{F['t_cold']} C",
             f"min., {F['tx_clamp']} C\n+ splitter\nbound"]
    v = [TXJ["judged"][c]["sma_dbm"] for c in cases]
    req = TXJ["inputs"]["requirement_dbm"]
    fig, ax = plt.subplots(figsize=(7.6, 5.0))
    ax.bar(range(len(v)), v, color=[GREEN if x >= req else RED for x in v], width=0.6)
    ax.errorbar([0], [v[0]], yerr=[U_TX], color="#222222", capsize=6, lw=1.4)
    for i, x in enumerate(v):
        ax.text(i, x + 0.5 + (U_TX if i == 0 else 0), f"{x:.1f}", ha="center", fontsize=10)
    ax.axhline(req, color=RED, ls="--", lw=1.4)
    ax.text(3.0, req + 0.4, f"requirement {req:g} dBm", ha="center", color=RED, fontsize=10)
    ax.set_xticks(range(len(v)), words, fontsize=8.5)
    ax.set_ylim(0, 33)
    ax.set_ylabel("Power at the TX antenna port (dBm)", fontsize=10)
    style(ax)
    save(fig, "tx_cases.png")


def chart_iso():
    iso = OVJ["isolation"]
    vals = [("typical", iso["typ"]["at_margin_db"]), ("worst case", iso["tol_high"]["at_margin_db"]),
            ("worst, mixer's derived\n1 dB point", iso["tol_high"]["derived_at_margin_db"])]
    have = OVJ["inputs"]["isolation_db"]
    fig, ax = plt.subplots(figsize=(7.4, 4.8))
    ax.barh(range(len(vals)), [x for _, x in vals], color=[NAVY, RED, "#8e2a1f"], height=0.55)
    for i, (_, x) in enumerate(vals):
        ax.text(x + 0.5, i, f"{x:.1f} dB", va="center", fontsize=10)
    ax.axvline(have, color=AMBER, lw=2, ls="--")
    ax.text(have - 0.5, -0.45, f"{have:g} dB placeholder", ha="right", color="#8a6d00", fontsize=10)
    ax.set_yticks(range(len(vals)), [n for n, _ in vals], fontsize=10)
    ax.invert_yaxis()
    ax.set_xlim(0, 65)
    ax.set_xlabel("TX-to-RX isolation for a 3 dB margin to compression (dB)", fontsize=10)
    style(ax)
    save(fig, "iso.png")


def chart_split():
    term = {(r["pin_min_ohm"], r["termination"]): r for r in SPJ["termination"]}
    pins = [0.0, 50.0, 100.0, 500.0]
    fig, axs = plt.subplots(1, 2, figsize=(7.4, 4.8), gridspec_kw={"width_ratios": [1.3, 1]})
    ax = axs[0]
    for i, pmin in enumerate(pins):
        for j, (tn, col) in enumerate((("none", NAVY), ("51 ohm shunt", TEAL))):
            r = term[(pmin, tn)]
            y = i + (j - 0.5) * 0.32
            ax.plot([r["tx_min_db"], r["tx_max_db"]], [y, y], color=col, lw=6, solid_capstyle="butt", label=tn if i == 0 else None)
    ax.set_yticks(range(len(pins)), [f"pin >= {p:g} ohm" for p in pins], fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("TX arm gain (dB)", fontsize=9.5)
    ax.legend(fontsize=8.5, frameon=False, loc="lower left")
    style(ax)
    ax2 = axs[1]
    pll = LP["pll"]
    t_ = pll["termination_option"]["corners"]
    ks = ["typ", "low", "bound_low", "bound_low_local"]
    for i, k in enumerate(ks):
        ax2.plot([i - 0.12], [pll["corners"][k]["rfin_dbm"]], "o", color=NAVY, ms=8, label="no termination" if i == 0 else None)
        ax2.plot([i + 0.12], [t_[k]["rfin_dbm"]], "s", color=TEAL, ms=8, label="51 ohm shunt" if i == 0 else None)
    ax2.axhline(pll["limits"]["min_dbm"], color=RED, ls="--", lw=1.3)
    ax2.text(2.6, pll["limits"]["min_dbm"] + 0.3, f"{pll['limits']['min_dbm']:g} dBm minimum", ha="right", color=RED, fontsize=9)
    ax2.set_xticks(range(len(ks)), ["typical", "VCO\nminimum", "bound,\n25 C", f"bound,\n{F['tx_clamp']} C"], fontsize=8.5)
    ax2.set_ylabel("PLL input (dBm)", fontsize=9.5)
    ax2.set_ylim(-17, 1)
    style(ax2)
    save(fig, "split_options.png")


def chart_lo():
    on = LP["lo"]["on"]
    cases = [("typical", on["typ"]["p_mixer_pins_dbm"]), (f"minimum\n25 C", on["low"]["p_mixer_pins_dbm"]),
             (f"minimum\n{F['t_hot']} C", on["low_hot"]["p_mixer_pins_dbm"]), (f"minimum\n{F['tx_clamp']} C local", on["low_local"]["p_mixer_pins_dbm"]),
             ("maximum\n25 C", on["high"]["p_mixer_pins_dbm"]), (f"maximum\n{F['t_cold']} C", on["high_cold"]["p_mixer_pins_dbm"]),
             ("bound\nlow", on["bound_low"]["p_mixer_pins_dbm"]), (f"bound low\n{F['tx_clamp']} C", on["bound_low_local"]["p_mixer_pins_dbm"]),
             ("bound\nhigh", on["bound_high"]["p_mixer_pins_dbm"]), (f"bound high\n{F['t_cold']} C", on["bound_high_cold"]["p_mixer_pins_dbm"])]
    lim = LP["lo"]["limits"]
    fig, ax = plt.subplots(figsize=(7.4, 4.8))
    ax.axhspan(lim["min_dbm"], lim["max_dbm"], color=GREEN, alpha=0.10)
    over = {on[k]["p_mixer_pins_dbm"] for k in on if on[k].get("linear_overstated")}
    for i, (_, v) in enumerate(cases):
        if v in over:      # a linear level with the PA past its 1 dB point: the real LO is lower (capped by the PA's saturated power)
            ax.plot(i, v, "o", ms=10, mfc="none", mew=1.8, color=GREY)
            ax.text(i + 0.12, v, f"{v:.1f}\nlinear", va="center", fontsize=8.5, color=GREY)
            continue
        ax.plot(i, v, "o", ms=10, color=STATUS_COL[judge(min(v - lim["min_dbm"], lim["max_dbm"] - v))])
        ax.text(i + 0.12, v, f"{v:.1f}", va="center", fontsize=10)
    a15 = OVJ["lo"]["assumed_15db"]["on_typ"]["pins_dbm"]
    ax.plot(0, a15, "x", ms=10, color=GREY)
    ax.text(0.12, a15 + 0.9, "15 dB assumed", va="center", fontsize=9, color=GREY)
    for y, w in ((lim["min_dbm"], "minimum"), (lim["max_dbm"], "maximum")):
        ax.axhline(y, color=RED, ls="--", lw=1.2)
        ax.text(len(cases) / 2, y + 0.4, f"mixer LO {w} {y:+g} dBm", ha="center", color=RED, fontsize=9.5)
    ax.set_xticks(range(len(cases)), [n for n, _ in cases], fontsize=7.5)
    ax.set_xlim(-0.4, len(cases) - 0.4)
    ax.set_ylim(-25, 13)
    ax.set_ylabel("LO at the mixer pins, PA on (dBm)", fontsize=10)
    style(ax)
    save(fig, "lo.png")


def chart_mixer():
    dc = RXJ["dc"]["cases"]
    keys = ["min_shared", "typ_shared", "max_shared"]
    lo, hi = RXJ["dc"]["bias_range_v"]
    fig, ax = plt.subplots(figsize=(7.4, 4.8))
    ax.axhspan(lo, hi, color=GREEN, alpha=0.12)
    v = [dc[k]["v_out"] for k in keys]
    ax.bar(range(3), v, color=RED, width=0.55, label="board: 49.9 ohm pull-ups")
    ax.plot(range(3), [dc[k]["v_5vf"] for k in keys], "D", color=NAVY, ms=8, label="the 5 V rail: where chokes would hold it")
    for i, x in enumerate(v):
        ax.text(i, x + 0.08, f"{x:.2f} V", ha="center", fontsize=10)
    ax.text(2.4, lo - 0.12, f"datasheet {lo:g} to {hi:g} V", ha="right", color=GREEN, fontsize=9.5, va="top")
    ax.set_xticks(range(3), ["lowest 5 V", "typical", "highest 5 V"])
    ax.set_ylim(0, 7.2)
    ax.set_ylabel("DC at the mixer IF outputs (V)", fontsize=10)
    ax.legend(fontsize=9, frameon=False, loc="upper left")
    style(ax)
    save(fig, "mixer_dc.png")


def chart_esd():
    opt = OVJ["options"]
    keys = sorted((k for k in opt if not k.startswith("_")), key=lambda k: opt[k]["worst_loss_db"])
    fig, ax = plt.subplots(figsize=(7.4, 4.8))
    v = [max(opt[k]["worst_loss_db"], 1e-3) for k in keys]
    ax.barh(range(len(keys)), v, color=[TEAL if opt[k]["dc_return"].startswith("yes") else NAVY for k in keys], height=0.55)
    for i, k in enumerate(keys):
        x = opt[k]["worst_loss_db"]
        ax.text(v[i] * 1.15, i, f"{x:.2f} dB" if x >= 0.01 else "under 0.01 dB", va="center", fontsize=9.5)
    ax.set_xscale("log")
    ax.set_xlim(1e-3, 3)
    ax.set_yticks(range(len(keys)), [opt[k]["label"] for k in keys], fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("Worst loss over 5.6 to 5.9 GHz (dB, log scale); teal: a DC return", fontsize=9.5)
    style(ax)
    save(fig, "esd_options.png")


def chart_filter():
    need = TXJ["filter"]["needs"]
    lims = sorted(need, key=float)
    fig, ax = plt.subplots(figsize=(7.4, 4.8))
    for j, (h, col) in enumerate((("h2", NAVY), ("h3", TEAL))):
        v = [need[k][h]["rejection_db"] for k in lims]
        ax.bar([i + (j - 0.5) * 0.36 for i in range(len(lims))], v, width=0.34, color=col, label="second harmonic" if h == "h2" else "third harmonic")
        for i, y in enumerate(v):
            ax.text(i + (j - 0.5) * 0.36, y + 0.4, f"{y:.0f}", ha="center", fontsize=9)
    ax.set_xticks(range(len(lims)), [f"{float(k):g} dBc" for k in lims])
    ax.set_xlabel("Candidate harmonic limit (no limit is set for the project)", fontsize=10)
    ax.set_ylabel("Filter rejection the VCO ceiling needs (dB)", fontsize=10)
    ax.legend(fontsize=9, frameon=False)
    style(ax)
    save(fig, "harm_filter.png")


def chart_system(marks, status, legend):
    """The RF chain of the 2-RX board as one diagram: the parts (refdes from the stage table, whose chain files are checked against
    the netlist), the typical level on each link with its range, and the bottom-line row numbers where they sit."""
    fig, ax = plt.subplots(figsize=(13.0, 5.6))
    ax.set_xlim(0, 13)
    ax.set_ylim(0.2, 7.0)
    ax.axis("off")

    def box(key, x, y, w, title, ref):
        ax.add_patch(FancyBboxPatch((x - w / 2, y - 0.38), w, 0.76, boxstyle="round,pad=0.02,rounding_size=0.08", fc="#f4f6fa", ec=NAVY, lw=1.6))
        ax.text(x, y + 0.12, title, ha="center", va="center", fontsize=10, weight="bold", color=NAVY)
        ax.text(x, y - 0.17, ref, ha="center", va="center", fontsize=9, color="#333333")
        for k, n in enumerate(marks.get(key, [])):
            cx, cy = x + w / 2 - 0.05 - 0.32 * k, y + 0.52
            ax.add_patch(Circle((cx, cy), 0.15, color=STATUS_COL[status[n]], zorder=5))
            ax.text(cx, cy, str(n), ha="center", va="center", fontsize=9, color="white", weight="bold", zorder=6)

    def arrow(x0, y0, x1, y1, label="", dx=0.0, dy=0.12):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", color="#222222", lw=1.2))
        if label:
            ax.text((x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy, label, ha="center", va="bottom" if dy >= 0 else "top", fontsize=8.6, color="#222222",
                    bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.9))

    r = lambda k: ST[k]["refdes"].replace(",", " ")  # noqa: E731
    tx = {c: lv(f"tx_{c}") for c in ("typ", "low", "high")}
    lvl = lambda sid: f"{float(tx['typ'][sid]['p_out_dbm']):.1f} ({float(tx['low'][sid]['p_out_dbm']):.0f} to {float(tx['high'][sid]['p_out_dbm']):.0f})"  # noqa: E731
    y = 5.9
    ax.text(0.1, 6.7, "TX path: typical level in dBm (datasheet low to high)", fontsize=10, weight="bold", color=NAVY)
    box("vco", 0.75, y, 1.2, "VCO", r("vco"))
    box("split", 2.45, y, 1.4, "Splitter", r("split_in") + " " + r("split_tx") + " " + r("split_pll"))
    box("pad", 4.25, y, 1.2, "Pad 3 dB", r("pad_tx"))
    box("pa", 6.25, y, 1.3, "PA", r("pa"))
    box("z1", 8.45, y, 1.3, "Coupler", r("coupler"))
    box("sma", 11.6, y, 1.6, "TX antenna port", r("tx_out"))
    arrow(1.35, y, 1.75, y)
    arrow(3.15, y, 3.65, y, lvl("split_tx"), dx=0.15, dy=-0.5)     # labels under the arrows, clear of the status circles
    arrow(4.85, y, 5.6, y, lvl("dcblock_pa"), dy=-0.5)
    arrow(6.9, y, 7.8, y, lvl("pa"), dy=-0.5)
    arrow(9.1, y, 10.8, y, f"{F['tx_typ']} +-{F['tx_unc']} (+{F['tx_unc_table']} table gain); worst {F['tx_worst']}", dy=-0.5)
    box("pll", 2.45, 4.25, 1.6, "PLL input", r("pll"))
    arrow(2.45, 5.52, 2.45, 4.63, f"{F['rfin_typ']} ({F['rfin_worst']} to {F['rfin_bound_high']})", dx=-1.25, dy=-0.2)
    ax.text(5.0, 4.95, "LO path, PA on", fontsize=10, weight="bold", color=NAVY)
    box("lopad", 8.45, 4.25, 1.3, "Pad 6 dB", r("pad_lo"))
    box("lobalun", 6.25, 4.25, 1.3, "LO balun", r("balun_lo"))
    arrow(8.45, 5.52, 8.45, 4.63, f"coupled -{F['z1_drop']} dB", dx=-0.7, dy=-0.15)
    arrow(7.8, 4.25, 6.9, 4.25)
    y2 = 1.75
    ax.text(0.1, 2.85, "Receive path 1 (path 2 the same): small-signal gain; TX leakage at the placeholder isolation", fontsize=10, weight="bold", color=NAVY)
    box("port", 0.85, y2, 1.5, "RX antenna port", r("p1_sma"))
    box("lna", 2.85, y2, 1.2, "LNA", r("p1_lna"))
    box("gain", 4.75, y2, 1.3, "Gain block", r("p1_gain"))
    box("rfbalun", 6.6, y2, 1.2, "RF balun", r("p1_balun"))
    box("mixer", 8.6, y2, 1.4, "Mixer", r("mixer"))
    box("if", 11.6, y2, 1.6, "IF and ADC", "not reviewed here")
    arrow(1.6, y2, 2.25, y2, f"leak {F['leak_typ']} dBm", dx=0.3, dy=-0.5)
    arrow(3.45, y2, 4.1, y2)
    arrow(5.4, y2, 6.0, y2)
    arrow(7.2, y2, 7.9, y2)
    arrow(9.3, y2, 10.8, y2, f"gain {F['rx_gain_typ']} dB, NF {F['rx_nf_typ']} dB", dy=-0.5)
    arrow(6.25, 3.87, 8.3, 2.13, f"LO {F['lo_typ']} ({F['lo_worst']} to {F['lo_bound_high_cold']})", dx=-0.2, dy=0.15)
    for i, (n, text) in enumerate(legend):
        cx, cy = 0.15 + (i % 3) * 4.35, 0.85 - (i // 3) * 0.28
        ax.add_patch(Circle((cx + 0.1, cy), 0.1, color=STATUS_COL[status[n]]))
        ax.text(cx + 0.1, cy, str(n), ha="center", va="center", fontsize=7.5, color="white", weight="bold")
        ax.text(cx + 0.28, cy, text, va="center", fontsize=8.6, color="#333333")
    fig.tight_layout(pad=0.2)
    fig.savefig(BUILD / "rf_chain.png", dpi=170)
    plt.close(fig)


# --------------------------------------------------------------------------------------------- tables of the backup and the report
def write(name, head, rows):
    with open(BUILD / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def tables():
    rows = []
    names = {"vco": "VCO", "split_tx": "splitter arm to the TX pad", "split_pll": "splitter arm to the PLL input", "pad_tx": "3 dB pad ahead of the PA",
             "dcblock_pa": "DC block, pad to PA", "pa": "power amplifier", "coupler": "coupler Z1, through path to the SMA",
             "coupler_cpl": "coupler Z1, coupled port", "lo_vias": "LO track and vias to the mixer sheet", "pad_lo": "6 dB pad on the LO",
             "balun_lo": "LO balun", "p1_lna": "LNA, receive path 1", "p1_gain": "gain block, receive path 1", "p1_balun": "RF balun, receive path 1",
             "mixer": "mixer, RF to IF"}
    # computed rows are rounded to what their model allows: the coupler's coupled port and the LO route to its mesh spread, the splitter's
    # bound to 0.1 dB as quoted elsewhere (its matched figure stays at 0.01 dB, set by the 1 % resistors)
    nd_of = {"coupler_cpl": decimals_for(U_CPL), "lo_vias": decimals_for(U_CPL)}
    nd_rng = {"split_tx": 1, "split_pll": 1, **nd_of}
    for sid, name in names.items():
        r = ST[sid]
        rnd = lambda x, nd: g(x, nd) if (x and nd is not None) else x  # noqa: E731
        typ = rnd(r["gain_db"] or r["out_level_dbm"], nd_of.get(sid))
        lo_, hi_ = (rnd(r[a] or r[b], nd_rng.get(sid)) for a, b in (("gain_min_db", "out_level_min_dbm"), ("gain_max_db", "out_level_max_dbm")))
        rng = f"{lo_ or '-'} to {hi_ or '-'}"
        rows.append([r["refdes"], name, typ, rng, rnd(r["nf_db"], nd_of.get(sid)) or "-", r["op1db_dbm"] or "-", r["data_basis"]])
    write("stages_deck.csv", ["Refdes", "Stage", "Typical (dB or dBm)", "Minimum to maximum", "NF (dB)", "Output 1 dB point (dBm)", "Basis"], rows)
    rows = []
    for c, w in (("typ", "typical, 25 C"), ("low", "minimum, 25 C"), ("low_hot", f"minimum, {F['t_hot']} C"), ("low_local", f"minimum, {F['tx_clamp']} C local"),
                 ("high", "maximum, 25 C"), ("high_cold", f"maximum, {F['t_cold']} C"), ("bound_low", "minimum + bound, 25 C"),
                 ("bound_low_hot", f"minimum + bound, {F['t_hot']} C"), ("bound_low_local", f"minimum + bound, {F['tx_clamp']} C local"),
                 ("bound_high", "maximum + bound, 25 C"), ("bound_high_cold", f"maximum + bound, {F['t_cold']} C")):
        lo_c, pl = LP["lo"]["on"][c], LP["pll"]["corners"].get(c)
        word = {"pass": MEETS, "marginal": MARGINAL, "fail": GAP, "unsettled": UNSETTLED}
        lin = " (linear)" if lo_c.get("linear_overstated") else ""      # the PA past its 1 dB point: TX and LO after it are overstated
        rows.append([w, g(LP["tx"][f"{c}_sma_dbm"]) + lin, g(lo_c["p_mixer_pins_dbm"]) + lin, g(lo_c["margin_db"]) + lin, word.get(lo_c["status"], lo_c["status"])]
                    + ([g(pl["rfin_dbm"]), g(pl["margin_db"]), word.get(pl["status"], pl["status"])] if pl else ["-", "-", "-"]))
    write("levels_deck.csv", ["Corner", "TX at the port (dBm)", "LO at the mixer (dBm)", "LO margin (dB)", "LO", "PLL input (dBm)", "PLL margin (dB)", "PLL"], rows)
    hc = CPJ["cases"][CPJ["headline_case"]]
    write("coupler_spots.csv", ["Frequency (GHz)", "Coupling (dB)", "With line loss (dB)", "Directivity (dB)", "Isolation (dB)", "Through loss (dB)", "LO drop from the PA (dB)"],
          # directivity and isolation to whole dB: the directivity's mesh spread is over 1 dB (coupler.json uncertainty)
          [[k, g(v["coupling_db"]), g(v["coupling_with_line_loss_db"]), g(v["directivity_db"], decimals_for(U_DIR)), g(v["isolation_db"], decimals_for(U_DIR)),
            f"{v['through_loss_db']:.2f}",
            g(CPJ["lo_drop_from_pa_output_db"][k])] for k, v in hc["spots"].items()])
    names = {"typ": "typical", "min_25": "minimum, 25 C", "max_25": "maximum, 25 C", "tol_low": f"minimum, {F['t_hot']} C",
             "temp_low": f"minimum, {F['tx_clamp']} C local", "tol_high": f"maximum, {F['t_cold']} C"}
    names.update({f"bound_{c}": n.replace("minimum", "minimum + bound").replace("maximum", "maximum + bound") for c, n in names.items() if c != "typ"})
    def tx_port(v):
        """The port level; a linear one past the PA's 1 dB point says so, with the level at the PA's 1 dB output point beside it."""
        if not v.get("linear_overstated"):
            return g(v["sma_dbm"])
        a, b = v["sma_at_pa_op1db_dbm"]
        return f"{g(v['sma_dbm'])} linear ({g(a)} to {g(b)} at the PA's 1 dB point)"
    write("tx_cases.csv", ["Case", "VCO (dBm)", "PA gain (dB)", "PA input (dBm)", "At the port (dBm)", "Margin (dB)", "Result"],
          [[names[c], g(v["vco_dbm"]), g(v["pa_gain_db"]), g(v["pa_in_dbm"]), tx_port(v),
            g(TXJ["judged"][c]["margin_db"]) + (" (linear)" if v.get("linear_overstated") else ""),
            {"pass": MEETS, "fail": GAP, "unsettled": UNSETTLED}.get(TXJ["judged"][c]["status"], TXJ["judged"][c]["status"])
            + (f" ({TXJ['judged'][c]['label']})" if TXJ["judged"][c].get("label") else "")]
           for c, v in {**TXJ["cases"], **TXJ["bound_cases"]}.items()])
    p = RXJ["paths"]["rx_p1"]
    write("rx_cases.csv", ["Case", "Front-end gain (dB)", "Mixer core gain (dB)", "Gain to the mixer output (dB)", "NF both sidebands (dB)", "NF counted once (dB)"],
          [[c.replace("_", " "), g(v["g_pre_db"]), g(v["g_core_db"]), g(v["gain_to_mixer_output_db"]), g(v["nf_both_sidebands_db"]), g(v["nf_single_count_db"])]
           for c, v in p.items()])
    h = OVJ["handover"]
    write("handover.csv", ["Quantity", "Low", "Typical", "High", "Basis"], [
        ["Gain, antenna to the mixer output (dB)", g(min(v["gain_to_mixer_output_db"] for v in p.values())), g(p["typ"]["gain_to_mixer_output_db"]),
         g(max(v["gain_to_mixer_output_db"] for v in p.values())), "rx_path.json handover"],
        ["Noise figure to the mixer output (dB)", g(min(v["nf_both_sidebands_db"] for v in p.values())), g(p["typ"]["nf_both_sidebands_db"]),
         g(max(v["nf_both_sidebands_db"] for v in p.values())), "rx_path.json handover"],
        ["Leakage at the antenna port (dBm)", g(h["leak_at_antenna_port_dbm"]["low"]), g(h["leak_at_antenna_port_dbm"]["typ"]), g(h["leak_at_antenna_port_dbm"]["high"]),
         f"overload.json handover, at the placeholder isolation; TX {g(h['tx_dbm']['low'])} to {g(h['tx_dbm']['high'])} dBm over {F['t_cold']} to {F['t_hot']} C"
         + ("; high with the splitter bound, the PA at its typical 1 dB output point (a lower bound)" if OVJ["tx_max"].get("lower_bound") else "")],
        ["Leakage delay (ns)", g(h["delay_ns"]["min"]), g(h["delay_ns"]["typ"], 0), g(h["delay_ns"]["max"], 0), "assumed path of 0.1 to 3 m"]])
    word = {"pass": MEETS, "marginal": MARGINAL, "fail": GAP, "info": INFO}
    write("passives_deck.csv", ["Check", "Parts", "S21 (dB)", "S11 (dB)", "Result"],
          [[c["what"], c["refdes"].split(" (")[0], "-" if c["s21_db"] in ("", None) else f"{float(c['s21_db']):.2f}",
            "-" if c["s11_db"] in ("", None) else f"{float(c['s11_db']):.1f}", word.get(c["status"], c["status"])] for c in PSJ["checks"]])
    reg = {f["id"]: f for f in yaml.safe_load((REPO / "analysis" / "30_requirements" / "findings_register.yaml").read_text())["findings"]}
    ids = ["R1", "R4", "R5", "R6", "R8", "R9"] + [f"R{i}" for i in range(10, 18)]
    write("findings.csv", ["Id", "Status", "What"], [[i, reg[i]["status"], reg[i]["what"]] for i in ids if i in reg])


# --------------------------------------------------------------------------------------------- the deck (ana-13 step 3)
# The slides are laid out by tools/deckkit.py from review.yaml: the words and the checks' limits are there, the numbers are the facts
# above, the statuses are derived from them. This file keeps the facts, the charts and the tables; the system picture is drawn by
# the builder's hook, once it knows each check's row of the bottom line.
CHECK_MARKS = {"pa": ["tx", "pin9"], "pad": ["tx"], "split": ["split"], "pll": ["split"], "z1": ["lo"], "lopad": ["lo"],
               "mixer": ["lo", "mixer"], "gain": ["overload"], "port": ["esd"], "sma": ["harm", "esd"]}
LEGEND = [("tx", "TX power at the worst case"), ("overload", "Isolation the receiver needs"), ("split", "Unterminated PLL arm"),
          ("lo", "LO drive under the mixer minimum"), ("mixer", "Mixer output bias"), ("pin9", "PA pin 9 not fed"),
          ("esd", "Antenna ports: ESD, DC return"), ("harm", "Harmonics not published")]


def system_hook(rows: dict, status: dict) -> None:
    """The system picture of the deck: `rows` is each check's row number of the bottom line, `status` each row's derived status."""
    chart_system({part: [rows[c] for c in ids] for part, ids in CHECK_MARKS.items()}, status, [(rows[c], text) for c, text in LEGEND])

def survey_headlines():
    """The headlines the audit's survey moved, restated from the model of record (ana-03 audit, 2026-12-12): the full-chain
    network cascade (sim/survey_cascade.json, judged over REQ-01 5.6 to 5.9 GHz; the PA on its S-parameter file, Z1 the openEMS
    run with 35 um copper). Each replaces the matched dB cascade's figure of the same name (the dB cascade stays the second
    method: its corner breakdowns and its tests). One source row per fact."""
    sc, cl = "sim/survey_cascade.json", "sim/coupler_lines.json"
    s = R.J(sc)["summary"]
    rec = R.J(cl)["record_5p8"]

    def put(name, value, how, unc=None, nd=None, src=sc):
        R.SRC[:] = [x for x in R.SRC if x["fact"] != name]
        if unc is not None:
            UNC[name] = float(unc)
        if isinstance(value, float):
            value = f"{value:.{decimals_for(unc) if nd is None else nd}f}"
        return R.D(name, value, how, src)

    req, lo_min, rf_min = float(F["tx_req"]), float(F["lo_min"]), float(F["rfin_min"])
    put("tx_typ", s["tx_typ_5p8_dbm"], "summary.tx_typ_5p8_dbm (the PA's S-parameter file: the typical of record)", U_TX)
    put("tx_table", s["tx_table_gain_typ_5p8_dbm"], "summary.tx_table_gain_typ_5p8_dbm (the PA's table gain)", U_TX)
    # the TX typical's uncertainty, one statement everywhere: +- the cascade's spread over the uncertain typicals (symmetric),
    # and up to the table-gain difference higher (one-sided)
    sp = R.J(sc)["tx_typ_spread"]
    put("tx_unc", sp["symmetric_db"], "tx_typ_spread.symmetric_db (each uncertain typical moved over its range, half spreads in "
        "quadrature)", nd=2)
    put("tx_unc_table", sp["one_sided_up_db"], "tx_typ_spread.one_sided_up_db (the PA's table gain less its S-parameter file)", nd=2)
    put("tx_margin_typ", s["tx_typ_5p8_dbm"] - req, "tx_typ - tx_req", U_TX)
    put("tx_worst_amb", s["tx_low_min_dbm"], "summary.tx_low_min_dbm (every extreme, every phase, 70 C ambient)", U_TX)
    put("tx_worst", s["tx_low_local_min_dbm"], "summary.tx_low_local_min_dbm (the same at the 85 C local temperature)", U_TX)
    put("tx_margin_worst_amb", req - s["tx_low_min_dbm"], "tx_req - tx_worst_amb (the shortfall)", U_TX)
    put("tx_margin_worst", req - s["tx_low_local_min_dbm"], "tx_req - tx_worst (the shortfall)", U_TX)
    put("lo_typ", s["lo_typ_5p8_dbm"], "summary.lo_typ_5p8_dbm", U_LO)
    put("lo_typ_margin", s["lo_typ_5p8_dbm"] - lo_min, "lo_typ - lo_min", U_LO)
    put("lo_worst_amb", s["lo_low_min_dbm"], "summary.lo_low_min_dbm", U_LO)
    put("lo_worst", s["lo_low_local_min_dbm"], "summary.lo_low_local_min_dbm", U_LO)
    put("lo_worst_amb_margin", s["lo_low_min_dbm"] - lo_min, "lo_worst_amb - lo_min", U_LO)
    put("lo_worst_margin", s["lo_low_local_min_dbm"] - lo_min, "lo_worst - lo_min", U_LO)
    put("lo_worst_verdict", verdict_words(s["lo_low_local_min_dbm"] - lo_min, U_LO), "lo_worst_margin against the LO-path uncertainty")
    put("lo_bound_high_cold", s["lo_high_max_dbm"], "summary.lo_high_max_dbm (every extreme high, 0 C, every phase, the PA held at "
        "its 1 dB point)", U_LO)
    past = s["pa_past_p1db_high_db"]
    mh = float(F["lo_max"]) - s["lo_high_max_dbm"]
    side = f"{abs(mh):.{decimals_for(U_LO)}f} dB {'inside' if mh >= 0 else 'over'} the maximum"
    if past > 0:
        put("lo_high_label", "with the PA held at its 1 dB point", "summary.pa_past_p1db_high_db > 0: the high corner's PA output capped")
        put("lo_high_words", f"{side} with the PA held at its {s['pa_out_cap_dbm']:g} dBm 1 dB point (the linear network would give "
            f"{s['lo_high_linear_max_dbm']:.1f} dBm with the PA {past:.1f} dB past that point, which it cannot reach); the PA's "
            "saturated power, unpublished, could add up to the difference between the two",
            "summary.lo_high_max_dbm, lo_high_linear_max_dbm, pa_out_cap_dbm, pa_past_p1db_high_db")
    else:
        put("lo_high_label", "with the PA linear", "summary.pa_past_p1db_high_db <= 0")
        put("lo_high_words", side, "summary.lo_high_max_dbm against lo_max")
    put("rfin_typ", s["pll_typ_5p8_dbm"], "summary.pll_typ_5p8_dbm", U_LO)
    put("rfin_worst_amb", s["pll_low_min_dbm"], "summary.pll_low_min_dbm", U_LO)
    put("rfin_worst", s["pll_low_local_min_dbm"], "summary.pll_low_local_min_dbm", U_LO)
    put("rfin_worst_amb_margin", s["pll_low_min_dbm"] - rf_min, "rfin_worst_amb - rfin_min", U_LO)
    put("rfin_worst_margin", s["pll_low_local_min_dbm"] - rf_min, "rfin_worst - rfin_min", U_LO)
    put("rfin_worst_verdict", verdict_words(s["pll_low_local_min_dbm"] - rf_min, U_LO), "rfin_worst_margin against the LO-path uncertainty")
    put("rfin_bound_high", s["pll_high_max_dbm"], "summary.pll_high_max_dbm", U_LO)
    # Z1: the openEMS run of record
    put("z1_cpl", rec["coupling_db"], "record_5p8.coupling_db (openEMS, 35 um copper)", U_CPL, src=cl)
    put("z1_band_lo", rec["coupling_band_db"][0], "record_5p8.coupling_band_db[0]", nd=1, src=cl)
    put("z1_band_hi", rec["coupling_band_db"][1], "record_5p8.coupling_band_db[1]", nd=1, src=cl)
    put("z1_dir", rec["directivity_db"], "record_5p8.directivity_db", nd=0, src=cl)
    put("z1_second", rec["second_method_coupling_db"], "record_5p8.second_method_coupling_db (2D solve)", U_CPL, src=cl)
    put("z1_thin", float(F.get("z1_cpl_thin", R.J("coupler.json")["cases"]["bare"]["spots"]["5.80"]["coupling_db"])),
        "coupler.json cases.bare (zero-thickness copper)", U_CPL, src="coupler.json")
    # the receive front end of the network, with the mixer core of rx_path.py (its formulas, rx_path.nf_both_sidebands)
    import rx_path
    p = RXJ["paths"]["rx_p1"]
    core = [v["g_core_db"] for v in p.values()]
    fe, fe_lo, fe_hi = s["rx1_gain_typ_5p8_db"], s["rx1_gain_low_min_db"], s["rx1_gain_high_max_db"]
    put("rx_fe_gain", fe, "summary.rx1_gain_typ_5p8_db (to the mixer pins)", U_RX)
    put("rx_fe_nf", s["rx1_nf_fe_typ_db"], "summary.rx1_nf_fe_typ_db", U_RX)
    put("rx_fe_nf_worst", s["rx1_nf_fe_worst_db"], "summary.rx1_nf_fe_worst_db", U_RX)
    put("rx_gain_typ", fe + p["typ"]["g_core_db"], "front end of the network + rx_path's typical core gain", U_RX)
    put("rx_gain_lo", fe_lo + min(core), "the network's lowest front end + rx_path's lowest core gain", U_RX)
    put("rx_gain_hi", fe_hi + max(core), "the network's highest front end + rx_path's highest core gain", U_RX)
    u = lambda x: 10 ** (x / 10)      # noqa: E731
    nf = lambda f, g, c, fn: 10 * math.log10(fn(u(f), u(g), u(c)))      # noqa: E731
    put("rx_nf_typ", nf(s["rx1_nf_fe_typ_db"], fe, p["typ"]["nf_core_ssb_db"], rx_path.nf_both_sidebands),
        "rx_path.nf_both_sidebands on the network's front end", U_RX)
    put("rx_nf_single", nf(s["rx1_nf_fe_typ_db"], fe, p["typ"]["nf_core_ssb_db"], rx_path.nf_single_count),
        "rx_path.nf_single_count on the network's front end", U_RX)
    put("rx_nf_hi", nf(s["rx1_nf_fe_worst_db"], fe_lo, max(v["nf_core_ssb_db"] for v in p.values()), rx_path.nf_both_sidebands),
        "rx_path.nf_both_sidebands, worst front end, lowest gain, worst core", U_RX)
    put("rx_bsb_add", float(F["rx_nf_typ"]) - float(F["rx_nf_single"]), "rx_nf_typ - rx_nf_single", U_RX)
    # the placeholders of the corner table (the user's to set), listed once on the corners slide
    for k in ("tx_rx_isolation_db", "antenna_gain_dbi", "pa_i_vcc1_ma", "split_esl_nh", "mixer_rl_db"):
        put(k + "_lo", f"{CORNERS[k]['lo']:g}", f"data/corners.yaml factors.{k}.lo", src="data/corners.yaml")
        put(k + "_hi", f"{CORNERS[k]['hi']:g}", f"data/corners.yaml factors.{k}.hi", src="data/corners.yaml")
    put("ph_vswr", "2", "data/corners.yaml factors.ant_tx_gamma (|G| 0.333 is VSWR 2)", src="data/corners.yaml")


CORNERS = __import__("yaml").safe_load((HERE / "data" / "corners.yaml").read_text())["factors"]


def main():
    BUILD.mkdir(exist_ok=True)
    facts()
    survey_headlines()
    chart_tx(), chart_iso(), chart_split(), chart_lo(), chart_mixer(), chart_esd(), chart_filter()
    tables()
    methods.draw(types.SimpleNamespace(**globals()))
    (BUILD / "uncertainty.json").write_text(json.dumps({k: {"value": F[k], "uncertainty_db": round(v, 3)} for k, v in UNC.items()}, indent=1))
    import coverage                                                     # tools/coverage.py: the survey (coverage.yaml)
    for k, v in coverage.for_writeup(HERE, {k: str(v) for k, v in F.items()}).items():   # survey facts, build/coverage*.csv
        F[k] = R.D(k, v, "a count of the survey (tools/coverage.py facts)", "coverage.yaml")
    R.write_sources(BUILD / "facts_sources.csv")
    (BUILD / "facts.json").write_text(json.dumps({k: str(v) for k, v in F.items()}, indent=1))
    try:
        deck, builder = deckkit.write_deck(HERE, hooks={"system": system_hook})
    except deckkit.DeckError as e:
        raise SystemExit(f"33_rf_chain: review.yaml: {e}")
    F["n_slides"] = str(len(deck["slides"]))                              # the writeup quotes the slide count
    (BUILD / "facts.json").write_text(json.dumps({k: str(v) for k, v in F.items()}, indent=1))
    print(f"33_rf_chain: {len(deck['slides'])} slides, {len(F)} facts; build/sources.csv (trace one with tools/where.py)")


if __name__ == "__main__":
    main()
