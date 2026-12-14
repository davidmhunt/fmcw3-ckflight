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

# {refdes: {"value": text, "mpn": text}}: what the model depends on (only the keys given are compared)
EXPECTED = {
    "U7": {"mpn": "TLV172IDCKT"}, "R5": {"value": "4.7k"}, "R6": {"value": "4.7k"}, "R7": {"value": "0"}, "C29": {"value": "DNP"},
    "R28": {"value": "1k"}, "R30": {"value": "10k"}, "U45": {"mpn": "LT6232CGN#PBF"},
    **{r: {"value": "49.9"} for r in ("R51", "R52", "R53", "R54")},
    "U21": {"mpn": "TPS7A4901DGNR"}, "U22": {"mpn": "LD39200DPUR"}, "U24": {"mpn": "LD39200DPUR"}, "U25": {"mpn": "LD39200PU33R"},
    "U20": {"mpn": "LP5907MFX-3.0/NOPB"}, "U39": {"mpn": "LP5907MFX-3.0/NOPB"}, "U8": {"value": "LTC2292"},
    "FB4": {"mpn": "BLM18KG221SN1D"}, "FB13": {"mpn": "BLM18PG181SN1D"},
}
# the nets the model depends on: {net name: [(refdes, pin), ...]} (each pin is on that net)
EXPECTED_NETS = {
    "/10V": [("U7", "5")],                                  # the tune-line amplifier's positive supply
    "Net-(U10-VTUNE)": [("R7", "1"), ("U10", "22")],        # the VCO's tune pin: R7 (0 ohm) from U7's output
    "Net-(R6-Pad1)": [("R7", "2"), ("U7", "4"), ("R6", "1")],   # U7's output (pin 4) and the feedback resistor R6
    "Net-(U1-CP)": [("U7", "1")],                           # the charge-pump node on U7's + input
    "/mixer/5VF": [("R51", "2")],                           # a pull-up's supply end (the other three are checked on the net by the step 3 test)
}


