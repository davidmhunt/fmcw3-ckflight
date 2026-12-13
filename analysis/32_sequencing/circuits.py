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

The schematics have one symbol per element and no wires: every pin carries a net label (a FLAG), so the connections are the
names, and the drawing groups the parts by the comment lines of the netlist (the rail or block each stands for). The
`.subckt` models (BUCK, LD39, LD39ADJ, TPS7A49, TPS3808) sit on the sheet as SPICE directives, as the library lines. Symbols:
the stock res, cap, ind and voltage of LTspice (pin offsets as in analysis/33_rf_chain/passives_asc.py) and, for the other
elements, seq_*.asy files written next to the schematics (pins on the left and right edge, 32 units apart).

Two readers show that each pair is one circuit. `read_asc` below recovers the netlist from the geometry the way LTspice does
(pins and wire ends that share a point, a FLAG names the net), and the test compares that with the .cir. `--ltspice` (in the
sim image) has LTspice itself write the netlist of every .asc (`LTspice -netlist`, through spicelib) and compares it with the
.cir element by element, node by node and value by value; the result, with the sha256 of the files it read, is
sim/ltspice_readback.json, which the test checks against the committed files (ana-02 audit A9: until 2026-12-09 only the
Python re-reader had been run, whatever the step-7 note of the Log said). LTspice writes `X§` plus the schematic's instance
name for a subcircuit, `µ` for `u` and a `;§pnba` pin comment after an X line; those are normalised before the comparison.
Open one with `./run --sim-gui ltspice analysis/32_sequencing/sim/powerup_case.asc`.

    ./run python3 analysis/32_sequencing/circuits.py [--check]     write (or check) sim/*.cir, *.asc and seq_*.asy
    ./run --native python3 analysis/32_sequencing/circuits.py --lib     lp5907.lib beside the board schematics (gitignored)
    ./run --sim-batch python3 analysis/32_sequencing/circuits.py --ltspice   LTspice writes each netlist -> sim/ltspice_readback.json
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SIM = HERE / "sim"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "analysis" / "33_rf_chain"))
import passives_asc as PA  # noqa: E402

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


# ---- reading a netlist ------------------------------------------------------------------------------------------------
NODES = {"R": 2, "C": 2, "L": 2, "V": 2, "B": 2, "D": 2, "E": 4, "S": 4}


def norm(s: str) -> str:
    return " ".join(s.split())


def split_cir(text: str):
    """(groups, directives): groups = [(comment, [element])] in file order, element = (name, kind, nodes, value);
    directives = the dot commands and each .subckt block as one string with newlines."""
    groups, directives = [("", [])], []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        i += 1
        if not ln.strip():
            continue
        if ln.startswith("*"):
            if groups[-1][1]:
                groups.append((ln[1:].strip(), []))
            else:
                groups[-1] = ((groups[-1][0] + " | " if groups[-1][0] else "") + ln[1:].strip(), [])
            continue
        if ln.lower().startswith(".subckt"):
            block = [ln]
            while True:
                nxt = lines[i].rstrip()
                i += 1
                block.append(nxt)
                if nxt.lower().startswith(".ends"):
                    break
            directives.append("\n".join(block))
            continue
        if ln.startswith("."):
            if ln.lower() != ".end":
                directives.append(ln)
            continue
        t = ln.split()
        kind = t[0][0].upper()
        if kind == "X":
            if "PARAMS:" in t:
                k = t.index("PARAMS:")
                nodes, value = t[1:k - 1], " ".join(t[k - 1:])
            else:
                nodes, value = t[1:-1], t[-1]
        elif kind in NODES:
            n = NODES[kind]
            nodes, value = t[1:1 + n], " ".join(t[1 + n:])
        else:
            raise ValueError("element kind not drawn: " + ln)
        groups[-1][1].append((t[0], kind, tuple(nodes), norm(value)))
    return [g for g in groups if g[1] or g[0]], directives


def cir_elements(text: str) -> dict:
    groups, directives = split_cir(text)
    els = {}
    for _, items in groups:
        for name, kind, nodes, value in items:
            assert name not in els, "duplicate element " + name
            els[name] = (kind, tuple(nodes), value)
    return els, directives


# ---- the symbols ------------------------------------------------------------------------------------------------------
SEQ_W = 128


def seq_symbol(kind: str, n: int, model: str | None) -> str:
    """Name of the custom symbol for an element: seq_B, seq_D, seq_S, seq_E, seq_X_<model>."""
    return {"B": "seq_B", "D": "seq_D", "S": "seq_S", "E": "seq_E"}.get(kind) or "seq_X_" + model


def seq_pins(n: int):
    """Pin positions, in SpiceOrder: the first half on the left edge, the rest on the right edge (32 units apart)."""
    nl = (n + 1) // 2
    return [(0, 16 + 32 * i) for i in range(nl)] + [(SEQ_W, 16 + 32 * j) for j in range(n - nl)]


def asy_text(kind: str, names: list, model: str | None) -> str:
    n = len(names)
    h = 32 * ((n + 1) // 2)
    out = ["Version 4", "SymbolType CELL", "RECTANGLE Normal 0 0 %d %d" % (SEQ_W, h),
           "WINDOW 0 %d -8 Bottom 2" % (SEQ_W // 2), "WINDOW 3 %d %d Top 2" % (SEQ_W // 2, h + 8),
           "SYMATTR Prefix " + kind, "SYMATTR Value " + (model or {"B": "V=0", "D": "D", "S": "SW", "E": "1"}[kind])]
    for i, ((x, y), nm) in enumerate(zip(seq_pins(n), names), 1):
        out += ["PIN %d %d NONE 0" % (x, y), "PINATTR PinName " + nm, "PINATTR SpiceOrder %d" % i]
    return "\n".join(out) + "\n"


PIN_NAMES = {"B": ["p", "n"], "D": ["A", "K"], "S": ["p", "n", "cp", "cn"], "E": ["p", "n", "cp", "cn"]}


def subckt_pins(directives: list) -> dict:
    """model -> pin names, from the .subckt lines of a netlist."""
    out = {}
    for d in directives:
        if d.lower().startswith(".subckt"):
            t = d.splitlines()[0].split()
            ports = []
            for w in t[2:]:
                if w.lower().startswith("params"):
                    break
                ports.append(w)
            out[t[1]] = ports
    return out


def symbol_of(name: str, kind: str, nodes: tuple, value: str, models: dict):
    """(symbol, pin names, model) of an element."""
    if kind in PA.SYM:
        return PA.SYM[kind][0], None, None
    if kind == "X":
        model = value.split()[0]
        pins = models.get(model) or ["p%d" % (i + 1) for i in range(len(nodes))]
        assert len(pins) == len(nodes), (name, model)
        return "seq_X_" + model, pins, model
    return seq_symbol(kind, len(nodes), None), PIN_NAMES[kind], None


# ---- the schematic ----------------------------------------------------------------------------------------------------
CELL_W, ROW_H, PER_ROW, X0, Y0 = 320, 224, 8, 64, 96


def asc_and_symbols(text: str):
    """(asc text, {file name: asy text}) for a netlist text."""
    groups, directives = split_cir(text)
    models = subckt_pins(directives)
    out_syms, files = [], {}
    wires, flags, texts = [], [], []
    y = Y0
    for comment, items in groups:
        if comment:
            texts.append((X0 - 32, y - 48, ";" + comment.replace("\\", "/")))
        for k, (name, kind, nodes, value) in enumerate(items):
            col, row = k % PER_ROW, k // PER_ROW
            x, yy = X0 + col * CELL_W, y + row * ROW_H
            sym, pins, model = symbol_of(name, kind, nodes, value, models)
            if kind in PA.SYM:
                _, a, b = PA.SYM[kind]
                pos = [(x + a[0], yy + a[1]), (x + b[0], yy + b[1])]
                out_syms.append((sym, (x, yy), "R0", name, value))
            else:
                if sym not in files:
                    files[sym + ".asy"] = asy_text(kind, pins, model)
                pos = [(x + px, yy + py) for px, py in seq_pins(len(nodes))]
                # LTspice names a subcircuit instance "X" + InstName and writes X§XU23 for an InstName that already starts
                # with X (read back from LTspice's own netlist), so the schematic carries the name without its X
                out_syms.append((sym, (x, yy), "R0", name[1:] if kind == "X" else name, value))
            for (px, py), net in zip(pos, nodes):
                flags.append((px, py, net))
        y += ROW_H * max(1, math.ceil(len(items) / PER_ROW)) + 64
    # the directives (subcircuits, models, libraries, options, .tran) in a column to the right
    dx = X0 + PER_ROW * CELL_W + 64
    dy = Y0
    for d in directives:
        texts.append((dx, dy, "!" + d.replace("\n", "\\n")))
        dy += 24 * (d.count("\n") + 1) + 24
    height = max(y, dy) + 64
    out = ["Version 4", "SHEET 1 %d %d" % (dx + 1400, height)]
    out += ["WIRE %d %d %d %d" % w for w in wires]
    out += ["FLAG %d %d %s" % f for f in flags]
    for sym, org, rot, name, value in out_syms:
        out += ["SYMBOL %s %d %d %s" % (sym, org[0], org[1], rot), "SYMATTR InstName " + name, "SYMATTR Value " + value]
    for x, yy, t in texts:
        out.append("TEXT %d %d Left 2 %s" % (x, yy, t))
    return "\n".join(out) + "\n", files


def read_asy(text: str):
    """Pin positions in SpiceOrder from an .asy file."""
    pos, cur = {}, None
    for ln in text.splitlines():
        t = ln.split()
        if t and t[0] == "PIN":
            cur = (int(t[1]), int(t[2]))
        elif t and t[0] == "PINATTR" and t[1] == "SpiceOrder":
            pos[int(t[2])] = cur
    return [pos[i] for i in sorted(pos)]


def read_asc(text: str, symbols: dict):
    """The netlist elements and directives an .asc describes, from its geometry: {name: (kind, nodes, value)}, [directive].
    Nets are the points joined by wires and shared pins; a FLAG names its net ('0' is ground). `symbols` maps a custom
    symbol name to its .asy text."""
    parent = {}

    def find(p):
        parent.setdefault(p, p)
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    syms, cur, flags, directives = [], None, [], []
    for line in text.splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "WIRE":
            parent[find((int(t[1]), int(t[2])))] = find((int(t[3]), int(t[4])))
        elif t[0] == "FLAG":
            flags.append(((int(t[1]), int(t[2])), t[3]))
            find((int(t[1]), int(t[2])))
        elif t[0] == "SYMBOL":
            cur = {"sym": t[1], "org": (int(t[2]), int(t[3])), "rot": t[4]}
            syms.append(cur)
        elif t[0] == "SYMATTR" and cur is not None:
            if t[1] == "InstName":
                cur["name"] = t[2]
            elif t[1] == "Value":
                cur["value"] = " ".join(t[2:])
        elif t[0] == "TEXT":
            body = line.split(None, 5)
            if len(body) > 5 and body[5].startswith("!"):
                directives.extend(body[5][1:].split("\\n"))
    pins = []
    for s in syms:
        if s["sym"] in PA.SYM_KIND:
            kind = PA.SYM_KIND[s["sym"]]
            _, a, b = PA.SYM[kind]
            offs = [a, b]
        else:
            offs = read_asy(symbols[s["sym"]])
            kind = "X" if s["sym"].startswith("seq_X_") else s["name"][0].upper()
            if kind == "X":
                s["name"] = "X" + s["name"]            # LTspice's netlist name of a subcircuit instance
        pp = [(s["org"][0] + PA.ROT[s["rot"]](*o)[0], s["org"][1] + PA.ROT[s["rot"]](*o)[1]) for o in offs]
        pins.append((s, kind, pp))
        for p in pp:
            find(p)
    names = {}
    for p, n in flags:
        names.setdefault(find(p), set()).add(n)
    for ns in names.values():
        if len(ns) > 1:
            raise ValueError("net with two names: %s" % sorted(ns))
    els = {}
    for s, kind, pp in pins:
        nodes = []
        for p in pp:
            r = find(p)
            if r not in names:
                raise ValueError("%s: pin at %s has no net label" % (s["name"], p))
            nodes.append(next(iter(names[r])))
        els[s["name"]] = (kind, tuple(nodes), norm(s["value"]))
    # directives: the .subckt blocks were written as one text; rejoin them as in the netlist
    joined, block = [], None
    for d in directives:
        if d.lower().startswith(".subckt"):
            block = [d]
        elif block is not None:
            block.append(d)
            if d.lower().startswith(".ends"):
                joined.append("\n".join(block))
                block = None
        else:
            joined.append(d)
    return els, joined


def same_circuit(cir: str, asc: str, symbols: dict):
    """List of differences between a netlist and the schematic read back (empty: one circuit). R, C and L have no polarity
    here (their two nodes are compared as a pair); every other element is compared node by node."""
    a, da = cir_elements(cir)
    b, db = read_asc(asc, symbols)
    bad = []
    for n in sorted(set(a) | set(b)):
        if n not in a or n not in b:
            bad.append("%s only in the %s" % (n, "netlist" if n in a else "schematic"))
            continue
        (ka, na, va), (kb, nb, vb) = a[n], b[n]
        if ka != kb:
            bad.append("%s: kind %s against %s" % (n, ka, kb))
        elif (sorted(na) if ka in "RCL" else na) != (sorted(nb) if kb in "RCL" else nb):
            bad.append("%s: nodes %s against %s" % (n, na, nb))
        elif va != vb:
            bad.append("%s: value %r against %r" % (n, va, vb))
    # the dot commands: same lines (a model written twice stays twice); order is not significant
    if sorted(norm(d) if "\n" not in d else d for d in da) != sorted(norm(d) if "\n" not in d else d for d in db):
        bad.append("directives differ")
    return bad


# ---- LTspice reading the schematics back ------------------------------------------------------------------------------
READBACK = SIM / "ltspice_readback.json"


def ltspice_net_norm(text: str) -> str:
    """A netlist LTspice wrote from one of the schematics, in the form the generator writes: the two header comments and
    `.backanno` dropped, `X§<name>` -> `X<name>`, the `;§pnba` pin comment cut, `µ` -> `u`."""
    out = []
    for ln in text.replace("\r", "").splitlines():
        s = ln.strip()
        if s.lower() == ".backanno" or (s.startswith("*") and (s.startswith("* Generated by LTspice") or s.lower().endswith(".asc"))):
            continue
        if ";§" in ln:
            ln = ln.split(";§", 1)[0].rstrip()
        if ln.startswith("X§"):
            ln = "X" + ln[2:]
        out.append(ln.replace("µ", "u"))
    return "\n".join(out) + "\n"


def readback_diff(cir: str, net: str) -> list:
    """Differences between the committed netlist and the one LTspice wrote from the schematic (empty: one circuit). R, C and L
    are compared as an unordered pair of nodes, every other element node by node; values as text after normalising."""
    a, da = cir_elements(cir)
    b, db = cir_elements(ltspice_net_norm(net))
    # for a diode symbol LTspice adds its default model and library (`.model D D`, `.lib ...standard.dio`); they define a
    # model named D only, so they are dropped when no diode of the netlist uses a model of that name
    if not any(k == "D" and v.split()[0] == "D" for k, _, v in b.values()):
        db = [d for d in db if norm(d) != ".model D D" and not (d.lower().startswith(".lib ") and d.lower().endswith("standard.dio"))]
    bad = []
    for n in sorted(set(a) | set(b)):
        if n not in a or n not in b:
            bad.append("%s only in the %s" % (n, "netlist" if n in a else "LTspice netlist"))
            continue
        (ka, na, va), (kb, nb, vb) = a[n], b[n]
        if ka != kb:
            bad.append("%s: kind %s against %s" % (n, ka, kb))
        elif (sorted(na) if ka in "RCL" else na) != (sorted(nb) if kb in "RCL" else nb):
            bad.append("%s: nodes %s against %s" % (n, na, nb))
        elif va != vb:
            bad.append("%s: value %r against %r" % (n, va, vb))
    if sorted(norm(d) if "\n" not in d else d for d in da) != sorted(norm(d) if "\n" not in d else d for d in db):
        bad.append("directives differ")
    return bad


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
                    "elements": len(cir_elements(cir)[0]), "differences": diff}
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
    asc, syms = asc_and_symbols(cir)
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
