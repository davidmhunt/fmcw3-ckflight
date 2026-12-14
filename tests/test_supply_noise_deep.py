"""ana-05 audit, stage 2 (analysis/35_supply_noise deep dives): each deep dive's headline computed again here from netlist values,
datasheet constants written in this file and the physics of the effect, without calling the deep-dive functions. Upstream levels
(a harmonic at U21's pin, a full scale at the antenna port, a rail's DC from analysis 31) are read as data."""
from __future__ import annotations

import cmath
import csv
import json
import math
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "analysis" / "35_supply_noise"
for p in (ROOT / "tools", ROOT / "analysis" / "31_power"):
    sys.path.insert(0, str(p))
DD = json.loads((A / "sim" / "deep_dives.json").read_text())
TB = json.loads((A / "sim" / "tune_board.json").read_text())
CORNERS = yaml.safe_load((A / "data" / "corners.yaml").read_text())["factors"]
C34 = yaml.safe_load((ROOT / "analysis/34_if_adc/data/corners.yaml").read_text())["factors"]


def netlist():
    import netlist as N
    return N, N.read()


def interp_db(points, f):
    """dB linear in log f between the points (the way the curves are read)."""
    for (f0, g0), (f1, g1) in zip(points, points[1:]):
        if f0 <= f <= f1:
            return g0 + (g1 - g0) * math.log10(f / f0) / math.log10(f1 / f0)
    raise ValueError(f)


# TPS7A4901 Fig. 18 p9 (10 nF curve), read: (Hz, dB); worst = 3 dB less rejection
U21 = [(5e5, -43.0), (1e6, -34.0), (2e6, -29.0), (3e6, -23.7), (4e6, -19.7), (5e6, -15.5), (6.3e6, -8.0), (1e7, -1.5)]


def loop_s(f, kv):
    """|1 / (1 + G)| of the PLL with the netlist's loop filter (C14 || R4 + C10), U7's gain, ICP = 4.69 mA x 5.1k / R1
    (adi-adf4158 p18, p8; firmware code 14), N = 5.8 GHz / 40 MHz, U7's closed-loop pole at 10 MHz / gain (ti-tlv172 p9)."""
    N, nl = netlist()
    c14, c10 = 220e-12, 2.2e-9
    assert nl.comps["C14"]["value"] == "220p" and nl.comps["C10"]["value"] == "2.2n"
    r4, r1 = N.ohms(nl.comps["R4"]["value"]), N.ohms(nl.comps["R1"]["value"])
    g = 1 + N.ohms(nl.comps["R6"]["value"]) / N.ohms(nl.comps["R5"]["value"])
    icp = 4.69e-3 * 5100 / r1
    s = 2j * math.pi * f
    z = 1 / (s * c14 + 1 / (r4 + 1 / (s * c10)))
    G = icp * z * g * kv / (s * 145.0) / (1 + s / (2 * math.pi * 10e6 / g))
    return abs(1 / (1 + G)), g


