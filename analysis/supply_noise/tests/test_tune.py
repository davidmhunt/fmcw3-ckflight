"""Step 4: the 12 V tones on the tune line (SNS-02): hand arithmetic from the hand-overs and the sheets, and the model's own functions."""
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


@pytest.mark.handcheck("SNS-02")
def test_hand_arithmetic_of_the_tune_line_and_the_spur():
    f = 1.1e6
    # 1. the input pulses of the three bucks at their typical load: I_n = 2 I sin(n pi D) / (n pi), n = 1
    bk = _q("power")["buck_operating_point"]["value"]
    total = 0.0
    for r in ("U17", "U18", "U19"):
        d = bk[r]["t_on_typ_ns"] * 1e-9 * f
        total += 2 * bk[r]["i_out_typ_a"] * math.sin(math.pi * d) / math.pi
    assert 0.85 < total < 0.95                                                              # 0.066 + 0.30 + 0.54 A
    i17 = 2 * 0.397 * math.sin(math.pi * 0.08404) / math.pi
    assert i17 == pytest.approx(0.0658, abs=0.001)
    # 2. the 12 V ladder: a plausibility bound by hand. The 12 V caps total 5 x 1.86 + 0.411 uF = 9.7 uF (power input_capacitance typ), 13 mohm at 1.1 MHz;
    #    the tone cannot be less than the current into those caps alone (the inductances only add) and is a few times that at most
    v12 = _row("sns02_v12_u21")["typ"] * 1e-3
    c_tot = _q("power")["input_capacitance"]["value"]["rail"]["typ_f"]
    z_lump = 1 / (2 * math.pi * f * c_tot)
    assert 0.3 * total * z_lump < v12 < 4 * total * z_lump
    # 3. U21's rejection (TPS7A4901 Figure 14, p9) and U7's (TLV172 Figure 6, p11) from the digitised curves, the stage noise gain 1 + R6 / R5 = 2
    cur = json.loads((ROOT / "analysis/supply_noise/sim/curves.json").read_text())["figures"]
    r21 = _loginterp([p[0] for p in cur["u21"]["points"]], [p[1] for p in cur["u21"]["points"]], f)
    r7 = _loginterp([p[0] for p in cur["u7_tlv172"]["points"]], [p[1] for p in cur["u7_tlv172"]["points"]], f)
    assert 36 < r21 < 41 and 15 < r7 < 19
    v_tune = v12 * 10 ** (-r21 / 20) * 10 ** (-r7 / 20) * 2
    assert _row("sns02_v_tune")["typ"] * 1e-6 >= v_tune * 0.99                              # the row is the largest tone of all harmonics; this is the fundamental's, the tone of the spur rows
    # 4. the PLL transfer at 5.75 GHz, 40 MHz PFD (clocks loop_transfer, rad per volt) and the small-angle sideband beta / 2
    lt = _q("clocks")["loop_transfer"]["value"]["5.75@main"]
    h = 10 ** (_loginterp(lt["offset_hz"], lt["tune_to_out_rad_per_v_mag_db"], f) / 20)
    beta = v_tune * h
    sb = 20 * math.log10(beta / 2)
    assert _row("sns02_tx_sideband")["typ"] == pytest.approx(sb, abs=0.3)
    assert beta < 0.2                                                                       # the small-angle rule holds
    # 5. the leakage: beta |sin(pi f tau)| of the carrier, tau = 1 ns typical (rf_chain tx_rx_leakage), 40 dB below the 20.767 dBm TX; spur at f_b +- f, folded to |f - 2 MHz|
    lk = _q("rf_chain")["tx_rx_leakage"]["value"]
    tau, f_b = lk["delay_s"]["typ"], lk["beat_hz"]["typ"]
    p_leak = _q("rf_chain")["tx_power"]["value"]["at_sma"]["typ_dbm"] - lk["isolation_db"]
    assert p_leak == pytest.approx(-19.233, abs=0.001)
    dbc = 20 * math.log10(beta * abs(math.sin(math.pi * f * tau)))
    ia = _q("if_adc")
    dec = ia["decimator_response"]["value"]["response"]
    g = ia["if_gain_vs_frequency"]["value"]
    ps = []
    for fs in (f + f_b, abs(f - f_b)):
        fold = abs(fs - round(fs / 2e6) * 2e6)
        shift = (max(_loginterp(g["frequency_hz"], g["channels"][c]["typ_db"], fs) for c in ("RX1", "RX2"))
                 - min(_loginterp(g["frequency_hz"], g["channels"][c]["typ_db"], fold) for c in ("RX1", "RX2"))
                 + _loginterp(dec["frequency_hz"], dec["gain_db"], fs) - _loginterp(dec["frequency_hz"], dec["gain_db"], fold))
        ps.append(p_leak + dbc + shift)
    assert min(abs(_row("sns02_leak_spur")["typ"] - p) for p in ps) < 0.5
    # the floor in a 100 us bin near 900 kHz is about -115 dBm: the typical spur is above it, as the flagged row says
    assert _row("sns02_leak_spur")["typ"] > -115.3 and _row("sns02_leak_spur")["status"] == "Above reference floor" and _row("sns02_leak_spur")["finding"] == "P33"


def test_model_functions():
    from analysis.supply_noise.models import tune as TU
    assert TU.input_harmonic(1, 1.0, 0.5) == pytest.approx(2 / math.pi)                    # a square pulse train of height 1: 2 / pi
    assert TU.input_harmonic(2, 1.0, 0.5) == pytest.approx(0.0, abs=1e-12)
    assert TU.sideband_dbc(1e-3, 100.0) == pytest.approx(20 * math.log10(0.05))
    assert TU.leakage_spur(0.1, 1e6, 1e-9) == pytest.approx(20 * math.log10(0.1 * math.sin(math.pi * 1e-3)))
    t = TU.tune_line(1e-3, 1.1e6, 0, 2.0)
    assert t["v_tune_v"] == pytest.approx(1e-3 * 10 ** (-(t["rej_u21_db"] + t["rej_u7_db"]) / 20) * 2.0)
    assert TU.pair_nh("typ")["IN-U21"] == 1.42 and TU.pair_nh("low")["IN-U21"] < TU.pair_nh("high")["IN-U21"]


@pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="needs the netlist (kicad-cli) and the stored AC results")
def test_ladder_decks_are_stored_and_the_psrr_block_agrees_with_the_python_curve():
    from analysis.supply_noise.models import regulators as RG, tune as TU
    from analysis.supply_noise.sim import ripple_ac as RA
    js = TU.jobs([])
    assert len(js) == 12 and all(RA.cached(j["deck"]) is not None for j in js)
    typ = next(j for j in js if j["name"] == "tune/chain/typ/typ")
    assert (ROOT / "analysis/supply_noise/sim/tune_line.cir").read_text() == typ["deck"] + "\n"
    res = RA.load(typ["deck"])
    from analysis.supply_noise.models import paths as PA
    z21, v10 = PA.zt_at(res, "n21", 1.1e6), PA.zt_at(res, "n10", 1.1e6)
    assert v10 / z21 == pytest.approx(10 ** (-RG.rejection_db("u21", 1.1e6, 0) / 20), rel=0.01)
