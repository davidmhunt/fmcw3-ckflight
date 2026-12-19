"""Coverage rows for `analysis/if_adc/` (`brd-05`: IFA-01 to IFA-09).

Every number comes from a model's own output (`models/*.py`); nothing is typed here except limits that no model owns, each with its sheet
page or requirement in `limit_kind`. `META` is the human-facing text of each row; `coverage_yaml()` writes `coverage.yaml` from it
(`survey.py --coverage`) and a test keeps the committed file equal to it.

A row is flagged (`needs_depth`) when its margin is under 3 dB (dB units) or 10 % of the limit (other units), when it is out of range,
or when no model backs it; a flagged row carries a finding from `spec/findings.yaml`.
"""
from __future__ import annotations

import re
from typing import Any

from analysis.if_adc import inputs as IN


def _r(x, n: int = 9):
    return None if x is None else float(f"{float(x):.{n}g}")


def _judge(unit: str, margin: float, limit: float, role: str, ltype: str):
    db = unit.startswith("dB")
    rel = None if db or not limit else 100.0 * margin / abs(limit)
    if role == "reference":
        if ltype == "min":
            return ("Below reference minimum" if margin < 0 else "Above reference minimum"), margin < 0, rel
        return ("Above reference floor" if margin < 0 else "Below reference floor"), margin < 0, rel
    if margin < 0:
        return "Gap", True, rel
    tight = margin < 3.0 if db else (rel is not None and rel < 10.0)
    return ("Marginal" if tight else "Meets"), tight, rel


