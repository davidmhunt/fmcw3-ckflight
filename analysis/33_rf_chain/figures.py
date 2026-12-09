#!/usr/bin/env python3
"""rf-01 step 5: figures, tables, facts and deck of the RF level plan report (analysis 17).

Run by tools/build_report.py with this folder as the working directory (env FMCW_TARGETS names the target
set; the default is `default`). Read only: nothing under kicad/ or kicad-1rx/ is written.

Inputs
    the level model (level_plan.py, through rfdata.Data) for the target set, chain.yaml, chain_1rx.yaml,
    passives.csv and passives.json, findings.py (findings and decisions)
    kicad/ and kicad-1rx/ sheets (kicad-cli PDF export rendered by Ghostscript, as analyses 13 and 19)

Outputs in build/
    block_diagram.png   the 2-RX chain with the typical level at every node and the status of every stage
    margins.png         margin of every check, both boards
    ifband.png          IF response and firmware filter against beat frequency and range
    sch_*.png           sheet crops with the refdes of the analysis boxed
    *.csv               every table of the deck and the report
    facts.json          the numbers of writeup.md ({{fact:KEY}})
and deck.yaml (written here; edit this file or findings.py, not deck.yaml).
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import os
import sys
from pathlib import Path

import matplotlib
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))   # findings.py and rfdata.py sit beside this file
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

import findings as fnd  # noqa: E402
import rfdata  # noqa: E402
from rfdata import BOARD_NAME, RX_SCEN, d1, d2, lp  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUILD = HERE / "build"
GEOM = BUILD / "geom"
P13 = ROOT / "analysis/13_parts_final"
NAVY, RED, GREY, GREEN, AMBER = "#012169", "#C62828", "#6b7280", "#2e7d32", "#E39B00"
STATUS_COL = {"pass": GREEN, "marginal": AMBER, "fail": RED, "n/a": GREY, "info": GREY}
TEMPLATE = "reports/templates/CPSL@Duke_Template.pptx"

TXS = ["split_in", "split_tx", "pad_tx", "dcblock_pa", "pa", "coupler", "tx_out"]
LOS = ["pad_lo", "lo_vias", "balun_lo", "dcblock_lo"]
PLLS = ["split_pll", "dcblock_pll"]
RXS = ["p1_sma", "p1_lna", "p1_dc1", "p1_gain", "p1_dc2", "p1_balun", "p1_dc3", "mixer"]
NAME = {"split_in": "Splitter, input arm", "split_tx": "Splitter, arm to pad", "pad_tx": "Pad 3 dB", "dcblock_pa": "DC block",
        "pa": "Power amplifier", "coupler": "Coupler, through", "tx_out": "TX connector", "pad_lo": "Pad 6 dB on LO",
        "lo_vias": "LO vias", "balun_lo": "LO balun", "dcblock_lo": "LO DC blocks", "split_pll": "Splitter, arm to PLL",
        "dcblock_pll": "DC block to RFIN", "p1_sma": "Antenna port, 0.5 pF shunt", "p1_lna": "LNA", "p1_dc1": "DC block",
        "p1_gain": "Gain block", "p1_dc2": "DC block", "p1_balun": "RF balun", "p1_dc3": "DC blocks", "mixer": "Mixer"}
BASIS = {"datasheet": "datasheet", "datasheet+s2p": "datasheet + S-parameters", "datasheet-only": "datasheet only",
         "computed": "computed", "assumed": "assumed", "unpublished": "unpublished"}


def die(msg: str):
    raise SystemExit(f"error: 33_rf_chain/figures.py: {msg}")


def write_csv(name: str, head: list, rows: list) -> None:
    BUILD.mkdir(exist_ok=True)
    with (BUILD / name).open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows([[str(c) for c in r] for r in rows])


def num(x, n=2) -> str:
    return "" if x in ("", None) else f"{float(x):.{n}f}"


def stage_status(d, board: str, stage: str, scens: list[str]) -> str:
    """Worst status of a stage's margins over scenarios; n/a when it has no limit."""
    order = {"fail": 0, "marginal": 1, "pass": 2, "n/a": 3}
    st = []
    for s in scens:
        r = d.row(board, s, stage)
        st += [r["status_p1db"], r["status_max_in"]]
    return min(st, key=lambda x: order[x])


