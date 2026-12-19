#!/usr/bin/env python3
"""Chain picture and result charts of `analysis/rf_chain/` (RFC-01 to RFC-12) -> `build/fig/` (gitignored).

The chain picture and the charts take their values from the models (netlist, sheets, vendor files) and from `sim/survey.json`; nothing is typed
here except labels and the drawing positions. Where the coupler EM run is not cached the TX power at the SMA is not drawn and the picture says so.

    ./run uv run python analysis/rf_chain/diagrams.py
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

from analysis.rf_chain import survey as SV  # noqa: E402
from analysis.rf_chain.models import cascade as K  # noqa: E402
from analysis.rf_chain.models import common as C  # noqa: E402
from analysis.rf_chain.models import receive as R  # noqa: E402
from analysis.rf_chain.models import stability as ST  # noqa: E402

FIG_DIR = HERE / "build" / "fig"
SURVEY_JSON = HERE / "sim" / "survey.json"

BLUE = "#1d4ed8"      # a stage with a vendor file or a sheet figure
ORANGE = "#d97706"    # a stage with no vendor file (behavioural, R24)
RED = "#dc2626"       # a limit or a gap
GREEN = "#15803d"
SLATE = "#334155"
GREY = "#94a3b8"
PURPLE = "#7c3aed"
FS = 9.0
SIZE = (7.2, 5.6)
NOEM = "EM run not cached"


def _save(fig, name: str) -> None:
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=170)
    plt.close(fig)


def _f(x: float | None, d: int = 1, unit: str = "") -> str:
    return "n/a" if x is None else f"{x:.{d}f}{unit}"


def _block(ax, x, y, w, h, title, body="", ec=BLUE, fc="#eff6ff", fs=FS):
    ax.add_patch(mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", lw=1.6, ec=ec, fc=fc, zorder=2))
    ax.text(x + w / 2, y + h - 0.1, title, ha="center", va="top", fontsize=fs, fontweight="bold", color=ec, zorder=4)
    if body:
        ax.text(x + w / 2, y + (h - 0.34) / 2, body, ha="center", va="center", fontsize=fs, color=SLATE, zorder=4, linespacing=1.3)


def _arrow(ax, p, q, color=SLATE, label="", dy=0.1, ha="center", lpos=0.5, fs=FS):
    ax.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle="-|>", color=color, lw=1.5), zorder=3)
    if label:
        ax.text(p[0] + (q[0] - p[0]) * lpos, p[1] + (q[1] - p[1]) * lpos + dy, label, ha=ha, va="bottom", fontsize=fs, color=color)


def _rows(sv: dict[str, Any], rid: str) -> dict[str, Any]:
    return sv["rows"][rid]


# ------------------------------------------------------------------------------------------------ chain picture
def fig_chain(sv: dict[str, Any], a: dict[str, Any]) -> None:
    """The whole chain: TX path, PLL arm, LO path, RX1 and RX2 to the mixer, with each stage's level or gain."""
    r = lambda i: _rows(sv, i)  # noqa: E731
    rx1 = a["receive"]["channels"]["RX1"]["typ"]["vented"]["stages"]
    rx2 = a["receive"]["channels"]["RX2"]["typ"]["vented"]["stages"]
    w, h, step = 1.62, 1.35, 1.9
    fig, ax = plt.subplots(figsize=(12.0, 8.4))
    ax.set_xlim(-0.2, 13.4)
    ax.set_ylim(-0.3, 9.4)
    ax.axis("off")
    ax.set_title("RF chain of the 2-RX board: levels at 5.8 GHz, typical vented case", fontsize=FS + 3, fontweight="bold", color=SLATE)
    col = lambda i: 0.0 + i * step  # noqa: E731
    y1, y2, y3, y4 = 7.3, 5.1, 2.9, 0.7
    sma = r("tx_power_sma")
    sma_txt = f"{_f(sma['typ'])} dBm typ" if sma["typ"] is not None else f"TX power:\n{NOEM}"
    _block(ax, col(0), y1, w, h, "U10 VCO", f"HMC431LP4\n{_f(r('vco_level')['typ'], 1)} dBm typ\n{_f(r('vco_level')['worst'], 1)} to 3.1 dBm")
    _block(ax, col(1), y1, w, h, "R9 R11 R12", f"star splitter\n{_f(r('splitter')['typ'], 2)} dB a leg", ec=ORANGE, fc="#fffbeb")
    _block(ax, col(2), y1, w, h, "U12 pad", f"YAT-3A+\n-{K.PAD_ATT['typ'].value:g} dB\nno vendor file", ec=ORANGE, fc="#fffbeb")
    _block(ax, col(3), y1, w, h, "U14 PA", f"QPA9501 (file)\nin {_f(r('pa_drive')['typ'])} dBm\nout {_f(r('tx_power_pa_out')['typ'])} dBm")
    _block(ax, col(4), y1, w, h, "Z1 coupler", "printed, 4-port\nEM model\n(LO tap)", ec=PURPLE, fc="#f5f3ff")
    _block(ax, col(5), y1, w, h, "U15 TX SMA", sma_txt + "\nREQ-04 >= 24.4", ec=BLUE if sma["typ"] is not None else RED, fc="#eff6ff" if sma["typ"] is not None else "#fef2f2")
    for i in range(5):
        _arrow(ax, (col(i) + w, y1 + h / 2), (col(i + 1), y1 + h / 2))
    # PLL arm
    _block(ax, col(1), y2, w, h, "U1 ADF4158", f"RFIN {_f(r('pll_rfin_min')['typ'])} dBm typ\nwindow -10 to 0\nno vendor file", ec=ORANGE, fc="#fffbeb")
    _arrow(ax, (col(1) + w / 2, y1), (col(1) + w / 2, y2 + h), label="PLL arm, C11", lpos=0.5, ha="left")
    # LO path
    lo_lo, lo_hi = r("lo_level_low"), r("lo_level_high")
    _block(ax, col(4), y2, w, h, "U3 PAT1220", f"-{K.PAT_ATT['typ'].value:g} dB pad\nno vendor file", ec=ORANGE, fc="#fffbeb")
    _block(ax, col(5), y2, w, h, "U26 balun", "LO to U29\nno vendor file", ec=ORANGE, fc="#fffbeb")
    _arrow(ax, (col(4) + w / 2, y1), (col(4) + w / 2, y2 + h), label="coupled", ha="left")
    _arrow(ax, (col(4) + w, y2 + h / 2), (col(5), y2 + h / 2))
    # mixer
    mx = col(6) + 0.2
    _block(ax, mx, y4 - 0.15, w + 0.1, y2 + h - y4 + 0.15, "U29 ADL5802", f"LO {_f(lo_lo['typ'])} dBm\n({_f(lo_lo['worst'], 0)} to {_f(lo_hi['worst'], 0)} {'range' if sv.get('em') else 'bound'})\nwindow -10 to +10\n\nRF2 <- RX1\nRF1 <- RX2\n\nIF1, IF2 out\n(brd-05)\nno vendor file", ec=ORANGE, fc="#fffbeb")
    _arrow(ax, (col(5) + w, y2 + h / 2), (mx, y2 + h / 2), label="LO", dy=0.05)
    # receive chains
    for ch, y, st, rf in (("RX1", y3, rx1, "RF2"), ("RX2", y4, rx2, "RF1")):
        g = lambda k: st[k]  # noqa: E731
        sm = "P1" if ch == "RX1" else "P2"
        lna, gb, bal = ("U11", "U9", "U27") if ch == "RX1" else ("U16", "U13", "U28")
        _block(ax, col(0), y, w, h, f"{sm} {ch} SMA", f"line (C shunt is in\nthe LNA match)\n{g(0)[1]:.2f} dB", ec=ORANGE, fc="#fffbeb")
        _block(ax, col(1), y, w, h, f"{lna} LNA", f"SKY65404-31\n{g(1)[1]:+.1f} dB, NF {g(1)[2]:.1f}\nno vendor file", ec=ORANGE, fc="#fffbeb")
        _block(ax, col(2), y, w, h, f"{gb} gain block", f"TRF37A73\n{g(3)[1]:+.1f} dB, NF {g(3)[2]:.1f}\nno vendor file", ec=ORANGE, fc="#fffbeb")
        _block(ax, col(3), y, w, h, f"{bal} balun", f"5400BL15B050\nlegs {g(5)[1]:.2f} dB (balun\nloss is in mixer gain)", ec=BLUE, fc="#eff6ff")
        for i in range(3):
            _arrow(ax, (col(i) + w, y + h / 2), (col(i + 1), y + h / 2))
        gain, nf = r(f"{ch.lower()}_gain")["typ"], r(f"{ch.lower()}_nf")["typ"]
        _arrow(ax, (col(3) + w, y + h / 2), (mx, y + h / 2), label=f"{ch} to mixer {rf}:  cascade gain {_f(gain)} dB, NF {_f(nf)} dB", dy=0.12, ha="left", lpos=0.02)
    # legend
    ax.add_patch(mpatches.Rectangle((col(0), 9.0), 0.25, 0.18, fc="#eff6ff", ec=BLUE, lw=1.4))
    ax.text(col(0) + 0.35, 9.09, "sheet figure or vendor file", fontsize=FS, va="center", color=SLATE)
    ax.add_patch(mpatches.Rectangle((col(2) + 0.5, 9.0), 0.25, 0.18, fc="#fffbeb", ec=ORANGE, lw=1.4))
    ax.text(col(2) + 0.85, 9.09, "no vendor file: behavioural from the sheet (R24)", fontsize=FS, va="center", color=SLATE)
    ax.add_patch(mpatches.Rectangle((col(5) + 0.1, 9.0), 0.25, 0.18, fc="#fef2f2", ec=RED, lw=1.4))
    ax.text(col(5) + 0.45, 9.09, "not evaluated", fontsize=FS, va="center", color=SLATE)
    _save(fig, "rf00_chain.png")


