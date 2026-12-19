"""Step 7: the receive floor from phase noise on the TX leakage (SNS-07) and the regulators' own noise (SNS-08): hand arithmetic from the hand-overs and the sheets, and the model's own functions."""
from __future__ import annotations

import json
import math
import pathlib
import shutil
import sys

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


def _grid_and_floor():
    nf = _q("if_adc")["board_noise_figure"]["value"]
    lo, hi = nf["band_hz"]
    fl = nf["channels"]["RX1"]["vented"]["floor_curve_dbm_hz"]["as_built"]
    return [f for f in nf["frequency_hz"] if lo <= f <= hi], (lambda f: _loginterp(nf["frequency_hz"], fl, f))


def _s_leak(case: str, corner: str):
    """Hand evaluation of S = P_tx - isolation + L(f) + 10 log10(4 sin^2(pi f tau)) over the IF band grid and the stable band points; the point with the least margin to the floor."""
    lk = _q("rf_chain")["tx_rx_leakage"]["value"]
    tx = _q("rf_chain")["tx_power"]["value"]["at_sma"]["typ_dbm" if corner == "typ" else "high_dbm"]
    tau = lk["delay_s"][corner]
    pn = _q("clocks")["phase_noise"]["value"]
    lt = _q("clocks")["loop_transfer"]["value"]
    pts = [k for k in pn if k.endswith("@" + case) and lt[k]["linear_loop_stable"]]
    if corner == "typ":
        pts = [f"5.75@{case}"]
    grid, floor = _grid_and_floor()
    best = None
    f_b = lk["beat_hz"][corner]
    for k in pts:
        for f in grid:
            # the output at f holds the LO offsets |f - f_b| and f + f_b of the leakage beat f_b: the larger noise of the two
            s = max(tx - lk["isolation_db"] + _loginterp(pn[k]["offset_hz"], pn[k]["total_dbc_hz"], o) + 10 * math.log10(4 * math.sin(math.pi * o * tau) ** 2) for o in (abs(f - f_b), f + f_b))
            m = floor(f) - s
            if best is None or m < best[0]:
                best = (m, s, f, k)
    return best


@pytest.mark.handcheck("SNS-07")
def test_hand_arithmetic_of_the_leakage_phase_noise():
    # 20.767 dBm TX less 40 dB isolation = -19.233 dBm; at the 788 kHz offset (780 kHz beat plus the 8.0 kHz leakage beat) the 5.75 GHz phase noise is -90.7 dBc/Hz and 4 sin^2(pi f tau) at 1 ns is about -46.1 dB
    assert 20.767 - 40.0 == pytest.approx(-19.233)
    assert 20 * math.log10(2 * math.sin(math.pi * 788e3 * 1.0007e-9)) == pytest.approx(-46.1, abs=0.05)
    m, s, f, k = _s_leak("main", "typ")
    assert f == 780e3 and k == "5.75@main"
    r = _row("sns07_leak_noise")
    assert r["typ"] == pytest.approx(s, abs=0.05) and r["unit"] == "dBm/Hz"
    assert m == pytest.approx(0.77, abs=0.1)                                      # inside 3 dB of the thermal floor at the placeholder isolation
    mw, sw, fw, kw = _s_leak("main", "worst")
    assert r["worst"] == pytest.approx(sw, abs=0.05) and mw < -30                  # 3 m path (10 ns) and the high TX power: 33 dB above the floor
    assert r["limit"] == pytest.approx(_grid_and_floor()[1](fw), abs=0.05)
    assert r["status"] == "Above reference floor" and r["finding"] == "R3" and r["placeholder"] is True
    ms, ss, fs, ks = _s_leak("special", "typ")
    assert _row("sns07_leak_noise_20mhz")["typ"] == pytest.approx(ss, abs=0.05) and ms > 3.0


