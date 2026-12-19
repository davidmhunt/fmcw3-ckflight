#!/usr/bin/env python3
"""Generate netlist-derived connection diagrams and result charts for `analysis/digital_io/` -> `build/fig/`."""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIG_DIR = HERE / "build" / "fig"
SURVEY_JSON = HERE / "sim" / "survey.json"

BLUE = "#1d4ed8"     # Board refdes (rubric §2.3)
ORANGE = "#d97706"   # Assumptions / caveats
RED = "#dc2626"      # Gap / violation
GREEN = "#15803d"    # Meets
SLATE = "#334155"
LIGHT = "#f8fafc"


def _box(ax, x, y, w, h, title, body, *, ec=BLUE, fc="#eff6ff", title_color=BLUE, fontsize=8.5):
    rect = mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.03",
                                   linewidth=1.4, edgecolor=ec, facecolor=fc)
    ax.add_patch(rect)
    ax.text(x + w / 2, y + h - 0.04, title, ha="center", va="top", fontsize=fontsize + 0.5,
            fontweight="bold", color=title_color)
    ax.text(x + w / 2, y + h * 0.42, body, ha="center", va="center", fontsize=fontsize - 0.3, color=SLATE)


def _arrow(ax, x1, y1, x2, y2, label="", color=SLATE, dy=0.02):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="<->", color=color, lw=1.3))
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + dy, label, ha="center", va="bottom", fontsize=7.5, color=color)


def fig_bank_map(data: dict[str, Any]) -> None:
    """System overview: U30 banks (all /3V3D) and every far-end digital interface."""
    fig, ax = plt.subplots(figsize=(8.4, 6.2), dpi=180)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_title("U30 (XC7A100T-1FTG256I) Digital I/O Bank & Interface Map\nAll Banks VCCO = /3V3D (3.30 V)",
                 fontsize=10.5, fontweight="bold", color=SLATE, pad=8)

    _box(ax, 0.36, 0.16, 0.28, 0.72, "U30 XC7A100T-1FTG256I",
         "256 pins (pkg match 256/256)\n87 signals | 67 pwr/GND | 102 NC\n\n"
         "Bank 0: Config + JTAG (18 sig)\nBank 14: Flash + SD + Clk (11 sig)\n"
         "Bank 15: USB FIFO + J2 + LED (24 sig)\nBank 34: ADF + PA + ADC (9 sig)\n"
         "Bank 35: ADC Bus + J2 + MIX (25 sig)\n\nPUDC_B = GND (R70 0 ohm)",
         ec=BLUE, fc="#dbeafe", fontsize=8.2)

    # Left side: Config, Flash, USB/JTAG, SD
    _box(ax, 0.02, 0.72, 0.26, 0.20, "U40 W25Q128JVPIQ", "128 Mb Flash (x1 SPI)\nBank 0/14 | 4.39x margin", ec=GREEN, fc="#f0fdf4")
    _box(ax, 0.02, 0.46, 0.26, 0.22, "U33 FT2232HL + J1", "Ch A: Sync 245 FIFO (60 MHz)\nCh B: MPSSE JTAG (JP1-4)\nNO ESD TVS (P7) | FW 8.89 MB/s (IO4)", ec=RED, fc="#fef2f2", title_color=RED)
    _box(ax, 0.02, 0.22, 0.26, 0.20, "CON1 microSD", "4-bit SD + CD (7 pins)\nNo pull-ups / unused (IO5)\nNo ESD TVS (P7)", ec=RED, fc="#fef2f2", title_color=RED)
    _box(ax, 0.02, 0.02, 0.26, 0.16, "D2, D6, SW1, SW2", "DONE/USER LEDs (<1.6 mA)\nRESET/PROG_B (4.7 kOhm)", ec=GREEN, fc="#f0fdf4")

    # Right side: ADC, PLL, Mixer, PA, J2
    _box(ax, 0.72, 0.72, 0.26, 0.20, "U8 LTC2292 (40 MHz DDR)", "D0-11, OFA/B, OE/SHDN (18 pins)\nOE/SHDN > VDD+0.3 V (IO1)\nRX2->AINA / swap (IO3)", ec=RED, fc="#fef2f2", title_color=RED)
    _box(ax, 0.72, 0.48, 0.26, 0.20, "U1 ADF4158 (3V3A)", "SPI + CE + MUXOUT (6 pins)\nMUXOUT > U30 rec (IO2)\nCE early-on via PUDC_B (P30)", ec=RED, fc="#fef2f2", title_color=RED)
    _box(ax, 0.72, 0.24, 0.26, 0.20, "U29 ADL5802 & U14 QPA9501", "MIX_ENBL active-LOW (P30 corr.)\nPA_EN R300 1k -> 0.33 V OFF\nDET -> C7 (<=1.0 V curve)", ec=GREEN, fc="#f0fdf4")
    _box(ax, 0.72, 0.02, 0.26, 0.18, "J2 2x8 Header & U6 Clk", "J2: 12 GPIOs (No ESD, P7)\nU6 PL133-37 -> R13 -> N11", ec=ORANGE, fc="#fffbeb", title_color=ORANGE)

    for yl in (0.82, 0.57, 0.32, 0.10):
        _arrow(ax, 0.28, yl, 0.36, max(0.22, min(0.82, yl)))
    for yr in (0.82, 0.58, 0.34, 0.11):
        _arrow(ax, 0.64, max(0.22, min(0.82, yr)), 0.72, yr)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio00_bank_map.png", dpi=180)
    plt.close(fig)


