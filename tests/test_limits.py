"""Tests of tools/limits.py and spec/limits.yaml (spec-01 step 4).

Each limit with a value is worked by hand here from the requirements of runs/spec-01/notes.md (the
numbers of spec/targets.yaml) and a physical constant, not through the loader's formula."""
import copy
import math
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import limits as lm  # noqa: E402
import targets as tg  # noqa: E402

LIMS = lm.load("default")
DIRECTIVES = re.compile(r"^(spec-01|brd-(0[1-9]|1[0-3])|par-\d\d)$")


def v(i, goal=False):
    return lm.value(LIMS, i, goal)


# ---- hand-worked values ---------------------------------------------------------------------------------------
def test_sampling_and_data_path():
    # 2.5 x 2 MHz = 5 MSPS; 2.5 x 3 MHz = 7.5 MSPS, which 40 MHz / N cannot give: N = 5 gives 8 MSPS (the user, 2026-12-08)
    assert v("adc_sample_rate_min_hz") == 5e6 and v("adc_sample_rate_min_hz", True) == 8e6
    # 40 MSPS / 5 MSPS = 8; 40 / 7.5 = 5.33, so the largest integer ratio that keeps 7.5 MSPS is 5 (8 MSPS out)
    assert v("decimation_ratio_max") == 8 and v("decimation_ratio_max", True) == 5
    assert v("output_rate_hz") == 40e6 / 8 == 5e6 and v("output_rate_hz", True) == 40e6 / 5 == 8e6
    # 4 bytes (two 16-bit channels) x 5 MSPS = 20 MB/s; x 8 MSPS = 32 MB/s; the as-built path moves 8.89 MB/s
    assert v("host_stream_min_mbyte_s") == 20.0 and v("host_stream_min_mbyte_s", True) == 32.0
    # images fold from output rate - IF max: 5 - 2 = 3 MHz; 8 - 3 = 5 MHz
    assert v("alias_stopband_edge_hz") == 3e6 and v("alias_stopband_edge_hz", True) == 5e6


def test_alias_rejection_by_hand():
    # 0.5 dB allowance: 10^(0.05) - 1 = 0.122018; M = 8 gives 7 image bands: 7 / 0.122018 = 57.37 -> 17.59 dB;
    # M = 5 gives 4 bands: 4 / 0.122018 = 32.78 -> 15.16 dB
    assert 10 ** 0.05 - 1 == pytest.approx(0.122018, abs=1e-6)
    assert v("alias_rejection_db") == pytest.approx(10 * math.log10(7 / 0.122018), abs=1e-3) == pytest.approx(17.587, abs=1e-3)
    assert v("alias_rejection_db", True) == pytest.approx(15.156, abs=1e-3)
    # check by putting the rejection back: 7 bands attenuated by 17.587 dB add 0.5 dB
    assert 10 * math.log10(1 + 7 * 10 ** (-v("alias_rejection_db") / 10)) == pytest.approx(0.5, abs=1e-3)
    # both allowances were confirmed by the user on 2026-12-08
    assert LIMS["alias_rejection_db"]["status"] == "set" and LIMS["if_flatness_db"]["status"] == "set"
    assert LIMS["alias_rejection_db"]["date"] == LIMS["if_flatness_db"]["date"] == "2026-12-08"
    assert v("if_flatness_db") == 1.0


def test_noise_references_by_hand():
    # k T0 = 1.380649e-23 x 290 = 4.00388e-21 W/Hz = 4.00388e-18 mW/Hz: 10 log10 = 6.0248 - 180 = -173.975 dBm/Hz
    assert v("noise_density_dbm_hz") == pytest.approx(-180 + 10 * math.log10(4.00388), abs=1e-3) == pytest.approx(-173.975, abs=1e-3)
    # IF band 20 kHz to 2 MHz is 1.98 MHz: 10 log10(1.98e6) = 62.967 dB; -173.975 + 62.967 = -111.008 dBm
    assert v("if_band_noise_dbm_at_nf_0") == pytest.approx(-173.975 + 62.967, abs=2e-3) == pytest.approx(-111.008, abs=2e-3)
    # goal: 2.98 MHz is 64.742 dB: -109.233 dBm
    assert v("if_band_noise_dbm_at_nf_0", True) == pytest.approx(-173.975 + 64.742, abs=2e-3)


