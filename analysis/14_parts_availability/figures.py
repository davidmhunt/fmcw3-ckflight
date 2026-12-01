"""Figures, deck and report text of the parts-availability report (par-14 step 3, Rev A layout).

Run by tools/build_report.py with this folder as the working directory (env FMCW_TARGETS names the
target set). Reads the latest snapshot under parts/out/availability/ (avail_data.py: env
FMCW_AVAIL_DIR names another base folder, FMCW_AVAIL_SNAPSHOT one folder) and actions.yaml, the
follow-up of every line that needs a decision. Stops when a flagged line has no entry in
actions.yaml; warns when an entry covers nothing flagged.

Writes into build/:
    margin_all.png             stock / need of every line, one panel per board
    how_bought.png             how the lines of each board are bought
    stock_<key>.png            need against stock of a section's line (or of both boards together)
    board_<key>.png            board map of a section, drawn by the par-13 figure code
                               (analysis/13_parts_final/figures.py: board_geometry, board_locator)
    sch_<key>.png              schematic crop of a section that names one (par-13 schematic_figure)
    geom/                      board geometry and schematic renders (cache)
    figures.json               the manifest: figure -> file, kind, sources
    facts.json                 the report text (writeup_gen.py)
and deck.yaml (deck_gen.py). Read only: nothing under kicad/ or kicad-1rx/ is written.
"""
from __future__ import annotations

import importlib.util
import json
import os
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
NAVY, GREY = "#012169", "#8a8f98"
STATUS_C = {"cannot-build": "#c62828", "no-spare": "#ef6c00", "low-margin": "#f9a825", "unknown": "#7e57c2",
            "ok": "#2e7d32"}
HOW_C = {"JLC stock": "#9ccc9c", "JLC stock (pre-bought)": "#5a9e5a", "JLC global sourcing": "#f0a868",
         "DigiKey, hand-solder": "#b48ad0"}


def par13():
    """The par-13 figure module (board maps, schematic crops), loaded under its own name."""
    spec = importlib.util.spec_from_file_location("par13_figures", P13 / "figures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.GEOM = BUILD / "geom"   # this analysis keeps its own geometry cache
    return mod


def style():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": "#999999",
                         "axes.spines.top": False, "axes.spines.right": False})


# ------------------------------------------------------------------------------ charts
def margin_chart(data: ad.Data, out: Path):
    """Every line with stock data: stock divided by need, sorted, one panel per board, log scale."""
    fig, axes = plt.subplots(2, 1, figsize=(12.5, 6.2), sharey=True)
    top = max([r["ratio"] for r in data.lines if r["ratio"]] + [10])
    for ax, b in zip(axes, ad.BOARDS):
        rs = sorted([r for r in data.lines if r["board"] == b and r["ratio"] is not None], key=lambda r: r["ratio"])
        base = 0.1
        ax.bar(range(len(rs)), [max(r["ratio"], 0.15) - base for r in rs], bottom=base,
               color=[STATUS_C[r["status"]] for r in rs], width=0.8)
        ax.set_yscale("log")
        ax.set_ylim(base, top * 20)
        ax.axhline(1, color="#333333", lw=1)
        ax.axhline(av_factor(), color="#333333", lw=0.8, ls="--")
        ax.text(len(rs) + 0.5, 1, " need", va="center", fontsize=9)
        ax.text(len(rs) + 0.5, av_factor(), f" {av_factor()} x need", va="bottom", fontsize=9)
        low = [(i, r) for i, r in enumerate(rs) if r["status"] != "ok" or r["ratio"] < av_factor() + 1]
        for k, (i, r) in enumerate(low):
            ax.annotate(f"{r['refs'].replace(';', ', ')[:18]} ({r['ratio']:.1f} x)", (i, max(r["ratio"], 0.15)),
                        xytext=(4 + 16 * k, top / 5), fontsize=9.5, color=STATUS_C[r["status"]], fontweight="bold",
                        arrowprops=dict(arrowstyle="-", color=STATUS_C[r["status"]], lw=0.9))
        ax.set_xlim(-1, len(rs) + 6)
        ax.set_xticks([])
        ax.set_ylabel("stock / need")
        n_bad = sum(r["status"] != "ok" for r in rs)
        ax.set_title(f"{ad.BOARD[b]} board: {len(rs)} lines with stock data, {n_bad} below {av_factor()} x need",
                     fontsize=11, loc="left", color="#333333")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in STATUS_C.values()]
    fig.legend(handles, [data.label(c) for c in STATUS_C], loc="upper right", ncol=5, frameon=False, fontsize=9.5)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(out, dpi=200)
    plt.close(fig)


def av_factor() -> int:
    return ad.av.THIN_FACTOR + 1


