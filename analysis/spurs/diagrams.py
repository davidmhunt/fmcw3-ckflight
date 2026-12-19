#!/usr/bin/env python3
"""Result charts for `analysis/spurs/` (SPR-01 to SPR-03) -> `build/fig/` (gitignored).

Drawn from `sim/survey.json`; nothing is typed here except labels, row ids, and drawing positions.

    ./run uv run python analysis/spurs/diagrams.py
"""
from __future__ import annotations

import json
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
SURVEY_JSON = HERE / "sim" / "survey.json"
FIG_DIR = HERE / "build" / "fig"

BLUE, ORANGE, RED, GREEN, SLATE, GREY = "#1d4ed8", "#d97706", "#dc2626", "#15803d", "#334155", "#94a3b8"


def _save(fig: plt.Figure, name: str) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, dpi=170, bbox_inches="tight")
    plt.close(fig)


def draw_spr01_frequency_plan(doc: dict) -> None:
    plan = doc["plan"]
    sources = {s["id"]: s for s in plan["sources"]}
    fig, (ax_if, ax_rf) = plt.subplots(2, 1, figsize=(9.2, 5.4), gridspec_kw={"height_ratios": [1.05, 1.0]})

    # --- Top: IF band (0 to 3.1 MHz) ---
    if_lo, if_hi = (x / 1e6 for x in plan["if_band_hz"])
    nyq, goal = plan["decim_nyquist_hz"] / 1e6, plan["if_stretch_hz"] / 1e6
    ax_if.axvspan(if_lo, nyq, color="#dbeafe", alpha=0.65, label=f"As-built decimated IF ({if_lo * 1e3:.0f} kHz - {nyq:g} MHz)")
    ax_if.axvspan(nyq, if_hi, color="#fef3c7", alpha=0.45, label=f"REQ-02 IF ({nyq:g} - {if_hi:g} MHz)")
    ax_if.axvspan(if_hi, goal, color="#f1f5f9", alpha=0.65, label=f"Stretch goal ({if_hi:g} - {goal:g} MHz)")
    ax_if.axvline(nyq, color=BLUE, ls="--", lw=1.0)
    ax_if.axvline(if_hi, color=ORANGE, ls="--", lw=1.0)
    ax_if.axvline(goal, color=GREY, ls=":", lw=1.0)

    # Buck fundamental spread (0.95..1.25 MHz) and 2nd harmonic (1.90..2.50 MHz)
    b17 = sources["buck_u17"]
    ax_if.barh(3.15, (b17["f_max_hz"] - b17["f_min_hz"]) / 1e6, left=b17["f_min_hz"] / 1e6, height=0.42, color=RED, alpha=0.75)
    ax_if.barh(3.15, (2 * b17["f_max_hz"] - 2 * b17["f_min_hz"]) / 1e6, left=2 * b17["f_min_hz"] / 1e6, height=0.42, color=RED, alpha=0.45)
    ax_if.text(b17["f_nom_hz"] / 1e6, 3.45, f"Bucks U17-U19 n=1 ({b17['f_min_hz'] / 1e6:.2f}-{b17['f_max_hz'] / 1e6:.2f} MHz)", ha="center", va="bottom", fontsize=8, color=RED, fontweight="bold")
    ax_if.text(2.2 * b17["f_nom_hz"] / 1e6, 2.65, f"n=2 ({2 * b17['f_min_hz'] / 1e6:.2f}-{2 * b17['f_max_hz'] / 1e6:.2f} MHz)", ha="center", va="top", fontsize=8, color=RED)

    # Buck-to-buck beat (0..0.3 MHz)
    bb = sources["buck_beat"]
    ax_if.barh(2.3, bb["f_max_hz"] / 1e6, left=0.0, height=0.42, color=ORANGE, alpha=0.8)
    ax_if.text(0.34, 2.3, f"Buck-to-buck beat |f_i - f_j| (0-{bb['f_max_hz'] / 1e3:.0f} kHz)", va="center", fontsize=8, color=SLATE)

    # 480 MHz USB PLL drift and leakage beat (worst)
    d480 = sources["ft2232h_pll_480m"]["harmonics_if"][0]["drift_hz"] / 1e6
    ax_if.plot([d480], [1.5], marker="o", color=BLUE, ms=6)
    ax_if.text(0.08, 1.5, f"480 MHz USB PLL drift ({d480 * 1e3:.1f} kHz)", va="center", fontsize=8, color=BLUE)
    leak_w_mhz = sources["tx_rx_leakage_beat"]["f_max_hz"] / 1e6
    ax_if.plot([leak_w_mhz], [0.9], marker="D", color=GREEN, ms=6)
    ax_if.text(leak_w_mhz + 0.05, 0.9, f"Leakage beat worst ({leak_w_mhz*1e3:.1f} kHz)", va="center", fontsize=8, color=GREEN)

    # Chirp PRF comb (9.091 kHz)
    prf_mhz = sources["prf_asbuilt"]["f_nom_hz"] / 1e6
    xs_prf = np.arange(3 * prf_mhz, 2.0, 5 * prf_mhz)
    ax_if.vlines(xs_prf, 0.05, 0.45, color=SLATE, alpha=0.5, lw=0.8)
    ax_if.text(1.05, 0.25, f"Chirp PRF comb ({prf_mhz*1e3:.2f} kHz harmonics, every 5th shown)", va="center", fontsize=8, color=SLATE)

    ax_if.set_xlim(0, 3.1)
    ax_if.set_ylim(0, 4.1)
    ax_if.set_yticks([])
    ax_if.set_xlabel("IF / Decimated Frequency (MHz)", fontsize=9)
    ax_if.set_title("SPR-01 (a) IF & Decimator Band: Buck Spread, Inter-Buck Beat, USB Drift, Leakage & PRF", fontsize=10, fontweight="bold")
    ax_if.legend(loc="center right", bbox_to_anchor=(1.0, 0.42), fontsize=7.5, framealpha=0.9)
    ax_if.grid(axis="x", ls=":", alpha=0.4)

    # --- Bottom: RF Band (5.15 to 6.05 GHz) ---
    a0, a1 = (x / 1e9 for x in plan["chirp_asbuilt_hz"])
    p0, p1 = (x / 1e9 for x in plan["chirp_planning_hz"])
    i0, i1 = (x / 1e9 for x in plan["ism_band_hz"])
    ax_rf.axvspan(a0, a1, color="#f1f5f9", alpha=0.9, label=f"As-built chirp ({a0:.2f} - {a1:.2f} GHz)")
    ax_rf.axvspan(p0, p1, color="#fef3c7", alpha=0.55, label=f"Planning / REQ-01 chirp ({p0:.2f} - {p1:.2f} GHz)")
    ax_rf.axvspan(i0, i1, color="#fee2e2", alpha=0.6, label=f"ISM RF band ({i0:.3f} - {i1:.3f} GHz)")

    rf_specs = [
        ("y2_u6_fpga_40m", 3.2, BLUE, "40 MHz (Y2/U6/FPGA)"),
        ("fpga_microblaze_100m", 2.5, RED, "100 MHz (MicroBlaze)"),
        ("ft2232h_clkout_60m", 1.8, ORANGE, "60 MHz (FT2232H)"),
        ("ft2232h_pll_480m", 1.1, GREEN, "480 MHz (USB PLL)"),
        ("usb_y1_12m", 0.4, GREY, "12 MHz (Y1)"),
    ]
    for sid, yv, col, lbl in rf_specs:
        hits = [h["f_hz"] / 1e9 for h in sources[sid]["rf_chirp_asbuilt_hits"]]
        ax_rf.vlines(hits, yv - 0.22, yv + 0.22, color=col, lw=1.6 if sid != "usb_y1_12m" else 0.8)
        ax_rf.text(a0 - 0.04, yv, lbl, ha="right", va="center", fontsize=8, color=col, fontweight="bold")

    ax_rf.set_xlim(a0 - 0.28, a1 + 0.05)
    ax_rf.set_ylim(0, 3.8)
    ax_rf.set_yticks([])
    ax_rf.set_xlabel("RF Frequency (GHz)", fontsize=9)
    ax_rf.set_title("SPR-01 (b) RF & Chirp Bands: Clock/USB/FPGA Harmonics Crossing Chirp and ISM Band", fontsize=10, fontweight="bold")
    ax_rf.legend(loc="upper center", bbox_to_anchor=(0.5, -0.3), ncol=3, fontsize=7.5, framealpha=0.9)
    ax_rf.grid(axis="x", ls=":", alpha=0.4)

    _save(fig, "spr01_frequency_plan.png")


