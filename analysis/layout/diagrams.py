#!/usr/bin/env python3
"""Board pictures for the cards of `analysis/layout/`: one for every evaluation, drawn from the board file.

Writes gitignored PNGs into `analysis/layout/build/fig/`. Every picture is drawn from `models/extract.py`'s read of
`kicad/fmcw3.kicad_pcb` (read-only: tracks, vias, pads, filled zones) and from the same model results the rows read,
so a picture shows what the number is about: the copper behind it, coloured by its verdict.

    lay01_geometry.png     LAY-01  parts with no geometry yet, on the board and, if absent, listed
    lay02_*.png            LAY-02  RF nets by the status of their row (ports, chain a and b, balun legs a and b), the stackups
    lay03_em.png           LAY-03  the five structures the EM runs model, with their S11 and S21
    lay04_v12.png          LAY-04  the 12 V pour and tracks between the input and the bucks, with L per pair
    lay05_rules.png        LAY-05  where the DRC reports its violations, coupler Z1 close up; lay05_jlc.png vias and narrowest tracks
    lay06_decoupling.png   LAY-06  parts by decoupling verdict; the 6 mm circle round each differing pin
    lay07_pads.png         LAY-07  exposed-pad parts by verdict; lay07_flags.png the three parts with a flagged item
    lay08_switch.png       LAY-08  buck switch nodes, RF and IF copper
    lay08_ground.png       LAY-08  breaks of the ground plane under RF and IF lines
    lay09_rx.png           LAY-09  RX1 and RX2 copper and the three connectors
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection, PatchCollection  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from analysis.layout import views as V  # noqa: E402

OUT = HERE / "build" / "fig"
DPI = 130
GREY, GREY2 = "#c3c9d2", "#dde1e7"
GREEN, AMBER, RED, BLUE, NAVY, ORANGE, TEAL = "#1E7E34", "#D98E04", "#B3261E", "#1f5fbf", "#012169", "#E07B00", "#0f8a8a"
STATUS_COLOUR = {"Meets": GREEN, "Marginal": AMBER, "Gap": RED, "Information": "#64748b"}


# --------------------------------------------------------------------------------------------------------- helpers
def _xy(t) -> list[tuple[float, float]]:
    return [t.start, t.mid, t.end] if getattr(t, "mid", None) else [t.start, t.end]


class Canvas:
    """One axes with the board's millimetres on it; `ppm` converts a width in mm to points."""

    def __init__(self, board, box=None, width_in: float = 12.0, title: str = "", ax=None, fig=None, pad: float = 2.0):
        x0, y0, x1, y1 = box or board.edge_bbox
        x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
        self.board, self.box = board, (x0, y0, x1, y1)
        if ax is None:
            strip = 0.42                      # inches under the board for the legend
            h = width_in * 0.98 * (y1 - y0) / (x1 - x0) + (0.5 if title else 0.15) + strip
            self.fig = plt.figure(figsize=(width_in, h), dpi=DPI)
            self.ax = self.fig.add_axes([0.01, strip / h, 0.98, 1 - strip / h - (0.5 / h if title else 0.01)])
            w_in = width_in * 0.98
        else:
            self.fig, self.ax = fig, ax
            w_in = ax.get_position().width * fig.get_figwidth()
        self.ppm = w_in * 72 / (x1 - x0)
        self.ax.set_xlim(x0, x1)
        self.ax.set_ylim(y1, y0)
        self.ax.set_aspect("equal")
        self.ax.axis("off")
        if title:
            self.ax.set_title(title, fontsize=10, color=NAVY, loc="left")

    def lw(self, w_mm: float, floor: float = 0.5) -> float:
        return max(floor, w_mm * self.ppm)

    def inside(self, p, m: float = 0.0) -> bool:
        x0, y0, x1, y1 = self.box
        return x0 - m <= p[0] <= x1 + m and y0 - m <= p[1] <= y1 + m

    def base(self, tracks: bool = True, pads: bool = True, vias: bool = False, alpha: float = 1.0) -> None:
        b = self.board
        x0, y0, x1, y1 = b.edge_bbox
        self.ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec="#8b95a5", lw=0.8))
        if tracks:
            for layer, col in (("B.Cu", GREY2), ("F.Cu", GREY)):
                segs, wid = [], []
                for t in b.tracks:
                    if t.layer == layer and any(self.inside(p, 3) for p in (t.start, t.end)):
                        pts = _xy(t)
                        segs += [[pts[i], pts[i + 1]] for i in range(len(pts) - 1)]
                        wid += [self.lw(t.width, 0.3)] * (len(pts) - 1)
                if segs:
                    self.ax.add_collection(LineCollection(segs, colors=col, linewidths=wid, alpha=alpha, zorder=1, capstyle="round"))
        if pads:
            rects = []
            for fp in b.footprints.values():
                for p in fp.pads:
                    xa, ya, xb, yb = p.bbox
                    if self.inside(((xa + xb) / 2, (ya + yb) / 2), 3):
                        rects.append(Rectangle((xa, ya), xb - xa, yb - ya))
            if rects:
                self.ax.add_collection(PatchCollection(rects, fc="#aab2bf", ec="none", alpha=alpha, zorder=2))
        if vias:
            pts = [v.at for v in b.vias if self.inside(v.at, 1)]
            if pts:
                self.ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=max(1.0, (0.4 * self.ppm) ** 2 / 2), c="#8b95a5", zorder=2, lw=0)

    def nets(self, names, colour: str, extra: float = 0.0, layers=None, z: int = 5, min_lw: float = 0.8) -> None:
        names = set(names)
        segs, wid = [], []
        for t in self.board.tracks:
            if t.net in names and (layers is None or t.layer in layers):
                pts = _xy(t)
                segs += [[pts[i], pts[i + 1]] for i in range(len(pts) - 1)]
                wid += [self.lw(t.width + extra, min_lw)] * (len(pts) - 1)
        if segs:
            self.ax.add_collection(LineCollection(segs, colors=colour, linewidths=wid, zorder=z, capstyle="round"))
        rects = []
        for fp in self.board.footprints.values():
            for p in fp.pads:
                if p.net in names:
                    xa, ya, xb, yb = p.bbox
                    rects.append(Rectangle((xa, ya), xb - xa, yb - ya))
        if rects:
            self.ax.add_collection(PatchCollection(rects, fc=colour, ec="none", zorder=z, alpha=0.9))

    def part(self, ref: str, colour: str, label: str | None = None, fill: bool = True, margin: float = 0.3, fs: float = 6.5,
             lw: float = 1.0, dy: float = 0.0) -> tuple | None:
        fp = self.board.footprints.get(ref)
        if fp is None or not fp.pads:
            return None
        xs = [c for p in fp.pads for c in (p.bbox[0], p.bbox[2])]
        ys = [c for p in fp.pads for c in (p.bbox[1], p.bbox[3])]
        x0, y0, x1, y1 = min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin
        self.ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=colour if fill else "none", ec=colour, lw=lw,
                                    alpha=0.35 if fill else 1.0, zorder=6))
        if fill:
            self.ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="none", ec=colour, lw=lw, zorder=7))
        if label is not None:
            self.ax.text((x0 + x1) / 2, y0 - 0.3 + dy, label, ha="center", va="bottom", fontsize=fs, color=colour,
                         fontweight="bold", zorder=8, clip_on=True, bbox=dict(fc="white", ec="none", alpha=0.7, pad=0.4))
        return x0, y0, x1, y1

    def legend(self, items: list[tuple[str, str]], loc: str = "lower left", fs: float = 7.5, ncol: int = 0) -> None:
        h = [Line2D([0], [0], color=c, lw=4) for c, _ in items]
        self.fig.legend(h, [t for _, t in items], loc="lower left", bbox_to_anchor=(0.01, 0.003), fontsize=fs, frameon=False,
                        ncol=ncol or len(items), handlelength=1.4, columnspacing=1.6)

    def note(self, text: str, xy=(0.012, 0.03), fs: float = 7.5, va: str = "bottom") -> None:
        self.ax.text(xy[0], xy[1], text, transform=self.ax.transAxes, fontsize=fs, va=va, ha="left", color="#1f2937",
                     bbox=dict(fc="white", ec="#cbd5e1", alpha=0.93, pad=3), zorder=20)


