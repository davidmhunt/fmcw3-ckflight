"""BRU-01: the net selection rule, the probe-pad choice and the two rules of PLAN.md (Rule 9 test point, section 5 pads)."""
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
from analysis.bringup.models import access as AC

HO = ROOT / "analysis" / "_shared" / "handover"
PCB_TEXT = (ROOT / "kicad" / "fmcw3.kicad_pcb").read_text()


@pytest.fixture(scope="module")
def analysed():
    return SV.analyses()


def _tiny():
    """A board of three parts: R1 (0402 passive) and TP1 (test point) on net A, C1 (passive) on net B, and ground pads."""
    nl = NL.Netlist({"R1": {"value": "10k"}, "TP1": {"value": "TP"}, "C1": {"value": "1u"}, "C2": {"value": "1u"}},
                    {"A": [("R1", "1"), ("TP1", "1")], "B": [("C1", "1")], "GND": [("R1", "2"), ("C1", "2"), ("C2", "2"), ("TP1", "2")]})

    def pad(ref, n, x, y, net, typ="smd", fp="SMD_0402", w=0.5, h=0.5, layers=("F.Cu",)):
        return {"ref": ref, "pad": n, "type": typ, "shape": "rect", "net": net, "x": x, "y": y, "w": w, "h": h, "layers": list(layers), "footprint": fp, "fp_layer": "F.Cu"}
    pads = [pad("R1", "1", 0, 0, "A"), pad("R1", "2", 1.0, 0, "GND"), pad("TP1", "1", 20, 0, "A", "thru_hole", "TestPoint_Pad", 1.5, 1.5, ("*.Cu",)),
            pad("TP1", "2", 22, 0, "GND", "thru_hole", "TestPoint_Pad", 1.5, 1.5, ("*.Cu",)), pad("C1", "1", 0, 10, "B"), pad("C1", "2", 9, 10, "GND"),
            pad("C2", "2", 50, 50, "GND")]
    fps = {r: {"footprint": "x"} for r in ("R1", "TP1", "C1", "C2")}
    return nl, pads, fps


def test_dedicated_test_point_outranks_a_passive_pad_and_distance_is_to_the_nearest_ground():
    nl, pads, fps = _tiny()
    out = AC.access(nl, pads, fps, {"A": {"cls": "rail", "rule": "t"}, "B": {"cls": "enable", "rule": "t"}}, {}, set(), 5.0)
    assert out["A"]["best"]["ref"] == "TP1" and out["A"]["best"]["rank"] == 0 and out["A"]["dedicated_tp"]
    assert out["A"]["best"]["ground_mm"] == 2.0
    assert out["B"]["best"]["rank"] == 2 and out["B"]["best"]["ground_mm"] == 9.0 and not out["B"]["within_reach"]


def test_a_rail_without_a_test_point_is_flagged_out_of_range_and_a_forbidden_net_is_carried():
    nl, pads, fps = _tiny()
    pads = [p for p in pads if p["ref"] != "TP1"]
    out = AC.access(nl, pads, fps, {"A": {"cls": "rail", "rule": "t"}}, {"A": "RF net"}, set(), 5.0)
    assert out["A"]["tp_required"] and not out["A"]["dedicated_tp"] and out["A"]["forbidden"] == "RF net"
    assert out["A"]["best"]["ref"] == "R1"


def test_pads_under_a_ball_grid_and_exposed_pads_are_not_probe_points():
    assert not AC._pad_ok({"footprint": "fmcw3:FTG256", "pad": "A1", "type": "smd", "layers": ["F.Cu"]})
    assert not AC._pad_ok({"footprint": "QFN", "pad": "PAD", "type": "smd", "layers": ["F.Cu"]})
    assert not AC._pad_ok({"footprint": "fmcw3:RF_via", "pad": "1", "type": "thru_hole", "layers": ["*.Cu"]})
    assert AC._pad_ok({"footprint": "SMD_0402", "pad": "1", "type": "smd", "layers": ["B.Cu"]})


