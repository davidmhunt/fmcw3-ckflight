"""The Methods section of the power deck (ana-10): one group of slides per evaluation of ana-01.

Called by figures.py (`build(C, pos)`, C the namespace of figures.py with the stored model results, `pos` the slide
numbers of the item slides) after the models have run: nothing here computes a result of the analysis. The pictures
are drawn with tools/pictures.py (schematic crop, board picture, circuit diagram of a committed netlist), the block
diagrams show the calculation with the values the models used (read from sim/*.json, never typed in), and the charts
are the method view of an evaluation (corners, waveforms, sweeps); a result an item slide shows is referenced by its
slide number, not drawn again.

Six groups, each slide tagged "Method N": rail loads, bucks, linear regulators, thermal model, temperature audit,
12 V input and hot plug. A group is: what was done (summary layout, with the picture of the parts), the model (the
diagram), the results, how to run it and view the results (steps layout).
"""
import csv
import json
import math
import re
import textwrap
from bisect import bisect_right
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

NAVY, TEAL, RED, AMBER, GREEN, GREY = "#012169", "#007a87", "#c0392b", "#f9a825", "#2e7d32", "#7f8c8d"
TEST_POWER = "./run uv run pytest tests/test_power.py -q"


# ===================================================================================== block diagram
def block_diagram(path, columns, height=4.9):
    """A calculation as boxes left to right: `columns` = [(header, [box text, ...]), ...]; arrows join the columns.
    The box text is wrapped to the box and the font is the largest (10 to 7.5 pt) at which every box holds its text."""
    n = len(columns)
    colw, gap = 10.0, 1.7
    W = n * colw + (n - 1) * gap
    fig_w = 12.3
    inch_per_x = fig_w / W
    top, bottom = 9.0, 0.2
    best = None
    for fs in (10, 9.5, 9, 8.5, 8, 7.5):
        cpl = int(colw * inch_per_x * 0.86 * 72 / (fs * 0.55))
        ok, laid = True, []
        for head, boxes in columns:
            k = len(boxes)
            bh = (top - bottom - (k - 1) * 0.3) / k
            lines_n = []
            for t in boxes:
                lines = [w for para in t.split("\n") for w in (textwrap.wrap(para, cpl) or [""])]
                lines_n.append(lines)
                need_in = len(lines) * fs * 1.25 / 72 + 0.12
                if need_in > bh * (height * 0.93 / 10.0):
                    ok = False
            laid.append(lines_n)
        best = (fs, laid)
        if ok:
            break
    fs, laid = best
    fig, ax = plt.subplots(figsize=(fig_w, height))
    ax.set_xlim(0, W)
    ax.set_ylim(0, 10)
    ax.axis("off")
    for ci, (head, boxes) in enumerate(columns):
        x0 = ci * (colw + gap)
        ax.text(x0 + colw / 2, 9.55, head, ha="center", va="center", fontsize=11.5, fontweight="bold", color=NAVY)
        k = len(boxes)
        bh = (top - bottom - (k - 1) * 0.3) / k
        for bi in range(k):
            y1 = top - bi * (bh + 0.3)
            y0 = y1 - bh
            ax.add_patch(FancyBboxPatch((x0, y0), colw, bh, boxstyle="round,pad=0.02,rounding_size=0.25", fc="#f2f4f8",
                                        ec="#9aa3b2", lw=1.2))
            ax.text(x0 + 0.3, (y0 + y1) / 2, "\n".join(laid[ci][bi]), ha="left", va="center", fontsize=fs, color="#222222",
                    linespacing=1.25)
        if ci < n - 1:
            ax.add_patch(FancyArrowPatch((x0 + colw + 0.2, 4.6), (x0 + colw + gap - 0.2, 4.6), arrowstyle="-|>",
                                         mutation_scale=22, color=NAVY, lw=2))
    fig.tight_layout(pad=0.3)
    fig.savefig(path, dpi=170)
    plt.close(fig)
    return {"font": fs, "boxes": sum(len(b) for _, b in columns)}


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=9)


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)


def g(x, nd=3):
    return f"{x:.{nd}g}"


# ===================================================================================== charts
def chart_ontime_corners(C):
    fig, axs = plt.subplots(1, 3, figsize=(12.3, 4.2))
    vins = [(11.4, TEAL), (12.0, NAVY), (12.6, RED)]
    fs = [0.95, 1.10, 1.25]
    ton = C.bucks["lmr"]["ton_min_s"] * 1e9
    for ax, (u, rail) in zip(axs, C.BUCK_RAIL.items()):
        grid = C.bucks["rails"][rail]["on_time"]["t_on_grid_s"]
        for v, col in vins:
            ys = [1e9 * grid[f"VIN {v:g} V, fsw {f:g} MHz"] for f in fs]
            ax.plot(fs, ys, "o-", color=col, lw=1.8, label=f"{v:g} V in")
        ytop = max(max(grid.values()) * 1e9 * 1.15, ton * 1.5)
        ax.set_ylim(0, ytop)
        ax.axhline(ton, color="black", lw=1.6)
        ax.text(0.955, ton + ytop * 0.02, f"minimum on-time {ton:.0f} ns", fontsize=8.5)
        ax.set_title(f"{u}, {rail} ({C.bs[rail]['vout_v']:.3g} V)", fontsize=10)
        ax.set_xticks(fs)
        ax.set_xlabel("switching frequency (MHz)", fontsize=9)
        style(ax)
    axs[0].set_ylabel("switch on-time (ns)", fontsize=9)
    axs[0].legend(fontsize=8, frameon=False, loc="upper right")
    save(fig, C.BUILD / "m_ontime_corners.png")


def chart_peak_output(C):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.3, 4.2))
    rails = list(C.BUCK_RAIL.values())
    xs = range(len(rails))
    typ = [C.bucks["rails"][r]["peak"]["peak_typ_a"] for r in rails]
    mx = [C.bs[r]["peak_max_a"] for r in rails]
    a1.bar([x - 0.18 for x in xs], typ, 0.34, color=TEAL, label="typical")
    a1.bar([x + 0.18 for x in xs], mx, 0.34, color=NAVY, label="worst case")
    isat, ilim = C.bs["1V0"]["isat_a"], C.bucks["lmr"]["ilim"]["min"]
    a1.axhline(isat, color=RED, lw=1.6)
    a1.text(-0.45, isat + 0.06, f"inductor saturation {isat:.2f} A", fontsize=8.5, color=RED)
    a1.axhline(ilim, color="black", lw=1.4, ls="--")
    a1.text(-0.45, ilim - 0.25, f"lowest current limit {ilim:.1f} A", fontsize=8.5)
    a1.set_ylim(0, 4.2)
    a1.set_xticks(list(xs))
    a1.set_xticklabels([f"{u} {r}" for u, r in C.BUCK_RAIL.items()], fontsize=9)
    a1.set_ylabel("peak inductor current (A)", fontsize=9)
    a1.legend(fontsize=8, frameon=False, loc="upper right")
    style(a1)
    dvt = [1000 * C.bucks["rails"][r]["output_ripple"]["dv_typ_v"] for r in rails]
    dvw = [1000 * C.bucks["rails"][r]["output_ripple"]["dv_worst_v"] for r in rails]
    a2.bar([x - 0.18 for x in xs], dvt, 0.34, color=TEAL, label="typical")
    a2.bar([x + 0.18 for x in xs], dvw, 0.34, color=NAVY, label="worst case")
    for x, v, r in zip(xs, dvw, rails):
        a2.text(x + 0.18, v + 0.02, f"{C.bucks['rails'][r]['output_ripple']['dv_worst_pct_of_vout']:.2f} %\nof Vout", ha="center", fontsize=8)
    a2.set_xticks(list(xs))
    a2.set_xticklabels([f"{u} {r}" for u, r in C.BUCK_RAIL.items()], fontsize=9)
    a2.set_ylabel("output ripple, peak to peak (mV)", fontsize=9)
    a2.set_ylim(0, max(dvw) * 1.35)
    a2.legend(fontsize=8, frameon=False, loc="upper left")
    style(a2)
    save(fig, C.BUILD / "m_peak_output.png")