class Rows:
    """Collects the survey rows and the coverage META of one build."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.meta: list[dict[str, Any]] = []
        self.claimed: set[str] = set()

    def add(self, rid, ev, what, unit, typ, worst, corner, *, parts=(), nets=(), also=None, limit=None, ltype="max", kind="", role="limit", finding="",
            digits=2, method="calculated", reason="", ood="", info="", note="", uses=()):
        worst = typ if worst is None else worst
        dup = [x for x in parts if x in self.claimed]            # a part is the primary subject of one row; later rows name it under `also`
        parts = [x for x in parts if x not in self.claimed]
        self.claimed.update(parts)
        if dup:
            also = {**(also or {}), "parts": sorted(set((also or {}).get("parts", [])) | set(dup))}
        row = {"id": rid, "typ": _r(typ), "worst": _r(worst), "corner": corner, "unit": unit, "limit": _r(limit), "limit_type": ltype if limit is not None else "",
               "limit_role": role, "limit_kind": kind, "margin": None, "status": info or "Information", "needs_depth": False, "finding": finding, "note": note,
               "out_of_range": ood, "reason": reason, "method": method, "uses_handover": list(uses)}
        if limit is not None and typ is not None:
            margin = (float(worst) - float(limit)) if ltype == "min" else (float(limit) - float(worst))
            status, flagged, _ = _judge(unit, margin, float(limit), role, ltype)
            row.update(margin=_r(margin), status=status, needs_depth=flagged or bool(ood))
        elif ood:
            row["needs_depth"] = True
        if (row["needs_depth"] or method == "not evaluated") and not finding:
            raise ValueError(f"{rid}: flagged with no finding")
        self.rows[rid] = row
        self.meta.append({"id": rid, "answers": ev, "what": what, "parts": list(parts), "nets": list(nets), "also": also or {}, "unit": unit, "digits": digits,
                          "limit_type": ltype if limit is not None else "", "limit_role": role, "limit_kind": kind, "finding": finding, "method": method,
                          "info": info, "out_of_range": ood, "reason": reason, "has_result": typ is not None})


def build_summary(rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {"total_rows": len(rows), "flagged_rows": sum(1 for r in rows.values() if r["needs_depth"]),
            "by_status": {s: sum(1 for r in rows.values() if r["status"] == s) for s in sorted({r["status"] for r in rows.values()})}}


def build_rows(a: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """The rows of every model present in `a` (a model that is not built yet adds none)."""
    R = Rows()
    if "if_network" in a:
        _if_network(R, a["if_network"])
    return R.rows, R.meta


def _if_network(R: Rows, n: dict[str, Any]) -> None:
    """IFA-01: the gain, corners and flatness of each channel's IF network and U45, typical and over the tolerance corners."""
    from analysis.if_adc.models import if_network as N
    lim = IN.limit("if_flatness_db")
    kind = "REQ-02 spec/limits.yaml if_flatness_db (+-1 dB, 2 dB peak to peak); the sheet's 20 kHz to 2 MHz band, the goal band reaches 3 MHz"
    for ch, c in n["channels"].items():
        circ = N.CHANNELS[ch]
        ex = c["extremes"]
        lc = ch.lower()
        parts = sorted({r for refs in circ["parts"].values() for r in refs} | {"U45"})
        nets = list(circ["mixer"]) + list(circ["adc"])
        corner_note = f"{c['n_combinations']} corners: " + "; ".join(f"{j['names'][0]} = {j['corner']}" for j in c["jobs"][1:2])
        sp = c.get("spice_typ")
        base = (f"Nodal model against LTspice (LT6231 subcircuit): LTspice typical {sp['span_2m_db'] / 2:.2f} dB flatness, "
                f"{sp['g_2m']:.2f} dB at 2 MHz; the nodal model's single-pole U45 is {c['typ']['g_2m'] - sp['g_2m']:+.2f} dB from it at 2 MHz. " if sp else
                "LTspice run not cached; the nodal model stands alone. ")
        ood = ("U45 local temperature 114.8 C in the still case against its rating of 85 C (69.2 C vented); op-amp values are 25 C sheet values and the passives drift "
               "under 0.1 dB over that span (C0G 30 ppm/C, resistors 100 ppm/C)")
        what_net = f"{ch}: IF network (pull-ups, 2.2 uH inductors, 2.2 nF, 10 nF coupling) and U45 gain stage, mixer IF pins to the converter pins"
        R.add(f"ifa01_{lc}_flat_2m", "IFA-01", f"{what_net}: flatness (half the spread of the gain, dB) over 20 kHz to 2 MHz", "dB",
              c["typ"]["span_2m_db"] / 2, ex["span_2m_db"]["max"][0] / 2, N.describe(ex["span_2m_db"]["max"][1]), parts=parts, nets=nets, limit=lim, ltype="max", kind=kind,
              finding="N3", ood=ood, method="simulated", digits=2, uses=["thermal"],
              note=base + "Mixer output resistance has no sheet value at the IF (240 ohm differential at 200 MHz only): swept 120 ohm to open. Corner: " + corner_note)
        R.add(f"ifa01_{lc}_flat_3m", "IFA-01", f"{ch}: flatness over 20 kHz to the goal band edge of 3 MHz", "dB", c["typ"]["span_3m_db"] / 2, ex["span_3m_db"]["max"][0] / 2,
              N.describe(ex["span_3m_db"]["max"][1]), limit=lim, ltype="max", kind=kind, finding="N3", method="simulated", digits=2)
        for k, f, nm in (("g_100k", "100 kHz", "100 kHz"), ("g_1m", "1 MHz", "1 MHz"), ("g_2m", "2 MHz", "2 MHz"), ("g_3m", "3 MHz", "3 MHz")):
            R.add(f"ifa01_{lc}_gain_{k[2:]}", "IFA-01", f"{ch}: IF gain at {nm}, converter-pin differential voltage over the voltage into the mixer's 200 ohm sheet load", "dB",
                  c["typ"][k], ex[k]["min"][0], N.describe(ex[k]["min"][1]), method="simulated", info="Information", digits=1,
                  note=f"Highest over the corners {ex[k]['max'][0]:.1f} dB; the worst column is the lowest gain.")
        R.add(f"ifa01_{lc}_corner_lo", "IFA-01", f"{ch}: lower -3 dB corner (AC coupling, 1 kohm with 10 nF)", "kHz", c["typ"]["f_lo_hz"] / 1e3, ex["f_lo_hz"]["max"][0] / 1e3,
              N.describe(ex["f_lo_hz"]["max"][1]), method="simulated", info="Information", digits=1, note="Worst is the highest corner; the band starts at 20 kHz.")
        R.add(f"ifa01_{lc}_corner_hi", "IFA-01", f"{ch}: upper -3 dB corner (alias inductors and capacitors with U45's feedback pole)", "kHz", c["typ"]["f_hi_hz"] / 1e3,
              ex["f_hi_hz"]["min"][0] / 1e3, N.describe(ex["f_hi_hz"]["min"][1]), method="simulated", info="Information", digits=0, note="Worst is the lowest corner; REQ-02 asks 2 MHz.")


