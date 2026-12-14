"""The system picture, the corner and anchor slides, and the rail-voltage view of the power deck (ana-12 step 8).

Called by figures.py with `C`, the namespace of figures.py (the stored model results, never recomputed here). Everything drawn
or written is read from sim/*.json: the power tree is the one of sim/consumers.json and sim/regulators.json (which the netlist
builds: `in_rail`, `out_net`, the parts on each rail), the loads are those of sim/loads.json, the corners are those of the
models, the anchor is `anchor` of sim/thermal.json. The only things typed here are the words.
"""
import csv
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

NAVY, TEAL, RED, AMBER, GREEN, GREY = "#012169", "#007a87", "#c0392b", "#f9a825", "#2e7d32", "#7f8c8d"
FS = 10.5          # chart text: as near the body size as the picture allows
STATUS_EDGE = {"Gap": RED, "Marginal": AMBER, "Not checked yet": GREY, "Meets": GREEN,
               "Below reference minimum": AMBER}    # design guidance that is not a limit (orange in the deck's chips)


def _write(path, head, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=FS)


def save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)


# ===================================================================================== the power tree
def _box(ax, x, y, w, h, lines, edge="#9aa3b2", fs=FS, bold_first=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.0,rounding_size=0.6", fc="#f2f4f8", ec=edge,
                                lw=2.2 if edge != "#9aa3b2" else 1.2))
    n = len(lines)
    for i, t in enumerate(lines):
        ax.text(x + 0.8, y + h - (i + 0.62) * h / n, t, fontsize=fs, va="center", ha="left",
                fontweight="bold" if (bold_first and i == 0) else "normal", color="#222222")


def _edge(nums, status):
    """Box edge colour: that of the worst status among the findings that sit on the part (none: the neutral grey-blue)."""
    order = ["Meets", "Not checked yet", "Below reference minimum", "Marginal", "Gap"]
    nums = [n for n in nums if n in status]
    if not nums:
        return "#9aa3b2"
    return STATUS_EDGE[max((status[n] for n in nums), key=order.index)]


def _badges(ax, x, y, nums, status):
    """Numbered discs, right to left from (x, y): the number of the bottom-line row of each finding that sits here."""
    for k, n in enumerate(nums):
        col = STATUS_EDGE[status[n]]
        ax.text(x - k * 1.9, y, str(n), fontsize=FS, color="white" if col != AMBER else "black", fontweight="bold",
                ha="center", va="center", bbox=dict(boxstyle="circle,pad=0.28", fc=col, ec="none"))


