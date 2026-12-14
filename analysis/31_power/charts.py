"""The charts of the item slides of the power deck (ana-12 step 8, the chart rules of docs/design-review-decks.md): the limit drawn
and labelled, the failing item highlighted, every category labelled, no note over an axis or another label, text as near the slide
body as the picture allows (10 pt and over), and a result outside the thermal model's range never drawn as a number.

Called by figures.py with `C`, its namespace: every value is read from the stored results (sim/*.json), never recomputed.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

NAVY, TEAL, RED, AMBER, GREEN, GREY = "#012169", "#007a87", "#c0392b", "#f9a825", "#2e7d32", "#7f8c8d"
FS = 10.5
W, H = 5.6, 4.6          # the picture is drawn at the size it is shown (the item slide's right-hand column)


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=FS - 0.5)


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)


def chart_pa(C, path):
    """PA junction against its supply current at the worst-case board, drawn only inside the model's range."""
    pa = C.pa
    floor, lim_ma = pa["floor_ma"], pa["limit_ma"]
    slope = pa["sensitivity_c_per_100ma"] / 100
    top = C.th["inputs"]["model_tj_max_c"]
    lim = C.LIM["U14"]
    x_top = floor - (pa["tj_at_floor_c"] - top) / slope        # the current at which the line leaves the model's range
    xs = [0, x_top]
    ys = [pa["tj_at_floor_c"] - slope * (floor - x) for x in xs]
    fig, ax = plt.subplots(figsize=(W, H))
    ax.plot(xs, ys, color=RED, lw=2.4)
    ax.axhline(lim, color="black", lw=1.8)
    ax.text(floor * 0.98, lim - 6, f"limit {C.F['pa_lim']} C", fontsize=FS, ha="right", va="top")
    ax.plot([lim_ma], [lim], "o", color=NAVY, ms=8)
    ax.annotate(f"the limit is reached\nat {C.F['pa_limit_ma']} mA", (lim_ma, lim), (lim_ma + 70, lim - 62), fontsize=FS,
                arrowprops=dict(arrowstyle="->", color=NAVY))
    ax.axhspan(top, top + 40, color="#eeeeee", zorder=0)
    ax.text(floor * 0.98, top + 20, f"above {top:.0f} C: beyond the model", fontsize=FS - 1, ha="right", va="center", color=GREY)
    ax.axvline(floor, color=GREY, lw=1.2, ls=":")
    ax.text(floor * 0.985, 22, f"supply current at {C.PA_DBM},\n{C.F['pa_floor_ma']} mA: above {top:.0f} C", fontsize=FS - 1, ha="right", va="bottom")
    ax.set_xlabel("PA supply current, worst-case board (mA)", fontsize=FS)
    ax.set_ylabel(f"PA junction at {C.F['t_hot']} C ambient (C)", fontsize=FS)
    ax.set_xlim(0, floor * 1.02)
    ax.set_ylim(0, top + 40)
    style(ax)
    save(fig, path)


def chart_ontime(C, path):
    vo = C.bucks["rails"]["1V0"]["vout_v"]["typ"]
    fs = C.bucks["rails"]["1V0"]["fsw_hz"]
    xs = [10 + 0.05 * i for i in range(81)]
    fig, ax = plt.subplots(figsize=(W, H))
    for key, col in (("min", TEAL), ("typ", NAVY), ("max", RED)):
        ax.plot(xs, [1e9 * vo / (v * fs[key]) for v in xs], color=col, lw=2, label=f"{fs[key] / 1e6:g} MHz")
    ton = C.bucks["lmr"]["ton_min_s"] * 1e9
    ax.axhline(ton, color="black", lw=1.8)
    ax.axvspan(C.V_MIN, C.V_MAX, color="#d0d5dd", alpha=0.6)
    ax.plot([C.V_MAX], [C.u17["t_on_worst_ns"]], "o", color=RED, ms=8)
    ax.annotate(f"worst case {C.F['ton_worst']} ns", (C.V_MAX, C.u17["t_on_worst_ns"]), (12.9, 52), fontsize=FS,
                arrowprops=dict(arrowstyle="->", color=RED))
    ax.set_ylim(48, 128)
    ax.set_xlabel("input voltage (V)", fontsize=FS)
    ax.set_ylabel("U17 switch on-time (ns)", fontsize=FS)
    h, l = ax.get_legend_handles_labels()
    h += [plt.Line2D([0], [0], color="black", lw=1.8), plt.Rectangle((0, 0), 1, 1, color="#d0d5dd", alpha=0.6)]
    l += [f"minimum on-time {C.F['ton_min']} ns (typical value only)", "the input range, 12 V +/-5 %"]
    ax.legend(h, l, title="switching frequency", fontsize=FS - 1.5, title_fontsize=FS - 1.5, frameon=False, loc="upper right")
    style(ax)
    save(fig, path)


