"""DIO-05: USB stream rate (U33 Sync 245 FIFO + firmware FSMs vs REQ-03), SD card CON1, and J2 header."""
from __future__ import annotations

import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import limits as LIM  # noqa: E402
from analysis._shared.parts import digital_io_parts as P
from . import common as C

BYTES_PER_SAMPLE_PAIR = 4  # 2 channels x 16-bit signed word (control.vhd:295)
AS_BUILT_SAMPLE_MSPS = 2.0  # 40 MSPS / 20 decimation (docs/firmware-asbuilt.md sec. 3)
AS_BUILT_RAMP_US = 100.0
AS_BUILT_GAP_US = 10.0
FPGA_SYS_CLK_MHZ = 40.0
# control.vhd lines 410-468: TX_READ_ADC_FIFO(1) + TX_WAIT_FIFO_DATA(1) + 4 bytes x [TX_PREP_BYTE(1)+TX_WRITE_BYTE(1)+TX_WAIT_USB_ACK(2)] = 18 clocks per 4-byte word
CTRL_CLKS_PER_WORD = 18
# usb_sync.vhd lines 306-353: TX_IDLE(1) + TX_READ_FIFO(1) + TX_ONE_CLOCK(1) + TX_ASSERT_WRITE(1) + TX_DEASSERT_WRITE(1) = 5 clocks per byte at 60 MHz
USB_CLKS_PER_BYTE = 5