# ===================================================================================== block diagram
def block_diagram(d, out: Path) -> None:
    b = d.b["2rx"]
    TXC = ["tx_typ", "tx_low", "tx_high"]
    LOC = ["lo_pa_on_typ", "lo_pa_on_low", "lo_pa_on_high"]
    PLC = ["pll_typ", "pll_low"]
    RXC = ["rx_p1_leakage", "rx_p1_strong_target"]
    fig, ax = plt.subplots(figsize=(13.0, 5.5))
    ax.set_xlim(0, 13)
    ax.set_ylim(1.05, 6.9)
    ax.axis("off")

    def box(x, y, w, title, refs, sub, status, h=0.82):
        col = STATUS_COL.get(status, GREY)
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    fc="#f4f6fa", ec=col, lw=2.6))
        ax.text(x, y + 0.2, title, ha="center", va="center", fontsize=10, weight="bold", color=NAVY)
        ax.text(x, y - 0.02, refs, ha="center", va="center", fontsize=8.4, color="#333333")
        ax.text(x, y - 0.24, sub, ha="center", va="center", fontsize=8.4, color=GREY)

    def arrow(x0, y0, x1, y1, label="", dy=0.13, ha="center", color="#222222", dx=0.0, fs=9.2):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", color=color, lw=1.3))
        if label:
            ax.text((x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy, label, ha=ha, va="bottom", fontsize=fs, color=color,
                    weight="bold", bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9))

    lv = lambda sc, st: d.row("2rx", sc, st)["p_out_dbm"]  # noqa: E731
    li = lambda sc, st: d.row("2rx", sc, st)["p_in_dbm"]  # noqa: E731
    gain = lambda sc, st: d.row("2rx", sc, st)["gain_db"]  # noqa: E731
    st = lambda sc, st_: stage_status(d, "2rx", st_, sc)  # noqa: E731
    g = lambda v: f"{v:+.1f} dB"  # noqa: E731
    dbm = lambda v: f"{v:+.2f} dBm"  # noqa: E731

    ax.text(0.1, 6.62, "TX path (typical level, dBm)", fontsize=10, weight="bold", color=NAVY)
    y = 5.8
    box(0.85, y, 1.3, "VCO", "U10 HMC431LP4E", "tuned by U1", "n/a")
    box(2.6, y, 1.5, "Splitter", "R9 R11 R12", g(gain("tx_typ", "split_tx")) + " per arm", "pass")
    box(4.5, y, 1.3, "Pad 3 dB", "U12 YAT-3A+", g(gain("tx_typ", "pad_tx")), st(TXC, "pad_tx"))
    box(6.75, y, 1.5, "PA", "U14 QPA9501", g(gain("tx_typ", "pa")), st(TXC, "pa"))
    box(8.9, y, 1.4, "Coupler 15 dB", "Z1", "through " + g(gain("tx_typ", "coupler")), "n/a")
    box(11.6, y, 1.3, "TX antenna", "U15 SMA", f"{b['tx']['low_sma_dbm']:.1f} to {b['tx']['high_sma_dbm']:.1f} dBm", "marginal"
        if b["tx"]["status_pa"] == "marginal" else "pass")
    arrow(1.5, y, 1.85, y, dbm(li("tx_typ", "split_in")), dy=0.5)
    arrow(3.35, y, 3.85, y, dbm(lv("tx_typ", "split_tx")), dy=0.5)
    arrow(5.15, y, 6.0, y, dbm(lv("tx_typ", "dcblock_pa")) + " (C300)", dy=0.5)
    arrow(7.5, y, 8.2, y, dbm(lv("tx_typ", "pa")), dy=0.5)
    arrow(9.6, y, 10.95, y, dbm(lv("tx_typ", "coupler")), dy=0.5)

    ax.text(0.1, 4.62, "PLL feed", fontsize=10, weight="bold", color=NAVY)
    box(2.6, 3.95, 1.9, "PLL", "U1 ADF4158 RFIN", f"limits {b['pll']['limits']['min_dbm']:g} to {b['pll']['limits']['max_dbm']:g} dBm",
        b["pll"]["status"])
    arrow(2.6, 5.38, 2.6, 4.38, dbm(lv("pll_typ", "dcblock_pll")) + " (R12, C11)", dx=1.05, dy=-0.2, ha="center")

    ax.text(5.3, 4.62, "LO path (PA on, typical)", fontsize=10, weight="bold", color=NAVY)
    box(8.9, 3.95, 1.5, "Pad 6 dB", "U3 PAT1220", g(gain("lo_pa_on_typ", "pad_lo")), st(LOC, "pad_lo"))
    box(6.9, 3.95, 1.5, "LO balun", "U26", g(gain("lo_pa_on_typ", "balun_lo")), st(LOC, "balun_lo"))
    arrow(8.9, 5.38, 8.9, 4.38, "coupled " + dbm(lv("lo_pa_on_typ", "coupler")), dx=0.0, dy=-0.2, ha="center")
    arrow(8.15, 3.95, 7.65, 3.95, dbm(lv("lo_pa_on_typ", "pad_lo")), dy=0.62, dx=0.0)

    ax.text(0.1, 2.72, "Receive path 1 (chain 2: P2, U16, U13, U28, identical)", fontsize=10, weight="bold", color=NAVY)
    y2 = 1.7
    xs = [0.85, 2.4, 3.95, 5.5, 7.35]
    box(xs[0], y2, 1.3, "RX antenna", "P1 SMA, C48", "leakage / strong", "n/a")
    box(xs[1], y2, 1.3, "LNA", "U11 SKY65404", g(gain("rx_p1_leakage", "p1_lna")), st(RXC, "p1_lna"))
    box(xs[2], y2, 1.3, "Gain block", "U9 TRF37A73", g(gain("rx_p1_leakage", "p1_gain")), st(RXC, "p1_gain"))
    box(xs[3], y2, 1.3, "RF balun", "U27 Johanson", g(gain("rx_p1_leakage", "p1_balun")), st(RXC, "p1_balun"))
    box(xs[4], y2, 1.6, "Mixer", "U29 ADL5802", f"core {g(gain('rx_p1_leakage', 'mixer'))}", st(RXC, "mixer"))
    rl = b["rx"]["rx_p1"]
    box(9.35, y2, 1.4, "IF amp", "U45 LT6232", f"{b['if_band']['analog']['passband_gain_db']:+.1f} dB passband", "n/a")
    box(11.25, y2, 1.4, "ADC", "U8 AD9238", f"FS {rl['leakage']['adc_fs_peak_v']:.1f} V peak",
        "marginal" if "marginal" in (rl["leakage"]["adc_status"], rl["strong"]["adc_status"]) else rl["leakage"]["adc_status"])
    arrow(1.5, y2, 1.75, y2)
    arrow(3.05, y2, 3.3, y2, dbm(lv("rx_p1_leakage", "p1_lna")), dy=0.5, dx=-0.55)
    arrow(4.6, y2, 4.85, y2, dbm(lv("rx_p1_leakage", "p1_gain")), dy=0.5, dx=-0.55)
    arrow(6.15, y2, 6.55, y2, dbm(lv("rx_p1_leakage", "p1_dc3")), dy=0.5, dx=-0.3)
    arrow(8.15, y2, 8.65, y2, dbm(lv("rx_p1_leakage", "mixer")), dy=0.5, dx=-0.1)
    arrow(10.05, y2, 10.55, y2, f"{rl['leakage']['adc_peak_v']:.3f} V pk", dy=0.5)
    arrow(6.9, 3.53, 7.1, 2.12, "LO " + dbm(lv("lo_pa_on_typ", "dcblock_lo")), dx=-0.98, dy=-0.3, ha="center")

    fig.tight_layout(pad=0.2)
    fig.savefig(out, dpi=170)
    plt.close(fig)


# ===================================================================================== margins
def margin_entries(d) -> list[dict]:
    """One entry per check with a dB margin: per board the worst value (over corners and scenarios) and the typical."""
    ents = []
    for board in rfdata.BOARDS:
        b = d.b[board]
        sc = RX_SCEN[board]
        rxp = next(iter(b["rx"].values()))
        lo, pll = b["lo"], b["pll"]
        txc = ["tx_typ", "tx_low", "tx_high"]
        loc = ["lo_pa_on_typ", "lo_pa_on_low", "lo_pa_on_high"]
        rxc = [sc["leak"], sc["strong"]]
        vals = {
            "PA U14 to its 1 dB point (TX)": (d.worst_margin(board, txc, "pa")[0], d.row(board, "tx_typ", "pa")["margin_p1db_db"]),
            "LO at U29, upper limit (PA on)": (min(v["margin_high_db"] for v in lo["on"].values()), lo["on"]["typ"]["margin_high_db"]),
            "LO at U29, lower limit (PA on)": (min(v["margin_low_db"] for v in lo["on"].values()), lo["on"]["typ"]["margin_low_db"]),
            "LO at U29, lower limit (PA off)": (lo["off"]["margin_low_db"], None),
            "Pad U3 rated input (PA on)": (d.worst_margin(board, loc, "pad_lo")[0], d.row(board, "lo_pa_on_typ", "pad_lo")["margin_max_in_db"]),
            "ADF4158 RFIN window": (pll["corners"]["low"]["margin_db"], pll["corners"]["typ"]["margin_db"]),
            "LNA U11 1 dB point (leakage)": (d.worst_margin(board, rxc, "p1_lna")[0], d.row(board, sc["leak"], "p1_lna")["margin_p1db_db"]),
            "Gain block U9 1 dB point (leakage)": (d.worst_margin(board, rxc, "p1_gain")[0], None),
            "Mixer U29 1 dB point (leakage)": (d.worst_margin(board, rxc, "mixer")[0], None),
            "ADC full scale (strong target)": (rxp["strong"]["adc_margin_db"], rxp["leakage"]["adc_margin_db"]),
        }
        for k, (w, t) in vals.items():
            ents.append(dict(board=board, check=k, worst=float(w), typ=None if t in (None, "") else float(t)))
    return ents


