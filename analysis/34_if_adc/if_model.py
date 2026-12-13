"""ana-04 step 1: the IF chain of the 2-RX board, from the mixer output to the ADC pins, as one model.

    ./run --native python3 analysis/34_if_adc/if_model.py [--check] [--show] [--set REF=VALUE ...]

What it is (kicad/ netlist of the 2-RX, read headless by analysis/31_power/netlist.py when this file runs; no part value is
typed here):

    ADL5802 IF port (U29, one channel) -> R54/R53 49.9 pull-ups to 5VF -> 0 ohm links -> L13/L12 -> C13 across -> C16/C9 DC
    block -> R28/R26 1 k -> U45B/U45A (LT6232, inverting, R30/R29 10 k with C34/C33 5 pF, + inputs on /ADC_VCMB) -> 0 ohm links
    -> R97/R99 49.9 ohm -> C163/C165 100 pF to GND and C164 across -> U8 (LTC2292) AINA+/-.     Channel B (RX1) is the same
    network through R51/R52, L15/L14, C36, C38/C37, R38/R31, U45D/U45C, R40/R39, C40/C39, R100/R98, C168/C166, C167 into AINB+/-,
    its + inputs on /ADC_VCMA (the upstream cross, kept).

What it holds (the netlist is the source; the roles of the refdes are in CH):
  check_netlist()   every refdes the model uses exists, has the value and the MPN code the model expects, and sits on the nets
                    of the circuit it is drawn in: a part that changes, moves or goes missing fails here, and the tests too.
  values()          the part values at a corner: typical, or each tolerance group at its +/- end (the tolerance letter of the MPN,
                    the temperature coefficient from the sheet applied at the corner's temperature).
  gain()            an analytic (nodal, complex) solve of the differential half circuit: the second method the tests compare
                    LTspice with, and the envelope over every sign combination of the corner groups (found, not assumed).
  netlist_text()    the same circuit as an LTspice netlist; asc_text() the same elements as a schematic (sim/if_chain.asc).

Reference of every gain here (one source-impedance model): the voltage the mixer would deliver into its reference load,
200 ohm differential (adi-adl5802-datasheet p4 footnote 4, the load of its 5.67 dB voltage conversion gain), V200. The mixer
output is the Norton source that follows from that: a current source with the internal leg resistance of the sheet in parallel
with the board's 49.9 ohm pull-up; the gain is V(ADC pins, differential) / V200. The 0 ohm links are the sheet's "< 50 mohm"
(dk-0402wgf0000tce p5), the sampling-switch on-resistance is an assumption (adc_numbers.RON_ASSUMED_OHM).
"""
from __future__ import annotations

import importlib.util
import itertools
import math
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402
whatif.early(__doc__)           # --help, and the relaunch with the --set overrides read at import (the netlist values)
import adc_numbers as AN  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


NET = _load("ana04_netlist", ROOT / "analysis" / "31_power" / "netlist.py")
RX = _load("ana04_rxdata", ROOT / "analysis" / "33_rf_chain" / "rxdata.py")      # the mixer's IF stage figures, one source

ADL = "adi-adl5802-datasheet"
LT = "adi-lt6232-datasheet"

