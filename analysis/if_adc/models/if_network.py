"""IFA-01: gain, corners and flatness of the IF network and the amplifier U45, mixer IF pins to the converter pins, 20 kHz to 3 MHz.

The circuit is read from the netlist (`analysis/_shared/netlist.py`): for each receive channel the pull-ups, the jumpers, the 2.2 uH
inductors and the 2.2 nF capacitor, the 10 nF coupling capacitors, the 1 k and 10 k gain resistors with their 5 pF capacitors, U45's two amplifiers,
the 49.9 ohm series resistors and the 100 pF capacitors at the converter pins. Two methods answer the same question:

  * a complex modified nodal solve (`solve`, below): every sign combination of the part tolerances, the mixer's output resistance and the
    amplifier's gain-bandwidth gives the extreme of each quantity (the search runs on the final quantity, never on an intermediate one);
  * LTspice with the LT6231 subcircuit of `LTC2.lib` for U45 (`sim/if_ac.py`): the typical case and the extreme corners the nodal search found.
    The library has no LT6232; the LT6232 is the quad of the LT6231 die (adi-lt6232-datasheet p1, one family sheet), so the dual's model stands for each of U45's
    amplifiers. LTspice's result is read from `sim/ltspice/`; with no result cached the row says so and the nodal result stands alone.

The gain is the differential voltage at the converter pins over the differential voltage the mixer would put into the sheet's 200 ohm
differential load (the basis of its conversion gain, adi-adl5802-datasheet p4 footnote 4): `V_adc / V_200`. The mixer is a Norton source
of output resistance R_out (differential, 240 ohm at 200 MHz, adi-adl5802-datasheet p3; no sheet value at the IF) behind the pull-ups, so
`V_oc = V_200 (R_out + 200) / 200`.

Flatness is the half of the spread: `(max - min) / 2` of the gain in dB over the band, against `if_flatness_db` (+-1 dB, REQ-02).
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import pathlib
import sys
from typing import Any

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import if_passives as PAS  # noqa: E402
from analysis._shared.parts import lt6232 as OPA  # noqa: E402
from analysis._shared.parts import ltc2292 as PAS_ADC  # noqa: E402
from analysis.if_adc import inputs as IN  # noqa: E402
from analysis._shared.parts import passives as RES  # noqa: E402

SPICE_DIR = HERE.parent / "sim" / "ltspice"
Z_REF = 200.0                      # ohm, the differential load of the mixer's sheet conversion gain (adi-adl5802-datasheet p4 footnote 4)
R_OUT_SHEET = IN.mixer_r_out_ohm()  # ohm, differential output impedance at 200 MHz (rf_chain.yaml mixer_if_source; adi-adl5802-datasheet p3); no value at the IF
R_OUT_STATES = (R_OUT_SHEET / 2, R_OUT_SHEET, 1e9)  # ohm: half the sheet figure, the sheet figure, an open collector (pull-ups only)
GBW_LOW_SCALE = OPA.AVOL_3V3_10K_MIN / OPA.AVOL_3V3_10K_TYP     # 0.514: open-loop gain and bandwidth scaled by the sheet's minimum over its typical
BAND_LO_HZ, BAND_HI_HZ, BAND_GOAL_HZ = 20e3, 2e6, 3e6
V3V3A = IN.rail_v("U45", "3V3A")["typ"]                     # V, U45 supply (power.yaml rail_voltage_at_pin), the LTspice operating point
V_VCM = PAS_ADC.VCM_OUT_TYP_V                                # V, the converter's VCM output (ltc2292 p4)
V_5VF = 5.0       # V, the mixer's 5VF rail in the LTspice deck only: it sits behind the 10 nF coupling capacitors, so it sets no signal-path number (power.yaml gives 4.98 V at U29 VPOS)

# nets at an AC ground: the decoupled supplies and the converter's VCM outputs (4 ohm behind 2.2 uF and 100 nF)
AC_GROUND = ("GND", "/mixer/5VF", "/3V3A", "/ADC_VCMA", "/ADC_VCMB")

# role of every part of a channel: class (tolerance group) by reference. `0` marks a jumper resistor (merged, not simulated).
CHANNELS: dict[str, dict[str, Any]] = {
    "RX1": {"mixer": ("/mixer/IF1+", "/mixer/IF1-"), "adc": ("Net-(U8-AINB+)", "Net-(U8-AINB-)"), "converter_input": "AINB",
            "amps": {"+": "U45D", "-": "U45C"},
            "parts": {"Rpu": ["R51", "R52"], "R0": ["R55", "R56", "R63", "R64"], "L": ["L14", "L15"], "Cd": ["C36"], "Cac": ["C37", "C38"], "Rin": ["R31", "R38"],
                      "Rfb": ["R39", "R40"], "Cfb": ["C39", "C40"], "Radc": ["R98", "R100"], "Cadc": ["C166", "C167", "C168"]}},
    "RX2": {"mixer": ("/mixer/IF2+", "/mixer/IF2-"), "adc": ("Net-(U8-AINA+)", "Net-(U8-AINA-)"), "converter_input": "AINA",
            "amps": {"+": "U45B", "-": "U45A"},
            "parts": {"Rpu": ["R53", "R54"], "R0": ["R57", "R58", "R41", "R42"], "L": ["L12", "L13"], "Cd": ["C13"], "Cac": ["C9", "C16"], "Rin": ["R26", "R28"],
                      "Rfb": ["R29", "R30"], "Cfb": ["C33", "C34"], "Radc": ["R97", "R99"], "Cadc": ["C163", "C164", "C165"]}},
}
# U45 pins of each amplifier: (output, inverting input, non-inverting input)
AMP_PINS = {"U45A": ("1", "2", "3"), "U45B": ("7", "6", "5"), "U45C": ("10", "11", "12"), "U45D": ("16", "15", "14")}
CLASSES = ("Rpu", "Rin", "Rfb", "L", "Cd", "Cac", "Cfb", "Radc", "Cadc")
CLASS_TOL = {   # relative tolerance, or ("abs", F) for an absolute one; each from its sheet (parts/if_passives.py, passives.py)
    "Rpu": PAS.R0402_499_TOL, "Rin": RES.R0402_TOL, "Rfb": RES.R0402_TOL, "L": PAS.L2R2_TOL, "Cd": PAS.C2N2_TOL, "Cac": PAS.C10N_TOL,
    "Cfb": ("abs", PAS.C5P_TOL_PF * 1e-12), "Radc": PAS.R0402_499_TOL, "Cadc": PAS.C100P_TOL}
L_DCR_OHM = PAS.L2R2_RDC_MAX_OHM                                                       # series loss of each inductor (sheet maximum; no typical)
L_CPAR_F = 1.0 / ((2 * math.pi * PAS.L2R2_SRF_MIN_MHZ * 1e6) ** 2 * PAS.L2R2_VALUE_UH * 1e-6)     # parallel capacitance that puts the SRF at its sheet minimum
A0_TYP = OPA.AVOL_3V3_10K_TYP * 1e3           # V/V, VS = 3.3 V, RL = 10 k
GBW_TYP_HZ = OPA.GBW_3V_25C_MHZ * 1e6         # Hz, the sheet's VS = 3 V curve at 25 C (p12); the table gives 200 MHz at VS = 5 V only
AMP_PARASITICS = {"r_diff": OPA.RIN_DIFF_KOHM * 1e3, "c_diff": OPA.CIN_DIFF_PF * 1e-12, "c_cm": OPA.CIN_CM_PF * 1e-12}


# ------------------------------------------------------------------------------------------------------- circuit from the netlist
def _value(nl, ref: str) -> float:
    v = nl.comps[ref]["value"]
    if ref[0] == "R":
        return NL.ohms(v)
    if ref[0] == "C":
        return NL.farads(v)
    return NL.henries(v)


def part_nets(nl, ref: str) -> tuple[str, str]:
    p = nl.byref[ref]
    return p["1"], p["2"]


def build(channel: str, nl=None) -> dict[str, Any]:
    """The circuit of one channel as a plain description: elements (kind, name, nets, nominal value, class), the amplifiers and the nets."""
    nl = nl or NL.read()
    ch = CHANNELS[channel]
    els: list[dict[str, Any]] = []
    merged: list[tuple[str, str, str]] = []
    for cls, refs in ch["parts"].items():
        for ref in refs:
            a, b = part_nets(nl, ref)
            val = _value(nl, ref)
            if cls == "R0":
                if val != 0.0:
                    raise ValueError(f"{ref} is not a jumper: {val}")
                merged.append((ref, a, b))
            else:
                els.append({"name": ref, "kind": ref[0], "n1": a, "n2": b, "value": val, "cls": cls, "mpn": nl.comps[ref]["mpn"]})
    amps = []
    for sign, amp in ch["amps"].items():
        o, m, p = (nl.byref["U45"][x] for x in AMP_PINS[amp])
        amps.append({"name": amp, "out": o, "inm": m, "inp": p, "leg": sign})
    return {"channel": channel, "mixer": ch["mixer"], "adc": ch["adc"], "elements": els, "merged": merged, "amps": amps}


def _canon(circ: dict[str, Any], spice: bool = False):
    """Union of the nets a zero-ohm jumper joins, and (nodal model) the AC-ground nets as one node `0`; for the LTspice deck only GND is node 0
    and the rails keep their DC levels."""
    parent: dict[str, str] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for _, a, b in circ["merged"]:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    gnd = find("GND")
    for g in (("GND",) if spice else AC_GROUND):
        ra, rb = find(g), gnd
        if ra != rb:
            parent[ra] = rb
    return lambda n: "0" if find(n) == find("GND") else find(n)


# --------------------------------------------------------------------------------------------------------- parameters and values
def typical_params() -> dict[str, Any]:
    return {**{c: 0 for c in CLASSES}, "rout": R_OUT_SHEET, "gbw_scale": 1.0}


def class_value(el: dict[str, Any], P: dict[str, Any]) -> float:
    cls = el["cls"]
    tol = CLASS_TOL[cls]
    s = P[cls]
    if isinstance(tol, tuple):
        return el["value"] + s * tol[1]
    return el["value"] * (1.0 + s * tol)


def elements(circ: dict[str, Any], P: dict[str, Any], spice: bool = False) -> list[dict[str, Any]]:
    """Every element with its value at the parameter set `P`, parasitics added (inductor DCR and parallel capacitance), nodes canonical."""
    cn = _canon(circ, spice)
    out: list[dict[str, Any]] = []
    for el in circ["elements"]:
        v = class_value(el, P)
        a, b = cn(el["n1"]), cn(el["n2"])
        if el["kind"] == "L":
            mid = f"{el['name']}_m"
            out += [{"kind": "R", "name": f"RL_{el['name']}", "n1": a, "n2": mid, "value": L_DCR_OHM, "note": "series loss, sheet maximum"},
                    {"kind": "L", "name": el["name"], "n1": mid, "n2": b, "value": v},
                    {"kind": "C", "name": f"CP_{el['name']}", "n1": mid, "n2": b, "value": L_CPAR_F, "note": "self-resonance at the sheet minimum"}]
        else:
            out.append({"kind": el["kind"], "name": el["name"], "n1": a, "n2": b, "value": v})
    # the mixer: a Norton source behind the pull-ups, as two voltage sources of +-0.5 V (1 V differential open circuit) and R_out/2 per leg
    mp, mm = (cn(n) for n in circ["mixer"])
    sp, sm = f"sp_{circ['channel']}", f"sm_{circ['channel']}"
    out += [{"kind": "V", "name": "VSP", "n1": sp, "n2": "0", "value": 0.5}, {"kind": "V", "name": "VSM", "n1": sm, "n2": "0", "value": -0.5},
            {"kind": "R", "name": "ROP", "n1": sp, "n2": mp, "value": P["rout"] / 2.0}, {"kind": "R", "name": "ROM", "n1": sm, "n2": mm, "value": P["rout"] / 2.0}]
    return out


def amp_params(P: dict[str, Any]) -> tuple[float, float]:
    """(A0 in V/V, the dominant pole in Hz) of one LT6232 amplifier: the 3.3 V, 10 k open-loop gain over the 5 V gain-bandwidth product."""
    a0 = A0_TYP * P["gbw_scale"]
    return a0, GBW_TYP_HZ * P["gbw_scale"] / a0


def system(circ: dict[str, Any], P: dict[str, Any]):
    """(G, C, b, index) with the system (G + j w C) x = b; unknowns are the node voltages then the branch currents."""
    els = elements(circ, P)
    cn = _canon(circ)
    nodes: dict[str, int] = {}

    def nid(n):
        if n == "0":
            return -1
        return nodes.setdefault(n, len(nodes))
    for el in els:
        nid(el["n1"]), nid(el["n2"])
    amps = [{**a, "out": cn(a["out"]), "inm": cn(a["inm"]), "inp": cn(a["inp"])} for a in circ["amps"]]
    for a in amps:
        nid(a["out"]), nid(a["inm"]), nid(a["inp"])
    nb = sum(1 for e in els if e["kind"] in "LV") + len(amps)
    n = len(nodes) + nb
    G = np.zeros((n, n))
    Cm = np.zeros((n, n))
    b = np.zeros(n, dtype=complex)
    k = len(nodes)
    branch: dict[str, int] = {}

    def stamp2(M, i, j, v):
        for (r, c_, s) in ((i, i, 1), (j, j, 1), (i, j, -1), (j, i, -1)):
            if r >= 0 and c_ >= 0:
                M[r, c_] += s * v
    for el in els:
        i, j = nid(el["n1"]), nid(el["n2"])
        if el["kind"] == "R":
            stamp2(G, i, j, 1.0 / el["value"])
        elif el["kind"] == "C":
            stamp2(Cm, i, j, el["value"])
        elif el["kind"] == "L":
            branch[el["name"]] = k
            if i >= 0:
                G[i, k] += 1; G[k, i] += 1
            if j >= 0:
                G[j, k] -= 1; G[k, j] -= 1
            Cm[k, k] -= el["value"]
            k += 1
        elif el["kind"] == "V":
            branch[el["name"]] = k
            if i >= 0:
                G[i, k] += 1; G[k, i] += 1
            if j >= 0:
                G[j, k] -= 1; G[k, j] -= 1
            b[k] = el["value"]
            k += 1
    a0, fp = amp_params(P)
    for a in amps:
        o, m, p = nid(a["out"]), nid(a["inm"]), nid(a["inp"])
        branch[a["name"]] = k
        G[o, k] += 1                       # the amplifier's output current enters its output node
        G[k, o] += 1
        if p >= 0:
            G[k, p] -= a0
        if m >= 0:
            G[k, m] += a0
        Cm[k, o] += 1.0 / (2 * math.pi * fp)   # (1 + s / wp) v_out = A0 (v+ - v-)
        for name, x, y, v, kind in ((f"{a['name']}_rd", p, m, AMP_PARASITICS["r_diff"], "R"), (f"{a['name']}_cd", p, m, AMP_PARASITICS["c_diff"], "C"),
                                    (f"{a['name']}_cm1", m, -1, AMP_PARASITICS["c_cm"], "C"), (f"{a['name']}_cm2", p, -1, AMP_PARASITICS["c_cm"], "C")):
            stamp2(G if kind == "R" else Cm, x, y, (1.0 / v) if kind == "R" else v)
        k += 1
    idx = {"nodes": nodes, "branch": branch, "adc_p": nid(cn(circ["adc"][0])), "adc_m": nid(cn(circ["adc"][1])), "amps": amps, "n": n, "nn": len(nodes)}
    return G, Cm, b, idx


def solve(circ: dict[str, Any], P: dict[str, Any], f: np.ndarray) -> np.ndarray:
    """Differential voltage at the converter pins for 1 V differential open-circuit mixer voltage, at each frequency."""
    G, Cm, b, idx = system(circ, P)
    w = 2 * math.pi * np.asarray(f, dtype=float)
    A = G[None, :, :] + 1j * w[:, None, None] * Cm[None, :, :]
    x = np.linalg.solve(A, np.broadcast_to(b, (len(w), len(b)))[:, :, None])[:, :, 0]
    return x[:, idx["adc_p"]] - x[:, idx["adc_m"]]


def gain_db(circ: dict[str, Any], P: dict[str, Any], f: np.ndarray) -> np.ndarray:
    """`V_adc / V_200` in dB: the converter-pin voltage over what the mixer would put into its 200 ohm sheet load."""
    return 20 * np.log10(np.abs(solve(circ, P, f)) * (P["rout"] + Z_REF) / Z_REF)


# ------------------------------------------------------------------------------------------------------------ metrics and corners
def grid() -> np.ndarray:
    """The band 20 kHz to 3 MHz on a log grid, with the named points of the requirement on it exactly."""
    g = np.geomspace(1e3, BAND_GOAL_HZ, 321)
    return np.unique(np.concatenate([g, [BAND_LO_HZ, 1e5, 1e6, BAND_HI_HZ, BAND_GOAL_HZ]]))


NAMED = {"g_20k": 20e3, "g_100k": 100e3, "g_1m": 1e6, "g_2m": 2e6, "g_3m": 3e6}


def metrics(circ: dict[str, Any], P: dict[str, Any], f: np.ndarray | None = None) -> dict[str, float]:
    f = grid() if f is None else f
    return curve_metrics(f, gain_db(circ, P, f))


def curve_metrics(f: np.ndarray, g: np.ndarray) -> dict[str, float]:
    """The reported quantities of one gain curve (dB over `f`): gain at the named points, spans over the two bands, peak and the -3 dB corners."""
    out = {k: float(np.interp(math.log(v), np.log(f), g)) for k, v in NAMED.items()}
    m3 = f >= BAND_LO_HZ * (1 - 1e-9)
    m2 = m3 & (f <= BAND_HI_HZ * (1 + 1e-9))
    out["span_2m_db"] = float(g[m2].max() - g[m2].min())
    out["span_3m_db"] = float(g[m3].max() - g[m3].min())
    out["peak_db"] = float(g.max())
    out["peak_hz"] = float(f[np.argmax(g)])
    # the two -3 dB corners below the band's peak, by linear interpolation of the dB curve (low corner rising, high corner falling)
    i = int(np.argmax(g))
    lo = np.nonzero(g[:i + 1] <= g[i] - 3.0)[0]
    hi = np.nonzero(g[i:] <= g[i] - 3.0)[0]
    out["f_lo_hz"] = float(_cross(f, g, lo[-1], lo[-1] + 1, g[i] - 3.0)) if len(lo) else float("nan")
    out["f_hi_hz"] = float(_cross(f, g, i + hi[0] - 1, i + hi[0], g[i] - 3.0)) if len(hi) else float("nan")
    return out


def _cross(f, g, i, j, level):
    if j >= len(f) or g[j] == g[i]:
        return f[i]
    t = (level - g[i]) / (g[j] - g[i])
    return math.exp(math.log(f[i]) + t * (math.log(f[j]) - math.log(f[i])))


def corner_sets() -> list[dict[str, Any]]:
    """Every sign combination of the tolerance classes, the three states of R_out and the two of the amplifier's gain-bandwidth."""
    out = []
    for signs in itertools.product((-1, 1), repeat=len(CLASSES)):
        for rout in R_OUT_STATES:
            for gs in (1.0, GBW_LOW_SCALE):
                out.append({**dict(zip(CLASSES, signs)), "rout": rout, "gbw_scale": gs})
    return out