def _netlist():
    spec = importlib.util.spec_from_file_location("netlist", ROOT / "analysis" / "31_power" / "netlist.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.read()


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


def test_there_is_no_filter_after_u7_and_the_model_relies_on_it():
    """The effects model takes U7's output as the tune pin's voltage with nothing between them: U7's output (pin 4) reaches U10's tune pin (pin 22)
    through R7 (0 ohm) alone, and C29, the only part that could make a filter on that pin, is not fitted. A fitted C29 or a non-zero R7 makes the
    model (effects.py, `tune`) overestimate the ripple at the tune pin, and this test fails first."""
    nl = _netlist()
    assert nl.comps["R7"]["value"] == "0" and nl.comps["C29"]["value"] == "DNP"
    out, tune = nl.byref["U7"]["4"], nl.byref["U10"]["22"]
    assert nl.byref["R7"]["2"] == out and nl.byref["R7"]["1"] == tune
    # nothing else is on either of the two nets but R6 (the feedback) and C29 (not fitted) on the tune side: no other filter part
    assert {r for r, _ in nl.nets[out]} == {"U7", "R6", "R7"}
    assert {r for r, _ in nl.nets[tune]} == {"R7", "U10", "C29"}
    # a part marked DNP is not in the bill: the export value says so, and the model's gain uses R5 and R6 only
    assert [r for r, c in nl.comps.items() if c["value"] == "DNP" and any(rr == r for rr, _ in nl.nets[tune])] == ["C29"]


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


# The vendor files of the path and load-step models (gitignored, fetched by tools/fetch_sources.py): the 10 nF capacitor's S-parameters and the two
# bead models. Without them (a clean clone) the tests that solve the networks skip with this message; with them they never skip.
VENDOR_FILES = ("murata/grm1555c1h103je01d.s2p", "murata/blm18pg181sn1d.mod", "murata/blm18kg221sn1d.mod")


def _require_vendor_files():
    missing = [p for p in VENDOR_FILES if not (ROOT / "datasheets" / "files" / p).exists()]
    if missing:
        pytest.skip(f"vendor model files missing under datasheets/files/ ({', '.join(missing)}): run ./run tools/fetch_sources.py")


@pytest.fixture(scope="module")
def paths_mod():
    _require_vendor_files()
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
    """Each committed .asc is a wired drawing (tools/asc_draw.py, ana-05 audit) whose read-back is the committed netlist's circuit,
    element by element, node by node and value by value; the EREG symbol is committed beside it."""
    import sys
    sys.path.insert(0, str(FOLDER.parents[1] / "tools"))
    import asc_draw as AD
    syms = {paths_mod.E2_SYMBOL: (FOLDER / "sim" / f"{paths_mod.E2_SYMBOL}.asy").read_text()}
    assert syms[paths_mod.E2_SYMBOL] == paths_mod.E2_ASY
    for key in paths_mod.PATHS:
        cir = (FOLDER / "sim" / f"paths_{key}.cir").read_text()
        asc = (FOLDER / "sim" / f"paths_{key}.asc").read_text()
        assert AD.check_files(asc, cir, syms) == [], key
        assert asc.count("WIRE") > 0 or len(AD.parse_netlist(cir)[0]) <= 6, key      # drawn with wires (a two-part path has none to draw)
        topo = paths_mod.topology(key)
        assert cir == paths_mod.netlist_text(topo, paths_mod.nominal_corner(topo), f"{key} typical corner"), key
        assert asc == paths_mod.asc_text(topo, paths_mod.nominal_corner(topo), f"{key} typical corner"), key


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


def _corner_rows():
    """The corners table of the deck (review.yaml `corners`): {parameter: row}."""
    import yaml
    return {r["parameter"]: r for r in yaml.safe_load((FOLDER / "review.yaml").read_text())["corners"]}


def test_step3_tune_line_one_tone_by_hand(eff_mod, effects, result):
    """The tune-line chain at its worst tone, typical and worst, reproduced by hand from the rows of the corners table (review.yaml):
    the converter's input-current fundamental i1 = 2 Iout sin(pi D) / pi into EVERY capacitor the netlist puts on /power/12V (each derated,
    at its ESR and ESL, at the corner's tolerance state), U21's rejection of Fig. 18 p9 at that frequency (+3 dB reading error at worst),
    U7's rejection of Fig. 6 p11 at the same frequency (less the 4 dB reading error and the assumed 3 dB gain-bandwidth spread at worst),
    gain 2, the tuning gain (the typical value at the centre of the band, the band's largest + 10 % at worst); one frequency throughout."""
    import cmath
    import json
    import math
    import numpy as np
    rows = _corner_rows()
    # every factor that separates typical from worst on this path is a row, with the facts its range quotes
    for name, facts in (("12 V node capacitors", ("n_bank12", "bank12")), ("Regulators", ("u21_unc", "tune_u21_w")),
                        ("U7 supply rejection (TLV172)", ("u7_read", "u7_gbw", "u7_shift")), ("Sensitivities", ("kv_typ", "kv_w")),
                        ("U45 supply rejection (LT6232)", ("lt_read", "lt_gbw"))):
        assert name in rows, name
        assert all("{%s}" % f in rows[name]["range"] for f in facts), (name, facts)
    assert "ASSUMED" in rows["U7 supply rejection (TLV172)"]["range"]
    inp = effects["inputs"]
    assert (inp["u21_read_err_db"], inp["u7_read_err_db"], inp["u7_gbw_spread_db"]) == (3.0, 4.0, 3.0)      # what the rows state
    paths = result["paths"]["10V"]
    bank = paths["lumps"]["/power/12V"]
    nl = _netlist()
    assert sorted(r for x in bank for r in x["refs"]) == sorted(r for r, p in nl.nets["/power/12V"] if r[0] == "C" and r in
                                                                 {"C60", "C61", "C62", "C70", "C71", "C89"})       # every capacitor, from the netlist
    assert inp["bank_12v_refs"] == ["C60", "C61", "C62", "C70", "C71", "C89"]
    curve = result["regulators"]["TPS7A49"]              # the committed table of U21's Fig. 18 readings
    assert curve["unc_db"] == inp["u21_read_err_db"]
    for case, shift_u7, kv_state in (("typ", 0.0, "typ"), ("ambient", inp["u7_read_err_db"] + inp["u7_gbw_spread_db"], "worst")):
        row = max(effects["effects"]["tune"]["cases"][case]["rows"], key=lambda r: r["spur_dbfs"])
        f = row["f_hz"]
        corner = paths["taps"]["/10V"]["cases"][row["corner_of_case"]]["corner"]
        q = {"min": 0.0, "typ": 0.5, "max": 1.0}[corner["cap"]["/power/12V"]]
        y = 0j
        w = 2 * math.pi * f
        for x in bank:                                   # the lumps: n identical parts in parallel, each ESR + j w ESL + 1 / (j w C)
            n = len(x["refs"])
            st = x["c_f"]
            c1 = st["min"] + (st["typ"] - st["min"]) * q / 0.5 if q <= 0.5 else st["typ"] + (st["max"] - st["typ"]) * (q - 0.5) / 0.5
            y += 1 / (corner["esr"] / n + 1j * w * corner["esl"] / n + 1 / (1j * w * n * c1))
        z = abs(1 / y)
        assert row["z_node_ohm"] == pytest.approx(z, rel=1e-6)
        assert row["v_node_v"] == pytest.approx(row["i_input_a"] * z, rel=1e-9)
        # U21: the sheet's table interpolated in dB against log f, the reading error added at worst (never above 0 dB)
        xs, ys = zip(*curve["points"])
        g21 = min(0.0, float(np.interp(math.log10(f), np.log10(xs), ys)) + (curve["unc_db"] if corner["psrr"] == "worst" else 0.0))
        assert row["u21_gain_db"] == pytest.approx(g21, abs=1e-6)
        v10 = row["v_node_v"] * 10 ** (g21 / 20)
        assert row["v_ripple_v"] == pytest.approx(v10, rel=1e-6)
        # U7: 18 dB at 1 MHz (Fig. 6), -20 dB per decade above, the worst shift lower
        psrr = 18.0 - 20 * math.log10(f / 1e6) - shift_u7 if f >= 1e6 else 40.0 + (18.0 - 40.0) * (math.log10(f) - 5) - shift_u7
        assert row["tlv_psrr_db"] == pytest.approx(psrr, abs=1e-6)
        dev_v = v10 * 10 ** (-psrr / 20) * 2.0
        assert row["v_deviation_source_v"] == pytest.approx(dev_v, rel=1e-6)
        kv = (108.0 if kv_state == "typ" else float(np.max(np.interp(np.linspace(2.2, 5.2, 50), [0, 1, 2, 3, 4, 5, 6], [455, 215, 140, 120, 108, 98, 90]))) * 1.10) * 1e6
        assert row["deviation_hz"] == pytest.approx(kv * dev_v, rel=1e-6)
        beta = kv * dev_v / f
        assert row["beta"] == pytest.approx(beta, rel=1e-6)
        assert row["sideband_dbc"] == pytest.approx(eff_mod.sideband_dbc(beta), abs=1e-9)
        assert row["sideband_dbc"] == pytest.approx(20 * math.log10(beta / 2), abs=0.01)         # small index
    # the worst tone is the largest over the converters and their frequency range, not one frequency: all three are rows
    fs = {round(r["f_hz"]) for r in effects["effects"]["tune"]["cases"]["ambient"]["rows"]}
    assert fs == {950000, 1100000, 1250000}
    # the local-capacitor-only figure is an upper bound reported beside the model value (never below it), at the same frequency rule
    b = effects["effects"]["tune"]["local_capacitor_bound"]["cases"]
    for case in ("typ", "ambient", "local_worst"):
        assert b[case]["worst"]["spur_dbfs"] >= effects["effects"]["tune"]["cases"][case]["worst"]["spur_dbfs"] + 1.0
    u = effects["uncertainty"]["tune"]
    assert u["rss_db"] == pytest.approx(math.sqrt(3.0 ** 2 + 4.0 ** 2 + (20 * math.log10(1.1)) ** 2), rel=1e-9)
    assert u["total_db"] == pytest.approx(u["rss_db"] + u["capacitor_bound_db"], rel=1e-9)
    assert u["capacitor_bound_db"] == pytest.approx(b["ambient"]["worst"]["spur_antenna_dbm"] -
                                                    effects["effects"]["tune"]["cases"]["ambient"]["worst"]["spur_antenna_dbm"], rel=1e-9)


def test_step3_the_12v_node_is_every_capacitor_of_the_netlist(paths_mod, result):
    """The model's 12 V node carries the capacitors the netlist puts on /power/12V (C60, C61, C62, C70, C71, C89): fails when the netlist
    gains, loses or changes one, and the source currents come from ana-01's converters on that node."""
    nl = _netlist()
    on_node = {r: nl.comps[r]["value"] for r, p in nl.nets["/power/12V"] if r[0] == "C" and [n for k, n in nl.byref[r].items() if k != p] == ["GND"]}
    assert on_node == {"C60": "10u", "C61": "10u", "C62": "10u", "C70": "10u", "C71": "10u", "C89": "1u"}
    topo = paths_mod.topology("10V")
    lumped = sorted(r for _n, refs, _m, _s in paths_mod.lumps(topo["rail_net"], topo) for r in refs)
    assert lumped == sorted(on_node) and topo["rail_net"] == "/power/12V"
    assert paths_mod.check_expected() == []
    for ref in ("U17", "U18", "U19", "U21"):
        assert "/power/12V" in nl.byref[ref].values(), ref
    # the injected current of each converter is the pulse train's fundamental at each frequency of its range
    import json as _j
    src = _j.loads((SIM / "sources.json").read_text())["input_12v"]["cases"]["ambient"]["currents"]
    assert set(src) == {"U17", "U18", "U19"}
    for ref, rows in src.items():
        assert [r["kind"] for r in rows] == ["min", "typ", "max"]
        for r in rows:
            assert r["i1_a"] == pytest.approx(2 * r["iout_a"] * abs(__import__("math").sin(__import__("math").pi * r["duty"])) / __import__("math").pi, rel=1e-9)


def test_step3_adc_and_ifamp_levels_by_hand(eff_mod, effects):
    """ADC: no rejection credited, dBFS = 20 log10(v / 1 V peak). IF amplifier: the ripple through the PSRR match of the sheet's curve (at the
    worst case lowered by the reading error and the gain-bandwidth spread) and the noise gain 11 of R30 / R28."""
    import math
    for c in ("typ", "ambient"):
        r = effects["effects"]["adc"]["cases"][c]["worst"]
        assert r["level_dbfs"] == pytest.approx(20 * math.log10(r["v_ripple_v"] / 1.0), abs=1e-9)
    r = effects["effects"]["ifamp"]["cases"]["ambient"]["rows"][0]
    f = r["f_hz"]
    curve = {1e5: 78.0, 1e6: 58.0}                                     # LT6232 p13, positive supply
    psrr = curve[1e5] + (curve[1e6] - curve[1e5]) * (math.log10(f) - 5)  # straight between the two readings (f between 100 kHz and 1 MHz)
    if 1e5 < f < 1e6:
        # worst: the 5 dB reading error of the graph, the gain-bandwidth spread 20 log10(215 / 150) of the sheet's p7 table and the 6 dB
        # (20 log10 2) of two amplifiers whose rejection errors at the frequency are equal and of opposite sign
        assert r["psrr_match_db"] == pytest.approx(psrr - 5.0 - 20 * math.log10(215.0 / 150.0) - 20 * math.log10(2.0), abs=0.05)
        assert effects["inputs"]["lt_worst_shift_db"] == pytest.approx(5.0 + 20 * math.log10(215.0 / 150.0) + 20 * math.log10(2.0), abs=1e-9)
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
        # the level the checks compare (at the antenna port): the worst of a case is never below the typical, and the worst row is the largest of the rows
        key = {"clock": "v_ripple_v", "vco": "spur_antenna_dbm", "tune": "spur_antenna_dbm"}.get(name, "level_antenna_dbm")
        v = [e["cases"][c]["worst"][key] for c in ("typ", "ambient", "local_worst")]
        assert v[0] <= min(v[1:]) + 1e-9, (name, v)
        for c in ("typ", "ambient", "local_worst"):
            assert e["cases"][c]["worst"][key] == max(r[key] for r in e["cases"][c]["rows"]), (name, c)
    for k in ("spur_limit_dbm", "vco_supply_ripple_max_uv", "adc_headroom_db"):
        assert effects["limits"][k]["status"] == "open"            # the analysis chooses none: it reports levels and asks (limits.yaml)


MODEL_FILES = ("sources.py", "paths.py", "effects.py", "loadstep.py", "compare.py", "options.py")


def _code_numbers(path):
    """Every numeric literal of the code of a file (docstrings and comments are not code), with its line."""
    import ast
    tree = ast.parse(path.read_text())
    return [(n.value, n.lineno) for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)]


