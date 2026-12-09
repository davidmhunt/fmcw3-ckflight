"""The system picture of the sequencing deck (ana-02 audit, deck part): the power tree and its chain of enables, power-good
and supervisor signals as built (no fix drawn), each rail with its role at the FPGA or the ADC and its load current, the
pins of the ADC that other rails drive, and the numbered rows of the bottom line where each sits.

The connections are the as-built netlist the tree model is written from (powerup.py: U24 EN on 3V8; U23 EN from R308 to
3V8 and U50 RESET watching 1V0; U25 EN from R104 to 3V8, U23 PG and U51 RESET watching 1V8); the currents are facts of
sim/facts.json (the loads of analysis/31_power). Three line styles: power solid, enable and reset dashed, pin drive
dotted, with a legend; badges carry the bottom-line row number in the colour of its status and sit on the top edge of
their box, so no badge covers a label. Enable lines are routed in the gaps between the columns of boxes.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch  # noqa: E402

NAVY, AMBER, RED = "#012169", "#b9770e", "#c0392b"
STATUS_COL = {"Gap": "#c0392b", "Marginal": "#d68910", "Decision needed": "#2e86c1", "Not checked yet": "#7f8c8d"}
FS = 10
STYLE = {"power": dict(color=NAVY, lw=2.0, ls="-"), "enable": dict(color=AMBER, lw=1.8, ls=(0, (6, 3))),
         "pin": dict(color=RED, lw=2.2, ls=(0, (1.2, 2.2)))}

# column centres (x) and widths of the boxes
X_IN, X_BUCK, X_RAIL1, X_REG, X_RAIL2, X_ADC = 1.5, 5.0, 9.0, 13.4, 19.0, 24.2
W_IN, W_BUCK, W_REG, W_RAIL2, W_ADC = 2.6, 2.6, 3.8, 5.2, 4.4


def _box(ax, B, key, x, y, w, h, lines, fc="#eef2f8", ec=NAVY, bold_first=True):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.15", fc=fc, ec=ec, lw=1.4))
    n = len(lines)
    for i, t in enumerate(lines):
        ax.text(x, y + (n - 1) * 0.2 - i * 0.4, t, ha="center", va="center", fontsize=FS if i else FS + 0.5,
                fontweight="bold" if (i == 0 and bold_first) else "normal", color="#1a1a1a")
    B[key] = (x, y, w, h)


def _arrow(ax, a, b, kind="power", rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=14, connectionstyle=f"arc3,rad={rad}", shrinkA=0,
                                 shrinkB=0, **STYLE[kind]))


def _path(ax, pts, kind="enable"):
    """A routed line through `pts`, arrow head on the last segment."""
    st = dict(STYLE[kind])
    for a, b in zip(pts[:-2], pts[1:-1]):
        ax.add_line(Line2D([a[0], b[0]], [a[1], b[1]], color=st["color"], lw=st["lw"], ls=st["ls"]))
    _arrow(ax, pts[-2], pts[-1], kind)


def _badge(ax, x, y, n, status):
    ax.add_patch(Circle((x, y), 0.32, fc=STATUS_COL[status], ec="white", lw=1.2, zorder=5))
    ax.text(x, y, str(n), ha="center", va="center", fontsize=FS, color="white", fontweight="bold", zorder=6)


def draw(C, marks, out):
    """`marks`: {place: [(row number, status), ...]}; the places are the box keys below (con2, u17, 1v0, u50, u39, u24, u23,
    u25, r_u39, r_u24, r_u23, r_u25, u51, u22, u8)."""
    S = C.S

    def ma(rail):
        return f"{S['load_%s_ma' % rail]:.0f} mA"

    fig, ax = plt.subplots(figsize=(12.3, 5.6))
    ax.set_xlim(0, 26.8)
    ax.set_ylim(-0.4, 11.5)
    ax.axis("off")
    B = {}
    rail_fc = "#e3f1e8"
    y1, y3, y5 = 10.6, 6.0, 1.0
    # 12 V and the three bucks
    _box(ax, B, "con2", X_IN, y3, W_IN, 1.3, ["12 V input", "jack CON2"])
    for key, name, y in (("u17", "U17 buck", y1), ("u18", "U18 buck", y3), ("u19", "U19 buck", y5)):
        _box(ax, B, key, X_BUCK, y, W_BUCK, 1.1, [name])
        _arrow(ax, (X_IN + W_IN / 2, y3), (X_BUCK - W_BUCK / 2, y))
    _box(ax, B, "1v0", X_RAIL1, y1, 3.8, 1.2, ["1V0: VCCINT", "FPGA core, " + ma("1v0")], fc=rail_fc)
    _arrow(ax, (X_BUCK + W_BUCK / 2, y1), (X_RAIL1 - 1.9, y1))
    _box(ax, B, "3v8", X_RAIL1, y3, 1.6, 1.0, ["3V8"], fc=rail_fc)
    _arrow(ax, (X_BUCK + W_BUCK / 2, y3), (X_RAIL1 - 0.8, y3))
    _box(ax, B, "5v6", X_RAIL1, y5, 1.6, 1.0, ["5V6"], fc=rail_fc)
    _arrow(ax, (X_BUCK + W_BUCK / 2, y5), (X_RAIL1 - 0.8, y5))
    _box(ax, B, "u22", X_REG, y5, W_REG, 1.0, ["U22 regulator"])
    _arrow(ax, (X_RAIL1 + 0.8, y5), (X_REG - W_REG / 2, y5))
    _box(ax, B, "r_u22", X_RAIL2, y5, W_RAIL2, 1.0, ["5V: mixer, " + ma("5v")], fc=rail_fc, bold_first=False)
    _arrow(ax, (X_REG + W_REG / 2, y5), (X_RAIL2 - W_RAIL2 / 2, y5))
    # the regulators on 3V8, each with what drives its enable
    regs = (("u39", "U39 regulator", "enable on 3V8", 9.0, "3V0: ADC VDD", ma("3v0")),
            ("u24", "U24 regulator", "enable on 3V8", 7.4, "3V3A: IF amplifier", ma("3v3a")),
            ("u23", "U23 regulator", "enable: U50 reset", 5.4, "1V8: VCCAUX", ma("1v8")),
            ("u25", "U25 regulator", "enable: U51, U23 PG", 3.4, "3V3D: VCCO, clock", ma("3v3d")))
    for key, name, en, y, rail, cur in regs:
        _box(ax, B, key, X_REG, y, W_REG, 1.1, [name, en])
        _arrow(ax, (X_RAIL1 + 0.8, y3), (X_REG - W_REG / 2, y))
        _box(ax, B, "r_" + key, X_RAIL2, y, W_RAIL2, 1.1, [rail + ", " + cur], fc=rail_fc, bold_first=False)
        _arrow(ax, (X_REG + W_REG / 2, y), (X_RAIL2 - W_RAIL2 / 2, y))
    # U50 watches 1V0; its reset holds U23's enable (routed in the gap right of the regulators)
    _box(ax, B, "u50", X_REG, y1, W_REG, 1.1, ["U50 supervisor", "watches 1V0"], fc="#fdf2dc", ec=AMBER)
    _arrow(ax, (X_RAIL1 + 1.9, y1), (X_REG - W_REG / 2, y1), "enable")
    xr = X_REG + W_REG / 2 + 0.45
    _path(ax, [(X_REG + W_REG / 2, y1), (xr, y1), (xr, 6.4), (X_REG + 0.6, 6.4), (X_REG + 0.6, 5.4 + 0.55)])
    # U23 power good to U25's enable
    _path(ax, [(X_REG - 0.9, 5.4 - 0.55), (X_REG - 0.9, 3.4 + 0.55)])
    ax.text(X_REG - 0.75, 4.4, "PG", fontsize=FS - 1, color=AMBER, ha="left", va="center")
    # U51 watches 1V8; its reset holds U25's enable (routed under the regulators)
    _box(ax, B, "u51", X_ADC, 3.4, 3.8, 1.1, ["U51 supervisor", "watches 1V8"], fc="#fdf2dc", ec=AMBER)
    _arrow(ax, (X_RAIL2 + W_RAIL2 / 2, 5.4), (X_ADC - 0.4, 3.4 + 0.55), "enable")
    _path(ax, [(X_ADC, 3.4 - 0.55), (X_ADC, 2.35), (X_REG + 0.6, 2.35), (X_REG + 0.6, 3.4 - 0.55)])
    ax.text(X_RAIL2, 2.2, "U51 reset holds U25's enable", fontsize=FS - 1, color=AMBER, ha="center", va="top")
    # the ADC and the pins other rails drive
    _box(ax, B, "u8", X_ADC, 8.6, W_ADC, 2.2, ["ADC U8", "VDD from 3V0", f"pins limit VDD + {S['lim_pin_over_v']:.1f} V"], fc="#f9e5e3", ec=RED)
    xl = X_RAIL2 + W_RAIL2 / 2
    _arrow(ax, (xl, 9.0), (X_ADC - W_ADC / 2, 9.0))
    _arrow(ax, (xl, 7.4), (X_ADC - W_ADC / 2, 7.9), "pin")
    _arrow(ax, (xl, 3.65), (X_ADC - W_ADC / 2 + 0.3, 8.6 - 1.1), "pin")
    ax.text(X_ADC - W_ADC / 2 + 0.5, 7.15, "analog pins: from 3V3A\nclock, OE, SHDN: from 3V3D", fontsize=FS - 1, color=RED,
            ha="left", va="top", linespacing=1.3)
    # badges on the top edge of their box, from its right end leftwards
    for place, items in marks.items():
        x, y, w, h = B[place]
        for i, (n, st) in enumerate(items):
            _badge(ax, x + w / 2 - 0.3 - 0.72 * i, y + h / 2 + 0.15, n, st)
    hd = [Line2D([], [], color=NAVY, lw=2.0, label="power"), Line2D([], [], color=AMBER, lw=1.8, ls=(0, (6, 3)), label="enable, reset"),
          Line2D([], [], color=RED, lw=2.2, ls=(0, (1.2, 2.2)), label="pin driven from another rail")]
    hd += [Line2D([], [], marker="o", ls="", markersize=11, markerfacecolor=c, markeredgecolor="white", label=f"row of the bottom line: {s}")
           for s, c in STATUS_COL.items()]
    ax.legend(handles=hd, loc="lower center", bbox_to_anchor=(0.5, -0.1), ncol=4, fontsize=FS - 1, frameon=False)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out, dpi=170)
    plt.close(fig)
