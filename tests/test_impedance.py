"""rf-02: impedance analysis. Step 1: analysis/18_impedance/extract.py reads the board file and
measures each RF segment's width, length, same-layer ground gap, reference plane and stitching vias.

The synthetic board has hand-worked answers; the real boards are checked for completeness and
against an independent regex read of the same file."""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
A18 = ROOT / "analysis" / "18_impedance"
sys.path.insert(0, str(A18))
sys.path.insert(0, str(ROOT / "tools"))

import extract as ex  # noqa: E402

# A 3-copper-layer board: F.Cu, In1.Cu (reference), B.Cu. One track 0.2 mm wide from (0,0) to (10,0).
#   F.Cu GND pours: y from -3 to -0.5 (left of the direction of travel on the board image, y down)
#                   and y from 0.6 to 3 (right), so the gaps are 0.5-0.1 = 0.4 and 0.6-0.1 = 0.5 mm
#   In1.Cu GND plane with a void for x in 4.0 .. 4.5
#   GND vias: right side at x=2 and x=6 (1.0 mm off), left side at x=9 (1.5 mm off)
SYNTH = """(kicad_pcb (version 20260101)
 (layers (0 "F.Cu" signal) (4 "In1.Cu" signal) (2 "B.Cu" signal))
 (setup (stackup
   (layer "F.Cu" (type "copper") (thickness 0.0432))
   (layer "dielectric 1" (type "prepreg") (thickness 0.1107) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))
   (layer "In1.Cu" (type "copper") (thickness 0.0175))
   (layer "dielectric 2" (type "core") (thickness 1.0) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))
   (layer "B.Cu" (type "copper") (thickness 0.0432))))
 (segment (start 0 0) (end 10 0) (width 0.2) (layer "F.Cu") (net "RF") (uuid "a"))
 (via (at 2 1) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "GND") (uuid "v1"))
 (via (at 6 1) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "GND") (uuid "v2"))
 (via (at 9 -1.5) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net "GND") (uuid "v3"))
 (zone (net "GND") (layer "F.Cu") (uuid "z1")
   (filled_polygon (layer "F.Cu") (pts (xy -5 -3) (xy 15 -3) (xy 15 -0.5) (xy -5 -0.5))))
 (zone (net "GND") (layer "F.Cu") (uuid "z2")
   (filled_polygon (layer "F.Cu") (pts (xy -5 0.6) (xy 15 0.6) (xy 15 3) (xy -5 3))))
 (zone (net "GND") (layer "In1.Cu") (uuid "z3")
   (filled_polygon (layer "In1.Cu") (pts (xy -5 -3) (xy 4 -3) (xy 4 3) (xy -5 3)))
   (filled_polygon (layer "In1.Cu") (pts (xy 4.5 -3) (xy 15 -3) (xy 15 3) (xy 4.5 3))))
)
"""


@pytest.fixture(scope="module")
def synth(tmp_path_factory):
    p = tmp_path_factory.mktemp("pcb") / "synth.kicad_pcb"
    p.write_text(SYNTH)
    b = ex.Board(p)
    return b, b.segments[0]


def test_synthetic_gap_both_sides(synth):
    b, seg = synth
    g = ex.measure_gap(b, seg)
    assert g["left"]["min_mm"] == pytest.approx(0.4, abs=1e-3)
    assert g["right"]["min_mm"] == pytest.approx(0.5, abs=1e-3)
    assert g["left"]["share_with_ground"] == 1.0
    # the vias are 1.0 and 1.5 mm off the axis, further than the pours: the pour edge decides
    assert g["right"]["median_mm"] == pytest.approx(0.5, abs=1e-3)


def test_synthetic_reference_plane_void(synth):
    b, seg = synth
    (ref,) = ex.measure_reference(b, seg)
    assert ref["layer"] == "In1.Cu"
    assert ref["thickness_mm"] == pytest.approx(0.1107)
    assert ref["epsilon_r"] == 4.5
    assert not ref["unbroken"]
    (lo, hi), = ref["uncovered_mm"]
    # samples every 0.1 mm: the void 4.0..4.5 is found to within one sample
    assert lo == pytest.approx(4.0, abs=0.11) and hi == pytest.approx(4.5, abs=0.11)
    assert ref["gnd_cover"] == pytest.approx(1 - 0.5 / 10, abs=0.02)


def test_synthetic_stitching_vias(synth):
    b, seg = synth
    st = ex.stitching(b, [seg])
    assert st["length_mm"] == pytest.approx(10.0)
    assert st["right"]["count"] == 2
    assert st["right"]["nearest_lateral_mm"] == pytest.approx(1.0)
    # vias at t=2 and t=6 on a 10 mm run: spacings 2, 4, 4
    assert st["right"]["max_spacing_mm"] == pytest.approx(4.0)
    assert st["left"]["count"] == 1
    assert st["left"]["nearest_lateral_mm"] == pytest.approx(1.5)
    assert st["left"]["max_spacing_mm"] == pytest.approx(9.0)