def _save(c: Canvas, name: str) -> pathlib.Path:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / name
    c.fig.savefig(p, dpi=DPI)
    plt.close(c.fig)
    return p


def _box_of(board, refs, pad: float = 3.0):
    xs, ys = [], []
    for ref in refs:
        fp = board.footprints.get(ref)
        if fp:
            for p in fp.pads:
                xs += [p.bbox[0], p.bbox[2]]
                ys += [p.bbox[1], p.bbox[3]]
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def _net_box(board, nets, pad: float = 2.0):
    xs, ys = [], []
    for t in board.tracks:
        if t.net in nets:
            xs += [t.start[0], t.end[0]]
            ys += [t.start[1], t.end[1]]
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


# --------------------------------------------------------------------------------------------------------- LAY-01
def lay01(m: dict, data: dict) -> pathlib.Path:
    b = m["board"]
    c = Canvas(b, title="LAY-01: parts of the schematic with no geometry yet (red: on the board with another footprint or other nets; listed: absent)")
    c.base()
    absent = []
    for ref, why in sorted(m["no_geometry"].items()):
        if ref in b.footprints and b.footprints[ref].pads:
            c.part(ref, RED, ref, fs=7)
        else:
            absent.append(ref)
    c.note("no footprint on the board (listed, not drawn): " + ", ".join(absent) + "\n"
           f"{data['rows']['geom_parts']['parts_screened']} of {data['rows']['geom_parts']['parts_total']} netlist parts screened; "
           f"{data['rows']['geom_parts']['parts_no_geometry']} have no geometry yet; {data['rows']['geom_parts']['board_only_note']}", xy=(0.012, 0.03))
    return _save(c, "lay01_geometry.png")