def power_tree(C, marks, status, legend, path):
    """The power tree of the board as one diagram, from the netlist's rails: the jack and bead, the three bucks, the seven linear
    regulators (each under the buck that feeds it, `in_rail` of sim/regulators.json), each with its output voltage and load
    current (typical / maximum), the loads of each rail by refdes, and the findings numbered where they sit.
    `marks` {refdes: [row numbers]}, `status` {row number: status word}, `legend` [(number, text)]."""
    rg, ld = C.regs["regulators"], C.loads["rails"]
    fig, ax = plt.subplots(figsize=(12.3, 5.5))
    ax.set_xlim(0, 100)
    ax.set_ylim(-6.5, 57)
    ax.axis("off")
    e = "#9aa3b2"
    # --- the 12 V input
    _box(ax, 0.5, 34, 19, 17, ["CON2 jack, FB11 bead", f"12 V rail, {C.F['v_min']} to {C.F['v_max']} V", f"{C.F['i12_typ']} A typical",
                               f"{C.F['i12_min']} A at {C.F['v_min']} V, worst", "(PA at its floor current)"], edge=_edge(marks.get("CON2", []), status), fs=FS - 0.5)
    _badges(ax, 18.6, 49.6, marks.get("CON2", []), status)
    # --- the bucks and U21
    tops = {"U17": 56, "U18": 45.5, "U19": 35}
    y_mid = {}
    for u, r in (("U17", "1V0"), ("U18", "3V8"), ("U19", "5V6")):
        l = ld[r]
        y = tops[u]
        _box(ax, 25, y - 9.5, 22, 9.5, [f"{u} buck, {r}", f"{C.bs[r]['vout_v']:.2f} V out",
                                        f"{l['dc_typ_a'] * 1000:.0f} mA typ, {l['dc_max_with_floor_a'] * 1000:.0f} mA max"],
             edge=_edge(marks.get(u, []), status), fs=FS - 0.5)
        _badges(ax, 46.4, y - 1.7, marks.get(u, []), status)
        y_mid[u] = y - 4.75
        ax.annotate("", xy=(25, y - 4.75), xytext=(19.6, 42.5), arrowprops=dict(arrowstyle="-|>", color=NAVY, lw=1.4))
    d = rg["U21"]
    _box(ax, 25, 14, 22, 9.5, ["U21 regulator, 10V", f"{C.rs['U21']['vout_v']:.1f} V out",
                               f"{d['load_check']['typ_a'] * 1000:.1f} mA typ, {d['load_check']['max_a'] * 1000:.1f} mA max"],
         edge=_edge(marks.get("U21", []), status), fs=FS - 0.5)
    _badges(ax, 46.4, 21.8, marks.get("U21", []), status)
    ax.annotate("", xy=(25, 18.75), xytext=(19.6, 38), arrowprops=dict(arrowstyle="-|>", color=NAVY, lw=1.4))
    # --- the linear regulators, each fed by the buck of its `in_rail`
    tops_r = {"U20": 57, "U39": 49, "U23": 41, "U24": 33, "U25": 25, "U22": 17}
    ys = {}
    for u, y in tops_r.items():
        d = rg[u]
        rail = d["out_net"].strip("/").split("/")[-1]
        lc = d["load_check"]
        _box(ax, 56, y - 6.6, 24, 6.6, [f"{u}, {rail}", f"{C.rs[u]['vout_v']:.2f} V, {lc['typ_a'] * 1000:.0f} mA typ, {lc['max_a'] * 1000:.0f} mA max"],
             edge=_edge(marks.get(u, []), status), fs=FS - 1)
        _badges(ax, 79.5, y - 1.6, marks.get(u, []), status)
        ys[u] = y - 3.3
    for u, d in rg.items():
        if u == "U21":
            continue
        s = {"3V8": "U18", "5V6": "U19"}[d["in_rail"]]
        ax.annotate("", xy=(56, ys[u]), xytext=(47, y_mid[s]), arrowprops=dict(arrowstyle="-|>", color=e, lw=1.0))
    # --- the loads of each rail, by refdes (the rail-voltage rows read the netlist)
    feeds = {}
    for r in C.rv["rows"]:
        feeds.setdefault(r["rail"], []).append(r["ref"])
    ax.text(83, 57, "Loads of each rail", fontsize=FS - 0.5, fontweight="bold", color=NAVY, va="top")
    yy = 53.2
    for key in ("3V0", "ADC 3V0", "1V8", "3V3A", "3V3D", "5V", "1V0", "10V"):
        names = list(dict.fromkeys(feeds.get(key, [])))
        if not names:
            continue
        txt = ", ".join(names[:4]) + (f" +{len(names) - 4}" if len(names) > 4 else "")
        ax.text(83, yy, f"{key}: {txt}", fontsize=FS - 1.5, va="top")
        yy -= 4.4
    other = [n for n in marks.get("other", [])]
    _box(ax, 83, 8.5, 16.5, 10, ["Other parts", "U45 (3V8), Y1, R25 (12 V)", "rated below the ambient"], edge=_edge(other, status), fs=FS - 1.5)
    _badges(ax, 98.9, 16.8, other, status)
    # --- legend: the number of every finding with its status
    ax.text(0.5, 6.2, "Findings, numbered as in the bottom line:", fontsize=FS - 0.5, fontweight="bold", color=NAVY, va="center")
    xs = [0.5, 34, 67]
    for i, (n, t) in enumerate(legend):
        col = STATUS_EDGE[status[n]]
        x = xs[i % 3]
        y = 2.4 - (i // 3) * 3.6
        ax.text(x + 1, y, str(n), fontsize=FS - 1.5, color="white" if col != AMBER else "black", fontweight="bold", ha="center",
                va="center", bbox=dict(boxstyle="circle,pad=0.25", fc=col, ec="none"))
        ax.text(x + 3, y, t, fontsize=FS - 1.5, va="center")
    save(fig, path)


# ===================================================================================== charts
def chart_h_needed(C, path):
    """The cooling each part needs (film coefficient at which it meets its limit at the ambient), against still air and the
    model's forced-air limit: never a junction temperature above the model's range."""
    parts = sorted(C.PARTS, key=lambda p: C.H_REQ[p])
    h_still, h_forced = C.th["inputs"]["h_main"], C.th["inputs"]["h_forced_max"]
    fig, ax = plt.subplots(figsize=(5.6, 4.9))
    for i, p in enumerate(parts):
        h = C.H_REQ[p]
        col = RED if h > h_forced else AMBER
        ax.barh(i, h, color=col, height=0.62)
        ax.text(h * 1.08, i, f"{h:.0f}", va="center", fontsize=FS)
    ax.set_xscale("log")
    ax.set_xlim(5, 1500)
    ax.axvline(h_still, color="black", lw=2)
    ax.axvline(h_forced, color=GREY, lw=1.6, ls="--")
    ax.set_yticks(range(len(parts)))
    ax.set_yticklabels([f"{p} {C.pname(p).split(' (')[0][:16]}" for p in parts], fontsize=FS - 1)
    ax.set_xlabel(f"film coefficient needed at {C.F['t_hot']} C ambient (W/m2K)", fontsize=FS)
    ax.legend(handles=[plt.Line2D([0], [0], color="black", lw=2), plt.Line2D([0], [0], color=GREY, lw=1.6, ls="--"),
                       plt.Rectangle((0, 0), 1, 1, color=AMBER), plt.Rectangle((0, 0), 1, 1, color=RED)],
              labels=[f"still air, {h_still:.0f}", f"forced-air limit of the model, {h_forced:.0f}", "needs airflow", "needs a heat sink or path"],
              fontsize=FS - 1.5, loc="lower right", frameon=True, framealpha=0.95)
    style(ax)
    save(fig, path)


def chart_rail_voltage(C, path):
    """Each crossing of C.rv: the rail's output range (typical dot, worst case with local temperature bar) against the load's
    recommended range, the load named."""
    cr = C.rv["crossings"]
    fig, ax = plt.subplots(figsize=(5.6, 4.7))
    labels = []
    for i, c in enumerate(cr):
        rail = C.rv["rails"][c["rail"]]
        lo, hi = rail["cases"]["local_worst"]["min"], rail["cases"]["local_worst"]["max"]
        ax.add_patch(Rectangle((c["rec"]["min"], i - 0.38), c["rec"]["max"] - c["rec"]["min"], 0.76, color="#d8eed8", zorder=1))
        ax.plot([lo, hi], [i, i], color=RED, lw=5, solid_capstyle="butt", zorder=3)
        ax.plot([rail["typ"]], [i], "o", color="white", mec="black", ms=7, zorder=4)
        ax.text(hi + 0.04, i + 0.02, f"{hi:.2f}", fontsize=FS - 1.5, va="center")
        ax.text(lo - 0.04, i + 0.02, f"{lo:.2f}", fontsize=FS - 1.5, va="center", ha="right")
        labels.append(f"{c['ref']} {c['what'].split()[0]}\n{c['rail']} rail")
    ax.set_yticks(range(len(cr)))
    ax.set_yticklabels(labels, fontsize=FS - 1.5)
    ax.invert_yaxis()
    ax.set_xlabel("rail voltage at the load (V)", fontsize=FS)
    ax.set_ylim(len(cr) - 0.4, -0.7)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color="#d8eed8"), plt.Line2D([0], [0], color=RED, lw=5),
                       plt.Line2D([0], [0], marker="o", color="w", mec="black", mfc="white", ms=7)],
              labels=["the load's recommended range", "output range, worst case with local temperature", "typical output"],
              fontsize=FS - 2, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=1, frameon=False)
    style(ax)
    save(fig, path)