def test_synthetic_track_not_on_pad(synth):
    b, seg = synth
    assert ex.on_pad(b, seg)["share"] == 0.0


def test_runs_join_only_collinear_touching_segments():
    s = lambda a, b: {"arc": False, "layer": "F.Cu", "width": 0.17, "pts": [a, b], "net": "x"}  # noqa: E731
    segs = [s((0, 0), (1, 0)), s((1, 0), (2, 0)), s((2, 0), (3, 1))]
    runs = ex.build_runs(segs)
    assert sorted(map(sorted, runs)) == [[0, 1], [2]]


def test_arc_length_of_quarter_circle():
    pts = ex._arc_points((1, 0), (math.sqrt(0.5), math.sqrt(0.5)), (0, 1))
    assert ex.polyline_length(pts) == pytest.approx(math.pi / 2, rel=2e-3)


# ---- the real boards ---------------------------------------------------------------------------

def _regex_segments(pcb: Path, net: str) -> list[tuple[str, float, float]]:
    """(layer, width, length) of every straight track of `net`, read without the s-expression parser."""
    text = pcb.read_text()
    pat = re.compile(r'\(segment\s+\(start ([-\d.]+) ([-\d.]+)\)\s+\(end ([-\d.]+) ([-\d.]+)\)\s+'
                     r'\(width ([\d.]+)\)\s+\(layer "([^"]+)"\)\s+\(net "' + re.escape(net) + r'"\)')
    return [(m[5], float(m[4]), math.hypot(float(m[2]) - float(m[0]), float(m[3]) - float(m[1])))
            for m in pat.findall(text)]


@pytest.fixture(scope="module")
def two_rx():
    return ex.extract("kicad")


@pytest.fixture(scope="module")
def one_rx():
    return ex.extract("kicad-1rx")


def _net(data, name):
    return next(n for n in data["nets"] if n["net"] == name)


def test_every_chain_net_up_to_the_mixer_is_listed(two_rx):
    names = {n["net"] for n in two_rx["nets"]}
    # TX: VCO to the SMA; LO; PLL feed; both receive paths; balun to mixer
    for must in ("Net-(U10-RFOUT)", "Net-(R11-Pad2)", "Net-(U12-RF-IN)", "Net-(U12-RF-OUT)",
                 "Net-(U14-RFIN)", "Net-(U14-RFOUT)", "Net-(U15-Pad1)", "Net-(U3-Pad2)", "/LO",
                 "Net-(U26-OUTP)", "Net-(U26-OUTN)", "Net-(U29-LOIP)", "Net-(U29-LOIN)",
                 "Net-(U1-RFINA)", "Net-(U11-RF_IN)", "Net-(U11-RF_OUT)", "Net-(U9-RFIN)",
                 "Net-(U9-RFOUT)", "/RF1", "Net-(U27-OUTP)", "Net-(U27-OUTN)",
                 "Net-(U29-RF2+)", "Net-(U29-RF2-)", "Net-(U16-RF_IN)", "Net-(U16-RF_OUT)",
                 "Net-(U13-RFIN)", "Net-(U13-RFOUT)", "/RF2", "Net-(U28-OUTP)", "Net-(U28-OUTN)",
                 "Net-(U29-RF1+)", "Net-(U29-RF1-)"):
        assert must in names, must
    # nothing past the mixer inputs
    assert not any(n.startswith("/mixer/IF") or n.startswith("/ADC") for n in names)
    assert all(n["status"] == "fitted" for n in two_rx["nets"])


@pytest.mark.parametrize("net", ["/LO", "/RF1", "/RF2", "Net-(U15-Pad1)", "Net-(U11-RF_IN)",
                                 "Net-(U26-OUTP)", "Net-(U29-RF2+)"])
def test_segments_match_an_independent_read_of_the_file(two_rx, net):
    want = sorted((l, w, round(n, 3)) for l, w, n in _regex_segments(ROOT / two_rx["board"], net))
    # straight tracks only: arcs are `(arc ...)` items the regex does not read
    got = sorted((s["layer"], s["width_mm"], s["length_mm"]) for s in _net(two_rx, net)["segments"]
                 if not s["arc"])
    assert len(want) > 0
    assert [(l, w) for l, w, _ in got] == [(l, w) for l, w, _ in want]
    assert [n for *_, n in got] == pytest.approx([n for *_, n in want], abs=2e-3)