def fig_pins_margins(data: dict[str, Any]) -> None:
    """DIO-01: Per-interface worst-case voltage margin (mV) and pin count."""
    ifaces = data["pins"]["interfaces"]
    keys = ["U8", "U1", "U14", "U33", "U40", "U6", "U29"]
    labels = [f"{k}\n({ifaces[k]['pin_count']}p)" for k in keys]
    vals = [ifaces[k]["worst_margin_mv"] for k in keys]
    colors = [RED if v < 0 else GREEN for v in vals]

    fig, ax = plt.subplots(figsize=(7.0, 5.0), dpi=180)
    bars = ax.barh(labels, vals, color=colors, edgecolor=SLATE, linewidth=0.8)
    ax.axvline(0.0, color=SLATE, lw=1.2, ls="--")
    for b, v in zip(bars, vals):
        x_txt = v + 35 if v >= 0 else v - 35
        ha = "left" if v >= 0 else "right"
        ax.text(x_txt, b.get_y() + b.get_height() / 2, f"{v:+.1f} mV", va="center", ha=ha, fontsize=8.5, fontweight="bold")
    ax.set_xlabel("Worst-Case Voltage Margin to Datasheet Limit (mV)")
    ax.set_title("DIO-01: U30 Active Interface Voltage Margins\n(Ambient 0..70 C, VCCO = /3V3D)", fontsize=10, fontweight="bold")
    ax.set_xlim(-450, 2600)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio01_pin_summary.png", dpi=180)
    plt.close(fig)


def fig_adc_timing(data: dict[str, Any]) -> None:
    """DIO-02: 40 MHz DDR LTC2292 MUX-mode timing diagram and setup/hold margins."""
    tm = data["adc_bus"]["timing"]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7.4, 5.8), dpi=180, gridspec_kw={"height_ratios": [1.3, 1.0]})

    # Top: schematic timing waveform over 2 clock cycles (0..50 ns)
    t = np.linspace(0, 50, 1000)
    clk = np.where((t % 25.0) < 12.5, 1.0, 0.0)
    ax1.step(t, clk + 1.5, where="post", color=BLUE, lw=1.8, label="/ADC_CLK (40 MHz, T=25 ns)")

    # Valid windows for Ch A (after rising edge + t_D) and Ch B (after falling edge + t_MD)
    td_min, td_max = tm["t_d_min_ns"], tm["t_d_max_ns"]
    for cyc in (0.0, 25.0):
        # Ch A valid from cyc + td_max to cyc + 12.5 + td_min
        ax1.axvspan(cyc + td_max, cyc + 12.5 + td_min, ymin=0.08, ymax=0.45, color="#bbf7d0", alpha=0.85)
        ax1.text(cyc + 9.0, 0.45, "Ch A (RX2)\nvalid", ha="center", va="center", fontsize=7.5, color=GREEN, fontweight="bold")
        # Ch B valid from cyc + 12.5 + td_max to cyc + 25.0 + td_min
        ax1.axvspan(cyc + 12.5 + td_max, min(50.0, cyc + 25.0 + td_min), ymin=0.08, ymax=0.45, color="#bfdbfe", alpha=0.85)
        if cyc + 21.5 < 49:
            ax1.text(cyc + 21.5, 0.45, "Ch B (RX1)\nvalid", ha="center", va="center", fontsize=7.5, color=BLUE, fontweight="bold")
        ax1.axvline(cyc + 12.5, color=RED, ls=":", lw=1.1)
        ax1.axvline(cyc + 25.0, color=RED, ls=":", lw=1.1)

    ax1.text(12.5, 2.65, "Fall capture\n(Ch A)", ha="center", va="bottom", fontsize=7.5, color=RED)
    ax1.text(25.0, 2.65, "Rise capture\n(Ch B)", ha="center", va="bottom", fontsize=7.5, color=RED)
    ax1.set_ylim(0.0, 3.15)
    ax1.set_xlim(0, 50)
    ax1.set_yticks([0.45, 2.0])
    ax1.set_yticklabels(["D0..D11\n(U8 DA)", "/ADC_CLK"])
    ax1.set_xlabel("Time (ns)")
    ax1.set_title("DIO-02: LTC2292 MUX-Mode 40 MHz DDR Capture\n(tD = 1.4..5.4 ns, skew assumption 0.25 ns)", fontsize=9.5, fontweight="bold")
    ax1.grid(axis="x", alpha=0.25)

    # Bottom: Setup & Hold margin bars
    cats = ["Setup (MMCM)\nWorst", "Setup (MMCM)\nTyp", "Hold (IOB)\nWorst", "Hold (MMCM)\nWorst"]
    mvals = [tm["setup_worst_ns"], tm["setup_typ_ns"], tm["hold_iob_worst_ns"], tm["hold_mmcm_worst_ns"]]
    bars = ax2.barh(cats, mvals, color=[GREEN if v > 0 else RED for v in mvals], edgecolor=SLATE, lw=0.8)
    ax2.axvline(0, color=SLATE, lw=1.0, ls="--")
    for b, v in zip(bars, mvals):
        ax2.text(v + 0.12, b.get_y() + b.get_height() / 2, f"+{v:.2f} ns", va="center", fontsize=8.5, fontweight="bold")
    ax2.set_xlabel("Timing Margin (ns)")
    ax2.set_xlim(0, 8.0)
    ax2.grid(axis="x", alpha=0.3)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio02_adc_timing.png", dpi=180)
    plt.close(fig)


