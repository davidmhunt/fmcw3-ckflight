"""ana-01 step 1: the current each consumer takes from its supply, typical and maximum, with source (2-RX).

Moved from analysis/12_rail_loads/currents.py (par-11) and refreshed against today's netlist: the rows are
the parts of the 2-RX netlist (LTC2292 U8 with the LP5907-3.0 at U39 after par-20, the QPA9501 at U14, the
TPS3808 supervisors U50/U51 and the pull-up R308 of the power sequencing, the red KT-0603R LEDs, the Epson
TG2520SMN at Y2, the TPS7A4901 and TLV172 on the 12 V rail). Joins the consumer list of consumers.py
(sim/consumers.json) with the table CURRENTS below. One row per (part, supply path); a row names the
datasheets it reads as (manifest id, PDF page, what is read there). Page numbers are PDF page indices
(page 1 is the first page of the file), as printed by `pdftotext`, which can differ from the page number
printed on the sheet.

How a current was reached (the "how" field):
  datasheet  read from a datasheet on file (datasheets/manifest.yaml), typical and maximum
  power/V    the sheet gives power only: power divided by the rail voltage
  computed   Ohm's law on netlist values, or CV f from the datasheet's own formula
  bound      no datasheet number: a stated upper bound and the reason (field "why")
  step3      the 1V0 FPGA core, estimated in vccint.py
  unknown    the datasheet does not give the current at the operating point: typ and max are None. The row
             may carry a `floor` (the nearest figure the sheet does give, which is a lower bound) and the
             rail totals report the sum with the unknown rows left out and the sum with the floors in.

Units are mA. "typ" is the expected operating value, "max" the worst case used for the pass marks. Resistor
values and the rail voltages come from the netlist (netlist.py): the buck rails from the LMR51420 feedback
dividers (0.6 V reference, ti-lmr51420-datasheet p5), the LD39200 rails from their ADJ dividers (0.5 V,
st-ld39200-datasheet p9), the 10 V rail from the TPS7A4901 divider (1.185 V, ti-tps7a49-datasheet p6).

Run: ./run python3 analysis/31_power/currents.py [--check] [--show]   (writes sim/currents.json)
"""
import json
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
import datasheet as DS  # noqa: E402
import limits as _limits  # noqa: E402
import netlist  # noqa: E402
import vccint as _vccint  # noqa: E402

DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
CONSUMERS = DATA / "sim" / "consumers.json"
OUT = DATA / "sim" / "currents.json"

NL = netlist.read()


def rk(ref):
    """Resistance of a netlist resistor, kohm."""
    return NL.r(ref) / 1e3


VREF_LMR, VREF_LD, VREF_TPS7A = DS.LMR_VFB["typ"], DS.LD_VADJ, DS.TPS_VFB      # datasheet.py: lmr p5, ld39200 p6, tps7a49 p6
# The one TPS7A49 reference of the analysis (ana-12 step 4, audit item 6): VFB 1.185 V typ, the "feedback voltage" row of
# ti-tps7a49-datasheet p6 (table 6.5), the figure the sheet's divider equation uses (p14 equation 2, VFB(nom), and p17
# equation 5: 1.185 V). The sheet's other figures are not the divider's reference: VREF 1.188 V typ (1.176 to 1.212 V) is the
# internal reference measured at the NR/SS pin (p6 footnote 1), and "1.194 V" on p1 is the lowest settable output of the
# feature list. The +-2.5 % overall accuracy of p6 is a tolerance of VOUT about the nominal set by VFB.
TPS7A_VFB_SRC = ["ti-tps7a49-datasheet", 6, "6.5 VFB 1.185 V typ (the divider's reference, equation 2 on p14); overall output "
                                           "accuracy -2.5 to 2.5 % of VOUT (same table)"]


def vdiv(vref, top, bot):
    return vref * (1 + rk(top) / rk(bot))


# nominal rail voltages from the netlist values; 3V0 (LP5907-3.0) and 3V3D (LD39200 fixed 3.3 V) are fixed parts
V = {"1V0": vdiv(VREF_LMR, "R32", "R33"), "3V8": vdiv(VREF_LMR, "R34", "R35"),
     "5V6": vdiv(VREF_LMR, "R36", "R37"), "3V0": 3.0, "1V8": vdiv(VREF_LD, "R45", "R46"),
     "3V3A": vdiv(VREF_LD, "R47", "R48"), "3V3D": 3.3, "5V": vdiv(VREF_LD, "R43", "R44"),
     "10V": vdiv(VREF_TPS7A, "R306", "R307")}
