"""LAY-09: RX1 against RX2 as length and phase, and the spacing of the TX and RX connectors.

Inputs
  - the board file through `extract.read_board()`, read-only (tracks, pads, footprints);
  - the netlist, to walk each receive chain from its SMA to the mixer U29 (series R and C parts, and the
    pin pairs through the amplifiers and the balun, below);
  - `lines.analyse()`: the routed length and the phase at 5.8 GHz of every piece of every RF net (JLC reading,
    mask state and reference plane per piece), the owner of both quantities. Nothing is recomputed here.

Chain (RX1 starts at P1, RX2 at P2)
  SMA -> LNA U11 / U16 (pin 3 to pin 4, skyworks-sky65404-datasheet) -> series C -> TRF37A73 U9 / U13 (pin 2
  to pin 7, ti-trf37a73-datasheet) -> series C -> balun U27 / U28 (pin 1 to the two balanced pins 3 and 4,
  johanson-5400bl15b050-datasheet p1) -> series C -> mixer U29 RF input pair. The two chains use the same
  parts, so the delay inside each part is the same on both and is not counted. What differs, and is counted,
  is the copper between the parts and the pad-to-pad span of each series part (its two pad centres, taken
  at the phase per mm of its own net).
Length is the sum over the chain's nets of the routed track length (arcs by their arc length), plus the spans. Phase
is the sum of `lines.py`'s per-piece phase plus the spans at the phase per mm of the net they follow. A chain
ends in two balanced legs; each leg is walked, the chain value is the mean of its legs and the spread of the
legs is reported (it is a skew inside one balun pair, not a mismatch between chains).
Tracks on an inner layer are not modelled by `lines.py` (no phase): such a net is flagged.

Not counted: the copper inside the SMA launch pad and under each part (pad copper is not a track), the delay of
the connector and cable. The length difference is a screen of the board, not a calibration: a static phase
offset of the chains is removed by calibration, so the limit is the user's.

Spacing: pad-centre pitch and nearest copper-to-copper gap of the TX launch U15 and the RX launches P1, P2,
with the pitch as a share of the free-space wavelength at 5.8 GHz. The connector body width comes from the
CONSMA003.062 drawing (datasheets/files/digikey/consma003.062.pdf, sheet 1, 6.35 mm across, the 0.250 in
dimension); which dimension is the body is a reading of the drawing and flagged.

Run `./run uv run python analysis/layout/models/geometry.py` for the summary.
"""
from __future__ import annotations

import functools
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402
from analysis.layout.models import lines as LN  # noqa: E402

FREQ = LN.FREQ
C0 = LN.C0
LAMBDA0_MM = C0 / FREQ * 1e3

# (ref, input pad) -> output pads of the same part, in the order the signal travels
THROUGH = {("U11", "3"): ("4",), ("U16", "3"): ("4",), ("U9", "2"): ("7",), ("U13", "2"): ("7",),
           ("U27", "1"): ("3", "4"), ("U28", "1"): ("3", "4")}
CHAINS = {"RX1": "P1", "RX2": "P2"}
END = "U29"
SERIES_PREFIX = ("R", "C")
BODY_MM = 6.35               # CONSMA003.062 drawing, sheet 1: 6.35 mm (0.250 in); a reading of the drawing
def limit_note() -> str:
    """The limits the RX rows are judged against (REQ-12, REQ-13 of the user, 2026-12-16), read through tools/limits.py."""
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import limits as LM
    lm = LM.load("default")
    v = lambda i: lm[i]["value"]  # noqa: E731
    return (f"the user's limits, 2026-12-16: REQ-12 rx_pitch_min_mm and rx_pitch_max_mm, {v('rx_pitch_min_mm'):.2f} to "
            f"{v('rx_pitch_max_mm'):.2f} mm (lambda/4 at 5.8 GHz, +-5 %); REQ-13 rx_phase_match_max_deg, {v('rx_phase_match_max_deg'):g} deg at 5.8 GHz "
            "between the RX1 and RX2 copper paths (in-part delays excluded)")


AOA_NOTE = ("angle-of-arrival error at boresight for antennas at half a wavelength: d(theta) = d(phi) / pi per "
            "radian of phase, 0.318 deg per degree (an assumption about the array: the antenna spacing is not on this board)")


