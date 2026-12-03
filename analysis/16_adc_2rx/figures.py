#!/usr/bin/env python3
"""Tables, facts and deck for analysis 16 (par-15 step 5), from the step 2-4 json in sim/.

Run by tools/build_report.py (cwd = this folder). Writes build/facts.json (the {{fact:KEY}} values of
writeup.md), build/*.csv (the {{table:F.csv}} tables and the deck tables) and deck.yaml. Nothing in the
report is typed by hand that a json holds, so tests/test_par15_adc.py can compare the report with the json.
The figures build/route_*.png and build/adc_input_settling_noise.png come from route.py --figures-only and
adc_input.py --figures; they are rebuilt here when missing.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SIM = HERE / "sim"
BUILD = HERE / "build"
BUILD.mkdir(exist_ok=True)

P = json.loads((SIM / "power.json").read_text())
R = json.loads((SIM / "route.json").read_text())
A = json.loads((SIM / "adc_input.json").read_text())

RUNS = ["a1", "a2", "a2m", "a2f", "a2mf"]
LABEL = {"a1": "A1", "a2": "A2", "a2m": "A2m", "a2f": "A2 flexible", "a2mf": "A2m flexible"}
SUPPLY = ("/3V3D", "/fpga/adc/3V0", "GND")
A2RUNS = ["a2", "a2m", "a2f", "a2mf"]
FIGS = ["route_a1_layers.png", "route_a2_layers.png", "route_a2m_layers.png", "route_a2f_layers.png",
        "route_a2mf_layers.png", "route_pinmap.png", "route_lengths.png", "adc_input_settling_noise.png"]


def ensure_figures() -> None:
    if all((BUILD / f).is_file() for f in FIGS):
        return
    for cmd in ([sys.executable, str(HERE / "route.py"), "--figures-only"],
                [sys.executable, str(HERE / "adc_input.py"), "--figures"]):
        subprocess.run(cmd, check=False, cwd=HERE.parent.parent)
    missing = [f for f in FIGS if not (BUILD / f).is_file()]
    if missing:
        raise SystemExit(f"error: figures missing {missing}; run route.py --figures-only and adc_input.py --figures")


def f1(x): return f"{x:.1f}"
def f2(x): return f"{x:.2f}"
def f3(x): return f"{x:.3f}"


def write_csv(name: str, rows: list[list]) -> None:
    with open(BUILD / name, "w", newline="") as f:
        csv.writer(f).writerows([[str(c) for c in r] for r in rows])


facts: dict[str, str] = {}

# ---------------------------------------------------------------- power
M = P["margins"]
for case in ("today", "ad9238"):
    for kind in ("typ", "max"):
        for rail in ("U39", "U18", "U25", "12V"):
            m = M[case][kind][rail]
            facts[f"p_{case}_{kind}_{rail}_ma"] = f1(m["load_mA"])
            facts[f"p_{case}_{kind}_{rail}_pct"] = f1(m["use_pct"])
            facts[f"p_{case}_{kind}_{rail}_margin"] = f1(m["margin_mA"])
facts["p_u18_peak"] = f1(M["ad9238"]["max"]["U18"]["peak_mA"])
facts["p_u18_peak_lim"] = f1(M["ad9238"]["max"]["U18"]["peak_limit_mA"])
facts["p_u18_peak_today"] = f1(M["today"]["max"]["U18"]["peak_mA"])
facts["ad_avdd_typ"] = f1(P["ad9238"]["avdd_typ_mA"])
facts["ad_avdd_bound"] = f1(P["ad9238"]["avdd_bound_mA"])
facts["ad_fig26"] = f1(P["ad9238"]["fig26_mW"])
facts["cload_pf"] = f2(P["cload_pf"])
facts["drvdd_10pf"] = f1(P["drvdd_bound_at_10pF_mA"])
facts["vcm_ma"] = f1(A["vcm_bias"]["i_3v0_ma"]["per_channel"])
T = P["thermal"]
facts["u39_tj85_today"] = f1(T["today"]["U39"]["max"]["tj_C"]["85"])
facts["u39_tj85_ad"] = f1(T["ad9238"]["U39"]["max"]["tj_C"]["85"])
facts["u39_tj25_ad"] = f1(T["ad9238"]["U39"]["max"]["tj_C"]["25"])
facts["u8_tj85_today"] = f1(T["today"]["U8"]["max"]["tj_C"]["85"])
facts["u8_tj85_ad"] = f1(T["ad9238"]["U8"]["max"]["tj_C"]["85"])
facts["u8_tj85_ad_typ"] = f1(T["ad9238"]["U8"]["typ"]["tj_C"]["85"])
facts["u8_tj25_ad"] = f1(T["ad9238"]["U8"]["max"]["tj_C"]["25"])
facts["u39_pd_ad"] = f3(T["ad9238"]["U39"]["max"]["pd_W"])
facts["u8_pd_ad"] = f3(T["ad9238"]["U8"]["max"]["pd_W"])
opt = {o["key"]: o for o in P["u39_options"]}
facts["lp3v3_tj85"] = f1(opt["lp5907_33"]["thermal"]["max"]["tj_C"]["85"])
facts["lp3v3_pct"] = f1(opt["lp5907_33"]["use_pct"]["max"])
facts["tlv33_tj85"] = f1(opt["tlv75533"]["thermal"]["max"]["tj_C"]["85"])
facts["rt_tj85"] = f1(opt["rt9013_33"]["thermal"]["max"]["tj_C"]["85"])
facts["tlv30_tj85"] = f1(opt["tlv75530"]["thermal"]["max"]["tj_C"]["85"])
facts["u8_tj85_ad33"] = f1(opt["tlv75533"]["u8_thermal"]["max"]["tj_C"]["85"])
facts["lim_3v0_excess"] = f3(-P["input_limits"]["avdd_3v0"]["margin_V"])
facts["lim_3v3_margin"] = f3(P["input_limits"]["avdd_3v3"]["margin_V"])
facts["recommendation_power"] = P["recommendation"]

rows = [["Rail (regulator)", "Rating", "Today typ / bound (mA)", "AD9238 typ / bound (mA)", "Use at bound", "Margin at bound (mA)"]]
for rail, name in (("U39", "3V0 (U39 LP5907-3.0)"), ("U18", "3V8 (U18, inductor DC mark)"),
                   ("U25", "3V3D (U25 LD39200)"), ("12V", "12 V input (FB11)")):
    rt = P["ratings"][rail]["mA"]
    rsrc = {"U39": "ti-lp5907-datasheet p.4", "U18": "coilank-aps1040m330a-datasheet p.6, 2/3 Irms",
            "U25": "st-ld39200-datasheet p.1", "12V": "tdk-mpz2012s101a-datasheet p.1"}[rail]
    rows.append([name, f"{rt:.0f} mA ({rsrc})",
                 f"{M['today']['typ'][rail]['load_mA']:.1f} / {M['today']['max'][rail]['load_mA']:.1f}",
                 f"{M['ad9238']['typ'][rail]['load_mA']:.1f} / {M['ad9238']['max'][rail]['load_mA']:.1f}",
                 f"{M['ad9238']['max'][rail]['use_pct']:.1f} %", f"{M['ad9238']['max'][rail]['margin_mA']:.1f}"])
write_csv("power_rails.csv", rows)

rows = [["Part", "Case", "Dissipation", "Tj at 25 C", "Tj at 85 C", "Limit"]]
for case, lab in (("today", "today"), ("ad9238", "AD9238")):
    t = T[case]
    rows.append(["U39 LP5907 (theta-JA 193.4 C/W, ti-lp5907-datasheet p.5)", lab, f"{t['U39']['max']['pd_W']*1000:.0f} mW",
                 f1(t["U39"]["max"]["tj_C"]["25"]), f1(t["U39"]["max"]["tj_C"]["85"]),
                 "125 C (ti-lp5907-datasheet p.4)"])
for case, lab, part, lim in (("today", "today", "LTC2292 (20 C/W, adi-ltc2293-2292-2291-datasheet p.2)",
                              "125 C (adi-ltc2293-2292-2291-datasheet p.2)"),
                             ("ad9238", "AD9238", "AD9238 (54 C/W, adi-ad9238-datasheet p.7)",
                              "150 C (adi-ad9238-datasheet p.7)")):
    t = T[case]
    rows.append([f"U8 {part}", lab, f"{t['U8']['max']['pd_W']*1000:.0f} mW",
                 f1(t["U8"]["max"]["tj_C"]["25"]), f1(t["U8"]["max"]["tj_C"]["85"]), lim])
write_csv("thermal.csv", rows)

NOISE_SRC = {"keep": "ti-lp5907-datasheet p.5, 10 Hz to 100 kHz, 250 mA",
             "lp5907_33": "ti-lp5907-datasheet p.5, 10 Hz to 100 kHz, 250 mA",
             "tlv75530": "ti-tlv755p-datasheet p.6, at 1.2 V out (no 3.0 V figure)",
             "tlv75533": "ti-tlv755p-datasheet p.6, at 1.2 V out (no 3.3 V figure)",
             "rt9013_30": "richtek-rt9013-datasheet p.3, at 1.5 V out, bandwidth not stated",
             "rt9013_33": "richtek-rt9013-datasheet p.3, at 1.5 V out, bandwidth not stated",
             "me6211_30": "JLC listing (microne-me6211-datasheet not on file)"}
PSRR_SRC = {"keep": "ti-lp5907-datasheet p.5, 20 mA", "lp5907_33": "ti-lp5907-datasheet p.5, 20 mA",
            "tlv75530": "ti-tlv755p-datasheet p.6, 50 mA", "tlv75533": "ti-tlv755p-datasheet p.6, 50 mA",
            "rt9013_30": "richtek-rt9013-datasheet p.4 (10 kHz), others read from the p.7 graph, 100 mA",
            "rt9013_33": "richtek-rt9013-datasheet p.4 (10 kHz), others read from the p.7 graph, 100 mA",
            "me6211_30": "JLC listing (datasheet not on file)"}
THETA_SRC = {"keep": "ti-lp5907-datasheet p.5", "lp5907_33": "ti-lp5907-datasheet p.5",
             "tlv75530": "ti-tlv755p-datasheet p.5", "tlv75533": "ti-tlv755p-datasheet p.5",
             "rt9013_30": "richtek-rt9013-datasheet p.3", "rt9013_33": "richtek-rt9013-datasheet p.3"}
rows = [["Option (JLC Extended, none Basic)", "LCSC", "Stock", "Noise (uVrms) and its source", "PSRR (dB) and its source",
         "Use at bound", "U39 Tj 85 C (theta-JA source)", "AVDD limit"]]
for o in P["u39_options"]:
    th = o["thermal"]["max"].get("tj_C")
    psrr = " / ".join(str(v) for v in o["psrr_db"].values()) + " at " + " / ".join(o["psrr_db"])
    rows.append([o["label"] if "label" in o else o["key"], o["lcsc"], str(o["stock"]),
                 f"{o['noise_uV']:g} ({NOISE_SRC[o['key']]})", f"{psrr} ({PSRR_SRC[o['key']]})",
                 f"{o['use_pct']['max']:.1f} %",
                 f"{f1(th['85'])} ({THETA_SRC[o['key']]})" if th else "theta-JA unknown (no datasheet on file)",
                 "ok" if o["fits_input_limit"] else "over by 0.126 V"])
write_csv("u39_options.csv", rows)

# ---------------------------------------------------------------- routing
def open_nets(run):
    return [n for n in R["runs"][run]["unrouted"] if n != "GND"]


def open_other(run):
    """Open nets that are neither supply links nor the GND artifact: the signal, analog and reference lines."""
    return [n for n in open_nets(run) if n not in SUPPLY]


def drc_types(r, sev="error"):
    """New DRC violations of one severity by type, e.g. '1 clearance, 1 track_dangling' (data, not typed)."""
    t = {k.split(":", 1)[1]: v for k, v in r["drc"]["new_by_type"].items() if k.startswith(sev + ":")}
    return ", ".join(f"{v} {k}" for k, v in sorted(t.items())) or "none"


def reasons(run, net):
    out = []
    for e in R["runs"][run]["unrouted_why"].get(net, []):
        out.append(e["reason"].split(":")[0].split(" (")[0])
    return sorted(set(out))


rows = [["Run", "Nets routed / wanted", "Open (besides the GND artifact)", "Longest (mm)", "Spread A / B (mm)",
         "Signal vias (no GND)", "Copper L1 / L4 / L6 (mm)", "New DRC errors", "Unconnected"]]
for k in RUNS:
    r = R["runs"][k]
    b = r["buses"]
    sp = " / ".join(f"{b[p]['spread_mm']:.1f}" if p in b else "-" for p in ("port_A", "port_B"))
    nc = r["new_copper"]["layers_mm"]
    rows.append([LABEL[k], f"{r['nets_routed']} / {r['nets_wanted']}", ", ".join(open_nets(k)) or "none",
                 f"{r['longest']['mm']:.1f} ({r['longest']['output']})", sp,
                 f"{r['new_copper']['signal_vias']} ({len(r['new_copper']['signal_vias_without_gnd_via_1mm'])})",
                 f"{nc['L1_SIG']:.0f} / {nc['L4_PWR_SIG']:.0f} / {nc['L6_SIG']:.0f}",
                 f"{r['drc']['new_errors']} ({drc_types(r)})", str(r["drc"]["unconnected"])])
    facts[f"r_{k}_routed"] = str(r["nets_routed"])
    facts[f"r_{k}_open_other"] = ", ".join(open_other(k)) or "none"
    facts[f"r_{k}_drc_types"] = drc_types(r)
    mbk = r["drc"]["mask_bridge"]
    facts[f"r_{k}_mask"] = f"{mbk['total']} against {mbk['baseline_total']} in the baseline ({mbk['net_change']:+d})"
    facts[f"r_{k}_mask_total"] = str(mbk["total"])
    facts[f"r_{k}_mask_study"] = str(mbk["touching_study"])
    facts[f"r_{k}_lib"] = f"{r['drc']['lib_footprint']['total']} against {r['drc']['lib_footprint']['baseline_total']}"
    facts[f"r_{k}_shorts"] = str(r["drc"]["new_by_type"].get("error:shorting_items", 0))
    facts[f"r_{k}_wanted"] = str(r["nets_wanted"])
    facts[f"r_{k}_longest"] = f1(r["longest"]["mm"])
    facts[f"r_{k}_longest_net"] = r["longest"]["output"]
    facts[f"r_{k}_vias"] = str(r["new_copper"]["signal_vias"])
    facts[f"r_{k}_nogndvia"] = str(len(r["new_copper"]["signal_vias_without_gnd_via_1mm"]))
    facts[f"r_{k}_drc_new_errors"] = str(r["drc"]["new_errors"])
    facts[f"r_{k}_drc_new"] = str(r["drc"]["new"])
    facts[f"r_{k}_unconnected"] = str(r["drc"]["unconnected"])
    facts[f"r_{k}_open"] = ", ".join(open_nets(k)) or "none"
    facts[f"r_{k}_skew"] = f1(r["clock"]["skew_ps"])
    facts[f"r_{k}_cload"] = f2(r["cload_pf"])
    facts[f"r_{k}_maxadc"] = f1(r["termination"]["max_adc_side_mm"])
    facts[f"r_{k}_clk_gap"] = f3(r["keepout"]["data_to_clock"]["mm"])
    facts[f"r_{k}_an_gap"] = f2(r["keepout"]["data_to_analog"]["mm"])
    facts[f"r_{k}_valid"] = f1(next(iter(r["timing"].values()))["valid_ns"])
    for p, bb in r["buses"].items():
        facts[f"r_{k}_{p}_spread_mm"] = f1(bb["spread_mm"])
        facts[f"r_{k}_{p}_spread_ps"] = f"{bb['spread_ps']:.0f}"
write_csv("route_runs.csv", rows)
ne = [R["runs"][k]["drc"]["new_errors"] for k in RUNS]
mb = [int(facts[f"r_{k}_mask_total"]) for k in RUNS]
facts["drc_err_min"], facts["drc_err_max"] = str(min(ne)), str(max(ne))
facts["mask_min"], facts["mask_max"] = str(min(mb)), str(max(mb))
facts["mask_base"] = str(R["runs"]["a1"]["drc"]["mask_bridge"]["baseline_total"])
facts["mask_study_total"] = str(sum(int(facts[f"r_{k}_mask_study"]) for k in RUNS))
facts["lib_total"] = ", ".join(sorted({facts[f"r_{k}_lib"] for k in RUNS}))
facts["nogndvia_all"] = "; ".join(f"{LABEL[k]} {facts[f'r_{k}_nogndvia']} of {facts[f'r_{k}_vias']}" for k in RUNS)
facts["shorts_total"] = str(sum(int(facts[f"r_{k}_shorts"]) for k in RUNS))
rows = [["Run", "New errors (type)", "New error items", "Mask bridges, total (net change)", "Mask bridges on study items",
         "Library footprint warnings", "Shorts"]]
for k in RUNS:
    mbk = R["runs"][k]["drc"]["mask_bridge"]
    items = "; ".join(f"{v['type']}: " + " / ".join(v["items"]) for v in R["runs"][k]["drc"]["new_list"]
                      if v["severity"] == "error")
    rows.append([LABEL[k], f"{R['runs'][k]['drc']['new_errors']}: {drc_types(R['runs'][k])}", items,
                 f"{mbk['total']} against {mbk['baseline_total']} ({mbk['net_change']:+d})", str(mbk["touching_study"]),
                 facts[f"r_{k}_lib"], facts[f"r_{k}_shorts"]])
write_csv("route_drc.csv", rows)
# the dangling copper removed from the scratch boards before routing (route.py prune_dangling)
dg = {k: R["runs"][k]["plan"]["dangling_removed"] for k in RUNS}
assert all(dg[k]["tracks"] == dg["a1"]["tracks"] and dg[k]["vias"] == dg["a1"]["vias"] and dg[k]["by_net"] == dg["a1"]["by_net"]
           for k in RUNS), "the dangling copper removed differs between runs: say so in the writeup"
facts["dang_tracks"], facts["dang_vias"] = str(dg["a1"]["tracks"]), str(dg["a1"]["vias"])
facts["dang_nets"] = ", ".join(f"{n} ({c})" for n, c in sorted(dg["a1"]["by_net"].items()))
facts["dang_mm"] = f1(sum(i["length_mm"] for i in dg["a1"]["items"] if i["length_mm"]))
_ma = [R["runs"][k]["termination"]["max_adc_side_mm"] for k in A2RUNS]
facts["a2_maxadc_min"], facts["a2_maxadc_max"] = f1(min(_ma)), f1(max(_ma))
_cl = max(RUNS, key=lambda k: R["runs"][k]["cload_pf"] or 0)
facts["cload_run"] = f"{LABEL[_cl]} ({R['runs'][_cl]['longest']['output']}, {R['runs'][_cl]['longest']['mm']:.1f} mm)"
for k in RUNS:       # the clearance error is the same item in every run (the writeup says so)
    ce = [v for v in R["runs"][k]["drc"]["new_list"] if v["type"] == "clearance"]
    assert len(ce) == 1 and any("C220" in i for i in ce[0]["items"]), (k, ce)
facts["router_max_min"] = f1(max(sum(p["s"] for p in R["runs"][k]["router"]["passes_logged"]) / 60 for k in RUNS))
facts["router_passes_min"] = str(min(len(R["runs"][k]["router"]["passes_logged"]) for k in RUNS))
facts["router_passes_max"] = str(max(len(R["runs"][k]["router"]["passes_logged"]) for k in RUNS))
facts["router_passes_a1"] = str(len(R["runs"]["a1"]["router"]["passes_logged"]))
facts["cload_a2"] = f2(R["cload_pf_per_output"])
facts["crit_l4"] = f1(R["runs"]["a1"]["critical_length_mm"]["L4_PWR_SIG"])
facts["crit_l1"] = f1(R["runs"]["a1"]["critical_length_mm"]["L1_SIG"])
_c4, _c1 = R["runs"]["a1"]["critical_length_mm"]["L4_PWR_SIG"], R["runs"]["a1"]["critical_length_mm"]["L1_SIG"]
facts["crit_over_l4"] = ", ".join(LABEL[k] for k in RUNS if R["runs"][k]["longest"]["mm"] > _c4) or "none"
facts["crit_over_l1"] = ", ".join(LABEL[k] for k in RUNS if R["runs"][k]["longest"]["mm"] > _c1) or "none"
facts["crit_under_l4"] = ", ".join(LABEL[k] for k in RUNS if R["runs"][k]["longest"]["mm"] <= _c4) or "none"
facts["z0_l1"] = f"{R['line_models']['L1_SIG 0.127']['z0_ohm']:.0f}"
facts["z0_l4"] = f"{R['line_models']['L4_PWR_SIG 0.127']['z0_ohm']:.0f}"

fc = R["runs"]["a2f"]["plan"]["flex_changes"]
assert fc == R["runs"]["a2mf"]["plan"]["flex_changes"]
rows = [["Ref", "Value", "From (x, y mm; rotation; side)", "To (x, y mm; rotation; side)", "Moved relative to"]]
for c in fc:
    frm = (f"{c['from_mm'][0]:.2f}, {c['from_mm'][1]:.2f}; {c['from_rot']:g} deg; {c['from_side']}" if c["from_mm"]
           else "new part (not on the board)")
    rows.append([c["ref"], c.get("value", ""), frm,
                 f"{c['to_mm'][0]:.2f}, {c['to_mm'][1]:.2f}; {c['to_rot']:g} deg; {c['to_side']}",
                 "the board" if c["vs"] == "board" else "the placement as is (new study part)"])
write_csv("flex_moves.csv", rows)
facts["flex_n_moved"] = str(len(fc))
facts["flex_n_existing"] = str(sum(1 for c in fc if c["vs"] == "board"))
ITJ = json.loads((SIM / "route_iterations.json").read_text())
IT = ITJ["iterations"]
rows = [["Iteration", "What changed", "Boards", "A2 flexible", "A2m flexible", "Result"]]
for it in IT:
    res = (("open A2f: " + ", ".join(it["a2f_open"]) + "; A2mf: " + ", ".join(it["a2mf_open"])
            + f"; data-to-clock gap {it['a2f_clk_gap_mm']} / {it['a2mf_clk_gap_mm']} mm") if "a2f_open" in it else "")
    res = "; ".join(x for x in (res, it["note"]) if x)
    rows.append([str(it["n"]), it["what"], it["basis"], it["a2f"], it["a2mf"], res])
write_csv("flex_iterations.csv", rows)
# every run twice on the same cleaned input: Freerouting is not deterministic
RC = ITJ["repeat_cleaned"]
assert all(RC[k]["first"]["routed"] == f"{R['runs'][k]['nets_routed']}/{R['runs'][k]['nets_wanted']}" for k in RUNS), \
    "route_iterations.json repeat_cleaned.first is not sim/route.json: rebuild it"
rows = [["Run", "First sample (sim/route.json): routed, open besides GND", "Second sample on identical input",
         "Clock skew (ps) 1st / 2nd", "Longest net (mm) 1st / 2nd", "Gap to /ADC_CLK (mm) 1st / 2nd"]]
for k in RUNS:
    a, b = RC[k]["first"], RC[k]["repeat"]
    rows.append([LABEL[k], f"{a['routed']}: " + (", ".join(n for n in a["open"] if n != "GND") or "none"),
                 f"{b['routed']}: " + (", ".join(n for n in b["open"] if n != "GND") or "none"),
                 f"{a['clock_skew_ps']:.1f} / {b['clock_skew_ps']:.1f}", f"{a['longest_mm']:.1f} / {b['longest_mm']:.1f}",
                 f"{a['clk_gap_mm']:.3f} / {b['clk_gap_mm']:.3f}"])
write_csv("route_repeat.csv", rows)
_n = lambda s: int(s.split("/")[0])
facts["rep_a1"] = f"{RC['a1']['first']['routed']} and {RC['a1']['repeat']['routed']}"
facts["rep_a2"] = f"{_n(RC['a2']['first']['routed'])} and {_n(RC['a2']['repeat']['routed'])} of {RC['a2']['first']['routed'].split('/')[1]}"
facts["rep_max_diff"] = str(max(abs(_n(RC[k]["first"]["routed"]) - _n(RC[k]["repeat"]["routed"])) for k in RUNS))
facts["rep_a1_skew"] = f"{RC['a1']['first']['clock_skew_ps']:.1f} and {RC['a1']['repeat']['clock_skew_ps']:.1f}"
facts["rep_a1_skew_meets"] = ", ".join("met" if RC["a1"][s]["clock_skew_ps"] < 100.0 else "not met" for s in ("first", "repeat"))

rows = [["Run", "Open net", "Why (the study's classification)"]]
for k in RUNS:
    for n in open_nets(k):
        rows.append([LABEL[k], n, "; ".join(reasons(k, n)) or "-"])
write_csv("route_open.csv", rows)

rows = [["Rule", "Source", "A1", "A2 (as is / flexible)", "Verdict"]]
a1 = R["runs"]["a1"]
rows.append(["Series 22 to 33 ohm at the ADC, no output resistor", "adi-ad9238-datasheet p.23, p.34",
             f"22 ohm arrays, ADC to resistor up to {a1['termination']['max_adc_side_mm']:.1f} mm",
             f"22 ohm arrays, ADC to resistor {min(R['runs'][k]['termination']['max_adc_side_mm'] for k in A2RUNS):.1f} to "
             f"{max(R['runs'][k]['termination']['max_adc_side_mm'] for k in A2RUNS):.1f} mm (longest per run, all four A2 runs)",
             "A1 close; A2 resistors not at the ADC"])
rows.append(["Capture window, tPD 2.0 to 6.0 ns", "adi-ad9238-datasheet p.6 Table 4",
             f"half period 12.5 ns: valid {a1['timing']['port_A']['valid_ns']:.1f} ns",
             f"one edge, 25 ns: valid {min(t['valid_ns'] for k in A2RUNS for t in R['runs'][k]['timing'].values()):.1f} to "
             f"{max(t['valid_ns'] for k in A2RUNS for t in R['runs'][k]['timing'].values()):.1f} ns (all A2 runs, both ports)",
             "both capture"])
sk2 = [R["runs"][k]["clock"]["skew_ps"] for k in A2RUNS]            # every run the A2 column names
a1_skew, a1_lim = a1["clock"]["skew_ps"], a1["clock"]["limit_ps"]
a2_meets = all(R["runs"][k]["clock"]["meets"] for k in A2RUNS)
facts["a2_skew_min"], facts["a2_skew_max"] = f"{min(sk2):.0f}", f"{max(sk2):.0f}"
facts["a1_skew_verdict"] = (f"meets the {a1_lim:.0f} ps limit by {a1_lim - a1_skew:.0f} ps" if a1["clock"]["meets"]
                            else f"exceeds the {a1_lim:.0f} ps limit by {a1_skew - a1_lim:.0f} ps")
facts["a2_skew_verdict"] = "meet the +-1 ns limit" if a2_meets else "do not all meet +-1 ns"
rows.append(["Clock skew", "adi-ad9238-datasheet p.19 (A1 < 100 ps), p.17 (A2 +-1 ns)",
             f"{a1_skew:.1f} ps (unmatched route)",
             f"{min(sk2):.0f} to {max(sk2):.0f} ps (A2, A2m, A2 flexible, A2m flexible)",
             f"A1 {facts['a1_skew_verdict']}; A2 runs {facts['a2_skew_verdict']}"])
rows.append(["Impedance (IPC-2141 from the stackup)", "board file stackup",
             f"0.127 mm: {facts['z0_l1']} ohm L1/L6, {facts['z0_l4']} ohm L4", "same widths",
             f"critical length at an assumed 1 ns edge: {facts['crit_l1']} mm (L1/L6), {facts['crit_l4']} mm (L4)"])
KEEP_MM = round(2 * 0.127, 3)        # study criterion: edge-to-edge gap of 2 x trace width (the 3W pitch rule), mm
kp = {k: R["runs"][k]["keepout"] for k in RUNS}
ok_clk = {k: kp[k]["data_to_clock"]["mm"] >= KEEP_MM for k in RUNS}
ok_an = {k: kp[k]["data_to_analog"]["mm"] >= KEEP_MM for k in RUNS}
meets = [LABEL[k] for k in RUNS if ok_clk[k] and ok_an[k]]
fails = [LABEL[k] for k in RUNS if not (ok_clk[k] and ok_an[k])]
facts["keep_mm"] = f3(KEEP_MM)
facts["keep_meets"] = ", ".join(meets) or "none"
facts["keep_fails"] = ", ".join(fails) or "none"
facts["drc_clearance"] = "0.102"
facts["keep_min_mm"] = f3(min(kp[k]["data_to_clock"]["mm"] for k in RUNS))
assert min(kp[k]["data_to_clock"]["mm"] for k in RUNS) > 0.1016, "a run is at or under the DRC minimum: reword the keep-out text"
rows.append(["Keep-out of data nets to /ADC_CLK and to the analog inputs (same layer, edge to edge): at least "
             f"{KEEP_MM:.3f} mm (2 x 0.127 mm, the 3W pitch rule)",
             "study criterion (a layout rule of thumb, not a datasheet number): adi-ad9238-datasheet p.17 only says "
             "to keep digital noise off the clock; the board's DRC minimum clearance is 0.102 mm (kicad design settings)",
             f"{'meets' if ok_clk['a1'] and ok_an['a1'] else 'fails'}: {kp['a1']['data_to_clock']['mm']:.2f} mm to the clock, "
             f"{kp['a1']['data_to_analog']['mm']:.1f} mm to the analog inputs",
             "see the table below (A2, A2m, A2 flexible, A2m flexible)",
             f"meets: {facts['keep_meets']}; fails: {facts['keep_fails']}"])
write_csv("rules.csv", rows)
rows = [["Run", "Closest data net to /ADC_CLK (mm)", "Where", "Meets " + f"{KEEP_MM:.3f} mm", "Closest to an analog input (mm)",
         "Meets"]]
for k in RUNS:
    d = kp[k]["data_to_clock"]
    rows.append([LABEL[k], f"{d['mm']:.3f}", f"{d.get('net_a', '')} on {d.get('layer', '')}",
                 "yes" if ok_clk[k] else "no", f"{kp[k]['data_to_analog']['mm']:.2f}", "yes" if ok_an[k] else "no"])
write_csv("keepout.csv", rows)

fp = R["runs"]["a2m"]["plan"]["fpga"]
bank35 = set(R["free_io"]["bank35"])
rows = [["Signal", "U30 ball", "Bank", "Used by"]]
for sig, d in fp.items():
    if sig == "freed":
        continue
    if sig.startswith("D") and sig.endswith("_A") or sig.startswith("D") and sig.endswith("_B") or sig.startswith("OTR"):
        pass
    rows.append([sig, d["ball"], "35" if d["ball"] in bank35 else "34 / today", "A2 and A2m"])
write_csv("pinmap.csv", rows)
facts["port_a_balls"] = " ".join(R["port_a_balls"])
facts["freed_balls"] = " ".join(fp["freed"])

# ---------------------------------------------------------------- input
C = A["cases"]
D = A["dynamic_range"]
V = A["verdict"]
facts["in_keep_ad"] = f2(V["settle_keep_total_lsb"]["ad9238"])
facts["in_keep_today"] = f2(V["settle_keep_total_lsb"]["today"])
facts["in_nonlin_ad"] = f3(V["settle_nonlin_lsb"]["ad9238"])
facts["in_nonlin_today"] = f3(V["settle_nonlin_lsb"]["today"])
facts["in_reset_ad"] = f1(C["ad9238"]["settle_err_lsb_max"])
facts["in_reset_today"] = f1(C["today"]["settle_err_lsb_max"])
facts["in_reset_nonlin_ad"] = f3(C["ad9238"]["settle_by_hold"]["reset"]["nonlin_lsb_max"])
facts["in_cm"] = f3(C["ad9238"]["pin_cm_v"]["a"])
facts["in_cm_today"] = f3(C["today"]["pin_cm_v"]["a"])
facts["in_vcm"] = f3(C["ad9238"]["op"]["a"]["vcm"])
facts["in_clip_margin"] = f3(C["ad9238"]["clip"]["margin_hi_v"])
facts["in_clip_margin_min"] = f3(C["ad9238"]["clip"]["margin_hi_at_avdd_min_v"])
facts["in_clip_margin_33"] = f3(C["ad9238_33"]["clip"]["margin_hi_v"])
facts["in_clip_margin_33_min"] = f3(C["ad9238_33"]["clip"]["margin_hi_at_avdd_min_v"])
facts["in_clip_margin_today"] = f3(C["today"]["clip"]["margin_hi_v"])
facts["in_pin_max"] = f3(C["ad9238"]["clip"]["pin_max_v"])
facts["in_pin_min"] = f3(C["ad9238"]["clip"]["pin_min_v"])
facts["in_noise_20"] = f1(C["ad9238"]["noise"]["a"]["rms_to_20MHz_uv"])
facts["in_noise_1"] = f1(C["ad9238"]["noise"]["a"]["rms_in_1MHz_uv"])
ad, lt, lt11 = D["ad9238"]["ad9238"], D["ltc2292"], D["ltc2292_as_a11"]
facts["dr_ad_nyq"] = f2(ad["dr_nyq_db"]); facts["dr_ad_band"] = f2(ad["dr_band_db"])
facts["dr_lt_nyq"] = f2(lt["dr_nyq_db"]); facts["dr_lt_band"] = f2(lt["dr_band_db"])
facts["dr_loss_nyq"] = f2(D["loss_db"]["nyq"]); facts["dr_loss_band"] = f2(D["loss_db"]["band"])
facts["dr_loss_nyq_a11"] = f2(D["loss_db"]["nyq_as_a11"]); facts["dr_loss_band_a11"] = f2(D["loss_db"]["band_as_a11"])
facts["deck_repro_band"] = f2(D["temp_deck_repro"]["band_loss_db"])
facts["snr_ad"] = f1(D["snr_dbfs"]["ad9238"]); facts["snr_lt"] = f1(D["snr_dbfs"]["ltc2292"])
S = A["spurs"]
facts["sfdr_ad"] = f1(S["ad9238"]["sfdr_dbfs"]); facts["sfdr_lt"] = f1(S["ltc2292"]["sfdr_dbfs"])
facts["floor_bin"] = f1(S["ad9238"]["per_bin_floor_dbfs"])
facts["ghost_above_ad"] = f1(S["ad9238"]["ghost_above_floor_db"]); facts["ghost_above_lt"] = f1(S["ltc2292"]["ghost_above_floor_db"])
facts["h2_range"] = f"{S['ghost_band']['h2_max_range_m']:.0f}"; facts["h3_range"] = f"{S['ghost_band']['h3_max_range_m']:.0f}"
facts["xt_ad"] = f"{S['ad9238']['xt_db']:.0f}"; facts["xt_lt"] = f"{S['ltc2292']['xt_db']:.0f}"
facts["phase_err_ad"] = f"{S['ad9238']['phase_err_deg']:.4f}"
facts["angle_err_ad0"] = f"{S['ad9238']['angle_err_deg']['0']:.4f}"
facts["angle_err_ad60"] = f"{S['ad9238']['angle_err_deg']['60']:.4f}"
facts["angle_err_lt0"] = f"{S['ltc2292']['angle_err_deg']['0']:.5f}"
facts["n_runs_ltspice"] = str(A["ltspice_runs"])

rows = [["Quantity", "Today (LTC2292)", "AD9238 (1 k / 1 k per channel)", "Limit or note"]]
rows.append(["Settling in 12.5 ns, 1 MHz tone, best hold: total error (LSB)", facts["in_keep_today"], facts["in_keep_ad"], "target 0.5 LSB on the non-linear part"])
rows.append(["Same, non-linear part (LSB)", facts["in_nonlin_today"], facts["in_nonlin_ad"], "gain and delay removed (analysis 11 basis)"])
rows.append(["Settling, worst hold (sample cap discharged): total (LSB)", facts["in_reset_today"], facts["in_reset_ad"], f"non-linear part {facts['in_reset_nonlin_ad']} LSB"])
rows.append(["Common mode at the ADC pins (V)", facts["in_cm_today"], facts["in_cm"], "AD9238 0.5 to 2.0 V (p.16); VCM bias node " + facts["in_vcm"] + " V"])
rows.append(["Clip margin to AVDD + 0.3 V at 3x overdrive (V)", facts["in_clip_margin_today"], facts["in_clip_margin"],
             f"{facts['in_clip_margin_min']} V at AVDD -2 %; AVDD 3.3 V: {facts['in_clip_margin_33']} V"])
rows.append(["Noise at the pins, to 20 MHz / in 1 MHz (uV rms)", "142.5 / 67.4", f"{facts['in_noise_20']} / {facts['in_noise_1']}", "U45 stage, same in every case"])
rows.append(["SNR referred to full scale (dBFS)", facts["snr_lt"], facts["snr_ad"], "both sheets state SNR relative to the signal (p.15)"])
rows.append(["Dynamic range to 20 MHz (dB)", facts["dr_lt_nyq"], facts["dr_ad_nyq"], f"loss {facts['dr_loss_nyq']} dB"])
rows.append(["Dynamic range after decimation by 20, 1 MHz (dB)", facts["dr_lt_band"], facts["dr_ad_band"], f"loss {facts['dr_loss_band']} dB"])
rows.append(["SFDR (dBFS)", facts["sfdr_lt"], facts["sfdr_ad"], "adi-ltc2293-2292-2291-datasheet p.3; adi-ad9238-datasheet p.5"])
rows.append(["Crosstalk (dB)", facts["xt_lt"], facts["xt_ad"], f"angle error {facts['angle_err_ad0']} deg at broadside (assumed lambda/2)"])
write_csv("input.csv", rows)

# ---------------------------------------------------------------- decisions
import re as _re
data_open = {k: [n for n in open_nets(k) if _re.search(r"/fpga/D(A)?\d+$|OTR|/fpga/OF[AB]$", n)] for k in RUNS}
all_data = [k for k in RUNS if not data_open[k]]
facts["runs_all_data"] = ", ".join(LABEL[k] for k in all_data)
rows = [["Decision", "Options", "Recommendation (labelled; the choice is yours)"],
        ["A1 or A2", "A1: multiplexed, one 12-bit bus, port A on today's balls, firmware capture unchanged. A2: both ports, 12 new balls.",
         f"Runs that routed every data net: {', '.join(LABEL[k] for k in RUNS if k in all_data) or 'none'}; "
         f"runs with a data net open: {', '.join(f'{LABEL[k]} ({chr(32).join(data_open[k])})' for k in RUNS if data_open[k]) or 'none'}. "
         f"A1 needs no layout change: {facts['r_a1_routed']} of {facts['r_a1_wanted']} nets (open besides the GND artifact: {facts['r_a1_open']}), "
         f"but its clock skew was {facts['rep_a1_skew']} ps in two samples against the 100 ps limit (first sample {facts['a1_skew_verdict']}), "
         "so the three clock branches need length matching. "
         "Recommendation: A1 if you want the lowest layout and firmware risk (with that matching job), A2m if you want the second bus."],
        ["U39", "Keep LP5907-3.0; TLV75530; RT9013-30; ME6211C30; LP5907-3.3; TLV75533; RT9013-33",
         "AVDD 3.3 V from a 500 mA SOT-23-5 LDO: RT9013-33GB (datasheet on file and checked: pin-compatible, theta-JA 250 C/W, "
         f"U39 Tj {facts['rt_tj85']} C at 85 C ambient at the bound), at the cost of more supply noise than the LP5907 "
         "(30 uVrms at 1.5 V out against 6.5 uVrms, PSRR 50 dB at 10 kHz against 65 dB; the LP5907-3.3 is the quiet 3.3 V option "
         f"but runs at {facts['lp3v3_pct']} % of its rating at the bound). Keeping the LP5907-3.0 leaves "
         f"{facts['p_ad9238_max_U39_margin']} mA at the bound."],
        ["VCM bias", "One divider per channel (3.0 mA) or one shared (1.5 mA)", "Per channel, as in the model; both give the same settling and noise."]]
write_csv("decisions.csv", rows)
facts["recommendation_a"] = rows[1][2]
write_csv("changes.csv", [["Change", "Where"],
    ["U8 LTC2292 -> AD9238BSTZ-65 (LQFP-64), straps R91-R93 and R20 removed", "adc sheet, schematic"],
    ["2 x 1 k / 1 k VCM dividers from 3V0 on /ADC_VCMA and /ADC_VCMB", "adc sheet"],
    ["DFS to AVDD (twos complement), SENSE to AGND (VREF 1.0 V, 2 V p-p), SHARED_REF low", "adc sheet"],
    ["Reference, AVDD and DRVDD decoupling, series arrays", "adc sheet"],
    ["A2 only: 12 new nets DA0..DA11 on U30 balls " + facts["port_a_balls"], "adc and fpga sheets"],
    ["U39 option, if you take one", "power sheet"]])

(BUILD / "facts.json").write_text(json.dumps(facts, indent=1))

# ---------------------------------------------------------------- deck
ensure_figures()
SRC = "analysis/16_adc_2rx/sim/"
fx = facts


def tbl(title, csv_name, widths, note, sources, size=10, max_h=4.9):
    widths = [round(w * min(1.0, 12.4 / sum(widths)), 2) for w in widths]
    return {"layout": "table", "title": title, "table": csv_name, "widths": widths, "size": size, "max_h": max_h,
            "note": note, "sources": sources}


def fig(title, f, note, sources, bullets=None):
    d = {"layout": "figure", "title": title, "figure": f, "note": note, "sources": sources}
    if bullets:
        d["bullets"] = bullets
    return d


slides = [
    {"layout": "title", "title": "2-RX ADC change to the AD9238BSTZ-65 (Rev A)",
     "subtitle": "Power budget, A1 and A2 routing study and input check; every placement, pin map and route is a proposal",
     "subtitle_pt": 22},
    {"layout": "bullet", "title": "Result at a glance",
     "bullets": [
         f"Power: U39 (LP5907-3.0) carries {fx['p_ad9238_typ_U39_ma']} mA typical and {fx['p_ad9238_max_U39_ma']} mA at the bound against 250 mA "
         f"({fx['p_ad9238_max_U39_pct']} %); today {fx['p_today_max_U39_ma']} mA. Tj of U39 is {fx['u39_tj85_ad']} C at 85 C ambient (125 C limit).",
         f"Routing: A1 routed {fx['r_a1_routed']} of {fx['r_a1_wanted']} nets without a layout change (open: {fx['r_a1_open']}). A2 routed "
         f"{fx['r_a2_routed']} of {fx['r_a2_wanted']}; every data net routed in: {fx['runs_all_data']}; A2m flexible "
         f"({fx['r_a2mf_routed']} of {fx['r_a2mf_wanted']}) leaves {fx['r_a2mf_open']} open.",
         f"Input: settling 0.5 LSB class ({fx['in_nonlin_ad']} LSB non-linear), common mode {fx['in_cm']} V, dynamic range {fx['dr_loss_band']} dB below the LTC2292 after decimation.",
         "Open for you: A1 or A2, and the U39 option. Nothing under kicad/ or kicad-1rx/ was changed."],
     "note": "Every number is from a datasheet on file (manifest id and page) or from the scripts of analysis/16_adc_2rx (sim/*.json).",
     },
    tbl("Power: load and margin of every rail", "power_rails.csv", [3.4, 1.4, 2.6, 2.6, 1.4, 1.8],
        f"AD9238 AVDD {fx['ad_avdd_typ']} mA typical (575 mW read from the p.13 Fig. 26 graph at 40 MSPS), {fx['ad_avdd_bound']} mA bound (p.4 maximum). DRVDD at {fx['cload_pf']} pF routed load. VCM dividers {fx['vcm_ma']} mA on 3V0.",
        "adi-ad9238-datasheet p.4, p.13, p.18; ti-lp5907-datasheet p.4, p.5; sim/power.json"),
    tbl("Power: junction temperatures", "thermal.csv", [3.6, 1.5, 1.8, 1.8, 1.8, 1.5],
        "U8 dissipation counts all AVDD and DRVDD power. AD9238 junction 54 C/W (p.7).",
        "adi-ad9238-datasheet p.7; ti-lp5907-datasheet; sim/power.json thermal", max_h=3.6),
    tbl("Power: U39 options, JLC stock first", "u39_options.csv", [2.6, 1.0, 0.9, 3.0, 3.0, 1.0, 2.2, 1.2],
        "No Basic or Preferred LDO fits; all are Extended. RT9013 from its datasheet on file; ME6211 noise and PSRR are from the JLC listing until its datasheet is saved (docs/user-fetch.md).",
        "sim/power.json u39_options; ti-lp5907-datasheet p.5; ti-tlv755p-datasheet p.5, p.6; richtek-rt9013-datasheet p.2, p.3, p.4, p.7", size=8, max_h=4.8),
    fig("A1 routes on today's board (proposal)", "route_a1_layers.png",
        f"A1 routed {fx['r_a1_routed']} of {fx['r_a1_wanted']}; longest {fx['r_a1_longest']} mm ({fx['r_a1_longest_net']}).",
        "analysis/16_adc_2rx/sim/route.json run a1; Freerouting 2.5.0"),
    fig("A2 routing, as is (proposal)", "route_a2_layers.png",
        f"A2 routed {fx['r_a2_routed']} of {fx['r_a2_wanted']}; open: {fx['r_a2_open']}.",
        "analysis/16_adc_2rx/sim/route.json run a2"),
    fig("A2m with the flexible placement (proposal)", "route_a2mf_layers.png",
        f"{fx['flex_n_moved']} parts moved ({fx['flex_n_existing']} existing board parts), listed in the report. "
        f"{fx['r_a2mf_routed']} of {fx['r_a2mf_wanted']}; open: {fx['r_a2mf_open']}.",
        "analysis/16_adc_2rx/sim/route.json run a2mf"),
    tbl("Routing: every run", "route_runs.csv", [1.5, 1.4, 3.0, 1.5, 1.2, 0.9, 1.7, 0.9, 1.0],
        "Freerouting 2.5.0, optimizer off, existing copper locked. Signal vias (no GND): new signal vias, and in brackets those with no GND via within 1 mm. The GND open item is a setup artifact (two pours of the scratch copy). DRC: new items against the 2-RX baseline.",
        "analysis/16_adc_2rx/sim/route.json", size=9, max_h=3.6),
    tbl("Routing: new DRC violations per run", "route_drc.csv", [1.3, 2.0, 4.2, 1.5, 1.3, 1.5, 0.7],
        f"New = not in the DRC of kicad/ (2-RX baseline); mask bridges and library warnings are compared as totals (baseline {fx['mask_base']} bridges). Shorts: {fx['shorts_total']} over the five runs. Before routing, {fx['dang_tracks']} "
        f"dangling tracks and {fx['dang_vias']} vias left by the LTC2292 removal ({fx['dang_nets']}) were removed from every scratch board.",
        "analysis/16_adc_2rx/sim/route.json drc.new_by_type, plan.dangling_removed", size=9, max_h=3.4),
    tbl("Flexible placement: parts moved (proposal)", "flex_moves.csv", [1.0, 1.0, 3.6, 3.6, 3.0],
        "A proposal for A2 and A2m; the input-network resistors move toward the U45 jumpers, the DRVDD caps under U8.",
        "analysis/16_adc_2rx/route.py FLEX_V3; sim/route.json plan.flex_changes", size=9, max_h=4.0),
    tbl("Flexible placement: the iterations", "flex_iterations.csv", [0.9, 4.0, 1.7, 1.0, 1.0, 4.2],
        "Iteration 3 is the one in use (rerun on the cleaned boards); the others were routed before the cleanup and are kept for the record.",
        "analysis/16_adc_2rx/sim/route_iterations.json", size=8, max_h=4.4),
    tbl("Run-to-run spread (identical input, two samples)", "route_repeat.csv", [1.3, 3.4, 3.4, 1.3, 1.3, 1.5],
        f"Freerouting is not deterministic: completion differs by up to {fx['rep_max_diff']} nets between samples (A2: {fx['rep_a2']}); "
        f"A1 clock skew {fx['rep_a1_skew']} ps.",
        "analysis/16_adc_2rx/sim/route_iterations.json repeat_cleaned", size=9, max_h=3.6),
    tbl("Routing: what is left open and why", "route_open.csv", [1.8, 2.4, 8.4],
        "Supply and analog links are manual jobs for the real layout; the study's router leaves pour-to-pad links on L3 where no AVDD pour exists.",
        "sim/route.json unrouted_why", size=9, max_h=4.6),
    fig("Routed length per output", "route_lengths.png", "Grey is ADC pin to series resistor, colour is resistor to U30 ball.", "sim/route.json paths", None),
    fig("Proposed pin map on the U30 ball grid", "route_pinmap.png",
        "Port A on bank 35 (VCCO 3V3D) free I/O; every ball is a proposal for par-16 and the firmware constraints.",
        "datasheets/files/amd/xc7a100tftg256pkg.txt; sim/route.json"),
    tbl("Rules and whether each run meets them", "rules.csv", [2.8, 2.6, 2.6, 2.6, 2.4],
        "No IBIS model is on file, so the 1 ns edge is an assumption.",
        "adi-ad9238-datasheet p.6, p.17, p.19, p.23, p.34; sim/route.json", size=9, max_h=4.4),
    tbl("Keep-out: data nets to the clock and analog inputs", "keepout.csv", [1.6, 2.4, 3.0, 1.6, 2.4, 1.0],
        f"Criterion {facts['keep_mm']} mm edge to edge (2 x 0.127 mm, the 3W rule of thumb; a study criterion, not a datasheet number).",
        "sim/route.json keepout; adi-ad9238-datasheet p.17 (qualitative only)", size=10, max_h=3.4),
    fig("Input stage: settling and noise", "adc_input_settling_noise.png",
        f"{fx['n_runs_ltspice']} LTspice runs; one channel reproduces analysis 11 to 0.001 LSB.", "analysis/16_adc_2rx/sim/adc_input.json"),
    tbl("Input check against the LTC2292", "input.csv", [4.4, 1.7, 2.4, 4.2],
        f"Both datasheets define SNR relative to the signal, so 70.3 dBc at -0.5 dBFS is {fx['snr_ad']} dBFS. On analysis 11's reading the loss is {fx['dr_loss_band_a11']} dB (the temporary deck's {fx['deck_repro_band']}).",
        "adi-ad9238-datasheet p.4, p.5, p.15, p.16; adi-ltc2293-2292-2291-datasheet p.3, p.15", size=9, max_h=4.6),
    tbl("Decisions left to you", "decisions.csv", [1.6, 4.4, 6.8],
        "The recommendation is labelled as such; the choice is yours.", "this analysis", size=10, max_h=4.4),
    {"layout": "bullet", "title": "Firmware impact (read only)",
     "bullets": [
         "A1: one 12-bit bus on today's balls L2 ... E2; adc.vhd keeps its rising and falling edge capture; DFS high keeps two's complement. Check which AD9238 channel lands on which edge. CLK_A, CLK_B and MUX_SELECT need length matching (100 ps).",
         "A2: both ports captured on the rising edge, so adc.vhd takes two buses; twelve new constraints in pinout.xdc (" + fx["port_a_balls"] + "); OEB and PDWN stay on B2, P1, B1, N2, or share B2 and B1 (A2m frees N2 and P1).",
         "Either option: the ADC clock stays a shared 40 MHz source, not an FPGA port. Source: docs/directives/fnd-01.md, firmware survey."],
     "note": "The firmware repo is read only in this goal; these are proposals."},
    tbl("What par-16 will change", "changes.csv", [8.0, 4.8], "par-16 applies the schematic change; placement and routing of the real board stay yours.",
        "this analysis", size=11, max_h=3.6),
    {"layout": "steps", "title": "How to reproduce",
     "steps": [
         {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/16_adc_2rx",
          "why": "Runs figures.py on the stored sim/*.json (route.json, adc_input.json, power.json) and writes reports/16_adc_2rx.pdf, .pptx, _ppt.pdf; no simulator needed."},
         {"n": 2, "head": "Rerun the input-stage simulation (LTspice through spicelib)",
          "cmd": "./run --sim sh -c \"xvfb-run -a python3 -u analysis/16_adc_2rx/adc_input.py --sim\"",
          "why": "Then adc_input.py --check writes sim/adc_input.json. The routing study is ./run --native python3 -I analysis/16_adc_2rx/route.py (Freerouting); power.py is the power model."},
         {"n": 3, "head": "Open it in a GUI: no LTspice schematic is kept (Known gaps)",
          "cmd": "./run uv run pytest tests/test_par15_adc.py -q",
          "why": "The netlist is generated in adc_input.py, so there is no .asc to open; the routed boards open in the KiCad PCB Editor. Runbook: analysis/16_adc_2rx/README.md."}],
     "sources": ["analysis/16_adc_2rx/README.md"]},
]
deck ={"template": "reports/templates/CPSL@Duke_Template.pptx", "targets": False, "slides": slides}
(HERE / "deck.yaml").write_text("# Written by figures.py from sim/*.json; edit figures.py, not this file.\n"
                                + yaml.safe_dump(deck, sort_keys=False, width=1000, allow_unicode=True))
print(f"facts {len(facts)}, deck {len(slides)} slides")