def test_lo_runs_on_the_bottom_layer_over_in4(two_rx):
    lo = _net(two_rx, "/LO")
    layers = {s["layer"] for s in lo["segments"]}
    assert layers == {"F.Cu", "B.Cu"}
    # the layer change is two footprints named Via (F1, F2), through-hole pads on /LO
    assert {v["ref"] for v in lo["vias"] if v["kind"] == "through-hole pad"} >= {"F1", "F2"}
    for s in lo["segments"]:
        want = "In4.Cu" if s["layer"] == "B.Cu" else "In1.Cu"
        assert s["reference"][0]["layer"] == want
        assert s["reference"][0]["thickness_mm"] == pytest.approx(0.1107)


def test_rx1_path_is_a_17_mil_track_over_in1(two_rx):
    rf1 = _net(two_rx, "/RF1")
    assert {s["width_mm"] for s in rf1["segments"]} == {0.17}
    assert all(s["reference"][0]["layer"] == "In1.Cu" for s in rf1["segments"])
    # same-layer ground on both sides everywhere on this net
    assert all(s["gap"]["left"]["share_with_ground"] > 0.9 for s in rf1["segments"])


def test_sma_launch_track_lies_on_the_pad_over_a_void(two_rx):
    tx = _net(two_rx, "Net-(U15-Pad1)")
    long = max(tx["segments"], key=lambda s: s["length_mm"])
    assert long["on_own_pad"]["share"] > 0.9 and "U15.1" in long["on_own_pad"]["pads"]
    assert long["reference"][0]["gnd_cover"] < 0.1       # In1 is cleared under the launch


def test_board_nets_the_schematic_names_differently_are_found_by_their_pads(two_rx, one_rx):
    # U12 is still the old footprint in the board file (par-04 changed the schematic only), so the
    # schematic nets Net-(U12-RF-IN) and Net-(U12-RF-OUT) are Net-(R11-Pad1) and Net-(C300-Pad1)
    # there; both boards.
    for data in (two_rx, one_rx):
        n = _net(data, "Net-(U12-RF-IN)")
        assert n["board_net"] == "Net-(R11-Pad1)" and "not in step" in n["note"]
        assert n["segment_count"] > 0
        assert {(p["ref"], p["pad"]) for p in n["pads"]} >= {("U12", "2"), ("R11", "1")}
        o = _net(data, "Net-(U12-RF-OUT)")
        assert o["board_net"] == "Net-(C300-Pad1)" and o["segment_count"] > 0
    # a net whose name matches is not flagged
    assert _net(two_rx, "/RF1")["board_net"] == "/RF1" and _net(two_rx, "/RF1")["note"] == ""


def test_1rx_lists_receive_chain_2_as_not_fitted(one_rx):
    assert _net(one_rx, "/RF2")["status"] == "not fitted"
    assert _net(one_rx, "Net-(U16-RF_IN)")["status"] == "not fitted"
    assert _net(one_rx, "/RF1")["status"] == "fitted"
    assert _net(one_rx, "/LO")["status"] == "fitted"


def test_outputs_are_written_deterministically(two_rx, tmp_path):
    jp, cp = ex.write(two_rx, tmp_path)
    first = jp.read_bytes()
    ex.write(two_rx, tmp_path)
    assert jp.read_bytes() == first
    rows = cp.read_text().splitlines()
    assert rows[0].startswith("net,status,paths,layer,width_mm,length_mm")
    assert len(rows) > 100


# ---- step 4: impedance and loss per segment (impedance.py) ----------------------------------------

import csv  # noqa: E402
import json  # noqa: E402

import impedance as imp  # noqa: E402
import stackups  # noqa: E402
import zcalc  # noqa: E402

STACKS = imp.make_stacks()


def test_jlc_reading_reproduces_jlcs_own_50_ohm_rows():
    # the calibration offset makes zcalc agree with JLC's calculator at the rows it was calibrated on
    jlc = STACKS["jlc"]
    z_ms, m = imp.z_segment(0.1509, (None, None), jlc, calibrate=True)
    assert m == "microstrip" and z_ms == pytest.approx(50.0, abs=0.5)
    for gap, width in ((0.15, 0.1349), (0.20, 0.1420)):
        z, m = imp.z_segment(width, (gap, gap), jlc, calibrate=True)
        assert m == "coplanar" and z == pytest.approx(50.0, abs=0.5), (gap, z)
    # at 0.25 mm and wider JLC's coplanar width is its microstrip width within 0.002 mm: one model
    z, m = imp.z_segment(0.1494, (0.30, 0.30), jlc, calibrate=True)
    assert m == "microstrip" and z == pytest.approx(50.0, abs=0.7)


