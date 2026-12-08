"""Figures of the requirements deck and report (spec-01 step 6): one chart or board image per slide.

Called by figures.py with the records already loaded; every number drawn is read from the target set, the
limits, the capability outputs (capability/*.csv, capability.json) or the board file. Read only: nothing
under kicad/ is written. The board images reuse the generators of analysis/13_parts_final (board_geom.py
through figures.board_geometry, draw_board, fp_box); the geometry cache goes to build/geom/ here.

Writes build/NAME.png for: band, if_band, if_trade, rate_stream, ambient, nf_filter (charts) and board_tx,
board_if, board_power, board_outline (board images).
"""
from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUILD = HERE / "build"

NAVY, RED, GREY, GREEN, TEAL, AMBER = "#012169", "#C00000", "#8a8f98", "#2e7d32", "#007A87", "#C86B00"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12, "axes.edgecolor": "#999999",
                     "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 13})


def load13():
    """analysis/13_parts_final/figures.py as a module (board geometry and the board drawing), its cache here."""
    spec = importlib.util.spec_from_file_location("fig13", ROOT / "analysis" / "13_parts_final" / "figures.py")
    mod = importlib.util.module_from_spec(spec)
    saved = list(sys.path)
    sys.modules["fig13"] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved
    mod.GEOM = BUILD / "geom"
    return mod


def save(fig, name):
    fig.tight_layout()
    fig.savefig(BUILD / f"{name}.png", dpi=170)
    plt.close(fig)


# ===================================================================================== charts
def band(c, p):
    """The chirp band against the allocation, the VCO band on record and the host script's chirp."""
    fig, ax = plt.subplots(figsize=(7.4, 4.2))
    ax.axvspan(c["alloc_lo_ghz"], c["alloc_hi_ghz"], color="#d3ecd3", label=f"Allocation, {c['alloc_lo_ghz']:g} to {c['alloc_hi_ghz']:g} GHz")
    rows = [(3, c["asbuilt_start_ghz"], c["asbuilt_stop_ghz"], RED, f"Host script chirp today, {c['asbuilt_start_ghz']:g} to {c['asbuilt_stop_ghz']:g} GHz"),
            (2, c["vco_lo_ghz"], c["vco_hi_ghz"], GREY, f"VCO band on record, {c['vco_lo_ghz']:g} to {c['vco_hi_ghz']:g} GHz"),
            (1, p["f0"], p["f1"], NAVY, f"Required chirp band, {p['f0']:.2f} to {p['f1']:.2f} GHz")]
    for y, a, b, col, lab in rows:
        ax.barh(y, b - a, left=a, height=0.45, color=col, label=lab)
    ax.set_xlim(5.1, 6.2)
    ax.set_ylim(0.3, 3.9)
    ax.set_yticks([])
    ax.set_xlabel("Frequency (GHz)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), fontsize=10.5, frameon=False, ncol=1)
    save(fig, "band")


def if_band(p, rows):
    """Gain of the analog IF and of the IF with the firmware filter as built, against the required band."""
    f = [float(r["freq_hz"]) for r in rows]
    an = [float(r["analog_db_re_100khz"]) for r in rows]
    tot = [float(r["analog_plus_hpf_db"]) for r in rows]
    fig, ax = plt.subplots(figsize=(7.4, 4.8))
    ax.axvspan(p["if_min"], p["if_max"], color="#d3ecd3", label=f"Required band, {p['if_min'] / 1e3:g} kHz to {p['if_max'] / 1e6:g} MHz")
    ax.axvline(p["if_goal"], color=AMBER, ls="--", lw=2, label=f"Goal, {p['if_goal'] / 1e6:g} MHz")
    ax.plot(f, an, color="#1565c0", lw=2.5, label="Analog IF today")
    ax.plot(f, tot, color="black", lw=2.5, label="Analog IF and firmware filter today")
    ax.axhline(-3, color="#bbbbbb", lw=1, zorder=0)
    ax.set_xscale("log")
    ax.set_xlim(1e4, 2e7)
    ax.set_ylim(-30, 5)
    ax.set_xlabel("Beat frequency (Hz)")
    ax.set_ylabel("Gain (dB)")
    box = dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9)
    ax.annotate(f"-3 dB at {p['hi3'] / 1e3:.0f} kHz", xy=(p["hi3"], -3), xytext=(1.5e4, -9), fontsize=11, color="#1565c0",
                bbox=box, arrowprops=dict(arrowstyle="-", color="#1565c0"))
    ax.annotate(f"{abs(p['db2']):.0f} dB down\nat 2 MHz", xy=(p["if_max"], p["db2"]), xytext=(4.2e6, -4), fontsize=11, color="black",
                bbox=box, arrowprops=dict(arrowstyle="-", color="black"))
    ax.grid(alpha=0.25)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=10, frameon=False, ncol=2)
    save(fig, "if_band")


