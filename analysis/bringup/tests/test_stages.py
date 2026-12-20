"""BRU-03: the staged first power-up, its expected voltages, current limits and sequencing verdicts."""
from __future__ import annotations

import json
import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.bringup import survey as SV
from analysis.bringup.models import stages as STG

HO = ROOT / "analysis" / "_shared" / "handover"
SURVEY = ROOT / "analysis" / "bringup" / "sim" / "survey.json"

SEQ = {"groups": {"D": ["a"], "A": ["b"], "R": ["c"]}, "states": {
    "off": {"depth": None, "groups": [], "rails_on": []},
    "D1": {"depth": 1, "groups": ["D"], "rails_on": ["12V", "a"]},
    "D2": {"depth": 2, "groups": ["D"], "rails_on": ["12V", "a", "x"]},
    "D2A": {"depth": 2, "groups": ["D", "A"], "rails_on": ["12V", "a", "x", "b"]},
    "D2AR": {"depth": 2, "groups": ["D", "A", "R"], "rails_on": ["12V", "a", "x", "b", "c"]},
    "D1R": {"depth": 1, "groups": ["D", "R"], "rails_on": ["12V", "a", "c"]}}}


def test_ladder_is_off_then_the_first_group_by_depth_then_the_other_groups_added_in_listed_order():
    assert STG.ladder(SEQ) == [("S0", "off"), ("S1", "D1"), ("S2", "D2"), ("S3", "D2A"), ("S4", "D2AR")]


def test_ladder_fails_when_the_hand_over_has_no_state_for_a_step():
    bad = {"groups": SEQ["groups"], "states": {k: v for k, v in SEQ["states"].items() if k != "D2A"}}
    with pytest.raises(KeyError):
        STG.ladder(bad)


@pytest.fixture(scope="module")
def stages():
    return SV.analyses()["stages"]


def test_every_stage_is_judged_by_sequencing_and_only_safe_is_safe(stages):
    v = [s["seq_verdict"] for s in stages["stages"]]
    assert v[0] == "safe" and "safe" not in v[1:]          # S0 has nothing connected; no running stage is safe in entering, sitting and leaving it
    assert all(s["seq_key"] == s["state"] for s in stages["stages"])      # each ladder state is a state sequencing holds
    assert {s["seq_verdict"] for s in stages["stages"]} <= {"safe", "unsafe", "not screened", "not judged"}


def test_a_stage_is_safe_only_if_entering_sitting_and_leaving_are_each_safe():
    from analysis.bringup.models import states as ST
    assert ST.combine({"enter": "n/a", "sit": "safe", "leave": "safe"}) == "safe"
    assert ST.combine({"enter": "n/a", "sit": "safe", "leave": "not screened"}) == "not screened"
    assert ST.combine({"enter": "not screened", "sit": "safe", "leave": "unsafe"}) == "unsafe"
    seq = {"x": {"rails_on": ["12V", "a"], "verdict": "safe", "verdict_why": "ok", "judged_from": {
        "sit": {"verdict": "safe", "rows": []}, "enter": {"verdict": "n/a", "rows": []},
        "leave": {"verdict": "unsafe", "rows": [{"row": "r1", "verdict": "unsafe", "why": "w"}, {"row": "r2", "verdict": "safe", "why": "w"}]}}}}
    m = ST.match_state({"12V", "a"}, [], seq, {"r1": "P99"})
    assert m["verdict"] == "unsafe" and m["phases"] == {"enter": "n/a", "sit": "safe", "leave": "unsafe"}
    assert m["phase_rows"]["leave"]["rows"] == [{"row": "r1", "verdict": "unsafe", "finding": "P99"}]


def test_stages_with_a_bad_leave_or_enter_name_the_findings_sequencing_gives_the_rows(stages):
    by = {s["id"]: s for s in stages["stages"]}
    assert by["S2"]["seq_phases"]["leave"] == "unsafe" and {r["finding"] for r in by["S2"]["seq_phase_rows"]["leave"]["rows"] if r["verdict"] == "unsafe"} == {"P27"}
    assert "P39" in {r["finding"] for r in by["S5"]["seq_phase_rows"]["leave"]["rows"] if r["verdict"] == "unsafe"}
    assert {"P3", "P23", "P26"} <= {r["finding"] for r in by["S6"]["seq_phase_rows"]["enter"]["rows"] if r["verdict"] == "unsafe"}


