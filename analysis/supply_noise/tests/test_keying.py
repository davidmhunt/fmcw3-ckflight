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
    # the periodic deck's stored waveform, transformed here (not through the model): the 5VF line at 63.6 kHz is the 5V line times the FB13 and capacitor resonance (the finding P35 reads the
    # BLM18PG181SN1D resonance at +20 dB near 79 kHz), so between 1 and 11 times
    tdir = ROOT / "analysis/supply_noise/sim/tran"
    best = None
    for fn in tdir.glob("*.json"):
        d = json.loads(fn.read_text())
        t = np.array(d["t_s"])
        if len(t) == 0 or t[-1] - t[0] > 1e-3 or "n5vf" not in d["v"]:
            continue
        v = np.array(d["v"]["n5vf"])
        if abs((v.max() - v.min()) - 0.0812) < 0.002:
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
    # through the highest IF gain at the line and the lowest at its fold (same frequency), the front end's lowest hot gain, the decimator cancels at an unfolded line; 200 ohm sheet load
    ia = _q("if_adc")["if_gain_vs_frequency"]["value"]
    g_make = max(_loginterp(ia["frequency_hz"], ia["channels"][c]["highest_db"], f) for c in ("RX1", "RX2"))
    g_ref = min(_loginterp(ia["frequency_hz"], ia["channels"][c]["lowest_db"], f) for c in ("RX1", "RX2"))
    fe = min(_q("rf_chain")["front_end_gain_nf"]["value"][c]["worst_hot"]["gain_db"] for c in ("RX1", "RX2"))
    p_conv = 10 * math.log10((v_diff * 10 ** (g_make / 20)) ** 2 / (2 * 200) * 1e3)
    p_ant = p_conv - g_ref - fe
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
    assert len(js) == 4 and all(TR.cached(j) is not None for j in js)
    assert (ROOT / "analysis/supply_noise/sim/pa_keying.cir").read_text() == next(j for j in js if j["name"] == "event/typ")["deck"] + "\n"
    a = KY.analyse(groups)
    for c in ("typ", "worst"):
        assert a["cases"][c]["event"]["settled"] and a["cases"][c]["periodic"]["settled"]
        assert a["cases"][c]["event"]["n6"]["pre_dev_v"] <= 1e-6
        # the deck reproduces the published peak of U19 within the edge's rounding (4 %)
        e = a["cases"][c]["event"]["n6"]
        assert abs(e["peak_v"] / e["published_peak_v"] - 1) < 0.04
