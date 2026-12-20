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
# The row text must fit one line of a slide (about 66 characters), so the selection rule moves to the note.
CLASS_SHORT = {"rail": "Rail", "supply": "Supply", "power_good": "Power-good", "enable": "Enable", "reset": "Reset", "config": "Config", "clock": "Clock"}
OPTION_SHORT = {"a": "one break per FPGA rail output", "b": "one break, RF/PA side from digital", "c": "no breaks, bench supply only"}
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
def _net_findings(a: dict[str, Any], reach: float) -> dict[str, tuple[str, str]]:
    """The conditions of one net of the access table, each as (finding, out_of_range text), keyed by the row that states it:
    `ground` (the net's own row: the nearest ground pad is beyond the criterion or inside the 10 % band of Rule 9), `passive` (no passive, header or
    test pad reaches the net), `boarddiff` (the board file joins other pads to the net than the schematic does), `rule` (PLAN.md section 5)."""
    best = a["best"]
    out: dict[str, tuple[str, str]] = {}
    if a["board_differs"]:
        out["boarddiff"] = ("BU3", "the board file joins this net's pads differently from the schematic (parts or footprints of the board file are behind the schematic)")
    if best is None:
        out["passive"] = ("BU3" if a["missing_parts"] or a["board_differs"] else "BU2",
                          ("no geometry yet: " + ", ".join(a["missing_parts"]) if a["missing_parts"] else "no pad on an outer layer of the board file reaches this net"))
    elif not a["board_differs"]:
        if best["rank"] == 3:
            out["passive"] = ("BU2", "only an IC, ESD-array or connector pad reaches this net: no passive, header or test pad to probe (access rule of this analysis)")
    if best is not None and (best["ground_mm"] is None or best["ground_mm"] > 0.9 * reach):     # beyond the criterion, or inside the 10 % margin band of Rule 9
        out["ground"] = ("BU2", "")
    if a["forbidden"]:
        out["rule"] = ("BU2", f"PLAN.md section 5: this net is {a['forbidden']}")
    return out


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
        cond = _net_findings(a, reach)
        finding = cond["ground"][0] if "ground" in cond else ""
        b = a["best"]
        rule9 = a["tp_required"] and not a["dedicated_tp"]
        if a["forbidden"]:
            n_rule += 1
        what = f"{CLASS_SHORT[a['cls']]} {net}" + (": probe pad" if len(net) < 24 else "")
        corner = _access_text(a)
        notes = [f"selected as: {CLASS_WORD[a['cls']].lower()} ({a['rule']})"]
        if a["missing_parts"]:
            notes.append("no geometry yet for " + ", ".join(a["missing_parts"]))
        if a["tp_required"] and not a["dedicated_tp"] and b is not None:
            notes.append(f"the rail is probed today at {b['ref']}.{b['pad']} (the missing test point is the row {rid}_tp, PLAN.md Rule 9)")
        if a["board_differs"]:
            notes.append("what a probe touches is what the board file says (ground pads are the pads the board file puts on GND): "
                         + ("the board file puts " + ", ".join(a["board_only"]) + " on this net, which the schematic does not list there; " if a["board_only"] else "")
                         + ("the schematic lists " + ", ".join(a["schematic_only"]) + " on this net, the board file does not" if a["schematic_only"] else "")
                         + "; the board file is behind or ahead of the schematic and decides")
        if a["rf_part_pad"]:
            notes.append("the pad belongs to an RF-chain part (rf_nets.yaml parts): a caution, the net itself is not an RF net")
        if b is not None:
            notes.append(f"pad {b['w']} x {b['h']} mm; {a['pads_reachable']} pads on an outer layer for the {a['pins']} netlist pins of the net")
        fids = sorted({f for f, _ in cond.values()} | ({"BU1"} if rule9 else set()))
        r.row_of[net] = (rid, ", ".join(fids))
        r.add(rid, "BRU-01", what, "mm", None if b is None else b["ground_mm"], None if b is None else b["ground_mm"], corner, kind="rail" if a["cls"] in ("rail", "supply") else "net",
              nets=[net], limit=None if b is None else reach, lkind=REACH_KIND, finding=finding, note="; ".join(notes) or "",
              extra={"net": net, "cls": a["cls"], "rule": a["rule"], "access": b, "dedicated_tp": a["dedicated_tp"], "board_differs": a["board_differs"],
                     "missing_parts": a["missing_parts"], "forbidden": a["forbidden"], "pads_reachable": a["pads_reachable"], "pins": a["pins"],
                     "board_only": a["board_only"], "schematic_only": a["schematic_only"]})
        # companion rows: the tool that computes a status (tools/coverage.py) reads the limit of a row only, so each condition that is not the
        # ground-pad distance is a row of its own with its own limit, as the `_tp` row is (the status of the survey equals the computed one)
        comp = {"net_of": net, "companion_of": rid}
        if "passive" in cond:
            n_pass = float(a["passive_pads"])
            r.add(f"{rid}_passive", "BRU-01", f"{CLASS_SHORT[a['cls']]} {net}: passive or test pad", "pads", n_pass, n_pass,
                  f"{a['pads_reachable']} pads on an outer layer, none a passive, header or test pad" if b is not None else "no pad on an outer layer",
                  kind="net", also={"nets": [net]}, limit=1.0, ltype="min", lkind="access rule of this analysis: a net is probed at a passive, header or test pad (not at the leg of an IC, an ESD array or a connector)",
                  digits=0, finding=cond["passive"][0], ood=cond["passive"][1], method="datasheet",
                  note=f"selected as: {CLASS_WORD[a['cls']].lower()} ({a['rule']}); the probe pad and ground pad are the row {rid}", extra=comp)
        if "boarddiff" in cond:
            nd = float(len(a["board_only"]) + len(a["schematic_only"]))
            r.add(f"{rid}_boarddiff", "BRU-01", f"{CLASS_SHORT[a['cls']]} {net}: pads where board and schematic differ", "pads", nd, nd,
                  "the board file puts " + (", ".join(a["board_only"]) or "no pad") + " on this net that the schematic does not list; the schematic lists " + (", ".join(a["schematic_only"]) or "no pad") + " that the board file does not",
                  kind="net", also={"nets": [net]}, limit=0.0, ltype="max", lkind="the board file has the connectivity of the schematic for this net (a probe touches what the board file says)",
                  digits=0, finding=cond["boarddiff"][0], ood=cond["boarddiff"][1], method="datasheet",
                  note=f"selected as: {CLASS_WORD[a['cls']].lower()} ({a['rule']}); the probe pad and ground pad are the row {rid}", extra=comp)
        if "rule" in cond:
            r.add(f"{rid}_rule", "BRU-01", f"{CLASS_SHORT[a['cls']]} {net}: probe forbidden by the plan", "rule breaks", 1.0, 1.0, cond["rule"][1],
                  kind="net", also={"nets": [net]}, limit=0.0, ltype="max", lkind="PLAN.md section 5: no probe pad on the nets of the VCO tune, the loop filter and the IF",
                  digits=0, finding=cond["rule"][0], ood=cond["rule"][1], method="datasheet", note=f"selected as: {CLASS_WORD[a['cls']].lower()} ({a['rule']})", extra=comp)
        if a["tp_required"]:
            ntp = 1.0 if a["dedicated_tp"] else 0.0
            r.add(f"{rid}_tp", "BRU-01", f"Rail {net}: dedicated test point", "test points", ntp, ntp,
                  (f"the board file has no test-point footprint on this rail; it is probed at {b['ref']}.{b['pad']}" if b is not None and not a["dedicated_tp"] else "a dedicated test point is on the rail"),
                  kind="rail", also={"nets": [net]}, limit=1.0, ltype="min", lkind="PLAN.md Rule 9: every rail has a test point with a ground pad nearby", digits=0, finding="BU1" if rule9 else "",
                  ood="PLAN.md Rule 9: the board file has no dedicated test point on this rail" if rule9 else "", method="datasheet",
                  note=f"selected as: rail ({a['rule']}); the rail's probe pad and ground pad are the row {rid}", extra={"net": net, "cls": a["cls"], "tp_row": True, "dedicated_tp": a["dedicated_tp"]})
    ng = gaps["no_geometry"]
    r.add("bru01_no_geometry", "BRU-01", "Parts with no footprint in the board file (no geometry yet)", "parts", float(len(ng)), float(len(ng)),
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
        n = len(o["states"])
        share = 100.0 * (n - c["safe"]) / n if n else 0.0
        ct = o["close_together_violations"]
        r.add(f"bru02_option_{oid}", "BRU-02", f"Option ({oid}): {OPTION_SHORT[oid]}", "% not judged safe", share, share,
              f"share of the {n} powered states the option creates that sequencing did not judge safe (entering, sitting and leaving it): {c['safe']} safe, {c['unsafe']} unsafe, {c['not screened']} not screened, {c['not judged']} not judged",
              kind="interface", parts=OPTION_MEMBERS[oid], also=OPTION_ALSO[oid], limit=0.0, lkind="every powered state of a stage is judged safe by sequencing: no state may be unsafe, not screened or not judged (PLAN.md section 5, sequencing safety rule)",
              method="datasheet", digits=0, finding=OPTION_FINDING[oid], note=f"PLAN.md section 5: {o['plan_text']}. " + option_text(o), uses=["power.rail_load_current", "sequencing.safe_powered_states"],
              extra={"option": oid, "n_breaks": o["n_breaks"], "regulators_touched": o["regulators_touched"], "parts_touched": o["parts_touched"], "stages": o["stages"],
                     "states": o["states"], "counts": c, "n_states": n, "n_not_safe": o["n_not_safe"], "gaps": o["gaps"], "forbidden_by_rule": o["forbidden_by_rule"], "close_together_violations": ct})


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


def phase_text(st: dict[str, Any], sev: dict[str, str] | None = None) -> str:
    """entering / sitting / leaving verdicts of a stage, with the unsafe rows and their findings."""
    sev = sev or {}
    out = []
    for ph in ("enter", "sit", "leave"):
        v = st["seq_phases"][ph]
        rows = [x for x in st["seq_phase_rows"][ph]["rows"] if x["verdict"] == "unsafe"]
        fs = sorted({x["finding"] for x in rows if x["finding"]})
        word = {"enter": "entering", "sit": "sitting", "leave": "leaving (12 V removal)"}[ph]
        out.append(f"{word} {v}" + (f" ({', '.join(f + (', ' + sev[f] if f in sev else '') for f in fs)})" if fs and v != "safe" else ""))
    return "; ".join(out)


def stage_text(st: dict[str, Any], sev: dict[str, str] | None = None) -> str:
    tp = "; ".join(f"{t['rail']} at {_fmt_probe(t['probe'])}: {t['typ_v']:.3f} V typical, {t['min_v']:.3f} to {t['max_v']:.3f} V" for t in st["test_points"]) or "no rail"
    c = st["current"]
    ck = "; ".join(f"{k['key']} {k['hz'] / 1e6:g} MHz on {k['net']}" for k in st["clocks"]) or "none new"
    return (f"State {st['state']} ({st['name']}), reached by: {st['reached_by']}. New rails and test points: {tp}. 12 V supply {st['supply']['typ_v']:.1f} V; "
            f"current limit {c['limit_a']:.3f} A (typical {c['typ_a']:.3f} A, goal {c['goal_a']:.1f} A; {len(c['terms'])} terms summed). Clocks new in this stage: {ck}. "
            f"Sequencing verdict {st['seq_verdict']}: {phase_text(st, sev)}")


def bru03(r: Rows, stg: dict[str, Any], sev: dict[str, str] | None = None) -> None:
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
        applies = [v for v in st["seq_phases"].values() if v != "n/a"]
        share = 100.0 * sum(1 for v in applies if v != "safe") / len(applies) if applies else 0.0
        mem, rest = r.split_parts(sorted({t["source"] for t in st["test_points"]} | {st["supply"]["source"]}))
        fid = "" if safe else (STAGE_FINDING_BUILT if st["built_by_12v_alone"] else STAGE_FINDING_OTHER)
        sid = st["id"].lower()
        r.add(f"bru03_stage_{sid}", "BRU-03", f"Stage {st['id']} ({st['state']}): not judged safe by sequencing", "% not judged safe", share, share,
              f"share of entering, sitting in and leaving (12 V removal) the stage that sequencing state {st['state']} does not judge safe: {phase_text(st, sev)}",
              kind="interface", also=_also({"nets": [t["net"] for t in st["test_points"]]}, rest),
              parts=mem, limit=0.0 if st["running"] else None, lkind="sequencing safety rule: a stage is safe only if entering it, sitting in it and leaving it by a 12 V removal are each judged safe (sequencing.yaml safe_powered_states judged_from)",
              method="datasheet", digits=0, finding=fid, ood="" if safe else f"sequencing judged this stage {st['seq_verdict']}, not safe", note=stage_text(st, sev),
              info="" if st["running"] else "Information",
              uses=["sequencing.safe_powered_states"],
              extra={"stage": st["id"], "state": st["state"], "seq_verdict": st["seq_verdict"], "seq_phases": st["seq_phases"]})
        r.add(f"bru03_current_{sid}", "BRU-03", f"Stage {st['id']} ({st['state']}): 12 V current limit", "A",
              c["typ_a"], c["limit_a"], f"typ: sum of the typical inputs; worst: the bench current limit, the sum of the published maxima",
              kind="interface", also=_also({"nets": [t["net"] for t in st["test_points"]]}, [st["supply"]["source"]]),
              limit=c["goal_a"], lkind="power.yaml rail_load_current input_12v goal_a (the published 12 V input current goal)",
              method="datasheet", digits=3, note=f"{len(c['terms'])} terms summed; the limit is an upper bound of the stage (gap `stage_current`, finding {GAP_FINDING}); 12 V supply {st['supply']['typ_v']:.1f} V",
              uses=["power.rail_setpoints", "power.rail_load_current"], extra={"stage": st["id"], "state": st["state"]})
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
    r.add("bru03_signals", "BRU-03", "FPGA enable, reset and power-good signals: polarity, level", "signals", float(len(sigs)), float(len(sigs)),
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
        r.add(rid, "BRU-04", f"RF point {p['net']} ({p['chain']} {p['order']}): taps missing", "taps missing", short, short,
              "; ".join(p["why"]), kind="net", nets=[p["net"]], limit=None if n else 0.0, ltype="max", lkind=RF_TAP_KIND, finding="" if n else RF_TAP_FINDING, method="datasheet", digits=0,
              note=("access today through " + ", ".join(p["connectors"]) if n else "no u.FL or SMA footprint on this net: the tap is placed in the layout pass (the user's, Schematic Change List #1)")
              + (f"; asked for by {', '.join(p['findings'])}" if p["findings"] else ""), extra={"net": p["net"], "chain": p["chain"], "order": p["order"], "why": p["why"],
                                                                                              "connectors": p["connectors"], "findings": p["findings"]})
    ex = bench["rf_excluded"]
    r.add("bru04_rf_balanced", "BRU-04", "Balanced RF nets of LO and receive chains: no u.FL tap", "nets", float(len(ex)), float(len(ex)),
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
        fid = (RF_TAP_FINDING if m["rf"] else MEASURE_FINDING) if nw > 0 else ""
        tgt = "; ".join(f"{t['net']} ({t['how']}): {'access' if t['access'] else 'no access' if t['access'] is False else 'not screened'}, {t['detail']}" for t in m["targets"])
        r.add(rid, "BRU-04", f"Bench measurement of {m['id']} ({m['severity']}): nets without access", "nets", nw, nw,
              f"instrument: {', '.join(m['instruments'])}; access today: {m['access_today']} ({m['n_access']} of {m['n_targets']} nets)", kind="interface", nets=other, parts=mem, also=_also({"nets": rest}, prest),
              limit=0.0 if nw > 0 else None, lkind="a bench measurement asked by an open finding needs access to every net it names (spec/findings.yaml answered_by and options)", finding=fid,
              method="datasheet", digits=0,
              note=f"asks: {' '.join(m['ask'])} Targets: {tgt or 'none named'}", extra={"finding_id": m["id"], "instruments": m["instruments"], "access_today": m["access_today"],
                                                                                    "n_targets": m["n_targets"], "n_access": m["n_access"], "n_without": m["n_without"]})
        if not stated:
            # the row above has the limit of its own rule (no net without access); a measurement whose point the survey cannot screen is a row of its own
            nk = float(m["n_known"])
            r.add(f"{rid}_screened", "BRU-04", f"Bench measurement of {m['id']} ({m['severity']}): nets the survey can screen", "nets", nk, nk,
                  f"the finding names {m['n_targets']} nets the survey can read, of which {m['n_known']} it screened; access today: {m['access_today']}", kind="interface",
                  also=_also({"nets": other + rest}, m["parts"]), limit=1.0, ltype="min", lkind="a bench measurement asked by an open finding names at least one net the access survey can screen (otherwise the measurement point is not stated)",
                  digits=0, finding=RF_TAP_FINDING if m["rf"] else MEASURE_FINDING, ood="the finding names no net the survey can screen: the measurement point is not stated", method="datasheet",
                  note=f"the measurement row is {rid}; instrument: {', '.join(m['instruments'])}", extra={"companion_of": rid, "finding_id": m["id"]})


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


# ------------------------------------------------------------------------------------------------------------------ docs/bringup-procedure.md
PROCEDURE_PATH = "docs/bringup-procedure.md"
GENERATOR = "analysis/bringup/views.py (render_procedure), run by analysis/bringup/survey.py"


def _md(x: Any) -> str:
    return str(x).replace("|", "/").replace("\n", " ")


def _table(head: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(_md(c) for c in r) + " |" for r in rows]
    return out


def _pad(p: dict[str, Any] | None) -> str:
    if not p:
        return "no pad"
    g = f"{p['ground']} at {p['ground_mm']} mm" if p["ground"] else "none on the same side"
    return f"{p['ref']}.{p['pad']} ({'both sides' if p['side'] == 'F+B' else p['side']}); ground {g}"


def _clock_row(c: dict[str, Any], on: set[str] | None = None) -> list[Any]:
    lv = c["levels"] or {}
    lvl = (f"high {lv['high_v']['min']:.3f} / {lv['high_v']['typ']:.3f} / {lv['high_v']['max']:.3f} V (min / typ / max), low {lv['low_v']:.1f} V" if "high_v" in lv
           else f"{lv.get('min')} V peak to peak, minimum")
    return [c["key"], c["net"], _pad(c["probe"]), f"{c['hz'] / 1e6:g} MHz", lvl,
            (f"load rail {c['load_rail']}: {'on' if (c['load_rail_on'] if on is None else c['load_rail'] in on) else 'OFF in this stage'}" if c["load_rail"] else "n/a"),
            f"`{c['hz_field']}`, `{c['level_field']}`; supply {c['supply_rail']} ({c['supply_how']})"]


def _signal_row(g: dict[str, Any]) -> list[Any]:
    volt = f"; {g['config_voltage_v']} V (`{g['fields']['config_voltage_v']}`)" if g.get("config_voltage_v") is not None else ""
    return [g["signal"], g["net"], _pad(g["probe"]), g["polarity"], f"{g['state_during_config']}{volt}", f"`{g['fields']['polarity']}`, `{g['fields']['level']}`"]


def render_procedure(doc: dict[str, Any]) -> str:
    """`docs/bringup-procedure.md` from the survey document (stages, bench, isolation, counts); every number from a hand-over field, the netlist or the board file."""
    stg, bench, iso, cnt = doc["stages"], doc["bench"], doc["isolation"], doc["counts"]
    L: list[str] = []
    L += [f"<!-- GENERATED, DO NOT EDIT. Generator: {GENERATOR}. Regenerate: ./run uv run python tools/analyze.py bringup -->", "",
          "# First power-up procedure of the 2-RX board (generated)", "",
          f"Generated, do not edit. Generator: `{GENERATOR}`; regenerate with `./run uv run python tools/analyze.py bringup`; `analyze.py --check bringup` fails when this file drifts.", "",
          "Every number below is read from a named field of the `power`, `sequencing`, `clocks` or `digital_io` hand-over (the field path is written next to it), from the netlist or from the board file "
          "`kicad/fmcw3.kicad_pcb`. A value no hand-over publishes is a gap (section 2), not a number computed here. Reference designators are those of the board today; the procedure with final "
          "designators is the layout pass (Step 6). The three isolation options are stated side by side and none is recommended: the choice is the user's (`PLAN.md` section 7).", ""]
    sev = doc["finding_severities"]
    ph = doc["handover_placeholders"]
    fw = lambda f: f"{f} ({sev[f]})" if f in sev else f
    ph_on = [n for n in ("power", "sequencing", "clocks", "digital_io") if ph.get(n)]
    ph_off = [n for n in ("power", "sequencing", "clocks", "digital_io") if not ph.get(n)]
    L += [f"> **Placeholder hand-overs.** The `{'` and `'.join(ph_on)}` hand-over(s) are published as placeholders (`placeholder: true` in "
          f"`analysis/_shared/handover/<domain>.yaml`): every sequencing verdict, clock frequency and probe level below is provisional until that domain publishes for real, "
          f"and so is every stage verdict that reads it. Not placeholders: `{'`, `'.join(ph_off)}`." if ph_on else "> No consumed hand-over is a placeholder.", ""]
    # 1 stages
    L += ["## 1. Stages", "",
          f"Stage rule (`sequencing.yaml safe_powered_states`): {stg['ladder_rule']}. Each stage's powered state is the sequencing state named. A stage is safe only if **entering it** (regulator start), "
          "**sitting in it** (settled) and **leaving it by a 12 V removal** (turning the bench supply off) are each judged `safe` in `judged_from` of that state; `n/a` is no condition. "
          "`not screened`, `unsafe` and `not judged` each carry a finding. The stage S0 has no bench supply connected, so it has no entry and no removal.", ""]
    rows = []
    for s in stg["stages"]:
        pv = s["seq_phases"]
        rows.append([s["id"], s["state"], ", ".join(s["new_rails"]) or "none (nothing connected)", f"{s['current']['limit_a']:.3f}", f"{s['current']['typ_a']:.3f}",
                     pv["enter"], pv["sit"], pv["leave"], s["seq_verdict"], ", ".join(s["reachable_by_options"]) or "none",
                     "" if s["seq_verdict"] == "safe" else (STAGE_FINDING_BUILT if s["built_by_12v_alone"] else STAGE_FINDING_OTHER)])
    L += _table(["Stage", "Sequencing state", "Rails new in the stage", "12 V current limit (A)", "Typical 12 V current (A)", "Entering", "Sitting", "Leaving (12 V off)", "Stage verdict",
                 "Reached by isolation option(s) as written", "Finding"], rows)
    L += ["", "Current limit rule: " + stg["stages"][1]["current"]["rule"] + f". The limit stays under the published 12 V input current goal ({stg['stages'][-1]['current']['goal_a']:.1f} A, "
          f"`{stg['stages'][-1]['current']['goal_field']}`). The last stage's sum equals the board total of `power.rail_load_current.value.input_12v` (`max_a_at_11v4`, `typ_a_at_12v`).", ""]
    # stop rule
    last = stg["stages"][-1]
    done = next((g for st in stg["stages"] for g in st["signals"] if g["signal"].upper().startswith("DONE")), {"signal": "DONE", "u30_pin": "?", "net": "?"})
    L += ["### Stop rule (for every stage)", "",
          "Stop, and do not go on to the next stage, when any of these holds. Every value is a hand-over field; nothing is added here.", "",
          "1. **A rail is outside its window.** Each rail's window is `power.rail_setpoints.value.<rail>.cases.ambient.{min_v, max_v}` (tables of each stage below); its `rated_bound` window is the outer limit.",
          f"2. **The bench supply is at its current limit.** The limit of each stage is in the table above (`power.rail_load_current.value.loads[].max_a` and `regulator_inputs[].max_a` summed; an upper bound, gap `stage_current`, {fw(GAP_FINDING)}).",
          (f"3. **DONE has not risen in time.** From the stage in which every FPGA rail is on, DONE ({done['signal']}, U30 pin {done['u30_pin']}, net {done['net']}; see the signal table) must have gone high within "
           f"{stg['config_time']['worst_s']:g} s (`{stg['config_time']['worst_field']}`; typical {stg['config_time']['typ_s']:g} s, `{stg['config_time']['typ_field']}`). "
           "`digital_io` publishes the configuration time of the flash image, not the event that starts it; the start is not published."
           if stg.get("config_time") else "3. **DONE has not risen:** `digital_io` publishes no configuration time, so no time is stated here (not published)."),
          "", "Turning the supply off: a stage whose leaving verdict is not `safe` is judged so by sequencing for a 12 V removal; the finding ids are in the stage's section. "
          "No hand-over says how to power down safely from such a stage, so this procedure gives none (not published).", ""]
    for s in stg["stages"]:
        pr = s["seq_phase_rows"]
        L += [f"### Stage {s['id']}: {s['name']} (sequencing state `{s['state']}`)", "",
              f"- **How it is reached** (`{s['reached_field']}`): {s['reached_by']}. " +
              ("No supply and no cable are connected: nothing to reach." if not s["running"] else
               f"Isolation option(s) {', '.join(s['reachable_by_options'])} create exactly this rail set as written (section 4)." if s["reachable_by_options"] else
               f"No isolation option of `PLAN.md` section 5 creates this rail set as written, so it is the bench-supply route of the hand-over: the bench supply on the rails {', '.join(r for r in s['rails_on'] if r != '12V') or 'none'} "
               f"(rails of the group(s) {', '.join(g for g, rs in stg['groups'].items() if set(rs) & set(s['rails_on']))}, `{stg['groups_field']}`) with the other regulators absent or unfitted"
               + " (a change to the board that is the user's decision, finding BU7)."),
              f"- Rails on (`{s['rails_field']}`): {', '.join(s['rails_on']) or 'none'}. " + (f"Rails that must stay off (`sequencing.safe_powered_states.value.states.{s['state']}.rails_off`): {', '.join(s['rails_off'])}; no hand-over gives a level for them (gap `off_rail_level`)." if s["rails_off"] else "No rail is off."),
              f"- Bench supply: {s['supply']['typ_v']:.1f} V (`{s['supply']['field']}`), current limit {s['current']['limit_a']:.3f} A, typical {s['current']['typ_a']:.3f} A.",
              f"- Sequencing verdict (`{s['verdict_field']}` and `judged_from`): entering **{s['seq_phases']['enter']}**, sitting **{s['seq_phases']['sit']}**, leaving **{s['seq_phases']['leave']}**; stage **{s['seq_verdict']}**. {s['seq_why']}"]
        for phn, word in (("enter", "Entering"), ("leave", "Turning the supply off from")):
            bad = [x for x in pr[phn]["rows"] if x["verdict"] == "unsafe"]
            if s["seq_phases"][phn] in ("unsafe", "not screened") and s["running"]:
                fs = sorted({x["finding"] for x in bad if x["finding"]})
                L.append(f"  - {word} this stage is judged {s['seq_phases'][phn]} in sequencing" + (f" ({', '.join(fw(f) for f in fs)}; rows {', '.join(x['row'] for x in bad)})" if bad else
                                                                                                    f" (rows {', '.join(x['row'] for x in pr[phn]['rows'] if x['verdict'] == 'not screened') or 'none named'}: no rating on file)") + ".")
        if s["running"] and s["removal_checks"]:
            L.append("  - Removal-side cross-rail rows of sequencing for this stage's pins (`cross_rail_compliance`, outside the limit): " +
                     ", ".join(f"{x['row']} ({fw(x['finding'])})" for x in s["removal_checks"]) + ".")
        if s["built_by_12v_alone"]:
            ramp = [f"{st['seq_key']}: {st['seq_verdict']}" for st in iso["options"]["c"]["states"]]
            L.append(f"- As built, 12 V alone reaches this state through the states sequencing marks `built_by_12v_alone` ({'; '.join(ramp)}; finding {STAGE_FINDING_BUILT}).")
        if s["seq_verdict"] != "safe":
            L.append(f"- Flagged: finding {STAGE_FINDING_BUILT if s['built_by_12v_alone'] else STAGE_FINDING_OTHER} (a stage sequencing did not judge safe in every phase).")
        L.append("")
        if s["test_points"]:
            L += ["New rails to read at this stage (every rail is read again in the full-power checklist below):", ""]
            L += _table(["Rail", "Net", "Probe pad and ground pad (board file)", "Typical (V)", "Window, ambient (V)", "Window, rated bound (V)", "Fields (power.yaml)", "Access finding"],
                        [[t["rail"], t["net"], _pad(t["probe"]), f"{t['typ_v']:.3f}", f"{t['min_v']:.3f} to {t['max_v']:.3f}", f"{t['rb_min_v']:.3f} to {t['rb_max_v']:.3f}",
                          f"`{t['fields']['typ'].rsplit('.cases.', 1)[0]}.cases.{{typ.nom_v, ambient.min_v, ambient.max_v, rated_bound.min_v, rated_bound.max_v}}`",
                          (t["probe"] or {}).get("finding", "") or ""] for t in s["test_points"]])
            L.append("")
        if s["current"]["terms"]:
            L += _table(["Term of the 12 V current", "Typical (A)", "Maximum (A)", "Fields (power.yaml)"],
                        [[t["what"], f"{t['typ_a']:.6f}", f"{t['max_a']:.6f}", f"`{t['typ_field']}`, `{t['max_field']}`"] for t in s["current"]["terms"]])
            L.append("")
        if s["clocks"]:
            L += ["Clocks that start in this stage:", ""]
            L += _table(["Clock", "Net", "Probe pad", "Frequency", "Level at the load", "Load rail", "Fields and supply"], [_clock_row(c) for c in s["clocks"]])
            L.append("")
        if s["signals"]:
            L += ["Enable, reset, power-good and configuration signals of the FPGA, level while it is unconfigured (`digital_io.enable_reset_pg_polarity`):", ""]
            L += _table(["Signal", "Net", "Probe pad", "Polarity", "Level during configuration", "Fields"], [_signal_row(g) for g in s["signals"]])
            L.append("")
    # full-power checklist
    allrails = [t for st in stg["stages"] for t in st["test_points"]]
    allclk = [c for st in stg["stages"] for c in st["clocks"]]
    allsig = next((st["signals"] for st in stg["stages"] if st["signals"]), [])
    L += [f"### Checklist at full power (stage {last['id']}, sequencing state `{last['state']}`)", "",
          f"Every test point of the procedure, read once the last stage is reached: {len(allrails)} rails, {len(allclk)} clocks and {len(allsig)} enable, reset, power-good and configuration signals. "
          "Stop by the rule above on any rail outside its ambient window.", ""]
    L += _table(["Rail", "Net", "Probe pad and ground pad (board file)", "Typical (V)", "Window, ambient (V)", "Window, rated bound (V)", "Access finding"],
                [[t["rail"], t["net"], _pad(t["probe"]), f"{t['typ_v']:.3f}", f"{t['min_v']:.3f} to {t['max_v']:.3f}", f"{t['rb_min_v']:.3f} to {t['rb_max_v']:.3f}", (t["probe"] or {}).get("finding", "") or ""] for t in allrails])
    L += ["", "Clocks:", ""]
    L += _table(["Clock", "Net", "Probe pad", "Frequency", "Level at the load", "Load rail", "Fields and supply"], [_clock_row(c, set(last["rails_on"])) for c in allclk])
    L += ["", "Configuration and control signals (`digital_io` publishes the level while the FPGA is unconfigured; the level after configuration is the design's and is not published there):", ""]
    L += _table(["Signal", "Net", "Probe pad", "Polarity", "Level during configuration", "Fields"], [_signal_row(g) for g in allsig])
    L.append("")
    # 2 gaps
    L += ["## 2. Values the procedure needs that no hand-over publishes (finding BU8)", ""]
    L += [f"- **{g['what']}**: {g['why']}." for g in stg["gaps"]]
    L += ["", "Not staged: " + "; ".join(f"{n['what']}: {n['why']}" for n in stg["not_staged"]) + ".", ""]
    # 3 test point access
    L += ["## 3. Test point access (BRU-01, findings BU1 to BU3)", "",
          f"Selected from the live netlist: {cnt['nets_covered']} nets (by class {', '.join(f'{k} {v}' for k, v in sorted(cnt['by_class'].items()))}); {cnt['nets_excluded']} excluded with a reason in `analysis/bringup/coverage.yaml`. "
          f"Rails: {cnt['rails']}, of which {cnt['rails_without_dedicated_tp']} have no dedicated test point (`PLAN.md` Rule 9: out of range, BU1). "
          f"Dedicated test points in the board file: {cnt['dedicated_test_points_in_board']}. Nets reached only at an IC pad: {cnt['nets_ic_pad_only']}. Nets whose nearest ground pad is beyond the {cnt['reach_mm']} mm screening distance "
          f"(this analysis's criterion, not a rule of `PLAN.md`): {cnt['nets_ground_beyond_reach']}. Nets the board file joins differently from the schematic: {cnt['nets_board_differs']}. Parts with no footprint yet: {cnt['parts_no_geometry']}. "
          f"Pads on an RF trace, the VCO tune line, the PLL loop filter or an IF input: {cnt['rule_breaking_pads']}.", ""]
    tp: dict[str, list[str]] = {}
    for r in doc["rows"].values():
        if r.get("tp_row") or r.get("net_of"):
            tp.setdefault(r.get("net") or r["net_of"], []).append(r["finding"])
    ar = [[r["net"], r["cls"], _pad(r["access"]), ", ".join(sorted({x for x in [r["finding"], *tp.get(r["net"], [])] if x}))] for rid, r in sorted(doc["rows"].items())
          if rid.startswith("bru01_") and "net" in r and not r.get("tp_row")]
    L += ["The probe pad is a pad the board file puts on the net, and its ground pad is the nearest pad the board file puts on GND; where the board file differs from the schematic (finding BU3) the board file decides what a probe touches.", ""]
    L += _table(["Net", "Class", "Probe pad (board file)", "Finding"], ar)
    L.append("")
    # 4 options
    L += ["## 4. The three rail-isolation options (BRU-02), none recommended", "",
          "Stated with the same fields for each option (`PLAN.md` section 5). Powered states are matched to the sequencing states by the set of powered rails; only `safe` is safe. "
          "The choice of option, the break positions and the element ratings are the user's.", ""]
    for oid in ("a", "b", "c"):
        o = iso["options"][oid]
        L += [f"### Option ({oid}): {o['plan_text']}", "", f"- Breaks: {o['n_breaks']}."]
        for b in o["breaks"]:
            L.append(f"  - {b['id']} on {b['net']}: regulator {b['regulator']}; sense point {b['sense_point']}; element {b['element']}; rail {b['rail_typ_a']:.3f} A typical and {b['rail_max_a']:.3f} A maximum "
                     f"(`power.rail_load_current.value.rails`), of which the FPGA {b['fpga_typ_a']:.3f} and {b['fpga_max_a']:.3f} A (`power.rail_load_current.value.loads`); {len(b['fpga_pins'])} FPGA pins, "
                     f"{len(b['supervisors'])} supervisor sense pins, {len(b['other_loads'])} other pins and {b['decoupling_caps_on_net']} capacitors on the net; {b['which_side_each_part_sits']}.")
        L += [f"- Regulators touched: {', '.join(o['regulators_touched']) or 'none'}.", f"- Parts on the nets of the breaks: {len(o['parts_touched'])} ({', '.join(o['parts_touched']) or 'none'}).",
              f"- Stages it allows: {'; '.join(o['stages'])}.", f"- Powered states it creates ({len(o['states'])}), matched to `sequencing.safe_powered_states`:"]
        for st in o["states"]:
            k = st["seq_key"]
            v = (f"sequencing state {k}: {st['seq_verdict']}" if k else f"{st['seq_verdict']} (nearest {st['seq_nearest']}: {st['seq_nearest_verdict']}; {st['seq_why']})")
            L.append(f"  - {st['id']} {st['label']}: rails on {', '.join(st['rails_on'])}; {v}.")
        L.append("- Judged by sequencing: " + ", ".join(f"{n} {v}" for v, n in o["counts"].items()) + f"; finding {OPTION_FINDING[oid]}.")
        L.append("- Not allowed: " + ("; ".join(f"{f['label']} ({f['combinations']} combinations): {f['reason']}" for f in o["forbidden_by_rule"]) or "nothing is ruled out by `PLAN.md` for this option") + ".")
        L.append("- Not in any hand-over or the netlist: " + "; ".join(o["gaps"]) + ".")
        if o.get("note"):
            L.append(f"- Note: {o['note']}.")
        L.append("")
    # 5 bench
    c = bench["counts"]
    L += ["## 5. RF access and bench measurements (BRU-04, findings BU9 and BU10)", "",
          f"RF access is by u.FL taps only (`PLAN.md` section 5). The board file has {len(c['connector_footprints'])} connector footprints ({', '.join(c['connector_footprints'])}) and no u.FL footprint: "
          f"{c['rf_points_with_access']} of {c['rf_points']} reading points have a connector on the net today and {c['rf_points_without_access']} have none.", ""]
    L += _table(["Chain", "Position", "Net", "Why a reading is needed", "Connector today", "Asked for by"],
                [[p["chain"], p["order"], p["net"], "; ".join(p["why"]), ", ".join(p["connectors"]) or "none", ", ".join(p["findings"])] for p in bench["rf_points"]])
    L += ["", f"{len(bench['rf_excluded'])} balanced nets cannot take a tap and are read at the single-ended net before the balun: " + ", ".join(e["net"] for e in bench["rf_excluded"]) + ".", "",
          f"Bench measurements asked for by open findings (`spec/findings.yaml` `answered_by` and `options`): {c['measurements']}; {c['with_access']} with access to every net they name today, "
          f"{c['without_access']} with at least one net without access, {c['not_stated']} naming no net the survey can screen.", ""]
    L += _table(["Finding", "Severity", "Instrument", "Access today", "Nets named", "Without access"],
                [[m["id"], m["severity"], ", ".join(m["instruments"]), m["access_today"], ", ".join(t["net"] for t in m["targets"]) or "none named",
                  ", ".join(t["net"] for t in m["targets"] if t["access"] is False) or ""] for m in bench["measurements"]])
    L += ["", "## 6. verify_on_bringup", "", "(empty: the checklist and the finding dispositions are filled by Step 5 of the plan, not by this analysis.)", ""]
    return "\n".join(L)
