"""SEQ-02: hand checks of the supervisor release margins; arithmetic on the TPS3808 sheet (via parts_seq), the power hand-over and the supply_noise hand-over, read against `sim/survey.json`."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
import yaml

from analysis.sequencing import inputs as IN
from analysis.sequencing import parts_seq as P
from analysis.sequencing.models import supervisors as SUP

ROWS = json.loads((ROOT / "analysis/sequencing/sim/survey.json").read_text())["rows"]


def _ho(name):
    return yaml.safe_load((ROOT / "analysis/_shared/handover" / f"{name}.yaml").read_text())["quantities"]


def _buck_ripple(ref):
    """Output ripple of a buck by hand: inductor ripple current (power.yaml, largest) x (1 / (8 fsw C) + ESR), the minimum derated output capacitance."""
    b = _ho("power")["buck_operating_point"]["value"][ref]
    oc = _ho("power")["output_capacitance"]["value"][ref]
    return b["ripple_max_a"] * (1.0 / (8.0 * b["fsw_typ_khz"] * 1e3 * oc["min_f"]) + oc["esr_typ_ohm"])


@pytest.mark.handcheck("SEQ-02")
def test_u51_release_margin_by_hand():
    release_rated = 1.67 * 1.015 * 1.025                                     # TPS3808G18 VIT, accuracy +-1.5 % (TJ -40 to 125 C row, ti-tps3808-datasheet p6), hysteresis 2.5 % maximum
    release_amb = 1.67 * 1.0125 * 1.025                                      # the -40 C < TJ < 85 C row of the same table: +-1.25 %, for the 0 to 70 C ambient case
    assert release_rated == pytest.approx(1.7374262, abs=1e-6) and release_amb == pytest.approx(1.7331469, abs=1e-6)
    sp = _ho("power")["rail_setpoints"]["value"]["1V8"]["cases"]
    ripple = _buck_ripple("U18")                                             # 1V8 is U23's output from 3V8 (U18): the ripple on 3V8, no credit for U23's supply rejection (a bound)
    assert ripple * 1e6 == pytest.approx(397.15, abs=0.05)
    low_rated = sp["rated_bound"]["min_v"] - ripple
    low_amb = sp["ambient"]["min_v"] - ripple
    assert (low_rated - release_rated) * 1e3 == pytest.approx(-3.946, abs=0.01)                 # rated-bound minimum: the supervisor can fail to release (P26)
    assert (low_amb - release_amb) * 1e3 == pytest.approx(21.70, abs=0.02)                       # 0 to 70 C at the +-1.25 % row: 1.3 % of the level, marginal
    r, ra = ROWS["seq02_u51_release"], ROWS["seq02_u51_release_ambient"]
    assert r["limit"] == pytest.approx(release_rated, abs=1e-6) and r["worst"] == pytest.approx(low_rated, abs=1e-6)
    assert ra["limit"] == pytest.approx(release_amb, abs=1e-6) and ra["worst"] == pytest.approx(low_amb, abs=1e-6)
    assert r["status"] == "Gap" and ra["status"] == "Marginal" and r["finding"] == ra["finding"] == "P26"
    assert r["typ"] == pytest.approx(sp["typ"]["nom_v"])                                          # typical row value: the nominal rail
    assert sp["typ"]["nom_v"] - 1.67 * 1.01 == pytest.approx(0.1475, abs=1e-3)                    # typical margin 147 mV


@pytest.mark.handcheck("SEQ-02")
def test_u50_release_margin_by_hand():
    release_max = 0.84 * 1.015 * 1.025
    assert release_max == pytest.approx(0.873915, abs=1e-6)
    sp = _ho("power")["rail_setpoints"]["value"]["1V0"]["cases"]
    ripple = _buck_ripple("U17")                                                                # 1V0 is U17's own output
    assert ripple * 1e6 == pytest.approx(86.61, abs=0.05)
    margin = sp["rated_bound"]["min_v"] - ripple - release_max
    assert margin * 1e3 == pytest.approx(97.49, abs=0.05)
    assert margin / release_max > 0.10                                                           # 11.2 %: inside the 10 % rule, no finding
    assert ROWS["seq02_u50_release"]["status"] == "Meets" and ROWS["seq02_u50_release"]["finding"] == ""
    assert ROWS["seq02_u50_release"]["worst"] == pytest.approx(sp["rated_bound"]["min_v"] - ripple, abs=1e-6)
    amb = sp["ambient"]["min_v"] - ripple - 0.84 * 1.0125 * 1.025                              # the ambient case uses the +-1.25 % row
    assert ROWS["seq02_u50_release_ambient"]["margin"] == pytest.approx(amb, abs=1e-6)


def test_sense_pins_and_drives_are_the_netlists():
    s = IN.supervisors()
    assert s["U50"]["pins"]["5"] == "/1V0" and s["U51"]["pins"]["5"] == "/1V8"            # SENSE straight on the rail, no divider
    assert s["U50"]["pins"]["1"] == "Net-(U23-EN)" and s["U51"]["pins"]["1"] == "Net-(U23-PG)"


def test_model_levels_and_units():
    lv = SUP.release_levels(1.67)
    assert lv["max"] == pytest.approx(1.67 * 1.015 * 1.025) and lv["typ"] == pytest.approx(1.67 * 1.01) and lv["fall_max"] == pytest.approx(1.67 * 1.015)
    a = SUP.analyse()
    assert a["units"]["U51"]["cases"]["rated_bound"]["margin_v"] < 0 < a["units"]["U51"]["cases"]["ambient"]["margin_v"]
    assert a["units"]["U50"]["cases"]["rated_bound"]["margin_v"] > 0.09
    assert a["units"]["U51"]["cases"]["ambient"]["hold_margin_v"] > a["units"]["U51"]["cases"]["ambient"]["margin_v"]       # the hold threshold is below the release one
    assert P.SUP_TD_MIN_S == 12e-3
