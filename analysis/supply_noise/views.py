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
    if "regs" in a:
        _regs(R, a["regs"])
    if "ripple" in a:
        _ripple(R, a["pins"], a["ripple"])
    if "converter" in a:
        _converter(R, a["converter"], a["ripple"])
    if "tune" in a:
        _tune(R, a["tune"], a["pins"])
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


# ----------------------------------------------------------------------------------------------------------------------- SNS-01, step 2
def _regs(R: Rows, g: dict[str, Any]) -> None:
    """The regulators' supply rejection at the buck tone (typical: flat past the last point; worst: the 5th harmonic at the highest switching frequency, falling at the bound
    slope) and the beads' impedance. The tone at each pin is the row of the same pin after step 3."""
    names = {"U21": "TPS7A4901 U21 (12 V to 10 V)", "U20": "LP5907 U20 and U39 (3V0 and ADC 3V0)", "U22": "LD39200 U22 to U25 (5V, 1V8, 3V3A, 3V3D)", "U7": "TLV172 U7 (supply to tune line)", "U45": "LT6232 U45 (supply, referred to the input)"}
    for ref, d in g["rejection"].items():
        fl = d["last_hz"]
        note = (f"{d['sheet']} p{d['page']} {d['figure']}; last point {fl / 1e6:.3g} MHz at {d['last_db']:.1f} dB, then held flat (typical) or falling {max(20.0, d['slope_db_dec']):.1f} dB/decade (worst, a bound); "
                f"typical-only curve, no sheet minimum (the sheet gives no spread)")
        fnd = "P36" if ref == "U22" else ""
        R.add(f"sns01_psrr_{ref.lower()}", "SNS-01", f"Supply rejection of the {names[ref]} at the switching tone 1.1 MHz (typical) and at the 5th harmonic of 1.25 MHz (worst)", "dB",
              d["fsw_typ_db"], d["h5_bound_db"], f"worst: 6.25 MHz on the bound slope (flat extrapolation would give {d['h5_flat_db']:.1f} dB)", parts=[ref], info="Information",
              method="calculated", digits=1, finding=fnd, uses=["power"], note=note + ("; the ST LD39200 model is not on file (P36); the sheet's table SVR (50 dB at 500 kHz) is above its Figure 17, the lower is used" if ref == "U22" else ""))
    for ref, d in g["zout"].items():
        R.add(f"sns01_zout_{ref.lower()}", "SNS-01", f"Output impedance bound of {ref} ({d['rail']}): peak deviation over load step, with the recovery time constant", "ohm", d["typ"]["rpk_ohm"], d["worst"]["rpk_ohm"],
              f"worst: the step response of the worst corner; corner frequency {d['typ']['corner_hz'] / 1e3:.1f} kHz typical", parts=[], also={"parts": [ref]}, info="Information", method="calculated", digits=3,
              uses=["power"], note="no sheet plots an output impedance; RPK parallel L from the power hand-over step response")
    z = g["beads"]
    for m, d in z.items():
        fb = {"BLM18PG181SN1D": "FB1-FB3, FB5-FB8, FB12-FB14 (netlist value of FB4)", "BLM18KG221SN1D": "FB4 (its MPN: the netlist value and the MPN disagree)", "MPZ2012S101AT000": "FB11 (12 V input)"}[m]
        ood = "FB4's value (BLM18PG181SN1D) and MPN (BLM18KG221SN1D) disagree; both screened" if m == "BLM18KG221SN1D" else ""
        R.add(f"sns01_bead_{m.lower()}", "SNS-01", f"{m} impedance at 1.1 MHz, from the vendor model ({fb})", "ohm", d["z_1p1mhz"], d["z_1mhz"], "worst: 1 MHz (the low end of the vendor model's validity)",
              parts=[], also={"parts": ["FB4"] if m == "BLM18KG221SN1D" else (["FB11"] if m.startswith("MPZ") else ["FB3"])}, info="Information", method="calculated", digits=3, ood=ood,
              finding="T3" if ood else "", note="vendor .mod valid 1 MHz to 3 GHz at 0 A and 25 C; the bias loss under the load current is not applied (A-BIAS-BEAD)")


# ----------------------------------------------------------------------------------------------------------------------- SNS-01 and SNS-05, step 3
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
                  f"({knobs[decider] / max(t['v'], 1e-30):.2f} times typical)")
        fb4 = "; FB4 screened with both its netlist value and its MPN (the larger tone is kept)" if g["part"] == "U14" else ""
        R.add(g["row"].replace("sns01_c_", "sns01_v_"), "SNS-01", f"Largest buck tone at {g['label']} supply pin{'s' if len(g['pins']) > 1 else ''} {', '.join(g['pins'])} (from {e['buck']} through {g['rail']}"
              f"{' and ' + ' and '.join(g['series']) if g['series'] else ''})", "uV", t["v"] * 1e6, w["v"] * 1e6, corner, parts=[g["part"]], nets=[], info="Information", method="simulated", digits=3,
              finding="", uses=["power", "layout"], note="tone peak at the pin; the regulator's own rejection from the datasheet curve, no board loading credit" + fb4)


