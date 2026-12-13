"""Facts, tables, charts and deck.yaml of the IF chain and ADC report (ana-04 step 8).

Run by tools/build_report.py with this folder as the working directory. Reads the committed results of the models (sim/*.json) through
ifdata.py and writes:

    build/facts.json            the numbers of writeup.md ({{fact:NAME}}) and of review.yaml ({NAME})
    build/facts_sources.csv     every fact to its data file, key, model and model line
    build/*.png, build/*.csv    the charts, calculation diagrams and tables of the deck and the report
    build/sources.csv           every number of every slide to its data key (written by tools/deckkit.py)
    deck.yaml                   the deck, built by tools/deckkit.py from review.yaml (edit that file, never deck.yaml)

Nothing here computes a result of the analysis: every number is read from the files of the models (rebuilt by the three commands
of README.md); the deck's words are in review.yaml, the report's in writeup.md.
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
import ifdata as R  # noqa: E402

NAVY, TEAL, RED, AMBER, GREEN, GREY, BLUE = "#012169", "#007a87", "#c0392b", "#f9a825", "#2e7d32", "#7f8c8d", "#1f5fbf"
MEETS, MARGINAL, GAP, NOTYET, DECIDE, INFO = "Meets", "Marginal", "Gap", "Not checked yet", "Decision needed", "Information"
STATUS_COL = {MEETS: GREEN, MARGINAL: AMBER, GAP: RED, NOTYET: GREY, DECIDE: BLUE, INFO: GREY}
F = R.F
T, W, WT = "typical", "worst over tolerance", "worst with the local temperature"
A_ASB, A_B2, A_B5, A_B8 = ("as-built FIR (121 taps, decimate 20)", "band-limited, as built (2 MSPS)", "band-limited, required (5 MSPS)",
                           "band-limited, stretch (8 MSPS)")
DEC_ASB, DEC_B5, DEC_B8 = "as built", "band-limited, required rate", "band-limited, stretch rate"


def _power_methods():
    spec = importlib.util.spec_from_file_location("power_methods", REPO / "analysis" / "31_power" / "methods.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


block_diagram = _power_methods().block_diagram


def r10(x: float) -> str:
    """A range rounded to 10 m: the model's uncertainty (losses, antenna gain and cross-section are placeholders) is larger."""
    if x is None:                   # no range inside the window reaches the detection SNR (ana-04 audit rerun: the as-built worst case)
        return "none"
    return f"{round(float(x), -1):.0f}"


