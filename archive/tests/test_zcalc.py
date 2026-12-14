"""rf-02 step 2: analysis/18_impedance/zcalc.py, microstrip (Hammerstad-Jensen) and grounded CPW.

Three kinds of reference:
 - published closed forms (Hammerstad 1975 and Wheeler 1977 as printed in the Wikipedia Microstrip article,
   copy docs/references/files/wikipedia-microstrip-1356129625.wikitext; the textbook CPW with elliptic integrals);
 - hand-worked limits;
 - KiCad 10.0.5's PCB calculator, three cases (KICAD_CASES in zcalc.py). The expected numbers were produced by
   compiling KiCad's own `microstrip.cpp` and `coplanar.cpp` (copies in docs/references/files/) against small
   stub headers and running them on the same inputs; the calculator GUI itself was not driven (no display).
   The GUI check is in the runbook for the user."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis" / "18_impedance"))

import zcalc as z  # noqa: E402


def rel(a: float, b: float) -> float:
    return abs(a - b) / abs(b)


# KiCad 10.0.5 source, compiled and run: Z0 (ohm), eps_eff, conductor loss, dielectric loss (dB/m).
KICAD_EXPECTED = {
    "ms 0.17 on 3313": ((0.17, 0.0994, 4.1, 0.035, 5.8e9, 0.02), (52.174366, 2.760168, 12.668512, 14.773946)),
    "ms 0.40 on board stackup": ((0.40, 0.1107, 4.5, 0.0432, 5.8e9, 0.02), (31.582755, 3.311591, 9.901831, 17.204381)),
    "ms thin 0.2/0.1 er4.6 1 GHz": ((0.2, 0.1, 4.6, 0.0, 1e9, 0.0), (47.718461, 3.481063, 4.849606, 0.0)),
}
KICAD_CPW_EXPECTED = {
    "gcpw 0.15/0.20 on 3313": ((0.15, 0.20, 0.0994, 4.1, 0.035, 5.8e9, 0.02), (60.442831, 2.582998, 5.307586, 13.754410)),
    "gcpw 0.28/0.20 on RO4350B 20 mil": ((0.28, 0.20, 0.508, 3.66, 0.017, 5.8e9, 0.004), (79.239067, 2.238830, 4.260058, 2.405648)),
}


@pytest.mark.parametrize("name", list(KICAD_EXPECTED))
def test_microstrip_matches_kicad(name):
    (w, h, er, t, f, tand), (z0, ee, ac, ad) = KICAD_EXPECTED[name]
    r = z.microstrip(w, h, er, t, f, tand)
    assert rel(r.z0, z0) < 1e-5
    assert rel(r.er_eff, ee) < 1e-5
    assert rel(r.alpha_c_db_m, ac) < 1e-5
    assert abs(r.alpha_d_db_m - ad) < 1e-4


@pytest.mark.parametrize("name", list(KICAD_CPW_EXPECTED))
def test_gcpw_matches_kicad(name):
    (w, s, h, er, t, f, tand), (z0, ee, ac, ad) = KICAD_CPW_EXPECTED[name]
    r = z.cpw(w, s, h, er, t, f, tand)
    assert rel(r.z0, z0) < 1e-5
    assert rel(r.er_eff, ee) < 1e-5
    assert rel(r.alpha_c_db_m, ac) < 1e-5
    assert rel(r.alpha_d_db_m, ad) < 1e-5


def test_the_three_named_kicad_cases_are_covered():
    """The three cases the report names are all among the KiCad comparisons above."""
    assert len(z.KICAD_CASES) == 3
    seen = [(a["w"], a["h"]) for _, _, a in z.KICAD_CASES]
    expected = [(v[0][0], v[0][1]) for v in KICAD_EXPECTED.values()] + \
               [(v[0][0], v[0][2]) for v in KICAD_CPW_EXPECTED.values()]
    for pair in seen:
        assert pair in expected


# ---- published formulas

@pytest.mark.parametrize("er", [2.2, 4.1, 4.6, 9.8])
@pytest.mark.parametrize("r", [0.2, 0.5, 1.0, 1.9, 3.0, 6.0])
def test_microstrip_against_hammerstad_1975_and_wheeler_1977(er, r):
    """Static, zero-thickness strip: the 1980 Hammerstad-Jensen model within 1.5 percent of both published forms
    (Wikipedia quotes 1 percent for Hammerstad and for Wheeler, 2 percent worst case)."""
    h = 0.1
    lo = z.microstrip(r * h, h, er, 0.0, 1.0)  # 1 Hz: dispersion absent
    zh, eeh = z.microstrip_hammerstad_1975(r * h, h, er)
    zw = z.microstrip_wheeler_1977(r * h, h, er)
    assert rel(lo.z0_static, zh) < 0.015
    assert rel(lo.z0_static, zw) < 0.015
    assert rel(lo.er_eff_static, eeh) < 0.02


def test_wide_strip_is_the_parallel_plate_limit():
    """w/h = 30, er 4.6: below the no-fringing parallel-plate value 376.73 h / (w sqrt(er)) = 5.85 ohm by the
    fringing, and within 4 percent of the 1975 form (the two published fits drift apart to 3.5 percent here;
    Hammerstad and Jensen 1980 claim the better fit for wide strips)."""
    er, r = 4.6, 30.0
    got = z.microstrip(r * 0.1, 0.1, er, 0.0, 1.0).z0_static
    plate = z.ZF0 / (math.sqrt(er) * r)
    assert 0.85 * plate < got < plate
    assert rel(got, z.microstrip_hammerstad_1975(r * 0.1, 0.1, er)[0]) < 0.04


def test_air_microstrip_hand_value():
    """er = 1: Z0 of a wire-over-plane type line. w/h = 1: Hammerstad gives 376.73/(2 pi) ln(8 + 0.25) = 126.4 ohm."""
    got = z.microstrip(0.1, 0.1, 1.0000001, 0.0, 1.0).z0_static
    want = z.ZF0 / (2 * math.pi) * math.log(8.0 + 0.25)
    assert rel(got, want) < 0.01
    assert abs(want - 126.4) < 0.2


def test_thickness_lowers_impedance_and_dispersion_raises_eps():
    thin = z.microstrip(0.17, 0.0994, 4.1, 0.0, 5.8e9)
    thick = z.microstrip(0.17, 0.0994, 4.1, 0.035, 5.8e9)
    assert thick.z0 < thin.z0
    lo = z.microstrip(0.17, 0.0994, 4.1, 0.035, 1e6)
    assert lo.er_eff < thick.er_eff < 4.1


def test_loss_scales_with_length_and_wavelength():
    r = z.microstrip(0.17, 0.0994, 4.1, 0.035, 5.8e9, 0.02)
    assert r.loss_db(10.0) == pytest.approx(r.alpha_db_m * 0.01)
    # 5.8 GHz in er_eff 2.76: c / (f sqrt(er)) = 31.1 mm
    assert r.wavelength_mm(5.8e9) == pytest.approx(31.11, abs=0.05)


# ---- coplanar waveguide

def test_cpw_without_plane_is_the_textbook_elliptic_formula():
    """No plane below, thick substrate: er_eff -> (er + 1)/2 and Z0 = 30 pi / sqrt(er_eff) * K'(k)/K(k),
    k = w/(w+2s). w = 1, s = 0.5: k = 0.5, K'/K = 1.2792616 (table in the Wikipedia Microstrip article)."""
    er = 4.1
    r = z.cpw(1.0, 0.5, 200.0, er, 0.0, 1.0, back_metal=False)
    assert r.er_eff_static == pytest.approx((er + 1) / 2, abs=2e-3)
    want = 30 * math.pi / math.sqrt((er + 1) / 2) * 1.2792616
    assert rel(r.z0_static, want) < 2e-3
    assert 1.0 / z._kratio(0.5) == pytest.approx(1.2792616, abs=1e-6)
    assert z.ellipk(0.5) == pytest.approx(1.6857504, abs=1e-6)