def _converter(R: Rows, c: dict[str, Any], r: dict[str, Any]) -> None:
    """SNS-05: the buck tones that reach U45's supply and the converter's supply, as the antenna-port level of the equivalent beat against the board's floor in one beat bin."""
    names = {"U45:4": ("sns05_u45", "IF amplifier U45 V+ (through its supply rejection and the IF gain)", "u45"), "U8:7,10,18,63": ("sns05_u8_vdd", "converter U8 VDD (no supply rejection published: 0 dB credit)", "u8"),
             "U8:32,49": ("sns05_u8_ovdd", "converter U8 OVDD (no supply rejection published: 0 dB credit)", "u8")}
    from analysis.supply_noise import inputs as IN
    ph = IN.board_nf()["placeholder"]
    for key, ent in c.items():
        rid, what, _ = names[key]
        t, w = ent["typ"]["top"], ent["worst"]["top"]
        corner = (f"worst: n={w['n']} at {w['f_tone_hz'] / 1e6:.3f} MHz folds to {w['f_fold_hz'] / 1e3:.0f} kHz; {ent['worst']['out_of_band']} of {ent['worst']['out_of_band'] + ent['worst']['n_in_band']} "
                  f"tone and frequency combinations fold below 20 kHz and are not judged")
        note = (f"typ margin {t['margin_db']:.1f} dB (tone n={t['n']}, {t['f_tone_hz'] / 1e6:.2f} MHz folded to {t['f_fold_hz'] / 1e3:.0f} kHz, {t['dbfs']:.1f} dBFS at the converter); the reference is the typical (vented) floor "
                f"of if_adc board_noise_figure at the folded frequency plus 10 log10(1/ramp time); that floor is a placeholder in if_adc (the user's antennas)"
                f"{'; the IF gain table ends below the tone: held at its last value (flagged)' if w['if_table_exceeded'] else ''}; A-NG: the IF signal gain stands for the noise gain of U45")
        R.add(rid, "SNS-05", f"Buck tone at the converter from the {what}", "dBm", t["p_ant_dbm"], w["p_ant_dbm"], corner, parts=[], also={"parts": [key.split(":")[0]]},
              limit=w["floor_dbm"], ltype="max", role="reference", kind="board floor in one beat bin at the folded frequency (if_adc board_noise_figure, placeholder)", info="Information", finding="I8", method="simulated",
              digits=1, uses=["if_adc", "rf_chain", "power"], placeholder=ph, note=note)


