"""ana-01 (review fix): the hot-plug circuit of input12v.py as a SPICE netlist and an LTspice schematic.

input12v.hot_plug integrates, with RK4, the circuit below: the adapter at its highest voltage (a step) behind the cable's
inductance and resistance, into the capacitance on the 12 V input. The ceramic capacitors are not constant: each 10 uF
part is a charge-voltage curve Q(v) taken from the vendor DC-bias plot (`Node` of input12v.py, at the corner with the least
capacitance), so the capacitors are written as charge-based capacitors (`C n1 n2 Q=table(x, v1, q1, ...)`, LTspice's form;
x is the voltage across the part). The same circuit is committed as a netlist (.cir) and as an LTspice schematic (.asc)
and tests/test_hotplug_circuit.py compares the two with each other, with the model's numbers and with the parts of the
KiCad netlist, and re-integrates the .cir with a second integrator.

Two circuits, the two nodes of the model:
  hotplug_jack.cir / .asc    C64 alone (the 10 uF at the jack, before the bead FB11)
  hotplug_input.cir / .asc   the whole input lumped: C64, C60, C61, C62, C70, C71 (10 uF each) and C89 (1 uF, constant), the
                             bead FB11 ignored (the model brackets it with the jack node)
Model part -> KiCad refdes (sheet `power`): adapter = the supply behind CON2 (V1); Lcable and Rcable = the adapter's lead and
the jack contact of CON2 (assumed, not on file: `ASSUME` of input12v.py); Cxx = the capacitor of that refdes.

The .asc has been checked by its geometry (the reader below), not opened in LTspice. The .cir has been run in LTspice (Wine,
the fmcw3-sim image) over the assumed cable range by hotplug_ltspice.py (ana-12 step 5): its peaks agree with the model of
input12v.py to 0.7 % (sim/hotplug_ltspice.json); the test re-derives the model from the committed .cir. Open the schematic
with `./run --sim-gui ltspice analysis/31_power/sim/hotplug_input.asc`.

Run: ./run python3 analysis/31_power/hotplug_circuit.py [--check]     (writes sim/hotplug_*.cir and sim/hotplug_*.asc)
"""
import argparse
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "analysis" / "33_rf_chain"))
import whatif  # noqa: E402

whatif.early(__doc__)
import input12v as I  # noqa: E402
import passives_asc as PA  # noqa: E402

SIM = whatif.data_dir(HERE) / "sim"            # sim/, or the scratch folder of a `--set` run (tools/whatif.py)
Q_GRID_V = list(range(0, 51))              # volts at which the charge table is written
CIRCUITS = {
    "jack": dict(curve=["C64"], flat=[]),
    "input": dict(curve=["C64", "C60", "C61", "C62", "C70", "C71"], flat=["C89"]),
}


def _num(x):
    return "%.6g" % x


def corner_scale():
    return (1 - 0.10) * (1 - I.B.X5R_TCC)


def q_table():
    """One 10 uF part at the least-capacitance corner: the model's Q(v) at the grid volts, as an LTspice table."""
    node = I.Node(10.0, 0.0, corner_scale())
    return "Q=table(x," + ",".join("%d,%s" % (v, _num(node.q_of_v(float(v)))) for v in Q_GRID_V) + ")"


def circuit(key):
    """Elements of one circuit: list of (name, kind, n1, n2, value), in drawing order. Values are strings."""
    spec = CIRCUITS[key]
    vin = I.VIN_MAX
    els = [("V1", "V", "src", "0", "PULSE(0 %s 0 1n 1n 1)" % _num(vin)),
           ("Lcable", "L", "src", "a", _num(I.ASSUME["l_central_uh"] * 1e-6)),
           ("Rcable", "R", "a", "node", _num(I.ASSUME["r_central_ohm"]))]
    tab = q_table()
    for ref in spec["curve"]:
        els.append((ref, "C", "node", "0", tab))
    for ref in spec["flat"]:
        c = I.netlist.farads(I.NL.comps[ref]["value"]) * corner_scale()
        els.append((ref, "C", "node", "0", _num(c)))
    return els


def t_stop(key):
    n = len(CIRCUITS[key]["curve"])
    c = corner_scale() * n * 10e-6 * (1 + I.B.bias_change(12.0))
    return 6 * 2 * math.pi * math.sqrt(I.ASSUME["l_central_uh"] * 1e-6 * c)