# ------------------------------------------------------------------------------------------------ generic row chart
def _rows_chart(sv: dict[str, Any], ids: list[str], labels: list[str], title: str, xlabel: str, name: str, size=SIZE, log=False) -> None:
    """Typical and worst value of each row on one axis, with its limit tick; a row with no value is named in the margin."""
    fig, ax = plt.subplots(figsize=size)
    ys = np.arange(len(ids))[::-1]
    for y, rid, lab in zip(ys, ids, labels):
        q = _rows(sv, rid)
        if q["typ"] is None:
            ax.text(0.02, y, f"{lab}: {q.get('reason') or 'no value'}"[:70], transform=ax.get_yaxis_transform(), va="center", fontsize=FS, color=RED)
            continue
        ax.plot([q["typ"], q["worst"]], [y, y], color=GREY, lw=3, zorder=1)
        ax.plot([q["typ"]], [y], "D", color=BLUE, ms=7, zorder=3)
        ax.plot([q["worst"]], [y], "o", color=ORANGE, ms=7, zorder=3)
        if q["limit"] is not None:
            ax.plot([q["limit"], q["limit"]], [y - 0.32, y + 0.32], color=RED, lw=2.5, zorder=2)
    ax.set_yticks(ys)
    ax.set_yticklabels(labels, fontsize=FS)
    if log:
        ax.set_xscale("log")
    ax.set_xlabel(xlabel, fontsize=FS)
    ax.set_title(title, fontsize=FS + 2, fontweight="bold", color=SLATE)
    ax.grid(axis="x", alpha=0.3)
    ax.plot([], [], "D", color=BLUE, label="typical")
    ax.plot([], [], "o", color=ORANGE, label="worst case")
    ax.plot([], [], "|", color=RED, ms=12, mew=2.5, label="limit")
    ax.legend(fontsize=FS, loc="best")
    _save(fig, name)


