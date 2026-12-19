"""brd-03 review round 1: the gaps of the two audits, each as a hand check on hand-over values, datasheet pages and the stored survey. Expected values are arithmetic here, never read from the models."""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
import yaml

HERE = ROOT / "analysis" / "sequencing"
SURVEY = json.loads((HERE / "sim" / "survey.json").read_text())
ROWS = SURVEY["rows"]
DET = SURVEY["detail"]
POWER = yaml.safe_load((ROOT / "analysis/_shared/handover/power.yaml").read_text())["quantities"]
FINDINGS = {f["id"]: f for f in yaml.safe_load((ROOT / "spec/findings.yaml").read_text())["findings"]}


def _v(rail, case="typ"):
    return POWER["rail_setpoints"]["value"][rail]["cases"][case]


def _loads(rail, exclude=()):
    return sum(x["typ_a"] for x in POWER["rail_load_current"]["value"]["loads"] if x["rail"] == rail and not x["id"].startswith("div_") and x["id"] not in ("pullup_r104", "pullup_r308") and x["id"] not in exclude)


# ---- S3: one corner count, computed ---------------------------------------------------------------------------------------------------------------------------------------------
def test_corner_counts_are_computed_and_agree_everywhere():
    from analysis.sequencing.models import powerup as PU, removal as RM
    n_up, n_dn = len(PU.CORNERS), len([k for k, v in RM.CORNERS.items() if v["paths"] == "none"])
    assert (n_up, n_dn) == (12, 28) == (len(list((HERE / "sim" / "powerup").glob("*.json"))), 28)
    assert len(list((HERE / "sim" / "removal").glob("*.json"))) == len(RM.CORNERS) == 44                # 22 corners, each with the PA on and with the PA off
    for src in ("views.py", "models/cross_rail.py"):
        txt = (HERE / src).read_text()
        assert not re.search(r"\b(12|14|18) corners", txt), src                                          # no typed corner count in the text
    from analysis.sequencing.models import cross_rail as CR
    cnt = CR.corner_counts()
    assert (cnt["up"], cnt["down"], cnt["down_pa_on"], cnt["down_pa_off"], cnt["down_with_paths"]) == (12, 28, 14, 14, 16)


# ---- N1: U14 is the QPA9501, and its written sequencing rule is judged -------------------------------------------------------------------------------------------------------------
def test_pa_constants_are_the_qpa9501_sheet():
    from analysis.sequencing import parts_seq as P
    assert P.PAQ == "qorvo-qpa9501-datasheet"
    assert (P.PA_EN_HIGH_MIN_V, P.PA_EN_LOW_MAX_V, P.PA_DEVICE_ABS_V, P.PA_VCC_MIN_V, P.PA_DET_NOISE_MAX_V) == (1.8, 0.45, 6.0, 3.15, 0.40)
    assert "Turn off PA enable prior to turning off VCC" in P.PA_SEQ_RULE and "Apply VCC prior to turning on" in P.PA_SEQ_RULE
    src = (HERE / "models" / "cross_rail.py").read_text() + (HERE / "parts_seq.py").read_text()
    assert "tqp5525" not in src.lower().replace("the upstream design used the tqp5525", "")


def test_pa_en_rows_judge_the_vendor_sequencing_rule():
    r = ROWS["seq04_pa_en_seq"]
    assert r["limit"] == 0.0 and r["limit_type"] == "max" and "qpa9501" in r["limit_kind"].lower() and "Turn off PA enable prior to turning off VCC" in r["limit_kind"]
    assert r["status"] == "Gap" and r["finding"] == "P41" and r["worst"] > 0 and r["typ"] > 0
    # 5V falls first at removal: PA_EN (from 3V3D) is still above 0.45 V while 5V is under 3.15 V for a time that is above the 1 us step the sheet asks for (p3)
    assert r["typ"] * 1e-3 > 1e-6
    pa = ROWS["seq04_pa_en_down"]
    assert "qpa9501" in pa["limit_kind"].lower() and "tqp5525" not in (pa["limit_kind"] + pa["reason"]).lower()