def cir_text(key):
    els = circuit(key)
    out = ["* ana-01 hot plug of the 12 V input, %s node (analysis/31_power/hotplug_circuit.py writes this file and the .asc)" % key,
           "* V1 the adapter at 12.6 V (a step behind CON2), Lcable and Rcable the lead and the jack contact (assumed, not on file);",
           "* each Cxx is the capacitor of that refdes on the `power` sheet, a charge table from the vendor DC-bias curve (x = volts)"]
    for name, kind, n1, n2, val in els:
        out.append("%s %s %s %s" % (name, n1, n2, val))
    out.append(".tran 0 %s 0 %s" % (_num(t_stop(key)), _num(t_stop(key) / 2000)))
    out.append(".end")
    return "\n".join(out) + "\n"


def parse_cir(text):
    """{name: (kind, n1, n2, value)} of a netlist file (comments and dot commands skipped); the .tran line as a string."""
    els, tran = {}, ""
    for line in text.splitlines():
        t = line.split(None, 3)
        if not t or t[0].startswith("*"):
            continue
        if t[0].startswith("."):
            if t[0] == ".tran":
                tran = line
            continue
        els[t[0]] = (t[0][0].upper(), t[1], t[2], t[3])
    return els, tran


def asc_text(key):
    """The schematic: V1 at the left (+ up), Lcable and Rcable in series to the right, the capacitors side by side to ground."""
    els = {e[0]: e for e in circuit(key)}
    X0, Y, GAP = 64, 160, 32
    wires, flags, syms = [], [], []
    cur = X0
    name, _, n1, n2, val = els["V1"]
    org, pb = PA._place("V", "R0", (cur, Y))
    syms.append(("voltage", org, "R0", name, val))
    flags += [(pb[0], pb[1], "0"), (cur, Y, "src")]
    for name, net_out in (("Lcable", "a"), ("Rcable", "node")):
        kind = name[0]
        pa = (cur + GAP, Y)
        wires.append((cur, Y, pa[0], pa[1]))
        org, pbb = PA._place(kind, "R90", pa, anchor="B")
        syms.append((PA.SYM[kind][0], org, "R90", name, els[name][4]))
        cur = pbb[0]
        flags.append((cur, Y, net_out))
    x = cur
    for i, ref in enumerate([e[0] for e in els.values() if e[1] == "C"]):
        if i:
            nx = x + 96
            wires.append((x, Y, nx, Y))
            x = nx
        org, pbb = PA._place("C", "R0", (x, Y))
        syms.append(("cap", org, "R0", ref, els[ref][4]))
        flags.append((pbb[0], pbb[1], "0"))
    out = ["Version 4", "SHEET 1 %d 420" % (x + 200)]
    out += ["WIRE %d %d %d %d" % w for w in wires]
    out += ["FLAG %d %d %s" % f for f in flags]
    for sym, org, rot, name, val in syms:
        out += ["SYMBOL %s %d %d %s" % (sym, org[0], org[1], rot), "SYMATTR InstName %s" % name, "SYMATTR Value %s" % val]
    out.append("TEXT 32 32 Left 2 ; hot plug of the 12 V input, %s node (hotplug_circuit.py)" % key)
    out.append("TEXT 32 392 Left 2 !.tran 0 %s 0 %s" % (_num(t_stop(key)), _num(t_stop(key) / 2000)))
    return "\n".join(out) + "\n"


def paths(key):
    return SIM / f"hotplug_{key}.cir", SIM / f"hotplug_{key}.asc"


def build():
    bad = I.check_expected()
    if bad:
        sys.exit("netlist differs from the model: " + "; ".join(bad))
    return {p: text for key in CIRCUITS for p, text in zip(paths(key), (cir_text(key), asc_text(key)))}


def headlines(snap):
    """One row per file: its size and a short hash, so a changed circuit shows as changed beside the committed one."""
    import hashlib  # noqa: PLC0415
    out = []
    for name, text in sorted(snap.items()):
        out += [(f"{name}: lines", len(text.splitlines()), ""), (f"{name}: hash", hashlib.sha1(text.encode()).hexdigest()[:8], "")]
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="hotplug_circuit", here=HERE, build=build, check=lambda d: True, headlines=headlines,
                      snapshot=lambda texts: texts, files=lambda d: d)


if __name__ == "__main__":
    sys.exit(main())
