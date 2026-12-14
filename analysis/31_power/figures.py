"""Tables, charts, facts and deck.yaml of the power-tree report (ana-01 step 7).

Run by tools/build_report.py with this folder as the working directory (env FMCW_TARGETS names the target
set). Reads the stored results of the models (sim/*.json, temperature_audit.csv, local_temperature.csv), the
limits of the requirements (tools/limits.py) and the findings register, and writes build/*.csv, build/*.png,
build/facts.json (the numbers the report text quotes) and deck.yaml. Nothing in the deck or the report is typed in
as a result: every number is read from the files of the models; only the commentary is written here and in
writeup.md. No model is run here (the models are the scripts of this folder, rebuilt by the commands of README.md).
"""
import csv
import json
import os
import re
import sys
import types
from collections import Counter
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SIM = HERE / "sim"
BUILD = HERE / "build"
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "analysis" / "30_requirements"))
sys.path.insert(0, str(HERE))
import charts  # noqa: E402  (the charts of the item slides, ana-12 step 8)
import limits as lm  # noqa: E402
import methods  # noqa: E402  (the Methods section of the deck, ana-10)
import system  # noqa: E402  (the system picture, the corners and the anchor, ana-12 step 8)
import render_findings as rf  # noqa: E402
import deck_index  # noqa: E402  (build/sources.csv in deckkit's format: the exact index tools/where.py reads)

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

NAME = os.environ.get("FMCW_TARGETS", "default")
NAVY, TEAL, RED, AMBER, GREEN, GREY = "#012169", "#007a87", "#c0392b", "#f9a825", "#2e7d32", "#7f8c8d"
OUTLINE_X = [0.3, 0.85, 6.55, 8.95, 11.0]
OUTLINE_W = [0.45, 5.65, 2.4, 1.9, 1.9]


def req_numbers():
    """Requirement numbers as in the table of docs/requirements.md (REQ-05 is Requirement 5)."""
    out = {}
    for line in (REPO / "docs" / "requirements.md").read_text().splitlines():
        m = re.match(r"\| REQ-(\d\d) \| ([^|]+) \|", line)
        if m:
            out[m.group(2).strip().lower()] = int(m.group(1))
    return out


REQ = req_numbers()
TAG_AMBIENT, TAG_12V = f"Requirement {REQ['ambient']}", f"Requirement {REQ['12 v input']}"


def J(name):
    return json.loads((SIM / name).read_text())


def table(name):
    with open(HERE / name, newline="") as f:
        return list(csv.DictReader(f))


