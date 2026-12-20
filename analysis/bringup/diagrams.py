#!/usr/bin/env python3
"""Board pictures for the cards of `analysis/bringup/`: one or more for every evaluation (BRU-01 to BRU-04) -> `build/fig/` (gitignored).

Drawn from `sim/survey.json` and the board file (`kicad/fmcw3.kicad_pcb`, opened read-only through `inputs.py`: every pad of the file is
drawn grey, the outline from `analysis/_shared/board_geometry.py`). Nothing is typed here except labels, colours and drawing positions;
the rows each picture shows are the rows of its card in `cards.yaml` (card ids: `bru01_*`, `bru02_*`, `bru03_*`, `bru04_rf_*`, `bru04_meas_*`).

    bru01_<k>.png        BRU-01  the probe pad of each net of the card (green: passive or through-hole pad, amber: IC or connector pad, red:
                         the nearest ground pad is beyond the screening distance), the ground pad beside it, class and pad in the label
    bru02_option_<a|b|c>.png  BRU-02  one picture per isolation option: the regulators and parts it touches, the break locations, the states it creates
    bru03_ladder.png     BRU-03  the stage ladder: rails added and the sequencing verdict of entering, sitting and leaving each stage
    bru03_current.png    BRU-03  the 12 V current limit of each stage beside the board with each regulator named by the stage that brings its rail up
    bru03_clocks.png     BRU-03  clock sources and the probe pad of every clock net on the board
    bru04_rf_<k>.png     BRU-04  the RF chain (existing connectors and missing u.FL taps) above the board with the points of the card
    bru04_meas_<k>.png   BRU-04  the nets a bench measurement names, access today (green) or none (red), on the board

    ./run uv run python analysis/bringup/diagrams.py
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import yaml  # noqa: E402
from matplotlib.collections import PatchCollection  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from analysis._shared import board_geometry as BG  # noqa: E402
from analysis.bringup import inputs as IN  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"
CARDS_YAML = HERE / "cards.yaml"
FIG_DIR = HERE / "build" / "fig"
DPI = 140
GREEN, AMBER, RED, BLUE, NAVY, ORANGE, SLATE, PAD = "#15803d", "#d97706", "#dc2626", "#1d4ed8", "#012169", "#e07b00", "#334155", "#c9ced6"
VERDICT_COLOUR = {"safe": GREEN, "unsafe": RED, "not screened": AMBER, "not judged": AMBER}
ROLE_FULL = {"rail": "rail", "supply": "supply", "enable": "enable", "power_good": "power-good", "reset": "reset", "config": "configuration", "clock": "clock"}


# ------------------------------------------------------------------------------------------------------------------ board canvas
class Board:
    """The board outline and every pad of the board file, millimetres, y downwards (as the board file)."""

    def __init__(self) -> None:
        geo = BG.read()
        self.outline = list(geo.outline)
        xs, ys = [p[0] for p in self.outline], [p[1] for p in self.outline]
        self.box = (min(xs), min(ys), max(xs), max(ys))
        self.pads = IN.board_pads()
        self.fps = IN.board_footprints()
        self.by_ref: dict[str, list[dict[str, Any]]] = {}
        for p in self.pads:
            self.by_ref.setdefault(p["ref"], []).append(p)

    def pad(self, ref: str, number: str) -> dict[str, Any] | None:
        return next((p for p in self.by_ref.get(ref, []) if p["pad"] == number), None)

    def centre(self, ref: str) -> tuple[float, float] | None:
        ps = self.by_ref.get(ref)
        if ps:
            return (sum(p["x"] for p in ps) / len(ps), sum(p["y"] for p in ps) / len(ps))
        fp = self.fps.get(ref)
        return (fp["x"], fp["y"]) if fp else None

    def extent(self, ref: str, margin: float = 0.4) -> tuple[float, float, float, float] | None:
        ps = self.by_ref.get(ref)
        if not ps:
            return None
        return (min(p["x"] - p["w"] / 2 for p in ps) - margin, min(p["y"] - p["h"] / 2 for p in ps) - margin,
                max(p["x"] + p["w"] / 2 for p in ps) + margin, max(p["y"] + p["h"] / 2 for p in ps) + margin)

    def net_pos(self, net: str, hint: dict[str, Any] | None = None) -> tuple[float, float] | None:
        """Where to mark a net: the pad the survey chose, else a pad of the net (passive first)."""
        if hint and "x" in hint:
            return hint["x"], hint["y"]
        ps = [p for p in self.pads if p["net"] == net]
        if not ps:
            return None
        ps.sort(key=lambda p: (0 if p["ref"][0] in "RCLFD" else 1, p["ref"]))
        return ps[0]["x"], ps[0]["y"]


class Canvas:
    def __init__(self, board: Board, title: str = "", width_in: float = 12.4, top: float = 0.0, bottom: float = 0.0, ax=None, fig=None) -> None:
        self.b = board
        x0, y0, x1, y1 = board.box
        self.x0, self.y0, self.x1, self.y1 = x0 - 2, y0 - 2, x1 + 2, y1 + 2
        aspect = (self.y1 - self.y0) / (self.x1 - self.x0)
        if ax is None:
            h_board = width_in * aspect
            h = h_board + top + bottom + (0.35 if title else 0.05)
            self.fig = plt.figure(figsize=(width_in, h), dpi=DPI)
            self.ax = self.fig.add_axes([0.005, bottom / h, 0.99, h_board / h])
            if title:
                self.fig.text(0.008, 1 - 0.07 / h, title, fontsize=9.5, color=NAVY, va="top", fontweight="bold")
        else:
            self.fig, self.ax = fig, ax
        self.ax.set_xlim(self.x0, self.x1)
        self.ax.set_ylim(self.y1, self.y0)
        self.ax.set_aspect("equal", adjustable="box")
        self.ax.axis("off")
        self.ax.add_patch(Polygon(board.outline, closed=True, fill=False, ec="#6b7280", lw=0.9))
        rects = [Rectangle((p["x"] - p["w"] / 2, p["y"] - p["h"] / 2), p["w"], p["h"]) for p in board.pads]
        self.ax.add_collection(PatchCollection(rects, fc=PAD, ec="none", zorder=1))

    def mark(self, xy, colour: str, r: float = 1.1, marker: str = "o", z: int = 6, lw: float = 1.4, fill: bool = True) -> None:
        self.ax.scatter([xy[0]], [xy[1]], s=(r * 6.3) ** 2, marker=marker, facecolors=colour if fill else "none", edgecolors=colour if not fill else "white",
                        linewidths=lw, zorder=z)

    def part(self, ref: str, colour: str, label: str | None = None, fill: bool = True, margin: float = 0.5, lw: float = 1.3, fs: float = 7.0) -> None:
        e = self.b.extent(ref, margin)
        if e is None:
            return
        self.ax.add_patch(Rectangle((e[0], e[1]), e[2] - e[0], e[3] - e[1], fc=colour if fill else "none", ec=colour, lw=lw, alpha=0.4 if fill else 1.0, zorder=4))
        self.ax.add_patch(Rectangle((e[0], e[1]), e[2] - e[0], e[3] - e[1], fc="none", ec=colour, lw=lw, zorder=5))
        if label:
            self.ax.text((e[0] + e[2]) / 2, e[1] - 0.4, label, ha="center", va="bottom", fontsize=fs, color=colour, fontweight="bold", zorder=8,
                         bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.3))

    def callouts(self, items: list[dict[str, Any]], fs: float = 6.2, rows: int = 2) -> None:
        """Labels in a row above and a row below the board, each tied to its point by a leader line (no label sits on the board)."""
        if not items:
            return
        items = sorted(items, key=lambda i: i["xy"][0])
        top, bottom = items[0::2], items[1::2]
        for group, y, va, sign in ((top, self.y0 - 0.3, "bottom", -1), (bottom, self.y1 + 0.3, "top", 1)):
            n = len(group)
            if not n:
                continue
            xs = [self.x0 + (self.x1 - self.x0) * (i + 0.5) / n for i in range(n)]
            for k, (it, lx) in enumerate(zip(group, xs)):
                ly = y + sign * 0.0
                tier = (k % rows) * 2.6 * sign
                ax_, ay_ = it["xy"]
                self.ax.plot([ax_, lx], [ay_, ly + tier], color=it.get("colour", SLATE), lw=0.55, zorder=3, clip_on=False)
                self.ax.text(lx, ly + tier, it["text"], ha="center", va=va, fontsize=fs, color=it.get("colour", SLATE), zorder=9, clip_on=False,
                             bbox=dict(fc="white", ec=it.get("colour", SLATE), lw=0.4, pad=1.2, alpha=0.95))

    def legend(self, entries: list[tuple[str, str, str]], y: float = 0.004) -> None:
        h = [Line2D([0], [0], marker=m, color="none", markerfacecolor=c, markeredgecolor="white", markersize=7) for c, m, _ in entries]
        self.fig.legend(h, [t for _, _, t in entries], loc="lower left", bbox_to_anchor=(0.006, y), fontsize=7, frameon=False, ncol=len(entries), columnspacing=1.5,
                        handletextpad=0.3)

    def save(self, name: str) -> pathlib.Path:
        FIG_DIR.mkdir(parents=True, exist_ok=True)
        out = FIG_DIR / name
        self.fig.savefig(out, dpi=DPI)
        plt.close(self.fig)
        return out


def _load() -> tuple[dict[str, Any], dict[str, Any], Board]:
    doc = json.loads(SURVEY_JSON.read_text())
    cards = {c["id"]: c for c in yaml.safe_load(CARDS_YAML.read_text())["cards"]}
    return doc, cards, Board()


# ------------------------------------------------------------------------------------------------------------------ BRU-01
def bru01(doc: dict, card: dict, b: Board, cid: str) -> pathlib.Path:
    by_net = {r["net"]: r for r in doc["rows"].values() if r.get("net") and r.get("cls") and not r.get("tp_row")}      # a net's own row, with or without a probe pad
    own = lambda r: doc["rows"][r].get("tp_row") or doc["rows"][r].get("net_of")                   # a rail's Rule 9 row and the companion rows are drawn at the net's probe pad
    rows = [by_net[doc["rows"][r].get("net") or doc["rows"][r]["net_of"]] if own(r) else doc["rows"][r] for r in card["rows"]]
    rows = [r for i, r in enumerate(rows) if r["id"] not in {x["id"] for x in rows[:i]}]
    reach = doc["counts"]["reach_mm"]
    cv = Canvas(b, title=f"{card['title']}", top=0.9, bottom=1.25)
    items, absent = [], []
    for r in rows:
        a = r.get("access")
        if not a:
            absent.append(r)
            continue
        far = a["ground_mm"] is None or a["ground_mm"] > reach
        col = RED if far else (AMBER if a["rank"] == 3 else GREEN)
        if a.get("ground") and a.get("ground_x") is not None:
            cv.ax.plot([a["x"], a["ground_x"]], [a["y"], a["ground_y"]], color=BLUE, lw=0.8, zorder=5)     # the ground pad as the board file places it (a part can have two pads of one number)
            cv.mark((a["ground_x"], a["ground_y"]), BLUE, r=0.55, marker="s", z=7)
        cv.mark((a["x"], a["y"]), col)
        gm = "no ground pad on the side" if a["ground_mm"] is None else f"GND {a['ground_mm']:.1f} mm"
        items.append({"xy": (a["x"], a["y"]), "colour": col,
                      "text": f"{r['net']}  [{ROLE_FULL.get(r['cls'], r['cls'])}]\n{a['ref']}.{a['pad']}, {gm}" + ("  (BU3: board differs)" if r.get("board_differs") else "")})
    cv.callouts(items, rows=3)
    note = "; ".join(f"{r['id']} ({'no pad' if r.get('typ') is None else format(r['typ'], 'g') + ' ' + str(r.get('unit'))})" for r in absent)
    if absent:
        cv.fig.text(0.008, 0.045, "no geometry in the board file, not drawn: " + note, fontsize=7, color=RED)
    cv.legend([(GREEN, "o", "passive or through-hole pad"), (AMBER, "o", "IC or connector pad only"), (RED, "o", f"nearest ground pad beyond {reach:g} mm"),
               (BLUE, "s", "nearest ground pad (line joins it)")], y=0.012)
    return cv.save(f"{cid}.png")


# ------------------------------------------------------------------------------------------------------------------ BRU-02
def bru02(doc: dict, card: dict, b: Board, cid: str) -> pathlib.Path:
    """One option per picture (a board about 9 in wide, labels 8 to 9 pt) so that it reads at slide size; the states it creates are listed under the board."""
    key = cid.rsplit("_", 1)[1]
    o = doc["isolation"]["options"][key]
    fpga_ref = "U30"
    n_lines = 3 + len(o["states"])
    cv = Canvas(b, title=card["title"], width_in=9.0, top=0.3, bottom=0.45 + 0.19 * n_lines)
    ax = cv.ax
    cv.part(fpga_ref, SLATE, fpga_ref + " FPGA", fill=False, margin=1.2, lw=1.0, fs=8.5)
    for ref in o.get("regulators_touched", []):
        cv.part(ref, ORANGE, ref, fs=8.5)
    if key == "a":
        for br in o["breaks"]:
            reg = br["regulator"]
            for pt in br["regulator_side"][:1]:
                pos = b.centre(pt.split(".")[0])
                if pos:
                    cv.mark(pos, RED, r=1.3, marker="X", z=9)
                    ax.text(pos[0] + 1.5, pos[1] + 2.4, f"break {br['rail']}", fontsize=8.5, color=RED, fontweight="bold", zorder=9)
            if not br["regulator_side"]:
                pos = b.centre(reg)
                if pos:
                    cv.mark((pos[0], pos[1] + 2.5), RED, r=1.3, marker="X", z=9)
                    ax.text(pos[0] + 1.5, pos[1] + 5.0, f"break {br['rail']}", fontsize=8.5, color=RED, fontweight="bold", zorder=9)
        head = f"option (a): {o['n_breaks']} breaks, one per FPGA rail output ({', '.join(br['rail'] for br in o['breaks'])})"
    elif key == "b":
        for ref in o["digital_regulators"]:
            cv.part(ref, BLUE, ref, fs=8.5)
        for ref in o["rf_pa_regulators"]:
            cv.part(ref, GREEN, ref, fs=8.5)
        pos = b.centre("FB11")
        if pos:
            cv.mark(pos, RED, r=1.3, marker="X", z=9)
            ax.text(pos[0] + 1.5, pos[1] + 2.6, "break at the 12 V node", fontsize=8.5, color=RED, fontweight="bold", zorder=9)
        head = f"option (b): {o['n_breaks']} break between the RF/PA supply ({', '.join(o['rf_side_rails'])}) and the digital side"
    else:
        pos = b.centre("CON2")
        if pos:
            cv.mark(pos, GREEN, r=1.5, marker="s", z=9)
            ax.text(pos[0] + 2.0, pos[1] - 2.5, "bench supply, current limited", fontsize=8.5, color=GREEN, fontweight="bold", zorder=9)
        head = "option (c): no breaks, current-limited bench supply at the 12 V input only"
    cn = o["counts"]
    lines = [head, f"touches: {', '.join(o.get('regulators_touched', [])) or 'no part'}; powered states created, as judged by sequencing (entering, sitting, leaving):"]
    lines += [f"  {s['id']}: {s['seq_verdict']}" for s in o["states"]]
    lines.append(f"{cn['safe']} safe, {cn['unsafe']} unsafe, {cn['not screened']} not screened, {cn['not judged']} not judged. Break positions are drawn at the part the option names.")
    cv.fig.text(0.012, 0.02, "\n".join(lines), fontsize=8.5, va="bottom", color=SLATE, family="monospace")
    return cv.save(f"{cid}.png")


# ------------------------------------------------------------------------------------------------------------------ BRU-03
def bru03_ladder(doc: dict, card: dict, b: Board) -> pathlib.Path:
    """The stage ladder as a matrix: one line per stage, the rails it adds, and the verdict of entering, sitting and leaving it."""
    stages = doc["stages"]["stages"]
    n = len(stages)
    fig = plt.figure(figsize=(9.0, 1.4 + 0.72 * n), dpi=DPI)      # about 1.4 : 1, so that the card puts its text beside the picture
    ax = fig.add_axes([0.01, 0.06, 0.98, 0.82])
    ax.set_xlim(0, 10)
    ax.set_ylim(0, n + 1)
    ax.axis("off")
    fig.text(0.008, 0.985, card["title"], fontsize=10.5, color=NAVY, va="top", fontweight="bold")
    heads = [(0.1, "stage"), (1.0, "rails added"), (4.4, "entering"), (5.6, "sitting"), (6.8, "leaving (12 V off)"), (8.5, "stage verdict")]
    for x, t in heads:
        ax.text(x, n + 0.45, t, fontsize=9, fontweight="bold", color=NAVY, va="center")
    for i, s in enumerate(stages):
        y = n - 1 - i + 0.45
        ax.text(0.1, y, f"{s['id']} {s['state']}", fontsize=9, va="center", color=SLATE)
        ax.text(1.0, y, ("+ " + ", ".join(s["new_rails"])) if s["new_rails"] else "nothing connected", fontsize=9, va="center", color=SLATE)
        for x, ph in ((4.4, "enter"), (5.6, "sit"), (6.8, "leave")):
            v = s["seq_phases"][ph]
            col = {"safe": GREEN, "unsafe": RED, "not screened": AMBER, "n/a": "#9ca3af"}.get(v, AMBER)
            ax.add_patch(Rectangle((x - 0.05, y - 0.19), 1.15, 0.38, fc=col, alpha=0.85, ec="none"))
            ax.text(x + 0.52, y, v, fontsize=8, va="center", ha="center", color="white", fontweight="bold")
        col = VERDICT_COLOUR.get(s["seq_verdict"], SLATE)
        ax.text(8.5, y, s["seq_verdict"], fontsize=9, va="center", color=col, fontweight="bold")
    fig.text(0.008, 0.005, "Verdicts are sequencing's `judged_from` phases of the stage's state; a stage is safe only if all three are safe (n/a: no such phase).", fontsize=7.5, color=SLATE)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    out = FIG_DIR / "bru03_ladder.png"
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


def bru03_current(doc: dict, card: dict, b: Board) -> pathlib.Path:
    """Current limit of each stage (bars) and the board with each regulator named by the first stage that brings its rail up."""
    stages = doc["stages"]["stages"]
    rails = {k: v["source"] for k, v in IN.rail_setpoints().items()}
    fig = plt.figure(figsize=(9.0, 6.4), dpi=DPI)
    fig.text(0.008, 0.985, card["title"], fontsize=10.5, color=NAVY, va="top", fontweight="bold")
    axl = fig.add_axes([0.1, 0.57, 0.86, 0.34])
    n = len(stages)
    for i, s in enumerate(stages):
        axl.bar(i, s["current"]["limit_a"], color=BLUE, alpha=0.75, width=0.6)
        axl.bar(i, s["current"]["typ_a"], color=NAVY, width=0.3)
        axl.text(i, s["current"]["limit_a"] + 0.03, f"{s['current']['limit_a']:.3f}", ha="center", fontsize=8.5, color=SLATE)
    axl.set_xticks(range(n))
    axl.set_xticklabels([f"{s['id']}\n{s['state']}" for s in stages], fontsize=8.5)
    axl.set_ylabel("12 V current (A)", fontsize=8.5)
    axl.tick_params(labelsize=8.5)
    axl.set_ylim(0, max(s["current"]["limit_a"] for s in stages) * 1.2)
    for sp in ("top", "right"):
        axl.spines[sp].set_visible(False)
    axl.set_title("limit (sum of the published maxima, light) and typical (dark)", fontsize=8.5, loc="left", color=SLATE)
    axb = fig.add_axes([0.01, 0.02, 0.98, 0.46])
    cv = Canvas(b, ax=axb, fig=fig)
    first: dict[str, str] = {}
    for s in stages:
        for r in s["new_rails"]:
            first.setdefault(r, s["id"])
    by_ref: dict[str, list[str]] = {}
    for rail, sid in first.items():
        if rail in rails:
            by_ref.setdefault(rails[rail], []).append(sid)
    for ref, sids in by_ref.items():
        cv.part(ref, BLUE, "/".join(sorted(set(sids))), fs=9.5)
    for s in stages:
        for t in s["test_points"]:
            if t.get("probe"):
                cv.mark((t["probe"]["x"], t["probe"]["y"]), ORANGE, r=0.5, z=7)
    fig.text(0.012, 0.50, "Board file: each regulator named by the stage that first brings its rail up; orange dots are the probe pads of the stage rails.", fontsize=8, color=SLATE)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    out = FIG_DIR / "bru03_current.png"
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


def bru03_clocks(doc: dict, card: dict, b: Board) -> pathlib.Path:
    cv = Canvas(b, title=card["title"], top=0.7, bottom=1.0)
    clock_rows = [r for r in doc["rows"].values() if r.get("cls") == "clock" and r.get("access")]
    items = []
    for ref, colour in (("Y2", ORANGE), ("U6", ORANGE), ("Y1", ORANGE), ("U30", SLATE), ("U8", SLATE)):
        cv.part(ref, colour, None, fill=ref in ("Y2", "U6", "Y1"), margin=0.6 if ref not in ("U30", "U8") else 1.0)
    for ref in ("Y2", "U6", "Y1"):
        pos = b.centre(ref)
        if pos:
            items.append({"xy": pos, "text": f"{ref} (clock source)", "colour": ORANGE})
    for r in clock_rows:
        a = r["access"]
        far = a["ground_mm"] is None or a["ground_mm"] > doc["counts"]["reach_mm"]
        col = RED if far else (AMBER if a["rank"] == 3 else GREEN)
        cv.mark((a["x"], a["y"]), col, r=0.9)
        items.append({"xy": (a["x"], a["y"]), "text": f"{r['net']}\n{a['ref']}.{a['pad']}", "colour": col})
    cv.callouts(items, rows=3)
    cv.legend([(ORANGE, "s", "clock source"), (GREEN, "o", "clock net probed at a passive pad"), (AMBER, "o", "at an IC pad only"), (RED, "o", "ground pad beyond reach")])
    return cv.save("bru03_clocks.png")


# ------------------------------------------------------------------------------------------------------------------ BRU-04
def _rf_strip(ax, points: list[dict], conn: dict, hot: set[str]) -> None:
    chains: dict[str, list[dict]] = {}
    for p in points:
        chains.setdefault(p["chain"], []).append(p)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, len(chains))
    ax.axis("off")
    for k, (ch, pts) in enumerate(sorted(chains.items())):
        y = len(chains) - 1 - k + 0.5
        pts = sorted(pts, key=lambda p: p["order"])
        ax.text(0.0, y, ch, fontsize=8.5, fontweight="bold", color=NAVY, va="center")
        xs = [0.07 + 0.92 * (i + 0.5) / len(pts) for i in range(len(pts))]
        ax.plot([0.07, 0.99], [y, y], color="#9ca3af", lw=1.0, zorder=1)
        for p, x in zip(pts, xs):
            ok = bool(p["access_today"])
            col = GREEN if ok else RED
            alpha = 1.0 if p["net"] in hot else 0.3
            ax.scatter([x], [y], s=150, marker="o" if ok else "X", color=col, alpha=alpha, zorder=3, edgecolors="white")
            lab = p["net"].replace("Net-(", "").replace(")", "")
            ax.text(x, y + 0.22, lab, fontsize=6.4, ha="center", va="bottom", color=SLATE, alpha=1.0 if p["net"] in hot else 0.45)
            ax.text(x, y - 0.2, ("connector " + "/".join(p["connectors"])) if ok else "no u.FL tap", fontsize=6.0, ha="center", va="top", color=col, alpha=alpha)


def bru04_rf(doc: dict, card: dict, b: Board, cid: str) -> pathlib.Path:
    bench = doc["bench"]
    points = bench["rf_points"]
    hot_nets = {doc["rows"][r]["net"] for r in card["rows"] if "net" in doc["rows"][r]}
    n_chain = len({p["chain"] for p in points})
    fig = plt.figure(figsize=(12.4, 2.0 + 0.55 * n_chain + 12.4 * (b.box[3] - b.box[1] + 4) / (b.box[2] - b.box[0] + 4) + 0.5 + 1.0), dpi=DPI)
    fh = fig.get_figheight()
    ax_s = fig.add_axes([0.01, 1 - (0.4 + 0.55 * n_chain) / fh - 0.03, 0.98, (0.55 * n_chain) / fh])
    _rf_strip(ax_s, points, bench["connectors"], hot_nets)
    fig.text(0.008, 1 - 0.1 / fh, card["title"], fontsize=9.5, color=NAVY, va="top", fontweight="bold")
    hb = 12.4 * (b.box[3] - b.box[1] + 4) / (b.box[2] - b.box[0] + 4)
    ax_b = fig.add_axes([0.005, 1.4 / fh, 0.99, hb / fh])
    cv = Canvas(b, ax=ax_b, fig=fig)
    items = []
    for p in points:
        pos = None
        for part in p["parts"]:
            ref, _, pin = part.partition(".")
            pd = b.pad(ref, pin)
            if pd and pd["net"] == p["net"]:
                pos = (pd["x"], pd["y"])
                break
        pos = pos or b.net_pos(p["net"])
        if not pos:
            continue
        ok = bool(p["access_today"])
        hot = p["net"] in hot_nets
        cv.mark(pos, GREEN if ok else RED, r=1.2 if hot else 0.6, marker="o" if ok else "X", z=8 if hot else 4)
        if hot:
            items.append({"xy": pos, "text": p["net"].replace("Net-(", "").replace(")", "") + ("\nconnector" if ok else "\nno u.FL tap"), "colour": GREEN if ok else RED})
    cv.callouts(items, rows=2)
    h = [Line2D([0], [0], marker="o", color="none", markerfacecolor=GREEN, markersize=7), Line2D([0], [0], marker="X", color="none", markerfacecolor=RED, markersize=7)]
    fig.legend(h, ["reading point with a connector on the board file today (SMA)", "reading point with no u.FL tap (small marks: other points of the chain)"],
               loc="lower left", bbox_to_anchor=(0.006, 0.0), fontsize=7.2, frameon=False, ncol=2)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    out = FIG_DIR / f"{cid}.png"
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


def bru04_meas(doc: dict, card: dict, b: Board, cid: str) -> pathlib.Path:
    ms = {m["id"].lower(): m for m in doc["bench"]["measurements"]}
    cv = Canvas(b, title=card["title"], top=1.1, bottom=1.9)
    probes = {r["net"]: r.get("access") for r in doc["rows"].values() if r.get("net") and r.get("access")}
    by_net: dict[str, dict[str, Any]] = {}
    nameless: list[str] = []
    seen: set[str] = set()
    for rid in card["rows"]:
        m = ms[rid.removeprefix("bru04_meas_").removesuffix("_screened")]
        if m["id"] in seen:
            continue
        seen.add(m["id"])
        if not m["targets"]:
            nameless.append(m["id"])
        for t in m["targets"]:
            e = by_net.setdefault(t["net"], {"fids": [], "access": bool(t["access"])})
            e["fids"].append(m["id"])
            e["access"] = e["access"] and bool(t["access"])
    items, unplaced = [], []
    for net, e in by_net.items():
        pos = b.net_pos(net, probes.get(net))
        if not pos:
            unplaced.append(f"{net} ({', '.join(e['fids'])})")
            continue
        col = GREEN if e["access"] else RED
        cv.mark(pos, col, r=0.9)
        items.append({"xy": pos, "text": f"{', '.join(e['fids'])}\n{net}", "colour": col})
    cv.callouts(items, rows=3)
    msg = []
    if nameless:
        msg.append("findings that name no net the survey can screen (nothing to draw): " + ", ".join(nameless))
    if unplaced:
        msg.append("no pad in the board file for: " + "; ".join(unplaced))
    if msg:
        cv.fig.text(0.008, 0.035, "\n".join(msg), fontsize=7, color=SLATE, va="bottom")
    cv.legend([(GREEN, "o", "bench access at a pad today"), (RED, "o", "no pad within reach, or the board file is behind the schematic")], y=0.002)
    return cv.save(f"{cid}.png")


# ------------------------------------------------------------------------------------------------------------------ driver
def draw_all() -> list[pathlib.Path]:
    doc, cards, b = _load()
    out = []
    for cid, card in cards.items():
        if cid.startswith("bru01_"):
            out.append(bru01(doc, card, b, cid))
        elif cid.startswith("bru02_option_"):
            out.append(bru02(doc, card, b, cid))
        elif cid == "bru03_ladder":
            out.append(bru03_ladder(doc, card, b))
        elif cid == "bru03_current":
            out.append(bru03_current(doc, card, b))
        elif cid == "bru03_clocks":
            out.append(bru03_clocks(doc, card, b))
        elif cid.startswith("bru04_rf_"):
            out.append(bru04_rf(doc, card, b, cid))
        elif cid.startswith("bru04_meas_"):
            out.append(bru04_meas(doc, card, b, cid))
    return out


def main() -> int:
    paths = draw_all()
    print(f"drew {len(paths)} pictures into {FIG_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
