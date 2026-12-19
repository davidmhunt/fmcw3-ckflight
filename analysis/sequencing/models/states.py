"""SEQ-07: the table of safe powered states for `bringup` (`brd-03` step 8): every meaningful partial state of the 2-RX board, judged safe, unsafe or not screened, each with the evaluation rows behind it.

Why this enumeration. The board has ten regulator outputs (U17 1V0, U18 3V8, U19 5V6, U21 10V, U20 3V0, U39 ADC_3V0, U22 5V, U23 1V8, U24 3V3A, U25 3V3D), which make 397 combinations (396 with 12 V on, `count_consistent`) that respect the input
chain (an output needs its input rail: 12 V feeds U17, U18, U19, U21; 3V8 feeds U20, U39, U23, U24, U25; 5V6 feeds U22; `PU.BUCKS`, `PU.FIXED_LDOS`, `PU.ADJ_LDOS`), 1024 with no rule. A bring-up procedure does not switch
ten outputs separately: it switches the rails of one job together. The unit here is the GROUP, taken from what each rail feeds (supply_noise `pin_ripple` entries, `inputs.PIN_RIPPLE_RAIL`):

  D  the digital side: 1V0 (FPGA VCCINT, VCCBRAM), 1V8 (VCCAUX), 3V3D (VCCO, FT2232H, clock, flash). The three are a chain by construction: U50 (senses 1V0) holds U23 EN low, the U23 power-good and U51 (senses 1V8)
     hold the U25 EN net low (netlist, `inputs.enable_chain`), so the digital side has four depths: 0 none, 1 {1V0}, 2 {1V0, 1V8}, 3 all three. As built, depth 1 is reached by holding the U23 EN net low and
     depth 2 by holding the U25 EN (the power-good net) low; depth 3 is the normal state. No other enable can be held as built: the bucks, U21, U22 (EN on 5V6), U24, U20 and U39 enable from their own input rail.
  A  the analogue side: 3V3A (PLL U1 AVDD, IF amplifier U45) and ADC_3V0 (LTC2292 U8 VDD)
  R  the RF side: 3V0 (VCO, splitters, LO amplifier: U9, U10, U11, U13, U16) and 10V (tune amplifier U7)
  P  the PA and mixer supplies: 5V6 and 5V (PA U14, mixer U29, PLL charge pump U1 VP)
12 V is on whenever a group is on, 3V8 whenever D, A or R is on. 4 depths x 2 x 2 x 2 = 32 combinations, less the one with every group off (that is `off`): 31 powered states, plus `off` (nothing connected) and `usb` (USB plugged, 12 V off): 33 (`build_states()`, tested). That includes the states the bring-up
procedure would use: each group alone, digital-only, RF-only, PA-only, the sides together, 12 V with each held enable, USB-only. A state other than the three as-built ones (depth 1 to 3 with A, R and P on) needs a bench
supply on the group's rails with the other regulators absent, or their outputs unfitted: `reach` says which.

How a state is judged. Three kinds of evidence, each a row of SEQ-01 to SEQ-06 (`sim/survey.json`), never a number of this module:
  sit    (the verdict of the state) the settled value of each rail as built (SEQ-01 `seq01_final_*`) and the cross-rail checks of SEQ-04 (`models/cross_rail.py` `CHECKS`, with their sheet limits) applied to the STATIC state at two sets of rails, each judged by the
         same rule as the rows (`judge_static`: the margin to the limit, a margin under 10 % is Marginal, below zero a Gap): `typ` the power.yaml typical set points, `worst` the rated-bound corner (the driver at its highest, the receiver at its lowest rail). A driven pin sits at its driver's rail
         (A-HIGH: the FPGA's unconfigured pins are pulled up to 3V3D, P30), an off rail is 0 V. The rows `seq04_<id>_up` are the check's row (transient maxima of the same pair; the state is the longest-lived case of the same level difference). The verdict of a check is the worse of its two:
         within the limit by 10 % or more is safe; Marginal (a state at the limit, 0 % margin included) is NOT SCREENED (not shown safe); beyond the limit with the receiver's rail off: UNSAFE when the pin has no clamp-current rating on file, NOT SCREENED when it has a rating or no limit on file
         or the limit is a recommendation only; beyond the limit with BOTH rails on: NOT SCREENED (under A-HIGH a driven pin at its rail is the pessimistic reading of a pin that sits at its signal level in operation; the SEQ-04 row rates it Gap, so the state is never called safe).
A row is judged by `judge_row`: a limit exceeded with no flag is unsafe; a row with a flag (its model is outside its validity, the pin has no rating, the path is assumed, or it was not evaluated) is not screened; a margin under
10 % (Marginal) is not screened (a state at the limit is not shown safe); a row with no limit is information and does not judge. The verdict of a state is its `sit` verdict; enter, leave, dip and usb are separate columns (a state can be safe to sit in and not screened to enter). No state is safe by default: a state with no
evidence row is `not screened`.
"""
from __future__ import annotations