_LIM = _limits.load()
V12_TYP = 12.0
V12_MAX = _limits.value(_LIM, "supply_max_v")             # 12.6 V, REQ-06
TX_DBM = _limits.value(_LIM, "tx_power_min_dbm")          # 24.4 dBm at the SMA, REQ-04

# LED forward voltage: the fitted part is the red KENTO KT-0603R (netlist MPN of D1-D3, D5-D7): 1.8 V min and 2.4 V
# max at 20 mA, no typical (kento-kt-0603-led-datasheet p3); typical takes the middle, the maximum current the
# lowest Vf.
VF_TYP, VF_MIN = 2.1, 1.8
LED_SRC = [("kento-kt-0603-led-datasheet", 3, "KT-0603R red: VF 1.8 min, 2.4 max at IF 20 mA (no typical on the sheet)")]

# Clock and bus assumptions used by the computed rows (stated in the notes of each row).
F_ADC = 40.0   # MHz, Y2 is 40.000 MHz (netlist value "TG2520SMN 40MHz")
C_LOAD = 10e-12  # F per output pin (pad plus a short trace and one input)


def led(v, r_k):
    return (round((v - VF_TYP) / r_k, 3), round((v - VF_MIN) / r_k, 3))


def div(v, r_k):
    """Feedback or bias divider: v volts over r_k kohm total, mA."""
    return round(v / r_k, 4)


def cvf(v, n, f_mhz, c=C_LOAD):
    """Output switching current, mA: n pins x C x V x f (the datasheet formula IDRVDD = V x CLOAD x fCLK x N)."""
    return round(n * c * v * f_mhz * 1e6 * 1e3, 2)


def pull(v, r_k):
    """Pull-up: idle high draws nothing; held low it draws V / R."""
    return 0.0, round(v / r_k, 3)


ltc2292_ovdd_typ = round(4.9 * 3.3 / 1.8, 2)     # plot value 4.9 mA at 40 Msps, OVDD 1.8 V, scaled to 3.3 V

# key: (ref, supply path). path is the consumer's path in consumers.json without its last element.
CURRENTS = []


def row(ref, path, part, how, typ, mx, src=(), why="", note="", floor=None):
    CURRENTS.append(dict(ref=ref, path=list(path), part=part, how=how, typ=typ, max=mx,
                         src=[list(s) for s in src], why=why, note=note, floor=floor))


# ---- 12 V input, after the FB11 bead: the direct loads (the bucks' input is the sum of the rails) -------
t, m = round((V12_TYP - VF_TYP) / rk("R25"), 3), round((V12_MAX - VF_MIN) / rk("R25"), 3)
row("R25", ["12V"], "R25 + LED D3 (red KT-0603R) on /power/12V", "computed", t, m, src=LED_SRC,
    why=f"(12 V - Vf) / R25; typ 12.0 V and Vf {VF_TYP} V, max {V12_MAX:g} V (REQ-06 supply_max_v) and Vf {VF_MIN} V")
row("U21", ["12V"], "TPS7A4901 ground current (IGND)", "datasheet", 0.049, 0.8,
    src=[("ti-tps7a49-datasheet", 6, "IGND 49 uA typ at IOUT 0 mA (100 uA max), 800 uA typ at 100 mA; the 100 mA row bounds it")],
    note="its load, about 2 mA, is on /10V; U21 passes its load to 12 V one for one")
row("R306", ["12V", "U21"], "R306 + R307, U21 feedback divider", "computed",
    div(V["10V"], rk("R306") + rk("R307")), div(V["10V"], rk("R306") + rk("R307")),
    src=[("ti-tps7a49-datasheet", 6, "VFB 1.185 V")],
    why=f"{V['10V']:.2f} V / (R306 + R307)")
row("U7", ["12V", "U21"], "TLV172 on /10V", "datasheet", 1.6, 2.3,
    src=[("ti-tlv172-datasheet", 9, "IQ 1.6 typ / 2.3 max mA per amplifier, IO = 0, -40 to +125 C")],
    note="one amplifier (TLV172, single)")

