#!/usr/bin/env python3
"""Pictures and result charts of `analysis/supply_noise/` (SNS-01 to SNS-08) -> `build/fig/` (gitignored).

Two kinds of figure. Circuit pictures: crops of the KiCad schematic with the parts of the evaluation boxed in red (`tools/pictures.py`), and one block
diagram of the supply tree. Result charts: drawn from `sim/survey.json`; nothing is typed here except labels, row ids and drawing positions.

    ./run uv run python analysis/supply_noise/diagrams.py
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

BLUE, ORANGE, RED, GREEN, SLATE, GREY = "#1d4ed8", "#d97706", "#dc2626", "#15803d", "#334155", "#94a3b8"
FS = 9.0

# schematic crops: file name -> (candidate ref lists, each on one sheet instance; the first that resolves is drawn, title)
CROPS = {
    "sch_sn_vco_pll.png": ([["U10", "FB3", "C26", "C28", "U1", "FB2", "C6", "C7"], ["U10", "FB3", "C26", "C28"]], "VCO U10 and PLL U1 supply pins: beads FB2, FB3 and their capacitors"),
    "sch_sn_tune.png": ([["U7", "R5", "R6", "C21", "C98"], ["U7", "C21", "C98"], ["U7", "R5", "R6"], ["U7"]], "Tune-line amplifier U7 (supply C21, C98; gain R5, R6)"),
    "sch_sn_pa.png": ([["U14", "FB4", "R302"]], "Power amplifier U14: supply bead FB4 and R302"),
    "sch_sn_lna.png": ([["U11", "FB6", "L2", "C49"]], "LNA U11: supply bead FB6, choke L2, capacitor C49"),
    "sch_sn_gain.png": ([["U9", "FB5"], ["U13", "FB7"]], "Gain block supply: bead FB5 and U9 (U13 and FB7 are the same circuit)"),
    "sch_sn_conv.png": ([["U8", "R98", "R100"], ["U8"]], "Converter U8 (supply VDD and OVDD pins)"),
    "sch_sn_ldo.png": ([["U20", "U21", "C93", "C98"]], "Regulators U20 (3V0) and U21 (10 V) with their output capacitors"),
    "sch_sn_clk.png": ([["Y2", "U6", "FB1"]], "TCXO Y2 and clock buffer U6 behind the bead FB1 on 3V3D"),
    "sch_sn_regs.png": ([["U21", "U20", "U22", "C98", "C93", "C100"], ["U20", "U22", "C93", "C100"]], "Regulators U21 (10 V), U20 (3V0) and U22 (5V) and their output capacitors"),
    "sch_sn_mixer.png": ([["U29", "FB13"]], "Mixer U29 supply (5VF) through the bead FB13"),
    "sch_sn_floor.png": ([["U1"], ["U10"]], "PLL U1: the phase noise that rides on the TX leakage"),
}


def _save(fig, name: str) -> None:
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=170)
    plt.close(fig)


def _block(ax, x, y, w, h, title, body="", ec=BLUE, fc="#eff6ff", fs=FS):
    ax.add_patch(mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", lw=1.6, ec=ec, fc=fc, zorder=2))
    ax.text(x + w / 2, y + h - 0.1, title, ha="center", va="top", fontsize=fs, fontweight="bold", color=ec, zorder=4)
    if body:
        ax.text(x + w / 2, y + (h - 0.34) / 2, body, ha="center", va="center", fontsize=fs, color=SLATE, zorder=4, linespacing=1.3)


def _arrow(ax, p, q, color=SLATE, label="", dy=0.08, fs=FS - 1):
    ax.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle="-|>", color=color, lw=1.4), zorder=3)
    if label:
        ax.text((p[0] + q[0]) / 2, (p[1] + q[1]) / 2 + dy, label, ha="center", va="bottom", fontsize=fs, color=color)


def _trim(path: pathlib.Path, pad: int = 24) -> None:
    from PIL import Image, ImageChops
    im = Image.open(path).convert("RGB")
    box = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    if box:
        im.crop((max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, im.width), min(box[3] + pad, im.height))).save(path)


def crops() -> list[str]:
    done = []
    for fn, (cands, title) in CROPS.items():
        for refs in cands:
            try:
                PIC.sch_crop(ROOT_SCH, refs, FIG_DIR / fn, CACHE_DIR, margin=8.0, title=title)
                _trim(FIG_DIR / fn)
                done.append(fn)
                break
            except (KeyError, SystemExit) as exc:
                last = exc
        else:
            print(f"[diagrams] schematic crop {fn} not made: {last}", file=sys.stderr)
    return done


def _row(sv, rid):
    return sv["rows"][rid]


def fig_tree(sv) -> None:
    """The supply tree: 12 V input, the three bucks, the regulators and the sensitive pins, with the largest typical tone (and the worst corner) at each pin group."""
    fig, ax = plt.subplots(figsize=(8.6, 6.4))
    ax.set_xlim(0, 10.0)
    ax.set_ylim(-0.3, 8.0)
    ax.axis("off")

    def tone(rid):
        r = _row(sv, rid)
        return f"{r['typ']:.3g} ({r['worst']:.3g}) uV"
    F = 10.5
    _block(ax, 0.0, 6.2, 3.0, 1.5, "12 V input", "FB11, C64, C70, C71", ec=ORANGE, fc="#fffbeb", fs=F)
    _block(ax, 0.0, 4.0, 3.0, 1.5, "Bucks U17, U18, U19", "1.0 V, 3.8 V, 5.6 V", ec=ORANGE, fc="#fffbeb", fs=F)
    _block(ax, 0.0, 1.9, 3.0, 1.5, "LDOs from 3V8", "U20, U22 to U25, U39", ec=BLUE, fs=F)
    _block(ax, 0.0, 0.0, 3.0, 1.2, "U21 and U7", "from 12 V: 10 V rail, tune line", ec=BLUE, fs=F)
    _arrow(ax, (1.5, 6.2), (1.5, 5.5), fs=F)
    _arrow(ax, (1.5, 4.0), (1.5, 3.4), fs=F)
    pins = [("VCO U10 (3V0)", "sns01_v_u10"), ("PLL U1 AVDD (3V3A)", "sns01_v_u1_avdd"), ("PA U14 VCC2 (5V)", "sns01_v_u14_vcc2"), ("LNA U11 (3V0)", "sns01_v_u11"),
            ("Gain U9 (3V0)", "sns01_v_u9"), ("Mixer U29 (5VF)", "sns01_v_u29"), ("U45 (3V3A)", "sns01_v_u45"), ("Converter VDD", "sns01_v_u8_vdd"), ("Y2, U6 (3V3D)", "sns01_v_y2")]
    for i, (lab, rid) in enumerate(pins):
        y = 7.3 - i * 0.78
        ax.add_patch(mpatches.FancyBboxPatch((4.4, y - 0.3), 5.5, 0.6, boxstyle="round,pad=0.02,rounding_size=0.08", lw=1.2, ec=SLATE, fc="#f8fafc"))
        ax.text(4.55, y, lab, fontsize=F - 1, va="center", color=SLATE, fontweight="bold")
        ax.text(9.8, y, tone(rid), fontsize=F - 1, va="center", ha="right", color=SLATE)
        _arrow(ax, (3.0, 2.65), (4.4, y), color=GREY)
    ax.add_patch(mpatches.FancyBboxPatch((4.4, 0.0), 5.5, 0.9, boxstyle="round,pad=0.02,rounding_size=0.08", lw=1.2, ec=BLUE, fc="#eff6ff"))
    ax.text(4.55, 0.45, "U7 10 V pin: " + tone("sns01_v_u7"), fontsize=F - 1, va="center", color=BLUE, fontweight="bold")
    ax.text(9.8, 0.45, "tune line " + tone("sns02_v_tune"), fontsize=F - 1, va="center", ha="right", color=BLUE)
    _arrow(ax, (3.0, 0.6), (4.4, 0.45), color=BLUE)
    _save(fig, "sn00_tree.png")


def _bars(sv, ids, labels, title, xlabel, name, kind="margin", size=(7.2, 4.6)):
    """Horizontal bars: the margin of each row to its reference (dB, worst corner; negative is over the reference), or the typical and worst values on a log axis."""
    fig, ax = plt.subplots(figsize=size)
    y = np.arange(len(ids))[::-1]
    if kind == "margin":
        vals = [(_row(sv, i)["margin"] if _row(sv, i)["margin"] is not None else 0.0) for i in ids]
        ax.barh(y, vals, color=[GREEN if v >= 0 else RED for v in vals], height=0.55)
        ax.axvline(0, color=SLATE, lw=1.2)
        for yy, v in zip(y, vals):
            ax.annotate(f"{v:.1f}", (v, yy), xytext=(4 if v >= 0 else -4, 0), textcoords="offset points", va="center", ha="left" if v >= 0 else "right", fontsize=FS - 1, color=SLATE)
        ax.margins(x=0.18)
    else:
        typ = [max(_row(sv, i)["typ"], 1e-6) for i in ids]
        wst = [max(_row(sv, i)["worst"], 1e-6) for i in ids]
        ax.barh(y + 0.18, typ, height=0.34, color=BLUE, label="typical")
        ax.barh(y - 0.18, wst, height=0.34, color=ORANGE, label="worst corner")
        ax.set_xscale("log")
        ax.legend(fontsize=FS - 1, loc="lower right")
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=FS - 1)
    ax.set_xlabel(xlabel, fontsize=FS)
    ax.set_title(title, fontsize=FS + 1, fontweight="bold", color=SLATE)
    ax.grid(axis="x", alpha=0.3)
    _save(fig, name)


def charts(sv) -> None:
    pins = ["sns01_v_u10", "sns01_v_u1_avdd", "sns01_v_u1_vp", "sns01_v_u14_vcc2", "sns01_v_u9", "sns01_v_u11", "sns01_v_u29", "sns01_v_u45", "sns01_v_u8_vdd", "sns01_v_u8_ovdd", "sns01_v_y2"]
    _bars(sv, pins, ["VCO U10", "PLL U1 AVDD", "PLL U1 VP", "PA U14 VCC2", "Gain U9", "LNA U11", "Mixer U29", "U45", "Converter VDD", "Converter OVDD", "Y2, U6"],
          "Largest buck tone at each sensitive pin group", "tone peak at the pin, uV (log scale)", "sn01_tones.png", kind="values", size=(7.2, 5.0))
    _bars(sv, ["sns02_leak_spur", "sns02_leak_spur_20mhz", "sns08_tune"], ["Leakage spur, 40 MHz PFD", "Leakage spur, 20 MHz PFD", "Tune-line regulator noise"],
          "SNS-02 and the tune line: margin to the reference floor (worst corner)", "margin, dB (negative: over the floor)", "sn02_margin.png", size=(7.2, 3.2))
    _bars(sv, ["sns03_vco_fm", "sns03_pa_am", "sns03_mixer_am", "sns03_mixer_vset_am", "sns03_gain_am", "sns03_lna_am"], ["VCO FM", "PA AM", "Mixer AM (VPOS)", "Mixer AM (VSET)", "Gain blocks AM", "LNAs AM"],
          "SNS-03: margin of each spur to the reference floor (worst corner)", "margin, dB (negative: over the floor)", "sn03_margin.png", size=(7.2, 3.6))
    _bars(sv, ["sns04_if", "sns04_v5", "sns04_v5f"], ["IF-band line (dB)", "5V over PA min (V)", "5VF over mixer min (V)"], "SNS-04: margin at the PA enable step (worst corner)", "margin, dB or V (negative: over the reference)", "sn04_margin.png", size=(7.2, 2.8))
    _bars(sv, ["sns05_u45", "sns05_u8_vdd", "sns05_u8_ovdd"], ["U45 supply", "Converter VDD", "Converter OVDD"], "SNS-05: margin of the tone at the converter to the floor (worst corner)", "margin, dB", "sn05_margin.png", size=(7.2, 3.0))
    _bars(sv, ["sns06_y2_ref", "sns06_u6_ref", "sns06_u6_adc", "sns06_load_y2", "sns06_load_u6"], ["Y2 reference spur", "U6 reference spur", "U6 converter clock", "3V3D load at Y2", "3V3D load at U6"],
          "SNS-06: margin to the reference floor (worst corner)", "margin, dB (negative: over the floor)", "sn06_margin.png", size=(7.2, 3.6))
    _bars(sv, ["sns07_leak_noise", "sns07_leak_noise_20mhz"], ["40 MHz PFD (as built)", "20 MHz PFD (special case)"], "SNS-07: phase noise on the leakage, margin to the floor", "margin, dB (negative: over the floor)", "sn07_margin.png", size=(7.2, 2.6))
    _bars(sv, ["sns08_vco", "sns08_tune", "sns08_gain_blocks", "sns08_lnas"], ["VCO", "Tune line", "Gain blocks", "LNAs"], "SNS-08: regulator noise margin to the thermal floor (worst corner)", "margin, dB (negative: over the floor)", "sn08_margin.png", size=(7.2, 3.0))


def main() -> int:
    if not SURVEY_JSON.is_file():
        print("missing sim/survey.json; run survey.py first", file=sys.stderr)
        return 1
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    sv = json.loads(SURVEY_JSON.read_text())
    crops()
    fig_tree(sv)
    charts(sv)
    print(f"wrote {len(list(FIG_DIR.glob('*.png')))} figures to {FIG_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
