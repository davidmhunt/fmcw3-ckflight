"""Shared picture helpers for the analysis decks (ana-10): a schematic crop and a board picture with chosen
references highlighted, and a circuit diagram drawn from a committed SPICE netlist or LTspice schematic.

The schematic and board readers are the ones of deck 13 and are imported from there, not written again:
`analysis/13_parts_final/sch_geom.py` (the sheet files as s-expressions, `kicad-cli sch export pdf` and
Ghostscript) and `analysis/13_parts_final/board_geom.py` (pcbnew under the KiCad Python, read only; the board
drawing is `figures.draw_board` of that analysis). Nothing under kicad/ is written.

Functions (all return a dict that says what was drawn, so a test can check it):
    sch_crop(root_sch, refs, out, cache_dir, margin=12.0, title="")      PNG of the sheet that holds `refs`,
        cropped around them, each placed unit boxed in red
    board_picture(pcb, refs, out, cache_dir, title="", zoom=None)         PNG of the board (top view), the
        footprints `refs` red and labelled; `zoom` = half width in mm of a close-up around them
    circuit_diagram(path, out, labels=None, title="", group_parallel=False)   PNG of a ladder circuit read from a
        `.cir` or `.asc`; `labels` maps an element name to the KiCad refdes (or the words) it stands for;
        `group_parallel` draws parallel parts of one value as one symbol naming them all

Command line (through ./run; the board picture needs pcbnew, so `./run --native` or the tools image):
    ./run uv run python tools/pictures.py sch    kicad/fmcw3.kicad_sch OUT.png REF [REF ...] [--cache DIR]
    ./run --native uv run python tools/pictures.py board  kicad/fmcw3.kicad_pcb OUT.png REF [REF ...] [--cache DIR] [--zoom MM]
    ./run uv run python tools/pictures.py circuit analysis/31_power/sim/hotplug_input.cir OUT.png [NAME=LABEL ...]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
P13 = ROOT / "analysis" / "13_parts_final"
P17 = ROOT / "analysis" / "33_rf_chain"
RED, NAVY = "#C00000", "#012169"


def _load(name: str, path: Path):
    """Import a module from a file under its own name (the analysis folders are not packages)."""
    if name in sys.modules:
        return sys.modules[name]
    for d in (str(path.parent), str(ROOT / "parts"), str(ROOT / "tools")):
        if d not in sys.path:
            sys.path.append(d)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def sch_geom():
    return _load("sch_geom", P13 / "sch_geom.py")


def _fig13():
    return _load("par13_figures", P13 / "figures.py")


# ===================================================================================== schematic crop
def sch_crop(root_sch, refs, out, cache_dir, margin: float = 12.0, title: str = "") -> dict:
    """The sheet of `root_sch` that holds every ref in `refs`, cropped around them, each placed unit boxed in red.
    The PDF and its page render are cached in `cache_dir`. Raises KeyError when a ref is not on the schematic or
    the refs are on different sheets, and SystemExit when a ref is not printed on the page found."""
    refs = [refs] if isinstance(refs, str) else list(refs)
    sg = sch_geom()
    proj = sg.Project(Path(root_sch), Path(cache_dir))
    inst = proj.instance_of(refs)
    page = proj.pdf_page(inst)
    missing = [r for r in refs if not proj.printed(r, page)]
    if missing:
        raise SystemExit(f"error: {', '.join(missing)} not printed on PDF page {page} ({inst.name})")
    boxes = [p for p in proj.placed() if p.instance.path == inst.path and p.ref in refs]
    img = plt.imread(str(proj.render(page)))
    pw, ph = proj.paper_mm(inst)
    k = img.shape[1] / pw                                   # px per mm
    x0, y0 = max(min(b.box[0] for b in boxes) - margin, 0.0), max(min(b.box[1] for b in boxes) - margin, 0.0)
    x1, y1 = min(max(b.box[2] for b in boxes) + margin, pw), min(max(b.box[3] for b in boxes) + margin, ph)
    fig, ax = plt.subplots(figsize=(11.0, max(3.0, min(7.0, 11.0 * (y1 - y0) / (x1 - x0)))))
    ax.imshow(img[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)])
    for b in boxes:
        a, b_, c, d = b.box
        ax.add_patch(Rectangle(((a - x0) * k - 6, (b_ - y0) * k - 6), (c - a) * k + 12, (d - b_) * k + 12,
                               fill=False, ec=RED, lw=1.8))
    ax.set_title(title or f"Sheet {inst.name}, boxed: {', '.join(refs)}", fontsize=10, color="#333333")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)
    return {"sheet": inst.file.name, "instance": inst.name, "pdf_page": page, "refs": sorted({b.ref for b in boxes}),
            "units": len(boxes), "out": str(out)}


# ===================================================================================== board picture
def pcbnew_python() -> str:
    for exe in (sys.executable, "/usr/bin/python3", shutil.which("python3") or ""):
        if exe and subprocess.run([exe, "-c", "import pcbnew"], capture_output=True).returncode == 0:
            return exe
    raise SystemExit("error: no Python with pcbnew found (KiCad 10 natively, or the fmcw3-tools image): "
                     "run through ./run")


def board_geometry(pcb, cache_dir) -> dict:
    """The board's geometry (outline, footprints, pads) from board_geom.py under the KiCad Python, cached."""
    pcb, cache = Path(pcb), Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    out = cache / f"board_{pcb.stem}.json"
    script = P13 / "board_geom.py"
    if not out.is_file() or out.stat().st_mtime < max(pcb.stat().st_mtime, script.stat().st_mtime):
        r = subprocess.run([pcbnew_python(), str(script), str(pcb), str(out)], capture_output=True, text=True)
        if r.returncode or not out.is_file():
            raise SystemExit(f"error: board_geom.py failed on {pcb}: {r.stderr.strip()[-400:]}")
    g = json.loads(out.read_text())
    g["by_ref"] = {f["ref"]: f for f in g["footprints"]}
    return g