def write(name, head, rows):
    with open(BUILD / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def g(x, nd=3):
    """Number without trailing zeros, at most nd significant digits."""
    return f"{x:.{nd}g}"


def f0(x):
    return f"{x:.0f}"


def f1(x):
    return f"{x:.1f}"


def f2(x):
    return f"{x:.2f}"


# --------------------------------------------------------------------------------------------- the data
lims = lm.load(NAME)
V_MIN, V_MAX = lm.value(lims, "supply_min_v"), lm.value(lims, "supply_max_v")
T_COLD, T_HOT = lm.value(lims, "ambient_cold_c"), lm.value(lims, "ambient_hot_c")
T_HOT_GOAL, T_COLD_GOAL = lm.value(lims, "ambient_hot_c", True), lm.value(lims, "ambient_cold_c", True)
I_GOAL_A = lm.value(lims, "input_power_goal_w") / V_MIN
I_REPORT_A = lm.value(lims, "input_power_report_w") / V_MIN
loads, bucks, regs, th, inp, cur, rv = (J(n) for n in ("loads.json", "bucks.json", "regulators.json", "thermal.json",
                                                        "input12v.json", "currents.json", "rail_voltage.json"))
V_NOM = (V_MIN + V_MAX) / 2     # the nominal 12 V of the requirement (supply_min_v and supply_max_v are it +/-5 %)
audit = table("temperature_audit.csv")
REG_ORDER = ["U20", "U39", "U21", "U22", "U23", "U24", "U25"]
BUCK_RAIL = {"U17": "1V0", "U18": "3V8", "U19": "5V6"}
register = {f["id"]: f for f in rf.load()}
bs = bucks["summary"]
rs = regs["summary"]
RAILS = ["1V0", "3V8", "5V6"]
# Labels are built from the data they name, never typed (ana-12 step 7: the deck said "33 uH" and "70 C" in words over files that
# a what-if or a changed requirement had moved).
L_FIT = f"{loads['l_nom_uh']:g} uH"                                   # the inductor of the netlist
PA_DBM = f"{th['inputs']['rf_at_icc_dbm']:g} dBm"                     # the output level the PA's supply current is specified for
AMB_HOT, AMB_GOAL_RANGE = f"{T_HOT:g} C", f"{T_COLD_GOAL:g} to {T_HOT_GOAL:g} C"


def pname(p):
    return th["parts"][p]["name"]


def tj(case, amb, p):
    return th["cases"][case]["by_ambient"][amb][p]["tj_c"]


PARTS = list(th["parts"])
LIM = {p: th["cooling"][p]["limit_c"] for p in PARTS}
TJ_TYP = {p: tj("typ", "required", p) for p in PARTS}
TJ_WORST = {p: tj("worst", "required", p) for p in PARTS}
H_REQ = {p: th["cooling"][p]["h_required"] for p in PARTS}
n_over_typ = sum(TJ_TYP[p] > LIM[p] for p in PARTS)
n_over_worst = sum(TJ_WORST[p] > LIM[p] for p in PARTS)
h_reg = [H_REQ[p] for p in PARTS if isinstance(H_REQ[p], (int, float)) and p not in ("U14", "U30")]


def tj_rep(case, p):
    """A junction temperature as headlined: the number inside the thermal model's range, else 'above <top of range>'."""
    return th["cases"][case]["by_ambient"]["required"][p]["tj_report"]
pa = th["pa_current_limit_ma"]
budget = loads["budget"]
bw, bt = budget["with_floor"]["max"], budget["with_floor"]["typ"]
bwk, btk = budget["known"]["max"], budget["known"]["typ"]
hp = inp["hot_plug"]["headline"]
hp_lt = J("hotplug_ltspice.json")        # the committed circuits run in LTspice over the assumed cables (ana-12 step 5)
ic = inp["input_capacitance"]
rated = [r for r in audit if r["rated_min_c"] != ""]  # the lines that carry a temperature rating (not mechanical, not unrated)
n_lines = len(audit)
n_rated = len(rated)
aud = {
    "n_lines": n_lines, "n_rated": n_rated,
    "amb_inside": sum(r["ambient_only_70c"] == "inside" for r in rated),
    "typ_outside": sum(r["typical_70c"] == "outside" for r in rated),
    "worst_outside": sum(r["worst_70c"] == "outside" for r in rated),
    "goal_outside": sum(r["ambient_only_goal"] == "outside" for r in rated),
    "no_rating": sum(r["ambient_only_70c"] == "no rating" for r in audit),
    "jlc": sum(r["rating_basis"] == "jlc" for r in audit),
}

# --------------------------------------------------------------------------------------------- status words
MEETS, MARGINAL, GAP, NOTYET, INFO = "Meets", "Marginal", "Gap", "Not checked yet", "Information"
# a comparison with design guidance that is not a limit (tools/deckkit.py rule: reference; a minimum-type reference): the
# 20 to 60 % ripple ratio, the sheets' recommended input capacitance and the 45 deg phase-margin rule
MIN_BELOW_REF, MIN_ABOVE_REF = "Below reference minimum", "Above reference minimum"
# the verdicts that rest on the assumed rule for a capacitor with no DC-bias curve (bucks.keep_min)
ASSUMED_RULE = "rests on the assumed no-curve capacitor rule"


def pct(x):
    return f"{100 * x:.1f}"


k_lo = min(bs[r]["k_min"] for r in RAILS)
k_hi = max(bs[r]["k_max"] for r in RAILS)
k_typ_lo = min(bs[r]["k_typ"] for r in RAILS)
k_typ_hi = max(bs[r]["k_typ"] for r in RAILS)
u17 = bs["1V0"]
peak_max = max(bs[r]["peak_max_a"] for r in RAILS)
isat = bs["1V0"]["isat_a"]
ilim_max = bucks["lmr"]["ilim"]["max"]
u22, u24, u21, u20, u39 = rs["U22"], rs["U24"], rs["U21"], rs["U20"], rs["U39"]
load_pct_max = max(rs[r]["load_pct"] for r in REG_ORDER)
load_pct_arg = max(REG_ORDER, key=lambda r: rs[r]["load_pct"])
i12_min_w = bw["i12_at_min_supply_mA"] / 1000
i12_typ = bt["i12_mA"] / 1000
p12_max, p12_typ = bw["p12_W"], bt["p12_W"]
rail_worst_uf, rail_rec_uf, rail_typ_uf = (ic["all_consumers"]["rail_worst_with_jack_uF"],
                                           ic["all_consumers"]["recommended_total_uF"],
                                           ic["all_consumers"]["rail_typ_with_jack_uF"])
U17_FIX_500 = bucks["options"]["1V0"]["variant_500khz"][L_FIT]
U17_FIX_5V6 = bucks["options"]["1V0"]["fed_from_5v6"]["u17"][L_FIT]

F = {
    "v_nom": g(V_NOM), "rf_w": f2(th["inputs"]["p_rf_w"]),
    "v_min": g(V_MIN), "v_max": g(V_MAX), "t_cold": f0(T_COLD), "t_hot": f0(T_HOT), "t_hot_goal": f0(T_HOT_GOAL),
    "t_cold_goal": f0(T_COLD_GOAL), "i_goal": g(I_GOAL_A), "i_report": g(I_REPORT_A),
    "n_parts": len(PARTS), "n_over_typ": n_over_typ, "n_over_worst": n_over_worst,
    "rise_typ": f0(th["board_rise"]["typ"]["avg_c"]), "rise_worst": f0(th["board_rise"]["worst"]["avg_c"]),
    "board_w_typ": f1(th["cases"]["typ"]["board_total_w"]), "board_w_worst": f1(th["cases"]["worst"]["board_total_w"]),
    "tj_typ_lo": f0(min(TJ_TYP.values())), "tj_typ_hi": tj_rep("typ", max(TJ_TYP, key=TJ_TYP.get)),
    "tj_worst_lo": tj_rep("worst", min(TJ_WORST, key=TJ_WORST.get)), "tj_worst_hi": tj_rep("worst", max(TJ_WORST, key=TJ_WORST.get)),
    "lim_lo": f0(min(LIM.values())), "lim_hi": f0(max(LIM.values())),
    "h_reg_lo": f0(min(h_reg)), "h_reg_hi": f0(max(h_reg)), "h_pa": f0(H_REQ["U14"]),
    "h_main": f0(th["inputs"]["h_main"]), "h_sens_lo": f0(th["inputs"]["h_sens"][0]), "h_sens_hi": f0(th["inputs"]["h_sens"][1]),
    "pa_tj_typ": tj_rep("typ", "U14"), "pa_tj_worst": tj_rep("worst", "U14"), "pa_lim": f0(LIM["U14"]),
    "pa_floor_ma": f0(pa["floor_ma"]), "pa_limit_ma": f0(pa["limit_ma"]), "pa_sens": f1(pa["sensitivity_c_per_100ma"]),
    "pa_ta_max": f0(th["cooling"]["U14"]["ta_max_c"]), "pa_tj_h15": f0(tj("worst_h15", "required", "U14")),
    "fpga_tj_worst": tj_rep("worst", "U30"), "fpga_lim": f0(LIM["U30"]), "h_fpga": f0(H_REQ["U30"]),
    "n_lines": n_lines, "n_rated": n_rated, "amb_inside": aud["amb_inside"], "typ_outside": aud["typ_outside"],
    "worst_outside": aud["worst_outside"], "goal_outside": aud["goal_outside"], "no_rating": aud["no_rating"],
    # the bucks
    "ton_typ": f0(u17["t_on_typ_ns"]), "ton_worst": f0(u17["t_on_worst_ns"]), "ton_min": f0(bucks["lmr"]["ton_min_s"] * 1e9),
    "fold_typ": f1(u17["vin_foldback_typ_v"]), "fold_fmax": f2(u17["vin_foldback_fsw_max_v"]),
    "fold_worst": f1(u17["vin_foldback_worst_v"]),
    "ton_margin_pct": f0(100 * (u17["t_on_typ_ns"] / (bucks["lmr"]["ton_min_s"] * 1e9) - 1)),
    "k_lo": pct(k_lo), "k_hi": pct(k_hi), "k_typ_lo": pct(k_typ_lo), "k_typ_hi": pct(k_typ_hi),
    "k_rec_lo": f0(100 * bucks["lmr"]["k_range"][0]), "k_rec_hi": f0(100 * bucks["lmr"]["k_range"][1]),
    "peak_max": f2(peak_max), "isat": f2(isat), "ilim_max": f1(ilim_max), "ilim_min": f1(bucks["lmr"]["ilim"]["min"]),
    "ilim_over_isat": f2(ilim_max / isat),
    # the regulators
    "u22_head": f0(-u22["headroom_worst_mv"]), "u22_vin": g(u22["vin_min_v"], 4), "u22_vout": g(u22["vout_max_v"], 4),
    "u24_head": f0(-u24["headroom_worst_mv"]),
    # what a regulator out of regulation gives against the lowest supply of the parts on its output (regulators.py)
    "u22_dropout": g(regs["regulators"]["U22"]["headroom"]["cases"]["local_worst"]["dropout_output_v"], 4),
    "u22_floor": g(regs["regulators"]["U22"]["headroom"]["load_floor"]["v"], 3),
    "u22_floor_margin": f0(1000 * regs["regulators"]["U22"]["headroom"]["cases"]["local_worst"]["load_margin_v"]),
    "u24_dropout": g(regs["regulators"]["U24"]["headroom"]["cases"]["local_worst"]["dropout_output_v"], 4),
    "u24_floor": g(regs["regulators"]["U24"]["headroom"]["load_floor"]["v"], 3),
    "u24_floor_margin": f0(1000 * regs["regulators"]["U24"]["headroom"]["cases"]["local_worst"]["load_margin_v"]),
    "vdo_max_ld": f0(1000 * regs["regulators"]["U22"]["headroom"]["vdo_max_at_max_load_v"]),
    "u21_cmin": f2(u21["c_min_shown_uF"]), "u21_clo": g(u21["c_range_uF"][0]),
    "u21_ctyp": f2(u21["c_typ_uF"]), "u20_cmax": f1(u20["c_max_uF"]), "u20_chi": f0(u20["c_range_uF"][1]),
    "u20_cmargin": f1(u20["c_range_uF"][1] - u20["c_max_uF"]),
    "u21_keep_pct": f0(100 * (1 + regs["regulators"]["U21"]["capacitance"]["bias_change_at_typ"])),
    "load_pct_max": f0(load_pct_max), "load_pct_ref": load_pct_arg,
    # the 12 V input
    "i12_min": f2(i12_min_w), "i12_typ": f2(i12_typ), "p12_max": f1(p12_max), "p12_typ": f1(p12_typ),
    "i12_min_known": f2(bwk["i12_at_min_supply_mA"] / 1000), "fb11_rating": f1(loads["fb11"]["rating_mA"] / 1000),
    "hp_central": f0(hp["estimate_central_v"]), "hp_lo": f0(hp["estimate_range_v"][0]), "hp_hi": f0(hp["estimate_range_v"][1]),
    "hp_bound": f0(hp["bound_v"]), "hp_r24": f2(hp["r_for_24v_ohm"]),
    "hp_lin_hi": f1(hp_lt["linear_range_v"][1]), "hp_twice": f1(2 * hp_lt["vin_v"]),
    "hp_lt_lo": f1(hp_lt["ltspice_range_v"][0]), "hp_lt_hi": f1(hp_lt["ltspice_range_v"][1]),
    "hp_lt_dev": f1(hp_lt["worst_ltspice_vs_model_pct"]),
    "jack_v": f0(inp["hot_plug"]["limits"]["jack_v"]), "cap_v": f0(inp["hot_plug"]["limits"]["cap_v"]),
    "buck_v": f0(inp["hot_plug"]["limits"]["buck_v"]), "u21_v": f0(inp["hot_plug"]["limits"]["u21_v"]),
    "ic_typ_each": f2(ic["claim_check"]["typ_uF_each_at_12v"]), "ic_min_each": f2(ic["claim_check"]["min_uF_each_at_12p6v"]),
    "rail_worst_uf": f1(rail_worst_uf), "rail_typ_uf": f1(rail_typ_uf), "rail_rec_uf": f1(rail_rec_uf),
    "reverse_excess": f1(inp["faults"]["reverse"]["parts"][0]["excess_v"]),
    "damper_peak": f0(inp["options"]["electrolytic_damper"]["peak_with_damper_central_v"]),
    "schottky_vf": f2(inp["options"]["series_schottky"]["allowed_vf_v"]),
    "u17_fix_500_fold": f0(U17_FIX_500["on_time"]["vin_foldback_worst_v"]),
}
F["bp28_value"] = (f"0 to {F['t_hot']} required; {F['t_cold_goal']} to {F['t_hot_goal']} goal: not met in still air; "
                   f"at {F['t_hot']} C the cooling that holds every junction limit is a film coefficient of {F['h_reg_lo']} to "
                   f"{F['h_reg_hi']} W/m^2 K (regulators, converters, ADC), {F['h_fpga']} (FPGA) and {F['h_pa']} (PA), against "
                   f"{F['h_main']} in still air")
F["bp27_value"] = (f"{F['v_min']} to {F['v_max']} V; at least {F['i12_min']} A at {F['v_min']} V worst case, "
                   f"{F['i12_typ']} A typical at 12 V")

# ---- the ana-01 audit: the figures of record from the survey's circuits and the deep dives (survey.json, survey_ltspice.json,
# buck_loop.json). The one-node figures of input12v.py (C64 alone; one local capacitor per converter) stay as the local bounds.
SV = J("survey.json")
SVR = SV["rows"]
SVL = J("survey_ltspice.json")["circuits"]
SVF = J("survey_fit.json")
BL = J("buck_loop.json")["bucks"]
_hpm = SVL["sv_hotplug_fb11"]["meas"]
_bm = SVL["sv_board_12v"]["meas"]
_loc = {u: inp["input_capacitance"]["consumers"][u]["ripple"] for u in ("U17", "U18", "U19")}
_node = {k: _bm["rip_" + k] for k in ("n12", "n17", "n18", "n19", "n21")}
F.update({
    # hot plug of record: the whole input network with FB11 (sim/sv_hotplug_fb11), central cable (1 uH, 0.1 ohm) and the grid
    "hp_local": F["hp_central"], "hp_local_lo": F["hp_lo"], "hp_local_hi": F["hp_hi"],
    "hp_central": f1(SVR["con2"]["typ"]), "hp_lo": f1(min(_hpm["vpk_con"])), "hp_hi": f1(max(_hpm["vpk_con"])),
    "hp_rail": f1(SVR["c12"]["n12_central"]), "hp_rail_lo": f1(min(_hpm["vpk_n12"])), "hp_rail_hi": f1(max(_hpm["vpk_n12"])),
    "hp_ipk": f1(SVR["fb11"]["typ"]), "hp_ipk_worst": f1(SVR["fb11"]["worst"]),
    # 12 V ripple of record: one node, all capacitors, three bucks switching (sim/sv_board_12v)
    "rip_node": f0(1e3 * _node["n12"][0]), "rip_trace_hi": f0(1e3 * max(v[1] for v in _node.values())),
    "rip_u19_trace": f0(1e3 * _node["n19"][1]),
    "rip_stag_lo": f0(1e3 * min(v[2] for v in _node.values())), "rip_stag_hi": f0(1e3 * max(v[2] for v in _node.values())),
    "rip_local_lo": f0(min(r["at_typ_mv"] for r in _loc.values())), "rip_local_hi": f0(max(r["at_worst_mv"] for r in _loc.values())),
    "rip_jack": f1(SVR["net_jack"]["typ"]),
    "irms_max": f2(max(max(_bm["irms_" + c]) for c in ("c60", "c61", "c62", "c70", "c71", "c89"))),
    "irms_max_ref": max(("C60", "C61", "C62", "C70", "C71", "C89"), key=lambda c: max(_bm["irms_" + c.lower()])),
    # buck loops (buck_loop.py): typical and worst phase margin, both models, and the options evaluated (not applied)
    "pm_rule": f0(SV["pm_rule_deg"]),
    "pm_typ_lo": f0(min(b["fitted"]["pm_typ_avg"] for b in BL.values())),
    "pm_typ_hi": f0(max(b["fitted"]["pm_typ_avg"] for b in BL.values())),
    "pm_rid_lo": f0(min(b["fitted"]["pm_typ_ridley"] for b in BL.values())),
    "pm_rid_hi": f0(max(b["fitted"]["pm_typ_ridley"] for b in BL.values())),
    "pm_unc_lo": f0(min(b["fitted"]["unc_typ_deg"] for b in BL.values())),
    "pm_unc_hi": f0(max(b["fitted"]["unc_typ_deg"] for b in BL.values())),
    "pm_worst_lo": f0(min(b["fitted"]["pm_worst_avg"] for b in BL.values())),
    "pm_worst_hi": f0(max(b["fitted"]["pm_worst_avg"] for b in BL.values())),
    "pm_by_buck": "; ".join(f"{u} {b['fitted']['pm_typ_avg']:.0f} / {b['fitted']['pm_typ_ridley']:.0f} deg typical, "
                            f"{b['fitted']['pm_worst_avg']:.0f} / {b['fitted']['pm_worst_ridley']:.0f} deg worst" for u, b in BL.items()),
    "pm_fc_lo": f0(min(b["fitted"]["fc_typ_hz"] for b in BL.values()) / 1e3),
    "pm_fc_hi": f0(max(b["fitted"]["fc_typ_hz"] for b in BL.values()) / 1e3),
    "opt_ind": "; ".join(f"{u} {b['options']['inductor']['l_uh']:g} uH {b['options']['inductor']['pm_typ_avg']:.0f} / "
                         f"{b['options']['inductor']['pm_worst_avg']:.0f} deg" for u, b in BL.items()),
    "opt_cff": "; ".join(f"{u} {b['options']['cff']['cff_pf']:g} pF {b['options']['cff']['pm_typ_avg']:.0f} / "
                         f"{b['options']['cff']['pm_worst_avg']:.0f} deg" for u, b in BL.items()),
    "opt_both": "; ".join(f"{u} {b['options']['both']['l_uh']:g} uH with {b['options']['both']['cff_pf']:g} pF "
                          f"{b['options']['both']['pm_typ_avg']:.0f} / {b['options']['both']['pm_worst_avg']:.0f} deg" for u, b in BL.items()),
    **{f"opt_{k}_rng": (f"{min(b['options'][k]['pm_typ_avg'] for b in BL.values()):.0f} to {max(b['options'][k]['pm_typ_avg'] for b in BL.values()):.0f} deg typical, "
                        f"{min(b['options'][k]['pm_worst_avg'] for b in BL.values()):.0f} to {max(b['options'][k]['pm_worst_avg'] for b in BL.values()):.0f} worst")
       for k in ("inductor", "cff", "both")},
    "l_eq11_lo": f1(min(min(b["l_eq11_uh"].values()) for b in BL.values())),
    "l_eq11_hi": f1(max(max(b["l_eq11_uh"].values()) for b in BL.values())),
    # regulator stability (the survey's LDO loops) and headroom of U25 (the record's fixed dropout)
    "ld_pm": ", ".join(f"{r} {SVR[r.lower() + '_loop']['worst']:.0f}" for r in ("U22", "U23", "U24", "U25")),
    "ld_pm_lo": f0(min(SVR[r + "_loop"]["worst"] for r in ("u22", "u23", "u24", "u25"))),
    "ld_pm_hi": f0(max(SVR[r + "_loop"]["worst"] for r in ("u22", "u23", "u24", "u25"))),
    "ld_step_u22": f0(SVR["u22_step"]["typ"]), "ld_step_u25": f0(SVR["u25_step"]["typ"]),
    "lp_pm_u20": f0(SVR["u20_loop"]["worst"]), "lp_pm_u39": f0(SVR["u39_loop"]["worst"]),
    "tps_pm_lo": f0(SVR["u21_loop"]["worst"]), "tps_pm_hi": f0(SVR["u21_loop"]["typ"]),
    "u25_head": f0(-rs["U25"]["headroom_worst_mv"]),
    "u25_head_curve": f0(1000 * regs["regulators"]["U25"]["headroom"]["cases"]["local_worst"]["margin_curve_v"]),
    "u24_head_curve": f0(1000 * regs["regulators"]["U24"]["headroom"]["cases"]["local_worst"]["margin_curve_v"]),
    "u22_head_curve": f0(1000 * regs["regulators"]["U22"]["headroom"]["cases"]["local_worst"]["margin_curve_v"]),
    "u21_head": f0(rs["U21"]["headroom_worst_mv"]), "u20_head": f0(rs["U20"]["headroom_worst_mv"]),
    # thermal: the film coefficient of record and the parts still over at the typical case
    "h_typ": f1(th["inputs"]["h_typ"]), "h_worst": f2(th["inputs"]["h_main"]),
    "rise_typ1": f1(th["board_rise"]["typ"]["avg_c"]), "rise_worst1": f1(th["board_rise"]["worst"]["avg_c"]),
    "over_typ_list": ", ".join(f"{p} ({TJ_TYP[p]:.0f} C against {LIM[p]:.0f})" for p in PARTS if TJ_TYP[p] > LIM[p]),
    # the LD39200 fit scored on ST's own stable case (p1, Figure 27: 10 uF ceramic, 5 mohm): the reason the model cannot decide
    "ld_check20": f1(SVF["ld39200"]["pm_check20_deg"]),
})


def stack_groups():
    """What the worst-case board dissipation stacks, by group: (words, typical W, worst W), from thermal.json powers (the
    worst is every maximum at once: maximum currents, the PA at its 650 mA maximum, the FPGA static at twice the process
    and its dynamic power four times the report, the regulators at the lowest output and highest input)."""
    pt, pm = th["powers"]["typ"], th["powers"]["max"]
    grp = [("the PA (650 mA maximum against 520 mA typical)", ["U14"]),
           ("the FPGA (static twice the typical process, dynamic four times the report)", ["U30"]),
           ("the linear regulators (maximum loads, highest input)", ["U20", "U21", "U22", "U23", "U24", "U25", "U39"]),
           ("the bucks (maximum loads)", ["U17", "U18", "U19"]), ("the ADC", ["U8"])]
    out = [(w, sum(pt["p_w"][r] for r in refs), sum(pm["p_w"][r] for r in refs)) for w, refs in grp]
    out.append(("the rest of the board (every other load at its maximum)", pt["total_w"] - sum(pt["p_w"].values()),
                pm["total_w"] - sum(pm["p_w"].values())))
    return out


F["stack_text"] = (f"from {F['board_w_typ']} W typical it adds " +
                   "; ".join(f"{w} {m - t:+.2f} W" for w, t, m in sorted(stack_groups(), key=lambda x: -(x[2] - x[1]))))


# --------------------------------------------------------------------------------------------- charts
def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=9)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(BUILD / name, dpi=170)
    plt.close(fig)


HOTPLUG_REFS = ["CON2", "FB11", "C64", "C60", "C61", "C62", "C70", "C71", "C89"]


def chart_sheet():
    """The power sheet of the KiCad schematic with the parts of the hot-plug circuit boxed (the circuit of
    sim/hotplug_input.asc: each capacitor is the refdes boxed, the adapter lead and contact sit behind CON2). The crop is made
    from the headless PDF export (kicad-cli sch export pdf), as in analysis/33_rf_chain."""
    import importlib.util
    from matplotlib.patches import Rectangle
    p13 = REPO / "analysis" / "13_parts_final"
    spec = importlib.util.spec_from_file_location("par13_sch_geom", p13 / "sch_geom.py")
    sg = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = sg
    spec.loader.exec_module(sg)
    proj = sg.Project(REPO / "kicad" / "fmcw3.kicad_sch", BUILD / "geom" / "pdf_2rx")
    inst = next(i for i in proj.instances if i.name == "power")
    boxes = [b for b in proj.placed() if b.instance.path == inst.path and b.ref in HOTPLUG_REFS]
    missing = sorted(set(HOTPLUG_REFS) - {b.ref for b in boxes})
    if missing:
        raise SystemExit(f"error: 31_power/figures.py: {missing} are not on the power sheet")
    page = proj.pdf_page(inst)
    img = plt.imread(str(proj.render(page)))
    h, w = img.shape[:2]
    pw, ph = proj.paper_mm(inst)
    k = w / pw
    m = 12.0
    x0, y0 = max(min(b.box[0] for b in boxes) - m, 0.0), max(min(b.box[1] for b in boxes) - m, 0.0)
    x1, y1 = min(max(b.box[2] for b in boxes) + m, pw), min(max(b.box[3] for b in boxes) + m, ph)
    fig, ax = plt.subplots(figsize=(11.0, max(3.0, min(7.0, 11.0 * (y1 - y0) / (x1 - x0)))))
    ax.imshow(img[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)])
    for b in boxes:
        a, b_, c, d_ = b.box
        ax.add_patch(Rectangle(((a - x0) * k - 5, (b_ - y0) * k - 5), (c - a) * k + 10, (d_ - b_) * k + 10, fill=False, ec=RED, lw=1.6))
    ax.set_title("Power sheet of the 2-RX schematic, boxed: " + ", ".join(HOTPLUG_REFS), fontsize=10, color="#333333")
    ax.axis("off")
    fig.tight_layout()
    save(fig, "sch_power.png")


