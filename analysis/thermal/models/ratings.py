"""brd-02 step 5, THM-03: every BOM line rated against the local temperature of its hottest instance.

A BOM line is the set of netlist parts with the same MPN (a part with no MPN is its own line, keyed by its value). Its
ratings come from `rating_sheets.py` (own sheet, own PDF page, source kind). For each of the 40 cases of `plate.run`
(still air and vented, typical and maximum dissipation, five ambients, emissivity 0 as the headline and 1 as the bracket)
every instance is tested and the worst instance of each test is kept, so the row names its hottest instance:

  range tests   T_local (basis ambient) or Tj of THM-02 (basis junction) against the sheet's lower and upper bound;
  power test    resistor: P (power.yaml) against P_rated x (155 - T)/(155 - 70) above 70 C;
                bead or choke: P (power.yaml) against I_allowed(T)^2 R, the dissipation at the derated current, with the
                R that power.yaml's own row used (typical R for the typical case, maximum R for the maximum case);
  self-heating  inductor whose range includes self-rise: T_local + dT_rated P / (Irms^2 DCR) against its upper bound.

A part with no dissipation in power.yaml (a passive with no DC path or no ripple model, or a flagged heat maker) has no
power test: its row says so and still shows the allowed power at its local temperature. A part that is not on the board
file is tested against the hottest local temperature of any placed part, a bound, and flagged. Every named gap is a
flagged row in every case; it still computes what its sheet allows. Dissipation is never recomputed here.
"""
from __future__ import annotations

import math

from . import junction as J
from . import plate as PL
from . import rating_sheets as RS

CASE_HEADLINE_RAD = "none"
EPS = 1e-9


# ---- the BOM lines -------------------------------------------------------------------------------------------------

def line_key(part: dict) -> str:
    return part["mpn"] if part.get("mpn") else f"({part.get('value')})"


def exclusion(part: dict) -> str | None:
    """Reason a part has no rating row of its own, or None."""
    if part["heat"] == "non_part":
        return "layout object (solder pad, solder jumper or RF via), not a component"
    if str(part.get("value")) == "DNP":
        return "do not populate: not fitted, nothing to rate"
    if not part.get("mpn") and part["ref"].startswith("P"):
        return "mounting hole (no part)"
    return None


