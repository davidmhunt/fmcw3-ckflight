"""ana-03: the RF chain, 2-RX (analysis/33_rf_chain).

Step 1 (this file so far): the stage table `stages.csv` carries a minimum and a maximum beside the typical
value of every stage, the temperature range of the requirements, the rated range and local temperature of
each part, and the vendor S-parameter value where a file is on record. Each headline is checked against an
independent calculation (a hand calculation or a second method written here), not against the model's output:

  - the splitter bounds by nodal analysis (numpy) over the corners, the model uses a closed form;
  - the IF amplifier gain bounds by the tolerance corners of the netlist resistors;
  - the QPA9501 vendor gain from the S2P file read by a second parser, and from the datasheet's own typical;
  - the rated range of the PA from its datasheet text;
  - the netlist dependency: every refdes, value and MPN the table depends on is in the 2-RX netlist export and
    equals what the table says (a change in the schematic fails here, not silently).
Step 2 (the splitter and the unterminated ADF4158 input, finding R5): the solver of `splitter.py` against a modified
nodal circuit solve written here, the closed form of an ideal star (+3.52 / -6.02 dB), the bound of the stage table
against an independent scan, the shunt-termination divider, and the bound carried into the TX, LO and RFIN levels by hand.
Later steps of ana-03 add their tests below.
"""
import csv
import importlib.util
import itertools
import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "analysis" / "33_rf_chain"
STAGES = DIR / "stages.csv"

needs_kicad = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not on PATH")
needs_vendor = pytest.mark.skipif(
    not (ROOT / "datasheets" / "files" / "qorvo" / "qpa9501.s2p").exists(),
    reason="vendor files missing (datasheets/files is not committed)")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def bs():
    return _load("build_stages_rfchain", DIR / "build_stages.py")


@pytest.fixture(scope="module")
def rows():
    return [r for r in csv.DictReader(STAGES.open()) if "2rx" in r["boards"].split(",")]


@pytest.fixture(scope="module")
def by(rows):
    return {r["stage_id"]: r for r in rows}


def f(x):
    return None if x == "" else float(x)


# ---- minimum and maximum --------------------------------------------------------------------------------------
PAIRS = [("gain_db", "gain_min_db", "gain_max_db"), ("nf_db", "nf_min_db", "nf_max_db"),
         ("op1db_dbm", "op1db_min_dbm", "op1db_max_dbm"), ("out_level_dbm", "out_level_min_dbm", "out_level_max_dbm")]


def test_typical_lies_between_minimum_and_maximum(rows):
    for r in rows:
        for typ, lo, hi in PAIRS:
            t, a, b = f(r[typ]), f(r[lo]), f(r[hi])
            if t is None:
                assert a is None and b is None, f"{r['stage_id']}: {lo} or {hi} without {typ}"
                continue
            if a is not None:
                assert a <= t + 1e-9, f"{r['stage_id']}: {lo} {a} above typical {t}"
            if b is not None:
                assert t <= b + 1e-9, f"{r['stage_id']}: {hi} {b} below typical {t}"


def test_every_typical_value_has_its_bounds_or_the_reason_they_are_missing(rows):
    for r in rows:
        for typ, lo, hi in PAIRS:
            if f(r[typ]) is None:
                continue
            if f(r[lo]) is None or f(r[hi]) is None:
                src = r["minmax_src"]
                assert "unpublished" in src or "pending:" in src, f"{r['stage_id']}: blank {lo}/{hi} with no reason: {src!r}"
        if any(f(r[t]) is not None for t, _, _ in PAIRS):
            assert r["minmax_src"], r["stage_id"]


def test_bounds_name_a_datasheet_page_or_a_computation(rows):
    for r in rows:
        if any(f(r[c]) is not None for _, lo, hi in PAIRS for c in (lo, hi)):
            s = r["minmax_src"]
            assert s.startswith(("computed:", "passives.csv")) or "-datasheet p" in s, f"{r['stage_id']}: {s[:80]!r}"


def test_datasheet_bounds_of_the_active_stages(by):
    pa = by["pa"]       # qorvo-qpa9501-datasheet p2, 5800 MHz row: gain 29.5 / 32 / 36 dB, P1dB min +29.5 dBm
    assert (f(pa["gain_min_db"]), f(pa["gain_db"]), f(pa["gain_max_db"])) == (29.5, 32, 36)
    assert f(pa["op1db_min_dbm"]) == 29.5 and f(pa["op1db_max_dbm"]) is None
    lna = by["p1_lna"]  # skyworks-sky65404-datasheet p3 Table 4: gain 11 / 13 / 16 dB, NF 0.8 / 1.0 / 1.5 dB, IP1dB -5 / -4 / -2 dBm
    assert (f(lna["gain_min_db"]), f(lna["gain_max_db"]), f(lna["nf_min_db"]), f(lna["nf_max_db"])) == (11, 16, 0.8, 1.5)
    assert f(lna["op1db_min_dbm"]) == -5 + 11 - 1 and f(lna["op1db_max_dbm"]) == -2 + 16 - 1
    assert (f(by["pad_tx"]["gain_min_db"]), f(by["pad_tx"]["gain_max_db"])) == (-3.5, -2.5)    # yat-3a p2: 2.5 / 2.98 / 3.5 dB
    assert (f(by["pad_lo"]["gain_min_db"]), f(by["pad_lo"]["gain_max_db"])) == (-6.3, -5.7)    # pat1220 p1: +-0.3 dB
    assert f(by["vco"]["out_level_min_dbm"]) == -1 and f(by["vco"]["out_level_dbm"]) == 2      # hmc431lp4 p1
    # the TRF37A73 range is from the temperature curves (read from the graph): the table value at 5.8 GHz lies inside
    g = by["p1_gain"]
    assert f(g["gain_min_db"]) <= 10.5 <= f(g["gain_max_db"]) and f(g["gain_min_db"]) < f(g["gain_db"]) < f(g["gain_max_db"])
    # step 4: the sheet does publish the noise figure against temperature (p7 Fig. 8: 5.15 / 5.7 / 6.25 dB at 5.8 GHz), which step 1 had
    # called unpublished; the table now carries it, outward-rounded to 0.1 dB
    assert (f(g["nf_min_db"]), f(g["nf_db"]), f(g["nf_max_db"])) == (5.1, 5.7, 6.3) and "Fig. 8" in g["minmax_src"]


def _nodal_s(ra, rb, rc, z0=50.0):
    """S21 and S31 of the star by nodal analysis (numpy solve of the two-node network), a second method."""
    import numpy as np
    # nodes: 1 = input terminal (after the source's z0), 2 = star centre; source 1 V behind z0
    g = lambda r: 1.0 / r  # noqa: E731
    y = np.array([[g(z0) + g(ra), -g(ra)],
                  [-g(ra), g(ra) + g(rb + z0) + g(rc + z0)]])
    i = np.array([g(z0), 0.0])
    v = np.linalg.solve(y, i)
    vb = v[1] * z0 / (rb + z0)
    vc = v[1] * z0 / (rc + z0)
    return 20 * math.log10(2 * vb), 20 * math.log10(2 * vc)


def test_splitter_tolerance_corners_by_nodal_analysis(by, bs):
    """Matched ports: the resistor tolerance alone (the step-1 bound) against a numpy nodal solve; the table's bound
    (step 2) must contain it."""
    nl = bs.N.read()
    r = nl.r("R9")
    assert nl.r("R11") == nl.r("R12") == r
    tol = 0.01                                     # 0402WGF: F = 1 %
    s21, s31 = [], []
    for sa, sb, sc in itertools.product((1 - tol, 1 + tol), repeat=3):
        a, b = _nodal_s(r * sa, r * sb, r * sc)
        s21.append(a)
        s31.append(b)
    assert f(by["split_tx"]["gain_min_db"]) <= min(s21) and f(by["split_tx"]["gain_max_db"]) >= max(s21)
    assert f(by["split_pll"]["gain_min_db"]) <= min(s31) and f(by["split_pll"]["gain_max_db"]) >= max(s31)
    typ, _ = _nodal_s(r, r, r)
    assert f(by["split_tx"]["gain_db"]) == pytest.approx(typ, abs=0.006) and typ == pytest.approx(-6.051, abs=0.001)
    # with the reflections switched off the bound is that tolerance range (the model's own bound function, matched ports)
    sp = _splitter()
    b = sp.bounds(r, r, r, tol, 0.0, 0.0, 0.0)
    assert (b["tx_min_db"], b["tx_max_db"]) == (pytest.approx(min(s21), abs=0.006), pytest.approx(max(s21), abs=0.006))
    assert (b["pll_min_db"], b["pll_max_db"]) == (pytest.approx(min(s31), abs=0.006), pytest.approx(max(s31), abs=0.006))
    # a noise figure is never below 0 dB: the loss mirrors the gain bound, floored at zero
    assert f(by["split_tx"]["nf_min_db"]) == pytest.approx(max(0.0, -f(by["split_tx"]["gain_max_db"])), abs=0.006)
    assert f(by["split_tx"]["nf_max_db"]) == pytest.approx(-f(by["split_tx"]["gain_min_db"]), abs=0.006)


# ---- step 2: the splitter and the unterminated PLL input (R5) ----------------------------------------------------------
def _splitter():
    return _load("splitter_rfchain", DIR / "splitter.py")


def _mna(ra, rb, rc, zs, z2, z3, vs=1.0, inject3=0.0):
    """Node voltages (V1, V2, V3, Vc) of the star with the VCO as a source vs behind zs, the TX arm into z2 and the PLL arm
    into z3 (None = open circuit); `inject3` amps into node 3. Modified nodal analysis, no S-parameters: the second method."""
    import numpy as np
    y3 = 0.0 if z3 is None else 1 / z3
    a = np.array([[1 / ra + 1 / zs, 0, 0, -1 / ra],
                  [0, 1 / rb + 1 / z2, 0, -1 / rb],
                  [0, 0, 1 / rc + y3, -1 / rc],
                  [-1 / ra, -1 / rb, -1 / rc, 1 / ra + 1 / rb + 1 / rc]], dtype=complex)
    i = np.array([vs / zs, 0, inject3, 0], dtype=complex)
    return np.linalg.solve(a, i)


def _z_of(gamma):
    return None if abs(gamma - 1) < 1e-12 else 50 * (1 + gamma) / (1 - gamma)


def _mna_tx_and_pll_db(ra, rb, rc, g_s, g_tx, g_l):
    """TX-arm incident power (the wave toward the TX load, which the pad's and PA's 50 ohm S21 multiply) and the PLL arm's
    available power, both against the VCO's power into 50 ohm, by MNA."""
    zs, z2, z3 = _z_of(g_s), _z_of(g_tx), _z_of(g_l)
    p_ref = 0.5 * 50 / abs(zs + 50) ** 2                                  # |vs| = 1, peak
    v = _mna(ra, rb, rc, zs, z2, z3)
    i2 = v[1] / z2                                                         # current into the TX load
    p_tx = abs(v[1] + 50 * i2) ** 2 / (8 * 50)                             # incident wave toward the load, |a|^2 = |V + Z0 I|^2 / (4 Z0), peak / 2
    voc = _mna(ra, rb, rc, zs, z2, None)[2]                                # PLL arm open circuit
    zth = _mna(ra, rb, rc, zs, z2, None, vs=0.0, inject3=1.0)[2]           # looking into node 3 with the VCO's emf set to zero
    p_av = abs(voc) ** 2 / (8 * zth.real)
    return 10 * math.log10(p_tx / p_ref), 10 * math.log10(p_av / p_ref)


