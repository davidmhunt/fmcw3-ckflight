#!/usr/bin/env python3
"""Circuit pictures and result charts of `analysis/clocks/` (CLK-01 to CLK-09) -> `build/fig/` (gitignored).

The two circuit pictures (the PLL loop, the clock tree) take their component values from the netlist through the models; the charts
take their curves from the models and their numbers from `sim/survey.json`. Nothing is typed here except labels and the drawing
positions. Every figure is drawn near 4:3 so it sits beside the equation panel of the PPTX.

    ./run uv run python analysis/clocks/diagrams.py
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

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

from analysis.clocks.models import chirp, loop, phase_noise, pll_spurs, reference, tree  # noqa: E402

FIG_DIR = HERE / "build" / "fig"
SURVEY_JSON = HERE / "sim" / "survey.json"

BLUE = "#1d4ed8"      # a board part (rubric: refdes in blue)
ORANGE = "#d97706"    # an assumption or a special case
RED = "#dc2626"       # a gap or a limit
GREEN = "#15803d"     # meets
SLATE = "#334155"
GREY = "#94a3b8"
PURPLE = "#7c3aed"
FS = 9.0              # smallest font in any figure
SIZE = (7.2, 5.6)


def _save(fig, name: str) -> None:
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=170)
    plt.close(fig)


def _eng(x: float, unit: str) -> str:
    if x == 0:
        return f"0 {unit}"
    for scale, pre in ((1e-12, "p"), (1e-9, "n"), (1e-6, "u"), (1e-3, "m"), (1.0, ""), (1e3, "k"), (1e6, "M")):
        if abs(x) < scale * 1000 or pre == "M":
            return f"{x / scale:g} {pre}{unit}"
    return f"{x:g} {unit}"


# ------------------------------------------------------------------------------------------------ drawing helpers
def _wire(ax, *pts, color=SLATE, lw=1.4, ls="-"):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=color, lw=lw, ls=ls, solid_capstyle="round", zorder=1)


def _dot(ax, x, y):
    ax.plot([x], [y], "o", color=SLATE, ms=4, zorder=3)


def _res(ax, x, y, label, vertical=True, length=0.9, w=0.28, left=False):
    """A resistor centred at (x, y), a box with its refdes and value beside it."""
    if vertical:
        ax.add_patch(mpatches.Rectangle((x - w / 2, y - length / 2), w, length, fc="white", ec=BLUE, lw=1.5, zorder=2))
        ax.text(x + (-1 if left else 1) * (w / 2 + 0.12), y, label, ha="right" if left else "left", va="center", fontsize=FS, color=BLUE, zorder=4)
    else:
        ax.add_patch(mpatches.Rectangle((x - length / 2, y - w / 2), length, w, fc="white", ec=BLUE, lw=1.5, zorder=2))
        ax.text(x, y + w / 2 + 0.1, label, ha="center", va="bottom", fontsize=FS, color=BLUE, zorder=4)


def _cap(ax, x, y, label, gap=0.14, half=0.32):
    """A capacitor with the plates horizontal (a part of a vertical branch), centred at (x, y)."""
    for dy in (gap / 2, -gap / 2):
        ax.plot([x - half, x + half], [y + dy, y + dy], color=BLUE, lw=2.2, zorder=2)
    ax.text(x + half + 0.12, y, label, ha="left", va="center", fontsize=FS, color=BLUE, zorder=4)


def _gnd(ax, x, y):
    for i, hw in enumerate((0.3, 0.19, 0.08)):
        ax.plot([x - hw, x + hw], [y - 0.11 * i, y - 0.11 * i], color=SLATE, lw=1.4)


def _block(ax, x, y, w, h, title, body="", ec=BLUE, fc="#eff6ff", tc=None, fs=FS):
    ax.add_patch(mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", lw=1.6, ec=ec, fc=fc, zorder=2))
    ax.text(x + w / 2, y + h - 0.12, title, ha="center", va="top", fontsize=fs + 0.5, fontweight="bold", color=tc or ec, zorder=4)
    if body:
        ax.text(x + w / 2, y + (h - 0.5) / 2, body, ha="center", va="center", fontsize=fs, color=SLATE, zorder=4, linespacing=1.4)


def _arrow(ax, p, q, color=SLATE, label="", lpos=0.5, dy=0.12, fs=FS, ha="center"):
    ax.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle="-|>", color=color, lw=1.5), zorder=3)
    if label:
        ax.text(p[0] + (q[0] - p[0]) * lpos, p[1] + (q[1] - p[1]) * lpos + dy, label, ha=ha, va="bottom", fontsize=fs, color=color)


# ------------------------------------------------------------------------------------------------ circuit pictures
def fig_pll_circuit(sv: dict[str, Any]) -> None:
    """CLK-01: the PLL loop as fitted: U1 charge pump, C14, C10 + R4, R2 (fast lock), U7 with R5 and R6, R7 into VTUNE, U10 VCO."""
    p = loop.loop_parts()
    pf = loop.pfd_cases()
    fig, ax = plt.subplots(figsize=SIZE)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7.6)
    ax.axis("off")
    ax.set_title("PLL loop of the 2-RX board as fitted (U1, U7, U10)", fontsize=FS + 2, fontweight="bold", color=SLATE)
    _block(ax, 0.2, 3.1, 2.1, 2.9, "U1 ADF4158", f"charge pump\ncode {pf['main']['cp_code']}, RSET R1\n{_eng(p['rset'], 'ohm')}\nPFD 40 MHz\n(20 MHz special)\n\nREFIN (pin 9)\nRFIN (feedback)")
    cp_y = 5.15
    _wire(ax, (2.3, cp_y), (3.2, cp_y))
    ax.text(2.35, cp_y + 0.12, "CP", fontsize=FS, color=SLATE)
    _dot(ax, 3.2, cp_y)
    # C14 to GND
    _wire(ax, (3.2, cp_y), (3.2, 4.75))
    _cap(ax, 3.2, 4.6, f"C14\n{_eng(p['c14'], 'F')}", half=0.25)
    _wire(ax, (3.2, 4.46), (3.2, 4.1))
    _gnd(ax, 3.2, 4.1)
    # C10 + R4 branch
    bx = 4.8
    _wire(ax, (3.2, cp_y), (bx, cp_y))
    _dot(ax, bx, cp_y)
    _wire(ax, (bx, cp_y), (bx, 4.85))
    _cap(ax, bx, 4.7, f"C10\n{_eng(p['c10'], 'F')}", half=0.25)
    _wire(ax, (bx, 4.56), (bx, 3.95))
    _dot(ax, bx, 4.2)
    _res(ax, bx, 3.5, f"R4\n{_eng(p['r4'], 'ohm')}", length=0.8, left=True)
    _wire(ax, (bx, 3.1), (bx, 2.8))
    _gnd(ax, bx, 2.8)
    # R2 fast lock back to U1 SW1 pin
    _wire(ax, (bx, 4.2), (5.45, 4.2), (5.45, 2.3), (1.25, 2.3), (1.25, 3.1), color=ORANGE, ls="--")
    _res(ax, 3.4, 2.3, f"R2 {_eng(p['r2'], 'ohm')}", vertical=False, length=0.9)
    ax.text(3.4, 1.72, "fast-lock path to U1 SW1 (pin 20)", ha="center", fontsize=FS, color=ORANGE)
    # U7 amplifier
    _wire(ax, (bx, cp_y), (bx, 5.9), (6.0, 5.9), (6.0, 5.55))
    ax.add_patch(mpatches.Polygon([(6.0, 6.0), (6.0, 4.6), (7.35, 5.3)], closed=True, fc="#eff6ff", ec=BLUE, lw=1.6, zorder=2))
    ax.text(6.3, 5.3, "U7", fontsize=FS + 1, fontweight="bold", color=BLUE, va="center")
    ax.text(6.05, 5.73, "+", fontsize=FS + 1, color=SLATE, ha="left", va="center")
    ax.text(6.05, 4.9, "-", fontsize=FS + 2, color=SLATE, ha="left", va="center")
    ax.text(6.5, 6.25, "10 V rail", fontsize=FS, color=SLATE, ha="center")
    # gain network R5, R6
    _wire(ax, (6.0, 4.9), (5.8, 4.9), (5.8, 3.95))
    _dot(ax, 5.8, 4.25)
    _res(ax, 5.8, 3.5, f"R5\n{_eng(p['r5'], 'ohm')}", length=0.7)
    _wire(ax, (5.8, 3.15), (5.8, 2.9))
    _gnd(ax, 5.8, 2.9)
    _wire(ax, (5.8, 4.25), (6.15, 4.25))
    ax.add_patch(mpatches.Rectangle((6.15, 4.11), 0.8, 0.28, fc="white", ec=BLUE, lw=1.5, zorder=2))
    ax.text(6.55, 4.03, f"R6 {_eng(p['r6'], 'ohm')}", ha="center", va="top", fontsize=FS, color=BLUE)
    _wire(ax, (6.95, 4.25), (7.7, 4.25), (7.7, 5.3))
    _wire(ax, (7.35, 5.3), (8.0, 5.3))
    _dot(ax, 7.7, 5.3)
    ax.text(6.55, 6.9, f"gain {1 + p['r6'] / p['r5']:.1f}  (1 + R6 / R5)", ha="center", fontsize=FS, color=SLATE)
    # R7 to VTUNE
    ax.add_patch(mpatches.Rectangle((8.0, 5.16), 0.7, 0.28, fc="white", ec=BLUE, lw=1.5, zorder=2))
    ax.text(8.35, 5.55, f"R7 {_eng(p['r7'], 'ohm')}", ha="center", fontsize=FS, color=BLUE)
    _wire(ax, (8.7, 5.3), (9.0, 5.3))
    _block(ax, 8.55, 2.3, 1.4, 1.9, "U10", "HMC431\nVCO\nC29 DNP", fs=FS)
    _wire(ax, (9.0, 5.3), (9.0, 4.2))
    ax.text(9.12, 4.75, "VTUNE", fontsize=FS, color=SLATE, rotation=90, va="center")
    # RF feedback to U1
    _wire(ax, (9.25, 2.3), (9.25, 0.8), (1.0, 0.8), (1.0, 3.1), color=PURPLE)
    ax.text(5.1, 0.95, "RF output 5.2 to 6.0 GHz as built (5.60 to 5.90 GHz required), divided by N inside U1", ha="center", fontsize=FS, color=PURPLE)
    ax.text(0.25, 6.6, "REFIN 40 MHz from U6 CLK1", fontsize=FS, color=SLATE)
    _wire(ax, (0.9, 6.55), (0.9, 6.0))
    _arrow(ax, (0.9, 6.5), (0.9, 6.0))
    _save(fig, "clk01_pll_circuit.png")


def fig_clock_tree(sv: dict[str, Any]) -> None:
    """The clock tree: Y2 -> C308 -> U6, then CLK0, CLK1, CLK2 to the FPGA, U1 REFIN and the ADC, with each load's rail."""
    nf = tree.analyse()["netlist"]
    rails = tree.analyse()["rails"]
    fig, ax = plt.subplots(figsize=SIZE)
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7.6)
    ax.axis("off")
    ax.set_title("Clock tree of the 2-RX board as fitted", fontsize=FS + 2, fontweight="bold", color=SLATE)
    _block(ax, 0.1, 3.0, 1.9, 1.7, "Y2 TG2520SMN", "40 MHz TCXO\nclipped sine\n0.8 Vpp min\n3V3D via FB1")
    _wire(ax, (2.0, 3.85), (2.6, 3.85))
    for dx in (2.68, 2.82):
        ax.plot([dx, dx], [3.6, 4.1], color=BLUE, lw=2.2, zorder=2)
    ax.text(2.6, 4.2, f"C308 {_eng(nf['c308'], 'F')}", ha="center", fontsize=FS, color=BLUE)
    _wire(ax, (2.9, 3.85), (3.3, 3.85))
    _block(ax, 3.3, 2.8, 2.1, 2.1, "U6 PL133-37", "clock buffer\nFIN in, three outputs\n3V3D via FB1")
    rows = [(6.3, "CLK0", f"R13 {_eng(nf['r13'], 'ohm')}", "U30 N11 FPGA_CLK", f"3V3D, bank 14 (MRCC)\nVCCO {rails['fpga']['typ']:.2f} V\nabs max VCCO + 0.55 V", "#f0fdf4", GREEN),
            (3.85, "CLK1", f"R16 {_eng(nf['r16'], 'ohm')}", "U1 REFIN (pin 9)", f"3V3A, ADF4158 REFIN\nAVDD {rails['adf']['typ']:.2f} V\nabs max AVDD + 0.3 V", "#fffbeb", ORANGE),
            (1.35, "CLK2", f"R15 {_eng(nf['r15'], 'ohm')}", "U8 CLKA, CLKB, MUX", f"ADC 3V0, LTC2292\nVDD {rails['adc']['typ']:.2f} V\nabs max VDD + 0.3 V\nMUX via R21 {_eng(nf['r21'], 'ohm')}", "#fef2f2", RED)]
    for y, out, rs, load, body, fc, ec in rows:
        _wire(ax, (5.4, 3.85), (5.75, 3.85), (5.75, y), (6.2, y))
        ax.text(5.85, y - 0.1, out, ha="left", va="top", fontsize=FS, color=SLATE)
        ax.add_patch(mpatches.Rectangle((6.2, y - 0.14), 0.7, 0.28, fc="white", ec=BLUE, lw=1.5, zorder=2))
        ax.text(6.55, y + 0.2, rs, ha="center", fontsize=FS, color=BLUE)
        _wire(ax, (6.9, y), (7.2, y))
        _block(ax, 7.2, y - 0.85, 2.75, 1.7, load, body, ec=ec, fc=fc, fs=FS)
    _save(fig, "clk00_clock_tree.png")


