"""Step 1: the capacitor model by hand arithmetic from the sheet's own numbers."""
from __future__ import annotations

import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.supply_noise import inputs as IN
from analysis.supply_noise.models import caps as CP


def test_bias_loss_at_the_sheets_grid_points():
    assert CP.bias_loss(0.0) == 0.0
    assert abs(CP.bias_loss(10.0) - 0.776) < 1e-9 and abs(CP.bias_loss(25.0) - 0.927) < 1e-9
    assert abs(CP.bias_loss(7.0) - (0.589 + (0.704 - 0.589) / 2)) < 1e-9          # linear between 6 V and 8 V
    assert CP.bias_loss(40.0) == CP.bias_loss(25.0)                                 # held at the last point


def test_ten_uf_at_the_12v_rail_matches_the_power_handover_per_part():
    # the hand-over derates the 10 uF 25 V part at 12 V: typical 10 uF x (1 - loss(12 V)) = 1.87 uF
    typ = CP.part_capacitance("CL21A106KAYNNNE", 10e-6, 12.0)["typ"]
    assert abs(typ - 10e-6 * (1 - 0.813)) < 1e-12
    p = {r: v for r, v in IN.v12_input_caps()["jack"]["parts"].items()}
    assert abs(p["C64"]["typ_uf"] * 1e-6 - typ) / typ < 0.02


def test_minimum_rules_and_class_one():
    m = CP.part_capacitance("CL21A106KAYNNNE", 10e-6, 12.0)["min"]
    assert abs(m - 10e-6 * 0.9 * (1 - 0.813) * (1 - 0.103)) < 1e-12
    other = CP.part_capacitance("CL05B104KO5NNNC", 100e-9, 3.0)          # 16 V part: the curve at 3 V x 25/16 = 4.6875 V, loss x 1.5 at the minimum
    loss = CP.bias_loss(3.0 * 25 / 16)
    assert abs(other["min"] - 100e-9 * 0.9 * (1 - min(0.9, 1.5 * loss)) * (1 - 0.103)) < 1e-15
    c0g = CP.part_capacitance("CL05C100JB5NNNC", 10e-12, 5.0)
    assert c0g == {"min": 10e-12 * 0.95, "typ": 10e-12, "max": 10e-12 * 1.05}
    pf = CP.part_capacitance("0402CG5R0C500NT", 5e-12, 3.0)              # +-0.25 pF absolute
    assert abs(pf["min"] - 4.75e-12) < 1e-18 and abs(pf["max"] - 5.25e-12) < 1e-18


def test_series_resonance_and_esl_bound():
    r = CP.rlc("CL21A106KAYNNNE", 10e-6, 0.0, "typ", 0.0066)
    assert abs(CP.SRF_HZ - 2.02e6) < 1 and abs(CP.ESL_BOUND_H - 1 / ((2 * math.pi * 2.02e6) ** 2 * 8.2e-6)) < 1e-15
    z = CP.impedance({"c": 1e-6, "esr": 0.01, "esl": 1e-9}, 1e6)
    assert abs(z - complex(0.01, 2 * math.pi * 1e6 * 1e-9 - 1 / (2 * math.pi * 1e6 * 1e-6))) < 1e-12
    assert r["esl"] < CP.rlc("CL21A106KAYNNNE", 10e-6, 0.0, "min", 0.0066)["esl"]


def test_every_capacitor_mpn_on_the_supply_paths_is_known():
    assert set(CP.CAP_PARTS) >= set(CP.SHEETS)
