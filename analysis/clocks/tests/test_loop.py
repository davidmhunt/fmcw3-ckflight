"""brd-08 step 3 (CLK-01): the PLL loop model, checked by a second method that does not call it.

The second method is the closed form of the classic third-order charge-pump loop (Banerjee, "PLL Performance, Simulation and Design"):
with T1 = R C2 (the zero), T2 = R C1 C2 / (C1 + C2) (the pole) and Ctot = C1 + C2, the open loop is
    T(jw) = -K G (1 + jw T1) / (w^2 Ctot (1 + jw T2)),   K = ICP Kv / N,  G = 1 + R6 / R5,
so the crossover solves K G sqrt(1 + (w T1)^2) / (w^2 Ctot sqrt(1 + (w T2)^2)) = 1 (bisection below) and the margin is
atan(w T1) - atan(w T2). The full model adds U7's closed-loop pole, the tune port and the PFD delay; the test checks that the extra lag
it shows at the crossover is what those three give by hand.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis._shared import netlist as NL  # noqa: E402
from analysis.clocks.models import loop as LOOP  # noqa: E402

RES = LOOP.analyse()


def _closed_form(k: float, c1: float, c2: float, r: float, g: float = 2.0) -> tuple[float, float]:
    """(fc Hz, PM deg) of the ideal third-order loop, by bisection on log w; independent of the model."""
    t1, t2, ct = r * c2, r * c1 * c2 / (c1 + c2), c1 + c2

    def mag(w):
        return k * g * math.sqrt(1 + (w * t1) ** 2) / (w * w * ct * math.sqrt(1 + (w * t2) ** 2))

    lo, hi = 2 * math.pi * 1e3, 2 * math.pi * 1e9
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if mag(mid) > 1 else (lo, mid)
    w = math.sqrt(lo * hi)
    return w / (2 * math.pi), math.degrees(math.atan(w * t1) - math.atan(w * t2))


def _netlist_values():
    nl = NL.read()
    return dict(c14=NL.farads(nl.value("C14")), c10=NL.farads(nl.value("C10")), r4=nl.r("R4"), r2=nl.r("R2"), r5=nl.r("R5"), r6=nl.r("R6"))


def test_constants_match_their_sheet_pages():
    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    assert LOOP.TABLE.problems({e["id"] for e in entries}) == []
    errs = LOOP.TABLE.verify_pdf_tables(entries)
    assert errs == [], "\n".join(errs)


def test_parts_as_fitted():
    v = _netlist_values()
    want = (220e-12, 2.2e-9, 1000.0, 3300.0, 4700.0, 4700.0)
    assert all(math.isclose(v[k], x) for k, x in zip(("c14", "c10", "r4", "r2", "r5", "r6"), want))
    p = LOOP.loop_parts()
    assert p["rset"] == 5490.0 and p["r7"] == 0.0
    assert all(math.isclose(p[k], v[k]) for k in v)


def test_second_method_closed_form_third_order_loop():
    v = _netlist_values()
    for sw1 in (False, True):
        r = v["r4"] if not sw1 else v["r4"] * v["r2"] / (v["r4"] + v["r2"])
        p = dict(v, sw1=sw1, pfd_hz=40e6)
        h = LOOP.shape(LOOP.F_GRID, p, ideal=True)
        for k in (2e3, 6.6e3, 1.2e4, 3e4):
            fc, pm = _closed_form(k, v["c14"], v["c10"], r)
            m = LOOP.margins_from(h, np.array([k]))
            assert abs(m["fc"][0] / fc - 1) < 2e-3, (sw1, k)
            assert abs(m["pm"][0] - pm) < 0.1, (sw1, k)


def test_by_hand_at_the_band_centre():
    """5.75 GHz at 25 C: Kv off the sensitivity curve near 3.7 V is about 109 MHz/V; N = 143.75; ICP 4.355 mA."""
    v = _netlist_values()
    k = 15 * 25.5 / 5490 / 16 * 109e6 / 143.75
    fc, pm = _closed_form(k, v["c14"], v["c10"], v["r4"])
    assert 650e3 < fc < 780e3 and 40 < pm < 46        # the ideal loop: about 710 kHz and 43 deg
    # the full model: the extra lag of U7 (closed-loop pole at GBW / 2 = 5 MHz), the PFD delay (half of 25 ns) and the port is small
    t = LOOP.transfers("main", 5.75, 25.0)
    m = LOOP.margins_from(t["open"] / t["k"], np.array([t["k"]]))
    fcm = m["fc"][0]
    extra = math.degrees(math.atan(fcm / 5e6)) + 360 * fcm * 12.5e-9
    _, pm_ideal_at_fcm = _closed_form(t["k"], v["c14"] + 4e-12, v["c10"], v["r4"])
    assert abs((pm_ideal_at_fcm - m["pm"][0]) - extra) < 2.5


def test_worst_corner_reproduced_by_the_closed_form_plus_the_extra_lag():
    v = _netlist_values()
    for key in ("band@main", "band@special"):
        w = RES["cases"][key]["worst"]
        a = w["at"]
        k = RES["cases"][key]["icp_a"] * a["icp_fac"] * a["kv"] / a["n"]
        # the closed form at the nominal parts gives a margin above the worst corner, which adds the tolerances and the lags
        fc, pm = _closed_form(k, v["c14"], v["c10"], v["r4"])
        assert pm > w["pm"] and 0.6 < w["fc"] / fc < 1.6, key


def test_vco_curves_agree_with_each_other():
    """The sensitivity curve and the slope of the frequency curve (both digitised off p2) agree within 15 % where the curve is smooth."""
    for vt in np.arange(1.5, 9.6, 0.5):
        s, d = float(LOOP.kv_sens(vt)), float(LOOP.kv_slope(vt))
        assert abs(d / s - 1) < 0.15, vt
    assert abs(float(LOOP.vtune_at(5.60)) - 2.15) < 0.1 and abs(float(LOOP.vtune_at(5.90)) - 4.88) < 0.1
    assert float(LOOP.vtune_at(5.60, 85.0)) > float(LOOP.vtune_at(5.60, 25.0)) > float(LOOP.vtune_at(5.60, -40.0))   # f falls when hot
    assert math.isnan(float(LOOP.vtune_at(6.40)))


def test_charge_pump_tolerance():
    assert math.isclose(LOOP.ICP_TOL, 0.075)


def test_every_40mhz_row_has_a_20mhz_row_beside_it():
    ids = {(r["case"].split("@")[0], r["id"]) for r in RES["rows"] if r["case"].endswith("@main")}
    ids20 = {(r["case"].split("@")[0], r["id"]) for r in RES["rows"] if r["case"].endswith("@special")}
    assert ids == ids20
    for r in RES["rows"]:
        assert r["status"] in ("pass", "fail", "flag") and r["limit"] and r["note"]
        if r["case"].endswith("@special"):
            assert r["pfd_status"] == "special"
            assert "as built" not in r["note"] or "not the board as built" in r["note"]
        else:
            assert r["pfd_status"] == "as_built"


def test_results_have_physical_sense():
    c = RES["cases"]
    for span in ("band", "asbuilt"):
        # halving the PFD doubles N, so the loop gain halves: a lower crossover and more margin at 20 MHz
        assert c[f"{span}@special"]["typ"]["fc"] < c[f"{span}@main"]["typ"]["fc"]
        assert c[f"{span}@special"]["worst"]["pm"] > c[f"{span}@main"]["worst"]["pm"]
        # the worst case sits at the bottom of the span, where Kv is highest, and when the VCO is cold
        assert c[f"{span}@main"]["worst"]["at"]["f_ghz"] == c[f"{span}@main"]["span_ghz"][0]
        for key, r in c.items():
            assert r["worst"]["pm"] <= r["typ"]["pm"] and r["worst"]["fc_range"][0] <= r["typ"]["fc_range"][0]
    # the band at 40 MHz: positive margin but under the 45 deg reference
    b = c["band@main"]["worst"]
    assert 0 < b["pm"] < 45 and b["gm_min"] > 0
    # the as-built start at 5.20 GHz has no margin at 40 MHz in the linear model, and the charge pump is outside its range there
    assert c["asbuilt@main"]["worst"]["pm"] < 5
    lr = next(r for r in RES["rows"] if r["case"] == "asbuilt@main" and r["id"] == "linear_range")
    assert lr["status"] == "flag" and "5.20 GHz" in lr["note"]
    assert next(r for r in RES["rows"] if r["case"] == "band@main" and r["id"] == "linear_range")["status"] == "pass"


def test_assumptions_named():
    ids = {a["id"] for a in RES["assumptions"]}
    assert {"A-ICP", "A-KV", "A-U7", "A-PFD", "A-LIN", "A-SW1"} <= ids
