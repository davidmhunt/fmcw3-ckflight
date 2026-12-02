"""rx1-03 step 4: the other sheets of kicad-1rx/ (not the adc sheet, see test_rx1_adc_sheet.py).

Exports the netlist headless (kicad-cli; nothing is written under kicad-1rx/) and checks:
  - receive chain 2 not fitted (every dnp row of parts/rx1_changes.csv; the rx2 sheet file, the
    mixer and opamp_amp parts), and the rx1 instance fitted;
  - L5-L7, Y2, R19 (now C308), U21 with its divider, U12, U26/U27, U45 as the stock-only parts;
  - the power sheet: U24 and U23 enables from /fpga/adc/3V0 through R993 / R996, the supervisors
    U50 (1V0) and U51 (1V8), MR and CT on no net;
  - F3a (R15 68 ohm, R997 680 ohm) and F4e (D8, D9) on the AD9237 pins;
  - the part-number fields of every part this step changes or adds (parts/final_parts.csv, 1rx
    rows applied by rx1-03; the par-12 rows par03_changes.csv for the refs of both boards).
"""
import collections
import csv
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis" / "11_board_1rx"))
sys.path.insert(0, str(ROOT / "parts"))

pytestmark = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not on PATH")

KI = ROOT / "kicad-1rx"
SCH = KI / "fmcw3_1rx.kicad_sch"
G3V0 = "/fpga/adc/3V0"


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


def sheet_symbols(name):
    import apply_fields as A
    text = (KI / f"{name}.kicad_sch").read_text()
    out = {}
    for refs, s, e in A.symbols(text):
        b = text[s:e]
        out[tuple(refs)] = b
    return text, out


def dnp_of(block):
    return "(dnp yes)" in block


# ------------------------------------------------------------------------------------ not fitted

def test_receive_chain_2_parts_are_dnp():
    rows = [r for r in csv.DictReader((ROOT / "parts" / "rx1_changes.csv").open(newline="")) if r["kind"] == "dnp"]
    want = {r["refs"] for r in rows}
    assert len(want) == 47
    found = set()
    for sheet in ("adc", "mixer", "opamp_amp", "rx2", "power", "clock", "tx", "fpga"):
        _, syms = sheet_symbols(sheet)
        for refs, b in syms.items():
            if sheet == "rx2" and not refs[0].startswith("#"):
                assert dnp_of(b), refs                     # the whole second chain
            hit = want & set(refs)
            if hit:
                assert dnp_of(b), (sheet, refs)
                found |= hit
    assert found == want, sorted(want - found)


def test_rx1_instance_is_fitted_and_the_sheets_are_split():
    _, syms = sheet_symbols("rx")
    assert syms and not [r for r, b in syms.items() if dnp_of(b)]
    _, syms2 = sheet_symbols("rx2")
    assert len(syms2) == len([1 for s in syms]) + len([1 for r in syms2 if r[0].startswith("#FLG")])
    root = SCH.read_text()
    assert re.search(r'"Sheetname" "rx1".*?"Sheetfile" "rx.kicad_sch"', root, re.S)
    assert re.search(r'"Sheetname" "rx2".*?"Sheetfile" "rx2.kicad_sch"', root, re.S)
    # each file carries the references of its own instance only
    for name, refs in (("rx", ("P1", "U11", "U9")), ("rx2", ("P2", "U16", "U13"))):
        text, syms = sheet_symbols(name)
        got = {r for k in syms for r in k}
        assert set(refs) <= got, name
    assert "P2" not in {r for k in sheet_symbols("rx")[1] for r in k}


def test_power_flags_on_the_vcc_nets_of_the_unfitted_u13_u16(net):
    _, nets, by = net
    _, syms = sheet_symbols("rx2")
    flags = [k for k in syms if k[0].startswith("#FLG")]
    assert len(flags) == 2


# ------------------------------------------------------------------------------------ substitutions

def test_inductors(net):
    comps, _, _ = net
    for r in ("L5", "L6", "L7"):
        assert comps[r]["value"] == "33u (APS0650M330A)" and comps[r]["fp"] == "APS0650", r


def test_y2_and_r19(net):
    comps, nets, by = net
    assert comps["Y2"]["value"] == "TG2520SMN 40MHz"
    assert comps["Y2"]["fp"] == "Oscillator_SMD_ECS_2520MV-xxx-xx-4Pin_2.5x2.0mm"
    assert "R19" not in comps and comps["C308"]["value"] == "10n" and comps["C308"]["fp"] == "SMD_0402"
    text, syms = sheet_symbols("clock")
    b = [b for k, b in syms.items() if k[0] == "C308"][0]
    assert 'e0a676eb-b22c-450b-ab23-42b74b6a5b7d' in b            # R19's symbol uuid is kept
    assert by["C308"] == {"1": by["Y2"]["3"], "2": by["U6"]["3"]}
    assert by["C308"]["1"] == "Net-(Y2-OUT)" and by["C308"]["2"] == "Net-(U6-FIN)"


