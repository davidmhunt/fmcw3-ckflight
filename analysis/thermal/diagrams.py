#!/usr/bin/env python3
"""Pictures for the cards of `analysis/thermal/`: the plate as simulated, the heat maps and the temperature bars.

Writes gitignored PNGs into `analysis/thermal/build/fig/`, all drawn from the plate model's results and the survey rows
(nothing is computed here):

    thm_structure.png   the plate as simulated: copper conductance per cell (the zone fills that spread heat) and the heat
                        entering the cells under each part, typical and worst-case dissipation, board outline
    <card>_maps.png     four board temperature maps in one wide row at the 70 C ambient: still air then vented, typical dissipation
                        then worst case, on one scale that stops at the highest rating on the board (emissivity 0); the card's parts marked
    <card>_bars.png     the card's parts or BOM lines: still air and vented, typical and worst-case, against the limit
"""
from __future__ import annotations

import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from analysis.thermal import views as V  # noqa: E402
from analysis.thermal.models import plate as PL  # noqa: E402

OUT = HERE / "build" / "fig"
DPI = 110
NAVY, RED, GREEN, AMBER, GREY = "#012169", "#B3261E", "#1E7E34", "#D98E04", "#64748b"
COL = {"still_typ": "#7fa8d8", "still_max": "#1f5fbf", "vented_typ": "#f0b27a", "vented_max": "#C0561B"}
LAB = {"still_typ": "still air, typical", "still_max": "still air, worst case", "vented_typ": "vented, typical",
       "vented_max": "vented, worst case"}


def _extent(plate):
    ny, nx = plate.mask.shape
    d = plate.dx_m * 1e3
    return (plate.x0_mm, plate.x0_mm + nx * d, plate.y0_mm + ny * d, plate.y0_mm)      # y down, as KiCad draws the board


def _outline(ax, geom):
    ax.add_patch(Polygon(np.array(geom.outline), closed=True, fill=False, ec=NAVY, lw=1.0, zorder=5))