# --------------------------------------------------------------------------------------------------------- LAY-02
def _rf_picture(m: dict, data: dict, sel: list[str], name: str, title: str, zoom: bool, zoom_title: str = "") -> pathlib.Path:
    """The whole board with the nets `sel` coloured by the status of their row (the other RF nets pale), and, with `zoom`,
    the copper of `sel` close up beside it."""
    b = m["board"]
    allnets = sorted(m["lines"]["nets"])
    fig = plt.figure(figsize=(12.5, 4.9), dpi=DPI)
    w1 = 0.66 if zoom else 0.99
    ax1 = fig.add_axes([0.005, 0.08, w1, 0.84])
    c1 = Canvas(b, ax=ax1, fig=fig, title=title)
    c1.base()
    c1.nets([n for n in allnets if n not in sel], "#b9cdee", extra=0.2, z=4)
    for st in ("Meets", "Marginal", "Gap"):
        c1.nets([n for n in sel if data["rows"][V.rf_row_id(n)]["status"] == st], STATUS_COLOUR[st], extra=0.35, z=5)
    for ref in ("P1", "P2", "U15"):
        c1.part(ref, NAVY, ref, fill=False, margin=0.5, fs=7)
    bx = _net_box(b, set(sel), 1.5)
    if zoom:
        ax1.add_patch(Rectangle((bx[0], bx[1]), bx[2] - bx[0], bx[3] - bx[1], fill=False, ec=NAVY, ls="--", lw=0.9, zorder=9))
        ax2 = fig.add_axes([0.675, 0.08, 0.32, 0.84])
        c2 = Canvas(b, box=bx, ax=ax2, fig=fig, title=zoom_title, pad=0.0)
        c2.base(vias=True)
        c2.nets([n for n in allnets if n not in sel], "#b9cdee", extra=0.05, z=4)
        for st in ("Meets", "Marginal", "Gap"):
            c2.nets([n for n in sel if data["rows"][V.rf_row_id(n)]["status"] == st], STATUS_COLOUR[st], extra=0.05, z=5)
        for ref in ("U26", "U27", "U28", "U29"):
            c2.part(ref, NAVY, ref, fill=False, margin=0.2, fs=7)
    c1.legend([(GREEN, "Meets (within the JLC band)"), (AMBER, "Marginal"), (RED, "Gap: outside the JLC band"), ("#b9cdee", "other RF nets"),
               (GREY, "other copper")], fs=7.5)
    return _save(c1, name)


