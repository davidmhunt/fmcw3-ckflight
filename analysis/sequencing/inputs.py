#!/usr/bin/env python3
"""Inputs of `analysis/sequencing/` (`brd-03` step 1): read from the hand-overs, the netlist and the specs, never typed.

    ./run uv run python analysis/sequencing/inputs.py     # what each source gives

  rail_nets() / rail_v(rail, case) / rail_load(rail)   power.yaml `rail_setpoints`, `rail_load_current`
  loads(rail)                                           power.yaml `rail_load_current.loads` of one rail (typ and max current per load)
  regulator_inputs()                                    power.yaml `rail_load_current.regulator_inputs`: input rail, output rail, typ and max current of every regulator
  input_caps()                                          power.yaml `input_capacitance` (the 12 V caps)
  fpga_junction()                                       thermal.yaml `fpga_junction` (the TVCCO2VCCAUX limit depends on Tj)
  supervisors() / enable_chain()                        netlist: what U50 and U51 sense, power, and drive; what each regulator's EN, PG and ADJ pins connect to
  cross_rail_nets()                                     netlist: every net that joins pins of two parts whose supply rails differ (series resistors up to 10 kohm and jumpers joined)
  pin_ripple() / sense_ripple_bound(rail)               supply_noise.yaml `pin_ripple`; the stated bound for the U50 (1V0) and U51 (1V8) sense pins (no entry of their own): the output ripple of the buck that makes the rail (`buck_output_ripple`, power.yaml)
  adj_networks() / fixed_vout(ref) / direct_loads(rail) netlist and power.yaml: the divider and bypass network on each ADJ or FB pin, the fixed output of U20, U25, U39, the load on a rail with the dividers and pull-ups left to the netlist
  limit(id)                                             spec/limits.yaml through tools/limits.py
  missing()                                             what no hand-over carries
"""
from __future__ import annotations

import collections
import functools
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import limits as LIM  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402

HO = ROOT / "analysis" / "_shared" / "handover"
REGS = ("U17", "U18", "U19", "U21", "U22", "U23", "U24", "U25", "U20", "U39")
SUPERVISORS = ("U50", "U51")


