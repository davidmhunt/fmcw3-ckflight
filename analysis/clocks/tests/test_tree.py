"""brd-08 step 6 (CLK-05, CLK-06): the clock-tree model against hand arithmetic that does not call it.

Each check re-derives a number from the sheets' constants with plain Python: the level margins from power.yaml's pin voltages, the edge from
tr = 2.2 R C, the jitter-limited SNR from -20 log (2 pi f t).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis.clocks.models import tree as T  # noqa: E402

RES = T.analyse()


def row(case: str, key: str) -> dict:
    return next(r for r in RES["rows"] if r["case"] == case and r["id"] == key)


def test_constants_match_their_sheet_pages():
    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    assert T.TABLE.problems({e["id"] for e in entries}) == []
    errs = T.TABLE.verify_pdf_tables(entries)
    assert errs == [], "\n".join(errs)


def test_netlist_connections_are_the_ones_the_model_assumes():
    nf = T.netlist_facts()          # asserts every connection of the tree
    assert (nf["r13"], nf["r15"], nf["r16"], nf["r21"]) == (33.0, 33.0, 33.0, 33.0)
    assert nf["c308"] == 10e-9 and (nf["r91"], nf["r92"]) == (4700.0, 10000.0)


def test_power_rails_are_read_at_the_right_pins():
    rl = T.rails()
    assert rl["u6"]["rail"] == "3V3D" and rl["adc"]["rail"] == "ADC_3V0" and rl["adf"]["rail"] == "3V3A"
    assert rl["adc"]["typ"] == 3.0 and rl["adc"]["min"] < 3.0 < rl["adc"]["max"]


def test_adc_clock_pin_against_vdd_plus_0p3_by_hand():
    """N4: the ADC's clock pins take VDD + 0.3 V; U6 swings to its own 3V3D, 3.29964 V typ and 3.366 V at +2 %."""
    r = row("tree@adc", "level_abs")
    assert abs(r["margin_typ"] - ((3.0 + 0.3) - 3.29964)) < 1e-4          # +0.4 mV: no margin at all
    assert abs(r["margin"] - ((2.94 + 0.3) - 3.366)) < 1e-4               # -0.126 V
    assert r["status"] == "fail" and r["margin_typ"] > 0 > r["margin"]


def test_other_loads_keep_their_margin():
    assert row("tree@fpga", "level_abs")["margin"] > 0.4                  # VCCO + 0.55 V
    assert 0.05 < row("tree@refin", "level_abs")["margin"] < 0.1          # AVDD min 3.14 + 0.3 - 3.366
    assert row("tree@refin", "level_swing")["value"] > 0.4 * 8


def test_edge_is_2p2_rc_and_equals_the_sheet_at_its_own_load():
    """With no series resistor and 15 pF the model gives back the sheet's 2 and 3 ns."""
    assert abs(T.edge_ns(T.driver_ohm(2.0), 0.0, 15e-12) - 2.0) < 1e-9
    assert abs(T.edge_ns(T.driver_ohm(3.0), 0.0, 15e-12) - 3.0) < 1e-9
    e = RES["edges"]["adc"]
    by_hand = 2.2 * (3.0e-9 / (2.2 * 15e-12) + 33.0) * 9e-12 * 1e9
    assert abs(e["tr_max_ns"] - by_hand) < 1e-9
    assert e["tr_max_ns"] > e["tr_typ_ns"] > 0
    for k in ("fpga", "adc", "refin"):
        assert RES["edges"][k]["tr_max_ns"] < 12.5                        # reaches 90 % inside the half period


def test_periodic_wave_reaches_both_rails_and_is_continuous():
    w = T.periodic_wave(3.3, 1.0e-9)
    assert w["v_lo"] < 0.01 and w["v_hi"] > 3.29
    v = np.array(w["v"])
    assert abs(v[0] - w["v_lo"]) < 1e-9 and abs(v[-1] - w["v_lo"]) < 0.02   # one period closes on itself
    slow = T.periodic_wave(3.3, 12.5e-9)                                   # tau = half period: never reaches the rails
    assert slow["v_lo"] > 0.5 and slow["v_hi"] < 2.8


def test_dcs_state_and_pulse_width_by_hand():
    m = RES["adc_mode"]
    assert abs(m["ratio"] - 10.0 / 14.7) < 1e-12 and m["dcs_on"] and abs(m["nearest"] - 2 / 3) < 1e-12
    r = row("tree@adc", "pulse_width")
    assert abs(r["value"] - 0.45 * 25.0) < 1e-9 and abs(r["margin"] - (11.25 - 5.0)) < 1e-9
    assert 11.25 < T.ADC_T_DCS_OFF_NS                                       # without the stabiliser it would fail


def test_c308_worst_case_is_below_the_y2_minimum():
    r = row("tree@y2_u6", "c308_dc_cut")
    assert abs(r["value"] - 10.0 * 0.9 * 0.85) < 0.01 and r["status"] == "flag" and r["margin"] < 0


def test_y2_frequency_against_the_adc_limit():
    r = row("tree@y2_u6", "y2_ftol_vs_adc_fs")
    assert abs(r["value"] - 40.0 * (1 + 2.0e-6)) < 1e-9 and r["margin"] < 0


def test_jitter_integral_against_a_flat_floor_and_the_snr_formula():
    """A flat -162 dBc/Hz over 1 MHz to 20 MHz: sigma^2 = 2 L B, jitter = sigma / (2 pi f0). The chart is that flat from 1 MHz, so the model stays above it."""
    floor = 2 * 10 ** (-16.2) * 19e6
    j_floor = math.sqrt(floor) / (2 * math.pi * 40e6)
    j = RES["jitter"]
    assert j["y2_s"] > j_floor and j["y2_5mhz_s"] < j["y2_s"]
    assert abs(j["clock_s"] - math.hypot(j["y2_s"], 80e-15)) < 1e-18
    assert abs(T.snr_jitter_db(3e6, 0.2e-12) - (-20 * math.log10(2 * math.pi * 3e6 * 0.2e-12))) < 1e-12
    assert abs(T.snr_jitter_db(10e6, 1e-12) - 84.0) < 0.1                   # 1 ps at 10 MHz is the well-known 84 dB
    two, three = j["snr"][2e6], j["snr"][3e6]
    assert two["clock_only"] > three["clock_only"] + 3.0                    # 3 / 2 in frequency is 3.5 dB
    assert 0 <= three["degradation_db"] < 0.01 and three["with_clock"] < 71.4
    assert three["jitter_limit_total"] > 71.4