def test_grounded_cpw_saturates_for_wide_gaps():
    """Once the gap is several times the dielectric height the pours no longer matter: Z0 settles (within 2
    percent between s = 20 and 50 mm). The conformal-mapping limit is not the microstrip value (87 against 73
    ohm at w/h = 1): this model assumes magnetic walls at the gap edges, so use it for gaps of the order of h."""
    a = z.cpw(0.1, 20.0, 0.1, 4.1, 0.0, 1.0).z0_static
    b = z.cpw(0.1, 50.0, 0.1, 4.1, 0.0, 1.0).z0_static
    assert rel(a, b) < 0.02


def test_grounded_cpw_impedance_falls_as_the_gap_closes():
    zs = [z.cpw(0.15, s, 0.0994, 4.1, 0.035).z0 for s in (0.1, 0.15, 0.2, 0.3, 0.5, 1.0)]
    assert zs == sorted(zs)
    assert zs[0] < zs[-1]


# ---- synthesis

def test_width_synthesis_round_trips():
    for h, er in ((0.0994, 4.1), (0.1107, 4.5)):
        w = z.microstrip_width(50.0, h, er, 0.035)
        assert z.microstrip(w, h, er, 0.035).z0 == pytest.approx(50.0, abs=1e-6)
        wc = z.cpw_width(50.0, 0.2, h, er, 0.035)
        assert z.cpw(wc, 0.2, h, er, 0.035).z0 == pytest.approx(50.0, abs=1e-6)
        gap = z.cpw_gap(52.0, wc, h, er, 0.035)
        assert z.cpw(wc, gap, h, er, 0.035).z0 == pytest.approx(52.0, abs=1e-6)


def test_width_for_50_ohm_matches_the_fr4_rule_of_thumb():
    """On FR4 (er 4.6, no thickness) a 50 ohm microstrip is about 1.8 to 1.9 times the dielectric height
    (the usual rule of thumb; Hammerstad gives w/h = 1.8 at er 4.6)."""
    w = z.microstrip_width(50.0, 1.0, 4.6, 0.0, 1.0)
    assert 1.75 < w < 1.95
