"""Step 2 (IFA-01): the IF network's gain, corners and flatness. The hand check does not import the model."""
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


def _row(rid):
    return json.loads(SURVEY.read_text())["rows"][rid]


@pytest.mark.handcheck("IFA-01")
def test_hand_arithmetic_of_the_mid_band_gain_and_the_corners():
    # per leg: 0.5 V behind 120 ohm (half of 240 ohm differential, adi-adl5802-datasheet p3) with a 49.9 ohm pull-up to the AC-grounded 5VF
    rpu, rs, vs = 49.9, 120.0, 0.5
    v_node = vs * rpu / (rpu + rs)
    r_node = rpu * rs / (rpu + rs)
    # 10 nF coupling and 1 k input resistor are in series with that node, the 10 k feedback gives a gain of -10k / (1k + r_node)
    g_leg = 10e3 / (1e3 + r_node)
    v_adc_diff = 2 * v_node * g_leg                      # 1 V differential open circuit in
    g_if = v_adc_diff * (240.0 + 200.0) / 200.0          # referred to the mixer's 200 ohm sheet load
    hand_db = 20 * math.log10(g_if)
    assert hand_db == pytest.approx(15.9, abs=0.05)
    row = _row("ifa01_rx1_gain_100k")
    assert row["typ"] == pytest.approx(hand_db, abs=0.25)          # inductor loss, finite open-loop gain and the 2.2 nF cost a little
    # coupling corner 1/(2 pi (1k + r_node) 10n); feedback pole 1/(2 pi 10k 5p) is the upper limit of the upper corner
    f_lo = 1 / (2 * math.pi * (1e3 + r_node) * 10e-9)
    f_pole = 1 / (2 * math.pi * 10e3 * 5e-12)
    assert f_lo == pytest.approx(15.4e3, rel=0.01) and f_pole == pytest.approx(3.18e6, rel=0.01)
    assert _row("ifa01_rx1_corner_lo")["typ"] * 1e3 == pytest.approx(f_lo, rel=0.1)
    assert _row("ifa01_rx1_corner_hi")["typ"] * 1e3 < f_pole           # the inductors and capacitors only lower it
    # at 2 MHz the feedback pole alone takes 1.4 dB, so the span over 20 kHz to 2 MHz exceeds that plus the 20 kHz coupling loss of the one-pole corner
    loss_2m = -20 * math.log10(1 / math.sqrt(1 + (2e6 / f_pole) ** 2))
    loss_20k = -20 * math.log10(1 / math.sqrt(1 + (f_lo / 20e3) ** 2))
    assert loss_2m + loss_20k < 2 * _row("ifa01_rx1_flat_2m")["typ"]
    assert _row("ifa01_rx1_flat_2m")["status"] == "Gap"


def test_both_channels_have_the_same_network():
    for k in ("flat_2m", "gain_2m", "corner_hi"):
        assert _row(f"ifa01_rx1_{k}")["typ"] == pytest.approx(_row(f"ifa01_rx2_{k}")["typ"], abs=1e-6)


def test_the_circuit_is_read_from_the_netlist():
    from analysis._shared import netlist as NL
    from analysis.if_adc.models import if_network as N
    nl = NL.read()
    for ch in N.CHANNELS:
        c = N.build(ch, nl)
        by = {e["name"]: e for e in c["elements"]}
        assert len(by) == 18 and {a["name"] for a in c["amps"]} == set(N.CHANNELS[ch]["amps"].values())
        for e in c["elements"]:
            assert e["value"] == pytest.approx({"R": NL.ohms, "C": NL.farads, "L": NL.henries}[e["kind"]](nl.comps[e["name"]]["value"]))
        assert sorted(e["value"] for e in c["elements"] if e["cls"] == "Rfb") == [10e3, 10e3]


def test_the_model_matches_the_ltspice_runs():
    from analysis.if_adc.models import if_network as N
    r = N.spice_check()
    assert not r["missing"], "run sim/if_ac.py --plan and --run"
    assert len(r["jobs"]) >= 8 and r["worst_diff_db"] < 0.6
    for v in r["jobs"].values():
        assert abs(v["spice"]["g_100k"] - v["nodal"]["g_100k"]) < 0.1


def test_flatness_is_the_half_spread_and_the_corner_search_is_exhaustive():
    from analysis.if_adc.models import if_network as N
    c = N.build("RX1")
    s = N.search(c)
    assert s["n_combinations"] == 2 ** 9 * 3 * 2
    typ = N.metrics(c, N.typical_params())
    assert s["extremes"]["span_2m_db"]["max"][0] >= typ["span_2m_db"] >= s["extremes"]["span_2m_db"]["min"][0]
    assert _row("ifa01_rx1_flat_2m")["typ"] == pytest.approx(typ["span_2m_db"] / 2, abs=1e-6)


def test_probe_stub_capacitance_is_the_parallel_plate_of_the_pads():
    # eight bridged jumpers (JP5 to JP12) tie a 1.0 mm circular probe pad to the IF nets; pad box 1.0 mm^2 plus the jumper's box 0.95 x 0.6 mm = 1.57 mm^2,
    # over the 0.0994 mm L1-L2 prepreg of er 4.1 (analysis/_shared/stackup.yaml)
    from analysis.if_adc.models import if_network as N
    r = N.probe_stubs()
    c_hand_pf = 8.854e-12 * 4.1 * (1.0 + 0.95 * 0.6) * 1e-6 / 0.0994e-3 * 1e12
    assert c_hand_pf == pytest.approx(0.573, abs=0.002)
    assert sorted(s["jumper"] for s in r["stubs"]) == ["JP10", "JP11", "JP12", "JP5", "JP6", "JP7", "JP8", "JP9"]
    assert all(s["c_pf"] == pytest.approx(c_hand_pf, rel=0.01) for s in r["stubs"])
    assert r["c_max_pf"] < r["ref_c_pf"] == pytest.approx(5.0)