def _range_bar(ax, x, q: dict, color=BLUE, w=0.5):
    ax.add_patch(mpatches.Rectangle((x - w / 2, q["corner_min"]["value"]), w, q["corner_max"]["value"] - q["corner_min"]["value"], fc="#dbeafe", ec=GREY, zorder=1))
    ax.add_patch(mpatches.Rectangle((x - w / 4, q["spread_min"]["value"]), w / 2, q["spread_max"]["value"] - q["spread_min"]["value"], fc="#93c5fd", ec=BLUE, zorder=2))
    ax.plot([x - w / 2, x + w / 2], [q["nominal_vented_5p8"]] * 2, color=color, lw=2.5, zorder=3)


def fig_tx_levels(sv: dict[str, Any], a: dict[str, Any]) -> None:
    """RFC-03 and RFC-02: TX level plan at the stages, corner range, typical spread and nominal, with the PA input maximum and REQ-04."""
    q = a["cascade"]["quantities"]
    fig, ax = plt.subplots(figsize=SIZE)
    nodes = [("vco_split", "VCO into\nsplitter"), ("pa_in", "PA U14\ninput"), ("pa_out", "PA U14\noutput")]
    for i, (k, lab) in enumerate(nodes):
        _range_bar(ax, i, q[k])
    sma = _rows(sv, "tx_power_sma")
    if sma["typ"] is not None:
        ax.plot([3], [sma["typ"]], "D", color=BLUE, ms=8)
        ax.plot([3], [sma["worst"]], "o", color=ORANGE, ms=8)
    else:
        ax.text(3, 14, f"TX power at\nthe SMA U15:\n{NOEM}", ha="center", va="center", fontsize=FS, color=RED)
    ax.hlines(5.0, 0.6, 1.4, color=RED, ls="--", lw=1.5)
    ax.text(1.0, 6.0, "PA input\nabsolute max +5 dBm", fontsize=FS, color=RED, ha="center")
    ax.hlines(sma["limit"] if sma["limit"] is not None else 24.4, 2.6, 3.4, color=GREEN, ls="--", lw=1.5)
    ax.text(3.0, 25.2, "REQ-04 24.4 dBm", fontsize=FS, color=GREEN, ha="center")
    ax.set_xticks(range(4))
    ax.set_xticklabels([n[1] for n in nodes] + ["SMA U15"], fontsize=FS)
    ax.set_xlim(-0.6, 3.6)
    ax.set_ylabel("Power (dBm)", fontsize=FS)
    ax.set_title("TX level plan: dark = typical spread, light = all-extremes corner", fontsize=FS + 1, fontweight="bold", color=SLATE)
    ax.grid(axis="y", alpha=0.3)
    _save(fig, "rfc03_tx_levels.png")


