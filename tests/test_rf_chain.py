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
    assert "unpublished" in g["minmax_src"]            # noise figure over temperature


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
    """TX-arm delivered power and the PLL arm's available power, both against the VCO's power into 50 ohm, by MNA."""
    zs, z2, z3 = _z_of(g_s), _z_of(g_tx), _z_of(g_l)
    p_ref = 0.5 * 50 / abs(zs + 50) ** 2                                  # |vs| = 1, peak
    v = _mna(ra, rb, rc, zs, z2, z3)
    p_tx = 0.5 * abs(v[1]) ** 2 * (1 / z2).real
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
    assert c["bound_low"] == dict(vco=-1.0, pa_gain=29.5, pa_p1db=29.5, split_tx=tx_lo, split_pll=f(rows["split_pll"]["gain_min_db"]))
    assert c["bound_high"]["split_tx"] == tx_hi
    ts = lp.tgt.load("default")
    res = lp.analyse_board("2rx", ts)
    # hand sums (dBm): VCO + splitter + pad 2.92 + C300 0.1 + PA gain + coupler 0.5 to the SMA
    assert res["tx"]["bound_low_sma_dbm"] == pytest.approx(-1 + tx_lo - 2.92 - 0.1 + 29.5 - 0.5, abs=0.01)
    assert res["tx"]["bound_high_sma_dbm"] == pytest.approx(2 + tx_hi - 2.92 - 0.1 + 36 - 0.5, abs=0.01)
    # LO: the same sums to the PA output, - 15 dB coupling - 6 dB pad - 0.73 balun - 0.1 DC block
    lo = res["lo"]["on"]
    assert lo["bound_low"]["p_mixer_pins_dbm"] == pytest.approx(-1 + tx_lo - 2.92 - 0.1 + 29.5 - 15 - 6 - 0.73 - 0.1, abs=0.01)
    assert lo["bound_high"]["p_mixer_pins_dbm"] == pytest.approx(2 + tx_hi - 2.92 - 0.1 + 36 - 15 - 6 - 0.73 - 0.1, abs=0.01)
    # the typical column does not move: matched ports
    assert lo["typ"]["p_mixer_pins_dbm"] == pytest.approx(3.10, abs=0.01)
    # RFIN: VCO + the PLL arm's level bound - 0.1 DC block
    pll = res["pll"]["corners"]
    assert pll["bound_low"]["rfin_dbm"] == pytest.approx(-1 + f(rows["split_pll"]["gain_min_db"]) - 0.1, abs=0.01)
    assert pll["bound_high"]["rfin_dbm"] == pytest.approx(2 + f(rows["split_pll"]["gain_max_db"]) - 0.1, abs=0.01)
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
    assert "25 C only" in by["mixer"]["values_at"] and "25 C" in by["vco"]["values_at"]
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
    assert c["low"] == dict(vco=-1.0, pa_gain=29.5, pa_p1db=29.5)
    assert c["high"] == dict(vco=None, pa_gain=36.0, pa_p1db=29.5)
    assert c["low"]["pa_gain"] == f(by["pa"]["gain_min_db"]) and c["high"]["pa_gain"] == f(by["pa"]["gain_max_db"])
