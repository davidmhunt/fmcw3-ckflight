"""DIO-01 hand check: the U30 pin table and the cross-rail margins, by hand, from the package file, the XDC, the netlist and
datasheet numbers. Nothing here comes from `analysis.digital_io.models`; the survey output is only compared against at the end."""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import netlist as NL  # noqa: E402

SURVEY = json.loads((ROOT / "analysis" / "digital_io" / "sim" / "survey.json").read_text())


def _package_pins() -> dict[str, tuple[str, str]]:
    """{ball: (pin name, bank)} from datasheets/files/amd/xc7a100tftg256pkg.txt (AMD package file)."""
    out = {}
    for line in (ROOT / "datasheets/files/amd/xc7a100tftg256pkg.txt").read_text().splitlines():
        t = line.split()
        if len(t) >= 4 and re.fullmatch(r"[A-T]\d+", t[0]):
            out[t[0]] = (t[1], t[3])
    return out


def _active_xdc() -> tuple[dict[str, str], int]:
    """{ball: port} of the uncommented PACKAGE_PIN lines of the firmware XDC, and the number of commented ones."""
    act, com = {}, 0
    for raw in (ROOT / "spec/firmware/digital_io/pinout.xdc").read_text().splitlines():
        m = re.match(r"\s*(#*)\s*set_property\s+-dict\s+\{\s*PACKAGE_PIN\s+(\w+)\s+IOSTANDARD\s+LVCMOS33\s*\}\s+\[get_ports\s+\{\s*(\S+)\s*\}\]", raw)
        if m and m[1]:
            com += 1
        elif m:
            act[m[2]] = m[3]
    return act, com


@pytest.mark.handcheck("DIO-01")
def test_dio01_pin_table_banks_vcco_and_cross_rail_margins_by_hand():
    nl = NL.read()
    u30 = nl.byref["U30"]
    pkg = _package_pins()

    # 1. every ball of the FTG256 package is a netlist pin of U30 and the other way round (256 balls)
    assert len(pkg) == 256 and set(pkg) == set(u30)

    # 2. pin classes by hand: supplies and grounds, unconnected, connected signals
    supply_names = {"GND", "VCCINT", "VCCAUX", "VCCBRAM", "VCCADC_0", "GNDADC_0", "NC"}
    power = [b for b, (n, _) in pkg.items() if n in supply_names or n.startswith("VCCO_")]
    unconn = [b for b, (n, _) in pkg.items() if b not in power and u30[b].startswith("unconnected-")]
    signal = [b for b in pkg if b not in power and b not in unconn]
    assert (len(power), len(unconn), len(signal)) == (67, 102, 87)

    # 3. the five I/O banks 0, 14, 15, 34, 35 are all supplied from /3V3D (VCCO balls on /3V3D): one VCCO of 3.3 V
    vcco_balls = {b: n for b, (n, _) in pkg.items() if n.startswith("VCCO_")}
    assert {n for n in vcco_balls.values()} == {"VCCO_0", "VCCO_14", "VCCO_15", "VCCO_34", "VCCO_35"}
    assert {u30[b] for b in vcco_balls} == {"/3V3D"}
    assert {bank for b, (n, bank) in pkg.items() if b in signal} == {"0", "14", "15", "34", "35"}

    # 4. the firmware XDC: 52 active + 12 commented rows, each active ball a connected signal ball of the netlist
    act, commented = _active_xdc()
    assert (len(act), commented) == (52, 12)
    assert all(b in signal for b in act)
    assert act["B1"] == "adc_shdn[0]" and act["N2"] == "adc_shdn[1]" and act["B2"] == "adc_oe[0]" and act["P1"] == "adc_oe[1]"
    assert act["K3"] == "adf_muxout"

    # 5. the far ends of the over-voltage pins, from the netlist: U8 (LTC2292) pins SHDNA 59, OEA 58, SHDNB 22, OEB 23
    for ball, u8_pin in (("B1", "59"), ("B2", "58"), ("N2", "22"), ("P1", "23")):
        assert (("U8", u8_pin) in nl.nets[u30[ball]])
    assert ("U1", "17") in nl.nets[u30["K3"]]                          # ADF4158 MUXOUT

    # 6. margins by hand. Rails (power.yaml ambient case, rail setpoints with their tolerances):
    #    3V3D 3.3 V +-2 %  -> 3.234 .. 3.366 V; ADC 3V0 3.0 V +-2 % -> 2.94 .. 3.06 V; 3V3A 3.185455 .. 3.486936 V
    vcco_min, vcco_typ, vcco_max = 3.3 * 0.98, 3.3, 3.3 * 1.02
    assert math.isclose(vcco_min, 3.234, abs_tol=1e-9) and math.isclose(vcco_max, 3.366, abs_tol=1e-9)
    adc_vdd_min, adc_vdd_typ = 3.0 * 0.98, 3.0
    # LTC2292 digital input abs max = VDD + 0.3 V (datasheet p.2)
    io1_worst = (adc_vdd_min + 0.3) - vcco_max
    io1_typ = (adc_vdd_typ + 0.3) - vcco_typ
    assert math.isclose(io1_worst, -0.126, abs_tol=1e-9) and math.isclose(io1_typ, 0.0, abs_tol=1e-9)
    # XC7A100T HR I/O recommended VIN max = VCCO + 0.20 V (DS181 Table 2 p.2); ADF4158 MUXOUT swings to 3V3A max
    v3a_min, v3a_max = 3.185455, 3.486936
    io2_mux = (vcco_min + 0.20) - v3a_max
    assert math.isclose(io2_mux * 1000, -52.9, abs_tol=0.06)
    # ADF4158 digital input abs max = VDD + 0.3 V (p.7), driven by U30 up to VCCO max
    io2_in = (v3a_min + 0.3) - vcco_max
    assert math.isclose(io2_in * 1000, 119.5, abs_tol=0.06)
    # a 5 V part with 5.5 V abs max (ADL5802 ENBL) and the 5.8 V FT2232H inputs stay positive
    assert 5.5 - vcco_max > 2.1 and 5.8 - vcco_max > 2.4

    # 7. the survey agrees with the hand numbers
    p = SURVEY["pins"]
    assert (p["counts"]["power_gnd"], p["counts"]["unconnected"], p["counts"]["connected_signal"]) == (67, 102, 87)
    by_pin = {r["pin"]: r for r in p["all_pins"]}
    assert math.isclose(by_pin["B1"]["margin_mv"], io1_worst * 1000, abs_tol=0.06)
    assert math.isclose(by_pin["K3"]["margin_mv"], io2_mux * 1000, abs_tol=0.06)
    assert math.isclose(by_pin["M2"]["margin_mv"], io2_in * 1000, abs_tol=0.06)
