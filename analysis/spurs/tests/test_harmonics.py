"""Tests for SPR-03 (`analysis.spurs.models.harmonics`) and hand-check from hand-overs."""
from __future__ import annotations

import math
import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.spurs import inputs as IN
from analysis.spurs.models import harmonics as HM

HO = ROOT / "analysis" / "_shared" / "handover"


def test_harmonics_model_regulatory_rows():
    res = HM.analyse(
        tx_power=IN.tx_power(),
        tx_harmonics=IN.tx_harmonics(),
        antenna_gain_fund_dbi=IN.target("performance", "antenna_gain_dbi")["value"],
        fundamental_freq_ghz=IN.target("design", "rx_match_freq_ghz")["value"],
        harmonic_freq_ghz=2.0 * IN.target("design", "rx_match_freq_ghz")["value"],
    )
    by_id = {r["id"]: r for r in res["rows"]}
    assert by_id["spr03_fcc_15247_2f0"]["margin"] > 20.0
    assert res["restricted_band_2f0"] is True and res["restricted_band_3f0"] is False
    assert by_id["spr03_fcc_15247_2f0_restricted"]["margin"] == by_id["spr03_fcc_15249_2f0_0dbi"]["margin"] < 0.0
    assert by_id["spr03_fcc_15249_2f0_18dbi"]["margin"] < by_id["spr03_fcc_15249_2f0_0dbi"]["margin"]
    assert by_id["spr03_etsi_300440_fund"]["margin"] < 0.0
    assert by_id["spr03_fcc_15247_b3"]["margin"] > 0.0 > by_id["spr03_fcc_15247_b3"]["margin_worst"]
    assert by_id["spr03_fcc_15247_b4"]["margin"] < 0.0


@pytest.mark.handcheck("SPR-03")
def test_handcheck_spr03_fcc_15249_eirp_and_margin():
    """Hand arithmetic from rf_chain.yaml and FCC 15.249 500 uV/m at 3 m (no models imported)."""
    rf = yaml.safe_load((HO / "rf_chain.yaml").read_text())["quantities"]
    h2_dbm = float(rf["tx_harmonics"]["value"]["second_11p6ghz"]["ceiling_dbm_at_pa_output_plane"])
    h2_dbc = float(rf["tx_harmonics"]["value"]["second_11p6ghz"]["ceiling_dbc"])

    # FCC 15.249: E = 500 uV/m at d = 3 m -> P_eirp = (E * d)^2 / 30
    e_v_m = 500e-6
    d_m = 3.0
    p_lim_w = (e_v_m * d_m) ** 2 / 30.0
    p_lim_dbm = 10.0 * math.log10(p_lim_w * 1000.0)
    assert abs(p_lim_dbm - (-41.25)) < 0.02

    # At 0 dBi assumed harmonic antenna gain: margin = limit - h2_dbm < 0
    assert p_lim_dbm - (h2_dbm + 0.0) < -9.0
    # 15.247(d) last sentence: 11.6 GHz is inside the 15.205(a) restricted band 10.6-12.7 GHz, so the limit is the same 15.209(a) 500 uV/m
    assert 10.6 <= 2 * 5.8 <= 12.7 and not (15.35 <= 3 * 5.8 <= 16.2 or 17.7 <= 3 * 5.8 <= 21.4)
    assert abs((p_lim_dbm - h2_dbm) - (-9.78)) < 0.02
    # FCC 15.247(d) -30 dBc RMS (in-band rule):
    assert (-30.0) - h2_dbc > 20.0
    # 15.247(b)(4): 1 W = 30 dBm less (18 - 6) dB of antenna gain above 6 dBi = 18 dBm conducted; the TX at the SMA is above it
    sma = float(rf["tx_power"]["value"]["at_sma"]["typ_dbm"])
    assert 30.0 - (18.0 - 6.0) - sma < 0.0