def test_every_rail_and_polarity_signal_and_jtag_net_is_selected_by_the_rule(analysed):
    nl = IN.netlist()
    sel = analysed["selected"]
    rails = {v["net"] for v in yaml.safe_load((HO / "power.yaml").read_text())["quantities"]["rail_setpoints"]["value"].values()}
    assert rails <= set(sel) and all(sel[n]["cls"] == "rail" for n in rails)
    dio = yaml.safe_load((HO / "digital_io.yaml").read_text())["quantities"]
    for row in dio["enable_reset_pg_polarity"]["value"]:
        pin = row["u30_pin"]
        if pin != "none":
            assert nl.byref["U30"][pin] in sel, row["signal"]
    for p in dio["configuration_and_jtag"]["value"]["jtag"]["paths"]:
        assert nl.byref["U30"][p["u30_pin"]] in sel
        assert set(nl.byref[p["jumper"]].values()) <= set(sel)


def test_every_net_named_for_an_enable_power_good_reset_or_clock_is_a_row_or_excluded(analysed):
    nl = IN.netlist()
    covered = set(analysed["selected"]) | {x["net"] for x in analysed["excluded"]}
    pat = re.compile(r"(-EN\)$|-PG\)$|V_ENABLE|ENBL$|/PA_EN$|_CE$|ADC_OE\d$|ADC_SHDN\d$|RESET|CLK)")
    missing = [n for n in nl.nets if pat.search(n) and n not in covered and not n.startswith(("Net-(U30", "unconnected-(U30"))]
    assert missing == []


def test_exclusions_are_nets_of_the_netlist_that_the_rules_select(analysed):
    nl = IN.netlist()
    assert set(AC.SELECTED_BUT_EXCLUDED) <= set(nl.nets)
    reasons = {x["net"]: x["reason"] for x in analysed["excluded"]}
    assert set(AC.SELECTED_BUT_EXCLUDED) <= set(reasons) and all(len(r) > 40 for r in reasons.values())
    # unconnected power-good pins: the netlist has no net for them but their own single-pin nets
    assert all(n.startswith("unconnected-") and nl.nets[n] and len(nl.nets[n]) == 1 for n in reasons if n not in AC.SELECTED_BUT_EXCLUDED)


def test_forbidden_nets_hold_the_rf_nets_the_tune_line_and_the_loop_filter(analysed):
    fb = analysed["forbidden"]
    assert set(IN.rf_net_names()) <= set(fb)
    assert "Net-(U10-VTUNE)" in fb and "Net-(U1-CP)" in fb
    assert not (set(fb) & {n for n, a in analysed["access"].items() if a["cls"] == "rail"})


def test_no_selected_net_is_rule_breaking_today_and_a_forbidden_one_is_flagged_by_the_rows(analysed):
    assert sum(1 for a in analysed["access"].values() if a["forbidden"]) == 0
    from analysis.bringup import views
    nl, pads, fps = _tiny()
    acc = AC.access(nl, pads, fps, {"B": {"cls": "enable", "rule": "t"}}, {"B": "RF net"}, set(), 20.0)
    r = views.Rows()
    out = views.bru01(r, acc, {"no_geometry": ["C308"], "pins_without_pad": {}, "extra_footprints": []}, {"B": "RF net"}, 20.0)
    row = r.rows["bru01_b_rule"]          # the rule is a row of its own, so the status computed from its limit is the survey status
    assert out["rule_breaking_nets"] == 1 and row["needs_depth"] and "section 5" in row["out_of_range"] and row["finding"] == "BU2"


def test_board_gaps_match_the_board_file_text(analysed):
    refs_pcb = set(re.findall(r'\(property "Reference" "([^"]+)"', PCB_TEXT))
    nl = IN.netlist()
    assert analysed["gaps"]["no_geometry"] == sorted(set(nl.comps) - refs_pcb)
    assert analysed["gaps"]["extra_footprints"] == sorted(refs_pcb - set(nl.comps))


