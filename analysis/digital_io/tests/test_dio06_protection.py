"""DIO-06 hand check: what sits between J1, CON1 and J2 and their ICs (P7), the LED currents and the two push buttons. Datasheet numbers are typed
in with their pages and the netlist is read directly; nothing comes from `analysis.digital_io.models`."""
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


@pytest.mark.handcheck("DIO-06")
def test_dio06_esd_paths_leds_and_buttons_by_hand():
    nl = NL.read()
    comp = lambda ref: nl.comps[ref]  # noqa: E731

    # 1. J1: every net the connector's signal pins reach holds only J1 and passive resistors: no TVS or clamp. The ESD figure of the IC behind it is
    #    +-2 kV HBM (FT2232H p.49 Sec. 5.3 ESD Tolerance: JEDEC JESD22-A114-B Class 2), no IEC 61000-4-2 level is claimed.
    j1 = nl.byref["J1"]
    for pin, expect in (("A6", {"R81"}), ("B6", {"R81"}), ("A7", {"R80"}), ("B7", {"R80"}), ("A4", {"R82"}), ("A9", {"R82"}), ("B4", {"R82"}),
                        ("B9", {"R82"}), ("A5", {"R3"}), ("B5", {"R8"})):
        members = {r for r, _ in nl.nets[j1[pin]]} - {"J1"}
        assert members == expect, (pin, members)
    for r in ("R80", "R81"):                                                 # D- / D+ series parts are 0 ohm
        assert comp(r)["value"] == "0"
    assert nl.byref["R81"]["1"] == nl.byref["U33"]["8"] and nl.byref["R80"]["1"] == nl.byref["U33"]["7"]
    assert nl.byref["R82"]["2"] == nl.byref["R83"]["1"] == nl.byref["U33"]["59"]      # VBUS sense divider, 5.25 V -> 3.57 V (see DIO-03)
    assert all(comp(r)["value"] == "5.1k" for r in ("R3", "R8")) and nl.byref["R3"]["2"] == nl.byref["R8"]["2"] == "GND"

    # 2. CON1 and J2: each signal net has two members only, the connector pin and the U30 ball (no clamp, no series part, no pull)
    for net in ("SD_CLK", "SD_CMD", "SD_DAT0", "SD_DAT1", "SD_DAT2", "SD_DAT3", "CARD_DETECT"):
        assert {r for r, _ in nl.nets[f"/fpga/{net}"]} == {"CON1", "U30"}
    for i in range(1, 13):
        assert {r for r, _ in nl.nets[f"/fpga/PIN{i}"]} == {"J2", "U30"}
    assert not [r for r in nl.comps if r.startswith(("TVS", "ESD", "TPD", "PRTR", "USBLC"))]     # no clamp part anywhere on the board
    assert sorted(r for r in nl.comps if r[0] == "D") == ["D1", "D2", "D3", "D5", "D6", "D7"] and all(comp(d)["mpn"] == "KT-0603R" for d in ("D1", "D2", "D3", "D5", "D6", "D7"))

    # 3. LED currents. KT-0603R: VF 1.8 / 2.08 (curve at 20 mA) / 2.4 V (p.3, p.5), IF max 25 mA (p.3). LVCMOS33 drive default 12 mA (UG470 p.17),
    #    VOL <= 0.4 V and VOH >= VCCO - 0.4 V (DS181 p.9). /3V3D = 3.3 V +-2 %. Resistors 1 % (0402WGF).
    v_min, v_typ, v_max = 3.3 * 0.98, 3.3, 3.3 * 1.02
    vf_min, vf_typ, vf_max, tol = 1.8, 2.08, 2.4, 0.01
    for r, ref_led in (("R109", "D6"), ("R111", "D2"), ("R301", "D5")):
        assert _ohm(comp(r)["value"]) == 1000.0 and comp(ref_led)["value"] == "LED"
    r = 1000.0
    i_typ = (v_typ - vf_typ) / r * 1e3
    i_min = (v_min - vf_max - 0.4) / (r * (1 + tol)) * 1e3
    i_max = (v_max - vf_min) / (r * (1 - tol)) * 1e3
    assert math.isclose(i_typ, 1.22, abs_tol=5e-3) and math.isclose(i_min, 0.43, abs_tol=5e-3) and math.isclose(i_max, 1.58, abs_tol=5e-3)
    assert i_max < 12.0 and i_max < 25.0
    #    D6 on USER_LED (U30.B12) sources through R109 into GND; D2 sinks DONE (H10) from /3V3D through R111; D5 hangs on /PA_EN with R301
    assert nl.byref["U30"]["B12"] == nl.byref["R109"]["1"] and nl.byref["D6"]["1"] == "GND"
    assert nl.byref["U30"]["H10"] == nl.byref["D2"]["1"] and nl.byref["R111"]["1"] == "/3V3D"
    assert nl.byref["U30"]["T2"] == nl.byref["D5"]["2"] == nl.byref["R300"]["2"] == "/PA_EN" and nl.byref["R301"]["1"] == "GND"
    #    PA_EN pin carries D5 + R301 branch plus R300 (1 kohm to GND): worst total
    i_r300 = v_max / (1000.0 * (1 - tol)) * 1e3
    assert math.isclose(i_r300, 3.40, abs_tol=5e-3) and math.isclose(i_max + i_r300, 4.98, abs_tol=0.01) and i_max + i_r300 < 12.0

    # 4. push buttons: SW1 (RESET, U30.B4) and SW2 (PROG_B, U30.L9) pull the net to GND against 4.7 kohm (R14, R112) to /3V3D.
    #    B3U-1000P: rating 1 to 50 mA at 3 to 12 VDC, minimum applicable load 10 uA at 1 VDC (p.1).
    assert nl.byref["U30"]["B4"] == nl.byref["SW1"]["1"] == nl.byref["R14"]["2"] and nl.byref["R14"]["1"] == "/3V3D"
    assert nl.byref["U30"]["L9"] == nl.byref["SW2"]["1"] == nl.byref["R112"]["2"] and nl.byref["R112"]["1"] == "/3V3D"
    assert _ohm(comp("R14")["value"]) == _ohm(comp("R112")["value"]) == 4700.0 and nl.byref["SW1"]["2"] == nl.byref["SW2"]["2"] == "GND"
    i_sw_min = v_min / (4700.0 * (1 + tol)) * 1e3
    i_sw_max = v_max / (4700.0 * (1 - tol)) * 1e3
    assert math.isclose(i_sw_min, 0.681, abs_tol=2e-3) and math.isclose(i_sw_max, 0.7234, abs_tol=2e-3)
    assert i_sw_min * 1e3 > 10.0 and i_sw_max < 50.0        # above the 10 uA minimum load, below 50 mA; below the 1 mA edge of the rated range (noted, not a limit)

    # 5. the survey agrees
    pr = json.loads((ROOT / "analysis/digital_io/sim/survey.json").read_text())["protection"]
    assert [pr["esd"][k]["pins_protected"] for k in ("j1", "con1", "j2")] == [0, 0, 0] and pr["esd"]["j1"]["pins_checked"] == 5
    assert math.isclose(pr["leds"]["D6"]["i_max_ma"], i_max, abs_tol=0.01) and math.isclose(pr["leds"]["D5"]["total_pin_max_ma"], i_max + i_r300, abs_tol=0.01)
    assert math.isclose(pr["buttons"]["SW1"]["i_min_ma"], i_sw_min, abs_tol=0.01)
