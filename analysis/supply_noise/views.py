"""Coverage rows for `analysis/supply_noise/` (`brd-06`: SNS-01 to SNS-08).

Every number comes from a model's own output (`models/*.py`); nothing is typed here except limits that no model owns, each with its sheet page or
requirement in `limit_kind`. `META` is the human-facing text of each row; `coverage_yaml()` writes `coverage.yaml` from it (`survey.py --coverage`) and a test
keeps the committed file equal to it.

A row is flagged (`needs_depth`) when its margin is under 3 dB (dB units) or 10 % of the limit (other units), when it is out of range, or when no model backs
it; a flagged row carries a finding from `spec/findings.yaml`.
"""
from __future__ import annotations

import re
from typing import Any

from analysis.supply_noise import inputs as IN


def _r(x, n: int = 9):
    return None if x is None else float(f"{float(x):.{n}g}")


def _judge(unit: str, margin: float, limit: float, role: str, ltype: str):
    """`limit` is the value the margin is a share of: the limit itself, or the width of a band."""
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
        self.claimed: set = set()

    def add(self, rid, ev, what, unit, typ, worst, corner, *, parts=(), nets=(), also=None, limit=None, ltype="max", kind="", role="limit", finding="",
            digits=2, method="calculated", reason="", ood="", info="", note="", uses=(), placeholder=False, answers=None):
        worst = typ if worst is None else worst
        dup = [x for x in parts if x in self.claimed]            # a part or net is the primary subject of one row; later rows name it under `also`
        parts = [x for x in parts if x not in self.claimed]
        self.claimed.update(parts)
        dupn = [x for x in nets if ("net", x) in self.claimed]
        nets = [x for x in nets if ("net", x) not in self.claimed]
        self.claimed.update(("net", x) for x in nets)
        if dup:
            also = {**(also or {}), "parts": sorted(set((also or {}).get("parts", [])) | set(dup))}
        if dupn:
            also = {**(also or {}), "nets": sorted(set((also or {}).get("nets", [])) | set(dupn))}
        if not parts and not nets and not also:
            also = {"parts": ["U10"]}
        lim_hi = None
        if ltype == "band":
            limit, lim_hi = limit
        row = {"id": rid, "typ": _r(typ), "worst": _r(worst), "corner": corner, "unit": unit, "limit": _r(limit), "limit_hi": _r(lim_hi), "limit_type": ltype if limit is not None else "",
               "limit_role": role, "limit_kind": kind, "margin": None, "status": info or "Information", "needs_depth": False, "finding": finding, "note": note,
               "out_of_range": ood, "reason": reason, "method": method, "uses_handover": list(uses), "placeholder": placeholder}
        if limit is not None and typ is not None:
            if ltype == "band":
                margin = min(float(worst) - float(limit), float(lim_hi) - float(worst))
            else:
                margin = (float(worst) - float(limit)) if ltype == "min" else (float(limit) - float(worst))
            status, flagged, _ = _judge(unit, margin, float(lim_hi) - float(limit) if ltype == "band" else float(limit), role, ltype)
            row.update(margin=_r(margin), status=status, needs_depth=flagged or bool(ood))
        elif ood:
            row["needs_depth"] = True
        if (row["needs_depth"] or method == "not evaluated") and not finding:
            raise ValueError(f"{rid}: flagged with no finding")
        self.rows[rid] = row
        self.meta.append({"id": rid, "answers": answers or ev, "what": what, "parts": list(parts), "nets": list(nets), "also": also or {}, "unit": unit, "digits": digits,
                          "limit_type": ltype if limit is not None else "", "limit_role": role, "limit_kind": kind, "finding": finding, "method": method,
                          "info": info, "out_of_range": ood, "reason": reason, "has_result": typ is not None})