def test_splitter_solver_against_modified_nodal_analysis():
    """Single-state spot checks of the S-parameter solver against the independent nodal circuit solve."""
    import numpy as np
    sp = _splitter()
    s = sp.star_s(16.9, 16.9, 16.9)
    for g_s, g_tx, g_l in [(0j, 0j, 0j), (0.5j, 0.3, 0.9 * np.exp(1j * 2.0)), (0.5, 0.41 * np.exp(-1j * 1.0), -0.9999),
                           (0.5 * np.exp(1j * 4.0), 0.2, 0.7 * np.exp(1j * 0.5))]:
        tx, pll = sp.solve(s, g_s, g_tx, g_l)
        want_tx, want_pll = _mna_tx_and_pll_db(16.9, 16.9, 16.9, g_s, g_tx, g_l)
        assert 10 * math.log10(float(tx)) == pytest.approx(want_tx, abs=0.01)
        assert 10 * math.log10(float(pll)) == pytest.approx(want_pll, abs=0.01)


def test_the_pll_input_reflection_has_the_closed_form_limits_of_an_ideal_star():
    """Limiting case with a known answer: an ideal star (R = 50/3) is matched, S21 = S31 = S23 = 1/2, so a lossless load of
    reflection G on the PLL arm gives the TX arm b2 = 1/2 (1 + G/2): +3.52 dB in phase (an open), -6.02 dB in anti-phase (a
    short, against the matched case). The PLL level, a generator level, does not move."""
    sp = _splitter()
    r = 50 / 3
    b = sp.bounds(r, r, r, 0.0, 0.0, 0.0, 1.0)
    typ = sp.typical(r, r, r)
    assert typ["tx_db"] == pytest.approx(20 * math.log10(0.5), abs=1e-9) and typ["pll_db"] == pytest.approx(typ["tx_db"], abs=1e-9)
    assert b["tx_max_db"] == pytest.approx(20 * math.log10(0.5 * 1.5), abs=1e-6)
    assert b["tx_min_db"] == pytest.approx(20 * math.log10(0.5 * 0.5), abs=1e-6)
    assert b["tx_max_db"] - typ["tx_db"] == pytest.approx(3.52, abs=0.01)           # "up to 3.5 dB" of finding R5
    assert b["pll_min_db"] == pytest.approx(typ["pll_db"], abs=1e-9) and b["pll_max_db"] == pytest.approx(typ["pll_db"], abs=1e-9)


def test_a_tx_arm_reflection_alone_leaves_the_wave_toward_the_tx_arm_at_the_matched_split():
    """The TX arm is carried as the incident wave, because the pad's and the PA's 50 ohm S21 already include their own
    input mismatch. With the VCO and the PLL arm matched, the TX arm's reflection goes back into the star and leaves through
    the matched ports; nothing returns, so the wave toward the TX arm stays the matched split (to the star's own S22,
    second order). Counting the delivered power instead would drop the arm by 10 log10(1 - |G|^2) (0.8 dB at G = 0.414)."""
    import numpy as np
    sp = _splitter()
    r = 16.9
    s = sp.star_s(r, r, r)
    matched = sp.typical(r, r, r)["tx_db"]
    # b2 = S21 / (1 - S22 G): the only change is the star's own port reflection S22 (16.9 ohm arms, not the ideal 16.67)
    s22 = abs(s[1, 1])
    tol = -20 * math.log10(1 - s22 * 0.414) + 1e-6          # the largest |1 / (1 - S22 G)| in dB
    assert s22 < 0.01 and tol < 0.04
    for gt in (0.414, 0.414j, -0.414, 0.414 * np.exp(1j * 2.5)):
        tx, _ = sp.solve(s, 0j, gt, 0j)
        assert 10 * math.log10(float(tx)) == pytest.approx(matched, abs=tol)
        want_tx, _ = _mna_tx_and_pll_db(r, r, r, 0j, gt, 0j)                  # the same by nodal analysis
        assert want_tx == pytest.approx(matched, abs=tol)
        # the absorbed power would have been lower by 10 log10(1 - |G|^2), 0.8 dB here: the double count the fix removes
        assert 10 * math.log10(float(tx) * (1 - abs(gt) ** 2)) < matched - 0.7
    row = next(c for c in sp.contributions(r, r, r, 0.0, sp.vco_gamma(), 0.414, 1.0) if c["case"].startswith("TX arm reflection only"))
    assert row["tx_min_db"] == pytest.approx(matched, abs=tol) and row["tx_max_db"] == pytest.approx(matched, abs=tol)


def test_the_splitter_bound_against_a_scan_by_modified_nodal_analysis(by, bs):
    """The bound of the stage table against the envelope of an independent circuit scan (nominal resistors, 30 degree
    phase grid, the reflections at their stated magnitudes)."""
    import numpy as np
    sp = _splitter()
    nl = bs.N.read()
    r = nl.r("R9")
    _, tol, pa_s11 = sp.read_board()
    g_v, g_t = sp.vco_gamma(), sp.gamma_tx_max(pa_s11)
    assert g_v == pytest.approx(0.5012, abs=1e-3)                                    # 6 dB return loss, HMC431LP4 p1
    assert g_t == pytest.approx(0.2593 + 10 ** -0.25 * 10 ** (pa_s11 / 20), abs=2e-3)  # VSWR 1.7 -> 0.2593; two passes of 2.5 dB
    ph = np.deg2rad(np.arange(0, 360, 30))
    states = lambda m: [0j] + [m * np.exp(1j * p) for p in ph]   # noqa: E731
    tx_db, pll_db = [], []
    for gs in states(g_v):
        for gt in states(g_t):
            for gl in [0j] + [m * np.exp(1j * p) for m in (0.5, 0.9999) for p in ph]:
                a, b = _mna_tx_and_pll_db(r, r, r, gs, gt, gl)
                tx_db.append(a)
                pll_db.append(b)
    assert min(tx_db) >= f(by["split_tx"]["gain_min_db"]) - 0.02        # the table's bound (15 degrees, tolerance) contains the scan
    assert max(tx_db) <= f(by["split_tx"]["gain_max_db"]) + 0.02
    assert min(pll_db) >= f(by["split_pll"]["gain_min_db"]) - 0.02 and max(pll_db) <= f(by["split_pll"]["gain_max_db"]) + 0.02
    # and is not wider than the scan plus the tolerance (0.09 dB for 3 resistors at 1 %) and the finer phase grid (0.3 dB)
    assert min(tx_db) - f(by["split_tx"]["gain_min_db"]) < 0.4 and f(by["split_tx"]["gain_max_db"]) - max(tx_db) < 0.4
    # the PLL level moves only with the TX arm and the VCO, not with the PLL pin's own impedance
    only_pin = sp.bounds(r, r, r, 0.0, 0.0, 0.0, 1.0)
    assert only_pin["pll_min_db"] == pytest.approx(only_pin["pll_max_db"], abs=1e-9)
    assert f(by["split_tx"]["gain_min_db"]) < -12 and f(by["split_tx"]["gain_max_db"]) > -2.5   # more than the PLL load alone


def test_the_termination_option_against_the_pin_voltage_and_its_bound():
    """The shunt termination: the voltage at a high-impedance pin falls to Rt / (Rt + 50) of the open-pin voltage (a divider,
    by hand), and a terminated pin of |Z| >= 100 ohm keeps the TX arm within a narrower range than the bare pin."""
    sp = _splitter()
    rt = sp.TERM_OHM
    assert sp.termination_penalty_db(rt, None) == pytest.approx(-20 * math.log10(rt / (rt + 50)), abs=1e-9)
    assert sp.termination_penalty_db(rt, None) == pytest.approx(5.9, abs=0.05)
    zl = rt * 1000 / (rt + 1000)                             # 51 ohm in parallel with the 1 kohm bias network
    assert sp.termination_penalty_db(rt, 1000.0) == pytest.approx(-20 * math.log10((zl / (zl + 50)) / (1000 / 1050)), abs=1e-9)
    r = 16.9
    g_v, g_t = sp.vco_gamma(), 0.3
    bare = sp.bounds(r, r, r, 0.0, g_v, g_t, 0.0, gamma_load_set=sp.pin_gammas(100.0, None), step=30)
    term = sp.bounds(r, r, r, 0.0, g_v, g_t, 0.0, gamma_load_set=sp.pin_gammas(100.0, rt), step=30)
    assert term["tx_max_db"] - term["tx_min_db"] < bare["tx_max_db"] - bare["tx_min_db"]
    # a terminated pin cannot reflect in phase with an open: its reflection is at most (1 - 50/51)/(1 + 50/51) ~ 0.01
    g = sp.pin_gammas(1e6, rt)
    assert max(abs(g)) < 0.5                                  # the 51 ohm in parallel with the pin: the real part stays near 0
    assert abs(sp.pin_gammas(1e6, rt)[-1] - (rt - 50) / (rt + 50)) < 1e-9     # the open pin: Gamma of 51 ohm alone, 0.0099


