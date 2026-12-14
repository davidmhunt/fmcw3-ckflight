"""ana-12 step 3: the voltage of every rail at every load, against each part's recommended operating range and absolute
maximum (2-RX).

One row per (rail, part, supply pins): the part's datasheet range with its manifest id, PDF page and the wording, and the
rail's output in the four columns of the corner rule (bucks.CASE_TEXT): typical, worst over tolerance, supply and ambient
("ambient"), worst with the local temperature of the typical board ("local_typ") and of the worst-case board
("local_worst", the divider resistors clamped at their rated maximum, ana-12 step 2; the headline). The rails and parts:

    12V     U17 to U19 (LMR51420), U21 (TPS7A49) input
    10V     U7 (TLV172)                                     U21 output
    1V0     U30 VCCINT and VCCBRAM, U50 SENSE               U17 output
    3V8     the inputs of U20, U39 (LP5907), U23 to U25 and U22's source below, U50 and U51 VDD    U18 output
    5V6     U22 (LD39200) input                             U19 output
    5V      U29 (mixer), U14 (PA), U1 VP                    U22 output
    3V0     U9, U13 (TRF37A73), U10 (VCO), U11, U16 (LNAs)  U20 output
    ADC 3V0 U8 VDD                                          U39 output
    1V8     U30 VCCAUX and VCCADC, U51 SENSE                U23 output
    3V3A    U1 AVDD, DVDD, SDVDD, U45 (LT6232)              U24 output
    3V3D    U30 VCCO, U8 OVDD, U6, Y2, U32, U33, U40        U25 output

The rail's output. A buck: Vfb and divider minimum and maximum at the case's temperature (bucks.json, by_case), less and plus
half the output ripple, as regulators.input_rail does. A linear regulator: the set-point corners (regulators.json,
headroom.cases) and, for the lowest value, the smaller of the set-point minimum and what the unit gives when its input is
too low, Vin_min less the maximum dropout (finding P10: what happens when a regulator drops out). The 12 V: REQ-06 11.4 to
12.6 V, the low end less the drop of FB11 (regulators.input_rail). The sheet's own load and line regulation are not added
where the sheet gives them only as a typical value.

A part behind a ferrite bead sees the rail less the drop of the bead: BLM18PG181SN1D 0.18 ohm maximum (murata sheet p1) times the
maximum current of the parts the bead feeds (currents.json); FB4 (PA, BLM18KG221SN1D, no sheet on file: finding T3) has no figure
and is not corrected. The drop lowers the minimum at the pin; the maximum is the rail's.

Each verdict (typical, ambient, local_typ, local_worst) is "inside", "below the recommended minimum", "above the recommended
maximum" or "above the absolute maximum". A crossing is a finding for the register; this script lists them in `crossings` and the
CSV, the register file is `analysis/30_requirements/findings_register.yaml`.

Run: ./run python3 analysis/31_power/rail_voltage.py [--check] [--show]
     (reads sim/bucks.json, sim/regulators.json, sim/currents.json; writes sim/rail_voltage.json and rail_voltage.csv)
"""
import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
import consumers as _consumers  # noqa: E402
import netlist  # noqa: E402

DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
OUT = DATA / "sim" / "rail_voltage.json"
CSV = DATA / "rail_voltage.csv"
SIM = DATA / "sim"
CASES = ("ambient", "local_typ", "local_worst")
ALL_CASES = ("typ",) + CASES

# ---- the rails: output net, the unit that makes it, and where its corners come from -----------------------------------
RAILS = {
    "12V": dict(net="/power/12V", source="FB11", kind="input", text="the adapter, REQ-06 11.4 to 12.6 V, after FB11"),
    "10V": dict(net="/10V", source="U21", kind="ldo", text="U21 TPS7A4901"),
    "1V0": dict(net="/1V0", source="U17", kind="buck", text="U17 LMR51420"),
    "3V8": dict(net="/3V8", source="U18", kind="buck", text="U18 LMR51420"),
    "5V6": dict(net="/power/5V6", source="U19", kind="buck", text="U19 LMR51420"),
    "5V": dict(net="/5V", source="U22", kind="ldo", text="U22 LD39200 adjustable"),
    "3V0": dict(net="/3V0", source="U20", kind="ldo", text="U20 LP5907-3.0"),
    "ADC 3V0": dict(net="/fpga/adc/3V0", source="U39", kind="ldo", text="U39 LP5907-3.0"),
    "1V8": dict(net="/1V8", source="U23", kind="ldo", text="U23 LD39200 adjustable"),
    "3V3A": dict(net="/3V3A", source="U24", kind="ldo", text="U24 LD39200 adjustable"),
    "3V3D": dict(net="/3V3D", source="U25", kind="ldo", text="U25 LD39200 3.3 V"),
}

