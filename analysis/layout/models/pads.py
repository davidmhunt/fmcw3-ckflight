"""LAY-07: exposed-pad vias and land pattern of every part that has an exposed pad, each against its datasheet page.

Inputs
  - the board file through `extract.read_board()`, read-only: pad geometry (copper pads of the footprint), through-hole
    pads of the exposed-pad number (thermal vias drawn in the footprint) and the board's own vias that lie inside the
    exposed pad's copper box;
  - `extract.compare()`: a part that is "no geometry yet" is listed with its reason and not measured.

Measured on each footprint (mm, board frame, pad rotation applied)
  pad_len, pad_wid  the most common signal pad, long and short side (a pad with copper on F.Cu or B.Cu; the paste-only
                    pads of the footprint are not copper);
  pitch             the smallest centre-to-centre distance between two signal pads;
  outer_span        tip to tip of the signal pads, the larger of the two directions;
  row_pitch         outer_span less pad_len: centre to centre of two opposite pad rows;
  ep_long, ep_short the copper box of the exposed-pad copper pieces, long and short side;
  ep_clear          the smallest copper gap between the exposed pad and a signal pad;
  via_count         thermal vias in the exposed pad: through-hole pads of the footprint with the exposed-pad number plus
                    board vias inside the pad's box; via_drill the most common drill; via_pitch the smallest centre
                    distance between two of them.

Each datasheet row (`LAND`) has a rule:
  eq    the board should equal the drawing's value within `tol`; outside it the row is `differs` (smaller or larger);
  ge    at least the value (package pad, or a count the sheet asks for); below it the row is `flag`;
  le    at most the value; above it `flag`;
  range between two values, as `ge` and `le`;
  info  the datasheet gives no PCB rule for it (or defers to a document that is not held); the measured value and the
        package's own dimension are reported and nothing is judged: `no_limit`.
`differs` is not a defect call: a recommended land pattern is a drawing, a deviation is for the user to judge. `flag`
is a stated floor or ceiling that the footprint is on the wrong side of.

Not measured: solder-mask opening and paste aperture of the exposed pad, via fill or plug, the footprint's courtyard.
Parts on the board with a large grounded pad and no entry in `LAND` are listed in `uncovered` so none is silently left out.

Run `./run uv run python analysis/layout/models/pads.py` for the table.
"""
from __future__ import annotations

import collections
import functools
import math
import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402

S_ADF = "adi-adf4158-datasheet"
S_LTC = "adi-ltc2292-datasheet"
S_TRF = "ti-trf37a73-datasheet"
S_HMC = "adi-hmc431lp4-datasheet"
S_SKY = "skyworks-sky65404-datasheet"
S_QPA = "qorvo-qpa9501-datasheet"
S_ADL = "adi-adl5802-datasheet"
S_W25 = "winbond-w25q128jv-datasheet"
S_LD = "st-ld39200-datasheet"
S_TPS = "ti-tps7a49-datasheet"

SIZE_TOL = 0.10        # mm, land pad and exposed pad dimensions
WID_TOL = 0.05         # mm, pad width
PITCH_TOL = 0.03       # mm


def R(item, rule, value, page, says, tol=None, src=None, hi=None):
    return {"item": item, "rule": rule, "value": value, "hi": hi, "tol": tol, "page": page, "says": says, "src": src}


def _pad_rules(src, pg, length, width, pitch, outer=None, row=None, ep=None, ep_page=None, ep_says="", ep_rule="eq"):
    out = [R("pad_len", "eq", length, pg, f"land pad length {length:g} mm", SIZE_TOL, src),
           R("pad_wid", "eq", width, pg, f"land pad width {width:g} mm", WID_TOL, src),
           R("pitch", "eq", pitch, pg, f"pitch {pitch:g} mm", PITCH_TOL, src)]
    if outer:
        out.append(R("outer_span", "eq", outer, pg, f"outer span of the land pattern {outer:g} mm", SIZE_TOL, src))
    if row:
        out.append(R("row_pitch", "eq", row, pg, f"row to row {row:g} mm, pad centre to pad centre", SIZE_TOL, src))
    if ep:
        out.append(R("ep_long", ep_rule, max(ep), ep_page or pg, ep_says or f"exposed-pad land {ep[0]:g} x {ep[1]:g} mm",
                     SIZE_TOL, src))
        out.append(R("ep_short", ep_rule, min(ep), ep_page or pg, ep_says or f"exposed-pad land {ep[0]:g} x {ep[1]:g} mm",
                     SIZE_TOL, src))
    return out