def _code_strings(path):
    import ast
    tree = ast.parse(path.read_text())
    doc = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
           and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)}
    return [(n.value, n.lineno) for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc]


def test_no_input_is_typed_into_the_model():
    """The goal's literal search: a value the model must read from the netlist, the targets or the limits is not a literal of its code. The part values
    of the netlist export (the pull-ups, the tune-line gain resistors, the IF amplifier's resistors) and the ambient range and the output rate of the
    targets and limits are looked up in every numeric and string literal of the model files, docstrings and comments excluded."""
    nl = _netlist()
    sys.path.insert(0, str(ROOT / "tools"))
    import targets as T
    import limits as LIM
    sys.path.insert(0, str(ROOT / "analysis" / "30_requirements"))
    ts = T.load("default")
    lims = LIM.load("default")
    ohms = {"4.7k": 4700.0, "49.9": 49.9, "1k": 1000.0, "10k": 10000.0}
    for ref in ("R5", "R6", "R28", "R30", "R51", "R54"):
        assert nl.comps[ref]["value"] in ohms, ref                    # the table above covers every value the netlist gives these parts
    import ast
    typed = {49.9: "a pull-up (R51 to R54)", 4700.0: "R5 / R6 of the tune-line gain"}      # output_rate_hz (5 MHz) is also a frequency of a rejection graph: only an assignment by name is looked for
    amb = (float(T.value(ts, "ambient_min_c")), float(T.value(ts, "ambient_max_c")))       # 0 and 70 are common numbers: look for the pair and for a name
    found = []
    for name in MODEL_FILES:
        p = FOLDER / name
        for v, line in _code_numbers(p):
            if float(v) in typed:
                found.append((name, line, v, typed[float(v)]))
        for n in ast.walk(ast.parse(p.read_text())):
            if isinstance(n, (ast.Tuple, ast.List)) and tuple(getattr(e, "value", None) for e in n.elts) == amb:
                found.append((name, n.lineno, amb, "the ambient range of the target set as a literal pair"))
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, (int, float)):
                tg = [t.id for t in n.targets if isinstance(t, ast.Name)]
                if any("ambient" in t.lower() or "output_rate" in t.lower() for t in tg):
                    found.append((name, n.lineno, n.value.value, f"{tg} assigned a literal"))
        for s, line in _code_strings(p):
            if s.strip() in ("4.7k", "49.9", "10k", "1k", "4700", "0402WGF499JTCE", "0402WGF4701TCE"):
                found.append((name, line, s, "a part value or MPN of the netlist"))
    assert not found, f"values that belong to the netlist, the targets or the limits are typed in the model: {found}"


# ---- step 4: the comparison with the limits, the sweep, and the load step of the PA --------------------------------------------------
SIM = FOLDER / "sim"


@pytest.fixture(scope="module")
def ls_mod():
    _require_vendor_files()
    for p in (ROOT / "analysis" / "30_requirements", ROOT / "analysis" / "34_if_adc", ROOT / "analysis" / "31_power", FOLDER):
        sys.path.insert(0, str(p))
    import loadstep
    return loadstep


@pytest.fixture(scope="module")
def ls():
    import json
    return json.loads((SIM / "loadstep.json").read_text())


@pytest.fixture(scope="module")
def cmp_mod():
    _require_vendor_files()
    for p in (ROOT / "analysis" / "30_requirements", ROOT / "analysis" / "34_if_adc", ROOT / "analysis" / "31_power", FOLDER):
        sys.path.insert(0, str(p))
    import compare
    return compare


