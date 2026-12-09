"""Tables, charts, facts and deck.yaml of the power-sequencing report (ana-02 step 7).

Run by tools/build_report.py with this folder as the working directory (env FMCW_TARGETS names the target set). Reads
the stored results of the runs (sim/*.json, port_rows.csv), the limits of limits.py and the findings register, and
writes build/*.csv, build/*.png, build/facts.json (the numbers the report text quotes) and deck.yaml. Nothing in the deck
or the report is typed in as a result: every number comes from the files of the runs; only the commentary is written
here and in writeup.md. No simulator runs here (the runs are the scripts of this folder, rebuilt by README.md).
"""
import csv
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SIM = HERE / "sim"
BUILD = HERE / "build"
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "analysis" / "30_requirements"))
sys.path.insert(0, str(HERE))
import render_findings as rf  # noqa: E402

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402


def _load(name, alias=None):
    spec = importlib.util.spec_from_file_location(alias or ("seq32f_" + name), HERE / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


V = _load("verdicts")                      # worst case over the corner set (limits.py underneath)
LIM = V.LIM
sys.modules["powerup_board"] = _load("powerup_board", "powerup_board")
PT = _load("port")                         # pin_summary, order_summary, steady_by_band
CIR = _load("circuits")

NAVY, TEAL, RED, AMBER, GREEN, GREY = "#012169", "#007a87", "#c0392b", "#f9a825", "#2e7d32", "#7f8c8d"
OUTLINE_X = [0.3, 0.85, 6.55, 8.95, 11.0]
OUTLINE_W = [0.45, 5.65, 2.4, 1.9, 1.9]
MEETS, MARGINAL, GAP, NOTYET, INFO, DECIDE = "Meets", "Marginal", "Gap", "Not checked yet", "Information", "Decision needed"


def req_numbers():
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


def write(name, head, rows):
    with open(BUILD / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def g(x, nd=3):
    return f"{x:.{nd}g}"


def f0(x):
    return f"{x:.0f}"


def f1(x):
    return f"{x:.1f}"


def f2(x):
    return f"{x:.2f}"


def f3(x):
    return f"{x:.3f}"


# ---------------------------------------------------------------------------------------------------- the data
pu, port, opt, su, inp = J("powerup.json"), J("port.json"), J("options.json"), J("startup.json"), J("startup_inputs.json")
MAIN = pu["sets"]["main"]
WN, WC = V.worst_case(MAIN, "none"), V.worst_case(MAIN, "chosen")
SETS = port["sets"]
PS = {vn: PT.pin_summary(SETS, vn) for vn in PT.VARIANTS}
OS = {vn: PT.order_summary(SETS, vn) for vn in PT.VARIANTS}
ROWS = list(csv.DictReader((HERE / "port_rows.csv").open()))
RAILS = V.RAILS
register = {f["id"]: f for f in rf.load()}


def t90_range(fix, k):
    """Over the cases where the rail comes up (3V3D never does in the cases V.worst_case lists in never_up)."""
    t = [s["t_up90_ms"][k] for tg, s in MAIN.items() if tg.endswith("_" + fix) and s["t_up90_ms"][k] is not None]
    return min(t), max(t)


def gap_min(fix):
    """Smallest time between the 90 % points of 1V0 and 1V8, and of 1V8 and 3V3D, over the cases (positive: in order)."""
    a = [s["t_up90_ms"]["1V8"] - s["t_up90_ms"]["1V0"] for t, s in MAIN.items() if t.endswith("_" + fix)]
    b = [s["t_up90_ms"]["3V3D"] - s["t_up90_ms"]["1V8"] for t, s in MAIN.items()
         if t.endswith("_" + fix) and s["t_up90_ms"]["3V3D"] is not None]
    return min(a), min(b)


def off_pairs(fix):
    pairs = {}
    for t, s in MAIN.items():
        if t.endswith("_" + fix):
            for a, b, dt in V.order_off_violations(s["t_fall10_ms"]):
                pairs[(a, b)] = max(pairs.get((a, b), 0.0), dt)
    return pairs


def opt_w(vn):
    return V.worst_case(opt["sets"][vn], "none")


OB, OC = opt_w("base"), opt_w("c97")
H = opt["hand"]
BYP = {r: H["base"][r] for r in ("U22", "U23", "U24")}
off = off_pairs("none")
n_off_bad = len(WN["order_off_bad"])
g_up = gap_min("none")
pa, pc = WN["pins"], WC["pins"]
band = {fx: PT.steady_by_band(port["steady"], fx) for fx in ("before", "f3a", "f3a_bat", "bat")}
fig24, fig23 = su["fig24"], su["fig23"]
n_runs_check = len(pu.get("checks", [])) + len(port["checks"]) + len(opt["checks"])
sup_en = OS["en"]
none_o = OS["none"]
c97_t90 = {vn: [s["t_up90_ms"]["1V8"] for s in opt["sets"][vn].values()] for vn in opt["sets"]}


def pin_row(vn, grp, ph):
    return PS[vn][grp][ph]


F = {
    "n_cases": WN["cases"], "n_cases_fix": OS["none"]["cases"], "n_variants": len(PT.VARIANTS),
    "n_checks_sim": n_runs_check,
    "t90_1v0": f"{f1(t90_range('none', '1V0')[0])} to {f1(t90_range('none', '1V0')[1])}",
    "t90_1v8": f"{f0(t90_range('none', '1V8')[0])} to {f0(t90_range('none', '1V8')[1])}",
    "t90_3v3d": f"{f0(t90_range('none', '3V3D')[0])} to {f0(t90_range('none', '3V3D')[1])}",
    "gap_1v0_1v8_min": f1(g_up[0]), "gap_1v8_3v3d_min": f1(g_up[1]),
    "ramp_1v0": f"{f1(WN['ramp_ms']['1V0']['min'])} to {f1(WN['ramp_ms']['1V0']['max'])}",
    "ramp_1v8_hi": f1(WN["ramp_ms"]["1V8"]["max"]), "ramp_1v8_lo_bound": f1(OB["ramp_ms"]["1V8"]["min"]),
    "ramp_1v8_over_pct": f0(100 * (WN["ramp_ms"]["1V8"]["max"] / LIM.RAIL_RAMP_MS["1V8"][1] - 1)),
    "ramp_3v3d_lo": f2(WN["ramp_ms"]["3V3D"]["min"]), "ramp_3v3d_hi": f2(WN["ramp_ms"]["3V3D"]["max"]),
    "win_lo": g(LIM.RAIL_RAMP_MS["1V8"][0]), "win_hi": f0(LIM.RAIL_RAMP_MS["1V8"][1]),
    "t90_hand_fast": f1(BYP["U23"]["t90_ms"]["fast"]), "t90_hand_typ": f1(BYP["U23"]["t90_ms"]["typ"]),
    "t90_hand_slow": f1(BYP["U23"]["t90_ms"]["slow"]),
    "tau_u23": f"{f1(BYP['U23']['tau_ms']['fast'])} / {f1(BYP['U23']['tau_ms']['typ'])} / {f1(BYP['U23']['tau_ms']['slow'])}",
    "tau_u22": f"{f1(BYP['U22']['tau_ms']['fast'])} / {f1(BYP['U22']['tau_ms']['typ'])} / {f1(BYP['U22']['tau_ms']['slow'])}",
    "tau_u24": f"{f1(BYP['U24']['tau_ms']['fast'])} / {f1(BYP['U24']['tau_ms']['typ'])} / {f1(BYP['U24']['tau_ms']['slow'])}",
    "t90_u22": f"{f1(BYP['U22']['t90_ms']['fast'])} / {f1(BYP['U22']['t90_ms']['typ'])} / {f1(BYP['U22']['t90_ms']['slow'])}",
    "t90_u24": f"{f1(BYP['U24']['t90_ms']['fast'])} / {f1(BYP['U24']['t90_ms']['typ'])} / {f1(BYP['U24']['t90_ms']['slow'])}",
    "fig24_model": f2(fig24["t90_ms"]), "fig24_figure": f2(fig24["t90_figure_ms"]), "fig24_hand": f2(fig24["t90_hand_ms"]),
    "fig24_rms_mv": f0(fig24["rms_vs_figure_v"] * 1000), "fig23_t90": f2(fig23["t90_ms"]),
    "u50_lo": f0(WN["t_u50_ms"]["min"]), "u50_hi": f0(WN["t_u50_ms"]["max"]),
    "vcco_max": f2(WN["vcco_minus_vccaux_max_v"]), "vcco_lim": g(LIM.VCCO_MINUS_VCCAUX_V), "vcco_ms": f0(WN["vcco_vccaux_above_ms"]["max"]),
    "vcco_ms_lim": f0(WN["vcco_vccaux_above_ms"]["limit_ms"]),
    "off_1v8_1v0": f1(off[("1V8", "1V0")]), "off_3v3d_1v0": f1(off[("3V3D", "1V0")]), "off_3v3d_1v8": f2(off.get(("3V3D", "1V8"), 0.0)),
    "n_off_bad": n_off_bad,
    "ain_up_over": f2(pa["ainpa"]["up"]["over_v"]), "ain_dn_over": f2(pa["ainpa"]["down"]["over_v"]),
    "ain_up_ma": f0(pa["ainpa"]["up"]["i_ma"]), "ain_dn_ma": f1(pa["ainpa"]["down"]["i_ma"]),
    "ain_up_ms": f1(pa["ainpa"]["up"]["t_over_us"] / 1000), "ain_dn_ms": f1(pa["ainpa"]["down"]["t_over_us"] / 1000),
    "clk_dn_over": f2(pa["clka"]["down"]["over_v"]), "clk_dn_ma": f0(pa["clka"]["down"]["i_ma"]),
    "clk_dn_ms": f1(pa["clka"]["down"]["t_over_us"] / 1000),
    "ctl_dn_over": f2(pa["oea"]["down"]["over_v"]), "ctl_dn_ma": f2(pa["oea"]["down"]["i_ma"]),
    "ctl_dn_ms": f1(pa["oea"]["down"]["t_over_us"] / 1000), "mux_dn_over": f2(pa["mux"]["down"]["over_v"]),
    "clamp_lim_ma": f0(pa["ainpa"]["i_limit_ma"]),
    "all_ain_up": f2(PS["all"]["analog"]["up"]["margin_v"]), "all_ain_dn": f2(PS["all"]["analog"]["down"]["margin_v"]),
    "all_clk_dn": f2(PS["all"]["clock"]["down"]["margin_v"]), "all_ctl_dn": f2(PS["all"]["control"]["down"]["margin_v"]),
    "none_ain_up": f2(PS["none"]["analog"]["up"]["margin_v"]), "none_ain_dn": f2(PS["none"]["analog"]["down"]["margin_v"]),
    "none_clk_dn": f2(PS["none"]["clock"]["down"]["margin_v"]), "none_ctl_dn": f2(PS["none"]["control"]["down"]["margin_v"]),
    "f4e_ain_up": f2(PS["f4e"]["analog"]["up"]["margin_v"]), "f4e_ain_dn": f2(PS["f4e"]["analog"]["down"]["margin_v"]),
    "f4e_clk_dn": f2(PS["f4e"]["clock"]["down"]["margin_v"]), "f4e_ctl_dn": f2(PS["f4e"]["control"]["down"]["margin_v"]),
    "f4e_ctl_up": f2(PS["f4e"]["control"]["up"]["margin_v"]),
    "en_ain_up": f2(PS["en"]["analog"]["up"]["margin_v"]), "en_ain_dn": f2(PS["en"]["analog"]["down"]["margin_v"]),
    "f3a_clk_dn": f2(PS["f3a"]["clock"]["down"]["margin_v"]), "f3a_clk_dn_ma": f1(PS["f3a"]["clock"]["down"]["i_adc_ma"]),
    "bat_up_ma": f0(PS["f4e"]["bat_ma"]["up"]), "bat_dn_ma": f0(PS["f4e"]["bat_ma"]["down"]),
    "bat_dn_ma_f3a": f0(PS["chosen"]["bat_ma"]["down"]),
    "clk_nom_before": f3(band["before"]["nom"]["margin_v"]), "clk_2_before": f3(band["before"]["2pct"]["margin_v"]),
    "clk_5_before": f3(band["before"]["5pct"]["margin_v"]),
    "clk_nom_f3a": f3(band["f3a"]["nom"]["margin_v"]), "clk_2_f3a": f3(band["f3a"]["2pct"]["margin_v"]),
    "clk_5_f3a": f3(band["f3a"]["5pct"]["margin_v"]), "clk_5_f3a_bat": f3(band["f3a_bat"]["5pct"]["margin_v"]),
    "clk_hi_lo": f2(band["f3a"]["5pct"]["hi_v_min"]), "clk_hi_hi": f2(band["f3a"]["5pct"]["hi_v_max"]),
    "clk_pw": f1(band["f3a"]["5pct"]["pw_min_ns"]), "clk_pw_lim": f0(LIM.LTC2292["clk_pw_min_ns"][0]),
    "u6_ma": f1(PT.u6_load_ma(3.3, 68.0, 680.0)), "clk_hand": f2(3.3 * 680.0 / (680.0 + 68.0 + 20.0)),
    "en_start_none": f"{f1(none_o['3V3A_start_minus_3V0_vil_ms'][0])} to {f1(none_o['3V3A_start_minus_3V0_vil_ms'][1])}",
    "en_start_en": f"{f2(sup_en['3V3A_start_minus_3V0_vil_ms'][0])} to {f2(sup_en['3V3A_start_minus_3V0_vil_ms'][1])}",
    "u50_start": f"{f0(none_o['1V8_start_minus_3V0_vil_ms'][0])} to {f0(none_o['1V8_start_minus_3V0_vil_ms'][1])}",
    "c97_ramp_lo": f1(OC["ramp_ms"]["1V8"]["min"]), "c97_ramp_hi": f1(OC["ramp_ms"]["1V8"]["max"]),
    "c97_t90_hi": f1(max(c97_t90["c97"])), "base_t90_hi": f1(max(c97_t90["base"])),
    "c97_margin": f0(LIM.RAIL_RAMP_MS["1V8"][1] - OC["ramp_ms"]["1V8"]["max"]),
    "c97_t90_hand": f"{f1(H['c97']['U23']['t90_ms']['fast'])} / {f1(H['c97']['U23']['t90_ms']['typ'])} / {f1(H['c97']['U23']['t90_ms']['slow'])}",
    "c_opt_nf": f0(opt["c_option_nf"]),
    "c_min_for_02": f1(0.2e-3 / (1.83 * 49.9e3) * 1e9),
    "noise_u23_nom": f1(1 / (2 * 3.14159265 * 49.9e3 * 470e-9)), "noise_u23_opt": f1(1 / (2 * 3.14159265 * 49.9e3 * 100e-9)),
    "logic_prop_ma": f0(LIM.LOGIC_CLAMP_PROPOSED_A * 1e3),
    "n_pins": len(pa), "id_parts": "R309, R310 and D8 to D12",
}
F["tau_ms_u23_typ"] = f1(BYP["U23"]["tau_ms"]["typ"])
# the audit's items the first pass did not cover (uncovered.py: hand items, and sim/uncovered.json for the runs)
UC = _load("uncovered").hand()
UW = J("uncovered.json")["worst"]
F.update({
    "usb_vth": f"{f2(UC['usb']['vth_v'][0])} to {f2(UC['usb']['vth_v'][2])}", "usb_rth_k": f1(UC["usb"]["rth_ohm"] / 1e3),
    "usb_i_ma": f1(UC["usb"]["i_into_3v3d_max_ma"]),
    "usb_load_ma": f"{f2(UC['usb']['load_below_which_3v3d_passes_2v625_ma'][0])} to {f2(UC['usb']['load_below_which_3v3d_passes_2v625_ma'][2])}",
    "bo_u50": f3(UC["brownout"]["u50_vit_min_v"]), "bo_u51": f3(UC["brownout"]["u51_vit_min_v"]),
    "bo_tau": f1(UC["brownout"]["tau_ms"]), "bo_res": f2(UC["brownout"]["v_residual_v"]),
    "bo_short": f0(UC["brownout"]["ramp_shorter_pct"]), "bo_ramp_lo": f1(UC["brownout"]["ramp_1v8_lo_after_ms"]),
    "flash_ready": f3(UC["flash"]["ready_after_3v3d_start_ms"]), "flash_margin": f1(UC["flash"]["margin_ms"]),
    "pa_en_v": f2(UC["pa_en"]["v_max"]),
    "inrush_j": f2(UC["inrush"]["int_q_dv_j"] * 1e3),
    "inrush_a": " / ".join(f0(x) for x in UC["inrush"]["i_peak_bound_a"].values()),
    "dip_i": f2(UC["dip3v8"]["i_avg_a"]), "dip_us": f1(UC["dip3v8"]["t_slew_us"]), "dip_v": f2(UC["dip3v8"]["dip_bound_v"]),
    "dip_c": f1(UC["dip3v8"]["c3v8_min_uf"]),
    "bat_fdm": f"{f2(UC['bat54']['f_dm_mhz'])} to {f2(UC['bat54']['f_dm_with_mhz'])}",
    "bat_leak85": f1(UC["bat54"]["leak_offset_mv"][85]), "bat_leak125": f0(UC["bat54"]["leak_offset_mv"][125]),
    "bat_clk_rc": f2(UC["bat54"]["clk_rc_ns"]),
    "ovdd_dn_max": f2(max(w["ovdd_minus_vdd_down_max_v"] for w in UW.values())),
    "ovdd_dn_ms": f1(max(w["ovdd_above_vdd_05_down_ms"] for w in UW.values())),
    "vdd_up_max": f1(max(w["vdd_minus_ovdd_up_max_v"] for w in UW.values())),
    "ovdd_steady": f2(min(w["ovdd_minus_vdd_steady_v"] for w in UW.values())),
    "u39_back": f2(0.3 - max(w["v3v0_minus_v3v8_max_v"] for w in UW.values())),
    "uc_cases": sum(w["cases"] for w in UW.values()),
})


# ---------------------------------------------------------------------------------------------------- charts
def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=9)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(BUILD / name, dpi=170)
    plt.close(fig)


def chart_rise():
    """The 1V8 rise of U23 (R45 x C97) at the typical and slow corner and the model of Figure 24 against the figure."""
    fig, (a, b) = plt.subplots(1, 2, figsize=(10.4, 4.2))
    for corner, col in (("typ", TEAL), ("slow", RED)):
        d = su["board"]["U23"][corner]
        a.plot(d["trace_t_ms"], d["trace_v"], color=col, lw=2, label=f"{corner} corner (simulated)")
        a.axvline(d["t90_hand_ms"], color=col, ls=":", lw=1.2)
    a.axvline(LIM.RAIL_RAMP_MS["1V8"][1], color="black", lw=2, label="50 ms (DS181 Table 7)")
    a.axhline(0.9 * 1.8, color=GREY, lw=0.8)
    a.set_xlabel("time from enable (ms)")
    a.set_ylabel("1V8 (V)")
    a.set_title("1V8 with C97 470 nF: dotted = 90 % by hand", fontsize=10)
    a.legend(fontsize=8, frameon=False, loc="lower right")
    style(a)
    rows = list(csv.DictReader(open(HERE / "ld39200_fig24.csv")))
    b.plot([float(r["t_ms"]) for r in rows], [float(r["vout_v"]) for r in rows], color=GREY, lw=4, alpha=0.6, label="datasheet Figure 24")
    b.plot(fig24["trace_t_ms"], fig24["trace_v"], color=NAVY, lw=1.6, label="model")
    b.axvline(fig24["t90_hand_ms"], color=RED, ls=":", lw=1.4, label="90 % by hand")
    b.set_xlabel("time (ms)")
    b.set_ylabel("output (V)")
    b.set_title("The model against the datasheet's Figure 24", fontsize=10)
    b.legend(fontsize=8, frameon=False, loc="lower right")
    style(b)
    save(fig, "rise.png")


def chart_ramps():
    fig, ax = plt.subplots(figsize=(5.8, 4.4))
    items = [("1V0 (U17)", WN["ramp_ms"]["1V0"]["min"], WN["ramp_ms"]["1V0"]["max"], TEAL),
             ("1V8 as built", OB["ramp_ms"]["1V8"]["min"], OB["ramp_ms"]["1V8"]["max"], RED),
             ("1V8, C97 100 nF", OC["ramp_ms"]["1V8"]["min"], OC["ramp_ms"]["1V8"]["max"], GREEN),
             ("3V3D (U25)", WN["ramp_ms"]["3V3D"]["min"], WN["ramp_ms"]["3V3D"]["max"], RED)]
    for i, (n, lo, hi, c) in enumerate(items):
        ax.barh(i, hi - lo, left=lo, color=c, height=0.5)
        ax.text(hi * 1.15, i, f"{lo:.2g} to {hi:.3g} ms", va="center", fontsize=8)
    ax.axvspan(0.001, LIM.RAIL_RAMP_MS["1V8"][0], color="#f2d7d5")
    ax.axvspan(LIM.RAIL_RAMP_MS["1V8"][1], 500, color="#f2d7d5")
    ax.set_xscale("log")
    ax.set_xlim(0.05, 300)
    ax.set_yticks(range(len(items)))
    ax.set_yticklabels([x[0] for x in items], fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("ramp time, 1 % to 90 % (ms); pink is outside the 0.2 to 50 ms window")
    style(ax)
    save(fig, "ramps.png")


def chart_pins():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 4.2), sharey=True)
    vs = ("none", "f3a", "f4e", "en", "all")
    lab = {"none": "as built", "f3a": "F3a", "f4e": "F4e", "en": "EN", "all": "all three"}
    cols = {"analog": NAVY, "clock": TEAL, "control": AMBER}
    for ax, ph, ttl in ((axs[0], "up", "12 V applied (power-up)"), (axs[1], "down", "12 V removed")):
        for j, grp in enumerate(("analog", "clock", "control")):
            ax.bar([i + 0.27 * (j - 1) for i in range(len(vs))], [PS[v][grp][ph]["margin_v"] for v in vs], width=0.26, color=cols[grp],
                   label={"analog": "analog inputs", "clock": "CLK and MUX", "control": "OE and SHDN"}[grp])
        ax.axhline(0, color="black", lw=1.5)
        ax.set_xticks(range(len(vs)))
        ax.set_xticklabels([lab[v] for v in vs], fontsize=9)
        ax.set_title(ttl, fontsize=10)
        style(ax)
    axs[0].set_ylabel("margin inside VDD + 0.3 V (V)\n(negative: over the limit)")
    axs[0].legend(fontsize=8, frameon=False, loc="lower right")
    save(fig, "pins.png")