# ---- 1V0 ---------------------------------------------------------------------------------------
row("R32", ["1V0"], "FB divider R32 + R33", "computed", div(V["1V0"], rk("R32") + rk("R33")),
    div(V["1V0"], rk("R32") + rk("R33")),
    why="V/(R32+R33); the divider is the load of the output, no datasheet needed")
row("U30", ["1V0"], "XC7A100T-1FTG256I VCCINT + VCCBRAM", "step3", None, None,
    src=[("amd-ds181-artix7-datasheet", 5, "ICCINTQ 155 mA (-1, 1.0 V) quiescent"),
         ("amd-ds181-artix7-datasheet", 7, "ICCBRAMQ 4 mA quiescent")],
    why="static plus dynamic current depends on the design; vccint.py estimates it from the firmware repo")
row("U50", ["1V0"], "TPS3808G09 SENSE input (1V0 supervisor)", "datasheet", 0.0, 0.0017,
    src=[("ti-tps3808-datasheet", 6, "ISENSE fixed versions 1.7 uA at VSENSE 6.5 V, the highest figure on the sheet")],
    note="at 1.0 V the current is lower than the 6.5 V figure, which is taken as the maximum; typ rounded to 0")

# ---- 3V8 direct loads ---------------------------------------------------------------------------
t, m = led(V["3V8"], rk("R24"))
row("R24", ["3V8"], "R24 + LED D1 (red)", "computed", t, m, src=LED_SRC,
    why="(3V8 - Vf) / R24; Vf 2.1 V typ (middle of the 1.8 to 2.4 V range), 1.8 V for the max")
row("R34", ["3V8"], "FB divider R34 + R35", "computed", div(V["3V8"], rk("R34") + rk("R35")),
    div(V["3V8"], rk("R34") + rk("R35")), why="V/(R34+R35)")
t, m = pull(V["3V8"], rk("R104"))
row("R104", ["3V8"], "R104 pull-up on the U23 PG node (open drain, U51 RESET)", "computed", t, m,
    why="idle high draws 0; held low (U51 RESET asserted, U23 PG low) draws 3V8 / R104")
t, m = pull(V["3V8"], rk("R308"))
row("R308", ["3V8"], "R308 pull-up on the U23 EN node (U50 RESET open drain)", "computed", t, m,
    why="idle high draws 0; held low (U50 RESET asserted) draws 3V8 / R308")
row("U50", ["3V8"], "TPS3808G09 VDD", "datasheet", 0.0024, 0.005,
    src=[("ti-tps3808-datasheet", 6, "IDD 2.4 typ / 5 max uA, MR, RESET and CT open (6.5 V: 2.7 / 6 uA)")])
row("U51", ["3V8"], "TPS3808G18 VDD", "datasheet", 0.0024, 0.005,
    src=[("ti-tps3808-datasheet", 6, "IDD 2.4 typ / 5 max uA, MR, RESET and CT open (6.5 V: 2.7 / 6 uA)")])

# ---- LDO ground currents (the LDO passes load plus ground current to its supply rail) ------------
row("U20", ["3V8"], "LP5907-3.0 quiescent current at the load it carries", "datasheet", 0.25, 0.425,
    src=[("ti-lp5907-datasheet", 5, "IQ 250 typ / 425 max uA at IOUT 250 mA (VEN 1.2 V); the load here is below 250 mA"),
         ("ti-lp5907-datasheet", 5, "IG 14 uA at 0 mA, 50 uA at 100 mA (typ)")],
    note="the 250 mA row of the table bounds any load of this rail; IG at the actual load is lower")
row("U39", ["3V8"], "LP5907-3.0 ground current at about 80 to 95 mA", "datasheet", 0.05, 0.425,
    src=[("ti-lp5907-datasheet", 5, "IG 50 uA typ at IOUT 100 mA; IQ 425 uA max at 250 mA bounds it"),
         ("ti-lp5907-datasheet", 5, "IG 14 uA at 0 mA")])
for ref in ("U23", "U24", "U25"):
    p = 8 if ref == "U25" else 7
    row(ref, ["3V8"], "LD39200 ground current (IQ at 2 A, covers every load)", "datasheet", 1.0, 3.0,
        src=[("st-ld39200-datasheet", p, "IQ 1 mA typ / 3 mA max at IOUT 2 A, -40 to 125 C"
              + (" (Table 6, fixed version)" if ref == "U25" else " (Table 5, adjustable version)"))],
        note="IQ at 2 A is the largest row in the table, so it bounds every load")
