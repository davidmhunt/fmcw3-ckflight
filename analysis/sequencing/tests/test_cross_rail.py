"""SEQ-04: the cross-rail nets. Hand checks are arithmetic on the power hand-over and the sheets' limits (the rows are read from `sim/survey.json`); the coverage tests tie every cross-rail net group of the netlist to a check or a classified reason."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
import yaml

SURVEY = json.loads((ROOT / "analysis/sequencing/sim/survey.json").read_text())
ROWS = SURVEY["rows"]
POWER = yaml.safe_load((ROOT / "analysis/_shared/handover/power.yaml").read_text())["quantities"]


def _case(rail, case):
    return POWER["rail_setpoints"]["value"][rail]["cases"][case]


@pytest.mark.handcheck("SEQ-04")
def test_running_difference_of_3v3d_over_the_converter_supply_is_at_the_limit():
    nominal = _case("3V3D", "typ")["nom_v"] - _case("ADC_3V0", "typ")["nom_v"]
    assert nominal == pytest.approx(0.30, abs=1e-3)                               # 3.3 V on an input whose limit is VDD + 0.3 V = 3.3 V (adi-ltc2293-2292-2291-datasheet p2)
    r = ROWS["seq04_adc_dig_up"]
    assert r["typ"] == pytest.approx(nominal, abs=2e-3) and r["limit"] == pytest.approx(0.3)
    assert r["worst"] <= _case("3V3D", "rated_bound")["max_v"] - _case("ADC_3V0", "rated_bound")["min_v"]       # no corner exceeds the rail bands' extremes
    assert r["worst"] >= nominal and r["status"] == "Gap" and r["finding"] == "P24"


@pytest.mark.handcheck("SEQ-04")
def test_muxout_into_the_fpga_bank_is_3v3a_before_3v3d_is_up():
    # at power-up 3V3A (U24, enabled from 3V8) is up well before 3V3D (U25 waits for U51's release, 20 ms after 1V8): the difference reaches the 3V3A set point
    r = ROWS["seq04_adf_muxout_up"]
    nominal = _case("3V3A", "typ")["nom_v"]
    assert r["typ"] == pytest.approx(nominal, abs=0.01)
    assert nominal <= r["worst"] <= _case("3V3A", "rated_bound")["max_v"] + 0.02
    assert r["limit"] == pytest.approx(0.55) and r["margin"] == pytest.approx(0.55 - r["worst"], abs=1e-6) and r["status"] == "Gap" and r["finding"] == "P40"      # DS181 p1: VCCO + 0.55 V


@pytest.mark.handcheck("SEQ-04")
def test_tune_voltage_cannot_exceed_the_10v_rail_and_the_margin_to_11v_is_under_10_percent():
    nominal, band = _case("10V", "typ")["nom_v"], _case("10V", "rated_bound")["max_v"]
    r = ROWS["seq04_tune_abs_up"]
    assert r["typ"] == pytest.approx(nominal, abs=2e-3) and nominal <= r["worst"] <= band + 0.05
    assert r["limit"] == 11.0 and (11.0 - r["worst"]) / 11.0 < 0.10 and r["status"] == "Marginal"                  # adi-hmc431lp4-datasheet p3: Vtune 0 to +11 V


@pytest.mark.handcheck("SEQ-04")
def test_mixer_enable_is_inside_5v5_and_unrated_against_its_supply():
    r = ROWS["seq04_mix_enbl_abs_up"]
    assert r["worst"] <= _case("3V3D", "rated_bound")["max_v"] + 0.01 and r["limit"] == 5.5 and r["status"] == "Meets"
    u = ROWS["seq04_mix_enbl_vpos_down"]
    assert u["limit"] is None and u["needs_depth"] and u["finding"] == "SQ5"                                      # no per-pin rating against VPOS: flagged, not passed
    assert u["worst"] <= _case("3V3D", "rated_bound")["max_v"]                                                    # the difference cannot exceed the driver's own rail
    assert ROWS["seq04_pa_en_down"]["limit"] == 0.0 and ROWS["seq04_pa_en_down"]["finding"] == "P41"              # qorvo-tqp5525-datasheet p2: control high at most VCC1, no absolute maximum


def test_every_cross_rail_group_is_checked_or_classified_with_a_true_reason():
    from analysis.sequencing.models import cross_rail as CR
    gs = CR.groups()
    assert len(gs) > 80
    for g in gs:
        assert g["checks"] or g["class"] in CR.CLASS_REASON, g
    classes = {g["class"] for g in gs if not g["checks"]}
    assert classes == {"same_rail", "usb", "rf", "detector", "single_part"}
    from analysis.sequencing import inputs as IN
    nl = IN._nl()
    for g in gs:                                                                  # a same-rail group has no part whose signal rail differs: U30, U33, U32, U40, U6 and the connectors are all on 3V3D
        if g.get("class") == "same_rail":
            refs = {p.split(".")[0] for p in g["pins"]} - {r for r in nl.comps if r.startswith(("JP", "FB"))}
            assert refs <= {"U30", "U33", "U32", "U40", "U6", "U8", "CON1", "J2", "U23", "U25", "U50", "U51"}, g
    assert {"BAT54" in nl.comps[r]["value"].upper() for r in nl.comps} == {False}
    assert not any(k.startswith("seq04_") and ROWS[k]["unit"] == "parts" and ROWS[k]["typ"] != 0 for k in ROWS)    # N5 and P32: no clamp diode fitted
