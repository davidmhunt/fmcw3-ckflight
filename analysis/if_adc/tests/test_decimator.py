"""Step 3 (IFA-03): the as-built decimator. The hand check does not import the model."""
from __future__ import annotations

import cmath
import json
import math
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SURVEY = ROOT / "analysis/if_adc/sim/survey.json"
COE = ROOT / "spec/firmware/fir_hpf_400khz_gain16.coe"


def _row(rid):
    return json.loads(SURVEY.read_text())["rows"][rid]


def _coefficients():
    body = re.search(r"CoefData\s*=\s*([^;]*);", COE.read_text(), re.S).group(1)
    return [float(x) for x in body.split(",")]


@pytest.mark.handcheck("IFA-03")
def test_hand_arithmetic_of_the_decimator():
    c = _coefficients()
    assert len(c) == 121                                           # C_NUM_TAPS (fir_compiler_0.xci line 107)
    hq = [round(x * 2 ** 11) / 2 ** 11 for x in c]                  # 16-bit coefficients, 11 fractional bits (xci lines 35 and 37)
    assert sum(hq) == pytest.approx(1.28515625, abs=1e-9)            # DC gain by hand
    assert max(hq) == pytest.approx(15.67578125, abs=1e-9)           # largest tap, 15.676
    fs = 40e6

    def gain(f):
        return abs(sum(h * cmath.exp(-2j * math.pi * f * n / fs) for n, h in enumerate(hq)))
    assert gain(1e6) == pytest.approx(16.0, rel=0.01)                # the "gain 16" of the file name
    assert gain(3e6) == pytest.approx(16.0, rel=0.01)
    assert gain(1e5) < 2.0                                           # a high-pass: 100 kHz is far down
    # alias rejection against the passband peak: the image just above 1 MHz is as high as the passband itself
    rej = 20 * math.log10(gain(1e6)) - max(20 * math.log10(gain(f)) for f in (1.0e6, 1.044e6, 1.1e6, 3.459e6, 5.0e6, 9.0e6))
    assert rej < 0.1 < 17.58
    row = _row("ifa03_alias_rejection")
    assert abs(row["typ"]) < 0.1 and row["status"] == "Gap"
    # the limit's own formula: 10 log10((M - 1) / (10^(0.5/10) - 1)), M = 8
    assert 10 * math.log10(7 / (10 ** 0.05 - 1)) == pytest.approx(row["limit"], abs=1e-6)
    # rate and ratio
    assert 40e6 / 20 == 2e6 and _row("ifa03_output_rate")["typ"] == 2.0 and _row("ifa03_decimation_ratio")["typ"] == 20
    assert _row("ifa03_if_band_kept")["typ"] == 1.0
    # output word: 32 accumulator bits to 16 output bits drops 16; the 11 coefficient fraction bits make one accumulator LSB 2^-11 of a converter code
    assert 2 ** (32 - 16) / 2 ** 11 == 32 == _row("ifa03_output_step")["typ"]
    assert 2 / math.sqrt(12) == pytest.approx(_row("ifa03_rounding_noise")["typ"], abs=0.01)   # 32 / 16 / sqrt(12)
    assert 20 * math.log10(32768 / (2048 * 16 / 32)) == pytest.approx(_row("ifa03_output_headroom")["typ"], abs=0.1)
    # high-pass corner: gain at the corner is 3 dB under the peak; check the row's frequency by hand
    fc = _row("ifa03_hp_corner")["typ"] * 1e3
    peak = max(gain(f) for f in range(900_000, 1_100_001, 2000))
    assert gain(fc) == pytest.approx(peak / math.sqrt(2), rel=0.03)


def _model():
    from analysis.if_adc.models import decimator as D
    return D


def test_dft_equals_the_fft_and_quantisation_is_to_the_grid():
    import numpy as np
    D = _model()
    c = D.read_coe(COE)
    h = D.quantise(c, 11, 16)
    assert np.all(np.abs(h * 2 ** 11 - np.round(h * 2 ** 11)) < 1e-9)
    n = 4096
    fs = 40e6
    spec = np.fft.rfft(h, n)
    f = np.arange(len(spec)) * fs / n
    assert np.allclose(D.response(h, f[:50], fs), spec[:50], atol=1e-9)
    with pytest.raises(ValueError):
        D.quantise(c, 12, 16)              # 15.676 needs 5 integer bits; 16 - 12 leaves 4


def test_folding_of_a_known_filter():
    import numpy as np
    D = _model()
    h = np.array([1.0])                                            # unit gain: every image passes, 20 images at 2 MSPS
    assert D.folded_gain(h, [1e5], 40e6, 2e6)[0] == pytest.approx(20.0)
    img = D.image_freqs([1e5], 40e6, 2e6)[0]
    assert np.nanmax(img) <= 20e6 and np.sum(~np.isnan(img)) == 20
    assert D.ideal_folded_gain([5e5, 1.5e6], 2e6)[0] == 1.0 and D.ideal_folded_gain([5e5, 1.5e6], 2e6)[1] == 0.0
    ref = D.ideal_reference(5e6, 2e6, 3e6)
    assert ref["covers_if_max"] and not ref["covers_if_goal"] and ref["image_rejection_db"] is None


def test_rejection_of_a_short_low_pass_is_positive():
    import numpy as np
    D = _model()
    h = np.ones(20) / 20                                           # boxcar of one output period: nulls at the image centres
    r = D.alias_rejection_db(h, 40e6, 2e6, 2e5, 1e3)
    assert r["rejection_db"] > 10
    assert D.required_rejection_db(8) == pytest.approx(17.5867252085256, abs=1e-9)
    w = D.words(np.array([1.0]), 32, 16, 11, 16, 0, 12, 16.0)
    assert w["step_input_codes"] == 32 and w["rounding_rms_input_referred_codes"] == pytest.approx(2 / math.sqrt(12))
