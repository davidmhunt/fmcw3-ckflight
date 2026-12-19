"""The sensitive supply pins of the board from the netlist, the path each takes back to its regulator, and the capacitors on it (`brd-06` step 1, SNS-01).

A sensitive pin group is the set of supply pins of one part that sit on one net (one series path to the regulator). The walk starts at each supply pin of the
part and follows the net through series elements (a ferrite bead `FB*` except FB11, the 27 ohm `R302` of the PA's first stage, the 0.6 nH chokes `L2` and `L4` of the
LNAs) until it reaches a regulator output net of power.yaml's `rail_setpoints`. Everything else is a node: the capacitors from a node to GND are its decoupling, and the
RF chokes `L1` and `L3` (bias inductors of the gain blocks to their RF output pins) are branches the walk reports but does not follow.

`supply_pins(nl, rail_nets)` is pure (a netlist in, a list of groups out) and is cross-checked by a test against power.yaml's `rail_voltage_at_pin`.
"""
from __future__ import annotations

from collections import deque
from typing import Any

SERIES_PREFIX = "FB"
SERIES_BEAD_EXCLUDED = {"FB11"}              # the 12 V input bead, ahead of every regulator
SERIES_CHOKES = {"L2", "L4"}                 # 0.6 nH chokes in the LNAs' supply path
SERIES_RES = {"R302"}                        # 27 ohm between the PA's VCC1 and VCC2 nodes
BIAS_CHOKES = {"L1", "L3"}                   # TRF37A73 bias inductors: VCC to RFOUT, a branch to the RF path (SNS-03)
# The supply pins of each sensitive part (the netlist's own pin numbers); a pin on GND, an RF net or a signal net is not listed.
PIN_SPEC = {
    "U10": ["20"], "U1": ["6", "7", "8", "18", "19", "22"], "U7": ["5"], "U14": ["18", "19", "20"], "U9": ["1"], "U13": ["1"], "U11": ["6"], "U16": ["6"],
    "U29": ["6", "13", "24"], "U45": ["4"], "U8": ["7", "10", "18", "63", "32", "49"], "Y2": ["4"], "U6": ["5"],
}
# Pins of a sensitive part that the netlist (or the part's sheet) makes a supply or bias pin and that this analysis does not cover as a supply path, each with its reason (N6, S3).
# `fed_pins` finds every pin of a part that a regulator rail reaches through a series element (the path of PIN_SPEC) or through one resistor; a test requires that set to be covered
# (PIN_SPEC) or excluded here, and that an excluded pin is still fed (or, for U14.9, still not fed) as the reason says.
EXCLUDED_PINS = {
    ("U14", "9"): "VCC3, the third-stage supply of the QPA9501 (qorvo-qpa9501-datasheet p6): the net Net-(C306-Pad2) holds only U14.9, C306 and C307 and no DC feed, so there is no supply path to analyse; "
                  "the missing feed is rf_chain finding R1 (the third stage unfed), not a ripple question",
    ("U11", "1"): "V_ENABLE of the SKY65404: a logic input fed from the LNA's supply net Net-(C49-Pad1) through R22 (100 ohm), drawing the enable current only; it carries the ripple of the LNA's own supply (U11:6 row) behind R22",
    ("U16", "1"): "V_ENABLE of the SKY65404: a logic input fed from the LNA's supply net Net-(C58-Pad1) through R23 (100 ohm), drawing the enable current only; it carries the ripple of the LNA's own supply (U16:6 row) behind R23",
    ("U29", "3"): "IF1+ open-collector output: the pull-up R51 from 5VF is the path of the PA keying lines, modelled in sns04_if (A-CM), not a supply pin",
    ("U29", "4"): "IF1- open-collector output: the pull-up R52 from 5VF is the path of the PA keying lines, modelled in sns04_if (A-CM), not a supply pin",
    ("U29", "15"): "IF2- open-collector output: the pull-up R53 from 5VF, same path as channel 1 (sns04_if), not a supply pin",
    ("U29", "16"): "IF2+ open-collector output: the pull-up R54 from 5VF, same path as channel 1 (sns04_if), not a supply pin",
    ("U29", "12"): "VSET, the gain-set input, fed from 5VF through R49 (2 kohm; R50 is DNP, so no divider and no capacitor): the ripple of 5VF reaches VSET one to one and moves the gain through the sheet's gain against VSET "
                   "(adi-adl5802-datasheet p7 Figure 5 and p12 Figure 29); it is covered as a gain row, sns03_mixer_vset_am (the pin draws control current only and has no supply path of its own)",
    ("U8", "19"): "SENSEB, the full-scale select of the LTC2292 (ltc2292 p12), tied to the ADC 3V0 rail through R20: a static configuration level, no supply path of its own (the converter's supply rejection is not on file, 0 dB credit)",
    ("U8", "60"): "MODE, the output-format select of the LTC2292, tied to the ADC 3V0 rail through R91: a static configuration level, no supply path of its own",
    ("U8", "62"): "SENSEA, the full-scale select of the LTC2292, tied to the ADC 3V0 rail through R93: a static configuration level, no supply path of its own",
}
RAIL_OF_NET_PREFER = ("3V0", "ADC_3V0", "5V", "3V3A", "3V3D", "10V", "3V8", "5V6", "12V", "1V8", "1V0")


