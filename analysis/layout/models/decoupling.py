"""LAY-06: capacitors at every power pin of the board: value and distance, each against its datasheet page.

Inputs
  - the board file through `extract.read_board()`, read-only: pad positions, nets and the layer of each footprint;
  - the netlist: which capacitors (a `C` part with two pins, one on the pin's net and the other on GND) sit on the net
    of a power pin, and their values (nominal; no DC-bias or temperature derating is applied);
  - `extract.compare()`: a part that is "no geometry yet" (missing from the board, on an outdated footprint, with a net
    that differs from the netlist) is listed with that reason and is not measured; a capacitor with no geometry is
    left out of the count and named.

What is measured, per power pin (a pad of the IC named in `SPEC`, or for U30 every non-ground supply pad)
  - `nearest`: the capacitor on the pin's net whose pad on that net is closest to the pin's pad. `distance_mm` is the
    straight line between the two pad centres, `gap_mm` the copper-to-copper gap of the two pad boxes. It is not the
    routed length: a capacitor behind a via or a long track is closer here than it is electrically, and `same_side` says
    whether it is on the IC's side of the board.
  - `within`: every capacitor on that net within `RADIUS_MM` of the pin, and `total_uf`, their nominal sum.

Limits come only from the datasheet page named in the row, in three kinds:
  requirement  the datasheet says "must", "minimum" or gives the value the part is specified with;
  reference    the value is the datasheet's own typical or evaluation circuit (a recommendation, not a limit);
  none         the datasheet names the capacitor and its closeness ("as close as possible") but gives no value or no
               distance. Such a pin is `no_limit`: its value and distance are reported and nothing is judged.
`min_uf` is compared with `total_uf`, `max_uf` with `total_uf`, `need` is a list of (low, high) ranges in uF that
each must be filled by one capacitor within the radius, and `max_mm` with the distance of the nearest capacitor.

Verdicts per pin: `meets` (every limit the datasheet states is met, and there is at least one), `flag` (a requirement
fails, or no capacitor is on the net within the radius), `differs` (the datasheet's own reference circuit has more than
the board has near the pin: a recommendation, not a limit), `no_limit` (nothing stated to judge by), `no_geometry`.

Run `./run uv run python analysis/layout/models/decoupling.py` for the table.
"""
from __future__ import annotations

import functools
import math
import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402

RADIUS_MM = 6.0
GROUND = "GND"

# Datasheet ids (datasheets/manifest.yaml); pages are 1-indexed PDF pages.
S_ADF = "adi-adf4158-datasheet"
S_LTC = "adi-ltc2292-datasheet"
S_TRF = "ti-trf37a73-datasheet"
S_HMC = "adi-hmc431lp4-datasheet"
S_SKY = "skyworks-sky65404-datasheet"
S_QPA = "qorvo-qpa9501-datasheet"
S_ADL = "adi-adl5802-datasheet"
S_FT = "ftdi-ft2232h-datasheet"
S_93 = "microchip-93lc46b-datasheet"
S_W25 = "winbond-w25q128jv-datasheet"
S_LT = "adi-lt6232-datasheet"
S_TLV = "ti-tlv172-datasheet"
S_PL = "microchip-pl133-37-datasheet"
S_TG = "epson-tg2520smn-datasheet"
S_LMR = "ti-lmr51420-datasheet"
S_LP = "ti-lp5907-datasheet"
S_TPS = "ti-tps7a49-datasheet"
S_LD = "st-ld39200-datasheet"
S_XC = "amd-ds181-artix7-datasheet"
S_3808 = "ti-tps3808-datasheet"


def G(refs, name, pins, src, page, kind, says, min_uf=None, max_uf=None, need=None, max_mm=None):
    return {"refs": refs, "group": name, "pins": pins, "src": src, "page": page, "kind": kind, "says": says,
            "min_uf": min_uf, "max_uf": max_uf, "need": need, "max_mm": max_mm}


