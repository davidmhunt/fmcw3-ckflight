#!/usr/bin/env python3
"""Pictures and result charts of `analysis/if_adc/` (IFA-01 to IFA-09) -> `build/fig/` (gitignored).

Two kinds of figure. Circuit pictures: crops of the KiCad schematic with the parts of the evaluation boxed in red (`tools/pictures.py`),
and one block diagram of the whole IF chain. Result charts: drawn from `sim/survey.json`, the hand-over `if_adc.yaml` and the stored
simulation results in `sim/`; nothing is typed here except labels and drawing positions.

    ./run uv run python analysis/if_adc/diagrams.py
"""
from __future__ import annotations

import glob
import json
import pathlib
import sys
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import yaml  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pictures as PIC  # noqa: E402

FIG_DIR = HERE / "build" / "fig"
CACHE_DIR = HERE / "build" / "sch_cache"
SURVEY_JSON = HERE / "sim" / "survey.json"
HANDOVER = ROOT / "analysis" / "_shared" / "handover" / "if_adc.yaml"
ROOT_SCH = ROOT / "kicad" / "fmcw3.kicad_sch"

BLUE = "#1d4ed8"
ORANGE = "#d97706"
RED = "#dc2626"
GREEN = "#15803d"
SLATE = "#334155"
GREY = "#94a3b8"
PURPLE = "#7c3aed"
FS = 9.0
SIZE = (7.2, 5.4)

# schematic crops: file name -> (refs on one sheet, title)
CROPS = {
    "sch_if_rx1.png": (["L14", "L15", "C36", "C37", "C38", "R31", "R38", "R39", "R40", "C39", "C40"], "RX1 IF network and the feedback of U45C, U45D (sheet opamp_amp)"),
    "sch_if_rx2.png": (["L12", "L13", "C13", "C9", "C16", "C33", "C34", "R26", "R28", "R29", "R30"], "RX2 IF network and the feedback of U45A, U45B (sheet opamp_amp)"),
    "sch_u8.png": (["U8", "R98", "R100", "R93", "R20", "R21"], "Converter U8 inputs, straps and clock (sheet adc)"),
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


def _arrow(ax, p, q, color=SLATE, label="", dy=0.1, ha="center", lpos=0.5, fs=FS):
    ax.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle="-|>", color=color, lw=1.5), zorder=3)
    if label:
        ax.text(p[0] + (q[0] - p[0]) * lpos, p[1] + (q[1] - p[1]) * lpos + dy, label, ha=ha, va="bottom", fontsize=fs, color=color)


def _row(sv, rid):
    return sv["rows"][rid]


def _val(sv, rid, k="typ", n=1):
    v = _row(sv, rid)[k]
    return "n/a" if v is None else f"{float(v):.{n}f}"


def _rows_chart(sv, ids, labels, title, xlabel, name, size=SIZE, log=False):
    """Typical and worst value of each row on one axis, with its limit tick; a row with no value is named in the margin."""
    fig, ax = plt.subplots(figsize=size)
    ys = np.arange(len(ids))[::-1]
    for y, rid, lab in zip(ys, ids, labels):
        q = _row(sv, rid)
        if q["typ"] is None:
            ax.text(0.02, y, f"{lab}: no value", transform=ax.get_yaxis_transform(), va="center", fontsize=FS, color=RED)
            continue
        w = q["worst"] if q["worst"] is not None else q["typ"]
        ax.plot([q["typ"], w], [y, y], color=GREY, lw=3, zorder=1)
        ax.plot([q["typ"]], [y], "D", color=BLUE, ms=7, zorder=3)
        ax.plot([w], [y], "o", color=ORANGE, ms=7, zorder=3)
        if q["limit"] is not None:
            ax.plot([q["limit"], q["limit"]], [y - 0.32, y + 0.32], color=RED, lw=2.5, zorder=2)
        if q.get("limit_hi") is not None:
            ax.plot([q["limit_hi"], q["limit_hi"]], [y - 0.32, y + 0.32], color=RED, lw=2.5, zorder=2)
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


