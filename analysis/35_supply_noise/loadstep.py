"""ana-05 step 4 (second half): the load step when the PA is keyed with the ramp. The as-built firmware switches the PA U14 (netlist: symbol
value TQP5525, MPN QPA9501TR13; the fitted part is the MPN, whose sheet gives the current and the supply range used here) on for the
ramp and off in the gap of every chirp (docs/firmware-asbuilt.md section 3: 100 us on, 10 us off, PA mode 1), so the 5V6 buck (U19), the 5 V
regulator (U22) and the capacitors behind the beads see a current square wave of 0 to 0.52 A (typical) or 0.65 A (maximum) at 9.09 kHz. This
model gives the dip and the overshoot at U22's input, U22's output, the PA, the mixer and the PLL charge pump against their operating ranges,
and the tone the step makes on the mixer's IF pull-up rail in the IF band, in dBFS through the IF model of ana-04 (the method of effects.py).

    ./run --native python3 analysis/35_supply_noise/loadstep.py [--check] [--show] [--verbose] [--set NAME=VALUE]
    ./run --sim-batch python3 -u analysis/35_supply_noise/loadstep_sim.py        (LTspice transient of the same circuit)

The circuit (one element list, written as a netlist and an .asc for LTspice and solved in numpy by `solve`; nets and capacitors come from
the netlist through paths.py: the lumps of identical parts, derated, with ESR and ESL, the vendor bead models):

  U19 (LMR51420, the 5V6 buck), averaged.  Its loop needs `NCYC` switching cycles to bring the inductor current to the new load ("eight or more",
      ti-lmr51420 p18); the capacitors supply the difference meanwhile: the sheet's eq. 14, C > (1/2) 8 dI / (fsw dV), i.e. a charge dI 4 / fsw.
      The averaged model is a current source that follows the current U22 draws through a first-order lag of time constant tau = (NCYC / 2) / fsw
      (the same charge, dI NCYC / (2 fsw)); with the capacitors of the 5V6 net (derated) a dip of about dI tau / C appears. It is the sheet's
      stated limit, not the loop of the part: loop stability and the true response need the bench (finding P18). fsw takes its minimum and
      maximum of the sheet. A 1 Mohm to a 5.6 V reference only sets the DC level.
  U22 (LD39200, 5 V from 5V6).  Regulating: an ideal 5 V source behind  Z = R_hf || (R_dc + s L1) , the closed-loop output impedance fitted to the
      load transient of the sheet (Figure 26 p14: 10 mA to 2 A, 10 uF, dip about 50 mV with a recovery of about 40 us): R_hf = 50 mV / 1.99 A,
      tau_r = L1 / R_dc... written as L1 = R_hf tau_r, R_dc from the sheet's static load regulation (0.1 %/A typical, 0.4 %/A maximum, Table 5
      p6). The rejection of the 5V6 ripple (>= 41 dB, step 2) is not in the circuit: it is bounded in `psrr_bound_mv`. In dropout (the worst case of
      finding P10: the 5V6 minimum less the 250 mV maximum dropout is below the set point) the regulator is its pass element, R_on = V_dropout / 2 A
      between 5V6 and 5 V, and every change of 5V6 reaches the load.
  Loads.  FB2 (PLL charge pump), FB13 (the mixer) and FB4 (the PA) from their vendor models; the capacitors behind them; the PA is the current
      source, a trapezoid of 0 to dI, rise and fall time `EDGE_S` (assumed: the sheet gives none; sensitivity below), 100 us at the 50 % points.

Excursions are taken against the time average of the periodic waveform (the firmware repeats the step every 110 us, so the circuit never settles
to the DC state of ana-01): the dip is `min(v) - mean`, the overshoot `max(v) - mean`, added to the static corners of ana-01 (rail_voltage.csv:
the mixer and PA pins with the bead drops; regulators.json: the dropout output). That adds worst to worst (the static corner and the dynamic one are
not simultaneous with certainty), a stated bound.

Corners (every combination is evaluated, the worst is found): the capacitors of each of the five nets at their minimum and maximum (tolerance,
class band, DC bias: paths.lumps), ESR and ESL at both ends, the bead scale 0.75 / 1 / 1.25, R_hf nominal and +20 % (reading error of the graph),
tau_r 20 / 40 / 80 us, fsw min and max, the two states of U22. The response is linear in the PA current, so it is solved for 1 A and scaled to
the typical and the maximum PA current. The three cases of the other steps: typical; worst over tolerance, supply and ambient; worst with the
local temperature (the static corners change; the network corners do not).

Tone.  The harmonics of the chirp rate in the IF band (limits.yaml / the target set: if_min to if_max) at /mixer/5VF, through the pull-up
R51 to R54 into the IF model of ana-04, with the mismatch credit and the bound without it (effects.py). The first harmonic in the band is the third
(27 kHz): the 9.09 kHz fundamental and the second (18 kHz) are below the 20 kHz minimum.

Periodic and isolated.  The wave is the as-built firmware's, a 10 us gap between 100 us pulses: the gap is shorter than the regulators' recovery,
so the excursions of the periodic wave are smaller than those of one isolated step (and a longer lag of the buck, 16 cycles, gives smaller periodic excursions
still, `sensitivity`). `isolated_step` gives the sheet's own bound for a long gap, which the user's chirp may have. The 1000 harmonics ring (Gibbs) by
about 2 % on a 100 ns edge: an overestimate.

Not shown: the PA's gain change with its supply (an amplitude modulation of the leakage at the chirp rate: needs the PA's gain against VCC, unpublished),
the 12 V reflection of the step (0.34 A at the 12 V input, through U21 and U7: bounded below as a number), the real buck loop (bench).

Fit uncertainty.  The closed-loop impedance of U22 is a fit to one scope picture (+-20 %). Each case's worst corner of each direction is solved
again with R_hf (and the inductance L1 = R_hf tau_r with it) scaled by 1 -+ 20 %; the larger change of the excursion is `fit_unc_high_v` /
`fit_unc_low_v` of the node's case, the uncertainty the checks carry (0 in dropout, where the fit is not used).

Validity.  Small signal around the average; the regulators' closed-loop impedance is a fit to one scope picture (+-20 %) at 0.4 V headroom and
10 uF; the 5V6 buck is the sheet's design rule; the bead models are at 0 A and 25 C.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
for p in (ROOT / "analysis" / "30_requirements", ROOT / "analysis" / "34_if_adc", ROOT / "analysis" / "31_power", HERE):
    sys.path.insert(0, str(p))
import paths as P  # noqa: E402
S = P.S
import effects as E  # noqa: E402
import capability as CAP  # noqa: E402
import datasheet as DS  # noqa: E402
import regulators as RG  # noqa: E402
import bucks as B  # noqa: E402
import if_model as M  # noqa: E402
import targets as T  # noqa: E402
import limits as LIM  # noqa: E402

DATA = whatif.data_dir(HERE)
OUT = DATA / "sim" / "loadstep.json"
CASES_OUT = DATA / "sim" / "loadstep_cases.json"
RAIL_CSV = ROOT / "analysis" / "31_power" / "rail_voltage.csv"
REGJ = ROOT / "analysis" / "31_power" / "sim" / "regulators.json"

CASES = E.CASES
CASE_TEXT = E.CASE_TEXT
LD = "st-ld39200-datasheet"
LMR = "ti-lmr51420-datasheet"

# ---- constants, each with its source -----------------------------------------------------------------------------------------
I_PA = DS.QPA_FLOOR                       # qorvo-qpa9501 p2: 520 typ / 650 max mA at 22 dBm (the current at 24.4 dBm is not on file, P12)
T_ON_S = CAP.ASBUILT["t_s"]               # 100 us: PA on during the ramp (docs/firmware-asbuilt.md section 3, FMCW3_record.py lines 20 and 41)
T_GAP_S = CAP.ASBUILT["gap_s"]            # 10 us: PA off in the gap (FMCW3_record.py line 21)
PERIOD_S = T_ON_S + T_GAP_S
F0_HZ = 1.0 / PERIOD_S
EDGE_S = 100e-9                           # ASSUMED: the rise and fall time of the PA's supply current (no sheet figure); sensitivity below
EDGE_SWEEP_S = (100e-9, 1e-6, 4e-6)       # 4 us is the edge of the sheet's own load-step picture (Figure 26 p14)
NCYC = 8                                  # ti-lmr51420 p18 eq. 14: "eight or more" clock cycles for the loop to settle
NCYC_SWEEP = (8, 16)
# LD39200 Figure 26 p14 (load transient, no Cbyp, VIN 3.7 V, VOUT 3.3 V, 10 mA to 2 A, CIN = COUT = 10 uF), read on a 400 dpi render: the dip of the
# output is one division of 50 mV (+-10 mV) and it recovers with a time constant of about 40 us (+-20 us)
LD_STEP_A, LD_DIP_V, LD_DIP_ERR = 1.99, 0.050, 0.20
TAU_R_S = (20e-6, 40e-6, 80e-6)
LD_LOADREG = (0.001, 0.004)               # st-ld39200 Table 5 p6: static load regulation 0.1 %/A at 25 C, 0.4 %/A over TJ -40 to 125 C
R_HF = (LD_DIP_V / LD_STEP_A, LD_DIP_V * (1 + LD_DIP_ERR) / LD_STEP_A)
R_BIAS = 1e6                              # ohm: sets the DC level of the 5V6 node only
V_BIAS = 5.6
HARMONICS = 1000                          # to 9 MHz: the edge of 100 ns has its first spectral zero at 10 MHz
SAMPLES = 4096
NETS = ("rail", "reg", "mixer", "pa", "vp")
NODES = dict(rail="power_5v6", reg="5v", mixer="mixer_5vf", pa="net_u14_vcc2", vp="net_u1_vp")
NODE_PART = dict(rail="U22 (input)", reg="U22 (output)", mixer="U29", pa="U14", vp="U1")
BEADS = dict(mixer="FB13", pa="FB4", vp="FB2")
STATES = ("regulated", "dropout")


# ---- the network ------------------------------------------------------------------------------------------------------------
def topo():
    return P.topology("5V")


def net_names(t):
    return dict(rail=t["rail_net"], reg=t["start"], mixer="/mixer/5VF", pa="Net-(U14-VCC2)", vp="Net-(U1-VP)")


def bead_dc_ohm(ref):
    """DC resistance of a bead's vendor model (every inductor shorted: the last series resistor), ohm."""
    parts, ports = P.read_subckt(P.BEAD_MPN[P.NL.comps[ref]["mpn"]])
    return [v for k, n, a, b, v in parts if k == "R" and ports[1] in (a, b)][0]


