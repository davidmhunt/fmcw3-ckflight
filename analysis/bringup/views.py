"""Rows and coverage of `analysis/bringup/` (`brd-12`: BRU-01 to BRU-04).

Every number comes from `models/` (and so from the four hand-overs, the netlist and the board file); the human-facing text of each
`coverage.yaml` row is formatted here from a result. `coverage_yaml()` writes `coverage.yaml` from the rows' META.

Finding rules of the rows (a flagged row carries a finding, PLAN.md Rule 9), in this order:
  BU3  the board file is behind the schematic for this net (a part not placed, or the board's connectivity differs)
  BU1  a rail with no dedicated test point in the board file (the test point PLAN.md Rule 9 asks for is missing: out of range)
  BU2  a net reachable only at an IC or connector pad, or with no ground pad within the screening distance of its probe pad
"""
from __future__ import annotations

import re
from typing import Any

import yaml

from analysis.bringup import inputs as IN

CLASS_WORD = {"rail": "Rail", "supply": "Filtered or input supply", "power_good": "Power-good", "enable": "Enable", "reset": "Reset", "config": "Configuration", "clock": "Clock"}
REACH_KIND = ("screening distance of this analysis: PLAN.md Rule 9 asks for a ground pad nearby and gives no distance; the user sets it "
              "(what-if ground_reach_mm=); not a hand-over value")


