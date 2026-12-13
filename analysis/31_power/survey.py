"""ana-01 audit (survey, stage 1): the numbers of every row of coverage.yaml, in one file (sim/survey.json).

The survey of the power analysis (the rule "Survey first, then deep dives" of docs/goals/analysis.md) judges every converter,
regulator, inductor, bead, capacitor group, divider, enable network, protection part, connector and every rail at every load.
Each row of coverage.yaml points at `sim/survey.json#rows.<id>.<field>`; this script fills those fields from the committed
results of the folder, so a row's number has one source:

  simulated / behavioural rows   sim/survey_ltspice.json (survey_circuits.py, survey_ltspice.py: the LTspice circuits)
  calculated rows                sim/rail_voltage.json (the voltage at every supply pin against its recommended range),
                                 sim/bucks.json (on-time, peak current), sim/regulators.json (input headroom),
                                 sim/thermal.json (junction temperatures), temperature_audit.csv (ratings, dissipation)
  the corner table               CORNERS below: every worst-case factor and placeholder of the survey, with its range and
                                 source (the corner table of the goal rule); written to sim/survey.json#corners

Headroom of a linear regulator: the record's (regulators.py), the sheet's fixed maximum dropout at every load (the ana-12
rule: dropout is not scaled to zero at light load). Stage 1 of this audit scaled it linearly (Ron = VDROP max / IOUT max);
that is withdrawn. The step circuits of survey_ltspice.py still model the pass device as that resistance for the shape of
the response at the lowest input (a behavioural element, not a headroom figure).

Run: ./run python3 analysis/31_power/survey.py [--check]      (writes sim/survey.json; --check compares and writes nothing)
     ./run python3 analysis/31_power/survey.py --thermal-note  the board rise with a film coefficient that depends on
                                                               temperature (notes only: the thermal model is unchanged)
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import datasheet as DS  # noqa: E402  (the sheet figures defined once: tests/test_power_constants.py)

SIM = HERE / "sim"
OUT = SIM / "survey.json"

CASE = "local_worst"        # the headline case of rail_voltage.py and bucks.py (worst with the worst board's local temperature)
PM_RULE_DEG = 45.0          # design rule for the phase margin of a loop (not a sheet figure)


def j(name):
    return json.loads((SIM / name).read_text())


def th_total(case):
    return j("thermal.json")["powers"][case]["total_w"]


def stack_split():
    """The worst-case dissipation over the typical, per group of parts (thermal.json powers)."""
    p = j("thermal.json")["powers"]
    grp = [("PA", ["U14"]), ("FPGA", ["U30"]), ("regulators", ["U20", "U21", "U22", "U23", "U24", "U25", "U39"]),
           ("bucks", ["U17", "U18", "U19"]), ("ADC", ["U8"])]
    parts = [(w, sum(p["max"]["p_w"][r] - p["typ"]["p_w"][r] for r in refs)) for w, refs in grp]
    parts.append(("rest", (p["max"]["total_w"] - sum(p["max"]["p_w"].values()))
                  - (p["typ"]["total_w"] - sum(p["typ"]["p_w"].values()))))
    return "the step from typical: " + ", ".join("%s %+.2f W" % (w, d) for w, d in sorted(parts, key=lambda x: -x[1]))


def corners():
    """Every worst-case factor and placeholder of the survey: (parameter, range, source, used in)."""
    import survey_circuits as S  # noqa: PLC0415
    return [
        dict(parameter="12 V input", range="11.4 to 12.6 V (12 V +-5 %)", source="bucks.VIN_MIN/VIN_MAX (limits.yaml)",
             used_in="buck loops (worst at 11.4 V), on-time (12.6 V), hot plug (12.6 V)"),
        dict(parameter="LMR51420 switching frequency", range="0.95 to 1.25 MHz", source="ti-lmr51420-datasheet p5",
             used_in="buck loops, on-time (P1)"),
        dict(parameter="Buck inductor", range="33 uH +-20 % (26.4 to 39.6 uH)", source="coilank-aps-series-datasheet p2",
             used_in="buck loops (worst at 39.6 uH: the current loop weakest)"),
        dict(parameter="Buck output capacitance", range="derated sum of every capacitor on the net: min (each part's DC-bias "
                                                         "curve, or the assumed no-curve rule below for a part with none; hot, "
                                                         "low tolerance) / typ / max",
             source="bucks.json output_ripple (bucks.keep_min)",
             used_in="buck loops and load steps (worst at the minimum: the U17 worst phase margin rests on the assumed rule)"),
        dict(parameter="LMR51420 slope ramp (placeholder)", range="KS 0.5 / 0.75 / 1.0 of the steepest table down-slope",
             source="assumed (survey_circuits.ASSUMED_LMR); not in the sheet", used_in="buck loops (worst at 1.0)"),
        dict(parameter="LMR51420 network (fitted)", range="Ro 463 k, Rc, Cc from Figure 9-6; reading error +-20 mV, +-15 us, "
                                                          "DC shift +-7 mV", source="ti-lmr51420-datasheet p20 (FIG96)",
             used_in="buck loops and load steps; the same network assumed for the 1.1 MHz part"),
        dict(parameter="Capacitor ESR (per part)", range="3 / 5 / 10 mohm, plus 0 / 2 / 5 mohm plane (placeholder)",
             source="regulators.json mlcc_esr_ohm; plane assumed", used_in="LDO loops (LD39200 worst at the low end), buck loops"),
        dict(parameter="LD39200 Figure 20 test condition (placeholder)", range="3.3 V with CBYP, 100 mA, A0 60 dB",
             source="assumed (survey_circuits.ASSUMED_LD); the sheet states none", used_in="LD39200 loops"),
        dict(parameter="LP5907 / TPS7A4901 phase margin at the least COUT (placeholder)", range="30 / 45 / 60 deg",
             source="assumed (survey_circuits.PM_AT_CMIN)", used_in="LP5907 and TPS7A4901 loops"),
        dict(parameter="LDO dropout", range="the sheet's fixed maximum at every load (LD39200 250 mV, LP5907 250 mV, TPS7A4901 "
                                            "600 mV); typical figure for the typical case; the LD39200 curve at 125 C beside it",
             source="st-ld39200-datasheet p6, ti-lp5907-datasheet p5, ti-tps7a49-datasheet p6 (regulators.py)",
             used_in="headroom rows"),
        dict(parameter="Capacitor with no DC-bias curve", range="loses up to twice the CL21A106 curve's loss at the same "
                                                                "fraction of its rated voltage, at most 80 %; typical nominal",
             source="assumed (bucks.keep_min = analysis/32 seqdata.CAP_BIAS_RULE); samsung-cl21a106kaynnne-sheet",
             used_in="every minimum capacitance: buck loops, 12 V input, regulator stability; the verdicts that rest on it: "
                     "U39's minimum output capacitance (Meets only under the rule) and U17's worst phase margin"),
        dict(parameter="Enclosure or forced air (placeholder)", range="none set: open air (still-air h of the plate correlation "
                                                                      "and radiation); the user sets h with --set",
             source="the user's housing decision (P9)", used_in="thermal, local temperatures"),
        dict(parameter="Regulator loads", range="typical and maximum per rail (QPA9501 at its 22 dBm floor: placeholder, P12)",
             source="loads.json, regulators.json", used_in="loops, load steps, headroom"),
        dict(parameter="Board dissipation (thermal worst case)",
             range="%.1f W typical, %.1f W worst: the worst stacks every maximum at once (every load at its maximum, the PA at "
                   "650 mA, the FPGA static at twice the typical process and its dynamic power four times the report, the "
                   "regulators at the highest input), an envelope rather than a likely board; %s"
                   % (th_total("typ"), th_total("max"), stack_split()),
             source="thermal.json powers (loads.py, vccint.py, regulators.py)", used_in="junction and local temperatures"),
        dict(parameter="12 V trace inductance (placeholder)", range="0 and %.1f nH/mm of the x-distance between converters"
                                                               % S.TRACE_NH_PER_MM, source="assumed; part_positions.json",
             used_in="12 V node ripple, hot plug"),
        dict(parameter="Adapter cable (placeholder)", range="0.5 to 2 uH, 0.03 to 0.4 ohm", source="input12v.ASSUME (P22)",
             used_in="hot plug"),
        dict(parameter="Converter clock phase", range="in phase / a third of a period apart (free-running)",
             source="assumed: the three converters are not synchronised", used_in="12 V node ripple"),
        dict(parameter="Local temperature", range="typical and worst board (local_temperature.csv), dividers clamped at 155 C",
             source="temperature_audit.py (computed still-air h)", used_in="rail voltages at the pins, on-time"),
        dict(parameter="Film coefficient, open still air", range="computed at the board's rise and the 70 C ambient: about 16 "
                                                               "W/m2K typical, 18 worst (vertical, the worse orientation); 7 "
                                                               "and 15 kept as sensitivity runs",
             source="plate_physics.still_air_h (Incropera and DeWitt plate correlations plus radiation, emissivity 0.9 assumed)",
             used_in="junction and local temperatures"),
    ]


def rail_rows():
    """{ref: worst supply-pin row} and {rail: worst row}: margin to the recommended range at the headline case, as a fraction
    of the range's width."""
    rv = j("rail_voltage.json")
    per_ref, per_rail = {}, {}
    for r in rv["rows"]:
        c, t = r["cases"][CASE], r["cases"]["typ"]
        lo, hi = r["rec"]["min"], r["rec"]["max"]
        m_lo, m_hi = c["min"] - lo, hi - c["max"]
        side = "lo" if m_lo < m_hi else "hi"
        worst = c["min"] if side == "lo" else c["max"]
        typ = t["min"] if side == "lo" else t["max"]
        rec = dict(ref=r["ref"], rail=r["rail"], what=r["what"], typ=typ, worst=worst, lo=lo, hi=hi, abs_max=r["abs"]["max"],
                   margin=min(m_lo, m_hi), margin_rel=min(m_lo, m_hi) / max(hi - lo, 1e-9), side=side, verdict=r["headline"])
        for key, store in ((r["ref"], per_ref), (r["rail"], per_rail)):
            if key not in store or rec["margin_rel"] < store[key]["margin_rel"]:
                store[key] = rec
    return per_ref, per_rail


