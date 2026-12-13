"""ana-05 step 2: the paths of supply noise from a buck (or the 12 V input) to every sensitive supply pin of the 2-RX board, as
netlist-driven AC models: a rail source, the regulator by its supply-rejection curve, the capacitors with ESR, ESL and DC-bias
derating, the ferrite beads from the vendors' SPICE models. Each path is solved twice: here, by nodal analysis in numpy (every
combination of the corners, so the worst is found), and in LTspice (`paths_sim.py`, the typical corner and the worst corner of each
tap, one netlist and one `.asc` per path); a test compares the two.

The paths (netlist refdes; nothing below is typed from the schematic except the lists of series parts the path follows, and
tests/test_supply_noise.py compares each with the netlist export):

  3V0     3V8 -> U20 -> /3V0 -> FB3 VCO U10, FB5 gain block U9, FB7 U13, FB6 + L2 LNA U11, FB8 + L4 LNA U16
  3V3A    3V8 -> U24 -> /3V3A -> ADF4158 U1 (AVDD, DVDD) and the LT6232 U45
  5V      5V6 -> U22 -> /5V -> FB2 ADF4158 VP (charge pump), FB13 mixer U29 and its IF pull-ups R51 to R54, FB4 PA U14
  10V     12 V -> U21 -> /10V -> U7 (TLV172 of the tune line)
  ADC3V0  3V8 -> U39 (LP5907-3.0) -> /fpga/adc/3V0 -> LTC2292 U8
  3V3D    3V8 -> U25 -> /3V3D -> FB1 -> TCXO Y2 and clock buffer U6 (finding P5); FB12, FB14 -> FT2232H U33 VPHY, VPLL (ana-05 audit)
  1V8     3V8 -> U23 -> /1V8 -> FPGA U30 VCCAUX / VCCADC, supervisor U51 (ana-05 audit)

The source. For a buck path the rail node carries the buck's output capacitors (every capacitor of the net, derated) and a current
source injects 1 A (`IINJ`); the result at a tap is a transfer impedance
(ohm, V per A of ripple current) that step 1's harmonic currents multiply. For the 12 V path the source is the same: a current (the input-current fundamental of each buck at each frequency of
its range, `sim/sources.json` input_12v `currents`) injected into the /power/12V node, which carries every capacitor the netlist puts on that net
(derated, ESR and ESL, at the tolerance corner), and the result at the tap is a transfer impedance. The model value therefore includes
the node's whole capacitance; `level_bound_v` of a tone row is the ripple of the local capacitors only (sources.py `v1_local_v`) carried the
same way to the tap: an upper bound that holds if the layout isolates those capacitors from the rest of the node.

The regulator. U20, U39 (LP5907), U22, U24, U25 (LD39200) and U21 (TPS7A4901) are an ideal voltage source, the input rail through the
sheet's supply-rejection curve (a frequency-dependent gain, LTspice `E ... FREQ`), with the output capacitors of the sheet's own
test already inside the curve. Their output impedance is not published (no curve in the three sheets): the source is ideal, which
can only raise the ripple downstream of a bead (`test_ideal_regulator_output_is_the_bound`). The curves are read from the sheets'
graphs (psrr.py of analysis 20 for the LP5907: p.5 and Fig. 5-20 p.10; ld39200 Fig. 17 p.12; tps7a49 Fig. 18 p.9), each with its
reading error, applied against the part in the worst case; above the last point of a graph the last reading is held for a factor
HOLD (the buck band tops out at 1.25 MHz) and the rejection is 0 dB beyond: the bound, flagged on the tone.

Capacitors. Per lump of identical parts (same value and part number on a net): minimum = nominal x (1 + DC-bias change at the
rail's highest voltage) x (1 - tolerance) x (1 - class band); typical = nominal with the bias change for the one part that has a
vendor curve (CL21A106KAYNNNE, ana-01) and nominal for the others; maximum = nominal x (1 + tolerance)(1 + class band). The bias
curve of that part is applied to the other X5R and X7R parts at the minimum (assumed: a smaller-valued part of the same dielectric
loses less, so it is an upper bound on the loss); C0G parts take no bias change. ESR is 3 to 10 mohm per part (the sheet's plot, see
bucks.py), ESL from the Murata series-mode S-parameters of the 10 nF C0G on file (its resonance) and twice that as the upper end
(assumed for the larger case sizes: no vendor file; flagged). Search for the worst corner: every combination of the three states of
each net's capacitors, ESR and ESL (both ends), one bead scale for all beads (0.75, 1, 1.25: the Murata sheet's +-25 % tolerance of the
impedance) and the regulator curve (typical, reading error): 17 496 corners for the 3V0 path. A resonance can sit between those states, so
the best corners then take a seeded random sample over the continuous ranges and a one-flag-at-a-time refinement (capacitors of each net
from minimum to maximum, ESR, ESL, the scale of each bead on its own); the 300-sample test of tests/test_supply_noise.py shows the result
is not exceeded by independent random bead scales.

Beads. The vendors' models (Murata .mod for FB1 to FB8, FB13; a bead's impedance is scaled by the tolerance); they are small-signal
models at 0 A and 25 C (their own header): the fall of impedance with the DC current is not in them.

Corners. The worst combination is found: every state of every net's capacitors x ESR x ESL x bead scale x regulator curve (typical
and the reading error), at the tones of each case of step 1 (typical; worst over tolerance, supply and ambient; worst at the local
temperature of the typical board; of the worst-case board). The network corners are the same in the three worst cases (the class band
covers the ambient range and the local temperatures stay inside every rating, ana-01); the tones differ.

Run: ./run --native python3 analysis/35_supply_noise/paths.py [--check] [--show] [--verbose] [--set NAME=VALUE]
     ./run --sim-batch python3 -u analysis/35_supply_noise/paths_sim.py          (LTspice, the cases written here)
"""
import functools
import hashlib
import itertools
import json
import math
import pathlib
import re
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
for p in (ROOT / "analysis" / "31_power", ROOT / "analysis" / "20_adc_2rx_apply", HERE):
    sys.path.insert(0, str(p))
import bucks as B  # noqa: E402
import regulators as RG  # noqa: E402
import psrr as ADCPSRR  # noqa: E402
import sources as S  # noqa: E402

DATA = whatif.data_dir(HERE)
OUT = DATA / "sim" / "paths.json"
SOURCES = DATA / "sim" / "sources.json"
NL = B.NL
VENDOR = ROOT / "datasheets" / "files"