def test_u21_tps7a4901_with_divider(net):
    comps, nets, by = net
    u = by["U21"]
    assert comps["U21"]["value"] == "TPS7A4901DGNR"
    assert comps["U21"]["fp"] == "HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_ThermalVias"
    assert u["1"] == "/10V" and u["5"] == u["8"] == "/power/12V" and u["4"] == u["9"] == u["3"] == "GND"
    assert u["2"] == by["R306"]["1"] == by["R307"]["2"] == by["C309"]["1"]
    assert by["R306"]["2"] == by["C309"]["2"] == "/10V" and by["R307"]["1"] == "GND"
    assert u["6"] == by["C95"]["1"] and by["C95"]["2"] == "GND"
    assert members(nets, u["7"]) == ["U21.7"]
    assert (comps["R306"]["value"], comps["R307"]["value"], comps["C309"]["value"]) == ("150k", "20k", "10n")
    # par-17: VOUT = 1.185 V x (1 + 150k / 20k) within 1 % of 10 V
    assert abs(1.185 * (1 + 150000 / 20000) / 10 - 1) < 0.01


def test_u12_yat3a(net):
    comps, nets, by = net
    assert comps["U12"]["value"] == "YAT-3A+" and comps["U12"]["fp"] == "MC1630"
    u = by["U12"]
    assert u["2"] == by["R11"]["1"] and u["5"] == by["C300"]["1"]
    for p in ("1", "3", "4", "6", "7"):
        assert u[p] == "GND", p


def test_baluns_hhm1907b1(net):
    comps, nets, by = net
    # pins of the datasheet (p.2): 1 unbalanced, 2 and 3 balanced, 4 GND
    for r in ("U26", "U27"):
        assert comps[r]["value"] == "HHM1907B1" and comps[r]["fp"] == "HHM1907B1", r
        assert sorted(by[r]) == ["1", "2", "3", "4"]
        assert by[r]["4"] == "GND"
        assert by[r]["2"] != by[r]["3"]                     # the balanced pair on two nets
    # the old OUTN (pin 4 of the 5400BL15B050E) is pin 2 now, the old OUTP stays pin 3
    assert by["U26"]["2"] == by["C109"]["2"] and by["U27"]["2"] == by["C111"]["2"]
    assert by["U26"]["3"] == by["C110"]["2"] and by["U27"]["3"] == by["C112"]["2"]


def test_hhm1907b1_footprint_pads_match_the_datasheet_land_pattern():
    text = (KI / "fmcw3.pretty" / "HHM1907B1.kicad_mod").read_text()
    pads = {m.group(1): tuple(float(v) for v in m.groups()[1:])
            for m in re.finditer(r'\(pad "(\d)" smd rect \(at ([-\d.]+) ([-\d.]+)\) \(size ([-\d.]+) ([-\d.]+)\)', text)}
    assert sorted(pads) == ["1", "2", "3", "4"]
    for n, (x, y, w, h) in pads.items():
        assert (w, h) == (0.3, 0.35)
    xs = sorted({abs(p[0]) for p in pads.values()})
    ys = sorted({abs(p[1]) for p in pads.values()})
    assert xs == [0.25] and ys == [0.275]
    # 0.80 x 0.90 mm over the pads, 0.20 mm gaps (tdk-hhm1907b1-datasheet p.2)
    assert round(2 * 0.25 + 0.3, 3) == 0.8 and round(2 * 0.275 + 0.35, 3) == 0.9
    assert round(2 * 0.25 - 0.3, 3) == 0.2 and round(2 * 0.275 - 0.35, 3) == 0.2
    # pin 1 bottom left, 2 bottom right, 3 top right, 4 top left (top view, y down)
    assert pads["1"][:2] == (-0.25, 0.275) and pads["2"][:2] == (0.25, 0.275)
    assert pads["3"][:2] == (0.25, -0.275) and pads["4"][:2] == (-0.25, -0.275)


def test_u45_is_the_lt6231_dual(net):
    comps, nets, by = net
    assert comps["U45"]["value"] == "LT6231CS8#TRPBF" and comps["U45"]["fp"] == "SOIC-8_3.9x4.9mm_P1.27mm"
    u = by["U45"]
    assert sorted(u, key=int) == [str(i) for i in range(1, 9)]
    assert u["4"] == "GND" and u["8"] == "/3V3A"
    assert u["3"] == u["5"] == "/ADC_VCMB"                  # + inputs on the 1.5 V bias
    assert "/ADC_VCMA" not in nets
    for r in ("R39", "R40", "C39", "C40"):
        assert dnp_of([b for k, b in sheet_symbols("opamp_amp")[1].items() if r in k][0]), r


# ------------------------------------------------------------------------------------ power order

