"""Coverage rows for `analysis/rf_chain/` (steps 4 to 6 of `brd-04`: RFC-01, RFC-02, RFC-03, RFC-05, RFC-06, RFC-11).

Every number comes from a model's own output (`models/cascade.py`, `bias.py`, `receive.py`); nothing is typed here except limits that no
model owns, each with its sheet page or requirement in `limit_kind`. `META` is the human-facing text of each row; `coverage_yaml()` writes
`coverage.yaml` from it (`survey.py --coverage`) and a test keeps the committed file equal to it.

Rows that need the Z1 coupler EM run say "EM run not cached" when `sim/em/` holds no result for the current board (`not evaluated`, with
the finding the number would settle): no value is invented. RFC-04, 07, 08, 09, 10 and 12 come with later steps.
"""
from __future__ import annotations

import math
from typing import Any

from analysis.rf_chain.models import bias as B
from analysis.rf_chain.models import cascade as K
from analysis.rf_chain.models import common as C
from analysis.rf_chain.models import receive as R

CASEW = C.CASE_WORDS
NOEM = "EM run not cached (sim/em/ has no result for the current board and stackup): the coupler Z1 through loss is not available, no value is invented"
BEYOND = ("Local temperatures are beyond the range the sheets characterise (thermal.yaml is pessimistic: convection only, T9 and P9); "
          "each table is read at the edge of its range, never extrapolated. ")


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


def _corner(q: dict) -> str:
    ph = ", ".join(f"{p:.0f}" for p in q["phases_deg"])
    return f"{q['f_ghz']:.1f} GHz, {CASEW[q['case']]}, reflection phases (VCO, pad in, pad out, PLL pin, Z1 port) {ph} deg"