def nominal(t):
    return dict(cap={n: "typ" for n in NETS}, esr=math.sqrt(P.ESR_RANGE[0] * P.ESR_RANGE[1]), esl=(P.ESL_RANGE[0] + P.ESL_RANGE[1]) / 2,
                bead=1.0, rhf=R_HF[0], tau_r=TAU_R_S[1], rdc=LD_LOADREG[0], fsw=S.FSW["typ"], ncyc=NCYC, edge=EDGE_S, state="regulated")


def v_out_typ():
    return RG.vout_corners("U22", "local_worst")["typ"]


def r_on_ohm(case_max=True):
    """Pass element of U22 in dropout: the sheet's dropout at its rated current over that current (Table 5 p6: 250 mV max, 110 to 135 mV typ at 2 A)."""
    v = RG.FAM["LD39200"]["vdo"]
    return (v["max"] if case_max else v["typ"]) / v["rated_a"]


def elements(corner, i_pa_a=1.0):
    """The circuit of one corner as a list of dicts (name, kind, nodes, value, ref); kinds R L C V I and B (a behavioural source: `value` is a
    dict with `mode` 'in' or 'lag', `sense` the V source whose current it follows)."""
    t = topo()
    nets = net_names(t)
    el = []
    add = lambda name, kind, a, b, v, ref="": el.append(dict(name=name, kind=kind, nodes=(a, b), value=v, ref=ref))  # noqa: E731
    esr, esl = corner["esr"], corner["esl"]
    for key in NETS:
        net = nets[key]
        node = NODES[key]
        for name, refs, mpn, st in P.lumps(net, t):
            n = len(refs)
            m1, m2 = f"{name}_a".lower(), f"{name}_b".lower()
            add(name, "C", node, m1, P.cap_value(st, corner["cap"][key]) * n, ",".join(refs))
            add("R" + name, "R", m1, m2, esr / n, ",".join(refs))
            add("L" + name, "L", m2, "0", esl / n, ",".join(refs))
    add("RBIAS", "R", "power_5v6", "vbias", R_BIAS, "DC level")
    add("VBIAS", "V", "vbias", "0", f"{V_BIAS}", "DC level")
    reg = "5v"
    if corner["state"] == "regulated":
        add("VREG", "V", "vreg", "0", f"{v_out_typ():.6g}", "U22 set point")
        add("VSN", "V", "vreg", "zin", "0", "U22 output current")
        add("RHF", "R", "zin", reg, corner["rhf"], "U22")
        add("RDC", "R", "zin", "zl", corner["rdc"] * v_out_typ(), "U22")
        add("LRG", "L", "zl", reg, corner["rhf"] * corner["tau_r"], "U22")
        el.append(dict(name="BIN", kind="B", nodes=("power_5v6", "0"), value=dict(mode="in", sense="VSN"), ref="U22 input current"))
    else:
        add("VSN", "V", "power_5v6", "zin", "0", "U22 input current")
        add("RON", "R", "zin", reg, r_on_ohm(), "U22 in dropout")
    el.append(dict(name="BBK", kind="B", nodes=("0", "power_5v6"), value=dict(mode="lag", sense="VSN", tau=corner["ncyc"] / 2 / corner["fsw"]),
                   ref="U19 averaged"))
    for key, ref in BEADS.items():
        sc = corner["bead"][ref] if isinstance(corner["bead"], dict) else corner["bead"]
        el += P.bead_elements(ref, reg, NODES[key], sc)
    ton50 = T_ON_S
    el.append(dict(name="IPA", kind="I", nodes=(NODES["pa"], "0"), ref="U14",
                   value=f"PULSE(0 {i_pa_a:g} 0 {corner['edge']:.6g} {corner['edge']:.6g} {ton50 - corner['edge']:.6g} {PERIOD_S:.6g})"))
    return el


