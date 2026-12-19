#!/usr/bin/env python3
"""Pictures and result charts of `analysis/sequencing/` (SEQ-01 to SEQ-07) -> `build/fig/` (gitignored).

Two kinds of figure. Circuit pictures: crops of the KiCad schematic with the parts of the evaluation boxed in red (`tools/pictures.py`), and block
diagrams. Result charts: drawn from the stored runs (`sim/powerup/`, `sim/removal/`, `sim/dip/`) and `sim/survey.json`; nothing is typed here except
labels, row ids, run names and drawing positions.

    ./run uv run python analysis/sequencing/diagrams.py
"""
from __future__ import annotations

import json
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pictures as PIC  # noqa: E402

FIG_DIR = HERE / "build" / "fig"
CACHE_DIR = HERE / "build" / "sch_cache"
SURVEY_JSON = HERE / "sim" / "survey.json"
ROOT_SCH = ROOT / "kicad" / "fmcw3.kicad_sch"

BLUE, ORANGE, RED, GREEN, SLATE, GREY, PURPLE = "#1d4ed8", "#d97706", "#dc2626", "#15803d", "#334155", "#94a3b8", "#7c3aed"
FS = 9.0
VERDICT_COLOUR = {"safe": "#bbf7d0", "not screened": "#fde68a", "unsafe": "#fecaca"}

# schematic crops: file name -> (candidate ref lists, each on one sheet instance; the first that resolves is drawn, title)
CROPS = {
    "sch_sq_ldo.png": ([["U23", "U24", "U25", "R45", "R46", "C97", "U50", "U51"], ["U23", "R45", "R46", "C97", "U50", "U51"], ["U23", "R45", "R46", "C97"], ["U23", "U24", "U25"]],
                       "Adjustable LD39200 U23 (R45, R46, C97) and fixed U25 with the supervisors U50 and U51"),
    "sch_sq_ldos.png": ([["U20", "U22", "U39", "U21"], ["U22", "U24", "U23"], ["U22", "U23"]], "The LDOs U20, U22, U39 and U21 and their output capacitors"),
    "sch_sq_adj.png": ([["U22", "U23", "U24", "C96", "C97", "C99"], ["U22", "U23", "U24"], ["U22", "U24", "U23"], ["U22", "U23"]], "The adjustable LD39200s U22 (5V), U23 (1V8) and U24 (3V3A) with their ADJ bypass capacitors C96, C97 and C99"),
    "sch_sq_bucks.png": ([["U17", "U18", "U19"], ["U17", "U18"], ["U17"]], "The bucks U17, U18 and U19 behind the 12 V input"),
    "sch_sq_sup.png": ([["U50", "U51", "U23", "U25"], ["U50", "U51"], ["U50"], ["U51"]], "Supervisors U50 (senses 1V0, releases U23 EN) and U51 (senses 1V8, releases U25 EN)"),
    "sch_sq_pll.png": ([["U1", "FB2", "U6"], ["U1", "FB2"], ["U1"]], "PLL U1: AVDD from 3V3A, VP through FB2 from 5V, logic from the FPGA, reference from U6"),
    "sch_sq_adc.png": ([["U8", "R100", "U45"], ["U8", "R100"], ["U8"]], "Converter U8 (VDD ADC_3V0, OVDD 3V3D) and the amplifier U45 on 3V3A"),
    "sch_sq_pa.png": ([["U14", "U29", "FB13"], ["U14"], ["U29"]], "PA U14 (PA_EN from the FPGA, VCC1 from 5V) and mixer U29 (ENBL from the FPGA)"),
    "sch_sq_tune.png": ([["U7", "R6", "U10"], ["U7", "R6"], ["U7"]], "Tune amplifier U7 (10 V rail) driving the VCO U10 VTUNE through R6"),
    "sch_sq_usb.png": ([["J1", "R82", "R83", "U33"], ["R82", "R83", "U33"], ["J1", "U33"], ["U33"], ["J1"]], "USB connector J1, VBUS through R82 to U33 BCBUS7 with R83 to ground"),
    "sch_sq_12v.png": ([["FB11", "U17", "U18", "U19", "U21"], ["FB11", "U17"], ["U17"]], "12 V input and the first-stage regulators"),
}


