#!/usr/bin/env python3
"""par-16 step 6: apply parts/adc2rx_changes.csv to the 2-RX schematic sheets (kicad/) by text edit.

Sheets written: adc (U8 AD9238, U39 RT9013-30, straps, series arrays, VCM dividers, clamps,
reference and supply capacitors), clock (R15 68 ohm), fpga (new nets DA0 to DA11 on U30 and the
adc sheet symbol), and the project symbol library libs/fmcw3.lib and .dcm (AD9238, RT9013).

The edit is text-level, in KiCad's own layout, and writes only after
`./run --native tools/kicad_ipc.py status` prints `closed`. It refuses to run twice (U8 is
already the AD9238). Run it from the repository root:

    python3 analysis/20_adc_2rx_apply/apply_adc.py [--dry-run]

Geometry notes: the AD9238 symbol keeps the old U8's body and pin-tip grid (left tips at x 138.43,
right 195.58, top y 64.77, bottom y 160.02), so the wires that already reach those tips keep
carrying their nets. Everything that moves is listed in `adc_edits()`.
"""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sch_text import (Edits, N, P, Q, effects, fmt, hlabel, junction, kid, kids, label, noconnect,  # noqa: E402
                      parse, prop, ref_of, uid, wire, xform)

ROOT = Path(__file__).resolve().parents[2]
KI = ROOT / "kicad"
PATH = ("/25ababa6-1178-4b22-9ad6-058222120a27/00000000-0000-0000-0000-000059395d6a/"
        "00000000-0000-0000-0000-0000583e250d")
U8C = (167.64, 109.22)          # U8 symbol origin, unchanged
UNI = "UNI-ROYAL(Uniroyal Elec)"
SEC = "Samsung Electro-Mechanics"
DS9238 = "https://www.analog.com/media/en/technical-documentation/data-sheets/AD9238.pdf"
DS9013 = ("https://www.richtek.com/Products/Linear%20Regulators/Single%20Output%20Linear%20Regulator/"
          "RT9013?sc_lang=en")


# ------------------------------------------------------------------ AD9238 pin table (Table 6, p.9)
def ad9238_pins():
    """(num, name, type, side, sheet_x, sheet_y) on the old U8 grid."""
    pins = []
    left = [(72.39, 63, "CLK_A", "input"), (74.93, 18, "CLK_B", "input"),
            (77.47, 61, "MUX_SELECT", "input"), (82.55, 2, "VIN+_A", "input"),
            (85.09, 3, "VIN-_A", "input"), (88.9, 14, "VIN-_B", "input"), (91.44, 15, "VIN+_B", "input"),
            (96.52, 6, "REFT_A", "passive"), (104.14, 7, "REFB_A", "passive"),
            (109.22, 11, "REFT_B", "passive"), (116.84, 10, "REFB_B", "passive"),
            (119.38, 19, "DCS", "input"), (121.92, 8, "VREF", "bidirectional"),
            (124.46, 9, "SENSE", "input"), (127.0, 62, "SHARED_REF", "input"),
            (129.54, 20, "DFS", "input"), (132.08, 59, "OEB_A", "input"), (134.62, 22, "OEB_B", "input"),
            (138.43, 60, "PDWN_A", "input"), (140.97, 21, "PDWN_B", "input"),
            (144.78, 23, "DNC", "no_connect"), (147.32, 24, "DNC", "no_connect"),
            (149.86, 42, "DNC", "no_connect"), (152.4, 43, "DNC", "no_connect")]
    for y, n, nm, t in left:
        pins.append((n, nm, t, "L", 138.43, y))
    pa = [44, 45, 46, 47, 48, 49, 50, 51, 54, 55, 56, 57]
    pb = [25, 26, 27, 30, 31, 32, 33, 34, 35, 36, 37, 38]
    for i in range(12):
        pins.append((pa[i], f"D{i}_A", "output", "R", 195.58, round(72.39 + 2.54 * i, 2)))
    pins.append((58, "OTR_A", "output", "R", 195.58, 102.87))
    for i in range(12):
        pins.append((pb[i], f"D{i}_B", "output", "R", 195.58, round(106.68 + 2.54 * i, 2)))
    pins.append((39, "OTR_B", "output", "R", 195.58, 137.16))
    for x, n, nm in [(160.02, 5, "AVDD"), (162.56, 12, "AVDD"), (165.1, 17, "AVDD"), (167.64, 64, "AVDD"),
                     (170.18, 29, "DRVDD"), (172.72, 41, "DRVDD"), (175.26, 52, "DRVDD")]:
        pins.append((n, nm, "power_in", "T", x, 64.77))
    for x, n, nm in [(161.29, 1, "AGND"), (163.83, 4, "AGND"), (166.37, 13, "AGND"), (168.91, 16, "AGND"),
                     (171.45, 28, "DRGND"), (173.99, 40, "DRGND"), (176.53, 53, "DRGND")]:
        pins.append((n, nm, "power_in", "B", x, 160.02))
    assert sorted(p[0] for p in pins) == list(range(1, 65))
    return pins


