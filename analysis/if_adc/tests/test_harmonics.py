"""Step 8 (IFA-08): harmonics of the TX-leakage beat in U45 and the converter. The hand check does not import the model."""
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
C = 299792458.0


def _row(rid):
    return json.loads(SURVEY.read_text())["rows"][rid]


@pytest.mark.handcheck("IFA-08")
def test_hand_arithmetic_of_the_harmonics():
    # the converter: harmonic at -SFDR for a full-scale carrier, so over its bin floor by (-90 - floor) and the carrier that makes it 13 dB over is 13 - that
    snr_u8 = _row("ifa08_harm_u8_snr")["typ"]
    assert _row("ifa08_harm_u8_carrier")["typ"] == pytest.approx(13.0 - snr_u8, abs=1e-6)
    snr_u8w = _row("ifa08_harm_u8_snr")["worst"]
    assert _row("ifa08_harm_u8_carrier")["worst"] == pytest.approx(13.0 - snr_u8w, abs=1e-6)
    # U45's 2nd harmonic at full scale: -80 dBc at the sheet's 2 Vp-p, one leg is 6.02 dB under it, so -80 - 6.02 = -86.02 dBFS; over the bin floor by `snr`
    bin2 = -86.02 - _row("ifa08_harm_u45_snr")["typ"]
    assert -75.0 < bin2 < -55.0                                           # a bin floor of -63 dBFS: -104 dBFS/Hz + 40 dB (10 kHz bin) + 1.76 dB
    carrier_k2 = (bin2 + 13.0 + 80.0 + 6.0206) / 2                       # C + dbc + (C - 6.02) = floor + 13
    assert _row("ifa08_harm_u45_carrier")["typ"] <= carrier_k2 + 1e-6
    assert _row("ifa08_harm_u45_carrier")["typ"] > 0.0
    # the false target: twice the leakage's range, c f_b / (2 S) with the as-built 800 MHz in 100 us and the 8005.5 Hz beat
    leak = C * 8005.5 / (2 * 8e12)
    assert _row("ifa08_false_range")["typ"] == pytest.approx(2 * leak, rel=1e-3)
    assert _row("ifa08_false_range")["worst"] == pytest.approx(2 * C * 80055.4 / (2 * 8e12), rel=1e-3)
    # the sweep of noise: a 10 kHz bin is 40 dB over the 1 Hz density
    assert 10 * math.log10(1 / 100e-6) == pytest.approx(40.0)


def test_model_functions():
    from analysis.if_adc.models import harmonics as HM
    assert HM.u45_harmonic_dbfs(0.0, 2, "typ") == pytest.approx(-80.0 - 6.0206, abs=1e-3)
    assert HM.u45_harmonic_dbfs(0.0, 3, "typ") == pytest.approx(-85.0 - 12.0412, abs=1e-3)
    assert HM.u45_harmonic_dbfs(-10.0, 3, "typ") == pytest.approx(-10.0 - 85.0 + 2 * (-16.0206), abs=1e-3)     # HD3 falls 2 dB per dB of carrier
    assert HM.u8_harmonic_dbfs(-3.0, 90.0) == -93.0
    c = HM.u45_carrier_for(13.0, -62.0, 3, "typ")
    assert HM.u45_harmonic_dbfs(c, 3, "typ") == pytest.approx(-62.0 + 13.0, abs=1e-6)
    assert HM.u8_carrier_for(13.0, -62.0, 90.0) == pytest.approx(41.0)
    assert HM.interp_curve([1.0, 3.0], [0.0, 10.0], 2.0) == 5.0
    assert HM.false_target(8000.0, 3, 8e12)["range_m"] == pytest.approx(3 * HM.false_target(8000.0, 1, 8e12)["range_m"])
    assert HM.bin_floor_dbfs(-100.0, 1e-4) == pytest.approx(-100.0 + 40.0 + 1.76, abs=0.01)
