"""ana-02 step 7: the simulated circuits of analysis/32_sequencing as a SPICE netlist (.cir) and an LTspice schematic (.asc).

The runs of powerup.py, port.py, options.py and startup.py generate their netlists as text at run time (one per case).
This file writes the circuits behind them to sim/ as the pair the goal rule asks for, and tests/test_sequencing.py shows
that each pair is one circuit:

  sim/powerup_asbuilt.cir / .asc the whole 2-RX power tree as built at the typical corner (variant "none": no R997, no
                                  Db* diodes, U24 EN on 3V8): the circuit step 4's headline verdicts come from
  sim/powerup_case.cir  / .asc   the same with the fixes F3a and F4e (step 4's variant "chosen")
  sim/port_all_case.cir / .asc   the same with all three fixes (F3a, F4e and the 3V0 enables, variant "all")
  sim/ldo_u22.cir, ldo_u23.cir, ldo_u24.cir  / .asc   each adjustable LD39200 alone with its divider and bypass capacitor:
                                  the start-up of step 2 (the same file with another capacitor value is every case of options.py)
  sim/tps_u21.cir       / .asc   U21 (TPS7A4901) alone with its soft-start capacitor C95, R306 / R307 and C309
  sim/ldo_fig23.cir, ldo_fig24.cir / .asc   the sheet's own test circuits (CBYP none / 470 nF, VOUT 3.3 V): the check of the model

The other runs of the folder are these circuits with other element values (the fast and slow corners of startup.py, the
8 power corners, the IF amplitude, the supervisor ends, the capacitor options, the fix variants f3a, f4e, en and their pairs):
the same generator writes them, so the typical-corner file of each circuit stands for its family; the rest are the text the
run writes (powerup.py `netlist`, startup.py `ldo_bench_text` and `tps_bench_text`), not a second circuit.

The schematics are drawn with wires by the shared drawer tools/asc_draw.py (ana-02 audit review fix, 2026-12-13; before, every
pin carried a net label): one row per rail, the signal path left to right (the source, the regulator as a block from its
input pin to its output pin with its other pins on short labelled stubs, the rail's capacitance and load hanging below, the
divider with its bypass capacitor drawn across the top resistor); the 1V0 row follows the sequence 1V0 -> U50 -> U23 EN ->
1V8 -> U51 -> U25 EN -> 3V3D. Net labels only for ground, the supplies, the long returns (a net drawn in two places) and the
nets an expression or a directive names (LTspice resolves those by name). Values in engineering form; a text block gives the
title, the source sheet, the board parts and the directives, the `.subckt` models (BUCKD, LD39, LD39ADJ, TPS7A49, TPS3808S)
each one multi-line directive. Symbols: LTspice's stock res, cap, ind, voltage and bv, and, for the subcircuits and the D, S
and E elements, seq_*.asy boxes written next to the schematics (input pins on the left edge, outputs on the right, SIDES).

Two readers show that each pair is one circuit. asc_draw.read_asc recovers the netlist from the geometry the way LTspice does
(pins and wire ends that share a point, a point on a wire, a FLAG names the net) and asc_draw.same_circuit compares it with
the .cir (the drawer does this before it returns; the test again on the committed files). `--ltspice` (in the sim image) has
LTspice itself write the netlist of every .asc (`LTspice -netlist`, through spicelib) and compares it with the .cir
(asc_draw.readback_diff: element by element, node by node, value by value, unnamed nets by topology); the result, with the
sha256 of the files it read, is sim/ltspice_readback.json, which the test checks against the committed files (ana-02 audit
A9). Open one with `./run --sim-gui ltspice analysis/32_sequencing/sim/powerup_case.asc`; a picture with
`./run python3 tools/asc_draw.py --png analysis/32_sequencing/sim/powerup_asbuilt.asc`.

    ./run python3 analysis/32_sequencing/circuits.py [--check]     write (or check) sim/*.cir, *.asc and seq_*.asy
    ./run --native python3 analysis/32_sequencing/circuits.py --lib     lp5907.lib beside the board schematics (gitignored)
    ./run --sim-batch python3 analysis/32_sequencing/circuits.py --ltspice   LTspice writes each netlist -> sim/ltspice_readback.json
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SIM = HERE / "sim"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import asc_draw as AD  # noqa: E402

CIRCUITS = {
    "board_asbuilt": dict(cir="powerup_asbuilt", fix="none", what="the 2-RX power tree as built (typical corner): step 4's verdicts"),
    "board_chosen": dict(cir="powerup_case", fix="chosen", what="the 2-RX power tree, F3a and F4e (typical corner)"),
    "board_all": dict(cir="port_all_case", fix="all", what="the 2-RX power tree, F3a, F4e and the 3V0 enables"),
    "ldo_u22": dict(cir="ldo_u22", reg="U22", what="U22 (5V) alone, R43, R44, C96"),
    "ldo_u23": dict(cir="ldo_u23", reg="U23", what="U23 (1V8) alone, R45, R46, C97"),
    "ldo_u24": dict(cir="ldo_u24", reg="U24", what="U24 (3V3A) alone, R47, R48, C99"),
    "tps_u21": dict(cir="tps_u21", what="U21 (TPS7A4901, 10 V) alone, soft start C95, divider R306 / R307, feed-forward C309"),
    "ldo_fig23": dict(cir="ldo_fig23", what="the datasheet's Figure 23 test circuit (no CBYP)"),
    "ldo_fig24": dict(cir="ldo_fig24", what="the datasheet's Figure 24 test circuit"),
}

# ---- what each model part stands for on the KiCad sheets (refdes) -------------------------------------------------------
# (model element, KiCad refdes, sheet, what). A refdes with "new" is a part of a proposed fix, not on the board today.
MODEL_PARTS = [
    ("XU17 XU18 XU19", "U17 U18 U19", "power", "LMR51420 buck converters 1V0, 3V8, 5V6 (BUCK subcircuit)"),
    ("XU21 R306 R307 C309, C10v, R10v", "U21, C95, R306, R307, C309", "power",
     "TPS7A4901 10 V regulator, soft start C95 (TPS7A49 subcircuit), divider and feed-forward capacitor"),
    ("XU22 R43 R44 C96", "U22 R43 R44 C96", "power", "LD39200 adjustable 5 V, divider and bypass capacitor OUT to ADJ"),
    ("XU23 R45 R46 C97", "U23 R45 R46 C97", "power", "LD39200 adjustable 1V8, divider and bypass capacitor"),
    ("XU24 R47 R48 C99", "U24 R47 R48 C99", "power", "LD39200 adjustable 3V3A, divider and bypass capacitor"),
    ("XU25", "U25", "power", "LD39200 fixed 3V3D, no bypass capacitor (LD39 subcircuit)"),
    ("XU20", "U20", "power", "LP5907-3.0, 3V0 of the RF chain (TI model)"),
    ("XU39", "U39", "adc", "LP5907-3.0, 3V0 of the ADC (TI model)"),
    ("XU50 XU51", "U50 U51", "power", "TPS3808 supervisors on 1V0 and 1V8 (TPS3808 subcircuit)"),
    ("R308 R104", "R308 R104", "power", "pull-ups of the U23 enable and the U23 PG / U25 enable nodes"),
    ("R91 R92", "R91 R92", "adc", "MODE divider of the LTC2292"),
    ("Ravdd", "U8 (VDD, pins 7 10 18 63)", "adc", "the LTC2292 supply current as a constant resistance on 3V0"),
    ("CVa0-2 CVb0-2 Rvcma Rvcmb", "C63 C216 C219, C30 C31 C41", "adc", "LTC2292 VCMA and VCMB outputs and their capacitors"),
    ("XU45A-D, Rin Rip Rf Cf, L12-L15, C9 C13 C16 C33 C34 C36-C40", "U45, R26 R28 R29 R30 R31 R38 R39 R40, L12-L15", "opamp_amp",
     "IF amplifier: four LT6232 sections and the mixer-side network"),
    ("R41 R42 R63 R64, R97 R98 R99 R100, C163-C168", "R41 R42 R63 R64 R97 R98 R99 R100 C163-C168", "adc",
     "series resistors and capacitors to the four sampling inputs of U8"),
    ("Cainpa .. Dshdnbd", "U8 pins 1 2 15 16 8 9 21 58 59 22 23", "adc", "pin capacitance and the clamp diodes inside the LTC2292"),
    ("Rpu*", "U30 B2 P1 B1 N2 (via R of the FPGA pull-ups)", "fpga", "FPGA control pins OEA, OEB, SHDNA, SHDNB pulled to 3V3D"),
    ("Bf3d Bosc Bclks Rou", "Y2, U6", "clock", "the 40 MHz clock: the TCXO and the buffer, driven from 3V3D"),
    ("R15 R21", "R15 R21", "clock / adc", "series resistors of the clock to the CLK and MUX pins"),
    ("R997 (new)", "R309 (new)", "clock", "F3a: 680 ohm shunt from /ADC_CLK to GND (1-RX name R997; the next free R of kicad/ is R309)"),
    ("Ren24 (new)", "R310 (new)", "power", "EN fix: 10k from 3V0 to U24 EN (1-RX name R993)"),
    ("Dbpinpa .. Dbshdnb (new)", "D8 to D12 (new)", "adc", "F4e: BAT54C clamps to 3V0 on the nine pin nodes"),
]


# ---- the netlist texts -------------------------------------------------------------------------------------------------
def cir_text(key: str) -> str:
    """The netlist of one circuit, from the model generators (a netlist export of kicad/ underneath)."""
    import powerup as PU
    import powerup_sim as P
    import startup as S
    if key in ("board_asbuilt", "board_chosen", "board_all"):
        nl, inp, vcm_c, v = PU.build_inputs()
        loads, ia, fit = PU.load_table(nl), PU.avdd_ma(), P.fit_ld39200()
        p = PU.params(if_amp=PU.amp_fs_v(v), fix=CIRCUITS[key]["fix"])
        return PU.netlist(p, loads, fit, inp, ia, v, vcm_c)[0]
    fit = P.fit_ld39200()
    if key in ("ldo_fig23", "ldo_fig24"):
        ts = S.SENSE_TEST
        cb = 0.0 if key == "ldo_fig23" else ts["cbyp"]
        return S.ldo_bench_text(S.fig_rec(cb), "typ", fit, ts["vin"], ts["iout"], ts["cout"] * 1e6, 160.0 if cb else 2.0)
    inp = S.load_inputs()
    if key == "tps_u21":
        return S.tps_bench_text(inp, "typ")
    if key.startswith("ldo_u"):
        return S.board_ldo_text(inp, fit, CIRCUITS[key]["reg"], "typ")
    raise KeyError(key)


# ---- the symbols ------------------------------------------------------------------------------------------------------
# Every element that is not a stock R, C, L, V or B has a box symbol written beside the schematics (seq_*.asy): its input pins
# on the left edge, its output pins on the right edge, 32 units apart, so a part sits inline on the row from its input to its
# output (asc_draw `block`). The pin names are the .subckt's (or the vendor model's order, below); SpiceOrder is the netlist's.
SEQ_W = 128
SIDES = {                                   # model or kind -> (left edge, right edge), by pin name, top to bottom
    "BUCKD": (["in"], ["out"]),
    "BUCK": (["in"], ["out"]),
    "LD39ADJ": (["in", "en"], ["out", "adj", "pg"]),
    "LD39": (["in", "en"], ["out", "pg"]),
    "TPS7A49": (["in"], ["out", "fb"]),
    "TPS3808S": (["sense", "vdd"], ["rst"]),
    "TPS3808": (["sense", "vdd"], ["rst"]),
    "LP5907_3P0_TRANS": (["IN", "EN"], ["OUT", "NC", "GND"]),
    "LT6231": (["IN+", "IN-"], ["OUT", "V+", "V-"]),
    "D": (["A"], ["K"]),
    "S": (["p", "cp"], ["n", "cn"]),
    "E": (["n", "cp"], ["p", "cn"]),
}
# the pins of the vendor models included as files (no .subckt line in the netlist): the order of their X lines
VENDOR_PINS = {"LP5907_3P0_TRANS": ["IN", "EN", "OUT", "NC", "GND"], "LT6231": ["IN+", "IN-", "OUT", "V+", "V-"]}
PIN_NAMES = {"D": ["A", "K"], "S": ["p", "n", "cp", "cn"], "E": ["p", "n", "cp", "cn"]}
DEFAULT_VALUE = {"D": "D", "S": "SW", "E": "1"}
# LTspice adds its default diode model and library to the netlist of a schematic with a diode symbol; they define a model
# named D only, which no diode here uses
IGNORE_DIRECTIVES = (r"^\.model D D$", r"standard\.dio$")


def asy_text(prefix: str, names: list, value: str, sides) -> str:
    """A box symbol: pins named `names` in SpiceOrder, placed on the left and right edges as `sides` gives (by name)."""
    left, right = sides
    h = 32 * max(len(left), len(right), 1)
    out = ["Version 4", "SymbolType CELL", "RECTANGLE Normal 0 0 %d %d" % (SEQ_W, h),
           "WINDOW 0 %d -8 Bottom 2" % (SEQ_W // 2), "WINDOW 3 %d %d Top 2" % (SEQ_W // 2, h + 8),
           "SYMATTR Prefix " + prefix, "SYMATTR Value " + value]
    for i, nm in enumerate(names, 1):
        x, y = (0, 16 + 32 * left.index(nm)) if nm in left else (SEQ_W, 16 + 32 * right.index(nm))
        out += ["PIN %d %d NONE 0" % (x, y), "PINATTR PinName " + nm, "PINATTR SpiceOrder %d" % i]
    return "\n".join(out) + "\n"


def subckt_pins(directives: list) -> dict:
    """model -> pin names, from the .subckt blocks of a netlist."""
    out = {}
    for d in directives:
        if d.lower().startswith(".subckt"):
            t = d.splitlines()[0].split()
            ports = []
            for w in t[2:]:
                if "=" in w or w.lower().startswith("params"):
                    break
                ports.append(w)
            out[t[1]] = ports
    return out


def elements_and_symbols(text: str):
    """(element list for asc_draw.Drawing, {symbol: asy text}, directives) of a netlist text."""
    els = AD.elements_from_netlist(text)
    dirs = AD.parse_netlist(text)[1]
    models = dict(VENDOR_PINS, **subckt_pins(dirs))
    syms = {}
    for e in els:
        k = e["kind"]
        if k == "X":
            model = e["value"].split()[0]
            names = models[model]
            assert len(names) == len(e["nodes"]), (e["name"], model)
            sym, prefix, value, sides = "seq_X_" + model, "X", model, SIDES[model]
        elif k in SIDES:
            sym, prefix, value, names, sides = "seq_" + k, k, DEFAULT_VALUE[k], PIN_NAMES[k], SIDES[k]
        else:
            continue                                           # R, C, L, V, B: LTspice's stock symbols
        assert sorted(sides[0] + sides[1]) == sorted(names), (sym, names)
        e["symbol"] = sym
        syms[sym] = asy_text(prefix, names, value, sides)
    return els, syms, dirs


_VREF = re.compile(r"\bV\(([^)]+)\)", re.I)


def named_nets(els: list, directives: list) -> set:
    """Nets an expression or a directive names (V(v3v0) in a B source, the .save list): labelled wherever they are drawn,
    since LTspice resolves them by name."""
    out = set()
    for t in [e["value"] for e in els] + [d for d in directives if "\n" not in d]:
        for m in _VREF.finditer(t):
            out |= {n.strip() for n in m.group(1).split(",") if n.strip()}
    return out & {n for e in els for n in e["nodes"]}


# ---- the drawings: one row per rail, the signal path left to right -------------------------------------------------------
SOURCE = ("kicad/fmcw3.kicad_sch sheets /power/, /fpga/adc/, /opamp_amp/, /clock/, /fpga/ "
          "(exported through analysis/31_power/netlist.py)")


def _board_rows(D, has):
    """The 2-RX power tree: the 12 V input, then one row per rail in the order they come up, the LTC2292's pins last."""
    opt = lambda *names: [n for n in names if has(n)]  # noqa: E731
    r = D.row("12 V: the adapter through Rs12 and the removal switch S12 (Vtoff opens it at t_off); C12 and the 12 V loads")
    r.start("v12s").shunt("Vs").series("Rs12").block("S12", inp="p", out="n").shunt(*opt("C12", "Cadapt", "Rl12"))
    r.start("toff").shunt("Vtoff")
    r = D.row("10V: U21 (TPS7A4901) from 12 V; C95 sets the reference's tau; R306 / R307 divider with C309 across R306")
    r.start("v12").block("XU21", inp="in", out="out").shunt(*opt("C10v", "R10v"))
    if has("Dbody21"):
        r.shunt("Dbody21", up=True)
    r.series("R306", across=("C309",)).shunt("R307")
    r = D.row("3V8: U18 (LMR51420) from 12 V")
    r.start("v12").block("XU18", inp="in", out="out").shunt("C3v8", "R3v8")
    r = D.row("5V6 and 5V: U19 (LMR51420), then U22 (LD39200, EN on 5V6) with R43 / R44 and C96 across R43")
    r.start("v12").block("XU19", inp="in", out="out").shunt("C5v6", "R5v6")
    r.block("XU22", inp="in", out="out").shunt("C5v", "R5v").series("R43", across=("C96",)).shunt("R44", "DadjU22")
    r = D.row("1V0, 1V8, 3V3D in sequence: U17; U50 (1V0 good) drives U23 EN; U23 (R45 / R46, C97 across R45); U51 (1V8 good) "
              "drives U23 PG and U25 EN; U25")
    r.start("v12").block("XU17", inp="in", out="out").shunt("C1v0", "R1v0")
    r.block("XU50", inp="sense", out="rst").shunt("R308", up=True)
    r.block("XU23", inp="en", out="out").shunt("C1v8", "R1v8")
    r.block("XU51", inp="sense", out="rst").shunt("R104", up=True)
    r.block("XU25", inp="en", out="out").shunt("C3v3d", "R3v3d")
    r.start("v1v8").series("R45", across=("C97",)).shunt("R46", "DadjU23")
    if has("Ren24"):
        r = D.row("3V3A: U24 (LD39200), EN from 3V0 through Ren24 (fix en), R47 / R48 with C99 across R47")
        r.start("v3v0").series("Ren24").block("XU24", inp="en", out="out")
    else:
        r = D.row("3V3A: U24 (LD39200), IN and EN on 3V8, R47 / R48 with C99 across R47")
        r.start("v3v8").block("XU24", inp="in", out="out")
    r.shunt("C3v3a", "R3v3a").series("R47", across=("C99",)).shunt("R48", "DadjU24")
    for ref, what in (("20", "3V0RF: U20 (LP5907-3.0) from 3V8"),
                      ("39", "3V0: U39 (LP5907-3.0) from 3V8, the LTC2292's VDD (Ravdd), MODE divider R91 / R92")):
        nosink = has("Bidl" + ref)
        r = D.row(what + (": the TI model, its output through Bidl%s (it cannot sink), body diode Dbody%s" % (ref, ref)
                          if nosink else ": the TI model"))
        r.start("v3v8").block("XU" + ref, inp="IN", out="OUT")
        loads = opt("C3v0r", "R3v0r") if ref == "20" else opt("C3v0", "Ravdd") + [("R91", "R92")]
        if nosink:
            r.shunt("C%si" % ref).series("Bidl" + ref)
            loads = ["Dbody" + ref] + loads           # one shunt call per node: its items side by side
        r.shunt(*loads)
    r = D.row("VCMA, VCMB: the LTC2292's common-mode outputs (Bvcm, 4 ohm each) and their capacitors")
    r.start("vcmx").shunt("Bvcm").series("Rvcma").shunt("CVa0", "CVa1", "CVa2")
    r.start("vcmx").series("Rvcmb").shunt("CVb0", "CVb1", "CVb2")
    r = D.row("5VF (U22's 5V through FB13) and the IF envelope's control")
    r.start("v5f").shunt("Bv5f")
    r.start("ctl").shunt("Bctl")
    legs = (("A-", "Esn2", "Rsn2", "L12", "C13", "C9", "Rin2", "BenvA", "XU45A", "RfA", "CfA", "R41", "R99",
             ("C165", "C164", "Cainna", "Dainnau", "Dainnad", "Dbpinna")),
            ("A+", "Esp2", "Rsp2", "L13", None, "C16", "Rip2", "BenvB", "XU45B", "RfB", "CfB", "R42", "R97",
             ("C163", "Cainpa", "Dainpau", "Dainpad", "Dbpinpa")),
            ("B-", "Esn1", "Rsn1", "L14", "C36", "C37", "Rin1", "BenvC", "XU45C", "RfC", "CfC", "R63", "R98",
             ("C166", "C167", "Cainnb", "Dainnbu", "Dainnbd", "Dbpinnb")),
            ("B+", "Esp1", "Rsp1", "L15", None, "C38", "Rip1", "BenvD", "XU45D", "RfD", "CfD", "R64", "R100",
             ("C168", "Cainpb", "Dainpbu", "Dainpbd", "Dbpinpb")))
    for leg, e, rs, l_, cx, cc, ri, benv, u, rf, cf, r4, r9, shunts in legs:
        r = D.row("IF %s: the mixer output (its envelope, %s) on 5VF, %s, %s, %s, U45 section %s, %s, %s to the LTC2292 pin; "
                  "its capacitance and clamp diodes" % (leg, e, l_, cc, ri, u[-1], r4, r9))
        r.start("v5f").block(e, inp="n", out="p").series(rs).series(l_)
        if cx:
            r.shunt(cx)
        r.series(cc).series(ri).shunt(benv).block(u, inp="IN-", out="OUT", feedback=(rf, cf))
        r.series(r4).series(r9).shunt(*opt(*shunts))
    r = D.row("The ADC clock from 3V3D: the TCXO (Bf3d, Bosc) and U6 (Bclks, Rou), R15 to CLK%s, R21 to MUX; pin capacitance "
              "and clamp diodes" % (", R997 to ground (fix F3a)" if has("R997") else ""))
    r.start("f3d").shunt("Bf3d").start("osc").shunt("Bosc").start("clks").shunt("Bclks")
    r.series("Rou").series("R15").shunt(*opt("R997", "Cclka", "Cclkb", "Dclkau", "Dclkad", "Dclkbu", "Dclkbd", "Dbclk"))
    r.series("R21").shunt("Cmux", "Dmuxu", "Dmuxd")
    r = D.row("The LTC2292's OEA, OEB, SHDNA, SHDNB: FPGA pins pulled up to 3V3D; pin capacitance and clamp diodes")
    for pin in ("oea", "oeb", "shdna", "shdnb"):
        r.start("v3v3d").series("Rpu" + pin).shunt(*opt("C" + pin, "D%su" % pin, "D%sd" % pin, "Db" + pin))