# ---- datasheet figures: (manifest id, PDF page, what the sheet says) ---------------------------------------------------
LMR, TPS7, TLV = "ti-lmr51420-datasheet", "ti-tps7a49-datasheet", "ti-tlv172-datasheet"
DS181, TPS38, LP, LD = "amd-ds181-artix7-datasheet", "ti-tps3808-datasheet", "ti-lp5907-datasheet", "st-ld39200-datasheet"
ADL, QPA, ADF = "adi-adl5802-datasheet", "qorvo-qpa9501-datasheet", "adi-adf4158-datasheet"
TRF, HMC, SKY = "ti-trf37a73-datasheet", "adi-hmc431lp4-datasheet", "skyworks-sky65404-datasheet"
LTC, LT6, PL = "adi-ltc2293-2292-2291-datasheet", "adi-lt6232-datasheet", "microchip-pl133-37-datasheet"
EPS, MCH, FTD, WIN = "epson-tg2520smn-datasheet", "microchip-93lc46b-datasheet", "ftdi-ft2232h-datasheet", "winbond-w25q128jv-datasheet"
BLM = "murata-blm18pg181sn1d-datasheet"
BEAD_DCR_MAX = 0.18     # ohm, murata-blm18pg181sn1d-datasheet p1: BLM18PG181SN1D DC resistance 0.09 typ / 0.18 max, 1.5 A
BEAD_SRC = [BLM, 1, "BLM18PG181SN1D DC resistance 0.09 typ / 0.18 ohm max, rated current 1500 mA (for a DC power line)"]
FT_PHY_MA = 60.0        # mA, ftdi-ft2232h-datasheet p49 Table 5.4: Iccphy 30 typ / 60 max at 480 Mbit/s (VPHY and VPLL, shared)
FT_PHY_SRC = [FTD, 49, "Table 5.4 PHY operating supply current 30 typ / 60 max mA, high-speed operation"]


def S(sheet, page, text):
    return [sheet, page, text]


def row(rail, ref, what, lo, hi, rec_src, abs_hi=None, abs_src=None, abs_lo=None, pins=None, exclude=(), bead=None, note=""):
    """One part on one rail: recommended range (lo, hi) with its source, the absolute maximum (and minimum) with its source."""
    return dict(rail=rail, ref=ref, what=what, rec_lo=lo, rec_hi=hi, rec_src=rec_src, abs_hi=abs_hi, abs_lo=abs_lo,
                abs_src=abs_src, pins=pins, exclude=tuple(exclude), bead=bead, note=note)