from typing import Any

from analysis.sequencing import inputs as IN
from analysis.sequencing import parts_seq as P
from analysis.sequencing.models import cross_rail as CR
from analysis.sequencing.models import powerup as PU

GROUPS = {"D": ("1V0", "1V8", "3V3D"), "A": ("3V3A", "ADC_3V0"), "R": ("3V0", "10V"), "P": ("5V6", "5V")}
GROUP_WHAT = {"D": "digital side (FPGA, FT2232H, clock, flash)", "A": "analogue side (PLL, IF amplifier, ADC)", "R": "RF side (VCO, splitters, LO amplifier, tune amplifier)", "P": "PA and mixer supplies"}
DEPTH = {0: (), 1: ("1V0",), 2: ("1V0", "1V8"), 3: ("1V0", "1V8", "3V3D")}
INPUT_OF = {**{r: "12V" for r in ("1V0", "3V8", "5V6", "10V")}, "3V0": "3V8", "ADC_3V0": "3V8", "3V3A": "3V8", "1V8": "3V8", "3V3D": "3V8", "5V": "5V6"}
REG_OF = {"1V0": "U17", "3V8": "U18", "5V6": "U19", "10V": "U21", "3V0": "U20", "ADC_3V0": "U39", "5V": "U22", "1V8": "U23", "3V3A": "U24", "3V3D": "U25"}
RANK = {"safe": 0, "not screened": 1, "unsafe": 2}


def judge_row(r: dict) -> tuple[str, str]:
    """(verdict, why) of one survey row: `safe`, `unsafe`, `not screened` or `information` (no limit: it does not judge)."""
    if r["method"] == "not evaluated":
        return "not screened", "the row was not evaluated"
    if r["limit"] is None or r["margin"] is None:
        return ("not screened", "no usable result: " + r["out_of_range"]) if r["out_of_range"] else ("information", "no limit on file")
    if r["out_of_range"]:
        return "not screened", "flagged: " + r["out_of_range"]
    if r["margin"] < 0:
        if r["limit_role"] == "reference":
            return "not screened", "outside a recommendation (no failure stated by the sheet)"
        return "unsafe", f"limit exceeded by {-r['margin']:.4g} {r['unit']}"
    if r["status"] == "Marginal":
        return "not screened", "marginal (margin under 10 % of the limit): not shown safe"
    return "safe", "within the limit"


def worst(vs) -> str:
    vs = [v for v in vs if v in RANK]
    return max(vs, key=lambda v: RANK[v]) if vs else "not screened"


def v_of(rail: str, on: set, case: str = "typ") -> float:
    """Voltage of a rail in a state: 0 when off; on: `typ` the power.yaml nominal, `hi` / `lo` the highest / lowest value of its rated-bound band."""
    if rail not in on:
        return 0.0
    return IN.rail_v(rail)["nom"] if case == "typ" else IN.rail_v(rail, "rated_bound")["max" if case == "hi" else "min"]


def supply_chain(on: set) -> set:
    """Rails that must be on for the given outputs, from the regulator input chain (12V, 3V8, 5V6)."""
    out = set(on)
    for r in list(on):
        i = INPUT_OF.get(r)
        while i and i not in out:
            out.add(i)
            i = INPUT_OF.get(i)
    return out


def judge_static(diff: float, limit: float) -> tuple[str, float, float | None]:
    """(status, margin, margin as a share of the limit) of a static level difference, by the rule of `views._judge`: a margin below zero is a Gap, under 10 % of the limit Marginal, else Meets."""
    margin = limit - diff
    rel = None if not limit else 100.0 * margin / abs(limit)
    if margin < 0:
        return "Gap", margin, rel
    return ("Marginal" if rel is not None and rel < 10.0 else "Meets"), margin, rel