def test_step4_fit_uncertainty_is_computed_by_the_model_and_is_zero_only_in_dropout(ls):
    """U22's output impedance is a +-20 % fit: every case carries the change of its excursion when the fit moves, computed (loadstep.py), never typed."""
    for k, n in ls["nodes"].items():
        for c, r in n["cases"].items():
            for side in ("low", "high"):
                u = r[f"fit_unc_{side}_v"]
                assert 0.0 <= u < 0.1, (k, c, side, u)                       # a fit moved by 20 % moves an excursion of a few hundred mV by far less than it
                state = r.get(f"state_{side}", "regulated")
                if c == "typ" or state == "regulated":
                    assert u > 0.0, (k, c, side)
                else:
                    assert u == 0.0, (k, c, side)                            # in dropout the pass element replaces the fit


def test_step4_loadstep_depends_on_the_netlist_and_the_firmware(ls_mod):
    """The nets and parts of the 5 V branch, the chirp of the as-built firmware (100 us ramp, 10 us gap) and the PA current of the sheet."""
    nl = _netlist()
    assert nl.comps["U22"]["mpn"].startswith("LD39200") and nl.comps["U19"]["mpn"].startswith("LMR51420")
    assert nl.comps["FB4"]["mpn"] == "BLM18KG221SN1D" and nl.comps["FB13"]["mpn"] == "BLM18PG181SN1D"
    for net, ref in {"Net-(U14-VCC2)": "U14", "/mixer/5VF": "U29", "Net-(U1-VP)": "U1", "/5V": "U22"}.items():
        assert any(r == ref for r, _ in nl.nets[net]), (net, ref)
    assert ls_mod.PERIOD_S == pytest.approx(110e-6) and ls_mod.F0_HZ == pytest.approx(1 / 110e-6)
    fw = (ROOT / "docs" / "firmware-asbuilt.md").read_text()
    assert "100 us" in fw and "PA on during the ramp, off in the gap" in fw
    assert ls_mod.I_PA["typ_mA"] == 520.0 and ls_mod.I_PA["max_mA"] == 650.0              # qorvo-qpa9501 p2


def test_step4_fourier_coefficients_of_the_pa_current_against_a_sampled_fft(ls_mod):
    """c_n of the trapezoid (second method: the FFT of the sampled waveform, rise at t = 0)."""
    import numpy as np
    edge = 1e-6
    n = 1 << 18
    t = (np.arange(n) + 0.5) / n * ls_mod.PERIOD_S
    ton, e = ls_mod.T_ON_S, edge
    i = np.interp(t, [0, e, ton, ton + e, ls_mod.PERIOD_S], [0, 1, 1, 0, 0])          # rises 0 to e, flat to T_on, falls over e (50 % widths: T_on + e / 2... )
    c = np.fft.rfft(i)[1:21] / n
    got = ls_mod.harmonic_currents(edge, 20)
    # PULSE width at the 50 % points is T_on here: the flat top runs to ton and the fall ends at ton + e, so the 50 % width is ton + e / 2 - e / 2 = ton
    assert np.abs(got) == pytest.approx(np.abs(c), rel=2e-3, abs=1e-6)


def test_step4_nodal_solver_against_the_hand_formulas(ls_mod):
    """A resistor: v = R i, peak to peak R I. A capacitor behind the averaged buck: |Z| = tau / (C sqrt(1 + (w tau)^2))."""
    import numpy as np
    z = ls_mod.solve([dict(name="R1", kind="R", nodes=("n", "0"), value=0.05), dict(name="IPA", kind="I", nodes=("n", "0"), value="1")], ls_mod.FREQS)["n"]
    v = ls_mod.waveform(z, 2e-6)           # a smooth edge: the 1000 harmonics ring (Gibbs) on a 100 ns edge, a few per cent
    assert v.max() - v.min() == pytest.approx(0.05, rel=5e-3)
    c, tau = 20e-6, 4.2e-6
    el = [dict(name="C1", kind="C", nodes=("rail", "0"), value=c), dict(name="RB", kind="R", nodes=("rail", "0"), value=1e6),
          dict(name="VSN", kind="V", nodes=("rail", "zin"), value="0"), dict(name="RON", kind="R", nodes=("zin", "reg"), value=0.1),
          dict(name="BBK", kind="B", nodes=("0", "rail"), value=dict(mode="lag", sense="VSN", tau=tau)),
          dict(name="IPA", kind="I", nodes=("reg", "0"), value="1")]
    zz = ls_mod.solve(el, ls_mod.FREQS)
    w = 2 * np.pi * ls_mod.FREQS
    assert np.abs(zz["rail"]) == pytest.approx(tau / (c * np.sqrt(1 + (w * tau) ** 2)), rel=1e-4)


def test_step4_ltspice_netlist_and_asc_describe_the_same_circuit(ls_mod):
    import json
    cases = json.loads((SIM / "loadstep_cases.json").read_text())["cases"]
    assert set(cases) == {"typ", "worst_regulated", "worst_dropout"}
    for name, c in cases.items():
        cir, asc = (SIM / f"loadstep_{name}.cir").read_text(), (SIM / f"loadstep_{name}.asc").read_text()
        # the committed text is what the model writes for the committed corner
        assert cir == ls_mod.netlist_text(ls_mod.elements(c["corner"], c["i_pa_a"]), f"load step, {name}")
        assert asc == ls_mod.asc_text(ls_mod.elements(c["corner"], c["i_pa_a"]), f"load step, {name}")
        import asc_draw as AD
        assert AD.check_files(asc, cir) == [], name          # the wired drawing reads back as the netlist's circuit (ana-05 audit)
        b, _db = ls_mod.parse_cir(cir)
        assert any(k.startswith("IPA") for k in b) and b["IPA"][2].startswith("PULSE(0 ")


def test_step4_ltspice_transient_agrees_with_the_frequency_domain_solution(ls_mod):
    """The last period of the LTspice transient against the harmonic sum of loadstep.solve: rms difference under 1 mV on every node and
    peak to peak within 1 % (the two share the circuit, not the solver); the netlist run is the committed one."""
    import hashlib
    import json
    import numpy as np
    sim = json.loads((SIM / "loadstep_sim.json").read_text())["cases"]
    cases = json.loads((SIM / "loadstep_cases.json").read_text())["cases"]
    for name, c in cases.items():
        assert sim[name]["sha"] == hashlib.sha256((SIM / f"loadstep_{name}.cir").read_bytes()).hexdigest()[:16], name
        assert not sim[name]["log_warn"]
        z = ls_mod.solve(ls_mod.elements(c["corner"]), ls_mod.FREQS)
        for k in ls_mod.NETS:
            v = ls_mod.waveform(z[ls_mod.NODES[k]], c["corner"]["edge"]) * c["i_pa_a"]
            s = np.array(sim[name]["nodes"][ls_mod.NODES[k]])
            s = s - s.mean()
            assert np.sqrt(np.mean((v - s) ** 2)) < 1e-3, (name, k)
            assert (v.max() - v.min()) == pytest.approx(s.max() - s.min(), rel=1e-2, abs=1e-3), (name, k)


