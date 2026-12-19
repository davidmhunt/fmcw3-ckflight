"""Step 7 (IFA-06): the converter's supply, references, VCM outputs and straps against its sheet.
The hand check does not import the model; it reads the survey and the netlist hand-over file of the board by the same arithmetic."""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SURVEY = ROOT / "analysis/if_adc/sim/survey.json"


def _row(rid):
    return json.loads(SURVEY.read_text())["rows"][rid]


@pytest.mark.handcheck("IFA-06")
def test_hand_arithmetic_of_the_converter_pins():
    # MODE: 4.7 k to VDD over 10 k to ground: 10 / 14.7 of VDD, the sheet's 2/3 VDD (2's complement, stabiliser on)
    ratio = 10.0 / (4.7 + 10.0)
    assert _row("ifa06_mode")["typ"] == pytest.approx(ratio, abs=1e-6)
    assert abs(ratio - 2 / 3) < 0.02
    hi = 10.1 / (4.7 * 0.99 + 10.1)                      # 1 % resistors, the high side
    assert _row("ifa06_mode")["worst"] == pytest.approx(hi, abs=1e-6)
    # the strap: SENSE at VDD is +-1 V (p12)
    assert _row("ifa06_sense")["typ"] == 1.0 and _row("ifa06_sense")["out_of_range"] == "" and _row("ifa06_sense")["finding"] == ""   # a strap check has no limit: it passes when no finding is raised
    # OVDD 3.366 V against 3.6 V (p5): 234 mV; VDD 2.94 to 3.06 V inside 2.7 to 3.4 V
    assert _row("ifa06_ovdd")["margin"] == pytest.approx(3.6 - 3.366, abs=1e-6)
    assert _row("ifa06_vdd")["status"] == "Meets"
    # digital inputs: VDD + 0.3 V at 2.94 V is 3.24 V; the FPGA bank at 3.366 V is 126 mV over, and the clock level is the same
    assert _row("ifa06_oe_shdn")["limit"] == pytest.approx(2.94 + 0.3, abs=1e-6)
    assert _row("ifa06_oe_shdn")["margin"] == pytest.approx(3.24 - 3.366, abs=1e-6)
    assert _row("ifa06_clk_level")["margin"] == pytest.approx(3.24 - 3.366, abs=1e-6)
    # VCM: two + inputs at 10 uA each against 1 mA; the allowed difference between the two VCM pins is the window, 1.525 - 1.475
    assert _row("ifa06_vcm_load")["worst"] == pytest.approx(2 * 10.0, abs=1e-6) and _row("ifa06_vcm_load")["margin"] == pytest.approx(1000 - 20.0, abs=1e-6)
    assert _row("ifa06_vcm_cross")["worst"] == pytest.approx(1.525 - 1.475, abs=1e-6)
    # the cross-connection (U45 pins 12 and 14 on VCMA drive channel B, pins 3 and 5 on VCMB drive channel A) read from the board file
    nets = json.loads((ROOT / "analysis/if_adc/sim/survey.json").read_text())
    assert "I11" == nets["rows"]["ifa06_vcm_cross"]["finding"]
    for rid in ("ifa06_refs", "ifa06_clk_mux", "ifa06_nc_gnd"):
        assert _row(rid)["out_of_range"] == "" and _row(rid)["finding"] == ""


def test_model_reads_the_netlist():
    from analysis._shared import netlist as NL
    from analysis.if_adc.models import adc_pins as AP
    a = AP.analyse(NL.read())
    assert a["mode"]["ratio"] == pytest.approx(AP.mode_ratio(4700.0, 10000.0))
    assert AP.mode_ratio(1.0, 1.0) == 0.5
    cross = AP.vcm_cross(a)
    assert cross["n_crossed"] == 4
    assert {v["feeds_channel"] for v in cross["crossed"].values()} == {"A", "B"}
    assert AP.vcm_load_ua(a) == pytest.approx(20.0)
    assert all(r["pairs_shorted"] for r in a["ref"].values())
    assert a["sense"]["A"]["to_vdd"] and a["sense"]["B"]["to_vdd"]
