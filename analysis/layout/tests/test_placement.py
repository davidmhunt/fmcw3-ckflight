"""LAY-08: switch-node size, distance to RF and IF copper, and breaks in the ground plane under the lines."""
from __future__ import annotations

import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402
from analysis.layout.models import placement as PL  # noqa: E402


def _edges(*rows):
    return np.asarray(rows, float)


def test_min_gap_parallel_strips_removes_the_widths():
    a = _edges((0, 0, 10, 0, 0.1))
    b = _edges((0, 1, 10, 1, 0.2))
    g, at = PL.min_gap(a, b)
    assert g == pytest.approx(1.0 - 0.1 - 0.2)
    assert at is not None


def test_min_gap_crossing_edges_is_zero_and_far_apart_is_exact():
    assert PL.min_gap(_edges((0, 0, 4, 4, 0)), _edges((0, 4, 4, 0, 0)))[0] == 0.0
    # end to end: closest approach is between the two end points, 3-4-5
    assert PL.min_gap(_edges((0, 0, 1, 0, 0)), _edges((4, 4, 5, 4, 0)))[0] == pytest.approx(math.hypot(3, 4))


def test_min_gap_with_nothing_is_far():
    assert PL.min_gap(np.zeros((0, 5)), _edges((0, 0, 1, 1, 0)))[0] == PL.GAP_FAR_MM


def test_inside_fill_respects_a_hole_joined_by_a_slit():
    outer = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 5), (4, 5), (4, 4), (6, 4), (6, 6), (4, 6), (4, 5), (0, 5)]
    pts = np.array([[1, 1], [5, 5], [8, 8], [11, 5]], float)
    got = PL._inside_fill([outer], pts)
    assert got.tolist() == [True, False, True, False]


@pytest.fixture(scope="module")
def board():
    return EX.read_board()


def test_if_chain_has_the_mixer_pins_and_the_adc_inputs_and_no_rail(board):
    nets = PL.if_nets(board)
    for n in ("/mixer/IF1+", "/mixer/IF1-", "/mixer/IF2+", "/mixer/IF2-", "Net-(U8-AINA+)", "/ADC1+"):
        assert n in nets
    assert "GND" not in nets and "/mixer/5VF" not in nets
    assert not any(n.startswith("/power") for n in nets)


def test_switch_nodes_are_the_three_bucks_and_never_smaller_than_their_two_pads(board):
    rows = PL.switch_nodes()
    assert [r["ref"] for r in rows] == list(PL.BUCKS)
    for r in rows:
        assert r["net"] == f"Net-({r['ref']}-SW)"
        assert r["area_mm2"] >= r["minimum_area_mm2"] > 0
        assert r["verdict"] == "no_limit"
        for which in ("RF", "IF"):
            g = r["gaps"][which]
            # same-layer gap can never be smaller than the plan-view gap over any layer pair
            assert g["nearest_plan"]["plan_mm"] <= g["nearest_same_layer"]["same_layer_mm"] + 1e-9
            assert g["nearest_plan"]["plan_mm"] > 0
    assert sorted(r["rank_by_area"] for r in rows) == [1, 2, 3]


def test_a_switch_gap_matches_a_brute_force_point_search(board):
    sw = PL.Copper(board, "Net-(U19-SW)")
    tg = PL._targets("RF")["Net-(U10-RFOUT)"]
    g = PL.gap_between(sw, tg)["same_layer_mm"]

    def pts(c):
        out = []
        for e in c.edges["F.Cu"]:
            n = max(2, int(math.hypot(e[2] - e[0], e[3] - e[1]) / 0.05) + 1)
            out += [(e[0] + t * (e[2] - e[0]), e[1] + t * (e[3] - e[1])) for t in np.linspace(0, 1, n)]
        return np.array(out)

    A, B = pts(sw), pts(tg)
    brute = float(np.sqrt(((A[:, None, :] - B[None, :, :]) ** 2).sum(-1)).min())
    assert g == pytest.approx(brute, abs=0.06)


def test_ground_rows_add_up_and_every_break_is_judged():
    g = PL.ground()
    for r in g["rows"]:
        assert r["ok_mm"] + r["partial_mm"] + r["void_mm"] == pytest.approx(r["length_mm"])
    for b in g["breaks"]:
        assert b["length_mm"] >= PL.MIN_BREAK_MM
        assert (b["verdict"] == "explained") == bool(b["explained"])
    assert len(g["flagged"]) == sum(1 for b in g["breaks"] if b["verdict"] == "flag")
    # every net of the RF list is screened
    assert {r["net"] for r in g["rows"] if r["kind"] == "RF"} == set(g["rf_nets"])
