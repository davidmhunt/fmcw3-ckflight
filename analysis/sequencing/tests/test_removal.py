"""SEQ-03: hand checks of the 12 V removal. Each expected value is arithmetic on the power hand-over and the datasheet constants; the simulated values are read from `sim/survey.json`, never from the model."""
from __future__ import annotations

import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
import yaml

SURVEY = json.loads((ROOT / "analysis/sequencing/sim/survey.json").read_text())
ROWS = SURVEY["rows"]
DET = SURVEY["detail"]["removal"]
POWER = yaml.safe_load((ROOT / "analysis/_shared/handover/power.yaml").read_text())["quantities"]


def _nom(rail, case="typ"):
    return POWER["rail_setpoints"]["value"][rail]["cases"][case]["nom_v"]


def _direct_current(rail):
    return sum(x["typ_a"] for x in POWER["rail_load_current"]["value"]["loads"] if x["rail"] == rail and not x["id"].startswith("div_") and x["id"] not in ("pullup_r104", "pullup_r308"))


def _c12():
    ic = POWER["input_capacitance"]["value"]
    return ic["rail"]["typ_f"] + ic["jack"]["typ_f"]


def _p_in():
    regs = {x["ref"]: x for x in POWER["rail_load_current"]["value"]["regulator_inputs"]}
    return 12.0 * sum(regs[r]["typ_a"] for r in ("U17", "U18", "U19", "U21"))


@pytest.mark.handcheck("SEQ-03")
def test_12v_fall_time_is_bounded_by_the_energy_in_the_input_capacitance():
    p = _p_in()
    t_min = 0.5 * _c12() * (12.0 ** 2 - 5.0 ** 2) / p                  # the bucks draw constant power at most: the fastest possible fall to 5 V
    typ = ROWS["seq03_t12_5v"]["typ"]
    assert t_min * 1e3 == pytest.approx(0.0865, abs=0.002)
    assert t_min * 1e3 <= typ <= 1.5 * t_min * 1e3                      # the power falls as the rails fall, so the real fall is slower
    t_wall = 0.5 * 2.2e-3 * (12.0 ** 2 - 5.0 ** 2) / p                  # 2200 uF adapter capacitance (A-ADAPTER, the top of the stated range), PA on
    assert t_wall * 1e3 == pytest.approx(16.4, abs=0.2)
    # PA off: the PA's 0.621 A on 5V (power.yaml u14_vcc) goes through U22 (LDO, same current in) and U19 (buck, efficiency from its own typical currents): 5.6 V x 0.621 A / eta less on the 12 V side
    regs = {x["ref"]: x for x in POWER["rail_load_current"]["value"]["regulator_inputs"]}
    eta19 = _nom("5V6") * POWER["rail_load_current"]["value"]["rails"]["5V6"]["typ_a"] / (12.0 * regs["U19"]["typ_a"])
    i_pa = next(x["typ_a"] for x in POWER["rail_load_current"]["value"]["loads"] if x["id"] == "u14_vcc")
    p_off = p - _nom("5V6") * i_pa / eta19
    t_wall_off = 0.5 * 2.2e-3 * (12.0 ** 2 - 5.0 ** 2) / p_off
    assert t_wall_off * 1e3 == pytest.approx(30.8, abs=0.3)
    assert t_wall * 1e3 <= ROWS["seq03_t12_5v"]["worst"] <= 1.5 * t_wall_off * 1e3          # the slowest fall is the PA-off corner with the adapter's 2200 uF, 12 V maximum and maximum capacitance


@pytest.mark.handcheck("SEQ-03")
def test_1v0_and_1v8_fall_by_their_own_rc_and_the_order_is_wrong():
    out = POWER["output_capacitance"]["value"]
    tau0 = _nom("1V0") / _direct_current("1V0") * out["U17"]["typ_f"]
    tau8 = _nom("1V8") / _direct_current("1V8") * out["U23"]["typ_f"]
    t_uvlo = 0.5 * _c12() * (12.0 ** 2 - 3.58 ** 2) / _p_in()          # lower bound of the time the bucks stop (UVLO falling typical 3.58 V, ti-lmr51420-datasheet p5)
    t10_1v0 = t_uvlo + tau0 * math.log(10)
    assert tau0 * 1e3 == pytest.approx(0.373, abs=0.01)
    assert abs(ROWS["seq03_fall_1v0"]["typ"] - t10_1v0 * 1e3) / (t10_1v0 * 1e3) < 0.10
    assert ROWS["seq03_fall_1v8"]["typ"] >= tau8 * math.log(10) * 1e3 * 0.99          # 1V8 cannot fall faster than its own RC
    g = ROWS["seq03_order_int"]
    assert g["typ"] <= -(tau8 * math.log(10) - t10_1v0) * 1e3 + 0.02                  # 1V0 is gone before 1V8: against DS181 p8
    assert g["status"] == "Below reference minimum" and g["finding"] == "P25" and g["worst"] <= g["typ"] + 1e-9


@pytest.mark.handcheck("SEQ-03")
def test_u21_holds_10v_while_12v_stops_at_the_buck_uvlo():
    # the 12 V node stops falling at the bucks' falling UVLO (3.58 V typical, ti-lmr51420-datasheet p5): nothing else discharges it quickly; 10V decays with 14 ms
    r = ROWS["seq03_oi_u21"]
    assert abs(r["typ"] - (_nom("10V") - 3.58)) < 0.15
    assert r["limit"] == pytest.approx(0.3) and r["status"] == "Gap" and r["finding"] == "P39"
    assert r["worst"] <= _nom("10V", "rated_bound") + 0.5 - 3.35                         # no corner can exceed the 10V rail maximum less the lowest UVLO falling threshold (3.35 V)


@pytest.mark.handcheck("SEQ-03")
def test_adj_pins_go_below_ground_by_less_than_the_unclamped_bound():
    for ref, rail in (("U22", "5V"), ("U23", "1V8"), ("U24", "3V3A")):
        r = ROWS[f"seq03_adj_{ref.lower()}"]
        bound = 0.5 - _nom(rail)                                                      # ADJ follows OUT down through the bypass capacitor: at most 0.5 V - OUT
        assert bound <= r["worst"] <= r["typ"] < -0.3 and r["status"] == "Gap" and r["finding"] == "P27"
    tau_a = (18e3 * 2e3 / 20e3) * 470e-9                                               # R43 || R44 x C96 (netlist values), the pin recovers with this time constant
    t_below = tau_a * math.log(abs(ROWS["seq03_adj_u22"]["typ"]) / 0.3)
    assert 1.0 * t_below <= DET["adj"]["U22"]["t_below_typ"] <= 1.6 * t_below + 0.5e-3


@pytest.mark.handcheck("SEQ-03")
def test_the_12v_and_10v_pair_decays_with_the_load_time_constant():
    tl = DET["tail"]
    c = 2.2e-3 + _c12() + POWER["output_capacitance"]["value"]["U21"]["typ_f"]
    tau = c * _nom("10V") / (_direct_current("10V") + _nom("10V") / (150e3 + 20e3))   # U21's load and its divider, with the adapter's 2200 uF behind
    assert tl["tau_s"] >= 0.5 * tau                                                     # the pair cannot decay faster than the adapter's 2200 uF and the output capacitance through U21's load (a held-load corner is slower)
    assert tl["worst_v12"] > 3.0 and DET["final"]["worst"] > 0.02                      # not settled in 2 s: stated, SQ4