def margins_chart(d, out: Path) -> None:
    ents = margin_entries(d)
    checks = list(dict.fromkeys(e["check"] for e in ents))
    fig, ax = plt.subplots(figsize=(12.2, 5.4))
    n = len(checks)
    for i, c in enumerate(checks):
        for j, board in enumerate(rfdata.BOARDS):
            e = next(x for x in ents if x["check"] == c and x["board"] == board)
            y = i + (j - 0.5) * 0.38
            colour = STATUS_COL[lp.status(e["worst"])]
            ax.barh(y, e["worst"], height=0.34, color=colour, alpha=1.0 if board == "2rx" else 0.55,
                    edgecolor="#333333" if board == "1rx" else colour, hatch="//" if board == "1rx" else None, lw=0.6)
            if e["typ"] is not None:
                ax.plot(e["typ"], y, marker="D", color=NAVY, ms=4.5, zorder=5)
            ax.text(max(e["worst"], e["typ"] or 0, 0) + 0.7, y, f"{e['worst']:.2f}", va="center", fontsize=8)
    ax.axvline(0, color="#222222", lw=1)
    ax.axvline(d.margin_ok, color=AMBER, lw=1.2, ls="--")
    ax.text(d.margin_ok + 0.2, n - 0.45, f"{d.margin_ok:g} dB", color=AMBER, fontsize=9, va="top")
    ax.set_yticks(range(n), checks, fontsize=9.5)
    ax.invert_yaxis()
    ax.set_xlabel("Margin in dB: distance to the limit (negative = past it)", fontsize=10)
    ax.set_xlim(min(-2, min(e["worst"] for e in ents) - 2), 24)
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(fc=GREEN, label="pass"), Patch(fc=AMBER, label="marginal"), Patch(fc=RED, label="fail"),
                       Patch(fc="#999999", ec="#333333", hatch="//", label="1-RX (hatched)"),
                       Line2D([], [], marker="D", color=NAVY, ls="", ms=5, label="typical corner")],
              loc="upper right", fontsize=9, frameon=False, ncol=2)
    ax.set_title("Worst margin over the corners and scenarios, both boards (2-RX solid, 1-RX hatched)", fontsize=10.5, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


# ===================================================================================== IF band
def ifband_chart(d, out: Path) -> None:
    b = d.b["2rx"]
    t = d.t
    taps = lp.read_coe()
    freqs = [10 ** (4 + 3.3 * k / 400) for k in range(401)]
    analog = [lp.if_gain_db(f) for f in freqs]
    fir = [20 * math.log10(lp.fir_gain(f, taps)) for f in freqs]
    tot = [a + f for a, f in zip(analog, fir)]
    slope = t["chirp_bandwidth_hz"] / t["chirp_duration_s"]
    to_range = lambda f: f * lp.C_M_S / (2 * slope)  # noqa: E731
    fig, ax = plt.subplots(figsize=(11.5, 4.9))
    ax.plot(freqs, analog, color="#1565c0", lw=2, label="Analog IF, mixer to ADC (L12 L13 C13 C9 C16, U45)")
    ax.plot(freqs, fir, color="#7b1fa2", lw=2, label="Firmware FIR (121 taps, high-pass 400 kHz, before decimation by 20)")
    ax.plot(freqs, tot, color="#222222", lw=2.4, ls="--", label="Sum")
    marks = [(b["if_band"]["fw_hpf_hz"], "400 kHz firmware high-pass", "#7b1fa2"),
             (b["if_band"]["output_nyquist_hz"], f"output Nyquist {b['if_band']['output_nyquist_hz'] / 1e6:g} MHz", RED),
             (b["beat"]["target_max_range"]["beat_hz"], f"{t['max_range_m']:g} m target beat", RED)]
    for f, lab, col in marks:
        ax.axvline(f, color=col, lw=1.2, ls=":")
        ax.text(f * 1.04, 50, lab, rotation=90, va="top", fontsize=8.5, color=col)
    ax.set_xscale("log")
    ax.set_xlim(1e4, 2e7)
    ax.set_ylim(-30, 52)
    ax.set_xlabel("Beat frequency in Hz")
    ax.set_ylabel("Gain in dB (mixer EMF to output)")
    ax.grid(alpha=0.25, which="both")
    ax.legend(loc="lower left", fontsize=8.5, frameon=False)
    sec = ax.secondary_xaxis("top", functions=(to_range, lambda r: r * 2 * slope / lp.C_M_S))
    sec.set_xlabel(f"Target range in m ({t['chirp_bandwidth_hz'] / 1e6:g} MHz in {t['chirp_duration_s'] * 1e3:g} ms)")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)


# ===================================================================================== sheet crops
def par13_sch_geom():
    spec = importlib.util.spec_from_file_location("par13_sch_geom", P13 / "sch_geom.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod        # the module's dataclasses look themselves up here
    spec.loader.exec_module(mod)
    return mod


def sheet_crop(sg, proj, sheet: str, refs: list[str], out: Path, title: str, margin: float = 10.0) -> dict:
    inst = next((i for i in proj.instances if i.name == sheet), None)
    if inst is None:
        die(f"no sheet {sheet!r} in {proj.root}")
    boxes = [p for p in proj.placed() if p.instance.path == inst.path and p.ref in refs]
    missing = sorted(set(refs) - {p.ref for p in boxes})
    if missing:
        die(f"{missing} are not on sheet {sheet} of {proj.root.parent.name}")
    page = proj.pdf_page(inst)
    img = plt.imread(str(proj.render(page)))
    h, w = img.shape[:2]
    pw, ph = proj.paper_mm(inst)
    k = w / pw
    allb = [p.box for p in boxes]
    x0, y0 = max(min(b[0] for b in allb) - margin, 0.0), max(min(b[1] for b in allb) - margin, 0.0)
    x1, y1 = min(max(b[2] for b in allb) + margin, pw), min(max(b[3] for b in allb) + margin, ph)
    fig, ax = plt.subplots(figsize=(12.0, max(2.6, min(7.0, 12.0 * (y1 - y0) / (x1 - x0)))))
    ax.imshow(img[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)])
    for p in boxes:
        a, b_, c, d_ = p.box
        ax.add_patch(Rectangle(((a - x0) * k - 5, (b_ - y0) * k - 5), (c - a) * k + 10, (d_ - b_) * k + 10, fill=False, ec=RED, lw=1.6))
    ax.set_title(f"{title}  (sheet {sheet}, boxed: {', '.join(refs)})", fontsize=10, color="#333333")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return {"sheet": f"{proj.root.parent.name}/{inst.file.name}", "page": page, "refs": refs}


CROPS = [
    ("sch_tx_pa.png", "2rx", "tx", ["U10", "R9", "R11", "R12", "U12", "C300", "U14", "Z1", "U3", "U15", "R17"],
     "2-RX: VCO, splitter, pad, PA, coupler and LO pad"),
    ("sch_tx_pll.png", "2rx", "tx", ["U1", "C11", "C8", "R12"], "2-RX: ADF4158 and the splitter arm that feeds it"),
    ("sch_rx1.png", "2rx", "rx1", ["P1", "C48", "U11", "L2", "C46", "U9", "L1", "C42"], "2-RX: receive chain 1, antenna to balun"),
    ("sch_mixer_2rx.png", "2rx", "mixer", ["U26", "U27", "U28", "U29", "C109", "C110", "C111", "C112", "C113", "C114"],
     "2-RX: LO and RF baluns and the mixer"),
    ("sch_mixer_1rx.png", "1rx", "mixer", ["U26", "U27", "U29", "C109", "C110", "C111", "C112"],
     "1-RX: LO and RF baluns (TDK) and the mixer"),
    ("sch_if.png", "2rx", "opamp_amp", ["U45", "L12", "L13", "C13", "C9", "C16", "R26", "R28", "R29", "R30", "C33", "C34"],
     "2-RX: IF filter and amplifier, channel A"),
]


def make_crops() -> dict:
    sg = par13_sch_geom()
    GEOM.mkdir(parents=True, exist_ok=True)
    projs = {"2rx": sg.Project(ROOT / "kicad/fmcw3.kicad_sch", GEOM / "pdf_2rx"),
             "1rx": sg.Project(ROOT / "kicad-1rx/fmcw3_1rx.kicad_sch", GEOM / "pdf_1rx")}
    info = {}
    for name, board, sheet, refs, title in CROPS:
        info[name] = sheet_crop(sg, projs[board], sheet, refs, BUILD / name, title)
    return info


# ===================================================================================== tables
def level_table(d, board: str, paths: list[tuple[str, list[str], list[str], list[str]]]) -> list[list[str]]:
    """Rows: Path, Stage, Refs, In, Gain, Out typ, Out low / high, Worst margin, Status, Basis."""
    rows = []
    for label, stages, typ_scen, corner_scens in paths:
        for sid in stages:
            r = d.row(board, typ_scen[0], sid)
            outs = [d.row(board, s, sid)["p_out_dbm"] for s in corner_scens]
            wm = d.worst_margin(board, typ_scen + corner_scens, sid)
            stt = stage_status(d, board, sid, typ_scen + corner_scens)
            rows.append([label, NAME[sid], r["refdes"], num(r["p_in_dbm"]), num(r["gain_db"]), num(r["p_out_dbm"]),
                         " / ".join(num(o) for o in outs) if outs else "-",
                         "-" if wm is None else f"{wm[0]:.2f} ({wm[1]})", stt, BASIS.get(r["data_basis"], r["data_basis"])])
            label = ""
    return rows


def txlo_rows(d, board="2rx") -> list[list[str]]:
    return level_table(d, board, [
        ("TX", TXS, ["tx_typ"], ["tx_low", "tx_high"]),
        ("LO", LOS, ["lo_pa_on_typ"], ["lo_pa_on_low", "lo_pa_on_high"]),
        ("PLL", PLLS, ["pll_typ"], ["pll_low"])])


