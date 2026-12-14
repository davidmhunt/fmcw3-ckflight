"""ana-01 step 5: the temperature audit of every fitted BOM line of the 2-RX board, and the local temperature of every part.

Inputs (read when it builds, never typed): the 2-RX netlist (netlist.py), parts/final_parts.csv (the BOM lines: board 2rx, fitted
yes), parts/decisions.csv (per refdes: voltage, dielectric, tolerance), the model of step 4 (thermal.py: the board-copper plate,
the part powers, sim/thermal_geom.json) and the position of every footprint (sim/part_positions.json, read once from
kicad/fmcw3.kicad_pcb with pcbnew: `./run --native python3 -I analysis/31_power/temperature_audit.py --geom`).

Outputs
  temperature_audit.csv   one row per BOM line (2-RX): the rated operating range with its source (datasheet id and PDF page,
                          or `jlc` where the JLC attribute is the only rating on file, or `none`), the local temperature of the
                          hottest and coldest refdes of the line, whether each is inside the range, and per class
                            capacitor  dielectric class, its temperature limit and change, rated against applied voltage
                            resistor   power against the rating at the local temperature, TCR, and the shift of the dividers and
                                       the current-setting resistors that set a voltage or a current
                            inductor, bead   current rating at the local temperature against the DC current
  local_temperature.csv   per refdes: t_local_min_c and t_local_max_c (read by bucks.py, regulators.py and the later analyses),
                          and the cases they come from.

Local temperature (the user, 2026-12-03): ambient plus the board's heating plus the part's own heating.
  t_local_max_c = ambient maximum (70 C) + the rise at the part in the WORST case of thermal.py (maximum powers, L2 and L5 copper
                  only, h = 10 W/m^2 K).
  t_local_min_c = ambient minimum (0 C): the board is switched on at that temperature and no heating has built up yet, so the
                  part is at the ambient (t_goal_min_c = -40 C likewise). The cold corner of every later check is this number.
  t_local_typ_min_c = 0 C + the rise at the part in the TYPICAL case (steady state at the cold ambient; informational, t_goal_typ_min_c
                  at -40 C).
  The rise is linear in the ambient (constant film coefficient), so the ambient enters as an addend.
  A part of the hot list of thermal.py (PARTS) takes its junction temperature (self heating included); every other part takes the
  plate temperature at its position (board average plus every hot part's coupling at its distance): the self heating of a part
  that is not in the hot list is not in the number (each dissipates under 0.25 W; stated in the README).

Verdicts per line, three ways, so the reader sees what causes each: `ambient only` (the part at the ambient, no board heating),
`typical` (typical rise at 70 C) and `worst` (worst-case rise at 70 C); the ambient-only case is also given at the goal -40 and
85 C. The cold side of every verdict is the ambient minimum, 0 C, with no heating: the board is switched on at that temperature,
and a part that is only inside its range with the typical rise added would be outside at switch-on. A part is judged against its rating of the kind its sheet states: a junction range against the junction
temperature (the plate temperature for a part with no self heating in the model), an ambient or operating range against the
plate temperature. A hot part is also judged against the junction limit of thermal.py.

Run
  ./run --native python3 -I analysis/31_power/temperature_audit.py --geom   positions (needs pcbnew), writes sim/part_positions.json
  ./run python3 analysis/31_power/temperature_audit.py [--check] [--show]    writes (or checks) the two CSV files
"""
import argparse
import csv
import io
import json
import math
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__, extra=(("--geom", "read the footprint positions with pcbnew (needs ./run --native python3 -I)"),))
import datasheet as DSH  # noqa: E402   (the constants of datasheet.py; DS below is the string "datasheet")
import limits as _limits  # noqa: E402
import netlist as N  # noqa: E402

PCB = ROOT / "kicad" / "fmcw3.kicad_pcb"
DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
POS = DATA / "sim" / "part_positions.json"
OUT_AUDIT = DATA / "temperature_audit.csv"
OUT_LOCAL = DATA / "local_temperature.csv"
FINAL = ROOT / "parts" / "final_parts.csv"
DECISIONS = ROOT / "parts" / "decisions.csv"

# The ambient range is read from the limits (REQ-05: ambient_cold_c, ambient_hot_c and their goal values), never typed: it was
# typed here (0, 70, -40, 85) until ana-12 step 7, so a changed requirement or `--set ambient=85` left the audit behind.
_LIM = _limits.load()
T_COLD, T_HOT = float(_limits.value(_LIM, "ambient_cold_c")), float(_limits.value(_LIM, "ambient_hot_c"))
T_COLD_GOAL, T_HOT_GOAL = float(_limits.value(_LIM, "ambient_cold_c", True)), float(_limits.value(_LIM, "ambient_hot_c", True))