def _ldo_rows(D, has, reg):
    top, bot, byp = {"U22": ("R43", "R44", "C96"), "U23": ("R45", "R46", "C97"), "U24": ("R47", "R48", "C99")}[reg]
    r = D.row("%s (LD39200) from Vin, EN stepped by Ven; divider %s / %s%s; the rail's capacitance and load" % (
        reg, top, bot, ", %s across %s" % (byp, top) if has(byp) else ", no bypass capacitor"))
    r.start("vin").shunt("Vin").block("X" + reg, inp="in", out="out").shunt("Cout", "Rload")
    r.series(top, across=tuple(c for c in (byp,) if has(c))).shunt(bot, "Dadj" + reg)
    r.start("en").shunt("Ven")


def _tps_rows(D, has):
    r = D.row("U21 (TPS7A4901) from Vin (12 V in 1 ms); R306 / R307 divider with C309 across R306; the 10V capacitance and load")
    r.start("vin").shunt("Vin").block("XU21", inp="in", out="out").shunt("Cout", "Rload")
    r.series("R306", across=("C309",)).shunt("R307")


def drawing(key: str, cir: str) -> AD.Drawing:
    """The asc_draw.Drawing of one circuit (the drawer checks it against the netlist before it returns the text)."""
    els, syms, dirs = elements_and_symbols(cir)
    has = {e["name"] for e in els}.__contains__
    c = CIRCUITS[key]
    notes = ["values at the typical corner; the other corners, options and fixes are the same circuit with other values"]
    if key.startswith("board"):
        notes.append("model parts with no refdes: C<rail> and R<rail> are each rail's capacitance (derated) and load; "
                     "D*, C* at the LTC2292 pins are its clamp diodes and pin capacitance (MODEL_PARTS in circuits.py)")
        src = SOURCE
    elif key.startswith("ldo_fig"):
        src = "st-ld39200-datasheet p.13 (Figures 23 and 24) and p.6 (the test circuit); not a board circuit"
    else:
        src = "kicad/fmcw3.kicad_sch sheet /power/ (exported through analysis/31_power/netlist.py)"
    D = AD.Drawing(els, title="analysis/32_sequencing: " + c["what"], source=src, directives=dirs, notes=notes,
                   symbols=syms, labels=named_nets(els, dirs))
    if key.startswith("board"):
        _board_rows(D, has)
    elif key == "tps_u21":
        _tps_rows(D, has)
    else:
        _ldo_rows(D, has, c.get("reg", "U24"))
    return D