def rx_rows(d, board="2rx") -> list[list[str]]:
    sc = RX_SCEN[board]
    rows = []
    for sid in RXS:
        a, c = d.row(board, sc["leak"], sid), d.row(board, sc["strong"], sid)
        ma, mc = d.worst_margin(board, [sc["leak"]], sid), d.worst_margin(board, [sc["strong"]], sid)
        rows.append([NAME[sid], a["refdes"], num(a["gain_db"]), num(a["cum_nf_db"]), num(a["p_in_dbm"]),
                     "-" if ma is None else f"{ma[0]:.2f}", num(c["p_in_dbm"]), "-" if mc is None else f"{mc[0]:.2f}",
                     stage_status(d, board, sid, [sc["leak"], sc["strong"]]), BASIS.get(a["data_basis"], a["data_basis"])])
    rp = next(iter(d.b[board]["rx"].values()))
    ifb = d.b[board]["if_band"]
    rows.append(["IF filter and amplifier", "L12 L13 C13 U45", f"{ifb['analog']['passband_gain_db']:.2f}", "-",
                 num(rp["leakage"]["p_if_dbm"]) + " (mixer out)", "-", num(rp["strong"]["p_if_dbm"]) + " (mixer out)", "-", "n/a",
                 "derived (level_plan.py)"])
    rows.append(["ADC, peak against full scale", "U8", "-", "-", f"{rp['leakage']['adc_peak_v']:.3f} V", f"{rp['leakage']['adc_margin_db']:.2f}",
                 f"{rp['strong']['adc_peak_v']:.3f} V", f"{rp['strong']['adc_margin_db']:.2f}",
                 min([rp["leakage"]["adc_status"], rp["strong"]["adc_status"]], key=lambda s: {"fail": 0, "marginal": 1, "pass": 2}[s]),
                 "datasheet, derived"])
    return rows


def checks_rows(d) -> list[list[str]]:
    b = d.b["2rx"]
    b1 = d.b["1rx"]
    tx, lo, pll, pfd = b["tx"], b["lo"], b["pll"], b["pll_pfd"]
    rx2, rx1 = b["rx"]["rx_p1"], b1["rx"]["rx"]
    beat = b["beat"]
    sa = rx2["sensitivity"]
    tx_status = "pass" if tx["reaches_target"] else lp.status(d.margin_ok - tx["shortfall_db"]) if tx["shortfall_db"] < d.margin_ok else "fail"
    rows = [
        ["LO drive at the ADL5802, PA on", "Both", f"{lo['on']['typ']['p_mixer_pins_dbm']:.2f} dBm typical; {lo['on']['low']['p_mixer_pins_dbm']:.2f} "
         f"to {lo['on']['high']['p_mixer_pins_dbm']:.2f} dBm over the corners; margin {lo['on']['high']['margin_db']:.2f} dB at the high corner",
         lo["status"], f"{lo['limits']['min_dbm']:g} to {lo['limits']['max_dbm']:g} dBm (adi-adl5802-datasheet p3)"],
        ["LO drive at the ADL5802, PA off", "Both", f"{lo['off']['p_mixer_pins_dbm']:.2f} dBm at best", lo["off"]["status"],
         f"minimum {lo['limits']['min_dbm']:g} dBm; PA through gain taken as 0 dB"],
        ["RX compression, TX leakage", "Both", f"U9 and U13 {rx2['leakage']['worst']['margin_db']:.2f} dB to the 1 dB point at "
         f"{rx2['compression']['isolation_db']:g} dB isolation", rx2["compression"]["status"],
         f"3 dB margin needs {rx2['compression']['isolation_for_3db_margin_db']:.2f} dB isolation"],
        ["RX compression, strong target", "Both", f"{rx2['strong']['worst']['margin_db']:.2f} dB at {d.assumed['rcs_strong_m2']['value']:g} m2, "
         f"{d.assumed['range_strong_m']['value']:g} m", rx2["strong"]["status"], "assumed target (level_plan.json assumed)"],
        ["ADC full scale, leakage", "Both", f"{rx2['leakage']['adc_margin_db']:.2f} dB (2-RX), {rx1['leakage']['adc_margin_db']:.2f} dB (1-RX)",
         rx2["leakage"]["adc_status"], "1.0 V peak full scale"],
        ["ADC full scale, strong target", "Both", f"{rx2['strong']['adc_margin_db']:.2f} dB (2-RX), {rx1['strong']['adc_margin_db']:.2f} dB (1-RX)",
         rx2["strong"]["adc_status"], "1.0 V peak full scale"],
        ["ADF4158 RFIN level", "Both", f"{pll['corners']['typ']['rfin_dbm']:.2f} dBm typical, {pll['corners']['low']['rfin_dbm']:.2f} dBm low corner",
         pll["status"], f"{pll['limits']['min_dbm']:g} to {pll['limits']['max_dbm']:g} dBm (adi-adf4158-datasheet p4)"],
        ["ADF4158 phase detector", "Both", f"{pfd['pfd_hz'] / 1e6:g} MHz in firmware", pfd["status"],
         f"{pfd['limit_hz'] / 1e6:g} MHz maximum (adi-adf4158-datasheet p4, p25)"],
        ["TX power at the SMA", "Both", f"{tx['typ_sma_dbm']:.2f} dBm typical ({tx['low_sma_dbm']:.2f} to {tx['high_sma_dbm']:.2f}); "
         f"PA {tx['pa_margin_p1db_db']['high']:.2f} dB under its 1 dB point at the high corner", tx_status,
         f"target {tx['target_dbm']:g} dBm; a miss under {d.margin_ok:g} dB is marginal"],
        ["IF beat against the output band", "Both", f"{beat['target_max_range']['beat_hz'] / 1e6:.2f} MHz at {d.t['max_range_m']:g} m against "
         f"{b['if_band']['output_nyquist_hz'] / 1e6:g} MHz", beat["status"], "performance target, assumed"],
        ["Sensitivity and range (1 m2)", "Both", f"as built {sa['as_built']['max_range_m']:.0f} m, ideal filter {sa['ideal_filter']['max_range_m']:.0f} m "
         f"(2-RX); {next(iter(b1['rx'].values()))['sensitivity']['as_built']['max_range_m']:.0f} m as built (1-RX)", "info",
         f"{d.assumed['snr_detect_db']['value']:g} dB SNR, 1 kHz bin"],
    ]
    p = d.passives
    for pid, label in (("dc18", "18 pF DC blocks"), ("dc10", "10 pF DC blocks"), ("sh05", "0.5 pF LNA shunt"), ("chk99", "9.9 nH chokes"),
                       ("split", "Splitter R9 R11 R12"), ("pad3", "Pad U12"), ("pad6", "Pad U3")):
        s21 = p[pid]["s21_db"]
        rows.append([label + " at 5.8 GHz", "Both", f"S21 {float(s21):.3f} dB, S11 {float(p[pid]['s11_db']):.1f} dB", p[pid]["status"],
                     p[pid]["basis"].split(" (")[0]])
    return rows