def _check_one(c: dict, diff: float, both_on: bool, rcv_off: bool) -> dict:
    """Verdict of one check at one set of rails (see the module docstring)."""
    if diff <= 1e-9:
        return {"diff_v": diff, "status": "Meets", "margin_v": None, "verdict": "safe", "why": "no level difference (the driver's rail is off or not above the receiver's)"}
    if c["kind"] == "unrated":
        return {"diff_v": diff, "status": "No limit", "margin_v": None, "verdict": "not screened", "why": "a level difference with no rating on file: " + c["no_clamp"]}
    status, margin, rel = judge_static(diff, c["limit"])
    d = {"diff_v": diff, "status": status, "margin_v": margin, "margin_pct": rel}
    if status == "Meets":
        d.update(verdict="safe", why=f"{diff:.3g} V against {c['limit']:g} V allowed" + (f" ({rel:.0f} % margin)" if rel is not None else ""))
    elif status == "Marginal":
        d.update(verdict="not screened", why=f"{diff:.3g} V against {c['limit']:g} V allowed: margin {margin * 1e3:.0f} mV ({rel:.1f} % of the limit), Marginal by the rule of the rows; a state at the limit is not shown safe")
    elif both_on:
        d.update(verdict="not screened", why=f"both rails on: {diff:.3g} V over against {c['limit']:g} V allowed under A-HIGH, which the row seq04_{c['id']}_up rates a Gap; the pin sits at its signal level in operation, so the state is not called unsafe, and it is not shown safe")
    elif c["kind"] == "abs":
        d.update(verdict="unsafe", why=f"{diff:.3g} V against the pin's own {c['limit']:g} V")
    elif "no absolute maximum" in (c.get("no_clamp") or ""):
        d.update(verdict="not screened", why=f"{diff:.3g} V over against a recommended control level only: " + c["no_clamp"])
    elif c.get("clamp_ma") is not None:
        d.update(verdict="not screened", why=f"{diff:.3g} V over against {c['limit']:g} V; the pin has a clamp-current rating of {c['clamp_ma']:g} mA, but the series resistance that would bound the current is not in the netlist")
    else:
        d.update(verdict="unsafe", why=f"{diff:.3g} V over the receiving rail against {c['limit']:g} V allowed (the sheet's limit), no clamp-current rating on file: " + c["no_clamp"])
    return d


def static_checks(on: set) -> list[dict]:
    """The SEQ-04 checks applied to a static state at the typical and at the worst rails: level difference of a driven pin against its limit, judged like the rows (`judge_static`)."""
    out = []
    for c in CR.CHECKS:
        row = f"seq04_{c['id']}_up"
        both_on = bool(c["rcv"]) and c["rcv"] in on and c["drv"] in on
        res = {}
        if c.get("only_rcv_off") and c["rcv"] in on:          # VTUNE with VCC down is the case of the check; with 3V0 up the pin is in normal operation (its own limit is the check tune_abs)
            ok = {"diff_v": 0.0, "status": "Not applicable", "margin_v": None, "verdict": "safe", "why": f"{c['rcv']} is up: the check is VTUNE with {c['rcv']} down; with it up the pin is in normal operation (its own limit is the check {c['id'].split('_')[0]}_abs)"}
            out.append({"id": c["id"], "row": row, "drv": c["drv"], "rcv": c["rcv"], "diff_v": 0.0, "diff_typ_v": 0.0, "limit_v": c["limit"], "kind": c["kind"], "src": c["src"], "what": c["what"], "typ": ok, "worst": ok, "verdict": "safe", "why": ok["why"]})
            continue
        for case, (dc, rc) in (("typ", ("typ", "typ")), ("worst", ("hi", "lo"))):
            vd = v_of(c["drv"], on, dc)
            vr = v_of(c["rcv"], on, rc) if c["rcv"] else 0.0
            diff = vd - vr if c["kind"] != "abs" else vd
            res[case] = _check_one(c, diff, both_on, bool(c["rcv"]) and c["rcv"] not in on)
        v = worst([res["typ"]["verdict"], res["worst"]["verdict"]])
        w = res["typ"] if RANK[res["typ"]["verdict"]] >= RANK[res["worst"]["verdict"]] else res["worst"]
        out.append({"id": c["id"], "row": row, "drv": c["drv"], "rcv": c["rcv"], "diff_v": res["worst"]["diff_v"], "diff_typ_v": res["typ"]["diff_v"], "limit_v": c["limit"], "kind": c["kind"], "src": c["src"], "what": c["what"],
                    "typ": res["typ"], "worst": res["worst"], "verdict": v, "why": f"typical rails: {res['typ']['why']}; worst rails: {res['worst']['why']}" if res["typ"]["why"] != res["worst"]["why"] else w["why"]})
    return out


