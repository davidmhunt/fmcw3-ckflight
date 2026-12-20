"""BRU-03: the staged first power-up (pure, no disk).

Every value carries the field of the hand-over it was read from (`fields`); a value no hand-over publishes is a gap
(`gaps`), never a number computed here. The only arithmetic is a sum of published fields.

Stage ladder (rule, read from `sequencing.yaml safe_powered_states`): the `off` state, then the states of group `D` (digital side)
by depth, then the settled depth with the groups added one at a time in the order the hand-over lists them (`groups`).
A stage is the sequencing state with that depth and set of groups; its powered state goes through `states.judge_states`.

Bench supply current limit of a stage (rule): the sum of the published maxima (`rail_load_current.loads[].max_a` of the loads on the
12 V node and `regulator_inputs[].max_a` of the regulators the stage runs from 12 V), the typical sum alongside. The hand-over
publishes the regulator input at the whole output load, not per stage, so the sum is an upper bound of the stage (gap `stage_current`).
"""
from __future__ import annotations

import re
from typing import Any

from analysis.bringup.models import states as ST

SUPPLY_NAME = re.compile(r"^Net-\([A-Z]+\d+-(VCC\d?|VDD|VP|VPHY|VPLL)\)$")
TWELVE = "12V"
LADDER_RULE = ("the `off` state, then the digital-side group (the first group the hand-over lists) by depth, then the settled depth with the other groups added one at a time "
               "in the order sequencing lists them; each stage is the sequencing state with that depth and set of groups")


def ladder(seq: dict[str, Any]) -> list[tuple[str, str]]:
    """[(stage id, sequencing state key)]: off, the D-group depths, then the other groups added in the hand-over's order."""
    states, groups = seq["states"], list(seq["groups"])
    first = groups[0]
    depths = sorted({s["depth"] for s in states.values() if s["depth"] is not None})

    def find(depth: int, gs: list[str]) -> str:
        hit = [k for k, s in states.items() if s["depth"] == depth and set(s["groups"]) == set(gs)]
        if len(hit) != 1:
            raise KeyError(f"sequencing has {len(hit)} states with depth {depth} and groups {gs}")
        return hit[0]

    keys = ["off"] + [find(d, [first]) for d in depths if any(x["depth"] == d and set(x["groups"]) == {first} for x in states.values())]
    added = [first]
    for g in groups[1:]:
        added = added + [g]
        keys.append(find(depths[-1], added))
    return [(f"S{i}", k) for i, k in enumerate(keys)]


def rail_of_net(rail_nets: dict[str, str], net: str) -> str | None:
    return next((r for r, n in rail_nets.items() if n == net), None)


def supply_rail(nl, ref: str, rail_nets: dict[str, str]) -> tuple[str | None, str]:
    """The rail a part is supplied from: its supply-pin net, or a rail net, followed through one ferrite bead. (rail, how)."""
    for pin, net in sorted(nl.byref[ref].items()):
        r = rail_of_net(rail_nets, net)
        if r:
            return r, f"{ref} pin {pin} is on {net}"
        if SUPPLY_NAME.match(net):
            for bref, bpins in nl.byref.items():
                if nl.comps[bref].get("mpn", "").startswith("BLM") or bref.startswith("FB"):
                    nets = list(bpins.values())
                    if net in nets and len(nets) == 2:
                        other = nets[0] if nets[1] == net else nets[1]
                        rr = rail_of_net(rail_nets, other)
                        if rr:
                            return rr, f"{ref} pin {pin} is on {net}, behind ferrite bead {bref} from {other}"
    return None, f"no supply pin of {ref} reaches a rail net in the netlist"


def signal_net(nl, row: dict[str, Any], fpga_ref: str) -> str | None:
    """The net of a polarity-table signal: its FPGA pin, else the far-end part pin named in the row."""
    pin = row.get("u30_pin")
    if pin and pin != "none":
        return nl.byref.get(fpga_ref, {}).get(pin)
    m = re.match(r"([A-Z]+\d+)\.(\w+)", row.get("far_end", ""))
    return nl.byref.get(m.group(1), {}).get(m.group(2)) if m else None


