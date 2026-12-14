"""The charts of the sequencing report and deck (ana-02 audit, deck part).

Called by figures.py with `C`, the namespace of its data: `C.S` the facts of sim/facts.json (verdicts.py --facts) by name,
`C.TR` the stored waveforms of sim/traces.json (traces.py), `C.su` the start-up runs, `C.BUILD` the output folder. Every
number printed on a chart is a fact, formatted here; every limit is drawn from the fact that holds it. Nothing here computes
a result: the waveforms are plotted as stored, and a crossing is located on a trace only to place an arrow.
"""
import csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

NAVY, TEAL, RED, AMBER, GREEN, GREY, PURPLE = "#012169", "#007a87", "#c0392b", "#d68910", "#2e7d32", "#7f8c8d", "#7d3c98"
RAIL_COL = {"v1v0": TEAL, "v1v8": NAVY, "v3v3d": AMBER, "v3v0": GREEN, "v3v3a": PURPLE}
RAIL_NAME = {"v1v0": "1V0 (VCCINT)", "v1v8": "1V8 (VCCAUX)", "v3v3d": "3V3D (VCCO)", "v3v0": "3V0 (ADC VDD)", "v3v3a": "3V3A (IF amplifier)"}
PIN_COL = {"ainpa": RED, "clka": "#e67e22", "oea": "#6e2c00"}
PIN_NAME = {"ainpa": "analog input", "clka": "clock input", "oea": "output enable"}
FS = 11                       # chart text, at the slide body size once the figure is scaled to the slide


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=FS - 1)
    ax.grid(alpha=0.25)


def save(fig, path, rect=None):
    fig.tight_layout(rect=rect)
    fig.savefig(path, dpi=170)
    plt.close(fig)


def _excess(w, pin, lim):
    return [p - v - lim for p, v in zip(w[pin], w["v3v0"])]


def _spans(t, y):
    """(start, end) of each stretch where y > 0."""
    out, a = [], None
    for ti, yi in zip(t, y):
        if yi > 0 and a is None:
            a = ti
        elif yi <= 0 and a is not None:
            out.append((a, ti))
            a = None
    if a is not None:
        out.append((a, t[-1]))
    return out


def _cross(t, y, level, rising):
    for ti, yi in zip(t, y):
        if (yi >= level) if rising else (yi <= level):
            return ti
    return None


def _shade(ax, t, w_none, w_all, lim, pins, x=lambda v: v):
    for w, col in ((w_none, RED), (w_all, AMBER)):
        for p in pins:
            for a, b in _spans(t, _excess(w, p, lim)):
                ax.axvspan(x(a), x(b), color=col, alpha=0.13, lw=0)