def test_enables_from_the_adc_3v0(net):
    comps, nets, by = net
    for r, u in (("R993", "U24"), ("R996", "U23")):
        assert comps[r]["value"] == "10k" and comps[r]["fp"] == "SMD_0402"
        assert by[r]["2"] == G3V0                          # the 3V0 end
        assert by[r]["1"] == by[u]["6"]                    # the EN node
        assert by[u]["6"] != "/3V8"
        assert by[u]["7"] == by[u]["8"] == "/3V8"          # IN stays on 3V8
    assert "R993.2" in members(nets, G3V0) and "R996.2" in members(nets, G3V0)
    assert "U39.5" in members(nets, G3V0)                   # the net name is the adc sheet's own


def test_supervisors(net):
    comps, nets, by = net
    for r, mpn, sense in (("U50", "TPS3808G09DBVR", "/1V0"), ("U51", "TPS3808G18DBVR", "/1V8")):
        assert comps[r]["value"] == mpn and comps[r]["fp"] == "SOT-23-6"
        u = by[r]
        assert u["5"] == sense and u["6"] == "/3V8" and u["2"] == "GND"
        for p in ("3", "4"):
            assert members(nets, u[p]) == [f"{r}.{p}"], (r, p)      # MR and CT: no net
    assert by["U50"]["1"] == by["U23"]["6"] == by["R996"]["1"]      # RESET on the U23 EN node
    assert by["U51"]["1"] == by["U25"]["5"] == by["U23"]["5"]       # RESET on the U25 EN node
    assert by["R104"]["1"] == "/3V8" and by["R104"]["2"] == by["U51"]["1"]


# ------------------------------------------------------------------------------------ F3a, F4e

def test_clock_divider_f3a(net):
    comps, nets, by = net
    assert comps["R15"]["value"] == "68" and comps["R997"]["value"] == "680"
    clk = by["U8"]["2"]
    assert by["R15"]["1"] == clk and by["R997"]["1"] == clk and by["R997"]["2"] == "GND"


def test_schottky_clamps_f4e(net):
    comps, nets, by = net
    for r in ("D8", "D9"):
        assert comps[r]["value"] == "BAT54C,215" and comps[r]["fp"] == "SOT-23"
        assert by[r]["3"] == G3V0                           # the common cathode
    assert by["D8"]["1"] == by["U8"]["29"] and by["D8"]["2"] == by["U8"]["30"]     # VIN+, VIN-
    # D9 anodes as the rx1-102 row gives them: "pin 1 anode on CLK ..., pin 2 anode on PDWN"
    with open(ROOT / "parts" / "rx1_changes.csv", newline="") as fh:
        row = next(r for r in csv.DictReader(fh) if r["id"] == "rx1-102")
    want = dict(re.findall(r"pin ([12]) anode on (CLK|PDWN)", row["to"]))
    assert want == {"1": "CLK", "2": "PDWN"}, want
    u8pin = {"CLK": "2", "PDWN": "4"}                      # U8 pins of the CLK and PDWN nets
    for p, name in want.items():
        assert by["D9"][p] == by["U8"][u8pin[name]], (p, name)
    assert by["R992"]["1"] == by["U8"]["4"]                                         # after R992


# ------------------------------------------------------------------------------------ fields

def _fields(block):
    return dict(re.findall(r'\(property "(MPN|Manufacturer|LCSC)" "([^"]*)"', block))


def test_fields_of_changed_and_added_parts():
    rows = {}
    with open(ROOT / "parts" / "final_parts.csv", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["board"] == "1rx" and r["applied_by"] == "rx1-03" and r["fitted"] == "yes":
                for ref in r["refs"].split(";"):
                    rows[ref] = r
    got = {}
    for sheet in ("power", "clock", "tx", "mixer", "opamp_amp", "adc"):
        for refs, b in sheet_symbols(sheet)[1].items():
            got[refs[0]] = _fields(b)
    for ref in ("L5", "L6", "L7", "R15", "R997", "R993", "R996", "U50", "U51", "D8", "D9", "U12", "U21", "U26",
                "U27", "U45", "Y2"):
        want = rows[ref]
        assert got[ref].get("MPN") == re.sub(r"\s*\(.*\)$", "", want["chosen_mpn"]), ref
        assert got[ref].get("LCSC") == want["lcsc"], ref
        assert got[ref].get("Manufacturer") == want["manufacturer"], ref
    # the par-12 rows for the 2-RX are the same parts (parts/par03_changes.csv): R306, R307, C308, C309;
    # par-17 (parts/par17_changes.csv) re-chose the U21 divider as 150k / 20k
    expect = {"R306": ("0402WGF1503TCE", "C25755"), "R307": ("0402WGF2002TCE", "C25765"),
              "C308": ("CL05B103KB5NNNC", "C15195"), "C309": ("CL05B103KB5NNNC", "C15195")}
    for ref, (mpn, lcsc) in expect.items():
        assert got[ref]["MPN"] == mpn and got[ref]["LCSC"] == lcsc, ref
