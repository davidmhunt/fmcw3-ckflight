"""Tests for SPR-01 (`analysis.spurs.models.plan`) and hand-check from hand-overs."""
from __future__ import annotations

import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.spurs import inputs as IN
from analysis.spurs.models import plan as PL

HO = ROOT / "analysis" / "_shared" / "handover"


def test_plan_model_covers_all_sources():
    res = PL.analyse(
        bucks=IN.bucks(),
        clocks=IN.clock_frequencies(),
        pfd_rates=IN.pfd_rates(),
        pll_positions=IN.pll_spur_positions(),
        ref_accuracy=IN.reference_accuracy(),
        chirps=IN.chirp_timing(),
        leakage=IN.tx_rx_leakage(),
        if_min_hz=IN.target("design", "if_min_hz")["value"],
        if_max_hz=IN.target("design", "if_max_hz")["value"],
        if_stretch_hz=IN.target("design", "if_max_stretch_hz")["value"],
        ism_band_hz=IN.ISM_BAND_HZ,
        decim_rate=IN.firmware_decimator()["items"]["decimation_rate"]["value"],
        req_output_hz=IN.limit("output_rate_hz"),
        req_output_stretch_hz=IN.limit("output_rate_hz", goal=True),
        chirp_req_min_hz=IN.target("design", "freq_min_ghz")["value"] * 1e9,
        chirp_req_max_hz=IN.target("design", "freq_max_ghz")["value"] * 1e9,
        excluded=IN.excluded_sources(),
        level_owner=IN.level_owner(),
    )
    by_id = {s["id"]: s for s in res["sources"]}
    assert "buck_u17" in by_id
    assert by_id["buck_u17"]["folds_in_range"] is True
    assert by_id["buck_u18"]["folds_in_range"] is False
    assert by_id["buck_u19"]["folds_in_range"] is False
    assert len(by_id["y2_u6_fpga_40m"]["rf_ism_hits"]) == 3
    assert len(by_id["fpga_microblaze_100m"]["rf_ism_hits"]) == 1
    assert by_id["ft2232h_pll_480m"]["harmonics_in_dec_1m"] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert by_id["ft2232h_clkout_60m"]["drift_in_if"] == [6, 7, 8, 9, 10]
    assert by_id["y2_u6_fpga_40m"]["harmonics_in_dec_1m"] == []
    assert by_id["fpga_microblaze_100m"]["rf_ism_hits"][0]["n"] == 58
    assert res["summary"]["ism_hits_distinct_frequencies"] < res["summary"]["ism_hits_total"]
    assert {e["id"] for e in res["excluded"]} >= {"mmcm_vco", "adc_data_bus", "usb_fifo_bus", "adf4158_spi", "fpga_config_clock"}
    # the 3 MHz band test includes the 2 MHz band (5 MSPS fold)
    for s in res["sources"]:
        assert set(s.get("harmonics_in_if_2m", [])) <= set(s.get("harmonics_in_if_3m", [])) or s["category"] == "prf"


def test_fold_interval_images_a_spread_by_reflection():
    assert PL.fold_interval(0.95e6, 1.25e6, 2e6) == [(0.95e6, 1.0e6), (0.75e6, 1.0e6)]
    assert PL.folded_overlaps(3.8e6, 5.0e6, 2e6, 20e3, 1e6)
    assert not PL.folded_overlaps(4.0e6, 4.01e6, 2e6, 20e3, 1e6)


@pytest.mark.handcheck("SPR-01")
def test_handcheck_spr01_aliasing_and_rf_hits():
    """Hand arithmetic from clocks.yaml, power.yaml, and decimator.yaml (no models imported)."""
    clocks = yaml.safe_load((HO / "clocks.yaml").read_text())["quantities"]["clock_frequencies"]["value"]
    ref_acc = yaml.safe_load((HO / "clocks.yaml").read_text())["quantities"]["reference_accuracy"]["value"]
    decim = yaml.safe_load((ROOT / "spec" / "firmware" / "decimator.yaml").read_text())["items"]

    f_adc = float(clocks["adc_sample_rate"]["hz"])
    d = int(decim["decimation_rate"]["value"])
    f_out = f_adc / d
    assert f_adc == 40.0e6
    assert d == 20
    assert f_out == 2.0e6

    # 100 MHz MicroBlaze aliases to 20 MHz at 40 MSPS ADC and 0 Hz at 2 MSPS decimator
    f_mb = float(clocks["fpga_microblaze_clock"]["hz"])
    assert f_mb % f_adc == 20.0e6
    assert f_mb % f_out == 0.0
    # 58th harmonic of 100 MHz = 5.80 GHz, inside 5.725-5.875 GHz ISM band
    assert 5.725e9 <= 58 * f_mb <= 5.875e9

    # 480 MHz USB PLL has 12th harmonic at 5.76 GHz (in ISM) and crystal drift > 20 kHz
    f_usb_pll = float(clocks["ft2232h_internal_pll"]["hz"])
    assert 12 * f_usb_pll == 5.76e9
    # FT2232H 60 MHz harmonics n=6..10 are multiples of 2 MHz and drift by 21.9 to 36.4 kHz (ppm sum 60.7), inside the 20 kHz band; n=1..5 stay below it
    for n, inside in ((5, False), (6, True), (10, True)):
        d = n * 60e6 * (float(ref_acc["y1"]["tolerance_linear_ppm"]) + float(ref_acc["y2"]["budget_ppm"]["year10"]["linear"])) * 1e-6
        assert (d > 20e3) is inside
    ppm_sum = float(ref_acc["y1"]["tolerance_linear_ppm"]) + float(ref_acc["y2"]["budget_ppm"]["year10"]["linear"])
    drift_hz = f_usb_pll * ppm_sum * 1e-6
    assert drift_hz > 20e3