# ------------------------------------------------------------------------------------------------ ratings (datasheets)
# mpn -> (t_min, t_max, kind, source id, PDF page, basis, grade, what the number is). kind: ambient (TA), junction (TJ),
# operating (the part's own temperature: passives, connectors), case. basis: datasheet | jlc (the JLC attribute, no sheet on file
# for the number) | none. Pages are PDF page numbers of the file in datasheets/manifest.yaml (not the printed page numbers).
DS = "datasheet"
RATINGS = {
    # ---- integrated circuits
    "ADF4158CCPZ-RL7": (-40, 125, "ambient", "adi-adf4158-datasheet", 35, DS, "industrial (C version)",
                        "Ordering Guide: ADF4158CCPZ-RL7 -40 to +125 C; p7 absolute maximum, Tj 150 C"),
    "ADL5802ACPZ-R7": (-40, 85, "ambient", "adi-adl5802-datasheet", 5, DS, "industrial", "operating temperature range; Tj max 150 C"),
    "HMC431LP4E": (-40, 85, "ambient", "adi-hmc431lp4-datasheet", 3, DS, "industrial", "operating temperature"),
    "LTC2292IUP#PBF": (-40, 85, "ambient", "adi-ltc2293-2292-2291-datasheet", 2, DS, "industrial (I)",
                       "LTC2292I -40 to 85 C; TJMAX 125 C is the junction limit of thermal.py"),
    "LT6232CGN#PBF": (0, 70, "ambient", "adi-lt6232-datasheet", 3, DS, "commercial (C)",
                      "ordering table: LT6232CGN specified 0 to 70 C (the I grade is -40 to 85 C); p2: operating -40 to 85 C, "
                      "performance guaranteed only over the specified range"),
    "QPA9501TR13": (-40, 105, "ambient", "qorvo-qpa9501-datasheet", 2, DS, "industrial",
                    "recommended operating TAMB -40 to +105 C; Tj 170 C for more than 10^6 hours"),
    "SKY65404-31": (-40, 85, "ambient", "skyworks-sky65404-datasheet", 2, DS, "industrial", "operating temperature"),
    "TRF37A73IDSGR": (-40, 125, "junction", "ti-trf37a73-datasheet", 4, DS, "industrial", "operating junction temperature -40 to 125 C"),
    "TLV172IDCKT": (-40, 125, "ambient", "ti-tlv172-datasheet", 7, DS, "extended", "specified temperature range"),
    "LMR51420YFDDCR": (-40, 150, "junction", "ti-lmr51420-datasheet", 4, DS, "industrial", "operating junction temperature"),
    "LP5907MFX-3.0/NOPB": (-40, 85, "ambient", "ti-lp5907-datasheet", 4, DS, "industrial",
                           "recommended TA -40 to 85 C (TJ -40 to 125 C; the maximum ambient is derated with the dissipation, note 3)"),
    "TPS7A4901DGNR": (-40, 125, "junction", "ti-tps7a49-datasheet", 5, DS, "industrial", "operating junction temperature"),
    "TPS3808G09DBVR": (-40, 125, "junction", "ti-tps3808-datasheet", 5, DS, "industrial", "operating junction temperature"),
    "TPS3808G18DBVR": (-40, 125, "junction", "ti-tps3808-datasheet", 5, DS, "industrial", "operating junction temperature"),
    "LD39200DPUR": (-40, 125, "junction", "st-ld39200-datasheet", 5, DS, "industrial", "TJ-OP operating junction temperature"),
    "LD39200PU33R": (-40, 125, "junction", "st-ld39200-datasheet", 5, DS, "industrial", "TJ-OP operating junction temperature"),
    "XC7A100T-1FTG256I": (-40, 100, "junction", "amd-ds181-artix7-datasheet", 3, DS, "industrial (I)",
                          "Tj operating range for industrial (I) devices; absolute maximum 125 C (p2)"),
    "93LC46BT-I/OT": (-40, 85, "ambient", "microchip-93lc46b-datasheet", 1, DS, "industrial (I)", "industrial -40 to +85 C"),
    "FT2232HL-REEL": (-40, 85, "ambient", "ftdi-ft2232h-datasheet", 47, DS, "industrial",
                      "ambient operating temperature (power applied); TJ -40 to 125 C (p49)"),
    "W25Q128JVPIQ": (-40, 85, "ambient", "winbond-w25q128jv-datasheet", 61, DS, "industrial", "operating ambient, industrial"),
    "PL133-37TI-R": (-40, 85, "ambient", "microchip-pl133-37-datasheet", 3, DS, "industrial (TI-R)",
                     "ambient operating -40 to 85 C 'guaranteed by design; parts are tested to commercial grade only' (p3)"),
    # ---- passive RF and clock parts
    "PAT1220-C-6DB-T5": (-55, 125, "operating", "pat1220-attenuator-datasheet", 1, DS, "military range", "operating temperature"),
    "YAT-3A+": (-40, 85, "case", "minicircuits-yat-3a-datasheet", 2, DS, "industrial",
                "operating case temperature; RF power derates linearly from 2 W at 25 C to 1 W at 85 C"),
    "5400BL15B0050001E": (-40, 85, "operating", "johanson-5400bl15b0050001e-datasheet", 1, DS, "industrial", "operating temperature"),
    "X1G0054210307": (-40, 85, "operating", "epson-tg2520smn-datasheet", 1, DS, "industrial", "operating temperature range T_use"),
    "ABM10-167-12.000MHZ-T3": (-10, 60, "operating", "abracon-abm10-datasheet", 1, DS, "consumer",
                               "the sheet's standard operating temperature (-10 to +60 C) 'see options'; the sheet does not decode "
                               "'167'; JLC lists -40 to +85 C for C1985295"),
    # ---- connectors, switch, LED
    "DM3BT-DSF-PEJS": (-25, 85, "operating", "dk-dm3bt-dsf-pejs", 2, DS, "consumer", "operating temperature (includes the rise by current)"),
    "PJ-102AH": (-25, 85, "operating", "cui-pj-102ah-datasheet", 1, DS, "consumer", "operating temperature"),
    "KT-0603R": (-40, 85, "operating", "kento-kt-0603-led-datasheet", 3, DS, "industrial", "Topr operating temperature range"),
    "USB4105-GF-A": (-40, 85, "operating", "gct-usb4105-datasheet", 2, DS, "industrial", "4.4 operating temperature range"),
    "2.54-2*8PPin": (-55, 105, "operating", "jlc:C68234", None, "jlc", "industrial",
                     "JLC attribute (the sheet on file, boomele-2-54-2x8-header-datasheet, states no temperature)"),
    "B3U-1000P": (-25, 70, "ambient", "dk-b3u-1000p", 1, DS, "consumer", "ambient operating -25 to +70 C"),
    "CONSMA003.062": (-65, 165, "operating", "dk-consma003.062", 2, DS, "military range", "Table II temperature range"),
    # ---- inductors and beads
    "BLM18PG181SN1D": (-55, 125, "operating", "murata-blm18pg181sn1d-datasheet", 1, DS, "industrial",
                       "operating temperature range; rated current 1500 mA at 85 C and 1000 mA at 125 C (p1), derated linearly (p4)"),
    "BLM18KG221SN1D": (None, None, "none", "none", None, "none", "unknown",
                       "no datasheet on file (the BLM18KG family page of the BLM18PG sheet lists 70 to 121 ohm TN1D parts, not the "
                       "221 ohm SN1D) and the JLC attribute (C88980) gives 2.2 A, no temperature"),
    "MPZ2012S101AT000": (-55, 125, "operating", "tdk-mpz2012s101a-datasheet", 1, DS, "industrial",
                         "operating temperature range; rated current 4 A to 85 C, derated to 2 A at 125 C (graph, p1)"),
    "LQW15AN9N9J80D": (-55, 125, "operating", "dk-lqw15an9n9j80d", 1, DS, "industrial",
                       "operating temperature range; rated current 1400 mA (p6), 100 % to 85 C and 50 % at 125 C (p8)"),
    "MLG1005S0N6BT000": (-55, 125, "operating", "dk-mlg1005s0n6bt000", 1, DS, "industrial",
                         "operating temperature range; rated current 1000 mA (p2); no derating curve in the sheet"),
    "CMI201209U2R2KT": (-40, 85, "operating", "dk-cmi201209u2r2kt", 7, DS, "industrial",
                        "operating temperature (reliability table); the rated current 50 mA is the JLC attribute (C1043)"),
    "APS0650M330A": (-40, 125, "operating", "coilank-aps-series-datasheet", 1, DS, "industrial",
                     "operating temperature range including the self temperature rise; Irms 2.32 A (rise 40 C) and Isat 3.53 A "
                     "typical (p6)"),
}
# capacitor classes: (t_min, t_max, change over the whole range, text)
CAP_CLASS = {"X5R": (-55, 85, "+-15 %"), "X7R": (-55, 125, "+-15 %"), "C0G": (-55, 125, "0 +-30 ppm/C")}
# the PDF page that states each capacitor's class range (Samsung sheets p2 'Temperature Characteristics', Murata GJM/GRM 222 p2,
# Walsin 0402CG p5); GRM1555C1H103J and C1H221J: the 288-page Murata catalogue on file lists the parts on p80 and gives no class
# table, so the same series' sheet (GRM1555C1H222GA01D, 0402 C0G 50 V) is cited
CAP_SHEET = {
    "CL05B104KO5NNNC": ("dk-cl05b104ko5nnnc", 2), "CL05C100JB5NNNC": ("dk-cl05c100jb5nnnc", 2),
    "GRM1555C1H103JE01D": ("dk-grm1555c1h222ga01d", 2), "GRM1555C1H222GA01D": ("dk-grm1555c1h222ga01d", 2),
    "CL10A105KB8NNNC": ("dk-cl10a105kb8nnnc", 2), "GRM1555C1H221JA01D": ("dk-grm1555c1h222ga01d", 2),
    "CL10B105KA8NNNC": ("dk-cl10b105ka8nnnc", 2), "CL10B225KP8NNNC": ("dk-cl10b225kp8nnnc", 2),
    "CL21A106KAYNNNE": ("dk-cl21a106kaynnne", 2), "CL05B103KB5NNNC": ("dk-cl05b103kb5nnnc", 2),
    "0402CG5R0C500NT": ("dk-0402cg5r0c500nt", 5), "0402CG180J500NT": ("dk-0402cg180j500nt", 5),
    "GJM1555C1HR50WB01D": ("dk-gjm1555c1hr50wb01d", 2), "CL05A474KP5NNNC": ("dk-cl05a474kp5nnnc", 2),
    "0402CG101J500NT": ("dk-0402cg101j500nt", 5), "CL10A475KO8NNNC": ("dk-cl10a475ko8nnnc", 2),
    "CL32A107MPVNNNE": ("dk-cl32a107mpvnnne", 2), "CL31A476MPHNNNE": ("dk-cl31a476mphnnne", 2),
    "0402CG150J500NT": ("dk-0402cg150j500nt", 5),
}
# resistors (Uniroyal thick film, the sheet of each MPN is the same document): range -55 to +155 C (p5 table 7), power rating at
# 70 C by size (p4: 0402 1/16 W, 0603 1/10 W) derated linearly to zero at 155 C (p5 figure 1), TCR by value (p6: 1 to 10 ohm
# +-200 ppm/C, above 10 ohm +-100 ppm/C); 0 ohm jumper: 1 A rated current (p5)
R_RANGE = (-55.0, DSH.R_T_MAX_C)
R_P70 = {"0402": 1 / 16, "0603": 1 / 10}
R_TCR_PPM = lambda ohm: None if ohm == 0 else (200.0 if ohm <= 10 else 100.0)  # noqa: E731
R_I_JUMPER = 1.0
JLC_R = {"0402WGF1503TCE", "0402WGF2002TCE"}       # no sheet of their own on file (R306, R307): the series' sheet (any value) applies
F_JLC_SERIES = "dk-0402wgf1001tce"                  # the Uniroyal series sheet of the same document