def rows_for(on: set, built: bool) -> dict[str, list[str]]:
    """Survey row ids behind a state: enter (as built only), leave, dip, usb."""
    ids: dict[str, list[str]] = {"sit": [], "enter": [], "leave": [], "dip": [], "usb": []}
    if built:
        for r in (x for x in PU.NODE if x in on and x in REG_OF):
            ids["sit"].append(f"seq01_final_{r.lower()}")
        for r in ("1V0", "1V8", "3V3D"):
            if r in on:
                ids["enter"] += [f"seq01_ramp_max_{r.lower()}", f"seq01_ramp_min_{r.lower()}", f"seq01_os_{r.lower()}"]
        if "ADC_3V0" in on:
            ids["enter"] += ["seq01_os_adc_3v0"]
        if "1V0" in on:
            ids["enter"] += ["seq02_u50_release", "seq02_u50_release_ambient", "seq01_u23_release"]
        if "1V8" in on:
            ids["enter"] += ["seq01_order_aux", "seq01_en_por", "seq02_u51_release", "seq02_u51_release_ambient", "seq01_u25_enable"]
        if "3V3D" in on:
            ids["enter"] += ["seq01_order_vcco", "seq01_vcco_aux"]
    for r in (x for x in PU.NODE if x in on and x in REG_OF):
        ref = REG_OF[r].lower()
        ids["leave"].append(f"seq03_oi_{ref}")
        if REG_OF[r] in ("U22", "U23", "U24"):
            ids["leave"].append(f"seq03_adj_{ref}")
    if {"1V0", "1V8", "3V3D"} <= on:
        ids["leave"] += ["seq03_order_int", "seq03_order_aux", "seq03_vcco_aux"]
    if on:
        ids["leave"] += ["seq03_final"]
        ids["dip"] += ["seq06_final", "seq06_cfg_len"] if {"1V0", "1V8"} & on else ["seq06_final"]
    for r in ("1V0", "1V8", "3V3D", "ADC_3V0"):
        if r in on:
            ids["dip"].append(f"seq06_os_{r.lower()}")
    for r in ("1V0", "1V8", "3V3D"):
        if r in on:
            ids["dip"].append(f"seq06_ramp_{r.lower()}")
    if "3V3D" not in on:
        ids["usb"] = ["seq05_pin_voc", "seq05_inject", "seq05_3v3d_level", "seq05_dm_dp"]
    else:
        ids["usb"] = ["seq05_pin_voc", "seq05_dm_dp"]
    return ids


def count_consistent() -> tuple[int, int]:
    """(combinations of the ten outputs whose inputs are all on, of which with 12 V on): every output needs its input rail on (`INPUT_OF`); with 12 V off nothing is on."""
    outs = list(REG_OF)
    n12 = 0
    for m in range(1 << len(outs)):
        on = {r for i, r in enumerate(outs) if m >> i & 1}
        if all(INPUT_OF[r] in on or INPUT_OF[r] == "12V" for r in on):
            n12 += 1
    return n12 + 1, n12