def lay02(m: dict, data: dict) -> list[pathlib.Path]:
    nets = sorted(m["lines"]["nets"])
    ports = [n for n in nets if n in ("/LO", "/RF1", "/RF2")]
    balun = [n for n in nets if m["lines"]["nets"][n]["target_ohm"] == 25]
    chain = [n for n in nets if n not in ports and n not in balun]
    return [
        _rf_picture(m, data, ports, "lay02_ports.png", "LAY-02: /LO, /RF1 and /RF2 coloured by the status of their row (JLC reading; lines drawn three times wider)", False),
        _rf_picture(m, data, chain[:7], "lay02_chain_a.png", "LAY-02: RF chain nets, part A, by the status of their row", False),
        _rf_picture(m, data, chain[7:13], "lay02_chain_b.png", "LAY-02: RF chain nets, part B, by the status of their row", False),
        _rf_picture(m, data, chain[13:], "lay02_chain_c.png", "LAY-02: RF chain nets, part C, by the status of their row", False),
        _rf_picture(m, data, [n for n in balun if "U29" not in n], "lay02_balun_a.png", "LAY-02: balun legs of U26, U27, U28 (target 25 ohm per leg)", True, "legs of U26 to U28 close up"),
        _rf_picture(m, data, [n for n in balun if "U29" in n], "lay02_balun_b.png", "LAY-02: legs at the mixer U29 (target 25 ohm per leg)", True, "legs at U29 close up"),
        _stackup(m, data),
    ]


def _stackup(m: dict, data: dict) -> pathlib.Path:
    """The two stackups to scale: the board file's and JLC06161H-3313, with the thickness of every layer."""
    layers = m["lines"]["stackup_mismatch"]["layers"]
    fig = plt.figure(figsize=(12.5, 4.6), dpi=DPI)
    ax = fig.add_axes([0.02, 0.06, 0.96, 0.82])
    ax.axis("off")
    ax.set_xlim(0, 12.5)
    ax.set_ylim(-0.08, 1)
    fig.suptitle("LAY-02: the board file's stackup against JLC06161H-3313 (layer by layer; red label: the layer differs)", fontsize=10, color=NAVY, x=0.01, ha="left")
    for col, (key, label, x0) in enumerate((("board_mm", "board file", 0.3), ("jlc_mm", "JLC06161H-3313", 6.6))):
        total = sum(l[key] for l in layers)
        y = 0.97
        for l in layers:
            h = max(0.012, 0.9 * l[key] / max(sum(x["board_mm"] for x in layers), sum(x["jlc_mm"] for x in layers)))
            copper = l["board"].endswith("Cu")
            ax.add_patch(Rectangle((x0, y - h), 2.2, h, fc="#d98e04" if copper else "#cfe3f7", ec="#555", lw=0.5))
            name = l["board"] if key == "board_mm" else l["jlc"]
            er = l["board_er"] if key == "board_mm" else l["jlc_er"]
            ax.text(x0 + 2.35, y - h / 2, f"{name}  {l[key]:.4f} mm" + (f"  er {er:g}" if er else ""), va="center", fontsize=7.5,
                    color=RED if l["differs"] else "#1f2937")
            y -= h + 0.004
        ax.text(x0, -0.05, f"{label}: total of the layers {total:.4f} mm", fontsize=9, color=NAVY, fontweight="bold")
    return _save(type("C", (), {"fig": fig})(), "lay02_stackup.png")


# --------------------------------------------------------------------------------------------------------- LAY-03
def lay03(m: dict, data: dict) -> pathlib.Path:
    b = m["board"]
    refs = ["P1", "P2", "U15", "F1", "F2"]
    fig = plt.figure(figsize=(12.5, 3.7), dpi=DPI)
    rf = set(m["lines"]["nets"])
    for i, ref in enumerate(refs):
        ax = fig.add_axes([0.005 + i * 0.2, 0.02, 0.19, 0.78])
        fp = b.footprints[ref]
        cx, cy = fp.at
        box = (cx - 4.5, cy - 4.0, cx + 4.5, cy + 4.0)
        cv = Canvas(b, box=box, ax=ax, fig=fig, pad=0.0)
        cv.base(vias=True)
        cv.nets(rf, BLUE, z=5)
        cv.part(ref, NAVY, None, fill=False, margin=0.2)
        for v in b.vias:
            if cv.inside(v.at) and v.net in rf:
                ax.add_patch(Circle(v.at, v.size / 2, fc=ORANGE, ec="none", zorder=8))
        row = data["rows"][f"em_{ref.lower()}"]
        kind = "SMA launch" if row["kind"] == "launch" else "RF via"
        ax.set_title(f"{ref} ({kind})\nS11 {row['s11_db']:.1f} dB, S21 {row['s21_db']:+.2f} dB\nmesh change {row['d_s11_lin']:.4f}",
                     fontsize=8, color=NAVY, loc="left")
    fig.text(0.005, 0.005, "Blue: RF copper of the board file; orange: RF vias; box: the footprint. S11 and S21 at 5.8 GHz, board side only; the connector body is not modelled.",
             fontsize=7.5, color="#1f2937")
    return _save(type("C", (), {"fig": fig})(), "lay03_em.png")


