"""ana-01 audit (survey): netlist (.cir) and wired LTspice schematic (.asc) of the survey circuits, and readers of both.

Every survey circuit of analysis 31 (survey_circuits.py) is written twice from one description: as a SPICE netlist and as
an LTspice schematic drawn WITH WIRES, left to right (the goal rule "a person can review it"). The description is a list
of rows; each row is a ladder read left to right:

    ("N", net)            start (or name) the current node: a FLAG with the net name at the current point
    ("H", name)           a series element from the current node to its other node, drawn horizontally after a wire
    ("S", [[a, b], [c]])  shunt chains hanging from the current node to ground, side by side, joined by wires

Every element is a two-terminal part: R, L, C, V (LTspice's stock res, ind, cap, voltage symbols) or B (a behavioural
source) and X (a two-pin subcircuit, the bead model), drawn with a symbol written next to the schematic (sv_B.asy,
sv_X_<model>.asy: pins at (0, 0) and (0, 96)). Controls of a behavioural source are in its expression (V(node), I(L5)),
so they need no pins; the nodes they name carry FLAGs where the ladder draws them. Rotations as LTspice applies them
(analysis/33_rf_chain/passives_asc.py, checked with LTspice -netlist): R0 (x, y), R90 (-y, x), R180 (-x, -y), R270 (y, -x).

`read_asc` recovers the netlist from the drawing the way LTspice does (pins and wire ends sharing a point are one net, a
FLAG names it) and `same_circuit` compares it with the .cir; tests/test_survey_circuits.py runs both on every committed pair,
and survey_ltspice.py has LTspice itself write the netlist of every .asc (`-netlist`) for the same comparison.
"""
from __future__ import annotations

import re

STOCK = {"R": ("res", [(16, 16), (16, 96)]), "L": ("ind", [(16, 16), (16, 96)]),
         "C": ("cap", [(16, 0), (16, 64)]), "V": ("voltage", [(0, 16), (0, 96)])}
CUSTOM_PINS = [(0, 0), (0, 96)]
ROT = {"R0": lambda x, y: (x, y), "R90": lambda x, y: (-y, x), "R180": lambda x, y: (-x, -y), "R270": lambda x, y: (y, -x)}
GAP, CHAIN_DX, ROW_H, X0, Y0 = 48, 112, 448, 64, 128


def norm(s: str) -> str:
    return " ".join(str(s).split())


# ---- netlist ------------------------------------------------------------------------------------------------------------
def parse_cir(text: str):
    """({name: (kind, (n1, n2), value)}, [directive lines]) of a netlist written by cir_text (two-terminal elements only).
    A .subckt block is not expected (the bead model is `.include`d)."""
    els, dirs = {}, []
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith("*"):
            continue
        if s.startswith("."):
            if s.lower() != ".end":
                dirs.append(norm(s))
            continue
        t = s.split(None, 3)
        if len(t) < 4:
            raise ValueError("element line without a value: " + s)
        if t[0] in els:
            raise ValueError("duplicate element " + t[0])
        els[t[0]] = (t[0][0].upper(), (t[1], t[2]), norm(t[3]))
    return els, dirs


def cir_text(c: dict) -> str:
    """The netlist of a circuit description: title and notes as comments, one line per element in row order, directives."""
    out = ["* " + c["title"]] + ["* " + n for n in c.get("notes", [])]
    for row in c["rows"]:
        out.append("* -- " + row["label"])
        for op, arg in row["ops"]:
            names = [arg] if op == "H" else ([x for ch in arg for x in ch] if op == "S" else [])
            for n in names:
                n1, n2, val = c["elements"][n]
                out.append(f"{n} {n1} {n2} {val}")
    out += c["directives"] + [".end"]
    return "\n".join(out) + "\n"


# ---- symbols ------------------------------------------------------------------------------------------------------------
def custom_symbol(name: str, kind: str) -> str | None:
    if name[0].upper() == "B":
        return "sv_B"
    if name[0].upper() == "X":
        return "sv_X_" + kind
    return None