def fig_overstress(data: dict[str, Any]) -> None:
    """DIO-03: Steady-state and configuration-time levels vs limits."""
    ov = data["overstress"]
    labels = [
        "U8 OE/SHDN\n(3V3D -> 3V0)",
        "U1 MUXOUT\n(3V3A -> 3V3D)",
        "U1 SPI/CE\n(3V3D -> 3V3A)",
        "U14 PA_EN\n(PUDC_B + R300)",
        "U14 DET\n(-> U30 C7)",
        "U29 ENBL\n(3V3D -> 5V)",
    ]
    actual = [
        ov["u8_din_overstress"]["v_drive_max_v"],
        ov["u1_muxout_to_u30"]["v_drive_max_amb_v"],
        ov["u1_in_overstress"]["v_drive_max_v"],
        ov["pa_en_config"]["v_cfg_max_v"],
        ov["u14_det_to_u30"]["v_det_worst_v"],
        ov["u8_din_overstress"]["v_drive_max_v"],
    ]
    limit = [
        ov["u8_din_overstress"]["abs_max_min_v"],
        ov["u1_muxout_to_u30"]["u30_rec_max_v"],
        ov["u1_in_overstress"]["abs_max_min_amb_v"],
        ov["pa_en_config"]["vil_max_v"],
        ov["u14_det_to_u30"]["u30_rec_max_v"],
        5.5,
    ]
    x = np.arange(len(labels))
    w = 0.36
    fig, ax = plt.subplots(figsize=(7.4, 5.4), dpi=180)
    b1 = ax.bar(x - w / 2, actual, w, label="Worst-Case Applied Voltage (V)",
                color=[RED if a > l else BLUE for a, l in zip(actual, limit)], edgecolor=SLATE, lw=0.8)
    b2 = ax.bar(x + w / 2, limit, w, label="Datasheet Limit (Abs Max / Rec / VIL)", color="#cbd5e1", edgecolor=SLATE, lw=0.8)
    for bar in b1:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 0.08, f"{h:.2f}", ha="center", va="bottom", fontsize=7.5, fontweight="bold")
    for bar in b2:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 0.08, f"{h:.2f}", ha="center", va="bottom", fontsize=7.5, color=SLATE)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("Voltage (V)")
    ax.set_ylim(0, 6.2)
    ax.set_title("DIO-03: Applied Voltage vs Datasheet Limit\n(Steady State & PUDC_B = GND Config)", fontsize=9.8, fontweight="bold")
    ax.legend(fontsize=8, loc="upper left")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio03_overstress.png", dpi=180)
    plt.close(fig)