SPEC: list[dict[str, Any]] = [
    G(["U1"], "AVDD", ["6", "7", "8"], S_ADF, 8, "none",
      "Table 5 pin 6, 7, 8: place decoupling capacitors to the digital ground plane as close as possible; no value, no distance"),
    G(["U1"], "SDVDD", ["18"], S_ADF, 8, "none",
      "Table 5 pin 18: place decoupling capacitors to the ground plane as close as possible; no value, no distance"),
    G(["U1"], "DVDD", ["19"], S_ADF, 8, "none",
      "Table 5 pin 19: place decoupling capacitors to the digital ground plane as close as possible; no value, no distance"),
    G(["U1"], "VP", ["22"], S_ADF, 8, "none",
      "Table 5 pin 22: charge pump supply, 'greater than or equal to VDD'; the page names no capacitor"),
    G(["U8"], "VDD", ["7", "10", "18", "63"], S_LTC, 8, "requirement",
      "pin list: VDD (pins 7, 10, 18, 63) bypass to GND with 0.1 uF ceramic chip capacitors; p19: as close to the pins as "
      "possible (the 1.5 mm limit on that page is for the REFH-REFL capacitor, not for VDD)", min_uf=0.1),
    G(["U8"], "OVDD", ["32", "49"], S_LTC, 8, "requirement",
      "pin list: OVDD (pins 32, 49) bypass to ground with 0.1 uF ceramic chip capacitor; p19: as close to the pins as possible",
      min_uf=0.1),
    G(["U9", "U13"], "VCC", ["1"], S_TRF, 11, "none",
      "10.1: place supply decoupling close to the device; Figure 15 note: a single DC bypass capacitor works if close to pin 1; "
      "no value given in text or Figure 13 (p9)"),
    G(["U10"], "VCC", ["20"], S_HMC, 5, "reference",
      "evaluation PCB list: C1 4.7 uF tantalum and C2 10,000 pF (0603) on the supply; no placement rule", min_uf=4.7),
    G(["U11", "U16"], "VCC", ["6"], S_SKY, 2, "none",
      "Technical Description: VCC (pin 6) requires a simple bypass circuit; no value and no distance"),
    G(["U14"], "VCC1", ["20"], S_QPA, 4, "none",
      "evaluation board list: C6, C7 0.1 uF, C8, C11 10 uF, C9, C10, C2 220 pF; the text does not tie a value to a pin"),
    G(["U14"], "VCC2", ["18", "19"], S_QPA, 4, "none",
      "evaluation board list: C6, C7 0.1 uF, C8, C11 10 uF, C9, C10, C2 220 pF; the text does not tie a value to a pin"),
    G(["U14"], "VCC3", ["9"], S_QPA, 4, "none",
      "evaluation board list: C6, C7 0.1 uF, C8, C11 10 uF, C9, C10, C2 220 pF; the text does not tie a value to a pin"),
    G(["U29"], "VPOS", ["6", "13", "24"], S_ADL, 28, "reference",
      "Table 6: nominal supply decoupling is 0.01 uF to ground in parallel with 10 pF, positioned as close to the device as "
      "possible (C6-C11 on the evaluation board)", min_uf=0.01, need=[(5e-6, 2e-5)]),
    G(["U33"], "VCCIO", ["20", "31", "42", "56"], S_FT, 28, "reference",
      "Figure 4.1 (and p10 pin list: all VCCIO pins must be connected): 100 nF at each supply pin in the example circuit",
      min_uf=0.1),
    G(["U33"], "VCORE", ["12", "37", "64"], S_FT, 28, "reference",
      "Figure 4.1: 100 nF at each core supply pin in the example circuit", min_uf=0.1),
    G(["U33"], "VREGOUT", ["49"], S_FT, 10, "requirement",
      "pin list: VREGOUT, connect to VCORE with 3.3 uF filter capacitor", min_uf=3.3),
    G(["U33"], "VREGIN", ["50"], S_FT, 27, "none",
      "regulator text: recommended to add an external filtering capacitor to VREGIN; no value"),
    G(["U33"], "VPLL", ["9"], S_FT, 10, "none",
      "pin list: VPLL, it is recommended that this supply is filtered using an LC filter; no capacitor value"),
    G(["U33"], "VPHY", ["4"], S_FT, 10, "none",
      "pin list: VPHY, it is recommended that this supply is filtered using an LC filter; no capacitor value"),
    G(["U32"], "VCC", ["6"], S_93, None, "none",
      "no decoupling statement for VCC in the datasheet text (searched: decoupl, bypass, capacitor)"),
    G(["U40"], "VCC", ["8"], S_W25, None, "none",
      "no decoupling statement for VCC in the datasheet text (searched: decoupl, bypass, capacitor)"),
    G(["U45"], "V+", ["4"], S_LT, None, "none",
      "no decoupling statement for V+ in the datasheet text (a 0.1 uF appears in application figures only)"),
    G(["U7"], "V+", ["5"], S_TLV, 22, "requirement",
      "Layout guidelines: connect low-ESR 0.1 uF ceramic bypass capacitors between each supply pin and ground, as close to "
      "the device as possible (a single capacitor from V+ is enough for a single-supply part)", min_uf=0.1),
    G(["U6"], "VDD", ["5"], S_PL, 2, "reference",
      "Layout recommendations: place decoupling capacitors as close as possible to the VDD pin; typical value 0.1 uF",
      min_uf=0.1),
    G(["Y2"], "VDD", ["4"], S_TG, 14, "requirement",
      "add a bypass capacitor of 0.01 uF to 0.1 uF between Vcc and GND, as close to the TCXO as possible",
      min_uf=0.01),
    G(["U17", "U18", "U19"], "VIN", ["3"], S_LMR, 19, "reference",
      "9.2.2.6: high frequency input decoupling capacitor, 4.7 uF or higher, and a 0.1 uF capacitor as close as possible to the "
      "device pins; p3: input bypass capacitors must be directly connected to VIN and GND",
      need=[(4.7, None), (0.05, 0.5)]),
    G(["U20", "U39"], "IN", ["1"], S_LP, 6, "requirement",
      "5.6: CIN minimum 0.7 uF (typical 1 uF), ESR 5 to 500 mOhm", min_uf=0.7),
    G(["U20", "U39"], "OUT", ["5"], S_LP, 6, "requirement",
      "5.6: COUT 0.7 uF minimum, 10 uF maximum; p11: a single 1 uF may sit up to 10 cm away", min_uf=0.7, max_uf=10.0),
    G(["U21"], "VIN", ["1"], S_TPS, 14, "requirement",
      "9.1.3: minimum 2.2 uF (10 uF recommended); place as close to the pin as possible, same side, no vias", min_uf=2.2),
    G(["U21"], "VOUT", ["5"], S_TPS, 14, "requirement",
      "9.1.3: minimum 2.2 uF (10 uF recommended); place as close to the pin as possible, same side, no vias", min_uf=2.2),
    G(["U22", "U23", "U24"], "VIN", ["7", "8"], S_LD, 4, "reference",
      "typical application schematic and its note: recommended value for CIN and COUT is 10 uF", min_uf=10.0),
    G(["U22", "U23", "U24"], "OUT", ["1", "2"], S_LD, 4, "reference",
      "typical application schematic and its note: recommended value for CIN and COUT is 10 uF", min_uf=10.0),
    G(["U25"], "VIN", ["6"], S_LD, 4, "reference",
      "typical application schematic and its note: recommended value for CIN and COUT is 10 uF", min_uf=10.0),
    G(["U25"], "OUT", ["1", "2"], S_LD, 4, "reference",
      "typical application schematic and its note: recommended value for CIN and COUT is 10 uF", min_uf=10.0),
    G(["U50", "U51"], "VDD", ["6"], S_3808, 4, "reference",
      "pin list: good analog design practice to place a 0.1 uF ceramic capacitor close to this pin", min_uf=0.1),
]