def test_step4_regulator_fit_reproduces_the_sheet_dip_and_the_load_regulation(ls_mod):
    """LD39200 Figure 26: 1.99 A into 10 uF gives a 50 mV dip, so R_hf = 25.1 mohm; Table 5: 0.4 %/A of 5 V is 20 mohm; dropout 250 mV at 2 A."""
    assert ls_mod.R_HF[0] == pytest.approx(0.050 / 1.99)
    assert ls_mod.R_HF[1] == pytest.approx(1.2 * ls_mod.R_HF[0])
    assert ls_mod.LD_LOADREG[1] * ls_mod.v_out_typ() == pytest.approx(0.020, rel=1e-6)
    assert ls_mod.r_on_ohm() == pytest.approx(0.250 / 2.0)
    # the fitted regulator with the sheet's 10 uF: |Z| = 1 / |1 / R + 1 / (j w L) + j w C| (a parallel R, L, C), the form whose step response is the
    # sheet's dip I R with a recovery L / R = 40 us; the solver gives the same impedance (checked per frequency)
    import numpy as np
    r, l, c = ls_mod.R_HF[0], ls_mod.R_HF[0] * 40e-6, 10e-6
    el = [dict(name="C1", kind="C", nodes=("o", "0"), value=c), dict(name="VSN", kind="V", nodes=("v", "z"), value="0"),
          dict(name="RHF", kind="R", nodes=("z", "o"), value=r), dict(name="RDC", kind="R", nodes=("z", "zl"), value=1e-9),
          dict(name="LRG", kind="L", nodes=("zl", "o"), value=l), dict(name="VREG", kind="V", nodes=("v", "0"), value="5"),
          dict(name="IPA", kind="I", nodes=("o", "0"), value="1")]
    zz = ls_mod.solve(el, ls_mod.FREQS)["o"]
    w = 2 * np.pi * ls_mod.FREQS
    assert np.abs(zz) == pytest.approx(1 / np.abs(1 / r + 1 / (1j * w * l) + 1j * w * c), rel=1e-6)
    # the isolated step of that circuit: capacitor 10 uF and R 25 mohm settle in R C = 0.25 us, far inside the sheet's 4 us edge, so the dip is I R:
    assert r * 1.99 == pytest.approx(0.050)


def test_step4_buck_dip_is_the_charge_of_the_sheet_rule(ls, ls_mod):
    """Eq. 14 (p18): a charge dI 4 / fsw is drawn from the capacitors: with the typical capacitance of the 5V6 net the typical dip of the rail is
    of that order (within 40 %: the model adds U22's capacitors and the periodic wave)."""
    t = ls_mod.topo()
    c_rail = sum(len(refs) * ls_mod.P.cap_value(st, "typ") for _n, refs, _m, st in ls_mod.P.lumps(t["rail_net"], t))
    c_all = c_rail + sum(len(refs) * ls_mod.P.cap_value(st, "typ") for net in ("/5V", "/mixer/5VF", "Net-(U14-VCC2)") for _n, refs, _m, st in ls_mod.P.lumps(net, t))
    i = ls["inputs"]["i_pa_typ_a"]
    q = i * 4 / ls_mod.S.FSW["typ"]
    dip = -ls["nodes"]["rail"]["cases"]["typ"]["dip_v"]
    assert q / c_all * 0.6 < dip < q / c_rail * 1.4, (q / c_all, dip, q / c_rail)


def test_step4_ranges_are_the_datasheet_ranges_and_totals_add_up(ls):
    r = {k: (n["rec_min_v"], n["rec_max_v"]) for k, n in ls["nodes"].items()}
    assert r["mixer"] == (4.75, 5.25) and r["pa"] == (3.15, 5.5) and r["vp"] == (3.3, 5.5) and r["rail"] == (1.25, 6.0)
    for k, n in ls["nodes"].items():
        for c, x in n["cases"].items():
            assert x["low_v"] == pytest.approx(x["static_low_v"] + x["dip_v"], abs=1e-12) and x["high_v"] == pytest.approx(x["static_high_v"] + x["over_v"], abs=1e-12)
            assert x["dip_v"] <= 0 <= x["over_v"]
            if n["rec_min_v"] is not None:
                assert x["margin_low_v"] == pytest.approx(x["low_v"] - n["rec_min_v"]) and x["margin_high_v"] == pytest.approx(n["rec_max_v"] - x["high_v"])
        # a worst case is never milder than the typical one
        assert n["cases"]["ambient"]["dip_v"] <= n["cases"]["typ"]["dip_v"] + 1e-9 and n["cases"]["ambient"]["over_v"] >= n["cases"]["typ"]["over_v"] - 1e-9


def test_step4_tone_in_band_starts_at_the_third_harmonic_and_follows_the_pull_up_path(ls, ls_mod):
    """The fundamental (9.09 kHz) and the second (18.2 kHz) are under the 20 kHz IF minimum; a tone's level in dBFS is the rail ripple through
    R54, the IF gain and the 2 % mismatch (the path of effects.py), worked here from the stored ingredients."""
    import math
    assert ls["inputs"]["first_if_harmonic"] == 3 and 2 * ls_mod.F0_HZ < 20e3 < 3 * ls_mod.F0_HZ
    w = ls["tones"]["ambient"]["worst"]
    e = json.loads((SIM / "effects.json").read_text()) if False else None
    import json as _j
    eff = _j.loads((SIM / "effects.json").read_text())["inputs"]
    assert w["f_hz"] == pytest.approx(w["n"] * ls_mod.F0_HZ)
    # the bound has no mismatch credit: the credited level is lower by 20 log10(mismatch)
    assert w["level_dbfs"] - w["level_dbfs_bound"] == pytest.approx(20 * math.log10(eff["pull_up_mismatch"]), abs=1e-9)
    # ... and the pins' level follows the ripple linearly: 20 log10 of v / (R_pull) ... ratio of two tones of the typical case
    rows = ls["tones"]["typ"]["rows"]
    a, b = rows[0], rows[5]
    ga, gb = 10 ** (a["if_gain_db"] / 20), 10 ** (b["if_gain_db"] / 20)
    assert (a["level_dbfs"] - b["level_dbfs"]) == pytest.approx(20 * math.log10(a["v_mixer_v"] * ga / (b["v_mixer_v"] * gb)), abs=1e-6)


