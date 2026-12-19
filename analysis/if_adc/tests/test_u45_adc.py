"""Step 6 (IFA-05): U45's loop gain and phase margin into the converter's input, the common mode at the converter, and the track-phase settling.
The hand check does not import the model; it reads the stored LTspice results and the survey."""
from __future__ import annotations

import json
import math
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SURVEY = ROOT / "analysis/if_adc/sim/survey.json"
LOOP = ROOT / "analysis/if_adc/sim/u45_loop"
SETTLE = ROOT / "analysis/if_adc/sim/adc_settle"
LSB_V = 2.0 / 4096


def _row(rid):
    return json.loads(SURVEY.read_text())["rows"][rid]


def _stored(d, name):
    for p in d.glob("*.json"):
        r = json.loads(p.read_text())
        if name in r["names"]:
            return r
    raise KeyError(name)


@pytest.mark.handcheck("IFA-05")
def test_hand_arithmetic_of_the_loop_the_common_mode_and_the_settling():
    # unity-gain frequency: the gain-bandwidth product of the 3 V curve (lt6232 p12, about 195 MHz) over the noise gain of the AC-coupled stage above its 16 kHz corner,
    # 1 + 10 k / (1 k + the source: the 49.9 ohm pull-up and 120 ohm half of R_out in parallel)
    r_node = 49.9 * 120.0 / (49.9 + 120.0)
    noise_gain = 1 + 10e3 / (1e3 + r_node)
    fc_hand = 195e6 / noise_gain
    assert fc_hand == pytest.approx(18.3e6, rel=0.01)
    typ = _stored(LOOP, "typ")
    for a in typ["amps"].values():
        assert a["fc_hz"] == pytest.approx(fc_hand, rel=0.10)
        assert 45.0 < a["pm_deg"] < 90.0                      # one pole and a load pole: under 90 degrees, and not into the 45 degree reference
        assert a["dc_db"] == pytest.approx(20 * math.log10(90e3), abs=2.0)      # 1 kHz is under the 16 kHz corner: the loop gain is the open-loop gain, 90 to 175 V/mV (lt6232 p3)
    assert _row("ifa05_loop_pm")["worst"] <= _row("ifa05_loop_pm")["typ"]
    assert _row("ifa05_loop_pm")["worst"] == pytest.approx(min(a["pm_deg"] for p in LOOP.glob("*.json") for a in json.loads(p.read_text())["amps"].values() if json.loads(p.read_text())["spec"]["mode"] == "dm"), abs=1e-6)
    # common mode: VCM 1.475 to 1.525 V (ltc2292 p4) and the bias current of 10 uA through 10 k (lt6232 p3) and 350 uV of offset; the converter takes 1.0 to 1.9 V (p3)
    hi, lo = 1.525 + 10e-6 * 10e3 + 350e-6, 1.475 - 10e-6 * 10e3 - 350e-6
    assert _row("ifa05_cm_high")["worst"] == pytest.approx(hi, abs=1e-6) and _row("ifa05_cm_low")["worst"] == pytest.approx(lo, abs=1e-6)
    assert 1.0 < lo and hi < 1.9
    assert _row("ifa05_offset")["worst"] == pytest.approx((0.9e-6 * 10e3 + 600e-6) * 1e3, abs=1e-6)      # IB match 0.9 uA, VOS match 600 uV
    # settling: the previous sample's charge on 4 pF shares into the pin node (300 pF for a differential step: 100 pF to ground and the 100 pF between the pins counted twice, 1 pF parasitic)
    # and recovers through R98 (49.9 ohm) while CLK is low, 12.5 ns; an ideal source gives the lower bound, no recovery the upper one
    c_node = 100e-12 + 2 * 100e-12
    kappa_max = 4e-12 / (4e-12 + 1e-12 + c_node)
    tau_ideal = 49.9 * (c_node + 5e-12)
    kappa_min = kappa_max * math.exp(-12.5e-9 / tau_ideal)
    s = _stored(SETTLE, "typ_2m")
    kappa = abs(s["residual_v"][-1]) / s["spec"]["dv"]
    assert kappa_min < kappa < kappa_max
    tau_eff = -12.5e-9 / math.log(kappa / kappa_max)
    assert 49.9 * c_node < tau_eff < 2 * 49.9 * c_node      # an effective series resistance between R98 and twice that: U45's closed-loop output impedance adds to R98
    # the step of the largest sample-to-sample change of a full-scale 2 MHz tone: 2 sin(pi 2 / 40) of the 1 V peak
    dv = 2 * math.sin(math.pi * 2 / 40)
    assert s["spec"]["dv"] == pytest.approx(dv, rel=1e-3)
    assert _row("ifa05_settle_2m")["typ"] == pytest.approx(kappa * dv / LSB_V, rel=1e-6)
    assert _row("ifa05_settle_2m")["typ"] > 0.5                              # 4.8 LSB against half an LSB: a Gap
    # the residual is linear in the step: 1 V and 2 V runs give the same ratio
    for nm in ("dv_1v", "dv_fs"):
        r = _stored(SETTLE, nm)
        assert abs(r["residual_v"][-1]) / r["spec"]["dv"] == pytest.approx(kappa, rel=0.01)


def test_the_runs_reach_their_periodic_state():
    """The residual changes by under 0.05 LSB from one sampling period to the next over the last three periods of every settling run, and the run starts from CLK low (tracked)."""
    for p in SETTLE.glob("*.json"):
        r = json.loads(p.read_text())
        x = r["residual_v"]
        assert len(x) == 59 and x[0] == pytest.approx(0.0, abs=1e-6)         # the first track phase starts from the DC operating point: nothing to settle
        assert max(abs(x[-k] - x[-k - 1]) for k in (1, 2, 3)) / LSB_V < 0.05, r["names"]


def test_model_helpers_and_the_decks():
    from analysis.if_adc.models import u45_adc as U
    assert U.LSB_V == pytest.approx(LSB_V)
    jobs = U.loop_jobs()
    assert len({j["key"] for j in jobs}) == len(jobs) == 102
    for j in jobs:
        assert "Vinj_U45C" in j["deck"] and ".ac dec" in j["deck"]
    sj = U.settle_jobs()
    assert all("PULSE(0 1 " in j["deck"] and ".tran 0" in j["deck"] and not any(ln.startswith(".tran") and "uic" in ln for ln in j["deck"].splitlines()) for j in sj)
    cm = U.common_mode()
    assert cm["worst_hi_v"] == pytest.approx(1.525 + 0.1 + 350e-6) and cm["diff_offset_max_v"] == pytest.approx(9.6e-3)
    assert U.describe_loop(U.loop_specs()[0]).startswith("tolerances")