def if_trade(trade):
    """Shortest ramp time for each IF limit; the 2 MHz bar is the requirement, 3 MHz the goal."""
    fig, ax = plt.subplots(figsize=(8.6, 3.3))
    labels = [t["label"] for t in trade]
    cols = [t["colour"] for t in trade]
    bars = ax.bar(labels, [t["t_ms"] for t in trade], color=cols, width=0.55)
    for b, t in zip(bars, trade):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.08, f"{t['t_ms']:.2f} ms\n{t['beam']}", ha="center", va="bottom", fontsize=10.5)
    ax.set_ylim(0, max(t["t_ms"] for t in trade) * 1.45)
    ax.set_ylabel("Shortest ramp (ms)")
    ax.set_title("Ramp time needed for 2 km, and the widest beam the repetition rate allows", fontsize=11.5)
    save(fig, "if_trade")


def rate_stream(d):
    """Output rate and host stream: today, required, goal."""
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 4.2))
    for ax, key, unit, title in ((axes[0], "rate", "MSPS", "Output rate per channel"), (axes[1], "stream", "MB/s", "Stream to the host")):
        vals = d[key]
        bars = ax.bar(["Today", "Required", "Goal"], vals, color=[RED, NAVY, TEAL], width=0.6)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + max(vals) * 0.02, f"{v:g}", ha="center", va="bottom", fontsize=12, fontweight="bold")
        ax.set_ylim(0, max(vals) * 1.18)
        ax.set_title(f"{title} ({unit})", fontsize=11.5)
    save(fig, "rate_stream")


def ambient(d):
    """Required and goal operating ambient."""
    fig, ax = plt.subplots(figsize=(7.4, 3.0))
    ax.barh(1, d["goal"][1] - d["goal"][0], left=d["goal"][0], height=0.5, color="#9cc7cc", label=f"Goal, {d['goal'][0]:g} to {d['goal'][1]:g} C")
    ax.barh(0, d["req"][1] - d["req"][0], left=d["req"][0], height=0.5, color=NAVY, label=f"Required, {d['req'][0]:g} to {d['req'][1]:g} C")
    ax.set_yticks([])
    ax.set_xlim(d["goal"][0] - 10, d["goal"][1] + 10)
    ax.set_ylim(-0.6, 1.6)
    ax.set_xlabel("Ambient temperature (C)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.32), fontsize=10.5, frameon=False, ncol=2)
    save(fig, "ambient")


def nf_filter(d):
    """Receive noise figure to the ADC output: today's filter, band-limited, and RF only."""
    fig, ax = plt.subplots(figsize=(7.4, 4.2))
    labels = ["Today's filter\n(high-pass only)", "Band-limited\nfilter", "RF to the mixer\noutput only"]
    bars = ax.bar(labels, d, color=[RED, NAVY, GREY], width=0.55)
    for b, v in zip(bars, d):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.3, f"{v:.2f} dB", ha="center", va="bottom", fontsize=12, fontweight="bold")
    ax.set_ylim(0, max(d) * 1.2)
    ax.set_ylabel("Noise figure (dB)")
    save(fig, "nf_filter")


# ===================================================================================== board images
def _union(F, g, refs, pad):
    boxes = [F.fp_box(g, r) for r in refs]
    return (min(b[0] for b in boxes) - pad, min(b[1] for b in boxes) - pad,
            max(b[2] for b in boxes) + pad, max(b[3] for b in boxes) + pad)


def board_map(F, g, groups, name, xlim, ylim, size, extra_draw=None):
    """The board with each group of parts boxed and named. groups: dict(label, refs, colour, at=(x, y) of the label,
    ha). Board millimetres; y grows downwards on the picture as in KiCad."""
    fig, ax = plt.subplots(figsize=size)
    F.draw_board(ax, g, [], xlim, ylim, labels=False)
    for grp in groups:
        x0, y0, x1, y1 = _union(F, g, grp["refs"], grp.get("pad", 0.9))
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=True, fc=grp["colour"], alpha=0.16, ec="none", zorder=4))
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec=grp["colour"], lw=2.2, zorder=5))
        tx, ty = grp["at"]
        ax.annotate(grp["label"], xy=(grp.get("anchor") or ((x0 + x1) / 2, (y0 + y1) / 2)), xytext=(tx, ty), fontsize=12.5, fontweight="bold",
                    color=grp["colour"], ha=grp.get("ha", "center"), va="center", zorder=9,
                    bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=grp["colour"], lw=1.2),
                    arrowprops=dict(arrowstyle="-", color=grp["colour"], lw=1.5, shrinkA=0, shrinkB=0))
    if extra_draw:
        extra_draw(ax)
    ax.set_xlim(*xlim)
    ax.set_ylim(ylim[1], ylim[0])
    fig.tight_layout()
    fig.savefig(BUILD / f"{name}.png", dpi=170)
    plt.close(fig)


def board_tx(F, g):
    board_map(F, g, [
        dict(label="Power amplifier (U14)", refs=["U14"], colour=RED, at=(166, 62), anchor=(181, 71.5)),
        dict(label="TX SMA (U15)", refs=["U15"], colour=NAVY, at=(190, 62), anchor=(195.5, 71.8)),
        dict(label="TX output chain: attenuators and coupler", refs=["U12", "U3", "Z1"], colour=TEAL, at=(165, 108), anchor=(180, 80)),
    ], "board_tx", (139, 201), (58, 117), (7.0, 6.2))