def _probe(probes: dict[str, dict[str, Any]], net: str) -> dict[str, Any] | None:
    a = probes.get(net)
    if not a or not a.get("best"):
        return None
    b = a["best"]
    return {"net": net, "ref": b["ref"], "pad": b["pad"], "x": b["x"], "y": b["y"], "side": b["side"], "ground": b["ground"], "ground_mm": b["ground_mm"],
            "row": a.get("row", ""), "finding": a.get("finding", ""), "dedicated_tp": a["dedicated_tp"]}


def clock_entries(nl, freq: dict[str, Any], levels: dict[str, Any], rail_nets: dict[str, str], *, source_ref: str, tcxo_ref: str) -> list[dict[str, Any]]:
    """The clocks a first power-up probes: the TCXO output and the three outputs of the buffer, each with its net, supply rail, frequency and level fields."""
    out = []
    sup, how = supply_rail(nl, source_ref, rail_nets)
    for key in sorted(k for k in freq if re.fullmatch(r"u6_clk\d", k)):
        m = re.search(r"through (R\d+)", freq[key]["what"])
        net = None
        if m:
            nets = [n for n in nl.byref[m.group(1)].values() if not n.startswith(f"Net-({source_ref}-CLK")]
            net = nets[0] if len(nets) == 1 else None
        lv = next((k for k in levels["clock_outputs"] if k.startswith(key + "_at_")), None)
        out.append({"key": key, "net": net, "source": f"{source_ref} output through {m.group(1) if m else '?'}", "supply_rail": sup, "supply_how": how,
                    "hz": freq[key]["hz"], "hz_field": f"clocks.clock_frequencies.value.{key}.hz", "level_key": lv,
                    "level_field": f"clocks.probe_levels.value.clock_outputs.{lv}" if lv else None, "levels": levels["clock_outputs"][lv] if lv else None})
    sup2, how2 = supply_rail(nl, tcxo_ref, rail_nets)
    ynet = next((n for n in nl.byref[tcxo_ref].values() if re.search(r"-OUT\)$", n)), None)
    out.insert(0, {"key": "y2", "net": ynet, "source": f"{tcxo_ref} output", "supply_rail": sup2, "supply_how": how2, "hz": freq["y2"]["hz"],
                   "hz_field": "clocks.clock_frequencies.value.y2.hz", "level_key": "y2_output_vpp", "level_field": "clocks.probe_levels.value.y2_output_vpp",
                   "levels": levels["y2_output_vpp"]})
    return out