@pytest.mark.handcheck("BRU-01")
def test_handcheck_bru01_rail_count_missing_test_points_and_one_ground_distance():
    """Counted from the power hand-over and the raw board text, not through the models."""
    rails = yaml.safe_load((HO / "power.yaml").read_text())["quantities"]["rail_setpoints"]["value"]
    assert len(rails) == 11
    # no test-point footprint on the board: no Reference TP*, no footprint named TestPoint
    refs = re.findall(r'\(property "Reference" "([^"]+)"', PCB_TEXT)
    assert not [r for r in refs if re.fullmatch(r"TP\d*", r)] and "TestPoint" not in PCB_TEXT
    # C187 (0402 on 1V0): its two pads, read from the footprint block, are 0.9 mm apart and pad 2 is GND
    i = PCB_TEXT.index('(property "Reference" "C187"')
    start = PCB_TEXT.rindex("\t(footprint ", 0, i)
    block = PCB_TEXT[start:PCB_TEXT.index("\n\t(footprint ", i)]
    pads = re.findall(r'\(pad "(\d)" smd \w+\s+\(at ([-\d.]+) ([-\d.]+)[^)]*\)[\s\S]*?\(net "([^"]+)"\)', block)
    xs = {n: (float(x), float(y), net) for n, x, y, net in pads}
    d = ((xs["1"][0] - xs["2"][0]) ** 2 + (xs["1"][1] - xs["2"][1]) ** 2) ** 0.5
    assert xs["1"][2] == "/1V0" and xs["2"][2] == "GND" and abs(d - 0.9) < 0.01
    # 7 parts of the netlist have no footprint: refs of the schematic text minus refs of the board text
    sch = "".join(p.read_text() for p in (ROOT / "kicad").glob("*.kicad_sch"))
    sch_refs = set(re.findall(r'\(property "Reference" "([A-Z]+\d+)"', sch))
    assert {"C308", "C309", "R306", "R307", "R308", "U50", "U51"} <= (sch_refs - set(refs))


# ----------------------------------------------------------------------------------------------------------------------- review round 1
def _raw_pin_types() -> dict[str, list[tuple[str, str, str, str]]]:
    """net -> [(ref, pin, pin function, pin type)] from the kicad-cli export text, read here with its own pattern (not through inputs.py)."""
    IN.netlist()                                              # makes sure the export is cached
    text = (NL._cache_dir() / f"{NL.schematic_hash()[:24]}.net").read_text()
    out: dict[str, list[tuple[str, str, str, str]]] = {}
    net = None
    for nm, ref, pin, fn, ty in re.findall(r'\(name "([^"]+)"\)|\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)(?:\s*\(pinfunction "([^"]*)"\))?(?:\s*\(pintype "([^"]*)"\))?', text):
        if nm:
            net = nm
        elif ref and net:
            out.setdefault(net, []).append((ref, pin, fn, ty))
    return out


def test_every_net_on_a_power_pin_of_the_netlist_is_a_supply_row_or_excluded_with_a_reason(analysed):
    """The expected set comes from the pin types of the raw export: a net with a power_in pin (any name) must be selected, or excluded."""
    raw = _raw_pin_types()
    covered = set(analysed["selected"]) | {x["net"] for x in analysed["excluded"]}
    power = {n for n, pins in raw.items() if n != "GND" and any(t == "power_in" for *_, t in pins) and not n.startswith("unconnected")}
    assert power and power <= covered, sorted(power - covered)
    assert "/fpga/usb/1V8" in power and analysed["selected"]["/fpga/usb/1V8"]["cls"] == "supply"      # the FT2232H core supply (U33 pins 12, 37, 49, 64)
    core = sorted(p for r, p, fn, t in raw["/fpga/usb/1V8"] if r == "U33")
    assert core == ["12", "37", "49", "64"]
    # nets on a power_out pin (regulator outputs, switching nodes) are rows or excluded as well
    outs = {n for n, pins in raw.items() if n != "GND" and any(t == "power_out" for *_, t in pins) and not n.startswith("unconnected")}
    assert outs <= covered, sorted(outs - covered)