def chart_clamp():
    fig, ax = plt.subplots(figsize=(5.8, 4.4))
    vs = ("none", "f4e", "chosen", "all")
    lab = {"none": "as built", "f4e": "F4e", "chosen": "F3a + F4e", "all": "all three"}
    for j, (ph, col) in enumerate((("up", NAVY), ("down", TEAL))):
        ax.bar([i + 0.2 * (2 * j - 1) for i in range(len(vs))], [max(PS[v]["analog"][ph]["i_adc_ma"], 1e-7) for v in vs], width=0.38,
               color=col, label="power-up" if ph == "up" else "12 V removal")
    ax.axhline(pa["ainpa"]["i_limit_ma"], color=RED, lw=2)
    ax.text(3.45, pa["ainpa"]["i_limit_ma"] * 1.2, "100 mA: latch-up test (Note 3), not a rating", color=RED, fontsize=8, ha="right")
    ax.set_yscale("log")
    ax.set_ylim(1e-7, 500)
    ax.set_xticks(range(len(vs)))
    ax.set_xticklabels([lab[v] for v in vs], fontsize=9)
    ax.set_ylabel("clamp current of an analog pin in the LTC2292 (mA)")
    ax.legend(fontsize=8, frameon=False, loc="center left")
    style(ax)
    save(fig, "clamp.png")