def compare_rows(d) -> list[list[str]]:
    b2, b1 = d.b["2rx"], d.b["1rx"]
    r2, r1 = b2["rx"]["rx_p1"], b1["rx"]["rx"]
    c2 = yaml.safe_load((HERE / "chain.yaml").read_text())["stages"]
    c1 = yaml.safe_load((HERE / "chain_1rx.yaml").read_text())["stages"]
    adc1 = c1.get("adc") or c1["adc_a"]
    amp1 = next(v for k, v in c1.items() if k.endswith("_amp"))
    rows = [
        ["Receive chains", "2 (P1 and P2)", "1 (P1)", "chain 2 not fitted"],
        ["ADC", c2["adc_a"]["mpn"], adc1["mpn"], "par-16; rx1-01"],
        ["IF amplifier", c2["if2_amp"]["mpn"].split("#")[0], amp1["mpn"].split("#")[0], "rx1 changes"],
        ["Baluns U26, U27", c2["balun_lo"]["mpn"] + " (S-parameters)", c1["balun_lo"]["mpn"] + " (datasheet only)", "par-03; rx1-02"],
        ["TX power at the SMA, typical", f"{b2['tx']['typ_sma_dbm']:.2f} dBm", f"{b1['tx']['typ_sma_dbm']:.2f} dBm", "shared"],
        ["LO at U29 pins, typical / high corner", f"{b2['lo']['on']['typ']['p_mixer_pins_dbm']:.2f} / {b2['lo']['on']['high']['p_mixer_pins_dbm']:.2f} dBm",
         f"{b1['lo']['on']['typ']['p_mixer_pins_dbm']:.2f} / {b1['lo']['on']['high']['p_mixer_pins_dbm']:.2f} dBm", "TDK 0.8 dB against 0.73 dB"],
        ["LO with the PA off (bound)", f"{b2['lo']['off']['p_mixer_pins_dbm']:.2f} dBm", f"{b1['lo']['off']['p_mixer_pins_dbm']:.2f} dBm", "fail on both"],
        ["Gain block U9 margin to 1 dB, leakage", f"{r2['leakage']['worst']['margin_db']:.2f} dB", f"{r1['leakage']['worst']['margin_db']:.2f} dB", "marginal on both"],
        ["Level at the mixer RF input, leakage", f"{r2['leakage']['p_mixer_in_dbm']:.2f} dBm", f"{r1['leakage']['p_mixer_in_dbm']:.2f} dBm", ""],
        ["Noise figure to the mixer input", f"{r2['nf']['to_mixer_input_db']:.2f} dB", f"{r1['nf']['to_mixer_input_db']:.2f} dB", "RF only"],
        ["Noise figure with IF and ADC, ideal filter", f"{r2['nf']['with_if_amp_and_adc_db']:.2f} dB", f"{r1['nf']['with_if_amp_and_adc_db']:.2f} dB",
         "AD9237 is the noisier ADC"],
        ["Noise figure, firmware FIR only", f"{r2['nf']['as_built_with_folding_db']:.2f} dB", f"{r1['nf']['as_built_with_folding_db']:.2f} dB", "noise folding"],
        ["Range, 1 m2, as built / ideal filter", f"{r2['sensitivity']['as_built']['max_range_m']:.0f} / {r2['sensitivity']['ideal_filter']['max_range_m']:.0f} m",
         f"{r1['sensitivity']['as_built']['max_range_m']:.0f} / {r1['sensitivity']['ideal_filter']['max_range_m']:.0f} m", ""],
        ["ADC margin, strong target", f"{r2['strong']['adc_margin_db']:.2f} dB", f"{r1['strong']['adc_margin_db']:.2f} dB", "marginal on both"],
    ]
    return rows


def passives_rows(d) -> list[list[str]]:
    rows = []
    for pid in ("dc18", "dc10", "sh05", "chk99", "split", "pad3", "pad6"):
        r = d.passives[pid]
        rows.append([r["what"], r["refdes"].split(" (")[0] if len(r["refdes"]) > 30 else r["refdes"], r["part"],
                     f"{float(r['s21_db']):.3f}", f"{float(r['s11_db']):.1f}", r["status"], r["basis"].split(" (")[0]])
    return rows


def assumption_rows(d) -> list[list[str]]:
    t = d.t
    st = {k: v["status"] for k, v in {**d.ts["design"], **d.ts.get("performance", {})}.items()}
    a = d.assumed
    return [
        ["Target set", d.name, "-", f"analysis/targets/{d.name}.yaml: {d.summary['description']}"],
        ["TX power target / isolation", f"{t['tx_power_dbm']:g} dBm / {t['tx_rx_isolation_db']:g} dB", f"{st['tx_power_dbm']} / {st['tx_rx_isolation_db']}",
         "target set"],
        ["Chirp, antenna gain, range target", f"{t['chirp_bandwidth_hz'] / 1e6:g} MHz in {t['chirp_duration_s'] * 1e3:g} ms; {t['antenna_gain_dbi']:g} dBi; "
         f"{t['max_range_m']:g} m", f"{st['chirp_bandwidth_hz']} / {st['antenna_gain_dbi']} / {st['max_range_m']}", "target set"],
        ["Corners", "typ; low (VCO -1 dBm, PA gain and P1dB 29.5); high (PA gain 36)", "datasheet spread",
         "level_plan.py corners() (from stages.csv minimum and maximum): not a statistical claim"],
        ["Margin rule", f"fail below 0 dB, marginal below {d.margin_ok:g} dB, else pass", "rule", "level_plan.py"],
        ["Risk rule", "high: a limit exceeded in normal use; medium: margin under 3 dB or an assumed input; low: a gap", "rule", "findings.py"],
        ["Radar target for range", f"{a['rcs_m2']['value']:g} m2, {a['snr_detect_db']['value']:g} dB SNR, 1 kHz bin", "assumed", "level_plan.json assumed"],
        ["Strong target and leakage delay", f"{a['rcs_strong_m2']['value']:g} m2 at {a['range_strong_m']['value']:g} m; "
         f"{a['leak_delay_s']['value'] * 1e9:g} ns", "assumed", "level_plan.json assumed"],
        ["Unpublished or assumed stage values", "DC-block loss 0.1 dB, Z1 15 dB and 0.5 dB, QPA9501 off isolation", "assumed", "stages.csv data_basis"],
    ]


def findings_rows(d, fs) -> list[list[str]]:
    return [[str(f["rank"]), f["risk"], f["title"], f["short"], f["boards"], f["where"]] for f in fs]


def decision_rows(ds) -> list[list[str]]:
    return [[str(x["n"]), x["what"], x["options"], "Recommendation: " + x["rec"]] for x in ds]