# ---- datasheet constants of the parts that are not the ADC (written once, imported by the sim and the tests) -----------------
V200_LOAD_OHM = RX.ADL_TABLE["z_load_ohm"]                 # adl5802 p4 fn 4: the 200 ohm differential load of the 5.67 dB gain
R_INT_LEG_TYP = RX.ADL_R_OUT_DIFF_OHM / 2                  # adl5802 p10 Fig 23: 255 ohm differential, flat below 100 MHz, per leg
R_INT_LEG_LOW = RX.ADL_R_INT_LEG_OHM                       # adl5802 p24: "a pair of 100 ohm resistors to the positive supply"
R_INT_LEG_HIGH = (RX.ADL_R_OUT_DIFF_OHM + 10.0) / 2        # Fig 23 read to +-10 ohm
R_OLD_MODELS_LEG = 120.0                                   # analyses 11 and 16: 240 ohm differential at 200 MHz (adl5802 p3) / 2
R_ZERO = 0.05                                              # dk-0402wgf0000tce p5: jumper resistance < 50 mohm (the 0 ohm links)
LT_GBW_HZ = 200e6                                          # lt6232 p4 Table: GBW 200 MHz, f = 1 MHz, VS = 5 V (the 3.3 V figure is not on the sheet)
LT_AVOL_TYP = 32e3                                         # lt6232 p3: large-signal gain, 3.3 V, RL = 1 k, typ 32 V/mV (min 16.5)
LT_AVOL_MIN = 16.5e3
LT_IB_TYP_A, LT_IB_MAX_A = 5e-6, 10e-6                    # lt6232 p3: input bias current 5 uA typ, 10 uA max (it flows into the - input through R_f: a common-mode shift)
LT_T_RATED = (0.0, 70.0)                                   # lt6232 p3 ordering table: LT6232CGN specified 0 to 70 C (U45 is the C grade)
TCR_R_PPM = 100.0                                          # dk-0402wgf499jtce p6: 0402, R > 10 ohm, +-100 ppm/C
TCC_C0G_PPM = 30.0                                         # dk-0402cg101j500nt p5: C0G 0 +- 30 ppm/C (the Murata GRM1555C1H parts likewise)
R_TOL = {"F": 0.01, "J": 0.05}                             # Uniroyal 0402WG code letter (dk-0402wgf1001tce)
C_TOL_LETTER = {"G": 0.02, "J": 0.05, "K": 0.10}           # relative; "C" is +-0.25 pF absolute (dk-0402cg5r0c500nt p5)
L_TOL = 0.10                                               # dk-cmi201209u2r2kt p3 (CMI201209U2R2KT, K = +-10 %)
RON = AN.RON_ASSUMED_OHM

# ---- the circuit: roles of the refdes per channel (the netlist is read for values and nets) --------------------------------
LEG = dict
CH = {
    "a": dict(
        adc="A", rx="RX2", vcm_net="/ADC_VCMB", vcm_caps=("C31", "C30", "C41"), cdiff="C13", cx="C164",
        p=LEG(pull="R54", zin="R57", l="L13", cdc="C16", rin="R28", amp="U45B", amp_pins=(5, 6, 7), rf="R30", cf="C34",
              zout="R42", rser="R97", cg="C163", adc_pin=1),
        n=LEG(pull="R53", zin="R58", l="L12", cdc="C9", rin="R26", amp="U45A", amp_pins=(3, 2, 1), rf="R29", cf="C33",
              zout="R41", rser="R99", cg="C165", adc_pin=2)),
    "b": dict(
        adc="B", rx="RX1", vcm_net="/ADC_VCMA", vcm_caps=("C216", "C219", "C63"), cdiff="C36", cx="C167",
        p=LEG(pull="R51", zin="R56", l="L15", cdc="C38", rin="R38", amp="U45D", amp_pins=(14, 15, 16), rf="R40", cf="C40",
              zout="R64", rser="R100", cg="C168", adc_pin=16),
        n=LEG(pull="R52", zin="R55", l="L14", cdc="C37", rin="R31", amp="U45C", amp_pins=(12, 11, 10), rf="R39", cf="C39",
              zout="R63", rser="R98", cg="C166", adc_pin=15)),
}
# the model's tolerance groups (each part of a group moves together; independent legs are tested not to exceed this envelope)
GROUPS = ("rin", "rf", "pull", "rser", "cf", "l", "cdiff", "cdc", "cg", "cx", "rint")
EXPECT = {      # role -> (kind, expected netlist value, MPN pattern)
    "pull": ("R", "49.9", r"0402WG[FJ]"), "zin": ("R", "0", r"0402WG[FJ]"), "zout": ("R", "0", r"0402WG[FJ]"),
    "rin": ("R", "1k", r"0402WG[FJ]"), "rf": ("R", "10k", r"0402WG[FJ]"), "rser": ("R", "49.9", r"0402WG[FJ]"),
    "l": ("L", "2.2u", r"CMI201209U2R2KT"), "cdc": ("C", "10n", r"GRM1555C1H103JE01D"), "cf": ("C", "5p", r"0402CG5R0C500NT"),
    "cg": ("C", "100p", r"0402CG101J500NT"), "cdiff": ("C", "2.2n", r"GRM1555C1H222GA01D"),
    "cx": ("C", "100p", r"0402CG101J500NT"),
}
ROLE_GROUP = {"pull": "pull", "rin": "rin", "rf": "rf", "rser": "rser", "cf": "cf", "l": "l", "cdc": "cdc", "cg": "cg"}