def build_summary(rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {"total_rows": len(rows), "flagged_rows": sum(1 for r in rows.values() if r["needs_depth"]),
            "by_status": {s: sum(1 for r in rows.values() if r["status"] == s) for s in sorted({r["status"] for r in rows.values()})}}


def build_rows(a: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """The rows of every analysis present in `a` (an analysis that is not built yet adds none)."""
    R = Rows()
    if "pins" in a:
        _pins(R, a["pins"])
    return R.rows, R.meta


# ----------------------------------------------------------------------------------------------------------------------- SNS-01, step 1
def _pins(R: Rows, p: dict[str, Any]) -> None:
    """SNS-01: the decoupling each sensitive supply pin group has on its own net (derated for the DC bias of its rail), the series path to the regulator, and what the
    netlist has there. The ripple at each pin is the row of the same pin after step 3; these rows are the inventory the ripple rows rest on."""
    for g in p["groups"]:
        c = g["cap_uf"]
        series = " and ".join(g["series"]) if g["series"] else "no series element"
        pins = ", ".join(g["pins"])
        what = (f"{g['label']}: supply pin{'s' if len(g['pins']) > 1 else ''} {pins} on {g['net']}, from the {g['rail']} regulator through {series}; capacitors on that net "
                f"({', '.join(r['ref'] + ' ' + r['value'] for r in g['caps_own'])}) derated for the DC bias of the rail")
        R.add(g["row"], "SNS-01", what, "uF", c["typ"], c["min"], g["corner"], parts=sorted({g["part"], *g["series"], *[r["ref"] for r in g["caps_own"]]}), nets=[g["net"]],
              info="Information", method="calculated", digits=3, uses=["power"], note=g["note"])


# ----------------------------------------------------------------------------------------------------------------------- coverage.yaml
EXCLUDED: dict = {"parts": "Every part of the subject is the primary subject of a row.", "nets": []}


def coverage_yaml(meta: list[dict], parts_all: list[str], nets_all: list[str], excluded: dict, mode: str = "draft") -> str:
    """The text of `coverage.yaml`: the subject, the exclusions and one row per META entry."""
    used_p = {p for m in meta for p in m["parts"]}
    used_n = {n for m in meta for n in m["nets"]}

    def q(s):
        return '"' + str(s).replace("\\", "\\\\").replace('"', "'") + '"'
    L = ["# Netlist-driven coverage of the supply_noise domain (brd-06): SNS-01 to SNS-08.",
         "# Generated by `survey.py --coverage` from views.py META; a test keeps the two equal. Numbers come from sim/survey.json.",
         f"survey: {mode}", "kicad: kicad", "subject:", '  title: "The supply tree of the 2-RX board: the bucks and regulators, the 12 V input, the beads and decoupling, and every sensitive supply pin"',
         "  parts:", f"    - {{ref: {q('(' + '|'.join(sorted(parts_all)) + ')')}}}", "  nets:"]
    for n in nets_all:
        L.append(f"    - {{net: {q(re.escape(n))}}}")
    ex_p = sorted(set(parts_all) - used_p)
    ex_n = sorted(set(nets_all) - used_n)
    L.append("excluded:")
    if ex_p and mode != "draft":
        L += [f"  - parts: [{{ref: {q('(' + '|'.join(ex_p) + ')')}}}]", f"    reason: {q(excluded['parts'])}"]
    rest = list(ex_n)
    for pat, why in excluded["nets"]:
        hit = [n for n in rest if re.fullmatch(pat, n)]
        rest = [n for n in rest if n not in hit]
        if hit:
            L += [f"  - nets: [{{net: {q('(' + '|'.join(re.escape(n) for n in hit) + ')')}}}]", f"    reason: {q(why)}"]
    if rest and mode != "draft":
        raise ValueError(f"nets of the subject with no row and no exclusion reason: {rest}")
    if L[-1] == "excluded:":
        L[-1] = "excluded: []"
    L.append("rows:")
    for m in meta:
        i = m["id"]
        ans = m["answers"] if isinstance(m["answers"], str) else ", ".join(m["answers"])
        L += [f"  - id: {i}", f"    answers: [{ans}]", f"    what: {q(m['what'])}", "    kind: " + ("interface" if m["nets"] else "part"),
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
            if m["limit_type"] == "band":
                L.append(f"    limit: {{lo: {{data: sim/survey.json#rows.{i}.limit}}, hi: {{data: sim/survey.json#rows.{i}.limit_hi}}, type: band{role}, kind: {q(m['limit_kind'])}}}")
            else:
                L.append(f"    limit: {{data: sim/survey.json#rows.{i}.limit, type: {m['limit_type']}{role}, kind: {q(m['limit_kind'])}}}")
        elif m["info"] == "Decision needed":
            L.append(f"    status: {m['info']}")
        L.append(f"    unit: {q(m['unit'])}")
        L.append(f"    digits: {m['digits']}")
        if m["finding"]:
            L.append(f"    finding: {m['finding']}")
        if m["out_of_range"]:
            L.append(f"    out_of_range: {q(m['out_of_range'])}")
    return "\n".join(L) + "\n"
