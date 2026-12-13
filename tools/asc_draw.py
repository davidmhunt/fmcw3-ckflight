"""Draw an LTspice schematic (.asc) of a circuit the way an engineer would, and check that it is the netlist's circuit.

    ./run --native python3 tools/asc_draw.py --check FILE.asc FILE.net     the .asc read back here equals the netlist
    ./run --sim-batch python3 tools/asc_draw.py --readback FILE.asc FILE.net [--ignore-directive REGEX ...]
                                                                          LTspice writes the netlist of the .asc (-netlist)
    ./run python3 tools/asc_draw.py --png FILE.asc [-o OUT.png]          a picture of the drawing (matplotlib), default
                                                                          analysis/NN/build/<stem>.png
    ./run --native python3 tools/asc_draw.py --stats FILE.asc            counts of SYMBOL, WIRE and FLAG lines, layout problems

One description, two files. A generator keeps writing its netlist as before and describes the drawing with `Drawing`:

    D = Drawing(elements, title="...", source="sheets: /opamp_amp/", refs=["R28", ...], directives=[".ac dec 100 1k 100Meg"],
                labels=("pinp", "pinn"))
    r = D.row("P leg: mixer output to the ADC pin")
    r.start("sp"); r.shunt("VSP")            # a source hanging from the start node to its other net
    r.series("RINTP"); r.shunt("R54", up=True); r.series("R57")
    r.block("XU45B", inp="IN-", out="OUT", feedback=("R30", "C34"))
    r.series("R97"); r.shunt("C163", "C164")
    asc = D.asc()                            # raises if a part is missing, overlaps, a wire crosses, or the circuit differs

`elements` is a list of dicts (name, kind, nodes, value[, symbol, members, each]) in netlist order (kind is the SPICE letter;
`symbol` names the LTspice symbol of a subcircuit, e.g. r"OpAmps\\LT6231", or a custom .asy given in `symbols={name: text}`;
`members` / `each` mark a part lumped from several board parts: the drawing writes "C77..C84, 8 x 100n" beside it).
`elements_from_netlist(text)` makes that list from netlist text, for a generator that only has the text.

What the drawing is: every row is a left-to-right signal path; `series` parts sit on it joined by real WIRE segments, `shunt`
parts hang below it (or above with up=True) with the far pin flagged (ground symbol for 0, the net name otherwise), `block` puts
a multi-pin part (op-amp, regulator block, E/G source) inline from its input pin to its output pin, its other pins on short
stubs with a label, and its feedback parts above it from the input node to the output node; `series(name, across=(...))`
draws parts between the same two nets above a series part (a capacitor across a divider resistor). An inline `.subckt` block
is one directive (parse_netlist, read_asc), written as one TEXT with its lines joined by \\n. Net labels are placed only where
the drawing needs them: ground, a net that appears in more than one wired group (supplies, a cross-leg part, a feedback
return drawn elsewhere) and the nets named in `labels` (the probe points the runbook names). Values are written in
engineering form (5.02991e-05 -> 50.2991u, all six significant digits kept, so the drawing is the same circuit). A text block
gives the title, the source sheets, the list of board reference designators, any notes and the directives (visible).

`D.asc()` checks itself before it returns: every element placed once, no two parts overlap, no wire runs through a part, no
two wires cross or overlap, and `read_asc` of the text gives the netlist's circuit under `same_circuit`. The reader resolves
nets the way LTspice does (pins and wire ends at one point are one net, a point on a wire joins it, a FLAG names a net); a net
with no label gets an automatic name ("?3"), and `same_circuit` matches those by topology (a one-to-one map of the unnamed nets
that makes every element agree; named nets must agree by name). The LTspice read-back (`--readback`, sim image) compares
LTspice's own netlist of the .asc with the netlist the same way.

Adopting it in the other generators (each keeps its netlist text and its .asc file names; only the drawing changes):
  31 survey_spice.py: keep `cir_text`; replace `asc_and_symbols` by a Drawing built from the same rows: ("N", net) ->
     r.start(net), ("H", name) -> r.series(name), ("S", chains) -> r.shunt(*[tuple(ch) for ch in chains]). Keep the sv_B /
     sv_X_<model> symbols: pass their .asy text as `symbols=` and set element["symbol"]; write D.symbol_files() beside the
     .asc. Replace `read_asc`/`same_circuit` in tests/test_survey_circuits.py by asc_draw.read_asc / same_circuit and
     survey_ltspice.py's comparison by asc_draw.readback_diff. hotplug_circuit.py the same way (2 rows).
  32 circuits.py: keep `cir_text`; for each CIRCUITS entry build the element list with elements_from_netlist(cir) (E/S/D/B and
     the regulator subcircuits become `block`s with their seq_X_<model>.asy symbols in `symbols=`), and describe one row per
     rail: source -> regulator block (inp = VIN pin, out = VOUT pin, EN/GND on stubs) -> output caps as shunts -> the load.
     powerup_case: one row per rail, the supervisors and the LTC2292 pins as blocks on their rails. Replace `read_asc` /
     `same_circuit` / `readback_diff` by the asc_draw ones (the readback JSON keeps its shape; ignore LTspice's added
     ".model D D" / standard.dio with ignore_directives).
  33 passives_asc.py: keep the bench descriptions; each bench is a row (source -> series parts -> the load as a shunt);
     replace parse_asc in tests/test_passives.py and tools/pictures.py by read_asc; LTspice's committed passives_from_asc.net
     is compared with readback_diff.
  35 paths.py / loadstep.py: keep `elements` and `netlist_text`; per path a row: the regulator as an E FREQ block (draw it
     with a 2-pin custom symbol of Prefix E and the FREQ table as its Value instead of a directive, or keep it a directive
     and start the row at its output net), then each bead (series) and its caps (shunts), lumped caps as one element with
     members=["C77", ..., "C84"], each="100n". Replace parse_asc in tests/test_supply_noise.py (lines 264, 709) by
     read_asc + same_circuit.
Then run the generator's --check, its tests, and `./run --sim-batch python3 tools/asc_draw.py --readback` on each .asc.
"""
from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ---- LTspice's stock symbols (LTspice 24 lib/sym, in the fmcw3-sim image): pins in SpiceOrder, shapes for the picture -------
STOCK_ASY = {
    "res": """SymbolType CELL
LINE Normal 16 88 16 96
LINE Normal 0 80 16 88
LINE Normal 32 64 0 80
LINE Normal 0 48 32 64
LINE Normal 32 32 0 48
LINE Normal 16 16 16 24
LINE Normal 16 24 32 32
SYMATTR Value R
SYMATTR Prefix R
PIN 16 16 NONE 0
PINATTR SpiceOrder 1
PIN 16 96 NONE 0
PINATTR SpiceOrder 2""",
    "cap": """SymbolType CELL
LINE Normal 16 36 16 64
LINE Normal 16 28 16 0
LINE Normal 0 28 32 28
LINE Normal 0 36 32 36
SYMATTR Value C
SYMATTR Prefix C
PIN 16 0 NONE 0
PINATTR SpiceOrder 1
PIN 16 64 NONE 0
PINATTR SpiceOrder 2""",
    "ind": """SymbolType CELL
ARC Normal 0 40 32 72 4 68 4 44
ARC Normal 0 64 32 96 16 96 4 68
ARC Normal 0 16 32 48 4 44 16 16
SYMATTR Value L
SYMATTR Prefix L
PIN 16 16 NONE 0
PINATTR SpiceOrder 1
PIN 16 96 NONE 0
PINATTR SpiceOrder 2""",
    "voltage": """SymbolType CELL
LINE Normal -8 36 8 36
LINE Normal -8 76 8 76
LINE Normal 0 28 0 44
LINE Normal 0 96 0 88
LINE Normal 0 16 0 24
CIRCLE Normal -32 24 32 88
SYMATTR Value V
SYMATTR Prefix V
PIN 0 16 NONE 0
PINATTR SpiceOrder 1
PIN 0 96 NONE 0
PINATTR SpiceOrder 2""",
    "current": """SymbolType CELL
LINE Normal 0 56 4 44
LINE Normal 0 56 -4 44
LINE Normal -4 44 4 44
LINE Normal 0 24 0 44
LINE Normal 0 80 0 72
LINE Normal 0 0 0 8
CIRCLE Normal -32 8 32 72
SYMATTR Value I
SYMATTR Prefix I
PIN 0 0 NONE 0
PINATTR SpiceOrder 1
PIN 0 80 NONE 0
PINATTR SpiceOrder 2""",
    "bv": """SymbolType CELL
LINE Normal -8 36 8 36
LINE Normal -8 76 8 76
LINE Normal 0 28 0 44
LINE Normal 0 96 0 88
LINE Normal 0 16 0 24
CIRCLE Normal -32 24 32 88
SYMATTR Value V=F(...)
SYMATTR Prefix B
PIN 0 16 NONE 0
PINATTR SpiceOrder 1
PIN 0 96 NONE 0
PINATTR SpiceOrder 2""",
    "e": """SymbolType CELL
LINE Normal -48 32 -32 32
LINE Normal -48 80 -32 80
LINE Normal 0 16 0 24
LINE Normal 0 96 0 88
CIRCLE Normal -32 24 32 88
SYMATTR Value E
SYMATTR Prefix E
PIN 0 16 NONE 0
PINATTR SpiceOrder 1
PIN 0 96 NONE 0
PINATTR SpiceOrder 2
PIN -48 32 NONE 0
PINATTR SpiceOrder 3
PIN -48 80 NONE 0
PINATTR SpiceOrder 4""",
    "g": """SymbolType CELL
LINE Normal -48 32 -32 32
LINE Normal -48 80 -32 80
LINE Normal 0 16 0 24
LINE Normal 0 96 0 88
CIRCLE Normal -32 24 32 88
SYMATTR Value G
SYMATTR Prefix G
PIN 0 96 NONE 0
PINATTR SpiceOrder 1
PIN 0 16 NONE 0
PINATTR SpiceOrder 2
PIN -48 32 NONE 0
PINATTR SpiceOrder 3
PIN -48 80 NONE 0
PINATTR SpiceOrder 4""",
    r"OpAmps\\LT6231": """SymbolType CELL
LINE Normal -32 -32 32 0
LINE Normal -32 32 32 0
LINE Normal -32 -32 -32 32
LINE Normal -28 -16 -20 -16
LINE Normal -28 16 -20 16
LINE Normal -24 20 -24 12
LINE Normal 0 -32 0 -16
LINE Normal 0 32 0 16
LINE Normal 4 -20 12 -20
LINE Normal 8 -24 8 -16
LINE Normal 4 20 12 20
SYMATTR Value LT6231
SYMATTR Prefix X
SYMATTR SpiceModel LTC2.lib
PIN -32 16 NONE 0
PINATTR PinName IN+
PINATTR SpiceOrder 1
PIN -32 -16 NONE 0
PINATTR PinName IN-
PINATTR SpiceOrder 2
PIN 32 0 NONE 0
PINATTR PinName OUT
PINATTR SpiceOrder 3
PIN 0 -32 NONE 0
PINATTR PinName VCC
PINATTR SpiceOrder 4
PIN 0 32 NONE 0
PINATTR PinName VEE
PINATTR SpiceOrder 5""",
}
KIND_SYMBOL = {"R": "res", "C": "cap", "L": "ind", "V": "voltage", "I": "current", "B": "bv", "E": "e", "G": "g"}
SYMMETRIC = set("RLC")                    # two-terminal parts whose pins may be swapped without changing the circuit
ROT = {"R0": lambda x, y: (x, y), "R90": lambda x, y: (-y, x), "R180": lambda x, y: (-x, -y), "R270": lambda x, y: (y, -x)}
# labels of a horizontal R, L, C: name above, value below (what LTspice writes when a part is rotated in the editor)
HWINDOW = {("res", "R90"): ("WINDOW 0 0 56 VBottom 2", "WINDOW 3 32 56 VTop 2"),
           ("res", "R270"): ("WINDOW 0 32 56 VTop 2", "WINDOW 3 0 56 VBottom 2"),
           ("ind", "R90"): ("WINDOW 0 5 56 VBottom 2", "WINDOW 3 32 56 VTop 2"),
           ("ind", "R270"): ("WINDOW 0 32 56 VTop 2", "WINDOW 3 5 56 VBottom 2"),
           ("cap", "R90"): ("WINDOW 0 0 32 VBottom 2", "WINDOW 3 32 32 VTop 2"),
           ("cap", "R270"): ("WINDOW 0 32 32 VTop 2", "WINDOW 3 0 32 VBottom 2")}