def test_todays_widths_on_the_jlc_stackup():
    jlc = STACKS["jlc"]
    assert imp.z_segment(0.17, (None, None), jlc, calibrate=True)[0] == pytest.approx(47.14, abs=0.1)
    assert imp.z_segment(0.15, (None, None), jlc, calibrate=True)[0] == pytest.approx(49.98, abs=0.1)
    # a 0.40 mm leg is 29 ohm, not the 25 ohm a leg of a 50 ohm balanced pair needs
    assert imp.z_segment(0.40, (None, None), jlc, calibrate=True)[0] == pytest.approx(28.86, abs=0.1)
    # the board file's KiCad-default stackup (Er 4.5, 0.1107 mm) reads the same 0.17 mm track higher
    zb = imp.z_segment(0.17, (None, None), STACKS["board"])[0]
    assert zb == pytest.approx(zcalc.microstrip(0.17, 0.1107, 4.5, 0.0432, 5.8e9, 0.02).z0, abs=1e-6)
    assert zb > 51


def test_height_to_each_plane_is_the_sum_of_the_dielectrics_and_voided_copper():
    h = STACKS["jlc"]["h_k"]
    assert h[1] == pytest.approx(0.0994)
    assert h[2] == pytest.approx(0.0994 + 0.0152 + 0.55)
    assert h[4] == pytest.approx(0.0994 + 0.0152 + 0.55 + 0.0152 + 0.1088 + 0.0152 + 0.55)
    assert STACKS["board"]["h_k"][1] == pytest.approx(0.1107)


def test_the_two_sides_are_averaged_and_coupled_gaps_use_the_coplanar_model():
    jlc = STACKS["jlc"]
    z_ms = imp.z_segment(0.17, (None, None), jlc, calibrate=True)[0]
    z_cp = imp.z_segment(0.17, (0.2, 0.2), jlc, calibrate=True)[0]
    z_mix, model = imp.z_segment(0.17, (0.2, None), jlc, calibrate=True)
    assert model == "coplanar+microstrip"
    assert z_mix == pytest.approx((z_ms + z_cp) / 2, abs=1e-9)
    assert z_cp < z_ms          # ground close beside the track lowers the impedance


def test_targets_per_net():
    assert imp.net_target("/RF1")[0] == 50.0
    for n in ("Net-(U26-OUTP)", "Net-(U27-OUTN)", "Net-(U28-OUTP)", "Net-(U29-LOIP)", "Net-(U29-RF1+)",
              "Net-(U29-RF2-)"):
        assert imp.net_target(n)[0] == 25.0, n
    assert imp.net_target("Net-(U12-RF-IN)")[0] == 50.0


def test_pad_extents_across_and_along_the_track():
    seg = {"start": [0, 0], "end": [5, 0]}
    pad = {"size_mm": [4.06, 1.52], "angle": 0.0}
    assert imp.pad_geometry(seg, pad) == {"across": 1.52, "along": 4.06}
    assert imp.pad_geometry(seg, {**pad, "angle": 90.0}) == {"across": 4.06, "along": 1.52}
    assert imp.pad_geometry({"start": [0, 0], "end": [0, 5]}, pad) == {"across": 4.06, "along": 1.52}


def test_stitching_spacing_against_a_twentieth_of_a_wavelength():
    run = {"left": {"count": 3, "max_spacing_mm": 1.0}, "right": {"count": 2, "max_spacing_mm": 2.0}}
    assert imp.stitch_check(run, 29.0)[2] == "over"       # 2.0 mm against 29 / 20 = 1.45 mm
    run["right"]["max_spacing_mm"] = 1.2
    assert imp.stitch_check(run, 29.0)[2] == "ok"
    run["right"] = {"count": 0, "max_spacing_mm": 0}
    assert imp.stitch_check(run, 29.0)[2] == "over"       # no via on one side at all
    assert imp.stitch_check(None, 29.0) == (None, None, "")


def test_a_segment_over_an_sma_pad_is_cut_at_the_pads_edge():
    pcs = [{"a": 0.0, "b": 2.23, "k": 4, "status": "void"}, {"a": 2.23, "b": 4.36, "k": 1, "status": "unbroken"}]
    out = imp.split_on_pad(pcs, [[0.0, 1.98], [4.163, 4.361]])
    assert [(p["a"], p["b"], p.get("on_pad")) for p in out] == [
        (0.0, 1.98, True), (1.98, 2.23, False), (2.23, 4.36, None)]


@pytest.fixture(scope="module")
def zboth():
    sims = {"launch": imp.load_json("sim_launch"), "via": imp.load_json("sim_via")}
    return {t: imp.analyse(t, STACKS, sims) for t in ("2rx", "1rx")}


def _rows(res, **kw):
    return [r for r in res["rows"] if all(r[k] == v for k, v in kw.items())]


@pytest.mark.parametrize("tag", ["2rx", "1rx"])
def test_every_segment_is_covered_by_its_pieces(zboth, tag):
    data = zboth[tag]["data"]
    for net in data["nets"]:
        rows = _rows(zboth[tag], net=net["net"])
        for i, s in enumerate(net["segments"]):
            got = sum(r["length_mm"] for r in rows if r["seg"] == i)
            assert got == pytest.approx(s["length_mm"], abs=0.02 * max(1, len(rows))), (net["net"], i)


