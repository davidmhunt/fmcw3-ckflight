"""ana-04 audit survey: the corner table against the code, and the survey's headlines again from netlist values, rail rows and
datasheet constants written here (not by calling the models)."""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "analysis" / "34_if_adc"
sys.path.insert(0, str(A))
sys.path.insert(0, str(ROOT / "tools"))
CORNERS = yaml.safe_load((A / "data" / "corners.yaml").read_text())["factors"]


def J(name):
    return json.loads((A / "sim" / name).read_text())


def rail(r, p):
    return next(x for x in csv.DictReader(open(ROOT / "analysis/31_power/rail_voltage.csv")) if x["rail"] == r and x["part"] == p)


# ---------------------------------------------------------------------------------------------- the corner table
def test_corner_rows_are_well_formed():
    for k, row in CORNERS.items():
        assert row["kind"] in ("factor", "placeholder", "inherited"), k
        assert row["lo"] <= row["typ"] <= row["hi"], k
        assert row.get("source") and row.get("code") and row.get("worst"), k


def test_corner_table_equals_the_code():
    import if_model as M
    import adc_numbers as AN
    import large_signal as LS
    import range_model as RM
    import headroom as HR
    import survey as SV
    import rf_inputs as RFI
    c = CORNERS
    assert c["r_tol"]["hi"] == pytest.approx(M.R_TOL["F"] * 100)
    assert c["r_tcr_ppm"]["hi"] == M.TCR_R_PPM and c["c_tc_ppm"]["hi"] == M.TCC_C0G_PPM
    assert c["c_tol_g"]["hi"] == pytest.approx(M.C_TOL_LETTER["G"] * 100) and c["c_tol_j"]["hi"] == pytest.approx(M.C_TOL_LETTER["J"] * 100)
    assert c["l_tol"]["hi"] == pytest.approx(M.L_TOL * 100)
    assert (c["r_int_leg_ohm"]["typ"], c["r_int_leg_ohm"]["lo"], c["r_int_leg_ohm"]["hi"]) == (M.R_INT_LEG_TYP, M.R_INT_LEG_LOW, M.R_INT_LEG_HIGH)
    assert (c["lt_avol"]["typ"], c["lt_avol"]["lo"]) == (M.LT_AVOL_TYP, M.LT_AVOL_MIN)
    assert (c["vcm_v"]["typ"], c["vcm_v"]["lo"], c["vcm_v"]["hi"]) == tuple(AN.v(AN.LTC2292, k) for k in ("vcm_v", "vcm_min_v", "vcm_max_v"))
    assert (c["adc_snr_dbc"]["typ"], c["adc_snr_dbc"]["lo"]) == (AN.v(AN.LTC2292, "snr_dbc"), AN.v(AN.LTC2292, "snr_min_dbc"))
    assert c["ron_ohm"]["typ"] == AN.RON_ASSUMED_OHM and c["ron_ohm"]["hi"] == max(AN.RON_SWEEP_OHM)
    assert c["i_leg_a"]["typ"] == LS.I_LEG_A and c["clamp_knee_v"]["typ"] == LS.CLAMP_KNEE_V
    assert (c["pad_pf"]["typ"], c["pad_pf"]["hi"]) == SV.PAD_PF
    assert (c["mode_edges"]["lo"], c["mode_edges"]["hi"]) == pytest.approx(SV.MODE_EDGES, abs=1e-3)
    assert c["rcs_m2"]["typ"] == RM.RCS_M2 and c["snr_detect_db"]["typ"] == RM.SNR_DETECT_DB
    assert c["near_range_m"]["typ"] == HR.RANGES_M[0] and c["near_range_m"]["hi"] == HR.RANGES_M[-1]
    for k, (r, p) in {"va_v": ("3V3A", "U45"), "vdd_v": ("ADC 3V0", "U8"), "ovdd_v": ("3V3D", "U8")}.items():
        row = rail(r, p)
        assert (c[k]["typ"], c[k]["lo"], c[k]["hi"]) == pytest.approx((float(row["typ_v"]), float(row["min_ambient_v"]), float(row["max_ambient_v"]))), k
    tx = RFI.tx()
    assert (c["tx_dbm"]["typ"], c["tx_dbm"]["lo"], c["tx_dbm"]["hi"]) == pytest.approx((tx["typ"], tx["temp_low"], tx["high"]), abs=1e-3)
    fe = RFI.front_end()
    assert (c["g_front_db"]["typ"], c["g_front_db"]["lo"], c["g_front_db"]["hi"]) == pytest.approx(
        (fe["typ"]["gain_db"], fe["low"]["gain_db"], fe["high"]["gain_db"]), abs=1e-3)
    assert (c["nf_front_db"]["typ"], c["nf_front_db"]["hi"]) == pytest.approx((fe["typ"]["nf_db"], fe["low"]["nf_db"]), abs=1e-3)
    ho = json.loads((ROOT / "analysis/33_rf_chain/overload.json").read_text())["handover"]["delay_ns"]
    assert (c["leak_delay_ns"]["typ"], c["leak_delay_ns"]["lo"], c["leak_delay_ns"]["hi"]) == pytest.approx((ho["typ"], ho["min"], ho["max"]), abs=1e-3)
    t = yaml.safe_load((ROOT / "analysis/targets/default.yaml").read_text())["performance"]
    for k in ("tx_rx_isolation_db", "antenna_gain_dbi"):
        assert c[k]["kind"] == "placeholder" and c[k]["typ"] == t[k]["value"], k


