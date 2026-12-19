"""brd-03 review round 2: hand checks of the draw-back magnitudes (row seq04_adf_vp_draw), of the absolute-maximum rule as applied to each finding, and of the input-range gate. Expected values are arithmetic on the stored runs, the
power hand-over and the datasheet constants; the functions under test (`gate_of`, `gated_pairs`, `draw_back`) are only called to compare with that arithmetic."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pytest
import yaml

HERE = ROOT / "analysis" / "sequencing"
SURVEY = json.loads((HERE / "sim" / "survey.json").read_text())
ROWS = SURVEY["rows"]
POWER = yaml.safe_load((ROOT / "analysis/_shared/handover/power.yaml").read_text())["quantities"]
FINDINGS = {f["id"]: f for f in yaml.safe_load((ROOT / "spec/findings.yaml").read_text())["findings"]}
T_REM = 0.6                       # s, the instant 12 V is removed in the removal decks (the decks' own `.param`, models/removal.py)
LIMIT = 0.3                       # V, adi-adf4158-datasheet p7 Table 4: VP to VDD -0.3 V


def _run(name):
    for f in (HERE / "sim" / "removal").glob("*.json"):
        d = json.loads(f.read_text())
        if d["name"] == name:
            return d
    raise AssertionError(name)


def _i5v(exclude=()):
    """Nominal current of the loads of the 5V rail (power.yaml, the dividers and pull-ups are parts of the decks)."""
    return sum(x["typ_a"] for x in POWER["rail_load_current"]["value"]["loads"] if x["rail"] == "5V" and not x["id"].startswith("div_") and x["id"] not in ("pullup_r104", "pullup_r308") and x["id"] not in exclude)


def _hand_draw_back(name, style, i_nom):
    """Peak current, drawn charge, held charge of one stored run, by the arithmetic of the row: while 3V3A - 5V exceeds 0.3 V on a 1 us grid, the 5V loads draw their own demand."""
    r = _run(name)
    t = np.array(r["t_s"])
    tt = np.arange(T_REM, T_REM + 0.05, 1e-6)
    v5, va = (np.interp(tt, t, np.array(r["v"][n])) for n in ("n5v", "n3v3a"))
    m = (va - v5) > LIMIT
    assert m.any()
    v = np.maximum(v5, 0.0)
    i = i_nom * v / 5.0 if style == "r" else i_nom * np.minimum(1.0, v / 2.5)         # `r`: resistive (current proportional to the voltage); `ci`: constant current down to half the 5.0 V nominal, then proportional
    k = np.flatnonzero(m)
    caps = POWER["output_capacitance"]["value"]
    c_av = caps["U18"]["typ_f"] + caps["U24"]["typ_f"]
    return {"peak_ma": 1e3 * i[m].max(), "q_uc": 1e6 * i[m].sum() * 1e-6, "c_uf": c_av * 1e6, "q_avail_uc": 1e6 * c_av * (va[k[0]] - va[k[-1]]), "t_ms": 1e3 * m.sum() * 1e-6}


@pytest.mark.handcheck("SEQ-04")
def test_draw_back_row_from_the_stored_runs():
    on = _hand_draw_back("un_typ_r", "r", _i5v())                                  # PA on, typical: mixer 0.22 A + PA 0.621124 A, resistive
    off = _hand_draw_back("un_typ_r_pa0", "r", _i5v(exclude=("u14_vcc",)))         # PA off: the mixer's 0.22 A only
    won = _hand_draw_back("wall1000_ci", "ci", _i5v())                              # worst corner with the PA on: switched off at the wall, 1000 uF, constant-current loads
    woff = _hand_draw_back("wall1000_ci_pa0", "ci", _i5v(exclude=("u14_vcc",)))
    r = ROWS["seq04_adf_vp_draw"]
    assert r["typ"] == pytest.approx(on["peak_ma"], rel=0.02) and r["worst"] == pytest.approx(won["peak_ma"], rel=0.02)
    assert on["peak_ma"] == pytest.approx(503, abs=6) and won["peak_ma"] == pytest.approx(841.124, abs=0.5)             # the finding's 503 mA and 841 mA
    assert off["peak_ma"] == pytest.approx(27, abs=3) and woff["peak_ma"] == pytest.approx(220, abs=1)                  # PA off: 27 mA typical, 220 mA worst
    assert on["q_uc"] == pytest.approx(66, abs=5) and off["q_uc"] == pytest.approx(3.5, abs=0.5)                        # charge drawn: 66 uC and 3.5 uC typical
    assert on["q_avail_uc"] == pytest.approx(171, abs=8) and off["q_avail_uc"] == pytest.approx(34, abs=4)             # held between the 3V3A voltages at the start and the end of the excursion
    assert on["c_uf"] == pytest.approx(50.058 + 7.061, abs=1e-3) == pytest.approx(57.119, abs=1e-3)                    # typ_f of U18 and U24 (power.yaml); 40.41 uF of U18 is the minimum
    assert 40.412 == pytest.approx(POWER["output_capacitance"]["value"]["U18"]["min_f"] * 1e6, abs=1e-3)
    # the finding names the typical capacitance, not the minimum (numbers rendered from power.yaml)
    ev = FINDINGS["P38"]["evidence"]
    u18 = POWER["output_capacitance"]["value"]["U18"]
    assert f"{u18['typ_f'] * 1e6:.2f} uF typical" in ev and f"{u18['min_f'] * 1e6:.2f} uF is the minimum" in ev and f"{u18['min_f'] * 1e6:.1f} uF typical" not in ev
    assert f"{on['peak_ma']:.0f} mA" in ev and f"{won['peak_ma']:.0f} mA" in ev and f"{off['peak_ma']:.0f} mA" in ev and f"{woff['peak_ma']:.0f} mA" in ev and f"{on['c_uf']:.1f} uF" in ev


# ---- the rule, applied to each finding from the inputs its evidence states -------------------------------------------------------------------------------------------------------
RULE_MA = 100.0                   # mA, the latch-up test current of LTC2292 Note 3 (adi-ltc2293-2292-2291-datasheet p5), the rule's condition (3)
LIST = ("P24", "N6", "P27", "P37", "P38", "P39", "P41", "SQ3", "SQ5")


def _rule(typical_excursion, path, peak_ma, rated_ma=None):
    """ABS_MAX_RULE written out: A when (1) the excursion happens at the typical corner as built, (2) a source able to supply it drives a credible path (a structure the rating implies, or a path on the sheets), (3) the peak current reaches 100 mA or exceeds a stated rating."""
    return "A" if (typical_excursion and path in ("structure", "sheet") and (peak_ma >= RULE_MA or (rated_ma is not None and peak_ma > rated_ma))) else "B"


def _cdvdt_ma(name, rail_node):
    """Peak displacement current of the 470 nF ADJ bypass capacitor: C x the steepest fall of the output on a 1 us grid, from a stored removal run."""
    r = _run(name)
    t = np.array(r["t_s"])
    tt = np.arange(T_REM, T_REM + 0.01, 1e-6)
    v = np.interp(tt, t, np.array(r["v"][rail_node]))
    return 0.47e-6 * (-np.diff(v).min() / 1e-6) * 1e3


def _inputs():
    """finding: (the excursion happens at the typical corner as built, path, peak current in mA), every value from the stored rows, runs and hand-over by arithmetic."""
    r = ROWS
    an = max((r["seq04_adc_analog_up"]["worst"] - 0.3) / 49.9 * 1e3, (r["seq04_adc_analog_down"]["worst"] - 0.3) / 49.9 * 1e3)
    return {
        "P38": (r["seq04_adf_vp_down"]["typ"] > 0.3, "structure", r["seq04_adf_vp_draw"]["typ"]),                      # 503 mA demand of the 5V loads, PA on
        "P39": (r["seq03_oi_u21"]["typ"] > 0.3, "structure", r["seq03_path_u21"]["typ"]),                              # 208 mA through the modelled OUT-to-IN diode
        "P27": (r["seq03_adj_u22"]["typ"] < -0.3, "structure", _cdvdt_ma("un_typ_r", "n5v")),                          # C dV/dt of the 470 nF bypass: 27 mA
        "P24": (r["seq04_adc_analog_up"]["typ"] > 0.3, "structure", an),                                                 # 17.9 mA through R100 at the worst removal
        "N6": (r["seq04_adc_analog_up"]["typ"] > 0.3, "structure", an),
        "P37": (r["seq04_adf_in_down"]["typ"] > 0.3, "structure", (r["seq04_adf_in_down"]["worst"] - 0.3) / 33 * 1e3),    # typical removal 0.0 V: condition (1) fails
        "P41": (r["seq04_pa_en_seq"]["typ"] > 0, "sheet", 0.1),                                                          # the sheet's 100 uA enable current
        "SQ3": (r["seq03_oi_u20"]["typ"] > 0.3, "sheet", r["seq03_path_u19"]["typ"]),                                   # typical OUT minus IN 0.0 V
        "SQ5": (True, "sheet", (r["seq04_tune_vcc_down"]["worst"] - 0.7) / 4.7),                                         # U7 through R6 4.7k: 1.8 mA
    }


def _quoted(fid):
    """(value, format) of the numbers each finding states, from the rows and hand arithmetic; the text of the finding must hold each value written in its format."""
    r = ROWS
    caps = POWER["output_capacitance"]["value"]
    q39 = caps["U21"]["typ_f"] * 1e6 * r["seq03_oi_u21"]["typ"]                          # uF x V = uC: U21 output capacitance (power.yaml) x the voltage of the stored typical run
    an = lambda k: (r[k]["worst"] - 0.3) / 49.9 * 1e3                                    # noqa: E731
    return {
        "P38": [(r["seq04_adf_vp_draw"]["typ"], ".0f"), (r["seq04_adf_vp_draw"]["worst"], ".0f"), ((caps["U18"]["typ_f"] + caps["U24"]["typ_f"]) * 1e6, ".1f")],
        "P39": [(r["seq03_oi_u21"]["typ"], ".2f"), (r["seq03_path_u21"]["typ"], ".0f"), (r["seq03_path_u21"]["worst"], ".0f"), (caps["U21"]["typ_f"] * 1e6, ".3f"), (q39, ".1f")],
        "P41": [(r["seq04_pa_en_seq"]["worst"] + 1e-9, ".2f"), (r["seq04_pa_en_seq"]["typ"], ".2f")],
        "P27": [(0.47 * 3.4, ".1f"), (_cdvdt_ma("un_typ_r", "n5v"), ".1f"), (_cdvdt_ma("un_fast", "n5v"), ".1f")],
        "P24": [(an("seq04_adc_analog_up"), ".1f"), (an("seq04_adc_analog_down"), ".1f")],
        "N6": [(an("seq04_adc_analog_up"), ".1f")],
        "P37": [(r["seq04_adf_in_down"]["typ"], ".1f"), ((r["seq04_adf_in_down"]["worst"] - 0.3) / 33 * 1e3, ".0f")],
        "SQ3": [(r["seq03_path_u19"]["worst"], ".0f"), (r["seq03_oi_u20"]["typ"], ".1f")],
        "SQ5": [((r["seq04_tune_vcc_down"]["worst"] - 0.7) / 4.7, ".1f"), (r["seq04_tune_vcc_up"]["typ"], ".2f"), (r["seq04_tune_vcc_down"]["worst"], ".1f")],
    }[fid]


@pytest.mark.parametrize("fid", LIST)
def test_each_severity_follows_from_the_stated_inputs(fid):
    from analysis.sequencing.models import cross_rail as CR
    f = FINDINGS[fid]
    typ, path, ma = _inputs()[fid]
    assert f["severity"] == _rule(typ, path, ma), (fid, typ, path, ma)
    ev = f["evidence"]
    assert CR.RULE_CURRENT_MA == RULE_MA
    for v, fmt in _quoted(fid):
        assert format(v, fmt) in ev, (fid, v)
    if f["severity"] == "A":
        assert f.get("severity_reason")


def test_the_rule_names_every_finding_that_applies_it_and_its_current_boundary():
    from analysis.sequencing.models import cross_rail as CR
    assert "P24, N6, P27, P37, P38, P39, P41, SQ3 and SQ5" in CR.ABS_MAX_RULE
    assert "100 mA" in CR.ABS_MAX_RULE and "p5" in CR.ABS_MAX_RULE and "TYPICAL corner" in CR.ABS_MAX_RULE and CR.RULE_CURRENT_MA == RULE_MA


def test_severities_of_the_ruling():
    sev = {k: FINDINGS[k]["severity"] for k in LIST}
    assert sev == {"P38": "A", "P39": "A", "P24": "B", "N6": "B", "P27": "B", "P37": "B", "P41": "B", "SQ3": "B", "SQ5": "B"}
    # P39: the charge is U21's output capacitance (power.yaml) times the voltage of the stored typical run, 2.239 uF x 6.43 V = 14.4 uC; the old 2.4 uF (C98 + C21) is gone
    c = POWER["output_capacitance"]["value"]["U21"]["typ_f"]
    r = _run("un_typ_r")
    k = np.array(r["t_s"]) >= T_REM
    v = float((np.array(r["v"]["n10v"])[k] - np.array(r["v"]["n12"])[k]).max())
    assert c * v * 1e6 == pytest.approx(14.4, abs=0.05) and f"{c * v * 1e6:.1f} uC" in FINDINGS["P39"]["evidence"] and format(2.4 * v, ".0f") + " uC" not in FINDINGS["P39"]["evidence"]
    # P27: the ADJ bypass's own charge 0.47 uF x 3.4 V = 1.6 uC; its displacement current is under 100 mA in every sheets-only corner
    from analysis.sequencing.models import removal as RM
    assert 0.47e-6 * 3.4 * 1e6 == pytest.approx(1.6, abs=0.01)
    assert max(_cdvdt_ma(k, n) for k in RM.SHEETS_ONLY for n in ("n5v", "n1v8", "n3v3a")) < RULE_MA
    # PA-off removal, stated beside the PA-on one: 3.5 uC typical, against the 66 uC of the PA-on removal
    assert _hand_draw_back("un_typ_r_pa0", "r", _i5v(exclude=("u14_vcc",)))["q_uc"] < 5 < 15 < _hand_draw_back("un_typ_r", "r", _i5v())["q_uc"]


def test_p39_corners_under_the_limit_and_the_diode_runs():
    """The finding's statements on the sheets-only corners (OUT minus IN under 0.3 V) and on the diode runs, from the stored runs."""
    from analysis.sequencing.models import removal as RM
    peak = {}
    for k in RM.SHEETS_ONLY:
        r = _run(k)
        t = np.array(r["t_s"])
        peak[k] = float((np.array(r["v"]["n10v"]) - np.array(r["v"]["n12"]))[t >= T_REM].max())
    under = sorted(k for k, v in peak.items() if v < 0.3)
    ev = FINDINGS["P39"]["evidence"]
    assert under == ["wall2200_pa0"] and f"{peak['wall2200_pa0']:.3f} V" in ev and f"{sorted(peak.values())[1]:.3f} V" in ev and f"{len(peak) - len(under)} exceed it" in ev
    for name in ("un_typ_r_dlo", "un_fast_dlo"):
        r = _run(name)
        t = np.array(r["t_s"])
        d = np.array(r["v"]["n10v"]) - np.array(r["v"]["n12"])
        ip = int(np.argmax(np.where(t >= T_REM, d, -9)))
        assert d[ip] < 0.7                                                   # the assumed diode holds OUT minus IN under the 0.7 V
        j = ip + int(np.flatnonzero(d[ip:] < 0.4)[0])
        assert f"{np.array(r['v']['n10v'])[j]:.2f} V" in ev and f"{d[ip]:.2f} V" in ev


