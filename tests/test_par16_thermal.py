"""par-16 step 2: the U39 / U8 thermal model (analysis/20_adc_2rx_apply/thermal.py) and its stored result."""
import importlib.util
import json
import math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "analysis" / "20_adc_2rx_apply" / "thermal.py"


@pytest.fixture(scope="module")
def thermal():
    spec = importlib.util.spec_from_file_location("par16_thermal", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def stored():
    return json.loads((ROOT / "analysis" / "20_adc_2rx_apply" / "sim" / "thermal.json").read_text())


@pytest.fixture(scope="module")
def power():
    return json.loads((ROOT / "analysis" / "16_adc_2rx" / "sim" / "power.json").read_text())


def test_bessel_against_tables(thermal):
    # Abramowitz & Stegun Table 9.8 / 9.1 values at x = 1 and x = 0.1
    assert thermal.bessel_i(0, 1.0) == pytest.approx(1.266065878, rel=1e-9)
    assert thermal.bessel_i(1, 1.0) == pytest.approx(0.565159104, rel=1e-9)
    assert thermal.bessel_k(0, 1.0) == pytest.approx(0.421024438, rel=1e-8)
    assert thermal.bessel_k(1, 1.0) == pytest.approx(0.601907230, rel=1e-8)
    assert thermal.bessel_k(0, 0.1) == pytest.approx(2.427069025, rel=1e-8)


def test_plate_tends_to_infinite_plate(thermal):
    kt, h, a = 385 * 35e-6, 10.0, 1e-3
    m = math.sqrt(2 * h / kt)
    infinite = thermal.bessel_k(0, m * a) / (2 * math.pi * kt * m * a * thermal.bessel_k(1, m * a))
    assert thermal.plate_resistance(kt, h, a, 1.0) == pytest.approx(infinite, rel=1e-6)
    # a small plate cannot shed heat as well as a large one
    assert thermal.plate_resistance(kt, h, a, 0.02) > thermal.plate_resistance(kt, h, a, 0.2)


def test_stored_result_is_current(thermal, stored):
    geom = json.loads(thermal.GEOM.read_text())
    power = json.loads(thermal.POWER.read_text())
    assert json.loads(json.dumps(thermal.compute(geom, power), sort_keys=True)) == stored


def test_u39_dissipation_from_par15_budget(stored, power):
    v = power["v_3v8"]
    typ = (v - 3.0) * power["budget"]["ad9238"]["typ"]["u39_out_mA"] * 1e-3 + v * 25e-6
    bound = (v - 2.94) * power["budget"]["ad9238"]["max"]["u39_out_mA"] * 1e-3 + v * 50e-6
    assert stored["u39"]["pd"]["typ"]["pd_W"] == pytest.approx(typ, abs=1e-4)
    assert stored["u39"]["pd"]["max"]["pd_W"] == pytest.approx(bound, abs=1e-4)


def test_u8_dissipation_from_par15_budget(stored, power):
    for case in ("typ", "max"):
        assert stored["u8"]["pd_W"][case] == power["thermal"]["ad9238"]["U8"][case]["pd_W"]


def test_datasheet_method(stored):
    for case in ("typ", "max"):
        pd = stored["u39"]["pd"][case]["pd_W"]
        assert stored["u39"]["A_datasheet"][case]["tj_C"]["85"] == pytest.approx(85 + 250 * pd, abs=0.06)
        pd8 = stored["u8"]["pd_W"][case]
        assert stored["u8"]["A_datasheet"][case]["tj_C"]["85"] == pytest.approx(85 + 54 * pd8, abs=0.06)


def test_board_copper_estimates_hold_the_limits(stored):
    """With the 2-RX copper (conservative plate, still air), U39 <= 125 C and U8 <= 150 C at 85 C ambient."""
    rec = stored["plates"]["L2+L5"]["by_h"]["10"]
    assert rec["u39"]["max"]["tj_gnd_lead_C"]["85"] <= stored["u39"]["limit_C"]
    assert rec["u8"]["max"]["tj_with_u39_C"]["85"] <= stored["u8"]["limit_C"]


def test_handoff_proposal_meets_target(stored):
    ho = stored["handoff"]
    assert ho["proposal"] is not None and ho["proposal"]["vias"] >= 2
    assert ho["proposal"]["tj85_C"] + 5.0 <= ho["target_C"]
    assert ho["u8_distance_for_5C_mm"] is not None