# --------------------------------------------------------------------------------------------- the facts
def facts():
    ic, nz, dc, hd, rg, op = ("if_chain.json", "noise.json", "decimator.json", "headroom.json", "range.json", "options.json")
    R.V("t_cold", hd, ("inputs", "ambient_c", 0), "{:.0f}")
    R.V("t_hot", hd, ("inputs", "ambient_c", 1), "{:.0f}")
    # IF response (if_chain.json: LTspice AC with the corner search; V200 reference)
    for tag, key in (("100", "100 kHz"), ("1m", "1 MHz"), ("max", "if_max"), ("str", "if_max_stretch")):
        R.V(f"g{tag}_typ", ic, ("probes", key, "typ_db"))
        R.V(f"g{tag}_lo", ic, ("probes", key, "worst_lo_db"))
        R.V(f"g{tag}_hi", ic, ("probes", key, "worst_hi_db"))
        R.V(f"g{tag}_wtlo", ic, ("probes", key, "wt_lo_db"))
        R.V(f"g{tag}_wthi", ic, ("probes", key, "wt_hi_db"))
    R.V("ro_typ", ic, ("probes", "if_max", "rolloff_typ_db"), neg=True)
    R.V("ro_lo", ic, ("probes", "if_max", "rolloff_worst_lo_db"), neg=True)
    R.V("f3lo", ic, ("response", "f_minus3db_low_hz"), "{:.1f}", 1e-3)
    R.V("f3hi", ic, ("response", "f_minus3db_high_hz"), "{:.2f}", 1e-6)
    R.V("f_peak", ic, ("response", "peak_hz"), "{:.0f}", 1e-3)
    R.V("model_vs_analytic", ic, ("model_vs_analytic", "max_diff_db_to_1MHz"), "{:.1f}")
    R.V("model_vs_analytic_max", ic, ("model_vs_analytic", "max_diff_db_to_if_max_stretch"), "{:.1f}")
    for k, p in (("cm_typ", ("common_mode", "sim_pin_cm_v", "vcm_typ")), ("cm_hi", ("common_mode", "worst_hi_v")), ("cm_hi_wt", ("common_mode", "worst_hi_local_temperature_v")),("cm_lo", ("common_mode", "worst_lo_v")),
                 ("cm_lim_lo", ("common_mode", "limit_lo_v")), ("cm_lim_hi", ("common_mode", "limit_hi_v")), ("cm_m_lo", ("common_mode", "margin_lo_v")),
                 ("cm_m_hi", ("common_mode", "margin_hi_v"))):
        R.V(k, ic, p, "{:.2f}")
    # the old linear swing run (x3 tone, VDD 2.7 V) is no longer quoted: the overdrive record is large_signal.py (finding I12)
    sv = json.loads((HERE / "sim" / "survey.json").read_text())
    ro = json.loads((HERE / "sim" / "restart_options.json").read_text())
    hl = sv["headlines"]
    for k, v, fmt in (("hr_own", hl["headroom_10m"]["own_alone_db"], "{:.1f}"), ("hr_inh", hl["headroom_10m"]["inherited_alone_db"], "{:.1f}"),
                      ("hr_inh_sh", hl["headroom_10m"]["inherited_db"], "{:.1f}"), ("hr_spread", hl["headroom_10m"]["spread_db"], "{:.1f}"),
                      ("rg_own", hl["range_bandlimited"]["own_alone_m"], None), ("rg_inh", hl["range_bandlimited"]["inherited_alone_m"], None),
                      ("rg_asb_own", hl["range_as_built"]["own_alone_m"], None), ("rg_asb_bot", hl["range_as_built"]["window_bottom_m"], None),
                      ("nf_own", hl["nf_100khz"]["own_alone_db"], "{:.1f}"), ("nf_inh", hl["nf_100khz"]["inherited_alone_db"], "{:.1f}"),
                      ("iso_step", ro["iso_no_clip_db"], "{:.1f}"),
                      ("disc_typ", ro["discard"]["no_clip"]["typ"]["n_after_fir"], "{:d}"),
                      ("disc_w", ro["discard"]["no_clip"]["tol_high"]["n_after_fir"], "{:d}"),
                      ("disc_n", ro["samples_per_ramp"], "{:d}"),
                      ("disc_snr_w", ro["discard"]["no_clip"]["tol_high"]["cost_after_fir"]["snr_loss_db"], "{:.1f}"),
                      ("fir_rise", sv["fir_words"]["floor_rise_db"]["typ"], "{:.1f}"),
                      ("fir_rise_w", sv["fir_words"]["floor_rise_db"]["min"], "{:.1f}")):
        F[k] = R.D(k, r10(v) if fmt is None else fmt.format(v), "the survey's split and restart options (ana-04 audit)",
                   "sim/survey.json; sim/restart_options.json")
    R.V("settle_keep", ic, ("settling", 0, "nonlin_resid_lsb_max"), "{:.2f}")
    R.V("settle_reset", ic, ("settling", 1, "nonlin_resid_lsb_max"), "{:.2f}")
    R.V("settle_r200", ic, ("settling", 3, "nonlin_resid_lsb_max"), "{:.2f}")
    R.V("ron_nom", ic, ("settling", 0, "ron_ohm"), "{:.0f}")
    R.V("ron_high", ic, ("settling", 3, "ron_ohm"), "{:.0f}")
    R.V("pin_noise_nv", nz, ("adc_pins_nv", "typ"), "{:.0f}")
    # noise (noise.json)
    for tag, key in (("100", "100 kHz"), ("max", "if_max")):
        for c, ck in (("typ", T), ("w", W), ("wt", WT)):
            R.V(f"nf{tag}_{c}", nz, ("nf_analog", ck, key, "nf_both_db"))
    R.V("nfc_typ", nz, ("nf_analog", T, "100 kHz", "nf_mixer_chain_both_db"))
    R.V("nfc_w", nz, ("nf_analog", W, "100 kHz", "nf_mixer_chain_both_db"))
    R.V("nfc_wt", nz, ("nf_analog", WT, "100 kHz", "nf_mixer_chain_both_db"))
    R.V("nfs_typ", nz, ("nf_analog", T, "100 kHz", "nf_single_db"))
    R.V("nfadd_typ", nz, ("nf_analog", T, "100 kHz", "if_adc_added_db"))
    R.V("nfadd_wt", nz, ("nf_analog", WT, "100 kHz", "if_adc_added_db"))
    R.V("mix_nv", nz, ("mixer", "typ", "v200_nv"), "{:.0f}")
    R.V("mix_nv_lo", nz, ("mixer", "tol_low", "v200_nv"), "{:.0f}")
    R.V("mix_nv_hi", nz, ("mixer", "tol_high", "v200_nv"), "{:.0f}")
    R.V("if_nv", nz, ("if_stage_v200_nv", "typ", "100 kHz"), "{:.0f}")
    R.V("adc_nv", nz, ("adc_v200_nv", "typ", "100 kHz"), "{:.0f}")
    for tag, key in (("asb", A_ASB), ("b2", A_B2), ("b5", A_B5), ("b8", A_B8)):
        for c, ck in (("typ", T), ("w", W), ("wt", WT)):
            R.V(f"fl_{tag}_{c}", nz, ("floors", ck, key, "band_integrated_dbfs", "total"))
    for c, ck in (("typ", T), ("w", W), ("wt", WT)):
        a = R.get(nz, ("floors", ck, A_ASB, "band_integrated_dbfs", "total"))
        b = R.get(nz, ("floors", ck, A_B2, "band_integrated_dbfs", "total"))
        R.D(f"excess_{c}", f"{a - b:.1f}", f"floors.{ck}: as-built FIR minus band-limited 2 MSPS integrated floor", nz)
    for src, key in (("mix", "mixer"), ("if", "IF stage"), ("adc", "ADC")):
        R.V(f"fl_{src}_typ", nz, ("floors", T, A_B5, "band_integrated_dbfs", key))
        R.V(f"fl_{src}_w", nz, ("floors", W, A_B5, "band_integrated_dbfs", key))
    R.V("dens_typ", nz, ("floors", T, A_B5, "points_dbfs_per_hz", "100 kHz", "total"))
    R.V("dens_w", nz, ("floors", W, A_B5, "points_dbfs_per_hz", "100 kHz", "total"))
    R.V("dens_asb_typ", nz, ("floors", T, A_ASB, "points_dbfs_per_hz", "100 kHz", "total"))
    R.V("dens_asb_w", nz, ("floors", W, A_ASB, "points_dbfs_per_hz", "100 kHz", "total"))
    R.V("fold100", nz, ("fold_factor", "points", "100 kHz", "fold_factor_db_vs_bandlimited"))
    R.V("fold900", nz, ("fold_factor", "points", "900 kHz", "fold_factor_db_vs_bandlimited"))
    R.V("fir_pb", nz, ("fir", "gain_5MHz_db"), "{:.0f}")
    R.V("fir_100", nz, ("fir", "gain_100kHz_db"), "{:.1f}")
    # decimator (decimator.json)
    R.V("need_nc", dc, ("requirement", "required 5 MSPS", "typical", "flat_no_credit_db"))
    R.V("need8_nc", dc, ("requirement", "stretch 8 MSPS", "typical", "flat_no_credit_db"))
    R.V("need_cr_typ", dc, ("requirement", "required 5 MSPS", "typical", "flat_with_credit_db"))
    R.V("need_cr_w", dc, ("requirement", "required 5 MSPS", "worst over tolerance", "flat_with_credit_db"))
    R.V("asb_need", dc, ("requirement", "as built 2 MSPS", "typical", "flat_no_credit_db"))
    asb = "as built (fir_hpf_400khz_gain16, 121 taps)"
    R.V("asb_rej", dc, ("filters", asb, "metrics", "stop_rejection_db"))
    R.V("asb_ripple", dc, ("filters", asb, "metrics", "pass_ripple_db"))
    R.V("asb_droop", dc, ("filters", asb, "metrics", "pass_droop_at_w_db"))
    R.V("asb_taps", dc, ("filters", asb, "taps"), "{:.0f}")
    R.V("asb_dec", dc, ("filters", asb, "decimation"), "{:.0f}")
    R.V("cand_taps", dc, ("filters", "candidate, required rate", "taps"), "{:.0f}")
    R.V("cand_rej", dc, ("filters", "candidate, required rate", "metrics", "stop_rejection_db"))
    R.V("cand_ripple", dc, ("filters", "candidate, required rate", "metrics", "pass_ripple_db"), "{:.2f}")
    R.V("cand_droop", dc, ("filters", "candidate, required rate", "metrics", "pass_droop_at_w_db"), "{:.2f}", neg=True)
    R.V("cand_dec", dc, ("filters", "candidate, required rate", "decimation"), "{:.0f}")
    R.V("cand_excess", dc, ("filters", "candidate, required rate", "excess_noise_db", "typical", "integrated_db"), "{:.3f}")
    R.V("cand8_taps", dc, ("filters", "candidate, stretch rate", "taps"), "{:.0f}")
    R.V("cand8_rej", dc, ("filters", "candidate, stretch rate", "metrics", "stop_rejection_db"))
    R.V("cand8_dec", dc, ("filters", "candidate, stretch rate", "decimation"), "{:.0f}")
    R.V("fir20_taps", dc, ("filters", "fir20.coe at the required rate", "taps"), "{:.0f}")
    R.V("fir20_ripple", dc, ("filters", "fir20.coe at the required rate", "metrics", "pass_ripple_db"), "{:.0f}")
    R.V("fir20_rej2", dc, ("filters", "fir20.coe at 2 MSPS (120 taps)", "metrics", "stop_rejection_db"))
    R.V("fir20_excess5", dc, ("filters", "fir20.coe at the required rate", "excess_noise_db", "typical", "integrated_db"), "{:.0f}")
    R.V("allow_db", dc, ("allowance_db",))
    R.V("alias_lim5", dc, ("limits", "alias_rejection_db", 0))
    R.V("alias_lim8", dc, ("limits", "alias_rejection_db", 1))
    R.V("buck_lo", dc, ("tones", "fsw_hz", "min"), "{:.2f}", 1e-6)
    R.V("buck_typ", dc, ("tones", "fsw_hz", "typ"), "{:.2f}", 1e-6)
    R.V("buck_hi", dc, ("tones", "fsw_hz", "max"), "{:.2f}", 1e-6)
    R.V("fold_lo", dc, ("tones", "fold_back", "f_hz", 0), "{:.2f}", 1e-6)
    R.V("fold_hi", dc, ("tones", "fold_back", "f_hz", 2), "{:.2f}", 1e-6)
    R.V("fold_vin", dc, ("tones", "fold_back", "vin_v"), "{:.1f}")
    # headroom and consistency (headroom.json)
    R.V("fs_typ", hd, ("cases", "typical", "p_full_scale_dbm", "151953"))
    R.V("fs_w", hd, ("cases", W, "p_full_scale_dbm", "151953"))
    R.V("fs2_typ", hd, ("cases", "typical", "p_full_scale_dbm", "2e+06"))
    R.V("fs2_w", hd, ("cases", W, "p_full_scale_dbm", "2e+06"))
    for i, rr in enumerate(("10", "30", "100")):
        R.V(f"hr{rr}_typ", hd, ("cases", "typical", "returns", i, "headroom_db"))
        R.V(f"hr{rr}_w", hd, ("cases", W, "returns", i, "headroom_db"))
        R.V(f"hr{rr}_wt", hd, ("cases", WT, "returns", i, "headroom_db"))
    R.V("fs_wt", hd, ("cases", WT, "p_full_scale_dbm", "151953"))
    R.V("leak_wt", hd, ("cases", WT, "leakage", "target_set max", "level_dbfs"))
    R.V("isoneed_wt", hd, ("cases", WT, "leakage", "target_set max", "isolation_for_full_scale_db"), "{:.1f}")
    R.V("hr_range", hd, ("cases", "typical", "returns", 0, "range_m"), "{:.0f}")
    # the leakage (the audit's independent check, gap 7): the typical row at the corner table's typical delay (1.0 ns, the
    # "target_set typ" beat), the 10 ns case at the typical figures named apart, the worst the search over the delays
    # (survey.py headlines.leakage_target_set names the delay it lands on)
    R.V("leak_typ", hd, ("cases", "typical", "leakage", "target_set typ", "level_dbfs"))
    R.V("leak10_typ", hd, ("cases", "typical", "leakage", "target_set max", "level_dbfs"))
    R.V("leak_w", hd, ("cases", W, "leakage", "target_set max", "level_dbfs"))
    R.V("isoneed_typ", hd, ("cases", "typical", "leakage", "target_set typ", "isolation_for_full_scale_db"), "{:.1f}")
    R.V("isoneed10_typ", hd, ("cases", "typical", "leakage", "target_set max", "isolation_for_full_scale_db"), "{:.1f}")
    R.V("isoneed_w", hd, ("cases", W, "leakage", "target_set max", "isolation_for_full_scale_db"), "{:.1f}")
    R.V("leakb_typ", hd, ("cases", "typical", "leakage", "as_built typ", "level_dbfs"), "{:.0f}")
    R.V("leakb_w", hd, ("cases", W, "leakage", "as_built max", "level_dbfs"), "{:.0f}")
    R.V("iso_ph", hd, ("inputs", "isolation_db"), "{:.0f}")
    R.V("flat_typ", hd, ("consistency", "flatness", "typ", "spread_over_band_db"))
    R.V("flat_lo", hd, ("consistency", "flatness", "lo", "spread_over_band_db"))
    R.V("flat_lo_wt", hd, ("consistency", "flatness", "lo_wt", "spread_over_band_db"))
    R.V("flat_hi", hd, ("consistency", "flatness", "hi", "spread_over_band_db"))
    R.V("flat_lim", hd, ("consistency", "flatness_limit_db"))
    R.V("within_typ", hd, ("consistency", "flatness", "typ", "highest_f_within_2db_hz"), "{:.2f}", 1e-6)
    R.V("within_lo", hd, ("consistency", "flatness", "lo", "highest_f_within_2db_hz"), "{:.0f}", 1e-3)
    R.V("spread100", hd, ("consistency", "corner_spread_db", "100000"), "{:.1f}")
    R.V("spread2m", hd, ("consistency", "corner_spread_db", "2e+06"), "{:.1f}")
    R.V("ramp_min", hd, ("consistency", "ramp", "ramp_min_for_max_range_s"), "{:.1f}", 1e3)
    R.V("beat_max", hd, ("consistency", "ramp", "beat_at_max_range_hz"), "{:.1f}", 1e-6)
    R.V("nyq", hd, ("consistency", "required_rate", "nyquist_hz"), "{:.1f}", 1e-6)
    R.V("ifmax", hd, ("inputs", "if_max_hz"), "{:.1f}", 1e-6)
    R.V("ifstr", hd, ("inputs", "if_max_stretch_hz"), "{:.1f}", 1e-6)
    R.V("fs_req", hd, ("inputs", "sample_rate_hz"), "{:.1f}", 1e-6)
    R.V("fs_asb", hd, ("consistency", "as_built", "fs_hz"), "{:.1f}", 1e-6)
    R.V("nyq_asb", hd, ("consistency", "as_built", "nyquist_hz"), "{:.1f}", 1e-6)
    R.V("hp_asb", hd, ("consistency", "as_built", "fir_highpass_3db_hz"), "{:.0f}", 1e-3)
    R.D("nyq_margin", f"{float(F['nyq']) - float(F['ifmax']):.1f}", "nyq - ifmax", hd)
    R.V("if_min", hd, ("inputs", "if_min_hz"), "{:.0f}", 1e-3)
    # range (range.json)
    R.V("bw_mhz", rg, ("chirp", "bandwidth_hz"), "{:.0f}", 1e-6)
    R.V("ramp_ms", rg, ("chirp", "ramp_s"), "{:.0f}", 1e3)
    R.V("res_m", rg, ("chirp", "resolution_m"), "{:.2f}")
    R.V("ant_gain", rg, ("antenna_gain_dbi",), "{:.0f}")
    R.V("rcs", rg, ("rcs_m2",), "{:.0f}")
    R.V("snr_det", rg, ("snr_detect_db",), "{:.0f}")
    R.V("loss_tot", rg, ("loss_total_db",))
    R.V("loss_hann", rg, ("losses_db", "window (Hann)"), "{:.1f}")
    R.V("loss_scal", rg, ("losses_db", "scalloping (Hann, worst)"), "{:.1f}")
    R.V("kt0", rg, ("kt0_dbm_hz",))
    R.V("rg_lim", rg, ("limits", "max_range_m_open"), "{:.0f}")
    for c, ck in (("typ", "typical"), ("w", W), ("wt", WT)):
        R.D(f"rg_asb_{c}", r10(R.get(rg, ("cases", ck, "decimators", DEC_ASB, "ramps", "1", "quoted_range_m"))), f"cases.{ck} as built, ramp 1 ms, rounded to 10 m", rg)
        R.D(f"rg_b5_{c}", r10(R.get(rg, ("cases", ck, "decimators", DEC_B5, "ramps", "1", "quoted_range_m"))), f"cases.{ck} band-limited required, ramp 1 ms, rounded to 10 m", rg)
        R.V(f"txr_{c}", rg, ("cases", ck, "tx_dbm"))
    R.D("rg_req_b5", r10(R.get(rg, ("worst_at_required_tx", "decimators", DEC_B5, "quoted_range_m"))), "worst_at_required_tx band-limited, rounded to 10 m", rg)
    R.D("rg_req_asb", r10(R.get(rg, ("worst_at_required_tx", "decimators", DEC_ASB, "quoted_range_m"))), "worst_at_required_tx as built, rounded to 10 m", rg)
    R.D("rg_top", r10(R.get(rg, ("limits", "range_per_ms_at_if_max_m"))), "range whose beat is if_max, per ms of ramp, rounded to 10 m", rg)
    R.V("tx_req", rg, ("limits", "tx_power_dbm_required"))
    R.V("snr_top_typ", rg, ("cases", "typical", "decimators", DEC_B5, "ramps", "1", "snr_at_band_top_db"), "{:.0f}")
    R.V("nf_ant", rg, ("cases", "typical", "decimators", DEC_B5, "nf_antenna_db", "100 kHz"), "{:.0f}")
    R.V("win_top_asb", rg, ("cases", "typical", "decimators", DEC_ASB, "window_hz", 1), "{:.0f}", 1e-3)
    R.V("win_bot_asb", rg, ("cases", "typical", "decimators", DEC_ASB, "window_hz", 0), "{:.0f}", 1e-3)
    # options (options.json)
    ob = ("options", "as built")
    R.V("ob_ro", op, (*ob, "rolloff_if_max_vs_100k_db", "typ"), neg=True)
    R.V("k_imp", op, ("options", "impedance k=0.25", "parameter"), "{:.2f}")
    R.V("imp_nf_typ", op, ("options", "impedance k=0.25", "delta_vs_as_built", "nf_100k_typ_db"), neg=True)
    R.V("imp_nf_w", op, ("options", "impedance k=0.25", "delta_vs_as_built", "nf_100k_worst_db"), neg=True)
    R.V("imp_nfmax_w", op, ("options", "impedance k=0.25", "delta_vs_as_built", "nf_if_max_worst_db"), neg=True)
    R.V("imp_gain", op, ("options", "impedance k=0.25", "delta_vs_as_built", "gain_100k_typ_db"), neg=True)
    R.V("imp_fs", op, ("options", "impedance k=0.25", "delta_vs_as_built", "full_scale_at_antenna_port_shift_db"))
    R.V("imp_floor_typ", op, ("options", "impedance k=0.25", "delta_vs_as_built", "floor_typ_db"), neg=True)
    R.V("imp_floor_w", op, ("options", "impedance k=0.25", "delta_vs_as_built", "floor_worst_db"), neg=True)
    R.V("imp_load", op, ("options", "impedance k=0.25", "amp_load_ohm_per_leg"), "{:.0f}")
    R.V("ob_load", op, ("options", "as built", "amp_load_ohm_per_leg"), "{:.0f}")
    R.V("g2_nf_w", op, ("options", "gain Rf x2", "delta_vs_as_built", "nf_100k_worst_db"), neg=True)
    R.V("g2_fs", op, ("options", "gain Rf x2", "delta_vs_as_built", "full_scale_at_antenna_port_shift_db"), neg=True)
    R.V("g05_nf_w", op, ("options", "gain Rf x0.5", "delta_vs_as_built", "nf_100k_worst_db"))
    R.V("g05_fs", op, ("options", "gain Rf x0.5", "delta_vs_as_built", "full_scale_at_antenna_port_shift_db"))
    R.V("cf2_ro", op, ("options", "alias Cf x2", "rolloff_if_max_vs_100k_db", "typ"), neg=True)
    R.V("cf2_nf", op, ("options", "alias Cf x2", "delta_vs_as_built", "nf_if_max_worst_db"))
    R.V("l2_ro", op, ("options", "alias L x2", "rolloff_if_max_vs_100k_db", "typ"), neg=True)
    R.V("l2_nf", op, ("options", "alias L x2", "delta_vs_as_built", "nf_if_max_worst_db"))
    R.V("en_typ", op, ("lt6232", "en_typ"), "{:.1f}", 1e9)
    R.S("lt6232_sheet", R.get(op, ("lt6232", "sheet")), "options.json lt6232.sheet")
    R.S("fw_commit", R.get(nz, ("fw_commit",))[:7], "noise.json fw_commit")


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