def headroom():
    """Per LDO, the record's headroom (regulators.py): the lowest input against the highest output plus the sheet's fixed
    maximum dropout at the headline case (the ana-12 rule: dropout is not scaled to the load; the sheet's curve, where it
    has one, is beside it as `margin_curve`). Stage 1 of the audit scaled the dropout linearly to zero (Ron); that is
    withdrawn, so survey and record are one number per regulator."""
    regs = j("regulators.json")["regulators"]
    out = {}
    for ref, r in regs.items():
        c = r["headroom"]["cases"][CASE]
        out[ref] = dict(family=r["family"], vin_min=c["vin_v"], vin_typ=r["vin_v"]["typ"], vout_max=c["vout_v"],
                        vdo_v=c["vdo_v"], need_worst=c["vout_v"] + c["vdo_v"], margin_worst=c["margin_v"],
                        margin_typ=r["headroom"]["margin_typ_v"],
                        margin_curve=c.get("margin_curve_v"), imax=r["load"]["max_a"])
    return out


def audit_lines():
    rows = list(csv.DictReader((HERE / "temperature_audit.csv").open()))
    by = {}
    for r in rows:
        for ref in r["line_refs"].split(";"):
            by[ref] = r
    return by


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def ridley_pm(p, comp):
    """Phase margin by Ridley's simplified peak-current-mode model (one power pole and the sampling double pole): the model
    form beside the averaged model of survey_circuits.py. Their difference is the buck loop rows' uncertainty: with mc about
    4 (33 uH) the simplified model's single pole flatters the margin."""
    import cmath  # noqa: PLC0415
    ts, d = 1 / p["fsw"], p["vo"] / p["vin"]
    mc = 1 + p["ks"] * p["se_ref"] / ((p["vin"] - p["vo"]) / p["l"])
    r, c = p["rload"], p["cout"]
    wp = 1 / (c * r) + ts / (p["l"] * c) * (mc * (1 - d) - 0.5)
    wn, q = math.pi / ts, 1 / (math.pi * (mc * (1 - d) - 0.5))
    k = (r / comp["ri"]) / (1 + r * ts / p["l"] * (mc * (1 - d) - 0.5))
    beta = p["rfbb"] / (p["rfbt"] + p["rfbb"])

    def t(f):
        s = 2j * math.pi * f
        zc = 1 / (1 / comp["ro"] + 1 / (comp["rc"] + 1 / (s * comp["cc"])) + s * comp["cp"])
        return comp["gm"] * beta * zc * k * (1 + s * c * p["esr"]) / (1 + s / wp) / (1 + s / (wn * q) + (s / wn) ** 2)

    f = 10.0
    while f < 5e6:
        if abs(t(f)) < 1:
            ph = math.degrees(cmath.phase(t(f)))
            return 180 + ph if ph <= 0 else ph - 180
        f *= 1.01
    return None