def test_the_levels_carry_the_bound_into_tx_lo_and_rfin():
    lp = _load("level_plan_rfchain2", DIR / "level_plan.py")
    rows = lp.load_rows("2rx")
    c = lp.bound_corners(rows)
    tx_lo, tx_hi = f(rows["split_tx"]["gain_min_db"]), f(rows["split_tx"]["gain_max_db"])
    # Z1's coupling from the openEMS result (coupler.json), read here, not from the stage table: the lowest and highest coupled-port
    # gain over the cases and 5.6 to 5.9 GHz, the line loss on top
    cj = json.loads((DIR / "coupler.json").read_text())
    bands = [v["coupling_band_5p6_5p9_db"] for v in cj["cases"].values()]
    line = cj["line_loss"]["db"]
    cpl_lo, cpl_hi = -(max(b[1] for b in bands) + line), -(min(b[0] for b in bands) + line)
    cpl_typ = -(cj["cases"]["bare"]["spots"]["5.80"]["coupling_db"] + line)       # the bare case, 5.8 GHz, plus the line loss
    route = -cj["lo_path"]["total_db"]
    # the bound sits on the minimum corner of the stage table: VCO -1 dBm, PA 29.5 dB and P1dB 29.5 dBm, the splitter arms at the reflection bound
    assert (c["bound_low"]["vco"], c["bound_low"]["pa_gain"], c["bound_low"]["pa_p1db"], c["bound_low"]["k"]) == (-1.0, 29.5, 29.5, 1)
    assert (c["bound_low"]["split_tx"], c["bound_low"]["split_pll"]) == (tx_lo, f(rows["split_pll"]["gain_min_db"]))
    assert c["bound_high"]["split_tx"] == tx_hi
    ts = lp.tgt.load("default")
    res = lp.analyse_board("2rx", ts)
    # hand sums (dBm) on the datasheet minima and maxima: VCO + splitter + pad (3.5 / 2.5) + C300 (0.16 / 0) + PA gain + coupler (0.5 / 0.14) to the SMA
    assert res["tx"]["bound_low_sma_dbm"] == pytest.approx(-1 + tx_lo - 3.5 - 0.16 + 29.5 - 0.5, abs=0.01)
    assert res["tx"]["bound_high_sma_dbm"] == pytest.approx(2 + tx_hi - 2.5 - 0.0 + 36 - 0.14, abs=0.01)
    # LO: the same sums to the PA output, - Z1's coupling with its line loss - the route and vias - the pad (6.3 / 5.7) - the balun (1.0 / 0) - the DC block (0.16 / 0)
    lo = res["lo"]["on"]
    assert lo["bound_low"]["p_mixer_pins_dbm"] == pytest.approx(-1 + tx_lo - 3.5 - 0.16 + 29.5 + cpl_lo + route - 6.3 - 1.0 - 0.16, abs=0.02)
    assert lo["bound_high"]["p_mixer_pins_dbm"] == pytest.approx(2 + tx_hi - 2.5 + 36 + cpl_hi + route - 5.7, abs=0.02)
    # the typical column does not move: matched ports
    assert lo["typ"]["p_mixer_pins_dbm"] == pytest.approx(24.929 + cpl_typ + route - 6 - 0.73 - 0.1, abs=0.01)
    # RFIN: VCO + the PLL arm's level bound - the DC block (0.16 dB at its minimum, none at its maximum)
    pll = res["pll"]["corners"]
    assert pll["bound_low"]["rfin_dbm"] == pytest.approx(-1 + f(rows["split_pll"]["gain_min_db"]) - 0.16, abs=0.01)
    assert pll["bound_high"]["rfin_dbm"] == pytest.approx(2 + f(rows["split_pll"]["gain_max_db"]) - 0.0, abs=0.01)
    # the termination option lowers the RFIN drive by the divider and leaves the bound corners at or below -10 dBm
    opt = res["pll"]["termination_option"]
    assert opt["drive_penalty_db"] == pytest.approx(-20 * math.log10(51 / 101), abs=1e-6)
    assert opt["corners"]["typ"]["rfin_dbm"] == pytest.approx(pll["typ"]["rfin_dbm"] - opt["drive_penalty_db"], abs=1e-9)
    assert opt["corners"]["low"]["status"] == "fail" and opt["status"] == "fail"


def test_splitter_files_are_current_and_the_command_line_works():
    sp = _splitter()
    out = subprocess.run(["python3", str(DIR / "splitter.py"), "--help"], capture_output=True, text=True)
    assert out.returncode == 0 and "--set" in out.stdout and "--check" in out.stdout
    import json
    saved = json.loads((DIR / "splitter.json").read_text())
    val, tol, pa_s11 = sp.read_board()
    head = sp.headline(val["R9"], val["R11"], val["R12"], tol, pa_s11)
    assert saved["tx"]["min_db"] == pytest.approx(head["tx_min_db"], abs=1e-3) and saved["tx"]["max_db"] == pytest.approx(head["tx_max_db"], abs=1e-3)
    assert saved["pll"]["min_db"] == pytest.approx(head["pll_min_db"], abs=1e-3)
    assert saved["inputs"]["term_ohm"] == sp.TERM_OHM


def test_unequal_arms_of_the_star_against_nodal_analysis(bs):
    for ra, rb, rc in [(16.9, 16.9, 16.9), (16.9, 17.1, 16.7), (10.0, 25.0, 40.0), (0.01, 16.9, 100.0)]:
        got = bs.star_arms(ra, rb, rc)
        want = _nodal_s(ra, rb, rc)
        assert got == pytest.approx(want, abs=1e-9)


def test_if_amplifier_gain_bounds_from_the_netlist_resistors(bs, by):
    nl = bs.N.read()
    for sid, rin, rfb in (("if2_amp", ("R26", "R28"), ("R29", "R30")), ("if1_amp", ("R31", "R38"), ("R39", "R40"))):
        ri = sum(nl.r(x) for x in rin)
        rf = sum(nl.r(x) for x in rfb)
        assert (ri, rf) == (2000.0, 20000.0)            # 1 k and 10 k per leg, read from the schematic
        assert f(by[sid]["gain_db"]) == pytest.approx(20.0, abs=1e-9)
        assert f(by[sid]["gain_min_db"]) == pytest.approx(20 * math.log10(0.99 * 20000 / (1.01 * 2000)), abs=0.006)
        assert f(by[sid]["gain_max_db"]) == pytest.approx(20 * math.log10(1.01 * 20000 / (0.99 * 2000)), abs=0.006)


def test_dc_block_bounds_use_the_passive_model_and_the_lossless_limit(by):
    pas = {r["id"]: r for r in csv.DictReader((DIR / "passives.csv").open())}
    assert f(by["dcblock_pa"]["gain_min_db"]) == pytest.approx(float(pas["dc10"]["s21_db"]), abs=0.006)
    assert f(by["p1_dc1"]["gain_min_db"]) == pytest.approx(float(pas["dc18"]["s21_db"]), abs=0.006)
    assert f(by["dcblock_pa"]["gain_max_db"]) == 0.0
    # the conservative loss is a real loss of a 10 pF part with 0.42 nH and 1.1 ohm: 0.16 dB, above the 0.1 assumed
    assert 0.1 < -f(by["dcblock_pa"]["gain_min_db"]) < 0.2


# ---- the vendor S-parameter value -----------------------------------------------------------------------------
def _qpa_s21_at_5p8():
    """|S21| in dB at 5.8 GHz of qpa9501.s2p, read by a second parser (the file is 'f S11 S21 S12 S22', dB / degree)."""
    lines = (ROOT / "datasheets" / "files" / "qorvo" / "qpa9501.s2p").read_text(errors="ignore").splitlines()
    pts = []
    for ln in lines:
        tok = ln.split()
        if not tok or ln.startswith(("!", "#")):
            continue
        pts.append((float(tok[0]), float(tok[3])))     # frequency, S21 magnitude in dB (third pair)
    for (f0, a), (f1, b) in zip(pts, pts[1:]):
        if f0 <= 5.8e9 <= f1:
            return a + (b - a) * (5.8e9 - f0) / (f1 - f0)
    raise AssertionError("5.8 GHz is outside the file")


@needs_vendor
def test_the_qpa9501_file_gives_a_lower_gain_than_the_datasheet_typical(by):
    pa = by["pa"]
    want = _qpa_s21_at_5p8()
    assert f(pa["vendor_gain_db"]) == pytest.approx(want, abs=0.006)
    assert want < 32                                   # datasheet typical, qorvo-qpa9501-datasheet p2
    assert f(pa["vendor_minus_typ_db"]) == pytest.approx(want - 32, abs=0.006)
    assert f(pa["vendor_minus_typ_db"]) < -1.0
    assert f(pa["gain_min_db"]) <= want <= f(pa["gain_max_db"])    # the file lies inside the datasheet's min and max


def test_vendor_value_only_where_a_file_is_on_record(rows):
    for r in rows:
        assert (r["vendor_gain_db"] != "") == (r["sparam_file"] != ""), r["stage_id"]
        if r["vendor_gain_db"] != "":
            assert f(r["vendor_minus_typ_db"]) == pytest.approx(f(r["vendor_gain_db"]) - f(r["gain_db"]), abs=0.006)


# ---- temperature ----------------------------------------------------------------------------------------------
def test_the_ambient_columns_are_the_requirements_ambient(rows):
    d = yaml.safe_load((ROOT / "analysis" / "targets" / "default.yaml").read_text())   # read by hand, not through tools/targets.py
    p = {**d["design"], **d["performance"]}
    assert (p["ambient_min_c"]["value"], p["ambient_max_c"]["value"]) == (0, 70)        # REQ-05
    for r in rows:
        assert f(r["t_amb_min_c"]) == p["ambient_min_c"]["value"] and f(r["t_amb_max_c"]) == p["ambient_max_c"]["value"]


def test_corner_temperature_is_clamped_at_the_rated_maximum(rows):
    for r in rows:
        hi, rated = f(r["t_local_max_c"]), f(r["t_rated_max_c"])
        if rated is None:
            assert r["t_corner_max_c"] == "" and r["t_status"] in {"unrated", "no local temperature"}
            assert "no rating read" in r["t_rated_src"]
            continue
        if hi is None:
            continue
        assert f(r["t_corner_max_c"]) == min(hi, rated), r["stage_id"]
        assert r["t_status"] == ("above rating" if hi > rated else "within rating"), r["stage_id"]


def test_local_temperature_is_the_ana01_value():
    local = {r["refdes"]: r for r in csv.DictReader((ROOT / "analysis" / "31_power" / "local_temperature.csv").open())}
    row = next(r for r in csv.DictReader(STAGES.open()) if r["stage_id"] == "pa" and "2rx" in r["boards"])
    assert f(row["t_local_max_c"]) == float(local["U14"]["t_local_max_c"])
    assert f(row["t_local_min_c"]) == float(local["U14"]["t_local_min_c"])


def _pdf_text(path, page):
    if shutil.which("pdftotext") is None or not path.exists():
        pytest.skip("pdftotext or the datasheet is missing")
    return subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(path), "-"],
                          capture_output=True, text=True).stdout


def test_the_rated_ranges_are_the_datasheets(by):
    ds = ROOT / "datasheets" / "files"
    t = _pdf_text(ds / "qorvo" / "qpa9501.pdf", 2)
    assert "TAMB" in t and "+105" in t                       # recommended operating conditions: -40 to +105 C
    assert (f(by["pa"]["t_rated_min_c"]), f(by["pa"]["t_rated_max_c"])) == (-40, 105)
    t = _pdf_text(ds / "adi" / "adl5802.pdf", 5)
    assert "Operating Temperature Range" in t and "+85" in t
    assert (f(by["mixer"]["t_rated_min_c"]), f(by["mixer"]["t_rated_max_c"])) == (-40, 85)
    t = _pdf_text(ds / "skyworks" / "sky65404-31.pdf", 2)
    assert "Operating temperature" in t and "+85" in t
    assert (f(by["p1_lna"]["t_rated_min_c"]), f(by["p1_lna"]["t_rated_max_c"])) == (-40, 85)


def test_parts_with_no_rating_are_marked_for_a_finding(by):
    for sid in ("dcblock_pa", "coupler", "split_tx", "p1_dc1", "tx_out"):
        assert by[sid]["t_rated_max_c"] == "" and "no rating read" in by[sid]["t_rated_src"]


def test_active_parts_say_what_temperature_their_figures_hold_at(by):
    assert "25 C only" in by["pa"]["values_at"] and "not guaranteed" in by["pa"]["values_at"]
    assert "typical at 25 C" in by["mixer"]["values_at"] and "VSET 2 to 5 V" in by["mixer"]["values_at"] and "25 C" in by["vco"]["values_at"]
    assert "-40 to 85" in by["p1_gain"]["values_at"] and "operating temperature range" in by["balun_lo"]["values_at"]


