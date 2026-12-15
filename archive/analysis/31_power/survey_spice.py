"""ana-01 audit (survey): netlist (.cir) and wired LTspice schematic (.asc) of the survey circuits.

Every survey circuit of analysis 31 (survey_circuits.py) is written twice from one description: as a SPICE netlist and as
an LTspice schematic drawn with wires by the shared drawer tools/asc_draw.py (the goal rule "a person can review it"). The
description is a list of rows; each row is a ladder read left to right:

    ("N", net)            start a segment of the row at `net`                       -> asc_draw row.start(net)
    ("H", name)           a series element from the current node to its other node  -> row.series(name)
    ("S", [[a, b], [c]])  shunt chains hanging from the current node, side by side  -> row.shunt((a, b), (c,))

Every element is a two-terminal part: R, L, C, V (LTspice's stock res, ind, cap, voltage symbols) or B (a behavioural
source) and X (a two-pin subcircuit, the bead model), drawn with a symbol written next to the schematic (sv_B.asy,
sv_X_<model>.asy: pins at (0, 0) and (0, 96)), passed to the drawer as `symbols=`. Controls of a behavioural source are in
its expression (V(node), I(L5)), so they need no pins: every net an expression or a directive names is labelled where it
is drawn (`labels=`), the rest is labelled by the drawer only where it needs one (ground, a net drawn in two places).

The drawer checks each schematic against the netlist before it returns (asc_draw.read_asc and same_circuit);
tests/test_survey_circuits.py runs the same check on every committed pair, and survey_ltspice.py has LTspice itself write
the netlist of every .asc (`-netlist`) and compares it with asc_draw.readback_diff. The netlists are unchanged by the
drawing (the .cir text is cir_text's, as before).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import asc_draw  # noqa: E402

CUSTOM_PINS = [(0, 0), (0, 96)]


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


def _row_names(row):
    for op, arg in row["ops"]:
        for n in [arg] if op == "H" else ([x for ch in arg for x in ch] if op == "S" else []):
            yield n


def cir_text(c: dict) -> str:
    """The netlist of a circuit description: title and notes as comments, one line per element in row order, directives."""
    out = ["* " + c["title"]] + ["* " + n for n in c.get("notes", [])]
    for row in c["rows"]:
        out.append("* -- " + row["label"])
        for n in _row_names(row):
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


# ---- the schematic ------------------------------------------------------------------------------------------------------
_VREF = re.compile(r"\bV\(\s*([^()]+?)\s*\)", re.I)


def named_nets(c: dict) -> set:
    """The nets an expression or a directive names (V(fb), V(a,b)): labelled wherever they are drawn, since LTspice resolves
    them by name."""
    out = set()
    texts = [v for _, _, v in c["elements"].values()] + list(c["directives"])
    for t in texts:
        for m in _VREF.finditer(t):
            out |= {n.strip() for n in m.group(1).split(",") if n.strip()}
    nets = {n for n1, n2, _ in c["elements"].values() for n in (n1, n2)}
    return out & nets


def elements(c: dict) -> tuple[list, dict]:
    """(element list for asc_draw.Drawing, in netlist order; {symbol: asy text} of the custom symbols)."""
    els, syms = [], {}
    for row in c["rows"]:
        for n in _row_names(row):
            n1, n2, val = c["elements"][n]
            e = dict(name=n, kind=n[0].upper(), nodes=(n1, n2), value=val)
            sym = custom_symbol(n, val.split()[0])
            if sym:
                e["symbol"] = sym
                syms[sym] = asy_text(sym)
            els.append(e)
    return els, syms


def drawing(c: dict) -> asc_draw.Drawing:
    """The asc_draw.Drawing of a circuit description: one drawer row per description row (N -> start, H -> series,
    S -> shunt of chains)."""
    els, syms = elements(c)
    d = asc_draw.Drawing(els, title=c["title"], source=c.get("source", ""), directives=c["directives"], notes=c.get("notes", []),
                         symbols=syms, labels=named_nets(c))
    for row in c["rows"]:
        r = d.row(row["label"])
        for op, arg in row["ops"]:
            if op == "N":
                r.start(arg)
            elif op == "H":
                r.series(arg)
            elif op == "S":
                r.shunt(*[tuple(ch) for ch in arg])
            else:
                raise ValueError("unknown op " + op)
    return d


def asc_and_symbols(c: dict):
    """(asc text, {file: asy text}) of a circuit description, drawn by tools/asc_draw.py (which checks the drawing against
    the netlist before it returns)."""
    d = drawing(c)
    return d.asc(), d.symbol_files()


def symbols_of(sim_dir: Path) -> dict:
    """{symbol name: asy text} of the custom symbols committed beside the circuits (for asc_draw.read_asc)."""
    return {p.stem: p.read_text() for p in Path(sim_dir).glob("sv_*.asy")}
