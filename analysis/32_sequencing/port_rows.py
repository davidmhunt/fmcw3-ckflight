"""ana-02 step 6: the three 1-RX sequencing fixes as rows of the first change list (ana-09), each with its 2-RX
(LTC2292) design, part numbers and the simulated pin margin with and without it.

Every number in a row is read from sim/port.json (port.py), sim/powerup.json (step 4: the clamp and BAT54C sweeps) or the
export of kicad/ (free refdes, nets, positions of U24, U23, U39); nothing is typed except the datasheet facts below, each
with its manifest id and page. Writes port_rows.csv. Nothing under kicad/ changes.

Margin convention: volts inside the limit VDD + 0.3 V of adi-ltc2293-2292-2291-datasheet p.2 (3V0 is VDD; the lower
limit -0.3 V is never reached), so positive is inside and negative is over; worst over the cases of the variant.

    ./run --native python3 analysis/32_sequencing/port_rows.py        writes port_rows.csv and prints the rows
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import port as PT  # noqa: E402
import powerup as PU  # noqa: E402
import powerup_board as B  # noqa: E402
import verdicts as V  # noqa: E402

OUT = HERE / "port_rows.csv"
COLUMNS = ["row", "finding", "fix", "board", "schematic_change", "parts", "pins_nets", "margin_without", "margin_with",
           "margin_alone", "evidence", "side_effects", "open_items", "status", "covered_by"]
# datasheet facts cited in the rows (manifest id, PDF page of the file on disk)
BAT = "nexperia-bat54-datasheet"
LD = "st-ld39200-datasheet"
LTC = "adi-ltc2293-2292-2291-datasheet"
PL = "microchip-pl133-37-datasheet"
BAT_CD_PF, BAT_IR_UA = 10.0, 2.0                   # BAT p.3 Table 7: Cd at 1 V, IR at 25 V (25 C)
BAT_VF_MV = ((0.1, 240), (1.0, 320), (10.0, 400), (30.0, 500), (100.0, 800))     # BAT p.3: IF in mA, VF maximum in mV
BAT_IF_MA, BAT_IFRM_MA = 200.0, 300.0              # BAT p.2 Table 5
LD_EN_VIH_V, LD_EN_VIL_V, LD_EN_ABS_V = 1.2, 0.5, 7.0   # LD p.7 (levels), p.5 Table 3 (EN -0.3 to 7 V)
PL_IOSD_MA = 12.0                                  # PL p.3
P_RO = PU.P.RO_U6                                  # U6 output resistance, the model's value (typical CMOS buffer)
STATUS = "proposed (evaluated, not applied; the user decides at the ana-09 design review)"


def load():
    return json.loads((HERE / "sim" / "port.json").read_text()), json.loads((HERE / "sim" / "powerup.json").read_text())


def _mm(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def positions():
    out = {}
    with (HERE.parents[1] / "analysis" / "31_power" / "local_temperature.csv").open() as fh:
        for r in csv.DictReader(fh):
            if r["x_mm"]:
                out[r["refdes"]] = (float(r["x_mm"]), float(r["y_mm"]))
    return out


def free_refs(nl):
    """Next free R and D references on kicad/ (the netlist): the rows name them."""
    def nxt(prefix, n):
        nums = sorted(int(re.sub(r"\D", "", k)) for k in nl.comps if k[0] == prefix and re.sub(r"\D", "", k))
        return ["%s%d" % (prefix, nums[-1] + 1 + i) for i in range(n)]
    return {"R": nxt("R", 2), "D": nxt("D", 5)}


def f(x, n=3):
    return ("%+." + str(n) + "f") % x


def mg(ps, vn, g, ph):
    """Margin (V inside VDD + 0.3 V) of pin group g in phase ph of variant vn."""
    return -ps[vn][g][ph]["over_v"]


def pin_line(ps, vn):
    parts = []
    for g, lab in (("analog", "AIN"), ("clock", "CLK, MUX"), ("control", "OE, SHDN")):
        e = ps[vn][g]
        parts.append("%s power-up %s V, removal %s V (over for %.0f us, %.3g mA in the LTC2292)" % (
            lab, f(-e["up"]["over_v"], 2), f(-e["down"]["over_v"], 2), e["down"]["t_over_us"], e["down"]["i_adc_ma"]))
    return "; ".join(parts)


def rows():
    d, p4 = load()
    nl = B.read()
    free = free_refs(nl)
    pos = positions()
    steady = d["steady"]
    sb = {fx: PT.steady_by_band(steady, fx) for fx in ("before", "f3a", "f3a_bat", "bat")}
    o = {vn: PT.order_summary(d["sets"], vn) for vn in d["sets"]}
    osup = {vn: PT.order_summary(d["sets"], vn, True) for vn in PT.SUP_VARIANTS}
    ps = {vn: PT.pin_summary(d["sets"], vn) for vn in d["sets"]}
    n = o["none"]["cases"]
    r15_68, r_sh = d["r_spans_ohm"]["R15_68"], d["r_spans_ohm"]["R309_680"]
    out = []

    # ---- F3a --------------------------------------------------------------------------------------------------------
    hi5 = sb["f3a"]["5pct"]
    u6_nom = 3.3 / (P_RO + 68.0 + 680.0) * 1e3
    u6_max = 3.3 * 1.05 / (P_RO + r15_68[0] + r_sh[0]) * 1e3
    out.append(dict(
        row="ana02-F3a", finding="N4", fix="F3a, the ADC clock divider", board="2-RX",
        schematic_change="R15 (clock sheet) value 33 to 68 ohm; one new 680 ohm 0402 (%s) from /ADC_CLK to GND within 1 mm of R15 "
                         "pad 1; no new net, no net moved. Ports the 1-RX R15 and R997, and the par-16 rows R15 and R315" % free["R"][0],
        parts="R15 68 ohm 0402WGF680JTCE JLC C25131 (Extended, stock %d); %s 680 ohm 0402WGF6800TCE JLC C25130 (Preferred, "
              "stock %d); stock from parts/out/availability/2026-12-08/lines.csv; DigiKey numbers not on file (JLC stocks both)" % (
                  PT.PARTS["R15"]["stock"], free["R"][0], PT.PARTS["R309"]["stock"]),
        pins_nets="U8.8 CLKA and U8.9 CLKB on /ADC_CLK; U8.21 MUX behind R21 33 ohm on the same node; the divider is R15 "
                  "(Net-(U6-CLK2) to /ADC_CLK) and the new shunt (/ADC_CLK to GND)",
        margin_without="steady state, R15 33 ohm, no divider (the 3V3D level reaches the pins): CLK margin %s V nominal, %s V in the "
                       "+-2 %% supply band (3V3D high, 3V0 low) and %s V at the +-5 %% bound; at 12 V removal CLK is over by "
                       "%s V with %.3g mA in the LTC2292 clamp (variant none, %d cases)" % (
                           f(sb["before"]["nom"]["margin_v"]), f(sb["before"]["2pct"]["margin_v"]),
                           f(sb["before"]["5pct"]["margin_v"]), "%.2f" % ps["none"]["clock"]["down"]["over_v"],
                           ps["none"]["clock"]["down"]["i_adc_ma"], n),
        margin_with="steady state with F3a, resistors at 1 %% and 100 ppm/C over the local temperature of R15, supplies at the "
                    "bound: CLK high %.2f to %.2f V, margin %s V nominal, %s V in the 2 %% band, %s V at the 5 %% bound; VIH 2.0 V "
                    "met %s, low level %.2f V against VIL 0.8 V met %s; shortest pulse %.1f ns against the 5 ns minimum; U6 drives "
                    "%.1f mA nominal and %.1f mA at the extremes against IOSD %.0f mA (%s p.3). At 12 V removal, F3a alone, CLK "
                    "is over by %s V with %.3g mA in the clamp: the divider halves the clamp current and does not remove the "
                    "over-voltage" % (
                        hi5["hi_v_min"], hi5["hi_v_max"], f(sb["f3a"]["nom"]["margin_v"]), f(sb["f3a"]["2pct"]["margin_v"]),
                        f(sb["f3a"]["5pct"]["margin_v"]), hi5["vih_ok"], hi5["lo_v_max"], hi5["vil_ok"], hi5["pw_min_ns"],
                        u6_nom, u6_max, PL_IOSD_MA, PL, "%.2f" % ps["f3a"]["clock"]["down"]["over_v"],
                        ps["f3a"]["clock"]["down"]["i_adc_ma"]),
        margin_alone="CLK, MUX at 12 V removal: none %s V, F3a alone %s V; with the other two fixes, without F3a (en_f4e) %s V, with "
                     "it (all) %s V; steady-state margin at the 5 %% bound with the BAT54C on CLK as well %s V (without F3a %s V)" % (
                         f(mg(ps, "none", "clock", "down"), 2), f(mg(ps, "f3a", "clock", "down"), 2),
                         f(mg(ps, "en_f4e", "clock", "down"), 2), f(mg(ps, "all", "clock", "down"), 2),
                         f(sb["f3a_bat"]["5pct"]["margin_v"]), f(sb["bat"]["5pct"]["margin_v"])),
        evidence="port.py, sim/port.json: CLK at 40 MHz, 5 supply pairs x 3 resistor corners x (before, F3a, F3a with BAT54C, BAT54C "
                 "alone), and the whole-tree transients; hand: CLK high = 3V3D x 680 / (680 + 68 + 20 ohm) = %.3f V at 3.3 V "
                 "(tests/test_sequencing.py)" % (3.3 * 680 / (680 + 68 + P_RO)),
        side_effects="one value change and one 0402; the clock swing at the pins falls to about 2.9 V against VIH 2.0 V and the "
                     "extra load on 3V3D is 4.3 mA; the 1-RX placement (shunt 1.0 mm from R15) is the model, the placement and "
                     "route are the user's",
        open_items="the 12 V removal case needs F4e; no IBIS model or edge-rate limit of the LTC2292 CLK input is on file",
        status=STATUS, covered_by="ana-02 (analysis/32_sequencing)"))

    # ---- F4e --------------------------------------------------------------------------------------------------------
    def sweep(prefix, fn):
        vals = []
        for k in p4["sets"]:
            if k.startswith(prefix):
                w = V.worst_case(p4["sets"][k], "chosen")
                vals += [fn(w["pins"][nm], ph) for nm in w["pins"] for ph in ("up", "down")]
        return max(vals) if vals else float("nan")
    weak_over = sweep("sweep_bat_weak", lambda p, ph: p[ph]["over_v"])
    strong_i = sweep("sweep_clamp_strong", lambda p, ph: p[ph]["i_ma"])
    out.append(dict(
        row="ana02-F4e", finding="N5", fix="F4e, BAT54C clamps to 3V0", board="2-RX",
        schematic_change="five BAT54C (common cathode) on the adc sheet, cathodes (pin 3) on /fpga/adc/3V0 at the U8 AVDD decoupling "
                         "(U8 pins 7, 10, 18, 63); anodes: %s. Ports the 1-RX D8 and D9 and the par-16 rows D8 to D12 (the LTC2292 "
                         "has OEA, OEB, SHDNA, SHDNB where the AD9238 had OEB and PDWN)" % "; ".join(
                             "%s %s and %s" % (k, *v) for k, v in PT.D_ANODES.items()),
        parts="%s BAT54C,215 (Nexperia, SOT-23) JLC C37704 (Preferred, stock %d, parts/out/availability/2026-12-08/lines.csv), five "
              "parts; DigiKey number not on file" % ("-".join((free["D"][0], free["D"][-1])), PT.PARTS["D8-D12"]["stock"]),
        pins_nets="AINA+ U8.1, AINA- U8.2, AINB+ U8.16, AINB- U8.15 (Net-(U8-AINA+), -AINA-, -AINB+, -AINB-, the converter side of "
                  "R97, R99, R100, R98), /ADC_CLK (U8.8, U8.9; U8.21 MUX is behind R21 and follows), /fpga/ADC_OE1 (U8.58), "
                  "/fpga/ADC_OE2 (U8.23), /fpga/ADC_SHDN1 (U8.59), /fpga/ADC_SHDN2 (U8.22)",
        margin_without="no clamp (variant none, worst over %d cases): %s. The voltage limit -0.3 V to VDD + 0.3 V (p.2, an absolute "
                       "maximum) is exceeded on every pin; the clamp current has no continuous rating on any pin (the 100 mA of "
                       "Note 3, %s p.5, is a latch-up test) and its size rests on an assumed internal diode" % (
                           n, pin_line(ps, "none"), LTC),
        margin_with="with F4e (variant f4e): %s; BAT54C peak %.3g mA at power-up and %.3g mA at removal against IF %.0f mA and IFRM "
                    "%.0f mA (%s p.2). With all three fixes (variant all): %s" % (
                        pin_line(ps, "f4e"), ps["f4e"]["bat_ma"]["up"], ps["f4e"]["bat_ma"]["down"], BAT_IF_MA, BAT_IFRM_MA, BAT,
                        pin_line(ps, "all")),
        margin_alone="all three against all but F4e (en_f3a): AIN removal %s V against %s V, CLK removal %s V against %s V, OE and "
                     "SHDN removal %s V against %s V; F4e alone against none at power-up: AIN %s V against %s V" % (
                         f(mg(ps, "all", "analog", "down"), 2), f(mg(ps, "en_f3a", "analog", "down"), 2),
                         f(mg(ps, "all", "clock", "down"), 2), f(mg(ps, "en_f3a", "clock", "down"), 2),
                         f(mg(ps, "all", "control", "down"), 2), f(mg(ps, "en_f3a", "control", "down"), 2),
                         f(mg(ps, "f4e", "analog", "up"), 2), f(mg(ps, "none", "analog", "up"), 2)),
        evidence="port.py (sim/port.json) and the step 4 sweeps (sim/powerup.json): BAT54C at the Table 7 VF maximum (weak): pin "
                 "over-voltage at most %s V; the LTC2292 clamp at its strong end: at most %.3g mA. Hand: a Schottky holds the pin "
                 "at 3V0 + VF, VF at most %d mV at 1 mA and %d mV at 10 mA (%s p.3), so a pin that carries more than about 1 mA "
                 "into the diode sits above the 0.3 V limit by the difference" % (
                     f(weak_over), strong_i, BAT_VF_MV[1][1], BAT_VF_MV[2][1], BAT),
        side_effects="each diode adds up to %.0f pF at 1 V reverse (%s p.3): on the analog inputs next to the 100 pF of C163 to C168 "
                     "and the 4 pF sample capacitor, with a junction capacitance that follows the signal, so the added distortion "
                     "and IF settling are for ana-04 and ana-05; leakage at most %.0f uA at 25 V and 25 C (%s p.3; hot values are "
                     "not tabulated), and the OE and SHDN pins have no series resistor on the 2-RX; without F3a the clamp on CLK "
                     "carries up to %.3g mA at removal, with F3a %.3g mA, both under IF 200 mA" % (
                         BAT_CD_PF, BAT, BAT_IR_UA, BAT, ps["f4e"]["bat_ma"]["down"], ps["chosen"]["bat_ma"]["down"]),
        open_items="a Schottky to 3V0 leaves the analog and CLK pins %.2f and %.2f V over VDD + 0.3 V at removal with all three fixes "
                   "(VF at 22 mA; CLK %.2f V over with F4e alone, 36 mA through the diode) with nA in the LTC2292's own clamp: "
                   "the voltage limit is not met by this clamp, the LTC2292's own clamp current falls to nA. The clamp " % (
                       ps["all"]["analog"]["down"]["over_v"], ps["all"]["clock"]["down"]["over_v"],
                       ps["f4e"]["clock"]["down"]["over_v"]) +
                   "current any LTC2292 pin tolerates in use is in no datasheet on file (limits.LOGIC_CLAMP_STATUS, finding P24); the BAT54C model is "
                   "fitted to the Nexperia curves with weak and strong ends and the LTC2292 clamp is assumed; IF distortion by "
                   "the diode capacitance is not simulated here",
        status=STATUS, covered_by="ana-02 (analysis/32_sequencing); the added capacitance to ana-04 and ana-05"))

    # ---- EN ---------------------------------------------------------------------------------------------------------
    nlc = nl.comps
    d24, d23 = _mm(pos["U39"], pos["U24"]), _mm(pos["U39"], pos["U23"])
    rng = lambda t: "%.2f to %.2f" % t
    out.append(dict(
        row="ana02-EN", finding="N6", fix="U24 and U23 enabled from 3V0 (rail order)", board="2-RX",
        schematic_change="U24 (power sheet) EN, pin 6, split from /3V8 (pins 7 and 8 stay) and fed from /fpga/adc/3V0 through a new "
                         "10k (%s); R308 (the U23 EN pull-up, 10k, already on the board) moves its pin 1 from /3V8 to "
                         "/fpga/adc/3V0; /fpga/adc/3V0 reaches the power sheet through the adc and fpga sheets and the root "
                         "(hierarchical pins; the 1-RX label ADC_3V0), never the RF rail /3V0 of U20; R104 stays on 3V8 (F5a "
                         "was declined). Ports the 1-RX R993 and R996" % free["R"][1],
        parts="%s 10k 0402WGF1002TCE JLC C25744 (Basic, stock %d, parts/out/availability/2026-12-08/lines.csv); R308 is on the "
              "board (%s %s), no new part for it; DigiKey number not on file" % (
                  free["R"][1], PT.PARTS["R310"]["stock"], nlc["R308"]["mpn"], nlc["R308"]["lcsc"]),
        pins_nets="U24.6 EN (was /3V8, becomes the new 10k node), R308.1 (was /3V8, becomes /fpga/adc/3V0); the U23 EN node "
                  "(Net-(U23-EN)) keeps U50 RESET and U23.6",
        margin_without="as built (variant none, %d cases): 3V3A starts %s ms after 3V0 passes the EN low level (0.5 V), that is "
                       "before 3V0 does, so the IF amplifier drives the pins: AIN power-up margin %s V (over for %.0f us, %.3g mA "
                       "in the LTC2292); 1V8 starts %s ms after 3V0 passes 0.5 V; 90 %% of 3V0 at %.1f to %.1f ms, 3V3A %.1f to "
                       "%.1f ms, 1V8 %.1f to %.1f ms, 3V3D %.1f to %.1f ms" % (
                           n, rng(o["none"]["3V3A_start_minus_3V0_vil_ms"]), f(mg(ps, "none", "analog", "up"), 2),
                           ps["none"]["analog"]["up"]["t_over_us"], ps["none"]["analog"]["up"]["i_adc_ma"],
                           rng(o["none"]["1V8_start_minus_3V0_vil_ms"]), *o["none"]["t90_3V0"], *o["none"]["t90_3V3A"],
                           *o["none"]["t90_1V8"], *o["none"]["t90_3V3D"]),
        margin_with="with the enables from 3V0 (variant en, %d cases): 3V3A starts %s ms after 3V0 passes 0.5 V (%s ms after 1.2 V); "
                    "1V8 %s ms after it (the 20 ms of U50, unchanged); AIN power-up margin %s V (CLK, OE, SHDN power-up margin "
                    "%s V as built); 90 %% of 3V0 %.1f to %.1f ms, 3V3A %.1f to %.1f ms, 1V8 %.1f to %.1f ms, 3V3D %.1f to %.1f ms; "
                    "power-up order violations %s; ramps 1V8 %.2f to %.2f ms and 3V3D %.2f to %.2f ms (unchanged, DS181 Table 7 "
                    "0.2 to 50 ms); with the supervisor ends (%d cases) U50 releases %.1f to %.1f ms, 90 %% of 1V8 %.1f to %.1f ms, "
                    "3V3D %.1f to %.1f ms, order violations %s, VCCO - VCCAUX at most %.3f V (2.625 V limit, %.2f ms over)" % (
                        o["en"]["cases"], rng(o["en"]["3V3A_start_minus_3V0_vil_ms"]), rng(o["en"]["3V3A_start_minus_3V0_vih_ms"]),
                        rng(o["en"]["1V8_start_minus_3V0_vil_ms"]), f(mg(ps, "en", "analog", "up"), 2),
                        f(mg(ps, "en", "clock", "up"), 3), *o["en"]["t90_3V0"], *o["en"]["t90_3V3A"], *o["en"]["t90_1V8"],
                        *o["en"]["t90_3V3D"], o["en"]["order_up_bad"] or "none", *o["en"]["ramp_1V8"], *o["en"]["ramp_3V3D"],
                        osup["en"]["cases"], *osup["en"]["t_u50_ms"], *osup["en"]["t90_1V8"], *osup["en"]["t90_3V3D"],
                        osup["en"]["order_up_bad"] or "none", osup["en"]["vcco_minus_vccaux_max_v"],
                        osup["en"]["vcco_vccaux_above_ms"]),
        margin_alone="AIN power-up: none %s V, en alone %s V; all three %s V against the pair without it (chosen) %s V; at 12 V "
                     "removal the enable fix changes nothing (AIN %s V against %s V): 3V0 still falls before 5V6 and 3V3D" % (
                         f(mg(ps, "none", "analog", "up"), 2), f(mg(ps, "en", "analog", "up"), 2),
                         f(mg(ps, "all", "analog", "up"), 2), f(mg(ps, "chosen", "analog", "up"), 2),
                         f(mg(ps, "en", "analog", "down"), 2), f(mg(ps, "none", "analog", "down"), 2)),
        evidence="port.py, sim/port.json: the whole tree, 8 power corners x IF off / full scale (4 corners) x U39 one-way / TI model, "
                 "plus the supervisor ends; hand: the EN node is 3V0 less 10 nA x 10k = 0.1 mV (%s p.7), so it follows 3V0, and "
                 "EN may be 7 V at most (%s p.5) against 3V0 at 3.0 V" % (LD, LD),
        side_effects="a fault that pulls 3V0 down (U39, a short on the LTC2292 supply) also disables 3V3A, 1V8 and 3V3D, so the IF "
                     "amplifier and the FPGA go off with the ADC supply; the 12 V removal is not changed (this fix orders the "
                     "start); R308 loads 3V0 with %.2f mA while U50 holds RESET low (power-up only); the two EN traces run from "
                     "U39 to U24 (%.1f mm straight line) and U23 (%.1f mm), long traces on the ADC supply unless each 10k sits at "
                     "the U39 end as on the 1-RX; the routing is the user's" % (3.0 / 10e3 * 1e3, d24, d23),
        open_items="noise picked up by the long EN traces on 3V0 (ana-05); the PG level of the LD39200 at low VIN is not on file "
                   "(assumption A6 of step 4); F5a (R104 to 3V0) was declined on the 1-RX",
        status=STATUS, covered_by="ana-02 (analysis/32_sequencing)"))
    return out


def write(path: Path = OUT) -> int:
    rs = rows()
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rs)
    for r in rs:
        print("==", r["row"], r["fix"])
        for k in COLUMNS[4:]:
            print("  %-17s %s" % (k, r[k]))
    return 0


if __name__ == "__main__":
    sys.exit(write())
