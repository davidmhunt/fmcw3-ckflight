"""DIO-05 hand check: USB stream rate against REQ-03, the SD socket CON1 and the header J2. Datasheet numbers are typed in with their pages;
the netlist, the firmware extracts and `spec/limits.yaml` are read directly; nothing comes from `analysis.digital_io.models`."""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import netlist as NL  # noqa: E402

FW = ROOT / "spec/firmware/digital_io"


def _states(text: str, first: int, last: int) -> list[str]:
    return re.findall(r"^\s*when (TX_\w+) =>", "\n".join(text.splitlines()[first - 1:last]), flags=re.M)


@pytest.mark.handcheck("DIO-05")
def test_dio05_usb_rate_sd_and_j2_by_hand():
    nl = NL.read()
    ctl = (FW / "control.vhd").read_text()
    usb = (FW / "usb_sync.vhd").read_text()

    # 1. wiring: U33 pin 32 (ACBUS5 = CLKOUT in Sync 245 FIFO mode, FT2232H p.12) goes to U30.D13 (MRCC), which the XDC calls usb_clk at 60 MHz
    assert nl.byref["U33"]["32"] == nl.byref["U30"]["D13"] == "/fpga/CLKOUT"
    xdc = (FW / "pinout.xdc").read_text().splitlines()
    assert "D13" in xdc[3] and "usb_clk" in xdc[3] and "16.667" in xdc[4]
    assert math.isclose(1000.0 / 16.667, 60.0, abs_tol=0.01)

    # 2. hardware ceiling: Sync 245 FIFO "up to 40 Mbytes/Sec" (FT2232H p.1), "greater than 25 Mbytes/second" sustained (p.26)
    hw_peak, hw_sust = 40.0, 25.0

    # 3. requirement: 4 bytes per sample pair (2 channels x 16 bit; control.vhd:295 packs adc_data_a & adc_data_b into one 32-bit word)
    assert "adc_data_a & adc_data_b" in ctl.splitlines()[294]
    lim = {r["id"]: r for r in yaml.safe_load((ROOT / "spec/limits.yaml").read_text())["limits"]}["host_stream_min_mbyte_s"]
    req5, req8 = 4 * 5.0, 4 * 8.0
    assert (req5, req8) == (float(lim["value"]), float(lim["value_goal"])) == (20.0, 32.0)

    # 4. firmware: control.vhd TX FSM per 4-byte word = READ_ADC_FIFO 1 + WAIT_FIFO_DATA 1 + 4 x (PREP_BYTE 1 + WRITE_BYTE 1 + WAIT_USB_ACK 2) = 18 clocks at 40 MHz.
    #    The 2 in WAIT_USB_ACK: usb_tx_wr_en is registered in TX_WRITE_BYTE (control.vhd:447) and cleared next clock (:375), the FIFO's wr_ack follows one clock after wr_en.
    seq = _states(ctl, 401, 470)
    assert seq == ["TX_CHECK_CMD", "TX_READ_ADC_FIFO", "TX_WAIT_FIFO_DATA", "TX_PREP_BYTE", "TX_WRITE_BYTE", "TX_WAIT_USB_ACK"]
    assert "usb_tx_wr_en <= '1'" in ctl.splitlines()[446] and "usb_tx_wr_en     <= '0'" in ctl.splitlines()[374]
    clks_per_word = 1 + 1 + 4 * (1 + 1 + 2)
    assert clks_per_word == 18
    ctrl = 40.0 * 4 / clks_per_word
    assert math.isclose(ctrl, 8.889, abs_tol=5e-4)
    #    usb_sync.vhd TX FSM per byte at 60 MHz: TX_IDLE, TX_READ_FIFO, TX_ONE_CLOCK, TX_ASSERT_WRITE, TX_DEASSERT_WRITE = 5 clocks
    useq = _states(usb, 307, 353)
    assert useq == ["TX_IDLE", "TX_READ_FIFO", "TX_ONE_CLOCK", "TX_ASSERT_WRITE", "TX_DEASSERT_WRITE"]
    usbfsm = 60.0 / len(useq)
    assert math.isclose(usbfsm, 12.0)
    fw = min(ctrl, usbfsm)
    assert math.isclose(fw, 8.889, abs_tol=5e-4)

    # 5. verdicts: as built 2 MSPS = 8.00 MB/s continuous, 7.27 MB/s with the 100 us ramp / 10 us gap duty
    d2 = 2.0 * 4
    assert d2 == 8.0 and math.isclose(d2 * 100.0 / 110.0, 7.273, abs_tol=5e-4)
    assert fw > d2 and math.isclose(fw - d2, 0.889, abs_tol=5e-4)            # meets 2 MSPS by 0.89 MB/s
    assert math.isclose(fw - req5, -11.111, abs_tol=5e-4)                    # 5 MSPS: short by 11.11 MB/s
    assert math.isclose(fw - req8, -23.111, abs_tol=5e-4)                    # 8 MSPS: short by 23.11 MB/s
    assert hw_peak - req5 == 20.0 and hw_peak - req8 == 8.0                  # the FT2232H peak covers both, the stated sustained 25 only the 5 MSPS
    assert hw_sust > req5 and hw_sust < req8

    # 6. SD socket CON1: 4-bit data on U30 N16, M16, R16, R15, CMD P16, CLK N14, card detect H16 (XDC lines 83-89), VDD from /3V3D,
    #    and no resistor on any of the six signal nets except CLK (an output)
    sd = {"/fpga/SD_DAT0": ("7", "N16"), "/fpga/SD_DAT1": ("8", "M16"), "/fpga/SD_DAT2": ("1", "R16"), "/fpga/SD_DAT3": ("2", "R15"),
          "/fpga/SD_CMD": ("3", "P16"), "/fpga/SD_CLK": ("5", "N14"), "/fpga/CARD_DETECT": ("9", "H16")}
    for net, (c, u) in sd.items():
        assert sorted(nl.nets[net]) == sorted([("CON1", c), ("U30", u)])    # only two members: no pull-up, no series part, no ESD part
        assert any(f"PACKAGE_PIN {u} " in line and "PULLUP" not in line for line in xdc[82:89])
    assert nl.byref["CON1"]["4"] == "/3V3D"
    top = (FW / "top_module.vhd").read_text()
    assert "SD_CLK <=" not in top and "SD_CMD <=" not in top and "SD_DATA <=" not in top   # ports only: no SD HDL in the repo extract
    assert not (FW / "sd.vhd").exists()
    # the FPGA's own pull-up (DS181 p.3 IIN... 90..330 uA at 3.3 V) is the 10..37 kohm an SD host needs only if the XDC enables it
    assert math.isclose(3.3 / 330e-6, 10000.0, rel_tol=1e-9) and math.isclose(3.3 / 90e-6, 36666.7, abs_tol=0.1)

    # 7. J2: 16 pins = 12 GPIO + 2 x /3V3D + 2 x GND, all twelve GPIO lines commented out in the XDC (lines 67-79)
    kinds = [nl.byref["J2"][str(i)] for i in range(1, 17)]
    assert sum(k == "/3V3D" for k in kinds) == 2 and sum(k == "GND" for k in kinds) == 2 and sum(k.startswith("/fpga/PIN") for k in kinds) == 12
    balls = {"PIN1": "C11", "PIN2": "B10", "PIN3": "A9", "PIN4": "C12", "PIN5": "B9", "PIN6": "A8", "PIN7": "B7", "PIN8": "A5", "PIN9": "A4",
             "PIN10": "A7", "PIN11": "B5", "PIN12": "A3"}
    for n, ball in balls.items():
        assert nl.byref["U30"][ball] == f"/fpga/{n}"
        assert any(line.startswith("#") and f"PACKAGE_PIN {ball} " in line for line in xdc[66:79])
    assert not any(not line.startswith("#") and "PACKAGE_PIN" in line and any(f" {b} " in line for b in balls.values()) for line in xdc)

    # 8. the survey agrees
    t = json.loads((ROOT / "analysis/digital_io/sim/survey.json").read_text())["throughput"]
    assert math.isclose(t["usb"]["fw_max_mbs"], fw, abs_tol=1e-3) and math.isclose(t["usb"]["ctrl_mbs"], ctrl, abs_tol=1e-3)
    assert t["sd_card"]["pullups_present"] == 0 and t["j2_header"]["gpio_count"] == 12 and t["j2_header"]["active_in_fw"] == 0