# ---- the paths: the series parts each follows (checked against the netlist by the test) -----------------------------------
PATHS = {
    "3V0": dict(rail="3V8", reg="U20", series=["FB3", "FB5", "FB6", "FB7", "FB8", "L2", "L4"],
                title="3V8, U20 (LP5907-3.0), 3V0 and the beads to the VCO, LNAs and gain blocks"),
    "3V3A": dict(rail="3V8", reg="U24", series=[], title="3V8, U24 (LD39200) and 3V3A to the ADF4158 and the LT6232"),
    "5V": dict(rail="5V6", reg="U22", series=["FB2", "FB13", "FB4"],
               title="5V6, U22 (LD39200), 5 V and the beads to the PLL charge pump, the mixer and the PA"),
    "10V": dict(rail="12V", reg="U21", series=[], title="12 V, U21 (TPS7A4901) and 10 V to the tune-line amplifier U7"),
    "ADC3V0": dict(rail="3V8", reg="U39", series=[], title="3V8, U39 (LP5907-3.0) and the ADC supply of the LTC2292"),
    "3V3D": dict(rail="3V8", reg="U25", series=["FB1", "FB12", "FB14"],
                 title="3V8, U25 (LD39200 3.3 V), 3V3D, FB1 to the TCXO and the clock buffer (P5), FB12 and FB14 to the FT2232H's PHY and PLL"),
    "1V8": dict(rail="3V8", reg="U23", series=[], title="3V8, U23 (LD39200) and 1V8 to the FPGA's VCCAUX and VCCADC and the supervisor U51"),
}
PULLUPS = "/mixer/IF"           # resistors whose other pin is on a net starting with this are the mixer's IF pull-ups
BEAD_MPN = {"BLM18PG181SN1D": "murata/blm18pg181sn1d.mod", "BLM18KG221SN1D": "murata/blm18kg221sn1d.mod"}
BEAD_TOL = 0.25                 # murata-blm18pg181sn1d-datasheet, the impedance tolerance of the BLM18PG181SN1D row (+-25 %)
BEAD_SCALES = (1 - BEAD_TOL, 1.0, 1 + BEAD_TOL)
RINJ = 1.0                      # ohm: the injected current is 1 A, so the transfer impedance is V(tap) / 1 A (a scale kept for the formulas)
ESR_RANGE = RG.MLCC_ESR         # ohm per part, bucks.py: the Samsung plot reads 3 to 5 mohm near 1 MHz, 10 mohm is a bound
TIE_RES = 1e-6                  # relative resolution of the figure of merit when corners are ranked: levels closer than this are a tie (the model's
                                # inputs are good to percent; 1e-6 is far below that and far above the 1e-16 of floating-point order)
HOLD = 1.25                    # the last reading of a rejection graph is held up to this factor above its last frequency
GRID = np.logspace(3, 8, 101)   # Hz, the transfer-function plot grid: 1 kHz to 100 MHz, 20 per decade
HARMONICS = S.HARMONICS
STATES = ("min", "typ", "max")
BAND = (0.9 * S.FSW["min"], 1.05 * S.FSW["max"])      # Hz: the buck tones (0.95 to 1.25 MHz) with one grid step of margin
ZOUT_TABLE = (0.0, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0)   # ohm: the regulator output resistance of the what-if table (not published)
CASES = ("typ", "ambient", "local_typ", "local_worst")

# ---- regulator rejection tables: (Hz, gain in dB), reading error (dB), source ---------------------------------------------------
_L = ADCPSRR.LDO["LP5907-3.0"]["psrr_readings_dB"]            # readings of Fig. 5-20 p.10 at 0.95 ... 4.4 MHz
LP5907 = dict(points=[(1e3, -82.0), (1e4, -65.0), (1e5, -60.0)] + [(float(k.split()[0]) * 1e6, v) for k, v in _L.items()],
              unc_db=1.5, src="ti-lp5907-datasheet p5 (90/82/65/60 dB at 100 Hz, 1, 10, 100 kHz, 20 mA) and Fig. 5-20 p10, read on a "
                              "600 dpi render by analysis/20_adc_2rx_apply/psrr.py (+-1.5 dB), VIN 3.7 V, VOUT 2.8 V, 20 to 250 mA, the "
                              "least rejection over the curves; the board runs 3.8 V to 3.0 V",
              note="the 1 to 100 kHz points are the 20 mA values of the table, the curves of 250 mA are lower")
LD39200 = dict(points=[(1e3, -66.0), (1e4, -63.5), (2e4, -63.0), (1e5, -47.5), (2e5, -45.5), (6e5, -43.5), (1e6, -41.0)],
               unc_db=1.5, src="st-ld39200-datasheet Fig. 17 p12 (SVR vs frequency, VIN 2.3 V and 4.0 V + ripple, 100 Hz to 1 MHz), read on "
                               "a 400 dpi render, the lower of the two curves, +-1.5 dB; the graph ends at 1 MHz",
               note="the board's 3V8 or 5V6 input is 0.5 to 1.6 V above the output, the graph's 4.0 V input is 0.7 V above 3.3 V")
TPS7A49 = dict(points=[(1e3, -68.0), (1e4, -59.0), (1e5, -52.0), (2.5e5, -62.0), (4e5, -48.0), (5e5, -43.0), (1e6, -34.0), (2e6, -29.0),
                       (3e6, -23.7), (4e6, -19.7), (5e6, -15.5), (6.3e6, -8.0), (1e7, -1.5)],
               unc_db=3.0, src="ti-tps7a49-datasheet Fig. 18 p9 (PSRR vs CFF, 10 nF curve; VOUT 5 V, VIN 6.2 V, IOUT 150 mA, COUT 10 uF, "
                               "CNR/SS 10 nF), read on a 400 dpi render, +-3 dB (the slope above 1 MHz is steep)",
               note="U21 runs 12 V to 10 V at the load of the TLV172, the graph at 6.2 V to 5 V and 150 mA; the 250 kHz peak is the "
                    "regulator's own loop")
CURVES = {"LP5907": LP5907, "LD39200": LD39200, "TPS7A49": TPS7A49}


def psrr_points(reg, state):
    """[(Hz, dB)] of a regulator's rejection curve as the model uses it: typical, or `worst` with the reading error added (<= 0 dB)."""
    c = CURVES[RG.REGS[reg]["family"]]
    shift = c["unc_db"] if state == "worst" else 0.0
    pts = [(f, min(0.0, g + shift)) for f, g in c["points"]]
    f_last, g_last = pts[-1]
    pts += [(f_last * HOLD, g_last), (f_last * HOLD * 1.04, 0.0), (1e10, 0.0)]
    return [(1.0, pts[0][1])] + pts


def psrr_gain(table, f):
    """Linear gain of the table at f (Hz): dB linear in log f, the way LTspice interpolates a FREQ table."""
    t = np.asarray(table, float)
    return 10 ** (np.interp(np.log10(f), np.log10(t[:, 0]), t[:, 1]) / 20)


# ---- parts from the netlist -----------------------------------------------------------------------------------------------
def cap_params(mpn):
    """(tolerance, class band, bias applies) of a capacitor part number: Samsung CLxxA/B/C, Fenghua 0402CG, Murata GRM...C1H."""
    m = re.match(r"CL\d\d([ABC])\d{3}([JKM])", mpn)
    if m:
        cls, tol = m.group(1), {"J": 0.05, "K": 0.10, "M": 0.20}[m.group(2)]
        return tol, (0.0 if cls == "C" else B.X5R_TCC), cls != "C"           # X5R and X7R are both +-15 % (samsung sheet)
    m = re.match(r"(0402CG\d{3}|GRM\d{4}C1H\d{3})([JK])", mpn)
    if m:
        return {"J": 0.05, "K": 0.10}[m.group(2)], 0.0, False            # C0G: tolerance letter, no class band, no bias change
    raise ValueError(f"capacitor part number {mpn!r} is not one this model knows")