# ------------------------------------------------------------------------------------------------ circuit pictures
def _trim(path: pathlib.Path, pad: int = 24) -> None:
    """Cut the white border of a schematic crop (the crop is drawn on a wide canvas), keeping a margin."""
    from PIL import Image, ImageChops
    im = Image.open(path).convert("RGB")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    box = ImageChops.difference(im, bg).getbbox()
    if box:
        box = (max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, im.width), min(box[3] + pad, im.height))
        im.crop(box).save(path)


def crops() -> list[str]:
    done = []
    for fn, (refs, title) in CROPS.items():
        try:
            PIC.sch_crop(ROOT_SCH, refs, FIG_DIR / fn, CACHE_DIR, margin=8.0, title=title)
            _trim(FIG_DIR / fn)
            done.append(fn)
        except (KeyError, SystemExit) as exc:
            print(f"[diagrams] schematic crop {fn} not made: {exc}", file=sys.stderr)
    return done


def fig_chain(sv, ho) -> None:
    """The whole IF chain: mixer output to the decimated samples, with the typical level or gain of each stage."""
    g = ho["if_gain_vs_frequency"]["value"]["channels"]["RX1"]["named_points_db"]
    nf = ho["board_noise_figure"]["value"]["channels"]["RX1"]["vented"]
    dec = ho["decimator_response"]["value"]
    fig, ax = plt.subplots(figsize=(12.0, 4.6))
    ax.set_xlim(-0.2, 13.6)
    ax.set_ylim(-0.2, 4.6)
    ax.axis("off")
    ax.set_title("IF chain of the 2-RX board, RX1 shown (RX2 is the same circuit): mixer U29 to the decimated samples", fontsize=FS + 3, fontweight="bold", color=SLATE)
    w, h, step, y = 1.9, 1.7, 2.3, 1.7
    keys = ["g_100k", "g_1m", "g_2m"]
    gtxt = "\n".join(f"{k[2:].replace('k', ' kHz').replace('m', ' MHz')}: {g[k]['typ']:+.1f} dB" for k in keys)
    _block(ax, 0.0, y, w, h, "U29 mixer IF", "open-collector outputs\n50 ohm pull-ups to 5V\n(R51, R52)", ec=ORANGE, fc="#fffbeb")
    _block(ax, step, y, w, h, "IF network", "L14, L15 2.2 uH\nC36 2.2 nF\nC37, C38 10 nF (AC)")
    _block(ax, 2 * step, y, w, h, "U45 LT6232", "differential\ngain stage\n10 k / 1 k, 5 pF")
    _block(ax, 3 * step, y, w, h, "R98, R100", "49.9 ohm\nC166-C168 100 pF\nalias filter")
    _block(ax, 4 * step, y, w, h, "U8 LTC2292", "12 bit, 40 MSPS\nSENSE at VDD:\n+-1 V peak", ec=BLUE)
    _block(ax, 5 * step, y, w, h, "FPGA FIR", f"{dec['filter']['taps']} taps\ndecimate by {dec['filter']['decimation']}\nout {dec['rate']['output_hz'] / 1e6:g} MSPS", ec=ORANGE, fc="#fffbeb")
    for i in range(5):
        _arrow(ax, (i * step + w, y + h / 2), ((i + 1) * step, y + h / 2))
    ax.text(step, y + h + 0.45, "IFA-01 gain and corners", fontsize=FS, color=SLATE, ha="left")
    ax.text(2 * step, y - 0.3, "IFA-05 loop, common mode, settling", fontsize=FS, color=SLATE, ha="left", va="top")
    ax.text(4 * step, y + h + 0.45, "IFA-04 leakage headroom, IFA-06 pins", fontsize=FS, color=SLATE, ha="left")
    ax.text(5 * step, y - 0.3, "IFA-03 as-built decimator", fontsize=FS, color=SLATE, ha="left", va="top")
    ax.text(0.0, 0.25, f"Typical vented: IF gain {gtxt.replace(chr(10), ', ')};  board NF at 100 kHz {nf['nf_db']['at_100khz']['as_built']:.1f} dB as built, {nf['nf_db']['at_100khz']['ideal']:.1f} dB with an ideal decimator.",
            fontsize=FS, color=SLATE)
    _save(fig, "if00_chain.png")