# --------------------------------------------------------------------------------------------------------- LAY-04
def lay04(m: dict, data: dict) -> pathlib.Path:
    b = m["board"]
    net = "/power/12V"
    c = Canvas(b, title="LAY-04: the /power/12V copper (pour and tracks) between the input and the bucks")
    c.base(pads=True, alpha=0.8)
    for z in b.zones:
        if z.net == net:
            for layer, polys in z.filled.items():
                for poly in polys:
                    c.ax.add_patch(Polygon(poly, closed=True, fc=ORANGE, ec="none", alpha=0.28 if layer == "F.Cu" else 0.16, zorder=3))
    c.nets([net], ORANGE, z=5)
    terms = {"IN": ("FB11", "#"), "U17": ("U17", ""), "U18": ("U18", ""), "U19": ("U19", ""), "U21": ("U21", "")}
    for name, (ref, _) in terms.items():
        c.part(ref, NAVY, "IN (FB11)" if name == "IN" else ref, fill=False, margin=0.4, fs=7.5, lw=1.4)
    pairs = data["rows"]["v12_inductance"]
    lines_txt = ["pair      L nH (range)    path mm"]
    for x in m["inductance"]["rows"]:
        lines_txt.append(f"{x['id']:7s} {x['l_nh']:5.2f} ({x['low_nh']:.2f}-{x['high_nh']:.2f})   {x['path_mm']:5.1f}")
    c.note("\n".join(lines_txt) + f"\nU21: SOT-23-5 on the board (the netlist's part has no geometry yet)", xy=(0.012, 0.03), fs=7)
    c.legend([(ORANGE, "/power/12V: pour (F.Cu, B.Cu) and tracks")], loc="lower right", fs=7.5)
    del pairs
    return _save(c, "lay04_v12.png")


# --------------------------------------------------------------------------------------------------------- LAY-05
def lay05(m: dict, data: dict) -> pathlib.Path:
    b = m["board"]
    drc = json.loads((HERE / "build" / "rules" / "drc.json").read_text())
    pts: dict[str, list[tuple[float, float]]] = {}
    for v in drc["violations"]:
        for it in v["items"][:1]:
            if it.get("pos"):
                pts.setdefault(v["type"], []).append((it["pos"]["x"], it["pos"]["y"]))
    errs = [(v["items"][0]["pos"]["x"], v["items"][0]["pos"]["y"]) for v in drc["violations"] if v["severity"] == "error" and v["items"]]
    fig = plt.figure(figsize=(12.5, 5.6), dpi=DPI)
    ax1 = fig.add_axes([0.005, 0.08, 0.70, 0.84])
    ax2 = fig.add_axes([0.715, 0.08, 0.28, 0.84])
    c1 = Canvas(b, ax=ax1, fig=fig, title="LAY-05: DRC violations by type (position of the first item); the four errors ringed")
    c1.base()
    colours = {"solder_mask_bridge": AMBER, "lib_footprint_issues": "#94a3b8", "isolated_copper": TEAL, "clearance": RED,
               "nonmirrored_text_on_back_layer": BLUE}
    for t, p in sorted(pts.items(), key=lambda kv: -len(kv[1])):
        ax1.scatter([q[0] for q in p], [q[1] for q in p], s=7 if t != "clearance" else 18, c=colours.get(t, "#555"), zorder=6, lw=0, label=f"{t} ({len(p)} with a position)")
    for p in errs:
        ax1.add_patch(Circle(p, 1.6, fc="none", ec=RED, lw=1.4, zorder=9))
    h, lab = ax1.get_legend_handles_labels()
    fig.legend(h, lab, loc="lower left", bbox_to_anchor=(0.01, 0.003), fontsize=7.5, frameon=False, ncol=3, markerscale=2.5)
    z1 = b.footprints["Z1"].at
    box = (z1[0] - 6.5, z1[1] - 3.5, z1[0] + 6.5, z1[1] + 3.5)
    c2 = Canvas(b, box=box, ax=ax2, fig=fig, title="coupler Z1: its polygon against the port-4 stub", pad=0.0)
    c2.base()
    c2.nets(["Net-(R17-Pad2)"], BLUE, z=5)
    c2.part("Z1", ORANGE, "Z1", fill=False, margin=0.1, fs=7)
    for p in errs:
        if c2.inside(p):
            ax2.add_patch(Circle(p, 0.35, fc="none", ec=RED, lw=1.2, zorder=9))
    ax2.text(0.02, 0.02, "ERC: 1 error (GND power pin, schematic side)\nnot on the board", transform=ax2.transAxes, fontsize=7,
             bbox=dict(fc="white", ec="#cbd5e1", pad=2), zorder=20)
    return _save(type("C", (), {"fig": fig})(), "lay05_rules.png")


