"""ana-01 step 3: the linear regulators U20 and U39 (LP5907-3.0), U21 (TPS7A4901), U22 to U24 (LD39200 adjustable)
and U25 (LD39200 3.3 V): input headroom at the worst case, load against rating, dissipation, and the derated output
capacitance against each datasheet's stability range (finding P6), 2-RX.

Every part value comes from the netlist (netlist.py): the output and input nets of each regulator, the feedback
dividers, the capacitors on the output net and their part numbers. The loads come from sim/loads.json (step 1), the
input rails from bucks.py (step 2: the output voltage corners of the bucks with their output ripple) and from limits.yaml
for the 12 V input (REQ-06). The checks, each at typical and at the worst case:

  headroom      Vin_min - (Vout_max + Vdo_max)  >= 0, with Vin_min the lowest voltage of the source rail (a buck at its
                Vfb and divider minimum, less half its output ripple; the 12 V less the FB11 drop), Vout_max the highest
                set point (reference accuracy over -40 to 125 C, divider +-1 % and TCR, feedback-pin current) and Vdo_max
                the datasheet dropout. The sheets give a maximum dropout at one rated current only (LP5907 250 mA,
                TPS7A49 150 mA, LD39200 2 A) and the curves they print (LD39200 Figures 4 to 10, p10 and p11) are typical
                values at 1 A and 2 A: the dropout is that fixed figure at every load (ana-12 step 2: it was scaled linearly
                to zero at light load, which no sheet states); where a sheet prints a typical curve down to the load
                (TPS7A49 Figure 10 at 10 mA, LD39200 Figure 9 at 1 A) the margin with that curve at 125 C is given beside
                the bound. The input voltage maximum against the operating range of the
                sheet is checked too. What happens when the headroom is negative: the unit with the highest set point
                leaves regulation and its output follows the input, Vin_min - Vdo_max; that output is compared with the
                lowest recommended supply of the parts on it (LOAD_RANGES, with the sheet and page).
  cases         every check at typical, worst over tolerance, supply and ambient ("ambient"), and worst with the local
                temperature of the board on top ("local_typ" typical board, "local_worst" worst-case board), the local
                temperature of a divider resistor clamped at the resistor's rated maximum (bucks.py: 155 C). The headline
                is the worst of them, local_worst. The dissipation that thermal.py takes is the "ambient" case, so that the
                power does not depend on local_temperature.csv, which it feeds (the loop of ana-12 step 2; run.py).
  load          maximum and typical output current (loads.py, with the QPA9501 floor where its current is unknown)
                against the rating of the sheet and against the current limit.
  dissipation   P = (Vin - Vout) Iout + Vin Iq; worst case at the highest input, lowest set point, maximum load and
                maximum quiescent current. The junction temperature here is a bound: the datasheet junction-to-ambient
                resistance (a JEDEC board) on the part temperature; ana-01 step 4 replaces it with the board path.
  capacitance   the capacitors on the output net, derated: the DC-bias curve of the Samsung CL21A106KAYNNN (the only
                curve on file, bucks.py), the tolerance letter of the part number, the X5R class limit and the curve's
                reading error (+-2 % of nominal); a capacitor with no curve takes the bounded loss of bucks.keep_min in the
                minimum (ana-01 audit; never zero), and its nominal value less tolerance and class in the upper bound. Against the
                stability range of each sheet: LP5907 0.7 to 10 uF with ESR 5 to 500 mohm (p6), TPS7A49 2.2 to 10 uF with
                ESR under 200 mohm (p5, p14), LD39200 1 to 22 uF with the ESR window of Figure 20 (p13, read from the plot).

Temperature. The datasheet minima and maxima used here are over the junction range (-40 to 125 C), so they already
include temperature; the dividers take their TCR from 25 C at the part temperature of bucks.part_temps for the case
(the local temperature of step 5 when local_temperature.csv exists, clamped at the rated maximum, else the ambient,
which the output says).

Run: ./run python3 analysis/31_power/regulators.py [--check] [--show]   (writes sim/regulators.json)
"""
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
import bucks as B  # noqa: E402
import currents as _currents  # noqa: E402
import datasheet as DS  # noqa: E402
import limits as _limits  # noqa: E402

DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
OUT = DATA / "sim" / "regulators.json"
LOADS = DATA / "sim" / "loads.json"
NL = B.NL
LIM = B.LIM

LP, LD, TPS = DS.LP, DS.LD, DS.TPS
TDK = DS.TDK
FB11_DCR_MAX = DS.FB11_DCR_MAX          # ohm, tdk-mpz2012s101a-datasheet p1: MPZ2012S101AT000 DC resistance 0.020 max
VIN_12_TYP = B.VIN_TYP

# ---- the regulators of the netlist ---------------------------------------------------------------------------------
# pins: the input and output pins of the package (LD39200 DFN8: IN 7 8, OUT 1 2; DFN6: IN 6, OUT 1; ADJ/SENSE pin 3 / 2)
REGS = {
    "U20": dict(family="LP5907", mpn="LP5907MFX-3.0/NOPB", in_rail="3V8", in_net="/3V8", in_pins=("1", "3"),
                out_net="/3V0", out_pins=("5",), fixed_v=3.0, package="SOT-23-5 (DBV)"),
    "U39": dict(family="LP5907", mpn="LP5907MFX-3.0/NOPB", in_rail="3V8", in_net="/3V8", in_pins=("1", "3"),
                out_net="/fpga/adc/3V0", out_pins=("5",), fixed_v=3.0, package="SOT-23-5 (DBV)"),
    "U21": dict(family="TPS7A49", mpn="TPS7A4901DGNR", in_rail="12V", in_net="/power/12V", in_pins=("5", "8"),
                out_net="/10V", out_pins=("1",), divider=("R306", "R307"), fb_pin="2", package="HVSSOP-8 (DGN)"),
    "U22": dict(family="LD39200", mpn="LD39200DPUR", in_rail="5V6", in_net="/power/5V6", in_pins=("6", "7", "8"),
                out_net="/5V", out_pins=("1", "2"), divider=("R43", "R44"), fb_pin="3", package="DFN8 4x4"),
    "U23": dict(family="LD39200", mpn="LD39200DPUR", in_rail="3V8", in_net="/3V8", in_pins=("7", "8"),
                out_net="/1V8", out_pins=("1", "2"), divider=("R45", "R46"), fb_pin="3", package="DFN8 4x4"),
    "U24": dict(family="LD39200", mpn="LD39200DPUR", in_rail="3V8", in_net="/3V8", in_pins=("6", "7", "8"),
                out_net="/3V3A", out_pins=("1", "2"), divider=("R47", "R48"), fb_pin="3", package="DFN8 4x4"),
    "U25": dict(family="LD39200", mpn="LD39200PU33R", in_rail="3V8", in_net="/3V8", in_pins=("6",),
                out_net="/3V3D", out_pins=("1", "2"), fixed_v=3.3, package="DFN6 3x3"),
}
# the capacitors on each output net (to ground) and the feed-forward capacitor to the feedback pin: what the model
# depends on, checked when this builds (tests/test_power.py repeats it)
EXPECTED_GND_CAPS = {
    "U20": {"C93": "10u"},
    "U39": {"C24": "100n", "C27": "100n", "C222": "1u", "C223": "100n", "C224": "100n", "C249": "1u"},
    "U21": {"C21": "100n", "C98": "10u"},
    "U22": {"C100": "10u", "C103": "DNP"},
    "U23": {"C101": "10u", "C104": "DNP", "C182": "47u", "C185": "4.7u", "C188": "4.7u", "C190": "470n",
            "C192": "470n", "C193": "470n", "C205": "470n"},
    "U24": {"C2": "100n", "C3": "10p", "C4": "100n", "C5": "10p", "C15": "100n", "C32": "DNP", "C43": "100n",
            "C102": "10u"},
    "U25": {**{f"C{n}": "100n" for n in (18, 25, 158, 159, 160, 161, 207, 210, 225, 252)}, "C106": "10u",
            "C170": "470n", "C171": "470n", "C194": "4.7u", "C195": "4.7u", "C196": "47u", "C251": "470n",
            **{f"C{n}": "470n" for n in range(197, 205)}},
}
EXPECTED_FF_CAP = {"U21": "C309", "U22": "C96", "U23": "C97", "U24": "C99"}
EXPECTED_DIV = {"U21": ("150k", "20k"), "U22": ("18k", "2k"), "U23": ("49.9k", "18.7k"), "U24": ("18.7k", "3.3k")}