# ref -> {"ep": exposed-pad number, "src": datasheet id, "rules": [...]}.  Pages are 1-indexed PDF pages.
LAND: dict[str, dict[str, Any]] = {
    "U1": {"ep": "PAD", "src": S_ADF, "rules": [
        R("pad_len", "eq", 0.50, 33, "'PCB Design Guidelines for the chip scale package': the PCB pad is 0.1 mm longer than the "
          "package land (package land length 0.40 nominal, 0.30 to 0.50, p35)", SIZE_TOL),
        R("pad_wid", "eq", 0.30, 33, "the PCB pad is 0.05 mm wider than the package land (0.25 nominal, 0.18 to 0.30, p35)", WID_TOL),
        R("pitch", "eq", 0.50, 35, "package pitch 0.50 BSC", PITCH_TOL),
        R("ep_long", "ge", 2.50, 33, "thermal pad on the PCB at least as large as the package's exposed pad (2.50 SQ nominal, "
          "2.45 to 2.65, p35)"),
        R("ep_short", "ge", 2.50, 33, "thermal pad on the PCB at least as large as the package's exposed pad (2.50 SQ nominal, "
          "2.45 to 2.65, p35)"),
        R("ep_clear", "ge", 0.25, 33, "clearance of at least 0.25 mm between the thermal pad and the inner edges of the pad pattern"),
        R("via_pitch", "eq", 1.2, 33, "thermal vias on a 1.2 mm pitch grid", 0.1),
        R("via_drill", "range", 0.30, 33, "via diameter between 0.3 mm and 0.33 mm, barrel plated to plug the via (read as the "
          "finished hole)", hi=0.33),
    ]},
    "U8": {"ep": "65", "src": S_LTC, "rules": _pad_rules(
        S_LTC, 23, 0.70, 0.25, 0.50, outer=9.50, ep=(7.15, 7.15)) + [
        R("via_count", "info", None, 19, "Heat Transfer: solder the exposed pad to a large grounded pad; no via count, size or pitch is given"),
    ]},
    "U9": {"ep": "9", "src": S_TRF, "rules": _pad_rules(S_TRF, 19, 0.50, 0.25, 0.50, row=1.9, ep=(1.6, 0.9)) + [
        R("via_count", "eq", 2, 19, "land pattern example: two vias in the thermal pad", 0.5),
        R("via_drill", "eq", 0.20, 19, "land pattern example: vias of diameter 0.2 mm (typical)", 0.06),
    ]},
    "U13": {"ep": "9", "src": S_TRF, "rules": _pad_rules(S_TRF, 19, 0.50, 0.25, 0.50, row=1.9, ep=(1.6, 0.9)) + [
        R("via_count", "eq", 2, 19, "land pattern example: two vias in the thermal pad", 0.5),
        R("via_drill", "eq", 0.20, 19, "land pattern example: vias of diameter 0.2 mm (typical)", 0.06),
    ]},
    "U10": {"ep": "PAD", "src": S_HMC, "rules": [
        R("pad_len", "info", None, 3, "package leads 0.44 to 0.56 mm long, 0.18 to 0.30 wide; note 7: refer to the Hittite application "
          "note for the suggested land pattern, which is not held in datasheets/"),
        R("ep_long", "info", None, 3, "package exposed paddle 2.65 to 2.95 mm square; no PCB land rule on the sheet"),
        R("via_count", "info", None, 5, "evaluation board text: a sufficient number of via holes should connect the top and bottom "
          "ground planes; no number"),
    ]},
    "U14": {"ep": "21", "src": S_QPA, "rules": _pad_rules(
        S_QPA, 7, 0.70, 0.25, 0.50, outer=4.40, ep=(2.70, 2.70)) + [
        R("via_count", "ge", 25, 7, "PCB mounting pattern: 25 vias (25X) in the exposed pad; note 3: via holes are required under the "
          "backside paddle"),
        R("via_pitch", "eq", 0.508, 7, "PCB mounting pattern: vias on a 0.508 mm grid (read from the drawing)", 0.1),
        R("via_drill", "eq", 0.25, 7, "note 3: 0.35 mm drill bit, final plated through diameter 0.25 mm", 0.03),
    ]},
    "U29": {"ep": "25", "src": S_ADL, "rules": [
        R("ep_long", "info", None, 30, "package exposed pad 2.50 mm SQ (2.45 to 2.65); the sheet gives no PCB land pattern"),
        R("via_count", "info", None, 30, "no thermal-via recommendation on the sheet; EPAD must be soldered to ground (p6)"),
    ]},
    "U22": {"ep": "9", "src": S_LD, "rules": _pad_rules(S_LD, 21, 0.60, 0.38, 0.80, outer=4.10, ep=(3.24, 2.30)) + [
        R("via_count", "info", None, 21, "recommended footprint shows no thermal vias")]},
    "U23": {"ep": "9", "src": S_LD, "rules": _pad_rules(S_LD, 21, 0.60, 0.38, 0.80, outer=4.10, ep=(3.24, 2.30)) + [
        R("via_count", "info", None, 21, "recommended footprint shows no thermal vias")]},
    "U24": {"ep": "9", "src": S_LD, "rules": _pad_rules(S_LD, 21, 0.60, 0.38, 0.80, outer=4.10, ep=(3.24, 2.30)) + [
        R("via_count", "info", None, 21, "recommended footprint shows no thermal vias")]},
    "U25": {"ep": "7", "src": S_LD, "rules": _pad_rules(S_LD, 17, 0.50, 0.45, 0.95, outer=3.10, ep=(2.50, 1.75)) + [
        R("via_count", "info", None, 17, "recommended footprint shows no thermal vias")]},
    "U40": {"ep": "9", "src": S_W25, "rules": [
        R("pitch", "eq", 1.27, 70, "package pitch e = 1.27 BSC", PITCH_TOL),
        R("ep_long", "eq", 4.30, 70, "package exposed pad E2 = 4.30 mm nominal (4.25 to 4.35); the sheet gives no PCB land "
          "pattern, so the package pad is the reference and a deviation is `differs`, not a failure", SIZE_TOL),
        R("ep_short", "eq", 3.40, 70, "package exposed pad D2 = 3.40 mm nominal (3.35 to 3.45), as above", SIZE_TOL),
        R("via_count", "le", 0, 70, "note: avoid placement of exposed PCB vias under the pad (the pad is not connected to any internal "
          "signal and may be left floating or tied to GND)"),
    ]},
    "U11": {"ep": "PAD", "src": S_SKY, "rules": [
        R("pitch", "eq", 0.50, 6, "Figure 11: 0.50 pitch", PITCH_TOL),
        R("ep_long", "eq", 1.20, 6, "Figure 11: the centre pad is 0.70 x 1.20 mm (a reading of the drawing's labels)", 0.15),
        R("ep_short", "eq", 0.70, 6, "Figure 11: the centre pad is 0.70 x 1.20 mm (a reading of the drawing's labels)", 0.10),
        R("via_count", "info", None, 6, "the footprint drawing shows no vias"),
    ]},
    "U16": {"ep": "PAD", "src": S_SKY, "rules": [
        R("pitch", "eq", 0.50, 6, "Figure 11: 0.50 pitch", PITCH_TOL),
        R("ep_long", "eq", 1.20, 6, "Figure 11: the centre pad is 0.70 x 1.20 mm (a reading of the drawing's labels)", 0.15),
        R("ep_short", "eq", 0.70, 6, "Figure 11: the centre pad is 0.70 x 1.20 mm (a reading of the drawing's labels)", 0.10),
        R("via_count", "info", None, 6, "the footprint drawing shows no vias"),
    ]},
}
# parts whose netlist footprint has an exposed pad but whose board footprint is not it: reported through compare()
NO_ENTRY_NOTE = {
    "U21": "TPS7A4901 HVSSOP-8 with exposed pad (ti-tps7a49-datasheet, land pattern p30): the board carries a SOT-23-5 footprint",
}


