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
import limits as lm  # noqa: E402
import methods  # noqa: E402  (the Methods section of the deck, ana-10)
import render_findings as rf  # noqa: E402
import where  # noqa: E402  (tools/where.py: build/sources.csv, ana-12 step 7)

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
loads, bucks, regs, th, inp, cur = (J(n) for n in ("loads.json", "bucks.json", "regulators.json", "thermal.json",
                                                    "input12v.json", "currents.json"))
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
                   f"the PA passes its 170 C limit above {F['pa_ta_max']} C ambient")
F["bp27_value"] = (f"{F['v_min']} to {F['v_max']} V; at least {F['i12_min']} A at {F['v_min']} V worst case, "
                   f"{F['i12_typ']} A typical at 12 V")


# --------------------------------------------------------------------------------------------- charts
def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=9)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(BUILD / name, dpi=170)
    plt.close(fig)


def chart_tj():
    order = sorted(PARTS, key=lambda p: TJ_WORST[p] - LIM[p])
    fig, ax = plt.subplots(figsize=(5.8, 4.9))
    for i, p in enumerate(order):
        ax.barh(i, TJ_WORST[p] - T_HOT, left=T_HOT, color="#e5b7b0", height=0.62)
        ax.barh(i, TJ_TYP[p] - T_HOT, left=T_HOT, color=RED, height=0.62)
        ax.plot([LIM[p]] * 2, [i - 0.4, i + 0.4], color="black", lw=2.2)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([f"{p} {pname(p).split(' (')[0][:18]}" for p in order], fontsize=8)
    ax.axvline(T_HOT, color=GREY, lw=1, ls=":")
    ax.set_xlabel(f"junction temperature at {F['t_hot']} C ambient, still air (C)", fontsize=9)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=RED), plt.Rectangle((0, 0), 1, 1, color="#e5b7b0"),
                       plt.Line2D([0], [0], color="black", lw=2.2)],
              labels=["typical", "worst case", "limit"], fontsize=8, loc="lower right", frameon=False)
    style(ax)
    save(fig, "tj.png")


def chart_pa():
    floor, lim_ma = pa["floor_ma"], pa["limit_ma"]
    slope = pa["sensitivity_c_per_100ma"] / 100
    tj_floor = pa["tj_at_floor_c"]
    xs = [0, floor * 1.05]
    ys = [tj_floor - slope * (floor - x) for x in xs]
    fig, ax = plt.subplots(figsize=(5.8, 4.6))
    ax.plot(xs, ys, color=RED, lw=2)
    ax.axhline(LIM["U14"], color="black", lw=1.6)
    ax.text(floor * 0.02, LIM["U14"] + 6, f"limit {F['pa_lim']} C", fontsize=9)
    ax.plot([lim_ma], [LIM["U14"]], "o", color=NAVY)
    ax.annotate(f"limit reached at {F['pa_limit_ma']} mA", (lim_ma, LIM["U14"]), (lim_ma + 40, LIM["U14"] - 55), fontsize=9,
                arrowprops=dict(arrowstyle="->", color=NAVY))
    ax.plot([floor], [tj_floor], "o", color=RED)
    ax.annotate(f"{F['pa_floor_ma']} mA ({PA_DBM}, the floor)\n{F['pa_tj_worst']} C", (floor, tj_floor), (floor - 330, tj_floor - 5), fontsize=9)
    ax.set_xlabel("PA supply current, worst case board (mA)", fontsize=9)
    ax.set_ylabel(f"PA junction at {F['t_hot']} C ambient (C)", fontsize=9)
    ax.set_xlim(0, floor * 1.05)
    style(ax)
    save(fig, "pa.png")


def chart_ontime():
    vo = bucks["rails"]["1V0"]["vout_v"]["typ"]
    fs = bucks["rails"]["1V0"]["fsw_hz"]
    xs = [10 + 0.05 * i for i in range(81)]
    fig, ax = plt.subplots(figsize=(5.8, 4.4))
    for key, col in (("min", TEAL), ("typ", NAVY), ("max", RED)):
        ax.plot(xs, [1e9 * vo / (v * fs[key]) for v in xs], color=col, lw=1.8, label=f"{fs[key] / 1e6:g} MHz")
    ax.axhline(bucks["lmr"]["ton_min_s"] * 1e9, color="black", lw=1.6)
    ax.text(10.1, bucks["lmr"]["ton_min_s"] * 1e9 + 1.2, f"minimum on-time {F['ton_min']} ns (typical value only)", fontsize=9)
    ax.axvspan(V_MIN, V_MAX, color="#d0d5dd", alpha=0.6)
    ax.text(V_MIN + 0.05, 112, "12 V +/-5 %", fontsize=9)
    ax.plot([V_MAX], [u17["t_on_worst_ns"]], "o", color=RED)
    ax.annotate(f"worst case {F['ton_worst']} ns", (V_MAX, u17["t_on_worst_ns"]), (12.9, 55), fontsize=9,
                arrowprops=dict(arrowstyle="->", color=RED))
    ax.set_ylim(50, 125)
    ax.set_xlabel("input voltage (V)", fontsize=9)
    ax.set_ylabel("U17 switch on-time (ns)", fontsize=9)
    ax.legend(title="switching frequency", fontsize=8, title_fontsize=8, frameon=False, loc="upper right")
    style(ax)
    save(fig, "ontime.png")


