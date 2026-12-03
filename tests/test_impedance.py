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