# --------------------------------------------------------------------------------------------- tables
def judge(margin, scale, tight=0.10):
    """Result word: Gap below the limit, Marginal inside `tight` of it (of `scale`), Meets otherwise."""
    return GAP if margin < 0 else (MARGINAL if margin < tight * scale else MEETS)


def checks():
    """One row per check and part: the limit, the typical and the worst-case value, the result, the source."""
    rows = []
    ton = bucks["lmr"]["ton_min_s"] * 1e9
    for u, r in BUCK_RAIL.items():
        s, rr = bs[r], bucks["rails"][r]
        rows.append([f"{u} {r}: on-time", f">= {ton:.0f} ns (typical only)", f"{s['t_on_typ_ns']:.0f} ns", f"{s['t_on_worst_ns']:.0f} ns",
                     judge(s["t_on_worst_ns"] - ton, ton), "LMR51420 p.5"])
    for u, r in BUCK_RAIL.items():
        s, rr = bs[r], bucks["rails"][r]
        k0, k1 = bucks["lmr"]["k_range"]
        rows.append([f"{u} {r}: ripple ratio", f"reference {100 * k0:.0f} to {100 * k1:.0f} % of 2 A (design guidance, not a limit)", f"{pct(s['k_typ'])} %",
                     f"{pct(s['k_min'])} to {pct(s['k_max'])} %", MIN_BELOW_REF if s["k_min"] < k0 else MIN_ABOVE_REF, "LMR51420 p.18; P2"])
    for u, r in BUCK_RAIL.items():
        s, rr = bs[r], bucks["rails"][r]
        rows.append([f"{u} {r}: peak against saturation", f"< {s['isat_a']:.2f} A", f"{rr['peak']['peak_typ_a']:.2f} A", f"{s['peak_max_a']:.2f} A",
                     judge(s["isat_a"] - s["peak_max_a"], s["isat_a"]), "APS0650M330A p.6"])
    for u, r in BUCK_RAIL.items():
        s, rr = bs[r], bucks["rails"][r]
        ilim = bucks["lmr"]["ilim"]["min"]
        rows.append([f"{u} {r}: peak against current limit", f"< {ilim:.1f} A (minimum)", f"{rr['peak']['peak_typ_a']:.2f} A", f"{s['peak_max_a']:.2f} A",
                     judge(ilim - s["peak_max_a"], ilim), "LMR51420 p.5"])
    for u, r in BUCK_RAIL.items():
        s, rr = bs[r], bucks["rails"][r]
        rows.append([f"{u} {r}: fault at the current limit", f"limit {bucks['lmr']['ilim']['max']:.1f} A below the saturation current",
                     "no" if not s["fault_saturates_at_ilim_typ"] else "yes", "saturates" if s["fault_saturates_at_ilim_max"] else "holds",
                     INFO, "LMR51420 p.5; APS0650M330A p.6"])
    for u, r in BUCK_RAIL.items():
        rr = bucks["rails"][r]["output_ripple"]
        rows.append([f"{u} {r}: output ripple", "no limit (the sheet's example is 0.5 %)", f"{1000 * rr['dv_typ_v']:.2f} mV", f"{1000 * rr['dv_worst_v']:.2f} mV",
                     INFO, "LMR51420 p.18"])
    for u, b in BL.items():
        fl = b["fitted"]
        rows.append([f"{u} {b['rail']}: loop phase margin (model)", f"reference >= {SV['pm_rule_deg']:.0f} deg (design guidance, not a limit)",
                     f"{fl['pm_typ_avg']:.0f} deg ({fl['pm_typ_ridley']:.0f} Ridley)",
                     f"{fl['pm_worst_avg']:.0f} deg ({fl['pm_worst_ridley']:.0f} Ridley)" + (f"; {ASSUMED_RULE}" if u == "U17" else ""),
                     MIN_BELOW_REF if fl["pm_worst_avg"] < SV["pm_rule_deg"] else MIN_ABOVE_REF, "buck_loop.py; P18"])
    rows.append(["12 V: switching ripple of the node", "no limit (supply-noise analysis)", f"{F['rip_node']} mV p-p (all capacitors)",
                 f"{F['rip_trace_hi']} mV (trace inductance); local bound {F['rip_local_hi']} mV", INFO, "sim/sv_board_12v"])
    for r in REG_ORDER:
        d, s = regs["regulators"][r], rs[r]
        h = d["headroom"]
        rows.append([f"{r}: input headroom", ">= 0 mV", f"{1000 * h['margin_typ_v']:.0f} mV", f"{s['headroom_worst_mv']:.0f} mV",
                     judge(s["headroom_worst_mv"], 100 * s["vout_v"]), "regulator sheet, dropout table"])
    for r in REG_ORDER:
        d, s = regs["regulators"][r], rs[r]
        lc = d["load_check"]
        rows.append([f"{r}: load", f"<= {1000 * lc['rating_a']:.0f} mA", f"{1000 * lc['typ_a']:.0f} mA", f"{1000 * lc['max_a']:.0f} mA",
                     judge(lc["rating_a"] - lc["max_a"], lc["rating_a"]), lc["rating_src"][0] + f" p.{lc['rating_src'][1]}"])
    for r in REG_ORDER:
        s = rs[r]
        lo, hi = s["c_range_uF"]
        # the band rule of tools/coverage.py (the survey rows caps_3v0, caps_adc_3v0, caps_10v): the margin to the nearer edge
        # of the window as a share of its width, Marginal under 10 %
        m_band = min(s["c_min_shown_uF"] - lo, hi - s["c_max_uF"])
        res = (NOTYET if s["c_min_shown_uF"] <= 0 else GAP if m_band < 0 else MARGINAL if m_band < 0.10 * (hi - lo) else MEETS)
        lim_txt, src = f"{lo:g} to {hi:g} uF", "regulator sheet"
        if SV["rows"][r.lower() + "_cap"]["rests_on_assumed_rule"] and res in (MEETS, MARGINAL):
            lim_txt += f" (the minimum {ASSUMED_RULE})"
        if r in ("U22", "U23", "U24", "U25"):
            # ana-01 audit review: the LD39200's stability is its Figure 20 (capacitance against ESR), not the range alone, and
            # the loop fitted to that plot scores ST's own stable case (10 uF ceramic, 5 mohm; p1, Figure 27) at 0.7 deg, so it
            # cannot decide pass or fail (P36): not shown, Not checked yet (the deck's word for it)
            res = NOTYET
            lim_txt = (f"{lo:g} to {hi:g} uF and Figure 20's ESR: not shown (the fitted loop scores ST's own 10 uF / 5 mohm case "
                       f"at {SVF['ld39200']['pm_check20_deg']:.1f} deg, so it cannot decide; P36)")
            src = "LD39200 p.13 Figure 20, p.14 Figure 27; sim/survey_fit.json"
        rows.append([f"{r}: output capacitance", lim_txt, f"{s['c_typ_uF']:.2f} uF",
                     f"{s['c_min_shown_uF']:.2f} to {s['c_max_uF']:.1f} uF", res, src])
    for p in sorted(PARTS):
        rows.append([f"{p}: junction at {F['t_hot']} C", f"<= {LIM[p]:.0f} C", f"{tj_rep('typ', p)} C", f"{tj_rep('worst', p)} C",
                     judge(LIM[p] - TJ_WORST[p], LIM[p]), "per part, thermal table; above 175 C the cooling it needs is the number"])
    rows.append(["12 V: input current", f"<= {F['i_goal']} A goal", f"{F['i12_typ']} A", f"{F['i12_min']} A (lower bound)",
                 judge(I_GOAL_A - i12_min_w, I_GOAL_A), "requirements"])
    rows.append(["12 V: input capacitance on the rail", f"reference >= {F['rail_rec_uf']} uF (the sheets' recommendation, not a limit)", f"{F['rail_typ_uf']} uF", f"{F['rail_worst_uf']} uF",
                 MIN_BELOW_REF if rail_worst_uf < rail_rec_uf else MIN_ABOVE_REF, "LMR51420 p.19; TPS7A49 p.5; P4"])
    rows.append(["12 V: hot plug peak at C64 (whole network, FB11)", f"<= {F['jack_v']} V jack, {F['cap_v']} V capacitors", f"{F['hp_central']} V central lead",
                 f"{F['hp_hi']} V ({F['hp_lo']} to {F['hp_hi']} over the leads)", GAP, "CUI PJ-102AH p.1; capacitor sheet; sim/sv_hotplug_fb11"])
    rows.append(["12 V: reversed adapter", f"-0.3 V absolute minimum", "n/a", f"-{V_MAX} V",
                 GAP, "LMR51420 p.4; TPS7A49 p.5"])
    write("checks.csv", ["Check", "Limit", "Typical", "Worst case", "Result", "Source"], rows)
    F["n_checks"] = len(rows)
    F["n_checks_gap"] = sum(r[4] == GAP for r in rows)
    F["n_checks_marginal"] = sum(r[4] == MARGINAL for r in rows)
    F["n_checks_meets"] = sum(r[4] == MEETS for r in rows)
    F["n_checks_info"] = sum(r[4] in (INFO, NOTYET) for r in rows)
    F["n_checks_ref"] = sum(r[4] in (MIN_BELOW_REF, MIN_ABOVE_REF) for r in rows)


def src_page(row):
    s = (row.get("src") or [[]])[0]
    return f"{s[0]} p.{s[1]}" if s else ""