def describe(P: dict[str, Any]) -> str:
    tol = ", ".join(f"{c} {'+' if P[c] > 0 else '-' if P[c] < 0 else '0'}" for c in CLASSES)
    rout = "open" if P["rout"] > 1e8 else f"{P['rout']:g} ohm"
    return f"tolerances {tol}; mixer R_out {rout}; U45 gain-bandwidth x{P['gbw_scale']:.3f}"


def _hash_params(P: dict[str, Any]) -> str:
    return json.dumps(P, sort_keys=True)


def search(circ: dict[str, Any]) -> dict[str, Any]:
    """The extremes over every combination: for each quantity the lowest and the highest, with the combination that gives it."""
    f = grid()
    combos = corner_sets()
    keys = list(NAMED) + ["span_2m_db", "span_3m_db", "peak_db", "f_lo_hz", "f_hi_hz"]
    best: dict[str, dict[str, Any]] = {k: {"min": (math.inf, None), "max": (-math.inf, None)} for k in keys}
    for P in combos:
        m = metrics(circ, P, f)
        for k in keys:
            v = m[k]
            if v != v:
                continue
            if v < best[k]["min"][0]:
                best[k]["min"] = (v, P)
            if v > best[k]["max"][0]:
                best[k]["max"] = (v, P)
    return {"n_combinations": len(combos), "extremes": best}


