"""brd-02 step 4, THM-02: junction temperature of every heat-making part, from the local temperature of the plate
(`plate.py`), the part's dissipation (`power.yaml`, read by `inputs.py`) and the package term of `packages.py`.

  Tj = T_local + P x theta_package          (theta_package from `plate.split`, the Step 3 rule)

The package term is the junction-to-soldered-pad theta JC where the sheet gives one, else theta JB, else (only theta JA
known) a bracket: Tj between T_local (term 0) and T_local + P theta_JA (the vendor's whole board counted again, an upper
bound); the upper bound is the verdict. A sheet that states Tj = TA (TPS3808) has term 0. A part whose sheet gives no
thermal resistance is a flagged row with no junction temperature; where its sheet gives an operating or ambient range,
the local temperature is held to that range instead (`kind = local`). Nothing is invented for a flagged row.

Every case of `plate.run` is carried: still air (10 W/m2K) and vented (20 W/m2K) side by side, typical and worst-case
dissipation, five ambients, and the emissivity 0 case (the headline: convection only, fully sourced, pessimistic) beside
emissivity 1 (a black body, the bracket). The user's decision of 2026-12-16: no source on file gives this solder mask's
emissivity (JLCPCB's colour guide, https://jlcpcb.com/blog/pcb-solder-mask-colors-performance, updated 2026-11-20, says only
"Heat Absorption: Low" for green, with no number).

Extra limits tested beside the sheet's primary one (each its own row, `limit_set`):
  U30   the commercial-grade junction limit, 85 C (DS181 p3): the value field reads -1FTG256C, the MPN and the inventory say I
  U14   the TQP5525 sheet's 100 C case limit, applied to the plate temperature under the paddle (A6: no pad drop). The
        netlist MPN is QPA9501 (Tj 170 C, TAMB 105 C); the value field and symbol read TQP5525
The PA's operating point at the TX power is not fed back (PLAN.md Appendix A): the U14 dissipation is power.yaml's, taken
as fixed, so its junction does not follow the extra heat of a hotter PA.
"""
from __future__ import annotations

from . import packages as PK
from . import plate as PL

HEADLINE_RAD = "none"
COOLING = ("still", "vented")
DISS = ("typ", "max")
AMBIENT = ("req_min", "typ", "req_max", "goal_min", "goal_max")
RAD = ("none", "black")

U14_NOT_FED_BACK = ("the PA's operating point at the TX power is not fed back (PLAN.md Appendix A): its dissipation is "
                    "power.yaml's fixed value, so a hotter PA is not iterated")

EXTRA_LIMITS = {
    "U30": [dict(name="commercial grade (85 C)", kind="junction", const="xc7a100t_tj_max_c_grade_c",
                 why="the value field reads -1FTG256C; a C part would be held to 85 C (DS181 p3)")],
    "U14": [dict(name="TQP5525 case limit (100 C)", kind="local", const="tqp5525_tcase_max_c",
                 why="the TQP5525 sheet of the value field limits the case to 100 C; the plate temperature stands for the "
                     "backside paddle (A6)")],
}

# Sheets that give only an operating or ambient range: the local temperature is held to it (`plate.AMBIENT_LIMITS`).


def _verdict(value: float, limit: float) -> str:
    return "fail" if value > limit else "pass"


def _limit_sets(row: dict, pk_limit: dict | None) -> list[dict]:
    """The limits one part is tested against: its sheet's primary limit plus any extra."""
    sets = []
    mpn = row["mpn"]
    if pk_limit is not None:
        sets.append({"name": f"junction ({pk_limit['kind']})", "kind": "junction", "limit_c": pk_limit["c"],
                     "sheet": pk_limit["sheet"], "page": pk_limit["page"], "what": pk_limit["what"], "primary": True})
    elif mpn in PL.AMBIENT_LIMITS:
        n = PL.AMBIENT_LIMITS[mpn]
        sheet, page, what = PK.TABLE.source(n)
        sets.append({"name": "local (operating or ambient range)", "kind": "local", "limit_c": PK.TABLE.lookup(n),
                     "sheet": sheet, "page": page, "what": what, "primary": True})
    for x in EXTRA_LIMITS.get(row["ref"], []):
        sheet, page, what = PK.TABLE.source(x["const"])
        sets.append({"name": x["name"], "kind": x["kind"], "limit_c": PK.TABLE.lookup(x["const"]), "sheet": sheet,
                     "page": page, "what": what, "primary": False, "why": x["why"]})
    return sets


def case_keys() -> list[tuple[str, str, str, str]]:
    return [(c, d, a, r) for d in DISS for c in COOLING for r in RAD for a in AMBIENT]