def build_rows(a: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    k, b, rx = a["cascade"], a["bias"], a["receive"]
    rows: dict[str, dict[str, Any]] = {}
    meta: list[dict[str, Any]] = []

    def add(rid, ev, what, unit, typ, worst, corner, *, parts=(), nets=(), also=None, limit=None, ltype="max", kind="", role="limit", finding="", digits=2,
            method="calculated", reason="", ood="", info="", note=""):
        worst = typ if worst is None else worst
        row = {"id": rid, "typ": _r(typ), "worst": _r(worst), "corner": corner, "unit": unit, "limit": _r(limit), "limit_type": ltype if limit is not None else "",
               "limit_role": role, "limit_kind": kind, "margin": None, "status": info or "Information", "needs_depth": False, "finding": finding, "note": note,
               "out_of_range": ood, "reason": reason, "method": method}
        if limit is not None and typ is not None:
            margin = (float(worst) - float(limit)) if ltype == "min" else (float(limit) - float(worst))
            status, flagged, _ = _judge(unit, margin, float(limit), role, ltype)
            row.update(margin=_r(margin), status=status, needs_depth=flagged or bool(ood))
        elif ood:
            row["needs_depth"] = True
        if (row["needs_depth"] or method == "not evaluated") and not finding:
            raise ValueError(f"{rid}: flagged with no finding")
        rows[rid] = row
        meta.append({"id": rid, "answers": ev, "what": what, "parts": list(parts), "nets": list(nets), "also": also or {}, "unit": unit, "digits": digits,
                     "limit_type": ltype if limit is not None else "", "limit_role": role, "limit_kind": kind, "finding": finding, "method": method,
                     "info": info, "out_of_range": ood, "reason": reason, "has_result": typ is not None})

    q = k["quantities"]
    tb = k["temps"]["U14"]
    beyond_pa = BEYOND + f"U14 local {tb['vented']['t_local_c']:.0f} C vented, {tb['still']['t_local_c']:.0f} C still, {tb['hot']['t_local_c']:.0f} C hot corner; tables read at {tb['vented']['t_eval_c']:.0f} C."
    # ---------------------------------------------------------------- RFC-01
    v = q["vco_split"]
    add("vco_level", "RFC-01", "VCO U10 level delivered into the star splitter (sheet 50 ohm level, return loss 6 dB at an unknown phase)", "dBm",
        v["nominal_vented_5p8"], v["corner_min"]["value"], "lowest case: " + _corner(v["corner_min"]) + f"; highest {v['corner_max']['value']:.2f} dBm (maximum output unpublished, typical used, R17)",
        parts=["U10"], nets=["Net-(U10-RFOUT)"], finding="R5", note=beyond_pa, ood="VCO maximum output not published: the high case uses the typical value (R17)")
    s_lo, s_hi = C.db(C.star3(16.9 * 1.01)[1, 0]), C.db(C.star3(16.9 * 0.99)[1, 0])
    add("splitter", "RFC-01", "Star splitter R9, R11, R12 (3 x 16.9 ohm, 1 %): transmission to the TX leg, all legs matched", "dB",
        C.db(C.star3(16.9)[1, 0]), min(s_lo, s_hi), "all three resistors at +1 %", parts=["R9", "R11", "R12"], finding="R5",
        note="Ideal 16.67 ohm star gives -6.02 dB; the splitter is solved as a 3-port with the real arm reflections in the cascade (R5).")
    p = q["pll_pin"]
    add("pll_rfin_min", "RFC-01", "Incident level at U1 RFINA (the PLL arm), lowest case: -10 dBm minimum", "dBm", p["nominal_vented_5p8"], p["corner_min"]["value"],
        _corner(p["corner_min"]), parts=["U1", "C11"], nets=["Net-(C11-Pad1)", "Net-(U1-RFINA)", "Net-(U1-RFINB)"], limit=K.PLL_IN["min"].value, ltype="min",
        kind=K.PLL_IN["min"].src, finding="R10", note="The pin impedance is unpublished (R10): the reflection is searched at magnitude 1, so this is a bound.")
    add("pll_rfin_max", "RFC-01", "Incident level at U1 RFINA (the PLL arm), highest case: 0 dBm maximum", "dBm", p["nominal_vented_5p8"], p["corner_max"]["value"],
        _corner(p["corner_max"]), also={"parts": ["U1"]}, limit=K.PLL_IN["max"].value, ltype="max", kind=K.PLL_IN["max"].src, finding="R5",
        note="Incident wave at the pin plane; the sheet's range is the power available to the pin from a 50 ohm source. Pin reflection searched at magnitude 1.")
    # ---------------------------------------------------------------- RFC-03
    s = q["sma"]
    pa = q["pa_out"]
    add("tx_power_pa_out", "RFC-03", "Power at the PA U14 output plane (before the coupler Z1): typical and lowest case", "dBm", pa["nominal_vented_5p8"], pa["corner_min"]["value"],
        _corner(pa["corner_min"]) + "; capped at the PA's P1dB on the high side", parts=["U12", "C300"], also={"parts": ["U14"]}, nets=["Net-(U12-RF-IN)", "Net-(U12-RF-OUT)", "Net-(U14-RFIN)", "Net-(U14-RFOUT)"],
        finding="N7", note=beyond_pa + " The vendor file is a 25 C measurement; gain moved by the sheet's p5 curve (read). Net-(U12-RF-IN/OUT) have no layout.yaml segment (board names differ, U12 and C300 are no-geometry parts): 0 dB line loss on them.",
        ood="PA gain over temperature read from a graph that stops at 85 C; local temperature is beyond it (T9, P9)")
    if s is None:
        add("tx_power_sma", "RFC-03", "TX power at the SMA U15 over band and temperature against REQ-04", "dBm", None, None, "", parts=["U15", "Z1", "R17"], nets=["Net-(U15-Pad1)"],
            limit=K.REQ04_MIN_DBM, ltype="min", kind="REQ-04 spec/targets.yaml tx_power_dbm 24.4 dBm", finding="R16", method="not evaluated", reason=NOEM)
    else:
        add("tx_power_sma", "RFC-03", "TX power at the SMA U15 over band and temperature against REQ-04", "dBm", s["nominal_vented_5p8"], s["corner_min"]["value"], _corner(s["corner_min"]),
            parts=["U15", "Z1", "R17"], nets=["Net-(U15-Pad1)"], limit=K.REQ04_MIN_DBM, ltype="min", kind="REQ-04 spec/targets.yaml tx_power_dbm 24.4 dBm", finding="R16",
            note=f"Z1 from the {k['em']['mesh']} EM mesh" + ("" if (k['em']['settled'] and all(x['settled'] for x in k['em']['settled'].values())) else ", not shown settled"))
    # ---------------------------------------------------------------- RFC-02
    d = b["drive"]
    add("pa_drive", "RFC-02", "Drive at the PA U14 RF input against the +5 dBm absolute maximum", "dBm", d["typ"], d["corner_max"], f"highest case: {d['corner_max_at']['f_ghz']:.1f} GHz, cold corner, extreme reflections, maximum stage gains",
        parts=["U14"], limit=d["limit_dbm"], ltype="max", kind=B.RFIN_MAX.src, finding="R1")
    pin9 = b["pin9"]
    add("pa_pin9", "RFC-02", "PA U14 pin 9 (VCC3, third stage): the net it sits on, from the netlist", "state", 0.0 if not pin9["fed_by_supply"] else 1.0, None,
        f"net {pin9['net']} holds only {', '.join(pin9['members'])}; pins 18 and 19 are on {pin9['pin18_19_net'][0]}", parts=["C306", "C307", "R305"], finding="R1",
        info="Decision needed", method="datasheet", note="The sheet's pin table (p6) lists pin 9 as VCC3 and the QPA9501 evaluation board feeds it. Whether the package joins pins 9 and 18 internally is unpublished.")
    v1 = b["vcc1"]
    add("pa_vcc1", "RFC-02", "VCC1 (pin 20) behind R302 27 ohm against the 3.15 V minimum, first-stage current assumed (A-STAGE1)", "V", v1["typ"]["v"], v1["worst"],
        f"supply at its minimum ({b['supply']['min_v']:.2f} V) and 40 mA in R302; typical 25 mA, low 10 mA are placeholders", parts=["R302"], limit=B.VCC_MIN.value, ltype="min",
        kind=B.VCC_MIN.src, finding="R21", digits=3, note="A-STAGE1: the sheet gives only the total current (450 to 650 mA); the first-stage current is an assumption.",
        ood="the first-stage current is an assumption (A-STAGE1), no sheet gives it")
    sp = b["supply"]
    add("pa_supply_max", "RFC-02", "Supply at the PA's VCC pins (5 V rail behind FB4) against the 5.5 V maximum", "V", sp["typ_v"], sp["max_v"], "5 V rail at its maximum (power.yaml, rail_voltage_at_pin)",
        parts=["FB4"], limit=B.VCC_MAX.value, ltype="max", kind=B.VCC_MAX.src, finding="R21", digits=3)
    en = b["enable"]
    add("pa_enable", "RFC-02", "/PA_EN high level from the FPGA (LVCMOS33, VOH = VCCO - 0.4 V) against the PA's 1.8 V minimum", "V", en["vcco_typ_v"] - B.LVCMOS_VOH_DROP.value,
        en["vcco_min_v"] - B.LVCMOS_VOH_DROP.value, "3V3D at its minimum at U30's VCCO pins", also={"parts": ["U14"]}, limit=B.EN_VIH.value, ltype="min", kind=B.EN_VIH.src + "; " + B.LVCMOS_VOH_DROP.src,
        finding="R22", digits=3, note="Low state: LVCMOS33 VOL max 0.4 V against the PA's 0.45 V maximum (margin 0.05 V, p9 of DS181).")
    dt = b["detector"]
    add("pa_detector", "RFC-02", "Detector output at the XADC input (U30 C7) against its 1 V full scale; the sheet gives 0.68 V only at 22 dBm", "V", dt["typ_v"], dt["typ_v"],
        f"the sheet's only RF point (22 dBm); the PA runs at {dt['pa_power_dbm']:.1f} dBm typical and up to {dt['pa_power_max_dbm']:.1f} dBm", parts=["R304", "C305", "R18"], limit=dt["xadc_limit_v"], ltype="max",
        kind=B.XADC_IN.src, finding="R22", digits=3, ood="the detector is characterised only at 22 dBm; the PA's output is above it (R22): the real voltage is not published")
    # ---------------------------------------------------------------- RFC-06
    add("mixer_vset", "RFC-06", "Mixer U29 VSET voltage from R49 2 kohm to 5VF with R50 not fitted", "V", None, None, "", parts=["R49", "R50"], finding="R11", method="not evaluated",
        reason="The ADL5802 sheet gives no VSET pin impedance or open-pin voltage (it plots 2 to 5 V and says a resistor to the supply raises it): the divider cannot be solved, no value is invented")
    ip = b["if_pullup"]
    add("if_pullup_v", "RFC-06", "IF open-collector pins' DC level through R51 to R54 (49.9 ohm to 5VF) at 45 mA a leg (A-IF), against the 4.75 V supply the sheet asks", "V", ip["v_pin_typ"], ip["v_pin_min"],
        f"5VF at its minimum ({ip['vs_min_v']:.2f} V), 45 mA a leg", parts=["R51", "R52", "R53", "R54"], nets=["/mixer/IF1+", "/mixer/IF1-", "/mixer/IF2+", "/mixer/IF2-"], limit=ip["limit_v"], ltype="min",
        kind=B.IF_VS.src, finding="R8", digits=3, note="A-IF: 45 mA a leg is the sheet's minimum choke current; resistors instead of chokes drop 2.2 V at that current.",
        ood="the leg current is an assumption (A-IF); the sheet gives no supply current for resistor pull-ups")
    pw = b["power"]
    r51 = pw["R51"]
    for case, label in (("vented", "typical vented case"), ("hot", "hot corner")):
        rated = min(pw[r]["rated_mw"][case] for r in ("R51", "R52", "R53", "R54"))
        add(f"pullup_power_{case}", "RFC-06", f"Power in R51 to R54 at 45 mA a leg against the 0402 rating derated to the local temperature, {label}", "mW", r51["p_mw"], r51["p_mw"],
            f"local {max(pw[r]['t_c'][case] for r in ('R51','R52','R53','R54')):.0f} C (hottest of the four); still-air headline rating {min(pw[r]['rated_mw']['still'] for r in ('R51','R52','R53','R54')):.1f} mW",
            also={"parts": ["R51", "R52", "R53", "R54"]}, limit=rated, ltype="max", kind=f"{B.RES} p5: 1/16 W to 70 C, derated to 0 at 155 C (figure 1 read as a straight line); the rating at the part's local temperature",
            finding="T6", digits=1, ood="current is assumption A-IF")
    for case, label in (("vented", "typical vented case"), ("hot", "hot corner")):
        r3 = pw["R302"]
        add(f"r302_power_{case}", "RFC-06", f"Power in R302 (27 ohm) at the assumed first-stage current against its rating at the local temperature, {label}", "mW", r3["p_mw"], pw["R302_high"]["p_mw"],
            f"40 mA first stage (placeholder A-STAGE1); local {r3['t_c'][case]:.0f} C", also={"parts": ["R302"]}, limit=r3["rated_mw"][case], ltype="max",
            kind=f"{B.RES} p5 derating at the local temperature", finding="T6", digits=1, ood="first-stage current is assumption A-STAGE1")
    # ---------------------------------------------------------------- RFC-05
    for name, parts in (("RX1", ["P1", "C48", "U11", "U9", "U27"]), ("RX2", ["P2", "C57", "U16", "U13", "U28"])):
        ch = rx["channels"][name]
        tv, wc = ch["typ"]["vented"], ch["worst"]
        low = ch["worst_gain_f"]
        lc = f"all stages at their sheet minimum gain (maximum NF), hot corner, {low['f_ghz']:.1f} GHz; the temperature tables are read at 85 C, the local temperatures being higher"
        low_nf = ch["worst_f"]
        pre = name.lower()
        add(f"{pre}_gain", "RFC-05", f"{name} gain from the SMA to the mixer output (power conversion), typical vented case 5.8 GHz and lowest case", "dB", tv["gain_db"], low["gain_db"], lc,
            parts=parts, nets=[], finding="R24", ood="LNA, TRF37A73 beyond its figures, ADL5802 and the DC blocks are behavioural (no vendor file); the 0.5 pF shunt is scored against a 50 ohm LNA input (R24)")
        add(f"{pre}_nf", "RFC-05", f"{name} noise figure from the SMA to the mixer output, typical vented case and highest case", "dB", tv["nf_db"], low_nf["nf_db"],
            lc.replace(f"{low['f_ghz']:.1f}", f"{low_nf['f_ghz']:.1f}"), also={"parts": parts}, finding="R12", note="Mixer at VSET 4.8 V (R11 open): over the VSET span the mixer's NF is 11.6 to 19.2 dB (p18, p19, read from the rendered curves).")
        add(f"{pre}_match", "RFC-05", f"{name} return loss at the SMA with the 0.5 pF shunt and the LNA at an unknown phase", "dB", ch["match"]["typ_rl_db"], ch["match"]["worst_rl_db"],
            "LNA return loss 6 dB (sheet maximum) at the worst phase, worst band point", also={"parts": parts}, limit=6.0, ltype="min", role="reference",
            kind="the LNA's own worst-case return loss, SKY65404-31 p3 Table 4 (6 dB)", finding="R24", note="Typical: LNA 10 dB, power-averaged over phase. The LNA's S11 is not on file (R24), so the shunt C's effect on the match is a bound.")
    # ---------------------------------------------------------------- RFC-05 shared parts
    add("mixer_gain_nf", "RFC-05", "Mixer U29 SSB noise figure at VSET 4.8 V and over the 2 to 5 V VSET span (p18 and p19, curves read from the rendered pages)", "dB", R.MIX["nf"][0].value, R.MIX["nf"][2], "VSET span bound (R11): not a case of the board, whose VSET voltage is unknown",
        parts=["U29"], finding="R12", note=R.MIX["vset_note"], ood="VSET voltage on the board unknown (R11)")
    gb = [x for x in B.IN.rail_at_pin("U9")] + [x for x in B.IN.rail_at_pin("U13")]
    gbmin = min(x["min_v"] for x in gb if x["pin_group"].startswith("VCC"))
    add("gain_block_supply", "RFC-05", "TRF37A73 U9 and U13 supply at the pin against the 3.0 V minimum", "V", sum(x["typ_v"] for x in gb if x["pin_group"].startswith("VCC")) / max(1, len([x for x in gb if x["pin_group"].startswith("VCC")])),
        gbmin, "3V0 rail at its minimum at the pins (power.yaml)", also={"parts": ["U9", "U13"]}, limit=3.0, ltype="min", kind="ti-trf37a73-datasheet p4 Recommended Operating Conditions: supply 3.0 V min", finding="R13", digits=3)
    leg = [(n, rx["channels"][n]["leg_delta_db"]) for n in ("RX1", "RX2")]
    add("balanced_legs", "RFC-05", "Balanced legs balun to mixer (layout lines about 29 ohm against a 25 ohm a leg port): gain change against ideal legs", "dB", leg[0][1], min(leg[0][1], leg[1][1]),
        "RX2 channel; typical vented case 5.8 GHz", also={"parts": ["U27", "U28"]}, finding="R23", note="Leg reference 25 ohm (the Johanson file's S22 of 0.41 shows the legs are not 50 ohm); layout.yaml marks the nets 'Gap'.")
    # ---------------------------------------------------------------- RFC-11
    iso = rx["isolation"]
    add("rx_isolation", "RFC-11", "RX1-RX2 isolation through the shared mixer (RFI1 to RFI2 channel isolation) and the shared LO", "dB", iso["mixer_db"], iso["mixer_db"], "typical only: the sheet gives no minimum",
        also={"parts": ["U29"]}, finding="R24", note=f"LNA reverse isolation {iso['lna_s12_db'][0]:.0f} dB typ ({iso['lna_s12_db'][1]:.0f} dB max) does not couple the two channels. LO-to-RF leakage figures are graphs (not read here).",
        ood="typical only; no requirement sets an RX-to-RX isolation")
    return rows, meta


def build_summary(rows: dict[str, dict]) -> dict:
    return {"total_rows": len(rows), "flagged_rows": sum(1 for r in rows.values() if r["needs_depth"] or r["method"] == "not evaluated")}


def coverage_yaml(meta: list[dict], parts_all: list[str], nets_all: list[str]) -> str:
    """The text of `coverage.yaml`: the subject, the exclusions and one row per META entry."""
    used_p = {p for m in meta for p in m["parts"]}
    used_n = {n for m in meta for n in m["nets"]}
    import re
    def q(s):
        return '"' + str(s).replace("\\", "\\\\").replace('"', "'") + '"'
    L = ["# Netlist-driven coverage of the rf_chain domain (brd-04, steps 4 to 6): RFC-01, RFC-02, RFC-03, RFC-05, RFC-06, RFC-11.",
         "# Generated by `survey.py --coverage` from views.py META; a test keeps the two equal. Numbers come from sim/survey.json.",
         "survey: normal", "kicad: kicad", "subject:", '  title: "The TX, PLL-arm, LO and both receive chains of the 2-RX board, from the VCO and the SMAs to the mixer output"', "  parts:",
         f"    - {{ref: {q('(' + '|'.join(sorted(parts_all)) + ')')}}}", "  nets:"]
    for n in nets_all:
        L.append(f"    - {{net: {q(re.escape(n))}}}")
    ex_p = sorted(set(parts_all) - used_p)
    ex_n = sorted(set(nets_all) - used_n)
    L += ["excluded:",
          f"  - parts: [{{ref: {q('(' + '|'.join(ex_p) + ')')}}}]",
          "    reason: \"Series DC blocks, chokes, couplers, pads, baluns and terminations: each is a stage of the cascade (loss from a file or an assumed 0.1 dB per DC block, models/cascade.py and receive.py) or belongs to the LO path (RFC-04), whose rows land with the coupler EM result in a later step\"",
          f"  - nets: [{{net: {q('(' + '|'.join(re.escape(n) for n in ex_n) + ')')}}}]",
          "    reason: \"Nets of the LO path (RFC-04) and the interior nets of the cascades: their loss is in the stage rows; the LO rows land with the coupler EM result in a later step\"",
          "rows:"]
    for m in meta:
        i = m["id"]
        L += [f"  - id: {i}", f"    answers: [{m['answers']}]", f"    what: {q(m['what'])}", "    kind: " + ("interface" if m["nets"] else "part"),
              *( [f"    parts: [{', '.join(m['parts'])}]"] if m["parts"] else [] ), *( [f"    nets: [{', '.join(q(n) for n in m['nets'])}]"] if m["nets"] else [] )]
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