def netlist():
    return NET.read()


def leg_refs(ch):
    m = CH[ch]
    out = [m["cdiff"], m["cx"], *m["vcm_caps"]]
    for s in "pn":
        out += [m[s][r] for r in ("pull", "zin", "l", "cdc", "rin", "rf", "cf", "zout", "rser", "cg")]
    return out


def role_of(ch, ref):
    m = CH[ch]
    if ref == m["cdiff"]:
        return "cdiff"
    if ref == m["cx"]:
        return "cx"
    for s in "pn":
        for r, x in m[s].items():
            if x == ref:
                return r
    return None


def _topology(ch):
    """Circuit elements as (ref, node1, node2) and the amplifier triples, in the node names of the model."""
    m = CH[ch]
    el = [(m["cdiff"], "fp", "fn"), (m["cx"], "pinp", "pinn")]
    amps = []
    for s in "pn":
        L = m[s]
        el += [(L["pull"], "m" + s, "v5"), (L["zin"], "m" + s, "g" + s), (L["l"], "g" + s, "f" + s),
               (L["cdc"], "f" + s, "c" + s), (L["rin"], "c" + s, "x" + s), (L["rf"], "x" + s, "q" + s),
               (L["cf"], "x" + s, "q" + s), (L["zout"], "q" + s, "t" + s), (L["rser"], "t" + s, "pin" + s),
               (L["cg"], "pin" + s, "0")]
        amps.append((L["amp"], "x" + s, "q" + s, L["amp_pins"]))
    return el, amps


def check_netlist(nl=None):
    """Raise AssertionError naming the first part that is not what the model expects: value, MPN code, or the nets it sits on."""
    nl = nl or netlist()
    for ch, m in CH.items():
        refs = [(m[s][r], r) for s in "pn" for r in EXPECT if r in m[s]] + [(m["cdiff"], "cdiff"), (m["cx"], "cx")]
        for ref, role in refs:
            kind, val, mpn = EXPECT[role]
            assert ref in nl.comps, f"{ref} (channel {ch} {role}) is not in the netlist"
            c = nl.comps[ref]
            assert c["value"] == val, f"{ref}: value {c['value']!r}, the model expects {val!r} ({role})"
            assert re.match(mpn, c["mpn"]), f"{ref}: MPN {c['mpn']!r} does not match {mpn!r}; tolerance and tempco are read from it"
        for c in m["vcm_caps"]:
            assert c in nl.comps and nl.comps[c]["value"] in ("2.2u", "100n"), f"{c}: not a decoupling capacitor of {m['vcm_net']}"
        el, amps = _topology(ch)
        net_of = {"0": "GND", "v5": "/mixer/5VF"}
        u8 = nl.byref["U8"]
        for s in "pn":
            net_of["pin" + s] = u8[str(m[s]["adc_pin"])]
        # the op-amp pins: + input on the bias net, - input and output are the nodes x and q
        for amp, x, q, (pp, pm, po) in amps:
            u45 = nl.byref["U45"]
            assert u45[str(pp)] == m["vcm_net"], f"U45 pin {pp} is on {u45[str(pp)]}, the model expects {m['vcm_net']}"
            net_of[x], net_of[q] = u45[str(pm)], u45[str(po)]
        left = list(el)
        for _ in range(len(el) + 1):
            for ref, a, b in list(left):
                nets = sorted(set(nl.byref[ref].values()))
                pins = sorted(nl.byref[ref])
                assert len(pins) == 2, f"{ref} has pins {pins}"
                n1, n2 = nl.byref[ref][pins[0]], nl.byref[ref][pins[1]]
                for known, other in ((a, b), (b, a)):
                    if known in net_of and net_of[known] in (n1, n2) and other not in net_of:
                        net_of[other] = n2 if net_of[known] == n1 else n1
                if a in net_of and b in net_of:
                    assert {net_of[a], net_of[b]} == {n1, n2}, \
                        f"{ref}: on nets {n1} / {n2}, the model puts it between {net_of[a]} and {net_of[b]}"
                    left.remove((ref, a, b))
        assert not left, f"channel {ch}: parts the model could not place on nets: {[x[0] for x in left]}"
        names = [v for k, v in net_of.items() if k not in ("0",)]
        assert len(names) == len(set(names)), f"channel {ch}: two nodes of the model share a net: {net_of}"
    return True