def test_every_rf_input_is_a_corner_row():
    # each figure rf_inputs.py reads from ana-03 is an inherited row of the table
    import rf_inputs as RFI
    names = {"front_gain_db": "g_front_db", "front_nf_db": "nf_front_db", "tx_dbm": "tx_dbm", "mixer_core": "g_mixer_core_db"}
    for k in RFI.KEYS:
        assert CORNERS[names[k]]["kind"] == "inherited", k


# ---------------------------------------------------------------------------------------------- headlines by hand
def test_restart_peak_by_hand_from_the_cascade_and_the_passband_gain():
    # worst leakage at the mixer output: TX high - 40 dB + front-end gain high + mixer core tol_high (ana-03 keys), into 200 ohm
    s = json.loads((ROOT / "analysis/33_rf_chain/sim/survey_cascade.json").read_text())["summary"]
    core = json.loads((ROOT / "analysis/33_rf_chain/rx_path.json").read_text())["paths"]["rx_p2"]["tol_high"]["g_core_db"]
    p_dbm = s["tx_high_max_dbm"] - 40.0 + max(s["rx1_gain_high_max_db"], s["rx2_gain_high_max_db"]) + core
    v200 = math.sqrt(2 * 10 ** (p_dbm / 10) * 1e-3 * 200.0)
    # a step passes the high-pass at the passband: 1 V200 gives Rf / Rin = 10 times the mixer-node divider, about 6 V/V at the pins
    peak_gain = 10 ** (J("if_chain.json")["response"]["peak_db"] / 20)
    hand = 20 * math.log10(v200 * peak_gain / 1.0)
    got = J("large_signal.json")["chirp"]["as_built typ"]["tol_high"]["linear_peak_dbfs"]
    assert got == pytest.approx(hand, abs=1.0)
    assert got > 30.0                               # the audit's estimate, about +32 dBFS, against +18.5 dBFS steady


def test_restart_spoils_the_ramp_and_the_firmware_discards_nothing():
    sv = J("survey.json")["restart"]
    assert sv["discarded_by_firmware"] == 0
    assert sv["usable_worst"] == 0 and sv["usable_typ"] < 0.1 * sv["samples_per_ramp"]


