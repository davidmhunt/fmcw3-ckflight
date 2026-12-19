"""SEQ-04: pins driven from another rail (`brd-03` step 5): the level difference over time against the receiving pin's absolute maximum.

For every cross-rail net group of the netlist (`inputs.cross_rail_nets()`: nets that join pins of parts on different supply rails, series resistors up to 10 kohm and jumpers joined), the group is
either CHECKED here (a driver rail, a receiver rail, a pin rating) or CLASSIFIED with a reason that is derived from the netlist and tested (`classify()`), never typed per net.

A driven pin sits at its driver's supply rail (A-HIGH: the worst state of a pin, driven high; a pin that is low or tri-stated adds nothing). The level difference of a check is the driver rail minus the receiver rail
(`over`: against `receiver rail + limit`), the driver rail alone against a ground-referenced limit (`abs`), or a difference with no rating on file (`unrated`: judged by nothing, flagged). The waveforms are the stored
runs of SEQ-01 (`sim/powerup/`, 12 corners, from zero volts) and SEQ-03 (`sim/removal/`, 18 corners, 12 V removed from the running state); the maximum, the time above the limit and the corner come from each run's
own statistics of the FULL run (`sim/tran.py`: the pairs listed by `node_pairs()` are the decks' own). A pin with no clamp-current rating on file is flagged, not passed; where a series resistor
exists in the netlist the current into the pin's clamp is bounded by (difference - limit) / R.
"""
from __future__ import annotations

import re
from typing import Any

from analysis.sequencing import inputs as IN
from analysis.sequencing import parts_seq as P

A_HIGH = "A-HIGH: a driven pin sits at its driver's supply rail (the worst state; the sheets give no power-on state of the driver pins); a pin that is low or tri-stated adds no level difference"
LTC_NOTE3 = "adi-ltc2293-2292-2291-datasheet p5 Note 3: the diodes can handle input currents of more than 100 mA without latch-up (a latch-up figure, not a continuous clamp rating)"

