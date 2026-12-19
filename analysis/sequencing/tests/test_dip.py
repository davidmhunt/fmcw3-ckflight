"""SEQ-06: hand checks of the 12 V dip and off-on. Each expected value is arithmetic on the power hand-over, the datasheet constants and the netlist; simulated values are read from `sim/survey.json`, never from the model."""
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

from analysis._shared import netlist as NL

SURVEY = json.loads((ROOT / "analysis/sequencing/sim/survey.json").read_text())
ROWS = SURVEY["rows"]
DET = SURVEY["detail"]["dip"]
POWER = yaml.safe_load((ROOT / "analysis/_shared/handover/power.yaml").read_text())["quantities"]


def _c12():
    ic = POWER["input_capacitance"]["value"]
    return ic["rail"]["typ_f"] + ic["jack"]["typ_f"]


def _p_in():
    regs = {x["ref"]: x for x in POWER["rail_load_current"]["value"]["regulator_inputs"]}
    return 12.0 * sum(regs[r]["typ_a"] for r in ("U17", "U18", "U19", "U21"))


@pytest.mark.handcheck("SEQ-06")
def test_ride_through_is_bounded_by_the_time_the_12v_capacitance_takes_to_reach_the_uvlo():
    # constant input power of the bucks: the fastest the 12 V node can fall from 12 V to the falling UVLO (3.58 V typical, ti-lmr51420-datasheet p5)
    t_min = 0.5 * _c12() * (12.0 ** 2 - 3.58 ** 2) / _p_in()
    assert t_min * 1e6 == pytest.approx(95.3, abs=1.5)
    t_real = SURVEY["detail"]["removal"]["t12_uvlo"]["typ"]                      # the removal run: the power falls with the rails, so the node falls slower
    assert t_min <= t_real <= 2 * t_min
    r = ROWS["seq06_cfg_len"]
    assert r["typ"] == pytest.approx(0.3, abs=1e-9) and r["worst"] == pytest.approx(0.1, abs=1e-9)          # the typical board loses the configuration at the first grid point above the UVLO time
    assert 0.1e-3 <= t_real < 0.3e-3                                              # (0.1 ms ridden through, 0.3 ms not)
    # behind the adapter's 1000 uF (A-ADAPTER) the node falls at least this long (constant power): the configuration is lost at the first grid point above it, not before
    t_wall = 0.5 * 1000e-6 * (12.0 ** 2 - 3.58 ** 2) / _p_in()
    assert t_wall * 1e3 == pytest.approx(8.2, abs=0.2)
    assert DET["shortest"]["w_typ"]["config"] == 0.01 and DET["shortest"]["w_typ"]["config"] >= t_wall and 3e-3 < t_wall


@pytest.mark.handcheck("SEQ-06")
def test_u50_releases_after_the_soft_start_reaches_its_level_plus_the_reset_delay():
    n = NL.read()
    r32, r33 = n.r("R32"), n.r("R33")                                         # the 1V0 feedback divider (68 k over 100 k)
    vrel = 0.84 * (1 + 0.01)                                                  # TPS3808G09 VIT 0.84 V (p3) plus the 1 % typical hysteresis (p6)
    t_ss, td, vfb = 4.0e-3, 20e-3, 0.6                                        # LMR51420 soft start 4.0 ms typical (p5), reset delay 20 ms typical (td, p7), feedback reference 0.6 V
    ref_at_release = vrel / (1 + r32 / r33)
    t_rel = t_ss * ref_at_release / vfb + td
    assert t_rel * 1e3 == pytest.approx(23.37, abs=0.02)
    assert ROWS["seq06_release_u50"]["typ"] == pytest.approx(t_rel * 1e3, abs=0.2)
    # re-trigger: a second dip while the delay is counting restarts the count: the release follows the LAST re-apply by the same time
    for k, v in DET["retrigger"].items():
        if k != "single_1ms":
            assert v["u50_release"] * 1e3 == pytest.approx(t_rel * 1e3, abs=0.2)
    assert ROWS["seq06_release_u50"]["worst"] >= 12.0 and ROWS["seq06_release_u50"]["limit"] == 12.0         # never earlier than td minimum (12 ms)


