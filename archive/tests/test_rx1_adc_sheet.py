"""rx1-03 step 3: sheet `adc` of kicad-1rx/ carries the AD9237 per the rx1-02 pin map.

Exports the netlist headless (kicad-cli, nothing is written under kicad-1rx/) and checks the U8
pin to net map, the straps, the decoupling, the 1.5 V bias divider on /ADC_VCMB (R990, R991), R992
in the PDWN line, the removed /ADC_VCMA parts (C63, C216, C219), the channel-B parts marked
not fitted, and the part-number fields of every part this step adds or changes
(parts/final_parts.csv, 1rx rows applied by rx1-03).
"""
import collections
import csv
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis" / "11_board_1rx"))
sys.path.insert(0, str(ROOT / "parts"))

pytestmark = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not on PATH")

SCH = ROOT / "kicad-1rx" / "fmcw3_1rx.kicad_sch"


@pytest.fixture(scope="module")
def net():
    import rx2_dnp as R
    comps, nets = R.netlist(SCH)
    by = collections.defaultdict(dict)
    for n, nodes in nets.items():
        for ref, pin in nodes:
            by[ref][pin] = n
    return comps, nets, by


def members(nets, name):
    return sorted(f"{r}.{p}" for r, p in nets[name])


def test_u8_is_the_ad9237_in_the_lfcsp(net):
    comps, _, by = net
    assert comps["U8"]["value"] == "AD9237"
    assert comps["U8"]["fp"] == "QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm"
    assert sorted(by["U8"], key=int) == [str(i) for i in range(1, 34)]


def test_u8_pin_map(net):
    _, nets, by = net
    u8 = by["U8"]
    # supplies and grounds (pin_map.csv)
    for p in ("1", "5", "15", "28", "31", "33"):      # MODE2, GC, DGND, AGND x2, paddle
        assert u8[p] == "GND", p
    assert u8["27"] == u8["32"] == "/fpga/adc/3V0"      # AVDD
    assert u8["16"] == "/3V3D"                          # DRVDD
    # data, over-range and control keep their FPGA nets
    for i, p in enumerate(("7", "8", "9", "10", "11", "12", "13", "14", "17", "18", "19", "20")):
        assert u8[p] == f"/fpga/D{i}", (p, u8[p])
    assert u8["21"] == "/fpga/OFA"
    assert u8["3"] == "/fpga/ADC_OE1"
    assert u8["2"] == "/ADC_CLK"
    # PDWN: through R992 from U30.B1 (rx1-pdwn B)
    assert "R992.1" in members(nets, u8["4"])
    assert by["R992"]["2"] == "/fpga/ADC_SHDN1"
    assert "U30.B1" in members(nets, "/fpga/ADC_SHDN1")
    # DNC left open
    assert members(nets, u8["6"]) == ["U8.6"]
    # analog input: R97/R99 chain kept on VIN+/VIN-
    # (plus the F4e clamp diode D8 anodes, step 4)
    assert members(nets, u8["29"]) == ["C163.2", "C164.1", "D8.1", "R97.1", "U8.29"]
    assert members(nets, u8["30"]) == ["C164.2", "C165.1", "D8.2", "R99.1", "U8.30"]


