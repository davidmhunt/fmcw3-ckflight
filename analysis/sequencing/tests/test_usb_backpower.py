"""SEQ-05: hand checks of USB plugged in with 12 V off. Expected values are arithmetic on the netlist's resistors and the FT2232H sheet's numbers; the survey rows are read from `sim/survey.json`, never from the model."""
from __future__ import annotations

import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from analysis._shared import netlist as NL

ROWS = json.loads((ROOT / "analysis/sequencing/sim/survey.json").read_text())["rows"]


def test_vbus_reaches_one_chip_pin_through_r82():
    n = NL.read()
    vb = n.byref["J1"]["A4"]
    assert {n.byref["J1"][p] for p in ("A4", "A9", "B4", "B9")} == {vb}
    assert sorted((r, p) for r, p in n.nets[vb] if r != "J1") == [("R82", "1")]          # nothing else is on VBUS: no regulator, no ESD part, no second chip
    bc = n.byref["R82"]["2"]
    assert sorted(n.nets[bc]) == [("R82", "2"), ("R83", "1"), ("U33", "59")]
    assert n.byref["R83"]["2"] == "GND" and n.r("R82") == 4700 and n.r("R83") == 10000
    assert {n.byref["U33"][p] for p in ("20", "31", "42", "50", "56")} == {"/3V3D"}              # VCCIO and VREGIN: 3V3D alone
    assert ROWS["seq05_vbus_paths"]["typ"] == 1.0


@pytest.mark.handcheck("SEQ-05")
def test_pin_voltage_is_the_divider_and_inside_5v8():
    typ = 5.0 * 10000 / 14700                                      # VBUS 5.0 V, R82 4.7k, R83 10k
    hi = 5.25 * (10000 * 1.01) / (4700 * 0.99 + 10000 * 1.01)      # VBUS 5.25 V (USB 2.0 section 7.2.1), R82 -1 %, R83 +1 % (UNI-ROYAL 0402WGF: F = 1 %)
    assert typ == pytest.approx(3.4014, abs=1e-4) and hi == pytest.approx(3.5942, abs=1e-4)
    r = ROWS["seq05_pin_voc"]
    assert r["typ"] == pytest.approx(typ, abs=1e-6) and r["worst"] == pytest.approx(hi, abs=1e-6)
    assert r["limit"] == 5.8 and r["margin"] == pytest.approx(5.8 - hi, abs=1e-6) and r["finding"] == "P28" and r["out_of_range"]


@pytest.mark.handcheck("SEQ-05")
def test_injection_current_is_the_divider_less_the_assumed_clamp():
    # worst corner: Thevenin 3.185 kohm behind 3.594 V; clamp 0.45 V at 10 mA (N = 1, 1 ohm). At 1 mA a junction that carries 10 mA at 0.45 V drops 0.45 - Vt ln 10.
    voc, rth, vt = 3.5942, 4653 * 10100 / (4653 + 10100), 0.02585
    i = 1.0e-3
    vd = 0.45 - vt * math.log(10.0 / (i * 1e3)) + i * 1.0
    i_est = (voc - vd) / rth
    assert i_est * 1e3 == pytest.approx(1.0, abs=0.06)
    assert ROWS["seq05_inject"]["worst"] == pytest.approx(i_est * 1e3, abs=0.01)
    assert ROWS["seq05_inject"]["worst"] <= (5.25 / 14.653e3) * 1e3 * 3         # a few times the divider's own current: no more than the source allows
    assert ROWS["seq05_inject"]["typ"] < ROWS["seq05_inject"]["worst"]


@pytest.mark.handcheck("SEQ-05")
def test_3v3d_level_through_the_clamp_exceeds_the_vcco_vccaux_limit_unless_loaded():
    voc, rth, vt = 3.5942, 4653 * 10100 / (4653 + 10100), 0.02585
    i = 3e-6                                                             # A-SINK: the LD39200's few uA (st-ld39200-datasheet p9 6.5)
    vd = 0.45 - vt * math.log(10e-3 / i) + i * 1.0
    v = voc - i * rth - vd
    assert v == pytest.approx(3.344, abs=0.01)
    assert ROWS["seq05_3v3d_level"]["worst"] == pytest.approx(v, abs=0.01)
    assert ROWS["seq05_3v3d_level"]["limit"] == 2.625 and ROWS["seq05_3v3d_level"]["status"] == "Gap" and ROWS["seq05_3v3d_level"]["finding"] == "P28"
    # the load that keeps 3V3D at the limit: (voc - 2.625 - vd(i)) / rth = i, about 0.19 mA; the sheet's own 5 mA reset current (p47) would exceed it
    i_be = 0.19e-3
    vd2 = 0.45 - vt * math.log(10e-3 / i_be) + i_be * 1.0
    assert (voc - 2.625 - vd2) / rth == pytest.approx(i_be, rel=0.05)
    assert i_be < 5e-3


@pytest.mark.handcheck("SEQ-05")
def test_data_pair_level_against_3v63():
    r = ROWS["seq05_dm_dp"]
    assert r["worst"] == 3.6 and r["limit"] == 3.63 and r["margin"] == pytest.approx(0.03, abs=1e-9)
    assert 100 * r["margin"] / 3.63 < 10 and r["finding"] == "SQ6"            # under the 10 % rule: carries a finding


def test_model_paths_are_the_netlists_and_the_clamp_solver_is_consistent():
    from analysis.sequencing.models import usb_backpower as UB
    p = UB.paths()
    assert p["chips"] == ["U33"] and p["regulators"] == [] and p["esd_parts"] == [] and p["series"] == ["R82", "R83"]
    assert p["u33_supply"]["VCORE"]["from"] == [] and p["u33_supply"]["VPHY"]["from"] == ["FB12"] and p["u33_supply"]["VPLL"]["from"] == ["FB14"]
    d = UB.divider(5.0, 0)
    i = UB.solve_i(d["voc"], d["rth"], 0.55, 5.0, 0.0)
    assert i * d["rth"] + UB.v_diode(i, 0.55, 5.0) == pytest.approx(d["voc"], abs=1e-9)
    assert UB.solve_i(d["voc"], d["rth"], 0.55, 5.0, d["voc"] + 0.1) == 0.0           # a node above the source: nothing flows
