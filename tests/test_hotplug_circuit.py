"""ana-01 (review fix): the hot-plug circuit of input12v.py as a netlist (.cir) and an LTspice schematic (.asc).

The two files describe the same circuit (compared by reading the .asc back from its geometry); the values are the model's
(input12v.py: Vin, the assumed cable L and R, the least-capacitance corner); the capacitor refdes are parts of the KiCad
netlist with the values the model depends on; and the .cir, integrated here with a second method (voltage and current as
states, the capacitance read from the charge table of the file), gives the first peak of the model's RK4.
"""
import importlib
import importlib.util
import math
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "31_power"


@pytest.fixture(scope="module")
def hp():
    names = ("netlist", "limits", "bucks", "loads", "currents", "consumers", "vccint", "input12v", "passives_asc", "hotplug_circuit")
    saved = {n: sys.modules.pop(n) for n in names if n in sys.modules}
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        mod = importlib.import_module("hotplug_circuit")
    finally:
        sys.path.remove(str(HERE))
        sys.path.remove(str(ROOT / "tools"))
        sys.path[:] = [p for p in sys.path if p != str(ROOT / "analysis" / "33_rf_chain")]
    yield mod
    for n in names:
        sys.modules.pop(n, None)
    sys.modules.update(saved)


def _files(hp, key):
    cir, asc = hp.paths(key)
    return cir.read_text(), asc.read_text()


@pytest.mark.parametrize("key", ["jack", "input"])
def test_the_committed_files_are_what_the_generator_writes(hp, key):
    cir, asc = _files(hp, key)
    assert cir == hp.cir_text(key) and asc == hp.asc_text(key)


@pytest.mark.parametrize("key", ["jack", "input"])
def test_netlist_and_schematic_describe_the_same_circuit(hp, key):
    cir, asc = _files(hp, key)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import asc_draw  # the shared drawer's reader (ana-01 audit review)
    from_cir, tran_cir = hp.parse_cir(cir)
    from_asc, dirs, info = asc_draw.read_asc(asc)
    assert set(from_cir) == set(from_asc) and len(from_cir) >= 4 and info["wires"] >= 4
    assert asc_draw.check_files(asc, cir) == [] and asc_draw.layout_problems(asc) == []
    for name, (kind, n1, n2, val) in from_cir.items():
        k2, nodes, v2 = from_asc[name]
        assert k2 == kind, name
        assert asc_draw.values_equal(v2, val), name
    assert [d.split() for d in dirs] == [tran_cir.split()] and tran_cir.startswith(".tran")
    # the topology: source - L - R - node, every capacitor from the node to ground
    assert from_cir["V1"][1:3] == ("src", "0") and {from_cir["Lcable"][1], from_cir["Lcable"][2]} == {"src", "a"}
    assert {from_cir["Rcable"][1], from_cir["Rcable"][2]} == {"a", "node"}
    assert all(v[1:3] == ("node", "0") for k, v in from_cir.items() if k[0] == "C")


def test_the_values_are_the_models_and_the_refdes_are_parts_of_the_kicad_netlist(hp):
    I = hp.I
    assert I.check_expected() == []
    for key, spec in hp.CIRCUITS.items():
        els, _ = hp.parse_cir(hp.paths(key)[0].read_text())
        assert float(re.search(r"PULSE\(0 (\S+) ", els["V1"][3]).group(1)) == pytest.approx(I.VIN_MAX, rel=1e-5)
        assert float(els["Lcable"][3]) == pytest.approx(I.ASSUME["l_central_uh"] * 1e-6, rel=1e-5)
        assert float(els["Rcable"][3]) == pytest.approx(I.ASSUME["r_central_ohm"], rel=1e-5)
        caps = {k for k in els if k[0] == "C"}
        assert caps == set(spec["curve"]) | set(spec["flat"])
        for ref in caps:
            assert ref in I.NL.comps and I.NL.comps[ref]["value"] in ("10u", "1u")
        for ref in spec["curve"]:
            assert I.NL.comps[ref]["mpn"] == I.B.BIAS_CURVE_MPN and I.NL.comps[ref]["value"] == "10u"
        for ref in spec["flat"]:
            assert float(els[ref][3]) == pytest.approx(1e-6 * 0.9 * (1 - I.B.X5R_TCC), rel=1e-4)
    # the jack node is C64 alone, the one on the jack side of FB11
    assert hp.CIRCUITS["jack"]["curve"] == ["C64"] and I.NL.byref["C64"]["1"] == I.NL.byref["FB11"]["1"]


def _table(text):
    nums = [float(x) for x in re.search(r"Q=table\(x,([^)]*)\)", text).group(1).split(",")]
    return nums[0::2], nums[1::2]


def _slope(xs, qs, v):
    """dQ/dv of the piecewise-linear table (what LTspice's table() gives for the capacitance of Q=...)."""
    if v >= xs[-1]:
        return (qs[-1] - qs[-2]) / (xs[-1] - xs[-2])
    k = max(1, next(i for i, x in enumerate(xs) if x > v))
    return (qs[k] - qs[k - 1]) / (xs[k] - xs[k - 1])