def board_if(F, g):
    board_map(F, g, [
        dict(label="Mixer (U29) and its 49.9 ohm bias", refs=["U29", "R51", "R52", "R53", "R54"], colour=NAVY, at=(155, 66), anchor=(173, 88)),
        dict(label="IF amplifier and filter", refs=["U45", "L12", "L13", "L14", "L15", "C13"], colour=RED, at=(152, 113), anchor=(172, 106)),
        dict(label="ADC (U8)", refs=["U8"], colour=TEAL, at=(150, 84), anchor=(154, 90)),
    ], "board_if", (139, 201), (58, 117), (7.0, 6.2))


def board_power(F, g):
    board_map(F, g, [
        dict(label="12 V jack (CON2)", refs=["CON2"], colour=NAVY, at=(106, 88), anchor=(102, 72.5)),
        dict(label="Three bucks (U17 to U19)", refs=["U17", "U18", "U19"], colour=RED, at=(131, 61.5), anchor=(132, 71)),
        dict(label="Buck inductors (L5 to L7)", refs=["L5", "L6", "L7"], colour=TEAL, at=(136, 90), anchor=(126, 73)),
    ], "board_power", (92, 160), (56, 98), (7.0, 4.4))


RF_REFS = ["Z1", "U10", "U1", "U14", "U12", "U3", "U11", "U16", "U13", "U9", "U29", "U26", "U27", "U28", "P1", "P2", "U15"]


def board_outline(F, g, growth_mm):
    """The outline, the 10 to 20 mm of growth on three edges and the RF chain that stays."""
    xs = [p[0] for p in g["outline"]]
    ys = [p[1] for p in g["outline"]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    lo = growth_mm / 2.0   # the 10 mm end of "10 to 20 mm"
    fig, ax = plt.subplots(figsize=(7.4, 5.0))
    F.draw_board(ax, g, [], (x0 - growth_mm - 5, x1 + 5), (y0 - growth_mm - 5, y1 + growth_mm + 5), labels=False)
    for (a, b, w, h) in ((x0, y0 - growth_mm, x1 - x0, growth_mm), (x0, y1, x1 - x0, growth_mm), (x0 - growth_mm, y0 - growth_mm, growth_mm, y1 - y0 + 2 * growth_mm)):
        ax.add_patch(Rectangle((a, b), w, h, fill=True, fc="#d3ecd3", ec="none", alpha=0.85, zorder=0.5))
    for (xa, xb, ya, yb) in ((x0, x1, y0 - lo, y0 - lo), (x0, x1, y1 + lo, y1 + lo), (x0 - lo, x0 - lo, y0 - growth_mm, y1 + growth_mm)):
        ax.plot([xa, xb], [ya, yb], color=GREEN, lw=1.4, ls="--", zorder=1)
    ax.add_patch(Rectangle((x0 - growth_mm, y0 - growth_mm), x1 - x0 + growth_mm, y1 - y0 + 2 * growth_mm, fill=False, ec=GREEN, lw=2, ls="-", zorder=1))
    rx0, ry0, rx1, ry1 = _union(F, g, RF_REFS, 1.0)
    ax.add_patch(Rectangle((rx0, ry0), rx1 - rx0, ry1 - ry0, fill=False, ec=RED, lw=2.2, ls="--", zorder=6))
    kw = dict(fontsize=11.5, fontweight="bold", ha="center", va="center", zorder=9)
    gb = dict(boxstyle="round,pad=0.25", fc="white", ec=GREEN, lw=1.2)
    ax.text((x0 + x1) / 2, y0 - growth_mm * 0.55, "Top edge:\ngrows 10 to 20 mm", color=GREEN, bbox=gb, **kw)
    ax.text((x0 + x1) / 2, y1 + growth_mm * 0.55, "Bottom edge:\ngrows 10 to 20 mm", color=GREEN, bbox=gb, **kw)
    ax.text(x0 - growth_mm / 2, (y0 + y1) / 2, "Side away\nfrom the SMAs:\ngrows\n10 to 20 mm", color=GREEN, bbox=gb, **kw)
    ax.text((rx0 + rx1) / 2, (ry0 + ry1) / 2 - 3, "RF chain stays", color=RED, bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=RED), **kw)
    ax.text(x1 + 6, (y0 + y1) / 2, "SMA edge: fixed", color="#444444", fontsize=11, ha="center", va="center", rotation=90, zorder=9)
    ax.set_xlim(x0 - growth_mm - 3, x1 + 11)
    ax.set_ylim(y1 + growth_mm + 3, y0 - growth_mm - 3)
    fig.tight_layout()
    fig.savefig(BUILD / "board_outline.png", dpi=170)
    plt.close(fig)
    return x1 - x0, y1 - y0


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))