def _fam(ref):
    m = re.match(r"([A-Za-z]+)", ref)
    return m.group(1)


# ------------------------------------------------------------------------------------------------ BOM lines
def _norm_mpn(mpn):
    return re.sub(r"\s+\(.*\)$", "", mpn).strip()


def lines(nl=None):
    """The fitted 2-RX BOM lines of parts/final_parts.csv: dict(refs, role, mpn, ...), in file order."""
    out = []
    with open(FINAL, newline="") as f:
        for r in csv.DictReader(f):
            if r["board"] == "2rx" and r["fitted"] == "yes":
                out.append(dict(refs=r["refs"].split(";"), role=r["role"], mpn=_norm_mpn(r["chosen_mpn"]), mfr=r["manufacturer"],
                                lcsc=r["lcsc"], raw_mpn=r["chosen_mpn"]))
    return out


def decisions():
    """parts/decisions.csv by refdes; a refdes added after that file was made (C308, C309, R306 to R308, U50, U51: the par-19/F1
    changes) takes the row of another refdes with the same MPN."""
    with open(DECISIONS, newline="") as f:
        rows = list(csv.DictReader(f))
    by = {r["ref"]: r for r in rows}
    by_mpn = {}
    for r in rows:
        by_mpn.setdefault(r["MPN"], r)

    class _Dec(dict):
        def __missing__(self, ref):
            for ln in lines():
                if ref in ln["refs"] and ln["mpn"] in by_mpn:
                    return by_mpn[ln["mpn"]]
            raise KeyError(ref)
    return _Dec(by)


def line_class(line):
    ref0 = line["refs"][0]
    fam = _fam(ref0)
    if line["mpn"] in ("(no part)",):
        return "mechanical"
    if fam == "C":
        return "capacitor"
    if fam == "R":
        return "resistor"
    if fam == "FB":
        return "bead"
    if fam == "L":
        return "inductor"
    if fam == "D":
        return "led"
    if fam in ("CON", "J", "SW", "P") or "SMA" in line["role"]:
        return "connector"
    if fam == "Y":
        return "crystal-oscillator"
    if line["mpn"] in ("PAT1220-C-6DB-T5", "YAT-3A+", "5400BL15B0050001E"):
        return "rf-passive"
    return "ic"


# ------------------------------------------------------------------------------------------------ rails and voltages
RAIL_OUT = {"/1V0": "U17", "/3V8": "U18", "/power/5V6": "U19", "/5V": "U22", "/1V8": "U23", "/3V3A": "U24", "/3V3D": "U25",
            "/3V0": "U20", "/fpga/adc/3V0": "U39", "/10V": "U21"}
USB_VBUS_NET, USB_VBUS_MAX_V = "/fpga/usb/USB_5V", 5.25       # USB 2.0 specification: VBUS 4.75 to 5.25 V
BUCK_NET = {"U17": "1V0", "U18": "3V8", "U19": "5V6"}
BUCK_INDUCTOR = {"U17": "L5", "U18": "L6", "U19": "L7"}


def _sim(name):
    return json.loads((DATA / "sim" / name).read_text())


def rail_max_voltages():
    """Highest voltage of each supply net, V (the maximum corner of regulators.py and bucks.py; the 12 V input at its limit)."""
    regs, bucks = _sim("regulators.json")["regulators"], _sim("bucks.json")["rails"]
    out = {}
    for net, ref in RAIL_OUT.items():
        out[net] = bucks[BUCK_NET[ref]]["vout_v"]["max"] if ref in BUCK_NET else regs[ref]["vout_v"]["max"]
    out["/power/12V"] = _supply_max()
    out[USB_VBUS_NET] = USB_VBUS_MAX_V
    return out


def _supply_max():
    import yaml  # noqa: PLC0415
    for x in yaml.safe_load((ROOT / "analysis" / "targets" / "limits.yaml").read_text())["limits"]:
        if x["id"] == "supply_max_v":
            return float(x["value"])
    raise KeyError("supply_max_v")


def ic_supply_max():
    """Highest rail voltage each IC refdes is connected to (consumers.json rail list; rails by their maximum)."""
    summ = _sim("consumers.json")["summary"]
    rv = rail_max_voltages()
    net_of = {"12V": "/power/12V", "1V0": "/1V0", "3V8": "/3V8", "5V6": "/power/5V6"}
    out = {}
    for rail, d in summ.items():
        v = rv[net_of[rail]]
        for ref in d["ics"]:
            out[ref] = max(out.get(ref, 0.0), v)
    return out


class Volts:
    """Voltage bound of any net: the highest supply reachable through resistors, inductors, beads and LEDs (not through the buck
    inductors, whose switch node is at the input voltage); else the highest supply of the ICs on it; else 0."""

    def __init__(self, nl):
        self.nl, self.rv, self.icv = nl, rail_max_voltages(), ic_supply_max()
        vin = self.rv["/power/12V"]
        for ref in BUCK_NET:                      # the switch and bootstrap nodes of the bucks swing to the input voltage
            for pin, net in nl.byref[ref].items():
                if net.startswith("Net-(") and ("SW" in net or "BOOT" in net):
                    self.rv[net] = vin
        self.adj = {}
        for ref, pins in nl.byref.items():
            fam = _fam(ref)
            if fam in ("R", "FB", "L", "D") and ref not in ("L5", "L6", "L7") and len(pins) == 2:
                a, b = list(pins.values())
                self.adj.setdefault(a, set()).add(b)
                self.adj.setdefault(b, set()).add(a)
        self._cache = {}

    def reach(self, net):
        seen, todo = {net}, [net]
        while todo:
            n = todo.pop()
            for m in self.adj.get(n, ()):
                if m not in seen and m != "GND":
                    seen.add(m)
                    todo.append(m)
        return seen

    def bound(self, net):
        if net == "GND":
            return 0.0
        if net in self._cache:
            return self._cache[net]
        rs = self.reach(net)
        v = max([self.rv[n] for n in rs if n in self.rv], default=0.0)
        if v == 0.0:
            for n in rs:
                for ref, _pin in self.nl.nets[n]:
                    v = max(v, self.icv.get(ref, 0.0))
        self._cache[net] = v
        return v


