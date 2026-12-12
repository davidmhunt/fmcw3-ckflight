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


# ---- step 2: the paths -------------------------------------------------------------------------------------------------------
PATHS_JSON = FOLDER / "sim" / "paths.json"


@pytest.fixture(scope="module")
def paths_mod():
    for p in (ROOT / "analysis" / "31_power", ROOT / "analysis" / "20_adc_2rx_apply", FOLDER):
        sys.path.insert(0, str(p))
    import paths
    return paths


@pytest.fixture(scope="module")
def result():
    import json
    return json.loads(PATHS_JSON.read_text())


def test_step2_paths_depend_on_the_netlist(paths_mod):
    """Each regulator, series part and tap the paths use is in the netlist export as the model expects; FB4's value and MPN differ."""
    nl = _netlist()
    assert paths_mod.check_expected() == []
    expect = {"U20": "LP5907MFX-3.0/NOPB", "U39": "LP5907MFX-3.0/NOPB", "U21": "TPS7A4901DGNR", "U22": "LD39200DPUR",
              "U24": "LD39200DPUR", "U25": "LD39200PU33R"}
    for ref, mpn in expect.items():
        assert nl.comps[ref]["mpn"] == mpn
    for ref in ("FB1", "FB2", "FB3", "FB5", "FB6", "FB7", "FB8", "FB13"):
        assert nl.comps[ref]["mpn"] == "BLM18PG181SN1D", ref
    # the netlist's value field of FB4 says PG181; its MPN field (the part ordered) says KG221: the model follows the MPN
    assert nl.comps["FB4"]["value"] == "BLM18PG181SN1D" and nl.comps["FB4"]["mpn"] == "BLM18KG221SN1D"
    assert (nl.comps["L2"]["value"], nl.comps["L4"]["value"]) == ("0.6n", "0.6n")
    for net, refs in {"Net-(U6-VDD)": {"U6", "Y2"}, "/fpga/adc/3V0": {"U8"}, "/3V3A": {"U1", "U45"}, "Net-(U10-VCC)": {"U10"},
                      "/10V": {"U7"}, "/mixer/5VF": {"U29"}, "Net-(U14-VCC2)": {"U14"}}.items():
        assert refs <= {r for r, _ in nl.nets[net]}, net


def _bias_change(volts):
    """DC-bias change of the 10 uF 0805 from the vendor curve file, interpolated here (not by the model's function)."""
    import csv
    rows = [(float(r["dc_volts"]), float(r["delta_c_percent"]) / 100) for r in csv.DictReader(open(ROOT / "analysis/31_power/dcbias_cl21a106.csv"))]
    xs, ys = zip(*rows)
    import numpy as np
    return float(np.interp(volts, xs, ys))


@pytest.mark.parametrize("path, tap, psrr_db", [("3V3A", "/3V3A", -41.0), ("ADC3V0", "/fpga/adc/3V0", -35.6)])
def test_step2_one_path_attenuation_by_hand(result, path, tap, psrr_db):
    """The typical tone at the switching frequency: the transfer impedance at the tap is the 3V8 bank's |ESR + j w ESL + 1 / (j w C)| times
    the regulator's rejection at 1.1 MHz (LD39200 Fig. 17 reads -41 dB at 1 MHz and holds; LP5907 Fig. 5-20 reads -35.6 dB at 1.1 MHz)."""
    import cmath
    import math
    p = result["paths"][path]
    row = next(r for r in p["taps"][tap]["cases"]["typ"]["tones"] if r["n"] == 1)
    f = row["f_hz"]
    assert f == pytest.approx(1.1e6)
    bank = p["lumps"]["/3V8"][0]
    n = len(bank["refs"])
    assert n == 8                                            # eight 10 uF parts on /3V8 in the netlist
    c = n * 10e-6 * (1 + _bias_change(3.809))                # typical: the one curve part, at the typical 3V8 voltage
    esr = math.sqrt(0.003 * 0.010) / n                       # typical ESR: the middle of the 3 to 10 mohm band, in parallel
    esl = 1.5 * result["esl_h"]["lo"] / n                    # typical ESL: the middle of the two ends
    z = abs(esr + 1j * 2 * cmath.pi * f * esl + 1 / (1j * 2 * cmath.pi * f * c))
    assert row["z_ohm"] == pytest.approx(z * 10 ** (psrr_db / 20), rel=0.01)
    assert row["level_v"] == pytest.approx(row["i_a"] * row["z_ohm"], rel=1e-9)