# ---- tolerances and corner values ---------------------------------------------------------------------------------------------
def tolerance(ref, nl=None):
    """(relative, absolute, tempco per K) of a part from its MPN code and the sheet constants above."""
    nl = nl or netlist()
    mpn = nl.comps[ref]["mpn"]
    val = nl.comps[ref]["value"]
    if ref.startswith("R"):
        if val == "0":
            return (0.0, 0.0, 0.0)
        return (R_TOL[re.match(r"0402WG([FJ])", mpn).group(1)], 0.0, TCR_R_PPM * 1e-6)
    if ref.startswith("L"):
        return (L_TOL, 0.0, 0.0)               # inductance against temperature is not on the sheet (a finding, no coefficient applied)
    m = re.match(r"GRM1555C1H\d{3}([A-Z])[A-Z]\d\d", mpn) or re.match(r"0402CG\w{3}([A-Z])500NT", mpn)
    letter = m.group(1)
    if letter == "C":
        return (0.0, 0.25e-12, TCC_C0G_PPM * 1e-6)
    return (C_TOL_LETTER[letter], 0.0, TCC_C0G_PPM * 1e-6)


def nominal(ref, nl=None):
    nl = nl or netlist()
    t, val = ref[0], nl.comps[ref]["value"]
    return {"R": NET.ohms, "C": NET.farads, "L": NET.henries}[t](val)


def local_temps(nl=None, ch="a"):
    """{ref: (cold_c, hot_c, rated_max_c, clamped)} of the passives of channel `ch`: the local temperature of the part at the two ends
    of the ambient range (analysis/31_power/local_temperature.csv, t_local_min_c and the worst t_local_max_c), the hot end clamped at the
    part's rated maximum (analysis/31_power/temperature_audit.csv, rated_max_c). A part hotter than its rating is a thermal finding of
    ana-01, not an electrical corner: it takes its tempco at the rating."""
    import csv
    nl = nl or netlist()
    pw = ROOT / "analysis" / "31_power"
    loc = {r["refdes"]: r for r in csv.DictReader(open(pw / "local_temperature.csv"))}
    rated = {}
    for r in csv.DictReader(open(pw / "temperature_audit.csv")):
        if r["board"] == "2-RX":
            for ref in r["line_refs"].split(";"):
                if r["rated_max_c"]:
                    rated[ref] = float(r["rated_max_c"])
    out = {}
    for ref in leg_refs(ch):
        if ref[0] not in "RCL" or ref not in loc or ref in CH[ch]["vcm_caps"]:
            continue
        hot, rmax = float(loc[ref]["t_local_max_c"]), rated[ref]
        out[ref] = (float(loc[ref]["t_local_min_c"]), min(hot, rmax), rmax, hot > rmax)
    return out


def values(ch="a", signs=None, temp_c=25.0, nl=None, rint_leg=None, part_c=None):
    """{ref: value} of channel `ch` at a corner. `signs` maps a group to +1 / -1 (missing or 0: nominal); `temp_c` applies each part's
    temperature coefficient on top of its tolerance in the direction of the sign (the sign the part is pushed to). `part_c` {ref: C}
    gives a part its own temperature instead of `temp_c` (the local temperature, see local_temps)."""
    nl = nl or netlist()
    signs = signs or {}
    out = {}
    for ref in leg_refs(ch):
        role = role_of(ch, ref)
        grp = ROLE_GROUP.get(role, role)
        base = nominal(ref, nl)
        if role == "zin" or role == "zout":
            out[ref] = R_ZERO if base == 0 else base
            continue
        if ref in CH[ch]["vcm_caps"]:
            out[ref] = base
            continue
        s = signs.get(grp, 0)
        rel, ab, tc = tolerance(ref, nl)
        d = abs((part_c or {}).get(ref, temp_c) - 25.0)
        out[ref] = base * (1 + s * (rel + tc * d)) + s * ab
    out["rint_leg"] = {1: R_INT_LEG_HIGH, -1: R_INT_LEG_LOW}.get(signs.get("rint", 0), rint_leg or R_INT_LEG_TYP)
    return out