def build_states() -> list[dict]:
    states = []
    states.append({"id": "off", "name": "off: 12 V off, USB unplugged", "depth": None, "groups": [], "on": set(), "reach": "nothing connected", "built": False})
    states.append({"id": "usb", "name": "USB only: 12 V off, USB plugged", "depth": None, "groups": [], "on": set(), "reach": "USB cable plugged with 12 V off", "built": False, "usb_plugged": True})
    for d in (0, 1, 2, 3):
        for a in (0, 1):
            for r in (0, 1):
                for p in (0, 1):
                    if not (d or a or r or p):
                        continue
                    outs = set(DEPTH[d]) | (set(GROUPS["A"]) if a else set()) | (set(GROUPS["R"]) if r else set()) | (set(GROUPS["P"]) if p else set())
                    on = supply_chain(outs)
                    tag = f"D{d}" + ("A" if a else "") + ("R" if r else "") + ("P" if p else "")
                    built = bool(d >= 1 and a and r and p)
                    gs = [g for g, on_g in (("D", d), ("A", a), ("R", r), ("P", p)) if on_g]
                    if built:
                        reach = {1: "as built: 12 V on with the U23 EN net held low", 2: "as built: 12 V on with the U25 EN (U23 power-good) net held low", 3: "as built: 12 V on, nothing held (the normal state)"}[d]
                    else:
                        reach = "bench supply on the rails of the group(s) with the other regulators absent or unfitted (a bring-up option, not reachable by 12 V alone)"
                    name = {0: "no digital side", 1: "digital side to 1V0", 2: "digital side to 1V8", 3: "digital side complete"}[d]
                    side = [GROUP_WHAT[g].split(" (")[0] for g in "ARP" if g in gs]
                    name = name + ("; " + ", ".join(side) if side else "")
                    states.append({"id": tag, "name": name, "depth": d, "groups": gs, "on": on, "reach": reach, "built": built})
    return states


def residue_text(removal: dict | None) -> str:
    """What is left charged after a 12 V removal run, from the removal summary: the rails above 20 mV at the end of the run and why (own charge of a rail whose load stops at its lockout, or the 12 V node shared with 10V)."""
    if not removal or not removal["final"]["held"]:
        return "the removal rows (seq03_final, seq03_tail_12v) say what is left charged"
    from analysis.sequencing.models import removal as RM
    by: dict[str, list] = {}
    for corner, rr in removal["final"]["held"].items():
        for rail, v in rr.items():
            by.setdefault(rail, []).append((corner, v, RM.hold_cause(corner, rail)))
    parts = []
    for rail, xs in by.items():
        lo, hi = min(v for _, v, _ in xs), max(v for _, v, _ in xs)
        why = "its own charge (its load stops at its lockout, style h, and nothing else discharges it)" if {c for _, _, c in xs} == {"own_charge"} else "shared with the 12 V node (adapter capacitance or held loads, SQ4)"
        parts.append(f"{rail} {lo:.2f} to {hi:.2f} V in {len(xs)} corner(s): {why}")
    return "after a removal some rails stay charged to the end of the run (2 s): " + "; ".join(parts)


