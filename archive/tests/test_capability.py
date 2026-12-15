"""spec-01 step 1: tests of analysis/30_requirements/capability.py against independent hand calculations.

Each function that produces a headline number of the capability brief is checked against arithmetic done
here without calling it (literal numbers, linear instead of dB, or the formula written out). The numbers the
brief takes from the rf-01 model are checked for consistency with that model, not re-derived."""
import copy
import importlib.util
import math
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import targets as tgt  # noqa: E402

_spec = importlib.util.spec_from_file_location("capability_under_test", ROOT / "analysis" / "30_requirements" / "capability.py")
cap = importlib.util.module_from_spec(_spec)
sys.modules["capability_under_test"] = cap
_spec.loader.exec_module(cap)

C = 299792458.0
LAMBDA = C / 5.8e9          # 0.0516883 m


@pytest.fixture(scope="module")
def result():
    return cap.analyse(tgt.load("default"))


# ---- beat, window, resolution -----------------------------------------------------------------------
def test_beat_frequency_hand_values():
    # 2 R B / (c T), the as-built chirp 800 MHz in 100 us: slope 8e12 Hz/s, delay 2R/c
    assert cap.beat_hz(10, 800e6, 100e-6) == pytest.approx(2 * 10 * 8e8 / (C * 1e-4), rel=1e-12)
    assert cap.beat_hz(10, 800e6, 100e-6) == pytest.approx(533.7e3, rel=1e-3)
    assert cap.beat_hz(50, 800e6, 100e-6) == pytest.approx(2.669e6, rel=1e-3)
    assert cap.beat_hz(100, 800e6, 100e-6) == pytest.approx(5.337e6, rel=1e-3)
    # 300 MHz in 1 ms and 1500 m: 3.002 MHz (rf-01 prints the same)
    assert cap.beat_hz(1500, 300e6, 1e-3) == pytest.approx(2 * 1500 * 3e8 / (C * 1e-3), rel=1e-12)
    assert cap.beat_hz(1500, 300e6, 1e-3) == pytest.approx(3.002e6, rel=1e-3)


def test_range_from_beat_inverts_beat():
    for r in (7.5, 30.0, 400.0):
        f = cap.beat_hz(r, 300e6, 250e-6)
        assert cap.range_from_beat_m(f, 300e6, 250e-6) == pytest.approx(r, rel=1e-12)


def test_range_window_as_built_hand_values():
    # 400 kHz high-pass and 1 MHz output Nyquist at 800 MHz / 100 us: R = f c T / (2 B)
    lo, hi = cap.range_window_m(800e6, 100e-6, 400e3, 1e6)
    assert lo == pytest.approx(4e5 * C * 1e-4 / 1.6e9, rel=1e-12)
    assert lo == pytest.approx(7.495, abs=0.002)
    assert hi == pytest.approx(18.737, abs=0.002)
    lo, hi = cap.range_window_m(300e6, 1e-3, 400e3, 1e6)
    assert (lo, hi) == pytest.approx((199.86, 499.65), abs=0.01)


def test_range_resolution_is_c_over_2b():
    assert cap.range_resolution_m(800e6) == pytest.approx(0.18737, abs=1e-5)
    assert cap.range_resolution_m(300e6) == pytest.approx(0.49965, abs=1e-5)
    assert cap.range_resolution_m(150e6) == pytest.approx(0.99931, abs=1e-5)
    ts = tgt.load("default")
    assert cap.range_resolution_m(tgt.value(ts, "chirp_bandwidth_hz")) == pytest.approx(tgt.range_resolution_m(ts))


# ---- repetition and velocity ---------------------------------------------------------------------------
def test_repetition_and_velocity_hand_values():
    assert cap.pri_s(100e-6, 10e-6) == pytest.approx(110e-6)
    assert cap.prf_hz(100e-6, 10e-6) == pytest.approx(9090.9, abs=0.1)
    assert LAMBDA == pytest.approx(0.051688, abs=1e-6)
    # lambda / (4 PRI) = 0.051688 / 4.4e-4
    assert cap.unambiguous_velocity_ms(110e-6) == pytest.approx(117.47, abs=0.01)
    assert cap.unambiguous_velocity_ms(260e-6) == pytest.approx(49.70, abs=0.01)
    # lambda / (2 N PRI) = 0.051688 / (2 * 128 * 110e-6)
    assert cap.velocity_resolution_ms(110e-6, 128) == pytest.approx(0.051688 / 0.02816, abs=1e-3)
    assert cap.velocity_resolution_ms(110e-6, 128) == pytest.approx(1.8355, abs=1e-3)
    # resolution halves when the frame doubles
    assert cap.velocity_resolution_ms(110e-6, 256) == pytest.approx(cap.velocity_resolution_ms(110e-6, 128) / 2)