# ---- datasheet figures (id, pdf page) ------------------------------------------------------------------------------
FAM = {
    "LP5907": dict(
        sheet=LP, rating_a=DS.LP_IOUT_MAX, rating_src=[LP, 4, "5.3 IOUT 0 to 250 mA (recommended operating)"],
        vin_op=DS.LP_VIN_OP, vin_src=[LP, 4, "5.3 VIN 2.2 to 5.5 V"],
        vref_tol=DS.LP_VOUT_TOL, vref_src=[LP, 5, "5.5 output voltage tolerance -2 to 2 % of VOUT, IOUT 1 to 250 mA, TJ -40 to 125 C, "
                                       "VIN = VOUT(NOM) + 1 V to 5.5 V"],
        accuracy_vin_margin=1.0,
        vdo=dict(rated_a=DS.LP_IOUT_MAX, typ=None, max=DS.LP_VDO_MAX, src=[LP, 5, "5.5 VDO at IOUT 250 mA, SOT-23: 250 mV (maximum column; no "
                                                              "typical is given for SOT-23), DSBGA 120 typ / 200 max"]),
        iq=dict(points=DS.LP_IQ,
                src=[LP, 5, "5.5 IQ at IOUT 0: 12 typ / 25 max uA; at 250 mA: 250 typ / 425 max uA; linear between"]),
        ilim=dict(min=DS.LP_ISC_MIN, typ=0.500, src=[LP, 5, "5.5 ISC 250 min / 500 typ mA, TA = 25 C only"]),
        rth_ja=DS.LP_RTH_JA, rth_src=[LP, 5, "5.4 RthJA 193.4 C/W (DBV, SOT-23), JEDEC board"],
        tj_max=DS.LP_TJ_MAX, tj_src=[LP, 4, "5.3 TJ -40 to 125 C"],
        cout=dict(lo=DS.LP_COUT[0], hi=DS.LP_COUT[1], hi_stated=True, esr_lo=0.005, esr_hi=0.5,
                  src=[LP, 6, "5.6 COUT 0.7 min / 1 typ / 10 max uF, ESR 5 to 500 mohm; the minimum is over the full range "
                              "of operating conditions, tolerance 30 % or better (footnote 1)"]),
    ),
    "TPS7A49": dict(
        sheet=TPS, rating_a=DS.TPS_IOUT_MAX, rating_src=[TPS, 5, "6.3 IOUT 0 to 150 mA (recommended operating)"],
        vin_op=DS.TPS_VIN_OP, vin_src=[TPS, 5, "6.3 VIN 3 to 35 V"],
        vref_typ=DS.TPS_VFB, vref_tol=DS.TPS_VOUT_TOL, i_fb=100e-9,
        vref_src=[TPS, 6, "6.5 VFB 1.185 V typ, the divider's reference (equation 2, p14), the one value used throughout "
                          "(currents.VREF_TPS7A); overall accuracy -2.5 to 2.5 % of VOUT over TJ -40 to 125 C, IOUT 1 to "
                          "150 mA, VIN >= VOUT + 1 V"],
        accuracy_vin_margin=1.0,
        vdo=dict(rated_a=DS.TPS_IOUT_MAX, typ=DS.TPS_VDO["typ"], max=DS.TPS_VDO["max"], src=[TPS, 6, "6.5 VDO at IOUT 150 mA: 333 typ / 600 max mV (260 mV typ at "
                                                               "100 mA)"],
                 curve=dict(upto_a=0.010, v=0.125, src=[TPS, 8, "Figure 10 dropout vs temperature at IOUT 10 mA, typical: 125 mV "
                                                                 "at 125 C (read from the plot, about +-5 mV); Figure 9 (same "
                                                                 "page) is steeper below 10 mA but never above this at 125 C"])),
        iq=dict(points=[(0.0, 49e-6, 100e-6), (0.100, 800e-6, 800e-6)],
                src=[TPS, 6, "6.5 IGND 49 typ / 100 max uA at IOUT 0; 800 uA typ at 100 mA (no maximum is given, the typical "
                             "is used for both); linear between"]),
        ilim=dict(min=0.220, typ=0.309, src=[TPS, 6, "6.5 ILIM 220 min / 309 typ / 500 max mA at VOUT = 90 % VOUT(nom)"]),
        rth_ja=63.4, rth_src=[TPS, 6, "6.4 RthJA 63.4 C/W (DGN, HVSSOP PowerPAD), JEDEC board"],
        tj_max=DS.TPS_TJ_MAX, tj_src=[TPS, 5, "6.1 / 6.3 TJ -40 to 125 C"],
        cout=dict(lo=DS.TPS_COUT_MIN, hi=10.0, hi_stated=True, esr_lo=None, esr_hi=0.2,
                  src=[TPS, 5, "6.3 COUT 2.2 to 10 uF; p14 9.1.2: maximum ESR 200 mohm for stability; p4: a capacitor >= 2.2 "
                               "uF must be tied to OUT"]),
    ),
    "LD39200": dict(
        sheet=LD, rating_a=DS.LD_IOUT_MAX, rating_src=[LD, 1, "Features: 2 A guaranteed output current"],
        vin_op=DS.LD_VIN_OP, vin_src=[LD, 6, "Table 5 VIN 1.25 to 6.0 V (absolute maximum 7 V, Table 3, p5)"],
        vref_typ=DS.LD_VADJ, vref_tol=DS.LD_VOUT_TOL, i_fb=100e-9,
        vref_src=[LD, 6, "Table 5 VADJ 0.5 V typ, +-2 % over TJ -40 to 125 C (+-1 % at 25 C); IADJ 100 nA, TJ -40 to 125 C"],
        fixed_src=[LD, 7, "Table 6 VOUT accuracy +-2 % over TJ -40 to 125 C"],
        accuracy_vin_margin=1.0,
        vdo=dict(rated_a=DS.LD_IOUT_MAX, typ=DS.LD_VDO["typ"], typ_fixed=DS.LD_VDO["typ_fixed"], max=DS.LD_VDO["max"],
                 src=[LD, 6, "Table 5 VDROP at IOUT 2 A: 135 typ (VIN 2.5 V) / 110 typ (VIN 5.3 V) / 250 max mV over TJ -40 to "
                             "125 C; Table 6 (p7) fixed 3.3 V: 130 typ / 250 max"],
                 curve=dict(upto_a=1.0, v=0.085, src=[LD, 11, "Figure 9 dropout vs temperature at VIN 2.5 V, IOUT 1 A, typical: "
                                                              "85 mV at 125 C (read from the plot, about +-5 mV); Figure 10 at "
                                                              "2 A reads 170 mV, twice, so the sheet's curves are proportional "
                                                              "between 1 and 2 A; below 1 A the sheet has no curve"])),
        iq=dict(points=DS.LD_IQ,
                src=[LD, 7, "Table 5 IQ at IOUT 0: 100 typ / 300 max uA; at 2 A: 1 typ / 3 max mA, TJ -40 to 125 C; linear "
                            "between"]),
        ilim=dict(min=None, typ=3.5, src=[LD, 7, "Table 5 ISC 3.5 A typ (no minimum)"]),
        rth_ja=DS.LD_RTH_JA, rth_src=[LD, 5, "Table 4 RthJA 40 C/W (DFN8 4x4), 55 C/W (DFN6 3x3)"],
        tj_max=DS.LD_TJ_MAX, tj_src=[LD, 5, "Table 3 TJ-OP -40 to 125 C (TJ-MAX 150 C)"],
        cout=dict(lo=DS.LD_COUT[0], hi=DS.LD_COUT[1], hi_stated=False, esr_lo=None, esr_hi=3.3,
                  src=[LD, 13, "Figure 20 stability plan: shaded COUT 1 to 22 uF (nominal), ESR at 100 kHz from the lower edge "
                               "(0.05 ohm at 1 uF to 0.01 ohm at 10 uF and above) to about 3.3 ohm; read from the plot, "
                               "reading error about 10 %. p1: stable with a 10 uF ceramic output capacitor"]),
        esr_edge=[(1.0, 0.050), (2.3, 0.038), (3.2, 0.036), (4.8, 0.021), (7.0, 0.016), (10.0, 0.010), (22.0, 0.010)],
    ),
}
# The recommended supply range of the parts on an output, for the question "what does the load get when the regulator drops
# out": (part, v_min, v_max, sheet, PDF page, what the sheet says). A part is listed only when its range is on file in a sheet
# of the manifest; the other outputs have none yet (the rail-voltage table of ana-12 step 3 completes the list).
LOAD_RANGES = {
    "U22": [("U29 ADL5802 (mixer)", 4.75, 5.25, "adi-adl5802-datasheet", 3, "Power interface, supply voltage 4.75 / 5 / 5.25 V"),
            ("U14 QPA9501 (PA)", 3.15, 5.5, "qorvo-qpa9501-datasheet", 2, "Recommended operating conditions, VCC1 to VCC3 "
                                                                         "+3.15 / +5 / +5.5 V"),
            ("U1 ADF4158 (charge pump VP)", 3.3, 5.5, "adi-adf4158-datasheet", 4, "VP = AVDD to 5.5 V, AVDD 2.7 to 3.3 V: the "
                                                                                  "lowest VP that holds for every AVDD is 3.3 V")],
    "U24": [("U1 ADF4158 (AVDD, DVDD)", 2.7, 3.3, "adi-adf4158-datasheet", 4, "AVDD = DVDD 2.7 to 3.3 V"),
            ("U45 LT6232 (IF amplifier)", 3.0, None, "adi-lt6232-datasheet", 4, "Minimum supply voltage 3 V (electrical "
                                                                             "characteristics, 25 C; p5 over temperature)")],
}
MLCC_ESR = (0.003, 0.010)     # ohm: the Samsung ESR plot reads 3 to 5 mohm near 1 MHz (bucks.py); 10 mohm is a bound
CURVE_READ_ERR = 0.02          # fraction of nominal, read_dcbias.py