def draw_spr02_spur_levels(doc: dict) -> None:
    lv = doc["levels"]
    pub_sorted = sorted(lv["published"], key=lambda x: x["margin_worst_db"])
    fig, ax = plt.subplots(figsize=(9.2, 5.6))
    y = np.arange(len(pub_sorted))
    ax.hlines(y, [r["typ_dbm"] for r in pub_sorted], [r["worst_dbm"] for r in pub_sorted], color=SLATE, lw=2.0, alpha=0.7)
    for i, r in enumerate(pub_sorted):
        ax.scatter([r["typ_dbm"]], [i], color=RED if r["over_at_typ"] else BLUE, s=42, zorder=3)
        ax.scatter([r["worst_dbm"]], [i], color=RED if r["over_at_typ"] else (ORANGE if r["over_at_worst"] else GREEN), marker="D", s=42, zorder=4)
        ax.scatter([r["limit_typ_dbm"]], [i], color="black", marker="|", s=160, zorder=5)
        ax.scatter([r["limit_worst_dbm"]], [i], color="black", marker="x", s=36, zorder=5)
    ax.scatter([], [], color=BLUE, s=42, label="Typical level (under its floor)")
    ax.scatter([], [], color=RED, s=42, label="Over its floor at typical (circle and diamond)")
    ax.scatter([], [], color=ORANGE, marker="D", s=42, label="Worst level over its floor only at worst")
    ax.scatter([], [], color=GREEN, marker="D", s=42, label="Worst level under its floor")
    ax.scatter([], [], color="black", marker="|", s=160, label="Bin floor at the typical fold")
    ax.scatter([], [], color="black", marker="x", s=36, label="Bin floor at the worst fold")
    ax.set_yticks(y)
    ax.set_yticklabels([r["id"] for r in pub_sorted], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Decimated in-band spur level at the antenna port (dBm)", fontsize=9)
    ax.set_title(f"SPR-02: Published Supply-Tone Spurs vs the Bin Floor at Their Own Fold (T = {lv['limit_basis']['ramp_s'] * 1e6:.0f} us)", fontsize=10, fontweight="bold")
    ax.set_xlim(min(r["typ_dbm"] for r in pub_sorted) - 12, max(r["worst_dbm"] for r in pub_sorted) + 12)
    ax.grid(axis="x", ls=":", alpha=0.4)
    ax.legend(loc="lower right", fontsize=7.5, framealpha=0.92)
    _save(fig, "spr02_spur_levels.png")


def draw_spr03_tx_harmonics(doc: dict) -> None:
    rows = doc["harmonics"]["rows"]
    fig, ax = plt.subplots(figsize=(9.0, 5.0))
    short = {"spr03_fcc_15247_2f0": "15.247(d) dBc", "spr03_fcc_15247_2f0_restricted": "15.247(d) via 15.209(a)", "spr03_fcc_15249_2f0_0dbi": "15.249 harmonic, 0 dBi",
             "spr03_fcc_15249_2f0_18dbi": "15.249 harmonic, placeholder gain", "spr03_fcc_15249_fund": "15.249 fundamental", "spr03_fcc_15247_b3": "15.247(b)(3)",
             "spr03_fcc_15247_b4": "15.247(b)(4)", "spr03_etsi_300440_fund": "ETSI EN 300 440"}
    # the chart shows the margin (limit - level) per row: negative is over, typical and worst corner
    y = np.arange(len(rows))
    h = 0.34
    mt = [r["margin"] for r in rows]
    mw = [r["margin_worst"] for r in rows]
    ax.barh(y - h / 2, mt, height=h, color=[GREEN if m >= 0 else RED for m in mt], alpha=0.85, label="Margin at typical (limit minus level, dB)")
    ax.barh(y + h / 2, mw, height=h, color=[GREEN if m >= 0 else ORANGE for m in mw], alpha=0.55, label="Margin at the high / worst corner (dB)")
    for i, r in enumerate(rows):
        ax.text(max(mt[i], mw[i], 0) + 1.0, i, f"{r['margin']:+.1f} / {r['margin_worst']:+.1f} dB", va="center", fontsize=8, fontweight="bold")
    ax.axvline(0, color=SLATE, lw=1.0)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{short.get(r['id'], r['id'])}\n({r['frequency_ghz']:g} GHz, {r['unit']})" for r in rows], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Margin to the cited limit, if that rule applies (dB; negative = over)", fontsize=9)
    ax.set_title("SPR-03: TX 2nd Harmonic and Fundamental vs Each Cited Text ('if this rule applies')", fontsize=10, fontweight="bold")
    xs = mt + mw
    ax.set_xlim(min(xs) - 6, max(xs + [0]) + 14)
    ax.grid(axis="x", ls=":", alpha=0.4)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, fontsize=8, framealpha=0.92)
    _save(fig, "spr03_tx_harmonics.png")


def main() -> int:
    doc = json.loads(SURVEY_JSON.read_text())
    draw_spr01_frequency_plan(doc)
    draw_spr02_spur_levels(doc)
    draw_spr03_tx_harmonics(doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