def test_stream_rate():
    assert cap.stream_rate_mbyte_s(2e6, 100e-6, 10e-6) == pytest.approx(2e6 * 4 * 100 / 110 / 1e6)
    assert cap.stream_rate_mbyte_s(2e6, 100e-6, 10e-6) == pytest.approx(7.2727, abs=1e-3)
    assert cap.stream_rate_mbyte_s(2e6, 1e-3, 0.0) == pytest.approx(8.0)


# ---- radar equation and noise floor ------------------------------------------------------------------------
def test_thermal_floor():
    # kT0 = -173.977 dBm/Hz at 290 K; 10 kHz is +40 dB
    assert cap.thermal_floor_dbm(1e4, 0.0) == pytest.approx(-173.977 + 40, abs=0.005)
    assert cap.floor_dbm(10.0, 100e-6) == pytest.approx(-173.977 + 40 + 10, abs=0.005)


def test_floor_with_leakage_estimate_is_a_power_sum():
    thermal = -173.977 + 30 + 10                      # 1 ms bin, NF 10 dB
    leak = -152.0 + 30                                # -122 dBm in the bin
    expect = 10 * math.log10(10 ** (thermal / 10) + 10 ** (leak / 10))
    assert cap.floor_dbm(10.0, 1e-3, -152.0) == pytest.approx(expect, abs=1e-3)      # kT0 to 3 decimals
    assert expect == pytest.approx(-121.73, abs=0.01)    # -133.98 thermal plus -122 leakage: the leakage term dominates by 12 dB


def test_max_range_linear_hand_calculation():
    pt_dbm, g_dbi, rcs, nf, t, snr = 30.0, 10.0, 1.0, 0.0, 1e-3, 13.0
    pmin_w = 1e-3 * 10 ** ((-173.977 + 30 + nf + snr) / 10)           # kT0 (1 kHz) F * 13 dB
    pt_w, g = 1e-3 * 10 ** (pt_dbm / 10), 10 ** (g_dbi / 10)
    r4 = pt_w * g * g * LAMBDA ** 2 * rcs / ((4 * math.pi) ** 3 * pmin_w)
    assert cap.max_range_m(pt_dbm, g_dbi, rcs, nf, t, snr) == pytest.approx(r4 ** 0.25, rel=2e-3)
    assert r4 ** 0.25 == pytest.approx(1140, rel=0.01)
    # fourth-root law: 10 dB in RCS is 10^(1/4) in range, 6 dB of antenna gain on both ends is 10^(12/40)
    assert cap.max_range_m(pt_dbm, g_dbi, 10.0, nf, t, snr) / cap.max_range_m(pt_dbm, g_dbi, 1.0, nf, t, snr) == pytest.approx(10 ** 0.25)
    assert cap.max_range_m(pt_dbm, g_dbi + 6, rcs, nf, t, snr) / cap.max_range_m(pt_dbm, g_dbi, rcs, nf, t, snr) == pytest.approx(10 ** 0.3)


def test_nf_with_folds_hand_values():
    nf = dict(to_mixer_output_db=10 * math.log10(2.0), rf_gain_to_mixer_input_db=10.0,
              if_amp_excess_factor=20.0, adc_excess_factor=80.0)
    # ideal: F = 2 + (20 + 80) / 10 = 12
    assert cap.nf_with_folds(nf, {"analog": 1.0, "adc": 1.0}) == pytest.approx(10 * math.log10(12.0))
    # folds 2 and 3: 2 (2 + 20/10) + 3 (80/10) = 32
    assert cap.nf_with_folds(nf, {"analog": 2.0, "adc": 3.0}) == pytest.approx(10 * math.log10(32.0))
    # an ADC 3.0103 dB quieter halves its excess factor: F = 2 + (20 + 40) / 10 = 8
    assert cap.nf_with_adc_snr(nf, {"analog": 1.0, "adc": 1.0}, 70.0, 70.0 + 10 * math.log10(2.0)) == pytest.approx(10 * math.log10(8.0))