def anchor_numbers(C):
    """The anchor: the upstream board on the bench (typical powers and copper, still air at a 25 C room, the PA on half the time
    and all the time), at h = 7, 10 and 15 W/m2K, against the same limits; and the hand estimate of the film coefficient at the
    board's rise (free convection on a 0.1 m plate plus radiation)."""
    a = C.th["anchor"]
    room = a["ambient_c"]
    out = {"room": room, "limits": a["parts_limits"], "duties": {}}
    for d, v in a["duties"].items():
        by = v["by_h"]
        out["duties"][d] = {h: dict(board=x["board_avg_c"], pa=x["tj_c"]["U14"], fpga=x["tj_c"]["U30"], over=x["over_limit"])
                            for h, x in by.items()}
        out["duties"][d]["w"] = v["board_w"]
        out["duties"][d]["h_still_v"] = v["h_still"]
    dt = out["duties"]["1"]["still"]["board"] - room
    # free convection 1.42 (dT / L)^0.25 on a plate L = 0.1 m, radiation 4 eps sigma T^3 at the mean of plate and room, eps 0.9
    t_mean = room + dt / 2 + 273.15
    out["h_hand"] = 1.42 * (dt / 0.1) ** 0.25 + 4 * 0.9 * 5.67e-8 * t_mean ** 3
    out["dt_hand"] = dt
    return out


