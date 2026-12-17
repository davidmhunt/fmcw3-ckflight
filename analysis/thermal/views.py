"""The numbers of `coverage.yaml` and the tables of `cards.yaml`, assembled from this domain's models (brd-02 step 8).

Pure presentation: every number below is read from a model result (`models/*.py`; dissipation is power.yaml's, read by
`models/inputs.py`) and nothing is computed twice. `survey.py` calls `build_rows` for the numbers a coverage row reads
(`sim/survey.json#rows.<id>`) and `build_tables` for the tables the cards show.

One row per heat-making part with a junction or local limit (THM-01, THM-02: `tj_<ref>`) and one row per BOM line
(THM-03: `bom_<line>`). A row's `typ` is the vented case at typical dissipation and its `worst` the still-air case at
the worst-case dissipation, both at the required 70 C ambient with emissivity 0 (the headline); the tables beside it carry
all four cases, still air and vented side by side, the other ambients and the emissivity-1 bracket, so neither cooling
case is folded into the other.
"""
from __future__ import annotations

import re

from analysis.thermal.models import junction as J
from analysis.thermal.models import plate as PL
from analysis.thermal.models import ratings as R

COOLING = ("still", "vented")
DISS = ("typ", "max")
AMBS = ("req_min", "typ", "req_max", "goal_min", "goal_max")
AMB_LABEL = {"req_min": "0 C", "typ": "25 C", "req_max": "70 C", "goal_min": "-40 C", "goal_max": "85 C"}
HOT = "req_max"
TYP_CASE = ("vented", "typ")          # the likely drone case at typical dissipation
WORST_CASE = ("still", "max")         # open still air at the worst-case dissipation
UNIT = "C"


def unit_of(row: dict) -> str:
    """The row's unit as the verdict lines print it: degrees C, with what the temperature is (the junction, or the local temperature
    under the part), so a verdict line says which limit it judges (the junction card and the BOM card can differ for one part)."""
    basis = row.get("limit_basis")
    return f"{UNIT} Tj" if basis == "junction" else f"{UNIT} local"


def r(x, n: int = 1):
    return None if x is None else round(float(x), n)


def key(cooling: str, diss: str, amb: str = HOT, rad: str = "none") -> str:
    return PL.case_key(cooling, diss, amb, rad)