def test_step4_reference_floor_by_hand_and_margins(cmp_mod):
    import json
    import math
    d = json.loads((SIM / "compare.json").read_text())
    ref = d["reference"]
    k_t0 = 10 * math.log10(1.380649e-23 * 290 / 1e-3)
    assert ref["floor_dbm"] == pytest.approx(k_t0 + ref["nf_db"] + 10 * math.log10(1 / 100e-6), abs=0.01)
    assert ref["nf_db"] == min(ref["nf_cases"].values())
    assert d["limits"]["spur_limit_dbm"]["status"] == "open" and d["limits"]["spur_limit_dbm"]["value"] is None
    assert cmp_mod.check(d)
    for r in d["rows"]:
        assert r["margin_db"] == pytest.approx(ref["floor_dbm"] - r["level_dbm"])
        assert (r["margin_db"] > 0) == (r["verdict"] == "below the reference floor")
    # the antenna-port level is the dBFS level plus the antenna power of full scale (ana-04 headroom): one row by hand
    r = next(x for x in d["rows"] if x["effect"] == "adc" and x["case"] == "ambient")
    eff = json.loads((SIM / "effects.json").read_text())["effects"]["adc"]["cases"]["ambient"]["worst"]
    assert r["level_dbm"] == pytest.approx(eff["level_dbfs"] + eff["p_fs_dbm"])


def test_step4_sweep_directions_by_hand_and_the_worst_corner_covers_every_flag(cmp_mod):
    """3V3A is a regulator output with capacitors only (no bead): above their series resonance ... below the 80 MHz self-resonance the buck's tones at
    1 MHz see a capacitor, so more capacitance means less ripple: maximum < nominal < minimum. Every one-flag variant of every tap is below
    the worst corner of step 2."""
    import json
    d = json.loads((SIM / "compare.json").read_text())
    t = d["sweep"]["3V3A"]["taps"]["/3V3A"]["variants"]
    assert t["capacitors at maximum"]["level_v"] < t["nominal"]["level_v"] < t["capacitors at minimum"]["level_v"]
    assert d["sweep"]["3V3A"]["taps"]["/3V3A"]["step2_worst_v"] >= max(v["level_v"] for v in t.values())
    # a bead path has the bead variants
    assert "beads at 0.75 of their impedance" in d["sweep"]["5V"]["taps"]["Net-(U14-VCC2)"]["variants"]


# ---- step 5: the options (evaluated, not applied) -----------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def opts():
    import json
    return json.loads((SIM / "options.json").read_text())


def test_step5_options_are_not_applied_and_the_netlist_is_unchanged(opts):
    nl = _netlist()
    assert opts["applied"] is False
    assert nl.comps["FB4"]["value"] == "BLM18PG181SN1D" and nl.comps["FB4"]["mpn"] == "BLM18KG221SN1D"     # the two parts of the FB4 option
    assert nl.comps["FB1"]["mpn"] == "BLM18PG181SN1D" and nl.comps["U21"]["mpn"] == "TPS7A4901DGNR"
    fb4 = {v["mpn"] for v in opts["fb4"]["variants"]}
    assert fb4 == {nl.comps["FB4"]["value"], nl.comps["FB4"]["mpn"]}


def test_step5_clock_rc_corner_drop_and_scaling_by_hand(opts):
    import json
    import math
    cur = {r["ref"]: r for r in json.loads((ROOT / "analysis" / "31_power" / "sim" / "currents.json").read_text())["rows"]}
    i_max = (cur["U6"]["max"] + cur["Y2"]["max"]) * 1e-3
    c = 2 * 100e-9 + 1e-6                                   # C1, C17 (100 nF) and C12 (1 uF) at their nominal values
    v = {x["name"]: x for x in opts["clock"]["variants"]}
    for r in (1.0, 4.7, 22.0):
        x = v[f"RC, {r:g} ohm"]
        assert x["rc_corner_hz"] == pytest.approx(1 / (2 * math.pi * r * c), rel=0.02)
        assert x["dc_drop_v"] == pytest.approx(r * i_max)
    # above the corner an RC follows 1 / R: the ripple of 22 ohm to that of 10 ohm is 10 / 22 (the capacitors' ESR and ESL move it a little)
    assert v["RC, 22 ohm"]["cases"]["ambient"]["level_v"] / v["RC, 10 ohm"]["cases"]["ambient"]["level_v"] == pytest.approx(10 / 22, rel=0.05)
    # U6's rail room, from the sheet minimum of 2.97 V against the lowest 3V3D rail of ana-01 (3.234 V), plus the bead drop it already carries
    assert opts["clock"]["allowed_drop_v"] == pytest.approx(3.234 - 2.97, abs=0.005) and opts["clock"]["limited_by"] == "U6"


def test_step5_a_clock_fed_without_a_bead_sees_the_rails_own_ripple(opts):
    import json
    paths = json.loads((SIM / "paths.json").read_text())["paths"]["3V3D"]["taps"]
    v = {x["name"]: x for x in opts["clock"]["variants"]}
    for c in ("typ", "ambient", "local_worst"):
        assert v["fed from 3V3A, no bead"]["cases"][c]["level_v"] == pytest.approx(paths["/3V3D"]["cases"][c]["level_v"], rel=0.01)
        assert v["as built"]["cases"][c]["level_v"] == pytest.approx(paths["Net-(U6-VDD)"]["cases"][c]["level_v"], rel=1e-9)
    # P5's feed from 3V3A with FB1 kept is the as-built network in this model (ideal sources): the result says so
    assert v["fed from 3V3A, FB1 kept"]["cases"] == v["as built"]["cases"]