def test_a_plain_017_mm_track_reads_47_ohm_and_passes(zboth):
    plain = [r for r in _rows(zboth["2rx"], kind="track", width_mm=0.17, ref_status="unbroken", status="fitted")
             if r["model"] == "microstrip" and r["target_ohm"] == 50.0]
    # (the 0.17 mm stubs at the U28 pads sit on a 25 ohm balanced net and are flagged there)
    assert len(plain) > 30
    bad = [(r["net"], r["seg"], r["z_jlc_ohm"]) for r in plain
           if not (46.9 <= r["z_jlc_ohm"] <= 47.3 and r["in_tolerance"])]
    assert not bad, bad
    # the same tracks on the board file's KiCad-default stackup would read about 52 ohm
    assert all(r["z_board_file_ohm"] > 51 for r in plain)


def test_balanced_legs_040_mm_read_29_ohm_and_are_flagged_against_25(zboth):
    legs = [r for r in _rows(zboth["2rx"], kind="track", width_mm=0.4, status="fitted")
            if r["target_ohm"] == 25.0 and r["length_mm"] > 0.05]      # (a 0.001 mm piece at a pad has no gap)
    assert len(legs) > 40
    assert all(28.0 <= r["z_jlc_ohm"] <= 29.2 and not r["in_tolerance"] and r["flag"] for r in legs)
    assert all(r["dev_pct"] > 10 for r in legs)


def test_the_three_sma_launch_pads_are_read_as_pads_over_l5(zboth):
    for tag, nets in (("2rx", ("Net-(U15-Pad1)", "Net-(U11-RF_IN)", "Net-(U16-RF_IN)")),
                      ("1rx", ("Net-(U15-Pad1)", "Net-(U11-RF_IN)"))):
        for n in nets:
            # the longest piece is the pad; a 0.05 mm stub of a second segment may lie on it too
            r = max(_rows(zboth[tag], net=n, kind="pad (SMA launch)"), key=lambda r: r["length_mm"])
            assert r["width_eff_mm"] == pytest.approx(1.52) and r["reference"].startswith("In4.Cu")
            assert r["flag"] and r["z_jlc_ohm"] == pytest.approx(65.5, abs=0.5)
            assert 1.9 < r["length_mm"] < 2.1


def test_via_regions_are_not_judged_by_a_formula(zboth):
    for tag in ("2rx", "1rx"):
        vr = _rows(zboth[tag], kind="via region")
        assert len(vr) == 6 and {r["net"] for r in vr} == {"/LO"}
        assert all(r["z_jlc_ohm"] is None and not r["flag"] and "via simulation" in r["note"] for r in vr)


def test_lo_neck_into_u26_is_023_mm_and_reads_40_ohm(zboth):
    (r,) = [r for r in _rows(zboth["2rx"], net="/LO", kind="track", width_mm=0.23) if r["length_mm"] > 0.4]
    assert r["z_jlc_ohm"] == pytest.approx(40.4, abs=0.2) and r["flag"] and r["dev_pct"] < -15


def test_loss_and_wavelength_follow_zcalc(zboth):
    jlc = STACKS["jlc"]
    r = max(_rows(zboth["2rx"], net="/LO", layer="B.Cu", ref_status="unbroken"), key=lambda r: r["length_mm"])
    assert r["width_mm"] == 0.17 and r["model"] == "microstrip"
    ln = zcalc.microstrip(0.17, jlc["h"], jlc["er"], jlc["t"], 5.8e9, jlc["tand"])
    assert r["loss_jlc_db"] == pytest.approx(ln.alpha_db_m * r["length_mm"] * 1e-3, abs=1e-4)
    assert r["lambda_g_mm"] == pytest.approx(zcalc.C0 / (5.8e9 * math.sqrt(ln.er_eff)) * 1e3, abs=0.01)
    assert r["lambda_fraction"] == pytest.approx(r["length_mm"] / r["lambda_g_mm"], abs=1e-4)
    # 0.1 to 0.2 dB per 6 mm of 17 mil track at 5.8 GHz, and the board-file stackup differs by under 15 percent
    assert 0.1 < r["loss_jlc_db"] < 0.4
    assert r["loss_board_file_db"] == pytest.approx(r["loss_jlc_db"], rel=0.3)