def asy_text(sym: str) -> str:
    prefix = "B" if sym == "sv_B" else "X"
    value = "V=0" if sym == "sv_B" else sym[len("sv_X_"):]
    lines = ["Version 4", "SymbolType CELL", "RECTANGLE Normal -24 16 24 80", "LINE Normal 0 0 0 16", "LINE Normal 0 80 0 96",
             "WINDOW 0 32 16 Left 2", "WINDOW 3 32 64 Left 2", "SYMATTR Prefix " + prefix, "SYMATTR Value " + value]
    for i, (x, y) in enumerate(CUSTOM_PINS, 1):
        lines += [f"PIN {x} {y} NONE 0", f"PINATTR PinName {'p' if i == 1 else 'n'}", f"PINATTR SpiceOrder {i}"]
    return "\n".join(lines) + "\n"


def pins_of(name: str, value: str):
    k = name[0].upper()
    if k in STOCK:
        return STOCK[k]
    sym = custom_symbol(name, value.split()[0])
    return sym, CUSTOM_PINS


def _place(pins, rot, idx, at):
    """Origin so that pin `idx` lands on `at`, and the positions of all pins."""
    r = [ROT[rot](*p) for p in pins]
    org = (at[0] - r[idx][0], at[1] - r[idx][1])
    return org, [(org[0] + x, org[1] + y) for x, y in r]


# ---- the schematic ------------------------------------------------------------------------------------------------------
def asc_and_symbols(c: dict):
    """(asc text, {file: asy text}) of a circuit description."""
    els = c["elements"]
    wires, flags, syms, texts, files = [], [], [], [], {}
    width = 0

    def add_sym(name, rot, org):
        n1, n2, val = els[name]
        sym, _ = pins_of(name, val)
        if name[0].upper() in "BX":
            files[sym + ".asy"] = asy_text(sym)
        inst = name[1:] if name[0].upper() == "X" else name   # LTspice writes X + InstName for a subcircuit
        syms.append((sym, org, rot, inst, val))

    for ri, row in enumerate(c["rows"]):
        y = Y0 + ri * ROW_H
        x = X0
        net = None
        texts.append((X0 - 32, y - 96, "; " + row["label"]))
        for k, (op, arg) in enumerate(row["ops"]):
            if op == "N":
                if k:
                    x += 2 * CHAIN_DX          # a new segment of the row: away from the last part, not joined to it
                net = arg
                flags.append((x, y, net))
            elif op == "H":
                n1, n2, val = els[arg]
                if net not in (n1, n2):
                    raise ValueError(f"{arg}: neither node is the current node {net}")
                _, pins = pins_of(arg, val)
                idx = 0 if n1 == net else 1
                rot = "R270" if idx == 0 else "R90"
                a = (x + GAP, y)
                wires.append((x, y, a[0], a[1]))
                org, pp = _place(pins, rot, idx, a)
                add_sym(arg, rot, org)
                other = pp[1 - idx]
                if other[1] != y or other[0] <= a[0]:
                    raise ValueError(f"{arg}: horizontal placement failed {pp}")
                x = other[0]
                net = n2 if idx == 0 else n1
                flags.append((x, y, net))
            elif op == "S":
                for ci, chain in enumerate(arg):
                    if ci:
                        wires.append((x, y, x + CHAIN_DX, y))
                        x += CHAIN_DX
                    here, pos = net, (x, y)
                    for name in chain:
                        n1, n2, val = els[name]
                        if here not in (n1, n2):
                            raise ValueError(f"{name}: neither node is {here}")
                        _, pins = pins_of(name, val)
                        idx = 0 if n1 == here else 1
                        rot = "R0" if idx == 0 else "R180"
                        org, pp = _place(pins, rot, idx, pos)
                        add_sym(name, rot, org)
                        here = n2 if idx == 0 else n1
                        pos = pp[1 - idx]
                        flags.append((pos[0], pos[1], here))
                    if here != "0":
                        raise ValueError(f"shunt chain {chain} ends at {here}, not ground")
            else:
                raise ValueError("unknown op " + op)
        width = max(width, x)
    dy = Y0 + len(c["rows"]) * ROW_H - 64
    texts.append((X0 - 32, dy, "; " + c["title"].replace("\\", "/")))
    for n in c.get("notes", []):
        dy += 32
        texts.append((X0 - 32, dy, "; " + n.replace("\\", "/")))
    for d in c["directives"]:
        dy += 32
        texts.append((X0 - 32, dy, "!" + d))
    out = ["Version 4", f"SHEET 1 {max(width + 400, 1600)} {dy + 96}"]
    out += ["WIRE %d %d %d %d" % w for w in wires]
    out += ["FLAG %d %d %s" % f for f in flags]
    for sym, org, rot, inst, val in syms:
        out += [f"SYMBOL {sym} {org[0]} {org[1]} {rot}", "SYMATTR InstName " + inst, "SYMATTR Value " + val]
    out += [f"TEXT {tx} {ty} Left 2 {t}" for tx, ty, t in texts]
    return "\n".join(out) + "\n", files