@pytest.mark.handcheck("SEQ-06")
def test_u51_release_follows_u50_by_the_1v8_ramp_and_its_own_delay():
    typ = ROWS["seq06_release_u51"]["typ"]
    assert typ > ROWS["seq06_release_u50"]["typ"] + 20.0                       # U23 is enabled at U50's release; U51 then waits for 1V8 to pass 1.69 V and counts its own 20 ms
    assert typ < ROWS["seq06_release_u50"]["typ"] + 20.0 + 100.0
    p = ROWS["seq06_por"]
    assert p["typ"] > typ                                                      # the FPGA waits for the last supply: VCCO comes after U51's release
    assert p["worst"] >= p["typ"] and p["finding"] == "SQ7"


@pytest.mark.handcheck("SEQ-06")
def test_restart_headroom_and_the_final_state():
    for rail, absmax in (("1V0", 1.1), ("1V8", 2.0), ("3V3D", 3.6)):
        hi = POWER["rail_setpoints"]["value"][rail]["cases"]["rated_bound"]["max_v"]
        r = ROWS[f"seq06_os_{rail.lower()}"]
        assert (absmax - hi) * 1e3 <= r["limit"] <= (absmax - POWER["rail_setpoints"]["value"][rail]["cases"]["typ"]["nom_v"]) * 1e3 + 1.0
        assert r["margin"] > 0 and r["finding"] == "SQ1"
    f = ROWS["seq06_final"]
    assert f["margin"] > 0 and 0 <= f["worst"] < 1.0 and f["limit"] == 1.0   # every rail back at its pre-dip value to 0.1 % + 0.5 mV (the share of that allowance used is under 1)
    assert DET["final"]["unsettled"] == [] and DET["final"]["not_returned"] == []
    assert ROWS["seq06_start_op"]["margin"] > 0
    assert ROWS["seq06_vcco_aux"]["worst"] < 2.625 and ROWS["seq06_vcco_aux"]["worst"] >= 3.3 - 1.834 - 0.01        # never above its limit; at least the running difference of the set points


def test_committed_typical_deck_is_the_models_and_every_corner_has_a_deck():
    from analysis.sequencing.models import dip as DP
    assert (ROOT / "analysis/sequencing/sim/dip.cir").read_text() == DP.deck(DP.TYP)
    assert {j["name"] for j in DP.jobs()} == set(DP.CORNERS) and len(DP.CORNERS) == 5 * len(DP.LENGTHS) + 2
    assert max(DP.LENGTHS.values()) == 1.0 and min(DP.LENGTHS.values()) == 10e-6 and DP.DIP_MAX_S == 0.1
    for j in DP.jobs():
        assert set(j["keep"]) <= set(j["probes"]) and j["t_from"] <= DP.PRE[0]          # the window `pre` is inside the stored run


def test_dip_decks_start_from_the_removal_states():
    """The dip deck is the removal deck up to the opening edge: the stored 1V0 and 3V3D fall of a long dip is the removal's un_typ_r fall to within the two thinning tolerances."""
    import numpy as np
    from analysis.sequencing.models import dip as DP
    from analysis.sequencing.models import removal as RM
    from analysis.sequencing.sim import dip as SD
    from analysis.sequencing.sim import removal as SR
    a = next(j for j in DP.jobs() if j["name"] == "u_typ_1s")
    b = next(j for j in RM.jobs() if j["name"] == "un_typ_r")
    ra, rb = SD.load(a), SR.load(b)
    for node in ("n1v0", "n3v3d"):
        for dt in (0.2e-3, 0.5e-3, 1.0e-3):
            va = np.interp(DP.T_REM + dt, ra["t_s"], ra["v"][node])
            vb = np.interp(RM.T_REM + dt, rb["t_s"], rb["v"][node])
            assert abs(va - vb) < 0.05, (node, dt, va, vb)