# ---------------------------------------------------------------- measurement
def _has_cu(p: EX.Pad) -> bool:
    return any(l.endswith("Cu") for l in p.layers)


def _box(pads) -> tuple[float, float, float, float]:
    return (min(p.bbox[0] for p in pads), min(p.bbox[1] for p in pads),
            max(p.bbox[2] for p in pads), max(p.bbox[3] for p in pads))


def _gap(a, b) -> float:
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return math.hypot(dx, dy)


def _min_nn(points: list[tuple[float, float]]) -> float | None:
    best = None
    for i, a in enumerate(points):
        for b in points[i + 1:]:
            d = math.dist(a, b)
            if d > 1e-6 and (best is None or d < best):
                best = d
    return best


def measure(board: EX.Board, ref: str, ep_number: str) -> dict[str, Any]:
    fp = board.footprints[ref]
    cu = [p for p in fp.pads if _has_cu(p) and p.number]
    ep_smd = [p for p in cu if p.number == ep_number and p.kind == "smd"]
    ep_all = [p for p in fp.pads if p.number == ep_number]
    sig = [p for p in cu if p.number != ep_number and p.kind == "smd"]
    out: dict[str, Any] = {"signal_pads": len(sig), "ep_pieces": len(ep_smd)}
    if sig:
        sizes = collections.Counter((round(max(p.size), 3), round(min(p.size), 3)) for p in sig)
        (ln, wd), _ = sizes.most_common(1)[0]
        out["pad_len"], out["pad_wid"] = ln, wd
        out["pitch"] = _min_nn([p.at for p in sig])
        bb = _box(sig)
        out["outer_span"] = max(bb[2] - bb[0], bb[3] - bb[1])
        out["row_pitch"] = out["outer_span"] - ln
    if ep_smd:
        eb = _box(ep_smd)
        dims = sorted([eb[2] - eb[0], eb[3] - eb[1]], reverse=True)
        out["ep_long"], out["ep_short"] = dims
        out["ep_box"] = eb
        if sig:
            out["ep_clear"] = min(_gap(eb, p.bbox) for p in sig)
        vias = [(p.at, p.drill, max(p.size), "pad") for p in ep_all if p.kind == "thru_hole"]
        seen = {(round(a[0][0], 3), round(a[0][1], 3)) for a in vias}
        for v in board.vias:
            if eb[0] <= v.at[0] <= eb[2] and eb[1] <= v.at[1] <= eb[3]:
                key = (round(v.at[0], 3), round(v.at[1], 3))
                if key not in seen:
                    vias.append((v.at, v.drill, v.size, "board"))
                    seen.add(key)
        out["via_count"] = len(vias)
        out["via_from_footprint"] = sum(1 for v in vias if v[3] == "pad")
        out["via_from_board"] = sum(1 for v in vias if v[3] == "board")
        if vias:
            out["via_drill"] = collections.Counter(round(v[1], 3) for v in vias).most_common(1)[0][0]
            out["via_size"] = collections.Counter(round(v[2], 3) for v in vias).most_common(1)[0][0]
            out["via_pitch"] = _min_nn([v[0] for v in vias]) if len(vias) > 1 else None
    return out