def _save(fig, name: str) -> None:
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=170)
    plt.close(fig)


def _trim(path: pathlib.Path, pad: int = 24) -> None:
    from PIL import Image, ImageChops
    im = Image.open(path).convert("RGB")
    box = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    if box:
        im.crop((max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, im.width), min(box[3] + pad, im.height))).save(path)


def crops() -> list[str]:
    done = []
    for fn, (cands, title) in CROPS.items():
        last = None
        for refs in cands:
            try:
                PIC.sch_crop(ROOT_SCH, refs, FIG_DIR / fn, CACHE_DIR, margin=8.0, title=f"{title} (boxed: {', '.join(refs)})")
                _trim(FIG_DIR / fn)
                done.append(fn)
                break
            except (KeyError, SystemExit) as exc:
                last = exc
        else:
            print(f"[diagrams] schematic crop {fn} not made: {last}", file=sys.stderr)
    return done


# ----------------------------------------------------------------------------------------------------------------------- stored runs
def _run(kind: str, name: str) -> dict:
    for f in (HERE / "sim" / kind).glob("*.json"):
        d = json.loads(f.read_text())
        if d["name"] == name:
            return d
    raise KeyError(f"{kind} run {name} not stored")


RAIL_NODE = {"12 V": "n12", "1V0": "n1v0", "3V8": "n3v8", "5V6": "n5v6", "10V": "n10v", "5V": "n5v", "1V8": "n1v8", "3V3A": "n3v3a", "3V3D": "n3v3d", "3V0": "n3v0", "ADC_3V0": "nadc"}
RAIL_COLOUR = {"12 V": "#000000", "1V0": "#1d4ed8", "3V8": "#0ea5e9", "5V6": "#d97706", "10V": "#7c3aed", "5V": "#f59e0b", "1V8": "#dc2626", "3V3A": "#15803d", "3V3D": "#be185d", "3V0": "#0f766e", "ADC_3V0": "#64748b"}


def _plot_rails(ax, run: dict, rails, tmax: float | None = None, t0: float = 0.0, ls="-", lw=1.3, label=True, scale=1e3):
    t = np.array(run["t_s"])
    for r in rails:
        v = run["v"].get(RAIL_NODE[r])
        if v is None:
            continue
        m = (t >= t0) & ((t <= tmax) if tmax else True)
        ax.plot((t[m] - t0) * scale, np.array(v)[m], ls, color=RAIL_COLOUR[r], lw=lw, label=r if label else None)


def _style(ax, xlabel="time, ms", ylabel="rail voltage, V"):
    ax.grid(True, alpha=0.3)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_xlabel(xlabel, fontsize=FS)
    ax.set_ylabel(ylabel, fontsize=FS)
    ax.tick_params(labelsize=FS - 1)


def fig_powerup() -> None:
    typ, slow = _run("powerup", "typ"), _run("powerup", "slow")
    fig, axs = plt.subplots(1, 2, figsize=(11.5, 4.4))
    _plot_rails(axs[0], typ, ["12 V", "3V8", "5V6", "10V", "5V", "3V3A", "3V0", "ADC_3V0", "1V0", "1V8", "3V3D"], tmax=0.2)
    axs[0].set_title("SEQ-01: all rails from 0 V, typical corner (12 V, 1 ms plug-in)", fontsize=FS + 1, fontweight="bold", color=SLATE)
    axs[0].legend(fontsize=FS - 2, ncol=3, loc="upper right")
    _style(axs[0])
    _plot_rails(axs[1], typ, ["1V0", "1V8", "3V3D"], tmax=0.15, lw=1.6)
    _plot_rails(axs[1], slow, ["1V0", "1V8", "3V3D"], tmax=0.15, ls="--", lw=1.2, label=False)
    axs[1].set_title("FPGA rails: typical (solid) and the slow corner (dashed)", fontsize=FS + 1, fontweight="bold", color=SLATE)
    axs[1].legend(fontsize=FS - 1, loc="center right")
    _style(axs[1])
    _save(fig, "sq01_powerup.png")