def natural(ref: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", ref)]


# ---- cards -------------------------------------------------------------------------------------------------------------
# The junction rows are grouped by what the part does (a presentation grouping; `tests/test_views.py` requires that every
# placed part with a limit is on exactly one card).
TJ_CARDS = [
    ("fpga_pa", "FPGA and PA", ["U30", "U14"]),
    ("rf_ics", "RF ICs", ["U1", "U10", "U13", "U9", "U29", "U11", "U16"]),
    ("buck_ldo_a", "Regulators (a of 2)", ["U17", "U18", "U19", "U20", "U21"]),
    ("buck_ldo_b", "Regulators (b of 2)", ["U22", "U23", "U24", "U25", "U39"]),
    ("digital_a", "Digital, analog (a of 2)", ["U8", "U45", "U7", "U33"]),
    ("digital_b", "Digital, analog (b of 2)", ["U32", "U40", "U6", "Y2"]),
]
BOM_GROUPS = [
    ("caps", "Capacitors", {"capacitor"}),
    ("res", "Resistors", {"resistor"}),
    ("mag", "Magnetics, LEDs", {"inductor", "ferrite bead", "LED"}),
    ("misc", "Connectors and RF", {"connector", "switch", "coupler (copper)", "attenuator", "balun"}),
]
CHUNK = 8
ROWS_LINE_CHARS = 100        # characters of the "Rows:" line that fit beside the card badge on a slide

# the finding each row rests on (every row that is flagged names one): the parts a finding is about first, else the family's
TJ_FINDING = {"U30": "T8", "U14": "T9", "U45": "T2", "U8": "T7", "U39": "T7"}
NO_THETA_REFS = ("U6", "U11", "U16", "U32", "U40", "Y2", "U1", "U33")        # T10: no theta, or only theta JA
BOM_FINDING = {"ABM10-167-12.000MHZ-T3": "T4", "2.54-2*8PPin": "T4", "0402WGF1503TCE": "T11", "0402WGF2002TCE": "T11",
               "TPS3808G09DBVR": "T11", "TPS3808G18DBVR": "T11", "(15dB COUPLER)": "T4", "LT6232CGN#PBF": "T2",
               "LTC2292IUP#PBF": "T7", "XC7A100T-1FTG256I": "T8", "QPA9501TR13": "T9", "LP5907MFX-3.0/NOPB": "T7",
               "ADF4158CCPZ-RL7": "T10", "FT2232HL-REEL": "T10", "PL133-37TI-R": "T10", "SKY65404-31": "T10", "93LC46BT-I/OT": "T10",
               "W25Q128JVPIQ": "T10", "X1G0054210307": "T10"}


def tj_finding(ref: str) -> str:
    if ref in TJ_FINDING:
        return TJ_FINDING[ref]
    return "T10" if ref in NO_THETA_REFS else "P9"


def bom_finding(line_key: str) -> str:
    return BOM_FINDING.get(line_key, "T1")


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def breakable(text: str, n: int = 6) -> str:
    """A long part number with a zero-width space at sensible points only, so a narrow column can wrap it without cutting a
    token in two: after a separator (- / # _, once the piece is 4 characters) and between a run of digits and a run of letters once the piece is `n` characters
    long. A short part number is left whole."""
    if not text or len(text) <= 10:
        return text
    out, piece = [], ""
    for i, ch in enumerate(text):
        piece += ch
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if not nxt:
            break
        if (ch in "-/#_" and len(piece) >= 4) or (len(piece) >= n and ch.isdigit() != nxt.isdigit() and ch.isalnum() and nxt.isalnum()
                                                  and len(text) - i - 1 >= 3):
            out.append(piece)
            piece = ""
    out.append(piece)
    return "\u200b".join(x for x in out if x)


def bom_id(line_key: str) -> str:
    return "bom_" + slug(line_key)


def tj_id(ref: str) -> str:
    return "tj_" + ref.lower()


def junction_refs(jr: dict) -> list[str]:
    """Placed heat-making parts with a junction or local limit of their own sheet: the THM-02 rows."""
    return sorted((ref for ref, row in jr.items() if row["placed"] and row["limits"]), key=natural)


def bom_cards(rr: dict) -> list[tuple[str, str, list[str]]]:
    """(card id, title, line keys): capacitors, resistors, magnetics, RF passives and connectors, then the ICs; long groups are
    cut into chunks of `CHUNK` lines in key order."""
    rated = sorted(k for k, row in rr.items() if not row["excluded"])
    out = []
    taken = set()
    for gid, title, fams in BOM_GROUPS:
        keys = [k for k in rated if rr[k]["family"] in fams]
        taken |= set(keys)
        out += _chunks(gid, title, keys)
    ics = sorted((k for k in rated if k not in taken), key=lambda k: (rr[k]["family"], k))
    out += _chunks("ics", "ICs, oscillators", ics)
    return out


def _chunks(gid: str, title: str, keys: list[str]) -> list[tuple[str, str, list[str]]]:
    """Cut a group into cards of at most `CHUNK` lines whose row ids fit the slide's one-line "Rows:" header (filled in key order)."""
    def fill(size: int) -> list[list[str]]:
        out: list[list[str]] = []
        for k in keys:
            cur = out[-1] if out else None
            if cur is None or len(cur) >= size or sum(len(bom_id(x)) + 2 for x in cur) + len(bom_id(k)) + 2 > ROWS_LINE_CHARS:
                out.append([])
            out[-1].append(k)
        return out
    greedy = fill(CHUNK)
    n = max(1, len(greedy))
    if n == 1:
        return [(f"bom_{gid}", title, keys)]
    return [(f"bom_{gid}_{chr(97 + i)}", f"{title} ({chr(97 + i)} of {n})", g) for i, g in enumerate(greedy)]


# ---- the validity bound ----------------------------------------------------------------------------------------------
def validity_bound(rr: dict) -> dict:
    """The highest temperature any sheet on file rates for a part of this board (the largest upper bound over the BOM lines'
    ranges). A model result above it is a bound, not a prediction: no part on the board is rated there, the dissipation is
    held at its published value and no heat-up of the materials is modelled. The deck standard (docs/design-review-decks.md)
    then leads with the cooling needed instead of the temperature."""
    best = None
    for lk, row in rr.items():
        if row["excluded"]:
            continue
        for l in row["limits"]:
            if l["tmax_c"] is not None and (best is None or l["tmax_c"] > best["c"]):
                best = {"c": l["tmax_c"], "sheet": l["sheet"], "page": l["page"], "line": lk}
    return best


# ---- junction rows ---------------------------------------------------------------------------------------------------
def _prim(row: dict) -> dict:
    return next(l for l in row["limits"] if l["primary"])


def _test(row: dict, k: str, lim_name: str) -> dict | None:
    c = row["cases"].get(k)
    if not c:
        return None
    return next((t for t in c["tests"] if t["limit"] == lim_name), None)


def tj_row(ref: str, row: dict, hneed: dict, hold: dict, bound: dict) -> dict:
    prim = _prim(row)
    nm = prim["name"]
    basis = "junction" if prim["kind"] == "junction" else "local temperature"
    out: dict = {"ref": ref, "mpn": row["mpn"], "value": row["value"], "typ_w": r(row["typ_w"], 4), "max_w": r(row["max_w"], 4),
                 "limit_c": prim["limit_c"], "limit_name": nm, "limit_basis": basis, "limit_sheet": prim["sheet"],
                 "limit_page": prim["page"], "term_c_per_w": r(row["term_c_per_w"], 3), "term_basis": row["term_basis"],
                 "bracketed": row["bracketed"], "flags": list(row["flags"]), "finding": tj_finding(ref),
                 "other_limits": [{"name": x["name"], "limit_c": x["limit_c"], "sheet": x["sheet"], "page": x["page"]}
                                  for x in row["limits"] if not x["primary"]]}
    for c in COOLING:
        for d in DISS:
            for a in AMBS:
                for rad in ("none", "black"):
                    t = _test(row, key(c, d, a, rad), nm)
                    suf = f"{c}_{d}_{a}" + ("" if rad == "none" else "_eps1")
                    out[f"val_{suf}"] = r(t["value_c"]) if t else None
                    cs = row["cases"].get(key(c, d, a, rad))
                    out[f"loc_{suf}"] = r(cs["t_local_c"]) if cs else None
            tv = out[f"val_{c}_{d}_{HOT}"]
            out[f"margin_{c}_{d}"] = None if tv is None else r(prim["limit_c"] - tv)
            out[f"hold_{c}_{d}"] = None if tv is None else r(prim["limit_c"] - (tv - 70.0))
            cs = row["cases"][key(c, d, HOT)]
            out[f"verdict_{c}_{d}"] = cs["verdict"]
    typ = out[f"val_{TYP_CASE[0]}_{TYP_CASE[1]}_{HOT}"]
    worst = out[f"val_{WORST_CASE[0]}_{WORST_CASE[1]}_{HOT}"]
    out["typ"], out["worst"] = typ, worst
    out["valid_c"] = bound["c"]
    out["past_validity"] = bool(worst is not None and worst > bound["c"])
    for d in DISS:
        for amb, tag in (("req_max", ""), ("goal_max", "85_")):
            out[f"h_need_{tag}{d}"] = None
            h = hneed.get(f"{amb}/{d}", {}).get(ref)
            if h is not None:
                out[f"h_need_{tag}{d}"] = h["h_needed_w_m2k"]
                out[f"h_need_{tag}{d}_reason"] = h["reason"]
    out["corner"] = (f"worst: still air, worst-case dissipation {_w(row['max_w'])}, 70 C ambient, emissivity 0 (headline): {worst:.1f} C "
                     f"{basis} against {prim['limit_c']:g} C ({nm}), margin {out['margin_still_max']:.1f} K; typical: vented, typical "
                     f"dissipation {_w(row['typ_w'])}: {typ:.1f} C, margin {out['margin_vented_typ']:.1f} K")
    return out


def _w(x) -> str:
    return "none published" if x is None else f"{x:.3g} W"


# ---- BOM rows --------------------------------------------------------------------------------------------------------
def _line_value(row: dict, k: str) -> dict:
    """The primary range's upper-side test at the hottest instance in one case: value, ref, verdict (the whole line's), bound."""
    c = row["cases"][k]
    prim = next((l for l in row["limits"] if l["primary"]), None)
    t = None
    if prim is not None:
        t = next((x for x in c["tests"] if x["id"] == f"{prim['id']}:max"), None)
    if t is not None and t.get("value_c") is not None:
        value, ref, bound = t["value_c"], t.get("ref"), bool(t.get("bound"))
    else:
        value, ref, bound = c["hottest_local_c"], c["hottest_ref"], c["hottest_ref"] is None
    fails = sorted(x["id"] for x in c["tests"] if x["verdict"] == "fail")
    return {"value": value, "ref": ref, "bound": bound, "verdict": c["verdict"], "fails": fails}


# why a named gap line is flagged, in a few words (the full text is the row's flag)
GAP_SHORT = {"ABM10-167-12.000MHZ-T3": "the sheet does not decode the -167 option: standard range tested",
             "2.54-2*8PPin": "the sheet states no operating temperature: nothing to test",
             "(15dB COUPLER)": "a coupler drawn in copper, not a purchased part: no rating exists",
             "0402WGF1503TCE": "no sheet of its own (series sheet used)", "0402WGF2002TCE": "no sheet of its own (series sheet used)"}


def _mw(x) -> str:
    return "-" if x is None else f"{x * 1e3:.1f}"


def case_reason(lk: str, row: dict, k: str) -> str:
    """Why a line is not a pass in one case, with the numbers: the failing tests at their instances, the instances that are not on
    the board file, the named gap."""
    c = row["cases"][k]
    if c["verdict"] == "pass":
        return "pass"
    bits = []
    for t in c["tests"]:
        if t["verdict"] != "fail":
            continue
        if t["id"] in ("power", "self") and "limit_w" in t:
            bits.append(f"power {t['ref']}: {_mw(t['p_w'])} mW against {_mw(t['limit_w'])} mW allowed at {t['t_local_c']:.1f} C")
        elif t["id"] == "self":
            bits.append(f"{t['ref']} body incl. self-rise {t['value_c']:.1f} C against {t['limit_c']:g} C")
        else:
            bits.append(f"{t['label']} {t['ref']}: {t['value_c']:.1f} C against {t['limit_c']:g} C")
    if c["bound_tests_fail"] and row.get("unplaced_refs"):
        bits.append(f"{', '.join(row['unplaced_refs'])} not on the board file, tested at the hottest placed part ({c['bound_local_c']:.1f} C), a bound")
    elif c["verdict"] == "flagged" and row.get("unplaced_refs") and not bits:
        bits.append(f"{', '.join(row['unplaced_refs'])} not on the board file, tested at the hottest placed part, a bound")
    if not bits and lk in GAP_SHORT:
        bits.append(GAP_SHORT[lk])
    if not bits and row["flags"]:
        bits.append("; ".join(f.split(":")[0][:80] for f in row["flags"]))
    return f"{c['verdict']}: " + "; ".join(bits)


def power_detail(row: dict, k: str) -> str:
    """The derating of the case: the instance that is worst on power, its dissipation against the allowance at its local
    temperature. A line the sheet gives no power or current rating for says so."""
    if row["power_model"] is None:
        return "no power or current rating on the sheet"
    c = row["cases"][k]
    t = next((x for x in c["tests"] if x["id"] in ("power", "self")), None)
    if t is None:
        return "no instance on the board file"
    if t["id"] == "self":
        return (f"{t['ref']}: body {_fmt(t.get('value_c'))} C incl. self-rise against {t['limit_c']:g} C" if t.get("value_c") is not None
                else f"{t['ref']}: no dissipation in power.yaml")
    if t["p_w"] is None:
        return f"{t['ref']}: no dissipation in power.yaml; {_mw(t['limit_w'])} mW allowed at {t['t_local_c']:.1f} C"
    return f"{t['ref']}: {_mw(t['p_w'])} mW against {_mw(t['limit_w'])} mW allowed at {t['t_local_c']:.1f} C"


def bom_row(lk: str, row: dict, own_refs: set[str], bound: dict) -> dict:
    prim = next((l for l in row["limits"] if l["primary"]), None)
    out: dict = {"line": lk, "mpn": row["mpn"], "values": row["values"], "family": row["family"], "n": row["n"],
                 "refs": list(row["refs"]), "placed_refs": list(row.get("placed_refs", [])),
                 "unplaced_refs": list(row.get("unplaced_refs", [])), "flags": list(row["flags"]),
                 "finding": bom_finding(lk), "owned_by_junction_rows": sorted((x for x in row["refs"] if x in own_refs), key=natural)}
    if prim is not None:
        out.update(limit_c=prim["tmax_c"], limit_lo_c=prim["tmin_c"], limit_name=prim["kind"], limit_basis=prim["basis"],
                   limit_sheet=prim["sheet"], limit_page=prim["page"])
    else:
        out.update(limit_c=None, limit_lo_c=None, limit_name=None, limit_basis=None, limit_sheet=None, limit_page=None)
    out["other_limits"] = [{"name": x["kind"], "tmin_c": x["tmin_c"], "tmax_c": x["tmax_c"], "sheet": x["sheet"], "page": x["page"]}
                           for x in row["limits"] if not x["primary"]]
    for c in COOLING:
        for d in DISS:
            for a in AMBS:
                for rad in ("none", "black"):
                    k = key(c, d, a, rad)
                    v = _line_value(row, k)
                    suf = f"{c}_{d}_{a}" + ("" if rad == "none" else "_eps1")
                    out[f"val_{suf}"] = r(v["value"])
                    out[f"ref_{suf}"] = v["ref"]
                    out[f"verdict_{suf}"] = v["verdict"]
                    out[f"fails_{suf}"] = v["fails"]
            hv = out[f"val_{c}_{d}_{HOT}"]
            out[f"margin_{c}_{d}"] = None if (hv is None or out["limit_c"] is None) else r(out["limit_c"] - hv)
    out["typ"] = out[f"val_{TYP_CASE[0]}_{TYP_CASE[1]}_{HOT}"]
    out["worst"] = out[f"val_{WORST_CASE[0]}_{WORST_CASE[1]}_{HOT}"]
    out["valid_c"] = bound["c"]
    out["past_validity"] = bool(out["worst"] is not None and out["worst"] > bound["c"])
    wref = out[f"ref_{WORST_CASE[0]}_{WORST_CASE[1]}_{HOT}"]
    tref = out[f"ref_{TYP_CASE[0]}_{TYP_CASE[1]}_{HOT}"]
    unit = "junction" if out["limit_basis"] == "junction" else "local temperature"
    where = lambda ref: f"hottest instance {ref}" if ref else "no instance on the board file: the hottest placed part's temperature as a bound"
    lim = ("no temperature range on file" if out["limit_c"] is None
           else f"against {out['limit_c']:g} C ({out['limit_name']})")
    mg = lambda m: "" if m is None else f", margin {m:.1f} K"
    out["corner"] = (f"worst: still air, worst-case dissipation, 70 C ambient, emissivity 0 (headline): {where(wref)}, {out['worst']:.1f} C {unit} "
                     f"{lim}{mg(out['margin_still_max'])}; typical: vented, typical dissipation: {where(tref)}, {out['typ']:.1f} C"
                     f"{mg(out['margin_vented_typ'])}")
    # the cold side: the coldest instance at the -40 C goal ambient against the lower limit, typical dissipation, both cooling cases
    for c in COOLING:
        out[f"cold_goal_{c}_c"] = None
        if prim is not None and prim["tmin_c"] is not None:
            t = next((x for x in row["cases"][key(c, "typ", "goal_min")]["tests"] if x["id"] == f"{prim['id']}:min"), None)
            out[f"cold_goal_{c}_c"] = r(t["value_c"]) if t and t.get("value_c") is not None else None
    out["cold_goal_c"] = out["cold_goal_vented_c"]
    # the power or current derating test, where the sheet gives one (worst instance, headline hot cases)
    pw = {}
    for c in COOLING:
        for d in DISS:
            cs = row["cases"][key(c, d, HOT)]
            t = next((x for x in cs["tests"] if x["id"] in ("power", "self")), None)
            pw[f"{c}_{d}"] = None if t is None else {"verdict": t["verdict"], **({"margin_w": r(t["margin_w"], 5)} if "margin_w" in t else {}),
                                                     **({"margin_k": r(t["margin_k"])} if "margin_k" in t else {})}
    out["power_tests"] = pw
    kw, kt = key(*WORST_CASE), key(*TYP_CASE)
    out["reason_still_max"], out["reason_vented_typ"] = case_reason(lk, row, kw), case_reason(lk, row, kt)
    out["power_still_max"], out["power_vented_typ"] = power_detail(row, kw), power_detail(row, kt)
    return out


# ---- the rows and the tables ---------------------------------------------------------------------------------------------
def build_rows(w: dict, hneed: dict) -> dict[str, dict]:
    jr, rr = w["jr"], w["rr"]
    bound = validity_bound(rr)
    hold = {(c, d): J.max_ambient_for_limits(jr, c, d) for c in COOLING for d in DISS}
    refs = junction_refs(jr)
    rows = {}
    for ref in refs:
        rows[tj_id(ref)] = tj_row(ref, jr[ref], hneed, hold, bound)
        for c in COOLING:
            for d in DISS:
                v = hold[(c, d)].get(ref)
                rows[tj_id(ref)][f"hold_amb_{c}_{d}"] = None if v is None else r(v)
    own = set(refs)
    for lk, row in rr.items():
        if row["excluded"]:
            continue
        rows[bom_id(lk)] = bom_row(lk, row, own, bound)
    return rows


def _fmt(x, n: int = 1, none: str = "-") -> str:
    """A number for a table cell, with the true minus sign (U+2212) so a column never breaks a negative number after its hyphen."""
    return none if x is None else f"{x:.{n}f}".replace("-", "\u2212")


def _pair(a, b, n: int = 1) -> str:
    """Two values of one case pair, typical / worst case, in one cell."""
    return f"{_fmt(a, n)} / {_fmt(b, n)}"


def _hneed(row: dict, tag: str = "") -> str:
    """The film coefficient that holds the limit, typical / worst-case dissipation; 'air cannot' where no coefficient does."""
    cell = []
    for d in DISS:
        v = row.get(f"h_need_{tag}{d}")
        cell.append(_fmt(v, 1) if v is not None else ("no h holds" if row.get(f"h_need_{tag}{d}_reason") else "-"))
    return " / ".join(cell)


def _tj_table_row(row: dict) -> dict:
    return {"ref": row["ref"], "part": breakable(row["mpn"]), "p_w": f"{_fmt(row['typ_w'], 3)} / {_fmt(row['max_w'], 3)}",
            "limit": f"{row['limit_c']:g} " + ("Tj" if row["limit_basis"] == "junction" else "local"),
            "h70": _hneed(row), "h85": _hneed(row, "85_"),
            "still": _pair(row["val_still_typ_req_max"], row["val_still_max_req_max"]),
            "vent": _pair(row["val_vented_typ_req_max"], row["val_vented_max_req_max"]),
            "vent_eps1": _pair(row["val_vented_typ_req_max_eps1"], row["val_vented_max_req_max_eps1"]),
            "m_still": _pair(row["margin_still_typ"], row["margin_still_max"]),
            "m_vent": _pair(row["margin_vented_typ"], row["margin_vented_max"]),
            "verdict": f"{row['verdict_still_max']} / {row['verdict_vented_typ']}"}


def _amb_table(row: dict) -> list[dict]:
    out = []
    for a in AMBS:
        out.append({"ref": row["ref"], "ambient": AMB_LABEL[a],
                    "still_typ": _fmt(row[f"val_still_typ_{a}"]), "still_max": _fmt(row[f"val_still_max_{a}"]),
                    "vent_typ": _fmt(row[f"val_vented_typ_{a}"]), "vent_max": _fmt(row[f"val_vented_max_{a}"]),
                    "local_still_typ": _fmt(row[f"loc_still_typ_{a}"]), "local_vent_typ": _fmt(row[f"loc_vented_typ_{a}"])})
    return out


def _bom_table_row(row: dict) -> dict:
    return {"line": breakable(row["mpn"] or row["values"][0]), "family": row["family"], "n": row["n"],
            "range": "none on file" if row["limit_c"] is None else (f"{row['limit_lo_c']:g} to {row['limit_c']:g}" + (" Tj" if row["limit_basis"] == "junction" else "")),
            "still": _pair(row["val_still_typ_req_max"], row["val_still_max_req_max"]),
            "vent": _pair(row["val_vented_typ_req_max"], row["val_vented_max_req_max"]),
            "vent_eps1": _pair(row["val_vented_typ_req_max_eps1"], row["val_vented_max_req_max_eps1"]),
            "m_still": _pair(row["margin_still_typ"], row["margin_still_max"]),
            "m_vent": _pair(row["margin_vented_typ"], row["margin_vented_max"]),
            "hot": row[f"ref_{WORST_CASE[0]}_{WORST_CASE[1]}_{HOT}"] or "bound",
            "cold": f"{_fmt(row['cold_goal_still_c'])} / {_fmt(row['cold_goal_vented_c'])}",
            "verdict": f"{row['verdict_still_max_req_max']} / {row['verdict_vented_typ_req_max']}"}


def _why_table_row(row: dict) -> dict:
    """Per line: the derating of the power or current rating where the sheet gives one, and the reason for each case that is not a pass."""
    return {"line": breakable(row["mpn"] or row["values"][0]), "n": row["n"],
            "power_still": row["power_still_max"], "power_vent": row["power_vented_typ"],
            "why_still": row["reason_still_max"], "why_vent": row["reason_vented_typ"]}


def cases_table(w: dict) -> list[dict]:
    """The heat balance of the eight headline cases (70 C, emissivity 0) beside the emissivity-1 bracket."""
    by = {c["key"]: c for c in w["res"]["cases"]}
    out = []
    for d in DISS:
        for c in COOLING:
            a, b = by[key(c, d)], by[key(c, d, HOT, "black")]
            out.append({"cooling": f"{c} ({a['h_w_m2k']:g} W/m2K per face)", "dissipation": d, "q_w": f"{a['q_in_w']:.2f}",
                        "mean": f"{a['mean_rise_k']:.1f}", "max": f"{a['max_rise_k']:.1f}", "hot": f"{a['hottest_part']} {a['hottest_local_c']:.1f}",
                        "mean_eps1": f"{b['mean_rise_k']:.1f}", "max_eps1": f"{b['max_rise_k']:.1f}",
                        "rad_w_eps1": f"{b['rad_out_w']:.2f}",
                        "closed": f"{PL.closed_form_mean_rise(a['q_in_w'], w['res']['area_m2'], a['h_w_m2k']):.1f}"})
    return out


KEY_PARTS = ["U30", "U14", "U45", "U8", "U39", "U17"]


def ambient_tables(w: dict, rows: dict[str, dict]) -> dict:
    """The other ambients (0, 25, -40 and 85 C), still air and vented side by side: the key parts' junction temperatures, the number
    of BOM lines outside their range, and the FPGA and PA with the highest ambient that holds their limit and the cooling needed."""
    key_rows = []
    for ref in KEY_PARTS:
        row = rows.get(tj_id(ref))
        if row is None:
            continue
        for c in COOLING:
            d = {"part": f"{ref} {c}", "limit": f"{row['limit_c']:g}"}
            for a in AMBS:
                d[a] = _pair(row[f"val_{c}_typ_{a}"], row[f"val_{c}_max_{a}"])
            key_rows.append(d)
    counts = []
    summ = R.summary(w["rr"])
    n_rated = summ[key("still", "typ")]["n_lines"]
    for a in AMBS:
        d = {"ambient": AMB_LABEL[a], "rated": str(n_rated)}
        for c in COOLING:
            for dd in DISS:
                d[f"{c}_{dd}"] = str(summ[key(c, dd, a)]["n_fail"])
        d["vented_typ_eps1"] = str(summ[key("vented", "typ", a, "black")]["n_fail"])
        d["still_typ_eps1"] = str(summ[key("still", "typ", a, "black")]["n_fail"])
        counts.append(d)
    hold = []
    for ref in ("U30", "U14"):
        row = rows.get(tj_id(ref))
        if row is None:
            continue
        hold.append({"part": ref, "limit": f"{row['limit_c']:g}",
                     "hold_typ": f"{_fmt(row['hold_amb_still_typ'])} / {_fmt(row['hold_amb_vented_typ'])}",
                     "hold_max": f"{_fmt(row['hold_amb_still_max'])} / {_fmt(row['hold_amb_vented_max'])}",
                     "h70": _hneed(row), "h85": _hneed(row, "85_")})
    return {"ambient_key_parts": key_rows, "ambient_line_counts": counts, "ambient_hold": hold}


def build_tables(w: dict, rows: dict[str, dict]) -> dict:
    tables = {"cases": cases_table(w)}
    jr_cards = {cid: [r_ for r_ in refs if tj_id(r_) in rows] for cid, _t, refs in TJ_CARDS}
    for cid, _t, refs in TJ_CARDS:
        tables[f"tj_{cid}"] = [_tj_table_row(rows[tj_id(x)]) for x in jr_cards[cid]]
        tables[f"tj_{cid}_ambient"] = [t for x in jr_cards[cid] for t in _amb_table(rows[tj_id(x)])]
    for cid, _t, keys in bom_cards(w["rr"]):
        tables[cid] = [_bom_table_row(rows[bom_id(k)]) for k in keys]
        tables[f"{cid}_why"] = [_why_table_row(rows[bom_id(k)]) for k in keys]
    tables["excluded_lines"] = [{"line": k, "n": row["n"], "refs": ", ".join(sorted(row["refs"], key=natural)), "reason": row["excluded"]}
                                for k, row in sorted(w["rr"].items()) if row["excluded"]]
    tables.update(ambient_tables(w, rows))
    return tables


def summary(rows: dict[str, dict], rr: dict | None = None) -> dict:
    tj = {k: v for k, v in rows.items() if k.startswith("tj_")}
    bom = {k: v for k, v in rows.items() if k.startswith("bom_")}
    out = {"junction_rows": len(tj), "bom_rows": len(bom)}
    if rr is not None:
        b = validity_bound(rr)
        out["validity_bound_c"] = b["c"]
        out["validity_bound_sheet"] = f"{b['sheet']} p{b['page']} ({b['line']})"
        s = R.summary(rr)
        for a in AMBS:
            for c in COOLING:
                for d in DISS:
                    out[f"lines_failing_{c}_{d}_{a}"] = s[key(c, d, a)]["n_fail"]
        out["lines_rated"] = s[key("still", "typ")]["n_lines"]
    return out