def build():
    import survey_circuits as S  # noqa: PLC0415
    lt = j("survey_ltspice.json")["circuits"]
    rows = {}
    per_ref, per_rail = rail_rows()
    hr = headroom()
    au = audit_lines()
    regs = j("regulators.json")["regulators"]
    bucks = j("bucks.json")["rails"]
    th = j("thermal.json")["cases"]

    def put(rid, **kw):
        rows[rid] = {k: (round(v, 6) if isinstance(v, float) else v) for k, v in kw.items()}

    # bucks: loop, on-time, start-up peak, inductor peak, output transient
    board = lt["sv_board_12v"]["meas"]
    for ref, b in S.BUCKS.items():
        tag, rk, low = ref[1:], b["rail"], ref.lower()
        loop = lt["sv_buck_%s_loop" % low]
        rid = ridley_pm(loop["cases"][0], j("survey_fit.json")["buck"]["comp"])
        put(low + "_loop", typ=loop["pm_typ_deg"], worst=loop["pm_worst_deg"], lim=PM_RULE_DEG,
            fc_typ_hz=loop["steps"][0]["fc_hz"], analytic_agreement_deg=loop["agreement_pm_deg"],
            ridley_pm_typ_deg=rid, unc=rid - loop["pm_typ_deg"])
        bc = bucks[rk]["by_case"]
        put(low + "_ontime", typ=bc["typ"]["t_on_typ_s"] * 1e9, worst=bc[CASE]["t_on_worst_s"] * 1e9, lim=70.0)
        vo = per_rail[rk]
        put(low + "_startup", typ=board["vmax_o%s" % tag][0], worst=max(board["vmax_o%s" % tag]),
            lim=vo["hi"], t90_ms=board["t90_o%s" % tag][0] * 1e3,
            ipk_startup_a=max(board["ipk_%s" % tag]))
        put(b["l"].lower() + "_peak", typ=bc["typ"]["peak_typ_a"], worst=bc[CASE]["peak_max_a"], lim=DS.IND_ISAT,
            startup_peak_sim_a=max(board["ipk_%s" % tag]))
        st = lt["sv_buck_%s_step" % low]["steps"]
        rip = board["rip_o%s" % tag]
        dev_t = st[0]["dev1_abs_mv"] + rip[0] * 1e3 / 2
        # the settling test (survey_ltspice.settling) decides which runs give a dip: a run whose output keeps swinging at the end
        # of the hold has only an amplitude, not a dip. The worst corner is step 2; the weakest one-at-a-time corner is step 3
        settled = [bool(s["settled"]) for s in st]
        dev_w = max(s["dev1_abs_mv"] for s in st) + max(rip) * 1e3 / 2
        ok_w = max((s["dev1_abs_mv"] for s, k in zip(st, settled) if k), default=None)
        dev_ok = None if ok_w is None else ok_w + max(rip) * 1e3 / 2
        n_ok = max((i for i, k in enumerate(settled) if k), key=lambda i: st[i]["dev1_abs_mv"], default=0)
        extra = dict(settled=settled, settle_ratio=[s["settle_ratio"] for s in st], worst_unsettled_amplitude_mv=None if settled[1] else dev_w, worst_settled_mv=dev_ok,
                     worst_settled_step=n_ok + 1, worst_pm_deg=loop["pm_worst_deg"], worst_settles=bool(settled[1]),
                     step_swing_pre_mv=st[1]["swing_pre_mv"], step_swing_first_mv=st[1]["swing_first_mv"],
                     step_swing_last_mv=st[1]["swing_last_mv"],
                     worst_text=None if settled[1] else "does not settle at the worst corner")
        if not settled[1]:
            dev_w = None
        if rk == "1V0":
            lim = (vo["worst"] - vo["lo"]) * 1e3 if vo["side"] == "lo" else (vo["hi"] - vo["worst"]) * 1e3
            limtxt = "the band left between the DC worst case and the VCCINT range"
        else:
            on = ("U20", "U23", "U24", "U25", "U39") if rk == "3V8" else ("U22",)
            least = min(on, key=lambda k: hr[k]["margin_worst"])
            lim = hr[least]["margin_worst"] * 1e3
            limtxt = "the least LDO headroom on 3V8" if rk == "3V8" else "U22's headroom"
            # the worst-case headroom is already negative (P10), so the dip has no limit left to judge: the row is
            # Information; at the typical headroom of the same regulator the worst settled dip leaves `left_at_typ_mv`
            typ_head = hr[least]["margin_typ"] * 1e3
            extra.update(lim_ref=least, head_typ_mv=typ_head, left_at_typ_mv=typ_head - (dev_w if dev_w is not None else dev_ok))
        put("caps_" + rk.lower(), typ=dev_t, worst=dev_w, lim=lim, lim_text=limtxt, ripple_pp_mv=[x * 1e3 for x in rip],
            step_dev_mv=[s["dev1_abs_mv"] for s in st], inductor_ripple_a=board["ripi_%s" % tag], **extra)
        put("net_" + rk.lower(), typ=vo["typ"], worst=vo["worst"], lo=vo["lo"], hi=vo["hi"], pin=vo["ref"] + " " + vo["what"])
    # 12 V input
    hp = lt["sv_hotplug_fb11"]["meas"]
    put("con2", typ=hp["vpk_con"][4], worst=max(hp["vpk_con"]), lim=24.0)
    put("fb11", typ=hp["ipk"][4], worst=max(hp["ipk"]), lim=4.0)
    put("c12", typ=max(hp["vpk_con"][4], hp["vpk_n12"][4]), worst=max(max(hp["vpk_con"]), max(hp["vpk_n12"])), lim=25.0,
        n12_central=hp["vpk_n12"][4], n21_central=hp["vpk_n21"][4])
    rip_nodes = {n: board["rip_%s" % n] for n in ("n12", "n17", "n18", "n19", "n21", "con")}
    put("ripple_12v", typ=rip_nodes["n12"][0] * 1e3, worst=max(max(v) for k, v in rip_nodes.items() if k != "con") * 1e3,
        nodes_mv={k: [x * 1e3 for x in v] for k, v in rip_nodes.items()},
        irms_a={r: board["irms_%s" % r.lower()] for r in ("C64", "C70", "C71", "C60", "C61", "C62", "C89")})
    put("net_jack", typ=rip_nodes["con"][0] * 1e3, worst=max(rip_nodes["con"]) * 1e3)
    # linear regulators: loop, headroom, load step, DC at loads
    for ref, spec in S.LDOS.items():
        low = ref.lower()
        loop = lt["sv_ldo_%s_loop" % low]
        pms = [s["pm_deg"] for s in loop["steps"]]
        cases = loop.get("cases", [])
        typ_i = next((i for i, c in enumerate(cases) if c.get("ckey") == "typ" and c.get("load") == "typ"), 0)
        put(low + "_loop", typ=pms[typ_i], worst=min(p for p in pms if p is not None), lim=PM_RULE_DEG,
            analytic_agreement_deg=loop["agreement_pm_deg"], by_case=[dict(c=c.get("ckey"), load=c.get("load"), pm=p)
                                                                      for c, p in zip(cases, pms)])
        # the sheet's output-capacitance window (regulators.py, derated): the row of the output capacitors judges the worse of
        # this window (a sheet limit) and the loop's phase margin (against the 45 deg reference); `c_worst` is the end of the
        # derated range nearer an edge of the window
        cap = regs[ref]["capacitance"]
        lo_c, hi_c = cap["limit_lo_uF"], cap["limit_hi_uF"]
        c_min, c_max = cap["c_min_shown_uF"], cap["c_max_uF"]
        put(low + "_cap", typ=cap["c_typ_uF"], c_min=c_min, c_max=c_max, lo=lo_c, hi=hi_c,
            worst=c_min if (c_min - lo_c) < (hi_c - c_max) else c_max,
            rests_on_assumed_rule=bool(c_min < cap["c_min_upper_uF"] - 1e-9))   # a part with no curve lowers the minimum
        h = hr[ref]
        put(low + "_headroom", typ=h["vin_typ"], worst=h["vin_min"], lim=h["need_worst"], margin_mv=h["margin_worst"] * 1e3,
            vdo_v=h["vdo_v"], margin_curve_mv=(h["margin_curve"] * 1e3 if h["margin_curve"] is not None else None))
        st = lt["sv_ldo_%s_step" % low]["steps"]
        put(low + "_step", typ=st[0]["dv_step"] * 1e3, worst=max(s["dv_step"] for s in st) * 1e3,
            v_out_min_input=st[-1]["v_final_max_load"], v_out_typ=st[0]["v_dc_typ_load"])
    # loads: every supply pin (rail_voltage.py), worst pin per part
    for ref, r in per_ref.items():
        put("pin_" + ref.lower(), typ=r["typ"], worst=r["worst"], lo=r["lo"], hi=r["hi"], pin=r["rail"] + " " + r["what"],
            verdict=r["verdict"])
    for rail, r in per_rail.items():
        put("rail_" + rail.lower().replace(" ", "_"), typ=r["typ"], worst=r["worst"], lo=r["lo"], hi=r["hi"],
            pin=r["ref"] + " " + r["what"])
    # thermal junctions at the required 70 C ambient, every hot part of thermal.py (13). A junction above the model's range
    # (thermal.MODEL_TJ_MAX_C, 175 C) is not a prediction: the row carries the range's edge with `*_above_range` set, and the
    # quantity it stands behind is the cooling the part needs (`h_required_wm2k`, against `h_still_air_wm2k`)
    tjson = j("thermal.json")
    tj_max = 175.0
    for ref in sorted(tjson["parts"]):
        t_typ = th["typ"]["by_ambient"]["required"][ref]["tj_c"]
        t_w = th["worst"]["by_ambient"]["required"][ref]["tj_c"]
        put("tj_" + ref.lower(), typ=min(t_typ, tj_max), worst=min(t_w, tj_max), typ_above_range=t_typ > tj_max,
            worst_above_range=t_w > tj_max, lim=tjson["parts"][ref]["tj_limit"][0], model_range_c=tj_max,
            h_required_wm2k=tjson["cooling"][ref]["h_required"], h_still_air_wm2k=tjson["inputs"]["h_main"])
    # ratings from the temperature audit
    for ref in ("R24", "R25", "R27"):
        a = au[ref]
        put("led_" + ref.lower(), typ=_f(a["p_applied_w"]), worst=_f(a["p_applied_w"]), lim=_f(a["p_rated_70c_w"]))
    a = au["CON1"]
    put("con1_temp", typ=_f(a["t_local_typ_max_c"]), worst=_f(a["t_local_max_c"]), lim=_f(a["rated_max_c"]))
    a = au["FB1"]
    put("beads_current", typ=_f(a["i_applied_a"]), worst=_f(a["i_applied_a"]), lim=_f(a["i_rated_local_worst_a"]) or _f(a["i_rated_70c_a"]))
    # capacitor ratings against the rail's highest voltage (every group)
    put("caps_ratings", groups=cap_ratings(au))
    return dict(source="analysis/31_power/survey.py (ana-01 audit, survey stage 1)", case=CASE, pm_rule_deg=PM_RULE_DEG,
                corners=corners(), headroom=hr, rows=rows)