def test_straps_and_reference_decoupling(net):
    comps, nets, by = net
    u8 = by["U8"]
    # SENSE to GND through R93 (VREF 1.0 V, 2 V p-p), MODE on the 5.1k / 12k divider
    assert members(nets, u8["23"]) == ["R93.1", "U8.23"] and by["R93"]["2"] == "GND"
    assert members(nets, u8["22"]) == ["R91.2", "R92.1", "U8.22"]
    assert by["R91"]["1"] == "/fpga/adc/3V0" and by["R92"]["2"] == "GND"
    assert (comps["R91"]["value"], comps["R92"]["value"]) == ("5.1k", "12k")
    # REFT / REFB / VREF
    assert members(nets, u8["26"]) == ["C217.1", "C220.1", "C221.1", "U8.26"]
    assert members(nets, u8["25"]) == ["C218.1", "C220.2", "C221.2", "U8.25"]
    assert members(nets, u8["24"]) == ["C992.1", "C993.1", "U8.24"]
    for r in ("C217", "C218", "C992"):
        assert comps[r]["value"] == "100n" and comps[r]["fp"] == "SMD_0402", r
    for r in ("C220", "C993", "C994", "C995"):
        assert comps[r]["value"] == "10u" and comps[r]["fp"] == "SMD_0805", r
    assert comps["C221"]["value"] == "100n"
    for r in ("C217", "C218", "C992", "C993"):
        assert by[r]["2"] == "GND"
    # bulk caps on AVDD (3V0) and DRVDD (3V3D)
    assert by["C994"]["1"] == "/fpga/adc/3V0" and by["C994"]["2"] == "GND"
    assert by["C995"]["1"] == "/3V3D" and by["C995"]["2"] == "GND"


def test_vcmb_bias_divider(net):
    comps, nets, by = net
    assert (comps["R990"]["value"], comps["R991"]["value"]) == ("1k", "1k")
    assert by["R990"] == {"1": "/fpga/adc/3V0", "2": "/ADC_VCMB"}
    assert by["R991"] == {"1": "/ADC_VCMB", "2": "GND"}
    vcmb = members(nets, "/ADC_VCMB")
    for want in ("C30.1", "C31.1", "C41.1", "U45.3", "U45.5", "R990.2", "R991.1"):
        assert want in vcmb
    assert not [m for m in vcmb if m.startswith("U8.")]       # the AD9237 has no VCM pin


def test_vcma_parts_removed(net):
    comps, nets, by = net
    for r in ("C63", "C216", "C219"):
        assert r not in comps, r
    # no U8 pin on /ADC_VCMA, and since the U45 swap (step 4) no U45 pin 12 or 14 either: the net is gone
    assert "/ADC_VCMA" not in nets


def test_channel_b_nets_end_at_the_fpga(net):
    _, nets, by = net
    for n, pin in (("/fpga/OFB", "U30.M1"), ("/fpga/ADC_OE2", "U30.P1"), ("/fpga/ADC_SHDN2", "U30.N2")):
        assert members(nets, n) == [pin], n
    for r, pin in (("R20", "1"), ("R21", "1")):
        assert by[r][pin].startswith("unconnected-")


def test_channel_b_and_unused_parts_marked_not_fitted():
    text = (ROOT / "kicad-1rx" / "adc.kicad_sch").read_text()
    import apply_fields as A
    dnp = {}
    for refs, s, e in A.symbols(text):
        dnp[refs[0]] = "(dnp yes)" in text[s:e]
    for r in ("R98", "R100", "C166", "C167", "C168", "R20", "C19", "C20", "C22", "C23", "R21"):
        assert dnp[r], r
    for r in ("U8", "R91", "R92", "R93", "R990", "R991", "R992", "C217", "C218", "C220", "C221",
              "C992", "C993", "C994", "C995", "R97", "R99"):
        assert not dnp[r], r


def test_fields_of_added_and_changed_parts():
    import apply_fields as A
    rows = {}
    with open(ROOT / "parts" / "final_parts.csv", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["board"] == "1rx" and r["applied_by"] == "rx1-03":
                for ref in r["refs"].split(";"):
                    rows[ref] = r
    text = (ROOT / "kicad-1rx" / "adc.kicad_sch").read_text()
    got = {}
    for refs, s, e in A.symbols(text):
        b = text[s:e]
        got[refs[0]] = dict(re.findall(r'\(property "(MPN|Manufacturer|LCSC)" "([^"]*)"', b))
    for ref in ("U8", "R91", "R92", "R93", "R990", "R991", "R992", "C217", "C218", "C220",
                "C992", "C993", "C994", "C995"):
        want = rows[ref]
        assert got[ref].get("MPN") == re.sub(r"\s*\(.*\)$", "", want["chosen_mpn"]), ref
        assert got[ref].get("Manufacturer") == want["manufacturer"], ref
        assert got[ref].get("LCSC") == want["lcsc"], ref
