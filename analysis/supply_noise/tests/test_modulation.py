"""Step 5: ripple as AM and FM, the clock supply and the digital load noise (SNS-03, SNS-06): hand arithmetic from the hand-overs and the sheets, and the model's own functions."""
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


def _leak_spur_typ(dbc: float, f: float) -> float:
    """Antenna-port level (dBm) of the spur of relative level `dbc` at offset f from the leakage beat, typical corner; the one of the two (f_b +- f) with the least margin."""
    lk = _q("rf_chain")["tx_rx_leakage"]["value"]
    f_b = lk["beat_hz"]["typ"]
    p_leak = _q("rf_chain")["tx_power"]["value"]["at_sma"]["typ_dbm"] - lk["isolation_db"]
    ia = _q("if_adc")
    dec = ia["decimator_response"]["value"]["response"]
    g = ia["if_gain_vs_frequency"]["value"]
    nf = ia["board_noise_figure"]["value"]
    fl = nf["channels"]["RX1"]["vented"]["floor_curve_dbm_hz"]["as_built"]
    ramp = 100e-6
    best = None
    for fs in (f + f_b, abs(f - f_b)):
        fold = abs(fs - round(fs / 2e6) * 2e6)
        shift = (max(_loginterp(g["frequency_hz"], g["channels"][c]["typ_db"], fs) for c in ("RX1", "RX2"))
                 - min(_loginterp(g["frequency_hz"], g["channels"][c]["typ_db"], fold) for c in ("RX1", "RX2"))
                 + _loginterp(dec["frequency_hz"], dec["gain_db"], fs) - _loginterp(dec["frequency_hz"], dec["gain_db"], fold))
        p = p_leak + dbc + shift
        floor = _loginterp(nf["frequency_hz"], fl, fold) + 10 * math.log10(1 / ramp)
        if best is None or floor - p < best[0]:
            best = (floor - p, p)
    return best[1]


@pytest.mark.handcheck("SNS-03")
def test_hand_arithmetic_of_the_am_of_a_gain_block():
    # TRF37A73 (ti-trf37a73-datasheet p6 Figure 1) at 5.8 GHz: gain 10.558 dB on the 3.0 V curve, 10.636 dB on the 3.15 V curve (vertices of the vector plot): 0.52 dB per volt
    s = (10.636 - 10.558) / 0.15
    assert s == pytest.approx(0.52, abs=0.01)
    # the tone at U9's VCC (the 1.1 MHz fundamental at the 3V0 pin behind FB5, the step 3 row) and the AM index m = S v / 8.686
    v = _row("sns01_v_u9")["typ"] * 1e-6
    m = s * v / 8.686
    assert m == pytest.approx(1.9e-7, rel=0.05)
    dbc = 20 * math.log10(m / 2)                                      # J1 / J0 = m / 2 for each sideband
    assert dbc == pytest.approx(-140.4, abs=0.5)
    # carried to the leakage beat (AM has no range correlation), folded and shifted by the IF gain and the decimator
    p = _leak_spur_typ(dbc, 1.1e6)
    r = _row("sns03_gain_am")
    assert r["typ"] == pytest.approx(p, abs=0.6) and r["unit"] == "dBm" and r["finding"] == "SN3"
    # the LNA's sheet has no gain against VCC: the bound is gain proportional to VCC, 8.686 / 3.0 V = 2.895 dB/V
    sl = 8.686 / 3.0
    vl = _row("sns01_v_u11")["typ"] * 1e-6
    pl = _leak_spur_typ(20 * math.log10(sl * vl / 8.686 / 2), 1.1e6)
    assert _row("sns03_lna_am")["typ"] == pytest.approx(pl, abs=0.6)
    # the mixer: ADL5802 Figure 8 p7, the 25 C curve 1.568 dB at 4.75 V and 1.577 dB at 5.25 V: 0.018 dB/V typical end to end
    assert (1.577 - 1.568) / 0.5 == pytest.approx(0.018, abs=0.002)
    # the VCO: pushing 12 MHz/V (p1) over the tuning gain 112.4 MHz/V at 5.75 GHz makes a tune-line equivalent of 0.107 V per volt of ripple
    kv = _q("clocks")["loop_transfer"]["value"]["5.75@main"]["kv_hz_per_v"]
    assert 12e6 / kv == pytest.approx(0.107, abs=0.001)
    assert _row("sns03_vco_fm")["typ"] < -150 and _row("sns03_vco_fm")["worst"] < -100             # ripple of nanovolts at the VCO pin: nothing near the floor


