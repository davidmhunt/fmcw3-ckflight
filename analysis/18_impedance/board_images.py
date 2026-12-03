"""Annotated board images for the 18_impedance report and deck (rf-02 step 5).

The background is the board as KiCad draws it: `kicad-cli pcb export svg` (one copper layer, its silkscreen
and the board edge, black and white, page = board area), rasterised without a vector library: LibreOffice
turns the SVG into a PDF, Ghostscript into a grey PNG (the tool image has no SVG rasteriser). The
pixel to board-millimetre mapping is the board-edge bounding box read from the board file (checked against
the SVG's own size). On top, matplotlib draws every RF segment from the extract (data/extract_*.json)
in the colour of its impedance reading from data/impedance_*.csv.

Read only: nothing under kicad/ or kicad-1rx/ is written, KiCad need not be closed.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Circle  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import sexpr  # noqa: E402

BOARDS = {"2rx": ("kicad", "fmcw3"), "1rx": ("kicad-1rx", "fmcw3_1rx")}
SIDE_LAYERS = {"F": "F.Cu,F.SilkS,Edge.Cuts", "B": "B.Cu,B.SilkS,Edge.Cuts"}
DPI = 800  # raster resolution of the background (31 px per mm)

GREEN, RED, AMBER, BLUE, GREY, NAVY = "#2e7d32", "#c00000", "#e8a317", "#1565c0", "#8a8f98", "#012169"
CLASS_COLOUR = {"ok": GREEN, "out": RED, "stub": AMBER, "via": BLUE, "notfitted": GREY}
CLASS_TEXT = {"ok": "in tolerance (50 ohm +-10 %, 25 ohm per leg on balanced nets)",
              "out": "out of tolerance",
              "stub": "out of tolerance, under 0.01 wavelength (a stub)",
              "via": "layer-change via region (judged by the openEMS run)",
              "notfitted": "not fitted on this board"}


def die(msg: str):
    raise SystemExit(f"error: board_images.py: {msg}")


# ------------------------------------------------------------------------------------ the board file
def pcb_path(board: str) -> Path:
    d, stem = BOARDS[board]
    return ROOT / d / f"{stem}.kicad_pcb"


def edge_bbox(pcb: Path) -> list[float]:
    """Bounding box (x0, y0, x1, y1, mm) of everything drawn on Edge.Cuts in the board file."""
    tree = sexpr.parse(pcb.read_text())
    xs: list[float] = []
    ys: list[float] = []

    def pts(node):
        for key in ("start", "end", "mid", "center", "xy"):
            for c in sexpr.findall(node, key):
                xs.append(float(c[1]))
                ys.append(float(c[2]))
        for c in node:
            if isinstance(c, list) and c and c[0] in ("pts", "polygon"):
                pts(c)

    for item in tree:
        if not (isinstance(item, list) and item and item[0] in
                ("gr_line", "gr_arc", "gr_rect", "gr_circle", "gr_poly", "gr_curve")):
            continue
        lay = sexpr.find(item, "layer")
        if not lay or lay[1] != "Edge.Cuts":
            continue
        if item[0] == "gr_circle":  # centre and a point on the circle
            c, e = sexpr.find(item, "center"), sexpr.find(item, "end")
            r = ((float(e[1]) - float(c[1])) ** 2 + (float(e[2]) - float(c[2])) ** 2) ** 0.5
            xs += [float(c[1]) - r, float(c[1]) + r]
            ys += [float(c[2]) - r, float(c[2]) + r]
        else:
            pts(item)
    if not xs:
        die(f"{pcb}: no Edge.Cuts graphics")
    return [min(xs), min(ys), max(xs), max(ys)]


def svg_size_mm(svg: Path) -> tuple[float, float]:
    m = re.search(r'width="([\d.]+)mm"\s+height="([\d.]+)mm"', svg.read_text(errors="ignore")[:2000])
    if not m:
        die(f"{svg}: no mm size in the header")
    return float(m.group(1)), float(m.group(2))


# ------------------------------------------------------------------------------------ the background
def _tool(name: str) -> str:
    exe = shutil.which(name)
    if not exe and name == "soffice":
        exe = shutil.which("libreoffice")
    if not exe:
        die(f"{name} not found (run through ./run: the tool image has kicad-cli, LibreOffice and Ghostscript)")
    return exe


def render_side(board: str, side: str, cache: Path) -> tuple[Path, list[float]]:
    """Grey PNG of one side of a board (copper dark, white clearances), and the board-edge box it covers.
    Cached in `cache` against the board file's modification time."""
    cache.mkdir(parents=True, exist_ok=True)
    pcb = pcb_path(board)
    png = cache / f"bg_{board}_{side}.png"
    meta = cache / f"bg_{board}_{side}.json"
    stamp = {"mtime": pcb.stat().st_mtime, "dpi": DPI, "layers": SIDE_LAYERS[side]}
    if png.is_file() and meta.is_file():
        old = json.loads(meta.read_text())
        if {k: old.get(k) for k in stamp} == stamp:
            return png, old["bbox"]
    bbox = edge_bbox(pcb)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        tmp_p = Path(tmp)
        svg = tmp_p / "board.svg"
        r = subprocess.run([_tool("kicad-cli"), "pcb", "export", "svg", "--mode-single", "--layers",
                            SIDE_LAYERS[side], "--page-size-mode", "2", "--exclude-drawing-sheet",
                            "--black-and-white", "-o", str(svg), str(pcb)], capture_output=True, text=True)
        if r.returncode or not svg.is_file():
            die(f"kicad-cli pcb export svg failed on {pcb.name}: {r.stderr.strip()[-300:]}")
        sw, sh = svg_size_mm(svg)
        # the SVG page is the board area: the edge box plus at most the line width of the edge
        if abs(sw - (bbox[2] - bbox[0])) > 0.4 or abs(sh - (bbox[3] - bbox[1])) > 0.4:
            die(f"{pcb.name}: edge box {bbox[2] - bbox[0]:.2f} x {bbox[3] - bbox[1]:.2f} mm does not match the "
                f"SVG page {sw:.2f} x {sh:.2f} mm")
        bbox = [bbox[0] - (sw - (bbox[2] - bbox[0])) / 2, bbox[1] - (sh - (bbox[3] - bbox[1])) / 2,
                bbox[0] + (sw + (bbox[2] - bbox[0])) / 2, bbox[1] + (sh + (bbox[3] - bbox[1])) / 2]
        r = subprocess.run([_tool("soffice"), f"-env:UserInstallation={(tmp_p / 'profile').as_uri()}",
                            "--headless", "--convert-to", "pdf", "--outdir", str(tmp_p), str(svg)],
                           capture_output=True, text=True)
        pdf = tmp_p / "board.pdf"
        if r.returncode or not pdf.is_file():
            die(f"LibreOffice could not turn the SVG into a PDF: {r.stderr.strip()[-300:]}")
        r = subprocess.run([_tool("gs"), "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pnggray", f"-r{DPI}",
                            "-dGraphicsAlphaBits=4", f"-sOutputFile={png}", str(pdf)],
                           capture_output=True, text=True)
        if r.returncode or not png.is_file():
            die(f"Ghostscript failed: {r.stderr.strip()[-300:]}")
    meta.write_text(json.dumps({**stamp, "bbox": bbox}))
    return png, bbox