def chart_reg_diss(C):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.3, 4.2))
    names = C.REG_ORDER
    xs = range(len(names))
    lab = [f"{r}\n{C.rs[r]['vout_v']:.3g} V" for r in names]
    typ = [C.regs["regulators"][r]["dissipation"]["p_typ_w"] for r in names]
    wst = [C.rs[r]["p_worst_w"] for r in names]
    a1.bar([x - 0.18 for x in xs], typ, 0.34, color=TEAL, label="typical")
    a1.bar([x + 0.18 for x in xs], wst, 0.34, color=NAVY, label="worst case")
    for x, v in zip(xs, wst):
        a1.text(x + 0.18, v + 0.02, f"{v:.2f}", ha="center", fontsize=8)
    a1.set_xticks(list(xs))
    a1.set_xticklabels(lab, fontsize=9)
    a1.set_ylabel("dissipation (W)", fontsize=9)
    a1.legend(fontsize=8, frameon=False)
    style(a1)
    pct = [C.rs[r]["load_pct"] for r in names]
    a2.bar(list(xs), pct, 0.5, color=[AMBER if p > 70 else TEAL for p in pct])
    a2.axhline(100, color="black", lw=1.5)
    a2.text(-0.4, 103, "rated current", fontsize=8.5)
    for x, v in zip(xs, pct):
        a2.text(x, v + 2, f"{v:.0f} %", ha="center", fontsize=8.5)
    a2.set_ylim(0, 118)
    a2.set_xticks(list(xs))
    a2.set_xticklabels(lab, fontsize=9)
    a2.set_ylabel("worst-case load, % of the rated current", fontsize=9)
    style(a2)
    save(fig, C.BUILD / "m_reg_diss.png")


