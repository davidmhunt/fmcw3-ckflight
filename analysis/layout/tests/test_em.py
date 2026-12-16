"""LAY-03: the EM set-up of the SMA launches and RF vias (geometry from the live board, ports, mesh pair) and the
stored results the domain build reads. Nothing here runs the simulator: the runs are stored in sim/em/."""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402
from analysis.layout.sim import common as C  # noqa: E402
from analysis.layout.sim import rf_via as RV  # noqa: E402
from analysis.layout.sim import sma_launch as SL  # noqa: E402


# ------------------------------------------------------------------ raster helpers on known shapes
def test_scanfill_square_and_hole():
    xs = np.arange(0.025, 2.0, 0.05)
    ys = np.arange(0.025, 2.0, 0.05)
    sq = [(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5)]
    m = C._scanfill([sq], xs, ys)
    assert m.sum() == 20 * 20
    # a keyhole-fractured ring (KiCad's filled polygons have no holes, only cuts) leaves the middle empty
    ring = [(0, 0), (2, 0), (2, 2), (0, 2), (0, 1.0), (0.5, 1.0), (0.5, 1.5), (1.5, 1.5), (1.5, 0.5),
            (0.5, 0.5), (0.5, 1.0), (0, 1.0)]
    m = C._scanfill([ring], xs, ys)
    assert not m[20, 20] and m[2, 2] and m[38, 38]
    assert abs(m.sum() * 0.0025 - 3.0) < 0.05


def test_rects_cover_the_mask_exactly():
    rng = np.random.default_rng(1)
    mask = rng.random((30, 24)) > 0.6
    win = (-0.75, 0.75, -0.6, 0.6)
    back = np.zeros_like(mask)
    for u0, u1, v0, v1 in C.rects(mask, win):
        i0, i1 = round((u0 - win[0]) / C.RASTER), round((u1 - win[0]) / C.RASTER)
        k0, k1 = round((v0 - win[2]) / C.RASTER), round((v1 - win[2]) / C.RASTER)
        assert not back[i0:i1, k0:k1].any()          # no overlap
        back[i0:i1, k0:k1] = True
    assert (back == mask).all()


def test_stack_sheets_and_slabs():
    st = C.stack()
    z = st["sheets"]
    assert z["F.Cu"] == pytest.approx(-0.035) and z["B.Cu"] < z["In4.Cu"] < z["In1.Cu"] < z["F.Cu"]
    assert [s["er"] for s in st["slabs"]] == [4.1, 4.6, 4.16, 4.6, 4.1]
    # the F.Cu sheet to the In1 sheet: the 3313 prepreg plus half of L2's copper
    assert z["F.Cu"] - z["In1.Cu"] == pytest.approx(0.0994 + 0.0152 / 2, abs=1e-4)


# ------------------------------------------------------------------ the structures on the live board
@pytest.fixture(scope="module")
def board():
    return EX.read_board()


@pytest.fixture(scope="module")
def launches(board):
    return SL.structures(board)


@pytest.fixture(scope="module")
def rfvias(board):
    return RV.structures(board)


def test_every_sma_launch_and_rf_via_is_covered(board, launches, rfvias):
    assert sorted(m for g in launches for m in g["members"]) == ["P1", "P2", "U15"]
    assert sorted(m for g in rfvias for m in g["members"]) == ["F1", "F2"]
    # every board via on an RF net would be a structure too; today there are none
    assert all(not m.startswith("via") for g in rfvias for m in g["members"])


def test_launch_geometry(launches):
    for g in launches:
        for ref, info in g["infos"].items():
            assert info["pad_mm"] == [4.06, 1.52]
            assert info["frame"]["u_axis"] == "+x"
            # the planes are cut under the pad on In1 to In3; In4 is the pad's reference
            for ly in ("In1.Cu", "In2.Cu", "In3.Cu"):
                assert info["voids"][ly] is not None and info["voids"][ly]["u_start_mm"] < -2.03
            assert info["voids"]["In4.Cu"] is None
        pl = g["geometry"]["port_lines"]
        assert pl["feed"] == {"width": 0.17, "ref_layer": "In1.Cu"}
        assert pl["pad"] == {"width": 1.52, "ref_layer": "In4.Cu"}


def test_via_geometry(rfvias):
    for g in rfvias:
        info = next(iter(g["infos"].values()))
        assert info["drill_mm"] == 0.26 and info["pad_mm"] == 0.55
        assert {t["layer"] for t in info["tracks"]} == {"F.Cu", "B.Cu"}
        refs = {p["layer"]: p["ref_layer"] for p in g["geometry"]["ports"]}
        assert refs == {"F.Cu": "In1.Cu", "B.Cu": "In4.Cu"}
        # the planes clear the via: an antipad larger than its pad on every layer
        assert all(r is not None and r > 0.275 for r in info["antipad_radius_mm"].values())
        assert len(g["geometry"]["signal"]["discs"]) == 6       # pads kept on the inner layers
        # each inner plane's antipad is cut as the exact circle of its fill
        holes = {h["layer"]: h["r"] for h in g["geometry"]["holes"]}
        assert holes == {ly: info["antipad_radius_mm"][ly] for ly in ("In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu")}