def fig_pll_window(sv: dict[str, Any], a: dict[str, Any]) -> None:
    """RFC-01: the level at the PLL RFINA pin against the ADF4158 window."""
    q = a["cascade"]["quantities"]["pll_pin"]
    fig, ax = plt.subplots(figsize=SIZE)
    lo, hi = _rows(sv, "pll_rfin_min")["limit"], _rows(sv, "pll_rfin_max")["limit"]
    ax.axhspan(lo, hi, color="#dcfce7", zorder=0)
    ax.axhline(lo, color=RED, lw=1.5)
    ax.axhline(hi, color=RED, lw=1.5)
    ax.text(0.55, hi + 0.25, f"maximum {hi:g} dBm", fontsize=FS, color=RED, ha="right")
    ax.text(0.55, lo - 0.9, f"minimum {lo:g} dBm", fontsize=FS, color=RED, ha="right")
    _range_bar(ax, 0, q, w=0.6)
    ax.annotate(f"typical {q['nominal_vented_5p8']:.2f} dBm", (0.3, q["nominal_vented_5p8"]), xytext=(0.55, q["nominal_vented_5p8"] - 2.4), fontsize=FS, arrowprops=dict(arrowstyle="-", color=SLATE))
    ax.text(0.0, q["corner_min"]["value"] - 1.1, f"corner low {q['corner_min']['value']:.2f}", ha="center", fontsize=FS)
    ax.text(0.0, q["corner_max"]["value"] + 0.4, f"corner high {q['corner_max']['value']:.2f}", ha="center", fontsize=FS)
    ax.set_xlim(-0.7, 0.7)
    ax.set_ylim(lo - 4, hi + 3)
    ax.set_xticks([0])
    ax.set_xticklabels(["U1 RFINA incident level"], fontsize=FS)
    ax.set_ylabel("Power (dBm)", fontsize=FS)
    ax.set_title("PLL pin level against the ADF4158 window (green)", fontsize=FS + 2, fontweight="bold", color=SLATE)
    _save(fig, "rfc01_pll_window.png")


def fig_bias(sv: dict[str, Any]) -> None:
    _rows_chart(sv, ["pa_supply_max", "pa_vcc1", "pa_enable", "pa_detector"], ["PA supply max (VCC2,3)", "PA VCC1 at pin", "PA enable high", "Detector to XADC"],
                "PA bias and control voltages (RFC-02)", "Voltage (V)", "rfc02_bias.png")