def _tol(ref):
    return B.TOL_LETTER[NL.comps[ref]["mpn"][6]]


def check_expected(nl=NL):
    bad = []
    for ref, r in REGS.items():
        if nl.comps.get(ref, {}).get("mpn") != r["mpn"]:
            bad.append(f"{ref}: MPN {nl.comps.get(ref, {}).get('mpn')!r}, model expects {r['mpn']!r}")
            continue
        byref = nl.byref[ref]
        for p in r["in_pins"]:
            if byref.get(p) != r["in_net"]:
                bad.append(f"{ref} pin {p} is on {byref.get(p)!r}, model expects the input {r['in_net']!r}")
        for p in r["out_pins"]:
            if byref.get(p) != r["out_net"]:
                bad.append(f"{ref} pin {p} is on {byref.get(p)!r}, model expects the output {r['out_net']!r}")
    for ref, want in EXPECTED_GND_CAPS.items():
        net = REGS[ref]["out_net"]
        have = {}
        for r, p in nl.nets[net]:
            if r[0] != "C":
                continue
            other = [n for pp, n in nl.byref[r].items() if pp != p]
            if other == ["GND"]:
                have[r] = nl.comps[r]["value"]
        if have != want:
            bad.append(f"{ref}: capacitors to ground on {net}: {sorted(have.items())} differ from the model's "
                       f"{sorted(want.items())}")
    for ref, (top_v, bot_v) in EXPECTED_DIV.items():
        top, bot = REGS[ref]["divider"]
        if (nl.comps[top]["value"], nl.comps[bot]["value"]) != (top_v, bot_v):
            bad.append(f"{ref}: divider {top}/{bot} is {nl.comps[top]['value']}/{nl.comps[bot]['value']}, model expects "
                       f"{top_v}/{bot_v}")
        for r in (top, bot):
            if not nl.comps[r]["mpn"].startswith("0402WGF") or nl.comps[r]["mpn"][6] != "F":
                bad.append(f"{r}: MPN {nl.comps[r]['mpn']!r} is not a 0402WGF +-1 % part")
        # the divider sits between the output and the feedback pin
        fbnet = nl.byref[ref][REGS[ref]["fb_pin"]]
        if nl.byref[top]["2"] != fbnet and nl.byref[top]["1"] != fbnet:
            bad.append(f"{top} is not on the feedback pin of {ref}")
        if nl.byref[bot]["1"] != fbnet and nl.byref[bot]["2"] != fbnet:
            bad.append(f"{bot} is not on the feedback pin of {ref}")
    for ref, cap in EXPECTED_FF_CAP.items():
        fbnet = nl.byref[ref][REGS[ref]["fb_pin"]]
        nets = set(nl.byref[cap].values())
        if nets != {fbnet, REGS[ref]["out_net"]}:
            bad.append(f"{cap} is on {sorted(nets)}, model expects the output {REGS[ref]['out_net']!r} and the feedback "
                       f"pin of {ref}")
    for ref in ("FB11",):
        if nl.comps[ref]["mpn"] != "MPZ2012S101AT000":
            bad.append(f"{ref}: MPN {nl.comps[ref]['mpn']!r}, model expects MPZ2012S101AT000")
    return bad