ROWS = [
    # --- 12 V ---------------------------------------------------------------------------------------------------------
    *[row("12V", u, "LMR51420 VIN", 4.5, 36.0, S(LMR, 4, "7.3 recommended operating conditions: VIN to GND 4.5 to 36 V"),
          38.0, S(LMR, 4, "7.1 absolute maximum VIN -0.3 to 38 V")) for u in ("U17", "U18", "U19")],
    row("12V", "U21", "TPS7A4901 IN", 3.0, 35.0, S(TPS7, 5, "6.3 recommended VIN 3 to 35 V"), 36.0,
        S(TPS7, 5, "6.1 absolute maximum IN pin to GND -0.3 to 36 V")),
    # --- 10 V ---------------------------------------------------------------------------------------------------------
    row("10V", "U7", "TLV172 V+", 4.5, 36.0, S(TLV, 7, "7.3 recommended single-supply voltage 4.5 to 36 V"), 40.0,
        S(TLV, 7, "7.1 absolute maximum supply voltage 40 V")),
    # --- 1V0 ----------------------------------------------------------------------------------------------------------
    row("1V0", "U30", "XC7A100T-1 VCCINT and VCCBRAM", 0.95, 1.05,
        S(DS181, 2, "Table 2: VCCINT and VCCBRAM for -1 devices 0.95 min / 1.00 typ / 1.05 max V"), 1.1,
        S(DS181, 1, "Table 1 absolute maximum VCCINT and VCCBRAM -0.5 to 1.1 V")),
    row("1V0", "U50", "TPS3808G09 SENSE (1V0 supervisor)", 0.0, 6.5, S(TPS38, 5, "6.3 recommended VSENSE 0 to 6.5 V"), 7.0,
        S(TPS38, 5, "6.1 absolute maximum VSENSE -0.3 to 7 V"), pins=["5"]),
    # --- 3V8 ----------------------------------------------------------------------------------------------------------
    *[row("3V8", u, "LP5907 IN", 2.2, 5.5, S(LP, 4, "5.3 recommended VIN 2.2 to 5.5 V"), 6.0,
          S(LP, 4, "5.1 absolute maximum VIN -0.3 to 6 V"), pins=["1", "3"]) for u in ("U20", "U39")],
    row("3V8", "U23", "LD39200 IN", 1.25, 6.0, S(LD, 6, "Table 5 operating input voltage range 1.25 to 6.0 V"), 7.0,
        S(LD, 5, "Table 3 absolute maximum VIN -0.3 to 7 V"), pins=["7", "8"]),
    row("3V8", "U24", "LD39200 IN", 1.25, 6.0, S(LD, 6, "Table 5 operating input voltage range 1.25 to 6.0 V"), 7.0,
        S(LD, 5, "Table 3 absolute maximum VIN -0.3 to 7 V"), pins=["6", "7", "8"]),
    row("3V8", "U25", "LD39200 IN (3.3 V fixed)", 1.25, 6.0, S(LD, 6, "Table 5 operating input voltage range 1.25 to 6.0 V "
                                                                      "(Table 6, p7, gives the fixed version's range the same)"),
        7.0, S(LD, 5, "Table 3 absolute maximum VIN -0.3 to 7 V"), pins=["6"]),
    row("3V8", "U50", "TPS3808G09 VDD", 1.7, 6.5, S(TPS38, 5, "6.3 recommended VDD input supply range 1.7 to 6.5 V"), 7.0,
        S(TPS38, 5, "6.1 absolute maximum VDD -0.3 to 7 V"), pins=["6"]),
    row("3V8", "U51", "TPS3808G18 VDD", 1.7, 6.5, S(TPS38, 5, "6.3 recommended VDD input supply range 1.7 to 6.5 V"), 7.0,
        S(TPS38, 5, "6.1 absolute maximum VDD -0.3 to 7 V"), pins=["6"]),
    # --- 5V6 ----------------------------------------------------------------------------------------------------------
    row("5V6", "U22", "LD39200 IN", 1.25, 6.0, S(LD, 6, "Table 5 operating input voltage range 1.25 to 6.0 V"), 7.0,
        S(LD, 5, "Table 3 absolute maximum VIN -0.3 to 7 V"), pins=["6", "7", "8"]),
    # --- 5V (U22 output) ----------------------------------------------------------------------------------------------
    row("5V", "U29", "ADL5802 mixer VPOS", 4.75, 5.25, S(ADL, 3, "Power interface: supply voltage 4.75 min / 5 typ / 5.25 max V"), 5.5,
        S(ADL, 5, "Table 2 absolute maximum supply voltage VPOS 5.5 V"), bead="FB13"),
    row("5V", "U14", "QPA9501 PA VCC1 to VCC3", 3.15, 5.5, S(QPA, 2, "Recommended operating conditions VCC1, VCC2, VCC3 +3.15 min / +5 typ / "
                                                                    "+5.5 max V"), 6.0,
        S(QPA, 2, "Absolute maximum ratings: device voltage +6.0 V"), bead="FB4",
        note="FB4 (PA bead) has no sheet on file (T3): no bead drop is applied"),
    row("5V", "U1", "ADF4158 VP (charge pump)", 3.3, 5.5, S(ADF, 4, "VP = AVDD to 5.5 V with AVDD up to 3.3 V: the lowest VP that holds for "
                                                             "every AVDD is 3.3 V"), 5.8,
        S(ADF, 7, "Table 4 absolute maximum VP to GND -0.3 to +5.8 V"), pins=["22"], bead="FB2"),
    # --- 3V0 (U20 output) ---------------------------------------------------------------------------------------------
    *[row("3V0", u, "TRF37A73 VCC", 3.0, 3.45, S(TRF, 4, "6.3 recommended supply voltage VCC 3 min / 3.3 nom / 3.45 max V"), 3.6,
          S(TRF, 4, "6.1 absolute maximum supply input voltage -0.3 to 3.6 V"), bead=b)
      for u, b in (("U9", "FB5"), ("U13", "FB7"))],
    row("3V0", "U10", "HMC431LP4 VCO Vcc", 2.75, 3.25, S(HMC, 3, "Typical supply current vs Vcc, 2.75 / 3.0 / 3.25 V: 'the VCO will operate "
                                                          "over the full voltage range shown' (no separate recommended range)"),
        3.5, S(HMC, 3, "Absolute maximum Vcc +3.5 Vdc"), bead="FB3"),
    *[row("3V0", u, "SKY65404-31 VCC", 2.8, 5.0, S(SKY, 2, "Table 3 recommended supply voltage 2.8 min / 3.0 typ / 5.0 max V"), 5.5,
          S(SKY, 2, "Table 2 absolute maximum supply voltage 0 to 5.5 V"), pins=["6"], bead=b)
      for u, b in (("U11", "FB6"), ("U16", "FB8"))],
    *[row("3V0", u, "SKY65404-31 V_ENABLE (tied to VCC through 100 ohm)", 2.5, 3.5,
          S(SKY, 2, "Table 3 V_ENABLE high 2.5 min / 3.0 typ / 3.5 max V"), 5.0,
          S(SKY, 2, "Table 2 absolute maximum DC voltage at the control port 5.0 V"), pins=["1"], bead=b)
      for u, b in (("U11", "FB6"), ("U16", "FB8"))],
    # --- ADC 3V0 (U39 output) -----------------------------------------------------------------------------------------
    row("ADC 3V0", "U8", "LTC2292 VDD", 2.7, 3.4, S(LTC, 5, "Power supply requirements: analog supply VDD 2.7 min / 3 typ / 3.4 max V"), 4.0,
        S(LTC, 2, "Absolute maximum ratings: supply voltage (VDD) 4 V"), pins=["7", "10", "18", "63"]),
    # --- 1V8 (U23 output) ---------------------------------------------------------------------------------------------
    row("1V8", "U30", "XC7A100T VCCAUX and VCCADC", 1.71, 1.89,
        S(DS181, 2, "Table 2: VCCAUX 1.71 min / 1.80 typ / 1.89 max V; VCCADC the same (p3)"), 2.0,
        S(DS181, 1, "Table 1 absolute maximum VCCAUX -0.5 to 2.0 V; VCCADC the same (p2)")),
    row("1V8", "U51", "TPS3808G18 SENSE (1V8 supervisor)", 0.0, 6.5, S(TPS38, 5, "6.3 recommended VSENSE 0 to 6.5 V"), 7.0,
        S(TPS38, 5, "6.1 absolute maximum VSENSE -0.3 to 7 V"), pins=["5"]),
    # --- 3V3A (U24 output) --------------------------------------------------------------------------------------------
    row("3V3A", "U1", "ADF4158 AVDD, DVDD, SDVDD", 2.7, 3.3, S(ADF, 4, "AVDD = DVDD 2.7 min / 3.3 max V (the table's own heading)"), 4.0,
        S(ADF, 7, "Table 4 absolute maximum VDD to GND -0.3 to +4 V")),
    row("3V3A", "U45", "LT6232 V+", 3.0, 12.6, S(LT6, 1, "Wide supply range 3 V to 12.6 V (p4: minimum supply voltage 3 V, 25 C)"), 12.6,
        S(LT6, 2, "Absolute maximum total supply voltage (V+ to V-) 12.6 V")),
    # --- 3V3D (U25 output) --------------------------------------------------------------------------------------------
    row("3V3D", "U30", "XC7A100T VCCO (banks 0, 14, 15, 34, 35)", 1.14, 3.465,
        S(DS181, 2, "Table 2: VCCO for HR I/O banks 1.14 min / 3.465 max V"), 3.6,
        S(DS181, 1, "Table 1 absolute maximum VCCO for HR I/O banks -0.5 to 3.6 V"), exclude=("M9",),
        note="pin M9 is the M0 mode strap, tied to 3V3D through a link"),
    row("3V3D", "U8", "LTC2292 OVDD", 0.5, 3.6, S(LTC, 5, "Power supply requirements: output supply OVDD 0.5 min / 3 typ / 3.6 max V"), 4.0,
        S(LTC, 2, "Absolute maximum ratings: OVDD = VDD, supply voltage 4 V"), pins=["32", "49"]),
    row("3V3D", "U6", "PL133-37 VDD", 2.97, 3.63, S(PL, 1, "Features: single 1.8 V, 2.5 V or 3.3 V +-10 % power supply (3.3 V +-10 % = 2.97 to 3.63 V)"),
        4.6, S(PL, 3, "Absolute maximum supply voltage range -0.5 to 4.6 V"), bead="FB1"),
    row("3V3D", "Y2", "TG2520SMN 40 MHz TCXO Vcc", 2.66, 3.465, S(EPS, 1, "Specifications: supply voltage Vcc 2.66 min / 3.465 max V"), 4.0,
        S(EPS, 4, "Absolute maximum supply voltage VCC-GND -0.5 to +4.0 V"), bead="FB1"),
    row("3V3D", "U32", "93LC46B VCC", 2.5, 5.5, S(MCH, 1, "Device selection table: 93LC46B VCC range 2.5 to 5.5 V"), 7.0,
        S(MCH, 3, "Absolute maximum VCC 7.0 V"), pins=["6"]),
    row("3V3D", "U33", "FT2232H VCCIO", 2.97, 3.63, S(FTD, 47, "5.2 DC characteristics VCCIO 2.97 min / 3.30 typ / 3.63 max V"), 4.0,
        S(FTD, 47, "Table 5.1 absolute maximum VCCIO IO voltage -0.3 to +4.0 V"), pins=["20", "31", "42", "56"]),
    row("3V3D", "U33", "FT2232H VREGIN", 3.0, 3.6, S(FTD, 47, "5.2 DC characteristics VREGIN 3.00 min / 3.30 typ / 3.60 max V"), None, None,
        pins=["50"], note="the sheet gives no absolute maximum for VREGIN"),
    row("3V3D", "U33", "FT2232H VPHY and VPLL", 3.0, 3.6, S(FTD, 49, "Table 5.4 PHY operating supply voltage VPHY, VPLL 3.0 min / 3.3 typ / 3.6 max V"),
        None, None, pins=["4", "9"], bead="FB12", note="VPHY behind FB12, VPLL behind FB14; the sheet gives no absolute maximum for them"),
    row("3V3D", "U40", "W25Q128JV VCC", 2.7, 3.6, S(WIN, 61, "9.2 operating ranges: VCC 2.7 to 3.6 V (3.0 to 3.6 V for 133 MHz reads)"), 4.6,
        S(WIN, 61, "9.1 absolute maximum supply voltage -0.6 to 4.6 V"), pins=["8"]),
]
# Parts of a rail that have no row, each with its reason (the header J2 is the user's, resistors and capacitors are not loads
# of a voltage range; the regulators' own pins are rows of the rail that feeds them)
EXEMPT = {"J2": "2x8 header: what is plugged in is not on file (finding P13)"}
# the bead -> parts it feeds, for the current through it (currents.json rows: ref and a word of the row's part text)
BEAD_LOAD = {
    "FB1": [("U6", "PL133"), ("Y2", "TCXO")], "FB2": [("U1", "VP, charge")], "FB3": [("U10", "HMC431")], "FB5": [("U9", "TRF37A73")],
    "FB6": [("U11", "SKY65404")], "FB7": [("U13", "TRF37A73")], "FB8": [("U16", "SKY65404")], "FB13": [("U29", "ADL5802")],
}
BEAD_NO_SHEET = {"FB4": "BLM18KG221SN1D has no sheet on file (finding T3)"}
BEAD_PHY = {"FB12", "FB14"}      # U33 VPHY and VPLL: the FT2232H sheet's PHY current (shared), FT_PHY_MA