# ------------------------------------------------------------------------------------------------ result charts
def fig_bode() -> None:
    """CLK-01: open-loop gain and phase at 5.20, 5.75 and 6.00 GHz, nominal parts at 25 C: 40 MHz PFD solid, 20 MHz dashed."""
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.2, 6.3), sharex=True)
    cols = {5.20: PURPLE, 5.75: BLUE, 6.00: ORANGE}
    for case, ls, lab in (("main", "-", "40 MHz (as built)"), ("special", "--", "20 MHz (special)")):
        for fg, col in cols.items():
            t = loop.transfers(case, fg)
            f, h = t["f"], t["open"]
            a1.semilogx(f, 20 * np.log10(np.abs(h)), color=col, ls=ls, lw=1.6, label=f"{lab}, {fg:.2f} GHz")
            a2.semilogx(f, np.degrees(np.unwrap(np.angle(h))), color=col, ls=ls, lw=1.6)
    a1.axhline(0, color=SLATE, lw=1.0)
    a2.axhline(-180, color=RED, lw=1.2)
    a2.text(1.3e3, -176, "-180 deg", color=RED, fontsize=FS, va="top")
    a1.set_ylabel("Open-loop gain (dB)", fontsize=FS + 0.5)
    a2.set_ylabel("Open-loop phase (deg)", fontsize=FS + 0.5)
    a2.set_xlabel("Frequency (Hz)", fontsize=FS + 0.5)
    a1.set_xlim(1e3, 3e7)
    a1.set_ylim(-60, 80)
    a2.set_ylim(-300, -60)
    a1.set_title("Open loop, nominal parts at 25 C (stable where the phase is above -180 deg at 0 dB)", fontsize=FS + 0.5, fontweight="bold")
    a1.legend(fontsize=FS - 0.5, ncol=2, loc="upper right")
    for a in (a1, a2):
        a.grid(alpha=0.3, which="both")
        a.tick_params(labelsize=FS)
    _save(fig, "clk01_bode.png")


