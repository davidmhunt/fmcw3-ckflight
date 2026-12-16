"""PWR-07 (the 12 V input): the committed results against hand arithmetic.

The checks read the decks under sim/ and their results in sim/survey.json and recompute what a designer would by hand from
the netlist, the deck text and the datasheet numbers; none calls models/input_rail.py's functions (Appendix B). The decks
are run by survey.py.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DOM = HERE.parent
ROOT = DOM.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from analysis._shared import netlist as NL  # noqa: E402

RAIL_CAPS = ["C60", "C61", "C62", "C70", "C71", "C89"]
# CL21A106KAYNNN DC-bias curve (Samsung sheet p1), read by hand: -81.4 % at 12 V; C89 (50 V part) taken at the same
# fraction of its rated voltage, 6 V: -58.9 %
LOSS_10U_12V = 0.814
LOSS_1U_6V = 0.589


def _survey() -> dict:
    return json.loads((DOM / "sim" / "survey.json").read_text())


def _table(deck: str, sub: str) -> list[tuple[float, float]]:
    """The (q in uC, v) pairs of the pwl table of subcircuit `sub` in a committed deck."""
    txt = (DOM / "sim" / deck).read_text()
    body = txt.split(f".subckt {sub} p", 1)[1].split(".ends", 1)[0]
    expr = body.split("pwl(V(q),", 1)[1].split(")'", 1)[0].replace("\n+", " ")
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", expr)]
    pts = list(zip(nums[0::2], nums[1::2]))
    return [p for p in pts if p[1] >= 0.0]


def _slope(tab: list[tuple[float, float]], v: float) -> float:
    """dq/dv (uC/V = uF) of a table at v, by the two points around it."""
    for (q0, v0), (q1, v1) in zip(tab, tab[1:]):
        if v0 <= v < v1:
            return (q1 - q0) / (v1 - v0)
    raise ValueError(v)


def test_input_constants_match_manifest():
    from analysis.power.models import input_rail

    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    ids = {e["id"] for e in entries}
    assert input_rail.TABLE.problems(ids) == [], input_rail.TABLE.problems(ids)
    errs = input_rail.TABLE.verify_pdf_tables(entries)
    assert errs == [], "\n".join(errs)


def test_decks_are_the_netlist_input():
    """Every hot-plug circuit has C64 at the jack, FB11 between jack and rail, and the six rail capacitors of the netlist."""
    nl = NL.read()
    jack = nl.byref["CON2"]["1"]
    assert set(nl.byref["FB11"].values()) == {jack, "/power/12V"}
    assert sorted(r for r, _p in nl.nets["/power/12V"] if re.fullmatch(r"C\d+", r)) == RAIL_CAPS
    sv = _survey()
    assert sv["input_12v"]["decks"] == ["sim/hotplug_cmax.cir", "sim/hotplug_cmin.cir", "sim/hotplug_typ.cir", "sim/ripple_12v.cir"]
    for deck in ("hotplug_typ.cir", "hotplug_cmin.cir", "hotplug_cmax.cir"):
        txt = (DOM / "sim" / deck).read_text()
        assert ".include ../../../datasheets/files/tdk/mpz2012s101at000_p.mod" in txt
        for k in range(9):
            assert re.search(rf"^XC64_{k} j{k} QC_", txt, re.M) and re.search(rf"^XFB11_{k} b{k} r{k} MPZ2012S101AT000_p$", txt, re.M), (deck, k)
            for ref in RAIL_CAPS:
                assert re.search(rf"^X{ref}_{k} r{k} QC_", txt, re.M), (deck, ref, k)


def test_charge_tables_by_hand():
    """The slope of each charge table is the part's capacitance at that bias: 10 uF x (1 - 0.814) at 12 V, 10 uF near 0 V."""
    t10 = _table("hotplug_typ.cir", "QC_CL21A106KAYNNNE_typ")
    assert abs(_slope(t10, 12.0) - 10.0 * (1 - LOSS_10U_12V)) / (10.0 * (1 - LOSS_10U_12V)) < 0.03
    assert abs(_slope(t10, 0.1) - 10.0) / 10.0 < 0.02
    t1 = _table("hotplug_typ.cir", "QC_CL10A105KB8NNNC_typ")
    assert abs(_slope(t1, 12.0) - 1.0 * (1 - LOSS_1U_6V)) / (1 - LOSS_1U_6V) < 0.05
    # the least corner: 10 % tolerance and the 70 C curve (-10.3 %) on top of the bias
    tmin = _table("hotplug_cmin.cir", "QC_CL21A106KAYNNNE_min")
    hand = 10.0 * 0.9 * (1 - LOSS_10U_12V) * (1 - 0.103)
    assert abs(_slope(tmin, 12.0) - hand) / hand < 0.03


def _lumped(corner_deck: str, corner: str) -> list[tuple[float, float]]:
    """Charge (uC) of the whole input lumped (C64 and the five 10 uF on the rail, C89) at the table's voltages."""
    t10 = _table(corner_deck, f"QC_CL21A106KAYNNNE_{corner}")
    t1 = dict((v, q) for q, v in _table(corner_deck, f"QC_CL10A105KB8NNNC_{corner}"))
    return [(6 * q + t1[v], v) for q, v in t10]