def test_tune_vcc_up_row_applies_the_rcv_off_filter():
    """Row seq04_tune_vcc_up: the largest 10V minus 3V0 over the instants where 3V0 is below 90 % of the lowest value of its rated-bound band (power.yaml), the same filter as the states table."""
    from analysis.sequencing.models import cross_rail as CR, powerup as PU
    lvl = 0.9 * POWER["rail_setpoints"]["value"]["3V0"]["cases"]["rated_bound"]["min_v"]
    assert CR.rcv_off_level(CR.BY_ID["tune_vcc"]) == pytest.approx(lvl)
    vals = {}
    for f in (HERE / "sim" / "powerup").glob("*.json"):
        d = json.loads(f.read_text())
        a, b = np.array(d["v"][PU.NODE["10V"]]), np.array(d["v"][PU.NODE["3V0"]])
        vals[d["name"]] = float((a - b)[b < lvl].max())
    assert ROWS["seq04_tune_vcc_up"]["typ"] == pytest.approx(vals["typ"], abs=1e-6) and ROWS["seq04_tune_vcc_up"]["typ"] == pytest.approx(0.28, abs=0.005)
    assert ROWS["seq04_tune_vcc_up"]["worst"] == pytest.approx(max(vals.values()), abs=1e-6)
    assert ROWS["seq04_tune_vcc_down"]["worst"] == pytest.approx(9.32, abs=0.01)             # removal: 3V0 at 0.05 V in the worst corner, unchanged