def _is_series(ref: str) -> bool:
    return (ref.startswith(SERIES_PREFIX) and ref not in SERIES_BEAD_EXCLUDED) or ref in SERIES_CHOKES or ref in SERIES_RES


def walk(nl: Any, start_net: str, rail_nets: dict[str, str]) -> dict[str, Any]:
    """From a pin's net to its regulator output: the series elements crossed (in order) and the nets visited."""
    rail_by_net = {v: k for k, v in rail_nets.items()}
    seen = {start_net}
    queue: deque = deque([(start_net, ())])
    best = None
    while queue:
        net, via = queue.popleft()
        if net in rail_by_net:
            if best is None or len(via) < len(best[1]):
                best = (net, via)
            continue
        for ref, pin in nl.nets.get(net, []):
            if not _is_series(ref):
                continue
            for op, onet in nl.byref[ref].items():
                if op == pin or onet == net or onet in seen or onet == "GND":
                    continue
                seen.add(onet)
                queue.append((onet, via + ((ref, net, onet),)))
    if best is None:
        return {"rail_net": None, "rail": None, "series": [], "nets": sorted(seen)}
    nets = [start_net] + [o for _, _, o in best[1]]
    return {"rail_net": best[0], "rail": rail_by_net[best[0]], "series": [r for r, _, _ in best[1]], "nets": nets}


def caps_on(nl: Any, net: str) -> list[dict]:
    """Capacitors with one pin on `net` and the other on GND (a feed-forward or series capacitor between two signal nets is not decoupling)."""
    out = []
    for ref, pin in nl.nets.get(net, []):
        if not ref.startswith("C") or nl.comps[ref]["value"].upper() == "DNP":
            continue
        others = {n for p, n in nl.byref[ref].items() if n != net}
        if others != {"GND"}:
            continue
        out.append({"ref": ref, "value": nl.comps[ref]["value"], "mpn": nl.comps[ref]["mpn"], "fp": nl.comps[ref]["fp"]})
    return sorted(out, key=lambda r: (r["ref"][0], int("".join(ch for ch in r["ref"] if ch.isdigit()) or 0)))


def supply_pins(nl: Any, rail_nets: dict[str, str]) -> list[dict]:
    """Every sensitive pin group: part, pins, net, regulator rail, series elements, and the capacitors on each net of the path."""
    groups: list[dict] = []
    for part, pins in PIN_SPEC.items():
        by_net: dict[str, list[str]] = {}
        for p in pins:
            by_net.setdefault(nl.byref[part][p], []).append(p)
        for net, ps in by_net.items():
            w = walk(nl, net, rail_nets)
            branches = [r for r, _ in nl.nets.get(net, []) if r in BIAS_CHOKES]
            groups.append({"part": part, "pins": sorted(ps, key=int), "net": net, "rail": w["rail"], "rail_net": w["rail_net"], "series": w["series"], "path_nets": w["nets"],
                           "caps": {n: caps_on(nl, n) for n in w["nets"]}, "branches": branches})
    return groups


def group_key(g: dict) -> str:
    return f"{g['part']}:{','.join(g['pins'])}"


# ----------------------------------------------------------------------------------------------------------------------- the inventory rows (SNS-01 step 1)
LABELS = {
    "U10:20": ("sns01_c_u10", "VCO U10 (HMC431LP4) VCC"), "U1:6,7,8,18,19": ("sns01_c_u1_avdd", "PLL U1 (ADF4158) AVDD, DVDD and SDVDD"), "U1:22": ("sns01_c_u1_vp", "PLL U1 charge-pump supply VP"),
    "U7:5": ("sns01_c_u7", "tune amplifier U7 (TLV172) V+"), "U14:18,19": ("sns01_c_u14_vcc2", "PA U14 (QPA9501) VCC2, pins 18 and 19"), "U14:20": ("sns01_c_u14_vcc1", "PA U14 VCC1 behind R302"),
    "U9:1": ("sns01_c_u9", "gain block U9 (TRF37A73, RX1) VCC"), "U13:1": ("sns01_c_u13", "gain block U13 (TRF37A73, RX2) VCC"), "U11:6": ("sns01_c_u11", "LNA U11 (SKY65404, RX1) VCC"),
    "U16:6": ("sns01_c_u16", "LNA U16 (SKY65404, RX2) VCC"), "U29:6,13,24": ("sns01_c_u29", "mixer U29 (ADL5802) VPOS, the net 5VF"), "U45:4": ("sns01_c_u45", "IF amplifier U45 (LT6232) V+"),
    "U8:7,10,18,63": ("sns01_c_u8_vdd", "converter U8 (LTC2292) VDD, the ADC 3V0 rail"), "U8:32,49": ("sns01_c_u8_ovdd", "converter U8 OVDD on the 3V3D rail"),
    "Y2:4": ("sns01_c_y2", "reference TCXO Y2 supply"), "U6:5": ("sns01_c_u6", "clock buffer U6 (PL133-37) VDD"),
}