def fig_if_bias(sv: dict[str, Any]) -> None:
    ids = ["if_pullup_v"]
    fig, axs = plt.subplots(2, 1, figsize=SIZE, gridspec_kw={"height_ratios": [1, 1.2]})
    ax = axs[0]
    q = _rows(sv, "if_pullup_v")
    ax.barh(["typical", "supply low"], [q["typ"], q["worst"]], color=[BLUE, ORANGE], height=0.5)
    ax.axvline(q["limit"], color=RED, lw=2)
    ax.text(q["limit"] - 0.05, 0.5, f"needs {q['limit']:g} V", fontsize=FS, color=RED, ha="right", va="center")
    ax.set_xlim(0, 5.5)
    ax.set_xlabel("Voltage at the U29 IF pin (V)", fontsize=FS)
    ax.set_title("IF pull-up", fontsize=FS + 1, fontweight="bold", color=SLATE)
    ax.tick_params(labelsize=FS)
    ax = axs[1]
    rid = ["pullup_power_vented", "pullup_power_hot", "r302_power_vented", "r302_power_hot"]
    lab = ["pull-up\nvented", "pull-up\nhot", "R302\nvented", "R302\nhot"]
    ys = np.arange(len(rid))
    for y, k in zip(ys, rid):
        r = _rows(sv, k)
        ax.barh(y, r["worst"], color=ORANGE, height=0.5)
        if r["limit"] is not None:
            ax.plot([r["limit"]] * 2, [y - 0.35, y + 0.35], color=RED, lw=3)
            ax.text(max(r["worst"], r["limit"]) + 2, y, f"{r['worst']:.0f} mW vs {r['limit']:.0f}", va="center", fontsize=FS)
    ax.set_yticks(ys)
    ax.set_yticklabels(lab, fontsize=FS)
    ax.set_xlim(0, 160)
    ax.set_xlabel("Resistor dissipation (mW), red = rating", fontsize=FS)
    ax.set_title("Bias resistor power", fontsize=FS + 1, fontweight="bold", color=SLATE)
    ax.tick_params(labelsize=FS)
    _save(fig, "rfc06_if_bias.png")
    del ids


def fig_lo(sv: dict[str, Any]) -> None:
    em = sv.get("em")
    em_note = "ideal 15 dB coupler: an arithmetic bound\n(not the EM result, R18)" if not em else f"coupled-port loss from the Z1 EM run\n({em.get('mesh')} mesh, {'settled' if (em.get('settled') or {}).get('settled') else 'not settled'})"
    fig, ax = plt.subplots(figsize=SIZE)
    lo, hi = _rows(sv, "lo_level_low"), _rows(sv, "lo_level_high")
    ax.axhspan(lo["limit"], hi["limit"], color="#dcfce7", zorder=0) if lo["limit"] is not None and hi["limit"] is not None else None
    for x, q, lab in ((0, lo, "TX power low"), (1, hi, "TX power high")):
        ax.plot([x, x], [q["typ"], q["worst"]], color=GREY, lw=4)
        ax.plot([x], [q["typ"]], "D", color=BLUE, ms=8)
        ax.plot([x], [q["worst"]], "o", color=ORANGE, ms=8)
        ax.text(x + 0.08, q["worst"], f"{q['worst']:.1f} dBm", fontsize=FS, va="center")
    ax.axhline(-10, color=RED, ls="--")
    ax.axhline(10, color=RED, ls="--")
    ax.text(0.5, 0.5, em_note, ha="center", fontsize=FS, color=ORANGE)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["PA-low corner", "PA-high corner"], fontsize=FS)
    ax.set_xlim(-0.5, 1.6)
    ax.set_ylabel("LO power at U29 (dBm)", fontsize=FS)
    ax.set_title("LO level at the mixer against its -10 to +10 dBm window", fontsize=FS + 1, fontweight="bold", color=SLATE)
    ax.plot([], [], "D", color=BLUE, label="typical")
    ax.plot([], [], "o", color=ORANGE, label="corner")
    ax.legend(fontsize=FS, loc="lower right")
    _save(fig, "rfc04_lo_level.png")