# ---- input rails ---------------------------------------------------------------------------------------------------
def _loads():
    return json.load(LOADS.open())


def input_rail(rail, case="local_worst"):
    """Input voltage of a source rail at one temperature case: min / typ / max V and what they are made of."""
    if rail == "12V":
        i12 = _loads()["fb11"]["i12_max_at_min_supply_mA"] / 1000
        drop = i12 * FB11_DCR_MAX
        return dict(min=B.VIN_MIN - drop, typ=VIN_12_TYP, max=B.VIN_MAX,
                    how=f"REQ-06 supply 11.4 to 12.6 V less the drop of FB11 at {i12 * 1e3:.0f} mA x {FB11_DCR_MAX * 1e3:.0f} "
                        f"mohm max ({TDK} p1) on the low side",
                    ripple_v=0.0)
    vo = B.vout_corners(rail, case)
    ev = B.evaluate(rail, B._loads.L_NOM_UH, "Y", case=case)
    dv = ev["output_ripple"]["dv_worst_v"]
    return dict(min=vo["min"] - dv / 2, typ=vo["typ"], max=vo["max"] + dv / 2,
                how=f"the {rail} buck at Vfb and divider minimum / maximum (bucks.py), less / plus half its output ripple "
                    f"({dv * 1e3:.1f} mV p-p worst); the buck's load regulation is not in its sheet",
                ripple_v=dv)


# ---- output voltage ------------------------------------------------------------------------------------------------
def vout_corners(ref, case="local_worst"):
    r = REGS[ref]
    fam = FAM[r["family"]]
    if "fixed_v" in r:
        v = r["fixed_v"]
        tol = fam["vref_tol"]
        return dict(min=v * (1 - tol), typ=v, max=v * (1 + tol), src=fam.get("fixed_src", fam["vref_src"]),
                    how=f"fixed {v:g} V, +-{tol * 100:g} % over TJ -40 to 125 C")
    top, bot = r["divider"]
    rt, rb, tol = NL.r(top), NL.r(bot), _tol(top)
    assert tol == _tol(bot)
    vref = fam["vref_typ"]
    out = dict(typ=vref * (1 + rt / rb))
    for which, s in (("min", -1), ("max", +1)):
        vals = []
        for t in B.part_temps(top, case) + B.part_temps(bot, case):
            dt = abs(t - 25.0)
            k = 1 + s * B.R_TCR * dt
            rt_s = rt * (1 + s * tol) * k
            rb_s = rb * (1 - s * tol) * (1 - s * B.R_TCR * dt)
            vals.append(vref * (1 + s * fam["vref_tol"]) * (1 + rt_s / rb_s) + s * fam["i_fb"] * rt_s)
        out[which] = min(vals) if which == "min" else max(vals)
    out["src"] = fam["vref_src"]
    out["how"] = (f"{vref:g} V reference +-{fam['vref_tol'] * 100:g} %, divider {top}/{bot} {NL.value(top)}/{NL.value(bot)} "
                  f"+-{tol * 100:g} % with {B.R_TCR * 1e6:g} ppm/C, feedback-pin current {fam['i_fb'] * 1e9:g} nA max")
    return out


# ---- loads ---------------------------------------------------------------------------------------------------------
def ldo_load(ref):
    d = _loads()["ldo_loads_mA"][ref]
    return dict(typ_a=d["typ_with_floor"] / 1000, max_a=d["max_with_floor"] / 1000,
                known_max_a=d["max"] / 1000, known_typ_a=d["typ"] / 1000,
                complete=d["max"] == d["max_with_floor"] and d["typ"] == d["typ_with_floor"])


def interp_iq(points, i):
    """(typ, max) quiescent current at a load, linear between the two datasheet points."""
    (i0, t0, m0), (i1, t1, m1) = points
    f = min(max((i - i0) / (i1 - i0), 0.0), 1.0)
    return t0 + (t1 - t0) * f, m0 + (m1 - m0) * f


def rth(ref):
    fam = FAM[REGS[ref]["family"]]
    rj = fam["rth_ja"]
    return rj[REGS[ref]["package"]] if isinstance(rj, dict) else rj


# ---- capacitance ---------------------------------------------------------------------------------------------------
def out_caps(ref, v_hi, v_typ, v_lo):
    """The capacitors to ground on the output net, derated: min that can be shown (every part: bucks.keep_min), the upper bound of
    that minimum (parts with no curve at tolerance and class only), typ and max (uF). `v_hi` is the bias for the minimum,
    `v_lo` the bias for the maximum."""
    net = REGS[ref]["out_net"]
    caps = []
    for r, p in sorted(NL.nets[net], key=lambda x: (len(x[0]), x[0])):
        if r[0] != "C" or NL.comps[r]["value"] == "DNP":
            continue
        other = [n for pp, n in NL.byref[r].items() if pp != p]
        if other != ["GND"]:
            continue
        c = B.netlist.farads(NL.comps[r]["value"]) * 1e6
        tol = B.cap_tol(r)
        curve = NL.comps[r]["mpn"] == B.BIAS_CURVE_MPN
        keep_hi = 1 + B.bias_change(v_hi) if curve else None
        keep_typ = 1 + B.bias_change(v_typ) if curve else 1.0
        keep_lo = 1 + B.bias_change(v_lo) if curve else 1.0
        cls = B.X5R_TCC
        caps.append(dict(
            ref=r, value_uF=c, mpn=NL.comps[r]["mpn"], tol=tol, has_curve=curve,
            # ana-01 audit: a part with no curve takes the bounded rule of bucks.keep_min (never zero)
            c_min_shown=(max(0.0, c * (keep_hi - CURVE_READ_ERR) * (1 - tol) * (1 - cls)) if curve
                         else c * B.keep_min(r, v_hi) * (1 - tol) * (1 - cls)),
            c_min_upper=(max(0.0, c * (keep_hi - CURVE_READ_ERR) * (1 - tol) * (1 - cls)) if curve
                         else c * (1 - tol) * (1 - cls)),
            c_typ=c * keep_typ,
            c_max=c * (keep_lo + (CURVE_READ_ERR if curve else 0.0)) * (1 + tol) * (1 + cls)))
    s = lambda k: sum(x[k] for x in caps)
    return dict(caps=caps, min_shown=s("c_min_shown"), min_upper=s("c_min_upper"), typ=s("c_typ"), max=s("c_max"),
                nominal=s("value_uF"))