# ===================================================================================== facts
def facts(d, fs, ds, crops) -> dict:
    f: dict = {}
    f["target_set"] = d.name
    f["target_desc"] = d.summary["description"]
    for board in rfdata.BOARDS:
        b = d.b[board]
        k = "" if board == "2rx" else "_1"
        rx = next(iter(b["rx"].values()))
        lo, pll = b["lo"], b["pll"]
        f[f"tx_typ{k}"] = d2(b["tx"]["typ_sma_dbm"])
        f[f"tx_low{k}"] = d2(b["tx"]["low_sma_dbm"])
        f[f"tx_high{k}"] = d2(b["tx"]["high_sma_dbm"])
        f[f"tx_short{k}"] = d2(b["tx"]["shortfall_db"])
        f[f"pa_in{k}"] = d2(b["tx"]["pa_in_dbm"])
        f[f"pa_out{k}"] = d2(b["tx"]["pa_out_dbm"])
        f[f"pa_m_typ{k}"] = d2(b["tx"]["pa_margin_p1db_db"]["typ"])
        f[f"pa_m_high{k}"] = d2(b["tx"]["pa_margin_p1db_db"]["high"])
        f[f"pa_m_low{k}"] = d2(b["tx"]["pa_margin_p1db_db"]["low"])
        for c in ("typ", "low", "high"):
            f[f"lo_{c}{k}"] = d2(lo["on"][c]["p_mixer_pins_dbm"])
            f[f"lo_{c}_status{k}"] = lo["on"][c]["status"]
            f[f"lo_{c}_margin{k}"] = d2(lo["on"][c]["margin_db"])
        f[f"lo_off{k}"] = d2(lo["off"]["p_mixer_pins_dbm"])
        f[f"lo_off_short{k}"] = d2(-lo["off"]["margin_low_db"])
        f[f"lo_status{k}"] = lo["status"]
        f[f"lo_off_status{k}"] = lo["off"]["status"]
        f[f"pll_typ{k}"] = d2(pll["corners"]["typ"]["rfin_dbm"])
        f[f"pll_low{k}"] = d2(pll["corners"]["low"]["rfin_dbm"])
        f[f"pll_low_margin{k}"] = d2(pll["corners"]["low"]["margin_db"])
        f[f"pll_status{k}"] = pll["status"]
        f[f"leak_ant{k}"] = d2(rx["leakage"]["p_antenna_dbm"])
        f[f"leak_margin{k}"] = d2(rx["leakage"]["worst"]["margin_db"])
        f[f"leak_status{k}"] = rx["compression"]["status"]
        f[f"leak_mixer{k}"] = d2(rx["leakage"]["p_mixer_in_dbm"])
        f[f"strong_ant{k}"] = d2(rx["strong"]["p_antenna_dbm"])
        f[f"strong_margin{k}"] = d2(rx["strong"]["worst"]["margin_db"])
        f[f"strong_status{k}"] = rx["strong"]["status"]
        f[f"adc_leak_v{k}"] = f"{rx['leakage']['adc_peak_v']:.3f}"
        f[f"adc_leak_margin{k}"] = d2(rx["leakage"]["adc_margin_db"])
        f[f"adc_strong_v{k}"] = f"{rx['strong']['adc_peak_v']:.3f}"
        f[f"adc_strong_margin{k}"] = d2(rx["strong"]["adc_margin_db"])
        f[f"nf_mix_in{k}"] = d2(rx["nf"]["to_mixer_input_db"])
        f[f"nf_mix_out{k}"] = d2(rx["nf"]["to_mixer_output_db"])
        f[f"nf_ideal{k}"] = d2(rx["nf"]["with_if_amp_and_adc_db"])
        f[f"nf_built{k}"] = d2(rx["nf"]["as_built_with_folding_db"])
        f[f"rf_gain{k}"] = d2(rx["nf"]["rf_gain_to_mixer_input_db"])
        for key in ("as_built", "ideal_filter", "rf_only"):
            f[f"range_{key}{k}"] = f"{rx['sensitivity'][key]['max_range_m']:.0f}"
            f[f"minsig_{key}{k}"] = d1(rx["sensitivity"][key]["min_signal_dbm"])
            f[f"floor_{key}{k}"] = d1(rx["sensitivity"][key]["noise_floor_dbm"])
    b = d.b["2rx"]
    c = b["rx"]["rx_p1"]["compression"]
    pfd = b["pll_pfd"]
    opt = pfd["option_r_counter"]
    f.update(pfd_mhz=f"{pfd['pfd_hz'] / 1e6:g}", pfd_limit=f"{pfd['limit_hz'] / 1e6:g}", pfd_over=f"{pfd['over_by_hz'] / 1e6:g}",
             pfd_n_now=f"{pfd['n_now']:.0f}", pfd_n_new=f"{opt['n']:.0f}", pfd_new=f"{opt['pfd_hz'] / 1e6:g}",
             pfd_r_new=f"{opt['r_counter']}", pfd_pn=f"{opt['inband_phase_noise_delta_db']:+.1f}", pfd_loop=f"{opt['loop_gain_ratio']:g}",
             pfd_icp_now=f"{opt['icp_now_ma']:.2f}", pfd_icp_need=f"{opt['icp_needed_for_same_loop_gain_ma']:.2f}",
             pfd_icp_max=f"{opt['icp_max_ma']:g}", pfd_ref=f"{pfd['ref_hz'] / 1e6:g}", pfd_status=pfd["status"],
             iso=f"{c['isolation_db']:g}", iso_need=d2(c["isolation_for_3db_margin_db"]), strong_min_range=d1(c["strong_min_range_m"]),
             lo_min=f"{b['lo']['limits']['min_dbm']:g}", lo_max=f"{b['lo']['limits']['max_dbm']:g}", lo_ntyp=f"{b['lo']['limits']['typ_dbm']:g}",
             pll_min=f"{b['pll']['limits']['min_dbm']:g}", pll_max=f"{b['pll']['limits']['max_dbm']:g}",
             tx_target=f"{b['tx']['target_dbm']:g}", margin_ok=f"{d.margin_ok:g}")
    ib, bt = b["if_band"], b["beat"]
    f.update(beat_target=f"{bt['target_max_range']['beat_hz'] / 1e6:.2f}", range_target=f"{d.t['max_range_m']:g}",
             nyq=f"{ib['output_nyquist_hz'] / 1e6:g}", r_nyq=d1(bt["range_at_output_nyquist_m"]), r_analog=d1(bt["range_at_analog_3db_m"]),
             r_fir=d1(bt["range_at_fir_3db_m"]), r_hpf=d1(bt["range_at_fw_hpf_m"]), r_adc=f"{bt['range_at_adc_nyquist_m']:.0f}",
             r_ifmax=f"{bt['range_at_if_max_m']:.0f}", if_hi=f"{ib['analog']['high_3db_hz'] / 1e3:.0f}", if_lo=f"{ib['analog']['low_3db_hz'] / 1e3:.1f}",
             if_gain=d2(ib["analog"]["passband_gain_db"]), fir_corner=f"{ib['fir_corner_3db_hz'] / 1e3:.0f}", fold_adc=d1(ib["folds"]["adc"]),
             fold_analog=d2(ib["folds"]["analog"]), beat_status=bt["status"], slope=f"{bt['slope_hz_per_s'] / 1e9:g}",
             chirp_bw=f"{d.t['chirp_bandwidth_hz'] / 1e6:g}", chirp_ms=f"{d.t['chirp_duration_s'] * 1e3:g}", ant_gain=f"{d.t['antenna_gain_dbi']:g}",
             snr_detect=f"{d.assumed['snr_detect_db']['value']:g}", rcs=f"{d.assumed['rcs_m2']['value']:g}",
             rcs_strong=f"{d.assumed['rcs_strong_m2']['value']:g}", range_strong=f"{d.assumed['range_strong_m']['value']:g}",
             n_findings=len(fs), n_high=sum(x["risk"] == "high" for x in fs), n_medium=sum(x["risk"] == "medium" for x in fs),
             n_low=sum(x["risk"] == "low" for x in fs), n_decisions=len(ds))
    p = d.passives
    f.update(dc18_loss=f"{abs(float(p['dc18']['s21_db'])):.3f}", dc10_loss=f"{abs(float(p['dc10']['s21_db'])):.3f}",
             dc18_srf=p["dc18"]["srf_ghz"], sh05_loss=f"{abs(float(p['sh05']['s21_db'])):.2f}", sh05_rl=f"{abs(float(p['sh05']['s11_db'])):.1f}",
             chk_loss=f"{abs(float(p['chk99']['s21_db'])):.3f}", split_s21=f"{float(p['split']['s21_db']):.2f}",
             split_s11=f"{float(p['split']['s11_db']):.1f}", pad3_s21=f"{float(p['pad3']['s21_db']):.2f}", pad6_s21=f"{float(p['pad6']['s21_db']):.2f}",
             c_eff=f"{1 / (2 * math.pi * 5.8e9 * -float(p['sh05']['z_im_ohm'])) * 1e12:.2f}")
    fl = [r[0] for r in checks_rows(d) if r[3] == "fail"]
    f["n_fail"] = str(len(fl))
    f["fail_list"] = "; ".join(fl) if fl else "none"
    f["compress_rank"] =next(str(x["rank"]) for x in fs if x["id"] == "compress")
    f["findings_md"] ="\n\n".join(
        f"**{x['rank']}. {x['title']}** ({x['risk']} risk, {x['boards']}). {x['what']}\n\n*Where:* {x['where']}. *Evidence:* {x['source']}."
        for x in fs)
    f["decisions_md"] = "\n\n".join(
        f"**{x['n']}. {x['what']}** ({x['boards']}; finding {next(y['rank'] for y in fs if y['id'] == x['finding'])}). "
        f"Options: {x['options']}. *Recommendation (labelled; the choice is yours):* {x['rec']} *Closes in:* {x['closes']}." for x in ds)
    f["crop_sheets"] ="; ".join(f"{k}: {v['sheet']} page {v['page']}" for k, v in crops.items())
    return f