def fig_cascade(a: dict[str, Any]) -> None:
    """RFC-05: cumulative gain and noise figure of RX1 and RX2 from the SMA, typical and worst case."""
    fig, axs = plt.subplots(2, 1, figsize=(7.2, 6.0), sharex=True)
    for ch, ls, mk in (("RX1", "-", "o"), ("RX2", "--", "s")):
        for lvl, case, colr in (("typ", "vented", BLUE), ("worst", "hot", ORANGE)):
            res = a["receive"]["channels"][ch]["typ" if lvl == "typ" else "worst"]
            st = res[case]["stages"] if lvl == "typ" else res["stages"]
            names = [s[0] for s in st]
            cg, cn = [], []
            for i in range(len(st)):
                g, nf = R.friis([tuple(s) for s in st[: i + 1]])
                cg.append(g)
                cn.append(nf)
            axs[0].plot(range(len(st)), cg, ls=ls, marker=mk, color=colr, label=f"{ch} {lvl}")
            axs[1].plot(range(len(st)), cn, ls=ls, marker=mk, color=colr, label=f"{ch} {lvl}")
    axs[0].set_ylabel("Cumulative gain (dB)", fontsize=FS)
    axs[1].set_ylabel("Cumulative noise figure (dB)", fontsize=FS)
    axs[1].set_xticks(range(len(names)))
    axs[1].set_xticklabels(["SMA\nline", "LNA", "line\nDCB", "gain\nblock", "line\nDCB", "balun\nlegs", "DCB", "mixer"], fontsize=FS)
    for ax in axs:
        ax.grid(alpha=0.3)
        ax.tick_params(labelsize=FS)
    axs[0].legend(fontsize=FS, ncol=2)
    axs[0].set_title("Receive cascade from the SMA to the mixer output (RX1 to U29 RF2, RX2 to RF1)", fontsize=FS + 1, fontweight="bold", color=SLATE)
    _save(fig, "rfc05_cascade.png")


def fig_leak(a: dict[str, Any]) -> None:
    """RFC-07: TX leakage level at each stage against its compression point and absolute maximum, and the isolation needed."""
    lv = a["levels"]
    lim = lv["limits"]
    ch = lv["channels"]["RX1"]
    fig, axs = plt.subplots(2, 1, figsize=(7.2, 6.4), gridspec_kw={"height_ratios": [3, 2]})
    ax = axs[0]
    nodes = [("lna_in", "LNA U11\ninput"), ("gb_in", "gain block\ninput"), ("gb_out", "gain block\noutput"), ("mix_in", "mixer\ninput")]
    marks = {"lna_in": [(lim["lna_ip1db"], "1 dB point", ORANGE), (lim["lna_absmax"], "abs max", RED)], "gb_in": [(lim["gb_absmax"], "abs max", RED)],
             "gb_out": [(lim["gb_op1db"], "1 dB point", ORANGE)], "mix_in": [(lim["mix_ip1db"], "1 dB point", ORANGE), (lim["mix_absmax"], "abs max", RED)]}
    for i, (k, lab) in enumerate(nodes):
        ax.plot([i, i], [ch["typ"][k], ch["high"][k]], color=GREY, lw=4, zorder=1)
        ax.plot([i], [ch["typ"][k]], "D", color=BLUE, ms=8, zorder=3)
        ax.plot([i], [ch["high"][k]], "o", color=ORANGE, ms=8, zorder=3)
        for v, t, c in marks.get(k, []):
            ax.plot([i - 0.3, i + 0.3], [v, v], color=c, lw=2.5)
            ax.text(i + 0.32, v + (0.9 if t == "abs max" else -0.9), f"{'P1dB' if t == '1 dB point' else t} {v:g}", fontsize=FS - 1, color=c, va="bottom" if t == "abs max" else "top")
    ax.set_xticks(range(4))
    ax.set_xticklabels([n[1] for n in nodes], fontsize=FS)
    ax.set_xlim(-0.5, 4.6)
    ax.set_ylim(ax.get_ylim()[0], max(ax.get_ylim()[1], 26.0))
    ax.set_ylabel("Leakage level, RX1 (dBm)", fontsize=FS)
    ax.set_title("TX leakage (diamond typical, circle high TX)", fontsize=FS + 1, fontweight="bold", color=SLATE)
    ax.grid(axis="y", alpha=0.3)
    ax = axs[1]
    keys = ["lna_in", "gb_out", "mix_in"]
    xs = np.arange(len(keys))
    ax.bar(xs - 0.2, [ch["need_typ_db"][k] for k in keys], 0.4, color=BLUE, label="typical")
    ax.bar(xs + 0.2, [ch["need_db"][k] for k in keys], 0.4, color=ORANGE, label="worst")
    ax.axhline(lv["isolation_db"], color=RED, lw=2)
    ax.text(2.45, lv["isolation_db"] + 1, f"{lv['isolation_db']:g} dB placeholder", fontsize=FS, color=RED, ha="right")
    ax.set_xticks(xs)
    ax.set_xticklabels(["LNA in", "GB out", "mixer in"], fontsize=FS)
    ax.set_ylabel("Isolation needed (dB)", fontsize=FS)
    ax.set_title("Isolation needed", fontsize=FS + 1, fontweight="bold", color=SLATE)
    ax.legend(fontsize=FS, loc="lower left")
    _save(fig, "rfc07_leakage.png")