def test_chirp_limits_by_hand():
    c = 299792458.0
    # R = c T f / (2 B): 299792458 x 1e-3 x 2e6 / (2 x 300e6) = 999.31 m per ms; 3 MHz: 1498.96; 20 kHz: 9.993
    assert v("range_per_ms_at_if_max_m") == pytest.approx(c * 1e-3 * 2e6 / 6e8, rel=1e-12) == pytest.approx(999.31, abs=0.01)
    assert v("range_per_ms_at_if_max_m", True) == pytest.approx(1498.96, abs=0.01)
    assert v("range_per_ms_at_if_min_m") == pytest.approx(9.993, abs=1e-3)
    # lambda at the band centre 5.75 GHz = 52.138 mm; 4 x 15 m/s / 0.052138 m = 1150.8 Hz (a PRI of 869 us)
    assert c / 5.75e9 == pytest.approx(0.052138, abs=1e-6)
    assert v("prf_min_any_beam_hz") == pytest.approx(60 / 0.052138, abs=0.05) == pytest.approx(1150.8, abs=0.1)


def test_supply_power_and_temperature_by_hand():
    assert v("supply_min_v") == pytest.approx(11.4) and v("supply_max_v") == pytest.approx(12.6)    # 12 V +/- 5 %
    assert v("input_power_goal_w") == pytest.approx(3 * 11.4) == pytest.approx(34.2)                  # 3 A at 11.4 V
    assert v("input_power_report_w") == pytest.approx(5 * 11.4) == pytest.approx(57.0)                # 5 A at 11.4 V
    assert v("tx_power_min_dbm") == 24.4
    assert 10 ** (24.4 / 10) == pytest.approx(275.4, abs=0.1)                                         # mW at the TX SMA
    assert (v("ambient_hot_c"), v("ambient_hot_c", True)) == (70, 85)
    assert (v("ambient_cold_c"), v("ambient_cold_c", True)) == (0, -40)


def test_if_trade_table_of_the_session():
    """The table shown to the user on 2026-12-08: 2 km, 300 MHz, 10 us gap, 15 m/s, lambda 52.2 mm."""
    ts = tg.load("default")
    one, two, three, five = (lm.if_trade(ts, f) for f in (1e6, 2e6, 3e6, 5e6))
    # T = 2 R B / (c f_IF): 2 x 2000 x 300e6 / (299792458 x 2e6) = 2.0014 ms
    assert two["t_s"] == pytest.approx(2 * 2000 * 300e6 / (299792458 * 2e6)) == pytest.approx(2.0014e-3, rel=1e-4)
    assert one["t_s"] == pytest.approx(4.0028e-3, rel=1e-4) and three["t_s"] == pytest.approx(1.3343e-3, rel=1e-4)
    # PRF = 1 / (T + 10 us): 249, 497, 744 Hz (the session quoted 249, 498, 744 with lambda rounded to 52.2 mm)
    assert (one["prf_hz"], two["prf_hz"], three["prf_hz"]) == pytest.approx((249.2, 497.2, 743.9), abs=0.1)
    # beam <= 2 asin(PRF lambda / (4 v)); the session: 25, 51 and 81 degrees
    assert two["beam_deg"] == pytest.approx(2 * math.degrees(math.asin(497.17 * 0.052138 / 60)), abs=0.05) == pytest.approx(51.2, abs=0.1)
    assert one["beam_deg"] == pytest.approx(25.0, abs=0.1) and three["beam_deg"] == pytest.approx(80.5, abs=0.1)
    assert five["any_beam"] and five["beam_deg"] == 180.0                    # 1234 Hz is above 4 v / lambda = 1151 Hz
    assert 743.9 < v("prf_min_any_beam_hz") < 1233.7                         # between the 3 MHz and 5 MHz cases
    # sample rate 2.5 x f_IF: 5 / 7.5 / 12.5 MSPS; integer decimation of 40 MSPS (N = 8, 5, 3) delivers 5 / 8 / 13.33 MSPS,
    # and the stream is 4 bytes x that: 20 / 32 / 53.3 MB/s (the session table showed 30 and 50 at the unrounded rates)
    assert (two["fs_hz"], three["fs_hz"], three["fs_actual_hz"], five["fs_hz"]) == (5e6, 7.5e6, 8e6, 12.5e6)
    assert five["fs_actual_hz"] == pytest.approx(40e6 / 3)
    assert (two["stream_mbyte_s"], three["stream_mbyte_s"]) == (20.0, 32.0)
    assert five["stream_mbyte_s"] == pytest.approx(4 * 40 / 3)