def test_pending_layout_segments_are_labelled_on_the_boards_they_apply_to(zboth):
    for tag in ("2rx", "1rx"):
        for n in ("Net-(U12-RF-IN)", "Net-(U12-RF-OUT)"):
            assert all("U12 MC1630" in r["layout_label"] for r in _rows(zboth[tag], net=n))
    one, two = zboth["1rx"], zboth["2rx"]
    for u in ("U26", "U27"):
        for leg in ("OUTP", "OUTN"):
            assert all(f"pair at {u}" in r["layout_label"] for r in _rows(one, net=f"Net-({u}-{leg})"))
            assert not any(r["layout_label"] for r in _rows(two, net=f"Net-({u}-{leg})"))
    # the 50 ohm input track into pad 1 of the 1-RX balun is labelled, on the 2-RX board it is not
    inp = [r for r in _rows(one, net="/RF1") if "U27.1" in r["note"]]
    assert inp and all("input track into pad 1" in r["layout_label"] for r in inp)
    assert not any(r["layout_label"] for r in two["rows"] if r["net"] in ("/RF1", "/RF2", "/LO"))
    # par-15's A2 flexible placement moves C1004 and C225 only (par-15 log): no RF segment is labelled for it
    assert not any("A2" in r["layout_label"] for r in one["rows"] + two["rows"])


def test_receive_chain_2_rows_on_the_1rx_board_are_not_fitted_and_never_flagged(zboth):
    nf = [r for r in zboth["1rx"]["rows"] if r["status"] != "fitted"]
    assert nf and {r["net"] for r in nf} >= {"/RF2", "Net-(U16-RF_IN)", "Net-(U28-OUTP)", "Net-(U29-RF1+)"}
    assert not any(r["flag"] for r in nf)
    assert all(r["status"] == "fitted" for r in zboth["2rx"]["rows"])


def test_pad_necks_of_u12_are_wide_pads_on_a_narrow_track(zboth):
    necks = {n["pad"]: n for n in zboth["2rx"]["necks"] if n["net"].startswith("Net-(U12")}
    assert set(necks) == {"R11.1", "U12.2", "U12.1", "C300.1"}
    for n in necks.values():
        assert n["pad_across_mm"] > 2.5 * n["track_width_mm"] and n["z_pad_section_ohm"] < 0.5 * n["z_track_ohm"]
        assert n["excess_c_ff"] > 50 and n["s11_db_estimate"] > -25     # a shunt C that is not negligible
    assert necks["U12.2"]["s11_db_estimate"] > necks["R11.1"]["s11_db_estimate"]   # the old three-pad footprint


def test_committed_tables_equal_a_fresh_run(zboth):
    for tag in ("2rx", "1rx"):
        committed = list(csv.DictReader(open(A18 / "data" / f"impedance_{tag}.csv")))
        fresh = zboth[tag]["rows"]
        assert len(committed) == len(fresh)
        for c, f in zip(committed, fresh):
            assert (c["net"], c["seg"], c["part"]) == (f["net"], str(f["seg"]), str(f["part"]))
            assert (c["z_jlc_ohm"] or None) == (None if f["z_jlc_ohm"] is None else str(f["z_jlc_ohm"]))
            assert c["flag"] == str(f["flag"])


def test_summary_states_the_recommendation_and_the_checks():
    s = json.loads((A18 / "data" / "impedance_summary.json").read_text())
    rec = s["recommendation"]
    assert "JLC06161H-3313" in rec["stackup"]
    assert rec["jlc_widths_50_ohm_mm"]["microstrip"] == 0.1509
    assert rec["track_017_reads_ohm"] == pytest.approx(47.14, abs=0.1)
    assert rec["balanced_leg_25_ohm_width_mm"]["gap_0.25_or_more_microstrip"] == pytest.approx(0.494, abs=0.01)
    assert rec["minicircuits_test_board"]["same_geometry_on_jlc_3313_ohm"] < 40     # not for our stack
    ch = s["checks"]
    assert set(ch) >= {"balun_to_mixer_legs", "balun_input_track_pad1", "u12", "u12_necks", "lo_layer_change",
                       "sma_launch"}
    assert ch["balun_to_mixer_legs"]["1rx"]["U28"] == {}            # not fitted on the 1-RX board
    assert ch["balun_to_mixer_legs"]["2rx"]["U26"]["z_length_weighted"] == pytest.approx(28.9, abs=0.2)
    assert s["boards"]["2rx"]["not_fitted_nets"] == []
    assert len(s["boards"]["1rx"]["not_fitted_nets"]) == 9      # receive chain 2: /RF2, U13, U16, U28, U29 RF1


# ---- step 4: the openEMS runs (sim_geometry.py, sim_common.py, sim_launch.py, sim_via.py) -------------

import shutil  # noqa: E402
import subprocess  # noqa: E402

import sim_common as sc  # noqa: E402


def _sim_json(name):
    return json.loads((A18 / "data" / f"{name}.json").read_text())


def test_sim_common_stackup_is_the_jlc_stackup_of_stackups_yaml():
    lay = stackups.load()["jlc06161h_3313"]["layers"]
    diel = [(l["thickness"], l["er"]) for l in lay if l["kind"] in ("prepreg", "core")]
    assert [(t, e) for _, t, e in sc.JLC_DIELECTRICS] == diel
    assert len(diel) == 5