def lay05_jlc(m: dict, data: dict) -> pathlib.Path:
    b = m["board"]
    vias = b.vias
    groups = {}
    for v in vias:
        groups.setdefault((round(v.size, 3), round(v.drill, 3)), []).append(v)
    c = Canvas(b, title="LAY-05: the vias of the board by land and hole (JLC charges extra under 0.45 mm land for a 0.2 or 0.25 mm hole), narrowest tracks in red")
    c.base(tracks=True, pads=True, alpha=0.6)
    cols = [BLUE, TEAL, ORANGE, "#7c3aed"]
    items = []
    for (col, ((size, drill), vs)) in zip(cols, sorted(groups.items(), key=lambda kv: -len(kv[1]))):
        c.ax.scatter([v.at[0] for v in vs], [v.at[1] for v in vs], s=max(2.0, (size * c.ppm) ** 2 * 0.9), c=col, zorder=6, lw=0)
        items.append((col, f"via land {size} mm, hole {drill} mm: {len(vs)}"))
    narrow = min(t.width for t in b.tracks)
    segs = [[t.start, t.end] for t in b.tracks if abs(t.width - narrow) < 1e-6]
    if segs:
        c.ax.add_collection(LineCollection(segs, colors=RED, linewidths=max(1.2, 0.25 * c.ppm), zorder=7))
    items.append((RED, f"narrowest track {narrow:.4f} mm (JLC minimum 0.09 mm): {len(segs)} segments"))
    c.legend(items, fs=7.2)
    return _save(c, "lay05_jlc.png")


# --------------------------------------------------------------------------------------------------------- LAY-06
def lay06(m: dict, data: dict) -> pathlib.Path:
    b = m["board"]
    dec = m["decoupling"]
    per: dict[str, set] = {}
    for r in dec["rows"]:
        per.setdefault(r["ref"], set()).add(r["verdict"])
    c = Canvas(b, title="LAY-06: power pins against the datasheet's capacitor (red: differs; 6 mm circles drawn round the differing pins)")
    c.base(alpha=0.9)
    for ref, vs in sorted(per.items()):
        col = RED if "differs" in vs else GREEN if "meets" in vs else "#64748b" if "no_limit" in vs else "#9ca3af"
        c.part(ref, col, ref if "differs" in vs or ref in ("U30", "U21", "U23") else None, margin=0.25, fs=7)
    for r in dec["rows"]:
        if r["verdict"] == "differs":
            fp = b.footprints[r["ref"]]
            pad = next(p for p in fp.pads if p.number == r["pin"])
            c.ax.add_patch(Circle(pad.at, dec["radius_mm"], fc="none", ec=RED, ls="--", lw=0.8, zorder=9))
            for cap in r["within"]:
                cf = b.footprints.get(cap["ref"])
                if cf:
                    c.part(cap["ref"], BLUE, None, fill=True, margin=0.1)
    c.legend([(RED, "a pin differs from the datasheet"), (GREEN, "all pins with a value meet it"), ("#64748b", "datasheet gives no value"),
              ("#9ca3af", "no geometry yet"), (BLUE, "capacitor within 6 mm of a differing pin")], loc="lower left", fs=7)
    return _save(c, "lay06_decoupling.png")