def fig_stubs(sv) -> None:
    """The probe stubs: a bridged solder jumper from an IF or converter-input net to a 1 mm pad, drawn as the shunt capacitance it adds."""
    r = sv["rows"]["ifa01_probe_stubs"]
    fig, ax = plt.subplots(figsize=(10.0, 3.4))
    ax.set_xlim(-0.2, 11.0)
    ax.set_ylim(-0.2, 3.2)
    ax.axis("off")
    ax.set_title("Bridged probe jumpers on the IF nets (JP5 to JP12): the stub is a shunt capacitance to the plane under the pad", fontsize=FS + 2, fontweight="bold", color=SLATE)
    w, h, y = 2.2, 1.4, 1.2
    _block(ax, 0.0, y, w, h, "IF net", "/mixer/IF1+ IF1- IF2+ IF2-\n/ADC1+ ADC1- ADC2+ ADC2-\n(mixer pins, converter side)", ec=BLUE)
    _block(ax, 3.2, y, w, h, "JPn bridged", "SolderPad_2_Bridge\n0.95 x 0.6 mm\njoins the pad at DC", ec=ORANGE, fc="#fffbeb")
    _block(ax, 6.4, y, w, h, "Probe pad Un", "SolderPad_1_Circle\n1.0 mm circle", ec=ORANGE, fc="#fffbeb")
    _block(ax, 9.0, y, 1.9, h, "C stub", f"{r['typ']:.2f} pF to\nthe L2 plane", ec=RED, fc="#fef2f2")
    for x0, x1 in ((w, 3.2), (3.2 + w, 6.4), (6.4 + w, 9.0)):
        _arrow(ax, (x0, y + h / 2), (x1, y + h / 2))
    ax.text(0.0, 0.5, f"{r['corner']}.", fontsize=FS, color=SLATE)
    ax.text(0.0, 0.1, f"Reference: {r['limit']:g} pF, the +-5 % tolerance of one 100 pF converter-pin capacitor (C163 to C168); the stub is under it.", fontsize=FS, color=SLATE)
    _save(fig, "ifa01_stubs.png")


def fig_decimator_block(ho) -> None:
    """The as-built decimating FIR: 40 MSPS in, 121 taps, divide by 20, 16 bit words."""
    dec = ho["decimator_response"]["value"]
    wd = dec["words"]
    fig, ax = plt.subplots(figsize=(10.0, 3.2))
    ax.set_xlim(-0.2, 11.0)
    ax.set_ylim(-0.2, 3.0)
    ax.axis("off")
    ax.set_title("As-built decimator (firmware commit cb7f097, spec/firmware/decimator.yaml)", fontsize=FS + 2, fontweight="bold", color=SLATE)
    w, h, y = 2.2, 1.6, 0.9
    _block(ax, 0.0, y, w, h, "U8 samples", f"{dec['rate']['input_hz'] / 1e6:g} MSPS\n{wd['data_bits']} bit words", ec=BLUE)
    _block(ax, 2.9, y, w, h, "FIR filter", f"{dec['filter']['taps']} taps, {wd['coefficient_bits']} bit coefficients\n({wd['coefficient_fraction_bits']} fraction bits)\naccumulator {wd['accumulator_bits']} bit", ec=ORANGE, fc="#fffbeb")
    _block(ax, 5.8, y, w, h, f"keep 1 of {dec['filter']['decimation']}", f"{dec['rate']['output_hz'] / 1e6:g} MSPS\nNyquist {dec['rate']['nyquist_hz'] / 1e6:g} MHz", ec=ORANGE, fc="#fffbeb")
    _block(ax, 8.7, y, w, h, "Round to 16 bit", f"{wd['rounding'].replace('_', ' ')}\nstep {wd['output_step_accumulator_units']:g} converter codes at unity gain", ec=ORANGE, fc="#fffbeb")
    for i in range(3):
        _arrow(ax, (i * 2.9 + w, y + h / 2), ((i + 1) * 2.9, y + h / 2))
    _save(fig, "ifa03_block.png")


