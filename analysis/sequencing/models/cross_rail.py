"""SEQ-04: pins driven from another rail (`brd-03` step 5): the level difference over time against the receiving pin's absolute maximum.

For every cross-rail net group of the netlist (`inputs.cross_rail_nets()`: nets that join pins of parts on different supply rails, series resistors up to 10 kohm and jumpers joined), the group is
either CHECKED here (a driver rail, a receiver rail, a pin rating) or CLASSIFIED with a reason that is derived from the netlist and tested (`classify()`), never typed per net.

A driven pin sits at its driver's supply rail (A-HIGH: the worst state of a pin, driven high; a pin that is low or tri-stated adds nothing). The level difference of a check is the driver rail minus the receiver rail
(`over`: against `receiver rail + limit`), the driver rail alone against a ground-referenced limit (`abs`), or a difference with no rating on file (`unrated`: judged by nothing, flagged). The waveforms are the stored
runs of SEQ-01 (`sim/powerup/`: the corners of `models/powerup.py`, from zero volts; `corner_counts()` gives the numbers) and SEQ-03 (`sim/removal/`: the sheets-only corners of `models/removal.py`, each with the PA on and with the PA off, 12 V removed from the running state);
the maximum, the time above the limit and the corner come from each run's own statistics of the FULL run (`sim/tran.py`: the pairs listed by `node_pairs()` are the decks' own).
At power-up the in-range value is kept apart: the regulators fed from 3V8 are specified only above a minimum input (`gate_of()`: LD39200 1.25 V, LP5907 2.2 V), so the difference is also taken over the instants where 3V8 is in that range (`sim/tran.py` `gated`); the value over the
whole run (raw) is kept and flagged as below the specified range. `ABS_MAX_RULE` is the one rule by which a pin excursion beyond an absolute maximum is rated A or B (findings P24, N6, P27, P37, P38, P39, P41, SQ3 and SQ5 apply it). A pin with no clamp-current rating on file is flagged, not passed; where a series resistor
exists in the netlist the current into the pin's clamp is bounded by (difference - limit) / R.
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np

from analysis.sequencing import inputs as IN
from analysis.sequencing import parts_seq as P

ABS_MAX_RULE = ("Rule for an absolute-maximum excursion on a power cycle as built (applied by findings P24, N6, P27, P37, P38, P39, P41, SQ3 and SQ5): the state rated is the worst FORESEEABLE state of the board as built, stated together with the milder one. "
                "A when (1) the excursion beyond the absolute maximum happens on every cycle at the TYPICAL corner as built (foreseeable handling such as 12 V removed while the radar transmits, the PA on, counts), AND (2) a source able to supply it drives a credible path "
                "(a pin-to-supply structure implied by a datasheet rating, such as 'VP to VDD' or 'OUT to IN', counts; a path on the sheets counts), AND (3) the peak current through that unrated structure reaches 100 mA or more (the latch-up test current that LTC2292 Note 3 quotes, "
                "adi-ltc2293-2292-2291-datasheet p5: 'input currents of greater than 100 mA below GND or above VDD without latchup'; applied to the other parts as a stated assumption, not a rating of theirs) or exceeds a stated rating. "
                "Otherwise B, and the finding states which of the three conditions fails and by how much. Every finding that applies the rule states conditions (1), (2) and (3) in these words, with its numbers and the resulting severity.")
RULE_CURRENT_MA = 100.0     # condition (3): latch-up test current of LTC2292 Note 3 (adi-ltc2293-2292-2291-datasheet p5), a stated assumption for the other parts
RATED_BOUND = "rated_bound"          # the `corner` of a row whose worst is the running state at the rated-bound rails (`static_level`)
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
    dict(id="pa_en", kind="over", drv="3V3D", rcv="5V", nets=["/PA_EN"], parts=["U14", "U30"], limit=0.0, clamp_ma=None, up="P41", down="P41", pa="on",
         what="U30 T2 PA_EN (3V3D) into U14 (QPA9501TR13, VCC1 5V); PA_EN is high only while the PA is on (the firmware's ramp state), so the removal rows are the PA-on corners",
         src="qorvo-qpa9501-datasheet p2: PA enable high at most VCC1 (recommended operating), no absolute maximum for PA_EN; p3: 'Apply VCC prior to turning on or pulsing PA enable. Turn off PA enable prior to turning off VCC.'",
         no_clamp="no absolute maximum and no clamp-current rating for PA_EN on the sheet (p2: PA enable current 100 uA max)"),
    dict(id="mix_enbl_abs", kind="abs", drv="3V3D", rcv=None, nets=["/MIX_ENBL"], parts=["U29", "U30"], limit=P.MIX_ENBL_ABS_V, clamp_ma=None, up="", down="",
         what="U30 J4 MIX_ENBL (3V3D) into U29 ENBL (ADL5802), against the pin's ground-referenced limit", src="adi-adl5802-datasheet p5 Table 2: ENBL 5.5 V absolute maximum", no_clamp="the sheet gives no current rating for ENBL"),
    dict(id="mix_enbl_vpos", kind="unrated", drv="3V3D", rcv="5V", nets=["/MIX_ENBL"], parts=["U29", "U30"], limit=None, clamp_ma=None, up="SQ5", down="SQ5",
         what="U30 J4 MIX_ENBL (3V3D) above U29's VPOS (5VF, from 5V through FB13): ENBL held high while VPOS is down", src="adi-adl5802-datasheet p5 Table 2: only ENBL 5.5 V absolute maximum; no rating against VPOS",
         no_clamp="no rating for ENBL above VPOS on the sheet"),
    dict(id="tune_abs", kind="abs", drv="10V", rcv=None, nets=["Net-(U10-VTUNE)"], parts=["U10", "U7"], limit=P.VCO_VTUNE_MAX_V, clamp_ma=None, up="", down="",
         what="U7 output (10V rail, rail-to-rail at most the 10V rail) onto U10 VTUNE", src="adi-hmc431lp4-datasheet p3 Absolute Maximum Ratings: Vtune 0 to +11 V", no_clamp="the sheet gives no current rating for VTUNE"),
    dict(id="tune_vcc", kind="unrated", drv="10V", rcv="3V0", nets=["Net-(U10-VTUNE)"], parts=["U10", "U7"], limit=None, clamp_ma=None, up="SQ5", down="SQ5",
         only_rcv_off=True,
         what="U7 output (up to the 10V rail) onto U10 VTUNE while U10's VCC (3V0, through FB3) is down", src="adi-hmc431lp4-datasheet p3: Vtune 0 to +11 V only; no rating of VTUNE against VCC", no_clamp="no rating for VTUNE with VCC down on the sheet"),
    dict(id="cp_in", kind="over", drv="5V", rcv="10V", nets=["Net-(U1-CP)"], parts=["U1", "U7"], limit=P.TLV_IN_OVER_V, clamp_ma=P.TLV_IN_CLAMP_MA, up="", down="",
         what="U1 CP (charge pump, VP 5V) onto the U7 input (TLV172, V+ 10V), no series resistor", src="ti-tlv172-datasheet p7 7.1: common-mode (V-) - 0.5 V to (V+) + 0.5 V", clamp_src="ti-tlv172-datasheet p7 7.1: input current -10 to +10 mA, transients beyond the voltage rating limited to 10 mA", no_clamp=""),
]
BY_ID = {c["id"]: c for c in CHECKS}


def static_level(check: dict) -> float | None:
    """The running state at the rated-bound rails, the worst set of the states table (`models/states.py` `static_checks`, case `worst`): driver rail at the highest and receiver rail at the lowest value of the power hand-over's rated-bound band. A level difference
    of a driven pin that stays for as long as the board runs, so it is a worst case of the check beside the tolerance corners of the runs; only the checks of kind `over` (a limit above the receiving rail) have one."""
    if check["kind"] != "over":
        return None
    return IN.rail_v(check["drv"], "rated_bound")["max"] - IN.rail_v(check["rcv"], "rated_bound")["min"]


def gate_of(check: dict) -> dict | None:
    """The input-range gate of a check at power-up: the regulators of the check's two rails that are fed from 3V8 are specified only for a 3V8 at or above their minimum input (LD39200 1.25 V, `parts_seq.LD_VIN_OP_MIN_V`, st-ld39200-datasheet p7: the enable thresholds are
    specified for 1.25 V < VIN < 6.0 V; LP5907 2.2 V, `parts_seq.LP_VIN_MIN_V`, ti-lp5907-datasheet p4 5.3). The gate is the largest of them: below it the regulators' start (enable thresholds, dropout) is not specified and the model there is not a sheet value. None for a check
    whose rails are not fed from 3V8."""
    from analysis.sequencing.models import powerup as PU
    nl = IN._nl()
    regs = {}
    for ref, (vin, rail) in {**PU.FIXED_LDOS, **PU.ADJ_LDOS}.items():
        if vin == "3V8" and rail in (check["drv"], check.get("rcv")):
            regs[ref] = P.LP_VIN_MIN_V if "LP5907" in nl.comps[ref]["value"].upper() else P.LD_VIN_OP_MIN_V
    if not regs:
        return None
    ref = max(regs, key=regs.get)
    return {"rail": "3V8", "level": regs[ref], "reg": ref, "regs": sorted(regs)}


def gated_pairs(node: dict) -> list[tuple]:
    """(driver node, receiver node, gate probe, gate level, limit) of every gated check: the stored power-up runs keep the largest difference over the instants where 3V8 is in the regulators' specified input range."""
    out = []
    for c in CHECKS:
        g = gate_of(c)
        if g and c["kind"] in ("over", "unrated"):
            out.append((node[c["drv"]], node[c["rcv"]], node["3V8"], g["level"], c["limit"] if c["limit"] is not None else 0.0))
    return sorted(set(out))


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
        return "detector", f"U14 DET is the PA's detector output: at most {P.PA_DET_NOISE_MAX_V:g} V with no RF ({P.PAQ} p2, QPA9501), under the {P.FP_IO_ABS_OVER_V:g} V that an FPGA pin tolerates above an unpowered bank (amd-ds181-artix7-datasheet p1); it rises with RF only while the PA transmits, which needs PA_EN from U30 (R300 holds it low until the FPGA drives it) and 5V up"
    return "unclassified", "not classified"


