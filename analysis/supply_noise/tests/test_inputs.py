"""Step 1: the hand-overs are read, not recomputed (each value is compared with the hand-over file itself)."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
import yaml

from analysis.supply_noise import inputs as IN


def _q(name: str) -> dict:
    return yaml.safe_load((ROOT / "analysis/_shared/handover" / f"{name}.yaml").read_text())["quantities"]


def test_bucks_and_switching_frequency():
    b = _q("power")["buck_operating_point"]["value"]
    for ref in IN.BUCKS:
        assert IN.buck(ref)["ripple_a"]["max"] == b[ref]["ripple_max_a"]
        assert IN.buck(ref)["l_nom_h"] == pytest.approx(33e-6)
    f = IN.fsw_hz()
    assert f["min"] == 0.95e6 and f["max"] == 1.25e6 and f["min"] < f["typ"] < f["max"]


def test_12v_ladder_inputs():
    c = IN.v12_input_caps()
    assert abs(c["rail"]["typ_f"] * 1e6 - 9.711) < 1e-3 and abs(c["rail"]["min_f"] * 1e6 - 7.189) < 1e-3
    ind = IN.v12_inductance()
    assert ind["IN-U21"]["low_nh"] <= ind["IN-U21"]["typ_nh"] <= ind["IN-U21"]["high_nh"]
    assert (ind["IN-U17"]["typ_nh"], ind["U19-U21"]["typ_nh"]) == (0.461, 0.984)


def test_pll_and_chirp_and_chain_values():
    t = IN.pll(5.6, "main")
    assert t["stable"] and IN.pll(5.2, "main")["stable"] is False
    assert len(t["offset_hz"]) == len(t["tune_to_out_db"])
    assert IN.chirp()["main"]["slope_hz_per_s"] == _q("clocks")["chirp_timing"]["value"]["asbuilt@main"]["slope_hz_per_s"]
    assert IN.adc_clock() == {"adc_sample_rate_hz": 40e6, "adc_output_rate_hz": 2e6}
    assert IN.leakage()["placeholder"] is True and IN.leakage()["isolation_db"] == 40.0
    assert IN.converter()["peak_v_differential"] == 1.0
    assert IN.if_gain("RX1")["typ_db"][0] == _q("if_adc")["if_gain_vs_frequency"]["value"]["channels"]["RX1"]["typ_db"][0]


def test_every_sensitive_part_has_a_rail_row():
    assert IN.missing() == {"sensitive_parts_without_rail_row": []}