def read_asy(text: str):
    pos, cur = {}, None
    for ln in text.splitlines():
        t = ln.split()
        if t and t[0] == "PIN":
            cur = (int(t[1]), int(t[2]))
        elif t and t[0] == "PINATTR" and t[1] == "SpiceOrder":
            pos[int(t[2])] = cur
    return [pos[i] for i in sorted(pos)]


def read_asc(text: str, symbols: dict):
    """({name: (kind, (n1, n2), value)}, [directives]) that an .asc describes, from its geometry; `symbols` maps a custom
    symbol name to its .asy text. Raises on a pin with no named net or a net with two names."""
    parent = {}

    def find(p):
        parent.setdefault(p, p)
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    syms, cur, flags, dirs, wires = [], None, [], [], 0
    for line in text.splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "WIRE":
            parent[find((int(t[1]), int(t[2])))] = find((int(t[3]), int(t[4])))
            wires += 1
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
                dirs.append(norm(body[5][1:]))
    kinds = {v[0]: k for k, v in STOCK.items()}
    placed = []
    for s in syms:
        if s["sym"] in kinds:
            kind, offs = kinds[s["sym"]], STOCK[kinds[s["sym"]]][1]
            name = s["name"]
        else:
            offs = read_asy(symbols[s["sym"]])
            kind = "X" if s["sym"].startswith("sv_X_") else "B"
            name = ("X" + s["name"]) if kind == "X" else s["name"]
        pp = [(s["org"][0] + ROT[s["rot"]](*o)[0], s["org"][1] + ROT[s["rot"]](*o)[1]) for o in offs]
        placed.append((name, kind, pp, s.get("value", "")))
        for p in pp:
            find(p)
    names = {}
    for p, n in flags:
        names.setdefault(find(p), set()).add(n)
    for ns in names.values():
        if len(ns) > 1:
            raise ValueError("net with two names: %s" % sorted(ns))
    els = {}
    for name, kind, pp, val in placed:
        nodes = []
        for p in pp:
            r = find(p)
            if r not in names:
                raise ValueError(f"{name}: pin at {p} has no net label")
            nodes.append(next(iter(names[r])))
        els[name] = (kind, tuple(nodes), norm(val))
    return els, dirs, wires


def compare(a: dict, da: list, b: dict, db: list) -> list:
    """Differences between two element tables (R, L, C compared as an unordered node pair)."""
    bad = []
    for n in sorted(set(a) | set(b)):
        if n not in a or n not in b:
            bad.append(f"{n} only in the {'first' if n in a else 'second'}")
            continue
        (ka, na, va), (kb, nb, vb) = a[n], b[n]
        if ka != kb:
            bad.append(f"{n}: kind {ka} against {kb}")
        elif (sorted(na) if ka in "RLC" else list(na)) != (sorted(nb) if kb in "RLC" else list(nb)):
            bad.append(f"{n}: nodes {na} against {nb}")
        elif va != vb:
            bad.append(f"{n}: value {va!r} against {vb!r}")
    if sorted(da) != sorted(db):
        bad.append("directives differ")
    return bad


def same_circuit(cir: str, asc: str, symbols: dict) -> list:
    a, da = parse_cir(cir)
    b, db, _ = read_asc(asc, symbols)
    return compare(a, da, b, db)


def ltspice_net_norm(text: str) -> str:
    """A netlist LTspice wrote from a schematic, in the generator's form (header comments and .backanno dropped,
    X§name -> Xname, u for µ)."""
    out = []
    for ln in text.replace("\r", "").splitlines():
        s = ln.strip()
        if s.lower() == ".backanno" or s.startswith("*") or s.startswith(";"):
            continue
        if ";§" in ln:
            ln = ln.split(";§", 1)[0].rstrip()
        ln = re.sub(r"^([XB])§", r"\1", ln)
        out.append(ln.replace("µ", "u"))
    return "\n".join(out) + "\n"