def chart_ripple():
    opts = bucks["options"]
    series = [(f"{L_FIT} fitted", {r: bucks["rails"][r]["ripple"] for r in RAILS}, NAVY)]
    for L, col in (("10 uH", TEAL), ("6.8 uH", AMBER), ("4.7 uH", GREEN)):
        series.append((L, {r: opts[r]["inductor"][L]["ripple"] for r in RAILS}, col))
    fig, ax = plt.subplots(figsize=(5.8, 4.5))
    lo, hi = bucks["lmr"]["k_range"]
    ax.axvspan(100 * lo, 100 * hi, color="#d8eed8")
    ax.text(100 * lo + 1, 11.4, "asked: 20 to 60 %", fontsize=9, color=GREEN)
    y = 0
    ticks, labels = [], []
    for r in RAILS:
        for name, d, col in series:
            ax.plot([100 * d[r]["k_min"], 100 * d[r]["k_max"]], [y, y], color=col, lw=6, solid_capstyle="butt",
                    label=name if r == RAILS[0] else None)
            y += 1
        ticks.append(y - 2.5)
        labels.append(f"{r}  ({[k for k, v in BUCK_RAIL.items() if v == r][0]})")
        y += 1
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, 65)
    ax.set_xlabel("inductor ripple current, % of the 2 A rating (minimum to maximum)", fontsize=9)
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    style(ax)
    save(fig, "ripple.png")


def chart_headroom():
    fig, ax = plt.subplots(figsize=(5.8, 4.3))
    names = REG_ORDER
    worst = [rs[r]["headroom_worst_mv"] for r in names]
    typ = [1000 * regs["regulators"][r]["headroom"]["margin_typ_v"] for r in names]
    ax.bar(range(len(names)), worst, color=[RED if w < 0 else (AMBER if w < 100 else GREEN) for w in worst], width=0.55,
           label="worst case")
    ax.plot(range(len(names)), typ, "o", color="black", label="typical")
    ax.axhline(0, color="black", lw=1)
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels([f"{r}\n{regs['regulators'][r]['out_net'].strip('/').split('/')[-1]}" for r in names], fontsize=9)
    ax.set_ylabel("input voltage above output plus dropout (mV)", fontsize=9)
    ax.legend(fontsize=8, frameon=False)
    for i, w in enumerate(worst):
        ax.text(i, w + (25 if w >= 0 else -75), f"{w:.0f}", ha="center", fontsize=8)
    style(ax)
    save(fig, "headroom.png")


def chart_caps():
    fig, ax = plt.subplots(figsize=(5.8, 4.3))
    names = REG_ORDER
    for i, r in enumerate(names):
        s = rs[r]
        lo, hi = s["c_range_uF"]
        ax.add_patch(plt.Rectangle((lo, i - 0.38), hi - lo, 0.76, color="#d8eed8"))
        cmin = max(s["c_min_shown_uF"], 0.3)
        ok = s["c_min_shown_uF"] >= lo and s["c_max_uF"] <= hi * (1 if r not in ("U23", "U25") else 99)
        col = RED if (s["c_min_shown_uF"] < lo or s["c_max_uF"] > hi) and r not in ("U23", "U25") else NAVY
        ax.plot([cmin, s["c_max_uF"]], [i, i], color=col, lw=5, solid_capstyle="butt")
        ax.plot([s["c_typ_uF"]], [i], "o", color="white", mec="black", ms=6)
        if s["c_min_shown_uF"] <= 0:
            ax.text(0.31, i + 0.3, "minimum not shown", fontsize=7)
    ax.set_xscale("log")
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels(names, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0.3, 120)
    ax.set_xlabel("output capacitance after DC bias, tolerance and class (uF)", fontsize=9)
    ax.text(0.31, len(names) - 0.2, "green: the sheet's stable range; circle: typical", fontsize=8)
    style(ax)
    save(fig, "caps.png")


def chart_hotplug():
    lim = inp["hot_plug"]["limits"]
    fig, ax = plt.subplots(figsize=(5.8, 4.3))
    for v, lab, col in ((lim["jack_v"], "jack 24 V", AMBER), (lim["cap_v"], "capacitors 25 V", AMBER),
                        (lim["u21_v"], "TPS7A49 36 V", RED), (lim["buck_v"], "LMR51420 38 V", RED)):
        ax.axvline(v, color=col, lw=1.5, ls="--")
    ax.text(lim["jack_v"] - 0.4, 3.45, "24, 25 V\nparts' rating", fontsize=8, ha="right")
    ax.text(lim["u21_v"] + 0.3, 3.45, "36, 38 V\nIC maximum", fontsize=8)
    lo, hi = hp["estimate_range_v"]
    ax.plot([lo, hi], [2, 2], color=NAVY, lw=6, solid_capstyle="butt")
    ax.plot([hp["estimate_central_v"]], [2], "o", color="white", mec="black", ms=7)
    ax.plot([hp["bound_v"]], [1, ], "D", color=RED)
    dmp = inp["options"]["electrolytic_damper"]
    ax.plot([dmp["peak_with_damper_central_v"]], [0], "o", color=GREEN)
    ax.set_yticks([0, 1, 2])
    ax.set_yticklabels(["with an\nelectrolytic damper", "no cable resistance\n(upper bound)", "estimate over\nassumed cables"], fontsize=8)
    ax.set_ylim(-0.6, 3.9)
    ax.set_xlim(0, 52)
    ax.set_xlabel("peak voltage on the 12 V input after a hot plug (V)", fontsize=9)
    style(ax)
    save(fig, "hotplug.png")


HOTPLUG_REFS = ["CON2", "FB11", "C64", "C60", "C61", "C62", "C70", "C71", "C89"]


