"""Step 2: the shared library is the digitised curves, every curve is read at hand-checked points, beads and output impedance by hand arithmetic."""
from __future__ import annotations

import json
import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.supply_noise import inputs as IN
from analysis.supply_noise.models import regulators as RG
from analysis.supply_noise.sim import digitise as DG


def test_shared_library_is_regenerated_exactly_from_the_curves():
    curves = json.loads((ROOT / "analysis/supply_noise/sim/curves.json").read_text())
    assert (ROOT / "analysis/_shared/sim/spice/regulators_ripple.lib").read_text() == DG.lib_text(curves)


def test_every_regulator_curve_cites_its_sheet_page_and_figure():
    figs = RG.curves()
    for key in RG.SUBCKT_OF:
        f = figs[key]
        assert f["sheet"] and isinstance(f["page"], int) and f["figure"] and f["conditions"]
        assert (ROOT / f["file"]).is_file()
    assert figs["u21"]["page"] == 9 and "Figure 14" in figs["u21"]["figure"]
    assert figs["ldo_lp5907"]["page"] == 10 and figs["ldo_ld39200"]["page"] == 12


def test_rejection_reads_the_vertices_and_extrapolates_by_the_stated_rules():
    pts = RG.curves()["u21"]["points"]
    i = next(k for k, p in enumerate(pts) if p[0] > 2e3)                          # the library table starts at 1 kHz
    f, v = pts[i]
    assert RG.rejection_db("u21", f) == pytest.approx(v, abs=1e-9)
    mid = math.sqrt(pts[i][0] * pts[i + 1][0])
    assert RG.rejection_db("u21", mid) == pytest.approx((pts[i][1] + pts[i + 1][1]) / 2, abs=1e-6)
    fl, vl = pts[-1]
    assert RG.rejection_db("u21", 10 * fl, 0) == pytest.approx(vl)              # MODE 0: flat
    s = RG.last_slope(pts)
    assert RG.rejection_db("u21", 10 * fl, 2) == pytest.approx(max(0.0, vl - max(20.0, s)))
    assert RG.rejection_db("u21", 100 * fl, 2) == 0.0                            # never below 0 dB
    assert RG.rejection_db("u21", 1e6, 0, spread_db=5) == pytest.approx(RG.rejection_db("u21", 1e6, 0) - 5)


def test_digitised_values_against_the_figures_read_by_eye():
    # read from the sheets' plots (Figure 14 p9 TPS7A4901, Figure 5-20 p10 LP5907, Figure 17 p12 LD39200, Figure 6 p11 TLV172, p13 LT6232), +-3 dB for reading a curve
    assert RG.rejection_db("u21", 1e6) == pytest.approx(40.3, abs=3)
    assert RG.rejection_db("ldo_lp5907", 1e6) == pytest.approx(36.9, abs=3)
    assert RG.rejection_db("ldo_ld39200", 1e6) == pytest.approx(39.0, abs=3)
    assert RG.rejection_db("u7_tlv172", 1e6) == pytest.approx(16.8, abs=3)
    assert RG.rejection_db("u45_lt6232", 1e6) == pytest.approx(61.8, abs=3)


def test_output_impedance_pair_from_the_step_response():
    s = IN.step("U21")
    z = RG.zout_pair(s, "typ")
    assert z["rpk_ohm"] == pytest.approx(s["peak_typ_v"] / s["step_a"]) and z["rpk_ohm"] == pytest.approx(0.159e-3 / 0.7e-3, rel=0.01)
    assert z["tau_s"] == pytest.approx(14.7e-6 / math.log(5), rel=1e-9)
    assert z["corner_hz"] == pytest.approx(1 / (2 * math.pi * z["tau_s"]))


def test_vendor_bead_models_are_solved_as_given():
    # BLM18PG181SN1 near 100 MHz is the 180 ohm part; the BLM18KG221SN1 is the 220 ohm part (Z at 100 MHz, the vendor files' own headers)
    assert abs(RG.bead_z("BLM18PG181SN1D", 100e6)) == pytest.approx(180, rel=0.15)
    assert abs(RG.bead_z("BLM18KG221SN1D", 100e6)) == pytest.approx(220, rel=0.15)
    m = RG.parse_mod("* c\n.SUBCKT X p1 p2\nR1 p1 p2 10\nL1 p1 p2 1e-6\n.ENDS X\n")
    z = RG.bead_impedance(m, 1e6)
    assert z == pytest.approx(1 / (1 / 10 + 1 / (1j * 2 * math.pi * 1e6 * 1e-6)), rel=1e-9)
    assert RG.BEAD_OF["FB3"] == "BLM18PG181SN1D" and set(RG.FB4_PARTS) == {"BLM18PG181SN1D", "BLM18KG221SN1D"}