def analyse(nl, *, seq: dict[str, Any], setpoints: dict[str, dict[str, Any]], regs: dict[str, dict[str, Any]], load_items: list[dict[str, Any]],
            input_12v: dict[str, Any], probes: dict[str, dict[str, Any]], clocks: list[dict[str, Any]], polarity: list[dict[str, Any]],
            option_states: dict[str, list[dict[str, Any]]], fpga_ref: str, fpga_rails: list[str], regulator_nets: list[str],
            row_findings: dict[str, str] | None = None, down_rows: dict[str, dict[str, Any]] | None = None,
            flash: dict[str, Any] | None = None, groups_field: str = "") -> dict[str, Any]:
    """The stage table: rails and test points with expected voltage, current limit, clocks, signals, verdict, each with its field."""
    states = seq["states"]
    rail_nets = {r: v["net"] for r, v in setpoints.items()}
    direct = [x for x in load_items if x["rail"] == TWELVE]
    lad = ladder(seq)
    created = [{"id": sid, "label": states[k]["name"], "rails_on": list(states[k]["rails_on"]), "isolated": []} for sid, k in lad]
    judged = {j["id"]: j for j in ST.judge_states(created, states, row_findings)}
    stages: list[dict[str, Any]] = []
    prev_rails: set[str] = set()
    prev_clk: set[str] = set()
    sig_rows = [(i, r) for i, r in enumerate(polarity)]
    for sid, key in lad:
        s = states[key]
        on = set(s["rails_on"])
        new = [r for r in setpoints if r in on and r not in prev_rails]
        tps = []
        for r in new:
            sp = setpoints[r]
            base = f"power.rail_setpoints.value.{r}.cases"
            tps.append({"rail": r, "net": sp["net"], "source": sp["source"], "typ_v": sp["cases"]["typ"]["nom_v"], "min_v": sp["cases"]["ambient"]["min_v"],
                        "max_v": sp["cases"]["ambient"]["max_v"], "rb_min_v": sp["cases"]["rated_bound"]["min_v"], "rb_max_v": sp["cases"]["rated_bound"]["max_v"],
                        "fields": {"typ": f"{base}.typ.nom_v", "min": f"{base}.ambient.min_v", "max": f"{base}.ambient.max_v",
                                   "rb_min": f"{base}.rated_bound.min_v", "rb_max": f"{base}.rated_bound.max_v"},
                        "probe": _probe(probes, sp["net"])})
        # supply current at the 12 V node: the loads on it and the regulators the stage runs from it
        terms = []
        for x in direct:
            terms.append({"what": f"load {x['ref']} on 12V", "typ_a": x["typ_a"], "max_a": x["max_a"],
                          "typ_field": f"power.rail_load_current.value.loads[id={x['id']}].typ_a", "max_field": f"power.rail_load_current.value.loads[id={x['id']}].max_a"})
        for ref, v in regs.items():
            if v["rail_in"] == TWELVE and v["rail_out"] in on:
                terms.append({"what": f"regulator {ref} input ({v['rail_out']} output)", "typ_a": v["typ_a"], "max_a": v["max_a"],
                              "typ_field": f"power.rail_load_current.value.regulator_inputs[ref={ref}].typ_a",
                              "max_field": f"power.rail_load_current.value.regulator_inputs[ref={ref}].max_a"})
        running = sid != "S0"
        typ_a = sum(t["typ_a"] for t in terms) if running else 0.0
        max_a = sum(t["max_a"] for t in terms) if running else 0.0
        if not running:
            terms = []
        # clocks: present once the supply rail of the source is on
        new_clk = []
        for c in clocks:
            if c["key"] in prev_clk or c["supply_rail"] not in on:
                continue
            lvl_rail = (c["levels"] or {}).get("rail") if isinstance(c["levels"], dict) else None
            new_clk.append({**c, "probe": _probe(probes, c["net"]) if c["net"] else None, "load_rail": lvl_rail, "load_rail_on": (lvl_rail in on) if lvl_rail else None})
        # enable / reset / power-good signals of the FPGA, once every FPGA rail is on (the FPGA is unconfigured: state during configuration)
        fpga_on = all(r in on for r in fpga_rails)
        sigs = []
        if fpga_on and not any(st["signals"] for st in stages):
            for i, row in sig_rows:
                net = signal_net(nl, row, fpga_ref)
                sigs.append({"signal": row["signal"], "net": net, "polarity": row["polarity"], "state_during_config": row.get("state_during_config"),
                             "config_voltage_v": row.get("config_voltage_v"), "far_end": row.get("far_end"), "u30_pin": row.get("u30_pin"),
                             "fields": {"polarity": f"digital_io.enable_reset_pg_polarity.value[signal={row['signal']}].polarity",
                                        "level": f"digital_io.enable_reset_pg_polarity.value[signal={row['signal']}].state_during_config",
                                        "config_voltage_v": f"digital_io.enable_reset_pg_polarity.value[signal={row['signal']}].config_voltage_v"},
                             "probe": _probe(probes, net) if net else None})
        j = dict(judged[sid])
        if not running:
            # nothing is connected: there is no entry and no removal in this stage (the off state's own `leave` is the charge left by an earlier removal)
            j["seq_phases"] = {"enter": "n/a", "sit": j["seq_phases"]["sit"], "leave": "n/a"}
            j["seq_verdict"] = ST.combine(j["seq_phases"])
            j["seq_why"] = f"{states[key]['verdict_why']}; no bench supply is connected, so the stage has no entry and no 12 V removal to judge"
        reach = sorted(oid for oid, sts in option_states.items() if any(set(o["rails_on"]) == on and not o.get("isolated") for o in sts))
        removal = [{"check": c["id"], **down_rows[c["id"]]} for c in s["judged_from"]["sit"].get("checks", []) if down_rows and c["id"] in down_rows and down_rows[c["id"]]["status"] == "Gap"
                   and c.get("driver_rail") in on and c.get("receiver_rail") in on]      # a removal acts on a pair of pins whose two rails are both up
        stages.append({
            "removal_checks": removal, "id": sid, "state": key, "name": s["name"], "reached_by": s["reached_by"], "reached_field": f"sequencing.safe_powered_states.value.states.{key}.reached_by",
            "built_by_12v_alone": s["built_by_12v_alone"], "rails_on": list(s["rails_on"]), "rails_off": list(s["rails_off"]), "new_rails": new,
            "rails_field": f"sequencing.safe_powered_states.value.states.{key}.rails_on",
            "supply": {"rail": TWELVE, "source": setpoints[TWELVE]["source"], "typ_v": setpoints[TWELVE]["cases"]["typ"]["nom_v"], "field": f"power.rail_setpoints.value.{TWELVE}.cases.typ.nom_v"},
            "test_points": tps, "current": {"terms": terms, "typ_a": round(typ_a, 6), "limit_a": round(max_a, 6), "goal_a": input_12v["goal_a"],
                                            "goal_field": "power.rail_load_current.value.input_12v.goal_a",
                                            "rule": "sum of the published maxima (max_a) of the loads on the 12 V node and of the regulator inputs the stage runs from it; 0 with nothing connected"},
            "clocks": new_clk, "signals": sigs, "seq_key": j["seq_key"], "seq_verdict": j["seq_verdict"], "seq_why": j["seq_why"],
            "seq_phases": j["seq_phases"], "seq_phase_rows": j["seq_phase_rows"], "turn_off_judged": j["seq_phases"]["leave"], "running": running,
            "verdict_field": f"sequencing.safe_powered_states.value.states.{key}.verdict", "reachable_by_options": reach,
        })
        prev_rails |= on
        prev_clk |= {c["key"] for c in new_clk}
    pol_nets = {signal_net(nl, row, fpga_ref) for row in polarity}
    gaps = [
        {"id": "stage_current", "what": "per-stage 12 V supply current",
         "why": "power.yaml rail_load_current publishes each regulator's input current at its whole output load and the board total, not the current of a partly powered board; the limit of a stage is the sum of the published maxima, an upper bound that a fault below it does not trip"},
        {"id": "enable_polarity", "what": "polarity of the regulator and amplifier enable and power-good nets",
         "why": "digital_io enable_reset_pg_polarity lists the FPGA-driven signals only; the nets " + ", ".join(sorted(n for n in regulator_nets if n not in pol_nets)) + " have no published polarity or level (the held-low state of the U23 EN net and the U25 EN from U23 power-good are named only in sequencing's reached_by text)"},
        {"id": "off_rail_level", "what": "expected level of a rail that must stay off in a stage",
         "why": "sequencing publishes which rails are off (rails_off) and the charge left after a removal, not a leakage level or limit for a probe on an off rail"},
    ]
    cfg = None
    if flash and flash.get("config_time_worst_s") is not None:
        cfg = {"worst_s": flash["config_time_worst_s"], "typ_s": flash.get("config_time_typ_s"),
               "worst_field": "digital_io.configuration_and_jtag.value.flash.config_time_worst_s", "typ_field": "digital_io.configuration_and_jtag.value.flash.config_time_typ_s"}
    return {"stages": stages, "gaps": gaps, "config_time": cfg, "groups": dict(seq["groups"]), "groups_field": "sequencing.safe_powered_states.value.groups", "ladder_rule": LADDER_RULE, "n_stages": len(stages), "regulator_nets": sorted(regulator_nets),
            "not_staged": [{"what": "FT2232H CLKOUT (60 MHz) and the USB state", "why": "needs the USB cable and the FIFO mode; sequencing's `usb` state (12 V off, USB plugged) is not screened, so it is not a stage"}]}