def shunt_caps(net):
    """The capacitors from `net` to ground, as [(ref, mpn, farads)]."""
    out = []
    for ref, pin in sorted(NL.nets[net], key=lambda x: (len(x[0]), x[0])):
        if ref[0] != "C" or NL.comps[ref]["value"] == "DNP":
            continue
        if [n for k, n in NL.byref[ref].items() if k != pin] == ["GND"]:
            out.append((ref, NL.comps[ref]["mpn"], B.netlist.farads(NL.comps[ref]["value"])))
    return out


Q_OF = {"min": 0.0, "typ": 0.5, "max": 1.0}


def cap_value(st, q):
    """Capacitance of a part at a position q in [0, 1] (or a state name): min at 0, typ at 0.5, max at 1, linear between."""
    q = Q_OF[q] if isinstance(q, str) else q
    return st["min"] + (st["typ"] - st["min"]) * q / 0.5 if q <= 0.5 else st["typ"] + (st["max"] - st["typ"]) * (q - 0.5) / 0.5


def cap_states(mpn, c_f, v_hi, v_typ):
    """{min, typ, max} capacitance of one part (F), the rules of the module docstring."""
    tol, cls, bias_applies = cap_params(mpn)
    curve = mpn == B.BIAS_CURVE_MPN
    lo = c_f * (1 + (B.bias_change(v_hi) if bias_applies else 0.0)) * (1 - tol) * (1 - cls)
    typ = c_f * (1 + B.bias_change(v_typ)) if curve else c_f
    return dict(min=lo, typ=typ, max=c_f * (1 + tol) * (1 + cls))


def esl_from_murata():
    """ESL (H) of the 10 nF C0G 0402 from its series-mode S-parameters: Z = 2 Z0 (1 - S21) / S21, ESL = 1 / ((2 pi f_res)^2 C) at the
    minimum of |Z|."""
    f, z = [], []
    for line in (VENDOR / "murata" / "grm1555c1h103je01d.s2p").read_text().splitlines():
        if not line.strip() or line[0] in "!#":
            continue
        v = [float(x) for x in line.split()]
        s21 = complex(v[3], v[4])
        f.append(v[0])
        z.append(2 * 50.0 * (1 - s21) / s21)
    f, z = np.array(f), np.array(z)
    i = int(np.argmin(np.abs(z)))
    return 1.0 / ((2 * math.pi * f[i]) ** 2 * 10e-9), float(f[i]), float(abs(z[i]))


ESL_LO, F_RES, Z_MIN = esl_from_murata()
ESL_RANGE = (ESL_LO, 2 * ESL_LO)       # the upper end is assumed (larger case sizes: no vendor file)


@functools.lru_cache(maxsize=None)
def read_subckt(path):
    """[(letter, name, n1, n2, value)] and the port names of the first subcircuit of a vendor .mod (Murata flat R, L, C)."""
    parts, ports, inside = [], None, False
    for line in (VENDOR / path).read_text().splitlines():
        t = line.split()
        if not t or t[0].startswith("*"):
            continue
        if t[0].upper() == ".SUBCKT":
            ports, inside = t[2:4], True
        elif t[0].upper().startswith(".ENDS"):
            break
        elif inside:
            parts.append((t[0][0].upper(), t[0], t[1], t[2], float(t[3])))
    return parts, ports


def bead_elements(ref, a, b, scale):
    """The vendor model of the bead of `ref` between nodes a and b, its impedance scaled (R, L x scale, C / scale)."""
    mpn = NL.comps[ref]["mpn"]
    parts, ports = read_subckt(BEAD_MPN[mpn])
    node = {ports[0]: a, ports[1]: b}
    nm = lambda n: node.get(n, "0" if n == "0" else f"{ref.lower()}_{n}")  # noqa: E731
    out = []
    for kind, name, n1, n2, v in parts:
        k = {"R": scale, "L": scale, "C": 1 / scale}[kind]
        out.append(dict(name=f"{kind}{ref}_{name[1:]}", kind=kind, nodes=(nm(n1), nm(n2)), value=v * k, ref=ref))
    return out


def node_of(net):
    return "0" if net == "GND" else re.sub(r"[^0-9a-z]+", "_", net.lower()).strip("_")


# ---- the network of one path ------------------------------------------------------------------------------------------------
def topology(key):
    """The nets, the series parts and the taps of a path, from the netlist."""
    p = PATHS[key]
    reg = RG.REGS[p["reg"]]
    start = reg["out_net"]
    nets, order, edges = {start}, [start], []
    todo = list(p["series"])
    while todo:
        progress = False
        for ref in list(todo):
            pins = NL.byref[ref]
            a, b = pins["1"], pins["2"]
            if a in nets or b in nets:
                src, dst = (a, b) if a in nets else (b, a)
                edges.append((ref, src, dst))
                if dst not in nets:
                    nets.add(dst)
                    order.append(dst)
                todo.remove(ref)
                progress = True
        if not progress:
            raise ValueError(f"{key}: {todo} do not connect to {start}")
    taps = {}
    for net in order:
        ics = sorted({r for r, _ in NL.nets[net] if r[0] in "UY" and r != p["reg"]})
        ics += sorted({r for r, _ in NL.nets[net] if r[0] == "R" and any(n.startswith(PULLUPS) for k, n in NL.byref[r].items()
                                                                          if n != net)})
        if ics:
            taps[net] = ics
    return dict(key=key, reg=p["reg"], in_net=reg["in_net"], start=start, order=order, edges=edges, taps=taps,
                rail=p["rail"], rail_net=(B.OUT_NET[p["rail"]] if p["rail"] in B.OUT_NET else reg["in_net"]))


def rail_voltage(net, topo):
    """(highest, typical) DC voltage of a net, V, for the DC-bias change of its capacitors."""
    if net == topo["rail_net"] and topo["rail"] in B.OUT_NET:
        v = B.vout_corners(topo["rail"], "local_worst")
        return v["max"], v["typ"]
    if net == topo["rail_net"]:                         # the 12 V input node: the input range of the requirements
        return B.VIN_MAX, B.VIN_TYP
    v = RG.vout_corners(topo["reg"], "local_worst")
    return v["max"], v["typ"]


_LUMPS = {}


def lumps(net, topo):
    """Identical parts of a net as lumps: [(name, refs, mpn, {state: farads of one part})]."""
    if (net, topo["key"]) not in _LUMPS:
        _LUMPS[(net, topo["key"])] = _lumps(net, topo)
    return _LUMPS[(net, topo["key"])]


def _lumps(net, topo):
    hi, typ = rail_voltage(net, topo)
    groups = {}
    for ref, mpn, c in shunt_caps(net):
        groups.setdefault((mpn, c), []).append(ref)
    out = []
    for (mpn, c), refs in groups.items():
        out.append((f"C{refs[0][1:]}x{len(refs)}", refs, mpn, cap_states(mpn, c, hi, typ)))
    return out


def corner_space(topo):
    """The independent flags of a path: the cap nets (3 states each), ESR, ESL (2), bead scale (3), regulator curve (2)."""
    cap_nets = [topo["rail_net"]] + [n for n in topo["order"] if shunt_caps(n) and (n != topo["start"])]
    return cap_nets