def test_noise_figures_agree_with_the_rf01_model(result):
    for b in ("2rx", "1rx"):
        # the brief's recomputation reproduces the model's own two numbers
        assert result["nf_db"][b]["as_built"] == pytest.approx(result["model_check"][b]["as_built"], abs=1e-9)
        assert result["nf_db"][b]["ideal"] == pytest.approx(result["model_check"][b]["ideal"], abs=1e-9)
    # level_plan.json of the default set, hand-read: 2-RX 14.57 / 6.46 dB, 1-RX 18.09 / 7.73 dB
    assert result["nf_db"]["2rx"]["as_built"] == pytest.approx(14.57, abs=0.02)
    assert result["nf_db"]["2rx"]["ideal"] == pytest.approx(6.46, abs=0.02)
    assert result["nf_db"]["1rx"]["as_built"] == pytest.approx(18.09, abs=0.02)
    assert result["nf_db"]["1rx"]["ideal"] == pytest.approx(7.73, abs=0.02)
    # the firmware high-pass costs 7 to 10 dB against a band-limited filter (review I1)
    assert 7.0 < result["nf_db"]["2rx"]["as_built"] - result["nf_db"]["2rx"]["ideal"] < 10.5
    # the fir20.coe low-pass is within 1.2 dB of ideal and the LTC2292 on the 2-RX is slightly quieter than the AD9238
    assert result["nf_db"]["2rx"]["fir20_lowpass"] - result["nf_db"]["2rx"]["ideal"] < 1.2
    assert result["nf_db"]["2rx"]["as_built_ltc2292"] < result["nf_db"]["2rx"]["as_built"]


def test_headline_max_range_1m2_10dbi(result):
    h = cap.headline(result)["max_range_1m2_10dbi_m"]
    # independent: linear radar equation with the model's own NF, TX 24.4 dBm (the target set, 2026-12-08; the typical
    # chain is 24.43 dBm), 13 dB detection
    def r(nf_db, t):
        pmin = 1e-3 * 10 ** ((-173.977 + 10 * math.log10(1 / t) + nf_db + 13) / 10)
        pt = 1e-3 * 10 ** (result["tx_dbm"] / 10)
        return (pt * 100 * LAMBDA ** 2 / ((4 * math.pi) ** 3 * pmin)) ** 0.25
    assert result["tx_dbm"] == pytest.approx(24.4, abs=0.01)
    assert h["2rx_as_built_T100us"] == pytest.approx(r(result["nf_db"]["2rx"]["as_built"], 100e-6), rel=2e-3)
    assert h["2rx_ideal_T1000us"] == pytest.approx(r(result["nf_db"]["2rx"]["ideal"], 1e-3), rel=2e-3)
    assert h["2rx_as_built_T100us"] == pytest.approx(201, abs=3)
    assert h["2rx_ideal_T1000us"] == pytest.approx(570, abs=8)


# ---- IF window per board ---------------------------------------------------------------------------------------
def test_if_edges_per_board(result):
    for b in ("2rx", "1rx"):
        e = result["if_edges"][b]
        assert e["nyquist_hz"] == pytest.approx(40e6 / 20 / 2)          # 40 MSPS ADC clock, decimate by 20, Nyquist
        assert e["output_rate_hz"] == pytest.approx(2e6)
        assert e["fir_nominal_hz"] == 400e3
        assert e["fir_3db_hz"] == pytest.approx(534e3, rel=0.01)
        assert e["analog_high_3db_hz"] == pytest.approx(879e3, rel=0.01)
        assert e["analog_low_3db_hz"] == pytest.approx(14.7e3, rel=0.02)
    # the two boards carry the same IF network, so the same edges
    assert result["if_edges"]["2rx"] == result["if_edges"]["1rx"]
    a = yaml.safe_load((ROOT / "analysis/33_rf_chain/chain.yaml").read_text())["stages"]
    b = yaml.safe_load((ROOT / "analysis/33_rf_chain/chain_1rx.yaml").read_text())["stages"]
    assert a["if2_filter"]["role"] == b["if2_filter"]["role"] and a["if2_filter"]["refdes"] == b["if2_filter"]["refdes"]
    # the amplifier is the same circuit (1 k in, 10 k feedback, 5 p) in a quad (2-RX, LT6232) and a dual (1-RX, LT6231) package
    for key in ("R26 R28 1k in", "R29 R30 10k feedback", "C33 C34 5p"):
        assert key in a["if2_amp"]["role"] and key in b["if2_amp"]["role"]