def coverage_yaml(meta: list[dict], parts_all: list[str], nets_all: list[str], excluded: dict, mode: str = "draft") -> str:
    """The text of `coverage.yaml`: the subject, the exclusions and one row per META entry."""
    used_p = {p for m in meta for p in m["parts"]}
    used_n = {n for m in meta for n in m["nets"]}

    def q(s):
        return '"' + str(s).replace("\\", "\\\\").replace('"', "'") + '"'
    L = ["# Netlist-driven coverage of the if_adc domain (brd-05): IFA-01 to IFA-09.",
         "# Generated by `survey.py --coverage` from views.py META; a test keeps the two equal. Numbers come from sim/survey.json.",
         f"survey: {mode}", "kicad: kicad", "subject:", '  title: "The IF path of the 2-RX board, from the mixer U29 IF pins through the network and the amplifier U45 to the converter U8 and its supply and straps"',
         "  parts:", f"    - {{ref: {q('(' + '|'.join(sorted(parts_all)) + ')')}}}", "  nets:"]
    for n in nets_all:
        L.append(f"    - {{net: {q(re.escape(n))}}}")
    ex_p = sorted(set(parts_all) - used_p)
    ex_n = sorted(set(nets_all) - used_n)
    L.append("excluded:")
    if ex_p:
        L += [f"  - parts: [{{ref: {q('(' + '|'.join(ex_p) + ')')}}}]", f"    reason: {q(excluded['parts'])}"]
    if ex_n:
        L += [f"  - nets: [{{net: {q('(' + '|'.join(re.escape(n) for n in ex_n) + ')')}}}]", f"    reason: {q(excluded['nets'])}"]
    L.append("rows:")
    for m in meta:
        i = m["id"]
        L += [f"  - id: {i}", f"    answers: [{m['answers']}]", f"    what: {q(m['what'])}", "    kind: " + ("interface" if m["nets"] else "part"),
              *([f"    parts: [{', '.join(m['parts'])}]"] if m["parts"] else []), *([f"    nets: [{', '.join(q(n) for n in m['nets'])}]"] if m["nets"] else [])]
        if m["also"]:
            L.append("    also: {" + ", ".join(f"{k}: [{', '.join(q(x) if k == 'nets' else x for x in v)}]" for k, v in m["also"].items()) + "}")
        L += [f"    method: {m['method']}", "    evaluation: survey.py"]
        if m["method"] == "not evaluated":
            L += [f"    reason: {q(m['reason'])}"]
        else:
            L += ["    result:", f"      typ: {{data: sim/survey.json#rows.{i}.typ}}", f"      worst: {{data: sim/survey.json#rows.{i}.worst}}", f"      corner: {{data: sim/survey.json#rows.{i}.corner}}"]
        if m["limit_type"]:
            role = f", role: {m['limit_role']}" if m["limit_role"] != "limit" else ""
            L.append(f"    limit: {{data: sim/survey.json#rows.{i}.limit, type: {m['limit_type']}{role}, kind: {q(m['limit_kind'])}}}")
        elif m["info"]:
            L.append(f"    status: {m['info']}")
        L.append(f"    unit: {q(m['unit'])}")
        L.append(f"    digits: {m['digits']}")
        if m["finding"]:
            L.append(f"    finding: {m['finding']}")
        if m["out_of_range"]:
            L.append(f"    out_of_range: {q(m['out_of_range'])}")
    return "\n".join(L) + "\n"