def chart_anchor(C, path):
    an = anchor_numbers(C)
    lim = an["limits"]
    fig, ax = plt.subplots(figsize=(5.6, 4.4))
    cases = [("0.5", "still", "PA half the time"), ("1", "still", "PA all the time"), ("1", "10", "all the time, h 10"), ("1", "7", "all the time, h 7")]
    w = 0.38
    for i, (d, h, name) in enumerate(cases):
        x = an["duties"][d][h]
        ax.bar(i - w / 2, x["pa"], w, color=TEAL)
        ax.bar(i + w / 2, x["fpga"], w, color=NAVY)
        ax.text(i - w / 2, x["pa"] + 3, f"{x['pa']:.0f}", ha="center", fontsize=FS - 1.5)
        ax.text(i + w / 2, x["fpga"] + 3, f"{x['fpga']:.0f}", ha="center", fontsize=FS - 1.5)
    ax.axhline(lim["U14"], color=TEAL, lw=1.8, ls="--")
    ax.axhline(lim["U30"], color=NAVY, lw=1.8, ls="--")
    ax.set_xticks(range(len(cases)))
    ax.set_xticklabels([f"{n}" for _, _, n in cases], fontsize=FS - 2.5, rotation=0, wrap=True)
    for t in ax.get_xticklabels():
        t.set_wrap(True)
    ax.set_ylim(0, 215)
    ax.set_ylabel(f"junction temperature, {an['room']:.0f} C room (C)", fontsize=FS)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=TEAL), plt.Rectangle((0, 0), 1, 1, color=NAVY),
                       plt.Line2D([0], [0], color=TEAL, ls="--", lw=1.8), plt.Line2D([0], [0], color=NAVY, ls="--", lw=1.8)],
              labels=["PA U14", "FPGA U30", f"PA limit {lim['U14']:.0f} C", f"FPGA limit {lim['U30']:.0f} C"],
              fontsize=FS - 1.5, loc="upper left", ncol=2, frameon=False)
    style(ax)
    save(fig, path)


# ===================================================================================== tables
def rail_table(C):
    """build/m_railv.csv: one row per rail with its tightest load, the output range of the corner rule and the margin."""
    rows = []
    for rail, d in C.rv["rails"].items():
        mine = [r for r in C.rv["rows"] if r["rail"] == rail]
        if not mine:
            continue

        def margin(r):
            c = r["cases"]["local_worst"]
            return min(c["margin_lo"], c["margin_hi"])
        t = min(mine, key=margin)
        c = t["cases"]["local_worst"]
        rec = f"{t['rec']['min']:g} to {t['rec']['max']:g} V"
        m = margin(t)
        rows.append([rail, d["source"], f"{d['typ']:.2f}", f"{c['min']:.2f} to {c['max']:.2f}", f"{t['ref']} {t['what'].split()[0]}",
                     rec, f"{m * 1000:.0f}", t["headline"] if t["headline"] != "inside" else "inside",
                     f"{len(mine)}"])
    head = ["Rail", "Source", "Typical (V)", "Worst, local temperature (V)", "Tightest load", "Its recommended range", "Margin (mV)",
            "Result", "Loads checked"]
    _write(C.BUILD / "m_railv.csv", head, rows)
    return rows