def lib_pin(num, name, typ, side, sx, sy):
    lx, ly = round(sx - U8C[0], 2), round(U8C[1] - sy, 2)
    rot = {"L": 0, "R": 180, "T": 270, "B": 90}[side]
    return ["pin", typ, "line", ["at", N(lx), N(ly), rot], ["length", "5.08"],
            ["name", Q(name), effects(1.27)], ["number", Q(str(num)), effects(1.27)]]


def ad9238_lib():
    pins = ad9238_pins()
    return ["symbol", Q("fmcw3:AD9238"), ["pin_names", ["offset", "1.016"]],
            ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"],
            ["in_pos_files", "yes"], ["duplicate_pin_numbers_are_jumpers", "no"],
            P("Reference", "U", (0, 46.99), 1.524), P("Value", "AD9238", (0, 0), 1.524),
            P("Footprint", "Package_QFP:LQFP-64_7x7mm_P0.4mm", (0, -54.61), 1.524, hide=True),
            P("Datasheet", DS9238, (0, -57.15), 1.524, hide=True),
            P("Description", "Dual 12-bit 20/40/65 MSPS 3 V ADC, 64-lead LQFP 7x7 mm (ST-64-1)", (0, 0), hide=True),
            ["symbol", Q("AD9238_0_1"),
             ["rectangle", ["start", "-24.13", "39.37"], ["end", "22.86", "-45.72"],
              ["stroke", ["width", 0], ["type", "solid"]], ["fill", ["type", "background"]]]],
            ["symbol", Q("AD9238_1_1")] + [lib_pin(*p) for p in sorted(pins, key=lambda p: p[0])],
            ["embedded_fonts", "no"]]


def rt9013_lib():
    def pin(typ, at, name, num):
        return ["pin", typ, "line", ["at", *[N(v) for v in at[:2]], at[2]], ["length", "5.08"],
                ["name", Q(name), effects(1.27)], ["number", Q(num), effects(1.27)]]
    return ["symbol", Q("fmcw3:RT9013"), ["pin_names", ["offset", "1.016"]],
            ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"],
            P("Reference", "U", (5.08, -5.08), 1.524), P("Value", "RT9013", (2.54, 5.08), 1.524),
            P("Footprint", "", (0, 1.27), 1.524), P("Datasheet", "", (0, 1.27), 1.524),
            P("Description", "", (0, 0), hide=True),
            P("ki_fp_filters", "SOT-23-5", (0, 0), hide=True),
            ["symbol", Q("RT9013_0_1"),
             ["rectangle", ["start", "-7.62", "3.81"], ["end", "7.62", "-3.81"],
              ["stroke", ["width", 0], ["type", "default"]], ["fill", ["type", "none"]]]],
            ["symbol", Q("RT9013_1_1"),
             pin("power_in", (-12.7, 1.27, 0), "VIN", "1"),
             pin("input", (-12.7, -1.27, 0), "EN", "3"),
             pin("power_in", (0, -8.89, 90), "GND", "2"),
             pin("no_connect", (12.7, -1.27, 180), "NC", "4"),
             pin("power_out", (12.7, 1.27, 180), "VOUT", "5")],
            ["embedded_fonts", "no"]]


def to_w(n):
    """Parsed node -> writer structure."""
    out = []
    for x in n:
        if isinstance(x, list):
            out.append(to_w(x))
        else:
            out.append(Q(str(x)) if getattr(x, "quoted", False) else str(x))
    return out