# ----------------------------------------------------------------------------------------------------------------------- SNS-02, step 4
def _tune(R: Rows, t: dict[str, Any], pins: dict[str, Any]) -> None:
    """SNS-02: the 12 V tones through U21 and U7 onto the tune line, as a VCO sideband on the TX and a spur on the leakage; U7's 10 V pin of SNS-01."""
    from analysis.supply_noise import inputs as IN
    ct, cw = t["cases"]["typ"], t["cases"]["worst"]
    mt, mw, mf = ct["main"], cw["main"], cw["main_flat"]
    pll = t["pll"]["main"]
    up = f"{', '.join(f'{x:.2f}' for x in pll['unstable'])} GHz of the 40 MHz PFD case is linearly unstable (clocks) and is not evaluated"
    g7 = next(g for g in pins["groups"] if g["key"] == "U7:5")
    top10t, top10w = ct["top10"], cw["top10"]
    R.add("sns01_v_u7", "SNS-01", "Largest 12 V tone at U7's V+ pin (10 V rail), after U21's rejection: from the 12 V ladder of the three bucks' input pulses", "uV", top10t["v10_v"] * 1e6, top10w["v10_v"] * 1e6,
          f"worst: n={top10w['n']} at {top10w['f_hz'] / 1e6:.2f} MHz through the {top10w['topo']} feed with {top10w['variant']} pour inductance; U21's curve ends at 9.97 MHz and is read at its last value, "
          f"{top10w['rej_u21_db']:.1f} dB here", parts=["U7"], nets=[], info="Information", method="simulated", digits=3, finding="P33", uses=["power", "layout"],
          note="the 12 V tone is the three bucks' input-current harmonics, in phase (magnitudes added), through FB11, C64, C70, C71, each buck's input capacitor, the pour inductance and C89; supply behind the jack taken ideal (A-SRC)")
    sw, swt = t["sweep"], t["sweep_typ_corner"]
    lines = "; ".join(f"{k} {v['v'] * 1e3:.1f} mV" for k, v in sw.items())
    R.add("sns02_v12_u21", "SNS-02", "Largest 12 V tone at U21's input (the three bucks' input ripple through the 12 V ladder)", "mV", ct["top12"]["v"] * 1e3, cw["top12"]["v"] * 1e3,
          f"typ: n={ct['top12']['n']} at {ct['top12']['f_hz'] / 1e6:.2f} MHz, {ct['top12']['topo']} feed; worst: n={cw['top12']['n']} at {cw['top12']['f_hz'] / 1e6:.2f} MHz, {cw['top12']['topo']} feed, {cw['top12']['variant']} pour inductance",
          parts=["U21"], nets=[], info="Information", method="simulated", digits=3, uses=["power", "layout"], note=f"worst-corner sweep of the 12 V pour inductance (layout.yaml v12_trace_inductance, low / typ / high): {lines}")
    spread = max(v["v"] for v in sw.values()) / min(v["v"] for v in sw.values())
    R.add("sns02_v12_l_sweep", "SNS-02", "Spread of the 12 V tone at U21's input over the pour inductance range of the layout (low, typical, high) and the two ways U21 can be fed", "dB", 0.0, 20 * math.log10(spread),
          f"worst corner capacitors; the {max(sw, key=lambda k: sw[k]['v'])} feed is the larger", parts=[], also={"parts": ["U21"]}, info="Information", method="simulated", digits=2, uses=["layout"],
          note=f"typ-corner tone by feed and variant (mV): " + ", ".join(f"{k} {v['v'] * 1e3:.2f}" for k, v in swt.items()))
    vt, vw = mt["v_tune_v"], cw["main_max_v_tune"]["v_tune_v"]
    R.add("sns02_v_tune", "SNS-02", "Tone on the tune line at U7's output (the 12 V tone through U21's and U7's supply rejection and the stage's noise gain 1 + R6 / R5)", "uV", ct["main_max_v_tune"]["v_tune_v"] * 1e6, vw * 1e6,
          f"worst: n={cw['main_max_v_tune']['n']} at {cw['main_max_v_tune']['f_hz'] / 1e6:.2f} MHz; U7's curve ends at 961 kHz, so the worst corner falls 20 dB per decade past it ({cw['main_max_v_tune']['rej_u7_db']:.1f} dB here)",
          parts=[], also={"parts": ["U7"]}, info="Information", method="simulated", digits=3, uses=["clocks", "power", "layout"], placeholder=True, note=f"noise gain {t['gain']:.2f}; PSRR of the TLV172 referred to the input (sheet Figure 6, +PSRR)")
    R.add("sns02_tx_sideband", "SNS-02", "VCO sideband on the TX carrier from the tone on the tune line (small-angle FM, J1 / J0 = beta / 2, beta from the PLL tune-line transfer), 40 MHz PFD as built", "dBc", mt["sideband_tx_dbc"], mw["sideband_tx_dbc"],
          f"typ: {mt['band_ghz']:.2f} GHz, n={mt['n']} at {mt['f_hz'] / 1e6:.2f} MHz; worst: {mw['band_ghz']:.2f} GHz, n={mw['n']} at {mw['f_hz'] / 1e6:.2f} MHz (TX spur {mw['tx_spur_dbm']:.1f} dBm at {IN.tx_power()['high_dbm']:.1f} dBm TX); {up}",
          parts=[], also={"parts": ["U10"]}, info="Information", method="calculated", digits=1, uses=["clocks", "rf_chain"], placeholder=True, note=f"typical TX spur {mt['tx_spur_dbm']:.1f} dBm; the worst-corner row takes the bound slope past the end of each rejection curve")
    for case, rid, label in (("main", "sns02_leak_spur", "40 MHz PFD as built"), ("special", "sns02_leak_spur_20mhz", "20 MHz PFD special case (not the board as built)")):
        a, b = ct[case], cw[case]
        flat = f"; with the flat extrapolation of the curves the worst corner is {mf['p_ant_dbm']:.1f} dBm ({mf['margin_db']:.1f} dB to the floor)" if case == "main" else ""
        R.add(rid, "SNS-02", f"VCO spur from the 12 V tones on the leakage: the sideband after the delayed TX mixes with the LO (range correlation 2 sin(pi f tau) / 2), referred to the antenna port; {label}", "dBm",
              a["p_ant_dbm"], b["p_ant_dbm"], f"typ: {a['band_ghz']:.2f} GHz, n={a['n']} at {a['f_hz'] / 1e6:.2f} MHz folds to {a['f_fold_hz'] / 1e3:.0f} kHz, margin {a['margin_db']:.1f} dB; "
              f"worst: {b['band_ghz']:.2f} GHz, n={b['n']} at {b['f_hz'] / 1e6:.2f} MHz folds to {b['f_fold_hz'] / 1e3:.0f} kHz{flat}", parts=[], also={"parts": ["U10"]},
              limit=b["floor_dbm"], ltype="max", role="reference", kind="board floor in one beat bin at the folded frequency (if_adc board_noise_figure, placeholder)", finding="P33", method="calculated", digits=1,
              uses=["clocks", "rf_chain", "if_adc", "power", "layout"], placeholder=True,
              note=f"leakage {a['p_leak_dbm']:.1f} dBm (TX {IN.tx_power()['typ_dbm']:.1f} dBm less the {IN.leakage()['isolation_db']:.0f} dB isolation placeholder), delay {a['tau_s'] * 1e9:.2f} ns typical, {b['tau_s'] * 1e9:.2f} ns worst; {up}")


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