def fig_boot_jtag(data: dict[str, Any]) -> None:
    """DIO-04: Boot & JTAG connection diagram."""
    fig, ax = plt.subplots(figsize=(8.4, 6.0), dpi=180)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_title("DIO-04: FPGA Boot (Master SPI x1 via U40)\n& JTAG Path (U33 Ch B -> JP1..JP4 -> U30)",
                 fontsize=10, fontweight="bold", color=SLATE, pad=8)

    _box(ax, 0.03, 0.54, 0.27, 0.36, "U40 W25Q128JVPIQ",
         "128 Mbit (16 MiB) vs 3.65 MiB\n(4.39x capacity margin)\n"
         "CCLK 3 MHz +-50% vs 133 MHz\nWP#/HOLD# = /3V3D (x1 only!)", ec=GREEN, fc="#f0fdf4")
    _box(ax, 0.03, 0.08, 0.27, 0.38, "U33 FT2232HL (Ch B)",
         "BDBUS0 (38) -> R84 33R -> JP4 TCK\nBDBUS1 (39) -> R88 33R -> JP3 TDI\n"
         "BDBUS2 (40) <- JP2 TDO\nBDBUS3 (41) -> R85 33R -> JP1 TMS", ec=BLUE, fc="#eff6ff")
    _box(ax, 0.40, 0.16, 0.26, 0.68, "U30 Bank 0 & 14",
         "M[2:0] = 001 (Master SPI)\nR110=0R (M0), R114/R115=0R\nR10=DNP\n\n"
         "CFGBVS_0 (E7) = /3V3D\nPUDC_B (L15) = GND (R70)\n\n"
         "JTAG: L7, M7, N7, N8\nSPI: E8, J13, J14, L12", ec=BLUE, fc="#dbeafe")
    _box(ax, 0.73, 0.16, 0.24, 0.68, "Config Control Pins",
         "PROG_B (L9): R112 4.7k + SW2\n(<= 4.7 kOhm: Meets)\n\n"
         "INIT_B (K10): R117 4.7k\n(<= 4.7 kOhm: Meets)\n\n"
         "SPI_CS (L12): R118 4.7k\n(<= 4.7 kOhm: Meets)\n\n"
         "DONE (H10): D2 + R111 1k\n(+ int ~10 kOhm, UG470 p.22)", ec=GREEN, fc="#f0fdf4")

    _arrow(ax, 0.30, 0.72, 0.40, 0.65, "x1 SPI")
    _arrow(ax, 0.30, 0.27, 0.40, 0.35, "JTAG")
    _arrow(ax, 0.66, 0.50, 0.73, 0.50, "Bank 0")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio04_boot_jtag.png", dpi=180)
    plt.close(fig)


def fig_throughput(data: dict[str, Any]) -> None:
    """DIO-05: USB throughput vs REQ-03 and as-built firmware ceiling."""
    u = data["throughput"]["usb"]
    labels = [
        "As-Built 2 MSPS\n(pulsed 100/110 us)",
        "As-Built 2 MSPS\n(continuous)",
        "FW Ceiling\n(control.vhd)",
        "FW USB FSM\n(usb_sync.vhd)",
        "REQ-03 5 MSPS\n(required)",
        "U33 Sync FIFO\n(sustained >25)",
        "REQ-03 8 MSPS\n(stretch)",
        "U33 Sync FIFO\n(peak 40 MB/s)",
    ]
    vals = [
        u["demand_2msps_pulsed_mbs"],
        u["demand_2msps_cont_mbs"],
        u["ctrl_mbs"],
        u["usb_fsm_mbs"],
        u["req_5msps_mbs"],
        u["hw_sust_mbs"],
        u["stretch_8msps_mbs"],
        u["hw_peak_mbs"],
    ]
    colors = [SLATE, SLATE, RED, ORANGE, BLUE, GREEN, BLUE, GREEN]
    fig, ax = plt.subplots(figsize=(7.4, 5.4), dpi=180)
    bars = ax.barh(labels, vals, color=colors, edgecolor=SLATE, lw=0.8)
    ax.axvline(u["req_5msps_mbs"], color=BLUE, ls="--", lw=1.2, label="REQ-03 5 MSPS (20 MB/s)")
    ax.axvline(u["stretch_8msps_mbs"], color=BLUE, ls=":", lw=1.2, label="Stretch 8 MSPS (32 MB/s)")
    for b, v in zip(bars, vals):
        ax.text(v + 0.6, b.get_y() + b.get_height() / 2, f"{v:.2f} MB/s", va="center", fontsize=8, fontweight="bold")
    ax.set_xlabel("Data Rate (MB/s)")
    ax.set_xlim(0, 46)
    ax.set_title("DIO-05: USB Demand vs FW Ceiling (IO4)\n& FT2232H Sync FIFO", fontsize=9.5, fontweight="bold")
    ax.legend(fontsize=8, loc="lower right")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio05_throughput.png", dpi=180)
    plt.close(fig)


