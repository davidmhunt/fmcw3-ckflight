"""LAY-01: the board reader and the netlist comparison."""
from __future__ import annotations

import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402

MINI = '''(kicad_pcb (version 1) (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
 (setup (pad_to_mask_clearance 0.05) (tenting (front yes) (back no)))
 (net 0 "") (net 1 "A")
 (footprint "lib:R0402" (layer "F.Cu") (at 10 20 90)
  (property "Reference" "R1")
  (pad "1" smd rect (at 1 0) (size 0.5 0.4) (layers "F.Cu" "F.Mask") (net "A"))
  (pad "2" smd rect (at -1 0) (size 0.5 0.4) (layers "F.Cu" "F.Mask") (net "B")))
 (footprint "lib:OLD" (layer "B.Cu") (at 0 0)
  (property "Reference" "C1")
  (pad "1" smd rect (at 0 0) (size 1 1) (layers "B.Cu" "B.Mask") (net "A")))
 (footprint "lib:X" (layer "F.Cu") (at 0 0) (property "Reference" "R9"))
 (segment (start 0 0) (end 3 4) (width 0.2) (layer "F.Cu") (net "A"))
 (arc (start 1 0) (mid 0.7071067812 0.7071067812) (end 0 1) (width 0.2) (layer "F.Cu") (net "A"))
 (via (at 5 5) (size 0.5) (drill 0.3) (layers "F.Cu" "B.Cu") (net "A"))
 (gr_line (start 0 0) (end 2 0) (stroke (width 1) (type default)) (layer "F.Mask")))
'''


def _board(tmp_path):
    p = tmp_path / "mini.kicad_pcb"
    p.write_text(MINI)
    return EX.read_board(p)


def test_reader_counts_and_geometry(tmp_path):
    b = _board(tmp_path)
    assert set(b.footprints) == {"R1", "C1", "R9"}
    assert b.tracks[0].length == 5.0
    assert abs(b.tracks[1].length - math.pi / 2) < 1e-6          # quarter circle of radius 1
    # R1 sits at (10,20) rotated 90 deg: pad 1 at local (1,0) -> (10, 19) in KiCad's y-down frame
    pad1 = b.footprints["R1"].pads[0]
    assert (round(pad1.at[0], 6), round(pad1.at[1], 6)) == (10.0, 19.0)
    assert b.footprints["C1"].bottom


def test_mask_openings(tmp_path):
    b = _board(tmp_path)
    src = [(o.source, o.layer) for o in b.mask_openings]
    assert ("pad", "F.Mask") in src and ("pad", "B.Mask") in src
    # pad opening is the copper grown by the board's pad_to_mask_clearance
    o = next(o for o in b.mask_openings if o.source == "pad" and o.ref == "C1")
    assert abs((o.bbox[2] - o.bbox[0]) - 1.1) < 1e-9
    # back side is not tented: the via is open on B.Mask only
    vias = [o for o in b.mask_openings if o.source == "via"]
    assert [v.layer for v in vias] == ["B.Mask"]
    assert any(o.source == "shape" for o in b.mask_openings)


def test_compare_lists_no_geometry(tmp_path):
    b = _board(tmp_path)
    comps = {"R1": dict(fp="R0402"), "C1": dict(fp="C0402"), "R9": dict(fp="X"),
             "U7": dict(fp="QFN"), "R2": dict(fp="R0402")}
    nets = {"A": [("R1", "1"), ("C1", "1")], "Net-(R1-Pad2)": [("R1", "2")]}
    nl = NL.Netlist(comps, nets)
    res = {c.ref: c for c in EX.compare(b, nl)}
    assert res["U7"].status == "missing"
    assert res["C1"].status == "outdated_footprint"
    assert res["R1"].status == "net_differs"          # pad 2 is on "B", the netlist wants Net-(R1-Pad2)
    assert res["R9"].status == "pin_without_pad" or res["R9"].status == "ok"
    ng = EX.no_geometry(list(res.values()))
    assert {"U7", "C1", "R1", "R2"} <= set(ng)
    assert all(v.startswith("no geometry yet") for v in ng.values())


def test_extra_footprint_reported(tmp_path):
    b = _board(tmp_path)
    nl = NL.Netlist({"R1": dict(fp="R0402")}, {})
    res = {c.ref: c.status for c in EX.compare(b, nl)}
    assert res["C1"] == "extra_on_board" and res["R9"] == "extra_on_board"


def test_live_board_every_netlist_part_is_classified():
    nl = NL.read()
    b = EX.read_board()
    res = EX.compare(b, nl)
    refs = {c.ref for c in res if c.status != "extra_on_board"}
    assert refs == set(nl.comps)
    s = EX.summary(b, res)
    assert s["segments"] > 0 and s["vias"] > 0 and s["zones_filled"] > 0 and s["mask_openings"] > 0
    # a reported part always has a reason
    assert all(c.reason for c in res if c.status != "ok")
    # every track is on a copper layer of the board
    assert {t.layer for t in b.tracks} <= set(b.copper_layers)
