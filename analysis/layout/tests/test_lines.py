"""LAY-02: the line formulas, the fit to JLC's calculator, and the per-piece screen of the live board."""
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
from analysis.layout.models import lines as LN  # noqa: E402


# ------------------------------------------------------------------ formulas against published closed forms
def _wheeler_1977(w, h, er, t):
    """Wheeler 1977 as printed in docs/references/files/wikipedia-microstrip-1356129625.wikitext (lines 31-33);
    the article quotes an error under 2 %."""
    weff = w if t == 0 else w + t * (1 + 1 / er) / (2 * math.pi) * math.log(
        4 * math.e / math.sqrt((t / h) ** 2 + (1 / math.pi / (w / t + 1.1)) ** 2))
    a = 4 * h / weff
    b = (14 + 8 / er) / 11 * a
    return LN.ZF0 / (2 * math.pi * math.sqrt(2 * (1 + er))) * math.log(
        1 + a * (b + math.sqrt(b * b + math.pi ** 2 * (1 + 1 / er) / 2)))


@pytest.mark.parametrize("w", [0.10, 0.17, 0.25, 0.40, 0.80])
def test_microstrip_agrees_with_wheeler(w):
    """Zero-thickness strip: within 1 %. With JLC's 35 um copper on 99.4 um (t/h = 0.35, a thick strip) the two
    thickness corrections part by up to 3 % (Hammerstad-Jensen lower in width than Wheeler's)."""
    h, er = 0.0994, 4.1
    z0 = LN.microstrip(w, h, er, 0.0, freq=1e6).z0
    assert abs(z0 - _wheeler_1977(w, h, er, 0.0)) / z0 < 0.01
    z = LN.microstrip(w, h, er, 0.035, freq=1e6).z0
    assert abs(z - _wheeler_1977(w, h, er, 0.035)) / z < 0.03


def test_microstrip_trends():
    h, er, t = 0.0994, 4.1, 0.035
    a, b = LN.microstrip(0.17, h, er, t), LN.microstrip(0.40, h, er, t)
    assert a.z0 > b.z0 and 1 < a.er_eff < b.er_eff < er
    assert a.alpha_c_db_m > b.alpha_c_db_m > 0          # narrower strip, more conductor loss
    assert LN.microstrip(0.17, h, er, t, tand=0.02).alpha_d_db_m > 0 == LN.microstrip(0.17, h, er, t).alpha_d_db_m


def test_cpw_without_back_metal_is_the_textbook_line():
    """Thin strip, no plane, thick substrate: Z = ZF0 / (4 sqrt(er_eff)) K'(k)/K(k), er_eff = (er + 1)/2."""
    w, s, er = 0.2, 0.1, 4.1
    k = w / (w + 2 * s)
    z_text = LN.ZF0 / (4 * math.sqrt((er + 1) / 2)) / LN._kratio(k)
    z = LN.gcpw(w, s, 100.0, er, 0.0, freq=1e6, back_metal=False).z0
    assert abs(z - z_text) / z_text < 0.01


# ------------------------------------------------------------------ the fit to JLC's calculator
def test_fit_gives_back_every_jlc_width():
    cal = LN.calibration()
    J = LN.stackup()["jlc_calculator"]
    n = (len(J["single_ended_with_mask"]) + len(J["single_ended_without_mask"])
         + len(J["coplanar_with_mask"]["rows"]) + len(J["coplanar_without_mask"]))
    assert len(cal["rows"]) == n
    # the calculator steps widths by about 0.0071 mm; the fit stays inside one step and half an ohm
    assert all(abs(r["dw_mm"]) <= 0.0071 for r in cal["rows"])
    assert all(abs(r["dz_ohm"]) <= 0.5 for r in cal["rows"])
    assert {(r["type"], r["mask"]) for r in cal["rows"]} == {
        ("microstrip", "mask"), ("microstrip", "bare"), ("coplanar", "mask"), ("coplanar", "bare")}


