"""Step 6: the PA enable step on 5V6 and 5V and its lines in the IF band (SNS-04): hand arithmetic from the hand-overs, and the model's own functions."""
from __future__ import annotations

import json
import math
import pathlib
import shutil
import sys

import numpy as np
import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HO = ROOT / "analysis/_shared/handover"
SURVEY = ROOT / "analysis/supply_noise/sim/survey.json"


def _q(name: str) -> dict:
    return yaml.safe_load((HO / f"{name}.yaml").read_text())["quantities"]


def _row(rid: str) -> dict:
    return json.loads(SURVEY.read_text())["rows"][rid]


def _loginterp(xs, ys, x):
    lx = [math.log(v) for v in xs]
    t = math.log(x)
    if t <= lx[0]:
        return ys[0]
    if t >= lx[-1]:
        return ys[-1]
    for i in range(len(lx) - 1):
        if lx[i] <= t <= lx[i + 1]:
            return ys[i] + (ys[i + 1] - ys[i]) * (t - lx[i]) / (lx[i + 1] - lx[i])


@pytest.mark.handcheck("SNS-04")
def test_hand_arithmetic_of_the_keying_step_and_its_if_line():
    s22 = _q("power")["regulator_step_response"]["value"]["U22"]
    s19 = _q("power")["regulator_step_response"]["value"]["U19"]
    # U22: RPK = 23.296 mV / 0.6211 A = 37.5 mohm, TAU = 9.7 us / ln 5 = 6.03 us; the 0.4 us edge rounds the peak by about T / 2 TAU = 3.3 %
    rpk = s22["peak_dev_typ_v"] / s22["step_typ_a"]
    tau = s22["t20_typ_us"] * 1e-6 / math.log(5)
    assert rpk == pytest.approx(0.0375, abs=0.0002) and tau == pytest.approx(6.03e-6, abs=0.02e-6)
    dip = rpk * s22["step_typ_a"] * (1 - s22["edge_s"] / (2 * tau))
    assert dip == pytest.approx(0.0225, abs=0.0003)
    assert _row("sns04_v5")["typ"] == pytest.approx(5.0 - dip, abs=0.0006)                # the deck's minimum on 5V
    assert _row("sns04_v5")["limit"] == 3.15 and _row("sns04_v5")["status"] == "Meets"
    # U19: 206.26 mV / 0.6211 A = 332 mohm, 41.21 us / ln 5 = 25.6 us: the dip at the end of its 0.4 us edge, and the 5V6 minimum
    dip6 = s19["peak_dev_typ_v"] * (1 - s19["edge_s"] / (2 * s19["t20_typ_us"] * 1e-6 / math.log(5)))
    assert _row("sns04_v56")["typ"] == pytest.approx(5.6 - dip6, abs=0.002)
    # the line k = 7 of the chirp-rate pulse train (duty 0.909 at 9090.9 Hz, 0.7635 A): current harmonic 2 I |sin(k pi D)| / (k pi), through U22's impedance, worst corner (0.0422 ohm, 7.8 us / ln 5)
    prf = 9090.91
    duty = 100e-6 * prf
    k = 7
    f = k * prf
    i_k = 2 * s22["step_max_a"] * abs(math.sin(k * math.pi * duty)) / (k * math.pi)
    rw = s22["peak_dev_worst_v"] / 0.7635
    tw = s22["t20_worst_us"] * 1e-6 / math.log(5)
    w = 2 * math.pi * f * tw
    v5 = i_k * rw * w / math.sqrt(1 + w * w)
    assert v5 == pytest.approx(2.64e-3, rel=0.02)
    # the 5V minimum with U22 in dropout (N2): the worst corner starts 5V6 at its rated-bound minimum 5.2897 V (power.yaml rail_setpoints), the 315 mV dip of U19 takes it to 4.975 V, and U22's dropout at the
    # total current of the step is the sheet's 0.25 V maximum at 2 A scaled to U22's maximum input current of power.yaml regulator_inputs, 1.0745 A with the PA on (round 2 G1; the step alone, 0.763 A, gave
    # 95 mV): 134 mV, 4.975 - 0.134 = 4.841 V is under the 5.000 V set point, so U22 follows its input; the deck adds its own 34 mV spike
    v6min = _q("power")["rail_setpoints"]["value"]["5V6"]["cases"]["rated_bound"]["min_v"]
    assert v6min == pytest.approx(5.2897, abs=1e-3)
    u22_total = next(r for r in _q("power")["rail_load_current"]["value"]["regulator_inputs"] if r["ref"] == "U22")["max_a"]
    assert u22_total == pytest.approx(1.0745, abs=1e-3)
    v5_dropout = v6min - 0.315 - 0.25 / 2.0 * u22_total
    assert v5_dropout < 5.0 and _row("sns04_v5")["worst"] == pytest.approx(v5_dropout - 0.034, abs=0.005) and _row("sns04_v5")["worst"] == pytest.approx(4.806, abs=0.003)
    # round 2 G2: the same node behind FB13 (0.18 ohm after testing, murata BLM18PG p1, times the mixer's 0.30 A of power.yaml, adl5802 p3) against the mixer's 4.75 V minimum
    vpos = _row("sns04_v5f")
    assert vpos["worst"] == pytest.approx(_row("sns04_v5")["worst"] - 0.18 * 0.30, abs=1e-4) and vpos["limit"] == 4.75
    assert vpos["margin"] == pytest.approx(vpos["worst"] - 4.75, abs=1e-6) and 0.0 < vpos["margin"] < 0.1 * 4.75 and vpos["finding"] == "P14" and vpos["needs_depth"]
    assert vpos["typ"] == pytest.approx(_row("sns04_v5")["typ"] - 0.09 * 0.22, abs=1e-4)
    assert _row("sns04_v56")["worst"] == pytest.approx(v6min - 0.315, abs=0.002)
    # the periodic deck's stored waveform, transformed here (not through the model): the 5VF line at 63.6 kHz is the 5V line times the FB13 and capacitor resonance (about 59 kHz with 5.2 uF), so
    # between 1 and 11 times; the worst corner is the larger of the 50 mohm ESR deck (peak to peak 0.0812 V before the dropout) and the lossless deck (0.0878 V), the latter is read here
    tdir = ROOT / "analysis/supply_noise/sim/tran"
    best = None
    for fn in tdir.glob("*.json"):
        d = json.loads(fn.read_text())
        t = np.array(d["t_s"])
        if len(t) == 0 or t[-1] - t[0] > 1e-3 or "n5vf" not in d["v"]:
            continue
        v = np.array(d["v"]["n5vf"])
        if abs((v.max() - v.min()) - 0.0878) < 0.002:
            best = (t, v)
    assert best is not None
    t, v = best
    per = 1 / prf
    grid = np.linspace(t[-1] - per, t[-1], 4096, endpoint=False)
    line = abs(np.fft.rfft(np.interp(grid, t, v)) / 4096 * 2)[k]
    assert 1.0 < line / v5 < 11.2
    # the IF pins: R51 and R52 are 49.9 ohm (0402WGF499JTCE, F = +-1 %); worst mismatch 2 % with Rp = R: slope 1 / 4R times dR = 0.998 ohm
    ratio = (1 / (4 * 49.9)) * (2 * 0.01 * 49.9)
    assert ratio == pytest.approx(0.005, abs=1e-5)
    v_diff = line * ratio
    # one IF gain makes the line and refers it (N1), and an unfolded line is at the same frequency: the gain cancels, so the antenna-port level is the line into the 200 ohm sheet load less the
    # front end's lowest hot gain; 200 ohm sheet load
    fe = min(_q("rf_chain")["front_end_gain_nf"]["value"][c]["worst_hot"]["gain_db"] for c in ("RX1", "RX2"))
    p_ant = 10 * math.log10(v_diff ** 2 / (2 * 200) * 1e3) - fe
    assert p_ant == pytest.approx(_row("sns04_if")["worst"], abs=0.7)
    # the floor in a 100 us bin at the fold (63.6 kHz) from the if_adc floor curve: the spur is above it, as the flagged row says
    nf = _q("if_adc")["board_noise_figure"]["value"]
    floor = _loginterp(nf["frequency_hz"], nf["channels"]["RX1"]["vented"]["floor_curve_dbm_hz"]["as_built"], f) + 40.0
    assert _row("sns04_if")["limit"] == pytest.approx(floor, abs=0.2) and _row("sns04_if")["finding"] == "P35"