# --------------------------------------------------------------------------------------------------------- LAY-07
def lay07(m: dict, data: dict) -> list[pathlib.Path]:
    b = m["board"]
    rows = m["pads"]["rows"]
    per: dict[str, set] = {}
    for r in rows:
        per.setdefault(r["ref"], set()).add(r["verdict"])
    c = Canvas(b, title="LAY-07: exposed-pad parts by verdict (red: a flagged item; amber: land pattern differs; green: meets)")
    c.base(alpha=0.9)
    for ref, vs in sorted(per.items()):
        col = RED if "flag" in vs else AMBER if "differs" in vs else GREEN
        c.part(ref, col, ref, margin=0.3, fs=7)
    c.legend([(RED, "a flagged item"), (AMBER, "land pattern differs from the datasheet's"), (GREEN, "meets, or no datasheet value")], fs=7.5)
    p1 = _save(c, "lay07_pads.png")
    fig = plt.figure(figsize=(12.5, 3.7), dpi=DPI)
    flagged = [("U1", "U1 ADF4158: pad clearance and via hole"), ("U14", "U14 QPA9501: vias in the exposed pad"), ("U40", "U40 W25Q128JV: vias in the exposed pad")]
    for i, (ref, what) in enumerate(flagged):
        a = fig.add_axes([0.01 + i * 0.33, 0.02, 0.31, 0.84])
        box = _box_of(b, [ref], 1.2)
        cv = Canvas(b, box=box, ax=a, fig=fig, pad=0.0)
        cv.base(tracks=False)
        for v in b.vias:
            if cv.inside(v.at):
                a.add_patch(Circle(v.at, v.size / 2, fc="#f4c7c3", ec=RED, lw=0.6, zorder=8))
                a.add_patch(Circle(v.at, v.drill / 2, fc="white", ec="none", zorder=9))
        cv.part(ref, RED, None, fill=False, margin=0.05, lw=0.8)
        a.set_title(what, fontsize=8.5, color=NAVY, loc="left")
    p2 = _save(type("C", (), {"fig": fig})(), "lay07_flags.png")
    return [p1, p2]


# --------------------------------------------------------------------------------------------------------- LAY-08
def lay08_switch(m: dict, data: dict) -> pathlib.Path:
    b = m["board"]
    pl = m["placement"]
    rf = set(m["lines"]["nets"])
    ifn = set(pl["ground"]["if_nets"])
    sw = [s["net"] for s in pl["switch_nodes"]]
    c = Canvas(b, title="LAY-08: buck switch nodes (red) against RF (blue) and IF (green) copper")
    c.base(alpha=0.9)
    c.nets(rf, BLUE, extra=0.25)
    c.nets(ifn, GREEN, extra=0.15)
    c.nets(sw, RED, extra=0.2, z=7)
    for s in pl["switch_nodes"]:
        c.part(s["ref"], RED, s["ref"], fill=False, margin=0.3, fs=7.5)
    for ref in ("L5", "L6", "L7"):
        c.part(ref, "#94a3b8", ref, fill=False, margin=0.2, fs=6.5)
    tx = ["node   area mm2  nearest RF mm  nearest IF mm"]
    for s in pl["switch_nodes"]:
        tx.append(f"{s['ref']}   {s['area_mm2']:7.1f}  {s['gaps']['RF']['nearest_plan']['plan_mm']:9.1f}  {s['gaps']['IF']['nearest_plan']['plan_mm']:12.1f}")
    c.note("\n".join(tx) + "\nL5 to L7: footprint on the board (SRR6040A) differs from the netlist's", xy=(0.012, 0.03), fs=7)
    c.legend([(RED, "switch nodes of U17, U18, U19"), (BLUE, "RF nets"), (GREEN, "IF nets")], loc="lower right", fs=7.5)
    return _save(c, "lay08_switch.png")


