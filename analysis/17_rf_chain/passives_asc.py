"""rf-01 step 4: the LTspice schematic (.asc) of the passive-check benches, and a reader that turns an .asc back
into a netlist so a test can check that sim/passives.asc and sim/passives.net describe the same circuit.

The schematic is drawn from the same bench definitions as the netlist (passives.benches): each bench is a rail
(source, series parts left to right, named nodes) with shunt chains to ground. LTspice symbols used and their pin
offsets at R0 (from LTspice's res.asy, cap.asy, ind.asy, voltage.asy):

    res      A (16, 16)  B (16, 96)      ind  A (16, 16)  B (16, 96)
    cap      A (16, 0)   B (16, 64)      voltage  + (0, 16)  - (0, 96)

Horizontal parts are placed R90, which turns an offset (x, y) into (-y, x): pin B ends up on the left of pin A (checked
by running LTspice -netlist on the schematic, see passives_sim.py). Open the schematic with
    ./run --sim-gui ltspice analysis/17_rf_chain/sim/passives.asc
"""
import re

SYM = {"R": ("res", (16, 16), (16, 96)), "L": ("ind", (16, 16), (16, 96)),
       "C": ("cap", (16, 0), (16, 64)), "V": ("voltage", (0, 16), (0, 96))}
SYM_KIND = {v[0]: k for k, v in SYM.items()}
ROT = {"R0": lambda x, y: (x, y), "R90": lambda x, y: (-y, x),
       "R180": lambda x, y: (-x, -y), "R270": lambda x, y: (y, -x)}

# bench layouts: ("V", source) first; ("H", element) a series part; ("N", net) a flag at the current rail vertex;
# ("S", [[chain of elements], ...]) shunt chains to ground at the current vertex (several: side by side).
LAYOUT = {
    "dc18": [("V", "Vdc18"), ("N", "dc18_s"), ("H", "Rsdc18"), ("N", "dc18_in"), ("H", "Cdc18"), ("N", "dc18_a"),
             ("H", "Ldc18"), ("N", "dc18_b"), ("H", "Rdc18"), ("N", "dc18_out"), ("S", [["RLdc18"]])],
    "sh05": [("V", "Vsh05"), ("N", "sh05_s"), ("H", "Rssh05"), ("N", "sh05_in"),
             ("S", [["Csh05", "Lsh05", "Rsh05"], ["RLsh05"]])],
    "chk99": [("V", "Vchk99"), ("N", "chk99_s"), ("H", "Rschk99"), ("N", "chk99_in"),
              ("S", [["Lchk99", "Rchk99"], ["Cchk99"], ["RLchk99"]])],
    "split": [("V", "Vsplit"), ("N", "split_s"), ("H", "Rssplit"), ("N", "split_in"), ("H", "R9"), ("N", "split_c"),
              ("S", [["R12", "RLpll"]]), ("H", "R11"), ("N", "split_tx"), ("S", [["RLtx"]])],
}
for _t in ("pad3", "pad6"):
    LAYOUT[_t] = [("V", "V" + _t), ("N", _t + "_s"), ("H", "Rs" + _t), ("N", _t + "_in"), ("H", "Ra" + _t),
                  ("N", _t + "_c"), ("S", [["Rc" + _t]]), ("H", "Rb" + _t), ("N", _t + "_out"), ("S", [["RL" + _t]])]

ROW = 340          # vertical pitch of the benches
X0 = 64
GAP = 32           # wire between parts


def _fmt(v):
    return v if isinstance(v, str) else "%.4g" % v


def _place(kind, rot, pin_at, anchor="A"):
    """Origin of a symbol of `kind` placed with `rot` so that pin `anchor` ('A' or 'B') lands on pin_at; returns the
    origin and the position of the other pin."""
    _, a, b = SYM[kind]
    ra, rb = ROT[rot](*a), ROT[rot](*b)
    here, there = (ra, rb) if anchor == "A" else (rb, ra)
    org = (pin_at[0] - here[0], pin_at[1] - here[1])
    return org, (org[0] + there[0], org[1] + there[1])