# ------------------------------------------------------------------ instances
class Gen:
    def __init__(self, pwr_start):
        self.pwr = pwr_start

    def next_pwr(self):
        self.pwr += 1
        return f"#PWR{self.pwr:04d}"

    @staticmethod
    def inst(ref):
        return ["instances", ["project", Q("fmcw3"), ["path", Q(PATH), ["reference", Q(ref)], ["unit", 1]]]]

    def sym(self, lib_id, at, rot, ref, value, fp, fields, pins, key, ref_at, ref_rot, val_at, val_rot,
            fp_at=None, ref_just=None, val_just=None, mirror=None, desc="", datasheet=""):
        s = ["symbol", ["lib_id", Q(lib_id)], ["at", N(at[0]), N(at[1]), rot]]
        if mirror:
            s.append(["mirror", mirror])
        s += [["unit", 1], ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"],
              ["uuid", Q(uid(key))],
              P("Reference", ref, ref_at, 1.27, justify=ref_just, rot=ref_rot),
              P("Value", value, val_at, 1.27, justify=val_just, rot=val_rot),
              P("Footprint", fp, fp_at or at, 0.762, hide=True, rot=val_rot),
              P("Datasheet", datasheet, at, 0.762, hide=True), P("Description", desc, at, 1.27, hide=True)]
        for k, v in fields:
            s.append(P(k, v, at, 1.27, hide=True))
        for p in pins:
            s.append(["pin", Q(str(p)), ["uuid", Q(uid(f"{key}/pin{p}"))]])
        s.append(self.inst(ref))
        return s

    def gnd(self, at, rot, key):
        ref = self.next_pwr()
        if rot == 270:
            rat, vat = (at[0] - 6.35, at[1]), (at[0] - 3.81, at[1])
        else:
            rat, vat = (at[0], at[1] - 6.35), (at[0], at[1] + 3.81)
        s = ["symbol", ["lib_id", Q("fmcw3-rescue:GND")], ["at", N(at[0]), N(at[1]), rot],
             ["unit", 1], ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"],
             ["uuid", Q(uid(key))],
             P("Reference", ref, rat, 1.27, hide=True), P("Value", "GND", vat, 1.27),
             P("Footprint", "", at, 1.524), P("Datasheet", "", at, 1.524), P("Description", "", at, 1.27),
             ["pin", Q("1"), ["uuid", Q(uid(key + "/pin1"))]], self.inst(ref)]
        return s


RES = dict(fp="Footprints:SMD_0402")


def res_fields(mpn, lcsc, mfr=UNI):
    return [("MPN", mpn), ("Manufacturer", mfr), ("LCSC", lcsc)]


F_1K = res_fields("0402WGF1001TCE", "C11702")
F_22 = res_fields("0402WGF220JTCE", "C25092")
F_680 = res_fields("0402WGF6800TCE", "C25130")
F_RN = res_fields("4D02WGJ0220TCE", "C25499")
F_BAT = [("MPN", "BAT54C,215"), ("Manufacturer", "Nexperia"), ("LCSC", "C37704")]
F_C100N0402 = [("MPN", "CL05B104KO5NNNC"), ("Manufacturer", SEC), ("DigiKey PN", "1276-1001-1-ND"),
               ("LCSC", "C1525")]
F_C10U0402 = [("MPN", "CL05A106MQ5NUNC"), ("Manufacturer", SEC), ("LCSC", "C15525")]

# Field edits on existing parts: value and fields; "DigiKey PN" None removes the property.
CHANGED = {
    "C217": ("100n", [("MPN", "CC0603KRX7R9BB104"), ("Manufacturer", "YAGEO"), ("DigiKey PN", None), ("LCSC", "C14663")]),
    "C218": ("100n", [("MPN", "CC0603KRX7R9BB104"), ("Manufacturer", "YAGEO"), ("DigiKey PN", None), ("LCSC", "C14663")]),
    "C19": ("100n", [("MPN", "CC0603KRX7R9BB104"), ("Manufacturer", "YAGEO"), ("DigiKey PN", None), ("LCSC", "C14663")]),
    "C20": ("100n", [("MPN", "CC0603KRX7R9BB104"), ("Manufacturer", "YAGEO"), ("DigiKey PN", None), ("LCSC", "C14663")]),
    "C220": ("10u", [("MPN", "CL10A106KP8NNNC"), ("Manufacturer", SEC), ("DigiKey PN", None), ("LCSC", "C19702")]),
    "C22": ("10u", [("MPN", "CL10A106KP8NNNC"), ("Manufacturer", SEC), ("DigiKey PN", None), ("LCSC", "C19702")]),
    "C222": ("10u", [("MPN", "CL10A106KP8NNNC"), ("Manufacturer", SEC), ("DigiKey PN", None), ("LCSC", "C19702")]),
}


def set_fields(ed, sym, value, fields, hide_names=()):
    """Edit Value and the part fields of an existing symbol node; fields named in hide_names
    come out hidden (the old property is replaced by a hidden one)."""
    if value is not None:
        p = prop(sym, "Value")
        ed.replace(p[2].start, p[2].end, '"' + value + '"')
    last = kids(sym, "property")[-1]
    add = []
    for k, v in fields:
        p = prop(sym, k)
        if k in hide_names and p:
            ed.delete(p)
            p = None
        if v is None:
            if p:
                ed.delete(p)
        elif p:
            ed.replace(p[2].start, p[2].end, '"' + v.replace('"', '\\"') + '"')
        else:
            at = kid(sym, "at")
            add.append(P(k, v, (float(at[1]), float(at[2])), 1.27, hide=True))
    if add:
        ed.insert(last.end, "".join("\n" + fmt(a, 2) for a in add))