def tables():
    checks()
    # load of every rail: totals, with the PA at its 22 dBm floor
    write("rails.csv", ["Rail", "Source", "Typical (A)", "Maximum (A)", "Maximum with the PA floor (A)", "Rating (A)", "Peak at worst (A)"],
          [[r, f"buck {k}", g(loads["rails"][r]["dc_typ_a"]), g(loads["rails"][r]["dc_max_a"]), g(loads["rails"][r]["dc_max_with_floor_a"]),
            g(loads["limits"]["dc_a"]), g(loads["rails"][r]["peak_worst_a"])]
           for k, r in ((k, v) for k, v in BUCK_RAIL.items())])
    rows = sorted(cur["rows"], key=lambda r: -(r["max"] or 0))[:14]
    write("loads_top.csv", ["Part", "Rail", "Typical (mA)", "Maximum (mA)", "How", "Datasheet and page"],
          [[r["part"][:44], r["rail"], g(r["typ"] or 0), g(r["max"] or 0), r["how"], src_page(r)] for r in rows])
    n_how = Counter(r["how"] for r in cur["rows"])
    F["n_load_rows"] = len(cur["rows"])
    F["n_load_how"] = ", ".join(f"{k} {v}" for k, v in sorted(n_how.items()))
    unk = loads["unknown_rows"][0]
    F["pa_floor_row_ma"] = f0(unk["floor"]["max"]) if isinstance(unk["floor"], dict) and "max" in unk["floor"] else F["pa_floor_ma"]
    write("budget.csv", ["12 V budget", "Typical", "Maximum", "Typical with the PA floor", "Maximum with the PA floor"],
          [["Current at 12 V (mA)", f0(btk["i12_mA"]), f0(bwk["i12_mA"]), f0(bt["i12_mA"]), f0(bw["i12_mA"])],
           [f"Current at {F['v_min']} V (mA)", f0(btk["i12_at_min_supply_mA"]), f0(bwk["i12_at_min_supply_mA"]),
            f0(bt["i12_at_min_supply_mA"]), f0(bw["i12_at_min_supply_mA"])],
           ["Power at 12 V (W)", f1(btk["p12_W"]), f1(bwk["p12_W"]), f1(bt["p12_W"]), f1(bw["p12_W"])]])
    # the bucks
    brows = []
    for u, r in BUCK_RAIL.items():
        s, rr = bs[r], bucks["rails"][r]
        brows.append([f"{u} {r}", g(s["vout_v"], 4), f"{f0(s['t_on_typ_ns'])} / {f0(s['t_on_worst_ns'])}",
                      f"{f1(s['vin_foldback_typ_v'])} / {f1(s['vin_foldback_worst_v'])}",
                      f"{pct(s['k_min'])} to {pct(s['k_max'])}", f2(s["peak_max_a"]),
                      f"{f1(bucks['lmr']['ilim']['min'])} to {f1(bucks['lmr']['ilim']['max'])}",
                      f"{s['c_min_uF']:.0f} / {s['c_typ_uF']:.0f}", f2(s["dv_worst_mv"])])
    write("bucks.csv", ["Buck", "Vout (V)", "On-time typ / worst (ns)", "Fold-back Vin typ / worst (V)", "Ripple (% of 2 A)",
                        "Peak max (A)", "Current limit (A)", "Cout min / typ (uF)", "Output ripple worst (mV)"], brows)
    # the regulators
    rr = []
    for r in REG_ORDER:
        s, d = rs[r], regs["regulators"][r]
        rr.append([f"{r} {d['out_net'].strip('/').split('/')[-1]}", g(s["vout_v"], 4), f"{g(s['vin_min_v'], 4)} / {g(s['vout_max_v'], 4)}",
                   f"{s['headroom_worst_mv']:.0f}", f"{s['load_max_ma']:.0f} ({s['load_pct']} %)",
                   f"{g(s['c_range_uF'][0])} to {g(s['c_range_uF'][1])}", f"{f2(s['c_min_shown_uF'])} / {f2(s['c_typ_uF'])} / {f1(s['c_max_uF'])}",
                   f2(s["p_worst_w"])])
    write("regs.csv", ["Regulator", "Vout (V)", "Vin min / Vout max (V)", "Headroom worst (mV)", "Load max (mA)", "Sheet C range (uF)",
                       "C min / typ / max (uF)", "Dissipation worst (W)"], rr)
    # thermal
    tr = []
    for p in sorted(PARTS, key=lambda p: TJ_WORST[p] - LIM[p], reverse=True):
        h = H_REQ[p]
        tr.append([f"{p} {pname(p)}", f"{th['powers']['typ']['p_w'][p]:.2f} / {th['powers']['max']['p_w'][p]:.2f}",
                   f"{tj_rep('typ', p)} / {tj_rep('worst', p)}", f0(LIM[p]), h if isinstance(h, str) else f0(h),
                   f0(th["cooling"][p]["ta_max_c"])])
    write("thermal.csv", ["Part", "Power typ / max (W)", f"Tj at {F['t_hot']} C typ / worst (C)", "Limit (C)", "Film coefficient that meets the limit (W/m2K)",
                          "Highest ambient in still air (C)"], tr)
    # the temperature audit by class
    cl = {}
    for r in audit:
        c = cl.setdefault(r["class"], Counter())
        c["lines"] += 1
        c["parts"] += int(r["n"])
        if r["ambient_only_70c"] == "outside" or r["ambient_only_70c"] == "no rating":
            c["amb"] += 1
        if r["typical_70c"] == "outside":
            c["typ"] += 1
        if r["worst_70c"] == "outside":
            c["worst"] += 1
        if r["ambient_only_goal"] == "outside":
            c["goal"] += 1
        if r["rating_basis"] == "jlc":
            c["jlc"] += 1
    write("audit_classes.csv", ["Class", "Lines", "Parts", f"Outside at {F['t_hot']} C ambient", "Outside, typical local", "Outside, worst local",
                                f"Outside at the goal ({F['t_cold_goal']} to {F['t_hot_goal']} C)", "Rating from JLC only"],
          [[k, v["lines"], v["parts"], v["amb"], v["typ"], v["worst"], v["goal"], v["jlc"]] for k, v in sorted(cl.items())])
    F["n_classes"] = len(cl)
    # the lines that are findings other than T1
    out = []
    for r in audit:
        fnd = [x for x in r["finding"].split(";") if x and x != "T1"]
        if fnd:
            out.append([", ".join(fnd), r["line_refs"].split(";")[0] + (" ..." if ";" in r["line_refs"] else ""), r["mpn"],
                        f"{r['rated_min_c']} to {r['rated_max_c']} C ({r['rating_basis']})" if r["rated_max_c"] else "no rating on file",
                        r["rating_note"][:70]])
    write("parts_outside.csv", ["Finding", "Part", "Type", "Rating", "Note"], out)
    r25 = next(r for r in audit if "R25" in r["line_refs"].split(";"))
    write("parts_other.csv", ["Finding", "Parts", "Problem", "Option"], [
        ["T2", "U45, the IF amplifier", "Commercial grade: specified 0 to 70 C only", "The industrial grade of the same op-amp, same footprint"],
        ["T3", "FB4, the PA supply bead", "No temperature or current rating on file", "Fetch the Murata sheet, or use a bead with a sheet"],
        ["T4", "Y1 crystal, J2 header, R306, R307", "Rating from JLC only, or in conflict with the sheet",
         "Ask for the crystal's -40 to 85 C option; record the others"],
        ["T5", "R25 and three more resistors", f"R25 dissipates {float(r25['p_ratio_70c']):.1f} times its rating at {AMB_HOT}",
         "R25 to a larger value or a 0603 part"],
        ["T6", "R51 to R54 and R302", "The current through them is not on file", "Measure it on the first board"]])
    # the checks and where their limits come from
    write("limits_used.csv", ["Check", "Limit", "Source"], [
        ["Buck minimum on-time", f"{F['ton_min']} ns typical, no minimum or maximum", "LMR51420 datasheet p.5"],
        ["Buck frequency", "0.95 to 1.25 MHz (Y variant)", "LMR51420 datasheet p.5"],
        ["Inductor ripple ratio", f"{F['k_rec_lo']} to {F['k_rec_hi']} % of the rated current", "LMR51420 datasheet p.18"],
        ["Inductor saturation", f"{F['isat']} A typical", "APS0650M330A datasheet p.6"],
        ["Buck current limit", f"{F['ilim_min']} to {F['ilim_max']} A", "LMR51420 datasheet p.5"],
        ["Buck input capacitance", "4.7 uF or higher, rated twice the maximum input", "LMR51420 datasheet p.19"],
        ["Regulator dropout and capacitor range", "per regulator", "LP5907 p.4-6, TPS7A49 p.5, LD39200 p.6-7 and Figure 20"],
        ["Junction temperature", f"{F['lim_lo']} to {F['lim_hi']} C per part", "per part, in the thermal table"],
        ["Rated temperature range", "per BOM line", "per line, in the audit table"],
        ["12 V input", f"{F['v_min']} to {F['v_max']} V; goal {F['i_goal']} A, report above {F['i_report']} A", "the requirements (limits file)"],
        ["Ambient", f"{F['t_cold']} to {F['t_hot']} C; goal {F['t_cold_goal']} to {F['t_hot_goal']} C", "the requirements (limits file)"],
    ])
    # options for the register
    o = bucks["options"]

    def opt(name, rail_opts, rail, how):
        s = rail_opts
        ok = "meets" if s["on_time"]["ok_worst"] else "short"
        return [name, rail, ok, f"{pct(s['ripple']['k_min'])} to {pct(s['ripple']['k_max'])} %", f2(s["peak"]["peak_max_a"]),
                "saturates" if s["peak"]["fault_saturates_at_ilim_max"] else "holds", how]

    orows = [opt(f"Fitted {L_FIT}", bucks["rails"]["1V0"], "1V0", "")]
    for L in ("10 uH", "6.8 uH", "4.7 uH"):
        for r in RAILS:
            orows.append(opt(f"L {L}", o[r]["inductor"][L], r, ""))
    orows.append(opt(f"U17 500 kHz variant, {L_FIT}", U17_FIX_500, "1V0", "different part: 0.45 to 0.56 MHz"))
    orows.append(opt("U17 500 kHz variant, 10 uH", o["1V0"]["variant_500khz"]["10 uH"], "1V0", "different part: 0.45 to 0.56 MHz"))
    orows.append(opt(f"U17 fed from 5V6, {L_FIT}", U17_FIX_5V6, "1V0",
                     f"adds {o['1V0']['fed_from_5v6']['added_load_on_5v6_a']['max'] * 1000:.0f} mA to 5V6; enable pin moves too"))
    write("options_bucks.csv", ["Option", "Rail", "On-time at worst", "Ripple", "Peak max (A)", "Fault at current limit max", "Note"], orows)
    write("hotplug_parts.csv", ["Model part (hotplug_input.asc)", "Stands for", "Value"], [
        ["V1", "The adapter behind the jack CON2, stepped to its highest voltage", f"{F['v_max']} V"],
        ["Lcable", "The adapter's lead (assumed, not on file)", "1 uH (0.5 to 2 uH)"],
        ["Rcable", "The lead and the jack contact of CON2 (assumed, not on file)", "0.1 ohm (0.03 to 0.4 ohm)"],
        ["C64", "10 uF 25 V X5R at the jack, before the bead FB11 (the jack node alone)", "charge table of the vendor curve"],
        ["C60, C61, C62, C70, C71", "10 uF 25 V X5R behind FB11 (the bead is ignored in the lumped input)", "charge table each"],
        ["C89", "1 uF 50 V X5R behind FB11", "constant"]])
    ip = inp["options"]
    write("options_input.csv", ["Option", "Reverse", "Over-voltage", "Hot plug", "Cost to the U21 headroom", "Sizing"],
          [[ip[k]["what"][:80], ip[k]["reverse"][:60], ip[k]["over_voltage"][:60],
            ip[k].get("hot_plug", f"{F['damper_peak']} V peak with it, central estimate")[:70], ip[k]["effect_on_headroom"][:60],
            ip[k]["sizing"][:150]] for k in ("series_schottky", "series_pfet", "tvs", "fuse", "electrolytic_damper", "more_ceramics")])
    uo = regs["options"]["U21"]
    write("options_u21.csv", ["Added to U21", "C min / typ / max (uF)", "Within 2.2 to 10 uF at the worst case"],
          [[k.split(" (")[0], f"{f2(v['c_min_shown_uF'])} / {f2(v['c_typ_uF'])} / {f1(v['c_max_uF'])}",
            "yes" if v["max_ok"] and v["min_demonstrated"] else "no, maximum exceeded" if not v["max_ok"] else "no, minimum not shown"]
           for k, v in uo.items()])
    cs = bucks["cannot_show"]
    write("cannot_show.csv", ["What cannot be shown", "Why"],
          [[c.split(":")[0][:100], c.split(":", 1)[-1].strip()[:240]] if ":" in c else [c[:100], ""] for c in cs])
    # findings of this analysis
    ids = ["P1", "P2", "P4", "P6", "P9", "P10", "P11", "P12", "P13", "P18", "P19", "P20", "P21", "P22", "P31", "P36",
           "T1", "T2", "T3", "T4", "T5", "T6"]
    write("findings.csv", ["ID", "Status", "Sev", "What"], [[i, register[i]["status"], register[i]["severity"], register[i]["what"]]
                                                           for i in ids if i in register])


# --------------------------------------------------------------------------------------------- the deck (ana-12 step 8)
EVALS = [("Rail loads", "the current every rail carries, typical and maximum"),
         ("Bucks", "the three buck converters against their datasheet limits"),
         ("Regulators", "the seven linear regulators: headroom, load, capacitors"),
         ("Thermal model", "how hot each power part runs on the board's copper"),
         ("Temperature audit", "every fitted part against its rated temperature"),
         ("Hot plug", "what the 12 V input survives: a hot plug and a reversed adapter"),
         ("Rail voltage", "each rail's output against the range of every load on it")]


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


def rail_out(rail):
    """(typical, lowest, highest) output of a rail, the lowest and highest at the worst case with local temperature."""
    d = rv["rails"][rail]
    return d["typ"], d["cases"]["local_worst"]["min"], d["cases"]["local_worst"]["max"]