def part_row(ref: str, inp: dict, pk_row: dict, local: dict | None) -> dict:
    """One junction row: the part's static facts, flags, and its result in every case."""
    part = inp["parts"][ref]
    sp = PL.split(pk_row)
    limits = _limit_sets(pk_row, pk_row["tj_limit"])
    flags = list(pk_row["flags"])
    if not part["placed"]:
        flags.append(part["position_flag"])
    if part["typ_w"] is None:
        flags.append(f"no dissipation in power.yaml ({part['heat']}): the junction rise is not known; Tj is reported as a lower "
                     "bound (the local temperature) and the verdict is flagged")
    if ref == "U14":
        flags.append(U14_NOT_FED_BACK)
    row = {"ref": ref, "mpn": pk_row["mpn"], "value": part["value"], "heat": part["heat"], "placed": part["placed"],
           "typ_w": part["typ_w"], "max_w": part["max_w"], "term_c_per_w": sp["term"], "term_lower_c_per_w": sp["lower"],
           "term_basis": sp["basis"], "bracketed": sp["term"] is not None and sp["lower"] != sp["term"],
           "limits": limits, "flags": flags, "flag": bool(flags), "cases": {}}
    if ref == "U30":
        row["grade"] = pk_row["grade"]
    if local is None:
        return row
    for cooling, diss, amb, rad in case_keys():
        k = PL.case_key(cooling, diss, amb, rad)
        tl = local[k]
        p = part["typ_w"] if diss == "typ" else part["max_w"]
        rec = {"t_local_c": tl, "p_w": p}
        if p is not None and sp["term"] is not None:
            rec["tj_c"] = tl + p * sp["term"]
            rec["tj_lower_c"] = tl + p * (sp["lower"] or 0.0)
        elif sp["term"] is None:
            rec["tj_c"] = None
            rec["tj_lower_c"] = None
        else:                                  # a theta but no published dissipation: only the floor is known
            rec["tj_c"] = None
            rec["tj_lower_c"] = tl
        rec["tests"] = []
        for lim in limits:
            val = rec["tj_c"] if lim["kind"] == "junction" else tl
            if val is None:
                v, margin = "flagged", None
            else:
                v, margin = _verdict(val, lim["limit_c"]), lim["limit_c"] - val
            rec["tests"].append({"limit": lim["name"], "limit_c": lim["limit_c"], "value_c": val, "margin_k": margin, "verdict": v})
        out = [t["verdict"] for t in rec["tests"]]
        rec["verdict"] = ("fail" if "fail" in out else "flagged" if ("flagged" in out or not out) else "pass")
        row["cases"][k] = rec
    return row


def build(inp: dict, pk: dict[str, dict], res: dict) -> dict[str, dict]:
    """One row per heat-making part of `packages.build` (every part whose heat class is published or flagged)."""
    return {ref: part_row(ref, inp, row, res["local"].get(ref)) for ref, row in sorted(pk.items())}


def exceedances(rows: dict[str, dict], cooling: str, diss: str, amb: str, rad: str = HEADLINE_RAD) -> list[dict]:
    """Every (part, limit) past its limit in one case, worst first."""
    k = PL.case_key(cooling, diss, amb, rad)
    out = []
    for ref, r in rows.items():
        c = r["cases"].get(k)
        if not c:
            continue
        for t in c["tests"]:
            if t["verdict"] == "fail":
                out.append({"ref": ref, **t, "p_w": c["p_w"], "t_local_c": c["t_local_c"]})
    return sorted(out, key=lambda x: x["margin_k"])


def fpga(rows: dict[str, dict], bound_c: float) -> dict:
    """U30's junction in every case against the Rule 5 bound (corners.yaml fpga_tj_max_c) and its sheet's limit."""
    r = rows["U30"]
    return {k: {"tj_c": c["tj_c"], "t_local_c": c["t_local_c"], "margin_to_bound_k": bound_c - c["tj_c"],
                "verdict": _verdict(c["tj_c"], bound_c)} for k, c in r["cases"].items()}


def max_ambient_for_limits(rows: dict[str, dict], cooling: str, diss: str, rad: str = HEADLINE_RAD) -> dict[str, float | None]:
    """Highest ambient at which each limited part holds its primary limit: the rise does not move with the ambient with
    convection only (rad none), so it is limit - (Tj - T_a) read from the 70 C case. None where no junction is known."""
    k = PL.case_key(cooling, diss, "req_max", rad)
    out = {}
    for ref, r in rows.items():
        c = r["cases"].get(k)
        if not c or not r["limits"]:
            continue
        prim = r["limits"][0]
        val = c["tj_c"] if prim["kind"] == "junction" else c["t_local_c"]
        if val is None:
            continue
        out[ref] = prim["limit_c"] - (val - 70.0)
    return out


def summary(rows: dict[str, dict]) -> dict:
    """Counts per case: parts tested, failing, flagged."""
    out = {}
    for cooling, diss, amb, rad in case_keys():
        k = PL.case_key(cooling, diss, amb, rad)
        cs = [r["cases"][k] for r in rows.values() if k in r["cases"]]
        out[k] = {"n_rows": len(cs), "n_fail": sum(1 for c in cs if c["verdict"] == "fail"),
                  "n_flagged": sum(1 for c in cs if c["verdict"] == "flagged"), "n_pass": sum(1 for c in cs if c["verdict"] == "pass")}
    return out