# ------------------------------------------------------------------------------------------------ what the model depends on
def check_expected(nl=None):
    """The netlist facts the audit rests on; a list of the differences (empty when the netlist is what the model expects).
    tests/test_temperature_audit.py repeats the checks and shows that a changed netlist makes this list non-empty."""
    nl = nl or N.read()
    bad = []
    for ln in lines():
        for ref in ln["refs"]:
            if ref not in nl.comps:
                bad.append(f"{ref}: on BOM line {ln['mpn']} but not in the netlist")
            elif ln["mpn"] != "(no part)" and nl.comps[ref]["mpn"] and _norm_mpn(nl.comps[ref]["mpn"]) != ln["mpn"] \
                    and not ln["mpn"].startswith(_norm_mpn(nl.comps[ref]["mpn"])):
                bad.append(f"{ref}: netlist MPN {nl.comps[ref]['mpn']!r} differs from the BOM line's {ln['mpn']!r}")
    for net, ref in RAIL_OUT.items():
        if ref in BUCK_NET:                    # a buck's output net is behind its inductor
            ind = BUCK_INDUCTOR[ref]
            if nl.byref.get(ind, {}).get("2") != net or ref not in [r for r, _p in nl.nets.get(nl.byref[ind]["1"], [])]:
                bad.append(f"{ind} does not join {ref} to {net}")
        elif net not in nl.nets or ref not in nl.byref or net not in nl.byref[ref].values():
            bad.append(f"{ref} is not on {net}")
    for top, bot, net in DIVIDERS:
        for r in (top, bot):
            if r not in nl.comps or not nl.comps[r]["value"]:
                bad.append(f"{r} is missing")
    expected_values = {"R25": "1k", "R32": "68k", "R33": "100k", "R306": "150k", "R307": "20k", "R1": "5.49k", "R71": "12k",
                       "R49": "2k", "R22": "100", "R23": "100", "R302": "27", "C181": "100u"}
    for r, v in expected_values.items():
        if nl.comps.get(r, {}).get("value", "").lower() != v.lower():
            bad.append(f"{r}: value {nl.comps.get(r, {}).get('value')!r}, the audit expects {v!r}")
    volts = Volts(nl)
    for bead, part in FEEDS.items():           # the supplied part is on the net behind the bead or inductor
        pins = nl.byref.get(bead, {})
        reach = set()
        for net in pins.values():
            reach |= volts.reach(net)
        if not any(r == part for n in reach for r, _p in nl.nets[n]) and bead not in ("L1", "L3"):
            bad.append(f"{bead} does not lead to {part}")
    for led_r, led in LEDS.items():
        if not any(r == led for n in nl.byref[led_r].values() for r, _p in nl.nets[n]):
            bad.append(f"{led_r} is not on {led}")
    for r in SERIES_SIGNAL | ADC_SERIES:
        if nl.r(r) not in (33.0, 49.9):
            bad.append(f"{r}: {nl.comps[r]['value']} is not the 33 or 49.9 ohm the model takes")
    for r in ZERO_SIGNAL:
        if nl.r(r) != 0:
            bad.append(f"{r}: {nl.comps[r]['value']} is not a 0 ohm link")
    return bad


# ------------------------------------------------------------------------------------------------ resistor power
# DC divider pairs (top, bottom, supply net): P = V^2 R / (Rt + Rb)^2; V the highest voltage of the supply net.
DIVIDERS = [("R32", "R33", "/1V0"), ("R34", "R35", "/3V8"), ("R36", "R37", "/power/5V6"), ("R43", "R44", "/5V"),
            ("R45", "R46", "/1V8"), ("R47", "R48", "/3V3A"), ("R306", "R307", "/10V"), ("R91", "R92", "/fpga/adc/3V0"),
            ("R82", "R83", USB_VBUS_NET),
            # VTUNE bias chain R6 + R5 (R7 0 ohm to the tuning pin): bound by the charge-pump supply
            ("R6", "R5", "/5V"),
            # op-amp gain pairs: input resistor + feedback resistor across the swing at most the op-amp supply
            ("R26", "R29", "/3V8"), ("R28", "R30", "/3V8"), ("R31", "R39", "/3V8"), ("R38", "R40", "/3V8")]
# dividers and resistors that set a voltage or a current: the TCR matters (directive step 5)
TCR_SETS = {"R32": "U17 feedback divider", "R33": "U17 feedback divider", "R34": "U18 feedback divider", "R35": "U18 feedback divider",
            "R36": "U19 feedback divider", "R37": "U19 feedback divider", "R43": "U22 feedback divider", "R44": "U22 feedback divider",
            "R45": "U23 feedback divider", "R46": "U23 feedback divider", "R47": "U24 feedback divider",
            "R48": "U24 feedback divider", "R306": "U21 feedback divider", "R307": "U21 feedback divider",
            "R1": "ADF4158 RSET (charge-pump current)", "R71": "FT2232H REF (reference current)",
            "R91": "LTC2292 MODE divider (clock and format select)", "R92": "LTC2292 MODE divider (clock and format select)",
            "R49": "ADL5802 VSET (bias)", "R304": "QPA9501 detector load (sets the detector voltage)",
            "R22": "SKY65404-31 V_ENABLE resistor (sets the LNA bias current, sheet p2)",
            "R23": "SKY65404-31 V_ENABLE resistor (sets the LNA bias current, sheet p2)"}
LEDS = {"R24": "D1", "R25": "D3", "R27": "D7", "R109": "D6", "R111": "D2", "R301": "D5"}
LED_VF_MIN_V = 1.8                  # KT-0603R forward voltage 1.8 to 2.4 V (JLC attribute C2286; the sheet table is an image)
SERIES_SIGNAL = {"R13", "R15", "R16", "R21", "R84", "R85", "R88", "R130"}
C_LOAD_F, F_TOGGLE_HZ = 20e-12, 40e6    # assumed load capacitance and the highest toggle rate (the 40 MHz ADC clock)
PULLS = {"R1", "R14", "R72", "R73", "R79", "R104", "R112", "R117", "R118", "R308", "R300", "R3", "R8", "R71", "R49", "R304"}
ZERO_SIGNAL = {"R7", "R18", "R20", "R93", "R41", "R42", "R55", "R56", "R57", "R58", "R63", "R64", "R80", "R81", "R70", "R110",
               "R114", "R115"}
I_ZERO_SIGNAL_A = 0.020           # assumed bound: a signal or strap link carries at most 20 mA
ADC_SERIES = {"R97", "R98", "R99", "R100"}         # 49.9 ohm into the ADC input: bound I = 1 V peak / 49.9 ohm
ENABLE_R = {"R22", "R23"}                          # LNA enable (V_ENABLE) through 100 ohm: within the 18 mA LNA row (currents.py)
RF_R = {"R9": "VCO splitter", "R11": "VCO splitter", "R12": "VCO splitter", "R17": "coupler Z1 termination"}
AC_ONLY = {"R2": "PLL loop filter, DC blocked by C10 and C14", "R4": "PLL loop filter, DC blocked by C10",
           "R303": "PA supply decoupling snubber in series with C304 (DC blocked)",
           "R305": "PA supply decoupling snubber in series with C307 (DC blocked)"}