def fig_registers(sv: dict[str, Any]) -> None:
    """CLK-02: the PFD of each case against the ADF4158's 32 MHz limit, and the charge-pump current against the cycle-slip-reduction minimum."""
    r = sv["rows"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 5.0))
    pf = [r["clk02_pfd_40"]["typ"], r["clk02_pfd_20"]["typ"]]
    lim = r["clk02_pfd_40"]["limit"]
    a1.bar(["40 MHz\n(as built)", "20 MHz\n(special)"], pf, color=[RED if pf[0] > lim else GREEN, GREEN], edgecolor=SLATE)
    a1.axhline(lim, color=RED, ls="--", lw=1.5)
    a1.text(0.5, lim + 0.8, f"limit {lim:g} MHz (ADF4158 p4)", ha="center", fontsize=FS, color=RED, bbox=dict(fc="white", ec="none", pad=1))
    for i, v in enumerate(pf):
        a1.text(i, v / 2, f"{v:g} MHz", ha="center", fontsize=FS + 0.5, color="white", fontweight="bold")
    a1.set_ylabel("Phase-detector frequency (MHz)", fontsize=FS + 0.5)
    a1.set_title("PFD against its limit", fontsize=FS + 1, fontweight="bold")
    ic = [r["clk02_icp_40"]["typ"], r["clk02_icp_20"]["typ"]]
    lim_i = r["clk02_icp_40"]["limit"]
    a2.bar(["40 MHz\n(as built)", "20 MHz\n(special)"], ic, color=[GREEN, GREEN], edgecolor=SLATE)
    a2.axhline(lim_i, color=RED, ls="--", lw=1.5)
    a2.text(0.5, lim_i - 0.35, f"ICP high value {lim_i:.2f} mA at RSET 5.1 k (p4)", ha="center", fontsize=FS, color=RED, bbox=dict(fc="white", ec="none", pad=1))
    a2.set_ylim(0, 5.6)
    for i, v in enumerate(ic):
        a2.text(i, v / 2, f"{v:.2f} mA", ha="center", fontsize=FS + 0.5, color="white", fontweight="bold")
    a2.set_ylabel("Charge-pump current (mA)", fontsize=FS + 0.5)
    a2.set_title("Charge pump, code 14, RSET R1", fontsize=FS + 1, fontweight="bold")
    for a in (a1, a2):
        a.tick_params(labelsize=FS)
        a.grid(axis="y", alpha=0.3)
    _save(fig, "clk02_registers.png")