# kind: over (driver rail - receiver rail against `limit`), abs (driver rail against a ground-referenced limit), unrated (difference with no limit on file)
CHECKS: list[dict[str, Any]] = [
    dict(id="adf_in", kind="over", drv="3V3D", rcv="3V3A", nets=["/ADF_CE", "/ADF_CLK", "/ADF_DATA", "/ADF_LE", "/ADF_TXDATA"], parts=["U1", "U30"], limit=P.ADF_IO_OVER_V, clamp_ma=None, up="", down="P37",
         what="U30 outputs ADF_CE, ADF_CLK, ADF_DATA, ADF_LE and ADF_TXDATA (VCCO, 3V3D) into U1 (ADF4158, DVDD 3V3A)",
         src="adi-adf4158-datasheet p7 Table 4: digital I/O voltage to GND, -0.3 V to VDD + 0.3 V", no_clamp="no continuous clamp-current rating for the pins on the sheet (p7 gives voltages only)"),
    dict(id="adf_refin", kind="over", drv="3V3D", rcv="3V3A", nets=["/ADF_CLK_REF", "Net-(U6-CLK1)"], parts=["U1", "U6"], limit=P.ADF_IO_OVER_V, clamp_ma=None, up="", down="P37",
         what="U6 CLK1 (PL133-37, VDD 3V3D) into U1 REFIN (ADF4158, 3V3A)", src="adi-adf4158-datasheet p7 Table 4: digital I/O voltage and REFIN to GND, -0.3 V to VDD + 0.3 V",
         no_clamp="no continuous clamp-current rating for REFIN on the sheet"),
    dict(id="adf_muxout", kind="over", drv="3V3A", rcv="3V3D", nets=["/ADF_MUXOUT"], parts=["U1", "U30"], limit=P.FP_IO_ABS_OVER_V, clamp_ma=P.FP_IIN_MA, up="P40", down="",
         what="U1 MUXOUT (3V3A) into U30 K3 (3V3D bank), driven high before it is programmed (the sheet gives no power-on state: the worse state is judged)",
         src="amd-ds181-artix7-datasheet p1 Table 1: VIN I/O input voltage, -0.4 V to VCCO + 0.55 V", clamp_src="amd-ds181-artix7-datasheet p2 Table 2 IIN (recommended operating): 10 mA through any pin forward biasing the clamp diode"),
    dict(id="adf_vp", kind="over", drv="3V3A", rcv="5V", nets=["Net-(U1-VP)"], parts=["U1", "FB2"], limit=P.ADF_VP_VDD_MIN_V * -1, clamp_ma=None, up="", down="P38",
         what="U1 VP (5V through FB2) below AVDD (3V3A): AVDD minus VP", src="adi-adf4158-datasheet p7 Table 4: VP to VDD, -0.3 V to +5.8 V (VP not below VDD by more than 0.3 V)", no_clamp="no current rating for the VP-to-VDD structure on the sheet"),
    dict(id="adc_dig", kind="over", drv="3V3D", rcv="ADC_3V0", nets=["/fpga/ADC_OE1", "/fpga/ADC_OE2", "/fpga/ADC_SHDN1", "/fpga/ADC_SHDN2", "/ADC_CLK"], parts=["U8", "U30", "U6"], limit=P.ADC_IN_OVER_V, clamp_ma=None, up="P24", down="P24",
         what="U30 outputs ADC_OE1, ADC_OE2, ADC_SHDN1, ADC_SHDN2 and U6 CLK2 (3V3D) into U8 (LTC2292, VDD ADC_3V0)", src="adi-ltc2293-2292-2291-datasheet p2 Absolute Maximum Ratings: digital input voltage, -0.3 V to VDD + 0.3 V",
         no_clamp=LTC_NOTE3 + ", attached to the analog input row only"),
    dict(id="adc_ovdd", kind="unrated", drv="3V3D", rcv="ADC_3V0", nets=["/fpga/adc/3V0"], parts=["U8", "U39", "U25"], limit=None, clamp_ma=None, up="P29", down="P29",
         what="U8 OVDD (3V3D) above VDD (ADC_3V0)", src="adi-ltc2293-2292-2291-datasheet p2: the absolute maximum table is headed OVDD = VDD (Notes 1, 2); no rating for OVDD above VDD (the recommended operating OVDD is 0.5 to 3.6 V, 3 V typical, with no tie to VDD, p5)",
         no_clamp="no rating for OVDD above VDD on the sheet"),
    dict(id="adc_analog", kind="over", drv="3V3A", rcv="ADC_3V0", nets=["/ADC1+", "/ADC1-", "/ADC2+", "/ADC2-"], parts=["U45", "U8"], limit=P.ADC_IN_OVER_V, clamp_ma=None, up="P24", down="P24",
         what="U45 outputs (LT6232, V+ 3V3A) through the 49.9 ohm network into the analog inputs of U8 (VDD ADC_3V0)", src="adi-ltc2293-2292-2291-datasheet p2 Absolute Maximum Ratings: analog input voltage (Note 3), -0.3 V to VDD + 0.3 V",
         no_clamp=LTC_NOTE3),
    dict(id="adc_vcm", kind="unrated", drv="ADC_3V0", rcv="3V3A", nets=["/ADC_VCMA", "/ADC_VCMB"], parts=["U45", "U8"], limit=None, clamp_ma=P.LT_IN_I_MA, up="SQ5", down="SQ5",
         what="U8 VCMA and VCMB outputs (ADC_3V0 side) into the U45 inputs (LT6232, V+ 3V3A), no series resistor", src="adi-lt6232-datasheet p2 Absolute Maximum Ratings: input current +-40 mA (Note 2); no input voltage rating against V+",
         clamp_src="adi-lt6232-datasheet p2: input current +-40 mA", no_clamp=""),
    dict(id="pa_en", kind="over", drv="3V3D", rcv="5V", nets=["/PA_EN"], parts=["U14", "U30"], limit=0.0, clamp_ma=None, up="P41", down="P41",
         what="U30 T2 PA_EN (3V3D) into U14 (TQP5525, VCC1 5V); PA_EN is high while the FPGA transmits", src="qorvo-tqp5525-datasheet p2: recommended operating control voltage high at most VCC1; no absolute maximum for PA_EN",
         no_clamp="no absolute maximum and no clamp-current rating for PA_EN on the sheet (p2, p3: control current high 100 uA max)"),
    dict(id="mix_enbl_abs", kind="abs", drv="3V3D", rcv=None, nets=["/MIX_ENBL"], parts=["U29", "U30"], limit=P.MIX_ENBL_ABS_V, clamp_ma=None, up="", down="",
         what="U30 J4 MIX_ENBL (3V3D) into U29 ENBL (ADL5802), against the pin's ground-referenced limit", src="adi-adl5802-datasheet p5 Table 2: ENBL 5.5 V absolute maximum", no_clamp="the sheet gives no current rating for ENBL"),
    dict(id="mix_enbl_vpos", kind="unrated", drv="3V3D", rcv="5V", nets=["/MIX_ENBL"], parts=["U29", "U30"], limit=None, clamp_ma=None, up="SQ5", down="SQ5",
         what="U30 J4 MIX_ENBL (3V3D) above U29's VPOS (5VF, from 5V through FB13): ENBL held high while VPOS is down", src="adi-adl5802-datasheet p5 Table 2: only ENBL 5.5 V absolute maximum; no rating against VPOS",
         no_clamp="no rating for ENBL above VPOS on the sheet"),
    dict(id="tune_abs", kind="abs", drv="10V", rcv=None, nets=["Net-(U10-VTUNE)"], parts=["U10", "U7"], limit=P.VCO_VTUNE_MAX_V, clamp_ma=None, up="", down="",
         what="U7 output (10V rail, rail-to-rail at most the 10V rail) onto U10 VTUNE", src="adi-hmc431lp4-datasheet p3 Absolute Maximum Ratings: Vtune 0 to +11 V", no_clamp="the sheet gives no current rating for VTUNE"),
    dict(id="tune_vcc", kind="unrated", drv="10V", rcv="3V0", nets=["Net-(U10-VTUNE)"], parts=["U10", "U7"], limit=None, clamp_ma=None, up="SQ5", down="SQ5",
         what="U7 output (up to the 10V rail) onto U10 VTUNE while U10's VCC (3V0, through FB3) is down", src="adi-hmc431lp4-datasheet p3: Vtune 0 to +11 V only; no rating of VTUNE against VCC", no_clamp="no rating for VTUNE with VCC down on the sheet"),
    dict(id="cp_in", kind="over", drv="5V", rcv="10V", nets=["Net-(U1-CP)"], parts=["U1", "U7"], limit=P.TLV_IN_OVER_V, clamp_ma=P.TLV_IN_CLAMP_MA, up="", down="",
         what="U1 CP (charge pump, VP 5V) onto the U7 input (TLV172, V+ 10V), no series resistor", src="ti-tlv172-datasheet p7 7.1: common-mode (V-) - 0.5 V to (V+) + 0.5 V", clamp_src="ti-tlv172-datasheet p7 7.1: input current -10 to +10 mA, transients beyond the voltage rating limited to 10 mA", no_clamp=""),
]
BY_ID = {c["id"]: c for c in CHECKS}