U30_NOTE = ("DS181 (p3, Table 2 note 2) sends the power distribution design to UG483, which is not among the datasheets held "
            "in datasheets/: value and distance are reported, no limit can be applied")


# ---------------------------------------------------------------- helpers
def _gap(a, b) -> float:
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return math.hypot(dx, dy)


def _uf(text: str) -> float | None:
    from analysis._shared import netlist as NL
    try:
        return NL.farads(text) * 1e6
    except ValueError:
        return None


def _caps_by_net(nl, board: EX.Board, bad: dict[str, str]) -> tuple[dict[str, list[dict]], dict[str, str]]:
    """{net: [cap]} for each `C` part with two pins, one on GND; plus {ref: reason} of those left out."""
    out: dict[str, list[dict]] = {}
    left_out: dict[str, str] = {}
    for ref, comp in nl.comps.items():
        if not ref.startswith("C") or ref[1:2].isalpha():
            continue
        pins = nl.byref.get(ref, {})
        if len(pins) != 2 or GROUND not in pins.values():
            continue
        nets = [n for n in pins.values() if n != GROUND]
        if len(nets) != 1:
            continue
        uf = _uf(comp["value"])
        if uf is None:
            left_out[ref] = f"value {comp['value']!r}: not fitted or not a capacitance"
            continue
        if ref in bad:
            left_out[ref] = bad[ref]
            continue
        fp = board.footprints.get(ref)
        pad = [p for p in fp.pads if p.net == nets[0]] if fp else []
        if not pad:
            left_out[ref] = "no pad on the board on net " + nets[0]
            continue
        out.setdefault(nets[0], []).append({"ref": ref, "uf": uf, "value": comp["value"], "pads": pad,
                                            "layer": fp.layer})
    return out, left_out