def test_rx_array_limits_by_hand():
    # lambda = c / 5.8 GHz = 299792458 / 5.8e9 = 0.0516884 m = 51.6884 mm; lambda/4 = 12.9221 mm
    # plus or minus 5 %: 12.9221 x 0.95 = 12.2760 mm and 12.9221 x 1.05 = 13.5682 mm (lambda/2 = 25.8442 mm is the ambiguity bound)
    assert v("rx_pitch_min_mm") == pytest.approx(12.2760, abs=1e-3) and v("rx_pitch_max_mm") == pytest.approx(13.5682, abs=1e-3)
    assert 299792458 / 5.8e9 * 1e3 / 2 == pytest.approx(25.8442, abs=1e-3)
    # 2 degrees at 5.8 GHz, as the user set it
    assert v("rx_phase_match_max_deg") == 2.0
    for i in ("rx_pitch_min_mm", "rx_pitch_max_mm", "rx_phase_match_max_deg"):
        assert LIMS[i]["status"] == "set" and LIMS[i]["date"] == "2026-12-16" and "the user, 2026-12-16" in LIMS[i]["source"]
    assert LIMS["rx_pitch_min_mm"]["req"] == LIMS["rx_pitch_max_mm"]["req"] == "REQ-12" and LIMS["rx_phase_match_max_deg"]["req"] == "REQ-13"


# ---- the file -------------------------------------------------------------------------------------------------
def test_every_limit_is_formed_and_the_open_ones_say_what_settles_them():
    data = yaml.safe_load(lm.LIMITS_PATH.read_text())
    assert lm.validate(data) == []
    ids = [e["id"] for e in data["limits"]]
    assert len(ids) == len(set(ids)) == len(LIMS)
    for i, e in LIMS.items():
        assert re.match(r"^REQ-\d\d$", e["req"]), i
        assert e["verifies"] and all(DIRECTIVES.match(d) for d in e["verifies"]), i
        assert e["formula"] and e["source"] and e["unit"], i
        if e["status"] == "open":
            assert e["settles"] and "value" not in yaml.safe_load(lm.LIMITS_PATH.read_text())["limits"][ids.index(i)], i
            with pytest.raises(lm.LimitError, match="is open"):
                lm.value(LIMS, i)
        else:
            assert e["value"] is not None
    # derived limits dominate; the two allowances are set by the user (2026-12-08); nothing is proposed; the rest are open
    status = {s: sorted(i for i, e in LIMS.items() if e["status"] == s) for s in lm.STATUSES}
    assert status["set"] == ["alias_rejection_db", "if_flatness_db", "rx_phase_match_max_deg", "rx_pitch_max_mm", "rx_pitch_min_mm"] and status["proposed"] == []
    assert set(status["open"]) == {"rx_noise_floor_max_dbm", "tx_rx_isolation_min_db", "leakage_phase_noise_dbm_hz", "spur_limit_dbm",
                                   "vco_supply_ripple_max_uv", "adc_headroom_db", "prf_min_for_beamwidth_hz", "tj_margin_c"}
    assert len(status["derived"]) == 17


