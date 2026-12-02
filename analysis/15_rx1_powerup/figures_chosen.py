"""Figures, tables and facts of the 1-RX power-up report with the chosen set F1c, F3a, F4e (rx1-05 step 7).

Called by figures.py (which keeps the 2026-11-25 "before" tables other analyses read). Reads only files on record:
sim/chosen.json (chosen_sim.py), sim/clock.json (clock_sim.py), sim/clock_jitter.json (clock_jitter.py),
sim/powerup.json (the 2026-11-25 run, "before"), sequence.csv, place_chosen.csv, route_chosen.csv,
parts/rx1_changes.csv, parts/final_parts.csv and, headless, kicad-1rx/fmcw3_1rx.kicad_pcb (board_geom.py).
Writes into build/ (names are the ones deck.yaml and writeup.md use):

    power_tree.png, timeline_up.png, timeline_down.png, f1c_result.png, sup_place_bottom.png,
    sup_place_top.png, f3a_place.png, f4e_place.png, removal_chosen.png, clk_ss.png, jitter_snr.png
    adc_needs.csv, fpga_needs.csv, order_on_chosen.csv, order_off_chosen.csv, ramps.csv, pins_after.csv,
    cases_chosen.csv, sets_chosen.csv, vpgmin.csv, placement.csv, sup_options.csv, records.csv,
    clk_ss.csv, clk_ends.csv, jitter.csv, matter.csv, declined.csv, assumptions.csv, lay03_chosen.csv
    facts: numbers and md_* tables for writeup.md (returned to figures.py)
"""
from __future__ import annotations

import csv
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = HERE / "build"
SIMD = HERE / "sim"
NAVY, RED, GREEN, GREY, AMBER, BLUE = "#012169", "#c62828", "#2e7d32", "#8a8f98", "#b26a00", "#1565c0"
ROLE = {"fpga": "#fde0c5", "adc": "#d6e6fb", "rf": "#e8e8e8", "in": "#ffffff", "fix": "#d8eed8"}
EDGE = {"fpga": "#c86b00", "adc": "#1565c0", "rf": "#777777", "in": "#333333", "fix": "#2e7d32"}
RAIL_COL = {"3V0": "#c0392b", "3V3A": "#e67e22", "1V8": "#2e7d4f", "3V3D": "#2980b9", "1V0": "#8e44ad",
            "3V8": "#7f8c8d", "5V6": "#34495e", "12V": "#000000"}
TRACE = {"12V": "v12", "3V8": "v3v8", "5V6": "v5v6", "1V0": "v1v0", "3V0": "v3v0", "3V3A": "v3v3a",
         "1V8": "v1v8", "3V3D": "v3v3d"}
PINS = ("vinp", "vinn", "clk", "pdwn")
PIN_NAME = {"vinp": "VIN+", "vinn": "VIN-", "clk": "CLK", "pdwn": "PDWN"}
PIN_DIODE = {"vinp": "D8A", "vinn": "D8B", "clk": "D9A", "pdwn": "D9B"}
I_LIMIT_UA = 10.0                      # logic input current of adi-ad9237-datasheet p.4 Table 2: the pass mark
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})


# ------------------------------------------------------------------------------------------ helpers
def write_csv(name, header, rows):
    with open(BUILD / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def md_table(header, rows, widths):
    """Pipe table whose dashes carry the relative column widths (pandoc wraps the cells by them)."""
    esc = lambda c: str(c).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    sep = "|" + "|".join("-" * max(int(w * 100), 3) for w in widths) + "|"
    return "\n".join(["| " + " | ".join(esc(h) for h in header) + " |", sep] +
                     ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows])


def g3(x):
    return f"{x:.3g}"


def small(x, floor, unit_note="<"):
    """g3 of x, or '<floor' when x is under it (a number like 1.98e-06 reads as noise)."""
    return f"{unit_note}{floor:g}" if abs(x) < floor else g3(x)


def span(a, nd=2):
    """'lo to hi' of a (lo, hi) pair, one number when they agree at this precision."""
    lo, hi = f"{a[0]:.{nd}f}", f"{a[1]:.{nd}f}"
    return lo if lo == hi else f"{lo} to {hi}"


def sv(x, nd=3):
    return f"{x:+.{nd}f}"


def case_label(tag):
    p = tag.split("_")
    s17 = "3.2" if p[0] == "u17f" else "5.4"
    s18 = "3.2" if p[1] == "u18f" else "5.4"
    ld = "0.1" if p[2] == "ldof" else "0.3"
    mode = "one-way U39" if tag.endswith("nosink") else "TI U39"
    return f"U17 {s17}, U18 {s18} ms, LDO {ld} ms, IF {'0' if p[3] == 'if0' else 'FS'}, {mode}"


def corner_of(tag):
    return "_".join(tag.split("_")[:3])


def load():
    d = {"c": json.loads((SIMD / "chosen.json").read_text()),
         "clk": json.loads((SIMD / "clock.json").read_text()),
         "jit": json.loads((SIMD / "clock_jitter.json").read_text()),
         "b": json.loads((SIMD / "powerup.json").read_text())}
    d["seq"] = list(csv.DictReader(open(HERE / "sequence.csv")))
    d["place"] = list(csv.DictReader(open(HERE / "place_chosen.csv")))
    d["route"] = list(csv.DictReader(open(HERE / "route_chosen.csv")))
    d["changes"] = list(csv.DictReader(open(ROOT / "parts" / "rx1_changes.csv")))
    d["final"] = list(csv.DictReader(open(ROOT / "parts" / "final_parts.csv")))
    return d


# ------------------------------------------------------------------------------------------ figures
def box(ax, x, y, w, h, title, sub, role):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", fc=ROLE[role],
                                ec=EDGE[role], lw=1.6))
    ax.text(x + 0.12, y + h - 0.12, title, ha="left", va="top", fontsize=10.5, fontweight="bold", color="#222222")
    ax.text(x + 0.12, y + 0.1, sub, ha="left", va="bottom", fontsize=8.6, color="#444444")


def arrow(ax, p, q, color, ls="-", lw=1.4, rad=0.0):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=11, color=color, lw=lw, ls=ls,
                                 connectionstyle=f"arc3,rad={rad}", zorder=3))


def power_tree(out):
    fig, ax = plt.subplots(figsize=(14.5, 6.4))
    W, H = 2.55, 0.78
    LX = 10.7
    box(ax, 0.0, 4.0, 1.7, 1.0, "12 V in", "CON2 barrel jack", "in")
    first = {"U17": (2.6, 8.9, "U17 buck -> 1V0", "EN = 12 V", "fpga"),
             "U18": (2.6, 4.9, "U18 buck -> 3V8", "EN = 12 V", "in"),
             "U19": (2.6, 1.55, "U19 buck -> 5V6", "EN = 12 V", "rf"),
             "U21": (2.6, 0.25, "U21 LDO -> 10V", "ON = 12 V", "rf")}
    for k, (x, y, t, s, r) in first.items():
        box(ax, x, y, W, H, t, s, r)
        arrow(ax, (1.7, 4.5), (x, y + H / 2), "#555555")
    sec = {"U39": (6.6, 7.65, "U39 LDO -> 3V0 (ADC)", "EN = 3V8 (starts with its input)", "adc"),
           "U24": (6.6, 6.5, "U24 LDO -> 3V3A", "EN = 3V0 ADC rail (R993)", "adc"),
           "U23": (6.6, 5.35, "U23 LDO -> 1V8", "EN = 3V0 (R996) and U50", "fpga"),
           "U25": (6.6, 4.2, "U25 LDO -> 3V3D", "EN = U23 power-good", "fpga"),
           "U20": (6.6, 2.9, "U20 LDO -> 3V0 (RF)", "EN = 3V8", "rf"),
           "U22": (6.6, 1.55, "U22 LDO -> 5V", "EN = 5V6", "rf")}
    for k, (x, y, t, s, r) in sec.items():
        box(ax, x, y, W + 0.35, H, t, s, r)
    for k in ("U39", "U24", "U23", "U25", "U20"):
        x, y = sec[k][:2]
        arrow(ax, (2.6 + W, 4.9 + H / 2), (x, y + H / 2), "#9aa0a6", lw=1.0)
    arrow(ax, (2.6 + W, 1.55 + H / 2), (6.6, 1.55 + H / 2), "#9aa0a6", lw=1.0)
    xr = 6.6 + W + 0.35
    arrow(ax, (xr, 7.65 + 0.2), (xr, 6.5 + H - 0.1), NAVY, ls="--", rad=-0.6, lw=1.6)
    arrow(ax, (xr, 7.65 + 0.1), (xr, 5.35 + H - 0.1), NAVY, ls="--", rad=-0.55, lw=1.6)
    ax.text(xr + 0.62, 7.25, "EN", color=NAVY, fontsize=9.5, fontweight="bold")
    arrow(ax, (xr, 5.35 + 0.15), (xr, 4.2 + H - 0.1), GREEN, ls="--", rad=-0.6, lw=1.6)
    ax.text(xr + 0.42, 4.85, "PG", color=GREEN, fontsize=9.5, fontweight="bold")
    # F1c: the supervisor U50 reads 1V0 and holds the U23 EN node low
    box(ax, 2.6, 6.75, W, 1.0, "U50 TPS3808G09 (F1c)", "SENSE = 1V0, VDD = 3V8,\nRESET holds U23 EN low", "fix")
    arrow(ax, (3.9, 8.9), (3.9, 7.75), GREEN, ls="-", lw=1.8)
    ax.text(4.0, 8.25, "1V0 > 0.84 V", color=GREEN, fontsize=8.6, va="center")
    arrow(ax, (2.6 + W, 7.1), (6.6, 5.35 + 0.55), GREEN, ls="-", lw=1.8, rad=-0.25)
    ax.text(5.2, 6.15, "RESET\n(open drain)", color=GREEN, fontsize=8.6, ha="center",
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9))
    loads = [(8.9, "1V0 -> FPGA VCCINT, VCCBRAM (U30)", "fpga", True),
             (7.65, "ADC AVDD (U8 AD9237); D8, D9 clamp\nVIN, CLK, PDWN to this rail", "adc", False),
             (6.5, "PLL U1 (ADF4158), IF op-amp U45", "adc", False),
             (5.35, "FPGA VCCAUX (U30)", "fpga", False),
             (4.2, "FPGA VCCO, ADC DRVDD, clock U6,\nUSB U33, flash U40, EEPROM U32, SD, J2", "fpga", False),
             (2.9, "VCO U10, LO amp U9, RF amp U11", "rf", False),
             (1.55, "PA U14 (via FB4), mixer U29,\nPLL charge pump U1", "rf", False),
             (0.25, "op-amp U7 (TLV172)", "rf", True)]
    for y, t, r, from_first in loads:
        x0 = 2.6 + W if from_first else 6.6 + W + 0.35
        arrow(ax, (x0, y + H / 2), (LX - 0.05, y + H / 2), "#9aa0a6", lw=1.0)
        ax.text(LX, y + H / 2, t, va="center", fontsize=9.5, color=EDGE[r], fontweight="bold")
    lx, ly = 0.0, 10.55
    for i, (lab, col, ls) in enumerate([("feeds power", "#9aa0a6", "-"), ("enable (EN) chain", NAVY, "--"),
                                        ("power-good (PG) chain", GREEN, "--"), ("F1c supervisor", GREEN, "-")]):
        ax.plot([lx + i * 3.1, lx + i * 3.1 + 0.5], [ly, ly], color=col, ls=ls, lw=2)
        ax.text(lx + i * 3.1 + 0.6, ly, lab, va="center", fontsize=9)
    for i, (lab, r) in enumerate([("FPGA rails", "fpga"), ("ADC and its analog front end", "adc"),
                                  ("RF and other, no order needed", "rf"), ("F1c part", "fix")]):
        ax.add_patch(FancyBboxPatch((lx + i * 3.6, ly - 0.5), 0.35, 0.25, boxstyle="round,pad=0.01",
                                    fc=ROLE[r], ec=EDGE[r]))
        ax.text(lx + i * 3.6 + 0.45, ly - 0.38, lab, va="center", fontsize=9)
    ax.set_xlim(-0.1, 14.3)
    ax.set_ylim(0.1, 10.8)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


RAILS = [("12V", "12 V in", "in"), ("1V0", "1V0  FPGA core (U17)", "fpga"), ("3V8", "3V8  LDO input (U18)", "in"),
         ("5V6", "5V6  RF input (U19)", "rf"), ("3V0", "3V0  ADC AVDD (U39)", "adc"),
         ("3V3A", "3V3A  PLL, IF op-amp (U24)", "adc"), ("1V8", "1V8  FPGA VCCAUX (U23)", "fpga"),
         ("3V3D", "3V3D  FPGA I/O, ADC DRVDD, clock (U25)", "fpga")]


