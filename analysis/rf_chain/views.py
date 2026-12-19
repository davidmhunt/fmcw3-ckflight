"""Coverage rows for `analysis/rf_chain/` (steps 4 to 9 of `brd-04`: RFC-01 to RFC-12).

Every number comes from a model's own output (`models/cascade.py`, `bias.py`, `receive.py`); nothing is typed here except limits that no
model owns, each with its sheet page or requirement in `limit_kind`. `META` is the human-facing text of each row; `coverage_yaml()` writes
`coverage.yaml` from it (`survey.py --coverage`) and a test keeps the committed file equal to it.

Rows that need the Z1 coupler EM run say "EM run not cached" when `sim/em/` holds no result for the current board (`not evaluated`, with
the finding the number would settle): no value is invented.
"""
from __future__ import annotations

import math
from typing import Any

from analysis.rf_chain.models import bias as B
from analysis.rf_chain.models import cascade as K
from analysis.rf_chain.models import common as C
from analysis.rf_chain.models import harmonics as HM
from analysis.rf_chain.models import levels as LV
from analysis.rf_chain.models import ports as PT
from analysis.rf_chain.models import stability as ST
from analysis.rf_chain.models import receive as R

CASEW = C.CASE_WORDS
PSAT = "PA output beyond P1dB unpublished (Psat), the high case is an estimate"
NOEM = "EM run not cached (sim/em/ has no result for the current board and stackup): the coupler Z1 through loss is not available, no value is invented"
BEYOND = ("Local temperatures are beyond the range the sheets characterise (thermal.yaml is pessimistic: convection only, T9 and P9); "
          "each table is read at the edge of its range, never extrapolated. ")



def _env_cpl(k):
    c = k["em"]["settled"]["coupling_db"]["range_db"]
    return f"{c[0]:.1f} to {c[1]:.1f} dB, directivity {k['em']['settled']['directivity_db']['range_db'][0]:.1f} to {k['em']['settled']['directivity_db']['range_db'][1]:.1f} dB"


def _lo_more(k, lim):
    m = lim - k["mesh_envelope"]["worst"]["lo_high_dbm"]
    if m < 0:
        return f". Highest case {-m:.2f} dB ABOVE the +{lim:.0f} dBm maximum ({PSAT}, R17): outside the sheet's LO range"
    return (f". Highest case {m:.1f} dB below the +{lim:.0f} dBm maximum: {PSAT} (R17); {m:.1f} dB more PA output (Psat above P1dB, how far is unpublished) would reach it"
            + (", a 1 to 2 dB change" if m <= 2.0 else ""))


def _lo_note(k):
    r = k["mesh_envelope"]["range"]
    ok = k['em']['settled'] and all(x['settled'] for x in k['em']['settled'].values())
    return (f"Z1 from the {k['em']['mesh']} EM mesh" + ("" if ok else f", not shown settled (coupling envelope {_env_cpl(k)})") +
            "; LO level compared at U26's unbalanced input: the balun loss is inside the mixer's specified figures (adi-adl5802-datasheet p4 footnote 16 and p18 header, "
            "johanson-5400bl15b0050001e-datasheet p1) and is not subtracted (assumption: the sheet names no separate LO reference plane); the PA incident wave (not the delivered power) drives Z1; "
            f"pad U3 6 dB, +{k['lo']['pad_tol_db']:.1f} dB in the lowest case and -{k['lo']['pad_tol_db']:.1f} dB in the highest (susumu PAT1220 p1); worst = lowest or highest of matched, VSWR 2 at every phase and open TX port at every phase, over two source models: the incident wave with the file's S22 phase (qpa9501.s2p, ASSUMED referenced at the PA pins: its header shows an SOLT2 calibration with no de-embedding note) held fixed, and the PA's source wave with its reflection at Z1 port 1 (|Gs| {k['lo']['typ']['pa_s22']['gamma_src']:.2f}) at ANY phase, since the file's reference plane is not stated, the loop counted once; the S22 term is a two-port estimate that ignores the PA's own nonlinearity under a changed load"
            f"; typical LO {r['lo_typ_dbm'][0]:.2f} to {r['lo_typ_dbm'][1]:.2f} dBm over the meshes; lowest case {r['lo_low_dbm'][0]:.2f} to {r['lo_low_dbm'][1]:.2f}, highest case {r['lo_high_dbm'][0]:.2f} to {r['lo_high_dbm'][1]:.2f} dBm; the worst case reads the envelope")

IFLOAD = ("The ADL5802 conversion gain and NF (adi-adl5802-datasheet p4 footnote 16) include the 4:1 IF transformer TC4-1W+ into a 200 ohm differential load; this board fits no IF transformer, and the pull-ups R51 to R54 (49.9 ohm to 5VF) set the IF load. "
          "The sheet's gain therefore includes a transformer loss this board does not have, so the RX gain here is conservative by that loss (not published separately), while the load condition differs from the sheet's (pull-up load against 200 ohm) and its effect on gain and NF is unpublished (R12)")

NOFILE = ("no vendor S-parameter file for U10 (VCO), U12 (pad), U15 (SMA), U3 (pad), Z1 (printed coupler, EM model) or the DC blocks: those stages are behavioural from their sheets or assumed (R24)")