def evaluate(nl: Any) -> dict[str, Any]:
    """Evaluate USB hardware vs firmware stream rates (2/5/8 MSPS), SD card CON1, and J2 header."""
    lim = LIM.load()
    req_5msps_mbs = float(lim["host_stream_min_mbyte_s"]["value"])        # 20.0 MB/s
    stretch_8msps_mbs = float(lim["host_stream_min_mbyte_s"]["value_goal"])  # 32.0 MB/s

    # Verify U33 Sync 245 FIFO wiring: CLKOUT (U33.32) -> U30.D13 (MRCC)
    clkout_net = nl.net("U33", "32")
    clkout_u30_pins = [p for r, p in nl.nets.get(clkout_net, []) if r == "U30"]
    sync_fifo_wired = ("D13" in clkout_u30_pins)

    # Every net joining U33 and U30 (the FIFO bus and the JTAG lines), read from the netlist for the connection picture
    u33_u30_nets = []
    for net, pins in sorted(nl.nets.items()):
        u33 = [p for r, p in pins if r == "U33"]
        u30 = [p for r, p in pins if r == "U30"]
        if u33 and u30 and net not in ("GND", "/3V3D"):
            u33_u30_nets.append({"net": net, "u33_pin": u33[0], "u30_pin": u30[0]})

    # Hardware ceiling (FT2232H Channel A Sync 245 FIFO, ds-ft2232h.pdf p.1 & p.26)
    hw_peak_mbs = P.FT2232H_SYNC_FIFO_MAX_MBS     # 40.0 MB/s
    hw_sust_mbs = P.FT2232H_SYNC_FIFO_SUST_MBS    # > 25.0 MB/s

    # Firmware state-machine ceilings (verified in spec/firmware/digital_io/{control,usb_sync}.vhd)
    ctrl_mbs = (FPGA_SYS_CLK_MHZ * BYTES_PER_SAMPLE_PAIR) / CTRL_CLKS_PER_WORD  # 40 * 4 / 18 = 8.889 MB/s
    usb_fsm_mbs = P.FT2232H_CLKOUT_MHZ / USB_CLKS_PER_BYTE                      # 60 / 5 = 12.000 MB/s
    fw_max_mbs = min(ctrl_mbs, usb_fsm_mbs)                                     # 8.889 MB/s

    # Stream demand at 2 MSPS (as-built), 5 MSPS (REQ-03), 8 MSPS (stretch)
    duty_asbuilt = AS_BUILT_RAMP_US / (AS_BUILT_RAMP_US + AS_BUILT_GAP_US)
    demand_2msps_cont_mbs = AS_BUILT_SAMPLE_MSPS * BYTES_PER_SAMPLE_PAIR        # 8.00 MB/s
    demand_2msps_pulsed_mbs = demand_2msps_cont_mbs * duty_asbuilt              # 7.27 MB/s

    margin_2msps_cont_mbs = fw_max_mbs - demand_2msps_cont_mbs
    margin_5msps_fw_mbs = fw_max_mbs - req_5msps_mbs
    margin_8msps_fw_mbs = fw_max_mbs - stretch_8msps_mbs
    margin_5msps_hw_mbs = hw_peak_mbs - req_5msps_mbs
    margin_8msps_hw_mbs = hw_peak_mbs - stretch_8msps_mbs

    # SD card interface (CON1): check pull-ups on netlist & firmware usage
    sd_nets = ["/fpga/SD_CMD", "/fpga/SD_DAT0", "/fpga/SD_DAT1", "/fpga/SD_DAT2", "/fpga/SD_DAT3", "/fpga/CARD_DETECT"]
    sd_pullups = {n: [r for r, _ in nl.nets.get(n, []) if r.startswith("R")] for n in sd_nets}
    sd_missing_pullups = [n for n, rs in sd_pullups.items() if not rs]
    top_text = C.TOP_VHD_PATH.read_text()
    # Ports declared on top_module.vhd:55-58, check whether any assignment drives SD_CLK or SD_CMD
    sd_driven_in_fw = ("SD_CLK <=" in top_text) or ("SD_CMD <=" in top_text)

    # J2 2x8 header: count GPIO, power, GND pins and check pinout.xdc status
    xdc = C.parse_xdc()
    j2_gpios = []
    j2_pwr = 0
    j2_gnd = 0
    for pin, net in sorted(nl.byref["J2"].items(), key=lambda kv: int(kv[0])):
        if net == "/3V3D":
            j2_pwr += 1
        elif net == "GND":
            j2_gnd += 1
        else:
            u30_pins = [p for r, p in nl.nets.get(net, []) if r == "U30"]
            u30_p = u30_pins[0] if u30_pins else ""
            x = xdc.get(u30_p, {})
            j2_gpios.append({
                "j2_pin": pin,
                "net": net,
                "u30_pin": u30_p,
                "xdc_commented": x.get("commented", True),
                "xdc_source": x.get("source", "unconstrained"),
            })

    return {
        "usb": {
            "sync_fifo_wired": sync_fifo_wired,
            "clkout_net": clkout_net,
            "u33_u30_nets": u33_u30_nets,
            "clkout_u30_pin": clkout_u30_pins[0] if clkout_u30_pins else "",
            "hw_peak_mbs": hw_peak_mbs,
            "hw_sust_mbs": hw_sust_mbs,
            "ctrl_clks_per_word": CTRL_CLKS_PER_WORD,
            "ctrl_mbs": round(ctrl_mbs, 3),
            "usb_clks_per_byte": USB_CLKS_PER_BYTE,
            "usb_fsm_mbs": round(usb_fsm_mbs, 3),
            "fw_max_mbs": round(fw_max_mbs, 3),
            "demand_2msps_cont_mbs": demand_2msps_cont_mbs,
            "demand_2msps_pulsed_mbs": round(demand_2msps_pulsed_mbs, 3),
            "req_5msps_mbs": req_5msps_mbs,
            "stretch_8msps_mbs": stretch_8msps_mbs,
            "margin_2msps_cont_mbs": round(margin_2msps_cont_mbs, 3),
            "margin_5msps_fw_mbs": round(margin_5msps_fw_mbs, 3),
            "margin_8msps_fw_mbs": round(margin_8msps_fw_mbs, 3),
            "margin_5msps_hw_mbs": round(margin_5msps_hw_mbs, 3),
            "margin_8msps_hw_mbs": round(margin_8msps_hw_mbs, 3),
            "hw_status": "Meets" if (sync_fifo_wired and margin_8msps_hw_mbs >= 0.0) else "Gap",
            "fw_2msps_status": "Meets" if margin_2msps_cont_mbs > 0.0 else "Gap",
            "fw_5msps_status": "Gap" if margin_5msps_fw_mbs < 0.0 else "Meets",
            "fw_8msps_status": "Gap" if margin_8msps_fw_mbs < 0.0 else "Meets",
            "finding": "IO4",
            "source_refs": [
                "spec/firmware/digital_io/control.vhd:410-468",
                "spec/firmware/digital_io/usb_sync.vhd:306-353",
                "spec/firmware/digital_io/pinout.xdc:4-5",
            ],
        },
        "sd_card": {
            "ref": "CON1",
            "mpn": nl.comps["CON1"]["mpn"],
            "mode_wired": "4-bit SD (SD_CLK, SD_CMD, SD_DAT0..3 on Bank 14; CARD_DETECT on Bank 15)",
            "pullups_present": len(sd_nets) - len(sd_missing_pullups),
            "pullups_expected": len(sd_nets),
            "missing_pullups": sd_missing_pullups,
            "driven_in_fw": sd_driven_in_fw,
            "finding": "IO5",
            "status": "Gap",
            "source_refs": [
                "spec/firmware/digital_io/pinout.xdc:83-89",
                "spec/firmware/digital_io/top_module.vhd:55-58",
            ],
        },
        "j2_header": {
            "ref": "J2",
            "mpn": nl.comps["J2"]["mpn"],
            "gpio_count": len(j2_gpios),
            "pwr_pins": j2_pwr,
            "gnd_pins": j2_gnd,
            "active_in_fw": sum(1 for g in j2_gpios if not g["xdc_commented"]),
            "gpios": j2_gpios,
            "status": "Information",
            "source_refs": ["spec/firmware/digital_io/pinout.xdc:67-79"],
        },
    }
