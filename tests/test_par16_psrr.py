"""par-16 step 3: the AD9238 supply-rejection check (analysis/20_adc_2rx_apply/psrr.py) and its stored result."""
import importlib.util
import json
import math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "analysis" / "20_adc_2rx_apply" / "psrr.py"


@pytest.fixture(scope="module")
def psrr():
    spec = importlib.util.spec_from_file_location("par16_psrr", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def stored():
    return json.loads((ROOT / "analysis" / "20_adc_2rx_apply" / "sim" / "psrr.json").read_text())


def test_stored_result_is_current(psrr, stored):
    out = psrr.compute(json.loads(psrr.LOADS.read_text()), json.loads(psrr.POWER.read_text()))
    assert json.loads(json.dumps(out)) == stored


def test_fitted_buck_frequency_only(stored):
    """U17-U19 are LMR51420YFDDCR (1.1 MHz trim, ti-lmr51420 p.5: 0.95 / 1.1 / 1.25 MHz); no 500 kHz case."""
    assert stored["buck"]["part"] == "LMR51420YFDDCR"
    assert stored["buck"]["fsw_MHz"] == {"min": 0.95, "typ": 1.1, "max": 1.25}
    assert "500 kHz" not in json.dumps(stored["ripple_3v8"])


def test_ripple_matches_rail_loads(stored):
    """eq. 10 here equals analysis/12_rail_loads at 1.1 MHz, and eq. 13 gives dV = dIL / (8 f C)."""
    r = stored["ripple_3v8"]["typ"]
    assert r["dIL_pp_A"] == pytest.approx(stored["buck"]["loads_json_dIL_1p1MHz_A"], rel=1e-9)
    assert r["dV_pp_mV"] == pytest.approx(r["dIL_pp_A"] / (8 * 1.1e6 * 80e-6) * 1e3, rel=1e-9)


def test_ideal_c_fundamental_within_waveform_bound(stored):
    for r in stored["ripple_3v8"].values():
        assert r["harmonics"]["1"]["V_ideal_C_uV_pk"] <= r["fundamental_bound_mV_peak"] * 1e3


def test_spectrum_against_time_domain(psrr, stored):
    """Integrate the triangle ripple current into C in time: its p-p is eq. 13 and its DFT matches the formula."""
    f, c = 1.1e6, psrr.C_3V8_F
    d = psrr.VOUT / psrr.VIN
    dil = psrr.VOUT * (psrr.VIN - psrr.VOUT) / (psrr.VIN * psrr.L_H * f)
    pts, period = 4000, 1 / f
    cur = []
    for k in range(pts):
        x = k / pts
        cur.append(-dil / 2 + dil * x / d if x < d else dil / 2 - dil * (x - d) / (1 - d))
    mean = sum(cur) / pts
    v, acc = [], 0.0
    for i in cur:
        acc += (i - mean) * period / pts / c
        v.append(acc)
    vm = sum(v) / pts
    v = [x - vm for x in v]
    assert max(v) - min(v) == pytest.approx(dil / (8 * f * c), rel=0.01)
    for n in (1, 2, 3, 4):
        re = sum(x * math.cos(2 * math.pi * n * k / pts) for k, x in enumerate(v)) * 2 / pts
        im = sum(x * math.sin(2 * math.pi * n * k / pts) for k, x in enumerate(v)) * 2 / pts
        want = stored["ripple_3v8"]["typ"]["harmonics"][str(n)]["V_ideal_C_uV_pk"] * 1e-6
        assert math.hypot(re, im) == pytest.approx(want, rel=0.02, abs=2e-8)


def test_aliases_after_decimation(stored):
    assert stored["ripple_3v8"]["typ"]["alias_MHz_after_decimation"] == pytest.approx(0.9)
    assert stored["ripple_3v8"]["min"]["in_decimated_band"] is True
    assert stored["ripple_3v8"]["typ"]["harmonics"]["2"]["alias_MHz_after_decimation"] == pytest.approx(0.2)


def test_noise_numbers_and_verdict(stored):
    a = stored["ad9238"]
    assert a["noise_uVrms"] == pytest.approx(0.27 * 2 / 4096 * 1e6)
    assert a["spur_limit_dBFS"] == pytest.approx(-86.5)
    assert a["ac_psrr_given"] is False
    rt, lp = stored["ldo"]["RT9013-30"], stored["ldo"]["LP5907-3.0"]
    assert rt["noise_vs_adc_dB_no_rejection"] == pytest.approx(-12.86, abs=0.01)
    assert not rt["noise_pass_no_rejection"] and lp["noise_pass_no_rejection"]
    assert "unresolved" in stored["verdict"]["noise"]


def test_spur_cases(stored):
    rt = stored["ldo"]["RT9013-30"]["spur_fundamental"]
    assert all(rt["curve"][k]["pass"] for k in ("min", "typ", "max"))
    assert not rt["none"]["typ"]["pass"]
    assert all(s["pass"] for s in stored["ldo"]["LP5907-3.0"]["spur_fundamental"]["curve"].values())
    for ldo in stored["ldo"].values():
        assert all(s["pass"] for s in ldo["spur_harmonics_typ"].values())


def test_bringup_handoff(stored):
    text = stored["bringup_measurement"]
    assert "lay-03" in text and "LP5907" in text and "ADI" in text and "terminated" in text
