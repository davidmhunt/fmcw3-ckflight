"""par-16 step 7: the netlist change of kicad/ (2-RX) is exactly the rows of parts/adc2rx_changes.csv.

Before = the schematics at ef3ebfa (par-16 step 5, the last commit before step 6 touched kicad/; kicad/
there is the par-12 and par-17 state), after = the working tree; both exported headless with kicad-cli
(nothing is written under kicad/). Asserts
  - the parts added, removed and changed are exactly the refs of the rows, by kind (new, remove,
    swap and value), and no other part differs;
  - every pin whose net changed belongs to a part of a row, or only gained or lost neighbours that do;
  - every new, swapped and value-changed part has the MPN and LCSC fields of its row (and a
    manufacturer), and a footprint as the row says (value rows keep the footprint); U8 and U39 keep
    their symbol UUIDs so Update PCB replaces the footprint in place;
  - U8's 64 pin numbers and names equal Table 6 of adi-ad9238-datasheet p.9 (also read from the PDF
    with pdftotext when it is installed), and each pin is on the net the row names (parsed from the
    csv row, so the row and the schematic cannot drift apart);
  - the straps, clocks, series arrays and resistors, VCM dividers, F3a divider, F4e diodes, the U30
    balls of the new /fpga/DA0-DA11 bus and of the control nets, and U39's pins.
"""
import csv
import io
import re
import shutil
import subprocess
import tarfile
import tempfile
from collections import defaultdict
from pathlib import Path

import pytest

from helpers.netlist_parse import _parse

ROOT = Path(__file__).resolve().parent.parent
CHANGES = ROOT / "parts" / "adc2rx_changes.csv"
BEFORE_COMMIT = "ef3ebfa"          # par-16 step 5: last commit before step 6 wrote kicad/
AFTER_COMMIT = "4e30259"           # par-16 step 6: the AD9238 schematic (the fallback), read from git
SCH = ("kicad", "fmcw3.kicad_sch")
DATASHEET = ROOT / "datasheets" / "files" / "adi" / "ad9238.pdf"

pytestmark = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not on PATH")

# adi-ad9238-datasheet p.9 Table 6 (also Fig. 3 on p.8): pin number -> mnemonic
TABLE6 = {}
for _pins, _name in (((1, 4, 13, 16), "AGND"), ((2,), "VIN+_A"), ((3,), "VIN-_A"),
                     ((5, 12, 17, 64), "AVDD"), ((6,), "REFT_A"), ((7,), "REFB_A"), ((8,), "VREF"),
                     ((9,), "SENSE"), ((10,), "REFB_B"), ((11,), "REFT_B"), ((14,), "VIN-_B"),
                     ((15,), "VIN+_B"), ((18,), "CLK_B"), ((19,), "DCS"), ((20,), "DFS"),
                     ((21,), "PDWN_B"), ((22,), "OEB_B"), ((23, 24, 42, 43), "DNC"),
                     ((28, 40, 53), "DRGND"), ((29, 41, 52), "DRVDD"), ((39,), "OTR_B"),
                     ((58,), "OTR_A"), ((59,), "OEB_A"), ((60,), "PDWN_A"), ((61,), "MUX_SELECT"),
                     ((62,), "SHARED_REF"), ((63,), "CLK_A")):
    for _p in _pins:
        TABLE6[_p] = _name
for _i, _p in enumerate((25, 26, 27, 30, 31, 32, 33, 34, 35, 36, 37, 38)):
    TABLE6[_p] = f"D{_i}_B"
for _i, _p in enumerate((44, 45, 46, 47, 48, 49, 50, 51, 54, 55, 56, 57)):
    TABLE6[_p] = f"D{_i}_A"


# ------------------------------------------------------------------------------------ the netlists