def chart_ripple(C, path):
    """Ripple current range per rail for the fitted inductor and three smaller values; the bars of a rail are centred on its label."""
    opts = C.bucks["options"]
    series = [(f"{C.L_FIT} fitted", {r: C.bucks["rails"][r]["ripple"] for r in C.RAILS}, NAVY)]
    for L, col in (("10 uH", TEAL), ("6.8 uH", AMBER), ("4.7 uH", GREEN)):
        series.append((L, {r: opts[r]["inductor"][L]["ripple"] for r in C.RAILS}, col))
    fig, ax = plt.subplots(figsize=(W, H))
    lo, hi = C.bucks["lmr"]["k_range"]
    ax.axvspan(100 * lo, 100 * hi, color="#d8eed8", zorder=0)
    pitch, bar = 1.0, 0.8
    ticks, labels = [], []
    for g, r in enumerate(C.RAILS):
        base = g * (len(series) + 1) * pitch
        for k, (name, d, col) in enumerate(series):
            y = base + k * pitch
            ax.barh(y, 100 * (d[r]["k_max"] - d[r]["k_min"]) + 0.5, left=100 * d[r]["k_min"] - 0.25, height=bar, color=col,
                    label=name if g == 0 else None)
        ticks.append(base + (len(series) - 1) * pitch / 2)
        labels.append(f"{[k for k, v in C.BUCK_RAIL.items() if v == r][0]}, {r}")
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels, fontsize=FS)
    ax.invert_yaxis()
    ax.set_xlim(0, 65)
    ax.set_xlabel("inductor ripple current, % of the 2 A rating (minimum to maximum)", fontsize=FS - 1)
    h, l = ax.get_legend_handles_labels()
    h.append(plt.Rectangle((0, 0), 1, 1, color="#d8eed8"))
    l.append("asked: 20 to 60 %")
    ax.legend(h, l, fontsize=FS - 1.5, frameon=True, framealpha=0.95, loc="lower right")
    style(ax)
    save(fig, path)


def chart_headroom(C, path):
    """Input headroom per regulator: typical, worst over tolerance, supply and ambient, and worst with the local temperature."""
    names = C.REG_ORDER
    cases = (("typ", "typical", "black"), ("ambient", "worst, ambient only", TEAL), ("local_worst", "worst with local temperature", RED))
    fig, ax = plt.subplots(figsize=(W, H))
    w = 0.26
    for k, (case, lab, col) in enumerate(cases):
        vals = []
        for r in names:
            h = C.regs["regulators"][r]["headroom"]
            vals.append(1000 * (h["margin_typ_v"] if case == "typ" else h["cases"][case]["margin_v"]))
        ax.bar([i + (k - 1) * w for i in range(len(names))], vals, w * 0.92, color=col, label=lab)
    ax.axhline(0, color="black", lw=1.2)
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels([f"{r}\n{C.regs['regulators'][r]['out_net'].strip('/').split('/')[-1]}" for r in names], fontsize=FS - 1)
    ax.set_ylabel("input voltage above output plus dropout (mV)", fontsize=FS - 1)
    ax.legend(fontsize=FS - 1.5, frameon=False, loc="upper right")
    style(ax)
    save(fig, path)


def chart_caps(C, path):
    """Output capacitance after DC bias, tolerance and class against the sheet's range; the failing regulator in red."""
    names = C.REG_ORDER
    fig, ax = plt.subplots(figsize=(W, H))
    for i, r in enumerate(names):
        s = C.rs[r]
        lo, hi = s["c_range_uF"]
        ax.add_patch(plt.Rectangle((lo, i - 0.38), hi - lo, 0.76, color="#d8eed8", zorder=1))
        edge = r in ("U23", "U25")       # the sheet gives no upper edge to the range (plot edge)
        bad = (s["c_min_shown_uF"] < lo or s["c_max_uF"] > hi) and not edge
        col = RED if bad else NAVY
        ax.plot([max(s["c_min_shown_uF"], 0.3), s["c_max_uF"]], [i, i], color=col, lw=5, solid_capstyle="butt", zorder=3)
        ax.plot([s["c_typ_uF"]], [i], "o", color="white", mec="black", ms=7, zorder=4)
    ax.set_xscale("log")
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels([f"{r}, {C.regs['regulators'][r]['out_net'].strip('/').split('/')[-1]}" for r in names], fontsize=FS - 0.5)
    ax.invert_yaxis()
    ax.set_xlim(0.3, 120)
    ax.set_xlabel("output capacitance after DC bias, tolerance and class (uF)", fontsize=FS - 1)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color="#d8eed8"), plt.Line2D([0], [0], color=NAVY, lw=5), plt.Line2D([0], [0], color=RED, lw=5),
                       plt.Line2D([0], [0], marker="o", color="w", mec="black", mfc="white", ms=7)],
              labels=["the sheet's stable range", "capacitance, minimum shown to maximum", "outside the range", "typical"],
              fontsize=FS - 2, loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=2, frameon=False)
    style(ax)
    save(fig, path)


