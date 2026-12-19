"""Step 5 (IFA-04): the TX leakage over the ramps of the as-built chirp. The hand check does not import the model; it reads the stored LTspice results and the survey."""
from __future__ import annotations

import json
import math
import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SURVEY = ROOT / "analysis/if_adc/sim/survey.json"
STORE = ROOT / "analysis/if_adc/sim/leakage"
LSB_V = 2.0 / 4096                      # +-1 V range, 12 bits (ltc2292 p2, p3)
RAMP_S, GAP_S = 100e-6, 10e-6           # as-built chirp (docs/firmware-asbuilt.md section 2; clocks hand-over)


def _row(rid):
    return json.loads(SURVEY.read_text())["rows"][rid]


def _run(name):
    for p in STORE.glob("*.json"):
        r = json.loads(p.read_text())
        if name in r["names"]:
            return r
    raise KeyError(name)


def _peak(r, k=-1):
    q = r["ramps"][k]
    return max(abs(q["diff_max"]), abs(q["diff_min"]))


def _handover(q):
    return yaml.safe_load((ROOT / "analysis/_shared/handover/rf_chain.yaml").read_text())["quantities"][q]["value"]


@pytest.mark.handcheck("IFA-04")
def test_hand_arithmetic_of_the_leakage_step_and_the_overdrive():
    # level to volts: a tone of P dBm in the mixer's 200 ohm differential sheet load has the peak sqrt(2 P R)
    p_dbm = _handover("mixer_if_source")["leakage_level_dbm"]["typ"]
    v200 = math.sqrt(2 * 10 ** (p_dbm / 10) * 1e-3 * 200.0)
    assert v200 == pytest.approx(0.6445, abs=0.001)
    voc = v200 * (240.0 + 200.0) / 200.0                       # Norton source of 240 ohm: open-circuit voltage
    assert f"{voc:.6g}" in (ROOT / "analysis/if_adc/sim/leakage_step.cir").read_text()
    # the period is the ramp and the gap; the step into U45: mid-band gain of the IF network of step 2's hand check, 15.9 dB, referred to the 200 ohm load
    assert 1 / (RAMP_S + GAP_S) == pytest.approx(9090.9, abs=0.1)
    r_node = 49.9 * 120.0 / (49.9 + 120.0)
    g_mid = 2 * (0.5 * 49.9 / (49.9 + 120.0)) * (10e3 / (1e3 + r_node)) * (240.0 + 200.0) / 200.0
    assert 20 * math.log10(g_mid) == pytest.approx(15.9, abs=0.05)
    # at 60 dB isolation (19.84 dB less) U45 is linear; the phase-0 step is the first-microsecond value, within 5 % of the mid-band gain times the load voltage
    p60 = p_dbm - 20.0
    v60 = math.sqrt(2 * 10 ** (p60 / 10) * 1e-3 * 200.0)
    r60 = _run("iso60")
    assert r60["ramps"][-1]["step_first_us_v"] == pytest.approx(g_mid * v60, rel=0.05)
    # linear scaling: 10 dB less level is 3.162 times less voltage
    assert _peak(r60) / _peak(_run("iso70")) == pytest.approx(10 ** 0.5, rel=0.01)
    # the isolation that puts the peak on full scale: 1 V / g_mid gives the load voltage, its power gives the level, the level the isolation
    v_fs = 1.0 / g_mid
    p_fs = 10 * math.log10(v_fs ** 2 / (2 * 200.0) / 1e-3)
    iso_fs = 40.0 + p_dbm - p_fs
    assert _row("ifa04_iso_full_scale")["typ"] == pytest.approx(iso_fs, abs=1.0)
    # the amplifier cannot go past its supply: at 40 dB the pin sits at 3V3A less the no-load swing of 5 to 50 mV (lt6232 p4 VOH), 3.3 V is the pin limit on 3V0
    r40 = _run("iso40")
    pin_max = max(r40["ramps"][-1]["pin_p_max"], r40["ramps"][-1]["pin_m_max"])
    assert 3.333 - 0.050 <= pin_max <= 3.333
    assert _row("ifa04_pin_overdrive")["typ"] == pytest.approx(pin_max - 3.3, abs=1e-3)
    worst = _run("rails_worst")["ramps"][-1]
    assert 3.538 - 0.050 <= max(worst["pin_p_max"], worst["pin_m_max"]) <= 3.538           # 3V3A at its highest (power.yaml), 3V0 lowest 2.94 V + 0.3 V = 3.24 V
    assert _row("ifa04_pin_overdrive")["worst"] <= 3.538 - 3.24 + 1e-9
    assert _row("ifa04_pin_overdrive")["worst"] >= 3.538 - 0.050 - 3.24 - 1e-9
    # the peak at the pins in the clipped case is the rail to ground: the differential peak cannot exceed the supply
    assert _peak(r40) <= 3.333 and _row("ifa04_headroom_fs")["typ"] == pytest.approx(20 * math.log10(1.0 / _peak(r40)), abs=0.01)
    assert _row("ifa04_headroom_fs")["typ"] < 0


