"""Step 3: buck tones to the sensitive pins (SNS-01) and to the converter (SNS-05): hand arithmetic from the hand-overs and the sheets, and the model's own functions."""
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


@pytest.mark.handcheck("SNS-01")
def test_hand_arithmetic_of_the_tone_at_a_direct_pin():
    # U8 OVDD sits on the 3V3D regulator output (U25, LD39200): tone = harmonic current of U18's inductor triangle x |Z| of its output bank x the regulator's rejection
    b = _q("power")["buck_operating_point"]["value"]["U18"]
    di, duty, f = b["ripple_typ_a"], b["t_on_typ_ns"] * 1e-9 * 1.1e6, 1.1e6
    a1 = di * math.sin(math.pi * duty) / (math.pi ** 2 * duty * (1 - duty))                  # first harmonic of a triangle of peak-to-peak di
    assert a1 == pytest.approx(0.02813, rel=1e-3)
    oc = _q("power")["output_capacitance"]["value"]["U18"]
    n_par = 0.0066 / oc["esr_typ_ohm"]                                                       # the per-part ESR over the bank ESR: 8 parts
    esl = 0.289e-9 / n_par                                                                   # ESL from |Z| and ESR at 10 MHz of the CL21A106KAYNNNE sheet
    w = 2 * math.pi * f
    z = abs(complex(oc["esr_typ_ohm"], w * esl - 1 / (w * oc["typ_f"])))
    assert z == pytest.approx(2.77e-3, rel=0.01)
    pts = json.loads((ROOT / "analysis/supply_noise/sim/curves.json").read_text())["figures"]["ldo_ld39200"]["points"]
    rej = _loginterp([p[0] for p in pts], [p[1] for p in pts], f)                           # the LD39200 curve (sheet Figure 17 p12), held flat past its last point
    assert 36 < rej < 41
    v = a1 * z * 10 ** (-rej / 20)
    assert _row("sns01_v_u8_ovdd")["typ"] == pytest.approx(v * 1e6, rel=0.02)
    # the bead and capacitors of a filtered pin cut the tone further: the VCO pin sees less than the direct pin by well over 20 dB
    assert _row("sns01_v_u10")["typ"] < _row("sns01_v_u8_ovdd")["typ"] / 10 ** (20 / 20)
    # the worst corner is at least the typical one in every row
    assert all(r["worst"] >= r["typ"] for k, r in json.loads(SURVEY.read_text())["rows"].items() if k.startswith("sns01_v_"))


@pytest.mark.handcheck("SNS-05")
def test_hand_arithmetic_of_the_level_at_the_converter():
    # U8 OVDD tone (no supply rejection published: 0 dB credit) at the converter pins in dBm into the 200 ohm sheet reference, to the antenna port by the typical gains
    v = _row("sns01_v_u8_ovdd")["typ"] * 1e-6
    p = 10 * math.log10(v ** 2 / (2 * 200.0) * 1e3)
    f_tone, fs = 1.1e6, 2e6
    f_fold = abs(f_tone - round(f_tone / fs) * fs)
    assert f_fold == pytest.approx(0.9e6)
    ia = _q("if_adc")
    dec = ia["decimator_response"]["value"]["response"]
    d_t = _loginterp(dec["frequency_hz"], dec["gain_db"], f_tone)
    d_f = _loginterp(dec["frequency_hz"], dec["gain_db"], f_fold)
    g = ia["if_gain_vs_frequency"]["value"]
    g_if = min(_loginterp(g["frequency_hz"], g["channels"][c]["typ_db"], f_fold) for c in ("RX1", "RX2"))
    fe = min(_q("rf_chain")["front_end_gain_nf"]["value"][c]["vented"]["gain_db"] for c in ("RX1", "RX2"))
    p_ant = p + d_t - d_f - g_if - fe
    assert _row("sns05_u8_ovdd")["typ"] == pytest.approx(p_ant, abs=0.3)
    # the floor in a 100 us beat bin: the board floor at 900 kHz + 10 log10(1 / 100 us) = +40 dB
    nf = ia["board_noise_figure"]["value"]
    floor = _loginterp(nf["frequency_hz"], nf["channels"]["RX1"]["vented"]["floor_curve_dbm_hz"]["as_built"], f_fold) + 40.0
    assert floor == pytest.approx(-115.3, abs=0.5)
    assert p_ant < floor - 20 and _row("sns05_u8_ovdd")["limit_role"] == "reference" and _row("sns05_u8_ovdd")["placeholder"] is True
    # U45's tone is cut by its supply rejection (60.9 dB at 1.1 MHz, sheet p13) and then raised by the IF gain: about 50 dB under the converter's own supply tone
    assert _row("sns05_u45")["typ"] < _row("sns05_u8_ovdd")["typ"] - 40