def _json(name):
    return json.loads((SIM / name).read_text())


# ---- the rail corners --------------------------------------------------------------------------------------------------
def rail_corners(name, bucks=None, regs=None):
    """The output of a rail: typ and, for each case, min and max, V, with what they are made of."""
    bucks = bucks or _json("bucks.json")
    regs = regs or _json("regulators.json")
    r = RAILS[name]
    out = dict(rail=name, net=r["net"], source=r["source"], kind=r["kind"], text=r["text"], cases={})
    if r["kind"] == "input":
        vin = regs["regulators"]["U21"]["vin_v"]
        out["typ"] = vin["typ"]
        for c in CASES:
            out["cases"][c] = dict(min=vin["min"], max=vin["max"], min_is_dropout=False)
        out["how"] = regs["regulators"]["U21"]["vin_how"]
    elif r["kind"] == "buck":
        d = bucks["rails"][name]["by_case"]
        out["typ"] = d["typ"]["vout_v"]
        for c in CASES:
            dv = d[c]["dv_worst_v"]
            out["cases"][c] = dict(min=d[c]["vout_min_v"] - dv / 2, max=d[c]["vout_max_v"] + dv / 2, min_is_dropout=False)
        out["how"] = ("the buck at Vfb and divider minimum / maximum (bucks.json by_case), less / plus half its output ripple "
                      "(worst case of that case)")
    else:
        reg = regs["regulators"][r["source"]]
        out["typ"] = reg["vout_v"]["typ"]
        hc = reg["headroom"]["cases"]
        for c in CASES:
            lo_set, drop = hc[c]["vout_min_v"], hc[c]["dropout_output_v"]
            out["cases"][c] = dict(min=min(lo_set, drop), max=hc[c]["vout_v"], min_is_dropout=drop < lo_set,
                                   set_min=lo_set, dropout_output=drop, margin_v=hc[c]["margin_v"])
        out["how"] = ("set-point corners (regulators.json headroom.cases) with the lowest value the smaller of the set-point minimum "
                      "and Vin_min less the maximum dropout, what the unit gives when its input is too low")
    return out