def _series_neighbours(nl, net: str) -> list[tuple[str, str]]:
    """(ref, other net) of each two-pin L, FB or R part on `net` whose other pin is not on GND."""
    out = []
    for ref, _pin in nl.nets.get(net, []):
        if not ref.startswith(("L", "FB", "R")) or ref[1:2].isalpha() and not ref.startswith("FB"):
            continue
        pins = nl.byref.get(ref, {})
        if len(pins) != 2:
            continue
        others = [n for n in pins.values() if n != net]
        if len(others) == 1 and others[0] != GROUND:
            out.append((ref, others[0]))
    return out


def _in_range(v: float, lo: float | None, hi: float | None) -> bool:
    return (lo is None or v >= lo * (1 - 1e-9)) and (hi is None or v <= hi * (1 + 1e-9))


def _fmt_uf(v: float) -> str:
    return f"{v * 1e6:g} pF" if v < 0.001 else f"{v:g} uF"


def _fmt_range(lo, hi) -> str:
    if lo is not None and hi is not None:
        return f"{_fmt_uf(lo)} to {_fmt_uf(hi)}"
    return f">= {_fmt_uf(lo)}" if hi is None else f"<= {_fmt_uf(hi)}"


# ---------------------------------------------------------------- the analysis
def _judge(spec: dict, near: dict | None, within: list[dict], total: float) -> tuple[str, list[str]]:
    """(verdict, reasons) for one pin."""
    why: list[str] = []
    stated = False
    bad = False
    if near is None:
        return "flag", ["no capacitor to ground on the pin's net"]
    if not within:
        bad = True
        why.append(f"no capacitor on the net within {RADIUS_MM:g} mm (nearest {near['ref']} at {near['distance_mm']:.1f} mm)")
    if spec["min_uf"] is not None:
        stated = True
        if total < spec["min_uf"] * (1 - 1e-9):
            bad = True
            why.append(f"{total:g} uF within {RADIUS_MM:g} mm, the page asks {spec['min_uf']:g} uF")
    if spec["max_uf"] is not None:
        stated = True
        if total > spec["max_uf"] * (1 + 1e-9):
            bad = True
            why.append(f"{total:g} uF within {RADIUS_MM:g} mm is over the page's {spec['max_uf']:g} uF maximum")
    for lo, hi in spec["need"] or []:
        stated = True
        if not any(_in_range(c["uf"], lo, hi) for c in within):
            bad = True
            why.append(f"no capacitor of {_fmt_range(lo, hi)} within {RADIUS_MM:g} mm")
    if spec["max_mm"] is not None:
        stated = True
        if near["distance_mm"] > spec["max_mm"]:
            bad = True
            why.append(f"nearest capacitor {near['distance_mm']:.1f} mm away, the page allows {spec['max_mm']:g} mm")
    if bad:
        return ("flag" if spec["kind"] == "requirement" or spec["kind"] == "none" else "differs"), why
    return ("meets" if stated else "no_limit"), why