def fig_tuning() -> None:
    """CLK-03: tuning voltage at the VCO and charge-pump voltage over the as-built sweep at -40, 25 and 85 C, against every range that bounds them."""
    rails = loop.rail_minima()
    tun = chirp.tuning(5.2, 6.0, rails)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.2, 6.0), sharex=True)
    cols = {-40.0: PURPLE, 25.0: BLUE, 85.0: ORANGE}
    for t_c, col in cols.items():
        pts = [q for q in tun["points"] if q["t_c"] == t_c]
        f = [q["f_ghz"] for q in pts]
        a1.plot(f, [q["vtune"] for q in pts], color=col, lw=1.8, label=f"{t_c:g} C")
        a2.plot(f, [q["vcp"] for q in pts], color=col, lw=1.8)
    for a, (lo, hi), lab in ((a1, tun["u7_out"], "U7 output range"), (a2, tun["cp_range"], "charge-pump range")):
        a.axhspan(lo, hi, color="#dcfce7", alpha=0.7, zorder=0)
        a.axhline(lo, color=GREEN, lw=1.0)
        a.axhline(hi, color=GREEN, lw=1.0)
        a.text(5.99, hi - 0.08, f"{lab}: {lo:.2f} to {hi:.2f} V", fontsize=FS, color=GREEN, va="top", ha="right")
    a1.axhline(tun["vco_tune"][0], color=RED, ls="--", lw=1.2)
    a1.text(5.99, tun["vco_tune"][0] + 0.2, f"VCO tune minimum {tun['vco_tune'][0]:g} V (dashed)", fontsize=FS, color=RED, ha="right", va="bottom")
    for a in (a1, a2):
        a.axvspan(5.6, 5.9, color=GREY, alpha=0.25, zorder=0)
        a.grid(alpha=0.3)
        a.tick_params(labelsize=FS)
    a1.text(5.75, 7.4, "required band 5.60 to 5.90 GHz", ha="center", fontsize=FS, color=SLATE)
    a1.set_ylabel("VTUNE at the VCO (V)", fontsize=FS + 0.5)
    a2.set_ylabel("VCP at the charge pump (V)", fontsize=FS + 0.5)
    a2.set_xlabel("VCO output frequency (GHz); the curve ends where the sheet's tuning curve starts", fontsize=FS + 0.5)
    a1.set_title("Tuning voltage over the as-built 5.20 to 6.00 GHz sweep (typical curves)", fontsize=FS + 0.5, fontweight="bold")
    a1.legend(fontsize=FS, loc="center left", title="VCO temperature", title_fontsize=FS)
    _save(fig, "clk03_tuning.png")