def amp_poles(avol=LT_AVOL_TYP):
    return avol, 2 * math.pi * LT_GBW_HZ / avol


# ---- the analytic second method: nodal solve of the differential half circuit -------------------------------------------------
def system(vals, f, ch="a", ron=RON, cpar=None, avol=LT_AVOL_TYP, rint_leg=None):
    """The nodal system of gain(): (Y, node index, excitation current, input matrix) per frequency; the amplifier row is the
    ideal-output amplifier v_o = -A(s) v_x. options.py uses it for the noise (adjoint solve)."""
    f = np.atleast_1d(np.asarray(f, float))
    s = 2j * np.pi * f
    m = CH[ch]["p"]
    v = vals
    r_int = rint_leg or v["rint_leg"]
    cp = (AN.v(AN.LTC2292, "cpar_pf") if cpar is None else cpar) * 1e-12
    cs = AN.v(AN.LTC2292, "csample_pf") * 1e-12
    rin15 = AN.v(AN.LTC2292, "rin_ohm")
    a0, wp = amp_poles(avol)
    # nodes: m g fl f c x o t pin a q
    idx = {n: i for i, n in enumerate("m g f c x o t pin a q".split())}
    n = len(idx)
    Y = np.zeros((len(f), n, n), complex)

    def add(a, b, y):
        i, j = idx.get(a), idx.get(b)
        if i is not None:
            Y[:, i, i] += y
        if j is not None:
            Y[:, j, j] += y
        if i is not None and j is not None:
            Y[:, i, j] -= y
            Y[:, j, i] -= y

    add("m", None, 1 / v[m["pull"]] + 1 / r_int)
    add("m", "g", 1 / v[m["zin"]])
    add("g", "f", 1 / (s * v[m["l"]]))
    add("f", None, s * 2 * v[CH[ch]["cdiff"]])
    add("f", "c", s * v[m["cdc"]])
    add("c", "x", 1 / v[m["rin"]])
    add("x", "o", 1 / v[m["rf"]] + s * v[m["cf"]])
    add("o", "t", 1 / v[m["zout"]])
    add("t", "pin", 1 / v[m["rser"]])
    add("pin", None, s * (v[m["cg"]] + 2 * v[CH[ch]["cx"]]))
    add("pin", "a", 1 / rin15)
    add("a", None, s * cp)
    add("a", "q", 1 / ron)
    add("q", None, s * cs)
    io, ix = idx["o"], idx["x"]
    Y[:, io, :] = 0.0                                            # ideal-output amplifier: v_o = -A(s) v_x, the + input at the half-circuit ground
    Y[:, io, io] = 1.0
    Y[:, io, ix] = a0 / (1 + s / wp)
    I = np.zeros((len(f), n), complex)
    i_d = 1.0 / (2 * r_int * V200_LOAD_OHM / (2 * r_int + V200_LOAD_OHM))          # V200 = 1 V into R_int_diff || 200
    I[:, idx["m"]] = i_d
    return Y, idx, I


def gain(vals, f, ch="a", ron=RON, cpar=None, avol=LT_AVOL_TYP, rint_leg=None, ret_nodes=False):
    """Complex gain V(ADC pins differential) / V200 of channel `ch` at frequencies `f` (Hz), by a nodal solve of one leg (the
    differential half circuit: the other leg is its mirror, the cross-coupling capacitors count twice, the virtual ground is
    the reference). The mixer is a Norton source: the current that gives V200 into 200 ohm differential, its leg resistance
    `rint_leg` (default vals["rint_leg"]; 1e12 is an ideal current source) in parallel with the pull-up."""
    Y, idx, I = system(vals, f, ch, ron, cpar, avol, rint_leg)
    x = np.linalg.solve(Y, I[..., None])[..., 0]
    out = 2 * x[:, idx["pin"]]
    return (out, {k: x[:, i] for k, i in idx.items()}) if ret_nodes else out


def db(x):
    return 20 * np.log10(np.abs(x))