def timing_up(C, out):
    """Power-up: left, the five rails from 12 V applied to the removal at the slow power corner, as built (solid) and with
    all three fixes (dashed), the 1V8 ramp limit drawn from where 1V8 starts; right, the first 10 ms at the case with the
    largest analog over-voltage: 3V0 and 3V3A, and below them each driven pin's excess over VDD + 0.3 V."""
    S, TR = C.S, C.TR["cases"]
    lim = S["lim_pin_over_v"]
    a_n, a_f = TR[C.CASE_RAILS + "_none"]["rails"], TR[C.CASE_RAILS + "_all"]["rails"]
    p_n, p_f = TR[C.CASE_PINS + "_none"]["up"], TR[C.CASE_PINS + "_all"]["up"]
    fig = plt.figure(figsize=(12.3, 5.1))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.35, 1.0], height_ratios=[1.0, 1.0])
    ax = fig.add_subplot(gs[:, 0])
    for k in ("v1v0", "v1v8", "v3v3d", "v3v0", "v3v3a"):
        ax.plot(a_n["t_ms"], a_n[k], color=RAIL_COL[k], lw=2.0)
        ax.plot(a_f["t_ms"], a_f[k], color=RAIL_COL[k], lw=1.4, ls="--")
    _shade(ax, p_n["t_ms"], p_n, p_f, lim, ("ainpa",))
    t0 = _cross(a_n["t_ms"], a_n["v1v8"], C.RAMP_START_FRAC * max(a_n["v1v8"]), True)
    y = C.RAMP_END_FRAC * max(a_n["v1v8"])
    ax.annotate("", xy=(t0 + S["lim_ramp_hi_ms"], y), xytext=(t0, y),
                arrowprops=dict(arrowstyle="|-|", color="black", lw=1.6, mutation_scale=6))
    ax.text(t0 + S["lim_ramp_hi_ms"] / 2, y + 0.12, f"1V8 ramp limit, {S['lim_ramp_hi_ms']:.0f} ms", ha="center", fontsize=FS - 1)
    ax.set_xlim(0, S["asm_t_off_ms"])
    ax.set_ylim(0, 3.9)
    ax.set_xlabel("time after 12 V is applied (ms)", fontsize=FS)
    ax.set_ylabel("rail (V)", fontsize=FS)
    ax.set_title("Rails at the slow power corner", fontsize=FS + 1)
    style(ax)
    b = fig.add_subplot(gs[0, 1])
    for k in ("v3v0", "v3v3a"):
        b.plot(p_n["t_ms"], p_n[k], color=RAIL_COL[k], lw=2.0)
        b.plot(p_f["t_ms"], p_f[k], color=RAIL_COL[k], lw=1.4, ls="--")
    _shade(b, p_n["t_ms"], p_n, p_f, lim, ("ainpa",))
    b.set_xlim(0, C.ZOOM_MS)
    b.set_ylabel("rail (V)", fontsize=FS)
    b.set_title("First milliseconds, largest analog over-voltage", fontsize=FS + 1)
    b.tick_params(labelbottom=False)
    style(b)
    c = fig.add_subplot(gs[1, 1], sharex=b)
    for p in ("ainpa", "clka", "oea"):
        c.plot(p_n["t_ms"], _excess(p_n, p, lim), color=PIN_COL[p], lw=2.0)
        c.plot(p_f["t_ms"], _excess(p_f, p, lim), color=PIN_COL[p], lw=1.4, ls="--")
    _shade(c, p_n["t_ms"], p_n, p_f, lim, ("ainpa",))
    c.axhline(0, color="black", lw=1.6)
    c.text(C.ZOOM_MS * 0.98, 0.04, f"limit: VDD + {lim:.1f} V", ha="right", va="bottom", fontsize=FS - 1)
    c.set_ylim(-3.6, 0.9)
    c.set_xlabel("time after 12 V is applied (ms)", fontsize=FS)
    c.set_ylabel("pin above limit (V)", fontsize=FS)
    style(c)
    _legend(fig)
    save(fig, out, rect=(0, 0.1, 1, 1))