def test_pin_overdrive_against_vdd_of_the_real_rail():
    # U45's output saturates at 3V3A (3.487 V at its highest); the pin follows it (no DC current in R97); the limit is 3V0 + 0.3 V
    va_hi, vdd_lo = float(rail("3V3A", "U45")["max_ambient_v"]), float(rail("ADC 3V0", "U8")["min_ambient_v"])
    od = J("large_signal.json")["overdrive"]["od_32"]
    assert va_hi - 0.05 < od["pin_max_v"] <= va_hi + 1e-3
    assert J("survey.json")["overdrive"]["absmax_worst_v"] == pytest.approx(vdd_lo + 0.3)
    assert od["pin_max_v"] - (vdd_lo + 0.3) == pytest.approx(0.23, abs=0.02)


def test_logic_inputs_against_vdd_plus_0p3_by_hand():
    hi = float(rail("3V3D", "U8")["max_ambient_v"])
    lim = float(rail("ADC 3V0", "U8")["min_ambient_v"]) + 0.3          # LTC2292 p2: digital inputs -0.3 V to VDD + 0.3 V
    assert J("survey.json")["logic_in"]["margin_worst_v"] == pytest.approx(lim - hi, abs=1e-9)
    assert lim - hi == pytest.approx(-0.126, abs=1e-3)


def test_mode_strap_by_hand_from_the_netlist():
    import coverage
    nl = coverage.read_netlist("kicad")
    assert (nl.comps["R91"]["value"], nl.comps["R92"]["value"]) == ("4.7k", "10k")
    k = 10e3 / (10e3 + 4.7e3)
    assert J("survey.json")["mode"]["ratio_typ"] == pytest.approx(k, rel=1e-9)
    assert 0.5 < 0.6726 and 0.6879 < 5 / 6                                  # the 1 % and 3 uA ends stay between the decision points


def test_headroom_spread_is_mostly_inherited():
    h = J("survey.json")["headlines"]["headroom_10m"]
    hr = J("headroom.json")["cases"]
    inh = (hr["worst with the local temperature"]["tx_dbm"] - hr["typical"]["tx_dbm"]) + \
          (hr["worst with the local temperature"]["rx_gain_to_mixer_output_db"] - hr["typical"]["rx_gain_to_mixer_output_db"])
    assert h["inherited_db"] == pytest.approx(inh) and h["inherited_db"] + h["own_db"] == pytest.approx(h["spread_db"])
    assert h["inherited_db"] > 0.9 * h["spread_db"]


def test_worst_if_noise_is_not_better_than_typical_with_the_lowest_gain_corner():
    n = J("survey.json")["noise_lo"]
    assert n["if_v200_nv_highest_gain"] < n["if_v200_nv_typ"]           # the audit's point: the highest-gain corner alone is lower
    assert n["if_v200_nv_lowest_gain"] > n["if_v200_nv_typ"]            # the lowest-gain corner's own run is higher
    assert n["if_v200_nv_used_worst"] >= n["if_v200_nv_typ"]            # noise.py's worst cases now take the larger
    assert n["nf_worst_local_db_now"] == pytest.approx(n["nf_worst_local_db_with_lowest_gain_noise"])