def harmonic_currents(edge, n=HARMONICS):
    """Complex Fourier coefficient c_n (A per A of step, so that i(t) = sum 2 Re c_n e^(j n w0 t)) of the trapezoid of `elements`: rises at t = 0, 50 %
    width T_ON_S, rise and fall `edge`: c_n = f0 T_on sinc(n pi f0 T_on) sinc(n pi f0 edge) exp(-j n w0 t_centre)."""
    k = np.arange(1, n + 1)
    sinc = lambda x: np.sinc(x / np.pi)  # noqa: E731
    centre = T_ON_S / 2 + edge / 2
    return F0_HZ * T_ON_S * sinc(k * np.pi * F0_HZ * T_ON_S) * sinc(k * np.pi * F0_HZ * edge) * np.exp(-2j * np.pi * k * F0_HZ * centre)


def solve(el, freqs):
    """Complex node voltages (V per A of PA step, at the PA source) of the element list at `freqs`: {node: array}. Nodal analysis with the voltage
    sources as branches; the behavioural sources stamp their gain on the branch current they follow. The PA source is the unit current."""
    nodes = sorted({n for e in el for n in e["nodes"] if n != "0"})
    idx = {n: i for i, n in enumerate(nodes)}
    vs = [e for e in el if e["kind"] == "V"]
    n = len(nodes) + len(vs)
    col = {e["name"]: len(nodes) + i for i, e in enumerate(vs)}
    F = len(freqs)
    w = 2j * np.pi * np.asarray(freqs, float)
    Y = np.zeros((F, n, n), complex)
    rhs = np.zeros((F, n), complex)

    def stamp(a, b, y):
        for i, j, s in ((a, a, 1), (b, b, 1), (a, b, -1), (b, a, -1)):
            if i in idx and j in idx:
                Y[:, idx[i], idx[j]] += s * y

    for e in el:
        a, b = e["nodes"]
        k = e["kind"]
        if k == "R":
            stamp(a, b, 1.0 / e["value"])
        elif k == "C":
            stamp(a, b, w * e["value"])
        elif k == "L":
            stamp(a, b, 1.0 / (w * e["value"]))
        elif k == "I":
            if a in idx:
                rhs[:, idx[a]] -= 1.0          # the PA draws 1 A out of its node
        elif k == "V":
            r = col[e["name"]]
            for nn, s in ((a, 1), (b, -1)):
                if nn in idx:
                    Y[:, idx[nn], r] += s
                    Y[:, r, idx[nn]] += s
        elif k == "B":
            v = e["value"]
            g = 1.0 if v["mode"] == "in" else 1.0 / (1 + w * v["tau"])
            c = col[v["sense"]]
            if a in idx:
                Y[:, idx[a], c] += g           # a current g i leaves node a
            if b in idx:
                Y[:, idx[b], c] -= g
    x = np.linalg.solve(Y, rhs[..., None])[..., 0]
    return {nn: x[:, i] for nn, i in idx.items()}