def lay08_ground(m: dict, data: dict) -> pathlib.Path:
    b = m["board"]
    pl = m["placement"]
    rf = set(m["lines"]["nets"])
    ifn = set(pl["ground"]["if_nets"])
    c = Canvas(b, title="LAY-08: breaks of the ground plane under RF and IF lines (each ring one break of 0.1 mm or more)")
    c.base(alpha=0.9)
    c.nets(rf, "#8fb3ea", extra=0.15)
    c.nets(ifn, "#9bd0a8", extra=0.1)
    for br in pl["ground"]["breaks"]:
        col = GREEN if br["verdict"] == "explained" else RED
        edge = BLUE if br["kind"] == "RF" else TEAL
        c.ax.add_patch(Circle(br["at"], 0.7, fc="none", ec=edge, lw=1.3, zorder=9))
        c.ax.add_patch(Circle(br["at"], 0.18, fc=col, ec="none", zorder=10))
    c.legend([(BLUE, "break under an RF line"), (TEAL, "break under an IF line"), (GREEN, "explained: RF, plane void of an SMA launch or RF via (LAY-03); IF, antipad of the net's own via"),
              (RED, "not explained")], loc="lower left", fs=7)
    g = data["rows"]
    c.note(f"RF: {g['ground_rf']['breaks']} breaks, {g['ground_rf']['typ']:.2f} mm over void, {g['ground_rf']['explained']} explained\n"
           f"IF: {g['ground_if']['breaks']} breaks, {g['ground_if']['typ']:.2f} mm over void, {g['ground_if']['explained']} explained",
           xy=(0.012, 0.18), fs=7)
    return _save(c, "lay08_ground.png")


# --------------------------------------------------------------------------------------------------------- LAY-09
def lay09(m: dict, data: dict) -> pathlib.Path:
    b = m["board"]
    ch = m["geometry"]["chains"]
    rx1 = {n for leg in ch["RX1"]["legs"] for n in leg["nets"]}
    rx2 = {n for leg in ch["RX2"]["legs"] for n in leg["nets"]}
    c = Canvas(b, title="LAY-09: RX1 and RX2 copper from the SMA to the mixer, and the three connectors")
    c.base(alpha=0.9)
    c.nets(rx1, BLUE, extra=0.3)
    c.nets(rx2, ORANGE, extra=0.3, z=6)
    for ref in ("P1", "P2", "U15"):
        c.part(ref, NAVY, {"P1": "P1 RX1", "P2": "P2 RX2", "U15": "U15 TX"}[ref], fill=False, margin=0.6, fs=7.5, lw=1.4)
    pos = {r: b.footprints[r].at for r in ("P1", "P2", "U15")}
    for pair, (a, bb) in {"U15-P2": ("U15", "P2"), "U15-P1": ("U15", "P1"), "P1-P2": ("P1", "P2")}.items():
        if pair == "U15-P1":
            continue
        pa, pb = pos[a], pos[bb]
        c.ax.annotate("", xy=pb, xytext=pa, arrowprops=dict(arrowstyle="<->", color="#475569", lw=0.9, shrinkA=14, shrinkB=14), zorder=9)
    sp = {x["pair"]: x for x in m["geometry"]["spacing"]["rows"]}
    mm = data["rows"]["rx_match"]
    c.note(f"RX1 copper {mm['rx1_length_mm']:.3f} mm, RX2 {mm['rx2_length_mm']:.3f} mm: difference {mm['delta_length_mm']:.4f} mm = {mm['typ']:.3f} deg at 5.8 GHz\n"
           f"pitch P1-P2 {sp['P1-P2']['pitch_mm']:.2f} mm, U15-P2 {sp['U15-P2']['pitch_mm']:.2f} mm, U15-P1 {sp['U15-P1']['pitch_mm']:.2f} mm (wavelength 51.7 mm)",
           xy=(0.012, 0.03), fs=7.5)
    c.legend([(BLUE, "RX1 chain (/RF1)"), (ORANGE, "RX2 chain (/RF2)")], loc="lower right", fs=7.5)
    return _save(c, "lay09_rx.png")


def draw_all(m: dict, data: dict) -> int:
    n = 0
    for fn in (lay01, lay02, lay03, lay04, lay05, lay05_jlc, lay06, lay07, lay08_switch, lay08_ground, lay09):
        out = fn(m, data)
        n += len(out) if isinstance(out, list) else 1
    return n


def main() -> int:
    from analysis.layout import survey

    res = survey.compute()
    print(f"drew {draw_all(res['models'], res['data'])} pictures into {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