@pytest.mark.handcheck("SNS-06")
def test_hand_arithmetic_of_the_clock_supply_and_the_load_noise():
    vdd = 3.3
    # TCXO: 0.1 ppm for VCC +-5 % (epson p1) = 0.1e-6 / 0.165 V = 0.606 ppm/V, 24.2 Hz/V at 40 MHz
    per_v = 0.1e-6 / (0.05 * vdd)
    assert per_v * 40e6 == pytest.approx(24.24, abs=0.05)
    v = _row("sns01_v_y2")["typ"] * 1e-6                                 # the 1.1 MHz tone at Y2's pin behind FB1
    beta_ref = 40e6 * per_v * v / 1.1e6
    cl = _q("clocks")["loop_transfer"]["value"]["5.75@main"]
    closed = 10 ** (_loginterp(cl["offset_hz"], cl["closed_mag_db"], 1.1e6) / 20)
    assert 20 * math.log10(closed) == pytest.approx(43.0, abs=0.5)         # N = 143.75 in band is 43.2 dB; the loop is flat there at 1.1 MHz
    beta = beta_ref * closed
    tau = _q("rf_chain")["tx_rx_leakage"]["value"]["delay_s"]["typ"]
    dbc = 20 * math.log10(beta * math.sin(math.pi * 1.1e6 * tau))
    p = _leak_spur_typ(dbc, 1.1e6)
    assert _row("sns06_y2_ref")["typ"] == pytest.approx(p, abs=1.0)
    # U6: the edge shifts rise / (1.6 VDD) per volt = 2 ns / 5.28 V = 379 ps/V (microchip p3, 15 pF, typical rise); the PLL path
    st = 2e-9 / (1.6 * vdd)
    assert st == pytest.approx(378.8e-12, rel=0.001)
    beta_u6 = 2 * math.pi * 40e6 * st * v * closed
    p6 = _leak_spur_typ(20 * math.log10(beta_u6 * math.sin(math.pi * 1.1e6 * tau)), 1.1e6)
    assert _row("sns06_u6_ref")["typ"] == pytest.approx(p6, abs=1.0)
    # the converter clock: the same shift on an IF tone at the leakage beat 8005.5 Hz, 2 pi f_b dt, sideband beta / 2 relative to the tone
    fb = _q("rf_chain")["tx_rx_leakage"]["value"]["beat_hz"]["typ"]
    beta_adc = 2 * math.pi * fb * st * v
    assert 20 * math.log10(beta_adc / 2) < -200
    assert _row("sns06_u6_adc")["typ"] == pytest.approx(_leak_spur_typ(20 * math.log10(beta_adc / 2), 1.1e6), abs=1.0)
    # the load noise: the first line of a 0.484 A pulse of duty 0.909 at 9090.9 Hz through U25's 21.8 mohm and 71.9 us (power regulator_step_response), 1 us edge
    s = _q("power")["regulator_step_response"]["value"]["U25"]
    rpk, taur = s["peak_dev_typ_v"] / s["step_typ_a"], s["t20_typ_us"] * 1e-6 / math.log(5)
    assert rpk == pytest.approx(0.0218, abs=0.0002) and taur == pytest.approx(71.9e-6, abs=0.2e-6)
    i1 = 2 * s["step_typ_a"] * abs(math.sin(math.pi * 0.909091)) / math.pi
    w = 2 * math.pi * 9090.91 * taur
    v_rail = i1 * rpk * w / math.sqrt(1 + w * w)
    assert v_rail == pytest.approx(1.84e-3, rel=0.03)
    assert _row("sns06_load_u6")["finding"] == "P5" and _row("sns06_load_y2")["worst"] > -105


def test_model_functions():
    from analysis.supply_noise.models import modulation as MO
    from analysis.supply_noise.models import sheets as SH
    assert MO.sideband_dbc(2e-3) == pytest.approx(-60.0)
    assert MO.am_depth(8.686, 1e-3) == pytest.approx(1e-3, rel=1e-3)
    assert SH.proportional_db_per_v(5.0) == pytest.approx(1.737, abs=0.001)
    assert SH.edge_timing_s_per_v(3e-9, 3.3) == pytest.approx(568.2e-12, rel=0.001)
    assert SH.tcxo_coeff_per_v(3.3) == pytest.approx(6.06e-7, rel=0.001)
    t = SH.trf37a73_db_per_v(5800.0)
    assert t["typ"] == pytest.approx(0.52, abs=0.02) and t["worst"] >= t["typ"] and t["page"] == 6
    a = SH.adl5802_db_per_v()
    assert a["typ"] == pytest.approx(0.018, abs=0.003) and a["worst"] == pytest.approx(0.1235, abs=0.005) and a["page"] == 7
    assert SH.noise_density_uv(SH.TPS_NOISE, 1e5) == pytest.approx(0.011) and SH.noise_density_uv(SH.TPS_NOISE, 1e6) == pytest.approx(0.011)
    assert SH.noise_density_uv(SH.TPS_NOISE, 1e6, "max") == pytest.approx(0.087)
    for name in SH.TABLE.values:
        sheet, page, _ = SH.TABLE.source(name)
        assert page >= 1 and sheet.endswith(("datasheet", "sheet"))