def deck():
    """(slides, pools, survey numbers): the deck's slides, the fact names read while each was built and the coverage.Num of
    each Survey slide (deck_index.write_index turns them into build/sources.csv)."""
    global F
    F = deck_index.Tracked(F)       # records the facts read while each slide is built
    F.take()
    t_hot = F["t_hot"]
    P = Pos()
    C = types.SimpleNamespace(**globals())
    anch = system.anchor_numbers(C)
    # ---- the bottom line: one row per root cause, worst first (the number of a row is the number drawn on the system picture)
    # grouped by the root cause of the survey's flags (ana-01 audit): still air, hot plug, buck loop, regulator stability, rail
    # ranges, other; build/flags_by_cause.csv lists the flagged rows of each cause
    # the buck loop is compared with the 45 deg design guidance, a reference and not a limit (ana-01 audit review): never a
    # Gap, counted apart; the U17 on-time is a Gap at the worst case, as in the survey row u17_switch and build/checks.csv
    ORDER = [("still", GAP), ("input", GAP), ("ripple", MIN_BELOW_REF), ("caps", GAP), ("railv", GAP), ("head", GAP),
             ("rated", GAP), ("ton", GAP), ("pacur", NOTYET), ("rest", MEETS)]
    # the decision table's rows, in order; every "(decision N)" of an item slide is the number of its row here
    DEC_ORDER = ["cool", "input", "setpts", "ind", "rated", "u21", "ton", "j2", "head"]
    D = {k: i for i, k in enumerate(DEC_ORDER, 1)}
    N = {k: i for i, (k, _) in enumerate(ORDER, 1)}
    STATUS = {i: s for i, (_, s) in enumerate(ORDER, 1)}
    n_gap = sum(s == GAP for s in STATUS.values())
    n_marg = sum(s == MARGINAL for s in STATUS.values())
    n_not = sum(s == NOTYET for s in STATUS.values())
    n_ref = sum(s == MIN_BELOW_REF for s in STATUS.values())
    # numbers of the rail-voltage crossings, from sim/rail_voltage.json
    mix = rail_out("5V")
    adf = rail_out("3V3A")
    vcca = rail_out("1V8")
    gain = rail_out("3V0")
    cr = {c["rail"]: c for c in rv["crossings"]}
    h22, h24 = regs["regulators"]["U22"]["headroom"], regs["regulators"]["U24"]["headroom"]

    def mv(x):
        return f"{1000 * x:+.0f} mV"

    item_pools = {}

    def item(key, title, tag, status, rows, figure, caption, sources, val_w=5.7, fig_h=4.95):
        item_pools[key] = F.take()
        s = {"layout": "summary", "title": title, "pills": [f"Result: {status}"], "tag": tag, "rows": rows, "size": 12, "gap": 0.1,
             "sources": sources, "val_w": val_w}
        if figure:
            s.update({"fig_h": fig_h, "figure": figure, "caption": caption})
        return key, s

    def R(finding, why, result, limit, margin, how, options, rec, status):
        return [["Finding", finding], ["Why it matters", why], ["Result", result], ["Limit", limit], ["Margin", margin],
                ["How obtained", how], ["Options", options], ["Recommendation", rec], ["Status", status]]

    h_lo, h_hi = F["h_reg_lo"], F["h_reg_hi"]
    items = []
    # 1 still air
    items.append(item("still", f"Still air, {t_hot} C: {F['n_over_worst']} of {F['n_parts']} over at worst, {F['n_over_typ']} typical", TAG_AMBIENT, GAP, R(
        f"At the worst case {F['n_over_worst']} of {F['n_parts']} hot parts exceed their junction limit at {t_hot} C in open still air; at the typical case {F['over_typ_list']}.",
        "Without airflow the PA and FPGA run past their ratings even at the typical case.",
        f"Cooling needed (film coefficient): regulators, converters and ADC {h_lo} to {h_hi} W/m2K, FPGA {F['h_fpga']}, PA {F['h_pa']}. Open still air gives {F['h_typ']} typical, {F['h_worst']} worst (computed; emissivity 0.9 assumed).",
        f"Junction limit of each part, {F['lim_lo']} C (FPGA) to {F['lim_hi']} C (PA), from its datasheet.",
        f"Short at the worst case for every part. Board dissipation (12 V power less the {F['rf_w']} W of RF leaving at the SMA): {F['board_w_typ']} W typical, {F['board_w_worst']} W worst; the board alone rises {F['rise_typ1']} to {F['rise_worst1']} C.",
        "Method 4: Thermal model, slide @@m4@@.",
        "Airflow over the board; a heat path from the PA and FPGA to the housing; lower dissipation (the 1.0 V buck fed from 5.6 V, a switching stage for the PA supply); a lower maximum ambient.",
        "Decide the housing and airflow first: every later temperature result depends on it.",
        f"Open: your decision (decision {D['cool']})."),
        "h_needed.png", f"Film coefficient each part needs to meet its limit at {t_hot} C, against still air and the model's forced-air limit.",
        "analysis/31_power/sim/thermal.json (cooling, cases, powers); datasheet theta values per part (thermal table); docs/findings.md P9"))
    # 1a the PA
    items.append(item("pa", f"The PA needs a heat path: {F['h_pa']} W/m2K at {t_hot} C", TAG_AMBIENT, GAP, R(
        f"At its {PA_DBM} supply current ({F['pa_floor_ma']} mA) the PA's junction is beyond the model's range in still air, typical and worst case.",
        "The PA is the largest heat source and sets the TX power: without a heat path it cannot run at the top of the ambient range.",
        f"{th['powers']['typ']['p_w']['U14']:.1f} W typical, {th['powers']['max']['p_w']['U14']:.1f} W worst in a 4 mm package; it meets its limit at {F['h_pa']} W/m2K (a heat sink or a metal heat path).",
        f"{F['pa_lim']} C junction (QPA9501 datasheet, page 2), 17 C/W to the paddle.",
        f"Each 100 mA adds {F['pa_sens']} C; the limit is reached at {F['pa_limit_ma']} mA with everything else unchanged.",
        "Method 4: Thermal model, slide @@m4@@.",
        "A copper or metal heat path under the PA to the housing; a lower PA supply voltage; accept a lower power (a finding of the RF analysis).",
        "Treat the PA heat path as part of the layout and housing design.",
        f"Open: your decision (decision {D['cool']}). The current at the required power settles the figure (row @@npacur@@)."),
        "pa.png", "PA junction against its supply current at the worst-case board; the model is not stated above its range.",
        "qorvo-qpa9501-datasheet p.2 (theta 17 C/W, 170 C); analysis/31_power/sim/thermal.json; docs/findings.md P9, N7"))
    # 1b parts against their rated range
    items.append(item("parts", f"{F['typ_outside']} of {F['n_rated']} rated parts are outside their range at {t_hot} C", TAG_AMBIENT, GAP, R(
        f"{F['typ_outside']} of {F['n_rated']} rated BOM lines are outside their range at the typical local temperature and {F['worst_outside']} at the worst case; at the ambient alone {F['amb_inside']} are inside.",
        "Capacitors, resistors and ICs held past their rating drift or age early; this follows from still air and goes with the cooling decision.",
        f"Local temperature is the ambient plus the board's heating plus the part's own; X5R ends at 85 C, most ICs at 85 to 125 C. The goal range ({AMB_GOAL_RANGE}) fails on {F['goal_outside']} lines alone.",
        "The rated temperature range of each BOM line, with the datasheet page (the audit table).",
        f"Over at the worst case on every line; {F['n_rated'] - F['typ_outside']} lines are inside at the typical case.",
        "Method 5: Temperature audit, slide @@m5@@.",
        "Cooling (the first item) fixes the count; the lines that fail at the ambient alone are the next item.",
        "Take the cooling decision first.",
        f"Open: your decision (decision {D['cool']})."),
        "audit_counts.png", "Rated BOM lines outside their temperature range at each condition.",
        "analysis/31_power/temperature_audit.csv; datasheets per line (audit table); docs/findings.md T1"))
    # 2 the 12 V input
    items.append(item("input", "The 12 V input has no protection against a hot plug", TAG_12V, GAP, R(
        f"No reverse protection, TVS or fuse: a hot plug rings to an estimated {F['hp_central']} V at C64 and {F['hp_rail']} V on the rail ({F['hp_lo']} to {F['hp_hi']} V at C64 over assumed adapter leads); a reversed adapter puts {F['reverse_excess']} V past the converters' minimum.",
        "A plugged-in adapter can exceed the ratings of the jack, the capacitors and the converters; a reversed one destroys the converters.",
        f"Whole network with FB11, LTspice: {F['hp_ipk']} A through FB11 ({F['hp_ipk_worst']} A worst). C64 alone (local bound): {F['hp_local']} V.",
        f"Jack {F['jack_v']} V, capacitors {F['cap_v']} V, TPS7A49 {F['u21_v']} V, converters {F['buck_v']} V.",
        f"{float(F['hp_central']) - float(F['jack_v']):.0f} V over the jack at the central lead (a placeholder), worst {F['hp_hi']} V.",
        "Method 6, slide @@m6@@; the survey's whole-network circuit (rows con2_hotplug, fb11_plugin, caps_12v).",
        f"A series P-channel MOSFET or Schottky (reverse); a TVS across the jack; a fuse; a bulk electrolytic ({F['damper_peak']} V peak with it); more ceramics do not lower the peak.",
        "Reverse protection plus a TVS and a damping capacitor; the parts are your choice.",
        f"Open: your decision (decision {D['input']})."),
        "hotplug.png", "Peak voltage of a hot plug against the ratings on the 12 V input.",
        "analysis/31_power/sim/input12v.json, hotplug_ltspice.json; cui-pj-102ah-datasheet p.1; ti-lmr51420-datasheet p.4; docs/findings.md P4, P22"))
    # 2a input capacitance
    items.append(item("icap", f"The 12 V rail holds {F['rail_worst_uf']} uF, {F['rail_rec_uf']} uF are recommended", TAG_12V, MIN_BELOW_REF, R(
        f"The derated capacitance on the 12 V rail is {F['rail_worst_uf']} uF at the worst case ({F['rail_typ_uf']} uF typical); the datasheets ask {F['rail_rec_uf']} uF in total.",
        "Too little input capacitance risks noise and instability on the converters' supply; it is also what damps a hot plug.",
        f"Every capacitor on the 12 V rail plus C64 at the jack, derated for {F['v_max']} V of bias, tolerance and class (a 10 uF 25 V part keeps {F['ic_min_each']} uF), against the sum of the sheets' recommendations: 4.7 uF at each of three converters, 2.2 uF at U21. The node's ripple with all of them: {F['rip_node']} mV p-p (up to {F['rip_trace_hi']} mV with trace inductance).",
        "The sheets' recommendation (not a limit): 4.7 uF or more at each LMR51420 (page 19), 2.2 uF at the TPS7A49 (page 5).",
        f"Total against total: {float(F['rail_rec_uf']) - float(F['rail_worst_uf']):.1f} uF short at the worst case. Per converter, its nearest capacitor alone keeps {F['ic_min_each']} uF against 4.7 uF.",
        "Method 6: Hot plug, slide @@m6@@ (the capacitor curve).",
        "Four more 10 uF ceramics per converter reach 4.7 uF each; or one bulk capacitor at the jack, which the hot-plug damping needs anyway.",
        "Settle it with the input protection: one bulk capacitor answers both.",
        f"Open: your decision (decision {D['input']})."),
        "icap.png", "Derated capacitance on the 12 V rail against the total asked.",
        "analysis/31_power/sim/input12v.json; ti-lmr51420-datasheet p.19; ti-tps7a49-datasheet p.5; docs/findings.md P4"))
    # 3 rail voltages against the loads' ranges
    items.append(item("railv", "Four rails leave the supply range of a load they feed", TAG_12V, GAP, R(
        "Four rails leave the recommended supply range of a load: 5 V (the mixer, at both ends), 3.3 V analog (the ADF4158), 1.8 V (the FPGA's auxiliary supply) and 3.0 V (the gain blocks).",
        "Parts run outside the supply range their datasheet specifies, where performance and life are not guaranteed. No absolute maximum is exceeded.",
        f"Worst case, typical in brackets: 5 V {mix[1]:.2f} to {mix[2]:.2f} V ({mix[0]:.2f}); 3.3 V analog {adf[1]:.2f} to {adf[2]:.2f} V ({adf[0]:.2f}); 1.8 V {vcca[1]:.2f} to {vcca[2]:.2f} V ({vcca[0]:.2f}); 3.0 V {gain[1]:.2f} to {gain[2]:.2f} V ({gain[0]:.2f}).",
        f"Mixer {cr['5V']['rec']['min']:g} to {cr['5V']['rec']['max']:g} V; ADF4158 {cr['3V3A']['rec']['max']:g} V maximum; FPGA {cr['1V8']['rec']['max']:g} V maximum; gain blocks {cr['3V0']['rec']['min']:g} V minimum.",
        f"3.3 V analog {1000 * (adf[0] - cr['3V3A']['rec']['max']):.0f} mV over typical, {1000 * (adf[2] - cr['3V3A']['rec']['max']):.0f} mV at the worst case; 5 V {1000 * (mix[2] - cr['5V']['rec']['max']):.0f} mV over, {1000 * (cr['5V']['rec']['min'] - mix[1]):.0f} mV under; 1.8 V {1000 * (vcca[2] - cr['1V8']['rec']['max']):.0f} mV over; 3.0 V {1000 * (cr['3V0']['rec']['min'] - gain[1]):.0f} mV under.",
        "Method 7: Rail voltage, slide @@m7@@.",
        "Move the set point with a divider resistor (U22, U24, U23: each a schematic change) or accept after a bench reading of the four rails; the 3.0 V rail is a fixed-output part.",
        "Read the four rails on the first board; change the dividers before the order if they confirm it.",
        f"Open: your decision (decision {D['setpts']})."),
        "railv.png", "Output range of each rail against the recommended range of its tightest load.",
        "analysis/31_power/sim/rail_voltage.json; adi-adl5802-datasheet p.3; adi-adf4158-datasheet p.4; amd-ds181-artix7-datasheet p.2; ti-trf37a73-datasheet p.4; docs/findings.md P14 to P17"))
    # 4 headroom of the 5 V and 3.3 V analog regulators
    items.append(item("head", "Three regulators lose headroom (a bound)", TAG_12V, GAP, R(
        f"With the sheet's maximum dropout at every load (a bound): U22 (5 V from the 5.6 V buck) {mv(h22['cases']['local_worst']['margin_v'])}, U24 (3.3 V analog) {mv(h24['cases']['local_worst']['margin_v'])}, U25 (3.3 V digital) -{F['u25_head']} mV; on the typical dropout curve {F['u22_head_curve']}, {F['u24_head_curve']} and +{F['u25_head_curve']} mV. Rows u22_headroom, u24_headroom, u25_headroom.",
        f"Out of headroom a regulator's output follows its input: U22 then gives {F['u22_dropout']} V and U24 {F['u24_dropout']} V, above what the mixer ({F['u22_floor']} V minimum) and the IF amplifier ({F['u24_floor']} V) need. Nothing fails.",
        f"Typical / worst over tolerance, supply and ambient / worst with local temperature: U22 {mv(h22['margin_typ_v'])} / {mv(h22['cases']['ambient']['margin_v'])} / {mv(h22['cases']['local_worst']['margin_v'])}; U24 {mv(h24['margin_typ_v'])} / {mv(h24['cases']['ambient']['margin_v'])} / {mv(h24['cases']['local_worst']['margin_v'])}.",
        f"Input at least output plus dropout: {F['vdo_max_ld']} mV maximum at the rated current (LD39200 page 6), a bound at a lighter load.",
        f"On the datasheet's typical curve ({h22['dropout_curve']['v'] * 1000:.0f} mV) at the worst case: U22 {mv(h22['cases']['local_worst']['margin_curve_v'])}, U24 {mv(h24['cases']['local_worst']['margin_curve_v'])}.",
        "Method 3: Regulators, slide @@m3@@.",
        "Raise the 5.6 V buck output; lower the 5 V set point; accept, since the output stays inside the loads' range.",
        "Accept for now; recompute when the PA current at the required power is known (row @@npacur@@).",
        f"Open: your decision (decision {D['head']}); the PA current settles the load."),
        "headroom.png", "Input headroom per regulator: typical, worst over tolerance and supply, worst with local temperature.",
        "st-ld39200-datasheet p.6-7, p.11; ti-lp5907-datasheet p.4-5; analysis/31_power/sim/regulators.json; docs/findings.md P10"))
    # 5 parts rated narrower than the ambient, table slide follows
    # 6 U21 capacitance
    items.append(item("caps", "Regulator stability: LD39200 not shown; U21 short", TAG_12V, GAP, R(
        f"LD39200 U22 to U25 with ceramics: not shown. U21 {F['u21_cmin']} uF against {F['u21_clo']} uF.",
        "A ringing regulator puts it on the mixer, PA, FPGA and digital rails; U21 feeds the tune op-amp U7.",
        f"The loop fitted to Figure 20 scores ST's own stable case (10 uF ceramic, page 1, Figure 27) at {F['ld_check20']} deg, so it cannot decide. LP5907 {F['lp_pm_u20']} deg and TPS7A4901 {F['tps_pm_lo']} deg rest on an assumed 45 deg at the sheets' least COUT.",
        f"Figure 20 (LD39200 p13); {F['u21_clo']} to 10 uF (TPS7A49 p5), a sheet limit.",
        f"LD39200: not checked yet. U21 {float(F['u21_clo']) - float(F['u21_cmin']):.2f} uF short.",
        "Method 3, slide @@m3@@; sim/sv_ldo_* (rows caps_5v .. caps_10v).",
        "ST's model or FAE; bench step; 20 to 50 mohm or a polymer part per output. U21: one more 10 uF.",
        "Ask ST; step each LD39200 on the first board; add one at U21.",
        f"Open: your decision (decision {D['u21']})."),
        "caps.png", "Output capacitance range per regulator after DC bias and tolerance, against the datasheet range.",
        "ti-tps7a49-datasheet p.5, p.14; ti-lp5907-datasheet p.6; st-ld39200-datasheet Figure 20; analysis/31_power/dcbias_cl21a106.csv; docs/findings.md P6, P11"))
    # 7 inductor ripple and loop
    items.append(item("ripple", f"Buck loops: {F['pm_typ_lo']} to {F['pm_typ_hi']} deg phase margin, {F['pm_rule']} recommended", TAG_12V, MIN_BELOW_REF, R(
        f"With 33 uH a behavioural loop gives U17 to U19 {F['pm_typ_lo']} to {F['pm_typ_hi']} deg typical (Ridley's model {F['pm_rid_lo']} to {F['pm_rid_hi']}): under {F['pm_rule']} deg.",
        "A low margin rings at a load step and on start-up; at the worst corner the 1.0 V and 5.6 V loops oscillate and the 3.8 V step rings longer than its 1 ms hold (no dip is given for them, the load-step rows say so).",
        f"Models disagree by {F['pm_unc_lo']} to {F['pm_unc_hi']} deg at 33 uH (the uncertainty), within 2 deg at the sheet's inductors.",
        f"Reference: {F['pm_rule']} deg design guidance, not a limit (no sheet figure); sheet's inductor {F['l_eq11_lo']} to {F['l_eq11_hi']} uH (Equation 11).",
        f"Worst {F['pm_worst_lo']} to {F['pm_worst_hi']} deg. Moves it: the inductor, the assumed slope ramp, the output capacitance.",
        "buck_loop.py (rows u17_loop .. caps_5v6); Method 2, slide @@m2@@.",
        f"Not applied: sheet's inductor {F['opt_inductor_rng']}; CFF with 33 uH {F['opt_cff_rng']}; both {F['opt_both_rng']}.",
        "A bench load step or Bode measurement; choose the inductor (and CFF) on it.",
        f"Open: your decision (decision {D['ind']})."),
        "ripple.png", "Ripple current range per rail for the fitted inductor and three smaller values (the ripple ratio behind the loop).",
        "sim/buck_loop.json; ti-lmr51420-datasheet p.18 (Equation 11), p.20 (Figure 9-6); coilank-aps-series-datasheet p.6; docs/findings.md P2, P18"))
    # 8 U17 on-time (marginal)
    items.append(item("ton", f"U17 on-time: {F['ton_worst']} ns worst, {F['ton_min']} ns minimum", TAG_12V, GAP, R(
        f"U17's switch on-time is {F['ton_typ']} ns typical and {F['ton_worst']} ns at the worst case against the datasheet's {F['ton_min']} ns, which is a typical value only (no minimum or maximum is given).",
        "Below the minimum on-time the converter lowers its switching frequency: more ripple on the FPGA core rail, a changed noise spectrum; the output stays regulated.",
        f"Fold-back starts above {F['fold_typ']} V input at the typical frequency, above {F['fold_fmax']} V at the 1.25 MHz limit and above {F['fold_worst']} V at the worst case, below the {F['v_min']} V minimum input.",
        f"{F['ton_min']} ns minimum on-time (LMR51420 datasheet page 5), a typical value.",
        f"{F['ton_margin_pct']} % above at the typical case, {int(F['ton_min']) - int(F['ton_worst'])} ns below at the worst case: a Gap at the worst case (the figure is typical only, so a real part may sit either side). The other two converters are well clear.",
        "Method 2: Bucks, slide @@m2@@.",
        f"The 500 kHz variant for U17 only (fold-back from {F['u17_fix_500_fold']} V); U17 fed from the 5.6 V rail (adds about {bucks['options']['1V0']['fed_from_5v6']['added_load_on_5v6_a']['max'] * 1000:.0f} mA there; its enable pin moves too).",
        "Accept; take the 5.6 V feed if the board is respun for another reason.",
        f"Open: your decision (decision {D['ton']})."),
        "ontime.png", "On-time of the 1.0 V buck against input voltage at the three frequencies of the datasheet.",
        "ti-lmr51420-datasheet p.5 (tON_MIN, fsw), p.12; analysis/31_power/sim/bucks.json; docs/findings.md P1"))
    # 9 PA current
    items.append(item("pacur", "The PA current at the required power is unknown", TAG_AMBIENT, NOTYET, R(
        f"The QPA9501 datasheet gives its supply current at {PA_DBM} only; the required TX power is {th['inputs']['tx_power_min_dbm']:g} dBm.",
        "The PA, U22, the 5.6 V buck, the board dissipation and the 12 V current are lower bounds until it is known.",
        f"The {PA_DBM} figure ({F['pa_floor_ma']} mA) is carried as a floor: 12 V current {F['i12_min']} A at {F['v_min']} V (worst), {F['i12_typ']} A typical.",
        "None: the number is missing, not outside a limit.",
        f"Each 100 mA more adds {F['pa_sens']} C to the PA junction.",
        "Method 1: Rail loads, slide @@m1@@.",
        "A bench measurement of the PA current on the first board; or data from Qorvo.",
        "Measure it; every lower bound above is then recomputed.",
        "Open: waiting for data (Risks and actions)."),
        None, None, "qorvo-qpa9501-datasheet p.2; analysis/31_power/sim/loads.json; docs/findings.md P12", val_w=10.0))
    keys_items = dict(items)

    # ---- the slides, in order
    slides = []     # (key, slide)
    pools, nums = [], []    # per slide: the facts read while it was built; the Survey numbers it prints
    F.take()                # what the item slides did not take is read by none of them

    def add(key, s, pool=None, survey_nums=()):
        slides.append((key, s))
        got = F.take() | (pool or set())
        if key in item_pools and s is keys_items.get(key):
            got |= item_pools[key]
        pools.append(got)
        nums.append(list(survey_nums))

    add("title", {"layout": "title", "title": "Power tree of the FMCW3 2-RX radar board", "subtitle": "Prepared by: David Hunt", "subtitle_pt": 22})
    add("purpose", {"layout": "summary", "title": "Purpose and scope of the power review", "val_w": 10.0, "size": 12.5, "rows": [
        ["This review", f"The power tree of the 2-RX board against the requirements of {F['v_nom']} V +/-5 % and {F['t_cold']} to {t_hot} C ambient (goal {AMB_GOAL_RANGE}): what every rail carries, whether each part stays inside its limits, and what the 12 V input survives."],
        ["Not covered", "Start-up and shut-down order, the ripple that reaches the loads, layout parasitics and any schematic change: separate analyses."],
        ["Evaluations", [f"{i}. {n}: {w}." for i, (n, w) in enumerate(EVALS, 1)]],
        ["Reading order", "How it was checked, the methods one by one, then the results and the decisions asked of you."]],
        "sources": "analysis/31_power (runbook); docs/design-review-decks.md"})
    for key, s, used in survey_slides():      # the Survey section follows the purpose (ana-01 audit; docs/design-review-decks.md)
        add(key, s, survey_nums=used)
    add("method", {"layout": "method", "title": "How it was checked", "steps": [
        {"head": "Read the board", "lines": ["Part values and nets from today's netlist", "Current per part, typical and maximum, with its datasheet page",
                                             "Limits from the requirements and the datasheets"]},
        {"head": "Model each part", "lines": ["Bucks and regulators from the datasheet equations", "The board's heating on one copper plate",
                                              "A hot plug as a simulated circuit"]},
        {"head": "Judge at the corners", "lines": [f"12 V from {F['v_min']} to {F['v_max']} V; {F['t_cold']} and {t_hot} C ambient",
                                                   "Tolerance, DC bias and the part's own temperature", "Typical, worst, and worst with local temperature"]}],
        "rule_head": ["Status", "Means", "What follows"], "rules": [
        [MEETS, "inside a limit at the worst case (not a reference)", "nothing"], [MARGINAL, "inside 10 % of a limit", "watch it, check on the bench"],
        [GAP, "outside a limit at the worst case", "a decision with options"], [NOTYET, "a number is missing, or the model cannot decide", "named in Risks and actions"],
        [MIN_BELOW_REF, "under design guidance that is not a limit", "what it puts at risk is named"]],
        "sources": "analysis/31_power/README.md; analysis/targets/limits.yaml; docs/design-review-decks.md"})
    marks = {"CON2": [N["input"]], "other": [N["rated"]], "U14": [N["still"], N["pacur"]],
             "U17": [N["still"], N["ripple"], N["ton"]], "U18": [N["still"], N["ripple"]], "U19": [N["still"], N["ripple"]],
             "U21": [N["still"], N["caps"]], "U20": [N["still"], N["railv"]], "U39": [N["still"]], "U23": [N["still"], N["railv"], N["caps"]],
             "U24": [N["still"], N["railv"], N["head"], N["caps"]], "U25": [N["still"], N["head"], N["caps"]],
             "U22": [N["still"], N["railv"], N["head"], N["caps"], N["pacur"]]}
    legend = [(N["still"], f"Still air at {t_hot} C"), (N["input"], "Hot plug: 12 V input protection"),
              (N["ripple"], "Buck loop phase margin"), (N["caps"], "Regulator stability (LD39200, U21)"),
              (N["railv"], "Rail ranges: a rail outside a load's range"), (N["head"], "Rail ranges: headroom (U22, U24, U25)"),
              (N["rated"], "Parts rated below the ambient"), (N["ton"], "U17 minimum on-time"), (N["pacur"], "PA current at the required power")]
    system.power_tree(C, marks, STATUS, legend, BUILD / "tree.png")
    add("system", {"layout": "figure", "title": "System picture: the power tree and its findings", "figure": "tree.png",
                   "bullets": [f"Drawn from the netlist: the 12 V jack feeds three bucks and the 10 V regulator; the 3.8 V buck feeds five regulators and the 5.6 V buck the 5 V regulator. Numbers are the rows of the bottom line (slide @@bottom@@); currents are typical and maximum, the PA at its {PA_DBM} floor; the PA U14, FPGA U30 and ADC U8 are loads, hot parts of row 1."],
                   "sources": "analysis/31_power/sim/consumers.json, regulators.json, loads.json; kicad/fmcw3.kicad_sch (netlist)"})
    # corners
    rt = bucks["lmr"]
    corner_rows = [
        ["12 V input", f"{F['v_min']} to {F['v_max']} V ({F['v_nom']} V +/-5 %)", TAG_12V, "every electrical check"],
        ["Ambient", f"{F['t_cold']} to {t_hot} C; goal {AMB_GOAL_RANGE}", TAG_AMBIENT, "thermal model, audit, divider drift"],
        ["Local temperature of a part", "ambient + board rise + neighbours + its own; typical and worst-case board; a divider is clamped at its rated maximum", "Method 4: Thermal model", "bucks, regulators, audit"],
        ["Switching frequency", f"{rt['fsw']['Y']['min'] / 1e6:.2f} to {rt['fsw']['Y']['max'] / 1e6:.2f} MHz (the 1.1 MHz variant)", "LMR51420 datasheet, page 5", "on-time, ripple, peak"],
        ["Reference and dividers", f"feedback {rt['vfb']['min']} to {rt['vfb']['max']} V; dividers +/-1 % with drift; regulator references +/-2 %", "datasheets", "every output voltage"],
        ["Inductor", f"{L_FIT} +/-20 %", "Coilank datasheet", "ripple, peak"],
        ["Capacitors", "tolerance, class and DC bias: the curve of the 10 uF part; a part with no curve loses up to twice that curve's loss at the same fraction of its rating, at most 80 %", "Samsung curve; the no-curve rule is an assumption (analysis 32's)", "capacitance checks, loops"],
        ["Placeholders", "adapter lead 0.5 to 2 uH, 0.03 to 0.4 ohm; 12 V trace 0 to 0.7 nH/mm; buck slope ramp KS 0.5 to 1.0", "assumed (the writeup's corner table)", "hot plug, 12 V ripple, loops"],
        ["Load current", f"typical and maximum of every consumer; the PA at its {PA_DBM} floor; the FPGA core at its junction", "datasheets, the firmware's power report", "rail loads, 12 V current"],
        ["Film coefficient, copper", f"open still air computed at the board's rise: h {F['h_typ']} typical, {F['h_worst']} worst W/m2K (emissivity 0.9 assumed; {F['h_sens_lo']} and {F['h_sens_hi']} as sensitivity runs); typical: all ground fills, worst: layers 2 and 5 only", "plate correlations plus radiation", "thermal model"],
        ["Worst case", "every parameter at its unfavourable end at once, for each check on its own", "the goal's audit rule", "three columns: typical; worst over tolerance, supply and ambient; worst with local temperature"]]
    add("corners", {"layout": "table", "title": "Corners: what varies and its range", "size": 12, "max_h": 5.3,
                    "head": ["Parameter varied", "Range", "Source", "Used in"], "rows": corner_rows, "widths": [2.5, 5.0, 2.5, 2.6],
                    "sources": "analysis/31_power/bucks.py, regulators.py, thermal.py (the corner rule); analysis/targets/limits.yaml"})
    charts_dir = BUILD
    system.chart_anchor(C, charts_dir / "anchor.png")
    d1, d5 = anch["duties"]["1"], anch["duties"]["0.5"]
    a_lim = anch["limits"]
    n_over7 = len(d1["7"]["over"])
    add("anchor", {"layout": "summary", "title": "Corners: the anchor, the upstream board in open air", "tag": "Method 4: Thermal model", "size": 12, "gap": 0.14,
                   "val_w": 5.4, "fig_h": 4.95, "figure": "anchor.png",
                   "caption": f"Typical powers, still air at a {anch['room']:.0f} C room; PA and FPGA junctions against their limits.",
                   "rows": [
                       ["What was compared", f"The upstream board ran on the bench in open air. The model is run for that condition: a {anch['room']:.0f} C room, typical powers and copper, still air."],
                       ["Predicted", f"With the PA on half the time the board averages {d5['still']['board']:.0f} C, the PA {d5['still']['pa']:.0f} C and the FPGA {d5['still']['fpga']:.0f} C; with the PA on all the time {d1['still']['board']:.0f}, {d1['still']['pa']:.0f} and {d1['still']['fpga']:.0f} C (limits {a_lim['U14']:.0f} and {a_lim['U30']:.0f} C)."],
                       ["Spread", f"The film coefficient is computed for open still air at the board's own rise (plate correlation plus radiation, the worse orientation): {d1['h_still_v']:.0f} W/m2K here. At the former fixed h = 10 the full-time case crosses {len(d1['10']['over'])} limits, at h = 7 {n_over7}."],
                       ["Believable?", f"Yes as a hot board that works: a PA near {d5['still']['pa']:.0f} to {d1['still']['pa']:.0f} C and an FPGA near {d5['still']['fpga']:.0f} to {d1['still']['fpga']:.0f} C, the board too hot to hold. Not as a validation: no temperature of that board was measured."],
                       ["What settles it", "A thermocouple or infrared reading of the PA and FPGA on the upstream board (Risks and actions)."]],
                   "sources": "analysis/31_power/sim/thermal.json (anchor); the PA duty is set by the host, not in the repository"})
    # Methods section
    msl, _ = methods.build(C, P)
    mpool = F.take()        # methods.build reads its facts for all its slides at once: each slide keeps those it prints
    for s in msl:
        add("methods_" + str(s.get("title")), s, pool=mpool)
    add("results", {"layout": "bullet", "title": "Results and decisions", "bullets": [
        "The bottom line by root cause, the decisions asked of you, the item slides, and the risks and actions."]})

    # ---- the bottom line (by root cause: dependents listed under the row, consequence beside it)
    def row(key, title, dependents, number, consequence, evid):
        return {"n": N[key], "title": title, "why": dependents, "boards": {"text": number}, "change": STATUS[N[key]],
                "bought": {"text": consequence, "small": evid}}

    rows = [
        row("still", f"Still air at {t_hot} C", f"Dependents: PA heat path, FPGA, regulators, converters, {F['typ_outside']} of {F['n_rated']} rated parts out of range. Row tj_u14",
            f"{F['n_over_typ']} of {F['n_parts']} over typical, {F['n_over_worst']} worst; still air {F['h_typ']} to {F['h_worst']} W/m2K", "PA and FPGA over their limits; a housing with airflow and a PA heat path is needed",
            "Slides @@still@@, @@pa@@, @@parts@@"),
        row("input", "Hot plug: the 12 V input has no protection", f"Dependent: input capacitance ({F['rail_worst_uf']} against {F['rail_rec_uf']} uF asked). Rows con2_hotplug, fb11_plugin, caps_12v",
            f"{F['hp_central']} V at C64 against {F['jack_v']} V jack", "A hot plug passes the jack and capacitor ratings; a reversed adapter destroys the converters",
            "Slides @@input@@, @@icap@@"),
        row("ripple", "Buck loop: phase margin under the 45 deg reference", "Dependents: load steps and start-up of 1V0, 3V8, 5V6. Rows u17_loop, u18_loop, u19_loop, caps_1v0, caps_3v8, caps_5v6, u17_feedback, u19_feedback",
            f"{F['pm_typ_lo']} to {F['pm_typ_hi']} deg typical against {F['pm_rule']} (model)", "Ringing at a load step; a bench step settles it", "Slide @@ripple@@"),
        row("caps", "Regulator stability: LD39200, U21", "Dependents: 5V, 1V8, 3V3A, 3V3D, 10V. Rows caps_5v, caps_1v8, caps_3v3a, caps_3v3d, caps_10v",
            f"U21 {F['u21_cmin']} of {F['u21_clo']} uF; LD39200 not shown", "U21 below its minimum; the LD39200 model cannot decide (ST's own case scores 0.7 deg)", "Slide @@caps@@"),
        row("railv", "Rail ranges: four rails outside a load's range", "Rows rail_5v, rail_1v8, rail_3v3a, rail_3v0 and the pins on them; rows within 10 %: rail_1v0, rail_5v6, rail_3v3d, pin_u8, pin_u11, pin_u16, pin_u45",
            f"3.3 V analog {adf[0]:.2f} V against {cr['3V3A']['rec']['max']:g} V maximum", "Four loads run outside their recommended supply range", "Slide @@railv@@"),
        row("head", "Rail ranges: regulator headroom (a bound)", "Rows u22_headroom, u24_headroom, u25_headroom; within 10 %: U20, U39, U21. The output follows the input inside the loads' range",
            f"U22 {mv(h22['cases']['local_worst']['margin_v'])}, U24 {mv(h24['cases']['local_worst']['margin_v'])}, U25 -{F['u25_head']} mV", "Out of regulation at the worst case; nothing fails", "Slide @@head@@"),
        row("rated", "Other: parts rated narrower than the ambient", "Row leds and the RF and mixer bias resistors: U45 (0 to 70 C), crystal Y1, R25 over its power rating",
            f"R25 at {float(next(r for r in audit if 'R25' in r['line_refs'].split(';'))['p_ratio_70c']):.1f} times its rating", "These parts are outside their rating even at the ambient alone", "Slide @@rated@@"),
        row("ton", "Other: 1.0 V buck near its minimum on-time", "Row u17_switch",
            f"{F['ton_worst']} ns worst, {F['ton_typ']} ns typical against {F['ton_min']} ns", "Switching frequency falls at high input: more ripple on the FPGA core rail", "Slide @@ton@@"),
        row("pacur", "Other: PA current; rows not evaluated", "PA, U22, the 5.6 V buck and the 12 V current are lower bounds. Not evaluated: u21_nr, supervisors_enable, j2_header",
            "not known", "Several results are lower bounds until it is measured", "Slide @@pacur@@"),
        row("rest", "Everything else checked", "Regulator loads, buck peak and saturation, 12 V current, bead and jack current, capacitor voltage",
            f"regulators {F['load_pct_max']} % of rating at most; 12 V {F['i12_min']} A against {F['i_goal']} A", "No action", "Slide @@rest@@")]
    common = {"layout": "outline", "heads": ["#", "Root cause and what depends on it", "Key number", "Status", "Consequence"],
              "col_x": [0.3, 0.85, 6.1, 8.6, 10.5], "col_w": [0.45, 5.2, 2.4, 1.85, 2.7], "row_h": 0.82,
              "sources": "analysis/31_power sim results; docs/findings.md"}
    add("bottom", dict(common, title=f"Bottom line: {n_gap} gaps, {n_ref} below reference, {n_not} unknown"
                       + (f", {n_marg} marginal" if n_marg else ""), rows=rows[:6]))
    add("bottom2", dict(common, title="Bottom line (2 of 2)", rows=rows[6:], start=7))
    # ---- the decision table
    dec = [
        [f"{D['cool']}. How is the board cooled at 70 C?",
         f"Airflow over the board: a fan or duct, no board change; regulators, converters and ADC then meet {h_lo} to {h_hi} W/m2K, the FPGA ({F['h_fpga']}) and PA ({F['h_pa']}) do not. A heat path from the PA and FPGA to the housing: layout and metalwork. Lower dissipation: schematic change. Lower ambient: the requirement.",
         "Airflow and a PA heat path", "Before the layout", "Slide @@still@@"],
        [f"{D['input']}. What protects the 12 V input?",
         f"Reverse protection (a P-channel MOSFET or Schottky: one part, {F['schottky_vf']} V of the 10 V regulator's headroom for a Schottky); a TVS (one part; holds the peak at its clamp); a bulk capacitor at the jack ({F['damper_peak']} V peak with it, area). None: the {F['jack_v']} V jack is passed.",
         "Reverse protection, TVS and bulk capacitor", "Before the layout", "Slide @@input@@"],
        [f"{D['setpts']}. Which output set points for the four rails outside a load's range?",
         "Change a divider resistor on U22, U24 or U23 (a schematic change each; the 3.0 V rail is a fixed part); or read the rails on the first board and accept (bench time, parts stay outside the range for some units).",
         "Read the rails first; change after", "Before the order", "Slide @@railv@@"],
        [f"{D['ind']}. Which inductor for L5 to L7?",
         f"The sheet's value on the same footprint (no layout cost; typical / worst margin in the model: {F['opt_ind']}); a feed-forward capacitor across the top divider resistor with 33 uH ({F['opt_cff']}; one part each, not in the sheet); both ({F['opt_both']}). Keep 33 uH: {F['pm_typ_lo']} to {F['pm_typ_hi']} deg typical in the model, the bench decides.",
         "Choose on a bench measurement", "Bring-up", "Slide @@ripple@@"],
        [f"{D['rated']}. Parts rated narrower than the ambient?",
         "U45 to the industrial grade of the same op-amp (a part number, same footprint); the crystal's -40 to 85 C option; R25 to a larger value or a 0603 part. Keep: they run outside their rating.",
         "Change all three", "Before the order", "Slide @@rated@@"],
        [f"{D['u21']}. Regulator stability: the LD39200 outputs and U21?",
         "LD39200: ST's model or an FAE answer (no cost); a bench load step; 20 to 50 mohm in series or a tantalum or polymer part per output (a schematic change); another regulator. U21: one more 10 uF 25 V ceramic, 2.9 uF minimum, inside the maximum; two exceed it.",
         "Ask ST; bench step; add one at U21", "Before the layout", "Slide @@caps@@"],
        [f"{D['ton']}. U17 minimum on-time?",
         f"The 500 kHz variant for U17 (a part number; fold-back from {F['u17_fix_500_fold']} V); U17 from the 5.6 V rail (a schematic change, the enable pin moves, +{bucks['options']['1V0']['fed_from_5v6']['added_load_on_5v6_a']['max'] * 1000:.0f} mA there). Accept: ripple rises at high input.",
         "Accept; feed from 5.6 V if respun", "Before the order", "Slide @@ton@@"],
        [f"{D['j2']}. What may the header J2 draw from 3.3 V digital?",
         "Keep the 100 mA the analysis assumes: no cost, the 3.3 V digital rail and its regulator are sized to it. Set a number: none, or a stated load that changes the regulator's load and dissipation.",
         "Set a number", "Before the order", "Slide @@loads@@"],
        [f"{D['head']}. How do U22 and U24 keep their input headroom?",
         "Raise the 5.6 V buck output with its divider: one resistor, a schematic change, and U22 dissipates more. Lower the 5 V set point (decision %d). A regulator with less dropout: another part. Accept: the output follows the input inside the loads' range and nothing fails, until the PA current at the required power is known." % D["setpts"],
         "Accept for now; recompute with the PA current", "Before the order", "Slide @@head@@"]]
    add("decisions", {"layout": "table", "title": "Decisions: options, cost and consequence", "size": 12, "max_h": 5.3,
                      "head": ["Decision", "Options, with the cost and consequence of each", "Recommendation", "Needed by", "Evidence"],
                      "rows": dec, "widths": [2.3, 5.6, 1.9, 1.5, 1.3],
                      "sources": "docs/findings.md; analysis/31_power sim results"})
    # ---- the item slides
    # the PA first after the cooling, then the rest in the order of the bottom line
    for key in ("still", "pa", "parts", "input", "icap", "railv", "head"):
        add(key, keys_items[key])
    # parts rated narrower than the ambient (the table slide, one status)
    r25 = next(r for r in audit if "R25" in r["line_refs"].split(";"))
    add("rated", {"layout": "table", "title": "Parts rated narrower than the ambient", "tag": TAG_AMBIENT, "size": 12, "max_h": 4.7,
                  "head": ["Part", "Problem", "Option"], "widths": [3.0, 5.3, 4.3],
                  "rows": [
                      ["U45, the IF amplifier", "Commercial grade: specified 0 to 70 C only, and its local temperature is above 70 C", "The industrial grade of the same op-amp, same footprint"],
                      ["Y1 crystal, J2 header, R306, R307", "Rated from the JLC page only, or in conflict with the datasheet (the crystal: -10 to 60 C standard option)", "Ask for the crystal's -40 to 85 C option; record the others"],
                      ["R25 and three more resistors", f"R25 dissipates {float(r25['p_ratio_70c']):.1f} times its rating at {AMB_HOT}", "R25 to a larger value or a 0603 part"]],
                  "note": f"Result: Gap. The part choices are yours (decision {D['rated']}). The beads and resistors whose rating or current is not known (FB4; R51 to R54 and R302) wait for data: Risks and actions.",
                  "sources": "analysis/31_power/temperature_audit.csv; docs/findings.md T2 to T6"})
    for key in ("caps", "ripple", "ton", "pacur"):
        add(key, keys_items[key])
    rest_rows = [
        ["Buck peak current, worst case", f"{', '.join(f'{u} {bs[r]['peak_max_a']:.2f} A' for u, r in BUCK_RAIL.items())} (typical {', '.join(f'{bucks['rails'][r]['peak']['peak_typ_a']:.2f}' for r in RAILS)} A)",
         f"saturation {F['isat']} A (typical value); current limit {F['ilim_min']} A minimum", f"{bs['1V0']['isat_a'] - peak_max:.1f} A to saturation, {float(F['ilim_min']) - peak_max:.1f} A to the limit; normal operation only"],
        ["Buck inductor DC load", f"{loads['dc_max_a']:.2f} A largest (3.8 V rail, maximum)", f"{loads['limits']['dc_a']:.2f} A", f"{loads['limits']['dc_a'] - loads['dc_max_a']:.2f} A"],
        ["Regulator load against rating", f"{F['load_pct_max']} % at most ({F['load_pct_ref']})", "100 % of each rating", f"{100 - float(F['load_pct_max']):.0f} % at least"],
        ["Regulator input maximum", f"{F['v_max']} V on the 12 V rail", f"{inp['hot_plug']['limits']['u21_op_v']:.0f} V (TPS7A49), {inp['hot_plug']['limits']['buck_op_v']:.0f} V (converters)", f"{inp['hot_plug']['limits']['u21_op_v'] - V_MAX:.0f} V at least"],
        ["Output ripple of the bucks", f"{max(bs[r]['dv_worst_mv'] for r in RAILS):.1f} mV worst case", "no limit applies", "the loads' view is the supply-noise analysis"],
        ["12 V input current", f"{i12_min_w:.2f} A at {F['v_min']} V worst case; {F['i12_typ']} A typical at {F['v_nom']} V", f"{F['i_goal']} A goal, {F['i_report']} A report limit", f"{I_GOAL_A - i12_min_w:.1f} A; a lower bound, the PA current is a floor"],
        ["FB11 bead and jack current", f"{i12_min_w:.2f} A at the worst case", f"{F['fb11_rating']} A (bead), 5 A (jack)", f"{float(F['fb11_rating']) - i12_min_w:.1f} A"],
        ["Capacitor voltage on the 12 V rail", f"{V_MAX:.1f} V applied (DC)", f"{F['cap_v']} V rated; twice the input is {2 * V_MAX:.1f} V", f"{float(F['cap_v']) - 2 * V_MAX:.1f} V"]]
    add("rest", {"layout": "table", "title": "The rest meets its limits", "tag": TAG_12V, "size": 12, "max_h": 4.8,
                 "head": ["Check", "Result", "Limit", "Margin"], "rows": rest_rows, "widths": [2.9, 3.7, 3.0, 3.0],
                 "note": "Result: Meets. Each is a worst-case figure with the condition named; the PA current at the required power is a floor, so the 12 V current may rise.",
                 "sources": "analysis/31_power/sim/{bucks,regulators,loads,input12v}.json; datasheets named in the Backup tables"})
    # ---- risks and actions: every Gap row of the bottom line has its row
    risks = [
        ["Cooling: housing, airflow and a PA heat path", N["still"], "You", "Decide the housing; before the layout"],
        ["12 V input protection and a bulk capacitor", N["input"], "You", "Choose reverse protection, TVS and damper; before the layout"],
        ["Rails outside a load's supply range", N["railv"], "You", "Read the four rails on the first board; change the dividers before the order"],
        ["Headroom of U22, U24 and U25", N["head"], "Analysis", "Recompute with the PA current; a bench reading at full load; then your choice"],
        ["U45 grade, the crystal option, R25; the FB4 rating and the current in R51 to R54", N["rated"], "You", "Order the parts; fetch the FB4 datasheet; measure the currents; before the order"],
        ["LD39200 stability with ceramics; output capacitance at U21", N["caps"], "You", "Fetch ST's model or ask ST; a load step on the first board; one more 10 uF at U21; before the layout"],
        ["Buck loop phase margin and inductor value", N["ripple"], "You", "A bench load step or Bode measurement of the first board; choose the inductor or CFF option"],
        ["1.0 V buck on-time", N["ton"], "You", "Accept, or the 5.6 V feed; before the order"],
        ["PA supply current at the required power", N["pacur"], "You", "Qorvo data or a bench measurement; before the order"],
        ["PA turning on: load step; a buck output on a fault; input capacitor ripple current", "", "Analysis", "The 5 V6 and 5 V response simulation of the RF-power analysis; a datasheet check and a bench reading; before the layout"],
        ["The adapter's lead; the PA and FPGA temperature of the upstream board", "", "You", "Measure the lead of the real adapter; a thermocouple or infrared reading; at bring-up"],
        ["What the header J2 may draw from 3.3 V digital", "", "You", "Set a number; before the order"]]
    add("risks", {"layout": "table", "title": "Risks and actions: open items and who owns them", "size": 12, "max_h": 5.2,
                  "head": ["Item", "Row", "Owner", "What closes it, and when"], "widths": [4.6, 0.7, 1.3, 6.0],
                  "fill": {2: {"you": "orange", "analysis": "neutral"}}, "rows": [[str(c) for c in r] for r in risks],
                  "sources": "docs/findings.md; analysis/31_power/README.md"})
    add("backup", {"layout": "bullet", "title": "Backup", "bullets": ["Full tables and options."]})
    add("flags_cause", {"layout": "table", "title": f"Flagged rows by root cause ({F['n_causes']} causes)", "size": 10, "max_h": 5.3,
                        "table": "flags_by_cause.csv", "widths": [1.6, 3.4, 4.2, 1.6, 1.8],
                        "note": "Each flagged row has a deep dive or a finding that names what settles it; the bottom line reads in this order.",
                        "sources": "analysis/31_power/coverage.yaml; figures.py CAUSES; sim/buck_loop.json; docs/findings.md"})
    add("loads", {"layout": "table", "title": f"Load on every rail, with the {PA_DBM} PA floor", "size": 11, "max_h": 5.0,
                  "table": "rails.csv", "widths": [1.3, 1.5, 1.7, 1.9, 2.6, 1.6, 2.0],
                  "note": f"The PA current at the required TX power is not known: its row is the {PA_DBM} figure of the datasheet (a lower bound). "
                          f"{F['n_load_rows']} load rows, each with a datasheet page ({F['n_load_how']}).",
                  "sources": "analysis/31_power/sim/loads.json, currents.json; qorvo-qpa9501-datasheet p.2"})
    add("bucks", {"layout": "table", "title": "Buck checks per rail at the worst case", "size": 11, "max_h": 4.2, "table": "bucks.csv",
                  "widths": [1.3, 0.9, 1.6, 1.8, 1.5, 1.1, 1.4, 1.5, 1.5],
                  "note": "On-time and fold-back: the worst case is the lowest frequency tolerance corner against the typical tON_MIN of 70 ns. "
                          "Capacitance counts only the capacitors with a DC-bias curve. Peak current is the worst case (input 11.4 V, load maximum).",
                  "sources": "analysis/31_power/sim/bucks.json; ti-lmr51420-datasheet p.5, p.18"})
    add("regs", {"layout": "table", "title": "Regulator checks at the worst case", "size": 11, "max_h": 4.6, "table": "regs.csv",
                 "widths": [1.5, 0.9, 1.9, 1.5, 1.7, 1.4, 2.2, 1.5],
                 "note": "Headroom with the datasheet's maximum dropout at its rated current, taken at every load (a bound at a lighter load).",
                 "sources": "analysis/31_power/sim/regulators.json; st-ld39200-datasheet; ti-lp5907-datasheet; ti-tps7a49-datasheet"})
    add("therm", {"layout": "table", "title": f"Thermal results at {t_hot} C, every hot part", "size": 10.5, "max_h": 5.2, "table": "thermal.csv",
                  "widths": [3.3, 1.7, 2.2, 1.1, 2.6, 1.7],
                  "note": f"A junction above {th['inputs']['model_tj_max_c']:.0f} C is beyond the model and printed as above it; the film coefficient that meets the limit is the number to use. Still air is {F['h_main']} W/m2K.",
                  "sources": "analysis/31_power/sim/thermal.json"})
    add("audit", {"layout": "table", "title": "Temperature audit by class of part", "size": 11, "max_h": 5.0, "table": "audit_classes.csv",
                  "widths": [1.7, 1.0, 1.0, 1.9, 1.8, 1.8, 2.1, 1.3], "sources": "analysis/31_power/temperature_audit.csv"})
    add("optb", {"layout": "table", "title": "Options for the buck converters, rail by rail", "size": 10.5, "max_h": 5.3, "table": "options_bucks.csv",
                 "widths": [2.6, 0.9, 1.6, 1.8, 1.2, 1.8, 2.7], "sources": "analysis/31_power/sim/bucks.json (options)"})
    add("repro", {"layout": "steps", "title": "How to reproduce", "steps": [
        {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/31_power",
         "why": "Reads the stored model results, draws the charts, writes reports/31_power.pdf, .pptx and _ppt.pdf. About a minute."},
        {"n": 2, "head": "Rerun the models, to their fixed point", "cmd": "./run python3 analysis/31_power/run.py",
         "why": "All evaluations in order until no file changes; add --set NAME=VALUE for a what-if. The runbook is analysis/31_power/README.md."},
        {"n": 3, "head": "Run the tests", "cmd": "./run uv run pytest tests/test_power.py tests/test_temperature_audit.py -q",
         "why": "Each headline number against a hand calculation written in the test."}],
        "sources": "analysis/31_power/README.md; MANUAL.md; tests/test_power.py; tests/test_temperature_audit.py"})

    # ---- slide numbers: the placeholders of the text become the positions in the file
    table = {key: i for i, (key, _) in enumerate(slides, 1)}
    table.update({"bottom": table["bottom"]})
    # "How obtained" points into the Methods section: the slides between its divider and the results divider
    names = [str(s.get("title")) for _, s in slides]
    m_a, m_b = names.index("Methods"), names.index("Results and decisions")
    for i, (_, s) in enumerate(slides, 1):
        m = re.match(r"Method (\d+):", str(s.get("tag", "")))
        if m and m_a < i - 1 < m_b:
            table.setdefault(f"m{m.group(1)}", i)
    for k in ORDER:
        table.setdefault("n" + k[0], N[k[0]])
    table.setdefault("m7", table.get("m7", 0))
    out = [_subst(s, table) for _, s in slides]
    return out, pools, nums


