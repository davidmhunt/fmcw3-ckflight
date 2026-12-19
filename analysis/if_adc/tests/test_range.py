"""Step 8 (IFA-07): the thermal-noise range of the planning chirp. The hand check does not import the model; it does the radar equation and the alias limit by hand."""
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


@pytest.mark.handcheck("IFA-07")
def test_hand_arithmetic_of_the_range():
    slope = 300e6 / 1e-3                                    # the planning chirp of spec/targets.yaml
    alias = C * 1e6 / (2 * slope)                           # beat at the as-built output Nyquist frequency, 1 MHz
    assert _row("ifa07_alias_range")["typ"] == pytest.approx(alias, rel=1e-6) and alias == pytest.approx(499.65, abs=0.01)
    # the radar equation at 500 m: 20.767 dBm, two 18 dBi antennas, 5.75 GHz, 1 m^2
    lam = C / 5.75e9
    pr = 20.767 + 36.0 + 20 * math.log10(lam) - 30 * math.log10(4 * math.pi) - 40 * math.log10(alias)
    assert pr == pytest.approx(-109.8, abs=0.1)
    # the echo falls 12 dB per doubling of range in power (R^-4 is 12.04 dB): the SNR at the alias limit against the detection SNR of 13 dB
    # sets how far inside it the thermal range sits, to the slope of the floor
    r_thermal, snr = _row("ifa07_range_thermal")["typ"], _row("ifa07_snr_at_alias")["typ"]
    fall = 40 * math.log10(alias / r_thermal)
    assert 13.0 - snr == pytest.approx(fall, abs=0.5)
    assert r_thermal < alias and _row("ifa07_range_ideal")["typ"] == pytest.approx(alias, rel=1e-6)      # the ideal decimator reaches the alias limit
    # the low TX power case (6.993 dBm) is 13.77 dB under the typical: at R^-4 that is a factor 10^(13.774 / 40) = 2.2 in range at most (the floor is worse too)
    assert _row("ifa07_range_thermal")["worst"] < r_thermal / 10 ** (13.774 / 40) * 1.05
    # the Hann window: noise bandwidth 1.5 bins is 1.76 dB, in the losses
    assert 10 * math.log10(1.5) == pytest.approx(1.76, abs=0.01)
    assert _row("ifa07_range_thermal")["placeholder"] is True and _row("ifa07_range_thermal")["finding"] == "I10"


def test_model_functions():
    import numpy as np
    from analysis.if_adc.models import range as RG
    w = RG.window_losses_db()
    assert w["enbw_db"] == pytest.approx(10 * math.log10(1.5), abs=1e-3) and w["scallop_db"] == pytest.approx(1.42, abs=0.01)
    assert RG.echo_dbm(20.767, 18.0, 5.75e9, 1.0, 499.654) == pytest.approx(-109.8, abs=0.1)
    assert RG.range_of_beat(1e6, 3e11) == pytest.approx(499.654, abs=0.01)
    assert RG.beat_hz(499.654, 3e11) == pytest.approx(1e6, rel=1e-4)
    f = np.linspace(20e3, 1e6, 50)
    flat = np.full(50, -165.0)
    r = RG.thermal_range(f, flat, slope_hz_s=3e11, ramp_s=1e-3, pt_dbm=20.767, g_dbi=18.0, f_carrier_hz=5.75e9)
    assert r["capped_by_alias"] and r["range_m"] == pytest.approx(499.654, abs=0.01)
    bad = RG.thermal_range(f, np.full(50, -90.0), slope_hz_s=3e11, ramp_s=1e-3, pt_dbm=20.767, g_dbi=18.0, f_carrier_hz=5.75e9)
    assert not bad["capped_by_alias"] and 0 < bad["range_m"] < 499.0
    assert RG.floor_allowed_dbm_hz(20.767, 18.0, 5.75e9, 1.0, 100.0, 1e-3, 0.0, 13.0) == pytest.approx(RG.echo_dbm(20.767, 18.0, 5.75e9, 1.0, 100.0) - 13.0 - 30.0, abs=1e-6)