def fig_removal() -> None:
    from analysis.sequencing.models import removal as RM
    t_rem = RM.T_REM
    un, wall = _run("removal", "un_typ_r"), _run("removal", "wall1000_ha")
    fig, axs = plt.subplots(1, 2, figsize=(11.5, 4.4))
    _plot_rails(axs[0], un, ["12 V", "1V0", "1V8", "3V3D", "3V3A", "5V", "3V0", "ADC_3V0", "10V", "5V6", "3V8"], tmax=t_rem + 0.008, t0=t_rem - 0.0005)
    axs[0].set_title("SEQ-03: 12 V removed, adapter unplugged, typical", fontsize=FS + 1, fontweight="bold", color=SLATE)
    axs[0].legend(fontsize=FS - 2, ncol=3, loc="upper right")
    _style(axs[0], xlabel="time from 0.5 ms before the removal, ms")
    _plot_rails(axs[1], wall, ["12 V", "10V", "1V0", "1V8", "3V3D", "3V3A", "3V0"], tmax=float(wall["t_s"][-1]), t0=t_rem - 0.02, scale=1.0)
    axs[1].set_title("Switched off at the wall (1000 uF behind): 12 V node and 10V stay near 3.7 V", fontsize=FS, fontweight="bold", color=SLATE)
    axs[1].legend(fontsize=FS - 2, ncol=2, loc="upper right")
    _style(axs[1], xlabel="time from 20 ms before the removal, s")
    _save(fig, "sq03_removal.png")


def fig_dip() -> None:
    from analysis.sequencing.models import dip as DP
    t_dip = DP.T_REM
    fig, axs = plt.subplots(1, 3, figsize=(12.5, 4.0))
    for ax, name, title, span in ((axs[0], "u_typ_300us", "dip of 300 us", 0.14), (axs[1], "u_typ_3ms", "dip of 3 ms", 0.16), (axs[2], "w_typ_100ms", "adapter dropout of 100 ms", 0.45)):
        run = _run("dip", name)
        t = np.array(run["t_s"])
        for r in ("12 V", "1V0", "1V8", "3V3D"):
            m = (t >= t_dip - 0.002) & (t <= t_dip + span)
            ax.plot((t[m] - t_dip) * 1e3, np.array(run["v"][RAIL_NODE[r]])[m], "-", color=RAIL_COLOUR[r], lw=1.4, label=r)
        ax.set_title(f"SEQ-06: {title}, typical", fontsize=FS, fontweight="bold", color=SLATE)
        ax.legend(fontsize=FS - 2, loc="center right")
        _style(ax, xlabel="time from the start of the dip, ms")
    _save(fig, "sq06_dip.png")


# ----------------------------------------------------------------------------------------------------------------------- charts from rows
def _row(sv, rid):
    return sv["rows"][rid]


def fig_supervisors(sv) -> None:
    ids = [("seq02_u50_release", "U50 (1V0), rated bound"), ("seq02_u50_release_ambient", "U50 (1V0), ambient"), ("seq02_u51_release", "U51 (1V8), rated bound"), ("seq02_u51_release_ambient", "U51 (1V8), ambient")]
    fig, ax = plt.subplots(figsize=(7.4, 3.2))
    y = np.arange(len(ids))[::-1]
    mg = [1e3 * _row(sv, i)["margin"] for i, _ in ids]
    ax.barh(y, mg, color=[GREEN if m >= 0 else RED for m in mg], height=0.55)
    ax.axvline(0, color=SLATE, lw=1.2)
    for yy, m in zip(y, mg):
        ax.annotate(f"{m:+.1f} mV", (m, yy), xytext=(4 if m >= 0 else -4, 0), textcoords="offset points", va="center", ha="left" if m >= 0 else "right", fontsize=FS - 1, color=SLATE)
    ax.set_yticks(y)
    ax.set_yticklabels([n for _, n in ids], fontsize=FS - 1)
    ax.set_xlabel("lowest final rail less ripple, minus the supervisor's highest release level, mV", fontsize=FS)
    ax.set_title("SEQ-02: release margin at the worst threshold", fontsize=FS + 1, fontweight="bold", color=SLATE)
    ax.margins(x=0.25)
    ax.grid(axis="x", alpha=0.3)
    _save(fig, "sq02_margin.png")