def asc_and_symbols(key: str, cir: str):
    """(asc text, {file name: asy text}) of one circuit."""
    D = drawing(key, cir)
    return D.asc(), D.symbol_files()


# ---- LTspice reading the schematics back ------------------------------------------------------------------------------
READBACK = SIM / "ltspice_readback.json"


def readback_diff(cir: str, net: str) -> list:
    """Differences between the committed netlist and the one LTspice wrote from the schematic (empty: one circuit):
    asc_draw.readback_diff, with LTspice's added default diode model and library ignored (IGNORE_DIRECTIVES)."""
    return AD.readback_diff(cir, net, IGNORE_DIRECTIVES)


def ltspice_readback() -> int:
    """Sim image: LTspice writes the netlist of every committed .asc; each is compared with its .cir. Writes READBACK."""
    import hashlib
    import json
    import shutil
    import powerup_sim as P
    P.setup_wine()
    from spicelib.simulators.ltspice_simulator import LTspice
    work = HERE / "build" / "ltspice_readback"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    for f in list(SIM.glob("*.asc")) + list(SIM.glob("seq_*.asy")):
        shutil.copy(f, work / f.name)
    (work / "lp5907.lib").write_text(P.lp5907_text(80.0))
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    rec, version, bad = {}, None, 0
    for key, c in CIRCUITS.items():
        net = Path(LTspice.create_netlist(work / (c["cir"] + ".asc"), timeout=300))
        text = net.read_bytes().decode("utf-8", errors="replace")
        m = re.search(r"Generated by (LTspice[^\n]*?) for", text)
        version = version or (m.group(1) if m else "LTspice")
        cir = (SIM / (c["cir"] + ".cir")).read_text()
        diff = readback_diff(cir, text)
        rec[key] = {"asc": c["cir"] + ".asc", "asc_sha256": sha(SIM / (c["cir"] + ".asc")), "cir_sha256": sha(SIM / (c["cir"] + ".cir")),
                    "elements": len(AD.parse_netlist(cir)[0]), "differences": diff}
        bad += bool(diff)
        print("%-15s %4d elements, %s" % (key, rec[key]["elements"], "same circuit" if not diff else "; ".join(diff[:5])), flush=True)
    READBACK.write_text(json.dumps({"source": "circuits.py --ltspice (LTspice -netlist through spicelib, in the fmcw3-sim image)",
                                    "ltspice": version, "circuits": rec}, indent=1, sort_keys=True) + "\n")
    print("wrote", READBACK.relative_to(ROOT))
    return 1 if bad else 0