def test_sim_plane_with_a_hole_is_built_from_strips_around_it():
    class M:
        boxes = []

        def AddBox(self, a, b, priority=0):
            self.boxes.append((a, b))

    m = M()
    sc.rect_plane_with_holes(m, 1.0, (0, 10, 0, 6), [(4, 6, 2, 4)])
    area = sum((b[0] - a[0]) * (b[1] - a[1]) for a, b in m.boxes)
    assert area == pytest.approx(10 * 6 - 2 * 2)
    assert all(a[2] == b[2] == 1.0 for a, b in m.boxes)
    m.boxes = []
    sc.rect_plane_with_holes(m, 0.0, (0, 10, 0, 6), [])
    assert m.boxes == [([0, 0, 0.0], [10, 6, 0.0])]


def test_sim_mesh_lines_closer_than_the_tolerance_are_dropped_in_priority_order():
    # 0.13 is 0.025 from 0.105 and stays; 0.135 is 0.005 from 0.13 and goes; a 0.115 would go (0.01 from 0.105)
    assert sc.merge_lines([[0.105, 0.075], [0.13, 0.0], [0.135, 0.115]], tol=0.02) == [0.0, 0.075, 0.105, 0.13]


def test_geometry_of_the_launch_and_the_vias_from_the_board_files():
    g = _sim_json("sim_geometry")
    for tag in ("2rx", "1rx"):
        L = g["boards"][tag]["sma_launch_U15"]
        assert L["pad"]["size"] == [4.06, 1.52]
        assert len(L["ground_vias"]) == 12
        assert sorted(p["centre"][1] for p in L["ground_pads"] if p["layer"] == "F.Cu") == [-2.54, 2.54]
        # voids on L2, L3, L4, none on L5; they start 0.19 mm before the pad's left edge and are 2.6 mm across
        assert L["voids"]["L5"] is None
        for layer in ("L2", "L3", "L4"):
            v = L["voids"][layer]
            assert v["x"][0] == pytest.approx(-2.225, abs=0.06) and v["x"][1] > 2.0
            assert v["y"][1] - v["y"][0] == pytest.approx(2.6, abs=0.15)
        for ref in ("F1", "F2"):
            v = g["boards"][tag]["lo_vias"][ref]
            assert v["drill"] == 0.26 and v["pad_diameter"] == 0.55
            assert v["antipad_radius"] == {"L2": 0.45, "L3": 0.55, "L4": 0.5, "L5": 0.45}
            # the footprint carries two return pads 0.75 mm to each side
            assert sorted(abs(p["at"][0]) for p in v["return_pads"]) == [0.75, 0.75]
    # both boards equal, and the P1 and P2 launches equal U15's
    assert all(all(d.values()) for d in g["boards_match"]["lo_vias"].values())
    assert all(g["boards_match"]["sma_launch_U15"].values())
    assert all(all(d.values()) for tag in g["launches_equal"].values() for d in tag.values())


def test_launch_sim_pad_over_the_void_is_a_50_ohm_class_line_and_the_void_matters():
    d = _sim_json("sim_launch")
    a, n, c = (d[k]["summary"] for k in ("as_built", "no_void", "as_built_coarse"))
    # the pad over the void is close to the line it joins; without the void it would be a 10 ohm line
    assert a["z_port1_ohm"] == pytest.approx(55.1, abs=4)         # zcalc: zero-thickness 0.17 mm on 0.0994 mm
    assert 54 < a["z_port2_ohm"] < 59
    assert a["s11_db_at_5p8GHz"] < -22 and a["s11_db_band_worst"] < -22
    assert n["z_port2_ohm"] == pytest.approx(zcalc.microstrip(1.52, 0.0994, 4.1, 0, 5.8e9, 0).z0, abs=0.7)
    assert n["s11_db_at_5p8GHz"] > -5 and n["s21_db_at_5p8GHz"] < -2
    # the formula for the pad over L5 reads higher than the simulation: the ground pads beside it lower it
    assert 56.5 < zcalc.microstrip(1.52, 1.3082, 4.5, 0, 5.8e9, 0).z0 and a["z_port2_ohm"] < 60
    # energy balance (lossless): the power left is the numerical error
    assert abs(a["power_left_pct_at_5p8GHz"]) < 1.5 and abs(n["power_left_pct_at_5p8GHz"]) < 1.5
    # mesh sensitivity: a 0.18 mm mesh instead of 0.12 mm moves S11 by under 0.5 dB and the impedance by under 1 ohm
    assert abs(c["s11_db_at_5p8GHz"] - a["s11_db_at_5p8GHz"]) < 0.5
    assert abs(c["z_port2_ohm"] - a["z_port2_ohm"]) < 1.0
    # the curves cover 1 to 10 GHz
    assert d["as_built"]["curves"]["f_hz"][0] == 1e9 and d["as_built"]["curves"]["f_hz"][-1] == 10e9