def test_step2_bead_and_capacitor_resonance_frequency_by_hand(paths_mod, result):
    """FB1 into the 1.2 uF behind it: the model's low-frequency inductance is the three inductors of the vendor file in series
    (the parallel resistors short them), so f0 = 1 / (2 pi sqrt(L C)); the gain peak found on the grid is within one grid step."""
    import math
    import numpy as np
    parts, _ports = paths_mod.read_subckt("murata/blm18pg181sn1d.mod")
    l_low = sum(v for k, name, a, b, v in parts if k == "L")
    nl = _netlist()
    c = sum(paths_mod.B.netlist.farads(nl.comps[r]["value"]) for r in ("C1", "C12", "C17"))      # the three capacitors of Net-(U6-VDD)
    f0 = 1 / (2 * math.pi * math.sqrt(l_low * c))
    topo = paths_mod.topology("3V3D")
    nom = dict(paths_mod.nominal_corner(topo))
    grid = np.logspace(4.5, 6.5, 4001)
    V, _ = paths_mod.solve(topo, [nom], grid)
    r = np.abs(V["net_u6_vdd"][0] / V["3v3d"][0])
    f_peak = grid[int(np.argmax(r))]
    assert f_peak == pytest.approx(f0, rel=0.04)
    # Q from the series resistance at f0: the DC resistance R4 and each R || L pair's series equivalent R X^2 / (R^2 + X^2), plus the ESR
    w = 2 * math.pi * f0
    r_ser = sum(v for k, name, a, b, v in parts if name == "R4")
    for k, name, a, b, v in parts:
        if k == "R" and name != "R4":
            x = w * next(vv for kk, nn, aa, bb, vv in parts if kk == "L" and nn == "L" + name[1:])
            r_ser += v * x * x / (v * v + x * x)
    r_ser += nom["esr"] / 3                                  # three capacitor parts in parallel
    q = math.sqrt(l_low / c) / r_ser
    assert 20 * math.log10(r.max()) == pytest.approx(20 * math.log10(q), abs=2.5)


def test_step2_fb4_resonance_is_answered_with_the_kg221_model(result):
    r = next(x for x in result["paths"]["5V"]["resonance"] if x["bead"] == "FB4")
    assert r["mpn"] == "BLM18KG221SN1D" and r["model"].endswith("blm18kg221sn1d.mod")
    assert r["resonates"] is True and r["peak_gain_db"] > 6
    assert r["band_peak_db"] <= r["peak_gain_db"]


def test_step2_netlist_and_asc_describe_the_same_circuit(paths_mod):
    for key in paths_mod.PATHS:
        cir = (FOLDER / "sim" / f"paths_{key}.cir").read_text()
        asc = (FOLDER / "sim" / f"paths_{key}.asc").read_text()
        a, da = paths_mod.parse_cir(cir)
        b, db = paths_mod.parse_asc(asc)
        assert a.keys() == b.keys(), key
        for name in a:
            ka, na, va = a[name]
            kb, nb, vb = b[name]
            assert (ka, na) == (kb, nb), (key, name)
            if ka in "VI":
                assert va == vb
            else:
                assert va.split()[1:] == vb.split()[1:] and float(va.split()[0]) == pytest.approx(float(vb.split()[0]), rel=1e-5), (key, name)
        assert da == db, key
        topo = paths_mod.topology(key)
        assert cir == paths_mod.netlist_text(topo, paths_mod.nominal_corner(topo), f"{key} typical corner"), key


def test_step2_ltspice_agrees_with_the_nodal_solution(paths_mod, result):
    """LTspice (paths_sim.py) against the numpy nodal solution at every frequency of its sweep, every tap, the typical and the worst
    corners: within 0.6 % (0.05 dB) above a floor of 1 nV; and the LTspice runs are of the netlists the model writes now."""
    import json
    import numpy as np
    sim = json.loads((FOLDER / "sim" / "paths_sim.json").read_text())
    cases = json.loads((FOLDER / "sim" / "paths_cases.json").read_text())
    assert sim["cases"].keys() == cases.keys() == result["sim_cases"].keys()
    worst = 0.0
    for name, sc in result["sim_cases"].items():
        s = sim["cases"][name]
        assert s["sha"] == paths_mod.sha(cases[name]) and not s["log_warn"]
        topo = paths_mod.topology(sc["path"])
        f = np.array(s["f_hz"])
        V, _ = paths_mod.solve(topo, [sc["corner"]], f)
        for node, w in s["nodes"].items():
            node = node[2:-1]
            if node not in V:
                continue
            h = np.array(w["re"]) + 1j * np.array(w["im"])
            v = V[node][0]
            # LTspice's linear solve has a floor near 1e-9 V (gmin, 1e-12 S): compare to 0.6 % (0.05 dB) of the value plus that floor
            worst = max(worst, float(np.max(np.abs(h - v) / (1e-9 + 6e-3 * np.abs(v)))))
    assert worst < 1.0, worst           # every point within 1 nV + 0.6 % of the nodal solution