def _pairs(sv, ax, ids, labels, title, xlabel, limit_mark=True):
    y = np.arange(len(ids))[::-1]
    typ = [_row(sv, i)["typ"] or 0.0 for i in ids]
    wst = [_row(sv, i)["worst"] or 0.0 for i in ids]
    ax.barh(y + 0.18, typ, height=0.34, color=BLUE, label="typical")
    ax.barh(y - 0.18, wst, height=0.34, color=ORANGE, label="worst corner")
    if limit_mark:
        for yy, i in zip(y, ids):
            lim = _row(sv, i)["limit"]
            if lim is not None:
                ax.plot([lim, lim], [yy - 0.38, yy + 0.38], color=RED, lw=2.0)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=FS - 1)
    ax.set_xlabel(xlabel, fontsize=FS)
    ax.set_title(title, fontsize=FS + 1, fontweight="bold", color=SLATE)
    ax.grid(axis="x", alpha=0.3)


def fig_oi(sv) -> None:
    regs = ["u17", "u18", "u19", "u20", "u39", "u21", "u22", "u23", "u24", "u25"]
    ids = [f"seq03_oi_{r}" for r in regs]
    fig, ax = plt.subplots(figsize=(7.6, 4.8))
    _pairs(sv, ax, ids, [r.upper() for r in regs], "SEQ-03: OUT above IN at the 12 V removal (red tick: the sheet's limit where one is on file)", "OUT minus IN, V")
    ax.legend(fontsize=FS - 1, loc="lower right")
    _save(fig, "sq03_oi.png")


def fig_adj(sv) -> None:
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 3.0))
    ids = ["seq03_adj_u22", "seq03_adj_u23", "seq03_adj_u24"]
    _pairs(sv, axs[0], ids, ["U22 (5V)", "U23 (1V8)", "U24 (3V3A)"], "ADJ pin minimum (red: -0.3 V)", "ADJ voltage, V")
    axs[0].legend(fontsize=FS - 1, loc="lower right")
    _pairs(sv, axs[1], [i.replace("adj_", "adjclamp_") for i in ids], ["U22", "U23", "U24"], "Current into an assumed clamp", "mA", limit_mark=False)
    _save(fig, "sq03_adj.png")


def fig_cross(sv) -> None:
    groups = [("adf_in", "ADF4158 logic inputs"), ("adf_refin", "ADF4158 REFIN"), ("adf_muxout", "MUXOUT to FPGA K3"), ("adf_vp", "ADF4158 VP below AVDD"), ("adc_dig", "LTC2292 CLK, OE, SHDN"), ("adc_analog", "LTC2292 analog inputs"),
              ("pa_en", "PA_EN above VCC1"), ("cp_in", "CP into U7 input")]
    fig, axs = plt.subplots(1, 2, figsize=(11.5, 4.6), sharey=True)
    for ax, ph, title in ((axs[0], "up", "power-up"), (axs[1], "down", "12 V removal")):
        ids = [f"seq04_{g}_{ph}" for g, _ in groups]
        _pairs(sv, ax, ids, [n for _, n in groups], f"SEQ-04: level difference at {title} (red tick: limit)", "level difference over the receiving rail, V")
    axs[0].legend(fontsize=FS - 1, loc="lower right")
    _save(fig, "sq04_cross.png")


