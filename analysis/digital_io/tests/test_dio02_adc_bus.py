"""DIO-02 hand check: ADC bus levels, DDR setup and hold, channel order. Datasheet numbers are typed in with their pages and the
netlist and firmware are read directly; nothing comes from `analysis.digital_io.models`."""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import netlist as NL  # noqa: E402


@pytest.mark.handcheck("DIO-02")
def test_dio02_levels_ddr_timing_and_channel_order_by_hand():
    # --- levels: LTC2292 p.4 (OVDD = 3 V) VOH >= 2.7 V at -200 uA, VOL <= 0.4 V at 1.6 mA;
    #     XC7A100T LVCMOS33 DS181 p.9: VIH >= 2.0 V, VIL <= 0.8 V
    assert math.isclose(2.7 - 2.0, 0.700, abs_tol=1e-9)       # high-level margin 700 mV
    assert math.isclose(0.8 - 0.4, 0.400, abs_tol=1e-9)       # low-level margin 400 mV
    # U8 OVDD is /3V3D (3.366 V max); U30 VIN rec max = VCCO(min) + 0.20 V (DS181 p.2) -> +68 mV
    assert math.isclose((3.234 + 0.20 - 3.366) * 1000, 68.0, abs_tol=1e-6)

    # --- timing at 40 MHz. DDR: Ch A launched by CLK rising and captured on falling, Ch B launched by falling, captured on rising.
    half = 1000.0 / 40.0 / 2.0                                  # 12.5 ns
    td_min, td_typ, td_max = 1.4, 2.7, 5.4                      # LTC2292 p.5 tD = tMD, CL = 5 pF
    su, hold_pin = 3.36, -0.62                                  # DS181 Table 45 p.46, XC7A100T -1 with MMCM (SSTL15 reference)
    tiopi_adj = 1.41 - 0.75                                     # DS181 pp.17-18 TIOPI LVCMOS33 vs SSTL15_S, -1: data pin is slower
    tiockd = 0.33                                               # DS181 Table 21 p.23 ILOGIC hold (-1)
    pl133_skew = 0.250                                          # pl133-37 p.3 output-to-output skew max, all outputs equally loaded
    skew = 0.120 + pl133_skew                                   # DS181 Table 49 p.49 TPKGSKEW (FTG256) + PL133-37 skew
    # clock-path trace delta from routed copper read straight from the board file (segments only; these four nets have no arcs)
    pcb = (ROOT / "kicad/fmcw3.kicad_pcb").read_text()

    def routed(net):
        tot = 0.0
        for m in re.finditer(r'\(segment\s+\(start\s+(\S+)\s+(\S+)\)\s+\(end\s+(\S+)\s+(\S+)\).*?\(net\s+"([^"]*)"\)', pcb, re.S):
            if m[5] == net:
                tot += math.hypot(float(m[3]) - float(m[1]), float(m[4]) - float(m[2]))
        return tot
    adc_mm = routed("Net-(U6-CLK2)") + routed("/ADC_CLK")      # CLK2 -> U8 (about 4.5 + 42.0 mm)
    fpga_mm = routed("Net-(U6-CLK0)") + routed("/FPGA_CLK")    # CLK0 -> U30 (about 4.1 + 13.1 mm)
    delta_mm = adc_mm - fpga_mm
    assert 28.0 < delta_mm < 30.5                                # about 29.2 mm longer
    trace_delay = delta_mm * 7.0 / 1000.0                       # setup: 7.0 ps/mm stripline (named assumption)
    trace_credit = delta_mm * 5.6 / 1000.0                      # hold: 5.6 ps/mm microstrip (named assumption)
    data_mm = max(routed(f"/fpga/D{i}") for i in range(12))      # longest data net U8 -> U30 (9.7 to 14.9 mm routed)
    assert 14.0 < data_mm < 15.5
    data_flight = data_mm * 7.0 / 1000.0                        # setup only: longest net at 7.0 ps/mm; hold takes no credit (conservative)
    skew_setup = skew + trace_delay + data_flight
    setup_typ = half - td_typ - su - tiopi_adj
    setup_worst = half - td_max - su - tiopi_adj - skew_setup
    hold_iob_worst = td_min - tiockd - skew + trace_credit
    hold_mmcm_worst = td_min - hold_pin - skew + trace_credit
    assert math.isclose(setup_typ, 5.78, abs_tol=1e-9)
    assert math.isclose(setup_worst, 2.71 - trace_delay - data_flight, abs_tol=1e-9)
    assert 2.3 < setup_worst < 2.5                               # about 2.40 ns, still Meets (> 0)
    assert 0.80 < hold_iob_worst < 0.95                          # better than the 0.70 ns without the trace term
    assert hold_mmcm_worst > 1.65
    # a clock duty cycle of 40/60 takes 10 % off the 12.5 ns half period and setup stays positive
    assert setup_worst - 0.1 * half > 1.0

    sv = json.loads((ROOT / "analysis/digital_io/sim/survey.json").read_text())["adc_bus"]["timing"]
    for key, val in (("setup_typ_ns", setup_typ), ("setup_worst_ns", setup_worst),
                     ("hold_iob_worst_ns", hold_iob_worst), ("hold_mmcm_worst_ns", hold_mmcm_worst)):
        assert math.isclose(sv[key], val, abs_tol=1e-3), key

    # --- bus order from the netlist: /fpga/Dn on U8 pin DAn (LTC2292 pin table) and on U30 at the XDC ball of adc_data[n]
    nl = NL.read()
    da_pin = {0: "43", 1: "44", 2: "45", 3: "46", 4: "47", 5: "48", 6: "51", 7: "52", 8: "53", 9: "54", 10: "55", 11: "56"}
    xdc = {}
    for line in (ROOT / "spec/firmware/digital_io/pinout.xdc").read_text().splitlines():
        m = re.match(r"\s*set_property.*PACKAGE_PIN\s+(\w+).*get_ports\s+\{\s*adc_data\[(\d+)\]", line)
        if m:
            xdc[int(m[2])] = m[1]
    assert sorted(xdc) == list(range(12))
    for n in range(12):
        net = f"/fpga/D{n}"
        assert ("U8", da_pin[n]) in nl.nets[net]
        assert ("U30", xdc[n]) in nl.nets[net]

    # --- channel order. Netlist: RX2 (/ADC2) reaches AINA (U8 pins 1, 2), RX1 (/ADC1) reaches AINB (U8 pins 16, 15).
    assert nl.net("R97", "2") == "/ADC2+" and nl.net("R97", "1") == nl.net("U8", "1")
    assert nl.net("R100", "2") == "/ADC1+" and nl.net("R100", "1") == nl.net("U8", "16")
    # LTC2292 MUX pin text: MUX high puts Ch A on DA0-11, MUX low puts Ch B there. With MUX = CLK, Ch A is on the bus while CLK
    # is high (launched by the rising edge, captured by the FALLING edge) and Ch B while CLK is low (captured by the RISING edge).
    # So the falling-edge register holds RX2 and the rising-edge register holds RX1.
    adc = (ROOT / "spec/firmware/digital_io/adc.vhd").read_text().splitlines()
    assert "rising_edge(clk)" in adc[54] and "data_a_buffer <= adc_data" in adc[55]       # lines 55-56
    assert "falling_edge(clk)" in adc[62] and "data_b_buffer <= adc_data" in adc[63]      # lines 63-64
    assert "fir1_data_in" in adc[98] and "data_b_buffer" in adc[98]     # line 99: falling-edge data (RX2) -> fir1 -> data_a
    assert "fir2_data_in" in adc[99] and "data_a_buffer" in adc[99]     # line 100: rising-edge data (RX1) -> fir2 -> data_b
    ctl = (ROOT / "spec/firmware/digital_io/control.vhd").read_text().splitlines()
    assert "adc_data_a & adc_data_b" in ctl[294]                         # line 295: data_a is the high half of the USB word
    # the HDL comments call the rising-edge channel 1 and the falling-edge channel 2 (adc.vhd:52, 60); the hardware says the opposite
    assert "Channel 1 sample on rising" in adc[51] and "channel 2 sample on falling" in adc[59]