def node_pairs(node: dict) -> list[tuple]:
    """The probe pairs (driver rail node, receiver rail node, limit) that the stored runs keep over the full run."""
    out = []
    for c in CHECKS:
        if c["kind"] in ("over", "unrated"):
            out.append((node[c["drv"]], node[c["rcv"]], c["limit"] if c["limit"] is not None else 0.0))
    return sorted(set(out))


def check_nets(check: dict) -> list[str]:
    """Every net of the cross-rail groups the check's nets belong to (series resistors, jumpers and the nets between them), plus the check's own."""
    out = set(check["nets"])
    for g in IN.cross_rail_nets():
        if set(g["nets"]) & set(check["nets"]):
            out |= set(g["nets"])
    return sorted(out)


def series_r(check: dict) -> dict:
    """Series resistors of the check's nets (both terminals inside the group of the check's first net), from the netlist."""
    nl = IN._nl()
    grp = next((g for g in IN.cross_rail_nets() if check["nets"][0] in g["nets"]), None)
    if grp is None:
        return {}
    nets = set(grp["nets"])
    out = {}
    for ref, c in nl.comps.items():
        if ref[0] == "R" and len(nl.byref[ref]) == 2 and set(nl.byref[ref].values()) <= nets:
            try:
                out[ref] = nl.r(ref)
            except Exception:
                pass
    return out