def test_via_sims_the_layer_change_adds_little_to_the_width_step_and_return_pads_help():
    v = _sim_json("sim_via")
    s = {k: v[k]["summary"] for k in ("F1", "F2", "F1_no_return_pads", "F1_coarse")}
    z05 = zcalc.microstrip(0.17, 0.0994, 4.1, 0, 5.8e9, 0).z0
    for k in s:
        assert s[k]["z_port1_ohm"] == pytest.approx(z05, abs=2.5), k            # the 0.17 mm B.Cu track
        assert abs(s[k]["power_left_pct_at_5p8GHz"]) < 1.5, k                    # lossless: numerical error only
    # F2: 0.17 mm on both layers, no width step: the via alone reflects less than -40 dB, loses under 0.02 dB
    assert s["F2"]["s11_db_at_5p8GHz"] < -40 and s["F2"]["s21_db_at_5p8GHz"] > -0.02
    # F1: B.Cu 0.17 mm to F.Cu 0.23 mm. The width step alone is -20 dB; the via with its return pads is within 1 dB of it
    f1 = s["F1"]
    assert f1["s11_step_only_db"] == pytest.approx(-20.3, abs=0.5)
    assert abs(f1["s11_db_at_5p8GHz"] - f1["s11_step_only_db"]) < 1.0
    assert f1["s21_db_at_5p8GHz"] > -0.1 and f1["s11_db_band_worst"] < -19
    # without the footprint's two return pads (only the ground vias 1.1 mm and more away) it is worse than the step
    nr = s["F1_no_return_pads"]
    assert nr["s11_db_at_5p8GHz"] - nr["s11_step_only_db"] > 1.0
    assert nr["s11_db_at_5p8GHz"] > f1["s11_db_at_5p8GHz"] + 1.5 and nr["s21_db_at_5p8GHz"] < f1["s21_db_at_5p8GHz"]
    # mesh sensitivity: the 0.23 mm track's port impedance moves with the mesh (it is two cells wide), so compare
    # what the via adds to the step: unchanged to 0.5 dB between 0.12 mm and 0.18 mm
    c = s["F1_coarse"]
    assert abs((c["s11_db_at_5p8GHz"] - c["s11_step_only_db"]) - (f1["s11_db_at_5p8GHz"] - f1["s11_step_only_db"])) < 0.5
    assert abs(c["z_port2_ohm"] - f1["z_port2_ohm"]) < 3.0
    # the geometry of the cases is the measured one
    info = v["F1"]["setup"]
    assert info["antipad_radius_mm"] == {"L2": 0.45, "L3": 0.55, "L4": 0.5, "L5": 0.45}
    assert len(info["ground_barrels_xy_r"]) == 8 and len(v["F1_no_return_pads"]["setup"]["ground_barrels_xy_r"]) == 6
    assert info["track_b_mm"] == [0.17, 1] and info["track_f_mm"] == [0.23, 1]       # F1: both tracks leave toward +y
    assert v["F2"]["setup"]["track_b_mm"] == [0.17, -1] and v["F2"]["setup"]["track_f_mm"] == [0.17, 1]


def test_impedance_table_carries_the_simulated_launch_impedance(zboth):
    d = _sim_json("sim_launch")
    r = max(_rows(zboth["2rx"], net="Net-(U15-Pad1)", kind="pad (SMA launch)"), key=lambda r: r["length_mm"])
    assert r["z_sim_ohm"] == pytest.approx(d["as_built"]["summary"]["z_port2_ohm"], abs=0.05)
    assert "openEMS" in r["note"] and "S11" in r["note"]


def _docker_sim_image():
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "image", "inspect", "fmcw3-sim"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _docker_sim_image(), reason="the fmcw3-sim image is absent")
def test_launch_run_is_reproduced_in_the_sim_image():
    import os
    out = ROOT / "runs" / "rf-02" / "test_launch.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["docker", "run", "--rm", "-u", f"{os.getuid()}:{os.getgid()}", "-v", f"{ROOT}:/work", "-w", "/work",
           "fmcw3-sim", "python3", "analysis/18_impedance/sim_launch.py", "--variant", "as_built",
           "--out", "runs/rf-02/test_launch.json", "--work", "runs/rf-02/test_launch_work"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
        assert r.returncode == 0, (r.stdout + r.stderr)[-2000:]
        fresh = json.loads(out.read_text())["as_built"]["summary"]
    finally:
        out.unlink(missing_ok=True)
        shutil.rmtree(ROOT / "runs" / "rf-02" / "test_launch_work", ignore_errors=True)
    kept = _sim_json("sim_launch")["as_built"]["summary"]
    assert fresh["s11_db_at_5p8GHz"] == pytest.approx(kept["s11_db_at_5p8GHz"], abs=0.3)
    assert fresh["z_port2_ohm"] == pytest.approx(kept["z_port2_ohm"], abs=0.3)
