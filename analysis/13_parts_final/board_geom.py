"""Dump the geometry of a KiCad board to JSON, read headless (par-13 figures).

usage: python3 board_geom.py BOARD.kicad_pcb OUT.json

Needs the pcbnew module, so it runs under the system Python that ships with KiCad (native, and in
the fmcw3-tools image), not under uv. figures.py calls it as a subprocess and draws from the JSON.
Read only: the board is loaded, never saved.

JSON: {"board": path, "outline": [[x, y], ...] (mm, the largest outline), "footprints": [
  {"ref", "value", "fpid", "x", "y", "rot", "bottom", "dnp", "pads": [[x0, y0, x1, y1], ...],
   "pad_numbers": [...] (same order as pads), "courtyard": [x0, y0, x1, y1] or null}]}
"""
import json
import sys

import pcbnew

mm = pcbnew.ToMM


def bbox(k):
    return [mm(k.GetLeft()), mm(k.GetTop()), mm(k.GetRight()), mm(k.GetBottom())]


def main(src, out):
    b = pcbnew.LoadBoard(src)
    poly = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(poly, True)
    best = []
    for i in range(poly.OutlineCount()):
        o = poly.Outline(i)
        pts = [[mm(o.CPoint(j).x), mm(o.CPoint(j).y)] for j in range(o.PointCount())]
        if len(pts) > len(best):
            best = pts
    fps = []
    for fp in b.GetFootprints():
        bottom = fp.IsFlipped()
        cy = None
        try:
            fp.BuildCourtyardCaches()
            c = fp.GetCourtyard(pcbnew.B_CrtYd if bottom else pcbnew.F_CrtYd)
            if c.OutlineCount():
                cy = bbox(c.BBox())
        except Exception:  # noqa: BLE001  (older bindings: no courtyard cache)
            cy = None
        try:
            dnp = bool(fp.IsDNP())
        except AttributeError:
            dnp = False
        fps.append({
            "ref": fp.GetReference(), "value": fp.GetValue(), "fpid": str(fp.GetFPID().GetUniStringLibId()),
            "x": mm(fp.GetPosition().x), "y": mm(fp.GetPosition().y),
            "rot": fp.GetOrientation().AsDegrees(), "bottom": bottom, "dnp": dnp,
            "pads": [bbox(p.GetBoundingBox()) for p in fp.Pads()],
            "pad_numbers": [p.GetNumber() for p in fp.Pads()], "courtyard": cy,
        })
    with open(out, "w") as fh:
        json.dump({"board": src, "outline": best, "footprints": fps}, fh)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