row("U22", ["5V6"], "LD39200 ground current (IQ at 2 A)", "datasheet", 1.0, 3.0,
    src=[("st-ld39200-datasheet", 7, "IQ 1 mA typ / 3 mA max at IOUT 2 A, Table 5 adjustable version")])

# ---- U20 3V0 (RF bias): TRF37A73 x2, HMC431LP4, SKY65404 x2 --------------------------------------
for ref in ("U9", "U13"):
    row(ref, ["3V8", "U20"], "TRF37A73 gain block, ICC on RFOUT bias and VCC pin", "datasheet", 55, 65,
        src=[("ti-trf37a73-datasheet", 5, "Total supply current 55 typ, 65 max mA, VCC 3.3 V, PWDN low")],
        note="board supply is 3.0 V, inside the 3.0-3.45 V operating range (p4); current taken as for 3.3 V")
row("U10", ["3V8", "U20"], "HMC431LP4 VCO", "datasheet", 27, 34,
    src=[("adi-hmc431lp4-datasheet", 1, "Icc 27 mA at Vcc 3.0 V"),
         ("adi-hmc431lp4-datasheet", 3, "Typical supply current vs Vcc: 19 / 27 / 34 mA at 2.75 / 3.0 / 3.25 V")],
    note="max is the 3.25 V row of the table (the sheet gives no maximum); the rail is 3.0 V +-2 %")
for ref in ("U11", "U16"):
    row(ref, ["3V8", "U20"], "SKY65404-31 LNA: drain current plus V_ENABLE pin (tied to VCC)", "datasheet",
        round(11 + 2.3, 2), round(15 + 3.0, 2),
        src=[("skyworks-sky65404-datasheet", 3, "Drain current 10 min / 11 typ / 15 max mA at VCC 3 V, V_ENABLE 3 V"),
             ("skyworks-sky65404-datasheet", 3, "V_ENABLE current IEN_HIGH 2.3 / 3.0 mA at V_ENABLE 3 V")],
        note="IEN_HIGH row shows two values; taken as typ 2.3 and max 3.0 (the order of the Min/Typ/Max columns "
             "is not readable in the text layer)")

# ---- U23 1V8: FPGA VCCAUX ----------------------------------------------------------------------
row("R45", ["3V8", "U23"], "FB divider R45 + R46", "computed", div(V["1V8"], rk("R45") + rk("R46")),
    div(V["1V8"], rk("R45") + rk("R46")), why="V/(R45+R46)")
_rpt = _vccint.parse(_vccint.RPT.read_text())
_aux, _adc = _rpt["vccaux"], _rpt["vccadc"]
_aux_max = 36 + round(_aux["dynamic_mA"] * _vccint.K_TOGGLE)    # DS181 ICCAUXQ + the report's dynamic x K_TOGGLE
row("U30", ["3V8", "U23"], "XC7A100T VCCAUX + VCCADC (both 1.8 V)", "datasheet",
    _aux["total_mA"] + _adc["total_mA"], _aux_max + _adc["total_mA"],
    src=[("amd-ds181-artix7-datasheet", 6, "ICCAUXQ 36 mA, XC7A100T -1 (quiescent, the static term of the max)"),
         ("amd-ds181-artix7-datasheet", 8, "Table 6: ICCAUXMIN = ICCAUXQ + 40 mA = 76 mA at power-on (below the max here)")],
    note=f"typ is the Vivado routed power report of the firmware (sim/fw_power_routed.rpt): Vccaux {_aux['total_mA']} mA "
         f"({_aux['dynamic_mA']} dynamic) + Vccadc {_adc['total_mA']} mA; max is DS181 ICCAUXQ 36 mA + the report's "
         f"VCCAUX dynamic x {_vccint.K_TOGGLE:g} (the K_TOGGLE of vccint.py) + the Vccadc figure; the report has "
         "confidence Low, the report of the final design replaces both")