def test_every_requirement_a_limit_cites_is_in_requirements_md():
    text = (ROOT / "docs" / "requirements.md").read_text()
    for e in LIMS.values():
        assert f"### {e['req']}" in text, (e["id"], e["req"])


def test_every_closed_limit_recomputes_from_the_target_set():
    calc = lm.compute(tg.load("default"))
    assert set(calc) == {i for i, e in LIMS.items() if e["status"] != "open"}
    for i, (val, goal) in calc.items():
        assert LIMS[i]["value"] == val and LIMS[i]["value_goal"] == goal


def test_a_stale_stored_value_is_refused(tmp_path):
    data = yaml.safe_load(lm.LIMITS_PATH.read_text())
    next(e for e in data["limits"] if e["id"] == "adc_sample_rate_min_hz")["value"] = 4e6
    p = tmp_path / "limits.yaml"
    p.write_text(yaml.safe_dump(data))
    with pytest.raises(lm.LimitError, match="adc_sample_rate_min_hz: stored value"):
        lm.load("default", p)


def test_a_set_limit_needs_the_date_of_the_user(tmp_path):
    data = yaml.safe_load(lm.LIMITS_PATH.read_text())
    del next(e for e in data["limits"] if e["id"] == "if_flatness_db")["date"]
    assert any("if_flatness_db: a set limit needs the date" in m for m in lm.validate(data))


def test_a_missing_formula_and_a_guessed_open_value_are_refused(tmp_path):
    data = yaml.safe_load(lm.LIMITS_PATH.read_text())
    data["limits"].append(dict(id="mystery", req="REQ-11", name="x", unit="x", status="derived", formula="f", source="s",
                               verifies=["brd-05"], value=1.0))
    next(e for e in data["limits"] if e["id"] == "spur_limit_dbm")["value"] = -100.0
    p = tmp_path / "limits.yaml"
    p.write_text(yaml.safe_dump(data))
    with pytest.raises(lm.LimitError) as ex:
        lm.load("default", p)
    assert "mystery: no formula" in str(ex.value) and "spur_limit_dbm: open limit has no value" in str(ex.value)


def test_limits_follow_another_target_set(tmp_path, monkeypatch):
    alt = copy.deepcopy(yaml.safe_load((ROOT / "spec/targets.yaml").read_text()))
    alt["name"] = "if1"
    alt["design"]["if_max_hz"]["value"] = 1e6
    alt["design"]["sample_rate_hz"]["value"] = 2.5e6
    alt["design"]["if_max_stretch_hz"]["value"] = 2e6
    alt["design"]["supply_tolerance_pct"]["value"] = 10
    (tmp_path / "if1.yaml").write_text(yaml.safe_dump(alt))
    monkeypatch.setattr(tg, "TARGETS_DIR", tmp_path)
    other = lm.load("if1")
    assert lm.value(other, "adc_sample_rate_min_hz") == 2.5e6 and lm.value(other, "decimation_ratio_max") == 16
    assert lm.value(other, "range_per_ms_at_if_max_m") == pytest.approx(499.65, abs=0.01)     # half of the 2 MHz figure
    assert lm.value(other, "supply_min_v") == pytest.approx(10.8)
    assert lm.value(LIMS, "adc_sample_rate_min_hz") == 5e6                                      # the default is untouched


def test_cli_prints_the_table(capsys):
    assert lm.main(["--table"]) == 0
    out = capsys.readouterr().out
    assert "limits for target set 'default'" in out and "| adc_sample_rate_min_hz |" in out and "| spur_limit_dbm | dBm | open" in out
    assert lm.main(["--targets", "nope"]) == 1