def timing_down(C, out):
    """12 V removal: left, the five rails from the removal on, as built (solid) and with all three fixes (dashed), with the
    time 1V8 stays up after 1V0 has fallen; right, each driven pin's excess over VDD + 0.3 V."""
    S, TR = C.S, C.TR["cases"]
    lim = S["lim_pin_over_v"]
    n, f = TR[C.CASE_DOWN + "_none"], TR[C.CASE_DOWN + "_all"]
    t_off = n["t_off_ms"]
    w_n, w_f = n["down"], f["down"]
    x = [t - t_off for t in w_n["t_ms"]]
    xf = [t - t_off for t in w_f["t_ms"]]
    fig, (ax, c) = plt.subplots(1, 2, figsize=(12.3, 5.1), gridspec_kw=dict(width_ratios=[1.2, 1.0]))
    for k in ("v1v0", "v1v8", "v3v3d", "v3v0", "v3v3a"):
        ax.plot(x, w_n[k], color=RAIL_COL[k], lw=2.0)
        ax.plot(xf, w_f[k], color=RAIL_COL[k], lw=1.4, ls="--")
    _shade(ax, w_n["t_ms"], w_n, w_f, lim, ("ainpa", "clka", "oea"), x=lambda v: v - t_off)
    # the interval 1V8 stays up after 1V0: from 1V0 at 10 % (located on the trace) for the stored fact's length. The trace case is
    # the worst case of that fact, so the arrow's end falls where 1V8 reaches 10 %; both points are marked on their traces and
    # joined by thin guides to the arrow, which sits above every trace (all rails are under 2 V by then)
    assert C.CASE_DOWN + "_none" == S["worst_off_1v8_case"], (C.CASE_DOWN, S["worst_off_1v8_case"])
    lv = C.FALL_FRAC
    v0, v8 = lv * max(w_n["v1v0"]), lv * max(w_n["v1v8"])
    a = _cross(x, w_n["v1v0"], v0, False)
    bb = a + S["off_1v8_after_1v0_none_ms"]
    y_ar = 0.62 * max(w_n["v3v3d"])
    for xx, yy, col in ((a, v0, RAIL_COL["v1v0"]), (bb, v8, RAIL_COL["v1v8"])):
        ax.plot([xx, xx], [yy, y_ar], color="black", lw=0.9, ls=":", zorder=4)
        ax.plot([xx], [yy], "o", color=col, mec="black", ms=6, zorder=5)
    ax.annotate("", xy=(bb, y_ar), xytext=(a, y_ar),
                arrowprops=dict(arrowstyle="<->", color="black", lw=1.4, shrinkA=0, shrinkB=0), zorder=5)
    ax.text((a + bb) / 2, y_ar + 0.08, f"1V8 up {S['off_1v8_after_1v0_none_ms']:.1f} ms after 1V0\n(each at {lv * 100:.0f} % of its level)",
            ha="center", va="bottom", fontsize=FS - 1)
    ax.set_xlim(x[0], x[-1])
    ax.set_ylim(0, 3.9)
    ax.set_xlabel("time after 12 V is removed (ms)", fontsize=FS)
    ax.set_ylabel("rail (V)", fontsize=FS)
    ax.set_title("Rails at the widest wrong order", fontsize=FS + 1)
    style(ax)
    for p in ("ainpa", "clka", "oea"):
        c.plot(x, _excess(w_n, p, lim), color=PIN_COL[p], lw=2.0)
        c.plot(xf, _excess(w_f, p, lim), color=PIN_COL[p], lw=1.4, ls="--")
    _shade(c, w_n["t_ms"], w_n, w_f, lim, ("ainpa", "clka", "oea"), x=lambda v: v - t_off)
    c.axhline(0, color="black", lw=1.6)
    c.text(x[-1] * 0.98, 0.04, f"limit: VDD + {lim:.1f} V", ha="right", va="bottom", fontsize=FS - 1)
    c.set_xlim(x[0], x[-1])
    c.set_ylim(-3.6, 0.9)
    c.set_xlabel("time after 12 V is removed (ms)", fontsize=FS)
    c.set_ylabel("pin above limit (V)", fontsize=FS)
    c.set_title("Driven pins of the ADC against their limit", fontsize=FS + 1)
    style(c)
    _legend(fig)
    save(fig, out, rect=(0, 0.1, 1, 1))


def _legend(fig):
    h = [Line2D([], [], color=RAIL_COL[k], lw=2.2, label=RAIL_NAME[k]) for k in RAIL_COL]
    h += [Line2D([], [], color=PIN_COL[p], lw=2.2, label=PIN_NAME[p]) for p in PIN_COL]
    h += [Line2D([], [], color="black", lw=2.0, label="as built"), Line2D([], [], color="black", lw=1.4, ls="--", label="all three fixes"),
          Patch(color=RED, alpha=0.25, label="pin over its limit, as built"), Patch(color=AMBER, alpha=0.3, label="over, with the fixes")]
    fig.legend(handles=h, loc="lower center", ncol=6, fontsize=FS - 1.5, frameon=False, columnspacing=1.2, handlelength=2.2)


# ----------------------------------------------------------------------------------------------- the item charts
VARIANTS = (("none", "as built"), ("f3a", "clock divider"), ("f4e", "clamp diodes"), ("en", "enables from 3V0"),
            ("chosen", "divider and diodes"), ("all", "all three"))
GROUPS = (("analog", "analog inputs", NAVY), ("clock", "clock and MUX", TEAL), ("control", "output enable, shutdown", AMBER))