# RFC-12 reference: FCC 47 CFR 15.249(a) harmonics 500 uV/m at 3 m (spec/regulatory.md) as an EIRP, (E d)^2 / 30; the binding check is brd-10 (the conducted level at an antenna of unknown gain)
HARM_LIMIT_DBM = 10 * math.log10(((500e-6 * 3.0) ** 2 / 30.0) / 1e-3)
HARM_KIND = "FCC 47 CFR 15.249(a) (spec/regulatory.md): harmonics 500 uV/m at 3 m = (E d)^2/30 = -41.2 dBm EIRP, read at 0 dBi; reference only, the binding emission check is brd-10"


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
    return f"{q['f_ghz']:.1f} GHz, {CASEW[q['case']]}, reflection phases (VCO, pad in, pad out, PLL pin, Z1 port, PA output S22 phase) {ph} deg"


def build_rows(a: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    k, b, rx = a["cascade"], a["bias"], a["receive"]
    rows: dict[str, dict[str, Any]] = {}
    meta: list[dict[str, Any]] = []
    claimed: set[str] = set()

    def add(rid, ev, what, unit, typ, worst, corner, *, parts=(), nets=(), also=None, limit=None, ltype="max", kind="", role="limit", finding="", digits=2,
            method="calculated", reason="", ood="", info="", note=""):
        worst = typ if worst is None else worst
        dup = [x for x in parts if x in claimed]                       # a part is the primary subject of one row; later rows name it under `also`
        parts = [x for x in parts if x not in claimed]
        claimed.update(parts)
        if dup:
            also = {**(also or {}), "parts": sorted(set((also or {}).get("parts", [])) | set(dup))}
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
        parts=["U10"], nets=["Net-(U10-RFOUT)"], finding="R5", note=beyond_pa, ood="VCO maximum output not published: the high case uses the typical value (R17); " + NOFILE)
    s_lo, s_hi = C.db(C.star3(16.9 * 1.01)[1, 0]), C.db(C.star3(16.9 * 0.99)[1, 0])
    add("splitter", "RFC-01", "Star splitter R9, R11, R12 (3 x 16.9 ohm, 1 %): transmission to the TX leg, all legs matched", "dB",
        C.db(C.star3(16.9)[1, 0]), min(s_lo, s_hi), "all three resistors at +1 %", parts=["R9", "R11", "R12"], finding="R5",
        note="Ideal 16.67 ohm star gives -6.02 dB; the splitter is solved as a 3-port with the real arm reflections in the cascade (R5).")
    p = q["pll_pin"]
    add("pll_rfin_min", "RFC-01", "Incident level at U1 RFINA (the PLL arm), lowest case: -10 dBm minimum", "dBm", p["nominal_vented_5p8"], p["corner_min"]["value"],
        _corner(p["corner_min"]), parts=["U1", "C11"], nets=["Net-(C11-Pad1)", "Net-(U1-RFINA)", "Net-(U1-RFINB)"], limit=K.PLL_IN["min"].value, ltype="min",
        kind=K.PLL_IN["min"].src, finding="R10", note="The pin impedance is unpublished (R10): the reflection is searched at magnitude 1, so this is a bound.", ood="pin impedance unpublished (R10); " + NOFILE)
    add("pll_rfin_max", "RFC-01", "Incident level at U1 RFINA (the PLL arm), highest case: 0 dBm maximum", "dBm", p["nominal_vented_5p8"], p["corner_max"]["value"],
        _corner(p["corner_max"]), also={"parts": ["U1"]}, limit=K.PLL_IN["max"].value, ltype="max", kind=K.PLL_IN["max"].src, finding="R5",
        note="Incident wave at the pin plane; the sheet's range is the power available to the pin from a 50 ohm source. Pin reflection searched at magnitude 1.", ood="pin impedance unpublished (R10); " + NOFILE)
    # ---------------------------------------------------------------- RFC-03
    s = q["sma"]
    pa = q["pa_out"]
    add("tx_power_pa_out", "RFC-03", "Power at the PA U14 output plane (before the coupler Z1): typical and lowest case", "dBm", pa["nominal_vented_5p8"], pa["corner_min"]["value"],
        _corner(pa["corner_min"]) + "; the high side is held at the PA's typical P1dB, an estimate (" + PSAT + ")", parts=["U12", "C300"], also={"parts": ["U14"]}, nets=["Net-(U12-RF-IN)", "Net-(U12-RF-OUT)", "Net-(U14-RFIN)", "Net-(U14-RFOUT)"],
        finding="N7", note=beyond_pa + " High case: " + PSAT + " (R17). The vendor file is a 25 C measurement; gain moved by the sheet's p5 curve (read). Net-(U12-RF-IN/OUT) have no layout.yaml segment (board names differ, U12 and C300 are no-geometry parts): 0 dB line loss on them.",
        ood="PA gain over temperature read from a graph that stops at 85 C; local temperature is beyond it (T9, P9)")
    if s is None:
        add("tx_power_sma", "RFC-03", "TX power at the SMA U15 over band and temperature against REQ-04", "dBm", None, None, "", parts=["U15", "Z1", "R17"], nets=["Net-(U15-Pad1)"],
            limit=K.REQ04_MIN_DBM, ltype="min", kind="REQ-04 spec/targets.yaml tx_power_dbm 24.4 dBm", finding="R16", method="not evaluated", reason=NOEM)
    else:
        env = k["mesh_envelope"]
        ok = k['em']['settled'] and all(x['settled'] for x in k['em']['settled'].values())
        r_ = env["range"]
        add("tx_power_sma", "RFC-03", "TX power at the SMA U15 over band and temperature against REQ-04", "dBm", s["nominal_vented_5p8"], env["worst"]["sma_low_dbm"],
            _corner(s["corner_min"]) + f"; worst over the {len(env['meshes'])} cached Z1 meshes",
            parts=["U15", "Z1", "R17"], nets=["Net-(U15-Pad1)"], limit=K.REQ04_MIN_DBM, ltype="min", kind="REQ-04 spec/targets.yaml tx_power_dbm 24.4 dBm", finding="R16",
            note=f"Z1 from the {k['em']['mesh']} EM mesh" + ("" if ok else f", not shown settled (no metric meets the 0.3 dB rule; coupling envelope {_env_cpl(k)}); typical {r_['sma_typ_dbm'][0]:.2f} to {r_['sma_typ_dbm'][1]:.2f} dBm over the meshes, lowest case {r_['sma_low_dbm'][0]:.2f} to {r_['sma_low_dbm'][1]:.2f} dBm, highest case {r_['sma_high_dbm'][0]:.2f} to {r_['sma_high_dbm'][1]:.2f} dBm; the lowest and highest cases are the envelope") + f". High case: {PSAT} (R17). PA S22: the typical value uses the file's S22 phase with the layout line (ASSUMED referenced at the PA pins: the qpa9501.s2p header shows an SOLT2 calibration with no de-embedding note and the sheet gives no reference plane); the lowest and highest cases search the S22 phase, since the file's plane is not stated",
            ood=PSAT + "; " + NOFILE)
    # ---------------------------------------------------------------- RFC-02
    d = b["drive"]
    add("pa_drive", "RFC-02", "Drive at the PA U14 RF input against the +5 dBm absolute maximum", "dBm", d["typ"], d["corner_max"], f"highest case: {d['corner_max_at']['f_ghz']:.1f} GHz, cold corner, extreme reflections, maximum stage gains",
        parts=["U14"], limit=d["limit_dbm"], ltype="max", kind=B.RFIN_MAX.src, finding="R1",
        ood="the highest case uses the VCO's typical level: the HMC431LP4 publishes no maximum output (R17); " + NOFILE)
    pin9 = b["pin9"]
    add("pa_pin9", "RFC-02", "PA U14 pin 9 (VCC3, third stage): the net it sits on, from the netlist", "state", 0.0 if not pin9["fed_by_supply"] else 1.0, None,
        f"net {pin9['net']} holds only {', '.join(pin9['members'])}; pins 18 and 19 are on {pin9['pin18_19_net'][0]}", parts=["C306", "C307", "R305"], finding="R1",
        info="Decision needed", method="datasheet", note="The sheet's pin table (p6) lists pin 9 as VCC3 and the QPA9501 evaluation board feeds it. Whether the package joins pins 9 and 18 internally is unpublished.")
    v1 = b["vcc1"]
    add("pa_vcc1", "RFC-02", "VCC1 (pin 20) behind R302 27 ohm against the 3.15 V minimum, first-stage current assumed (A-STAGE1)", "V", v1["typ"]["v"], v1["worst"],
        f"supply at its minimum ({b['supply']['min_v']:.2f} V) and 40 mA in R302 at +{v1['r302_tol']*100:.0f} % (0402WGF270JTCE, 7th code F = 1 %); typical 25 mA, low 10 mA are placeholders", parts=["R302"], limit=B.VCC_MIN.value, ltype="min",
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
    dtb = "beyond the curve's end (28 dBm): the reading at 28 dBm, a floor, not extrapolated" if dt["worst_beyond_curve"] else "inside the published curve"
    add("pa_detector", "RFC-02", "Detector output at the XADC input (U30 C7) against its 1 V full scale: the sheet's Vdet curve (p5, 0 to 28 dBm) read at the PA's typical output and at its highest output", "V", dt["typ_v"], dt["worst_v"],
        f"typical: PA at {dt['pa_power_dbm']:.1f} dBm; worst: PA at {dt['pa_power_max_dbm']:.1f} dBm, {dtb}; 5855 MHz trace, 25 C", parts=["R304", "C305", "R18"], limit=dt["xadc_limit_v"], ltype="max",
        kind=B.XADC_IN.src, finding="R22", digits=3,
        note=f"Curve read at 22 dBm: {dt['curve_22dbm_v']:.2f} V (the sheet's table p2 gives {dt['table_22dbm_v']:.2f} V). The curve ends at {dt['curve_max_dbm']:.0f} dBm ({dt['curve_max_v']:.2f} V) and rises about 0.06 V a dB there, so above about 28 dBm the output exceeds 1 V and the XADC reads full scale (clipped). The no-damage limit is the tighter one, DS181 p57 Table 65 Maximum External Channel Input Range, -0.1 V to VCCADC = {dt['xadc_ext_v']:.1f} V (the I/O pin rating of {dt['xadc_absmax_v']:.2f} V, p2 Table 1, is looser). At the PA's {dt['p1db_dbm']:.0f} dBm P1dB the detector would be about {dt['extrap_p1db_v']:.2f} V, an EXTRAPOLATION beyond the curve at about 0.06 V/dB, not a reading: {dt['xadc_ext_v']-dt['extrap_p1db_v']:.1f} V under {dt['xadc_ext_v']:.1f} V. {PSAT}. No temperature or supply dependence of the detector is published.",
        ood=f"the highest PA output ({dt['pa_power_max_dbm']:.1f} dBm) is beyond the published curve (28 dBm): the voltage there is not published and is at least {dt['worst_v']:.2f} V; " + PSAT)
    # ---------------------------------------------------------------- RFC-06
    add("mixer_vset", "RFC-06", "Mixer U29 VSET voltage from R49 2 kohm to 5VF with R50 not fitted", "V", None, None, "", parts=["R49", "R50"], finding="R11", method="not evaluated",
        reason="The ADL5802 sheet gives no VSET pin impedance or open-pin voltage (it plots 2 to 5 V and says a resistor to the supply raises it): the divider cannot be solved, no value is invented")
    ip = b["if_pullup"]
    add("if_pullup_v", "RFC-06", "IF open-collector pins' DC level through R51 to R54 (49.9 ohm to 5VF) at an upper-bound 45 mA a leg (A-IF), against the 4.75 V DC bias minimum of Table 1 (p3)", "V", ip["v_pin_typ"], ip["v_pin_min"],
        f"5VF at its minimum ({ip['vs_min_v']:.2f} V), 45 mA a leg", parts=["R51", "R52", "R53", "R54"], nets=["/mixer/IF1+", "/mixer/IF1-", "/mixer/IF2+", "/mixer/IF2-"], limit=ip["limit_v"], ltype="min",
        kind=B.IF_VS.src, finding="R8", digits=3, note="A-IF: 45 mA a leg is the sheet's choke current RATING (p26, 'must be at least 45 mA'), a ceiling on the leg current, not a published bias current; the sheet gives only the total quiescent current (220 typ, 300 mA max, p3; about 0.25 A at VSET 4.8 V, p18 Figure 55). So the drop is an upper bound; resistors instead of chokes drop 2.2 V at that current.",
        ood="the leg current is an upper bound (A-IF: the choke rating); the sheet publishes no per-leg output bias current")
    pw = b["power"]
    r51 = pw["R51"]
    for case, label in (("vented", "typical vented case"), ("hot", "hot corner")):
        rated = min(pw[r]["rated_mw"][case] for r in ("R51", "R52", "R53", "R54"))
        add(f"pullup_power_{case}", "RFC-06", f"Power in R51 to R54 at an upper-bound 45 mA a leg against the 0402 rating derated to the local temperature, {label}", "mW", r51["p_mw"], r51["p_mw"],
            f"local {max(pw[r]['t_c'][case] for r in ('R51','R52','R53','R54')):.0f} C (hottest of the four); still-air headline rating {min(pw[r]['rated_mw']['still'] for r in ('R51','R52','R53','R54')):.1f} mW",
            also={"parts": ["R51", "R52", "R53", "R54"]}, limit=rated, ltype="max", kind=f"{B.RES} p5: 1/16 W to 70 C, derated to 0 at 155 C (figure 1 read as a straight line); the rating at the part's local temperature",
            finding="T6", digits=1, ood="current is the upper bound A-IF (choke rating, p26), not a published bias current; the row is an upper bound")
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
            parts=parts, nets=[], finding="R24", note="Gain conditions: " + IFLOAD, ood="no vendor S-parameter file for the SKY65404-31 U11/U16 (their Table 4 figures include the 0.5 pF input shunt C48/C57, p2 and p5 Figure 10), the TRF37A73 beyond its S2P, the ADL5802 U29 (its 5500 MHz gain includes the baluns U27/U28 and PCB loss, p4 footnote 16) or the DC blocks: behavioural from the sheets (R24)")
        add(f"{pre}_nf", "RFC-05", f"{name} noise figure from the SMA to the mixer output, typical vented case and highest case", "dB", tv["nf_db"], low_nf["nf_db"],
            lc.replace(f"{low['f_ghz']:.1f}", f"{low_nf['f_ghz']:.1f}"), also={"parts": parts}, finding="R12", note=f"Mixer at VSET 4.8 V (R11 open): the typical takes Table 1's 14 dB, the worst the curve (19.2 dB at VSET 5 V). The sheet conflicts with itself: Figure 57 at VSET 4.8 V reads {R.MIX_NF_FIG57_4P8.value:.1f} dB against Table 1's 14 dB at the same condition (stated conflict). Over the VSET span the mixer's NF is 11.6 to 19.2 dB (p18, p19, read from the rendered curves).",
            ood="no vendor S-parameter file for U11/U16, U9/U13 (beyond their S2P), U29 or the DC blocks (R24); mixer NF typical (Table 1) and Figure 57 disagree by 4.7 dB at VSET 4.8 V (R12)")
        add(f"{pre}_match", "RFC-05", f"{name} return loss at the SMA: layout line and the LNA with its 0.5 pF shunt (specified match, Table 4)", "dB", ch["match"]["typ_rl_db"], ch["match"]["worst_rl_db"],
            "LNA return loss 6 dB (sheet maximum, Table 4 S11 -6 dB max, with the 0.5 pF shunt as in Figure 10) behind the layout line, worst band point", also={"parts": parts}, limit=6.0, ltype="min", role="reference",
            kind="the LNA's own worst-case return loss, SKY65404-31 p3 Table 4 (6 dB)", finding="R24", note="Typical: LNA 10 dB (Table 4 typical S11) through the line. C48/C57 are part of the LNA's specified match (SKY65404-31 p2: 'requires only a shunt capacitor match at the RF input'; p5 Figure 10 C3 = 0.5 pF), so no mismatch stage is added; whether the board's C48 sits where the evaluation board's C3 does is not checked. The LNA's S11 is not on file (R24).",
        ood="no vendor S-parameter file for U11/U16 (R24): the match is the sheet's own Table 4 S11 through the board's line")
    # ---------------------------------------------------------------- RFC-05 shared parts
    add("mixer_gain_nf", "RFC-05", "Mixer U29 SSB noise figure at VSET 4.8 V and over the 2 to 5 V VSET span (p18 and p19, curves read from the rendered pages)", "dB", R.MIX["nf"][0].value, R.MIX["nf"][2], "VSET span bound (R11): not a case of the board, whose VSET voltage is unknown",
        parts=["U29"], finding="R12", note=R.MIX["vset_note"] + f". Stated conflict: Table 1 NF 14 dB (p4) against Figure 57 {R.MIX_NF_FIG57_4P8.value:.1f} dB at VSET 4.8 V (p18); typical = table, worst = curve. " + IFLOAD, ood="VSET voltage on the board unknown (R11); no vendor S-parameter file for U29 (behavioural, R24); Table 1 and Figure 57 disagree on the NF at VSET 4.8 V")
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
        limit=iso["mixer_db"], ltype="min", role="reference", kind="no requirement sets an RX-to-RX isolation (spec/targets.yaml has none; REQ-12 fixes only the pitch): the reference is the ADL5802's own typical 33 dBc, adi-adl5802-datasheet p4 5500 MHz column (the sheet gives 45, 42, 39, 33 dBc at 900, 2500, 3500, 5500 MHz)",
        ood="typical only; no requirement sets an RX-to-RX isolation; no vendor S-parameter file for U29 (R24)")
    # ---------------------------------------------------------------- RFC-04 (LO path)
    lo_parts = ["Z1", "U3", "U26", "R17"]
    lo_nets = ["Net-(U3-Pad2)", "/LO", "Net-(U26-OUTP)", "Net-(U26-OUTN)", "Net-(U29-LOIP)", "Net-(U29-LOIN)", "Net-(R17-Pad2)"]
    lo = k.get("lo")
    pa_o = k["quantities"]["pa_out"]
    lo_lines = sum(C.seg(n)["loss_db"] for n in ("/LO", "Net-(U3-Pad2)"))
    lo_lim = (K.MIX_LO["min"], K.MIX_LO["max"])
    if lo is None:
        ideal = lambda p: p - 15.0 - K.PAT_ATT["typ"].value - lo_lines
        add("lo_level_low", "RFC-04", "LO level at U26's unbalanced input (the mixer's LO reference), lowest case: ideal 15 dB Z1 (value field), 6 dB pad U3, /LO line, balun U26; the real coupling, directivity and TX-load corner need the EM run", "dBm",
            ideal(pa_o["nominal_vented_5p8"]), ideal(pa_o["corner_min"]["value"]) - K.PAT_ATT["tol"].value, "PA low case, balun at the sheet maximum, pad at +0.3 dB, ideal coupler (no EM result): an arithmetic bound, not a coupler result",
            parts=lo_parts, nets=lo_nets, limit=lo_lim[0].value, ltype="min", kind=lo_lim[0].src, finding="R18", ood="Z1 coupling and directivity are an ideal 15 dB; EM run not cached (R18)")
        add("lo_level_high", "RFC-04", "LO level at U26's unbalanced input (the mixer's LO reference), highest case: ideal 15 dB Z1, 6 dB pad U3, /LO line, balun U26", "dBm", ideal(pa_o["nominal_vented_5p8"]),
            ideal(pa_o["corner_max"]["value"]) + K.PAT_ATT["tol"].value, "PA high case (held at its typical P1dB: an estimate, Psat unpublished), pad at -0.3 dB, ideal coupler (no EM result)", also={"parts": lo_parts}, limit=lo_lim[1].value, ltype="max",
            kind=lo_lim[1].src, finding="R18", ood="Z1 coupling and directivity are an ideal 15 dB; EM run not cached (R18)")
    else:
        add("lo_level_low", "RFC-04", "LO level at U26's unbalanced input (the mixer's LO reference), lowest case over the TX-load corner (VSWR 2 or open, any phase) and the PA's S22 re-reflection, coupler from the EM run", "dBm", lo["typ"]["matched"]["lo_dbm"],
            k["mesh_envelope"]["worst"]["lo_low_dbm"], f"PA low case, pad +0.3 dB, lowest of matched, TX load VSWR {lo['low']['vswr']['vswr']:.0f} at every phase and open at every phase, with the PA's source reflection (|Gs| {lo['low']['pa_s22']['gamma_src']:.2f}) at any phase; worst of the cached Z1 meshes (finest: {lo['low']['lo_dbm_lo']:.2f} dBm; with the incident wave held at its fixed value (the S22 phase searched at the corner, so it is not the file's phase): {lo['low']['lo_dbm_lo_fixed_a1']:.2f})", parts=lo_parts, nets=lo_nets,
            limit=lo_lim[0].value, ltype="min", kind=lo_lim[0].src, finding="R18", note=_lo_note(k), method="simulated", ood=NOFILE + "; PA low case from sheet minima")
        add("lo_level_high", "RFC-04", "LO level at U26's unbalanced input (the mixer's LO reference), highest case over the TX-load corner (VSWR 2 or open, any phase) and the PA's S22 re-reflection, coupler from the EM run", "dBm", lo["typ"]["matched"]["lo_dbm"],
            k["mesh_envelope"]["worst"]["lo_high_dbm"], f"PA high case, pad -0.3 dB, highest of matched, TX load VSWR 2 at every phase and open at every phase, with the PA's source reflection (|Gs| {lo['high']['pa_s22']['gamma_src']:.2f}) at any phase; worst of the cached Z1 meshes (finest: {lo['high']['lo_dbm_hi']:.2f} dBm; with the incident wave held at its fixed value (the S22 phase searched at the corner, so it is not the file's phase): {lo['high']['lo_dbm_hi_fixed_a1']:.2f}, open at its worst phase {lo['high']['open']['lo_dbm_max']:.2f})", also={"parts": lo_parts}, limit=lo_lim[1].value, ltype="max",
            kind=lo_lim[1].src, finding="R18", note=f"Same Z1 mesh, incident-wave, pad and U26-input basis as lo_level_low (see that row); highest case {k['mesh_envelope']['range']['lo_high_dbm'][0]:.2f} to {k['mesh_envelope']['range']['lo_high_dbm'][1]:.2f} dBm over the meshes" + _lo_more(k, lo_lim[1].value), method="simulated", ood=PSAT + "; " + NOFILE)
    # ---------------------------------------------------------------- RFC-07 and RFC-09
    lv = a["levels"]
    tx = lv["tx"]
    ch1, ch2 = lv["channels"]["RX1"], lv["channels"]["RX2"]
    plane = tx["plane"]
    pood = "" if tx["at_sma"] else "TX power is the PA-output plane (an upper bound of the SMA power): EM run not cached"
    iso = lv["isolation_db"]
    lim = lv["limits"]
    isoc = f"isolation {iso:.0f} dB (placeholder, spec/targets.yaml), TX power at the {plane}"
    for rid, key, what, lkey, lsrc in (("leak_lna_in", "lna_in", "TX leakage at the LNA input (U11, U16)", "lna_ip1db", LV.LNA_IP1DB["min"]),
                                       ("leak_gb_out", "gb_out", "Gain block U9, U13 output level with the leakage, against its OP1dB", "gb_op1db", LV.GB_OP1DB["min"]),
                                       ("leak_mixer_in", "mix_in", "Mixer U29 RF input level with the leakage, against its input 1 dB compression point", "mix_ip1db", LV.MIX_IP1DB)):
        add(rid, "RFC-07", what, "dBm", ch1["typ"][key], max(ch1["high"][key], ch2["high"][key]), f"highest TX power, highest stage gains, lowest compression point; {isoc}", parts=["U11", "U16"] if key == "lna_in" else (["U9", "U13"] if key == "gb_out" else ["U29"]),
            limit=lim[lkey], ltype="max", kind=lsrc.src, finding="R4", ood=(pood + "; " if pood else "") + PSAT + ("; compression point is typical only (no minimum)" if key == "mix_in" else ""), note="Typical column: typical TX power, typical gains, typical compression; RX1 and RX2 differ by less than 0.1 dB.")
    add("leak_lna_absmax", "RFC-07", "TX leakage at the LNA input against the LNA's absolute maximum RF input power (enabled)", "dBm", ch1["typ"]["lna_in"], max(ch1["high"]["lna_in"], ch2["high"]["lna_in"]),
        f"highest TX power; {isoc}", also={"parts": ["U11", "U16"]}, limit=lim["lna_absmax"], ltype="max", kind=LV.LNA_ABSMAX.src, finding="R4", ood=(pood + "; " if pood else "") + PSAT)
    add("pa_off_leak", "RFC-07", "PA-off (/PA_EN low): VCO signal into the PA at the LNA input, the PA taken as 0 dB through (its disabled-state transmission is unpublished)", "dBm", ch1["pa_off_lna_in_typ_dbm"],
        max(ch1["pa_off_lna_in_high_dbm"], ch2["pa_off_lna_in_high_dbm"]), f"upper bound: 0 dB through the PA off, high VCO drive, highest LNA-path gain; {isoc}", also={"parts": ["U14", "U11", "U16"]}, limit=lim["lna_ip1db"], ltype="max",
        kind=LV.LNA_IP1DB["min"].src, finding="R15", ood="the PA's disabled-state isolation is not published: 0 dB through is an assumed upper bound (R15)")
    d = lv["delay"]
    add("leak_beat", "RFC-07", "TX-to-RX leakage beat frequency: chirp slope times the delay of the leakage path (A-DELAY: 0.3 m typical, 3 m worst)", "kHz", d["typ"]["beat_hz"] / 1e3, d["worst"]["beat_hz"] / 1e3,
        f"3 m of free-space path = {d['worst']['delay_s']*1e9:.1f} ns at the as-built chirp slope {lv['slope_hz_per_s']/1e12:.1f} THz/s ({lv['chirp']['bandwidth_mhz']:.0f} MHz in {lv['chirp']['ramp_us']:.0f} us)",
        also={"parts": ["U14", "U11", "U16"]}, limit=lv["if_max_hz"] / 1e3, ltype="max", kind="REQ-02 spec/targets.yaml if_max_hz 2 MHz (the beat is inside the IF band, as a leakage line)", finding="R15", digits=3,
        ood="the delay is an assumption (A-DELAY): the leakage path is the user's antennas and cable")
    need = max(max(ch1["need_db"].values()), max(ch2["need_db"].values()))
    need_t = max(max(ch1["need_typ_db"].values()), max(ch2["need_typ_db"].values()))
    first = max(ch1["need_db"], key=ch1["need_db"].get)
    add("isolation_required", "RFC-07", "TX-to-RX isolation the receiver needs to keep every stage below its compression point (the 40 dB placeholder is the reference)", "dB", need_t, need,
        f"highest TX power, highest gains, lowest compression points; the first stage to compress is {first}; TX power at the {plane}", parts=["U11", "U16", "U9", "U13", "U29"], limit=iso, ltype="max", role="reference",
        kind="spec/targets.yaml tx_rx_isolation_db 40 dB, status open (the user's antennas); the board reports the isolation it needs", finding="R15", digits=3, ood=(pood + "; " if pood else "") + PSAT)
    add("iip3_cascade", "RFC-09", "Cascade IIP3 referred to the RX SMA (LNA +7/+5 dBm, gain block OIP3 less its gain, mixer 23 dBm typical; the worst case reads the mixer at the VSET span minimum, 15 dBm at 2 V, p18 Figure 57, less 3.2 dB for the 5.9 GHz roll-off of Figure 56, 11.8 dBm)", "dBm", ch1["iip3_typ_dbm"], min(ch1["iip3_worst_dbm"], ch2["iip3_worst_dbm"]),
        "LNA IIP3 minimum, gain block at 85 C and -40 C gain, highest gains ahead of the mixer, mixer IIP3 at VSET 2 V (the span minimum, R11) less the 5.9 GHz roll-off (Figure 56)", parts=["U11", "U9", "U29"], finding="R4", ood="no vendor S-parameter file for U11, U9, U29 (R24); mixer IIP3 is typical only (no minimum) and the board's VSET is unknown (R11): the worst case reads the VSET 2 V point of p18 Figure 57, 15 dBm, less 3.2 dB where Figure 56 (IP3 vs RF frequency) falls from the 25 C value at 5.5 GHz (22.7 dBm) to the -40 C curve at 5.9 GHz (19.5 dBm): 11.8 dBm, curve readings; the roll-off is read at VSET 4.8 V and assumed equal at 2 V")
    add("im3_leak", "RFC-09", "Third-order product of the leakage and a strong target (A-TARGET: 100 m2 at 50 m) referred to the SMA, against the receiver noise floor over the 2 MHz IF band", "dBm", ch1["im3_typ_dbm"],
        max(ch1["im3_worst_dbm"], ch2["im3_worst_dbm"]), f"2 P(leak) + P(target) - 2 IIP3 (mixer IIP3 at the VSET span minimum less the 5.9 GHz roll-off, 11.8 dBm); highest TX power; target {ch1['target_dbm']:.1f} dBm at the SMA; {isoc}", also={"parts": ["U11", "U9", "U29"]},
        limit=ch1["floor_typ_dbm"], ltype="max", kind="kTB over REQ-02 IF band 2 MHz plus the channel's typical NF (receive.py); the formula assumes no stage is compressed, which the worst case is (leak_gb_out)", finding="R4",
        ood=(pood + "; " if pood else "") + PSAT + "; the worst case compresses the gain block: the product level is a lower bound")
    add("im2_leak", "RFC-09", "Second-order product of the leakage and the strong target referred to the SMA (mixer IIP2 35 dBm typical only; LNA and gain block IIP2 not published)", "dBm", ch1["im2_typ_dbm"],
        max(ch1["im2_worst_dbm"], ch2["im2_worst_dbm"]), f"P(leak) + P(target) - IIP2; highest TX power; {isoc}", also={"parts": ["U29"]}, limit=ch1["floor_typ_dbm"], ltype="max",
        kind="kTB over REQ-02 IF band 2 MHz plus the channel's typical NF", finding="R4", ood=(pood + "; " if pood else "") + PSAT + "; IIP2 of the LNA and gain block is not published and the mixer's is typical only: a bound by the mixer alone")
    # ---------------------------------------------------------------- RFC-08
    po = a["ports"]
    for p, nm in (("P1", "RX1 SMA P1"), ("P2", "RX2 SMA P2"), ("U15", "TX SMA U15")):
        d = po["ports"][p]
        add(f"esd_{p.lower()}", "RFC-08", f"ESD rating of the first active pin behind {nm} ({d['first_active']}) against the 500 V HBM handling reference; no protection part on the net, DC return: {'yes' if d['dc_return'] else 'none'}", "V",
            d["hbm_v"], d["hbm_v"], f"HBM rating of the part behind the port; net members {', '.join(d['members'])}; CDM {d['cdm_v']:.0f} V", parts={"P1": ["P1", "U11", "C48"], "P2": ["P2", "U16", "C57"], "U15": ["U15", "Z1"]}[p],
            limit=po["reference_v"], ltype="min", role="reference", kind=PT.HBM_REF.src, finding="R14", digits=0, method="datasheet",
            note=f"{d['hbm_src']}; {d['cdm_src']}. The project has no ESD requirement: the 500 V is a handling reference.")
    nd = sum(1 for d in po["ports"].values() if d["dc_return"])
    add("dc_return_ports", "RFC-08", "Ports with a resistive or inductive DC return to ground on the RF net (netlist members), of P1, P2, U15", "ports", float(nd), float(nd), "no net holds a resistor, inductor or diode: a static charge on a connector pin has no discharge path",
        parts=["P1", "P2", "U15", "C48", "C57"], finding="R14", info="Decision needed", method="datasheet", digits=1, note="A port with no DC return holds a charge until it flashes over into the LNA or PA pin.")
    # ---------------------------------------------------------------- RFC-10
    sb = a["stability"]
    u = sb["U14"]
    add("stab_u14", "RFC-10", "PA U14 stability from its S-parameter file: Rollett K and mu at every file point of the REQ-01 band (5.6 to 5.9 GHz, 31 points), the worst of K and mu", "factor", min(u["k_5p8"], u["mu_5p8"]), min(u["k_band_min"], u["mu_band_min"]),
        f"in-band minimum over {u['band_points']} file points: K {u['k_band_min']:.2f} at {u['k_band_min_f_ghz']:.2f} GHz, mu {u['mu_band_min']:.2f} at {u['mu_band_min_f_ghz']:.2f} GHz; typical column is 5.8 GHz", parts=["U14"], limit=1.0, ltype="min",
        kind="qorvo-qpa9501-datasheet p2 Electrical Specifications, Stability: Pout +28 dBm, VSWR 6:1, all phases, all non-harmonically related outputs < -50 dBc/100 kHz; the sheet's stability test is a large-signal spurious-output test (its Note 1: specifications are not guaranteed over all conditions); Rollett K > 1 and mu > 1 (unconditional stability) is the criterion applied to the file, a small-signal test of the part with the file's terminations",
        finding="R24", digits=3, method="calculated",
        ood=f"the file is a 25 C measurement and stops at 8.5 GHz; {u['unstable_points']} of {u['points']} points are below 1, all at {u['unstable_f_ghz'][0]*1e3:.0f} to {u['unstable_f_ghz'][1]*1e3:.0f} MHz (|S22| up to {u['s22_max_unstable']:.3f}, above 0 dB, at the file's DC-blocked low-frequency calibration edge: a file artefact, none in band); the sheet's p2 stability test (a spurious-output test at Pout +28 dBm, VSWR 6:1, all phases) is a different, large-signal criterion",
        note="K and mu are about the part with the file's own reference terminations; the board's source and load are not the file's (R24). Out-of-band points below 1 are a measurement artefact, not covered by the sheet's large-signal stability test, which is a different criterion.")
    for r, nm in sb["no_file"].items():
        add(f"stab_{r.lower()}", "RFC-10", f"{r} ({nm}) stability factor: no S-parameter file on disk (R24)", "factor", None, None, "", parts=[r], finding="R24", method="not evaluated",
            reason=f"The {nm} sheet prints magnitude graphs of S11, S22, S12 and S21 only; the phase a stability factor needs is not published and no vendor file is on file: no value is invented")
    # ---------------------------------------------------------------- RFC-12
    hm = a["harmonics"]
    add("harm2_sma", "RFC-12", "Second harmonic (11.6 GHz) of the VCO at the PA-output plane, a ceiling: VCO -15 dBc typical (no maximum published), star 1 % low, pad at its 2.5 dB minimum, no DC block loss, PA gain taken at the file's last point 8.5 GHz (the PA's own harmonic is unpublished)", "dBm",
        hm["h2"]["dbm_ceiling"], hm["h2"]["dbm_ceiling"], f"ceiling for the VCO-sourced part, {hm['h2']['dbc_ceiling']:.1f} dBc under the typical PA-output fundamental; Z1 and U15 above the band are not on file (0 dB loss taken)",
        parts=["U10", "U12", "U14"], finding="R9", method="calculated", limit=HARM_LIMIT_DBM, ltype="max", role="reference", kind=HARM_KIND,
        ood="the VCO's harmonic level and output level are typical only (no maximum is published, so 'ceiling' holds only under that assumption); no vendor S-parameter file for U10, U12 or U15; the QPA9501's own harmonic is not published (R17); the PA's gain at 11.6 GHz is not on file; Z1 and U15 above the band are not on file",
        note=f"{hm['h2']['src']}; VCO 2nd at its output {hm['h2']['vco_dbm']:.1f} dBm. Emission limits: brd-10. The status word 'Above reference floor' is the shared tools' name for a level over a MAXIMUM reference ({HARM_LIMIT_DBM:.2f} dBm here); the tools have no 'above reference maximum' word, so it reads: over the reference maximum.")
    add("harm3_sma", "RFC-12", "Third harmonic (17.4 GHz) at the SMA: VCO -30 dBc typical; the chain at 17.4 GHz is not on file", "dBm", None, None, "", parts=["U10"], finding="R9", method="not evaluated",
        reason=hm["h3"]["missing"] + f"; the VCO's own 3rd at its output is {hm['h3']['vco_dbm']:.1f} dBm")
    add("harm_pa_own", "RFC-12", "Harmonic output generated by the QPA9501 U14 itself", "dBm", None, None, "", parts=["U14"], finding="R17", method="not evaluated", reason=hm["pa_own"] + ": the row is a flag, no bound is invented")
    return rows, meta