_IMG_CACHE: dict[Path, np.ndarray] = {}


def load_bg(png: Path) -> np.ndarray:
    if png not in _IMG_CACHE:
        img = plt.imread(str(png))
        if img.ndim == 3:
            img = img[..., 0]
        _IMG_CACHE[png] = 1.0 - 0.45 * (1.0 - img.astype(np.float32))  # copper a mid grey, so colours stand out
    return _IMG_CACHE[png]


# ------------------------------------------------------------------------------------ drawing
def seg_class(rows: list[dict]) -> str:
    """Colour class of one segment from its impedance rows (pieces)."""
    if rows and all(r["status"] == "not fitted" for r in rows):
        return "notfitted"
    cls = "ok"
    for r in rows:
        if r["kind"] == "via region":
            cls = cls if cls != "ok" else "via"
            continue
        if r["flag"] == "True":
            if r["negligible"] == "True":
                cls = "stub" if cls in ("ok", "via") else cls
            else:
                cls = "out"
    return cls


def net_segments(extract: dict, net: str) -> list[dict]:
    for n in extract["nets"]:
        if n["net"] == net:
            return n["segments"]
    die(f"net {net} not in the extract")


def net_pads(extract: dict, net: str) -> list[dict]:
    for n in extract["nets"]:
        if n["net"] == net:
            return n["pads"]
    return []