def pins(C, out):
    """The worst margin of each pin group inside VDD + 0.3 V, per fix set, at power-up and at removal."""
    S = C.S
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 4.6), sharey=True)
    for ax, ph, ttl in ((axs[0], "up", "12 V applied"), (axs[1], "down", "12 V removed")):
        for j, (grp, lab, col) in enumerate(GROUPS):
            xs = [i + 0.27 * (j - 1) for i in range(len(VARIANTS))]
            ax.bar(xs, [S[f"port_{v}_{grp}_{ph}_margin_v"] for v, _ in VARIANTS], width=0.26, color=col, label=lab)
        ax.axhline(0, color="black", lw=1.6)
        ax.set_xticks(range(len(VARIANTS)))
        ax.set_xticklabels([lab for _, lab in VARIANTS], fontsize=FS - 1, rotation=25, ha="right")
        ax.set_title(ttl, fontsize=FS + 1)
        style(ax)
    axs[0].set_ylabel(f"margin inside VDD + {S['lim_pin_over_v']:.1f} V (V)\nbelow zero: over the limit", fontsize=FS)
    fig.legend(*axs[0].get_legend_handles_labels(), loc="lower center", ncol=3, fontsize=FS - 1, frameon=False)
    save(fig, out, rect=(0, 0.07, 1, 1))


FS_ITEM = 14                  # the item slide's single chart: 12 pt or more once scaled into the slide's figure box


def pins_item(C, out):
    """The item slide's chart: the worst margin of each pin group inside VDD + 0.3 V, as built and with all three fixes, at
    power-up and at removal (one panel, sized for the figure box of an item slide)."""
    S = C.S
    rows = [(f"{lab}, {phl}", grp, ph) for grp, lab, _ in (("analog", "analog", 0), ("clock", "clock, MUX", 0), ("control", "enable, shutdown", 0))
            for ph, phl in (("up", "power-up"), ("down", "removal"))]
    fig, ax = plt.subplots(figsize=(5.6, 4.6))
    for j, (vn, col, lab) in enumerate((("none", RED, "as built"), ("all", GREEN, "all three fixes"))):
        ax.barh([i + 0.2 * (2 * j - 1) for i in range(len(rows))], [S[f"port_{vn}_{g}_{ph}_margin_v"] for _, g, ph in rows],
                height=0.38, color=col, label=lab)
    ax.axvline(0, color="black", lw=1.8)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows], fontsize=FS_ITEM - 1)
    ax.invert_yaxis()
    ax.tick_params(axis="x", labelsize=FS_ITEM - 1)
    ax.set_xlabel(f"margin inside VDD + {S['lim_pin_over_v']:.1f} V (V)\nbelow zero: over the limit", fontsize=FS_ITEM)
    ax.legend(fontsize=FS_ITEM - 1, frameon=False, loc="upper center", bbox_to_anchor=(0.4, 1.16), ncol=2)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(alpha=0.25, axis="x")
    save(fig, out)


def clamp(C, out):
    """The clamp current into an analog pin of the ADC per fix set; the proposed criterion and the latch-up test drawn."""
    S = C.S
    vs = (("none", "as built"), ("f4e", "clamp diodes"), ("chosen", "divider and diodes"), ("all", "all three"))
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    floor = C.CURRENT_FLOOR_MA
    for j, (ph, col, lab) in enumerate((("up", NAVY, "12 V applied"), ("down", TEAL, "12 V removed"))):
        ax.bar([i + 0.2 * (2 * j - 1) for i in range(len(vs))], [max(S[f"port_{v}_analog_{ph}_i_ma"], floor) for v, _ in vs],
               width=0.38, color=col, label=lab)
    ax.axhline(S["lim_clamp_latchup_ma"], color=RED, lw=2)
    ax.text(len(vs) - 0.5, S["lim_clamp_latchup_ma"] * 1.25, f"{S['lim_clamp_latchup_ma']:.0f} mA latch-up test", color=RED, fontsize=FS - 1, ha="right")
    ax.axhline(S["lim_clamp_proposed_ma"], color=AMBER, lw=2, ls="--")
    ax.text(len(vs) - 0.5, S["lim_clamp_proposed_ma"] * 1.25, f"{S['lim_clamp_proposed_ma']:.0f} mA proposed criterion", color=AMBER, fontsize=FS - 1, ha="right")
    ax.set_yscale("log")
    ax.set_ylim(floor / 2, S["lim_clamp_latchup_ma"] * 8)
    ax.set_xticks(range(len(vs)))
    ax.set_xticklabels([lab for _, lab in vs], fontsize=FS - 1, rotation=20, ha="right")
    ax.set_ylabel("clamp current, analog pin (mA)", fontsize=FS)
    ax.legend(fontsize=FS - 1, frameon=False, loc="center right")
    style(ax)
    save(fig, out)