def asc_text(m):
    from passives import benches, SIM_FREQS
    out = ["Version 4", "SHEET 1 1700 %d" % (ROW * len(LAYOUT) + 200)]
    wires, flags, syms, texts = [], [], [], []
    by_tag = {b["tag"]: b for b in benches(m)}
    for k, tag in enumerate(LAYOUT):
        bench = by_tag[tag]
        el = {e[0]: e for e in bench["elements"]}
        y = 120 + ROW * k
        texts.append((X0 - 32, y - 90, "; %s: %s" % (tag, bench["title"])))
        cur = X0
        net = None
        for op, arg in LAYOUT[tag]:
            if op == "V":
                name, n1, n2, val = el[arg]
                org, pb = _place("V", "R0", (cur, y))
                syms.append(("voltage", org, "R0", name, val))
                flags.append((pb[0], pb[1], "0"))
            elif op == "N":
                net = arg
                flags.append((cur, y, arg))
            elif op == "H":
                name, n1, n2, val = el[arg]
                kind = name[0].upper()
                pa = (cur + GAP, y)
                wires.append((cur, y, pa[0], pa[1]))
                # R90 puts pin B on the left and pin A on the right (checked with LTspice -netlist)
                org, pb = _place(kind, "R90", pa, anchor="B")
                syms.append((SYM[kind][0], org, "R90", name, val))
                cur = pb[0]
                assert pb[1] == y
            elif op == "S":
                x = cur
                for ci, chain in enumerate(arg):
                    if ci:
                        nx = x + 96
                        wires.append((x, y, nx, y))
                        x = nx
                        flags.append((x, y, net))
                    here = net
                    pos = (x, y)
                    for name in chain:
                        _, n1, n2, val = el[name]
                        assert here in (n1, n2), (tag, name, here)
                        other = n2 if n1 == here else n1
                        kind = name[0].upper()
                        org, pb = _place(kind, "R0", pos)
                        syms.append((SYM[kind][0], org, "R0", name, val))
                        if other != "0":
                            flags.append((pb[0], pb[1], other))
                        else:
                            flags.append((pb[0], pb[1], "0"))
                        here, pos = other, pb
                    assert here == "0", (tag, chain)
                cur = x
    for x1, y1, x2, y2 in wires:
        out.append("WIRE %d %d %d %d" % (x1, y1, x2, y2))
    for x, yy, name in flags:
        out.append("FLAG %d %d %s" % (x, yy, name))
    for sym, org, rot, name, val in syms:
        out.append("SYMBOL %s %d %d %s" % (sym, org[0], org[1], rot))
        out.append("SYMATTR InstName %s" % name)
        out.append("SYMATTR Value %s" % _fmt(val))
    for x, yy, t in texts:
        out.append("TEXT %d %d Left 2 %s" % (x, yy, t))
    out.append("TEXT %d %d Left 2 !.ac list %s" % (X0 - 32, ROW * len(LAYOUT) + 80, " ".join("%g" % f for f in SIM_FREQS)))
    return "\n".join(out) + "\n"


def parse_asc(text):
    """Netlist elements of an .asc, from its geometry: {name: (kind, n1, n2, value)} plus the .ac directive text.
    Nets are found by joining wire ends and pins that share a point; a FLAG names the net at its point ('0' = ground).
    Unnamed nets would get a generated name (the benches name every net, so none should)."""
    parent = {}

    def find(p):
        parent.setdefault(p, p)
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    def union(a, b):
        parent[find(a)] = find(b)

    syms, cur, flags, directive = [], None, [], ""
    for line in text.splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "WIRE":
            a, b = (int(t[1]), int(t[2])), (int(t[3]), int(t[4]))
            union(a, b)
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
                directive = body[5][1:]
    names = {}
    for p, n in flags:
        names.setdefault(find(p), set()).add(n)
    pins = []
    for s in syms:
        kind = SYM_KIND[s["sym"]]
        _, a, b = SYM[kind]
        ra, rb = ROT[s["rot"]](*a), ROT[s["rot"]](*b)
        pa = (s["org"][0] + ra[0], s["org"][1] + ra[1])
        pb = (s["org"][0] + rb[0], s["org"][1] + rb[1])
        pins.append((s, kind, pa, pb))
    for s, kind, pa, pb in pins:
        find(pa), find(pb)
    # names after all unions: recompute so that a flag joined later still resolves
    names = {}
    for p, n in flags:
        names.setdefault(find(p), set()).add(n)
    for r, ns in names.items():
        if len(ns) > 1:
            raise ValueError("net with two names: %s" % sorted(ns))

    def net(p):
        r = find(p)
        return next(iter(names[r])) if r in names else "unnamed@%d,%d" % r

    elems = {}
    for s, kind, pa, pb in pins:
        val = s["value"]
        if kind != "V":
            try:
                val = float(val)
            except ValueError:                  # an expression (a charge table, ana-01 hotplug_circuit.py): kept as text
                pass
        elems[s["name"]] = (kind, net(pa), net(pb), val)
    return elems, directive