def elements(topo, corner):
    """The path's circuit for one corner: a list of dicts (name, kind, nodes, value, ref); the regulator is a `E` element with its table."""
    el = []
    add = lambda name, kind, a, b, v, ref="": el.append(dict(name=name, kind=kind, nodes=(a, b), value=v, ref=ref))  # noqa: E731
    esr, esl = corner["esr"], corner["esl"]

    def lump_set(net, tag, state=None):
        node = node_of(net)
        for name, refs, mpn, st in lumps(net, topo):
            n = len(refs)
            m1, m2 = f"{name}_a".lower(), f"{name}_b".lower()
            add(name, "C", node, m1, cap_value(st, state or corner["cap"][net]) * n, ",".join(refs))
            add("R" + name, "R", m1, m2, esr / n, ",".join(refs))
            add("L" + name, "L", m2, "0", esl / n, ",".join(refs))

    rail_node = node_of(topo["in_net"])
    lump_set(topo["rail_net"], "bank")                  # a buck, or the 12 V node: its bank on the net, a current injected into it
    add("IINJ", "I", "0", rail_node, "AC 1", "injection")
    zout = corner.get("zout", 0.0)
    out_node = node_of(topo["start"])
    if zout > 0:                                        # a what-if: the regulator's output resistance and the capacitors at its pin
        el.append(dict(name="EREG", kind="E", nodes=("reg_int", "0", rail_node, "0"),
                       value=psrr_points(topo["reg"], corner["psrr"]), ref=topo["reg"]))
        add("RZOUT", "R", "reg_int", out_node, zout, topo["reg"])
        lump_set(topo["start"], "regulator output", corner["cap"].get(topo["start"], "typ"))
    else:
        el.append(dict(name="EREG", kind="E", nodes=(out_node, "0", rail_node, "0"),
                       value=psrr_points(topo["reg"], corner["psrr"]), ref=topo["reg"]))
    for net in topo["order"][1:]:
        lump_set(net, "load")
    for ref, src, dst in topo["edges"]:
        if ref.startswith("FB"):
            sc = corner["bead"][ref] if isinstance(corner["bead"], dict) else corner["bead"]
            el += bead_elements(ref, node_of(src), node_of(dst), sc)
        else:                                           # a series inductor from the netlist value
            add(ref, "L", node_of(src), node_of(dst), B.netlist.henries(NL.comps[ref]["value"]), ref)
    return el


def nominal_corner(topo):
    nets = corner_space(topo)
    return dict(cap={n: "typ" for n in nets}, esr=math.sqrt(ESR_RANGE[0] * ESR_RANGE[1]), esl=(ESL_RANGE[0] + ESL_RANGE[1]) / 2,
                bead=1.0, psrr="typ")


def corner_list(topo):
    """Every combination of the independent flags: [(corner dict, flags tuple)]."""
    nets = corner_space(topo)
    out = []
    for caps in itertools.product(range(3), repeat=len(nets)):
        for esr, esl, bead, ps in itertools.product(ESR_RANGE, ESL_RANGE, BEAD_SCALES, ("typ", "worst")):
            out.append(dict(cap={n: STATES[i] for n, i in zip(nets, caps)}, esr=esr, esl=esl, bead=bead, psrr=ps))
    return out


# ---- the solver: nodal analysis, all corners at once ----------------------------------------------------------------------------
def solve(topo, corners, freqs, want=None):
    """Complex node voltages of the path for every corner and frequency: {node: array (corners, freqs)} (1 V at the source node)."""
    els = [elements(topo, c) for c in corners]
    nodes = sorted({n for e in els[0] for n in e["nodes"] if n != "0"})
    idx = {n: i for i, n in enumerate(nodes)}
    branches = [k for k, e in enumerate(els[0]) if e["kind"] in ("V", "E")]
    n_unk = len(nodes) + len(branches)
    C, F = len(corners), len(freqs)
    w = (2j * np.pi * np.asarray(freqs, float))[None, :]
    Y = np.zeros((C, F, n_unk, n_unk), complex)
    rhs = np.zeros((C, F, n_unk), complex)

    def stamp(a, b, y):
        for i, j, s in ((a, a, 1), (b, b, 1), (a, b, -1), (b, a, -1)):
            if i in idx and j in idx:
                Y[:, :, idx[i], idx[j]] += s * y

    for k, e0 in enumerate(els[0]):
        vals = [els[c][k]["value"] for c in range(C)] if e0["kind"] != "E" else None
        a, b = e0["nodes"][:2]
        if e0["kind"] == "R":
            stamp(a, b, (1.0 / np.array(vals))[:, None] * np.ones((1, F)))
        elif e0["kind"] == "C":
            stamp(a, b, w * np.array(vals)[:, None])
        elif e0["kind"] == "L":
            stamp(a, b, 1.0 / (w * np.array(vals)[:, None]))
        elif e0["kind"] == "I":
            if b in idx:
                rhs[:, :, idx[b]] += 1.0
            if a in idx:
                rhs[:, :, idx[a]] -= 1.0
        elif e0["kind"] in "VE":
            r = len(nodes) + branches.index(k)
            for n, s in ((a, 1), (b, -1)):
                if n in idx:
                    Y[:, :, idx[n], r] += s
                    Y[:, :, r, idx[n]] += s
            if e0["kind"] == "V":
                rhs[:, :, r] = 1.0
            else:
                g = np.stack([psrr_gain(els[c][k]["value"], np.asarray(freqs, float)) for c in range(C)])
                Y[:, :, r, idx[e0["nodes"][2]]] -= g
    x = np.linalg.solve(Y, rhs[..., None])[..., 0]
    return {n: x[:, :, i] for n, i in idx.items()}, els


# ---- the tones of step 1 ----------------------------------------------------------------------------------------------------------
def load_sources():
    return json.loads(SOURCES.read_text())


def tone_set(src, topo, case):
    """[(fundamental Hz, {n: current A}, source label, row of the source)] of a path: for a buck the worst points of the case at the three
    nominal frequencies (harmonics 1 to 5); for the 12 V node the input-current fundamental of each converter at each frequency of its range
    (sources.py `currents`; one frequency per row: source, path and effect are evaluated at the same one)."""
    out = []
    if topo["rail"] in B.OUT_NET:
        c = src["rails"][topo["rail"]]["cases"][case]
        pts = [c["point"]] if case == "typ" else [c[k] for k in ("worst_v1", "worst_pp", "worst_di")]
        for pt in pts:
            assert not pt["folded"], "a fold-back point would need the frequency of the fold"
            kinds = ("typ",) if case == "typ" else ("min", "typ", "max")
            for k in kinds:
                f = src["fsw_hz"][k]
                di = pt["di_pp_a"] * pt["f_hz"] / f
                out.append((f, {n: S.current_harmonic(di, pt["duty"], n) for n in HARMONICS}, None, None))
    else:
        for ref, rows in src["input_12v"]["cases"][case]["currents"].items():
            for r in rows:
                out.append((r["f_hz"], {1: r["i1_a"]}, ref, r))
    return out


def harmonics(topo):
    """The harmonics of each tone that are evaluated: five for a buck output, the fundamental of the input current for the 12 V node."""
    return HARMONICS if topo["rail"] in B.OUT_NET else (1,)