def test_step5_lp2985_tune_line_ripple_by_hand(opts):
    """The 10 V path has one node behind an ideal regulator: ripple = the regulator's rejection times the ripple of the 12 V node. At the worst case the
    LP2985's 28 dB at 1 MHz (Figs. 5-20, 5-22, 5-24 p11) holds to 1.25 MHz at the typical case, and less its 4 dB reading error at the worst: -24 dB.
    Typical: the largest 12 V node tone of the committed model (it does not depend on the regulator) times -28 dB; worst: the search over the corners
    finds at least the as-built worst corner's node tone times -24 dB (the capacitor corner that maximises the node ripple is a different search)."""
    import json
    paths = json.loads((SIM / "paths.json").read_text())["paths"]["10V"]["taps"]["/10V"]
    lp = {x["name"]: x for x in opts["tune"]["variants"]}["LP2985A-10"]
    top_typ = max(r["v_node_v"] for r in paths["cases"]["typ"]["tones"])
    assert lp["cases"]["typ"]["level_v"] == pytest.approx(top_typ * 10 ** (-28 / 20), rel=0.01)
    top_w = max(r["v_node_v"] for r in paths["cases"]["ambient"]["tones"] if round(r["f_hz"]) == 1250000)      # where the -24 dB holds
    assert lp["cases"]["ambient"]["level_v"] >= top_w * 10 ** (-24 / 20) * 0.99
    assert lp["cases"]["ambient"]["level_v"] <= max(r["v_node_v"] for r in paths["cases"]["ambient"]["tones"]) * 1.4 * 10 ** (-24 / 20)
    tps = {x["name"]: x for x in opts["tune"]["variants"]}["as built"]
    # the as-built row is the worst tone of effects.py's own chain (review fix): its ripple, sideband and frequency are that tone's, not the
    # largest ripple over all tones (which is at 1.10 MHz while the worst spur is at 1.25 MHz)
    eff = json.loads((SIM / "effects.json").read_text())["effects"]["tune"]["cases"]
    for c in ("typ", "ambient", "local_worst"):
        w = eff[c]["worst"]
        assert tps["cases"][c]["f_hz"] == w["f_hz"]
        assert tps["cases"][c]["level_v"] == pytest.approx(w["v_ripple_v"], rel=1e-9) and tps["cases"][c]["sideband_dbc"] == pytest.approx(w["sideband_dbc"], abs=1e-9)
    assert tps["cases"]["ambient"]["level_v"] <= paths["cases"]["ambient"]["level_v"]
    # the LP2985 passes more of the buck tone than the TPS7A4901 (28 against 34 dB at 1 MHz) and neither moves the finding: the spur stays far above the floor
    assert lp["cases"]["ambient"]["level_v"] > tps["cases"]["ambient"]["level_v"]
    assert lp["cases"]["ambient"]["margin_db"] < 0 and tps["cases"]["ambient"]["margin_db"] < 0
    assert lp["noise_v_rms"] == 30e-6 and tps["noise_v_rms"] == 21.15e-6          # the two sheets' figures


def test_step5_fb4_options_match_the_committed_model_and_the_bead_files(opts):
    import json
    paths = json.loads((SIM / "paths.json").read_text())["paths"]["5V"]
    ls = json.loads((SIM / "loadstep.json").read_text())
    fitted = opts["fb4"]["variants"][0]
    fb4 = [r for r in paths["resonance"] if r["bead"] == "FB4"][0]
    assert fitted["peak_gain_db"] == fb4["peak_gain_db"] and fitted["mpn"] == "BLM18KG221SN1D"
    assert fitted["load_step"]["pa"]["local_worst"]["low_v"] == pytest.approx(ls["nodes"]["pa"]["cases"]["local_worst"]["low_v"], rel=1e-9)
    other = opts["fb4"]["variants"][1]
    assert other["model"].endswith("blm18pg181sn1d.mod") and fitted["model"].endswith("blm18kg221sn1d.mod")
    # both beads resonate with the capacitors behind them against an ideal regulator and both are damped by half an ohm of regulator output resistance
    assert fitted["resonates"] and other["resonates"] and fitted["zout_damps_ohm"] == other["zout_damps_ohm"] == 0.5


def test_step8_fix_ties_between_corners_resolve_by_the_fixed_order_not_by_float_noise(paths_mod):
    """The worst-corner search must not depend on the numpy version: levels within TIE_RES (relative) are a tie, and a tie goes to the corner
    earlier in the list (corner_list order, or the order candidates were made)."""
    import numpy as np
    P = paths_mod
    assert P.TIE_RES == 1e-6
    base = np.array([1.0, 3.0, 2.0, 3.0, 3.0, 0.5])
    # exact tie: the three corners at 3.0 come out in list order, then the rest by level
    assert list(P.rank(base)) == [1, 3, 4, 2, 0, 5]
    # float-order noise (1e-12 relative, up or down) changes nothing: the earlier corner still wins
    for noise in (+1e-12, -1e-12):
        lv = base.copy()
        lv[3] *= 1 + noise
        lv[4] *= 1 - noise
        assert list(P.rank(lv)) == [1, 3, 4, 2, 0, 5]
    lv = base.copy()
    lv[1] *= 1 - 1e-12                          # the first of the tied corners a hair lower: still first
    assert int(P.rank(lv)[0]) == 1
    # a real difference (1e-3, far above the resolution) is not a tie
    lv = base.copy()
    lv[4] *= 1.001
    assert int(P.rank(lv)[0]) == 4
    # corners tied on the largest tone are told apart by the second figure of merit (the sum of the tones): the worse one first, whatever
    # the list order; a tie on both keeps the list order
    sec = np.array([5.0, 5.0, 6.0, 6.0, 7.0, 1.0])
    assert list(P.rank(base, sec)) == [4, 3, 1, 2, 0, 5]
    tie2 = np.array([3.0, 3.0, 3.0 * (1 + 1e-12), 1.0])
    assert list(P.rank(tie2, np.array([1.0, 2.0, 2.0 * (1 - 1e-12), 0.5]))) == [1, 2, 0, 3]
    assert P.better(3.0, 2.0, 3.0 * (1 + 1e-12), 1.0) and not P.better(3.0, 1.0, 3.0, 1.0 * (1 + 1e-12))
    assert not P.better(2.0, 9.0, 3.0, 1.0)             # a lower level never wins on the sum
    # beats(): a tie keeps the earlier corner, a real excess replaces it
    assert not P.beats(3.0 * (1 + 1e-12), 3.0) and not P.beats(3.0, 3.0)
    assert P.beats(3.0 * (1 + 1e-3), 3.0)
    # the same for the 5 V dropped levels (negative numbers sorted by sign in loadstep: the magnitude is compared)
    assert not P.beats(0.05 * (1 + 1e-12), 0.05) and P.beats(0.0501, 0.05)


