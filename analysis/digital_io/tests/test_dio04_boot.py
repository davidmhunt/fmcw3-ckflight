"""DIO-04 hand check: mode pins, CFGBVS, configuration pull-ups, flash U40 against the XC7A100T bitstream, and the JTAG path through U33.
Datasheet numbers are typed in with their pages and the netlist is read directly; nothing comes from `analysis.digital_io.models`."""
from __future__ import annotations

import json
import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import netlist as NL  # noqa: E402


def _ohm(v: str) -> float:
    return float(v[:-1]) * 1e3 if v.endswith("k") else float(v)


@pytest.mark.handcheck("DIO-04")
def test_dio04_mode_flash_and_jtag_by_hand():
    nl = NL.read()
    pin = lambda ref, p: nl.byref[ref][p]  # noqa: E731

    # 1. Mode pins M0 = U30.M9, M1 = M10, M2 = M11 (xc7a100tftg256pkg.txt). UG470 Table 2-1 (p.17): M[2:0] = 001 is Master SPI.
    m0, m1, m2 = pin("U30", "M9"), pin("U30", "M10"), pin("U30", "M11")
    assert (m0, m1, m2) == ("/fpga/M0", "/fpga/M1", "/fpga/M2")
    #   M0: R110 0 ohm to /3V3D -> 1;  M1: R114 0 ohm to GND -> 0;  M2: R115 0 ohm to GND -> 0, R10 (pull-up to /3V3D) not fitted
    assert nl.comps["R110"]["value"] == "0" and nl.byref["R110"]["1"] == "/3V3D" and nl.byref["R110"]["2"] == m0
    assert nl.comps["R114"]["value"] == "0" and nl.byref["R114"]["2"] == "GND" and nl.byref["R114"]["1"] == m1
    assert nl.comps["R115"]["value"] == "0" and nl.byref["R115"]["2"] == "GND" and nl.byref["R115"]["1"] == m2
    assert nl.comps["R10"]["value"] == "DNP"
    assert (0 << 2) | (0 << 1) | 1 == 0b001

    # 2. CFGBVS (U30.E7) must be High = VCCO_0 for a 3.3 V interface (UG470 Table 2-6, p.30); VCCO_0 is ball L6 and is /3V3D
    assert pin("U30", "E7") == pin("U30", "L6") == "/3V3D"

    # 3. Pull-ups <= 4.7 kohm to VCCO_0 for PROGRAM_B and INIT_B (UG470 Table 2-4, p.21), FCS_B to VCCO_14 (p.27);
    #    SW2 pulls PROG_B (U30.L9) to GND, INIT_B is U30.K10, SPI_CS is the flash chip select
    for ref, net_pin in (("R112", "L9"), ("R117", "K10")):
        assert nl.byref[ref]["1"] == "/3V3D" and nl.byref[ref]["2"] == pin("U30", net_pin)
        assert _ohm(nl.comps[ref]["value"]) <= 4700.0
    assert nl.byref["R118"]["2"] == pin("U40", "1") == "/fpga/SPI_CS" and nl.byref["R118"]["1"] == "/3V3D"
    assert _ohm(nl.comps["R118"]["value"]) <= 4700.0
    assert nl.byref["SW2"]["1"] == pin("U30", "L9") and nl.byref["SW2"]["2"] == "GND"
    # DONE is ball H10 (package file) and drives D2's cathode; the LED anode returns to /3V3D through R111 (1 kohm). DONE has its own
    # internal ~10 kohm pull-up (UG470 p.22), so no external pull-up is needed.
    assert pin("U30", "H10") == pin("D2", "1") and nl.byref["R111"]["1"] == "/3V3D"

    # 4. Flash U40 W25Q128JVPIQ: 128 Mbit (w25q128jv p.5) = 128 * 2^20 bits = 16 777 216 bytes.
    #    XC7A100T uncompressed bitstream 30 606 304 bits (UG470 Table 1-1, p.10) = 3 825 788 bytes.
    assert nl.comps["U40"]["mpn"] == "W25Q128JVPIQ"
    flash_bytes = 128 * 2**20 // 8
    bit_bytes = 30_606_304 // 8
    assert flash_bytes == 16_777_216 and bit_bytes == 3_825_788
    assert math.isclose(flash_bytes / bit_bytes, 4.386, abs_tol=1e-3)
    # /WP (pin 3) and /HOLD (pin 7) of the -IQ part are IO2 and IO3 (QE = 1 factory fixed, p.17): tied to /3V3D, only x1 is used.
    assert pin("U40", "3") == pin("U40", "7") == "/3V3D"
    #    wiring: CS 1, DO 2, CLK 6, DI 5 to the SPI_* nets on U30 bank 14 (the SPI nets reach U30)
    for p, net in (("1", "/fpga/SPI_CS"), ("2", "/fpga/SPI_MISO"), ("5", "/fpga/SPI_MOSI"), ("6", "/fpga/SPI_CLK")):
        assert pin("U40", p) == net
        assert any(r == "U30" for r, _ in nl.nets[net])

    # 5. CCLK: FMCCK_START 3 MHz typ, +-50 % (DS181 Table 66, p.58) -> 1.5 .. 4.5 MHz against the flash Fast Read limit 133 MHz (p.65)
    cclk_max = 3.0 * 1.5
    cclk_min = 3.0 * 0.5
    assert cclk_max == 4.5 and 133.0 - cclk_max == 128.5
    #    x1 serial: one bit per CCLK
    t_typ = 30_606_304 / 3.0e6
    t_worst = 30_606_304 / (cclk_min * 1e6)
    assert math.isclose(t_typ, 10.202, abs_tol=1e-3) and math.isclose(t_worst, 20.404, abs_tol=1e-3)

    # 6. JTAG: U33 channel B BDBUS0 = TCK (pin 38), BDBUS1 = TDI (39), BDBUS2 = TDO (40), BDBUS3 = TMS (41) in MPSSE (FT2232H Table 3.9, p.14);
    #    TCK L7, TDI N7, TDO N8, TMS M7 on U30. TCK, TDI and TMS go through a 33 ohm series resistor, then the solder jumper.
    chain = (
        ("TCK", "L7", "38", "R84", "JP4"),
        ("TDI", "N7", "39", "R88", "JP3"),
        ("TDO", "N8", "40", None, "JP2"),
        ("TMS", "M7", "41", "R85", "JP1"),
    )
    for sig, u30p, u33p, rser, jp in chain:
        u30_net = pin("U30", u30p)
        assert u30_net == f"/fpga/{sig}"
        assert nl.byref[jp]["1"] == u30_net                       # jumper pad 1 on the U30 side
        ft_net = nl.byref[jp]["2"]
        assert ft_net == f"/fpga/FT_{sig}"
        if rser:
            assert _ohm(nl.comps[rser]["value"]) == 33.0
            assert nl.byref[rser]["1"] == ft_net and nl.byref[rser]["2"] == pin("U33", u33p)
        else:
            assert pin("U33", u33p) == ft_net                      # TDO is U30's output: no series resistor
        assert nl.comps[jp]["value"] == "SolderJumper_2_Bridged"

    # 7. the survey agrees
    b = json.loads((ROOT / "analysis/digital_io/sim/survey.json").read_text())["boot"]
    assert b["mode"]["m2_m1_m0"] == "001" and b["cfgbvs"]["net"] == "/3V3D" and b["jtag"]["all_match"]
    assert b["flash"]["size_bytes"] == flash_bytes and b["flash"]["bitstream_bytes"] == bit_bytes
    assert math.isclose(b["flash"]["cclk_max_mhz"], cclk_max) and math.isclose(b["flash"]["config_time_typ_s"], t_typ, abs_tol=0.01)
    assert math.isclose(b["flash"]["config_time_worst_s"], t_worst, abs_tol=0.01)