def timeline(cases, out, t_off, down=False):
    fig, ax = plt.subplots(figsize=(12.0, 4.7))
    for i, (k, lab, r) in enumerate(RAILS):
        y = len(RAILS) - 1 - i
        if down:
            a = [c["falls"][k]["t_fall90_ms"] for c in cases]
            b = [c["falls"][k]["t_fall10_ms"] for c in cases]
        else:
            a = [c["rails"][k]["t_start_ms"] for c in cases]
            b = [c["rails"][k]["t_up90_ms"] for c in cases]
        if any(v is None for v in b):
            x_end = t_off + 6.5
            x0 = min(v for v in a if v is not None)
            ax.barh(y, x_end - x0, left=x0, height=0.55, color="#eeeeee", ec=EDGE[r], lw=1.2)
            ax.text(x0 + 0.3, y, "falls slowly (bulk capacitors, no load once the regulators stop)", va="center",
                    fontsize=8.5, color="#444444")
            continue
        lo, hi = min(a), max(b)
        ax.barh(y, hi - lo, left=lo, height=0.55, color=ROLE[r] if r != "in" else "#eeeeee", ec=EDGE[r], lw=1.2)
        ax.plot([min(b), max(b)], [y, y], color=EDGE[r], lw=4, solid_capstyle="butt")
        ax.text(hi + 0.15, y, f"{min(a):.1f} to {max(b):.1f} ms", va="center", fontsize=8.5, color="#444444")
    ax.set_yticks(range(len(RAILS)), [lab for _, lab, _ in RAILS][::-1])
    if down:
        ax.set_xlabel(f"ms after power-up start; 12 V removed at {t_off:g} ms. Bar: 90 % to 10 % in any corner; "
                      "dark: spread of the 10 % point")
        ax.axvline(t_off, color=RED, ls="--", lw=1)
        ax.text(t_off + 0.05, len(RAILS) - 0.4, "12 V removed", color=RED, fontsize=9)
        ax.set_xlim(t_off - 0.3, max((c["falls"][k]["t_fall10_ms"] or 0) for c in cases for k, _, _ in RAILS[1:]) + 3.0)
    else:
        en = [c["t_3v0_en_ms"] for c in cases]
        rel = [c["t_u23_en_ms"] for c in cases]
        ax.axvspan(min(en), max(en), color="#d6e6fb", alpha=0.5, lw=0, zorder=0)
        ax.text((min(en) + max(en)) / 2, len(RAILS) - 0.45, "3V0 reaches\nthe EN level", ha="center", fontsize=8.5,
                color=NAVY)
        ax.axvspan(min(rel), max(rel), color="#d8eed8", alpha=0.7, lw=0, zorder=0)
        ax.text((min(rel) + max(rel)) / 2, len(RAILS) - 0.45, "U50 releases\nU23 EN", ha="center", fontsize=8.5,
                color=GREEN)
        ax.set_xlabel("ms after 12 V starts to rise. Bar: start to 90 % across the corners; dark: spread of the 90 % point")
        ax.set_xlim(0, max(c["rails"]["3V3D"]["t_up90_ms"] for c in cases) + 4.5)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


def axes_for(c, which, t_off):
    n = len(c["traces"][which]["v3v0"])
    p = c["params"]
    t0, t1 = (0, p["t_off"] - 1) if which == "up" else (p["t_off"] - 0.5, p["tstop"])
    return [t0 + (t1 - t0) * i / (n - 1) for i in range(n)]


def f1c_result(cases, fast, slow, out, t_off):
    fig, axs = plt.subplots(2, 2, figsize=(12.0, 5.6))
    for j, (k, name) in enumerate(((fast, "fast"), (slow, "slow"))):
        c = cases[k]
        ax = axs[0][j]
        t = axes_for(c, "up", t_off)
        tr = c["traces"]["up"]
        for lab, key, col in (("1V0", "v1v0", RAIL_COL["1V0"]), ("3V8", "v3v8", RAIL_COL["3V8"]),
                              ("U23 EN node", "en23", NAVY), ("1V8", "v1v8", RAIL_COL["1V8"]),
                              ("3V3D", "v3v3d", RAIL_COL["3V3D"])):
            ax.plot(t, tr[key], color=col, lw=1.4, ls="--" if key == "en23" else "-", label=lab)
        ax.axhline(0.84, color=GREY, ls=":", lw=0.9)
        ax.text(29, 0.9, "VIT 0.84 V", fontsize=7, color=GREY, ha="right")
        ax.axvline(c["t_1v0_vit_ms"], color=GREY, ls=":", lw=0.9)
        ax.annotate("", xy=(c["t_u23_en_ms"], 3.55), xytext=(c["t_1v0_vit_ms"], 3.55),
                    arrowprops=dict(arrowstyle="<->", color=GREEN, lw=1.4))
        ax.text((c["t_1v0_vit_ms"] + c["t_u23_en_ms"]) / 2, 3.62, f"{c['t_u23_en_ms'] - c['t_1v0_vit_ms']:.1f} ms (CT open)",
                color=GREEN, fontsize=8, ha="center")
        ax.set_xlim(0, 31)
        ax.set_ylim(-0.1, 4.1)
        ax.set_title(f"Power-up, {name} corner: {case_label(k)}", fontsize=8.5, color=NAVY)
        ax.set_xlabel("ms")
        ax.set_ylabel("V")
        ax.legend(fontsize=7, ncol=3, loc="center", bbox_to_anchor=(0.5, 0.55))
        ax = axs[1][j]
        t = axes_for(c, "down", t_off)
        tr = c["traces"]["down"]
        for lab, key, col in (("1V0", "v1v0", RAIL_COL["1V0"]), ("U23 EN node", "en23", NAVY),
                              ("1V8", "v1v8", RAIL_COL["1V8"]), ("3V3D", "v3v3d", RAIL_COL["3V3D"]),
                              ("3V0", "v3v0", RAIL_COL["3V0"])):
            ax.plot(t, tr[key], color=col, lw=1.4, ls="--" if key == "en23" else "-", label=lab)
        ax.axhline(0.84, color=GREY, ls=":", lw=0.9)
        ax.set_xlim(t_off - 0.5, t_off + 9)
        ax.set_title("12 V removal: U50 pulls the U23 EN node low when 1V0 is under 0.84 V", fontsize=8.5, color=NAVY)
        ax.set_xlabel("ms")
        ax.set_ylabel("V")
        ax.legend(fontsize=7, ncol=3, loc="upper right")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


def removal_chosen(c, tag, out, t_off, before_ma):
    p = c["params"]
    tr = c["traces"]["down"]
    t = axes_for(c, "down", t_off)
    xl = (t_off - 0.5, t_off + 6.5)
    fig, axs = plt.subplots(2, 2, figsize=(12.0, 5.8))
    ax = axs[0][0]
    for r in ("12V", "3V8", "1V0", "3V0", "3V3A", "1V8", "3V3D"):
        ax.plot(t, tr[TRACE[r]], color=RAIL_COL[r], lw=1.3, label=r)
    ax.set_xlim(*xl)
    ax.set_title("Rails", fontsize=9, color=NAVY)
    ax.legend(fontsize=7, ncol=4, loc="upper right")
    ax.set_ylabel("V")
    ax = axs[0][1]
    ax.plot(t, [a + 0.3 for a in tr["v3v0"]], color="k", ls="--", lw=1.0, label="AVDD + 0.3 V")
    ax.plot(t, tr["clk"], color=RAIL_COL["3V3D"], lw=1.4, label="CLK")
    ax.plot(t, tr["pdwn"], color="#16a085", lw=1.2, ls="-.", label="PDWN")
    ax.plot(t, tr["pinp"], color=RAIL_COL["3V3A"], lw=1.2, label="VIN+")
    ax.set_xlim(*xl)
    ax.set_title("Pins against AVDD + 0.3 V", fontsize=9, color=NAVY)
    ax.legend(fontsize=7, loc="upper right")
    ax.set_ylabel("V")
    ax = axs[1][0]
    # the saved traces round the AD9237 clamp currents to zero (nanoamps), so the panel gives the peaks of the summary
    pk = c["pins"]
    for j, (key, lab) in enumerate((("vinp", "VIN+"), ("clk", "CLK"), ("pdwn", "PDWN"))):
        before = before_ma[key] * 1e6
        after = max(pk[key]["down"]["i_clamp_up_peak_ma"], abs(pk[key]["down"]["i_clamp_dn_peak_ma"])) * 1e6
        ax.bar(j - 0.18, before, 0.34, color=RED, label="before (2026-11-25)" if j == 0 else None)
        ax.bar(j + 0.18, after, 0.34, color=GREEN, label="chosen set" if j == 0 else None)
        ax.text(j - 0.18, before * 1.4, f"{before / 1e6:.3g} mA", ha="center", fontsize=7.5)
        ax.text(j + 0.18, max(after, 1e-3) * 1.4, f"{after:.3g} nA", ha="center", fontsize=7.5)
    ax.set_yscale("log")
    ax.set_ylim(1e-3, 1e9)
    ax.axhline(I_LIMIT_UA * 1e3, color="k", ls="--", lw=1.0)
    ax.text(2.45, I_LIMIT_UA * 1e3 * 1.5, "10 uA (adi-ad9237-datasheet p.4)", ha="right", fontsize=7.5)
    ax.set_xticks(range(3), ["VIN+", "CLK", "PDWN"])
    ax.set_title("Peak current into the AD9237 clamp diodes (nA, log)", fontsize=9, color=NAVY)
    ax.legend(fontsize=7, loc="upper right")
    ax.set_ylabel("nA")
    ax = axs[1][1]
    for key, lab, col in (("i_D8A", "D8A (VIN+)", RAIL_COL["3V3A"]), ("i_D8B", "D8B (VIN-)", "#d35400"),
                          ("i_D9A", "D9A (CLK)", RAIL_COL["3V3D"]), ("i_D9B", "D9B (PDWN)", "#16a085")):
        ax.plot(t, [v for v in tr[key]], color=col, lw=1.3, label=lab)
    ax.set_xlim(*xl)
    ax.set_title("Current through the BAT54C (mA; IF max 200 mA, nexperia-bat54-datasheet p.2)", fontsize=9, color=NAVY)
    ax.legend(fontsize=7, loc="upper right")
    ax.set_ylabel("mA")
    for a in axs.flat:
        if a is not axs[1][0]:
            a.set_xlabel("ms")
    fig.suptitle(f"12 V removed at {t_off:g} ms, chosen set, {case_label(tag)}", fontsize=9.5, color=NAVY)
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


# ------------------------------------------------------------------------------------------ board close-ups
def pcbnew_python():
    for exe in (sys.executable, "/usr/bin/python3", shutil.which("python3") or ""):
        if exe and subprocess.run([exe, "-c", "import pcbnew"], capture_output=True).returncode == 0:
            return exe
    raise SystemExit("figures_chosen.py: no Python with pcbnew found (KiCad 10 natively, or the fmcw3-tools image): "
                     "run through ./run")


def board_geometry():
    pcb = ROOT / "kicad-1rx" / "fmcw3_1rx.kicad_pcb"
    script = ROOT / "analysis" / "13_parts_final" / "board_geom.py"
    out = BUILD / "geom_1rx.json"
    if not out.is_file() or out.stat().st_mtime < max(pcb.stat().st_mtime, script.stat().st_mtime):
        r = subprocess.run([pcbnew_python(), str(script), str(pcb), str(out)], capture_output=True, text=True)
        if r.returncode or not out.is_file():
            raise SystemExit(f"board_geom.py failed on {pcb}: {r.stderr.strip()[-400:]}")
    g = json.loads(out.read_text())
    g["by_ref"] = {f["ref"]: f for f in g["footprints"]}
    return g


def draw_board(ax, g, hot, xlim, ylim, extra=()):
    xs = [p[0] for p in g["outline"]]
    ys = [p[1] for p in g["outline"]]
    ax.fill(xs, ys, color="#f7f8fa", zorder=0)
    ax.plot(xs + xs[:1], ys + ys[:1], color="#555555", lw=1.2, zorder=1)
    for f in g["footprints"]:
        if not f["pads"]:
            continue
        ref = f["ref"]
        hh, ee = ref in hot, ref in extra
        inside = xlim[0] - 3 < f["x"] < xlim[1] + 3 and ylim[0] - 3 < f["y"] < ylim[1] + 3
        for x0, y0, x1, y1 in f["pads"]:
            col = RED if hh else ("#e8a317" if ee else ("#e6e8ec" if f["bottom"] else "#b9bec7"))
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, color=col, lw=0, zorder=3 if hh or ee else 2))
        if inside and (hh or ee or not f["bottom"]) and xlim[0] < f["x"] < xlim[1] and ylim[0] < f["y"] < ylim[1]:
            ps = f["pads"]
            cx = (min(p[0] for p in ps) + max(p[2] for p in ps)) / 2
            cy = (min(p[1] for p in ps) + max(p[3] for p in ps)) / 2
            ax.text(cx, cy, ref, fontsize=8.5 if hh or ee else 6, fontweight="bold" if hh or ee else "normal",
                    color=RED if hh else ("#8a5a00" if ee else "#555555"), ha="center", va="center", zorder=8,
                    bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.75) if hh or ee else None)
    ax.set_aspect("equal")
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.invert_yaxis()
    ax.axis("off")


# KiCad library pad sizes (Package_TO_SOT_SMD SOT-23: 1.475 x 0.6, SOT-23-6: 1.325 x 0.6, at rotation 0; the 0402
# of this board 0.4 x 0.6), the same footprints chosen_space.py searched with
PADSZ = {"SUP1": (1.325, 0.6), "D_CLK": (1.475, 0.6), "D_VIN": (1.475, 0.6), "R_CLK": (0.4, 0.6)}
ROLE_COL = {"OUT": GREEN, "SENSE": "#8e44ad", "VDD": "#7f8c8d", "GND": "#333333", "CLK": BLUE, "PDWN": "#16a085",
            "3V0": "#d81b60", "VINP": "#e67e22", "VINN": "#d35400"}


def pad_boxes(rows, part):
    """Pad rectangles of one placed part: (x, y, w, h, role, number)."""
    out = []
    w0, h0 = PADSZ["SUP1" if part.startswith("SUP1") else part]
    for r in rows:
        if r["part"] != part:
            continue
        w, h = (h0, w0) if int(float(r["rot"])) in (90, 270) else (w0, h0)
        out.append((float(r["x"]), float(r["y"]), w, h, r["role"], r["pad"]))
    return out


def seg_dist(px, py, ax_, ay, bx, by):
    dx, dy = bx - ax_, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax_) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax_ + t * dx), py - (ay + t * dy))