def test_leak_path_and_the_tx_sideband():
    from analysis.supply_noise.models import modulation as MO
    r = MO.leak_path(-100.0, 1.1e6, "typ")
    assert r["f_fold_hz"] == pytest.approx(908e3, rel=0.01) or r["f_fold_hz"] == pytest.approx(892e3, rel=0.01)
    assert r["margin_db"] == pytest.approx(r["floor_dbm"] - r["p_ant_dbm"])
    assert MO.leak_path(-100.0, 5000.0, "typ") is None or MO.leak_path(-100.0, 5000.0, "typ")["f_fold_hz"] >= 2e4


@pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="needs the netlist (kicad-cli) and the stored AC results")
def test_noise_decks_are_stored_and_the_load_lines_follow_the_pulse_train():
    from analysis.supply_noise import inputs as IN
    from analysis.supply_noise import survey
    from analysis.supply_noise.models import modulation as MO
    from analysis.supply_noise.sim import ripple_ac as RA
    groups = survey.analyses()["pins"]["groups"]
    js = MO.jobs(groups)
    assert len(js) == 3 and all(RA.cached(j["deck"]) is not None for j in js)
    assert "PSRR_" not in js[0]["deck"] and "Vn_3V0 n3v0 0 DC 0 AC 1" in js[0]["deck"]
    lt = MO.load_tones("typ", groups, MO.transfer("typ", groups))
    k1 = lt["tones"][0]
    assert k1["f_hz"] == pytest.approx(IN.chirp()["main"]["repetition_hz"]) and k1["v_rail"] == pytest.approx(1.84e-3, rel=0.03)
    assert 0 < k1["transfer"] <= 1.05 and lt["tones"][-1]["f_hz"] <= 3e6


def test_mixer_gain_moves_with_vset_through_r49():
    """Round 2 G3: R49 (2 kohm) feeds VSET from 5VF with R50 DNP, so the 5VF ripple reaches VSET one to one; the slope is read from the sheet's Figure 5 (p7) and Figure 29 (p12), whose vertices stored in
    sens.json are re-read here: typical = the largest last-segment slope (4.5 to 5 V), bound = the steepest segment. Hand arithmetic: Figure 29 falls from -0.625 dB at 2.0 V to -0.521 at 2.5 V, 0.208 dB/V."""
    import json
    cv = json.loads((ROOT / "analysis/supply_noise/sim/sens.json").read_text())["adl5802"]["vset"]["curves"]
    assert len(cv["fig29_2p5ghz"]) == 7 and cv["fig29_2p5ghz"][0] == [1.999, -0.625] and cv["fig5_1900mhz"][-1] == [5.001, 1.401]
    assert abs(cv["fig29_2p5ghz"][1][1] - cv["fig29_2p5ghz"][0][1]) / 0.5 == pytest.approx(0.208, abs=0.001)
    assert abs(cv["fig5_1900mhz"][-1][1] - cv["fig5_1900mhz"][-2][1]) / 0.5 == pytest.approx(0.052, abs=0.001)
    from analysis.supply_noise.models import sheets as SH
    s = SH.adl5802_vset_db_per_v()
    assert s["typ"] == pytest.approx(0.052, abs=0.002) and s["worst"] == pytest.approx(0.208, abs=0.003)
    rows = json.loads((ROOT / "analysis/supply_noise/sim/survey.json").read_text())["rows"]
    assert rows["sns03_mixer_vset_am"]["finding"] == "SN3" and rows["sns03_mixer_vset_am"]["margin"] > 10


def test_spurs_past_the_if_gain_table_say_so():
    """Round 2 G4: the if_adc IF gain table ends at 3 MHz; a spur at 10 MHz holds its last value and its row carries the out-of-range text; a spur at 1 MHz does not."""
    from analysis.supply_noise.models import paths as PA
    assert PA.if_table_exceeded(10e6, 80e3) and not PA.if_table_exceeded(1.1e6, 908e3)
    import json
    rows = json.loads((ROOT / "analysis/supply_noise/sim/survey.json").read_text())["rows"]
    for rid in ("sns02_leak_spur", "sns02_leak_spur_20mhz"):
        assert "3 MHz" in rows[rid]["out_of_range"] and "3 MHz" in rows[rid]["corner"]