def _judge(rule: dict, got: float | None) -> tuple[str, str]:
    """(verdict, text) of one datasheet row against the measured value."""
    r = rule["rule"]
    if r == "info":
        return "no_limit", "the sheet gives no PCB rule for this"
    if got is None:
        return "no_geometry", "not measurable on this footprint"
    v = rule["value"]
    if r == "eq":
        tol = rule["tol"] or 0.0
        d = got - v
        if abs(d) <= tol + 1e-9:
            return "meets", f"{d:+.3f} mm (tolerance {tol:g})"
        return "differs", f"{'larger' if d > 0 else 'smaller'} by {abs(d):.3f} mm (tolerance {tol:g})"
    if r == "ge":
        return ("meets", f"{got - v:+.3f}") if got >= v - 1e-9 else ("flag", f"below by {v - got:.3f}")
    if r == "le":
        return ("meets", f"{got - v:+.3f}") if got <= v + 1e-9 else ("flag", f"above by {got - v:.3f}")
    if r == "range":
        hi = rule["hi"]
        if v - 1e-9 <= got <= hi + 1e-9:
            return "meets", f"inside {v:g} to {hi:g}"
        return "flag", f"outside {v:g} to {hi:g}"
    raise ValueError(r)


def _unit(item: str) -> str:
    return "" if item in ("via_count",) else " mm"