UNKNOWN_P = {"R51": "ADL5802 IF output bias current (finding R8, ana-03 sets the DC point)",
             "R52": "ADL5802 IF output bias current (finding R8, ana-03 sets the DC point)",
             "R53": "ADL5802 IF output bias current (finding R8, ana-03 sets the DC point)",
             "R54": "ADL5802 IF output bias current (finding R8, ana-03 sets the DC point)",
             "R302": "QPA9501 stage supply split between VCC1 and VCC2 (not on file; the sheet gives the total current only)"}
# RF powers: VCO Pout +2 dBm (adi-hmc431lp4 p1) plus a 3 dB allowance (no maximum on file); R17 terminates the isolated port
# (Z1 pin 4) of the coupler: with the SMA open or shorted the whole PA output (P1dB +31.8 dBm typical, qorvo-qpa9501 p2) is
# reflected and reaches that port less the coupler's 15 dB (taken from the value "15dB COUPLER"; finding R6 questions it)
RF_P_W = {"VCO splitter": 10 ** ((2.0 + 3.0) / 10) * 1e-3, "coupler Z1 termination": 10 ** ((31.8 - 15.0) / 10) * 1e-3}


def resistor_power(ref, nl, volts):
    """(P_applied_w or None, basis text) for a fitted resistor: the worst case dissipation from the netlist values and the highest
    supply voltages; None when the current is not on file."""
    r = nl.r(ref)
    v = lambda net: volts.bound(net)  # noqa: E731
    for top, bot, net in DIVIDERS:
        if ref in (top, bot):
            rt, rb = nl.r(top), nl.r(bot)
            return v(net) ** 2 * nl.r(ref) / (rt + rb) ** 2, f"divider {top}/{bot} across {net} at {v(net):.3f} V"
    if ref in LEDS:
        led = LEDS[ref]
        nets = [n for n in nl.byref[ref].values() if n != "GND"]
        led_pins = nl.byref[led]
        vs = max(v(n) for n in led_pins.values())
        return max(vs - LED_VF_MIN_V, 0.0) ** 2 / r, f"LED {led} branch at {vs:.3f} V, Vf >= {LED_VF_MIN_V} V (1.8 to 2.4 V, JLC C2286)"
    if ref in SERIES_SIGNAL:
        vv = v("/3V3D")                                   # every one of these lines is a 3.3 V logic or clock line
        return C_LOAD_F * vv ** 2 * F_TOGGLE_HZ, (f"series resistor: C V^2 f with an assumed {C_LOAD_F * 1e12:.0f} pF load, "
                                                  f"{F_TOGGLE_HZ / 1e6:.0f} MHz, V {vv:.2f} V (3V3D at its maximum; the energy of "
                                                  f"a charge cycle is C V^2 whatever R)")
    if ref in PULLS:
        vv = max(v(n) for n in nl.byref[ref].values())
        return vv ** 2 / r, f"static bound V^2/R with the net at {vv:.3f} V and the other end at 0 V"
    if ref in ADC_SERIES:
        return (1.0 / r) ** 2 * r, "ADC input resistor, bound: the source shorted, 1 V peak (2 V peak-to-peak range, SENSE high) across R"
    if ref in ENABLE_R:
        return 0.018 ** 2 * r, "LNA enable resistor, bound: the whole 18 mA maximum of the LNA supply row of currents.py through it"
    if ref in RF_R:
        return RF_P_W[RF_R[ref]], f"RF power at the {RF_R[ref]}: {RF_P_W[RF_R[ref]] * 1e3:.2f} mW bound (see the module header)"
    if ref in ZERO_SIGNAL:
        return (I_ZERO_SIGNAL_A ** 2) * r, f"0 ohm link, bound {I_ZERO_SIGNAL_A * 1e3:.0f} mA (a signal or strap link)"
    if ref in AC_ONLY:
        return 0.0, f"DC power none: {AC_ONLY[ref]}; the AC ripple power is not computed"
    if ref in UNKNOWN_P:
        return None, f"current not on file: {UNKNOWN_P[ref]}"
    raise KeyError(f"no power model for resistor {ref}")


# ------------------------------------------------------------------------------------------------ inductor and bead current
def lin_derate(t, t1, i1, t2, i2):
    """Rated current at temperature t: i1 up to t1, linear to i2 at t2, and i2 shrinking to zero is not assumed beyond t2: 0 above."""
    if t <= t1:
        return i1
    if t >= t2:
        return i2 if t == t2 else 0.0
    return i1 + (i2 - i1) * (t - t1) / (t2 - t1)


# mpn -> function(t_c) -> rated current A (None: no rating on file); sources as in RATINGS
RATED_I = {
    "BLM18PG181SN1D": lambda t: lin_derate(t, 85.0, 1.5, 125.0, 1.0),
    "MPZ2012S101AT000": lambda t: lin_derate(t, 85.0, 4.0, 125.0, 2.0),
    "LQW15AN9N9J80D": lambda t: lin_derate(t, 85.0, 1.4, 125.0, 0.7),
    "MLG1005S0N6BT000": lambda t: 1.0 if t <= 125.0 else 0.0,
    "CMI201209U2R2KT": lambda t: 0.050 if t <= 85.0 else 0.0,
    # Irms 2.32 A is the current for a 40 C self rise; the part is rated to 125 C including that rise, so above 85 C ambient the
    # allowed rise shrinks to 125 - T and the current as the square root (the heating is I^2 R)
    "APS0650M330A": lambda t: DSH.IND_IRMS if t <= 85.0 else (DSH.IND_IRMS * math.sqrt((125.0 - t) / 40.0) if t < 125.0 else 0.0),
}
I_BASIS = {
    "BLM18PG181SN1D": "murata-blm18pg181sn1d-datasheet p1: 1500 mA at 85 C, 1000 mA at 125 C, linear (p4 diagram)",
    "MPZ2012S101AT000": "tdk-mpz2012s101a-datasheet p1: 4 A to 85 C, 2 A at 125 C (derating graph)",
    "LQW15AN9N9J80D": "dk-lqw15an9n9j80d p6 1400 mA; p8 derating 100 % to 85 C, 50 % at 125 C",
    "MLG1005S0N6BT000": "dk-mlg1005s0n6bt000 p2 1000 mA; no derating curve on file, rated to 125 C",
    "CMI201209U2R2KT": "jlc C1043 50 mA; sheet dk-cmi201209u2r2kt p7 operating range to 85 C",
    "APS0650M330A": "coilank-aps-series-datasheet p6 Irms 2.32 A (40 C rise), p1 range to 125 C with the rise: I scales as sqrt((125 - T)/40)",
}
# the part whose supply current each bead or inductor carries (the downstream pin of the netlist); the DC current is that part's
# maximum row of currents.json. Checked against the netlist by the tests.
FEEDS = {"FB1": "U6", "FB2": "U1", "FB3": "U10", "FB4": "U14", "FB5": "U9", "FB6": "U11", "FB7": "U13", "FB8": "U16",
         "FB12": "U33", "FB13": "U29", "FB14": "U33", "L1": "U9", "L3": "U13", "L2": "U11", "L4": "U16"}