# ---- files ------------------------------------------------------------------------------------------------------------
def files_of(key: str) -> dict:
    """{file name: text} one circuit writes: <cir>.cir, <cir>.asc and the seq_*.asy it uses."""
    base = CIRCUITS[key]["cir"]
    cir = cir_text(key)
    asc, syms = asc_and_symbols(key, cir)
    return {base + ".cir": cir, base + ".asc": asc, **syms}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    check = "--check" in argv
    if "--ltspice" in argv:
        return ltspice_readback()
    if "--lib" in argv:
        # the TI LP5907-3.0 model the board netlists include (`.include lp5907.lib`), written beside the .asc so LTspice can
        # open them; generated from datasheets/files/ti/snvmap8.zip (tools/fetch_sources.py), gitignored, not committed
        import powerup_sim as P
        p = SIM / "lp5907.lib"
        p.write_text(P.lp5907_text(80.0))
        print("wrote", p.relative_to(ROOT), "(gitignored; the vendor's model with its ttrn = 80 us)")
        return 0
    ok = True
    for key in CIRCUITS:
        for fn, text in files_of(key).items():
            p = SIM / fn
            if check:
                if not p.exists() or p.read_text() != text:
                    print(f"{p.relative_to(ROOT)} is stale")
                    ok = False
            else:
                p.write_text(text)
                print("wrote", p.relative_to(ROOT))
    if check:
        print("circuits: check ok" if ok else "circuits: stale")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
