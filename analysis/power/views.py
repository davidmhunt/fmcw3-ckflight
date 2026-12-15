"""Presentation tables, Rule 9 row assembly, and hand-over payload builders for `analysis/power/`.

Separated strictly from physics (`models/`): transforms pure model outputs into the JSON tables
consumed by `cards.yaml` and the Appendix A hand-over structure written to `handover/power.yaml`.
"""
from __future__ import annotations

from typing import Any

from .models.common import HEADLINE_CASE


def build_rule9_rows(
    rails: dict[str, dict[str, Any]],
    headroom_list: list[dict[str, Any]],
    pin_rows: list[dict[str, Any]],
    *,
    spice_data: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Assemble the unified Rule 9 `rows` mapping keyed by `coverage.yaml` row ID."""
    rows_by_id: dict[str, dict[str, Any]] = {}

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
    }