def test_window_rows_modelled_band(result):
    w = cap.window_rows(result["if_edges"]["2rx"], 800e6, 100e-6)
    assert w["r_lo_nominal_m"] == pytest.approx(7.495, abs=0.003)
    assert w["r_hi_nominal_m"] == pytest.approx(18.737, abs=0.003)
    # -3 dB band 534 to 879 kHz: R = f * 29979.2458 / 1.6e9 per Hz
    assert w["r_lo_3db_m"] == pytest.approx(534e3 * 29979.2458 / 1.6e9, rel=0.01)
    assert w["r_hi_3db_m"] == pytest.approx(879e3 * 29979.2458 / 1.6e9, rel=0.01)


# ---- regulatory arithmetic (cited text is quoted in docs/firmware-asbuilt.md's sibling brief, never interpreted) ----------
def test_regulatory_arithmetic():
    assert cap.dbm_to_mw(30.0) == pytest.approx(1000.0)
    assert cap.mw_to_dbm(25.0) == pytest.approx(13.979, abs=1e-3)       # ETSI EN 300 440 Table 2: 25 mW e.i.r.p.
    assert cap.eirp_dbm(24.43, 10.0) == pytest.approx(34.43)
    # FCC 15.249(a): 50 mV/m at 3 m; P = (E d)^2 / 30 = 0.15^2 / 30 = 0.75 mW
    assert cap.eirp_from_field_dbm(0.050, 3.0) == pytest.approx(10 * math.log10(0.75), abs=1e-9)
    assert cap.eirp_from_field_dbm(0.050, 3.0) == pytest.approx(-1.249, abs=1e-3)
    # sweep inside the allocation
    assert cap.overlap_hz(5.6e9, 300e6, cap.ISM_HZ) == pytest.approx(150e6)
    assert cap.overlap_hz(5.2e9, 800e6, cap.ISM_HZ) == pytest.approx(150e6)
    assert cap.overlap_hz(5.7e9, 100e6, cap.ISM_HZ) == pytest.approx(75e6)
    assert cap.overlap_hz(5.2e9, 100e6, cap.ISM_HZ) == 0.0
    assert cap.overlap_hz(5.6e9, 300e6, cap.FCC_247_HZ) == pytest.approx(125e6)


# ---- firmware ADF4158 arithmetic ---------------------------------------------------------------------------------
def test_adf4158_as_built_chirp_hand_calculation():
    a = cap.adf4158_words(5.2e9, 800e6, 100e-6, 10e-6)
    # PFD 40 MHz / 1; N = 5.2 GHz / 40 MHz = 130 exactly, FRAC 0
    assert (a["pfd_hz"], a["n"], a["frac_msb"], a["frac_lsb"]) == (40e6, 130, 0, 0)
    # step timer 25 ns (CLK1 = 1): 100 us is 4000 steps of 200 kHz; delay 10 us is 400 counts
    assert (a["clk1"], a["steps"], a["delay_word"]) == (1, 4000, 400)
    # fres = 40e6 / 2^25 = 1.19209 Hz; 200 kHz / (fres 2^15) = 5.12 so the offset is 3 and DEV = 200e3 / (fres 8) = 20971.5 -> 20972
    assert a["fres_hz"] == pytest.approx(1.1920929, rel=1e-6)
    assert (a["dev_offset"], a["dev"]) == (3, 20972)
    # DEV is rounded: 20972 * 8 * fres = 200004.58 Hz per step, so the sweep is 800.018 MHz (23 ppm over)
    assert a["fdev_hz"] == pytest.approx(20972 * 8 * 40e6 / 2 ** 25, rel=1e-12)
    assert a["bw_actual_hz"] == pytest.approx(800.0183e6, rel=1e-6)
    w = a["words"]
    assert w["R7"] == 0x78C87                              # bits 18..15 set, 400 << 3, address 7
    assert w["R6"] == (4000 << 3) | 6 == 0x7D06
    assert w["R5"] == 0x1A8F65                             # 3 << 19 | 20972 << 3 | 5
    assert w["R4"] == 0x780084
    assert w["R3"] == 0x43
    assert w["R2"] == 0x1E40800A                           # CSR, CP code 14, prescaler 8/9, R = 1, CLK1 = 1
    assert w["R1"] == 0x1
    assert w["R0"] == 0xF8410000                           # ramp on, muxout 15, INT 130


