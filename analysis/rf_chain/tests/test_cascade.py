"""RFC-01 and RFC-03 hand checks (TX path by arithmetic) and the cascade model's own guards."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import math

import pytest

from analysis.rf_chain.tests import _hand as H


@pytest.mark.handcheck("RFC-03")
def test_rfc03_tx_path_to_the_pa_output_by_hand():
    """VCO 2 dBm (HMC431LP4 p1) read at 85 C (-0.2 dB, p2 graph), star -6.05 dB, pad YAT-3A+ 2.98 dB (p2), DC block 0.1 dB (assumed), the two PA lines
    (layout.yaml), PA file S21 at 5.8 GHz moved by the QPA9501 p5 curve (29.1 dB at 85 C against 31.6 dB at 25 C): the PA-output plane power."""
    vco = 2.0 - 0.2
    star = H.star_s21_db(16.9)
    assert abs(star - (-6.051)) < 0.01
    lines = H.layout_loss("Net-(U14-RFIN)")
    pa = H.s21_db("datasheets/files/qorvo/qpa9501.s2p", 5.8e9) + (29.1 - 31.6)
    p_pa_out = vco + star - 2.98 - 0.1 - lines + pa
    got = H.rows()["tx_power_pa_out"]["typ"]
    assert abs(got - p_pa_out) < 0.5, (got, p_pa_out)
    # the SMA: never above the PA plane less the lossless 15 dB coupler's through loss (10 log10(1 - 10^-1.5) = 0.14 dB), when the EM result exists
    bound = p_pa_out - 0.14
    sma = H.rows()["tx_power_sma"]
    if sma["typ"] is not None:
        assert sma["typ"] < bound + 0.5
        # and not below the PA plane by more than Z1's largest through loss over the meshes (0.55 dB, survey em range) + the two lines + 1 dB for the PA's reflection
        em = H.survey()["em"]["settled"]["through_loss_db"]["range_db"]
        lines_out = H.layout_loss("Net-(U14-RFOUT)") + H.layout_loss("Net-(U15-Pad1)")
        assert sma["typ"] > p_pa_out - em[1] - lines_out - 1.0, (sma["typ"], p_pa_out, em, lines_out)
        assert sma["limit"] == 24.4 and sma["status"] == "Gap" and "not shown settled" in sma["note"]
    else:
        assert "EM run not cached" in sma["reason"]


@pytest.mark.handcheck("RFC-01")
def test_rfc01_vco_splitter_and_pll_arm_by_hand():
    """The PLL arm: VCO level less the star's -6.05 dB, the DC block (0.1 dB) and the arm's lines, within 0.8 dB of the model (the TX arm's
    reflection returns through the star); the ADF4158 range is -10 to 0 dBm (p4)."""
    r = H.rows()
    star = H.star_s21_db(16.9)
    arm = 1.8 + star - 0.1 - H.layout_loss("Net-(C11-Pad1)") - H.layout_loss("Net-(U1-RFINA)")
    assert abs(r["pll_rfin_min"]["typ"] - arm) < 0.8, (r["pll_rfin_min"]["typ"], arm)
    assert r["pll_rfin_min"]["limit"] == -10.0 and r["pll_rfin_max"]["limit"] == 0.0
    assert abs(r["splitter"]["typ"] - star) < 0.01
    assert abs(r["vco_level"]["typ"] - 1.8) < 0.1


def test_every_unknown_has_a_worst_case_beyond_the_typical():
    r = H.rows()
    assert r["pll_rfin_min"]["worst"] < r["pll_rfin_min"]["typ"] < r["pll_rfin_max"]["worst"]
    assert r["tx_power_pa_out"]["worst"] < r["tx_power_pa_out"]["typ"]
