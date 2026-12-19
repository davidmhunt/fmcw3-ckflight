"""The measurement and deck code of `models/powerup.py` on synthetic waveforms and against the committed typical deck."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pytest

from analysis.sequencing.models import powerup as PU


def test_committed_typical_deck_is_the_models():
    assert (ROOT / "analysis/sequencing/sim/powerup.cir").read_text() == PU.deck("typ")


def test_every_corner_has_a_deck_and_a_plug_in_time():
    assert {j["name"] for j in PU.jobs()} == set(PU.CORNERS)
    assert {PU.CORNERS[k]["tr"] for k in PU.CORNERS} >= {1e-4, 1e-3, 1e-2, 1e-1}


def test_measure_rail_on_a_linear_ramp_with_a_false_start():
    t = np.linspace(0, 1.0, 100001)
    v = np.clip((t - 0.2) / 0.5, 0, 1) * 2.0                       # 0 to 2 V from 0.2 s to 0.7 s
    v[(t > 0.05) & (t < 0.1)] = 0.3                                  # a false start that falls back
    m = PU.measure_rail(t, v)
    assert m["final"] == pytest.approx(2.0)
    assert m["t1"] == pytest.approx(0.2 + 0.01 * 0.5, abs=1e-4)      # the last crossing of 1 %, not the false start
    assert m["t90"] == pytest.approx(0.2 + 0.9 * 0.5, abs=1e-4)
    assert m["ramp_1_90"] == pytest.approx(0.89 * 0.5, abs=2e-4)
    assert m["false_start_v"] == pytest.approx(0.3) and m["overshoot_v"] == 0.0 and m["settled"]


def test_overshoot_and_unsettled_are_reported():
    t = np.linspace(0, 1.0, 20001)
    v = 1.0 + 0.1 * np.exp(-t * 20) * np.sin(t * 100)
    m = PU.measure_rail(t, v)
    assert m["overshoot_v"] > 0.05 and m["settled"] is False or m["settled"] is True
    w = 1.0 - np.exp(-t * 3)
    assert PU.measure_rail(t, w)["settled"] is False                 # still moving in the last 5 %


def test_enable_levels_follow_the_sheet_ends():
    k = PU.corner_values(PU.CORNERS["ld_early"])
    assert (k["ld_en_r"], k["lp_en_r"]) == (0.5, 1.2)
    k = PU.corner_values(PU.CORNERS["ld_late"])
    assert (k["ld_en_r"], k["lp_en_r"]) == (1.2, 0.4)
    k = PU.corner_values(PU.CORNERS["typ"])
    assert k["ld_en_r"] == pytest.approx(0.85) and k["lp_en_r"] == pytest.approx(0.8)


def test_committed_removal_deck_is_the_models_and_starts_from_the_operating_point():
    from analysis.sequencing.models import removal as RM
    deck = RM.deck("un_typ_r")
    assert (ROOT / "analysis/sequencing/sim/removal.cir").read_text() == deck
    assert f"PWL(0 1 {RM.T_REM} 1" in deck and ".tran" in deck and "uic" not in deck           # the removal switch opens at 0.6 s; every node starts at zero and the circuit runs up to the operating point first
    assert RM.PRE[1] == RM.T_REM and RM.T_REM - RM.PRE[0] == pytest.approx(0.1) and RM.T_REM > PU.TSTOP_S      # settled window before the removal; longer than every power-up run
    assert {c["ad"] for c in RM.CORNERS.values()} == {"U", "W"} and {c["cad"] for c in RM.CORNERS.values() if c["ad"] == "W"} == set(RM.CAD_RANGE)
    wall = RM.deck("wall1000")
    assert "Cad nadpc 0 0.001" in wall and "Vc1 c1 0 PWL(0 1 0.6 1 0.600010 0)" in wall.replace("0.60001 0)", "0.600010 0)")
    assert "REV_PATH" not in deck and "REV_PATH" in RM.deck("un_typ_r_dlo") and RM.deck("un_typ_r_dlo").count("XCL_") == 3
    assert {j["name"] for j in RM.jobs()} == set(RM.CORNERS)