def _load(path):
    return yaml.load(path.read_text(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


@functools.lru_cache(maxsize=None)
def _ho(name: str) -> dict:
    return _load(HO / f"{name}.yaml")["quantities"]


@functools.lru_cache(maxsize=None)
def _nl():
    return NL.read()


def limit(i: str):
    return LIM.get(i) if hasattr(LIM, "get") else LIM.limit(i)


# ----------------------------------------------------------------------------------------------------------------------- power
def rail_nets() -> dict:
    return {k: v["net"] for k, v in _ho("power")["rail_setpoints"]["value"].items()}


def rail_v(rail: str, case: str = "typ") -> dict:
    c = _ho("power")["rail_setpoints"]["value"][rail]["cases"][case]
    return {"nom": c["nom_v"], "min": c["min_v"], "max": c["max_v"]}


def rail_load(rail: str) -> dict:
    r = _ho("power")["rail_load_current"]["value"]["rails"][rail]
    return {"typ_a": r["typ_a"], "max_a": r["max_a"]}


def loads(rail: str) -> list:
    return [dict(x) for x in _ho("power")["rail_load_current"]["value"]["loads"] if x["rail"] == rail]


def regulator_inputs() -> dict:
    return {x["ref"]: dict(x) for x in _ho("power")["rail_load_current"]["value"]["regulator_inputs"]}


def input_caps() -> dict:
    return _ho("power")["input_capacitance"]["value"]


def fpga_junction() -> dict:
    return _ho("thermal")["fpga_junction"]["value"]


def output_caps() -> dict:
    return _ho("power")["output_capacitance"]["value"]


def direct_loads(rail: str, case: str = "typ", exclude: tuple = ()) -> float:
    """Current (A) of the loads of one rail that the power hand-over lists, less the entries the netlist already carries as parts of the deck (the dividers `div_*` and the pull-ups R104, R308) and the load ids in `exclude` (the PA's `u14_vcc` when the PA is off)."""
    key = "typ_a" if case == "typ" else "max_a"
    return sum(x[key] for x in loads(rail) if not x["id"].startswith("div_") and x["id"] not in ("pullup_r104", "pullup_r308") and x["id"] not in exclude)


def pin_ripple() -> dict:
    return _ho("supply_noise")["pin_ripple"]["value"]["pins"]


# supply_noise.yaml `pin_ripple` entry -> (part, supply rail at that pin from power.yaml `rail_voltage_at_pin`, the regulator that makes the rail)
PIN_RIPPLE_RAIL = {"u10": ("U10", "3V0"), "u11": ("U11", "3V0"), "u9": ("U9", "3V0"), "u13": ("U13", "3V0"), "u16": ("U16", "3V0"),
                   "u1_avdd": ("U1", "3V3A"), "u45": ("U45", "3V3A"), "u1_vp": ("U1", "5V"), "u14_vcc2": ("U14", "5V"), "u14_vcc1": ("U14", "5V"), "u29": ("U29", "5V"),
                   "y2": ("Y2", "3V3D"), "u6": ("U6", "3V3D"), "u8_ovdd": ("U8", "3V3D"), "u8_vdd": ("U8", "ADC_3V0"), "u7": ("U7", "10V"), "tune_line": ("U7", "10V")}
# the buck that makes the ripple at each sense pin, from the netlist: U17 is the 1V0 buck; 1V8 is U23 (LD39200) from 3V8, which is the U18 buck (no credit taken for U23's supply rejection)
SENSE_SOURCE = {"1V0": {"regulator": "U17", "buck": "U17", "via": "the 1V0 rail itself: the output ripple of U17 (LMR51420, 1V0 on its FB divider R32 R33)"},
                "1V8": {"regulator": "U23", "buck": "U18", "via": "the 1V8 rail is U23's output (LD39200) from 3V8, which is U18's output: the ripple on 3V8 is taken as the bound, with no credit for U23's supply rejection"}}


def buck_output_ripple(ref: str) -> dict:
    """Output ripple voltage of a buck of the power hand-over: the inductor ripple current dI (power.yaml `buck_operating_point`, smallest / typical / largest) over the output capacitor: dI x (1 / (8 fsw C) + ESR), the capacitance
    at its minimum (derated, `output_capacitance`) for the worst case and typical for the typical, ESR typical, fsw the typical switching frequency. A calculation from hand-over values, not a measurement."""
    b = _ho("power")["buck_operating_point"]["value"][ref]
    oc = output_caps()[ref]
    f = b["fsw_typ_khz"] * 1e3

    def v(di, c):
        return di * (1.0 / (8.0 * f * c) + oc["esr_typ_ohm"])
    return {"rail": b["rail"], "fsw_hz": f, "di_max_a": b["ripple_max_a"], "di_typ_a": b["ripple_typ_a"], "c_min_f": oc["min_f"], "c_typ_f": oc["typ_f"], "esr_ohm": oc["esr_typ_ohm"],
            "worst_v": v(b["ripple_max_a"], oc["min_f"]), "typ_v": v(b["ripple_typ_a"], oc["typ_f"])}


def sense_ripple_bound(rail: str = "1V0") -> dict:
    """supply_noise.yaml publishes no ripple at the U50 (sense on 1V0) and U51 (sense on 1V8) pins and no entry on those two rails (the FPGA is not in that domain). Bound used per pin: the output ripple of the buck that makes the
    rail the pin is on (`buck_output_ripple`): U17 for 1V0, and for 1V8 (U23, an LDO from 3V8) the ripple of U18 on 3V8 with no credit for the LDO's supply rejection (an upper bound). Calculated from power.yaml values, stated, flagged."""
    s = SENSE_SOURCE[rail]
    r = buck_output_ripple(s["buck"])
    return {"entry": f"buck_operating_point.{s['buck']} (power.yaml) and output_capacitance.{s['buck']}", "worst_uv": r["worst_v"] * 1e6, "typ_uv": r["typ_v"] * 1e6, "rail": r["rail"], "part": s["buck"], "regulator": s["regulator"], "family": s["via"], "detail": r}


def fixed_vout(ref: str) -> float:
    """Output voltage coded in the value of a fixed regulator of the netlist: `LP5907-3.0` -> 3.0 V, `LD3920_33` -> 3.3 V."""
    import re
    v = _nl().comps[ref]["value"]
    m = re.search(r"-(\d\.\d)$", v) or re.search(r"_(\d)(\d)$", v)
    if not m:
        raise ValueError(f"no output voltage in {v!r}")
    return float(m.group(1)) if m.re.pattern.startswith("-") else float(f"{m.group(1)}.{m.group(2)}")


_RES_TOL = {"F": 0.01, "J": 0.05, "G": 0.02}


def res_tol(ref: str) -> float:
    """UNI-ROYAL `0402WGFxxxxTCE`: the 7th character is the tolerance code (F = 1 %)."""
    mpn = _nl().comps[ref]["mpn"]
    return _RES_TOL[mpn[6]]


def adj_networks() -> dict:
    """Per adjustable regulator of the board (U22, U23, U24 on ADJ; U21 on FB; the bucks on FB): the top and bottom resistors, the bypass capacitor across the top one, from the netlist."""
    n = _nl()
    out = {}
    for ref, pin in (("U22", "3"), ("U23", "3"), ("U24", "3"), ("U21", "2"), ("U17", "4"), ("U18", "4"), ("U19", "4")):
        adj = n.byref[ref][pin]
        outpin = {"U21": "1", "U22": "1", "U23": "1", "U24": "1"}.get(ref)
        outnet = n.byref[ref][outpin] if outpin else None
        top = bot = cap = None
        for r, p in n.nets[adj]:
            if r[0] == "R":
                other = [net for q, net in n.byref[r].items() if net != adj][0]
                if other == "GND":
                    bot = r
                else:
                    top = r
                    outnet = outnet or other
            elif r[0] == "C":
                cap = r
        out[ref] = {"top": top, "bot": bot, "cap": cap, "out_net": outnet, "fb_net": adj,
                    "rtop_ohm": n.r(top), "rbot_ohm": n.r(bot), "cap_f": NL.farads(n.comps[cap]["value"]) if cap else None,
                    "rtop_tol": res_tol(top), "rbot_tol": res_tol(bot)}
    return out


def rail_at_pin(ref: str) -> list:
    return [dict(x) for x in _ho("power")["rail_voltage_at_pin"]["value"] if x["part"] == ref]


# ----------------------------------------------------------------------------------------------------------------------- netlist
def _pin_nets(ref: str) -> dict:
    n = _nl()
    return {p: net for p, net in n.byref[ref].items()}


def enable_chain() -> dict:
    """Per regulator: the net on its EN pin (and the other pins on that net), PG net if any."""
    n = _nl()
    out = {}
    for ref in REGS:
        pins = n.byref[ref]
        row = {"value": n.comps[ref]["value"], "pins": dict(pins)}
        row["peers"] = {p: sorted(f"{r}.{q}" for r, q in n.nets[net] if r != ref) for p, net in pins.items()}
        out[ref] = row
    return out


def supervisors() -> dict:
    n = _nl()
    return {ref: {"value": n.comps[ref]["value"], "pins": dict(n.byref[ref]),
                  "peers": {p: sorted(f"{r}.{q}" for r, q in n.nets[net] if r != ref) for p, net in n.byref[ref].items()}} for ref in SUPERVISORS}


def cross_rail_nets(max_series_ohm: float = 10000.0) -> list:
    """Nets (joined through series resistors up to the limit, jumpers and ferrites) that touch two or more ICs or connectors; the caller adds each part's supply rail."""
    n = _nl()
    skip = set(v["net"] for v in _ho("power")["rail_setpoints"]["value"].values()) | {"GND"}
    par: dict = {}

    def f(x):
        par.setdefault(x, x)
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for r in n.comps:
        if r[0] == "R" or r.startswith("JP") or r.startswith("FB"):
            nets = list(n.byref[r].values())
            if len(nets) == 2 and not any(x in skip or x.startswith("unconnected") for x in nets):
                try:
                    v = n.r(r) if r[0] == "R" else 0
                except Exception:
                    v = None
                if v is not None and v <= max_series_ohm:
                    par[f(nets[0])] = f(nets[1])
    groups = collections.defaultdict(set)
    for net in n.nets:
        if net not in skip:
            groups[f(net)].add(net)
    out = []
    for nets in groups.values():
        pins = sorted((r, p) for net in nets for r, p in n.nets[net] if (r[0] in "UJ" or r.startswith("CON")) and n.comps[r]["value"] != "SolderPad_1_Circle")
        if len({r for r, _ in pins}) >= 2:
            out.append({"nets": sorted(nets), "pins": [f"{r}.{p}" for r, p in pins]})
    return sorted(out, key=lambda x: x["nets"][0])


def missing() -> list:
    return ["supply_noise.yaml has no sense-pin ripple for U50 and U51 (pin_ripple lacks them): the supervisor margin carries a stated bound (`sense_ripple_bound()`), not a published number",
            "USB VBUS voltage range: no board measurement; the USB 2.0 specification 4.75 to 5.25 V (section 7.2.1) is used as a standard value (decision of the main session)",
            "ST LD39200 simulation model: not on file (P36); behavioural model from the datasheet",
            "TI parts have no PSpice model (not approved): behavioural models from the datasheet"]


if __name__ == "__main__":
    print(rail_nets())
    print(len(cross_rail_nets()), "cross-rail net groups")
    for k, v in supervisors().items():
        print(k, v["value"], v["peers"])
    for m in missing():
        print("missing:", m)