def fig_chirp(sv: dict[str, Any]) -> None:
    """CLK-03: the as-built chirp in time, and the flyback error at the end of the ramp delay (typical and worst corner) at both PFDs."""
    ch = chirp.chirp_inputs()["asbuilt@main"]
    ramp, dly = ch["ramp_s"] * 1e6, ch["delay_s"] * 1e6
    per = ramp + dly
    r = sv["rows"]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.2, 6.0), gridspec_kw={"height_ratios": [1.15, 1.0]})
    t = []
    f = []
    for k in range(2):
        t += [k * per, k * per + ramp, k * per + per]
        f += [ch["start_hz"] / 1e9, ch["stop_hz"] / 1e9, ch["start_hz"] / 1e9]
    a1.plot(t, f, color=BLUE, lw=2.0)
    a1.axhspan(5.6, 5.9, color=GREY, alpha=0.3)
    a1.text(per * 1.02, 5.75, "required band", fontsize=FS, color=SLATE, ha="left", va="center")
    a1.annotate("", xy=(ramp, 6.08), xytext=(0, 6.08), arrowprops=dict(arrowstyle="<->", color=SLATE))
    a1.text(ramp / 2, 6.1, f"ramp {ramp:g} us", ha="center", fontsize=FS, color=SLATE)
    a1.annotate("", xy=(per, 5.12), xytext=(ramp, 5.12), arrowprops=dict(arrowstyle="<->", color=RED))
    a1.text(ramp + dly / 2, 5.04, f"delay {dly:g} us", ha="center", fontsize=FS, color=RED, va="top")
    a1.set_ylim(4.95, 6.25)
    a1.set_xlabel("Time (us)", fontsize=FS + 0.5)
    a1.set_ylabel("Frequency (GHz)", fontsize=FS + 0.5)
    a1.set_title(f"As-built chirp, repetition {r['clk03_repetition_40']['typ'] / 1e3:.2f} kHz", fontsize=FS + 0.5, fontweight="bold")
    labels = ["40 MHz\n(as built)", "20 MHz\n(special)"]
    typ = [r["clk03_flyback_40"]["typ"] / 1e3, r["clk03_flyback_20"]["typ"] / 1e3]
    wst = [r["clk03_flyback_40"]["worst"] / 1e3, r["clk03_flyback_20"]["worst"] / 1e3]
    x = np.arange(2)
    a2.bar(x - 0.18, typ, 0.36, color=BLUE, label="typical corner", edgecolor=SLATE)
    a2.bar(x + 0.18, wst, 0.36, color=RED, label="worst of the 72 corners", edgecolor=SLATE)
    for i in range(2):
        a2.text(x[i] - 0.18, typ[i] + 1.5, f"{typ[i]:.1f}", ha="center", fontsize=FS)
        a2.text(x[i] + 0.18, wst[i] + 1.5, f"{wst[i]:.1f}", ha="center", fontsize=FS)
    a2.set_xticks(x, labels, fontsize=FS)
    a2.set_ylabel("Frequency error at the end\nof the delay (MHz)", fontsize=FS + 0.5)
    a2.set_ylim(0, max(wst) * 1.2)
    a2.legend(fontsize=FS, loc="upper right")
    for a in (a1, a2):
        a.grid(alpha=0.3)
        a.tick_params(labelsize=FS)
    _save(fig, "clk03_chirp.png")


def _pn_figure(case: str, name: str, title: str) -> None:
    sp = phase_noise.spectrum(case, 5.75)
    f = sp["f"]
    fig, ax = plt.subplots(figsize=SIZE)
    lab = {"y2": "Y2 reference (through the loop)", "u6": "U6 additive noise", "adf_floor": "ADF4158 floor", "adf_1f": "ADF4158 1/f", "r4": "R4 thermal",
           "u7": "U7 noise", "vco": "VCO (loop-suppressed)"}
    cols = dict(y2=BLUE, u6=PURPLE, adf_floor=GREEN, adf_1f="#0d9488", r4=ORANGE, u7="#ca8a04", vco=RED)
    for k in sp["meta"]["names"]:
        ax.semilogx(f, sp[k], color=cols[k], lw=1.3, label=lab[k])
    ax.semilogx(f, sp["vco_free"], color=RED, lw=1.0, ls=":", label="VCO free-running")
    ax.semilogx(f, sp["total"], color="black", lw=2.4, label="total")
    ax.set_ylim(-170, -40)
    ax.set_xlim(f[0], f[-1])
    ax.set_xlabel("Offset from the carrier (Hz)", fontsize=FS + 0.5)
    ax.set_ylabel("Phase noise at 5.75 GHz (dBc/Hz)", fontsize=FS + 0.5)
    ax.set_title(title, fontsize=FS + 0.5, fontweight="bold")
    ax.legend(fontsize=FS - 0.5, ncol=2, loc="upper right")
    ax.grid(alpha=0.3, which="both")
    ax.tick_params(labelsize=FS)
    _save(fig, name)


def fig_phase_noise() -> None:
    _pn_figure("main", "clk04_pn_40.png", "Phase noise by source, 40 MHz PFD as built (nominal parts)")
    _pn_figure("special", "clk04_pn_20.png", "Phase noise by source, 20 MHz PFD (special case)")