def fig_protection(data: dict[str, Any]) -> None:
    """DIO-06: ESD protection audit (P7) and LED/button current margins."""
    pr = data["protection"]
    fig, ax1 = plt.subplots(figsize=(6.0, 4.7), dpi=180)

    # ESD: external connector pins with no TVS between the connector and the IC
    conns = ["J1 USB-C\n(5 pins -> U33)", "CON1 microSD\n(7 pins -> U30)", "J2 header\n(12 pins -> U30)"]
    unprot = [pr["esd"]["j1"]["pins_checked"], pr["esd"]["con1"]["pins_checked"], pr["esd"]["j2"]["pins_checked"]]
    ax1.bar(conns, unprot, color=RED, edgecolor=SLATE, lw=0.8)
    for i, v in enumerate(unprot):
        ax1.text(i, v + 0.3, f"0/{v} TVS", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=RED)
    ax1.set_ylabel("External signal pins")
    ax1.set_ylim(0, 14.5)
    ax1.set_title("External ESD protection (P7):\nTVS parts between connector and IC", fontsize=9.5, fontweight="bold")
    ax1.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio06_esd.png", dpi=180)
    plt.close(fig)

    # LEDs and buttons: worst-case pin currents vs the 12 mA default drive
    fig, ax2 = plt.subplots(figsize=(6.0, 4.7), dpi=180)
    items = ["D6 USER_LED\n(U30.B12)", "D2 DONE\n(U30.H10)", "D5+R300 PA_EN\n(U30.T2)", "SW1 RESET\n(R14 4.7k)", "SW2 PROG_B\n(R112 4.7k)"]
    imax = [
        pr["leds"]["D6"]["i_max_ma"],
        pr["leds"]["D2"]["i_max_ma"],
        pr["leds"]["D5"]["total_pin_max_ma"],
        pr["buttons"]["SW1"]["i_max_ma"],
        pr["buttons"]["SW2"]["i_max_ma"],
    ]
    ax2.barh(items, imax, color=GREEN, edgecolor=SLATE, lw=0.8)
    ax2.axvline(12.0, color=BLUE, ls="--", lw=1.2, label="U30 12 mA default drive")
    for i, v in enumerate(imax):
        ax2.text(v + 0.25, i, f"{v:.2f} mA", va="center", fontsize=8, fontweight="bold")
    ax2.set_xlabel("Worst-case current (mA)")
    ax2.set_xlim(0, 14.5)
    ax2.set_title("LED and button currents (all meet)", fontsize=9.5, fontweight="bold")
    ax2.legend(fontsize=7.5, loc="lower right")
    ax2.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio06_leds.png", dpi=180)
    plt.close(fig)


def fig_decoupling(data: dict[str, Any]) -> None:
    """DIO-07: U30 decoupling capacitor counts per rail vs UG483 Table 2-2."""
    dec = data["decoupling"]["rails"]
    rails = ["1V0", "1V8", "3V3D"]
    labels = ["/1V0\n(VCCINT+VCCBRAM)", "/1V8\n(VCCAUX)", "/3V3D\n(VCCO 5 Banks)"]
    fitted = [dec[r]["fitted_fpga"]["total_count"] for r in rails]
    ug483 = [dec[r]["ug483_total"] for r in rails]

    x = np.arange(len(rails))
    w = 0.35
    fig, ax = plt.subplots(figsize=(6.8, 5.0), dpi=180)
    b1 = ax.bar(x - w / 2, fitted, w, label="Fitted on FPGA Sheet",
                color=[GREEN if f >= u else RED for f, u in zip(fitted, ug483)], edgecolor=SLATE, lw=0.8)
    b2 = ax.bar(x + w / 2, ug483, w, label="UG483 Table 2-2 Target (FTG256)", color="#cbd5e1", edgecolor=SLATE, lw=0.8)
    for b in b1:
        h = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, h + 0.5, f"{int(h)}", ha="center", va="bottom", fontsize=9, fontweight="bold")
    for b in b2:
        h = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, h + 0.5, f"{int(h)}", ha="center", va="bottom", fontsize=9, color=SLATE)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylabel("Capacitor Count")
    ax.set_ylim(0, 31)
    ax.set_title("DIO-07: U30 Decoupling Capacitor Count\nvs UG483 Table 2-2 (IO6)", fontsize=10, fontweight="bold")
    ax.legend(fontsize=8.5, loc="upper left")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio07_decoupling.png", dpi=180)
    plt.close(fig)


def _canvas(title: str, figsize=(8.0, 6.0)):
    fig, ax = plt.subplots(figsize=figsize, dpi=180)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_title(title, fontsize=10.5, fontweight="bold", color=SLATE, pad=8)
    return fig, ax