@functools.lru_cache(maxsize=None)
def analyse() -> dict:
    from analysis._shared import netlist as NL
    nl = NL.read()
    board = EX.read_board()
    checks = EX.compare(board, nl)
    nogeo = EX.no_geometry(checks)
    parts: dict[str, dict] = {}
    rows: list[dict] = []
    absent: dict[str, str] = {}
    for ref, spec in LAND.items():
        if ref in nogeo or ref not in board.footprints or ref not in nl.comps:
            absent[ref] = nogeo.get(ref, "no geometry yet: not on the board or not in the netlist")
            continue
        m = measure(board, ref, spec["ep"])
        parts[ref] = {"ref": ref, "footprint": board.footprints[ref].name, "value": nl.comps[ref]["value"],
                      "src": spec["src"], "measured": m}
        for rule in spec["rules"]:
            got = m.get(rule["item"])
            verdict, text = _judge(rule, got)
            rows.append({"ref": ref, "item": rule["item"], "rule": rule["rule"], "board": got,
                         "datasheet": rule["value"], "hi": rule["hi"], "tol": rule["tol"], "verdict": verdict,
                         "delta_text": text, "src": rule["src"] or spec["src"], "page": rule["page"], "says": rule["says"]})
    for ref, note in NO_ENTRY_NOTE.items():
        if ref in nogeo:
            absent.setdefault(ref, nogeo[ref] + "; " + note)
    # parts with a large copper pad that no row above covers
    uncovered: dict[str, str] = {}
    for ref, fp in board.footprints.items():
        if ref in LAND or ref in absent or not ref.startswith(("U", "Q", "D")) or fp.name.startswith(("CONSMA", "SolderPad")) \
                or len(fp.pads) < 5:
            continue
        big = [p for p in fp.pads if p.kind == "smd" and _has_cu(p) and p.number and p.size[0] * p.size[1] >= 1.0
               and p.ptype in ("power_in", "passive", "") and p.net in ("GND", "")]
        if big:
            uncovered[ref] = f"{fp.name}: {len(big)} grounded pad(s) of 1 mm2 or more, no datasheet entry here"
    by: dict[str, int] = {}
    for r in rows:
        by[r["verdict"]] = by.get(r["verdict"], 0) + 1
    return {"rows": rows, "parts": parts, "no_geometry": absent, "uncovered": uncovered, "by_verdict": by,
            "tolerances": {"size_mm": SIZE_TOL, "width_mm": WID_TOL, "pitch_mm": PITCH_TOL}}


def main() -> int:
    r = analyse()
    print(f"{len(r['parts'])} parts with an exposed pad measured; {r['by_verdict']}")
    for ref, why in r["no_geometry"].items():
        print(f"  {ref}: {why}")
    for ref, why in r["uncovered"].items():
        print(f"  uncovered {ref}: {why}")
    last = None
    for row in r["rows"]:
        if row["ref"] != last:
            last = row["ref"]
            p = r["parts"][last]
            print(f"{last} {p['footprint']} ({p['src']})")
        b = "-" if row["board"] is None else f"{row['board']:.3f}"
        d = "-" if row["datasheet"] is None else f"{row['datasheet']:g}"
        print(f"   {row['item']:10s} board {b:>7s} sheet {d:>6s} p{row['page']:<3d} {row['verdict']:9s} {row['delta_text']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