def tone_freqs(src, topo, case):
    """Every frequency at which the tones of the case are evaluated."""
    f = set()
    for t in tone_set(src, topo, case):
        f |= {n * t[0] for n in harmonics(topo)}
    return sorted(f)


def levels(src, topo, case, H, freqs):
    """Level at a tap for every corner, V peak: `H` (corners, freqs) the transfer impedance from the injection node (1 A) to the tap,
    `freqs` the frequencies of H. The largest single tone (source and path at the same frequency). Returns the level per corner and the
    tones."""
    fi = {round(f, 3): i for i, f in enumerate(freqs)}
    best = None
    detail = []
    for f0, ih, _ref, _row in tone_set(src, topo, case):
        lv = np.max([ih[n] * np.abs(H[:, fi[round(n * f0, 3)]]) * RINJ for n in harmonics(topo)], axis=0)
        best = lv if best is None else np.maximum(best, lv)
        detail.append((f0, ih))
    return best, detail


def tone_table(src, topo, case, Hc, freqs, psrr_state, Hr=None):
    """The per-tone levels of one corner (Hc: (freqs,), the transfer impedance to the tap): the table the report reads. For the 12 V node
    `Hr` is the same solution at the injection node itself: each row then also gives the ripple on the node (current x |Hr|, every capacitor
    of the net), the gain from the node to the tap, and `level_bound_v`, the ripple of the local capacitors only (sources.py v1_local_v)
    carried to the tap by that gain: the upper bound that holds if the layout isolates those capacitors from the rest of the node."""
    fi = {round(f, 3): i for i, f in enumerate(freqs)}
    rows = []
    for f0, ih, ref, srow in tone_set(src, topo, case):
        for n in harmonics(topo):
            f = n * f0
            i = fi[round(f, 3)]
            r = dict(n=n, f_hz=f, i_a=ih[n], z_ohm=abs(Hc[i]) * RINJ, level_v=ih[n] * abs(Hc[i]) * RINJ)
            if ref is not None:
                g = abs(Hc[i] / Hr[i])
                r.update(source=ref, z_node_ohm=abs(Hr[i]) * RINJ, v_node_v=ih[n] * abs(Hr[i]) * RINJ, gain_db=20 * math.log10(g),
                         v_local_bound_v=srow["v1_local_v"], level_bound_v=srow["v1_local_v"] * g)
            rows.append(r)
    return rows


def beyond_curve(topo, f_hz):
    """True when f lies above the regulator's graph by more than the hold factor (the 0 dB bound applies)."""
    return f_hz > CURVES[RG.REGS[topo["reg"]]["family"]]["points"][-1][0] * HOLD


def tone_total(src, topo, case, H, freqs):
    """The second figure of merit of a corner, for ties: the sum of the levels of every tone at the tap (V peak; `levels` keeps the largest
    one only). Two corners that tie on the largest tone but differ at the others (the two regulator-curve flavours differ at the tones
    inside the graph and agree beyond it) are told apart by this: the corner that is worse at the other tones is the worse corner."""
    fi = {round(f, 3): i for i, f in enumerate(freqs)}
    tot = np.zeros(H.shape[0])
    for f0, ih, _ref, _row in tone_set(src, topo, case):
        for n in harmonics(topo):
            tot = tot + ih[n] * np.abs(H[:, fi[round(n * f0, 3)]]) * RINJ
    return tot


def _key(x):
    x = np.asarray(x, dtype=float)
    return np.round(x / max(float(np.max(x)), 1e-300) / TIE_RES).astype(np.int64)


def rank(lv, sec=None):
    """Corner indices from the worst down, deterministic and independent of the numpy version. The order of corners is by the level `lv`
    rounded to `TIE_RES` of the largest; corners that tie are ordered by `sec` (the sum of all tone levels, `tone_total`) rounded the same
    way, larger first; corners that still tie keep the order of the list (a fixed order: `corner_list`, or the order the candidates were
    made). Rounding makes 1e-16 differences of floating-point order (numpy 1.x against 2.x) irrelevant."""
    keys = [np.arange(len(lv))]
    if sec is not None:
        keys.append(-_key(sec))
    keys.append(-_key(lv))
    return np.lexsort(tuple(keys))


def beats(new, old):
    """True when `new` is larger than `old` by more than the tie resolution (a tie keeps the earlier corner)."""
    return new - old > TIE_RES * abs(old)


def better(v, s, bv, bs):
    """A corner with largest-tone level `v` and tone sum `s` is worse than the held one (`bv`, `bs`) when it beats it on the level, or ties
    on the level and beats it on the sum."""
    return beats(v, bv) or (not beats(bv, v) and beats(s, bs))


def refine(topo, src, case, tap, corner, freqs, steps=30, k=13):
    """Continuous search around a corner: the capacitors of each net (position 0 to 1), ESR, ESL and the scale of each bead take k values
    across their range, one flag at a time; the best single change is adopted until none improves. A resonance can sit between the three
    states of the grid search, so the worst corner of a tap is looked for between them. Returns (corner, level, tone sum)."""
    beads = [r for r, _, _ in topo["edges"] if r.startswith("FB")]
    cur = dict(corner, cap=dict(corner["cap"]), bead={r: (corner["bead"][r] if isinstance(corner["bead"], dict) else corner["bead"])
                                                      for r in beads})
    node = node_of(tap)

    def level(cs):
        V, _ = solve(topo, cs, freqs)
        return levels(src, topo, case, V[node], freqs)[0], tone_total(src, topo, case, V[node], freqs)

    best, best_s = (float(x[0]) for x in level([cur]))
    ranges = [("cap", n, np.linspace(0, 1, k)) for n in cur["cap"]] + [("esr", None, np.linspace(*ESR_RANGE, k)),
                                                                       ("esl", None, np.linspace(*ESL_RANGE, k))]
    ranges += [("bead", r, np.linspace(BEAD_SCALES[0], BEAD_SCALES[-1], k)) for r in beads]
    for _ in range(steps):
        cand = []
        for kind, name, vals in ranges:
            for v in vals:
                c = dict(cur, cap=dict(cur["cap"]), bead=dict(cur["bead"]))
                if kind == "cap":
                    c["cap"][name] = float(v)
                elif kind == "bead":
                    c["bead"][name] = float(v)
                else:
                    c[kind] = float(v)
                cand.append(c)
        lv, sec = level(cand)
        i = int(rank(lv, sec)[0])
        if not beats(lv[i], best):
            break
        best, best_s, cur = float(lv[i]), float(sec[i]), cand[i]
    return cur, best, best_s


def search(topo, src, case, tap, starts, freqs, n_random=300, seed=11):
    """Worst corner of a tap: the best of a seeded random sample over the continuous ranges (every flag of the corner free,
    the regulator curve at the starts' choice) and of the start corners, each refined by `refine`."""
    rng = np.random.default_rng(seed)
    beads = [r for r, _, _ in topo["edges"] if r.startswith("FB")]
    base = starts[0]
    rand = [dict(base, cap={n: float(rng.uniform()) for n in base["cap"]}, esr=float(rng.uniform(*ESR_RANGE)),
                 esl=float(rng.uniform(*ESL_RANGE)), bead={r: float(rng.uniform(BEAD_SCALES[0], BEAD_SCALES[-1])) for r in beads})
            for _ in range(n_random)]
    V, _ = solve(topo, rand, freqs)
    lv = levels(src, topo, case, V[node_of(tap)], freqs)[0]
    sec = tone_total(src, topo, case, V[node_of(tap)], freqs)
    pool = list(starts) + [rand[i] for i in rank(lv, sec)[:3]]
    best = None
    for s in pool:
        c, v, vs = refine(topo, src, case, tap, s, freqs)
        if best is None or better(v, vs, best[1], best[2]):
            best = (c, v, vs)
    return best[:2]