def test_review_antenna_port_referral_of_the_adc_supply_end_to_end_from_the_physics(effects):
    """One post-mixer effect, the ADC supply at the worst case, referred to the antenna port from first principles: the 5.22 uV tone at 6.25 MHz
    folds to 1.25 MHz at 5 MSPS; against a full scale of 1 V peak that is -105.64 dBFS; the full scale is a sine of 1 V peak at the ADC pins,
    which the IF gain at the folded frequency (12.06 dB, low corner) takes back to the mixer output, where 200 ohm carries V^2 / 2R, and the receive
    gain (14.548 dB, tol_low, analysis 33's survey data through analysis/34_if_adc/rf_inputs.py, ana-05 audit; was 17.062 from rx_path.csv) takes
    back to the antenna port: -22.63 dBm. A ripple after the mixer is a fixed voltage at the ADC, so the LOW gains give the largest level at the
    antenna port: -128.27 dBm, 1.05 dB above the floor (-129.32 dBm with analysis 34's noise figure). The gains are read from the IF model of
    ana-04 and the RF figures of record; the referral is written here, not taken from effects.py."""
    import csv
    import json
    import math
    import numpy as np
    for p in (ROOT / "analysis" / "34_if_adc", ROOT / "analysis" / "31_power", FOLDER):
        sys.path.insert(0, str(p))
    import if_model as M
    paths = json.loads(PATHS_JSON.read_text())
    cmp_ = json.loads((SIM / "compare.json").read_text())
    # the ripple: the 6.25 MHz tone at the ADC supply tap, worst case
    tap = paths["paths"]["ADC3V0"]["taps"]["/fpga/adc/3V0"]["cases"]["ambient"]
    v = [t["level_v"] for t in tap["tones"] if t["f_hz"] == 6.25e6][0]
    assert v == pytest.approx(5.22e-6, rel=2e-3)
    fs_out = 5e6
    f_fold = abs(6.25e6 - round(6.25e6 / fs_out) * fs_out)
    assert f_fold == 1.25e6
    dbfs = 20 * math.log10(v / 1.0)
    assert dbfs == pytest.approx(-105.64, abs=0.01)
    # the gains of the other analyses
    import rf_inputs as RFI
    g_rx_low, g_rx_high = (float(RFI.row(k)["gain_to_mixer_output_db"]) for k in ("tol_low", "tol_high"))
    assert g_rx_low == pytest.approx(14.548, abs=1e-3) and g_rx_high > g_rx_low
    nl = M.netlist()
    env = M.envelope(np.array([f_fold]), "a", temps=(0.0, 70.0), nl=nl)
    g_if_low, g_if_high = float(env["lo_db"][0]), float(env["hi_db"][0])
    assert g_if_low == pytest.approx(12.06, abs=0.01) and g_if_high > g_if_low

    def p_fs_dbm(g_if_db, g_rx_db):
        v_mixer = 1.0 / 10 ** (g_if_db / 20)                  # peak volts at the mixer output for 1 V peak at the ADC
        p_mixer_w = v_mixer ** 2 / (2 * 200.0)                # a sine across the 200 ohm load: V^2 / 2R
        return 10 * math.log10(p_mixer_w / 10 ** (g_rx_db / 10)) + 30
    low, high = p_fs_dbm(g_if_low, g_rx_low), p_fs_dbm(g_if_high, g_rx_high)
    assert low == pytest.approx(-22.63, abs=0.01)
    assert low > high                                         # the low gains give the larger antenna-port level: the worst direction
    level = dbfs + low
    assert level == pytest.approx(-128.27, abs=0.01)
    margin = cmp_["reference"]["floor_dbm"] - level
    assert margin == pytest.approx(-1.05, abs=0.01)
    # what the model stored
    row = effects["effects"]["adc"]["cases"]["ambient"]["worst"]
    assert row["gain_corner"] == "low" and row["f_out_hz"] == f_fold
    assert row["p_fs_dbm"] == pytest.approx(low, abs=1e-6)
    assert row["level_antenna_dbm"] == pytest.approx(level, abs=1e-6)
    crow = next(r for r in cmp_["rows"] if r["effect"] == "adc" and r["case"] == "ambient")
    assert crow["level_dbm"] == pytest.approx(level, abs=1e-6) and crow["margin_db"] == pytest.approx(margin, abs=1e-6)
    # the margin is inside the uncertainty (the reading error of the LP5907 rejection curve of U39, Fig. 5-20 p10): the deck says "At reference floor"
    assert effects["uncertainty"]["adc"]["total_db"] == paths["regulators"]["LP5907"]["unc_db"] == 1.5
    assert abs(margin) < effects["uncertainty"]["adc"]["total_db"]
    # every post-mixer worst row of every effect is the low-gain one (the as-case row is never larger)
    for eff in ("adc", "mixer", "ifamp"):
        for case in ("ambient", "local_worst"):
            assert effects["effects"][eff]["cases"][case]["worst"]["gain_corner"] == "low"


def test_review_pre_mixer_effects_do_not_depend_on_the_gain(effects):
    """The VCO supply and the tune line modulate the transmit leakage before the mixer: their level at the antenna port is the leakage at the antenna
    port plus the sideband of the beat, with no receive or IF gain in it (the gain only refers the same level to dBFS)."""
    import json
    cmp_ = json.loads((SIM / "compare.json").read_text())
    leak = effects["inputs"]["leak_at_antenna_dbm"]
    for eff in ("vco", "tune"):
        for case, lk in (("ambient", "high"), ("local_worst", "high"), ("typ", "typ")):
            w = effects["effects"][eff]["cases"][case]["worst"]
            assert "gain_corner" not in w and "p_fs_dbm" not in w
            assert w["spur_antenna_dbm"] == pytest.approx(leak[lk] + w["spur_dbc_of_leak"], abs=1e-9)
            crow = next(r for r in cmp_["rows"] if r["effect"] == eff and r["case"] == case)
            assert crow["level_dbm"] == pytest.approx(w["spur_antenna_dbm"], abs=1e-9)


def test_review_no_fact_of_the_deck_or_report_prints_a_non_zero_number_as_zero():
    """A fact formatted to too few digits ("the tune line moves 0 mV, modulation index 0.0" for 0.286 mV and 0.034) misleads: every fact the
    review data and the writeup use must keep its significant figures. supplydata.V refuses a format that prints a stored non-zero number as
    zero or more than 20 % away from it; here the facts are built and every fact printed as 0 must be a stored zero."""
    import json
    import re
    for p in (ROOT / "tools", FOLDER):
        sys.path.insert(0, str(p))
    m = sys.modules.get("figures")
    if m is not None and Path(getattr(m, "__file__", "")).resolve().parent != FOLDER.resolve():
        del sys.modules["figures"]                           # another analysis's figures.py (build_report runs 32's in-process)
    import figures
    figures.R.F.clear()
    figures.R.SRC.clear()
    figures.facts()                                          # raises when a V fact loses its meaning
    figures.deep_facts()                                     # the deep dives' facts (ana-05 audit) under the same rule
    facts = dict(figures.R.F)
    used = set(re.findall(r"\{(\w+)(?:\|\w+)?\}", (FOLDER / "review.yaml").read_text())) | set(re.findall(r"\{\{fact:(\w+)\}\}", (FOLDER / "writeup.md").read_text()))
    used &= set(facts)
    assert {"tune_dev_mv", "tune_beta"} <= used
    assert float(facts["tune_dev_mv"]) == pytest.approx(0.286, abs=0.005) and float(facts["tune_beta"]) == pytest.approx(0.034, abs=0.0005)
    zero = re.compile(r"^[-+]?0(\.0*)?$")
    shown_zero = {k for k in used if zero.match(facts[k].strip())}
    eff = json.loads((SIM / "effects.json").read_text())
    stored_zero = {"adc_credit": eff["effects"]["adc"]["credit_db"], "t_cold": eff["inputs"]["ambient_c"][0]}
    assert all(v == 0 for v in stored_zero.values())
    assert shown_zero <= set(stored_zero) | {"zero"}, f"printed as zero but not stored as zero: {sorted(shown_zero - set(stored_zero))}"