# ---- netlist dependency ---------------------------------------------------------------------------------------
@needs_kicad
def test_table_depends_on_the_netlist_and_fails_when_it_differs(bs, by):
    nl = bs.N.read()
    # the parts the stage table names are in the export, with the MPN the row carries
    assert nl.comps["U14"]["mpn"] == by["pa"]["part"] == "QPA9501TR13"
    assert nl.comps["U8"]["mpn"] == "LTC2292IUP#PBF"
    # the ADC figures are still the fallback AD9238's (ana-04's to replace) and the row says so, so nobody reads them as the LTC2292's
    for k in ("adc_a", "adc_b"):
        assert by[k]["part"].startswith("LTC2292IUP#PBF") and "AD9238" in by[k]["part"] and "NOT the board's ADC" in by[k]["adc_src"]
    assert nl.comps["U45"]["mpn"] == by["if2_amp"]["part"] == by["if1_amp"]["part"]
    for ref in ("R9", "R11", "R12"):
        assert nl.comps[ref]["value"] == "16.9" and nl.comps[ref]["mpn"].startswith("0402WGF")
    assert by["split_tx"]["part"].startswith(nl.comps["R9"]["mpn"])
    for ref, val in (("R26", 1e3), ("R28", 1e3), ("R31", 1e3), ("R38", 1e3), ("R29", 10e3), ("R30", 10e3), ("R39", 10e3), ("R40", 10e3)):
        assert nl.r(ref) == val and nl.comps[ref]["mpn"].startswith("0402WGF")
    # each refdes of every 2-RX row exists in the netlist (a deleted or renumbered part fails here)
    missing = {x for r in by.values() for x in r["refdes"].split(",") if x not in nl.comps}
    assert not missing, f"refdes of the stage table not in the netlist: {sorted(missing)}"


def test_the_model_refuses_unequal_splitter_arms(bs, monkeypatch):
    nl = bs.N.read()
    real = nl.comps["R12"]["value"]
    monkeypatch.setitem(nl.comps["R12"], "value", "20")
    try:
        with pytest.raises(ValueError, match="differ"):
            bs.build()
    finally:
        nl.comps["R12"]["value"] = real


def test_the_model_refuses_a_resistor_with_an_unknown_tolerance(bs):
    with pytest.raises(ValueError, match="tolerance"):
        bs.resistor_tol("RC0402FR-0716R9L")


@needs_vendor
def test_stage_table_is_what_build_stages_writes(bs, rows):
    want = [r for r in bs.build() if "2rx" in r["boards"].split(",")]
    assert len(want) == len(rows)
    for w, got in zip(want, rows):
        for col in bs.COLUMNS:
            assert str(w[col]) == got[col], f"{w['stage_id']}: column {col}"


# ---- corners come from the table ------------------------------------------------------------------------------
def test_tx_and_lo_corners_are_read_from_the_minimum_and_maximum_columns(by):
    lp = _load("level_plan_rfchain", DIR / "level_plan.py")
    c = lp.corners(lp.load_rows("2rx"))
    # the datasheet's minimum and maximum (QPA9501 p2, HMC431LP4E p1) and the coupled-port gain bounds of the openEMS cases (coupler.json)
    cj = json.loads((DIR / "coupler.json").read_text())
    bands = [v["coupling_band_5p6_5p9_db"] for v in cj["cases"].values()]
    line = cj["line_loss"]["db"]
    assert (c["low"]["vco"], c["low"]["pa_gain"], c["low"]["pa_p1db"], c["low"]["k"]) == (-1.0, 29.5, 29.5, 1)
    assert (c["high"]["vco"], c["high"]["pa_gain"], c["high"]["pa_p1db"], c["high"]["k"]) == (2.0, 36.0, 29.5, 2)
    # the coupled port of Z1 is read from the table's minimum and maximum columns (k = 1 and 2): the openEMS cases' bounds
    assert f(by["coupler_cpl"]["gain_min_db"]) == pytest.approx(-(max(b[1] for b in bands) + line), abs=0.006)
    assert f(by["coupler_cpl"]["gain_max_db"]) == pytest.approx(-(min(b[0] for b in bands) + line), abs=0.006)
    assert c["low"]["pa_gain"] == f(by["pa"]["gain_min_db"]) and c["high"]["pa_gain"] == f(by["pa"]["gain_max_db"])
    assert f(by["coupler_cpl"]["gain_db"]) == pytest.approx(-(cj["cases"]["bare"]["spots"]["5.80"]["coupling_db"] + line), abs=0.006)


# ---- the coupler Z1 and the /LO route (step 3, finding R6) ----------------------------------------------------
import json  # noqa: E402


@pytest.fixture(scope="module")
def cp():
    return _load("coupler_rfchain", DIR / "coupler.py")


@pytest.fixture(scope="module")
def cres():
    return json.loads((DIR / "coupler.json").read_text())


@pytest.fixture(scope="module")
def csim():
    return json.loads((DIR / "data" / "coupler_sim.json").read_text())


def test_the_coupler_footprint_is_the_one_the_netlist_names(bs):
    geo = json.loads((DIR / "data" / "coupler_geometry.json").read_text())
    assert geo["footprint"] == "Footprints:Directional_Coupler_15dB_0.169mm_v2" and geo["ref"] == "Z1"
    nets = {p["num"]: p["net"] for p in geo["pads"]}
    assert nets == {"1": "Net-(U14-RFOUT)", "2": "Net-(U15-Pad1)", "3": "Net-(U3-Pad2)", "4": "Net-(R17-Pad2)"}
    chain = yaml.safe_load((DIR / "chain.yaml").read_text())["stages"]["coupler"]["ports"]
    assert chain["in"] == {"Z1.1": nets["1"]} and chain["out_coupled"] == {"Z1.3": nets["3"]}
    assert chain["out_through"] == {"Z1.2": nets["2"]} and chain["isolated"] == {"Z1.4": nets["4"]}
    assert geo["l2_covered_share_under_copper"] == 1.0          # the model's solid ground plane is the board's


def test_coupler_run_conserves_power(csim):
    import numpy as np
    for name, r in csim["cases"].items():
        p = sum(10 ** (np.array(r["db"][k]) / 10) for k in ("s11", "s21", "s31", "s41"))
        assert p.max() <= 1.02, name                  # nothing is created (2 % for the finite run time)
        f = np.array(r["f_hz"])
        band = (f >= 5.5e9) & (f <= 6.0e9)
        assert p[band].min() >= 0.93, name            # lossless model: little leaves by radiation


def test_the_coupled_wave_follows_the_quarter_wave_law_with_the_electrical_length_of_the_line(csim):
    """Independent of the field solve's own numbers: a weakly coupled backward coupler has |S31| = k sin(theta), theta the
    electrical length (90 degrees at the quarter-wave frequency f_q). The frequency dependence of the run fixes f_q
    (from |S31| at 7.0 against 5.0 GHz); that f_q must equal the quarter-wave frequency of the 8.17 mm coupled strip
    from Hammerstad's closed form for eps_eff of a 0.17 mm strip on 0.0994 mm of Er 4.1, to within the 10 % that the
    even and odd modes and the open ends move it. The k that results must also reproduce the run's S31 at 5.8 GHz."""
    import numpy as np
    geo = json.loads((DIR / "data" / "coupler_geometry.json").read_text())
    top = [p for p in geo["polys_fcu"][1] if p[1] <= 0.0]
    length_mm = max(p[0] for p in top) - min(p[0] for p in top)
    h, er, w = 0.0994, 4.1, 0.17
    eps_eff = (er + 1) / 2 + (er - 1) / 2 / math.sqrt(1 + 12 * h / w)          # Hammerstad
    f_q_closed = 299792458.0 / (4 * length_mm * 1e-3 * math.sqrt(eps_eff)) / 1e9
    r = csim["cases"]["bare_fine"]
    f = np.array(r["f_hz"]) / 1e9
    a = 10 ** (np.array(r["db"]["s31"]) / 20)
    ratio = np.interp(7.0, f, a) / np.interp(5.0, f, a)
    grid = np.arange(3.5, 7.0, 0.005)
    f_q = grid[int(np.argmin([abs(math.sin(math.pi / 2 * 7.0 / g) / math.sin(math.pi / 2 * 5.0 / g) - ratio) for g in grid]))]
    assert abs(f_q - f_q_closed) < 0.1 * f_q_closed, (f_q, f_q_closed)
    k = np.interp(5.8, f, a) / math.sin(math.pi / 2 * 5.8 / f_q)
    for fx in (5.2, 6.4):                                                         # the law with k from 5.8 GHz predicts the run
        assert 20 * math.log10(k * math.sin(math.pi / 2 * fx / f_q)) == pytest.approx(
            20 * math.log10(np.interp(fx, f, a)), abs=0.3)


def test_through_loss_is_at_least_the_ideal_coupler_loss(cres):
    """A lossless matched coupler with coupling C passes 1 - 10^(-C/10) of the power: the field solve cannot beat it."""
    for name in ("bare", "mask_thin", "mask_thick"):
        for f, r in cres["cases"][name]["spots"].items():
            ideal = -10 * math.log10(1 - 10 ** (-r["coupling_db"] / 10))
            assert r["through_loss_lossless_db"] >= ideal - 0.02, (name, f)
            assert r["through_loss_lossless_db"] < ideal + 0.35, (name, f)


def test_directivity_is_isolation_minus_coupling(cres):
    for name, c in cres["cases"].items():
        for f, r in c["spots"].items():
            assert r["directivity_db"] == pytest.approx(r["isolation_db"] - r["coupling_db"], abs=0.011)


def test_line_loss_per_mm_against_the_closed_form_of_a_microstrip(cp):
    """Dielectric loss (Pozar 3.30 form with the filling factor) plus conductor loss (skin effect, Rs/(Z0 w) with a 1.3
    factor for the crowding at a narrow strip), on analysis 18's own eps_eff, Z0, width and loss tangent."""
    st = yaml.safe_load((ROOT / "analysis/18_impedance/stackups.yaml").read_text())
    jl = next(v for k, v in st["stackups"].items() if "jlc" in k) if "stackups" in st else None
    tand = (jl or {}).get("tand", 0.02)
    er = 4.1
    rows = [r for r in csv.DictReader((ROOT / "analysis/18_impedance/data/impedance_2rx.csv").open())
            if r["board"] == "2rx" and r["layer"] == "F.Cu" and r["width_mm"] == "0.17" and r["er_eff"]]
    eeff, z0 = float(rows[0]["er_eff"]), float(rows[0]["z_jlc_ohm"])
    f, c = 5.8e9, 299792458.0
    lam0 = c / f
    a_d = 8.686 * math.pi * f * math.sqrt(eeff) / c * (er / eeff) * (eeff - 1) / (er - 1) * tand      # dB/m
    rs = math.sqrt(math.pi * f * 4e-7 * math.pi / 5.8e7)
    a_c = 8.686 * 1.3 * rs / (z0 * 0.17e-3)                                                          # dB/m
    expect = (a_d + a_c) / 1000
    got, n = cp.loss_per_mm()
    assert n >= 3
    assert got == pytest.approx(expect, rel=0.4), (got, expect)


