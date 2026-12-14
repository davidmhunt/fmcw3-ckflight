"""Figures for the final parts deck and report (par-13 step 5), ported from the Rev A mockup
(docs/references/par-13-revA/revA_figs.py) to read every value from the files on record.

Run by tools/build_report.py with this folder as the working directory (env FMCW_TARGETS names the
target set). Read only: nothing under kicad/ or kicad-1rx/ is written.

Inputs
    decisions.yaml         which figures and tables the items use (the decision register)
    figures.yaml           how each figure is drawn: board maps, previews, schematic crops, matrices,
                           charts, with record tokens for the numbers (see its header)
    kicad/, kicad-1rx/     boards (board_geom.py under the KiCad Python, for pcbnew) and sheets
                           (sch_geom.py: sheet files, kicad-cli PDF export, Ghostscript)
    parts/final_parts.csv, parts/inventory.csv, the par-14 snapshot, the target set,
    analysis/01_parts, 02_pa, 11_board_1rx, 12_rail_loads, 15_rx1_powerup build/ files

Outputs in build/
    <name>.png             every figure decisions.yaml names; <name>_1rx.png where the 1-RX board or
                           schematic differs from the 2-RX for the refs of a map or crop
    (writeup_gen.py adds the report text to facts.json: items_md, the outline and the appendix tables)
    tables/<key>_<n>.csv   the table slides of decisions.yaml (inline rows or rows from other analyses)
    figures.json           the manifest: figure -> file, kind, board, sources; 1-RX variants; tables;
                           figures reused from other analyses
    geom/                  board geometry JSON, the schematic PDFs and page renders (cache)
    plus the record tables of tables.py (appendices, facts.json)
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import matplotlib
import yaml

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUILD = HERE / "build"
GEOM = BUILD / "geom"
sys.path[:0] = [str(HERE), str(ROOT / "parts"), str(ROOT / "tools")]
import final_parts as fpr  # noqa: E402
import sch_geom  # noqa: E402
import targets as tg  # noqa: E402

PROJECTS = {"2rx": ("kicad", "fmcw3"), "1rx": ("kicad-1rx", "fmcw3_1rx")}
BOARD_LABEL = {"2rx": "2-RX (kicad/)", "1rx": "1-RX (kicad-1rx/)"}

NAVY, RED, GREY, GREEN, AMBER = "#012169", "#C00000", "#8a8f98", "#2e7d32", "#b26a00"
AMBER_FILL, AMBER_TEXT, BLUE, PURPLE = "#e8a317", "#8a5a00", "#1565c0", "#6a1b9a"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": "#999999",
                     "axes.spines.top": False, "axes.spines.right": False})
MATRIX_C = {"y": "#d8eed8", "p": "#fff0c7", "n": "#f6d0d0", "?": "#eeeeee"}


def die(msg: str):
    raise SystemExit(f"error: figures.py: {msg}")


# ===================================================================================== records
class Records:
    """The files on record, and the {token} lookups of figures.yaml."""

    def __init__(self, spec: dict, ts: dict):
        self.spec, self.ts = spec, ts
        self.parts = fpr.load_parts()
        self.inventory = fpr.load_inventory()
        self.snapshot = ROOT / spec["snapshot"] / "lines.csv"
        if not self.snapshot.is_file():
            die(f"par-14 snapshot {self.snapshot.relative_to(ROOT)} not found")
        self._snap = list(csv.DictReader(self.snapshot.open()))
        self._csv: dict[Path, list[dict]] = {}
        self.sch: dict[str, sch_geom.Project] = {}

    def csv_rows(self, p: Path) -> list[dict]:
        if p not in self._csv:
            if not p.is_file():
                die(f"{p.relative_to(ROOT)} not found (build that analysis first)")
            self._csv[p] = list(csv.DictReader(p.open(newline="")))
        return self._csv[p]

    def part(self, board: str, ref: str) -> dict:
        for r in self.parts:
            if r["board"] == board and ref in fpr.split_refs(r["refs"]):
                return r
        die(f"parts/final_parts.csv: no {board} row with {ref}")

    def project(self, board: str) -> sch_geom.Project:
        if board not in self.sch:
            d, stem = PROJECTS[board]
            self.sch[board] = sch_geom.Project(ROOT / d / f"{stem}.kicad_sch", GEOM / board)
        return self.sch[board]

    @staticmethod
    def _pick(value: str, idx: str | None) -> str:
        if idx is None or idx == "":
            return value.strip()
        items = [x.strip() for x in re.split(r"[,;]", value)]
        i = int(idx)
        if i >= len(items):
            die(f"item {i} of {value!r} does not exist")
        return items[i]

    def token(self, kind: str, args: list[str], board: str = "2rx") -> str:
        if kind == "choice":
            key, opt, col, *idx = args
            rows = self.csv_rows(ROOT / "analysis/01_parts/build" / f"choice_{key}.csv")
            for r in rows:
                vals = list(r.values())
                if vals[0].startswith(f"{opt}."):
                    return self._pick(vals[int(col)], idx[0] if idx else None)
            die(f"choice_{key}.csv: no option {opt}")
        if kind == "pa":
            n, col, *idx = args
            for r in self.csv_rows(ROOT / "analysis/02_pa/build/comparison.csv"):
                vals = list(r.values())
                if vals[0].startswith(f"{n}."):
                    return self._pick(vals[int(col)], idx[0] if idx else None)
            die(f"02_pa comparison.csv: no row {n}")
        if kind == "snap":
            b, ref, fld = args
            for r in self._snap:
                if r["board"] == b and ref in fpr.split_refs(r["refs"]):
                    return r[fld]
            die(f"par-14 snapshot: no {b} row with {ref}")
        if kind == "part":
            b, ref, fld = args
            return self.part(b, ref)[fld]
        if kind == "inv":
            mpn, fld = args[0], args[-1]
            mpn = ":".join(args[:-1])
            for r in self.inventory:
                if r["mpn"] == mpn:
                    return r[fld]
            die(f"parts/inventory.csv: no row {mpn}")
        if kind == "fact":
            an, key = args
            f = ROOT / "analysis" / an / "build/facts.json"
            if not f.is_file():
                die(f"{f.relative_to(ROOT)} not found (build that analysis first)")
            facts = json.loads(f.read_text())
            if key not in facts:
                die(f"{f.relative_to(ROOT)}: no fact {key}")
            return str(facts[key])
        if kind == "target":
            v = tg.value(self.ts, args[0])
            return f"{v:g}"
        if kind in ("value", "units"):
            ps = self.project(board).boxes(args[0])
            if not ps:
                die(f"{args[0]}: not on the {board} schematic")
            return ps[0].value if kind == "value" else str(len({p.unit for p in ps}))
        die(f"unknown token kind {kind!r}")

    def resolve(self, text, board: str = "2rx"):
        """Fill the {kind:args} tokens of a string (other types pass through)."""
        if not isinstance(text, str):
            return text

        def sub(m):
            parts = m.group(1).split(":")
            return self.token(parts[0], parts[1:], board)
        return re.sub(r"\{([a-z]+:[^{}]+)\}", sub, text)


def num(s) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", str(s).replace(",", ""))
    return float(m.group(0)) if m else None


# ===================================================================================== board geometry
def pcbnew_python() -> str:
    """A Python that imports pcbnew: this one, else the system Python KiCad installs into."""
    for exe in (sys.executable, "/usr/bin/python3", shutil.which("python3") or ""):
        if exe and subprocess.run([exe, "-c", "import pcbnew"], capture_output=True).returncode == 0:
            return exe
    die("no Python with pcbnew found (KiCad 10 natively, or the fmcw3-tools image): run through ./run")


def board_geometry(board: str) -> dict:
    d, stem = PROJECTS[board]
    pcb = ROOT / d / f"{stem}.kicad_pcb"
    out = GEOM / f"board_{board}.json"
    GEOM.mkdir(parents=True, exist_ok=True)
    newest = max(pcb.stat().st_mtime, (HERE / "board_geom.py").stat().st_mtime)
    if not out.is_file() or out.stat().st_mtime < newest:
        r = subprocess.run([pcbnew_python(), str(HERE / "board_geom.py"), str(pcb), str(out)],
                           capture_output=True, text=True)
        if r.returncode or not out.is_file():
            die(f"board_geom.py failed on {pcb.relative_to(ROOT)}: {r.stderr.strip()[-400:]}")
    g = json.loads(out.read_text())
    g["by_ref"] = {f["ref"]: f for f in g["footprints"]}
    return g


def fp_box(g: dict, ref: str):
    f = g["by_ref"].get(ref)
    if f is None or not f["pads"]:
        die(f"{ref}: no footprint with pads on {Path(g['board']).name}")
    ps = f["pads"]
    return (min(p[0] for p in ps), min(p[1] for p in ps), max(p[2] for p in ps), max(p[3] for p in ps))


def differs(g2: dict, g1: dict, refs) -> bool:
    """True when any ref is placed differently on the two boards (footprint, place, side, rotation)."""
    for r in refs:
        a, b = g2["by_ref"].get(r), g1["by_ref"].get(r)
        if (a is None) != (b is None):
            return True
        if a and any(a[k] != b[k] for k in ("fpid", "x", "y", "rot", "bottom")):
            return True
    return False


def draw_board(ax, g, targets, xlim=None, ylim=None, labels=True, ref_labels=False, extra=(), landmarks=None):
    xs = [p[0] for p in g["outline"]]
    ys = [p[1] for p in g["outline"]]
    ax.fill(xs, ys, color="#f7f8fa", zorder=0)
    ax.plot(xs + xs[:1], ys + ys[:1], color="#555555", lw=1.2, zorder=1)
    for f in g["footprints"]:
        if not f["pads"]:
            continue
        ref = f["ref"]
        hot, amb = ref in targets, ref in extra
        for x0, y0, x1, y1 in f["pads"]:
            col = RED if hot else (AMBER_FILL if amb else ("#e6e8ec" if f["bottom"] else "#b9bec7"))
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, color=col, lw=0, zorder=3 if hot or amb else 2))
        if ref_labels and not f["bottom"] and xlim and xlim[0] < f["x"] < xlim[1] and ylim[0] < f["y"] < ylim[1]:
            x0, y0, x1, y1 = fp_box(g, ref)
            ax.text((x0 + x1) / 2, (y0 + y1) / 2, ref, fontsize=9 if hot or amb else 6.5,
                    fontweight="bold" if hot or amb else "normal",
                    color=RED if hot else (AMBER_TEXT if amb else "#555555"), ha="center", va="center", zorder=8,
                    bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.75) if hot or amb else None)
    boxes = []
    for t in targets:
        x0, y0, x1, y1 = fp_box(g, t)
        boxes.append((x0, y0, x1, y1))
        pad = 0.6 if ref_labels else 1.0
        ax.add_patch(Rectangle((x0 - pad, y0 - pad), x1 - x0 + 2 * pad, y1 - y0 + 2 * pad, fill=False,
                               ec=RED, lw=2.0, zorder=5))
    if labels:
        for ref, lab in (landmarks or {}).items():
            if ref in targets or ref not in g["by_ref"] or not g["by_ref"][ref]["pads"]:
                continue
            a = fp_box(g, ref)
            ax.text((a[0] + a[2]) / 2, a[3] + 1.5, lab, fontsize=8.5, color="#444444", ha="center", va="top",
                    zorder=6, bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
    ax.set_aspect("equal")
    if xlim:
        ax.set_xlim(*xlim)
        ax.set_ylim(*ylim)
    else:
        ax.set_xlim(min(xs) - 2, max(xs) + 2)
        ax.set_ylim(min(ys) - 2, max(ys) + 2)
    ax.invert_yaxis()
    ax.axis("off")
    if not boxes:
        return None
    return (min(x[0] for x in boxes), min(x[1] for x in boxes), max(x[2] for x in boxes), max(x[3] for x in boxes))


def board_locator(g, targets, title, out, landmarks, zoom=14.0, extra=(), callout=(12, -10), board="2rx"):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.5, 5.2), gridspec_kw=dict(width_ratios=[1.55, 1]))
    box = draw_board(a1, g, targets, landmarks=landmarks)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    a1.annotate(f'{", ".join(targets)}  {title}', xy=(box[2] + 1, box[1] - 1),
                xytext=(box[2] + callout[0], box[1] + callout[1]),
                color=RED, fontsize=12, fontweight="bold", arrowprops=dict(arrowstyle="-", color=RED, lw=1.5),
                zorder=7, bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=RED))
    a1.set_title(f"{BOARD_LABEL[board]}, whole board\ntop view (bottom-side pads pale)", fontsize=11, color="#333333")
    half = max(zoom, (box[2] - box[0]) / 2 + 4, (box[3] - box[1]) / 2 + 4)
    xl, yl = (cx - half, cx + half), (cy - half, cy + half)
    a1.add_patch(Rectangle((xl[0], yl[0]), 2 * half, 2 * half, fill=False, ec=NAVY, lw=1, ls="--", zorder=6))
    draw_board(a2, g, targets, xl, yl, labels=False, ref_labels=True, extra=extra)
    a2.set_title(f'Close-up around {", ".join(targets)}', fontsize=11, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def board_closeup(g, targets, out, half, extra=(), overlays=(), title="", size=(7.5, 6.0)):
    """One close-up panel. overlays: (x0, y0, w, h, colour, linestyle, label) in board mm; a colour
    'fill:#rrggbb' draws a filled pad."""
    boxes = [fp_box(g, t) for t in targets]
    cx = (min(x[0] for x in boxes) + max(x[2] for x in boxes)) / 2
    cy = (min(x[1] for x in boxes) + max(x[3] for x in boxes)) / 2
    fig, ax = plt.subplots(figsize=size)
    hy = half * size[1] / size[0]
    draw_board(ax, g, targets, (cx - half, cx + half), (cy - hy, cy + hy), labels=False, ref_labels=True, extra=extra)
    for x0, y0, w, h, c, ls, lab in overlays:
        filled = c.startswith("fill:")
        col = c[5:] if filled else c
        ax.add_patch(Rectangle((x0, y0), w, h, fill=filled, fc=col if filled else "none", ec=col, lw=1.8, ls=ls,
                               zorder=9, alpha=0.9))
        if lab:
            ax.text(x0 + w / 2, y0 - 0.15, lab, ha="center", va="bottom", fontsize=9, color=col, zorder=10,
                    bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.8))
    ax.set_title(textwrap.fill(title, int(size[0] * 10)), fontsize=11, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def board_groups(g, groups, out, title=""):
    allrefs = [r for _, refs in groups for r in refs]
    fig, ax = plt.subplots(figsize=(12.5, 6.0))
    draw_board(ax, g, allrefs, labels=False)
    for _lab, refs in groups:
        for r in refs:
            x0, y0, x1, y1 = fp_box(g, r)
            ax.text((x0 + x1) / 2, y1 + 1.3, r, color=RED, fontsize=9, fontweight="bold", ha="center", va="top",
                    zorder=9, bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9))
    ax.set_title(title, fontsize=11, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def board_dnp(g, red, amber, out, landmarks, title="", amber_label="removed"):
    fig, ax = plt.subplots(figsize=(12.5, 6.0))
    draw_board(ax, g, list(red), labels=True, extra=amber, landmarks=landmarks)
    ax.add_patch(Rectangle((0, 0), 0, 0, color=RED, label=f"not fitted ({len(red)} refs)"))
    if amber:
        ax.add_patch(Rectangle((0, 0), 0, 0, color=AMBER_FILL, label=f"{amber_label} ({len(amber)} refs)"))
    ax.legend(loc="lower right", fontsize=10, framealpha=0.95)
    ax.set_title(title, fontsize=11, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


# ===================================================================================== schematic
def symbol_signature(proj: sch_geom.Project, refs) -> list:
    return sorted((p.ref, p.unit, p.lib_id, p.value, p.at, p.mirror, p.instance.name)
                  for r in refs for p in proj.boxes(r))


def schematic_figure(rec: Records, board: str, refs, out, margin=18.0, whole=False, title=""):
    proj = rec.project(board)
    inst = proj.instance_of(refs)
    page = proj.pdf_page(inst)
    missing = [r for r in refs if not proj.printed(r, page)]
    if missing:
        die(f"{', '.join(missing)} not printed on PDF page {page} ({inst.name})")
    boxes = [p for p in proj.placed() if p.instance.path == inst.path and p.ref in refs]
    img = plt.imread(str(proj.render(page)))
    h, w = img.shape[:2]
    s = w / proj.paper_mm(inst)[0]  # px per mm
    fig, ax = plt.subplots(figsize=(11.5, 5.6))
    if whole:
        ax.imshow(img)
        x0 = y0 = 0.0
    else:
        x0 = max(min(b.box[0] for b in boxes) - margin, 0.0)
        y0 = max(min(b.box[1] for b in boxes) - margin, 0.0)
        x1 = max(b.box[2] for b in boxes) + margin
        y1 = max(b.box[3] for b in boxes) + margin
        ax.imshow(img[int(y0 * s):int(y1 * s), int(x0 * s):int(x1 * s)])
    for b in boxes:
        a, b_, c, d = b.box
        ax.add_patch(Rectangle(((a - x0) * s - 8, (b_ - y0) * s - 8), (c - a) * s + 16, (d - b_) * s + 16,
                               fill=False, ec=RED, lw=2))
    ax.set_title(title or f"Sheet {inst.name}, around {', '.join(refs)}", fontsize=11, color="#333333")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)
    return {"sheet": f"{PROJECTS[board][0]}/{inst.file.name}", "instance": inst.name, "pdf_page": page,
            "units": len(boxes)}


# ===================================================================================== matrices
def matrix(cols, rows, out, W=2.2, L=2.6, H=0.82, fs=9.5):
    """Options table drawn as coloured cells: rows = [(name, [(y|p|n|?, text), ...])]; '(chosen)' boxes it."""
    fig, ax = plt.subplots(figsize=(12.6, 0.95 * len(rows) + 1.0))
    for j, c in enumerate(cols):
        ax.text(L + j * W + W / 2, 0.15, c, ha="center", va="bottom", fontsize=10, fontweight="bold", color="#333333")
    for i, (name, cells) in enumerate(rows):
        if len(cells) != len(cols):
            die(f"{out.name}: row {name!r} has {len(cells)} cells for {len(cols)} columns")
        y = -(i + 1) * H
        chosen = "chosen" in name
        ax.text(0.05, y + H / 2, name, va="center", fontsize=10.5, fontweight="bold" if chosen else "normal",
                color=NAVY if chosen else "#333333")
        for j, (k, t) in enumerate(cells):
            if k not in MATRIX_C:
                die(f"{out.name}: rating {k!r} not one of {', '.join(MATRIX_C)}")
            ax.add_patch(FancyBboxPatch((L + j * W + 0.06, y + 0.06), W - 0.12, H - 0.12,
                                        boxstyle="round,pad=0,rounding_size=0.08", fc=MATRIX_C[k], ec="none"))
            ax.text(L + j * W + W / 2, y + H / 2, t, ha="center", va="center", fontsize=fs, color="#222222")
        if chosen:
            ax.add_patch(Rectangle((0, y + 0.02), L + len(cols) * W, H - 0.04, fill=False, ec=NAVY, lw=1.8))
    ax.set_xlim(0, L + len(cols) * W)
    ax.set_ylim(-(len(rows) + 0.1) * H, 0.9)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def draw_matrix(rec: Records, name: str, m: dict, out: Path):
    cols = [rec.resolve(c) for c in m["cols"]]
    rows = [(rec.resolve(n), [(("y", "n")[k is False] if isinstance(k, bool) else str(k), rec.resolve(t))
                              for k, t in cells]) for n, cells in m["rows"]]
    kw = {k: float(m[k]) for k in ("W", "L", "H") if k in m}
    matrix(cols, rows, out, **kw)


# ===================================================================================== charts
def fpga_options(rec: Records, spec: dict, out: Path):
    need = num(rec.resolve(spec["need"]))
    rows = []
    for label, opt, cells, bram, tmin, tmax, chosen in spec["rows"]:
        jlc = rec.token("choice", ["fpga", opt, "1"])
        dk = rec.token("choice", ["fpga", opt, "2"])
        items = [x.strip() for x in jlc.split(",")]
        stock = int(items[1]) if len(items) > 2 else 0
        price = float(items[2]) if len(items) > 2 else None
        rows.append((label, stock, price, cells, bram, tmin, tmax, dk, bool(chosen)))
    fig, axs = plt.subplots(1, 4, figsize=(12.6, 4.6), sharey=True, gridspec_kw=dict(width_ratios=[1, 1, 1, 1.25]))
    ys = list(range(len(rows)))[::-1]
    cols = [NAVY if r[8] else "#aab2c0" for r in rows]
    ax = axs[0]
    ax.barh(ys, [r[1] for r in rows], color=cols)
    ax.axvline(need, color=RED, ls="--", lw=1.3)
    ax.text(need + 2, -0.55, f"need: {need:g}", color=RED, fontsize=9.5, va="center")
    for y, r in zip(ys, rows):
        ax.text(r[1] + 3, y, str(r[1]) if r[1] else "none", va="center", fontsize=10)
    ax.set_title("JLC stock\n(2026-11-21)", fontsize=11)
    ax.set_yticks(ys, [r[0] for r in rows], fontsize=10)
    ax.set_xlim(0, max(r[1] for r in rows) * 1.25 + 5)
    ax = axs[1]
    for y, r, c in zip(ys, rows, cols):
        if r[2] is None:
            dk = [x.strip() for x in r[7].split(",")]
            ax.text(5, y, f"not at JLC\n(DigiKey {dk[2]})" if len(dk) > 2 else "not at JLC", va="center",
                    fontsize=9, color=GREY)
        else:
            ax.barh(y, r[2], color=c)
            ax.text(r[2] + 2, y, f"${r[2]:.0f}", va="center", fontsize=10)
    ax.set_title("Price each at JLC\n(USD)", fontsize=11)
    ax.set_xlim(0, max(r[2] or 0 for r in rows) * 1.3)
    ax = axs[2]
    ax.barh(ys, [r[3] / 1000 for r in rows], color=cols)
    for y, r in zip(ys, rows):
        ax.text(r[3] / 1000 + 2, y, f"{r[3] / 1000:.0f}k cells\n{r[4]:,} Kb RAM", va="center", fontsize=9)
    ax.set_title("Logic and block RAM\n(DS180 p.3, Table 4)", fontsize=11)
    ax.set_xlim(0, 150)
    ax = axs[3]
    for y, r, c in zip(ys, rows, cols):
        ax.barh(y, r[6] - r[5], left=r[5], color=c, height=0.5)
        ax.text(r[6] + 3, y, f"{r[5]} to {r[6]} °C", va="center", fontsize=9.5)
    ax.axvline(0, color="#999999", lw=0.8)
    ax.set_xlim(-50, 160)
    ax.set_title("Junction temperature range\n(DS180 p.15, Table 12)", fontsize=11)
    for a in axs:
        a.tick_params(axis="x", labelsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def pa_budget(rec: Records, spec: dict, out: Path):
    req = {r["Requirement"]: r["Value"] for r in rec.csv_rows(ROOT / "analysis/02_pa/build/requirements.csv")}
    drive, loss_t = req["Drive at RFIN"], req["Output loss"]

    def grab(pat, text):
        m = re.search(pat, text)
        if not m:
            die(f"02_pa requirements.csv: {pat!r} not found in {text!r}")
        return float(m.group(1))
    vco = grab(r"VCO ([+-]?\d+(?:\.\d+)?) dBm", drive)
    split = grab(r"(\d+(?:\.\d+)?) dB splitter", drive)
    att = grab(r"(\d+(?:\.\d+)?) dB PAT1220", drive)
    c300 = grab(r"(\d+(?:\.\d+)?) dB C300", drive)
    loss = grab(r"about (\d+(?:\.\d+)?) dB", loss_t)
    gain = num(rec.token("pa", ["1", "2"]))
    target = tg.value(rec.ts, "tx_power_dbm")
    steps = [("VCO out\n(U10)", vco), ("Splitter\nR9/R11/R12", -split), (f"{att:g} dB attenuator\n(U12)", -att),
             ("C300", -c300), (f"PA gain\n(U14, {gain:g} dB typ)", gain), ("Line + coupler\n(assumed)", -loss)]
    fig, ax = plt.subplots(figsize=(11.5, 4.6))
    lvl, labels = 0.0, []
    for i, (lab, d) in enumerate(steps):
        start = lvl if i else 0.0
        lvl = start + d if i else d
        lo, hi = (0, d) if i == 0 else sorted((start, lvl))
        ax.bar(i, hi - lo, bottom=lo, color=NAVY if d > 0 else "#aab2c0", width=0.6)
        ax.text(i, hi + 0.8, f"{lvl:+.1f} dBm", ha="center", fontsize=10.5, fontweight="bold")
        labels.append(lab)
    ax.axhline(target, color=RED, ls="--", lw=1.4)
    ax.text(-0.3, target + 0.6, f"target: {target:g} dBm at the SMA", color=RED, ha="left", fontsize=10)
    ax.axhline(0, color="#999999", lw=0.8)
    ax.set_xticks(range(len(steps)), labels, fontsize=9.5)
    ax.set_ylabel("Signal level (dBm)")
    ax.set_ylim(-12, max(30, target + 5))
    short = target - lvl
    ax.set_title(f"TX power budget with the QPA9501: about {lvl:.1f} dBm at the SMA, "
                 f"{abs(short):.1f} dB {'under' if short > 0 else 'over'} the {target:g} dBm target", fontsize=11)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)
    return {"level_dbm": round(lvl, 2), "short_db": round(short, 2)}


def inductor_peaks(rec: Records, spec: dict, out: Path):
    rows = rec.csv_rows(ROOT / "analysis/12_rail_loads/build/summary.csv")
    isat = float(rec.token("fact", ["12_rail_loads", "isat"]))
    mark = float(rec.token("fact", ["12_rail_loads", "peak_limit"]))
    srr = num(rec.token("choice", ["inductor", "A", "3"]))
    fig, ax = plt.subplots(figsize=(12.0, 4.6))
    labels = []
    peaks = [float(r["Peak A"]) for r in rows]
    for x, r in enumerate(rows):
        ax.bar(x, float(r["Peak A"]), color=NAVY if r["Board"] == "2-RX" else "#c86b00", width=0.7)
        ax.text(x, float(r["Peak A"]) + 0.06, f"{float(r['Peak A']):.2f} A", ha="center", fontsize=9.5)
        labels.append(f"{r['Board']}\n{r['Rail']}")
    for y, t, c, ls, x0, dy, va in (
            (isat, f"APS0650M330A saturation current, {isat:g} A (chosen)", NAVY, "-", -0.45, 0.06, "bottom"),
            (mark, f"{100 * mark / isat:.0f} % of that, {mark:.1f} A: the design mark used in par-11", GREEN, "--",
             -0.45, 0.06, "bottom"),
            (srr, f"SRR6040A (original), about {srr:g} A", RED, ":", 2.4, -0.06, "top")):
        ax.axhline(y, color=c, ls=ls, lw=1.6)
        ax.text(x0, y + dy, t, color=c, fontsize=9.5, ha="left", va=va,
                bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.85))
    ax.set_xticks(range(len(labels)), labels)
    ax.set_ylabel("Worst-case peak inductor current (A)")
    ax.set_ylim(0, isat + 0.5)
    over = sorted({r["Rail"] for r in rows if float(r["Peak A"]) > srr})
    pct = 100 * max(peaks) / isat
    ax.set_title(f"Every rail on both boards stays at or under {pct:.0f} % of the new inductor's saturation current; "
                 f"the original part sits below the {' and '.join(over)} peaks", fontsize=11)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)
    return {"max_peak_pct": round(pct, 1), "rails_over_original": over}


def inductor_options(rec: Records, spec: dict, out: Path):
    ilim_t = float(rec.token("fact", ["12_rail_loads", "ilim_typ"]))
    ilim_m = float(rec.token("fact", ["12_rail_loads", "ilim_max"]))
    peak = float(rec.token("fact", ["12_rail_loads", "peak_max"]))
    opts = [(rec.resolve(n), float(rec.resolve(a)), b, rec.resolve(sz), rec.resolve(st))
            for n, a, b, sz, st in spec["rows"]]
    fig, ax = plt.subplots(figsize=(12.4, 4.6))
    ys = list(range(len(opts)))[::-1]
    ax.axvspan(ilim_t, ilim_m, color="#f6d0d0", alpha=0.6, zorder=0)
    ax.text((ilim_t + ilim_m) / 2, len(opts) - 0.35, f"regulator current limit\n{ilim_t:g} A typ to {ilim_m:g} A max",
            ha="center", fontsize=9.5, color=RED, va="bottom")
    ax.axvline(peak, color=GREY, ls="--", lw=1.3)
    ax.text(peak + 0.02, -0.75, f"worst-case peak in use: {peak:g} A", fontsize=9.5, color=GREY)
    for y, (n, a, b, size, stock) in zip(ys, opts):
        ax.barh(y, a, color=NAVY if "chosen" in n else "#aab2c0", height=0.6, zorder=2)
        ax.text(a + 0.05, y, f"{a:g} A" + (f" / {b:g} A" if b else ""), va="center", fontsize=9.5, zorder=3)
        ax.text(6.9, y, f"{size}   |   {stock}", va="center", fontsize=9.5, color="#333333")
    ax.set_yticks(ys, [o[0] for o in opts], fontsize=10)
    ax.set_xlim(0, 10.5)
    ax.set_ylim(-1, len(opts) + 0.4)
    ax.set_xticks([0, 1, 2, 3, 4, 5, 6])
    ax.set_xlabel("Rated current (A), as listed in the par-03 comparison")
    ax.text(6.9, len(opts) - 0.35, "Body size   |   stock", fontsize=10, fontweight="bold", va="bottom")
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def ldo_fit(rec: Records, spec: dict, out: Path):
    (fw, fh), (pw, ph) = spec["free"], spec["part"]
    fig, ax = plt.subplots(figsize=(6.0, 4.6))
    ax.add_patch(Rectangle((0, 0), fw, fh, fill=True, fc="#d8eed8", ec=GREEN, lw=2, ls="--"))
    ax.add_patch(Rectangle(((fw - pw) / 2, (fh - ph) / 2), pw, ph, fill=False, ec=NAVY, lw=2.5))
    ax.text(fw / 2, fh + 0.25, f"free space: about {fw:g} x {fh:g} mm", ha="center", color=GREEN, fontsize=11)
    ax.text(fw / 2, fh / 2, f"TPS7A4901\nwith pads\nabout {pw:g} x {ph:g} mm", ha="center", va="center", color=NAVY,
            fontsize=11, fontweight="bold")
    d = ph - fh
    ax.text(fw / 2, -0.45, f"{d:.1f} mm longer than the space: C85 or C102 may move about 1 mm" if d > 0
            else "fits inside the space", ha="center", color=RED, fontsize=10)
    ax.set_xlim(-0.8, fw + 0.8)
    ax.set_ylim(-0.8, fh + 0.7)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def y2_path(rec: Records, spec: dict, out: Path):
    # epson-tg2520smn-datasheet p.1: clipped sine, external DC-cut capacitor of at least 0.01 uF on the output
    y2 = rec.part("2rx", "Y2")["chosen_mpn"]
    r19 = rec.part("2rx", "R19")
    fig, ax = plt.subplots(figsize=(12.0, 2.6))
    blocks = [(0.3, f"Y2  TCXO\nEpson TG2520SMN\n({y2})\n40 MHz clipped sine", NAVY, "white"),
              (4.4, f"R19\nwas {r19['original_mpn']}\nnow a 10 nF capacitor", "#fff0c7", "#222222"),
              (8.5, "U6  clock generator\nPL133-37\ninput FIN", "#e3e7ee", "#222222")]
    for x, t, fc, tc in blocks:
        ax.add_patch(FancyBboxPatch((x, 0.3), 3.2, 1.5, boxstyle="round,pad=0.05,rounding_size=0.15", fc=fc,
                                    ec="#666666"))
        ax.text(x + 1.6, 1.05, t, ha="center", va="center", fontsize=11, color=tc, fontweight="bold")
    for x in (3.55, 7.65):
        ax.annotate("", xy=(x + 0.8, 1.05), xytext=(x, 1.05), arrowprops=dict(arrowstyle="->", lw=2, color="#444444"))
    ax.text(6.0, 2.15, 'Epson: "Please attach an external DC-cut capacitor to the out pin" (at least 0.01 uF)',
            ha="center", fontsize=10.5, color=RED)
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 2.5)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


CHARTS = {"fpga_options": fpga_options, "pa_budget": pa_budget, "inductor_peaks": inductor_peaks,
          "inductor_options": inductor_options, "ldo_fit": ldo_fit, "y2_path": y2_path}


# ===================================================================================== previews
def preview_overlays(g: dict, p: dict) -> list:
    ov = []
    if "pads" in p:
        c = p["centre"]
        f = g["by_ref"][c["ref"]]
        num_of = {n: ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2) for n, bb in zip(f["pad_numbers"], f["pads"])}
        if not all(k in num_of for k in c["x_pads"] + c["y_pads"]):
            die(f"{c['ref']}: pads {c['x_pads'] + c['y_pads']} not all on the board")
        xa, xb = (num_of[k] for k in c["x_pads"])
        ya, yb = (num_of[k] for k in c["y_pads"])
        cx, cy = (xa[0] + xb[0]) / 2, (ya[1] + yb[1]) / 2
        q = p["pads"]
        w, h = q["size"]
        for sx in q["rows_x"]:
            for k in range(q["count"]):
                dy = (k - (q["count"] - 1) / 2) * q["pitch_y"]
                ov.append((cx + sx - w / 2, cy + dy - h / 2, w, h, f"fill:{BLUE}", "-", ""))
        cw, ch = q["centre_pad"]
        ov.append((cx - cw / 2, cy - ch / 2, cw, ch, f"fill:{BLUE}", "-", ""))
        ow, oh = q["outline"]
        ov.append((cx - ow / 2, cy - oh / 2, ow, oh, BLUE, "--", q["label"]))
    if "body" in p:
        b = p["body"]
        for ref in p["refs"]:
            x0, y0, x1, y1 = fp_box(g, ref)
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            ov.append((cx - b["w"] / 2, cy - b["h"] / 2, b["w"], b["h"], BLUE, "--", b["label"]))
            c = b["courtyard"]
            ov.append((cx - b["w"] / 2 - c, cy - b["h"] / 2 - c, b["w"] + 2 * c, b["h"] + 2 * c, BLUE, ":", ""))
    if "outline" in p:
        o = p["outline"]
        x0, y0, x1, y1 = fp_box(g, p["refs"][0])
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        ov.append((cx - o["w"] / 2, cy - o["h"] / 2, o["w"], o["h"], BLUE, "--", o["labels"][0]))
        ov.append((cx - o["h"] / 2, cy - o["w"] / 2, o["h"], o["w"], PURPLE, ":", o["labels"][1]))
    return ov


# ===================================================================================== decisions.yaml walk
def figure_refs(dec: dict) -> list[tuple[int, str]]:
    """(item id, figure) for every figure the register names, in order, without repeats."""
    out, seen = [], set()

    def add(i, f):
        if f and f not in seen:
            seen.add(f)
            out.append((i, f))
    for it in dec["items"]:
        i = it["id"]
        sm = it.get("summary") or {}
        add(i, (sm.get("board_map") or {}).get("figure"))
        add(i, sm.get("figure"))
        sc = it.get("schematic") or {}
        add(i, sc.get("figure"))
        for f in sc.get("figures") or []:
            add(i, f)
        for s in it.get("slides") or []:
            add(i, s.get("figure"))
        for fu in it.get("followups") or []:
            add(i, fu.get("figure"))
    for key, ch in ((dec.get("review") or {}).get("changes") or {}).items():
        add(key, ch.get("figure"))      # the board image of a change that has no item (par-22 step 4)
    return out


def highlights(dec: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for it in dec["items"]:
        bm = (it.get("summary") or {}).get("board_map") or {}
        if bm.get("figure"):
            out.setdefault(bm["figure"], []).extend(bm.get("highlight") or [])
    return out


def ensure_external(path: str, ts_name: str) -> Path:
    """A figure of another analysis (analysis/NN_x/build/f.png): build that analysis' figures if the
    file is missing (tools/build_all.py builds 13 before 15)."""
    p = ROOT / path
    if p.is_file():
        return p
    m = re.match(r"analysis/([^/]+)/build/", path)
    if not m:
        die(f"{path}: not a build/ file of another analysis")
    adir = ROOT / "analysis" / m.group(1)
    if not (adir / "figures.py").is_file():
        die(f"{path}: {adir.relative_to(ROOT)} has no figures.py")
    r = subprocess.run([sys.executable, str(adir / "figures.py")], cwd=adir,
                       env=dict(os.environ, FMCW_TARGETS=ts_name))
    if r.returncode or not p.is_file():
        die(f"{path}: not made by {adir.name}/figures.py")
    return p


# ===================================================================================== tables
def table_rows(rec: Records, dec: dict, it: dict, s: dict) -> tuple[list[str], list[list[str]]]:
    head = [str(h) for h in s.get("head") or []]
    if s.get("rows") is not None:
        return head, [[str(c) for c in r] for r in s["rows"]]
    d = s.get("data") or {}
    src = ROOT / d["csv"]
    rows = rec.csv_rows(src)
    flt = d.get("filter") or {}
    if flt:
        def keep(r):
            for k, v in flt.items():
                if k.endswith("_prefix"):
                    if not r[k[:-7]].startswith(v):
                        return False
                elif r[k] != v:
                    return False
            return True
        rows = [r for r in rows if keep(r)]
    if d.get("group_by"):
        key, strip = d["group_by"], d.get("strip_prefix", "")
        groups: dict[str, list[str]] = {}
        for r in rows:
            g = r[key][len(strip):] if strip and r[key].startswith(strip) else r[key]
            groups.setdefault(g, []).extend(fpr.split_refs(r["refs"]))
        out = [[g, ", ".join(refs), str(len(refs))] for g, refs in groups.items()]
        return head, out
    cols = d["columns"]
    for c in cols:
        if rows and c not in rows[0]:
            die(f"{d['csv']}: no column {c!r} (columns: {', '.join(rows[0])})")
    rep = d.get("replace") or {}
    out = []
    for r in rows:
        line = [r[c] for c in cols]
        for k, v in rep.items():
            line = [x.replace(k, v) for x in line]
        for add in d.get("add") or []:
            refs = [x.strip() for x in re.split(r"[,;]", r[d.get("refs_col", "Refs")]) if x.strip()]
            if add["from"] == "register":
                hit = [str(x["id"]) for x in dec["items"]
                       if set(refs) & set((x.get("refs") or {}).get(add["board"], []))]
                line.append(", ".join(hit) or "-")
            else:
                vals = []
                for ref in refs:
                    try:
                        v = rec.part(add["board"], ref)[add["field"]]
                    except SystemExit:
                        v = "-"
                    if v not in vals:
                        vals.append(v)
                line.append("; ".join(vals))
        out.append(line)
    return head, out


# ===================================================================================== main
def main():
    import tables  # the record tables (appendices, facts.json) of the 2026-11-25 build
    tables.main()
    ts_name = os.environ.get("FMCW_TARGETS", "default")
    ts = tg.load(ts_name)
    spec = yaml.safe_load((HERE / "figures.yaml").read_text())
    dec = yaml.safe_load((HERE / "decisions.yaml").read_text())
    rec = Records(spec, ts)
    BUILD.mkdir(exist_ok=True)
    marks = spec.get("landmarks") or {}
    hl = highlights(dec)
    geo = {b: board_geometry(b) for b in PROJECTS}
    manifest: dict = {"figures": {}, "variants_1rx": {}, "tables": {}, "external": {}}

    def note(name, kind, board=None, sources=None, **extra):
        manifest["figures"][name] = {"file": f"{name}.png", "kind": kind, "board": board,
                                     "sources": sources or [], **extra}

    for item, name in figure_refs(dec):
        out = BUILD / f"{name}.png"
        if "/" in name:
            ensure_external(name, ts_name)
            manifest["external"][name] = {"item": item}
            continue
        if name in (spec.get("board_maps") or {}):
            m = spec["board_maps"][name]
            board = m.get("board", "2rx")
            extra = list(dict.fromkeys((m.get("extra") or []) + hl.get(name, [])))
            kw = dict(zoom=float(m.get("zoom", 14)), extra=extra, callout=tuple(m.get("callout", (12, -10))))
            board_locator(geo[board], m["refs"], m["label"], out, marks, board=board, **kw)
            src = [f"{PROJECTS[board][0]}/{PROJECTS[board][1]}.kicad_pcb (read headless)"]
            note(name, "board_map", board, src, refs=m["refs"])
            if board == "2rx" and differs(geo["2rx"], geo["1rx"], m["refs"] + extra):
                board_locator(geo["1rx"], m["refs"], m["label"], BUILD / f"{name}_1rx.png", marks, board="1rx", **kw)
                manifest["variants_1rx"][name] = f"{name}_1rx.png"
        elif name in (spec.get("board_groups") or {}):
            m = spec["board_groups"][name]
            board_groups(geo["2rx"], m["groups"], out, m.get("title", ""))
            note(name, "board_groups", "2rx", ["kicad/fmcw3.kicad_pcb (read headless)"])
            refs = [r for _, rs in m["groups"] for r in rs]
            if differs(geo["2rx"], geo["1rx"], refs):
                board_groups(geo["1rx"], m["groups"], BUILD / f"{name}_1rx.png",
                             m.get("title", "").replace("2-RX board", "1-RX board"))
                manifest["variants_1rx"][name] = f"{name}_1rx.png"
        elif name in (spec.get("board_dnp") or {}):
            m = spec["board_dnp"][name]
            board = m.get("board", "1rx")

            def refs_of(flt):
                out_refs = []
                for r in rec.parts:
                    if r["board"] != board:
                        continue
                    if "change" in flt and r["change"] != flt["change"]:
                        continue
                    if not r["chosen_mpn"].startswith(flt.get("chosen_mpn_prefix", "")):
                        continue
                    out_refs += fpr.split_refs(r["refs"])
                return out_refs
            red, amber = refs_of(m["red"]), refs_of(m["amber"])
            board_dnp(geo[board], red, amber, out, marks, m.get("title", ""), m.get("amber_label", "removed"))
            note(name, "board_dnp", board, ["parts/final_parts.csv", f"{PROJECTS[board][0]} (read headless)"],
                 red=len(red), amber=len(amber))
        elif name in (spec.get("previews") or {}):
            p = spec["previews"][name]
            board_closeup(geo["2rx"], p["refs"], out, float(p["half"]), extra=p.get("extra") or [],
                          overlays=preview_overlays(geo["2rx"], p), title=p.get("title", ""),
                          size=tuple(p.get("size", (7.5, 6.0))))
            note(name, "preview", "2rx", p.get("sources"))
        elif name in (spec.get("schematics") or {}):
            m = spec["schematics"][name]
            refs = m["refs"]
            info = schematic_figure(rec, "2rx", refs, out, float(m.get("margin", 18)), bool(m.get("whole")),
                                    rec.resolve(m.get("title", ""), "2rx"))
            note(name, "schematic", "2rx", [f"{info['sheet']} (read headless)"], **info)
            try:
                differs_1rx = symbol_signature(rec.project("2rx"), refs) != symbol_signature(rec.project("1rx"), refs)
            except KeyError:        # a 2-RX-only part (U50, R308): no 1-RX variant
                differs_1rx = False
            if differs_1rx:
                try:
                    schematic_figure(rec, "1rx", refs, BUILD / f"{name}_1rx.png", float(m.get("margin", 18)),
                                     bool(m.get("whole")), rec.resolve(m.get("title", ""), "1rx"))
                    manifest["variants_1rx"][name] = f"{name}_1rx.png"
                except KeyError:    # a 2-RX-only part (U50, R308): no 1-RX variant
                    pass
        elif name in (spec.get("matrices") or {}):
            m = spec["matrices"][name]
            draw_matrix(rec, name, m, out)
            note(name, "matrix", None, m.get("sources"))
        elif name in (spec.get("charts") or {}):
            m = spec["charts"][name]
            if name not in CHARTS:
                die(f"chart {name} has no drawing function")
            res = CHARTS[name](rec, m, out)
            note(name, "chart", None, m.get("sources"), **(res or {}))
        else:
            die(f"figure {name} (decisions.yaml item {item}) has no spec in figures.yaml")
        if not out.is_file():
            die(f"{name}: not written")

    # table slides: one csv each (the deck draws them as slide tables, never as pictures)
    tdir = BUILD / "tables"
    tdir.mkdir(exist_ok=True)
    for it in dec["items"]:
        n = 0
        for s in it.get("slides") or []:
            if s.get("type") != "table":
                continue
            n += 1
            head, rows = table_rows(rec, dec, it, s)
            if not rows:
                die(f"item {it['id']} table {s.get('title')!r} has no rows")
            fname = f"{it['key']}_{n}.csv"
            with (tdir / fname).open("w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(head)
                w.writerows(rows)
            manifest["tables"][f"tables/{fname}"] = {"item": it["id"], "title": s.get("title"),
                                                     "rows": len(rows), "from": (s.get("data") or {}).get("csv", "inline")}
    (BUILD / "figures.json").write_text(json.dumps(manifest, indent=1))
    import deck_gen  # the slide list (deck.yaml) from the register, the target set and these figures
    n_slides = deck_gen.write(dec, ts, manifest)
    print(f"par-13 deck.yaml: {n_slides} slides from decisions.yaml")
    import writeup_gen  # the report text (facts.json keys of writeup.md) from the same register and figures
    n_lines = writeup_gen.write(dec, manifest)
    print(f"par-13 report text: {n_lines} lines for items 1-{len(dec['items'])}")
    print(f"par-13 figures: {len(manifest['figures'])} drawn, {len(manifest['variants_1rx'])} 1-RX variants, "
          f"{len(manifest['external'])} reused, {len(manifest['tables'])} tables")


if __name__ == "__main__":
    main()