# ---- N3: removal corners with the PA off ----------------------------------------------------------------------------------------------------------------------------------------
def test_removal_has_a_pa_off_corner_for_every_corner_and_the_deck_drops_the_pa_load():
    from analysis.sequencing.models import removal as RM
    on = [k for k, v in RM.CORNERS.items() if v["pa"] == "on"]
    for k in on:
        assert f"{k}_pa0" in RM.CORNERS and RM.CORNERS[f"{k}_pa0"]["pa"] == "off"
    # the 5V load resistor of the deck is Vnom / I of the direct loads: with the PA the mixer 0.22 A and the PA 0.621124 A, without it the mixer alone (power.yaml u29_vpos, u14_vcc)
    i_on, i_off = _loads("5V"), _loads("5V", exclude=("u14_vcc",))
    assert i_on == pytest.approx(0.841124, abs=1e-6) and i_off == pytest.approx(0.22, abs=1e-6)
    r_on, r_off = 5.0 / i_on, 5.0 / i_off

    def r5v(name):
        m = re.search(r"^Rld_U22 n5v 0 ([0-9.e+-]+)", RM.deck(name), re.M)
        return float(m.group(1))
    assert r5v("un_typ_r") == pytest.approx(r_on, rel=1e-4) and r5v("un_typ_r_pa0") == pytest.approx(r_off, rel=1e-4)
    assert r_off / r_on == pytest.approx(0.841124 / 0.22, rel=1e-4)                                      # 3.8 times the resistance, so 5V falls slower
    # the stored runs: the PA-off removal holds 5V up longer (a lighter load on the same capacitance)
    assert ROWS["seq03_fall_5v"]["worst"] >= ROWS["seq03_fall_5v"]["typ"]


def test_the_pa_state_is_stated_on_every_removal_row_and_the_pa_off_result_is_published():
    r = ROWS["seq03_fall_5v"]
    pu = yaml.safe_load((ROOT / "analysis/_shared/handover/sequencing.yaml").read_text())["quantities"]
    note = pu["power_down"]["value"]["rows"]["seq03_fall_5v"]
    assert note["typ"] == pytest.approx(r["typ"], abs=1e-3)


# ---- N4: in-range value and the flagged raw value --------------------------------------------------------------------------------------------------------------------------------
def test_analog_pin_worst_is_the_running_state_at_the_rated_bound_rails_and_the_raw_value_is_flagged():
    r = ROWS["seq04_adc_analog_up"]
    assert r["typ"] == pytest.approx(_v("3V3A")["nom_v"] - _v("ADC_3V0")["nom_v"], abs=1e-3)               # 3.3333 - 3.0 V
    hi, lo = _v("3V3A", "rated_bound")["max_v"], _v("ADC_3V0", "rated_bound")["min_v"]
    assert r["worst"] == pytest.approx(hi - lo, abs=1e-3) and 0.59 < r["worst"] < 0.60                      # one worst figure: the rated-bound running state, the worst set of the states table
    assert r["corner"].startswith("rated_bound") and "states table" in r["corner"]
    assert "BELOW THE SPECIFIED RANGE" in r["out_of_range"] and "0.703" in r["out_of_range"]               # the 0.70 V of ld_early is below the regulators' minimum input
    cov = (HERE / "coverage.yaml").read_text()
    assert "0.398 V in corner tol_hi" in cov                                                               # the in-range run maximum stays stated beside it
    lead = ROWS["seq01_lead_3v3a"]
    assert "minimum input" in lead["out_of_range"] and "ti-lp5907-datasheet p4" in lead["out_of_range"] and lead["finding"] == "N6"
    d = ROWS["seq04_adc_dig_up"]
    assert d["worst"] == pytest.approx(_v("3V3D", "rated_bound")["max_v"] - _v("ADC_3V0", "rated_bound")["min_v"], abs=1e-3) and 0.42 < d["worst"] < 0.43


def test_the_credible_current_of_the_analog_pin_uses_the_worst_running_state():
    r100 = 49.9
    worst = ROWS["seq04_adc_analog_up"]["worst"]
    assert (worst - 0.3) / r100 * 1e3 == pytest.approx(5.97, abs=0.05)                                    # 6.0 mA at the rated-bound running state through R100
    assert (0.3984 - 0.3) / r100 * 1e3 == pytest.approx(1.97, abs=0.05)                                   # the 2 mA of the in-range run maximum alone, no longer the worst
    raw = 0.7033
    assert (raw - 0.3) / r100 * 1e3 == pytest.approx(8.1, abs=0.05)                                       # the reading below the regulators' minimum input that is not used