def _peak_from_cir(text):
    """Second method: integrate the file as written (semi-implicit Euler on i and v, C(v) the sum of the slopes of the Q tables
    and of the plain capacitors), returning the first peak of the node voltage."""
    from_cir = {}
    for line in text.splitlines():
        t = line.split(None, 3)
        if t and not t[0].startswith(("*", ".")):
            from_cir[t[0]] = t
    vin = float(re.search(r"PULSE\(0 (\S+)", from_cir["V1"][3]).group(1))
    l, r = float(from_cir["Lcable"][3]), float(from_cir["Rcable"][3])
    tabs = [_table(v[3]) for k, v in from_cir.items() if k[0] == "C" and "table" in v[3]]
    flat = sum(float(v[3]) for k, v in from_cir.items() if k[0] == "C" and "table" not in v[3])
    c0 = sum(_slope(*t, 0.0) for t in tabs) + flat
    dt = 2 * math.pi * math.sqrt(l * c0) / 4000
    v = i = peak = 0.0
    for _ in range(2_000_000):
        i += dt * (vin - r * i - v) / l
        c = sum(_slope(*t, v) for t in tabs) + flat
        v += dt * i / c
        if v > peak:
            peak = v
        elif v < 0.98 * peak and peak > vin:
            break
    return peak


@pytest.mark.parametrize("key", ["jack", "input"])
def test_integrating_the_netlist_gives_the_first_peak_of_the_model(hp, key):
    I = hp.I
    spec = hp.CIRCUITS[key]
    node = I.Node(10.0 * len(spec["curve"]), 1.0 * len(spec["flat"]), hp.corner_scale())
    want = I.hot_plug(node, I.VIN_MAX, I.ASSUME["l_central_uh"] * 1e-6, I.ASSUME["r_central_ohm"])["v_peak"]
    got = _peak_from_cir(hp.paths(key)[0].read_text())
    assert got == pytest.approx(want, rel=0.03), (key, got, want)
    assert got > 25.0                       # the headline: past the 25 V of the capacitors


@pytest.fixture(scope="module")
def sweep(hp):
    """sim/hotplug_ltspice.json (ana-12 step 5): the committed circuits run in LTspice over the cable grid."""
    import json
    spec = importlib.util.spec_from_file_location("hotplug_ltspice", HERE / "hotplug_ltspice.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, json.loads(mod.OUT.read_text())


def test_the_ltspice_file_is_what_the_model_side_gives_for_its_ltspice_column(sweep):
    mod, _ = sweep
    assert mod.cmd_check() == 0


def test_ltspice_over_the_cable_range_agrees_with_the_models_integration(sweep):
    """LTspice's transient of the committed .cir (cable replaced) against input12v.hot_plug, every circuit and cable."""
    _, d = sweep
    assert len(d["rows"]) == 2 * 3 * 4
    for r in d["rows"]:
        assert r["ltspice_v"] == pytest.approx(r["model_v"], rel=0.02), (r["circuit"], r["l_uh"], r["r_ohm"])
    assert d["worst_ltspice_vs_model_pct"] < 2.0


def test_the_cable_not_the_integrator_sets_the_peak_and_the_linear_case_stays_under_twice_the_input(sweep):
    """The closed form of a constant capacitance is a third method: it stays under 2 Vin for every cable, the DC-bias
    circuit passes 2 Vin for the low-resistance cables, and the spread over the assumed cables is far larger than the
    difference between LTspice and the model."""
    _, d = sweep
    twice = 2 * d["vin_v"]
    assert all(r["closed_form_linear_v"] < twice for r in d["rows"])
    assert max(r["ltspice_v"] for r in d["rows"]) > twice
    spread = d["ltspice_range_v"][1] - d["ltspice_range_v"][0]
    assert spread > 30.0 and spread > 20 * max(abs(r["ltspice_v"] - r["model_v"]) for r in d["rows"])
    # a fixed cable: more resistance lowers the peak, in LTspice as in the closed form
    for key in ("jack", "input"):
        for l_uh in (0.5, 1.0, 2.0):
            rows = sorted((r for r in d["rows"] if r["circuit"] == key and r["l_uh"] == l_uh), key=lambda r: r["r_ohm"])
            assert [r["ltspice_v"] for r in rows] == sorted((r["ltspice_v"] for r in rows), reverse=True)


def test_the_charge_table_is_the_models_curve(hp):
    I = hp.I
    xs, qs = _table(hp.paths("jack")[0].read_text())
    node = I.Node(10.0, 0.0, hp.corner_scale())
    assert xs == [float(v) for v in hp.Q_GRID_V]
    for x, q in zip(xs, qs):
        assert q == pytest.approx(node.q_of_v(x), rel=1e-5, abs=1e-12)
    # the small-signal capacitance at 12 V is the curve's: about 18 % of 10 uF (the 82 % loss of the review) at the corner
    assert (qs[13] - qs[11]) / 2 == pytest.approx(10e-6 * 0.9 * 0.85 * (1 + I.B.bias_change(12.0)), rel=0.1)
