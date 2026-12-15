"""Pure physics model for all 7 linear regulators (set points and input headroom)."""
from __future__ import annotations

from typing import Any

from analysis._shared import netlist as NL
from analysis._shared.parts import ld39200 as LD
from analysis._shared.parts import lp5907 as LP
from analysis._shared.parts import tps7a49 as TPS
from .common import ALL_CASES, HEADLINE_CASE, divider_vout_corners, find_divider

LDO_DEFS = (
    {"rail": "10V",     "ref": "U21", "family": "tps7a49", "upstream": "12V", "fb_net": "Net-(U21-FB)",  "vout_net": "/10V",          "fixed_v": None,               "i_typ_a": 0.0017, "i_max_a": 0.0024},
    {"rail": "5V",      "ref": "U22", "family": "ld39200", "upstream": "5V6", "fb_net": "Net-(U22-ADJ)", "vout_net": "/5V",           "fixed_v": None,               "i_typ_a": 0.740,  "i_max_a": 0.958},
    {"rail": "1V8",     "ref": "U23", "family": "ld39200", "upstream": "3V8", "fb_net": "Net-(U23-ADJ)", "vout_net": "/1V8",          "fixed_v": None,               "i_typ_a": 0.097,  "i_max_a": 0.288},
    {"rail": "3V3A",    "ref": "U24", "family": "ld39200", "upstream": "3V8", "fb_net": "Net-(U24-ADJ)", "vout_net": "/3V3A",         "fixed_v": None,               "i_typ_a": 0.0358, "i_max_a": 0.0498},
    {"rail": "3V3D",    "ref": "U25", "family": "ld39200", "upstream": "3V8", "fb_net": None,            "vout_net": "/3V3D",         "fixed_v": LD.VOUT_3V3_NOM_V,  "i_typ_a": 0.104,  "i_max_a": 0.538},
    {"rail": "3V0",     "ref": "U20", "family": "lp5907",  "upstream": "3V8", "fb_net": None,            "vout_net": "/3V0",          "fixed_v": LP.VOUT_3V0_NOM_V,  "i_typ_a": 0.164,  "i_max_a": 0.200},
    {"rail": "ADC_3V0", "ref": "U39", "family": "lp5907",  "upstream": "3V8", "fb_net": None,            "vout_net": "/fpga/adc/3V0", "fixed_v": LP.VOUT_3V0_NOM_V,  "i_typ_a": 0.0782, "i_max_a": 0.0952},
)


def _dropout_specs(ldo: dict[str, Any]) -> tuple[float, float | None, float | None, str, int, float]:
    """Return `(vdo_max, vdo_typ, vdo_curve_125c, sheet, page, acc_headroom_req)`."""
    fam = ldo["family"]
    if fam == "ld39200":
        vdo_typ = (
            LD.VDO_FIXED_2A_TYP_V
            if ldo["fixed_v"]
            else (LD.VDO_ADJ_2A_5V3_TYP_V if ldo["rail"] == "5V" else LD.VDO_ADJ_2A_2V5_TYP_V)
        )
        return (
            LD.VDO_MAX_V,
            vdo_typ,
            LD.VDO_FIG9_1A_125C_TYP_V,
            LD.SHEET,
            7 if ldo["fixed_v"] else 6,
            LD.ACCURACY_MIN_HEADROOM_V,
        )
    if fam == "lp5907":
        return LP.VDO_SOT23_250MA_MAX_V, None, None, LP.SHEET, 5, LP.ACCURACY_MIN_HEADROOM_V
    return (
        TPS.VDO_150MA_MAX_V,
        TPS.VDO_150MA_TYP_V,
        TPS.VDO_FIG9_10MA_125C_TYP_V,
        TPS.SHEET,
        6,
        TPS.ACCURACY_MIN_HEADROOM_V,
    )