def envelope(f, ch="a", temps=(0.0, 70.0), nl=None, keep=False, local=None):
    """Lowest and highest |gain| over every sign combination of the tolerance groups and both temperature ends, and the combination
    that gives each at every frequency of `f`. 2**11 groups x 2 temperatures, solved in one pass per combination. `local` (local_temps())
    gives every passive its own temperature at each end instead of the ambient: temps[0] takes the cold column, temps[1] the hot one."""
    nl = nl or netlist()
    f = np.asarray(f, float)
    combos = list(itertools.product((-1, 1), repeat=len(GROUPS)))
    best = {"lo": (np.full(len(f), np.inf), [None] * len(f)), "hi": (np.full(len(f), -np.inf), [None] * len(f))}
    allg = [] if keep else None
    for ti, T in enumerate(temps):
        part_c = {r: v[0 if ti == 0 else 1] for r, v in local.items()} if local else None
        for c in combos:
            sg = dict(zip(GROUPS, c))
            g = db(gain(values(ch, sg, T, nl, part_c=part_c), f, ch))
            if keep:
                allg.append((T, c, g))
            for tag, cmp in (("lo", g < best["lo"][0]), ("hi", g > best["hi"][0])):
                arr, who = best[tag]
                arr[cmp] = g[cmp]
                for i in np.nonzero(cmp)[0]:
                    who[i] = (T, c)
    out = {"f": f, "lo_db": best["lo"][0], "hi_db": best["hi"][0], "lo_at": best["lo"][1], "hi_at": best["hi"][1]}
    if keep:
        out["all"] = allg
    return out


# ---- the LTspice netlist and the schematic of the same elements --------------------------------------------------------------
def fmt(x) -> str:
    return "%.6g" % x


def elements(ch="a", vals=None, load="static", ron=RON, ac=True, v200=1.0, vcm=None, va=None, signs=None, temp_c=25.0, source=None):
    """The circuit of one channel as LTspice elements: dicts (name, kind, nodes, value). Names are the KiCad refdes where a part
    stands for one; the model's own elements (source, Rint, the pull-up rail, the ADC input network) carry an explicit name.
    `load` "static": the ADC's switch closed (a resistor RON); "switched": the switch and its clock are added by the caller.
    `source(emf_peak)` gives the text of each leg's source (a transient SINE); default AC for `ac`, else 0."""
    nl = netlist()
    vals = vals or values(ch, signs, temp_c, nl)
    m = CH[ch]
    rint = vals["rint_leg"]
    e_diff = v200 * (2 * rint + V200_LOAD_OHM) / V200_LOAD_OHM       # Thevenin EMF of the Norton source that gives v200 into 200 ohm
    el = []

    def add(name, kind, a, b, value):
        el.append(dict(name=name, kind=kind, nodes=(a, b), value=value))

    vcm_v = AN.v(AN.LTC2292, "vcm_v") if vcm is None else vcm
    va_v = 3.333 if va is None else va
    add("V5F", "V", "v5", "0", "5")
    add("VA", "V", "va", "0", fmt(va_v))
    add("VCMS", "V", "vcms", "0", fmt(vcm_v))
    add("RVCM", "R", "vcms", "vcm", fmt(AN.v(AN.LTC2292, "vcm_rout_ohm")))
    for c in m["vcm_caps"]:
        add(c, "C", "vcm", "0", fmt(vals[c]))
    add(m["cdiff"], "C", "fp", "fn", fmt(vals[m["cdiff"]]))
    add(m["cx"], "C", "pinp", "pinn", fmt(vals[m["cx"]]))
    for s, sign in (("p", "0.5"), ("n", "-0.5")):
        L = m[s]
        emf = float(sign) * e_diff
        add("VS" + s.upper(), "V", "s" + s, "v5", source(emf) if source else ("AC %s" % fmt(emf) if ac else "0"))
        add("RINT" + s.upper(), "R", "s" + s, "m" + s, fmt(rint))
        add(L["pull"], "R", "m" + s, "v5", fmt(vals[L["pull"]]))
        add(L["zin"], "R", "m" + s, "g" + s, fmt(vals[L["zin"]]))
        add(L["l"], "L", "g" + s, "f" + s, fmt(vals[L["l"]]))
        add(L["cdc"], "C", "f" + s, "c" + s, fmt(vals[L["cdc"]]))
        add(L["rin"], "R", "c" + s, "x" + s, fmt(vals[L["rin"]]))
        add(L["rf"], "R", "x" + s, "q" + s, fmt(vals[L["rf"]]))
        add(L["cf"], "C", "x" + s, "q" + s, fmt(vals[L["cf"]]))
        el.append(dict(name="X" + L["amp"], kind="X", nodes=("vcm", "x" + s, "q" + s, "va", "0"), value="LT6231"))
        add(L["zout"], "R", "q" + s, "t" + s, fmt(vals[L["zout"]]))
        add(L["rser"], "R", "t" + s, "pin" + s, fmt(vals[L["rser"]]))
        add(L["cg"], "C", "pin" + s, "0", fmt(vals[L["cg"]]))
        add("RADC" + s.upper(), "R", "pin" + s, "a" + s, fmt(AN.v(AN.LTC2292, "rin_ohm")))
        add("CPAR" + s.upper(), "C", "a" + s, "0", fmt(AN.v(AN.LTC2292, "cpar_pf") * 1e-12))
        if load == "static":
            add("RSW" + s.upper(), "R", "a" + s, "b" + s, fmt(ron))
            add("CSMP" + s.upper(), "C", "b" + s, "0", fmt(AN.v(AN.LTC2292, "csample_pf") * 1e-12))
    return el


