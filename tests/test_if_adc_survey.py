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
    assert n["if_v200_nv_used_worst"] < n["if_v200_nv_typ"]             # the audit's point: the worst case took a lower noise
    assert n["if_v200_nv_lowest_gain"] > n["if_v200_nv_typ"]            # the lowest-gain corner's own run is higher
    assert n["nf_worst_local_db_with_lowest_gain_noise"] > n["nf_worst_local_db_now"]


def test_channel_match_inside_its_tied_leg_bound():
    m = J("large_signal.json")["match"]
    assert m["bound_holds"]
    assert m["phase_diff_deg"]["max_abs"][2] < m["stacked_phase_spread_deg"][2]


def test_survey_json_is_current():
    import survey
    assert survey.main(["--check"]) == 0


def test_large_signal_circuits_are_current():
    import large_signal
    assert large_signal.main(["--check"]) == 0
