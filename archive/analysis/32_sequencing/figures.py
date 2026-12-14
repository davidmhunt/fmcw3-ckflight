"""Tables, charts, facts and deck.yaml of the power-sequencing report (ana-02, rebuilt to the design-review standard by the
ana-02 audit).

Run by tools/build_report.py with this folder as the working directory. Reads the facts of the stored runs
(sim/facts.json, written by verdicts.py --facts from sim/*.json, limits.py and seqdata.py), the stored waveforms
(sim/traces.json), the start-up runs (sim/startup.json), the change record and the findings register, and writes
build/*.csv, build/*.png, build/facts.json (the numbers writeup.md quotes) and deck.yaml. Every number printed comes from
one fact and is only formatted here; every status follows from a fact and its limit (or its uncertainty); the commentary is
the only text written here. tests/test_sequencing.py searches this file and the deck_*.py modules for typed-in numbers.
No simulator runs here.

The deck: title, purpose, how it was checked, the system picture (the enable chain and the two timing diagrams), the
corners (what varies, the worst case of each result, the anchor), the Methods (deck_methods.py), the results and decisions
(the bottom line by root cause, the decision table, one slide per item, risks and actions) and the Backup.
"""
import csv
import importlib.util
import json
import re
import sys
import types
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

MEETS, MARGINAL, GAP, NOTYET, INFO, DECIDE = "Meets", "Marginal", "Gap", "Not checked yet", "Information", "Decision needed"
MARGINAL_FRAC = 0.10                      # docs/design-review-decks.md: Marginal inside 10 % of a limit
# where powerup.py measures a rail (fractions of its final value): the ramp runs from 1 % to 90 %, a fall ends at 10 %
RAMP_START_FRAC, RAMP_END_FRAC, FALL_FRAC = 0.01, 0.9, 0.1
ZOOM_MS = 10.0                            # the zoom window of the timing diagram (traces.py stores 10.5 ms)
CURRENT_FLOOR_MA = 1e-3                   # the clamp-current charts draw a current below this at it ("under 0.001 mA")