def fig_leak_block(sv) -> None:
    """Leakage path: TX leakage tone through the mixer to the converter, with the numbers of the placeholder case."""
    fig, ax = plt.subplots(figsize=(10.0, 3.4))
    ax.set_xlim(-0.2, 11.0)
    ax.set_ylim(-0.2, 3.2)
    ax.axis("off")
    ax.set_title("Leakage path at the placeholder isolation: from the mixer's IF output into the converter", fontsize=FS + 2, fontweight="bold", color=SLATE)
    w, h, y = 2.2, 1.6, 1.0
    _block(ax, 0.0, y, w, h, "Mixer IF", "240 ohm source\nleakage beat tone\n(rf_chain hand-over)", ec=ORANGE, fc="#fffbeb")
    _block(ax, 2.9, y, w, h, "IF network, U45", "gain stage with\nrails 3V3A and VCM", ec=BLUE)
    _block(ax, 5.8, y, w, h, "R98, R100, C166-8", "converter pins\nclamp at VDD + 0.3 V", ec=BLUE)
    _block(ax, 8.7, y, w, h, "U8 input", "+-1 V peak\nfull scale", ec=BLUE)
    for i in range(3):
        _arrow(ax, (i * 2.9 + w, y + h / 2), ((i + 1) * 2.9, y + h / 2))
    ax.text(0.0, 0.35, f"At 40 dB isolation: headroom {_val(sv, 'ifa04_headroom_fs')} dB typical, {_val(sv, 'ifa04_headroom_fs', 'worst')} dB worst (negative = the stage clips); the isolation for full scale is {_val(sv, 'ifa04_iso_full_scale')} dB typical.",
            fontsize=FS, color=SLATE)
    _save(fig, "ifa04_block.png")


# ------------------------------------------------------------------------------------------------ result charts
def fig_gain(ho, only: str | None = None) -> None:
    gch = ho["if_gain_vs_frequency"]["value"]
    f = np.array(gch["frequency_hz"], dtype=float)
    fig, ax = plt.subplots(figsize=(7.2, 5.4))
    for ch, col, ls in (("RX1", BLUE, "-"), ("RX2", ORANGE, "--")):
        c = gch["channels"][ch]
        if only and ch != only:
            ax.plot(f, c["typ_db"], ":", color=GREY, lw=1.5, label=f"{ch} typical, for comparison")
            continue
        ax.fill_between(f, c["lowest_db"], c["highest_db"], color=col, alpha=0.15, lw=0)
        ax.plot(f, c["typ_db"], ls, color=col, lw=2, label=f"{ch} typical, band = lowest to highest")
    t = np.array(gch["channels"]["RX1"]["typ_db"], dtype=float)
    ref = float(np.interp(1e5, f, t))
    ax.axvspan(2e4, 2e6, color=GREEN, alpha=0.06)
    ax.axhline(ref + 1, color=RED, lw=1, ls=":")
    ax.axhline(ref - 1, color=RED, lw=1, ls=":", label="+-1 dB about the 100 kHz typical gain")
    ax.set_xscale("log")
    ax.set_xlabel("IF frequency (Hz), green: 20 kHz to 2 MHz", fontsize=FS)
    ax.set_ylabel("gain, mixer output to converter pins (dB)", fontsize=FS)
    ax.set_title("IF gain against frequency, " + (only or "RX1 and RX2"), fontsize=FS + 2, fontweight="bold", color=SLATE)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=FS, loc="lower left")
    _save(fig, "ifa01_gain.png" if not only else f"ifa01_gain_{only.lower()}.png")


