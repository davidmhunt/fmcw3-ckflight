"""brd-08 step 7 (CLK-08, CLK-09): the reference model against hand arithmetic that does not call it."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis.clocks.models import reference as R  # noqa: E402

RES = R.analyse()


def row(case: str, key: str) -> dict:
    return next(r for r in RES["rows"] if r["case"] == case and r["id"] == key)


def test_constants_match_their_sheet_pages():
    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    assert R.TABLE.problems({e["id"] for e in entries}) == []
    errs = R.TABLE.verify_pdf_tables(entries)
    assert errs == [], "\n".join(errs)


def test_netlist_is_the_circuit_the_model_assumes():
    nf = R.netlist_facts()
    assert nf["c208"] == 15e-12 and nf["c209"] == 15e-12 and nf["y1_mpn"].startswith("ABM10-167-12.000")


def test_y2_budget_by_hand():
    b = R.y2_budget()
    assert abs(b["start"]["linear_ppm"] - (1.5 + 0.5 + 0.1 + 0.1)) < 1e-12
    assert abs(b["year10"]["linear_ppm"] - (2.2 + 3.5)) < 1e-12
    assert abs(b["year1"]["rss_ppm"] - math.sqrt(1.5 ** 2 + 0.5 ** 2 + 0.1 ** 2 + 0.1 ** 2 + 0.5 ** 2)) < 1e-12
    assert b["year10"]["rss_ppm"] < b["year10"]["linear_ppm"]


def test_range_scale_error_by_hand():
    """5.7 ppm of 1500 m is 8.55 mm, 1.7 % of a 0.5 m cell (c / 2B with B = 300 MHz)."""
    assert abs(R.range_error_m(5.7, 1500.0) - 8.55e-3) < 1e-9
    r = row("ref@y2", "range_scale_1500")
    assert abs(r["value"] - 8.55) < 0.01 and r["status"] == "pass"
    assert abs(RES["y2"]["resolution_m"] - 299792458.0 / 6e8) < 1e-9


def test_scale_derivation_slope_squared_over_fs():
    """A-SCALE by brute force: scale the reference by (1 + x); slope ~ fref^2, fs ~ fref; the range computed with nominal values goes as 1 / (1 + x)."""
    x = 5.7e-6
    slope, fs, k, n, c = 3e11, 40e6, 100.0, 1024.0, 299792458.0
    r_nom = c * (k * fs / n) / (2 * slope)
    r_err = c * (k * fs * (1 + x) / n) / (2 * slope * (1 + x) ** 2)
    assert abs((r_err - r_nom) / r_nom + x) < 1e-10


def test_y2_stays_above_the_adc_limit_by_ppm():
    r = row("ref@y2", "y2_vs_adc_fs")
    assert abs(r["value"] - 40.0 * (1 + 5.7e-6)) < 1e-9 and r["status"] == "flag" and r["margin"] < 0


def test_load_capacitance_by_hand():
    r = row("ref@y1", "load_cap")
    assert abs(r["value"] - 7.5) < 1e-9 and abs(r["stray_needed_pf"] - 2.5) < 1e-9
    assert abs(R.load_cap_f(15e-12, 15e-12, 2.5e-12) - 10e-12) < 1e-24 and r["status"] == "flag"


def test_pulling_sign_and_size():
    """A smaller load raises the frequency; 1 fF of C1 and a drop from 10 to 7.5 pF gives 0.5 fF x (1/14.5 - 1/17) = 5.07 ppm."""
    assert abs(R.pulling_ppm_per_fF(7e-12, 10e-12, 7.5e-12) - 0.5e-3 * (1 / 14.5 - 1 / 17.0) * 1e6) < 1e-9
    assert R.pulling_ppm_per_fF(7e-12, 10e-12, 7.5e-12) > 0 > R.pulling_ppm_per_fF(7e-12, 10e-12, 12.5e-12)


def test_tolerance_stack_exceeds_the_ft2232h_limit():
    r = row("ref@y1", "tolerance")
    assert r["value"] == 55.0 and r["status"] == "fail" and abs(r["margin"] + 25.0) < 1e-9


def test_drive_level_round_trip():
    """The swing that gives 100 uW gives 100 uW back through the forward formula."""
    vpp = R.swing_for_drive_vpp(250.0, 12e6, 7e-12, 10e-12, 100e-6)
    assert abs(R.drive_w(250.0, 12e6, 7e-12, 10e-12, vpp / (2 * math.sqrt(2))) - 100e-6) < 1e-12
    assert 1.3 < vpp < 1.5


def test_gm_crit_by_hand():
    g = 4 * 250.0 * (2 * math.pi * 12e6) ** 2 * (17e-12) ** 2
    assert abs(R.gm_crit_s(250.0, 12e6, 7e-12, 10e-12) - g) < 1e-12 and 1.5e-3 < g < 1.8e-3


def test_temperature_range_row_uses_the_requirement():
    r = row("ref@y1", "temp_range")
    assert r["status"] == "flag" and r["margin"] == 60.0 - 70.0


def test_every_row_has_a_status_and_limit():
    assert all(r["status"] in {"pass", "fail", "flag"} and r["limit"] and r["note"] for r in RES["rows"])
    assert {r["case"] for r in RES["rows"]} == {"ref@y2", "ref@y1"}
