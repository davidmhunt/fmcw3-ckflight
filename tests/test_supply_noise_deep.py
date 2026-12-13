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
U21 = [(5e5, -43.0), (1e6, -34.0), (2e6, -29.0), (3e6, -23.7), (4e6, -19.7)]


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


def test_tune_worst_by_hand():
    """The record's worst spur from the harmonic at U21's pin it names: U21 (Fig. 18, 3 dB less), U7 (18 dB at 1 MHz, -20 dB per
    decade, 7 dB less), U7's gain, the loop's |S|, Kv, the small-index sideband beta |sin(pi f tau)| on the leakage (TX high less
    the 40 dB isolation)."""
    r = DD["tune"]["worst_row"]
    f, v = r["f_hz"], r["v_u21_in_v"]
    kv = 149.6e6 if r["corner"]["kv"] == "hi" else 108e6
    s, g = loop_s(f, kv)
    u7 = max(18.0 - 20 * math.log10(f / 1e6) - 7.0, 0.0)
    vt = v * 10 ** ((interp_db(U21, f) + 3.0) / 20) * 10 ** (-u7 / 20) * g * s
    beta = kv * vt / f
    tau = C34["leak_delay_ns"]["hi"] * 1e-9
    assert 2 * beta * abs(math.sin(math.pi * f * tau)) < 0.2      # the beat's index is small: J1 / J0 = b / 2 within 0.1 dB
    spur = CORNERS["tx_dbm"]["hi"] - C34["tx_rx_isolation_db"]["typ"] + 20 * math.log10(beta * abs(math.sin(math.pi * f * tau)))
    assert DD["tune"]["worst"] == pytest.approx(spur, abs=0.2)
    assert DD["tune"]["resonance_case"] >= DD["tune"]["worst"] >= DD["tune"]["typ"]


def test_tune_typical_by_hand():
    r = DD["tune"]["typ_row"]
    f, v = r["f_hz"], r["v_u21_in_v"]
    s, g = loop_s(f, 108e6)
    u7 = 18.0 - 20 * math.log10(f / 1e6)
    beta = 108e6 * v * 10 ** (interp_db(U21, f) / 20) * 10 ** (-u7 / 20) * g * s / f
    tau = C34["leak_delay_ns"]["typ"] * 1e-9
    spur = CORNERS["tx_dbm"]["typ"] - 40.0 + 20 * math.log10(beta * abs(math.sin(math.pi * f * tau)))
    assert DD["tune"]["typ"] == pytest.approx(spur, abs=0.2)
    # the 10 ns named case: 20 log10(sin(pi f 10 ns) / sin(pi f 1 ns)), about 20 dB at 1.1 MHz
    d = 20 * math.log10(math.sin(math.pi * f * C34["leak_delay_ns"]["hi"] * 1e-9) / math.sin(math.pi * f * tau))
    assert DD["tune"]["typ_10ns"] - DD["tune"]["typ"] == pytest.approx(d, abs=0.3)


# ------------------------------------------------------------------------------------------------ PA keying tone (P35)
def test_pa_tone_ltspice_equals_model():
    """The FFT of the committed LTspice transient gives the model's tone within 0.1 dB (two solvers of one circuit)."""
    assert abs(DD["pa_step"]["ltspice_vs_model_db"]) < 0.1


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
    shift = 5.0 + 20 * math.log10(215 / 150)
    psrr = interp_db(LT6232, row["f_hz"]) - shift
    lvl = 20 * math.log10(row["v_ripple_v"] * 10 ** (-psrr / 20) * 11.0) + row["p_fs_dbm"]
    assert DD["ifamp"]["worst"] == pytest.approx(lvl, abs=0.05)
    assert DD["ifamp"]["uncertainty_db"] > 10                       # the vendor model's leg is over 10 dB above the curve's at the tone


def test_adc_held_by_hand():
    """With U39's last reading (-11.7 dB at 4.4 MHz, Fig. 5-20 p10, 1.5 dB less) held at the fifth harmonic instead of none."""
    d = DD["adc_supply"]
    assert d["worst_held"] == pytest.approx(d["worst"] - 11.7 + 1.5, abs=0.01)
    assert d["corner"]["f_hz"] == pytest.approx(5 * 1.25e6)


# ------------------------------------------------------------------------------------------------ gain blocks
def test_gain_block_floor_sensitivity_by_hand():
    """AM moves dB for dB with the sensitivity: the level is on the floor at 0.56 x 10^((floor - worst) / 20) dB/V."""
    d = DD["gain_blocks"]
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
    assert c["trace_l_nh_per_mm"]["named_case"] == pytest.approx([0.5 * c["trace_l_nh_per_mm"]["typ"], 1.5 * c["trace_l_nh_per_mm"]["typ"]])
    assert c["pll_icp_ma"]["typ"] == pytest.approx(DD["tune"]["loop"]["icp_a"] * 1e3, abs=1e-3)
    assert c["pll_pfd_hz"]["typ"] == dd.F_PFD
    assert c["loop_model_unc_db"]["hi"] == dd.LOOP_UNC_DB
    for k in ("sky65404_db_per_v", "hmc431_am_db_per_v", "fpga_iload_ma", "tlv172_psrr_shift_db", "kv_mhz_per_v", "tqp5525_db_per_v",
              "leak_delay_ns", "tx_rx_isolation_db"):
        assert "assumed" in c[k], k                       # each assumption is named in the table with where it comes from