row("U51", ["3V8", "U23"], "TPS3808G18 SENSE input (1V8 supervisor)", "datasheet", 0.0, 0.0017,
    src=[("ti-tps3808-datasheet", 6, "ISENSE fixed versions 1.7 uA at VSENSE 6.5 V, the highest figure on the sheet")],
    note="at 1.8 V the current is lower than the 6.5 V figure, which is taken as the maximum; typ rounded to 0")

# ---- U24 3V3A: ADF4158, LT6232 --------------------------------------------------------------------
row("R47", ["3V8", "U24"], "FB divider R47 + R48", "computed", div(V["3V3A"], rk("R47") + rk("R48")),
    div(V["3V3A"], rk("R47") + rk("R48")), why="V/(R47+R48)")
row("U1", ["3V8", "U24"], "ADF4158 AVDD + DVDD + SDVDD (pins 6,7,8,18,19)", "datasheet", 23, 32,
    src=[("adi-adf4158-datasheet", 4, "Power supplies IDD 23 typ / 32 max mA")])
row("U45", ["3V8", "U24"], "LT6232 quad op amp, 4 x supply current per amplifier", "datasheet",
    round(4 * 3.15, 2), round(4 * 4.4, 2),
    src=[("adi-lt6232-datasheet", 4, "IS 3.15 typ / 3.5 max mA per amplifier at 25 C, VS 3.3 V and 5 V"),
         ("adi-lt6232-datasheet", 6, "IS 4.4 mA max per amplifier over -40 to 85 C")],
    note="LT6232 is the quad (p1); all four amplifiers draw supply current whether used or not. max uses the "
         "-40 to 85 C figure (the fitted LT6232CGN is the commercial grade, specified 0 to 70 C: a finding of the audit)")

# ---- U25 3V3D --------------------------------------------------------------------------------------
row("J2", ["3V8", "U25"], "J2 2x8 header, pins 13 and 15 (3V3D out)", "bound", 0.0, 100.0,
    why="a header pin: the design does not say what is plugged in, and no datasheet of a connector gives a load. "
        "100 mA is a stated allowance (about 5 % of the LD39200 2 A rating); anything above is the user's to set. "
        "open item for the report")
for ref in ("R14", "R112", "R117", "R118", "R72", "R73"):
    t, m = pull(V["3V3D"], rk(ref))
    row(ref, ["3V8", "U25"], f"{ref} pull-up to 3V3D", "computed", t, m,
        why=f"idle high draws 0; held low draws 3V3D / {ref}")
t, m = led(V["3V3D"], rk("R111"))
row("R111", ["3V8", "U25"], "R111 + LED D2 (red)", "computed", t, m, src=LED_SRC,
    why="(3V3D - Vf) / R111; Vf 2.1 V typ, 1.8 V for the max")
row("U6", ["3V8", "U25"], "PL133-37 clock buffer, 3 outputs at 40 MHz", "datasheet",
    round(1.2 * F_ADC / 25, 2), round(1.2 * F_ADC / 25 + cvf(3.3, 3, F_ADC, 15e-12), 2),
    src=[("microchip-pl133-37-datasheet", 3, "IDD dynamic 1.2 mA at VDD 3.3 V, 25 MHz, no load; test load 15 pF")],
    note="typ scales the no-load current to 40 MHz (Y2 frequency); max adds 3 outputs x 15 pF x 3.3 V x 40 MHz. "
         "The sheet gives no maximum")
row("Y2", ["3V8", "U25"], "Epson TG2520SMN 40 MHz TCXO (X1G0054210307)", "datasheet", 2.0, 2.0,
    src=[("epson-tg2520smn-datasheet", 5, "Icc 1.8 mA max for 26 to 40 MHz, 2.0 mA max for 40 to 50 MHz"),
         ("epson-tg2520smn-datasheet", 1, "Current consumption 1.8 mA max in the electrical table")],
    note="the sheet gives a maximum only; 40.000 MHz sits on the edge of two rows, so the larger (2.0 mA) is "
         "taken for both typ and max")
row("U8", ["3V8", "U25"], "LTC2292 OVDD (pins 32, 49), 24 outputs", "datasheet", ltc2292_ovdd_typ,
    cvf(3.3, 24, F_ADC),
    src=[("adi-ltc2293-2292-2291-datasheet", 9, "LTC2292 IOVDD vs sample rate: 4.9 mA at 40 Msps, OVDD 1.8 V (plot read)")],
    note="typ is the plot value scaled by 3.3/1.8; max is the CV f bound, 24 pins x 10 pF x 3.3 V x 40 MHz "
         "(IDRVDD = V x CLOAD x fCLK x N, every pin toggling every cycle); the LTC2292 sheet gives no maximum for IOVDD")
