"""BRU-02 and step 3: the three rail-isolation options of PLAN.md section 5, side by side, none chosen (pure, no disk).

Each option is built from the netlist and the power hand-over: the breaks it adds, the regulators and parts each touches, the stages
it allows and the powered states it creates. The states each option creates are listed here as sets of powered rails; `states.py` (step 3) matches them
against `sequencing.yaml safe_powered_states`. Nothing is assumed safe.

States are rail sets. A rail is on when its regulator's input rail is on and no break between them is open (`settle`). The
as-built ramp of 12 V passes through the states `sequencing` marks `built_by_12v_alone` (read from the hand-over).
"""
from __future__ import annotations

import re
from typing import Any

PLAN_TEXT = {
    "a": "one break per regulator output feeding the FPGA, placed after the regulator's feedback sense point, using a 0 Ω resistor or an existing bead on high-current rails rather than a solder jumper",
    "b": "one break between the RF/PA supply and the digital side",
    "c": "no breaks, current-limited bench supply only",
}
RULE_CLOSE_TOGETHER = "PLAN.md section 5: FPGA rail breaks are closed together with power off, never one at a time"


def _cls(ref: str) -> str:
    m = re.match(r"[A-Za-z]+", ref)
    return m.group(0) if m else ""


def settle(regs: dict[str, dict[str, Any]], source_rails: set[str], disabled_regs: set[str]) -> set[str]:
    """Rails on when `source_rails` are supplied and the regulators in `disabled_regs` are cut off from their input."""
    on = set(source_rails)
    changed = True
    while changed:
        changed = False
        for ref, r in regs.items():
            if ref not in disabled_regs and r["rail_in"] in on and r["rail_out"] not in on:
                on.add(r["rail_out"])
                changed = True
    return on


def rail_pins(nl, net: str, regulator: str, fpga_ref: str) -> dict[str, Any]:
    """The parts on a rail net grouped as the break sees them: the regulator side, the sense divider, supervisors, the FPGA, loads."""
    reg_pins = nl.byref[regulator]
    fb_nets = {n for n in reg_pins.values() if re.search(r"-(FB|ADJ)\)$", n)}
    out: dict[str, Any] = {"regulator_side": [], "sense": [], "supervisors": [], "fpga": [], "loads": [], "decoupling": 0, "beads": [], "sense_net": ""}
    for ref, pin in nl.nets[net]:
        c = _cls(ref)
        item = f"{ref}.{pin}"
        if ref == regulator or c == "L" and any(n in reg_pins.values() for n in nl.byref[ref].values()):
            out["regulator_side"].append(item)
        elif c == "R" and any(n in fb_nets for n in nl.byref[ref].values()):
            out["sense"].append(item)
            out["sense_net"] = next(n for n in nl.byref[ref].values() if n in fb_nets)
        elif "TPS38" in nl.comps[ref].get("mpn", ""):
            out["supervisors"].append(item)
        elif ref == fpga_ref:
            out["fpga"].append(item)
        elif c == "C":
            out["decoupling"] += 1
        elif c == "FB":
            out["beads"].append(item)
        else:
            out["loads"].append(item)
    return out