def chart_sheet():
    """The power sheet of the KiCad schematic with the parts of the hot-plug circuit boxed (the circuit of
    sim/hotplug_input.asc: each capacitor is the refdes boxed, the adapter lead and contact sit behind CON2). The crop is made
    from the headless PDF export (kicad-cli sch export pdf), as in analysis/17_rf_chain."""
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
        rows.append([f"{u} {r}: ripple ratio", f"{100 * k0:.0f} to {100 * k1:.0f} % of 2 A", f"{pct(s['k_typ'])} %",
                     f"{pct(s['k_min'])} to {pct(s['k_max'])} %", GAP if not rr["ripple"]["all_in_range"] else MEETS, "LMR51420 p.18"])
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
        edge = r in ("U23", "U25")
        res = (NOTYET if s["c_min_shown_uF"] <= 0 else GAP if (s["c_min_shown_uF"] < lo or (s["c_max_uF"] > hi and not edge))
               else MARGINAL if (s["c_min_shown_uF"] < lo * 1.1 or s["c_max_uF"] > hi * 0.9) and not edge else MEETS)
        rows.append([f"{r}: output capacitance", f"{lo:g} to {hi:g} uF", f"{s['c_typ_uF']:.2f} uF",
                     f"{s['c_min_shown_uF']:.2f} to {s['c_max_uF']:.1f} uF", res, "regulator sheet"])
    for p in sorted(PARTS):
        rows.append([f"{p}: junction at {F['t_hot']} C", f"<= {LIM[p]:.0f} C", f"{TJ_TYP[p]:.0f} C", f"{TJ_WORST[p]:.0f} C",
                     judge(LIM[p] - TJ_WORST[p], LIM[p]), "per part, thermal table"])
    rows.append(["12 V: input current", f"<= {F['i_goal']} A goal", f"{F['i12_typ']} A", f"{F['i12_min']} A (lower bound)",
                 judge(I_GOAL_A - i12_min_w, I_GOAL_A), "requirements"])
    rows.append(["12 V: input capacitance on the rail", f">= {F['rail_rec_uf']} uF", f"{F['rail_typ_uf']} uF", f"{F['rail_worst_uf']} uF",
                 judge(rail_worst_uf - rail_rec_uf, rail_rec_uf), "LMR51420 p.19; TPS7A49 p.5"])
    rows.append(["12 V: hot plug peak", f"<= {F['jack_v']} V jack, {F['cap_v']} V capacitors", "n/a", f"{F['hp_central']} V estimate ({F['hp_lo']} to {F['hp_hi']})",
                 GAP, "CUI PJ-102AH p.1; capacitor sheet"])
    rows.append(["12 V: reversed adapter", f"-0.3 V absolute minimum", "n/a", f"-{V_MAX} V",
                 GAP, "LMR51420 p.4; TPS7A49 p.5"])
    write("checks.csv", ["Check", "Limit", "Typical", "Worst case", "Result", "Source"], rows)
    F["n_checks"] = len(rows)
    F["n_checks_gap"] = sum(r[4] == GAP for r in rows)
    F["n_checks_marginal"] = sum(r[4] == MARGINAL for r in rows)
    F["n_checks_meets"] = sum(r[4] == MEETS for r in rows)
    F["n_checks_info"] = sum(r[4] in (INFO, NOTYET) for r in rows)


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
    ids = ["P1", "P2", "P4", "P6", "P9", "P10", "P11", "P12", "P13", "P18", "P19", "P20", "P21", "P22", "T1", "T2", "T3", "T4", "T5", "T6"]
    write("findings.csv", ["ID", "Status", "Sev", "What"], [[i, register[i]["status"], register[i]["severity"], register[i]["what"]]
                                                           for i in ids if i in register])


# --------------------------------------------------------------------------------------------- the deck
def chip_rows(items, nslide):
    """Outline rows of the bottom line: (key, number, title, why, key number, status)."""
    out = []
    for n, (key, title, why, num, status) in enumerate(items, 1):
        out.append({"n": n, "title": title, "why": why, "boards": {"text": num}, "change": status,
                    "bought": {"text": f"Slide {nslide[key]}"}})
    return out