def chart_gain():
    """Gain of the IF chain against frequency: typical, the envelope of the corner curves, the band and the fold bands."""
    s = R.J("if_sim.json")["corners"]
    f = np.array(s["typ"]["f"])
    curves = np.array([s[k]["gain_db"] for k in s if k.startswith("c")])
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.fill_between(f / 1e6, curves.min(0), curves.max(0), color=TEAL, alpha=0.25, label="corner envelope (tolerance, supply, 70 C)")
    ax.plot(f / 1e6, s["typ"]["gain_db"], color=NAVY, lw=2, label="typical, 25 C")
    ax.axvspan(float(F["if_min"]) / 1e3, float(F["ifmax"]), color=GREEN, alpha=0.08, label="IF band of the requirement")
    ax.axvline(float(F["ifstr"]), color=GREY, ls=":", label="goal band edge")
    ax.set_xscale("log")
    ax.set_xlim(0.01, 30)
    ax.set_ylim(-45, 20)
    ax.set_xlabel("Frequency (MHz)", fontsize=10)
    ax.set_ylabel("Gain re the mixer's V200 (dB)", fontsize=10)
    ax.legend(fontsize=9, frameon=False, loc="lower left")
    style(ax)
    save(fig, "m_gain.png")


def chart_floors():
    """Integrated noise floor, 20 kHz to the band edge, for each decimator, typical and worst; the source split at the required rate."""
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.2, 4.6), gridspec_kw={"width_ratios": [1.3, 1]})
    names = [("as-built FIR", "asb"), ("band-limited 2 MSPS", "b2"), ("band-limited 5 MSPS", "b5"), ("band-limited 8 MSPS", "b8")]
    x = np.arange(len(names))
    a.plot(x - 0.08, [float(F[f"fl_{t}_typ"]) for _, t in names], "o", ms=10, color=NAVY, label="typical")
    a.plot(x + 0.08, [float(F[f"fl_{t}_wt"]) for _, t in names], "s", ms=10, color=RED, label="worst with the local temperature")
    a.grid(axis="y", alpha=0.3)
    a.set_xticks(x, [n.replace(" ", "\n", 1) if "band" in n else n for n, _ in names], fontsize=9)
    a.set_xlim(-0.5, 3.5)
    a.set_ylim(-80, -50)
    a.set_ylabel("Noise floor, band integrated (dBFS)", fontsize=10)
    a.legend(fontsize=9, frameon=False, loc="upper right")
    style(a)
    src = [("mixer", "mix"), ("IF stage", "if"), ("ADC", "adc")]
    xs = np.arange(len(src))
    b.plot(xs - 0.08, [float(F[f"fl_{k}_typ"]) for _, k in src], "o", ms=10, color=NAVY, label="typical")
    b.plot(xs + 0.08, [float(F[f"fl_{k}_w"]) for _, k in src], "s", ms=10, color=RED, label="worst over tolerance")
    b.grid(axis="y", alpha=0.3)
    b.set_xlim(-0.5, 2.5)
    b.set_xticks(xs, [n for n, _ in src], fontsize=10)
    b.set_ylim(-90, -60)
    b.set_ylabel("By source at the required rate (dBFS)", fontsize=10)
    style(b)
    save(fig, "m_floors.png")