def behind_beads(ref):
    """Nominal capacitance (uF) to ground on the nets reached through the ferrite beads of the output net: an upper
    figure for what a bead decouples; it is not counted in the stability range."""
    net = REGS[ref]["out_net"]
    total, nets = 0.0, []
    for r, p in NL.nets[net]:
        if r[0:2] != "FB":
            continue
        for pp, n in NL.byref[r].items():
            if pp == p or n in (net, "GND"):
                continue
            c = 0.0
            for rr, ppin in NL.nets[n]:
                if rr[0] == "C" and NL.comps[rr]["value"] != "DNP":
                    if [x for k, x in NL.byref[rr].items() if k != ppin] == ["GND"]:
                        c += B.netlist.farads(NL.comps[rr]["value"]) * 1e6
            total += c
            nets.append((r, n, c))
    return dict(total_uF=total, beads=nets)


def esr_edge(fam, c_uf):
    pts = fam.get("esr_edge")
    if not pts:
        return None
    if c_uf <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= c_uf <= x1:       # linear in log ESR
            return 10 ** (math.log10(y0) + (math.log10(y1) - math.log10(y0)) * (c_uf - x0) / (x1 - x0))
    return pts[-1][1]


# ---- headroom and dropout ------------------------------------------------------------------------------------------
def dropout_figures(ref):
    """(typical, maximum) dropout, V, at every load: the sheet's figure at its rated current (no scaling with the load)."""
    r = REGS[ref]
    vdo = FAM[r["family"]]["vdo"]
    typ = vdo["typ_fixed"] if ("fixed_v" in r and "typ_fixed" in vdo) else (vdo["typ"] if vdo["typ"] is not None else vdo["max"])
    return typ, vdo["max"]


def dropout_curve(ref):
    """The sheet's typical dropout at the hottest curve point (125 C) for the load of this regulator, V, with its source; None
    when the sheet has no curve reaching down to the load (then only the fixed maximum applies)."""
    c = FAM[REGS[ref]["family"]]["vdo"].get("curve")
    if c is None or ldo_load(ref)["max_a"] > c["upto_a"]:
        return None
    return dict(v=c["v"], upto_a=c["upto_a"], src=c["src"])


def load_floor(ref):
    """The binding lower limit of the recommended supply of the parts on the output (the highest of their minima), with the
    part and the sheet page; None when no part of the output has its range on file (LOAD_RANGES)."""
    lr = LOAD_RANGES.get(ref)
    if not lr:
        return None
    part, vmin, _vmax, sheet, page, text = max(lr, key=lambda x: x[1])
    return dict(v=vmin, part=part, src=[sheet, page, text], all=[dict(part=p[0], v_min=p[1], src=[p[3], p[4], p[5]]) for p in lr])


def headroom_cases(ref):
    """The headroom in the typical case and in each temperature case: the inputs and set points, the dropout, the margin, and
    what the output is when the margin is negative against the lowest supply the loads accept."""
    vdo_typ, vdo_max = dropout_figures(ref)
    floor = load_floor(ref)
    curve = dropout_curve(ref)
    out = {}
    vi, vo = input_rail(REGS[ref]["in_rail"], "ambient"), vout_corners(ref, "ambient")
    margin_typ = vi["typ"] - vo["typ"] - vdo_typ
    out["typ"] = dict(vin_v=vi["typ"], vout_v=vo["typ"], vdo_v=vdo_typ, margin_v=margin_typ, ok=margin_typ >= 0,
                      dropout_output_v=None, load_margin_v=None, load_ok=None)
    for c in B.CASES:
        vi, vo = input_rail(REGS[ref]["in_rail"], c), vout_corners(ref, c)
        margin = vi["min"] - vo["max"] - vdo_max
        dropped = vi["min"] - vdo_max      # the output of the unit with the highest set point when it is out of regulation
        # against the loads' lowest supply, only when out of regulation: the set-point minimum against the same limit is the
        # rail-voltage table (ana-12 step 3)
        judged = floor is not None and margin < 0
        out[c] = dict(vin_v=vi["min"], vout_v=vo["max"], vout_min_v=vo["min"], vdo_v=vdo_max, margin_v=margin, ok=margin >= 0,
                      dropout_output_v=dropped, load_margin_v=dropped - floor["v"] if judged else None,
                      load_ok=(dropped >= floor["v"]) if judged else None, vin_max_v=vi["max"],
                      # the same with the sheet's typical dropout curve at 125 C for this load, where the sheet has one: what
                      # the bound above leaves out
                      vdo_curve_v=None if curve is None else curve["v"],
                      margin_curve_v=None if curve is None else vi["min"] - vo["max"] - curve["v"])
    return out