row("U30", ["3V8", "U25"], "XC7A100T VCCO, 5 banks (0, 14, 15, 34, 35) all on 3V3D", "datasheet",
    round(4 + cvf(3.3, 8, 30.0), 2), 4 + 40 * 5,
    src=[("amd-ds181-artix7-datasheet", 5, "ICCOQ 4 mA quiescent, XC7A100T"),
         ("amd-ds181-artix7-datasheet", 8, "Table 6: ICCOMIN = ICCOQ + 40 mA per bank; 5 banks = 204 mA"),
         ("amd-xc7a100t-ftg256-pinout", 1, "VCCO pins of banks 0, 14, 15, 34, 35 are the 3V3D pins of U30")],
    note="typ adds 8 output pins x 10 pF x 3.3 V x 30 MHz (the FT2232H FIFO bus) to ICCOQ; max is the per-bank "
         "power-on current, which bounds the running value")
row("U32", ["3V8", "U25"], "93LC46B EEPROM", "datasheet", 0.001, 2.0,
    src=[("microchip-93lc46b-datasheet", 3, "ICC write 2 mA max, read 1 mA max (VCC 5.5 V, 3 MHz); standby 1 uA max")],
    note="the EEPROM is read at USB enumeration; typ is the standby current")
row("U33", ["3V8", "U25"], "FT2232H: core 1.8 V from VREGIN 3.3 V, plus VCCIO", "datasheet",
    round(70 + cvf(3.3, 8, 30.0), 2), round(150 + cvf(3.3, 8, 30.0), 2),
    src=[("ftdi-ft2232h-datasheet", 47, "Icc1 70 mA normal operation (VCORE, from the internal regulator); "
                                       "Ireg 150 mA regulator current (the most it can supply)")],
    note="the core current comes through the internal regulator from the 3.3 V pin, so it loads 3V3D one for one; "
         "I/O adds 8 pins x 10 pF x 3.3 V x 30 MHz; max replaces Icc1 with Ireg (the sheet gives no maximum for Icc1)")
row("U40", ["3V8", "U25"], "W25Q128JV flash", "datasheet", 0.01, 25.0,
    src=[("winbond-w25q128jv-datasheet", 63, "ICC1 standby 10 uA typ; ICC3 read 8 / 15 mA at 50 MHz; "
                                             "ICC4-7 program and erase 20 / 25 mA")],
    note="typ is standby after FPGA configuration; max is a program or erase cycle, which a running radar does not issue")

# ---- U39 3V0 (ADC analog) -----------------------------------------------------------------------
row("R91", ["3V8", "U39"], "R91 + R92 MODE divider", "computed", div(3.0, rk("R91") + rk("R92")),
    div(3.0, rk("R91") + rk("R92")),
    why="3V0 / (R91+R92), a standing divider (sets MODE to 2/3 VDD)")
row("U8", ["3V8", "U39"], "LTC2292 VDD (pins 7, 10, 18, 63) + SENSE/MODE leakage", "datasheet", DS.LTC_IVDD["typ"], DS.LTC_IVDD["max"],
    src=[("adi-ltc2293-2292-2291-datasheet", 5, "IVDD supply current, both ADCs at fS(MAX) 40 MHz: 78 typ / 95 max mA"),
         ("adi-ltc2293-2292-2291-datasheet", 3, "input leakage 1 to 3 uA (MODE, analog inputs)")],
    note="pin leakage is microamps and not added")

# ---- U22 5V ---------------------------------------------------------------------------------------
t, m = led(V["5V6"], rk("R27"))
row("R27", ["5V6"], "R27 + LED D7 (red)", "computed", t, m, src=LED_SRC,
    why="(5V6 - Vf) / R27; Vf 2.1 V typ, 1.8 V for the max")
row("R36", ["5V6"], "FB divider R36 + R37", "computed", div(V["5V6"], rk("R36") + rk("R37")),
    div(V["5V6"], rk("R36") + rk("R37")), why="V/(R36+R37)")
