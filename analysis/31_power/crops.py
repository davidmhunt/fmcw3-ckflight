"""KiCad schematic crops and the power-tree picture for the evidence cards of analysis 31 (cards.yaml): `build/crops/<name>.png`.

Each crop is the sheet of kicad/fmcw3.kicad_sch that holds the refdes, cropped around them with the parts boxed in red
(tools/pictures.sch_crop, kicad-cli sch export pdf; nothing under kicad/ is written). The power tree (`system.png`) is drawn from
sim/loads.json, sim/bucks.json, sim/regulators.json and sim/rail_voltage.json with the box helper of system.py, without the old
deck's numbered findings. Gitignored output; the cards name this script as the command that rebuilds them.

    ./run --native python3 analysis/31_power/crops.py [--only NAME]
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(HERE))

CROPS = {
    "jack": (["CON2", "FB11", "C64", "C70", "C71"], "Power sheet: the jack CON2, the bead FB11 and the jack capacitor C64"),
    "input_caps": (["C60", "C61", "C62", "C70", "C71", "C89"], "Power sheet: the 12 V capacitors behind FB11"),
    "bucks": (["U17", "U18", "U19"], "Power sheet: the bucks U17 (1V0), U18 (3V8), U19 (5V6)"),
    "u17": (["U17", "L5", "R32", "R33", "C73"], "Power sheet: U17 (1V0) with L5, the divider R32, R33 and the bootstrap capacitor C73"),
    "u18": (["U18", "L6", "R35", "C74"], "Power sheet: U18 (3V8) with L6, the divider R34, R35 and the bootstrap capacitor C74"),
    "u19": (["U19", "L7", "R36", "C75"], "Power sheet: U19 (5V6) with L7, the divider R36, R37 and the bootstrap capacitor C75"),
    "u22": (["U22", "C96", "C100"], "Power sheet: U22 (5V) with its divider R43, R44, C96 and the output capacitor C100"),
    "u23": (["U23", "R45", "R46", "C97"], "Power sheet: U23 (1V8) with its divider R45, R46 and C97"),
    "u24": (["U24", "C99"], "Power sheet: U24 (3V3A) with its divider R47, R48 and C99"),
    "u25": (["U25"], "Power sheet: U25 (3V3D, fixed 3.3 V)"),
    "u20": (["U20", "C93"], "Power sheet: U20 (3V0) with its output capacitor C93"),
    "u21": (["U21", "R306", "R307", "C309", "C95", "C98"], "Power sheet: U21 (10V) with its divider R306, R307, C309, C95 and C98"),
    "ldos": (["U20", "U21", "U22", "U23", "U24", "U25"], "Power sheet: the linear regulators U20 to U25"),
    "supervisors": (["U50", "U51", "R104", "R308"], "Power sheet: the supervisors U50, U51 and R104, R308 on the enables"),
    "leds": (["D1", "D3", "D7", "R24", "R25", "R27"], "Power sheet: the LEDs D1, D3, D7 and their resistors"),
    "u39": (["U39", "U8"], "ADC sheet: the LTC2292 U8 and its regulator U39"),
    "u14": (["U14"], "TX sheet: the PA U14"),
    "u30": (["U30"], "FPGA sheet: the FPGA U30"),
    "u29": (["U29"], "Mixer sheet: the mixer U29"),
    "u1": (["U1", "FB2"], "TX sheet: the PLL U1 with its supply ferrite FB2"),
    "u6": (["U6", "Y2"], "Clock sheet: the clock buffer U6 and the TCXO Y2"),
    "u7": (["U7", "U10"], "U7 (TLV172) and U10 (HMC431)"),
    "u45": (["U45"], "Opamp sheet: the IF amplifier U45"),
    "u9": (["U9", "U11"], "RX sheet: the gain block U9 and the LNA U11 (RX1)"),
    "u13": (["U13", "U16"], "RX sheet: the gain block U13 and the LNA U16 (RX2)"),
    "u33": (["U33", "U32"], "USB sheet: the FT2232H U33 and the EEPROM U32"),
    "u40": (["U40"], "FPGA sheet: the configuration flash U40"),
    "j2": (["J2"], "The 2x8 header J2"),
    "con1": (["CON1"], "The SD-card socket CON1"),
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="build one crop by name ('system' for the power tree)")
    a = ap.parse_args(argv)
    import pictures as pic
    out = HERE / "build" / "crops"
    out.mkdir(parents=True, exist_ok=True)
    cache = HERE / "build" / "geom" / "pdf_2rx"
    bad = 0
    # a reference run into a GND label by Ghostscript's text export ("GNDU51") counts as printed (as in analysis 32's crops.py)
    sg = pic.sch_geom()
    orig = sg.Project.printed
    sg.Project.printed = lambda self, ref, page: orig(self, ref, page) or re.search(
        rf"GND{re.escape(ref)}(?![0-9])", self.page_text()[page - 1]) is not None
    for name, (refs, title) in CROPS.items():
        if a.only and a.only != name:
            continue
        try:
            r = pic.sch_crop(REPO / "kicad" / "fmcw3.kicad_sch", refs, out / f"{name}.png", cache, title=title)
            print(f"{name}: {r['sheet']} page {r['pdf_page']} boxed {', '.join(r['refs'])}")
        except (KeyError, SystemExit) as exc:
            bad += 1
            print(f"{name}: FAILED {exc}")
    if not a.only or a.only == "system":
        bad += system_picture(out / "system.png")
    return 1 if bad else 0


def system_picture(path) -> int:
    """The power tree of the board: the jack and bead, the three bucks, the seven linear regulators under the buck that feeds
    them, each with its output voltage and its typical and maximum load, and the loads of each rail by refdes. Read from the
    stored model results; nothing is computed here."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import system as S
    sim = HERE / "sim"
    ld = json.loads((sim / "loads.json").read_text())["rails"]
    rg = json.loads((sim / "regulators.json").read_text())
    rv = json.loads((sim / "rail_voltage.json").read_text())
    bk = json.loads((sim / "bucks.json").read_text())
    bud = json.loads((sim / "loads.json").read_text())["budget"]["with_floor"]
    regs = rg["regulators"]
    fs = S.FS + 1
    fig, ax = plt.subplots(figsize=(9.6, 7.2))
    ax.set_xlim(0, 100)
    ax.set_ylim(-26, 78)
    ax.axis("off")
    S._box(ax, 0.5, 38, 21, 22, ["CON2 jack, FB11 bead", "12 V rail, %.1f to %.1f V" % (bk["vin_v"]["min"], bk["vin_v"]["max"]),
                                 "%.2f A typical" % (bud["typ"]["i12_mA"] / 1000),
                                 "%.2f A at %.1f V, worst" % (bud["max"]["i12_at_min_supply_mA"] / 1000, bk["vin_v"]["min"]),
                                 "(PA at its floor current)"], fs=fs - 1.5)
    tops = {"U17": 72, "U18": 56, "U19": 40}
    y_mid = {}
    for u, r in (("U17", "1V0"), ("U18", "3V8"), ("U19", "5V6")):
        y = tops[u]
        vo = bk["rails"][r]["vout_v"]["typ"]
        S._box(ax, 26, y - 13, 22, 13, ["%s buck, %s" % (u, r), "%.2f V out" % vo,
                                          "%.0f mA typ" % (ld[r]["dc_typ_a"] * 1000), "%.0f mA max" % (ld[r]["dc_max_with_floor_a"] * 1000)],
               fs=fs)
        y_mid[u] = y - 6
        ax.annotate("", xy=(26, y - 6), xytext=(21.6, 49), arrowprops=dict(arrowstyle="-|>", color=S.NAVY, lw=1.4))
    d = regs["U21"]
    S._box(ax, 26, 11, 22, 13, ["U21 regulator, 10V", "%.1f V out" % d["vout_v"]["typ"],
                                 "%.1f mA typ" % (d["load_check"]["typ_a"] * 1000), "%.1f mA max" % (d["load_check"]["max_a"] * 1000)], fs=fs)
    ax.annotate("", xy=(26, 18), xytext=(21.6, 40), arrowprops=dict(arrowstyle="-|>", color=S.NAVY, lw=1.4))
    tops_r = {"U20": 76, "U39": 64.5, "U23": 53, "U24": 41.5, "U25": 30, "U22": 18.5}
    ys = {}
    for u, y in tops_r.items():
        d = regs[u]
        rail = d["out_net"].strip("/").split("/")[-1]
        lc = d["load_check"]
        S._box(ax, 62, y - 10, 36, 10, ["%s, %s: %.2f V" % (u, rail, d["vout_v"]["typ"]), "%.0f mA typ, %.0f mA max" % (lc["typ_a"] * 1000, lc["max_a"] * 1000)],
               fs=fs)
        ys[u] = y - 5
    for u, d in regs.items():
        if u == "U21":
            continue
        s = {"3V8": "U18", "5V6": "U19"}[d["in_rail"]]
        ax.annotate("", xy=(62, ys[u]), xytext=(48, y_mid[s]), arrowprops=dict(arrowstyle="-|>", color="#9aa3b2", lw=1.0))
    feeds = {}
    for r in rv["rows"]:
        feeds.setdefault(r["rail"], []).append(r["ref"])
    ax.text(1, -3, "Loads of each rail", fontsize=fs + 1, fontweight="bold", color=S.NAVY, va="top")
    yy = -8
    for i, key in enumerate(("3V0", "ADC 3V0", "1V8", "3V3A", "3V3D", "5V", "1V0", "10V")):
        names = list(dict.fromkeys(feeds.get(key, [])))
        if names:
            x0, y0 = (1, yy) if i < 4 else (52, yy)
            ax.text(x0, y0, "%s: %s%s" % (key, ", ".join(names[:5]), " +%d" % (len(names) - 5) if len(names) > 5 else ""), fontsize=fs, va="top")
            yy = yy - 4.6 if i != 3 else -8
    S.save(fig, path)
    print("system: the power tree drawn from sim/loads.json, bucks.json, regulators.json, rail_voltage.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