# ---- the checks ----------------------------------------------------------------------------------------------------
def evaluate(ref, extra_c_uf=0.0, extra_c_curve=False):
    r = REGS[ref]
    fam = FAM[r["family"]]
    vo = vout_corners(ref)
    vin = input_rail(r["in_rail"])
    ld = ldo_load(ref)
    res = dict(ref=ref, mpn=r["mpn"], family=r["family"], package=r["package"], in_rail=r["in_rail"], in_net=r["in_net"],
               out_net=r["out_net"], sheet=fam["sheet"], vout_v=dict(min=vo["min"], typ=vo["typ"], max=vo["max"]),
               vout_how=vo["how"], vout_src=vo["src"], vin_v=dict(min=vin["min"], typ=vin["typ"], max=vin["max"]),
               vin_how=vin["how"], load=ld)

    # --- headroom: the fixed dropout of the sheet at every load, in the typical case and in the three temperature cases
    vdo = fam["vdo"]
    vdo_typ, vdo_max = dropout_figures(ref)
    head_worst = vin["min"] - vo["max"] - vdo_max
    head_typ = vin["typ"] - vo["typ"] - vdo_typ
    vin_op = fam["vin_op"]
    cases = headroom_cases(ref)
    floor = load_floor(ref)
    res["headroom"] = dict(
        vdo_max_rated_v=vdo["max"], vdo_max_at_max_load_v=vdo_max, vdo_typ_at_typ_load_v=vdo_typ,
        vdo_typ_is_max=vdo["typ"] is None and "typ_fixed" not in vdo,
        margin_typ_v=head_typ, margin_worst_v=head_worst,
        margin_at_rated_current_v=head_worst,          # kept for readers of earlier output: equal now that nothing is scaled
        ok_worst=head_worst >= 0, ok_at_rated_current=head_worst >= 0,
        margin_tol_v=cases["ambient"]["margin_v"], ok_tol=cases["ambient"]["ok"],
        cases=cases, load_floor=floor, dropout_curve=dropout_curve(ref),
        margin_curve_v=cases["local_worst"]["margin_curve_v"],
        vin_over_vout_min_v=vin["min"] - vo["max"],
        vin_op_range_v=vin_op, vin_max_margin_v=vin_op[1] - vin["max"], vin_min_margin_v=vin["min"] - vin_op[0],
        accuracy_needs_vin_above_vout_plus_v=fam["accuracy_vin_margin"],
        accuracy_condition_met=vin["min"] >= vo["typ"] + fam["accuracy_vin_margin"],
        src=[vdo["src"], fam["vin_src"]],
        note="Dropout is the datasheet figure at the rated current (maximum for the worst case, typical for the typical "
             "case) at every load: the sheets give no maximum at a lighter load and print only typical curves, so nothing "
             "is scaled with the current; the margin is therefore a bound for a lightly loaded regulator. Where the sheet "
             "prints a typical curve down to the load (TPS7A49 at 10 mA, LD39200 at 1 A) the margin with that curve's "
             "dropout at 125 C is given beside it ('margin_curve_v'). 'cases' holds typical and the three temperature cases (bucks.CASE_TEXT); the "
             "headline is the worst, local_worst, with the divider temperature clamped at the resistor's rated maximum. "
             "When the margin is negative the unit with the highest set point leaves regulation and its output is Vin "
             "minus the dropout: 'dropout_output_v' in each case, against the lowest recommended supply of the parts on "
             "the output ('load_floor', where the sheets of the parts are on file). The sheet's output accuracy band is "
             "specified for VIN >= VOUT + 1 V; below that the regulator still regulates above dropout but the band is "
             "not guaranteed.")

    # --- load against rating
    il = fam["ilim"]
    res["load_check"] = dict(
        rating_a=fam["rating_a"], rating_src=fam["rating_src"], typ_a=ld["typ_a"], max_a=ld["max_a"],
        typ_fraction=ld["typ_a"] / fam["rating_a"], max_fraction=ld["max_a"] / fam["rating_a"],
        margin_a=fam["rating_a"] - ld["max_a"], ok=ld["max_a"] <= fam["rating_a"],
        complete=ld["complete"], max_known_only_a=ld["known_max_a"],
        ilim_min_a=il["min"], ilim_typ_a=il["typ"], ilim_src=il["src"],
        ilim_min_above_max_load=(il["min"] is None) or il["min"] > ld["max_a"],
        ilim_min_over_rating=None if il["min"] is None else il["min"] / fam["rating_a"])

    # --- dissipation
    iq_typ, _ = interp_iq(fam["iq"]["points"], ld["typ_a"])
    _, iq_max = interp_iq(fam["iq"]["points"], ld["max_a"])
    # the power thermal.py reads is the worst over tolerance, supply and ambient (no local temperature): the local
    # temperature is computed from this power, so the power must not depend on it (the loop of ana-12 step 2)
    vo_a, vin_a = vout_corners(ref, "ambient"), input_rail(r["in_rail"], "ambient")
    p_typ = (vin["typ"] - vo["typ"]) * ld["typ_a"] + vin["typ"] * iq_typ
    p_worst = (vin_a["max"] - vo_a["min"]) * ld["max_a"] + vin_a["max"] * iq_max
    rj = rth(ref)
    t_hot = B.plate_hot(ref)       # the board under the part: the local temperature of a hot part already holds its own rise
    tj_hot = t_hot + p_worst * rj
    res["dissipation"] = dict(
        p_typ_w=p_typ, p_worst_w=p_worst, p_pass_worst_w=(vin_a["max"] - vo_a["min"]) * ld["max_a"],
        p_case="ambient: highest input, lowest set point, maximum load and quiescent current; independent of "
               "local_temperature.csv",
        p_quiescent_worst_w=vin_a["max"] * iq_max, iq_typ_a=iq_typ, iq_max_a=iq_max, iq_src=fam["iq"]["src"],
        rth_ja_c_per_w=rj, rth_src=fam["rth_src"], t_part_hot_c=t_hot, t_ambient_hot_c=B.T_HOT,
        t_ambient_hot_goal_c=B.T_HOT_GOAL,
        tj_hot_c=tj_hot, tj_hot_goal_c=B.T_HOT_GOAL - B.T_HOT + t_hot + p_worst * rj,
        tj_rise_k=p_worst * rj, tj_max_c=fam["tj_max"], tj_src=fam["tj_src"],
        margin_k=fam["tj_max"] - tj_hot, ok=tj_hot <= fam["tj_max"],
        ta_max_c=fam["tj_max"] - p_worst * rj,
        note="A bound: the sheet's junction-to-ambient resistance is for a JEDEC board; ana-01 step 4 gives the junction "
             "temperature through the board copper. " + ("The part temperature is the ambient (local_temperature.csv does "
                                                         "not exist yet)." if not B.LOCAL else ""))

    # --- output capacitance against the stability range
    co = fam["cout"]
    caps = out_caps(ref, vo["max"], vo["typ"], vo["min"])
    if extra_c_uf:
        add = extra_c_uf * (1 + B.bias_change(vo["max"]) - CURVE_READ_ERR) * (1 - 0.1) * (1 - B.X5R_TCC) \
            if extra_c_curve else extra_c_uf * (1 - 0.1) * (1 - B.X5R_TCC)
        caps["min_shown"] += add if extra_c_curve else 0.0
        caps["min_upper"] += add
        caps["typ"] += extra_c_uf * (1 + B.bias_change(vo["typ"]))
        caps["max"] += extra_c_uf * (1 + B.bias_change(vo["min"]) + CURVE_READ_ERR) * 1.1 * (1 + B.X5R_TCC)
        caps["nominal"] += extra_c_uf
    n_curve = sum(1 for x in caps["caps"] if x["has_curve"])
    uncurved = [x for x in caps["caps"] if not x["has_curve"]]
    demonstrated = caps["min_shown"] >= co["lo"]
    possible = caps["min_upper"] >= co["lo"]
    need = co["lo"] - caps["min_shown"]
    unc_floor = sum(x["value_uF"] * (1 - x["tol"]) * (1 - B.X5R_TCC) for x in uncurved)
    loss_allowed = (1 - need / unc_floor) if (not demonstrated and possible and unc_floor > 0) else None
    bb = behind_beads(ref)
    esr_edge_typ = esr_edge(fam, max(co["lo"], min(caps["typ"], 22.0))) if "esr_edge" in fam else None
    res["capacitance"] = dict(
        caps=caps["caps"], nominal_uF=caps["nominal"], n_curve_caps=n_curve,
        c_min_shown_uF=caps["min_shown"], c_min_upper_uF=caps["min_upper"], c_typ_uF=caps["typ"], c_max_uF=caps["max"],
        bias_v_for_min=vo["max"], bias_v_for_typ=vo["typ"], bias_v_for_max=vo["min"],
        bias_change_at_typ=B.bias_change(vo["typ"]) if n_curve else None,
        limit_lo_uF=co["lo"], limit_hi_uF=co["hi"], limit_src=co["src"], esr_limits_ohm=(co["esr_lo"], co["esr_hi"]),
        min_demonstrated=demonstrated, min_possible=possible, min_margin_uF=caps["min_shown"] - co["lo"],
        min_upper_margin_uF=caps["min_upper"] - co["lo"],
        max_ok=caps["max"] <= co["hi"], max_margin_uF=co["hi"] - caps["max"],
        typ_in_range=co["lo"] <= caps["typ"] <= co["hi"],
        uncurved_loss_allowed=loss_allowed,
        hi_is_stated_limit=co["hi_stated"],
        verdict=("stable range met at the worst case" if demonstrated and caps["max"] <= co["hi"] else
                 "below the sheet's minimum at the worst case, even with the parts that have no curve taken without "
                 "DC-bias loss" if not possible else
                 "minimum capacitance not shown: the parts with no DC-bias curve on file are needed to reach the "
                 f"minimum (met if they lose less than {loss_allowed * 100:.0f} % to DC bias)" if not demonstrated else
                 "minimum met; the capacitance on the net exceeds the sheet's stated maximum" if co["hi_stated"] else
                 "minimum met; the capacitance on the net is beyond the 22 uF edge of the sheet's plot (an edge of the "
                 "plot, not a stated maximum)"),
        behind_beads_uF=bb["total_uF"], behind_beads=bb["beads"],
        mlcc_esr_ohm=MLCC_ESR, esr_lower_edge_at_typ_c_ohm=esr_edge_typ,
        esr_note=None)
    if r["family"] == "LP5907":
        res["capacitance"]["esr_note"] = ("ESR window 5 to 500 mohm (p6): a 10 uF X5R 0805 reads 3 to 5 mohm near 1 MHz "
                                          "(Samsung plot, bucks.py), at or just below the 5 mohm minimum; the sheet also says "
                                          "(p1) the part is stable with 1 uF ceramic capacitors, so the window is a "
                                          "guideline the ceramic case sits on the edge of")
    elif r["family"] == "LD39200":
        res["capacitance"]["esr_note"] = (
            f"Figure 20 draws the stable area only above an ESR of {esr_edge_typ * 1e3:.0f} mohm at the derated typical "
            f"capacitance ({caps['typ']:.1f} uF); a ceramic's ESR ({MLCC_ESR[0] * 1e3:.0f} to {MLCC_ESR[1] * 1e3:.0f} mohm) "
            "lies below that edge, while the text of p1 and Figure 3 call for a 10 uF ceramic: the plot and the text do "
            "not agree for ceramics, and a lower derated capacitance moves the edge up" if esr_edge_typ else None)
    else:
        res["capacitance"]["esr_note"] = ("ESR under 200 mohm (p14): a ceramic is far below it, so the limit holds; the "
                                          "minimum capacitance is the question")
    # at which output voltage the minimum is met (the DC-bias curve), for the stability verdict
    res["feedback_current"] = None
    if "divider" in r:
        top, bot = r["divider"]
        i_div = vo["typ"] / (NL.r(top) + NL.r(bot))
        res["feedback_current"] = dict(i_a=i_div, min_required_a=5e-6 if r["family"] == "TPS7A49" else None,
                                       src=[TPS, 6, "6.5 note 2: a feedback-network current of 5 uA or more keeps the "
                                                    "output stable at no load"] if r["family"] == "TPS7A49" else None)
    return res