def fig_usb(sv) -> None:
    fig, ax = plt.subplots(figsize=(8.4, 3.3))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 3.6)
    ax.axis("off")

    def box(x, y, w, h, t, ec=BLUE, fc="#eff6ff"):
        ax.add_patch(mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", lw=1.5, ec=ec, fc=fc))
        ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=FS - 0.5, color=SLATE, linespacing=1.35)
    box(0.1, 1.2, 1.9, 1.2, "J1 VBUS\n4.75 to 5.25 V\n(USB 2.0 7.2.1)", ec=ORANGE, fc="#fffbeb")
    box(2.6, 1.2, 1.5, 1.2, "R82 4.7 k\nto BCBUS7\nR83 10 k to GND")
    box(4.7, 1.2, 2.2, 1.2, f"pin level {_row(sv, 'seq05_pin_voc')['typ']:.2f} V typ\n{_row(sv, 'seq05_pin_voc')['worst']:.2f} V worst\n(5.8 V sheet limit)")
    box(7.5, 1.2, 2.3, 1.2, f"assumed clamp to VCCIO\n{_row(sv, 'seq05_inject')['typ']:.2f} mA typ\n3V3D {_row(sv, 'seq05_3v3d_level')['typ']:.2f} V typ", ec=RED, fc="#fef2f2")
    for x0, x1 in ((2.0, 2.6), (4.1, 4.7), (6.9, 7.5)):
        ax.annotate("", xy=(x1, 1.8), xytext=(x0, 1.8), arrowprops=dict(arrowstyle="-|>", color=SLATE, lw=1.4))
    ax.text(5.0, 0.4, "U33 is powered from 3V3D only: with 12 V off its VCCIO and VPHY are at 0 V", ha="center", fontsize=FS - 0.5, color=SLATE)
    ax.set_title("SEQ-05: the one path VBUS has to the board with 12 V off", fontsize=FS + 1, fontweight="bold", color=SLATE)
    _save(fig, "sq05_usb.png")


def fig_states(sv) -> None:
    st = {s["id"]: s for s in sv["states"]}
    cols = ["", "R", "P", "RP", "A", "AR", "AP", "ARP"]
    fig, ax = plt.subplots(figsize=(10.2, 3.9))
    ax.set_xlim(-1.5, len(cols))
    ax.set_ylim(-2.2, 4.4)
    ax.axis("off")
    for j, c in enumerate(cols):
        ax.text(j + 0.5, 4.05, "none of A, R, P" if c == "" else " ".join(c) + " on", ha="center", va="center", fontsize=FS - 1, fontweight="bold", color=SLATE)
    for d in range(4):
        y = 3 - d
        ax.text(-0.1, y + 0.5, ["no digital", "1V0", "1V0, 1V8", "1V0, 1V8, 3V3D"][d], ha="right", va="center", fontsize=FS - 1, color=SLATE)
        for j, c in enumerate(cols):
            sid = f"D{d}{c}"
            s = st.get(sid)
            if s is None:
                continue
            ax.add_patch(mpatches.Rectangle((j + 0.04, y + 0.04), 0.92, 0.92, fc=VERDICT_COLOUR[s["verdict"]], ec="#475569" if s["built"] else "white", lw=2.2 if s["built"] else 0.5))
            ax.text(j + 0.5, y + 0.5, {"safe": "safe", "unsafe": "unsafe", "not screened": "not\nscreened"}[s["verdict"]], ha="center", va="center", fontsize=FS - 2.5, color=SLATE)
    for k, sid in enumerate(("off", "usb")):
        s = st[sid]
        ax.add_patch(mpatches.Rectangle((0.04 + k * 2, -1.0), 1.92, 0.92, fc=VERDICT_COLOUR[s["verdict"]], ec="white"))
        ax.text(1.0 + k * 2, -0.54, f"{s['name'].split(':')[0]}: {s['verdict']}", ha="center", va="center", fontsize=FS - 2, color=SLATE)
    ax.text(0.0, -1.7, "Rows: depth of the digital side; columns: which of A analogue, R RF and P PA and mixer supplies are on. Outlined: the three states 12 V alone reaches; the rest need a bench supply.", fontsize=FS - 2.5, color=SLATE)
    ax.set_title("SEQ-07: safe powered states (the verdict of the static state)", fontsize=FS + 1, fontweight="bold", color=SLATE)
    _save(fig, "sq07_states.png")