def chart_range():
    r = R.J("range.json")
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ramps = sorted(r["cases"]["typical"]["decimators"][DEC_B5]["ramps"], key=float)
    x = [float(k) for k in ramps]
    for case, col, ls in (("typical", NAVY, "-"), (WT, RED, "-")):
        for dec, mk, lab in ((DEC_B5, "o", "band-limited 5 MSPS"), (DEC_ASB, "s", "as-built decimator")):
            y = [r["cases"][case]["decimators"][dec]["ramps"][k]["quoted_range_m"] or np.nan for k in ramps]
            ax.plot(x, y, color=col, ls=ls, marker=mk, alpha=1.0 if dec == DEC_B5 else 0.5, label=f"{'typical' if case == 'typical' else 'worst'}, {lab}")
    ax.axhline(float(F["rg_lim"]), color=GREEN, ls="--", label="range placeholder of the targets")
    ax.set_xscale("log")
    ax.set_xticks(x, [f"{v:g}" for v in x])
    ax.minorticks_off()
    ax.set_ylim(0, 2000)
    ax.set_xlabel("Ramp time (ms)", fontsize=10)
    ax.set_ylabel("Range at the detection SNR (m)", fontsize=10)
    ax.legend(fontsize=8.5, frameon=False, ncol=2, loc="upper left")
    style(ax)
    save(fig, "m_range.png")


def chart_alias():
    fig, ax = plt.subplots(figsize=(11, 4.4))
    names = ["as-built FIR\n(2 MSPS)", "firmware repo's fir20.coe\n(2 MSPS)", "candidate, 59 taps\n(5 MSPS)", "candidate, 31 taps\n(8 MSPS)"]
    vals = [float(F["asb_rej"]), float(F["fir20_rej2"]), float(F["cand_rej"]), float(F["cand8_rej"])]
    ax.bar(names, vals, color=[RED, AMBER, GREEN, GREEN])
    ax.axhline(float(F["need_nc"]), color=NAVY, ls="--", label="required at 5 MSPS, no credit for the analog roll-off")
    ax.axhline(float(F["need_cr_typ"]), color=TEAL, ls="--", label="with the credit, typical")
    ax.axhline(float(F["need_cr_w"]), color=GREY, ls="--", label="with the credit, worst corner")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("Stop-band rejection (dB)", fontsize=10)
    ax.legend(fontsize=9, frameon=False, loc="upper left")
    style(ax)
    save(fig, "m_alias.png")


def chart_headroom():
    h = R.J("headroom.json")
    fig, ax = plt.subplots(figsize=(11, 4.4))
    for case, col, lab in (("typical", NAVY, "typical"), (W, RED, "worst (highest gain, highest TX power)"),
                           (WT, AMBER, "worst with the local temperature")):
        rr = h["cases"][case]["returns"]
        ax.plot([r["range_m"] for r in rr], [r["headroom_db"] for r in rr], marker="o", color=col, label=lab)
    ax.axhline(0, color="black", lw=1)
    ax.set_xscale("log")
    ax.set_xlabel(f"Range of a {F['rcs']} square metre target (m)", fontsize=10)
    ax.set_ylabel("Headroom below ADC full scale (dB)", fontsize=10)
    ax.legend(fontsize=9, frameon=False)
    style(ax)
    save(fig, "m_headroom.png")


def chart_options():
    o = R.J("options.json")["options"]
    names = [("impedance k=0.25", "network impedance x0.25"), ("impedance k=0.5", "network impedance x0.5"), ("gain Rf x2", "gain +6 dB"),
             ("gain Rf x0.5", "gain -6 dB"), ("alias Cf x2", "alias Cf x2"), ("alias L x2", "alias L x2")]
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.2, 4.4))
    y = np.arange(len(names))
    a.barh(y, [o[k]["delta_vs_as_built"]["nf_100k_worst_db"] for k, _ in names], color=TEAL)
    a.set_yticks(y, [n for _, n in names], fontsize=9)
    a.set_xlabel("Change of the worst noise figure at 100 kHz (dB)", fontsize=10)
    a.axvline(0, color="black", lw=0.8)
    a.invert_yaxis()
    style(a)
    b.barh(y, [o[k]["delta_vs_as_built"]["gain_if_max_typ_db"] - o[k]["delta_vs_as_built"]["gain_100k_typ_db"] for k, _ in names], color=AMBER)
    b.set_yticks(y, [])
    b.set_xlabel("Change of the roll-off from 100 kHz to the band edge (dB)", fontsize=10)
    b.axvline(0, color="black", lw=0.8)
    b.invert_yaxis()
    style(b)
    save(fig, "m_options.png")