def options():
    """Options for the register: capacitance added on the output of the regulators that fall short."""
    out = {}
    for ref in ("U21",):
        out[ref] = {}
        for k in (1, 2, 3):
            e = evaluate(ref, extra_c_uf=10.0 * k, extra_c_curve=True)["capacitance"]
            out[ref][f"+{k} x 10 uF 25 V X5R 0805 (CL21A106KAYNNNE)"] = dict(
                c_min_shown_uF=e["c_min_shown_uF"], c_typ_uF=e["c_typ_uF"], c_max_uF=e["c_max_uF"],
                min_demonstrated=e["min_demonstrated"], max_ok=e["max_ok"], limit_uF=(e["limit_lo_uF"], e["limit_hi_uF"]))
    return out


def build():
    bad = check_expected()
    assert not bad, bad
    out = {"source": "analysis/31_power/regulators.py; loads from sim/loads.json (step 1), source rails from bucks.py (step 2)",
           "local_temperature": B.LOCAL_NOTE, "ambient_c": dict(cold=B.T_COLD, hot=B.T_HOT, hot_goal=B.T_HOT_GOAL),
           "corners": dict(cases=B.CASE_TEXT, headline_case="local_worst", divider_rated_max_c=B.R_T_MAX_C,
                           divider_rated_max_src=B.R_T_MAX_SRC),
           "fb11": dict(dcr_max_ohm=FB11_DCR_MAX, src=[TDK, 1, "MPZ2012S101AT000 DC resistance 0.020 ohm max, rated 4 A"]),
           "mlcc_esr_ohm": MLCC_ESR, "curve_reading_error": CURVE_READ_ERR, "regulators": {}, "options": options()}
    for ref in REGS:
        out["regulators"][ref] = evaluate(ref)
    out["summary"] = summary(out)
    return out


def summary(d):
    s = {}
    for ref, r in d["regulators"].items():
        h, lc, di, ca = r["headroom"], r["load_check"], r["dissipation"], r["capacitance"]
        s[ref] = dict(
            vout_v=round(r["vout_v"]["typ"], 3), vout_max_v=round(r["vout_v"]["max"], 3),
            vin_min_v=round(r["vin_v"]["min"], 3),
            headroom_worst_mv=round(h["margin_worst_v"] * 1e3), headroom_at_rated_mv=round(h["margin_at_rated_current_v"] * 1e3),
            headroom_tol_mv=round(h["margin_tol_v"] * 1e3),
            headroom_local_typ_mv=round(h["cases"]["local_typ"]["margin_v"] * 1e3),
            headroom_ok=h["ok_worst"], accuracy_condition_met=h["accuracy_condition_met"],
            load_max_ma=round(lc["max_a"] * 1e3, 1), load_pct=round(lc["max_fraction"] * 100), load_ok=lc["ok"],
            load_complete=lc["complete"],
            p_worst_w=round(di["p_worst_w"], 3), tj_hot_c=round(di["tj_hot_c"], 1), tj_ok=di["ok"],
            c_min_shown_uF=round(ca["c_min_shown_uF"], 2), c_typ_uF=round(ca["c_typ_uF"], 2),
            c_max_uF=round(ca["c_max_uF"], 1), c_range_uF=(ca["limit_lo_uF"], ca["limit_hi_uF"]),
            cap_verdict=ca["verdict"])
    return s


