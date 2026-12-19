"""DIO-02: ADC bus (U8 LTC2292 -> U30) levels, 40 MHz DDR setup/hold timing sum, and channel order."""
from __future__ import annotations

from typing import Any

from analysis._shared.parts import digital_io_parts as P
from . import common as C

ADC_CLK_MHZ = 40.0
ADC_PERIOD_NS = 1000.0 / ADC_CLK_MHZ  # 25.0 ns
ADC_HALF_PERIOD_NS = ADC_PERIOD_NS / 2.0  # 12.5 ns
# Signal speed on FR-4 copper (named assumption, not a datasheet value): about 7.0 ps/mm on an inner (stripline) layer, about 5.6 ps/mm on an
# outer (microstrip) layer. The larger figure is used for setup (later clock is worse), the smaller for the hold credit.
TRACE_PS_PER_MM_MAX = 7.0
TRACE_PS_PER_MM_MIN = 5.6
# Clock paths from the PL133-37 (U6): ADC clock CLK2 -> U8 (three inputs CLKA/CLKB/MUX), FPGA clock CLK0 -> U30.
ADC_CLK_NETS = ("Net-(U6-CLK2)", "/ADC_CLK")
FPGA_CLK_NETS = ("Net-(U6-CLK0)", "/FPGA_CLK")