CLASS_REASON = {
    "single_part": "one part only on the net group (the others are jumpers or ferrites joining its own nets): no second rail",
    "same_rail": "every part on the net takes its signal levels from the same rail (derived from the power hand-over and the netlist, tested): no level difference between rails",
    "usb": "USB connector net: VBUS, D+ and D- against the FT2232H are SEQ-05 (USB plugged in with 12 V off)",
    "rf": "RF or IF signal net between RF parts (the VCO, mixer, splitters and LO amplifier): no logic level and no supply-referenced pin limit; its levels are the rf_chain and if_adc domains'",
    "detector": f"U14 DET is the PA's detector output: at most {P.PA_DET_NOISE_MAX_V:g} V with no RF (qorvo-qpa9501-datasheet p2), under the {P.FP_IO_ABS_OVER_V:g} V an FPGA pin tolerates above an unpowered bank (amd-ds181-artix7-datasheet p1); it rises with RF only while the PA transmits, which needs U30 to drive PA_EN",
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


RCV_OFF_FRAC = 0.9          # a receiver rail counts as down (VCC-down) below this fraction of the lowest value of its rated-bound band (power.yaml): an assumption of this analysis, the sheet gives no VCC-down level for the pin


def rcv_off_level(check: dict) -> float:
    """The level below which the receiving rail of a check that applies only with it down (`only_rcv_off`) counts as down: RCV_OFF_FRAC of the lowest value of its rated-bound band."""
    return RCV_OFF_FRAC * IN.rail_v(check["rcv"], "rated_bound")["min"]


def _rcv_off_phase(up: dict, c: dict, node: dict, t_check: bool) -> dict:
    """Power-up phase of a check that applies only with its receiver rail down (the same `only_rcv_off` filter as the states table): the largest driver minus receiver difference over the instants of each stored run where the receiver rail is below
    `rcv_off_level`, the full-run maximum kept as `raw` (3V0 up: the pin is in normal operation and its own limit is the check tune_abs)."""
    lvl = rcv_off_level(c)
    m, raw = {}, {}
    for k, r in up.items():
        a, b = np.array(r["v"][node[c["drv"]]]), np.array(r["v"][node[c["rcv"]]])
        d, mk = a - b, b < lvl
        m[k] = {"max": _z(float(d[mk].max())) if mk.any() else 0.0, "t_over": None}
        raw[k] = float(d.max())
    ph = _phase(m, "typ", t_check)
    ph["rcv_off"] = {"level": lvl, "frac": RCV_OFF_FRAC, "rcv": c["rcv"], "raw_typ": raw["typ"], "raw_worst": max(raw.values()), "raw_corner": max(raw, key=raw.get)}
    return ph


def corner_counts() -> dict:
    """Number of runs behind the rows, computed from the corner tables: power-up corners, removal corners without assumed paths (sheets-only) with the PA on and with the PA off."""
    from analysis.sequencing.models import powerup as PU
    from analysis.sequencing.models import removal as RM
    on = [k for k in RM.SHEETS_ONLY if RM.CORNERS[k]["pa"] == "on"]
    off = [k for k in RM.SHEETS_ONLY if RM.CORNERS[k]["pa"] == "off"]
    return {"up": len(PU.CORNERS), "down": len(RM.SHEETS_ONLY), "down_pa_on": len(on), "down_pa_off": len(off), "down_with_paths": len(RM.WITH_PATHS)}


def _demand(style: str, v: np.ndarray, inom: float, vn: float) -> np.ndarray:
    """Current a load of the removal decks draws at voltage v (the decks' own load styles: `r` proportional, `ci` constant down to half the nominal then proportional, `h` full above 70 % and none below 50 %)."""
    v = np.maximum(v, 0.0)
    if style == "r":
        return inom * v / vn
    if style == "ci":
        return inom * np.minimum(1.0, v / (0.5 * vn))
    return inom * np.clip((v - 0.5 * vn) / (0.2 * vn), 0.0, 1.0)


def draw_back(res: dict, name: str, limit: float) -> dict:
    """The mechanism of the ADF4158 VP excursion (check `adf_vp`) in one removal run: while 3V3A (AVDD) is more than `limit` above 5V (VP), the loads of the 5V node (the mixer's VPOS, with the PA when it is on, power.yaml) could be fed from 3V3A through the part's
    AVDD-to-VP structure and FB2. Their demand at the 5V voltage of the run (their own load style in the deck), integrated over the excursion, against what the capacitors of 3V8 and 3V3A hold (U18 and U24 output capacitance, power.yaml, at the corner's capacitance case) between the
    3V3A voltage at the start and at the end of the excursion. Read from the stored (thinned, 8 mV) waveform on a 1 us grid."""
    from analysis.sequencing.models import powerup as PU
    from analysis.sequencing.models import removal as RM
    c = RM.CORNERS[name]
    node = PU.NODE
    t = np.array(res["t_s"])
    tt = np.arange(RM.T_REM, RM.T_REM + 0.05, 1e-6)
    g = {k: np.interp(tt, t, np.array(res["v"][node[k]])) for k in ("5V", "3V3A", "3V8")}
    mask = (g["3V3A"] - g["5V"]) > limit
    style = RM.MODELS[c["model"]]
    style = style if isinstance(style, str) else style.get("5V", "r")
    inom = IN.direct_loads("5V", "typ" if c["load"] == "typ" else "max", exclude=PU.PA_LOAD_IDS if c["pa"] == "off" else ())
    vn = IN.rail_v("5V")["nom"]
    cap = {"min": "min_f", "typ": "typ_f", "max": "max_f"}[c["caps"]]
    oc = IN.output_caps()
    c_av = oc["U18"][cap] + oc["U24"][cap]
    if not mask.any():
        return {"corner": name, "pa": c["pa"], "t_over_s": 0.0, "i_load_a": inom, "c_avail_f": c_av}
    i = _demand(style, g["5V"], inom, vn)
    k0, k1 = int(np.flatnonzero(mask)[0]), int(np.flatnonzero(mask)[-1])
    dt = 1e-6
    q = float(np.sum(i[mask]) * dt)
    return {"corner": name, "pa": c["pa"], "t_over_s": float(np.sum(mask) * dt), "t_start_s": float(tt[k0] - RM.T_REM), "t_end_s": float(tt[k1] - RM.T_REM), "peak_diff_v": float(np.max((g["3V3A"] - g["5V"])[mask])),
            "i_load_a": inom, "i_peak_a": float(np.max(i[mask])), "q_draw_c": q, "c_avail_f": c_av, "v3v3a_start": float(g["3V3A"][k0]), "v3v3a_end": float(g["3V3A"][k1]),
            "q_avail_c": float(c_av * (g["3V3A"][k0] - g["3V3A"][k1])), "v3v8_start": float(g["3V8"][k0]), "v3v8_end": float(g["3V8"][k1]), "dropout_end_v": float(g["3V8"][k1] - g["3V3A"][k1]), "load_style": style}


def _phase(m: dict, typ_name: str, t_check: bool) -> dict:
    worst = max(m, key=lambda k: m[k]["max"])
    tov = {k: v["t_over"] or 0.0 for k, v in m.items()}
    return {"typ": m[typ_name]["max"], "worst": m[worst]["max"], "corner": worst, "t_over_max": max(tov.values()) if t_check else None, "t_over_corner": max(tov, key=tov.get) if t_check else None}


def analyse() -> dict:
    from analysis.sequencing.models import powerup as PU
    from analysis.sequencing.models import removal as RM
    from analysis.sequencing.sim import powerup as SU
    from analysis.sequencing.sim import removal as SR
    node = PU.NODE
    up = {j["name"]: SU.load(j) for j in PU.jobs()}
    down_jobs = {j["name"]: j for j in RM.jobs() if RM.CORNERS[j["name"]]["paths"] == "none"}
    down = {k: SR.load(j) for k, j in down_jobs.items()}
    nl = IN._nl()
    bat = sorted(r for r, c in nl.comps.items() if "BAT54" in c["value"].upper())
    out: dict[str, Any] = {"checks": {}, "groups": groups(), "assumption": A_HIGH, "bat54": bat, "counts": corner_counts(), "rule": ABS_MAX_RULE}
    for c in CHECKS:
        rr = series_r(c)
        gate = gate_of(c)
        d: dict[str, Any] = {"series_r": rr, "phases": {}, "gate": gate}
        t_check = c["limit"] is not None and c["kind"] != "abs"
        m_up = {k: _stat(r, c, node) for k, r in up.items()}
        ph = _phase(m_up, "typ", t_check)
        if gate and c["kind"] in ("over", "unrated"):
            key = f"{node[c['drv']]}-{node[c['rcv']]}|{node['3V8']}>={gate['level']}"
            gm = {}
            for k, r in up.items():
                st = r["stats"]["gated"][key]
                gm[k] = {"max": _z(st["max"] if st["max"] is not None else 0.0), "t_over": st["t_over"] if c["limit"] is not None else None, "gate_v": st["gate_v_at_max"]}
            raw = ph
            ph = _phase(gm, "typ", t_check)
            t = np.array(up[raw["corner"]]["t_s"])
            tmax = up[raw["corner"]]["stats"]["pairs"][f"{node[c['drv']]}-{node[c['rcv']]}"]["t_max"]
            ph["raw"] = {"typ": raw["typ"], "worst": raw["worst"], "corner": raw["corner"], "t_over_max": raw["t_over_max"], "v3v8_at_max": float(np.interp(tmax, t, np.array(up[raw["corner"]]["v"][node["3V8"]]))), "t_max_s": tmax}
            ph["gate_v_at_max"] = gm[ph["corner"]]["gate_v"]
        stat = static_level(c)
        if stat is not None:
            ph["static"] = stat
            if stat > ph["worst"]:          # one worst figure per quantity: the running state at the rated-bound rails is the same set as the states table's `worst`; the run maximum stays as `transient`
                ph["transient"] = {"worst": ph["worst"], "corner": ph["corner"], "gate_v_at_max": ph.get("gate_v_at_max")}
                ph["worst"], ph["corner"] = stat, RATED_BOUND
        if c.get("only_rcv_off"):
            ph = _rcv_off_phase(up, c, node, t_check)
        d["phases"]["up"] = ph
        names = [k for k in down if c.get("pa", "any") in ("any", RM.CORNERS[k]["pa"])]
        m_dn = {k: _stat(down[k], c, node) for k in names}
        d["phases"]["down"] = _phase(m_dn, "un_typ_r", t_check)
        d["pa"] = {}
        for pa, typ_name in (("on", "un_typ_r"), ("off", "un_typ_r_pa0")):
            sel = {k: v for k, v in m_dn.items() if RM.CORNERS[k]["pa"] == pa}
            d["pa"][pa] = _phase(sel, typ_name, t_check) if sel else None
        out["checks"][c["id"]] = d
    # PA enable against the QPA9501 sequencing rule: the time PA_EN is above its low level while VCC is below its minimum, PA-on corners
    key = f"{node['3V3D']}|{P.PA_EN_LOW_MAX_V}|above&{node['5V']}|{P.PA_VCC_MIN_V}|below"
    # corners where 3V3D holds its own charge (the FPGA's loads stop at their lockout, style h) are left out: the FPGA is below its lockout there, the pad no longer drives PA_EN high (A-HIGH is not credible), and 3V3D would count for the whole run
    held = sorted(k for k in down if RM.CORNERS[k]["pa"] == "on" and RM.hold_cause(k, "3V3D") == "own_charge")
    on = {k: down[k]["stats"]["both"][key] for k in down if RM.CORNERS[k]["pa"] == "on" and k not in held}
    out["pa_en_seq"] = {"typ_s": on["un_typ_r"], "worst_s": max(on.values()), "corner": max(on, key=on.get), "min_s": min(on.values()), "n": len(on), "held_excluded": held, "td_min_s": P.PA_TD_MIN_S, "rule": P.PA_SEQ_RULE}
    # the mechanism of the ADF4158 VP excursion: typical and worst corner, PA on and PA off
    lim = BY_ID["adf_vp"]["limit"]
    mech = {}
    for pa in ("on", "off"):
        ph = out["checks"]["adf_vp"]["pa"][pa]
        mech[pa] = {"typ": draw_back(down["un_typ_r" if pa == "on" else "un_typ_r_pa0"], "un_typ_r" if pa == "on" else "un_typ_r_pa0", lim), "worst": draw_back(down[ph["corner"]], ph["corner"], lim)}
    out["draw_back"] = mech
    return out