def _load(name, alias=None):
    spec = importlib.util.spec_from_file_location(alias or ("seq32f_" + name), HERE / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


LIM = _load("limits")
CIR = _load("circuits")
CH = _load("deck_charts")
SYS = _load("deck_system")
MET = _load("deck_methods")
M31 = importlib.util.spec_from_file_location("ana01_methods", REPO / "analysis" / "31_power" / "methods.py")
_m31 = importlib.util.module_from_spec(M31)
M31.loader.exec_module(_m31)


def req_numbers():
    out = {}
    for line in (REPO / "docs" / "requirements.md").read_text().splitlines():
        m = re.match(r"\| REQ-(\d\d) \| ([^|]+) \|", line)
        if m:
            out[m.group(2).strip().lower()] = int(m.group(1))
    return out


REQ = req_numbers()
TAG_12V = f"Requirement {REQ['12 v input']}"


def J(name):
    return json.loads((SIM / name).read_text())


def write(name, head, rows):
    with open(BUILD / name, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)


# ---------------------------------------------------------------------------------------------------- the data
FACTS = J("facts.json")
S = {k: v["value"] for k, v in FACTS.items()}
su, TR, pu = J("startup.json"), J("traces.json"), J("powerup.json")
register = {f["id"]: f for f in rf.load()}
CASE_RAILS, CASE_PINS, CASE_DOWN = TR["roles"]["rails_up"], TR["roles"]["pins_up"], TR["roles"]["down"]
VARIANT_NAMES = (("none", "as built"), ("f3a", "clock divider"), ("f4e", "clamp diodes"), ("en", "enables from 3V0"),
                 ("chosen", "divider and diodes"), ("all", "all three"))


def f(key, nd=1):
    """A fact, formatted with nd decimals."""
    return f"{S[key]:.{nd}f}"


def fa(key, nd=1):
    """The size of a fact (an excess quoted as 'over' is stored as a negative margin)."""
    return f"{abs(S[key]):.{nd}f}"


def fs(key, nd=2):
    return f"{S[key]:+.{nd}f}"


PINLIM = f"VDD + {f('lim_pin_over_v')} V"
PIN_TYPE = LIM.LIMIT_TYPE["abs_over_v"]


def judge(margin, uncertainty=0.0, scale=None):
    """The status of a result: Gap outside the limit, Marginal within the model's uncertainty of it (either side) or inside
    the marginal fraction of the limit's scale, Meets otherwise."""
    if abs(margin) <= uncertainty:
        return MARGINAL
    if margin < 0:
        return GAP
    if scale is not None and margin < MARGINAL_FRAC * scale:
        return MARGINAL
    return MEETS


def words(tag):
    """A case of the corner set in words."""
    p = tag.split("_")
    out = []
    sup = {"supE": "both supervisors early", "supL": "both supervisors late", "supEL": "U50 early, U51 late", "supLE": "U50 late, U51 early"}
    if p[0] in sup:
        out.append(sup[p.pop(0)])
    sp = {"f": "fast", "s": "slow"}
    out.append(f"U17 {sp[p[0][-1]]}, U18 and U19 {sp[p[1][-1]]}, regulators {sp[p[2][-1]]}")
    out.append({"if0": "IF off", "iffs": "IF at full scale"}[p[3]])
    out.append({"ti": "U39 sinks", "nosink": "U39 does not sink"}[p[4]])
    return "; ".join(out)


# ---------------------------------------------------------------------------------------------------- statuses
LEFT_A = [S["left_bat_weak_analog_down_v"], S["left_bat_strong_analog_down_v"], S["left_clamp_weak_analog_down_v"], S["left_clamp_strong_analog_down_v"]]
LEFT_C = [S["left_bat_weak_clock_down_v"], S["left_bat_strong_clock_down_v"], S["left_clamp_weak_clock_down_v"], S["left_clamp_strong_clock_down_v"]]
LEFT_LO, LEFT_HI = min(LEFT_A + LEFT_C), max(LEFT_A + LEFT_C)
LEFT_TYP = -min(S["port_all_analog_down_margin_v"], S["port_all_clock_down_margin_v"])
ST = {
    "pins": judge(S["port_none_analog_up_margin_v"]),
    # the margin of what the fixes leave against the spread of the diode models
    "leftover": judge(-LEFT_TYP, uncertainty=max(LEFT_HI - LEFT_TYP, LEFT_TYP - LEFT_LO)),
    "f3a": judge(S["clk_before_2pct_margin_v"]),
    "criterion": DECIDE,
    "ramp": judge(S["margin_ramp_1v8_none_ms"]),
    # the headline is the margin at the rated temperature (local typical); IADJ has no published maximum, so the margin's
    # uncertainty is not bounded: Marginal (the local worst puts the dividers above their rating and is reported, not judged)
    "u51": MARGINAL if S["u51_margin_local_typ_mv"] >= 0 else GAP,
    "adj": judge(S["margin_adj_v"]),
    "r3v3d": DECIDE,                      # a typical-only start-up against a specification: accept or change, the user's
    "order": DECIDE,                      # a recommendation of the FPGA's datasheet
    "notyet": NOTYET,
    "rest": MEETS,
}
# ana-02 audit fix: the survey's cross-rail rows (sim/survey.json), each a finding of the register
_SVJ = json.loads((SIM / "survey.json").read_text())
SV, SV_CORNERS = _SVJ["rows"], _SVJ["corners"]
T7 = SV["t7_1v8"]           # the 1V8 ramp (DS181 Table 7 reading): the headline is the worst inside the parts' ratings
XR = {"adf": SV["d3v3d_over_3v3a_down"], "vp": SV["d3v3a_over_5v_down"], "pa": SV["d3v3d_over_5v_down"],
      "u21": SV["d10v_over_12v_down"], "body": SV.get("u21_body", {}), "mux": SV["d3v3a_over_3v3d_up"]}
FID = {"adf": "P37", "vp": "P38", "u21": "P39", "mux": "P40", "pa": "P41"}      # docs/findings.md rows of the survey's findings
ST.update(xrail=judge(-max(XR[k]["over_v"] for k in ("adf", "vp", "pa"))), u21rev=judge(-XR["u21"]["over_v"]),
          muxout=judge(-XR["mux"]["over_v"]))
# One value per quantity (ana-02 audit review fix): the 1V8 ramp of record is the survey's, the worst inside the parts' ratings
# (the local typical temperature); the 48-case set's 60.8 ms exists only on the local-worst board, above the dividers' rating, and is
# quoted only as that labelled clause (RAMP_LW).
RAMP_HI, RAMP_LO, RAMP_CASE = T7["worst"], T7["fast"]["worst"], T7["corner"]
RAMP_AMB, RAMP_TYP, RAMP_LW = T7["ambient"], T7["typ"], T7["local_worst"]
RAMP_OVER_PCT = 100.0 * (RAMP_HI / S["lim_ramp_hi_ms"] - 1.0)
RAMP_MARGIN = S["lim_ramp_hi_ms"] - RAMP_HI
ST["ramp"] = judge(RAMP_MARGIN)
RAMP_LW_CLAUSE = f"{RAMP_LW:.1f} ms only on the local-worst board, where the dividers are above their rating (not judged)"
# The bottom line's rows by root cause, counted here so the deck and the writeup's summary quote the same numbers (one source)
BOTTOM = {"pins": "the converter's pins as built", "leftover": "what the three fixes leave at removal", "f3a": "the clock pin in steady state",
          "criterion": "the clamp-current criterion", "ramp": "the 1V8 ramp", "r3v3d": "the 3V3D ramp", "order": "the order at removal",
          "xrail": "the PLL and PA pins at removal", "adj": "the ADJ pins at removal", "u21rev": "U21's output above its input",
          "u51": "U51's release", "muxout": "MUXOUT before VCCO", "notyet": "four results that wait for data", "rest": "everything else"}
STATUS_WORD = {"Gap": "gap", "Marginal": "marginal", "Decision needed": "decision for you", "Not checked yet": "waits for data", "Meets": "meets"}


def bottom_counts():
    return {s: sum(ST[k] == s for k in BOTTOM) for s in (GAP, MARGINAL, DECIDE, NOTYET, MEETS)}


def bottom_group_text(group):
    return "; ".join(f"{BOTTOM[k]} ({STATUS_WORD[ST[k]]})" for k in BOTTOM if GROUP[k] == group)
GROUP = {"ramp": "Ramp", "r3v3d": "Ramp", "order": "Removal", "xrail": "Removal",
         "adj": "Regulator", "u21rev": "Regulator", "u51": "Regulator", "pins": "ADC", "leftover": "ADC",
         "f3a": "ADC", "criterion": "ADC", "muxout": "Other", "notyet": "Other", "rest": "Other"}
ST_FIX = {"en": DECIDE, "f4e": DECIDE}
C_NS = None
# the tree model against the analytic engine: the largest absolute difference of the 90 % times (timing.agreement is signed)
AGREE_RAIL, AGREE_MS = max(((r, abs(S[f"agree_t90_{r.lower()}_ms"])) for r in ("1V0", "1V8", "3V3D")), key=lambda x: x[1])
# the power-up order counted over the cases where every rail came up; the removal pairs over the cases where both rails came up
N_ALL_UP, N_NEVER_UP = S["n_all_up_none"], S["never_up_none"]


def order_up_text():
    """The power-up order, as a count over the cases where every FPGA rail came up, and what happens in the others."""
    return (f"1V0, 1V8, 3V3D in {S['order_up_ok_none']} of the {N_ALL_UP} cases where every rail came up; "
            f"in the other {N_NEVER_UP} 3V3D never comes up (U51 does not release)")


# ---------------------------------------------------------------------------------------------------- the report's facts
def report_facts():
    """The numbers writeup.md quotes ({{fact:key}}), each one fact of sim/facts.json formatted."""
    F = {
        "n_cases": S["n_cases_main"], "n_cases_fix": S["n_cases_port_none"],
        "t90_1v0": f"{f('t90_1v0_none_lo_ms')} to {f('t90_1v0_none_hi_ms')}",
        "t90_1v8": f"{f('t90_1v8_none_lo_ms', 0)} to {f('t90_1v8_none_hi_ms', 0)}",
        "t90_3v3d": f"{f('t90_3v3d_none_lo_ms', 0)} to {f('t90_3v3d_none_hi_ms', 0)}",
        "gap_1v0_1v8_min": f("gap_1v0_1v8_min_none_ms"), "gap_1v8_3v3d_min": f("gap_1v8_3v3d_min_none_ms"),
        "ramp_1v0": f"{f('ramp_1v0_none_lo_ms')} to {f('ramp_1v0_none_hi_ms')}",
        "ramp_1v8_hi": f"{RAMP_HI:.1f}", "ramp_1v8_lo_bound": f"{RAMP_LO:.1f}", "ramp_1v8_over_pct": f"{RAMP_OVER_PCT:.0f}",
        "ramp_1v8_amb": f"{RAMP_AMB:.1f}", "ramp_1v8_typ": f"{RAMP_TYP:.1f}", "ramp_1v8_lw": f"{RAMP_LW:.1f}",
        "u51_typ_mv": fs("u51_margin_typ_mv", 1), "u51_amb_mv": fs("u51_margin_ambient_mv", 1),
        "u51_lt_mv": fs("u51_margin_local_typ_mv", 1), "u51_lw_mv": fs("u51_margin_local_worst_mv", 1),
        "u51_iadj_mv": f("u51_iadj_shift_mv", 1), "n_never_lw": S["never_up_none"],
        "bl_rows": len(BOTTOM), "bl_gap": bottom_counts()[GAP], "bl_marg": bottom_counts()[MARGINAL], "bl_dec": bottom_counts()[DECIDE],
        "bl_notyet": bottom_counts()[NOTYET], "bl_meets": bottom_counts()[MEETS],
        **{f"bl_{g.lower()}": bottom_group_text(g) for g in ("Ramp", "Removal", "Regulator", "ADC", "Other")},        "ramp_3v3d_lo": f("ramp_3v3d_none_lo_ms", 3), "ramp_3v3d_hi": f("ramp_3v3d_none_hi_ms", 3),
        "win_lo": f"{S['lim_ramp_lo_ms']:g}", "win_hi": f("lim_ramp_hi_ms", 0),
        # by hand at the rated temperature (the local typical board); the local-worst board's 11.1 / 60.3 ms are above the rating
        "t90_hand_fast": f("u23_t90_local_typ_fast_ms"), "t90_hand_typ": f("u23_t90_typ_ms"), "t90_hand_slow": f("u23_t90_local_typ_slow_ms"),
        "tau_u23": " / ".join(f(k) for k in ("u23_tau_local_typ_fast_ms", "hand_base_u23_tau_typ_ms", "u23_tau_local_typ_slow_ms")),
        "fig24_model": f("fig24_model_ms", 2), "fig24_figure": f("fig24_figure_ms", 2), "fig24_hand": f("fig24_hand_ms", 2),
        "fig24_rms_mv": f("fig24_rms_mv", 0), "fig23_t90": f("fig23_model_ms", 2),
        "u50_lo": f("u50_release_none_lo_ms", 0), "u50_hi": f("u50_release_none_hi_ms", 0),
        "vcco_max": f("vcco_minus_vccaux_max_none_v", 2), "vcco_lim": f"{S['lim_vcco_vccaux_v']:g}",
        "off_1v8_1v0": f("off_1v8_after_1v0_none_ms"), "n_off_bad": S["n_off_bad_none"],
        "order_up_ok": S["order_up_ok_none"], "n_all_up": N_ALL_UP, "never_up": N_NEVER_UP,
        "n_off_1v8": S["n_off_1v8_after_1v0_none"], "n_both_1v8": S["n_both_up_1v8_1v0_none"],
        "n_off_3v3d": S["n_off_3v3d_after_1v0_none"], "n_both_3v3d": S["n_both_up_3v3d_1v0_none"],
        "off_3v3d_1v0": f("off_3v3d_after_1v0_none_ms"),
        "r3v3d_c_typ": f("ramp_3v3d_typ_c_uf"), "r3v3d_icap": f("ramp_3v3d_typ_icap_peak_a"), "r3v3d_iavail": f("ramp_3v3d_iavail_a"),
        "r3v3d_tilim": f("ramp_3v3d_typ_tilim_ms", 3), "r3v3d_tilim_max": f("ramp_3v3d_max_tilim_ms", 2),
        "r3v3d_noilim": f("ramp_3v3d_typ_noilim_ms", 3), "isc": f("ld_isc_a"),
        "ain_up_over": fa("port_none_analog_up_margin_v", 2), "ain_dn_over": fa("port_none_analog_down_margin_v", 2),
        "ain_up_ma": f("port_none_analog_up_i_ma", 0), "ain_dn_ma": f("port_none_analog_down_i_ma", 1),
        "ain_up_ms": f"{S['pin_ainpa_up_tover_none_us'] / 1000:.1f}",
        "clk_dn_over": fa("port_none_clock_down_margin_v", 2), "clk_dn_ma": f("port_none_clock_down_i_ma", 0),
        "ctl_dn_over": fa("port_none_control_down_margin_v", 2), "ctl_dn_ma": f("port_none_control_down_i_ma", 2),
        "clamp_lim_ma": f("lim_clamp_latchup_ma", 0),
        "all_ain_up": f("port_all_analog_up_margin_v", 2), "all_ain_dn": f("port_all_analog_down_margin_v", 2),
        "bat_dn_ma": f("port_f4e_bat_down_ma", 0),
        "clk_nom_before": f("clk_before_nom_margin_v", 3), "clk_2_before": f("clk_before_2pct_margin_v", 3),
        "clk_2_f3a": f("clk_f3a_2pct_margin_v", 3),
        "clk_hi_lo": f("clk_f3a_hi_min_v", 2), "clk_hi_hi": f("clk_f3a_hi_max_v", 2),
        "clk_pw": f("clk_f3a_pw_min_ns"), "clk_pw_lim": f("lim_clk_pw_ns", 0),
        "u6_ma": f("clk_u6_ma"), "clk_hand": f("clk_hand_v", 2),
        "en_start_en": f"{f('port_en_en_start_lo_ms', 2)} to {f('port_en_en_start_hi_ms', 2)}",
        "c97_ramp_lo": f("opt_c97_ramp_1v8_lo_ms"), "c97_ramp_hi": f("opt_c97_ramp_1v8_hi_ms"),
        "c_min_for_02": f("c97_min_for_lo_nf"),
        "noise_u23_nom": f("noise_corner_base_hz"), "noise_u23_opt": f("noise_corner_c97_hz"),
        "usb_vth": f"{f('usb_vth_lo_v', 2)} to {f('usb_vth_hi_v', 2)}", "usb_rth_k": f("usb_rth_kohm"),
        "usb_i_ma": f("usb_i_ma"), "usb_load_ma": f"{f('usb_load_lo_ma', 2)} to {f('usb_load_hi_ma', 2)}",
        "bo_u50": f("bo_u50_vit_min_v", 3), "bo_u51": f("bo_u51_vit_min_v", 3), "bo_tau": f("bo_tau_ms"),
        "bo_res": f("bo_v_residual_v", 2), "bo_short": f("bo_ramp_shorter_pct", 0), "bo_ramp_lo": f("bo_ramp_1v8_lo_after_ms"),
        "flash_ready": f("flash_ready_ms", 3), "flash_margin": f("flash_margin_ms"), "pa_en_v": f("pa_en_v", 2),
        "inrush_j": f("inrush_mj", 2), "inrush_a": " / ".join(f(k, 0) for k in ("inrush_0p5uh_a", "inrush_1p0uh_a", "inrush_2p0uh_a")),
        "dip_i": f("dip_i_avg_a", 2), "dip_us": f("dip_t_slew_us"), "dip_v": f("dip_dip_bound_v", 2), "dip_c": f("dip_c3v8_min_uf"),
        "bat_fdm": f"{f('bat_fdm_mhz', 2)} to {f('bat_fdm_with_mhz', 2)}", "bat_leak85": f("bat_leak85_mv"),
        "bat_leak125": f("bat_leak125_mv", 0), "bat_clk_rc": f("bat_clk_rc_ns", 2),
        "ovdd_dn_max": f("ovdd_dn_max_v", 2), "ovdd_dn_ms": f("ovdd_dn_ms"), "vdd_up_max": f("vdd_up_max_v"),
        "ovdd_steady": f("ovdd_steady_v", 2), "u39_back": f("u39_back_v", 2), "uc_cases": S["n_cases_uncovered"],
    }
    return F


# ---------------------------------------------------------------------------------------------------- tables
def checks(F):
    """One row per check: the limit with its type, the worst case over the corner set, the status, the source."""
    lo, hi = S["lim_ramp_lo_ms"], S["lim_ramp_hi_ms"]
    rt = LIM.LIMIT_TYPE["ramp_ms"]
    rows = [
        ["Power-up order 1V0, then 1V8, then 3V3D (90 % points)", f"in this order ({LIM.LIMIT_TYPE['power_on_order']})",
         f"in order in {S['order_up_ok_none']} of the {N_ALL_UP} cases where every rail came up (3V3D never up in {N_NEVER_UP}); "
         f"gaps of at least {f('gap_1v0_1v8_min_none_ms')} and {f('gap_1v8_3v3d_min_none_ms')} ms",
         MEETS if S["order_up_ok_none"] == N_ALL_UP else GAP, "DS181 p.8"],
        ["Ramp time of 1V0 (U17)", f"{lo:g} to {hi:.0f} ms ({rt})", f"{f('ramp_1v0_none_lo_ms')} to {f('ramp_1v0_none_hi_ms')} ms",
         MEETS if S["ramp_1v0_none_ok"] else GAP, "DS181 Table 7 p.9"],
        ["Ramp time of 1V8 (U23, C97 charging through R45)", f"{lo:g} to {hi:.0f} ms ({rt})",
         f"{RAMP_LO:.1f} to {RAMP_HI:.1f} ms ({RAMP_OVER_PCT:.0f} % over; {RAMP_LW_CLAUSE})", ST["ramp"], "DS181 Table 7 p.9"],
        ["Ramp time of 3V3D (U25, no bypass)", f"{lo:g} to {hi:.0f} ms ({rt})", f"{f('ramp_3v3d_none_lo_ms', 3)} to {f('ramp_3v3d_none_hi_ms', 3)} ms",
         ST["r3v3d"], "DS181 Table 7 p.9"],
        ["U51 release below the lowest final 1V8", "release level under the rail (TPS3808 maximum)",
         f"{fs('u51_margin_local_typ_mv', 1)} mV at the rated temperature ({fs('u51_margin_local_worst_mv', 1)} mV only above it), +-{f('u51_iadj_shift_mv', 1)} mV with the ADJ current", ST["u51"], "TPS3808 p.3, p.6"],
        ["Supervisor release after the threshold (U50, U51)", f"{f('sup_td_lo_ms', 0)} to {f('sup_td_hi_ms', 0)} ms (datasheet)",
         f"{f('u50_release_none_lo_ms')} to {f('u50_release_none_hi_ms')} ms into the run", INFO, "TPS3808 p.7"],
        ["VCCO minus VCCAUX", f"at most {S['lim_vcco_vccaux_v']:g} V ({LIM.LIMIT_TYPE['vcco_minus_vccaux_v']})",
         f"{f('vcco_minus_vccaux_max_none_v', 2)} V peak", judge(S["margin_vcco_v"]), "DS181 p.8"],
        ["12 V removal: rails fall in the reverse order", f"3V3D, 1V8, 1V0 ({LIM.LIMIT_TYPE['power_on_order']})",
         f"wrong in {S['n_off_bad_none']} of {S['n_cases_main']} cases; 1V8 up to {f('off_1v8_after_1v0_none_ms')} ms after 1V0; 3V3D after 1V0 in "
         f"{S['n_off_3v3d_after_1v0_none']} of the {S['n_both_up_3v3d_1v0_none']} cases where it came up", ST["order"], "DS181 p.8"],
        ["Analog pins inside the limit, power-up", f"{PINLIM} ({PIN_TYPE})", f"{fa('port_none_analog_up_margin_v', 2)} V over", ST["pins"], "LTC2292 p.2"],
        ["Analog pins inside the limit, 12 V removal", f"{PINLIM} ({PIN_TYPE})", f"{fa('port_none_analog_down_margin_v', 2)} V over", ST["pins"], "LTC2292 p.2"],
        ["Clock and MUX inside the limit, 12 V removal", f"{PINLIM} ({PIN_TYPE})", f"{fa('port_none_clock_down_margin_v', 2)} V over", ST["pins"], "LTC2292 p.2"],
        ["Output enable and shutdown inside the limit, 12 V removal", f"{PINLIM} ({PIN_TYPE})", f"{fa('port_none_control_down_margin_v', 2)} V over",
         ST["pins"], "LTC2292 p.2"],
        ["Analog pin clamp current", f"none ({f('lim_clamp_latchup_ma', 0)} mA is a {LIM.LIMIT_TYPE['i_clamp_analog_a']})",
         f"analog {f('port_none_analog_up_i_ma', 0)} mA, clock {f('port_none_clock_down_i_ma', 0)} mA", DECIDE, "LTC2292 p.5 Note 3"],
        ["Clock high level, steady state", f"{PINLIM} ({PIN_TYPE})", f"{fs('clk_before_2pct_margin_v')} V at supplies +-2 %", ST["f3a"], "LTC2292 p.2"],
        ["ADJ pins of U22, U23, U24 at removal", f"at least {f('lim_adj_v', 1)} V (absolute maximum)", f"down to {f('adj_u24_min_v', 2)} V", ST["adj"], "LD39200 p.5"],
        ["With the three fixes: pins at removal", f"{PINLIM} ({PIN_TYPE})", f"{LEFT_TYP:.2f} V over ({LEFT_LO:+.2f} to {LEFT_HI:+.2f} V over the diode models)",
         ST["leftover"], "LTC2292 p.2"],
    ]
    write("checks.csv", ["Check", "Limit", "Worst case", "Result", "Source"], rows)
    half = (len(rows) + 1) // 2               # the deck shows it on two Backup slides
    write("checks_a.csv", ["Check", "Limit", "Worst case", "Result", "Source"], rows[:half])
    write("checks_b.csv", ["Check", "Limit", "Worst case", "Result", "Source"], rows[half:])
    F["n_checks"] = len(rows)
    F["n_checks_gap"] = sum(r[3] == GAP for r in rows)
    F["n_checks_meets"] = sum(r[3] == MEETS for r in rows)
    F["n_checks_info"] = sum(r[3] in (INFO, NOTYET, MARGINAL) for r in rows)
    F["n_checks_decide"] = sum(r[3] == DECIDE for r in rows)
    return rows


def correction_rows():
    """The correction note of docs/board-changes.md: each statement of the single-receiver analysis, old and new."""
    text = (REPO / "docs" / "board-changes.md").read_text()
    note = text.split("## Correction note, 2026-12-09 (ana-02)", 1)[1].split("\n## ", 1)[0]
    rows = []
    for ln in note.splitlines():
        if ln.startswith("| ") and not ln.startswith("| Row above") and not ln.startswith("|---"):
            rows.append([c.strip() for c in ln.strip().strip("|").split("|")])
    return rows


def tables(F):
    checks(F)
    lt = [list(r) for r in LIM.table()]
    write("limits_used.csv", ["Limit", "Value", "Unit", "Source", "Status", "Type"], lt)
    half = (len(lt) + 1) // 2                 # the deck shows it on two Backup slides, without the status column
    for name, part in (("limits_a.csv", lt[:half]), ("limits_b.csv", lt[half:])):
        write(name, ["Limit", "Value", "Unit", "Source", "Type"], [[r[0], r[1], r[2], r[3], r[5]] for r in part])
    br = []
    for reg, rail in (("u22", "5V"), ("u23", "1V8"), ("u24", "3V3A")):
        br.append([f"{reg.upper()} {rail}", f"{S[f'hand_base_{reg}_rtop_ohm'] / 1e3:g}k",
                   " / ".join(f(f"hand_base_{reg}_c_{c}_nf", 0) for c in ("fast", "typ", "slow")),
                   " / ".join(f(f"hand_base_{reg}_tau_{c}_ms") for c in ("fast", "typ", "slow")),
                   " / ".join(f(f"hand_base_{reg}_t90_{c}_ms") for c in ("fast", "typ", "slow")),
                   " / ".join(f(f"hand_c97_{reg}_t90_{c}_ms") for c in ("fast", "typ", "slow")) if reg == "u23" else "unchanged"])
    write("bypass.csv", ["Regulator, rail", "R1 (ohm)", "CBYP fast / typ / slow (nF)", "tau fast / typ / slow (ms)", "90 % as built (ms)",
                         f"90 % with C97 at {f('opt_c_nf', 0)} nF (ms)"], br)
    orows = []
    for vn, lab in (("base", "as built"), ("c97", "C97 smaller"), ("c96", "C96 smaller"), ("c99", "C99 smaller"), ("all3", "all three smaller")):
        lo, hi = S[f"opt_{vn}_ramp_1v8_lo_ms"], S[f"opt_{vn}_ramp_1v8_hi_ms"]
        orows.append([lab, f"{lo:.1f} to {hi:.1f}", "inside" if S["lim_ramp_lo_ms"] <= lo and hi <= S["lim_ramp_hi_ms"] else "outside",
                      f(f"opt_{vn}_t90_1v8_hi_ms")])
    write("options.csv", ["Option", "1V8 ramp (ms)", "against the window", "1V8 at 90 %, latest (ms)"], orows)
    frows = []
    for r in csv.DictReader((HERE / "port_rows.csv").open()):
        frows.append([r["fix"], r["parts"][:120], r["pins_nets"][:100], r["margin_without"][:150], r["margin_with"][:150]])
    write("fixes.csv", ["Fix", "Parts", "Pins and nets", "Margin without", "Margin with"], frows)
    write("model_parts.csv", ["Model part", "KiCad refdes", "Sheet", "What it stands for"], [list(x) for x in CIR.MODEL_PARTS])
    prow = []
    for vn, lab in VARIANT_NAMES:
        prow.append([lab] + [fs(f"port_{vn}_{g}_{ph}_margin_v") for g in ("analog", "clock", "control") for ph in ("up", "down")]
                    + [f"{max(S[f'port_{vn}_analog_up_i_ma'], S[f'port_{vn}_analog_down_i_ma']):.3g}"])
    write("pins.csv", ["Fix set", "Analog up", "Analog removal", "Clock up", "Clock removal", "Enable up", "Enable removal", "Analog clamp (mA)"], prow)
    write("corrections.csv", ["Row of the change record", "Statement (single-receiver analysis)", "Was", "Now on the 2-RX"], correction_rows())
    write("findings.csv", ["ID", "Status", "Sev", "What"], [[i, register[i]["status"], register[i]["severity"], register[i]["what"]]
                                                           for i in ["P3"] + ["P%d" % n for n in range(23, 33)] + ["N4", "N5", "N6"]
                                                           if i in register])
    corner_rows = [[f"{S['n_cases_main']} as built", f"{S['n_power_corners']} power corners x IF off and full scale x U39 two ways, and {S['n_cases_sup']} supervisor-end cases"]]
    write("case_counts.csv", ["Set", "Made of"], corner_rows)


# ---------------------------------------------------------------------------------------------------- the deck
class Pos(dict):
    """Slide numbers by key: a placeholder until the slide list is assembled."""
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


def namespace():
    return types.SimpleNamespace(S=S, f=f, TR=TR, su=su, HERE=HERE, REPO=REPO, BUILD=BUILD, CASE_RAILS=CASE_RAILS, CASE_PINS=CASE_PINS,
                                 CASE_DOWN=CASE_DOWN, RAMP_START_FRAC=RAMP_START_FRAC, RAMP_END_FRAC=RAMP_END_FRAC, FALL_FRAC=FALL_FRAC,
                                 ZOOM_MS=ZOOM_MS, CURRENT_FLOOR_MA=CURRENT_FLOOR_MA, VARIANT_NAMES=VARIANT_NAMES,
                                 block_diagram=_m31.block_diagram, RAMP_1V8=(RAMP_LO, RAMP_HI))


def deck():
    C = namespace()
    P = Pos()
    # the bottom line by root cause (ana-02 audit fix): ramp times, cross-rail interfaces at removal, regulator pins, ADC pins, other
    ORDER = ["ramp", "r3v3d", "order", "xrail", "adj", "u21rev", "u51", "pins", "leftover", "f3a", "criterion", "muxout", "notyet", "rest"]
    N = {k: i for i, k in enumerate(ORDER, 1)}
    DEC = ["en", "f4e", "leftover", "f3a", "criterion", "ramp", "u51", "adj", "r3v3d", "order", "xrail", "u21rev", "muxout"]
    D = {k: i for i, k in enumerate(DEC, 1)}
    floor = f"{CURRENT_FLOOR_MA:g}"
    n = S["n_cases_main"]
    slides = []

    def add(key, s):
        slides.append((key, s))

    def item(key, title, status, rows, figure, caption, sources):
        return {"layout": "summary", "title": title, "pills": [f"Result: {status}"], "tag": TAG_12V, "rows": rows, "size": 12,
                "gap": 0.08, "val_w": 6.2, "fig_h": 4.6, "figure": figure, "caption": caption, "sources": sources}

    def R(finding, why, result, limit, margin, how, options, rec, status):
        return [["Finding", finding], ["Why it matters", why], ["Result", result], ["Limit", limit], ["Margin", margin],
                ["How obtained", how], ["Options", options], ["Recommendation", rec], ["Status", status]]

    def mref(k):
        return f"Method {k}: {MET.EVALS[k - 1][0]}, slide @@m{k}@@"

    # ---- opening
    add("title", {"layout": "title", "title": "Power sequencing of the FMCW3 2-RX radar board", "subtitle": "Prepared by: David Hunt", "subtitle_pt": 22})
    add("purpose", {"layout": "summary", "title": "Purpose and scope of the sequencing review", "val_w": 10.0, "size": 12.5, "rows": [
        ["This review", "How the 2-RX board's rails come up and go down: the order and ramp of the FPGA's rails, the supervisors, and what the ADC's pins see while its supply is absent, with every regulator as fitted."],
        ["Not covered", "Steady-state ripple and noise (the supply-noise analysis); the shelved single-receiver board."],
        ["Evaluations", [f"{i}. {nm}: {w}." for i, (nm, w) in enumerate(MET.EVALS, 1)]],
        ["Reading order", "How it was checked, the system picture and the corners; the methods one by one; then the results and the decisions asked of you."]],
        "sources": "analysis/32_sequencing (runbook README.md); docs/design-review-decks.md"})
    for key, s in survey_slides():      # the Survey section follows the purpose (ana-02 audit; docs/design-review-decks.md)
        add(key, s)
    add("method", {"layout": "method", "title": "How it was checked", "steps": [
        {"head": "Read the board", "lines": ["Part values, enables and pull-ups from today's netlist", "Load of each rail from the power analysis",
                                             "Limits from the datasheets, each with its type"]},
        {"head": "Model it", "lines": ["Each regulator alone, by hand and in LTspice", "The whole tree through power-up and 12 V removal",
                                       "Each proposed fix added to the netlist"]},
        {"head": "Judge at the corners", "lines": [f"{n} cases as built: power corners, IF drive, U39, supervisor ends",
                                                   f"12 V applied in {f('asm_tr12_ms')} ms, removed at once (assumed)", "The worst case over the cases beside each limit"]}],
        "rule_head": ["Status", "Means", "What follows"], "rules": [
        [MEETS, "inside its limit at the worst case", "nothing"],
        [MARGINAL, f"within {MARGINAL_FRAC:.0%} or the uncertainty of a limit", "the uncertainty is shown"],
        [GAP, "outside a limit at the worst case", "a decision with options"],
        [DECIDE, "a recommendation, a missing limit, or a proposed fix", "a row of the decision table"],
        [NOTYET, "a number is missing", "named in Risks and actions"]],
        "sources": "analysis/32_sequencing/README.md; limits.py; seqdata.py; docs/design-review-decks.md"})
    # ---- the system picture: the enable chain as built, then the two timing diagrams
    marks = {"u8": [(N["pins"], ST["pins"]), (N["leftover"], ST["leftover"]), (N["criterion"], ST["criterion"])],
             "r_u25": [(N["f3a"], ST["f3a"]), (N["notyet"], ST["notyet"])], "u23": [(N["ramp"], ST["ramp"])], "u51": [(N["u51"], ST["u51"])],
             "u22": [(N["adj"], ST["adj"])], "u25": [(N["r3v3d"], ST["r3v3d"])], "u17": [(N["order"], ST["order"])]}
    SYS.draw(C, marks, BUILD / "system.png")
    add("system", {"layout": "figure", "title": "System picture: the enable chain as built", "figure": "system.png",
                   "bullets": [f"Drawn from the netlist, no fix applied. Numbers are the rows of the bottom line (slide @@bottom@@); currents are the typical load of each rail. "
                               f"The ADC's analog pins are driven from 3V3A, its clock and enable pins from 3V3D, while its own supply 3V0 comes from U39."],
                   "sources": "analysis/32_sequencing/powerup.py (the as-built netlist), sim/powerup_asbuilt.cir; sim/facts.json (loads)"})
    add("timing_up", {"layout": "figure", "title": "System picture: timing at power-up", "figure": "timing_up.png",
                      "bullets": [f"1V8 takes longer than its {f('lim_ramp_hi_ms', 0)} ms ramp limit at the slow corner; 3V3A comes up before 3V0 and the analog inputs go "
                                  f"{fa('port_none_analog_up_margin_v', 2)} V over for {S['pin_ainpa_up_tover_none_us'] / 1000:.1f} ms (red); with the fixes they stay {f('port_all_analog_up_margin_v', 2)} V inside."],
                      "sources": "analysis/32_sequencing/sim/traces.json (traces.py); the cases are the slow power corner and the worst power-up case of sim/powerup.json"})
    add("timing_down", {"layout": "figure", "title": "System picture: timing at 12 V removal", "figure": "timing_down.png",
                        "bullets": [f"1V0 falls first and 1V8 stays up {f('off_1v8_after_1v0_none_ms')} ms longer; the analog, clock and enable pins go up to "
                                    f"{fa('port_none_analog_down_margin_v', 2)} V over as built, and with all three fixes still {LEFT_TYP:.2f} V over (amber): a diode drop."],
                        "sources": "analysis/32_sequencing/sim/traces.json (traces.py); the worst removal case of sim/powerup.json"})
    # ---- the corners
    # one corner table (ana-02 audit review fix): the survey's (sim/survey.json#corners, the writeup's Survey section); this slide is
    # generated from it, so the two cannot differ
    def plain(s):
        """A cell of the survey's table as a slide reads it: file paths by their names, row ids dropped (the writeup keeps both)."""
        s = re.sub(r"(?:[\w.*-]+/)+([\w.*-]+)\.(?:py|csv|md|yaml|json|pdf)", lambda m: m.group(1).replace("_", " "), s)
        return re.sub(r"\s*\((?:the )?rows? [a-z0-9_, ]+\)", "", s)
    per = 6
    pages = [SV_CORNERS[i:i + per] for i in range(0, len(SV_CORNERS), per)]
    for k, page in enumerate(pages, 1):
        add("corners" if k == 1 else f"corners{k}",
            {"layout": "table", "title": f"Corners: what varies, {n} cases ({k} of {len(pages)})", "size": 12,
             "max_h": 5.3, "head": ["Factor", "Range (typical and worst)", "Source", "Used in"], "widths": [2.6, 5.0, 2.6, 2.4],
             "rows": [[plain(c[k]) for k in ("parameter", "range", "source", "used_in")] for c in page],
             "sources": "analysis/32_sequencing/survey.py (corner_table, sim/survey.json#corners); the corner table of the writeup's Survey section"})
    wr = [["Longest 1V8 ramp (inside the parts' ratings)", RAMP_CASE, f"{RAMP_HI:.1f} ms against {f('lim_ramp_hi_ms', 0)} ms"],
          ["Shortest 1V8 ramp", SV["t7_1v8"]["fast"]["corner"], f"{RAMP_LO:.1f} ms against {S['lim_ramp_lo_ms']:g} ms"],
          ["Shortest 3V3D ramp", words(S["worst_ramp_3v3d_lo_case"]), f"{f('ramp_3v3d_none_lo_ms', 3)} ms against {S['lim_ramp_lo_ms']:g} ms"],
          ["Longest 1V0 ramp", words(S["worst_ramp_1v0_hi_case"]), f"{f('ramp_1v0_none_hi_ms')} ms"],
          ["Smallest gap, 1V0 to 1V8", words(S["worst_gap_up_case"]), f"{f('gap_1v0_1v8_min_none_ms')} ms"],
          ["1V8 longest up after 1V0", words(S["worst_off_1v8_case"]), f"{f('off_1v8_after_1v0_none_ms')} ms"],
          ["Largest VCCO minus VCCAUX", words(S["worst_vcco_case"]), f"{f('vcco_minus_vccaux_max_none_v', 2)} V against {S['lim_vcco_vccaux_v']:g} V"],
          ["Analog pins, power-up", words(S["worst_pin_up_case"]), f"{fa('port_none_analog_up_margin_v', 2)} V over"],
          ["Pins at removal", words(S["worst_pin_down_case"]), f"{fa('port_none_analog_down_margin_v', 2)} V over"],
          ["Lowest ADJ", words(S["worst_adj_case"]), f"{f('adj_u24_min_v', 2)} V against {f('lim_adj_v')} V"],
          ["3V3D never comes up", words(S["worst_never_up_case"]), f"{S['never_up_none']} of {n} cases"]]
    add("worst", {"layout": "table", "title": "Corners: the worst case of each result", "size": 12, "max_h": 5.3,
                  "head": ["Result", "Worst case", "Value"], "rows": wr, "widths": [2.9, 6.9, 2.8],
                  "note": "The slow corner is worst for the ramps and the removal order, the fast corner for the short ramps; the supervisor ends move only the releases.",
                  "sources": "analysis/32_sequencing/verdicts.py (worst case per result, sim/facts.json worst_*)"})
    add("anchor", {"layout": "summary", "title": "Corners: the anchor and the validity range", "size": 12, "gap": 0.1, "val_w": 6.0,
                   "fig_h": 4.6, "figure": "anchor.png", "caption": "The start-up model against the LD39200's Figure 24, the vendor's only start-up curve with a bypass capacitor.",
                   "rows": [
                       ["Compared", "The bypass-capacitor model run for the datasheet's own example (Figure 24), and the tree model's as-built pins against the upstream board, which is built the same way."],
                       ["Predicted", f"Figure 24: {f('fig24_model_ms', 1)} ms to 90 % against {f('fig24_figure_ms', 1)} ms read from the figure, {f('fig24_hand_ms', 1)} ms by hand, {f('fig24_rms_mv', 0)} mV rms over the curve."],
                       ["Upstream board", f"It ran with the analog pins about {fa('port_none_analog_up_margin_v', 1)} V over their limit at every power-up, as the model predicts: consistent, not a validation; nothing of it was measured."],
                       ["Validity range", f"12 V applied in {f('asm_tr12_ms')} ms and removed at once; one 12 V level; typical loads; behavioural bucks and regulators; pin currents only to the bracket of the assumed diodes."],
                       ["Believable?", f"Start-up: yes, it reproduces the vendor's curve. Tree: its 90 % times agree with the hand engine within {AGREE_MS:.2f} ms "
                                       f"(the largest difference, on {AGREE_RAIL}, as on the Timing calculation slide)."],
                       ["What settles it", "A scope on 1V8, 3V3D and one analog input of the first board at power-up and removal."]],
                   "sources": "analysis/32_sequencing/sim/startup.json (fig24), timing.json (agreement); st-ld39200-datasheet p.13 Figure 24"})
    # ---- Methods
    for s in MET.build(C, P):
        add("methods_" + str(s.get("title")), s)
    add("results", {"layout": "bullet", "title": "Results and decisions", "bullets": [
        "The bottom line by root cause, the decisions asked of you, one slide per item, and the risks and actions."]})

    # ---- the bottom line
    def row(key, title, deps, number, consequence, evid):
        return {"n": N[key], "title": f"{GROUP[key]}: {title}", "why": deps, "boards": {"text": number}, "change": ST[key], "bought": {"text": consequence, "small": evid}}

    rows = [
        row("pins", "ADC pins driven while its supply is absent",
            f"Dependents: analog inputs at power-up and removal; clock, MUX and enable pins at removal; clamp current up to {f('port_none_analog_up_i_ma', 0)} mA",
            f"{fa('port_none_analog_up_margin_v', 2)} V over {PINLIM}", "An absolute maximum of the ADC is passed at every power cycle", "Slides @@pins@@, @@en@@, @@f4e@@"),
        row("leftover", "The fixes leave a diode drop at removal", f"Dependents: analog and clock pins; the clamp diodes carry up to {f('port_all_bat_down_ma', 0)} mA",
            f"{LEFT_TYP:.2f} V over ({LEFT_LO:+.2f} to {LEFT_HI:+.2f} V over the diode models)", "The fixes do not close the item", "Slide @@leftover@@"),
        row("f3a", "Clock high level at the pin limit as built", f"Dependent: with the divider {f('clk_f3a_5pct_margin_v', 2)} V inside at supplies +-5 %",
            f"{fs('clk_before_2pct_margin_v')} V at supplies +-2 %", "The clock pin sits at an absolute maximum in steady state", "Slide @@f3a@@"),
        row("criterion", "No clamp-current rating for the ADC's pins", f"Dependents: analog {f('port_none_analog_up_i_ma', 0)} mA and clock {f('port_none_clock_down_i_ma', 0)} mA as built",
            f"{f('lim_clamp_proposed_ma', 0)} mA proposed", "The current is bracketed, never judged", "Slide @@criterion@@"),
        row("ramp", "1V8 ramps too slowly at the slow corner", f"Dependent: 3V3D waits for 1V8 (90 % as late as {f('t90_3v3d_none_hi_ms', 0)} ms)",
            f"{T7['worst']:.1f} ms against {f('lim_ramp_hi_ms', 0)} ms (ambient {T7['ambient']:.1f}, local worst {T7['local_worst']:.1f} above the dividers' rating)",
            "VCCAUX ramps outside the FPGA's window", "Slide @@ramp@@"),
        row("u51", "U51's release margin", f"Dependent: 3V3D; it never comes up in {S['never_up_none']} of {n} cases, only with the dividers above their rating",
            f"{fs('u51_margin_local_typ_mv', 1)} mV at the rated temperature, +-{f('u51_iadj_shift_mv', 1)} mV", "Small margin with an unbounded uncertainty (no IADJ maximum)", "Slide @@u51@@"),
        row("adj", "ADJ pins below their minimum", "Dependents: U22, U23 and U24",
            f"{f('adj_u24_min_v', 2)} V against {f('lim_adj_v')} V", "An absolute maximum of three regulators passed at every removal", "Slide @@adj@@"),
        row("r3v3d", "3V3D ramps faster than the FPGA's minimum", "Dependents: none; the regulator's start-up is a typical figure",
            f"{f('ramp_3v3d_none_lo_ms', 3)} ms against {S['lim_ramp_lo_ms']:g} ms", "VCCO outside its window; no failure stated", "Slide @@r3v3d@@"),
        row("order", "FPGA rails fall in the wrong order",
            f"Dependents: 1V8 after 1V0 in {S['n_off_1v8_after_1v0_none']} of {n} cases; 3V3D after 1V0 in {S['n_off_3v3d_after_1v0_none']} of the "
            f"{S['n_both_up_3v3d_1v0_none']} where it came up, by up to {f('off_3v3d_after_1v0_none_ms')} ms",
            f"1V8 {f('off_1v8_after_1v0_none_ms')} ms after 1V0", "I/Os not held 3-stated as recommended", "Slide @@order@@"),
        row("notyet", "Four results wait for data", "Dependents: ADC output supply above VDD, USB back-power, RF enables before configuration, plug-in current",
            f"output supply {f('ovdd_dn_max_v', 2)} V above VDD", "Each needs a vendor figure or a bench reading", "Slide @@notyet@@"),
        row("rest", "Everything else checked", "Every rail's start-up (input, 5V6, 3V8, 5V, 5VF, 10V, 3V0 RF, 3V0, 3V3A); power-up order, 1V0 ramp, VCCO minus VCCAUX, flash, U39",
            f"order kept in {S['order_up_ok_none']} of {N_ALL_UP} with every rail up", "No action", "Slide @@rest@@")]
    v2 = lambda x: f"{x:.2f} V"
    rows += [
        row("xrail", "PLL and PA pins beyond their supply",
            f"Dependents: the PLL's five logic inputs and REFIN, its VP below AVDD, PA_EN above the PA supply",
            f"{v2(XR['adf']['worst'])} over AVDD, {v2(XR['adf']['over_v'])} past its limit", "Absolute maxima of the PLL passed at every 12 V removal", "Slide @@xrail@@"),
        row("u21rev", "U21's output above its input",
            f"Dependents: 10V holds while 12 V falls; with an assumed body diode it discharges into 12 V at up to {XR['body'].get('peak_ma', 0):.0f} mA",
            f"{v2(XR['u21']['worst'])} OUT over IN", "An absolute maximum of U21 passed at every removal", "Slide @@u21rev@@"),
        row("muxout", "PLL MUXOUT may drive the FPGA before VCCO",
            f"Dependent: FPGA input K3 for up to {XR['mux'].get('t_above_ms') or 0:.0f} ms at power-up, if MUXOUT starts high",
            f"{v2(XR['mux']['worst'])} over VCCO", "Judged at the worse state; the sheet gives no power-on state", "Slide @@muxout@@")]
    rows.sort(key=lambda r: r["n"])
    cnt = {s: sum(r["change"] == s for r in rows) for s in (GAP, MARGINAL, DECIDE, NOTYET)}
    assert all(cnt[s] == bottom_counts()[s] for s in cnt) and len(rows) == len(BOTTOM), "the summary's counts follow the bottom line"
    common = {"layout": "outline", "heads": ["#", "Root cause and what depends on it", "Key number", "Status", "Consequence"],
              "col_x": [0.3, 0.85, 6.1, 8.6, 10.5], "col_w": [0.45, 5.2, 2.4, 1.85, 2.7], "row_h": 0.8,
              "sources": "analysis/32_sequencing/sim/facts.json; docs/findings.md P3, P23 to P32, N4 to N6"}
    add("bottom", dict(common, title=f"Bottom line: {cnt[GAP]} gaps, {cnt[MARGINAL]} marginal, {cnt[DECIDE]} to decide", rows=rows[:5]))
    add("bottom2", dict(common, title="Bottom line (2 of 3)", rows=rows[5:10], start=6))
    add("bottom3", dict(common, title="Bottom line (3 of 3)", rows=rows[10:], start=11))

    # ---- the decision table
    def drow(key, q, options, rec, gate):
        return [f"{D[key]}. {q}", options, rec, gate, f"Slide @@{key}@@"]

    dec = [
        drow("en", "Enable U24 and U23 from 3V0 instead of 3V8?",
             f"Yes: one new resistor and one moved, a schematic and layout change; the analog pins stay {f('port_en_analog_up_margin_v', 2)} V inside at power-up, and a fault on 3V0 then also turns off 3V3A, 1V8 and 3V3D. "
             f"No: {fa('port_none_analog_up_margin_v', 2)} V over at every power-up.", "Yes", "Before the layout"),
        drow("f4e", "Fit the five clamp diodes from the ADC's pins to 3V0?",
             f"Yes: five parts at the ADC; the analog clamp current falls from {f('port_none_analog_down_i_ma', 0)} mA to under {floor} mA, a diode drop stays (decision {D['leftover']}), "
             f"the IF input pole moves from {f('bat_fdm_mhz', 2)} to {f('bat_fdm_with_mhz', 2)} MHz. Series resistance instead costs IF gain. No: {fa('port_none_analog_down_margin_v', 2)} V over at removal.",
             "Yes", "Before the layout"),
        drow("leftover", "Accept the diode drop the fixes leave at removal?",
             f"Accept: {LEFT_TYP:.2f} V over with the typical diode, {LEFT_LO:+.2f} to {LEFT_HI:+.2f} V over its spread, no cost. Ask Analog Devices whether it is allowed with no current: a question, no board change. "
             "Lower-drop clamps or a series resistor: a part or IF-gain cost.", "Ask the vendor; accept meanwhile", "Before the order"),
        drow("f3a", "Fit the clock divider?",
             f"Yes: R15 to {f('f3a_r15_ohm', 0)} ohm and a new {f('f3a_rsh_ohm', 0)} ohm shunt; the clock high level is {f('clk_f3a_hi_min_v', 2)} to {f('clk_f3a_hi_max_v', 2)} V, "
             f"{f('clk_f3a_5pct_margin_v', 2)} V inside at supplies +-5 %. No: {fs('clk_before_2pct_margin_v')} V at +-2 %.", "Yes", "Before the layout"),
    ]
    dec2 = [
        drow("criterion", "Which clamp-current criterion judges the ADC's pins?",
             f"{f('lim_clamp_proposed_ma', 0)} mA (the FPGA's input current, no ADC source): the as-built analog and clock currents fail it, the fixes pass. A rating from Analog Devices: a question. "
             "The voltage only, as now: no judgement of the current.", f"{f('lim_clamp_proposed_ma', 0)} mA until the vendor answers", "Before the order"),
        drow("ramp", f"Bypass capacitor C97 at {f('opt_c_nf', 0)} nF instead of {f('hand_base_u23_c_typ_nf', 0)} nF?",
             f"Yes: a value change, same footprint; the 1V8 ramp is {f('opt_c97_ramp_1v8_lo_ms')} to {f('opt_c97_ramp_1v8_hi_ms')} ms; the reference noise corner moves from "
             f"{f('noise_corner_base_hz')} to {f('noise_corner_c97_hz')} Hz. No: {RAMP_HI:.1f} ms against {f('lim_ramp_hi_ms', 0)} ms.", "Yes; the noise analysis checks it", "Before the order"),
        drow("u51", "How is U51 made to release at the lowest 1V8?",
             "Raise the 1V8 set point a little: a resistor value, but 1V8 nears its maximum. A supervisor with a lower threshold: a part change. Accept and check on the first boards: bench time.",
             "Bench check; set the divider with the rail-voltage result", "Before the order"),
    ]
    dec3 = [
        drow("adj", "Clamp the ADJ pins of U22, U23 and U24?",
             f"A small Schottky from ground to each ADJ: three parts and layout. Ask ST whether ADJ is clamped: a question. Accept: {f('adj_u24_min_v', 2)} V against {f('lim_adj_v')} V at each removal.",
             "Ask ST; add the diodes if ADJ has no clamp", "Before the layout"),
        drow("r3v3d", "Accept the 3V3D ramp faster than the FPGA's minimum?",
             "Accept: no cost; the regulator's start-up is a typical figure and the datasheet states no failure. An adjustable regulator with a bypass capacitor as on 1V8: a part, two resistors and layout.",
             "Accept; measure at bring-up", "Before the layout"),
        drow("order", "Accept the wrong order at 12 V removal?",
             "Accept: the order is the FPGA's recommendation for 3-stated I/Os, not an absolute rating, and no circuit holds it at a sudden 12 V loss. A hold-up capacitor so that 1V0 falls last: a design and layout change, not sized.",
             "Accept and record it", "Before the layout"),
    ]
    head = ["Decision", "Options, with the cost and consequence of each", "Recommendation", "Needed by", "Evidence"]
    dcom = {"layout": "table", "size": 12, "max_h": 5.3, "head": head, "widths": [2.3, 6.0, 1.9, 1.3, 1.1],
            "sources": "docs/findings.md N4 to N6, P3, P23 to P27; analysis/32_sequencing/sim/facts.json"}
    body = XR["body"]
    dec4 = [
        drow("xrail", "Order the ADF4158's supplies at removal, or limit its inputs?",
             f"Series resistors on the five logic inputs and REFIN (parts, layout; they limit the clamp current but not the voltage); 3V3A from 3V3D's side of the "
             f"tree so it falls last (a design change); ask Analog Devices what the inputs take with AVDD down; accept: {v2(XR['adf']['over_v'])} past the limit at each removal.",
             "Ask the vendors first; the choice is yours", "Before the layout"),
        drow("u21rev", "Protect U21 against its output above its input?",
             f"A reverse diode from OUT to IN (one part, layout; the usual remedy where a regulator's output can exceed its input); a bleed on 10V so it falls with 12 V; "
             f"accept: {v2(XR['u21']['over_v'])} past the limit, and with a body diode up to {body.get('peak_ma', 0):.0f} mA into 12 V.",
             "Ask TI whether OUT may exceed IN with the input unpowered; the choice is yours", "Before the layout"),
        drow("muxout", "Settle MUXOUT's state before programming?",
             f"A bench reading of MUXOUT at power-up (no board change); a series resistor into the FPGA pin; accept: {v2(XR['mux']['over_v'])} past the FPGA's limit if it "
             f"starts high.", "Bench reading at bring-up", "Before the order")]
    dec_sets = [("decisions", dec), ("decisions2", dec2), ("decisions3", dec3), ("decisions4", dec4)]
    assert sum(len(r) for _, r in dec_sets) == len(DEC), "every decision of DEC has a row"
    for i, (key, rws) in enumerate(dec_sets, 1):          # the titles count the slides
        add(key, dict(dcom, title=f"Decisions: options, cost and consequence ({i} of {len(dec_sets)})", rows=rws))

    # ---- the item slides, in the order of the bottom line
    add("pins", item("pins", f"The ADC's pins go {fa('port_none_analog_up_margin_v', 2)} V over their limit as built", ST["pins"], R(
        f"While 3V0, the ADC's supply, is down, other rails drive its pins: the analog inputs at power-up (3V3A comes up first) and at removal; the clock, MUX and enable pins at removal (3V3D stays up).",
        "An absolute maximum of the ADC is passed at every power cycle; its internal diodes conduct a current the datasheet does not rate.",
        f"Analog {fa('port_none_analog_up_margin_v', 2)} V over for {S['pin_ainpa_up_tover_none_us'] / 1000:.1f} ms at power-up, {fa('port_none_analog_down_margin_v', 2)} V at removal; clock {fa('port_none_clock_down_margin_v', 2)} V, enable pins {fa('port_none_control_down_margin_v', 2)} V at removal pulled up (driven high through an assumed {SV['ctl_driven']['ro_ohm']:.0f} ohm output:{SV['ctl_driven']['driven_over_v']:.2f} V over, {SV['ctl_driven']['driven_i_ma']:.0f} mA); worst of {n} cases.",
        f"{PINLIM} on every pin: {PIN_TYPE} (ADC datasheet).",
        f"{fa('port_none_analog_up_margin_v', 2)} V over; the size rests on the assumed internal diodes, the sign does not.",
        f"{mref(3)}; the fixes in {mref(4)}.",
        "The enables from 3V0 (power-up) and the clamp diodes (removal), on the next slides, each with its cost.",
        "Take both; the clock divider is its own item.",
        f"Open: your decisions (decision {D['en']}, decision {D['f4e']})."),
        "pins_item.png", "Worst margin of each pin group inside its limit, as built and with all three fixes; below zero is over. Every fix set: slide @@m4_pins@@.",
        "analysis/32_sequencing/sim/port.json, powerup.json; adi-ltc2293-2292-2291-datasheet p.2; docs/findings.md N4 to N6"))
    add("en", item("en", f"Enables from 3V0 start 3V3A {f('port_en_en_start_lo_ms', 2)} ms after 3V0", ST_FIX["en"], R(
        f"As built 3V3A, the IF amplifier's supply, starts {fa('port_none_en_start_hi_ms')} to {fa('port_none_en_start_lo_ms')} ms before 3V0 reaches its enable level; enabled from 3V0 it starts {f('port_en_en_start_lo_ms', 2)} to {f('port_en_en_start_hi_ms', 2)} ms after.",
        "The IF amplifier no longer drives the analog inputs before the ADC has a supply.",
        f"Left at every condition: analog {fs('port_en_analog_up_margin_v')} V at power-up (inside); at removal analog {fs('port_en_analog_down_margin_v')}, clock {fs('port_en_clock_down_margin_v')}, enable {fs('port_en_control_down_margin_v')} V, unchanged.",
        f"{PINLIM}: {PIN_TYPE}.",
        "Closes power-up; does not change removal (the clamp diodes, next slide).",
        mref(4),
        "A new pull-up R310 from 3V0 to U24's enable and R308 moved from 3V8 to 3V0: a schematic and layout change. A fault on 3V0 then also turns off 3V3A, 1V8 and 3V3D.",
        "Take it.",
        f"Open: your decision (decision {D['en']})."),
        "en.png", "Start of 3V3A against the moment 3V0 reaches its enable level.",
        "analysis/32_sequencing/port_rows.csv, sim/port.json; st-ld39200-datasheet p.7; docs/findings.md N6, P32"))
    add("f4e", item("f4e", "Clamp diodes take the clamp current off the ADC", ST_FIX["f4e"], R(
        f"Five dual Schottky diodes from the driven pins to 3V0 carry the clamp current instead of the ADC: analog from {f('port_none_analog_down_i_ma', 0)} mA to under {floor} mA.",
        f"The current flows in a part rated for it ({f('lim_bat_if_ma', 0)} mA continuous), not in the ADC's unrated internal diodes.",
        f"With all three fixes, power-up / removal: analog {fs('port_all_analog_up_margin_v')} / {fs('port_all_analog_down_margin_v')} V, clock {fs('port_all_clock_up_margin_v')} / {fs('port_all_clock_down_margin_v')} V, enable {fs('port_all_control_up_margin_v')} / {fs('port_all_control_down_margin_v')} V.",
        f"{PINLIM}: {PIN_TYPE}; diode {f('lim_bat_if_ma', 0)} mA continuous, a rating.",
        f"Diodes carry up to {f('port_f4e_bat_down_ma', 0)} mA. Does not close the item: a diode drop stays over the limit at removal.",
        mref(4),
        f"Five diodes at the ADC, layout area at its supply pins; the IF input pole moves from {f('bat_fdm_mhz', 2)} to {f('bat_fdm_with_mhz', 2)} MHz. Series resistance instead costs IF gain.",
        "Take it.",
        f"Open: your decision (decision {D['f4e']})."),
        "clamp.png", "Clamp current in an analog pin per fix set, with the proposed criterion and the latch-up test.",
        "analysis/32_sequencing/port_rows.csv, sim/port.json; nexperia-bat54-datasheet p.2, p.3; docs/findings.md N5"))
    add("leftover", item("leftover", f"With the fixes the pins still end {LEFT_TYP:.2f} V over", ST["leftover"], R(
        f"With the fixes the analog and clock pins end a diode drop above {PINLIM} while 3V0 falls.",
        "Over the absolute maximum with almost no current in the ADC: the datasheet does not say whether that is allowed.",
        f"Typical diode: analog {fa('port_all_analog_down_margin_v', 2)} V, clock {fa('port_all_clock_down_margin_v', 2)} V over; weakest clamp diode {f('left_bat_weak_analog_down_v', 2)} / {f('left_bat_weak_clock_down_v', 2)} V; strongest {fs('left_bat_strong_analog_down_v')} / {fs('left_bat_strong_clock_down_v')} V.",
        f"{PINLIM}: {PIN_TYPE}.",
        f"{-LEFT_TYP:+.2f} V typical; the clamp diode's spread ({LEFT_LO:+.2f} to {LEFT_HI:+.2f} V over) is larger and spans the limit, so the status is Marginal.",
        mref(4),
        "Accept; ask Analog Devices; lower-drop clamps or a series resistor (a part or IF-gain cost).",
        "Ask the vendor; accept meanwhile.",
        f"Open: your decision (decision {D['leftover']})."),
        "leftover.png", "What the fixes leave over the limit at removal, for each end of the diode models.",
        "analysis/32_sequencing/sim/powerup.json (sweep_bat_*, sweep_clamp_*), port.json; docs/findings.md N5"))
    add("f3a", item("f3a", f"Clock pin at its limit: {fs('clk_before_2pct_margin_v')} V at +-2 % supply", ST["f3a"], R(
        f"The clock buffer U6 drives the clock pin to 3V3D: margin {fs('clk_before_nom_margin_v')} V nominal, {fs('clk_before_2pct_margin_v')} V at supplies +-2 %, {fs('clk_before_5pct_margin_v')} V at +-5 %.",
        "In steady state the clock pin is at or past the ADC's absolute maximum, every time the board runs.",
        f"With the divider (R15 {f('f3a_r15_ohm', 0)} ohm, shunt {f('f3a_rsh_ohm', 0)} ohm): {f('clk_f3a_hi_min_v', 2)} to {f('clk_f3a_hi_max_v', 2)} V, {fs('clk_f3a_2pct_margin_v')} V at +-2 %, {fs('clk_f3a_5pct_margin_v')} V at +-5 %; shortest pulse {f('clk_f3a_pw_min_ns')} ns.",
        f"{PINLIM}: {PIN_TYPE}; pulse at least {f('lim_clk_pw_ns', 0)} ns, {LIM.LIMIT_TYPE['clk_pw_min_ns']}.",
        f"As built {fs('clk_before_2pct_margin_v')} V; with the divider {fs('clk_f3a_5pct_margin_v')} V at +-5 %, within {MARGINAL_FRAC:.0%} of the limit: thin. It does not help at removal.",
        mref(4),
        f"The divider: one value change, one new resistor; U6 then drives {f('clk_u6_ma')} mA (its {f('lim_u6_short_ma', 0)} mA is a short-circuit figure, not a load rating).",
        "Take the divider.",
        f"Open: your decision (decision {D['f3a']})."),
        "clk.png", "Clock high level inside its limit, as built and with the divider, at the supply bands.",
        "analysis/32_sequencing/sim/port.json (steady); microchip-pl133-37-datasheet p.3; docs/findings.md N4"))
    add("criterion", item("criterion", f"No clamp-current rating: {f('lim_clamp_proposed_ma', 0)} mA is proposed", ST["criterion"], R(
        f"The ADC's datasheet gives its clamp diodes no current rating; its {f('lim_clamp_latchup_ma', 0)} mA is a {LIM.LIMIT_TYPE['i_clamp_analog_a']} on the analog inputs only.",
        "Without a criterion the as-built current can only be bracketed, never judged, and the fixes cannot be shown to be enough.",
        f"As built: analog {f('port_none_analog_up_i_ma', 0)} mA at power-up, {f('port_none_analog_down_i_ma', 0)} mA at removal; clock {f('port_none_clock_down_i_ma', 0)} mA; enable {f('port_none_control_down_i_ma', 2)} mA. With the clamp diodes: under {floor} mA.",
        f"None for the current. {f('lim_clamp_latchup_ma', 0)} mA: a {LIM.LIMIT_TYPE['i_clamp_analog_a']}, not a rating; {f('lim_clamp_proposed_ma', 0)} mA: the FPGA's recommended input current, proposed.",
        "Against the proposal: analog and clock fail as built; every pin passes with the clamp diodes.",
        f"{mref(3)}; {mref(4)}.",
        f"{f('lim_clamp_proposed_ma', 0)} mA, no cost; a rating from Analog Devices, a question; the voltage only, as now.",
        f"{f('lim_clamp_proposed_ma', 0)} mA until the vendor answers.",
        f"Open: your decision (decision {D['criterion']})."),
        "criterion.png", "Clamp current of each pin group as built against the options for a criterion.",
        "adi-ltc2293-2292-2291-datasheet p.2, p.5 Note 3; amd-ds181-artix7-datasheet Table 2; docs/findings.md P24"))
    add("ramp", item("ramp", f"1V8 ramp is {100 * (T7['worst'] / S['lim_ramp_hi_ms'] - 1):.0f} % over its limit at the slow corner", ST["ramp"], R(
        f"With C97 at {f('hand_base_u23_c_typ_nf', 0)} nF, 1V8 ramps in {RAMP_LO:.1f} to {RAMP_HI:.1f} ms over the corners inside the dividers' rating; the FPGA allows {S['lim_ramp_lo_ms']:g} to {f('lim_ramp_hi_ms', 0)} ms.",
        "VCCAUX ramping outside its window is outside the FPGA's specified power-on; 3V3D then also waits longer.",
        f"Slowest {RAMP_HI:.1f} ms ({RAMP_CASE}); typical {RAMP_TYP:.1f} ms, {RAMP_AMB:.1f} ms at the ambient range only;{RAMP_LW_CLAUSE}. "
        f"By hand 90 % at {f('u23_t90_local_typ_fast_ms')} / {f('u23_t90_typ_ms')} / {f('u23_t90_local_typ_slow_ms')} ms (fast / typical / slow, rated temperature).",
        f"{S['lim_ramp_lo_ms']:g} to {f('lim_ramp_hi_ms', 0)} ms ramp, FPGA datasheet: {LIM.LIMIT_TYPE['ramp_ms']}.",
        f"{RAMP_MARGIN:+.1f} ms ({RAMP_OVER_PCT:.0f} % over); the corners already hold the capacitor's tolerance and the slowest divider.",
        f"{mref(1)}; {mref(5)}.",
        f"C97 at {f('opt_c_nf', 0)} nF: a value change, ramp {f('opt_c97_ramp_1v8_lo_ms')} to {f('opt_c97_ramp_1v8_hi_ms')} ms; the noise corner moves from {f('noise_corner_base_hz')} to {f('noise_corner_c97_hz')} Hz. Keep it: the ramp stays over.",
        f"C97 at {f('opt_c_nf', 0)} nF; the supply-noise analysis checks the new corner.",
        f"Open: your decision (decision {D['ramp']})."),
        "options.png", "1V8 ramp over the corners for each bypass option against the limit.",
        "analysis/32_sequencing/sim/powerup.json, options.json, startup.json; amd-ds181-artix7-datasheet Table 7 p.9; docs/findings.md P3"))
    add("u51", item("u51", f"U51 releases 3V3D with a {fs('u51_margin_local_typ_mv', 1)} mV margin", ST["u51"], R(
        f"U51, the 1V8 supervisor, releases U25 at up to {f('u51_release_max_v', 3)} V; the lowest final 1V8 is {f('v1v8_final_min_local_typ_v', 3)} V at the local typical temperature (the dividers' rated range).",
        "If U51 never releases, 3V3D (VCCO) never comes up and the FPGA never configures.",
        f"Margin {fs('u51_margin_ambient_mv', 1)} mV (ambient only), {fs('u51_margin_local_typ_mv', 1)} mV (local typical, the headline), {fs('u51_margin_local_worst_mv', 1)} mV (local worst: dividers above their rating, not judged); 3V3D held off in {S['never_up_none']} of {n} cases, all of them local-worst.",
        f"The release level: threshold +-{f('sup_vit_tol_pct')} % and hysteresis up to {f('sup_hys_max_pct')} %, the supervisor's datasheet maximum.",
        f"{fs('u51_margin_local_typ_mv', 1)} mV against an uncertainty of {f('u51_iadj_shift_mv', 1)} mV from the ADJ current, whose maximum is not published: Marginal.",
        f"{mref(2)}; {mref(3)}.",
        "Raise 1V8 a little (a resistor value; 1V8 nears its maximum); a supervisor with a lower threshold (a part); accept and check on the first boards.",
        "Check the release on the first boards; set the divider with the rail-voltage result.",
        f"Open: your decision (decision {D['u51']})."),
        "u51.png", "Lowest final 1V8 minus U51's release level on each board condition.",
        "analysis/32_sequencing/sim/timing.json (u51_margin), powerup.json; ti-tps3808-datasheet p.3, p.6; docs/findings.md P26"))
    adj_min = min(S["adj_u22_min_v"], S["adj_u23_min_v"], S["adj_u24_min_v"])
    add("adj", item("adj", f"The ADJ pins fall to {adj_min:.2f} V at removal, below {f('lim_adj_v')} V", ST["adj"], R(
        f"At 12 V removal each bypass capacitor pulls its ADJ pin below ground: U22 {f('adj_u22_min_v', 2)} V, U23 {f('adj_u23_min_v', 2)} V, U24 {f('adj_u24_min_v', 2)} V.",
        "An absolute maximum of the 5V, 1V8 and 3V3A regulators is passed at every removal.",
        f"Below the limit for up to {max(S['adj_u22_below_us'], S['adj_u23_below_us'], S['adj_u24_below_us']) / 1000:.1f} ms, through an assumed protection diode carrying up to {max(S['adj_u22_clamp_ma'], S['adj_u23_clamp_ma'], S['adj_u24_clamp_ma']):.2f} mA.",
        f"{f('lim_adj_v')} V on ADJ: absolute maximum of the LD39200.",
        f"{fs('margin_adj_v')} V; the datasheet shows no diode on ADJ, and without one the excursion is larger.",
        mref(3),
        "Ask ST whether ADJ is clamped; a small Schottky from ground to each ADJ (three parts, layout); accept as a power-off excursion.",
        "Ask ST; add the diodes if ADJ has no clamp.",
        f"Open: your decision (decision {D['adj']})."),
        "adj.png", "Lowest ADJ voltage of each adjustable regulator at removal against its absolute minimum.",
        "analysis/32_sequencing/sim/powerup.json (adj); st-ld39200-datasheet p.5 Table 3; docs/findings.md P27"))
    add("r3v3d", item("r3v3d", f"3V3D ramps in {f('ramp_3v3d_none_lo_ms', 2)} ms, under the {S['lim_ramp_lo_ms']:g} ms minimum", ST["r3v3d"], R(
        f"3V3D (U25, fixed output, no bypass capacitor) ramps in {f('ramp_3v3d_none_lo_ms', 3)} to {f('ramp_3v3d_none_hi_ms', 3)} ms over the corners.",
        "VCCO ramps outside its window: the FPGA's datasheet specifies the window but states no failure for a fast ramp.",
        f"{f('ramp_3v3d_none_lo_ms', 3)} to {f('ramp_3v3d_none_hi_ms', 3)} ms; by hand {f('ramp_3v3d_hand_typ_ms', 3)} ms from the regulator's typical start-up.",
        f"At least {S['lim_ramp_lo_ms']:g} ms, FPGA datasheet: {LIM.LIMIT_TYPE['ramp_ms']}.",
        f"{f('margin_ramp_3v3d_none_ms', 3)} ms; the start-up is a typical figure with no spread published, so the real ramp is not bounded.",
        f"{mref(2)}; {mref(3)}.",
        "Accept and measure at bring-up; an adjustable regulator with a bypass capacitor as on 1V8 (a part, two resistors, layout).",
        "Accept; a scope reading of 3V3D at the first power-up.",
        f"Open: your decision (decision {D['r3v3d']})."),
        "ramps.png", "Ramp time of each FPGA rail over the corners against the window.",
        "amd-ds181-artix7-datasheet Table 7 p.9; st-ld39200-datasheet p.13 Figure 23; analysis/32_sequencing/sim/powerup.json; docs/findings.md P23"))
    add("order", item("order", f"1V0 falls first: 1V8 stays up {f('off_1v8_after_1v0_none_ms')} ms longer", ST["order"], R(
        f"1V0 falls before 1V8 in {S['n_off_1v8_after_1v0_none']} of {n} cases, by up to {f('off_1v8_after_1v0_none_ms')} ms, and before 3V3D in {S['n_off_3v3d_after_1v0_none']} of the "
        f"{S['n_both_up_3v3d_1v0_none']} cases where 3V3D came up, by up to {f('off_3v3d_after_1v0_none_ms')} ms (in the other {N_NEVER_UP} it was never up).",
        "With VCCINT down first the FPGA's I/Os are not held 3-stated as its datasheet recommends: pins may drive while the core is off.",
        f"With the fixes 1V8 after 1V0 in {S['n_off_1v8_after_1v0_chosen']} of {n} ({f('off_1v8_after_1v0_chosen_ms')} ms), 3V3D after 1V0 in {S['n_off_3v3d_after_1v0_chosen']} of "
        f"{S['n_both_up_3v3d_1v0_chosen']} ({f('off_3v3d_after_1v0_chosen_ms')} ms) and after 1V8 in {S['n_off_3v3d_after_1v8_chosen']}; an adapter's {f('asm_adapter_uf', 0)} uF left on 12 V slows the fall, the order stays wrong. "
        f"VCCO minus VCCAUX peaks at {f('vcco_minus_vccaux_max_none_v', 2)} V against {S['lim_vcco_vccaux_v']:g} V.",
        f"The reverse of the power-up order: a {LIM.LIMIT_TYPE['power_on_order']} of the FPGA's datasheet, not an absolute rating.",
        f"{f('off_1v8_after_1v0_none_ms')} ms the wrong way; no corner reverses it.",
        mref(3),
        "Accept; a hold-up capacitor so that 1V0 falls last (a design and layout change, not sized).",
        "Accept and record it.",
        f"Open: your decision (decision {D['order']})."),
        "order_off.png", "How long 1V8 and 3V3D stay up after 1V0 has fallen.",
        "amd-ds181-artix7-datasheet p.8; analysis/32_sequencing/sim/powerup.json; docs/findings.md P25"))
    # ---- the survey's cross-rail findings (ana-02 audit fix): one slide each, from sim/survey.json
    def lim(r):
        src = r["source"]
        return f"{src[2]} ({src[0]} p.{src[1]})"

    def xrow(name, r, phase):
        return [name, f"{v2(r['typ'])} typical, {v2(r['worst'])} worst ({r['corner']}); {v2(r['over_v'])} past the limit, for up to "
                      f"{r.get('t_above_ms') or 0:.1f} ms at {phase}", lim(r)]
    add("xrail", {"layout": "table", "title": f"PLL and PA pins {v2(XR['adf']['over_v'])} past their limit at removal",
                  "tag": TAG_12V, "size": 12, "max_h": 4.8, "head": ["Interface", "Result (survey, every case)", "Limit"], "widths": [3.0, 5.6, 4.0],
                  "rows": [xrow(f"FPGA CE, DATA, LE, TXDATA, CLK and U6 into REFIN, above AVDD", XR["adf"], "removal"),
                           xrow("3V3A above VP: VP below AVDD", XR["vp"], "removal"),
                           xrow("PA_EN above the PA supply", XR["pa"], "removal")],
                  "note": f"Result: {ST['xrail']}. At removal 5V and 3V3A fall before 3V3D, so the FPGA and U6 keep driving the PLL and the PA. Options: decision {D['xrail']}.",
                  "sources": "analysis/32_sequencing/survey.py, sim/survey.json (rows d3v3d_over_3v3a, d3v3a_over_5v, d3v3d_over_5v); adi-adf4158-datasheet p.7; qorvo-tqp5525-datasheet p.2"})
    add("u21rev", {"layout": "table", "title": f"U21's output {v2(XR['u21']['worst'])} above its input at removal", "tag": TAG_12V, "size": 12,
                   "max_h": 4.8, "head": ["Model", "Result", "Limit"], "widths": [3.0, 5.6, 4.0],
                   "rows": [xrow("No reverse path (the sheet draws only a pass device)", XR["u21"], "removal"),
                            ["Body diode OUT to IN (assumed)", f"OUT over IN at most {v2(body.get('d10v_over_12v_down_max_v', 0))}; peak {body.get('peak_ma', 0):.0f} mA into 12 V "
                             f"({body.get('corner', '')}); charge up to {body.get('charge_uc', 0):.0f} uC ({body.get('charge_corner', '')}); "
                             f"over a milliampere for up to {body.get('t_over_1ma_ms', 0):.1f} ms ({body.get('t_over_corner', '')})", lim(XR["u21"])]],
                   "note": f"Result: {ST['u21rev']}. The sheet states no reverse current; what flows depends on a junction it does not show. Options: decision {D['u21rev']}.",
                   "sources": "analysis/32_sequencing/survey.py, sim/survey.json (rows d10v_over_12v, u21_body); ti-tps7a49-datasheet p.5, p.12; seqdata.U21_BODY"})
    add("muxout", {"layout": "table", "title": f"MUXOUT may drive the FPGA {v2(XR['mux']['worst'])} over VCCO", "tag": TAG_12V, "size": 12,
                   "max_h": 4.8, "head": ["Case", "Result", "Limit"], "widths": [3.0, 5.6, 4.0],
                   "rows": [xrow("MUXOUT high from power-on (the worse state, judged)", XR["mux"], "power-up"),
                            ["MUXOUT low or three-state", "no drive into the FPGA pin", lim(XR["mux"])]],
                   "note": f"Result: {ST['muxout']}. 3V3A is up tens of milliseconds before VCCO; the sheet gives no register default for MUXOUT. A bench reading settles it.",
                   "sources": "analysis/32_sequencing/survey.py, sim/survey.json (row d3v3a_over_3v3d); adi-adf4158-datasheet p.12, p.25; amd-ds181-artix7-datasheet p.1"})
    add("notyet", {"layout": "table", "title": "Four results wait for data", "tag": TAG_12V, "size": 12, "max_h": 4.6,
                   "head": ["Item", "What is known", "What settles it"], "widths": [3.0, 5.6, 4.0], "rows": [
                       ["ADC output supply above VDD at removal", f"3V3D stays up while 3V0 falls: up to {f('ovdd_dn_max_v', 2)} V above, over half a volt for {f('ovdd_dn_ms')} ms; the datasheet rates neither direction",
                        "Ask Analog Devices; or feed it from 3V0 (a circuit change)"],
                       ["USB back-power into 3V3D", f"With USB in and 12 V absent, at most {f('usb_i_ma')} mA could reach 3V3D if the USB bridge has a clamp, which its datasheet does not state",
                        "A reading at bring-up with USB only"],
                       ["RF enables before configuration", "The FPGA's pull-ups drive the mixer and PLL enables high from VCCO-up to the end of configuration",
                        "The RF chain analysis; or swap the pull-up select resistors"],
                       ["Plug-in current", f"A lossless bound gives {f('inrush_0p5uh_a', 0)} to {f('inrush_2p0uh_a', 0)} A through the jack (rated {f('inrush_con2_a', 0)} A continuous, no pulse rating)",
                        "A reading with the real adapter; vendor pulse ratings"]],
                   "note": "Result: Not checked yet. Each is a bound or a missing figure, not a failure: they are rows of Risks and actions.",
                   "sources": "analysis/32_sequencing/uncovered.py, sim/uncovered.json; ftdi-ft2232h p.47-48; docs/findings.md P28 to P31"})
    add("rest", {"layout": "table", "title": "The rest meets its limits", "tag": TAG_12V, "size": 12, "max_h": 4.8,
                 "head": ["Check", "Result", "Limit", "Margin"], "widths": [3.2, 3.4, 3.2, 2.8], "rows": [
                     ["Power-up order of the FPGA rails", f"{order_up_text()} (slide @@u51@@)", LIM.LIMIT_TYPE["power_on_order"],
                      f"gaps of at least {f('gap_1v0_1v8_min_none_ms')} and {f('gap_1v8_3v3d_min_none_ms')} ms"],
                     ["Ramp of 1V0", f"{f('ramp_1v0_none_lo_ms')} to {f('ramp_1v0_none_hi_ms')} ms", f"{S['lim_ramp_lo_ms']:g} to {f('lim_ramp_hi_ms', 0)} ms",
                      f"inside at both ends"],
                     ["VCCO minus VCCAUX", f"{f('vcco_minus_vccaux_max_none_v', 2)} V peak", f"{S['lim_vcco_vccaux_v']:g} V, {LIM.LIMIT_TYPE['vcco_minus_vccaux_v']}", f"{f('margin_vcco_v', 2)} V"],
                     ["Configuration flash ready", f"{f('flash_ready_ms', 2)} ms after 3V3D starts", f"{f('lim_tpor_ms', 0)} ms power-on reset, minimum", f"{f('flash_margin_ms')} ms"],
                     ["U39 not back-powered by the clamps", "3V0 below 3V8 at every instant", "3V8 plus its absolute maximum", f"{f('u39_back_v', 2)} V"],
                     ["Clamp-diode current", f"{f('port_f4e_bat_down_ma', 0)} mA at most", f"{f('lim_bat_if_ma', 0)} mA continuous, a rating", f"{S['lim_bat_if_ma'] - S['port_f4e_bat_down_ma']:.0f} mA"],
                     ["Brown-out trip of the supervisors", f"{f('bo_u50_vit_min_v', 2)} and {f('bo_u51_vit_min_v', 2)} V", f"above retention {f('bo_vdrint_v', 2)} and {f('bo_vdri_v', 2)} V",
                      f"trips before data is lost"]],
                 "note": "Result: Meets. Each is the worst case over the corner set, with the condition named.",
                 "sources": "analysis/32_sequencing/sim/facts.json; uncovered.py; datasheets named in the Backup tables"})
    # ---- risks and actions: every Gap and Not-checked-yet row of the bottom line has its row
    risks = [
        ["Decide the enables from 3V0 and the clamp diodes", N["pins"], "You", f"Decisions {D['en']} and {D['f4e']}; before the layout"],
        ["Place the clamp diodes, the divider and the enable resistors", N["pins"], "Layout", "After those decisions; before the layout"],
        ["Whether a diode drop over the limit is allowed", N["leftover"], "Analysis", "Ask Analog Devices; before the order"],
        ["Clock divider", N["f3a"], "You", f"Decision {D['f3a']}; before the layout"],
        ["Clamp-current criterion", N["criterion"], "You", f"Decision {D['criterion']}; before the order"],
        ["C97 value; the noise corner of 1V8", N["ramp"], "You", f"Decision {D['ramp']}; the supply-noise analysis checks the corner; before the order"],
        ["DC-bias curve of the bypass capacitor", N["ramp"], "Analysis", "The vendor's curve; with the next parts review"],
        ["U51 release at the lowest 1V8", N["u51"], "You", "Bench check on the first boards; the divider with the rail-voltage result; before the order"],
        ["ADJ clamp of the LD39200", N["adj"], "Analysis", "Ask ST; before the layout"],
        ["3V3D ramp and the removal order", f"{N['r3v3d']}, {N['order']}", "You", f"Decisions {D['r3v3d']} and {D['order']}; a scope reading at bring-up"],
        ["PLL and PA pins at removal: order the supplies or limit the inputs", N["xrail"], "You",
         f"Decision {D['xrail']}; ask Analog Devices and Qorvo; before the layout"],
        ["U21's output above its input: a reverse diode or a bleed", N["u21rev"], "You", f"Decision {D['u21rev']}; ask TI; before the layout"],
        ["MUXOUT's state before programming", N["muxout"], "Analysis", f"Decision {D['muxout']}; a scope on MUXOUT at the first power-up; before the order"],
        ["ADC output supply, USB back-power, RF enables, plug-in current", N["notyet"], "Analysis", "Ask Analog Devices; readings at bring-up; the RF question to the RF chain analysis; before the order"]]
    half = (len(risks) + 1) // 2
    for k, part in enumerate((risks[:half], risks[half:]), 1):          # two slides: the table is too tall for one
        add("risks" if k == 1 else "risks2", {"layout": "table", "title": f"Risks and actions: open items and owners ({k} of 2)", "size": 12,
                  "max_h": 5.3, "head": ["Item", "Row", "Owner", "What closes it, and when"], "widths": [4.4, 0.9, 1.3, 6.0],
                  "fill": {2: {"you": "orange", "analysis": "neutral", "layout": "lavender"}}, "rows": [[str(c) for c in r] for r in part],
                  "sources": "docs/findings.md; analysis/32_sequencing/README.md"})
    # ---- Backup
    add("backup", {"layout": "bullet", "title": "Backup", "bullets": ["Earlier analyses and change records, the full tables, and how to reproduce the deck."]})
    add("history", {"layout": "summary", "title": "Earlier analyses and change records", "val_w": 10.0, "size": 12, "rows": [
        ["Shelved board", "The single-receiver board is shelved. Its power-up analysis (AD9237 converter, regulators without bypass capacitors) found the fixes ported here; it stays the record of that board."],
        ["AD9238 rows", "The fixes were re-sized for the AD9238 on this board and reverted with it; the rows are kept as that record."],
        ["First pass", "The first pass of this analysis: its 1V8 and 3V3D numbers were corrected by the audit (every sign combination of the corners, the local temperature); the change record carries a correction note."],
        ["Change record", "Each statement of the single-receiver analysis that changes on this board, old and new, is the table on the next slide."]],
        "sources": "docs/board-changes.md (correction note); analysis/15_rx1_powerup; analysis/20_adc_2rx_apply; docs/findings.md"})
    add("corr", {"layout": "table", "title": "Earlier power-up numbers that change on the 2-RX", "size": 10.5, "max_h": 5.3, "table": "corrections.csv",
                 "widths": [2.4, 2.7, 3.4, 4.1], "sources": "docs/board-changes.md (correction note, read by figures.py)"})
    for k, part in (("a", "1 of 2"), ("b", "2 of 2")):
        add("checks_" + k, {"layout": "table", "title": f"Every check against its limit ({part})", "size": 10.5, "max_h": 5.3, "table": f"checks_{k}.csv",
                            "widths": [3.3, 2.9, 3.4, 1.3, 1.7], "sources": "analysis/32_sequencing/sim/facts.json; limits.py"})
    for k, part in (("a", "1 of 2"), ("b", "2 of 2")):
        add("limits_" + k, {"layout": "table", "title": f"Limits used, with source and type ({part})", "size": 10, "max_h": 5.3,
                            "table": f"limits_{k}.csv", "widths": [3.2, 1.6, 0.8, 4.4, 2.6], "sources": "analysis/32_sequencing/limits.py"})
    add("findings", {"layout": "table", "title": "Findings of this analysis in the register", "size": 9.5, "max_h": 5.3, "table": "findings.csv",
                     "widths": [0.7, 1.1, 0.6, 10.2], "sources": "analysis/30_requirements/findings_register.yaml"})
    add("repro", {"layout": "steps", "title": "How to reproduce", "steps": [
        {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/32_sequencing",
         "why": "Reads the stored results and facts, draws the charts, writes the report and the deck; no simulator."},
        {"n": 2, "head": "Rerun the models", "cmd": "./run --sim-batch python3 -u analysis/32_sequencing/run.py --full",
         "why": "Every simulation (cached by netlist), then traces.py and verdicts.py --facts; the runbook is analysis/32_sequencing/README.md."},
        {"n": 3, "head": "Run the tests", "cmd": "./run uv run pytest tests/test_sequencing.py -q",
         "why": "Each headline number against a hand calculation written in the test, and a search for typed-in numbers in the deck code."}],
        "sources": "analysis/32_sequencing/README.md; MANUAL.md; tests/test_sequencing.py"})

    # ---- slide numbers
    table = {key: i for i, (key, _) in enumerate(slides, 1)}
    names = [str(s.get("title")) for _, s in slides]
    m_a, m_b = names.index("Methods"), names.index("Results and decisions")
    for i, (_, s) in enumerate(slides, 1):
        m = re.match(r"Method (\d+):", str(s.get("tag", "")))
        if m and m_a < i - 1 < m_b:
            table.setdefault(f"m{m.group(1)}", i)
        if s.get("figure") == "pins.png":          # Method 4's chart of every fix set, which the pins item refers to
            table.setdefault("m4_pins", i)
    return [_subst(s, table) for _, s in slides]


def survey_slides():
    """The Survey section (coverage.yaml) as the deckkit decks draw it: tools/deckkit.Builder.survey_section on a small stand-in
    for the Builder, as analysis/31_power/figures.py does (this deck is written here, not from a review.yaml)."""
    import coverage as cov  # noqa: PLC0415
    import deckkit  # noqa: PLC0415

    class Stand:
        evals = []

        def __init__(self):
            self.adir, self.slides, self.where = HERE, [], ""
            self.survey = cov.evaluate(HERE)
            self.table_slides = types.MethodType(deckkit.Builder.table_slides, self)

        def add(self, key, s):
            self.slides.append((key, s))

        def t(self, text, where=""):
            return "" if text is None else str(text)

        def _num_text(self, n):
            return "" if n is None else n.text

    st = Stand()
    deckkit.Builder.survey_section(st)
    for key, s in st.slides:
        if key.startswith("survey_flags"):
            s["sources"] = ("analysis/32_sequencing/coverage.yaml (each row's finding or deep dive); tools/coverage.py; "
                            "analysis/30_requirements/findings_register.yaml")
    return st.slides


def survey_facts(F):
    """The survey's counts and build/coverage*.csv for the writeup, and the corner table (build/survey_corners.csv) with each
    flagged row's typical, worst and local-worst value side by side (build/survey_cols.csv)."""
    import coverage as cov  # noqa: PLC0415
    F.update(cov.for_writeup(HERE))
    sv = J("survey.json")
    write("survey_corners.csv", ["Factor", "Range (typical and worst)", "Source", "Used in"],
          [[c["parameter"], c["range"], c["source"], c["used_in"]] for c in sv["corners"]])
    F["survey_corners"] = len(sv["corners"])
    F["survey_cases"] = sv["cases"]
    # the start-up anchors and the survey's cross-rail findings, for the writeup (ana-02 audit fix)
    a, r = sv["anchors"], sv["rows"]
    F["sv_u21_tree_ms"] = "%.2f" % a["u21"]["tree_ramp_ms"]["typ"]
    F["sv_u21_fig_ms"] = "%.2f" % a["u21"]["sheet_fig20_ramp_10_90_ms"]
    F["sv_u21_model_fig_ms"] = "%.2f" % a["u21"]["model_fig20_ramp_ms"]
    F["sv_u21_m31_ms"] = "%.2f" % a["u21"]["model31_ramp_ms"]["typ"]
    F["sv_u21_tau_ms"] = "%.2f" % a["u21"]["fit_tau_ms"]
    F["sv_u21_rms_mv"] = "%.0f" % (a["u21"]["fit_rms_v"] * 1e3)
    F["sv_buck_typ_ms"] = "%.2f" % a["buck"]["U17"]["tree_ramp_ms"]["typ"]
    F["sv_buck_fig_ms"] = "%.2f" % a["buck"]["sheet_fig94_ramp_10_90_ms"]
    F["sv_buck_fig_err_ms"] = "%.2f" % a["buck"]["sheet_fig94_err_ms"]
    for k, key in (("adf", "d3v3d_over_3v3a_down"), ("vp", "d3v3a_over_5v_down"), ("pa", "d3v3d_over_5v_down"),
                   ("u21", "d10v_over_12v_down"), ("mux", "d3v3a_over_3v3d_up")):
        F[f"sv_{k}_typ_v"], F[f"sv_{k}_worst_v"] = "%.2f" % r[key]["typ"], "%.2f" % r[key]["worst"]
        F[f"sv_{k}_over_v"], F[f"sv_{k}_ms"] = "%.2f" % r[key]["over_v"], "%.1f" % (r[key].get("t_above_ms") or 0)
    b = r.get("u21_body", {})
    F["sv_body_v"], F["sv_body_ma"], F["sv_body_uc"] = ("%.2f" % b.get("d10v_over_12v_down_max_v", 0), "%.0f" % b.get("peak_ma", 0),
                                                        "%.0f" % b.get("charge_uc", 0))
    F["sv_body_ma_case"], F["sv_body_uc_case"] = b.get("corner", ""), b.get("charge_corner", "")
    F["sv_v10_worst_v"] = "%.2f" % r["v10_setpoint"]["worst"]
    F["sv_t7_1v8_typ_ms"], F["sv_t7_1v8_amb_ms"] = "%.1f" % r["t7_1v8"]["typ"], "%.1f" % r["t7_1v8"]["ambient"]
    F["sv_t7_1v8_lt_ms"], F["sv_t7_1v8_lw_ms"] = "%.1f" % r["t7_1v8"]["local_typ"], "%.1f" % r["t7_1v8"]["local_worst"]
    keys = ["t7_1v8", "ramp_1v8", "t7_3v3d", "d3v3d_over_3v3a_down", "d3v3a_over_3v3d_up", "d3v3a_over_5v_down", "d10v_over_12v_down",
            "d5v_over_10v_up", "d3v3d_over_5v_down", "d3v3d_over_3v0_down", "u25_current"]
    fmt = lambda x: "-" if x is None else ("%.3g" % x)
    rows = []
    for k in keys:
        r = sv["rows"][k]
        rows.append([k, fmt(r.get("typ")), fmt(r.get("ambient")), fmt(r.get("local_typ")), fmt(r.get("local_worst")),
                     fmt(r.get("worst")), r.get("corner", "")])
    write("survey_cols.csv", ["Row", "Typical", "Worst, ambient range", "Worst, local typical", "Local worst (above rating)",
                              "Row's worst", "Corner of the worst"], rows)


def main():
    global C_NS
    BUILD.mkdir(exist_ok=True)
    C_NS = namespace()
    F = report_facts()
    survey_facts(F)
    tables(F)
    CH.all_charts(C_NS)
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
