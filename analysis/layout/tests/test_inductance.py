"""LAY-04: the inductive network solver, its building blocks, and the 12 V net of the live board."""
from __future__ import annotations

import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import inductance as IND  # noqa: E402


def _solve(n, edges, a, b):
    ei = np.array([e[0] for e in edges])
    ej = np.array([e[1] for e in edges])
    el = np.array([e[2] for e in edges], float)
    return IND.solve_pair(n, ei, ej, el, a, b)


# ------------------------------------------------------------------ the solver against closed forms
def test_series_and_parallel():
    assert _solve(3, [(0, 1, 2.0), (1, 2, 3.0)], 0, 2) == pytest.approx(5.0, rel=1e-8)
    assert _solve(2, [(0, 1, 2.0), (0, 1, 2.0)], 0, 1) == pytest.approx(1.0, rel=1e-8)
    assert _solve(2, [(0, 1, 6.0), (0, 1, 3.0)], 0, 1) == pytest.approx(2.0, rel=1e-8)


def test_balanced_bridge_ignores_the_middle_link():
    e = [(0, 1, 1.0), (0, 2, 2.0), (1, 3, 2.0), (2, 3, 4.0), (1, 2, 7.0)]
    # 1/2 = 2/4: the bridge is balanced, so the middle link carries nothing: (1+2) || (2+4) = 2
    assert _solve(4, e, 0, 3) == pytest.approx(3.0 * 6.0 / 9.0, rel=1e-7)


def test_dangling_branch_does_not_count():
    assert _solve(4, [(0, 1, 2.0), (1, 2, 5.0), (1, 3, 9.0)], 0, 2) == pytest.approx(7.0, rel=1e-8)


def test_shortest_path():
    ei, ej, d = np.array([0, 1, 0]), np.array([1, 2, 2]), np.array([1.0, 1.0, 5.0])
    assert IND.shortest_mm(3, ei, ej, d, 0, 2) == 2.0
    assert IND.shortest_mm(4, ei, ej, d, 0, 3) == math.inf


# ------------------------------------------------------------------ the building blocks
def test_sheet_and_via_and_strip():
    assert IND.sheet_l(0.0994) == pytest.approx(0.12491, rel=1e-3)     # mu0 h, nH per square
    assert IND.via_l(1.5, 0.25) == pytest.approx(0.2 * 1.5 * (math.log(24.0) + 1.0), rel=1e-12)
    # a wide strip tends to the plane-pair value mu0 h / w, from below (fringing widens it)
    h = 0.0994
    wide = IND.strip_l_per_mm(5.0, h)
    assert 0.80 < wide / (IND.sheet_l(h) / 5.0) < 1.0
    # and a narrow one is far below mu0 h / w (the 0.2 mm track reads about 0.3 nH/mm, not 0.62)
    assert IND.strip_l_per_mm(0.2, h) < IND.sheet_l(h) / 0.2
    assert IND.strip_l_per_mm(0.2, h) > IND.strip_l_per_mm(0.5, h) > IND.strip_l_per_mm(2.0, h)


def test_inside_polygon_with_a_notch():
    poly = [(0, 0), (4, 0), (4, 4), (2, 4), (2, 2), (0, 2)]            # an L: the corner (0..2, 2..4) is out
    X, Y = np.array([1.0, 1.0, 3.0, 5.0, 3.0]), np.array([1.0, 3.0, 3.0, 1.0, 1.0])
    assert IND.inside([poly], X, Y).tolist() == [True, False, True, False, True]


def test_raster_strip_is_n_over_m_squares():
    poly = [(0.0, 0.0), (8.0, 0.0), (8.0, 2.0), (0.0, 2.0)]
    x0, y0, mask = IND.raster([poly], 1.0)
    assert mask.sum() == 16                                              # 8 columns by 2 rows of 1 mm cells
    ids = np.arange(mask.size).reshape(mask.shape)
    ids = np.where(mask, ids, -1)
    edges = [(int(a), int(b), 1.0) for a, b in IND.grid_links(mask, ids)]
    cols = np.nonzero(mask.any(axis=0))[0]
    left = [int(ids[i, cols[0]]) for i in range(mask.shape[0]) if mask[i, cols[0]]]
    right = [int(ids[i, cols[-1]]) for i in range(mask.shape[0]) if mask[i, cols[-1]]]
    n = mask.size
    tie = [(left[0], k, 1e-6) for k in left[1:]] + [(right[0], k, 1e-6) for k in right[1:]]
    nrow = len(left)
    # n_cols - 1 links in series, nrow rows in parallel
    expect = (len(cols) - 1) / nrow
    assert _solve(n, edges + tie, left[0], right[0]) == pytest.approx(expect, rel=1e-3)


# ------------------------------------------------------------------ the live board (coarse mesh, JLC stack)
@pytest.fixture(scope="module")
def coarse():
    return IND.solve_variant(IND.CELL_COARSE, "jlc")


def test_terminals_and_pairs(coarse):
    p = coarse["pairs"]
    assert set(p) == {f"{a}-{b}" for a, b in dict.fromkeys(IND.SECTIONS + IND.TO_U21)}
    assert all(v["l_nh"] > 0 and math.isfinite(v["path_mm"]) for v in p.values())


def test_effective_inductance_is_a_metric(coarse):
    p = coarse["pairs"]
    sections = sum(p[f"{a}-{b}"]["l_nh"] for a, b in IND.SECTIONS)
    assert p["IN-U21"]["l_nh"] <= sections * 1.001                         # triangle inequality
    assert p["U17-U21"]["l_nh"] <= p["U17-U18"]["l_nh"] + p["U18-U19"]["l_nh"] + p["U19-U21"]["l_nh"]
    for v in p.values():                                                    # the path is never shorter than the straight line
        assert v["path_mm"] > 1.0


def test_the_vias_are_in_the_answer(coarse):
    # a through via of this board alone reads about 1.3 nH; every pair crosses at least one layer change
    assert coarse["stats"]["vias"] > 10
    assert coarse["sum_by_kind_nh"]["via"] > coarse["sum_by_kind_nh"]["strip"]


def test_a_thicker_dielectric_raises_the_sheet_inductance():
    nom = IND.solve_variant(IND.CELL_COARSE, "jlc")["pairs"]["IN-U21"]["l_nh"]
    brd = IND.solve_variant(IND.CELL_COARSE, "board")["pairs"]["IN-U21"]["l_nh"]
    assert brd > nom                                                         # 0.1107 mm against 0.0994 mm


def test_u21_has_no_geometry_yet():
    from analysis.layout.models import extract as EX
    from analysis._shared import netlist as NL
    nog = EX.no_geometry(EX.compare(EX.read_board(), NL.read()))
    assert "U21" in nog and "SOT-23-5" in nog["U21"]
