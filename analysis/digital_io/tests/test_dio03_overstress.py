"""DIO-03 hand check: overstress in steady state and during configuration (PUDC_B tied low through R70). Datasheet numbers are
typed in with their pages and the netlist is read directly; nothing comes from `analysis.digital_io.models`."""
from __future__ import annotations

import json
import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import netlist as NL  # noqa: E402


def _ohm(v: str) -> float:
    return float(v[:-1]) * 1e3 if v.endswith("k") else float(v)


@pytest.mark.handcheck("DIO-03")
def test_dio03_steady_state_and_configuration_overstress_by_hand():
    nl = NL.read()
    # 1. PUDC_B (U30.L15): R70 0 ohm to GND fitted, R69 to /3V3D not fitted -> PUDC_B low -> internal pull-ups ON during
    #    configuration (UG470 p.22: "When PUDC_B is Low, internal pull-up resistors are enabled"; tie resistor <= 1 kohm)
    assert nl.comps["R69"]["value"] == "DNP" and nl.comps["R70"]["value"] == "0"
    assert nl.net("R70", "2") == "GND" and nl.net("R70", "1") == nl.byref["U30"]["L15"]
    assert _ohm(nl.comps["R70"]["value"]) <= 1000.0

    # 2. pull-up current at VCCO = 3.3 V, VIN = 0 V: 90..330 uA (DS181 p.3). /PA_EN has R300 = 1 kohm to GND (and D5 + R301 behind it).
    assert nl.net("R300", "1") == "GND" and ("R300", "2") in nl.nets["/PA_EN"] and ("U14", "5") in nl.nets["/PA_EN"]
    r300 = _ohm(nl.comps["R300"]["value"])
    v_pa_en = 330e-6 * r300                         # 0.33 V worst case
    assert math.isclose(v_pa_en, 0.33, abs_tol=1e-9)
    assert v_pa_en < 0.45                            # QPA9501 PA_EN VIL max 0.45 V (p.2): PA stays off, +120 mV
    assert math.isclose((0.45 - v_pa_en) * 1000, 120.0, abs_tol=1e-6)
    assert v_pa_en < 1.8                             # also below the LED D5 forward voltage (KT-0603R VF min 1.8 V), no LED current

    # 3. /MIX_ENBL (U30.J4 -> U29.7) and /ADF_CE (U30.R3 -> U1.13) have no resistor on the net, so the pull-up takes them to VCCO
    for net, far in (("/MIX_ENBL", ("U29", "7")), ("/ADF_CE", ("U1", "13"))):
        assert far in nl.nets[net]
        assert {r for r, _ in nl.nets[net]} == {"U30", far[0]}
    vcco_min = 3.3 * 0.98
    # ADL5802 ENBL (p.6): "Pull low or leave disconnected to enable; pull high to disable": pulled high = bias disabled, no early enable.
    # ENBL abs max 5.5 V (p.5): 5.5 - 3.366 = 2.134 V margin
    assert math.isclose((5.5 - 3.3 * 1.02) * 1000, 2134.0, abs_tol=1e-6)
    # ADF4158 CE (p.8 pin table): high enables. Pulled to >= 3.234 V >> VINH 1.4 V (p.4): U1 is powered up early with
    # unprogrammed registers (IDD 23..32 mA, p.4). That is the P30 early enable.
    assert vcco_min > 1.4

    # 4. U8 inputs: the same pull-ups hold ADC_OE1/2 and ADC_SHDN1/2 at VCCO = up to 3.366 V against VDD + 0.3 V = 3.24 V (p.2) -> -126 mV
    for pin, net in (("B2", "/fpga/ADC_OE1"), ("B1", "/fpga/ADC_SHDN1")):
        assert ("U30", pin) in nl.nets[net]
    assert math.isclose((3.0 * 0.98 + 0.3 - 3.3 * 1.02) * 1000, -126.0, abs_tol=1e-6)
    # as built the firmware drives these four pins to the static value "00" after configuration (control.vhd:121-122, 193-194),
    # so in steady state they sit at 0 V
    ctl = (ROOT / "spec/firmware/digital_io/control.vhd").read_text().splitlines()
    assert 's_adc_oe' in ctl[120] and '"00"' in ctl[120] and 's_adc_shdn' in ctl[121] and '"00"' in ctl[121]
    assert "adc_oe   <= s_adc_oe" in ctl[192] and "adc_shdn <= s_adc_shdn" in ctl[193]

    # 5. U33 VBUS sense on BCBUS7: 5.25 V * 10k / (4.7k + 10k) = 3.57 V against the 5.8 V absolute maximum (FT2232H p.47)
    r82, r83 = _ohm(nl.comps["R82"]["value"]), _ohm(nl.comps["R83"]["value"])
    v_sense = 5.25 * r83 / (r82 + r83)
    assert math.isclose(v_sense, 3.571, abs_tol=1e-3) and 5.8 - v_sense > 2.2

    # 6. the survey agrees
    ov = json.loads((ROOT / "analysis/digital_io/sim/survey.json").read_text())["overstress"]
    assert math.isclose(ov["pa_en_config"]["v_cfg_max_v"], v_pa_en, abs_tol=1e-4)
    assert math.isclose(ov["u8_din_overstress"]["margin_worst_mv"], -126.0, abs_tol=0.06)
    assert math.isclose(ov["u33_vbus_sense"]["v_max_v"], v_sense, abs_tol=1e-3)
