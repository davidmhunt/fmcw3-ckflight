"""Presentation tables, Rule 9 row assembly, and hand-over payload builders for `analysis/power/`.

Separated strictly from physics (`models/`): transforms pure model outputs into the JSON tables
consumed by `cards.yaml` and the Appendix A hand-over structure written to `handover/power.yaml`.
"""
from __future__ import annotations

from typing import Any

from .models.common import HEADLINE_CASE


# rails whose sum holds a named assumption, with the finding that owns it (PWR-02)
LOAD_ASSUMPTION_FINDING = {"12V": "P12", "5V": "P12", "5V6": "P12", "3V3D": "P13", "3V8": "P13"}
LOAD_ASSUMPTION_TEXT = {
    "12V": "holds the PA current at 24.4 dBm (A-PA), the J2 and SD allowances (A-J2, A-SD), the FPGA leakage and toggle factors (A-FPGA), the pin loads (A-IO) and U17's loss taken from the 3.3 V efficiency curve (A-U17)",
    "5V": "holds the PA current at 24.4 dBm (A-PA)",
    "5V6": "holds the PA current at 24.4 dBm (A-PA) through U22",
    "3V3D": "holds the J2 and SD allowances (A-J2, A-SD), the FPGA VCCO leakage and toggle factors (A-FPGA) and the pin loads (A-IO)",
    "3V8": "holds the J2 and SD allowances (A-J2, A-SD), the FPGA VCCO factors (A-FPGA) and the pin loads (A-IO) through U25",
    "1V0": "holds the FPGA leakage and toggle factors (A-FPGA)",
    "1V8": "holds the FPGA leakage and toggle factors (A-FPGA)",
}
RAIL_ROW_ID = {"ADC_3V0": "adc_3v0"}
DIS_GROUPS = {   # coverage row id -> (kinds taken from models/dissipation.py, words)
    "dis_bucks": (("buck",), "converter loss of the three LMR51420 (U17-U19), board inductor taken apart"),
    "dis_ldos": (("ldo",), "seven linear regulators (U20-U25, U39)"),
    "dis_u14_pa": (("pa",), "QPA9501 power amplifier U14"),
    "dis_u30_fpga": (("fpga",), "XC7A100T U30 on its three rails at 100 C junction"),
    "dis_u29_mixer": (("mixer",), "ADL5802 mixer U29"),
    "dis_ics_other": (("usb", "adc", "pll", "opamp", "clock", "memory", "rf", "supervisor"), "the other ICs and the oscillator"),
    "dis_beads": (("bead",), "series beads FB1-FB8, FB11-FB14"),
    "dis_chokes": (("choke",), "RF chokes L1-L4"),
    "dis_passives": (("led", "resistor"), "indicator LEDs and the resistors that bias, pull or divide"),
}


def _fmt_w(x: float) -> str:
    return f"{x * 1000:.1f} mW" if x < 1.0 else f"{x:.2f} W"