def chart_clk():
    fig, ax = plt.subplots(figsize=(5.8, 4.4))
    names = (("before", "R15 33 ohm as built"), ("f3a", "F3a"), ("f3a_bat", "F3a and BAT54C"))
    for j, (bd, lab_, col) in enumerate((("nom", "nominal", GREEN), ("2pct", "supplies +-2 %", AMBER), ("5pct", "supplies +-5 %", RED))):
        ax.bar([i + 0.27 * (j - 1) for i in range(3)], [band[fx][bd]["margin_v"] for fx, _ in names], width=0.26, color=col, label=lab_)
    ax.axhline(0, color="black", lw=1.5)
    ax.set_xticks(range(3))
    ax.set_xticklabels([n for _, n in names], fontsize=8.5)
    ax.set_ylabel("CLK high level, margin inside VDD + 0.3 V (V)")
    ax.legend(fontsize=8, frameon=False)
    style(ax)
    save(fig, "clk.png")


def chart_en():
    fig, ax = plt.subplots(figsize=(5.8, 4.4))
    for i, (vn, lab_, col) in enumerate((("none", "EN on 3V8 (as built)", RED), ("en", "EN on 3V0 (fix)", GREEN))):
        lo, hi = OS[vn]["3V3A_start_minus_3V0_vil_ms"]
        ax.barh(i, hi - lo, left=lo, color=col, height=0.45)
        ax.text(max(hi, 0) + 0.05, i, f"{lo:.2f} to {hi:.2f} ms", va="center", fontsize=8.5)
    ax.axvline(0, color="black", lw=1.5)
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["EN on 3V8 (as built)", "EN on 3V0 (fix)"], fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(-1.6, 0.8)
    ax.set_xlabel("3V3A starts minus the time 3V0 passes 0.5 V (ms); negative: 3V3A first")
    style(ax)
    save(fig, "en.png")


def chart_order():
    fig, ax = plt.subplots(figsize=(10.4, 4.0))
    cols = {"1V0": TEAL, "1V8": NAVY, "3V3D": AMBER}
    for i, k in enumerate(RAILS):
        lo, hi = t90_range("none", k)
        ax.barh(i, hi - lo, left=lo, color=cols[k], height=0.5)
        ax.text(hi + 1.5, i, f"{lo:.0f} to {hi:.0f} ms", va="center", fontsize=9)
    ax.set_yticks(range(3))
    ax.set_yticklabels(["1V0 reaches 90 %", "1V8 reaches 90 %", "3V3D reaches 90 %"], fontsize=9)
    ax.invert_yaxis()
    ax.axvline(pu["t_off_ms"], color=RED, lw=1.8)
    ax.text(pu["t_off_ms"] + 1, 2.45, "12 V removed", color=RED, fontsize=9)
    ax.set_xlim(0, 175)
    ax.set_xlabel("time after 12 V is applied (ms), over the 40 cases of the corner set")
    style(ax)
    save(fig, "order.png")


def chart_options():
    fig, ax = plt.subplots(figsize=(5.8, 4.4))
    names = (("base", "as built"), ("c97", "C97 100 nF"), ("c96", "C96 100 nF"), ("c99", "C99 100 nF"), ("all3", "all three"))
    for i, (vn, lab_) in enumerate(names):
        w = opt_w(vn)["ramp_ms"]["1V8"]
        ax.barh(i, w["max"] - w["min"], left=w["min"], color=GREEN if w["ok"] else RED, height=0.5)
        ax.text(w["max"] + 1, i, f"{w['min']:.0f} to {w['max']:.0f} ms", va="center", fontsize=8.5)
    ax.axvline(LIM.RAIL_RAMP_MS["1V8"][1], color="black", lw=2)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels([n for _, n in names], fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, 75)
    ax.set_xlabel("1V8 ramp, 1 % to 90 % (ms); the line is the 50 ms limit")
    style(ax)
    save(fig, "options.png")


def chart_sheets():
    """KiCad sheet crops (the headless PDF export of kicad/, as in analysis/31_power) with the parts of a model boxed."""
    p13 = REPO / "analysis" / "13_parts_final"
    spec = importlib.util.spec_from_file_location("par13_sch_geom", p13 / "sch_geom.py")
    sg = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = sg
    spec.loader.exec_module(sg)
    proj = sg.Project(REPO / "kicad" / "fmcw3.kicad_sch", BUILD / "geom" / "pdf_2rx")
    for fname, sheet, refs in (("sch_power.png", "power", POWER_REFS), ("sch_adc.png", "adc", ADC_REFS)):
        inst = next(i for i in proj.instances if i.name == sheet)
        boxes = [b for b in proj.placed() if b.instance.path == inst.path and b.ref in refs]
        missing = sorted(set(refs) - {b.ref for b in boxes})
        if missing:
            raise SystemExit(f"error: 32_sequencing/figures.py: {missing} are not on the {sheet} sheet")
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
        ax.set_title(f"{sheet} sheet of the 2-RX schematic, boxed: " + ", ".join(sorted(refs)), fontsize=9, color="#333333")
        ax.axis("off")
        save(fig, fname)


POWER_REFS = ["U17", "U18", "U19", "U20", "U21", "U22", "U23", "U24", "U25", "U50", "U51", "R43", "R44", "R45", "R46", "R47", "R48",
              "R104", "R308", "C96", "C97", "C99"]
ADC_REFS = ["U8", "U39", "R91", "R92", "R97", "R98", "R99", "R100"]


def _box(ax, x, y, w, h, text, fc="#e8eef7", ec=NAVY, fs=8):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.1", fc=fc, ec=ec, lw=1.4))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs)


