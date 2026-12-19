"""Coverage rows for `analysis/supply_noise/` (`brd-06`: SNS-01 to SNS-08).

Every number comes from a model's own output (`models/*.py`); nothing is typed here except limits that no model owns, each with its sheet page or
requirement in `limit_kind`. `META` is the human-facing text of each row; `coverage_yaml()` writes `coverage.yaml` from it (`survey.py --coverage`) and a test
keeps the committed file equal to it.

A row is flagged (`needs_depth`) when its margin is under 3 dB (dB units) or 10 % of the limit (other units), when it is out of range, or when no model backs
it; a flagged row carries a finding from `spec/findings.yaml`.
"""
from __future__ import annotations

import math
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
            digits=2, method="calculated", reason="", ood="", info="", note="", uses=(), placeholder=False, answers=None, limit_note=""):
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
                          "info": info, "out_of_range": ood, "reason": reason, "has_result": typ is not None, "limit_note": limit_note})


def build_summary(rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {"total_rows": len(rows), "flagged_rows": sum(1 for r in rows.values() if r["needs_depth"]),
            "by_status": {s: sum(1 for r in rows.values() if r["status"] == s) for s in sorted({r["status"] for r in rows.values()})}}


def build_rows(a: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """The rows of every analysis present in `a` (an analysis that is not built yet adds none)."""
    R = Rows()
    if "pins" in a:
        _pins(R, a["pins"])
    if "regs" in a:
        _regs(R, a["regs"], a.get("resonance"))
    if "ripple" in a:
        _ripple(R, a["pins"], a["ripple"])
    if "converter" in a:
        _converter(R, a["converter"], a["ripple"])
    if "tune" in a:
        _tune(R, a["tune"], a["pins"])
    if "mod" in a:
        _modulation(R, a["mod"], a.get("resonance"))
    if "keying" in a:
        _keying(R, a["keying"], a.get("resonance"))
    if "floors" in a:
        _floors(R, a["floors"], a.get("resonance"))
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
              info="Information", method="calculated", digits=3, uses=["power"], note=g["note"], limit_note=INVENTORY_NOTE)


# ----------------------------------------------------------------------------------------------------------------------- SNS-01, step 2
BEAD_PARTS = {"BLM18PG181SN1D": ["FB12", "FB14"], "BLM18KG221SN1D": [], "MPZ2012S101AT000": ["FB11"]}          # beads of the same part number not claimed by a sensitive pin's path
TI_REGS = {"U21", "U20", "U39", "U7"}        # TI parts, modelled from their sheets
TI_GAP = "a TI part, modelled from its datasheet curves in ngspice; no TI PSpice model is used (not approved by the user), so the vendor's own model is a gap"
TI_GAP_LP5 = ("the supply rejection ahead of this pin is U20's or U39's (LP5907, a TI part) from its datasheet curve (ti-lp5907-datasheet p10 Figure 5-20) in ngspice; no TI PSpice model is used (not approved by the user), "
              "so the vendor's own model of the regulator is a gap")
TI_GAP_TRF = ("the TRF37A73 (a TI part) gain against VCC is read from its datasheet curves (ti-trf37a73-datasheet p6 Figure 1); no TI PSpice model of the part is used (not approved by the user), so the vendor's model is a gap")
ZOUT_EXTRA = {"U20": (["C93"], ["/3V0"]), "U22": (["C100"], ["/5V"])}      # the output capacitor and net a regulator's output-impedance row also covers


def below_range_text(res: dict[str, Any] | None, keys: tuple[str, ...] = ("Y2:4", "U11:6", "U29:6,13,24")) -> str:
    """The sentence every affected row carries: the vendor bead model is used below its stated range at the series resonances of the bead with the capacitors of the net."""
    if not res:
        return ""
    parts = "; ".join(f"{res[k]['bead']} with {', '.join(res[k]['caps'])} ({res[k]['label']}) {res[k]['f0_typ_hz'] / 1e3:.0f} kHz typical, {res[k]['f0_min_hz'] / 1e3:.0f} kHz at minimum capacitance" for k in keys if k in res)
    return (f"the vendor bead model is valid 1 MHz to 3 GHz (0 A, 25 C) and is used here below it, at the series resonances: {parts}; the damping there is not on file (capacitor ESR 6.6 mohm typical, 50 mohm and "
            f"no ESR searched in the worst corner; the dielectric loss and the regulator's impedance are ignored, both bounds toward less damping; SN5)")


def _regs(R: Rows, g: dict[str, Any], res: dict[str, Any] | None = None) -> None:
    """The regulators' supply rejection at the buck tone (typical: flat past the last point; worst: the least rejection over the tones' range, 0.95 MHz to the 8th harmonic of the highest switching frequency, on the bound
    slope) and the beads' impedance. The tone at each pin is the row of the same pin after step 3."""
    names = {"U21": "TPS7A4901 U21 (12 V to 10 V)", "U20": "LP5907 U20 and U39 (3V0 and ADC 3V0)", "U22": "LD39200 U22 to U25 (5V, 1V8, 3V3A, 3V3D)", "U7": "TLV172 U7 (supply to tune line)", "U45": "LT6232 U45 (supply, referred to the input)"}
    for ref, d in g["rejection"].items():
        fl = d["last_hz"]
        note = (f"{d['sheet']} p{d['page']} {d['figure']}; last point {fl / 1e6:.3g} MHz at {d['last_db']:.1f} dB, then held flat (typical) or falling {max(20.0, d['slope_db_dec']):.1f} dB/decade (worst, a bound); "
                f"typical-only curve, no sheet minimum (the sheet gives no spread)")
        from analysis.supply_noise.models import paths as _paths
        f_top = _paths.N_HARM * IN.fsw_hz()["max"]
        past = fl < f_top
        fnd = "P36" if ref == "U22" else ("SN1" if past else ("P34" if ref == "U45" else ""))
        ood = (f"{d['sheet']} {d['figure']} ends at {fl / 1e6:.3g} MHz and the tones reach {f_top / 1e6:.3g} MHz (harmonic {_paths.N_HARM} of the highest switching frequency): past the last point the typical holds it and the worst "
               f"corner falls on the bound slope, a bound and not a sheet figure") if past else ""
        wf = d["worst_hz"]
        where = (f"the curve covers it: the least rejection of the tones' range is at {wf / 1e6:.2f} MHz, the last tone" if wf <= d["last_hz"] else
                 f"past the curve's last point, on the bound slope: the least rejection of the tones' range is at {wf / 1e6:.2f} MHz (flat extrapolation would give {d['worst_flat_db']:.1f} dB)")
        R.add(f"sns01_psrr_{ref.lower()}", "SNS-01", f"Supply rejection of the {names[ref]} at the switching tone 1.1 MHz (typical) and its least rejection over the tones' range, 0.95 MHz to the 8th harmonic of 1.25 MHz (worst)", "dB",
              d["fsw_typ_db"], d["worst_db"], f"worst: searched over {IN.fsw_hz()['min'] / 1e6:.2f} to {d['top_hz'] / 1e6:.1f} MHz, {where}", parts=[ref], info="Information",
              method="calculated", digits=1, finding=fnd, ood=ood, uses=["power"], limit_note=INVENTORY_NOTE,
              note=note + ("; the ST LD39200 model is not on file (P36); the sheet's table SVR (50 dB at 500 kHz) is above its Figure 17, the lower is used" if ref == "U22" else "") + (f"; {TI_GAP}" if ref in TI_REGS else ""))
    for ref, d in g["zout"].items():
        R.add(f"sns01_zout_{ref.lower()}", "SNS-01", f"Output impedance bound of {ref} ({d['rail']}): peak deviation over load step, with the recovery time constant", "ohm", d["typ"]["rpk_ohm"], d["worst"]["rpk_ohm"],
              f"worst: the step response of the worst corner; corner frequency {d['typ']['corner_hz'] / 1e3:.1f} kHz typical", parts=[ref, *ZOUT_EXTRA.get(ref, ([], []))[0]], nets=ZOUT_EXTRA.get(ref, ([], []))[1], info="Information", method="calculated", digits=3,
              uses=["power"], limit_note=INVENTORY_NOTE, note="no sheet plots an output impedance; RPK parallel L from the power hand-over step response" + (f"; {TI_GAP}" if ref in TI_REGS else ""))
    z = g["beads"]
    for m, d in z.items():
        fb = {"BLM18PG181SN1D": "FB1-FB3, FB5-FB8, FB12-FB14 (netlist value of FB4)", "BLM18KG221SN1D": "FB4 (its MPN: the netlist value and the MPN disagree)", "MPZ2012S101AT000": "FB11 (12 V input)"}[m]
        ood = ("FB4's value (BLM18PG181SN1D) and MPN (BLM18KG221SN1D) disagree; both screened, the larger tone kept (SN4)" if m == "BLM18KG221SN1D" else
               (below_range_text(res) if m == "BLM18PG181SN1D" else ""))
        R.add(f"sns01_bead_{m.lower()}", "SNS-01", f"{m} impedance at 1.1 MHz, from the vendor model ({fb})", "ohm", d["z_1p1mhz"], d["z_1mhz"], "worst: 1 MHz (the low end of the vendor model's validity)",
              parts=BEAD_PARTS[m], also={"parts": ["FB4"]} if m == "BLM18KG221SN1D" else None, info="Information", method="calculated", digits=3, ood=ood,
              finding={"BLM18KG221SN1D": "SN4", "BLM18PG181SN1D": "SN5"}.get(m, ""), limit_note=INVENTORY_NOTE,
              note="vendor .mod valid 1 MHz to 3 GHz at 0 A and 25 C; the bias loss under the load current is not applied (A-BIAS-BEAD)" + ("; FB4 is also the thermal finding T3 (closed): that one is the temperature rating, this one the part-number mismatch" if m == "BLM18KG221SN1D" else ""))


# ----------------------------------------------------------------------------------------------------------------------- SNS-01 and SNS-05, step 3
RAIL_CURVE = {"3V0": "ldo_lp5907", "ADC_3V0": "ldo_lp5907", "3V3A": "ldo_ld39200", "5V": "ldo_ld39200", "3V3D": "ldo_ld39200"}     # the rejection curve of the regulator that makes each rail
NETS_OF_ROW = {"sns01_c_u11": ["Net-(C49-Pad1)"], "sns01_c_u16": ["Net-(C58-Pad1)"]}                      # nets between a bead and an LNA's choke that no other row names
KNOB_TEXT = {"cap_min": "minimum capacitance (tolerance, DC bias, 70 C)", "esl_bound": "ESL from the self-resonance", "esr_worst": "ESR 50 mohm (A-ESR)", "mount": "0.5 nH mounting loop per capacitor (A-MOUNT)",
             "mode2": "the falling extrapolation past the last point of each rejection curve"}


def _ripple(R: Rows, pins: dict[str, Any], r: dict[str, Any]) -> None:
    """SNS-01: the largest single tone at each sensitive pin group. typ: typical capacitors, ripple current and 1.1 MHz, flat extrapolation of the rejection curves; worst: every knob of the
    worst corner together with the switching frequency swept over 0.95 to 1.25 MHz and both duty cycles; `knobs` names the one that decides when taken alone."""
    for g in pins["groups"]:
        if g["key"] not in r["groups"]:                    # U7's 10 V pin is fed from the 12 V ladder: its row comes with the tune line (tune.py)
            continue
        e = r["groups"][g["key"]]
        t, w = e["typ"]["top"], e["worst"]["top"]
        knobs = e["knobs"]
        decider = max(knobs, key=lambda k: knobs[k])
        corner = (f"worst: {e['buck']} tone n={w['n']} at {w['f_hz'] / 1e6:.3f} MHz, duty {w['duty']:.3f}; the typical corner's knob that raises it most alone is {KNOB_TEXT[decider]} "
                  f"({knobs[decider] / max(t['v'], 1e-30):.2f} times typical); damping searched: the largest tone is {e['damping']['worst'] * 1e6:.3g} uV with 50 mohm capacitor ESR and "
                  f"{e['damping']['worst_lo'] * 1e6:.3g} uV with none, the larger is the row's worst")
        fb4 = "; FB4 screened with both its netlist value and its MPN (the larger tone is kept)" if g["part"] == "U14" else ""
        from analysis.supply_noise.models import regulators as RG
        crv = RG.curves()[RAIL_CURVE[g["rail"]]]
        f_end = crv["points"][-1][0]
        past = max(t["f_hz"], w["f_hz"]) > f_end
        ood = (f"the {crv['sheet']} {crv['figure']} ends at {f_end / 1e6:.3g} MHz and the largest tone of the row is at {max(t['f_hz'], w['f_hz']) / 1e6:.3g} MHz: past the last point the typical holds it and the worst "
               f"corner falls on the bound slope") if past else ""
        R.add(g["row"].replace("sns01_c_", "sns01_v_"), "SNS-01", f"Largest buck tone at {g['label']} supply pin{'s' if len(g['pins']) > 1 else ''} {', '.join(g['pins'])} (from {e['buck']} through {g['rail']}"
              f"{' and ' + ' and '.join(g['series']) if g['series'] else ''})", "uV", t["v"] * 1e6, w["v"] * 1e6, corner, parts=[g["part"]], nets=NETS_OF_ROW.get(g["row"], []), info="Information", method="simulated", digits=3,
              finding="SN1" if past else ("P34" if g["row"] == "sns01_c_u8_vdd" else ""), ood=ood, uses=["power", "layout"], limit_note=RIPPLE_NOTE, note="tone peak at the pin; the regulator's own rejection from the datasheet curve, no board loading credit" + fb4 + (f"; {TI_GAP_LP5}" if g["rail"] in ("3V0", "ADC_3V0") else ""))


def _converter(R: Rows, c: dict[str, Any], r: dict[str, Any]) -> None:
    """SNS-05: the buck tones that reach U45's supply and the converter's supply, as the antenna-port level of the equivalent beat against the board's floor in one beat bin."""
    names = {"U45:4": ("sns05_u45", "IF amplifier U45 V+ (through its supply rejection and the IF gain)", "u45"), "U8:7,10,18,63": ("sns05_u8_vdd", "converter U8 VDD (no supply rejection published: 0 dB credit)", "u8"),
             "U8:32,49": ("sns05_u8_ovdd", "converter U8 OVDD (no supply rejection published: 0 dB credit)", "u8")}
    from analysis.supply_noise import inputs as IN
    ph = IN.board_nf()["placeholder"]
    for key, ent in c.items():
        rid, what, _ = names[key]
        t_is_u8 = key.startswith("U8")
        t, w = ent["typ"]["top"], ent["worst"]["top"]
        corner = (f"worst: n={w['n']} at {w['f_tone_hz'] / 1e6:.3f} MHz folds to {w['f_fold_hz'] / 1e3:.0f} kHz; {ent['worst']['out_of_band']} of {ent['worst']['out_of_band'] + ent['worst']['n_in_band']} "
                  f"tone and frequency combinations fold below 20 kHz and are not judged; IF gain case of the worst: {w['if_channel']} {w['if_column'].replace('_db', '')} column, one gain at the tone and at its fold, "
                  f"front end {w['fe_db']:.1f} dB")
        note = (f"typ margin {t['margin_db']:.1f} dB (tone n={t['n']}, {t['f_tone_hz'] / 1e6:.2f} MHz folded to {t['f_fold_hz'] / 1e3:.0f} kHz, {t['dbfs']:.1f} dBFS at the converter); the reference is the typical (vented) floor "
                f"of if_adc board_noise_figure at the folded frequency plus 10 log10(1/ramp time); that floor is a placeholder in if_adc (the user's antennas)"
                f"{'; the IF gain table ends below the tone: held at its last value (flagged)' if w['if_table_exceeded'] else ''}{'; ' + TI_GAP_LP5 if key == 'U8:7,10,18,63' else ''}; A-NG: the IF signal gain stands for the noise gain of U45; the 200 ohm sheet load of the dBm conversion is the one the if_adc IF gain refers to (read from its hand-over text)")
        R.add(rid, "SNS-05", f"Buck tone at the converter from the {what}", "dBm", t["p_ant_dbm"], w["p_ant_dbm"], corner, parts=[], also={"parts": [key.split(":")[0]]},
              limit=w["floor_dbm"], ltype="max", role="reference", kind=SPUR_LIMIT, info="Information", finding="I8", method="simulated",
              digits=1, uses=["if_adc", "rf_chain", "power"], placeholder=ph, note=note, ood="; ".join(x for x in (
                  "the if_adc IF gain table ends below the tone: held at its last value" if w["if_table_exceeded"] else "",
                  "the converter's sheet gives no supply rejection: 0 dB credit, a bound" if t_is_u8 else "") if x))


# ----------------------------------------------------------------------------------------------------------------------- SNS-02, step 4
def _tune(R: Rows, t: dict[str, Any], pins: dict[str, Any]) -> None:
    """SNS-02: the 12 V tones through U21 and U7 onto the tune line, as a VCO sideband on the TX and a spur on the leakage; U7's 10 V pin of SNS-01."""
    from analysis.supply_noise import inputs as IN
    from analysis.supply_noise.models import regulators as RG
    ct, cw = t["cases"]["typ"], t["cases"]["worst"]
    mt, mw, mf = ct["main"], cw["main"], cw["main_flat"]
    pll = t["pll"]["main"]
    up = f"{', '.join(f'{x:.2f}' for x in pll['unstable'])} GHz of the 40 MHz PFD case is linearly unstable (clocks) and is not evaluated"
    g7 = next(g for g in pins["groups"] if g["key"] == "U7:5")
    top10t, top10w = ct["top10"], cw["top10"]
    R.add("sns01_v_u7", "SNS-01", "Largest 12 V tone at U7's V+ pin (10 V rail), after U21's rejection: from the 12 V ladder of the three bucks' input pulses", "uV", top10t["v10_v"] * 1e6, top10w["v10_v"] * 1e6,
          f"worst: n={top10w['n']} at {top10w['f_hz'] / 1e6:.2f} MHz through the {top10w['topo']} feed with {top10w['variant']} pour inductance; U21's curve ends at 9.97 MHz and is read at its last value, "
          f"{top10w['rej_u21_db']:.1f} dB here", parts=["U7"], nets=[], info="Information", method="simulated", digits=3, finding="P33", uses=["power", "layout"],
          ood=(f"U21's rejection curve (TPS7A4901 Figure 14) ends at {RG.curves()['u21']['points'][-1][0] / 1e6:.3g} MHz and the worst tone is at {top10w['f_hz'] / 1e6:.3g} MHz: past the last point the worst corner falls on the bound slope"
               if top10w["f_hz"] > RG.curves()["u21"]["points"][-1][0] else ""),
          limit_note=RIPPLE_NOTE, note="the 12 V tone is the three bucks' input-current harmonics, in phase (magnitudes added), through FB11, C64, C70, C71, each buck's input capacitor, the pour inductance and C89; supply behind the jack taken ideal (A-SRC); " + TI_GAP.replace("a TI part", "U21 and U7 are TI parts"))
    sw, swt = t["sweep"], t["sweep_typ_corner"]
    lines = "; ".join(f"{k} {v['v'] * 1e3:.1f} mV" for k, v in sw.items())
    R.add("sns02_v12_u21", "SNS-02", "Largest 12 V tone at U21's input (the three bucks' input ripple through the 12 V ladder)", "mV", ct["top12"]["v"] * 1e3, cw["top12"]["v"] * 1e3,
          f"typ: n={ct['top12']['n']} at {ct['top12']['f_hz'] / 1e6:.2f} MHz, {ct['top12']['topo']} feed; worst: n={cw['top12']['n']} at {cw['top12']['f_hz'] / 1e6:.2f} MHz, {cw['top12']['topo']} feed, {cw['top12']['variant']} pour inductance",
          parts=["U21", "U17", "U18", "U19"], nets=[], info="Information", method="simulated", digits=3, uses=["power", "layout"], note=f"worst-corner sweep of the 12 V pour inductance (layout.yaml v12_trace_inductance, low / typ / high): {lines}")
    spread = max(v["v"] for v in sw.values()) / min(v["v"] for v in sw.values())
    R.add("sns02_v12_l_sweep", "SNS-02", "Spread of the 12 V tone at U21's input over the pour inductance range of the layout (low, typical, high) and the two ways U21 can be fed", "dB", 0.0, 20 * math.log10(spread),
          f"worst corner capacitors; the {max(sw, key=lambda k: sw[k]['v'])} feed is the larger", parts=[], also={"parts": ["U21"]}, info="Information", method="simulated", digits=2, uses=["layout"],
          note=f"typ-corner tone by feed and variant (mV): " + ", ".join(f"{k} {v['v'] * 1e3:.2f}" for k, v in swt.items()))
    U7_OOD = (f"U7's rejection curve (TLV172 Figure 6) ends at {RG.curves()['u7_tlv172']['points'][-1][0] / 1e3:.0f} kHz and the worst tone is at {cw['main_max_v_tune']['f_hz'] / 1e6:.3g} MHz: past the last point the worst corner "
              f"falls 20 dB per decade, a bound and not a sheet figure")
    vt, vw = mt["v_tune_v"], cw["main_max_v_tune"]["v_tune_v"]
    R.add("sns02_v_tune", "SNS-02", "Tone on the tune line at U7's output (the 12 V tone through U21's and U7's supply rejection and the stage's noise gain 1 + R6 / R5)", "uV", ct["main_max_v_tune"]["v_tune_v"] * 1e6, vw * 1e6,
          f"worst: n={cw['main_max_v_tune']['n']} at {cw['main_max_v_tune']['f_hz'] / 1e6:.2f} MHz; U7's curve ends at 961 kHz, so the worst corner falls 20 dB per decade past it ({cw['main_max_v_tune']['rej_u7_db']:.1f} dB here)",
          parts=[], also={"parts": ["U7"]}, info="Information", method="simulated", digits=3, uses=["clocks", "power", "layout"], placeholder=True, finding="P33", ood=U7_OOD, note=f"noise gain {t['gain']:.2f}; PSRR of the TLV172 referred to the input (sheet Figure 6, +PSRR); {TI_GAP.replace('a TI part', 'U21 and U7 are TI parts')}")
    R.add("sns02_tx_sideband", "SNS-02", "VCO sideband on the TX carrier from the tone on the tune line (small-angle FM, J1 / J0 = beta / 2, beta from the PLL tune-line transfer), 40 MHz PFD as built", "dBc", mt["sideband_tx_dbc"], mw["sideband_tx_dbc"],
          f"typ: {mt['band_ghz']:.2f} GHz, n={mt['n']} at {mt['f_hz'] / 1e6:.2f} MHz; worst: {mw['band_ghz']:.2f} GHz, n={mw['n']} at {mw['f_hz'] / 1e6:.2f} MHz (TX spur {mw['tx_spur_dbm']:.1f} dBm at {IN.tx_power()['high_dbm']:.1f} dBm TX); {up}",
          parts=[], also={"parts": ["U10"]}, info="Information", method="calculated", digits=1, uses=["clocks", "rf_chain"], placeholder=True, finding="P33", ood=U7_OOD, note=f"typical TX spur {mt['tx_spur_dbm']:.1f} dBm; the worst-corner row takes the bound slope past the end of each rejection curve; {TI_GAP.replace('a TI part', 'U21 and U7 are TI parts')}")
    from analysis.supply_noise.models import regulators as RG
    for case, rid, label in (("main", "sns02_leak_spur", "40 MHz PFD as built"), ("special", "sns02_leak_spur_20mhz", "20 MHz PFD special case (not the board as built)")):
        a, b = ct[case], cw[case]
        flat = f"; with the flat extrapolation of the curves instead the worst corner is {mf['p_ant_dbm']:.1f} dBm (n={mf['n']} at {mf['f_hz'] / 1e6:.2f} MHz, {mf['margin_db']:.1f} dB to the floor)" if case == "main" else ""
        # which basis the verdict stands on: the typical tone's distance past the end of U7's rejection curve, and what its rejection would be if extrapolated
        u7_end = RG.curves()["u7_tlv172"]["points"][-1][0]
        ext = f"{a['f_hz'] / u7_end:.2f}"
        basis = (f"the verdict rests on the typical: its tone (n={a['n']} at {a['f_hz'] / 1e6:.2f} MHz) is {ext} times the end of U7's curve ({u7_end / 1e3:.0f} kHz), rejection used {a['rej_u7_db']:.1f} dB "
                 f"({RG.rejection_db('u7_tlv172', a['f_hz'], mode=2):.1f} dB on the bound slope), so it hardly depends on the extrapolation; the worst corner is a bound: it takes U7's rejection falling "
                 f"20 dB per decade past the end of its curve, down to {b['rej_u7_db']:.1f} dB at its tone")
        R.add(rid, "SNS-02", f"VCO spur from the 12 V tones on the leakage: the sideband after the delayed TX mixes with the LO (range correlation 2 sin(pi f tau) / 2), referred to the antenna port; {label}", "dBm",
              a["p_ant_dbm"], b["p_ant_dbm"], f"typ: {a['band_ghz']:.2f} GHz, n={a['n']} at {a['f_hz'] / 1e6:.2f} MHz folds to {a['f_fold_hz'] / 1e3:.0f} kHz, margin {a['margin_db']:.1f} dB; "
              f"worst (bound slope): {b['band_ghz']:.2f} GHz, n={b['n']} at {b['f_hz'] / 1e6:.2f} MHz folds to {b['f_fold_hz'] / 1e3:.0f} kHz, margin {b['margin_db']:.1f} dB{flat}"
              f"{'; ' + IF_HOLD_CORNER if b['if_table_exceeded'] or a['if_table_exceeded'] else ''}", parts=[], also={"parts": ["U10"]},
              limit=b["floor_dbm"], ltype="max", role="reference", kind=SPUR_LIMIT, finding="P33", method="calculated", digits=1,
              ood=IF_HOLD_OOD if b["if_table_exceeded"] or a["if_table_exceeded"] else "",
              uses=["clocks", "rf_chain", "if_adc", "power", "layout"], placeholder=True,
              note=f"{basis}; {TI_GAP.replace('a TI part', 'U21 and U7 are TI parts')}; one IF gain (a channel and a table column) makes and refers each spur (N1); leakage {a['p_leak_dbm']:.1f} dBm (TX {IN.tx_power()['typ_dbm']:.1f} dBm less the {IN.leakage()['isolation_db']:.0f} dB isolation placeholder), delay {a['tau_s'] * 1e9:.2f} ns typical, {b['tau_s'] * 1e9:.2f} ns worst; {up}")


# ----------------------------------------------------------------------------------------------------------------------- SNS-03 and SNS-06, step 5
IF_HOLD_CORNER = ("IF gain held at the last value of the if_adc table (3 MHz) for the spur at the tone's frequency (the table runs 1 kHz to 3 MHz, if_adc validity); the gain of the chain falls there, "
                  "so the hold is an overestimate of the worst spur's level")
IF_HOLD_OOD = ("the if_adc IF gain table (1 kHz to 3 MHz, if_adc validity) ends below the spur's frequency: the gain is held at its value at 3 MHz, where the chain's gain is falling "
               "(typical 14.1 dB at 1 MHz, 0.7 dB at 3 MHz), so the held value overstates the spur at 10 MHz by an amount not on file (a bench or if_adc extension settles it)")
GAIN_OOD = "TRF37A73 Figure 1 (p6): the lowest VCC curve is 3.0 V and the board's 3V0 rail is 2.94 to 3.06 V (power.yaml): the lower half of the rail range is outside the curves, so the slope there is a bound"
SPUR_LIMIT = ("REQ-11, spec/limits.yaml spur_limit_dbm (status open, no value; formula spur <= kT0 + NF + 10 log10(1 / T)); the reference value used here is the board floor in one beat bin at the folded "
              "frequency (if_adc board_noise_figure, a placeholder), not a requirement")
NOISE_LIMIT = ("REQ-11, spec/limits.yaml leakage_phase_noise_dbm_hz (status open, no value; formula S_leak = P_tx - isolation + L(f) + 10 log10(4 sin^2(pi f tau))); the reference value used here is the thermal "
               "floor of the if_adc board noise figure at the antenna port (typical vented, a placeholder), not a requirement")
FLOOR_KIND = SPUR_LIMIT
RIPPLE_NOTE = ("limit: none of its own. REQ-11, spec/limits.yaml vco_supply_ripple_max_uv (status open, no value) is the limit of the VCO supply pin, and spur_limit_dbm (status open, no value) the one the "
               "downstream rows judge this tone against (SNS-02, SNS-03, SNS-05, SNS-06)")
INVENTORY_NOTE = ("limit: none; an input of the ripple rows. The requirement they serve is REQ-11: vco_supply_ripple_max_uv at the VCO pin and spur_limit_dbm elsewhere, both open in spec/limits.yaml, no value")


def _mrow(R: Rows, rid: str, ev: str, what: str, parts: list[str], t: dict, w: dict, *, finding: str, ood: str, note: str, uses: tuple = ("power", "clocks", "rf_chain", "if_adc"), extra: str = "") -> None:
    """One spur row: the antenna-port level of the worst tone (typical and worst corner) against the bin floor at its folded frequency."""
    wt, ww = t["worst"], w["worst"]
    if wt is None or ww is None:
        raise ValueError(f"{rid}: no tone of the row folds into the IF band")
    if wt["spur"]["if_table_exceeded"] or ww["spur"]["if_table_exceeded"]:
        ood = "; ".join(x for x in (ood, IF_HOLD_OOD) if x)
        extra = f"{extra}; {IF_HOLD_CORNER}"
    pt = f"{wt['point']:.2f} GHz, " if wt["point"] else ""
    pw = f"{ww['point']:.2f} GHz, " if ww["point"] else ""
    corner = (f"typ: {pt}n={wt['n']} at {wt['f_hz'] / 1e6:.2f} MHz folds to {wt['spur']['f_fold_hz'] / 1e3:.0f} kHz, margin {wt['spur']['margin_db']:.1f} dB; "
              f"worst: {pw}n={ww['n']} at {ww['f_hz'] / 1e6:.2f} MHz folds to {ww['spur']['f_fold_hz'] / 1e3:.0f} kHz{extra}")
    R.add(rid, ev, what, "dBm", wt["spur"]["p_ant_dbm"], ww["spur"]["p_ant_dbm"], corner, parts=[], also={"parts": parts}, limit=ww["spur"]["floor_dbm"], ltype="max", role="reference",
          kind=FLOOR_KIND, finding=finding, ood=ood, method="calculated", digits=1, uses=list(uses), placeholder=True,
          note=note + "; one IF gain (a channel and a table column) makes and refers each spur (N1)")


def _txs(t: dict, w: dict) -> str:
    a, b = t["tx_worst"], w["tx_worst"]
    return "" if a is None else f"TX sideband {a['tx_dbc']:.1f} dBc typical, {b['tx_dbc']:.1f} dBc worst (tone n={b['n']} at {b['f_hz'] / 1e6:.2f} MHz)"


def _modulation(R: Rows, m: dict[str, Any], res: dict[str, Any] | None = None) -> None:
    """SNS-03: ripple as FM (VCO pushing) and AM (PA, gain blocks, LNAs, mixer) through each part's sensitivity, as the spur on the leakage. SNS-06: clock supply ripple and 3V3D load noise."""
    v = m["vco"]
    _mrow(R, "sns03_vco_fm", "SNS-03", "FM of the VCO U10 from the ripple at its supply pin through the sheet's pushing figure (12 MHz/V at Vtune 5 V) and the PLL tune-line transfer, as the leakage spur", ["U10"], v["typ"], v["worst"],
          finding="P42", ood="HMC431 pushing is a typical value at Vtune = 5 V only (no minimum, maximum or curve); the bound takes it proportional to the tuning gain", uses=("power", "clocks", "rf_chain", "if_adc"),
          note=f"{TI_GAP_LP5}; {_txs(v['typ'], v['worst'])}; the VCO is inside the loop, so the tune-line transfer (loop-shaped) takes the place of the open-loop beta = K_push v / f; Kv(5 V) = {v['typ']['kv5_hz_per_v'] / 1e6:.1f} MHz/V")
    for rid, part, label, parts, finding, ood in (
            ("sns03_pa_am", "U14", "AM of the power amplifier U14 (VCC1 and VCC2 stage swings added) from the ripple at its supply pins", ["U14"], "P42", "QPA9501: the sheet gives no gain against VCC (every curve at VCC 5 V); bound: gain proportional to VCC"),
            ("sns03_mixer_am", "U29", "AM of the mixer U29 conversion gain from the ripple at its VPOS pins (ADL5802 Figure 8)", ["U29"], "SN3", "ADL5802 Figure 8 covers 4.75 to 5.25 V and the board's 5VF rail is 4.65 to 5.32 V (power.yaml): at both ends the slope is a bound, not a sheet figure")):
        a = m["am"][part]
        s = a["typ"]["sens"]
        _mrow(R, rid, "SNS-03", label + " as the leakage spur", parts, a["typ"], a["worst"], finding=finding, ood=ood,
              note=f"{_txs(a['typ'], a['worst'])}; S = {s['db_per_v']:.3f} dB/V typical, {a['worst']['sens']['db_per_v']:.3f} dB/V bound; {s['figure']}" + (f" (page {s['page']})" if s["page"] else "") +
              ("; the sheet's curve covers 4.75 to 5.25 V and the board's rail is 4.65 to 5.32 V (power.yaml): outside it the bound is not a sheet figure" if part == "U29" else ""))
    av, at_ = m["am"]["U29V"], m["am"]["U29T"]
    sv = av["typ"]["sens"]
    _mrow(R, "sns03_mixer_vset_am", "SNS-03", "AM of the mixer U29 conversion gain from the 5VF ripple on its VSET pin (R49 2 kohm from 5VF, R50 DNP: no divider, ratio 1; ADL5802 Figure 5 and Figure 29) as the leakage spur", ["U29"],
          av["typ"], av["worst"], finding="SN3",
          ood="ADL5802 gain against VSET (Figure 5 p7, Figure 29 p12) is plotted for VSET 2 to 5 V and 5VF is up to 5.32 V (power.yaml): above 5 V there is no curve and the slope is a bound; the curves are at 900 MHz, 1900 MHz and 2.5 GHz, none at the board's 5.8 GHz RF",
          note=f"{_txs(av['typ'], av['worst'])}; S = {sv['db_per_v']:.3f} dB/V typical (the largest slope of the last segment, 4.5 to 5 V, of the three curves), {av['worst']['sens']['db_per_v']:.3f} dB/V bound (the steepest segment of any); "
               f"the ripple reaches VSET unattenuated (no divider, no capacitor on the net, the pin's input impedance is not on file); the 5VF ripple moves the gain through VPOS and VSET at once: added (coherent), the mixer's AM spur is "
               f"{at_['typ']['worst']['spur']['p_ant_dbm']:.1f} dBm typical and {at_['worst']['worst']['spur']['p_ant_dbm']:.1f} dBm at the bound, margin {at_['worst']['worst']['spur']['margin_db']:.1f} dB at the bound "
               f"(S = {at_['worst']['sens']['db_per_v']:.3f} dB/V)")
    for rid, pair, label, parts, fnd, ood in (
            ("sns03_gain_am", ("U9", "U13"), "AM of the gain blocks U9 and U13 (TRF37A73) from the ripple at VCC (Figure 1, gain against VCC)", ["U9", "U13"], "SN3", GAIN_OOD),
            ("sns03_lna_am", ("U11", "U16"), "AM of the LNAs U11 and U16 (SKY65404-31) from the ripple at VCC", ["U11", "U16"], "P42", "SKY65404-31: the sheet gives no gain against VCC (curves at VCC 3 V only); bound: gain proportional to VCC; " + below_range_text(res, ("U11:6",)))):
        pick = lambda c: max((m["am"][p][c] for p in pair), key=lambda r: -r["worst"]["spur"]["margin_db"])  # noqa: E731
        t, w = pick("typ"), pick("worst")
        s, sw = t["sens"], w["sens"]
        _mrow(R, rid, "SNS-03", label + " as the leakage spur (the larger of the two parts)", parts, t, w, finding=fnd, ood=ood,
              note=(f"{TI_GAP_TRF}; " if rid == "sns03_gain_am" else "") + f"{TI_GAP_LP5}; S = {s['db_per_v']:.3f} dB/V typical, {sw['db_per_v']:.3f} dB/V bound ({s['figure']}{', page ' + str(s['page']) if s['page'] else ''}){' (no typical exists: both columns are the bound)' if s['kind'] == 'bound' else ''}; the two parts have the same rail and path, so the same tones" + ("; the 3V0 rail sits on the lowest VCC curve of the sheet" if s["kind"] == "sheet" else ""))
    R.add("sns03_u1_not_evaluated", "SNS-03", "PLL U1 supply ripple (AVDD, DVDD, SDVDD on 3V3A; charge-pump supply VP on 5V): the ADF4158 sheet has no charge-pump gain or reference-path sensitivity against supply", "uV", None, None,
          "not evaluated: no supply sensitivity of U1 is on file; its ripple levels are the sns01_v_u1 rows", parts=[], also={"parts": ["U1"]}, info="Decision needed", method="not evaluated", finding="SN2",
          reason="the ADF4158 sheet gives no supply sensitivity of the charge pump or the phase detector; the ripple at its pins is in sns01_v_u1_avdd and sns01_v_u1_vp, and no loop-gain change is evaluated", ood="no model backs it")
    c = m["clock"]
    ct, cw = c["typ"], c["worst"]
    f_ref = IN.clock_hz("y2")
    for rid, key, what, ood, parts in (
            ("sns06_y2_ref", "y2_fm", "Reference spur: FM of the 40 MHz TCXO Y2 from the ripple at its supply pin (the sheet's static frequency-voltage coefficient; worst: the larger of that and the buffer edge-timing estimate), through the PLL reference-to-output transfer",
             "the TCXO's dynamic supply sensitivity at kHz to MHz is not on file: a bench reading is needed; the static coefficient is the only sheet figure", ["Y2"]),
            ("sns06_u6_ref", "u6_ref", "Reference spur: timing shift of the clock buffer U6's edge to the PLL reference input (PL133-37 rise time, edge-timing estimate), through the PLL reference-to-output transfer",
             "the PL133-37 sheet gives no supply sensitivity of its delay: the figure is an estimate from its rise time (A-EDGE), not a bound, and a bench reading is needed", ["U6"])):
        _mrow(R, rid, "SNS-06", what, parts, ct[key], cw[key], finding="P5", ood=ood, uses=("power", "clocks", "rf_chain", "if_adc"),
              note=f"{_txs(ct[key], cw[key])}; reference {f_ref / 1e6:.0f} MHz; edge-timing estimate {cw['edge_s_per_v'] * 1e12:.0f} ps/V at the maximum rise time ({ct['edge_s_per_v'] * 1e12:.0f} ps/V at the typical one); TCXO {ct['tcxo_per_v'] * f_ref:.1f} Hz/V static")
    _mrow(R, "sns06_u6_adc", "SNS-06", "Jitter: timing shift of U6's edge to the converter clock, as sidebands of the leakage beat at the converter (estimate from the buffer rise time)", ["U6"], ct["u6_adc"], cw["u6_adc"], finding="P5",
          ood="the PL133-37 sheet gives no supply sensitivity of its delay: the figure is an estimate from its rise time (A-EDGE), not a bound, and a bench reading is needed",
          note=f"sideband {ct['u6_adc']['dbc_at_edge']:.1f} dBc typical, {cw['u6_adc']['dbc_at_edge']:.1f} dBc worst relative to an IF tone at {ct['u6_adc']['f_edge_hz'] / 1e6:.0f} MHz (the upper edge of the IF band of if_adc); the converter's own aperture jitter is in if_adc, not here")
    lt, lw = m["load"]["typ"], m["load"]["worst"]
    et, ew = lt["effects"], lw["effects"]
    for key, rid, what in (("y2_fm", "sns06_load_y2", "Digital load noise on 3V3D (FPGA current edge, an assumption) at Y2: the pulse train's lines through U25's output impedance and FB1, as FM of the TCXO"),
                           ("u6_ref", "sns06_load_u6", "Digital load noise on 3V3D at U6: the same lines as a timing shift to the PLL reference input")):
        _mrow(R, rid, "SNS-06", what, ["U25"] if key == "y2_fm" else ["U25"], et[key], ew[key], finding="P5",
              ood="the FPGA current edge is an assumption (A-FPGA): the power hand-over's published 3V3D step (0.48 A in 1 us) at the chirp repetition rate; the real FPGA activity is not on file; " + below_range_text(res, ("Y2:4",)),
              note=f"{_txs(et[key], ew[key])}; step {lt['step_a']:.3f} A, edge {lt['edge_s'] * 1e6:.1f} us, repetition {lt['prf_hz']:.1f} Hz, duty {lt['duty']:.3f}; U25 output impedance {lt['rpk_ohm'] * 1e3:.1f} mohm typical ({lw['rpk_ohm'] * 1e3:.1f} mohm worst) above its {1 / (2 * math.pi * lt['tau_s']) / 1e3:.1f} kHz corner",
              uses=("power", "clocks", "rf_chain", "if_adc"))

# ----------------------------------------------------------------------------------------------------------------------- SNS-04, step 6
def _keying(R: Rows, k: dict[str, Any], res: dict[str, Any] | None = None) -> None:
    """SNS-04: the PA enable step on 5V6 and 5V from the published step response (compact transient), and its lines in the IF band through the if_adc gain."""
    ct, cw = k["cases"]["typ"], k["cases"]["worst"]
    et, ew = ct["event"], cw["event"]

    def settle(c):
        e, p = c["event"], c["periodic"]
        return (f"settling shown: before the step every node within {max(e['n6']['pre_dev_v'], e['n5']['pre_dev_v']):.0e} V of nominal (limit 1 uV); end of the on hold within {max(e['n6']['tail_on_v'], e['n5']['tail_on_v']):.0e} V "
                f"and of the off hold within {max(e['n6']['tail_off_v'], e['n5']['tail_off_v']):.0e} V (limit 1 % of the peak); periodic: the last period differs from the one before by {p['period_diff_v']:.1e} V "
                f"({100 * p['period_diff_v'] / p['pp_v']:.1e} % of the {p['pp_v'] * 1e3:.0f} mV peak to peak); settled: {'yes' if e['settled'] and p['settled'] else 'NO'}")
    both = f"typ: {settle(ct)}; worst: {settle(cw)}"
    from analysis.supply_noise.models import sheets as SH
    dw = cw["dropout"]
    z_step = cw["z5"]["step_a"]
    drop = (f"worst corner starts 5V6 at {dw['start_5v6_v']:.3f} V (the rated-bound minimum of power.yaml; ambient minimum {IN.rail_v('5V6', 'ambient')['min']:.3f} V) and the {-ew['n6']['peak_v'] * 1e3:.0f} mV dip takes it to {dw['v6_min_v']:.3f} V; "
            f"U22 passes it only while 5V6 less its dropout ({dw['vdo_v'] * 1e3:.0f} mV at the total current of {dw['i_total_a']:.3f} A, U22's maximum input current of power.yaml regulator_inputs with the PA on, base load plus the {z_step:.4f} A step; 0.125 ohm from the sheet's 250 mV maximum at 2 A, p6 and p7; the first version scaled it to the step alone) is above 5.000 V: "
            + (f"here it is not ({dw['headroom_v'] * 1e3:.0f} mV), U22 is in dropout and its output follows its input with no rejection (the linear rejection of {cw['svr_gain']:.1e} does not hold there)" if dw["in_dropout"] else "it is"))
    R.add("sns04_v5", "SNS-04", "5V rail minimum at the PA enable step (U22 output node, after its 0 to 0.62 A load step; typical, and the worst corner with the larger step)", "V", et["n5"]["v_min"], ew["n5"]["v_min"],
          f"worst: dip {-ew['n5']['peak_v'] * 1e3:.1f} mV in the deck ({ew['n5']['published_peak_v'] * -1e3:.1f} mV in the published step response, which has no dropout); {drop}; recovery to 20 % in {ew['n5']['t20_s'] * 1e6:.1f} us, "
          f"{ew['n5']['published_t20_s'] * 1e6:.1f} us published; 5V's own tolerance (4.700 to 5.318 V rated, power.yaml) is not combined with it; {both}", parts=[], also={"parts": ["U22", "U14"]}, limit=SH.QPA_VCC_MIN_V, ltype="min",
          kind="QPA9501 VCC1 to VCC3 recommended minimum 3.15 V (qorvo-qpa9501-datasheet p2, Recommended Operating Conditions), at the 5V node (FB4 and the PA's own decoupling are not in the deck)",
          method="simulated", digits=4, uses=["power"], finding="P36",
          ood="the ST LD39200 model is not on file: U22's closed-loop output impedance is the parallel R and L of the published step response, not a model of its loop",
          note=f"U22's closed-loop impedance is the parallel R and L of the published step response ({ct['z5']['rpk_ohm'] * 1e3:.1f} mohm, {ct['z5']['tau_s'] * 1e6:.1f} us typical); the FB13 and 5VF capacitor branch makes the deck's recovery "
               f"slower than the published 9.7 us (without that branch the deck gives the published recovery); U22's own model is not on file (P36)")
    # round 2 (G2): the same 5V node feeds the mixer's VPOS through FB13 (4.75 V minimum, adl5802 p3 Table 1) and the PLL's VP through FB2; the binding limit is the mixer's, after FB13's DC drop
    # (the sheet's DCR times the mixer's current of power.yaml, the way power.yaml rates the pin).
    dcr, imx = IN.bead_dcr_ohm(), IN.load_item("u29_vpos")
    d_t, d_w = dcr["typ"] * imx["typ_a"], dcr["worst"] * imx["max_a"]
    vf_t, vf_w = et["n5"]["v_min"] - d_t, ew["n5"]["v_min"] - d_w
    u1 = next(r for r in IN.rail_at_pin("U1") if "VP" in r["pin_group"] and r["rail"] == "5V")
    vp_w = ew["n5"]["v_min"] - u1["drop_max_mv"] * 1e-3
    R.add("sns04_v5f", "SNS-04", "5VF at the mixer U29 VPOS pins (6, 13, 24) at the PA enable step: the 5V node minimum of sns04_v5 less FB13's DC drop (sheet DCR times the mixer's current of power.yaml)", "V", vf_t, vf_w,
          f"worst: 5V node {ew['n5']['v_min']:.4f} V at the larger step less {d_w * 1e3:.1f} mV in FB13 ({dcr['worst']:.2f} ohm after testing x {imx['max_a']:.2f} A maximum); typ: {et['n5']['v_min']:.4f} V less {d_t * 1e3:.1f} mV "
          f"({dcr['typ']:.2f} ohm initial maximum x {imx['typ_a']:.2f} A); margin {vf_w - SH.ADL5802_VPOS_MIN_V:.3f} V at the worst corner, {100 * (vf_w - SH.ADL5802_VPOS_MIN_V) / SH.ADL5802_VPOS_MIN_V:.2f} % of the minimum "
          f"(the flag line is 10 %); 5V's own tolerance (4.700 V rated minimum, power.yaml) is not combined with it: the static 5VF minimum of power.yaml is already 4.646 V, {abs(next(r for r in IN.rail_at_pin('U29') if r['rail'] == '5V')['margin_mv']):.0f} mV under 4.75 V (P14)",
          parts=[], also={"parts": ["U29", "FB13", "U1", "FB2"]}, limit=SH.ADL5802_VPOS_MIN_V, ltype="min",
          kind="ADL5802 VPOS supply voltage minimum 4.75 V (adi-adl5802-datasheet p3, Table 1); the same node feeds the ADF4158 VP through FB2, whose minimum is AVDD, 3.3 V (adi-adf4158-datasheet p4, Table 1): "
               f"{vp_w:.3f} V at the worst corner there ({vp_w - SH.ADF4158_VP_MIN_V:.2f} V margin, FB2's drop of {u1['drop_max_mv']:.1f} mV from power.yaml), not binding",
          method="simulated", digits=4, uses=["power"], finding="P14",
          ood="the ST LD39200 model is not on file: U22's closed-loop output impedance is the parallel R and L of the published step response, not a model of its loop (P36); the bead's DCR is the sheet's maximum (no typical is published) and the mixer's current its sheet value",
          note="the 5V node is the sns04_v5 deck (U22 in dropout at the worst corner); the mixer's steady current through FB13 is a DC drop on top of the dip, no dynamic effect; 5VF's ripple at the keying lines is sns04_if; the row's verdict is the "
               "mixer's supply range, the part of P14 that the PA enable step takes the node closest to")
    R.add("sns04_v56", "SNS-04", "5V6 rail minimum at the PA enable step (U19 output node)", "V", et["n6"]["v_min"], ew["n6"]["v_min"],
          f"worst: starts at {dw['start_5v6_v']:.3f} V (rated-bound minimum), dip {-ew['n6']['peak_v'] * 1e3:.0f} mV in the deck, {-ew['n6']['published_peak_v'] * 1e3:.0f} mV published; recovery to 20 % in {ew['n6']['t20_s'] * 1e6:.1f} us, {ew['n6']['published_t20_s'] * 1e6:.1f} us published; {both}",
          parts=[], also={"parts": ["U19"]}, info="Information", method="simulated", digits=4, uses=["power"],
          note=f"U19's closed-loop impedance from the published step response ({ct['z6']['rpk_ohm'] * 1e3:.0f} mohm, {ct['z6']['tau_s'] * 1e6:.1f} us typical); {100 * ct['svr_gain']:.3f} % of the dip reaches 5V through U22's supply rejection at {ct['svr_corner_hz'] / 1e3:.1f} kHz")
    t, w = ct["level"]["top"], cw["level"]["top"]
    conv = cw["level"]["conv"]
    R.add("sns04_if", "SNS-04", "PA keying ripple in the IF band: the lines of the chirp-rate keying on the mixer's 5VF, through the IF pull-up mismatch and the IF gain to the antenna port", "dBm", t["p_ant_dbm"], w["p_ant_dbm"],
          f"typ: line k={t['k']} at {t['f_tone_hz'] / 1e3:.1f} kHz (IF gain {t['if_make_db']:.1f} dB), margin {t['margin_db']:.1f} dB; worst: k={w['k']} at {w['f_tone_hz'] / 1e3:.1f} kHz, {w['v_5vf_v'] * 1e3:.1f} mV on 5VF, "
          f"{w['v_diff_v'] * 1e6:.0f} uV differential at the IF pins (pull-up mismatch 2 %, Rp = R), IF gain {w['if_make_db']:.1f} dB to make and {w['if_ref_db']:.1f} dB to refer; {cw['level']['n_out_of_band']} of the lines "
          f"fold below 20 kHz and are not judged; IF gain case of the worst: {w['if_channel']} {w['if_column'].replace('_db', '')} column, one gain at the line and at its fold; 5V in dropout at the worst corner: "
          f"{'yes' if dw['in_dropout'] else 'no'}; damping searched: the largest line on 5VF is {cw['damping']['esr50_peak_v'] * 1e3:.1f} mV with 50 mohm capacitor ESR and {cw['damping']['lossless_peak_v'] * 1e3:.1f} mV with none, the larger is used; {both}", parts=[], also={"parts": ["U29", "FB13"]}, limit=w["floor_dbm"], ltype="max", role="reference", kind=FLOOR_KIND, finding="P35",
          ood="the mixer's IF common-mode behaviour is not on file: the conversion rests on the pull-up mismatch (A-CM); " + below_range_text(res, ("U29:6,13,24",)), method="simulated", digits=1, uses=["power", "if_adc", "rf_chain"], placeholder=True,
          note=f"typical: one pull-up 1 % off (0402WGF499JTCE, F = +-1 %) and Rp = half the mixer's 240 ohm differential output impedance ({ct['level']['conv']['ratio'] * 1e3:.2f} mV per V); worst: 2 % and the Rp that makes the divider's slope "
               f"largest, 1 / 4R ({conv['ratio'] * 1e3:.2f} mV per V); no credit is taken for the IF network's high-pass; the converter sees the line through the gain of if_adc, whose reference is the mixer's differential output into 200 ohm (A-IFG)")

# ----------------------------------------------------------------------------------------------------------------------- SNS-07 and SNS-08, step 7
def _floors(R: Rows, f: dict[str, Any], res: dict[str, Any] | None = None) -> None:
    """SNS-07: the receive floor from the phase noise on the TX leakage (the formula of leakage_phase_noise_dbm_hz) against the board's thermal floor. SNS-08: the regulators' own noise."""
    for case, rid, label in (("main", "sns07_leak_noise", "40 MHz PFD as built"), ("special", "sns07_leak_noise_20mhz", "20 MHz PFD special case (not the board as built)")):
        t, w = f["leak"][f"{case}/typ"]["top"], f["leak"][f"{case}/worst"]["top"]
        R.add(rid, "SNS-07", f"Noise density the phase noise adds at the antenna port through the TX leakage: S = P_tx - isolation + L(f) + 10 log10(4 sin^2(pi f tau)), worst over the IF band, {label}", "dBm/Hz",
              t["s_dbm_hz"], w["s_dbm_hz"],
              f"typ: {t['band_ghz']:.2f} GHz, beat f = {t['f_hz'] / 1e3:.0f} kHz, L and the sin term taken at the offset {t['f_off_hz'] / 1e3:.1f} kHz from the LO (the output at f holds the offsets f -/+ f_b of the leakage beat f_b = {t['beat_hz'] / 1e3:.1f} kHz; "
              f"{t['shift_db']:+.1f} dB against evaluating at f itself), L = {t['l_dbc_hz']:.1f} dBc/Hz, 4 sin^2 term {t['rc_db']:.1f} dB, tau {t['tau_s'] * 1e9:.1f} ns, P_tx {t['p_tx_dbm']:.1f} dBm: margin {t['margin_db']:.1f} dB, "
              f"isolation at which it equals the floor {t['iso_for_floor_db']:.1f} dB; worst: {w['band_ghz']:.2f} GHz, beat f = {w['f_hz'] / 1e3:.0f} kHz, offset {w['f_off_hz'] / 1e3:.1f} kHz (f_b = {w['beat_hz'] / 1e3:.1f} kHz; {w['shift_db']:+.1f} dB against evaluating at f), L = {w['l_dbc_hz']:.1f} dBc/Hz, term {w['rc_db']:.1f} dB, tau {w['tau_s'] * 1e9:.0f} ns, "
              f"P_tx {w['p_tx_dbm']:.1f} dBm: isolation needed {w['iso_for_floor_db']:.1f} dB",
              parts=[], also={"parts": ["U1", "U10", "Y2"]}, limit=w["floor_dbm_hz"], ltype="max", role="reference", kind=NOISE_LIMIT,
              finding="R3", method="calculated", digits=1, uses=["clocks", "rf_chain", "if_adc"], placeholder=True,
              note="formula of spec/limits.yaml leakage_phase_noise_dbm_hz (status open), applied over beat frequencies in the IF band grid of the board noise figure; the isolation is the placeholder of rf_chain (the user's antennas); "
                   "the worst corner takes the 3 m path, the high TX power and every stable band point of the case; both corners are judged against the typical floor (conservative: the worst-hot floor is higher)")
    sn = f["supply"]
    for key, rid, what, parts, finding, ood in (
            ("vco", "sns08_vco", "Regulator noise at the VCO: U20's output noise (LP5907 Figure 5-17) through FB3 and the pin's decoupling, as FM through the pushing figure and the PLL tune-line transfer, worst over the IF band", ["U10", "U20"], "P42",
             "HMC431 pushing is a typical value at Vtune = 5 V only; the bound takes it proportional to the tuning gain"),
            ("tune", "sns08_tune", "Regulator noise on the tune line: U21's output noise (TPS7A4901 Figure 27) through U7's supply rejection and the stage's noise gain, as FM through the PLL tune-line transfer, worst over the IF band", ["U21", "U7"], "P33",
             f"TPS7A4901 Figure 27 ends at 100 kHz: {sn['worst']['tune']['n_past']} of the {sn['worst']['tune']['n']} grid points of the worst corner lie past it (typical holds the last value, worst the 20 kHz hump); the board runs 10 V out of 12 V, the plot is at 5 V and 1.2 V"),
            ("gain_blocks", "sns08_gain_blocks", "Regulator noise at the gain blocks U9 and U13: U20's output noise through FB5 and FB7 and the pin's decoupling, as AM through the TRF37A73 gain against VCC, worst over the IF band", ["U9", "U13"], "SN3", GAIN_OOD),
            ("lnas", "sns08_lnas", "Regulator noise at the LNAs U11 and U16: U20's output noise through FB6 and FB8 and L2, L4, as AM through the gain-proportional-to-supply bound (the SKY65404-31 sheet gives no gain against VCC)", ["U11", "U16"], "P42",
             "SKY65404-31: no gain against VCC in the sheet; the bound is gain proportional to VCC, and it is the typical too; " + below_range_text(res, ("U11:6",)))):
        t, w = sn["typ"][key]["top"], sn["worst"][key]["top"]
        extra = f"; v_n at the pin {w['v_pin_v'] * 1e9:.2f} nV/rtHz worst" if "v_pin_v" in w else ""
        R.add(rid, "SNS-08", what, "dBm/Hz", t["s_dbm_hz"], w["s_dbm_hz"],
              f"typ: {t['band_ghz']:.2f} GHz, f = {t['f_hz'] / 1e3:.0f} kHz, margin {t['margin_db']:.1f} dB; worst: {w['band_ghz']:.2f} GHz, f = {w['f_hz'] / 1e3:.0f} kHz{extra}", parts=[], also={"parts": parts}, limit=w["floor_dbm_hz"], ltype="max",
              role="reference", kind=NOISE_LIMIT, finding=finding, ood=ood, method="calculated", digits=1,
              uses=["clocks", "rf_chain", "if_adc"], placeholder=True,
              note=("noise densities are read from the sheets' plots (+-10 %): LP5907 0.020 uV/rtHz typical and 0.030 bound from 10 kHz to 1 MHz (Figure 5-17 p9), TPS7A4901 the Figure 27 curve (p11); "
                    "the voltage transfer from the rail to the pin is the stored deck of the pin's path (no regulator output impedance credit: the rail is an ideal source), the larger of the damped (ESR 50 mohm) and the low-damping (no ESR) deck of the worst corner at each frequency; "
                    "U20 and U21 are TI parts, modelled from their datasheet plots: no TI PSpice model is used (not approved by the user), so the vendor's own model is a gap; the leakage is the placeholder isolation"))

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
        if m.get("limit_note"):
            L.append(f"    note: {q(m['limit_note'])}")
    return "\n".join(L) + "\n"