@pytest.mark.handcheck("SNS-08")
def test_hand_arithmetic_of_the_regulator_noise_on_the_tune_line():
    # U21 (TPS7A4901 Figure 27 p11): 0.011 uV/rtHz at the 100 kHz end of the plot, held at 940 kHz (typical); U7's rejection from its Figure 6 curve (p11) 17.1 dB at the end of its curve (961 kHz), gain 1 + R6 / R5 = 2
    f = 940e3
    cur = json.loads((ROOT / "analysis/supply_noise/sim/curves.json").read_text())["figures"]["u7_tlv172"]["points"]
    rej = _loginterp([p[0] for p in cur], [p[1] for p in cur], f)
    assert 16.5 < rej < 17.5
    v_tune = 0.011e-6 * 10 ** (-rej / 20) * 2.0
    assert v_tune == pytest.approx(3.1e-9, rel=0.05)
    lt = _q("clocks")["loop_transfer"]["value"]["5.75@main"]
    h = 10 ** (_loginterp(lt["offset_hz"], lt["tune_to_out_rad_per_v_mag_db"], f) / 20)
    s_phi = (v_tune * h) ** 2                                                       # rad^2 per Hz
    p_leak = 20.767 - 40.0
    s = p_leak + 10 * math.log10(s_phi / 2) + 20 * math.log10(2 * math.sin(math.pi * f * 1.0007e-9))
    r = _row("sns08_tune")
    assert r["typ"] == pytest.approx(s, abs=0.5)
    _, floor = _grid_and_floor()
    assert floor(f) - s > 30                                                        # typical: the tune-line noise is 34 dB under the floor
    assert r["worst"] > -140 and r["status"] == "Above reference floor" and r["finding"] == "P33" and r["unit"] == "dBm/Hz"
    # the gain blocks' AM: S = 0.52 dB/V, 0.020 uV/rtHz at the pin at most a few times that: even at 20 dB of bead resonance the density is under the floor
    am = (0.52 * 0.020e-6 * 10 / 8.686) ** 2
    assert p_leak + 10 * math.log10(am) < _grid_and_floor()[1](980e3) - 20
    assert _row("sns08_gain_blocks")["status"] == "Below reference floor" and _row("sns08_gain_blocks")["worst"] < _row("sns08_gain_blocks")["limit"]


def test_model_functions():
    from analysis.supply_noise.models import floors as FL
    assert FL.range_corr_db(1e6, "typ") == pytest.approx(20 * math.log10(2 * math.sin(math.pi * 1e6 * 1.0006922855944562e-9)), abs=1e-6)
    g = FL.grid_hz()
    assert g[0] == 20e3 and g[-1] <= 1e6 and len(g) == 25
    assert FL.floor_dbm_hz(20e3) == pytest.approx(-133.19)
    assert FL.leak_carrier_dbm("typ") == pytest.approx(-19.233, abs=0.001)
    assert FL.reg_noise_v("U20", 1e5, "worst")[0] == pytest.approx(0.03e-6) and FL.reg_noise_v("U21", 1e6, "typ") == (pytest.approx(0.011e-6), True)
    assert FL.reg_noise_v("U21", 5e4, "typ")[1] is False and FL.reg_noise_v("U21", 1e6, "worst")[0] == pytest.approx(0.087e-6)
    pts = FL.pm_points("main", "worst")
    assert 5.75 in pts and 5.2 not in pts and FL.pm_points("main", "typ") == [5.75]


@pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="needs the netlist (kicad-cli) and the stored AC results")
def test_supply_noise_tops_are_the_largest_of_the_grid():
    from analysis.supply_noise import survey
    from analysis.supply_noise.models import floors as FL
    a = survey.analyses()
    fl = a["floors"]
    assert not fl["missing"] and set(fl["supply"]) == {"typ", "worst"}
    for c in ("typ", "worst"):
        for k, v in fl["supply"][c].items():
            assert v["top"]["margin_db"] <= v["top"]["floor_dbm_hz"] - v["top"]["s_dbm_hz"] + 1e-9 and v["n"] == (25 if c == "typ" else 75)


def test_leakage_noise_is_evaluated_at_the_offsets_around_the_leakage_beat():
    """SNS-07 (N7): the output at the beat f holds the LO offsets |f - f_b| and f + f_b of the leakage beat f_b; the larger noise is kept and the shift against the offset f itself is reported."""
    from analysis.supply_noise.models import floors as FL
    r = FL.leakage_noise("main", "worst")
    assert r["top"]["beat_hz"] == pytest.approx(80055.4, rel=1e-4) and r["top"]["f_off_hz"] in (abs(r["top"]["f_hz"] - r["top"]["beat_hz"]), r["top"]["f_hz"] + r["top"]["beat_hz"])
    assert all(p["shift_db"] >= -1e-9 or p["f_off_hz"] > 0 for p in r["points"]) and max(p["shift_db"] for p in r["points"]) > 0.0
