"""Step 3: a powered state an option creates is matched to a state `sequencing` judged; an unjudged one is flagged, never assumed safe."""
from __future__ import annotations

import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.bringup import survey as SV
from analysis.bringup.models import states as ST

HO = ROOT / "analysis" / "_shared" / "handover"
SEQ = {
    "S1": {"rails_on": ["12V", "A"], "verdict": "safe", "verdict_why": "ok"},
    "S2": {"rails_on": ["12V", "A", "B"], "verdict": "not screened", "verdict_why": "no rating"},
    "S3": {"rails_on": ["12V", "B"], "verdict": "unsafe", "verdict_why": "over"},
}


def test_an_identical_rail_set_takes_the_verdict_of_the_sequencing_state():
    m = ST.match_state({"12V", "B"}, [], SEQ)
    assert m["key"] == "S3" and m["verdict"] == "unsafe" and m["diff"] == []


def test_a_rail_set_no_state_has_is_not_judged_and_names_the_nearest_state():
    m = ST.match_state({"12V", "A", "C"}, [], SEQ)
    assert m["key"] is None and m["verdict"] == ST.NOT_JUDGED and m["nearest"] in ("S1", "S2") and "C" in m["diff"]


def test_a_part_left_unpowered_inside_a_powered_rail_is_not_judged_even_with_an_identical_rail_set():
    m = ST.match_state({"12V", "A"}, ["U30 1V0"], SEQ)
    assert m["key"] is None and m["verdict"] == ST.NOT_JUDGED and m["nearest"] == "S1"


def test_only_safe_is_safe_and_counts_and_not_safe_follow():
    j = ST.judge_states([{"id": "x1", "rails_on": ["12V", "A"]}, {"id": "x2", "rails_on": ["12V", "A", "B"]}, {"id": "x3", "rails_on": ["Z"]}], SEQ)
    assert ST.counts(j) == {"safe": 1, "unsafe": 0, "not screened": 1, "not judged": 1}
    assert [s["id"] for s in ST.not_safe(j)] == ["x2", "x3"]


def test_breaks_closed_one_at_a_time_violate_the_close_together_rule():
    fpga = ["1V0", "1V8", "3V3D"]
    ok = {"n_breaks": 3, "states": [{"id": "s1", "isolated": ["U30 1V0", "U30 1V8", "U30 3V3D"]}, {"id": "s2", "isolated": []}]}
    bad = {"n_breaks": 3, "states": [{"id": "s1", "isolated": ["U30 1V0"]}]}
    assert ST.close_together_violations(ok, fpga) == []
    assert len(ST.close_together_violations(bad, fpga)) == 1
    assert ST.close_together_violations({"n_breaks": 0, "states": [{"id": "s", "isolated": []}]}, fpga) == []


@pytest.fixture(scope="module")
def iso():
    return SV.analyses()["isolation"]


def test_every_created_state_has_a_verdict_and_none_is_assumed_safe(iso):
    for o in iso["options"].values():
        assert o["states"] and all(s["seq_verdict"] in ST.VERDICTS for s in o["states"])
        assert o["n_not_safe"] == len(ST.not_safe(o["states"])) == len(o["states"]) - o["counts"]["safe"]
        assert o["close_together_violations"] == []
    assert sum(o["counts"]["safe"] for o in iso["options"].values()) == 0


def test_option_c_states_equal_the_built_by_12v_states_of_the_handover(iso):
    seq = yaml.safe_load((HO / "sequencing.yaml").read_text())["quantities"]["safe_powered_states"]["value"]["states"]
    built = {k: s for k, s in seq.items() if s["built_by_12v_alone"]}
    got = {s["seq_key"]: s for s in iso["options"]["c"]["states"]}
    assert set(got) == set(built)
    rank = {"safe": 0, "n/a": 0, "not screened": 1, "unsafe": 2}

    def worst(s):    # entering, sitting (the state's verdict) and leaving, from the raw hand-over rows
        ph = [s["judged_from"]["enter"]["verdict"], s["verdict"], s["judged_from"]["leave"]["verdict"]]
        return max(ph, key=lambda v: rank[v])
    assert all(got[k]["seq_verdict"] == worst(built[k]) and got[k]["rails_on"] == sorted(built[k]["rails_on"]) for k in built)
    assert all(got[k]["seq_verdict"] == "unsafe" and built[k]["verdict"] == "not screened" for k in built)     # sitting in them is only not screened; entering and leaving are unsafe


def test_flagged_option_rows_carry_their_findings():
    doc, _, _ = SV.build_survey()
    rows = {k: v for k, v in doc["rows"].items() if k.startswith("bru02_")}
    assert {r["finding"] for r in rows.values()} == {"BU4", "BU5", "BU6"} and all(r["needs_depth"] for r in rows.values())