def analyse(nl=None) -> dict[str, Any]:
    """Per channel: the typical response, the extremes and the corners the LTspice runs repeat."""
    nl = nl or NL.read()
    f = grid()
    out: dict[str, Any] = {"freq_hz": [float(x) for x in f], "channels": {}, "probe_stubs": probe_stubs(nl)}
    for ch in CHANNELS:
        circ = build(ch, nl)
        typ = metrics(circ, typical_params(), f)
        s = search(circ)
        sp = cached_typical(ch)
        out["channels"][ch] = {"spice_typ": None if sp is None else curve_metrics(f, spice_curve(sp, sp["_idx"], typical_params()["rout"], f)),
                               "typ": typ, "typ_curve_db": [float(x) for x in gain_db(circ, typical_params(), f)], "extremes": s["extremes"], "n_combinations": s["n_combinations"],
                               "jobs": [{"key": j["key"], "names": j["names"], "params": j["params"], "corner": describe(j["params"])} for j in jobs(ch, s["extremes"])]}
    return out


# --------------------------------------------------------------------------------------------------------------- LTspice deck
def _eng(x: float) -> str:
    return f"{x:.6g}"


def deck(items: list[tuple[dict[str, Any], dict[str, Any]]], title: str) -> str:
    """The LTspice netlist of one or more channels, each `(circuit, parameter set)`: board parts by reference, U45's amplifiers as LT6231
    subcircuits (`X<amp> in+ in- out V+ V- LT6231`), the rails at their DC levels so the amplifiers sit at their operating point."""
    names: dict[str, str] = {"0": "0"}

    def node(n):
        if n not in names:
            names[n] = "n" + "".join(ch if ch.isalnum() else "_" for ch in n.replace("+", "p").replace("-", "m").replace("/", "_"))
        return names[n]
    L = [f"* if_adc IFA-01: {title}",
         "* nets are the KiCad nets (analysis/_shared/netlist.py); 0 ohm jumpers are merged nodes",
         "* U45 is the LT6232 quad; LTspice's LTC2.lib holds the LT6231 dual of the same die, one subcircuit per amplifier"]
    saves = []
    for circ, P in items:
        cn = _canon(circ, spice=True)
        L += [f"* --- {circ['channel']}: {describe(P)}", f"* RL_*: inductor series loss, sheet maximum; CP_*: inductor self-capacitance, SRF at the sheet minimum", "* jumpers: " + ", ".join(f"{r} ({a} = {b})" for r, a, b in circ["merged"])]
        for el in elements(circ, P, spice=True):
            nm = el["name"] + "_" + circ["channel"] if el["name"] in ("VSP", "VSM", "ROP", "ROM") else el["name"]
            if el["kind"] == "V":
                L.append(f"{nm} {node(el['n1'])} {node(el['n2'])} DC 0 AC {el['value']:g}")
            else:
                L.append(f"{nm} {node(el['n1'])} {node(el['n2'])} {_eng(el['value'])}")
        for a in circ["amps"]:
            L.append(f"X{a['name']} {node(cn(a['inp']))} {node(cn(a['inm']))} {node(cn(a['out']))} {node(cn('/3V3A'))} 0 LT6231")
        saves += [node(cn(circ["adc"][0])), node(cn(circ["adc"][1]))]
    rails = {"/3V3A": ("VCC", V3V3A), "/mixer/5VF": ("V5VF", V_5VF), "/ADC_VCMA": ("VVCMA", V_VCM), "/ADC_VCMB": ("VVCMB", V_VCM)}
    body = [ln for ln in L if not ln.startswith("*")]
    for net, (nm, v) in rails.items():
        nn = node(net)
        if any(nn in ln.split() for ln in body):
            L.append(f"{nm} {nn} 0 {v}")
    L += [".lib LTC2.lib", ".ac dec 40 1k 100Meg", ".save " + " ".join(f"V({s})" for s in saves), ".end", ""]
    return "\n".join(L)