def check(d):
    assert not check_expected()
    for ref, r in d["regulators"].items():
        h, ca, di = r["headroom"], r["capacitance"], r["dissipation"]
        assert r["vout_v"]["min"] < r["vout_v"]["typ"] < r["vout_v"]["max"], ref
        assert r["vin_v"]["min"] <= r["vin_v"]["typ"] <= r["vin_v"]["max"], ref
        assert h["margin_worst_v"] >= h["margin_at_rated_current_v"] or h["vdo_max_at_max_load_v"] >= h["vdo_max_rated_v"], ref
        hc = h["cases"]       # each case is at least as bad as the one before; the headline is the worst
        assert hc["typ"]["margin_v"] >= hc["ambient"]["margin_v"] >= hc["local_typ"]["margin_v"] >= hc["local_worst"]["margin_v"], ref
        assert h["margin_worst_v"] == hc["local_worst"]["margin_v"], ref
        assert di["p_worst_w"] >= di["p_typ_w"] > 0, ref
        assert ca["c_min_shown_uF"] <= ca["c_min_upper_uF"], ref
        assert ca["c_min_shown_uF"] <= ca["c_typ_uF"] + 1e-9 or ca["n_curve_caps"] == 0, ref
        assert r["load"]["max_a"] >= r["load"]["typ_a"], ref
    return True


def show(d):
    print(f"temperature: {d['local_temperature'][:70]}")
    for ref, r in d["regulators"].items():
        h, lc, di, ca = r["headroom"], r["load_check"], r["dissipation"], r["capacitance"]
        v, vi = r["vout_v"], r["vin_v"]
        print(f"{ref} {r['mpn']} {r['in_rail']} -> {r['out_net']}  Vout {v['min']:.3f}/{v['typ']:.3f}/{v['max']:.3f} V  "
              f"Vin {vi['min']:.3f}/{vi['typ']:.3f}/{vi['max']:.3f} V")
        hc = h["cases"]
        print(f"   headroom Vin_min - Vout_max - Vdo (Vdo {h['vdo_max_rated_v'] * 1e3:.0f} mV at every load, typ "
              f"{h['vdo_typ_at_typ_load_v'] * 1e3:.0f}): typ {hc['typ']['margin_v'] * 1e3:+.0f} mV; worst over tolerance, "
              f"supply, ambient {hc['ambient']['margin_v'] * 1e3:+.0f}; typical board {hc['local_typ']['margin_v'] * 1e3:+.0f}; "
              f"worst board {hc['local_worst']['margin_v'] * 1e3:+.0f} mV; accuracy band (VIN >= VOUT + 1 V) met: "
              f"{h['accuracy_condition_met']}; Vin max margin {h['vin_max_margin_v']:.2f} V")
        if h["margin_curve_v"] is not None:
            print(f"   with the sheet's typical dropout curve at 125 C for this load ({h['dropout_curve']['v'] * 1e3:.0f} mV, "
                  f"p{h['dropout_curve']['src'][1]}): worst board {h['margin_curve_v'] * 1e3:+.0f} mV")
        fl = h["load_floor"]
        for c in B.CASES:
            x = hc[c]
            if not x["ok"]:
                print(f"   out of regulation at {c}: output {x['dropout_output_v']:.3f} V (Vin_min {x['vin_v']:.3f} less "
                      f"{x['vdo_v'] * 1e3:.0f} mV)" + (f" against the loads' lowest supply {fl['v']:.2f} V ({fl['part']}): "
                      f"{x['load_margin_v'] * 1e3:+.0f} mV, {'inside' if x['load_ok'] else 'BELOW'}" if fl else
                      "; the loads' range of this output is not on file yet"))
        print(f"   load: typ {lc['typ_a'] * 1e3:.1f} / max {lc['max_a'] * 1e3:.1f} mA of {lc['rating_a'] * 1e3:.0f} mA "
              f"({lc['max_fraction'] * 100:.0f} %), complete {lc['complete']}, ILIM min {lc['ilim_min_a']}")
        print(f"   dissipation: typ {di['p_typ_w'] * 1e3:.0f} mW, worst {di['p_worst_w'] * 1e3:.0f} mW "
              f"(pass {di['p_pass_worst_w'] * 1e3:.0f}, Iq {di['p_quiescent_worst_w'] * 1e3:.1f}); Tj {di['tj_hot_c']:.0f} C "
              f"at {di['t_part_hot_c']:.0f} C (rise {di['tj_rise_k']:.0f} K at {di['rth_ja_c_per_w']} C/W), TA max "
              f"{di['ta_max_c']:.0f} C")
        print(f"   C out: min shown {ca['c_min_shown_uF']:.2f} (upper {ca['c_min_upper_uF']:.2f}) / typ {ca['c_typ_uF']:.2f} / "
              f"max {ca['c_max_uF']:.1f} uF vs {ca['limit_lo_uF']} to {ca['limit_hi_uF']} uF (nominal on the net "
              f"{ca['nominal_uF']:.1f}, behind beads {ca['behind_beads_uF']:.1f}): {ca['verdict']}")
    for ref, o in d["options"].items():
        for k, e in o.items():
            print(f"   option {ref} {k}: C min {e['c_min_shown_uF']:.2f}, typ {e['c_typ_uF']:.2f}, max {e['c_max_uF']:.2f} uF "
                  f"demonstrated {e['min_demonstrated']}")


def headlines(d):
    out = []
    for ref, s in d["summary"].items():
        out += [(f"{ref}: output, typical", s["vout_v"], "V"), (f"{ref}: output, highest", s["vout_max_v"], "V"),
                (f"{ref}: input, lowest", s["vin_min_v"], "V"), (f"{ref}: headroom, worst board", s["headroom_worst_mv"], "mV"),
                (f"{ref}: headroom met", s["headroom_ok"], ""), (f"{ref}: load, maximum", s["load_max_ma"], "mA"),
                (f"{ref}: load of its rating", s["load_pct"], "%"), (f"{ref}: dissipation, worst", s["p_worst_w"], "W"),
                (f"{ref}: junction bound from the sheet's RthJA", s["tj_hot_c"], "C"),
                (f"{ref}: output capacitance, minimum shown", s["c_min_shown_uF"], "uF")]
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="regulators", here=HERE, build=build, check=check, headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d)}, show=show)


if __name__ == "__main__":
    sys.exit(main())
