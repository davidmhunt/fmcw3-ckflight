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


@pytest.mark.handcheck("SEQ-02")
def test_u51_release_margin_by_hand():
    release_max = 1.67 * 1.015 * 1.025                                       # TPS3808G18 VIT, accuracy +-1.5 %, hysteresis 2.5 % maximum (ti-tps3808-datasheet p3 and p6)
    assert release_max == pytest.approx(1.7374262, abs=1e-6)
    sp = _ho("power")["rail_setpoints"]["value"]["1V8"]["cases"]
    pins = _ho("supply_noise")["pin_ripple"]["value"]["pins"]
    ripple = max(pins[k]["worst_uv"] for k in ("u1_vp", "u14_vcc2", "u29", "u1_avdd", "u45", "y2", "u6", "u8_ovdd")) * 1e-6          # entries on the LD39200 outputs 5V, 3V3A, 3V3D
    assert ripple == pytest.approx(24.934e-6)
    low_rated = sp["rated_bound"]["min_v"] - ripple
    low_amb = sp["ambient"]["min_v"] - ripple
    assert (low_rated - release_max) * 1e3 == pytest.approx(-3.574, abs=0.01)                    # rated-bound minimum: the supervisor can fail to release (P26)
    assert (low_amb - release_max) * 1e3 == pytest.approx(17.80, abs=0.02)                       # 0 to 70 C: 1.0 % of the level, marginal
    r, ra = ROWS["seq02_u51_release"], ROWS["seq02_u51_release_ambient"]
    assert r["limit"] == pytest.approx(release_max, abs=1e-6) and r["worst"] == pytest.approx(low_rated, abs=1e-6)
    assert ra["worst"] == pytest.approx(low_amb, abs=1e-6)
    assert r["status"] == "Gap" and ra["status"] == "Marginal" and r["finding"] == ra["finding"] == "P26"
    assert r["typ"] == pytest.approx(sp["typ"]["nom_v"])                                          # typical row value: the nominal rail
    assert sp["typ"]["nom_v"] - 1.67 * 1.01 == pytest.approx(0.1475, abs=1e-3)                    # typical margin 147 mV


@pytest.mark.handcheck("SEQ-02")
def test_u50_release_margin_by_hand():
    release_max = 0.84 * 1.015 * 1.025
    assert release_max == pytest.approx(0.873915, abs=1e-6)
    sp = _ho("power")["rail_setpoints"]["value"]["1V0"]["cases"]
    margin = sp["rated_bound"]["min_v"] - 25.641e-6 - release_max
    assert margin * 1e3 == pytest.approx(97.55, abs=0.05)
    assert margin / release_max > 0.10                                                           # 11.2 %: inside the 10 % rule, no finding
    assert ROWS["seq02_u50_release"]["status"] == "Meets" and ROWS["seq02_u50_release"]["finding"] == ""
    assert ROWS["seq02_u50_release"]["worst"] == pytest.approx(sp["rated_bound"]["min_v"] - 25.641e-6, abs=1e-6)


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
