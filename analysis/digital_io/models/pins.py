"""DIO-01: Every U30 (XC7A100T-1FTG256I) pin — bank, VCCO, I/O standard, far-end part & limit."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from analysis._shared.parts import digital_io_parts as P
from . import common as C

# Far-end IC electrical profiles (thresholds and abs max from verified datasheets)
def _far_end_profile(ref: str, pin: str, v_rail: dict[str, float]) -> dict[str, Any]:
    """Return electrical limits `{rail, vih_min_v, vil_max_v, voh_min_v, vol_max_v, abs_max_v, sheet, page}`."""
    if ref == "U8":
        # LTC2292: inputs (OE/SHDN) referenced to VDD (3.0 V), outputs (D0..11/OF) on OVDD (3.3 V)
        if pin in ("22", "23", "58", "59"):
            return {
                "direction": "fpga_to_part",
                "rail": "ADC_3V0",
                "vih_min_v": P.LTC2292_VIH_MIN_V,
                "vil_max_v": P.LTC2292_VIL_MAX_V,
                "abs_max_v": v_rail["min_v"] + P.LTC2292_DIN_ABS_OV_V,
                "abs_max_typ_v": v_rail["typ_v"] + P.LTC2292_DIN_ABS_OV_V,
                "abs_max_expr": "VDD + 0.3 V",
                "sheet": P.LTC2292,
                "page": 2,
                "thr_page": 4,
            }
        return {
            "direction": "part_to_fpga",
            "rail": "3V3D",
            "voh_min_v": P.LTC2292_VOH_MIN_3V_V,
            "vol_max_v": P.LTC2292_VOL_MAX_3V_V,
            "abs_max_v": v_rail["max_v"],
            "sheet": P.LTC2292,
            "page": 4,
            "thr_page": 4,
        }
    if ref == "U1":
        if pin == "17":  # MUXOUT
            return {
                "direction": "part_to_fpga",
                "rail": "3V3A",
                "voh_min_v": v_rail["min_v"] - P.ADF4158_VOH_DROP_V,
                "vol_max_v": P.ADF4158_VOL_MAX_V,
                "v_drive_max_v": v_rail["max_v"],
                "v_drive_rb_max_v": v_rail["rb_max_v"],
                "sheet": P.ADF4158,
                "page": 4,
                "thr_page": 4,
            }
        return {
            "direction": "fpga_to_part",
            "rail": "3V3A",
            "vih_min_v": P.ADF4158_VINH_MIN_V,
            "vil_max_v": P.ADF4158_VINL_MAX_V,
            "abs_max_v": v_rail["min_v"] + P.ADF4158_DIO_ABS_OV_V,
            "abs_max_rb_v": v_rail["rb_min_v"] + P.ADF4158_DIO_ABS_OV_V,
            "abs_max_expr": "VDD + 0.3 V",
            "sheet": P.ADF4158,
            "page": 7,
            "thr_page": 4,
        }
    if ref == "U29":
        return {
            "direction": "fpga_to_part",
            "rail": "5V",
            "vih_min_v": None,  # Not specified in ADL5802 datasheet
            "vil_max_v": None,
            "abs_max_v": P.ADL5802_ENBL_ABS_MAX_V,
            "abs_max_expr": "5.5 V",
            "sheet": P.ADL5802,
            "page": 5,
            "thr_page": 6,
        }
    if ref == "U14":
        if pin == "5":  # PA_EN
            return {
                "direction": "fpga_to_part",
                "rail": "5V",
                "vih_min_v": P.QPA9501_PAEN_VIH_MIN_V,
                "vil_max_v": P.QPA9501_PAEN_VIL_MAX_V,
                "abs_max_v": v_rail["min_v"],  # max = VCC1 (p.2)
                "abs_max_expr": "VCC1",
                "sheet": P.QPA9501,
                "page": 2,
                "thr_page": 2,
            }
        return {  # pin 10 DET -> U30 C7
            "direction": "part_to_fpga",
            "rail": "5V",
            "voh_min_v": None,
            "vol_max_v": None,
            "v_drive_max_v": P.QPA9501_DET_CURVE_MAX_V,
            "sheet": P.QPA9501,
            "page": 5,
            "thr_page": 5,
        }
    if ref == "U33":
        # FT2232H Channel A FIFO & Channel B JTAG
        return {
            "direction": "bidir",
            "rail": "3V3D",
            "vih_min_v": P.FT2232H_VIH_MIN_V,
            "vil_max_v": P.FT2232H_VIL_MAX_V,
            "voh_min_v": P.FT2232H_VOH_MIN_V,
            "vol_max_v": P.FT2232H_VOL_MAX_V,
            "abs_max_v": P.FT2232H_IO_ABS_MAX_V,
            "abs_max_expr": "5.8 V (5 V tolerant)",
            "sheet": P.FT2232H,
            "page": 47,
            "thr_page": 48,
        }
    if ref == "U40":
        return {
            "direction": "bidir",
            "rail": "3V3D",
            "vih_min_v": v_rail["max_v"] * P.W25Q128_VIH_RATIO,
            "vil_max_v": v_rail["min_v"] * P.W25Q128_VIL_RATIO,
            "voh_min_v": v_rail["min_v"] - P.W25Q128_VOH_DROP_V,
            "vol_max_v": P.W25Q128_VOL_MAX_V,
            "abs_max_v": v_rail["min_v"] + P.W25Q128_VIO_ABS_OV_V,
            "abs_max_expr": "VCC + 0.4 V",
            "sheet": P.W25Q128,
            "page": 61,
            "thr_page": 63,
        }
    if ref == "U6":
        return {
            "direction": "part_to_fpga",
            "rail": "3V3D",
            "voh_min_v": P.PL133_VOH_MIN_V,
            "vol_max_v": P.PL133_VOL_MAX_V,
            "v_drive_max_v": v_rail["max_v"],
            "sheet": P.PL133,
            "page": 3,
            "thr_page": 3,
        }
    return {
        "direction": "passive_or_conn",
        "rail": "3V3D",
        "vih_min_v": None,
        "vil_max_v": None,
        "abs_max_v": None,
        "sheet": P.DS181,
        "page": 9,
        "thr_page": 9,
    }


def _primary_far_end(targets: list[tuple[str, str, str]]) -> tuple[str, str, str]:
    """Pick the primary active IC/connector from traced far-end nodes."""
    if not targets:
        return ("", "", "")
    # Prefer ICs (excluding 1-pin solder pads U4, U35, U38, U41-44) and connectors/switches/LEDs
    solder_pads = {"U4", "U35", "U38", "U41", "U42", "U43", "U44"}
    for ref, pin, via in targets:
        if ref.startswith("U") and ref not in solder_pads:
            return (ref, pin, via)
    for ref, pin, via in targets:
        if ref.startswith(("CON", "J", "SW", "D")):
            return (ref, pin, via)
    return targets[0]


def evaluate(
    nl: Any,
    setpoints: dict[str, dict[str, Any]],
    pin_map: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate every single U30 pin (256 total) against package file, XDC, DS181, and far-end sheets."""
    pkg = C.load_package_file()
    xdc = C.parse_xdc()
    u30_netlist = nl.byref["U30"]

    pkg_missing = sorted(set(pkg) - set(u30_netlist))
    pkg_extra = sorted(set(u30_netlist) - set(pkg))

    vcco_3v3d = C.rail_voltage_bounds(setpoints, pin_map, "U30", "3V3D")
    part_rails = {
        ("U8", "ADC_3V0"): C.rail_voltage_bounds(setpoints, pin_map, "U8", "ADC_3V0"),
        ("U8", "3V3D"): C.rail_voltage_bounds(setpoints, pin_map, "U8", "3V3D"),
        ("U1", "3V3A"): C.rail_voltage_bounds(setpoints, pin_map, "U1", "3V3A"),
        ("U29", "5V"): C.rail_voltage_bounds(setpoints, pin_map, "U29", "5V"),
        ("U14", "5V"): C.rail_voltage_bounds(setpoints, pin_map, "U14", "5V"),
        ("U33", "3V3D"): C.rail_voltage_bounds(setpoints, pin_map, "U33", "3V3D"),
        ("U40", "3V3D"): C.rail_voltage_bounds(setpoints, pin_map, "U40", "3V3D"),
        ("U6", "3V3D"): C.rail_voltage_bounds(setpoints, pin_map, "U6", "3V3D"),
    }

    u30_voh_min = vcco_3v3d["min_v"] - P.U30_LVCMOS33_VOH_DROP_V
    u30_vol_max = P.U30_LVCMOS33_VOL_MAX_V
    u30_vin_rec_max = vcco_3v3d["min_v"] + P.U30_VIN_REC_OV_V
    u30_vin_abs_max = vcco_3v3d["min_v"] + P.U30_VIN_ABS_OV_V

    all_pins: list[dict[str, Any]] = []
    banks: dict[str, dict[str, Any]] = {}
    counts = {"total": 0, "power_gnd": 0, "unconnected": 0, "connected_signal": 0, "xdc_active": 0, "xdc_commented": 0}
    interface_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for pin in sorted(pkg, key=lambda p: (p[0], int(p[1:]))):
        info = pkg[pin]
        bank = info["bank"]
        pname = info["pin_name"]
        net = u30_netlist.get(pin, "")
        counts["total"] += 1

        if bank not in banks and bank != "NA":
            banks[bank] = {
                "bank": bank,
                "vcco_rail": "3V3D",
                "vcco_net": "/3V3D",
                "vcco_typ_v": vcco_3v3d["typ_v"],
                "vcco_min_v": vcco_3v3d["min_v"],
                "vcco_max_v": vcco_3v3d["max_v"],
                "total_pins": 0,
                "connected_signals": 0,
                "unconnected": 0,
            }
        if bank in banks:
            banks[bank]["total_pins"] += 1

        is_power = pname in ("GND", "VCCINT", "VCCAUX", "VCCBRAM", "VCCADC_0", "GNDADC_0", "NC") or pname.startswith("VCCO_")
        is_unconn = net.startswith("unconnected-")

        xdc_entry = xdc.get(pin)
        if xdc_entry:
            if xdc_entry["commented"]:
                counts["xdc_commented"] += 1
            else:
                counts["xdc_active"] += 1

        if is_power:
            counts["power_gnd"] += 1
            all_pins.append({
                "pin": pin,
                "pin_name": pname,
                "bank": bank,
                "category": "power_gnd",
                "vcco_rail": "3V3D" if bank != "NA" else "NA",
                "net": net,
                "iostandard": None,
                "xdc_source": None,
                "far_end_ref": None,
                "far_end_pin": None,
                "status": "Information",
            })
            continue

        if is_unconn:
            counts["unconnected"] += 1
            if bank in banks:
                banks[bank]["unconnected"] += 1
            all_pins.append({
                "pin": pin,
                "pin_name": pname,
                "bank": bank,
                "category": "unconnected",
                "vcco_rail": "3V3D" if bank != "NA" else "NA",
                "net": net,
                "iostandard": None,
                "xdc_source": None,
                "far_end_ref": None,
                "far_end_pin": None,
                "status": "Information",
            })
            continue

        counts["connected_signal"] += 1
        if bank in banks:
            banks[bank]["connected_signals"] += 1

        targets = C.trace_far_end(nl, net)
        far_ref, far_pin, via = _primary_far_end(targets)
        rail_key = "ADC_3V0" if (far_ref == "U8" and far_pin in ("22", "23", "58", "59")) else (
            "3V3A" if far_ref == "U1" else ("5V" if far_ref in ("U29", "U14") else "3V3D")
        )
        far_v = part_rails.get((far_ref, rail_key), vcco_3v3d)
        prof = _far_end_profile(far_ref, far_pin, far_v)

        # Compute worst-case voltage margin (mV) for this pin
        margin_mv: float | None = None
        finding = ""
        status = "Meets"
        note = ""

        if prof["direction"] == "fpga_to_part":
            abs_m = (prof["abs_max_v"] - vcco_3v3d["max_v"]) * 1000.0
            vih_m = (u30_voh_min - prof["vih_min_v"]) * 1000.0 if prof.get("vih_min_v") is not None else 9999.0
            vil_m = (prof["vil_max_v"] - u30_vol_max) * 1000.0 if prof.get("vil_max_v") is not None else 9999.0
            margin_mv = min(abs_m, vih_m, vil_m)
            if abs_m < 0.0:
                status = "Gap"
                finding = "IO1" if far_ref == "U8" else ""
                note = f"VCCO max {vcco_3v3d['max_v']:.3f} V > {far_ref} abs max {prof['abs_max_v']:.3f} V ({prof['abs_max_expr']})"
        elif prof["direction"] == "part_to_fpga":
            drive_max = prof.get("v_drive_max_v", far_v["max_v"])
            rec_m = (u30_vin_rec_max - drive_max) * 1000.0
            vih_m = (prof["voh_min_v"] - P.U30_LVCMOS33_VIH_MIN_V) * 1000.0 if prof.get("voh_min_v") is not None else 9999.0
            vil_m = (P.U30_LVCMOS33_VIL_MAX_V - prof["vol_max_v"]) * 1000.0 if prof.get("vol_max_v") is not None else 9999.0
            margin_mv = min(rec_m, vih_m, vil_m)
            if rec_m < 0.0:
                status = "Gap"
                finding = "IO2" if far_ref == "U1" else ""
                note = f"{far_ref} V_max {drive_max:.3f} V > U30 rec VIN max {u30_vin_rec_max:.3f} V (within abs max {u30_vin_abs_max:.3f} V)"
        elif prof["direction"] == "bidir":
            abs_m = (prof["abs_max_v"] - vcco_3v3d["max_v"]) * 1000.0
            rec_in_m = (u30_vin_rec_max - far_v["max_v"]) * 1000.0
            vih_to_part = (u30_voh_min - prof["vih_min_v"]) * 1000.0
            vil_to_part = (prof["vil_max_v"] - u30_vol_max) * 1000.0
            vih_to_fpga = (prof["voh_min_v"] - P.U30_LVCMOS33_VIH_MIN_V) * 1000.0
            vil_to_fpga = (P.U30_LVCMOS33_VIL_MAX_V - prof["vol_max_v"]) * 1000.0
            margin_mv = min(abs_m, rec_in_m, vih_to_part, vil_to_part, vih_to_fpga, vil_to_fpga)

        row = {
            "pin": pin,
            "pin_name": pname,
            "bank": bank,
            "category": "signal",
            "vcco_rail": "3V3D",
            "vcco_typ_v": vcco_3v3d["typ_v"],
            "vcco_min_v": vcco_3v3d["min_v"],
            "vcco_max_v": vcco_3v3d["max_v"],
            "net": net,
            "iostandard": xdc_entry["iostandard"] if (xdc_entry and not xdc_entry["commented"]) else (
                f"{xdc_entry['iostandard']} (commented)" if xdc_entry else ("Bank0/dedicated" if bank == "0" else "unconstrained")
            ),
            "xdc_port": xdc_entry["port"] if xdc_entry else None,
            "xdc_source": xdc_entry["source"] if xdc_entry else None,
            "far_end_ref": far_ref or net,
            "far_end_pin": far_pin,
            "via": via,
            "far_end_rail": prof["rail"],
            "far_end_abs_max_v": prof.get("abs_max_v"),
            "margin_mv": round(margin_mv, 1) if margin_mv is not None else None,
            "status": status,
            "finding": finding,
            "note": note,
        }
        all_pins.append(row)
        grp_key = far_ref if far_ref in ("U8", "U1", "U29", "U14", "U33", "U40", "U6", "CON1", "J2") else "config_ui"
        interface_groups[grp_key].append(row)

    # Summarize each far-end interface for DIO-01 coverage rows
    interface_summary: dict[str, dict[str, Any]] = {}
    for key, rows in sorted(interface_groups.items()):
        margins = [r["margin_mv"] for r in rows if r["margin_mv"] is not None]
        worst_m = min(margins) if margins else 0.0
        findings = sorted({r["finding"] for r in rows if r["finding"]})
        worst_status = "Gap" if any(r["status"] == "Gap" for r in rows) else "Meets"
        interface_summary[key] = {
            "interface": key,
            "pin_count": len(rows),
            "banks": sorted({r["bank"] for r in rows}),
            "worst_margin_mv": round(worst_m, 1),
            "status": worst_status,
            "finding": findings[0] if findings else "",
            "pins": [r["pin"] for r in rows],
        }

    return {
        "package_match": len(pkg_missing) == 0 and len(pkg_extra) == 0,
        "package_missing": pkg_missing,
        "package_extra": pkg_extra,
        "counts": counts,
        "banks": banks,
        "u30_lvcmos33": {
            "vcco_typ_v": vcco_3v3d["typ_v"],
            "vcco_min_v": vcco_3v3d["min_v"],
            "vcco_max_v": vcco_3v3d["max_v"],
            "voh_min_v": round(u30_voh_min, 4),
            "vol_max_v": u30_vol_max,
            "vih_min_v": P.U30_LVCMOS33_VIH_MIN_V,
            "vil_max_v": P.U30_LVCMOS33_VIL_MAX_V,
            "vin_rec_max_v": round(u30_vin_rec_max, 4),
            "vin_abs_max_v": round(u30_vin_abs_max, 4),
        },
        "all_pins": all_pins,
        "interfaces": interface_summary,
    }
