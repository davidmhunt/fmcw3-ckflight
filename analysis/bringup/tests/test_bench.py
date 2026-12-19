"""BRU-04: RF access (u.FL taps only) and the bench measurements the open findings already ask for."""
from __future__ import annotations

import json
import pathlib
import re
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.bringup.models import bench as BN

SURVEY = ROOT / "analysis" / "bringup" / "sim" / "survey.json"


def _pad(ref, fp, net):
    return {"ref": ref, "footprint": fp, "net": net}


def test_connectors_are_the_sma_and_ufl_footprints_with_a_signal_pad_on_the_net():
    pads = [_pad("P1", "fmcw3:CONSMA003.062", "RF_IN"), _pad("P1", "fmcw3:CONSMA003.062", "GND"), _pad("J9", "Connector:U.FL", "TAP"), _pad("R1", "R_0402", "X")]
    assert BN.connectors(pads) == {"RF_IN": ["P1"], "TAP": ["J9"]}


def test_asked_keeps_open_findings_outside_the_domain_whose_text_asks_for_a_measurement_and_names_the_instrument():
    fs = [{"id": "X1", "status": "open", "severity": "B", "what": "w", "answered_by": "brd-99", "options": "Measure with a scope on 3V3D at power-up.", "sources": [{"netlist": "U1"}]},
          {"id": "X2", "status": "open", "severity": "B", "what": "w", "answered_by": "brd-99", "options": "Change the part."},
          {"id": "BU9", "status": "open", "severity": "B", "what": "w", "options": "bench check"},
          {"id": "X3", "status": "closed", "severity": "B", "what": "w", "options": "bench check"}]
    got = BN.asked(fs)
    assert [a["id"] for a in got] == ["X1"] and got[0]["instruments"] == ["oscilloscope"] and got[0]["sources"] == ["U1"]


def test_a_balanced_net_is_excluded_and_the_last_single_ended_net_before_a_balun_is_a_point():
    rf = {"A": {"chain": "LO", "order": 1, "parts": ["R1.1"], "kind": "single-ended"}, "B": {"chain": "LO", "order": 2, "parts": ["U26.3"], "kind": "balanced"}}
    pts, ex = BN.rf_points(None, rf, {}, set(), {})
    assert [p["net"] for p in pts] == ["A"] and "(balun)" in pts[0]["why"][0] and not pts[0]["access_today"]
    assert [e["net"] for e in ex] == ["B"]


def test_a_net_with_a_connector_footprint_has_access_today():
    rf = {"A": {"chain": "TX", "order": 1, "parts": ["U9.1", "P1.1"], "kind": "single-ended"}}
    pts, _ = BN.rf_points(None, rf, {"A": ["P1"]}, {"U9"}, {})
    assert pts[0]["access_today"] and pts[0]["connectors"] == ["P1"] and len(pts[0]["why"]) == 2


@pytest.mark.handcheck("BRU-04")
def test_handcheck_bru04_connectors_rf_points_and_measurement_count_from_the_files():
    """From the board text, rf_nets.yaml and the findings register, not through the models."""
    doc = json.loads(SURVEY.read_text())["bench"]
    pcb = (ROOT / "kicad" / "fmcw3.kicad_pcb").read_text()
    refs = sorted(re.findall(r'\(footprint "fmcw3:CONSMA003\.062"[\s\S]*?\(property "Reference" "(\w+)"', pcb))
    assert refs == ["P1", "P2", "U15"]
    assert sorted(doc["counts"]["connector_footprints"]) == refs
    rf = yaml.safe_load((ROOT / "analysis" / "_shared" / "rf_nets.yaml").read_text())["nets"]
    chain_nets = [n for n, v in rf.items() if v["chain"] in ("TX", "LO", "RX1", "RX2")]
    balanced = [n for n in chain_nets if rf[n]["kind"] != "single-ended"]
    assert sorted(e["net"] for e in doc["rf_excluded"]) == sorted(balanced)
    # every point is a net of the chains (or one a finding names) and has access exactly when a connector pad is on it
    for p in doc["rf_points"]:
        assert p["net"] in rf and p["access_today"] == any(r in p["parts"] for r in ("P1.1", "P2.1", "U15.1"))
    assert doc["counts"]["rf_points_with_access"] == 3 and doc["counts"]["rf_points"] == len(doc["rf_points"])
    # the measurements: every open finding outside BU whose `answered_by` names a bring-up or bench measurement is in the list; every entry is an open finding outside BU
    words = re.compile(r"bring-?up|bench|measure|scope", re.I)
    fs = {f["id"]: f for f in yaml.safe_load((ROOT / "spec" / "findings.yaml").read_text())["findings"]}
    got = {m["id"] for m in doc["measurements"]}
    named = {k for k, f in fs.items() if f.get("status") == "open" and not k.startswith("BU") and words.search(str(f.get("answered_by", "")))}
    assert named and named <= got
    assert all(fs[k]["status"] == "open" and not k.startswith("BU") for k in got)
    c = doc["counts"]
    assert c["measurements"] == len(got) == len(doc["measurements"])
    assert c["with_access"] + c["without_access"] + c["not_stated"] == len(got)