row("R43", ["5V6", "U22"], "FB divider R43 + R44", "computed", div(V["5V"], rk("R43") + rk("R44")),
    div(V["5V"], rk("R43") + rk("R44")), why="V/(R43+R44)")
row("R49", ["5V6", "U22"], "R49 from 5VF to U29 VSET", "bound", 0.0, round(V["5V"] / rk("R49"), 2),
    why="the ADL5802 sheet gives no VSET pin current (VSET is a bias control node, p6). Bound: 5 V / R49, "
        "the current if the pin sat at ground; typ 0")
for ref in ("R51", "R52", "R53", "R54"):
    row(ref, ["5V6", "U22"], "49.9 ohm IF output pull-up to 5VF", "datasheet", 0.0, 0.0,
        src=[("adi-adl5802-datasheet", 4, "note 2: supply is applied through the IF pull-ups; the 220/300 mA "
                                          "quiescent current of U29 includes the output pull-up current")],
        note="counted in U29, not again here")
row("U1", ["5V6", "U22"], "ADF4158 VP, charge-pump supply (pin 22)", "bound", 0.0, 5.0,
    src=[("adi-adf4158-datasheet", 4, "charge pump ICP high value 5 mA with RSET 5.1 kohm; no VP supply current is given")],
    why="the sheet lists no VP current; the pump sources at most ICP, 5 mA, only while correcting phase error "
        "(about 0 mA locked). typ 0, max 5 mA")
row("U14", ["5V6", "U22"], "QPA9501 PA, VCC1+VCC2+VCC3, at the required TX power", "unknown", None, None,
    floor=dict(typ=DS.QPA_FLOOR["typ_mA"], max=DS.QPA_FLOOR["max_mA"], at_dbm=DS.QPA_FLOOR["at_dbm"],
               src=[["qorvo-qpa9501-datasheet", 2, "Icc operating current at Pout = 22 dBm average: 450 min / 520 typ / "
                                                    "650 max mA, VCC 5.0 V, 25 C; Icq 250 / 350 / 450 mA with no RF"]]),
    src=[("qorvo-qpa9501-datasheet", 2, "Icc 450 / 520 / 650 mA at Pout = 22 dBm average (20 MHz LTE, PAR 9.5 dB); "
                                      "no figure at any other output power")],
    why=f"the required TX power is {TX_DBM:g} dBm at the SMA (REQ-04, tx_power_min_dbm), about 25.5 dBm at the PA output; "
        "the QPA9501 datasheet gives the supply current only at 22 dBm average, a modulated signal 3.4 dB below the "
        "needed level and a different crest factor from a chirp. The current at the required power is not on file: "
        "the 22 dBm row (520 typ / 650 max mA) is a floor, not a bound",
    note="rail totals are reported without this row and with its 22 dBm floor; a figure at the required power needs "
         "the vendor's data or a bench measurement (a finding of ana-01)")
row("U29", ["5V6", "U22"], "ADL5802 mixer, VPOS pins 6, 13, 24", "datasheet", 220, 300,
    src=[("adi-adl5802-datasheet", 3, "power interface: quiescent current 220 typ / 300 max mA, 5 V")],
    note="the row shows two values (220 and 300); read as typ and max")


# -----------------------------------------------------------------------------------------------------------
def key(c):
    return (c["ref"], tuple(c["path"][:-1]))


def flat(consumers):
    for c in consumers:
        yield c
        yield from flat(c.get("children", []))


def table(data):
    """Consumer rows with their currents; returns (rows, problems)."""
    rows, problems = [], []
    byk = {}
    for r in CURRENTS:
        byk.setdefault((r["ref"], tuple(r["path"])), []).append(r)
    used = set()
    for rail, rd in data["rails"].items():
        for c in flat(rd["consumers"]):
            k = key(c)   # an LDO's row is its ground current, filed under the rail that feeds it
            hit = byk.get(k, [])
            if len(hit) != 1:
                problems.append(f"{rail} {c['ref']} path {k[1]}: {len(hit)} rows")
                continue
            used.add(id(hit[0]))
            rows.append(dict(rail=rail, **{kk: hit[0][kk] for kk in
                                           ("ref", "path", "part", "how", "typ", "max", "src", "why", "note", "floor")},
                             role=c["role"], mpn=c.get("mpn", ""), children=bool(c.get("children"))))
    for k, hits in byk.items():
        for h in hits:
            if id(h) not in used:
                problems.append(f"row {h['ref']} {h['path']} matches no consumer of the netlist")
    whatif.scale_rows(rows)                 # `--set load.U14=+20%` for one run (ana-12 step 7); a no-op otherwise
    return rows, problems