def test_step2_ideal_regulator_output_is_the_bound(paths_mod):
    """An output resistance in the regulator can only lower the ripple that reaches a tap behind a bead (the model uses none)."""
    import numpy as np
    for key in ("3V0", "5V", "3V3D"):
        topo = paths_mod.topology(key)
        nom = paths_mod.nominal_corner(topo)
        f = np.array([1.1e6, 2.2e6, 3.3e6])
        base, _ = paths_mod.solve(topo, [nom], f)
        for z in (0.01, 0.1, 1.0):
            damped, _ = paths_mod.solve(topo, [dict(nom, zout=z)], f)
            for tn in topo["taps"]:
                if tn != topo["start"]:
                    n = paths_mod.node_of(tn)
                    assert np.all(np.abs(damped[n]) <= np.abs(base[n]) * (1 + 1e-9)), (key, tn, z)


def test_step2_tied_bead_scale_is_the_worst_of_independent_scales(paths_mod, result):
    """The beads of the 3V0 path take one scale per corner in the model; 300 random independent scales in the same range never give a
    larger level at the gain blocks than the tied search (at the worst corner of the other flags)."""
    import numpy as np
    topo = paths_mod.topology("3V0")
    tap = "Net-(U9-VCC)"
    worst = result["paths"]["3V0"]["taps"][tap]["cases"]["ambient"]
    src = paths_mod.load_sources()
    freqs = np.array(sorted(set(sum((paths_mod.tone_freqs(src, topo, c) for c in paths_mod.CASES), []))))
    orig = paths_mod.bead_elements
    paths_mod.bead_elements = lambda ref, a, b, scale: orig(ref, a, b, scale[ref] if isinstance(scale, dict) else scale)
    try:
        rng = np.random.default_rng(5)
        corners = [dict(worst["corner"], bead={r: float(rng.uniform(0.75, 1.25)) for r in ("FB3", "FB5", "FB6", "FB7", "FB8")})
                   for _ in range(300)]
        V, _ = paths_mod.solve(topo, corners, freqs)
        lv, _ = paths_mod.levels(src, topo, "ambient", V[paths_mod.node_of(tap)], freqs)
    finally:
        paths_mod.bead_elements = orig
    assert lv.max() <= worst["level_v"] * 1.001


def test_step2_typical_is_below_every_worst_case_and_every_tap_has_all_four_cases(result):
    for key, p in result["paths"].items():
        for tn, tap in p["taps"].items():
            v = [tap["cases"][c]["level_v"] for c in ("typ", "ambient", "local_typ", "local_worst")]
            assert 0 < v[0] <= min(v[1:]) * (1 + 1e-9), (key, tn, v)         # the three worst cases need not be ordered: their tones differ
            assert len(tap["tf_typ_db"]) == len(tap["tf_worst_db"]) == 101


# ---- step 3: the effects ----------------------------------------------------------------------------------------------------
EFFECTS_JSON = FOLDER / "sim" / "effects.json"


@pytest.fixture(scope="module")
def eff_mod():
    for p in (ROOT / "analysis" / "34_if_adc", ROOT / "analysis" / "31_power", FOLDER):
        sys.path.insert(0, str(p))
    import effects
    return effects


@pytest.fixture(scope="module")
def effects():
    import json
    return json.loads(EFFECTS_JSON.read_text())


