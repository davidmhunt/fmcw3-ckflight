"""Step 7 (IFA-09): gain and phase match of RX1 and RX2 from component tolerances, and the match and crosstalk of U45 and the LTC2292.
The hand check does not import the model; it takes the sheet figures and a first-order phase sensitivity done by hand."""
from __future__ import annotations

import json
import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SURVEY = ROOT / "analysis/if_adc/sim/survey.json"


def _row(rid):
    return json.loads(SURVEY.read_text())["rows"][rid]


@pytest.mark.handcheck("IFA-09")
def test_hand_arithmetic_of_the_match():
    # converter: 0.3 %FS gain match is 20 log10(1.003) dB; 2 mV offset match is 4.1 LSB of 0.488 mV; crosstalk -110 dB (ltc2292 p2, p3)
    assert _row("ifa09_u8_gain")["typ"] == pytest.approx(20 * math.log10(1.003), abs=1e-6)
    assert _row("ifa09_u8_offset")["typ"] == 2.0 and 2.0 / (2000.0 / 4096) == pytest.approx(4.096, abs=1e-3)
    assert _row("ifa09_u8_xtalk")["typ"] == -110.0
    # U45 offset match: 100 uV and 0.1 uA through 10 k typical, 600 uV and 0.9 uA maximum (lt6232 p3); the 10 nF capacitors block DC so the noise gain is 1
    assert _row("ifa09_u45_offset")["typ"] == pytest.approx((100e-6 + 0.1e-6 * 10e3) * 1e3, abs=1e-6)
    assert _row("ifa09_u45_offset")["worst"] == pytest.approx((600e-6 + 0.9e-6 * 10e3) * 1e3, abs=1e-6)
    # crosstalk of the amplifier is above the converter's: -85 dB at 100 kHz against -110 dB (curve, lt6232 p12)
    assert _row("ifa09_u45_xtalk")["worst"] == -85.0 and _row("ifa09_u45_xtalk")["status"] == "Above reference floor"
    # phase of the match, a scale: one 2.2 uH inductor 20 % high in a 50 ohm leg moves the phase by atan(1.2 x) - atan(x) with x = w L / R = 0.55 at 2 MHz, 4.6 degrees;
    # the match adds the other parts and the other channel's, so it is several times that
    x = 2 * math.pi * 2e6 * 2.2e-6 / 50.0
    d = math.degrees(math.atan(1.2 * x) - math.atan(x))
    assert d == pytest.approx(4.6, abs=0.1)
    got = _row("ifa09_phase_match_2m")
    assert got["worst"] > 2 * d and got["status"] == "Above reference floor"      # the two channels' sum of 36 tolerances exceeds the one-inductor bound
    assert got["worst"] > _row("ifa09_phase_match_1m")["worst"] > _row("ifa09_phase_match_100k")["worst"]
    assert _row("ifa09_gain_match_2m")["worst"] > _row("ifa09_gain_match_100k")["worst"]


def test_model_search_agrees_with_a_direct_solve():
    import numpy as np
    from analysis.if_adc.models import if_network as IF
    from analysis.if_adc.models import matching as MT
    c1, c2 = IF.build("RX1"), IF.build("RX2")
    f = np.array([1e6])
    P = MT.params(240.0)
    nom = MT.diff(c1, c2, P, P, f)[0]
    assert abs(nom) < 1e-9                                  # the two channels carry identical nominal parts
    s1 = MT.sensitivities(c1, P, f)
    a, b = MT.worst_signs(s1, MT.sensitivities(c2, P, f), 0, "im")
    d = MT.diff(MT.with_signs(c1, a), MT.with_signs(c2, b), P, P, f)[0]
    lin = sum(abs(v.imag[0]) for v in s1.values()) * 2
    assert abs(d.imag) == pytest.approx(lin, rel=0.05)
    assert len(MT.part_list(c1)) == 18
    assert MT.adc_match()["gain_db"] == pytest.approx(20 * math.log10(1.003))
    assert MT.u45_match(10e3)["typ_mv"] == pytest.approx(1.1)
    # a channel with one part moved is not the same as the other: the sign convention
    c1s = MT.with_signs(c1, {"L14": 1})
    assert abs(MT.diff(c1s, c2, P, P, f)[0]) > 1e-4
