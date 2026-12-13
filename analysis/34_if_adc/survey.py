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
OUT = HERE / "sim" / "survey.json"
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
    out["u45_grade"] = {"t_local_typ_c": float(loc["U45"]["t_local_typ_max_c"]), "t_local_worst_c": float(loc["U45"]["t_local_max_c"]),
                        "rated_max_c": v("lt_grade_c")[1], "t_ambient_max_c": 70.0}
    out["u8_grade"] = {"t_local_typ_c": float(loc["U8"]["t_local_typ_max_c"]), "t_local_worst_c": float(loc["U8"]["t_local_max_c"]),
                       "rated_max_c": 85.0, "grade": "I (-40 to 85 C), LTC2292IUP"}
    # ---- probe pads and bridged jumpers: the pole an assumed pad capacitance makes with the source resistance of its node
    import math
    r_mix = 1 / (1 / M.R_INT_LEG_TYP + 1 / M.nominal("R53", nl))
    out["pads"] = {"node_r_ohm": r_mix, "pad_pf": list(PAD_PF),
                   "pole_typ_hz": 1 / (2 * math.pi * r_mix * PAD_PF[0] * 1e-12), "pole_worst_hz": 1 / (2 * math.pi * r_mix * PAD_PF[1] * 1e-12)}
    out["settle_limit_lsb"] = SETTLE_LIMIT_LSB
    # ---- large-signal rows (sim/large_signal.json, LTspice): the restart samples as usable samples of the ramp
    ls = json.loads((HERE / "sim" / "large_signal.json").read_text())
    ab = ls["chirp"]["as_built typ"]
    n = ab["typ"]["samples_per_ramp"]
    out["restart"] = {"samples_per_ramp": n, "usable_typ": n - ab["typ"]["samples_restart_over_1lsb"],
                      "usable_worst": min(n - ls["chirp"][k]["tol_high"]["samples_restart_over_1lsb"] for k in ("as_built typ", "as_built max", "as_built min")),
                      "discarded_by_firmware": 0}
    out["overdrive"] = {"pin_max_typ_v": ls["overdrive"]["od_18"]["pin_max_v"], "pin_max_worst_v": ls["overdrive"]["od_32"]["pin_max_v"],
                        "absmax_worst_v": ls["meta"]["vdd_v"]["min"] + v("in_absmax_over_vdd")}
    # ---- the worst IF noise: the lowest-gain corner's own noise run (the audit: noise.py's worst used the highest-gain corner)
    sim = json.loads((HERE / "sim" / "if_sim.json").read_text())
    nz = json.loads((HERE / "sim" / "noise.json").read_text())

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
                       "v200_ratio_lo_to_typ": ratio, "if_v200_nv_used_worst": wt["if_v200_nv"], "if_v200_nv_typ": nz["if_stage_v200_nv"]["typ"]["100 kHz"],
                       "if_v200_nv_lowest_gain": v_if_lo, "nf_worst_local_db_now": wt["nf_both_db"],
                       "nf_worst_local_db_with_lowest_gain_noise": 10 * math.log10(10 ** (wt["nf_mixer_chain_both_db"] / 10) * (1 + ex))}
    # ---- each headline's spread (typical to worst with the local temperature): the share inherited from ana-03 and this analysis's own
    hr = json.loads((HERE / "sim" / "headroom.json").read_text())
    t, w = hr["cases"]["typical"], hr["cases"]["worst with the local temperature"]
    inh = (w["tx_dbm"] - t["tx_dbm"]) + (w["rx_gain_to_mixer_output_db"] - t["rx_gain_to_mixer_output_db"])
    h_t, h_w = t["returns"][0]["headroom_db"], w["returns"][0]["headroom_db"]
    l_t, l_w = t["leakage"]["target_set max"]["level_dbfs"], w["leakage"]["target_set max"]["level_dbfs"]
    rg = json.loads((HERE / "sim" / "range.json").read_text())
    rt, rw = rg["cases"]["typical"], rg["cases"]["worst with the local temperature"]
    q = "band-limited, required rate"
    r_t, r_w = rt["decimators"][q]["ramps"]["1"]["quoted_range_m"], rw["decimators"][q]["ramps"]["1"]["quoted_range_m"]
    nt, nw = nz["nf_analog"]["typical"]["100 kHz"], nz["nf_analog"]["worst with the local temperature"]["100 kHz"]
    snr_eq = 40 * math.log10(r_t / r_w)
    inh_r = (rt["tx_dbm"] - rw["tx_dbm"]) + (nw["nf_mixer_chain_both_db"] - nt["nf_mixer_chain_both_db"])
    out["headlines"] = {
        "headroom_10m": {"typ_db": h_t, "worst_db": h_w, "spread_db": h_t - h_w, "inherited_db": inh, "own_db": (h_t - h_w) - inh,
                         "inherited": "TX power and the receive gain to the mixer output (ana-03 survey cascade)", "own": "IF gain corner with the local temperature"},
        "leakage_target_set": {"typ_dbfs": l_t, "worst_dbfs": l_w, "spread_db": l_w - l_t, "inherited_db": inh, "own_db": (l_w - l_t) - inh,
                               "inherited": "TX power and the receive gain", "own": "IF gain corner at the beat"},
        "range_bandlimited": {"typ_m": r_t, "worst_m": r_w, "spread_snr_equivalent_db": snr_eq, "inherited_db": inh_r, "own_db": snr_eq - inh_r,
                              "inherited": "TX power and the mixer-chain noise figure", "own": "IF and converter noise, the IF gain corner, and their interaction with the lower receive gain"},
        "nf_100khz": {"typ_db": nt["nf_both_db"], "worst_db": nw["nf_both_db"], "spread_db": nw["nf_both_db"] - nt["nf_both_db"],
                      "inherited_db": nw["nf_mixer_chain_both_db"] - nt["nf_mixer_chain_both_db"],
                      "own_db": (nw["nf_both_db"] - nt["nf_both_db"]) - (nw["nf_mixer_chain_both_db"] - nt["nf_mixer_chain_both_db"]),
                      "inherited": "the mixer-chain noise figure", "own": "IF and converter noise against the lower receive gain"},
    }
    m = ls["match"]
    out["match"] ={"phase_2mhz_std_deg": m["phase_diff_deg"]["std"][2], "phase_2mhz_max_deg": m["phase_diff_deg"]["max_abs"][2],
                    "gain_2mhz_max_db": m["gain_diff_db"]["max_abs"][2], "phase_2mhz_bound_deg": m["stacked_phase_spread_deg"][2]}
    return out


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
    if a.check:
        ok = OUT.is_file() and OUT.read_text() == text
        print("survey: sim/survey.json is current" if ok else "stale: sim/survey.json differs from what the inputs give now")
        return 0 if ok else 1
    OUT.write_text(text)
    print("wrote sim/survey.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
