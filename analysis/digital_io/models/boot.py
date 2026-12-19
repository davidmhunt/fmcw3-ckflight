"""DIO-04: Boot — M[2:0], CFGBVS, PROG_B, INIT_B, DONE, U40 W25Q128JV flash, and JTAG via U33/JP1..4."""
from __future__ import annotations

from typing import Any

from analysis._shared.parts import digital_io_parts as P
from . import common as C


def _mode_bit(nl: Any, pin_net: str, pull_refs: list[str]) -> tuple[int, str]:
    """Resolve a mode pin strap (`0` = GND, `1` = /3V3D) from fitted resistors on `pin_net`."""
    for ref in pull_refs:
        if nl.value(ref).upper() == "DNP":
            continue
        nets = set(nl.byref[ref].values())
        if "/3V3D" in nets:
            return 1, f"{ref}={nl.value(ref)} ohm to /3V3D"
        if "GND" in nets:
            return 0, f"{ref}={nl.value(ref)} ohm to GND"
    return -1, "floating"


def evaluate(
    nl: Any,
    setpoints: dict[str, dict[str, Any]],
    pin_map: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    """Screen FPGA configuration mode, control pins, SPI flash U40, and FT2232H JTAG path."""
    # 1. Mode pins M[2:0] (M0=U30.M9, M1=U30.M10, M2=U30.M11)
    m0, m0_src = _mode_bit(nl, "/fpga/M0", ["R110"])
    m1, m1_src = _mode_bit(nl, "/fpga/M1", ["R114"])
    m2, m2_src = _mode_bit(nl, "/fpga/M2", ["R10", "R115"])
    mode_bits = f"{m2}{m1}{m0}"
    mode_names = {"001": "Master SPI", "101": "JTAG", "000": "Master Serial", "111": "Slave Serial"}
    mode_name = mode_names.get(mode_bits, f"Unknown ({mode_bits})")

    # 2. CFGBVS_0 (U30.E7)
    cfgbvs_net = nl.net("U30", "E7")
    cfgbvs_ok = cfgbvs_net == "/3V3D"

    # 3. Configuration control pull-ups: PROG_B (R112), INIT_B (R117), SPI_CS (R118), DONE (R111 + D2)
    r_progb = nl.r("R112")
    r_initb = nl.r("R117")
    r_fcsb = nl.r("R118")
    r_done_led = nl.r("R111")

    # 4. Flash U40 (W25Q128JVPIQ): capacity vs XC7A100T uncompressed bitstream, x1 wiring, CCLK
    flash_bytes = int(P.W25Q128_SIZE_MBIT) * 1024 * 1024 // 8  # 16,777,216 B (16 MiB)
    bitstream_bytes = int(P.U30_BITSTREAM_BITS) // 8           # 3,825,788 B
    flash_ratio = flash_bytes / bitstream_bytes
    flash_margin_pct = 100.0 * (flash_bytes - bitstream_bytes) / bitstream_bytes

    cclk_typ_mhz = P.U30_FMCCK_START_MHZ
    cclk_max_mhz = cclk_typ_mhz * (1.0 + P.U30_FMCCKTOL_PCT / 100.0)  # 4.5 MHz
    cclk_margin_mhz = P.W25Q128_FAST_READ_MHZ - cclk_max_mhz
    # x1 SPI moves one bit per CCLK: time to load the uncompressed bitstream at the default 3 MHz and at its -50 % corner
    cclk_min_mhz = cclk_typ_mhz * (1.0 - P.U30_FMCCKTOL_PCT / 100.0)  # 1.5 MHz
    config_time_typ_s = int(P.U30_BITSTREAM_BITS) / (cclk_typ_mhz * 1e6)
    config_time_worst_s = int(P.U30_BITSTREAM_BITS) / (cclk_min_mhz * 1e6)

    u40_wp_net = nl.net("U40", "3")
    u40_hold_net = nl.net("U40", "7")
    u40_mpn = nl.comps["U40"]["mpn"]
    # W25Q128JVPIQ has QE=1 factory-fixed; pins 3 & 7 tied hard to /3V3D -> x1 SPI only!
    u40_x1_only = (u40_wp_net == "/3V3D") and (u40_hold_net == "/3V3D")

    # 5. JTAG path through U33 Channel B (BDBUS0..3) and JP1..JP4
    # FT2232H Channel B MPSSE (ds-ft2232h.pdf p.14 Table 3.9):
    #   BDBUS0 (pin 38) = TCK -> R84 (33 ohm) -> JP4 -> U30.L7 (TCK_0)
    #   BDBUS1 (pin 39) = TDI -> R88 (33 ohm) -> JP3 -> U30.N7 (TDI_0)
    #   BDBUS2 (pin 40) = TDO <- JP2 <- U30.N8 (TDO_0)
    #   BDBUS3 (pin 41) = TMS -> R85 (33 ohm) -> JP1 -> U30.M7 (TMS_0)
    jtag_checks = [
        ("TCK", "L7", "JP4", "R84", "38"),
        ("TDI", "N7", "JP3", "R88", "39"),
        ("TDO", "N8", "JP2", None, "40"),
        ("TMS", "M7", "JP1", "R85", "41"),
    ]
    jtag_paths: list[dict[str, Any]] = []
    jtag_all_ok = True
    for sig, u30_pin, jp, r_series, expected_u33_pin in jtag_checks:
        net = nl.net("U30", u30_pin)
        targets = C.trace_far_end(nl, net)
        u33_pins = [p for r, p, _ in targets if r == "U33"]
        matched = expected_u33_pin in u33_pins
        if not matched:
            jtag_all_ok = False
        jtag_paths.append({
            "signal": sig,
            "u30_pin": u30_pin,
            "jumper": jp,
            "series_r": f"{r_series} ({nl.value(r_series)} ohm)" if r_series else "direct",
            "u33_pin": u33_pins[0] if u33_pins else "MISSING",
            "expected_u33_pin": expected_u33_pin,
            "match": matched,
        })

    # 6. Reset, program and status lines: pull-up resistor and the rail it ties to, read from the netlist
    def _pull(ref: str, sig_net: str) -> dict[str, Any]:
        pins_ = nl.byref[ref]
        rail = next((n for n in pins_.values() if n != sig_net and not n.startswith("Net-")), "")
        return {"ref": ref, "ohm": nl.r(ref), "rail": rail, "ok": rail == "/3V3D" and sig_net in pins_.values()}

    pull_reset = _pull("R14", "/fpga/RESET")
    pull_progb = _pull("R112", "/fpga/PROG_B")
    pull_initb = _pull("R117", "/fpga/INIT_B")
    pull_u33rst = _pull("R72", nl.net("U33", "14"))
    done_led_ok = nl.net("U30", "H10") == nl.net("D2", "1") and "/3V3D" in nl.byref["R111"].values()
    control_lines = [
        {"signal": "/fpga/RESET", "u30_pin": "B4", "far_end": f"SW1 + {pull_reset['ref']} ({pull_reset['ohm']:.0f} ohm to {pull_reset['rail']})",
         "polarity": "active_low", "state_during_config": f"high_released ({pull_reset['ohm']:.0f} ohm external pull-up to {pull_reset['rail']})", "netlist_ok": pull_reset["ok"]},
        {"signal": "/fpga/PROG_B", "u30_pin": "L9", "far_end": f"SW2 + {pull_progb['ref']} ({pull_progb['ohm']:.0f} ohm to {pull_progb['rail']})",
         "polarity": "active_low", "state_during_config": f"high_released ({pull_progb['ohm']:.0f} ohm external pull-up to {pull_progb['rail']})", "netlist_ok": pull_progb["ok"]},
        {"signal": "/fpga/INIT_B", "u30_pin": "K10", "far_end": f"{pull_initb['ref']} ({pull_initb['ohm']:.0f} ohm to {pull_initb['rail']})",
         "polarity": "active_low_open_drain", "state_during_config": "low_during_init_then_high (UG470)", "netlist_ok": pull_initb["ok"]},
        {"signal": "DONE_0", "u30_pin": "H10", "far_end": f"D2 + R111 ({r_done_led:.0f} ohm to /3V3D)",
         "polarity": "active_high_open_drain", "state_during_config": "low_configuring_d2_lit_then_high (UG470)", "netlist_ok": done_led_ok},
        {"signal": "U33_RESET#", "u30_pin": "none", "far_end": f"U33.14 + {pull_u33rst['ref']} ({pull_u33rst['ohm']:.0f} ohm to {pull_u33rst['rail']})",
         "polarity": "active_low", "state_during_config": "high_released (not driven by U30)", "netlist_ok": pull_u33rst["ok"]},
    ]

    return {
        "mode": {
            "m2_m1_m0": mode_bits,
            "mode_name": mode_name,
            "m0": m0_src,
            "m1": m1_src,
            "m2": m2_src,
            "r10_value": nl.value("R10"),
            "status": "Meets" if mode_bits == "001" else "Gap",
        },
        "cfgbvs": {
            "u30_pin": "E7",
            "net": cfgbvs_net,
            "expected": "/3V3D",
            "status": "Meets" if cfgbvs_ok else "Gap",
        },
        "config_pullups": {
            "prog_b_ohm": r_progb,
            "prog_b_max_ohm": P.U30_PROGB_RPU_MAX_OHM,
            "init_b_ohm": r_initb,
            "init_b_max_ohm": P.U30_INITB_RPU_MAX_OHM,
            "fcs_b_ohm": r_fcsb,
            "fcs_b_max_ohm": P.U30_FCSB_RPU_MAX_OHM,
            "done_led_r_ohm": r_done_led,
            "done_int_rpu_ohm": P.U30_DONE_INT_RPU_OHM,
            "status": "Meets" if (r_progb <= P.U30_PROGB_RPU_MAX_OHM and r_initb <= P.U30_INITB_RPU_MAX_OHM and r_fcsb <= P.U30_FCSB_RPU_MAX_OHM) else "Gap",
        },
        "flash": {
            "ref": "U40",
            "mpn": u40_mpn,
            "size_mbit": int(P.W25Q128_SIZE_MBIT),
            "size_bytes": flash_bytes,
            "bitstream_bits": int(P.U30_BITSTREAM_BITS),
            "bitstream_bytes": bitstream_bytes,
            "capacity_ratio": round(flash_ratio, 2),
            "capacity_margin_pct": round(flash_margin_pct, 1),
            "bus_width": "x1 Master SPI (WP#/HOLD# tied hard to /3V3D; QE=1 fixed on -IQ -> do not enable x4)",
            "x1_only": u40_x1_only,
            "cclk_typ_mhz": cclk_typ_mhz,
            "cclk_max_mhz": cclk_max_mhz,
            "flash_max_mhz": P.W25Q128_FAST_READ_MHZ,
            "cclk_margin_mhz": round(cclk_margin_mhz, 2),
            "cclk_min_mhz": cclk_min_mhz,
            "config_time_typ_s": round(config_time_typ_s, 2),
            "config_time_worst_s": round(config_time_worst_s, 2),
            "status": "Meets" if (flash_bytes >= bitstream_bytes and cclk_max_mhz <= P.W25Q128_FAST_READ_MHZ) else "Gap",
        },
        "control_lines": control_lines,
        "jtag": {
            "channel": "FT2232H Channel B (BDBUS0..3 MPSSE; mutually exclusive with Channel A Sync 245 FIFO)",
            "paths": jtag_paths,
            "all_match": jtag_all_ok,
            "status": "Meets" if jtag_all_ok else "Gap",
        },
    }