def dc_volts(rows: list[dict], rail: str) -> dict[str, float]:
    """The DC voltage of a rail at the supply pins (power.yaml rows): typical, ambient minimum and maximum."""
    r = next(r for r in rows if r["rail"] == rail and "ENABLE" not in r["pin_group"])
    return {"typ": r["typ_v"], "min": r["min_v"], "max": r["max_v"]}


def analyse(nl: Any, rail_nets: dict[str, str], rows_of: Any, esr_ohm: float) -> dict[str, Any]:
    """Every sensitive pin group with the derated capacitance on its own net (typical at the typical rail voltage; minimum at the highest, 70 C) and its path."""
    from analysis.supply_noise.models import caps as CP
    out = []
    for g in supply_pins(nl, rail_nets):
        key = group_key(g)
        row, label = LABELS[key]
        v = dc_volts(rows_of(g["part"]), g["rail"])
        own = g["caps"][g["net"]]
        if not own:                      # an LNA's own pin net has no capacitor: the first net of its path that has one stands for it (stated in the note)
            own = next((g["caps"][n] for n in g["path_nets"] if g["caps"][n]), [])
        tot = {"typ": 0.0, "min": 0.0, "max": 0.0}
        for cp in own:
            cn = _farads(cp["value"])
            cc = CP.part_capacitance(cp["mpn"], cn, v["typ"])
            lo = CP.part_capacitance(cp["mpn"], cn, v["max"])
            hi = CP.part_capacitance(cp["mpn"], cn, v["min"])
            tot["typ"] += cc["typ"]
            tot["min"] += lo["min"]
            tot["max"] += hi["max"]
        out.append({**g, "key": key, "row": row, "label": label, "caps_own": own, "cap_uf": {k: x * 1e6 for k, x in tot.items()}, "volts": v,
                    "corner": f"minimum: tolerance, DC bias at {v['max']:.3f} V, 70 C; typical at {v['typ']:.3f} V",
                    "note": "ESL and the pad loop are not in this row (caps.py states them); a net with no capacitor of its own (an LNA's behind its choke) takes the capacitor beyond the choke"})
    return {"groups": out}


def _farads(text: str) -> float:
    import re
    m = re.match(r"^\s*([0-9.]+)\s*([pnumkKMG]?)", text)
    return float(m.group(1)) * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0}[m.group(2)]


def fed_pins(nl: Any, part: str, rail_nets: dict[str, str]) -> dict[str, str]:
    """Every pin of `part` that a regulator rail reaches, derived from the netlist: {pin: 'series' (through series elements or none, the supply paths of `supply_pins`) or 'resistor' (through one
    resistor, a bias or enable pin)}."""
    out: dict[str, str] = {}
    for pin, net in nl.byref[part].items():
        if net == "GND":
            continue
        if walk(nl, net, rail_nets)["rail"]:
            out[pin] = "series"
            continue
        for ref, _ in nl.nets.get(net, []):
            if ref.startswith("R") and ref != part and any(onet != net and walk(nl, onet, rail_nets)["rail"] for onet in nl.byref[ref].values()):
                out[pin] = "resistor"
                break
    return out


def uncovered_pins(nl: Any, rail_nets: dict[str, str]) -> dict[str, list[str]]:
    """Per sensitive part, the pins a rail reaches that are neither in PIN_SPEC nor in EXCLUDED_PINS (must be empty), and the PIN_SPEC pins no rail reaches (must be empty)."""
    out: dict[str, list[str]] = {}
    for part, pins in PIN_SPEC.items():
        fed = fed_pins(nl, part, rail_nets)
        bad = sorted(p for p in fed if p not in pins and (part, p) not in EXCLUDED_PINS) + sorted(f"{p} (in PIN_SPEC, not fed)" for p in pins if p not in fed)
        if bad:
            out[part] = bad
    return out
