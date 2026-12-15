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
    "12V": "holds the PA current at 24.4 dBm (A-PA) and the J2 and SD allowances (A-J2, A-SD)",
    "5V": "holds the PA current at 24.4 dBm (A-PA)",
    "5V6": "holds the PA current at 24.4 dBm (A-PA) through U22",
    "3V3D": "holds the J2 and SD allowances (A-J2, A-SD)",
    "3V8": "holds the J2 and SD allowances (A-J2, A-SD) through U25",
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
            "validity_range": "typical at nominal rail voltage and typical currents; maximum at the highest rail voltage, maximum currents (no thermal feedback)",
            "out_of_range": (flagged[0].get("note") or "built on an assumed load current") if rid == "dis_u14_pa" else False,
            "status": "Information", "needs_depth": rid == "dis_u14_pa", "finding": "P12" if rid == "dis_u14_pa" else None,
            "uses_handover": [], "placeholder": False,
        }
    return rows


def build_rule9_rows(
    rails: dict[str, dict[str, Any]],
    headroom_list: list[dict[str, Any]],
    pin_rows: list[dict[str, Any]],
    *,
    spice_data: dict[str, Any] | None = None,
    loadres: dict[str, Any] | None = None,
    diss: list[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Assemble the unified Rule 9 `rows` mapping keyed by `coverage.yaml` row ID."""
    rows_by_id: dict[str, dict[str, Any]] = {}
    if loadres is not None and diss is not None:
        rows_by_id.update(build_load_rows(loadres, diss))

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


def build_tables(
    rails: dict[str, dict[str, Any]],
    headroom_list: list[dict[str, Any]],
    pin_rows: list[dict[str, Any]],
    *,
    spice_data: dict[str, Any] | None = None,
    loadres: dict[str, Any] | None = None,
    diss: list[dict[str, Any]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Build compact table views consumed by `cards.yaml`."""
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