def survey_slides():
    """The Survey section (coverage.yaml) as the deckkit decks draw it: tools/deckkit.Builder.survey_section, run on a small
    stand-in for the Builder because this deck is written here, not from a review.yaml (ana-01 audit, survey stage 1). The
    row texts are the file's own words (no fact check of the numbers in them: they are values and pages of the netlist and
    the sheets, as in the rest of this deck)."""
    import coverage as cov  # noqa: PLC0415
    import deckkit  # noqa: PLC0415

    class Stand:
        evals = []

        def __init__(self):
            self.adir, self.slides, self.where = HERE, [], ""
            self.survey = cov.evaluate(HERE, facts={k: str(v) for k, v in F.items()})
            self.table_slides = types.MethodType(deckkit.Builder.table_slides, self)

        def add(self, key, s):
            self.slides.append((key, s))

        def t(self, text, where=""):
            return "" if text is None else str(text)

        def _num_text(self, n):
            return "" if n is None else n.text

    st = Stand()
    deckkit.Builder.survey_section(st)
    # deckkit lists every flagged row's finding or model on the Sources line; with 40-odd flagged rows that line overflows
    # its box, so the flag slides name the file that holds them instead
    for key, s in st.slides:
        if key.startswith("survey_flags"):
            s["sources"] = ("analysis/31_power/coverage.yaml (each row's finding or deep dive); tools/coverage.py; "
                            "analysis/30_requirements/findings_register.yaml")
    # the numbers of each page of the survey table (the exact index): deckkit puts the rows in survey order, SURVEY_PER a page
    out = []
    for key, s in st.slides:
        m = re.fullmatch(r"survey_table(?:_(\d+))?", key)
        nums = []
        if m:
            page = int(m.group(1) or 1) - 1
            for r in st.survey.rows[page * deckkit.SURVEY_PER:(page + 1) * deckkit.SURVEY_PER]:
                nums += [n for n in (r.typ, r.worst, r.limit, r.lo, r.hi, r.uncertainty) if n is not None]
        out.append((key, s, nums))
    return out