def criterion(C, out):
    """Clamp current of each pin group as built against the options for a criterion."""
    S = C.S
    grp = (("analog inputs", S["port_none_analog_up_i_ma"], S["port_none_analog_down_i_ma"]),
           ("clock and MUX", S["port_none_clock_up_i_ma"], S["port_none_clock_down_i_ma"]),
           ("output enable, shutdown", S["port_none_control_up_i_ma"], S["port_none_control_down_i_ma"]))
    floor = C.CURRENT_FLOOR_MA
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    for j, (col, lab) in enumerate(((NAVY, "12 V applied"), (TEAL, "12 V removed"))):
        ax.bar([i + 0.2 * (2 * j - 1) for i in range(3)], [max(g[1 + j], floor) for g in grp], width=0.38, color=col, label=lab)
    ax.axhline(S["lim_clamp_latchup_ma"], color=RED, lw=2)
    ax.text(2.45, S["lim_clamp_latchup_ma"] * 1.25, "latch-up test, not a rating", color=RED, fontsize=FS - 1, ha="right")
    ax.axhline(S["lim_clamp_proposed_ma"], color=AMBER, lw=2, ls="--")
    ax.text(2.45, S["lim_clamp_proposed_ma"] * 1.25, "proposed criterion", color=AMBER, fontsize=FS - 1, ha="right")
    ax.set_yscale("log")
    ax.set_ylim(floor / 2, S["lim_clamp_latchup_ma"] * 8)
    ax.set_xticks(range(3))
    ax.set_xticklabels([g[0] for g in grp], fontsize=FS - 1, rotation=15, ha="right")
    ax.set_ylabel("clamp current as built (mA)", fontsize=FS)
    ax.legend(fontsize=FS - 1, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.13), ncol=2)
    style(ax)
    save(fig, out)


def leftover(C, out):
    """What the three fixes leave over VDD + 0.3 V at removal, for the typical models and each end of the diode models."""
    S = C.S
    cases = (("typical", -S["port_all_analog_down_margin_v"], -S["port_all_clock_down_margin_v"]),
             ("clamp diode weakest", S["left_bat_weak_analog_down_v"], S["left_bat_weak_clock_down_v"]),
             ("clamp diode strongest", S["left_bat_strong_analog_down_v"], S["left_bat_strong_clock_down_v"]),
             ("ADC diode weakest", S["left_clamp_weak_analog_down_v"], S["left_clamp_weak_clock_down_v"]),
             ("ADC diode strongest", S["left_clamp_strong_analog_down_v"], S["left_clamp_strong_clock_down_v"]))
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    for j, (col, lab) in enumerate(((NAVY, "analog inputs"), (TEAL, "clock and MUX"))):
        ax.barh([i + 0.2 * (2 * j - 1) for i in range(len(cases))], [c[1 + j] for c in cases], height=0.38, color=col, label=lab)
    ax.axvline(0, color="black", lw=1.8)
    ax.text(0.003, -0.75, f"limit: VDD + {S['lim_pin_over_v']:.1f} V", fontsize=FS - 1, va="center")
    ax.set_yticks(range(len(cases)))
    ax.set_yticklabels([c[0] for c in cases], fontsize=FS - 1)
    ax.set_ylim(len(cases) - 0.5, -1.05)          # a row of room above the first case for the limit's label
    ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.05))
    ax.set_xlabel("over the limit at 12 V removal (V)", fontsize=FS)
    ax.legend(fontsize=FS - 1, frameon=False, loc="lower right")
    style(ax)
    save(fig, out)


def clk(C, out):
    """The steady clock high level inside VDD + 0.3 V, as built and with the divider, at the supply bands."""
    S = C.S
    names = (("before", "as built"), ("f3a", "divider"), ("f3a_bat", "divider and diode"))
    bands = (("nom", "supplies nominal", GREEN), ("2pct", "supplies +-2 %", AMBER), ("5pct", "supplies +-5 %", RED))
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    for j, (bd, lab, col) in enumerate(bands):
        ax.bar([i + 0.27 * (j - 1) for i in range(3)], [S[f"clk_{fx}_{bd}_margin_v"] for fx, _ in names], width=0.26, color=col, label=lab)
    ax.axhline(0, color="black", lw=1.6)
    ax.set_xticks(range(3))
    ax.set_xticklabels([n for _, n in names], fontsize=FS - 1)
    ax.set_ylabel(f"clock high level inside VDD + {S['lim_pin_over_v']:.1f} V (V)", fontsize=FS)
    ax.legend(fontsize=FS - 1, frameon=False, loc="upper left")
    style(ax)
    save(fig, out)