# ------------------------------------------------------------------ adc sheet
def adc_edits(text, root, g):
    ed = Edits(text)
    syms = {ref_of(s): s for s in kids(root, "symbol")}
    wires = {}
    for w in kids(root, "wire"):
        xy = kids(kid(w, "pts"), "xy")
        a, b = (float(xy[0][1]), float(xy[0][2])), (float(xy[1][1]), float(xy[1][2]))
        wires[frozenset([a, b])] = w
    removed_wires = set()

    def dw(a, b):
        k = frozenset([a, b])
        assert k in wires, ("no wire", a, b)
        ed.delete(wires[k])
        removed_wires.add(k)

    def pt(n):
        a = kid(n, "at")
        return (float(a[1]), float(a[2]))

    # -- 1. delete what the LTC2292 and its straps used
    for r in ("R21", "R91", "R92", "R93", "R20"):
        ed.delete(syms[r])
    for s in kids(root, "symbol"):
        if ref_of(s) == "#PWR071":          # GND under R92
            ed.delete(s)
    for a, b in [((128.27, 74.93), (128.27, 77.47)), ((128.27, 77.47), (129.54, 77.47)),
                 ((138.43, 77.47), (137.16, 77.47)),                              # R21 and its wires
                 ((88.9, 121.92), (138.43, 121.92)), ((88.9, 111.76), (88.9, 114.3)),
                 ((88.9, 124.46), (88.9, 121.92)), ((88.9, 132.08), (88.9, 133.35)),   # R91, R92 and the MODE net
                 ((130.81, 127.0), (138.43, 127.0)), ((123.19, 127.0), (120.65, 127.0)),   # R20
                 ((137.16, 124.46), (138.43, 124.46)), ((129.54, 124.46), (120.65, 124.46)),  # R93
                 # second REF pin jogs of the LTC2292 (REFHA, REFLA, REFLB, REFHB had two pins each)
                 ((138.43, 99.06), (137.16, 99.06)), ((137.16, 99.06), (137.16, 96.52)),
                 ((138.43, 101.6), (135.89, 101.6)), ((135.89, 101.6), (135.89, 104.14)),
                 ((138.43, 111.76), (137.16, 111.76)), ((137.16, 111.76), (137.16, 109.22)),
                 ((138.43, 114.3), (135.89, 114.3)), ((135.89, 114.3), (135.89, 116.84)),
                 # output stubs to the old D and OF labels
                 ] + [((195.58, y), (200.66, y)) for y in
                      (72.39, 74.93, 77.47, 80.01, 82.55, 85.09, 87.63, 90.17, 92.71, 95.25, 97.79, 100.33, 102.87)] \
            + [((195.58, 137.16), (198.12, 137.16)),
               # VCM: U8 no longer drives it; the dividers do
               ((208.28, 143.51), (195.58, 143.51)), ((208.28, 121.92), (208.28, 143.51)),
               ((208.28, 121.92), (226.06, 121.92)), ((195.58, 146.05), (215.9, 146.05)),
               ((215.9, 146.05), (215.9, 142.24)), ((215.9, 142.24), (224.79, 142.24))]:
        dw(a, b)

    for l in kids(root, "label"):
        if l[1] == "3V0" and pt(l) in ((88.9, 111.76), (120.65, 124.46), (120.65, 127.0)):
            ed.delete(l)
    for l in kids(root, "hierarchical_label"):
        if l[1] in {f"D{i}" for i in range(12)} | {"OFA", "OFB", "OVDD"}:
            ed.delete(l)
    for n in kids(root, "no_connect"):
        x, y = pt(n)
        if x == 195.58 and 106.0 < y < 135.0:
            ed.delete(n)

    # -- 2. the symbol library: AD9238, RT9013, R_Pack04, BAT54C in place of LTC229X and LP5907
    libs = kid(root, "lib_symbols")
    for s in kids(libs, "symbol"):
        if s[1] in ("fmcw3:LTC229X", "fmcw3:LP5907"):
            ed.delete(s)
    other = parse((ROOT / "kicad-1rx" / "adc.kicad_sch").read_text())
    dd = [s for s in kids(kid(other, "lib_symbols"), "symbol") if s[1] == "Device:D_Dual_CommonCathode_AAK"][0]
    dev = (Path("/usr/share/kicad/symbols/Device.kicad_sym")).read_text()
    i = dev.index('(symbol "R_Pack04"')
    j = dev.index('\n  (symbol "', i + 10)
    rp = parse(dev[i:j].rstrip() + "\n")
    rp = to_w(rp)
    rp[1] = Q("Device:R_Pack04")
    lib_ins = "".join(fmt(s, 2) + "\n" for s in (ad9238_lib(), rt9013_lib(), rp, to_w(dd)))
    ed.insert(libs.end - 2, lib_ins)

    # -- 3. U8 and U39 in place (UUIDs kept)
    u8 = syms["U8"]
    lid = kid(u8, "lib_id")[1]
    ed.replace(lid.start, lid.end, '"fmcw3:AD9238"')
    set_fields(ed, u8, "AD9238", [("Footprint", "Package_QFP:LQFP-64_7x7mm_P0.4mm"), ("Datasheet", DS9238),
                                  ("Description", "Dual 12-bit 20/40/65 MSPS 3 V ADC, 64-lead LQFP 7x7 mm (ST-64-1)"),
                                  ("MPN", "AD9238BSTZ-65"), ("Manufacturer", "Analog Devices"),
                                  ("DigiKey PN", "505-AD9238BSTZ-65-ND"), ("LCSC", "C514277")],
               hide_names=("Description",))
    for p in kids(u8, "pin"):
        if p[1] == "65":
            ed.delete(p)
    u39 = syms["U39"]
    lid = kid(u39, "lib_id")[1]
    ed.replace(lid.start, lid.end, '"fmcw3:RT9013"')
    set_fields(ed, u39, "RT9013-30", [("Datasheet", DS9013), ("MPN", "RT9013-30GB(Z00)"),
                                      ("Manufacturer", "Richtek Technology"), ("DigiKey PN", None),
                                      ("LCSC", "C130823")], hide_names=("Datasheet",))
    last_pin = kids(u39, "pin")[-1]
    ed.insert(last_pin.end, "\n" + fmt(["pin", Q("4"), ["uuid", Q(uid("U39/pin4"))]], 3))

    # existing parts whose value and part fields change
    for r, (val, fields) in CHANGED.items():
        set_fields(ed, syms[r], val, fields)

    # -- 4. new items
    new = []
    keep_new_wires = []

    def W(a, b):
        keep_new_wires.append((a, b))
        new.append(wire(a, b, f"w{len(new)}/{a}/{b}"))

    exist_j = {pt(j) for j in kids(root, "junction")}

    def J(p):
        if p not in exist_j:
            new.append(junction(p, f"j/{p}"))

    def L(name, at, rot, tag=""):
        new.append(label(name, at, rot, f"l/{name}/{at}/{tag}"))

    # left-hand straps on U8
    for y in (77.47, 119.38, 129.54):                       # MUX_SELECT, DCS, DFS on 3V0
        W((138.43, y), (135.89, y))
        L("3V0", (135.89, y), 180)
    W((138.43, 124.46), (133.35, 124.46))                    # SENSE and SHARED_REF on GND
    W((138.43, 127.0), (133.35, 127.0))
    W((133.35, 124.46), (133.35, 127.0))
    new.append(g.gnd((133.35, 127.0), 270, "gnd/strap"))
    J((133.35, 127.0))
    # VREF net with C310, C311
    W((138.43, 121.92), (118.11, 121.92))
    L("VREF", (130.81, 121.92), 0)
    J((125.73, 121.92))
    for ref, xc, flds, val in (("C310", 125.73, F_C100N0402, "100n"), ("C311", 118.11, F_C10U0402, "10u")):
        new.append(g.sym("fmcw3-rescue:C", (xc, 125.73), 0, ref, val, "Footprints:SMD_0402", flds, [1, 2], ref,
                         (xc + 0.635, 123.19), 0, (xc + 0.635, 128.27), 0, ref_just="left", val_just="left"))
        W((xc, 129.54), (xc, 130.81))
        new.append(g.gnd((xc, 130.81), 0, f"gnd/{ref}"))
    # input labels (the nets carry the old long wires) for the F4e clamp diodes
    for nm, y in (("VIN+_A", 82.55), ("VIN-_A", 85.09), ("VIN-_B", 88.9), ("VIN+_B", 91.44)):
        L(nm, (130.0, y), 0, "u8")

    # DRVDD: third pin, longer bus, two more decoupling capacitors
    W((175.26, 64.77), (175.26, 46.99))
    J((175.26, 46.99))
    W((193.04, 46.99), (208.28, 46.99))
    new.append(hlabel("OVDD", "input", (208.28, 46.99), "hl/OVDD"))
    for ref, xc, flds, val in (("C312", 198.12, F_C100N0402, "100n"), ("C313", 203.2, F_C10U0402, "10u")):
        J((xc, 46.99))
        new.append(g.sym("fmcw3-rescue:C", (xc, 50.8), 0, ref, val, "Footprints:SMD_0402", flds, [1, 2], ref,
                         (xc + 0.635, 48.26), 0, (xc + 0.635, 53.34), 0, ref_just="left", val_just="left"))
        W((xc, 54.61), (xc, 55.88))
        new.append(g.gnd((xc, 55.88), 0, f"gnd/{ref}"))
    # AGND/DRGND: two more bottom pins on the ground bus
    J((171.45, 161.29))
    W((171.45, 161.29), (176.53, 161.29))
    J((173.99, 161.29))
    W((173.99, 160.02), (173.99, 161.29))
    W((176.53, 160.02), (176.53, 161.29))

    # output series resistors and the data / OTR labels
    rn_ref = {"A": ("RN1", "RN2", "RN3"), "B": ("RN4", "RN5", "RN6")}
    for port, y0 in (("A", 72.39), ("B", 106.68)):
        for k, rn in enumerate(rn_ref[port]):
            cy = round(y0 + 10.16 * k + 5.08, 2)
            cx = 208.28
            new.append(g.sym("Device:R_Pack04", (cx, cy), 270, rn, "22", "Resistor_SMD:R_Array_Convex_4x0402",
                             F_RN, list(range(1, 9)), rn, (199.39, round(cy - 3.81, 2)), 0, (199.39, round(cy + 1.27, 2)), 0,
                             fp_at=(cx, cy)))
            for b in range(4):
                bit = 4 * k + b
                y = round(y0 + 2.54 * bit, 2)
                W((195.58, y), (203.2, y))
                W((213.36, y), (215.9, y))
                nm = f"DA{bit}" if port == "A" else f"D{bit}"
                new.append(hlabel(nm, "output", (215.9, y), f"hl/{nm}"))
    for ref, y, nm in (("R309", 102.87, "OFA"), ("R310", 137.16, "OFB")):
        W((195.58, y), (203.2, y))
        new.append(g.sym("fmcw3-rescue:R", (207.01, y), 90, ref, "22", "Footprints:SMD_0402", F_22, [1, 2], ref,
                         (207.01, y - 2.032), 0, (207.01, y), 0, fp_at=(207.01, y + 1.778)))
        W((210.82, y), (215.9, y))
        new.append(hlabel(nm, "output", (215.9, y), f"hl/{nm}"))

    # VCM bias dividers (1k / 1k from 3V0), one per channel
    for tapx, busy, rt, rb, bus_wire in ((229.87, 121.92, "R311", "R312", None), (236.2, 142.24, "R313", "R314", None)):
        J((tapx, busy))
        up = tapx == 229.87
        # top resistor above the bus, bottom resistor below it
        ytop = busy - 8.255                                   # centre of the top resistor
        ybot = busy + 7.62 if up else busy + 7.62
        new.append(g.sym("fmcw3-rescue:R", (tapx, ytop), 0, rt, "1k", "Footprints:SMD_0402", F_1K, [1, 2], rt,
                         (tapx + 2.032, ytop), 90, (tapx, ytop), 90, fp_at=(tapx - 1.778, ytop)))
        W((tapx, ytop + 3.81), (tapx, busy))
        W((tapx, ytop - 3.81), (tapx, ytop - 6.35))
        L("3V0", (tapx, ytop - 6.35), 0)
        new.append(g.sym("fmcw3-rescue:R", (tapx, ybot), 0, rb, "1k", "Footprints:SMD_0402", F_1K, [1, 2], rb,
                         (tapx + 2.032, ybot), 90, (tapx, ybot), 90, fp_at=(tapx - 1.778, ybot)))
        W((tapx, busy), (tapx, ybot - 3.81))
        W((tapx, ybot + 3.81), (tapx, ybot + 5.08))
        new.append(g.gnd((tapx, ybot + 5.08), 0, f"gnd/{rb}"))

    # clamp diodes (F4e) and the clock divider resistor (F3a), in the free area below the sheet's notes
    diodes = [("D8", (90.0, 172.72), "VIN+_A", "VIN-_A"), ("D9", (130.0, 172.72), "VIN+_B", "VIN-_B"),
              ("D10", (90.0, 187.96), "CLK", "OEA"), ("D11", (130.0, 187.96), "OEB", "SHDNA"),
              ("D12", (90.0, 203.2), "SHDNB", None)]
    for ref, c, n1, n2 in diodes:
        new.append(g.sym("Device:D_Dual_CommonCathode_AAK", c, 180, ref, "BAT54C,215", "Package_TO_SOT_SMD:SOT-23",
                         F_BAT, [1, 2, 3], ref, (c[0] + 3.81, c[1] - 3.81), 0, (c[0] + 3.81, c[1] + 3.81), 0,
                         fp_at=c, desc="Dual Schottky diode, common cathode, SOT-23 (Nexperia BAT54C)"))
        L(n1, (c[0] + 7.62, c[1]), 0, ref)
        if n2:
            L(n2, (c[0] - 7.62, c[1]), 180, ref)
        else:
            new.append(noconnect((c[0] - 7.62, c[1]), f"nc/{ref}"))
        W((c[0], c[1] - 5.08), (c[0], c[1] - 7.62))
        L("3V0", (c[0], c[1] - 7.62), 0, ref)
    c = (160.0, 172.72)
    new.append(g.sym("fmcw3-rescue:R", c, 0, "R315", "680", "Footprints:SMD_0402", F_680, [1, 2], "R315",
                     (c[0] + 2.032, c[1]), 90, (c[0], c[1]), 90, fp_at=(c[0] - 1.778, c[1])))
    W((c[0], c[1] - 3.81), (c[0], c[1] - 6.35))
    L("CLK", (c[0], c[1] - 6.35), 0, "R315")
    W((c[0], c[1] + 3.81), (c[0], c[1] + 5.08))
    new.append(g.gnd((c[0], c[1] + 5.08), 0, "gnd/R315"))

    # U39 pin 4 (NC)
    new.append(noconnect((100.33, 35.56), "nc/U39-4"))

    # junctions that no longer carry a wire are removed
    final = set(wires) - removed_wires
    for j in kids(root, "junction"):
        p = pt(j)
        touched = False
        for k in final:
            a, b = tuple(k)
            if (a[0] == b[0] == p[0] and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])) or \
               (a[1] == b[1] == p[1] and min(a[0], b[0]) <= p[0] <= max(a[0], b[0])):
                touched = True
                break
        if not touched:
            ed.delete(j)

    ed.insert(root.end - 1, "".join(fmt(n, 1) + "\n" for n in new))
    return ed.apply()