# The root cause of each flagged survey row (ana-01 audit): the bottom line and the deep dives read by cause. A flagged row not
# in this table stops the build (a new flag must be given its cause).
CAUSES = [
    ("Still air", "the film coefficient of open still air at 70 C (thermal.py, P9, T1)",
     ["tj_u14", "tj_u17", "tj_u18", "tj_u19", "tj_u20", "tj_u21", "tj_u22", "tj_u23", "tj_u24", "tj_u25", "tj_u30", "tj_u39", "tj_u8"]),
    ("Hot plug", "the unprotected 12 V input and the assumed adapter lead (sv_hotplug_fb11; P4, P22, P31)",
     ["con2_hotplug", "fb11_plugin", "caps_12v"]),
    ("Buck loop", "33 uH against the sheet's range and the fitted loop (deep dive buck_loop.py; P18, P10, P19)",
     ["u17_loop", "u18_loop", "u19_loop", "caps_1v0", "u17_feedback", "u19_feedback"]),
    ("Regulator stability", "the LD39200 with ceramics not shown (the fitted loop cannot decide); the LP5907 and TPS7A4901 output-capacitance windows (P36, P6, P11, P33)",
     ["caps_5v", "caps_1v8", "caps_3v3a", "caps_3v3d", "u22_adj", "u23_adj", "u24_adj", "caps_3v0", "caps_adc_3v0", "caps_10v", "u21_nr"]),
    ("Rail ranges", "set points and tolerances against the loads' ranges (rail_voltage.py; P14 to P17) and the dropout bound (P10)",
     ["rail_1v0", "rail_5v6", "rail_5v", "rail_1v8", "rail_3v3a", "rail_3v3d", "rail_3v0", "pin_u30", "pin_u29", "pin_u1", "pin_u8",
      "pin_u9", "pin_u13", "pin_u11", "pin_u16", "pin_u45", "u22_headroom", "u24_headroom", "u25_headroom", "u20_headroom",
      "u39_headroom", "u21_headroom"]),
    ("Other", "ratings, the on-time and the rows not evaluated (T5, T6, P1, P26, P13)",
     ["leds", "u17_switch", "supervisors_enable", "rf_bias_feeds", "mixer_bias_resistors", "j2_header"]),
]