def _wire(ax, x1, y, x2, label="", *, res=None, color=SLATE, bad=False):
    """Horizontal wire with an optional series resistor (box) and a label above."""
    if res is None:
        ax.plot([x1, x2], [y, y], color=color, lw=1.4)
    else:
        xm = (x1 + x2) / 2
        ax.plot([x1, xm - 0.05], [y, y], color=color, lw=1.4)
        ax.plot([xm + 0.05, x2], [y, y], color=color, lw=1.4)
        ax.add_patch(mpatches.Rectangle((xm - 0.05, y - 0.015), 0.10, 0.03, fill=False, ec=BLUE, lw=1.2))
        ax.text(xm, y + 0.022, res, ha="center", va="bottom", fontsize=7, color=BLUE)
    if label and bad:
        ax.text(x1 + 0.01, y + 0.012, label, ha="left", va="bottom", fontsize=7, color=color)
    elif label:
        ax.text((x1 + x2) / 2, y - 0.022, label, ha="center", va="top", fontsize=7, color=color)
    if bad:
        ax.text(x2 - 0.04, y - 0.014, "no TVS", ha="right", va="top", fontsize=7.5, fontweight="bold", color=RED)


def _gnd(ax, x, y, label=""):
    ax.plot([x, x], [y, y - 0.03], color=SLATE, lw=1.3)
    for i, w in enumerate((0.03, 0.02, 0.01)):
        ax.plot([x - w, x + w], [y - 0.03 - 0.012 * i] * 2, color=SLATE, lw=1.3)
    if label:
        ax.text(x, y - 0.075, label, ha="center", va="top", fontsize=7, color=SLATE)


def fig_conn_overstress(data: dict[str, Any]) -> None:
    """DIO-03: the PUDC_B, /PA_EN, /ADF_CE and /MIX_ENBL pull circuits (values from the netlist through overstress.py)."""
    ov = data["overstress"]
    pu, pa = ov["pudc_b"], ov["pa_en_config"]
    en = {e["signal"]: e for e in ov["config_enables"]}
    fig, ax = _canvas("DIO-03: Configuration-time pull circuits on U30\nPUDC_B = GND turns the pad pull-ups on (90 to 330 uA, DS181 p.3)")
    _box(ax, 0.30, 0.06, 0.18, 0.82, "U30 XC7A100T", "Bank 34/35 VCCO\n= /3V3D\n3.234 to 3.366 V\n\nPad pull-ups on\nwhile unconfigured", fontsize=8)
    # PUDC_B
    ax.text(0.02, 0.84, f"PUDC_B (U30.{pu['u30_pin']})", fontsize=8, fontweight="bold", color=SLATE)
    _wire(ax, 0.02, 0.78, 0.30, "", res=f"R70 {pu['r70_value']} ohm")
    ax.text(0.02, 0.70, f"tied low through R70\n({pu['r70_value']} ohm); R69 {pu['r69_value']}", fontsize=7, color=SLATE, ha="left", va="top")
    _gnd(ax, 0.02, 0.78, "")
    rows = [
        ("/PA_EN", en["/PA_EN"], 0.62, f"R300 {pa['r300_ohm']:.0f} ohm", GREEN, f"{en['/PA_EN']['config_voltage_v']:.2f} V max (midpoint {pa['v_cfg_typ_v']:.2f} V)\nVIL max {pa['vil_max_v']:.2f} V: OFF"),
        ("/MIX_ENBL", en["/MIX_ENBL"], 0.38, None, GREEN, f"pulled to {en['/MIX_ENBL']['config_voltage_v']:.3f} V max\nENBL active LOW: disabled"),
        ("/ADF_CE", en["/ADF_CE"], 0.16, None, RED, f"pulled to {en['/ADF_CE']['config_voltage_v']:.3f} V max\nCE active HIGH: on early (P30)"),
    ]
    for name, e, y, res, col, note in rows:
        ax.text(0.52, y + 0.115, f"{name} (U30.{e['u30_pin']})", fontsize=8, fontweight="bold", color=SLATE)
        _wire(ax, 0.48, y, 0.76, "", res=None)
        ax.text(0.52, y + 0.015, note, ha="left", va="bottom", fontsize=6.6, color=col)
        _box(ax, 0.78, y - 0.08, 0.20, 0.16, e["far_end"].split(" (")[0], e["far_end"].split("(")[-1].rstrip(")") if "(" in e["far_end"] else "", ec=col, fc="#f8fafc", title_color=col, fontsize=7.5)
        if res:
            ax.plot([0.56, 0.56], [y, y - 0.04], color=SLATE, lw=1.3)
            ax.add_patch(mpatches.Rectangle((0.545, y - 0.08), 0.03, 0.04, fill=False, ec=BLUE, lw=1.2))
            ax.plot([0.56, 0.56], [y - 0.08, y - 0.10], color=SLATE, lw=1.3)
            ax.text(0.59, y - 0.06, res + "\nto GND", fontsize=7, color=BLUE, va="center")
            if name == "/PA_EN":
                # D5 (LED) in series with R301 to GND, in parallel with R300 (netlist; protection.py)
                xd = 0.725
                ax.plot([xd, xd], [y, y + 0.03], color=SLATE, lw=1.3)
                ax.add_patch(mpatches.Rectangle((xd - 0.015, y + 0.03), 0.03, 0.04, fill=False, ec=BLUE, lw=1.2))
                ax.plot([xd, xd], [y + 0.07, y + 0.092], color=SLATE, lw=1.3)
                ax.add_patch(mpatches.Circle((xd, y + 0.11), 0.018, fill=False, ec=GREEN, lw=1.2))
                ax.plot([xd, xd], [y + 0.128, y + 0.145], color=SLATE, lw=1.3)
                ax.text(xd, y + 0.155, "R301 + D5 (LED) to GND", fontsize=6.4, color=GREEN, ha="center", va="bottom")
        else:
            ax.text(0.52, y - 0.03, "no resistor to GND or rail", fontsize=6.8, color=RED, va="top")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio03_connections.png", dpi=180)
    plt.close(fig)