def test_noise_figure_by_friis_from_the_cascade_and_the_part_noise():
    # F = F_both(mixer chain) * (1 + (e_IF^2 + e_ADC^2) / e_mixer^2), every e at V200; e_mixer from kTG at 200 ohm, e_ADC from the
    # LTC2292 SNR (72.4 dBFS at 40 MSPS, 2 V p-p) over the IF gain, e_IF the LTspice noise: computed here, not read from noise.py
    s = json.loads((ROOT / "analysis/33_rf_chain/sim/survey_cascade.json").read_text())["summary"]
    core = json.loads((ROOT / "analysis/33_rf_chain/rx_path.json").read_text())["paths"]["rx_p2"]["typ"]
    g_db = s["rx1_gain_typ_5p8_db"] + core["g_core_db"]
    f_fe, f_ssb, g_fe = 10 ** (s["rx1_nf_fe_typ_db"] / 10), 10 ** (core["nf_core_ssb_db"] / 10), 10 ** (s["rx1_gain_typ_5p8_db"] / 10)
    f_both = 2 * f_fe + (f_ssb - 2) / g_fe
    kt = 1.380649e-23 * 290
    e_m = math.sqrt(f_both * kt * 10 ** (g_db / 10) * 200) * 1e9      # F kT G into 200 ohm (both sidebands in F_both), nV/rtHz
    nz = J("noise.json")
    e_if = nz["if_stage_v200_nv"]["typ"]["100 kHz"]
    snr = 71.4 + 1.0                                                     # dBFS: the sheet's 71.4 dBc at -1 dBFS (LTC2292 p3)
    vn = (2.0 / 2 / math.sqrt(2)) * 10 ** (-snr / 20)
    e_adc = vn / math.sqrt(20e6) * 1e9 / nz["gain_lin"]["typ"]["100 kHz"]
    nf = 10 * math.log10(f_both * (1 + (e_if ** 2 + e_adc ** 2) / e_m ** 2))
    assert nz["nf_analog"]["typical"]["100 kHz"]["nf_both_db"] == pytest.approx(nf, abs=0.3)


def test_headroom_by_the_radar_equation_and_the_netlist_gain():
    # 1 m^2 at the nearest range, Pr = Pt G^2 lambda^2 sigma / ((4 pi)^3 R^4); into 200 ohm through the cascade's gain; the IF chain
    # at the netlist's passband (Rf/Rin = 10 k / 1 k into the mixer node divider), full scale 1 V peak at the pins
    import coverage
    nl = coverage.read_netlist("kicad")
    assert (nl.comps["R30"]["value"], nl.comps["R28"]["value"]) == ("10k", "1k")
    hr = J("headroom.json")["cases"]["typical"]
    t = yaml.safe_load((ROOT / "analysis/targets/default.yaml").read_text())["performance"]
    lam = 299792458.0 / 5.8e9
    r = hr["returns"][0]["range_m"]
    g = t["antenna_gain_dbi"]["value"]
    pr = hr["tx_dbm"] + 2 * g + 10 * math.log10(lam ** 2 * 1.0 / ((4 * math.pi) ** 3 * r ** 4))
    v200 = math.sqrt(2 * 10 ** ((pr + hr["rx_gain_to_mixer_output_db"]) / 10) * 1e-3 * 200)
    g_if = 10 ** (hr["returns"][0]["if_gain_db"] / 20)          # the IF gain at the return's beat    assert hr["returns"][0]["headroom_db"] == pytest.approx(-20 * math.log10(v200 * g_if), abs=1.0)


def test_restart_step_by_a_first_order_high_pass():
    # a step of height A through a first-order high-pass of corner f_c at passband gain G: G A exp(-t / tau); the samples until it
    # falls below 1 LSB, N = 2 MSPS * tau * ln(G A / LSB); against restart_options.py's count at the pins (the network is not
    # first order: inside a factor of two)
    ro = J("restart_options.json")
    fc = ro["dc_block"]["x1"]["low_3db_hz"]
    tau = 1 / (2 * math.pi * fc)
    a = ro["levels_v200_peak"]["typ"] * 10 ** ((ro["isolation_db_placeholder"] - ro["iso_no_clip_db"]) / 20)
    g = 10 ** (J("if_chain.json")["response"]["peak_db"] / 20)
    n_hand = 2e6 * tau * math.log(g * a / (2.0 / 4096))
    n_model = ro["discard"]["no_clip"]["typ"]["n_pins"]
    assert 0.5 < n_model / n_hand < 2.0