def test_formula_and_jlc_differ_by_several_ohms():
    e = LN.calibration()["error"]
    assert e["microstrip"]["formula_minus_jlc_ohm"][1] > 4      # the formula has no mask
    assert e["coplanar"]["formula_minus_jlc_ohm"][1] > 8


def test_side_ground_and_mask_lower_the_jlc_reading():
    cal = LN.calibration()
    z_bare = LN._jlc_z(0.17, None, None, "bare", cal)
    z_mask = LN._jlc_z(0.17, None, None, "mask", cal)
    z_g20 = LN._jlc_z(0.17, 0.20, 0.20, "bare", cal)
    z_g15 = LN._jlc_z(0.17, 0.15, 0.15, "bare", cal)
    z_far = LN._jlc_z(0.17, 1.0, 1.0, "bare", cal)
    assert z_mask < z_bare and z_g15 < z_g20 < z_bare
    assert abs(z_far - z_bare) < 0.01
    # JLC printed: 0.1707 mm bare 50 ohm, 0.1684 mm masked 47 ohm, 0.1707 mm bare gap 0.20 49 ohm
    assert abs(LN._jlc_z(0.1707, None, None, "bare", cal) - 50) < 0.5
    assert abs(LN._jlc_z(0.1684, None, None, "mask", cal) - 47) < 0.5
    assert abs(LN._jlc_z(0.1707, 0.20, 0.20, "bare", cal) - 49) < 0.5


def test_dielectric_heights():
    h, er, t = LN.dielectric("F.Cu", "In1.Cu")
    assert (h, er, t) == (0.0994, 4.1, 0.035)
    h2, er2, _ = LN.dielectric("F.Cu", "In2.Cu")
    assert abs(h2 - (0.0994 + 0.0152 + 0.55)) < 1e-9 and 4.1 < er2 < 4.6
    assert LN.dielectric("B.Cu", "In4.Cu")[:2] == (0.0994, 4.1)


# ------------------------------------------------------------------ geometry helpers
def test_rays_and_inside():
    square = [[(0, 0), (2, 0), (2, 2), (0, 2)]]
    E = LN._edges(square)
    P = np.array([[1.0, 1.0], [3.0, 1.0]])
    assert list(LN._inside(P, E)) == [True, False]
    d = LN._ray_hits(np.array([[1.0, 1.0]]), np.array([[1.0, 0.0]]), E, 5.0)
    assert abs(d[0] - 1.0) < 1e-12
    d = LN._ray_hits(np.array([[3.0, 1.0]]), np.array([[1.0, 0.0]]), E, 5.0)
    assert math.isinf(d[0])


def test_mask_opening_shapes():
    line = EX.MaskOpening("F.Mask", "shape", None, None, (0, -0.4, 2, 0.4), geom=("line", (0, 0), (2, 0), 0.8))
    assert LN.in_opening(line, (1.0, 0.39)) and not LN.in_opening(line, (1.0, 0.41))
    assert LN.in_opening(line, (1.0, 0.45), grow=0.09)
    arc = EX.MaskOpening("F.Mask", "shape", None, None, (0, 0, 0, 0),
                         geom=("arc", (1, 0), (math.sqrt(0.5), math.sqrt(0.5)), (0, 1), 0.2))
    assert LN.in_opening(arc, (math.sqrt(0.5) * 1.05, math.sqrt(0.5) * 1.05))
    assert not LN.in_opening(arc, (-1.0, 0.0))
    pad = EX.MaskOpening("F.Mask", "pad", "R1", "A", (0, 0, 0, 0), geom=("pad", (0, 0), 90.0, (1.0, 0.4), "rect", 0.05))
    assert LN.in_opening(pad, (0.0, 0.5)) and not LN.in_opening(pad, (0.4, 0.0))


def test_arc_centreline_runs_start_to_end():
    t = EX.Track("arc", "F.Cu", "A", 0.17, (1.0, 0.0), (0.0, 1.0), (math.sqrt(0.5), math.sqrt(0.5)))
    pts, tans, ds = LN._centreline(t, 0.01)
    assert math.dist(pts[0], t.start) < 0.01 and math.dist(pts[-1], t.end) < 0.01
    assert abs(ds * len(pts) - t.length) < 1e-12
    t2 = EX.Track("arc", "F.Cu", "A", 0.17, (0.0, 1.0), (1.0, 0.0), (math.sqrt(0.5), math.sqrt(0.5)))
    pts2, _, _ = LN._centreline(t2, 0.01)
    assert math.dist(pts2[0], t2.start) < 0.01 and math.dist(pts2[-1], t2.end) < 0.01