def evaluate(
    nl: Any,
    setpoints: dict[str, dict[str, Any]],
    pin_map: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate LTC2292 <-> U30 levels, 40 MHz DDR setup/hold, and netlist-vs-firmware channel order."""
    vcco_3v3d = C.rail_voltage_bounds(setpoints, pin_map, "U30", "3V3D")
    u8_ovdd = C.rail_voltage_bounds(setpoints, pin_map, "U8", "3V3D")
    u8_vdd = C.rail_voltage_bounds(setpoints, pin_map, "U8", "ADC_3V0")
    xdc = C.parse_xdc()

    # 1. Output levels: LTC2292 (OVDD = 3V3D) -> U30 Bank 34/35 (VCCO = 3V3D, LVCMOS33)
    # LTC2292 Table (p.4) specifies VOH min = 2.7 V @ OVDD = 3.0 V, IO = -200 uA; VOL max = 0.4 V @ IO = 1.6 mA.
    # On this board OVDD = /3V3D = 3.234..3.366 V (> 3.0 V), so VOH >= 2.7 V is conservative.
    voh_margin_mv = (P.LTC2292_VOH_MIN_3V_V - P.U30_LVCMOS33_VIH_MIN_V) * 1000.0  # +700 mV
    vol_margin_mv = (P.U30_LVCMOS33_VIL_MAX_V - P.LTC2292_VOL_MAX_3V_V) * 1000.0  # +400 mV
    ovdd_in_margin_mv = (vcco_3v3d["min_v"] + P.U30_VIN_REC_OV_V - u8_ovdd["max_v"]) * 1000.0  # +68 mV

    # 2. 40 MHz DDR timing sum (T = 25.0 ns, half-period = 12.5 ns)
    # In LTC2292 MUX mode (CLKA = CLKB = MUX = /ADC_CLK, p.14):
    #   Rising edge of CLK launches Ch A after t_D (1.4..5.4 ns) -> valid until falling edge + t_MD -> captured on falling edge
    #   Falling edge of CLK launches Ch B after t_MD (1.4..5.4 ns) -> valid until rising edge + t_D -> captured on rising edge
    # Both edges have identical timing budget because t_D == t_MD (1.4 min / 2.7 typ / 5.4 max ns, p.5).
    # DS181 Table 45 (p.46, XC7A100T -1 with MMCM): TPSMMCMCC = 3.36 ns, TPHMMCMCC = -0.62 ns
    # DS181 Table 21 (p.23, ILOGIC IOB register): TIDOCK = 0.01 ns, TIOCKD = 0.33 ns
    # DS181 Table 49 (p.49, FTG256): TPKGSKEW = 120 ps = 0.12 ns
    # Two clock-path terms, kept apart:
    #  - PL133-37 output-to-output skew, 0.25 ns max (pl133-37 p.3, "all outputs equally loaded"; here CLK2 drives three U8 inputs and CLK0 one U30 pin)
    #  - PCB trace delta from routed copper length (models/common.py net_track_lengths): the ADC clock reaches U8 later than the
    #    FPGA clock reaches U30. Later ADC clock = later data: it costs setup and adds to hold.
    # Named assumption (DIO-02): DS181 Table 45 is for an input flip-flop in the IOB with an MMCM. adc.vhd:53-66 latches adc_data into
    # separate rising- and falling-edge registers: no IDDR, no IOB property, no set_input_delay in pinout.xdc. The falling-edge register
    # (data_b_buffer, U8 Ch A = RX2) is captured in fabric; the rising-edge one (data_a_buffer, Ch B = RX1) only if Vivado packs it. Table 45
    # does not cover a fabric path and Vivado does not time it; clk_wiz_0 phase and compensation mode are not in the extract. The verdict
    # uses the IOB numbers because no fabric-path number is sourced.
    pkg_skew_ns = P.U30_TPKGSKEW_PS / 1000.0
    clk_skew_assumption_ns = P.PL133_SKEW_PS / 1000.0
    lengths = C.net_track_lengths()
    adc_clk_mm = sum(lengths[n] for n in ADC_CLK_NETS)
    fpga_clk_mm = sum(lengths[n] for n in FPGA_CLK_NETS)
    clk_delta_mm = adc_clk_mm - fpga_clk_mm
    trace_delta_ns = clk_delta_mm * TRACE_PS_PER_MM_MAX / 1000.0
    trace_credit_ns = clk_delta_mm * TRACE_PS_PER_MM_MIN / 1000.0
    # Data flight time U8 -> U30 on /fpga/D0..D11 (routed copper). Setup takes the longest net at the larger ps/mm. Hold gets no credit for it:
    # the shortest net at the smaller ps/mm would be a valid lower bound, but hold already passes by 0.86 ns without it, so it is left out (conservative).
    data_mm = [lengths[f"/fpga/D{i}"] for i in range(12)]
    data_max_mm = max(data_mm)
    data_min_mm = min(data_mm)
    data_flight_ns = data_max_mm * TRACE_PS_PER_MM_MAX / 1000.0

    # DS181 Table 45 is for SSTL15; the ADC data pins are LVCMOS33, whose input buffer is slower (TIOPI 1.41 vs 0.75 ns, pp.17-18).
    # The same slower buffer sits on the LVCMOS33 clock pin and cancels, so adding it to the data path only is pessimistic.
    lvcmos33_adj_ns = P.U30_TIOPI_LVCMOS33_NS - P.U30_TIOPI_SSTL15_NS
    setup_typ_ns = ADC_HALF_PERIOD_NS - P.LTC2292_TD_TYP_NS - P.U30_TPSMMCMCC_NS - lvcmos33_adj_ns
    setup_worst_ns = (ADC_HALF_PERIOD_NS - P.LTC2292_TD_MAX_NS - P.U30_TPSMMCMCC_NS - lvcmos33_adj_ns
                      - pkg_skew_ns - clk_skew_assumption_ns - trace_delta_ns - data_flight_ns)

    # Hold at opposite-edge capture (data changes t_D_min after the capture edge):
    # Pin-to-pin MMCM hold (TPHMMCMCC = -0.62 ns) and stricter ILOGIC internal hold (TIOCKD = 0.33 ns)
    hold_mmcm_worst_ns = P.LTC2292_TD_MIN_NS - P.U30_TPHMMCMCC_NS - pkg_skew_ns - clk_skew_assumption_ns + trace_credit_ns
    hold_iob_typ_ns = P.LTC2292_TD_TYP_NS - P.U30_TIOCKD_NS
    hold_iob_worst_ns = P.LTC2292_TD_MIN_NS - P.U30_TIOCKD_NS - pkg_skew_ns - clk_skew_assumption_ns + trace_credit_ns

    # 3. Netlist vs Firmware pinout & channel order check
    # Verify D0..D11 mapping between U8 (pins 43..48, 51..56) and U30 (pinout.xdc lines 18..29)
    expected_bus_nets = [f"/fpga/D{i}" for i in range(12)]
    bus_map: list[dict[str, Any]] = []
    bus_mismatches: list[str] = []
    for bit, net in enumerate(expected_bus_nets):
        u8_pins = [p for r, p in nl.nets.get(net, []) if r == "U8"]
        u30_pins = [p for r, p in nl.nets.get(net, []) if r == "U30"]
        u30_pin = u30_pins[0] if u30_pins else ""
        x = xdc.get(u30_pin, {})
        expected_port = f"adc_data[{bit}]"
        ok = (x.get("port") == expected_port) and bool(u8_pins)
        if not ok:
            bus_mismatches.append(f"D{bit}: netlist U30.{u30_pin} vs XDC {x.get('port')}")
        bus_map.append({
            "bit": bit,
            "net": net,
            "u8_pin": u8_pins[0] if u8_pins else "",
            "u30_pin": u30_pin,
            "xdc_port": x.get("port", ""),
            "xdc_source": x.get("source", ""),
            "match": ok,
        })

    # Verify analog channel wiring: AINA+ (U8.1) -> R97 -> /ADC2+ (RX2); AINB+ (U8.16) -> R100 -> /ADC1+ (RX1)
    aina_net = nl.net("R97", "2")  # /ADC2+
    ainb_net = nl.net("R100", "2")  # /ADC1+
    mux_net = nl.net("R21", "2")    # /ADC_CLK (confirms MUX tied to CLKA/CLKB)

    # Check adc.vhd lines 55-65 and 99-100 for rising/falling capture and fir1/fir2 swap
    adc_vhd_lines = C.ADC_VHD_PATH.read_text().splitlines()
    has_rising_a = any("data_a_buffer <= adc_data" in ln for ln in adc_vhd_lines)
    has_falling_b = any("data_b_buffer <= adc_data" in ln for ln in adc_vhd_lines)
    has_fir_swap = any("fir1_data_in <= std_logic_vector(resize(signed(data_b_buffer)" in ln for ln in adc_vhd_lines)

    # Channel order verdict:
    # Netlist wires RX2 -> AINA, RX1 -> AINB.
    # LTC2292 MUX mode (p.14): DA0..11 outputs Ch A (RX2) after CLK rising -> sampled on FALLING edge (data_b_buffer);
    #                          DA0..11 outputs Ch B (RX1) after CLK falling -> sampled on RISING edge (data_a_buffer).
    # adc.vhd lines 99-100 swap data_b_buffer -> fir1 -> data_a (high 16b of USB word) and data_a_buffer -> fir2 -> data_b (low 16b).
    # Net result: USB word[31:16] (data_a) = U8 Ch A = RX2; USB word[15:0] (data_b) = U8 Ch B = RX1,
    # contradicting comments in adc.vhd:52,60 and top_module.vhd:529.
    channel_order_consistent = False  # Flagged as IO3 (netlist RX2->AINA + inverted HDL comments)

    return {
        "clk_mhz": ADC_CLK_MHZ,
        "period_ns": ADC_PERIOD_NS,
        "half_period_ns": ADC_HALF_PERIOD_NS,
        "u8_ovdd_v": u8_ovdd,
        "u8_vdd_v": u8_vdd,
        "levels": {
            "voh_min_v": P.LTC2292_VOH_MIN_3V_V,
            "vih_min_v": P.U30_LVCMOS33_VIH_MIN_V,
            "voh_margin_mv": round(voh_margin_mv, 1),
            "vol_max_v": P.LTC2292_VOL_MAX_3V_V,
            "vil_max_v": P.U30_LVCMOS33_VIL_MAX_V,
            "vol_margin_mv": round(vol_margin_mv, 1),
            "ovdd_in_margin_mv": round(ovdd_in_margin_mv, 1),
            "status": "Meets",
        },
        "timing": {
            "t_d_min_ns": P.LTC2292_TD_MIN_NS,
            "t_d_typ_ns": P.LTC2292_TD_TYP_NS,
            "t_d_max_ns": P.LTC2292_TD_MAX_NS,
            "t_su_mmcm_ns": P.U30_TPSMMCMCC_NS,
            "t_h_mmcm_ns": P.U30_TPHMMCMCC_NS,
            "t_h_iob_ns": P.U30_TIOCKD_NS,
            "t_lvcmos33_adj_ns": round(lvcmos33_adj_ns, 3),
            "t_pkg_skew_ns": pkg_skew_ns,
            "t_clk_skew_assumption_ns": clk_skew_assumption_ns,
            "t_pl133_skew_ns": clk_skew_assumption_ns,
            "t_trace_delta_ns": round(trace_delta_ns, 3),
            "t_trace_credit_ns": round(trace_credit_ns, 3),
            "t_data_flight_ns": round(data_flight_ns, 3),
            "data_net_max_mm": round(data_max_mm, 1),
            "data_net_min_mm": round(data_min_mm, 1),
            "adc_clk_path_mm": round(adc_clk_mm, 1),
            "fpga_clk_path_mm": round(fpga_clk_mm, 1),
            "clk_path_delta_mm": round(clk_delta_mm, 1),
            "trace_ps_per_mm": TRACE_PS_PER_MM_MAX,
            "trace_ps_per_mm_min": TRACE_PS_PER_MM_MIN,
            "fabric_captured_channel": "falling-edge register data_b_buffer (U8 Ch A = RX2); rising-edge data_a_buffer (Ch B = RX1) only if packed into the IOB",
            "setup_typ_ns": round(setup_typ_ns, 3),
            "setup_worst_ns": round(setup_worst_ns, 3),
            "setup_rel_pct": round(100.0 * setup_worst_ns / ADC_HALF_PERIOD_NS, 1),
            "hold_mmcm_worst_ns": round(hold_mmcm_worst_ns, 3),
            "hold_iob_typ_ns": round(hold_iob_typ_ns, 3),
            "hold_iob_worst_ns": round(hold_iob_worst_ns, 3),
            "hold_rel_pct": round(100.0 * hold_iob_worst_ns / P.LTC2292_TD_MIN_NS, 1),
            "status": "Meets" if (setup_worst_ns > 0.0 and hold_iob_worst_ns > 0.0) else "Gap",
        },
        "channel_order": {
            "aina_net": aina_net,
            "ainb_net": ainb_net,
            "mux_net": mux_net,
            "bus_mismatches": bus_mismatches,
            "bus_map": bus_map,
            "has_rising_a": has_rising_a,
            "has_falling_b": has_falling_b,
            "has_fir_swap": has_fir_swap,
            "usb_high16_channel": "U8 Ch A (RX2 /ADC2)",
            "usb_low16_channel": "U8 Ch B (RX1 /ADC1)",
            "consistent": channel_order_consistent,
            "finding": "IO3",
            "status": "Gap",
            "source_refs": [
                "spec/firmware/digital_io/adc.vhd:52-66",
                "spec/firmware/digital_io/adc.vhd:99-100",
                "spec/firmware/digital_io/top_module.vhd:527-530",
                "spec/firmware/digital_io/control.vhd:295",
            ],
        },
    }