def netlist_text(el, directives, title="ana-04 IF chain", extra=()):
    """LTspice netlist of `elements` with `directives` (lines) and `extra` model lines."""
    out = ["* " + title, ".lib LTC2.lib"]
    for e in el:
        if e["kind"] == "V":
            out.append("%s %s %s %s" % (e["name"] if e["name"][0] == "V" else "V" + e["name"], *e["nodes"], e["value"]))
        elif e["kind"] == "X":
            out.append("%s %s %s" % (e["name"], " ".join(e["nodes"]), e["value"]))
        else:
            out.append("%s %s %s %s" % (e["name"], *e["nodes"], e["value"]))
    out += list(extra) + list(directives) + [".end", ""]
    return "\n".join(out)


# ---- the schematic, drawn by tools/asc_draw.py (open it to probe: ./run --sim-gui ltspice FILE) -------------------------------
ASC_LABELS = ("pinp", "pinn")          # the probe of the runbook: V(pinp)-V(pinn), the differential voltage at the ADC pins


def asc_text(el, directives, title="ana-04 IF chain AC bench, channel A, typical corner", nl=None):
    """Schematic text of `el` (one channel), drawn with wires: a row for the supplies and the ADC common-mode source, then one
    row per leg from the mixer output (its Norton source and internal resistance) through the pull-up, the 0 ohm link, the
    inductor (C across the legs), the DC block, the inverting amplifier with its feedback above it, the 0 ohm link and the series
    resistor to the ADC pin (C to ground, C across the pins) and the ADC's input network. Instance names are the KiCad refdes."""
    import asc_draw as AD
    names = {e["name"] for e in el}
    ch = next(c for c in CH if CH[c]["cdiff"] in names)
    m = CH[ch]
    nl = nl or netlist()
    refs = leg_refs(ch) + [m["p"]["amp"][:-1]]
    sheets = sorted({nl.comps[r]["sheet"] for r in refs if r in nl.comps})
    els = [dict(e, symbol=r"OpAmps\\LT6231") if e["kind"] == "X" else e for e in el]
    D = AD.Drawing(els, title=title, source="2-RX schematic, sheets " + ", ".join(sheets), refs=refs, directives=directives,
                   labels=ASC_LABELS,
                   notes=["model parts (not on the board): V5F, VA, VCMS, RVCM (the ADC's VCM source), VSP/VSN and RINTP/RINTN",
                          "(the mixer's Norton source), RADC, CPAR, RSW, CSMP (the LTC2292 input network)",
                          "probe: V(pinp)-V(pinn), the ADC pins (README, step 2)"])
    r = D.row("supplies: 5VF (mixer pull-ups), 3V3A (U45), and the ADC's VCM output with its bypass capacitors")
    r.start("v5").shunt("V5F")
    r.start("va").shunt("VA")
    r.start("vcms").shunt("VCMS").series("RVCM").shunt(*m["vcm_caps"])
    for s in "pn":
        L, S = m[s], s.upper()
        r = D.row("%s leg: mixer output -> %s pull-up, %s, %s -> %s -> %s -> %s with %s || %s -> %s, %s -> ADC pin"
                  % ("positive" if s == "p" else "negative", L["pull"], L["zin"], L["l"], L["cdc"], L["rin"], L["amp"], L["rf"],
                     L["cf"], L["zout"], L["rser"]))
        r.start("s" + s).shunt("VS" + S).series("RINT" + S).shunt(L["pull"], up=True).series(L["zin"]).series(L["l"])
        if s == "p":
            r.shunt(m["cdiff"])
        r.series(L["cdc"]).series(L["rin"]).block("X" + L["amp"], inp="IN-", out="OUT", feedback=(L["rf"], L["cf"]))
        r.series(L["zout"]).series(L["rser"])
        r.shunt(L["cg"], m["cx"]) if s == "p" else r.shunt(L["cg"])
        r.series("RADC" + S).shunt("CPAR" + S)
        if "RSW" + S in names:
            r.series("RSW" + S).shunt("CSMP" + S)
    return D.asc()