# ------------------------------------------------------------------ the live board
@pytest.fixture(scope="module")
def res():
    return LN.analyse()


def test_rf_nets_found(res):
    nets = res["nets"]
    for n in ("/LO", "/RF1", "/RF2", "Net-(U15-Pad1)", "Net-(U14-RFOUT)", "Net-(U11-RF_IN)", "Net-(U16-RF_IN)",
              "Net-(U10-RFOUT)", "Net-(R11-Pad2)", "Net-(C11-Pad1)", "Net-(U29-RF1+)", "Net-(U29-LOIP)"):
        assert n in nets, n
    assert "GND" not in nets and "Net-(U9-VCC)" not in nets and "/mixer/5VF" not in nets
    assert nets["Net-(U29-RF1+)"]["target_ohm"] == 25 and nets["/RF1"]["target_ohm"] == 50


def test_pieces_add_up_to_routed_length(res):
    for net, s in res["nets"].items():
        assert s["routed_length_mm"] > 0
        assert abs(s["pieces_length_mm"] - s["routed_length_mm"]) < 1e-9 * max(1.0, s["routed_length_mm"]), net
        assert abs(sum(s["length_by_mask_mm"].values()) - s["routed_length_mm"]) < 1e-9 * max(1.0, s["routed_length_mm"])


def test_every_piece_has_both_readings(res):
    for r in res["rows"]:
        if r["layer"] in ("F.Cu", "B.Cu"):
            assert math.isfinite(r["z_formula"]) and math.isfinite(r["z_jlc"]), r
            lo, hi = r["z_jlc_band"]
            assert lo <= r["z_jlc"] <= hi
            assert r["verdict"] in ("Meets", "Marginal", "Gap", "Information")
        else:
            assert r["verdict"] == "Gap" and r["z_jlc"] is None


def test_uncertain_pieces_are_named(res):
    named = {(u["net"], u["track"], u["start"]) for u in res["uncertain"]}
    for r in res["rows"]:
        if r["mask"] == "uncertain" or not r["reference_certain"]:
            assert (r["net"], r["track"], r["start"]) in named


def test_r7_mask_openings_seen(res):
    """The /RF1 and /RF2 lines lie in drawn mask openings (R7): bare copper, about 50 ohm by JLC's reading."""
    for net in ("/RF1", "/RF2"):
        s = res["nets"][net]
        assert s["length_by_mask_mm"]["open"] > 0.8 * s["routed_length_mm"]
        line = [r for r in res["rows"] if r["net"] == net and r["mask"] == "open" and r["reference_certain"]]
        assert line and all(48 < r["z_jlc"] < 52 for r in line)


def test_board_file_stackup_is_a_mismatch(res):
    m = res["stackup_mismatch"]
    assert m["matches"] is False
    first = m["layers"][1]
    assert first["board_mm"] != first["jlc_mm"] or first["board_er"] != first["jlc_er"]
    assert all(r["z_board_file"] > 0 and r["z_jlc_stack"] > 0 for r in m["impact"])


def test_plane_voids_of_launches_and_vias_point_to_lay03(res):
    """Pieces over the plane void of an SMA launch or an RF via are named and handed to the EM runs."""
    void = [r for r in res["rows"] if not r["reference_certain"] and r["net"] in
            ("Net-(U15-Pad1)", "Net-(U11-RF_IN)", "Net-(U16-RF_IN)", "/LO")]
    assert void and all("LAY-03" in r["note"] for r in void)


def test_no_geometry_parts_are_named(res):
    """U12 sits on an outdated footprint (LAY-01): the nets on its pads say so."""
    assert "U12" in res["nets"]["Net-(C300-Pad1)"]["no_geometry"]
