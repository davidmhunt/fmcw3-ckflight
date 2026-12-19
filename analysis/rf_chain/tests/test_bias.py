"""RFC-02 and RFC-06 hand checks: PA supply, pin 9, IF pull-ups and resistor power by arithmetic from the netlist and sheets."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from analysis._shared import netlist as NL
from analysis.rf_chain.tests import _hand as H


def derate(t_c: float) -> float:
    return 62.5 if t_c <= 70 else max(0.0, 62.5 * (155 - t_c) / 85)


@pytest.mark.handcheck("RFC-02")
def test_rfc02_pa_supply_pin9_and_detector_by_hand():
    nl = NL.read()
    r302 = float(nl.value("R302"))
    assert r302 == 27.0
    # VCC1 at the 5 V rail minimum (power.yaml 4.70 V) with 40 mA in the first stage (assumed placeholder): 4.70 - 0.040 x 27 x 1.01 = 3.61 V (R302 +1 %, 7th code F)
    assert abs(H.rows()["pa_vcc1"]["worst"] - (4.699967 - 0.040 * r302 * 1.01)) < 0.01      # R302 at +1 % (F, UNI-ROYAL part-number system)
    # pin 9: the net holds only the 10 uF, the 220 pF and (through the 220 pF) a resistor to ground: no supply
    members = {r for r, _ in nl.nets[nl.byref["U14"]["9"]]}
    assert members == {"U14", "C306", "C307"}
    assert nl.byref["U14"]["18"] == nl.byref["U14"]["19"] == nl.byref["FB4"]["2"]
    # detector: 0.68 V at 22 dBm (QPA9501 p2) against the XADC 0 to 1 V unipolar range (DS181 p57); the 27.4 k shunt R304 with R18 0 ohm in series
    assert nl.value("R304") == "27.4k" and float(nl.value("R18")) == 0.0
    assert H.rows()["pa_detector"]["limit"] == 1.0
    # Vdet vs Pout, QPA9501 p5 (5855 MHz trace read from the rendered page): 0.583 V at 20 dBm, 0.65 V at 22 dBm, 0.98 V at 28 dBm (the plot's end). Typical: the PA's typical
    # output (tx_power_pa_out typical) between the 20 and 22 dBm points; worst: the highest PA output (33 dBm in the P1dB estimate) is beyond the plot, so the 28 dBm reading, a floor.
    p_typ = H.rows()["tx_power_pa_out"]["typ"]
    assert 20.0 < p_typ < 22.0
    assert abs(H.rows()["pa_detector"]["typ"] - (0.583 + (0.65 - 0.583) * (p_typ - 20.0) / 2.0)) < 0.01
    assert abs(H.rows()["pa_detector"]["worst"] - 0.98) < 1e-6 and H.rows()["pa_detector"]["out_of_range"]
    assert H.rows()["pa_detector"]["status"] in ("Marginal", "Gap")
    # supply maximum: 5.318 V against 5.5 V is 3.3 % margin (under 10 %: flagged)
    assert abs(H.rows()["pa_supply_max"]["margin"] - (5.5 - 5.317923)) < 0.01


@pytest.mark.handcheck("RFC-06")
def test_rfc06_pullups_and_resistor_power_by_hand():
    nl = NL.read()
    r = float(nl.value("R51"))
    assert r == 49.9 and nl.byref["R51"]["2"] == "/mixer/5VF"
    i = 0.045                                                             # A-IF: 45 mA a leg
    assert abs(H.rows()["if_pullup_v"]["worst"] - (4.645967 - i * r)) < 0.01      # 5VF minimum 4.646 V less 2.245 V
    p = i * i * r * 1e3
    assert abs(p - 101.05) < 0.1 and abs(H.rows()["pullup_power_vented"]["typ"] - p) < 0.1
    # rating at the part's local temperature (thermal.yaml R51: 84.4 C vented, 246 C hot): 62.5 x (155 - 84.41)/85 = 51.9 mW; zero above 155 C
    assert abs(H.rows()["pullup_power_vented"]["limit"] - derate(84.41)) < 0.1
    assert H.rows()["pullup_power_hot"]["limit"] == 0.0 and derate(246.27) == 0.0
    # R302: 40 mA x 27 ohm: 43.2 mW against 38.5 mW at 102.6 C
    assert abs(H.rows()["r302_power_vented"]["worst"] - 0.040 ** 2 * 27 * 1e3) < 0.1
    assert abs(H.rows()["r302_power_vented"]["limit"] - derate(102.62)) < 0.1