# ------------------------------------------------------------------ other sheets
def clock_edits(text, root):
    ed = Edits(text)
    syms = {ref_of(s): s for s in kids(root, "symbol")}
    set_fields(ed, syms["R15"], "68", [("MPN", "0402WGF680JTCE"), ("Manufacturer", UNI), ("LCSC", "C25131")])
    return ed.apply()


DA_BALLS = {"DA0": ("F3", 99.06), "DA1": ("F4", 101.6), "DA2": ("E3", 88.9), "DA3": ("E5", 91.44),
            "DA4": ("D1", 71.12), "DA5": ("D3", 73.66), "DA6": ("D4", 76.2), "DA7": ("D5", 78.74),
            "DA8": ("C1", 55.88), "DA9": ("C3", 60.96), "DA10": ("C4", 63.5), "DA11": ("A2", 27.94)}


def fpga_edits(text, root):
    ed = Edits(text)
    ys = {y: n for n, (b, y) in DA_BALLS.items()}
    for nc in kids(root, "no_connect"):
        a = kid(nc, "at")
        if float(a[1]) == 218.44 and float(a[2]) in ys:
            ed.delete(nc)
            ys.pop(float(a[2]))
    assert not ys, ("NC flags not found", ys)
    new = []
    for nm, (ball, y) in DA_BALLS.items():
        new.append(wire((215.9, y), (218.44, y), f"fpga/w/{nm}"))
        new.append(label(nm, (215.9, y), 180, f"fpga/l/{nm}"))
    sheet = [s for s in kids(root, "sheet") if prop(s, "Sheetname")[2] == "adc"][0]
    x0 = 140.97
    pins = []
    for i in range(12):
        x = round(x0 + 2.54 * i, 2)
        pins.append(["pin", Q(f"DA{i}"), "output", ["at", N(x), "218.44", 270], ["uuid", Q(uid(f"fpga/sp/DA{i}"))],
                     effects(1.524, "left")])
        new.append(wire((x, 218.44), (x, 220.98), f"fpga/w/sp{i}"))
        new.append(label(f"DA{i}", (x, 220.98), 270, f"fpga/l/sp{i}"))
    last = kids(sheet, "pin")[-1]
    ed.insert(last.end, "".join("\n" + fmt(p, 3) for p in pins))
    ed.insert(root.end - 1, "".join(fmt(n, 1) + "\n" for n in new))
    return ed.apply()