def edge_clearance(g, pads):
    """Smallest distance (mm) from the pad rectangles (x, y, w, h, ...) to the board outline (corners and edge midpoints
    of each pad against every outline segment)."""
    o = g["outline"]
    segs = list(zip(o, o[1:] + o[:1]))
    best = 1e9
    for x, y, w, h, *_ in pads:
        pts = [(x + sx * w / 2, y + sy * h / 2) for sx in (-1, 0, 1) for sy in (-1, 0, 1)]
        for px, py in pts:
            for (a, b) in segs:
                best = min(best, seg_dist(px, py, a[0], a[1], b[0], b[1]))
    return best


def place_figure(g, rows, routes, part, anchor_ref, anchor_pad, title, out, half=8.0, hot=(), extra=(), size=(6.4, 5.4)):
    pads = pad_boxes(rows, part)
    cx = sum(p[0] for p in pads) / len(pads)
    cy = sum(p[1] for p in pads) / len(pads)
    fig, ax = plt.subplots(figsize=size)
    hy = half * size[1] / size[0]
    draw_board(ax, g, hot, (cx - half, cx + half), (cy - hy, cy + hy), extra=extra)
    for x, y, w, h, role, num in pads:
        ax.add_patch(Rectangle((x - w / 2, y - h / 2), w, h, fc=ROLE_COL.get(role, BLUE), ec="none", zorder=9, alpha=0.95))
        left = x < cx
        ax.text(x + (-0.45 if left else 0.45), y + (h / 2 + 0.55) * (1 if y >= cy else -1), f"{num} {role}",
                ha="right" if left else "left", va="center", fontsize=7.5,
                color=ROLE_COL.get(role, BLUE), zorder=10, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.08", fc="white", ec="none", alpha=0.85))
    ec = edge_clearance(g, pads)
    title = f"{title}\nnearest pad to the board edge: {ec:.2f} mm"
    if anchor_ref:
        a = g["by_ref"][anchor_ref]
        pi = a["pad_numbers"].index(anchor_pad)
        p = a["pads"][pi]
        ax.plot([cx, (p[0] + p[2]) / 2], [cy, (p[1] + p[3]) / 2], color=GREY, ls="--", lw=1.0, zorder=7)
    ax.set_title(title, fontsize=9, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


def f4e_figure(g, rows, out):
    pads = pad_boxes(rows, "D_CLK") + pad_boxes(rows, "D_VIN")
    cx = sum(p[0] for p in pads) / len(pads)
    cy = sum(p[1] for p in pads) / len(pads)
    half = 9.0
    size = (6.4, 5.4)
    fig, ax = plt.subplots(figsize=size)
    hy = half * size[1] / size[0]
    draw_board(ax, g, (), (cx - half, cx + half), (cy - hy, cy + hy), extra=("C222", "C223", "C224", "C24", "C27", "C249"))
    for x, y, w, h, role, num in pads:
        ax.add_patch(Rectangle((x - w / 2, y - h / 2), w, h, fc=ROLE_COL.get(role, BLUE), ec="none", zorder=9, alpha=0.95))
    for part, lab in (("D_CLK", "D9 (CLK, PDWN)"), ("D_VIN", "D8 (VIN+, VIN-)")):
        ps = pad_boxes(rows, part)
        px = sum(p[0] for p in ps) / len(ps)
        py = sum(p[1] for p in ps) / len(ps)
        ax.text(px + 2.2, py, lab, fontsize=8.5, color=NAVY, fontweight="bold", va="center", zorder=10,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec=NAVY, alpha=0.9))
    ax.set_title("D8 and D9 (bottom side) under U8 (LTC2292 today)\namber: 3V0 decoupling caps; pink: cathode pads on 3V0",
                 fontsize=9, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


# ------------------------------------------------------------------------------------------ deck
def write_deck(facts: dict) -> None:
    """deck.template.yaml with its {{fact:KEY}} placeholders filled from the facts: writes deck.yaml."""
    import re
    import yaml

    pat = re.compile(r"\{\{(?:fact:)?([A-Za-z0-9_\-]+)\}\}")
    missing = set()

    def fill(o):
        if isinstance(o, str):
            def sub(m):
                if m.group(1) not in facts:
                    missing.add(m.group(1))
                    return m.group(0)
                return str(facts[m.group(1)])
            return pat.sub(sub, o)
        if isinstance(o, list):
            return [fill(x) for x in o]
        if isinstance(o, dict):
            return {k: fill(v) for k, v in o.items()}
        return o

    data = fill(yaml.safe_load((HERE / "deck.template.yaml").read_text()))
    if missing:
        raise SystemExit(f"figures_chosen.py: deck.template.yaml uses unknown facts: {', '.join(sorted(missing))}")
    head = ("# Written by figures.py (figures_chosen.write_deck) from deck.template.yaml and build/facts.json; "
            "edit the template, not this file.\n")
    (HERE / "deck.yaml").write_text(head + yaml.safe_dump(data, sort_keys=False, width=100000, allow_unicode=True))


# ------------------------------------------------------------------------------------------ main
def build(facts: dict) -> dict:
    BUILD.mkdir(exist_ok=True)
    D = load()
    C, CLK, JIT, B = D["c"], D["clk"], D["jit"], D["b"]
    cases, sets = C["cases"], C["sets"]
    t_off = C["t_off_ms"]
    main = sets["main"]
    tags = sorted(main, key=lambda t: (t.endswith("nosink"), t.split("_")[3], t.split("_")[0], t.split("_")[1], t.split("_")[2]))
    ti = [t for t in tags if t.endswith("_ti")]
    ns = [t for t in tags if t.endswith("_nosink")]
    F = {}

    # ---- the numbers of the main set ------------------------------------------------------------------
    def agg(tagset, ph, pin, key, fn=max, src=None):
        src = src or main
        return fn(src[t][ph][pin][key] for t in tagset)

    F["n_main"] = len(main)
    F["n_runs"] = sum(len(v) for v in sets.values())
    F["n_checks_ch"] = len(C["checks"])
    F["n_checks_ch_ok"] = sum(1 for c in C["checks"] if c["ok"])
    F["t_off"] = f"{t_off:g}"
    for pin in PINS:
        F[f"up_over_{pin}"] = sv(agg(tags, "up", pin, "over_v"))
        F[f"dn_over_ti_{pin}"] = sv(agg(ti, "down", pin, "over_v"))
        F[f"dn_over_ns_{pin}"] = sv(agg(ns, "down", pin, "over_v"))
        F[f"up_clamp_na_{pin}"] = small(agg(tags, "up", pin, "i_adc_ma") * 1e6, 0.01)
        F[f"dn_clamp_na_ti_{pin}"] = small(agg(ti, "down", pin, "i_adc_ma") * 1e6, 0.01)
        F[f"dn_clamp_na_ns_{pin}"] = small(agg(ns, "down", pin, "i_adc_ma") * 1e6, 0.01)
        F[f"up_peak_{pin}"] = f"{agg(tags, 'up', pin, 'peak_v'):.3f}"
    bat_dn = {m: {k: max(main[t]["down"]["bat_ma"][k] for t in (ti if m == "ti" else ns)) for k in ("D8A", "D8B", "D9A", "D9B", "D8", "D9")}
              for m in ("ti", "ns")}
    for m in ("ti", "ns"):
        for k, v in bat_dn[m].items():
            F[f"bat_{m}_{k}"] = f"{v:.1f}"
    F["bat_up_max_ma"] = f"{max(max(main[t]['up']['bat_ma'].values()) for t in tags):.3f}"
    F["adc_clamp_max_na_all"] = g3(max(main[t][ph][p]["i_adc_ma"] for t in tags for ph in ("up", "down") for p in PINS) * 1e6)
    up_w = max(((agg(tags, "up", p, "over_v"), p) for p in PINS))
    dn_w = max(((agg(ti, "down", p, "over_v"), p) for p in PINS))
    dn_w_ns = max(((agg(ns, "down", p, "over_v"), p) for p in PINS))
    F["up_over_worst"], F["up_worst_pin"] = sv(up_w[0]), PIN_NAME[up_w[1]]
    F["dn_over_worst_ti"], F["dn_worst_pin_ti"] = sv(dn_w[0]), PIN_NAME[dn_w[1]]
    F["dn_over_worst_ns"], F["dn_worst_pin_ns"] = sv(dn_w_ns[0]), PIN_NAME[dn_w_ns[1]]
    F["vcco_vccaux_max"] = f"{max(c['vcco_minus_vccaux']['max_v'] for c in cases.values()):.3f}"
    F["vcco_vccaux_over_ms"] = g3(max(max(c['vcco_minus_vccaux']['t_over_up_ms'], c['vcco_minus_vccaux']['t_over_down_ms']) for c in cases.values()))
    F["t_en_min"] = f"{min(main[t]['t_3v0_en_ms'] for t in tags):.2f}"
    F["t_en_max"] = f"{max(main[t]['t_3v0_en_ms'] for t in tags):.2f}"
    F["t_u23_min"] = f"{min(main[t]['t_u23_en_ms'] for t in tags):.1f}"
    F["t_u23_max"] = f"{max(main[t]['t_u23_en_ms'] for t in tags):.1f}"
    F["t_1v0vit_min"] = f"{min(main[t]['t_1v0_vit_ms'] for t in tags):.2f}"
    F["t_1v0vit_max"] = f"{max(main[t]['t_1v0_vit_ms'] for t in tags):.2f}"
    F["t_u23off_min"] = f"{min(main[t]['t_u23_en_off_ms'] - t_off for t in tags):.2f}"
    F["t_u23off_max"] = f"{max(main[t]['t_u23_en_off_ms'] - t_off for t in tags):.2f}"
    F["tps_td_min"] = f"{C['tps3808']['early']['td_ms']:g}"
    F["tps_td_max"] = f"{C['tps3808']['late']['td_ms']:g}"
    F["tps_vit_lo"] = f"{C['tps3808']['early']['vit']:.4f}"
    F["tps_vit_hi"] = f"{C['tps3808']['late']['vit']:.4f}"
    # before (2026-11-25, sim/powerup.json)
    bp = C["before"]["per_pin"]
    for pin in PINS:
        F[f"b_up_over_{pin}"] = sv(bp[pin]["up"]["over_v"])
        F[f"b_dn_over_{pin}"] = sv(bp[pin]["down"]["over_v"])
        F[f"b_dn_ma_{pin}"] = f"{bp[pin]['down']['i_adc_ma']:.3g}"
    bsw = {e["value"]: e["result"]["pins"] for e in B["sweeps"]["u39"]}
    for pin in PINS:
        F[f"b_ns_over_{pin}"] = sv(bsw["nosink"][pin]["down"]["over_max_v"])
        F[f"b_ns_ma_{pin}"] = small(bsw["nosink"][pin]["down"]["i_clamp_up_peak_ma"], 0.001)

    # ---- worst removal case and the figures ------------------------------------------------------------
    worst_tag = max(ti, key=lambda t: main[t]["down"]["bat_ma"]["D9A"] + main[t]["down"]["bat_ma"]["D8A"])
    F["worst_dn_tag"] = worst_tag
    F["worst_dn_case"] = case_label(worst_tag)
    fast, slow = "u17f_u18f_ldof_if0_ti", "u17s_u18s_ldos_if0_ti"
    power_tree(BUILD / "power_tree.png")
    cl = [cases[t] for t in tags]
    timeline(cl, BUILD / "timeline_up.png", t_off)
    timeline(cl, BUILD / "timeline_down.png", t_off, down=True)
    f1c_result(cases, fast, slow, BUILD / "f1c_result.png", t_off)
    removal_chosen(cases[worst_tag], worst_tag, BUILD / "removal_chosen.png", t_off,
                   {p: bp[p]["down"]["i_adc_ma"] for p in PINS})

    def rng(f, tagset=None):
        v = [f(cases[t]) for t in (tagset or tags)]
        v = [x for x in v if x is not None]
        return (min(v), max(v)) if v else (float("nan"), float("nan"))
    for k in ("1V0", "3V8", "5V6", "3V0", "3V3A", "1V8", "3V3D"):
        a = rng(lambda c: c["rails"][k]["t_start_ms"])
        b = rng(lambda c: c["rails"][k]["t_up90_ms"])
        F[f"{k}_start"] = span(a, 1)
        F[f"{k}_up90"] = span(b, 1)
        f9 = rng(lambda c: c["falls"][k]["t_fall90_ms"] - t_off if c["falls"][k]["t_fall90_ms"] is not None else None)
        f1 = rng(lambda c: c["falls"][k]["t_fall10_ms"] - t_off if c["falls"][k]["t_fall10_ms"] is not None else None)
        F[f"{k}_fall90"] = span(f9)
        F[f"{k}_fall10"] = span(f1)
    for k in ("3V0", "1V8", "3V3D", "1V0"):
        a = rng(lambda c: c["falls"][k]["t_fall10_ms"] - t_off if c["falls"][k]["t_fall10_ms"] is not None else None, ti)
        b = rng(lambda c: c["falls"][k]["t_fall10_ms"] - t_off if c["falls"][k]["t_fall10_ms"] is not None else None, ns)
        F[f"fall10_ti_{k}"] = span(a)
        F[f"fall10_ns_{k}"] = span(b)
    a = rng(lambda c: c["rails"]["3V3A"]["t_start_ms"] - c["rails"]["3V0"]["t_start_ms"])
    F["start_3v3a_after_3v0"] = f"{a[0]:.2f} to {a[1]:.2f}"

    # ---- the order tables --------------------------------------------------------------------------------
    seq = {r["id"]: r for r in D["seq"]}
    bord = B["order"]["if0"]["rows"]
    groups_main = ["main if0_ti", "main if0_nosink", "main iffs_ti", "main iffs_nosink"]
    groups_tps = ["tps_early ti", "tps_early nosink", "tps_late ti", "tps_late nosink"]

    def after(rid, groups):
        rows = [C["order"][g]["rows"][rid] for g in groups if rid in C["order"][g]["rows"]]
        if not rows or rows[0].get("same_rail"):
            return None
        return (min(r["worst_ms"] for r in rows), max(r["best_ms"] for r in rows), all(r["holds_all_corners"] for r in rows))

    ADC_SRC = "adi-ad9237-datasheet p.7: pin <= AVDD + 0.3 V"
    FPGA_SRC = "amd-ds181-artix7-datasheet p.8: recommended order"
    ON = {  # id: (plain order, needed by, source, kind, held by)
        "on-3V0-3V3A": ("3V0 before 3V3A", "ADC VIN pins (IF op-amp U45)", ADC_SRC, "Damage limit", "EN chain: 3V0 enables U24 (R993)"),
        "on-3V0-1V8": ("3V0 before 1V8", "ADC PDWN, OE (driven by the FPGA)", ADC_SRC, "Damage limit", "EN chain: 3V0 enables U23 (R996); U50 holds it longer"),
        "on-3V0-3V3D": ("3V0 before 3V3D", "ADC CLK (U6), DRVDD", ADC_SRC, "Damage limit", "EN and PG chain: 3V0, U23, U25"),
        "on-VCCINT-VCCBRAM": ("VCCINT with VCCBRAM (both 1V0)", "FPGA", FPGA_SRC, "Recommendation", "one rail"),
        "on-VCCINT-VCCAUX": ("1V0 before 1V8 (VCCINT, VCCAUX)", "FPGA", FPGA_SRC, "Recommendation", "F1c: U50 holds U23 EN low until 1V0 > 0.84 V, then 12 to 28 ms"),
        "on-VCCINT-VCCO": ("1V0 before 3V3D (VCCINT, VCCO)", "FPGA", FPGA_SRC, "Recommendation", "F1c, then the U23 PG enables U25"),
        "on-VCCAUX-VCCO": ("1V8 before 3V3D (VCCAUX, VCCO)", "FPGA", FPGA_SRC, "Recommendation", "PG chain: U23 enables U25"),
        "on-VCCO-minus-VCCAUX": ("3V3D - 1V8 <= 2.625 V", "FPGA I/O reliability", "amd-ds181-artix7-datasheet p.8, p.9: 2.625 V for at most 300 ms (125 C)", "Reliability limit", "PG chain: U25 starts only when 1V8 is above 1.656 V"),
    }
    OFFT = {
        "off-3V3A-3V0": ("3V3A off before 3V0", "ADC VIN pins (IF op-amp U45)", ADC_SRC, "Damage limit"),
        "off-1V8-3V0": ("1V8 off before 3V0", "ADC PDWN, OE (FPGA)", ADC_SRC, "Damage limit"),
        "off-3V3D-3V0": ("3V3D off before 3V0", "ADC CLK (U6), DRVDD", ADC_SRC, "Damage limit"),
        "off-VCCO-VCCAUX": ("3V3D off before 1V8 (VCCO, VCCAUX)", "FPGA", FPGA_SRC, "Recommendation"),
        "off-VCCAUX-VCCINT": ("1V8 off before 1V0 (VCCAUX, VCCINT)", "FPGA", FPGA_SRC, "Recommendation"),
        "off-VCCO-VCCINT": ("3V3D off before 1V0 (VCCO, VCCINT)", "FPGA", FPGA_SRC, "Recommendation"),
        "off-VCCO-minus-VCCAUX": ("3V3D - 1V8 <= 2.625 V", "FPGA I/O reliability", "amd-ds181-artix7-datasheet p.8, p.9", "Reliability limit"),
    }
    # A6 (PG pulls low only from VPGMIN 2.0 / 2.8 V): 3V3D starts before 1V0 and 1V8; typical BAT54C and clamp runs
    a6 = [sets["vpgmin"][t] for t in sets["vpgmin"] if ("_vpg2p0_" in t or "_vpg2p8_" in t) and t.endswith("_battyp")]
    F["a6_vcco_start"] = f"{min(s['t_start_ms']['3V3D'] for s in a6):.2f} to {max(s['t_start_ms']['3V3D'] for s in a6):.2f}"
    F["a6_vccint_vit"] = f"{min(s['t_1v0_vit_ms'] for s in a6):.2f} to {max(s['t_1v0_vit_ms'] for s in a6):.2f}"
    F["a6_vccint_up90"] = f"{min(s['t_up90_ms']['1V0'] for s in a6):.2f} to {max(s['t_up90_ms']['1V0'] for s in a6):.2f}"
    F["a6_vccaux_start"] = f"{min(s['t_start_ms']['1V8'] for s in a6):.2f} to {max(s['t_start_ms']['1V8'] for s in a6):.2f}"
    F["a6_vm_20"] = f"{max(s['vcco_minus_vccaux_max_v'] for t, s in sets['vpgmin'].items() if '_vpg2p0_' in t):.3f}"
    F["a6_vm_28"] = f"{max(s['vcco_minus_vccaux_max_v'] for t, s in sets['vpgmin'].items() if '_vpg2p8_' in t):.3f}"
    F["a6_vm_margin"] = f"{2.625 - float(F['a6_vm_28']):.3f}"
    vm_b = max(c["vcco_minus_vccaux"]["max_v"] for c in B["cases"].values())
    vm_a = float(F["vcco_vccaux_max"])
    on_rows, off_rows = [], []
    ohdr = ["Order", "Needed by", "Where the requirement comes from", "Kind", "Held by (chosen set)", "Before: margin ms",
            "After: margin ms, worst..best", "Holds"]
    for rid, (plain, who, src, kind, by) in ON.items():
        s = seq[rid]
        if rid.endswith("minus-VCCAUX"):
            bef = f"{s['class_today']}, max {vm_b:.2f} V"
            aft = f"max {vm_a:.2f} V, {F['vcco_vccaux_over_ms']} ms over"
            hold = "yes"
        elif rid == "on-VCCINT-VCCBRAM":
            bef, aft, hold = "design, same rail", "same rail", "yes"
        else:
            br = bord[rid]
            bef = f"{s['class_today']}, {br['worst_ms']:+.2f}..{br['best_ms']:+.2f}" + ("" if br["holds_all_corners"] else " (fails)")
            a = after(rid, groups_main)
            at = after(rid, groups_tps)
            aft = f"{a[0]:+.2f}..{a[1]:+.2f}; TPS3808 ends {at[0]:+.2f}..{at[1]:+.2f}"
            hold = "yes" if a[2] and at[2] else "no"
        on_rows.append([plain, who, src, kind, by + (" (design)" if s["class_rx1"] == "design" and rid != "on-VCCINT-VCCBRAM" else ""),
                        bef, aft, hold])
    on_rows.append(["A6 case: 1V0 and 1V8 before 3V3D, if the LD39200 PG pulls low only from VIN 2.0 or 2.8 V", "FPGA", FPGA_SRC,
                    "Recommendation", "nothing: U25 follows its EN (R104 to 3V8) before U23 is released",
                    "see the A6 table (before the fixes: 3V3D also early)",
                    f"3V3D starts at {F['a6_vcco_start']} ms; 1V0 passes 0.84 V at {F['a6_vccint_vit']} ms and 1V8 starts at {F['a6_vccaux_start']} ms: VCCO first",
                    "no"])
    for rid, (plain, who, src, kind) in OFFT.items():
        s = seq[rid]
        if rid.endswith("minus-VCCAUX"):
            bef = f"max {vm_b:.2f} V"
            aft = f"max {vm_a:.2f} V, {F['vcco_vccaux_over_ms']} ms over"
            hold, by = "yes", "nothing needed: the limit is never reached"
        else:
            br = bord[rid]
            bef = f"{br['worst_ms']:+.2f}..{br['best_ms']:+.2f}" + ("" if br["holds_all_corners"] else " (wrong way)")
            a = after(rid, groups_main)
            aft = f"{a[0]:+.2f}..{a[1]:+.2f}"
            hold = "yes" if a[2] else "no"
            by = "no circuit can force it"
            if kind == "Damage limit":
                by += "; F4e clamps carry the current"
            elif not a[2]:
                by += "; accepted by you, 2026-12-01"
        off_rows.append([plain, who, src, kind, by, bef, aft, hold])
    write_csv("order_on_chosen.csv", ohdr, on_rows)
    write_csv("order_off_chosen.csv", ohdr, off_rows)
    F["md_order_on"] = md_table(ohdr, on_rows, [0.12, 0.1, 0.15, 0.13, 0.16, 0.11, 0.18, 0.05])
    F["md_order_off"] = md_table(ohdr, off_rows, [0.12, 0.1, 0.15, 0.13, 0.16, 0.11, 0.18, 0.05])
    F["n_on_hold"] = sum(1 for r in on_rows if r[-1] == "yes")
    F["n_on"] = len(on_rows)
    F["n_off_hold"] = sum(1 for r in off_rows if r[-1] == "yes")
    F["n_off"] = len(off_rows)
    off_fail = [r[0] for r in off_rows if r[-1] == "no"]
    F["off_fail"] = "; ".join(off_fail)
    # margins used in text
    for rid in ("on-VCCINT-VCCAUX", "on-VCCINT-VCCO", "on-VCCAUX-VCCO", "on-3V0-3V3A", "on-3V0-1V8", "on-3V0-3V3D"):
        a = after(rid, groups_main)
        at = after(rid, groups_tps)
        F[f"m_{rid}"] = f"{a[0]:+.2f} to {a[1]:+.2f}"
        F[f"mt_{rid}"] = f"{at[0]:+.2f} to {at[1]:+.2f}"
        br = bord[rid]
        F[f"mb_{rid}"] = f"{br['worst_ms']:+.2f} to {br['best_ms']:+.2f}"
    for rid in ("off-3V3A-3V0", "off-1V8-3V0", "off-3V3D-3V0", "off-VCCO-VCCAUX", "off-VCCAUX-VCCINT", "off-VCCO-VCCINT"):
        a = after(rid, groups_main)
        F[f"m_{rid}"] = f"{a[0]:+.2f} to {a[1]:+.2f}"
        br = bord[rid]
        F[f"mb_{rid}"] = f"{br['worst_ms']:+.2f} to {br['best_ms']:+.2f}"

    # ramps against DS181 Table 7
    rhdr = ["Rail (FPGA)", "Before: GND to 90 % ms", "After: GND to 90 % ms", "DS181 p.9 Table 7 (0.2 to 50 ms)"]
    rr = []
    ra, rb = C["order"]["main if0_ti"]["ramps"], B["order"]["if0"]["ramps"]
    for k, lab in (("1V0", "1V0 (VCCINT, VCCBRAM)"), ("1V8", "1V8 (VCCAUX)"), ("3V3D", "3V3D (VCCO)")):
        rr.append([lab, f"{rb[k]['min_ms']:.2f} to {rb[k]['max_ms']:.2f}", f"{ra[k]['min_ms']:.2f} to {ra[k]['max_ms']:.2f}",
                   "inside" if ra[k]["within"] else "fast corner under 0.2 ms"])
    write_csv("ramps.csv", rhdr, rr)
    F["md_ramps"] = md_table(rhdr, rr, [0.25, 0.2, 0.2, 0.35])
    F["ramp_1v8"] = rr[1][2]
    F["ramp_3v3d"] = rr[2][2]
    F["ramp_3v3d_before"] = rr[2][1]
    F["ramp_1v0"] = rr[0][2]

    # ---- pins before and after -----------------------------------------------------------------------------
    phdr = ["Pin", "Before: power-up over V", "Before: removal over V (AD9237 clamp mA)", "After: power-up over V (clamp nA)",
            "After: removal over V (clamp nA), TI U39", "After: removal over V (clamp nA), one-way U39", "BAT54C peak mA, TI / one-way U39"]
    prow = []
    for pin in PINS:
        prow.append([PIN_NAME[pin], F[f"b_up_over_{pin}"], f"{F[f'b_dn_over_{pin}']} ({F[f'b_dn_ma_{pin}']}); one-way U39 {F[f'b_ns_over_{pin}']} ({F[f'b_ns_ma_{pin}']})",
                     f"{F[f'up_over_{pin}']} ({F[f'up_clamp_na_{pin}']})", f"{F[f'dn_over_ti_{pin}']} ({F[f'dn_clamp_na_ti_{pin}']})",
                     f"{F[f'dn_over_ns_{pin}']} ({F[f'dn_clamp_na_ns_{pin}']})",
                     f"{bat_dn['ti'][PIN_DIODE[pin]]:.1f} / {bat_dn['ns'][PIN_DIODE[pin]]:.1f} ({PIN_DIODE[pin]})"])
    write_csv("pins_after.csv", phdr, prow)
    F["md_pins_after"] = md_table(phdr, prow, [0.08, 0.1, 0.22, 0.14, 0.16, 0.16, 0.14])

    # per case
    pdh = [f"{PIN_NAME[p]}: peak V / over V / AD9237 clamp nA" for p in PINS]

    def pin_cell(s, ph, p):
        r = s[ph][p]
        return f"{r['peak_v']:.3f} / {sv(r['over_v'])} / {small(r['i_adc_ma'] * 1e6, 0.01)}"
    chdr_up = ["Case (soft start U17, U18, LDO, IF, U39)"] + pdh
    chdr_dn = ["Case (soft start U17, U18, LDO, IF, U39)"] + pdh + ["Under 10 uA"]
    dh_ = [f"{k} mA" for k in ("D8A (VIN+)", "D8B (VIN-)", "D9A (CLK)", "D9B (PDWN)")]
    chdr_d = ["Case (soft start U17, U18, LDO, IF, U39)"] + [f"Power-up {h}" for h in dh_] + [f"Removal {h}" for h in dh_]
    crow_up, crow_dn, crow_d = [], [], []
    for t in tags:
        s = main[t]
        crow_up.append([case_label(t)] + [pin_cell(s, "up", p) for p in PINS])
        crow_dn.append([case_label(t)] + [pin_cell(s, "down", p) for p in PINS] + ["yes" if s["adc_clamp_ok"] else "NO"])
        crow_d.append([case_label(t)] + [small(s["up"]["bat_ma"][k], 0.001) for k in ("D8A", "D8B", "D9A", "D9B")]
                      + [f"{s['down']['bat_ma'][k]:.2f}" for k in ("D8A", "D8B", "D9A", "D9B")])
    write_csv("cases_up_chosen.csv", chdr_up, crow_up)
    write_csv("cases_down_chosen.csv", chdr_dn, crow_dn)
    write_csv("cases_diodes_chosen.csv", chdr_d, crow_d)
    F["md_cases_up"] = md_table(chdr_up, crow_up, [0.28, 0.18, 0.18, 0.18, 0.18])
    F["md_cases_down"] = md_table(chdr_dn, crow_dn, [0.24, 0.16, 0.16, 0.16, 0.16, 0.07])
    F["md_cases_diodes"] = md_table(chdr_d, crow_d, [0.28] + [0.09] * 8)

    # per set
    DESC = {"main": "8 power corners x IF 0 / full scale x U39 TI / one-way; typical TPS3808, BAT54C and AD9237 clamp",
            "tps_early": "TPS3808 at its early end: VIT -1.5 %, no hysteresis, td 12 ms",
            "tps_late": "TPS3808 at its late end: VIT +1.5 %, hysteresis 2.5 %, td 28 ms",
            "bat_weak": "BAT54C at the Table 7 VF maximum (weak), AD9237 clamp typical",
            "bat_weak_clamp_strong": "weak BAT54C and the AD9237 clamp at its strong end (A1): the worst sharing",
            "bat_strong": "BAT54C on the 125 C typical curve (strong)",
            "vpgmin": "A6: PG pulls low only from VPGMIN 1.25 / 2.0 / 2.8 V; BAT54C typ / weak / weak + clamp strong"}
    shdr = ["Set", "What is varied", "Runs", "Removal: worst pin over V", "Removal: max AD9237 clamp uA", "Power-up: worst pin over V",
            "Max BAT54C mA", "Runs above 10 uA"]
    srow = []
    set_facts = {}
    for name, dd in sets.items():
        worst_dn = max(((dd[t]["down"][p]["over_v"], p) for t in dd for p in PINS))
        worst_up = max(((dd[t]["up"][p]["over_v"], p) for t in dd for p in PINS))
        mx_clamp = max(dd[t]["down"][p]["i_adc_ma"] for t in dd for p in PINS) * 1e3
        mx_clamp_up = max(dd[t]["up"][p]["i_adc_ma"] for t in dd for p in PINS) * 1e3
        mx_bat = max(max(dd[t]["down"]["bat_ma"][k] for k in ("D8A", "D8B", "D9A", "D9B")) for t in dd)
        n_bad = sum(1 for t in dd if not dd[t]["adc_clamp_ok"])
        srow.append([name, DESC[name], len(dd), f"{sv(worst_dn[0])} ({PIN_NAME[worst_dn[1]]})",
                     g3(max(mx_clamp, mx_clamp_up)), f"{sv(worst_up[0])} ({PIN_NAME[worst_up[1]]})", f"{mx_bat:.1f}",
                     f"{n_bad} of {len(dd)}"])
        set_facts[name] = dict(dn=worst_dn, up=worst_up, clamp_ua=max(mx_clamp, mx_clamp_up), bat=mx_bat, n_bad=n_bad, n=len(dd))
    write_csv("sets_chosen.csv", shdr, srow)
    F["md_sets"] = md_table(shdr, srow, [0.12, 0.3, 0.05, 0.13, 0.1, 0.12, 0.08, 0.1])
    # every pin and every diode of every set (worst over the runs of the set)
    sph = ["Set", "Pin", "Power-up: peak V", "Power-up: over V", "Power-up: clamp nA", "Removal: peak V", "Removal: over V",
           "Removal: clamp nA", "BAT54C mA, power-up / removal"]
    sprow = []
    for name, dd in sets.items():
        for p in PINS:
            def mx(ph, key, p=p, dd=dd):
                return max(dd[t][ph][p][key] for t in dd)
            dk = PIN_DIODE[p]
            sprow.append([name, PIN_NAME[p], f"{mx('up', 'peak_v'):.3f}", sv(mx("up", "over_v")),
                          small(mx("up", "i_adc_ma") * 1e6, 0.01), f"{mx('down', 'peak_v'):.3f}", sv(mx("down", "over_v")),
                          g3(mx("down", "i_adc_ma") * 1e6),
                          f"{small(max(dd[t]['up']['bat_ma'][dk] for t in dd), 0.001)} / {max(dd[t]['down']['bat_ma'][dk] for t in dd):.2f} ({dk})"])
    write_csv("sets_pins_chosen.csv", sph, sprow)
    write_csv("sets_pins_a_chosen.csv", sph, sprow[:16])
    write_csv("sets_pins_b_chosen.csv", sph, sprow[16:])
    F["md_sets_pins"] = md_table(sph, sprow, [0.14, 0.07, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.19])
    for name, v in set_facts.items():
        F[f"set_{name}_dn"] = f"{sv(v['dn'][0])} V ({PIN_NAME[v['dn'][1]]})"
        F[f"set_{name}_clamp_ua"] = g3(v["clamp_ua"])
        F[f"set_{name}_bat"] = f"{v['bat']:.1f}"
        F[f"set_{name}_nbad"] = f"{v['n_bad']} of {v['n']}"
    wcs = sets["bat_weak_clamp_strong"]
    F["wcs_vin_ua"] = g3(max(wcs[t]["down"]["vinp"]["i_adc_ma"] for t in wcs) * 1e3)
    F["wcs_clk_ua"] = g3(max(wcs[t]["down"]["clk"]["i_adc_ma"] for t in wcs) * 1e3)
    F["wcs_ns_vin_ua"] = g3(max(wcs[t]["down"]["vinp"]["i_adc_ma"] for t in wcs if t.endswith("nosink")) * 1e3)
    F["wcs_ns_clk_ua"] = g3(max(wcs[t]["down"]["clk"]["i_adc_ma"] for t in wcs if t.endswith("nosink")) * 1e3)
    F["wcs_clk_us"] = f"{max(wcs[t]['down']['clk']['t_adc_above_10ua_us'] for t in wcs):.0f}"
    F["wcs_vin_us"] = f"{max(wcs[t]['down']['vinp']['t_adc_above_10ua_us'] for t in wcs):.0f}"
    F["wcs_n_ti_bad"] = sum(1 for t in wcs if t.endswith("_ti") and not wcs[t]["adc_clamp_ok"])
    F["wcs_n_ti"] = sum(1 for t in wcs if t.endswith("_ti"))
    F["bw_dn_clk_over"] = sv(max(sets["bat_weak"][t]["down"]["clk"]["over_v"] for t in sets["bat_weak"]))
    F["bw_dn_vin_over"] = sv(max(sets["bat_weak"][t]["down"]["vinp"]["over_v"] for t in sets["bat_weak"]))
    F["bw_dn_clk_na"] = g3(max(sets["bat_weak"][t]["down"]["clk"]["i_adc_ma"] for t in sets["bat_weak"]) * 1e6)

    # vpgmin
    vrows = []
    vh = ["VPGMIN V", "BAT54C / AD9237 clamp", "3V3D starts at ms (3V0 EN at ms)", "Power-up CLK over V", "Power-up max AD9237 clamp",
          "VCCO - VCCAUX max V", "Removal max AD9237 clamp"]
    for vp in ("1p25", "2p0", "2p8"):
        for bn, bl in (("battyp", "typ / typ"), ("batweak", "weak / typ"), ("batweakclampstrong", "weak / strong")):
            ks = [t for t in sets["vpgmin"] if t.endswith(f"_vpg{vp}_{bn}")]
            s3 = [sets["vpgmin"][t] for t in ks]
            t3 = [s["t_start_ms"]["3V3D"] for s in s3]
            e3 = [s["t_3v0_en_ms"] for s in s3]
            clk_up = max(s["up"]["clk"]["over_v"] for s in s3)
            cl_up = max(s["up"][p]["i_adc_ma"] for s in s3 for p in PINS) * 1e3
            cl_dn = max(s["down"][p]["i_adc_ma"] for s in s3 for p in PINS) * 1e3
            vm = max(s["vcco_minus_vccaux_max_v"] for s in s3)
            unit = lambda u: (f"{u * 1e3:.3g} nA" if u < 1e-2 else f"{u:.3g} uA")  # noqa: E731
            vrows.append([vp.replace("p", "."), bl, f"{min(t3):.2f} to {max(t3):.2f} ({min(e3):.2f} to {max(e3):.2f})",
                          sv(clk_up), unit(cl_up), f"{vm:.3f}", unit(cl_dn)])
    write_csv("vpgmin.csv", vh, vrows)
    F["md_vpgmin"] = md_table(vh, vrows, [0.08, 0.14, 0.22, 0.12, 0.14, 0.14, 0.16])
    v20 = [r for r in vrows if r[0] == "2.0" and r[1] == "typ / typ"][0]
    F["vpg20_clk_over"] = v20[3]
    F["vpg_vm_max"] = max(r[5] for r in vrows)

    # ---- the clock steady state -------------------------------------------------------------------------
    rows = CLK["rows"]
    mrows = {(r["fix"], r["rate_msps"], r["supply"]): r for r in rows if r["set"] == "main"}
    SUP = {"nom": "nominal", "hi2": "3V3D +2 %, 3V0 -2 %", "lo2": "3V3D -2 %, 3V0 +2 %", "hi5": "3V3D +5 %, 3V0 -5 %",
           "lo5": "3V3D -5 %, 3V0 +5 %"}
    khdr = ["MSPS", "Supply (3V3D, 3V0)", "CLK high V (limit)", "Margin V", "Rise / fall ns", "Duty", "Min pulse ns (8.8 min)",
            "AD9237 clamp pA", "D9A mean uA"]
    krow = []
    for rate in (20, 30, 40):
        for sup in ("nom", "hi2", "lo2", "hi5", "lo5"):
            r = mrows[("f3a_bat", rate, sup)]
            krow.append([rate, f"{SUP[sup]} ({r['v3v3d']:.3f}, {r['v3v0']:.3f} V)", f"{r['hi_v']:.3f} ({r['limit_v']:.3f})", sv(r["over_v"]),
                         f"{r['rise_ns']:.2f} / {r['fall_ns']:.2f}", f"{r['duty'] * 100:.1f} %", f"{r['pw_min_ns']:.2f}",
                         small(abs(r["adc_clamp_peak_ua"]) * 1e6, 0.001), g3(r["bat_mean_ua"])])
    write_csv("clk_ss.csv", khdr, krow)
    F["md_clk_ss"] = md_table(khdr, krow, [0.05, 0.22, 0.13, 0.08, 0.1, 0.07, 0.12, 0.11, 0.12])
    nom40 = mrows[("f3a_bat", 40, "nom")]
    hi5 = mrows[("f3a_bat", 40, "hi5")]
    hi2 = mrows[("f3a_bat", 40, "hi2")]
    F["clk_nom_hi"], F["clk_nom_margin"] = f"{nom40['hi_v']:.3f}", sv(nom40["over_v"])
    F["clk_hi2_hi"], F["clk_hi2_margin"] = f"{hi2['hi_v']:.3f}", sv(hi2["over_v"])
    F["clk_hi5_hi"], F["clk_hi5_margin"] = f"{hi5['hi_v']:.3f}", sv(hi5["over_v"])
    F["clk_nom_rise"], F["clk_nom_duty"] = f"{nom40['rise_ns']:.2f}", f"{nom40['duty'] * 100:.1f}"
    F["clk_before_nom_over"] = sv(mrows[("before", 40, "nom")]["over_v"])
    F["clk_before_hi2_over"] = sv(mrows[("before", 40, "hi2")]["over_v"])
    F["clk_before_hi5_over"] = sv(mrows[("before", 40, "hi5")]["over_v"])
    F["clk_before_hi5_ua"] = f"{abs(mrows[('before', 40, 'hi5')]['adc_clamp_peak_ua']):.0f}"
    F["clk_before_hi5_mean"] = f"{abs(mrows[('before', 40, 'hi5')]['adc_clamp_mean_ua']):.0f}"
    F["clk_f3a_hi2_hi"], F["clk_f3a_hi2_over"] = f"{mrows[('f3a', 40, 'hi2')]['hi_v']:.3f}", sv(mrows[("f3a", 40, "hi2")]["over_v"])
    F["clk_f3a_hi5_hi"], F["clk_f3a_hi5_over"] = f"{mrows[('f3a', 40, 'hi5')]['hi_v']:.3f}", sv(mrows[("f3a", 40, "hi5")]["over_v"])
    F["clk_diode_hi5_mean"] = f"{hi5['bat_mean_ua']:.0f}"
    F["clk_diode_hi5_peak"] = f"{hi5['bat_peak_ma']:.1f}"
    # ends across every run of the chosen fix
    ehdr = ["MSPS", "Runs", "Lowest high level V (VIH min 2.0)", "Highest margin to AVDD + 0.3 V", "Shortest pulse ns (8.8 min)",
            "Duty range at the pin", "Slowest 10-90 % edge ns", "Max AD9237 clamp pA", "Max D9A mean uA"]
    erow = []
    f3 = [r for r in rows if r["fix"] == "f3a_bat"]
    for rate in (20, 30, 40):
        rr_ = [r for r in f3 if r["rate_msps"] == rate]
        erow.append([rate, len(rr_), f"{min(r['hi_v'] for r in rr_):.3f}", sv(max(r["over_v"] for r in rr_)),
                     f"{min(r['pw_min_ns'] for r in rr_):.2f}", f"{min(r['duty'] for r in rr_) * 100:.1f} to {max(r['duty'] for r in rr_) * 100:.1f} %",
                     f"{max(max(r['rise_ns'], r['fall_ns']) for r in rr_):.2f}", g3(max(abs(r["adc_clamp_peak_ua"]) for r in rr_) * 1e6),
                     f"{max(r['bat_mean_ua'] for r in rr_):.0f}"])
    write_csv("clk_ends.csv", ehdr, erow)
    F["md_clk_ends"] = md_table(ehdr, erow, [0.05, 0.05, 0.14, 0.14, 0.13, 0.15, 0.12, 0.12, 0.1])
    F["clk_min_pw_40"] = erow[2][4]
    F["clk_min_pw_30"] = erow[1][4]
    F["clk_min_pw_20"] = erow[0][4]
    F["clk_max_over_all"] = sv(max(r["over_v"] for r in f3))
    F["clk_min_hi"] = f"{min(r['hi_v'] for r in f3):.3f}"
    F["clk_max_clamp_pa"] = g3(max(abs(r["adc_clamp_peak_ua"]) for r in f3) * 1e6)
    F["clk_duty_lo"] = f"{min(r['duty'] for r in f3) * 100:.1f}"
    F["clk_duty_hi"] = f"{max(r['duty'] for r in f3) * 100:.1f}"
    F["clk_n_runs"] = len(rows)
    F["clk_n_checks"] = f"{sum(1 for c in CLK['checks'] if c['ok'])} of {len(CLK['checks'])}"
    # weak / strong diode ends
    for nm, key in (("weak", "bat_weak"), ("strong", "bat_strong")):
        rs_ = [r for r in rows if r["set"] == key]
        F[f"clk_{nm}_max_over"] = sv(max(r["over_v"] for r in rs_))
        F[f"clk_{nm}_mean_ua"] = f"{max(abs(r['bat_mean_ua']) for r in rs_):.0f}"
        F[f"clk_{nm}_peak_ma"] = f"{max(r['bat_peak_ma'] for r in rs_):.1f}"
    F["clk_edge_max"] = f"{max(max(r['rise_ns'], r['fall_ns']) for r in f3):.2f}"
    F["clk_pw_min_all"] = f"{min(r['pw_min_ns'] for r in f3):.2f}"
    d45 = [r for r in rows if r["set"] == "duty" and r["rate_msps"] == 40 and r["duty_in"] == 0.45]
    F["clk_pw_45_40"] = f"{min(r['pw_min_ns'] for r in d45):.2f}"
    F["pw_duty_window_40"] = "35.2 to 64.8"
    F["pw_duty_window_30"] = "26.4 to 73.6"
    F["pw_duty_window_20"] = "17.6 to 82.4"
    F["mode_frac"] = f"{JIT['mode']['fraction_of_avdd']['nominal']:.3f}"
    F["mode_lo"], F["mode_hi"] = f"{JIT['mode']['fraction_of_avdd']['low']:.3f}", f"{JIT['mode']['fraction_of_avdd']['high']:.3f}"

    # clk figure
    fig, axs = plt.subplots(1, 2, figsize=(12.0, 4.4))
    ax = axs[0]
    xs = list(SUP)
    wdt = 0.26
    for j, (fx, lab, col) in enumerate((("before", "today: R15 33 ohm", RED), ("f3a", "F3a", AMBER), ("f3a_bat", "F3a + BAT54C", GREEN))):
        vals = [mrows[(fx, 40, s)]["over_v"] for s in xs]
        ax.bar([i + (j - 1) * wdt for i in range(len(xs))], vals, wdt, color=col, label=lab)
    ax.axhline(0, color="k", lw=1.0)
    ax.set_xticks(range(len(xs)), [SUP[s].replace(", ", ",\n") for s in xs], fontsize=7.5)
    ax.set_ylabel("CLK high level minus (AVDD + 0.3 V), V")
    ax.set_title("CLK high level against the limit, 40 MSPS, 2 ns edge", fontsize=9, color=NAVY)
    ax.legend(fontsize=8)
    ax = axs[1]
    for j, rate in enumerate((20, 30, 40)):
        rr_ = [r for r in f3 if r["rate_msps"] == rate]
        ax.scatter([j] * len(rr_), [r["pw_min_ns"] for r in rr_], s=14, color=BLUE, alpha=0.6)
        ax.plot([j - 0.3, j + 0.3], [min(r["pw_min_ns"] for r in rr_)] * 2, color=NAVY, lw=2)
        ax.text(j + 0.32, min(r["pw_min_ns"] for r in rr_), f"{min(r['pw_min_ns'] for r in rr_):.1f}", fontsize=8, va="center")
    ax.axhline(CLK["pw_min_ns"], color=RED, ls="--", lw=1.2)
    ax.text(2.45, CLK["pw_min_ns"] + 0.4, "8.8 ns minimum (p.5 Table 4)", color=RED, fontsize=8, ha="right")
    ax.set_xticks(range(3), ["20 MSPS", "30 MSPS", "40 MSPS"])
    ax.set_xlim(-0.5, 2.6)
    ax.set_ylabel("shorter of high and low pulse at 1.4 V, ns")
    ax.set_title("Pulse width over supply, duty (45-55 %), edge (1-3 ns), diode model", fontsize=9, color=NAVY)
    fig.tight_layout()
    fig.savefig(BUILD / "clk_ss.png", dpi=170)
    plt.close(fig)

    # ---- the jitter -------------------------------------------------------------------------------------------
    jt = JIT["table"]
    jhdr = ["Input MHz", "SNR from 0.5 ps aperture dB", "Source 130 fs dB", "Jitter that costs the ADC its 66.6 dBc ps",
            "Clock net 1 mV: loss dB", "5 mV: loss dB", "10 mV: loss dB"]
    jrow = []
    for r in jt:
        cp = r["clock_path"]["f3a_bat"]
        jrow.append([f"{r['fin_mhz']:g}", f"{r['snr_aperture_0p5ps_db']:.1f}", f"{r['snr_source_only_db']:.1f}",
                     f"{r['allowed_tj_ps_for_snr_typ']:.1f}",
                     f"{cp['1.0']['nominal']['loss_db_typ']:.3f}", f"{cp['5.0']['nominal']['loss_db_typ']:.3f}",
                     f"{cp['10.0']['nominal']['loss_db_typ']:.3f}"])
    write_csv("jitter.csv", jhdr, jrow)
    F["md_jitter"] = md_table(jhdr, jrow, [0.08, 0.16, 0.14, 0.2, 0.14, 0.14, 0.14])
    fm = JIT["f_matter_mhz"]
    mh = ["Clock net noise (rms)", "Added jitter ps (F3a + BAT54C, nominal slew)", "0.1 dB loss from MHz", "1 dB loss from MHz",
          "0.1 dB loss from MHz at the slowest slew"]
    mrow = []
    for n in ("1", "5", "10"):
        pn = fm["per_noise"][f"f3a_bat {n} mV nominal"]
        pw = fm["per_noise"][f"f3a_bat {n} mV worst"]
        mrow.append([f"{n} mV", f"{JIT['added_jitter_fs']['f3a_bat'][n + '.0']['nominal_fs'] / 1000:.2f}", f"{pn['f_0p1db_typ_mhz']:.1f}",
                     f"{pn['f_1db_typ_mhz']:.1f}", f"{pw['f_0p1db_typ_mhz']:.1f}"])
    mrow.append(["none (oscillator and buffer only, 130 fs)", "0.13", f"{fm['source_only_0p1db_typ_mhz']:.0f}",
                 f"{fm['source_only_1db_typ_mhz']:.0f}", "n/a"])
    write_csv("matter.csv", mh, mrow)
    F["md_matter"] = md_table(mh, mrow, [0.25, 0.22, 0.17, 0.16, 0.2])
    F["f01_1mv"], F["f01_5mv"], F["f01_10mv"] = (mrow[0][2], mrow[1][2], mrow[2][2])
    F["f1_1mv"], F["f1_5mv"], F["f1_10mv"] = (mrow[0][3], mrow[1][3], mrow[2][3])
    F["f01_src"] = mrow[3][2]
    F["f1_src"] = mrow[3][3]
    F["tj_src_fs"] = f"{JIT['source_jitter_fs_12k']:.0f}"
    F["tj_src_100hz_fs"] = f"{JIT['source_jitter_fs_100hz']:.0f}"
    F["y2_12k_fs"], F["y2_1k_fs"], F["y2_100_fs"] = (f"{JIT['y2_jitter_fs'][k]:.0f}" for k in ("12 kHz", "1 kHz", "100 Hz"))
    F["pl133_fs"] = f"{JIT['pl133_add_fs']:.0f}"
    F["f_aperture_equals_adc"] = f"{fm['aperture_alone_equals_adc_snr_typ_mhz']:.0f}"
    F["slew_after"] = f"{JIT['slew']['f3a_bat']['nominal_v_per_ns']:.3f}"
    F["slew_f3a"] = f"{JIT['slew']['f3a']['nominal_v_per_ns']:.3f}"
    F["slew_before"] = f"{JIT['slew']['before']['nominal_v_per_ns']:.3f}"
    F["slew_worst"] = f"{JIT['slew']['f3a_bat']['worst_v_per_ns']:.3f}"
    F["slew_best"] = f"{JIT['slew']['f3a_bat']['best_v_per_ns']:.2f}"
    for n in ("1", "5", "10"):
        F[f"addj_{n}mv"] = f"{JIT['added_jitter_fs']['f3a_bat'][n + '.0']['nominal_fs'] / 1000:.2f}"
        F[f"addj_{n}mv_f3a"] = f"{JIT['added_jitter_fs']['f3a'][n + '.0']['nominal_fs'] / 1000:.2f}"
        F[f"addj_{n}mv_before"] = f"{JIT['added_jitter_fs']['before'][n + '.0']['nominal_fs'] / 1000:.2f}"
        F[f"addj_{n}mv_worst"] = f"{JIT['added_jitter_fs']['f3a_bat'][n + '.0']['worst_fs'] / 1000:.2f}"
    F["noise_01db_1mhz"] = f"{fm['noise_for_0p1db_mv']['1.0']:.0f}"
    F["noise_01db_02mhz"] = f"{fm['noise_for_0p1db_mv']['0.2']:.0f}"
    F["noise_01db_5mhz"] = f"{fm['noise_for_0p1db_mv']['5.0']:.1f}"
    F["noise_01db_20mhz"] = f"{fm['noise_for_0p1db_mv']['20.0']:.1f}"
    for r in jt:
        k = f"{r['fin_mhz']:g}".replace(".", "p")
        F[f"snr_ap_{k}"] = f"{r['snr_aperture_0p5ps_db']:.1f}"
        F[f"snr_src_{k}"] = f"{r['snr_source_only_db']:.1f}"
        F[f"allow_tj_{k}"] = f"{r['allowed_tj_ps_for_snr_typ']:.1f}"
        for n in ("1", "5", "10"):
            F[f"loss_{n}mv_{k}"] = f"{r['clock_path']['f3a_bat'][n + '.0']['nominal']['loss_db_typ']:.3f}"
    # jitter figure
    import numpy as np
    f = np.logspace(-1, 2.3, 300)
    fig, ax = plt.subplots(figsize=(12.0, 4.6))
    snr = lambda fm_, tj: -20 * np.log10(2 * np.pi * fm_ * 1e6 * tj)  # noqa: E731
    ax.semilogx(f, snr(f, 0.5e-12), color=NAVY, lw=2, label="AD9237 aperture jitter 0.5 ps (p.5)")
    ax.semilogx(f, snr(f, JIT["source_jitter_fs_12k"] * 1e-15), color=GREEN, lw=1.8, label=f"clock source {JIT['source_jitter_fs_12k']:.0f} fs (Y2 + PL133-37)")
    for n, col in (("1", "#e67e22"), ("5", "#d35400"), ("10", RED)):
        tj = math.hypot(JIT["source_jitter_fs_12k"], JIT["added_jitter_fs"]["f3a_bat"][n + ".0"]["nominal_fs"]) * 1e-15
        ax.semilogx(f, snr(f, tj), color=col, lw=1.4, ls="--", label=f"source + {n} mV rms noise on the clock net ({tj * 1e12:.2f} ps)")
    ax.axhline(66.6, color="k", lw=1.0)
    ax.text(0.11, 67.4, "AD9237BCP-40 SNR 66.6 dBc typ (p.4)", fontsize=8)
    ax.axvspan(0.1, 0.2, color="#d6e6fb", alpha=0.6, lw=0)
    ax.text(0.105, 135, "IF band", fontsize=8, color=NAVY)
    ax.axvline(20, color=GREY, ls=":", lw=1.2)
    ax.text(20.5, 135, "Nyquist at\n40 MSPS", fontsize=8, color=GREY)
    ax.set_xlim(0.1, 200)
    ax.set_ylim(40, 145)
    ax.set_xlabel("input frequency, MHz")
    ax.set_ylabel("SNR limited by the clock, dB")
    ax.legend(fontsize=8, loc="upper right")
    ax.set_title("SNR_jitter = -20 log10(2 pi f tj): where the clock path reaches the ADC's own noise", fontsize=9.5, color=NAVY)
    fig.tight_layout()
    fig.savefig(BUILD / "jitter_snr.png", dpi=170)
    plt.close(fig)

    # ---- placement ------------------------------------------------------------------------------------------
    place, route = D["place"], D["route"]
    g = board_geometry()
    place_figure(g, place, route, "SUP1_bottom", "U23", "6", "SUP1 (TPS3808G09, SOT-23-6), bottom side, 7.7 mm from U23 pin 6 (EN)",
                 BUILD / "sup_place_bottom.png", half=9.0, hot=("U23",))
    top05 = [r for r in place if r["part"] == "SUP1_top_edge05"]
    if top05 and all(r["found"] == "True" for r in top05):
        place_figure(g, place, route, "SUP1_top_edge05", "U23", "6",
                     f"SUP1 (TPS3808G09, SOT-23-6), top side, {top05[0]['dist_from_anchor_mm']} mm from U23 pin 6 (EN), pads 0.5 mm from the edge",
                     BUILD / "sup_place_top.png", half=12.0, hot=("U23",))
    place_figure(g, place, route, "R_CLK", "R15", "1", "R997 (680 ohm 0402) at R15 pad 1, the CLK node; R15 becomes 68 ohm",
                 BUILD / "f3a_place.png", half=6.0, hot=("R15",))
    f4e_figure(g, place, BUILD / "f4e_place.png")
    ph = ["Part", "Spot", "From anchor", "Pad routes (role: mm, vias, layers)", "Pad to board edge mm"]
    prow2 = []
    spots = {"SUP1_bottom": ("U50 TPS3808G09 SOT-23-6 (F1c), option 1", "U23 pin 6"),
             "SUP1_top": ("U50 TPS3808G09 SOT-23-6 (F1c), top side, pads 1.0 mm from the edge", "U23 pin 6"),
             "SUP1_top_edge05": ("U50 TPS3808G09 SOT-23-6 (F1c), option 2: top side, pads 0.5 mm from the edge", "U23 pin 6"),
             "R_CLK": ("R997 680 ohm 0402 (F3a)", "R15 pad 1"), "D_CLK": ("D9 BAT54C CLK, PDWN (F4e)", "U8 pin 8 (LTC2292 today)"),
             "D_VIN": ("D8 BAT54C VIN+, VIN- (F4e)", "R97 pad 1")}
    for part, (lab, anchor) in spots.items():
        pr = [r for r in place if r["part"] == part]
        rt = [r for r in route if r["part"] == part]
        if not all(r["found"] == "True" for r in pr):
            prow2.append([lab, "no room: no spot within 30 mm of the anchor", "-", "-", "-"])
            F[f"edge_{part}"] = "none"
            continue
        side = "top" if pr[0]["side"] == "F" else "bottom"
        routes = "; ".join(f"{r['role']}: {r['length_mm']} mm, {r['vias']} via, {r['layers'].replace('_SIG', '').replace('_PWR', '').replace(';', '+')}" for r in rt)
        extra = f"; cathode {pr[2]['cathode_to_decoupling_mm']} mm from {pr[2]['decoupling_cap']}" if part.startswith("D_") else ""
        prow2.append([lab,
                      f"{side} at ({pr[0]['part_x']}, {pr[0]['part_y']}), rot {pr[0]['rot']}, {'room found' if all(r['found'] == 'True' for r in pr) else 'no room'}",
                      f"{pr[0]['dist_from_anchor_mm']} mm from {anchor}", routes + extra,
                      f"{edge_clearance(g, pad_boxes(place, part)):.2f}"])
        F[f"edge_{part}"] = prow2[-1][-1]
    write_csv("placement.csv", ph, prow2)
    F["md_placement"] = md_table(ph, prow2, [0.18, 0.22, 0.13, 0.37, 0.1])
    F["n_spots_found"] = sum(1 for p in spots if all(r["found"] == "True" for r in place if r["part"] == p))
    F["n_spots"] = len(spots)
    for part in ("SUP1_bottom", "SUP1_top_edge05"):
        rt = [r for r in route if r["part"] == part]
        if not rt:
            continue
        F[f"{part}_len"] = f"{max(float(r['length_mm']) for r in rt):.1f}"
        F[f"{part}_vias"] = str(sum(int(r["vias"]) for r in rt))
    oh = ["Part", "LCSC", "Threshold", "Package", "JLC stock", "Why"]
    orow = [["TPS3808G09DBVR (TI)", "C24584", "0.84 V fixed", "SOT-23-6", "558", "Chosen: fixed threshold for a 0.9 V rail, 1 part, RESET held from 0.8 V"],
            ["TPS3808G09DBVR-TP (MCC)", "C54195068", "0.84 V fixed", "SOT-23-6", "2,335", "Second source, same pinout; datasheet not on file"],
            ["TPS3808G01 (TI WSON; XBLW SOT-23-6)", "C477447, C54796672", "0.405 V + divider", "WSON-6 / SOT-23-6", "3,000 / 711", "Adjustable: 2 more resistors"],
            ["TPS3840, TLV840, TLV803 families", "-", "watch their own VDD", "SOT-23", "many", "No separate SENSE pin at 0.9 V: would need VDD = 1V0 (TPS3840 needs 1.5 V)"]]
    write_csv("sup_options.csv", oh, orow)
    F["md_sup_options"] = md_table(oh, orow, [0.22, 0.14, 0.14, 0.12, 0.1, 0.28])

    # ---- records -----------------------------------------------------------------------------------------------
    ch = {r["refs"]: r for r in D["changes"]}
    fp = {r["refs"]: r for r in D["final"] if r["board"] == "1rx"}
    rh = ["Fix", "rx1_changes.csv (rx1-03 applies)", "final_parts.csv (1-RX)", "docs/board-changes.md row", "Status"]
    rrow = [["F1c supervisor", f"{ch['U50']['id']}: U50", f"U50 {fp['U50']['chosen_mpn']} {fp['U50']['lcsc']}", "U50 (1V0 supervisor, F1c), both", "decided (the user, 2026-12-01); 2-RX through par-12"],
            ["F3a CLK divider", f"{ch['R15']['id']}: R15 33 -> 68 ohm; {ch['R997']['id']}: R997 680 ohm", f"R997 {fp['R997']['chosen_mpn']} {fp['R997']['lcsc']}; R15 68 ohm C25131", "R15, R997 (CLK divider, F3a), 1-RX", "decided (the user, 2026-12-01)"],
            ["F4e BAT54C clamps", f"{ch['D8']['id']}: D8; {ch['D9']['id']}: D9", f"D8, D9 {fp['D8;D9']['chosen_mpn']} {fp['D8;D9']['lcsc']}", "D8, D9 (BAT54C clamps to 3V0, F4e), 1-RX", "decided (the user, 2026-12-01)"]]
    write_csv("records.csv", rh, rrow)
    F["md_records"] = md_table(rh, rrow, [0.14, 0.26, 0.26, 0.2, 0.14])

    # ---- the declined fixes ------------------------------------------------------------------------------------
    def bfix(name, pin, ph, key, fn=max):
        v = B["fixes"][name]
        return fn(r["pins"][pin][ph][key] for r in v.values())
    dh = ["Fix", "What", "Why it is not chosen", "Evidence (2026-11-25 run, no F1c, F3a or F4e)"]
    f1b_k = [k for k in B["fix_order"] if k.startswith("F1b 4.7u")][0]
    f1b_r = B["fix_order"][f1b_k]["rows"]["on-VCCINT-VCCAUX"]
    drow = [
        ["F1b", "4.7 uF from the U23 EN node to GND (RC delay with R996)", "The user: timing only; F1c makes the order design",
         f"1V0 before 1V8 worst {f1b_r['worst_ms']:+.2f}, best {f1b_r['best_ms']:+.2f} ms; stays timing; holds U23 on 18 ms per uF after 3V0 falls"],
        ["F2a", "Hold-up capacitance on 3V0 (10 to 220 uF) and any capacitor change", "The user: no capacitor change",
         f"+47 uF: removal CLK {sv(bfix('F2a +47u on 3V0 [U39 ti]', 'clk', 'down', 'over_max_v'), 2)} V (TI U39), {sv(bfix('F2a +47u on 3V0 [U39 nosink]', 'clk', 'down', 'over_max_v'), 3)} V (one-way U39), "
         f"but power-up VIN+ +{facts['f2a47_up_vin']} V over (3V0 slowed); +100 uF: power-up CLK +{facts['f2a100_up_clk']} V over"],
        ["F2b", "Bleeder 330 or 100 ohm on 3V3D", "The user: declined",
         f"removal CLK {sv(bfix('F2b bleeder 330 on 3V3D [U39 ti]', 'clk', 'down', 'over_max_v'), 2)} V (330 ohm), {sv(bfix('F2b bleeder 100 on 3V3D [U39 ti]', 'clk', 'down', 'over_max_v'), 2)} V (100 ohm): does not fix the case; 10 to 33 mA on 3V3D"],
        ["F2d", "Supervisor on 12 V that forces a power-off order", "The user: declined; no circuit forces an off order (F2c)", "not simulated: no feed from the earlier rail to the later one exists"],
        ["F5a", "R104 pull-up from 3V8 to 3V0", "The user: the F4e diodes cover the A6 case",
         f"with F4e and A6 at VPGMIN 2.0 V: CLK {F['vpg20_clk_over']} V over at power-up, no clamp current (the A6 table)"],
        ["F4a", "VIN series resistance 200 or 499 ohm", "The user: F4e instead",
         f"gain at 1 MHz {facts['f4a_gain1m_200']} / {facts['f4a_gain1m_499']} dB (rx1-02 chain); removal VIN clamp "
         f"{bfix('F3 R97/R99 200 ohm [U39 ti]', 'vinp', 'down', 'i_clamp_up_peak_ma'):.1f} / {bfix('F3 R97/R99 499 ohm [U39 ti]', 'vinp', 'down', 'i_clamp_up_peak_ma'):.1f} mA (11.8 mA before); still over the limit"],
        ["AVDD 3.3 V", "Raise the ADC rail to 3.3 V", "The user: rails stay the same on both boards", "not simulated"],
        ["F1a, F1d, F1e", "U23 EN from 1V0; EN divider on U18; PG chain from U17", "Do not work: 1.008 V is under the LD39200 EN high 1.2 V (st-ld39200-datasheet p.7); the divider depends on the 12 V ramp; the LMR51420 has no PG (ti-lmr51420-datasheet p.3)", "not routed"],
        ["F3b, F4b", "R15 alone at 100 ohm; a 10 pF Schottky of an assumed model on VIN", "Replaced: R15 alone does not lower the pin voltage; F4e uses a fitted BAT54C on all four pins", f"R15 100 ohm: CLK over {facts['f3b_over']} V (unchanged)"],
    ]
    write_csv("declined.csv", dh, drow)
    F["md_declined"] = md_table(dh, drow, [0.08, 0.22, 0.3, 0.4])

    # ---- the assumptions ---------------------------------------------------------------------------------------
    ah = ["#", "Assumption", "Value and sweep", "Effect on the result"]
    arow = [
        ["A1", "AD9237 clamp diode (the sheet gives no diode voltage)", "weak Is 1e-15 A / Rs 10 ohm, typ 1e-14 / 5, strong 1e-12 / 2", f"strong clamp with the weak BAT54C: {F['wcs_clk_ua']} uA on CLK at removal (the one set above 10 uA)"],
        ["A2", "LD39200 start-up (ST publishes no model)", "one exponential fitted to Figure 23, scaled to 0.1 and 0.3 ms", "sets the fast / slow corner; 1V8 and 3V3D ramps under 0.2 ms at the fast end"],
        ["A3", "U6 output resistance and swing", "20 ohm typ (p.2); 10 and 40 ohm; edge 1, 2, 3 ns", "removal currents move with it before the fixes; after: none above 10 uA"],
        ["A4", "Y2 start-up", "output at once or after 2 ms", "no change"],
        ["A5", "Loads are constant resistances at nominal voltage", "analysis/12_rail_loads", "sets the discharge of each rail"],
        ["A6", "LD39200 PG pulls low only above VIN = VPGMIN (the sheet states nothing below 1.25 V)", "1.25, 2.0, 2.8 V", f"at 2.0 V and above 3V3D starts before 3V0: CLK {F['vpg20_clk_over']} V over at power-up, no clamp current with F4e"],
        ["A7", "12 V rises in 1 ms (0.1 to 5 ms: no change) and is cut at once at removal", "-", "sudden removal is the worst case"],
        ["A8", "Clock held high during the slow transients", "toggling clock in the steady-state runs only", "worst case for the pin voltage"],
        ["A9", "U39 at 12 V removal (TI model sinks below VIN 2.2 V)", "TI model as supplied, and a one-way output with the pass-device body diode", f"removal over {F['dn_over_ti_clk']} V (TI) and {F['dn_over_ns_clk']} V (one-way) on CLK; the truth lies between"],
        ["A10", "Earlier F4b Schottky of an assumed model", "replaced by A11", "kept for the before runs only"],
        ["A11", "BAT54C model fitted to the Nexperia curves", f"typ {C['bat54c']['typ']['rms_mv']:.1f} mV rms, weak {C['bat54c']['weak']['rms_mv']:.1f}, strong (125 C) {C['bat54c']['strong']['rms_mv']:.1f}; reverse current of Figure 2 read from the plot", "weak end + strong clamp is the only set above 10 uA; 125 C raises the PDWN low level to 2.3 V"],
        ["A12", "TPS3808 model from its sheet", f"VIT 0.84 V +/-1.5 %, hysteresis 1 to 2.5 %, td 12 / 20 / 28 ms, open below VPOR 0.8 V", "release 12 to 28 ms after 1V0; no pin result depends on it"],
        ["A13", "AD9237 CLK receiver threshold 1.4 V; noise on the clock net 1, 5, 10 mV rms", "no sheet value, no measurement", "pulse widths and added jitter; lay-03 should measure the clock net"],
        ["A14", "Room search at the LTC2292 pads (U8 is still the LTC2292 on kicad-1rx/)", "the AD9237 is 5 x 5 mm at the same centre", "re-checked when rx1-03 places the AD9237"],
    ]
    write_csv("assumptions.csv", ah, arow)
    F["md_assumptions"] = md_table(ah, arow, [0.05, 0.3, 0.3, 0.35])

    # ---- small numbers the deck text quotes ----------------------------------------------------------------------
    F["dn_over_ms"] = f"{max(cases[t]['pins'][p]['down']['t_over_us'] for t in ti for p in ('clk', 'vinp')) / 1000:.1f}"
    adc_off = [after(r, groups_main) for r in ("off-3V3A-3V0", "off-1V8-3V0", "off-3V3D-3V0")]
    F["adc_off_min"] = f"{min(a[0] for a in adc_off):.2f}"
    F["adc_off_max"] = f"{max(a[1] for a in adc_off):.2f}"
    F["bat_drop_hi5"] = f"{float(F['clk_f3a_hi5_hi']) - float(F['clk_hi5_hi']):.3f}"
    F["thr_shift_ns"] = f"{0.1 / JIT['slew']['f3a_bat']['worst_v_per_ns']:.2f}"
    for k in ("typ", "weak", "strong"):
        F[f"bat_fit_{k}"] = f"{C['bat54c'][k]['rms_mv']:.1f}"
    F["bat_cap_max"] = f"{C['bat54c']['typ']['cap_max_pf']:.2f}"
    F["wcs_ratio_vin"] = f"{bp['vinp']['down']['i_adc_ma'] / max(wcs[t]['down']['vinp']['i_adc_ma'] for t in wcs):.0f}"
    F["wcs_ratio_clk"] = f"{bp['clk']['down']['i_adc_ma'] / max(wcs[t]['down']['clk']['i_adc_ma'] for t in wcs):.0f}"
    F["cath_D_VIN"], F["cath_D_CLK"] = (next(r for r in place if r["part"] == p and r["role"] == "3V0")["cathode_to_decoupling_mm"]
                                         for p in ("D_VIN", "D_CLK"))
    F["cap_D_VIN"], F["cap_D_CLK"] = (next(r for r in place if r["part"] == p and r["role"] == "3V0")["decoupling_cap"]
                                       for p in ("D_VIN", "D_CLK"))

    # ---- the PDWN low level ------------------------------------------------------------------------------------
    pl = C["pdwn_low"]
    F["pdwn_low_25"], F["pdwn_low_85"], F["pdwn_low_125"] = (f"{pl[k]['v_pdwn']:.3f}" for k in ("typ", "t85", "strong"))
    F["pdwn_low_85_ua"], F["pdwn_low_125_ua"] = f"{pl['t85']['i_d9b_ua']:.1f}", f"{pl['strong']['i_d9b_ua']:.0f}"
    F["pdwn_low_weak"] = f"{pl['weak']['v_pdwn']:.4f}"

    # ---- bring-up (lay-03) --------------------------------------------------------------------------------------
    lh = ["Signal (probe)", "Simulated with the chosen set", "Why it is measured"]
    ifc = [t for t in ti if t.split("_")[3] == "if0"]

    def r2(f_, tagset=ifc, nd=2):
        v = [f_(cases[t]) for t in tagset]
        return f"{min(v):.{nd}f} to {max(v):.{nd}f}"
    lrow = [
        ["12 V removal: 12 V, 3V0, 3V3D, 1V8, 1V0 together (trigger on 12 V)",
         f"3V0 falls to 10 % {F['fall10_ti_3V0']} ms (TI U39) or {F['fall10_ns_3V0']} ms (one-way) after 12 V; 3V3D {F['fall10_ti_3V3D']} ms, 1V8 {F['fall10_ti_1V8']} ms, 1V0 {F['fall10_ti_1V0']} ms",
         "U39 output at removal (A9) and the off order; the simulation brackets it with two U39 models"],
        ["CLK, VIN+, PDWN at 12 V removal, against 3V0 + 0.3 V",
         f"worst pin over the limit {F['dn_over_ti_vinp']} V (VIN), {F['dn_over_ti_clk']} V (CLK), {F['dn_over_ti_pdwn']} V (PDWN) with the TI U39; "
         f"BAT54C peak {F['bat_ti_D8A']} mA (D8A), {F['bat_ti_D9A']} mA (D9A)",
         "F4e: the diodes carry the current; the AD9237 clamps should stay under 10 uA"],
        ["CLK at power-up and in steady state (3V0 and CLK on the scope)",
         f"CLK high {F['clk_nom_hi']} V nominal, {F['clk_hi2_hi']} V at 3V3D +2 % and 3V0 -2 %, against the limit 3V0 + 0.3 V; rise {F['clk_nom_rise']} ns, duty {F['clk_nom_duty']} %",
         "F3a divider; the 3V0 and 3V3D tolerance, receiver threshold (A13) and the real U6 edge"],
        ["PDWN low level, FPGA driving low (DC)", f"{F['pdwn_low_25']} V at 25 C, {F['pdwn_low_85']} V at 85 C (D9B reverse current through R992 10k); under 0.8 V (VIL max)", "F4e side effect; 125 C would give 2.3 V (A11)"],
        ["1V0, U23 EN node, 1V8, 3V3D at power-up",
         f"1V0 reaches 0.84 V at {F['t_1v0vit_min']} to {F['t_1v0vit_max']} ms; U23 EN rises at {F['t_u23_min']} to {F['t_u23_max']} ms (12 to 28 ms after 1V0, CT open); "
         f"1V8 90 % point {F['m_on-VCCINT-VCCAUX']} ms after 1V0's; 3V3D {F['m_on-VCCAUX-VCCO']} ms after 1V8's",
         "F1c: confirms the DS181 order 1V0, 1V8, 3V3D by design and the CT-open delay"],
        ["U23 power-good level at low VIN (3V8 under 2.8 V, U25 EN)", f"A6: if PG does not pull low below VIN 2.0 V, 3V3D starts at {v20[2].split(' (')[0]} ms, before 3V0 EN; CLK {F['vpg20_clk_over']} V over, no clamp current",
         "A6: the LD39200 sheet states no PG behaviour below VIN 1.25 V (st-ld39200-datasheet p.7)"],
        ["3V0 EN level and the start of 3V3A, 1V8, 3V3D", f"3V0 passes the EN level at {F['t_en_min']} to {F['t_en_max']} ms; 3V3A starts {F['start_3v3a_after_3v0']} ms after 3V0 starts", "EN chain of rx1-seq A"],
        ["Clock net noise (CLK pin, AC coupled, 20 MHz bandwidth)", "unknown: the report uses 1, 5 and 10 mV rms", "A13: decides whether the clock path matters above 1 MHz"],
    ]
    write_csv("lay03_chosen.csv", lh, lrow)
    F["md_lay03"] = md_table(lh, lrow, [0.3, 0.45, 0.25])

    # ---- adc and fpga needs --------------------------------------------------------------------------------------
    nh = ["Requirement", "Where it comes from", "Damage limit or recommendation", "Held by", "Result with the chosen set"]
    nrow = [
        ["VIN+, VIN-, CLK, PDWN between AGND - 0.3 V and AVDD + 0.3 V at all times", "adi-ad9237-datasheet p.7 (absolute maximum); the sheet gives no clamp current (p.7, p.10)",
         "Damage limit", "Rail order, F3a, F4e clamps to 3V0", f"power-up: closest pin {F['up_over_worst']} V ({F['up_worst_pin']}); removal: over by at most {F['dn_over_worst_ti']} V ({F['dn_worst_pin_ti']}, TI U39), no AD9237 clamp current above {F['adc_clamp_max_na_all']} nA"],
        ["3V0 (AVDD) up before 3V3A, 1V8, 3V3D", "adi-ad9237-datasheet p.7: the IF op-amp, FPGA outputs and U6 sit on those rails", "Damage limit",
         "U24 and U23 EN from 3V0, U25 EN from the U23 PG (rx1-seq A)", f"all 8 corners: starts after the 3V0 EN ({F['t_en_min']} to {F['t_en_max']} ms)"],
        ["CLK high level at most AVDD + 0.3 V in steady state", "adi-ad9237-datasheet p.7; U6 swings to 3V3D (3.3 V on AVDD 3.0 V)", "Damage limit", "F3a: R15 68 ohm and 680 ohm to GND",
         f"{F['clk_nom_hi']} V nominal, {F['clk_hi2_hi']} V at 2 %, {F['clk_hi5_hi']} V at 5 % ({F['clk_hi5_margin']} V): inside the limit at every rate and supply"],
        ["Pins stay inside the limit while 3V0 falls at 12 V removal", "adi-ad9237-datasheet p.7", "Damage limit", "Nothing can force the off order; F4e clamps take the current",
         f"over by {F['dn_over_ti_vinp']} V (VIN), {F['dn_over_ti_clk']} V (CLK) in the TI U39 case, {F['dn_over_worst_ns']} V at most with a one-way U39; AD9237 clamp at most {F['dn_clamp_na_ti_vinp']} nA (VIN)"],
        ["CLK pulse width high and low at least 8.8 ns, period at least 25 ns (AD9237BCP-40)", "adi-ad9237-datasheet p.5 Table 4", "Specification", "U6 and Y2 duty; DCS retimes the falling edge (p.19, p.21 Table 10)",
         f"shortest pulse {F['clk_min_pw_40']} ns at 40 MSPS, {F['clk_min_pw_30']} at 30, {F['clk_min_pw_20']} at 20; MODE at {F['mode_frac']} AVDD = DCS on"],
        ["CLK, PDWN, VIN input current within +/-10 uA", "adi-ad9237-datasheet p.4 Table 2", "Specification (the pass mark used for the clamp current)", "F4e", f"at most {F['adc_clamp_max_na_all']} nA over the main set"],
        ["PDWN low level at most 0.8 V, high at least 2.0 V", "adi-ad9237-datasheet p.4 Table 2", "Specification", "FPGA output through R992 10k, D9B reverse current", f"{F['pdwn_low_85']} V at 85 C; {F['pdwn_low_125']} V at 125 C (open item)"],
    ]
    write_csv("adc_needs.csv", nh, nrow)
    F["md_adc_needs"] = md_table(nh, nrow, [0.2, 0.2, 0.15, 0.2, 0.25])
    fh = ["Requirement", "Where it comes from", "Damage limit or recommendation", "Held by", "Result with the chosen set"]
    frow2 = [
        ["VCCINT and VCCBRAM together (one rail, 1V0)", "amd-ds181-artix7-datasheet p.8", "Recommendation", "one rail (U17)", "yes"],
        ["VCCINT (1V0) before VCCAUX (1V8)", "amd-ds181-artix7-datasheet p.8: for minimum current and 3-stated I/O at power-on", "Recommendation, not a damage limit",
         "F1c: U50 holds U23 EN low until 1V0 > 0.84 V", f"1V8 90 % point {F['m_on-VCCINT-VCCAUX']} ms after 1V0 (was {F['mb_on-VCCINT-VCCAUX']} ms)"],
        ["VCCINT (1V0) before VCCO (3V3D)", "amd-ds181-artix7-datasheet p.8", "Recommendation", "F1c, then the U23 PG enables U25", f"{F['m_on-VCCINT-VCCO']} ms (was {F['mb_on-VCCINT-VCCO']} ms)"],
        ["VCCAUX (1V8) before VCCO (3V3D)", "amd-ds181-artix7-datasheet p.8", "Recommendation", "U23 PG to U25 EN", f"{F['m_on-VCCAUX-VCCO']} ms"],
        ["VCCINT (1V0) and VCCAUX (1V8) before VCCO (3V3D) if the LD39200 PG pulls low only from VIN 2.0 or 2.8 V (A6)", "amd-ds181-artix7-datasheet p.8; the PG level below VIN 1.25 V is not on the sheet (st-ld39200-datasheet p.7)", "Recommendation",
         "Not held: U25 follows its EN (R104 to 3V8) before 3V0 and U23 start", f"A6 case only: 3V3D starts at {F['a6_vcco_start']} ms, before 1V0 passes 0.84 V ({F['a6_vccint_vit']} ms) and before 1V8 starts ({F['a6_vccaux_start']} ms); with PG as assumed in the main set the order holds"],
        ["VCCO - VCCAUX at most 2.625 V for at most 300 ms per cycle (125 C)", "amd-ds181-artix7-datasheet p.8, p.9", "Reliability limit", "U25 starts only with 1V8 above 1.656 V", f"max {F['vcco_vccaux_max']} V, {F['vcco_vccaux_over_ms']} ms over in the main set; A6 case up to {F['a6_vm_28']} V, only {F['a6_vm_margin']} V under the limit and 0 ms over (thin margin)"],
        ["Each rail ramps GND to 90 % in 0.2 to 50 ms", "amd-ds181-artix7-datasheet p.9 Table 7", "Specification", "LD39200 start-up (1V8, 3V3D) is its own", f"1V0 {F['ramp_1v0']} ms; 1V8 {F['ramp_1v8']} ms and 3V3D {F['ramp_3v3d']} ms: fast corner under 0.2 ms (open item)"],
        ["Power-off in the reverse order (VCCO, VCCAUX, VCCINT)", "amd-ds181-artix7-datasheet p.8: for minimum current and 3-stated I/O", "Recommendation, not a damage limit", "nothing can force it", f"3V3D before 1V8 holds; 1V8 and 3V3D after 1V0 do not ({F['m_off-VCCAUX-VCCINT']} and {F['m_off-VCCO-VCCINT']} ms): accepted by the user, 2026-12-01"],
    ]
    write_csv("fpga_needs.csv", fh, frow2)
    F["md_fpga_needs"] = md_table(fh, frow2, [0.2, 0.2, 0.15, 0.2, 0.25])

    return F


if __name__ == "__main__":
    out = build({"f4a_gain1m_200": "", "f4a_gain1m_499": "", "f3b_over": ""})
    print(len(out), "facts")
    if "--print" in sys.argv:
        for k, v in out.items():
            if not k.startswith("md_"):
                print(f"{k} = {v}")