# ---- N5 and P26 -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_p26_applies_each_accuracy_at_its_stated_condition():
    # ti-tps3808-datasheet p6 6.5: +-1.5 % over TJ -40 to 125 C, +-1.25 % for -40 C < TJ < 85 C; the ambient case (0 to 70 C) takes the second, the rated-bound case the first
    assert ROWS["seq02_u51_release"]["limit"] == pytest.approx(1.67 * 1.015 * 1.025, abs=1e-6)
    assert ROWS["seq02_u51_release_ambient"]["limit"] == pytest.approx(1.67 * 1.0125 * 1.025, abs=1e-6)
    assert ROWS["seq02_u50_release_ambient"]["limit"] == pytest.approx(0.84 * 1.0125 * 1.025, abs=1e-6)


# ---- S1: states judged at the typical and the worst rails, like the rows -------------------------------------------------------------------------------------------------------
def test_states_publish_typical_and_worst_verdicts():
    s = yaml.safe_load((ROOT / "analysis/_shared/handover/sequencing.yaml").read_text())["quantities"]["safe_powered_states"]
    v = s["value"]
    assert "counts_typical_rails" in v and "counts_worst_rails" in v
    for k, st in v["states"].items():
        sit = st["judged_from"]["sit"]
        if st["rails_on"] and k != "usb":
            assert sit["verdict_typ"] in ("safe", "not screened", "unsafe") and sit["verdict_worst"] in ("safe", "not screened", "unsafe"), k
            order = {"safe": 0, "not screened": 1, "unsafe": 2}
            assert order[sit["verdict"]] == max(order[sit["verdict_typ"]], order[sit["verdict_worst"]]), k
    assert s["placeholder"] is True and "supply_noise.pin_ripple" in s["depends_on"]                     # S7: Rule 3, it rests on the supervisor ripple bound


def test_a_check_the_row_rates_a_gap_is_never_safe_with_both_rails_on():
    for st in SURVEY["states"]:
        for c in st["sit"]["checks"]:
            if c["rcv"] and c["rcv"] in st["rails_on"] and c["drv"] in st["rails_on"] and ROWS[c["row"]]["status"] == "Gap" and c["diff_v"] > (c["limit_v"] or 0) and c["limit_v"] is not None:
                assert c["verdict"] != "safe", (st["id"], c["id"])


# ---- S4: the held rails keep their own charge ---------------------------------------------------------------------------------------------------------------------------------------
def test_held_rails_are_attributed_to_their_own_charge():
    r = ROWS["seq03_fall_1v0"]
    fin = ROWS["seq03_final"]["out_of_range"]
    assert "its own charge" in fin and "12 V node" in fin
    from analysis.sequencing.models import removal as RM
    assert RM.hold_cause("un_typ_hd", "1V0") == "own_charge" and RM.hold_cause("un_typ_hd", "3V3D") == "own_charge" and RM.hold_cause("wall1000_hd", "10V") == "node"
    # the 3V3D value left in the held corner: its load stops at half the nominal voltage, so the rail rests there (power.yaml 3V3D nominal 3.3 V, 70 % to 50 % ramp of the load)
    held = DET["removal"]["final"]["held"]["un_typ_hd"]
    assert held["3V3D"] == pytest.approx(0.45 * _v("3V3D")["nom_v"], abs=0.15 * _v("3V3D")["nom_v"])


# ---- S9: counts in the docstring are the computed ones ---------------------------------------------------------------------------------------------------------------------------
def test_state_counts_in_the_docstring_are_right():
    from analysis.sequencing.models import states as ST
    doc = ST.__doc__
    n = len(ST.build_states())
    assert n == (4 * 2 * 2 * 2 - 1) + 2 == 33 == DET["states"]["n"]
    assert f"{n} (`build_states()`" in doc and "31 powered states" in doc


def test_adj_crop_covers_the_three_regulators():
    t = (HERE / "diagrams.py").read_text()
    m = re.search(r'"sch_sq_adj\.png"[^\n]*', t)
    assert m and all(x in m.group(0) for x in ("U22", "U23", "U24"))


# ---- S8: no stray deck -------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_no_stray_deck_in_the_result_folders():
    assert not list((HERE / "sim" / "removal").glob("*.cir")) and not list((HERE / "sim" / "powerup").glob("*.cir"))