def export(sch):
    """parts {ref: {value, footprint, props, tstamp}}, nets {name: frozenset((ref, pin))},
    funcs {(ref, pin): pinfunction}, net_of {(ref, pin): net name}."""
    tmp = Path(tempfile.mkdtemp())
    try:
        out = tmp / "n.net"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
                        "-o", str(out), str(sch)], check=True, capture_output=True)
        tree = _parse(out.read_text())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    sub = lambda n, k: [x for x in n if isinstance(x, list) and x and x[0] == k]
    parts = {}
    for c in sub(sub(tree, "components")[0], "comp"):
        d = {x[0]: x[1:] for x in c if isinstance(x, list)}
        props = {}
        for p in sub(c, "property"):
            kv = {x[0]: x[1:] for x in p if isinstance(x, list)}
            props[kv["name"][0]] = kv["value"][0] if "value" in kv else "yes"
        parts[d["ref"][0]] = dict(value=d.get("value", [""])[0],
                                  footprint=d.get("footprint", [""])[0],
                                  props=props, tstamp=d.get("tstamps", [""])[0])
    nets, funcs, net_of = {}, {}, {}
    for n in sub(sub(tree, "nets")[0], "net"):
        name = [x for x in n if isinstance(x, list) and x[0] == "name"][0][1]
        nodes = []
        for x in n:
            if isinstance(x, list) and x[0] == "node":
                kv = {y[0]: y[1] for y in x if isinstance(y, list) and len(y) > 1}
                node = (kv["ref"], kv["pin"])
                nodes.append(node)
                funcs[node] = kv.get("pinfunction", "")
                net_of[node] = name
        nets[name] = frozenset(nodes)
    return {"parts": parts, "nets": nets, "funcs": funcs, "net_of": net_of}