def evaluate(
    nl: NL.Netlist,
    upstream_rails: dict[str, dict[str, Any]],
    *,
    amb_min_c: float,
    amb_max_c: float,
    thermal_tbl: dict[str, Any],
    thermal_is_ph: bool,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Evaluate all 7 LDO rails and headroom rows. Returns `(ldo_rails, headroom_list)`."""
    ldo_rails: dict[str, dict[str, Any]] = {}
    headroom_list: list[dict[str, Any]] = []

    for ldo in LDO_DEFS:
        ref = ldo["ref"]
        fam = ldo["family"]
        up_rail = upstream_rails[ldo["upstream"]]
        cases_out: dict[str, Any] = {}
        divider_info = None
        uses_thermal = False

        if ldo["fixed_v"] is not None:
            vnom = float(ldo["fixed_v"])
            tol = LD.VOUT_FIXED_TOL_TEMP if fam == "ld39200" else LP.VOUT_TOL_TEMP
            for cname in ALL_CASES:
                if cname == "typ":
                    cases_out[cname] = {"nom": round(vnom, 6), "min": round(vnom, 6), "max": round(vnom, 6), "clamped_parts": []}
                else:
                    cases_out[cname] = {
                        "nom": round(vnom, 6),
                        "min": round(vnom * (1.0 - tol), 6),
                        "max": round(vnom * (1.0 + tol), 6),
                        "clamped_parts": [],
                    }
        else:
            uses_thermal = True
            rt_ref, rb_ref = find_divider(nl, ldo["fb_net"], ldo["vout_net"])
            rt_nom, rb_nom = nl.r(rt_ref), nl.r(rb_ref)
            divider_info = {"r_top": rt_ref, "r_top_ohm": rt_nom, "r_bot": rb_ref, "r_bot_ohm": rb_nom}
            if fam == "ld39200":
                vref_typ = LD.VADJ_TYP_V
                vref_lo, vref_hi = vref_typ * (1.0 - LD.VADJ_TOL_TEMP), vref_typ * (1.0 + LD.VADJ_TOL_TEMP)
                ifb_lo, ifb_typ, ifb_hi = -LD.IADJ_TYP_A, 0.0, +LD.IADJ_TYP_A
            else:
                vref_typ = TPS.VFB_TYP_V
                vref_lo, vref_hi = vref_typ * (1.0 - TPS.VOUT_TOL_TEMP), vref_typ * (1.0 + TPS.VOUT_TOL_TEMP)
                ifb_lo, ifb_typ, ifb_hi = -TPS.IFB_MAX_A, TPS.IFB_TYP_A, +TPS.IFB_MAX_A
            for cname in ALL_CASES:
                cases_out[cname] = divider_vout_corners(
                    vref_lo=vref_lo,
                    vref_typ=vref_typ,
                    vref_hi=vref_hi,
                    rt_nom=rt_nom,
                    rb_nom=rb_nom,
                    rt_ref=rt_ref,
                    rb_ref=rb_ref,
                    ifb_lo=ifb_lo,
                    ifb_typ=ifb_typ,
                    ifb_hi=ifb_hi,
                    case=cname,
                    thermal_tbl=thermal_tbl,
                    amb_min_c=amb_min_c,
                    amb_max_c=amb_max_c,
                )

        vdo_max, vdo_typ, vdo_curve_125c, vdo_sheet, vdo_page, acc_req = _dropout_specs(ldo)
        half_rip = up_rail["ripple_pp_v"] / 2.0
        hr_cases: dict[str, Any] = {}
        for cname in ALL_CASES:
            vin_c = up_rail["cases"][cname]["min"] - (0.0 if cname == "typ" else half_rip)
            vout_c = cases_out[cname]["max"]
            vdo_c = (vdo_typ if vdo_typ is not None else vdo_max) if cname == "typ" else vdo_max
            req_vin = vout_c + vdo_c
            margin_v = vin_c - req_vin
            curve_margin_v = (vin_c - (vout_c + vdo_curve_125c)) if vdo_curve_125c is not None else None
            hr_cases[cname] = {
                "vin_min_v": round(vin_c, 6),
                "vout_max_v": round(vout_c, 6),
                "vdo_v": round(vdo_c, 6),
                "req_vin_v": round(req_vin, 6),
                "margin_v": round(margin_v, 6),
                "margin_curve_125c_v": round(curve_margin_v, 6) if curve_margin_v is not None else None,
                "dropout_vout_v": round(vin_c - vdo_max, 6),
            }

        hw_hr = hr_cases[HEADLINE_CASE]
        acc_met = (up_rail["cases"][HEADLINE_CASE]["min"] - half_rip) >= (cases_out["typ"]["nom"] + acc_req)
        clamped_hw = cases_out[HEADLINE_CASE]["clamped_parts"]
        val_parts = [f"accuracy spec requires VIN >= VOUT + {acc_req:.1f} V ({'met' if acc_met else 'NOT met at worst corner'})"]
        if fam == "ld39200" and not ldo["fixed_v"]:
            val_parts.append("I_ADJ=100 nA is typical-only (no max in ST DS10079 Table 5)")
        if clamped_hw:
            val_parts.append(f"{', '.join(clamped_hw)} clamped at 155 C rating")

        ldo_rails[ldo["rail"]] = {
            "rail": ldo["rail"],
            "net": ldo["vout_net"],
            "source": ref,
            "mpn": nl.comps[ref]["mpn"],
            "topology": "ldo_fixed" if ldo["fixed_v"] is not None else "ldo_adj",
            "upstream": ldo["upstream"],
            "divider": divider_info,
            "uses_thermal_handover": uses_thermal,
            "placeholder": bool(uses_thermal and thermal_is_ph),
            "ripple_pp_v": 0.0,
            "cases": cases_out,
            "accuracy_headroom_met": acc_met,
            "validity_range": "; ".join(val_parts),
        }

        hr_uses_thermal = bool(uses_thermal or up_rail["uses_thermal_handover"])
        m_v = hw_hr["margin_v"]
        m_rel = 100.0 * m_v / hw_hr["req_vin_v"]
        hr_status = "Gap" if m_v < 0 else ("Marginal" if m_rel < 10.0 else "Meets")
        hr_needs_depth = hr_status in ("Gap", "Marginal")
        headroom_list.append({
            "id": f"{ref.lower()}_headroom",
            "ref": ref,
            "mpn": nl.comps[ref]["mpn"],
            "rail": ldo["rail"],
            "upstream": ldo["upstream"],
            "i_typ_a": ldo["i_typ_a"],
            "i_max_a": ldo["i_max_a"],
            "vdo_max_v": vdo_max,
            "vdo_curve_125c_v": vdo_curve_125c,
            "vdo_sheet": vdo_sheet,
            "vdo_page": vdo_page,
            "typ": hr_cases["typ"]["vin_min_v"],
            "worst": hw_hr["vin_min_v"],
            "limit": hw_hr["req_vin_v"],
            "limit_type": "min",
            "unit": "V",
            "margin": round(m_v, 6),
            "margin_mv": round(m_v * 1000.0, 1),
            "margin_rel_pct": round(m_rel, 2),
            "margin_curve_125c_mv": round(hw_hr["margin_curve_125c_v"] * 1000.0, 1) if hw_hr["margin_curve_125c_v"] is not None else None,
            "dropout_vout_v": hw_hr["dropout_vout_v"],
            "corner": f"local_worst ({ldo['upstream']} min, {ldo['rail']} max, Vdo max {vdo_max*1000:.0f} mV)",
            "validity_range": f"Rated-load max dropout ({vdo_max*1000:.0f} mV); {'VIN >= VOUT + 1 V met' if acc_met else 'VIN < VOUT + 1 V accuracy window'}",
            "status": hr_status,
            "needs_depth": hr_needs_depth,
            "finding": "P10" if hr_needs_depth else None,
            "uses_handover": ["thermal.local_temperature"] if hr_uses_thermal else [],
            "placeholder": bool(hr_uses_thermal and thermal_is_ph),
            "cases": hr_cases,
        })

    return ldo_rails, headroom_list