def fig_jitter(ho) -> None:
    j = ho["board_noise_figure"]["value"]["jitter"]
    tj = j["clock_s_rms"]
    f = np.logspace(5, np.log10(2e7), 100)
    fig, ax = plt.subplots(figsize=(7.2, 5.4))
    ax.plot(f, -20 * np.log10(2 * np.pi * f * tj), color=BLUE, lw=2, label="jitter-limited SNR of a full-scale tone")
    for f0, key in ((1e6, "snr_1mhz_db"), (2e6, "snr_2mhz_db")):
        ax.plot([f0], [j[key]], "o", color=ORANGE, ms=7)
        ax.annotate(f"{j[key]:.1f} dB", (f0, j[key]), textcoords="offset points", xytext=(6, 6), fontsize=FS)
    ax.set_xscale("log")
    ax.set_xlabel("tone frequency (Hz)", fontsize=FS)
    ax.set_ylabel("SNR limit from clock jitter (dB)", fontsize=FS)
    ax.set_title("Clock-jitter limit on the SNR of the converter", fontsize=FS + 2, fontweight="bold", color=SLATE)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=FS)
    _save(fig, "ifa02_jitter.png")


def fig_nf(ho) -> None:
    nfv = ho["board_noise_figure"]["value"]
    fig, ax = plt.subplots(figsize=(7.2, 5.4))
    cases = ["vented", "worst_hot"]
    x = np.arange(len(cases) * 2)
    labs, vals, cols = [], [], []
    for ch in ("RX1", "RX2"):
        for case in cases:
            labs.append(f"{ch}\n{case}")
    k = 0
    w = 0.38
    for ci, ch in enumerate(("RX1", "RX2")):
        for ji, case in enumerate(cases):
            d = nfv["channels"][ch][case]["nf_db"]["at_100khz"]
            xi = ci * len(cases) + ji
            ax.bar(xi - w / 2, d["as_built"], w, color=ORANGE, label="as built" if k == 0 else None)
            ax.bar(xi + w / 2, d["ideal"], w, color=BLUE, label="ideal decimator" if k == 0 else None)
            ax.text(xi - w / 2, d["as_built"] + 0.4, f"{d['as_built']:.1f}", ha="center", fontsize=FS)
            ax.text(xi + w / 2, d["ideal"] + 0.4, f"{d['ideal']:.1f}", ha="center", fontsize=FS)
            k += 1
    ax.set_xticks(x)
    ax.set_xticklabels(labs, fontsize=FS)
    ax.set_ylabel("board noise figure at 100 kHz (dB)", fontsize=FS)
    ax.set_title("Board noise figure, antenna port to samples, at 100 kHz", fontsize=FS + 2, fontweight="bold", color=SLATE)
    ax.grid(axis="y", alpha=0.3)
    ax.legend(fontsize=FS)
    _save(fig, "ifa02_nf.png")


def fig_floor(ho) -> None:
    nfv = ho["board_noise_figure"]["value"]
    f = np.array(nfv["frequency_hz"], dtype=float)
    fig, ax = plt.subplots(figsize=(7.2, 5.4))
    for case, ls in (("vented", "-"), ("worst_hot", "--")):
        c = nfv["channels"]["RX1"][case]["floor_curve_dbm_hz"]
        ax.plot(f, c["as_built"], ls, color=ORANGE, lw=2, label=f"as built, {case}")
        if "ideal" in c:
            ax.plot(f, c["ideal"], ls, color=BLUE, lw=2, label=f"ideal decimator, {case}")
    ax.axhline(-174, color=GREY, lw=1, ls=":", label="kT (-174 dBm/Hz)")
    ax.set_xscale("log")
    ax.set_xlabel("IF frequency (Hz)", fontsize=FS)
    ax.set_ylabel("noise floor at the antenna port (dBm/Hz)", fontsize=FS)
    ax.set_title("RX1 noise floor against frequency", fontsize=FS + 2, fontweight="bold", color=SLATE)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=FS)
    _save(fig, "ifa02_floor.png")