def test_a_named_supply_that_the_rules_would_miss_is_caught_by_its_pin_type():
    nl = NL.Netlist({"U1": {"value": "x"}, "C1": {"value": "1u"}}, {"/odd/NAME": [("U1", "3"), ("C1", "1")], "GND": [("U1", "2"), ("C1", "2")]})
    sel, _ = AC.select_nets(nl, pins={("U1", "3"): ("VCORE_3", "power_in")}, rail_nets={}, polarity=[], jtag={"paths": []}, flash_ref="U40", clock_part_refs=(), adf_ref="U1", fpga_ref="U30")
    assert sel["/odd/NAME"]["cls"] == "supply" and "power_in" in sel["/odd/NAME"]["rule"]
    sel, _ = AC.select_nets(nl, pins={("U1", "3"): ("IO3", "input")}, rail_nets={}, polarity=[], jtag={"paths": []}, flash_ref="U40", clock_part_refs=(), adf_ref="U1", fpga_ref="U30")
    assert "/odd/NAME" not in sel                                                                         # without the pin type the name alone selects nothing


def test_excluded_eeprom_bus_fifo_strobe_and_unconnected_power_enable_have_reasons(analysed):
    reasons = {x["net"]: x["reason"] for x in analysed["excluded"]}
    for n in ("/fpga/usb/EECLK", "/fpga/usb/EECS", "/fpga/usb/EEDATA", "/fpga/OE#", "unconnected-(U33-PWREN#-Pad60)", "Net-(U17-SW)", "Net-(U18-SW)", "Net-(U19-SW)"):
        assert n in reasons and len(reasons[n]) > 40, n
    assert not set(reasons) & set(analysed["selected"])
    for n in ("/ADF_CE", "/fpga/ADC_OE1", "/fpga/ADC_OE2"):
        assert n in analysed["selected"]                                                                    # converter and PLL enables are rows; OE# is a FIFO bus strobe


def _board_pads(ref: str):
    """(x, y, net, pad number) of every pad of a footprint, read from the raw board text with the footprint's rotation applied here."""
    i = PCB_TEXT.index(f'(property "Reference" "{ref}"')
    start = PCB_TEXT.rindex("\n\t(footprint ", 0, i)
    end = PCB_TEXT.find("\n\t(footprint ", i)
    block = PCB_TEXT[start:end if end > 0 else len(PCB_TEXT)]
    fx, fy, *rest = [float(v) for v in re.search(r"\(at ([-\d. ]+)\)", block).group(1).split()]
    ang = rest[0] if rest else 0.0
    import math
    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    out = []
    for m in re.finditer(r'\(pad "([^"]+)" \w+ \w+\s+\(at ([-\d. ]+)\)[\s\S]*?\(net "([^"]*)"\)', block):
        px, py = [float(v) for v in m.group(2).split()[:2]]
        out.append((fx + px * c + py * s, fy - px * s + py * c, m.group(3), m.group(1)))
    return out