def structure(w: dict) -> pathlib.Path:
    """The plate as simulated: what conducts and where the heat goes in."""
    plate, geom, res = w["plate"], w["geom"], w["res"]
    inp = w["inp"]
    from analysis.thermal.models import plate as PLm
    cells = PLm.footprint_cells(plate, geom.pads, inp["parts"])
    fig, grid = plt.subplots(2, 2, figsize=(10.0, 7.6), dpi=DPI)
    axes = [grid[0][0], grid[0][1], grid[1][0]]
    note = grid[1][1]
    ext = _extent(plate)
    g = np.where(plate.mask, plate.conductance(), np.nan)
    im = axes[0].imshow(g, extent=ext, cmap="viridis", interpolation="nearest")
    axes[0].set_title("Copper conductance, W/K per cell\n(six-layer zone fills; FR-4 conducts nothing)", fontsize=11, color=NAVY)
    fig.colorbar(im, ax=axes[0], shrink=0.75)
    for ax, diss, lab in ((axes[1], "typ", "typical"), (axes[2], "max", "worst-case")):
        q, book = PLm.heat_map(plate, inp["parts"], cells, diss)
        qq = np.where(plate.mask & (q > 0), q * 1e3, np.nan)
        im = ax.imshow(qq, extent=ext, cmap="inferno", interpolation="nearest")
        ax.set_title(f"Heat entering each cell, mW, {lab}\n"
                     f"{book['placed_w']:.2f} W under parts + {book['spread_w']:.2f} W spread", fontsize=11, color=NAVY)
        fig.colorbar(im, ax=ax, shrink=0.75)
    for ax in axes:
        _outline(ax, geom)
        ax.set_xlim(ext[0] - 1, ext[1] + 1)
        ax.set_ylim(ext[2] + 1, ext[3] - 1)
        ax.set_aspect("equal")
        ax.set_xlabel("x, mm")
    axes[0].set_ylabel("y, mm")
    note.axis("off")
    note.text(0.0, 0.97, "How to read the plate\n\n"
              "- each 0.5 mm cell conducts to its four\n  neighbours through the copper of the six\n  layers (top left); FR-4 conducts nothing\n"
              "- the heat of a part enters under its pads\n  (top right: typical, bottom left: worst case)\n"
              "- both faces lose heat by convection at h\n  per face: still air 10, vented 20 W/m2K;\n  edges and cables lose nothing\n"
              "- emissivity 0 (convection only) is the\n  headline, emissivity 1 the bracket", fontsize=12, va="top", color=NAVY)
    fig.suptitle("The plate as simulated: 0.5 mm grid, film coefficient h on both faces", fontsize=13, color=NAVY)
    fig.tight_layout()
    p = OUT / "thm_structure.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def maps(w: dict, card: str, title: str, marks: list[tuple[str, float, float, str]], label: bool, valid_c: float) -> pathlib.Path:
    """Four maps in one row (still air then vented, typical dissipation then worst case) at 70 C with `marks` = (ref, x, y, colour).

    One wide row, large type: the deck draws a wide figure across the slide, so the type keeps its size there. The colour scale stops
    at `valid_c`, the highest temperature any sheet of this board rates: above it the model's number is a bound, not a prediction
    (docs/design-review-decks.md), so the cell is drawn in one colour and no temperature above it is printed."""
    plate, geom, res = w["plate"], w["geom"], w["res"]
    arrs = {(c, d): res["maps"][V.key(c, d)] for c in V.COOLING for d in V.DISS}
    vmin = 70.0
    ext = _extent(plate)
    cmap = matplotlib.colormaps["turbo"].copy()
    cmap.set_over("#2b0a3d")
    fig, axes = plt.subplots(1, 4, figsize=(13.6, 3.1), dpi=DPI)
    im = None
    for ax, (d, c) in zip(axes, ((d, c) for d in V.DISS for c in V.COOLING)):
        a = arrs[(c, d)]
        im = ax.imshow(a, extent=ext, cmap=cmap, vmin=vmin, vmax=valid_c, interpolation="nearest")
        _outline(ax, geom)
        h = w["inp"]["film"][c]["h_w_m2k"]
        tot = next(x["q_in_w"] for x in res["cases"] if x["key"] == V.key(c, d))
        ax.set_title(f"{'Still air' if c == 'still' else 'Vented'}, {'typical' if d == 'typ' else 'worst case'}\n"
                     f"{h:g} W/m2K per face, {tot:.2f} W", fontsize=11.5, color=NAVY)
        placed: list[tuple[float, float]] = []
        for ref, x, y, col in marks:
            near = sum(1 for (px, py) in placed if abs(px - x) < 9 and abs(py - y) < 6)
            off = ((3, 3), (3, -13), (-24, 3), (-24, -13), (3, 17))[min(near, 4)]
            ax.plot([x], [y], "o", mfc="none" if not label else col, mec="white" if label else col, ms=6 if label else 3.5, mew=0.9, zorder=6)
            if label:
                ax.annotate(ref, (x, y), xytext=off, textcoords="offset points", fontsize=9.5, color="white",
                            bbox=dict(boxstyle="round,pad=0.1", fc="black", ec="none", alpha=0.6), zorder=7)
            placed.append((x, y))
        ax.set_xlim(ext[0] - 1, ext[1] + 1)
        ax.set_ylim(ext[2] + 1, ext[3] - 1)
        ax.set_aspect("equal")
        ax.tick_params(labelsize=9.5)
    fig.subplots_adjust(left=0.035, right=0.925, top=0.66, bottom=0.15, wspace=0.17)
    cax = fig.add_axes([0.94, 0.15, 0.011, 0.51])
    cb = fig.colorbar(im, cax=cax, extend="max")
    cb.ax.tick_params(labelsize=9.5)
    cb.set_label(f"C; dark: above {valid_c:g} C", fontsize=9.5)
    fig.suptitle(f"{title}: board temperature at 70 C ambient, emissivity 0 (above {valid_c:g} C, the highest rating on the board, the cell is a bound)",
                 fontsize=11.5, color=NAVY, y=0.985)
    p = OUT / f"{card}_maps.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def bars(card: str, title: str, items: list[dict], note: str) -> pathlib.Path:
    """Horizontal grouped bars per item: the four headline cases, a tick at the limit. The axis starts below the lowest limit so
    a limit at or under the 70 C ambient is drawn inside the axes, not on its spine."""
    n = len(items)
    fig_h = max(3.9, 0.6 * n + 3.1)
    fig, ax = plt.subplots(figsize=(10.0, fig_h), dpi=DPI)
    h = 0.2
    y0 = np.arange(n)
    lo = 70.0
    for k, (c, d) in enumerate((c, d) for c in V.COOLING for d in V.DISS):
        s = f"{c}_{d}"
        vals = [it["vals"][s] if it["vals"][s] is not None else np.nan for it in items]
        ax.barh(y0 + (k - 1.5) * h, np.array(vals) - lo, left=lo, height=h * 0.92, color=COL[s], label=LAB[s])
    lims = [it["limit"] for it in items if it["limit"] is not None]
    for i, it in enumerate(items):
        if it["limit"] is not None:
            ax.plot([it["limit"]] * 2, [i - 0.45, i + 0.45], color=RED, lw=2.4, zorder=4)
    ax.plot([], [], color=RED, lw=2.4, label="limit of the sheet")
    ax.axvline(70, color=GREY, lw=0.9, ls=":")
    x_lo = min([lo] + lims) - 12.0
    ax.set_xlim(left=x_lo)
    ax.set_yticks(y0)
    ax.set_yticklabels([it["label"] for it in items], fontsize=11.5)
    ax.tick_params(axis="x", labelsize=11.5)
    ax.invert_yaxis()
    ax.set_xlabel(f"temperature, C, at 70 C ambient, emissivity 0\n({note});\nbars start at the 70 C ambient", fontsize=11)
    ax.set_title(title, fontsize=11.5, color=NAVY, loc="left", wrap=True)
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=11, frameon=False)   # below the axis label, never over it
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout(rect=(0, 1.1 / fig_h, 1, 1))
    p = OUT / f"{card}_bars.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def draw_all(w: dict, rows: dict) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    parts = w["inp"]["parts"]
    valid_c = next(iter(rows.values()))["valid_c"]
    n = 0
    structure(w)
    n += 1
    for cid, title, refs in V.TJ_CARDS:
        rs = [x for x in refs if V.tj_id(x) in rows]
        marks = [(x, parts[x]["x_mm"], parts[x]["y_mm"], RED if rows[V.tj_id(x)]["worst"] > rows[V.tj_id(x)]["limit_c"] else GREEN) for x in rs]
        maps(w, f"tj_{cid}", title, marks, True, valid_c)
        items = [{"label": f"{x}  {rows[V.tj_id(x)]['mpn']}", "limit": rows[V.tj_id(x)]["limit_c"],
                  "vals": {f"{c}_{d}": rows[V.tj_id(x)][f"val_{c}_{d}_req_max"] for c in V.COOLING for d in V.DISS}} for x in rs]
        bars(f"tj_{cid}", f"{title}: junction (or local) temperature at 70 C ambient against the sheet's limit", items,
             "junction where the sheet gives a thermal resistance, else local")
        n += 2
    for cid, title, keys in V.bom_cards(w["rr"]):
        marks, items = [], []
        for k in keys:
            row = rows[V.bom_id(k)]
            for ref in row["placed_refs"]:
                marks.append((ref, parts[ref]["x_mm"], parts[ref]["y_mm"], RED if (row["limit_c"] is not None and row["worst"] > row["limit_c"]) else AMBER))
            items.append({"label": f"{row['mpn'] or row['values'][0]}  x{row['n']}", "limit": row["limit_c"],
                          "vals": {f"{c}_{d}": row[f"val_{c}_{d}_req_max"] for c in V.COOLING for d in V.DISS}})
        maps(w, cid, title, marks, False, valid_c)
        bars(cid, f"{title}: hottest instance of each BOM line against the sheet's upper limit", items,
             "hottest instance, junction for junction-rated lines")
        n += 2
    return n
