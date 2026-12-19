"""SEQ-07: hand checks of the table of safe powered states. The counts are arithmetic on the regulator chain; the verdicts are re-derived here from the sheet limits and the survey rows, not from the model."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
import yaml

SURVEY = json.loads((ROOT / "analysis/sequencing/sim/survey.json").read_text())
ROWS = SURVEY["rows"]
STATES = {s["id"]: s for s in SURVEY["states"]}
POWER = yaml.safe_load((ROOT / "analysis/_shared/handover/power.yaml").read_text())["quantities"]


def _nom(rail):
    return POWER["rail_setpoints"]["value"][rail]["cases"]["typ"]["nom_v"]


@pytest.mark.handcheck("SEQ-07")
def test_the_enumeration_is_counted_from_the_regulator_chain():
    # 12 V on: U17 and U21 (2 x 2), U18 off or on with its five LDOs free (1 + 2^5), U19 off or on with U22 free (1 + 2): the combinations that respect the input chain
    with_12v = 2 * 2 * (1 + 2 ** 5) * (1 + 2)
    assert with_12v == 396
    s = SURVEY["detail"]["states"]
    assert s["n_chain_consistent"] == with_12v + 1 and s["n_chain_consistent_12v"] == with_12v and s["n_raw"] == 2 ** 10
    # four depths of the digital chain x analogue x RF x PA and mixer, less the case with nothing on, plus off and USB only
    assert s["n"] == (4 * 2 * 2 * 2 - 1) + 2 == len(STATES) == 33
    assert s["safe"] + s["unsafe"] + s["not_screened"] == s["n"]
    assert s["n_built"] == 3 and {k for k, v in STATES.items() if v["built"]} == {"D1ARP", "D2ARP", "D3ARP"}


@pytest.mark.handcheck("SEQ-07")
def test_a_digital_only_state_drives_the_pll_and_adc_pins_beyond_their_sheets():
    # D3: 3V3D up, 3V3A and ADC_3V0 down: a pin driven from 3V3D sits at 3.3 V against the receiver's own 0 V + 0.3 V (adi-adf4158-datasheet p7, adi-ltc2293-2292-2291-datasheet p2)
    d3 = STATES["D3"]
    over = _nom("3V3D") - 0.0
    assert over > 0.3 + 1.0
    bad = {c["id"] for c in d3["sit"]["checks"] if c["verdict"] == "unsafe"}
    assert {"adf_in", "adc_dig"} <= bad and d3["verdict"] == "unsafe"
    # every row named is a row of the survey
    for s in STATES.values():
        for i in s["evidence"]:
            assert i in ROWS, i


def _band(rail):
    c = POWER["rail_setpoints"]["value"][rail]["cases"]["rated_bound"]
    return c["min_v"], c["max_v"]


@pytest.mark.handcheck("SEQ-07")
def test_the_full_state_is_not_safe_at_zero_margin_and_none_is_safe_without_evidence():
    full = STATES["D3ARP"]
    assert full["built"]
    # every rail on: the clock and control pins of the converter are driven from 3V3D at 3.3 V against VDD ADC_3V0 3.0 V + 0.3 V (adi-ltc2293-2292-2291-datasheet p2): 0 % margin at the typical rails
    assert _nom("3V3D") - _nom("ADC_3V0") == pytest.approx(0.3, abs=1e-9)
    chk = {c["id"]: c for c in full["sit"]["checks"]}
    d = chk["adc_dig"]
    assert d["limit_v"] == 0.3
    # the same rule as the rows: a margin under 10 % of the limit is Marginal, below zero a Gap; at the worst (rated-bound) rails the difference is above the limit
    lo, hi = _band("ADC_3V0")[0], _band("3V3D")[1]
    assert hi - lo > 0.3
    assert d["typ"]["status"] in ("Marginal", "Gap") and d["worst"]["status"] == "Gap" and d["worst"]["diff_v"] == pytest.approx(hi - lo, abs=1e-6)
    assert d["verdict"] == "not screened" and d["worst"]["verdict"] == "not screened"       # both rails on: never safe, and not called unsafe (the pin sits at its signal level in operation)
    assert ROWS[d["row"]]["status"] == "Gap"                                               # the SEQ-04 row rates the same check a Gap
    assert full["verdict"] == "not screened" and full["sit"]["verdict_typ"] != "unsafe"
    # no state with both rails of a check on passes a check whose static worst difference is over its limit
    for st in STATES.values():
        for c in st["sit"]["checks"]:
            if c["rcv"] and c["rcv"] in st["rails_on"] and c["drv"] in st["rails_on"] and c["limit_v"] is not None and c["diff_v"] > c["limit_v"] + 1e-9:
                assert c["verdict"] != "safe", (st["id"], c["id"])
    assert {j["row"] for j in full["sit"]["rows"]} >= {"seq01_final_1v0", "seq01_final_3v3d", "seq01_final_5v"}
    assert all(ROWS[j["row"]]["margin"] >= 0 for j in full["sit"]["rows"])
    assert full["enter"]["verdict"] == "unsafe"                           # the slowest 1V8 ramp is above 50 ms (P3), 3V3D faster than 0.2 ms (P23), U51 release margin negative (P26)
    assert ROWS["seq01_ramp_max_1v8"]["margin"] < 0 and ROWS["seq02_u51_release"]["margin"] < 0
    # no state is judged on an empty evidence list except the unpowered one: every powered state has every check of SEQ-04 (one `seq04_*_up` row each) applied, USB only has the SEQ-05 rows
    n_checks = len([i for i in ROWS if i.startswith("seq04_") and i.endswith("_up")])
    assert n_checks >= 10
    for k, s in STATES.items():
        assert k == "off" or len(s["sit"]["checks"]) == n_checks or (k == "usb" and s["sit"]["rows"]), k
        assert k == "off" or s["evidence"], k
    assert STATES["usb"]["verdict"] == "not screened"                      # SEQ-05: the 3V3D level rests on an assumed clamp and an unrated pin
    assert STATES["off"]["leave"]["verdict"] == "not screened"             # SQ4: 12V and 10V stay up behind an adapter


@pytest.mark.handcheck("SEQ-07")
def test_seq07_has_a_row_with_a_limit_and_a_source():
    r = ROWS["seq07_built_unsafe"]
    assert r["limit"] == 0.5 and r["limit_type"] == "max"          # a count of states that must be none: 0.5 keeps the margin a percentage (a zero limit would flag the row for a deep dive); one unsafe state is a Gap
    assert "none is allowed" in r["limit_kind"] and "REQ-06" in r["limit_kind"] and "Step 8" in r["limit_kind"]
    built = [s for s in STATES.values() if s["built"]]
    assert len(built) == 3
    assert r["typ"] == sum(1 for s in built if s["sit"]["verdict_typ"] == "unsafe") == SURVEY["detail"]["states"]["n_built_unsafe_typ"]
    assert r["worst"] == sum(1 for s in built if s["sit"]["verdict_worst"] == "unsafe") == SURVEY["detail"]["states"]["n_built_unsafe_worst"]
    assert r["status"] in ("Meets", "Gap")


def test_row_judgement_rules():
    from analysis.sequencing.models import states as ST
    base = {"method": "simulated", "limit": 1.0, "margin": 0.5, "out_of_range": "", "limit_role": "limit", "unit": "V", "status": "Meets"}
    assert ST.judge_row(base)[0] == "safe"
    assert ST.judge_row({**base, "margin": -0.1})[0] == "unsafe"
    assert ST.judge_row({**base, "margin": -0.1, "out_of_range": "assumed path"})[0] == "not screened"
    assert ST.judge_row({**base, "margin": -0.1, "limit_role": "reference"})[0] == "not screened"
    assert ST.judge_row({**base, "limit": None, "margin": None})[0] == "information"
    assert ST.judge_row({**base, "method": "not evaluated"})[0] == "not screened"
    assert ST.judge_row({**base, "status": "Marginal"})[1].startswith("marginal")
    assert ST.worst([]) == "not screened" and ST.worst(["safe", "unsafe", "not screened"]) == "unsafe"


def test_static_checks_follow_the_rails():
    from analysis.sequencing.models import states as ST
    full = {c["id"]: c for c in ST.static_checks(ST.supply_chain(set(ST.GROUPS["D"]) | set(ST.GROUPS["A"]) | set(ST.GROUPS["R"]) | set(ST.GROUPS["P"])))}
    assert not any(c["verdict"] == "unsafe" for c in full.values())             # every rail on: nothing is judged unsafe from the static levels
    assert full["adc_dig"]["verdict"] != "safe" and full["adc_analog"]["verdict"] != "safe"       # at the limit at the typical rails (0 % margin), over it at the worst rails: not shown safe
    assert full["pa_en"]["verdict"] == "safe" and full["mix_enbl_abs"]["verdict"] == "safe"       # 3V3D under 5V; 3.3 V against 5.5 V
    only_3v3d = {c["id"]: c for c in ST.static_checks(ST.supply_chain({"1V0", "1V8", "3V3D"}))}
    assert only_3v3d["adf_in"]["verdict"] == "unsafe" and only_3v3d["adf_in"]["diff_typ_v"] == pytest.approx(_nom("3V3D"))
    assert ST.supply_chain({"5V"}) == {"5V", "5V6", "12V"} and ST.supply_chain({"3V3D"}) == {"3V3D", "3V8", "12V"}
    # judged like the rows: 0.26 against 0.3 V leaves 13 % (Meets), 0.28 leaves 6.7 % (under 10 %: Marginal), 0.31 is below zero (Gap)
    assert ST.judge_static(0.26, 0.3)[0] == "Meets" and ST.judge_static(0.28, 0.3)[0] == "Marginal" and ST.judge_static(0.31, 0.3)[0] == "Gap"
