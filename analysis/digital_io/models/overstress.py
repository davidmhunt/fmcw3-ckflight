"""DIO-03: Overstress in steady state and during configuration (PUDC_B = GND, P30, IO1, IO2)."""
from __future__ import annotations

from typing import Any

from analysis._shared.parts import digital_io_parts as P
from . import common as C


def evaluate(
    nl: Any,
    setpoints: dict[str, dict[str, Any]],
    pin_map: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    """Screen steady-state and configuration-time overstress + early-enable state (PUDC_B = GND)."""
    vcco = C.rail_voltage_bounds(setpoints, pin_map, "U30", "3V3D")
    u8_vdd = C.rail_voltage_bounds(setpoints, pin_map, "U8", "ADC_3V0")
    u1_vdd = C.rail_voltage_bounds(setpoints, pin_map, "U1", "3V3A")
    u14_vcc = C.rail_voltage_bounds(setpoints, pin_map, "U14", "5V")

    # Verify PUDC_B strapping from live netlist (U30.L15 -> R70 0 ohm to GND; R69 DNP to /3V3D)
    r69_val = nl.value("R69")
    r70_val = nl.value("R70")
    r70_ohm = nl.r("R70")
    pudc_b_low = (r69_val.upper() == "DNP") and (r70_ohm <= P.U30_PUDCB_R_MAX_OHM) and (nl.net("R70", "2") == "GND")

    # 1. U8 (LTC2292) digital inputs driven by U30 on /3V3D (ADC_OE1/2, ADC_SHDN1/2)
    # Abs Max = VDD + 0.3 V (ltc2293-2292-2291.pdf p.2)
    u8_abs_max_typ = u8_vdd["typ_v"] + P.LTC2292_DIN_ABS_OV_V
    u8_abs_max_min = u8_vdd["min_v"] + P.LTC2292_DIN_ABS_OV_V
    u8_margin_typ_mv = (u8_abs_max_typ - vcco["typ_v"]) * 1000.0
    u8_margin_worst_mv = (u8_abs_max_min - vcco["max_v"]) * 1000.0

    # 2. U1 (ADF4158) digital inputs driven by U30 (CE, LE, DATA, CLK, TXDATA)
    # Abs Max = VDD + 0.3 V (adf4158.pdf p.7)
    u1_in_abs_min_amb = u1_vdd["min_v"] + P.ADF4158_DIO_ABS_OV_V
    u1_in_abs_min_rb = u1_vdd["rb_min_v"] + P.ADF4158_DIO_ABS_OV_V
    u1_in_margin_amb_mv = (u1_in_abs_min_amb - vcco["max_v"]) * 1000.0
    u1_in_margin_rb_mv = (u1_in_abs_min_rb - vcco["max_v"]) * 1000.0

    # 3. U1 (ADF4158) MUXOUT -> U30.K3 (Bank 35)
    # U30 HR I/O rec VIN max = VCCO + 0.20 V (DS181 p.2), abs max = VCCO + 0.55 V (DS181 p.1)
    u30_rec_max = vcco["min_v"] + P.U30_VIN_REC_OV_V
    u30_abs_max = vcco["min_v"] + P.U30_VIN_ABS_OV_V
    u1_mux_rec_margin_amb_mv = (u30_rec_max - u1_vdd["max_v"]) * 1000.0
    u1_mux_rec_margin_rb_mv = (u30_rec_max - u1_vdd["rb_max_v"]) * 1000.0
    u1_mux_abs_margin_rb_mv = (u30_abs_max - u1_vdd["rb_max_v"]) * 1000.0

    # 4. U14 DET (pin 10) -> R18 (0 ohm) -> U30.C7 (Bank 35). The fitted part is QPA9501TR13 (parts/final_parts.csv:72; the schematic
    # value field still says TQP5525). QPA9501 p.2 gives DET 0.25/0.35/0.40 V at No RF and 0.68 V typ at 22 dBm with NO maximum; the
    # Vdet-vs-Pout plot (p.5) reaches about 1.0 V. That curve value is the worst case used here (typical, not a guaranteed maximum).
    det_max_v = P.QPA9501_DET_CURVE_MAX_V
    det_rec_margin_mv = (u30_rec_max - det_max_v) * 1000.0

    # 5. Configuration-time pull-up state with PUDC_B = GND (P30)
    # PA_EN (U30.T2 -> U14.5) has R300 = 1 kOhm pull-down to GND (+ D5 + R301 1 kOhm, non-conducting below VF~1.8 V)
    r300_ohm = nl.r("R300")
    v_pa_en_cfg_typ = (0.5 * (P.U30_IRPU_3V3_MIN_A + P.U30_IRPU_3V3_MAX_A)) * r300_ohm
    v_pa_en_cfg_max = P.U30_IRPU_3V3_MAX_A * r300_ohm  # 330 uA * 1 kOhm = 0.33 V
    pa_en_cfg_margin_mv = (P.QPA9501_PAEN_VIL_MAX_V - v_pa_en_cfg_max) * 1000.0  # +120 mV

    # /MIX_ENBL (U30.J4 -> U29.7): ADL5802 ENBL is ACTIVE-LOW (adl5802.pdf p.6, p.24).
    # With PUDC_B = GND, pull-up drives ENBL HIGH -> bias DISABLED (LO section still draws 170 mA typ).
    mix_enbl_abs_margin_mv = (P.ADL5802_ENBL_ABS_MAX_V - vcco["max_v"]) * 1000.0

    # /ADF_CE (U30.R3 -> U1.13): ADF4158 CE is ACTIVE-HIGH (adf4158.pdf p.8).
    # No pull-down resistor -> pulled HIGH to VCCO during config -> U1 enabled early (23..32 mA, uninitialized regs).
    adf_ce_has_pulldown = any(r.startswith("R") for r, _ in nl.nets.get("/ADF_CE", []))
    mix_enbl_has_pulldown = any(r.startswith("R") for r, _ in nl.nets.get("/MIX_ENBL", []))

    # U33 BCBUS7 (VBUS sense divider R82 4.7k / R83 10k from USB_5V up to 5.25 V)
    r82_ohm = nl.r("R82")
    r83_ohm = nl.r("R83")
    v_vbus_sense_typ = 5.0 * r83_ohm / (r82_ohm + r83_ohm)
    v_vbus_sense_max = 5.25 * r83_ohm / (r82_ohm + r83_ohm)
    v_vbus_sense_margin_mv = (P.FT2232H_IO_ABS_MAX_V - v_vbus_sense_max) * 1000.0

    config_enables = [
        {
            "signal": "/PA_EN",
            "u30_pin": "T2",
            "far_end": "U14.5 (QPA9501)",
            "active_polarity": "Active HIGH (VIH >= 1.8 V, VIL <= 0.45 V)",
            "external_resistor": f"R300 = {r300_ohm:.0f} ohm to GND",
            "config_voltage_v": round(v_pa_en_cfg_max, 3),
            "config_state": "OFF (safely LOW)",
            "early_enable": False,
            "margin_mv": round(pa_en_cfg_margin_mv, 1),
            "status": "Meets",
            "finding": "",
        },
        {
            "signal": "/MIX_ENBL",
            "u30_pin": "J4",
            "far_end": "U29.7 (ADL5802)",
            "active_polarity": "Active LOW (adl5802.pdf p.6, p.24; top_module.vhd:393 drives '0')",
            "external_resistor": "none" if not mix_enbl_has_pulldown else "present",
            "config_voltage_v": round(vcco["max_v"], 3),
            "config_state": "Bias DISABLED (pulled HIGH; LO stage still draws 170 mA typ)",
            "early_enable": False,
            "margin_mv": round(mix_enbl_abs_margin_mv, 1),
            "status": "Meets",
            "finding": "P30",
        },
        {
            "signal": "/ADF_CE",
            "u30_pin": "R3",
            "far_end": "U1.13 (ADF4158)",
            "active_polarity": "Active HIGH (adf4158.pdf p.8; VIH >= 1.4 V)",
            "external_resistor": "none" if not adf_ce_has_pulldown else "present",
            "config_voltage_v": round(vcco["max_v"], 3),
            "config_state": "ENABLED early (23..32 mA, registers uninitialized until SPI init)",
            "early_enable": True,
            "margin_mv": round((P.ADF4158_VINL_MAX_V - vcco["max_v"]) * 1000.0, 1),
            "status": "Gap",
            "finding": "P30",
        },
        {
            "signal": "ADC_OE1/2, ADC_SHDN1/2",
            "u30_pin": "B2, P1, B1, N2",
            "far_end": "U8.58, 23, 59, 22 (LTC2292)",
            "active_polarity": "OE active LOW, SHDN active HIGH (ltc2293-2292-2291.pdf p.12)",
            "external_resistor": "none",
            "config_voltage_v": round(vcco["max_v"], 3),
            "config_state": "Outputs Hi-Z & ADC in shutdown (functionally safe, but VCCO > VDD+0.3 V)",
            "steady_state_as_built": "driven to static 00 (0 V) by control.vhd:121-122,193-194; exposure only while unconfigured or if firmware drives them high",
            "early_enable": False,
            "margin_mv": round(u8_margin_worst_mv, 1),
            "status": "Gap",
            "finding": "IO1",
        },
    ]

    return {
        "pudc_b": {
            "u30_pin": "L15",
            "r69_value": r69_val,
            "r70_value": r70_val,
            "r70_ohm": r70_ohm,
            "tied_low": pudc_b_low,
            "pullups_enabled_during_config": pudc_b_low,
            "irpu_min_ua": P.U30_IRPU_3V3_MIN_A * 1e6,
            "irpu_max_ua": P.U30_IRPU_3V3_MAX_A * 1e6,
        },
        "u8_din_overstress": {
            "v_drive_typ_v": vcco["typ_v"],
            "v_drive_max_v": vcco["max_v"],
            "abs_max_typ_v": round(u8_abs_max_typ, 4),
            "abs_max_min_v": round(u8_abs_max_min, 4),
            "margin_typ_mv": round(u8_margin_typ_mv, 1),
            "margin_worst_mv": round(u8_margin_worst_mv, 1),
            "status": "Gap",
            "finding": "IO1",
        },
        "u1_in_overstress": {
            "v_drive_max_v": vcco["max_v"],
            "abs_max_min_amb_v": round(u1_in_abs_min_amb, 4),
            "abs_max_min_rb_v": round(u1_in_abs_min_rb, 4),
            "margin_amb_mv": round(u1_in_margin_amb_mv, 1),
            "margin_rb_mv": round(u1_in_margin_rb_mv, 1),
            "status": "Meets",
        },
        "u1_muxout_to_u30": {
            "v_drive_typ_v": u1_vdd["typ_v"],
            "v_drive_max_amb_v": u1_vdd["max_v"],
            "v_drive_max_rb_v": u1_vdd["rb_max_v"],
            "u30_rec_max_v": round(u30_rec_max, 4),
            "u30_abs_max_v": round(u30_abs_max, 4),
            "rec_margin_amb_mv": round(u1_mux_rec_margin_amb_mv, 1),
            "rec_margin_rb_mv": round(u1_mux_rec_margin_rb_mv, 1),
            "abs_margin_rb_mv": round(u1_mux_abs_margin_rb_mv, 1),
            "status": "Gap",
            "finding": "IO2",
        },
        "u14_det_to_u30": {
            "v_det_worst_v": det_max_v,
            "u30_rec_max_v": round(u30_rec_max, 4),
            "margin_mv": round(det_rec_margin_mv, 1),
            "status": "Meets",
        },
        "pa_en_config": {
            "r300_ohm": r300_ohm,
            "v_cfg_typ_v": round(v_pa_en_cfg_typ, 4),
            "v_cfg_max_v": round(v_pa_en_cfg_max, 4),
            "vil_max_v": P.QPA9501_PAEN_VIL_MAX_V,
            "margin_mv": round(pa_en_cfg_margin_mv, 1),
            "status": "Meets",
        },
        "u33_vbus_sense": {
            "r82_ohm": r82_ohm,
            "r83_ohm": r83_ohm,
            "v_typ_v": round(v_vbus_sense_typ, 3),
            "v_max_v": round(v_vbus_sense_max, 3),
            "abs_max_v": P.FT2232H_IO_ABS_MAX_V,
            "margin_mv": round(v_vbus_sense_margin_mv, 1),
            "status": "Meets",
        },
        "config_enables": config_enables,
    }