def survey_facts():
    """The survey's facts and build/coverage*.csv for the writeup, the corner table (build/survey_corners.csv) and the flagged
    rows by root cause (build/flags_by_cause.csv)."""
    import coverage as cov  # noqa: PLC0415
    F.update(cov.for_writeup(HERE, {k: str(v) for k, v in F.items()}))
    sv = J("survey.json")
    write("survey_corners.csv", ["Factor", "Range (typical and worst)", "Source", "Used in"],
          [[c["parameter"], c["range"], c["source"], c["used_in"]] for c in sv["corners"]])
    F["survey_corners"] = len(sv["corners"])
    s = cov.evaluate(HERE, facts={k: str(v) for k, v in F.items()})
    flagged = {r.id: r for r in s.flagged}
    named = [rid for _, _, ids in CAUSES for rid in ids]
    missing, extra = sorted(set(flagged) - set(named)), sorted(set(named) - set(flagged))
    assert not missing and not extra, f"flags_by_cause: flagged rows without a cause {missing}; named but not flagged {extra}"
    rows = []
    for cause, why, ids in CAUSES:
        owners = sorted({str(flagged[i].spec.get("finding") or "") for i in ids} - {""}, key=lambda x: (x[0], int(x[1:])))
        dives = sorted({str(flagged[i].spec.get("deep_dive") or "") for i in ids} - {""})
        rows.append([cause, why, ", ".join(ids), ", ".join(owners), ", ".join(dives) or "the finding names what settles it"])
    write("flags_by_cause.csv", ["Cause", "Why", "Flagged rows", "Findings", "Deep dive"], rows)
    F["n_causes"] = len(CAUSES)


def main():
    BUILD.mkdir(exist_ok=True)
    survey_facts()
    C = types.SimpleNamespace(**globals())
    charts.chart_pa(C, BUILD / "pa.png"), charts.chart_ontime(C, BUILD / "ontime.png"), charts.chart_ripple(C, BUILD / "ripple.png")
    charts.chart_headroom(C, BUILD / "headroom.png"), charts.chart_caps(C, BUILD / "caps.png"), charts.chart_hotplug(C, BUILD / "hotplug.png")
    charts.chart_audit_counts(C, BUILD / "audit_counts.png"), charts.chart_icap(C, BUILD / "icap.png")
    system.chart_h_needed(C, BUILD / "h_needed.png"), system.chart_rail_voltage(C, BUILD / "railv.png")
    chart_sheet()
    tables()
    system.rail_table(C)
    slides, pools, nums = deck()
    header = "# Written by figures.py from the model results; edit figures.py, not this file.\n"
    (HERE / "deck.yaml").write_text(header + yaml.safe_dump(
        {"template": "reports/templates/CPSL@Duke_Template.pptx", "targets": False, "standard": "design-review", "slides": slides},
        sort_keys=False, width=200))
    (BUILD / "facts.json").write_text(json.dumps({k: str(v) for k, v in F.items()}, indent=1))
    # build/sources.csv in deckkit's format: every fact printed on a slide to its data key, model line and inputs
    src = deck_index.write_index(HERE, slides, pools, nums, F)
    print(f"31_power: {len(slides)} slides, {len(F)} facts; {src.relative_to(HERE)} (trace one with tools/where.py)")


if __name__ == "__main__":
    main()


# --------------------------------------------------------------------------------------------- the deck
if __name__ == "__main__":
    main()