def net_vias(extract: dict, net: str) -> list[dict]:
    for n in extract["nets"]:
        if n["net"] == net:
            return n["vias"]
    return []


def nets_bbox(extract: dict, nets: list[str], pad: float = 2.0, min_span: float = 9.0) -> list[float]:
    xs, ys = [], []
    for net in nets:
        for s in net_segments(extract, net):
            xs += [s["start"][0], s["end"][0]]
            ys += [s["start"][1], s["end"][1]]
        for p in net_pads(extract, net):
            xs.append(p["at"][0])
            ys.append(p["at"][1])
    x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    if x1 - x0 < min_span:
        c = (x0 + x1) / 2
        x0, x1 = c - min_span / 2, c + min_span / 2
    if y1 - y0 < min_span:
        c = (y0 + y1) / 2
        y0, y1 = c - min_span / 2, c + min_span / 2
    return [x0, y0, x1, y1]


def short(net: str) -> str:
    m = re.fullmatch(r"Net-\((.*)\)", net)
    return m.group(1) if m else net


def z_text(rows: list[dict]) -> str:
    zs = [float(r["z_jlc_ohm"]) for r in rows if r["z_jlc_ohm"] not in ("", None) and r["kind"] != "via region"]
    if not zs:
        return "via region"
    lo, hi = min(zs), max(zs)
    return f"{lo:.0f} ohm" if round(lo) == round(hi) else f"{lo:.0f} to {hi:.0f} ohm"


class Panel:
    """One view: a side of the board, a box in board mm, the nets drawn in it."""

    def __init__(self, side: str, box: list[float], nets: list[str], title: str = ""):
        self.side, self.box, self.nets, self.title = side, box, nets, title