def board_picture(pcb, refs, out, cache_dir, title: str = "", zoom: float | None = None) -> dict:
    """Top view of the board with the footprints `refs` in red (boxed, labelled). With `zoom` (half width, mm) a
    second panel shows a close-up around them with every reference printed."""
    refs = [refs] if isinstance(refs, str) else list(refs)
    f13 = _fig13()
    g = board_geometry(pcb, cache_dir)
    absent = [r for r in refs if r not in g["by_ref"] or not g["by_ref"][r]["pads"]]
    if absent:
        raise KeyError(f"{', '.join(absent)}: no footprint with pads on {Path(pcb).name}")
    boxes = [f13.fp_box(g, r) for r in refs]
    if zoom:
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.5, 5.2), gridspec_kw=dict(width_ratios=[1.55, 1]))
    else:
        fig, a1 = plt.subplots(figsize=(11.5, 5.4))
    f13.draw_board(a1, g, refs, labels=False)
    for r, (x0, y0, x1, y1) in zip(refs, boxes):
        a1.text((x0 + x1) / 2, y1 + 1.4, r, color=RED, fontsize=9, fontweight="bold", ha="center", va="top",
                zorder=9, bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9))
    a1.set_title(title or "Top view; boxed: " + ", ".join(refs), fontsize=10, color="#333333")
    if zoom:
        cx = (min(b[0] for b in boxes) + max(b[2] for b in boxes)) / 2
        cy = (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2
        a1.add_patch(Rectangle((cx - zoom, cy - zoom), 2 * zoom, 2 * zoom, fill=False, ec=NAVY, lw=1, ls="--", zorder=6))
        f13.draw_board(a2, g, refs, (cx - zoom, cx + zoom), (cy - zoom, cy + zoom), labels=False, ref_labels=True)
        a2.set_title("Close-up", fontsize=10, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)
    return {"refs": refs, "boxes": boxes, "out": str(out)}


# ===================================================================================== circuit diagram
def parse_circuit(path) -> dict:
    """{name: (kind, n1, n2, value)} of a SPICE netlist (`.cir`: comments and dot commands skipped) or an LTspice
    schematic (`.asc`: read from its geometry by analysis/33_rf_chain/passives_asc.py). kind is R, L, C or V."""
    path = Path(path)
    text = path.read_text()
    if path.suffix.lower() == ".asc":
        els, _ = _load("passives_asc", P17 / "passives_asc.py").parse_asc(text)
        return {k: (v[0], str(v[1]), str(v[2]), str(v[3])) for k, v in els.items()}
    els = {}
    for line in text.splitlines():
        t = line.split(None, 3)
        if len(t) < 4 or t[0].startswith(("*", ".")):
            continue
        if t[0][0].upper() not in "RLCV":
            raise ValueError(f"{path.name}: element {t[0]} is not an R, L, C or V")
        els[t[0]] = (t[0][0].upper(), t[1], t[2], t[3])
    return els


_SI = [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p")]
_UNIT = {"R": "ohm", "L": "H", "C": "F", "V": "V"}


def format_value(kind: str, value: str) -> str:
    """A value as the picture prints it: SI prefix and unit for a number, words for a pulse or a charge table."""
    v = str(value).strip()
    if v.startswith("Q=table"):
        return "DC-bias charge table"
    m = re.match(r"PULSE\(\s*(\S+)\s+(\S+)", v, re.I)
    if m:
        return f"step {m.group(1)} to {m.group(2)} V"
    try:
        x = float(v)
    except ValueError:
        return v
    for f, p in _SI:
        if abs(x) >= f * 0.9999:
            return f"{x / f:.4g} {p}{_UNIT[kind]}"
    return f"{x:.4g} {_UNIT[kind]}"


def _symbol(ax, kind: str, c: tuple, vertical: bool, plus_first: bool = True):
    """A two-terminal symbol of length 1.6 centred on c, drawn along y (vertical) or x."""
    import numpy as np
    L, w = 1.6, 0.34
    cx, cy = c

    def put(u, v, **kw):                      # u along the part, v across it
        u, v = np.asarray(u, float), np.asarray(v, float)
        x, y = (cx + v, cy + u) if vertical else (cx + u, cy + v)
        ax.plot(x, y, color="black", lw=1.6, solid_capstyle="butt", **kw)

    if kind == "R":
        us = np.array([-L / 2, -L / 2 + 0.2] + [-L / 2 + 0.2 + 0.2 * i for i in range(1, 6)] + [L / 2])
        vs = np.array([0, 0] + [w * (1 if i % 2 else -1) for i in range(1, 6)] + [0])
        put(us, vs)
    elif kind == "L":
        n = 4
        put([-L / 2, -L / 2 + 0.15], [0, 0])
        put([L / 2 - 0.15, L / 2], [0, 0])
        t = np.linspace(0, 1, 40)
        for i in range(n):
            lo = -L / 2 + 0.15 + (L - 0.3) * i / n
            put(lo + (L - 0.3) / n * t, 0.28 * np.sin(np.pi * t))
    elif kind == "C":
        put([-L / 2, -0.12], [0, 0])
        put([0.12, L / 2], [0, 0])
        put([-0.12, -0.12], [-0.45, 0.45])
        put([0.12, 0.12], [-0.45, 0.45])
    elif kind == "V":
        ax.add_patch(Circle((cx, cy), 0.55, fc="white", ec="black", lw=1.6, zorder=3))
        put([-L / 2, -0.55], [0, 0])
        put([0.55, L / 2], [0, 0])
        for sgn, ch in ((1, "+"), (-1, "-")):
            u = 0.27 * sgn * (1 if plus_first else -1)
            ax.text(cx + (0 if vertical else u), cy + (u if vertical else 0), ch, ha="center", va="center", fontsize=9,
                    zorder=4)


def circuit_diagram(path, out, labels: dict | None = None, title: str = "", group_parallel: bool = False) -> dict:
    """Draw a ladder circuit from a `.cir` or `.asc`: series parts (neither terminal on node 0) along the top rail,
    shunt parts (one terminal on node 0) hanging from it to the ground rail. Each part is labelled with the KiCad
    refdes (or words) of `labels[name]`, else its own name, and its value; each named net is printed on the rail.
    With `group_parallel`, shunt parts of one net with the same kind and value are drawn as one symbol whose label
    lists every name ("C60, C61 (2 in parallel)"): the picture stays as wide as a slide when a circuit has many.
    Returns {"elements": names drawn, "texts": every text on the figure, "nets": the nets in order}. Circuits that
    are not a ladder (a series part between nets that are not neighbours, or between two shunted ends) raise."""
    els = parse_circuit(path)
    labels = labels or {}
    series = {n: e for n, e in els.items() if "0" not in e[1:3]}
    shunt = {n: e for n, e in els.items() if "0" in e[1:3]}
    for n, e in shunt.items():
        if e[1] == "0" and e[2] == "0":
            raise ValueError(f"{n}: both terminals on node 0")
    # nets in rail order: from the first source's live net across the series parts
    start = next((e[2] if e[1] == "0" else e[1] for e in shunt.values() if e[0] == "V"), None)
    if start is None:
        start = next(iter(series.values()))[1] if series else next(iter(shunt.values()))[1]
    order = [start]
    left = dict(series)
    while left:
        hit = next((n for n, e in left.items() if order[-1] in e[1:3]), None)
        if hit is None:
            raise ValueError(f"not a ladder: {sorted(left)} do not continue from net {order[-1]}")
        e = left.pop(hit)
        order.append(e[2] if e[1] == order[-1] else e[1])
    live = {(e[2] if e[1] == "0" else e[1]) for e in shunt.values()}
    if live - set(order):
        raise ValueError(f"not a ladder: shunt parts on nets {sorted(live - set(order))} off the rail")
    by_net = {n: [k for k, e in shunt.items() if n in e[1:3]] for n in order}
    if group_parallel:          # one symbol per (kind, value, polarity) on a net
        for n in order:
            groups: dict = {}
            for k in by_net[n]:
                kind, a, b, val = els[k]
                groups.setdefault((kind, val, a != "0"), []).append(k)
            by_net[n] = list(groups.values())
    else:
        by_net = {n: [[k] for k in v] for n, v in by_net.items()}
    # x positions
    SH, GAP = 5.6, 5.2
    xs, cur = {}, 0.0
    for i, n in enumerate(order):
        xs[n] = cur
        cur += max(len(by_net[n]) - 1, 0) * SH
        if i < len(order) - 1:
            cur += GAP
    yg = -4.6
    fig, ax = plt.subplots(figsize=((0.6 * (cur + 7.7) if group_parallel else max(7.0, 0.95 * (cur + 5))), 4.6))
    drawn = []
    ax.plot([0, cur], [0, 0], color="black", lw=1.6, zorder=1)
    ax.plot([0, cur], [yg, yg], color="black", lw=1.6, zorder=1)
    ax.text(-0.5, yg, "0 V", ha="right", va="center", fontsize=9)
    for i, n in enumerate(order):
        ax.plot(xs[n], 0, "o", color="black", ms=4, zorder=3)
        ax.text(xs[n], 0.28, f"net {n}", ha="center", va="bottom", fontsize=8, color="#555555")
        for j, names in enumerate(by_net[n]):
            x = xs[n] + j * SH
            kind, a, b, val = els[names[0]]
            if j:
                ax.plot(x, 0, "o", color="black", ms=4, zorder=3)
            ax.plot([x, x], [0, yg], color="black", lw=1.6, zorder=1)
            ax.add_patch(Rectangle((x - 0.7, yg / 2 - 0.75), 1.4, 1.5,color="white", zorder=2))
            ax.plot(x, yg, "o", color="black", ms=4, zorder=3)
            _symbol(ax, kind, (x, (yg) / 2), True, plus_first=(a != "0"))
            name_text = ", ".join(str(labels.get(k, k)) for k in names)
            if len(names) > 1:
                name_text = f"{', '.join(str(labels.get(k, k)) for k in names[:3])},\n{', '.join(str(labels.get(k, k)) for k in names[3:])}" \
                    if len(names) > 3 else name_text
                name_text += f"\n({len(names)} in parallel)"
            ax.text(x + 0.55, yg / 2, f"{name_text}\n{format_value(kind, val)}", ha="left", va="center",
                    fontsize=9, bbox=dict(boxstyle="round,pad=0.2", fc="#f4f6fa", ec="#9aa3b2"))
            drawn.extend(names)
    xe = [xs[n] + max(len(by_net[n]) - 1, 0) * SH for n in order]
    for k, (kind, a, b, val) in series.items():
        ia, ib = order.index(a), order.index(b)
        if abs(ia - ib) != 1:
            raise ValueError(f"{k}: nets {a} and {b} are not neighbours on the rail")
        lo = min(ia, ib)
        c = (xe[lo] + xs[order[lo + 1]]) / 2
        ax.add_patch(Rectangle((c - 0.75, -0.02), 1.5, 0.04,color="white", zorder=2))
        _symbol(ax, kind, (c, 0), False)
        ax.text(c, 0.85, f"{labels.get(k, k)}\n{format_value(kind, val)}", ha="center", va="bottom", fontsize=9,
                bbox=dict(boxstyle="round,pad=0.2", fc="#f4f6fa", ec="#9aa3b2"))
        drawn.append(k)
    ax.set_xlim(-2.2, cur + 5.5)
    ax.set_ylim(yg - 1.0, 2.8)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title or Path(path).name, fontsize=10, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    texts = [t.get_text() for t in ax.texts]
    plt.close(fig)
    return {"elements": drawn, "texts": texts, "nets": order, "out": str(out)}


# ===================================================================================== command line
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sch")
    s.add_argument("root")
    s.add_argument("out")
    s.add_argument("refs", nargs="+")
    s.add_argument("--cache", default="build/pictures")
    s.add_argument("--margin", type=float, default=12.0)
    b = sub.add_parser("board")
    b.add_argument("pcb")
    b.add_argument("out")
    b.add_argument("refs", nargs="+")
    b.add_argument("--cache", default="build/pictures")
    b.add_argument("--zoom", type=float, default=None)
    c = sub.add_parser("circuit")
    c.add_argument("netlist")
    c.add_argument("out")
    c.add_argument("labels", nargs="*", help="NAME=LABEL, the refdes an element stands for")
    c.add_argument("--group", action="store_true", help="draw parallel parts of one value as one symbol")
    a = ap.parse_args()
    if a.cmd == "sch":
        r = sch_crop(a.root, a.refs, a.out, a.cache, a.margin)
    elif a.cmd == "board":
        r = board_picture(a.pcb, a.refs, a.out, a.cache, zoom=a.zoom)
    else:
        r = circuit_diagram(a.netlist, a.out, dict(x.split("=", 1) for x in a.labels), group_parallel=a.group)
        r.pop("texts")
    print(json.dumps(r, default=str))


if __name__ == "__main__":
    main()