def test_adf4158_other_chirps():
    a = cap.adf4158_words(5.6e9, 300e6, 1e-3, 10e-6)
    assert (a["n"], a["steps"], a["delay_word"]) == (140, 40000, 400)
    assert a["dev_offset"] == 0                            # 7.5 kHz per step is under fres * 2^15 = 39.06 kHz
    assert a["dev"] == round(7500 / (40e6 / 2 ** 25)) == 6291
    assert a["words"]["R6"] == (40000 << 3) | 6
    # the 20 MHz PFD option of commit fa60e8b (R = 2): N doubles, steps double (12.5 ns... timer 50 ns)
    b = cap.adf4158_words(5.2e9, 800e6, 100e-6, 10e-6, r_counter=2)
    assert (b["pfd_hz"], b["n"], b["steps"], b["delay_word"]) == (20e6, 260, 2000, 200)
    assert (b["words"]["R2"] >> 15) & 0x1F == 2
    # ramp delay too long for 12 bits: 5 ms is 200000 counts at 40 MHz -> CLK1 = ceil(200000 / 4095) with the firmware's +4094 rounding
    c = cap.adf4158_words(5.6e9, 300e6, 1e-3, 5e-3)
    assert c["clk1"] == (200000 + 4094) // 4095 == 49
    assert c["delay_word"] == 200000 // 49 == 4081


# ---- outputs -------------------------------------------------------------------------------------------------------
def test_fir20_copy_is_the_firmware_lowpass():
    taps = cap.lp.read_coe(cap.FIR_LP_COE)
    assert len(taps) == 120
    # a low-pass: unity-ish gain at 100 kHz, deep stopband beyond 2 MHz (hand-read from the coefficient file's response)
    assert cap.lp.fir_gain(1e5, taps) > 3.0
    assert cap.lp.fir_gain(5e6, taps) < 0.05 * cap.lp.fir_gain(1e5, taps)


def test_outputs_written_and_follow_a_changed_target_set(tmp_path, monkeypatch):
    base = yaml.safe_load((ROOT / "analysis/targets/default.yaml").read_text())
    alt = copy.deepcopy(base)
    alt["name"] = "altcap"
    alt["design"]["chirp_bandwidth_hz"]["value"] = 150e6
    alt["design"]["freq_min_ghz"]["value"] = 5.725
    alt["design"]["freq_max_ghz"]["value"] = 5.875
    alt["performance"]["chirp_duration_s"]["value"] = 500e-6
    (tmp_path / "targets").mkdir()
    (tmp_path / "targets" / "altcap.yaml").write_text(yaml.safe_dump(alt))
    monkeypatch.setattr(tgt, "TARGETS_DIR", tmp_path / "targets")
    out = tmp_path / "out"
    d = cap.run("altcap", out)
    row = d["chirp_rows"]["target"]
    assert row["bw_hz"] == 150e6 and row["t_s"] == 500e-6
    assert row["range_res_m"] == pytest.approx(0.99931, abs=1e-5)
    assert row["window"]["2rx"]["r_lo_nominal_m"] == pytest.approx(4e5 * C * 500e-6 / 3e8, rel=1e-9)
    # inside the allocation entirely
    assert d["regulatory"]["sweeps"]["target"]["inside_ism_hz"] == pytest.approx(150e6)
    for stem in ("beat_vs_range", "range_window", "if_response", "range_resolution", "velocity", "max_range", "noise_floor", "ism_band"):
        assert (out / f"{stem}.png").stat().st_size > 5000
    for name in ("beat_vs_range.csv", "range_window.csv", "if_response.csv", "range_resolution.csv", "velocity.csv", "max_range.csv",
                 "noise_floor.csv", "ism_band.csv", "capability.json", "firmware_chirp_registers.csv", "power_vs_quoted_limits.csv"):
        assert (out / name).is_file()


def test_committed_capability_json_is_current():
    import json
    p = ROOT / "analysis/30_requirements/capability/capability.json"
    stored = json.loads(p.read_text())
    d = cap.run("default", write=False)
    # the as-built numbers do not depend on the target set; the target-set rows do, so only these are compared
    h = cap.headline(d)
    assert stored["headline"]["asbuilt_chirp"] == pytest.approx(json.loads(json.dumps(h["asbuilt_chirp"])))
    assert stored["headline"]["nf_db"]["2rx"]["as_built"] == pytest.approx(d["nf_db"]["2rx"]["as_built"])
    assert stored["firmware_commit"] == cap.FW_COMMIT == "cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5"