def bead_drop(bead, currents=None):
    """(drop at the maximum current, V; current, A; how) of a ferrite bead feeding the parts of BEAD_LOAD (or FT_PHY_MA)."""
    if bead is None or bead in BEAD_NO_SHEET:
        return 0.0, 0.0, BEAD_NO_SHEET.get(bead, "no bead")
    currents = currents or _json("currents.json")
    if bead in BEAD_PHY:
        i = FT_PHY_MA / 1000
    else:
        i = 0.0
        for ref, key in BEAD_LOAD[bead]:
            hit = [x for x in currents["rows"] if x["ref"] == ref and key in x["part"]]
            assert len(hit) == 1, (bead, ref, key, [x["part"] for x in hit])
            i += hit[0]["max"] / 1000
    return BEAD_DCR_MAX * i, i, f"{bead}: {BEAD_DCR_MAX * 1e3:.0f} mohm max x {i * 1e3:.0f} mA"


# ---- the netlist check -------------------------------------------------------------------------------------------------
def groups(nl):
    """Nets of each rail's supply group: the output net and everything reached through ferrite beads, chokes and links."""
    return {n: _consumers.walk_supply(r["net"], nl, stop=("FB11",) if n == "12V" else ())[0] for n, r in RAILS.items()}


def part_pins(spec, nl, grp):
    """The pins of the part on this rail: the listed ones, else every pin of the ref on a net of the rail's group."""
    ref = spec["ref"]
    on = {p: n for p, n in nl.byref[ref].items() if n in grp[spec["rail"]]}
    if spec["pins"] is not None:
        return list(spec["pins"]), on
    return sorted((p for p in on if p not in spec["exclude"]), key=lambda p: (len(p), p)), on