def en(C, out):
    """3V3A's start against the moment 3V0 passes the enable threshold, as built and with the enables from 3V0."""
    S = C.S
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    rows = (("none", "as built", RED), ("en", "enables from 3V0", GREEN))
    for i, (vn, lab, col) in enumerate(rows):
        lo, hi = S[f"port_{vn}_en_start_lo_ms"], S[f"port_{vn}_en_start_hi_ms"]
        ax.barh(i, hi - lo, left=lo, color=col, height=0.45)
        ax.text(max(hi, 0) + 0.05, i, f"{lo:.2f} to {hi:.2f} ms", va="center", fontsize=FS - 1)
    ax.axvline(0, color="black", lw=1.6)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[1] for r in rows], fontsize=FS - 1)
    ax.invert_yaxis()
    lo = min(S[f"port_{r[0]}_en_start_lo_ms"] for r in rows)
    ax.set_xlim(lo * 1.4, abs(lo) * 0.9)
    ax.set_xlabel("3V3A starts, minus 3V0 at its enable level (ms)\nbelow zero: the IF amplifier first", fontsize=FS)
    style(ax)
    save(fig, out)


def ramp_options(C, out):
    """The 1V8 ramp over the corners for each bypass option, against the window of the FPGA."""
    S = C.S
    names = (("base", "as built"), ("c97", "C97 smaller"), ("c96", "C96 smaller"), ("c99", "C99 smaller"), ("all3", "all three smaller"))
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    for i, (vn, lab) in enumerate(names):
        lo, hi = S[f"opt_{vn}_ramp_1v8_lo_ms"], S[f"opt_{vn}_ramp_1v8_hi_ms"]
        ok = S["lim_ramp_lo_ms"] <= lo and hi <= S["lim_ramp_hi_ms"]
        ax.barh(i, hi - lo, left=lo, color=GREEN if ok else RED, height=0.5)
        ax.text(hi + 1, i, f"{lo:.1f} to {hi:.1f} ms", va="center", fontsize=FS - 1)
    ax.axvline(S["lim_ramp_hi_ms"], color="black", lw=2)
    ax.text(S["lim_ramp_hi_ms"] + 0.6, -0.75, f"{S['lim_ramp_hi_ms']:.0f} ms limit", fontsize=FS - 1, va="center")
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels([n for _, n in names], fontsize=FS - 1)
    ax.set_ylim(len(names) - 0.5, -1.05)          # top row of room for the limit's label, first option at the top
    ax.set_xlim(0, S["lim_ramp_hi_ms"] * 1.6)
    ax.set_xlabel("1V8 ramp over the corners (ms)", fontsize=FS)
    style(ax)
    save(fig, out)


def ramps(C, out):
    """Ramp time of each FPGA rail over the corners against the window, on a log scale."""
    S = C.S
    items = (("1V0", S["ramp_1v0_none_lo_ms"], S["ramp_1v0_none_hi_ms"]), ("1V8", *C.RAMP_1V8),   # the survey's, inside the parts' ratings
             ("1V8, C97 smaller", S["opt_c97_ramp_1v8_lo_ms"], S["opt_c97_ramp_1v8_hi_ms"]),
             ("3V3D", S["ramp_3v3d_none_lo_ms"], S["ramp_3v3d_none_hi_ms"]))
    lo_l, hi_l = S["lim_ramp_lo_ms"], S["lim_ramp_hi_ms"]
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    for i, (n, lo, hi) in enumerate(items):
        ok = lo_l <= lo and hi <= hi_l
        ax.barh(i, max(hi - lo, lo * 0.15), left=lo, color=GREEN if ok else RED, height=0.5, zorder=3, ec="black" if hi - lo < lo * 0.15 else None)
        nd = 3 if hi < 1 else 1               # as the slides print the same range: 0.143 to 0.149 ms, 2.4 to 13.0 ms
        ax.text(hi * 1.25, i, f"{lo:.{nd}f} to {hi:.{nd}f} ms", va="center", fontsize=FS - 1)
    ax.axvspan(lo_l / 100, lo_l, color="#f2d7d5", zorder=0)
    ax.axvspan(hi_l, hi_l * 100, color="#f2d7d5", zorder=0)
    ax.set_xscale("log")
    ax.set_xlim(lo_l / 4, hi_l * 30)
    ax.set_yticks(range(len(items)))
    ax.set_yticklabels([x[0] for x in items], fontsize=FS - 1)
    ax.invert_yaxis()
    ax.set_xlabel(f"ramp time (ms); shaded: outside {lo_l:g} to {hi_l:.0f} ms", fontsize=FS)
    style(ax)
    save(fig, out)