def dc_currents(nl):
    """Maximum DC current of each bead and inductor, A, with its basis: {ref: (A or None, text)}."""
    cur, loads = _sim("currents.json"), _sim("loads.json")
    by = {}
    for row in cur["rows"]:
        m = row["max"] if row["max"] is not None else (row.get("floor") or {}).get("max")
        by[row["ref"]] = by.get(row["ref"], 0.0) + (m or 0.0)
    out = {}
    for ref, part in FEEDS.items():
        out[ref] = (by[part] / 1000.0, f"the maximum supply current of {part} (currents.json, every row of the part)"
                                       + (" with the QPA9501 at its 22 dBm floor (the current at the required power is not on file)"
                                          if part == "U14" else ""))
    b = loads["budget"]["with_floor"]["max"]
    out["FB11"] = (b["i12_at_min_supply_mA"] / 1000.0, "the 12 V input current at the lowest input, maximum loads (loads.json, floor included)")
    for ref, rail in (("L5", "1V0"), ("L6", "3V8"), ("L7", "5V6")):
        out[ref] = (loads["rails"][rail]["dc_max_a"], f"the maximum DC load of the {rail} rail (loads.json dc_max_a)")
    for ref in ("L12", "L13", "L14", "L15"):
        out[ref] = (None, "IF signal path after the mixer bias node: the DC current is set by the next stage, not computed")
    return out


# ------------------------------------------------------------------------------------------------ local temperature
def read_positions():
    """Write sim/part_positions.json from the board (pcbnew)."""
    import pcbnew  # noqa: PLC0415
    board = pcbnew.LoadBoard(str(PCB))
    mm = pcbnew.ToMM
    pos = {}
    for fp in board.GetFootprints():
        pads = list(fp.Pads())
        if pads:
            xs, ys = [mm(p.GetPosition().x) for p in pads], [mm(p.GetPosition().y) for p in pads]
            x, y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        else:
            x, y = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
        pos[fp.GetReference()] = dict(x_mm=round(x, 3), y_mm=round(y, 3), layer=fp.GetLayerName())
    return dict(source="kicad/fmcw3.kicad_pcb read with pcbnew " + pcbnew.Version(), parts=pos)


def local_rises(nl):
    """Rise above the ambient at every refdes of the netlist, C, for the typical and the worst case of thermal.py:
    {ref: dict(hot, plate_typ, plate_worst, tj_typ, tj_worst, x, y)}; hot parts add the junction rise."""
    import thermal as TH  # noqa: PLC0415
    geom = json.loads(TH.GEOM.read_text())
    pos = json.loads(POS.read_text())["parts"]
    pws = TH.part_powers()
    res = {ref: dict(hot=ref in TH.PARTS, x=pos.get(ref, {}).get("x_mm"), y=pos.get(ref, {}).get("y_mm")) for ref in nl.comps}
    for name, pk, cu in (("typ", "typ", "typ"), ("worst", "max", "worst")):
        pl = TH.Plate(geom, cu, TH.h_case(pk))     # open-air still-air h of the case (ana-01 audit)
        p, tot = pws[pk]["p_w"], pws[pk]["total_w"]
        sol = pl.solve(p, tot, 0.0)
        memo = {}
        for ref, d in res.items():
            if ref in sol:
                d["plate_" + name], d["tj_" + name] = sol[ref]["t_plate_c"], sol[ref]["tj_c"]
                continue
            x, y = d["x"], d["y"]
            if x is None:                                   # not a footprint of the board (a symbol with no part): the average only
                t = tot * pl.avg
            else:
                t = tot * pl.avg
                for j in TH.PARTS:
                    gj = geom["parts"][j]
                    r = max(math.hypot(gj["x_mm"] - x, gj["y_mm"] - y) * 1e-3, TH.body_radius_m(j))
                    key = (j, round(r * 1e6))
                    if key not in memo:
                        memo[key] = TH.PL.plate_coupling(pl.kt, pl.h, key[1] * 1e-6, pl.b)
                    t += p[j] * memo[key]
            d["plate_" + name], d["tj_" + name] = t, t
    return res


def local_rows(nl, rises):
    rows = []
    for ref in sorted(nl.comps, key=lambda r: (_fam(r), int(re.sub(r"\D", "", r) or 0), r)):
        d = rises[ref]
        hot = d["hot"]
        t_typ_min = T_COLD + (d["tj_typ"] if hot else d["plate_typ"])      # steady state at the cold ambient, typical rise
        t_max = T_HOT + (d["tj_worst"] if hot else d["plate_worst"])
        rows.append(dict(refdes=ref, hot="yes" if hot else "no", x_mm=d["x"], y_mm=d["y"],
                         t_local_min_c=T_COLD, t_local_max_c=round(t_max, 1),       # cold: the board switched on at the minimum ambient
                         t_local_typ_min_c=round(t_typ_min, 1),
                         t_goal_typ_min_c=round(T_COLD_GOAL + (d["tj_typ"] if hot else d["plate_typ"]), 1),
                         t_local_typ_max_c=round(T_HOT + (d["tj_typ"] if hot else d["plate_typ"]), 1),
                         t_plate_min_c=round(T_COLD + d["plate_typ"], 1), t_plate_typ_max_c=round(T_HOT + d["plate_typ"], 1),
                         t_plate_worst_max_c=round(T_HOT + d["plate_worst"], 1),
                         t_goal_min_c=T_COLD_GOAL,
                         t_goal_max_c=round(T_HOT_GOAL + (d["tj_worst"] if hot else d["plate_worst"]), 1)))
    return rows


# ------------------------------------------------------------------------------------------------ audit rows
AUDIT_COLS = ["board", "line_refs", "n", "class", "role", "mpn", "manufacturer", "lcsc",
              "rated_min_c", "rated_max_c", "rated_kind", "rating_source", "rating_page", "rating_basis", "grade", "rating_note",
              "t_local_min_c", "t_local_typ_max_c", "t_local_max_c", "t_goal_min_c", "t_goal_max_c", "hottest_ref", "tj_limit_c",
              "ambient_only_70c", "ambient_only_goal", "typical_70c", "worst_70c",
              "dielectric", "diel_min_c", "diel_max_c", "diel_change", "v_rated_v", "v_applied_v", "v_ratio", "dc_bias_curve_on_file",
              "p_rated_70c_w", "p_rated_local_typ_w", "p_rated_local_worst_w", "p_applied_w", "p_ratio_70c", "p_ratio_worst", "p_basis",
              "tcr_ppm", "tcr_sets", "tcr_shift_pct", "i_rated_70c_a", "i_rated_local_typ_a", "i_rated_local_worst_a", "i_applied_a",
              "i_ratio_70c", "i_ratio_worst",
              "i_basis", "flags", "finding"]
LOCAL_COLS = ["refdes", "hot", "x_mm", "y_mm", "t_local_min_c", "t_local_max_c", "t_local_typ_max_c", "t_plate_min_c",
              "t_plate_typ_max_c", "t_plate_worst_max_c", "t_goal_min_c", "t_goal_max_c", "t_local_typ_min_c", "t_goal_typ_min_c"]
DIEL_DC_CURVE = {"CL21A106KAYNNNE"}           # the only vendor DC-bias curve on file (dcbias_cl21a106.csv)


def _inside(t, lo, hi):
    return lo <= t <= hi


def rating_of(line, dec):
    """(t_min, t_max, kind, source, page, basis, grade, note, dielectric) for a BOM line."""
    cls, mpn = line["class"], line["mpn"]
    if cls == "mechanical":
        return (None, None, "n/a", "mechanical", None, "mechanical", "n/a", "a pad, hole, via or printed structure: no part", "")
    if cls == "capacitor":
        diel = dec[line["refs"][0]]["Dielectric"]
        lo, hi, chg = CAP_CLASS[diel]
        sid, page = CAP_SHEET[mpn]
        return (lo, hi, "operating", sid, page, DS, {"X5R": "X5R", "X7R": "X7R", "C0G": "C0G"}[diel],
                f"{diel}: capacitance change {chg} over {lo} to {hi} C", diel)
    if cls == "resistor":
        sid = "dk-" + mpn.lower()
        if mpn in JLC_R:
            return (R_RANGE[0], R_RANGE[1], "operating", "jlc:" + line["lcsc"], None, "jlc", "industrial",
                    f"JLC attribute -55 to +155 C (C{line['lcsc'].lstrip('C')}); the series sheet {F_JLC_SERIES} p5 states the same", "")
        return (R_RANGE[0], R_RANGE[1], "operating", sid, 5, DS, "industrial", "operating temperature of the 0402/0603 series, p5 table 7", "")
    return RATINGS[mpn] + ("",) if len(RATINGS[mpn]) == 8 else RATINGS[mpn]