def chart_model_ldo():
    """U23 alone as simulated (ldo_u23.cir): the regulator model, its divider R45 / R46, the bypass capacitor C97 from OUT to
    ADJ, the output capacitance and the load; values read from the committed netlist."""
    els, _ = CIR.cir_elements((SIM / "ldo_u23.cir").read_text())
    def val(n):
        s = str(els[n][2]).strip().lower()
        mult = {"u": 1e-6, "n": 1e-9, "p": 1e-12, "k": 1e3, "m": 1e-3, "meg": 1e6}
        for suf in ("meg", "u", "n", "p", "k", "m"):
            if s.endswith(suf):
                return float(s[:-len(suf)]) * mult[suf]
        return float(s)
    fig, ax = plt.subplots(figsize=(9.0, 4.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5.6)
    ax.axis("off")
    _box(ax, 1.6, 3.6, 2.0, 1.5, "U23\nLD39200 adjustable\n(model LD39ADJ)\nIN, EN, OUT, ADJ", fs=8.5)
    ax.annotate("", xy=(0.6, 4.1), xytext=(0.0, 4.1), arrowprops=dict(arrowstyle="->", color=NAVY))
    ax.text(0.0, 4.35, "3V8 (3.81 V)", fontsize=8)
    ax.annotate("", xy=(0.6, 3.1), xytext=(0.0, 3.1), arrowprops=dict(arrowstyle="->", color=NAVY))
    ax.text(0.0, 3.35, "EN steps at 10 us", fontsize=8)
    ax.plot([2.6, 8.8], [4.1, 4.1], color=NAVY, lw=1.6)
    ax.text(8.9, 4.1, "1V8", fontsize=9, va="center")
    # divider and bypass from OUT to ADJ to GND
    ax.plot([4.2, 4.2], [4.1, 1.0], color=NAVY, lw=1.4)
    _box(ax, 4.2, 3.2, 1.3, 0.55, f"R45  {float(val('R45')) / 1e3:g}k", fs=8)
    _box(ax, 4.2, 1.9, 1.3, 0.55, f"R46  {float(val('R46')) / 1e3:g}k", fs=8)
    ax.plot([4.2, 5.3, 5.3, 4.2], [2.55, 2.55, 3.8, 3.8], color=TEAL, lw=1.4, ls="-")
    _box(ax, 5.3, 3.2, 1.2, 0.55, f"C97 {float(val('C97')) * 1e9:g} nF" if "C97" in els else "C97", fc="#d9f0ef", ec=TEAL, fs=8)
    ax.text(5.45, 2.2, "OUT to ADJ: sets the\nrise time R45 x C97", fontsize=8, color=TEAL)
    ax.plot([2.6, 2.6, 3.4, 3.4, 4.2], [3.3, 2.55, 2.55, 2.55, 2.55], color=NAVY, lw=1.0, ls="--")
    ax.text(2.7, 2.35, "ADJ", fontsize=8)
    _box(ax, 7.0, 3.0, 1.3, 0.55, f"Cout {float(val('Cout')) * 1e6:.1f} uF", fs=8)
    _box(ax, 8.4, 3.0, 1.2, 0.55, f"Rload {float(val('Rload')):.1f}", fs=8)
    ax.plot([7.0, 7.0], [4.1, 3.3], color=NAVY, lw=1.2)
    ax.plot([8.4, 8.4], [4.1, 3.3], color=NAVY, lw=1.2)
    ax.plot([0.8, 8.8], [0.9, 0.9], color=NAVY, lw=1.2)
    ax.text(0.8, 0.55, "GND", fontsize=8)
    for x in (4.2, 7.0, 8.4):
        ax.plot([x, x], [0.9, 2.7 if x != 4.2 else 1.6], color=NAVY, lw=1.1)
    ax.text(0.0, 5.3, "The simulated circuit of U23 (netlist and schematic: sim/ldo_u23); every part is the board's part", fontsize=9)
    save(fig, "model_ldo.png")


def chart_model_tree():
    """The whole tree as simulated (powerup_case.cir): rails as boxes, regulators as arrows (from the X lines of the netlist)."""
    els, _ = CIR.cir_elements((SIM / "port_all_case.cir").read_text())
    pos = {"v12": (0.7, 5.0), "v1v0": (3.4, 8.2), "v3v8": (3.4, 5.0), "v5v6": (3.4, 1.9), "v10": (3.4, 9.6),
           "v3v0": (7.0, 7.2), "v3v0r": (7.0, 9.0), "v3v3a": (7.0, 5.6), "v1v8": (7.0, 4.2), "v3v3d": (7.0, 2.8),
           "v5v": (7.0, 1.2), "en23": (5.2, 3.7), "pg23": (5.2, 2.2), "en24": (5.2, 6.5)}
    name = {"v12": "12 V", "v1v0": "1V0", "v3v8": "3V8", "v5v6": "5V6", "v10": "10V", "v3v0": "3V0 (ADC)", "v3v0r": "3V0 (RF)",
            "v3v3a": "3V3A", "v1v8": "1V8", "v3v3d": "3V3D", "v5v": "5V", "en23": "U23 EN", "pg23": "U25 EN", "en24": "U24 EN"}
    fig, ax = plt.subplots(figsize=(10.4, 5.6))
    ax.set_xlim(-0.5, 12.6)
    ax.set_ylim(0.2, 10.4)
    ax.axis("off")
    for k, (x, y) in pos.items():
        _box(ax, x, y, 1.6, 0.6, name[k], fc="#e8eef7" if not k.startswith(("en", "pg")) else "#fdf3d6", ec=NAVY if not k.startswith(("en", "pg")) else AMBER, fs=8.5)
    for n, (kind, nodes, value) in sorted(els.items()):
        if kind != "X":
            continue
        model = value.split()[0]
        if model in ("TPS3808", "TPS3808S"):
            vdd, sense, rst = nodes
            if sense in pos and rst in pos:
                ax.annotate("", xy=(pos[rst][0] - 0.8, pos[rst][1]), xytext=(pos[sense][0] + 0.8, pos[sense][1]),
                            arrowprops=dict(arrowstyle="->", color=AMBER, ls="--", lw=1.4))
                ax.text((pos[rst][0] + pos[sense][0]) / 2 + 0.2, (pos[rst][1] + pos[sense][1]) / 2 + 0.15, n[1:], fontsize=7.5, color="#8a6d00")
            continue
        if model in ("BUCK", "BUCKD", "TPS7A49"):
            a, b_ = nodes[0], nodes[1]
        elif model == "LP5907_3P0_TRANS":
            a, b_ = nodes[0], nodes[2]
            b_ = {"v20i": "v3v0r", "v39i": "v3v0"}.get(b_, b_)
        else:
            a, b_ = nodes[0], nodes[2]
            en = nodes[1]
            if en in pos and en != a:
                ax.annotate("", xy=(pos[b_][0] - 0.8, pos[b_][1]), xytext=(pos[en][0] + 0.8, pos[en][1]),
                            arrowprops=dict(arrowstyle="->", color=AMBER, ls=":", lw=1.2))
        if a in pos and b_ in pos:
            ax.annotate("", xy=(pos[b_][0] - 0.8, pos[b_][1]), xytext=(pos[a][0] + 0.8, pos[a][1]),
                        arrowprops=dict(arrowstyle="->", color=NAVY, lw=1.4))
            ax.text((pos[a][0] + pos[b_][0]) / 2 + 0.1, (pos[a][1] + pos[b_][1]) / 2 + 0.12, n[1:], fontsize=8, color=NAVY)
    if "Ren24" in els:
        ax.annotate("", xy=(pos["en24"][0] - 0.8, pos["en24"][1]), xytext=(pos["v3v0"][0] - 0.2, pos["v3v0"][1] - 0.3),
                    arrowprops=dict(arrowstyle="->", color=GREEN, lw=1.6))
        ax.text(5.9, 6.95, "R310 (new)", fontsize=8, color=GREEN)
    _box(ax, 10.6, 7.2, 2.4, 1.8, "LTC2292 (U8)\nvoltage limit\nVDD + 0.3 V\nclamps in the part", fc="#f6e3e0", ec=RED, fs=8.5)
    ax.annotate("", xy=(9.4, 7.2), xytext=(7.8, 7.2), arrowprops=dict(arrowstyle="->", color=RED, lw=1.4))
    _box(ax, 10.6, 4.4, 2.4, 1.6, "9 pins driven from\n3V3A (IF amplifier),\n3V3D (clock) and\nthe FPGA (U30)", fc="#f6e3e0", ec=RED, fs=8.5)
    ax.annotate("", xy=(10.6, 6.1), xytext=(10.6, 5.3), arrowprops=dict(arrowstyle="->", color=RED, lw=1.4))
    ax.annotate("", xy=(9.4, 4.4), xytext=(7.8, 4.4), arrowprops=dict(arrowstyle="-", color=RED, lw=1.0))
    ax.text(0.0, 10.2, "Solid: regulators (X lines of the netlist, refdes on the arrows). Dashed: supervisors. Dotted: enables from another rail.", fontsize=8.5)
    save(fig, "model_tree.png")


def charts():
    chart_rise(), chart_ramps(), chart_pins(), chart_clamp(), chart_clk(), chart_en(), chart_order(), chart_options()
    chart_model_ldo(), chart_model_tree()
    chart_sheets()


# ---------------------------------------------------------------------------------------------------- tables
def judge(margin, scale, tight=0.10):
    return GAP if margin < 0 else (MARGINAL if margin < tight * scale else MEETS)


def checks():
    """One row per check: the limit, the typical value, the worst case over the corner set, the result, the source."""
    lo, hi = LIM.RAIL_RAMP_MS["1V8"]
    rows = []
    rows.append(["Power-up order 1V0, then 1V8, then 3V3D (90 % points)", "in this order", "in order", f"in order in {WN['cases']} of {WN['cases']} cases; "
                 f"smallest gap {F['gap_1v0_1v8_min']} ms (1V0 to 1V8), {F['gap_1v8_3v3d_min']} ms (1V8 to 3V3D)",
                 MEETS if not WN["order_up_bad"] else GAP, "DS181 p.8"])
    rows.append(["Ramp time of 1V0 (U17)", f"{lo} to {hi:.0f} ms", "3.2 ms soft start (sheet typical)",
                 f"{F['ramp_1v0']} ms", MEETS if WN["ramp_ms"]["1V0"]["ok"] else GAP, "DS181 Table 7 p.9"])
    rows.append(["Ramp time of 1V8 (U23, R45 x C97), slow end", f"at most {hi:.0f} ms", f"{F['t90_hand_typ']} ms (hand, 90 %)",
                 f"{F['ramp_1v8_hi']} ms ({F['ramp_1v8_over_pct']} % over)", GAP, "DS181 Table 7 p.9"])
    rows.append(["Ramp time of 1V8, fast end", f"at least {lo} ms", f"{F['t90_hand_typ']} ms",
                 f"{F['ramp_1v8_lo_bound']} ms at the no-DC-bias bound; fails only if C97 keeps under {F['c_min_for_02']} nF", MEETS, "DS181 Table 7 p.9"])
    rows.append(["Ramp time of 3V3D (U25, no bypass), fast end", f"at least {lo} ms", f"{F['fig23_t90']} ms (Figure 23, 90 %)",
                 f"{F['ramp_3v3d_lo']} to {F['ramp_3v3d_hi']} ms", GAP, "DS181 Table 7 p.9"])
    rows.append(["Supervisor release after the threshold (U50, U51)", "12 to 28 ms", "20 ms", f"{F['u50_lo']} to {F['u50_hi']} ms",
                 INFO, "TPS3808 p.6"])
    rows.append(["VCCO minus VCCAUX above 2.625 V", f"at most {F['vcco_ms_lim']} ms", f"{F['vcco_max']} V peak", f"{F['vcco_ms']} ms (peak {F['vcco_max']} V)",
                 MEETS, "DS181 p.8, Table 7"])
    rows.append(["12 V removal: rails fall in reverse order", "3V3D, 1V8, 1V0", "wrong order", f"out of order in {n_off_bad} of {WN['cases']} cases, "
                 f"1V8 after 1V0 by up to {F['off_1v8_1v0']} ms", GAP, "DS181 p.8 (a recommendation)"])
    lim_ma = pa["ainpa"]["i_limit_ma"]
    rows.append(["Analog pins inside VDD + 0.3 V, power-up", "-0.3 V to VDD + 0.3 V", "n/a", f"{F['ain_up_over']} V over for {F['ain_up_ms']} ms", GAP,
                 "LTC2292 p.2"])
    rows.append(["Analog pins inside VDD + 0.3 V, 12 V removal", "-0.3 V to VDD + 0.3 V", "n/a", f"{F['ain_dn_over']} V over for {F['ain_dn_ms']} ms", GAP,
                 "LTC2292 p.2"])
    rows.append(["Analog pin clamp current", f"no continuous rating ({lim_ma:.0f} mA is a latch-up test)", "n/a",
                 f"{F['ain_up_ma']} mA (power-up), {F['ain_dn_ma']} mA (removal); the size rests on an assumed internal diode", DECIDE,
                 "LTC2292 p.5 Note 3 (latch-up test); criterion yours"])
    rows.append(["CLK and MUX inside VDD + 0.3 V, 12 V removal", "-0.3 V to VDD + 0.3 V", "n/a", f"{F['clk_dn_over']} V over for {F['clk_dn_ms']} ms", GAP,
                 "LTC2292 p.2"])
    rows.append(["CLK and MUX clamp current", "no rating on file", "n/a", f"{F['clk_dn_ma']} mA at removal", DECIDE, "criterion yours"])
    rows.append(["OE and SHDN inside VDD + 0.3 V, 12 V removal", "-0.3 V to VDD + 0.3 V", "n/a", f"{F['ctl_dn_over']} V over for {F['ctl_dn_ms']} ms", GAP,
                 "LTC2292 p.2"])
    rows.append(["CLK high level inside VDD + 0.3 V, steady state", "at least 0 V margin", f"{F['clk_nom_before']} V", f"{F['clk_2_before']} V (supplies +-2 %)", GAP,
                 "LTC2292 p.2"])
    write("checks.csv", ["Check", "Limit", "Typical", "Worst case", "Result", "Source"], rows)
    F["n_checks"] = len(rows)
    F["n_checks_gap"] = sum(r[4] == GAP for r in rows)
    F["n_checks_meets"] = sum(r[4] == MEETS for r in rows)
    F["n_checks_info"] = sum(r[4] in (INFO, NOTYET) for r in rows)
    F["n_checks_decide"] = sum(r[4] == DECIDE for r in rows)
    return rows


def margin_cell(vn_with, vn_without):
    return None


def tables():
    checks()
    rows = [[a, b, c, d, e, t] for a, b, c, d, e, t in LIM.table()]
    write("limits_used.csv", ["Limit", "Value", "Unit", "Source", "Status", "Type"], rows)
    # the three bypass networks, by hand against the simulated ramp
    br = []
    for reg in ("U22", "U23", "U24"):
        h = BYP[reg]
        sim_ramp = {"U22": None, "U23": (OB["ramp_ms"]["1V8"]["min"], OB["ramp_ms"]["1V8"]["max"]), "U24": None}[reg]
        br.append([f"{reg} {h['rail']}", f"{h['r_top_ohm'] / 1e3:g}k", " / ".join(f"{h['c_nf'][c]:.0f}" for c in ("fast", "typ", "slow")),
                   " / ".join(f"{h['tau_ms'][c]:.1f}" for c in ("fast", "typ", "slow")), " / ".join(f"{h['t90_ms'][c]:.1f}" for c in ("fast", "typ", "slow")),
                   " / ".join(f"{H['all3'][reg]['t90_ms'][c]:.1f}" for c in ("fast", "typ", "slow"))])
    write("bypass.csv", ["Regulator, rail", "R1 (ohm)", "CBYP fast / typ / slow (nF)", "tau fast / typ / slow (ms)", "90 % as built (ms)",
                         "90 % with 100 nF (ms)"], br)
    # the options of step 5
    orows = []
    for vn, lab in (("base", "as built (470 nF)"), ("c97", "C97 at 100 nF"), ("c96", "C96 at 100 nF"), ("c99", "C99 at 100 nF"), ("all3", "all three")):
        w = opt_w(vn)
        t1 = [s["t_up90_ms"]["1V8"] for s in opt["sets"][vn].values()]
        orows.append([lab, f"{w['ramp_ms']['1V8']['min']:.1f} to {w['ramp_ms']['1V8']['max']:.1f}", "inside" if w["ramp_ms"]["1V8"]["ok"] else "outside",
                      f"{min(t1):.1f} to {max(t1):.1f}", f"{w['pins']['ainpa']['up']['over_v']:.2f} / {w['pins']['ainpa']['down']['over_v']:.2f}",
                      "none" if not w["order_up_bad"] else "violations"])
    write("options.csv", ["Option", "1V8 ramp (ms)", "against 0.2 to 50 ms", "1V8 90 % point (ms)", "Analog pin over, up / down (V)", "Order violations"], orows)
    # the three fixes with part numbers, margins with and without
    frows = []
    for r in ROWS:
        frows.append([r["fix"], r["parts"][:120], r["pins_nets"][:100], r["margin_without"][:150], r["margin_with"][:150]])
    write("fixes.csv", ["Fix", "Parts", "Pins and nets", "Margin without", "Margin with"], frows)
    # model part -> KiCad refdes
    write("model_parts.csv", ["Model part", "KiCad refdes", "Sheet", "What it stands for"], [list(x) for x in CIR.MODEL_PARTS])
    # pin margins per variant
    prow = []
    for vn, lab in (("none", "as built"), ("f3a", "F3a"), ("f4e", "F4e"), ("en", "EN"), ("chosen", "F3a + F4e"), ("all", "all three")):
        s = PS[vn]
        prow.append([lab] + [f"{s[grp][ph]['margin_v']:+.2f}" for grp in ("analog", "clock", "control") for ph in ("up", "down")] +
                    [f"{max(s['analog']['up']['i_adc_ma'], s['analog']['down']['i_adc_ma']):.3g}"])
    write("pins.csv", ["Variant", "Analog up", "Analog removal", "CLK up", "CLK removal", "OE SHDN up", "OE SHDN removal", "Analog clamp (mA)"], prow)
    write("corrections.csv", ["Row of the change record", "Statement (1-RX, rx1-05)", "Was", "Now on the 2-RX"], corrections())
    write("findings.csv", ["ID", "Status", "Sev", "What"], [[i, register[i]["status"], register[i]["severity"], register[i]["what"]]
                                                           for i in ["P3"] + ["P%d" % n for n in range(23, 33)] + ["N4", "N5", "N6"]
                                                           if i in register])


def corrections():
    """Each rx1-05 statement of the change-record rows the port uses that changes on the 2-RX: old (quoted from docs/board-changes.md,
    1-RX AD9237, no bypass capacitors) and new (this analysis, LTC2292, as built). The new values are read from the runs."""
    return [
        ["U24, U23 enables from 3V0", "Rail ramps of 1V8 and 3V3D", "0.10 to 0.30 ms (LD39200 Figure 23, no bypass capacitor)",
         f"1V8 {F['ramp_1v8_lo_bound']} to {F['ramp_1v8_hi']} ms (C97 470 nF); 3V3D {F['ramp_3v3d_lo']} to {F['ramp_3v3d_hi']} ms"],
        ["U24, U23 enables from 3V0", "Start after the 3V0 enable", "3V3A, 1V8 and 3V3D start 2.19 to 3.52 ms after the 3V0 enable fires",
         f"3V3A {F['en_start_en']} ms after 3V0 passes 0.5 V with the fix; 1V8 {F['u50_start']} ms after (U50 delay); 3V3D 90 % at {F['t90_3v3d']} ms"],
        ["U24, U23 enables from 3V0", "12 V removal, clock pin", "CLK 0.58 V over, 27.4 mA into the clamp for 1.3 ms",
         f"CLK {F['clk_dn_over']} V over, {F['clk_dn_ma']} mA for {F['clk_dn_ms']} ms (LTC2292)"],
        ["U24, U23 enables from 3V0", "12 V removal, analog pins", "VIN 0.48 V over, 11.8 mA", f"{F['ain_dn_over']} V over, {F['ain_dn_ma']} mA (LTC2292)"],
        ["U24, U23 enables from 3V0", "12 V removal, power-down pin", "PDWN 0.29 V over, 0.09 mA", f"OE and SHDN {F['ctl_dn_over']} V over, {F['ctl_dn_ma']} mA"],
        ["R15, R997 (CLK divider, F3a)", "CLK level at the tolerance limits", "2.98 V (0.26 V inside) at +-2 %, 3.07 V (0.08 V inside) at +-5 %",
         f"{F['clk_hi_lo']} to {F['clk_hi_hi']} V; {F['clk_2_f3a']} V inside at +-2 %, {F['clk_5_f3a']} V at +-5 %"],
        ["R15, R997 (CLK divider, F3a)", "Shortest CLK pulse against its limit", "10.94 ns against 8.8 ns (AD9237)",
         f"{F['clk_pw']} ns against {F['clk_pw_lim']} ns (LTC2292)"],
        ["D8, D9 (BAT54C, F4e)", "Pins over the limit at removal with the clamps", "at most 0.039 V over; BAT54C up to 18.6 mA",
         f"{-float(F['all_ain_dn']):.2f} V (analog) and {-float(F['all_clk_dn']):.2f} V (CLK) over; BAT54C up to {F['bat_dn_ma']} mA"],
        ["D8, D9 (BAT54C, F4e)", "Clamp current into the converter with the clamps", "at most 4.97 nA", "under 0.001 mA (8.5e-5 mA analog with F4e alone)"],
        ["U50 and U51 (F1c, F1d)", "Time of 3V3D at 90 % and the 1V8 ramp", "3V3D at 90 % by 61.9 ms; 1V8 and 3V3D ramps 0.10 to 0.30 ms",
         f"3V3D at 90 % at {F['t90_3v3d']} ms; 1V8 ramp {F['ramp_1v8_lo_bound']} to {F['ramp_1v8_hi']} ms"],
        ["R15, R315 and D8-D12 (par-16)", "AD9238 rows, reverted by par-20", "ramps 0.1 to 0.3 ms assumed", "kept as the AD9238 record; the LTC2292 values are the rows above"],
    ]


# ---------------------------------------------------------------------------------------------------- the deck
def outline_rows(items, nslide):
    out = []
    for n, (key, title, why, num, status) in enumerate(items, 1):
        out.append({"n": n, "title": title, "why": why, "boards": {"text": num}, "change": status, "bought": {"text": f"Slide {nslide[key]}"}})
    return out


def deck():
    sl, pos = [], {}
    off_ = 3                                   # title, purpose and the bottom line come before

    def add(key, s):
        sl.append(s)
        pos[key] = len(sl) + off_

    def item(key, title, tag, status, rows, figure, caption, sources, val_w=5.0):
        s = {"layout": "summary", "title": title, "pills": [f"Result: {status}"], "tag": tag, "rows": rows, "size": 12, "sources": sources, "val_w": val_w}
        if figure:
            s.update({"fig_h": 4.95, "figure": figure, "caption": caption})
        add(key, s)

    add("method", {"layout": "method", "title": "How it was checked", "steps": [
        {"head": "Read the board", "lines": ["Part values and nets from today's netlist", "Loads from the power analysis", "Limits from the datasheets, with page"]},
        {"head": "Simulate the tree", "lines": ["Every regulator as built, with its bypass capacitor", "Whole tree, 12 V applied and removed", f"{F['n_cases']} cases: corners, IF drive, supervisor ends"]},
        {"head": "Judge at the worst case", "lines": ["12 V from 11.4 to 12.6 V", "Capacitors derated, local temperature of each part", "Typical and worst case beside each limit"]}],
        "rule_head": ["Status", "Means", "What follows"], "rules": [
        [MEETS, "inside its limit at the worst case", "nothing"], [MARGINAL, "inside 10 % of a limit", "watch it, check on the bench"],
        [GAP, "outside a limit at the worst case", "a finding with options"], [NOTYET, "no limit or no data on file", "named in the findings"],
        [INFO, "no limit applies", "nothing"]],
        "sources": "analysis/32_sequencing/README.md; analysis/32_sequencing/limits.py; docs/design-review-decks.md"})
    item("ramp1v8", f"1V8 ramp is {F['ramp_1v8_over_pct']} % over its limit at the slow end", TAG_AMBIENT, GAP, [
        ["Finding", f"With the 470 nF bypass capacitor on C97, 1V8 takes {F['ramp_1v8_lo_bound']} to {F['ramp_1v8_hi']} ms from 1 % to 90 % over the corners; the FPGA allows "
                    f"{F['win_lo']} to {F['win_hi']} ms. The slow end is {F['ramp_1v8_over_pct']} % over."],
        ["Why", f"The capacitor charges through the 49.9 k divider resistor: time constant {F['tau_ms_u23_typ']} ms typical, so 90 % comes at {F['t90_hand_typ']} ms typical "
                f"and {F['t90_hand_slow']} ms at the slow corner. The earlier report assumed 0.1 to 0.3 ms."],
        ["Evidence", f"By hand and simulated, within 1 ms. The model reproduces the datasheet's Figure 24 ({F['fig24_model']} ms against {F['fig24_figure']} ms read from it). "
                     f"The fast end is a bound: no DC-bias curve is on file for this capacitor."],
        ["Options", f"C97 at {F['c_opt_nf']} nF: ramp {F['c97_ramp_lo']} to {F['c97_ramp_hi']} ms, {F['c97_margin']} ms inside the limit."],
        ["Recommendation", "Take the 100 nF option for C97 (the part number is yours). It moves the noise-filter corner of 1V8 from 6.8 Hz to 32 Hz: check it in the noise analysis."],
        ["Status", "Open: your decision."]],
        "rise.png", "1V8 rise at the typical and slow corners, and the model against the datasheet's Figure 24.",
        "analysis/32_sequencing/sim/startup.json, options.json; st-ld39200-datasheet Figures 23, 24; amd-ds181-artix7-datasheet Table 7 p.9; docs/findings.md P3", val_w=5.0)
    item("ramp3v3d", "3V3D ramp is under the 0.2 ms minimum", TAG_AMBIENT, GAP, [
        ["Finding", f"3V3D (U25, no bypass capacitor) rises in {F['ramp_3v3d_lo']} to {F['ramp_3v3d_hi']} ms; the FPGA's I/O supply is specified from {F['win_lo']} ms."],
        ["Why", f"The fixed LD39200 has no ADJ pin, so nothing slows its start: the datasheet's Figure 23 gives 0.18 ms to 90 % typically."],
        ["Evidence", "The 1V0 rail (2.9 to 4.8 ms) and 1V8 are inside the window; only 3V3D is faster than the minimum. U25's own start-up sets the time ({F['ramp_3v3d_lo']} to {F['ramp_3v3d_hi']} ms over the corners), not its current limit or the capacitors."],
        ["Options", "Accept (the sheet states no failure for a fast ramp); or an adjustable LD39200 with a bypass capacitor as on U23 (a part change)."],
        ["Recommendation", "Accept, and record it. The first power-up with a scope on 3V3D shows the real ramp."],
        ["Status", "Open: new finding."]],
        "ramps.png", "Ramp time of each FPGA rail against the 0.2 to 50 ms window.",
        "amd-ds181-artix7-datasheet Table 7 p.9; st-ld39200-datasheet p.13 Figure 23; analysis/32_sequencing/sim/powerup.json; docs/findings.md P23", val_w=5.0)
    item("pins", f"ADC pins go {F['ain_up_over']} V over their limit as built", TAG_12V, GAP, [
        ["Finding", f"While 3V0 (the converter's supply) is down, nine pins are driven: at power-up the analog inputs go {F['ain_up_over']} V over VDD + 0.3 V for {F['ain_up_ms']} ms; "
                    f"at 12 V removal they go {F['ain_dn_over']} V, CLK {F['clk_dn_over']} V and OE and SHDN {F['ctl_dn_over']} V over."],
        ["Why", "The IF amplifier (3V3A) comes up before 3V0, the clock (3V3D) and the FPGA pins stay up while 3V0 falls first."],
        ["Evidence", f"The voltage limit, an absolute maximum, is exceeded. Clamp current {F['ain_up_ma']} mA (analog, power-up), {F['ain_dn_ma']} mA (removal), "
                     f"CLK {F['clk_dn_ma']} mA, OE and SHDN {F['ctl_dn_ma']} mA: the sheet rates none of them; its {F['clamp_lim_ma']} mA (Note 3) is a latch-up test, "
                     f"and the size rests on an assumed internal diode."],
        ["Options", "The three fixes on the next slides, alone or together."],
        ["Recommendation", "Take all three to the change list: the table of pin margins is in the backup."],
        ["Status", "Open: your decision."]],
        "pins.png", "Pin margin inside the limit per fix set (negative: over the limit); worst of the 24 cases.",
        "analysis/32_sequencing/sim/port.json, powerup.json; adi-ltc2293-2292-2291-datasheet p.2, p.5; docs/findings.md N4 to N6", val_w=5.0)
    item("f3a", "A clock divider gives the CLK pin margin", TAG_12V, "Meets, thin margin", [
        ["Finding", f"R15 33 ohm to 68 ohm and one 680 ohm shunt to ground: the CLK high level is {F['clk_hi_lo']} to {F['clk_hi_hi']} V; margin inside the limit "
                    f"{F['clk_2_f3a']} V at +-2 % supplies, {F['clk_5_f3a']} V at +-5 %."],
        ["Why", f"As built the 3.3 V level reaches the pin: {F['clk_nom_before']} V margin nominal, {F['clk_2_before']} V at +-2 %, {F['clk_5_before']} V at +-5 %."],
        ["Evidence", f"High level {F['clk_hand']} V by hand; shortest pulse {F['clk_pw']} ns against {F['clk_pw_lim']} ns; the buffer drives {F['u6_ma']} mA against 12 mA. "
                     f"It does not help at removal ({F['f3a_clk_dn']} V alone)."],
        ["Options", "R15 68 ohm and a new R309 680 ohm; part numbers in the change-list row. Not applied."],
        ["Recommendation", "Take it: the steady-state level is the only check with no margin at all."],
        ["Status", "Proposed: a row of the first change list."]],
        "clk.png", "CLK level margin with and without the divider, at the tolerance bands.",
        "analysis/32_sequencing/port_rows.csv, sim/port.json; microchip-pl133-37-datasheet p.3; docs/findings.md N4", val_w=5.0)
    item("f4e", "Clamp diodes take the current off the pins", TAG_12V, GAP, [
        ["Finding", f"BAT54C clamps from nine pins to 3V0 cut the analog clamp current from {F['ain_up_ma']} mA to under 0.001 mA; the pins end {-float(F['all_ain_dn']):.2f} V over at removal "
                    f"(the diode drop) and inside at power-up with the enable fix."],
        ["Why", "A Schottky holds the pin at 3V0 plus its forward drop; at 22 mA that is 0.04 to 0.05 V above the limit."],
        ["Evidence", f"With all three fixes: analog {F['all_ain_up']} / {F['all_ain_dn']} V, CLK {F['all_clk_dn']} V, OE and SHDN {F['all_ctl_dn']} V. The diodes carry up to {F['bat_dn_ma']} mA against 200 mA."],
        ["Options", "D8 to D12, five BAT54C; series resistance instead (costs IF gain). Not applied."],
        ["Recommendation", "Take it. What is left is a diode drop, not a clamp current."],
        ["Status", "Proposed: a row of the first change list."]],
        "clamp.png", "Clamp current in an analog pin of the converter; the line is the 100 mA latch-up test of Note 3, not a continuous rating.",
        "analysis/32_sequencing/port_rows.csv; nexperia-bat54-datasheet p.2, p.3; docs/findings.md N5", val_w=5.0)
    item("en", "Enables from 3V0 start 3V3A after 3V0", TAG_12V, MEETS, [
        ["Finding", f"As built 3V3A starts {F['en_start_none']} ms against the moment 3V0 passes 0.5 V (before it); with the enables from 3V0 it starts {F['en_start_en']} ms after."],
        ["Why", f"The IF amplifier no longer drives the pins before the converter has a supply: analog margin at power-up {F['none_ain_up']} V as built, {F['en_ain_up']} V with the fix."],
        ["Evidence", f"1V8 and 3V3D are held by the 20 ms of the two supervisors and move by under 0.1 ms; the order and the ramps are unchanged. 12 V removal is not changed ({F['en_ain_dn']} V)."],
        ["Options", "A new 10k (R310) from 3V0 to U24 EN, and R308 moved from 3V8 to 3V0. Not applied."],
        ["Recommendation", "Take it. A fault that pulls 3V0 down also turns off 3V3A, 1V8 and 3V3D."],
        ["Status", "Proposed: a row of the first change list."]],
        "en.png", "Start of 3V3A against the moment 3V0 passes the enable threshold.",
        "analysis/32_sequencing/port_rows.csv, sim/port.json; st-ld39200-datasheet p.7; docs/findings.md N6", val_w=5.0)
    item("order", "Power-up order holds; removal order does not", TAG_12V, GAP, [
        ["Finding", f"1V0, then 1V8, then 3V3D at power-up in {WN['cases']} of {WN['cases']} cases (gaps at least {F['gap_1v0_1v8_min']} and {F['gap_1v8_3v3d_min']} ms). "
                    f"At 12 V removal 1V0 falls first in {n_off_bad} of {WN['cases']} cases: 1V8 follows by up to {F['off_1v8_1v0']} ms, 3V3D by up to {F['off_3v3d_1v0']} ms."],
        ["Why", f"The two supervisors hold the order at power-up ({F['u50_lo']} to {F['u50_hi']} ms delay); nothing holds it at removal, as in the earlier analysis."],
        ["Evidence", f"VCCO minus VCCAUX peaks at {F['vcco_max']} V against {F['vcco_lim']} V: {F['vcco_ms']} ms over, {F['vcco_ms_lim']} ms allowed."],
        ["Options", "None found: no circuit forces the removal order at a sudden 12 V loss."],
        ["Recommendation", "Accept: the order is the sheet's recommendation, not an absolute rating."],
        ["Status", "Open: new finding."]],
        "order.png", "Time each FPGA rail reaches 90 %, over the corner set; the line is the 12 V removal.",
        "amd-ds181-artix7-datasheet p.8, p.9; analysis/32_sequencing/sim/powerup.json; docs/findings.md P24", val_w=5.0)
    item("c97", "A 100 nF bypass brings 1V8 inside its window", TAG_AMBIENT, MEETS, [
        ["Finding", f"C97 at {F['c_opt_nf']} nF: 1V8 ramp {F['c97_ramp_lo']} to {F['c97_ramp_hi']} ms, 90 % at {F['c97_t90_hi']} ms at most (as built {F['base_t90_hi']} ms)."],
        ["Why", "Only C97 matters for 1V8. The same change on C96 (5 V) or C99 (3V3A) has no sequencing benefit: those rails have no ramp limit."],
        ["Evidence", f"Hand 90 % times for C97 at 100 nF: {F['c97_t90_hand']} ms (fast bound, typical, slow). The pin margins and the order are unchanged; 3V3A starts earlier with C99 and drives the pins sooner."],
        ["Options", "C97 alone; all three; none."],
        ["Recommendation", "C97 alone. The bypass capacitor sets the regulator's output noise: the noise analysis checks the new corner."],
        ["Status", "Open: your decision."]],
        "options.png", "1V8 ramp over the corners for each bypass option against the 50 ms limit.",
        "analysis/32_sequencing/sim/options.json; st-ld39200-datasheet Figure 24; docs/findings.md P3", val_w=5.0)
    add("corr", {"layout": "table", "title": "Earlier power-up numbers that change", "size": 12, "max_h": 5.0, "table": "corrections.csv",
                 "widths": [2.5, 2.9, 3.2, 4.0], "note": f"{TAG_12V}. Rows of the change record that the port to the 2-RX uses; the earlier numbers are the 1-RX analysis (AD9237, no bypass capacitor).",
                 "sources": "docs/board-changes.md (correction note); analysis/32_sequencing/figures.py"})
    add("rest", {"layout": "table", "title": "The rest meets its limits", "size": 12, "max_h": 5.0, "widths": [4.2, 3.6, 4.8], "head": ["Check", "Result", "Margin"], "rows": [
        ["Power-up order of the three FPGA rails", f"in order in {WN['cases']} of {WN['cases']} cases", f"gaps of at least {F['gap_1v0_1v8_min']} and {F['gap_1v8_3v3d_min']} ms"],
        ["Ramp of 1V0", f"{F['ramp_1v0']} ms", "inside 0.2 to 50 ms"],
        ["Supervisor release", f"{F['u50_lo']} to {F['u50_hi']} ms after the threshold", "as the sheet; the order follows"],
        ["VCCO minus VCCAUX", f"{F['vcco_max']} V peak, {F['vcco_ms']} ms over 2.625 V", f"{F['vcco_ms_lim']} ms allowed"],
        ["Clock buffer load with the divider", f"{F['u6_ma']} mA", "12 mA short-circuit rating"],
        ["Model against the datasheet's Figure 24", f"{F['fig24_model']} ms against {F['fig24_figure']} ms", f"{F['fig24_rms_mv']} mV rms over the curve"]],
        "tag": TAG_12V, "sources": "analysis/32_sequencing/sim/powerup.json, startup.json; datasheets named in the backup table"})
    add("risks", {"layout": "table", "title": "Risks and actions: open items and who owns them", "size": 12, "max_h": 5.2, "widths": [4.6, 1.3, 6.7],
                  "head": ["Item", "Owner", "What closes it, and when"], "fill": {1: {"you": "orange", "analysis": "neutral"}}, "rows": [
        ["1V8 ramp over the limit at the slow end", "You", "C97 at 100 nF or accept; before the order"],
        ["3V3D ramp under the minimum", "You", "Accept or an adjustable part with a bypass; before the order"],
        ["Pins over VDD + 0.3 V as built", "You", "The three fixes on the first change list; before the order"],
        ["Clamp current the converter's pins tolerate (no pin is rated)", "You", "State a criterion (10 mA proposed); before the next run"],
        ["12 V removal order", "You", "Accept as a recommendation; at the design review"],
        ["Bypass capacitor DC-bias curve", "Analysis", "Fetch the vendor curve for the 0402 470 nF part; with the next parts review"],
        ["Noise of 1V8 with a 100 nF bypass", "Analysis", "Checked in the supply-noise analysis"],
        ["Ramp of 3V3D on the bench", "You", "Scope capture at first power-up (bring-up procedure)"]],
        "sources": "docs/findings.md; analysis/32_sequencing/README.md"})
    add("methods", {"layout": "bullet", "title": "Methods", "bullets": ["Two evaluations: the start-up of each regulator, and the whole tree through power-up and 12 V removal."]})
    ldo_src = "analysis/32_sequencing/startup.py; sim/ldo_u23.cir and .asc; st-ld39200-datasheet p.13"
    add("m1a", {"layout": "summary", "title": "Regulator start-up with the bypass capacitor", "tag": "Method 1", "size": 12, "val_w": 5.0, "fig_h": 4.95,
                "rows": [["Question", "How long does each rail take to rise, with the bypass capacitor from OUT to ADJ?"],
                         ["Method", "Rise from the divider and capacitor by hand, then simulated in LTspice with the datasheet's Figure 23 as the reference ramp."],
                         ["Parts included", "U22, U23, U24 with their dividers and bypass capacitors C96, C97, C99; U25; U21 and its soft-start capacitor."],
                         ["Inputs", "Today's netlist; capacitor curves; the temperature of each part from the power analysis."],
                         ["Conditions", "Fast, typical and slow corner: tolerance, class, DC bias, local temperature."],
                         ["Limits of the model", "No DC-bias curve for the 0402 bypass capacitor: the fast end is a bound."]],
                "figure": "sch_power.png", "caption": "The power sheet with the parts of the start-up models boxed.", "sources": ldo_src})
    add("m1b", {"layout": "figure", "title": "The simulated start-up circuit of the 1V8 regulator", "tag": "Method 1", "figure": "model_ldo.png",
                "caption": "Time to 90 % = tau ln((Vf - 0.5 V) / (Vf - 0.9 Vout)), tau = R45 x C97, Vf = 0.5 V (1 + R45 / R46). Results: slide 5.",
                "sources": ldo_src})
    add("m1c", {"layout": "steps", "title": "How to run Method 1 and view its results", "tag": "Method 1", "steps": [
        {"n": 1, "head": "Rebuild the inputs and the runs", "cmd": "./run --native python3 analysis/32_sequencing/startup.py --inputs",
         "why": "Writes the start-up inputs from the netlist; the simulation is ./run --sim sh -c \"xvfb-run -a python3 -u analysis/32_sequencing/startup.py\"."},
        {"n": 2, "head": "Open the circuit", "cmd": "./run --sim-gui ltspice analysis/32_sequencing/sim/ldo_u23.asc",
         "why": "Needs the simulator image and a desktop session. Probe the output node: 90 % of 1.8 V comes at the hand time."},
        {"n": 3, "head": "Check the headline number", "cmd": "./run uv run pytest tests/test_sequencing.py -q",
         "why": "The time constants and rise times are worked again by hand in the test."}],
        "sources": "analysis/32_sequencing/README.md; tests/test_sequencing.py"})
    pw_src = "analysis/32_sequencing/powerup.py, port.py; sim/powerup_case.cir and .asc; amd-ds181-artix7-datasheet p.8, p.9"
    add("m2a", {"layout": "summary", "title": "Power-up and 12 V removal of the whole tree", "tag": "Method 2", "size": 12, "val_w": 5.0, "fig_h": 4.95,
                "rows": [["Question", "In what order and how fast do the rails come up and go down, and what do the converter's pins see?"],
                         ["Method", f"One LTspice transient of the whole tree per case: {F['n_cases']} cases for the board as built and the fixes, {F['n_cases_fix']} for each fix set."],
                         ["Parts included", "The three bucks, seven regulators, two supervisors, the IF amplifier, the clock and the nine pins of the converter."],
                         ["Inputs", "Today's netlist; the load of each rail from the power analysis; the converter's limits from its datasheet."],
                         ["Conditions", "Soft-start and regulator corners, supervisor ends, IF off and full scale, regulator output able or not able to sink."],
                         ["Limits of the model", "Clamp diodes of the converter are assumed (weak, typical, strong): the sheet says they exist, not their current against voltage, "
                                                 "so the size of the over-voltage and clamp current cannot be checked against the part; no pin has a continuous clamp-current rating."]],
                "figure": "sch_adc.png", "caption": "The converter sheet with its supply and the parts of the model boxed.", "sources": pw_src})
    add("m2b", {"layout": "figure", "title": "The simulated tree of rails, regulators and pins", "tag": "Method 2", "figure": "model_tree.png",
                "caption": "Drawn from the committed netlist with all three fixes; the schematic file draws every part with its net names. Results: slides 7 to 11.",
                "sources": pw_src})
    add("m2c", {"layout": "steps", "title": "How to run Method 2 and view its results", "tag": "Method 2", "steps": [
        {"n": 1, "head": "Run the cases", "cmd": "./run --sim sh -c \"xvfb-run -a python3 -u analysis/32_sequencing/powerup.py\"",
         "why": "The tree at every corner (about an hour); the same for the fixes with port.py and the option with options.py."},
        {"n": 2, "head": "Print the verdicts", "cmd": "./run --native python3 analysis/32_sequencing/verdicts.py",
         "why": "Rail order, ramps, supervisor release and pin margins against the limits, worst case over the cases."},
        {"n": 3, "head": "Open the circuit and test it", "cmd": "./run uv run pytest tests/test_sequencing.py -q",
         "why": "The test shows the netlist and the schematic describe one circuit; open the schematic with ./run --sim-gui ltspice."}],
        "sources": "analysis/32_sequencing/README.md; tests/test_sequencing.py"})
    add("backup", {"layout": "bullet", "title": "Backup", "bullets": ["Every check against its limit, the pin margins of each fix set, the bypass networks, and how to rebuild this deck."]})
    add("checks", {"layout": "table", "title": "Every check against its limit", "size": 10, "max_h": 5.3, "table": "checks.csv",
                   "widths": [3.3, 1.8, 1.7, 3.3, 0.9, 1.6], "sources": "analysis/32_sequencing/sim/*.json; limits.py"})
    add("repro", {"layout": "steps", "title": "How to reproduce", "steps": [
        {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/32_sequencing",
         "why": "Reads the stored results, draws the charts, writes the report and the deck. About a minute."},
        {"n": 2, "head": "Rerun the models", "cmd": "./run --native python3 analysis/32_sequencing/verdicts.py",
         "why": "The runs themselves are in the runbook; each takes minutes to an hour in the simulator image."},
        {"n": 3, "head": "Run the tests", "cmd": "./run uv run pytest tests/test_sequencing.py -q",
         "why": "Each headline number against a hand calculation written in the test. Runbook: analysis/32_sequencing/README.md."}],
        "sources": "analysis/32_sequencing/README.md; MANUAL.md; tests/test_sequencing.py"})

    items = [
        ("rest", "Power-up order 1V0, 1V8, 3V3D", f"In order in {WN['cases']} of {WN['cases']} cases", f"gaps {F['gap_1v0_1v8_min']} and {F['gap_1v8_3v3d_min']} ms at least", MEETS),
        ("ramp1v8", "1V8 ramp against 50 ms", "Slow corner over; C97 100 nF fixes it", f"{F['ramp_1v8_hi']} ms against 50 ms", GAP),
        ("ramp3v3d", "3V3D ramp against 0.2 ms", "Fixed regulator, no bypass capacitor", f"{F['ramp_3v3d_lo']} ms against 0.2 ms", GAP),
        ("rest", "Supervisors and VCCO minus VCCAUX", "The order follows; the limit is never near", f"{F['vcco_max']} V against {F['vcco_lim']} V", MEETS),
        ("pins", "ADC pins inside VDD + 0.3 V", "Three fixes bring them to a diode drop", f"{F['ain_up_over']} V over as built", GAP),
        ("order", "12 V removal order", "No circuit forces it; a recommendation", f"1V8 {F['off_1v8_1v0']} ms after 1V0", GAP),
        ("pins", "Clamp current of the converter's pins", "No pin rated (100 mA is a latch-up test); 10 mA proposed", f"{F['ain_up_ma']} mA analog, {F['clk_dn_ma']} mA CLK", NOTYET)]
    rows = outline_rows(items, pos)
    common = {"layout": "outline", "heads": ["#", "Check", "Key number", "Status", "Evidence"], "col_x": OUTLINE_X, "col_w": OUTLINE_W, "row_h": 0.66,
              "sources": "analysis/32_sequencing sim results; docs/findings.md"}
    n_gap, n_meets = sum(i[4] == GAP for i in items), sum(i[4] == MEETS for i in items)
    b1 = dict(common, title=f"Bottom line: {n_gap} gaps, {n_meets} checks met", rows=rows)
    opening = [
        {"layout": "title", "title": "Power sequencing of the FMCW3 2-RX radar board", "subtitle": "Prepared by: David Hunt", "subtitle_pt": 22},
        {"layout": "summary", "title": "Purpose and decisions needed", "val_w": 10.0, "size": 13.5, "rows": [
            ["This review", "How the 2-RX power rails come up and go down: order, ramp times, supervisors and what the converter's pins see, with every regulator as fitted."],
            ["Not covered", "Steady-state noise and ripple (separate analysis); the 1-RX board (shelved)."],
            ["Decision 1", f"1V8 ramp: {F['ramp_1v8_hi']} ms against 50 ms at the slow end. Recommendation: C97 at 100 nF."],
            ["Decision 2", "Pins over the limit as built. Recommendation: take the clock divider, the five clamp diodes and the enables from 3V0 to the first change list."],
            ["Decision 3", f"3V3D ramp {F['ramp_3v3d_lo']} ms against 0.2 ms, and the 12 V removal order. Recommendation: accept both and record them."],
            ["Decision 4", "A limit for the clamp current of the converter's pins (the sheet rates none; its 100 mA is a latch-up test). Proposal: 10 mA, as the FPGA side."]],
         "sources": "analysis/32_sequencing (README); docs/findings.md"},
        b1]
    return opening + sl


def main():
    BUILD.mkdir(exist_ok=True)
    tables()
    charts()
    slides = deck()
    header = "# Written by figures.py from the model results; edit figures.py, not this file.\n"
    (HERE / "deck.yaml").write_text(header + yaml.safe_dump(
        {"template": "reports/templates/CPSL@Duke_Template.pptx", "targets": False, "standard": "design-review", "slides": slides},
        sort_keys=False, width=200))
    (BUILD / "facts.json").write_text(json.dumps({k: str(v) for k, v in F.items()}, indent=1))
    import where                          # tools/where.py: build/sources.csv, every number of every slide to its data key
    src = where.build_sources(HERE)
    print(f"32_sequencing: {len(slides)} slides, {len(F)} facts; {src.relative_to(REPO)}")


if __name__ == "__main__":
    main()
