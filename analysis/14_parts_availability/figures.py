"""Figures, deck and report text of the sourcing report (par-14, reworked by par-21 step 5).

Run by tools/build_report.py with this folder as the working directory. Reads parts/out/routes.csv,
parts/out/purchase_list.csv and the latest snapshot under parts/out/availability/ (avail_data.py:
env FMCW_ROUTES, FMCW_PURCHASE, FMCW_AVAIL_DIR, FMCW_AVAIL_SNAPSHOT name others) and actions.yaml,
the follow-up of every line that needs words. Stops when such a line has no entry; warns when an
entry covers none.

Writes into build/:
    routes.png            lines and units to buy per route
    stock_need.png        buy quantity against JLC and DigiKey stock of the lines that are not plain JLC stock
    board_<key>.png       board map of a follow-up, drawn by the par-13 figure code
                          (analysis/13_parts_final/figures.py: board_geometry, board_locator)
    geom/                 board geometry (cache)
    figures.json          the manifest: figure -> file, kind, sources
    facts.json            the report text (writeup_gen.py)
and deck.yaml (deck_gen.py). Read only: nothing under kicad/ is written.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import matplotlib
import yaml

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUILD = HERE / "build"
sys.path.insert(0, str(HERE))
import avail_data as ad  # noqa: E402

deck_gen = ad.local("deck_gen")        # par-13 has a deck_gen and a writeup_gen too: loaded by path
writeup_gen = ad.local("writeup_gen")

P13 = ROOT / "analysis/13_parts_final"
ROUTE_C = {"jlc-stock": "#7fbf7f", "global-sourcing": "#f0a868", "needs-replacement": "#d9534f",
           "digikey-direct": "#b48ad0"}


def par13():
    """The par-13 figure module (board maps), loaded under its own name."""
    spec = importlib.util.spec_from_file_location("par13_figures", P13 / "figures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.GEOM = BUILD / "geom"   # this analysis keeps its own geometry cache
    return mod


def style():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": "#999999",
                         "axes.spines.top": False, "axes.spines.right": False})


# ------------------------------------------------------------------------------ charts
def routes_chart(data: ad.Data, out: Path):
    """Lines per route, with the lines still to buy darker."""
    c = data.counts()
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    for i, k in enumerate(ad.ROUTES):
        ax.barh(i, c[k]["lines"], color=ROUTE_C[k], edgecolor="white")
        ax.text(c[k]["lines"] + 1, i, f"{c[k]['lines']} lines, {c[k]['to_buy_lines']} to buy, {c[k]['units']} units",
                va="center", fontsize=9.5)
    ax.set_yticks(range(len(ad.ROUTES)), [ad.ROUTE_LABEL[k] for k in ad.ROUTES])
    ax.invert_yaxis()
    ax.set_xlim(0, max(x["lines"] for x in c.values()) * 1.9)
    ax.set_xlabel(f"fitted lines of the 2-RX, {data.boards} boards")
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def stock_chart(data: ad.Data, out: Path):
    """Buy quantity, JLC stock and DigiKey stock (log scale) of every line that is not plain JLC stock."""
    now = {p["refs"] for p in data.buy_now()}
    rows = [r for r in data.lines if r["route"] != "jlc-stock" or r["refs"] in now or r["at_risk"]]
    rows.sort(key=lambda r: (ad.ROUTES.index(r["route"]), r["refs"]))
    fig, ax = plt.subplots(figsize=(11.0, 4.6))
    w = 0.27
    for i, r in enumerate(rows):
        ax.bar(i - w, max(r["buy_qty"], 0.5), w, color="#555555", label="buy quantity (need + spares)" if i == 0 else None)
        ax.bar(i, max(r["jlc_stock"], 0.5), w, color="#7fbf7f", label="JLC stock" if i == 0 else None)
        ax.bar(i + w, max(r["dk_stock"] or 0, 0.5), w, color="#f0a868", label="DigiKey stock" if i == 0 else None)
    ax.set_yscale("log")
    ax.set_ylim(0.4, max([r["jlc_stock"] for r in rows] + [r["dk_stock"] or 0 for r in rows] + [10]) * 3)
    ax.set_xticks(range(len(rows)), [f"{ad.refs_text(r['refs'])[:14]}\n{r['mpn'][:14]}" for r in rows], fontsize=8)
    ax.set_ylabel("parts (log scale; 0 is drawn at 0.5)")
    ax.legend(frameon=False, ncol=3, loc="upper right", fontsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------------------ main
def main():
    data = ad.load()
    items = ad.items_or_die(data, warn=lambda m: print(m, file=sys.stderr))
    BUILD.mkdir(exist_ok=True)
    style()
    manifest: dict = {"snapshot": data.name, "figures": {}}

    def note(name, kind, sources, **extra):
        manifest["figures"][name] = {"kind": kind, "sources": sources, **extra}

    src = ["parts/out/routes.csv", "parts/out/purchase_list.csv"]
    routes_chart(data, BUILD / "routes.png")
    note("routes.png", "chart", src)
    stock_chart(data, BUILD / "stock_need.png")
    note("stock_need.png", "chart", src)

    f13 = par13()
    style()
    spec13 = yaml.safe_load((P13 / "figures.yaml").read_text())
    marks = spec13.get("landmarks") or {}
    geo = f13.board_geometry("2rx")
    for it in items:
        e = it.e
        m = e.get("map") or {}
        refs = list(m.get("refs") or ad.av.fp.split_refs(e["refs"]))
        name = deck_gen.map_name(it)
        f13.board_locator(geo, refs, str(m.get("label", e["name"])), BUILD / name, marks,
                          zoom=float(m.get("zoom", 9)), callout=tuple(m.get("callout", (12, -10))), board="2rx")
        style()
        d, stem = f13.PROJECTS["2rx"]
        note(name, "board_map", [f"{d}/{stem}.kicad_pcb (read headless)"], board="2rx", refs=refs)
    (BUILD / "figures.json").write_text(json.dumps(manifest, indent=1))
    n_slides = deck_gen.write(data, items)
    n_lines = writeup_gen.write(data, items)
    print(f"par-14: snapshot {data.name} (previous {data.prev_name or 'none'}), {len(data.lines)} lines, "
          f"{len(items)} follow-ups, {len(manifest['figures'])} figures, deck.yaml {n_slides} slides, "
          f"report text {n_lines} lines")


if __name__ == "__main__":
    main()