def build(nl=None):
    nl = nl or N.read()
    dec = decisions()
    ls = lines()
    rises = local_rises(nl)
    loc = {r["refdes"]: r for r in local_rows(nl, rises)}
    volts = Volts(nl)
    idc = dc_currents(nl)
    import thermal as TH  # noqa: PLC0415
    rows = []
    for ln in ls:
        ln["class"] = line_class(ln)
        refs = ln["refs"]
        lo, hi, kind, src, page, basis, grade, note, diel = rating_of(ln, dec)

        def judged(ref, field):                      # the temperature a part is judged at, by the kind of its rating
            d = rises[ref]
            if field == "min":                       # the coldest a part is: the ambient minimum at switch-on, no heating yet
                return T_COLD
            case = "typ" if field == "typ_max" else "worst"
            use_tj = d["hot"] and kind == "junction"
            return T_HOT + d[("tj_" if use_tj else "plate_") + case]

        hottest = max(refs, key=lambda r: judged(r, "max"))
        t_min = T_COLD
        t_typ = max(judged(r, "typ_max") for r in refs)
        t_max = judged(hottest, "max")
        hot_refs = [r for r in refs if r in TH.PARTS]
        tj_limit = TH.PARTS[hot_refs[0]]["tj_limit"][0] if hot_refs else None
        tj_worst = max((T_HOT + rises[r]["tj_worst"] for r in hot_refs), default=None)
        tj_typ = max((T_HOT + rises[r]["tj_typ"] for r in hot_refs), default=None)
        rated = lo is not None
        row = {c: "" for c in AUDIT_COLS}
        row.update(board="2-RX", line_refs=";".join(refs), n=len(refs), role=ln["role"], mpn=ln["mpn"], manufacturer=ln["mfr"],
                   lcsc=ln["lcsc"], rated_min_c=lo, rated_max_c=hi, rated_kind=kind, rating_source=src, rating_page=page,
                   rating_basis=basis, grade=grade, rating_note=note, hottest_ref=hottest, tj_limit_c=tj_limit)
        row["class"] = ln["class"]
        row.update(t_local_min_c=T_COLD, t_local_typ_max_c=round(t_typ, 1), t_local_max_c=round(t_max, 1),
                   t_goal_min_c=T_COLD_GOAL,
                   t_goal_max_c=round(T_HOT_GOAL + (t_max - T_HOT), 1))
        flags = []
        if ln["class"] == "mechanical":
            row.update(ambient_only_70c="n/a", ambient_only_goal="n/a", typical_70c="n/a", worst_70c="n/a")
        elif not rated:
            flags.append("NO_RATING")
            row.update(ambient_only_70c="no rating", ambient_only_goal="no rating", typical_70c="no rating", worst_70c="no rating")
        else:
            amb_ok = _inside(T_COLD, lo, hi) and _inside(T_HOT, lo, hi)
            goal_ok = _inside(T_COLD_GOAL, lo, hi) and _inside(T_HOT_GOAL, lo, hi)
            typ_ok = _inside(t_min, lo, hi) and _inside(t_typ, lo, hi)
            wst_ok = _inside(t_min, lo, hi) and _inside(t_max, lo, hi)
            if tj_limit is not None:
                typ_ok = typ_ok and tj_typ <= tj_limit
                wst_ok = wst_ok and tj_worst <= tj_limit
            row.update(ambient_only_70c="inside" if amb_ok else "outside", ambient_only_goal="inside" if goal_ok else "outside",
                       typical_70c="inside" if typ_ok else "outside", worst_70c="inside" if wst_ok else "outside")
            if not amb_ok:
                flags.append("OUT_AMBIENT")
            if lo == 0 and hi == 70:
                flags.append("COMMERCIAL")
            if basis == "jlc":
                flags.append("RATING_FROM_JLC")
            if not typ_ok:
                flags.append("OUT_TYP")
            if not wst_ok:
                flags.append("OUT_WORST")
        if tj_limit is not None:
            row["tj_limit_c"] = tj_limit
        # per class
        cls = ln["class"]
        if cls == "capacitor":
            lo_d, hi_d, chg = CAP_CLASS[diel]
            vr = min(float(dec[r]["Voltage"].split()[0]) for r in refs)
            va = max(max(volts.bound(n) for n in nl.byref[r].values()) for r in refs)
            row.update(dielectric=diel, diel_min_c=lo_d, diel_max_c=hi_d, diel_change=chg, v_rated_v=vr, v_applied_v=round(va, 3),
                       v_ratio=round(va / vr, 3), dc_bias_curve_on_file="yes" if ln["mpn"] in DIEL_DC_CURVE else "no")
            if va > vr:
                flags.append("OVER_VOLTAGE")
            elif va / vr > 0.8:
                flags.append("VOLT_OVER_80PCT")
        if cls == "resistor":
            size = "0603" if nl.comps[refs[0]]["fp"].endswith("0603") else "0402"
            p70 = R_P70[size]
            pw = []
            for r in refs:
                p, why = resistor_power(r, nl, volts)
                pw.append((p, why, r))
            known = [x for x in pw if x[0] is not None]
            worst = max(known, key=lambda x: x[0]) if known else None
            p_at = lambda t: p70 * min(1.0, max(0.0, (R_RANGE[1] - max(t, 70.0)) / (R_RANGE[1] - 70.0)))  # noqa: E731
            p_typ, p_loc = p_at(t_typ), p_at(t_max)
            row.update(p_rated_70c_w=round(p70, 5), p_rated_local_typ_w=round(p_typ, 5), p_rated_local_worst_w=round(p_loc, 5))
            if worst is not None:
                row.update(p_applied_w=round(worst[0], 6), p_ratio_70c=round(worst[0] / p70, 3),
                           p_ratio_worst=round(worst[0] / p_loc, 3) if p_loc > 0 else "inf", p_basis=f"{worst[2]}: {worst[1]}")
                if worst[0] > p70:
                    flags.append("POWER_OVER_RATING_70C")
                elif t_typ <= hi and worst[0] > p_typ:           # above the range the part is already a T1 row
                    flags.append("POWER_OVER_AT_TYP_LOCAL")
            if len(known) != len(pw):
                flags.append("POWER_UNKNOWN")
                if worst is None:
                    row["p_basis"] = "; ".join(f"{x[2]}: {x[1]}" for x in pw)
                else:
                    row["p_basis"] += "; unknown for " + ", ".join(x[2] for x in pw if x[0] is None)
            tcr = R_TCR_PPM(nl.r(refs[0]))
            row["tcr_ppm"] = "" if tcr is None else tcr
            crit = [r for r in refs if r in TCR_SETS]
            if crit and tcr is not None:
                sh = {r: _tcr_shift(r, nl, tcr, max(judged(r, "max") - 25.0, 25.0 - T_COLD)) for r in crit}
                row.update(tcr_sets="; ".join(f"{r}: {TCR_SETS[r]} {sh[r]:.2f} %" for r in crit), tcr_shift_pct=round(max(sh.values()), 3))
        if cls in ("bead", "inductor"):
            fn = RATED_I.get(ln["mpn"])
            row["i_basis"] = I_BASIS.get(ln["mpn"], "")
            if fn is None:
                flags.append("NO_CURRENT_RATING")
                row["i_basis"] = "no current rating at temperature on file" + (f" ({ln['lcsc']} JLC: 2.2 A, no temperature)"
                                                                             if ln["mpn"] == "BLM18KG221SN1D" else "")
            ia = [(idc[r][0], r) for r in refs if idc[r][0] is not None]
            if fn is not None:
                row.update(i_rated_70c_a=round(fn(T_HOT), 4), i_rated_local_typ_a=round(fn(t_typ), 4),
                           i_rated_local_worst_a=round(fn(t_max), 4))
            if ia:
                i_app, iref = max(ia)
                row["i_applied_a"] = round(i_app, 4)
                row["i_basis"] += f"; applied: {iref}: {idc[iref][1]}"
                if fn is not None:
                    row.update(i_ratio_70c=round(i_app / fn(T_HOT), 3),
                               i_ratio_worst=(round(i_app / fn(t_max), 3) if fn(t_max) > 0 else "inf"))
                    if i_app > fn(T_HOT):
                        flags.append("CURRENT_OVER_RATING_70C")
                    elif t_typ <= hi and i_app > fn(t_typ):       # above the range the part is already a T1 row
                        flags.append("CURRENT_OVER_AT_TYP_LOCAL")
            else:
                row["i_basis"] += "; applied: " + idc[refs[0]][1]
        if ln["mpn"] == "ABM10-167-12.000MHZ-T3":
            flags.append("RATING_CONFLICT")
        row["flags"] = ";".join(flags)
        row["finding"] = ";".join(finding_ids(flags, ln, row))
        rows.append(row)
    return rows, local_rows(nl, rises)