@functools.lru_cache(maxsize=None)
def analyse() -> dict:
    from analysis._shared import netlist as NL
    nl = NL.read()
    board = EX.read_board()
    checks = EX.compare(board, nl)
    nogeo = EX.no_geometry(checks)
    caps, left_out = _caps_by_net(nl, board, nogeo)

    specs: list[tuple[str, dict]] = []
    for s in SPEC:
        for ref in s["refs"]:
            specs.append((ref, s))
    # U30: every supply pad that is not ground, one group per supply function
    u30 = board.footprints.get("U30")
    if u30 is not None:
        funcs: dict[str, list[str]] = {}
        for p in u30.pads:
            if p.ptype == "power_in" and p.net != GROUND:
                funcs.setdefault(p.function, []).append(p.number)
        for fn, pins in sorted(funcs.items()):
            specs.append(("U30", G(["U30"], fn, sorted(pins), S_XC, 3, "none", U30_NOTE)))

    rows: list[dict] = []
    absent: dict[str, str] = {}
    for ref, s in specs:
        fp = board.footprints.get(ref)
        if ref in nogeo or fp is None or ref not in nl.comps:
            absent[ref] = nogeo.get(ref) or ("no geometry yet: not in the netlist" if ref not in nl.comps
                                             else "no geometry yet: no footprint on the board")
            for pin in s["pins"]:
                rows.append({"ref": ref, "pin": pin, "group": s["group"], "function": "", "net": None,
                             "kind": s["kind"], "says": s["says"], "src": s["src"], "page": s["page"],
                             "limits": _limits(s), "verdict": "no_geometry", "reasons": [absent[ref]],
                             "nearest": None, "within": [], "total_uf": None})
            continue
        for pin in s["pins"]:
            pads = [p for p in fp.pads if p.number == pin and any(l.endswith("Cu") for l in p.layers)]
            if not pads:
                rows.append({"ref": ref, "pin": pin, "group": s["group"], "function": "", "net": None, "kind": s["kind"],
                             "says": s["says"], "src": s["src"], "page": s["page"], "limits": _limits(s),
                             "verdict": "no_geometry", "reasons": [f"no pad {pin} on the board footprint"],
                             "nearest": None, "within": [], "total_uf": None})
                continue
            net = pads[0].net
            cand = []
            hops = [(net, None)]
            if not caps.get(net):
                # no capacitor on the pin's own net: look one series part (inductor, bead, resistor) further
                hops = [(n2, sref) for sref, n2 in _series_neighbours(nl, net)]
            for hnet, sref in hops:
                for c in caps.get(hnet, []):
                    best = min(((math.dist(a.at, b.at), _gap(a.bbox, b.bbox)) for a in pads for b in c["pads"]),
                               key=lambda t: t[0])
                    cand.append({"ref": c["ref"], "uf": c["uf"], "value": c["value"], "distance_mm": best[0],
                                 "gap_mm": best[1], "same_side": c["layer"] == fp.layer, "layer": c["layer"],
                                 "through": sref})
            cand.sort(key=lambda c: (c["distance_mm"], c["ref"]))
            within = [c for c in cand if c["distance_mm"] <= RADIUS_MM]
            total = sum(c["uf"] for c in within)
            near = cand[0] if cand else None
            verdict, why = _judge(s, near, within, total)
            if near and near.get("through"):
                why = why + [f"no capacitor on the pin's own net; the capacitors counted are behind series part "
                             f"{', '.join(sorted({c['through'] for c in cand if c.get('through')}))}"]
            rows.append({"ref": ref, "pin": pin, "group": s["group"], "function": pads[0].function, "net": net,
                         "kind": s["kind"], "says": s["says"], "src": s["src"], "page": s["page"],
                         "limits": _limits(s), "verdict": verdict, "reasons": why, "nearest": near, "within": within,
                         "total_uf": total, "n_on_net": len(cand)})
    by_verdict: dict[str, int] = {}
    for r in rows:
        by_verdict[r["verdict"]] = by_verdict.get(r["verdict"], 0) + 1
    return {"rows": rows, "radius_mm": RADIUS_MM, "no_geometry": absent, "caps_left_out": left_out,
            "by_verdict": by_verdict, "u30_note": U30_NOTE,
            "parts": sorted({r["ref"] for r in rows})}


def _limits(s: dict) -> dict:
    return {"min_uf": s["min_uf"], "max_uf": s["max_uf"], "need": s["need"], "max_mm": s["max_mm"]}


def main() -> int:
    r = analyse()
    print(f"{len(r['rows'])} power pins of {len(r['parts'])} parts; radius {r['radius_mm']:g} mm; {r['by_verdict']}")
    for ref, why in r["no_geometry"].items():
        print(f"  {ref}: {why}")
    for row in r["rows"]:
        n = row["nearest"]
        near = (f"{n['ref']} {n['value']:>5s} {n['distance_mm']:5.2f} mm gap {n['gap_mm']:4.2f} "
                f"{'same' if n['same_side'] else 'OPPOSITE'} side") if n else "-"
        tot = f"{row['total_uf']:8.3g} uF" if row["total_uf"] is not None else "        -"
        print(f"{row['ref']:4s} {row['pin']:>3s} {row['group']:8s} {str(row['net']):22s} {row['verdict']:11s} {tot}  {near}")
        for w in row["reasons"]:
            print("        " + w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
