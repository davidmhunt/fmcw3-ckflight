"""BRU-01: which probe point reaches every rail, enable, power-good, clock, reset and configuration net (pure, no disk).

`select_nets` reads the netlist and the four hand-overs through plain arguments and gives each selected net its class and the
rule that selected it; `access` finds, in the pad table of the board file, the pad that reaches it, the nearest ground pad,
and applies the two rules of PLAN.md: Rule 9 (a required test point that is missing is out of range, here the test point of a
rail) and section 5 (no test pad on an RF trace, the VCO tune line, the PLL loop filter or an IF input).

Selection rule (applied in this order; the first class that fits is the class of the net):
  rail        a net of power.yaml rail_setpoints
  supply      a net joined to a rail or another supply net by a ferrite bead (FB*), a net whose auto name is the supply pin of a
              part (VCC, VDD, VP, VPHY, VPLL, VCC1, VCC2), a net on a connector pin whose name ends in 5V (USB VBUS)
  power_good  a net whose name ends in a PG pin (`-PG)`)
  enable      a net whose name is an EN, V_ENABLE, ENBL, CE, ADC_OE<n> or ADC_SHDN<n> pin, or a net digital_io.enable_reset_pg_polarity
              lists as an enable
  reset       a net of a digital_io.enable_reset_pg_polarity row named RESET (U30 or U33)
  config      the nets digital_io.configuration_and_jtag names (M0..M2, JTAG both sides of the jumpers), the SPI flash nets (nets on a
              pin of the flash U40), INIT_B, PROG_B, DONE, PUDC_B, and the ADF4158 programming nets
  clock       a net on an output or input pin of a clock source (Y*, U6), CLK in its name, and the nets across a series resistor of
              100 ohm or less from a selected enable, reset, config or clock net
The probe point of a net is chosen by: rank 0 dedicated test point, 1 through-hole pin, 2 passive pad (R, C, L, FB, JP, D),
3 other pad; then the shorter distance to the nearest ground pad on the same side (or a through-hole ground pad).
"""
from __future__ import annotations

import math
import re
from typing import Any

RANK_NAMES = {0: "dedicated test point", 1: "through-hole pin", 2: "passive pad", 3: "IC or connector pad"}
SUPPLY_PIN_NAME = re.compile(r"^Net-\([A-Z]+\d+-(VCC\d?|VDD|VP|VPHY|VPLL)\)$")
PG_NAME = re.compile(r"-PG\)$|/PG$|_PG$")
EN_NAME = re.compile(r"(-EN\)$|/[A-Z_]*EN$|ENBL$|V_ENABLE\)$|_CE$|/ADC_OE\d$|/ADC_SHDN\d$)")
RESET_NAME = re.compile(r"RESET")
CLOCK_NAME = re.compile(r"CLK|CLKOUT")
SERIES_R_MAX_OHM = 100.0
RAIL_CLASSES = ("rail",)
# Nets the rules select that are left out of the probe table, each with its reason (checked against the netlist by the tests).
SELECTED_BUT_EXCLUDED = {
    "/fpga/SD_CLK": "bit clock of the microSD socket CON1: an interface strobe that runs only while a card is read or written (IO5: the interface is unimplemented in the as-built firmware), not a periodic clock of the clocks hand-over",
    "/fpga/usb/EECLK": "bit clock of the 93C46 configuration EEPROM U32 read by the FT2232H at USB enumeration: an interface strobe, not a periodic clock of the clocks hand-over",
    "Net-(U33-OSCI)": "12 MHz crystal node of Y1: the capacitance of a probe (several pF) is of the order of the crystal's load capacitors and detunes or stops it; the FT2232H's 60 MHz CLKOUT (/fpga/CLKOUT, a row) shows that it runs",
    "Net-(U33-OSCO)": "12 MHz crystal node of Y1: the capacitance of a probe (several pF) is of the order of the crystal's load capacitors and detunes or stops it; the FT2232H's 60 MHz CLKOUT (/fpga/CLKOUT, a row) shows that it runs",
}
NOT_BGA = re.compile(r"BGA|FTG\d+|RF_via", re.I)   # a ball grid array, or the stitching via parts F1 and F2 of the RF layout (not probe points)


def _cls(ref: str) -> str:
    m = re.match(r"[A-Za-z]+", ref)
    return m.group(0) if m else ""