def draw_panel(ax, board: str, panel: Panel, extract: dict, rows_by_seg: dict, numbers: dict, cache: Path,
               width_in: float, refs: bool = True, min_lw: float = 1.6) -> None:
    png, bb = render_side(board, panel.side, cache)
    img = load_bg(png)
    ax.imshow(img, cmap="gray", vmin=0.0, vmax=1.0, extent=(bb[0], bb[2], bb[3], bb[1]), interpolation="bilinear",
              zorder=0)
    x0, y0, x1, y1 = panel.box
    ax.set_xlim(x0, x1)
    ax.set_ylim(y1, y0)
    ax.set_aspect("equal")
    ax.axis("off")
    pt_per_mm = width_in * 72.0 / (x1 - x0)
    layer = "F.Cu" if panel.side == "F" else "B.Cu"
    labelled = set()
    for net in panel.nets:
        segs = net_segments(extract, net)
        for i, s in enumerate(segs):
            cls = seg_class(rows_by_seg.get((net, i), []))
            col = CLASS_COLOUR[cls]
            on_side = s["layer"] == layer
            lw = max(s["width_mm"] * pt_per_mm, min_lw)
            if on_side:
                ax.plot([s["start"][0], s["end"][0]], [s["start"][1], s["end"][1]], color=col, lw=lw,
                        solid_capstyle="butt", alpha=0.9, zorder=4, ls="-" if cls != "notfitted" else (0, (3, 2)))
            else:  # on the other layer: a thin ghost line, so the track can be followed through the via
                ax.plot([s["start"][0], s["end"][0]], [s["start"][1], s["end"][1]], color=col, lw=1.0,
                        ls=(0, (2, 2)), alpha=0.7, zorder=3)
        for v in net_vias(extract, net):
            ax.add_patch(Circle(tuple(v["at"]), v["size_mm"] / 2, fill=False, ec=NAVY, lw=1.2, zorder=6))
        if refs:
            for p in net_pads(extract, net):
                if p["ref"] in labelled or not (x0 < p["at"][0] < x1 and y0 < p["at"][1] < y1):
                    continue
                labelled.add(p["ref"])
                ax.text(p["at"][0], p["at"][1] - 0.5, p["ref"], fontsize=7, fontweight="bold", color="#222222",
                        ha="center", va="bottom", zorder=8,
                        bbox=dict(boxstyle="round,pad=0.08", fc="white", ec="none", alpha=0.8))
        # the net's number on its longest segment on this side
        cand = [(s["length_mm"], s) for s in segs if s["layer"] == layer] or [(s["length_mm"], s) for s in segs]
        _, s = max(cand, key=lambda t: t[0])
        mx, my = (s["start"][0] + s["end"][0]) / 2, (s["start"][1] + s["end"][1]) / 2
        n = numbers.get(net)
        if n is not None and x0 < mx < x1 and y0 < my < y1:
            off = 0.9 * (1 if n % 2 else -1)
            ax.annotate(str(n), (mx, my), xytext=(mx + off * 0.0, my + off), ha="center", va="center", fontsize=8,
                        fontweight="bold", color="white", zorder=9,
                        bbox=dict(boxstyle="circle,pad=0.18", fc=NAVY, ec="white", lw=0.8),
                        arrowprops=dict(arrowstyle="-", color=NAVY, lw=0.8, shrinkA=0, shrinkB=0))
    if panel.title:
        ax.set_title(panel.title, fontsize=10, color="#333333", loc="left")


def legend_text(ax, entries: list[tuple[int, str, str, str]], classes: set[str], title: str = "",
                step: float = 0.055) -> None:
    """entries: (number, net, reading, class). Drawn as text lines in an empty axes; `step` is the line
    pitch as a fraction of the axes height."""
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    y = 0.99
    if title:
        ax.text(0.0, y, title, fontsize=9.5, fontweight="bold", color="#333333", va="top")
        y -= step * 1.3
    for n, net, reading, cls in entries:
        ax.text(0.0, y, str(n), fontsize=8, fontweight="bold", color="white", ha="center", va="center",
                bbox=dict(boxstyle="circle,pad=0.18", fc=NAVY, ec="none"))
        ax.text(0.07, y, f"{short(net)}", fontsize=8.5, color="#222222", va="center")
        ax.text(0.99, y, reading, fontsize=8.5, color=CLASS_COLOUR[cls], va="center", ha="right", fontweight="bold")
        y -= step
    y -= step * 0.5
    for cls in ("ok", "out", "stub", "via", "notfitted"):
        if cls in classes:
            ax.plot([0.0, 0.05], [y, y], color=CLASS_COLOUR[cls], lw=3, transform=ax.transData)
            ax.text(0.07, y, CLASS_TEXT[cls], fontsize=7.5, color="#444444", va="center")
            y -= step * 0.9


def net_class(rows: list[dict]) -> str:
    """Worst class over a net's rows: out, stub, via, ok; notfitted when all rows are."""
    classes = []
    by_seg: dict = {}
    for r in rows:
        by_seg.setdefault(r["seg"], []).append(r)
    for rr in by_seg.values():
        classes.append(seg_class(rr))
    for c in ("notfitted", "out", "stub", "via"):
        if c in classes:
            return c if c != "notfitted" or all(x == "notfitted" for x in classes) else "ok"
    return "ok"