def test_lo_route_loss_is_its_length_at_the_line_loss_plus_the_via_runs(cp):
    """A second route to the same number: the track lengths of analysis 18's segment file (a different file) at the
    median dB/mm, plus the two via runs."""
    lo = cp.lo_path()
    per_mm, _ = cp.loss_per_mm()
    segs = [r for r in csv.DictReader((ROOT / "analysis/18_impedance/data/segments_2rx.csv").open()) if r["net"] in cp.LO_NETS]
    imp = [r for r in csv.DictReader((ROOT / "analysis/18_impedance/data/impedance_2rx.csv").open())
           if r["board"] == "2rx" and r["net"] in cp.LO_NETS and r["kind"] == "track"]
    length = sum(float(r["length_mm"]) for r in imp)
    assert length <= sum(float(r["length_mm"]) for r in segs) + 1e-6
    assert lo["track_loss_db"] == pytest.approx(length * per_mm, rel=0.2)
    assert 0 < lo["via_total_db"] < 0.2 and lo["total_db"] == pytest.approx(lo["track_loss_db"] + lo["via_total_db"], abs=0.006)


def test_coupler_files_are_current_and_the_command_line_works(cp, cres):
    out = subprocess.run(["python3", str(DIR / "coupler.py"), "--help"], capture_output=True, text=True)
    assert out.returncode == 0 and "--set" in out.stdout and "--check" in out.stdout
    assert json.loads(json.dumps(cp.compute({}))) == cres
    # what-if: a different headline case changes the printed drop and nothing is written
    alt = cp.compute({"case": "mask_thick"})
    assert alt["lo_drop_from_pa_output_db"] != cres["lo_drop_from_pa_output_db"]


def test_the_as_built_case_is_the_bare_one_because_the_board_opens_the_mask(cres):
    geo = json.loads((DIR / "data" / "coupler_geometry.json").read_text())
    assert geo["mask_openings_over_coupler"]["share_of_copper_under_an_opening"] > 0.95
    assert cres["as_built_case"] == "bare"


# ---- the receive path to the mixer output (step 4, finding R8) -------------------------------------------------
@pytest.fixture(scope="module")
def rxp():
    return _load("rx_path_rfchain", DIR / "rx_path.py")


@pytest.fixture(scope="module")
def rxr():
    return json.loads((DIR / "rx_path.json").read_text())


def test_rx_path_files_are_current(rxp, rxr):
    assert json.loads(json.dumps(rxp._round(rxp.build()))) == rxr


def test_both_sidebands_noise_against_a_direct_noise_count():
    """Independent count: front end F_fe, G_fe; mixer core with F_ssb. Noise power at the output per Hz in units of kT0 G_m:
    both sidebands carry the front end's output noise F_fe G_fe, plus the mixer's own noise (F_ssb - 2); the signal is one
    sideband: G_fe. F = (2 F_fe G_fe + F_ssb - 2) / G_fe (equal to the closed form)."""
    rxp = _load("rx_path_rfchain2", DIR / "rx_path.py")
    for f_fe, g_fe, f_ssb in ((1.4, 190.0, 21.0), (2.0, 90.0, 70.0), (1.0, 1.0, 2.0)):
        direct = (2 * f_fe * g_fe + (f_ssb - 2)) / g_fe
        assert rxp.nf_both_sidebands(f_fe, g_fe, f_ssb) == pytest.approx(direct, rel=1e-12)
    # a noiseless mixer (F_ssb = 2 is the ideal real-IF mixer) keeps twice the front end's noise factor: 3 dB worse
    assert rxp.nf_both_sidebands(1.4, 190.0, 2.0) == pytest.approx(2.8, rel=1e-12)


def test_rx_typical_noise_figure_rise_over_the_single_count(rxr):
    p = rxr["paths"]["rx_p1"]
    assert 2.0 < p["typ"]["both_minus_single_db"] < 3.5            # about 2.8 dB at the typical figures
    for c, r in p.items():
        assert r["nf_both_sidebands_db"] > r["nf_single_count_db"]
    assert p["tol_low"]["nf_both_sidebands_db"] > p["typ"]["nf_both_sidebands_db"] > p["tol_high"]["nf_both_sidebands_db"]
    assert p["temp_low"]["nf_both_sidebands_db"] >= p["tol_low"]["nf_both_sidebands_db"]
    q = rxr["paths"]["rx_p2"]                                      # the two chains have the same figures (same parts and rails)
    for c in p:
        assert {k: v for k, v in p[c].items() if k != "stages"} == {k: v for k, v in q[c].items() if k != "stages"}


def test_gain_blocks_on_the_3v0_rail_use_the_sheets_curves(rxr):
    for ref in ("U9", "U13"):
        g = rxr["gain_blocks"][ref]
        assert g["below_sheet_range"] is True and g["pin_v"]["min"] == pytest.approx(2.928, abs=0.002)
        # 3.0 V curves of the sheet: gain -0.13 dB, NF -0.07 dB at 5.8 GHz; the pin is a little lower: still under 0.3 dB
        assert -0.3 < g["delta_at_min_pin"]["gain_db"] < -0.1 and -0.2 < g["delta_at_min_pin"]["nf_db"] <= 0.0
        assert -0.5 < g["delta_at_min_pin"]["op1db_db"] < 0.0


def test_mixer_output_dc_point_is_ohms_law(rxr):
    d = rxr["dc"]
    assert d["r_pull_ohm"] == 49.9 and d["leg_current_ma"] == 45.0
    alone = d["cases"]["typ_alone"]
    assert alone["v_out"] == pytest.approx(d["pin_5vf_v"]["typ"] - 0.045 * 49.9, abs=1e-3)
    sh = d["cases"]["typ_shared"]
    assert sh["r_dc_ohm"] == pytest.approx(49.9 * 100 / 149.9, abs=1e-3)
    assert sh["i_pullup_a"] == pytest.approx(0.045 * 100 / 149.9, abs=1e-4)
    for c in d["cases"].values():
        assert c["v_out"] < 4.75 - 0.8                              # far below the sheet's 4.75 to 5.25 V
    assert alone["p_pullup_w"] > d["rating_70c_w"] > sh["p_pullup_w"] * 1.3 and d["rating_70c_w"] == pytest.approx(0.0625)


def test_mixer_thevenin_source_against_a_direct_calculation(rxr):
    th = rxr["thevenin"]
    r_pu = 2 * 49.9
    r_th = 1 / (1 / r_pu + 1 / 255.0)
    assert th["r_th_diff_ohm"] == pytest.approx(r_th, abs=0.01)
    rho = r_th / (1 / (1 / 255.0 + 1 / 200.0))
    assert th["rho"] == pytest.approx(rho, abs=1e-3) and th["step_db"] == pytest.approx(20 * math.log10(rho / (r_pu / 200)), abs=0.01)


def test_mixer_bounds_are_the_sheets_plotted_span_and_are_cross_checked(rxr):
    m = rxr["mixer_bounds"]
    assert m["temp_low"]["nf_ssb_db"] == pytest.approx(19.2, abs=0.6) and m["temp_high"]["nf_ssb_db"] == pytest.approx(12.7, abs=0.6)
    assert m["tol_low"]["ip1db_published_min_dbm"] > m["tol_low"]["ip1db_min_dbm"]            # VSET 5 V only is published
    cc = rxr["cross_check"]
    assert cc["vcg_core_gain_db"] == pytest.approx(-0.35, abs=0.05) and abs(cc["core_gain_max_db"] - cc["vcg_core_gain_db"]) < 1.0


