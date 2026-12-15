"""Shared PCB geometry extraction and board-locator drawing helpers (moved from deck 13).

Uses tools/board_geom.py under a Python interpreter that has KiCad's pcbnew module.
Nothing under kicad/ or kicad-1rx/ is written.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TOOLS = Path(__file__).resolve().parent

RED, NAVY = "#C00000", "#012169"
AMBER_FILL, AMBER_TEXT = "#D97706", "#B45309"

PROJECTS = {"2rx": ("kicad", "fmcw3"), "1rx": ("kicad-1rx", "fmcw3_1rx")}
BOARD_LABEL = {"2rx": "2-RX board", "1rx": "1-RX board"}


def _die(msg: str):
    raise SystemExit(f"error: {msg}")


def pcbnew_python() -> str:
    """A Python that imports pcbnew: this one, else the system Python KiCad installs into."""
    for exe in (sys.executable, "/usr/bin/python3", shutil.which("python3") or ""):
        if exe and subprocess.run([exe, "-c", "import pcbnew"], capture_output=True).returncode == 0:
            return exe
    _die("no Python with pcbnew found (KiCad 10 natively, or the fmcw3-tools image): run through ./run")


def board_geometry(pcb_or_board: str | Path, cache_dir: Path | None = None) -> dict:
    """The board's geometry (outline, footprints, pads) from tools/board_geom.py, cached.

    Accepts either a board key ("2rx" or "1rx") or an explicit Path to a .kicad_pcb file.
    """
    if isinstance(pcb_or_board, str) and pcb_or_board in PROJECTS:
        d, stem = PROJECTS[pcb_or_board]
        pcb = ROOT / d / f"{stem}.kicad_pcb"
        tag = pcb_or_board
    else:
        pcb = Path(pcb_or_board)
        tag = pcb.stem
    cache = Path(cache_dir) if cache_dir is not None else (ROOT / "parts" / "cache" / "geom")
    cache.mkdir(parents=True, exist_ok=True)
    out = cache / f"board_{tag}.json"
    script = TOOLS / "board_geom.py"
    newest = max(pcb.stat().st_mtime, script.stat().st_mtime)
    if not out.is_file() or out.stat().st_mtime < newest:
        r = subprocess.run([pcbnew_python(), str(script), str(pcb), str(out)],
                           capture_output=True, text=True)
        if r.returncode or not out.is_file():
            rel = pcb.relative_to(ROOT) if pcb.is_relative_to(ROOT) else pcb
            _die(f"board_geom.py failed on {rel}: {r.stderr.strip()[-400:]}")
    g = json.loads(out.read_text())
    g["by_ref"] = {f["ref"]: f for f in g["footprints"]}
    return g


def fp_box(g: dict, ref: str):
    f = g["by_ref"].get(ref)
    if f is None or not f["pads"]:
        _die(f"{ref}: no footprint with pads on {Path(g['board']).name}")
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