# ---- the input-range gate -----------------------------------------------------------------------------------------------------------------------------------------------------------------
LP5907 = {"3V0", "ADC_3V0"}                 # U20 and U39 (netlist values LP5907-3.0), from 3V8
LD39200 = {"3V3A", "3V3D", "1V8"}           # U24, U25, U23, from 3V8; 5V (U22) is fed from 5V6, 10V from 12 V


def test_gate_levels_and_gated_pairs():
    from analysis.sequencing.models import cross_rail as CR, powerup as PU
    ld, lp = 1.25, 2.2                      # st-ld39200-datasheet p7 (1.25 V < VIN < 6.0 V) and ti-lp5907-datasheet p4 5.3 (VIN min 2.2 V)
    want = {}
    for c in CR.CHECKS:
        rails = {c["drv"], c.get("rcv")}
        levels = ([lp] if rails & LP5907 else []) + ([ld] if rails & LD39200 else [])
        want[c["id"]] = max(levels) if levels else None
        g = CR.gate_of(c)
        assert (g["level"] if g else None) == want[c["id"]], c["id"]
    assert want["adc_analog"] == lp and want["adf_vp"] == ld and want["pa_en"] == ld and want["tune_vcc"] == lp
    assert want["tune_abs"] is None and want["cp_in"] is None                  # 10V and 5V are fed from 12 V and 5V6, not 3V8
    pairs = CR.gated_pairs(PU.NODE)
    # a gated pair is a check of kind over or unrated whose rails include one fed from 3V8; its limit is the check's (0.0 for unrated), its probe the 3V8 node
    exp = set()
    for c in CR.CHECKS:
        if c["kind"] in ("over", "unrated") and want[c["id"]] is not None:
            exp.add((PU.NODE[c["drv"]], PU.NODE[c["rcv"]], PU.NODE["3V8"], want[c["id"]], c["limit"] if c["limit"] is not None else 0.0))
    assert set(pairs) == exp and len(pairs) == len(set(pairs)) and pairs == sorted(pairs)
    assert PU.NODE["3V8"] == "n3v8" and all(p[2] == "n3v8" for p in pairs) and {p[3] for p in pairs} == {ld, lp}