def waveform(z, edge):
    """Periodic waveform (V per A of step, deviation from the average) of an impedance array over the harmonics, SAMPLES points per period."""
    c = harmonic_currents(edge)
    spec = np.zeros(SAMPLES // 2 + 1, complex)
    spec[1:HARMONICS + 1] = SAMPLES * c * z
    return np.fft.irfft(spec, SAMPLES)


FREQS = F0_HZ * np.arange(1, HARMONICS + 1)


def metrics(corner, i_pa):
    """Per node: dip, overshoot (V, against the average) and the harmonic amplitudes (V peak) for a PA current i_pa (A)."""
    z = solve(elements(corner), FREQS)
    out = {}
    for key in NETS:
        zz = z[NODES[key]]
        v = waveform(zz, corner["edge"]) * i_pa
        out[key] = dict(dip_v=float(v.min()), over_v=float(v.max()), pp_v=float(v.max() - v.min()),
                        h_v=(2 * np.abs(harmonic_currents(corner["edge"]) * zz) * i_pa))
    return out


def corner_space():
    """Every combination of the flags (regulated: R_hf and the recovery time count; dropout: they do not exist, the pass element is a resistor)."""
    flags = []
    for caps in itertools.product(("min", "max"), repeat=len(NETS)):
        for esr, esl, bead, fsw in itertools.product(P.ESR_RANGE, P.ESL_RANGE, P.BEAD_SCALES, (S.FSW["min"], S.FSW["max"])):
            base = dict(cap=dict(zip(NETS, caps)), esr=esr, esl=esl, bead=bead, fsw=fsw, ncyc=NCYC, edge=EDGE_S)
            flags.append(dict(base, state="dropout", rhf=R_HF[0], tau_r=TAU_R_S[1], rdc=LD_LOADREG[1]))
            for rhf, tau_r in itertools.product(R_HF, TAU_R_S):
                flags.append(dict(base, state="regulated", rhf=rhf, tau_r=tau_r, rdc=LD_LOADREG[1]))
    return flags


# ---- static corners ------------------------------------------------------------------------------------------------------------
def static_rows():
    import csv
    rows = {}
    for r in csv.DictReader(RAIL_CSV.open()):
        if r["rail"] == "5V":
            rows[r["part"].split()[0]] = r
    return rows


def static_levels(case, state, key, i_pa_max):
    """(low, high) static voltage of a node in a case and a state of U22. Regulated: the output corners of ana-01's rail_voltage.csv, the low side
    less the bead drop at the pin (the csv's own rule: FB13 54 mV, FB2 1 mV; FB4 has no sheet there, so its drop is the vendor model's DC
    resistance at the largest scale times the PA current). Dropout: the dropout output of regulators.json (the highest the output can be then)."""
    rows = static_rows()
    reg = json.loads(REGJ.read_text())["regulators"]["U22"]
    if key == "rail":
        r = RG.input_rail("5V6", "local_worst" if case == "local_worst" else "ambient")
        return (r["typ"], r["typ"]) if case == "typ" else (r["min"], r["max"])
    row = rows[dict(reg="U29", mixer="U29", pa="U14", vp="U1")[key]]
    drop = {"reg": 0.0, "pa": bead_dc_ohm("FB4") * i_pa_max * P.BEAD_SCALES[-1]}.get(key, float(row["bead_drop_mv"]) / 1000.0)
    if case == "typ":
        v = float(row["typ_v"])
        return v, v
    lo, hi = {"ambient": ("min_ambient_v", "max_ambient_v"), "local_worst": ("min_local_worst_v", "max_local_worst_v")}[case]
    if state == "dropout":
        d = reg["headroom"]["cases"][case]["dropout_output_v"]
        return d - drop, d
    return float(row[lo]) - drop, float(row[hi])


def ranges(key):
    """(rec_min, rec_max, abs_max or None, source) of the part at a node: the load ranges of regulators.py, U22's input range."""
    if key == "rail":
        f = RG.FAM["LD39200"]
        return f["vin_op"][0], f["vin_op"][1], 7.0, f["vin_src"][0:2] + ["VIN 1.25 to 6.0 V, absolute maximum 7 V (Table 3 p5)"]
    if key == "reg":
        return None, None, None, None
    name = dict(mixer="U29", pa="U14", vp="U1")[key]
    for part, lo, hi, sheet, page, what in RG.LOAD_RANGES["U22"]:
        if part.split()[0] == name:
            return lo, hi, None, [sheet, page, what]
    raise KeyError(key)


# ---- the circuit for LTspice (a netlist and an .asc from one list of parts) ----------------------------------------------------
TRAN_STOP_PERIODS = 12
TRAN_START_PERIODS = 11
TRAN_STEP_S = 20e-9


def spice_parts(el):
    """([(name, kind, nodes, value text)], [directive lines]): the passive and source parts, and the behavioural sources as `B` lines. The lag of
    the averaged buck is a behavioural copy of the current of VSN through a 1 ohm and a capacitor of tau farads (a first-order lag)."""
    parts, direc = [], []
    for e in el:
        k = e["kind"]
        if k == "B":
            v = e["value"]
            a, b = e["nodes"]
            if v["mode"] == "in":
                direc.append(f"B{e['name'][1:]} {a} {b} I=I({v['sense']})")
            else:
                direc.append(f"B{e['name'][1:]} {a} {b} I=V(lag)")
                direc.append(f"BLG lagin 0 V=I({v['sense']})")
                parts += [("RLG", "R", ("lagin", "lag"), "1"), ("CLG", "C", ("lag", "0"), f"{v['tau']:.6g}")]
            continue
        val = e["value"] if k in "VI" else f"{e['value']:.6g}" + (" Rser=0" if k == "L" else "")
        parts.append((e["name"], k, e["nodes"], val if isinstance(val, str) else f"{val}"))
    return parts, direc


def tran_directives():
    stop, start = TRAN_STOP_PERIODS * PERIOD_S, TRAN_START_PERIODS * PERIOD_S
    return [f".tran 0 {stop:.6g} {start:.6g} {TRAN_STEP_S:.6g}", ".options plotwinsize=0"]


def netlist_text(el, title):
    parts, direc = spice_parts(el)
    out = [f"* ana-05 {title}", "* every R, L, C is named for the part it stands for; BIN, BBK are the behavioural sources of U22 and the averaged U19"]
    out += [f"{n} {a} {b} {v}" for n, k, (a, b), v in parts] + direc + tran_directives() + [".end", ""]
    return "\n".join(out)


def drawing(el, title):
    """The circuit drawn with tools/asc_draw.py (ana-05 audit): the 5V6 rail with the averaged buck (BBK, a lagged copy of U22's current),
    U22's input current (BIN), the DC bias and the capacitors; U22 (regulating: the set point, the current sense VSN, R_hf across
    R_dc + L; in dropout: R_on from 5V6); the lag (BLG, RLG, CLG); then FB13, FB4 and FB2 from 5 V with their capacitors and the PA
    current IPA. The elements come from the netlist text; returns the asc_draw.Drawing."""
    import asc_draw as AD
    text = netlist_text(el, title)
    els = AD.elements_from_netlist(text)
    dirs = AD.parse_netlist(text)[1]
    src = {e["name"]: e for e in el}
    for e in els:
        refs = str(src.get(e["name"], {}).get("ref", ""))
        if e["kind"] == "C" and "," in refs:
            e["members"] = refs.split(",")
    names = {e["name"] for e in els}
    t = topo()
    nets = net_names(t)

    def chains(key):
        return [(n, "R" + n, "L" + n) for n, _r, _m, _s in P.lumps(nets[key], t) if n in names]
    refs = sorted({r for x in el for r in str(x.get("ref", "")).split(",") if r[:1] in "CFLRU" and r[1:2].isdigit()} | {"U19", "U22", "U14"},
                  key=lambda r: (r.rstrip("0123456789"), int("".join(ch for ch in r if ch.isdigit()) or 0)))
    D = AD.Drawing(els, title="ana-05 " + title, source="2-RX schematic (kicad/fmcw3.kicad_sch through analysis/31_power/netlist.py): "
                   "5V6 (U19), U22, 5 V, FB13 to the mixer, FB4 to the PA, FB2 to the PLL charge pump",
                   refs=refs, directives=dirs, labels=("power_5v6", "5v", "net_u14_vcc2", "mixer_5vf", "net_u1_vp", "lag"),
                   notes=["BBK: U19 averaged, a first-order lag (RLG, CLG: tau = NCYC / 2 / fsw) of U22's current I(VSN) (behavioural).",
                          "U22 regulating: VREG behind R_hf || (R_dc + L), fitted to st-ld39200 Fig. 26 p14; in dropout R_on = Vdo / I.",
                          "IPA: the PA's current, 100 us on, 10 us off (the as-built chirp)."])
    r = D.row("5V6: the averaged buck BBK, U22's input current, the DC bias and the 5V6 capacitors")
    first = [x for x in ("BBK", "BIN") if x in names]
    r.start(NODES["rail"] if "rail" in NODES else "power_5v6").shunt(*first, ("RBIAS", "VBIAS"), *chains("rail"))
    if "VREG" in names:
        r = D.row("U22 regulating: set point VREG, current sense VSN, R_hf with R_dc + L in parallel")
        r.start("vreg").shunt("VREG").series("VSN").series("RHF").shunt(*chains("reg"))
        r.start("zin").series("RDC").series("LRG")
    else:
        r = D.row("U22 in dropout: its pass element R_on from 5V6, the current sense VSN")
        r.start("power_5v6").series("VSN").series("RON").shunt(*chains("reg"))
    r = D.row("the lag of the averaged buck: BLG copies I(VSN), RLG and CLG delay it")
    r.start("lagin").shunt("BLG").series("RLG").shunt("CLG")
    for key, ref in BEADS.items():
        node = NODES[key]
        r = D.row("%s from 5 V to %s and its capacitors%s" % (ref, node, ", the PA current" if "IPA" in names and node == NODES.get("pa") else ""))
        r.start("5v").series(f"R{ref}_1", across=(f"L{ref}_1",)).series(f"R{ref}_2", across=(f"L{ref}_2",))
        r.series(f"R{ref}_3", across=(f"L{ref}_3",)).series(f"R{ref}_4")
        extra = ["IPA"] if node == NODES.get("pa") else []
        r.shunt(*chains(key), *extra)
        r.start("5v").series(f"C{ref}_1")
    return D


def asc_text(el, title):
    """The same circuit as a wired schematic (tools/asc_draw.py; the drawing checks itself against the netlist)."""
    return drawing(el, title).asc()


def parse_cir(text):
    """{name: (kind, nodes, value)} and the set of directive lines of a netlist written by `netlist_text`."""
    out, direc = {}, []
    for line in text.splitlines():
        t = line.split()
        if not t or t[0].startswith("*") or t[0] == ".end":
            continue
        if t[0].startswith(".") or t[0][0] == "B":
            direc.append(line.strip())
        else:
            out[t[0]] = (t[0][0], (t[1], t[2]), " ".join(t[3:]))
    return out, direc


def sim_cases(d):
    """{name: (corner, PA current A)} the three circuits LTspice runs: the typical corner, and the worst corners of the PA dip (regulated) and of
    the mixer overshoot (dropout) at the maximum PA current."""
    nw = d["sim_corners"]
    return {"typ": (nominal(topo()), d["inputs"]["i_pa_typ_a"]), "worst_regulated": (nw["regulated"], d["inputs"]["i_pa_max_a"]),
            "worst_dropout": (nw["dropout"], d["inputs"]["i_pa_max_a"])}


# ---- the tone in the IF band -------------------------------------------------------------------------------------------------------
def tone_setup():
    ts = T.load("default")
    p = T.params(ts)
    if_min, if_max = float(p["if_min_hz"]["value"]), float(p["if_max_hz"]["value"])
    ambient = (float(T.value(ts, "ambient_min_c")), float(T.value(ts, "ambient_max_c")))
    k = [n for n in range(1, HARMONICS + 1) if if_min <= n * F0_HZ <= if_max]
    f = [n * F0_HZ for n in k]
    chain = E.Chain(f, ambient)
    nl = M.netlist()
    i_d = chain.pull_current_per_v200()
    r_pull = M.nominal("R54", nl)
    mismatch = 2 * M.tolerance("R54", nl)[0]
    v_fs = float(E.AN.v(E.AN.LTC2292, "span_vpp")) / 2
    return dict(k=k, f=f, chain=chain, i_d=i_d, r_pull=r_pull, mismatch=mismatch, v_fs=v_fs, if_min=if_min, if_max=if_max)


def tone_peak_rank_db(h_v, ts):
    """The size (dB, volts of the pull-up node equivalent) of the largest credited in-band harmonic, to rank the corners of the search. The level at the antenna
    port is this plus a constant of the case (the IF gain that refers the ADC level to the antenna port cancels), so the ranking by it is the ranking by dBm."""
    v = np.asarray(h_v)[np.array(ts["k"]) - 1] / ts["r_pull"] / ts["i_d"] * ts["mismatch"]
    return 20 * math.log10(float(v.max()))


def tone_levels(h_v, ts, case):
    """dBFS (credited, bound) of every in-band harmonic of the mixer node (V peak `h_v` over all harmonics) in a case. In a worst case both ends of the
    receive and IF gains are evaluated (effects.CASE_KEYS_LOW: referred to the antenna port the tone is largest at the low gain) and the larger level
    at the antenna port is the row of that harmonic."""
    rows = []
    for n, f in zip(ts["k"], ts["f"]):
        v = float(h_v[n - 1])
        cand = []
        for keys in ((E.CASE_KEYS[case],) if case == "typ" else (E.CASE_KEYS[case], E.CASE_KEYS_LOW[case])):
            rxk, ifk = keys[0], keys[1]
            g = 10 ** (ts["chain"].gain_db(ifk, f) / 20)
            v_bound = (v / ts["r_pull"]) / ts["i_d"] * g
            lv = E.level_dbfs_peak(v_bound * ts["mismatch"], ts["v_fs"])
            pf = E.pfs_dbm(20 * math.log10(g), E.rx_gain_db(rxk), ts["v_fs"], M.V200_LOAD_OHM)
            cand.append(dict(n=n, f_hz=f, v_mixer_v=v, if_gain_db=20 * math.log10(g), level_dbfs=lv, level_dbfs_bound=E.level_dbfs_peak(v_bound, ts["v_fs"]),
                             p_fs_dbm=pf, level_antenna_dbm=lv + pf, gain_corner="low" if keys is E.CASE_KEYS_LOW[case] and case != "typ" else "as case"))
        rows.append(max(cand, key=lambda r: r["level_antenna_dbm"]))
    return rows


# ---- the build ------------------------------------------------------------------------------------------------------------------
def build():
    t = topo()
    ts = tone_setup()
    i_typ, i_max = I_PA["typ_mA"] / 1e3, I_PA["max_mA"] / 1e3
    nom = nominal(t)
    corners = corner_space()
    # worst corner per node and direction (regulated and dropout kept apart), at 1 A
    best = {(k, s, d): None for k in NETS for s in STATES for d in ("dip", "over")}
    best_tone = {s: None for s in STATES}
    for c in corners:
        m = metrics(c, 1.0)
        for k in NETS:
            for d, key, sign in (("dip", "dip_v", -1), ("over", "over_v", 1)):
                cur = best[(k, c["state"], d)]
                if cur is None or P.beats(sign * m[k][key], sign * cur[0][k][key]):   # a tie (P.TIE_RES) keeps the earlier corner
                    best[(k, c["state"], d)] = (m, c)
        lv = tone_peak_rank_db(m["mixer"]["h_v"] * i_max, ts)
        if best_tone[c["state"]] is None or lv - best_tone[c["state"]][0] > P.TIE_RES:   # dB; a tie keeps the earlier corner
            best_tone[c["state"]] = (lv, c, m)
    out = dict(source="analysis/35_supply_noise/loadstep.py (ana-05 step 4); chirp from analysis/30_requirements/capability.py ASBUILT",
               case_text=CASE_TEXT, inputs=dict(i_pa_typ_a=i_typ, i_pa_max_a=i_max, t_on_s=T_ON_S, t_gap_s=T_GAP_S, f0_hz=F0_HZ, edge_s=EDGE_S,
                                                  ncyc=NCYC, r_hf_ohm=list(R_HF), tau_r_s=list(TAU_R_S), load_regulation=list(LD_LOADREG),
                                                  r_on_ohm=r_on_ohm(), v_out_typ_v=v_out_typ(), n_corners=len(corners),
                                                  fb4_dc_ohm=bead_dc_ohm("FB4"), if_band_hz=[ts["if_min"], ts["if_max"]],
                                                  first_if_harmonic=ts["k"][0], mismatch=ts["mismatch"]),
               nodes={}, tones={}, limits={k: dict(id=k, status=LIM.load("default")[k]["status"]) for k in ("spur_limit_dbm", "adc_headroom_db")})
    # typical
    m_typ = metrics(nom, i_typ)
    for k in NETS:
        node = dict(part=NODE_PART[k], net=net_names(t)[k], node=NODES[k], cases={})
        lo_r, hi_r, abs_r, src = ranges(k)
        node.update(rec_min_v=lo_r, rec_max_v=hi_r, abs_max_v=abs_r, source=src)
        for case in CASES:
            if case == "typ":
                dyn = dict(dip=m_typ[k]["dip_v"], over=m_typ[k]["over_v"], corner="nominal", state="regulated")
                lo, hi = static_levels("typ", "regulated", k, i_typ)
                res = dict(static_low_v=lo, static_high_v=hi, dip_v=dyn["dip"], over_v=dyn["over"], low_v=lo + dyn["dip"], high_v=hi + dyn["over"],
                           state_low="regulated", state_high="regulated")
            else:
                cand_lo, cand_hi = [], []
                for s in STATES:
                    sl, sh = static_levels(case, s, k, i_max)
                    m, c = best[(k, s, "dip")]
                    dip = m[k]["dip_v"] * i_max
                    m2, c2 = best[(k, s, "over")]
                    over = m2[k]["over_v"] * i_max
                    cand_lo.append((sl + dip, s, sl, dip, c))
                    cand_hi.append((sh + over, s, sh, over, c2))
                lo = min(cand_lo, key=lambda x: x[0])
                hi = max(cand_hi, key=lambda x: x[0])
                res = dict(static_low_v=lo[2], static_high_v=hi[2], dip_v=lo[3], over_v=hi[3], low_v=lo[0], high_v=hi[0], state_low=lo[1],
                           state_high=hi[1], corner_low=lo[4], corner_high=hi[4])
            # the uncertainty of the U22 fit: the worst corner of each direction solved again with R_hf (and so the inductance L1 = R_hf tau_r)
            # scaled by 1 -+ LD_DIP_ERR (the reading error of the one scope picture the fit rests on); a corner in dropout has no fit
            ipa = i_typ if case == "typ" else i_max
            for side, ck, mk, sign in (("low", "corner_low", "dip_v", -1), ("high", "corner_high", "over_v", 1)):
                c = nom if case == "typ" else res[ck]
                base = res["dip_v"] if side == "low" else res["over_v"]
                if c["state"] != "regulated":
                    res[f"fit_unc_{side}_v"] = 0.0
                    continue
                moved = [metrics(dict(c, rhf=c["rhf"] * s), 1.0)[k][mk] * ipa for s in (1 - LD_DIP_ERR, 1 + LD_DIP_ERR)]
                res[f"fit_unc_{side}_v"] = max(abs(m - base) for m in moved)
            if lo_r is not None:
                res.update(margin_low_v=res["low_v"] - lo_r, margin_high_v=hi_r - res["high_v"])
            if abs_r is not None:
                res["margin_abs_v"] = abs_r - res["high_v"]
            node["cases"][case] = res
        out["nodes"][k] = node
    # tone at the mixer pull-ups (typ at the typical current, nominal corner; the worst cases at the worst corner of each state)
    for case in CASES:
        if case == "typ":
            rows = tone_levels(m_typ["mixer"]["h_v"], ts, "typ")
            corner = "nominal"
        else:
            lvs = []
            for s in STATES:
                lv, c, m = best_tone[s]
                rows_s = tone_levels(m["mixer"]["h_v"] * i_max, ts, case)
                lvs.append((max(r["level_antenna_dbm"] for r in rows_s), s, c, rows_s))
            _, s, corner, rows = max(lvs, key=lambda x: x[0])
            corner = dict(corner, state=s)
        w = max(rows, key=lambda r: r["level_antenna_dbm"])
        out["tones"][case] = dict(rows=rows, worst=w, worst_bound_dbfs=max(r["level_dbfs_bound"] for r in rows), corner=corner)
    # sensitivity at the worst corner of the PA node (regulated): edge time, switching cycles, recovery time
    sens = {}
    base = best[("pa", "regulated", "dip")][1]
    for name, vals, key in (("edge_s", EDGE_SWEEP_S, "edge"), ("ncyc", NCYC_SWEEP, "ncyc"), ("tau_r_s", TAU_R_S, "tau_r")):
        sens[name] = []
        for v in vals:
            m = metrics(dict(base, **{key: v}), i_max)
            sens[name].append(dict(value=v, pa_dip_v=m["pa"]["dip_v"], pa_over_v=m["pa"]["over_v"], mixer_dip_v=m["mixer"]["dip_v"],
                                   rail_dip_v=m["rail"]["dip_v"], reg_dip_v=m["reg"]["dip_v"]))
    out["sensitivity"] = dict(corner=base, **sens)
    out["sim_corners"] = dict(regulated=base, dropout=best[("mixer", "dropout", "over")][1])
    # an isolated step (a gap much longer than the 10 us of the as-built firmware, the user's own chirp may have one): the sheet's eq. 14 charge on the
    # capacitors of the 5V6 net at their minimum, an upper bound of the dip of the rail that the periodic model above does not reach
    c_min = sum(len(refs) * P.cap_value(st, "min") for _n, refs, _m, st in P.lumps(t["rail_net"], t))
    out["isolated_step"] = dict(rail_dip_v=-i_max * NCYC / (2 * S.FSW["min"]) / c_min, c_rail_min_f=c_min, ncyc=NCYC, fsw_hz=S.FSW["min"],
                                note="dI NCYC / (2 fsw C): eq. 14 of ti-lmr51420 p18 with the capacitors of the 5V6 net at their minimum; U22's own capacitors "
                                     "(behind its pass element) are not counted")
    # the pass-through of the 5V6 dip in the regulated state: the least rejection of step 2's worst curve over the band of the dip, a bound
    rail_dip = abs(out["nodes"]["rail"]["cases"]["local_worst"]["dip_v"])
    fgrid = np.logspace(math.log10(F0_HZ), math.log10(1.25e6), 60)
    rej = float(np.max(P.psrr_gain(P.psrr_points("U22", "worst"), fgrid)))
    out["psrr_bound_mv"] = dict(rail_excursion_v=rail_dip, rejection_db=-20 * math.log10(rej), passes_mv=rail_dip * rej * 1e3,
                                band_hz=[F0_HZ, 1.25e6])
    # the 12 V reflection: the step the 5V6 buck draws from the 12 V input (a bound: unit efficiency is optimistic, 0.9 used; the rail's ratio)
    v56 = out["nodes"]["rail"]["cases"]["typ"]["static_high_v"]
    out["input_12v"] = dict(step_a=i_max * v56 / (B.VIN_MIN * 0.9), note="5V6 x I_PA / (11.4 V x 0.9 efficiency); the 12 V dip is this current "
                                                                          "times the impedance of FB11 and the input capacitors (ana-01 input12v.py): not solved here")
    return out


def check(d):
    for k, n in d["nodes"].items():
        for c in CASES:
            r = n["cases"][c]
            assert r["dip_v"] <= 1e-12 and r["over_v"] >= -1e-12, (k, c, "dip above zero or overshoot below")
    assert d["tones"]["typ"]["worst"]["level_antenna_dbm"] <= max(d["tones"]["ambient"]["worst"]["level_antenna_dbm"], d["tones"]["local_worst"]["worst"]["level_antenna_dbm"]) + 1e-9
    return True


def files(d):
    out = {OUT: P.dumps(d)}
    cases = {}
    for name, (corner, ipa) in sim_cases(d).items():
        el = elements(corner, ipa)
        cir, asc = netlist_text(el, f"load step, {name}"), asc_text(el, f"load step, {name}")
        out[DATA / "sim" / f"loadstep_{name}.cir"] = cir
        out[DATA / "sim" / f"loadstep_{name}.asc"] = asc
        cases[name] = dict(corner=corner, i_pa_a=ipa, sha=hashlib.sha256(cir.encode()).hexdigest()[:16])
    meta = dict(period_s=PERIOD_S, samples=SAMPLES, start_periods=TRAN_START_PERIODS, nodes=[NODES[k] for k in NETS])
    out[CASES_OUT] = P.dumps(dict(meta=meta, cases=cases))
    return out


def show(d):
    for k, n in d["nodes"].items():
        print(f"{n['part']:14s} {n['net']}: recommended {n['rec_min_v']} to {n['rec_max_v']} V")
        for c in CASES:
            r = n["cases"][c]
            ml = r.get("margin_low_v")
            mh = r.get("margin_high_v")
            print(f"   {CASE_TEXT[c]:44s} static {r['static_low_v']:.3f} to {r['static_high_v']:.3f} V, dip {r['dip_v'] * 1e3:7.1f} mV, overshoot "
                  f"{r['over_v'] * 1e3:6.1f} mV, total {r['low_v']:.3f} to {r['high_v']:.3f} V"
                  + (f", margin {ml * 1e3:+.0f} / {mh * 1e3:+.0f} mV" if ml is not None else "")
                  + f"; fit uncertainty low {r['fit_unc_low_v'] * 1e3:.0f} / high {r['fit_unc_high_v'] * 1e3:.0f} mV")
    for c in CASES:
        w = d["tones"][c]["worst"]
        print(f"chirp-rate tone in the IF band, {CASE_TEXT[c]}: {w['level_dbfs']:.1f} dBFS (bound {d['tones'][c]['worst_bound_dbfs']:.1f}) at "
              f"{w['f_hz'] / 1e3:.1f} kHz")


def headlines(d):
    out = []
    for k, n in d["nodes"].items():
        for c in CASES:
            r = n["cases"][c]
            out += [(f"{n['part']}: dip, {CASE_TEXT[c]}", r["dip_v"] * 1e3, "mV"), (f"{n['part']}: overshoot, {CASE_TEXT[c]}", r["over_v"] * 1e3, "mV")]
    for c in CASES:
        out.append((f"chirp-rate tone in the IF band, {CASE_TEXT[c]}", d["tones"][c]["worst"]["level_dbfs"], "dBFS"))
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="loadstep", here=HERE, build=build, check=check, headlines=headlines, files=files, show=show)


if __name__ == "__main__":
    sys.exit(main())