# ---------------------------------------------------------------- the chains
def _series_next(nl, board: EX.Board, net: str, seen: set[str]) -> list[tuple[str, str]]:
    """(ref, other net) of each two-pad R or C on `net` whose other pad is on a net that is not GND."""
    out = []
    for ref, pin in nl.nets[net]:
        if not ref.startswith(SERIES_PREFIX) or ref in seen:
            continue
        pins = nl.byref[ref]
        if len(pins) != 2:
            continue
        other = [n for k, n in pins.items() if k != pin]
        if len(other) == 1 and other[0] not in ("GND", net):
            out.append((ref, other[0]))
    return out


def walk(nl, board: EX.Board, start_net: str) -> list[dict]:
    """Every path from `start_net` to a pad of U29: {"nets": [...], "series": [refs], "ics": [refs], "end": (ref, pad)}."""
    paths: list[dict] = []

    def go(net, nets, series, ics, seen):
        end = [(r, p) for r, p in nl.nets[net] if r == END]
        if end:
            paths.append({"nets": nets, "series": series, "ics": ics, "end": end[0], "end_net": net})
            return
        moved = False
        for ref, other in _series_next(nl, board, net, set(series)):
            moved = True
            go(other, nets + [other], series + [ref], ics, seen)
        if moved:
            return
        for ref, pin in nl.nets[net]:
            for q in THROUGH.get((ref, pin), ()):
                nxt = nl.byref[ref].get(q)
                if nxt and nxt not in seen:
                    go(nxt, nets + [nxt], series, ics + [ref], seen | {nxt})

    go(start_net, [start_net], [], [], {start_net})
    return paths


def span(board: EX.Board, ref: str) -> float:
    """Pad-centre to pad-centre distance (mm) of a two-pad part."""
    pads = board.footprints[ref].pads
    return math.dist(pads[0].at, pads[1].at)


@functools.lru_cache(maxsize=None)
def chains() -> dict:
    from analysis._shared import netlist as NL
    nl = NL.read()
    board = EX.read_board()
    ln = LN.analyse()
    nets = ln["nets"]
    flat_ratio = {}
    for r in ln["rows"]:
        if r.get("phase_deg") and r["length_mm"]:
            flat_ratio.setdefault(r["net"], [0.0, 0.0])
            flat_ratio[r["net"]][0] += r["phase_deg"]
            flat_ratio[r["net"]][1] += r["length_mm"]
    out = {}
    for name, sma in CHAINS.items():
        start = nl.byref[sma]["1"]
        legs = []
        for path in walk(nl, board, start):
            length = phase = 0.0
            flags = []
            parts = []
            for n in path["nets"]:
                s = nets.get(n)
                if s is None:
                    flags.append(f"{n}: not an RF net in lines.py")
                    continue
                length += s["routed_length_mm"]
                phase += s["phase_deg"]
                if s.get("note"):
                    flags.append(f"{n}: {s['note']}")
                if s["verdict"] in ("Gap",) and not s.get("phase_deg"):
                    flags.append(f"{n}: no phase from the line model")
                parts.append({"net": n, "length_mm": s["routed_length_mm"], "phase_deg": s["phase_deg"]})
            for ref in path["series"]:
                d = span(board, ref)
                # phase per mm of the nets on either side of the part
                num = sum(flat_ratio.get(n, [0, 0])[0] for n in path["nets"])
                den = sum(flat_ratio.get(n, [0, 0])[1] for n in path["nets"])
                pp = num / den
                length += d
                phase += d * pp
                parts.append({"series": ref, "length_mm": d, "phase_deg": d * pp})
            legs.append({"nets": path["nets"], "series": path["series"], "ics": path["ics"], "end_pad": path["end"],
                         "length_mm": length, "phase_deg": phase, "parts": parts, "flags": flags})
        legs.sort(key=lambda l: l["end_pad"][1])
        out[name] = {"sma": sma, "legs": legs,
                     "length_mm": sum(l["length_mm"] for l in legs) / len(legs),
                     "phase_deg": sum(l["phase_deg"] for l in legs) / len(legs),
                     "leg_spread_mm": max(l["length_mm"] for l in legs) - min(l["length_mm"] for l in legs),
                     "leg_spread_deg": max(l["phase_deg"] for l in legs) - min(l["phase_deg"] for l in legs),
                     "mixer_pins": sorted({f"{l['end_pad'][0]}.{l['end_pad'][1]}" for l in legs})}
    return out


