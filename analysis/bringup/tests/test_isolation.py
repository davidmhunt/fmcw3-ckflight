"""BRU-02: the three rail-isolation options of PLAN.md section 5, side by side, none chosen."""
from __future__ import annotations

import pathlib
import re
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import netlist as NL
from analysis.bringup import inputs as IN
from analysis.bringup import survey as SV
from analysis.bringup.models import isolation as ISO

HO = ROOT / "analysis" / "_shared" / "handover"
PLAN = (ROOT / "PLAN.md").read_text()


@pytest.fixture(scope="module")
def iso():
    return SV.analyses()["isolation"]


def test_settle_follows_the_regulator_tree_and_a_cut_regulator_stays_off():
    regs = {"U1": {"rail_in": "12V", "rail_out": "A"}, "U2": {"rail_in": "A", "rail_out": "B"}, "U3": {"rail_in": "12V", "rail_out": "C"}}
    assert ISO.settle(regs, {"12V"}, set()) == {"12V", "A", "B", "C"}
    assert ISO.settle(regs, {"12V"}, {"U1"}) == {"12V", "C"}
    assert ISO.settle(regs, set(), set()) == set()


def test_rail_pins_groups_the_regulator_the_sense_divider_the_supervisor_the_fpga_and_the_rest():
    nl = NL.Netlist({"U1": {"value": "reg", "mpn": "REG"}, "L1": {"value": "1u", "mpn": ""}, "R1": {"value": "1k", "mpn": ""}, "R2": {"value": "1k", "mpn": ""},
                     "U2": {"value": "sup", "mpn": "TPS3808"}, "U30": {"value": "fpga", "mpn": ""}, "C1": {"value": "1u", "mpn": ""}, "U9": {"value": "x", "mpn": ""}},
                    {"VOUT": [("L1", "2"), ("R1", "1"), ("U2", "1"), ("U30", "A1"), ("C1", "1"), ("U9", "1")], "Net-(U1-SW)": [("U1", "1"), ("L1", "1")],
                     "Net-(U1-FB)": [("U1", "2"), ("R1", "2"), ("R2", "1")], "GND": [("R2", "2"), ("C1", "2")]})
    p = ISO.rail_pins(nl, "VOUT", "U1", "U30")
    assert p["regulator_side"] == ["L1.2"] and p["sense"] == ["R1.1"] and p["supervisors"] == ["U2.1"] and p["fpga"] == ["U30.A1"]
    assert p["decoupling"] == 1 and p["loads"] == ["U9.1"] and p["sense_net"] == "Net-(U1-FB)"


def test_the_options_are_the_three_of_plan_with_the_same_fields_and_no_recommendation(iso):
    opts = iso["options"]
    assert list(opts) == ["a", "b", "c"]
    for o in opts.values():
        assert o["plan_text"] in PLAN
    keys = [set(o) - {"rf_pa_regulators", "digital_regulators", "rf_side_rails", "digital_side_rails", "rf_rails_left_on_digital_side", "note"} for o in opts.values()]
    assert keys[0] == keys[1] == keys[2]
    assert not any("recommend" in str(o).lower() for o in opts.values())


def test_option_a_breaks_are_the_fpga_rails_each_with_its_regulator_and_option_c_has_none(iso):
    a = iso["options"]["a"]
    assert [b["rail"] for b in a["breaks"]] == iso["fpga_rails"] == ["1V0", "1V8", "3V3D"]
    assert [b["regulator"] for b in a["breaks"]] == ["U17", "U23", "U25"]
    assert iso["options"]["c"]["n_breaks"] == 0 and iso["options"]["b"]["n_breaks"] == 1
    assert sum(f["combinations"] for f in a["forbidden_by_rule"]) == 2 ** 3 - 2


def test_option_b_leaves_the_3v0_rail_on_the_digital_side(iso):
    b = iso["options"]["b"]
    assert b["rf_pa_regulators"] == ["U19", "U21"] and b["rf_rails_left_on_digital_side"] == ["3V0"]
    assert set(b["rf_side_rails"]) == {"10V", "5V", "5V6"}


@pytest.mark.handcheck("BRU-02")
def test_handcheck_bru02_breaks_regulators_and_state_counts_from_the_handovers_and_netlist():
    """Counted by hand: U30 pins per rail net of the netlist, the regulator tree of power.yaml, the built-by-12-V states of sequencing.yaml."""
    nl = NL.read()
    pw = yaml.safe_load((HO / "power.yaml").read_text())["quantities"]
    seq = yaml.safe_load((HO / "sequencing.yaml").read_text())["quantities"]["safe_powered_states"]["value"]
    rails = pw["rail_setpoints"]["value"]
    fpga_rails = sorted(r for r, v in rails.items() if any(ref == "U30" for ref, _ in nl.nets[v["net"]]))
    assert fpga_rails == ["1V0", "1V8", "3V3D"]
    assert sorted(rails[r]["source"] for r in fpga_rails) == ["U17", "U23", "U25"]
    regs = pw["rail_load_current"]["value"]["regulator_inputs"]
    from_12v = sorted(x["ref"] for x in regs if x["rail_in"] == "12V")
    assert from_12v == ["U17", "U18", "U19", "U21"]
    groups = seq["groups"]
    rf_pa = sorted(x["ref"] for x in regs if x["rail_in"] == "12V" and x["rail_out"] in groups["R"] + groups["P"])
    assert rf_pa == ["U19", "U21"]
    built = [k for k, s in seq["states"].items() if s["built_by_12v_alone"]]
    assert sorted(built) == ["D1ARP", "D2ARP", "D3ARP"]
    # states created: (a) one open-breaks state plus the three as-built ones; (b) two single-side states plus them; (c) the three as-built ones
    # rails on in the open state of (a): every rail, since every regulator runs with the FPGA pins cut off
    assert len(rails) == 11 and len(seq["states"]["D3ARP"]["rails_on"]) == 11
    # option (b): 12 V alone on the digital branch powers every rail except those made from U19 and U21 and from U19's output (5V6, 5V, 10V)
    assert sorted(set(rails) - {"5V6", "5V", "10V"}) == sorted(set(seq["states"]["D3ARP"]["rails_on"]) - {"5V6", "5V", "10V"})
    assert len(IN.safe_powered_states()["states"]) == 33
    assert 1 + len(built) == 4 and 2 + len(built) == 5 and len(built) == 3
    # the three option texts are in PLAN.md section 5
    for phrase in ("one break per regulator output feeding the FPGA", "one break between the RF/PA supply and the digital side", "no breaks, current-limited bench supply only"):
        assert re.search(re.escape(phrase), PLAN)


def test_states_created_per_option(iso):
    assert {k: len(v["states"]) for k, v in iso["options"].items()} == {"a": 4, "b": 5, "c": 3}