def manifest_ids():
    m = yaml.safe_load(open(ROOT / "datasheets" / "manifest.yaml"))
    return {e["id"] for e in m["entries"]}


def check(data):
    ids = manifest_ids()
    rows, problems = table(data)
    assert not problems, problems
    for r in rows:
        where = f"{r['ref']} {r['path']}"
        assert r["how"] in ("datasheet", "power/V", "computed", "bound", "step3", "unknown"), where
        if r["how"] in ("step3", "unknown"):
            assert r["typ"] is None and r["max"] is None and r["src"], where
            if r["how"] == "step3":
                assert r["ref"] == "U30", where
            else:
                assert r["why"] and r["floor"], f"{where}: an unknown current states why and the nearest figure"
            continue
        assert r["typ"] is not None and r["max"] is not None and 0 <= r["typ"] <= r["max"], where
        if r["how"] in ("datasheet", "power/V"):
            assert r["src"], f"{where}: a datasheet current needs a manifest id and page"
        else:
            assert r["why"], f"{where}: a {r['how']} current states its reason"
        for sid, page, what in r["src"]:
            assert sid in ids, f"{where}: {sid} is not in datasheets/manifest.yaml"
            assert isinstance(page, int) and page >= 1 and what, where
    for r in rows:
        if r["floor"]:
            for sid, page, what in r["floor"]["src"]:
                assert sid in ids and isinstance(page, int), r["ref"]
    return True


def total(rows, rail, which, floor=False):
    """Sum on a rail: every consumer row once (LDO children included), mA. Unknown rows count 0, or their floor."""
    s = 0.0
    for r in rows:
        if r["rail"] != rail:
            continue
        v = r[which]
        if v is None and floor and r["floor"]:
            v = r["floor"][which]
        s += v or 0
    return round(s, 3)


def show(data):
    rows, _ = table(data)
    for rail in ("12V", "1V0", "3V8", "5V6"):
        extra = " (without the VCCINT estimate of vccint.py)" if rail == "1V0" else \
            " (PA at its 22 dBm floor: %s mA typ, %s max)" % (total(rows, rail, "typ", True), total(rows, rail, "max", True)) \
            if rail == "5V6" else ""
        print(f"  {rail}: typ {total(rows, rail, 'typ')} mA  max {total(rows, rail, 'max')} mA{extra}")
        for r in rows:
            if r["rail"] == rail:
                p = "/".join(r["path"][1:]) or "-"
                t = "n/a" if r["typ"] is None else f"{r['typ']:8.3f}"
                m = "n/a" if r["max"] is None else f"{r['max']:8.3f}"
                print(f"    {r['ref']:5} {p:7} {r['how']:9} {t:>8} {m:>8}  {r['part'][:60]}")


def build():
    data = json.load(open(CONSUMERS))
    rows, problems = table(data)
    out = {"source": "analysis/31_power/currents.py; consumers from sim/consumers.json; mA",
           "tx_power_dbm_at_sma": TX_DBM, "voltages_v": V, "rows": rows, "problems": problems,
           "totals_mA": {rail: {w: dict(known=total(rows, rail, w), with_floor=total(rows, rail, w, True))
                                for w in ("typ", "max")} for rail in ("12V", "1V0", "3V8", "5V6")}}
    return data, out


def headlines(d):
    out = []
    for rail, w in d["totals_mA"].items():
        out += [(f"{rail}: typical, known rows", w["typ"]["known"], "mA"), (f"{rail}: typical, PA at its floor", w["typ"]["with_floor"], "mA"),
                (f"{rail}: maximum, known rows", w["max"]["known"], "mA"), (f"{rail}: maximum, PA at its floor", w["max"]["with_floor"], "mA")]
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    cons = {}

    def build_():
        cons["data"], out = build()
        return out

    return whatif.run(a, name="currents", here=HERE, build=build_, check=lambda d: check(cons["data"]), headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d)}, show=lambda d: show(cons["data"]))


if __name__ == "__main__":
    sys.exit(main())
