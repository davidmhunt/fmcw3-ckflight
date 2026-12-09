"""Facts, tables, charts and deck.yaml of the RF chain report (ana-03 step 7).

Run by tools/build_report.py with this folder as the working directory. Reads the committed results of the models (tx.json,
overload.json, rx_path.json, splitter.json, coupler.json, level_plan.json, passives.json, stages.csv, levels.csv) through
rfdata.py, the findings register and the requirements, and writes:

    build/facts.json            the numbers of writeup.md ({{fact:NAME}}), each rounded to what its uncertainty allows
    build/facts_sources.csv     every fact to its data file, key, model and model line (rfdata.write_sources)
    build/uncertainty.json      the facts that are levels, with the uncertainty that sets their rounding (tests/test_rf_report.py)
    build/*.png, build/*.csv    the charts, schematic crops, board pictures and tables of the deck and the report
    build/sources.csv           every number of every slide to its data key, model line and inputs (tools/where.py)
    deck.yaml                   the deck (edit this file or methods.py, never deck.yaml)

Nothing here computes a result of the analysis: every number is read from the files of the models (rebuilt by
`./run --native python3 analysis/33_rf_chain/run.py`); only the commentary is written here, in methods.py and in writeup.md.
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

import methods  # noqa: E402  (the Methods section)
import rfdata as R  # noqa: E402  (the stored results and the fact recorder)
import where  # noqa: E402  (tools/where.py: build/sources.csv)

NAVY, TEAL, RED, AMBER, GREEN, GREY, BLUE = "#012169", "#007a87", "#c0392b", "#f9a825", "#2e7d32", "#7f8c8d", "#1f5fbf"
MEETS, MARGINAL, GAP, NOTYET, DECIDE, INFO = "Meets", "Marginal", "Gap", "Not checked yet", "Decision needed", "Information"
UNSETTLED = "Unsettled: PA compresses first"     # a table cell for a linear level past the PA's 1 dB point (not a deck status)
STATUS_COL = {MEETS: GREEN, MARGINAL: AMBER, GAP: RED, NOTYET: GREY, DECIDE: BLUE, INFO: GREY}
TEMPLATE = "reports/templates/CPSL@Duke_Template.pptx"


def req_numbers():
    """Requirement numbers as in the table of docs/requirements.md (REQ-04 is Requirement 4)."""
    out = {}
    for line in (REPO / "docs" / "requirements.md").read_text().splitlines():
        m = re.match(r"\| REQ-(\d\d) \| ([^|]+) \|", line)
        if m:
            out[m.group(2).strip().lower()] = int(m.group(1))
    return out


REQ = req_numbers()
TAG_TX, TAG_BAND = f"Requirement {REQ['tx power']}", f"Requirement {REQ['band and chirp bandwidth']}"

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


# --------------------------------------------------------------------------------------------- status of each row, from the data
def judge(margin, scale=3.0):
    """Gap below the limit, Marginal inside 3 dB of it, Meets otherwise (docs/design-review-decks.md)."""
    return GAP if margin < 0 else (MARGINAL if margin < scale else MEETS)


def verdict_words(margin, unc):
    """The status of a margin with the uncertainty beside it: a margin smaller than its uncertainty (either sign) is said to be within it."""
    word = judge(margin)
    return f"{word}, within the uncertainty" if abs(margin) < unc else word


def statuses():
    """The status of each bottom-line row: judged from the data at the worst case where a limit applies; a row whose answer is
    a choice is Decision needed, one whose number is unpublished is Not checked yet."""
    tx = judge(min(v["margin_db"] for v in TXJ["judged"].values()))
    ov = judge(min(OVJ["rx"]["rx_p1"][c]["limiting_p1db"]["margin_db"] for c in ("typ", "tol_high", "temp_high")))
    lo = judge(LP["lo"]["three_cases"]["worst_local"]["margin_db"])
    # the splitter row: a choice (decision 3) while the PLL input holds at the worst case; a Gap once the worst case (the splitter bound
    # on the VCO minimum at the clamped local temperature) is under the PLL's minimum
    pll_m = LP["pll"]["three_cases"]["worst_local"]["margin_db"]
    split = GAP if pll_m < 0 else DECIDE
    return {"tx": tx, "overload": ov, "split": split, "lo": lo, "mixer": DECIDE, "pin9": DECIDE, "esd": DECIDE, "harm": NOTYET, "rest": MEETS}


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
    arrow(9.1, y, 10.8, y, f"{F['tx_typ']} +-{F['tx_unc']}; worst {F['tx_worst']}", dy=-0.5)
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
    arrow(6.25, 3.87, 8.3, 2.13, f"LO {F['lo_typ']} ({F['lo_worst']} to {F['lo_bound_high_cold']} linear)", dx=-0.2, dy=0.15)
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


# --------------------------------------------------------------------------------------------- the deck
class Pos(dict):
    """Slide numbers by key. Until the slide list is assembled a lookup gives a placeholder, replaced afterwards."""
    def __missing__(self, key):
        return f"@@{key}@@"


def _subst(x, table):
    if isinstance(x, str):
        return re.sub(r"@@(\w+)@@", lambda m: str(table[m.group(1)]), x)
    if isinstance(x, list):
        return [_subst(v, table) for v in x]
    if isinstance(x, dict):
        return {k: _subst(v, table) for k, v in x.items()}
    return x


EVALS = [("Stage table", "the level at every node of the TX, LO, PLL and receive paths, typical and at the datasheet minimum and maximum, at 25 C and over the temperature range"),
         ("Splitter", "how far the unterminated PLL arm moves the TX, LO and PLL levels"),
         ("Coupler", "the printed coupler Z1 by a field solve: coupling, directivity, through loss"),
         ("Receive path", "gain and noise figure to the mixer output; the mixer's bias"),
         ("Overload", "TX leakage against each receive stage; the antenna ports' protection"),
         ("TX", "power at the antenna port over temperature, harmonics, the PA's supply pins")]
assert [n for n, _ in EVALS] == methods.NAMES


def deck():
    P = Pos()
    C = types.SimpleNamespace(**globals())
    STATUS_BY = statuses()
    ORDER = ["tx", "overload", "split", "lo", "mixer", "pin9", "esd", "harm", "rest"]
    N = {k: i for i, k in enumerate(ORDER, 1)}
    STATUS = {N[k]: STATUS_BY[k] for k in ORDER}
    DEC_ORDER = ["tx", "overload", "split", "mixer", "pin9", "esd", "harm"]
    D = {k: i for i, k in enumerate(DEC_ORDER, 1)}
    n_gap = sum(s == GAP for s in STATUS.values())
    n_marg = sum(s == MARGINAL for s in STATUS.values())
    n_dec = sum(s == DECIDE for s in STATUS.values())

    def item(key, title, tag_, status, rows, figure, caption, sources, val_w=5.6, fig_h=4.95):
        s = {"layout": "summary", "title": title, "pills": [f"Result: {status}"], "tag": tag_, "rows": rows, "size": 12, "gap": 0.08,
             "sources": sources, "val_w": val_w}
        if figure:
            s.update({"fig_h": fig_h, "figure": figure, "caption": caption})
        return key, s

    def Rw(finding, why, result, limit, margin, how, options, rec, status):
        return [["Finding", finding], ["Why it matters", why], ["Result", result], ["Limit", limit], ["Margin", margin],
                ["How obtained", how], ["Options", options], ["Recommendation", rec], ["Status", status]]

    items = []
    items.append(item("tx", f"TX power {F['tx_typ']} dBm typical, {F['tx_worst']} dBm at the worst case", TAG_TX, STATUS_BY["tx"], Rw(
        f"The typical unit just reaches the requirement at 25 C; with every stage at its datasheet minimum it is {F['tx_margin_min25']} dB short, hot {F['tx_margin_hot']} dB, and with the splitter bound on top {F['tx_margin_worst']} dB.",
        "The radar's range scales with TX power: a low or hot unit loses the range the requirement promised.",
        f"Typical {F['tx_typ']} dBm (+-{F['tx_unc']} dB); minimum {F['tx_min25']} dBm at 25 C, {F['tx_tol_low']} at {F['t_hot']} C, {F['tx_temp_low']} at {F['tx_clamp']} C local; with the splitter bound {F['tx_worst_amb']} dBm at {F['t_hot']} C and {F['tx_worst']} dBm at {F['tx_clamp']} C local; maximum {F['tx_tol_high']} dBm without the splitter bound, at least {F['ov_tx_high']} dBm with it (the PA at its typical 1 dB output point).",
        f"At least {F['tx_req']} dBm at the TX antenna port (the requirement).",
        f"{F['tx_margin_typ']} dB typical, -{F['tx_margin_worst_amb']} dB worst over the ambient, -{F['tx_margin_worst']} dB with the local temperature (every extreme at once); -{F['tx_margin_hot']} dB hot with a matched splitter; the PA's vendor file alone gives {F['tx_s2p']} dBm typical.",
        "Method 6: TX, slide @@m6@@.",
        "The pad U12 from 3 to 0 dB (a part, +3 dB); a PA with more gain (a part choice); state the requirement as typical at 25 C (no cost).",
        "Decide the requirement's basis first; for a worst-case requirement take the 0 dB pad and confirm on the bench.",
        f"Open: your decision (decision {D['tx']})."),
        "tx_cases.png", f"Power at the TX antenna port in each case against the {F['tx_req']} dBm requirement; the bar on the typical case is its uncertainty.",
        "analysis/33_rf_chain/tx.json (judged, cases, uncertainty, variants); qorvo-qpa9501-datasheet p2, p5; adi-hmc431lp4-datasheet p1, p2; docs/findings.md R16"))
    items.append(item("overload", f"The receiver needs {F['iso_worst']} dB of isolation, not {F['iso_placeholder']}", "Isolation target", STATUS_BY["overload"], Rw(
        f"At the {F['iso_placeholder']} dB isolation placeholder the gain block U9 is {F['u9_m_typ']} dB inside its 1 dB point typical and {F['u9_m_worst'].lstrip('-')} dB past it at the worst case.",
        "A compressed receiver loses dynamic range and makes spurious products from the leakage: near targets and the noise floor suffer.",
        f"Leakage at the antenna port {F['leak_typ']} dBm typical, {F['leak_high']} dBm worst; isolation for a 3 dB margin {F['iso_typ']} dB typical, {F['iso_worst']} dB worst.",
        f"A 3 dB margin to the input 1 dB point of every stage (U9 down to {F['u9_ip1_worst']} dBm on its curves at 3.06 V, 0 to 70 C).",
        f"{F['u9_m_worst']} dB at the worst case; {F['iso_derived']} dB of isolation if the mixer's 1 dB point is the lowest derived (its bias is unknown).",
        f"Method 5, slide @@m5@@. TX maximum at {F['ov_tx_max_t']} C with the splitter bound: the PA compressed, at its typical 1 dB output point ({F['ov_pa_out_high']} dBm); saturated power unpublished, so a lower bound.",
        f"Antennas with at least {F['iso_worst']} dB (or {F['iso_derived']}); less PA drive (a dB of margin per dB); a 3 dB pad at each receive port (3 dB of noise figure).",
        f"Make at least {F['iso_worst']} dB the antenna requirement; at bring-up keep the TX on a rated 50 ohm load first.",
        f"Open: your decision (decision {D['overload']})."),
        "iso.png", f"TX-to-RX isolation that keeps a 3 dB margin to compression, against the {F['iso_placeholder']} dB placeholder of the targets.",
        "analysis/33_rf_chain/overload.json (isolation, rx, handover); ti-trf37a73-datasheet p6; docs/findings.md R4, R15"))
    items.append(item("split", f"The open PLL arm moves the TX arm over {F['split_spread']} dB", TAG_BAND, STATUS_BY["split"], Rw(
        "The splitter arm into the PLL input has no termination and the PLL's input impedance is unpublished, so every passive load is possible.",
        "TX power, LO drive and the PLL input all hang on the splitter: the bound decides whether the LO stays inside the mixer's range.",
        f"TX arm {F['split_tx_lo']} to {F['split_tx_hi']} dB (matched {F['split_typ']}); every extreme at once: LO at the mixer down to {F['lo_worst']} dBm (up to {F['lo_bound_high_cold']} dBm, {F['lo_high_label']}), PLL input {F['rfin_worst']} to {F['rfin_bound_high']} dBm.",
        f"Mixer LO {F['lo_min']} to +{F['lo_max']} dBm; PLL input {F['rfin_min']} to {F['rfin_max']} dBm (their datasheets).",
        f"PLL input {F['rfin_worst_margin']} dB at the worst case (bound on the VCO minimum, {F['tx_clamp']} C local): {F['rfin_worst_verdict']} of +-{F['lo_unc']} dB; {F['rfin_worst_amb_margin']} dB at {F['t_hot']} C. LO {F['lo_worst_margin'].lstrip('-')} dB under its minimum.",
        "Method 2: Splitter, slide @@m2@@.",
        f"A 51 ohm shunt at the PLL pin (one part; TX spread {F['term_spread_100']} dB against {F['bare_spread_100']} for a pin of 100 ohm or more, but the PLL input falls to {F['rfin_term_typ']} dBm); or measure the pin.",
        "No shunt: it starves the PLL input. Measure the pin's impedance, the PLL input level and the TX power on the first board, then narrow the bound.",
        f"Open: your decision (decision {D['split']})."),
        "split_options.png", "Left: TX arm range with and without the shunt, by the pin's impedance. Right: the PLL input with each option against its minimum.",
        "analysis/33_rf_chain/splitter.json, level_plan.json (pll.termination_option); adi-adf4158-datasheet p4, p11; docs/findings.md R5, R10"))
    items.append(item("lo", f"LO drive falls up to {F['lo_worst_margin'].lstrip('-')} dB under the mixer minimum", TAG_BAND, STATUS_BY["lo"], Rw(
        f"The coupler Z1 couples {F['z1_cpl']} dB (field solve), not the {F['z1_nominal']} dB of its name: the LO is {F['z1_vs_name']} dB lower than the plan assumed.",
        "Below the LO minimum the mixer's gain and noise figure degrade; the LO sets every receive figure.",
        f"Typical {F['lo_typ']} dBm (with {F['z1_nominal']} dB assumed it was {F['lo_15db_typ']}); {F['lo_low']} dBm at the datasheet minimums, {F['lo_low_hot']} dBm at {F['t_hot']} C, {F['lo_low_local']} dBm at the clamped local temperature of {F['tx_clamp']} C; {F['lo_high_cold']} dBm at the maximums and {F['t_cold']} C.",
        f"{F['lo_min']} to +{F['lo_max']} dBm at the mixer's LO pins (mixer datasheet).",
        f"{F['lo_worst_margin']} dB at the worst case ({F['lo_worst']} dBm: minimums, splitter bound, {F['tx_clamp']} C local), {F['lo_worst_amb_margin']} dB at {F['t_hot']} C; {F['lo_low_local_margin']} dB with a matched splitter, {F['lo_typ_margin']} dB typical. At the maximums with the bound, {F['t_cold']} C, {F['lo_bound_high_cold']} dBm is {F['lo_high_words']}.",
        "Method 3: Coupler, slide @@m3@@; Method 1: Stage table.",
        "More TX drive raises the LO with it (the TX power decision); a closed solder mask over Z1 adds about 1 dB of coupling.",
        "Accept; it follows the TX power decision. Read the LO at the mixer on the first board.",
        "Open: follows the TX power decision (slide @@tx@@)."),
        "lo.png", "LO at the mixer pins at each corner against the mixer's range; the cross is the level with the 15 dB once assumed; hollow: a linear level with the PA past its 1 dB point.",
        "analysis/33_rf_chain/level_plan.json (lo); coupler.json; overload.json (lo.assumed_15db); adi-adl5802-datasheet p3; docs/findings.md R6"))
    items.append(item("mixer", f"The mixer outputs sit at {F['mix_dc_typ']} V, not {F['mix_dc_min']} V or more", TAG_BAND, STATUS_BY["mixer"], Rw(
        f"The IF outputs are biased through 49.9 ohm pull-ups (R51 to R54) where the datasheet asks for chokes and at least {F['mix_dc_min']} V.",
        "The mixer's gain, noise figure and compression are specified only at that bias: below it the receive figures are bounds, not guarantees.",
        f"{F['mix_dc_typ']} V typical, {F['mix_dc_lo']} V at the lowest 5 V; pull-ups {F['pullup_mw']} mW of {F['pullup_rating_mw']} mW; mixer noise figure {F['mix_nf_typ']} to {F['mix_nf_hi']} dB over its bias.",
        f"{F['mix_dc_min']} to 5.25 V at the IF outputs; at least {F['leg_ma']} mA per leg (mixer datasheet).",
        f"{float(F['mix_dc_min']) - float(F['mix_dc_typ']):.1f} V under the range typical.",
        "Method 4: Receive path, slide @@m4@@.",
        "Chokes in series with the pull-ups on a revision (four parts and layout); or keep it and measure the DC, the gain and the compression at bring-up.",
        "Keep it for this board; measure at bring-up and decide the revision on the result.",
        f"Open: your decision (decision {D['mixer']})."),
        "mixer_dc.png", "DC at the mixer's IF outputs against the datasheet's range; with chokes the outputs would sit near the 5 V rail.",
        "analysis/33_rf_chain/rx_path.json (dc, mixer_bounds); adi-adl5802-datasheet p4, p26; docs/findings.md R8, R11, R12"))
    items.append(item("pin9", "The PA's third-stage pin 9 has no supply feed", TAG_TX, STATUS_BY["pin9"], Rw(
        "Pin 9 of the PA U14 holds only its decoupling (C306, C307 with R305); both Qorvo evaluation boards feed it from the third-stage supply of pin 18.",
        "If the package does not join pins 9 and 18 inside, the third stage runs short of supply and the TX power falls; the sheets do not say.",
        "Confirmed from the netlist: no feed on pin 9; pins 18 and 19 are fed behind the bead FB4.",
        "Both evaluation schematics (PA and sibling PA datasheets, page 4) wire pin 9 to the pin-18 supply.",
        "Not a number: the effect of the open pin is unpublished.",
        "Method 6: TX, slide @@m6@@.",
        "Tie pin 9 to the pin-18 net (one short track, a schematic change); a bench test with a wire from C306 to C303 on the first board (minutes); leave it as inherited.",
        "Bench test first; tie it on the next board if the TX power or the PA current changes.",
        f"Open: your decision (decision {D['pin9']})."),
        "m_sch_m6.png", "The PA's supply and pin-9 network on the TX sheet.",
        "analysis/33_rf_chain/tx.json (pin9); qorvo-qpa9501-datasheet p4, p6; qorvo-tqp5525-datasheet p4; docs/findings.md R1"))
    items.append(item("esd", "The antenna ports have no ESD part and no DC return", "Board protection", STATUS_BY["esd"], Rw(
        "The two receive ports and the TX port hold only the connector, the shunt capacitor and the chip pin; nothing returns a static charge to ground.",
        f"The LNAs are rated for {F['esd_lna_v']} V (human body model): a {F['esd_kv']} kV touch at a receive port is {F['esd_ratio']} times that and can end the receiver.",
        f"LNA rated {F['esd_lna_v']} V, PA at least {F['esd_pa_v']} V; a quarter-wave stub ({F['stub_mm']} mm) or a 22 nH inductor costs {F['l22_loss']} dB.",
        "No ESD requirement is set for the project: the kilovolt levels are what-ifs.",
        f"Shunt options: stub {F['stub_loss']} dB, 22 nH {F['l22_loss']} dB, a 0.1 pF diode {F['c01_loss']} dB, a 0.5 pF diode {F['c05_loss']} dB.",
        "Method 5: Overload, slide @@m5@@.",
        "A stub or inductor footprint at each port (layout area, almost no loss, a DC return); a low-capacitance diode (a part); none, with ESD handling.",
        "Set an ESD level; add a stub or inductor at each port either way, since it costs no loss.",
        f"Open: your decision (decision {D['esd']})."),
        "esd_options.png", "Loss of each shunt option over the band; the teal options also return DC to ground.",
        "analysis/33_rf_chain/overload.json (esd, options, dc_return); skyworks-sky65404-datasheet p2; qorvo-qpa9501-datasheet p10; docs/findings.md R14"))
    items.append(item("harm", "The PA's harmonics at the TX port are not published", TAG_TX, STATUS_BY["harm"], Rw(
        f"Through the PA's published roll-off the VCO's harmonics reach the TX port at {F['h2_dbc']} dBc (second) and {F['h3_dbc']} dBc (third) at most; the PA's own harmonics are unpublished.",
        "Emissions at 11 to 18 GHz may break the emission rules the board is used under; there is no filter after the PA.",
        f"VCO harmonics {F['h2_vco']} and {F['h3_vco']} dBc at its output; ceiling at the TX port {F['h2_dbc']} and {F['h3_dbc']} dBc.",
        "None set for the project yet (the emission review); the chart shows candidate limits.",
        f"None to spare for a filter: the TX power has {F['filter_budget']} dB in hand typical, so a filter's passband loss is a TX shortfall.",
        "Method 6: TX, slide @@m6@@.",
        "A filter footprint between Z1 and the TX port (layout; fitted, its loss needs more drive, see decision 1); no filter.",
        "Measure the harmonics on the first board; decide the footprint with the emission limit.",
        f"Open: waiting for data and the limit (decision {D['harm']})."),
        "harm_filter.png", "Filter rejection the VCO ceiling would need for each candidate limit; the PA's own harmonics would add to it.",
        "analysis/33_rf_chain/tx.json (harmonics, filter); adi-hmc431lp4-datasheet p1; qorvo-qpa9501-datasheet p5; docs/findings.md R9, R17"))
    keys_items = dict(items)

    slides = []

    def add(key, s):
        slides.append((key, s))

    add("title", {"layout": "title", "title": "RF chain of the FMCW3 2-RX radar board: levels and margins", "subtitle": "Prepared by: David Hunt", "subtitle_pt": 22})
    add("purpose", {"layout": "summary", "title": "Purpose and scope of the RF chain review", "val_w": 10.0, "size": 12.5, "rows": [
        ["This review", f"The RF chain of the 2-RX board from the VCO to the mixer output: TX power, LO drive, the PLL input, receive gain and noise figure, and the margin to overload, each typical and at its worst case over the datasheets and {F['t_cold']} to {F['t_hot']} C."],
        ["Not covered", "The IF stage, the ADC and the range figure; phase noise; trace impedance and the mask openings; any schematic or layout change."],
        ["Evaluations", [f"{i}. {n}: {w}." for i, (n, w) in enumerate(EVALS, 1)]],
        ["Reading order", "How it was checked, the methods one by one, then the results and the decisions asked of you."]],
        "sources": "analysis/33_rf_chain (runbook); docs/design-review-decks.md"})
    add("method", {"layout": "method", "title": "How it was checked", "steps": [
        {"head": "Read the board", "lines": ["Parts and nets from today's netlist", "Every gain, noise figure and limit with its datasheet page",
                                             "The coupler's copper from the board file"]},
        {"head": "Model each block", "lines": ["A cascade in dB, node by node", "A field solve of the coupler Z1", "Circuit bounds for the splitter"]},
        {"head": "Judge at the corners", "lines": ["Typical; datasheet minimum and maximum", f"Ambient {F['t_cold']} to {F['t_hot']} C, local temperature clamped",
                                                   "Every check at its worst case"]}],
        "rule_head": ["Status", "Means", "What follows"], "rules": [
            [MEETS, "inside its limit at the worst case", "nothing"], [MARGINAL, "inside 3 dB of a limit", "watch it, check on the bench"],
            [GAP, "outside a limit at the worst case", "a decision with options"], [DECIDE, "the answer is a choice", "a row of the decision table"],
            [NOTYET, "a number is missing", "named in Risks and actions"]],
        "sources": "analysis/33_rf_chain/README.md; docs/design-review-decks.md"})
    marks = {"pa": [N["tx"], N["pin9"]], "pad": [N["tx"]], "split": [N["split"]], "pll": [N["split"]], "z1": [N["lo"]], "lopad": [N["lo"]],
             "mixer": [N["lo"], N["mixer"]], "gain": [N["overload"]], "port": [N["esd"]], "sma": [N["harm"], N["esd"]]}
    legend = [(N["tx"], "TX power at the worst case"), (N["overload"], "Isolation the receiver needs"), (N["split"], "Unterminated PLL arm"),
              (N["lo"], "LO drive under the mixer minimum"), (N["mixer"], "Mixer output bias"), (N["pin9"], "PA pin 9 not fed"),
              (N["esd"], "Antenna ports: ESD, DC return"), (N["harm"], "Harmonics not published")]
    chart_system(marks, STATUS, legend)
    add("system", {"layout": "figure", "title": "System picture: the RF chain, its levels and findings", "figure": "rf_chain.png", "width": 12.6,
                   "bullets": ["Drawn from the netlist's chain: levels in dBm, typical with the datasheet range; the numbers are the rows of the bottom line (slide @@bottom@@), coloured by status."],
                   "sources": "analysis/33_rf_chain/stages.csv, levels.csv, tx.json, overload.json, rx_path.json; chain.yaml (checked against kicad/fmcw3.kicad_sch)"})
    corner_rows = [
        ["VCO output", f"{ST['vco']['out_level_min_dbm']} to {ST['vco']['out_level_dbm']} dBm (maximum unpublished); falls when hot", "VCO datasheet, pages 1 and 2", "TX, LO, PLL input"],
        ["PA gain", f"{ST['pa']['gain_min_db']} to {ST['pa']['gain_max_db']} dB, typical {ST['pa']['gain_db']}; at {F['tx_clamp']} C {F['pa_gain_curve_hot']} on the typical curve, {F['pa_gain_hot']} for a minimum unit", "PA datasheet, pages 2 and 5", "TX, LO, leakage"],
        ["Pads", f"3 dB pad {ST['pad_tx']['gain_min_db']} to {ST['pad_tx']['gain_max_db']} dB; 6 dB pad {ST['pad_lo']['gain_min_db']} to {ST['pad_lo']['gain_max_db']} dB", "pad datasheets", "TX, LO"],
        ["Splitter arm", f"{F['split_tx_lo']} to {F['split_tx_hi']} dB with any load at the PLL pin", "Method 2: Splitter", "TX, LO, PLL input"],
        ["Coupler Z1, coupled port", f"{F['z1_cpl_stage_lo']} to {F['z1_cpl_stage_hi']} dB with line loss, over mesh, mask and band", "Method 3: Coupler", "LO"],
        ["Gain block", f"supply {F['gb_pin_lo']} to {F['gb_pin_hi']} V at the pin; 1 dB point down to {F['u9_ip1_worst']} dBm in", "gain block datasheet curves", "overload, receive gain"],
        ["Mixer bias", "VSET over the plotted 2 to 5 V; outputs below the asked bias", "mixer datasheet curves", "receive gain, noise, overload"],
        ["Ambient and local", f"{F['t_cold']} to {F['t_hot']} C; local temperature clamped at {F['tx_clamp']} C", "requirements; power analysis", "every check"],
        ["TX-to-RX isolation", f"{F['iso_placeholder']} dB (a placeholder)", "the targets", "overload"],
        ["Worst case", "every parameter at its unfavourable end at once (datasheet corner, temperature, splitter bound), for each check on its own; reported without and with the local temperature", "the goal's audit rule", "typical and worst columns"]]
    add("corners", {"layout": "table", "title": "Corners: what varies, its range and the worst case", "size": 12, "max_h": 5.3,
                    "head": ["Parameter varied", "Range", "Source", "Used in"], "rows": corner_rows, "widths": [2.5, 5.2, 2.6, 2.3],
                    "sources": "analysis/33_rf_chain/stages.csv (minimum, maximum, minmax_src); splitter.json; coupler.json; rx_path.json"})
    anch = TXJ["anchor"]
    add("anchor", {"layout": "table", "title": "Corners: the anchor each model was compared with", "size": 12, "max_h": 5.0,
                   "head": ["Model", "Anchor", "How close", "What settles it"], "widths": [2.0, 4.4, 3.4, 2.8], "rows": [
                       ["TX power", "The PA's vendor S-parameter file in place of its table gain",
                        f"{anch['typ_sma_dbm']:.1f} dBm against {F['tx_typ']}: {abs(anch['minus_table_db']):.1f} dB lower, carried in the uncertainty", "TX power at the port on the first board"],
                       ["Coupler Z1", "A closed form of about 19 dB; a quarter-wave coupling law",
                        f"{F['z1_cpl']} dB, {float(F['z1_cpl']) - 19:.0f} dB weaker than the closed form; the law fits the solve", "A network analyser on Z1"],
                       ["Mixer gain", "The datasheet's voltage conversion gain with the test losses removed",
                        f"{RXJ['cross_check']['vcg_core_gain_db']:.1f} dB against a highest core gain of {round(RXJ['cross_check']['core_gain_max_db'], 1) + 0.0:.1f} dB", "IF gain at bring-up"],
                       ["Harmonics", "The limiting case: the harmonic meets the chain as the fundamental does",
                        f"{F['h2_vco']} dBc, against a ceiling of {F['h2_dbc']} dBc through the roll-off", "A spectrum analyser to 18 GHz"],
                       ["Upstream board", "No measured TX power, LO or isolation exists for it", "none", "The first board"]],
                   "note": "No anchor is a measurement of this board: every model is checked by a second method in the tests, and the bring-up list names the readings.",
                   "sources": "analysis/33_rf_chain/tx.json (anchor, variants); coupler.json (anchors); rx_path.json (cross_check)"})
    msl, _ = methods.build(C, P)
    for s in msl:
        add("methods_" + str(s.get("title")), s)
    add("results", {"layout": "bullet", "title": "Results and decisions", "bullets": [
        "The bottom line by root cause, the decisions asked of you, the item slides, and the risks and actions."]})

    def row(key, title, dependents, number, consequence, evid):
        return {"n": N[key], "title": title, "why": dependents, "boards": {"text": number}, "change": STATUS[N[key]],
                "bought": {"text": consequence, "small": evid}}

    rows = [
        row("tx", "TX power at the worst case", "Dependents: LO drive and leakage move with it", f"{F['tx_worst']} dBm worst ({F['tx_temp_low']} matched), {F['tx_typ']} typical; {F['tx_req']} asked",
            "Range falls short on a low unit or when hot", "Slide @@tx@@"),
        row("overload", "Isolation the receiver tolerates", "Dependents: the LNA's absolute maximum at bring-up", f"{F['iso_worst']} dB needed, {F['iso_placeholder']} dB placeholder",
            "The gain block compresses on the TX leakage", "Slide @@overload@@"),
        row("split", "Unterminated PLL arm of the splitter", f"Dependents: the PLL input ({F['rfin_worst_margin']} dB at the worst case: {F['rfin_worst_verdict']}); the LO under its minimum",
            f"TX arm {F['split_tx_lo']} to {F['split_tx_hi']} dB", f"TX, LO and the PLL input uncertain by up to {F['split_spread']} dB", "Slide @@split@@"),
        row("lo", "LO drive under the mixer minimum at the worst case", "Dependents: none beyond the TX power", f"{F['lo_worst']} dBm against {F['lo_min']} dBm",
            "The mixer runs below its LO range on a low unit, and hot", "Slide @@lo@@"),
        row("mixer", "Mixer outputs below the asked bias", "Dependents: the mixer's unknown bias setting, its noise figure", f"{F['mix_dc_typ']} V against {F['mix_dc_min']} V",
            "Receive gain and noise are bounds, not guarantees", "Slide @@mixer@@"),
        row("pin9", "PA pin 9 without a supply feed", "Dependents: TX power, PA current", "no feed; the evaluation boards feed it",
            "TX power may be lower than the cascade says", "Slide @@pin9@@"),
        row("esd", "Antenna ports without ESD part or DC return", "Dependents: both receivers, the PA output", f"LNA rated {F['esd_lna_v']} V",
            "A static discharge can end a receiver", "Slide @@esd@@"),
        row("harm", "Harmonics at the TX port", "Dependents: a filter footprint and its loss off the TX power", f"VCO ceiling {F['h2_dbc']} dBc; PA unpublished",
            "Emissions not known until measured", "Slide @@harm@@"),
        row("rest", "Everything else checked", "PA input, LNA maximum at the placeholder, pull-up power, Z1 through loss", f"PA input {F['pa_abs_margin']} dB under its maximum",
            "No action", "Slide @@rest@@")]
    common = {"layout": "outline", "heads": ["#", "Root cause and what depends on it", "Key number", "Status", "Consequence"],
              "col_x": [0.3, 0.85, 6.1, 8.6, 10.5], "col_w": [0.45, 5.2, 2.4, 1.85, 2.7], "row_h": 0.82,
              "sources": "analysis/33_rf_chain model results; docs/findings.md"}
    add("bottom", dict(common, title=f"Bottom line: {n_gap} gaps, {n_marg} marginal, {n_dec} decisions", rows=rows[:5]))
    add("bottom2", dict(common, title="Bottom line (2 of 2)", rows=rows[5:], start=6))
    dec = [
        [f"{D['tx']}. How is the {F['tx_req']} dBm TX power met?",
         f"State it as typical at 25 C: no cost, a hot unit stays {F['tx_margin_hot']} dB short ({F['tx_margin_worst']} with the splitter bound). The pad U12 from 3 to 0 dB: one part, +3 dB, the PA input still under its limit, leakage and LO up 3 dB. A PA with more gain: a part and layout change.",
         "Decide the basis; worst case: the 0 dB pad", "Before the order", "Slide @@tx@@"],
        [f"{D['overload']}. What TX-to-RX isolation must the antennas give?",
         f"At least {F['iso_worst']} dB (a lower bound: the PA's saturated power is unpublished): the antenna and cable design carries it. Less: the receiver compresses at full power. A 3 dB pad at each receive port: two parts, 3 dB of noise figure.",
         f"At least {F['iso_worst']} dB as the antenna requirement","Before the antenna design", "Slide @@overload@@"],
        [f"{D['split']}. Add a 51 ohm shunt at the PLL input?",
         f"Shunt: one part; the TX arm narrows only for a pin above 50 ohm, and the PLL input falls to {F['rfin_term_typ']} dBm, under its minimum. None: no cost, the bound stays until the pin is measured, and the worst case sits {F['rfin_worst_margin']} dB at the PLL minimum ({F['rfin_worst_verdict']}).",
         "No shunt; measure the pin", "Before the order", "Slide @@split@@"],
        [f"{D['mixer']}. Chokes at the mixer's IF outputs?",
         "Chokes in series with R51 to R54: four parts and layout, the outputs reach the asked bias. Keep the 49.9 ohm pull-ups: no cost, the receive figures stay bounds until measured.",
         "Keep; measure at bring-up", "Bring-up", "Slide @@mixer@@"],
        [f"{D['pin9']}. Feed the PA's pin 9?",
         "Tie it to the pin-18 net: a short track and a schematic change. A bench test with a wire first: minutes, no board change. Leave it: no cost, the effect stays unknown.",
         "Bench test, then tie if it matters", "Bring-up", "Slide @@pin9@@"],
        [f"{D['esd']}. Protect the antenna ports?",
         f"A stub or 22 nH inductor at each port: layout area, {F['l22_loss']} dB of loss, a DC return. A 0.1 pF diode: a part, {F['c01_loss']} dB. None: handling care only.",
         "Stub or inductor at each port", "Before the layout", "Slide @@esd@@"],
        [f"{D['harm']}. A harmonic filter footprint after Z1?",
         "A footprint between Z1 and the TX port: layout area; fitted, its loss comes off the TX power. None: no cost, harmonics unknown until measured.",
         "Decide with the emission limit", "Before the layout", "Slide @@harm@@"]]
    add("decisions", {"layout": "table", "title": "Decisions: options, cost and consequence", "size": 12, "max_h": 5.3,
                      "head": ["Decision", "Options, with the cost and consequence of each", "Recommendation", "Needed by", "Evidence"],
                      "rows": dec, "widths": [2.4, 5.7, 2.0, 1.4, 1.1],
                      "sources": "docs/findings.md R1, R4, R5, R8, R9, R14, R16; analysis/33_rf_chain model results"})
    for key in ORDER[:-1]:
        add(key, keys_items[key])
    rest_rows = [
        ["PA input against its maximum", f"{F['pa_in_worst']} dBm worst (maximum corner with the splitter bound)", "+5 dBm (PA datasheet)", f"{F['pa_abs_margin']} dB"],
        ["LNA input against its absolute maximum", f"{F['leak_high']} dBm worst at the placeholder isolation (with the splitter bound, the PA at its typical 1 dB output point: a lower bound)",f"+{F['lna_absmax']} dBm (LNA datasheet)", f"{F['lna_abs_margin']} dB"],
        ["Mixer pull-up dissipation", f"{F['pullup_mw']} mW worst (the mixer's own 100 ohm loads share the current)",f"{F['pullup_rating_mw']} mW at {F['t_hot']} C (resistor rating)", f"{float(F['pullup_rating_mw']) - float(F['pullup_mw']):.0f} mW"],
        ["Coupler Z1 through loss", f"{F['z1_through']} dB with its line loss", "0.5 dB the TX cascade assumes", f"{0.5 - float(F['z1_through']):.1f} dB"]]
    add("rest", {"layout": "table", "title": "The rest meets its limits", "tag": TAG_TX, "size": 12, "max_h": 4.6,
                 "head": ["Check", "Result", "Limit", "Margin"], "rows": rest_rows, "widths": [3.2, 3.8, 3.0, 2.6],
                 "note": "Result: Meets. Each is a worst-case figure with its condition named.",
                 "sources": "analysis/33_rf_chain/tx.json, overload.json, level_plan.json, rx_path.json, coupler.json"})
    risks = [
        ["TX power basis and drive", N["tx"], "You", "Decide the requirement's basis; before the order"],
        ["TX power over temperature and frequency", N["tx"], "Layout", "Measure at the port at 0, 25 and 70 C on the first board"],
        ["Isolation the antennas give", N["overload"], "You", f"Set {F['iso_worst']} dB in the antenna design; measure at low drive first"],
        ["PA off-state gain and the leakage delay", N["overload"], "Layout", "Measure the LO with the PA off and the leakage beat at bring-up"],
        ["LO drive under the mixer minimum at the worst case", N["lo"], "Layout", "Read the LO at the mixer pins on the first board at 0, 25 and 70 C ambient; bring-up"],
        ["Loss in the LO path (pad, coupler)", N["lo"], "You", "Decide whether to take loss out (a smaller LO pad, a stronger coupler) or to accept and measure; before the order"],
        ["PLL input impedance and level (worst case at its minimum)", N["split"], "Layout", "Network analyser at the PLL pin and the PLL input level hot, then rerun the splitter bound; bring-up"],
        ["Mixer bias voltage and output DC", N["mixer"], "Layout", "Measure at the mixer at bring-up, then rerun the receive model"],
        ["Pin 9 bench test", N["pin9"], "Layout", "Wire from C306 to C303, compare TX power and PA current; bring-up"],
        ["ESD level and port footprints", N["esd"], "You", "Set a level; before the layout"],
        ["Harmonics at the TX port", N["harm"], "Layout", "Spectrum analyser to 18 GHz through a rated attenuator; bring-up"],
        ["Emission limit for the harmonics", N["harm"], "Analysis", "The emission review sets it; before the layout"]]
    add("risks", {"layout": "table", "title": "Risks and actions: open items and who owns them", "size": 12, "max_h": 5.2,
                  "head": ["Item", "Row", "Owner", "What closes it, and when"], "widths": [4.2, 0.7, 1.3, 6.4],
                  "fill": {2: {"you": "orange", "analysis": "neutral", "layout": "lavender"}}, "rows": [[str(c) for c in r] for r in risks],
                  "sources": "docs/findings.md R1, R4, R5, R8 to R17; analysis/33_rf_chain/README.md"})
    add("backup", {"layout": "bullet", "title": "Backup", "bullets": ["Full tables, the handover to the IF and phase-noise analyses, and how to reproduce."]})
    add("b_stages", {"layout": "table", "title": "Stage table: the TX, LO and receive stages", "size": 10.5, "max_h": 5.3, "table": "stages_deck.csv",
                     "widths": [1.6, 3.6, 1.4, 1.9, 1.0, 1.6, 1.5], "sources": "analysis/33_rf_chain/stages.csv"})
    add("b_levels", {"layout": "table", "title": "TX, LO and PLL input at every level-model corner", "size": 10, "max_h": 4.6, "table": "levels_deck.csv",
                     "widths": [2.8, 1.5, 1.5, 1.3, 1.1, 1.5, 1.4, 1.1],
                     "note": "The level model takes the same six cases as the TX analysis (minimum and maximum figures at 25 C, 70 C, the clamped local temperature and 0 C), and each of the five non-typical ones again with the splitter bound on top; the worst case is the worst row. The pads, balun, DC blocks and Z1 are 25 C figures; its TX column keeps the stage table's 0.5 dB coupler loss. '(linear)': the PA is past its 1 dB point and the level is overstated (TX: at least the PA's 1 dB output power; LO: unsettled). The TX analysis of record is the next slide.",
                     "sources": "analysis/33_rf_chain/level_plan.json (boards.2rx tx, lo, pll, three_cases)"})
    add("b_tx", {"layout": "table", "title": "TX power at the port in every case", "size": 10, "max_h": 4.6, "table": "tx_cases.csv",
                 "widths": [2.4, 0.9, 1.1, 1.1, 3.0, 1.3, 2.0],
                 "note": f"The 'maximum + bound' rows put the PA up to {F['tx_bound_high_past']} dB past its 1 dB input point: their linear level is overstated, but a compressed PA still gives at least its 1 dB output power ({F['tx_at_pa_p1db_lo']} to {F['tx_at_pa_p1db_hi']} dBm at the port), so they meet the minimum; the exact level is unsettled. The low end sets the result.",
                 "sources": "analysis/33_rf_chain/tx.json (cases, bound_cases, judged, three_cases)"})
    add("b_rx", {"layout": "table", "title": "Receive gain and noise figure in every case", "size": 11, "max_h": 4.0, "table": "rx_cases.csv",
                 "widths": [1.8, 2.0, 2.0, 2.4, 2.2, 2.0], "sources": "analysis/33_rf_chain/rx_path.json (paths.rx_p1)"})
    add("b_handover", {"layout": "table", "title": "Handover to the IF and phase-noise analyses", "size": 11, "max_h": 3.6, "table": "handover.csv",
                       "widths": [3.6, 1.3, 1.3, 1.3, 5.0],
                       "note": "The data files are the handover blocks of rx_path.json and overload.json; the leakage holds at the placeholder isolation.",
                       "sources": "analysis/33_rf_chain/rx_path.json (handover); overload.json (handover)"})
    add("b_coupler", {"layout": "table", "title": "Coupler Z1, as built, at the three frequencies", "size": 11, "max_h": 3.0, "table": "coupler_spots.csv",
                      "widths": [1.6, 1.6, 1.8, 1.8, 1.6, 1.8, 2.2], "sources": "analysis/33_rf_chain/coupler.json (cases.bare.spots, lo_drop_from_pa_output_db)"})
    add("b_passives", {"layout": "table", "title": "Passive parts at 5.8 GHz", "size": 11, "max_h": 4.4, "table": "passives_deck.csv",
                       "widths": [3.8, 3.2, 1.4, 1.4, 1.6],
                       "note": "The DC blocks and the shunt are judged against the 0.1 dB the cascade assumes; their losses are in the stage table's bounds.",
                       "sources": "analysis/33_rf_chain/passives.json (checks)"})
    add("repro", {"layout": "steps", "title": "How to reproduce", "steps": [
        {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/33_rf_chain",
         "why": "Reads the stored model results, draws the charts and crops, writes reports/33_rf_chain.pdf, .pptx and _ppt.pdf. About a minute."},
        {"n": 2, "head": "Rerun the models, to their fixed point", "cmd": "./run --native python3 analysis/33_rf_chain/run.py",
         "why": "Every evaluation in order, the stage-table loop until no file changes; --check compares with the committed data; --set NAME=VALUE is a what-if."},
        {"n": 3, "head": "Run the tests", "cmd": "./run uv run pytest tests/test_rf_chain.py tests/test_level_plan.py tests/test_rf_report.py -q",
         "why": "Each headline number against a hand calculation or a second method written in the test."}],
        "sources": "analysis/33_rf_chain/README.md; MANUAL.md"})

    table = {key: i for i, (key, _) in enumerate(slides, 1)}
    names = [str(s.get("title")) for _, s in slides]
    m_a, m_b = names.index("Methods"), names.index("Results and decisions")
    for i, (_, s) in enumerate(slides, 1):
        m = re.match(r"Method (\d+):", str(s.get("tag", "")))
        if m and m_a < i - 1 < m_b:
            table.setdefault(f"m{m.group(1)}", i)
    return [_subst(s, table) for _, s in slides], table


def main():
    BUILD.mkdir(exist_ok=True)
    facts()
    chart_tx(), chart_iso(), chart_split(), chart_lo(), chart_mixer(), chart_esd(), chart_filter()
    tables()
    slides, pos = deck()
    header = "# Written by figures.py and methods.py from the model results; edit those, not this file.\n"
    (HERE / "deck.yaml").write_text(header + yaml.safe_dump(
        {"template": TEMPLATE, "targets": False, "standard": "design-review", "slides": slides}, sort_keys=False, width=200))
    F["n_slides"] = str(len(slides))
    (BUILD / "facts.json").write_text(json.dumps({k: str(v) for k, v in F.items()}, indent=1))
    (BUILD / "uncertainty.json").write_text(json.dumps({k: {"value": F[k], "uncertainty_db": round(v, 3)} for k, v in UNC.items()}, indent=1))
    R.write_sources(BUILD / "facts_sources.csv")
    src = where.build_sources(HERE)
    print(f"33_rf_chain: {len(slides)} slides, {len(F)} facts; {src.relative_to(HERE)} (trace one with tools/where.py)")


if __name__ == "__main__":
    main()