def fig_levels() -> None:
    """CLK-05: the clock waveform at each load (U6 into 33 ohm and the pin capacitance), and the high level against each pin's absolute maximum."""
    a = tree.analyse()
    fig, ax = plt.subplots(figsize=SIZE)
    cols = dict(fpga=GREEN, adc=RED, refin=ORANGE)
    names = dict(fpga="U30 FPGA_CLK", adc="U8 ADC_CLK", refin="U1 REFIN")
    for k, col in cols.items():
        tr = a["traces"][k]
        ax.plot(tr["typ"]["t_ns"], tr["typ"]["v"], color=col, lw=2.0, label=f"{names[k]}, typical driver")
        ax.plot(tr["max"]["t_ns"], tr["max"]["v"], color=col, lw=1.2, ls="--", label=f"{names[k]}, slowest driver")
    ax.axhline(a["levels"]["fpga"]["vih"], color=SLATE, ls=":", lw=1.2)
    ax.text(16.0, a["levels"]["fpga"]["vih"] + 0.06, "VIH 2.0 V", fontsize=FS, color=SLATE)
    ax.set_xlabel("Time within one 40 MHz period (ns)", fontsize=FS + 0.5)
    ax.set_ylabel("Voltage at the pin (V)", fontsize=FS + 0.5)
    ax.set_title("Clock at each load: the edge is fast, the level is the rail", fontsize=FS + 0.5, fontweight="bold")
    ax.set_ylim(-0.2, 4.3)
    ax.legend(fontsize=FS - 0.5, ncol=2, loc="upper center")
    ax.grid(alpha=0.3)
    ax.tick_params(labelsize=FS)
    _save(fig, "clk05_waveforms.png")


def fig_abs() -> None:
    a = tree.analyse()
    fig, ax = plt.subplots(figsize=SIZE)
    keys = ["fpga", "adc", "refin"]
    names = ["U30 N11\n(FPGA_CLK)", "U8 CLKA/B\n(ADC_CLK)", "U1 REFIN\n(ADF_CLK_REF)"]
    hi = [a["levels"][k]["high_max"] for k in keys]
    lim = [a["levels"][k]["limit_min"] for k in keys]
    x = np.arange(3)
    bars = ax.bar(x, hi, 0.7, color=[RED if h > lm else GREEN for h, lm in zip(hi, lim)], edgecolor=SLATE)
    for i in range(3):
        ax.plot([x[i] - 0.38, x[i] + 0.38], [lim[i], lim[i]], color="black", lw=3)
        ax.text(x[i], 3.95 if i != 1 else 3.6, f"abs max {lim[i]:.3f} V (black bar)", ha="center", fontsize=FS, va="bottom")
        ax.text(x[i], hi[i] / 2, f"{hi[i]:.3f} V\nmargin {a['levels'][keys[i]]['margin_worst'] * 1e3:+.0f} mV", ha="center", fontsize=FS, color="white", fontweight="bold")
    ax.set_xticks(x, names, fontsize=FS)
    ax.set_ylabel("Settled high level, worst corner (V)", fontsize=FS + 0.5)
    ax.set_ylim(0, 4.3)
    ax.set_title("U6 high level (3V3D at its maximum) against the pin's limit at its minimum rail", fontsize=FS, fontweight="bold")
    ax.grid(axis="y", alpha=0.3)
    ax.tick_params(labelsize=FS)
    _save(fig, "clk05_levels.png")


def fig_snr() -> None:
    a = tree.analyse()["jitter"]
    f = np.logspace(5.5, 7.4, 200)
    fig, ax = plt.subplots(figsize=SIZE)
    for tj, lab, col, ls in ((a["clock_s"], f"clock only (Y2 + U6) {a['clock_s'] * 1e15:.0f} fs", BLUE, "-"), (a["adc_s"], f"ADC aperture {a['adc_s'] * 1e15:.0f} fs", GREY, "--"),
                              (a["total_s"], f"clock + aperture {a['total_s'] * 1e15:.0f} fs", PURPLE, "-")):
        ax.semilogx(f / 1e6, [tree.snr_jitter_db(x, tj) for x in f], color=col, ls=ls, lw=2.0, label=lab)
    ax.axhline(tree.ADC_SNR_5MHZ_DB, color=RED, lw=1.8, label=f"ADC's own SNR {tree.ADC_SNR_5MHZ_DB} dB (sheet, 5 MHz)")
    for fi in (2e6, 3e6):
        s = a["snr"][fi]["clock_only"]
        ax.plot([fi / 1e6], [s], "o", color=BLUE, ms=7)
        ax.annotate(f"{fi / 1e6:g} MHz: {s:.1f} dB", (fi / 1e6, s), textcoords="offset points", xytext=(8, 8), fontsize=FS, color=BLUE)
    ax.set_ylim(55, 130)
    ax.set_xlabel("Signal frequency at the ADC (MHz)", fontsize=FS + 0.5)
    ax.set_ylabel("Jitter-limited SNR (dB)", fontsize=FS + 0.5)
    ax.set_title("Clock jitter against the ADC's SNR", fontsize=FS + 0.5, fontweight="bold")
    ax.legend(fontsize=FS - 0.5, loc="upper right")
    ax.grid(alpha=0.3, which="both")
    ax.tick_params(labelsize=FS)
    _save(fig, "clk06_snr.png")