def fig_decimator(ho) -> None:
    r = ho["decimator_response"]["value"]["response"]
    f = np.array(r["frequency_hz"], dtype=float)
    g = np.array(r["gain_db"], dtype=float)
    fig, ax = plt.subplots(figsize=(7.2, 5.4))
    ax.plot(f, g, "-o", color=ORANGE, ms=3, lw=1.8, label="as-built response at the converter frequency")
    nyq = ho["decimator_response"]["value"]["rate"]["nyquist_hz"]
    ax.axvline(nyq, color=RED, lw=1.5, ls="--", label="output Nyquist (images fold below it)")
    pk = ho["decimator_response"]["value"]["passband"]["peak_db"]
    ax.axhline(pk - ho["decimator_response"]["value"]["alias_rejection_db"]["required"], color=GREEN, lw=1.2, ls=":", label="level the images need to stay under")
    ax.set_xscale("log")
    ax.set_xlabel("frequency at the converter (Hz)", fontsize=FS)
    ax.set_ylabel("gain (dB, filter plus word scaling)", fontsize=FS)
    ax.set_title("As-built decimator: response of the 121-tap filter", fontsize=FS + 2, fontweight="bold", color=SLATE)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=FS, loc="center right")
    _save(fig, "ifa03_response.png")


def _leak(name):
    for f in glob.glob(str(HERE / "sim" / "leakage" / "*.json")):
        d = json.loads(pathlib.Path(f).read_text())
        if d["spec"]["name"] == name:
            return d
    return None


def fig_leak_wave() -> None:
    fig, axs = plt.subplots(1, 2, figsize=(10.0, 4.4), sharey=True)
    for ax, name, ttl in ((axs[0], "iso40", "40 dB isolation (placeholder)"), (axs[1], "iso52.5", "52.5 dB isolation")):
        d = _leak(name)
        if d is None:
            ax.text(0.5, 0.5, f"{name}: no stored run", transform=ax.transAxes, ha="center", color=RED)
            continue
        lr = d["last_ramp"]
        t = np.array(lr["t_s"]) * 1e6
        ax.plot(t, lr["src_diff"], color=GREY, lw=1.2, label="mixer output, open circuit")
        ax.plot(t, lr["diff"], color=BLUE, lw=1.8, label="converter pins, differential")
        ax.axhline(1.0, color=RED, lw=1.5)
        ax.axhline(-1.0, color=RED, lw=1.5, label="converter full scale +-1 V")
        ax.set_title(ttl, fontsize=FS + 1, color=SLATE)
        ax.set_xlabel("time in the last ramp (us)", fontsize=FS)
        ax.grid(alpha=0.3)
    axs[0].set_ylabel("differential voltage (V)", fontsize=FS)
    axs[0].legend(fontsize=FS - 1, loc="lower left")
    fig.suptitle("Leakage tone at the converter, last of 100 ramps", fontsize=FS + 2, fontweight="bold", color=SLATE)
    _save(fig, "ifa04_wave.png")


def fig_isolation(sv) -> None:
    """Peak differential voltage at the converter pins against isolation, from the stored sweep (typical level and rails)."""
    pts = []
    for f in glob.glob(str(HERE / "sim" / "leakage" / "*.json")):
        d = json.loads(pathlib.Path(f).read_text())
        s = d["spec"]
        if s["name"].startswith("iso") and s["level"] == "typ" and s["channel"] == "RX1" and s["rails"] == "typ" and s["beat"] == "typ":
            lr = d["last_ramp"]
            pts.append((s["iso_db"], max(abs(np.max(lr["diff"])), abs(np.min(lr["diff"])))))
    pts.sort()
    fig, ax = plt.subplots(figsize=(7.2, 5.4))
    if pts:
        ax.plot([p[0] for p in pts], [p[1] for p in pts], "-o", color=BLUE, lw=2, label="peak at the converter pins")
    ax.axhline(1.0, color=RED, lw=1.5, label="converter full scale 1 V")
    ax.set_xlabel("TX to RX isolation (dB)", fontsize=FS)
    ax.set_ylabel("peak differential voltage (V)", fontsize=FS)
    ax.set_title("Peak at the converter against isolation (typical level and rails)", fontsize=FS + 2, fontweight="bold", color=SLATE)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=FS)
    _save(fig, "ifa04_isolation.png")