# ===================================================================================== deck
def deck(d, fs, ds, F, n_pdf_slides: int | None = None) -> list[dict]:
    b = d.b["2rx"]
    src_lv = "levels.csv, level_plan.json; stages.csv (datasheet, page and condition per row)"
    by = {f["id"]: f for f in fs}
    slides: list[dict] = []
    slides.append({"layout": "title", "title": "RF level plan of the FMCW radar boards (Rev A)",
                   "subtitle": f"Power, noise figure and margin from the VCO to the ADC, both boards. Target set: {d.name}",
                   "subtitle_pt": 22})
    fails = [r for r in checks_rows(d) if r[3] == "fail"]
    thin = [e for e in margin_entries(d) if e["board"] == "2rx" and 0 <= e["worst"] < d.margin_ok]
    tx_gap = float(F["tx_short"])
    slides.append({"layout": "bullet", "title": "Result at a glance", "bullets": [
        f"At typical levels: {F['tx_typ']} dBm at the SMA ({abs(tx_gap):.2f} dB {'under' if tx_gap > 0 else 'over'} the {F['tx_target']} dBm "
        f"target), LO {F['lo_typ']} dBm at the mixer ({F['lo_min']} to +{F['lo_max']} dBm allowed), ADF4158 RFIN {F['pll_typ']} dBm.",
        (f"{len(fails)} check{'s' if len(fails) != 1 else ''} fail: " + "; ".join(f"{r[0]} ({r[2].split(';')[0]})" for r in fails) + "."
         if fails else "No check fails."),
        ("Thin margins (2-RX, under " + F["margin_ok"] + " dB): " + "; ".join(f"{e['check']} {e['worst']:.2f} dB" for e in thin) + "."
         if thin else "No margin is under " + F["margin_ok"] + " dB."),
        f"Range: the IF band carries about {F['r_nyq']} m, not the {F['range_target']} m target; as built the range for 1 m2 is "
        f"{F['range_as_built']} m on the 2-RX and {F['range_as_built_1']} m on the 1-RX (ideal filter {F['range_ideal_filter']} m).",
        f"{F['n_findings']} findings ranked by risk ({F['n_high']} high, {F['n_medium']} medium, {F['n_low']} low) and {F['n_decisions']} "
        "decisions for you; nothing under kicad/ or kicad-1rx/ was changed."],
        "sources": "level_plan.json; levels.csv; passives.csv"})
    slides.append({"layout": "table", "title": "Assumptions and how to read the plan", "table": "assumptions.csv",
                   "head": ["Item", "Value", "Status", "Where"], "widths": [2.8, 5.0, 1.8, 3.0], "size": 11, "max_h": 5.2,
                   "note": "Levels are small-signal at 5.8 GHz; compression is not fed forward. The design and performance targets are on the two "
                           "slides before this one; every assumed value is named here or in the report.",
                   "sources": "analysis/targets; level_plan.py ASSUMED, CORNERS; stages.csv"})
    slides.append({"layout": "figure", "title": "Block diagram with the typical level at each node", "figure": "block_diagram.png",
                   "width": 12.4, "y": 1.15,
                   "bullets": [f"Receive levels are TX leakage at {F['iso']} dB isolation ({F['leak_ant']} dBm at the antenna); a {F['rcs_strong']} m2 target at "
                               f"{F['range_strong']} m gives {F['strong_ant']} dBm. Chain 2 (P2, U16, U13, U28) is identical.",
                               "Box edge is the worst margin of the stage over all corners: green pass (3 dB or more), amber marginal, red fail, grey no limit. "
                               "1-RX: same TX and LO, one receive path, TDK baluns, AD9237, LT6231."],
                   "sources": "chain.yaml (netlist trace); levels.csv tx_typ, lo_pa_on_typ, pll_typ, rx_p1_leakage; level_plan.json"})
    slides.append({"layout": "table", "title": "Level table: TX, LO and PLL feed (2-RX)", "table": "levels_txlo.csv",
                   "head": ["Path", "Stage", "Refs", "In dBm", "Gain dB", "Out dBm", "Out low / high", "Worst margin dB", "Status", "Basis"],
                   "widths": [0.55, 1.9, 1.2, 0.7, 0.7, 0.75, 1.3, 2.0, 0.85, 1.9], "size": 10.5, "max_h": 5.3,
                   "fill": {8: {"pass": "good", "marginal": "warn", "fail": "bad"}},
                   "note": "Typical corner, low and high corner outputs (PA gain 29.5 and 36 dB). The 1-RX TX, LO and PLL rows differ only by the LO balun "
                           "loss. Margin is to the 1 dB point or the maximum input, the smaller, over all corners.",
                   "sources": src_lv})
    slides.append({"layout": "table", "title": "Level table: receive path 1 (2-RX)", "table": "levels_rx.csv",
                   "head": ["Stage", "Refs", "Gain dB", "Cum NF dB", "Leakage in dBm", "Margin dB", "Strong in dBm", "Margin dB", "Status", "Basis"],
                   "widths": [2.2, 1.4, 0.7, 0.8, 1.35, 0.75, 1.35, 0.75, 0.85, 2.0], "size": 11, "max_h": 5.3,
                   "fill": {8: {"pass": "good", "marginal": "warn", "fail": "bad"}},
                   "note": f"Leakage: {F['iso']} dB isolation. Strong target: {F['rcs_strong']} m2 at {F['range_strong']} m. Chain 2 (U16, U13, U28) is "
                           "identical. The 1-RX path has the TDK baluns (0.8 dB, datasheet only).",
                   "sources": src_lv})
    slides.append({"layout": "figure", "title": "Margins to the limits, both boards", "figure": "margins.png", "width": 11.2, "y": 1.2,
                   "bullets": [f"Negative or under {F['margin_ok']} dB is a finding: LO with the PA off ({F['lo_off_short']} dB short), "
                               f"U9 on leakage ({F['leak_margin']} dB), the ADC on a strong target ({F['adc_strong_margin']} dB), "
                               f"PA at the high corner ({F['pa_m_high']} dB), LO at the high corner ({F['lo_high_margin']} dB)."],
                   "sources": "levels.csv; level_plan.json lo, pll, rx; margin_ok_db"})
    slides.append({"layout": "table", "title": "Checks: pass, marginal or fail", "table": "checks.csv",
                   "head": ["Check", "Boards", "Result", "Status", "Limit and source"], "widths": [2.6, 0.7, 5.0, 0.9, 3.4], "size": 9, "max_h": 5.4,
                   "fill": {3: {"pass": "good", "marginal": "warn", "fail": "bad", "info": "neutral"}},
                   "note": "The LO-drive and RX-compression checks each carry an explicit status. Passive rows are the step 4 checks (passives.csv).",
                   "sources": "level_plan.json; passives.csv"})
    slides.append({"layout": "table", "title": "Findings ranked by risk", "table": "findings.csv",
                   "head": ["#", "Risk", "Finding", "Key number", "Boards", "Where"], "widths": [0.35, 0.75, 3.1, 3.6, 0.7, 4.0], "size": 10, "max_h": 5.4,
                   "fill": {1: {"high": "bad", "medium": "warn", "low": "neutral"}},
                   "note": "Findings only; recommendations are on the decisions slide. High: a limit exceeded in normal use; medium: under 3 dB or an assumed input.",
                   "sources": "findings.py; level_plan.json; passives.csv"})

    def followup(f, fig, extra=None):
        bl = [f"{f['risk'].capitalize()} risk, {f['boards'].lower()} boards. {f['what']}", f"Where: {f['where']}."]
        if extra:
            bl.append(extra)
        return {"layout": "figure", "title": f"{f['rank']}. {f['title']}", "figure": fig, "width": 12.2, "y": 1.2,
                "bullets": bl, "sources": f["source"]}

    slides.append(followup(by["pfd"], "sch_tx_pll.png", "Option (not a decision): " + ds[0]["options"] + "."))
    slides.append(followup(by["lo_off"], "sch_tx_pa.png"))
    slides.append(followup(by["compress"], "sch_rx1.png"))
    slides.append({"layout": "figure", "title": f"IF band against the {F['range_target']} m target", "figure": "ifband.png", "width": 10.4, "y": 1.2,
                   "bullets": [by["range"]["what"]], "sources": by["range"]["source"]})
    slides.append({"layout": "table", "title": "1-RX board against the 2-RX board", "table": "compare.csv",
                   "head": ["Quantity", "2-RX (kicad/)", "1-RX (kicad-1rx/)", "Note"], "widths": [3.8, 3.4, 3.4, 2.0], "size": 11, "max_h": 5.4,
                   "note": "TX, LO and PLL are shared; the LO differs only by the balun U26 loss. Every finding applies to both boards.",
                   "sources": "level_plan.json boards 2rx and 1rx; parts/rx1_changes.csv; tdk-hhm1907b1-datasheet p3"})
    slides.append({"layout": "table", "title": "Passive checks at 5.8 GHz", "table": "passives_deck.csv",
                   "head": ["Check", "Refs", "Part", "S21 dB", "S11 dB", "Status", "Basis"], "widths": [2.5, 2.3, 2.2, 0.8, 0.8, 0.9, 3.0], "size": 11.5, "max_h": 5.3,
                   "fill": {5: {"pass": "good", "marginal": "warn", "fail": "bad", "info": "neutral"}},
                   "note": "Stand-in models for the 18 pF and 10 pF blocks (no vendor file); LTspice benches and schematic in sim/ (passives.asc).",
                   "sources": "passives.csv, passives.json; sim/passives.asc"})
    slides.append({"layout": "table", "title": "Open decisions and recommendations", "table": "decisions.csv",
                   "head": ["#", "Decision", "Options", "Recommendation (yours to decide)"], "widths": [0.35, 2.1, 5.8, 4.3], "size": 12, "max_h": 5.6,
                   "note": "Your next actions: decide 1 to 6, and fetch the vendor files of decision 7 (docs/user-fetch.md).",
                   "sources": "findings.py decisions; level_plan.json"})
    slides.append({"layout": "steps", "title": "How to reproduce", "steps": [
        {"n": 1, "head": "Rebuild the report and deck", "cmd": "./run tools/build_report.py analysis/33_rf_chain [--targets NAME]",
         "why": "Runs figures.py: level model, figures, tables, deck; writes reports/33_rf_chain.pdf, .pptx and _ppt.pdf."},
        {"n": 2, "head": "Rerun the level model, the stage table and the passive checks",
         "cmd": "./run uv run python analysis/33_rf_chain/level_plan.py [--targets NAME]",
         "why": "build_stages.py rewrites stages.csv, passives.py the passive checks; ./run --sim and passives_sim.py rerun the LTspice benches."},
        {"n": 3, "head": "Open a circuit and run the tests", "cmd": "./run --sim-gui ltspice analysis/33_rf_chain/sim/passives.asc",
         "why": "Probe V(dc18_out), V(sh05_in), V(chk99_in). Tests: ./run uv run pytest tests/test_level_plan.py tests/test_passives.py "
                "tests/test_rf_report.py -q. Runbook: analysis/33_rf_chain/README.md."}],
        "sources": "analysis/33_rf_chain/README.md; MANUAL.md"})
    return slides