def test_model_functions():
    from analysis.supply_noise.models import paths as PA
    assert PA.triangle_harmonic(1, 1.0, 0.5) == pytest.approx(4 / math.pi ** 2)             # the symmetric triangle of peak-to-peak 1: 4 / pi^2
    assert PA.triangle_harmonic(2, 1.0, 0.5) == pytest.approx(0.0, abs=1e-12)               # even harmonics of D = 1/2 vanish
    assert PA.fold_hz(1.1e6, 2e6) == pytest.approx(0.9e6) and PA.fold_hz(2.1e6, 2e6) == pytest.approx(0.1e6) and PA.fold_hz(10e6, 2e6) == pytest.approx(0.0)
    assert PA.dbm_peak(1.0) == pytest.approx(10 * math.log10(1 / 400 * 1e3))
    assert PA.node("Net-(U10-VCC)") == "nnet__u10_vcc_"


@pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="needs the netlist (kicad-cli)")
def test_every_deck_has_a_stored_result_and_the_committed_deck_is_the_generated_one():
    from analysis._shared import netlist as NL
    from analysis.supply_noise import inputs as IN
    from analysis.supply_noise.models import paths as PA, pins as PN
    from analysis.supply_noise.sim import ripple_ac as RA
    groups = PN.analyse(NL.read(), IN.rail_nets(), IN.rail_at_pin, 0.0066)["groups"]
    js = PA.jobs(groups)
    assert len(js) == 24 and all(RA.cached(j["deck"]) is not None for j in js)
    typ = next(j for j in js if j["name"] == "3V8/typ")
    assert (ROOT / "analysis/supply_noise/sim/ripple_ac.cir").read_text() == typ["deck"] + "\n"
    assert "PSRR_LD39200" in typ["deck"] and ".ac dec" in typ["deck"] and "XFB3" in typ["deck"]


def test_one_if_gain_makes_and_refers_a_spur():
    from analysis.supply_noise.models import paths as PA
    """N1: a spur at f_spur that folds to f_fold gains (IF gain at f_spur - IF gain at f_fold) of ONE gain table of one channel, never the highest at one end and the lowest at the other. Hand arithmetic from the if_adc
    hand-over: the worst corner takes the largest such difference over the two channels and the lowest and highest tables."""
    import yaml
    g = yaml.safe_load((ROOT / "analysis/_shared/handover/if_adc.yaml").read_text())["quantities"]["if_gain_vs_frequency"]["value"]

    def at(vals, f):
        return float(np.interp(math.log(f), np.log(g["frequency_hz"]), vals))
    f_spur, f_fold = 9.92e6, 80e3                                       # a tone past the end of the table (held at 3 MHz) folding to 80 kHz
    cases = [at(g["channels"][c][k], f_spur) - at(g["channels"][c][k], f_fold) for c in ("RX1", "RX2") for k in ("lowest_db", "highest_db")]
    dec = yaml.safe_load((ROOT / "analysis/_shared/handover/if_adc.yaml").read_text())["quantities"]["decimator_response"]["value"]["response"]
    d = float(np.interp(math.log(f_spur), np.log(dec["frequency_hz"]), dec["gain_db"])) - float(np.interp(math.log(f_fold), np.log(dec["frequency_hz"]), dec["gain_db"]))
    assert PA.gain_shift_db(f_spur, f_fold, "worst") == pytest.approx(max(cases) + d, abs=1e-6)
    old_double_count = max(at(g["channels"][c]["highest_db"], f_spur) for c in ("RX1", "RX2")) - min(at(g["channels"][c]["lowest_db"], f_fold) for c in ("RX1", "RX2")) + d
    assert PA.gain_shift_db(f_spur, f_fold, "worst") < old_double_count - 3.0                 # the double count was worth 4 dB here


def test_the_worst_corner_is_searched_over_the_damping():
    from analysis.supply_noise.models import paths as PA
    """N3: the worst corner is the larger transfer of the damped (ESR 50 mohm) and the low-damping (no ESR) decks at each frequency."""
    a = {"f_hz": [1e5, 1e6], "mag": {"p": [1.0, 2.0]}}
    b = {"f_hz": [1e5, 1e6], "mag": {"p": [3.0, 1.0]}}
    assert PA.zt_at([a, b], "p", 1e5) == pytest.approx(3.0) and PA.zt_at([a, b], "p", 1e6) == pytest.approx(2.0)
    assert PA.CORNERS["worst_lo"]["esr"] == "lossless" and PA.ESR_LOSSLESS < PA.ESR_WORST and PA.SEARCHED["worst"] == ("worst", "worst_lo")