def build_summary(rows: dict[str, dict]) -> dict:
    return {"total_rows": len(rows), "flagged_rows": sum(1 for r in rows.values() if r["needs_depth"] or r["method"] == "not evaluated")}


def coverage_yaml(meta: list[dict], parts_all: list[str], nets_all: list[str], em_cached: bool = False) -> str:
    """The text of `coverage.yaml`: the subject, the exclusions and one row per META entry."""
    used_p = {p for m in meta for p in m["parts"]}
    used_n = {n for m in meta for n in m["nets"]}
    import re
    def q(s):
        return '"' + str(s).replace("\\", "\\\\").replace('"', "'") + '"'
    L = ["# Netlist-driven coverage of the rf_chain domain (brd-04, steps 4 to 9): RFC-01 to RFC-12.",
         "# Generated by `survey.py --coverage` from views.py META; a test keeps the two equal. Numbers come from sim/survey.json.",
         "survey: normal", "kicad: kicad", "subject:", '  title: "The TX, PLL-arm, LO and both receive chains of the 2-RX board, from the VCO and the SMAs to the mixer output"', "  parts:",
         f"    - {{ref: {q('(' + '|'.join(sorted(parts_all)) + ')')}}}", "  nets:"]
    for n in nets_all:
        L.append(f"    - {{net: {q(re.escape(n))}}}")
    ex_p = sorted(set(parts_all) - used_p)
    ex_n = sorted(set(nets_all) - used_n)
    L += ["excluded:",
          f"  - parts: [{{ref: {q('(' + '|'.join(ex_p) + ')')}}}]",
          "    reason: \"Series DC blocks, chokes, couplers, pads, baluns and terminations: each is a stage of the cascade (loss from a file or an assumed 0.1 dB per DC block, models/cascade.py and receive.py) or sits on the LO path behind the pad, whose level row (RFC-04) is the mixer end of the path\"",
          f"  - nets: [{{net: {q('(' + '|'.join(re.escape(n) for n in ex_n) + ')')}}}]",
          "    reason: \"Interior nets of the cascades (between a DC block and the next stage, or behind a balun leg): their loss is in the stage rows\"",
          *([] if em_cached else ["method_changes:", "  RFC-04: \"the coupler EM run is not cached for the current board and stackup, so the LO-level rows are an arithmetic bound with an ideal 15 dB coupler (the part's value field), flagged R18; the simulation row replaces them when the cache exists\""]),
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