@pytest.mark.parametrize("mod", [SL, RV])
def test_params_deterministic_and_mesh_pair(mod):
    a, b = mod.plan(), mod.plan()
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    by = {}
    for j in a:
        if "portcheck" in j["name"]:
            continue
        by.setdefault(tuple(j["members"]), {})[j["mesh"]] = j["params"]
    # one plain-line check for every distinct port line of the structures
    levels = getattr(mod, "LEVELS", C.LEVELS_DEFAULT)
    lines = {C.port_line_key(p) for pair in by.values() for p in pair[levels[0]]["ports"]}
    assert {j["members"][0] for j in a if "portcheck" in j["name"]} == lines
    # the port checks run on the mesh of the answer
    assert {j["mesh"] for j in a if "portcheck" in j["name"]} == {levels[0]}
    for pair in by.values():
        assert set(pair) == set(levels)
        f, c = pair[levels[0]], pair[levels[1]]
        # one geometry, two meshes: the coarse one coarser in every respect
        assert f["geometry"] == c["geometry"] and f["ports"] == c["ports"] and f["stack"] == c["stack"]
        assert c["mesh"]["detail_mm"] > f["mesh"]["detail_mm"]
        assert c["mesh"]["cap_mm"] > f["mesh"]["cap_mm"]
        assert c["mesh"]["prepreg_cells"] < f["mesh"]["prepreg_cells"]
        assert c["mesh"]["core_cells"] < f["mesh"]["core_cells"]
        # ports sit outside the window and clear of the absorbing layer (8 cells at the cap)
        for p in (f, c):
            U0, U1, V0, V1 = p["domain"][:4]
            for port in p["ports"]:
                lo, hi = (U0, U1) if port["axis"] == "u" else (V0, V1)
                edge = min(abs(port["start"] - lo), abs(port["start"] - hi))
                assert edge > 8 * p["mesh"]["axis_cap_mm"]


def test_connector_body_is_stated_not_modelled():
    assert any("connector body" in n and "not modelled" in n for n in SL.results()["model"])


# ------------------------------------------------------------------ stored results
@pytest.mark.parametrize("mod", [SL, RV])
def test_stored_runs_match_the_board_and_have_settled(mod):
    """Every distinct structure has a stored fine and coarse run for the board as it is, and the coarse run
    agrees with the fine one (the mesh check); a structure without one would carry a flag, never a pass."""
    res = mod.results()
    for s in res["structures"]:
        assert s["runs"]["fine"] and s["runs"]["coarse"], s.get("flag")
        assert s["mesh_check"]["settled"], (s["rep"], s["mesh_check"])
        assert s["mesh_check"]["view"] == res["view"]
        # lossless model: what S11 and S21 leave is radiation and cavity leakage; it may fall below 0 only by
        # the amplitude error the plain-line checks show for the same port lines, plus 0.5 %
        slack = 0.5 + sum(max(0.0, -res["port_checks"][k]["power_left_own_pct_at_spot"]) for k in s["port_lines"])
        # a passive, reciprocal structure: S21 and S12 agree (the two driven runs) within 0.1 dB, plus twice each
        # port's amplitude error from its plain-line check (a port reading its waves g dB high raises S21 by g
        # and lowers S12 by g)
        recip = 0.1 + 2 * sum(abs(res["port_checks"][k]["s21_own_db_at_spot"]) for k in s["port_lines"])
        for which in ("fine", "coarse"):
            sm = s["runs"][which]["summary"]
            assert sm["power_left_own_pct_at_spot"] > -slack, (s["rep"], which, sm, slack)
            assert sm["reciprocity_db_at_spot"] < recip, (s["rep"], which, sm, recip)
        assert s["runs"]["fine"]["cells_total"] > s["runs"]["coarse"]["cells_total"]
        assert "flag" not in s, s.get("flag")


@pytest.mark.parametrize("mod", [SL, RV])
def test_port_checks(mod):
    """The plain line between two ports set up as in the structure runs: no reflection to speak of, and |S21|
    within 0.15 dB of a lossless line (the port's own amplitude error, which bounds the power balance)."""
    for key, s in mod.results()["port_checks"].items():
        assert s is not None, key
        assert s["s11_own_db_band_worst"] < -40, (key, s)
        assert abs(s["s21_own_db_at_spot"]) < 0.15, (key, s)


def test_renormalise_round_trip():
    """Renormalising to new references and back returns the matrix; a matched line renormalised to 50 ohm
    from 60 ohm shows the step's textbook reflection."""
    S = np.array([[[0.1 + 0.05j, 0.9 - 0.2j], [0.9 - 0.2j, -0.05 + 0.1j]]])
    z1, z2 = np.array([[52.0, 61.0]]), np.array([[50.0, 50.0]])
    back = C.renormalise(C.renormalise(S, z1, z2), z2, z1)
    assert np.allclose(back, S)
    thru = np.array([[[0.0, 1.0], [1.0, 0.0]]], complex)
    s = C.renormalise(thru, np.array([[60.0, 60.0]]), np.array([[50.0, 50.0]]))
    # a lossless 60 ohm line of zero length between 50 ohm references: S11 = 0 (it is no line at all)
    assert abs(s[0, 0, 0]) < 1e-12
    one = C.renormalise(thru, np.array([[60.0, 60.0]]), np.array([[50.0, 60.0]]))
    assert abs(abs(one[0, 0, 0]) - 10 / 110) < 1e-12