def analyse(rows: dict, removal: dict | None = None) -> dict[str, Any]:
    """The table: per state its static checks, the rows behind enter, leave, dip and usb, and the verdicts."""
    table = []
    for s in build_states():
        on = s["on"]
        outs = {r for r in on if r in REG_OF and r not in ("12V",)}
        st: dict[str, Any] = {k: v for k, v in s.items() if k != "on"}
        st["rails_on"] = sorted(on, key=lambda r: list(PU.NODE).index(r) if r in PU.NODE else 99)
        st["rails_off"] = sorted((set(REG_OF) - on), key=lambda r: list(PU.NODE).index(r) if r in PU.NODE else 99)
        chk = static_checks(on)
        ids = rows_for(on, s["built"])
        sj = [{"row": i, "verdict": judge_row(rows[i])[0], "why": judge_row(rows[i])[1]} for i in ids["sit"]]
        st["sit"] = {"checks": chk, "rows": sj, "verdict": worst([c["verdict"] for c in chk] + [j["verdict"] for j in sj if j["verdict"] != "information"]),
                     "verdict_typ": worst([c["typ"]["verdict"] for c in chk] + [j["verdict"] for j in sj if j["verdict"] != "information"]), "verdict_worst": worst([c["worst"]["verdict"] for c in chk] + [j["verdict"] for j in sj if j["verdict"] != "information"])}
        for k in ("enter", "leave", "dip"):
            js = []
            for i in ids[k]:
                v, why = judge_row(rows[i])
                js.append({"row": i, "verdict": v, "why": why})
            judged = [j for j in js if j["verdict"] != "information"]
            st[k] = {"rows": js, "verdict": (worst(j["verdict"] for j in judged) if judged else ("not screened" if k != "enter" or s["built"] else "n/a")) if on else "n/a"}
        if s["built"] is False:
            st["enter"] = {"rows": [], "verdict": "n/a", "why": "no regulator start: the state is supplied from a bench supply or is not powered"}
        js = []
        for i in ids["usb"]:
            v, why = judge_row(rows[i])
            if "3V3D" in on:
                v = "safe" if rows[i]["margin"] is not None and rows[i]["margin"] >= 0 else v
                why = ("VCCIO and VPHY powered: the sheet's rating applies" + ("; marginal (under 10 %)" if rows[i]["status"] == "Marginal" else "")) if v == "safe" else why
            js.append({"row": i, "verdict": v, "why": why})
        judged = [j for j in js if j["verdict"] != "information"]
        st["usb_plugged"] = {"rows": js, "verdict": worst(j["verdict"] for j in judged)}
        if s["id"] == "off":
            st["sit"] = {"checks": [], "verdict": "safe", "rows": [], "why": "nothing powered: no level on any pin"}
            lf = judge_row(rows["seq03_final"])
            st["leave"] = {"rows": [{"row": "seq03_final", "verdict": lf[0], "why": lf[1]}, {"row": "seq03_tail_12v", "verdict": judge_row(rows["seq03_tail_12v"])[0], "why": judge_row(rows["seq03_tail_12v"])[1]}], "verdict": lf[0]}
            st["dip"] = {"rows": [], "verdict": "n/a"}
            st["verdict"] = "safe"
            st["verdict_why"] = "no rail is powered and no pin has a level; " + residue_text(removal) + "; that residue is judged in the `leave` column"
        elif s["id"] == "usb":
            st["sit"] = {"checks": [], "verdict": st["usb_plugged"]["verdict"], "rows": js, "why": "12 V off, VBUS the only source: SEQ-05"}
            st["leave"] = {"rows": [], "verdict": "n/a"}
            st["dip"] = {"rows": [], "verdict": "n/a"}
            st["verdict"] = st["usb_plugged"]["verdict"]
            st["verdict_why"] = "the rows of SEQ-05: " + ", ".join(f"{j['row']} {j['verdict']}" for j in js)
        else:
            st["verdict"] = st["sit"]["verdict"]
            bad = [c["id"] for c in chk if c["verdict"] == st["verdict"] and st["verdict"] != "safe"] + [j["row"] for j in sj if j["verdict"] == st["verdict"] and st["verdict"] != "safe"]
            st["verdict_why"] = ("every static cross-rail check safe at the typical and at the worst rails" + ("; every settle row safe" if s["built"] else "")) if st["verdict"] == "safe" else f"{st['verdict']} (typical rails {st['sit']['verdict_typ']}, worst rails {st['sit']['verdict_worst']}): " + ", ".join(bad[:8]) + (" ..." if len(bad) > 8 else "")
        st["evidence"] = sorted({r for k in ("enter", "leave", "dip") for r in (j["row"] for j in st[k]["rows"])} | {c["row"] for c in chk if c["diff_v"] > 1e-9} | {j["row"] for j in js} | {j["row"] for j in sj})
        table.append(st)
    cnt = {v: sum(1 for t in table if t["verdict"] == v) for v in RANK}
    return {"states": table, "summary": {"n": len(table), "n_powered": sum(1 for t in table if t["rails_on"]), **{k.replace(" ", "_"): v for k, v in cnt.items()}, "n_built": sum(1 for t in table if t["built"]), "n_outputs": len(REG_OF),
                                        "n_built_unsafe": sum(1 for t in table if t["built"] and t["verdict"] == "unsafe"), "n_built_unsafe_typ": sum(1 for t in table if t["built"] and t["sit"]["verdict_typ"] == "unsafe"),
                                        "n_built_unsafe_worst": sum(1 for t in table if t["built"] and t["sit"]["verdict_worst"] == "unsafe"), "built_ids": [t["id"] for t in table if t["built"]],
                                        "n_chain_consistent": count_consistent()[0], "n_chain_consistent_12v": count_consistent()[1], "n_raw": 2 ** len(REG_OF), "groups": {g: list(r) for g, r in GROUPS.items()}}}