def u51(C, out):
    """U51's release margin below the lowest final 1V8 on each board condition, with and without the ADJ current."""
    S = C.S
    conds = (("ambient", "ambient only"), ("local_typ", "local, typical board"), ("local_worst", "local, worst board\n(above the rating)"))
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    for j, (suf, col, lab) in enumerate((("", NAVY, "ADJ current at its typical value"), ("_no_iadj", TEAL, "ADJ current zero"))):
        ax.bar([i + 0.2 * (2 * j - 1) for i in range(3)], [S[f"u51_margin_{c}{suf}_mv"] for c, _ in conds], width=0.38, color=col, label=lab)
    ax.axhline(0, color="black", lw=1.6)
    ax.set_xticks(range(3))
    ax.set_xticklabels([n for _, n in conds], fontsize=FS - 1)
    ax.set_ylabel("lowest final 1V8 minus release level (mV)", fontsize=FS)
    ax.legend(fontsize=FS - 1, frameon=False, loc="upper right")
    style(ax)
    save(fig, out)


def adj(C, out):
    """The lowest ADJ voltage of each adjustable regulator at removal against its absolute minimum."""
    S = C.S
    regs = (("u22", "U22, 5V"), ("u23", "U23, 1V8"), ("u24", "U24, 3V3A"))
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    ax.bar(range(3), [S[f"adj_{r}_min_v"] for r, _ in regs], width=0.5, color=RED)
    for i, (r, _) in enumerate(regs):
        ax.text(i, S[f"adj_{r}_min_v"] - 0.03, f"{S[f'adj_{r}_min_v']:.2f} V", ha="center", va="top", fontsize=FS - 1)
    ax.axhline(S["lim_adj_v"], color="black", lw=2, label=f"absolute minimum {S['lim_adj_v']:.1f} V")
    ax.set_ylim(min(S[f"adj_{r}_min_v"] for r, _ in regs) * 1.3, 0.15)
    ax.legend(fontsize=FS - 1, frameon=False, loc="upper center")
    ax.set_xticks(range(3))
    ax.set_xticklabels([n for _, n in regs], fontsize=FS - 1)
    ax.set_ylabel("lowest ADJ voltage at 12 V removal (V)", fontsize=FS)
    style(ax)
    save(fig, out)


def order_off(C, out):
    """How long 1V8 and 3V3D stay up after 1V0 has fallen, as built and with the fixes."""
    S = C.S
    items = (("1V8 after 1V0", "off_1v8_after_1v0"), ("3V3D after 1V0", "off_3v3d_after_1v0"))
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    for j, (fx, col, lab) in enumerate((("none", RED, "as built"), ("chosen", AMBER, "divider and diodes"))):
        ax.bar([i + 0.2 * (2 * j - 1) for i in range(2)], [S[f"{k}_{fx}_ms"] for _, k in items], width=0.38, color=col, label=lab)
    ax.axhline(0, color="black", lw=1.6, label="recommended: zero (the reverse order)")
    ax.set_ylim(0, max(S[f"{k}_none_ms"] for _, k in items) * 1.3)
    ax.set_xticks(range(2))
    ax.set_xticklabels([n for n, _ in items], fontsize=FS - 1)
    ax.set_ylabel("longest time up after 1V0 has fallen (ms)", fontsize=FS)
    ax.legend(fontsize=FS - 1, frameon=False, loc="upper right")
    style(ax)
    save(fig, out)