def lines(inp: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for ref, p in sorted(inp["parts"].items()):
        k = line_key(p)
        ln = out.setdefault(k, {"key": k, "mpn": p.get("mpn") or None, "values": set(), "refs": [], "footprints": set()})
        ln["refs"].append(ref)
        ln["values"].add(str(p.get("value")))
        ln["footprints"].add(str(p.get("footprint")))
    for ln in out.values():
        first = inp["parts"][ln["refs"][0]]
        ln["excluded"] = exclusion(first)
        ln["values"] = sorted(ln["values"])
        ln["footprints"] = sorted(ln["footprints"])
    return out


# ---- sheet specifications per line ---------------------------------------------------------------------------------

def _from_consts(cid: str, lo: str, hi: str, *, basis="ambient", kind="operating range", primary=True, why=None) -> dict:
    sheet, page, what = RS.RT.source(hi)
    return {"id": cid, "name": f"{kind} ({basis})", "basis": basis, "tmin_c": RS.RT.lookup(lo), "tmax_c": RS.RT.lookup(hi),
            "sheet": sheet, "page": page, "what": what, "kind": kind, "primary": primary, "why": why,
            "source_kind": RS.RT.source_kind(hi)}


def _res_power(mpn: str) -> dict:
    name = "res0402_p70_w" if mpn.startswith("0402") else "res0603_p70_w"
    return {"type": "power", "p70_w": RS.RT.lookup(name), "knee_c": RS.RT.lookup("res_derate_knee_c"),
            "zero_c": RS.RT.lookup("res_derate_zero_c"), "sources": [name, "res_derate_knee_c", "res_derate_zero_c"]}


def _cur(i1, t1, i2, t2, r_typ, r_max, sources) -> dict:
    L = RS.RT.lookup
    return {"type": "current", "i1_a": i1, "t1_c": t1, "i2_a": i2, "t2_c": t2, "r_typ_ohm": r_typ, "r_max_ohm": r_max, "sources": sources}


def spec(mpn: str | None, key: str) -> dict:
    """The rating specification of one line: family, range limits, power model, gap and notes."""
    L = RS.RT.lookup
    s = {"family": None, "limits": [], "power": None, "gap": None, "notes": [], "sheet_note": None}
    if mpn is None:
        s["family"] = "coupler (copper)"
        s["gap"] = RS.GAPS[""]
        return s
    if mpn.startswith(("0402WGF", "0603WAF")):
        s["family"] = "resistor"
        s["limits"] = [RS.RES_RANGE]
        s["power"] = _res_power(mpn)
        s["sheet_note"] = RS.RES_FAMILY_SHEET
        if mpn in ("0402WGF1503TCE", "0402WGF2002TCE"):
            s["gap"] = RS.R306_NOTE
        return s
    if mpn in RS.CAP_RANGES:
        s["family"] = "capacitor"
        s["limits"] = [RS.CAP_RANGES[mpn]]
        return s
    if mpn in ("BLM18PG181SN1D", "BLM18KG221SN1D"):
        s["family"] = "ferrite bead"
        s["limits"] = [_from_consts("blm18_range", "blm18pg181_range_tmin_c", "blm18pg181_range_tmax_c", kind="operating range")]
        rt, rm = L("blm18pg181_dcr_init_ohm"), L("blm18pg181_dcr_after_ohm")
        if mpn == "BLM18PG181SN1D":
            s["power"] = _cur(L("blm18pg181_i85_a"), 85.0, L("blm18pg181_i125_a"), 125.0, rt, rm,
                              ["blm18pg181_i85_a", "blm18pg181_i125_a", "blm18pg181_dcr_init_ohm", "blm18pg181_dcr_after_ohm", "blm18_derate_shape"])
        else:
            s["power"] = _cur(L("blm18kg221_i85_a"), 85.0, L("blm18kg221_i125_a"), 125.0, rt, rm,
                              ["blm18kg221_i85_a", "blm18kg221_i125_a", "blm18pg181_dcr_init_ohm", "blm18pg181_dcr_after_ohm", "blm18_derate_shape"])
            s["notes"].append(RS.FB4_NOTE)
        return s
    if mpn == "MPZ2012S101AT000":
        s["family"] = "ferrite bead"
        s["limits"] = [_from_consts("mpz2012_range", "mpz2012_range_tmin_c", "mpz2012_range_tmax_c")]
        r = L("mpz2012s101a_dcr_ohm")
        s["power"] = _cur(L("mpz2012s101a_i85_a"), 85.0, L("mpz2012s101a_i125_a"), 125.0, r, r,
                          ["mpz2012s101a_i85_a", "mpz2012s101a_i125_a", "mpz2012s101a_dcr_ohm"])
        return s
    if mpn == "LQW15AN9N9J80D":
        s["family"] = "inductor"
        s["limits"] = [_from_consts("lqw15_range", "lqw15_range_tmin_c", "lqw15_range_tmax_c")]
        i = L("lqw15an9n9_i_a")
        r = L("lqw15an9n9_dcr_ohm")
        s["power"] = _cur(i, 85.0, i * L("lqw15_derate_125_fraction"), 125.0, r, r, ["lqw15an9n9_i_a", "lqw15an9n9_dcr_ohm", "lqw15_derate_125_fraction"])
        return s
    if mpn == "MLG1005S0N6BT000":
        s["family"] = "inductor"
        s["limits"] = [_from_consts("mlg1005_range", "mlg1005_range_tmin_c", "mlg1005_range_tmax_c")]
        i, r = L("mlg1005s0n6_i_a"), L("mlg1005s0n6_dcr_ohm")
        s["power"] = _cur(i, 125.0, i, 125.0, r, r, ["mlg1005s0n6_i_a", "mlg1005s0n6_dcr_ohm"])
        s["notes"].append("the sheet gives no derating of the rated current: held flat to 125 C")
        return s
    if mpn == "APS0650M330A":
        s["family"] = "inductor"
        s["limits"] = [_from_consts("aps_range", "aps_range_tmin_c", "aps_range_tmax_c", kind="operating range incl. self-rise")]
        s["power"] = {"type": "self", "dt_c": L("aps_dt_rated_c"), "irms_a": L("aps0650m330_irms_a"), "dcr_ohm": L("aps0650m330_dcr_ohm"),
                      "sources": ["aps_dt_rated_c", "aps0650m330_irms_a", "aps0650m330_dcr_ohm"]}
        return s
    if mpn == "CMI201209U2R2KT":
        s["family"] = "inductor"
        s["limits"] = [RS.CMI_RANGE]
        return s
    if mpn == "ABM10-167-12.000MHZ-T3":
        s["family"] = "crystal"
        s["limits"] = [RS.ABM10_STD, RS.ABM10_WIDEST]
        s["gap"] = RS.GAPS[mpn]
        return s
    if mpn == "2.54-2*8PPin":
        s["family"] = "connector"
        s["gap"] = RS.GAPS[mpn]
        return s
    if mpn in RS.IC_LIMITS:
        s["family"] = RS.IC_SHEET_FAMILY[mpn]
        s["limits"] = RS.IC_LIMITS[mpn]
        if mpn == "XC7A100T-1FTG256I":
            s["notes"].append("U30 is rated at its MPN, XC7A100T-1FTG256I (industrial, 100 C); the value field reads -1FTG256C, "
                              "so the commercial 0..85 C junction range is tested beside it")
        if mpn == "QPA9501TR13":
            s["notes"].append("the PA's operating point at the TX power is not fed back (PLAN.md Appendix A)")
        if mpn == "LT6232CGN#PBF":
            s["notes"].append("the fitted grade is commercial: the specified range stops at 70 C, the REQ-05 ambient")
        return s
    s["family"] = "unrated"
    s["gap"] = "no rating specification for this MPN in rating_sheets.py"
    return s


# ---- the arithmetic -------------------------------------------------------------------------------------------------

def power_allowed_w(p70_w: float, knee_c: float, zero_c: float, t_c: float) -> float:
    """Resistor power rating at the part's temperature: full to the knee, linear to zero at `zero_c`."""
    if t_c <= knee_c:
        return p70_w
    return max(0.0, p70_w * (zero_c - t_c) / (zero_c - knee_c))


def current_allowed_a(i1: float, t1: float, i2: float, t2: float, t_c: float) -> float:
    """Rated current held to `i1` up to `t1`, then linear to `i2` at `t2` (not below zero)."""
    if t_c <= t1:
        return i1
    if t2 <= t1:
        return i2
    return max(0.0, i1 + (i2 - i1) * (t_c - t1) / (t2 - t1))


def _case_t_hot(res: dict, k: str) -> float:
    return max(v[k] for v in res["local"].values())


def _test_range(tid, label, basis, value_c, lo, hi, *, lower_value_c=None) -> list[dict]:
    out = []
    if hi is not None:
        if value_c is None:
            out.append({"id": f"{tid}:max", "label": f"{label} upper", "basis": basis, "side": "max", "limit_c": hi, "value_c": None, "margin_k": None, "verdict": "flagged"})
        else:
            m = hi - value_c
            out.append({"id": f"{tid}:max", "label": f"{label} upper", "basis": basis, "side": "max", "limit_c": hi, "value_c": value_c, "margin_k": m,
                        "verdict": "fail" if m < -EPS else "pass"})
    if lo is not None:
        v = lower_value_c if lower_value_c is not None else value_c
        m = None if v is None else v - lo
        out.append({"id": f"{tid}:min", "label": f"{label} lower", "basis": basis, "side": "min", "limit_c": lo, "value_c": v, "margin_k": m,
                    "verdict": "flagged" if m is None else ("fail" if m < -EPS else "pass")})
    return out


def instance_tests(ref: str, part: dict, sp: dict, t_local: float, tj: float | None, diss: str) -> list[dict]:
    tests = []
    for lim in sp["limits"]:
        if lim["basis"] == "junction":
            tests += _test_range(lim["id"], lim["kind"], "junction", tj, lim["tmin_c"], lim["tmax_c"], lower_value_c=t_local)
        else:
            tests += _test_range(lim["id"], lim["kind"], "ambient", t_local, lim["tmin_c"], lim["tmax_c"])
    pw = sp["power"]
    p = part["typ_w"] if diss == "typ" else part["max_w"]
    if pw is None:
        return tests
    if pw["type"] == "power":
        allow = power_allowed_w(pw["p70_w"], pw["knee_c"], pw["zero_c"], t_local)
        tests.append(_power_test(p, allow, t_local))
    elif pw["type"] == "current":
        i = current_allowed_a(pw["i1_a"], pw["t1_c"], pw["i2_a"], pw["t2_c"], t_local)
        r = pw["r_typ_ohm"] if diss == "typ" else pw["r_max_ohm"]
        t = _power_test(p, i * i * r, t_local)
        t["i_allowed_a"] = i
        t["i_implied_a"] = None if p is None else math.sqrt(p / r)
        tests.append(t)
    elif pw["type"] == "self":
        p_rated = pw["irms_a"] ** 2 * pw["dcr_ohm"]
        hi = sp["limits"][0]["tmax_c"]
        if p is None:
            tests.append({"id": "self", "label": "self-heating", "basis": "body", "side": "max", "limit_c": hi, "value_c": None, "margin_k": None, "verdict": "na", "p_w": None})
        else:
            body = t_local + pw["dt_c"] * p / p_rated
            m = hi - body
            tests.append({"id": "self", "label": "body incl. self-rise", "basis": "body", "side": "max", "limit_c": hi, "value_c": body, "margin_k": m,
                          "verdict": "fail" if m < -EPS else "pass", "p_w": p, "self_rise_k": body - t_local})
    return tests


def _power_test(p: float | None, allow: float, t_local: float) -> dict:
    """Dissipation against the derated allowance at the instance's local temperature (kept in the test so a report can show both)."""
    if p is None:
        return {"id": "power", "label": "power", "basis": "power", "side": "max", "limit_w": allow, "p_w": None, "margin_w": None,
                "t_local_c": t_local, "verdict": "na"}
    m = allow - p
    return {"id": "power", "label": "power", "basis": "power", "side": "max", "limit_w": allow, "p_w": p, "margin_w": m,
            "t_local_c": t_local, "verdict": "fail" if m < -EPS else "pass"}


def _worse(a: dict, b: dict) -> dict:
    """The worse of two instances' same test (smaller margin; a test with no value is kept only if the other has none)."""
    ka = "margin_k" if "margin_k" in a else "margin_w"
    if a.get(ka) is None:
        return b if b.get(ka) is not None else a
    if b.get(ka) is None:
        return a
    return a if a[ka] <= b[ka] else b


def line_row(key: str, ln: dict, inp: dict, res: dict, jrows: dict) -> dict:
    """The rating row of one BOM line in every case."""
    parts = inp["parts"]
    row = {"key": key, "mpn": ln["mpn"], "values": ln["values"], "footprints": ln["footprints"], "refs": ln["refs"], "n": len(ln["refs"]),
           "excluded": ln["excluded"], "family": None, "limits": [], "power_model": None, "flags": [], "notes": [], "cases": {}}
    if ln["excluded"]:
        row["family"] = "excluded"
        return row
    sp = spec(ln["mpn"], key)
    row.update(family=sp["family"], limits=sp["limits"], power_model=sp["power"], notes=list(sp["notes"]), sheet_note=sp["sheet_note"])
    if sp["gap"]:
        row["flags"].append(sp["gap"])
    placed = [r for r in ln["refs"] if parts[r]["placed"]]
    unplaced = [r for r in ln["refs"] if not parts[r]["placed"]]
    row["placed_refs"], row["unplaced_refs"] = placed, unplaced
    if unplaced:
        row["flags"].append(f"{', '.join(unplaced)} not on the board file (netlist part with no footprint): "
                            "rated at the hottest local temperature of any placed part, a bound, until it is placed")
    n_pub = sum(1 for r in ln["refs"] if parts[r]["typ_w"] is not None)
    row["n_with_dissipation"] = n_pub
    if sp["power"] is not None and n_pub < len(ln["refs"]):
        row["notes"].append(f"{len(ln['refs']) - n_pub} of {len(ln['refs'])} instances have no dissipation row in power.yaml: their power test is not assessed "
                            "(temperature range still tested)")
    if any(lim["basis"] == "junction" for lim in sp["limits"]):
        if any(r not in jrows for r in ln["refs"]):
            row["flags"].append("a junction-basis range with no THM-02 junction row for an instance")
    for cooling, diss, amb, rad in J.case_keys():
        k = PL.case_key(cooling, diss, amb, rad)
        worst: dict[str, dict] = {}
        bound_worst: dict[str, dict] = {}
        hot_ref, hot_t = None, -1e9
        for r in ln["refs"]:
            part = parts[r]
            bound = not (part["placed"] and r in res["local"])
            t = _case_t_hot(res, k) if bound else res["local"][r][k]
            if not bound and t > hot_t:
                hot_ref, hot_t = r, t
            jr = jrows.get(r)
            tj = jr["cases"][k].get("tj_c") if (jr is not None and not bound and k in jr["cases"]) else None
            target = bound_worst if bound else worst
            for tst in instance_tests(r, part, sp, t, tj, diss):
                tst = {**tst, "ref": r, "bound": bound}
                prev = target.get(tst["id"])
                target[tst["id"]] = tst if prev is None else _worse(prev, tst)
        # an instance with no position is tested at a bound (the hottest placed part): it can flag the line, never fail it
        bound_fail = [t for t in bound_worst.values() if t["verdict"] == "fail"]
        tests = list(worst.values()) if worst else list(bound_worst.values())
        if hot_ref is None:
            # no instance of the line is on the board file: the hottest placed part's temperature stands in, as a bound. A line that
            # has a placed instance but no range to test (its sheet gives none) still reports its own hottest placed instance.
            hot_t = _case_t_hot(res, k)
        verdicts = [t["verdict"] for t in tests] if worst else [("flagged" if t["verdict"] == "fail" else t["verdict"]) for t in tests]
        if worst and "fail" in verdicts:
            v = "fail"
        elif row["flags"] or bound_fail or "flagged" in verdicts or not tests:
            v = "flagged"
        else:
            v = "pass"
        row["cases"][k] = {"verdict": v, "hottest_ref": hot_ref, "hottest_local_c": hot_t, "tests": tests,
                           "bound_tests_fail": [t["id"] for t in bound_fail],
                           "bound_local_c": _case_t_hot(res, k) if unplaced else None}
    return row


def build(inp: dict, res: dict, jrows: dict) -> dict[str, dict]:
    return {k: line_row(k, ln, inp, res, jrows) for k, ln in sorted(lines(inp).items())}


# ---- summaries -------------------------------------------------------------------------------------------------------

def summary(rows: dict[str, dict]) -> dict:
    out = {}
    for cooling, diss, amb, rad in J.case_keys():
        k = PL.case_key(cooling, diss, amb, rad)
        cs = [r["cases"][k] for r in rows.values() if k in r["cases"]]
        out[k] = {"n_lines": len(cs), "n_fail": sum(c["verdict"] == "fail" for c in cs),
                  "n_flagged": sum(c["verdict"] == "flagged" for c in cs), "n_pass": sum(c["verdict"] == "pass" for c in cs)}
    return out


def exceedances(rows: dict[str, dict], cooling: str, diss: str, amb: str, rad: str = CASE_HEADLINE_RAD) -> list[dict]:
    """Every failed test of every line in one case, worst first (margin in kelvin for ranges, W for power)."""
    k = PL.case_key(cooling, diss, amb, rad)
    out = []
    for key, r in rows.items():
        c = r["cases"].get(k)
        if not c:
            continue
        for t in c["tests"]:
            if t["verdict"] == "fail":
                out.append({"line": key, "family": r["family"], "refs": r["refs"], **t})
    return sorted(out, key=lambda x: (x.get("margin_k") if x.get("margin_k") is not None else x["margin_w"] * 1e3))


def coverage(inp: dict, rows: dict[str, dict]) -> dict:
    """Every netlist part is in exactly one line; excluded lines carry their reason."""
    seen = [r for row in rows.values() for r in row["refs"]]
    return {"n_parts": len(inp["parts"]), "n_in_lines": len(seen), "missing": sorted(set(inp["parts"]) - set(seen)),
            "duplicated": sorted({r for r in seen if seen.count(r) > 1}), "n_lines": len(rows),
            "n_excluded_lines": sum(1 for r in rows.values() if r["excluded"]),
            "n_gap_lines": sum(1 for r in rows.values() if r["flags"] and not r["excluded"])}