def fig_conn_usb(data: dict[str, Any]) -> None:
    """DIO-05: U33 FT2232H <-> U30 nets, CON1 and J2 (nets from the netlist through throughput.py)."""
    import textwrap
    usb, sd, j2 = data["throughput"]["usb"], data["throughput"]["sd_card"], data["throughput"]["j2_header"]
    nets = usb["u33_u30_nets"]
    names = [n["net"].split("/")[-1] for n in nets]
    fig, ax = _canvas(f"DIO-05: U33 FT2232H to U30, CON1 and J2\n{len(nets)} signal nets join U33 and U30 directly (CLKOUT 60 MHz to U30.{usb['clkout_u30_pin']})")
    _box(ax, 0.02, 0.50, 0.24, 0.36, "U33 FT2232HL", "Ch A: Sync 245 FIFO\nCh B: MPSSE JTAG\nUSB via J1", fontsize=8)
    _box(ax, 0.74, 0.22, 0.24, 0.64, "U30 XC7A100T", f"Banks 0/14/15\nFIFO D0-7, RXF#, TXE#,\nRD#, WR#, OE#, SIWU\nfw ceiling {usb['fw_max_mbs']:.2f} MB/s (IO4)", fontsize=8)
    ax.plot([0.26, 0.74], [0.68, 0.68], color=SLATE, lw=2.0)
    ax.text(0.50, 0.70, f"{len(nets)} direct nets", ha="center", fontsize=8, fontweight="bold", color=SLATE)
    ax.text(0.50, 0.65, "\n".join(textwrap.wrap(", ".join(names), 46)), ha="center", va="top", fontsize=5.8, color=SLATE)
    _box(ax, 0.02, 0.24, 0.24, 0.20, "CON1 microSD", f"{sd['pullups_present']} of {sd['pullups_expected']} pull-ups\nport unused in fw (IO5)", ec=RED, fc="#fef2f2", title_color=RED, fontsize=7.5)
    ax.plot([0.26, 0.74], [0.34, 0.34], color=RED, lw=1.6)
    ax.text(0.50, 0.36, "SD_CLK/CMD/DAT0-3 to Bank 14, CARD_DETECT to Bank 15", ha="center", fontsize=6.8, color=RED)
    _box(ax, 0.30, 0.03, 0.30, 0.15, "J2 2x8 header", f"{j2['gpio_count']} GPIOs, {j2['active_in_fw']} used in fw", ec=ORANGE, fc="#fffbeb", title_color=ORANGE, fontsize=7.5)
    ax.plot([0.60, 0.74], [0.105, 0.105], color=ORANGE, lw=1.6)
    ax.plot([0.74, 0.74], [0.105, 0.22], color=ORANGE, lw=1.6)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio05_connections.png", dpi=180)
    plt.close(fig)


