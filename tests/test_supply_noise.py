"""35_supply_noise: the tests every analysis owes (stubs from tools/new_analysis.py: fill them and remove the skips).

1. The netlist dependency: every refdes, value and net the model relies on is read from the netlist export when the analysis builds,
   and this test fails when one is missing or differs from what the model expects.
2. A second method: each headline number is checked against a calculation written in the test (a hand calculation, a datasheet figure
   or a different method), never against the model's stored output or its own equation with its own constants.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "analysis" / "35_supply_noise"
sys.path.insert(0, str(ROOT / "tools"))

# {refdes: {"value": text, "mpn": text}}: what the model depends on (fill in; only the keys given are compared)
EXPECTED = {}
# the nets the model depends on: {net name: [(refdes, pin), ...]} (each pin is on that net)
EXPECTED_NETS = {}


def _netlist():
    spec = importlib.util.spec_from_file_location("netlist", ROOT / "analysis" / "31_power" / "netlist.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.read()


@pytest.mark.skip(reason="stub: list the refdes, values and nets the model depends on in EXPECTED and EXPECTED_NETS")
def test_the_model_depends_on_the_netlist_and_fails_when_it_differs():
    nl = _netlist()
    for ref, want in EXPECTED.items():
        assert ref in nl.comps, f"{ref} is not in the netlist export"
        for key, val in want.items():
            assert nl.comps[ref][key] == val, f"{ref} {key}: netlist {nl.comps[ref][key]!r}, model expects {val!r}"
    for net, pins in EXPECTED_NETS.items():
        assert net in nl.nets, f"net {net} is not in the netlist export"
        for ref, pin in pins:
            assert (ref, pin) in nl.nets[net], f"{ref} pin {pin} is not on {net}"


SOURCES = FOLDER / "sim" / "sources.json"


def _sources():
    import json
    return json.loads(SOURCES.read_text())


def _ds():
    sys.path.insert(0, str(ROOT / "analysis" / "31_power"))
    import datasheet
    return datasheet


def test_step1_current_ripple_and_duty_by_hand():
    """3V8 typical: dIL = Vout (VIN - Vout) / (VIN L fsw) worked from the committed Vout, the 33 uH and the 1.1 MHz of the sheet."""
    ds = _ds()
    p = _sources()["rails"]["3V8"]["cases"]["typ"]["point"]
    v, vin, l, f = p["vout_v"], 12.0, p["l_uh"] * 1e-6, ds.LMR_FSW["Y"]["typ"]
    assert l == pytest.approx(33e-6)
    assert p["di_pp_a"] == pytest.approx(v * (vin - v) / (vin * l * f), rel=1e-9)
    assert 3.7 < v < 3.9      # the 3V8 rail's typical output (a divider of the netlist), not a typed value of the model


@pytest.mark.parametrize("rail", ["1V0", "3V8", "5V6"])
def test_step1_harmonics_against_a_numerical_fourier_series(rail):
    """The harmonic amplitudes of the asymmetric triangle against a discrete Fourier transform of the sampled waveform."""
    import numpy as np
    p = _sources()["rails"][rail]["cases"]["typ"]["point"]
    d, di, n = p["duty"], p["di_pp_a"], 1 << 16
    t = (np.arange(n) + 0.5) / n
    wave = np.where(t < d, t / d, (1 - t) / (1 - d)) * di          # rises over D, falls over 1 - D; peak to peak di
    spec = np.abs(np.fft.rfft(wave)) * 2 / n
    for k, amp in p["i_harm_a"].items():
        assert amp == pytest.approx(spec[int(k)], rel=1e-3, abs=1e-6), (rail, k)


def test_step1_output_voltage_tone_is_the_series_rc_of_the_capacitor():
    """V1 = I1 |ESR + 1 / (j w C)| with the committed C (derated) and ESR, at the committed frequency: worked in the test."""
    import cmath
    for rail, r in _sources()["rails"].items():
        for case in ("typ", "local_worst"):
            c = r["cases"][case]
            p = c["point"] if case == "typ" else c["worst_v1"]
            z = abs(c["esr_ohm"] + 1 / (1j * 2 * cmath.pi * p["f_hz"] * p["c_uf"] * 1e-6))
            assert p["v1_v"] == pytest.approx(p["i_harm_a"]["1"] * z, rel=1e-9), (rail, case)


def test_step1_foldback_of_the_1v0_buck_from_the_on_time_limit():
    """Above VIN = Vout / (fsw tON(min)) the frequency is Vout / (VIN tON(min)) and the ripple (VIN - Vout) tON(min) / L."""
    ds = _ds()
    s = _sources()
    fb, ton = s["foldback_1v0"], ds.LMR_TON_MIN
    row = next(r for r in fb["rows"] if abs(r["vin_v"] - 12.6) < 1e-6 and r["fsw_kind"] == "max")
    vout = s["rails"]["1V0"]["cases"]["typ"]["point"]["vout_v"]      # 1.008 V, the typical divider output
    fmax, l = ds.LMR_FSW["Y"]["max"], s["l_nom_uh"] * 1e-6
    # the worst-board Vout of the fold-back table is the case's typical, so the typical value works the same sum
    assert fb["vin_start_v"]["max"] == pytest.approx(vout / (fmax * ton), rel=0.01)
    f_fold = vout / (12.6 * ton)
    assert row["folded"] and row["f_hz"] == pytest.approx(f_fold, rel=0.01) and f_fold < fmax
    assert row["di_pp_a"] == pytest.approx((12.6 - vout) * ton / l, rel=0.01)         # constant on-time: (VIN - Vout) tON / L
    assert fb["tmin_for_fold_to_fmin_ns"] * 1e-9 == pytest.approx(vout / (12.6 * ds.LMR_FSW["Y"]["min"]), rel=0.01)
    # the 3V8 and 5V6 bucks never fold inside the input range
    assert all(v > 12.6 for r in ("3V8", "5V6") for v in s["foldback_all"][r].values())


def test_step1_input_ripple_charge_balance_by_hand():
    """12 V input: the sawtooth of a buck's input capacitor, Iout D (1 - D) / (C fsw), at the committed corner."""
    s = _sources()["input_12v"]["cases"]["typ"]["tones"]["U19"]
    d = s["vout_v"] / s["vin_v"]
    assert s["pp_v"] == pytest.approx(s["iout_a"] * d * (1 - d) / (s["c_uf"] * 1e-6 * s["f_hz"]), rel=1e-9)
    assert s["i1_a"] == pytest.approx(2 * s["iout_a"] * abs(__import__("math").sin(__import__("math").pi * d)) / __import__("math").pi, rel=1e-9)


@pytest.mark.skip(reason="stub: a model input never comes from a stored output of the model itself")
def test_no_input_is_typed_into_the_model():
    # search the model sources for the literals of the ambient, part values and constants that are read from the targets,
    # the netlist or the datasheet table (see tests/test_power_constants.py)
    assert FOLDER.is_dir()