def test_step3_effects_depend_on_the_netlist():
    """The tune-line amplifier gain (R5, R6 to ground), the pull-ups of the IF legs, the IF amplifier's resistors and the clock rail's regulator."""
    nl = _netlist()
    assert (nl.comps["R5"]["value"], nl.comps["R6"]["value"], nl.comps["R7"]["value"]) == ("4.7k", "4.7k", "0")
    assert nl.byref["R5"]["2"] == "GND" and nl.byref["R5"]["1"] == nl.byref["U7"]["3"]          # U7 pin 3 (the - input) on R5 / R6
    assert nl.byref["U7"]["5"] == "/10V" and nl.byref["R6"]["1"] == nl.byref["U7"]["4"]
    assert nl.byref["U7"]["1"] == "Net-(U1-CP)"                                                  # the + input is the charge-pump node
    for ref in ("R51", "R52", "R53", "R54"):
        assert nl.comps[ref]["value"] == "49.9" and "/mixer/5VF" in nl.byref[ref].values(), ref
    assert (nl.comps["R30"]["value"], nl.comps["R28"]["value"]) == ("10k", "1k")
    assert nl.comps["U25"]["mpn"] == "LD39200PU33R"
    assert ("U45", "4") in nl.nets["/3V3A"] or any(r == "U45" for r, _ in nl.nets["/3V3A"])


def test_step3_fm_sideband_by_hand(eff_mod):
    """beta = K v / fm and the sideband 20 log10(beta / 2): 12 MHz/V, 1 uV at 1 MHz gives beta = 12e-6 and -104.4 dBc (hand)."""
    beta = 12e6 * 1e-6 / 1e6
    assert beta == pytest.approx(1.2e-5)
    assert eff_mod.sideband_dbc(beta) == pytest.approx(20 * __import__("math").log10(beta / 2), abs=1e-6)
    assert eff_mod.sideband_dbc(beta) == pytest.approx(-104.437, abs=1e-3)
    # large index: the exact ratio J1 / J0 (beta = 1: 0.4401 / 0.7652 = 0.5752 -> -4.80 dB)
    assert eff_mod.sideband_dbc(1.0) == pytest.approx(20 * __import__("math").log10(0.44005 / 0.76520), abs=2e-3)


def test_step3_leakage_beat_sideband_against_a_numerical_mixer(eff_mod):
    """Second method: the mixer product of the delayed leakage and the LO, both frequency modulated by the supply ripple, built in time
    and demodulated at the beat +- fm, against the closed form 2 beta sin(pi fm tau)."""
    import numpy as np
    fs, n = 200e6, 200000
    t = np.arange(n) / fs                        # 1 ms: whole cycles of every tone below
    fb, fm, tau, beta = 100e3, 1.1e6, 1e-9, 0.2
    phi = lambda x: beta * np.sin(2 * np.pi * fm * x)
    z = np.exp(1j * (2 * np.pi * fb * t + phi(t) - phi(t - tau)))          # the beat of the leakage with the LO (the LO is undelayed)
    car = abs(np.mean(z * np.exp(-2j * np.pi * fb * t)))
    sb = abs(np.mean(z * np.exp(-2j * np.pi * (fb + fm) * t)))
    assert 20 * np.log10(sb / car) == pytest.approx(eff_mod.beat_sideband_db(beta, fm, tau), abs=0.05)
    # and the small-index form, by hand: 20 log10(beta |sin(pi fm tau)|)
    assert eff_mod.beat_sideband_db(1e-3, fm, tau) == pytest.approx(20 * np.log10(1e-3 * np.sin(np.pi * fm * tau)), abs=1e-3)


def test_step3_tune_line_one_tone_by_hand(eff_mod, effects, result):
    """Worst-case tune-line tone: the 10 V rail ripple of step 2 through the TLV172 (PSRR from Fig. 6 p11 less the 20 dB of its minimum, gain 2)
    and the tuning gain, worked here from the sheet figures (PSRR at 1.25 MHz by the -20 dB/dec slope past the 18 dB at 1 MHz)."""
    import math
    row = max(effects["effects"]["tune"]["cases"]["ambient"]["rows"], key=lambda r: r["spur_dbfs"])
    f, v = row["f_hz"], row["v_ripple_v"]
    psrr = 18.0 - 20 * math.log10(f / 1e6) - 20.0 if f > 1e6 else None
    if psrr is None:                                 # below 1 MHz read the straight line between the 100 kHz (40 dB) and 1 MHz (18 dB) readings
        psrr = 40.0 + (18.0 - 40.0) * (math.log10(f) - 5) - 20.0
    dev_v = v * 10 ** (-psrr / 20) * 2.0
    assert row["v_deviation_source_v"] == pytest.approx(dev_v, rel=1e-6)
    kv = max(__import__("numpy").interp([2.2, 3.0, 4.0, 5.0, 5.2], [0, 1, 2, 3, 4, 5, 6], [455, 215, 140, 120, 108, 98, 90])) * 1e6 * 1.10
    assert effects["inputs"]["kv_worst_hz_per_v"] == pytest.approx(kv, rel=0.02)
    beta = effects["inputs"]["kv_worst_hz_per_v"] * dev_v / f
    assert row["beta"] == pytest.approx(beta, rel=1e-6)
    # the tone is the 12 V input ripple through the regulator: it is the largest of the /10V tones of step 2
    top = max(r["level_v"] for c in ("typ", "ambient") for r in result["paths"]["10V"]["taps"]["/10V"]["cases"][c]["tones"])
    assert v == pytest.approx(top, rel=1e-6)