def cap_ratings(au):
    """Lowest rated voltage on each rail against the rail's highest steady voltage (rail_voltage.py)."""
    import netlist  # noqa: PLC0415
    n = netlist.read()
    rv = j("rail_voltage.json")
    vmax = {}
    for r in rv["rows"]:
        vmax[r["rail"]] = max(vmax.get(r["rail"], 0.0), r["cases"][CASE]["max"])
    out = {}
    for net in ("/1V0", "/3V8", "/power/5V6", "/3V0", "/10V", "/5V", "/1V8", "/3V3A", "/3V3D", "/mixer/5VF", "/fpga/adc/3V0"):
        caps = sorted({r for r, _ in n.nets[net] if r.startswith("C") and n.comps[r]["value"] != "DNP"})
        rated = [(c, _f(au[c]["v_rated_v"])) for c in caps if c in au and _f(au[c]["v_rated_v"])]
        if not rated:
            continue
        c, v = min(rated, key=lambda x: x[1])
        rail = {"/power/5V6": "5V6", "/fpga/adc/3V0": "ADC 3V0", "/mixer/5VF": "5V"}.get(net, net.strip("/"))
        out[net] = dict(lowest=c, rated_v=v, rail_max_v=vmax.get(rail), ratio=(v / vmax[rail]) if vmax.get(rail) else None)
    return out