def fig_conn_esd(data: dict[str, Any]) -> None:
    """DIO-06: J1, CON1 and J2 straight to their ICs with no TVS (paths from the netlist through protection.py)."""
    es = data["protection"]["esd"]
    fig, ax = _canvas("DIO-06: external connectors to their ICs\nNo TVS or ESD clamp on any path (P7)")
    ax.text(0.02, 0.95, "J1 USB-C (5 paths) to U33 (+-2 kV HBM, no IEC 61000-4-2)", fontsize=8, fontweight="bold", color=SLATE)
    y = 0.88
    for pth in es["j1"]["paths"]:
        ax.text(0.02, y, f"J1 {pth['signal']}", fontsize=7, va="center", color=BLUE)
        if "GND" in pth["route"]:
            # CC1/CC2 end in a resistor to GND, not at U33: stop short of the U33 box and draw the ground
            _wire(ax, 0.16, y, 0.62, pth["route"], bad=not pth["tvs"])
            _gnd(ax, 0.62, y, "")
        else:
            _wire(ax, 0.16, y, 0.80, pth["route"], bad=not pth["tvs"])
        y -= 0.082
    _box(ax, 0.80, 0.50, 0.18, 0.40, "U33", "FT2232H\nUSBDP/DM\nVBUS sense", ec=RED, fc="#fef2f2", title_color=RED, fontsize=7.5)
    ax.text(0.02, 0.46, "CON1 microSD (7 paths) to U30 Banks 14/15", fontsize=8, fontweight="bold", color=SLATE)
    ports = sorted({p for q in es["con1"]["paths"] for p in q["u30_pins"]})
    _wire(ax, 0.16, 0.38, 0.80, f"{es['con1']['pins_checked']} nets, direct to U30.{', '.join(ports)}", bad=True)
    ax.text(0.02, 0.38, "CON1", fontsize=7, va="center", color=BLUE)
    ax.text(0.02, 0.26, f"J2 header ({es['j2']['pins_checked']} GPIO paths) to U30 Banks 15/35", fontsize=8, fontweight="bold", color=SLATE)
    _wire(ax, 0.16, 0.18, 0.80, f"{es['j2']['pins_checked']} nets, direct to U30 pins", bad=True)
    ax.text(0.02, 0.18, "J2", fontsize=7, va="center", color=BLUE)
    _box(ax, 0.80, 0.08, 0.18, 0.36, "U30", "XC7A100T\nno ESD rating\nin DS181", ec=RED, fc="#fef2f2", title_color=RED, fontsize=7.5)
    ax.text(0.02, 0.04, f"TVS parts found: J1 {es['j1']['pins_protected']}/{es['j1']['pins_checked']}, CON1 {es['con1']['pins_protected']}/{es['con1']['pins_checked']}, J2 {es['j2']['pins_protected']}/{es['j2']['pins_checked']}", fontsize=7.5, fontweight="bold", color=RED)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio06_connections.png", dpi=180)
    plt.close(fig)


def fig_conn_decoupling(data: dict[str, Any]) -> None:
    """DIO-07: rails to U30 supply groups with fitted vs UG483 required capacitor counts (from decoupling_count.py)."""
    rails = data["decoupling"]["rails"]
    dest = {"1V0": "VCCINT + VCCBRAM", "1V8": "VCCAUX + VCCADC", "3V3D": "VCCO banks 0, 14, 15, 34, 35"}
    fig, ax = _canvas("DIO-07: rails to U30 supply groups\nfitted FPGA-sheet capacitors vs UG483 Table 2-2 (XC7A100T FTG256)")
    _box(ax, 0.68, 0.10, 0.30, 0.78, "U30 XC7A100T", "\n".join(dest.values()), fontsize=8)
    for i, key in enumerate(("1V0", "1V8", "3V3D")):
        r = rails[key]
        y = 0.76 - i * 0.28
        ok = r["status"] == "Meets"
        col = GREEN if ok else RED
        _box(ax, 0.02, y - 0.09, 0.14, 0.18, f"/{key}", "rail", ec=BLUE, fc="#eff6ff", fontsize=8)
        ax.plot([0.16, 0.68], [y, y], color=SLATE, lw=1.6)
        fit = r["fitted_fpga"]
        txt = (f"fitted {fit['total_count']} of {r['ug483_total']} required\n"
               f"HF {fit['hf_count']}/{r['ug483_hf']}  mid {fit['mid_count']}/{r['ug483_mid']}  bulk {fit['bulk_uf']:.0f}/{r['ug483_bulk_uf']:.0f} uF")
        ax.text(0.42, y + 0.02, txt, ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=col)
        ax.text(0.42, y - 0.02, f"{dest[key]}  ({r['status']})", ha="center", va="top", fontsize=7, color=col)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dio07_connections.png", dpi=180)
    plt.close(fig)


def main() -> int:
    if not SURVEY_JSON.is_file():
        print(f"missing {SURVEY_JSON}; run survey.py first", file=sys.stderr)
        return 1
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(SURVEY_JSON.read_text())
    fig_bank_map(data)
    fig_pins_margins(data)
    fig_adc_timing(data)
    fig_overstress(data)
    fig_boot_jtag(data)
    fig_throughput(data)
    fig_protection(data)
    fig_decoupling(data)
    fig_conn_overstress(data)
    fig_conn_usb(data)
    fig_conn_esd(data)
    fig_conn_decoupling(data)
    print(f"wrote 12 figures to {FIG_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
