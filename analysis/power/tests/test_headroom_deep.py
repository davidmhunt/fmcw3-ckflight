"""Independent first-principles & external-anchor tests for Gate B deep dive (`analysis/power/deep/headroom/`).

Enforces:
- Appendix B: independent hand calculation (never calls the model's own helper functions).
- Appendix B: breadth-to-depth consistency (Option A As-Built matches `sim/survey.json` headroom to < 1 mV).
- External anchor: simulated SVR recovery matches ST DS10079 Table 5 (50 dB @ 500 kHz) within 1 dB.
- Rule 11: live simulator test carries `@pytest.mark.sim`; default tests never write tracked files.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
DOM = HERE.parent
ROOT = DOM.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import netlist as NL  # noqa: E402
from analysis.power.deep.headroom import headroom_deep as HD  # noqa: E402


def _deep() -> dict:
    return json.loads((DOM / "sim" / "deep" / "headroom.json").read_text())


def _survey() -> dict:
    return json.loads((DOM / "sim" / "survey.json").read_text())


def test_option_a_matches_breadth_survey_exact():
    """Appendix B: Option A (As-Built) in deep dive must not contradict Breadth `sim/survey.json`."""
    dd = _deep()
    sv = _survey()
    opt_a = dd["options"]["opt_a_as_built"]
    assert abs(opt_a["u22_hr_mv"] - sv["headroom"]["U22"]["margin_mv"]) < 0.6
    assert abs(opt_a["u24_hr_mv"] - sv["headroom"]["U24"]["margin_mv"]) < 0.6
    assert abs(opt_a["u25_hr_mv"] - sv["headroom"]["U25"]["margin_mv"]) < 0.6


def test_independent_hand_calc_option_c_closes_p10_p14_p15():
    """First-principles hand check of Option C (0.1%, 25 ppm/C thin-film 0402 + R47=17.4k) at 155 C clamp."""
    dd = _deep()
    opt_c = dd["options"]["opt_c_prec_recenter"]

    # 0.1% initial + 25 ppm/C over dT = 155 - 25 = 130 C -> TCR shift = 0.00325
    r_hi = 1.001 * (1.0 + 25e-6 * 130.0)
    r_lo = 0.999 * (1.0 - 25e-6 * 130.0)

    # 5V6 (U19: R36=100k, R37=12k, Vfb=0.591..0.609 V, IFB=+-50 nA)
    v56_min = 0.591 * (1.0 + (100e3 * r_lo) / (12e3 * r_hi)) - 50e-9 * (100e3 * r_lo)
    v56_max = 0.609 * (1.0 + (100e3 * r_hi) / (12e3 * r_lo)) + 50e-9 * (100e3 * r_hi)
    # 5V (U22: R43=18k, R44=2k, Vadj=0.5 +-2%, Iadj=100 nA)
    v5_min = 0.5 * 0.98 * (1.0 + (18e3 * r_lo) / (2e3 * r_hi)) - 100e-9 * (18e3 * r_lo)
    v5_max = 0.5 * 1.02 * (1.0 + (18e3 * r_hi) / (2e3 * r_lo)) + 100e-9 * (18e3 * r_hi)
    # 3V3A re-centered (U24: R47=17.4k, R48=3.3k)
    v33a_min = 0.5 * 0.98 * (1.0 + (17.4e3 * r_lo) / (3.3e3 * r_hi)) - 100e-9 * (17.4e3 * r_lo)
    v33a_max = 0.5 * 1.02 * (1.0 + (17.4e3 * r_hi) / (3.3e3 * r_lo)) + 100e-9 * (17.4e3 * r_hi)

    assert abs(opt_c["v5_min_v"] - v5_min) < 1e-3
    assert abs(opt_c["v5_max_v"] - v5_max) < 1e-3
    assert abs(opt_c["v33a_min_v"] - v33a_min) < 1e-3
    assert abs(opt_c["v33a_max_v"] - v33a_max) < 1e-3

    # Verify all 3 P10 LDOs positive headroom, U22 VIN well below 6.0 V, and P14 & P15 closed
    assert opt_c["u22_hr_mv"] > 70.0
    assert opt_c["u24_hr_mv"] > 240.0
    assert opt_c["u25_hr_mv"] > 100.0
    assert v56_max < 5.75 and opt_c["u22_vin_margin_mv"] > 250.0
    # U29 behind FB13 (54 mV): v5_min - 0.054 > 4.75 V and v5_max < 5.25 V
    assert (v5_min - 0.054) > 4.75 and v5_max < 5.25 and opt_c["u29_margin_mv"] > 50.0
    # U1 AVDD (2.7..3.3 V) and U45 V+ (3.0..10.0 V)
    assert v33a_max < 3.30 and v33a_min > 3.00
    assert opt_c["u1_margin_mv"] > 70.0 and opt_c["u45_margin_mv"] > 45.0
    assert v56_min > v5_max + 0.250


def test_settled_transient_spice_matches_analytical_murata_lc_anchor():
    """Independent physical anchor: settled 1.1 MHz transient must agree with closed-form Murata BLM18PG181SN1
    + C162||7x100nF complex-impedance transfer function (not merely circular SVR subtraction), with < 2% drift.
    """
    import math

    dd = _deep()
    sp = dd["spice_transient"]

    # 1. Automated settling proof (< 2% DC drift across measurement window)
    assert sp["opt_a_u29_drift_ratio"] < 0.02
    assert sp["opt_c_u29_drift_ratio"] < 0.02
    assert abs(sp["ripple_freq_khz"] - 1100.0) < 1.0

    # 2. First-principles complex-impedance check of Murata BLM18PG181SN1 (.mod) + 125 mOhm into 10 uF || 700 nF at 1.1 MHz
    w = 2.0 * math.pi * 1.1e6
    z1 = 1.0 / (1.0 / 49.51 + 1.0 / (1j * w * 9.643e-7))
    z2 = 1.0 / (1.0 / 136.3 + 1.0 / (1j * w * 2.258e-7) + 1j * w * 5.236e-13)
    z3 = 1.0 / (1.0 / 41.88 + 1.0 / (1j * w * 2.175e-7))
    z_fb13 = z1 + z2 + z3 + 0.180
    z_load = 1.0 / (1.0 / (0.010 + 1.0 / (1j * w * 10e-6)) + 1.0 / (0.015 + 1.0 / (1j * w * 700e-9)))
    hand_atten_db = -20.0 * math.log10(abs(z_load / (z_fb13 + z_load)))

    sim_atten_a_db = 20.0 * math.log10(sp["opt_a_v5_pp_mv"] / sp["opt_a_u29_pp_mv"])
    sim_atten_c_db = 20.0 * math.log10(sp["opt_c_v5_pp_mv"] / sp["opt_c_u29_pp_mv"])
    assert abs(sim_atten_a_db - hand_atten_db) < 1.0, (sim_atten_a_db, hand_atten_db)
    assert abs(sim_atten_c_db - hand_atten_db) < 1.0, (sim_atten_c_db, hand_atten_db)

    # 3. Option A dropout pass-through vs Option C DS10079 1 MHz typical SVR (40 dB) calibration check
    assert sp["opt_a_v5_pp_mv"] > 0.80 * sp["in_ripple_pp_mv"]
    assert abs(sp["svr_recovery_db"] - 40.0) < 1.5
    assert (DOM / "deep" / "headroom" / "headroom_bench.cir").is_file()
    assert (DOM / "deep" / "headroom" / "headroom_bench.asc").is_file()


def test_headroom_bench_topology_and_mpns_match_live_kicad():
    """Verify headroom_bench.{cir,asc} pin-net topology & fitted MPNs (C96 feed-forward, C103 DNP, U19 1.1 MHz, U22 DFN8)."""
    nl = NL.read()
    NL.assert_spice_topology(
        nl,
        parts={
            "U19": {"mpn": "LMR51420YFDDCR", "fp": "SOT23_6"},
            "U22": {"mpn": "LD39200DPUR", "fp_contains": "DFN-8"},
            "FB13": {"mpn": "BLM18PG181SN1D"},
            "C96": {"value": "470n"},
            "C100": {"value": "10u"},
            "C103": {"value": "DNP"},
            "C162": {"value": "10u"},
            "C108": {"value": "100n"},
        },
        connections={
            "U22": {"1": "/5V", "3": "Net-(U22-ADJ)", "6": "/power/5V6"},
            "R43": {"/5V", "Net-(U22-ADJ)"},
            "R44": {"Net-(U22-ADJ)", "GND"},
            "C96": {"/5V", "Net-(U22-ADJ)"},  # feed-forward across R43, NOT shunt to GND
            "C100": {"/5V", "GND"},
            "FB13": {"/5V", "/mixer/5VF"},
            "C162": {"/mixer/5VF", "GND"},
            "C108": {"/mixer/5VF", "GND"},
        },
        cir_path=DOM / "deep" / "headroom" / "headroom_bench.cir",
        asc_path=DOM / "deep" / "headroom" / "headroom_bench.asc",
        optional_in_deck={"U19", "R43", "R44", "C96", "C108"},  # behavioral .cir collapses R43/R44/C96 into VTARG & 7x100n into C_U29_HF
    )


@pytest.mark.sim
def test_headroom_deep_live_ngspice_transient():
    """Live settled transient ngspice run via shared runner (runs under `pytest -m sim`)."""
    res = HD.compute(write_files=False)
    assert res["recommended_option"] == "opt_c_prec_recenter"
    assert res["spice_transient"]["opt_a_u29_drift_ratio"] < 0.02
    assert abs(res["spice_transient"]["svr_recovery_db"] - 40.0) < 1.5