def fig_spurs() -> None:
    """CLK-07: the sweep, its PFD sidebands and the integer multiples of the PFD it crosses, at both PFD rates."""
    res = pll_spurs.analyse()["cases"]
    fig, axes = plt.subplots(2, 1, figsize=(7.2, 6.0), sharex=True)
    for ax, key, lab in ((axes[0], "asbuilt@main", "40 MHz PFD (as built)"), (axes[1], "asbuilt@special", "20 MHz PFD (special)")):
        c = res[key]
        pos = c["positions"]
        lo, hi = pos["carrier_ghz"]
        ax.plot([lo, hi], [0, 0], color=BLUE, lw=6, solid_capstyle="butt")
        ax.text((lo + hi) / 2, 0.22, "carrier sweep", ha="center", fontsize=FS, color=BLUE)
        for i, (k, (slo, shi)) in enumerate(pos["sidebands_ghz"].items()):
            ax.plot([slo, slo + (hi - lo)], [-0.7 * (i + 1)] * 2, color=ORANGE, lw=4, solid_capstyle="butt", alpha=0.9 - 0.2 * i)
            ax.plot([lo + (lo - slo), hi + (lo - slo)], [0.7 * (i + 1)] * 2, color=ORANGE, lw=4, solid_capstyle="butt", alpha=0.9 - 0.2 * i)
            ax.text(5.02, 0.7 * (i + 1) + 0.1, f"+{i + 1} x PFD", fontsize=FS, color=ORANGE, ha="left")
            ax.text(5.02, -0.7 * (i + 1) - 0.1, f"-{i + 1} x PFD", fontsize=FS, color=ORANGE, ha="left", va="top")
        b = c["boundary"]
        step = pos["pfd_hz"] / 1e9
        m = np.arange(b["first_hz"] / 1e9, b["last_hz"] / 1e9 + step / 2, step)
        ax.vlines(m, -0.42, -0.18, color=PURPLE, lw=0.9)
        ax.text(0.02, 0.03, f"{b['n_cross']} integer multiples of the PFD crossed (purple ticks);\ninside the {c['fc_hz'] / 1e3:.0f} kHz loop bandwidth for {b['share_in_fc'] * 100:.2f} % of the ramp",
                fontsize=FS, color=PURPLE, ha="left", va="bottom", transform=ax.transAxes)
        ax.set_ylim(-3.9, 2.6)
        ax.set_yticks([])
        ax.set_title(lab, fontsize=FS + 0.5, fontweight="bold")
        ax.grid(axis="x", alpha=0.3)
        ax.tick_params(labelsize=FS)
    axes[1].set_xlabel("Frequency (GHz); positions only, the sheet gives no level", fontsize=FS + 0.5)
    axes[1].set_xlim(5.0, 6.45)
    _save(fig, "clk07_spurs.png")


def fig_y2() -> None:
    bud = reference.y2_budget()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 5.0), gridspec_kw={"width_ratios": [1.3, 1]})
    names = ["reflow", "temperature", "load", "supply", "ageing"]
    cols = [BLUE, ORANGE, GREEN, PURPLE, RED]
    for i, tag in enumerate(("start", "year1", "year10")):
        left = 0.0
        for j, v in enumerate(bud[tag]["terms"]):
            a1.barh(i, v, left=left, color=cols[j], edgecolor="white", label=names[j] if i == 2 else None)
            left += v
        a1.text(left + 0.1, i, f"{bud[tag]['linear_ppm']:.1f} ppm", va="center", fontsize=FS)
    a1.set_yticks(range(3), ["start of life", "after 1 year", "after 10 years"], fontsize=FS)
    a1.set_xlim(0, 8.2)
    a1.set_xlabel("Frequency error limit of Y2 (ppm)", fontsize=FS + 0.5)
    a1.set_title("Y2 TG2520SMN budget", fontsize=FS, fontweight="bold")
    a1.legend(fontsize=FS - 0.5, loc="upper right")
    a1.invert_yaxis()
    fs_max = tree.ADC_FS_MAX_HZ / 1e6
    ppm = [bud[t]["linear_ppm"] for t in ("start", "year1", "year10")]
    fs = [40.0 * (1 + p * 1e-6) for p in ppm]
    a2.bar(["start", "1 yr", "10 yr"], [(v - 40.0) * 1e6 for v in fs], color=[RED] * 3, edgecolor=SLATE)
    for i, v in enumerate(fs):
        a2.text(i, (v - 40.0) * 1e6 + 5, f"{v:.6f}", ha="center", fontsize=FS - 0.5, rotation=90, va="bottom")
    a2.set_ylabel("Frequency above 40 MHz (Hz)", fontsize=FS + 0.5)
    a2.set_ylim(0, 500)
    a2.set_title(f"Y2 against the ADC {fs_max:g} MHz limit", fontsize=FS, fontweight="bold")
    for a in (a1, a2):
        a.tick_params(labelsize=FS)
        a.grid(alpha=0.3)
    _save(fig, "clk08_y2.png")