# ----------------------------------------------------------------------------------------------------------------------- classification of the groups not checked here
RF_PARTS = ("U3", "U10", "U12", "U26", "U29")          # signal nets between these parts carry RF or IF, not logic (netlist values: mixers, VCO, splitters, the LO amplifier)
IO_KEYS = ("VCCO", "VCCIO", "OVDD", "DVDD")


def part_rails() -> dict[str, dict[str, str]]:
    """Per part, the supply rail of each pin group (power hand-over `rail_voltage_at_pin`)."""
    out: dict[str, dict[str, str]] = {}
    for x in IN._ho("power")["rail_voltage_at_pin"]["value"]:
        out.setdefault(x["part"], {})[x["pin_group"]] = x["rail"]
    return out


def io_rail(ref: str) -> str | None:
    """The rail that sets a part's signal levels: the rail of its I/O supply pins (VCCO, VCCIO, OVDD, DVDD) or its only rail; connectors and the regulators / supervisors from their own netlist supply pin."""
    nl = IN._nl()
    pr = part_rails().get(ref)
    if pr and ref in IN.SUPERVISORS:
        return next(r for g, r in pr.items() if g.startswith("VDD"))          # the open-drain output is referenced to VDD, not to the sense pin's rail
    if pr:
        io = {r for g, r in pr.items() if any(k in g for k in IO_KEYS)}
        if len(io) == 1:
            return next(iter(io))
        if len(set(pr.values())) == 1:
            return next(iter(set(pr.values())))
        return None
    if ref in IN.REGS or ref in IN.SUPERVISORS:
        return "3V8"          # U23, U25, U50, U51 are the only ones that appear: their VIN / VDD are on /3V8 (inputs.enable_chain, supervisors)
    if ref[0] == "J" or ref.startswith("CON"):
        rails = {v: k for k, v in IN.rail_nets().items()}
        on = {rails[n] for n in nl.byref[ref].values() if n in rails}
        return next(iter(on)) if len(on) == 1 else None
    return None


def classify(group: dict) -> tuple[str, str]:
    """(class, reason) of a cross-rail group that no check covers, decided from the netlist and the power hand-over."""
    nl = IN._nl()
    refs = sorted({p.split(".")[0] for p in group["pins"]})
    plain = [r for r in refs if not (r.startswith("JP") or r.startswith("FB"))]
    if "J1" in plain:
        return "usb", "USB connector net: VBUS and the D+ and D- lines against the FT2232H are SEQ-05 (USB plugged in with 12 V off), not a rail-to-rail level difference at a board pin"
    if len(plain) == 1:
        return "single_part", f"only one part ({plain[0]} {nl.comps[plain[0]]['value']}) is on the net group; the others are jumpers and ferrites that join its own nets (the mixer's IF outputs and its supply feed): no second rail"
    rails = {r: io_rail(r) for r in plain}
    if all(rails.values()) and len(set(rails.values())) == 1:
        return "same_rail", f"every part on the net takes its signal levels from {next(iter(set(rails.values())))} ({', '.join(f'{r} {nl.comps[r]['value']}' for r in plain)}): no level difference between rails"
    if all(r in RF_PARTS for r in plain):
        return "rf", f"RF or IF signal net between {', '.join(f'{r} {nl.comps[r]['value']}' for r in plain)}: no logic level, no supply-referenced pin limit (signal levels are the rf_chain and if_adc domains')"
    if any(r == "U14" for r in plain) and all(r in ("U14", "U30") for r in plain):
        return "detector", "U14 DET is a detector voltage of at most 0.38 V (qorvo-tqp5525-datasheet p3, DC detector voltage with no RF): below every limit of the FPGA pin on any rail"
    return "unclassified", "not classified"