# ---- the whole analysis ------------------------------------------------------------------------------------------------------------
def netlist_text(topo, corner, title):
    el = elements(topo, corner)
    out = [f"* ana-05 {title}", "* every R, L, C is named for the part it stands for; EREG is the regulator's supply-rejection curve"]
    for e in el:
        a, b = e["nodes"][:2]
        if e["kind"] in "VI":
            out.append(f"{e['name']} {a} {b} {e['value']}")
        elif e["kind"] == "E":
            tab = " ".join("(%.6g,%.6g,0)" % (f, g) for f, g in e["value"])
            out.append(f"{e['name']} {a} {b} FREQ {{V({e['nodes'][2]})}} = {tab}")
        else:
            out.append(f"{e['name']} {a} {b} {e['value']:.6g}" + (" Rser=0" if e["kind"] == "L" else ""))   # LTspice adds 1 mohm to a bare L
    out += [".ac dec 40 1k 100Meg", ".end", ""]
    return "\n".join(out)


PINS = {"R": ((16, 16), (16, 96)), "L": ((16, 16), (16, 96)), "C": ((16, 0), (16, 64)), "V": ((0, 16), (0, 96)),
        "I": ((0, 0), (0, 80))}
SYMS = {"R": "res", "L": "ind", "C": "cap", "V": "voltage", "I": "current"}


# a two-pin E source (its FREQ table is the value; the control is V(rail) inside it, so the rail net is labelled by name)
E2_ASY = """Version 4
SymbolType CELL
LINE Normal 0 16 0 24
LINE Normal 0 88 0 96
CIRCLE Normal -32 24 32 88
LINE Normal -8 44 8 44
LINE Normal 0 36 0 52
LINE Normal -8 70 8 70
TEXT 0 56 Center 0 E
SYMATTR Value FREQ {V(in)} = (1,0,0)
SYMATTR Prefix E
PIN 0 16 NONE 0
PINATTR PinName +
PINATTR SpiceOrder 1
PIN 0 96 NONE 0
PINATTR PinName -
PINATTR SpiceOrder 2
"""
E2_SYMBOL = "sn_e2"


def drawing(topo, corner, title):
    """The path drawn with tools/asc_draw.py (ana-05 audit): one row for the rail with its bank and the injection, one for the regulator
    (a two-pin E source whose FREQ table is the rejection curve), then one row per bead or inductor from its source net, the bead's vendor
    network left to right (R1 with L1 across, R2 with L2, R3 with L3, R4; C1 from the port to the second node on its own segment), the
    capacitors of the far net hanging below as ESR-ESL chains. The rail and the regulator's output are labelled: where the output feeds
    nothing else in the path (10V, 1V8, 3V3A, ADC3V0), an unlabelled pin would be NC_01 in LTspice's netlist (the --readback finding of
    the ana-05 audit). Returns the asc_draw.Drawing; its elements come from the netlist text."""
    import asc_draw as AD
    text = netlist_text(topo, corner, title)
    els = AD.elements_from_netlist(text)
    dirs = AD.parse_netlist(text)[1]
    src = {e["name"]: e for e in elements(topo, corner)}
    for e in els:
        if e["kind"] == "E":
            e["symbol"] = E2_SYMBOL
        refs = src.get(e["name"], {}).get("ref", "")
        if e["kind"] == "C" and "," in refs:
            e["members"] = refs.split(",")
    rail = node_of(topo["in_net"])
    refs = sorted({r for x in src.values() for r in str(x.get("ref", "")).split(",") if re.match(r"^[A-Z]+\d+$", r)},
                  key=lambda r: (re.match(r"[A-Z]+", r).group(0), int(re.search(r"\d+", r).group(0))))
    D = AD.Drawing(els, title="ana-05 " + title, source="2-RX schematic (kicad/fmcw3.kicad_sch through analysis/31_power/netlist.py); "
                   + PATHS[topo["key"]]["title"], refs=refs, directives=dirs, symbols={E2_SYMBOL: E2_ASY}, labels=(rail, node_of(topo["start"])),
                   notes=["IINJ injects 1 A AC into the rail node: each tap's voltage is a transfer impedance (V per A of ripple current).",
                          "EREG is %s's supply rejection, V(out) = V(%s) x the FREQ table (dB, ideal output: the bound)." % (topo["reg"], rail),
                          "Each capacitor lump is C, its ESR and its ESL in series; beads are the vendor's network at 0 A, 25 C."])
    names = {e["name"] for e in els}

    def chains(net):
        return [(n, "R" + n, "L" + n) for n, _r, _m, _s in lumps(net, topo) if n in names]

    r = D.row("rail %s: its capacitors and the injected current" % topo["in_net"])
    r.start(rail).shunt("IINJ", *chains(topo["rail_net"]))
    r = D.row("regulator %s: its output %s" % (topo["reg"], topo["start"]))
    r.start(node_of(topo["start"])).shunt("EREG")
    if "RZOUT" in names:
        r.series("RZOUT").shunt(*chains(topo["start"]))
    for ref, a, b in topo["edges"]:
        r = D.row("%s from %s to %s%s" % (ref, a, b, " and its capacitors" if chains(b) else ""))
        r.start(node_of(a))
        if ref.startswith("FB"):
            r.series(f"R{ref}_1", across=(f"L{ref}_1",)).series(f"R{ref}_2", across=(f"L{ref}_2",))
            r.series(f"R{ref}_3", across=(f"L{ref}_3",)).series(f"R{ref}_4")
        else:
            r.series(ref)
        if chains(b):
            r.shunt(*chains(b))
        if ref.startswith("FB"):
            r.start(node_of(a)).series(f"C{ref}_1")
    return D


def asc_text(topo, corner, title):
    """The same circuit as a wired schematic (tools/asc_draw.py; the drawing checks itself against the netlist when it is made)."""
    return drawing(topo, corner, title).asc()


def parse_asc(text):
    """{name: (kind, nodes, value)} and the directive lines of an .asc written by asc_text."""
    flags, items, cur, direc = {}, [], None, []
    for line in text.splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "FLAG":
            flags[(int(t[1]), int(t[2]))] = t[3]
        elif t[0] == "SYMBOL":
            cur = {"sym": t[1], "org": (int(t[2]), int(t[3]))}
            items.append(cur)
        elif t[0] == "SYMATTR" and cur is not None:
            cur["name" if t[1] == "InstName" else "value"] = " ".join(t[2:])
        elif t[0] == "TEXT":
            body = line.split(None, 5)[5]
            if body.startswith("!"):
                direc += [x.lstrip("!") for x in body.split("\\n")]
    inv = {v: k for k, v in SYMS.items()}
    out = {}
    for it in items:
        kind = inv[it["sym"]]
        ox, oy = it["org"]
        out[it["name"]] = (kind, tuple(flags[(ox + dx, oy + dy)] for dx, dy in PINS[kind]), it["value"])
    return out, direc