def _is_ferrite(nl, ref: str) -> bool:
    return _cls(ref) == "FB" and len(nl.byref.get(ref, {})) == 2


def _other_net(nl, ref: str, net: str) -> str | None:
    nets = [n for n in nl.byref.get(ref, {}).values() if n != net]
    return nets[0] if len(nets) == 1 and len(nl.byref[ref]) == 2 else None


def _series_r_ohm(nl, ref: str) -> float | None:
    if _cls(ref) != "R" or len(nl.byref.get(ref, {})) != 2:
        return None
    try:
        return nl.r(ref)
    except (ValueError, KeyError):
        return None


def select_nets(nl, *, rail_nets: dict[str, str], polarity: list[dict[str, Any]], jtag: dict[str, Any], flash_ref: str,
                clock_part_refs: tuple[str, ...], adf_ref: str, fpga_ref: str) -> tuple[dict[str, dict[str, Any]], list[dict[str, str]]]:
    """(selected: net -> {cls, rule}, excluded: [{net, reason}]) from the live netlist and the hand-over rows."""
    sel: dict[str, dict[str, Any]] = {}

    def put(net: str, cls: str, rule: str) -> None:
        sel.setdefault(net, {"cls": cls, "rule": rule})

    gnd = "GND"
    for rail, net in rail_nets.items():
        put(net, "rail", f"power.yaml rail_setpoints {rail}")
    # supply: ferrite hops to closure, supply pin names, connector VBUS
    changed = True
    while changed:
        changed = False
        for ref, pins in nl.byref.items():
            if _is_ferrite(nl, ref):
                a, b = list(pins.values())
                for x, y in ((a, b), (b, a)):
                    if x in sel and sel[x]["cls"] in ("rail", "supply") and y not in sel and y != gnd:
                        put(y, "supply", f"behind ferrite bead {ref} from {x}")
                        changed = True
    for net in nl.nets:
        if SUPPLY_PIN_NAME.match(net):
            put(net, "supply", "supply pin of a part (auto net name)")
        elif net != gnd and net.endswith("5V") and any(_cls(r) in ("J", "CON") for r, _ in nl.nets[net]):
            put(net, "supply", "connector power pin (VBUS)")
    # enable / reset / power-good by name
    for net in sorted(nl.nets):
        if net in sel:
            continue
        if PG_NAME.search(net):
            put(net, "power_good", "net named for a PG pin")
        elif EN_NAME.search(net):
            put(net, "enable", "net named for an enable pin")
    for row in polarity:
        sig = row["signal"]
        pin = row.get("u30_pin")
        far = row.get("far_end", "")
        net = None
        if pin and pin != "none":
            net = nl.byref.get(fpga_ref, {}).get(pin)
        else:
            m = re.match(r"([A-Z]+\d+)\.(\w+)", far)
            if m:
                net = nl.byref.get(m.group(1), {}).get(m.group(2))
        if net is None:
            continue
        low = sig.upper()
        if "RESET" in low:
            put(net, "reset", f"digital_io enable_reset_pg_polarity {sig}")
        elif "PROG_B" in low or "INIT_B" in low or "DONE" in low:
            put(net, "config", f"digital_io enable_reset_pg_polarity {sig}")
        elif net not in sel:
            put(net, "enable", f"digital_io enable_reset_pg_polarity {sig}")
    # config: mode straps, jtag both sides of the jumpers, flash bus, PUDC, ADF4158 programming
    for net in nl.nets:
        if re.fullmatch(r"/fpga/M[0-2]", net):
            put(net, "config", "configuration mode strap (digital_io configuration_and_jtag mode)")
        elif "PUDC_B" in net:
            put(net, "config", "PUDC_B pin (select-IO pull-up during configuration)")
    for p in jtag["paths"]:
        net = nl.byref[fpga_ref][p["u30_pin"]]
        put(net, "config", f"JTAG {p['signal']} (digital_io configuration_and_jtag)")
        jp = nl.byref[p["jumper"]]
        for n in jp.values():
            put(n, "config", f"JTAG {p['signal']} across jumper {p['jumper']}")
    for pin, net in nl.byref.get(flash_ref, {}).items():
        if net not in sel and net != gnd and re.match(r"/fpga/SPI_", net):
            put(net, "config", f"SPI flash {flash_ref} pin {pin}")
    for pin, net in nl.byref.get(adf_ref, {}).items():
        if net not in sel and re.match(r"/ADF_(CLK|DATA|LE|TXDATA|MUXOUT)$", net):
            put(net, "config", f"ADF4158 {adf_ref} programming pin {pin}")
    # clock: pins of clock sources, CLK in the name
    for ref in clock_part_refs:
        for pin, net in nl.byref.get(ref, {}).items():
            if net not in sel and net != gnd and (net.startswith("Net-(") or CLOCK_NAME.search(net)):
                put(net, "clock", f"pin {pin} of clock part {ref}")
    for net in nl.nets:
        if net not in sel and CLOCK_NAME.search(net) and not net.startswith("unconnected"):
            put(net, "clock", "CLK in the net name")
    # series resistor hop (<= 100 ohm) from enable, reset, config and clock nets
    changed = True
    while changed:
        changed = False
        for net in list(sel):
            if sel[net]["cls"] not in ("enable", "reset", "config", "clock"):
                continue
            for ref, _ in nl.nets[net]:
                r = _series_r_ohm(nl, ref)
                if r is None or r > SERIES_R_MAX_OHM or r == 0:
                    continue
                o = _other_net(nl, ref, net)
                if o and o != gnd and o not in sel and not o.startswith("unconnected"):
                    put(o, sel[net]["cls"], f"across series resistor {ref} ({r:g} ohm) from {net}")
                    changed = True
    # selected, then left out with a stated reason; and unconnected pins named for a selected role
    excluded: list[dict[str, str]] = []
    for net, reason in SELECTED_BUT_EXCLUDED.items():
        if net in sel:
            del sel[net]
            excluded.append({"net": net, "reason": reason})
    for net in sorted(nl.nets):
        if re.match(r"unconnected-\(U\d+-PG-Pad\d+\)", net):
            excluded.append({"net": net, "reason": "power-good pin left unconnected in the schematic: no net, nothing to probe"})
    return sel, excluded