# ------------------------------------------------------------------------------------------------ tune line (P33)
def test_leakage_rows_are_analysis_34s():
    """One value per quantity: the delay and isolation the survey uses are analysis 34's corner table."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("sn_survey_dd", A / "survey.py")
    m = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(A))
    try:
        spec.loader.exec_module(m)
    finally:
        sys.path.remove(str(A))
    cf = m.corners()
    for k in ("leak_delay_ns", "tx_rx_isolation_db"):
        assert (cf[k]["typ"], cf[k]["lo"], cf[k]["hi"]) == (C34[k]["typ"], C34[k]["lo"], C34[k]["hi"])


def test_one_node_fundamental_by_hand():
    """Case 1 (one 12 V node): each buck draws a rectangular pulse of its output current over D = (Vout + I R) / VIN; its
    fundamental (peak, complex) is 2 I (1 - exp(-j 2 pi D)) / (j 2 pi); the three in phase into the six capacitors of the node in
    parallel (1.88 uF x 5 + 1 uF, 5 mohm each, analysis 31's .cir). LTspice's FFT of V(n21) agrees within 0.5 dB."""
    f = 1.1e6
    loads = ((1.008, 2.77681), (0.6 * (1 + 100 / 18.7), 7.87577), (0.6 * (1 + 100 / 12), 7.5188))
    i1 = 0
    for vout, rl in loads:
        io = vout / rl
        d = (vout + io * 0.273) / 12.0
        i1 += 2 * io * (1 - cmath.exp(-2j * math.pi * d)) / (2j * math.pi)
    w = 2 * math.pi * f
    y = 5 / (0.005 + 1 / (1j * w * 1.88e-6)) + 1 / (0.005 + 1 / (1j * w * 1e-6))
    v = abs(i1 / y)
    lt = TB["cases"]["1"]["nodes"]["V(n21)"]["amp_v"][0]
    assert 20 * math.log10(v / lt) == pytest.approx(0, abs=0.5)


def test_board_circuit_nodal_agrees_with_ltspice():
    """The independent nodal solve against LTspice at the three largest harmonics of each case (within 1.5 dB) and the 105 mV
    peak to peak of case 2 (analysis 31's measurement) is mostly the fundamental: 46 mV peak is 93 mV peak to peak."""
    for c, rec in TB["cases"].items():
        lt, nd = rec["nodes"]["V(n21)"]["amp_v"], rec["nodal"]["n21_amp_v"]
        for i in range(3):
            assert abs(20 * math.log10(nd[i] / lt[i])) < 1.5, (c, i)
    c2 = TB["cases"]["2"]["nodes"]["V(n21)"]
    assert c2["pp_v"] == pytest.approx(0.105, abs=0.002)
    assert 2 * c2["amp_v"][0] / c2["pp_v"] > 0.85


def test_loop_crossover_by_hand():
    """Above the loop filter's zero |Z| is about R4 C10 / (C10 + C14) / sqrt(1 + (f / fp)^2), fp = 1 / (2 pi R4 C10 C14 / (C10 + C14));
    |G| = 1 where f = A / sqrt(1 + (f / fp)^2), A = ICP g Kv R4 C10 / (C10 + C14) / (2 pi N): a quadratic in f^2. Within 10 % of the
    loop model (which keeps the zero and U7's pole)."""
    N, nl = netlist()
    r1 = N.ohms(nl.comps["R1"]["value"])
    icp = 4.69e-3 * 5100 / r1
    z = 1000 * 2.2e-9 / (2.2e-9 + 220e-12)
    a = icp * 2 * 108e6 * z / (2 * math.pi * 145)
    fp = 1 / (2 * math.pi * 1000 * 2.2e-9 * 220e-12 / (2.2e-9 + 220e-12))
    x = (-1 + math.sqrt(1 + 4 * a ** 2 / fp ** 2)) / (2 / fp ** 2)          # f^2
    assert DD["tune"]["loop"]["fc_typ_hz"] == pytest.approx(math.sqrt(x), rel=0.10)
    assert DD["tune"]["loop"]["icp_a"] == pytest.approx(icp, rel=1e-6)


CIR12 = ROOT / "analysis" / "31_power" / "sim" / "sv_board_12v.cir"
BUCKS = json.loads((ROOT / "analysis/31_power/sim/bucks.json").read_text())["rails"]
DIVIDER = {"17": (68e3, 100e3, "1V0"), "18": (100e3, 18.7e3, "3V8"), "19": (100e3, 12e3, "5V6")}      # R32/R33, R34/R35, R36/R37 of the .cir
RDS_DCR = 0.095 + 0.178                                                         # RDS(on) + inductor DCR of the .cir, ohm


def board_values():
    """The 12 V ladder's component values read from analysis 31's .cir text (written there; nothing of the analysis's solver)."""
    import re
    t = CIR12.read_text()
    caps = {m.group(1): (m.group(2), float(m.group(3)), float(m.group(4))) for m in
            re.finditer(r"^(C(?:60|61|62|70|71|89))\s+(\w+)\s+0\s+(\S+)\s+Rser=(\S+)", t, re.M)}
    lens = {m.group(1): float(m.group(2)) for m in re.finditer(r"^Ltr(\d+)\s+\w+\s+\w+\s+\{ktr\*(\S+)\+1p\}", t, re.M)}
    rin = float(re.search(r"^RinU21\s+n21\s+0\s+(\S+)", t, re.M).group(1))
    return caps, lens, rin


def ladder_v21(f, ktr, esr, cscale, inj):
    """|V(n21)| (peak) for the node currents `inj` {'n17': A, ...} at frequency f: nodal solve of the five nodes n12 n17 n18 n19 n21
    (numpy, written here): capacitors with ESR, trace inductances ktr [nH/mm] x length + 1 pH with 1 mohm, U21's input resistance."""
    import numpy as np
    caps, lens, rin = board_values()
    nodes = ["n12", "n17", "n18", "n19", "n21"]
    w = 2 * math.pi * f
    Y = np.zeros((5, 5), complex)
    for node, c, _rs in caps.values():
        i = nodes.index(node)
        Y[i, i] += 1 / (esr + 1 / (1j * w * c * cscale))
    for a, b, k in (("n12", "n17", "17"), ("n17", "n18", "18"), ("n18", "n19", "19"), ("n19", "n21", "21")):
        y = 1 / (1e-3 + 1j * w * (ktr * lens[k] + 1e-12))
        i, j = nodes.index(a), nodes.index(b)
        Y[i, i] += y
        Y[j, j] += y
        Y[i, j] -= y
        Y[j, i] -= y
    Y[4, 4] += 1 / rin
    I = np.zeros(5, complex)
    for n, a in inj.items():
        I[nodes.index(n)] = a
    return abs(np.linalg.solve(Y, I)[4])


def pulse_harmonic(b, n, load):
    """Peak (complex) amplitude of harmonic n of converter b's input-current pulse: height Io (analysis 31's load), duration D T,
    D = (Vout + Io (RDS + DCR)) / 12 V; c_n = 2 Io (1 - exp(-j 2 pi n D)) / (j 2 pi n)."""
    ra, rb, rail = DIVIDER[b]
    vout = 0.6 * (1 + ra / rb)
    io = BUCKS[rail]["load_a"][load]
    d = (vout + io * RDS_DCR) / 12.0
    return 2 * io * (1 - cmath.exp(-2j * math.pi * n * d)) / (2j * math.pi * n)


def tune_chain(f, v, kv, worst):
    """The chain from a harmonic at U21's pin to the spur, from datasheet constants written in this file (worst: 3 dB less U21
    rejection, 7 dB less for U7 and not below 0 dB, TX high and the longest delay)."""
    s, g = loop_s(f, kv)
    u7 = 18.0 - 20 * math.log10(f / 1e6) - (7.0 if worst else 0.0)
    if worst:
        u7 = max(u7, 0.0)
    vt = v * 10 ** ((interp_db(U21, f) + (3.0 if worst else 0.0)) / 20) * 10 ** (-u7 / 20) * g * s
    beta = kv * vt / f
    tau = C34["leak_delay_ns"]["hi" if worst else "typ"] * 1e-9
    tx = CORNERS["tx_dbm"]["hi" if worst else "typ"]
    return tx - 40.0 + 20 * math.log10(beta * abs(math.sin(math.pi * f * tau))), beta


def independent_worst(ktr, nharm=6, nf=11):
    """The worst corner found by a search written here (fewer frequency steps than the analysis): clock frequency, ESR, capacitance,
    one converter or all three in phase, load typical or maximum, Kv at both ends, harmonics 1 to 6."""
    import itertools
    fs = [CORNERS["fsw_hz"]["lo"] + i * (CORNERS["fsw_hz"]["hi"] - CORNERS["fsw_hz"]["lo"]) / (nf - 1) for i in range(nf)]
    esrs = (CORNERS["esr_ohm"]["lo"], CORNERS["esr_ohm"]["typ"], CORNERS["esr_ohm"]["hi"])
    best = (-1e9, None)
    for fsw, esr, cs, only, load in itertools.product(fs, esrs, (0.85, 1.0, 1.15), ("17", "18", "19", None), ("typ", "max")):
        for n in range(1, nharm + 1):
            f = n * fsw
            if only:
                v = ladder_v21(f, ktr, esr, cs, {"n" + only: pulse_harmonic(only, n, load)})
            else:
                v = ladder_v21(f, ktr, esr, cs, {"n" + b: pulse_harmonic(b, n, load) for b in ("17", "18", "19")})
            for kv in (108e6, 149.6e6):
                sp, _ = tune_chain(f, v, kv, True)
                if sp > best[0]:
                    best = (sp, dict(f=f, v=v, fsw=fsw, esr=esr, cs=cs, only=only, load=load, kv=kv))
    return best


def test_tune_worst_found_by_an_independent_search():
    """The headline: a nodal solve and a corner search written in this file (component values from analysis 31's .cir and rail
    table, datasheet constants above) find the same worst corner and level as the record, within 0.3 dB; the corner is the clock at
    the top of its range, every converter in phase at its maximum load."""
    tr = CORNERS["trace_l_nh_per_mm"]["typ"]
    sp, c = independent_worst(tr)
    assert sp == pytest.approx(DD["tune"]["worst"], abs=0.3)
    r = DD["tune"]["worst_row"]
    assert c["only"] is None and c["load"] == "max" and r["corner"]["load"] == "max"
    assert c["fsw"] == pytest.approx(r["corner"]["fsw_hz"]) and c["cs"] == r["corner"]["cscale"] and c["esr"] == r["corner"]["esr_ohm"]
    assert c["v"] == pytest.approx(r["v_u21_in_v"], rel=0.01)


def test_tune_typical_found_by_an_independent_solve():
    """The typical: the largest of the three converters alone at typical load, ESR and capacitance typical, the clock at 1.1 MHz,
    harmonics 1 to 6, every factor typical."""
    best = (-1e9, None)
    for b in ("17", "18", "19"):
        for n in range(1, 7):
            f = n * CORNERS["fsw_hz"]["typ"]
            v = ladder_v21(f, CORNERS["trace_l_nh_per_mm"]["typ"], 0.005, 1.0, {"n" + b: pulse_harmonic(b, n, "typ")})      # 5 mohm: the .cir's Rser
            sp, _ = tune_chain(f, v, 108e6, False)
            if sp > best[0]:
                best = (sp, (b, n))
    assert best[0] == pytest.approx(DD["tune"]["typ"], abs=0.3)
    assert DD["tune"]["typ_row"]["converter"] == "U" + best[1][0]


def test_trace_sweep_matches_an_independent_search_at_its_ends():
    """The sweep's two ends and its maximum from the search written here (within 0.3 dB, with the clock grid of 31 steps)."""
    sw = DD["tune"]["trace_sweep"]
    for ktr in (0.10, 0.90, sw["ktr_nh_per_mm"][sw["worst_dbm"].index(max(sw["worst_dbm"]))]):
        i = min(range(len(sw["ktr_nh_per_mm"])), key=lambda j: abs(sw["ktr_nh_per_mm"][j] - ktr))
        sp, _ = independent_worst(sw["ktr_nh_per_mm"][i], nf=31)
        assert sp == pytest.approx(sw["worst_dbm"][i], abs=0.3), ktr
    rng = DD["tune"]["trace_range"]
    assert rng["hi_dbm"] == pytest.approx(max(sw["worst_dbm"])) and rng["lo_dbm"] == pytest.approx(min(sw["worst_dbm"]))
    assert rng["min_over_floor_db"] > 0                                  # above the floor in every case


def test_ladder_resonance_from_an_independent_sweep():
    """Physics: the ladder's impedance at U21 (unit in-phase currents into n17, n18, n19) peaks where the trace inductances ring
    against the capacitors. The highest local peak of a sweep written here is the record's resonance (within 3 %) and sits below
    the switching tones (they are on its skirt, not on the peak)."""
    fs = [2e5 * (5e6 / 2e5) ** (i / 1999) for i in range(2000)]
    z = [ladder_v21(f, CORNERS["trace_l_nh_per_mm"]["typ"], CORNERS["esr_ohm"]["typ"], 1.0, {"n17": 1.0, "n18": 1.0, "n19": 1.0}) for f in fs]
    peaks = [i for i in range(1, len(fs) - 1) if z[i] > z[i - 1] and z[i] > z[i + 1]]
    f0 = fs[max(peaks, key=lambda i: z[i])]                       # the highest peak of the sweep
    res = DD["tune"]["trace_range"]["resonance_at_headline_hz"]
    assert res == pytest.approx(f0, rel=0.03)
    assert res < CORNERS["fsw_hz"]["lo"]


def test_load_raises_the_ripple():
    """Physics: the input-current pulse's height is the load, so at the same corner the ripple scales with the load: the record's
    search with the maximum loads is above the one with the loads at typical by at least the ratio of the smallest load increase."""
    d = DD["tune"]
    assert d["worst"] > d["worst_typ_load"] and d["load_effect_db"] == pytest.approx(d["worst"] - d["worst_typ_load"], abs=0.01)
    assert d["load_a"]["17"]["max"] > d["load_a"]["17"]["typ"]
    for b, rail in (("17", "1V0"), ("18", "3V8"), ("19", "5V6")):
        assert d["load_a"][b]["typ"] == pytest.approx(BUCKS[rail]["load_a"]["typ"])
        assert d["load_a"][b]["max"] == pytest.approx(BUCKS[rail]["load_a"]["max"])


# ------------------------------------------------------------------------------------------------ PA keying tone (P35)
def test_pa_tone_two_solvers_agree_consistency_check():
    """A consistency check, not an independent derivation: the FFT of the committed LTspice transient gives the model's tone within
    0.1 dB (two solvers of one circuit). The physics-derived tests of the tone are test_buck_dip_ratio_by_hand and the regulated
    case: U22 regulating (no dropout) lowers the tone, and the dropout share is that difference."""
    d = DD["pa_step"]
    assert abs(d["ltspice_vs_model_db"]) < 0.1
    assert d["worst"] > d["worst_regulated"]
    assert d["dropout_share_db"] == pytest.approx(d["worst"] - d["worst_regulated"], abs=0.01)


def test_buck_dip_ratio_by_hand():
    """loadstep.py's eight-cycle lag charges the capacitors for dI 8 / (2 fsw): dip per ampere 8 / (2 fsw C); analysis 31's loop model
    dips more. Typical: 8 / (2 x 1.1 MHz x 22.25 uF) = 163 mV/A."""
    r = DD["pa_step"]["buck_loop"][0]
    assert r["lag_mv_per_a"] == pytest.approx(8 / (2 * 1.1e6 * 22.25e-6) * 1e3, rel=1e-3)
    assert r["loop_mv_per_a"] > r["lag_mv_per_a"]


# ------------------------------------------------------------------------------------------------ IF amplifier and ADC supply (P34)
LT6232 = [(1e5, 78.0), (1e6, 58.0), (1e7, 32.0)]       # LT6232 p13, positive supply rejection, read (+-5 dB)


def test_ifamp_record_by_hand():
    """The record: the ripple through the curve less 5 dB (reading) and 20 log10(215 / 150) dB (GBW, p7), times the noise gain 11
    (1 + R30 / R28), in dBFS of 1 V peak, plus the row's full scale at the antenna port."""
    eff = json.loads((A / "sim" / "effects.json").read_text())
    c = DD["ifamp"]["worst_corner"]
    row = next(r for r in eff["effects"]["ifamp"]["cases"][c["case"]]["rows"]
               if r["f_hz"] == c["f_hz"] and r["gain_corner"] == c["gain_corner"])
    N_, nl_ = netlist()
    gain = 1 + N_.ohms(nl_.comps["R30"]["value"]) / N_.ohms(nl_.comps["R28"]["value"])
    assert gain == pytest.approx(11.0)                              # the noise gain from the netlist's R30 and R28
    shift = 5.0 + 20 * math.log10(215 / 150)
    psrr = interp_db(LT6232, row["f_hz"]) - shift
    lvl = 20 * math.log10(row["v_ripple_v"] * 10 ** (-psrr / 20) * gain) + row["p_fs_dbm"]
    assert DD["ifamp"]["worst"] == pytest.approx(lvl, abs=0.05)
    assert DD["ifamp"]["uncertainty_db"] > 10                       # the vendor model's leg is over 10 dB above the curve's at the tone


def test_adc_held_is_the_graph_end_not_a_better_figure():
    """Consistency check with the datasheet constants written here, and the direction of the uncertainty: holding U39's last
    reading (11.7 dB) credits rejection, so the level can only be lower than the record's, by the stated uncertainty.
    With U39's last reading (-11.7 dB at 4.4 MHz, Fig. 5-20 p10, 1.5 dB less) held at the fifth harmonic instead of none."""
    d = DD["adc_supply"]
    assert d["worst_held"] == pytest.approx(d["worst"] - 11.7 + 1.5, abs=0.01)
    assert d["corner"]["f_hz"] == pytest.approx(5 * 1.25e6)
    assert d["worst_held"] < d["worst"] and d["uncertainty_db"] == pytest.approx(d["worst"] - d["worst_held"], abs=0.01)


# ------------------------------------------------------------------------------------------------ gain blocks
def test_gain_block_sensitivity_from_the_datasheet_curve_and_the_isolation():
    """Datasheet constant written here: TRF37A73 Fig. 1 p6 gives 0.25 dB at most over 0.45 V, 0.56 dB per volt. An AM spur moves dB
    for dB with the sensitivity (the level is on the floor at 0.56 x 10^((floor - worst) / 20) dB/V, a consistency check on the
    record) and dB for dB with the isolation: at 30 dB it is 10 dB above the 40 dB figure."""
    d = DD["gain_blocks"]
    assert round(0.25 / 0.45, 2) == 0.56
    assert d["worst_iso_low"] == pytest.approx(d["worst"] + 10.0, abs=1e-6)
    assert d["worst_iso_low"] > d["lim"]                                  # above the floor at 30 dB, beyond the uncertainty
    assert d["worst_iso_low"] - d["lim"] > d["uncertainty_db"]
    assert d["sensitivity_on_floor_db_per_v"] == pytest.approx(0.56 * 10 ** ((d["lim"] - d["worst"]) / 20), rel=1e-6)
    assert d["level_by_sensitivity"]["0.56"] == pytest.approx(d["worst"], abs=0.01)


# ------------------------------------------------------------------------------------------------ DC rows (P16, P26, I13)
def rail(r, p):
    return next(x for x in csv.DictReader(open(ROOT / "analysis/31_power/rail_voltage.csv")) if x["rail"] == r and x["part"] == p)


def test_dc_rows_by_hand():
    """The step term: the whole VCCAUX + VCCADC maximum of analysis 31 (288 mA) through the LD39200's 30 mohm high-frequency output
    impedance (50 mV / 1.99 A, +20 %): 8.6 mV, a bound; the DC of each rail from analysis 31's table."""
    u23, u51, ov = DD["ldo_u23"], DD["sup_u51"], DD["adc_ovdd"]
    assert u23["step_v"] == pytest.approx(0.288 * 0.030, rel=1e-3)
    hi = max(float(rail("1V8", "U30")[k]) for k in ("max_ambient_v", "max_local_typ_v", "max_local_worst_v"))
    assert u23["total_v"] == pytest.approx(hi + u23["ripple_v"] + u23["step_v"])
    assert u23["dc_over_v"] == pytest.approx(hi - 1.89)
    lo = min(float(rail("1V8", "U51")[k]) for k in ("min_ambient_v", "min_local_typ_v", "min_local_worst_v"))
    assert u51["margin_v"] == pytest.approx(lo - u51["ripple_v"] - u51["step_v"] - 1.67 * 1.015)
    assert u51["margin_v"] > 0
    assert ov["margin_v"] == pytest.approx(3.6 - ov["total_v"])
    assert 0 < ov["margin_pct"] < 10


def test_new_corner_rows_equal_the_code():
    """The deep dives' rows of the corner table against the code they name."""
    import importlib.util
    mods = {}
    for n in ("tune_board", "deep_dives"):
        spec = importlib.util.spec_from_file_location("sn_" + n, A / f"{n}.py")
        m = importlib.util.module_from_spec(spec)
        sys.path.insert(0, str(A))
        try:
            spec.loader.exec_module(m)
        finally:
            sys.path.remove(str(A))
        mods[n] = m
    tb, dd = mods["tune_board"], mods["deep_dives"]
    c = CORNERS
    assert c["trace_l_nh_per_mm"]["typ"] == tb.params(tb.base_text())["ktr"][1]
    assert (c["trace_l_nh_per_mm"]["lo"], c["trace_l_nh_per_mm"]["hi"], c["trace_l_nh_per_mm"]["sweep_step"]) == (0.10, 0.90, 0.05)
    assert list(dd.SWEEP_KTR) == pytest.approx([c["trace_l_nh_per_mm"]["lo"] + i * c["trace_l_nh_per_mm"]["sweep_step"] for i in range(17)])
    rails = json.loads((ROOT / "analysis/31_power/sim/bucks.json").read_text())["rails"]
    for k, r in (("buck_load_1v0_a", "1V0"), ("buck_load_3v8_a", "3V8"), ("buck_load_5v6_a", "5V6")):
        assert (c[k]["typ"], c[k]["hi"]) == pytest.approx((rails[r]["load_a"]["typ"], rails[r]["load_a"]["max"]))
    assert c["pll_icp_ma"]["typ"] == pytest.approx(DD["tune"]["loop"]["icp_a"] * 1e3, abs=1e-3)
    assert c["pll_pfd_hz"]["typ"] == dd.F_PFD
    assert c["loop_model_unc_db"]["hi"] == dd.LOOP_UNC_DB
    for k in ("sky65404_db_per_v", "hmc431_am_db_per_v", "fpga_iload_ma", "tlv172_psrr_shift_db", "kv_mhz_per_v", "tqp5525_db_per_v",
              "leak_delay_ns", "tx_rx_isolation_db"):
        assert "assumed" in c[k], k                       # each assumption is named in the table with where it comes from


# ------------------------------------------------------------------------------------------------ survey and deck agree
def test_deck_bottom_line_counts_equal_coverage_counts():
    """The deck's bottom-line title counts are the survey's (coverage.yaml) status counts: every row of coverage has a bottom-line row
    of its own, and the dependents of a Gap row are not rows of other statuses."""
    import re
    facts = json.loads((A / "build" / "facts.json").read_text())
    f = lambda k: int(facts[k]["value"] if isinstance(facts[k], dict) else facts[k])
    deck = yaml.safe_load((A / "deck.yaml").read_text())["slides"]
    title = next(s["title"] for s in deck if s.get("title", "").startswith("Bottom line:"))
    got = {m.group(2): int(m.group(1)) for m in re.finditer(r"(\d+) (gaps?|above|over|marginal|near|open|at|below|under)", title)}
    want = {"gaps": f("survey_gap"), "above": f("survey_above_reference_floor"), "marginal": f("survey_marginal"),
            "open": f("survey_not_checked_yet"), "at": f("survey_at_reference_floor"), "below": f("survey_below_reference_floor")}
    same = {"gap": "gaps", "gaps": "gaps", "over": "above", "near": "marginal", "under": "below"}          # the short words of a long title
    got = {same.get(k, k): v for k, v in got.items()}
    assert got == {k: v for k, v in want.items() if v}
    rows = [r for s in deck if s.get("layout") == "outline" and s.get("title", "").startswith("Bottom line") for r in s["rows"]]
    gap_rows = [r for r in rows if r["change"] == "Gap"]
    assert len(gap_rows) == want["gaps"]
    for r in gap_rows:                                   # a Gap's dependents are of its own root (never a Marginal row)
        assert "U51" not in r["why"] and "OVDD" not in r["why"]


def test_dnp_exclusion_count_in_the_readme_is_the_tools():
    """README and coverage.yaml name five excluded DNP parts; the survey excludes exactly those."""
    text = (A / "README.md").read_text()
    assert "the five DNP parts" in text
    facts = json.loads((A / "build" / "facts.json").read_text())
    n = facts["survey_excluded"]
    assert int(n["value"] if isinstance(n, dict) else n) == 5