def parse_cir(text):
    """{name: (kind, nodes, value)} and the directive lines of a netlist written by netlist_text."""
    out, direc = {}, []
    for line in text.splitlines():
        t = line.split()
        if not t or t[0].startswith("*") or t[0] == ".end":
            continue
        if t[0].startswith("."):
            direc.append(line.strip())
        elif t[0][0] == "E":
            direc.append(line.strip())
        elif t[0][0] in "VI":
            out[t[0]] = (t[0][0], (t[1], t[2]), " ".join(t[3:]))
        else:
            out[t[0]] = (t[0][0], (t[1], t[2]), " ".join(t[3:]))
    return out, direc


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def check_expected():
    """Strings that say what differs from what the model depends on (an empty list: nothing)."""
    bad = list(B.check_expected())
    for key, p in PATHS.items():
        if p["reg"] not in RG.REGS:
            bad.append(f"{key}: regulator {p['reg']} is not in analysis 31's table")
            continue
        reg = RG.REGS[p["reg"]]
        t = topology(key)
        for ref in p["series"]:
            if ref.startswith("FB") and NL.comps[ref]["mpn"] not in BEAD_MPN:
                bad.append(f"{ref}: bead MPN {NL.comps[ref]['mpn']!r} has no vendor model on file")
        if not NL.comps[p["reg"]]["mpn"].startswith(reg["mpn"][:7]):
            bad.append(f"{p['reg']}: MPN {NL.comps[p['reg']]['mpn']!r} differs from analysis 31's {reg['mpn']!r}")
        if not t["taps"]:
            bad.append(f"{key}: no integrated circuit on any net of the path")
        if p["rail"] not in B.OUT_NET:                  # the 12 V node: every capacitor the netlist puts on it is in the model (and no other)
            have = {r: NL.comps[r]["value"] for r, _m, _c in shunt_caps(t["rail_net"])}
            if have != S.I12.EXPECTED_RAIL_CAPS:
                bad.append(f"{key}: capacitors to ground on {t['rail_net']}: {sorted(have.items())} differ from analysis 31's "
                           f"{sorted(S.I12.EXPECTED_RAIL_CAPS.items())}")
            lumped = sorted(r for _n, refs, _m, _s in lumps(t["rail_net"], t) for r in refs)
            if lumped != sorted(have):
                bad.append(f"{key}: the model's capacitor lumps {lumped} are not the netlist's {sorted(have)} on {t['rail_net']}")
    return bad


def build():
    bad = check_expected()
    assert not bad, bad
    src = load_sources()
    out = dict(source="analysis/35_supply_noise/paths.py (ana-05 step 2); tones from sim/sources.json (step 1)",
               cases=B.CASE_TEXT, esl_h=dict(lo=ESL_RANGE[0], hi=ESL_RANGE[1], f_res_hz=F_RES, z_min_ohm=Z_MIN,
                                             src="murata grm1555c1h103je01d.s2p (series mode), 10 nF C0G 0402; the upper end is assumed"),
               esr_ohm=list(ESR_RANGE), bead_scales=list(BEAD_SCALES), bead_tol=BEAD_TOL, rinj_ohm=RINJ, hold=HOLD,
               regulators={k: dict(points=v["points"], unc_db=v["unc_db"], src=v["src"], note=v["note"]) for k, v in CURVES.items()},
               grid_hz=GRID.tolist(), paths={}, sim_cases={})
    for key in PATHS:
        res, sim_cases = build_path(key, src)
        out["paths"][key] = res
        out["sim_cases"].update(sim_cases)
    return out


def build_path(key, src):
    """One path of the module docstring solved over every corner: (result dict, {sim case name: ...}). `build` calls it for each path;
    tools that evaluate an option (options.py) call it with the module's elements or regulator curves replaced."""
    p = PATHS[key]
    topo = topology(key)
    corners = corner_list(topo)
    nom = nominal_corner(topo)
    taps = topo["taps"]
    cap_nets = corner_space(topo)
    res = dict(title=p["title"], regulator=p["reg"], family=RG.REGS[p["reg"]]["family"], rail=p["rail"], in_net=topo["in_net"],
               out_net=topo["start"], nets=topo["order"], series=[(r, a, b) for r, a, b in topo["edges"]],
               taps={}, n_corners=len(corners), cap_nets=cap_nets,
               lumps={n: [dict(name=x[0], refs=x[1], mpn=x[2], c_f=x[3]) for x in lumps(n, topo)]
                      for n in sorted(set(cap_nets) | {topo["start"]})}, cases={})
    freqs = np.array(sorted(set(sum((tone_freqs(src, topo, c) for c in CASES), []))))
    Hs = {tn: [] for tn in taps}
    for i in range(0, len(corners), 150):
        V, _ = solve(topo, corners[i:i + 150], freqs)
        for tn in taps:
            Hs[tn].append(V[node_of(tn)])
    Hs = {tn: np.concatenate(v, axis=0) for tn, v in Hs.items()}
    Vn, _ = solve(topo, [nom], freqs)
    is_buck = topo["rail"] in B.OUT_NET
    rail_n = node_of(topo["rail_net"])
    sc = RINJ
    unit = "ohm (V per A of ripple current)" if is_buck else "ohm (V per A of input current); tf_*_db are V/V from the 12 V node"
    tap_best = {}
    for tn, ics in taps.items():
        Hn = Vn[node_of(tn)][0]
        tap = dict(net=tn, refs=ics, tf_unit=unit, cases={})
        for case in ("typ", "ambient", "local_typ", "local_worst"):
            if case == "typ":
                lv, _d = levels(src, topo, case, Hn[None, :], freqs)
                k, Hc, corner = 0, Hn, nom
                Hr = Vn[rail_n][0]
            else:
                lv, _d = levels(src, topo, case, Hs[tn], freqs)
                order_ = rank(lv, tone_total(src, topo, case, Hs[tn], freqs))
                k = int(order_[0])
                starts = ([tap_best[tn]] if tn in tap_best else []) + [corners[i] for i in order_[:2]]
                corner, _lv = search(topo, src, case, tn, starts, freqs)
                tap_best.setdefault(tn, corner)
                Vc, _ = solve(topo, [corner], freqs)
                Hc = Vc[node_of(tn)][0]
                Hr = Vc[rail_n][0]
                lv, k = np.array([_lv]), 0
            rows = tone_table(src, topo, case, Hc, freqs, corner["psrr"], Hr)
            tap["cases"][case] = dict(level_v=float(lv[k]), corner=corner, corner_index=k, tones=rows,
                                      beyond_curve=[r["f_hz"] for r in rows if beyond_curve(topo, r["f_hz"])])
        res["taps"][tn] = tap
    res["resonance"], grid = resonance(topo, corners, nom, {tn: t["cases"]["ambient"]["corner"] for tn, t in res["taps"].items()})
    for tn, tap in res["taps"].items():
        g = grid
        one = lambda d: 1.0 if is_buck else d[rail_n]        # noqa: E731  the 12 V path's plot is the gain from its node to the tap
        nn = node_of(tn)
        tap["tf_typ_db"] = [round(20 * math.log10(abs(x) * sc), 3) for x in g["nom"][nn] / one(g["nom"])]
        tap["tf_worst_db"] = [round(20 * math.log10(abs(x) * sc), 3) for x in g["worst"][tn][nn] / one(g["worst"][tn])]
        tap["tf_tied_max_db"] = [round(float(x), 3) for x in 20 * np.log10(np.max(np.abs(g["tied"][nn] / one(g["tied"])), axis=0) * sc)]
        tap["tf_tied_min_db"] = [round(float(x), 3) for x in 20 * np.log10(np.min(np.abs(g["tied"][nn] / one(g["tied"])), axis=0) * sc)]
    sim_cases = {}
    cases = {"typ": nom}
    for tn in taps:
        cases["worst_" + node_of(tn)] = res["taps"][tn]["cases"]["ambient"]["corner"]
    for name, c in cases.items():
        sim_cases[f"{key}.{name}"] = dict(path=key, corner=c, sha=sha(netlist_text(topo, c, f"{key}.{name}")),
                                           taps=[node_of(t) for t in taps])
    return res, sim_cases


