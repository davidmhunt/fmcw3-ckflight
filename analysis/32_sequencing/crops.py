"""KiCad schematic crops for the evidence cards of analysis 32 (cards.yaml): `build/crops/<name>.png`, one per group of parts.

Each crop is the sheet of kicad/fmcw3.kicad_sch that holds the refdes, cropped around them with the parts boxed in red
(tools/pictures.sch_crop, kicad-cli sch export pdf; nothing under kicad/ is written). Gitignored output; the cards name this
script as the command that rebuilds them.

    ./run --native python3 analysis/32_sequencing/crops.py [--only NAME]
"""
import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "tools"))

CROPS = {
    "u23_divider": (["U23", "R45", "R46", "C97"], "Power sheet: U23 (1V8), its divider R45, R46 and its bypass capacitor C97"),
    "ldo_trio": (["U22", "U23", "U24", "C96", "C97", "C99"], "Power sheet: U22, U23, U24 with their bypass capacitors C96, C97, C99"),
    "u50_enable": (["U50", "R308"], "Power sheet: U50 (1V0 supervisor) and R308, the pull-up on U23 EN"),
    "u51_enable": (["U51"], "Power sheet: U51 (1V8 supervisor)"),
    "u25": (["U25"], "Power sheet: U25 (3V3D, fixed output)"),
    "adc": (["U8", "U39"], "ADC sheet: the LTC2292 U8 and its supply regulator U39"),
    "usb": (["U33"], "USB sheet: U33 (the divider R82, R83 from VBUS feeds BCBUS7)"),
    "u21": (["U21", "C95", "R306", "R307", "C309"], "Power sheet: U21 (10V) with its soft-start and divider parts"),
    "u14": (["U14"], "TX sheet: the PA U14"),
    "u29": (["U29"], "Mixer sheet: U29"),
    "u1": (["U1"], "Clock sheet: the PLL U1"),
    "u6": (["U6", "Y2"], "Clock sheet: U6 and Y2"),
    "u7": (["U7", "U10"], "U7 (TLV172) and U10 (HMC431)"),
    "power_misc": (["D1", "D3", "D7", "R24", "R25", "R27"], "Power sheet: the LEDs D1, D3, D7 and their resistors"),
    "flash": (["U40"], "FPGA sheet: the configuration flash U40"),
    "u45": (["U45"], "Opamp sheet: U45"),
    "mixer_if": (["R51", "R52", "R53", "R54"], "Mixer sheet: the IF pull-ups R51 to R54"),
    "fpga_u30": (["U30"], "FPGA sheet: U30"),
    "bucks": (["U17", "U18", "U19"], "Power sheet: the bucks U17 (1V0), U18 (3V8), U19 (5V6)"),
    "u20": (["U20"], "Power sheet: U20 (3V0 RF)"),
    "u17_u50": (["U17", "U50"], "Power sheet: U17 (1V0) and its supervisor U50"),
    "tx_u1_fb2": (["U1", "FB2"], "TX sheet: the ADF4158 U1 and the ferrite FB2"),
    "clock_u6_r16": (["U6", "R16", "Y2"], "Clock sheet: U6 and Y2, with R16 into U1 REFIN"),
    "fpga_r130": (["R130"], "FPGA sheet: R130, from the FPGA pin into U1 CLK"),
}
# side by side in one picture (one sheet per crop): name -> the crops it joins
COMPOSITES = {"pll_pins": ["tx_u1_fb2", "clock_u6_r16"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="build one crop by name")
    a = ap.parse_args(argv)
    import pictures as pic
    out = HERE / "build" / "crops"
    out.mkdir(parents=True, exist_ok=True)
    cache = HERE / "build" / "geom" / "pdf_2rx"
    bad = 0
    # Ghostscript's text export runs the GND label beside U51 into its reference ("GNDU51"), which the printed-check of
    # sch_geom refuses; a reference run into a GND label counts as printed here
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
    from PIL import Image
    for name, parts in COMPOSITES.items():
        if a.only and a.only not in (name, *parts):
            continue
        ims = [Image.open(out / f"{x}.png").convert("RGB") for x in parts]
        h = max(i.height for i in ims)
        canvas = Image.new("RGB", (sum(i.width for i in ims), h), "white")
        x = 0
        for i in ims:
            canvas.paste(i, (x, 0))
            x += i.width
        canvas.save(out / f"{name}.png")
        print(f"{name}: {' + '.join(parts)}")
    if not a.only or a.only == "system":
        bad += system_picture(out / "system.png")
    return 1 if bad else 0


def system_picture(path) -> int:
    """The enable chain as built, drawn by deck_system.py from the netlist export's loads (sim/facts.json load_*_ma), without
    the old deck's row badges: build/crops/system.png."""
    import json
    import types
    sys.path.insert(0, str(HERE))
    import deck_system
    F = json.loads((HERE / "sim" / "facts.json").read_text())
    C = types.SimpleNamespace(S={k: v["value"] for k, v in F.items() if k.startswith(("load_", "lim_"))})
    deck_system.draw(C, {}, path)
    print("system: enable chain drawn from sim/facts.json loads")
    return 0


if __name__ == "__main__":
    sys.exit(main())