def check_expected(nl=None):
    """Mismatches between the netlist and this table: a pin not on the rail, a bead not between the rail and the part, a bead of
    another type, a part on a rail with no row."""
    nl = nl or netlist.read()
    bad = []
    grp = groups(nl)
    for spec in ROWS:
        ref, rail = spec["ref"], spec["rail"]
        if ref not in nl.comps:
            bad.append(f"{ref}: not in the netlist")
            continue
        pins, on = part_pins(spec, nl, grp)
        if not pins:
            bad.append(f"{ref}: no pin on the {rail} group {RAILS[rail]['net']}")
        for p in pins:
            if p not in on:
                bad.append(f"{ref} pin {p} is on {nl.byref[ref].get(p)!r}, not in the {rail} group")
        b = spec["bead"]
        if b:
            if RAILS[rail]["net"] not in set(nl.byref[b].values()):
                bad.append(f"{b}: neither pin is on {RAILS[rail]['net']}")
            if b in BEAD_LOAD or b in BEAD_NO_SHEET:
                want = "BLM18KG221SN1D" if b in BEAD_NO_SHEET else "BLM18PG181SN1D"
                if nl.comps[b]["mpn"] != want:
                    bad.append(f"{b}: MPN {nl.comps[b]['mpn']!r}, model expects {want!r}")
            elif b not in BEAD_PHY:
                bad.append(f"{b}: no current model")
    for b in BEAD_PHY | set(BEAD_LOAD):
        if nl.comps[b]["mpn"] != "BLM18PG181SN1D":
            bad.append(f"{b}: MPN {nl.comps[b]['mpn']!r}, model expects BLM18PG181SN1D")
    # every IC or connector on a rail is a row or exempt
    have = {(s["rail"], s["ref"]) for s in ROWS}
    for name, r in RAILS.items():
        for n in grp[name]:
            for ref, pin in nl.nets[n]:
                if ref[0] in "UYJ" and ref != r["source"] and (name, ref) not in have and ref not in EXEMPT:
                    bad.append(f"{ref} pin {pin} is on the {name} group and has no row (rail_voltage.ROWS) or exemption")
    return bad


# ---- the evaluation ----------------------------------------------------------------------------------------------------
SEVERITY = ["above the absolute maximum", "below the absolute minimum", "above the recommended maximum",
            "below the recommended minimum"]


def issues(lo, hi, spec):
    """What the minimum and maximum at the pin cross, most severe first; empty when both are inside the recommended range."""
    out = []
    if spec["abs_hi"] is not None and hi > spec["abs_hi"] + 1e-12:
        out.append(SEVERITY[0])
    if spec["abs_lo"] is not None and lo < spec["abs_lo"] - 1e-12:
        out.append(SEVERITY[1])
    if hi > spec["rec_hi"] + 1e-12:
        out.append(SEVERITY[2])
    if lo < spec["rec_lo"] - 1e-12:
        out.append(SEVERITY[3])
    return out


def verdict(lo, hi, spec):
    """'inside', or what is crossed ('; ' between the sides when both are)."""
    return "; ".join(issues(lo, hi, spec)) or "inside"


