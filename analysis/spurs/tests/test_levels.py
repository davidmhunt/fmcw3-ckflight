"""Tests for SPR-02 (`analysis.spurs.models.levels`) and hand-check from hand-overs."""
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
from analysis.spurs.models import levels as LV

HO = ROOT / "analysis" / "_shared" / "handover"


def _levels():
    return LV.analyse(
        kt0_dbm_hz=IN.limit("noise_density_dbm_hz"),
        board_nf=IN.board_noise_figure(),
        chirps=IN.chirp_timing(),
        supply_spurs=IN.supply_tone_spurs(),
        leakage=IN.tx_rx_leakage(),
        not_published_items=IN.not_published(),
    )


def test_levels_model_judges_each_row_at_its_own_fold():
    res = _levels()
    assert res["summary"]["published_count"] == 16
    assert res["summary"]["unpublished_count"] == 2
    by_id = {r["id"]: r for r in res["published"]}
    assert by_id["tune_line_buck"]["over_at_typ"] is True
    assert by_id["tune_line_buck_20mhz"]["over_at_typ"] is True
    assert by_id["lna_am"]["over_at_typ"] is False and by_id["lna_am"]["over_at_worst"] is True
    assert set(res["summary"]["over_at_worst_ids"]) == {"tune_line_buck", "tune_line_buck_20mhz", "lna_am", "load_u6", "load_y2", "pa_keying"}
    # the curve read at the worst fold agrees with the floor supply_noise publishes
    assert res["limit_basis"]["published_floor_vs_curve_max_gap_db"] < LV.CONSISTENCY_TOL_DB
    assert res["leakage"]["typ_dbm"] == IN.tx_rx_leakage()["level_at_lna_input_dbm"]["typ"]


@pytest.mark.handcheck("SPR-02")
def test_handcheck_spr02_floor_at_fold_and_margins():
    """Hand arithmetic from if_adc.yaml, clocks.yaml and supply_noise.yaml (no models imported)."""
    if_adc = yaml.safe_load((HO / "if_adc.yaml").read_text())["quantities"]["board_noise_figure"]["value"]
    clocks = yaml.safe_load((HO / "clocks.yaml").read_text())["quantities"]
    sn = yaml.safe_load((HO / "supply_noise.yaml").read_text())["quantities"]["tone_spurs"]["value"]["spurs"]

    freqs = [float(f) for f in if_adc["frequency_hz"]]
    curve = [float(x) for x in if_adc["channels"]["RX1"]["vented"]["floor_curve_dbm_hz"]["as_built"]]
    t_ramp = float(clocks["chirp_timing"]["value"]["asbuilt@main"]["ramp_s"])
    assert abs(10 * math.log10(1 / t_ramp) - 40.0) < 1e-9

    def floor(f):
        # linear in log f between the two table points around f
        for i in range(len(freqs) - 1):
            if freqs[i] <= f <= freqs[i + 1]:
                w = (math.log(f) - math.log(freqs[i])) / (math.log(freqs[i + 1]) - math.log(freqs[i]))
                return curve[i] + w * (curve[i + 1] - curve[i]) + 10 * math.log10(1 / t_ramp)
        raise AssertionError(f)

    # tune-line buck spur, 40 MHz PFD, typical: 908.006 kHz fold, floor near -115.3 dBm, level -109.06 dBm: about 6.2 dB over
    s = sn["tune_line_buck"]
    margin = floor(float(s["typ"]["f_fold_hz"])) - float(s["row_typ_dbm"])
    assert -6.4 < margin < -6.0
    # LNA AM, worst: about 0.8 dB over the published floor
    l = sn["lna_am"]
    assert -0.9 < float(l["bin_floor_dbm"]) - float(l["row_worst_dbm"]) < -0.6
    assert abs(floor(float(l["worst"]["f_fold_hz"])) - float(l["bin_floor_dbm"])) < 0.1
    # the band-average form kT0 + band NF + 40 dB is -104.32 dBm: a reference, not the limit of a row
    kt0 = 10.0 * math.log10(1.380649e-23 * 290.0 * 1000.0)
    nf = float(if_adc["channels"]["RX1"]["vented"]["nf_db"]["band"]["as_built"])
    assert abs(kt0 + nf + 40.0 - (-104.32)) < 0.05