def forbidden_nets(nl, rf_nets: set[str], *, vco_ref: str, vco_tune_pin: str, pll_ref: str, pll_cp_pin: str, amp_ref: str,
                   if_mixer_ref: str, if_mixer_pins: tuple[str, ...], adc_ref: str, selected_rails: set[str]) -> dict[str, str]:
    """PLAN.md section 5: net -> why a test pad may not sit on it: the RF and IF nets of rf_chain, the VCO tune line and the PLL
    loop filter (every net between the charge pump pin and the tune pin through resistors, capacitors and the loop amplifier)."""
    out = {n: "RF or IF net of rf_chain (analysis/_shared/rf_nets.yaml)" for n in rf_nets}
    gnd = "GND"
    start = {nl.byref[vco_ref][vco_tune_pin], nl.byref[pll_ref][pll_cp_pin]}
    seen: set[str] = set()
    todo = list(start)
    while todo:
        net = todo.pop()
        if net in seen or net == gnd or net in selected_rails:
            continue
        seen.add(net)
        for ref, _ in nl.nets[net]:
            if _cls(ref) in ("R", "C") and len(nl.byref[ref]) == 2:
                o = _other_net(nl, ref, net)
                if o:
                    todo.append(o)
            elif ref == amp_ref:
                for n2 in nl.byref[ref].values():
                    todo.append(n2)
    for n in seen:
        out.setdefault(n, "VCO tune line or PLL loop filter (charge pump pin to tune pin)")
    return out


def _pad_ok(p: dict[str, Any]) -> bool:
    """A pad a probe can reach: copper on an outer layer, not under a BGA, not an exposed pad."""
    if NOT_BGA.search(p["footprint"]) or p["pad"] in ("PAD", "EP") or p["type"] == "np_thru_hole":
        return False
    return any(layer in ("F.Cu", "B.Cu", "*.Cu") for layer in p["layers"])


def _sides(p: dict[str, Any]) -> set[str]:
    if "*.Cu" in p["layers"] or p["type"] == "thru_hole":
        return {"F", "B"}
    return {"F"} if "F.Cu" in p["layers"] else {"B"}


def _rank(p: dict[str, Any]) -> int:
    ref = p["ref"]
    if re.match(r"TP\d*$", ref) or "TestPoint" in p["footprint"]:
        return 0
    if p["type"] == "thru_hole" and "MountingHole" not in p["footprint"] and "Pad_Via" not in p["footprint"]:
        return 1
    if _cls(ref) in ("R", "C", "L", "FB", "JP", "D") and min(p["w"], p["h"]) >= 0.4:
        return 2
    return 3