def chart_system(marks, status, legend):
    """The receive path from the mixer to the decimated output as one diagram: parts (refdes), the typical figure on each link and the
    bottom-line row numbers where the findings sit."""
    fig, ax = plt.subplots(figsize=(13.0, 4.2))
    ax.set_xlim(0, 13)
    ax.set_ylim(0.6, 5.4)
    ax.axis("off")

    def box(key, x, y, w, title, ref):
        ax.add_patch(FancyBboxPatch((x - w / 2, y - 0.4), w, 0.8, boxstyle="round,pad=0.02,rounding_size=0.08", fc="#f4f6fa", ec=NAVY, lw=1.6))
        ax.text(x, y + 0.13, title, ha="center", va="center", fontsize=10, weight="bold", color=NAVY)
        ax.text(x, y - 0.17, ref, ha="center", va="center", fontsize=8.6, color="#333333")
        for k, n in enumerate(marks.get(key, [])):
            cx, cy = x + w / 2 - 0.05 - 0.32 * k, y + 0.55
            ax.add_patch(Circle((cx, cy), 0.15, color=STATUS_COL[status[n]], zorder=5))
            ax.text(cx, cy, str(n), ha="center", va="center", fontsize=9, color="white", weight="bold", zorder=6)

    def arrow(x0, x1, y, label=""):
        ax.annotate("", xy=(x1, y), xytext=(x0, y), arrowprops=dict(arrowstyle="-|>", color="#222222", lw=1.2))
        if label:
            ax.text((x0 + x1) / 2, y - 0.5, label, ha="center", va="top", fontsize=8.6, color="#222222")

    y = 3.9
    ax.text(0.1, 5.15, "Receive path 1 (path 2 the same): from the mixer output to the decimated samples", fontsize=10, weight="bold", color=NAVY)
    box("mixer", 0.95, y, 1.6, "Mixer", "U29, pull-ups R51-R54")
    box("net", 3.15, y, 2.1, "IF filter", "L12-L15, C9 C13 C16 C36-C38")
    box("amp", 5.65, y, 1.7, "IF amplifier", "U45, R26-R31, C33-C40")
    box("adc", 8.0, y, 1.6, "ADC", "U8, 40 MSPS")
    box("fir", 10.15, y, 1.7, "Decimator", "FPGA U30, FIR")
    box("out", 12.15, y, 1.4, "Output", "to the host")
    arrow(1.75, 2.2, y)
    arrow(4.1, 4.8, y)
    arrow(6.5, 7.2, y)
    arrow(8.8, 9.3, y)
    arrow(11.0, 11.45, y)
    for x, lines in ((3.15, [f"corners {F['f3lo']} kHz, {F['f3hi']} MHz", f"{F['ro_typ']} dB down at {F['ifmax']} MHz"]),
                     (5.65, [f"gain {F['g100_typ']} dB at 100 kHz", f"noise figure {F['nf100_typ']} dB"]),
                     (8.0, [f"common mode {F['cm_lo']} to {F['cm_hi']} V", f"floor {F['fl_b5_typ']} dBFS band-limited"]),
                     (10.15, [f"as built {F['fs_asb']} MSPS", f"needed {F['fs_req']} MSPS"])):
        for k, t in enumerate(lines):
            ax.text(x, y - 0.68 - 0.3 * k, t, ha="center", fontsize=8.8, color="#222222")
    for i, (n, text) in enumerate(legend):
        cx, cy = 0.15 + (i % 3) * 4.35, 2.15 - (i // 3) * 0.32
        ax.add_patch(Circle((cx + 0.1, cy), 0.1, color=STATUS_COL[status[n]]))
        ax.text(cx + 0.1, cy, str(n), ha="center", va="center", fontsize=7.5, color="white", weight="bold")
        ax.text(cx + 0.28, cy, text, va="center", fontsize=8.6, color="#333333")
    fig.tight_layout(pad=0.2)
    fig.savefig(BUILD / "if_chain.png", dpi=170)
    plt.close(fig)


# --------------------------------------------------------------------------------------------- calculation diagrams (methods)
def diagrams():
    block_diagram(BUILD / "m_calc_response.png", [
        ("Inputs", ["Netlist values of L12 to L15, C9 C16 C37 C38, C13 C36, R26 R28 R31 R38, R29 R30 R39 R40, C33 C34 C39 C40, the pull-ups R51 to R54",
                    "Mixer output: current source, leg resistance in parallel with the pull-up; reference V200 (the mixer's voltage into 200 ohm)",
                    f"U45 (LT6232) vendor model; ADC input network of U8; tolerances, temperature {F['t_cold']} to {F['t_hot']} C"]),
        ("Calculation", ["LTspice AC from 1 kHz to 100 MHz at the typical values and at every corner the search found",
                         "A second method: a nodal solve of the same circuit with a single-pole amplifier (tests)",
                         "Every sign combination of the tolerances searched, not assumed"]),
        ("Values used", [f"Gain {F['g100_typ']} dB at 100 kHz ({F['g100_lo']} to {F['g100_hi']} dB over the corners)",
                         f"{F['g1m_typ']} dB at 1 MHz; {F['gmax_typ']} dB at {F['ifmax']} MHz ({F['gmax_lo']} to {F['gmax_hi']})",
                         f"Corners at {F['f3lo']} kHz and {F['f3hi']} MHz; pin common mode {F['cm_lo']} to {F['cm_hi']} V"])])
    block_diagram(BUILD / "m_calc_noise.png", [
        ("Inputs", [f"Mixer chain at V200: {F['mix_nv']} nV per root hertz typical ({F['mix_nv_lo']} to {F['mix_nv_hi']} over the corners), from the RF chain analysis",
                    f"IF stage: {F['if_nv']} nV (resistor and amplifier noise, LTspice)", f"ADC: {F['adc_nv']} nV re V200 ({F['pin_noise_nv']} nV at the pins, its SNR)",
                    "Firmware FIR: the coefficient file of the as-built commit"]),
        ("Calculation", ["Sum of powers at V200, one-sided; noise figure = both sidebands counted as in the RF chain analysis",
                         "Floor at the ADC output = noise through the analog gain, the ADC's flat noise, then the decimator's fold",
                         "Fold factor from the coefficient file: images of the noise over a band-limited decimator"]),
        ("Values used", [f"Noise figure {F['nf100_typ']} dB typical, {F['nf100_wt']} worst at 100 kHz; mixer chain alone {F['nfc_typ']} / {F['nfc_wt']} dB",
                         f"Floor {F['fl_asb_typ']} dBFS as built, {F['fl_b5_typ']} dBFS band-limited at {F['fs_req']} MSPS (typical)",
                         f"Fold factor {F['fold100']} dB at 100 kHz, {F['fold900']} dB at 900 kHz"])])
    block_diagram(BUILD / "m_calc_range.png", [
        ("Inputs", [f"Chirp {F['bw_mhz']} MHz in {F['ramp_ms']} ms; antennas {F['ant_gain']} dBi each; cross-section {F['rcs']} square metre; detection SNR {F['snr_det']} dB",
                    f"TX power {F['txr_typ']} dBm typical, {F['txr_w']} worst, {F['txr_wt']} hot (RF chain analysis); noise figure from the noise method",
                    f"Losses {F['loss_tot']} dB: Hann window {F['loss_hann']}, scalloping {F['loss_scal']}; atmosphere, polarisation: none taken"]),
        ("Calculation", ["Received power from the radar equation at the carrier; floor = thermal density + noise figure at the beat frequency",
                         "Range = the largest where the SNR at its beat frequency stays above the detection SNR",
                         "Cut at the band top of the decimator: a beat above the alias limit is never quoted as range"]),
        ("Values used", [f"Band-limited: {F['rg_b5_typ']} m typical, {F['rg_b5_wt']} m worst with the local temperature",
                         f"As built: {F['rg_asb_typ']} m typical (cut at the band top), {F['rg_asb_wt']} m worst",
                         f"At the required TX power, worst: {F['rg_req_b5']} m band-limited"])])
    block_diagram(BUILD / "m_calc_alias.png", [
        ("Inputs", [f"Output rate {F['fs_req']} MSPS (as built {F['fs_asb']}); band to {F['ifmax']} MHz; alias limit from the rate",
                    f"Allowance {F['allow_db']} dB of added noise (the user's); analog gain at each image band from the IF response",
                    f"Firmware filter: {F['asb_taps']} taps, decimate {F['asb_dec']} (coefficient file of commit {F['fw_commit']})"]),
        ("Calculation", ["Required stop band = rejection that holds the folded noise of all image bands to the allowance, with and without credit for the analog roll-off",
                         "Each filter: passband ripple and droop, stop-band rejection over the image bands, excess noise",
                         "Least-squares low-pass candidates with 16-bit coefficients"]),
        ("Values used", [f"Required {F['need_nc']} dB (no credit), {F['need_cr_typ']} typical and {F['need_cr_w']} worst with credit",
                         f"As built {F['asb_rej']} dB; candidate {F['cand_rej']} dB with {F['cand_taps']} taps",
                         f"Buck tone {F['buck_lo']} to {F['buck_hi']} MHz lands in band"])])
    block_diagram(BUILD / "m_calc_headroom.png", [
        ("Inputs", [f"ADC full scale one volt peak per side; IF gain curve and the highest-gain corner",
                    f"Receive gain to the mixer output and TX power per case from the RF chain analysis; antennas {F['ant_gain']} dBi",
                    f"Return of a {F['rcs']} square metre target at {F['hr_range']} m and beyond; leakage at {F['iso_ph']} dB isolation (placeholder)"]),
        ("Calculation", ["Power at the antenna port that fills the converter = full scale less the gain to the pins, at each beat frequency",
                         "Return and leakage levels through the same gain, in dB below full scale",
                         "Isolation for full scale = TX power less the leakage the converter can take"]),
        ("Values used", [f"Full scale at the antenna port {F['fs_typ']} dBm typical, {F['fs_wt']} dBm worst with the local temperature ({F['fs_w']} dBm over tolerance and supply alone)",
                         f"Headroom at {F['hr_range']} m {F['hr10_typ']} dB typical, {F['hr10_wt']} dB worst with the local temperature ({F['hr10_w']} dB over tolerance and supply alone)",
                         f"Steady leakage {F['leak_typ']} dBFS typical (1 ns), {F['leak_wt']} dBFS worst (10 ns); isolation for full scale {F['isoneed_typ']} / {F['isoneed_wt']} dB"])])
    block_diagram(BUILD / "m_calc_options.png", [
        ("Inputs", ["The same nodal model with its own noise solve (pull-up, input, feedback and series resistors; amplifier voltage and current noise)",
                    f"Amplifier noise from the datasheet ({F['lt6232_sheet']}): {F['en_typ']} nV per root hertz typical"]),
        ("Variants", ["Network impedance scaled with the capacitors the other way, so the corners stay",
                      "Feedback resistor scaled for gain; alias capacitors and inductors scaled for the roll-off",
                      "Each variant's tolerance envelope searched again"]),
        ("Deltas against the as-built row", [f"Impedance x{F['k_imp']}: noise figure {F['imp_nf_typ']} dB lower typical, {F['imp_nf_w']} dB worst at 100 kHz",
                                             f"Gain x2: {F['g2_fs']} dB less headroom, {F['g2_nf_w']} dB lower noise figure",
                                             f"Alias capacitors x2: {F['cf2_ro']} dB roll-off at the band edge against {F['ob_ro']} dB"])])


# --------------------------------------------------------------------------------------------- tables
def tables():
    nz, dc, op, rg = (R.J(n) for n in ("noise.json", "decimator.json", "options.json", "range.json"))
    ic = R.J("if_chain.json")
    write_csv("gain.csv", ["Frequency", "Typical (dB)", "Lowest corner (dB)", "Highest corner (dB)", "Lowest, local temperature (dB)", "Highest, local temperature (dB)"],
              [[lab, f"{ic['probes'][k]['typ_db']:.1f}", f"{ic['probes'][k]['worst_lo_db']:.1f}", f"{ic['probes'][k]['worst_hi_db']:.1f}",
                f"{ic['probes'][k]['wt_lo_db']:.1f}", f"{ic['probes'][k]['wt_hi_db']:.1f}"]
               for k, lab in (("100 kHz", "100 kHz"), ("1 MHz", "1 MHz"), ("if_max", f"{F['ifmax']} MHz (requirement)"),
                              ("if_max_stretch", f"{F['ifstr']} MHz (goal)"))])
    rows = []
    for ck, lab in ((T, "typical"), (W, "worst over tolerance"), (WT, "worst with the local temperature")):
        for key, nm in ((A_ASB, "as-built FIR"), (A_B2, "band-limited, 2 MSPS"), (A_B5, "band-limited, 5 MSPS"), (A_B8, "band-limited, 8 MSPS")):
            fl = nz["floors"][ck][key]["band_integrated_dbfs"]
            rows.append([lab, nm, f"{fl['mixer']:.1f}", f"{fl['IF stage']:.1f}", f"{fl['ADC']:.1f}", f"{fl['total']:.1f}"])
    write_csv("floors.csv", ["Case", "Decimator", "Mixer (dBFS)", "IF stage (dBFS)", "ADC (dBFS)", "Total (dBFS)"], rows)
    rows = []
    for ck, lab in ((T, "typical"), (W, "worst over tolerance"), (WT, "worst with the local temperature")):
        for key, nm in ((A_ASB, "as-built FIR"), (A_B2, "band-limited, 2 MSPS"), (A_B5, "band-limited, 5 MSPS"), (A_B8, "band-limited, 8 MSPS")):
            pt = nz["floors"][ck][key]["points_dbfs_per_hz"]["100 kHz"]
            rows.append([lab, nm, f"{pt['mixer']:.1f}", f"{pt['IF stage']:.1f}", f"{pt['ADC']:.1f}", f"{pt['total']:.1f}"])
    write_csv("floors_density.csv", ["Case", "Decimator", "Mixer (dBFS/Hz)", "IF stage (dBFS/Hz)", "ADC (dBFS/Hz)", "Total (dBFS/Hz)"], rows)
    rows = []
    for ck, lab in (("typical", "typical"), (W, "worst over tolerance"), (WT, "worst with the local temperature")):
        c = rg["cases"][ck]
        for dec, nm in ((DEC_ASB, "as built, 2 MSPS"), (DEC_B5, "band-limited, 5 MSPS"), (DEC_B8, "band-limited, 8 MSPS")):
            d = c["decimators"][dec]["ramps"]["1"]
            rows.append([lab, f"{c['tx_dbm']:.1f}", nm, r10(d["quoted_range_m"] or 0) if d["quoted_range_m"] else "none", f"{d['snr_at_band_top_db']:.0f}",
                         d["limited_by"].split(" (")[0]])
    write_csv("ranges.csv", ["Case", "TX power (dBm)", "Decimator", "Range, 1 ms ramp (m)", "SNR at the band top (dB)", "Limited by"], rows)
    rows = []
    for k, v in dc["filters"].items():
        m = v["metrics"]
        rows.append([k.replace("fir_hpf_400khz_gain16, ", ""), v["rate"], f"{v['taps']}", f"{m['pass_ripple_db']:.2f}", f"{m['pass_droop_at_w_db']:.2f}",
                     f"{m['stop_rejection_db']:.1f}", f"{v['excess_noise_db']['typical']['integrated_db']:.2f}",
                     "yes" if v["meets_credit_requirement"] else "no"])
    write_csv("filters.csv", ["Filter", "Rate", "Taps", "Ripple (dB)", "Droop at the edge (dB)", "Stop band (dB)", "Excess noise (dB)", "Meets the requirement"], rows)
    rows = []
    for k, v in op["options"].items():
        if k == "as built":
            continue
        d = v["delta_vs_as_built"]
        rows.append([k, f"{d['gain_100k_typ_db']:+.1f}", f"{d['nf_100k_typ_db']:+.1f}", f"{d['nf_100k_worst_db']:+.1f}", f"{d['nf_if_max_worst_db']:+.1f}",
                     f"{d['floor_worst_db']:+.1f}", f"{d['full_scale_at_antenna_port_shift_db']:+.1f}"])
    write_csv("options.csv", ["Option", "Gain 100 kHz (dB)", "NF 100 kHz typ (dB)", "NF 100 kHz worst (dB)", "NF band edge worst (dB)", "Floor worst (dB)",
                              "Full scale at the port (dB)"], rows)
    rows = []
    for r_ in dc["tones"]["rows"]:
        if r_["harmonic"] != 1:
            continue
        rt = r_["rates"]
        rows.append([r_["case"], f"{r_['f_hz'] / 1e6:.2f}", f"{r_['analog_gain_db']:.1f}", f"{rt['as built 2 MSPS']['lands_hz'] / 1e6:.2f}",
                     "yes" if rt["as built 2 MSPS"]["in_band"] else "no", f"{rt['required 5 MSPS']['lands_hz'] / 1e6:.2f}",
                     "yes" if rt["required 5 MSPS"]["in_band"] else "no"])
    write_csv("tones.csv", ["Tone", "Frequency (MHz)", "Analog gain (dB)", "Lands at 2 MSPS (MHz)", "In band", "Lands at 5 MSPS (MHz)", "In band"], rows)
    h = R.J("headroom.json")["cases"]
    write_csv("headroom.csv", ["Range (m)", "Headroom typical (dB)", "Headroom worst (dB)", "Headroom worst, local temperature (dB)"],
              [[f"{a['range_m']:.0f}", f"{a['headroom_db']:.1f}", f"{b['headroom_db']:.1f}", f"{c['headroom_db']:.1f}"]
               for a, b, c in zip(h["typical"]["returns"], h[W]["returns"], h[WT]["returns"])])


# --------------------------------------------------------------------------------------------- the deck
CHECK_MARKS = {"net": ["flat", "restart"], "amp": ["imp", "nf", "thermal", "u45supply"],
               "adc": ["cm", "settle", "headroom", "leak", "overdrive", "clock", "ctrl", "ovdd"], "fir": ["decim", "rate", "floor", "buck"],
               "out": ["range", "nyq"]}
LEGEND = [("decim", "Decimator rejection"), ("flat", "IF flatness"), ("headroom", "Headroom at the ADC"), ("leak", "TX leakage at the ADC"),
          ("range", "Range to set"), ("imp", "IF network impedance"), ("buck", "Buck tone in band"), ("settle", "ADC settling"),
          ("nf", "Receive noise figure (information)"), ("restart", "Ramp-start step: samples spoiled"),
          ("overdrive", "Converter pins under overdrive"), ("thermal", "U45, U8, U39 temperatures"), ("clock", "Clock high level"),
          ("ctrl", "Enable and shutdown levels"), ("ovdd", "OVDD margin"), ("u45supply", "U45 supply margin"),
          ("rate", "Output rate"), ("floor", "Folded floor")]


def deep_dives(sv, ls):
    """Facts and tables of the survey's deep dives (the restart step, the overdrive at the converter's pins, the temperatures
    of U45, U8 and U39, the logic levels into U8): every number read from sim/survey.json, large_signal.json and
    restart_options.json (the audit's independent check, gaps 1, 2, 7 and 9)."""
    ro = json.loads((HERE / "sim" / "restart_options.json").read_text())
    src = "sim/survey.json; sim/large_signal.json; sim/restart_options.json"
    lk = sv["headlines"]["leakage_target_set"]
    g, u8, u39 = sv["u45_grade"], sv["u8_grade"], sv["u39"]
    od = ls["overdrive"]
    li, ov = sv["logic_in"], sv["rails"]["ovdd"]
    ncl, plc = ro["discard"]["no_clip"], ro["discard"]["placeholder"]
    vals = {
        "sv_restart_typ_dbfs": "%+.1f" % ls["chirp"]["as_built typ"]["typ"]["linear_peak_dbfs"],
        "leak_dly_typ": "%.1f" % lk["typ_delay_ns"], "leak_dly_w": "%.0f" % lk["worst_delay_ns"],
        "leak_dly_db": "%.1f" % lk["inherited_delay_db"],
        "iso_clean": "%.0f" % ro["iso_all_clean_after_fir_db"],
        "disc_snr_typ": "%.1f" % ncl["typ"]["cost_after_fir"]["snr_loss_db"],
        "disc_res_typ": "%.2f" % ncl["typ"]["cost_after_fir"]["resolution_as_built_m"],
        "disc_res_w": "%.2f" % ncl["tol_high"]["cost_after_fir"]["resolution_as_built_m"],
        "disc_res_full": "%.2f" % ncl["typ"]["cost_after_fir"]["resolution_full_m"],
        "disc_ph_w": "%d" % plc["tol_high"]["n_after_fir"],
        "dcb10_n": "%d" % ro["dc_block"]["x10"]["tol_high"]["n_after_fir"],
        "dcb10_g": "%.1f" % ro["dc_block"]["x10"]["gain_change_at_min_beat_db"],
        "dcb10_fc": "%.0f" % (ro["dc_block"]["x10"]["low_3db_hz"] * 1e-3),
        "paon_lo": "%+.0f" % min(v["linear_peak_dbfs"] for r in ro["pa_on"].values() for v in r.values()),
        "paon_hi": "%+.0f" % max(v["linear_peak_dbfs"] for r in ro["pa_on"].values() for v in r.values()),
        "od_pin": "%.2f" % sv["overdrive"]["pin_max_worst_v"], "od_lim": "%.2f" % sv["overdrive"]["absmax_worst_v"],
        "od_over": "%.2f" % (sv["overdrive"]["pin_max_worst_v"] - sv["overdrive"]["absmax_worst_v"]),
        "od_va": "%.3f" % ls["meta"]["va_v"]["max"],
        "od_vdd": "%.2f" % ls["meta"]["vdd_v"]["min"],
        "od_ma": "%.2f" % od["od_32"]["clamp_high_peak_ma"], "od_rec18": "%.0f" % od["od_18"]["recovery_to_1lsb_us"],
        "od_rec32": "%.0f" % od["od_32"]["recovery_to_1lsb_us"],
        "u45_tl": "%.0f" % g["t_local_typ_c"], "u45_tlw": "%.0f" % g["t_local_worst_c"], "u45_rate": "%.0f" % g["rated_max_c"],
        "u45_p": "%.0f" % (g["p_typ_w"] * 1e3), "u45_pw": "%.0f" % (g["p_worst_w"] * 1e3), "u45_th": "%.0f" % g["theta_ja_c_per_w"],
        "u45_rise": "%.1f" % g["rise_typ_c"], "u45_risew": "%.1f" % g["rise_worst_c"],
        "u45_tj": "%.0f" % g["tj_typ_c"], "u45_tjw": "%.0f" % g["tj_worst_c"], "u45_tjmax": "%.0f" % g["tj_max_c"],
        "u8_tl": "%.0f" % u8["t_local_typ_c"], "u8_tlw": "%.0f" % u8["t_local_worst_c"], "u8_rate": "%.0f" % u8["rated_max_c"],
        "u39_tl": "%.0f" % u39["t_local_typ_c"], "u39_tlw": "%.0f" % u39["t_local_worst_c"],
        "va_min": "%.3f" % sv["u45_supply"]["min_v"], "va_rec": "%.1f" % sv["u45_supply"]["rec_min_v"],
        "va_m": "%.3f" % sv["u45_supply"]["margin_v"], "va_mpct": "%.1f" % sv["u45_supply"]["margin_pct_of_min"],
        "ovdd_typ": "%.3f" % ov["typ_v"], "ovdd_w": "%.3f" % ov["max_v"], "ovdd_lim": "%.1f" % ov["rec_max_v"],
        "ovdd_m": "%.3f" % (ov["rec_max_v"] - ov["max_v"]), "ovdd_tight": "%.2f" % (0.1 * ov["rec_max_v"]),
        "lg_hi": "%.3f" % li["high_typ_v"], "lg_hiw": "%.3f" % li["high_worst_v"], "lg_lim": "%.3f" % li["absmax_worst_v"],
        "lg_m": "%.3f" % li["margin_worst_v"], "va_tight": "%.1f" % (0.1 * sv["u45_supply"]["rec_min_v"]),
        "fs_unc": "%.2f" % sv["system"]["uncertainty"]["headroom_db"], "fs_err": "%.1f" % sv["reference"]["fs_error_worst_pct"],
        "rg_unc": "%.0f" % sv["system"]["range"]["uncertainty_m"],
        "settle_lim": "%.1f" % sv["settle_limit_lsb"],
        "od_lo": "%+.0f" % od["od_18"]["level_dbfs"], "od_hi": "%+.0f" % od["od_32"]["level_dbfs"],
        "od_pin18": "%.2f" % sv["overdrive"]["pin_max_typ_v"], "sv_restart_w": "%d" % sv["restart"]["usable_worst"],
        "va_typ": "%.3f" % sv["rails"]["va"]["typ_v"],
    }
    for k, v in vals.items():
        F[k] = R.D(k, v, "the survey's deep dives (survey.py, large_signal.py, restart_options.py)", src)
    write_csv("restart.csv", ["Option against the ramp-start step", "Typical", "Worst", "Cost"], [
        ["Isolation for the step under full scale (dB)", "", f"{ro['iso_no_clip_db']:.1f}", "the antennas carry it"],
        ["Isolation for every sample clean after the FIR (dB)", "", f"{ro['iso_all_clean_after_fir_db']:.0f}", "not reachable by antennas alone"],
        [f"Discard at {ro['iso_no_clip_db']:.1f} dB (samples of {ro['samples_per_ramp']} after the FIR)", f"{ncl['typ']['n_after_fir']}",
         f"{ncl['tol_high']['n_after_fir']}", f"SNR -{ncl['typ']['cost_after_fir']['snr_loss_db']:.1f} / -{ncl['tol_high']['cost_after_fir']['snr_loss_db']:.1f} dB; "
         f"resolution {ncl['typ']['cost_after_fir']['resolution_as_built_m']:.2f} / {ncl['tol_high']['cost_after_fir']['resolution_as_built_m']:.2f} m"],
        [f"Discard at the {ro['isolation_db_placeholder']:.0f} dB placeholder (after the FIR)", f"{plc['typ']['n_after_fir']}",
         f"{plc['tol_high']['n_after_fir']}", "the pins clip: nothing usable"],
        ["PA kept on through the gap (linear peak, dBFS)", "", f"{vals['paon_lo']} to {vals['paon_hi']}", "worse: the step moves to the return"],
        [f"DC blocks a tenth (corner {vals['dcb10_fc']} kHz; samples after the FIR)", f"{ro['dc_block']['x10']['typ']['n_after_fir']}",
         f"{ro['dc_block']['x10']['tol_high']['n_after_fir']}", f"{vals['dcb10_g']} dB at the lowest as-built beat; the step is not lower"]])
    write_csv("overdrive.csv", ["Tone at the pins", "Pin maximum (V)", "Limit, 3V0 low + 0.3 V (V)", "Over (V)", "Clamp current (mA)",
                                "Recovery to 1 LSB (us)"],
              [[f"+{od[k]['level_dbfs']:.0f} dBFS", f"{od[k]['pin_max_v']:.2f}", vals["od_lim"],
                f"{od[k]['pin_max_v'] - sv['overdrive']['absmax_worst_v']:.2f}", f"{od[k]['clamp_high_peak_ma']:.2f}",
                f"{od[k]['recovery_to_1lsb_us']:.0f}"] for k in ("od_18", "od_32")])
    write_csv("thermal.csv", ["Part", "Specified to (C)", "Board-local, typical (C)", "Board-local, worst (C)", "Junction estimate (C)"], [
        ["U45 LT6232CGN", vals["u45_rate"], vals["u45_tl"], vals["u45_tlw"],
         f"{vals['u45_tj']} / {vals['u45_tjw']} ({vals['u45_p']} / {vals['u45_pw']} mW x {vals['u45_th']} C/W; TJMAX {vals['u45_tjmax']})"],
        ["U8 LTC2292IUP", vals["u8_rate"], vals["u8_tl"], vals["u8_tlw"], "in the local figure (a heat source of the power analysis)"],
        ["U39 LP5907", "125", vals["u39_tl"], vals["u39_tlw"], "in the local figure (a heat source of the power analysis)"]])
    write_csv("levels.csv", ["Pins of U8", "Driven from", "High, typical (V)", "High, worst (V)", "Limit (V)", "Margin (V)"], [
        ["CLKA, CLKB, MUX", "U6 through R15 (3V3D)", vals["lg_hi"], vals["lg_hiw"], f"{vals['lg_lim']} (VDD + 0.3 V)", vals["lg_m"]],
        ["OE1, OE2, SHDN1, SHDN2", "FPGA, LVCMOS33 (3V3D)", vals["lg_hi"], vals["lg_hiw"], f"{vals['lg_lim']} (VDD + 0.3 V)", vals["lg_m"]],
        ["OVDD", "3V3D", vals["ovdd_typ"], vals["ovdd_w"], f"{vals['ovdd_lim']} (recommended)", vals["ovdd_m"]]])


def system_hook(rows: dict, status: dict) -> None:
    legend = []
    seen = set()
    for cid, text in LEGEND:
        n = rows[cid]
        if n not in seen:
            seen.add(n)
            legend.append((n, text))
    chart_system({part: sorted({rows[c] for c in ids}) for part, ids in CHECK_MARKS.items()}, status, legend)


def main():
    BUILD.mkdir(exist_ok=True)
    facts()
    chart_gain(), chart_floors(), chart_range(), chart_alias(), chart_headroom(), chart_options()
    tables()
    diagrams()
    sv = json.loads((HERE / "sim" / "survey.json").read_text())                 # the survey's own numbers (survey.py)
    for k, (v, fmt) in {"sv_restart_typ": (sv["restart"]["usable_typ"], "%d"), "sv_restart_n": (sv["restart"]["samples_per_ramp"], "%d"),
                        "sv_pin_od": (sv["overdrive"]["pin_max_worst_v"], "%.2f"), "sv_pin_lim": (sv["overdrive"]["absmax_worst_v"], "%.2f"),
                        "sv_u45_t": (sv["u45_grade"]["t_local_typ_c"], "%.0f"), "sv_u45_tw": (sv["u45_grade"]["t_local_worst_c"], "%.0f"),
                        "sv_match2": (sv["match"]["phase_2mhz_max_deg"], "%.1f"), "sv_match_bound": (sv["match"]["phase_2mhz_bound_deg"], "%.1f"),
                        "sv_hr_inh": (sv["headlines"]["headroom_10m"]["inherited_db"], "%.1f"),
                        "sv_hr_spread": (sv["headlines"]["headroom_10m"]["spread_db"], "%.1f"),
                        "sv_nf_lo": (sv["noise_lo"]["nf_worst_local_db_with_lowest_gain_noise"], "%.1f")}.items():
        F[k] = R.D(k, fmt % v, "the survey (survey.py)", "sim/survey.json")
    ls = json.loads((HERE / "sim" / "large_signal.json").read_text())
    F["sv_restart_dbfs"] = R.D("sv_restart_dbfs", "%+.1f" % ls["chirp"]["as_built typ"]["tol_high"]["linear_peak_dbfs"], "LTspice, large_signal.py",
                               "sim/large_signal.json")
    deep_dives(sv, ls)
    import coverage                                                     # tools/coverage.py: the survey (coverage.yaml)
    for k, v in coverage.for_writeup(HERE, {k: str(v) for k, v in F.items()}).items():   # survey facts, build/coverage*.csv
        F[k] = R.D(k, v, "a count of the survey (tools/coverage.py facts)", "coverage.yaml")
    R.write_sources(BUILD / "facts_sources.csv")
    (BUILD / "facts.json").write_text(json.dumps({k: str(v) for k, v in F.items()}, indent=1))
    try:
        deck, builder = deckkit.write_deck(HERE, hooks={"system": system_hook})
    except deckkit.DeckError as e:
        raise SystemExit(f"34_if_adc: review.yaml: {e}")
    F["n_slides"] = str(len(deck["slides"]))
    (BUILD / "facts.json").write_text(json.dumps({k: str(v) for k, v in F.items()}, indent=1))
    print(f"34_if_adc: {len(deck['slides'])} slides, {len(F)} facts; build/sources.csv")


if __name__ == "__main__":
    main()