def fig_im(a: dict[str, Any]) -> None:
    """RFC-09: IM3 and IM2 products of the leakage against the thermal-noise floor and the target echo."""
    lv = a["levels"]["channels"]
    fig, ax = plt.subplots(figsize=SIZE)
    labels = ["IM3 typ", "IM3 worst", "IM2 typ", "IM2 worst"]
    keys = ["im3_typ_dbm", "im3_worst_dbm", "im2_typ_dbm", "im2_worst_dbm"]
    xs = np.arange(4)
    for off, ch, mk, colr in ((-0.1, "RX1", "D", BLUE), (0.1, "RX2", "s", PURPLE)):
        vals = [lv[ch][k] for k in keys]
        ax.vlines(xs + off, lv["RX1"]["floor_typ_dbm"], vals, color=colr, lw=2)
        ax.plot(xs + off, vals, mk, color=colr, ms=8, label=ch)
    ax.axhline(lv["RX1"]["floor_typ_dbm"], color=GREEN, lw=2, ls="--")
    ax.text(3.6, lv["RX1"]["floor_typ_dbm"] + 3, f"noise floor {lv['RX1']['floor_typ_dbm']:.1f} dBm (typical)", fontsize=FS, color=GREEN, ha="right")
    ax.axhline(lv["RX1"]["target_dbm"], color=RED, lw=2)
    ax.text(3.6, lv["RX1"]["target_dbm"] + 2, f"strong target {lv['RX1']['target_dbm']:.1f} dBm", fontsize=FS, color=RED, ha="right")
    ax.set_ylim(-125, -25)
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=FS)
    ax.set_ylabel("Level at the SMA reference (dBm)", fontsize=FS)
    ax.set_title("Intermodulation of the leakage against the floor", fontsize=FS + 2, fontweight="bold", color=SLATE)
    ax.legend(fontsize=FS, loc="lower right")
    _save(fig, "rfc09_im.png")


def fig_esd(a: dict[str, Any]) -> None:
    p = a["ports"]
    fig, ax = plt.subplots(figsize=SIZE)
    names = list(p["ports"])
    xs = np.arange(len(names))
    ax.bar(xs - 0.2, [p["ports"][n]["hbm_v"] for n in names], 0.4, color=BLUE, label="HBM class")
    ax.bar(xs + 0.2, [p["ports"][n]["cdm_v"] for n in names], 0.4, color=PURPLE, label="CDM class")
    ax.axhline(p["reference_v"], color=RED, lw=2, ls="--")
    ax.text(-0.45, p["reference_v"] * 1.1, f"JEP155 reference {p['reference_v']:g} V HBM", fontsize=FS, color=RED, ha="left")
    for x, n in zip(xs, names):
        q = p["ports"][n]
        ax.text(x, 2.0, "no ESD part\nno DC return" if (not q["protection_part"] and not q["dc_return"]) else "", ha="center", fontsize=FS, color="white", fontweight="bold")
    ax.set_yscale("log")
    ax.set_ylim(1.2, 6000)
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{n}\n{p['ports'][n]['first_active'].split(' (')[0]}" for n in names], fontsize=FS)
    ax.set_ylabel("Rating of the first active part (V)", fontsize=FS)
    ax.set_title("Ports P1, P2, U15: ESD ratings, no protection part", fontsize=FS + 2, fontweight="bold", color=SLATE)
    ax.legend(fontsize=FS, loc="upper right")
    _save(fig, "rfc08_esd.png")


def fig_stability() -> None:
    f, S = K.pa_s2p()
    km = np.array([ST.k_mu(S[i]) for i in range(len(f))])
    fg = f / 1e9
    fig, axs = plt.subplots(2, 1, figsize=(7.2, 5.6), sharex=True)
    axs[0].plot(fg, np.clip(km[:, 0], -3, 12), color=BLUE)
    axs[0].axhline(1, color=RED, ls="--")
    axs[0].set_ylabel("Rollett K (clipped to -3 to 12)", fontsize=FS)
    axs[1].plot(fg, np.clip(np.minimum(km[:, 1], km[:, 2]), -2, 6), color=PURPLE)
    axs[1].axhline(1, color=RED, ls="--")
    axs[1].set_ylabel("mu (smaller of two)", fontsize=FS)
    axs[1].set_xlabel("Frequency (GHz)", fontsize=FS)
    for ax in axs:
        ax.axvspan(C.BAND_GHZ[0], C.BAND_GHZ[-1], color="#dcfce7", zorder=0)
        ax.grid(alpha=0.3)
        ax.tick_params(labelsize=FS)
    axs[0].set_title("U14 QPA9501 stability from its S-parameter file (green = 5.6 to 5.9 GHz; points below 1 at 30-120 MHz are a file artefact)", fontsize=FS + 1, fontweight="bold", color=SLATE)
    _save(fig, "rfc10_stability.png")