def anchor(C, out):
    """The start-up model against the LD39200's Figure 24 (the anchor of the bypass-capacitor model)."""
    S, su = C.S, C.su
    rows = list(csv.DictReader(open(C.HERE / "ld39200_fig24.csv")))
    fig, ax = plt.subplots(figsize=(5.9, 4.6))
    ax.plot([float(r["t_ms"]) for r in rows], [float(r["vout_v"]) for r in rows], color=GREY, lw=5, alpha=0.6, label="datasheet Figure 24")
    ax.plot(su["fig24"]["trace_t_ms"], su["fig24"]["trace_v"], color=NAVY, lw=1.8, label="model")
    ax.axvline(S["fig24_hand_ms"], color=RED, ls=":", lw=1.6, label=f"90 % by hand, {S['fig24_hand_ms']:.1f} ms")
    ax.set_xlabel("time (ms)", fontsize=FS)
    ax.set_ylabel("output (V)", fontsize=FS)
    ax.legend(fontsize=FS - 1, frameon=False, loc="lower right")
    style(ax)
    save(fig, out)


def rise(C, out):
    """The 1V8 rise of U23 at the typical and slow corners, with the ramp limit (Method 1 results)."""
    S, su = C.S, C.su
    fig, ax = plt.subplots(figsize=(10.4, 4.4))
    for corner, col in (("fast", GREEN), ("typ", TEAL), ("slow", RED)):
        d = su["board"]["U23"][corner]
        ax.plot(d["trace_t_ms"], d["trace_v"], color=col, lw=2, label=f"{corner} corner, 90 % at {S[f'hand_base_u23_t90_{corner}_ms']:.1f} ms by hand")
    ax.axvline(S["lim_ramp_hi_ms"], color="black", lw=2, label=f"{S['lim_ramp_hi_ms']:.0f} ms ramp limit")
    ax.set_xlabel("time from enable (ms)", fontsize=FS)
    ax.set_ylabel("1V8 (V)", fontsize=FS)
    ax.legend(fontsize=FS - 1, frameon=False, loc="lower right")
    style(ax)
    save(fig, out)


def order(C, out):
    """When each FPGA rail reaches 90 % over the corner set (Method 3 results)."""
    S = C.S
    fig, ax = plt.subplots(figsize=(10.4, 4.2))
    cols = {"1v0": TEAL, "1v8": NAVY, "3v3d": AMBER}
    for i, k in enumerate(("1v0", "1v8", "3v3d")):
        lo, hi = S[f"t90_{k}_none_lo_ms"], S[f"t90_{k}_none_hi_ms"]
        ax.barh(i, hi - lo, left=lo, color=cols[k], height=0.5)
        ax.text(hi + 1.5, i, f"{lo:.1f} to {hi:.1f} ms", va="center", fontsize=FS - 1)
    ax.set_yticks(range(3))
    ax.set_yticklabels(["1V0 at 90 %", "1V8 at 90 %", f"3V3D at 90 %\n({S['n_all_up_none']} cases; never in {S['never_up_none']})"], fontsize=FS - 1)
    ax.invert_yaxis()
    ax.axvline(S["asm_t_off_ms"], color=RED, lw=1.8)
    ax.text(S["asm_t_off_ms"] - 1, 2.35, "12 V removed", color=RED, fontsize=FS - 1, ha="right")
    ax.set_xlim(0, S["asm_t_off_ms"] * 1.12)
    ax.set_xlabel(f"time after 12 V is applied (ms), over the {S['n_cases_main']} cases as built", fontsize=FS)
    style(ax)
    save(fig, out)


def all_charts(C):
    B = C.BUILD
    timing_up(C, B / "timing_up.png")
    timing_down(C, B / "timing_down.png")
    pins(C, B / "pins.png")
    pins_item(C, B / "pins_item.png")
    clamp(C, B / "clamp.png")
    criterion(C, B / "criterion.png")
    leftover(C, B / "leftover.png")
    clk(C, B / "clk.png")
    en(C, B / "en.png")
    ramp_options(C, B / "options.png")
    ramps(C, B / "ramps.png")
    u51(C, B / "u51.png")
    adj(C, B / "adj.png")
    order_off(C, B / "order_off.png")
    anchor(C, B / "anchor.png")
    rise(C, B / "rise.png")
    order(C, B / "order.png")