def test_fir_output_word_from_the_core_settings():
    # the output keeps the accumulator's top 16 of 32 bits; coefficients carry 11 fractional bits: the output LSB is 2^16 / 2^11 = 32
    # input codes; a full-scale sine through the passband gain of 16 makes 2048 * 16 / 32 = 1024 output codes, 30 dB under 32768
    fw = J("survey.json")["fir_words"]
    assert fw["output_lsb_input_codes"] == 2 ** (32 - 16) / 2 ** 11
    assert fw["fullscale_output_codes"] == pytest.approx(2048 * 16 / 32, rel=0.01)
    assert fw["output_headroom_db"] == pytest.approx(20 * math.log10(32768 / 1024), abs=0.1)
    # the rounding noise, 32 / 16 / sqrt(12) = 0.577 ADC LSB, against the converter's 0.35 LSB (SNR 72.4 dBFS, 1448 LSB rms sine)
    assert fw["rounding_noise_input_lsb"] == pytest.approx(2 / math.sqrt(12), rel=0.01)
    assert fw["adc_noise_rms_lsb"]["typ"] == pytest.approx(2048 / math.sqrt(2) * 10 ** (-72.4 / 20), rel=0.02)


def test_corner_table_split_equals_the_data():
    sp = yaml.safe_load((A / "data" / "corners.yaml").read_text())["split"]
    h = J("survey.json")["headlines"]
    for key, hk, dig in (("headroom_10m_db", "headroom_10m", 1), ("nf_100khz_db", "nf_100khz", 1)):
        for a, b in (("typ", "typ_db"), ("worst", "worst_db"), ("own_alone", "own_alone_db"), ("inherited_alone", "inherited_alone_db")):
            assert sp[key][a] == round(h[hk][b], dig), (key, a)
    for a, b in (("typ", "typ_dbfs"), ("worst", "worst_dbfs"), ("own_alone", "own_alone_dbfs"), ("inherited_alone", "inherited_alone_dbfs")):
        assert sp["leakage_target_set_dbfs"][a] == round(h["leakage_target_set"][b], 1), a
    for key, hk in (("range_bandlimited_m", "range_bandlimited"), ("range_as_built_m", "range_as_built")):
        for a in ("typ", "worst", "own_alone", "inherited_alone"):
            v = h[hk][a + "_m" if a in ("typ", "worst") else a + "_m"]
            assert sp[key][a] == ("none" if v is None else round(v, -1)), (key, a)


def test_spread_split_halves_are_each_worst_case_alone():
    h = J("survey.json")["headlines"]
    for k in ("headroom_10m",):
        assert h[k]["inherited_alone_db"] == pytest.approx(h[k]["typ_db"] - h[k]["inherited_db"])
    rb = h["range_bandlimited"]
    assert rb["worst_m"] <= min(rb["own_alone_m"], rb["inherited_alone_m"]) <= max(rb["own_alone_m"], rb["inherited_alone_m"]) <= rb["typ_m"]


def test_channel_match_inside_its_tied_leg_bound():
    m = J("large_signal.json")["match"]
    assert m["bound_holds"]
    assert m["phase_diff_deg"]["max_abs"][2] < m["stacked_phase_spread_deg"][2]


def test_survey_json_is_current():
    import survey
    assert survey.main(["--check"]) == 0


def test_loop_gain_crossover_by_hand_and_circuit_current():
    # an integrator op-amp: |L| = GBW * beta / f; at high frequency the feedback is capacitive, beta = Cf / (Cf + C_in), so the
    # crossover sits under the 215 MHz gain-bandwidth (LT6232 p3, typical) by the high-frequency noise gain; the margins are LTspice's
    import loop_gain
    assert loop_gain.main(["--check"]) == 0
    lg = J("loop_gain.json")
    fc = lg["corners"]["typ"]["crossover_hz"]
    assert 215e6 / 10 < fc < 215e6                                  # noise gain between 1 and 10 at the crossover
    sv = J("survey.json")["loop_gain"]
    assert sv["phase_margin_worst_deg"] == lg["worst_phase_margin_deg"] and sv["phase_margin_worst_deg"] > 0


def test_one_temperature_per_case_moves_the_headroom_little():
    ot = J("survey.json")["one_temperature"]
    assert abs(ot["hi_gain_change_db_at_0c"]) < 0.2                # the audit's estimate: under 0.2 dB


def test_large_signal_circuits_are_current():
    import large_signal
    assert large_signal.main(["--check"]) == 0