def parse_asc(text):
    """({name: (kind, nodes, value)}, [directives]) of an .asc, read by tools/asc_draw.py the way LTspice reads it (nets from
    the wires and labels; a net with no label is named '?n'). Compare it with the elements by asc_draw.same_circuit."""
    import asc_draw as AD
    els, direc, _ = AD.read_asc(text)
    return els, direc


def element_map(el):
    return {e["name"]: (e["kind"], tuple(e["nodes"]), e["value"]) for e in el}


# ---- command line: the result table ------------------------------------------------------------------------------------------
def table(nl=None):
    nl = nl or netlist()
    f = np.array([1e5, 1e6, 2e6, 5e6, 1e7])
    rows = [("typical", values("a", None, 25.0, nl))]
    res = []
    for tag, vals in rows:
        g = db(gain(vals, f))
        res.append((tag, g))
    env = envelope(f, "a", nl=nl)
    lines = ["IF chain gain, differential V(ADC pins) / V200, channel A (analytic, nodal solve)",
             "%-22s" % "f (kHz)" + "".join("%10.0f" % (x / 1e3) for x in f)]
    for tag, g in res:
        lines.append("%-22s" % tag + "".join("%10.2f" % x for x in g))
    lines.append("%-22s" % "lowest corner (dB)" + "".join("%10.2f" % x for x in env["lo_db"]))
    lines.append("%-22s" % "highest corner (dB)" + "".join("%10.2f" % x for x in env["hi_db"]))
    return "\n".join(lines)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="check the netlist against the model's expectations; writes nothing")
    ap.add_argument("--show", action="store_true", help="print the gain table")
    ap.add_argument("--set", action="append", default=[], metavar="REF=VALUE", help="what-if: a netlist part value for this run")
    a = ap.parse_args(argv)
    check_netlist()
    print("netlist: the IF chain of both channels matches the model (values, MPN codes, nets)")
    if a.set:
        sets = whatif.sets()
        nl = netlist()
        bad = sorted(k for k in sets if k not in nl.comps)
        if bad:
            raise SystemExit(f"--set: {', '.join(bad)} is not a part of the netlist (this model takes a refdes, for example C13=22p)")
        committed = table(NET.export())          # the netlist as committed (the cached one carries the overrides)
        new = table(nl)
        print("what if " + ", ".join(f"{k}={v} (committed {getattr(nl.comps[k]['value'], 'committed', '?')})" for k, v in sets.items()))
        print("\ncommitted\n" + committed + "\n\nwhat if\n" + new)
        print("\nchange, dB (what if minus committed)")
        for x, y in zip(committed.splitlines()[2:], new.splitlines()[2:]):
            u = [float(t) for t in x[22:].split()]
            w = [float(t) for t in y[22:].split()]
            print("%-22s" % x[:22].strip() + "".join("%10.2f" % (q - r) for q, r in zip(w, u)))
        return 0
    if a.show or not a.check:
        print(table())
    return 0


if __name__ == "__main__":
    sys.exit(main())
