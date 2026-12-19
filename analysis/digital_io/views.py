"""Presentation tables, Rule 9 rows, and hand-over publisher for `analysis/digital_io/`."""
from __future__ import annotations

from typing import Any

from analysis._shared.parts import digital_io_parts as P
from analysis.digital_io.models.common import HEADLINE_CASE


def build_rule9_rows(
    pin_data: dict[str, Any],
    adc_data: dict[str, Any],
    ov_data: dict[str, Any],
    boot_data: dict[str, Any],
    tp_data: dict[str, Any],
    prot_data: dict[str, Any],
    dec_data: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build every Rule 9 row keyed by `coverage.yaml` row ID (all numeric limits non-zero)."""
    rows: dict[str, dict[str, Any]] = {}

    def _add(
        rid: str,
        *,
        typ: float,
        worst: float | None = None,
        limit_val: float | None = None,
        margin: float | None = None,
        rel_pct: float | None = None,
        status: str = "Meets",
        finding: str = "",
        corner: str = HEADLINE_CASE,
        note: str = "",
    ) -> None:
        needs_depth = status in ("Gap", "Marginal", "Unmodeled")
        rows[rid] = {
            "id": rid,
            "typ": typ,
            "worst": typ if worst is None else worst,
            "limit": limit_val,
            "margin": margin,
            "margin_rel_pct": rel_pct,
            "status": status,
            "needs_depth": needs_depth,
            "finding": finding if needs_depth else "",
            "corner": corner,
            "note": note,
        }

    u30_dc = pin_data["u30_lvcmos33"]
    vcco_typ = u30_dc["vcco_typ_v"]
    vcco_max = u30_dc["vcco_max_v"]
    voh_min = u30_dc["voh_min_v"]

    # --- DIO-01: Every U30 pin (package match, unconnected count, and per-interface physical voltage checks) ---
    cnt = pin_data["counts"]
    _add(
        "dio01_pkg_match",
        typ=float(cnt["total"]),
        status="Information",
        note=f"{cnt['total']}/256 pins match xc7a100tftg256pkg.txt ({cnt['connected_signal']} signals, {cnt['power_gnd']} power/GND, {cnt['unconnected']} unconnected).",
    )
    _add(
        "dio01_unconnected",
        typ=float(cnt["unconnected"]),
        status="Information",
        note="Unconnected U30 pins counted, not judged (brd-09 step 2).",
    )
    # Per-interface physical voltage checks (actual V vs non-zero limit V)
    u8o = ov_data["u8_din_overstress"]
    _add(
        "dio01_u8",
        typ=u8o["v_drive_typ_v"],
        worst=u8o["v_drive_max_v"],
        limit_val=u8o["abs_max_min_v"],
        margin=round(u8o["abs_max_min_v"] - u8o["v_drive_max_v"], 4),
        rel_pct=round(100.0 * (u8o["abs_max_min_v"] - u8o["v_drive_max_v"]) / u8o["abs_max_min_v"], 1),
        status="Gap",
        finding="IO1",
        note="U8 LTC2292 (18 pins, Banks 34/35): OE/SHDN driven at 3.366 V vs VDD+0.3 V = 3.240 V abs max.",
    )
    u1m = ov_data["u1_muxout_to_u30"]
    _add(
        "dio01_u1",
        typ=u1m["v_drive_typ_v"],
        worst=u1m["v_drive_max_amb_v"],
        limit_val=u1m["u30_rec_max_v"],
        margin=round(u1m["u30_rec_max_v"] - u1m["v_drive_max_amb_v"], 4),
        rel_pct=round(100.0 * (u1m["u30_rec_max_v"] - u1m["v_drive_max_amb_v"]) / u1m["u30_rec_max_v"], 1),
        status="Gap",
        finding="IO2",
        note="U1 ADF4158 (6 pins, Banks 34/35): MUXOUT (3V3A max 3.487 V) exceeds U30 rec VIN max 3.434 V.",
    )
    _add(
        "dio01_u33",
        typ=vcco_typ,
        worst=vcco_max,
        limit_val=P.FT2232H_IO_ABS_MAX_V,
        margin=round(P.FT2232H_IO_ABS_MAX_V - vcco_max, 4),
        rel_pct=round(100.0 * (P.FT2232H_IO_ABS_MAX_V - vcco_max) / P.FT2232H_IO_ABS_MAX_V, 1),
        status="Meets",
        note="U33 FT2232H (20 pins, Banks 0/15): 5 V tolerant CBUS/DBUS abs max 5.80 V; thresholds VOH>=2.4 V / VIH>=2.0 V.",
    )
    w25_vih_max = round(vcco_max * P.W25Q128_VIH_RATIO, 4)  # 0.7 * 3.366 = 2.3562 V
    _add(
        "dio01_u40",
        typ=round(vcco_typ - P.U30_LVCMOS33_VOH_DROP_V, 4),
        worst=voh_min,
        limit_val=w25_vih_max,
        margin=round(voh_min - w25_vih_max, 4),
        rel_pct=round(100.0 * (voh_min - w25_vih_max) / w25_vih_max, 1),
        status="Meets",
        note="U40 W25Q128JVPIQ (4 SPI pins, Banks 0/14): U30 VOH min 2.834 V vs W25Q128JV VIH min 0.7xVCC = 2.356 V.",
    )
    _add(
        "dio01_u14",
        typ=round(vcco_typ - P.U30_LVCMOS33_VOH_DROP_V, 4),
        worst=voh_min,
        limit_val=P.QPA9501_PAEN_VIH_MIN_V,
        margin=round(voh_min - P.QPA9501_PAEN_VIH_MIN_V, 4),
        rel_pct=round(100.0 * (voh_min - P.QPA9501_PAEN_VIH_MIN_V) / P.QPA9501_PAEN_VIH_MIN_V, 1),
        status="Meets",
        note="U14 QPA9501 (2 pins, Banks 34/35): U30 VOH min 2.834 V vs PA_EN VIH min 1.80 V; DET <= about 1.0 V (QPA9501 p.5 curve; no maximum given).",
    )
    _add(
        "dio01_u29",
        typ=vcco_typ,
        worst=vcco_max,
        limit_val=P.ADL5802_ENBL_ABS_MAX_V,
        margin=round(P.ADL5802_ENBL_ABS_MAX_V - vcco_max, 4),
        rel_pct=round(100.0 * (P.ADL5802_ENBL_ABS_MAX_V - vcco_max) / P.ADL5802_ENBL_ABS_MAX_V, 1),
        status="Meets",
        note="U29 ADL5802 (1 pin, Bank 35 J4): ENBL abs max 5.50 V vs VCCO max 3.366 V (active-LOW).",
    )
    _add(
        "dio01_u6",
        typ=P.PL133_VOH_MIN_V,
        worst=P.PL133_VOH_MIN_V,
        limit_val=P.U30_LVCMOS33_VIH_MIN_V,
        margin=round(P.PL133_VOH_MIN_V - P.U30_LVCMOS33_VIH_MIN_V, 4),
        rel_pct=round(100.0 * (P.PL133_VOH_MIN_V - P.U30_LVCMOS33_VIH_MIN_V) / P.U30_LVCMOS33_VIH_MIN_V, 1),
        status="Meets",
        note="U6 PL133-37 -> R13 33 ohm -> U30.N11 (Bank 14): VOH min 2.40 V vs LVCMOS33 VIH min 2.00 V.",
    )

    # --- DIO-02: ADC bus levels, setup/hold timing, channel order ---
    lv = adc_data["levels"]
    tm = adc_data["timing"]
    ch = adc_data["channel_order"]
    CIT_ASSUME = ("Extract: LVCMOS33 on adc_data at spec/firmware/digital_io/pinout.xdc:18-29, 40 MHz clock at pinout.xdc:2, edge assignment at adc.vhd:55-64. " "Named assumption: DS181 Table 45 is for an input flip-flop in the IOB with an MMCM. adc.vhd:53-66 latches adc_data into separate rising- and falling-edge registers with no IDDR, no IOB property and no set_input_delay in pinout.xdc, so the falling-edge register (data_b_buffer, U8 Ch A = RX2) is captured in fabric, which Table 45 does not cover and Vivado does not time; the rising-edge register (data_a_buffer, Ch B = RX1) is in the IOB only if Vivado packs it. The clk_wiz_0 phase and compensation mode are not in the extract. The verdict rests on the IOB numbers; no fabric-path number is sourced.")
    _add(
        "dio02_voh",
        typ=lv["voh_min_v"],
        worst=lv["voh_min_v"],
        limit_val=lv["vih_min_v"],
        margin=round(lv["voh_min_v"] - lv["vih_min_v"], 4),
        rel_pct=round(100.0 * (lv["voh_min_v"] - lv["vih_min_v"]) / lv["vih_min_v"], 1),
        status="Meets",
        note="LTC2292 VOH min 2.70 V (OVDD=3 V) vs U30 LVCMOS33 VIH min 2.00 V (+35.0% margin). Extract: LVCMOS33 on adc_data at spec/firmware/digital_io/pinout.xdc:18-29, 40 MHz clock at pinout.xdc:2, edge assignment at adc.vhd:55-64.",
    )
    _add(
        "dio02_vol",
        typ=lv["vol_max_v"],
        worst=lv["vol_max_v"],
        limit_val=lv["vil_max_v"],
        margin=round(lv["vil_max_v"] - lv["vol_max_v"], 4),
        rel_pct=round(100.0 * (lv["vil_max_v"] - lv["vol_max_v"]) / lv["vil_max_v"], 1),
        status="Meets",
        note="LTC2292 VOL max 0.40 V vs U30 LVCMOS33 VIL max 0.80 V (+50.0% margin). Extract: LVCMOS33 on adc_data at spec/firmware/digital_io/pinout.xdc:18-29, 40 MHz clock at pinout.xdc:2, edge assignment at adc.vhd:55-64.",
    )
    # Setup: required arrival time t_req = t_D + TPSMMCMCC + skew vs half-period 12.50 ns
    adj = tm["t_lvcmos33_adj_ns"]
    t_setup_typ = round(tm["t_d_typ_ns"] + tm["t_su_mmcm_ns"] + adj, 3)
    t_setup_worst = round(tm["t_d_max_ns"] + tm["t_su_mmcm_ns"] + adj + tm["t_pkg_skew_ns"] + tm["t_clk_skew_assumption_ns"] + tm["t_trace_delta_ns"] + tm["t_data_flight_ns"], 3)
    _add(
        "dio02_setup",
        typ=t_setup_typ,
        worst=t_setup_worst,
        limit_val=adc_data["half_period_ns"],
        margin=tm["setup_worst_ns"],
        rel_pct=tm["setup_rel_pct"],
        status=tm["status"],
        note=(f"40 MHz DDR arrival {t_setup_worst:.2f} ns (tD_max {tm['t_d_max_ns']} + TPSMMCMCC {tm['t_su_mmcm_ns']} + LVCMOS33 input "
              f"adder {adj:.2f} + skew {tm['t_pkg_skew_ns'] + tm['t_clk_skew_assumption_ns']:.2f} + traces {tm['t_trace_delta_ns'] + tm['t_data_flight_ns']:.2f}) vs T/2 = {adc_data['half_period_ns']:.2f} ns "
              f"(+{tm['setup_worst_ns']:.2f} ns / +{tm['setup_rel_pct']:.1f}%). Skew terms: PL133-37 output skew {tm['t_pl133_skew_ns']:.2f} ns "
              f"(pl133-37 p.3, 250 ps max with all outputs equally loaded; here CLK2 drives three U8 inputs and CLK0 one U30 pin) plus clock-path trace delta "
              f"{tm['t_trace_delta_ns']:.3f} ns ({tm['clk_path_delta_mm']:.1f} mm longer ADC clock path: {tm['adc_clk_path_mm']:.1f} vs {tm['fpga_clk_path_mm']:.1f} mm, "
              f"{tm['trace_ps_per_mm']:.1f} ps/mm; the ADC clock is later, so it costs setup) plus data flight time U8 to U30 "
              f"{tm['t_data_flight_ns']:.3f} ns (longest of /fpga/D0..D11, {tm['data_net_max_mm']:.1f} mm; shortest {tm['data_net_min_mm']:.1f} mm; no hold credit taken for it, which is conservative). " + CIT_ASSUME),
    )
    # Hold: available t_D_min = 1.40 ns vs required TIOCKD + skew = 0.70 ns
    t_hold_req = round(tm["t_h_iob_ns"] + tm["t_pkg_skew_ns"] + tm["t_clk_skew_assumption_ns"], 3)
    _add(
        "dio02_hold",
        typ=tm["t_d_typ_ns"],
        worst=round(tm["t_d_min_ns"] + tm["t_trace_credit_ns"], 3),
        limit_val=t_hold_req,
        margin=tm["hold_iob_worst_ns"],
        rel_pct=round(100.0 * (tm["t_d_min_ns"] + tm["t_trace_credit_ns"] - t_hold_req) / t_hold_req, 1),
        status=tm["status"],
        note=(f"40 MHz DDR hold tD_min 1.40 ns plus trace credit {tm['t_trace_credit_ns']:.3f} ns ({tm['clk_path_delta_mm']:.1f} mm longer ADC clock path at {tm['trace_ps_per_mm_min']} ps/mm; ADC clock later than FPGA clock) vs TIOCKD 0.33 + TPKGSKEW 0.12 + "
              f"PL133-37 skew 0.25 (pl133-37 p.3) = 0.70 ns (+{tm['hold_iob_worst_ns']:.2f} ns; MMCM hold +{tm['hold_mmcm_worst_ns']:.2f} ns). " + CIT_ASSUME),
    )
    _add(
        "dio02_channel_order",
        typ=0.0,
        worst=0.0,
        limit_val=1.0,
        margin=-1.0,
        rel_pct=-100.0,
        status=ch["status"],
        finding=ch["finding"],
        note="Netlist wires RX2->AINA, RX1->AINB; adc.vhd:99-100 swaps A/B so USB high-16b = RX2, low-16b = RX1 (comments inverted).",
    )

    # --- DIO-03: Overstress steady-state & configuration (PUDC_B = GND, P30) ---
    _add(
        "dio03_u8_din_abs",
        typ=u8o["v_drive_typ_v"],
        worst=u8o["v_drive_max_v"],
        limit_val=u8o["abs_max_min_v"],
        margin=round(u8o["margin_worst_mv"] / 1000.0, 4),
        rel_pct=round(u8o["margin_worst_mv"] / (u8o["abs_max_min_v"] * 10.0), 1),
        status=u8o["status"],
        finding=u8o["finding"],
        note="U30 3V3D drives U8 OE/SHDN (VDD=3.0 V); exceeds VDD+0.3 V abs max by 126 mV at worst corner (0 mV at typ).",
    )
    _add(
        "dio03_u1_muxout",
        typ=u1m["v_drive_typ_v"],
        worst=u1m["v_drive_max_amb_v"],
        limit_val=u1m["u30_rec_max_v"],
        margin=round(u1m["rec_margin_amb_mv"] / 1000.0, 4),
        rel_pct=round(u1m["rec_margin_amb_mv"] / (u1m["u30_rec_max_v"] * 10.0), 1),
        status=u1m["status"],
        finding=u1m["finding"],
        note="U1 MUXOUT (3V3A max 3.487 V amb / 3.538 V rb) exceeds U30 rec VIN max 3.434 V (within abs max 3.784 V).",
    )
    u1i = ov_data["u1_in_overstress"]
    u1i_rel = round(100.0 * u1i["margin_amb_mv"] / (u1i["abs_max_min_amb_v"] * 1000.0), 1)
    _add(
        "dio03_u1_in_abs",
        typ=vcco_typ,
        worst=u1i["v_drive_max_v"],
        limit_val=u1i["abs_max_min_amb_v"],
        margin=round(u1i["margin_amb_mv"] / 1000.0, 4),
        rel_pct=u1i_rel,
        status="Marginal",
        finding="IO2",
        note="U30 3V3D max 3.366 V vs U1 digital input abs max VDD+0.3 V = 3.486 V amb (3.4% margin < 10%; 3.440 V rb).",
    )
    pa = ov_data["pa_en_config"]
    _add(
        "dio03_pa_en_cfg",
        typ=pa["v_cfg_typ_v"],
        worst=pa["v_cfg_max_v"],
        limit_val=pa["vil_max_v"],
        margin=round(pa["margin_mv"] / 1000.0, 4),
        rel_pct=round(100.0 * (pa["vil_max_v"] - pa["v_cfg_max_v"]) / pa["vil_max_v"], 1),
        status=pa["status"],
        note="PUDC_B=GND pull-up max 330 uA x R300 1 kOhm = 0.33 V < QPA9501 VIL max 0.45 V (PA stays OFF). The 0.21 V in the typ column is the midpoint of 90-330 uA x 1 kOhm, not a typical value: DS181 p.3 gives none.",
    )
    _add(
        "dio03_adf_ce_cfg",
        typ=vcco_typ,
        worst=vcco_max,
        limit_val=P.ADF4158_VINL_MAX_V,
        margin=round(P.ADF4158_VINL_MAX_V - vcco_max, 4),
        rel_pct=-100.0,
        status="Gap",
        finding="P30",
        note="PUDC_B=GND pulls /ADF_CE HIGH during config (no pull-down); U1 enabled early (23..32 mA, uninitialized regs).",
    )
    _add(
        "dio03_mix_enbl_cfg",
        typ=vcco_typ,
        worst=vcco_max,
        limit_val=P.ADL5802_ENBL_ABS_MAX_V,
        margin=round(P.ADL5802_ENBL_ABS_MAX_V - vcco_max, 4),
        rel_pct=round(100.0 * (P.ADL5802_ENBL_ABS_MAX_V - vcco_max) / P.ADL5802_ENBL_ABS_MAX_V, 1),
        status="Meets",
        note="ADL5802 ENBL is ACTIVE-LOW (adl5802.pdf p.6, p.24); PUDC_B=GND pull-up disables bias (LO still draws 170 mA typ; corrects P30).",
    )
    det = ov_data["u14_det_to_u30"]
    _add(
        "dio03_u14_det",
        typ=0.35,
        worst=det["v_det_worst_v"],
        limit_val=det["u30_rec_max_v"],
        margin=round(det["margin_mv"] / 1000.0, 4),
        rel_pct=round(100.0 * (det["u30_rec_max_v"] - det["v_det_worst_v"]) / det["u30_rec_max_v"], 1),
        status=det["status"],
        note="U14 is the QPA9501TR13 (parts/final_parts.csv:72; the schematic value still says TQP5525). DET: 0.25/0.35/0.40 V at No RF, 0.68 V typ at 22 dBm, no maximum (QPA9501 p.2); the Vdet-vs-Pout curve reaches about 1.0 V (p.5, used as the worst case, typical not guaranteed) vs U30 rec VIN max 3.434 V.",
    )

    # --- DIO-04: Boot, flash U40, config signals, JTAG ---
    _add(
        "dio04_mode_cfgbvs",
        typ=1.0,
        status="Information",
        note="M[2:0]=001 (Master SPI via R110/R114/R115, R10 DNP) and CFGBVS_0=/3V3D match UG470 Tables 2-1 & 2-6.",
    )
    cp = boot_data["config_pullups"]
    _add(
        "dio04_config_pullups",
        typ=cp["prog_b_ohm"],
        status="Information",
        note="R112 (PROG_B), R117 (INIT_B), R118 (SPI_CS) = 4.7 kOhm (exact UG470 Figs. 2-12/2-14); DONE uses internal ~10 kOhm + D2/R111.",
    )
    fl = boot_data["flash"]
    bitstream_mbit = round(fl["bitstream_bits"] / (1024 * 1024), 2)
    _add(
        "dio04_flash_size",
        typ=float(fl["size_mbit"]),
        worst=float(fl["size_mbit"]),
        limit_val=bitstream_mbit,
        margin=round(fl["size_mbit"] - bitstream_mbit, 2),
        rel_pct=fl["capacity_margin_pct"],
        status=fl["status"],
        note="U40 W25Q128JVPIQ 128 Mbit (16 MiB) vs XC7A100T 30,606,304 bits (29.19 Mbit, 4.39x); x1 SPI only (QE=1).",
    )
    _add(
        "dio04_flash_cclk",
        typ=fl["cclk_typ_mhz"],
        worst=fl["cclk_max_mhz"],
        limit_val=fl["flash_max_mhz"],
        margin=fl["cclk_margin_mhz"],
        rel_pct=round(100.0 * fl["cclk_margin_mhz"] / fl["flash_max_mhz"], 1),
        status=fl["status"],
        note=f"Default CCLK 3 MHz +-50% (4.5 MHz max, DS181 Table 66) vs W25Q128JV Fast Read 0Bh 133 MHz max. x1 load of the full bitstream takes {fl['config_time_typ_s']} s typ, {fl['config_time_worst_s']} s at 1.5 MHz.",
    )
    _add(
        "dio04_jtag_path",
        typ=4.0 if boot_data["jtag"]["all_match"] else 0.0,
        status="Information",
        note="U33 Ch B MPSSE (BDBUS0..3) -> R84/R88/R85 (33 ohm) + JP1..JP4 -> U30 TMS/TDO/TDI/TCK (4/4 exact match).",
    )

    # --- DIO-05: USB throughput (hw + fw at 2/5/8 MSPS), SD card, J2 ---
    u = tp_data["usb"]
    _add(
        "dio05_usb_hw",
        typ=u["hw_peak_mbs"],
        worst=u["hw_sust_mbs"],
        limit_val=u["req_5msps_mbs"],
        margin=round(u["hw_sust_mbs"] - u["req_5msps_mbs"], 3),
        rel_pct=round(100.0 * (u["hw_sust_mbs"] - u["req_5msps_mbs"]) / u["req_5msps_mbs"], 1),
        status=u["hw_status"],
        note="U33 Ch A Sync 245 FIFO (CLKOUT 60 MHz -> U30.D13): 40 MB/s peak, >25 MB/s sustained vs 20 MB/s REQ-03.",
    )
    _add(
        "dio05_usb_fw_2msps",
        typ=u["fw_max_mbs"],
        worst=u["fw_max_mbs"],
        limit_val=u["demand_2msps_cont_mbs"],
        margin=u["margin_2msps_cont_mbs"],
        rel_pct=round(100.0 * u["margin_2msps_cont_mbs"] / u["demand_2msps_cont_mbs"], 1),
        status=u["fw_2msps_status"],
        note="control.vhd:410-468 (8.89 MB/s) & usb_sync.vhd:306-353 (12.0 MB/s) vs 2 MSPS continuous 8.00 MB/s (+11.1%).",
    )
    _add(
        "dio05_usb_fw_5msps",
        typ=u["fw_max_mbs"],
        worst=u["fw_max_mbs"],
        limit_val=u["req_5msps_mbs"],
        margin=u["margin_5msps_fw_mbs"],
        rel_pct=round(100.0 * u["margin_5msps_fw_mbs"] / u["req_5msps_mbs"], 1),
        status=u["fw_5msps_status"],
        finding=u["finding"],
        note="As-built firmware 8.89 MB/s ceiling fails REQ-03 host_stream_min_mbyte_s = 20.0 MB/s (5 MSPS) by -11.11 MB/s. Extract: control.vhd:410-468 (ceiling 8.89 MB/s) and usb_sync.vhd:306-353 (12.0 MB/s).",
    )
    _add(
        "dio05_usb_fw_8msps",
        typ=u["fw_max_mbs"],
        worst=u["fw_max_mbs"],
        limit_val=u["stretch_8msps_mbs"],
        margin=u["margin_8msps_fw_mbs"],
        rel_pct=round(100.0 * u["margin_8msps_fw_mbs"] / u["stretch_8msps_mbs"], 1),
        status=u["fw_8msps_status"],
        finding=u["finding"],
        note="As-built firmware 8.89 MB/s ceiling fails REQ-03 stretch 32.0 MB/s (8 MSPS) by -23.11 MB/s. Extract: control.vhd:410-468 (ceiling 8.89 MB/s) and usb_sync.vhd:306-353 (12.0 MB/s).",
    )
    sd = tp_data["sd_card"]
    _add(
        "dio05_sd_interface",
        typ=float(sd["pullups_present"]),
        worst=float(sd["pullups_present"]),
        limit_val=float(sd["pullups_expected"]),
        margin=float(sd["pullups_present"] - sd["pullups_expected"]),
        rel_pct=-100.0,
        status=sd["status"],
        finding=sd["finding"],
        note="CON1 4-bit SD has 0/6 external pull-ups, no PULLUP in pinout.xdc:83-89, and ports unused in top_module.vhd:55-58.",
    )
    _add(
        "dio05_j2_header",
        typ=float(tp_data["j2_header"]["gpio_count"]),
        status="Information",
        note="J2 2x8 header: 12 GPIOs (Banks 15 & 35) + 2x /3V3D + 2x GND; all commented out in pinout.xdc:67-79.",
    )

    # --- DIO-06: ESD (P7), LEDs D2/D6/D5, buttons SW1/SW2 ---
    for key, label in [("j1", "J1 USB-C (5 pins)"), ("con1", "CON1 microSD (7 pins)"), ("j2", "J2 header (12 pins)")]:
        es = prot_data["esd"][key]
        _add(
            f"dio06_esd_{key}",
            typ=float(es["pins_protected"]),
            worst=float(es["pins_protected"]),
            limit_val=float(es["pins_checked"]),
            margin=float(es["pins_protected"] - es["pins_checked"]),
            rel_pct=-100.0,
            status=es["status"],
            finding=es["finding"],
            note=f"{label}: 0 TVS/ESD diodes fitted; far-end {es['ic']}.",
        )
    for led_ref, rid in [("D6", "dio06_led_d6"), ("D2", "dio06_led_d2"), ("D5", "dio06_led_d5")]:
        ld = prot_data["leds"][led_ref]
        i_w = ld.get("total_pin_max_ma", ld["i_max_ma"])
        _add(
            rid,
            typ=ld["i_typ_ma"],
            worst=i_w,
            limit_val=ld["pin_limit_ma"],
            margin=ld["margin_pin_ma"],
            rel_pct=round(100.0 * ld["margin_pin_ma"] / ld["pin_limit_ma"], 1),
            status=ld["status"],
            note=f"{led_ref} ({ld['signal']} via {ld['r_ref']}): {ld['i_typ_ma']} mA typ, {i_w} mA max pin load vs 12 mA default drive / 25 mA LED max. Drive source: {ld['drive_source']}" + (" Extract: no DRIVE property in spec/firmware/digital_io/pinout.xdc, so the default applies." if led_ref != "D2" else ""),
        )
    for sw_ref, rid in [("SW1", "dio06_sw1"), ("SW2", "dio06_sw2")]:
        sw = prot_data["buttons"][sw_ref]
        _add(
            rid,
            typ=sw["i_typ_ma"],
            worst=sw["i_max_ma"],
            limit_val=sw["rated_max_ma"],
            margin=round(sw["rated_max_ma"] - sw["i_max_ma"], 2),
            rel_pct=round(100.0 * (sw["rated_max_ma"] - sw["i_max_ma"]) / sw["rated_max_ma"], 1),
            status=sw["status"],
            note=f"{sw_ref} ({sw['signal']}, {sw['r_ohm']:.0f} ohm): {sw['i_typ_ma']} mA closed (>10 uA min applicable, <50 mA max; below 1 mA nominal rating).",
        )

    # --- DIO-07: FPGA decoupling counts vs UG483 ---
    for rkey, rid in [("1V0", "dio07_decoup_1v0"), ("1V8", "dio07_decoup_1v8"), ("3V3D", "dio07_decoup_3v3d")]:
        dr = dec_data["rails"][rkey]
        fit = dr["fitted_fpga"]["total_count"]
        req = dr["ug483_total"]
        _add(
            rid,
            typ=float(fit),
            worst=float(fit),
            limit_val=float(req),
            margin=float(fit - req),
            rel_pct=round(100.0 * (fit - req) / req, 1),
            status=dr["status"],
            finding=dr["finding"],
            note=f"{dr['rail']}: {fit} fitted on FPGA sheet vs {req} UG483 Table 2-2 ({dr['fitted_fpga']['hf_count']}/{dr['ug483_hf']} HF, {dr['fitted_fpga']['mid_count']}/{dr['ug483_mid']} mid, {dr['fitted_fpga']['bulk_uf']}/{dr['ug483_bulk_uf']} uF bulk).",
        )

    return rows


def build_summary(rows_by_id: dict[str, dict[str, Any]], pin_data: dict[str, Any]) -> dict[str, Any]:
    """High-level KPI summary for cards and CLI output."""
    total = len(rows_by_id)
    flagged = sum(1 for r in rows_by_id.values() if r["needs_depth"])
    meets = sum(1 for r in rows_by_id.values() if r["status"] == "Meets")
    info = sum(1 for r in rows_by_id.values() if r["status"] == "Information")
    findings = sorted({r["finding"] for r in rows_by_id.values() if r["finding"]})
    return {
        "total_rows": total,
        "flagged_rows": flagged,
        "meets_rows": meets,
        "info_rows": info,
        "u30_pins_total": pin_data["counts"]["total"],
        "u30_pins_connected": pin_data["counts"]["connected_signal"],
        "u30_pins_unconnected": pin_data["counts"]["unconnected"],
        "u30_pins_power_gnd": pin_data["counts"]["power_gnd"],
        "findings": findings,
    }


def build_tables(
    pin_data: dict[str, Any],
    adc_data: dict[str, Any],
    ov_data: dict[str, Any],
    boot_data: dict[str, Any],
    tp_data: dict[str, Any],
    prot_data: dict[str, Any],
    dec_data: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    """Formatted presentation tables for `cards.yaml`."""
    banks_tbl = [
        {
            "bank": b["bank"],
            "vcco_rail": b["vcco_rail"],
            "vcco_v": f"{b['vcco_typ_v']:.2f} ({b['vcco_min_v']:.3f}..{b['vcco_max_v']:.3f})",
            "total": str(b["total_pins"]),
            "signals": str(b["connected_signals"]),
            "unconnected": str(b["unconnected"]),
        }
        for b in pin_data["banks"].values()
    ]
    ifaces_tbl = [
        {
            "interface": v["interface"],
            "pins": str(v["pin_count"]),
            "banks": ",".join(v["banks"]),
            "margin_mv": f"{v['worst_margin_mv']:+.1f}",
            "status": v["status"],
            "finding": v["finding"] or "-",
        }
        for v in pin_data["interfaces"].values()
    ]
    enables_tbl = [
        {
            "signal": e["signal"],
            "pin": e["u30_pin"],
            "far_end": e["far_end"],
            "cfg_v": f"{e['config_voltage_v']:.2f} V",
            "state": e["config_state"],
            "status": e["status"],
        }
        for e in ov_data["config_enables"]
    ]
    jtag_tbl = [
        {
            "signal": j["signal"],
            "u30_pin": j["u30_pin"],
            "jumper": j["jumper"],
            "series_r": j["series_r"],
            "u33_pin": j["u33_pin"],
            "match": "OK" if j["match"] else "FAIL",
        }
        for j in boot_data["jtag"]["paths"]
    ]
    dec_tbl = [
        {
            "rail": r["rail"],
            "hf": f"{r['fitted_fpga']['hf_count']} / {r['ug483_hf']}",
            "mid": f"{r['fitted_fpga']['mid_count']} / {r['ug483_mid']}",
            "bulk_uf": f"{r['fitted_fpga']['bulk_uf']:.0f} / {r['ug483_bulk_uf']:.0f}",
            "total": f"{r['fitted_fpga']['total_count']} / {r['ug483_total']}",
            "status": r["status"],
        }
        for r in dec_data["rails"].values()
    ]
    return {
        "banks": banks_tbl,
        "interfaces": ifaces_tbl,
        "enables": enables_tbl,
        "jtag": jtag_tbl,
        "decoupling": dec_tbl,
    }


def build_handover_quantities(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Build `analysis/_shared/handover/digital_io.yaml` quantities per brd-09 step 9 & PLAN.md Appendix A."""
    pin_data = data["pins"]
    boot_data = data["boot"]
    tp_data = data["throughput"]

    def _pol(text: str) -> str:
        return "active_low" if text.upper().startswith("ACTIVE LOW") else "active_high"

    enable_reset_pg: list[dict[str, Any]] = []
    for ce in data["overstress"]["config_enables"]:
        if "," not in ce["signal"]:
            enable_reset_pg.append({
                "signal": ce["signal"], "u30_pin": ce["u30_pin"], "far_end": ce["far_end"],
                "polarity": _pol(ce["active_polarity"]),
                "state_during_config": ce["config_state"],
                "config_voltage_v": ce["config_voltage_v"],
                "external_resistor": ce["external_resistor"],
                "early_enable": ce["early_enable"],
                # for an early enable the model's number is how far the held level sits above the disable threshold, not a limit margin
                "margin_mv": None if ce["early_enable"] else ce["margin_mv"],
                "level_above_disable_threshold_mv": -ce["margin_mv"] if ce["early_enable"] else None,
                "finding": ce["finding"],
            })
            continue
        # one model row covers the four U8 control inputs: OE1/OE2 active low, SHDN1/SHDN2 active high
        for sig, pin, far, pol in (
            ("/fpga/ADC_OE1", "B2", "U8.58 (LTC2292)", "active_low"),
            ("/fpga/ADC_OE2", "P1", "U8.23 (LTC2292)", "active_low"),
            ("/fpga/ADC_SHDN1", "B1", "U8.59 (LTC2292)", "active_high"),
            ("/fpga/ADC_SHDN2", "N2", "U8.22 (LTC2292)", "active_high"),
        ):
            enable_reset_pg.append({
                "signal": sig, "u30_pin": pin, "far_end": far, "polarity": pol,
                "state_during_config": ce["config_state"],
                "config_voltage_v": ce["config_voltage_v"],
                "external_resistor": ce["external_resistor"],
                "early_enable": ce["early_enable"],
                "margin_mv": ce["margin_mv"],
                "level_above_disable_threshold_mv": None,
                "finding": ce["finding"],
            })
    for cl in boot_data["control_lines"]:
        enable_reset_pg.append({k: v for k, v in cl.items()})

    return {
        "bank_vcco": {
            "description": "U30 XC7A100T VCCO rail and ambient voltage range per bank (0, 14, 15, 34, 35)",
            "unit": "V",
            "case": HEADLINE_CASE,
            "validity_range": "0..70 C ambient, 12 V +-5% (from power.yaml rail_setpoints)",
            "placeholder": False,
            "depends_on": ["power.rail_setpoints", "power.rail_voltage_at_pin"],
            "value": pin_data["banks"],
        },
        "configuration_and_jtag": {
            "description": "FPGA boot mode, CFGBVS, SPI flash U40, and FT2232H Channel B JTAG path summary",
            "unit": "table",
            "case": HEADLINE_CASE,
            "validity_range": "As-built 2-RX netlist; UG470 v1.17 & FT2232H Rev 2.6",
            "placeholder": False,
            "depends_on": ["power.rail_setpoints"],
            "value": {
                "mode": boot_data["mode"],
                "cfgbvs": boot_data["cfgbvs"],
                "flash": boot_data["flash"],
                "jtag": boot_data["jtag"],
            },
        },
        "interface_throughput": {
            "description": "USB FT2232H hardware ceiling vs as-built firmware ceiling against the 2, 5 and 8 MSPS demand, SD card CON1 and J2 header throughput",
            "unit": "MB/s",
            "case": "as-built cb7f097 vs REQ-03",
            "validity_range": "40 MHz FPGA clock, 60 MHz FT2232H CLKOUT; spec/firmware/digital_io/",
            "placeholder": False,
            "depends_on": [],
            "value": {
                "usb_hw_peak_mbs": tp_data["usb"]["hw_peak_mbs"],
                "usb_hw_sust_mbs": tp_data["usb"]["hw_sust_mbs"],
                "usb_fw_max_mbs": tp_data["usb"]["fw_max_mbs"],
                "usb_req_5msps_mbs": tp_data["usb"]["req_5msps_mbs"],
                "usb_stretch_8msps_mbs": tp_data["usb"]["stretch_8msps_mbs"],
                "usb_fw_control_fsm_mbs": tp_data["usb"]["ctrl_mbs"],
                "usb_fw_usb_fsm_mbs": tp_data["usb"]["usb_fsm_mbs"],
                "usb_demand_2msps_continuous_mbs": tp_data["usb"]["demand_2msps_cont_mbs"],
                "usb_demand_2msps_pulsed_mbs": tp_data["usb"]["demand_2msps_pulsed_mbs"],
                "usb_margin_2msps_fw_mbs": tp_data["usb"]["margin_2msps_cont_mbs"],
                "usb_margin_5msps_fw_mbs": tp_data["usb"]["margin_5msps_fw_mbs"],
                "usb_margin_8msps_fw_mbs": tp_data["usb"]["margin_8msps_fw_mbs"],
                "usb_margin_5msps_hw_mbs": tp_data["usb"]["margin_5msps_hw_mbs"],
                "usb_margin_8msps_hw_mbs": tp_data["usb"]["margin_8msps_hw_mbs"],
                "usb_sync_fifo_wired": tp_data["usb"]["sync_fifo_wired"],
                "usb_finding": tp_data["usb"]["finding"],
                "sd_mode": tp_data["sd_card"]["mode_wired"],
                "sd_driven_in_fw": tp_data["sd_card"]["driven_in_fw"],
                # SD and J2 carry no data in the as-built firmware, so their as-built throughput is zero.
                # A hardware ceiling for the SD bus is not modelled (no host in the firmware to bound it): marked missing.
                "sd_asbuilt_throughput_mbs": 0.0 if not tp_data["sd_card"]["driven_in_fw"] else None,
                "sd_hw_ceiling_mbs": None,
                "sd_hw_ceiling_note": "missing: not modelled; the SD host is not in the as-built firmware (DIO-05, IO5)",
                "j2_gpio_count": tp_data["j2_header"]["gpio_count"],
                "j2_active_in_fw": tp_data["j2_header"]["active_in_fw"],
                "j2_asbuilt_throughput_mbs": 0.0 if tp_data["j2_header"]["active_in_fw"] == 0 else None,
            },
        },
        "enable_reset_pg_polarity": {
            "description": "Every digital enable, reset, and configuration/PG line with polarity and PUDC_B=GND config state",
            "unit": "table",
            "case": HEADLINE_CASE,
            "validity_range": "PUDC_B tied to GND via R70 (0 ohm, R69 DNP); DS181 IRPU 90..330 uA",
            "placeholder": False,
            "depends_on": ["power.rail_setpoints", "power.rail_voltage_at_pin"],
            "value": enable_reset_pg,
        },
        "interface_summary": {
            "description": "Per-far-end-part FPGA interface pin count, bank list, worst voltage margin, and status",
            "unit": "mV",
            "case": HEADLINE_CASE,
            "validity_range": "All 256 U30 pins checked against xc7a100tftg256pkg.txt and power.yaml",
            "placeholder": False,
            "depends_on": ["power.rail_setpoints", "power.rail_voltage_at_pin"],
            "value": pin_data["interfaces"],
        },
    }
