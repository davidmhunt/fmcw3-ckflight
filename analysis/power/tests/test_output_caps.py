"""PWR-05 (regulator output capacitance and ESR against the datasheet window): the committed rows against hand arithmetic.

Each check recomputes a row from the netlist values, the CL21A106 bias read points and the datasheet window numbers typed
here from the sheets (LP5907 p6, TPS7A49 p5 and p14, LD39200 Figure 20 p13); none calls the model's functions.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DOM = HERE.parent
ROOT = DOM.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from analysis._shared import netlist as NL  # noqa: E402

TCC_70C = 0.103     # CL21A106 temperature curve at 70 C, Samsung sheet p1
ESR = 6.6e-3        # CL21A106 ESR at 100 kHz, Samsung sheet p1


def _survey() -> dict:
    return json.loads((DOM / "sim" / "survey.json").read_text())


def _loss(v: float) -> float:
    """CL21A106 bias loss by hand: straight line between the two read points around v (Samsung p1 plot)."""
    pts = {3.0: 26.7, 5.0: 50.6, 10.0: 77.6, 12.0: 81.4}
    lo = max(k for k in pts if k <= v)
    hi = min(k for k in pts if k >= v)
    if lo == hi:
        return pts[lo] / 100
    return (pts[lo] + (pts[hi] - pts[lo]) * (v - lo) / (hi - lo)) / 100


def test_u20_pin_capacitor_c93_by_hand():
    nl = NL.read()
    s = _survey()
    assert nl.value("C93") == "10u" and nl.comps["C93"]["mpn"] == "CL21A106KAYNNNE"
    v = s["rails"]["3V0"]["cases"]["typ"]["nom"]
    assert abs(v - 3.0) < 0.1
    loss = _loss(3.0) + (_loss(5.0) - _loss(3.0)) * (v - 3.0) / 2.0      # v is within a hair of 3.0 V
    c_min = 10.0 * 0.9 * (1 - loss) * (1 - TCC_70C)
    c_max = 10.0 * 1.1 * (1 - loss)
    r = s["rows"]["cap_u20"]
    # C93 is the only ground capacitor on 3V0: the maximum side is its derated maximum, 10 uF at 3 V loses 26.7 %
    assert r["sides"][0]["type"] == "min" and abs(r["sides"][0]["value"] - c_min) < 0.05
    assert abs(r["worst"] - c_max) < 0.05 and r["limit"] == 10.0 and r["limit_type"] == "max"
    assert abs(c_max - 8.06) < 0.05 and abs(c_min - 5.92) < 0.05
    # ESR: one bulk part, 6.6 mohm, against LP5907's 5 mohm minimum
    e = s["rows"]["esr_u20"]
    assert abs(e["worst"] - ESR * 1e3) < 1e-6 and e["limit"] == 5.0 and e["limit_type"] == "min"
    assert abs(e["margin_rel_pct"] - 100 * (6.6 - 5.0) / 5.0) < 0.1


def test_u21_minimum_against_2p2_uf_by_hand():
    s = _survey()
    v = s["rails"]["10V"]["cases"]["typ"]["nom"]
    loss = _loss(10.0) + (_loss(12.0) - _loss(10.0)) * (v - 10.0) / 2.0
    c_min = 10.0 * 0.9 * (1 - loss) * (1 - TCC_70C)      # C98 alone: 10 uF, 25 V, +-10 %, at the output voltage
    r = s["rows"]["cap_u21"]
    assert abs(r["worst"] - c_min) < 0.02 and r["limit"] == 2.2 and r["limit_type"] == "min"
    assert r["worst"] < 2.2 and r["status"] == "Gap"
    assert abs(r["margin_rel_pct"] - 100 * (c_min - 2.2) / 2.2) < 1.0
    assert s["rows"]["esr_u21"]["limit"] == 200.0 and s["rows"]["esr_u21"]["status"] == "Meets"


def test_ld39200_nominal_sums_from_the_netlist_and_the_figure_20_edges():
    nl = NL.read()
    s = _survey()
    nominal = {"1V8": 10 + 47 + 4.7 + 4.7 + 4 * 0.47}      # C101 + C182 + C185 + C188 + four 470 nF, uF
    for net, ref in (("/1V8", "U23"),):
        total = 0.0
        for r, _p in nl.nets[net]:
            if r.startswith("C") and {n for q, n in nl.byref[r].items() if n != net} == {"GND"} and nl.value(r) != "DNP":
                total += NL.farads(nl.value(r)) * 1e6
        assert abs(total - nominal["1V8"]) < 1e-6
    r = s["rows"]["cap_u23"]
    assert abs(r["worst"] - 68.28) < 0.01 and r["limit"] == 22.0 and r["status"] == "Gap"     # 68.28 uF against 22 uF
    assert abs(r["margin_rel_pct"] - 100 * (22.0 - 68.28) / 22.0) < 0.1
    # ESR: four bulk parts (C101, C182, C185, C188) in parallel on 1V8, six at 3V3D... the row states the count by the value
    assert abs(s["rows"]["esr_u23"]["worst"] - 6.6 / 4) < 1e-6
    # Figure 20: at 10 uF and over the floor is 10 mohm; one 10 uF part at 6.6 mohm is under it
    for u in ("u22", "u23", "u24", "u25"):
        e = s["rows"][f"esr_{u}"]
        assert e["limit"] == 10.0 and e["limit_type"] == "min" and e["worst"] < 10.0 and e["status"] == "Gap"


def test_u39_parallel_esr_and_pin_capacitors_by_hand():
    nl = NL.read()
    s = _survey()
    bulk = [r for r, _ in nl.nets["/fpga/adc/3V0"] if r.startswith("C") and NL.farads(nl.value(r)) >= 1e-6]
    assert sorted(bulk) == ["C222", "C249"]
    e = s["rows"]["esr_u39"]
    assert abs(e["worst"] - 6.6 / 2) < 1e-6 and e["limit"] == 5.0 and e["status"] == "Gap"    # 3.3 mohm under 5 mohm
    assert s["rows"]["cap_u39"]["status"] == "Meets"


def test_rows_carry_both_sides_and_the_binding_one_is_the_nearest():
    s = _survey()
    for u in ("u20", "u21", "u22", "u23", "u24", "u25", "u39"):
        for key in ("cap", "esr"):
            r = s["rows"][f"{key}_{u}"]
            assert r["sides"] and min(x["rel_pct"] for x in r["sides"]) == r["margin_rel_pct"]
            assert r["status"] == ("Gap" if r["margin"] < 0 else ("Marginal" if r["margin_rel_pct"] < 10 else "Meets"))