def test_rx_path_check_and_what_if_run(tmp_path):
    out = subprocess.run(["python3", str(DIR / "rx_path.py"), "--check"], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    out = subprocess.run(["python3", str(DIR / "rx_path.py"), "--set", "R51=33", "--set", "R52=33", "--set", "R53=33", "--set", "R54=33"],
                         capture_output=True, text=True)
    assert out.returncode == 0 and "IF source resistance" in out.stdout, out.stdout + out.stderr


# ---- overload and protection (step 5, finding R4) ----------------------------------------------------------------------------
@pytest.fixture(scope="module")
def ov():
    return json.loads((DIR / "overload.json").read_text())


def test_overload_files_are_current_and_what_if_runs():
    out = subprocess.run(["python3", str(DIR / "overload.py"), "--check"], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    out = subprocess.run(["python3", str(DIR / "overload.py"), "--set", "tx_rx_isolation_db=50", "--show"], capture_output=True, text=True)
    assert out.returncode == 0 and "target-set isolation" in out.stdout, out.stdout + out.stderr
    bad = subprocess.run(["python3", str(DIR / "overload.py"), "--set", "no_such_name=1"], capture_output=True, text=True)
    assert bad.returncode != 0


def test_typical_leakage_margin_and_isolation_by_hand(ov, by):
    """rf-01's 2.17 dB at 40 dB and the isolation for 3 dB margin, from the stage table's typical figures (U9) written out here."""
    u9 = by["p1_gain"]
    ip1_in = float(u9["op1db_dbm"]) - float(u9["gain_db"]) + 1.0
    p_tx = ov["leakage_p_tx_dbm"]["typ"]
    leak = p_tx - 40.0
    typ = {s["refdes"]: s for s in ov["rx"]["rx_p1"]["typ"]["stages"]}
    assert ov["rx"]["rx_p1"]["typ"]["p_ant_dbm"] == pytest.approx(leak, abs=1e-6)
    # the LNA's gain brings the level at U9 up by its own typical gain less the DC block and line loss
    g_before = typ["U9"]["g_before_db"]
    assert typ["U9"]["p_in_dbm"] == pytest.approx(leak + g_before, abs=1e-6)
    margin = ip1_in - (leak + g_before)
    assert margin == pytest.approx(2.17, abs=0.1)
    assert ov["isolation"]["typ"]["at_margin_db"] == pytest.approx(p_tx - (ip1_in - g_before) + 3.0, abs=1e-6)
    assert ov["isolation"]["typ"]["at_margin_db"] == pytest.approx(40.8, abs=0.3)
    assert ov["isolation"]["typ"]["stage"] == "U9"


def test_worst_case_isolation_is_larger_and_the_mixer_is_the_derived_bound(ov):
    iso = ov["isolation"]
    # with the splitter bound's high end the TX is the PA at its typical 1 dB output point (about 32.9 dBm): about 52 dB
    assert 50 < iso["tol_high"]["at_margin_db"] < 55 and iso["tol_high"]["stage"] == "U9"
    assert iso["tol_high"]["at_margin_db"] > iso["typ"]["at_margin_db"] + 5          # rf-01's "about 48 dB at corners"
    assert iso["temp_high"]["at_margin_db"] == pytest.approx(iso["tol_high"]["at_margin_db"], abs=0.5)
    # the mixer's published 1 dB point is at VSET 5 V only; the lowest derived one is lower, so the isolation it asks for is larger
    assert iso["tol_high"]["derived_stage"] == "U29" and iso["tol_high"]["derived_at_margin_db"] > iso["tol_high"]["at_margin_db"] + 5
    assert ov["rules"]["attenuation_for_linear_derived_db"] == pytest.approx(iso["tol_high"]["derived_at_margin_db"], abs=1e-9)
    # margin identity: at the isolation for the margin criterion the limiting margin is the criterion
    p_tx = iso["tol_high"]["p_tx_dbm"]
    ch = ov["rx"]["rx_p1"]["tol_high"]
    lim = ch["limiting_p1db"]
    assert lim["refdes"] == "U9" and lim["margin_db"] < 0                           # at the placeholder 40 dB the worst case fails
    assert lim["margin_db"] + (iso["tol_high"]["at_margin_db"] - 40.0) == pytest.approx(3.0, abs=1e-6)


def test_gain_block_ip1_comes_from_the_worst_corner_of_the_sheet_curves(ov):
    u9 = [s for s in ov["rx"]["rx_p1"]["tol_high"]["stages"] if s["refdes"] == "U9"][0]
    combos = u9["combos"]
    assert {c["t_c"] for c in combos} >= {0, 70} and {c["vcc"] for c in combos} == {2.928, 3.06}
    for c in combos:
        assert c["ip1db_in_dbm"] == pytest.approx(c["op1db_dbm"] - c["gain_db"] + 1.0, abs=2e-3)
    assert u9["ip1db_in_dbm"] == pytest.approx(min(c["ip1db_in_dbm"] for c in combos), abs=2e-3)
    assert u9["gain_db"] == pytest.approx(max(c["gain_db"] for c in combos), abs=2e-3)       # the combos are rounded to 3 decimals


def test_lna_absolute_maximum_rule_is_tx_power_less_the_rating(ov):
    r = ov["rules"]
    assert r["lna_abs_max_dbm"] == 1.0 and r["lna_always_enabled"] is True and r["lna_abs_max_disabled_dbm"] == 10.0
    p_hi = ov["leakage_p_tx_dbm"]["tol_high"]
    assert r["attenuation_for_abs_max_db"] == pytest.approx(p_hi - 1.0, abs=1e-9)
    assert r["attenuation_for_abs_max_with_margin_db"] == pytest.approx(p_hi - 1.0 + 3.0, abs=1e-9)
    # the TX load in watts at the highest TX over temperature (about 1 W): 10^(dBm/10) mW
    assert r["tx_load_w"] == pytest.approx(10 ** (p_hi / 10) / 1000, rel=1e-3)
    # the attenuation that keeps the LNA linear exceeds the one that only protects it
    assert r["attenuation_for_lna_linear_db"] > r["attenuation_for_any_abs_max_db"] > r["attenuation_for_abs_max_db"]


def test_esd_what_if_numbers_follow_the_hbm_network(ov):
    for side, floor in (("rx", 150.0), ("tx", 1000.0)):
        for s in ov["esd"][side]["stress"]:
            v = s["kv"] * 1000
            assert s["i_peak_a"] == pytest.approx(v / 1500.0, abs=1e-3)
            assert s["energy_uj"] == pytest.approx(0.5 * 100e-12 * v * v * 1e6, rel=1e-6)
    s2 = ov["esd"]["rx"]["stress"][0]
    assert s2["kv"] == 2.0 and s2["ratio_to_rating"] == pytest.approx(2000 / 150, abs=1e-3)
    assert ov["esd"]["rx"]["input_dc_blocked"] and ov["esd"]["tx"]["output_dc_blocked"]


def test_shunt_options_against_the_susceptance_formulas(ov):
    z0, f_lo, f_hi = 50.0, 5.6e9, 5.9e9

    def loss(b):
        return 10 * math.log10(1 + b * b / 4)
    for key, val in (("L_10nh", 10e-9), ("L_22nh", 22e-9), ("L_5.6nh", 5.6e-9)):
        assert ov["options"][key]["worst_loss_db"] == pytest.approx(loss(z0 / (2 * math.pi * f_lo * val)), abs=1e-3)
        assert ov["options"][key]["dc_return"].startswith("yes")
    for key, val in (("C_0.1pf", 0.1e-12), ("C_0.2pf", 0.2e-12), ("C_0.5pf", 0.5e-12)):
        assert ov["options"][key]["worst_loss_db"] == pytest.approx(loss(2 * math.pi * f_hi * val * z0), abs=1e-3)
    # a quarter-wave shorted stub is an open at its design frequency: no loss there, the shortest-wavelength length from the line's eps_eff
    st = ov["options"]["stub"]
    assert abs(st["bands"]["5.80"]["loss_db"]) < 1e-9
    assert st["worst_loss_db"] < 0.01
    eps = ov["options"]["_stub"]["eps_eff"]
    assert ov["options"]["_stub"]["length_mm"] == pytest.approx(299.792458 / 5.8 / math.sqrt(eps) / 4, abs=0.01)


def test_lo_level_with_the_pa_off_is_below_the_mixer_minimum_and_on_is_inside(ov):
    lo = ov["lo"]
    for coupler in ("assumed_15db", "z1_computed"):
        c = lo[coupler]
        assert lo["limits"]["min_dbm"] <= c["on_typ"]["pins_dbm"] <= lo["limits"]["max_dbm"]
        assert c["off"]["pins_dbm"] < lo["limits"]["min_dbm"]
        assert c["off"]["pins_dbm"] == pytest.approx(c["on_typ"]["pins_dbm"] - 32.0, abs=1.5)    # the PA's 36 dB gain less the 4 dB it is assumed to keep off
    # Z1 costs what coupler.json says, and the stage table now carries it: the comparison column is the 15 dB the plan had before
    cj = json.loads((DIR / "coupler.json").read_text())
    assert lo["z1_drop_db"] == pytest.approx(cj["lo_drop_from_pa_output_db"]["5.80"], abs=0.2)
    assert lo["assumed_15db"]["on_typ"]["pins_dbm"] - lo["z1_computed"]["on_typ"]["pins_dbm"] == pytest.approx(lo["z1_drop_db"] - 15.0, abs=0.01)
    assert lo["assumed_15db"]["on_typ"]["pins_dbm"] - lo["z1_computed"]["on_typ"]["pins_dbm"] == pytest.approx(7.0, abs=0.2)


def test_antenna_port_nets_hold_no_dc_return(ov):
    nets = ov["dc_return"]["nets"]
    assert len(nets) == 3
    for pins in nets.values():
        assert not any(p.startswith(("L", "R", "D")) for p in pins), pins
    assert "no DC path" in ov["dc_return"]["verdict"]


def test_leakage_beat_is_slope_times_delay(ov):
    h = ov["handover"]
    for chirp, slope in (("target_set", 300e9), ("as_built", 800e6 / 100e-6)):
        assert h["slope_hz_per_s"][chirp] == pytest.approx(slope, rel=1e-9)
        for k in ("min", "typ", "max"):
            assert h["beat_hz"][chirp][k] == pytest.approx(slope * h["delay_ns"][k] * 1e-9, rel=1e-3)
    assert h["delay_ns"]["min"] == pytest.approx(0.1 / 299792458 * 1e9, rel=1e-3) and h["delay_ns"]["max"] == pytest.approx(10.0, abs=0.05)


def test_handover_leakage_bounds_are_the_lowest_and_highest_tx_over_the_ambient(ov):
    """The handover's minimum leakage at the antenna port is tx.json's lowest no-bound TX case inside the 0 to 70 C ambient; its
    maximum, and the overload cases' TX, is the highest TX over the ambient with the splitter bound included: where the bound drives
    the PA past its 1 dB point the PA is taken at its typical 1 dB output point (the stage table's PA OP1dB plus the coupler's highest
    through gain, found here by hand), the highest level the datasheet supports, marked a lower bound. Each less the isolation."""
    t = json.loads((DIR / "tx.json").read_text())
    lo_t, hi_t = t["inputs"]["ambient_cold_c"], t["inputs"]["ambient_hot_c"]
    amb = {c: v for c, v in t["cases"].items() if lo_t <= v["t_c"] <= hi_t}
    assert "temp_low" not in amb and {"tol_low", "tol_high"} <= set(amb)      # the local-temperature case is outside the ambient
    p_min, p_nb = min(v["sma_dbm"] for v in amb.values()), max(v["sma_dbm"] for v in amb.values())
    assert p_min == pytest.approx(t["cases"]["tol_low"]["sma_dbm"], abs=1e-9) and p_nb == pytest.approx(t["cases"]["tol_high"]["sma_dbm"], abs=1e-9)
    # the bound's high end: compressed, so the PA at its typical 1 dB output point
    st = {r["stage_id"]: r for r in csv.DictReader((DIR / "stages.csv").open()) if "2rx" in r["boards"].split(",")}
    comp = {c: v for c, v in t["bound_cases"].items() if lo_t <= v["t_c"] <= hi_t and v["pa_out_dbm"] - v["pa_p1db_dbm"] > 1.0}
    assert comp, "the bound's high end must drive the PA past its 1 dB point (else this test's premise is gone)"
    p_comp = float(st["pa"]["op1db_dbm"]) + float(st["coupler"]["gain_max_db"])
    p_max = max(p_nb, p_comp)
    assert p_max == pytest.approx(p_comp) and p_comp > p_nb + 2                # the bound raises the overload worst case
    iso, h = ov["inputs"]["isolation_db"], ov["handover"]
    assert h["leak_at_antenna_port_dbm"]["low"] == pytest.approx(p_min - iso, abs=1e-3)
    assert h["leak_at_antenna_port_dbm"]["high"] == pytest.approx(p_max - iso, abs=1e-3)
    assert h["tx_dbm"]["low"] == pytest.approx(p_min, abs=1e-3) and h["tx_dbm"]["high"] == pytest.approx(p_max, abs=1e-3)
    assert ov["leakage_p_tx_dbm"]["tol_high"] == pytest.approx(p_max, abs=1e-3) == ov["leakage_p_tx_dbm"]["temp_high"]
    assert ov["tx_min"]["case"] == "tol_low" and ov["tx_max"]["case"] in comp and ov["tx_max"]["lower_bound"] is True
    assert ov["tx_max"]["no_bound"]["sma_dbm"] == pytest.approx(p_nb, abs=1e-3)
    # the rules follow the same TX: the LNA's absolute maximum, with the margin, and the load the PA needs
    r = ov["rules"]
    assert r["attenuation_for_abs_max_db"] == pytest.approx(p_max - r["lna_abs_max_dbm"], abs=1e-3)
    assert r["attenuation_for_abs_max_with_margin_db"] == pytest.approx(p_max - r["lna_abs_max_dbm"] + ov["inputs"]["margin_db"], abs=1e-3)
    assert r["tx_load_w"] == pytest.approx(10 ** (p_max / 10) / 1000, rel=1e-3)
    assert "lower bound" in ov["splitter_bound_note"] and "saturated power" in ov["splitter_bound_note"]


# ---- TX power, harmonics and the PA's pin 9 (step 6, findings R9, R1, R16, R17) -----------------------------------------------
@pytest.fixture(scope="module")
def tx():
    return json.loads((DIR / "tx.json").read_text())


def test_tx_files_are_current_and_what_if_runs():
    out = subprocess.run(["python3", str(DIR / "tx.py"), "--check"], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    out = subprocess.run(["python3", str(DIR / "tx.py"), "--set", "filter_loss_db=1", "--show"], capture_output=True, text=True)
    assert out.returncode == 0 and "TX power at the SMA, typ" in out.stdout, out.stdout + out.stderr
    assert subprocess.run(["python3", str(DIR / "tx.py"), "--set", "no_such_name=1"], capture_output=True, text=True).returncode != 0


def test_typical_tx_power_by_hand_and_against_the_requirement(tx):
    """VCO +2 dBm, the 3 x 16.9 ohm star -6.05 dB, the pad 2.92, the DC block 0.1, the PA 32 dB (p2), the coupler 0.5 dB: the datasheet's
    own figures added here, not the model's cascade."""
    hand = 2.0 - 6.05 - 2.92 - 0.1 + 32.0 - 0.5
    assert tx["cases"]["typ"]["sma_dbm"] == pytest.approx(hand, abs=0.02)
    assert hand == pytest.approx(24.43, abs=0.01)                                  # rf-01's figure
    lim = yaml.safe_load((ROOT / "analysis" / "targets" / "limits.yaml").read_text())["limits"]
    req = next(x for x in lim if x["id"] == "tx_power_min_dbm")["value"]
    assert tx["inputs"]["requirement_dbm"] == req == 24.4
    assert tx["judged"]["typ"]["margin_db"] == pytest.approx(hand - 24.4, abs=0.02)
    # the worst cases are judged against the requirement and fail
    for c in ("min_25", "tol_low", "temp_low"):
        assert tx["judged"][c]["status"] == "fail" and tx["judged"][c]["margin_db"] == pytest.approx(tx["cases"][c]["sma_dbm"] - 24.4, abs=1e-6)
    assert tx["requirement_status"] == "fail"


def test_datasheet_minimum_and_maximum_stack_by_hand(tx):
    low = -1.0 - 6.09 - 3.5 - 0.16 + 29.5 - 0.5          # VCO min, star at -1 %, pad max loss, DC block conservative, PA min gain, assumed coupler
    high = 2.0 - 6.01 - 2.5 - 0.0 + 36.0 - 0.14          # star at +1 %, pad min loss, lossless DC block, PA max gain, lossless coupler
    assert tx["cases"]["min_25"]["sma_dbm"] == pytest.approx(low, abs=0.05)
    assert tx["cases"]["max_25"]["sma_dbm"] == pytest.approx(high, abs=0.05)
    assert 18.0 < low < 18.6 and 29.0 < high < 29.6                                # BP-02's low and high corner


def test_hot_case_follows_the_pa_and_vco_curves_by_hand(tx):
    """The PA's gain falls from 31.5 dB (25 C) to 29.0 dB (85 C) on the p5 graph, the VCO's power by 0.4 dB (p2): linear in between."""
    t = 70.0
    pa = 29.5 + (29.0 - 31.5) * (t - 25) / 60
    vco = -1.0 - 0.4 * (t - 25) / 60
    hand = vco - 6.09 - 3.5 - 0.16 + pa - 0.5
    assert tx["cases"]["tol_low"]["sma_dbm"] == pytest.approx(hand, abs=0.05)
    assert tx["cases"]["tol_low"]["t_c"] == 70.0 and tx["cases"]["temp_low"]["t_c"] == 85.0     # clamped at the end of the curves, not the 105 C rating
    assert tx["cases"]["temp_low"]["pa_gain_db"] == pytest.approx(29.5 + (29.0 - 31.5), abs=1e-6)
    # cold: the curve is above the 25 C one
    assert tx["cases"]["tol_high"]["pa_gain_db"] > tx["cases"]["max_25"]["pa_gain_db"]


def test_uncertainty_is_the_quadrature_of_the_source_disagreements(tx, by):
    s2p = float(by["pa"]["sparam_s21_db"])
    parts = [(32.0 - s2p) / 2, (0.5 - 0.29) / 2, 0.035, 0.08, 0.04]
    assert tx["uncertainty"]["rss_db"] == pytest.approx(math.sqrt(sum(p * p for p in parts)), abs=0.03)
    assert 0.4 < tx["uncertainty"]["rss_db"] < 0.7
    # the S-parameter anchor is an independent source for the PA gain: it lowers the typical figure by the vendor-minus-table difference
    assert tx["variants"]["pa_s2p_gain"]["sma_dbm"] == pytest.approx(tx["cases"]["typ"]["sma_dbm"] + (s2p - 32.0), abs=0.01)
    assert tx["anchor"]["typ_sma_dbm"] < 24.4


def test_the_pa_is_inside_its_input_limits_and_the_high_corner_reaches_its_minimum_1db_point(tx):
    for c, v in tx["cases"].items():
        assert v["pa_margin_abs_in_db"] > 10.0                                     # +5 dBm CW absolute maximum at the input (p2)
    assert tx["cases"]["max_25"]["pa_margin_p1db_out_db"] == pytest.approx(29.5 - tx["cases"]["max_25"]["pa_out_dbm"], abs=1e-6)
    assert tx["cases"]["tol_high"]["pa_compressed"] is True and tx["cases"]["typ"]["pa_compressed"] is False


def test_no_case_with_the_pa_past_its_1db_point_reports_a_plain_pass(tx):
    """A linear level past the PA's 1 dB input point is not a prediction. TX (REQ-04, a minimum): a compressed PA still gives at least
    its 1 dB output power, so the case passes on that floor and says so ("PA compressed: at least ... dBm, exact level unsettled"),
    never as a plain linear pass. The LO corners past it stay "unsettled". The past-ness is worked here by hand from the stage table
    (input 1 dB point = OP1dB - gain + 1), and the port level at the PA's 1 dB output point is OP1dB (minimum, typical) + the coupler."""
    import csv as _csv
    by = {r["stage_id"]: r for r in _csv.DictReader((DIR / "stages.csv").open())}
    op1_min, op1_typ = float(by["pa"]["op1db_min_dbm"]), float(by["pa"]["op1db_dbm"])
    seen = 0
    for c, v in {**tx["cases"], **tx["bound_cases"]}.items():
        p1 = op1_typ if c == "typ" else op1_min
        past = v["pa_in_dbm"] - (p1 - v["pa_gain_db"] + 1)
        assert v["pa_past_p1db_db"] == pytest.approx(past, abs=1e-3), c
        j = tx["judged"][c]
        assert j["linear_overstated"] == (past > 0), c
        if past > 0:
            seen += 1
            floor = op1_min + v["coupler_db"]
            assert j["sma_at_pa_op1db_dbm"] == pytest.approx([floor, op1_typ + v["coupler_db"]], abs=1e-3), c
            assert j["status"] == ("pass" if floor >= tx["inputs"]["requirement_dbm"] else "fail"), c
            assert j["label"] == f"PA compressed: at least {floor:.1f} dBm, exact level unsettled", c
        assert not (past > 0 and j["status"] == "pass" and not j.get("label", "").startswith("PA compressed")), c
    assert seen >= 2                                                     # the splitter bound on the maxima, 25 C and cold
    assert tx["judged"]["bound_max_25"]["status"] == tx["judged"]["bound_tol_high"]["status"] == "pass"
    assert tx["judged"]["bound_tol_high"]["sma_at_pa_op1db_dbm"][0] - tx["inputs"]["requirement_dbm"] > 4.5      # 29.4 against 24.4
    # the requirement verdict is still the worst (low) case
    assert tx["requirement_status"] == tx["three_cases"]["worst_local"]["status"] == "fail"
    lo = json.loads((DIR / "level_plan.json").read_text())["boards"]["2rx"]["lo"]["on"]
    for c, v in lo.items():
        assert not (v.get("linear_overstated") and v["status"] == "pass"), c
    assert lo["bound_high_cold"]["status"] == "unsettled"


def test_harmonic_ceiling_by_hand_and_the_limiting_case(tx):
    vco = 2.0
    h2 = vco - 15.0 - 6.05 - 2.5 + 0.0 + 4.0 - 0.14      # VCO -15 dBc, star, pad least loss (5-15 GHz sheet range), PA curve edge 3 dB + 1 dB reading, lossless coupler
    h3 = vco - 30.0 - 6.05 - 0.0 + 0.0 + 4.0 - 0.14      # the pad's sheet stops at 15 GHz: 0 dB
    assert tx["harmonics"]["h2"]["ceiling_dbm"] == pytest.approx(h2, abs=0.05)
    assert tx["harmonics"]["h3"]["ceiling_dbm"] == pytest.approx(h3, abs=0.05)
    assert tx["harmonics"]["h2"]["pad_published"] is True and tx["harmonics"]["h3"]["pad_published"] is False
    assert tx["harmonics"]["h2"]["ceiling_dbc"] == pytest.approx(h2 - 24.43, abs=0.05)
    # the limiting case: if the harmonic met the same stages as the fundamental, its level under the fundamental is the VCO's own dBc
    assert tx["harmonics"]["h2"]["no_rolloff_dbc"] == pytest.approx(-15.0, abs=1e-6) and tx["harmonics"]["h3"]["no_rolloff_dbc"] == pytest.approx(-30.0, abs=1e-6)
    for h in tx["harmonics"].values():
        assert any("PA's own harmonic" in u for u in h["unpublished"]) and h["ceiling_dbc"] < h["no_rolloff_dbc"]
    # the PA datasheet has no harmonic row: the pdf's text is searched for it
    txt = subprocess.run(["pdftotext", "-layout", str(ROOT / "datasheets/files/qorvo/qpa9501.pdf"), "-"], capture_output=True, text=True).stdout if shutil.which("pdftotext") else ""
    if txt:
        assert "armonic" not in txt.replace("non-harmonically", "")


def test_filter_order_by_the_chebyshev_polynomial(tx):
    """The order from the closed form against the attenuation of the Chebyshev polynomial built by its recurrence."""
    def attenuation(n, omega, ripple_db=0.1):
        t0, t1 = 1.0, omega
        for _ in range(n - 1):
            t0, t1 = t1, 2 * omega * t1 - t0
        tn = t1 if n > 1 else omega
        return 10 * math.log10(1 + (10 ** (ripple_db / 10) - 1) * tn * tn)
    f_edge = 5.9 * 1.05
    for lim, per in tx["filter"]["needs"].items():
        for k, n in per.items():
            h = tx["harmonics"][k]
            assert n["rejection_db"] == pytest.approx(max(0.0, h["ceiling_dbc"] - float(lim)), abs=1e-3)
            if n["order"] is None:
                assert n["rejection_db"] == 0.0
                continue
            omega = h["freq_ghz"][0] / f_edge
            assert attenuation(n["order"], omega) >= n["rejection_db"] - 1e-6
            if n["order"] > 1:
                assert attenuation(n["order"] - 1, omega) < n["rejection_db"]
    assert tx["filter"]["needs"]["-60"]["h2"]["order"] >= 3 and tx["filter"]["needs"]["-40"]["h2"]["order"] is None


def test_pin_9_has_no_feed_and_both_evaluation_schematics_feed_it(tx):
    p = tx["pin9"]
    assert p["board"]["pin9_members"] == ["C306.2", "C307.2", "U14.9"] and p["board"]["pin9_fed"] is False
    assert "U14.18" in p["board"]["pin18_19_members"] and "FB4.2" in p["board"]["pin18_19_members"]
    assert all(e["pin9_fed"] for e in p["evaluation"].values()) and set(p["evaluation"]) == {"QPA9501PCB401", "TQP5525PCK401"}
    assert p["internal_tie_published"] is False and p["verdict"].startswith("confirmed")
    assert {o["id"] for o in p["options"]} == {"tie_layout", "bench_bodge", "leave"}


@needs_kicad
def test_tx_model_depends_on_the_netlist_and_the_pin_9_net_is_what_it_says():
    m = _load("tx_rfchain", DIR / "tx.py")
    nl = m.NET.read()
    m.check_netlist(nl)                                                             # raises SystemExit when the schematic differs
    assert set(nl.nets["Net-(C306-Pad2)"]) == {("C306", "2"), ("C307", "2"), ("U14", "9")}
    assert nl.byref["U14"]["9"] != nl.byref["U14"]["18"]                            # independent of the model: the two third-stage pins are on different nets
    assert nl.byref["FB4"]["1"] == "/5V" and nl.comps["U14"]["mpn"] == "QPA9501TR13"
    real = nl.comps["C306"]["value"]
    nl.comps["C306"]["value"] = "1u"
    try:
        with pytest.raises(SystemExit, match="differs"):
            m.check_netlist(nl)
    finally:
        nl.comps["C306"]["value"] = real


# ---- the worst case takes every extreme at once: datasheet corner, temperature and the splitter bound (audit gap) ---------------
def _min_gain(r):
    """A stage's lowest gain from the stage table: its minimum column, or its typical where it gives none."""
    return f(r["gain_min_db"]) if f(r["gain_min_db"]) is not None else (f(r["gain_db"]) or 0.0)


def test_worst_case_stacks_the_temperature_and_the_splitter_bound(by):
    """The worst PLL input, LO and TX levels are the splitter bound on the datasheet minima at the clamped local temperature, summed here
    by hand from the committed stage table (every stage at its minimum column: the split_tx and split_pll minima ARE the reflection bound)
    and the sheets' temperature tables of txdata.py; the worst without the local temperature is the same at the hot ambient."""
    td = _load("txdata_worst", DIR / "txdata.py")
    t_loc = min(float(by["pa"]["t_corner_max_c"] or by["pa"]["t_rated_max_c"]), td.PA_T_DATA_MAX_C)
    assert t_loc == 85 and t_loc in td.VCO_P_T_DELTA_DB and t_loc in td.PA_GAIN_T_DB      # a table point: no interpolation in the hand sum
    dv, dpa = td.VCO_P_T_DELTA_DB[t_loc], td.PA_GAIN_T_DB[t_loc] - td.PA_GAIN_T_DB[25]   # -0.4 dB, -2.5 dB
    vco = f(by["vco"]["out_level_min_dbm"]) + dv
    pa = f(by["pa"]["gain_min_db"]) + dpa
    passive = lambda ids: sum(_min_gain(by[i]) for i in ids)  # noqa: E731
    pll_hand = vco + passive(["split_pll", "dcblock_pll"])
    tx_to_pa_out = vco + passive(["split_tx", "pad_tx", "dcblock_pa"]) + pa
    lo_hand = tx_to_pa_out + passive(["coupler_cpl", "pad_lo", "lo_vias", "balun_lo", "dcblock_lo"])
    tx_hand = tx_to_pa_out + passive(["coupler"])
    lp = json.loads((DIR / "level_plan.json").read_text())["boards"]["2rx"]
    txj = json.loads((DIR / "tx.json").read_text())
    pll, lo = lp["pll"]["three_cases"], lp["lo"]["three_cases"]
    assert pll["worst_local"]["corner"] == lo["worst_local"]["corner"] == "bound_low_local"
    assert pll["worst_ambient"]["corner"] == lo["worst_ambient"]["corner"] == "bound_low_hot"
    assert txj["three_cases"]["worst_local"]["case"] == "bound_temp_low" and txj["three_cases"]["worst_ambient"]["case"] == "bound_tol_low"
    assert pll["worst_local"]["value_dbm"] == pytest.approx(pll_hand, abs=0.01)
    assert lo["worst_local"]["value_dbm"] == pytest.approx(lo_hand, abs=0.01)
    assert txj["three_cases"]["worst_local"]["sma_dbm"] == pytest.approx(tx_hand, abs=0.01)
    assert lp["tx"]["three_cases"]["worst_local"]["value_dbm"] == pytest.approx(tx_hand + passive(["tx_out"]), abs=0.01)
    # both ingredients are in it: it is lower than the bound at 25 C by the temperature, and lower than the temperature case by the bound
    c = lp["pll"]["corners"]
    assert c["bound_low_local"]["rfin_dbm"] == pytest.approx(c["bound_low"]["rfin_dbm"] + dv, abs=0.01)
    assert c["bound_low_local"]["rfin_dbm"] < min(c["bound_low"]["rfin_dbm"], c["low_local"]["rfin_dbm"])
    on = lp["lo"]["on"]
    assert on["bound_low_local"]["p_mixer_pins_dbm"] == pytest.approx(on["bound_low"]["p_mixer_pins_dbm"] + dv + dpa, abs=0.01)
    assert on["bound_low_local"]["p_mixer_pins_dbm"] < min(on["bound_low"]["p_mixer_pins_dbm"], on["low_local"]["p_mixer_pins_dbm"])
    assert txj["judged"]["bound_temp_low"]["sma_dbm"] < min(txj["judged"]["temp_low"]["sma_dbm"], txj["judged"]["bound_min_25"]["sma_dbm"])
    # the margins against the limits, by hand: PLL -10 to 0 dBm, mixer LO -10 to +10 dBm, TX the requirement
    assert pll["worst_local"]["margin_db"] == pytest.approx(pll_hand - f(by["pll"]["min_in_dbm"]), abs=0.01)
    assert lo["worst_local"]["margin_db"] == pytest.approx(lo_hand - f(by["mixer_lo"]["min_in_dbm"]), abs=0.01)
    assert txj["three_cases"]["worst_local"]["margin_db"] == pytest.approx(tx_hand - txj["inputs"]["requirement_dbm"], abs=0.01)
    # each check's status is set by its worst case with every extreme in it
    assert lp["pll"]["status"] == lp["pll"]["three_cases"]["worst_local"]["status"]
    assert lp["lo"]["status"] == lp["lo"]["three_cases"]["worst_local"]["status"]
    assert txj["requirement_status"] == txj["three_cases"]["worst_local"]["status"]


def test_deck_and_writeup_verdicts_follow_the_worst_case_margin_sign():
    """The words the deck and the writeup give the PLL input, the LO and the TX power agree with the sign of the computed worst-case
    margin, and a crossing smaller than the stated uncertainty is said to be within it (never quoted as inside or hidden)."""
    lp = json.loads((DIR / "level_plan.json").read_text())["boards"]["2rx"]
    txj = json.loads((DIR / "tx.json").read_text())
    facts = json.loads((DIR / "build" / "facts.json").read_text()) if (DIR / "build" / "facts.json").exists() else None
    unc = json.loads((DIR / "build" / "uncertainty.json").read_text()) if (DIR / "build" / "uncertainty.json").exists() else None
    deck = yaml.safe_load((DIR / "deck.yaml").read_text())["slides"]
    text = (DIR / "deck.yaml").read_text()
    wu = (DIR / "writeup.md").read_text()
    # the headlines of record are the survey's network cascade (judged over REQ-01), against the limits of the stage table and the
    # TX requirement: PLL pin minimum, mixer LO minimum (stages.csv) and the requirement (tx.json inputs)
    sv = json.loads((DIR / "sim" / "survey_cascade.json").read_text())["summary"]
    lim = {r["stage_id"]: r for r in csv.DictReader((DIR / "stages.csv").open())}
    m_pll = sv["pll_low_local_min_dbm"] - f(lim["pll"]["min_in_dbm"])
    m_lo = sv["lo_low_local_min_dbm"] - f(lim["mixer_lo"]["min_in_dbm"])
    m_tx = sv["tx_low_local_min_dbm"] - txj["inputs"]["requirement_dbm"]
    word = lambda m: "Gap" if m < 0 else ("Marginal" if m < 3 else "Meets")  # noqa: E731
    item = lambda start: next(s for s in deck if str(s.get("title", "")).startswith(start))  # noqa: E731
    assert item("The open PLL arm")["pills"] == [f"Result: {word(m_pll) if m_pll < 0 else 'Decision needed'}"]
    assert item("LO drive falls")["pills"] == [f"Result: {word(m_lo)}"]
    assert item("TX power")["pills"] == [f"Result: {word(m_tx)}"]
    rows = [r for s in deck if s.get("layout") == "outline" for r in s["rows"]]
    split_row = next(r for r in rows if r["title"].startswith("Unterminated PLL arm"))
    assert split_row["change"] == (word(m_pll) if m_pll < 0 else "Decision needed")
    # the old verdict is gone everywhere it was written
    for src in (text, wu, (ROOT / "docs" / "findings.md").read_text()):
        assert "inside at its low bound" not in src and "0.3 dB inside at the bottom" not in src
    # the writeup and the deck quote the worst case and its verdict, not the 25 C bound
    assert "{{fact:rfin_worst}}" in wu and "{{fact:rfin_worst_verdict}}" in wu and "{{fact:rfin_worst_margin}}" in wu
    if facts is not None and unc is not None:
        u = unc["rfin_worst"]["uncertainty_db"]
        expect = word(m_pll) + (", within the uncertainty" if abs(m_pll) < u else "")
        assert facts["rfin_worst_verdict"] == expect
        assert float(facts["rfin_worst_margin"]) == pytest.approx(m_pll, abs=0.051)
        assert (float(facts["rfin_worst_margin"]) < 0) == (m_pll < 0) or abs(m_pll) < 0.05
        assert f"{facts['rfin_worst_margin']} dB at the worst case" in text and expect in text
    # the findings row says the same
    reg = {x["id"]: x for x in yaml.safe_load((ROOT / "analysis" / "30_requirements" / "findings_register.yaml").read_text())["findings"]}
    ev = " ".join(reg["R5"]["evidence"].split())
    # R5's evidence still quotes the matched dB cascade (the second method: its "Amended" tail adds the survey's star figures), so it
    # is held to that cascade's worst-case margin until the register restates it from the survey
    m_pll_db = lp["pll"]["three_cases"]["worst_local"]["margin_db"]
    assert ("under the minimum at the worst case" in ev) == (m_pll_db < 0)
    assert ("within the +-0.7 dB uncertainty" in ev) == (abs(m_pll_db) < 0.7)
