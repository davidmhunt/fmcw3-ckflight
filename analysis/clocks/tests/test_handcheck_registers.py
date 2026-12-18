"""brd-08 step 2, hand check of CLK-02 (register decode against the ADF4158 sheet).

Everything below is typed here from the datasheet equations (ADF4158 Rev. C: frequency-deviation step p26-27, charge-pump current p4/p23,
PFD limit p4) and read from the CSV words; nothing is taken from `analysis.clocks.models`. A second, plain test compares the hand numbers
with what the model publishes, to a stated tolerance.
"""
from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis.clocks.models import registers as REG  # noqa: E402

CSV = {r["chirp"]: r for r in csv.DictReader((ROOT / "spec/firmware/firmware_chirp_registers.csv").open())}
PFD_MAX_HZ = 32e6          # ADF4158 sheet p4: PFD frequency 32 MHz max (the sheet's own word for the limit)
RSET_OHM = 5490.0          # R1 on the schematic (U1 pin 23)
ICP_MAX_PER_RSET = 25.5    # ICPmax = 25.5 / RSET (volts), sheet p4/p23


def _hand(chirp: str, pfd_hz: float, r_counter: int) -> dict:
    w = {k: int(CSV[chirp][k], 16) for k in ("R0", "R2", "R3", "R4", "R5", "R6", "R7")}
    n = (w["R0"] >> 15) & 0xFFF
    code = (w["R2"] >> 24) & 0xF
    dev = (w["R5"] >> 3) & 0xFFFF
    off = (w["R5"] >> 19) & 0xF
    steps = (w["R6"] >> 3) & 0xFFFFF
    # the 40 MHz CSV words hold N for the 40 MHz PFD; at the lower PFD the same RF start needs N, R and the deviation re-scaled
    step_hz = dev * 2 ** off * pfd_hz / 2 ** 25
    return dict(w=w, n=n, code=code, dev=dev, off=off, steps=steps, step_hz=step_hz, sweep_hz=step_hz * steps,
                icp_ma=ICP_MAX_PER_RSET / RSET_OHM * (code + 1) / 16 * 1e3, csr=(w["R2"] >> 28) & 1, ramp_on=w["R0"] >> 31)


@pytest.mark.handcheck("CLK-02")
def test_hand_decode_of_the_asbuilt_words_and_the_pfd_limit():
    h = _hand("asbuilt", 40e6, 1)
    assert (h["n"], h["code"], h["dev"], h["off"], h["steps"]) == (130, 14, 20972, 3, 4000)
    assert h["ramp_on"] == 1 and h["csr"] == 1
    # RF start = INT x fPFD = 130 x 40 MHz = 5.2 GHz; sweep = step x steps = 800 MHz within 25 ppm; ramp = steps / fPFD = 100 us
    assert math.isclose(h["n"] * 40e6, 5.2e9)
    assert math.isclose(h["step_hz"], 200004.6, abs_tol=0.1)
    assert abs(h["sweep_hz"] / 800e6 - 1) < 25e-6
    assert math.isclose(h["steps"] / 40e6, 100e-6)
    # the delay word: 400 clocks of the 40 MHz PFD = 10 us
    assert math.isclose(((h["w"]["R7"] >> 3) & 0xFFF) / 40e6, 10e-6)
    # charge pump: code 14 is 15/16 of 25.5 / 5.49 k = 4.645 mA full scale, i.e. 4.355 mA
    assert math.isclose(h["icp_ma"], 4.3550, abs_tol=1e-3)
    # the PFD limit: 40 MHz is 8 MHz (25 %) over, 20 MHz is 12 MHz under
    assert 40e6 - PFD_MAX_HZ == 8e6 and 20e6 < PFD_MAX_HZ
    # cycle-slip reduction on needs the charge pump at its smallest code on the sheet's wording: code 14 is not 0, so that condition fails
    assert h["code"] != 0


@pytest.mark.handcheck("CLK-02")
def test_hand_20mhz_words():
    # at a 20 MHz PFD (R = 2): N = 5.2 GHz / 20 MHz = 260, steps = 100 us x 20 MHz = 2000, delay word = 10 us x 20 MHz = 200,
    # the step must be 800 MHz / 2000 = 400 kHz, so DEV x 2^off = 400e3 x 2^25 / 20e6 = 671 088.6 -> 20972 x 2^5 = 671 104
    assert math.isclose(5.2e9 / 20e6, 260) and math.isclose(100e-6 * 20e6, 2000) and math.isclose(10e-6 * 20e6, 200)
    want = 400e3 * 2 ** 25 / 20e6
    assert abs(20972 * 2 ** 5 / want - 1) < 3e-5
    assert math.isclose(20972 * 32 * 20e6 / 2 ** 25 * 2000, 800e6, rel_tol=25e-6)


def test_hand_decode_agrees_with_the_model():
    res = REG.analyse()
    f = res["cases"]["asbuilt@main"]["fields"]
    h = _hand("asbuilt", 40e6, 1)
    assert f["n"] == h["n"] and f["cp_code"] == h["code"]
    assert math.isclose(f["step_hz"], h["step_hz"], rel_tol=1e-9) and math.isclose(f["sweep_hz"], h["sweep_hz"], rel_tol=1e-9)
    icp = next(r for r in res["cases"]["asbuilt@main"]["rows"] if r["id"] == "icp")["value"]
    assert math.isclose(icp, h["icp_ma"], rel_tol=1e-6)
    f20 = res["cases"]["asbuilt@special"]["fields"]
    assert f20["n"] == 260 and math.isclose(f20["step_hz"], 20972 * 32 * 20e6 / 2 ** 25, rel_tol=1e-9)