def test_step3_adc_and_ifamp_levels_by_hand(eff_mod, effects):
    """ADC: no rejection credited, dBFS = 20 log10(v / 1 V peak). IF amplifier: the ripple through the PSRR match of the sheet's curve (at the
    worst case lowered to 79 dB at low frequency) and the noise gain 11 of R30 / R28."""
    import math
    for c in ("typ", "ambient"):
        r = effects["effects"]["adc"]["cases"][c]["worst"]
        assert r["level_dbfs"] == pytest.approx(20 * math.log10(r["v_ripple_v"] / 1.0), abs=1e-9)
    r = effects["effects"]["ifamp"]["cases"]["ambient"]["rows"][0]
    f = r["f_hz"]
    curve = {1e5: 78.0, 1e6: 58.0}                                     # LT6232 p13, positive supply
    psrr = curve[1e5] + (curve[1e6] - curve[1e5]) * (math.log10(f) - 5)  # straight between the two readings (f between 100 kHz and 1 MHz)
    if 1e5 < f < 1e6:
        assert r["psrr_match_db"] == pytest.approx(psrr - 31.0, abs=0.05)
    v_out = r["v_ripple_v"] * 10 ** (-r["psrr_match_db"] / 20) * 11.0
    assert r["v_pins_v"] == pytest.approx(v_out, rel=1e-9)
    assert r["level_dbfs"] == pytest.approx(20 * math.log10(v_out), abs=1e-6)


def test_step3_mixer_pull_up_path_against_a_direct_nodal_solve(eff_mod, effects):
    """Second method: inject the ripple's current v / R_pull at the IF node of the ana-04 model and solve its system directly; the voltage at the
    ADC pins (both legs driven together, differential) must equal the no-credit bound of the table, the headline being 2 x 1 % of it."""
    import numpy as np
    M = eff_mod.M
    nl = M.netlist()
    vals = M.values("a", None, 25.0, nl)
    r = effects["effects"]["mixer"]["cases"]["typ"]["worst"]
    f = r["f_hz"]
    Y, idx, I = M.system(vals, f, "a")
    I = np.zeros_like(I)
    I[:, idx["m"]] = r["v_ripple_v"] / vals[M.CH["a"]["p"]["pull"]]
    x = np.linalg.solve(Y, I[..., None])[..., 0]
    assert abs(2 * x[0, idx["pin"]]) == pytest.approx(r["v_pins_bound_v"], rel=1e-6)
    assert r["v_pins_v"] == pytest.approx(0.02 * r["v_pins_bound_v"], rel=1e-9)


def test_step3_worst_is_never_below_typical_and_limits_stay_open(effects):
    for name, e in effects["effects"].items():
        key = {"clock": "v_ripple_v", "vco": "spur_dbfs", "tune": "spur_dbfs"}.get(name, "level_dbfs")
        v = [e["cases"][c]["worst"][key] for c in ("typ", "ambient", "local_worst")]
        assert v[0] <= min(v[1:]) + 1e-9, (name, v)
    for k in ("spur_limit_dbm", "vco_supply_ripple_max_uv", "adc_headroom_db"):
        assert effects["limits"][k]["status"] == "open"            # the analysis chooses none: it reports levels and asks (limits.yaml)


@pytest.mark.skip(reason="stub: a model input never comes from a stored output of the model itself")
def test_no_input_is_typed_into_the_model():
    # search the model sources for the literals of the ambient, part values and constants that are read from the targets,
    # the netlist or the datasheet table (see tests/test_power_constants.py)
    assert FOLDER.is_dir()