def deck():
    t_hot = F["t_hot"]
    opening = []
    opening.append({"layout": "title", "title": "Power tree of the FMCW3 2-RX radar board", "subtitle": "Prepared by: David Hunt", "subtitle_pt": 22})
    opening.append({"layout": "summary", "title": "Purpose and decisions needed", "val_w": 10.0, "size": 13.5, "rows": [
        ["This review", "The power tree of the 2-RX board: the load on every rail, the three buck converters, the seven linear regulators, "
                        f"the board's own heating at {t_hot} C, every fitted part against its rated temperature, and what the 12 V input survives."],
        ["Not covered", "Start-up and shut-down order, and the ripple that reaches the loads: separate analyses."],
        ["Decision 1", f"Cooling. In still air every part is above its junction limit at {t_hot} C. Choose airflow, a heat path for the "
                       "power amplifier, a lower dissipation, or a lower maximum ambient. Recommendation: airflow plus a heat path for the PA."],
        ["Decision 2", f"12 V input protection. None today; a hot plug may pass the converters' {F['buck_v']} V limit and a reversed adapter "
                       "destroys them. Recommendation: reverse protection, a TVS and a bulk capacitor at the jack."],
        ["Decision 3", "The 1.0 V buck folds back at its minimum on-time. Recommendation: the 500 kHz variant for that converter, or feed it from 5.6 V."],
        ["Decision 4", "Regulator margins: the 5 V regulator has no headroom at the worst case and U21 lacks capacitance. "
                       "Recommendation: settle after the PA current at the required power is measured. Also state what the 16-pin header may "
                       "draw from 3.3 V digital: 100 mA is assumed here (P13)."],
        ["Recommendation", "Hold the findings as they stand; the design review takes them with the options, and no schematic changes in this analysis."]],
        "sources": "analysis/31_power (README); docs/findings.md"})

    # the slides after the bottom line first (their numbers are needed by it); the bottom line (two slides) goes in at 3
    sl, pos = [], {}
    off = 4  # title, purpose, bottom line 1 and 2 come before

    def add2(key, s):
        sl.append(s)
        pos[key] = len(sl) + off

    def item2(key, title, tag, status, rows, figure, caption, sources, val_w=5.0):
        s = {"layout": "summary", "title": title, "pills": [f"Result: {status}"], "tag": tag, "rows": rows,
             "size": 12, "sources": sources, "val_w": val_w}
        if figure:
            s.update({"fig_h": 4.95, "figure": figure, "caption": caption})
        add2(key, s)

    add2("method", {"layout": "method", "title": "How it was checked", "steps": [
        {"head": "Read the board", "lines": ["Part values and nets from today's netlist", "Loads per part, typical and maximum, with the datasheet page",
                                             "Limits from the requirements and the datasheets"]},
        {"head": "Model each part", "lines": ["Bucks from the datasheet equations", "Regulators: headroom, load, output capacitors",
                                              "Board heating on the copper plate"]},
        {"head": "Judge at the worst case", "lines": [f"12 V from {F['v_min']} to {F['v_max']} V, {F['t_cold']} and {t_hot} C ambient",
                                                      "Tolerance, DC bias and the part's own temperature", "Local temperature of each part"]}],
        "rule_head": ["Status", "Means", "What follows"], "rules": [
        [MEETS, "inside its limit at the worst case", "nothing"], [MARGINAL, "inside 10 % of a limit", "watch it, check on the bench"],
        [GAP, "outside a limit at the worst case", "a finding with options"], [NOTYET, "no limit or no data on file", "named in the findings"],
        [INFO, "no limit applies", "nothing"]],
        "sources": "analysis/31_power/README.md; analysis/targets/limits.yaml; docs/design-review-decks.md"})
    item2("tj", f"Hot parts exceed their limits at {t_hot} C in still air", TAG_AMBIENT, GAP, [
        ["Finding", f"At the worst case all {F['n_parts']} hot parts exceed their junction limit at {t_hot} C ({F['n_over_typ']} of {F['n_parts']} "
                    f"at the typical case): {F['tj_typ_lo']} to {F['tj_typ_hi']} C typical, {F['tj_worst_lo']} to {F['tj_worst_hi']} C worst case, "
                    f"against {F['lim_lo']} to {F['lim_hi']} C."],
        ["Why", f"The board dissipates {F['board_w_typ']} W typical ({F['board_w_worst']} W worst case) and in still air that lifts the whole board "
                f"by {F['rise_typ']} C ({F['rise_worst']} C worst case) before any part heats itself."],
        ["Evidence", f"Film coefficient {F['h_main']} W/m2K (range {F['h_sens_lo']} to {F['h_sens_hi']}). The regulators, buck converters and ADC meet their limit at "
                     f"{F['h_reg_lo']} to {F['h_reg_hi']} W/m2K, the FPGA at {F['h_fpga']} (forced air), the PA at {F['h_pa']} (a heat sink or a conduction path)."],
        ["Options", "Airflow over the board; a heat path from the PA and FPGA to the housing; lower dissipation (1.0 V buck from 5.6 V, a switching stage "
                    "for the PA supply); a lower maximum ambient. None is a part swap."],
        ["Recommendation", "Decide the housing and airflow first: every later temperature result depends on it."],
        ["Status", "Open: your decision."]],
        "tj.png", f"Junction temperature at {t_hot} C against each limit (still air, copper plane model).",
        "analysis/31_power/sim/thermal.json; datasheet theta values per part (thermal table); docs/findings.md P9")
    item2("pa", f"The PA reaches {F['pa_tj_worst']} C against {F['pa_lim']} C at {t_hot} C", TAG_AMBIENT, GAP, [
        ["Finding", f"With the amplifier at its {PA_DBM} supply current ({F['pa_floor_ma']} mA) its junction is {F['pa_tj_worst']} C at the worst case "
                    f"({F['pa_tj_typ']} C typical); the limit is {F['pa_lim']} C."],
        ["Why", f"It dissipates {th['powers']['typ']['p_w']['U14']:.1f} W typical in a 4 mm package, and the TX power requirement sets its current."],
        ["Evidence", f"Each 100 mA adds {F['pa_sens']} C; the limit is reached at {F['pa_limit_ma']} mA. Still air holds it only below {F['pa_ta_max']} C ambient. "
                     f"A film coefficient of {F['h_pa']} W/m2K (a heat sink or a metal heat path) is needed."],
        ["Options", "A copper or metal heat path under the PA to the housing; a lower PA supply voltage; accept a lower power (a finding of the RF analysis)."],
        ["Recommendation", "Treat the PA heat path as part of the layout and housing design."],
        ["Status", "Open. The supply current at the required power is not on file: a bench figure or Qorvo data settles it."]],
        "pa.png", "PA junction temperature against its supply current at the worst case board.",
        "qorvo-qpa9501-datasheet p.2 (theta 17 C/W, 170 C); analysis/31_power/sim/thermal.json; docs/findings.md P9, N7")
    item2("parts", "Parts outside their rated temperature range", TAG_AMBIENT, GAP, [
        ["Finding", f"{F['typ_outside']} of {F['n_rated']} rated BOM lines are outside their range at the typical local temperature and all "
                    f"{F['worst_outside']} at the worst case. At the ambient alone, {F['amb_inside']} of {F['n_rated']} are inside {F['t_cold']} to {t_hot} C."],
        ["Why", "The local temperature is the ambient plus the board's heating plus the part's own; X5R ends at 85 C, most ICs at 85 to 125 C."],
        ["Evidence", f"The goal range ({F['t_cold_goal']} to {F['t_hot_goal']} C) fails on {F['goal_outside']} lines alone: the DC jack, "
                     "the SD card socket, the switches, the IF amplifier U45 and the crystal Y1 (the lines of the audit). U45 is commercial grade (0 to 70 C)."],
        ["Options", "Cooling (the first item) fixes the count. For U45 the industrial grade of the same op-amp; for the crystal a sheet option rated -40 to 85 C."],
        ["Recommendation", "Take the cooling decision; order the industrial U45 and ask for the crystal's -40 to 85 C option."],
        ["Status", "Open: findings T1 to T6."]],
        None, None, "analysis/31_power/temperature_audit.csv; datasheets per line (audit table); docs/findings.md T1 to T6", val_w=10.0)
    item2("ton", "The 1.0 V buck sits at the minimum on-time", TAG_12V, GAP, [
        ["Finding", f"U17's switch on-time is {F['ton_typ']} ns typical and {F['ton_worst']} ns at the worst case, against the datasheet's "
                    f"{F['ton_min']} ns (a typical value only: no minimum or maximum is given)."],
        ["Why", f"Below it the converter folds back in frequency. At the typical frequency that starts above {F['fold_typ']} V input; at the "
                f"1.25 MHz limit above {F['fold_fmax']} V; at the worst case {F['fold_worst']} V, below the {F['v_min']} V minimum input."],
        ["Evidence", f"Typical margin {F['ton_margin_pct']} % ({F['ton_typ']} against {F['ton_min']} ns); the other two converters are well clear."],
        ["Options", f"The 500 kHz variant for U17 only (fold-back from {F['u17_fix_500_fold']} V); U17 fed from the 5.6 V rail (adds about "
                    f"{bucks['options']['1V0']['fed_from_5v6']['added_load_on_5v6_a']['max'] * 1000:.0f} mA there; its enable pin moves too)."],
        ["Recommendation", "Take one of the two options; the 5.6 V feed needs no new part."],
        ["Status", "Open: your decision."]],
        "ontime.png", "On-time of the 1.0 V buck against input voltage at the three frequencies of the datasheet.",
        "ti-lmr51420-datasheet p.5 (tON_MIN, fsw), p.12; analysis/31_power/sim/bucks.json; docs/findings.md P1")
    item2("ripple", f"Buck ripple is {F['k_lo']} to {F['k_hi']} % against {F['k_rec_lo']} to {F['k_rec_hi']} % asked", TAG_12V, GAP, [
        ["Finding", f"The {L_FIT} inductors give {F['k_lo']} to {F['k_hi']} % ripple current of the 2 A rating ({F['k_typ_lo']} to {F['k_typ_hi']} % typical); "
                    f"the datasheet asks for {F['k_rec_lo']} to {F['k_rec_hi']} %."],
        ["Why", "At that ratio the loop's validated compensation may not hold. The datasheet's table lists 3.3 to 8.2 uH at 1.1 MHz."],
        ["Evidence", f"Peak current {F['peak_max']} A against {F['isat']} A saturation: fine. In a fault the current limit ({F['ilim_max']} A at most) "
                     f"is {F['ilim_over_isat']} times the saturation current."],
        ["Options", "L5 to L7 at 10, 6.8 or 4.7 uH on the same footprint, no layout cost: at 4.7 uH the 5.6 V rail is inside the range, the 3.8 V and "
                    "1.0 V rails move toward it, and a fault no longer saturates."],
        ["Recommendation", "Choose the value on a bench loop measurement; the encrypted TI model needed to show stability is not available."],
        ["Status", "Open: your decision."]],
        "ripple.png", "Ripple current range per rail for the fitted inductor and three smaller values.",
        "ti-lmr51420-datasheet p.18 (ripple ratio), p.5; coilank-aps-series-datasheet p.6; sim/bucks.json; docs/findings.md P2")
    item2("head", "The 5 V regulator has no headroom at the worst case", TAG_12V, GAP, [
        ["Finding", f"U22 (5 V from the 5.6 V buck) is short by {F['u22_head']} mV at the worst case, with the sheet's {F['vdo_max_ld']} mV "
                    f"dropout taken at every load (a bound): the buck can give {F['u22_vin']} V while 5 V can be {F['u22_vout']} V."],
        ["Why", f"Typical headroom is {regs['regulators']['U22']['headroom']['margin_typ_v'] * 1000:.0f} mV, so a unit at the corners drops "
                f"out, and its output follows the input at {F['u22_dropout']} V, {F['u22_floor_margin']} mV above the {F['u22_floor']} V "
                f"the mixer needs: nothing fails. U24 (3.3 V) is short by {F['u24_head']} mV and then gives {F['u24_dropout']} V, "
                f"{F['u24_floor_margin']} mV above the {F['u24_floor']} V of the IF amplifier."],
        ["Evidence", "Output set by the reference (+/-2 %) and the divider (+/-1 %, drift); input from the buck reference and divider less half its ripple. "
                     f"The PA current is at its {PA_DBM} floor, so the load is a lower bound."],
        ["Options", "Raise the 5.6 V buck output; lower the 5 V set point; accept after the PA current is known."],
        ["Recommendation", "Wait for the PA current at the required power, then recompute."],
        ["Status", "Open: new finding."]],
        "headroom.png", "Input headroom per regulator at the worst case and typical.",
        "st-ld39200-datasheet p.6-7 (dropout); ti-lp5907-datasheet p.4-5; analysis/31_power/sim/regulators.json")
    item2("caps", "U21 is below its minimum output capacitance", TAG_12V, GAP, [
        ["Finding", f"U21 (10 V) keeps {F['u21_cmin']} uF at the worst case against the 2.2 uF minimum; typical {F['u21_ctyp']} uF."],
        ["Why", f"A 10 uF ceramic at 10 V bias keeps only {F['u21_keep_pct']} % of its capacitance. U20 (LP5907) is inside its 10 uF maximum "
                f"by only {F['u20_cmargin']} uF (worst case {F['u20_cmax']} uF); the check on U39 cannot be shown."],
        ["Evidence", "Only the 10 uF part has a DC-bias curve on file, so smaller parts count nothing in the minimum."],
        ["Options", "One more 10 uF 25 V ceramic at U21 gives 2.9 uF minimum and stays inside the maximum; two exceed it."],
        ["Recommendation", "Add one capacitor at U21. U20 and U39 need no change."],
        ["Status", "Open: P6 corrected (U20 is inside); U21 is a new finding."]],
        "caps.png", "Output capacitance range per regulator after DC bias and tolerance, against the sheet's range.",
        "ti-tps7a49-datasheet p.5, p.14; ti-lp5907-datasheet p.6; st-ld39200-datasheet Figure 20; dcbias csv; docs/findings.md P6")
    item2("hot", "The 12 V input has no protection against a hot plug", TAG_12V, GAP, [
        ["Finding", f"No reverse protection, TVS or fuse. A hot plug rings to an estimated {F['hp_central']} V (range {F['hp_lo']} to {F['hp_hi']} V over "
                    f"assumed cables); the limits are {F['jack_v']} V (jack), {F['cap_v']} V (capacitors) and {F['buck_v']} V (converters)."],
        ["Why", f"A reversed adapter puts {F['reverse_excess']} V past the converters' absolute minimum. The input capacitors keep "
                f"{F['ic_typ_each']} uF each at 12 V ({F['ic_min_each']} uF at 12.6 V), as the review said."],
        ["Evidence", f"Bound with no cable resistance {F['hp_bound']} V; {F['hp_r24']} ohm in series holds {F['jack_v']} V. A constant capacitance would stay under "
                     f"twice the input ({F['hp_twice']} V; {F['hp_lin_hi']} V here); the ceramics keep {F['ic_typ_each']} uF of 10 uF at 12 V, so the charge sits at a higher "
                     f"voltage. LTspice over the assumed cables: {F['hp_lt_lo']} to {F['hp_lt_hi']} V."],
        ["Options", "A series P-channel MOSFET or Schottky (reverse); a TVS across the jack; a fuse; a bulk electrolytic at the jack "
                    f"({F['damper_peak']} V peak with it); more ceramics (do not lower the peak)."],
        ["Recommendation", "Reverse protection plus a TVS and a damping capacitor; parts are your choice."],
        ["Status", "Open: P4 confirmed, severity raised."]],
        "hotplug.png", "Peak voltage of a hot plug against the ratings on the 12 V input.",
        "analysis/31_power/sim/input12v.json; cui-pj-102ah-datasheet p.1; ti-lmr51420-datasheet p.4; docs/findings.md P4")
    item2("i12cap", f"The 12 V input holds {F['rail_worst_uf']} uF against {F['rail_rec_uf']} uF asked", TAG_12V, GAP, [
        ["Finding", f"The derated capacitance on the 12 V rail is {F['rail_worst_uf']} uF at the worst case ({F['rail_typ_uf']} uF typical) against the "
                    f"{F['rail_rec_uf']} uF the datasheets ask for (4.7 uF or more at each buck, 2.2 uF at the 10 V regulator)."],
        ["Why", f"A 10 uF 25 V ceramic keeps only {F['ic_typ_each']} uF at 12 V of bias ({F['ic_min_each']} uF at {F['v_max']} V), as the review said."],
        ["Evidence", "Only the capacitors within 8 mm of a converter count for it, and only the 10 uF part has a DC-bias curve, so the others count nothing in the minimum."],
        ["Options", "Four more 10 uF ceramics per buck reach 4.7 uF each at the worst case; or a bulk capacitor at the jack, which the hot-plug damping needs anyway."],
        ["Recommendation", "Settle it with the input protection decision: one bulk capacitor answers both."],
        ["Status", "Open: your decision. The parameter sheet row for the 12 V input is set; the PA current settles the 12 V current."]],
        None, None, "analysis/31_power/sim/input12v.json; ti-lmr51420-datasheet p.19; ti-tps7a49-datasheet p.5; docs/findings.md P4", val_w=10.0)
    add2("outside", {"layout": "table", "title": "Parts outside their range, beyond the cooling", "size": 12, "max_h": 4.9,
                     "widths": [1.0, 3.2, 4.2, 4.2], "table": "parts_other.csv",
                     "note": f"{TAG_AMBIENT}. Each is a finding of the register with its evidence; the part choices are yours.",
                     "sources": "analysis/31_power/temperature_audit.csv; docs/findings.md T2 to T6"})
    add2("rest", {"layout": "table", "title": "The rest meets its limits", "size": 12, "max_h": 5.0, "widths": [3.6, 3.4, 5.6],
                  "head": ["Check", "Result", "Margin"], "rows": [
        ["Buck peak current against saturation", f"{F['peak_max']} A against {F['isat']} A", "normal operation; a fault saturates (see ripple slide)"],
        ["Buck peak against its current limit", "below the minimum limit", f"{F['ilim_min']} A minimum"],
        ["Buck inductor DC load", f"{loads['dc_max_a']:.2f} A largest (3.8 V rail)", f"limit {loads['limits']['dc_a']:.2f} A"],
        ["Regulator load against rating", f"{F['load_pct_max']} % at most ({F['load_pct_ref']})", "every regulator inside its rating"],
        ["Regulator input maximum", "inside every sheet", f"12 V rail {F['v_max']} V against {inp['hot_plug']['limits']['u21_op_v']:.0f} V (TPS7A49) and "
                                                          f"{inp['hot_plug']['limits']['buck_op_v']:.0f} V (converters)"],
        ["Output ripple of the bucks", f"{max(bs[r]['dv_worst_mv'] for r in RAILS):.1f} mV worst case", "the loads' view is the supply-noise analysis"],
        ["12 V input current", f"{i12_min_w:.2f} A at the worst case ({F['i12_typ']} A typical)",
         f"goal {F['i_goal']} A, report limit {F['i_report']} A; the PA row is its {PA_DBM} floor, so a lower bound"],
        ["FB11 bead current", f"{i12_min_w:.2f} A at the worst case", f"rated {F['fb11_rating']} A"],
        ["12 V jack current", f"{i12_min_w:.2f} A", "rated 5 A"],
        ["Capacitor voltage on the 12 V rail (DC)", f"{V_MAX:.1f} V applied", f"{F['cap_v']} V rated; the converter sheet asks for twice the input, {2 * V_MAX:.1f} V"]],
        "tag": TAG_12V, "sources": "analysis/31_power/sim/{bucks,regulators,loads,input12v}.json; datasheets named in the backup tables"})
    add2("risks", {"layout": "table", "title": "Risks and actions: open items and who owns them", "size": 12, "max_h": 5.2,
                   "widths": [4.4, 1.3, 6.9], "head": ["Item", "Owner", "What closes it, and when"], "fill": {1: {"you": "orange", "analysis": "neutral"}}, "rows": [
        ["Cooling of the PA, regulators and FPGA", "You", "Housing and airflow, or a heat path; before the layout"],
        ["PA supply current at the required power", "You", "Qorvo data or a bench measurement; before the order"],
        ["12 V input protection", "You", "Choose reverse protection, TVS and damper; before the layout"],
        ["1.0 V buck on-time (U17)", "You", "500 kHz variant or the 5.6 V feed; before the order"],
        ["Buck inductor value and loop stability", "You", "A value from a bench loop measurement; the TI model is encrypted"],
        ["Headroom of the 5 V and 3.3 V regulators", "Analysis", "Recompute with the PA current; then your choice of option"],
        ["Output capacitance at U21", "You", "One more 10 uF capacitor; before the layout"],
        ["IF amplifier U45 is commercial grade", "You", "Order the industrial part; before the order"],
        ["LED resistor R25 over its power rating", "You", "A larger value or a 0603 part; before the order"],
        ["Ratings of FB4 and the crystal Y1", "Analysis", "Fetch the two sheets; with the next parts review"]],
        "sources": "docs/findings.md; analysis/31_power/README.md"})
    # the Methods section (ana-10): one group per evaluation, between the risks and the backup
    msl, _ = methods.build(types.SimpleNamespace(**globals()), pos)
    sl.extend(msl)
    add2("backup", {"layout": "bullet", "title": "Backup", "bullets": [
        "Full tables and options."]})
    add2("loads", {"layout": "table", "title": f"Load on every rail, with the {PA_DBM} PA floor", "size": 11, "max_h": 5.0,
                   "table": "rails.csv", "widths": [1.3, 1.5, 1.7, 1.9, 2.6, 1.6, 2.0],
                   "note": f"The PA current at the required TX power is not on file: its row is the {PA_DBM} figure of the datasheet (a lower bound). "
                           f"{F['n_load_rows']} load rows, each with a datasheet page ({F['n_load_how']}).",
                   "sources": "analysis/31_power/sim/loads.json, currents.json; qorvo-qpa9501-datasheet p.2"})
    add2("bucks", {"layout": "table", "title": "Buck checks per rail at the worst case", "size": 11, "max_h": 4.2, "table": "bucks.csv",
                   "widths": [1.3, 0.9, 1.6, 1.8, 1.5, 1.1, 1.4, 1.5, 1.5],
                   "note": "On-time and fold-back: the worst case is the lowest frequency tolerance corner against the typical tON_MIN of 70 ns. "
                           "Capacitance counts only the capacitors with a DC-bias curve on file.",
                   "sources": "analysis/31_power/sim/bucks.json; ti-lmr51420-datasheet p.5, p.18"})
    add2("regs", {"layout": "table", "title": "Regulator checks at the worst case", "size": 11, "max_h": 4.6, "table": "regs.csv",
                  "widths": [1.5, 0.9, 1.9, 1.5, 1.7, 1.4, 2.2, 1.5],
                  "note": "Dropout at the real load is the datasheet value scaled with the current; the sheets give it at one current.",
                  "sources": "analysis/31_power/sim/regulators.json; st-ld39200-datasheet; ti-lp5907-datasheet; ti-tps7a49-datasheet"})
    add2("therm", {"layout": "table", "title": f"Thermal results at {t_hot} C, every hot part", "size": 10.5, "max_h": 5.2, "table": "thermal.csv",
                   "widths": [3.3, 1.7, 2.2, 1.1, 2.6, 1.7],
                   "note": "Above about 150 C the numbers are not predictions (radiation and convection grow with temperature); the film coefficient that meets the limit is the useful number.",
                   "sources": "analysis/31_power/sim/thermal.json"})
    add2("audit", {"layout": "table", "title": "Temperature audit by class of part", "size": 11, "max_h": 5.0, "table": "audit_classes.csv",
                   "widths": [1.7, 1.0, 1.0, 1.9, 1.8, 1.8, 2.1, 1.3],
                   "sources": "analysis/31_power/temperature_audit.csv"})
    add2("optb", {"layout": "table", "title": "Options for the buck converters, rail by rail", "size": 10.5, "max_h": 5.3, "table": "options_bucks.csv",
                  "widths": [2.6, 0.9, 1.6, 1.8, 1.2, 1.8, 2.7],
                  "sources": "analysis/31_power/sim/bucks.json (options)"})
    add2("repro", {"layout": "steps", "title": "How to reproduce", "steps": [
        {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/31_power",
         "why": "Reads the stored model results, draws the charts, writes reports/31_power.pdf, .pptx and _ppt.pdf. About a minute."},
        {"n": 2, "head": "Rerun the models", "cmd": "./run python3 analysis/31_power/loads.py --check",
         "why": "Then bucks, regulators, thermal, temperature_audit and input12v, in that order (twice for the fixed point); the order is in the runbook."},
        {"n": 3, "head": "Run the tests", "cmd": "./run uv run pytest tests/test_power.py tests/test_temperature_audit.py -q",
         "why": "Each headline number against a hand calculation written in the test. Runbook: analysis/31_power/README.md."}],
        "sources": "analysis/31_power/README.md; MANUAL.md; tests/test_power.py; tests/test_temperature_audit.py"})

    # the bottom line (two slides), built now that the positions are known
    items = [
        ("tj", f"Junction temperatures at {AMB_HOT} ambient", f"{F['n_over_typ']} of {F['n_parts']} over their limit at typical, all at worst case", f"{F['tj_worst_lo']} to {F['tj_worst_hi']} C against {F['lim_lo']} to {F['lim_hi']} C", GAP),
        ("pa", "Power amplifier junction", f"Needs a heat path: {F['h_pa']} W/m2K", f"{F['pa_tj_worst']} C against {F['pa_lim']} C", GAP),
        ("parts", "Parts inside their rated range", "At the ambient alone, almost all are inside", f"{F['typ_outside']} of {F['n_rated']} outside, typical", GAP),
        ("ton", "1.0 V buck minimum on-time", "Folds back inside the input range at the worst case", f"{F['ton_typ']} / {F['ton_worst']} ns against {F['ton_min']} ns", GAP),
        ("ripple", "Buck inductor ripple ratio", "Inherited; a loop measurement is needed", f"{F['k_lo']} to {F['k_hi']} % against {F['k_rec_lo']} to {F['k_rec_hi']} %", GAP),
        ("rest", "Buck peak current and saturation", "Normal operation only; a fault saturates", f"{F['peak_max']} A against {F['isat']} A", MEETS),
        ("head", "Regulator input headroom", "5 V regulator short; 3.3 V analog thin", f"{F['u22_head']} mV short; {F['u24_head']} mV short", GAP),
        ("caps", "Regulator output capacitors", "U21 short; U20 inside by a few percent", f"{F['u21_cmin']} uF against {F['u21_clo']} uF", GAP),
        ("rest", "Regulator load against rating", "Every regulator inside its rating", f"{F['load_pct_max']} % at most", MEETS),
        ("hot", "12 V input protection", "No reverse, hot-plug or over-voltage protection", f"about {F['hp_central']} V against {F['buck_v']} V", GAP),
        ("i12cap", "12 V input capacitance", "Derated, against the datasheets' 4.7 uF each", f"{F['rail_worst_uf']} against {F['rail_rec_uf']} uF", GAP),
        ("rest", "12 V input current", f"A lower bound: the PA current is a floor", f"{F['i12_min']} A against {F['i_goal']} A", MEETS),
        ("pa", "PA supply current at the required power", "Not on file; settles the PA and 5 V results", "not known", NOTYET),
    ]
    nslide = {k: v for k, v in pos.items()}
    rows = chip_rows(items, nslide)
    heads = ["#", "Check", "Key number", "Status", "Evidence"]
    common = {"layout": "outline", "heads": heads, "col_x": OUTLINE_X, "col_w": OUTLINE_W, "row_h": 0.66,
              "sources": "analysis/31_power sim results; docs/findings.md"}
    n_gap, n_meets = sum(i[4] == GAP for i in items), sum(i[4] == MEETS for i in items)
    b1 = dict(common, title=f"Bottom line: {n_gap} gaps, {n_meets} checks met", rows=rows[:7])
    b2 = dict(common, title="Bottom line (2 of 2)", rows=rows[7:], start=8)
    return opening + [b1, b2] + sl


def main():
    BUILD.mkdir(exist_ok=True)
    chart_tj(), chart_pa(), chart_ontime(), chart_ripple(), chart_headroom(), chart_caps(), chart_hotplug(), chart_sheet()
    tables()
    slides = deck()
    header = "# Written by figures.py from the model results; edit figures.py, not this file.\n"
    (HERE / "deck.yaml").write_text(header + yaml.safe_dump(
        {"template": "reports/templates/CPSL@Duke_Template.pptx", "targets": False, "standard": "design-review", "slides": slides},
        sort_keys=False, width=200))
    (BUILD / "facts.json").write_text(json.dumps({k: str(v) for k, v in F.items()}, indent=1))
    src = where.build_sources(HERE)       # build/sources.csv: every number of every slide to its data key, model line and inputs
    print(f"31_power: {len(slides)} slides, {len(F)} facts; {src.relative_to(HERE)} (trace one with tools/where.py)")


if __name__ == "__main__":
    main()