def _dist(a: dict[str, Any], b: dict[str, Any]) -> float:
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])


def access(nl, pads: list[dict[str, Any]], footprints: dict[str, Any], selected: dict[str, dict[str, Any]], forbidden: dict[str, str],
           rf_parts: set[str], reach_mm: float) -> dict[str, dict[str, Any]]:
    """For each selected net: the probe pad chosen, its ground pad and distance, the verdict inputs.

    Pads are matched to nets through the netlist (the pad (ref, number) is in the net's pin list), not through the net name of
    the board file, which can differ from the schematic's; `board_net_names` lists the names the board file gives the net's pads, so a
    board that disagrees with the schematic shows."""
    by_pin = {(p["ref"], p["pad"]): p for p in pads}
    groups: dict[str, set[tuple[str, str]]] = {}
    for p in pads:
        if p["net"]:
            groups.setdefault(p["net"], set()).add((p["ref"], p["pad"]))
    gnd_pads = [p for ref, pin in nl.nets["GND"] if (p := by_pin.get((ref, str(pin)))) and _pad_ok(p)]
    out: dict[str, dict[str, Any]] = {}
    for net, info in selected.items():
        pins = [(r, str(pn)) for r, pn in nl.nets[net]]
        missing = sorted({r for r, _ in pins if r not in footprints})
        on_board = [by_pin[k] for k in pins if k in by_pin]
        cands = []
        for p in on_board:
            if not _pad_ok(p):
                continue
            sides = _sides(p)
            g = [(_dist(p, q), q) for q in gnd_pads if sides & _sides(q)]
            gd, gp = min(g, key=lambda t: t[0]) if g else (None, None)
            cands.append({"ref": p["ref"], "pad": p["pad"], "x": p["x"], "y": p["y"], "rank": _rank(p), "side": "F+B" if len(sides) == 2 else next(iter(sides)),
                          "rf_part": p["ref"] in rf_parts, "ground": None if gp is None else f"{gp['ref']}.{gp['pad']}",
                          "ground_mm": None if gd is None else round(gd, 2), "w": p["w"], "h": p["h"]})
        cands.sort(key=lambda c: (c["rank"], c["rf_part"], 1e9 if c["ground_mm"] is None else c["ground_mm"], c["ref"], c["pad"]))
        best = cands[0] if cands else None
        board_names = sorted({p["net"] for p in on_board if p["net"]})
        want = {(p["ref"], p["pad"]) for p in on_board}
        # the board file joins these pads to others, or leaves some out: it is not the connectivity of the schematic
        conn_diff = net != "GND" and any(groups.get(p["net"], set()) != want for p in on_board)
        out[net] = {
            "net": net, "cls": info["cls"], "rule": info["rule"], "pins": len(pins), "pads_on_board": len(on_board),
            "pads_reachable": len(cands), "missing_parts": missing, "best": best,
            "dedicated_tp": any(c["rank"] == 0 for c in cands),
            "board_net_names": board_names, "board_differs": bool(conn_diff),
            "forbidden": forbidden.get(net, ""), "rf_part_pad": bool(best and best["rf_part"]),
            "within_reach": bool(best and best["ground_mm"] is not None and best["ground_mm"] <= reach_mm),
            "tp_required": info["cls"] == "rail",
        }
    return out


def board_gaps(nl, footprints: dict[str, Any], pads: list[dict[str, Any]]) -> dict[str, Any]:
    """Where the board file is behind the schematic: parts with no footprint ("no geometry yet"), footprints the schematic does not
    have, and parts whose footprint lacks a pad for a connected pin."""
    have: dict[str, set[str]] = {}
    for p in pads:
        have.setdefault(p["ref"], set()).add(p["pad"])
    no_geometry = sorted(set(nl.comps) - set(footprints))
    extra = sorted(set(footprints) - set(nl.comps))
    pin_gaps = {}
    for ref in sorted(set(nl.comps) & set(footprints)):
        want = {str(k) for k, n in nl.byref.get(ref, {}).items() if not n.startswith("unconnected")}
        miss = sorted(want - have.get(ref, set()))
        if miss:
            pin_gaps[ref] = miss
    return {"no_geometry": no_geometry, "extra_footprints": extra, "pins_without_pad": pin_gaps}