def _tcr_shift(ref, nl, tcr_ppm, dt):
    """Worst-case shift, % of the quantity the resistor sets, over dt kelvin from 25 C. A divider (top Rt, bottom Rb): both the
    feedback output Vfb (1 + Rt/Rb) and the tap Vin Rb/(Rt+Rb) have d ln V = Rt/(Rt+Rb) (a_b - a_t) dT in magnitude; the two
    TCRs are independent, each within +-tcr, so the worst case is 2 tcr dT Rt/(Rt+Rb). A current-setting resistor (RSET, REF,
    VSET, a detector load) moves by tcr dT."""
    a = tcr_ppm * 1e-6
    for top, bot, _net in DIVIDERS:
        if ref in (top, bot) and ref in TCR_SETS:
            rt, rb = nl.r(top), nl.r(bot)
            return 100.0 * 2 * a * dt * rt / (rt + rb)
    return 100.0 * a * dt


# ------------------------------------------------------------------------------------------------ findings mapping
def finding_ids(flags, ln, row):
    """The findings of docs/findings.md a line is part of (the ids are defined in findings_register.yaml)."""
    ids = []
    f = set(flags)
    if f & {"OUT_AMBIENT", "OUT_TYP", "OUT_WORST"}:
        ids.append("T1")
    if "COMMERCIAL" in f:
        ids.append("T2")
    if f & {"NO_RATING", "NO_CURRENT_RATING"}:
        ids.append("T3")
    if f & {"RATING_CONFLICT", "RATING_FROM_JLC"}:
        ids.append("T4")
    if f & {"POWER_OVER_RATING_70C", "POWER_OVER_AT_TYP_LOCAL", "CURRENT_OVER_RATING_70C", "CURRENT_OVER_AT_TYP_LOCAL", "OVER_VOLTAGE"}:
        ids.append("T5")
    if "POWER_UNKNOWN" in f:
        ids.append("T6")
    return ids


# ------------------------------------------------------------------------------------------------ output
def _csv(cols, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({c: ("" if r.get(c) is None else r.get(c, "")) for c in cols})
    return buf.getvalue()


def snapshot(texts):
    """The two CSV files as lists of rows (strings), for the table and the committed-beside-new comparison."""
    return {"audit": list(csv.DictReader(io.StringIO(texts[OUT_AUDIT.name]))),
            "local": list(csv.DictReader(io.StringIO(texts[OUT_LOCAL.name])))}


def headlines(s):
    audit, local = s["audit"], s["local"]
    rated = [r for r in audit if r["rated_min_c"] != ""]
    n = lambda col, val: sum(r[col] == val for r in audit)          # noqa: E731
    flags = lambda f: sum(f in r["flags"].split(";") for r in audit)  # noqa: E731
    hot = max(local, key=lambda r: float(r["t_local_max_c"]))
    hottest_typ = max(local, key=lambda r: float(r["t_local_typ_max_c"]))
    out = [("fitted BOM lines", len(audit), "lines"), ("lines with a rated range", len(rated), "lines"),
           ("lines outside their range at the ambient alone", n("ambient_only_70c", "outside"), "lines"),
           ("lines outside their range at the goal ambient", n("ambient_only_goal", "outside"), "lines"),
           ("lines outside their range, typical board", n("typical_70c", "outside"), "lines"),
           ("lines outside their range, worst board", n("worst_70c", "outside"), "lines"),
           ("hottest local temperature, worst board", float(hot["t_local_max_c"]), "C"), ("  part", hot["refdes"], ""),
           ("hottest local temperature, typical board", float(hottest_typ["t_local_typ_max_c"]), "C"), ("  part", hottest_typ["refdes"], "")]
    for f in ("OUT_AMBIENT", "OUT_TYP", "OUT_WORST", "COMMERCIAL", "NO_RATING", "POWER_OVER_RATING_70C", "POWER_OVER_AT_TYP_LOCAL",
              "CURRENT_OVER_RATING_70C", "OVER_VOLTAGE", "POWER_UNKNOWN"):
        out.append((f"lines flagged {f}", flags(f), "lines"))
    return out


def main(argv=None):
    ap = whatif.parser(__doc__, extra=(("--geom", "read the footprint positions with pcbnew (needs ./run --native python3 -I)"),))
    ap.add_argument("--geom", action="store_true", help="read the footprint positions with pcbnew (sim/part_positions.json)")
    a = ap.parse_args(argv)
    if a.geom:
        POS.write_text(json.dumps(read_positions(), indent=1, sort_keys=True) + "\n")
        print(f"wrote {POS.relative_to(ROOT)}")
        return 0

    def show(d):
        for r in d[0]:
            print(r["line_refs"][:22].ljust(22), r["mpn"][:22].ljust(22), r["rated_min_c"], r["rated_max_c"], "|", r["t_local_min_c"],
                  r["t_local_typ_max_c"], r["t_local_max_c"], "|", r["ambient_only_70c"], r["typical_70c"], r["worst_70c"], "|",
                  r["flags"], r["finding"])

    def check(d):
        rows, loc = d
        assert rows and {r["refdes"] for r in loc} == set(N.read().comps), "local_temperature.csv does not cover every refdes"
        assert all(float(r["t_local_min_c"]) <= float(r["t_local_max_c"]) for r in loc), "a part colder at its hot end than its cold end"
        assert all(float(r["t_local_typ_max_c"]) <= float(r["t_local_max_c"]) + 0.05 for r in loc), "typical board hotter than the worst"
        return True

    return whatif.run(a, name="temperature_audit", here=HERE, build=build, check=check, headlines=headlines, snapshot=snapshot,
                      files=lambda d: {OUT_AUDIT: _csv(AUDIT_COLS, d[0]), OUT_LOCAL: _csv(LOCAL_COLS, d[1])}, show=show)


if __name__ == "__main__":
    sys.exit(main())