def fig_tree() -> None:
    """Block diagram of the sequencing chain: 12 V, the bucks, the LDOs, the two supervisors and the FPGA rails."""
    fig, ax = plt.subplots(figsize=(9.6, 5.2))
    ax.set_xlim(0, 12)
    ax.set_ylim(1.0, 6.4)
    ax.axis("off")

    def box(x, y, w, h, t, ec=BLUE, fc="#eff6ff"):
        ax.add_patch(mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", lw=1.5, ec=ec, fc=fc))
        ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=FS - 0.5, color=SLATE, linespacing=1.3)

    def arrow(p, q, c=SLATE):
        ax.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle="-|>", color=c, lw=1.3))
    box(0.1, 2.7, 1.5, 1.2, "12 V input\nadapter, cable", ec=ORANGE, fc="#fffbeb")
    box(2.5, 4.9, 1.9, 1.1, "U17 buck\n1V0 (VCCINT)", ec=ORANGE, fc="#fffbeb")
    box(2.5, 3.2, 1.9, 1.1, "U18 buck 3V8\nU19 buck 5V6", ec=ORANGE, fc="#fffbeb")
    box(2.5, 1.4, 1.9, 1.1, "U21 LDO 10V\nU7 tune amplifier")
    box(5.3, 5.2, 2.2, 0.9, "U50 supervisor\nsenses 1V0")
    box(5.3, 3.9, 2.2, 0.9, "U23 LDO 1V8\n(VCCAUX), EN by U50")
    box(5.3, 2.6, 2.2, 0.9, "U51 supervisor\nsenses 1V8")
    box(5.3, 1.3, 2.2, 0.9, "U25 LDO 3V3D\n(VCCO), EN by U51")
    box(8.4, 3.9, 3.4, 0.9, "U24 3V3A, U20 3V0,\nU39 ADC_3V0, U22 5V")
    box(8.4, 1.3, 3.4, 0.9, "FPGA, FT2232H, clock,\nflash on 3V3D")
    for q in ((2.5, 5.45), (2.5, 3.75), (2.5, 1.95)):
        arrow((1.6, 3.3), q)
    arrow((4.4, 5.45), (5.3, 5.65))
    arrow((6.4, 5.2), (6.4, 4.8), RED)
    arrow((6.4, 3.9), (6.4, 3.5))
    arrow((6.4, 2.6), (6.4, 2.2), RED)
    arrow((4.4, 3.75), (5.3, 4.35))
    arrow((7.5, 4.35), (8.4, 4.35))
    arrow((7.5, 1.75), (8.4, 1.75))
    ax.text(6.55, 5.0, "RESET", fontsize=FS - 2, color=RED)
    ax.text(6.55, 2.35, "RESET", fontsize=FS - 2, color=RED)
    ax.set_title("Sequencing chain of the 2-RX board: what enables what", fontsize=FS + 1, fontweight="bold", color=SLATE)
    _save(fig, "sq00_tree.png")


def main() -> int:
    if not SURVEY_JSON.is_file():
        print("missing sim/survey.json; run survey.py first", file=sys.stderr)
        return 1
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    sv = json.loads(SURVEY_JSON.read_text())
    crops()
    fig_tree()
    fig_powerup()
    fig_removal()
    fig_dip()
    fig_supervisors(sv)
    fig_oi(sv)
    fig_adj(sv)
    fig_cross(sv)
    fig_usb(sv)
    fig_states(sv)
    print(f"wrote {len(list(FIG_DIR.glob('*.png')))} figures to {FIG_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