def slug(net: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", net.lower()).strip("_")
    return s or "net"


def _r(x: Any, n: int = 2) -> float | None:
    return None if x is None else round(float(x), n)


class Rows:
    """Collects `sim/survey.json` rows and `coverage.yaml` META for one build."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.meta: list[dict[str, Any]] = []
        self.row_of: dict[str, tuple[str, str]] = {}     # net -> (BRU-01 row id, its finding)

    def add(self, rid: str, ev: str, what: str, unit: str, typ: float | None, worst: float | None, corner: str, *, kind: str = "net",
            nets: list[str] | None = None, parts: list[str] | None = None, also: dict[str, Any] | None = None, limit: float | None = None,
            ltype: str = "max", lkind: str = "", finding: str = "", digits: int = 2, method: str = "calculated", info: str = "",
            note: str = "", uses: list[str] | None = None, ood: str = "", flag: str = "", extra: dict[str, Any] | None = None) -> None:
        worst_val = typ if worst is None else worst
        margin = None
        status = info or "Information"
        needs_depth = False
        if limit is not None and worst_val is not None:
            margin = round(limit - worst_val if ltype == "max" else worst_val - limit, 2)
            if margin < 0:
                status, needs_depth = "Gap", True
            elif limit != 0 and abs(margin / limit) < 0.1:
                status, needs_depth = "Marginal", True
            else:
                status = "Meets"
        if flag:
            status, needs_depth = ("Marginal" if status in ("Meets", "Information") else status), True
        if ood:
            needs_depth = True
            status = "Gap" if status in ("Meets", "Information", "Marginal") else status
        if needs_depth and not finding:
            raise ValueError(f"{rid}: flagged row must carry a finding")
        uses_list = list(uses or [])
        placeholder = any(IN.handover_placeholder(u.split(".")[0], u.split(".")[1]) for u in uses_list)
        self.rows[rid] = {
            "id": rid, "typ": _r(typ, digits), "worst": _r(worst_val, digits), "corner": corner, "unit": unit,
            "limit": _r(limit, digits), "limit_hi": None, "limit_type": ltype if limit is not None else "", "limit_role": "limit" if limit is not None else "",
            "limit_kind": lkind if limit is not None else "", "margin": _r(margin, digits), "status": status, "needs_depth": needs_depth,
            "finding": finding, "note": note, "out_of_range": ood, "reason": flag, "method": method, "uses_handover": uses_list,
            "placeholder": placeholder, **(extra or {}),
        }
        self.meta.append({
            "id": rid, "answers": [ev], "what": what, "kind": kind, "nets": list(nets or []), "parts": list(parts or []), "also": also or {},
            "unit": unit, "digits": digits, "limit_type": ltype if limit is not None else "", "limit_kind": lkind if limit is not None else "",
            "finding": finding, "method": method, "info": info, "out_of_range": ood, "has_result": typ is not None, "note": note,
        })


    def split_parts(self, parts: list[str]) -> tuple[list[str], list[str]]:
        """(parts no earlier row names: this row's members, parts an earlier row names: `also`); a part is a member of one row (tools/coverage.py)."""
        claimed = {p for m in self.meta for p in m["parts"]}
        return [p for p in parts if p not in claimed], [p for p in parts if p in claimed]


def _also(also: dict[str, Any] | None, parts: list[str]) -> dict[str, Any] | None:
    d = {k: v for k, v in (also or {}).items() if v}
    if parts:
        d["parts"] = parts
    return d or None


# ------------------------------------------------------------------------------------------------------------------ BRU-01
def _net_finding(a: dict[str, Any], reach: float) -> tuple[str, str, str]:
    """(finding, out_of_range text, flag text) for one net of the access table."""
    best = a["best"]
    ood = flag = ""
    finding = ""
    if a["board_differs"]:
        ood = "the board file joins this net's pads differently from the schematic (parts or footprints of the board file are behind the schematic)"
        finding = "BU3"
    elif best is None:
        ood = ("no geometry yet: " + ", ".join(a["missing_parts"]) if a["missing_parts"] else "no pad on an outer layer of the board file reaches this net")
        finding = "BU3" if a["missing_parts"] else "BU2"
    if a["tp_required"] and not a["dedicated_tp"]:
        ood = ood or "PLAN.md Rule 9: the board file has no dedicated test point on this rail"
        finding = finding or "BU1"
    if best is not None and not ood:
        if best["ground_mm"] is None or best["ground_mm"] > 0.9 * reach:     # beyond the criterion, or inside the 10 % margin band of Rule 9
            finding = "BU2"
        elif best["rank"] == 3:
            ood = "only an IC, ESD-array or connector pad reaches this net: no passive, header or test pad to probe (access rule of this analysis)"
            finding = "BU2"
    return finding, ood, flag


def _access_text(a: dict[str, Any]) -> str:
    b = a["best"]
    if b is None:
        return "no pad on an outer layer"
    from analysis.bringup.models.access import RANK_NAMES
    return (f"{RANK_NAMES[b['rank']]} {b['ref']}.{b['pad']} at ({b['x']:.2f}, {b['y']:.2f}) mm, {'both sides' if b['side'] == 'F+B' else b['side'] + '.Cu'}; "
            f"nearest ground pad {b['ground']} at {b['ground_mm']} mm" if b["ground"] else f"{b['ref']}.{b['pad']}, no ground pad on the same side")


def bru01(r: Rows, acc: dict[str, dict[str, Any]], gaps: dict[str, Any], forbidden: dict[str, str], reach: float) -> dict[str, Any]:
    used: set[str] = set()
    n_rule = 0
    for net, a in sorted(acc.items(), key=lambda kv: (list(CLASS_WORD).index(kv[1]["cls"]), kv[0])):
        rid = f"bru01_{slug(net)}"
        while rid in used:
            rid += "_x"
        used.add(rid)
        finding, ood, flag = _net_finding(a, reach)
        b = a["best"]
        if a["forbidden"]:
            n_rule += 1
            ood = ood or f"PLAN.md section 5: this net is {a['forbidden']}"
            finding = finding or "BU2"
        what = f"{CLASS_WORD[a['cls']]} {net}: probe pad and nearest ground pad ({a['rule']})"
        corner = _access_text(a)
        notes = []
        if a["missing_parts"]:
            notes.append("no geometry yet for " + ", ".join(a["missing_parts"]))
        if a["tp_required"] and not a["dedicated_tp"] and b is not None:
            notes.append(f"the rail is probed today at {b['ref']}.{b['pad']}")
        if a["rf_part_pad"]:
            notes.append("the pad belongs to an RF-chain part (rf_nets.yaml parts): a caution, the net itself is not an RF net")
        if b is not None:
            notes.append(f"pad {b['w']} x {b['h']} mm; {a['pads_reachable']} of {a['pins']} pins reachable on an outer layer")
        r.row_of[net] = (rid, finding)
        r.add(rid, "BRU-01", what, "mm", None if b is None else b["ground_mm"], None if b is None else b["ground_mm"], corner, kind="rail" if a["cls"] in ("rail", "supply") else "net",
              nets=[net], limit=reach, lkind=REACH_KIND, finding=finding, ood=ood, flag=flag, note="; ".join(notes) or "",
              extra={"net": net, "cls": a["cls"], "rule": a["rule"], "access": b, "dedicated_tp": a["dedicated_tp"], "board_differs": a["board_differs"],
                     "missing_parts": a["missing_parts"], "forbidden": a["forbidden"], "pads_reachable": a["pads_reachable"], "pins": a["pins"]})
    ng = gaps["no_geometry"]
    r.add("bru01_no_geometry", "BRU-01", "Parts of the schematic with no footprint in the board file (no geometry yet)", "parts", float(len(ng)), float(len(ng)),
          "parts " + ", ".join(ng) + f"; footprints with a pad missing for a connected pin: {', '.join(f'{k} (pins {', '.join(v)})' for k, v in gaps['pins_without_pad'].items())}; footprint with no part in the schematic: {', '.join(gaps['extra_footprints'])}",
          kind="part", parts=ng, limit=0.0, lkind="none: a part with no footprint has no probe access to state", digits=0, finding="BU3",
          note="Their nets are rows above; a part not placed cannot be probed, and the row of a net with a missing part names it.",
          extra={"parts": ng, "pins_without_pad": gaps["pins_without_pad"], "extra_footprints": gaps["extra_footprints"]})
    return {"rule_breaking_nets": n_rule}


# ------------------------------------------------------------------------------------------------------------------ BRU-02
OPTION_MEMBERS = {"a": ["U17", "U23", "U25"], "b": ["U18", "U19", "U21"], "c": ["CON2"]}
OPTION_ALSO = {"a": {"nets": ["/1V0", "/1V8", "/3V3D"]}, "b": {"parts": ["U17"], "nets": ["/power/12V"]}, "c": {"nets": ["/power/12V"]}}


def option_text(o: dict[str, Any]) -> str:
    """One paragraph, the same fields for every option: breaks, regulators and parts touched, stages, states, rules, gaps."""
    parts = [f"Breaks: {o['n_breaks']}"]
    for b in o["breaks"]:
        parts.append(f"{b['id']} on {b['net']} (regulator {b['regulator']}; sense point {b['sense_point']}; element {b['element']}; "
                     f"rail {b['rail_typ_a']:.3f} A typical and {b['rail_max_a']:.3f} A maximum (power.yaml rail_load_current), of which the FPGA {b['fpga_typ_a']:.3f} and {b['fpga_max_a']:.3f} A; "
                     f"{len(b['fpga_pins'])} FPGA pins, {len(b['supervisors'])} supervisor sense pins, {len(b['other_loads'])} other pins and {b['decoupling_caps_on_net']} capacitors on the net; {b['which_side_each_part_sits']})")
    parts.append("Regulators touched: " + (", ".join(o["regulators_touched"]) or "none"))
    parts.append(f"Parts on the nets of the breaks: {len(o['parts_touched'])} ({', '.join(o['parts_touched']) or 'none'})")
    parts.append("Stages allowed: " + "; ".join(o["stages"]))
    def verdict(st: dict[str, Any]) -> str:
        if "seq_verdict" not in st:
            return ""
        k = st["seq_key"]
        return (f" -> sequencing state {k}: {st['seq_verdict']}" if k else f" -> {st['seq_verdict']} (nearest sequencing state {st['seq_nearest']}, {st['seq_nearest_verdict']}"
                f"{', differing in rails ' + ', '.join(st['seq_diff']) if st['seq_diff'] else ''}); {st['seq_why']}")
    parts.append(f"Powered states created: {len(o['states'])} ({'; '.join(s['id'] + ' ' + s['label'] + verdict(s) for s in o['states'])})")
    if "counts" in o:
        parts.append("Judged by sequencing (safe_powered_states): " + ", ".join(f"{n} {v}" for v, n in o["counts"].items()))
    if o["forbidden_by_rule"]:
        parts.append("Not allowed: " + "; ".join(f"{f['label']} ({f['combinations']} combinations): {f['reason']}" for f in o["forbidden_by_rule"]))
    parts.append("Not in any hand-over or the netlist: " + "; ".join(o["gaps"]))
    if o.get("note"):
        parts.append(o["note"])
    return ". ".join(parts)


OPTION_FINDING = {"a": "BU5", "b": "BU6", "c": "BU4"}


def bru02(r: Rows, iso: dict[str, Any]) -> None:
    for oid in ("a", "b", "c"):
        o = iso["options"][oid]
        c = o["counts"]
        unsafe, not_safe = float(c["unsafe"]), float(o["n_not_safe"])
        ct = o["close_together_violations"]
        r.add(f"bru02_option_{oid}", "BRU-02", f"Option ({oid}): {o['plan_text']}", "states", unsafe, not_safe,
              f"typ: states created that sequencing judged unsafe; worst: states created that it did not judge safe ({c['not screened']} not screened, {c['unsafe']} unsafe, {c['not judged']} not judged) of {len(o['states'])}",
              kind="interface", parts=OPTION_MEMBERS[oid], also=OPTION_ALSO[oid], limit=0.0, lkind="no powered state of a stage may be unjudged or unsafe (PLAN.md section 5, sequencing safety rule)",
              method="datasheet", digits=0, finding=OPTION_FINDING[oid], note=option_text(o), uses=["power.rail_load_current", "sequencing.safe_powered_states"],
              extra={"option": oid, "n_breaks": o["n_breaks"], "regulators_touched": o["regulators_touched"], "parts_touched": o["parts_touched"], "stages": o["stages"],
                     "states": o["states"], "counts": c, "gaps": o["gaps"], "forbidden_by_rule": o["forbidden_by_rule"], "close_together_violations": ct})


def counts(acc: dict[str, dict[str, Any]], gaps: dict[str, Any], rows: dict[str, dict[str, Any]], excluded: list[dict[str, str]], reach: float, n_extra_nets: int = 0) -> dict[str, Any]:
    by_cls: dict[str, int] = {}
    for a in acc.values():
        by_cls[a["cls"]] = by_cls.get(a["cls"], 0) + 1
    rails = [a for a in acc.values() if a["cls"] == "rail"]
    return {
        "nets_covered": len(acc), "nets_in_rows": len(acc) + n_extra_nets, "nets_excluded": len(excluded), "by_class": by_cls, "rails": len(rails),
        "rails_without_dedicated_tp": sum(1 for a in rails if not a["dedicated_tp"]),
        "dedicated_test_points_in_board": sum(1 for a in acc.values() if a["dedicated_tp"]),
        "nets_with_no_reachable_pad": sum(1 for a in acc.values() if a["best"] is None),
        "nets_ic_pad_only": sum(1 for a in acc.values() if a["best"] and a["best"]["rank"] == 3),
        "nets_ground_beyond_reach": sum(1 for a in acc.values() if a["best"] and (a["best"]["ground_mm"] is None or a["best"]["ground_mm"] > reach)),
        "nets_board_differs": sum(1 for a in acc.values() if a["board_differs"]),
        "rule_breaking_pads": sum(1 for a in acc.values() if a["forbidden"]),
        "parts_no_geometry": len(gaps["no_geometry"]), "reach_mm": reach,
    }


# ------------------------------------------------------------------------------------------------------------------ BRU-03
STAGE_FINDING_BUILT, STAGE_FINDING_OTHER, GAP_FINDING = "BU4", "BU7", "BU8"


def _fmt_probe(p: dict[str, Any] | None) -> str:
    if not p:
        return "no pad on an outer layer in the board file"
    g = f", ground pad {p['ground']} at {p['ground_mm']} mm" if p["ground"] else ", no ground pad on the same side"
    return f"{p['ref']}.{p['pad']} ({'both sides' if p['side'] == 'F+B' else p['side'] + '.Cu'}){g}"


def stage_text(st: dict[str, Any]) -> str:
    tp = "; ".join(f"{t['rail']} at {_fmt_probe(t['probe'])}: {t['typ_v']:.3f} V typical, {t['min_v']:.3f} to {t['max_v']:.3f} V" for t in st["test_points"]) or "no rail"
    c = st["current"]
    ck = "; ".join(f"{k['key']} {k['hz'] / 1e6:g} MHz on {k['net']}" for k in st["clocks"]) or "none new"
    return (f"State {st['state']} ({st['name']}), reached by: {st['reached_by']}. New rails and test points: {tp}. 12 V supply {st['supply']['typ_v']:.1f} V; "
            f"current limit {c['limit_a']:.3f} A (typical {c['typ_a']:.3f} A, goal {c['goal_a']:.1f} A; {len(c['terms'])} terms summed). Clocks new in this stage: {ck}. "
            f"Sequencing verdict: {st['seq_verdict']} ({st['seq_why']})")


def bru03(r: Rows, stg: dict[str, Any]) -> None:
    for stage in stg["stages"]:
        for t in stage["test_points"]:
            if t["probe"]:
                t["probe"]["row"], t["probe"]["finding"] = r.row_of.get(t["net"], ("", ""))
        for c in stage["clocks"]:
            if c["probe"]:
                c["probe"]["row"], c["probe"]["finding"] = r.row_of.get(c["net"], ("", ""))
        for sg in stage["signals"]:
            if sg["probe"]:
                sg["probe"]["row"], sg["probe"]["finding"] = r.row_of.get(sg["net"], ("", ""))
    for st in stg["stages"]:
        c = st["current"]
        safe = st["seq_verdict"] == "safe"
        mem, rest = r.split_parts(sorted({t["source"] for t in st["test_points"]} | {st["supply"]["source"]}))
        fid = "" if safe else (STAGE_FINDING_BUILT if st["built_by_12v_alone"] else STAGE_FINDING_OTHER)
        r.add(f"bru03_stage_{st['id'].lower()}", "BRU-03", f"Stage {st['id']} ({st['state']}): supply current limit at 12 V, expected rail voltages, sequencing verdict", "A",
              c["typ_a"], c["limit_a"], f"typ: sum of the typical inputs; worst: the bench current limit, the sum of the published maxima; sequencing state {st['state']}: {st['seq_verdict']}",
              kind="interface", also=_also({"nets": [t["net"] for t in st["test_points"]]}, rest),
              parts=mem, limit=c["goal_a"], lkind="power.yaml rail_load_current input_12v goal_a (the published 12 V input current goal)",
              method="datasheet", digits=3, finding=fid, flag="" if safe else f"sequencing judged this powered state {st['seq_verdict']}, not safe", note=stage_text(st),
              uses=["power.rail_setpoints", "power.rail_load_current", "sequencing.safe_powered_states"],
              extra={"stage": st["id"], "state": st["state"], "seq_verdict": st["seq_verdict"]})
    seen: set[str] = set()
    for st in stg["stages"]:
        for c in st["clocks"]:
            if c["key"] in seen:
                continue
            seen.add(c["key"])
            lv = c["levels"] or {}
            lvl = (f"high {lv['high_v']['min']:.3f} / {lv['high_v']['typ']:.3f} / {lv['high_v']['max']:.3f} V (min / typ / max), low {lv['low_v']:.1f} V into {lv['load']}" if "high_v" in lv
                   else f"{lv.get('min')} V peak to peak minimum ({lv.get('source')})")
            r.add(f"bru03_clock_{c['key']}", "BRU-03", f"Clock {c['key']}: expected frequency and probe level in stage {st['id']}", "MHz", c["hz"] / 1e6, c["hz"] / 1e6,
                  f"{c['source']}, supplied from {c['supply_rail']} ({c['supply_how']})", kind="net", also={"nets": [c["net"]]}, method="datasheet", digits=3, info="Information",
                  note=f"Frequency from {c['hz_field']}; level from {c['level_field']}: {lvl}; first present when {c['supply_rail']} is on (stage {st['id']})"
                       + (f"; the load rail {c['load_rail']} is {'on' if c['load_rail_on'] else 'off'} in that stage" if c["load_rail"] else ""),
                  uses=["clocks.clock_frequencies", "clocks.probe_levels"])
    sigs = next((s["signals"] for s in stg["stages"] if s["signals"]), [])
    r.add("bru03_signals", "BRU-03", "Enable, reset and power-good signals of the FPGA: polarity and level during configuration", "signals", float(len(sigs)), float(len(sigs)),
          "level while the FPGA is unconfigured (digital_io state_during_config), from the first stage with every FPGA rail on", kind="interface",
          also={"nets": [s["net"] for s in sigs if s["net"]]}, method="datasheet", digits=0, info="Information",
          note="; ".join(f"{s['signal']} {s['polarity']}: {s['state_during_config']}" for s in sigs), uses=["digital_io.enable_reset_pg_polarity"])
    g = stg["gaps"]
    r.add("bru03_gaps", "BRU-03", "Values the procedure needs that no hand-over publishes", "values", float(len(g)), float(len(g)), "; ".join(x["what"] for x in g), kind="interface", also={"nets": stg["regulator_nets"]},
          limit=0.0, lkind="a value no hand-over publishes is a gap in the procedure (brd-12 step 4), not a number computed here", method="datasheet", digits=0, finding=GAP_FINDING,
          note="; ".join(f"{x['what']}: {x['why']}" for x in g), extra={"gaps": g})


# ------------------------------------------------------------------------------------------------------------------ BRU-04
RF_TAP_FINDING, MEASURE_FINDING = "BU9", "BU10"
RF_TAP_KIND = "PLAN.md section 5: RF access is by u.FL taps only (no pad on an RF trace); one connector footprint on the net is the access a bench reading needs"


def bru04(r: Rows, bench: dict[str, Any]) -> None:
    used: set[str] = set()
    for p in bench["rf_points"]:
        rid = f"bru04_rf_{slug(p['net'])}"
        while rid in used:
            rid += "_x"
        used.add(rid)
        n = float(len(p["connectors"]))
        short = 0.0 if n else 1.0
        p["row"] = rid
        r.add(rid, "BRU-04", f"RF reading point {p['net']} ({p['chain']} chain, position {p['order']}): taps missing on the net in the board file (a connector footprint on it is access)", "taps missing", short, short,
              "; ".join(p["why"]), kind="net", nets=[p["net"]], limit=None if n else 0.0, ltype="max", lkind=RF_TAP_KIND, finding="" if n else RF_TAP_FINDING, method="datasheet", digits=0,
              info="Access today" if n else "",
              note=("access today through " + ", ".join(p["connectors"]) if n else "no u.FL or SMA footprint on this net: the tap is placed in the layout pass (the user's, Schematic Change List #1)")
              + (f"; asked for by {', '.join(p['findings'])}" if p["findings"] else ""), extra={"net": p["net"], "chain": p["chain"], "order": p["order"], "why": p["why"],
                                                                                              "connectors": p["connectors"], "findings": p["findings"]})
    ex = bench["rf_excluded"]
    r.add("bru04_rf_balanced", "BRU-04", "Balanced RF nets of the LO and receive chains: no u.FL tap (a single tap cannot read a pair)", "nets", float(len(ex)), float(len(ex)),
          "read at the single-ended net before each balun", kind="net", nets=[e["net"] for e in ex], method="datasheet", digits=0, info="Information",
          note="; ".join(f"{e['net']} ({e['chain']} {e['order']})" for e in ex), extra={"excluded": ex})
    owned: set[str] = set()
    for m in bench["measurements"]:
        rid = f"bru04_meas_{m['id'].lower()}"
        other = sorted({t["net"] for t in m["targets"] if t["kind"] == "other"} - owned)
        owned |= set(other)
        rest = sorted({t["net"] for t in m["targets"]} - set(other))
        mem, prest = r.split_parts(m["parts"])
        nw = float(m["n_without"])
        stated = m["access_today"] not in ("not stated", "not surveyed")
        fid = (RF_TAP_FINDING if m["rf"] else MEASURE_FINDING) if (nw > 0 or not stated) else ""
        tgt = "; ".join(f"{t['net']} ({t['how']}): {'access' if t['access'] else 'no access' if t['access'] is False else 'not screened'}, {t['detail']}" for t in m["targets"])
        r.add(rid, "BRU-04", f"Bench measurement asked by finding {m['id']} ({m['severity']}): nets it names that the board file gives no access to today", "nets", nw, nw,
              f"instrument: {', '.join(m['instruments'])}; access today: {m['access_today']} ({m['n_access']} of {m['n_targets']} nets)", kind="interface", nets=other, parts=mem, also=_also({"nets": rest}, prest),
              limit=0.0 if (nw > 0 or not stated) else None, lkind="a bench measurement asked by an open finding needs access to every net it names (spec/findings.yaml answered_by and options)", finding=fid,
              info="" if (nw > 0 or not stated) else "Access today",
              flag="" if stated else "the finding names no net the survey can screen: the measurement point is not stated", method="datasheet", digits=0,
              note=f"asks: {' '.join(m['ask'])} Targets: {tgt or 'none named'}", extra={"finding_id": m["id"], "instruments": m["instruments"], "access_today": m["access_today"],
                                                                                    "n_targets": m["n_targets"], "n_access": m["n_access"], "n_without": m["n_without"]})


# ------------------------------------------------------------------------------------------------------------------ coverage
def coverage_yaml(meta: list[dict[str, Any]], subject: dict[str, Any]) -> str:
    """Render `coverage.yaml` from the rows' META and the subject (selected nets, excluded nets, parts)."""
    nets = sorted(set(subject["nets"]) | set(subject.get("extra_nets", [])) | {x["net"] for x in subject["excluded"]})
    parts = sorted(subject["parts"])
    doc: dict[str, Any] = {
        "survey": "normal", "kicad": "kicad",
        "subject": {
            "title": "Probe access and first power-up of the 2-RX board: every rail, enable, power-good, clock, reset and configuration net, the three rail-isolation options and the staged power-up",
            "parts": [{"ref": "(" + "|".join(re.escape(p) for p in parts) + ")"}],
            "nets": [{"net": "(" + "|".join(re.escape(n) for n in nets) + ")"}],
        },
        "excluded": [{"nets": [x["net"]], "reason": x["reason"]} for x in subject["excluded"]],
        "rows": [],
    }
    for m in meta:
        rid = m["id"]
        row: dict[str, Any] = {"id": rid, "answers": m["answers"], "what": m["what"], "kind": m["kind"]}
        if m["parts"]:
            row["parts"] = m["parts"]
        if m["nets"]:
            row["nets"] = m["nets"]
        if m["also"]:
            row["also"] = m["also"]
        row["method"] = m["method"]
        row["evaluation"] = "survey.py"
        if m["has_result"]:
            row["result"] = {"typ": {"data": f"sim/survey.json#rows.{rid}.typ"}, "worst": {"data": f"sim/survey.json#rows.{rid}.worst"},
                             "corner": {"data": f"sim/survey.json#rows.{rid}.corner"}}
        if m["limit_type"]:
            row["limit"] = {"data": f"sim/survey.json#rows.{rid}.limit", "type": m["limit_type"], "kind": m["limit_kind"]}
        row["unit"] = m["unit"]
        row["digits"] = m["digits"]
        if m["finding"]:
            row["finding"] = m["finding"]
        if m["out_of_range"]:
            row["out_of_range"] = m["out_of_range"]
        if m["note"]:
            row["note"] = m["note"]
        doc["rows"].append(row)
    header = ("# Netlist-driven coverage of the bringup domain (brd-12): BRU-01 to BRU-04.\n"
              "# Generated by `survey.py --coverage` from views.py; a test keeps the two equal. Numbers come from sim/survey.json.\n")
    return header + yaml.safe_dump(doc, sort_keys=False, width=140, allow_unicode=True)