def build_load_rows(loadres: dict[str, Any], diss: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Rows of PWR-02 (load current) and PWR-10 (dissipation) keyed by `coverage.yaml` row id."""
    rows: dict[str, dict[str, Any]] = {}
    for rail, t in loadres["rails"].items():
        rid = f"load_{RAIL_ROW_ID.get(rail, rail.lower())}"
        is12 = rail == "12V"
        fid = LOAD_ASSUMPTION_FINDING.get(rail)
        corner = ("typical at 12.0 V; maximum at 11.4 V with every regulator at its maximum current (constant-power load), buck efficiency 3 points under the curve"
                  if is12 else "maximum currents of every load on the rail, regulator inputs at their maximum output")
        rows[rid] = {
            "id": rid, "kind": "rail", "rail": rail, "typ": round(t["typ_a"], 5), "worst": round(t["max_a"], 5), "unit": "A",
            "limit": t["limit_a"], "limit_type": "max", "margin": round(t["margin_a"], 5), "margin_rel_pct": round(t["margin_rel_pct"], 1),
            "corner": corner, "validity_range": "datasheet currents at 25 C; FPGA at 100 C junction; " + LOAD_ASSUMPTION_TEXT.get(rail, "no named assumption in the sum"),
            "out_of_range": (f"the sum {LOAD_ASSUMPTION_TEXT[rail]}: an assumption, not a datasheet value" if fid else False),
            "floor_max_a": round(t["floor_max_a"], 5), "direct_max_a": round(t["direct_max_a"], 5), "child_max_a": round(t["child_max_a"], 5),
            "status": "Gap" if t["margin_a"] < 0 else ("Marginal" if t["margin_rel_pct"] < 10.0 else "Meets"),
            "needs_depth": bool(fid) or t["margin_rel_pct"] < 10.0, "finding": fid, "uses_handover": [], "placeholder": False,
        }
    by_id = {r["id"]: r for r in loadres["rows"]}
    pa = by_id["u14_vcc"]
    rows["load_u14_pa"] = {
        "id": "load_u14_pa", "kind": "part", "typ": round(pa["typ_a"], 5), "worst": round(pa["max_a"], 5), "unit": "A",
        "corner": f"QPA9501 at 24.4 dBm: its 22 dBm sheet value (0.520 A typ, 0.650 A max) scaled by the TQP5525 ratio; the sheet-only floor is {pa['floor_max_a']:.3f} A",
        "validity_range": "the sheet stops at 22 dBm; " + pa["note"],
        "out_of_range": "the QPA9501 current at 24.4 dBm is not published: a scaled assumption on the 22 dBm value (A-PA)",
        "status": "Information", "needs_depth": True, "finding": "P12", "uses_handover": [], "placeholder": False,
    }
    ext = [by_id["j2_ext"], by_id["con1_sd"]]
    rows["load_j2_sd"] = {
        "id": "load_j2_sd", "kind": "part", "typ": 0.0, "worst": round(sum(e["max_a"] for e in ext), 5), "unit": "A",
        "corner": "header J2 allowance 0.100 A plus SD card 0.200 A on 3V3D, none typical",
        "validity_range": "no datasheet gives either; the user sets both (P13)",
        "out_of_range": "the J2 allowance and the SD card current are assumptions the user has not set (A-J2, A-SD)",
        "status": "Information", "needs_depth": True, "finding": "P13", "uses_handover": [], "placeholder": False,
    }
    led_ids = ("led_d1", "led_d2", "led_d3", "led_d7")
    leds = [by_id[i] for i in led_ids]
    rows["load_leds"] = {
        "id": "load_leds", "kind": "part", "typ": round(max(e["typ_a"] for e in leds) * 1000, 3), "worst": round(max(e["max_a"] for e in leds) * 1000, 3),
        "unit": "mA", "limit": 25.0, "limit_type": "max", "corner": "largest of the four indicator LEDs D1, D2, D3, D7, at the highest rail voltage with VF 1.8 V and -1 % resistor",
        "validity_range": "VF band of the KT-0603R, 1.8 to 2.4 V at 20 mA; typical VF 2.1 V is the middle of the band",
        "status": "Information", "needs_depth": False, "finding": None, "uses_handover": [], "placeholder": False,
    }
    pu = [by_id[f"pullup_{r.lower()}"] for r in ("R14", "R112", "R117", "R118", "R72", "R73")] + [by_id["r91_mode"]]
    rows["load_pullups"] = {
        "id": "load_pullups", "kind": "part", "typ": round(sum(e["typ_a"] for e in pu) * 1000, 3), "worst": round(sum(e["max_a"] for e in pu) * 1000, 3), "unit": "mA",
        "corner": "sum of the 3V3D pull-ups (each held low) and the ADC MODE divider; the SENSE ties R20, R93 and the strap R110 carry no resistive current",
        "validity_range": "static current only; idle high draws nothing", "status": "Information", "needs_depth": False, "finding": None, "uses_handover": [], "placeholder": False,
    }
    vs = by_id["u29_vset"]
    rows["load_u29_bias"] = {
        "id": "load_u29_bias", "kind": "part", "typ": 0.0, "worst": round(vs["max_a"] * 1000, 3), "unit": "mA",
        "corner": "R49 to VSET bounded by the current if the pin sat at ground; the IF pull-ups R51-R54 are inside the ADL5802's 0.220 A quiescent current",
        "validity_range": "the sheet gives no VSET pin current and does not separate the IF-output bias current", "status": "Information",
        "needs_depth": False, "finding": None, "uses_handover": [], "placeholder": False,
    }
    for rid, (kinds, words) in DIS_GROUPS.items():
        parts = [p for p in diss if p["kind"] in kinds]
        big = max(parts, key=lambda p: p["max_w"])
        listing = "; ".join(f"{p['ref']} {_fmt_w(p['typ_w'])} / {_fmt_w(p['max_w'])}" for p in sorted(parts, key=lambda p: -p["max_w"])[:6])
        flagged = [p for p in parts if p["assumed"]]
        rows[rid] = {
            "id": rid, "kind": "part", "typ": round(max(p["typ_w"] for p in parts), 5), "worst": round(big["max_w"], 5), "unit": "W",
            "corner": f"largest part of {words}: {big['ref']}; typical / maximum of the first six: {listing}",
            "validity_range": "typical at nominal rail voltage and typical currents; maximum at the highest rail voltage, maximum currents (no thermal feedback); "
                              "no limit: no datasheet gives a dissipation limit for the part (the specific information is not available), thermal (brd-02) judges it against the junction-temperature limit",
            "out_of_range": (flagged[0].get("note") or "built on an assumed load current") if rid == "dis_u14_pa" else False,
            "status": "Information", "needs_depth": rid == "dis_u14_pa", "finding": "P12" if rid == "dis_u14_pa" else None,
            "uses_handover": [], "placeholder": False,
        }
    return rows


def _judge(margin: float, ref: float) -> tuple[float, str]:
    rel = 100.0 * margin / ref if ref else 0.0
    return rel, ("Gap" if margin < 0 else ("Marginal" if rel < 10.0 else "Meets"))


def build_buck_rows(ops: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Rows of PWR-03 (on-time, fold-back, ripple, inductor peak of U17-U19) keyed by `coverage.yaml` row id."""
    rows: dict[str, dict[str, Any]] = {}
    for rail, o in ops.items():
        u = o["ref"].lower()
        common = {"kind": "part", "rail": rail, "ref": o["ref"], "uses_handover": [], "placeholder": False}

        # on-time against the minimum on-time (typical value only on the sheet)
        lim_ns = o["t_on_limit_s"] * 1e9
        worst_ns = o["t_on_min_s"] * 1e9
        m = worst_ns - lim_ns
        rel, st = _judge(m, lim_ns)
        fl = st != "Meets"
        rows[f"buck_ton_{u}"] = {
            **common, "id": f"buck_ton_{u}", "typ": round(o["t_on_typ_s"] * 1e9, 1), "worst": round(worst_ns, 1), "unit": "ns",
            "limit": round(lim_ns, 1), "limit_type": "min", "margin": round(m, 1), "margin_rel_pct": round(rel, 1),
            "corner": f"shortest demanded on-time Vout / (Vin fsw): {o['t_on_corner']}",
            "validity_range": "ideal duty (a conduction drop only lengthens the on-time); the sheet gives a typical minimum on-time of 70 ns and no minimum or maximum, so the limit is a typical value",
            "status": st, "needs_depth": fl, "finding": "P1" if fl else None,
        }
        # input voltage at which the frequency folds back, against the top of the input range
        m = o["vin_foldback_min_v"] - o["vin_max_v"]
        rel, st = _judge(m, o["vin_max_v"])
        fl = st != "Meets"
        rows[f"buck_fold_{u}"] = {
            **common, "id": f"buck_fold_{u}", "typ": round(o["vin_foldback_typ_v"], 2), "worst": round(o["vin_foldback_min_v"], 2), "unit": "V",
            "limit": round(o["vin_max_v"], 3), "limit_type": "min", "margin": round(m, 2), "margin_rel_pct": round(rel, 1),
            "corner": f"lowest input without fold-back Vout / (fsw tON_min): {o['vin_foldback_corner']}" + (f"; folds to {o['f_fold_worst_hz'] / 1e3:.0f} kHz at {o['vin_max_v']:.1f} V" if o["folds_in_range"] else "; no fold-back in the input range"),
            "f_fold_worst_khz": round(o["f_fold_worst_hz"] / 1e3, 1), "f_fold_worst_corner": o["f_fold_worst_corner"],
            "validity_range": "tON_min 70 ns is the sheet's typical value; Eq. 6 of the sheet; frequency folds to Vout / (Vin tON_min) above that input",
            "status": st, "needs_depth": fl, "finding": "P1" if fl else None,
        }
        # ripple current as a fraction of the 2 A rating, against the sheet's 20 to 60 % recommendation (a reference, not a limit)
        lo_pct = o["kind_min"] * 100.0
        m = lo_pct - o["kind_window"][0] * 100.0
        below = m < 0
        rows[f"buck_ripple_{u}"] = {
            **common, "id": f"buck_ripple_{u}", "typ": round(o["kind_typ"] * 100.0, 2), "worst": round(lo_pct, 2), "unit": "%",
            "ripple_max_pct": round(o["kind_max"] * 100.0, 2), "ripple_typ_a": round(o["ripple_typ_a"], 4),
            "ripple_max_a": round(o["ripple_max_a"], 4), "ripple_min_a": round(o["ripple_min_a"], 4),
            "limit": round(o["kind_window"][0] * 100.0, 1), "limit_type": "min", "limit_role": "reference",
            "margin": round(m, 2), "margin_rel_pct": round(100.0 * m / (o["kind_window"][0] * 100.0), 1),
            "corner": f"smallest ripple {o['ripple_min_corner']}; largest {o['kind_max'] * 100:.1f} % at {o['ripple_max_corner']}",
            "validity_range": "ripple current over the 2 A rated output (KIND); 33 uH +-20 %, no bias loss of L (the sheet gives L at 100 kHz, 1 V); sheet window 20 to 60 % (Sec. 9.2.2.4)",
            "status": "Below reference minimum" if below else "Meets", "needs_depth": below, "finding": "P2" if below else None,
        }
        # inductor peak against the saturation current
        m = o["peak_margin_a"]
        rel, st = _judge(m, o["isat_a"])
        fl = st != "Meets"
        rows[f"buck_peak_{u}"] = {
            **common, "id": f"buck_peak_{u}", "typ": round(o["peak_typ_a"], 3), "worst": round(o["peak_max_a"], 3), "unit": "A",
            "limit": o["isat_a"], "limit_type": "max", "margin": round(m, 3), "margin_rel_pct": round(rel, 1),
            "corner": f"maximum load {o['i_out_max_a']:.3f} A plus half the largest ripple {o['ripple_max_a']:.3f} A ({o['ripple_max_corner']})",
            "peak_floor_a": round(o["peak_floor_a"], 3), "peak_at_rated_a": round(o["peak_at_rated_a"], 3),
            "ilim_max_a": o["ilim_max_a"], "ilim_over_isat": round(o["ilim_over_isat"], 2),
            "irms_max_a": round(o["irms_max_a"], 3), "irms_rating_a": o["irms_rating_a"],
            "validity_range": "Isat is the typical value at which L has dropped 40 % (APS0650M330A p6), no tolerance on the sheet; "
                              "the load maximum of this rail holds " + ("a named assumption (P12 or P13)" if o["i_out_assumed"] else "no named assumption"),
            "status": st, "needs_depth": fl, "finding": "P2" if fl else None,
        }
    return rows


PM_REFERENCE_DEG = 45.0   # the usual design target for a phase margin; no datasheet or requirement of this board sets one (P18)
STEP_ROW_ID = {"ADC_3V0": "step_adc_3v0"}
PA_LDO_RAILS = ("5V",)    # the LDO rail the PA enable steps: shown with the buck rails (5V6 feeds it)


def static_headroom(pin_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per rail, the least static room left at any supply pin under its recommended minimum and maximum (PWR-01 rows)."""
    out: dict[str, dict[str, Any]] = {}
    for p in pin_rows:
        h = out.setdefault(p["rail"], {"lo_mv": None, "lo_pin": None, "hi_mv": None, "hi_pin": None})
        if p["rec_min_v"] is not None:
            m = (p["pin_min_v"] - p["rec_min_v"]) * 1e3
            if h["lo_mv"] is None or m < h["lo_mv"]:
                h["lo_mv"], h["lo_pin"] = m, p["id"]
        if p["rec_max_v"] is not None:
            m = (p["rec_max_v"] - p["pin_max_v"]) * 1e3
            if h["hi_mv"] is None or m < h["hi_mv"]:
                h["hi_mv"], h["hi_pin"] = m, p["id"]
    return out


def build_dynamic_rows(loop: dict[str, Any], ldo_dyn: dict[str, Any], pin_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Rows of PWR-04 (buck phase margin and start-up peak) and PWR-06 (load step per rail) keyed by `coverage.yaml` row id."""
    rows: dict[str, dict[str, Any]] = {}
    room = static_headroom(pin_rows)
    for rail, b in loop["bucks"].items():
        u = b["ref"].lower()
        common = {"kind": "part", "rail": rail, "ref": b["ref"], "uses_handover": [], "placeholder": False}
        pm = b["pm"]
        m = pm["worst_deg"] - PM_REFERENCE_DEG
        below = m < 0
        rows[f"buck_pm_{u}"] = {
            **common, "id": f"buck_pm_{u}", "typ": round(pm["typ_deg"], 1), "worst": round(pm["worst_deg"], 1), "unit": "deg",
            "limit": PM_REFERENCE_DEG, "limit_type": "min", "limit_role": "reference", "margin": round(m, 1),
            "margin_rel_pct": round(100.0 * m / PM_REFERENCE_DEG, 1),
            "fc_typ_khz": round(pm["fc_typ_hz"] / 1e3, 2), "fc_worst_khz": round(pm["fc_worst_hz"] / 1e3, 2),
            "py_typ_deg": round(pm["py_typ_deg"], 2), "py_worst_deg": round(pm["py_worst_deg"], 2), "n_corners": b["n_corners"],
            "corner": f"least margin at {pm['corner_worst']}, crossover {pm['fc_worst_hz'] / 1e3:.1f} kHz; typical at {pm['corner_typ']}, "
                      f"crossover {pm['fc_typ_hz'] / 1e3:.1f} kHz",
            "validity_range": "behavioural averaged loop (Ridley); the error-amplifier network of the 1.1 MHz part is not published: fitted to the "
                              "500 kHz part's Figure 9-6 and carried over by three hypotheses (A-EA); 45 deg is a usual target, not a limit of the sheet",
            "status": "Below reference minimum" if below else "Meets", "needs_depth": below, "finding": "P18" if below else None,
        }
        st = b["start"]
        hi = room[rail]["hi_mv"]
        worst_mv = st["worst_over_v"] * 1e3
        m = hi - worst_mv
        rel, status = _judge(m, abs(hi))
        fl = status != "Meets"
        rows[f"buck_start_{u}"] = {
            **common, "id": f"buck_start_{u}", "typ": round(st["typ_over_v"] * 1e3, 2), "worst": round(worst_mv, 2), "unit": "mV",
            "limit": round(hi, 2), "limit_type": "max", "margin": round(m, 2), "margin_rel_pct": round(rel, 1),
            "avg_typ_mv": round(st["avg_typ_over_v"] * 1e3, 2), "avg_worst_mv": round(st["avg_worst_over_v"] * 1e3, 2),
            "worst_settled": st["worst_settled"], "limit_pin": room[rail]["hi_pin"],
            "corner": f"least loop margin {st['corner_worst']}" + ("" if st["worst_settled"] else " (the output still rings at the end of the run: peak taken from the set point)")
                      + f"; typical {st['corner_typ']}; limit: the static room under the recommended maximum at {room[rail]['hi_pin']}",
            "validity_range": "cycle-by-cycle switching model from zero with the soft-start reference ramp (tSS 3.2 ms minimum, 4.0 ms typical); "
                              "peak current clamped at the typical limit (A-CLAMP); the averaged model's start-up peak is given beside it",
            "status": status, "needs_depth": fl, "finding": "P18" if fl else None,
        }
    for rail, src in [*((r, ("buck", b)) for r, b in loop["bucks"].items()), *((r, ("ldo", x)) for r, x in ldo_dyn["ldos"].items())]:
        kind, x = src
        rid = STEP_ROW_ID.get(rail, f"step_{rail.lower()}")
        h = room[rail]
        lim = min(h["lo_mv"], h["hi_mv"])
        side_pin = h["lo_pin"] if h["lo_mv"] <= h["hi_mv"] else h["hi_pin"]
        if kind == "buck":
            s = x["step_resp"]
            typ_mv = s["typ_v"] * 1e3
            worst_mv = max(s["worst_v"], s["sw_dip_worst_v"], s["sw_over_worst_v"]) * 1e3
            extra = {"sw_dip_typ_mv": round(s["sw_dip_typ_v"] * 1e3, 2), "sw_dip_worst_mv": round(s["sw_dip_worst_v"] * 1e3, 2),
                     "sw_over_worst_mv": round(s["sw_over_worst_v"] * 1e3, 2), "ss_worst_mv": round(s["worst_v"] * 1e3, 2),
                     "py_typ_mv": round(s["py_typ_v"] * 1e3, 2), "py_worst_mv": round(s["py_worst_v"] * 1e3, 2),
                     "cmd_max_a": round(x["cmd_max_a"], 3), "ilim_min_a": x["ilim_min_a"]}
            how = f"{x['ref']} averaged loop and switching model, worst of the two"
            corner_w, corner_t = s["corner_worst"], s["corner_typ"]
        else:
            typ_mv, worst_mv = x["typ_v"] * 1e3, x["worst_v"] * 1e3
            extra = {"py_typ_mv": round(x["py_typ_v"] * 1e3, 2), "py_worst_mv": round(x["py_worst_v"] * 1e3, 2),
                     "t20_typ_us": round(x["t20_typ_us"], 1), "pm_typ_deg": round(x["pm_typ_deg"], 1), "pm_worst_deg": round(x["pm_worst_deg"], 1)}
            how = f"{x['ref']} behavioural closed loop fitted to {x['figure']}"
            corner_w, corner_t = x["corner_worst"], x["corner_typ"]
        m = lim - worst_mv
        rel, status = _judge(m, abs(lim))
        fl = status != "Meets"
        rows[rid] = {
            "id": rid, "kind": "rail", "rail": rail, "ref": x["ref"], "typ": round(typ_mv, 2), "worst": round(worst_mv, 2), "unit": "mV",
            "limit": round(lim, 2), "limit_type": "max", "margin": round(m, 2), "margin_rel_pct": round(rel, 1), "limit_pin": side_pin,
            "step_typ_a": round(x["step"]["typ_a"], 4), "step_max_a": round(x["step"]["max_a"], 4), "step_edge_us": round(x["step"]["edge_s"] * 1e6, 2),
            "step_what": x["step"]["what"], **extra,
            "corner": f"{how}: {corner_w}; typical {corner_t}; limit: the least static room at a supply pin, {side_pin}"
                      + (" (already out of its range before the step)" if lim < 0 else ""),
            "validity_range": "the deviation at the regulator output; the step is " + x["step"]["what"] + "; the models are linear about the operating point, so "
                              "releasing the step overshoots by as much as applying it dips, and the deviation is taken against the nearer of the two pin limits; "
                              "the static room is the PWR-01 pin row at the rated-bound corner",
            "status": status, "needs_depth": fl, "finding": "P19" if fl else None, "uses_handover": [], "placeholder": False,
        }
    return rows

CAP_FINDING = {"U20": "P6", "U21": "P11", "U39": "P11", "U22": "P36", "U23": "P36", "U24": "P36", "U25": "P36"}


def build_cap_rows(caps: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Rows of PWR-05 (derated output capacitance and ESR against the datasheet window, U20-U25 and U39), `cap_<ref>` and `esr_<ref>`."""
    rows: dict[str, dict[str, Any]] = {}
    for rail, x in caps["regs"].items():
        w = x["window"]
        u = x["ref"].lower()
        fid = CAP_FINDING[x["ref"]]
        for key, sc, unit, typ_v, dig in (("cap", 1e6, "uF", x["rail_caps"]["typ_f"], 2), ("esr", 1e3, "mohm", x["rail_caps"]["esr_ohm"], 2)):
            b = w[f"{key}_binding"]
            rel, status = _judge(b["margin"], b["limit"])
            fl = status != "Meets"
            sides = "; ".join(f"{s['type']} side {s['value'] * sc:.4g} against {s['limit'] * sc:.4g} {unit} ({s['rel_pct']:+.0f} %)" for s in w[key])
            if key == "cap":
                corner = (f"{x['ref']} ({rail}, {x['vo']:.2f} V bias): minimum side the pin capacitors of the {x['sheet']} sheet at the derated minimum "
                          f"(X5R tolerance, DC bias, {70} C), maximum side every ground capacitor on the net at the derated maximum"
                          + (" (the nominal sum: the sheet's axis is nominal)" if w["family"] == "ld39200" else "") + "; " + sides)
                valid = (f"{w['source']['cap']} ({w['source']['sheet']} p{w['source']['page']}); capacitors behind a bead are not counted; the bias curve of the 10 uF 25 V part "
                         "scaled by rated voltage stands in for parts with none on file (A-CBIAS)")
            else:
                corner = (f"{x['ref']} ({rail}): minimum side the parallel ESR of every bulk capacitor on the net, maximum side the pin capacitors alone; "
                          f"one digitised ESR at 100 kHz per part of 1 uF or more (A-CESR); " + sides)
                valid = (f"{w['source']['esr']} ({w['source']['sheet']} p{w['source']['page']}); no spread of ESR, no trace or plane resistance; "
                         "the ESR of a part of under 10 uF is taken equal to the 10 uF part's, which is the low side of the truth")
            if w["family"] == "ld39200":
                valid += "; the test condition of the sheet's Figure 20 is not stated"
            rows[f"{key}_{u}"] = {
                "id": f"{key}_{u}", "kind": "part", "rail": rail, "ref": x["ref"], "typ": round(typ_v * sc, dig),
                "worst": round(b["value"] * sc, dig), "unit": unit, "limit": round(b["limit"] * sc, 4), "limit_type": b["type"],
                "margin": round(b["margin"] * sc, 3), "margin_rel_pct": round(rel, 1), "binding_side": b["type"],
                "sides": [{"type": s["type"], "value": s["value"] * sc, "limit": s["limit"] * sc, "rel_pct": round(s["rel_pct"], 1)} for s in w[key]],
                "corner": corner, "validity_range": valid, "status": status, "needs_depth": fl, "finding": fid,
                "uses_handover": [], "placeholder": False,
            }
    return rows


CABLE_TEXT = ("the adapter lead and jack contact are assumed, not measured: L 0.5 to 2 uH, R 0.03 to 0.4 ohm (A-CABLE, P22); FB11 is TDK's "
              "small-signal model at 0 A (A-BEAD)")


def _row(rid: str, *, typ: float, worst: float, limit: float, ltype: str, unit: str, corner: str, valid: str, finding: str | None,
         oor: str | bool = False, dig: int = 3, **extra: Any) -> dict[str, Any]:
    m = (worst - limit) if ltype == "min" else (limit - worst)
    rel, status = _judge(m, abs(limit))
    return {"id": rid, "kind": extra.pop("kind", "part"), "typ": round(typ, dig), "worst": round(worst, dig), "unit": unit, "limit": limit,
            "limit_type": ltype, "margin": round(m, dig), "margin_rel_pct": round(rel, 1), "corner": corner, "validity_range": valid,
            "out_of_range": oor, "status": status, "needs_depth": status != "Meets" or bool(oor), "finding": finding,
            "uses_handover": [], "placeholder": False, **extra}


def build_input_rows(inp: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Rows of PWR-07 (12 V input: steady range, hot plug, plug-in current, reversed supply, input-capacitor ripple) and the
    high-side fault of each buck (P20)."""
    rows: dict[str, dict[str, Any]] = {}
    st, hp, rv, rp = inp["steady"], inp["hotplug"]["summary"], inp["reverse"], inp["ripple"]
    vin_lo = rp["cases"]["w"]["vin_v"]
    rows["in12_steady_min"] = _row(
        "in12_steady_min", typ=st["v_min_typ_v"], worst=st["v_min_worst_v"], limit=st["rec_min_v"], ltype="min", unit="V", kind="rail", rail="12V",
        corner=(f"{vin_lo:.1f} V at the jack less the PWR-02 maximum 12 V current {st['i_max_a']:.3f} A through the CON2 contact (50 mohm max) and "
                f"FB11 (20 mohm max); typical {st['i_typ_a']:.3f} A at 12.0 V. U21's own need (10 V out plus dropout) is its PWR-01 headroom row"),
        valid="DC; the adapter holds 11.4 to 12.6 V at the jack (REQ-06); copper of the board not counted", finding=None)
    rows["in12_steady_max"] = _row(
        "in12_steady_max", typ=st["v_max_typ_v"], worst=st["v_max_worst_v"], limit=st["least_rated_v"], ltype="max", unit="V", kind="rail", rail="12V",
        corner=f"12.6 V at the jack with no load (no drop); least rated part: {st['least_rated']}",
        valid="DC; REQ-06 12 V +-5 %; the hot plug is its own row", finding=None)
    rows["in12_hotplug_jack"] = _row(
        "in12_hotplug_jack", typ=hp["jack_typ_v"], worst=hp["jack_worst_v"], limit=hp["jack_limit_v"], ltype="max", unit="V", kind="net",
        corner=(f"typical: 12.0 V step, central cable (1 uH, 0.1 ohm), typical capacitance; worst: 12.6 V step, least capacitance, {hp['jack_worst_cable']}; "
                f"least over the cables {hp['jack_least_v']:.1f} V ({hp['jack_least_cable']}); {hp['n_over_jack_rating']} of {hp['n_cables']} cables pass 24 V"),
        valid="ngspice transient of sim/hotplug_*.cir: the ceramics as charge tables of their DC-bias curve (flat beyond 25 V), no load drawn during the ring",
        oor=CABLE_TEXT, finding="P22", dig=2)
    rows["in12_hotplug_rail"] = _row(
        "in12_hotplug_rail", typ=hp["rail_typ_v"], worst=hp["rail_worst_v"], limit=hp["rail_limit_v"], ltype="max", unit="V", kind="rail", rail="12V",
        corner=(f"typical: central cable; worst: 12.6 V, least capacitance, FB11 as TDK's model {hp['rail_worst_bead_v']:.1f} V ({hp['rail_worst_bead_cable']}) "
                f"or as 20 mohm alone {hp['rail_worst_dcr_v']:.1f} V ({hp['rail_worst_dcr_cable']}); the bucks' 38 V and U21's 36 V absolute maxima are passed too"),
        valid="as the jack row; the least rating on /power/12V is the 25 V of C60-C62, C70, C71", oor=CABLE_TEXT, finding="P4", dig=2)
    rows["in12_plugin_con2"] = _row(
        "in12_plugin_con2", typ=hp["cable_typ_a"], worst=hp["cable_worst_a"], limit=hp["con2_limit_a"], ltype="max", unit="A", kind="part", ref="CON2",
        corner=f"typical: central cable, typical capacitance; worst: 12.6 V, most capacitance, {hp['cable_worst_cable']}; peak of the lead current",
        valid="CON2's 5 A is a continuous rating; no pulse rating is on file, so a pulse over it is not shown to harm the jack", oor=CABLE_TEXT,
        finding="P31", dig=1)
    rows["in12_plugin_fb11"] = _row(
        "in12_plugin_fb11", typ=hp["fb11_typ_a"], worst=hp["fb11_worst_a"], limit=hp["fb11_limit_a"], ltype="max", unit="A", kind="part", ref="FB11",
        corner=f"typical: central cable; worst: 12.6 V, most capacitance, {hp['fb11_worst_cable']}; peak current through FB11 into the rail capacitors",
        valid="FB11's 4 A is a DC rating (to 85 C); no pulse rating is on file", oor=CABLE_TEXT, finding="P31", dig=1)
    rows["in12_reverse"] = _row(
        "in12_reverse", typ=rv["typ_v"], worst=rv["worst_v"], limit=rv["abs_min_v"], ltype="min", unit="V", kind="rail", rail="12V",
        corner=("the adapter's polarity reversed at 12.0 / 12.6 V: minus the input on VIN of U17-U19 and IN of U21 (no series diode, P-FET or fuse in the "
                "netlist); if their internal diodes conduct, the rail is held near two diode drops below ground and the adapter's current flows through "
                "parts with no reverse-current rating"),
        valid="DC; the -0.3 V absolute minimum of LMR51420 (p4) and TPS7A49 (p5)", finding="P4", dig=2)
    rows["in12_reverse_led"] = _row(
        "in12_reverse_led", typ=rv["led_rev_typ_v"], worst=rv["led_rev_worst_v"], limit=rv["led_vr_max_v"], ltype="max", unit="V", kind="part", ref="D3",
        corner="reversed input across D3 and R25: the LED blocks (5 uA at 5 V), so R25 drops almost nothing and D3 holds the whole input",
        valid="DC; KT-0603R backward voltage 5 V (p3); the bucks' internal diodes, if they conduct, would hold the rail near -1.4 V instead",
        finding="P4", dig=2)
    t, w = rp["cases"]["t"], rp["cases"]["w"]
    rows["in12_cap_ripple"] = _row(
        "in12_cap_ripple", typ=rp["typ_dt_c"], worst=rp["worst_dt_c"], limit=rp["limit_dt_c"], ltype="max", unit="degC", kind="rail", rail="12V",
        corner=(f"typical: typical loads at {t['vin_v']:.1f} V, clocks a third of a period apart, {t['largest_cap']} carries {t['largest_cap_rms_a']:.3f} A rms "
                f"(800 kHz curve); worst: maximum loads at {w['vin_v']:.1f} V, clocks in phase, the whole {w['total_ac_rms_a']:.3f} A rms of the three converters "
                f"in one capacitor (400 kHz curve; shared equally with no copper between them it is {w['largest_cap_rms_a']:.3f} A each)"),
        valid=(f"ngspice transient of sim/ripple_12v.cir at 1.1 MHz; the share between the capacitors needs the board's copper (not modelled), so the worst case "
               f"puts it all in one; limit: X5R 85 C less the {rp['amb_max_c']:.0f} C board ambient (the local temperature is brd-02's)"),
        finding="P21", dig=3)
    for rail, f in inp["hs_fault"].items():
        u = f["ref"].lower()
        rows[f"fault_hs_{u}"] = _row(
            f"fault_hs_{u}", typ=f["typ_v"], worst=f["worst_v"], limit=f["limit_v"], ltype="max", unit="V", kind="part", ref=f["ref"], rail=rail,
            corner=(f"{f['ref']}'s high-side switch failed short: the input (12.0 / 12.6 V) on {rail}; least absolute maximum of a pin on {rail}: "
                    f"{f['least_ref']} ({f['least_pin']}, {f['least_sheet']} p{f['least_page']}); {len(f['pins_over'])} of {f['n_pins']} pins passed"),
            valid=("a single-point failure, not an operating condition; the LMR51420 sheet describes no output over-voltage protection (and a shorted "
                   "switch is outside the control's reach), the netlist has no clamp or crowbar on the rail; its duration is not modelled"),
            finding="P20", dig=2)
    return rows


def _input_tables(inp: dict[str, Any] | None) -> dict[str, list[dict[str, Any]]]:
    """Tables of the PWR-07 cards: the hot plug over the cable grid, and the ripple shares."""
    if not inp:
        return {"hotplug": [], "input_ripple": [], "hs_fault": []}
    hs = [{"buck": f"{f['ref']} ({rail})", "least": f"{f['limit_v']:g} V, {f['least_ref']} ({f['least_sheet']} p{f['least_page']})",
           "over": f"{len(f['pins_over'])} of {f['n_pins']}: " + ", ".join(f["pins_over"])} for rail, f in inp["hs_fault"].items()]
    hp = inp["hotplug"]["corners"]
    lines = []
    for i, x in enumerate(hp["typ"]["results"]):
        mn, mx = hp["min"]["results"][i], hp["max"]["results"][i]
        lines.append({"cable": f"{x['l_uh']:g} uH, {x['r_ohm']:g} ohm",
                      "jack_v": f"{x['jack_v']:.1f} / {mn['jack_v']:.1f}",
                      "rail_v": f"{x['rail_v']:.1f} / {mn['rail_v']:.1f} / {mn['rail_dcr_v']:.1f}",
                      "cable_a": f"{x['cable_a']:.1f} / {mx['cable_a']:.1f}",
                      "fb11_a": f"{x['fb11_a']:.1f} / {mx['fb11_a']:.1f}"})
    rp = inp["ripple"]
    rip = []
    for tag, word in (("t", "typical"), ("w", "worst")):
        cs = rp["cases"][tag]
        rip.append({"case": f"{word}: {cs['vin_v']:.1f} V, " + ("clocks a third apart" if tag == "t" else "clocks in phase"),
                    "bucks": "; ".join(f"{p['ref']} {p['i_a']:.3f} A x D {p['duty']:.3f} -> {p['ac_rms_a']:.3f} A" for p in cs["pulses"]),
                    "total": f"{cs['total_ac_rms_a']:.3f}",
                    "share": f"{cs['largest_cap_rms_a']:.3f} each 10 uF, {cs['caps_rms_a']['C89']:.3f} C89",
                    "upstream": f"{cs['upstream_ac_rms_a'] * 1e3:.1f} mA"})
    return {"hotplug": lines, "input_ripple": rip, "hs_fault": hs}


GROUP_WORDS = {
    "12V": "12 V input rail", "1V0": "1V0", "3V8": "3V8", "5V6": "5V6", "10V": "10V", "5V": "5V (and behind FB2, FB4, FB13, R302)",
    "1V8": "1V8", "3V3A": "3V3A", "3V3D": "3V3D (and behind FB1, FB12, FB14)", "3V0": "3V0 (and behind FB3, FB5-FB8)", "ADC_3V0": "ADC_3V0",
    "boot": "the bootstrap nets of U17-U19 (CB to SW)", "nr": "the adjust, feedback and noise-reduction pins of U21-U24",
}
GROUP_ORDER = ("12V", "1V0", "3V8", "5V6", "10V", "5V", "1V8", "3V3A", "3V3D", "3V0", "ADC_3V0", "boot", "nr")
RATING_PAGES = "each part's own sheet (Samsung and Murata page 1 or ordering code; the page is in the table row)"


def _pct(x: float) -> str:
    return f"{100.0 * x:.0f} %"


def build_rating_rows(rat: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Rows of PWR-08: capacitor voltage per rail group, bead and choke current, resistor and LED power, at the board ambient."""
    rows: dict[str, dict[str, Any]] = {}
    amb = rat["amb_c"]
    for g, grp in rat["caps"].items():
        b = grp["binding"]
        rid = f"rate_cap_{g.lower()}"
        sets = {}
        for p in grp["parts"]:
            sets.setdefault((p["rated_v"], p["mpn"]), []).append(p["ref"])
        rows[rid] = _row(
            rid, typ=b["v_typ"], worst=b["v_max"], limit=b["rated_v"], ltype="max", unit="V", kind="part", ref=b["ref"], dig=2,
            corner=(f"{grp['n']} capacitors on {GROUP_WORDS[g]}: the highest stress is {b['ref']} ({b['value']}, {b['mpn']}), {b['v_max']:.2f} V of its {b['rated_v']:g} V "
                    f"({_pct(b['ratio'])}); typical is the nominal rail, worst the rated-bound maximum (PWR-01); rated voltages here: "
                    + ", ".join(f"{v:g} V {m} x{len(r)}" for (v, m), r in sorted(sets.items()))),
            valid=(f"DC at the {amb:.0f} C board ambient; rated voltage from {RATING_PAGES}; no ripple, start-up overshoot or surge (PWR-04, PWR-05, PWR-07); "
                   + ("the bootstrap voltage is bounded by the CB to SW absolute maximum (LMR51420 p4), a figure of the regulator not of the rail; the sheet asks for a 16 V part"
                      if g == "boot" else
                      "a net behind a bead or R302 is taken at its rail and the far side of an adjust or feedback pin at 0 V (A-NET)")),
            finding=None, group=g)
    # beads and chokes
    blm = [x for x in rat["beads"] if x["ref"] not in ("FB11", "FB4")]
    for rid, items, words, finding in (
            ("rate_bead_blm", blm, "ferrite beads FB1-FB3, FB5-FB8, FB12-FB14 (BLM18PG181SN1D, 1.5 A at 85 C, Murata p1)", None),
            ("rate_bead_fb4", [x for x in rat["beads"] if x["ref"] == "FB4"], "FB4, the PA supply bead (BLM18KG221SN1D: its sheet is not on file, the BLM18PG181SN1D rating stands in)", "T3"),
            ("rate_bead_fb11", [x for x in rat["beads"] if x["ref"] == "FB11"], "FB11, the 12 V input bead (MPZ2012S101AT000, 4 A at 85 C, TDK p1)", None),
            ("rate_choke_rf", rat["chokes"], "RF bias chokes L1-L4 (LQW15AN9N9J80D 1.4 A for L1 and L3, MLG1005S0N6BT000 1.0 A for L2 and L4)", None)):
        b = max(items, key=lambda x: x["ratio"])
        rows[rid] = _row(
            rid, typ=b["typ_a"], worst=b["max_a"], limit=b["rated_a"], ltype="max", unit="A", kind="part", ref=b["ref"], dig=3,
            corner=(f"{words}: the most stressed is {b['ref']} on {b['rail']}, {b['max_a']:.3f} A maximum (PWR-02) of {b['rated_a']:g} A ({_pct(b['ratio'])}); "
                    + "; ".join(f"{x['ref']} {x['max_a']:.3f} A" for x in sorted(items, key=lambda x: -x['ratio'])[:6])),
            valid=(f"DC current at the maximum PWR-02 load; rating at {amb:.0f} C (the sheets derate above 85 C only); "
                   + ("the rated current is an assumed stand-in (T3); " if rid == "rate_bead_fb4" else "")
                   + "a surge through the bead is PWR-07 and PWR-09"),
            finding=finding, group=rid)
    # resistors
    for rid, key, words, finding in (
            ("rate_res_led", "led", "LED series resistors R24, R25, R27, R109, R111, R301", "T5"),
            ("rate_res_pull", "pull", "pull-ups held low, bias and mode resistors, and the LNA enable resistors R22, R23", None),
            ("rate_res_div", "div", "the feedback dividers of every adjustable regulator", None)):
        items = rat["res"][key]
        b = max(items, key=lambda x: x["ratio"])
        rows[rid] = _row(
            rid, typ=b["typ_w"], worst=b["max_w"], limit=b["rated_w"], ltype="max", unit="W", kind="part", ref=b["ref"], dig=4,
            corner=(f"{words} ({len(items)} parts, all 0402 1/16 W): the most stressed is {b['ref']} ({b['ohm']:g} ohm), {b['max_w'] * 1e3:.1f} mW of "
                    f"{b['rated_w'] * 1e3:.1f} mW ({_pct(b['ratio'])}); " + "; ".join(f"{x['ref']} {x['max_w'] * 1e3:.1f} mW" for x in sorted(items, key=lambda x: -x['ratio'])[:6])),
            valid=(f"PWR-10 power at the maximum current and the highest rail, at {amb:.0f} C where the 0402 keeps its full 62.5 mW (UniOhm p4); typical at the nominal"
                   + ("; R22 and R23 take the whole supply current of U11 and U16 as a bound (A-VEN), which the sheet does not give" if key == "pull" else "")),
            finding=finding, group=rid)
    items = rat["leds"]
    b = max(items, key=lambda x: x["ratio"])
    rows["rate_led"] = _row(
        "rate_led", typ=b["typ_w"], worst=b["max_w"], limit=b["rated_w"], ltype="max", unit="W", kind="part", ref=b["ref"], dig=4,
        corner=(f"indicator LEDs D1, D2, D3, D5, D6, D7 (KT-0603R): the most stressed is {b['ref']} on {b['rail']}, {b['max_w'] * 1e3:.1f} mW of {b['rated_w'] * 1e3:.0f} mW "
                f"({_pct(b['ratio'])}), current {b['i_max_a'] * 1e3:.1f} mA of {b['i_rated_a'] * 1e3:.0f} mA; " + "; ".join(f"{x['ref']} {x['max_w'] * 1e3:.1f} mW" for x in sorted(items, key=lambda x: -x['ratio']))),
        valid=("40 mW is the sheet's value at Ta = 25 C; the sheet gives no derating curve and an operating range to 85 C, so at the board ambient the rating is taken as given "
               "(a rating that fell to zero at 85 C would leave 10 mW at 70 C); the local temperature is brd-02's"),
        finding=None, group="rate_led")
    return rows


def build_fault_rows(flt: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Rows of PWR-09: each regulator output overloaded or shorted, against its inductor, its beads and its source."""
    rows: dict[str, dict[str, Any]] = {}
    lim = flt["buck_limit"]
    for rail, b in flt["bucks"].items():
        u = b["ref"].lower()
        rows[f"fault_ind_{u}"] = _row(
            f"fault_ind_{u}", typ=b["peak_typ_a"], worst=b["peak_max_a"], limit=b["isat_a"], ltype="max", unit="A", kind="part", ref=b["inductor"], dig=2,
            corner=(f"{b['ref']} ({rail}) overloaded or shorted: the high-side peak limit ISC holds the inductor peak at 2.7 / 3.5 / 5.1 A (min / typ / max, p5), "
                    f"typical and maximum shown; the average output current reaches {lim['min']:.2f} / {lim['typ']:.2f} / {lim['max']:.2f} A (Equation 8), against the "
                    f"inductor's Irms {b['irms_a']:.2f} A (40 C rise) and the {b['rated_out_a']:g} A rating of the converter; in a dead short the converter holds its valley "
                    f"limit and enters hiccup (256 cycles, then {b['hiccup_off_s'] * 1e3:.0f} ms off)"),
            valid=("the inductor's Isat is the sheet's typical value at a 40 % drop of L, with no tolerance (Coilank p6); a peak over it lowers L rather than failing "
                   "the part at once, and the limit's turn-off delay adds an overshoot not counted here"),
            finding="P2", group="fault_ind")
        rows[f"fault_src_{u}"] = _row(
            f"fault_src_{u}", typ=b["i_in_typ_a"], worst=b["i_in_max_a"], limit=b["i_in_limit_a"], ltype="max", unit="A", kind="part", ref=b["ref"], dig=2,
            corner=(f"{b['ref']} ({rail}) at its overload limit {lim['typ']:.2f} A typical (12.0 V in) and {lim['max']:.2f} A maximum (11.4 V in) at the rated-bound output voltage: "
                    f"input current {b['i_in_typ_a']:.2f} / {b['i_in_max_a']:.2f} A with the efficiency at {b['eta_typ'] * 100:.0f} / {b['eta_worst'] * 100:.0f} % (A-ETA); in a dead short the "
                    f"average input current is {b['short_typ']['i_in_a']:.2f} / {b['short_worst']['i_in_a']:.2f} A (duty {b['short_worst']['duty'] * 100:.1f} % at the valley limit, A-SHORT); "
                    f"limit: FB11, the 12 V input bead, 4 A at 85 C"),
            valid=("one buck overloaded at a time; the 12 V adapter's own limit is not on file; the CON2 contact rating is 5 A (PWR-07), so FB11 is the tighter; "
                   "the sheet's efficiency plots end at 2 A"),
            finding=None, group="fault_src")
    for ref, l in flt["ldos"].items():
        u = ref.lower()
        sl = l["source_limit"]
        is_buck = l["source"] != "12V input"
        limit = sl["min"]
        lm = l["limit"]
        given = ", ".join(f"{k} {lm[k] * 1e3:g} mA" if lm[k] < 1 else f"{k} {lm[k]:g} A" for k in ("min", "typ", "max") if lm[k] is not None)
        flagged = ref in ("U22", "U23", "U24", "U25")
        rows[f"fault_src_{u}"] = _row(
            f"fault_src_{u}", typ=l["demand_typ_a"], worst=l["demand_worst_a"], limit=limit, ltype="max", unit="A", kind="part", ref=ref, rail=l["rail"], dig=2,
            corner=(f"{ref} ({l['rail']}) shorted or overloaded: it holds {lm['name']} ({given}; the stress used is {l['isc_worst_a'] * (1e3 if l['isc_worst_a'] < 1 else 1):g} "
                    f"{'mA' if l['isc_worst_a'] < 1 else 'A'}); the {l['source']} output then carries the rest of the {l['rail_in']} load (PWR-02) plus that current, "
                    f"{l['demand_typ_a']:.2f} A typical and {l['demand_worst_a']:.2f} A worst, against "
                    + (f"{sl['min']:.2f} A guaranteed (Equation 8 at the least limits), {sl['typ']:.2f} A typical and {sl['max']:.2f} A at the most" if is_buck
                       else "FB11's 4 A")),
            valid=("the guaranteed figure is the sum of the sheet's minimum limits; above it the converter may still deliver up to its typical and maximum overload current, "
                   "and when it does not the rail collapses into current limit and hiccup, taking every load on it down" if is_buck
                   else "the 12 V adapter's limit is not on file") + ("; " + A_ISCMAX_SHORT if not l["isc_max_given"] else ""),
            finding="P43" if flagged else None, group="fault_src")
    for rail, bd in flt["beads"].items():
        names = ", ".join(x["ref"] for x in bd["beads"])
        rows[f"fault_bead_{rail.lower()}"] = _row(
            f"fault_bead_{rail.lower()}", typ=bd["isc_typ_a"], worst=bd["isc_worst_a"], limit=bd["rated_a"], ltype="max", unit="A", kind="part", ref=bd["beads"][0]["ref"], rail=rail, dig=2,
            corner=(f"{bd['reg']} holds its short-circuit current on {rail}; a short beyond one of the beads ({names}) passes all of it through that bead, "
                    f"{bd['isc_worst_a']:g} A against {bd['rated_a']:g} A (BLM18PG181SN1D, 85 C)"),
            valid=("a short beyond the bead, one bead at a time; the source limits the current if it cannot supply it (fault_src rows); the bead's heating and the time "
                   "to open are not on the sheet" + ("; FB4's rating is a stand-in (T3)" if any(x["assumed"] for x in bd["beads"]) else "")
                   + ("; " + A_ISCMAX_SHORT if not bd["isc_max_given"] else "")),
            finding="P43" if bd["isc_worst_a"] > bd["rated_a"] else None, group="fault_bead")
    return rows


A_ISCMAX_SHORT = "the sheet gives a typical short-circuit current and no maximum, so the real part may exceed it (A-ISCMAX)"


def _rating_tables(rat: dict[str, Any] | None, flt: dict[str, Any] | None) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {"rating_caps_a": [], "rating_caps_b": [], "rating_beads": [], "rating_res": [], "fault_bucks": [], "fault_ldos": []}
    for g in GROUP_ORDER:
        grp = (rat or {}).get("caps", {}).get(g)
        if not grp:
            continue
        b = grp["binding"]
        out["rating_caps_a" if g in GROUP_ORDER[:6] else "rating_caps_b"].append({
            "group": GROUP_WORDS[g], "n": str(grp["n"]), "worst": f"{b['ref']} {b['value']}", "mpn": b["mpn"],
            "stress": f"{b['v_max']:.2f} / {b['rated_v']:g} V", "ratio": _pct(b["ratio"]),
            "sheet": f"{b['sheet']} p{b['page']}"})
    if rat:
        for x in sorted(rat["beads"], key=lambda x: -x["ratio"]) + sorted(rat["chokes"], key=lambda x: -x["ratio"]):
            out["rating_beads"].append({"ref": x["ref"], "kind": "bead" if x["ref"].startswith("FB") else "RF choke", "rail": x["rail"],
                                        "load": f"{x['typ_a']:.3f} / {x['max_a']:.3f} A", "rated": f"{x['rated_a']:g} A", "ratio": _pct(x["ratio"])})
        for key, words in (("led", "LED resistor"), ("pull", "pull-up, bias or enable"), ("div", "feedback divider")):
            for x in sorted(rat["res"][key], key=lambda x: -x["ratio"])[:3]:
                out["rating_res"].append({"ref": x["ref"], "kind": words, "rail": "", "load": f"{x['typ_w'] * 1e3:.1f} / {x['max_w'] * 1e3:.1f} mW",
                                            "rated": f"{x['rated_w'] * 1e3:.1f} mW", "ratio": _pct(x["ratio"])})
        for x in sorted(rat["leds"], key=lambda x: -x["ratio"])[:3]:
            out["rating_res"].append({"ref": x["ref"], "kind": "LED", "rail": x["rail"], "load": f"{x['typ_w'] * 1e3:.1f} / {x['max_w'] * 1e3:.1f} mW",
                                        "rated": f"{x['rated_w'] * 1e3:.0f} mW", "ratio": _pct(x["ratio"])})
    if flt:
        lim = flt["buck_limit"]
        for rail, b in flt["bucks"].items():
            out["fault_bucks"].append({
                "buck": f"{b['ref']} / {b['inductor']} ({rail})", "iout": f"{lim['min']:.2f} / {lim['typ']:.2f} / {lim['max']:.2f}",
                "peak": f"{b['peak_min_a']:.1f} / {b['peak_typ_a']:.1f} / {b['peak_max_a']:.1f}", "isat": f"{b['isat_a']:.2f} / Irms {b['irms_a']:.2f}",
                "i_in": f"{b['i_in_typ_a']:.2f} / {b['i_in_max_a']:.2f}", "short": f"{b['short_typ']['i_in_a']:.2f} / {b['short_worst']['i_in_a']:.2f}"})
        for ref, l in flt["ldos"].items():
            sl = l["source_limit"]
            out["fault_ldos"].append({
                "reg": f"{ref} ({l['rail']})", "isc": f"{l['isc_typ_a']:g} A" if l["isc_typ_a"] >= 1 else f"{l['isc_typ_a'] * 1e3:g} mA",
                "source": l["source"], "demand": f"{l['demand_typ_a']:.2f} / {l['demand_worst_a']:.2f}",
                "avail": (f"{sl['min']:.2f} / {sl['typ']:.2f} / {sl['max']:.2f}" if l["source"] != "12V input" else f"{sl['min']:g} (FB11)"),
                "bead": (f"{flt['beads'][l['rail']]['rated_a']:g} A" if l["rail"] in flt["beads"] else "none")})
    return out


def build_rule9_rows(
    rails: dict[str, dict[str, Any]],
    headroom_list: list[dict[str, Any]],
    pin_rows: list[dict[str, Any]],
    *,
    spice_data: dict[str, Any] | None = None,
    loadres: dict[str, Any] | None = None,
    diss: list[dict[str, Any]] | None = None,
    buck_ops: dict[str, dict[str, Any]] | None = None,
    loop: dict[str, Any] | None = None,
    ldo_dyn: dict[str, Any] | None = None,
    outcaps: dict[str, Any] | None = None,
    inp: dict[str, Any] | None = None,
    rat: dict[str, Any] | None = None,
    flt: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Assemble the unified Rule 9 `rows` mapping keyed by `coverage.yaml` row ID."""
    rows_by_id: dict[str, dict[str, Any]] = {}
    if loadres is not None and diss is not None:
        rows_by_id.update(build_load_rows(loadres, diss))
    if buck_ops is not None:
        rows_by_id.update(build_buck_rows(buck_ops))
    if loop is not None and ldo_dyn is not None:
        rows_by_id.update(build_dynamic_rows(loop, ldo_dyn, pin_rows))
    if outcaps is not None:
        rows_by_id.update(build_cap_rows(outcaps))
    if inp is not None:
        rows_by_id.update(build_input_rows(inp))
    if rat is not None:
        rows_by_id.update(build_rating_rows(rat))
    if flt is not None:
        rows_by_id.update(build_fault_rows(flt))

    for rname, rinfo in rails.items():
        rid = f"rail_{rname.lower()}"
        hw_c = rinfo["cases"][HEADLINE_CASE]
        rows_by_id[rid] = {
            "id": rid,
            "kind": "rail",
            "rail": rname,
            "net": rinfo["net"],
            "source": rinfo["source"],
            "typ": rinfo["cases"]["typ"]["nom"],
            "worst": hw_c["max"],
            "min_v": hw_c["min"],
            "max_v": hw_c["max"],
            "spread_mv": round((hw_c["max"] - hw_c["min"]) * 1000.0, 1),
            "unit": "V",
            "margin": None,
            "margin_rel_pct": None,
            "corner": f"{HEADLINE_CASE} ({hw_c['min']:.3f}..{hw_c['max']:.3f} V)",
            "validity_range": rinfo["validity_range"],
            "status": "Information",
            "needs_depth": False,
            "finding": None,
            "uses_handover": [],
            "placeholder": False,
        }

    for hr in headroom_list:
        rows_by_id[hr["id"]] = {
            "id": hr["id"],
            "kind": "headroom",
            "ref": hr["ref"],
            "rail": hr["rail"],
            "typ": hr["typ"],
            "worst": hr["worst"],
            "limit": hr["limit"],
            "limit_type": "min",
            "unit": "V",
            "margin": hr["margin"],
            "margin_mv": hr["margin_mv"],
            "margin_rel_pct": hr["margin_rel_pct"],
            "corner": hr["corner"],
            "validity_range": hr["validity_range"],
            "status": hr["status"],
            "needs_depth": hr["needs_depth"],
            "finding": hr["finding"],
            "uses_handover": hr["uses_handover"],
            "placeholder": hr["placeholder"],
        }

    for pr in pin_rows:
        rows_by_id[pr["id"]] = {
            "id": pr["id"],
            "kind": "pin",
            "ref": pr["ref"],
            "rail": pr["rail"],
            "pin_group": pr["pin_group"],
            "typ": pr["typ"],
            "worst": pr["worst"],
            "pin_min_v": pr["pin_min_v"],
            "pin_max_v": pr["pin_max_v"],
            "rec_min_v": pr["rec_min_v"],
            "rec_max_v": pr["rec_max_v"],
            "abs_max_v": pr["abs_max_v"],
            "unit": "V",
            "margin": pr["margin"],
            "margin_mv": pr["margin_mv"],
            "margin_rel_pct": pr["margin_rel_pct"],
            "corner": pr["corner"],
            "validity_range": pr["validity_range"],
            "out_of_range": pr["out_of_range"],
            "status": pr["status"],
            "needs_depth": pr["needs_depth"],
            "finding": pr["finding"],
            "uses_handover": pr["uses_handover"],
            "placeholder": pr["placeholder"],
        }

    if spice_data is not None:
        max_d = float(spice_data["max_in_reg_delta_mv"])
        lim_mv = 5.0
        m_mv = lim_mv - max_d
        m_rel = 100.0 * m_mv / lim_mv
        st = "Gap" if m_mv < 0 else ("Marginal" if m_rel < 10.0 else "Meets")
        rows_by_id["spice_power_tree"] = {
            "id": "spice_power_tree",
            "kind": "interface",
            "typ": max_d,
            "worst": max_d,
            "limit": lim_mv,
            "limit_type": "max",
            "unit": "mV",
            "margin": round(m_mv, 3),
            "margin_rel_pct": round(m_rel, 1),
            "corner": "4-corner ngspice DC tree (typ, rated_bound_high, rated_bound_low, rated_bound_dropout)",
            "validity_range": "Shared datasheet-calibrated DC subcircuits (analysis/_shared/sim/spice/regulators_dc.lib); in-regulation rails <= 5 mV tolerance",
            "status": st,
            "needs_depth": st in ("Gap", "Marginal"),
            "finding": None,
            "uses_handover": [],
            "placeholder": False,
        }

    return rows_by_id


def build_summary(
    rails: dict[str, dict[str, Any]],
    headroom_list: list[dict[str, Any]],
    pin_rows: list[dict[str, Any]],
    rows_by_id: dict[str, dict[str, Any]],
) -> dict[str, int]:
    return {
        "total_rails": len(rails),
        "total_headroom_rows": len(headroom_list),
        "total_pin_rows": len(pin_rows),
        "total_rows": len(rows_by_id),
        "pin_gaps": sum(1 for p in pin_rows if p["status"] == "Gap"),
        "pin_marginal": sum(1 for p in pin_rows if p["status"] == "Marginal"),
        "headroom_gaps": sum(1 for h in headroom_list if h["status"] == "Gap"),
        "headroom_marginal": sum(1 for h in headroom_list if h["status"] == "Marginal"),
        "flagged_rows": sum(1 for r in rows_by_id.values() if r["needs_depth"]),
        "placeholder_rows": sum(1 for r in rows_by_id.values() if r["placeholder"]),
    }


STABILITY_GROUPS = {"output_stability_ti": ("U20", "U21", "U39"), "output_stability_st_a": ("U22", "U23"), "output_stability_st_b": ("U24", "U25")}


def _stability_tables(outcaps: dict[str, Any] | None) -> dict[str, list[dict[str, Any]]]:
    """Tables of the PWR-05 cards: one line per regulator, grouped so that each card's slide holds its lines."""
    def line(rail: str, x: dict[str, Any]) -> dict[str, Any]:
        w = x["window"]
        return {"reg": f"{x['ref']} ({rail})",
                "pin_uf": f"{x['pin']['nom_f'] * 1e6:.2f} nominal, {x['pin']['min_f'] * 1e6:.2f} derated min",
                "rail_uf": f"{x['rail_caps']['nom_f'] * 1e6:.1f} nominal; derated {x['rail_caps']['min_f'] * 1e6:.1f} / {x['rail_caps']['typ_f'] * 1e6:.1f} / {x['rail_caps']['max_f'] * 1e6:.1f}",
                "cap_window": " and ".join(f"{'over' if s['type'] == 'min' else 'under'} {s['limit'] * 1e6:g}" for s in w["cap"]),
                "cap_verdict": "; ".join(f"{s['type']} {s['rel_pct']:+.0f} %" for s in w["cap"]),
                "esr_mohm": f"{x['rail_caps']['esr_ohm'] * 1e3:.2f} net / {x['pin']['esr_ohm'] * 1e3:.2f} pin",
                "esr_window": " and ".join(f"{'over' if s['type'] == 'min' else 'under'} {s['limit'] * 1e3:g}" for s in w["esr"]),
                "esr_verdict": "; ".join(f"{s['type']} {s['rel_pct']:+.0f} %" for s in w["esr"])}
    regs = (outcaps or {"regs": {}})["regs"]
    return {key: [line(r, x) for r, x in regs.items() if x["ref"] in refs] for key, refs in STABILITY_GROUPS.items()}


def build_tables(
    rails: dict[str, dict[str, Any]],
    headroom_list: list[dict[str, Any]],
    pin_rows: list[dict[str, Any]],
    *,
    spice_data: dict[str, Any] | None = None,
    loadres: dict[str, Any] | None = None,
    diss: list[dict[str, Any]] | None = None,
    buck_ops: dict[str, dict[str, Any]] | None = None,
    loop: dict[str, Any] | None = None,
    ldo_dyn: dict[str, Any] | None = None,
    outcaps: dict[str, Any] | None = None,
    inp: dict[str, Any] | None = None,
    rat: dict[str, Any] | None = None,
    flt: dict[str, Any] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Build compact table views consumed by `cards.yaml`."""
    room = static_headroom(pin_rows)

    def _ldo_step_line(rail: str, x: dict[str, Any]) -> dict[str, str]:
        return {"rail": rail, "reg": x["ref"], "step_a": f"{x['step']['typ_a']:.4f} / {x['step']['max_a']:.4f}",
                "dev_mv": f"{x['typ_v'] * 1e3:.2f} / {x['worst_v'] * 1e3:.2f}",
                "check_mv": f"{x['py_typ_v'] * 1e3:.2f} / {x['py_worst_v'] * 1e3:.2f} (Python)",
                "room_mv": f"{min(room[rail]['lo_mv'], room[rail]['hi_mv']):.1f}"}

    loop = loop or {"bucks": {}, "fits": [], "anchor_sw": {}}
    ldo_dyn = ldo_dyn or {"ldos": {}, "fits": {}}
    dyn_tables = {
        "buck_fits": [
            {"set": f["name"], "k0": f"{f['comp']['k0']:.0f}", "km": f"{f['comp']['km']:.1f}", "fz_khz": f"{f['comp']['fz'] / 1e3:.2f}",
             "fp_khz": f"{f['comp']['fp'] / 1e3:.0f}", "pm_deg": f"{f['anchor_pm_deg']:.1f}", "peak_mv": f"{f['model_peak_mv']:.0f}",
             "t20_us": f"{f['model_t20_us']:.0f}", "dc_mv": f"{f['model_dc_mv']:.1f}"}
            for f in loop["fits"]
        ],
        "buck_loop": [
            {"buck": f"{b['ref']} ({rail})", "cout_uf": f"{b['caps']['min_f'] * 1e6:.1f} / {b['caps']['typ_f'] * 1e6:.1f} / {b['caps']['max_f'] * 1e6:.1f}",
             "pm_deg": f"{b['pm']['typ_deg']:.1f} / {b['pm']['worst_deg']:.1f}", "fc_khz": f"{b['pm']['fc_typ_hz'] / 1e3:.1f} / {b['pm']['fc_worst_hz'] / 1e3:.1f}",
             "py_deg": f"{b['pm']['py_typ_deg']:.1f} / {b['pm']['py_worst_deg']:.1f}",
             "start_mv": f"{b['start']['typ_over_v'] * 1e3:.1f} / {b['start']['worst_over_v'] * 1e3:.1f}",
             "avg_start_mv": f"{b['start']['avg_typ_over_v'] * 1e3:.1f} / {b['start']['avg_worst_over_v'] * 1e3:.1f}",
             "room_mv": f"{room[rail]['hi_mv']:.1f}"}
            for rail, b in loop["bucks"].items()
        ],
        "load_step_bucks": [
            *({"rail": rail, "reg": b["ref"], "step_a": f"{b['step']['typ_a']:.3f} / {b['step']['max_a']:.3f}",
               "dev_mv": f"{b['step_resp']['typ_v'] * 1e3:.1f} / {b['step_resp']['worst_v'] * 1e3:.1f}",
               "check_mv": f"{b['step_resp']['sw_dip_typ_v'] * 1e3:.1f} / {max(b['step_resp']['sw_dip_worst_v'], b['step_resp']['sw_over_worst_v']) * 1e3:.1f} (switching)",
               "room_mv": f"{min(room[rail]['lo_mv'], room[rail]['hi_mv']):.1f}"}
              for rail, b in loop["bucks"].items()),
            *(_ldo_step_line(rail, x) for rail, x in ldo_dyn["ldos"].items() if rail in PA_LDO_RAILS),
        ],
        "load_step_ldos": [_ldo_step_line(rail, x) for rail, x in ldo_dyn["ldos"].items() if rail not in PA_LDO_RAILS],
        **_stability_tables(outcaps),
        **_input_tables(inp),
        **_rating_tables(rat, flt),
        "ldo_fits": [
            {"family": fam, "set": f["name"], "g": f"{f['g']:.2f}", "wi_krad": f"{f['wi'] / 1e3:.1f}",
             "dip_mv": f"{f['model_dip_v'] * 1e3:.1f}", "t20_us": f"{f['model_t20_s'] * 1e6:.1f}"}
            for fam, fs in ldo_dyn["fits"].items() for f in fs if f["name"] == "typ"
        ],
    }
    rail_table = [
        {
            "rail": rname,
            "source": rinfo["source"],
            "typ_v": f"{rinfo['cases']['typ']['nom']:.3f}",
            "ambient_v": f"{rinfo['cases']['ambient']['min']:.3f} .. {rinfo['cases']['ambient']['max']:.3f}",
            "rated_bound_v": f"{rinfo['cases']['rated_bound']['min']:.3f} .. {rinfo['cases']['rated_bound']['max']:.3f}",
        }
        for rname, rinfo in rails.items()
    ]

    setpoint_table = []
    for rname, rinfo in rails.items():
        rb = rinfo["cases"][HEADLINE_CASE]
        if rinfo.get("divider"):
            d = rinfo["divider"]
            network = f"{rinfo['source']}: {d['r_top']} {d['r_top_ohm']:g} ohm / {d['r_bot']} {d['r_bot_ohm']:g} ohm"
        elif rname == "12V":
            network = f"CON2 -> {rinfo['source']} ({rinfo['fb11_drop_max_v'] * 1000.0:.1f} mV max drop)"
        else:
            continue  # fixed-output LDOs have no divider
        setpoint_table.append({
            "rail": rname,
            "network": network,
            "typ_v": f"{rinfo['cases']['typ']['nom']:.3f}",
            "rated_bound_v": f"{rb['min']:.3f} .. {rb['max']:.3f}",
        })

    headroom_table = [
        {
            "reg": f"{h['ref']} ({h['rail']})",
            "upstream": h["upstream"],
            "vin_min_v": f"{h['worst']:.3f}",
            "vout_max_v": f"{h['cases'][HEADLINE_CASE]['vout_max_v']:.3f}",
            "vdo_max_mv": f"{h['vdo_max_v']*1000:.0f}",
            "margin_mv": f"{h['margin_mv']:+.0f}",
            "curve_mv": f"{h['margin_curve_125c_mv']:+.0f}" if h["margin_curve_125c_mv"] is not None else "n/a",
            "status": h["status"],
        }
        for h in headroom_list
    ]

    def _pin_rows(pred) -> list[dict[str, Any]]:
        return [
            {
                "rail": p["rail"],
                "part": f"{p['ref']} ({p['pin_group']})",
                "drop_mv": f"{p['total_drop_max_mv']:.1f}",
                "pin_range_v": f"{p['pin_min_v']:.3f} .. {p['pin_max_v']:.3f}",
                "limit_v": f"{p['rec_min_v']:.3g} .. {p['rec_max_v']:.3g}",
                "margin_mv": f"{p['margin_mv']:+.0f}",
                "status": p["status"],
                "finding": p["finding"] or "—",
            }
            for p in pin_rows
            if pred(p)
        ]

    return {
        "rails": rail_table,
        "setpoints": setpoint_table,
        "headroom": headroom_table,
        "pins_12v_1v0_10v": _pin_rows(lambda p: p["rail"] in ("12V", "1V0", "10V")),
        "pins_3v8": _pin_rows(lambda p: p["rail"] == "3V8"),
        "pins_5v6_5v_3v3a": _pin_rows(lambda p: p["rail"] in ("5V6", "5V", "3V3A", "ADC_3V0")),
        "pins_3v0": _pin_rows(lambda p: p["rail"] == "3V0"),
        "pins_1v8_3v3d_core": _pin_rows(
            lambda p: p["rail"] == "1V8" or (p["rail"] == "3V3D" and p["ref"] in ("U30", "U8", "U6", "Y2"))
        ),
        "pins_3v3d_usb_mem": _pin_rows(
            lambda p: p["rail"] == "3V3D" and p["ref"] in ("U32", "U33", "U40")
        ),
        "spice_rails": [
            {
                "rail": r["rail"],
                "typ_spice_v": f"{r['typ_spice_v']:.3f}",
                "high_ana_v": f"{r['high_ana_v']:.3f}",
                "high_spice_v": f"{r['high_spice_v']:.3f}",
                "delta_mv": f"{r['delta_high_mv']:+.2f}",
                "dropout_spice_v": f"{r['dropout_spice_v']:.3f}",
                "behavior": r["behavior"],
            }
            for r in (spice_data or {}).get("rails", [])
        ],
        "loads": [
            {
                "rail": rail,
                "typ_ma": f"{t['typ_a'] * 1000:.1f}",
                "max_ma": f"{t['max_a'] * 1000:.1f}",
                "floor_ma": f"{t['floor_max_a'] * 1000:.1f}",
                "limit_ma": f"{t['limit_a'] * 1000:.0f}",
                "margin_pct": f"{t['margin_rel_pct']:.0f}",
            }
            for rail, t in (loadres or {}).get("rails", {}).items()
        ],
        "assumed_loads": [
            {
                "rail": r["rail"],
                "ref": r["ref"],
                "what": r["what"],
                "typ_ma": f"{r['typ_a'] * 1000:.2f}",
                "max_ma": f"{r['max_a'] * 1000:.2f}",
                "how": r["how"] + (" (assumed)" if r["assumed"] else ""),
            }
            for r in (loadres or {}).get("rows", [])
            if r["assumed"]
        ],
        "buck_ontime": [
            {
                "buck": f"{o['ref']} ({o['rail']})",
                "vout": f"{o['vout_min_v']:.3f} .. {o['vout_max_v']:.3f}",
                "ton_typ_ns": f"{o['t_on_typ_s'] * 1e9:.0f}",
                "ton_min_ns": f"{o['t_on_min_s'] * 1e9:.0f}",
                "vin_fold_typ": f"{o['vin_foldback_typ_v']:.1f}",
                "vin_fold_min": f"{o['vin_foldback_min_v']:.1f}",
                "f_fold_khz": f"{o['f_fold_worst_hz'] / 1e3:.0f}" if o["folds_in_range"] else "none",
                "toff_min_ns": f"{o['t_off_min_s'] * 1e9:.0f}",
            }
            for o in (buck_ops or {}).values()
        ],
        "buck_inductor": [
            {
                "buck": f"{o['ref']} / {o['inductor']}",
                "ripple_a": f"{o['ripple_min_a']:.2f} / {o['ripple_typ_a']:.2f} / {o['ripple_max_a']:.2f}",
                "kind_pct": f"{o['kind_min'] * 100:.1f} / {o['kind_typ'] * 100:.1f} / {o['kind_max'] * 100:.1f}",
                "iout_a": f"{o['i_out_typ_a']:.2f} / {o['i_out_max_a']:.2f}",
                "peak_a": f"{o['peak_typ_a']:.2f} / {o['peak_max_a']:.2f}",
                "isat_a": f"{o['isat_a']:.2f}",
                "ilim_a": f"{o['ilim_min_a']:.1f} / {o['ilim_typ_a']:.1f} / {o['ilim_max_a']:.1f}",
                "ilim_ratio": f"{o['ilim_over_isat']:.2f}",
            }
            for o in (buck_ops or {}).values()
        ],
        "dissipation": [
            {
                "ref": p["ref"],
                "kind": p["kind"],
                "rail": p["rail"],
                "typ_mw": f"{p['typ_w'] * 1000:.1f}",
                "max_mw": f"{p['max_w'] * 1000:.1f}",
            }
            for p in sorted(diss or [], key=lambda p: -p["max_w"])[:14]
        ],
        **dyn_tables,
    }


def build_handover_quantities(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Build Appendix A hand-over entries published by `analysis/power/` (Rule 5 Option A: non-placeholder)."""
    setpoints = {
        rname: {
            "net": r["net"],
            "source": r["source"],
            "cases": {
                cname: {"nom_v": c["nom"], "min_v": c["min"], "max_v": c["max"]}
                for cname, c in r["cases"].items()
            },
        }
        for rname, r in data["rails"].items()
    }
    pin_voltages = [
        {
            "rail": p["rail"],
            "part": p["ref"],
            "pin_group": p["pin_group"],
            "typ_v": p["typ"],
            "min_v": p["pin_min_v"],
            "max_v": p["pin_max_v"],
            "drop_max_mv": p["total_drop_max_mv"],
            "rec_min_v": p["rec_min_v"],
            "rec_max_v": p["rec_max_v"],
            "abs_max_v": p["abs_max_v"],
            "margin_mv": p["margin_mv"],
            "status": p["status"],
        }
        for p in data["pin_list"]
    ]
    loads_ = data["loads"]
    ldo_hr = {
        h["ref"]: {
            "rail": h["rail"],
            "upstream": h["upstream"],
            "vin_min_v": h["worst"],
            "vout_max_v": h["cases"][HEADLINE_CASE]["vout_max_v"],
            "vdo_max_v": h["vdo_max_v"],
            "margin_v": h["margin"],
            "margin_curve_125c_mv": h["margin_curve_125c_mv"],
            "status": h["status"],
        }
        for h in data["headroom_list"]
    }
    return {
        "rail_setpoints": {
            "description": "Rail set points (nom/min/max) across typ, ambient (0..70 C), and rated_bound (0..155 C) cases",
            "unit": "V",
            "case": "typ | ambient | rated_bound",
            "validity_range": "0..70 C ambient, 12 V +-5%, divider TCR evaluated to fixed 155 C component rating bound (thermal/ verifies T_local <= rating)",
            "placeholder": False,
            "depends_on": [],
            "value": setpoints,
        },
        "rail_voltage_at_pin": {
            "description": "Worst-case (rated_bound) and typical voltage at every supply pin including bead & series-R drops",
            "unit": "V",
            "case": "rated_bound",
            "validity_range": "0..155 C divider rating bound, 12 V +-5%; FB4 drop 0 mV (T3); QPA9501 current at 22 dBm floor (P12)",
            "placeholder": False,
            "depends_on": [],
            "value": pin_voltages,
        },
        "ldo_headroom": {
            "description": "Worst-case LDO input headroom (Vin_min - Vout_max - Vdo_max) per regulator",
            "unit": "V",
            "case": "rated_bound",
            "validity_range": "Rated-load datasheet max dropout (LD39200 250 mV, LP5907 250 mV, TPS7A49 600 mV)",
            "placeholder": False,
            "depends_on": [],
            "value": ldo_hr,
        },
        "rail_load_current": {
            "description": "Load current per rail (typical, maximum, and the maximum with no named assumption) and at the 12 V input, with every load row and its source",
            "unit": "A",
            "case": "typ | max | max_without_assumptions",
            "validity_range": "datasheet currents at 25 C; FPGA at the rated 100 C junction (A-FPGA); 12 V input taken at 12.0 V (typical) and 11.4 V (maximum); "
                              "named assumptions A-PA (QPA9501 at 24.4 dBm, P12), A-J2 and A-SD (P13), A-FPGA, A-IO",
            "placeholder": False,
            "depends_on": [],
            "assumptions": loads_["assumptions"],
            "value": {
                "rails": {
                    rail: {
                        "typ_a": round(t["typ_a"], 5), "max_a": round(t["max_a"], 5), "max_without_assumptions_a": round(t["floor_max_a"], 5),
                        "limit_a": t["limit_a"], "margin_rel_pct": round(t["margin_rel_pct"], 1),
                    }
                    for rail, t in loads_["rails"].items()
                },
                "input_12v": {
                    "typ_a_at_12v": round(loads_["rails"]["12V"]["typ_a"], 5), "max_a_at_11v4": round(loads_["rails"]["12V"]["max_a"], 5),
                    "goal_a": loads_["rails"]["12V"]["limit_a"], "report_above_a": loads_["rails"]["12V"]["report_a"],
                },
                "loads": [
                    {"id": r["id"], "ref": r["ref"], "rail": r["rail"], "typ_a": round(r["typ_a"], 6), "max_a": round(r["max_a"], 6),
                     "how": r["how"], "assumed": r["assumed"], "finding": r["finding"], "src": r["src"]}
                    for r in loads_["rows"]
                ],
                "regulator_inputs": [
                    {"ref": ri["ref"], "rail_in": ri["rail_in"], "rail_out": ri["rail_out"], "typ_a": round(ri["typ_a"], 6), "max_a": round(ri["max_a"], 6)}
                    for ri in loads_["reg_inputs"]
                ],
            },
        },
        "buck_operating_point": {
            "description": "Operating point of each buck U17-U19: on-time and the input at which the frequency folds back (typical and worst), ripple current (smallest, typical, largest), inductor, load, "
                           "peak against saturation and the high-side current limit",
            "unit": "mixed (s, V, A, Hz, H)",
            "case": "typ | worst",
            "validity_range": "board input 11.4 to 12.6 V; set point, switching frequency 0.95 to 1.25 MHz and inductance +-20 % taken at every combination; tON_min 70 ns is the sheet's "
                              "typical value; load maximum of U18 and U19 holds named assumptions (P12, P13); derated output capacitance follows from PWR-05",
            "placeholder": False,
            "depends_on": [],
            "value": {
                o["ref"]: {
                    "rail": o["rail"], "inductor": o["inductor"], "l_nom_uh": round(o["l_nom_h"] * 1e6, 3),
                    "fsw_typ_khz": round(o["fsw_typ_hz"] / 1e3, 1), "fsw_max_khz": round(o["fsw_max_hz"] / 1e3, 1),
                    "t_on_min_limit_ns": round(o["t_on_limit_s"] * 1e9, 1),
                    "t_on_typ_ns": round(o["t_on_typ_s"] * 1e9, 1), "t_on_worst_ns": round(o["t_on_min_s"] * 1e9, 1),
                    "vin_foldback_typ_v": round(o["vin_foldback_typ_v"], 3), "vin_foldback_worst_v": round(o["vin_foldback_min_v"], 3),
                    "f_fold_worst_khz": round(o["f_fold_worst_hz"] / 1e3, 1), "folds_in_range": o["folds_in_range"],
                    "ripple_typ_a": round(o["ripple_typ_a"], 4), "ripple_min_a": round(o["ripple_min_a"], 4), "ripple_max_a": round(o["ripple_max_a"], 4),
                    "i_out_typ_a": round(o["i_out_typ_a"], 4), "i_out_max_a": round(o["i_out_max_a"], 4),
                    "peak_typ_a": round(o["peak_typ_a"], 4), "peak_max_a": round(o["peak_max_a"], 4), "isat_a": o["isat_a"],
                    "ilim_min_a": o["ilim_min_a"], "ilim_max_a": o["ilim_max_a"],
                }
                for o in data["buck_ops"].values()
            },
        },
        "input_capacitance": {
            "description": "Capacitance and ESR of the 12 V input: the capacitors on /power/12V behind FB11 and the jack capacitor C64 ahead of it, "
                           "derated for DC bias, tolerance and temperature (minimum, typical, maximum)",
            "unit": "F, ohm",
            "case": "min | typ | max",
            "validity_range": "bias 11.4 to 12.6 V (minimum at the highest input, maximum at the lowest); 70 C board ambient; DC-bias curve of the CL21A106KAYNNN "
                              "scaled to the other parts at the same fraction of rated voltage (A-CBIAS); ESR a single 100 kHz value, no spread (A-CESR)",
            "placeholder": False,
            "depends_on": [],
            "value": {
                g: {"min_f": round(x["min_f"], 9), "typ_f": round(x["typ_f"], 9), "max_f": round(x["max_f"], 9), "nom_f": round(x["nom_f"], 9),
                    "esr_min_ohm": round(x["esr_ohm"], 6), "esr_typ_ohm": round(x["esr_ohm"], 6), "esr_max_ohm": round(x["esr_ohm"], 6),
                    "parts": x["parts"]}
                for g, x in data["input_12v"]["capacitance"].items() if g in ("rail", "jack")
            },
        },
        "output_capacitance": {
            "description": "Capacitance and ESR at each regulator output as its loop sees it (ceramics directly on the output net), derated for bias, tolerance "
                           "and temperature; for U20-U25 and U39 also the datasheet stability window and the margin of its binding side",
            "unit": "F, ohm",
            "case": "min | typ | max",
            "validity_range": "output at its nominal set point; 70 C board ambient; capacitors behind a bead or choke left out; bias curve and ESR as for input_capacitance "
                              "(A-CBIAS, A-CESR); for a linear regulator the minimum is the pin capacitors on the regulator's own sheet and the maximum every capacitor "
                              "on the rail (PWR-05); the buck value is the whole output net (PWR-04)",
            "placeholder": False,
            "depends_on": [],
            "value": {
                **{
                    b["ref"]: {"rail": b["rail"], "kind": "buck", "min_f": round(b["caps"]["min_f"], 9), "typ_f": round(b["caps"]["typ_f"], 9),
                               "max_f": round(b["caps"]["max_f"], 9), "esr_min_ohm": round(b["caps"]["esr_ohm"], 6),
                               "esr_typ_ohm": round(b["caps"]["esr_ohm"], 6), "esr_max_ohm": round(b["caps"]["esr_ohm"], 6), "window": None}
                    for b in data["buck_loop"]["bucks"].values()
                },
                **{
                    r["ref"]: {
                        "rail": r["rail"], "kind": "ldo", "min_f": round(r["rail_caps"]["min_f"], 9), "typ_f": round(r["rail_caps"]["typ_f"], 9),
                        "max_f": round(r["rail_caps"]["max_f"], 9), "pin_min_f": round(r["pin"]["min_f"], 9),
                        "esr_min_ohm": round(r["rail_caps"]["esr_ohm"], 6), "esr_typ_ohm": round(r["rail_caps"]["esr_ohm"], 6),
                        "esr_max_ohm": round(r["pin"]["esr_ohm"], 6),
                        "window": {
                            "sheet": r["window"]["source"]["sheet"], "page": r["window"]["source"]["page"],
                            "cap_sides": [{k: s[k] for k in ("type", "limit", "value", "margin")} for s in r["window"]["cap"]],
                            "esr_sides": [{k: s[k] for k in ("type", "limit", "value", "margin")} for s in r["window"]["esr"]],
                            "cap_binding_rel_pct": round(r["window"]["cap_binding"]["rel_pct"], 1),
                            "esr_binding_rel_pct": round(r["window"]["esr_binding"]["rel_pct"], 1),
                        },
                    }
                    for r in data["output_caps"]["regs"].values()
                },
            },
        },
        "regulator_step_response": {
            "description": "Load-step response of each regulator: step size and edge, peak output deviation, time to recover to within 20 % of the deviation, and for "
                           "the bucks the loop phase margin, crossover and the start-up overshoot (typical and worst corner)",
            "unit": "A, s, V, deg, Hz",
            "case": "typ | worst",
            "validity_range": "behavioural model fitted to the datasheet (the LMR51420 inner loop is not published) checked by a switching deck and a second method; "
                              "step typical to maximum load of the rail, the PA enable (0 to the QPA9501 current, A-PA, P12) on U19 and U22; worst corner 11.4 V, "
                              "0.95 MHz, +20 % inductance, minimum derated output capacitance; U24 and U25 steps hold the named load assumptions of PWR-02",
            "placeholder": False,
            "depends_on": [],
            "value": {
                **{
                    b["ref"]: {
                        "rail": b["rail"], "kind": "buck", "step_typ_a": round(b["step"]["typ_a"], 4), "step_max_a": round(b["step"]["max_a"], 4), "edge_s": b["step"]["edge_s"], "step_what": b["step"]["what"],
                        "peak_dev_typ_v": round(b["step_resp"]["typ_v"], 5), "peak_dev_worst_v": round(b["step_resp"]["worst_v"], 5),
                        "t20_typ_us": round(b["step_resp"]["t20_typ_us"], 2), "t20_worst_us": round(b["step_resp"]["t20_worst_us"], 2),
                        "pm_typ_deg": round(b["pm"]["typ_deg"], 1), "pm_worst_deg": round(b["pm"]["worst_deg"], 1),
                        "fc_typ_hz": round(b["pm"]["fc_typ_hz"], 0), "fc_worst_hz": round(b["pm"]["fc_worst_hz"], 0),
                        "start_over_typ_v": round(b["start"]["typ_over_v"], 5), "start_over_worst_v": round(b["start"]["worst_over_v"], 5),
                        "start_worst_settled": b["start"]["worst_settled"],
                        "corner_typ": b["step_resp"]["corner_typ"], "corner_worst": b["step_resp"]["corner_worst"],
                    }
                    for b in data["buck_loop"]["bucks"].values()
                },
                **{
                    d["ref"]: {
                        "rail": d["rail"], "kind": "ldo", "step_typ_a": round(d["step"]["typ_a"], 4), "step_max_a": round(d["step"]["max_a"], 4), "edge_s": d["step"]["edge_s"], "step_what": d["step"]["what"],
                        "peak_dev_typ_v": round(d["typ_v"], 6), "peak_dev_worst_v": round(d["worst_v"], 6),
                        "t20_typ_us": round(d["t20_typ_us"], 2), "t20_worst_us": round(d["t20_worst_us"], 2),
                        "pm_typ_deg": round(d["pm_typ_deg"], 1), "pm_worst_deg": round(d["pm_worst_deg"], 1),
                        "corner_typ": d["corner_typ"], "corner_worst": d["corner_worst"],
                    }
                    for d in data["ldo_step"]["ldos"].values()
                },
            },
        },
        "dissipation_per_part": {
            "description": "Dissipation of every part on the rails: typical (nominal rail voltages, typical currents) and maximum (highest rail voltage, maximum currents)",
            "unit": "W",
            "case": "typ | max",
            "validity_range": "no thermal feedback: junction and local temperatures are thermal's; FPGA currents at 100 C junction (A-FPGA); IC power has no RF credit "
                              "except U14 typical (24.4 dBm out); buck IC loss from the LMR51420 efficiency curve less the board inductor's I^2 R; U14 current assumed (A-PA, P12)",
            "placeholder": False,
            "depends_on": [],
            "value": [
                {"ref": p["ref"], "kind": p["kind"], "rail": p["rail"], "typ_w": round(p["typ_w"], 6), "max_w": round(p["max_w"], 6),
                 "basis": p["basis"], "assumed": p["assumed"], "finding": p["finding"]}
                for p in sorted(data["dissipation"], key=lambda p: -p["max_w"])
            ],
        },
    }