def group_figure(board: str, panels: list[Panel], extract: dict, rows_by_net: dict, rows_by_seg: dict,
                 out: Path, cache: Path, title: str = "", W: float = 12.6, legend_w: float = 3.9,
                 max_h: float = 5.4) -> list[str]:
    """One figure: the panels side by side, a legend on the right. Returns the nets drawn, numbered 1.. in order."""
    nets: list[str] = []
    for p in panels:
        for n in p.nets:
            if n not in nets:
                nets.append(n)
    numbers = {n: i + 1 for i, n in enumerate(nets)}
    avail = W - legend_w - 0.2
    aspects = [(p.box[3] - p.box[1]) / (p.box[2] - p.box[0]) for p in panels]
    sizes = []
    for a in aspects:  # panels share the available width; shrink one that would be taller than allowed
        w = avail / len(panels)
        h = w * a
        if h > max_h:
            w, h = max_h / a, max_h
        sizes.append((w, h))
    legend_h = 0.3 * (len(nets) + 6) + 0.4
    H = max(max(h for _, h in sizes) + 0.45, legend_h)
    fig = plt.figure(figsize=(W, H))
    left = 0.1
    for p, (w, h) in zip(panels, sizes):
        ax = fig.add_axes([left / W, (H - 0.35 - h) / H, w / W, h / H])
        draw_panel(ax, board, p, extract, rows_by_seg, numbers, cache, width_in=w)
        left += w + 0.1
    lax = fig.add_axes([(W - legend_w) / W, 0.02, (legend_w - 0.1) / W, 0.96])
    entries, classes = [], set()
    for n in nets:
        rr = rows_by_net.get(n, [])
        c = net_class(rr)
        classes.add(c)
        entries.append((numbers[n], n, z_text(rr) if c != "notfitted" else "not fitted", c))
    legend_text(lax, entries, classes, title or "Net: impedance read on JLC06161H-3313", step=0.3 / (H * 0.96))
    fig.savefig(out, dpi=170)
    plt.close(fig)
    return nets


def whole_board_figure(board: str, extract: dict, rows_by_seg: dict, group_boxes: dict, out: Path, cache: Path,
                       title: str) -> None:
    png, bb = render_side(board, "F", cache)
    W = 6.4
    h = W * (bb[3] - bb[1]) / (bb[2] - bb[0])
    Ht = h + 0.75
    fig = plt.figure(figsize=(W, Ht))
    ax = fig.add_axes([0.0, 0.4 / Ht, 1.0, h / Ht])
    panel = Panel("F", [bb[0], bb[1], bb[2], bb[3]], [n["net"] for n in extract["nets"]])
    draw_panel(ax, board, panel, extract, rows_by_seg, {}, cache, width_in=W, refs=False, min_lw=1.5)
    for name, box in group_boxes.items():
        ax.text((box[0] + box[2]) / 2, box[1] - 0.8, name, fontsize=8, fontweight="bold", color=NAVY, ha="center",
                va="bottom", zorder=9, bbox=dict(boxstyle="round,pad=0.12", fc="white", ec=NAVY, lw=0.6, alpha=0.9))
    classes = {seg_class(r) for r in rows_by_seg.values()}
    fig.text(0.01, 1 - 0.05 / Ht, title, fontsize=10, fontweight="bold", color="#333333", va="top")
    x = 0.01
    for c in ("ok", "out", "stub", "via", "notfitted"):
        if c in classes:
            fig.patches.append(plt.Rectangle((x, 0.17 / Ht), 0.025, 0.1 / Ht, transform=fig.transFigure,
                                             fc=CLASS_COLOUR[c], ec="none"))
            lab = {"ok": "in tolerance", "out": "out of tolerance", "stub": "stub under 0.01 wavelength",
                   "via": "via region", "notfitted": "not fitted"}[c]
            fig.text(x + 0.03, 0.22 / Ht, lab, fontsize=7.5, va="center", color="#333333")
            x += 0.04 + 0.0085 * len(lab)
    fig.savefig(out, dpi=170)
    plt.close(fig)
