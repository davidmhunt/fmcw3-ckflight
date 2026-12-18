"""brd-08 step 7, hand checks of CLK-08 (Y2 accuracy as a range-scale error) and CLK-09 (USB crystal Y1), no model calls.

CLK-08 inputs (TG2520SMN p1): reflow +-1.5 ppm, temperature +-0.5 ppm, load +-0.1 ppm, supply +-0.1 ppm, ageing 0.5 ppm first year and 3.5 ppm
over ten years. CLK-09 inputs: Y1 12 MHz with C208 = C209 = 15 pF at U33 (netlist), ABM10 STD: CL 10 pF, C0 7 pF max, ESR 250 ohm max, drive
100 uW max, tolerance 20 ppm at 25 C, 30 ppm over temperature, 5 ppm first-year ageing; FT2232H Table 6.1: 12 MHz +-30 ppm.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis.clocks.models import reference as R  # noqa: E402

C_LIGHT = 299792458.0
Y2_TERMS = (1.5, 0.5, 0.1, 0.1)


@pytest.mark.handcheck("CLK-08")
def test_hand_y2_accuracy_as_a_range_scale_error():
    start = sum(Y2_TERMS)
    year1, year10 = start + 0.5, start + 3.5
    assert math.isclose(start, 2.2) and math.isclose(year1, 2.7) and math.isclose(year10, 5.7)
    rss10 = math.sqrt(sum(t * t for t in Y2_TERMS) + 3.5 ** 2)
    assert math.isclose(rss10, 3.84, abs_tol=0.01)
    # frequency at the top, against the ADC's 40 MHz maximum
    assert math.isclose(40e6 * year10 * 1e-6, 228.0) and math.isclose(40e6 * start * 1e-6, 88.0)
    # range: slope ~ f_ref^2, fs ~ f_ref, so the range scales as 1 / (1 + x); error = x R
    x = year10 * 1e-6
    r0 = 1500.0
    r_err = r0 / (1 + x)
    assert math.isclose(r0 - r_err, x * r0, rel_tol=1e-5) and math.isclose(x * r0 * 1e3, 8.55, abs_tol=0.01)
    assert math.isclose(x * 2000 * 1e3, 11.4, abs_tol=0.01)
    cell = C_LIGHT / (2 * 300e6)
    assert math.isclose(cell, 0.4997, abs_tol=1e-3) and x * r0 / cell < 0.02
    assert math.isclose(cell / x / 1e3, 87.7, abs_tol=0.5)          # range at which the scale error is one cell, about 88 km
    # the carrier moves by the same fraction: 5.7 ppm of 5.90 GHz and of 5.60 GHz
    assert math.isclose(x * 5.90e9 / 1e3, 33.6, abs_tol=0.05) and math.isclose(x * 5.60e9 / 1e3, 31.9, abs_tol=0.05)


@pytest.mark.handcheck("CLK-09")
def test_hand_y1_load_drive_tolerance_and_startup():
    cl_board = 15e-12 * 15e-12 / (15e-12 + 15e-12)         # series of C208 and C209 without stray
    assert math.isclose(cl_board * 1e12, 7.5)
    assert math.isclose((10e-12 - cl_board) * 1e12, 2.5)   # stray the board has to supply to reach the 10 pF the crystal wants
    for stray, cl in ((0, 7.5), (1, 8.5), (3, 10.5), (5, 12.5)):
        assert math.isclose(cl_board * 1e12 + stray, cl)
    # pulling per fF of motional capacitance: (C1 / 2)(1 / (C0 + CL_board) - 1 / (C0 + CL_crystal)), C0 = 7 pF
    pull = 0.5e-3 * (1 / 14.5 - 1 / 17.0) * 1e6
    assert math.isclose(pull, 5.07, abs_tol=0.01)
    # tolerance: the sheet's terms add to 55 ppm against the FT2232H's 30 ppm; the root sum square of the three is 36 ppm
    assert 20 + 30 + 5 == 55 and 55 - 30 == 25 and math.isclose(math.sqrt(20 ** 2 + 30 ** 2 + 5 ** 2), 36.5, abs_tol=0.6)
    # drive level: P = ESR (2 pi f (C0 + CL) V_rms)^2, 100 uW at 250 ohm, C0 = 7 pF, CL = 10 pF
    w_c = 2 * math.pi * 12e6 * 17e-12
    v_rms = math.sqrt(100e-6 / 250.0) / w_c
    assert math.isclose(v_rms * 2 * math.sqrt(2), 1.40, abs_tol=0.01)
    assert math.isclose(250.0 * (w_c * 3.3 / (2 * math.sqrt(2))) ** 2 * 1e6, 559, abs_tol=2)       # a full 3.3 V swing
    # start-up: gm_crit = 4 ESR (2 pi f)^2 (C0 + CL)^2
    assert math.isclose(4 * 250.0 * (2 * math.pi * 12e6) ** 2 * (17e-12) ** 2 * 1e3, 1.64, abs_tol=0.01)


def test_hand_values_agree_with_the_model():
    res = R.analyse()
    rows = {r["id"]: r for r in res["rows"]}
    assert math.isclose(rows["y2_ppm_year10"]["value"], 5.7) and math.isclose(rows["y2_ppm_start"]["value"], 2.2)
    assert math.isclose(rows["range_scale_1500"]["value"], 8.55, abs_tol=0.01)
    assert math.isclose(rows["rf_offset"]["value"], 33.6, abs_tol=0.05)
    assert math.isclose(rows["load_cap"]["value"], 7.5) and math.isclose(rows["tolerance"]["value"], 55.0)
    assert math.isclose(rows["tolerance"]["margin"], -25.0)
    assert math.isclose(rows["drive"]["value"], 1.4, abs_tol=0.01) and math.isclose(rows["startup"]["value"], 1.64, abs_tol=0.01)
    assert math.isclose(rows["pull"]["value"], 5.07, abs_tol=0.01)