def chart_audit_counts(C, path):
    """Rated BOM lines outside their range at each condition (the 85 rated lines are the whole bar)."""
    a = C.aud
    rows = [(f"ambient alone, 0 to {C.F['t_hot']} C", a["n_rated"] - a["amb_inside"] - 0, TEAL),
            (f"goal range, {C.F['t_cold_goal']} to {C.F['t_hot_goal']} C, ambient alone", a["goal_outside"], AMBER),
            (f"typical local temperature at {C.F['t_hot']} C", a["typ_outside"], NAVY),
            (f"worst-case local temperature at {C.F['t_hot']} C", a["worst_outside"], RED)]
    fig, ax = plt.subplots(figsize=(W, H * 0.8))
    for i, (lab, n, col) in enumerate(rows):
        ax.barh(i, a["n_rated"], color="#e3e7ee", height=0.6)
        ax.barh(i, n, color=col, height=0.6)
        ax.text(n + 1.5, i, f"{n}", va="center", fontsize=FS)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows], fontsize=FS - 1.5)
    ax.invert_yaxis()
    ax.set_xlim(0, a["n_rated"] * 1.12)
    ax.set_xlabel(f"rated BOM lines outside their range (of {a['n_rated']})", fontsize=FS)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color="#e3e7ee")], labels=[f"all {a['n_rated']} rated lines"], fontsize=FS - 1.5,
              loc="lower right", frameon=False)
    style(ax)
    save(fig, path)


def chart_icap(C, path):
    """Derated capacitance on the 12 V rail against the total the converter and regulator sheets ask for."""
    vals = [(f"typical, {C.F['v_nom']} V bias", float(C.F["rail_typ_uf"]), TEAL),
            (f"worst case, {C.F['v_max']} V bias, -10 %", float(C.F["rail_worst_uf"]), RED)]
    fig, ax = plt.subplots(figsize=(W, H * 0.7))
    for i, (lab, v, col) in enumerate(vals):
        ax.barh(i, v, color=col, height=0.55)
        ax.text(v + 0.3, i, f"{v:.1f} uF", va="center", fontsize=FS)
    ax.axvline(float(C.F["rail_rec_uf"]), color="black", lw=2)
    ax.text(float(C.F["rail_rec_uf"]) - 0.3, 1.45, f"asked: {C.F['rail_rec_uf']} uF in total", fontsize=FS - 1, ha="right", va="top")
    ax.set_yticks(range(len(vals)))
    ax.set_yticklabels([v[0] for v in vals], fontsize=FS - 1)
    ax.set_xlim(0, 20)
    ax.set_ylim(1.7, -0.6)
    ax.set_xlabel("derated capacitance on the 12 V rail (uF)", fontsize=FS)
    style(ax)
    save(fig, path)


def chart_hotplug(C, path):
    """Peak voltage of a hot plug against every rating on the 12 V input, lowest first."""
    lim = C.inp["hot_plug"]["limits"]
    hp = C.hp
    fig, ax = plt.subplots(figsize=(W, H))
    lines = ((lim["jack_v"], f"jack {lim['jack_v']:.0f} V", AMBER, "--"), (lim["cap_v"], f"capacitors {lim['cap_v']:.0f} V", AMBER, ":"),
             (lim["u21_v"], f"TPS7A49 {lim['u21_v']:.0f} V", RED, "--"), (lim["buck_v"], f"LMR51420 {lim['buck_v']:.0f} V", RED, ":"))
    for v, lab, col, ls in lines:
        ax.axvline(v, color=col, lw=2, ls=ls, label=lab)
    lo, hi = hp["estimate_range_v"]
    ax.plot([lo, hi], [2, 2], color=NAVY, lw=7, solid_capstyle="butt")
    ax.plot([hp["estimate_central_v"]], [2], "o", color="white", mec="black", ms=8)
    ax.plot([hp["bound_v"]], [1], "D", color=RED, ms=8)
    dmp = C.inp["options"]["electrolytic_damper"]
    ax.plot([dmp["peak_with_damper_central_v"]], [0], "o", color=GREEN, ms=8)
    ax.set_yticks([0, 1, 2])
    ax.set_yticklabels(["with a bulk\ncapacitor", "no cable resistance\n(upper bound)", "estimate over\nassumed cables"], fontsize=FS - 1)
    ax.set_ylim(-0.6, 2.7)
    ax.set_xlim(0, 52)
    ax.set_xlabel("peak voltage on the 12 V input after a hot plug (V)", fontsize=FS - 1)
    ax.legend(fontsize=FS - 2, frameon=True, framealpha=0.95, loc="upper left", title="ratings")
    style(ax)
    save(fig, path)