def chart_dissipation(C):
    parts = sorted(C.PARTS, key=lambda p: -C.th["powers"]["max"]["p_w"][p])
    fig, ax = plt.subplots(figsize=(6.6, 4.9))
    ys = range(len(parts))
    ax.barh([y - 0.18 for y in ys], [C.th["powers"]["typ"]["p_w"][p] for p in parts], 0.34, color=TEAL, label="typical")
    ax.barh([y + 0.18 for y in ys], [C.th["powers"]["max"]["p_w"][p] for p in parts], 0.34, color=NAVY, label="maximum")
    ax.set_yticks(list(ys))
    ax.set_yticklabels([f"{p} {C.pname(p).split(' (')[0][:20]}" for p in parts], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("dissipation of the part (W)", fontsize=9)
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    ax.text(0.98, 0.45, f"board total: {C.F['board_w_typ']} W typical,\n{C.F['board_w_worst']} W maximum", transform=ax.transAxes,
            ha="right", fontsize=9, color=GREY)
    style(ax)
    save(fig, C.BUILD / "m_dissipation.png")


def chart_thermal_h(C):
    """The board's own rise against the film coefficient (the closed form of the calculation slide: power over twice h and the
    area), typical and worst-case board power, with the cooling each group of parts needs marked. No junction temperature
    is drawn: those above the model's range are not predictions."""
    inp = C.th["inputs"]
    area = inp["board_area_mm2"] * 1e-6
    hs = [5 * 1.03 ** i for i in range(0, 200) if 5 * 1.03 ** i <= 300]
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    for case, col, lab in (("worst", RED, "worst case"), ("typ", TEAL, "typical")):
        w = C.th["cases"][case]["board_total_w"]
        ax.plot(hs, [w / (2 * h * area) for h in hs], color=col, lw=2.2, label=f"{lab}, {w:.1f} W board dissipation")
    h_reg = [C.H_REQ[p] for p in C.PARTS if p not in ("U14", "U30")]
    ax.axvspan(min(h_reg), max(h_reg), color="#f6e3b0", zorder=0, label=f"regulators, converters, ADC need {min(h_reg):.0f} to {max(h_reg):.0f}")
    ax.axvline(C.H_REQ["U30"], color=NAVY, lw=1.8, ls="--", label=f"the FPGA needs {C.H_REQ['U30']:.0f}")
    ax.axvline(inp["h_main"], color="black", lw=2, label=f"still air, {inp['h_main']:g}")
    ax.axvline(inp["h_forced_max"], color=GREY, lw=1.5, ls=":", label=f"forced-air limit of the model, {inp['h_forced_max']:g} (the PA needs {C.H_REQ['U14']:.0f})")
    ax.set_xscale("log")
    ax.set_xlim(5, 300)
    ax.set_xlabel("film coefficient (W/m2K)", fontsize=10)
    ax.set_ylabel("rise of the whole board above the ambient (C)", fontsize=10)
    ax.legend(fontsize=9, frameon=True, framealpha=0.95, loc="upper right")
    style(ax)
    save(fig, C.BUILD / "m_thermal_h.png")


def audit_counts(C):
    cl = {}
    for r in C.audit:
        c = cl.setdefault(r["class"], Counter())
        c["lines"] += 1
        c["amb"] += r["ambient_only_70c"] in ("outside", "no rating")
        c["typ"] += r["typical_70c"] == "outside"
        c["worst"] += r["worst_70c"] == "outside"
        c["goal"] += r["ambient_only_goal"] in ("outside", "no rating")
    return cl


def chart_audit(C):
    cl = audit_counts(C)
    names = sorted(cl, key=lambda k: -cl[k]["lines"])
    fig, ax = plt.subplots(figsize=(8.2, 4.9))
    series = [("amb", f"at the {C.F['t_hot']} C ambient alone", TEAL), ("goal", "at the goal range", AMBER),
              ("typ", "at the typical local temperature", NAVY), ("worst", "at the worst-case local temperature", RED)]
    for i, n in enumerate(names):
        ax.plot([0, cl[n]["lines"]], [i, i], color="#d0d5dd", lw=14, solid_capstyle="butt", zorder=1)
        for k, (key, lab, col) in enumerate(series):
            ax.barh(i + (k - 1.5) * 0.17, cl[n][key], 0.15, color=col, label=lab if i == 0 else None, zorder=2)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels([f"{n} ({cl[n]['lines']} lines)" for n in names], fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("BOM lines outside their rated range (grey bar: all lines of the class)", fontsize=9)
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    style(ax)
    save(fig, C.BUILD / "m_audit.png")


# ===================================================================================== the hot-plug circuits
def read_cir(path):
    """Elements of a committed .cir as written: {name: (n1, n2, value text)}, and the .tran stop time."""
    els, tstop = {}, None
    for line in Path(path).read_text().splitlines():
        t = line.split(None, 3)
        if len(t) < 3 or t[0].startswith("*"):
            continue
        if t[0].startswith("."):
            if t[0] == ".tran":
                tstop = float(t[2])
            continue
        els[t[0]] = (t[1], t[2], t[3])
    return els, tstop


def _slope(xs, qs, v):
    """dQ/dv of the piecewise-linear charge table (the capacitance LTspice takes from Q=table(x, ...))."""
    if v >= xs[-1]:
        return (qs[-1] - qs[-2]) / (xs[-1] - xs[-2])
    k = max(1, bisect_right(xs, v))
    return (qs[k] - qs[k - 1]) / (xs[k] - xs[k - 1])


def waveform(cir, l_h=None, r_ohm=None, n=24000):
    """Node voltage and lead current of the committed circuit `cir` (netlist file as written: the adapter's step, the lead L
    and R, the capacitors as charge tables or constants), integrated with semi-implicit Euler on the current and the voltage
    (the capacitance read from the tables at the present voltage). The adapter is a step at t = 0; `l_h`, `r_ohm` replace the
    file's lead (the cable corners). Returns (t, v, i) as lists."""
    els, tstop = read_cir(cir)
    vin = float(re.search(r"PULSE\(0 (\S+)", els["V1"][2]).group(1))
    l = float(els["Lcable"][2]) if l_h is None else l_h
    r = float(els["Rcable"][2]) if r_ohm is None else r_ohm
    tabs, flat = [], 0.0
    for k, (_, _, val) in els.items():
        if k[0] != "C":
            continue
        if val.startswith("Q=table"):
            nums = [float(x) for x in re.search(r"table\(x,([^)]*)\)", val).group(1).split(",")]
            tabs.append((nums[0::2], nums[1::2]))
        else:
            flat += float(val)
    dt = tstop / n
    t_l, v_l, i_l = [0.0], [0.0], [0.0]
    v = i = 0.0
    for k in range(1, n + 1):
        i += dt * (vin - r * i - v) / l
        c = sum(_slope(*tb, v) for tb in tabs) + flat
        v += dt * i / c
        t_l.append(k * dt)
        v_l.append(v)
        i_l.append(i)
    return t_l, v_l, i_l


CABLE_CORNERS = [(0.5e-6, 0.03), (0.5e-6, 0.4), (2e-6, 0.03), (2e-6, 0.4)]


def chart_waveforms(C):
    lim = C.inp["hot_plug"]["limits"]
    fig, axs = plt.subplots(1, 2, figsize=(12.3, 4.5), sharey=True)
    peaks = {}
    for ax, key, title in zip(axs, ("jack", "input"), ("jack node: C64 alone, before the bead", "whole input: C64 and the six more capacitors")):
        cir = C.HERE / "sim" / f"hotplug_{key}.cir"
        t, v, _ = waveform(cir)
        corners = []
        for l_h, r in CABLE_CORNERS:
            tc, vc, _ = waveform(cir, l_h, r, 12000)
            corners.append(max(vc))
            ax.plot([x * 1e6 for x in tc], vc, color="#c7ced9", lw=1.0, zorder=1)
        ax.plot([x * 1e6 for x in t], v, color=NAVY, lw=2.0, zorder=3, label="central lead (1 uH, 0.1 ohm)")
        ax.plot([], [], color="#c7ced9", lw=1.0, label="lead corners (0.5 to 2 uH, 0.03 to 0.4 ohm)")
        ax.axhline(C.V_MAX, color=GREEN, lw=1.2, ls=":")
        ax.text(0.5, C.V_MAX + 0.6, "adapter 12.6 V", fontsize=8, color=GREEN)
        for val, lab, col in ((lim["jack_v"], "jack 24 V", AMBER), (lim["cap_v"], "capacitors 25 V", AMBER),
                              (lim["u21_v"], "TPS7A49 36 V", RED), (lim["buck_v"], "LMR51420 38 V", RED)):
            ax.axhline(val, color=col, lw=1.4, ls="--", zorder=2)
        ax.text(0.99, lim["jack_v"] - 0.8, "24 V jack, 25 V capacitors", transform=ax.get_yaxis_transform(), ha="right", fontsize=8, color="#8a5a00")
        ax.text(0.99, lim["buck_v"] + 0.8, "36 V and 38 V converters", transform=ax.get_yaxis_transform(), ha="right", fontsize=8, color=RED)
        pk = max(v)
        peaks[key] = dict(central=pk, corners=[min(corners), max(corners)])
        ax.plot([t[v.index(pk)] * 1e6], [pk], "o", color=RED, zorder=4)
        ax.annotate(f"peak {pk:.0f} V", (t[v.index(pk)] * 1e6, pk), (t[v.index(pk)] * 1e6 + 5, pk - 5), fontsize=9,
                    arrowprops=dict(arrowstyle="->", color=RED))
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("time after the plug (us)", fontsize=9)
        ax.set_xlim(0, t[-1] * 1e6)
        ax.set_ylim(0, 56)
        style(ax)
    axs[0].set_ylabel("voltage on the 12 V input (V)", fontsize=9)
    axs[0].legend(fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(0.0, 0.88))
    save(fig, C.BUILD / "m_waveforms.png")
    return peaks


# ===================================================================================== pictures
def make_pictures(C):
    import pictures as pic
    root = C.REPO
    cache = C.BUILD / "geom" / "pdf_2rx"
    sch = root / "kicad" / "fmcw3.kicad_sch"
    pcb = root / "kicad" / "fmcw3.kicad_pcb"
    out = {}
    out["m1"] = pic.sch_crop(sch, ["FB11", "U17", "U18", "U19", "U20", "U21", "U22", "U23", "U24", "U25"], C.BUILD / "m_sch_sources.png",
                             cache, title="Power sheet, boxed: the bead FB11, the three bucks and the six regulators of the sheet")
    out["m2"] = pic.sch_crop(sch, ["U17", "U18", "U19", "L5", "L6", "L7"], C.BUILD / "m_sch_bucks.png", cache,
                             title="Power sheet, boxed: the buck converters U17 to U19 and their inductors L5 to L7")
    out["m3"] = pic.sch_crop(sch, ["U20", "U21", "U22", "U23", "U24", "U25"], C.BUILD / "m_sch_regs.png", cache,
                             title="Power sheet, boxed: the regulators U20 to U25 (U39 is on the ADC sheet)")
    out["m6"] = pic.sch_crop(sch, ["CON2", "FB11", "C64", "C60", "C61", "C62", "C70", "C71", "C89"], C.BUILD / "m_sch_input.png", cache,
                             title="Power sheet, boxed: the jack CON2, the bead FB11 and the capacitors of the 12 V input")
    out["m4"] = pic.board_picture(pcb, list(C.PARTS), C.BUILD / "m_board_hot.png", C.BUILD / "geom",
                                  title="Top view of the 2-RX board, red: the 13 parts whose heat the model solves")
    g = pic.board_geometry(pcb, C.BUILD / "geom")
    refs = []
    for r in C.audit:
        if r["ambient_only_goal"] in ("outside", "no rating") or r["ambient_only_70c"] == "no rating":
            refs += [x for x in r["line_refs"].split(";")[:3] if x in g["by_ref"] and g["by_ref"][x]["pads"]]
    refs = list(dict.fromkeys(refs))[:14]
    out["m5"] = pic.board_picture(pcb, refs, C.BUILD / "m_board_audit.png", C.BUILD / "geom",
                                  title=f"Top view: parts of the lines outside the goal range ({C.AMB_GOAL_RANGE}) or with no rating")
    out["m5_refs"] = refs
    labels = {"V1": "adapter behind CON2", "Lcable": "lead of CON2", "Rcable": "contact of CON2"}
    out["jack"] = pic.circuit_diagram(C.HERE / "sim" / "hotplug_jack.cir", C.BUILD / "m_circuit_jack.png", labels,
                                      title="sim/hotplug_jack: the jack node (C64 before the bead FB11)")
    out["input"] = pic.circuit_diagram(C.HERE / "sim" / "hotplug_input.cir", C.BUILD / "m_circuit_input.png", labels,
                                       title="sim/hotplug_input: the whole 12 V input lumped (the bead FB11 ignored)", group_parallel=True)
    return out


# ===================================================================================== the groups
def steps(tag, title, items, sources):
    return {"layout": "steps", "title": title, "tag": tag, "steps": [dict(n=i + 1, **s) for i, s in enumerate(items)],
            "sources": sources}


def what(tag, title, rows, figure, caption, sources):
    return {"layout": "summary", "title": title, "tag": tag, "rows": rows, "size": 11, "val_w": 5.0, "fig_h": 4.95, "figure": figure,
            "caption": caption, "sources": sources}


def fig_slide(tag, title, figure, bullets, sources, width=None):
    s = {"layout": "figure", "title": title, "tag": tag, "figure": figure, "bullets": bullets, "sources": sources}
    if width:
        s["width"] = width
    return s


def write_csv(path, head, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def _n(k, word):
    return f"{k} {word}{'' if k == 1 else 's'}"


def group_rail_loads(C, pic, pos):
    cons = json.loads((C.SIM / "consumers.json").read_text())["summary"]
    fed = {"12V": "the jack CON2 through the bead FB11", "1V0": "buck U17 from 12 V", "3V8": "buck U18 from 12 V", "5V6": "buck U19 from 12 V"}
    lim_dc = C.loads["limits"]["dc_a"] * 1000
    rows = []
    for rail in ("12V", "1V0", "3V8", "5V6"):
        t = C.cur["totals_mA"][rail]
        s = cons[rail]
        how = Counter(r["how"] for r in C.cur["rows"] if r["rail"] == rail)
        lim = f"{C.loads['fb11']['rating_mA']:.0f} (FB11)" if rail == "12V" else f"{lim_dc:.0f} (inductor DC)"
        rows.append([rail, fed[rail], f"{_n(len(s['ics']), 'IC')}, {_n(len(s['ldos']), 'regulator')}, {_n(len(s['resistors']), 'resistor')}",
                     f"{t['typ']['known']:.0f}", f"{t['max']['known']:.0f}", f"{t['max']['with_floor']:.0f}", lim,
                     ", ".join(f"{n} {k}" for k, n in sorted(how.items(), key=lambda kv: -kv[1]))])
    rows.append(["12 V input", "the adapter, all rails through the bucks", "the board", f"{C.btk['i12_mA']:.0f}", f"{C.bwk['i12_mA']:.0f}",
                 f"{C.bw['i12_mA']:.0f}", f"{C.I_GOAL_A * 1000:.0f} (goal)",
                 f"typical with the PA floor {C.bt['i12_mA']:.0f} mA; at {C.F['v_min']} V, {C.bw['i12_at_min_supply_mA']:.0f} mA"])
    write_csv(C.BUILD / "m_rails.csv", ["Rail", "Fed by", "Direct consumers", "Typical (mA)", "Maximum (mA)", "Maximum, PA floor (mA)",
                                          "Limit (mA)", "Load rows by source"], rows)
    n_how = Counter(r["how"] for r in C.cur["rows"])
    tag = "Method 1: Rail loads"
    unk = C.cur["rows"]
    out = [what(tag, "Rail loads: what was done", [
        ["Question", "What current does every rail carry, typical and maximum, and does each source (bead, buck, regulator) carry it?"],
        ["Method", "Walk the netlist from each source through beads and 0 ohm links to every part it feeds; one row per part and supply path, each with a datasheet page or its calculation; sum per rail."],
        ["Parts included", f"The bead FB11, the bucks U17 to U19 and the regulators U20 to U25 and U39 as sources (boxed); {len(unk)} load rows for every part they feed."],
        ["Inputs", "Today's netlist; datasheet current per part and page; the FPGA core from the firmware's routed power report; the buck efficiency curves."],
        ["Conditions", f"Typical and maximum column per row; 12 V input {C.F['v_min']} to {C.F['v_max']} V; the PA at its {C.PA_DBM} current ({C.F['pa_floor_ma']} mA)."],
        ["Limits of the model", "The PA current at the required power is not on file, so the 5.6 V rail, the 12 V current and one regulator are lower bounds; the maximum column has every part at its maximum at once."]],
        "m_sch_sources.png", "The sources of the rails on the power sheet of the schematic.",
        "analysis/31_power/consumers.py, currents.py, loads.py; sim/consumers.json, currents.json, loads.json")]
    out.append(fig_slide(tag, "Rail loads: the calculation", "m_calc_loads.png", [
        "Every number is a stored model value; the buck input power uses the datasheet efficiency curves, read from graphs."],
        "analysis/31_power/sim/loads.json, currents.json"))
    block_diagram(C.BUILD / "m_calc_loads.png", [
        ("Inputs", ["Netlist: every part on each rail, found by walking through beads and 0 ohm links",
                    f"Datasheet current per part, typical and maximum, with its page ({n_how['datasheet']} rows); computed (Ohm's law, C V f) {n_how['computed']}; stated allowance {n_how['bound']}",
                    "FPGA core: the report's dynamic current plus the datasheet static current carried to the model's junction; the worst case 4 times the dynamic and 2 times the static (XPE not run)",
                    f"PA at its {C.PA_DBM} current, {C.F['pa_floor_ma']} mA (the current at the required power is not on file)"]),
        ("Calculation", ["Per rail: typical and maximum = sum of the load rows",
                         "A regulator passes its load plus its ground current back to its input rail",
                         "Buck input power = output power / efficiency (the 1.1 MHz curves of the sheet, p.7) + inductor current squared x its resistance, once",
                         "12 V current = sum of the buck input powers and the direct loads / input voltage"]),
        ("Values used", [f"1V0: {C.loads['rails']['1V0']['dc_typ_a'] * 1000:.0f} mA typical, {C.loads['rails']['1V0']['dc_max_a'] * 1000:.0f} mA maximum",
                         f"3V8: {C.loads['rails']['3V8']['dc_typ_a'] * 1000:.0f} mA typical, {C.loads['rails']['3V8']['dc_max_a'] * 1000:.0f} mA maximum",
                         f"5V6: {C.loads['rails']['5V6']['dc_typ_a'] * 1000:.0f} mA typical, {C.loads['rails']['5V6']['dc_max_a'] * 1000:.0f} mA maximum ({C.loads['rails']['5V6']['dc_max_with_floor_a'] * 1000:.0f} with the PA floor)",
                         f"12 V input: {C.F['i12_typ']} A and {C.F['p12_typ']} W typical; at least {C.F['i12_min']} A at {C.F['v_min']} V worst case"])])
    out.append({"layout": "table", "title": "Rail loads: results", "tag": tag, "size": 11, "max_h": 4.6, "table": "m_rails.csv",
                "widths": [1.0, 2.3, 2.2, 1.0, 1.0, 1.3, 1.5, 2.3],
                "note": f"Every rail is inside its limit; the 5.6 V rail and the 12 V current rest on the PA floor (columns without it leave the PA out). The load against each regulator's rating and the 12 V current are on slide {pos['rest']}.",
                "sources": "analysis/31_power/sim/loads.json, currents.json, consumers.json"})
    out.append(steps(tag, "Rail loads: how to run it and view the results", [
        {"head": "Rerun the loads", "cmd": "./run python3 analysis/31_power/loads.py",
         "why": "Reads sim/currents.json, writes sim/loads.json, prints its table; --set load.U14=+20% is a what-if (committed data untouched). After a netlist change run run.py."},
        {"head": "View the results", "cmd": "./run python3 -m json.tool analysis/31_power/sim/loads.json",
         "why": "The per-part rows are in sim/currents.json (rows) and the per-rail sums in sim/loads.json (rails, budget); the Backup table and this slide's table are drawn from them."},
        {"head": "Check the headline", "cmd": f"{TEST_POWER} -k \"hand_sum or rail_membership or pass_through\"",
         "why": "The 5.6 V rail, the 12 V direct loads and the 3.8 V pass-through each against a sum written in the test."}],
        "analysis/31_power/README.md; tests/test_power.py"))
    return out


def group_bucks(C, pic, pos):
    tag = "Method 2: Bucks"
    bs, lmr = C.bs, C.bucks["lmr"]
    u17 = bs["1V0"]
    out = [what(tag, "Bucks: what was done", [
        ["Question", "Do the three buck converters keep their on-time, ripple, peak current and output ripple inside the sheet's limits over the input and frequency range?"],
        ["Method", "The LMR51420 datasheet equations at every corner: on-time, fold-back input voltage, inductor ripple ratio, peak against saturation and the current limit, output ripple."],
        ["Parts included", f"Converters U17 (1.0 V), U18 (3.8 V) and U19 (5.6 V), their inductors L5 to L7 ({C.L_FIT}) and output capacitors (boxed)."],
        ["Inputs", "Netlist (dividers, inductor, capacitors); sheet limits with page; the loads of method 1; the DC-bias curve of the 10 uF capacitor; the local temperature of each part."],
        ["Conditions", f"Input {C.F['v_min']} to {C.F['v_max']} V; frequency {lmr['fsw']['Y']['min'] / 1e6:g} to {lmr['fsw']['Y']['max'] / 1e6:g} MHz; reference {lmr['vfb']['min']} to {lmr['vfb']['max']} V; dividers 1 % with drift; inductor 33 uH +-20 %."],
        ["Limits of the model", "The minimum on-time is a typical value only; the inductor's saturation has no tolerance; loop stability cannot be shown (the TI model is encrypted); only the 10 uF capacitors have a bias curve."]],
        "m_sch_bucks.png", "The converters and inductors on the power sheet of the schematic.",
        "analysis/31_power/bucks.py; sim/bucks.json; ti-lmr51420-datasheet; coilank-aps-series-datasheet")]
    block_diagram(C.BUILD / "m_calc_bucks.png", [
        ("Inputs", [f"Input voltage {C.F['v_min']}, 12.0 and {C.F['v_max']} V",
                    f"Switching frequency {lmr['fsw']['Y']['min'] / 1e6:g}, {lmr['fsw']['Y']['typ'] / 1e6:g} and {lmr['fsw']['Y']['max'] / 1e6:g} MHz (the 1.1 MHz variant)",
                    f"Output voltage from the reference and the divider: {bs['1V0']['vout_v']:.3f}, {bs['3V8']['vout_v']:.3f} and {bs['5V6']['vout_v']:.3f} V",
                    f"Inductor {C.L_FIT} +-20 %, saturation {C.isat:.2f} A; output capacitors derated for DC bias, tolerance and class"]),
        ("Equations", [f"On-time = Vout / (Vin fsw), against the {lmr['ton_min_s'] * 1e9:.0f} ns minimum; fold-back at Vin = Vout / (tON_MIN fsw)",
                       "Ripple current = (Vin - Vout) Vout / (L fsw Vin); ratio = ripple / 2 A, asked 20 to 60 %",
                       f"Peak = load + ripple / 2, against the {C.isat:.2f} A saturation and the {lmr['ilim']['min']:.1f} to {lmr['ilim']['max']:.1f} A current limit",
                       "Output ripple = ripple / (8 fsw C) + ripple x ESR"]),
        ("Values used", [f"U17: on-time {u17['t_on_typ_ns']:.0f} ns typical, {u17['t_on_worst_ns']:.0f} ns worst; fold-back from {u17['vin_foldback_typ_v']:.1f} V typical, {u17['vin_foldback_worst_v']:.1f} V worst",
                         f"Ripple {C.F['k_lo']} to {C.F['k_hi']} % of 2 A on all three rails",
                         f"Peak at most {C.F['peak_max']} A; a fault at the highest current limit exceeds saturation on all three",
                         f"Output ripple at most {max(bs[r]['dv_worst_mv'] for r in C.RAILS):.1f} mV worst case"])])
    out.append(fig_slide(tag, "Bucks: the calculation", "m_calc_bucks.png", [
        "The equations are the datasheet's (sections 8.3 and 9.2 of the LMR51420 sheet); the corners are the product of the input and frequency ranges."],
        "analysis/31_power/sim/bucks.json; ti-lmr51420-datasheet p.5, p.18"))
    chart_ontime_corners(C)
    out.append(fig_slide(tag, "Bucks: on-time at the input and frequency corners", "m_ontime_corners.png", [
        f"Only the 1.0 V converter comes near the {lmr['ton_min_s'] * 1e9:.0f} ns minimum: below the line it folds back (item on slide {pos['ton']}); the 3.8 V and 5.6 V converters have on-times of 150 to 400 ns."],
        "analysis/31_power/sim/bucks.json (rails, on_time)"))
    chart_peak_output(C)
    out.append(fig_slide(tag, "Bucks: peak current and output ripple", "m_peak_output.png", [
        f"Peak current is far below saturation in normal operation; in a fault the highest current limit passes it. The ripple ratio is the item on slide {pos['ripple']}.",
        f"Output ripple is at most {max(bs[r]['dv_worst_mv'] for r in C.RAILS):.1f} mV; the ripple that reaches the loads is the supply-noise analysis."],
        "analysis/31_power/sim/bucks.json (peak, output_ripple)"))
    out.append(steps(tag, "Bucks: how to run it and view the results", [
        {"head": "Rerun the buck model", "cmd": "./run python3 analysis/31_power/bucks.py",
         "why": "Reads sim/loads.json, local_temperature.csv and the netlist; writes sim/bucks.json and prints a table per rail; add --check for the model's own checks."},
        {"head": "View the results", "cmd": "./run python3 -m json.tool analysis/31_power/sim/bucks.json",
         "why": "rails[rail] holds on_time, ripple, peak and output_ripple; options holds the inductor and variant options; cannot_show lists what the sheet does not allow. The charts of this section are drawn by methods.py."},
        {"head": "Check the headline", "cmd": f"{TEST_POWER} -k \"p1_ or p2_ or peak_current or output_capacitance_and_ripple\"",
         "why": "On-time and fold-back voltage, the ripple ratio, the peak and the derated output capacitance, each worked in the test from datasheet figures."}],
        "analysis/31_power/README.md; tests/test_power.py"))
    return out


def group_regulators(C, pic, pos):
    tag = "Method 3: Regulators"
    rs, rg = C.rs, C.regs["regulators"]
    vin = {}
    for r in C.REG_ORDER:
        v = rg[r]["vin_v"]
        k = rg[r]["in_rail"]
        lo, hi = vin.get(k, (9e9, 0))
        vin[k] = (min(lo, v["min"]), max(hi, v["max"]))
    fam = ", ".join(f"{r} {rs[r]['vout_v']:.3g} V" for r in C.REG_ORDER)
    out = [what(tag, "Regulators: what was done", [
        ["Question", "Does each linear regulator keep its output with the lowest input its source can give, inside its load rating, junction limit and output-capacitance range?"],
        ["Method", "Per regulator: output voltage corners, input headroom (input minimum less output maximum less dropout), load against rating, dissipation, derated output capacitance against the sheet's range."],
        ["Parts included", f"{fam} (boxed; U39 is on the ADC sheet), with their dividers and output capacitors."],
        ["Inputs", "Netlist; dropout, accuracy, ground current and capacitor tables with page (LP5907, TPS7A49, LD39200); source corners from the bucks; DC-bias curve."],
        ["Conditions", "Reference and divider tolerance with drift; junction -40 to 125 C figures; input 11.4 to 12.6 V less the bead drop; capacitor tolerance, class and bias at the output voltage."],
        ["Limits of the model", "Dropout is the datasheet maximum at the rated current, at every load (a bound; the typical curve beside it); the LD39200 stability area is read from a plot; only the 10 uF part has a bias curve; the PA current is a floor."]],
        "m_sch_regs.png", "The regulators on the power sheet of the schematic.",
        "analysis/31_power/regulators.py; sim/regulators.json; st-ld39200, ti-lp5907, ti-tps7a49 datasheets")]
    heads = ", ".join(f"{r} {rs[r]['headroom_worst_mv']:.0f}" for r in C.REG_ORDER)
    block_diagram(C.BUILD / "m_calc_regs.png", [
        ("Inputs", [f"Input corners: 3V8 buck {vin['3V8'][0]:.2f} to {vin['3V8'][1]:.2f} V; 5V6 buck from {vin['5V6'][0]:.2f} V; 12 V rail {vin['12V'][0]:.2f} to {vin['12V'][1]:.2f} V",
                    "Output: reference (+-2 to 2.5 %), divider (+-1 %, drift), feedback current",
                    "Load, typical and maximum, from method 1; the rated current of each sheet",
                    "Output capacitors on the net and behind the beads; tolerance, X5R class, DC-bias curve"]),
        ("Equations", ["Headroom = Vin min - Vout max - dropout; dropout the sheet's maximum at its rated current, at every load; divider temperature clamped at 155 C",
                       "Dissipation = (Vin - Vout) Iout + Vin Iq; junction bound from the sheet's RthJA (the board path is method 4)",
                       "Derated C = sum of C (1 + tolerance) (1 + bias at Vout) (1 + class change), against the stable range",
                       "Load = maximum current / rated current"]),
        ("Values used", [f"Headroom, worst case (mV): {heads}",
                         f"Load at most {C.F['load_pct_max']} % of the rating ({C.F['load_pct_ref']}); worst-case dissipation up to {max(rs[r]['p_worst_w'] for r in C.REG_ORDER):.2f} W",
                         f"U21 keeps {C.F['u21_cmin']} uF of its 2.2 to 10 uF range; U20 reaches {C.F['u20_cmax']} uF of 10 uF"])])
    out.append(fig_slide(tag, "Regulators: the calculation", "m_calc_regs.png", [
        "Dropout, accuracy and capacitor ranges are read from the datasheets with their page; the stored output has them per regulator."],
        "analysis/31_power/sim/regulators.json"))
    chart_reg_diss(C)
    out.append(fig_slide(tag, "Regulators: dissipation and load", "m_reg_diss.png", [
        f"Every regulator is inside its rating ({C.F['load_pct_max']} % at most), see slide {pos['rest']}; the dissipation feeds the thermal model of method 4.",
        f"Headroom is on slide {pos['head']} and the output capacitance on slide {pos['caps']}: not drawn again here."],
        "analysis/31_power/sim/regulators.json (summary, dissipation)"))
    out.append(steps(tag, "Regulators: how to run it and view the results", [
        {"head": "Rerun the regulator model", "cmd": "./run python3 analysis/31_power/regulators.py",
         "why": "Reads sim/bucks.json, sim/loads.json, local_temperature.csv, the DC-bias CSV and the netlist; writes sim/regulators.json and prints a table per regulator."},
        {"head": "View the results", "cmd": "./run python3 -m json.tool analysis/31_power/sim/regulators.json",
         "why": "summary holds the figures of the Backup table; regulators[ref] holds headroom, load_check, dissipation and capacitance with each source page; options holds the U21 capacitor options."},
        {"head": "Check the headline", "cmd": f"{TEST_POWER} -k \"headroom or dissipation or output_capacitance_u2 or regulator_loads\"",
         "why": "Headroom, load, dissipation and the derated capacitance of U20, U21 and U24 each worked in the test from datasheet figures and the DC-bias CSV."}],
        "analysis/31_power/README.md; tests/test_power.py"))
    return out


def group_thermal(C, pic, pos):
    tag = "Method 4: Thermal model"
    th = C.th
    inp = th["inputs"]
    rise_hand = th["cases"]["typ"]["board_total_w"] / (2 * inp["h_typ"] * inp["board_area_mm2"] * 1e-6)   # the typical board at its own h
    out = [what(tag, "Thermal model: what was done", [
        ["Question", f"How hot does each power part run at {C.F['t_hot']} C and at {C.F['t_hot_goal']} C ambient in still air, with the board's own heating?"],
        ["Method", "Every hot part is a heat source on one copper plate of the board's area: the plate spreads each part's heat, the film coefficient sets the board's rise, and each part adds its package path."],
        ["Parts included", f"The {C.F['n_parts']} parts marked on the board: PA U14, ADC U8, FPGA U30, regulators U20 to U25 and U39, converters U17 to U19."],
        ["Inputs", f"Powers from methods 1 to 3 (the PA at its {C.PA_DBM} current less the RF leaving at the SMA); board outline and copper fills read from the PCB (pcbnew, read only); theta and junction limits per part."],
        ["Conditions", f"Open still air, h computed at the board's rise (plate correlation plus radiation, the worse orientation): typical, all ground fills, h = {th['inputs']['h_typ']:.0f} W/m2K; worst, maximum powers, the L2 and L5 planes only, h = {C.F['h_main']} (sensitivity {C.F['h_sens_lo']} and {C.F['h_sens_hi']}); ambient {C.F['t_hot']} and {C.F['t_hot_goal']} C."],
        ["Limits of the model", f"Still air, no enclosure or airflow; the plate is a circle of the board's area with each coupling taken from the centre; a junction above {th['inputs']['model_tj_max_c']:.0f} C is beyond the model and never printed as a number; heat leaves only through the copper and the two faces."]],
        "m_board_hot.png", "Top view of the board: the parts of the model in red.",
        "analysis/31_power/thermal.py; sim/thermal.json, thermal_geom.json; kicad/fmcw3.kicad_pcb (read only)")]
    block_diagram(C.BUILD / "m_calc_thermal.png", [
        ("Inputs", [f"Board {inp['board_bbox_mm'][0]:.0f} x {inp['board_bbox_mm'][1]:.0f} mm, area {inp['board_area_mm2']:.0f} mm2; copper by layer from the PCB; k copper {inp['k_cu']:.0f}, FR4 {inp['k_fr4']} W/mK",
                    f"Film coefficient computed for open still air (plate correlations plus radiation, emissivity 0.9 assumed): h = {inp['h_typ']:g} W/m2K typical, {inp['h_main']:g} worst; {inp['h_sens'][0]:g} and {inp['h_sens'][1]:g} as sensitivity runs; ambient {C.F['t_hot']} C required, {C.F['t_hot_goal']} C goal",
                    f"Power of each part, typical and maximum: {th['cases']['typ']['board_total_w']:.1f} W and {th['cases']['worst']['board_total_w']:.1f} W on the board",
                    "Package path per part: pad copper and vias (ep), GND lead (lead), or theta JA less the JEDEC board (corr)"]),
        ("Equations", [f"Board rise = P / (2 h A) = {th['cases']['typ']['board_total_w']:.2f} W / (2 x {inp['h_typ']:g} x {inp['board_area_mm2']:.0f} mm2) = {rise_hand:.0f} C",
                       "Spreading under each part: fin equation on the copper plate; neighbours add their coupling at their distance",
                       "Package: theta JC plus pad and vias, or theta JB plus the lead, or theta JA less the plate resistance of the JEDEC board",
                       "Tj = ambient + board rise + neighbours + spreading + package"]),
        ("Values used", [f"Board rise {C.F['rise_typ']} C typical ({C.F['board_w_typ']} W), {C.F['rise_worst']} C worst case ({C.F['board_w_worst']} W): the board dissipation, the 12 V power less the {C.F['rf_w']} W of RF leaving at the SMA",
                         f"Junction limits {C.F['lim_lo']} to {C.F['lim_hi']} C; at h = {inp['h_main']:g} every part is over its limit (beyond {inp['model_tj_max_c']:.0f} C the model is not stated)",
                         f"Film coefficient that meets each limit: {C.F['h_reg_lo']} to {C.F['h_reg_hi']} W/m2K (FPGA {C.F['h_fpga']}, PA {C.F['h_pa']})",
                         f"PA: each 100 mA adds {C.F['pa_sens']} C; the limit is reached at {C.F['pa_limit_ma']} mA"])])
    out.append(fig_slide(tag, "Thermal model: the calculation", "m_calc_thermal.png", [
        "The board's rise is worked by hand above (power over twice the film coefficient and the area); the tests check the plate against a second solver and the package paths by hand."],
        "analysis/31_power/sim/thermal.json; analysis/31_power/plate_physics.py (the plate model)"))
    chart_dissipation(C)
    out.append({"layout": "figure", "title": "Thermal model: what each part dissipates", "tag": tag, "figure": "m_dissipation.png", "width": 7.4,
                "bullets": [f"The PA dissipates {th['powers']['typ']['p_w']['U14']:.1f} W at its {C.PA_DBM} current (the supply power less the RF at the SMA): the largest by far.",
                            "Regulators dissipate the drop between their input and output: "
                            + " and ".join(sorted(C.REG_ORDER, key=lambda r: -th["powers"]["max"]["p_w"][r])[:2]) + " carry the most."],
                "sources": "analysis/31_power/sim/thermal.json (powers)"})
    chart_thermal_h(C)
    out.append(fig_slide(tag, "Thermal model: board rise and cooling needed", "m_thermal_h.png", [
        f"The board's own rise falls as 1 / h; the film coefficient that meets each part's limit is the number to use (item on slide {pos['still']}; the PA on slide {pos['pa']}).",
        "The still-air film coefficient is a stated assumption: a housing or airflow changes every result."],
        "analysis/31_power/sim/thermal.json (cases typ, worst; cooling)", width=9.6))
    out.append(steps(tag, "Thermal model: how to run it and view the results", [
        {"head": "Read the board (only when the board changes)", "cmd": "./run --native python3 -I analysis/31_power/thermal.py --geom",
         "why": "Reads kicad/fmcw3.kicad_pcb with pcbnew, read only, into sim/thermal_geom.json (outline, copper fills, part positions)."},
        {"head": "Rerun the model and view the table", "cmd": "./run python3 analysis/31_power/thermal.py",
         "why": "About 30 s. Writes sim/thermal.json (cases, cooling, powers, pa_current_limit_ma) and prints Tj and margin per part. The board picture of this section: ./run --native uv run python tools/pictures.py board kicad/fmcw3.kicad_pcb OUT.png U14 U22"},
        {"head": "Check the headline", "cmd": f"{TEST_POWER} -k \"thermal or plate or ep_path or corr_path or junction or pa_current\"",
         "why": "The plate against a second solver, the board rise, the part powers, the via and JEDEC corrections, the film coefficient that meets U22's limit and the PA current limit, each by hand."}],
        "analysis/31_power/README.md; tests/test_power.py"))
    return out


def group_audit(C, pic, pos, refs):
    tag = "Method 5: Temperature audit"
    n_parts = sum(int(r["n"]) for r in C.audit)
    basis = Counter(r["rating_basis"] for r in C.audit)
    cls = audit_counts(C)
    out = [what(tag, "Temperature audit: what was done", [
        ["Question", "Is every fitted part used inside the temperature range of its datasheet, at the temperature it will actually have?"],
        ["Method", "One row per BOM line: its rated range and where it comes from, its local temperature, the class limits (capacitor dielectric, resistor power and drift, bead and inductor current at temperature), then a verdict at four conditions."],
        ["Parts included", f"All {C.n_lines} fitted BOM lines ({n_parts} parts, {len(cls)} classes). The board picture marks the lines outside the goal range ({C.AMB_GOAL_RANGE}) or with no rating."],
        ["Inputs", "The final parts list and decisions, the netlist, the datasheet of each line (id and page), the thermal results and the part positions read from the board."],
        ["Conditions", f"Ambient {C.F['t_cold']} and {C.F['t_hot']} C (required), {C.F['t_cold_goal']} and {C.F['t_hot_goal']} C (goal); local temperature typical and worst case."],
        ["Limits of the model", f"{basis['jlc']} lines are rated from the JLC page only and {basis['none']} has no rating on file (each a finding); the local temperature has the limits of the thermal model (still air)."]],
        "m_board_audit.png", "Top view: the parts of the lines outside the goal range or without a rating.",
        "analysis/31_power/temperature_audit.py; temperature_audit.csv, local_temperature.csv; parts/final_parts.csv")]
    block_diagram(C.BUILD / "m_calc_audit.png", [
        ("Inputs", [f"{C.n_lines} BOM lines, {n_parts} parts: value, part number, refdes, class",
                    f"Rated range per line: datasheet and page ({basis['datasheet']} lines), JLC attribute ({basis['jlc']}), mechanical ({basis['mechanical']}), none ({basis['none']})",
                    "Local temperature of each refdes: ambient + board rise + neighbours + the part's own rise (the thermal model)",
                    "Class data: dielectric (X5R 85 C, X7R 125 C), rated voltage, power rating at temperature, TCR, current derating"]),
        ("Checks", ["Rating: local temperature inside the rated minimum and maximum",
                    "Capacitor: class limit, capacitance change, applied against rated voltage",
                    "Resistor: power at the local temperature against its derated rating; drift of the dividers",
                    "Bead and inductor: current against the rating derated at the local temperature"]),
        ("Verdicts", [f"At the {C.F['t_hot']} C ambient alone: {C.F['amb_inside']} of {C.F['n_rated']} rated lines inside",
                      f"Typical local temperature: {C.F['typ_outside']} outside; worst case: {C.F['worst_outside']} outside",
                      f"Goal range {C.F['t_cold_goal']} to {C.F['t_hot_goal']} C at the ambient alone: {C.F['goal_outside']} lines outside",
                      "Every line outside, commercial grade or unrated is a row of the findings register"])])
    out.append(fig_slide(tag, "Temperature audit: the calculation", "m_calc_audit.png", [
        "A line is outside when its local temperature leaves its rated range at the condition; the rating and its page are in the audit table."],
        "analysis/31_power/temperature_audit.csv"))
    chart_audit(C)
    out.append({"layout": "figure", "title": "Temperature audit: lines outside, by class", "tag": tag, "figure": "m_audit.png", "width": 8.2,
                "bullets": [f"Held to the ambient alone almost every line is inside; at the local temperature most are outside, which is the cooling decision (item on slide {pos['parts']}).",
                            f"The lines outside the goal range are individual parts: the jack, the card socket, the switches, U45 and Y1 (slide {pos['rated']})."],
                "sources": "analysis/31_power/temperature_audit.csv"})
    out.append(steps(tag, "Temperature audit: how to run it and view the results", [
        {"head": "Rerun the audit", "cmd": "./run python3 analysis/31_power/temperature_audit.py",
         "why": "Writes temperature_audit.csv and local_temperature.csv (which bucks.py and regulators.py read) and prints a line per BOM line. The part positions: add --geom with ./run --native -I."},
        {"head": "View the results", "cmd": "libreoffice --calc analysis/31_power/temperature_audit.csv",
         "why": "One row per BOM line: rating, source page, local temperatures, class checks, verdicts and finding id. The charts of this section: methods.py; the Backup table groups it by class."},
        {"head": "Check the headline", "cmd": "./run uv run pytest tests/test_temperature_audit.py -q",
         "why": "Every fitted line has a row; classes, resistor power and drift, bead current and IC ranges are checked per part against their datasheets; the verdicts follow from each row's numbers."}],
        "analysis/31_power/README.md; tests/test_temperature_audit.py"))
    return out


def group_hotplug(C, pic, pos, peaks):
    tag = "Method 6: Hot plug"
    hp = C.inp["hot_plug"]
    lim = hp["limits"]
    asm = hp["assumptions"]
    rows = []
    for key, name in (("jack", "Jack node (C64 alone)"), ("input", "Whole input lumped")):
        n = hp["nodes"][key]
        peaks_all = [x["v_peak"] for x in n["grid"]]
        vp = n["central"]["v_peak"]
        over = [lab for lab, v in (("jack 24 V", lim["jack_v"]), ("capacitors 25 V", lim["cap_v"]), ("TPS7A49 36 V", lim["u21_v"]),
                                   ("LMR51420 38 V", lim["buck_v"])) if vp > v]
        rows.append([name, f"{vp:.0f}", f"{min(peaks_all):.0f} to {max(peaks_all):.0f}", f"{n['central']['i_peak']:.0f}",
                     f"{n['bound_dcbias_v']:.0f}", ", ".join(over) or "none"])
    write_csv(C.BUILD / "m_hotplug.csv", ["Circuit", "Peak, central lead (V)", "Peak over the leads (V)", "Peak current (A)",
                                           "Bound, no lead resistance (V)", "Ratings passed at the central peak"], rows)
    out = [what(tag, "Hot plug: what was done", [
        ["Question", "What does the 12 V input survive: a hot plug of the adapter, and a reversed adapter?"],
        ["Method", "The adapter's step into the input capacitors through an assumed lead (an RLC ring with the ceramics as charge-voltage curves of the vendor plot); the zero-resistance bound by energy balance; each part's limit on the net."],
        ["Parts included", "The jack CON2, the bead FB11, the capacitors C64, C60 to C62, C70, C71 (10 uF 25 V X5R) and C89 (1 uF 50 V), boxed; converters and U21 as the limits."],
        ["Inputs", "Netlist; the DC-bias curve of the 10 uF part; the ratings of the jack (24 V), the capacitors (25 V), the TPS7A49 (36 V) and the LMR51420 (38 V) with page."],
        ["Conditions", f"Adapter stepped to {C.F['v_max']} V; lead {asm['l_uh'][0]} to {asm['l_uh'][-1]} uH (central {asm['l_central_uh']:g}) and {asm['r_ohm'][0]} to {asm['r_ohm'][-1]} ohm (central {asm['r_central_ohm']:g}); the least-capacitance corner (-10 %, X5R)."],
        ["Limits of the model", f"The lead and the adapter are not on file (assumed); above 25 V the curve is held flat, so peaks there are good to tens of percent; the bead is ignored in the lumped node. LTspice agrees with the model to {C.F['hp_lt_dev']} %; the lead sets the peak ({C.F['hp_lt_lo']} to {C.F['hp_lt_hi']} V)."]],
        "m_sch_input.png", "The jack, the bead and the input capacitors on the power sheet of the schematic.",
        "analysis/31_power/input12v.py, hotplug_circuit.py; sim/input12v.json; sim/hotplug_jack.cir, hotplug_input.cir")]
    out.append(fig_slide(tag, "Hot plug: the circuit of the jack node","m_circuit_jack.png", [
        f"The adapter V1 is a step to {C.F['v_max']} V behind CON2; the lead (1 uH) and the contact (0.1 ohm) are assumed, not on file. C64 sits on the jack side of the bead FB11.",
        "Committed as sim/hotplug_jack.cir and .asc, drawn here from the netlist; each model part is labelled with the refdes it stands for."],
        "analysis/31_power/sim/hotplug_jack.cir, hotplug_jack.asc"))
    out.append(fig_slide(tag, "Hot plug: the circuit of the whole input","m_circuit_input.png", [
        "The six 10 uF capacitors share one charge table of the vendor curve (the least-capacitance corner); C89 is constant. The bead FB11 is ignored: the two circuits bracket it.",
        "Committed as sim/hotplug_input.cir and .asc; a test reads both back and compares them."],
        "analysis/31_power/sim/hotplug_input.cir, hotplug_input.asc"))
    out.append(fig_slide(tag, "Hot plug: waveforms against the ratings","m_waveforms.png", [
        f"Without protection the ring passes the jack's 24 V and the capacitors' 25 V in both circuits, and the jack node reaches the converters' 38 V (item on slide {pos['input']}).",
        "Grey: the corners of the lead. The peaks are estimates: the capacitance above 25 V is the curve held flat."],
        "analysis/31_power/sim/hotplug_jack.cir, hotplug_input.cir integrated in methods.py; sim/input12v.json (limits)"))
    out.append({"layout": "table", "title": "Hot plug: peaks against the ratings","tag": tag, "size": 11, "max_h": 4.4, "table": "m_hotplug.csv",
                "widths": [2.3, 1.7, 1.9, 1.4, 2.0, 3.2],
                "note": f"The bound with no lead resistance is {hp['headline']['bound_v']:.0f} V; {hp['headline']['r_for_24v_ohm']:.2f} ohm in series holds the peak at 24 V. Limits: jack {lim['jack_v']:.0f} V, capacitors {lim['cap_v']:.0f} V, TPS7A49 {lim['u21_v']:.0f} V, LMR51420 {lim['buck_v']:.0f} V.",
                "sources": "analysis/31_power/sim/input12v.json (hot_plug)"})
    out.append(steps(tag, "Hot plug: how to run it and view the results", [
        {"head": "Rerun the model and rewrite the circuits", "cmd": "./run python3 analysis/31_power/input12v.py && ./run python3 analysis/31_power/hotplug_circuit.py",
         "why": "input12v.py writes sim/input12v.json (the peaks, the bound, the options); hotplug_circuit.py writes sim/hotplug_jack and hotplug_input as .cir and .asc (--check compares them to what the model writes)."},
        {"head": "Open the circuit in LTspice", "cmd": "./run --sim-gui ltspice analysis/31_power/sim/hotplug_input.asc",
         "why": "Starts LTspice through tools/sim_gui_ltspice.sh on your X11 desktop; press Run for the transient and probe the node. The .cir beside it is the same circuit; hotplug_jack.asc is the jack node."},
        {"head": "Check the headline", "cmd": "./run uv run pytest tests/test_hotplug_circuit.py tests/test_pictures.py -q",
         "why": "The .cir and .asc compared, the values and refdes against the model and the KiCad netlist, the netlist integrated with a second method, and every element drawn in the picture."}],
        "analysis/31_power/README.md; tests/test_hotplug_circuit.py"))
    return out


def group_rail_voltage(C, pic, pos):
    tag = "Method 7: Rail voltage"
    rows = C.rv["rows"]
    n_cross = len(C.rv["crossings"])
    rails = C.rv["rails"]
    out = [what(tag, "Rail voltage: what was done", [
        ["Question", "Does each rail's output stay inside the recommended operating range, and below the absolute maximum, of every part on it, at every corner?"],
        ["Method", "One row per rail and part: the rail's output in the four columns of the corner rule against the part's range, each with its datasheet page; a part behind a ferrite bead has the bead's drop taken off."],
        ["Parts included", f"{len(rails)} rails: the 12 V rail, the three bucks and the seven regulators, and the {len(rows)} (rail, part) pairs of every IC on them (the sources are boxed)."],
        ["Inputs", "The corners of methods 2 and 3, the bead currents of method 1, the netlist, and the recommended range and absolute maximum of each load with its manifest id and page."],
        ["Conditions", "Typical; worst over tolerance, supply and ambient; worst with the local temperature of the typical board and of the worst-case board (clamped at each part's rating)."],
        ["Limits of the model", "The regulators' load and line regulation and the ripple of the linear outputs are not in the table (the datasheets give typical figures only); over-voltage events are method 6; what is plugged into the header J2 is not known."]],
        "m_sch_sources.png", "The sources of the rails on the power sheet of the schematic.",
        "analysis/31_power/rail_voltage.py; sim/rail_voltage.json; rail_voltage.csv")]
    block_diagram(C.BUILD / "m_calc_railv.png", [
        ("Inputs", [f"Rail output corners: the buck outputs of method 2 (less half their ripple) and the regulator outputs of method 3, in four columns",
                    "The 12 V rail from the requirement (11.4 to 12.6 V) less the bead's drop at the current it feeds",
                    f"{len(rows)} (rail, part) pairs read from the netlist, each with the part's recommended range and absolute maximum and the page"]),
        ("Calculation", ["Margin low = rail minimum - the part's recommended minimum; margin high = the recommended maximum - rail maximum",
                         "A regulator out of headroom gives its input less its dropout: the low end is the smaller of that and the set-point minimum",
                         "The check reads the netlist: every listed pin is on the rail, and every IC of a rail is a row or a stated exemption"]),
        ("Values used", [f"{n_cross} crossings of a recommended range at the worst case with local temperature; none of an absolute maximum",
                         "Mixer (5 V), ADF4158 (3.3 V analog), the FPGA's auxiliary supply (1.8 V) and the gain blocks (3.0 V)",
                         "The worst case of each row is in rail_voltage.csv"])])
    out.append(fig_slide(tag, "Rail voltage: the calculation", "m_calc_railv.png", [
        "Every limit is a datasheet figure with its page; the rail corners are those of the converter and regulator models."],
        "analysis/31_power/sim/rail_voltage.json"))
    rv_rows = C.system.rail_table(C)
    out.append({"layout": "table", "title": "Rail voltage: results against each load", "tag": tag, "size": 11, "max_h": 4.6,
                "table": "m_railv.csv", "widths": [0.8, 0.8, 1.0, 1.7, 2.1, 1.7, 1.0, 1.5, 1.2],
                "note": f"The margin is the smaller distance to the recommended range at the worst case with local temperature; negative is outside. The item on slide {pos['railv']} draws the {n_cross} crossings.",
                "sources": "analysis/31_power/sim/rail_voltage.json"})
    out.append(steps(tag, "Rail voltage: how to run it and view the results", [
        {"head": "Rerun the rail-voltage table", "cmd": "./run python3 analysis/31_power/rail_voltage.py",
         "why": "Reads sim/bucks.json, regulators.json, currents.json and the netlist; writes sim/rail_voltage.json and rail_voltage.csv; run.py runs it last."},
        {"head": "View the results", "cmd": "libreoffice --calc analysis/31_power/rail_voltage.csv",
         "why": "One row per rail and part: the output in four cases, the recommended range and absolute maximum with their pages, the margins and the verdict."},
        {"head": "Check the headline", "cmd": "./run uv run pytest tests/test_rail_voltage.py -q",
         "why": "The register rows for the four rails against the table, and the netlist reading that every part of a rail has a row."}],
        "analysis/31_power/README.md; tests/test_rail_voltage.py"))
    return out


def build(C, pos):
    """The slides of the Methods section, divider first, and the stored file names the deck draws. Writes the pictures,
    charts and tables into C.BUILD."""
    import pictures as pic
    pics = make_pictures(C)
    peaks = chart_waveforms(C)
    slides = [{"layout": "bullet", "title": "Methods", "bullets": [
        "One group per evaluation: what was done and with which parts, the model, the results, and how to run it."]}]
    slides += group_rail_loads(C, pic, pos)
    slides += group_bucks(C, pic, pos)
    slides += group_regulators(C, pic, pos)
    slides += group_thermal(C, pic, pos)
    slides += group_audit(C, pic, pos, pics["m5_refs"])
    slides += group_hotplug(C, pic, pos, peaks)
    slides += group_rail_voltage(C, pic, pos)
    return slides, {"pictures": pics, "peaks": peaks}