def evaluate(nl=None, bucks=None, regs=None, currents=None):
    nl = nl or netlist.read()
    bucks = bucks or _json("bucks.json")
    regs = regs or _json("regulators.json")
    currents = currents or _json("currents.json")
    grp = groups(nl)
    rails = {n: rail_corners(n, bucks, regs) for n in RAILS}
    rows = []
    for spec in ROWS:
        rc = rails[spec["rail"]]
        pins, _ = part_pins(spec, nl, grp)
        drop, i_bead, drop_how = bead_drop(spec["bead"], currents)
        cases = {}
        typ_lo = typ_hi = rc["typ"]
        cases["typ"] = dict(min=typ_lo, max=typ_hi, min_pin=typ_lo, verdict=verdict(typ_lo, typ_hi, spec),
                            margin_lo=typ_lo - spec["rec_lo"], margin_hi=spec["rec_hi"] - typ_hi,
                            margin_abs=None if spec["abs_hi"] is None else spec["abs_hi"] - typ_hi)
        for c in CASES:
            lo, hi = rc["cases"][c]["min"], rc["cases"][c]["max"]
            lo_pin = lo - drop
            cases[c] = dict(min=lo, max=hi, min_pin=lo_pin, verdict=verdict(lo_pin, hi, spec),
                            margin_lo=lo_pin - spec["rec_lo"], margin_hi=spec["rec_hi"] - hi,
                            margin_abs=None if spec["abs_hi"] is None else spec["abs_hi"] - hi,
                            min_is_dropout=rc["cases"][c]["min_is_dropout"])
        crossed = [c for c in ALL_CASES if cases[c]["verdict"] != "inside"]
        # the verdict of the row: every side crossed in any case (the headline case, local_worst, is the widest)
        sides = [s for s in SEVERITY if any(s in cases[c]["verdict"] for c in ALL_CASES)]
        worst = "; ".join(sides) or "inside"
        rows.append(dict(rail=spec["rail"], source=rc["source"], ref=spec["ref"], mpn=nl.comps[spec["ref"]]["mpn"], what=spec["what"],
                         pins=pins, rec=dict(min=spec["rec_lo"], max=spec["rec_hi"], src=spec["rec_src"]),
                         abs=dict(min=spec["abs_lo"], max=spec["abs_hi"], src=spec["abs_src"]), bead=spec["bead"],
                         bead_drop_v=drop, bead_how=drop_how, bead_current_a=i_bead, cases=cases, crossed_in=crossed,
                         verdict=worst, headline=cases["local_worst"]["verdict"], note=spec["note"]))
    return {"source": "analysis/31_power/rail_voltage.py; rail corners from sim/bucks.json and sim/regulators.json, bead currents "
                      "from sim/currents.json, parts and pins from the netlist (netlist.py)",
            "cases": bucks["corners"]["cases"],
            "bead": dict(dcr_max_ohm=BEAD_DCR_MAX, src=BEAD_SRC, phy_current_ma=FT_PHY_MA, phy_src=FT_PHY_SRC, no_sheet=BEAD_NO_SHEET),
            "exempt": EXEMPT, "rails": rails, "rows": rows,
            "crossings": [dict(rail=r["rail"], ref=r["ref"], what=r["what"], verdict=r["verdict"], crossed_in=r["crossed_in"],
                               rec=r["rec"], abs=r["abs"]) for r in rows if r["verdict"] != "inside"]}


# ---- output ------------------------------------------------------------------------------------------------------------
CSV_FIELDS = ["rail", "source", "part", "mpn", "what", "pins", "rec_min_v", "rec_max_v", "rec_sheet", "rec_page", "abs_max_v", "abs_page",
              "typ_v", "min_ambient_v", "max_ambient_v", "min_local_typ_v", "max_local_typ_v", "min_local_worst_v", "max_local_worst_v",
              "bead_drop_mv", "margin_low_mv", "margin_high_mv", "margin_abs_mv", "verdict_typ", "verdict_ambient", "verdict_local_typ",
              "verdict_local_worst", "note"]


def csv_rows(d):
    for r in d["rows"]:
        c = r["cases"]
        yield {"rail": r["rail"], "source": r["source"], "part": r["ref"], "mpn": r["mpn"], "what": r["what"], "pins": " ".join(r["pins"]),
               "rec_min_v": f"{r['rec']['min']:g}", "rec_max_v": f"{r['rec']['max']:g}", "rec_sheet": r["rec"]["src"][0],
               "rec_page": r["rec"]["src"][1], "abs_max_v": "" if r["abs"]["max"] is None else f"{r['abs']['max']:g}",
               "abs_page": "" if r["abs"]["src"] is None else f"{r['abs']['src'][0]} p{r['abs']['src'][1]}",
               "typ_v": f"{c['typ']['min']:.3f}", "min_ambient_v": f"{c['ambient']['min']:.3f}", "max_ambient_v": f"{c['ambient']['max']:.3f}",
               "min_local_typ_v": f"{c['local_typ']['min']:.3f}", "max_local_typ_v": f"{c['local_typ']['max']:.3f}",
               "min_local_worst_v": f"{c['local_worst']['min']:.3f}", "max_local_worst_v": f"{c['local_worst']['max']:.3f}",
               "bead_drop_mv": f"{r['bead_drop_v'] * 1e3:.0f}",
               "margin_low_mv": f"{c['local_worst']['margin_lo'] * 1e3:.0f}", "margin_high_mv": f"{c['local_worst']['margin_hi'] * 1e3:.0f}",
               "margin_abs_mv": "" if c["local_worst"]["margin_abs"] is None else f"{c['local_worst']['margin_abs'] * 1e3:.0f}",
               "verdict_typ": c["typ"]["verdict"], "verdict_ambient": c["ambient"]["verdict"], "verdict_local_typ": c["local_typ"]["verdict"],
               "verdict_local_worst": c["local_worst"]["verdict"], "note": r["note"]}