def fig_y1() -> None:
    y1 = reference.analyse()["y1"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 5.0))
    s = np.array(sorted(y1["table"]))
    cl = np.array([y1["table"][k] for k in s]) * 1e12
    a1.plot(s, cl, "o-", color=BLUE, lw=2)
    a1.axhline(10.0, color=RED, ls="--", lw=1.5)
    a1.text(0.1, 10.2, "crystal's CL 10 pF (ABM10)", color=RED, fontsize=FS)
    a1.axvline(y1["stray_needed"] * 1e12, color=ORANGE, ls=":", lw=1.5)
    a1.text(y1["stray_needed"] * 1e12 + 0.08, 8.0, f"stray needed\n{y1['stray_needed'] * 1e12:.1f} pF", color=ORANGE, fontsize=FS)
    a1.set_xlabel("Stray capacitance across the crystal (pF)", fontsize=FS + 0.5)
    a1.set_ylabel("Load capacitance (pF)", fontsize=FS + 0.5)
    a1.set_title("Y1 load: C208 and C209 in series", fontsize=FS + 1, fontweight="bold")
    a2.bar(["sheet limits\nadded", "FT2232H\nFIn limit"], [y1["tol_linear_ppm"], 30.0], color=[RED, GREEN], edgecolor=SLATE)
    a2.text(0, y1["tol_linear_ppm"] + 1, f"{y1['tol_linear_ppm']:.0f} ppm", ha="center", fontsize=FS + 0.5)
    a2.text(1, 31, "30 ppm", ha="center", fontsize=FS + 0.5)
    a2.set_ylabel("Frequency tolerance (+- ppm)", fontsize=FS + 0.5)
    a2.set_title("Y1 tolerance", fontsize=FS + 1, fontweight="bold")
    for a in (a1, a2):
        a.tick_params(labelsize=FS)
        a.grid(alpha=0.3)
    _save(fig, "clk09_y1.png")


def fig_y1_circuit() -> None:
    """CLK-09: the USB crystal circuit: Y1 across U33 OSCI and OSCO with C208 and C209 to GND; values from the netlist through reference.py."""
    nf = reference.netlist_facts()
    y1 = reference.analyse()["y1"]
    fig, ax = plt.subplots(figsize=SIZE)
    ax.set_xlim(-1.5, 10)
    ax.set_ylim(0, 6.2)
    ax.axis("off")
    ax.set_title("USB crystal circuit (Y1, C208, C209, U33)", fontsize=FS + 2, fontweight="bold", color=SLATE)
    _block(ax, 1.5, 4.0, 7.0, 1.9, "U33 FT2232H", "", ec=BLUE)
    xi, xo = 3.0, 7.0            # OSCI and OSCO columns (pins on the bottom edge of the block)
    ny = 3.2                     # node row: Y1 horizontal between the two nodes
    ax.text(xi, 4.2, "OSCI (pin 2)", ha="center", va="bottom", fontsize=FS, color=SLATE, zorder=4)
    ax.text(xo, 4.2, "OSCO (pin 3)", ha="center", va="bottom", fontsize=FS, color=SLATE, zorder=4)
    ax.text(5.0, 4.45, "12 MHz oscillator", ha="center", fontsize=FS, color=SLATE, zorder=4)
    for x in (xi, xo):
        _wire(ax, (x, 4.0), (x, ny))
        _dot(ax, x, ny)
    # Y1 between the two nodes (a crystal symbol on a horizontal branch)
    _wire(ax, (xi, ny), (4.7, ny))
    _wire(ax, (5.3, ny), (xo, ny))
    ax.add_patch(mpatches.Rectangle((4.8, ny - 0.2), 0.4, 0.4, fc="white", ec=BLUE, lw=1.6, zorder=2))
    ax.plot([4.7, 4.7], [ny - 0.35, ny + 0.35], color=BLUE, lw=2.2)
    ax.plot([5.3, 5.3], [ny - 0.35, ny + 0.35], color=BLUE, lw=2.2)
    ax.text(5.0, ny + 0.5, f"Y1  {nf['y1_mpn'].split('-')[0]} 12 MHz", ha="center", va="bottom", fontsize=FS, color=BLUE)
    # C208 on OSCI, C209 on OSCO, both to GND
    for x, y0, ref, val in ((xi, ny, "C208", nf["c208"]), (xo, ny, "C209", nf["c209"])):
        _wire(ax, (x, y0), (x, y0 - 0.55))
        _cap(ax, x, y0 - 0.7, f"{ref}\n{_eng(val, 'F')}", half=0.28)
        _wire(ax, (x, y0 - 0.84), (x, 1.7))
        _gnd(ax, x, 1.7)
    ax.text(0.2, 1.0, f"C208 and C209 in series: {y1['cl0'] * 1e12:.2f} pF; the crystal's CL is {reference.Y1_CL_F * 1e12:g} pF,\n"
            f"so the board has to supply {y1['stray_needed'] * 1e12:.2f} pF of stray (A-STRAY, not on a sheet).\n"
            f"Drive level reaches {reference.Y1_DRIVE_MAX_W * 1e6:g} uW at {y1['swing_100uw_vpp']:.2f} Vpp across the crystal;\n"
            f"start-up needs gm {y1['gm_crit_s'] * 1e3:.2f} mS (ESR {reference.Y1_ESR_12_OHM:g} ohm, C0 {reference.Y1_C0_F * 1e12:g} pF).\n"
            "The FT2232H sheet gives neither its swing nor its gm (A-OSC).", fontsize=FS, color=ORANGE, va="top")
    _save(fig, "clk09_y1_circuit.png")


def main() -> int:
    if not SURVEY_JSON.is_file():
        print(f"missing {SURVEY_JSON}; run survey.py first", file=sys.stderr)
        return 1
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    sv = json.loads(SURVEY_JSON.read_text())
    fig_pll_circuit(sv)
    fig_clock_tree(sv)
    fig_bode()
    fig_registers(sv)
    fig_tuning()
    fig_chirp(sv)
    fig_phase_noise()
    fig_levels()
    fig_abs()
    fig_snr()
    fig_spurs()
    fig_y2()
    fig_y1()
    fig_y1_circuit()
    print(f"wrote {len(list(FIG_DIR.glob('*.png')))} figures to {FIG_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
