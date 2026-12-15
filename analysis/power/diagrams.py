#!/usr/bin/env python3
"""Generate KiCad schematic crops and netlist-derived connection diagrams for `analysis/power/`.

Writes gitignored PNGs into `analysis/power/build/fig/`:
  1. KiCad schematic crops (`sch_*.png`) via `tools/pictures.py sch_crop`, red-boxing the exact
     regulators, dividers, and filter elements on `kicad/fmcw3.kicad_sch`.
  2. Netlist-derived power-tree / connection diagrams (`net_*.png`) built directly from
     `sim/survey.json` and the live `kicad/` netlist, showing upstream rail -> regulator (with
     divider values) -> rail net -> series ferrite beads / enable resistors -> load IC pins,
     color-coded by verdict status (Gap / Marginal / Meets).

Cached by schematic + survey hash so repeated runs are near-instant.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import pictures as PIC  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402

OUT_DIR = HERE / "build" / "fig"
CACHE_DIR = HERE / "build" / "sch_cache"
STAMP_FILE = OUT_DIR / ".diagrams.sha256"
SURVEY_JSON = HERE / "sim" / "survey.json"
ROOT_SCH = ROOT / "kicad" / "fmcw3.kicad_sch"

NAVY = "#012169"
BLUE = "#0b3d91"
SLATE = "#4a5568"
STATUS_BG = {"Gap": "#FDE8E8", "Marginal": "#FEF3C7", "Meets": "#E6F4EA", "Information": "#EDF2F7"}
STATUS_FG = {"Gap": "#B3261E", "Marginal": "#B45309", "Meets": "#1E7E34", "Information": "#334155"}

# KiCad schematic crops (each group sits on one KiCad sheet; margin captures surrounding dividers/caps)
SCH_CROPS: list[tuple[str, list[str], str, float]] = [
    ("sch_power_all.png", ["FB11", "U17", "U18", "U19", "U20", "U21", "U22", "U23", "U24", "U25"], "Power sheet: 12 V input, 3 bucks, and 6 board LDOs", 16.0),
    ("sch_ldos_headroom.png", ["U20", "U21", "U22", "U23", "U24", "U25", "R306", "R307"], "Power sheet: LDOs U20-U25 and feedback dividers", 18.0),
    ("sch_input_bucks.png", ["FB11", "U17", "L5", "R32", "R33", "U18", "L6", "U19", "L7", "U21"], "Power sheet: FB11, bucks U17-U19, and 10 V LDO U21", 16.0),
    ("sch_3v8_loads.png", ["U18", "U20", "U23", "U24", "U25", "U50"], "Power sheet: 3V8 buck U18 feeding LDOs and supervisors U50/U51", 18.0),
    ("sch_u22_u24.png", ["U19", "U22", "U24"], "Power sheet: 5V6/5V (U19->U22) and 3V3A (U24) regulators & dividers", 22.0),
    ("sch_u20_3v0.png", ["U20", "U18"], "Power sheet: fixed 3.0 V RF LDO U20 fed by 3V8", 18.0),
    ("sch_u23_u25.png", ["U23", "R45", "R46", "U25", "U50"], "Power sheet: 1V8 (U23), 3V3D (U25), and supervisors U50/U51", 20.0),
    ("sch_usb_3v3d.png", ["U33", "U32"], "USB sheet: FT2232H (U33), beads FB12/FB14, and EEPROM U32", 20.0),
]


def _box(ax, x: float, y: float, w: float, h: float, title: str, sub: str = "", *, fc="#EEF3FB", ec=BLUE, tc=NAVY, lw=1.4):
    patch = FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.015,rounding_size=0.02",
        facecolor=fc, edgecolor=ec, linewidth=lw, zorder=3,
    )
    ax.add_patch(patch)
    if sub:
        ax.text(x + w / 2, y + h * 0.64, title, ha="center", va="center", fontsize=8.8, fontweight="bold", color=tc, zorder=4)
        ax.text(x + w / 2, y + h * 0.30, sub, ha="center", va="center", fontsize=7.4, color="#333333", zorder=4)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=8.8, fontweight="bold", color=tc, zorder=4)


def _arrow(ax, x0: float, y0: float, x1: float, y1: float, color=SLATE):
    ax.annotate(
        "", xy=(x1, y1), xytext=(x0, y0),
        arrowprops=dict(arrowstyle="-|>", color=color, lw=1.2, shrinkA=1, shrinkB=1),
        zorder=2,
    )


def draw_power_tree(data: dict[str, Any], out_png: pathlib.Path) -> None:
    """Auto-drawn full 2-RX power-tree overview diagram (12V -> 3 bucks -> 7 LDOs)."""
    rails = data["rails"]
    fig, ax = plt.subplots(figsize=(11.2, 5.1))
    ax.set_xlim(-0.15, 10.15)
    ax.set_ylim(-0.22, 6.28)
    ax.axis("off")
    ax.set_title("2-RX Power Distribution Tree (from live kicad/ netlist, rated_bound range)", fontsize=10.5, fontweight="bold", color=NAVY, pad=8)

    # Column 1: 12V input
    r12 = rails["12V"]["cases"]["rated_bound"]
    _box(ax, 0.2, 2.55, 1.75, 1.1, "12V Input (FB11)", f"{r12['min']:.2f}..{r12['max']:.2f} V", fc="#E8EEF8", ec=NAVY, lw=1.6)

    # Column 2: 3 bucks + U21 direct
    col2 = [
        ("1V0", 4.95, "U17 Buck (L5)"),
        ("3V8", 3.25, "U18 Buck (L6)"),
        ("5V6", 1.55, "U19 Buck (L7)"),
        ("10V", 0.20, "U21 LDO (direct)"),
    ]
    for rname, y, lbl in col2:
        c = rails[rname]["cases"]["rated_bound"]
        div = rails[rname].get("divider")
        dtxt = f" | {div['r_top']}/{div['r_bot']}" if div else ""
        _box(ax, 2.7, y, 2.35, 0.92, f"{rname}: {lbl}", f"{c['min']:.3f}..{c['max']:.3f} V{dtxt}", fc="#F0F5FC", ec=BLUE)
        _arrow(ax, 1.97, 3.1, 2.68, y + 0.46)

    # Derive each rail's worst status dynamically from live pin + headroom evaluations (never hardcoded)
    sev_rank = {"Gap": 0, "Marginal": 1, "Meets": 2, "Information": 3}
    pins_by_rail: dict[str, list[str]] = {}
    for p in data["pins"].values():
        pins_by_rail.setdefault(p["rail"], []).append(p["status"])
    hr_by_rail = {h["rail"]: h["status"] for h in data["headroom"].values()}

    def _rail_status(rlist: tuple[str, ...]) -> str:
        sts = [s for r in rlist for s in pins_by_rail.get(r, [])]
        sts += [hr_by_rail[r] for r in rlist if r in hr_by_rail]
        return min(sts, key=lambda s: sev_rank.get(s, 99)) if sts else "Meets"

    # Column 3: downstream LDOs + direct load summary
    col3 = [
        ("1V0", ("1V0",), 5.20, "Loads: U30 VCCINT (P1), U50", 4.95 + 0.46),
        ("1V8", ("1V8",), 4.25, "U23 LDO -> U30 VCCAUX (P16), U51", 3.25 + 0.46),
        ("3V3A", ("3V3A",), 3.35, "U24 LDO -> U1 AVDD (P15), U45", 3.25 + 0.46),
        ("3V3D", ("3V3D",), 2.45, "U25 Fixed -> U30, U8 (I13), U6/Y2, U33", 3.25 + 0.46),
        ("3V0", ("3V0", "ADC_3V0"), 1.55, "U20/U39 Fixed -> RF (P17) & U8 ADC", 3.25 + 0.46),
        ("5V", ("5V",), 0.65, "U22 LDO -> U29 (P14), U14 (T3), U1", 1.55 + 0.46),
    ]
    for rname, rkeys, y, desc, y_src in col3:
        st = _rail_status(rkeys)
        c = rails[rname]["cases"]["rated_bound"]
        _box(ax, 5.85, y, 3.95, 0.72, f"{rname}: {c['min']:.3f}..{c['max']:.3f} V", desc, fc=STATUS_BG[st], ec=STATUS_FG[st], tc=STATUS_FG[st])
        _arrow(ax, 5.07, y_src, 5.83, y + 0.36, color=STATUS_FG[st])

    # U21 -> U7
    st10 = _rail_status(("10V",))
    _box(ax, 5.85, -0.02, 3.95, 0.54, f"10V Load: U7 TLV172 (Meets, U21 HR {hr_by_rail.get('10V', st10)})", fc=STATUS_BG[st10], ec=STATUS_FG[st10], tc=STATUS_FG[st10])
    _arrow(ax, 5.07, 0.66, 5.83, 0.25, color=STATUS_FG[st10])

    fig.savefig(out_png, dpi=170, bbox_inches="tight", pad_inches=0.14, facecolor="white")
    plt.close(fig)


def draw_pin_topology(data: dict[str, Any], pin_ids: list[str], title: str, out_png: pathlib.Path) -> None:
    """Auto-drawn netlist connection diagram for a group of supply-pin rows:
    Source regulator (with divider) -> Rail net -> Series bead/resistor (drop) -> Load IC pin (status).
    """
    pins_by_id = data["pins"]
    rails = data["rails"]
    selected = [pins_by_id[pid] for pid in pin_ids]
    n = len(selected)
    fig_h = max(3.4, 0.72 * n + 0.9)
    fig, ax = plt.subplots(figsize=(11.0, fig_h))
    ax.set_xlim(-0.1, 10.5)
    ax.set_ylim(-0.18, n + 0.45)
    ax.axis("off")
    ax.set_title(title, fontsize=10.2, fontweight="bold", color=NAVY, pad=6)

    # Group rails on the left column
    rail_order: list[str] = []
    rail_rows: dict[str, list[int]] = {}
    for idx, p in enumerate(selected):
        r = p["rail"]
        if r not in rail_rows:
            rail_order.append(r)
            rail_rows[r] = []
        rail_rows[r].append(n - 1 - idx)

    rail_anchors: dict[str, tuple[float, float]] = {}
    for r in rail_order:
        ys = rail_rows[r]
        y_bot = min(ys) + 0.06
        h = (max(ys) - min(ys)) + 0.72
        ri = rails[r]
        div = ri.get("divider")
        dtxt = f"{div['r_top']}/{div['r_bot']}" if div else ri["topology"].replace("_", " ")
        c = ri["cases"]["rated_bound"]
        _box(
            ax, 0.15, y_bot, 2.45, h,
            f"{ri['source']} -> {r}",
            f"{dtxt} | {c['min']:.3f}..{c['max']:.3f} V",
            fc="#EEF3FB", ec=NAVY, lw=1.5,
        )
        rail_anchors[r] = (2.62, y_bot + h / 2.0)

    # Middle column (series passives) & right column (load IC pins)
    for idx, p in enumerate(selected):
        y = n - 1 - idx + 0.12
        st = p["status"]
        sx, sy = rail_anchors[p["rail"]]

        series_parts = list(p["beads"]) + list(p["series_r"])
        if series_parts:
            s_lbl = " + ".join(series_parts)
            drop_txt = (
                f"-{p['total_drop_max_mv']:.1f} mV max"
                if p["total_drop_max_mv"] > 0
                else ("unmodeled (T3/P12)" if p.get("out_of_range") else "0 mV")
            )
            _box(ax, 3.45, y + 0.04, 2.05, 0.56, s_lbl, drop_txt, fc="#FFF8EB", ec="#B45309", tc="#92400E", lw=1.2)
            _arrow(ax, sx, sy, 3.43, y + 0.32, color=SLATE)
            _arrow(ax, 5.52, y + 0.32, 6.20, y + 0.32, color=STATUS_FG[st])
        else:
            ax.text(
                4.45, y + 0.46, f"direct ({p['net']})",
                ha="center", va="center", fontsize=7.5, color=SLATE, style="italic",
                bbox=dict(boxstyle="round,pad=0.14", fc="white", ec="none", alpha=0.88), zorder=3,
            )
            _arrow(ax, sx, sy, 6.20, y + 0.32, color=STATUS_FG[st])

        f_tag = f" [{p['finding']}]" if p["finding"] else ""
        _box(
            ax, 6.22, y, 4.02, 0.64,
            f"{p['ref']} {p['pin_group']}{f_tag}",
            f"Pin: {p['pin_min_v']:.3f}..{p['pin_max_v']:.3f} V | Lim: {p['rec_min_v']:.3g}..{p['rec_max_v']:.3g} V | {p['margin_mv']:+.0f} mV ({st})",
            fc=STATUS_BG[st], ec=STATUS_FG[st], tc=STATUS_FG[st], lw=1.4,
        )

    fig.savefig(out_png, dpi=170, bbox_inches="tight", pad_inches=0.14, facecolor="white")
    plt.close(fig)


def _current_stamp() -> str:
    h = hashlib.sha256()
    h.update(NL.schematic_hash().encode())
    h.update(SURVEY_JSON.read_bytes())
    h.update(pathlib.Path(__file__).read_bytes())
    return h.hexdigest()


def build_all(*, force: bool = False) -> list[pathlib.Path]:
    """Generate all KiCad crops and netlist connection diagrams into `build/fig/`."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = _current_stamp()
    expected = [
        *(OUT_DIR / fn for fn, _, _, _ in SCH_CROPS),
        OUT_DIR / "net_power_tree.png",
        OUT_DIR / "net_pins_12v_1v0_10v.png",
        OUT_DIR / "net_pins_3v8.png",
        OUT_DIR / "net_pins_5v6_5v_3v3a.png",
        OUT_DIR / "net_pins_3v0.png",
        OUT_DIR / "net_pins_1v8_3v3d_core.png",
        OUT_DIR / "net_pins_3v3d_usb_mem.png",
    ]
    if not force and STAMP_FILE.is_file() and STAMP_FILE.read_text().strip() == stamp and all(p.is_file() for p in expected):
        # Content hash matches (schematic + survey + diagrams unchanged); refresh mtime if survey.json/handover was touched
        newest_data = max(
            p.stat().st_mtime
            for p in (SURVEY_JSON, ROOT / "analysis" / "_shared" / "handover" / "power.yaml")
            if p.is_file()
        )
        for p in expected:
            if p.stat().st_mtime < newest_data:
                p.touch()
        return expected

    data = json.loads(SURVEY_JSON.read_text())

    # 1. KiCad schematic crops
    for fn, refs, title, margin in SCH_CROPS:
        PIC.sch_crop(ROOT_SCH, refs, OUT_DIR / fn, CACHE_DIR, margin=margin, title=title)

    # 2. Auto-drawn netlist-derived connection diagrams
    draw_power_tree(data, OUT_DIR / "net_power_tree.png")
    draw_pin_topology(
        data,
        ["pin_12v_u17_vin", "pin_12v_u18_vin", "pin_12v_u19_vin", "pin_12v_u21_in", "pin_10v_u7_vplus", "pin_1v0_u30_vccint", "pin_1v0_u50_sense"],
        "Netlist Connection Map: 12V, 10V & 1V0 Supply Paths",
        OUT_DIR / "net_pins_12v_1v0_10v.png",
    )
    draw_pin_topology(
        data,
        ["pin_3v8_u20_in", "pin_3v8_u39_in", "pin_3v8_u23_in", "pin_3v8_u24_in", "pin_3v8_u25_in", "pin_3v8_u50_vdd", "pin_3v8_u51_vdd"],
        "Netlist Connection Map: 3V8 Intermediate Supply Paths",
        OUT_DIR / "net_pins_3v8.png",
    )
    draw_pin_topology(
        data,
        ["pin_5v6_u22_in", "pin_5v_u29_vpos", "pin_5v_u14_vcc", "pin_5v_u1_vp", "pin_3v3a_u1_avdd", "pin_3v3a_u45_vplus", "pin_adc_3v0_u8_vdd"],
        "Netlist Connection Map: 5V6, 5V, 3V3A & ADC 3V0 Supply Paths",
        OUT_DIR / "net_pins_5v6_5v_3v3a.png",
    )
    draw_pin_topology(
        data,
        ["pin_3v0_u9_vcc", "pin_3v0_u13_vcc", "pin_3v0_u10_vcc", "pin_3v0_u11_vcc", "pin_3v0_u11_ven", "pin_3v0_u16_vcc", "pin_3v0_u16_ven"],
        "Netlist Connection Map: 3V0 RF Supply & Enable Paths (incl. FB* and R22/R23)",
        OUT_DIR / "net_pins_3v0.png",
    )
    draw_pin_topology(
        data,
        ["pin_1v8_u30_vccaux", "pin_1v8_u51_sense", "pin_3v3d_u30_vcco", "pin_3v3d_u8_ovdd", "pin_3v3d_u6_vdd", "pin_3v3d_y2_vcc"],
        "Netlist Connection Map: 1V8 & 3V3D Core Supply Paths",
        OUT_DIR / "net_pins_1v8_3v3d_core.png",
    )
    draw_pin_topology(
        data,
        ["pin_3v3d_u32_vcc", "pin_3v3d_u33_vccio", "pin_3v3d_u33_vregin", "pin_3v3d_u33_vphy_vpll", "pin_3v3d_u40_vcc"],
        "Netlist Connection Map: 3V3D USB, EEPROM & Flash Supply Paths",
        OUT_DIR / "net_pins_3v3d_usb_mem.png",
    )

    STAMP_FILE.write_text(stamp + "\n")
    return expected


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build KiCad schematic crops and netlist diagrams for analysis/power/.")
    ap.add_argument("--force", action="store_true", help="Rebuild all diagrams even if hash matches")
    args = ap.parse_args(argv)
    files = build_all(force=args.force)
    print(f"[power/diagrams] {len(files)} diagram(s) ready in {OUT_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