CLASS_REASON = {
    "single_part": "one part only on the net group (the others are jumpers or ferrites joining its own nets): no second rail",
    "same_rail": "every part on the net takes its signal levels from the same rail (derived from the power hand-over and the netlist, tested): no level difference between rails",
    "usb": "USB connector net: VBUS, D+ and D- against the FT2232H are SEQ-05 (USB plugged in with 12 V off)",
    "rf": "RF or IF signal net between RF parts (the VCO, mixer, splitters and LO amplifier): no logic level and no supply-referenced pin limit; its levels are the rf_chain and if_adc domains'",
    "detector": "U14 DET output is a detector voltage of at most 0.38 V (qorvo-tqp5525-datasheet p3): below every limit of the FPGA pin on any rail",
}


def groups() -> list[dict]:
    """Every cross-rail group, with the checks that cover it (by net) or its classification."""
    cov: dict[str, list[str]] = {}
    for c in CHECKS:
        for n in c["nets"]:
            cov.setdefault(n, []).append(c["id"])
    out = []
    for g in IN.cross_rail_nets():
        ids = sorted({i for n in g["nets"] for i in cov.get(n, [])})
        d = {"nets": g["nets"], "pins": g["pins"], "checks": ids}
        if not ids:
            d["class"], d["reason"] = classify(g)
        out.append(d)
    return out


# ----------------------------------------------------------------------------------------------------------------------- measurement
def _z(x: float) -> float:
    return 0.0 if abs(x) < 1e-6 else x                 # a difference that stays at or below zero ends the run at numerical zero (1e-20): not a level


def _stat(res: dict, c: dict, node: dict) -> dict:
    st = res["stats"]
    if c["kind"] == "abs":
        pr = st["probes"][node[c["drv"]]]
        return {"max": _z(pr["max"]), "t_over": None}
    pr = st["pairs"][f"{node[c['drv']]}-{node[c['rcv']]}"]
    return {"max": _z(pr["max"]), "t_over": pr["t_over"] if c["limit"] is not None else None}


def analyse() -> dict:
    from analysis.sequencing.models import powerup as PU
    from analysis.sequencing.models import removal as RM
    from analysis.sequencing.sim import powerup as SU
    from analysis.sequencing.sim import removal as SR
    node = PU.NODE
    runs = {"up": {j["name"]: SU.load(j) for j in PU.jobs()}, "down": {j["name"]: SR.load(j) for j in RM.jobs() if RM.CORNERS[j["name"]]["paths"] == "none"}}
    typ = {"up": "typ", "down": "un_typ_r"}
    nl = IN._nl()
    bat = sorted(r for r, c in nl.comps.items() if "BAT54" in c["value"].upper())
    out: dict[str, Any] = {"checks": {}, "groups": groups(), "assumption": A_HIGH, "bat54": bat}
    for c in CHECKS:
        rr = series_r(c)
        d: dict[str, Any] = {"series_r": rr, "phases": {}}
        for ph in ("up", "down"):
            m = {k: _stat(r, c, node) for k, r in runs[ph].items()}
            worst = max(m, key=lambda k: m[k]["max"])
            tov = {k: v["t_over"] or 0.0 for k, v in m.items()}
            d["phases"][ph] = {"typ": m[typ[ph]]["max"], "worst": m[worst]["max"], "corner": worst, "t_over_max": max(tov.values()) if c["limit"] is not None and c["kind"] != "abs" else None,
                               "t_over_corner": max(tov, key=tov.get) if c["limit"] is not None and c["kind"] != "abs" else None}
        out["checks"][c["id"]] = d
    return out
