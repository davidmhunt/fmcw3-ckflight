"""IFA-06: the LTC2292 (U8) supply, references, common-mode outputs and every strap, read from the netlist and checked against its sheet.

Pure netlist reading and arithmetic; no simulation. Each check returns what the netlist shows and what the sheet page says, so a test can
repeat the arithmetic from the same two sources. Sheet pages are those of `adi-ltc2293-2292-2291-datasheet` (the family sheet):

  * p11, p12 (Pin Functions): VDD pins 7, 10, 18, 63 bypassed with 0.1 uF; REFH and REFL pins shorted in pairs, 0.1 uF and 2.2 uF between
    them and 1 uF from each to ground; VCMA and VCMB each 2.2 uF to ground and never connected to each other; SENSE at VDD is the +-1 V
    range, SENSE at VCM is +-0.5 V; MODE at 2/3 VDD is 2's complement with the duty cycle stabiliser on; MUX, CLKA and CLKB tied together
    multiplex both channels onto one bus; NC pins 24, 25, 41 and 42 are not connected; OEA/SHDNA and OEB/SHDNB set the output state.
  * p4: VCM output 1.475 to 1.525 V, 4 ohm, -1 mA to 1 mA.
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from analysis._shared import netlist as NL  # noqa: E402
from analysis.if_adc.models import if_network as IF  # noqa: E402
from analysis._shared.parts import lt6232 as OPA  # noqa: E402
from analysis._shared.parts import ltc2292 as ADC  # noqa: E402
from analysis._shared.parts import passives as RES  # noqa: E402

VDD_PINS = ("7", "10", "18", "63")
OVDD_PINS = ("32", "49")
GND_PINS = ("17", "31", "50", "64", "65")
NC_PINS = ("24", "25", "41", "42")
REF = {"A": {"high": ("3", "4"), "low": ("5", "6"), "vcm": "61", "sense": "62", "ain": ("1", "2"), "amps": ("U45A", "U45B")},
       "B": {"high": ("11", "12"), "low": ("13", "14"), "vcm": "20", "sense": "19", "ain": ("16", "15"), "amps": ("U45C", "U45D")}}
AMP_PLUS_PIN = {"U45A": "3", "U45B": "5", "U45C": "12", "U45D": "14"}      # non-inverting input pins of U45's four amplifiers (as if_network.AMP_PINS)
STRAPS = {"A": "R93", "B": "R20"}                                             # 0 ohm SENSE straps
MODE_UP, MODE_DOWN = "R91", "R92"
MODE_STATES = {"GND": 0.0, "1/3 VDD": 1 / 3, "2/3 VDD": 2 / 3, "VDD": 1.0}      # p12: the four MODE settings


def _val(nl, ref: str) -> float:
    v = nl.comps[ref]["value"]
    return NL.ohms(v) if ref[0] == "R" else NL.farads(v)


def _net(nl, pin: str) -> str:
    return nl.byref["U8"][pin]


def _others(nl, net: str, skip: str = "U8") -> list[tuple[str, str]]:
    return [(r, p) for r, p in nl.nets[net] if r != skip]


def caps_between(nl, a: str, b: str) -> list[float]:
    """Values (F) of the capacitors that connect net `a` to net `b`."""
    out = []
    for r, _ in nl.nets[a]:
        if r.startswith("C") and r in nl.byref:
            p = nl.byref[r]
            if {p.get("1"), p.get("2")} == {a, b}:
                out.append(_val(nl, r))
    return sorted(out)


def cap_refs(nl, a: str, b: str) -> list[str]:
    """References of the capacitors that connect net `a` to net `b`."""
    return sorted((r for r, _ in nl.nets[a] if r.startswith("C") and r in nl.byref and {nl.byref[r].get("1"), nl.byref[r].get("2")} == {a, b}),
                  key=lambda r: int(r[1:]))


def mode_ratio(rup: float, rdown: float) -> float:
    """MODE pin voltage over VDD: the divider R91 (to VDD) and R92 (to ground)."""
    return rdown / (rup + rdown)


def analyse(nl=None) -> dict[str, Any]:
    nl = nl or NL.read()
    vdd_nets = {_net(nl, p) for p in VDD_PINS}
    ovdd_nets = {_net(nl, p) for p in OVDD_PINS}
    out: dict[str, Any] = {"vdd_net": sorted(vdd_nets), "ovdd_net": sorted(ovdd_nets), "gnd_nets": sorted({_net(nl, p) for p in GND_PINS}),
                           "nc_nets": {p: _net(nl, p) for p in NC_PINS}}
    vdd = next(iter(vdd_nets))
    out["vdd_100n_caps"] = len([v for v in caps_between(nl, vdd, "GND") if abs(v - 100e-9) < 1e-12])
    out["vdd_cap_refs"] = cap_refs(nl, vdd, "GND")
    out["vdd_other_caps_f"] = [v for v in caps_between(nl, vdd, "GND") if abs(v - 100e-9) >= 1e-12]
    ovdd = next(iter(ovdd_nets))
    out["ovdd_100n_or_more_caps"] = len([v for v in caps_between(nl, ovdd, "GND") if v >= 100e-9 - 1e-12])
    out["ref"] = {}
    for ch, d in REF.items():
        hi, lo = {_net(nl, p) for p in d["high"]}, {_net(nl, p) for p in d["low"]}
        h, lw = next(iter(hi)), next(iter(lo))
        caps = caps_between(nl, h, lw)
        out["ref"][ch] = {"high_net": h, "low_net": lw, "pairs_shorted": len(hi) == 1 and len(lo) == 1, "between_f": caps,
                          "high_to_gnd_f": caps_between(nl, h, "GND"), "low_to_gnd_f": caps_between(nl, lw, "GND"),
                          "has_100n": any(abs(c - 100e-9) < 1e-12 for c in caps), "has_2u2": any(abs(c - 2.2e-6) < 1e-9 for c in caps),
                          "has_1u_each": any(abs(c - 1e-6) < 1e-9 for c in caps_between(nl, h, "GND")) and any(abs(c - 1e-6) < 1e-9 for c in caps_between(nl, lw, "GND"))}
    out["vcm"] = {}
    for ch, d in REF.items():
        net = _net(nl, d["vcm"])
        caps = caps_between(nl, net, "GND")
        loads = [(r, p) for r, p in _others(nl, net) if r.startswith("U")]
        out["vcm"][ch] = {"net": net, "caps_f": caps, "cap_refs": cap_refs(nl, net, "GND"), "has_2u2": any(abs(c - 2.2e-6) < 1e-9 for c in caps), "u45_plus_pins": sorted(f"{r}.{p}" for r, p in loads),
                          "other_nets": [n for n in (_net(nl, x["vcm"]) for x in REF.values()) if n != net]}
    # which converter channel each U45 amplifier drives (its output reaches the AIN pins through the 49.9 ohm resistors) and which VCM biases its + input
    out["amp_bias"] = {amp: _bias_of(nl, amp) for amp in AMP_PLUS_PIN}
    out["sense"] = {}
    for ch, ref in STRAPS.items():
        p = nl.byref[ref]
        sense_net = _net(nl, REF[ch]["sense"])
        other = p["2"] if p["1"] == sense_net else p["1"]
        out["sense"][ch] = {"strap": ref, "value_ohm": _val(nl, ref), "to_net": other, "to_vdd": other in vdd_nets, "sense_net": sense_net}
    rup, rdn = _val(nl, MODE_UP), _val(nl, MODE_DOWN)
    tol = RES.R0402_TOL
    out["mode"] = {"r_up_ohm": rup, "r_down_ohm": rdn, "up_net": nl.byref[MODE_UP]["1"], "ratio": mode_ratio(rup, rdn),
                   "ratio_high": mode_ratio(rup * (1 - tol), rdn * (1 + tol)), "ratio_low": mode_ratio(rup * (1 + tol), rdn * (1 - tol)), "tol": tol,
                   "mode_net": nl.byref[MODE_UP]["2"], "to_vdd": nl.byref[MODE_UP]["1"] in vdd_nets, "nearest": min(MODE_STATES, key=lambda k: abs(MODE_STATES[k] - mode_ratio(rup, rdn)))}
    clk_a, clk_b, mux = _net(nl, "8"), _net(nl, "9"), _net(nl, "21")
    r21 = nl.byref["R21"]
    out["clock"] = {"clka": clk_a, "clkb": clk_b, "mux": mux, "same_net_ab": clk_a == clk_b,
                    "mux_to_clock_ohm": _val(nl, "R21") if {r21["1"], r21["2"]} == {mux, clk_a} else None}
    out["oe_shdn"] = {n: _net(nl, p) for n, p in (("OEA", "58"), ("SHDNA", "59"), ("OEB", "23"), ("SHDNB", "22"))}
    return out


def _bias_of(nl, amp: str) -> dict[str, Any]:
    """The VCM net on the + input of one U45 amplifier and the converter channel its output pair feeds (through the 49.9 ohm resistors)."""
    pin = AMP_PLUS_PIN[amp]
    vcm_net = nl.byref["U45"][pin]
    fed = None
    for ch in IF.CHANNELS.values():                       # RX1 (amplifiers C, D) feeds the converter's AINB inputs, RX2 (A, B) its AINA inputs
        if amp in ch["amps"].values():
            fed = ch["converter_input"][-1]
    return {"plus_net": vcm_net, "feeds_channel": fed}


def vcm_cross(a: dict[str, Any]) -> dict[str, Any]:
    """Whether any U45 amplifier is biased from the VCM of the other converter channel, and the largest VCM difference the sheet allows."""
    crossed = {amp: v for amp, v in a["amp_bias"].items() if v["feeds_channel"] and v["plus_net"] != a["vcm"][v["feeds_channel"]]["net"]}
    return {"crossed": crossed, "n_crossed": len(crossed), "max_diff_v": ADC.VCM_OUT_MAX_V - ADC.VCM_OUT_MIN_V}


def vcm_load_ua(a: dict[str, Any]) -> float:
    """Largest current drawn from one VCM output: the + inputs of the amplifiers it biases, each at the sheet's maximum bias current."""
    return max(len(v["u45_plus_pins"]) for v in a["vcm"].values()) * OPA.IB_MAX_UA