def fig_harmonics(a: dict[str, Any]) -> None:
    h = a["harmonics"]
    fig, ax = plt.subplots(figsize=SIZE)
    ax.vlines([5.8], -60, h["fund_pa_out_dbm"], color=BLUE, lw=6)
    ax.text(5.8, h["fund_pa_out_dbm"] + 1.5, f"{h['fund_pa_out_dbm']:.1f} dBm\nPA output", ha="center", fontsize=FS)
    ax.vlines([h["h2"]["f_ghz"]], -60, h["h2"]["dbm_ceiling"], color=ORANGE, lw=6)
    ax.text(h["h2"]["f_ghz"], h["h2"]["dbm_ceiling"] + 1.5, f"ceiling {h['h2']['dbm_ceiling']:.1f} dBm\n(VCO 2nd at {h['h2']['vco_dbm']:.0f} dBm,\nthrough the gains)", ha="center", fontsize=FS)
    ax.text(h["h3"]["f_ghz"] - 0.6, -22, "3rd: missing\n17.4 GHz is beyond the\npad (15 GHz) and the PA file\n(8.5 GHz): no loss or gain\nis on file", ha="center", fontsize=FS, color=RED)
    ax.text(14.5, -52, "PA's own harmonics:\nnot on the sheet (R17)", ha="center", fontsize=FS, color=RED)
    ax.set_xlim(4, 20.5)
    ax.set_ylim(-60, 35)
    ax.set_xticks([5.8, 11.6, 17.4])
    ax.set_xticklabels(["5.8\nfundamental", "11.6\n2nd", "17.4\n3rd"], fontsize=FS)
    ax.set_ylabel("Level at the SMA, ceiling (dBm)", fontsize=FS)
    ax.set_title("Harmonic ceilings at the TX SMA", fontsize=FS + 2, fontweight="bold", color=SLATE)
    ax.grid(axis="y", alpha=0.3)
    _save(fig, "rfc12_harmonics.png")


def fig_isolation(sv: dict[str, Any]) -> None:
    q = _rows(sv, "rx_isolation")
    fig, ax = plt.subplots(figsize=SIZE)
    ax.barh([0], [q["typ"]], color=BLUE, height=0.4)
    ax.text(q["typ"] + 0.5, 0, f"{q['typ']:.0f} dB mixer RF1 to RF2\n(sheet typ, no minimum)", va="center", fontsize=FS)
    ax.barh([1], [20], color=ORANGE, height=0.4)
    ax.text(20.5, 1, "LNA reverse isolation -20 dB\n(max): does not couple the legs", va="center", fontsize=FS)
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["U29 channel\nisolation", "U11/U16\nS12"], fontsize=FS)
    ax.set_xlim(0, 70)
    ax.set_xlabel("Isolation between RX1 and RX2 (dB)", fontsize=FS)
    ax.set_title("RX1 to RX2 isolation", fontsize=FS + 2, fontweight="bold", color=SLATE)
    _save(fig, "rfc11_isolation.png")


def main() -> int:
    if not SURVEY_JSON.is_file():
        print(f"missing {SURVEY_JSON}; run survey.py first", file=sys.stderr)
        return 1
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    sv = json.loads(SURVEY_JSON.read_text())
    a = SV.analyses()
    fig_chain(sv, a)
    fig_pll_window(sv, a)
    fig_bias(sv)
    fig_tx_levels(sv, a)
    fig_lo(sv)
    fig_cascade(a)
    fig_if_bias(sv)
    fig_leak(a)
    fig_esd(a)
    fig_im(a)
    fig_stability()
    fig_isolation(sv)
    fig_harmonics(a)
    try:
        shown = FIG_DIR.relative_to(ROOT)
    except ValueError:
        shown = FIG_DIR
    print(f"wrote {len(list(FIG_DIR.glob('*.png')))} figures to {shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