# ------------------------------------------------------------------ legacy library
def lib_text():
    lines = ["# AD9238", "#", "DEF AD9238 U 0 40 Y Y 1 F N",
             'F0 "U" 0 1850 60 H V C CNN', 'F1 "AD9238" 0 0 60 H V C CNN',
             'F2 "Package_QFP:LQFP-64_7x7mm_P0.4mm" 0 -2150 60 H I C CNN',
             f'F3 "{DS9238}" 0 -2250 60 H I C CNN', "DRAW", "S -950 1550 900 -1800 0 1 0 f"]
    tmap = {"input": "I", "output": "O", "passive": "P", "bidirectional": "B", "power_in": "W", "no_connect": "N"}
    omap = {"L": "R", "R": "L", "T": "D", "B": "U"}
    for n, nm, t, side, sx, sy in sorted(ad9238_pins(), key=lambda p: p[0]):
        lines.append(f"X {nm} {n} {round((sx - U8C[0]) / 0.0254)} {round((U8C[1] - sy) / 0.0254)} 200 "
                     f"{omap[side]} 50 50 1 1 {tmap[t]}")
    lines += ["ENDDRAW", "ENDDEF", "#", "# RT9013", "#", "DEF RT9013 U 0 40 Y Y 1 F N",
              'F0 "U" 200 -200 60 H V C CNN', 'F1 "RT9013" 100 200 60 H V C CNN', 'F2 "" 0 50 60 H V C CNN',
              f'F3 "{DS9013}" 0 50 60 H V C CNN', "$FPLIST", " SOT-23-5", "$ENDFPLIST", "DRAW",
              "S -300 150 300 -150 0 1 0 N", "X VIN 1 -500 50 200 R 50 50 1 1 W",
              "X GND 2 0 -350 200 U 50 50 1 1 W", "X EN 3 -500 -50 200 R 50 50 1 1 I",
              "X NC 4 500 -50 200 L 50 50 1 1 N", "X VOUT 5 500 50 200 L 50 50 1 1 w", "ENDDRAW", "ENDDEF"]
    return "\n".join(lines) + "\n"