# ---- one worst figure per quantity ------------------------------------------------------------------------------------------------------------------------------------------------------
def test_rows_use_the_rated_bound_running_state_like_the_states_table():
    rb = lambda r, k: POWER["rail_setpoints"]["value"][r]["cases"]["rated_bound"][k]       # noqa: E731
    for rid, drv, rcv in (("seq04_adc_analog_up", "3V3A", "ADC_3V0"), ("seq04_adc_dig_up", "3V3D", "ADC_3V0"), ("seq04_adf_in_up", "3V3D", "3V3A")):
        assert ROWS[rid]["worst"] == pytest.approx(rb(drv, "max_v") - rb(rcv, "min_v"), abs=1e-3), rid
    states = {s["id"]: s for s in SURVEY["states"]}
    full = {c["id"]: c for c in states["D3ARP"]["sit"]["checks"]}
    assert full["adc_analog"]["worst"]["diff_v"] == pytest.approx(ROWS["seq04_adc_analog_up"]["worst"], abs=1e-3)
    assert full["adc_dig"]["worst"]["diff_v"] == pytest.approx(ROWS["seq04_adc_dig_up"]["worst"], abs=1e-3)
    assert (ROWS['seq04_adc_analog_up']['worst'] - 0.3) / 49.9 * 1e3 == pytest.approx(6.0, abs=0.05)
    a, d = ROWS["seq04_adc_analog_up"]["worst"], ROWS["seq04_adc_dig_up"]["worst"]
    assert format(a, ".3f") in FINDINGS["P24"]["evidence"] and format(d, ".3f") in FINDINGS["P24"]["evidence"] and format(a, ".3f") in FINDINGS["N6"]["evidence"]
    assert format((a - 0.3) / 49.9 * 1e3, ".1f") in FINDINGS["N6"]["evidence"]


def test_tune_vcc_applies_only_with_3v0_off():
    from analysis.sequencing.models import states as ST
    up = {c["id"]: c for c in ST.static_checks(ST.supply_chain({"10V", "3V0"}))}["tune_vcc"]
    assert up["verdict"] == "safe" and "normal operation" in up["why"] and up["diff_v"] == 0.0
    down = {c["id"]: c for c in ST.static_checks({"10V", "12V"})}["tune_vcc"]
    assert down["verdict"] == "not screened" and down["diff_v"] > 7.0                          # 10 V on VTUNE with VCC (3V0) down: a difference with no rating on file
    for s in SURVEY["states"]:
        for c in s["sit"]["checks"]:
            if c["id"] == "tune_vcc" and "3V0" in s["rails_on"]:
                assert c["verdict"] == "safe", s["id"]