def fig_loop(sv) -> None:
    from analysis.if_adc.models import u45_adc as UA
    a = UA.analyse()
    ls = UA.loop_summary(a)
    pm = ls["pm_all"]
    names = sorted(pm, key=lambda k: pm[k])
    fig, axs = plt.subplots(1, 2, figsize=(10.5, 4.8), gridspec_kw={"width_ratios": [1.2, 1]})
    ax = axs[0]
    ax.plot(range(len(names)), [pm[k] for k in names], "o", color=BLUE, ms=4)
    ax.axhline(UA.PM_LIMIT_DEG, color=RED, lw=1.5, label="45 degree reference")
    ax.set_xlabel("loop run, sorted by phase margin", fontsize=FS)
    ax.set_ylabel("phase margin (deg)", fontsize=FS)
    ax.set_title("U45 loop phase margin over the corners", fontsize=FS + 1, color=SLATE, fontweight="bold")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=FS)
    ax = axs[1]
    for nm, col in (("typ_2m", BLUE), ("corner", ORANGE)):
        r = a["settles"].get(nm)
        if r is None:
            continue
        ax.plot(np.array(r["last_cycle"]["t_ns"]), np.array(r["last_cycle"]["cap_diff_v"]) * 1e3, color=col, lw=1.8, label=f"sampling capacitors, {nm}")
    ax.set_xlabel("time in the clock period (ns)", fontsize=FS)
    ax.set_ylabel("differential voltage (mV)", fontsize=FS)
    ax.set_title("Sampling capacitors, last clock period", fontsize=FS + 1, color=SLATE, fontweight="bold")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=FS)
    _save(fig, "ifa05_loop.png")


def fig_pins(sv) -> None:
    _rows_chart(sv, ["ifa06_vdd", "ifa06_ovdd", "ifa06_oe_shdn", "ifa06_clk_level"], ["VDD (3V0)", "OVDD (3V3D)", "OE and SHDN (FPGA)", "Clock high level"],
                "Converter supply and input levels against their limits", "volts", "ifa06_pins.png", size=(7.4, 4.2))


def fig_range(sv) -> None:
    _rows_chart(sv, ["ifa07_range_thermal", "ifa07_range_ideal", "ifa07_alias_range"], ["Thermal-noise range, as built", "Thermal-noise range, ideal decimator", "Alias limit of the range"],
                "Range of the planning chirp (placeholders)", "range (m)", "ifa07_range.png", size=(7.4, 3.8))


def fig_harm(sv) -> None:
    _rows_chart(sv, ["ifa08_harm_u45_snr", "ifa08_harm_u8_snr"], ["U45 harmonics over bin noise", "U8 harmonics over bin noise"],
                "Harmonics of the leakage beat against the bin noise", "dB over the noise in one bin (lower is better)", "ifa08_harm.png", size=(7.4, 3.4))


def fig_match(sv) -> None:
    ids = ["ifa09_phase_match_100k", "ifa09_phase_match_1m", "ifa09_phase_match_2m", "ifa09_gain_match_100k", "ifa09_gain_match_1m", "ifa09_gain_match_2m"]
    labs = ["Phase, 100 kHz (deg)", "Phase, 1 MHz (deg)", "Phase, 2 MHz (deg)", "Gain, 100 kHz (dB)", "Gain, 1 MHz (dB)", "Gain, 2 MHz (dB)"]
    _rows_chart(sv, ids, labs, "RX1 - RX2 mismatch from every part's tolerance", "value (units in the labels)", "ifa09_match.png", size=(7.4, 4.4))


def main() -> int:
    if not SURVEY_JSON.is_file() or not HANDOVER.is_file():
        print("missing sim/survey.json or the hand-over; run survey.py and publish.py first", file=sys.stderr)
        return 1
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    sv = json.loads(SURVEY_JSON.read_text())
    ho = yaml.safe_load(HANDOVER.read_text())["quantities"]
    crops()
    fig_chain(sv, ho)
    fig_decimator_block(ho)
    fig_stubs(sv)
    fig_leak_block(sv)
    fig_gain(ho)
    fig_gain(ho, "RX2")
    fig_jitter(ho)
    fig_nf(ho)
    fig_floor(ho)
    fig_decimator(ho)
    fig_leak_wave()
    fig_isolation(sv)
    fig_loop(sv)
    fig_pins(sv)
    fig_range(sv)
    fig_harm(sv)
    fig_match(sv)
    print(f"wrote {len(list(FIG_DIR.glob('*.png')))} figures to {FIG_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