def thermal_note():
    """Board rise in open still air at 25 and 70 C ambient, by the film coefficient of record (plate_physics.still_air_h,
    the function thermal.py uses: both orientations, the worse taken), beside the former fixed h = 10. At 70 C it gives
    thermal.json's rises (45.5 and 71.7 C); nothing is written."""
    import plate_physics as PL  # noqa: PLC0415
    t = j("thermal.json")
    area_mm2, bbox = t["inputs"]["board_area_mm2"], t["inputs"]["board_bbox_mm"]
    out = {}
    for case in ("typ", "worst"):
        p = t["cases"][case]["board_total_w"]
        for amb in (25.0, 70.0):
            h = PL.still_air_h(p, amb, area_mm2, bbox)
            out["%s_%dC" % (case, amb)] = dict(p_w=p, rise_fixed_h10_c=p / (10.0 * 2 * area_mm2 * 1e-6),
                                               h=h["h"], rise_c=p / (h["h"] * 2 * area_mm2 * 1e-6),
                                               h_horizontal=h["horizontal"]["h"], h_vertical=h["vertical"]["h"])
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    if "--thermal-note" in argv:
        print(json.dumps(thermal_note(), indent=1))
        return 0
    data = build()
    text = json.dumps(data, indent=1, sort_keys=True) + "\n"
    if "--check" in argv:
        same = OUT.exists() and OUT.read_text() == text
        print("survey: check " + ("ok" if same else "differs from sim/survey.json"))
        return 0 if same else 1
    OUT.write_text(text)
    print("wrote", OUT.relative_to(ROOT), "-", len(data["rows"]), "rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