def how_chart(data: ad.Data, out: Path):
    """How the lines on each board are bought (count of lines)."""
    fig, ax = plt.subplots(figsize=(6.2, 3.2))
    for i, b in enumerate(ad.BOARDS):
        left = 0
        for h, c in HOW_C.items():
            n = sum(r["board"] == b and r["how"] == h for r in data.lines)
            if n:
                ax.barh(i, n, left=left, color=c, edgecolor="white")
                ax.text(left + n / 2, i, str(n), ha="center", va="center", fontsize=10,
                        color="white" if h != "JLC stock" else "#222222", fontweight="bold")
                left += n
    ax.set_yticks([0, 1], [ad.BOARD[b] for b in ad.BOARDS])
    ax.invert_yaxis()
    ax.set_xlabel("parts lines")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in HOW_C.values()]
    ax.legend(handles, list(HOW_C), loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=2, frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def stock_bar(data: ad.Data, r: dict, out: Path):
    """Need (placed + spares) against what is bought or orderable, for one line."""
    fig, ax = plt.subplots(figsize=(5.6, 2.6))
    ax.barh(1, r["build_need"], color="#9fa8b8", label=f"{data.boards} boards")
    if r["need"] > r["build_need"]:
        ax.barh(1, r["need"] - r["build_need"], left=r["build_need"], color="#d0d5dd", label="spares")
    ax.text(r["need"] + 0.1, 1, f" need {r['need']}", va="center", fontsize=10)
    inv = r["inventory_used"] if r["route"] == "jlc-library" else 0
    stock = r["stock"] or 0
    if inv:
        ax.barh(0, inv, color="#5a9e5a", label="bought, in JLC library")
    if stock - inv:
        ax.barh(0, stock - inv, left=inv, color="#9ccc9c",
                label="DigiKey stock" if r["where"] == "DigiKey" else "JLC stock")
    ax.text(stock + 0.1, 0, f" have {fmt(r['stock'])}", va="center", fontsize=10, color=STATUS_C[r["status"]],
            fontweight="bold")
    ax.axvline(r["build_need"], color="#333333", lw=1, ls=":")
    hi = max(r["need"], stock)
    ax.set_xlim(0, hi * 1.35 + 1)
    ax.set_yticks([0, 1], ["have", "need"])
    ax.set_xlabel("parts")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=2, frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def shared_bar(data: ad.Data, s: dict, out: Path):
    """Both boards' need against the one JLC stock they draw on."""
    fig, ax = plt.subplots(figsize=(5.6, 2.6))
    n2, n1 = s["need_2rx"], s["need_1rx"]
    ax.barh(1, n2, color="#007a87", label=f"2-RX need ({n2})")
    ax.barh(1, n1, left=n2, color="#c86b00", label=f"1-RX need ({n1})")
    ax.text(n2 + n1 + 0.1, 1, f" need {n2 + n1}", va="center", fontsize=10)
    inv, stock = s["inventory"] or 0, s["stock"] or 0
    if inv:
        ax.barh(0, inv, color="#5a9e5a", label="bought, in JLC library")
    if stock - inv:
        ax.barh(0, stock - inv, left=inv, color="#9ccc9c", label="JLC stock")
    ax.text(stock + 0.1, 0, f" have {fmt(s['stock'])}", va="center", fontsize=10, color=STATUS_C[s["status"]],
            fontweight="bold")
    ax.axvline(n2 + n1, color="#333333", lw=1, ls=":")
    ax.set_xlim(0, max(n2 + n1, stock) * 1.3 + 1)
    ax.set_yticks([0, 1], ["have", "need"])
    ax.set_xlabel("parts, both boards")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=2, frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def fmt(n) -> str:
    return ad.fmt(n)


# ------------------------------------------------------------------------------ main
def main():
    ts_name = os.environ.get("FMCW_TARGETS", "default")
    data = ad.load()
    items = ad.items_or_die(data, warn=lambda m: print(m, file=sys.stderr))
    BUILD.mkdir(exist_ok=True)
    style()
    manifest: dict = {"snapshot": data.name, "figures": {}}

    def note(name, kind, sources, **extra):
        manifest["figures"][name] = {"kind": kind, "sources": sources, **extra}

    src = [f"parts/out/availability/{data.name}/lines.csv"]
    margin_chart(data, BUILD / "margin_all.png")
    note("margin_all.png", "chart", src)
    how_chart(data, BUILD / "how_bought.png")
    note("how_bought.png", "chart", src)

    f13 = par13()
    style()
    spec13 = yaml.safe_load((P13 / "figures.yaml").read_text())
    marks = spec13.get("landmarks") or {}
    geo: dict = {}
    rec = None
    for it in items:
        e = it.e
        fig = deck_gen.chart_name(it)
        if e.get("schematic"):
            sc = e["schematic"]
            board = sc.get("board", it.boards[0])
            if rec is None:
                import targets as tg
                rec = f13.Records({"snapshot": str(data.snap)}, tg.load(ts_name))
            info = f13.schematic_figure(rec, board, list(sc["refs"]), BUILD / fig, float(sc.get("margin", 18)),
                                        bool(sc.get("whole")), str(sc.get("title", "")))
            note(fig, "schematic", [f"{info['sheet']} (read headless)"], **info)
        elif fig.startswith("stock_shared_"):
            shared_bar(data, it.shared, BUILD / fig)
            note(fig, "chart", [f"parts/out/availability/{data.name}/shared.csv"])
        elif fig:
            stock_bar(data, it.primary, BUILD / fig)
            note(fig, "chart", src)
        m = e.get("map") or {}
        board = m.get("board", it.boards[0])
        if board not in geo:
            geo[board] = f13.board_geometry(board)
        refs = list(m.get("refs") or ad.av.fp.split_refs(e["refs"]))
        name = deck_gen.map_name(it)
        f13.board_locator(geo[board], refs, str(m.get("label", e["name"])), BUILD / name, marks,
                          zoom=float(m.get("zoom", 9)), callout=tuple(m.get("callout", (12, -10))), board=board)
        style()
        d, stem = f13.PROJECTS[board]
        note(name, "board_map", [f"{d}/{stem}.kicad_pcb (read headless)"], board=board, refs=refs)
    (BUILD / "figures.json").write_text(json.dumps(manifest, indent=1))
    n_slides = deck_gen.write(data, items)
    n_lines = writeup_gen.write(data, items)
    print(f"par-14: snapshot {data.name} (previous {data.prev_name or 'none'}), {len(data.lines)} lines, "
          f"{len(items)} sections, {len(manifest['figures'])} figures, deck.yaml {n_slides} slides, "
          f"report text {n_lines} lines")


if __name__ == "__main__":
    main()