DCM = ("$CMP AD9238\nD Dual 12-bit 20/40/65 MSPS 3 V ADC, 64-lead LQFP 7x7 mm (ST-64-1)\nK ADC\n"
       f"F {DS9238}\n$ENDCMP\n#\n$CMP RT9013\nD 500 mA low-noise LDO, 3.0 V (RT9013-30), SOT-23-5\nK LDO\n"
       f"F {DS9013}\n$ENDCMP\n#\n")


def main():
    global KI
    dry = "--dry-run" in sys.argv
    scratch = "--dir" in sys.argv                 # a copy of kicad/ for trial runs: no status check
    if scratch:
        KI = Path(sys.argv[sys.argv.index("--dir") + 1])
    adc_p, clk_p, fpga_p = KI / "adc.kicad_sch", KI / "clock.kicad_sch", KI / "fpga.kicad_sch"
    texts = {p: p.read_text() for p in (adc_p, clk_p, fpga_p)}
    if 'fmcw3:AD9238' in texts[adc_p]:
        sys.exit("already applied: U8 is the AD9238")
    max_pwr = 0
    for p in KI.glob("*.kicad_sch"):
        for m in re.finditer(r'"#PWR0*(\d+)"', p.read_text()):
            max_pwr = max(max_pwr, int(m.group(1)))
    g = Gen(max_pwr)
    out = {}
    out[adc_p] = adc_edits(texts[adc_p], parse(texts[adc_p]), g)
    out[clk_p] = clock_edits(texts[clk_p], parse(texts[clk_p]))
    out[fpga_p] = fpga_edits(texts[fpga_p], parse(texts[fpga_p]))
    for p, t in out.items():
        parse(t)                      # parses back
    lib = (KI / "libs" / "fmcw3.lib").read_bytes().decode("latin-1")
    assert lib.rstrip().endswith("#End Library")
    lib = lib.rstrip()[: -len("#End Library")] + lib_text() + "#\n#End Library\n"
    dcm = (KI / "libs" / "fmcw3.dcm").read_bytes().decode("latin-1")
    assert dcm.rstrip().endswith("#End Doc Library")
    dcm = dcm.rstrip()[: -len("#End Doc Library")] + DCM + "#End Doc Library\n"
    if dry:
        print("dry run ok; pwr", max_pwr, "->", g.pwr)
        return
    if not scratch:
        st = subprocess.run([str(ROOT / "run"), "--native", "tools/kicad_ipc.py", "status"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip().splitlines()
        if not st or st[-1].strip() != "closed":
            sys.exit(f"kicad_ipc status is not 'closed': {st}")
    for p, t in out.items():
        p.write_text(t)
    (KI / "libs" / "fmcw3.lib").write_bytes(lib.encode("latin-1"))
    (KI / "libs" / "fmcw3.dcm").write_bytes(dcm.encode("latin-1"))
    print("written:", ", ".join(p.name for p in out), "libs/fmcw3.lib, libs/fmcw3.dcm")


if __name__ == "__main__":
    main()