def test_model_functions():
    from analysis.supply_noise.models import keying as KY
    z = KY.z_pair("U22", "typ")
    assert z["rpk_ohm"] * z["step_a"] == pytest.approx(z["peak_v"]) and z["tau_s"] * math.log(5) == pytest.approx(z["t20_s"])
    zw = KY.z_pair("U22", "worst")
    assert zw["step_a"] >= z["step_a"] and zw["rpk_ohm"] * zw["step_a"] == pytest.approx(zw["peak_v"])
    assert KY.cm_to_dm("worst")["ratio"] == pytest.approx(1 / (4 * 49.9) * 0.998) and KY.cm_to_dm("typ")["ratio"] < KY.cm_to_dm("worst")["ratio"]
    g, fc = KY.svr_gain("typ")
    assert 0 < g < 0.01 and fc == pytest.approx(1 / (2 * math.pi * KY.z_pair("U19", "typ")["tau_s"]))
    lines = KY.periodic_lines({"t_s": list(np.linspace(0, 1e-3, 4001)), "v": {"n5vf": [0.01 * math.sin(2 * math.pi * 2 * 9090.91 * x) for x in np.linspace(0, 1e-3, 4001)]}}, "typ")
    assert lines["lines"][1]["v_v"] == pytest.approx(0.01, rel=0.02) and lines["settled"]            # a pure line at twice the repetition rate comes out at its amplitude


@pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="needs the netlist (kicad-cli) and the stored transient results")
def test_keying_decks_are_stored_and_settle():
    from analysis.supply_noise import survey
    from analysis.supply_noise.models import keying as KY
    from analysis.supply_noise.sim import tran as TR
    groups = survey.analyses()["pins"]["groups"]
    js = KY.jobs(groups)
    assert len(js) == 5 and all(TR.cached(j) is not None for j in js)          # typ and worst, event and periodic, and the lossless twin of the worst periodic deck
    assert (ROOT / "analysis/supply_noise/sim/pa_keying.cir").read_text() == next(j for j in js if j["name"] == "event/typ")["deck"] + "\n"
    a = KY.analyse(groups)
    for c in ("typ", "worst"):
        assert a["cases"][c]["event"]["settled"] and a["cases"][c]["periodic"]["settled"]
        assert a["cases"][c]["event"]["n6"]["pre_dev_v"] <= 1e-6
        # the deck reproduces the published peak of U19 within the edge's rounding (4 %)
        e = a["cases"][c]["event"]["n6"]
        assert abs(e["peak_v"] / e["published_peak_v"] - 1) < 0.04


def test_dropout_follows_the_input_without_rejection():
    """N2: U22's dropout is the sheet's 0.25 V maximum at 2 A over that current (0.125 ohm); the worst corner starts 5V6 at the rated-bound minimum of power.yaml, the typical at nominal."""
    from analysis.supply_noise.models import keying as KY
    assert KY.vdo_ohm() == pytest.approx(0.125)
    assert KY.start_v("5V6", "typ") == pytest.approx(5.60008) and KY.start_v("5V6", "worst") == pytest.approx(5.289686, abs=1e-5)
    deck = KY.deck("worst", "event", {"net": "n", "caps": {"n": []}, "volts": {"typ": 5.0, "max": 5.3}})
    assert "min(5.0 + " in deck and "v(n6) - 0.125 * (0.31097" in deck and "+ v(cur))" in deck and "DC 5.289686" in deck       # the base load of U22 (1.0745 - 0.7635 A) plus the step


def test_base_and_total_current_of_u22_come_from_the_power_handover():
    """Round 2 G1: the dropout is scaled by the total current at the step, U22's regulator_inputs total of power.yaml (0.842374 A typical, 1.074476 A maximum), of which the step is part."""
    from analysis.supply_noise.models import keying as KY
    assert KY.total_a("U22", "typ") == pytest.approx(0.842374) and KY.total_a("U22", "worst") == pytest.approx(1.074476)
    assert KY.base_a("U22", "typ") == pytest.approx(0.842374 - 0.6211) and KY.base_a("U22", "worst") == pytest.approx(1.074476 - 0.7635)