def write_csv(d, path=CSV):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(csv_rows(d))


def check(d, nl=None):
    bad = check_expected(nl)
    assert not bad, "the netlist differs from what the rail-voltage table expects:\n  " + "\n  ".join(bad)
    assert set(d["rails"]) == set(RAILS)
    for n, rc in d["rails"].items():
        for c in CASES:
            x = rc["cases"][c]
            assert x["min"] <= rc["typ"] + 1e-9 <= x["max"] + 2e-9, (n, c)
        # each case is at least as wide as the one before
        assert (rc["cases"]["ambient"]["max"] <= rc["cases"]["local_typ"]["max"] + 1e-9
                <= rc["cases"]["local_worst"]["max"] + 2e-9) or rc["kind"] == "input", n
    for r in d["rows"]:
        assert isinstance(r["rec"]["src"][1], int) and r["rec"]["src"][0].endswith(("-datasheet", "-sheet")), r["ref"]
        if r["abs"]["max"] is not None:
            assert isinstance(r["abs"]["src"][1], int) and r["abs"]["max"] >= r["rec"]["max"], r["ref"]
        assert r["rec"]["min"] <= r["rec"]["max"]
        # a crossing is a row whose verdict is not inside in at least one case, and the CSV carries the same
        assert (r["verdict"] != "inside") == bool(r["crossed_in"]), r["ref"]
    assert {c["ref"] for c in d["crossings"]} <= {r["ref"] for r in d["rows"]}
    return True


def show(d):
    print(f"cases: " + "; ".join(f"{k} = {v}" for k, v in d["cases"].items()))
    for n, rc in d["rails"].items():
        c = rc["cases"]
        print(f"{n:8} {rc['net']:14} {rc['text']:26} typ {rc['typ']:.3f} V   ambient {c['ambient']['min']:.3f}/{c['ambient']['max']:.3f}  "
              f"local_typ {c['local_typ']['min']:.3f}/{c['local_typ']['max']:.3f}  local_worst {c['local_worst']['min']:.3f}/"
              f"{c['local_worst']['max']:.3f}" + ("  (low end = dropout)" if c["local_worst"]["min_is_dropout"] else ""))
    print()
    for r in d["rows"]:
        h = r["cases"]["local_worst"]
        a = r["abs"]["max"]
        print(f"{r['rail']:8} {r['ref']:4} {r['what'][:44]:44} rec {r['rec']['min']:g}..{r['rec']['max']:g} V "
              f"(p{r['rec']['src'][1]})  abs {'-' if a is None else format(a, 'g')}  at pin {h['min_pin']:.3f}..{h['max']:.3f}  margin "
              f"{h['margin_lo'] * 1e3:+.0f}/{h['margin_hi'] * 1e3:+.0f} mV  abs {'-' if h['margin_abs'] is None else format(h['margin_abs'] * 1e3, '+.0f')}"
              f"  {r['verdict']}" + (f" in {', '.join(r['crossed_in'])}" if r["crossed_in"] else ""))


def build():
    return evaluate()


def csv_text(d):
    import io  # noqa: PLC0415
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows(csv_rows(d))
    return buf.getvalue()


def headlines(d):
    out = []
    for n, rc in d["rails"].items():
        c = rc["cases"]
        out += [(f"{n}: typical", rc["typ"], "V"), (f"{n}: lowest, worst board", c["local_worst"]["min"], "V"),
                (f"{n}: highest, worst board", c["local_worst"]["max"], "V")]
    out.append(("rows of the table", len(d["rows"]), "rows"))
    out.append(("rows with a crossing", len(d["crossings"]), "rows"))
    for c in d["crossings"]:
        out.append((f"crossing: {c['rail']} {c['ref']}", c["verdict"], ""))
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="rail_voltage", here=HERE, build=build, check=check, headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d), CSV: csv_text(d)}, show=show)


if __name__ == "__main__":
    sys.exit(main())