@pytest.mark.parametrize("name", ["iso40", "iso60", "phi180", "rails_worst", "rout_open", "rx2"])
def test_every_stored_run_has_settled_by_the_stated_criterion(name):
    """The ramp-to-ramp difference of the pin voltage is under half an LSB for the last three ramps and the run is at least five coupling time constants past the ramp it settles at."""
    r = _run(name)
    d = r["ramp_diff_pin_v"]
    assert len(d) == 100 and d[0] is None
    assert max(d[-3:]) < 0.5 * LSB_V
    tau = (1000.0 + 120.0 * 49.9 / (120.0 + 49.9)) * 10e-9                      # 1 k with the source behind the 10 nF coupling capacitor
    first = next(k for k in range(1, 100) if all(x < 0.5 * LSB_V for x in d[k:]))
    assert (100 - 1 - first) * (RAMP_S + GAP_S) >= 5 * tau
    peaks = [max(abs(q["diff_max"]), abs(q["diff_min"])) for q in r["ramps"]]
    assert abs(peaks[-1] - peaks[-2]) < 0.5 * LSB_V


def test_the_peak_is_constant_over_the_last_ten_ramps_in_every_run():
    """The quantity read, the peak differential voltage, changes by under half an LSB over the last ten ramps in all 39 runs (37 of 100 ramps and the two 400-ramp repeats), including the two hard-clipped 80 kHz runs whose waveform keeps a 0.2 to 0.5 mV ramp-to-ramp difference."""
    files = list(STORE.glob("*.json"))
    assert len(files) == 39
    for p in files:
        r = json.loads(p.read_text())
        peaks = [max(abs(q["diff_max"]), abs(q["diff_min"])) for q in r["ramps"]]
        assert max(peaks[-10:]) - min(peaks[-10:]) < 0.5 * LSB_V, r["names"]


def test_the_ac_coupling_leaves_no_mean_when_the_amplifier_is_linear():
    """Charge balance of the 10 nF coupling capacitors: an unclipped, settled run has no mean at the pins."""
    for name in ("iso60", "iso70", "ref_8k_phi90", "ref_80k_phi180"):
        r = _run(name)
        assert abs(r["ramps"][-1]["diff_mean"]) < 0.1e-3


def test_model_helpers_and_the_decks():
    from analysis.if_adc.models import headroom as H
    assert H.v200_peak(0.0) == pytest.approx(math.sqrt(2 * 1e-3 * 200.0))
    assert H.isolation_for_peak(0.414, 60.0, 1.0) == pytest.approx(60.0 + 20 * math.log10(0.414))
    assert H.linear_peak_v(0.4, -20.0, 0.0) == pytest.approx(4.0)
    li = H.leakage_inputs()
    assert li["period_s"] == pytest.approx(RAMP_S + GAP_S)
    jobs = H.jobs()
    assert len({j["key"] for j in jobs}) == len(jobs)
    for j in jobs:
        assert "PULSE(0 1 0" in j["deck"] and not any(ln.startswith(".tran") and "uic" in ln for ln in j["deck"].splitlines())     # starts from the .op: the gate is 0 at t = 0
    assert H.settled({"run": {"n_ramps": 5, "period_s": 110e-6, "tol_v": 1e-3, "settle_ramps": 3}, "ramp_diff_pin_v": [None, 5.0, 4e-4, 3e-4, 2e-4], "ramps": [{"diff_max": 1.0, "diff_min": -1.0}] * 5})["first_settled_ramp"] == 2