def match() -> dict:
    ch = chains()
    a, b = ch["RX1"], ch["RX2"]
    dphi = a["phase_deg"] - b["phase_deg"]
    return {"rx1_length_mm": a["length_mm"], "rx2_length_mm": b["length_mm"],
            "delta_length_mm": a["length_mm"] - b["length_mm"], "rx1_phase_deg": a["phase_deg"],
            "rx2_phase_deg": b["phase_deg"], "delta_phase_deg": dphi,
            "delta_delay_ps": dphi / 360.0 / FREQ * 1e12, "aoa_error_deg": abs(dphi) / math.pi,
            "aoa_note": AOA_NOTE, "limit": limit_note(),
            "flags": sorted({f for c in ch.values() for l in c["legs"] for f in l["flags"]})}


# ---------------------------------------------------------------- connector spacing
def _bbox_gap(a, b) -> float:
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return math.hypot(dx, dy)


def connector_spacing() -> dict:
    board = EX.read_board()
    refs = {"TX": "U15", "RX1": "P1", "RX2": "P2"}
    sig = {k: next(p for p in board.footprints[r].pads if p.number == "1") for k, r in refs.items()}

    def copper(ref):
        ps = board.footprints[ref].pads
        return (min(p.bbox[0] for p in ps), min(p.bbox[1] for p in ps), max(p.bbox[2] for p in ps), max(p.bbox[3] for p in ps))

    rows = []
    for a, b, kind in (("TX", "RX2", "TX-RX"), ("TX", "RX1", "TX-RX"), ("RX1", "RX2", "RX-RX")):
        pitch = math.dist(sig[a].at, sig[b].at)
        gap = _bbox_gap(copper(refs[a]), copper(refs[b]))
        rows.append({"pair": f"{refs[a]}-{refs[b]}", "kind": kind, "a": a, "b": b, "pitch_mm": pitch,
                     "pitch_wavelengths": pitch / LAMBDA0_MM, "copper_gap_mm": gap,
                     "body_gap_mm": pitch - BODY_MM, "body_mm": BODY_MM})
    return {"rows": rows, "lambda0_mm": LAMBDA0_MM,
            "footprint": {r: board.footprints[r].name for r in refs.values()},
            "body_source": "datasheets/files/digikey/consma003.062.pdf sheet 1: 6.35 mm (0.250 in); a reading of the drawing",
            "limit": limit_note(),
            "note": "the connector body, the mating plug's nut and the cable bend are larger than the pad copper; the "
                    "gap that matters to the user's cables is body_gap_mm at best"}


def analyse() -> dict:
    return {"chains": chains(), "match": match(), "spacing": connector_spacing()}


def main() -> int:
    r = analyse()
    for name, c in r["chains"].items():
        print(f"{name} from {c['sma']}: {c['length_mm']:.3f} mm, {c['phase_deg']:.2f} deg (legs spread {c['leg_spread_mm']:.3f} mm, "
              f"{c['leg_spread_deg']:.2f} deg), mixer pins {c['mixer_pins']}")
        for l in c["legs"]:
            print(f"   leg to {l['end_pad'][0]}.{l['end_pad'][1]}: {l['length_mm']:.3f} mm {l['phase_deg']:.2f} deg  "
                  f"series {l['series']} ics {l['ics']}")
            for p in l["parts"]:
                print(f"       {p.get('net') or p['series']:22s} {p['length_mm']:.3f} mm {p['phase_deg']:.2f} deg")
            for f in l["flags"]:
                print("       flag:", f)
    m = r["match"]
    print(f"RX1 - RX2: {m['delta_length_mm']:+.3f} mm, {m['delta_phase_deg']:+.2f} deg, {m['delta_delay_ps']:+.2f} ps, "
          f"AoA {m['aoa_error_deg']:.2f} deg")
    for s in r["spacing"]["rows"]:
        print(f"{s['pair']:8s} {s['kind']:6s} pitch {s['pitch_mm']:.2f} mm ({s['pitch_wavelengths']:.3f} lambda0), "
              f"copper gap {s['copper_gap_mm']:.2f} mm, body gap {s['body_gap_mm']:.2f} mm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