def test_every_value_names_a_field_of_a_hand_over(stages):
    for s in stages["stages"]:
        for t in s["test_points"]:
            assert all(f.startswith("power.rail_setpoints.value.") for f in t["fields"].values())
        for term in s["current"]["terms"]:
            assert term["typ_field"].startswith("power.rail_load_current.value.") and term["max_field"].startswith("power.rail_load_current.value.")
        for c in s["clocks"]:
            assert c["hz_field"].startswith("clocks.clock_frequencies.value.") and c["level_field"].startswith("clocks.probe_levels.value.")
        for g in s["signals"]:
            assert g["fields"]["polarity"].startswith("digital_io.enable_reset_pg_polarity.value")


def test_values_no_hand_over_publishes_are_gaps_not_numbers(stages):
    assert {g["id"] for g in stages["gaps"]} == {"stage_current", "enable_polarity", "off_rail_level"}


@pytest.mark.handcheck("BRU-03")
def test_handcheck_bru03_ladder_verdicts_voltages_and_current_limits_from_the_handovers():
    """From the raw hand-over files: the verdict of each ladder state, the 1V0 window, the S1 and last-stage current limits."""
    pw = yaml.safe_load((HO / "power.yaml").read_text())["quantities"]
    sq = yaml.safe_load((HO / "sequencing.yaml").read_text())["quantities"]["safe_powered_states"]["value"]["states"]
    ladder = ["off", "D1", "D2", "D3", "D3A", "D3AR", "D3ARP"]
    order = {"safe": 0, "n/a": 0, "not screened": 1, "unsafe": 2}

    def stage_verdict(k, running):          # a running stage: the worst of entering, sitting (`verdict`) and leaving; stage S0 has nothing connected: sitting only
        jf = sq[k]["judged_from"]
        ph = [jf["enter"]["verdict"], sq[k]["verdict"], jf["leave"]["verdict"]] if running else [sq[k]["verdict"]]
        w = max(ph, key=lambda x: order[x])
        return "safe" if order[w] == 0 else w
    want = [stage_verdict(k, i > 0) for i, k in enumerate(ladder)]
    assert want == ["safe", "not screened", "unsafe", "unsafe", "unsafe", "unsafe", "unsafe"]
    doc = json.loads(SURVEY.read_text())
    got = [s["seq_verdict"] for s in doc["stages"]["stages"]]
    assert got == want
    assert [s["state"] for s in doc["stages"]["stages"]] == ladder
    # 1V0 window and typical: the ambient case of the set-point table
    one = pw["rail_setpoints"]["value"]["1V0"]["cases"]
    s1 = doc["stages"]["stages"][1]
    tp = next(t for t in s1["test_points"] if t["rail"] == "1V0")
    assert (tp["typ_v"], tp["min_v"], tp["max_v"]) == (one["typ"]["nom_v"], one["ambient"]["min_v"], one["ambient"]["max_v"])
    # S1 runs U17 (12V -> 1V0) and the loads on the 12 V node: their published maxima
    load = pw["rail_load_current"]["value"]
    d12 = sum(x["max_a"] for x in load["loads"] if x["rail"] == "12V")
    u17 = next(x for x in load["regulator_inputs"] if x["ref"] == "U17")
    assert abs(s1["current"]["limit_a"] - (d12 + u17["max_a"])) < 1e-6
    # the last stage runs every 12 V regulator: the published board total at 11.4 V in
    last = doc["stages"]["stages"][-1]["current"]
    assert abs(last["limit_a"] - load["input_12v"]["max_a_at_11v4"]) < 1e-4
    assert abs(last["typ_a"] - load["input_12v"]["typ_a_at_12v"]) < 1e-4
    # the three states sequencing gives as built by 12 V alone include the last stage
    assert sq["D3ARP"]["built_by_12v_alone"] and not sq["D3"]["built_by_12v_alone"]
