"""brd-02 step 3 (THM-01): the plate model, its heat balance and each part's local temperature.

The closed-form references below are computed here from first principles (modified Bessel functions by direct numerical
integration of their integral forms), never through the model's own helpers.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import board_geometry as G  # noqa: E402
from analysis.thermal.models import inputs as I  # noqa: E402
from analysis.thermal.models import packages as PK  # noqa: E402
from analysis.thermal.models import plate as PL  # noqa: E402


# ---- closed-form references, written out here --------------------------------------------------------------------

def _I(n: int, x: float) -> float:
    t = np.linspace(0.0, math.pi, 20001)
    return float(np.trapezoid(np.exp(x * np.cos(t)) * np.cos(n * t), t) / math.pi)


def _K(n: int, x: float) -> float:
    t = np.linspace(0.0, 12.0, 120001)
    return float(np.trapezoid(np.exp(-x * np.cosh(t)) * np.cosh(n * t), t))


def test_bessel_helpers_match_tabulated_values():
    # I0 against its power series sum (x/2)^2k / (k!)^2, written out here
    i0_series = sum((0.25) ** k / math.factorial(k) ** 2 for k in range(30))
    assert _I(0, 1.0) == pytest.approx(i0_series, rel=1e-9)
    # Wronskian I_nu K_{nu+1} + I_{nu+1} K_nu = 1/x, independent of both integrals' errors
    for x in (0.3, 1.0, 2.5):
        assert _I(0, x) * _K(1, x) + _I(1, x) * _K(0, x) == pytest.approx(1.0 / x, rel=1e-6)


def test_uniform_heat_on_a_uniform_plate_is_the_heat_balance_alone():
    """Limiting case 1: heat spread evenly gives no lateral flow, so the rise is P / (2 h A) everywhere."""
    p = PL.uniform_plate(40, 30, 1.0, 0.05)
    P, h = 3.0, 15.0
    q = np.full(p.mask.shape, P / p.mask.size)
    sol = PL.solve(p, q, h, 25.0)
    area = 40e-3 * 30e-3
    expect = P / (2 * h * area)
    assert np.nanmax(sol["T"]) - 25.0 == pytest.approx(expect, rel=1e-8)
    assert np.nanmin(sol["T"]) - 25.0 == pytest.approx(expect, rel=1e-8)


def test_one_disk_source_on_a_uniform_plate_matches_the_bessel_solution():
    """Limiting case 2: one source of radius a on a plate much wider than the spreading length lambda = sqrt(G / 2h).

    Inside the disk  theta = q''/(2h) [1 - (a/L) K1(a/L) I0(r/L)];  outside  theta = q''/(2h) (a/L) I1(a/L) K0(r/L)."""
    dx, n, Gs, h, P = 0.5, 241, 0.05, 200.0, 1.0          # 120.5 mm square plate, lambda = 11.2 mm
    p = PL.uniform_plate(n, n, dx, Gs)
    lam = math.sqrt(Gs / (2 * h))
    c = (np.arange(n) + 0.5) * dx - n * dx / 2
    X, Y = np.meshgrid(c, c)
    R = np.hypot(X, Y)
    disk = R <= 3.0
    a = math.sqrt(disk.sum() * (dx * 1e-3) ** 2 / math.pi)  # radius of the disk with the area the grid gave it
    q = np.where(disk, P / disk.sum(), 0.0)
    T = PL.solve(p, q, h, 0.0)["T"]
    qpp = P / (math.pi * a * a)
    centre = qpp / (2 * h) * (1 - (a / lam) * _K(1, a / lam))
    model_centre = float(T[R == R.min()].mean())
    assert model_centre == pytest.approx(centre, rel=0.02)
    for r_mm in (10.0, 20.0, 30.0):
        ring = np.abs(R - r_mm) < dx / 2
        expect = qpp / (2 * h) * (a / lam) * _I(1, a / lam) * _K(0, r_mm * 1e-3 / lam)
        assert float(T[ring].mean()) == pytest.approx(expect, rel=0.02)
    # the plate loses exactly what it is given
    assert float(np.nansum(T) * 2 * h * (dx * 1e-3) ** 2) == pytest.approx(P, rel=1e-6)


def test_radiation_at_uniform_heat_matches_the_quartic_balance():
    """Uniform heat with eps = 1: q'' / 2 = h (T - Ta) + sigma (T^4 - Ta^4), solved here by bisection."""
    p = PL.uniform_plate(20, 20, 1.0, 0.05)
    P, h, ta = 2.0, 10.0, 70.0
    q = np.full(p.mask.shape, P / p.mask.size)
    sol = PL.solve(p, q, h, ta, emissivity=1.0)
    sigma = 5.670374419e-8                                   # CODATA 2018, typed here
    qpp = P / (20e-3 * 20e-3) / 2
    lo, hi = ta, ta + 500.0
    for _ in range(200):
        mid = (lo + hi) / 2
        f = h * (mid - ta) + sigma * ((mid + 273.15) ** 4 - (ta + 273.15) ** 4) - qpp
        lo, hi = (lo, mid) if f > 0 else (mid, hi)
    assert float(np.nanmean(sol["T"])) == pytest.approx(lo, abs=1e-3)
    assert sol["conv_out_w"] + sol["rad_out_w"] == pytest.approx(P, rel=1e-6)


def test_physical_constants():
    assert PL.SIGMA_SB == pytest.approx(5.670374419e-8, rel=1e-9)
    assert PL.LORENZ_L0 == pytest.approx(2.443e-8, rel=1e-3)
    # Wiedemann-Franz copper at 20 C from the stackup's 5.8e7 S/m
    assert PL.copper_k(5.8e7) == pytest.approx(2.443e-8 * 5.8e7 * 293.15, rel=1e-3)


def test_split_rules():
    pt = {"c_per_w": 6.9, "basis": "theta_jb"}
    assert PL.split({"package_term": pt, "theta_ja": {"c_per_w": 18.2}})["term"] == 6.9
    ja_only = PL.split({"package_term": None, "theta_ja": {"c_per_w": 20.0}})
    assert (ja_only["term"], ja_only["lower"]) == (20.0, 0.0)
    assert PL.split({"tj_equals_local_by_sheet": True, "package_term": None})["term"] == 0.0
    assert PL.split({"package_term": None, "theta_ja": None})["term"] is None


# ---- the board ---------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def board():
    inp = I.load()
    geom = G.read()
    stackup = yaml.safe_load((ROOT / "analysis" / "_shared" / "stackup.yaml").read_text())
    plate = PL.from_inputs(inp, geom, stackup)
    return inp, geom, stackup, plate, PL.run(inp, plate, geom.pads)


def test_outline_is_the_board_file_edge(board):
    _, geom, _, plate, _ = board
    xs, ys = [p[0] for p in geom.outline], [p[1] for p in geom.outline]
    # Edge.Cuts: x 94.0..197.96, y 66.8..114.49 mm, four rounded corners
    assert (min(xs), max(xs)) == pytest.approx((94.0, 197.96), abs=0.01)
    assert (min(ys), max(ys)) == pytest.approx((66.8, 114.494), abs=0.01)
    rect = (197.96 - 94.0) * (114.494 - 66.8)
    assert rect * 0.99 < G.polygon_area(geom.outline) < rect
    assert plate.area_m2 == pytest.approx(G.polygon_area(geom.outline) * 1e-6, rel=0.01)


def test_heat_balance_closes_and_matches_p_over_2ha(board):
    inp, _, _, plate, res = board
    for c in res["cases"]:
        assert c["conv_out_w"] + c["rad_out_w"] == pytest.approx(c["q_in_w"], rel=1e-5), c["key"]
        if c["radiation"] == "none":
            expect = c["q_in_w"] / (2 * c["h_w_m2k"] * plate.area_m2)
            assert c["mean_rise_k"] == pytest.approx(expect, rel=1e-6), c["key"]
    # all published dissipation is in the balance, from power.yaml only
    typ = sum(r["typ_w"] for r in inp["parts"].values() if r["typ_w"] is not None)
    mx = sum(r["max_w"] for r in inp["parts"].values() if r["max_w"] is not None)
    assert res["balance"]["typ"]["total_w"] == pytest.approx(typ, rel=1e-9)
    assert res["balance"]["max"]["total_w"] == pytest.approx(mx, rel=1e-9)
    assert set(res["balance"]["max"]["no_dissipation_refs"]) == {
        r for r, p in inp["parts"].items() if p["heat"] in ("flagged_no_row", "flagged_unknown")}


def test_every_part_has_a_local_temperature_or_a_reason(board):
    inp, _, _, _, res = board
    keys = {c["key"] for c in res["cases"]}
    assert len(keys) == 2 * 2 * 5 * 2
    for ref, r in inp["parts"].items():
        if ref in res["local"]:
            assert set(res["local"][ref]) == keys
        else:
            assert res["excluded"][ref], ref
            assert r["heat"] == "non_part" or not r["placed"]
    assert len(res["local"]) + len(res["excluded"]) == len(inp["parts"])


def test_cases_order_physically(board):
    _, _, _, _, res = board
    loc = res["local"]
    for ref, t in loc.items():
        for diss in ("typ", "max"):
            for amb in ("req_min", "typ", "req_max", "goal_min", "goal_max"):
                for rad in ("none", "black"):
                    still = t[PL.case_key("still", diss, amb, rad)]
                    vent = t[PL.case_key("vented", diss, amb, rad)]
                    assert vent <= still + 1e-6, ref
                for cool in ("still", "vented"):
                    # radiation can only cool; more dissipation can only heat
                    assert t[PL.case_key(cool, diss, amb, "black")] <= t[PL.case_key(cool, diss, amb, "none")] + 1e-6
                    assert t[PL.case_key(cool, "typ", amb, "none")] <= t[PL.case_key(cool, "max", amb, "none")] + 1e-9
            # every part is at or above the ambient
            assert t[PL.case_key("still", diss, "req_max", "none")] >= 70.0
    # convection only: the rise does not move with the ambient
    for ref in ("U30", "U14", "C1"):
        a = loc[ref][PL.case_key("still", "max", "req_max", "none")] - 70.0
        b = loc[ref][PL.case_key("still", "max", "goal_min", "none")] + 40.0
        assert a == pytest.approx(b, abs=1e-9)


def test_grid_is_fine_enough(board):
    """Halving the cell (1.0 mm to 0.5 mm) moves no headline part by more than 3 K at the worst case."""
    inp, geom, stackup, plate, res = board
    coarse = PL.from_inputs(inp, geom, stackup, dx_mm=1.0)
    cells = PL.footprint_cells(coarse, geom.pads, inp["parts"])
    q, _ = PL.heat_map(coarse, inp["parts"], cells, "max")
    loc = PL.local_temperatures(PL.solve(coarse, q, 10.0, 70.0), cells)
    k = PL.case_key("still", "max", "req_max", "none")
    for ref in ("U14", "U29", "U30", "U22", "U8", "U33"):
        assert loc[ref] == pytest.approx(res["local"][ref][k], abs=3.0), ref


def test_film_coefficient_needed_meets_the_limit_there(board):
    inp, geom, _, plate, _ = board
    pk = PK.build(inp)
    lims = [x for x in PL.limits_for_h(inp, pk, PK.TABLE) if x["ref"] in ("U30", "U22")]
    assert {x["ref"] for x in lims} == {"U30", "U22"}
    out = PL.h_needed(inp, plate, geom.pads, lims, 70.0, "max")
    u30 = out["U30"]
    assert u30["limit_c"] == 100.0 and u30["term_c_per_w"] == 6.9     # DS181 p3, UG475 p310 theta JB
    for ref, r in out.items():
        assert r["h_w_m2k"] is not None, r
        cells = PL.footprint_cells(plate, geom.pads, inp["parts"])
        q, _ = PL.heat_map(plate, inp["parts"], cells, "max")
        t = PL.local_temperatures(PL.solve(plate, q, r["h_w_m2k"], 70.0), cells)[ref]
        tj = t + r["p_w"] * r["term_c_per_w"]
        assert tj == pytest.approx(r["limit_c"], abs=1.5), ref
