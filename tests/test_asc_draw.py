"""tools/asc_draw.py: a small fixture circuit drawn with wires, its pins on the right nets, no overlaps, engineering values, the
lumped-part comment, the read-back equality and what it rejects."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import asc_draw as AD  # noqa: E402

ELS = [
    dict(name="V1", kind="V", nodes=("in", "0"), value="AC 1"),
    dict(name="R1", kind="R", nodes=("in", "a"), value="1000"),
    dict(name="C1", kind="C", nodes=("a", "0"), value="5.02991e-05"),
    dict(name="C2x3", kind="C", nodes=("a", "0"), value="3e-07", members=["C2", "C3", "C4"], each="100n"),
    dict(name="R2", kind="R", nodes=("a", "x"), value="1000"),
    dict(name="R3", kind="R", nodes=("x", "out"), value="10000"),
    dict(name="C5", kind="C", nodes=("x", "out"), value="5e-12"),
    dict(name="XU1", kind="X", nodes=("ref", "x", "out", "vcc", "0"), value="LT6231", symbol=r"OpAmps\\LT6231"),
    dict(name="R4", kind="R", nodes=("out", "vcc"), value="4.99e3"),
    dict(name="RL", kind="R", nodes=("out", "0"), value="1e6"),
    dict(name="VCC", kind="V", nodes=("vcc", "0"), value="3.3"),
    dict(name="VREF", kind="V", nodes=("ref", "0"), value="1.65"),
]
DIRS = [".ac dec 10 1k 10Meg"]


def draw(els=ELS):
    D = AD.Drawing(els, title="fixture: inverting stage", source="sheet /test/", directives=DIRS, labels=("out",))
    r = D.row("supplies")
    r.start("vcc").shunt("VCC")
    r.start("ref").shunt("VREF")
    r = D.row("signal path")
    r.start("in").shunt("V1").series("R1").shunt("C1", "C2x3").series("R2")
    r.block("XU1", inp="IN-", out="OUT", feedback=("R3", "C5"))
    r.shunt("R4", up=True).shunt("RL")
    return D.asc()


@pytest.fixture(scope="module")
def asc():
    return draw()


def test_engineering_values():
    assert AD.eng(5.02991e-05) == "50.2991u"
    assert AD.eng(2.2e-6) == "2.2u" and AD.eng(1e-10) == "100p" and AD.eng(1e6) == "1Meg"
    assert AD.eng(999.9999e-9) == "1u" and AD.eng(127.5) == "127.5" and AD.eng(0) == "0" and AD.eng(-1.1375) == "-1.1375"
    assert AD.eng_value("AC 1.1375") == "AC 1.1375" and AD.eng_value("5e-12") == "5p"
    assert AD.spice_float("1Meg") == 1e6 and AD.spice_float("2.2m") == pytest.approx(2.2e-3) and AD.spice_float("AC") is None
    assert AD.values_equal("50.2991u", "5.02991e-05") and not AD.values_equal("50.3u", "5.02991e-05")


def test_values_in_the_drawing_are_engineering(asc):
    vals = [ln.split(None, 2)[2] for ln in asc.splitlines() if ln.startswith("SYMATTR Value")]
    assert "50.2991u" in vals and "300n" in vals and "1k" in vals and "5p" in vals and "4.99k" in vals
    assert not any("e-" in v for v in vals)


def test_drawn_with_wires_and_few_labels(asc):
    els, dirs, info = AD.read_asc(asc)
    assert info["wires"] >= 15
    flags = [ln.split()[3] for ln in asc.splitlines() if ln.startswith("FLAG")]
    # labels: ground, the supplies drawn in two places, and the probe net; never a, x or in (wired, not labelled)
    assert set(flags) == {"0", "vcc", "ref", "out"}
    assert dirs == DIRS


def test_wires_connect_the_right_pins(asc):
    els, _, _ = AD.read_asc(asc)
    ref = AD.element_map(ELS)
    for n, (k, nodes, v) in els.items():
        assert k == ref[n][0]
        for got, want in zip(nodes, ref[n][1]):
            assert got == want or got.startswith("?"), (n, got, want)
    # the unnamed nets are wired groups: R1, C1, C2x3 and R2 share one, R2, R3, C5 and the op-amp IN- another
    assert els["R1"][1][1] == els["C1"][1][0] == els["C2x3"][1][0] == els["R2"][1][0]
    assert els["R2"][1][1] == els["R3"][1][0] == els["C5"][1][0] == els["XU1"][1][1]
    assert els["XU1"][1][2] == "out" and els["XU1"][1][4] == "0"


def test_no_part_overlaps_and_no_wire_crosses(asc):
    assert AD.layout_problems(asc) == []
    moved = asc.replace("SYMBOL res", "SYMBOL res", 1)
    lines = moved.splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.startswith("SYMBOL cap"))
    j = next(k for k, ln in enumerate(lines) if ln.startswith("SYMBOL cap") and k > i)
    lines[j] = " ".join(lines[j].split()[:2] + lines[i].split()[2:])        # put the second capacitor on the first
    assert any("overlaps" in p for p in AD.layout_problems("\n".join(lines)))


def test_lumped_part_comment(asc):
    assert any(ln.startswith("TEXT") and ln.endswith(";C2..C4, 3 x 100n") or ln.endswith("; C2..C4, 3 x 100n")
               for ln in asc.splitlines())
    assert AD.refs_text(["C77", "C78", "C79", "C80"]) == "C77..C80" and AD.refs_text(["C1", "C9"]) == "C1,C9"


def test_text_block(asc):
    texts = [ln.split(None, 5)[5] for ln in asc.splitlines() if ln.startswith("TEXT")]
    assert ";fixture: inverting stage" in texts and ";source: sheet /test/" in texts
    assert any(t.startswith(";board parts:") and "C2" in t and "U1" in t for t in texts)
    assert "!.ac dec 10 1k 10Meg" in texts


def test_read_back_equality_and_what_it_rejects(asc):
    got, dirs, _ = AD.read_asc(asc)
    assert AD.same_circuit(ELS, got, DIRS, dirs) == []
    bad = dict(got)
    bad["R1"] = ("R", got["R1"][1], "1.1k")
    assert any("value" in d for d in AD.same_circuit(ELS, bad))
    bad = dict(got)
    bad["C1"] = ("C", (got["C1"][1][0], "out"), got["C1"][2])
    assert AD.same_circuit(ELS, bad)
    bad = dict(got)
    bad["R2"] = ("R", (got["R1"][1][0], got["R2"][1][1]), "1k")   # R2 moved to the input node
    assert AD.same_circuit(ELS, bad)
    del bad["R2"]
    assert any("only in" in d for d in AD.same_circuit(ELS, bad))
    assert AD.same_circuit(ELS, got, DIRS, [".tran 1m"])


def test_netlist_text_and_ltspice_form_compare():
    net = "* t\nV1 in 0 AC 1\nR1 in N001 1k\nC1 N001 0 50.2991µ\nXU1 a b c d e LT6231\n.ac dec 10 1k 10Meg\n.end\n"
    lt = "* Generated by LTspice\nV1 in 0 AC 1\nR1 in N002 1000\nC1 N002 0 5.02991e-05\nX§U1 a b c d e LT6231 ;§pins\n" \
         ".ac dec 10 1k 10Meg\n.backanno\n.end\n"
    assert AD.readback_diff(net.replace("N001", "a1"), lt) == []
    assert AD.readback_diff(net.replace("N001", "a1"), lt.replace("N002 0", "in 0"))      # C1 moved: one net fewer
    els, _ = AD.parse_netlist(net)
    assert els["XU1"] == ("X", ("a", "b", "c", "d", "e"), "LT6231")
    # LTspice also names an unlabelled node P001 (the node inside a shunt chain, LTspice 26.1.1): matched by topology too
    assert AD.readback_diff(net.replace("N001", "a1"), lt.replace("N002", "P001")) == []
    assert AD.readback_diff(net.replace("N001", "a1"), lt.replace("N002 0", "P001 0"))    # two auto nets for one: differs
    assert AD.readback_diff(net.replace("N001", "a1"), lt.replace("N002", "Q001"))        # not an auto name: must match by name


def test_subcircuit_instance_names_as_ltspice_writes_them(asc):
    # LTspice 26.1.1 netlists an X-prefix symbol as X§<InstName> always (seen with --readback on 34's if_chain.asc)
    assert "SYMATTR InstName U1" in asc and "SYMATTR InstName XU1" not in asc
    assert "XU1" in AD.read_asc(asc)[0]
    assert AD._netlist_name("U1", "X") == "XU1" and AD._netlist_name("R1", "R") == "R1" and AD._netlist_name("SP", "V") == "VSP"


def test_a_drawing_that_shorts_or_misses_a_part_raises():
    D = AD.Drawing(ELS, title="t")
    D.row("r").start("in").shunt("V1").series("R1")
    with pytest.raises(ValueError, match="not drawn"):
        D.asc()
    D = AD.Drawing(ELS, title="t")
    with pytest.raises(ValueError):
        D.row("r").start("a").series("V1")       # V1 is not on node a


def test_inline_subcircuit_is_one_directive_and_a_part_across_a_series_part():
    """An inline .subckt block is one directive (its lines are not elements), written as one TEXT with \\n and read back as
    one; `series(name, across=...)` draws a capacitor across a divider resistor, above it, wired to both of its nodes."""
    net = ("* t\n.subckt REG in out fb params: g=1\nBo in out I={g}*(1-V(fb))\nRx out 0 1Meg\n.ends\n"
           "V1 in 0 12\nXU1 in out fb REG PARAMS: g=10\nR1 out fb 150k\nC1 out fb 10n\nR2 fb 0 20k\nC2 out 0 2.2u\n"
           ".tran 1m\n.end\n")
    els, dirs = AD.parse_netlist(net)
    assert set(els) == {"V1", "XU1", "R1", "C1", "R2", "C2"}
    assert dirs[0].splitlines()[0] == ".subckt REG in out fb params: g=1" and dirs[0].endswith(".ends") and len(dirs) == 2
    assert els["XU1"] == ("X", ("in", "out", "fb"), "REG PARAMS: g=10")
    asy = ("SymbolType CELL\nRECTANGLE Normal 0 0 128 64\nSYMATTR Prefix X\nSYMATTR Value REG\nPIN 0 16 NONE 0\n"
           "PINATTR PinName in\nPINATTR SpiceOrder 1\nPIN 128 16 NONE 0\nPINATTR PinName out\nPINATTR SpiceOrder 2\n"
           "PIN 128 48 NONE 0\nPINATTR PinName fb\nPINATTR SpiceOrder 3\n")
    elements = [dict(e, symbol="reg") if e["kind"] == "X" else e for e in AD.elements_from_netlist(net)]
    D = AD.Drawing(elements, title="t", directives=dirs, symbols={"reg": asy})
    D.row("r").start("in").shunt("V1").block("XU1", inp="in", out="out").shunt("C2").series("R1", across=("C1",)).shunt("R2")
    asc = D.asc()
    assert sum(1 for ln in asc.splitlines() if ln.startswith("TEXT") and "!.subckt REG" in ln and "\\n.ends" in ln) == 1
    got, gdirs, info = AD.read_asc(asc, {"reg": asy})
    assert gdirs == dirs and AD.same_circuit(els, got, dirs, gdirs) == []
    assert AD.check_files(asc, net, {"reg": asy}) == []
    # C1 is wired, not labelled: its two pins are on R1's two nets, and the only labels are ground and fb (two groups)
    assert got["C1"][1] in (got["R1"][1], got["R1"][1][::-1])
    assert {ln.split()[3] for ln in asc.splitlines() if ln.startswith("FLAG")} == {"0", "fb"}
    with pytest.raises(ValueError):                            # a part that is not across the series part
        D2 = AD.Drawing(elements, title="t", directives=dirs, symbols={"reg": asy})
        D2.row("r").start("in").shunt("V1").block("XU1", inp="in", out="out").series("R1", across=("C2",))


def test_png_picture(tmp_path, asc):
    pytest.importorskip("matplotlib")
    f = tmp_path / "x.asc"
    f.write_text(asc)
    out = AD.render_png(asc, tmp_path / "x.png")
    assert out.stat().st_size > 5000