@pytest.fixture(scope="module")
def nl():
    tmp = Path(tempfile.mkdtemp())
    try:
        raw = subprocess.run(["git", "-C", str(ROOT), "archive", BEFORE_COMMIT, "kicad"],
                             check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
            tf.extractall(tmp, filter="data")
        # par-20 reverted kicad/ to the LTC2292; the AD9238 schematic is the fallback record, so
        # "after" is the committed tree at AFTER_COMMIT (par-16 step 6), not the working tree
        after_tmp = tmp / "after"
        raw = subprocess.run(["git", "-C", str(ROOT), "archive", AFTER_COMMIT, "kicad"],
                             check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
            tf.extractall(after_tmp, filter="data")
        return export(tmp / SCH[0] / SCH[1]), export(after_tmp / SCH[0] / SCH[1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope="module")
def csv_rows():
    with CHANGES.open(newline="") as fh:
        return list(csv.DictReader(fh))


def row(rows, rid):
    return next(r for r in rows if r["id"] == rid)


def of_kind(rows, *kinds):
    return {r["refs"] for r in rows if r["kind"] in kinds}


def fields_of(to):
    out = {}
    for k, pat in (("MPN", r"MPN (.+?), Manufacturer"), ("Manufacturer", r"Manufacturer (.+?)(?:,| LCSC)"),
                   ("LCSC", r"LCSC (C\d+)")):
        m = re.search(pat, to)
        assert m, (k, to[:120])
        out[k] = m.group(1)
    return out


# ------------------------------------------------------------------------------------ differences

def mates(side):
    out = {}
    for nodes in side["nets"].values():
        for node in nodes:
            out[node] = nodes - {node}
    return out


def test_part_difference_is_the_csv_rows(nl, csv_rows):
    before, after = nl
    new, removed = of_kind(csv_rows, "new"), of_kind(csv_rows, "remove")
    changed = of_kind(csv_rows, "swap", "value")
    allrefs = {r["refs"] for r in csv_rows}
    assert new == {"R315", "R311", "R312", "R313", "R314", "RN1", "RN2", "RN3", "RN4", "RN5", "RN6",
                   "R309", "R310", "D8", "D9", "D10", "D11", "D12", "C310", "C311", "C312", "C313"}
    assert removed == {"R21", "R91", "R92", "R93", "R20"}
    assert changed == {"U8", "U39", "R15", "C217", "C218", "C19", "C20", "C220", "C22", "C222"}

    b, a = set(before["parts"]), set(after["parts"])
    assert a - b == new, "parts added"
    assert b - a == removed, "parts removed"
    # The netlist tstamp of a multi-unit symbol (U30, 7 units) is that of the unit KiCad lists first
    # for the part, which moves when pins gain wires; its seven unit UUIDs are unchanged in
    # fpga.kicad_sch. So the tstamp is compared only where it identifies the one-unit symbol (below).
    strip = lambda p: {k: v for k, v in p.items() if k != "tstamp"}
    diff = {r for r in b & a if strip(before["parts"][r]) != strip(after["parts"][r])}
    assert diff == changed, f"parts changed: {sorted(diff ^ changed)}"
    assert (a ^ b) | diff <= allrefs


def test_net_difference_belongs_to_rows(nl, csv_rows):
    before, after = nl
    refs = {r["refs"] for r in csv_rows}
    mb, ma = mates(before), mates(after)
    stray = []
    for node in set(mb) | set(ma):
        moved = set(mb.get(node, frozenset())) ^ set(ma.get(node, frozenset()))
        if moved and node[0] not in refs:
            bad = sorted(f"{o[0]}.{o[1]}" for o in moved if o[0] not in refs)
            if bad:
                stray.append(f"{node[0]}.{node[1]} with {bad}")
    assert not stray, f"pins on another net with no row part on either end: {sorted(stray)}"


def test_every_part_unchanged_outside_the_rows_keeps_its_pin_nets(nl, csv_rows):
    """The neighbours of a pin of a part outside the rows may change only by row parts."""
    before, after = nl
    refs = {r["refs"] for r in csv_rows}
    mb, ma = mates(before), mates(after)
    for node in sorted(n for n in set(mb) & set(ma) if n[0] not in refs):
        assert {m for m in mb[node] if m[0] not in refs} == {m for m in ma[node] if m[0] not in refs}, node


# ------------------------------------------------------------------------------------ fields, footprints, UUIDs

def test_new_parts_have_mpn_and_lcsc_as_the_rows(nl, csv_rows):
    _, after = nl
    n = 0
    for r in csv_rows:
        if r["kind"] not in ("new", "swap", "value"):
            continue
        want = fields_of(r["to"])
        props = after["parts"][r["refs"]]["props"]
        assert props.get("MPN") == want["MPN"], (r["refs"], props.get("MPN"))
        assert props.get("LCSC") == want["LCSC"], r["refs"]
        assert props.get("Manufacturer", "").strip(), r["refs"]
        assert re.fullmatch(r"C\d+", props["LCSC"]) and props["MPN"].strip()
        n += 1
    assert n == 22 + 10


def test_footprints_and_uuids(nl, csv_rows):
    before, after = nl
    P, Q = before["parts"], after["parts"]
    assert Q["U8"]["footprint"] == "Package_QFP:LQFP-64_7x7mm_P0.4mm"
    assert Q["U8"]["value"] == "AD9238" and Q["U8"]["props"]["MPN"] == "AD9238BSTZ-65"
    assert P["U8"]["tstamp"] and Q["U8"]["tstamp"] == P["U8"]["tstamp"], "U8 keeps its symbol UUID"
    assert Q["U39"]["tstamp"] == P["U39"]["tstamp"], "U39 keeps its symbol UUID"
    assert Q["U39"]["footprint"] == P["U39"]["footprint"] and "SOT-23-5" in Q["U39"]["footprint"]
    assert Q["U39"]["value"].startswith("RT9013-30")
    for ref in ("R15", "C217", "C218", "C19", "C20", "C220", "C22", "C222"):
        assert Q[ref]["footprint"] == P[ref]["footprint"], f"{ref} footprint unchanged"
    for ref in ("RN1", "RN2", "RN3", "RN4", "RN5", "RN6"):
        assert Q[ref]["footprint"] == "Resistor_SMD:R_Array_Convex_4x0402"
        assert Q[ref]["value"].startswith("22")
    for ref in ("D8", "D9", "D10", "D11", "D12"):
        assert "SOT-23" in Q[ref]["footprint"] and Q[ref]["value"].startswith("BAT54C")
    assert Q["R15"]["value"].startswith("68")
    assert Q["C217"]["value"].startswith("100n") and Q["C220"]["value"].startswith("10u")
    assert Q["C222"]["value"].startswith("10u")


# ------------------------------------------------------------------------------------ U8 against Table 6

def test_u8_pins_match_table6(nl):
    _, after = nl
    pins = {int(p): f for (ref, p), f in after["funcs"].items() if ref == "U8"}
    assert sorted(pins) == list(range(1, 65)), "64 pins, numbered 1 to 64"
    # the netlist's pinfunction is the symbol pin name with "_<pin number>" appended
    names = {}
    for p, f in pins.items():
        assert f.endswith(f"_{p}"), (p, f)
        names[p] = f[: -len(f"_{p}")]
    assert names == TABLE6
    assert len(TABLE6) == 64
    # and the symbol itself (fmcw3:AD9238 in kicad/libs/fmcw3.lib): X name number ...
    lib = (ROOT / "kicad" / "libs" / "fmcw3.lib").read_text()
    body = re.search(r"\nDEF AD9238 .*?\nENDDEF", lib, re.S).group(0)
    xs = {int(m.group(2)): m.group(1) for m in re.finditer(r"\nX (\S+) (\d+) ", body)}
    assert xs == TABLE6


@pytest.mark.skipif(shutil.which("pdftotext") is None or not DATASHEET.exists(), reason="pdftotext or datasheet missing")
def test_table6_literal_agrees_with_the_datasheet_pdf():
    text = subprocess.run(["pdftotext", "-f", "9", "-l", "9", "-layout", str(DATASHEET), "-"],
                          check=True, capture_output=True, text=True).stdout
    got = {}
    for line in text.splitlines():
        m = re.match(r"^([\d, ]+(?: to [\d, ]+)*)\s{2,}(\S+)", line)
        if not m:
            continue
        spec, name = m.groups()
        nums = []
        for part in spec.split(","):
            part = part.strip()
            if not part:
                continue
            if " to " in part:
                lo, hi = part.split(" to ")
                nums += list(range(int(lo), int(hi) + 1))
            else:
                nums.append(int(part))
        if name.startswith("D0_"):                      # D0_B (LSB) to D11_B (MSB)
            side = name[-1]
            for i, p in enumerate(nums):
                got[p] = f"D{i}_{side}"
        else:
            for p in nums:
                got[p] = name.replace("−", "-").replace("–", "-")
    assert got == TABLE6


def parse_pin_table(to):
    body = to.split("Pins (number name net): ", 1)[1].split(". The ADC-side", 1)[0]
    out = {}
    for seg in body.split("; "):
        m = re.fullmatch(r"(\d+) (\S+) on (.+)", seg.strip())
        assert m, seg
        out[int(m.group(1))] = (m.group(2), m.group(3))
    return out


def test_u8_pins_on_the_nets_of_the_row(nl, csv_rows):
    _, after = nl
    table = parse_pin_table(row(csv_rows, "par16-001")["to"])
    assert sorted(table) == list(range(1, 65))
    for pin, (name, target) in table.items():
        assert name == TABLE6[pin], pin
        node = ("U8", str(pin))
        net = after["net_of"][node]
        members = after["nets"][net]
        m = re.fullmatch(r"(R\w+|RN\d) pad (\d)", target)
        if target == "no-connect flag":
            assert members == {node}, (pin, net, sorted(members))
        elif m:
            assert members == {node, (m.group(1), m.group(2))}, (pin, net, sorted(members))
        else:
            m = re.fullmatch(r"Net-\((R\d+)-Pad(\d)\)", target)
            if m:       # KiCad's automatic name; the net may carry a sheet label of its own
                assert (m.group(1), m.group(2)) in members, (pin, net, target)
            else:
                assert net == target, (pin, net, target)


def test_straps_and_clock_pins(nl):
    _, after = nl
    n = lambda p: after["net_of"][("U8", str(p))]
    assert [n(p) for p in (19, 20, 61)] == ["/fpga/adc/3V0"] * 3        # DCS, DFS, MUX_SELECT
    assert [n(p) for p in (9, 62)] == ["GND"] * 2                       # SENSE, SHARED_REF
    assert n(63) == n(18) == "/ADC_CLK"
    for p in (23, 24, 42, 43):
        assert len(after["nets"][n(p)]) == 1, f"DNC pin {p} is on no net"
    assert {n(p) for p in (5, 12, 17, 64)} == {"/fpga/adc/3V0"}
    assert {n(p) for p in (29, 41, 52)} == {"/3V3D"}
    assert {n(p) for p in (1, 4, 13, 16, 28, 40, 53)} == {"GND"}


# ------------------------------------------------------------------------------------ the other rows

def test_series_arrays_and_resistors(nl, csv_rows):
    _, after = nl
    for rid in [f"par16-0{n}" for n in range(16, 22)]:
        r = row(csv_rows, rid)
        ref = r["refs"]
        for m in re.finditer(r"pad (\d) on U8 pin (\d+) \((\w+)\), pad (\d) on (/fpga/\w+)", r["to"]):
            apad, u8pin, _, fpad, fnet = m.groups()
            assert int(apad) + int(fpad) == 9
            assert after["net_of"][(ref, fpad)] == fnet, (ref, fpad)
            assert after["nets"][fnet] >= {(ref, fpad)}
            assert any(x[0] == "U30" for x in after["nets"][fnet]), fnet
            assert after["nets"][after["net_of"][(ref, apad)]] == {(ref, apad), ("U8", u8pin)}
    for rid, ref, u8pin, fnet in (("par16-022", "R309", "58", "/fpga/OFA"), ("par16-023", "R310", "39", "/fpga/OFB")):
        assert after["net_of"][(ref, "2")] == fnet
        assert after["nets"][after["net_of"][(ref, "1")]] == {(ref, "1"), ("U8", u8pin)}
        assert any(x[0] == "U30" for x in after["nets"][fnet])


def test_u30_balls(nl, csv_rows):
    before, after = nl
    n = 0
    for r in csv_rows:
        m = re.search(r"U30 ball (\w+) on the new net (/fpga/DA\d+)", r["to"])
        if m:
            ball, net = m.groups()
            assert ("U30", ball) in after["nets"][net], (net, ball)
            assert not any(("U30", ball) in v for k, v in before["nets"].items() if len(v) > 1), \
                f"{ball} was unconnected before"
            n += 1
    assert n == 12
    assert {f"/fpga/DA{i}" for i in range(12)} <= set(after["nets"])
    # port B and the control nets keep their U30 balls
    for net in [f"/fpga/D{i}" for i in range(12)] + ["/fpga/OFA", "/fpga/OFB", "/fpga/ADC_OE1", "/fpga/ADC_OE2",
                                                       "/fpga/ADC_SHDN1", "/fpga/ADC_SHDN2"]:
        balls = lambda s: {x for x in s["nets"][net] if x[0] == "U30"}
        assert balls(before) == balls(after) and len(balls(after)) == 1, net
    assert {("U30", "B2"), ("U8", "59")} <= after["nets"]["/fpga/ADC_OE1"]
    assert {("U30", "P1"), ("U8", "22")} <= after["nets"]["/fpga/ADC_OE2"]
    assert {("U30", "B1"), ("U8", "60")} <= after["nets"]["/fpga/ADC_SHDN1"]
    assert {("U30", "N2"), ("U8", "21")} <= after["nets"]["/fpga/ADC_SHDN2"]


def test_port_b_nets_unchanged_at_the_fpga(nl):
    before, after = nl
    for i in range(12):
        net = f"/fpga/D{i}"
        # the net was U8 pin to U30; now the ADC pin goes through a series array pad
        assert {x for x in before["nets"][net] if x[0] == "U30"} == {x for x in after["nets"][net] if x[0] == "U30"}
        assert any(x[0] == "RN4" or x[0] in ("RN5", "RN6") for x in after["nets"][net])


def test_clock_divider_vcm_and_clamps(nl):
    _, after = nl
    N = after["nets"]
    assert {("R15", "1")} <= N["/ADC_CLK"] and ("R315", "1") in N["/ADC_CLK"]
    assert N[after["net_of"][("R315", "2")]] >= {("R315", "2")} and after["net_of"][("R315", "2")] == "GND"
    assert {("R311", "2"), ("R312", "1")} <= N["/ADC_VCMA"] or {("R311", "1"), ("R312", "2")} <= N["/ADC_VCMA"] \
        or all(any(x[0] == r for x in N["/ADC_VCMA"]) for r in ("R311", "R312"))
    assert all(any(x[0] == r for x in N["/ADC_VCMB"]) for r in ("R313", "R314"))
    assert after["net_of"][("R311", "1")] == "/fpga/adc/3V0" or after["net_of"][("R311", "2")] == "/fpga/adc/3V0"
    assert after["net_of"][("R313", "1")] == "/fpga/adc/3V0" or after["net_of"][("R313", "2")] == "/fpga/adc/3V0"
    assert "GND" in (after["net_of"][("R312", "1")], after["net_of"][("R312", "2")])
    assert "GND" in (after["net_of"][("R314", "1")], after["net_of"][("R314", "2")])
    for ref in ("R311", "R312", "R313", "R314"):
        assert after["parts"][ref]["value"].startswith("1k")
    # F4e: anodes (pins 1 and 2) on the driven pins, common cathode (pin 3) on 3V0
    anodes = {"D8": ("2", "3"), "D9": ("15", "14"), "D10": ("63", "59"), "D11": ("22", "60"), "D12": ("21", None)}
    for d, (a1, a2) in anodes.items():
        assert after["net_of"][(d, "3")] == "/fpga/adc/3V0", d
        assert ("U8", a1) in N[after["net_of"][(d, "1")]], (d, 1)
        if a2:
            assert ("U8", a2) in N[after["net_of"][(d, "2")]], (d, 2)
        else:
            assert N[after["net_of"][(d, "2")]] == {(d, "2")}, "D12 pin 2 is no-connect"


def test_u39_pins(nl):
    before, after = nl
    n = lambda p: after["net_of"][("U39", p)]
    assert n("1") == n("3") == "/3V8" or n("1") == n("3")
    assert n("1") == before["net_of"][("U39", "1")] and n("3") == before["net_of"][("U39", "3")]
    assert n("2") == "GND" and n("5") == "/fpga/adc/3V0"
    assert after["nets"][n("4")] == {("U39", "4")}, "pin 4 NC"
    assert after["funcs"][("U39", "2")].startswith("GND") and after["funcs"][("U39", "4")].startswith("NC")


def test_removed_parts_are_gone(nl):
    before, after = nl
    for ref in ("R21", "R91", "R92", "R93", "R20"):
        assert ref in before["parts"] and ref not in after["parts"]
