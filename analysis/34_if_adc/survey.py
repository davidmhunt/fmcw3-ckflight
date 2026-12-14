"""ana-04 audit survey: the calculated rows of the survey (coverage.yaml) that no other model of the folder computes.

    ./run --native python3 analysis/34_if_adc/survey.py [--check] [--show]

Writes sim/survey.json: the supplies of U45, U8 and U39 at the part (analysis/31_power/rail_voltage.csv, the rows named
below), U39's headroom over its dropout, the converter's straps (MODE divider R91/R92, SENSE to VDD), the logic levels at the
converter's inputs (CLK, OE, SHDN) against the absolute maximum on the rail U8 is really on (3V0 from U39, not 3V3A), the
output levels into the FPGA, U45's input common mode, the local temperature of U45 against its 0 to 70 C grade, and the
probe pads. Every datasheet constant is written here once with its sheet and page; the netlist gives the part values.

Rail rows read (rail, part): ("ADC 3V0", "U8") VDD; ("3V3D", "U8") OVDD; ("3V3A", "U45") V+; ("3V8", "U39") IN. Each gives
typ_v and the extremes over the ambient and the local temperatures (min_local_worst_v ... max_local_worst_v): the worst is the
widest of them.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402
DATA = whatif.data_dir(HERE)    # the committed folder, or a what-if's scratch copy (run.py --set ...: the owners wrote there first)
OUT = DATA / "sim" / "survey.json"
PW = ROOT / "analysis" / "31_power"

LTC = "adi-ltc2293-2292-2291-datasheet"
SHEET = {   # value, sheet, page, what
    "vdd_rec": ((2.7, 3.4), LTC, 5, "VDD recommended 2.7 to 3.4 V"),
    "ovdd_rec": ((0.5, 3.6), LTC, 5, "OVDD 0.5 to 3.6 V"),
    "in_absmax_over_vdd": (0.3, LTC, 2, "analog and digital inputs -0.3 V to VDD + 0.3 V"),
    "vih": (2.0, LTC, 4, "logic inputs (CLK, OE, SHDN, MUX) VIH 2 V at VDD = 3 V"),
    "imode_a": (3e-6, LTC, 4, "MODE input leakage +-3 uA"),
    "mode_levels": ((0.0, 1 / 3, 2 / 3, 1.0), LTC, 12, "MODE: GND, 1/3 VDD, 2/3 VDD, VDD select format and duty-cycle stabiliser"),
    "gain_error_pct": ((0.5, 2.5), LTC, 3, "gain error +-0.5 typ, +-2.5 %FS max (external reference); internal full-scale drift +-30 ppm/C"),
    "fs_drift_ppm": (30.0, LTC, 3, "full-scale drift, internal reference, +-30 ppm/C"),
    "pdiss_w": ((0.400, 0.450), LTC, 5, "power dissipation, both channels at 40 MSPS, typ 400, max 450 mW"),
    "lt_vcm_3v3": ((1.15, 2.65), "adi-lt6232-datasheet", 3, "input voltage range at VS = 3.3 V, 1.15 to 2.65 V (guaranteed by CMRR)"),
    "lt_ib_a": (10e-6, "adi-lt6232-datasheet", 3, "input bias current 10 uA max"),
    "lt_grade_c": ((0.0, 70.0), "adi-lt6232-datasheet", 3, "LT6232C specified 0 to 70 C (if_model.LT_T_RATED)"),
    "lt_is_a": ((3.15e-3, 4.2e-3), "adi-lt6232-datasheet", 3, "supply current per amplifier 3.15 mA typical (25 C, p3), 4.2 mA maximum over 0 to 70 C (p4)"),
    "lt_theta_ja": (135.0, "adi-lt6232-datasheet", 2, "GN16 package (16-lead narrow SSOP): theta JA 135 C/W, TJMAX 150 C"),
    "lt_tj_max_c": (150.0, "adi-lt6232-datasheet", 2, "GN16 package: TJMAX 150 C (absolute maximum)"),
    "lp_vout_tol": (0.03, "ti-lp5907-datasheet", 5, "output voltage tolerance +-3 % over line, load and temperature"),
    "lp_dropout_v": (0.250, "ti-lp5907-datasheet", 5, "dropout 250 mV max at 250 mA, SOT-23"),
    "lp_iout_a": (0.250, "ti-lp5907-datasheet", 5, "maximum output current 250 mA"),
    "fpga_vin_over_vcco": (0.55, "amd-ds181-artix7-datasheet", 1, "I/O input voltage -0.4 V to VCCO + 0.55 V (absolute maximum)"),
    "fpga_vih": (2.0, "amd-ds181-artix7-datasheet", 1, "LVCMOS33 VIH 2.0 V (DS181 Table 9)"),
}
MODE_EDGES = (0.5, 5 / 6)       # assumed decision points of the MODE pin: midway between 1/3 and 2/3 VDD, and between 2/3 VDD and VDD
PAD_PF = (1.0, 5.0)             # assumed capacitance of a bridged jumper and its probe pad: typical, high (no part data)
SETTLE_LIMIT_LSB = 0.5          # the settling criterion of if_chain.py (half an LSB at the sampling instant)


def v(k):
    return SHEET[k][0]


def rails():
    rows = {(r["rail"], r["part"]): r for r in csv.DictReader(open(PW / "rail_voltage.csv"))}
    out = {}
    for key, (rail, part) in {"vdd": ("ADC 3V0", "U8"), "ovdd": ("3V3D", "U8"), "va": ("3V3A", "U45"), "vin_u39": ("3V8", "U39")}.items():
        r = rows[(rail, part)]
        lo = min(float(r[c]) for c in ("min_ambient_v", "min_local_typ_v", "min_local_worst_v"))
        hi = max(float(r[c]) for c in ("max_ambient_v", "max_local_typ_v", "max_local_worst_v"))
        out[key] = {"rail": rail, "part": part, "typ_v": float(r["typ_v"]), "min_v": lo, "max_v": hi,
                    "rec_min_v": float(r["rec_min_v"]), "rec_max_v": float(r["rec_max_v"])}
    return out


def derive():
    import if_model as M
    nl = M.netlist()
    R = rails()
    loc = {r["refdes"]: r for r in csv.DictReader(open(PW / "local_temperature.csv"))}
    vdd, ovdd, va, vin = R["vdd"], R["ovdd"], R["va"], R["vin_u39"]
    out = {"source": "analysis/34_if_adc/survey.py", "sheet": {k: {"value": s[0], "sheet": s[1], "page": s[2], "what": s[3]} for k, s in SHEET.items()},
           "rails": R}
    # ---- U39: headroom over its dropout, and the converter's supply current against its rating
    vout_hi = 3.0 * (1 + v("lp_vout_tol"))
    i_vdd = v("pdiss_w")[1] / vdd["min_v"]
    out["u39"] = {"headroom_typ_v": vin["typ_v"] - 3.0, "headroom_worst_v": vin["min_v"] - vout_hi, "dropout_max_v": v("lp_dropout_v"),
                  "vout_max_v": vout_hi, "i_load_max_a": i_vdd, "i_rated_a": v("lp_iout_a"),
                  "t_local_typ_c": float(loc["U39"]["t_local_typ_max_c"]), "t_local_worst_c": float(loc["U39"]["t_local_max_c"])}
    # ---- the logic inputs of U8 against VDD + 0.3 V: CLK (U6 through R15, a 3V3D-level CMOS output), OE and SHDN (the FPGA's
    # LVCMOS33 outputs on banks at VCCO = 3V3D); the high level is the driving rail
    lim_hi = vdd["min_v"] + v("in_absmax_over_vdd")
    out["logic_in"] = {"high_typ_v": ovdd["typ_v"], "high_worst_v": ovdd["max_v"], "absmax_worst_v": lim_hi,
                       "absmax_typ_v": vdd["typ_v"] + v("in_absmax_over_vdd"), "vih_v": v("vih"),
                       "margin_worst_v": lim_hi - ovdd["max_v"]}
    # ---- the data and overflow outputs into the FPGA: OVDD and VCCO are the same rail (3V3D), so the output high level is VCCO
    out["logic_out"] = {"voh_minus_vcco_typ_v": 0.0, "voh_minus_vcco_worst_v": 0.0, "limit_v": v("fpga_vin_over_vcco"),
                        "voh_min_v": ovdd["min_v"], "fpga_vih_v": v("fpga_vih")}
    # ---- MODE strap: R92 / (R91 + R92) of VDD, the 1 % parts at their ends and the leakage through the Thevenin resistance
    r91, r92 = M.nominal("R91", nl), M.nominal("R92", nl)
    tol = M.tolerance("R91", nl)[0]
    rth = r91 * r92 / (r91 + r92)
    k_typ = r92 / (r91 + r92)
    k_lo = r92 * (1 - tol) / (r92 * (1 - tol) + r91 * (1 + tol)) - v("imode_a") * rth / vdd["min_v"]
    k_hi = r92 * (1 + tol) / (r92 * (1 + tol) + r91 * (1 - tol)) + v("imode_a") * rth / vdd["min_v"]
    worst = k_lo if (k_lo - MODE_EDGES[0]) < (MODE_EDGES[1] - k_hi) else k_hi
    out["mode"] = {"ratio_typ": k_typ, "ratio_lo": k_lo, "ratio_hi": k_hi, "ratio_worst": worst, "edges": list(MODE_EDGES),
                   "selects": "2/3 VDD: two's complement output, clock duty-cycle stabiliser on (the firmware reads two's complement)"}
    # ---- SENSE straps: R93 and R20 (0 ohm) to 3V0 = VDD: the internal reference, +-1 V (2 V p-p); full-scale tolerance
    gt, gm = v("gain_error_pct")
    drift = v("fs_drift_ppm") * 1e-6 * (float(loc["U8"]["t_local_max_c"]) - 25.0) * 100
    out["reference"] = {"sense_to_vdd": all(set(nl.byref[r].values()) & {"/fpga/adc/3V0"} for r in ("R93", "R20")),
                        "span_vpp": 2.0, "fs_error_typ_pct": gt, "fs_error_worst_pct": gm + drift,
                        "fs_error_worst_db": 20 * __import__("math").log10(1 + (gm + drift) / 100)}
    # ---- U45 input common mode: the + inputs sit on VCM (adc_numbers), the input bias of two inputs loads the 4 ohm output
    import adc_numbers as AN
    vcm = (AN.v(AN.LTC2292, "vcm_min_v"), AN.v(AN.LTC2292, "vcm_v"), AN.v(AN.LTC2292, "vcm_max_v"))
    lo, hi = v("lt_vcm_3v3")
    shift = 2 * v("lt_ib_a") * AN.v(AN.LTC2292, "vcm_rout_ohm")
    cm_lo, cm_hi = vcm[0] - shift, vcm[2] + shift
    out["u45_cm"] = {"typ_v": vcm[1], "lo_v": cm_lo, "hi_v": cm_hi, "worst_v": cm_lo if cm_lo - lo < hi - cm_hi else cm_hi,
                     "limit_lo_v": lo, "limit_hi_v": hi}
    # ---- U45 grade against its local temperature (finding T2)
    # the local temperatures are board-local (the plate and the neighbours' heat, analysis 31); U45 is not a heat source there
    # (local_temperature.csv hot = no), so its junction adds its own dissipation: the four amplifiers' quiescent current at its
    # rail (no DC load: the outputs sit at VCM into R97..R100 and the converter's inputs) times theta JA (to the ambient on the
    # sheet's test board: an estimate of the rise over the board-local temperature, not a measured junction-to-board figure)
    is_t, is_w = v("lt_is_a")
    p_t, p_w = 4 * is_t * va["typ_v"], 4 * is_w * va["max_v"]
    th = v("lt_theta_ja")
    out["u45_grade"] = {"t_local_typ_c": float(loc["U45"]["t_local_typ_max_c"]), "t_local_worst_c": float(loc["U45"]["t_local_max_c"]),
                        "rated_max_c": v("lt_grade_c")[1], "t_ambient_max_c": 70.0,
                        "local_is": "board-local (analysis/31_power/local_temperature.csv, hot = no: U45's own dissipation not in it)",
                        "p_typ_w": p_t, "p_worst_w": p_w, "theta_ja_c_per_w": th,
                        "rise_typ_c": p_t * th, "rise_worst_c": p_w * th,
                        "tj_typ_c": float(loc["U45"]["t_local_typ_max_c"]) + p_t * th,
                        "tj_worst_c": float(loc["U45"]["t_local_max_c"]) + p_w * th, "tj_max_c": v("lt_tj_max_c")}
    out["u8_grade"] = {"t_local_typ_c": float(loc["U8"]["t_local_typ_max_c"]), "t_local_worst_c": float(loc["U8"]["t_local_max_c"]),
                       "rated_max_c": 85.0, "grade": "I (-40 to 85 C), LTC2292IUP"}
    # ---- probe pads and bridged jumpers: the pole an assumed pad capacitance makes with the source resistance of its node
    import math
    r_mix = 1 / (1 / M.R_INT_LEG_TYP + 1 / M.nominal("R53", nl))
    out["pads"] = {"node_r_ohm": r_mix, "pad_pf": list(PAD_PF),
                   "pole_typ_hz": 1 / (2 * math.pi * r_mix * PAD_PF[0] * 1e-12), "pole_worst_hz": 1 / (2 * math.pi * r_mix * PAD_PF[1] * 1e-12)}
    out["settle_limit_lsb"] = SETTLE_LIMIT_LSB
    out["u45_supply"] = {"min_v": va["min_v"], "rec_min_v": va["rec_min_v"], "margin_v": va["min_v"] - va["rec_min_v"],
                         "margin_pct_of_min": 100 * (va["min_v"] - va["rec_min_v"]) / va["rec_min_v"]}
    # ---- large-signal rows (sim/large_signal.json, LTspice): the restart samples as usable samples of the ramp
    ls = json.loads((DATA / "sim" / "large_signal.json").read_text())
    ab = ls["chirp"]["as_built typ"]
    n = ab["typ"]["samples_per_ramp"]
    out["restart"] = {"samples_per_ramp": n, "usable_typ": n - ab["typ"]["samples_restart_over_1lsb"],
                      "usable_worst": min(n - ls["chirp"][k]["tol_high"]["samples_restart_over_1lsb"] for k in ("as_built typ", "as_built max", "as_built min")),
                      "discarded_by_firmware": 0}
    out["overdrive"] = {"pin_max_typ_v": ls["overdrive"]["od_18"]["pin_max_v"], "pin_max_worst_v": ls["overdrive"]["od_32"]["pin_max_v"],
                        "absmax_worst_v": ls["meta"]["vdd_v"]["min"] + v("in_absmax_over_vdd")}
    # ---- the worst IF noise: the lowest-gain corner's own noise run (the audit: noise.py's worst used the highest-gain corner)
    sim = json.loads((DATA / "sim" / "if_sim.json").read_text())
    nz = json.loads((DATA / "sim" / "noise.json").read_text())

    def g100(c):
        cc = sim["corners"][c]
        import numpy as np
        return float(10 ** (np.interp(5.0, np.log10(cc["f"]), cc["gain_db"]) / 20))
    lo_c = ls["noise"]["corner"]
    v_lo = ls["noise"]["noise_lo"]["onoise_nv"][0] / g100(lo_c)
    v_typ = ls["noise"]["noise_typ"]["onoise_nv"][0] / g100("typ")
    wt = nz["nf_analog"]["worst with the local temperature"]["100 kHz"]
    ratio = v_lo / v_typ                                         # the lowest-gain corner against the typical, both from LTspice
    v_if_lo = nz["if_stage_v200_nv"]["typ"]["100 kHz"] * ratio  # on noise.py's reference (the mixer leg's own noise taken out)
    ex = (v_if_lo ** 2 + wt["adc_v200_nv"] ** 2) / wt["mixer_v200_nv"] ** 2
    out["noise_lo"] = {"corner": lo_c, "pins_nv_lo": ls["noise"]["noise_lo"]["onoise_nv"][0], "pins_nv_typ": ls["noise"]["noise_typ"]["onoise_nv"][0],
                       "v200_ratio_lo_to_typ": ratio, "if_v200_nv_used_worst": wt["if_v200_nv"],
                       "if_v200_nv_highest_gain": nz["if_stage_v200_nv"][sim["meta"]["noise_corner"]]["100 kHz"], "if_v200_nv_typ": nz["if_stage_v200_nv"]["typ"]["100 kHz"],
                       "if_v200_nv_lowest_gain": v_if_lo, "nf_worst_local_db_now": wt["nf_both_db"],
                       "nf_worst_local_db_with_lowest_gain_noise": 10 * math.log10(10 ** (wt["nf_mixer_chain_both_db"] / 10) * (1 + ex))}
    # ---- each headline's spread (typical to worst with the local temperature): the share inherited from ana-03 and this analysis's own
    hr = json.loads((DATA / "sim" / "headroom.json").read_text())
    t, w = hr["cases"]["typical"], hr["cases"]["worst with the local temperature"]
    inh = (w["tx_dbm"] - t["tx_dbm"]) + (w["rx_gain_to_mixer_output_db"] - t["rx_gain_to_mixer_output_db"])
    h_t, h_w = t["returns"][0]["headroom_db"], w["returns"][0]["headroom_db"]
    # the leakage: the typical row at the corner table's typical delay (data/corners.yaml leak_delay_ns typ, 1.0 ns: the
    # "target_set typ" beat), the worst the search over the three delays at the worst case (it lands on the longest delay),
    # and the 10 ns case at the typical figures named as a case of its own (the old "typical" headline)
    ho = json.loads((ROOT / "analysis" / "33_rf_chain" / "overload.json").read_text())["handover"]["delay_ns"]
    dkey = {"typ": "target_set typ", "min": "target_set min", "max": "target_set max"}
    l_t = t["leakage"][dkey["typ"]]["level_dbfs"]
    w_d = max(dkey, key=lambda k: w["leakage"][dkey[k]]["level_dbfs"])
    l_w = w["leakage"][dkey[w_d]]["level_dbfs"]
    l_10 = t["leakage"][dkey["max"]]["level_dbfs"]
    delay_db = t["leakage"][dkey[w_d]]["if_gain_db"] - t["leakage"][dkey["typ"]]["if_gain_db"]
    rg = json.loads((DATA / "sim" / "range.json").read_text())
    rt, rw = rg["cases"]["typical"], rg["cases"]["worst with the local temperature"]
    q = "band-limited, required rate"
    r_t, r_w = rt["decimators"][q]["ramps"]["1"]["quoted_range_m"], rw["decimators"][q]["ramps"]["1"]["quoted_range_m"]
    nt, nw = nz["nf_analog"]["typical"]["100 kHz"], nz["nf_analog"]["worst with the local temperature"]["100 kHz"]
    snr_eq = 40 * math.log10(r_t / r_w)
    inh_r = (rt["tx_dbm"] - rw["tx_dbm"]) + (nw["nf_mixer_chain_both_db"] - nt["nf_mixer_chain_both_db"])
    out["headlines"] = {
        "headroom_10m": {"typ_db": h_t, "worst_db": h_w, "spread_db": h_t - h_w, "inherited_db": inh, "own_db": (h_t - h_w) - inh,
                         "inherited": "TX power and the receive gain to the mixer output (ana-03 survey cascade)", "own": "IF gain corner with the local temperature"},
        "leakage_target_set": {"typ_dbfs": l_t, "worst_dbfs": l_w, "spread_db": l_w - l_t, "inherited_db": inh + delay_db,
                               "own_db": (l_w - l_t) - inh - delay_db, "inherited_tx_gain_db": inh, "inherited_delay_db": delay_db,
                               "typ_delay_ns": ho["typ"], "worst_delay_ns": ho[w_d], "worst_delay_end": w_d,
                               "case_10ns_typ_dbfs": l_10, "case_10ns_delay_ns": ho["max"],
                               "isolation_full_scale_typ_db": t["leakage"][dkey["typ"]]["isolation_for_full_scale_db"],
                               "isolation_full_scale_10ns_typ_db": t["leakage"][dkey["max"]]["isolation_for_full_scale_db"],
                               "isolation_full_scale_worst_db": w["leakage"][dkey[w_d]]["isolation_for_full_scale_db"],
                               "inherited": "TX power, the receive gain and the leakage delay (ana-03)", "own": "IF gain corner at the beat"},
        "range_bandlimited": {"typ_m": r_t, "worst_m": r_w, "spread_snr_equivalent_db": snr_eq, "inherited_db": inh_r, "own_db": snr_eq - inh_r,
                              "inherited": "TX power and the mixer-chain noise figure", "own": "IF and converter noise, the IF gain corner, and their interaction with the lower receive gain"},
        "nf_100khz": {"typ_db": nt["nf_both_db"], "worst_db": nw["nf_both_db"], "spread_db": nw["nf_both_db"] - nt["nf_both_db"],
                      "inherited_db": nw["nf_mixer_chain_both_db"] - nt["nf_mixer_chain_both_db"],
                      "own_db": (nw["nf_both_db"] - nt["nf_both_db"]) - (nw["nf_mixer_chain_both_db"] - nt["nf_mixer_chain_both_db"]),
                      "inherited": "the mixer-chain noise figure", "own": "IF and converter noise against the lower receive gain"},
    }
    # each half of the worst case alone (ana-04 audit, stage 2): "own alone" holds the RF chain at 33's typical figures and takes
    # this analysis's worst; "inherited alone" takes 33's worst and holds the IF chain and converter typical. Headroom and leakage
    # are sums in dB; the range takes range_model.py's split cases; the noise figure is Friis with the components of noise.json.
    H = out["headlines"]
    H["headroom_10m"].update(own_alone_db=h_t - H["headroom_10m"]["own_db"], inherited_alone_db=h_t - inh)
    H["leakage_target_set"].update(own_alone_dbfs=l_t + H["leakage_target_set"]["own_db"], inherited_alone_dbfs=l_t + inh + delay_db)
    sp = rg["split"]
    for key, dn, ramp in (("range_bandlimited", q, "1"), ("range_as_built", "as built", "1")):
        ct, cw = rt["decimators"][dn]["ramps"][ramp], rw["decimators"][dn]["ramps"][ramp]
        H.setdefault(key, {"typ_m": ct["quoted_range_m"], "worst_m": cw["quoted_range_m"]})
        H[key].update(own_alone_m=sp["own worst alone (RF chain typical)"]["decimators"][dn]["quoted_range_m"],
                      inherited_alone_m=sp["inherited worst alone (IF chain typical)"]["decimators"][dn]["quoted_range_m"],
                      window_bottom_m=cw["range_at_window_bottom_m"])
    mt = nz["mixer"]["typ"]
    mw = nz["mixer"]["temp_low"]
    ex_own = (nw["if_v200_nv"] ** 2 + nw["adc_v200_nv"] ** 2) / nt["mixer_v200_nv"] ** 2
    ex_inh = (nt["if_v200_nv"] ** 2 + nt["adc_v200_nv"] ** 2) / nw["mixer_v200_nv"] ** 2
    H["nf_100khz"].update(own_alone_db=10 * math.log10(10 ** (mt["nf_both_db"] / 10) * (1 + ex_own)),
                          inherited_alone_db=10 * math.log10(10 ** (mw["nf_both_db"] / 10) * (1 + ex_inh)))
    out["fir_words"] = fir_words()
    out["one_temperature"] = one_temperature(hr)
    lg = json.loads((DATA / "sim" / "loop_gain.json").read_text())
    out["loop_gain"] = {"phase_margin_typ_deg": lg["corners"]["typ"]["phase_margin_deg"], "phase_margin_worst_deg": lg["worst_phase_margin_deg"],
                        "crossover_typ_hz": lg["corners"]["typ"]["crossover_hz"], "gain_margin_typ_db": lg["corners"]["typ"]["gain_margin_db"],
                        "rule_deg": lg["rule_deg"]}
    out["system"] = system_rows(nz, hr, rg, out)
    m = ls["match"]
    out["match"] ={"phase_2mhz_std_deg": m["phase_diff_deg"]["std"][2], "phase_2mhz_max_deg": m["phase_diff_deg"]["max_abs"][2],
                    "gain_2mhz_max_db": m["gain_diff_db"]["max_abs"][2], "phase_2mhz_bound_deg": m["stacked_phase_spread_deg"][2]}
    return out


def system_rows(nz, hr, rg, sv):
    """The system-level rows of the survey (the audit's independent check, gap 2): the decimator (REQ-10), the output rate
    (REQ-03), the folded floor, the range, the noise figure and the buck tone, each from its evaluation's file; and the
    uncertainties of the headroom, leakage and range rows."""
    dc = json.loads((DATA / "sim" / "decimator.json").read_text())
    asb = "as built (fir_hpf_400khz_gain16, 121 taps)"
    fl = nz["floors"]
    a_asb, a_b2 = "as-built FIR (121 taps, decimate 20)", "band-limited, as built (2 MSPS)"
    exc = {c: fl[k][a_asb]["band_integrated_dbfs"]["total"] - fl[k][a_b2]["band_integrated_dbfs"]["total"]
           for c, k in (("typ", "typical"), ("worst", "worst with the local temperature"))}
    con = hr["consistency"]
    t, w = nz["nf_analog"]["typical"]["100 kHz"], nz["nf_analog"]["worst with the local temperature"]["100 kHz"]
    q = "band-limited, required rate"
    rt, rw = rg["cases"]["typical"], rg["cases"]["worst with the local temperature"]
    # uncertainties: the converter's full scale (gain error and reference drift, sv reference) moves every dBFS figure by
    # fs_error_worst_db; the noise figure's anchor (the IF stage is about 1 dB under LTspice in the second method) moves the
    # floor by at most 1 dB, the range by 10^(1/40) (R^4 in the radar equation)
    u_fs = sv["reference"]["fs_error_worst_db"]
    u_nf_db = 1.0
    r_w = rw["decimators"][q]["ramps"]["1"]["quoted_range_m"]
    return {
        "decimator": {"stop_rejection_db": dc["filters"][asb]["metrics"]["stop_rejection_db"],
                      "limit_db": dc["limits"]["alias_rejection_db"][0]},
        "rate": {"as_built_hz": con["as_built"]["fs_hz"], "required_hz": hr["inputs"]["sample_rate_hz"]},
        "floor": {"excess_typ_db": exc["typ"], "excess_worst_db": exc["worst"], "allowance_db": dc["allowance_db"]},
        "nf": {"typ_db": t["nf_both_db"], "worst_db": w["nf_both_db"], "uncertainty_db": u_nf_db},
        "range": {"typ_m": rt["decimators"][q]["ramps"]["1"]["quoted_range_m"], "worst_m": r_w,
                  "placeholder_m": rg["limits"]["max_range_m_open"], "uncertainty_m": r_w * (10 ** (u_nf_db / 40) - 1),
                  "uncertainty_basis": "the noise figure's 1 dB anchor uncertainty, R^4: 10^(1/40) - 1 = 5.9 % of the worst range"},
        "buck": {"fsw_min_hz": dc["tones"]["fsw_hz"]["min"], "fsw_max_hz": dc["tones"]["fsw_hz"]["max"], "if_max_hz": hr["inputs"]["if_max_hz"]},
        "uncertainty": {"headroom_db": u_fs, "leakage_db": u_fs,
                        "basis": "the converter's full-scale tolerance at the worst (gain error 2.5 %FS and the internal reference's drift "
                                 "to U8's local temperature, reference row): every level against full scale moves by it"},
    }


def one_temperature(hr):
    """Fix-list item 7: the worst cases take the RF chain's high gain at 0 C (ana-03) and the IF corners over 0 and 70 C together.
    With one ambient per case the IF envelope is taken at the RF case's ambient: high gain at 0 C (headroom, leakage), low gain
    at 70 C (noise figure, range). The change of each headline is the envelope's difference at the headline's beat (the analytic
    model, if_model.envelope; the simulated corners move alike)."""
    import numpy as np
    import if_model as M
    nl = M.netlist()
    w = hr["cases"]["worst with the local temperature"]
    fb = w["returns"][0]["beat_hz"]
    f = np.array([fb, 1e5])
    both = M.envelope(f, "a", temps=(0.0, 70.0), nl=nl)
    cold = M.envelope(f, "a", temps=(0.0,), nl=nl)
    hot = M.envelope(f, "a", temps=(70.0,), nl=nl)
    d_hi = float(cold["hi_db"][0] - both["hi_db"][0])           # <= 0: less gain, more headroom
    d_lo = float(hot["lo_db"][1] - both["lo_db"][1])             # >= 0: more gain, a lower noise figure
    return {"beat_hz": fb, "hi_gain_change_db_at_0c": d_hi, "lo_gain_change_db_at_70c_100khz": d_lo,
            "headroom_worst_db_one_temperature": w["returns"][0]["headroom_db"] - d_hi,
            "note": "the headline stays the stacked (both-ambient) case; this is the change one temperature per case would make"}


FIR_XCI = {"coef_width": 16, "coef_frac_bits": 11, "data_width": 16, "accum_width": 32, "output_width": 16,
           "source": "fir_compiler_0.xci (firmware cb7f097): Coefficient_Width 16, Coefficient_Fractional_Bits 11, Data_Width 16, "
                     "C_ACCUM_PATH_WIDTHS 32, Output_Width 16, Convergent_Rounding_to_Even; adc.vhd line 99 (12-bit word sign-extended)"}


def fir_words():
    """The FIR's word headroom: the accumulator against the largest sum a 12-bit input can make, and the output word, which
    keeps the accumulator's top 16 bits (rounded), against the converter's LSB and its noise."""
    import math
    import numpy as np
    import adc_numbers as AN
    import noise as N
    h = N.load_coe()
    hq = np.round(h * 2 ** FIR_XCI["coef_frac_bits"])               # the coefficients as the core stores them (Quantize_Only)
    acc_max = 2048 * float(np.abs(hq).sum())                        # a 12-bit input at its extremes with the signs of the taps
    acc_lim = 2 ** (FIR_XCI["accum_width"] - 1)
    out_lsb_codes = 2 ** (FIR_XCI["accum_width"] - FIR_XCI["output_width"]) / 2 ** FIR_XCI["coef_frac_bits"]   # in input codes
    g_pass = float(np.sqrt(N.fir_power(h, np.array([5e6]))[0]))
    fs_out_codes = 2048 * g_pass / out_lsb_codes                   # a full-scale sine in the pass band, output codes (peak)
    adc = AN.adc_noise(40e6)
    lsb_v = 2.0 / 4096
    adc_rms_lsb = {k: adc[k]["noise_rms_uv"] * 1e-6 / lsb_v for k in ("typ", "min")}
    # the converter's noise through the FIR (white over 0 to 20 MHz, folded by the decimation), referred to the input by g_pass
    nb = float(np.sqrt((h ** 2).sum())) / g_pass
    rnd_in_lsb = out_lsb_codes / g_pass / math.sqrt(12)             # the output rounding, referred to the input
    # against the whole floor (mixer, IF and converter): noise.json's as-built totals over its converter share, both folded the
    # same way, so the ratio holds at every output frequency
    nz = json.loads((DATA / "sim" / "noise.json").read_text())["floors"]
    tot = {}
    for k, case in (("typ", "typical"), ("min", "worst with the local temperature")):
        b = nz[case]["as-built FIR (121 taps, decimate 20)"]["band_integrated_dbfs"]
        # the floor without the rounding (noise.json's as-built total includes it since the audit's stage 2)
        ex = 10 * math.log10(sum(10 ** (b[c] / 10) for c in ("mixer", "IF stage", "ADC")))
        n_tot = adc_rms_lsb[k] * nb * 10 ** ((ex - b["ADC"]) / 20)
        tot[k] = {"total_after_fir_input_lsb": n_tot, "floor_rise_db": 10 * math.log10(1 + rnd_in_lsb ** 2 / n_tot ** 2)}
    return {**FIR_XCI, "taps": len(h), "sum_abs_coef": float(np.abs(h).sum()), "passband_gain": g_pass,
            "acc_max": acc_max, "acc_limit": acc_lim, "acc_headroom_db": 20 * math.log10(acc_lim / acc_max),
            "output_lsb_input_codes": out_lsb_codes, "output_lsb_input_lsb_referred": out_lsb_codes / g_pass,
            "fullscale_output_codes": fs_out_codes, "output_headroom_db": 20 * math.log10(2 ** 15 / fs_out_codes),
            "adc_noise_rms_lsb": adc_rms_lsb, "adc_noise_after_fir_input_lsb": {k: v * nb for k, v in adc_rms_lsb.items()},
            "rounding_noise_input_lsb": rnd_in_lsb,
            "floor_rise_over_adc_alone_db": {k: 10 * math.log10(1 + rnd_in_lsb ** 2 / (v * nb) ** 2) for k, v in adc_rms_lsb.items()},
            "floor_rise_db": {k: v["floor_rise_db"] for k, v in tot.items()},
            "total_after_fir_input_lsb": {k: v["total_after_fir_input_lsb"] for k, v in tot.items()}}


HEADLINE_KEYS = (("headroom 10 m, worst", ("headlines", "headroom_10m", "worst_db"), "dB"),
                 ("leakage target set, typical (1 ns)", ("headlines", "leakage_target_set", "typ_dbfs"), "dBFS"),
                 ("leakage target set, worst", ("headlines", "leakage_target_set", "worst_dbfs"), "dBFS"),
                 ("range band-limited, worst", ("headlines", "range_bandlimited", "worst_m"), "m"),
                 ("noise figure 100 kHz, worst", ("headlines", "nf_100khz", "worst_db"), "dB"),
                 ("restart: clean samples typical", ("restart", "usable_typ"), "samples"),
                 ("U45 junction, worst", ("u45_grade", "tj_worst_c"), "C"))


def _get(d, path):
    for k in path:
        d = d[k]
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)
    d = derive()
    if a.show:
        print(json.dumps({k: v for k, v in d.items() if k != "sheet"}, indent=1))
        return 0
    text = json.dumps(d, indent=1)
    if whatif.active():
        # a what-if of run.py: the owners wrote their results to the scratch folder; the survey is computed from them and
        # written there, and its headlines are printed beside the committed ones
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(text)
        old = json.loads((HERE / "sim" / "survey.json").read_text())
        rows = [[n, "%.4g" % _get(old, k), "%.4g" % _get(d, k), u] for n, k, u in HEADLINE_KEYS]
        whatif.print_table(["survey headline", "committed", "what if", "unit"], rows)
        return 0
    if a.check:
        ok = OUT.is_file() and OUT.read_text() == text
        print("survey: sim/survey.json is current" if ok else "stale: sim/survey.json differs from what the inputs give now")
        return 0 if ok else 1
    OUT.write_text(text)
    print("wrote sim/survey.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