def _state_specs(prefix: str, specs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The powered states an option creates, each a set of powered rails (and the parts left unpowered inside them)."""
    return [{"id": f"{prefix}{i}", "label": sp["label"], "stage": sp["stage"], "rails_on": sorted(sp["rails_on"]),
             "isolated": list(sp.get("isolated", [])), "transient": bool(sp.get("transient", False))} for i, sp in enumerate(specs, 1)]


def rf_pa_regulators(regs: dict[str, dict[str, Any]], groups: dict[str, list[str]]) -> list[str]:
    """Regulators fed straight from the 12 V node whose own output rail is in an RF (R) or PA/mixer (P) group of sequencing."""
    rp = set(groups["R"]) | set(groups["P"])
    return sorted(r for r, v in regs.items() if v["rail_in"] == "12V" and v["rail_out"] in rp)


def analyse(nl, *, rails: dict[str, str], sources: dict[str, str], regs: dict[str, dict[str, Any]], rail_loads: dict[str, dict[str, Any]],
            load_items: list[dict[str, Any]], seq: dict[str, Any], fpga_ref: str) -> dict[str, Any]:
    """The three options with the same fields.

    rails        rail -> net (power.yaml rail_setpoints)        sources  rail -> regulator ref (rail_setpoints source)
    regs         regulator -> {rail_in, rail_out, typ_a, max_a}   seq      sequencing.yaml safe_powered_states
    """
    states = seq["states"]
    groups = seq["groups"]
    all_rails = set(rails)
    twelve = "12V"
    fpga_rails = [r for r, n in rails.items() if any(ref == fpga_ref for ref, _ in nl.nets[n]) and r != twelve]
    built = sorted((k for k, s in states.items() if s["built_by_12v_alone"]), key=lambda k: (states[k]["depth"], k))

    def load_of(rail: str) -> dict[str, Any]:
        items = [x for x in load_items if x["rail"] == rail]
        fp = [x for x in items if x["ref"] == fpga_ref]
        return {"rail_typ_a": rail_loads[rail]["typ_a"], "rail_max_a": rail_loads[rail]["max_a"],
                "fpga_typ_a": sum(x["typ_a"] for x in fp), "fpga_max_a": sum(x["max_a"] for x in fp),
                "loads": sorted({x["ref"] for x in items})}

    # ------------------------------------------------------------------ (a)
    a_breaks = []
    for rail in fpga_rails:
        reg = sources[rail]
        pins = rail_pins(nl, rails[rail], reg, fpga_ref)
        a_breaks.append({
            "id": f"a-{rail}", "rail": rail, "net": rails[rail], "regulator": reg,
            "sense_point": (pins["sense"][0] + f" on {pins['sense_net']}") if pins["sense"] else f"internal to {reg} (fixed output, no external divider in the netlist)",
            "element": "a 0 ohm resistor" + ("" if not pins["beads"] else "; the existing beads on this net (" + ", ".join(x.split(".")[0] for x in pins["beads"]) + ") feed other parts, not the FPGA pins"),
            "regulator_side": pins["regulator_side"], "sense": pins["sense"], "supervisors": pins["supervisors"], "fpga_pins": pins["fpga"],
            "other_loads": pins["loads"], "decoupling_caps_on_net": pins["decoupling"], "beads_on_net": pins["beads"], **load_of(rail),
            "which_side_each_part_sits": "set by the layout pass; the netlist holds one net per rail",
        })
    a_regs = [b["regulator"] for b in a_breaks]
    a_open = settle(regs, {twelve}, set())
    a_specs = [
        {"label": f"12 V on, all FPGA rail breaks open: the regulators {', '.join(sorted(set(a_regs)))} run, the FPGA pins of {', '.join(fpga_rails)} are unpowered",
         "stage": "a1 regulators on, FPGA isolated", "rails_on": a_open, "isolated": [f"{fpga_ref} {r}" for r in fpga_rails]},
    ] + [
        {"label": f"all breaks closed together (power off first); the ramp passes {k}" if not states[k]["depth"] == 3 else f"all breaks closed together, settled: {k}",
         "stage": "a2 breaks closed together", "rails_on": set(states[k]["rails_on"]), "transient": states[k]["depth"] != 3}
        for k in built
    ]
    a_forbidden = []
    for n_closed in (1, 2):
        a_forbidden.append({"label": f"{n_closed} of {len(fpga_rails)} FPGA rail breaks closed, the others open", "reason": RULE_CLOSE_TOGETHER,
                            "combinations": _comb(len(fpga_rails), n_closed)})
    # ------------------------------------------------------------------ (b)
    rf_set = set(rf_pa_regulators(regs, groups))
    b_rf_regs = set(rf_set)
    b_dig_regs = set(regs) - b_rf_regs
    # rails fed by the digital branch: the regulators of the 12 V node that are not RF/PA, and their descendants
    dig_rails = settle(regs, {twelve}, b_rf_regs)
    rf_only = settle(regs, {twelve}, {r for r, v in regs.items() if v["rail_in"] == twelve} - b_rf_regs)
    touched_12v = sorted({ref for ref, _ in nl.nets[rails[twelve]]})
    b_break = {
        "id": "b-12V", "rail": twelve, "net": rails[twelve],
        "regulator": ", ".join(sorted(b_rf_regs)) + " (RF/PA side)  |  " + ", ".join(sorted(r for r, v in regs.items() if v["rail_in"] == twelve and r not in b_rf_regs)) + " (digital side)",
        "sense_point": "not applicable: the break is on the 12 V input net, ahead of every regulator's feedback network",
        "element": "a 0 ohm resistor or a bead rated for the 12 V input current (power.yaml input_12v)",
        "regulator_side": [f"{x}" for x in sorted(b_rf_regs)], "sense": [], "supervisors": [], "fpga_pins": [],
        "other_loads": [f"{ref}" for ref in touched_12v if _cls(ref) not in ("C",)], "decoupling_caps_on_net": sum(1 for ref in touched_12v if _cls(ref) == "C"),
        "beads_on_net": [f"{ref}" for ref in touched_12v if _cls(ref) == "FB"],
        "rail_typ_a": rail_loads[twelve]["typ_a"], "rail_max_a": rail_loads[twelve]["max_a"], "fpga_typ_a": 0.0, "fpga_max_a": 0.0, "loads": touched_12v,
        "which_side_each_part_sits": "set by the layout pass; the netlist holds one 12 V net",
    }
    rf_out_rails = sorted(rf_only - {twelve})
    dig_only_rails = sorted(dig_rails - {twelve})
    rf_groups_missing = sorted({r for g in ("R",) for r in groups[g]} - set(rf_out_rails))
    b_specs = [
        {"label": "digital side only: 12 V on the digital branch, RF/PA branch not supplied", "stage": "b1 digital side", "rails_on": dig_rails},
        {"label": "RF/PA side only: 12 V on the RF/PA branch, digital branch not supplied", "stage": "b2 RF/PA side", "rails_on": rf_only},
    ] + [
        {"label": f"both sides joined (break closed); the ramp passes {k}" if states[k]["depth"] != 3 else f"both sides joined, settled: {k}",
         "stage": "b3 both sides", "rails_on": set(states[k]["rails_on"]), "transient": states[k]["depth"] != 3}
        for k in built
    ]
    # ------------------------------------------------------------------ (c)
    c_specs = [
        {"label": f"12 V from the bench supply, no breaks; the ramp passes {k}" if states[k]["depth"] != 3 else f"12 V from the bench supply, settled: {k}",
         "stage": "c1 whole board on 12 V", "rails_on": set(states[k]["rails_on"]), "transient": states[k]["depth"] != 3}
        for k in built
    ]
    opts: dict[str, Any] = {}
    defs = {
        "a": (a_breaks, a_specs, a_forbidden, sorted(set(a_regs))),
        "b": ([b_break], b_specs, [], sorted(b_rf_regs | {r for r, v in regs.items() if v["rail_in"] == twelve})),
        "c": ([], c_specs, [], []),
    }
    for oid, (breaks, specs, forbidden, touched_regs) in defs.items():
        st = _state_specs(oid + "-s", specs)
        touched_parts = sorted({ref.split(".")[0] for b in breaks for ref in (b["regulator_side"] + b["sense"] + b["supervisors"] + b["fpga_pins"] + b["other_loads"] + b["beads_on_net"])
                                if re.match(r"[A-Z]+\d+", ref)} | set(touched_regs))
        opts[oid] = {
            "id": oid, "plan_text": PLAN_TEXT[oid], "n_breaks": len(breaks), "breaks": breaks, "regulators_touched": touched_regs,
            "parts_touched": touched_parts, "states": st, "forbidden_by_rule": forbidden,
            "stages": sorted({s["stage"] for s in st}),
            "gaps": _gaps(oid),
        }
    opts["b"]["rf_pa_regulators"] = sorted(b_rf_regs)
    opts["b"]["digital_regulators"] = sorted(r for r, v in regs.items() if v["rail_in"] == twelve and r not in b_rf_regs)
    opts["b"]["rf_side_rails"] = rf_out_rails
    opts["b"]["digital_side_rails"] = dig_only_rails
    opts["b"]["rf_rails_left_on_digital_side"] = sorted(set(groups["R"]) & set(dig_only_rails))
    opts["b"]["note"] = ("a single break at the 12 V net splits the regulators fed from it; the 3V0 RF rail is made by U20 from 3V8 (digital side), "
                         "so it stays on the digital side; putting it on the RF/PA side takes a second break on U20's input")
    return {"options": opts, "fpga_rails": fpga_rails, "built_states": built, "all_rails": sorted(all_rails), "n_sequencing_states": len(states)}


def _comb(n: int, k: int) -> int:
    from math import comb
    return comb(n, k)


def _gaps(oid: str) -> list[str]:
    g = []
    if oid in ("a", "b"):
        g.append("rating of the break element (a 0 ohm resistor or bead): no hand-over publishes a current rating or a resistance; the user picks the part (PLAN.md section 7)")
        g.append("position of each break and which side each load sits on: layout decision, not in the netlist (one net per rail)")
    else:
        g.append("bench supply current limit per stage: set in BRU-03 from power.yaml; this option adds no part")
    return g