def resonance(topo, corners, nom, worst):
    """Does a bead and the capacitors behind it resonate? The transfer from the bead's input node to its output node over the grid,
    for the 36 tied corners (capacitors of all nets in one state, the other flags free): the largest gain (dB) and where. Also the
    grid solutions the plots need: the nominal corner, the worst corner of each tap, and the tied set."""
    nets = corner_space(topo)
    tied = []
    for st in STATES:
        for esr, esl, bead in itertools.product(ESR_RANGE, ESL_RANGE, BEAD_SCALES):
            tied.append(dict(cap={n: st for n in nets}, esr=esr, esl=esl, bead=bead, psrr="typ"))
    V, _ = solve(topo, tied, GRID)
    out = []
    for ref, src, dst in topo["edges"]:
        if not ref.startswith("FB"):
            continue
        r = 20 * np.log10(np.abs(V[node_of(dst)]) / np.abs(V[node_of(src)]))
        i = np.unravel_index(int(np.argmax(r)), r.shape)
        out.append(dict(bead=ref, mpn=NL.comps[ref]["mpn"], model=BEAD_MPN[NL.comps[ref]["mpn"]], from_net=src, to_net=dst,
                        peak_gain_db=float(r[i]), f_peak_hz=float(GRID[i[1]]), resonates=bool(r[i] > 0.1),
                        corner=dict(cap=tied[i[0]]["cap"], esr=tied[i[0]]["esr"], esl=tied[i[0]]["esl"], bead=tied[i[0]]["bead"]),
                        band_peak_db=float(r[:, (GRID >= BAND[0]) & (GRID <= BAND[1])].max())))
    zt = {}
    for z in ZOUT_TABLE:
        tz = [dict(c, zout=z) for c in tied]                # peak gain from the regulator's ideal output to the tap
        Vz, _ = solve(topo, tz, GRID)
        for o in out:
            ref_node = "reg_int" if z > 0 else node_of(topo["start"])      # the regulator's ideal output
            r = 20 * np.log10(np.abs(Vz[node_of(o["to_net"])]) / np.abs(Vz[ref_node]))
            o.setdefault("peak_db_vs_zout", {})[f"{z:g}"] = float(r.max())
    for o in out:
        ok = [z for z in ZOUT_TABLE if z > 0 and o["peak_db_vs_zout"][f"{z:g}"] <= 0.1]
        o["zout_damps_ohm"] = min(ok) if ok else None
    Vn, _ = solve(topo, [nom], GRID)
    grid = dict(nom={n: v[0] for n, v in Vn.items()}, tied=V, worst={})
    for tn, c in worst.items():
        Vw, _ = solve(topo, [c], GRID)
        grid["worst"][tn] = {n: v[0] for n, v in Vw.items()}
    return out, grid


def _round(x, sig=14):
    if isinstance(x, float):
        return float(f"{x:.{sig}g}")
    if isinstance(x, dict):
        return {k: _round(v, sig) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_round(v, sig) for v in x]
    return x


def dumps(d):
    """The committed JSON of a model: whatif.dumps with every float rounded to 14 significant digits, so the last digits of a sum
    (which differ between numpy/BLAS versions by 1e-16 relative) do not make the committed data differ from one interpreter to another."""
    return whatif.dumps(_round(d))


def files(d):
    out = {OUT: dumps(d)}
    for key in PATHS:
        topo = topology(key)
        out[DATA / "sim" / f"paths_{key}.cir"] = netlist_text(topo, nominal_corner(topo), f"{key} typical corner")
        out[DATA / "sim" / f"paths_{key}.asc"] = asc_text(topo, nominal_corner(topo), f"{key} typical corner")
    out[DATA / "sim" / f"{E2_SYMBOL}.asy"] = E2_ASY          # the symbol of EREG, beside the drawings (LTspice reads it from there)
    cases = {}
    for name, sc in d["sim_cases"].items():
        topo = topology(sc["path"])
        cases[name] = netlist_text(topo, sc["corner"], name)
    out[DATA / "sim" / "paths_cases.json"] = json.dumps(cases, indent=1) + "\n"
    return out


def check(d):
    assert not check_expected()
    for key, p in d["paths"].items():
        for tn, tap in p["taps"].items():
            lv = [tap["cases"][c]["level_v"] for c in CASES]
            assert lv[0] <= min(lv[1:]) * (1 + 1e-9), (key, tn, "typical above a worst case", lv)
        for r in p["resonance"]:
            assert math.isfinite(r["peak_gain_db"])
    return True


def show(d):
    for key, p in d["paths"].items():
        print(f"{key}: {p['title']} ({p['n_corners']} corners)")
        for tn, tap in p["taps"].items():
            lv = {c: tap["cases"][c]["level_v"] for c in CASES}
            print(f"   {tn:18s} {','.join(tap['refs'])[:40]:40s} " + "  ".join(f"{c} {v * 1e6:9.3f} uV" for c, v in lv.items()))
        for r in p["resonance"]:
            print(f"   {r['bead']} ({r['mpn']}): peak gain behind the bead {r['peak_gain_db']:+.2f} dB at {r['f_peak_hz'] / 1e6:.2f} MHz"
                  f" -> {'RESONATES' if r['resonates'] else 'no resonance'}")


def headlines(d):
    out = []
    for key, p in d["paths"].items():
        for tn, tap in p["taps"].items():
            c = tap["cases"]
            out += [(f"{key} {tn}: level, typical", c["typ"]["level_v"] * 1e6, "uV"),
                    (f"{key} {tn}: level, worst over tolerance, supply, ambient", c["ambient"]["level_v"] * 1e6, "uV"),
                    (f"{key} {tn}: level, worst at the local temperature", c["local_worst"]["level_v"] * 1e6, "uV")]
        for r in p["resonance"]:
            out.append((f"{key} {r['bead']}: peak gain behind the bead", r["peak_gain_db"], "dB"))
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="paths", here=HERE, build=build, check=check, headlines=headlines, files=files, show=show)


if __name__ == "__main__":
    sys.exit(main())