def adc_nodes(circ: dict[str, Any]) -> tuple[str, str]:
    """The SPICE node names of the two converter pins in `deck` (what `.save` names)."""
    t = deck([(circ, typical_params())], "nodes")
    line = next(ln for ln in t.splitlines() if ln.startswith(".save"))
    a, b = line[len(".save"):].split()
    return a[2:-1], b[2:-1]


# ------------------------------------------------------------------------------------------------------------------- jobs and cache
def job_key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def jobs(channel: str | None, extremes: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The LTspice runs: `channel=None` is the committed typical deck of both channels (`sim/if_ac.cir`); a channel gives its typical case and the
    corner of each extreme the screening reads (flatness, gain at 2 MHz) in its own deck."""
    if channel is None:
        items = [(build(c), typical_params()) for c in CHANNELS]
        txt = deck(items, "typical, both channels")
        return [{"key": job_key(txt), "names": ["typical_both"], "channel": "both", "params": typical_params(), "deck": txt,
                 "saves": [list(adc_nodes(c)) for c, _ in items]}]
    picks = {"typical": typical_params(), "flatness_worst": extremes["span_2m_db"]["max"][1], "gain_2m_min": extremes["g_2m"]["min"][1], "gain_2m_max": extremes["g_2m"]["max"][1]}
    picks = {k: {**P, "gbw_scale": 1.0} for k, P in picks.items()}     # the LTC2.lib model has no gain-bandwidth parameter: LTspice runs the passive corner with the library amplifier
    out: list[dict[str, Any]] = []
    circ = build(channel)
    for name, P in picks.items():
        txt = deck([(circ, P)], f"{channel} {name}")
        k = job_key(hashlib.sha256(describe(P).encode()).hexdigest() + txt.split("\n", 1)[1])   # the title line is not part of the circuit
        if k in [j["key"] for j in out]:
            out[[j["key"] for j in out].index(k)]["names"].append(name)
            continue
        out.append({"key": k, "names": [name], "channel": channel, "params": P, "deck": txt, "saves": [list(adc_nodes(circ))]})
    return out


def cached_result(key: str) -> dict[str, Any] | None:
    p = SPICE_DIR / f"{key}.json"
    return json.loads(p.read_text()) if p.is_file() else None


def spice_curve(res: dict[str, Any], idx: int, rout: float, f: np.ndarray) -> np.ndarray:
    """The LTspice gain `V_adc / V_200` (dB) of channel `idx` of a stored result on the frequency grid `f` (log-frequency interpolation)."""
    fs = np.asarray(res["freq_hz"])
    mag = np.asarray(res["channels"][idx]["mag_db"]) + 20 * math.log10((rout + Z_REF) / Z_REF)
    return np.interp(np.log(f), np.log(fs), mag)


def spice_check(nl=None) -> dict[str, Any]:
    """Each stored LTspice run against the nodal solve of the same parameter set, and the quantities LTspice gives. A job with no stored result is listed as missing."""
    out: dict[str, Any] = {"jobs": {}, "missing": [], "worst_diff_db": 0.0}
    f = grid()
    band = (f >= BAND_LO_HZ * (1 - 1e-9))
    for ch in CHANNELS:
        circ = build(ch, nl)
        ex = search(circ)["extremes"]
        for j in jobs(ch, ex):
            res = cached_result(j["key"])
            if res is None:
                out["missing"].append(j["key"])
                continue
            P = j["params"]
            sp = spice_curve(res, 0, P["rout"], f)
            nd = gain_db(circ, P, f)
            d = float(np.max(np.abs(sp - nd)[band]))
            m2 = band & (f <= BAND_HI_HZ * (1 + 1e-9))
            out["jobs"][f"{ch}:{'+'.join(j['names'])}"] = {"key": j["key"], "max_diff_db_20k_3m": d, "corner": describe(P),
                                                           "spice": {k: float(np.interp(math.log(v), np.log(f), sp)) for k, v in NAMED.items()} | {"span_2m_db": float(sp[m2].max() - sp[m2].min())},
                                                           "nodal": {k: float(np.interp(math.log(v), np.log(f), nd)) for k, v in NAMED.items()} | {"span_2m_db": float(nd[m2].max() - nd[m2].min())}}
            out["worst_diff_db"] = max(out["worst_diff_db"], d)
    return out


def cached_typical(channel: str) -> dict[str, Any] | None:
    """The stored LTspice result of the typical case of one channel, with the index of the channel inside it; None when it has not been run."""
    j = jobs(channel, search(build(channel))["extremes"])[0]
    res = cached_result(j["key"])
    return None if res is None else {**res, "_idx": 0}


# ------------------------------------------------------------------------------------------------------ probe stubs on the IF nets
def probe_stubs(nl=None) -> dict[str, Any]:
    """The bridged solder jumpers that tie a probe pad to the mixer IF nets and to the converter's input nets, and what they add.

    The netlist gives each `SolderJumper_2_Bridged` with one pin on a net of `CHANNELS` (mixer side or converter side) and the other on a private net with one
    `SolderPad_1_Circle`. The stub is the pad plus the jumper's pads; its capacitance is a parallel plate to the first inner plane (the L1-L2 prepreg of
    `analysis/_shared/stackup.yaml`), taken over the bounding boxes of the copper pads of the board file (an upper bound: the 1 mm circle fills 79 % of its box) and
    without the track between pad and jumper (its length is a layout fact not read here). A bridged jumper connects the pad at DC, so the stub is shunt capacitance only."""
    import yaml
    from analysis._shared import board_geometry as BG
    nl = nl or NL.read()
    pads = BG.read().pads
    st = yaml.safe_load((ROOT / "analysis" / "_shared" / "stackup.yaml").read_text())
    pre = next(lay for lay in st["layers"] if lay["kind"] == "dielectric")
    h_m, er = float(pre["thickness_mm"]) * 1e-3, float(pre["er"])
    if_nets = {n for spec in CHANNELS.values() for n in spec["mixer"]} | {"/ADC1+", "/ADC1-", "/ADC2+", "/ADC2-"}    # the mixer pins and the nets the converter's pins reach through R97 to R100
    rows = []
    for ref, comp in sorted(nl.comps.items()):
        if not ref.startswith("JP") or "SolderJumper_2" not in comp["value"]:
            continue
        nets = nl.byref[ref]
        hit = [n for n in nets.values() if n in if_nets]
        if not hit:
            continue
        stub = next(n for n in nets.values() if n not in hit)
        pad_refs = [r for r, _ in nl.nets[stub] if r != ref]
        if len(pad_refs) != 1 or "SolderPad" not in nl.comps[pad_refs[0]]["value"]:
            continue
        bb = lambda r: (pads[r][2] - pads[r][0]) * (pads[r][3] - pads[r][1])      # noqa: E731  mm^2
        area_mm2 = bb(pad_refs[0]) + bb(ref)
        rows.append({"jumper": ref, "pad": pad_refs[0], "net": hit[0], "stub_net": stub, "area_mm2": area_mm2,
                     "c_pf": 8.8541878128e-12 * er * area_mm2 * 1e-6 / h_m * 1e12})
    return {"stubs": rows, "h_mm": h_m * 1e3, "er": er, "c_max_pf": max(r["c_pf"] for r in rows), "c_total_pf": sum(r["c_pf"] for r in rows),
            "ref_c_pf": PAS.C100P_TOL * 100.0, "ref_what": "the +-5 % tolerance of one 100 pF converter-pin capacitor (C163 to C168)"}