def test_hotplug_peak_under_the_lossless_bound():
    """With no loss the source's work Vin Q(Vp) equals the stored energy W(Vp) = integral of v dq at the first peak; every
    lead with resistance peaks lower. FB11 as its DC resistance lumps the node, so the deck must stay under this bound."""
    sv = _survey()
    hp = sv["input_12v"]["hotplug"]["corners"]["min"]
    vin = hp["vin_v"]
    tab = _lumped("hotplug_cmin.cir", "min")
    w, bound = 0.0, None
    for (q0, v0), (q1, v1) in zip(tab, tab[1:]):
        w += 0.5 * (v0 + v1) * (q1 - q0)
        if v1 > vin and vin * q1 <= w:
            bound = v1
            break
    assert bound is not None
    for x in hp["results"]:
        assert x["rail_dcr_v"] <= bound, (x, bound)
    least_r = [x for x in hp["results"] if x["r_ohm"] == 0.03]
    assert max(x["rail_dcr_v"] for x in least_r) > 0.75 * bound, (least_r, bound)
    # constant capacitance would give at most twice the input: the bias loss is what passes it
    assert max(x["jack_v"] for x in hp["results"]) > 2 * vin


def test_plugin_current_by_hand():
    """The lead current is at most Vin / R, and at most the lossless value sqrt(2 (Vin Q(Vin) - W(Vin)) / L) at v = Vin."""
    sv = _survey()
    hp = sv["input_12v"]["hotplug"]["corners"]["max"]
    vin = hp["vin_v"]
    tab = _lumped("hotplug_cmax.cir", "max")
    w = 0.0
    q_at, w_at = None, None
    for (q0, v0), (q1, v1) in zip(tab, tab[1:]):
        if v1 > vin:
            f = (vin - v0) / (v1 - v0)
            q_at = q0 + f * (q1 - q0)
            w_at = w + 0.5 * (v0 + vin) * (q_at - q0)
            break
        w += 0.5 * (v0 + v1) * (q1 - q0)
    e_j = (vin * q_at - w_at) * 1e-6
    for x in hp["results"]:
        lossless = math.sqrt(2 * e_j / (x["l_uh"] * 1e-6))
        assert x["cable_a"] <= min(vin / x["r_ohm"], lossless) * 1.01, (x, lossless)
    best = next(x for x in hp["results"] if (x["l_uh"], x["r_ohm"]) == (0.5, 0.03))
    assert best["cable_a"] > 0.6 * math.sqrt(2 * e_j / 0.5e-6)


def test_ripple_by_hand():
    """Each buck draws Iout sqrt(D (1 - D)) of AC; in phase the three add as aligned rectangles; the capacitors share in
    proportion to their capacitance at the bias (no copper between them in the deck)."""
    sv = _survey()
    rp = sv["input_12v"]["ripple"]
    ops = sv["buck_ops"]
    w = rp["cases"]["w"]
    pul = []
    for p in w["pulses"]:
        o = ops[p["rail"]]
        d = o["vout_max_v"] / w["vin_v"]
        assert abs(p["ac_rms_a"] - o["i_out_max_a"] * math.sqrt(d * (1 - d))) < 1e-6
        pul.append((d, o["i_out_max_a"]))
    # aligned rectangles: the sum is a staircase; its mean square less the square of its mean
    edges = sorted({0.0, 1.0, *(d for d, _i in pul)})
    ms = mean = 0.0
    for a, b in zip(edges, edges[1:]):
        lvl = sum(i for d, i in pul if d >= b)
        ms += lvl * lvl * (b - a)
        mean += lvl * (b - a)
    hand = math.sqrt(ms - mean * mean)
    assert abs(w["total_ac_rms_a"] - hand) / hand < 0.02, (w["total_ac_rms_a"], hand)
    # share: one 10 uF part of five plus C89, at 12 V
    t = rp["cases"]["t"]
    c10, c1 = 10.0 * (1 - LOSS_10U_12V), 1.0 * (1 - LOSS_1U_6V)
    share = c10 / (5 * c10 + c1)
    assert abs(t["largest_cap_rms_a"] - share * t["total_ac_rms_a"]) / (share * t["total_ac_rms_a"]) < 0.05
    # the heating law fitted to Samsung's curves: about 1 C per A^2 (800 kHz: 4.9 C at 2.19 A)
    assert 0.95 < rp["k_typ"] < 1.10 and rp["k_typ"] < rp["k_worst"] < 1.25
    r = sv["rows"]["in12_cap_ripple"]
    assert abs(r["worst"] - rp["k_worst"] * w["total_ac_rms_a"] ** 2) < 1e-3 and r["limit"] == 85.0 - 70.0


def test_reverse_and_fault_rows():
    sv = _survey()
    rows = sv["rows"]
    assert rows["in12_reverse"]["worst"] == -12.6 and rows["in12_reverse"]["limit"] == -0.3 and rows["in12_reverse"]["status"] == "Gap"
    assert rows["in12_reverse_led"]["limit"] == 5.0 and rows["in12_reverse_led"]["status"] == "Gap"
    for ref, rail in (("u17", "1V0"), ("u18", "3V8"), ("u19", "5V6")):
        least = min(p["abs_max_v"] for p in sv["pin_list"] if p["rail"] == rail and p.get("abs_max_v") is not None)
        assert rows[f"fault_hs_{ref}"]["limit"] == least and rows[f"fault_hs_{ref}"]["status"] == "Gap"


def test_steady_range_by_hand():
    """11.4 V less the maximum 12 V current through 50 mohm of contact and 20 mohm of bead."""
    sv = _survey()
    i_max = sv["loads"]["rails"]["12V"]["max_a"]
    r = sv["rows"]["in12_steady_min"]
    assert abs(r["worst"] - (11.4 - i_max * 0.070)) < 1e-3 and r["limit"] == 4.5
    assert sv["rows"]["in12_steady_max"]["limit"] == 24.0