LEAD, COL, STUB, ROW_GAP, TEXT_H = 64, 128, 32, 160, 40


# ---- numbers --------------------------------------------------------------------------------------------------------------
_SUF = {12: "T", 9: "G", 6: "Meg", 3: "k", 0: "", -3: "m", -6: "u", -9: "n", -12: "p", -15: "f"}
_MULT = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "mil": 25.4e-6, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}
_NUM = re.compile(r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(meg|mil|[tgkmunpf])?[a-z]*$", re.I)
_FLOAT = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")


def eng(x: float, digits: int = 6) -> str:
    """Engineering form with an LTspice suffix: 5.02991e-05 -> '50.2991u', 1e6 -> '1Meg', 2.2e-6 -> '2.2u' (`digits` kept)."""
    if x == 0:
        return "0"
    e3 = max(-15, min(12, int(math.floor(math.log10(abs(x)) / 3)) * 3))
    s = "%.*g" % (digits, x / 10.0 ** e3)
    if abs(float(s)) >= 1000 and e3 < 12:
        e3 += 3
        s = "%.*g" % (digits, x / 10.0 ** e3)
    if "e" in s:
        return "%.*g" % (digits, x)
    return s + _SUF[e3]


def spice_float(tok: str):
    """The number a SPICE value token stands for ('2.2u', '1Meg', '49.9', '10k'), or None when it is not a number."""
    m = _NUM.match(tok.replace("µ", "u").strip())
    if not m:
        return None
    return float(m.group(1)) * _MULT.get((m.group(2) or "").lower(), 1.0)


def eng_value(value: str) -> str:
    """A netlist value with every plain number token in engineering form ('5.02991e-05' -> '50.2991u'; 'AC 1.1375' kept)."""
    return " ".join(eng(float(t)) if _FLOAT.match(t) else t for t in value.split())


def values_equal(a: str, b: str) -> bool:
    """Two SPICE values are one value: token by token, numbers equal to 1e-9 relative, words equal ignoring case."""
    ta = [t for t in re.split(r"[\s(),=]+", a.replace("µ", "u")) if t]
    tb = [t for t in re.split(r"[\s(),=]+", b.replace("µ", "u")) if t]
    if len(ta) != len(tb):
        return False
    for x, y in zip(ta, tb):
        fx, fy = spice_float(x), spice_float(y)
        if fx is not None and fy is not None:
            if not math.isclose(fx, fy, rel_tol=1e-9, abs_tol=1e-30):
                return False
        elif x.lower() != y.lower():
            return False
    return True


# ---- symbols --------------------------------------------------------------------------------------------------------------
class Symbol:
    """Pins (SpiceOrder), pin names, prefix, default value, shapes and bounding box of an .asy text."""

    def __init__(self, name: str, asy: str):
        self.name, pins, cur = name, {}, None
        self.names, self.shapes, self.prefix, self.value = {}, [], "X", ""
        for ln in asy.replace("\r", "").splitlines():
            t = ln.split()
            if not t:
                continue
            if t[0] == "PIN":
                cur = (int(t[1]), int(t[2]))
            elif t[0] == "PINATTR" and t[1] == "SpiceOrder":
                pins[int(t[2])] = cur
            elif t[0] == "PINATTR" and t[1] == "PinName":
                self.names[cur] = t[2]
            elif t[0] == "SYMATTR" and t[1] == "Prefix":
                self.prefix = t[2]
            elif t[0] == "SYMATTR" and t[1] == "Value":
                self.value = " ".join(t[2:])
            elif t[0] in ("LINE", "RECTANGLE", "CIRCLE", "ARC"):
                self.shapes.append((t[0], [int(v) for v in t[2:]]))
        self.pins = [pins[i] for i in sorted(pins)]
        self.pin_names = [self.names.get(p, str(i + 1)) for i, p in enumerate(self.pins)]
        xs = [p[0] for p in self.pins] + [v for _, c in self.shapes for v in c[0:4:2]]
        ys = [p[1] for p in self.pins] + [v for _, c in self.shapes for v in c[1:4:2]]
        self.bbox = (min(xs), min(ys), max(xs), max(ys))


_STOCK = {k: Symbol(k, v) for k, v in STOCK_ASY.items()}


def symbol_table(symbols: dict | None = None) -> dict:
    """{name: Symbol} of the stock symbols plus custom ones given as {name: asy text} (name without .asy)."""
    out = dict(_STOCK)
    for k, v in (symbols or {}).items():
        out[k[:-4] if k.endswith(".asy") else k] = v if isinstance(v, Symbol) else Symbol(k, v)
    return out


def _xf(rot, org, p):
    q = ROT[rot](*p)
    return (org[0] + q[0], org[1] + q[1])


def _bbox(sym: Symbol, rot, org):
    x0, y0, x1, y1 = sym.bbox
    pts = [_xf(rot, org, p) for p in ((x0, y0), (x1, y1))]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


# ---- netlists -------------------------------------------------------------------------------------------------------------
def _node_count(kind: str, toks: list) -> int:
    if kind in "RLCVIBDF H".replace(" ", ""):
        return 2
    if kind in "EG":
        return 2 if len(toks) > 3 and (toks[3].upper() in ("FREQ", "VALUE", "TABLE", "LAPLACE", "POLY")
                                       or toks[3].startswith("{")) else 4
    if kind in "SMT":
        return 4
    if kind in "QJ":
        return 3
    if kind == "W":
        return 2
    if kind == "X":
        n = 0
        for t in toks[1:]:
            if "=" in t or t.lower().startswith("params:"):
                break
            n += 1
        return n - 1
    return 2


def join_subckts(lines: list) -> list:
    """Directive lines with each `.subckt` ... `.ends` block joined into one string (lines separated by newlines), the other
    lines as they are. An inline subcircuit is one directive: its lines are not elements of the circuit."""
    out, block = [], None
    for d in lines:
        if block is None and d.lower().startswith(".subckt"):
            block = [d]
        elif block is not None:
            block.append(d)
            if d.lower().startswith(".ends"):
                out.append("\n".join(block))
                block = None
        else:
            out.append(d)
    if block is not None:
        out.append("\n".join(block))
    return out


def parse_netlist(text: str):
    """({name: (kind, nodes, value)}, [directives]) of SPICE netlist text (comments, .end and continuation lines handled; an
    inline .subckt block is one directive, see join_subckts)."""
    lines = []
    for ln in text.replace("\r", "").splitlines():
        s = ln.strip()
        if not s or s.startswith("*") or s.startswith(";"):
            continue
        if s.startswith("+") and lines:
            lines[-1] += " " + s[1:].strip()
        else:
            lines.append(s)
    els, dirs = {}, []
    for s in join_subckts(lines):
        if "\n" in s:
            dirs.append(s)
            continue
        if s.startswith("."):
            if s.lower() not in (".end", ".backanno"):
                dirs.append(s)
            continue
        t = s.split()
        k = t[0][0].upper()
        n = _node_count(k, t)
        els[t[0]] = (k, tuple(t[1:1 + n]), " ".join(t[1 + n:]))
    return els, dirs


def elements_from_netlist(text: str) -> list:
    """The element list Drawing takes, from netlist text."""
    els, _ = parse_netlist(text)
    return [dict(name=n, kind=k, nodes=nodes, value=v) for n, (k, nodes, v) in els.items()]


def element_map(elements) -> dict:
    """{name: (kind, nodes, value)} of a list of element dicts (or a map already)."""
    if isinstance(elements, dict):
        return elements
    return {e["name"]: (e["kind"], tuple(e["nodes"]), e["value"]) for e in elements}


def normalize_ltspice_netlist(text: str) -> str:
    """A netlist LTspice wrote from a schematic in the generator's form: header comments and .backanno dropped, the § LTspice
    puts between a prefix and an instance name removed, the ;§ pin comments cut, µ -> u."""
    out = []
    for ln in text.replace("\r", "").splitlines():
        s = ln.strip()
        if s.lower() == ".backanno" or s.startswith("*"):
            continue
        if ";§" in ln:
            ln = ln.split(";§", 1)[0].rstrip()
        ln = re.sub(r"^([A-Za-z])§", r"\1", ln)
        out.append(ln.replace("µ", "u"))
    return "\n".join(out) + "\n"


# ---- reading a schematic --------------------------------------------------------------------------------------------------
def _on_segment(p, w):
    (x1, y1, x2, y2) = w
    if x1 == x2 == p[0]:
        return min(y1, y2) < p[1] < max(y1, y2)
    if y1 == y2 == p[1]:
        return min(x1, x2) < p[0] < max(x1, x2)
    return False


def _connect(wires, points):
    """Union-find over wire ends and `points`: a wire joins its ends, a point inside a wire joins it (as LTspice does)."""
    parent = {}

    def find(p):
        parent.setdefault(p, p)
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    def union(a, b):
        parent[find(a)] = find(b)

    allp = set(points)
    for w in wires:
        allp |= {(w[0], w[1]), (w[2], w[3])}
        union((w[0], w[1]), (w[2], w[3]))
    for p in allp:
        find(p)
        for w in wires:
            if _on_segment(p, w):
                union(p, (w[0], w[1]))
    return find


def _netlist_name(inst: str, prefix: str) -> str:
    """The element name LTspice writes for an instance: a subcircuit (prefix X) always gets X in front (X§U45B -> XU45B,
    checked by --readback with LTspice 26.1.1); another prefix only when the name does not start with it."""
    if prefix.upper() == "X" or not inst.upper().startswith(prefix.upper()):
        return prefix + inst
    return inst


def _inst_name(name: str, prefix: str) -> str:
    """The InstName to write so that LTspice's netlist names the element `name`."""
    return name[1:] if prefix.upper() == "X" and name.upper().startswith("X") else name


def read_asc_geometry(text: str):
    """(symbols [dict(sym, org, rot, name, value, spiceline)], wires, flags [(x, y, net)], texts [(x, y, text)])."""
    syms, wires, flags, texts, cur = [], [], [], [], None
    for line in text.replace("\r", "").splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "WIRE":
            wires.append(tuple(int(v) for v in t[1:5]))
        elif t[0] == "FLAG":
            flags.append((int(t[1]), int(t[2]), t[3]))
        elif t[0] == "SYMBOL":
            cur = dict(sym=t[1], org=(int(t[2]), int(t[3])), rot=t[4], name=None, value=None, spiceline="")
            syms.append(cur)
        elif t[0] == "SYMATTR" and cur is not None:
            if t[1] == "InstName":
                cur["name"] = t[2]
            elif t[1] == "Value":
                cur["value"] = line.split(None, 2)[2].strip()
            elif t[1] == "SpiceLine":
                cur["spiceline"] = line.split(None, 2)[2].strip()
        elif t[0] == "TEXT":
            body = line.split(None, 5)
            texts.append((int(t[1]), int(t[2]), body[5] if len(body) > 5 else ""))
    return syms, wires, flags, texts


def read_asc(text: str, symbols: dict | None = None):
    """({name: (kind, nodes, value)}, [directives], info) that an .asc describes, from its geometry. Nets with no label are
    named '?1', '?2', ...; info has the counts (symbols, wires, flags) and the unnamed nets. Raises on a net with two names."""
    table = symbol_table(symbols)
    syms, wires, flags, texts = read_asc_geometry(text)
    placed = []
    for s in syms:
        sym = table.get(s["sym"])
        if sym is None:
            raise KeyError("symbol %s is not known: pass its .asy text in symbols=" % s["sym"])
        pins = [_xf(s["rot"], s["org"], p) for p in sym.pins]
        name = _netlist_name(s["name"], sym.prefix)
        value = s["value"] if s["value"] is not None else sym.value
        if s["spiceline"]:
            value = (value + " " + s["spiceline"]).strip()
        placed.append((name, sym.prefix.upper(), pins, value))
    find = _connect(wires, [p for _, _, pp, _ in placed for p in pp] + [(x, y) for x, y, _ in flags])
    names = {}
    for x, y, n in flags:
        names.setdefault(find((x, y)), set()).add(n)
    for ns in names.values():
        if len(ns) > 1:
            raise ValueError("net with two names: %s" % sorted(ns))
    auto, els = {}, {}
    for name, kind, pins, value in placed:
        nodes = []
        for p in pins:
            r = find(p)
            if r in names:
                nodes.append(next(iter(names[r])))
            else:
                auto.setdefault(r, "?%d" % (len(auto) + 1))
                nodes.append(auto[r])
        if name in els:
            raise ValueError("two symbols named %s" % name)
        els[name] = (kind, tuple(nodes), value)
    dirs = [t[1:].strip() for _, _, t in texts if t.startswith("!")]
    dirs = [d for t in dirs for d in t.split("\\n")]
    dirs = join_subckts([d[1:].strip() if d.startswith("!") else d.strip() for d in dirs])
    info = dict(symbols=len(syms), wires=len(wires), flags=len(flags), unnamed=sorted(auto.values()))
    return els, dirs, info


# ---- comparing two circuits -----------------------------------------------------------------------------------------------
def _auto(n: str) -> bool:
    # LTspice names an unlabelled net N001, or P001 for the node inside a shunt chain (seen with LTspice 26.1.1 on the
    # Rc-Cc node of analysis/31_power/sim/sv_buck_u17_loop.asc)
    return n.startswith("?") or re.fullmatch(r"[NP]\d{3,}", n) is not None


def _norm_dir(d: str) -> str:
    return " ".join(d.split()).lower()


def same_circuit(ref, got, ref_directives=None, got_directives=None, ignore_directives=()) -> list:
    """Differences between the reference circuit (`ref`, the netlist) and `got` (an .asc read back, or LTspice's netlist of
    it); empty when they are one circuit. Both are {name: (kind, nodes, value)} or element lists. Every element must be in
    both with the same kind and value (values_equal); named nets of `got` must be the reference's names, and its unnamed
    nets ('?3', LTspice's N001) must map one to one onto reference nets so that every element agrees. R, L, C may have their
    pins either way round. Directives are compared when both lists are given, after dropping those matching any regex in
    `ignore_directives`."""
    a, b = element_map(ref), element_map(got)
    bad = []
    for n in sorted(set(a) ^ set(b)):
        bad.append("%s only in the %s" % (n, "reference" if n in a else "drawing"))
    common = [n for n in a if n in b]
    for n in common:
        (ka, na, va), (kb, nb, vb) = a[n], b[n]
        if ka.upper() != kb.upper():
            bad.append("%s: kind %s against %s" % (n, ka, kb))
        elif len(na) != len(nb):
            bad.append("%s: %d nodes against %d" % (n, len(na), len(nb)))
        elif not values_equal(va, vb):
            bad.append("%s: value %r against %r" % (n, va, vb))
    if bad:
        return bad
    fwd, rev = {}, {}

    def ok(g, r):
        if not _auto(g):
            return g.lower() == r.lower()
        return fwd.get(g, r) == r and rev.get(r, g) == g

    def bind(g, r):
        if _auto(g):
            fwd[g], rev[r] = r, g

    pending = []
    for n in common:
        (ka, na, _), (_, nb, _) = a[n], b[n]
        if ka.upper() in SYMMETRIC and len(na) == 2:
            pending.append(n)
            continue
        for r, g in zip(na, nb):
            if not ok(g, r):
                bad.append("%s: node %s of the drawing is %s in the reference" % (n, g, r))
            else:
                bind(g, r)
    while pending:
        progress, rest = False, []
        for n in pending:
            (r1, r2), (g1, g2) = a[n][1], b[n][1]
            straight, swapped = ok(g1, r1) and ok(g2, r2), ok(g1, r2) and ok(g2, r1)
            known = (not _auto(g1) or g1 in fwd) or (not _auto(g2) or g2 in fwd)
            if not straight and not swapped:
                bad.append("%s: nodes %s against %s" % (n, (g1, g2), (r1, r2)))
                progress = True
            elif known or len(pending) == 1:
                pairs = ((g1, r1), (g2, r2)) if straight else ((g1, r2), (g2, r1))
                for g, r in pairs:
                    bind(g, r)
                progress = True
            else:
                rest.append(n)
        if not progress:                      # no element has a known node: fix the first one straight and go on
            (r1, r2), (g1, g2) = a[rest[0]][1], b[rest[0]][1]
            bind(g1, r1)
            bind(g2, r2)
            rest = rest[1:]
        pending = rest
    if ref_directives is not None and got_directives is not None:
        drop = lambda ds: sorted(_norm_dir(d) for d in ds if not any(re.search(p, d, re.I) for p in ignore_directives))  # noqa: E731
        da, db = drop(ref_directives), drop(got_directives)
        if da != db:
            bad.append("directives differ: %s against %s" % (sorted(set(da) - set(db)), sorted(set(db) - set(da))))
    return bad


def check_files(asc_text: str, net_text: str, symbols=None, ignore_directives=()) -> list:
    """same_circuit of an .asc (read here) and its netlist text."""
    a, da = parse_netlist(net_text)
    b, db, _ = read_asc(asc_text, symbols)
    return same_circuit(a, b, da, db, ignore_directives)


def readback_diff(net_text: str, ltspice_net_text: str, ignore_directives=()) -> list:
    """same_circuit of the committed netlist and the netlist LTspice wrote from the .asc (normalised first)."""
    a, da = parse_netlist(net_text)
    b, db = parse_netlist(normalize_ltspice_netlist(ltspice_net_text))
    return same_circuit(a, b, da, db, ignore_directives)


# ---- layout problems of any .asc ------------------------------------------------------------------------------------------
def layout_problems(text: str, symbols: dict | None = None) -> list:
    """What makes a drawing hard to read or ambiguous: two parts overlapping, a wire through a part, two wires crossing or
    lying on each other, a wire that is not horizontal or vertical."""
    table = symbol_table(symbols)
    syms, wires, _, _ = read_asc_geometry(text)
    boxes = [(s["name"], _bbox(table[s["sym"]], s["rot"], s["org"])) for s in syms]
    bad = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            (n1, a), (n2, b) = boxes[i], boxes[j]
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                bad.append("%s overlaps %s" % (n1, n2))
    for w in wires:
        x1, y1, x2, y2 = w
        if x1 != x2 and y1 != y2:
            bad.append("wire %s is not orthogonal" % (w,))
            continue
        for n, (bx0, by0, bx1, by1) in boxes:
            if y1 == y2 and by0 < y1 < by1 and max(min(x1, x2), bx0) < min(max(x1, x2), bx1):
                bad.append("wire %s runs through %s" % (w, n))
            if x1 == x2 and bx0 < x1 < bx1 and max(min(y1, y2), by0) < min(max(y1, y2), by1):
                bad.append("wire %s runs through %s" % (w, n))
    for i in range(len(wires)):
        for j in range(i + 1, len(wires)):
            a, b = wires[i], wires[j]
            ha, hb = a[1] == a[3], b[1] == b[3]
            if ha != hb:
                h, v = (a, b) if ha else (b, a)
                if min(h[0], h[2]) < v[0] < max(h[0], h[2]) and min(v[1], v[3]) < h[1] < max(v[1], v[3]):
                    bad.append("wires %s and %s cross" % (a, b))
            elif ha and a[1] == b[1]:
                if max(min(a[0], a[2]), min(b[0], b[2])) < min(max(a[0], a[2]), max(b[0], b[2])):
                    bad.append("wires %s and %s overlap" % (a, b))
            elif not ha and a[0] == b[0]:
                if max(min(a[1], a[3]), min(b[1], b[3])) < min(max(a[1], a[3]), max(b[1], b[3])):
                    bad.append("wires %s and %s overlap" % (a, b))
    return bad


# ---- drawing --------------------------------------------------------------------------------------------------------------
def refs_text(members) -> str:
    """'C77..C84' for consecutive refdes of one prefix, else a comma list."""
    parsed = [re.fullmatch(r"([A-Za-z]+)(\d+)", m) for m in members]
    if all(parsed) and len({p.group(1) for p in parsed}) == 1:
        nums = [int(p.group(2)) for p in parsed]
        if len(nums) > 2 and sorted(nums) == list(range(min(nums), max(nums) + 1)):
            return "%s%d..%s%d" % (parsed[0].group(1), min(nums), parsed[0].group(1), max(nums))
    return ",".join(members)


class _Row:
    def __init__(self, drawing, label):
        self.d, self.label = drawing, label
        self.x, self.y, self.net, self.started = 0, 0, None, False
        self.wires, self.parts, self.terms, self.nodes, self.texts = [], [], [], [], []

    # -- primitives
    def _wire(self, a, b):
        if a != b:
            self.wires.append((a[0], a[1], b[0], b[1]))

    def _place(self, name, rot, org):
        e, sym = self.d._take(name)
        pins = [_xf(rot, org, p) for p in sym.pins]
        self.parts.append(dict(name=name, el=e, sym=sym, rot=rot, org=org, pins=pins))
        if e.get("members"):
            bx = _bbox(sym, rot, org)
            note = "; " + refs_text(e["members"]) + (", %d x %s" % (len(e["members"]), e["each"]) if e.get("each") else "")
            self.texts.append((bx[2] + 8, bx[3] + 8, note))
        return e, sym, pins

    def _two_pin(self, name, net, direction, at):
        """Place a part so that its pin on `net` (one of its first two pins) is at `at` and the other of the two lies in
        `direction` (dx, dy). Extra pins (E/G controls) go on stubs. Returns (other pin point, other net)."""
        e, sym = self.d._peek(name)
        nodes = list(e["nodes"])
        if net not in nodes[:2]:
            raise ValueError("%s: neither of its first two nodes %s is the current node %s" % (name, nodes[:2], net))
        i = nodes[:2].index(net)
        j = 1 - i
        for rot in ("R0", "R90", "R180", "R270"):
            pi, pj = ROT[rot](*sym.pins[i]), ROT[rot](*sym.pins[j])
            dx, dy = pj[0] - pi[0], pj[1] - pi[1]
            if (dx * direction[0] > 0 or direction[0] == 0 and dx == 0) and (dy * direction[1] > 0 or direction[1] == 0 and dy == 0):
                break
        else:
            raise ValueError("%s: its pins cannot be lined up along %s" % (name, direction))
        org = (at[0] - pi[0], at[1] - pi[1])
        e, sym, pins = self._place(name, rot, org)
        for k in range(2, len(pins)):
            self._stub(pins[k], nodes[k], sym, rot, org)
        return pins[j], nodes[j]

    def _stub(self, p, net, sym, rot, org):
        bx = _bbox(sym, rot, org)
        d = min(((p[0] - bx[0], (-1, 0)), (bx[2] - p[0], (1, 0)), (p[1] - bx[1], (0, -1)), (bx[3] - p[1], (0, 1))))[1]
        q = (p[0] + d[0] * STUB, p[1] + d[1] * STUB)
        self._wire(p, q)
        self.terms.append((q, net))

    def _node(self):
        self.nodes.append(((self.x, self.y), self.net))

    # -- the path
    def start(self, net):
        """Start a segment of the row at `net` (after a gap when the row already has parts)."""
        if self.started:
            self.x += 2 * COL
        self.started, self.net = True, net
        self._node()
        return self

    def _leaves(self, p, sign):
        """A vertical wire already leaves point p upwards (sign -1) or downwards (sign 1)."""
        return any((w[0], w[1]) == p and w[2] == w[0] and (w[3] - w[1]) * sign > 0 or
                   (w[2], w[3]) == p and w[2] == w[0] and (w[1] - w[3]) * sign > 0 for w in self.wires)

    def _over(self, tin, tout, n_in, n_out, parts, base):
        """Two-terminal `parts` between nets n_in and n_out drawn above the path, one level each from `base` up, joined by
        vertical wires at x = tin[0] and x = tout[0] (the feedback of a block, the parts across a series part)."""
        lv_prev = (tin[1], tout[1])
        for k, f in enumerate(parts):
            lvl = base - 16 - 96 * k
            fe, fsym = self.d._peek(f)
            if set(fe["nodes"][:2]) != {n_in, n_out}:
                raise ValueError("%s is not between %s and %s" % (f, n_in, n_out))
            self._wire((tin[0], lv_prev[0]), (tin[0], lvl))
            self._wire((tout[0], lv_prev[1]), (tout[0], lvl))
            w = abs(fsym.pins[1][1] - fsym.pins[0][1]) or abs(fsym.pins[1][0] - fsym.pins[0][0])
            a = (tin[0] + (tout[0] - tin[0] - w) // 32 * 16, lvl)
            self._wire((tin[0], lvl), a)
            p, _ = self._two_pin(f, n_in, (1, 0), a)
            self._wire(p, (tout[0], lvl))
            lv_prev = (lvl, lvl)

    def series(self, name, across=()):
        """A two-terminal part on the path, from the current node to its other node, with wires on both sides. `across`:
        two-terminal parts between the same two nets (a capacitor across a divider resistor), drawn above it, one level each."""
        if across and self._leaves((self.x, self.y), -1):
            self._wire((self.x, self.y), (self.x + COL // 2, self.y))     # a wire already goes up here: step aside
            self.x += COL // 2
            self._node()
        tin, n_in = (self.x, self.y), self.net
        a = (self.x + LEAD, self.y)
        self._wire((self.x, self.y), a)
        n0 = len(self.parts)
        p, net = self._two_pin(name, self.net, (1, 0), a)
        self.x = p[0] + LEAD
        self._wire(p, (self.x, self.y))
        self.net = net
        if across:
            top = _bbox(self.parts[n0]["sym"], self.parts[n0]["rot"], self.parts[n0]["org"])[1] - 48
            self._over(tin, (self.x, self.y), n_in, net, across, top)
        self._node()
        return self

    def shunt(self, *items, up=False):
        """Parts hanging from the current node, one column each, joined by wires along the path. An item is a name or a
        tuple of names (a chain). The far pin of each column is labelled with its net (ground symbol for 0)."""
        sign = -1 if up else 1
        here = (self.x, self.y)
        if any((w[0], w[1]) == here and w[2] == w[0] and (w[3] - w[1]) * sign > 0 or
               (w[2], w[3]) == here and w[2] == w[0] and (w[1] - w[3]) * sign > 0 for w in self.wires):
            self._wire(here, (self.x + COL // 2, self.y))       # a wire already leaves this node that way (a feedback return)
            self.x += COL // 2
            self._node()
        for k, it in enumerate(items):
            if k:
                self._wire((self.x, self.y), (self.x + COL, self.y))
                self.x += COL
                self._node()
            pos, net = (self.x, self.y), self.net
            for name in (it if isinstance(it, (tuple, list)) else (it,)):
                pos, net = self._two_pin(name, net, (0, -1 if up else 1), pos)
                self.nodes.append((pos, net))
            self.terms.append((pos, net))
        return self

    def block(self, name, inp, out, feedback=()):
        """A multi-pin part inline: the path enters pin `inp` and leaves from pin `out` (pin names or 0-based SpiceOrder
        indices); its other pins go on short stubs with labels. `feedback` parts (two-terminal, between the nets of `inp` and
        `out`) are drawn above it, one level each, from the input node to the output node."""
        e, sym = self.d._peek(name)
        idx = lambda p: p if isinstance(p, int) else sym.pin_names.index(p)  # noqa: E731
        i, o = idx(inp), idx(out)
        nodes = list(e["nodes"])
        if nodes[i] != self.net:
            raise ValueError("%s: pin %s is on %s, the current node is %s" % (name, inp, nodes[i], self.net))
        lead = 3 * LEAD // 2 if feedback else LEAD
        tin = (self.x, self.y)
        pi = (self.x + lead, self.y)
        org = (pi[0] - sym.pins[i][0], pi[1] - sym.pins[i][1])
        e, sym, pins = self._place(name, "R0", org)
        if pins[o][0] <= pins[i][0]:
            raise ValueError("%s: output pin is not right of the input pin" % name)
        self._wire(tin, pi)
        tout = (pins[o][0] + lead, pins[o][1])
        self._wire(pins[o], tout)
        n_terms = len(self.terms)
        for k, p in enumerate(pins):
            if k not in (i, o):
                self._stub(p, nodes[k], sym, "R0", org)
        top = min([_bbox(sym, "R0", org)[1]] + [q[1] for q, _ in self.terms[n_terms:]]) - 64
        lv_prev = (tin[1], tout[1])
        for k, f in enumerate(feedback):
            lvl = top - 16 - 96 * k
            fe, _ = self.d._peek(f)
            if set(fe["nodes"][:2]) != {nodes[i], nodes[o]}:
                raise ValueError("%s: feedback part %s is not between %s and %s" % (name, f, nodes[i], nodes[o]))
            self._wire((tin[0], lv_prev[0]), (tin[0], lvl))
            self._wire((tout[0], lv_prev[1]), (tout[0], lvl))
            _, fsym = self.d._peek(f)
            w = abs(fsym.pins[1][1] - fsym.pins[0][1]) or abs(fsym.pins[1][0] - fsym.pins[0][0])
            a = (tin[0] + (tout[0] - tin[0] - w) // 32 * 16, lvl)
            self._wire((tin[0], lvl), a)
            p, _ = self._two_pin(f, nodes[i], (1, 0), a)
            self._wire(p, (tout[0], lvl))
            lv_prev = (lvl, lvl)
        self.x, self.y, self.net = tout[0], tout[1], nodes[o]
        self._node()
        return self


class Drawing:
    """One schematic of `elements` (see the module text). `labels`: nets to label wherever they are drawn (probe points)."""

    def __init__(self, elements, title, source="", refs=None, directives=(), notes=(), symbols=None, labels=()):
        self.elements = [dict(e, nodes=tuple(e["nodes"])) for e in (elements if not isinstance(elements, dict) else
                         [dict(name=n, kind=k, nodes=v, value=val) for n, (k, v, val) in elements.items()])]
        self.by_name = {e["name"]: e for e in self.elements}
        self.title, self.source, self.notes, self.directives = title, source, list(notes), list(directives)
        self.custom = dict(symbols or {})
        self.table = symbol_table(self.custom)
        self.labels = set(labels)
        self.refs = refs if refs is not None else self._default_refs()
        self.rows, self.taken = [], set()

    def _default_refs(self):
        out = []
        for e in self.elements:
            out += e.get("members") or ([e["name"][1:] if e["kind"] == "X" else e["name"]]
                                         if re.fullmatch(r"X?(R|C|L|U|D|Q|FB|J|Y|T)\d+[A-Z]?", e["name"]) else [])
        return out

    def symbol_of(self, e) -> Symbol:
        s = e.get("symbol") or KIND_SYMBOL.get(e["kind"].upper())
        if s is None or s not in self.table:
            raise KeyError("%s: no symbol (set element['symbol'] and pass the .asy in symbols=)" % e["name"])
        return self.table[s]

    def _peek(self, name):
        if name not in self.by_name:
            raise KeyError("%s is not an element of the circuit" % name)
        e = self.by_name[name]
        return e, self.symbol_of(e)

    def _take(self, name):
        if name in self.taken:
            raise ValueError("%s is drawn twice" % name)
        self.taken.add(name)
        return self._peek(name)

    def row(self, label) -> _Row:
        r = _Row(self, label)
        self.rows.append(r)
        return r

    def symbol_files(self) -> dict:
        """{file name: asy text} of the custom symbols used (write them beside the .asc)."""
        used = {self.symbol_of(e).name for e in self.elements}
        return {k + ("" if k.endswith(".asy") else ".asy"): v for k, v in self.custom.items()
                if (k[:-4] if k.endswith(".asy") else k) in used and isinstance(v, str)}

    def _header(self):
        lines = [self.title]
        if self.source:
            lines.append("source: " + self.source)
        if self.refs:
            words, cur = list(self.refs), "board parts:"
            for w in words:
                if len(cur) + len(w) > 110:
                    lines.append(cur)
                    cur = "  "
                cur += " " + w
            lines.append(cur)
        lines += self.notes
        return lines

    def asc(self) -> str:
        missing = [e["name"] for e in self.elements if e["name"] not in self.taken]
        if missing:
            raise ValueError("not drawn: %s" % ", ".join(missing))
        head = self._header()
        wires, parts, terms, nodes, texts = [], [], [], [], []
        for i, t in enumerate(head):
            texts.append((0, TEXT_H * i, ";" + t.replace("\\", "/")))
        k = len(head)
        for d in self.directives:            # a multi-line directive (an inline .subckt) is one TEXT, lines joined by \n
            texts.append((0, TEXT_H * k, "!" + d.replace("\n", "\\n")))
            k += d.count("\n") + 1
        y = TEXT_H * k + 96
        for r in self.rows:
            ys = [w[1] for w in r.wires] + [w[3] for w in r.wires] + [q[1] for q, _ in r.terms]
            ys += [v for p in r.parts for v in _bbox(p["sym"], p["rot"], p["org"])[1::2]]
            y0, y1 = min(ys) - 48, max(ys) + 48
            dy = y + 48 - y0
            sh = lambda p: (p[0] + 64, p[1] + dy)  # noqa: E731
            texts.append((0, y, ";" + r.label.replace("\\", "/")))
            wires += [(*sh(w[:2]), *sh(w[2:])) for w in r.wires]
            for p in r.parts:
                parts.append(dict(p, org=sh(p["org"]), pins=[sh(q) for q in p["pins"]]))
            terms += [(sh(q), n) for q, n in r.terms]
            nodes += [(sh(q), n) for q, n in r.nodes]
            texts += [(*sh((tx, ty)), t) for tx, ty, t in r.texts]
            y = y + 48 + (y1 - y0) + ROW_GAP
        # nets of every wired group, and the labels it needs
        pin_net = [(q, n) for p in parts for q, n in zip(p["pins"], p["el"]["nodes"])]
        find = _connect(wires, [q for q, _ in pin_net + terms + nodes])
        group_net, cand = {}, {}
        for q, n in pin_net + terms + nodes:
            g = find(q)
            if group_net.setdefault(g, n) != n:
                raise ValueError("the drawing joins nets %s and %s at %s" % (group_net[g], n, q))
        for q, n in terms:
            cand.setdefault(find(q), []).append(q)
        for q, n in nodes:
            cand.setdefault(find(q), []).append(q)
        per_net = {}
        for g, n in group_net.items():
            per_net.setdefault(n, []).append(g)
        flags = []
        for g, n in group_net.items():
            if n == "0" or n in self.labels or len(per_net[n]) > 1:
                pts = cand.get(g) or [q for q, m in pin_net if find(q) == g]
                flags.append((*pts[0], n))
        xs = [w[0] for w in wires] + [w[2] for w in wires] + [p["org"][0] for p in parts] + [1200]
        out = ["Version 4", "SHEET 1 %d %d" % (max(xs) + 400, y + 96)]
        out += ["WIRE %d %d %d %d" % w for w in wires]
        out += ["FLAG %d %d %s" % f for f in flags]
        for p in parts:
            e, sym = p["el"], p["sym"]
            out.append("SYMBOL %s %d %d %s" % (sym.name, p["org"][0], p["org"][1], p["rot"]))
            out += list(HWINDOW.get((sym.name, p["rot"]), ()))
            out.append("SYMATTR InstName " + _inst_name(e["name"], sym.prefix))
            out.append("SYMATTR Value " + eng_value(e["value"]))
        out += ["TEXT %d %d Left 2 %s" % t for t in texts]
        text = "\n".join(out) + "\n"
        probs = layout_problems(text, self.custom)
        got, dirs, _ = read_asc(text, self.custom)
        probs += same_circuit(self.elements, got, self.directives, dirs)
        if probs:
            raise ValueError("drawing of %r: %s" % (self.title, "; ".join(probs)))
        return text


# ---- LTspice reading the schematic back (sim image) -----------------------------------------------------------------------
def ltspice_netlist(asc_path: Path, extra_files=(), timeout: float = 300) -> str:
    """The netlist LTspice writes for an .asc (`-netlist`, through spicelib, in the fmcw3-sim image). The .asc, any .asy and
    .lib beside it and `extra_files` are copied into a work directory first."""
    import shutil
    work = Path(os.environ.get("ASC_DRAW_WORK", "/tmp/asc_draw"))
    baked = Path(os.environ.get("LTSPICE_PREFIX", "/opt/wineprefix"))
    pre = work / "wineprefix"
    pre.mkdir(parents=True, exist_ok=True)
    for q in baked.iterdir():
        link = pre / q.name
        if not link.exists() and not link.is_symlink():
            link.symlink_to(q)
    os.environ.update(WINEPREFIX=str(pre), WINEDEBUG="-all", USER="root",
                      LTSPICEFOLDER=str(baked / "drive_c/Program Files/ADI/LTspice"), LTSPICEEXECUTABLE="LTspice.exe")
    from spicelib.simulators.ltspice_simulator import LTspice
    d = work / "readback"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    asc_path = Path(asc_path)
    for f in [asc_path, *asc_path.parent.glob("*.asy"), *asc_path.parent.glob("*.lib"), *map(Path, extra_files)]:
        shutil.copy(f, d / f.name)
    net = Path(LTspice.create_netlist(d / asc_path.name, timeout=timeout))
    return net.read_bytes().decode("utf-8", errors="replace")


# ---- a picture of the schematic -------------------------------------------------------------------------------------------
def render_png(text: str, out: Path, symbols: dict | None = None, title: str | None = None) -> Path:
    """Draw the wires, symbol outlines, labels and text of an .asc with matplotlib (LTspice cannot export headless)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Arc, Circle, Polygon, Rectangle
    table = symbol_table(symbols)
    syms, wires, flags, texts = read_asc_geometry(text)
    xs = [v for w in wires for v in w[0::2]] + [s["org"][0] for s in syms] + [t[0] for t in texts]
    ys = [v for w in wires for v in w[1::2]] + [s["org"][1] for s in syms] + [t[1] for t in texts]
    x0, x1, y0, y1 = min(xs) - 64, max(xs) + 400, min(ys) - 64, max(ys) + 96
    k = 1 / 90.0
    fig, ax = plt.subplots(figsize=(max(6, (x1 - x0) * k), max(4, (y1 - y0) * k)))
    P = lambda p: (p[0], -p[1])  # noqa: E731
    for w in wires:
        ax.plot([w[0], w[2]], [-w[1], -w[3]], color="#1a5fb4", lw=1.2)
    ends = {}
    for w in wires:
        for p in (w[:2], w[2:]):
            ends[p] = ends.get(p, 0) + 1
    for p, c in ends.items():
        if c >= 3:
            ax.add_patch(Circle(P(p), 5, color="#1a5fb4"))
    for s in syms:
        sym = table[s["sym"]]
        tf = lambda p: P(_xf(s["rot"], s["org"], p))  # noqa: E731
        for kind, c in sym.shapes:
            if kind == "LINE":
                a, b = tf(c[0:2]), tf(c[2:4])
                ax.plot([a[0], b[0]], [a[1], b[1]], color="#a51d2d", lw=1.2)
            elif kind == "RECTANGLE":
                a, b = tf(c[0:2]), tf(c[2:4])
                ax.add_patch(Rectangle((min(a[0], b[0]), min(a[1], b[1])), abs(a[0] - b[0]), abs(a[1] - b[1]), fill=False,
                                       color="#a51d2d", lw=1.2))
            elif kind in ("CIRCLE", "ARC"):
                a, b = tf(c[0:2]), tf(c[2:4])
                cx, cy, wd, ht = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, abs(a[0] - b[0]), abs(a[1] - b[1])
                if kind == "CIRCLE":
                    ax.add_patch(Arc((cx, cy), wd, ht, color="#a51d2d", lw=1.2))
                else:
                    s1, s2 = tf(c[4:6]), tf(c[6:8])
                    t1 = math.degrees(math.atan2((s1[1] - cy) / (ht / 2), (s1[0] - cx) / (wd / 2)))
                    t2 = math.degrees(math.atan2((s2[1] - cy) / (ht / 2), (s2[0] - cx) / (wd / 2)))
                    ax.add_patch(Arc((cx, cy), wd, ht, theta1=t1, theta2=t2, color="#a51d2d", lw=1.2))
        bx = _bbox(sym, s["rot"], s["org"])
        name = _netlist_name(s["name"], sym.prefix)
        val = s["value"] if s["value"] is not None else sym.value
        horiz = (bx[2] - bx[0]) > (bx[3] - bx[1])
        if horiz:
            ax.text((bx[0] + bx[2]) / 2, -bx[1] + 6, name, ha="center", va="bottom", fontsize=7)
            ax.text((bx[0] + bx[2]) / 2, -bx[3] - 6, val, ha="center", va="top", fontsize=7)
        else:
            ax.text(bx[2] + 8, -(bx[1] + bx[3]) / 2 + 4, name, ha="left", va="bottom", fontsize=7)
            ax.text(bx[2] + 8, -(bx[1] + bx[3]) / 2 - 4, val, ha="left", va="top", fontsize=7)
    for x, y, n in flags:
        if n == "0":
            ax.add_patch(Polygon([(x - 16, -y), (x + 16, -y), (x, -y - 16)], closed=True, fill=False, color="k", lw=1.2))
        else:
            ax.plot([x], [-y], marker="s", color="#26a269", ms=3)
            ax.text(x + 4, -y + 4, n, fontsize=7, color="#26a269", ha="left", va="bottom")
    for x, y, t in texts:
        ax.text(x, -y, (t[1:] if t[:1] == ";" else t).replace("\\n", "\n"), fontsize=7, ha="left", va="top",
                color="#000000" if t[:1] == "!" else "#5e5c64", family="monospace")
    ax.set_xlim(x0, x1)
    ax.set_ylim(-y1, -y0)
    ax.set_aspect("equal")
    ax.axis("off")
    if title:
        ax.set_title(title, fontsize=9)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=110, bbox_inches="tight")
    plt.close(fig)
    return out


def _symbols_beside(asc: Path) -> dict:
    return {p.stem: p.read_text() for p in asc.parent.glob("*.asy")}


def default_png(asc: Path) -> Path:
    asc = asc.resolve()
    if asc.parent.name == "sim" and asc.parent.parent.parent.name == "analysis":
        return asc.parent.parent / "build" / (asc.stem + ".png")
    return ROOT / "build" / "asc_draw" / (asc.stem + ".png")


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", nargs=2, metavar=("ASC", "NET"), help="the .asc read back here equals the netlist")
    g.add_argument("--readback", nargs=2, metavar=("ASC", "NET"), help="LTspice's netlist of the .asc equals the netlist (sim image)")
    g.add_argument("--png", metavar="ASC", help="draw a picture of the .asc")
    g.add_argument("--stats", metavar="ASC", help="counts of SYMBOL, WIRE, FLAG lines and the layout problems")
    ap.add_argument("-o", "--out", help="picture file (--png)")
    ap.add_argument("--ignore-directive", action="append", default=[], metavar="REGEX",
                    help="directives matching REGEX are not compared (for example ^\\.options)")
    a = ap.parse_args(argv)
    if a.png:
        asc = Path(a.png)
        out = render_png(asc.read_text(), Path(a.out) if a.out else default_png(asc), _symbols_beside(asc), asc.name)
        print("wrote", out)
        return 0
    if a.stats:
        asc = Path(a.stats)
        text = asc.read_text()
        _, _, info = read_asc(text, _symbols_beside(asc))
        probs = layout_problems(text, _symbols_beside(asc))
        print("%s: %d symbols, %d wires, %d flags, %d unnamed nets; layout problems: %s"
              % (asc, info["symbols"], info["wires"], info["flags"], len(info["unnamed"]), "; ".join(probs) or "none"))
        return 1 if probs else 0
    asc, net = map(Path, a.check or a.readback)
    if a.check:
        diff = check_files(asc.read_text(), net.read_text(), _symbols_beside(asc), a.ignore_directive)
    else:
        lt = ltspice_netlist(asc)
        m = re.search(r"Generated by (LTspice[^\n]*?) for", lt)
        print("LTspice netlist of %s (%s)" % (asc, m.group(1) if m else "LTspice"))
        diff = readback_diff(net.read_text(), lt, a.ignore_directive)
    print("%s and %s: %s" % (asc.name, net.name, "the same circuit" if not diff else "DIFFER"))
    for d in diff:
        print("  " + d)
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main())