@pytest.mark.handcheck("BRU-01")
def test_handcheck_the_12v_ground_pad_comes_from_the_board_file_not_the_netlist(analysed):
    """12V is probed at C89 pad 1; its ground pad is C89 pad 2 (1.5 mm), because the board file puts U21 pad 3 on 12V, not on GND."""
    c89 = _board_pads("C89")
    p1 = next(p for p in c89 if p[3] == "1")
    assert p1[2] == "/power/12V"
    gnd_c89 = [p for p in c89 if p[2] == "GND"]
    assert [p[3] for p in gnd_c89] == ["2"] and abs(math_hypot(p1, gnd_c89[0]) - 1.5) < 1e-6
    u21 = {p[3]: p[2] for p in _board_pads("U21")}
    assert u21["3"] == "/power/12V" and u21["4"] == "Net-(U21-BYPASS)" and u21["2"] == "GND"            # the netlist has pins 3 and 4 on GND
    a = analysed["access"]["/power/12V"]["best"]
    assert (a["ref"], a["pad"], a["ground"], a["ground_mm"]) == ("C89", "1", "C89.2", 1.5)
    assert analysed["access"]["/power/12V"]["board_differs"] and "U21.3" in analysed["access"]["/power/12V"]["board_only"]
    # no probe pad and no ground pad of the survey is a pad the board file puts on another net
    pads = IN.board_pads()
    net_of = {(p["ref"], p["pad"], round(p["x"], 4), round(p["y"], 4)): p["net"] for p in pads}
    for net, acc in analysed["access"].items():
        b = acc["best"]
        if b:
            assert net_of[(b["ref"], b["pad"], round(b["x"], 4), round(b["y"], 4))] == net, net
            if b.get("ground"):
                assert net_of[(b["ground"].rsplit(".", 1)[0], b["ground"].rsplit(".", 1)[1], round(b["ground_x"], 4), round(b["ground_y"], 4))] == "GND", net


def math_hypot(a, b) -> float:
    import math
    return math.hypot(a[0] - b[0], a[1] - b[1])


@pytest.mark.handcheck("BRU-01")
def test_handcheck_a_part_with_two_pads_of_one_number_keeps_both_and_reset_is_2_25_mm_from_ground(analysed):
    """SW2 has three pads each of the numbers 1 and 2; RESET (R14 pad 2) is 2.25 mm from the nearest of SW2's ground pads 2."""
    sw2 = _board_pads("SW2")
    assert sorted(p[3] for p in sw2).count("2") == 3 and {p[2] for p in sw2 if p[3] == "2"} == {"GND"}
    r14 = next(p for p in _board_pads("R14") if p[2] == "/fpga/RESET")
    d = min(math_hypot(r14, g) for g in sw2 if g[3] == "2")
    assert round(d, 2) == 2.25
    b = analysed["access"]["/fpga/RESET"]["best"]
    assert (b["ref"], b["pad"], b["ground"], b["ground_mm"]) == ("R14", "2", "SW2.2", 2.25)


def test_the_pad_lookup_keeps_every_pad_of_a_number():
    """Two pads of one reference and number are two candidates; the nearer one is the ground pad."""
    tiny = [{"ref": "S1", "pad": "2", "type": "smd", "shape": "rect", "net": "GND", "x": 10.0, "y": 0.0, "w": 0.5, "h": 0.5, "layers": ["F.Cu"], "footprint": "SW", "fp_layer": "F.Cu"},
            {"ref": "S1", "pad": "2", "type": "smd", "shape": "rect", "net": "GND", "x": 1.0, "y": 0.0, "w": 0.5, "h": 0.5, "layers": ["F.Cu"], "footprint": "SW", "fp_layer": "F.Cu"},
            {"ref": "R1", "pad": "1", "type": "smd", "shape": "rect", "net": "A", "x": 0.0, "y": 0.0, "w": 0.5, "h": 0.5, "layers": ["F.Cu"], "footprint": "R", "fp_layer": "F.Cu"}]
    nl = NL.Netlist({"R1": {"value": "1k"}, "S1": {"value": "sw"}}, {"A": [("R1", "1")], "GND": [("S1", "2")]})
    out = AC.access(nl, tiny, {"R1": {}, "S1": {}}, {"A": {"cls": "enable", "rule": "t"}}, {}, set(), 5.0)
    assert out["A"]["best"]["ground"] == "S1.2" and out["A"]["best"]["ground_mm"] == 1.0