# ===================================================================================== main
def prepare(d):
    """Findings (ranked, each with its one-line key number) and decisions for a Data."""
    fs = fnd.findings(d)
    ds = fnd.decisions(d)
    for f in fs:
        f["short"] = SHORT[f["id"]](d)
    return fs, ds


def build(name: str = "default") -> dict:
    d = rfdata.Data(name)
    BUILD.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fs, ds = prepare(d)
    crops = make_crops()
    block_diagram(d, BUILD / "block_diagram.png")
    margins_chart(d, BUILD / "margins.png")
    ifband_chart(d, BUILD / "ifband.png")
    write_csv("levels_txlo.csv", ["Path", "Stage", "Refs", "In dBm", "Gain dB", "Out dBm", "Out low / high", "Worst margin dB", "Status", "Basis"],
              txlo_rows(d))
    write_csv("levels_rx.csv", ["Stage", "Refs", "Gain dB", "Cum NF dB", "Leakage in dBm", "Margin dB", "Strong in dBm", "Margin dB", "Status", "Basis"],
              rx_rows(d))
    write_csv("checks.csv", ["Check", "Boards", "Result", "Status", "Limit and source"], checks_rows(d))
    write_csv("compare.csv", ["Quantity", "2-RX", "1-RX", "Note"], compare_rows(d))
    write_csv("passives_deck.csv", ["Check", "Refs", "Part", "S21 dB", "S11 dB", "Status", "Basis"], passives_rows(d))
    write_csv("assumptions.csv", ["Item", "Value", "Status", "Where"], assumption_rows(d))
    write_csv("findings.csv", ["#", "Risk", "Finding", "Key number", "Boards", "Where"], findings_rows(d, fs))
    write_csv("decisions.csv", ["#", "Decision", "Options", "Recommendation"], decision_rows(ds))
    F = facts(d, fs, ds, crops)
    (BUILD / "facts.json").write_text(json.dumps(F, indent=1))
    slides = deck(d, fs, ds, F)
    head = "# Written by figures.py from the level model and findings.py; edit those, not this file.\n"
    (HERE / "deck.yaml").write_text(head + yaml.safe_dump({"template": TEMPLATE, "slides": slides}, sort_keys=False, allow_unicode=True,
                                                          width=10_000))
    return dict(data=d, findings=fs, decisions=ds, facts=F, slides=slides, crops=crops)


def _short(d) -> dict:
    return {}


SHORT = {
    "pfd": lambda d: f"{d.b['2rx']['pll_pfd']['pfd_hz'] / 1e6:g} MHz against a {d.b['2rx']['pll_pfd']['limit_hz'] / 1e6:g} MHz limit",
    "lo_off": lambda d: f"{d.b['2rx']['lo']['off']['p_mixer_pins_dbm']:.1f} dBm at best, minimum {d.b['2rx']['lo']['limits']['min_dbm']:g} dBm",
    "range": lambda d: f"{d.b['2rx']['beat']['target_max_range']['beat_hz'] / 1e6:.2f} MHz beat, band {d.b['2rx']['if_band']['output_nyquist_hz'] / 1e6:g} MHz",
    "compress": lambda d: f"U9 {d.b['2rx']['rx']['rx_p1']['leakage']['worst']['margin_db']:.2f} dB to 1 dB point at "
                          f"{d.b['2rx']['rx']['rx_p1']['compression']['isolation_db']:g} dB isolation",
    "tx_power": lambda d: f"{d.b['2rx']['tx']['typ_sma_dbm']:.2f} dBm typical, {d.b['2rx']['tx']['low_sma_dbm']:.1f} to "
                          f"{d.b['2rx']['tx']['high_sma_dbm']:.1f} dBm over corners",
    "sens": lambda d: f"{d.b['2rx']['rx']['rx_p1']['nf']['as_built_with_folding_db']:.1f} dB as built, "
                      f"{d.b['2rx']['rx']['rx_p1']['nf']['with_if_amp_and_adc_db']:.1f} dB ideal filter",
    "adc_fs": lambda d: f"{d.b['2rx']['rx']['rx_p1']['strong']['adc_margin_db']:.2f} dB to full scale",
    "drive": lambda d: f"LO {d.b['2rx']['lo']['on']['high']['margin_db']:.2f} dB, RFIN {d.b['2rx']['pll']['corners']['low']['margin_db']:.2f} dB",
    "passives": lambda d: f"DC blocks {abs(float(d.passives['dc18']['s21_db'])):.2f} dB, shunt "
                          f"{100 * (1 / (2 * math.pi * 5.8e9 * -float(d.passives['sh05']['z_im_ohm'])) * 1e12 / 0.5 - 1):+.0f}% capacitance",
    "labels": lambda d: "Value TQP5525 against MPN QPA9501TR13; assumed losses",
}


def main() -> None:
    name = os.environ.get("FMCW_TARGETS", "default")
    r = build(name)
    print(f"33_rf_chain: target set {name}, {len(r['findings'])} findings, {len(r['decisions'])} decisions, "
          f"{len(r['slides'])} slides in deck.yaml, {len(r['facts'])} facts")


if __name__ == "__main__":
    main()
