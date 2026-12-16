"""brd-01 step 9: the published `power.yaml` quantities against hand arithmetic and against the sheets of their own domain.

The 12 V input capacitance is recomputed here from the CL21A106 bias read points (Samsung sheet p1) and the part tolerances
typed from the descriptions; the regulator tables are compared with the survey rows they come from. None of it calls the model.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DOM = HERE.parent
ROOT = DOM.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TCC_70C = 0.103
ESR = 6.6e-3
PTS = {5.5: 54.8, 6.0: 58.9, 7.0: 65.4, 10.0: 77.6, 12.0: 81.4, 14.0: 84.7}


def _loss(v: float) -> float:
    lo = max(k for k in PTS if k <= v)
    hi = min(k for k in PTS if k >= v)
    return (PTS[lo] + (PTS[hi] - PTS[lo]) * (v - lo) / (hi - lo) if hi != lo else PTS[lo]) / 100


def _ho() -> dict:
    return yaml.safe_load((ROOT / "analysis" / "_shared" / "handover" / "power.yaml").read_text())["quantities"]


def test_all_appendix_a_quantities_published():
    q = _ho()
    for name in ("rail_setpoints", "rail_voltage_at_pin", "ldo_headroom", "rail_load_current", "buck_operating_point",
                 "input_capacitance", "output_capacitance", "regulator_step_response", "dissipation_per_part"):
        assert name in q, name
        assert q[name]["placeholder"] is False
        assert q[name]["validity_range"]


def test_input_capacitance_by_hand():
    rail = _ho()["input_capacitance"]["value"]["rail"]
    parts = {p["ref"]: p for p in rail["parts"]}
    # CL21A106KAYNNNE 10 uF, 25 V, +-10 %, X5R: minimum at 12.6 V, typical at 12 V, maximum at 11.4 V
    for ref in ("C60", "C61", "C62", "C70", "C71"):
        assert abs(parts[ref]["typ_uf"] - 10 * (1 - _loss(12.0))) < 5e-4
        assert abs(parts[ref]["min_uf"] - 10 * 0.9 * (1 - _loss(12.6)) * (1 - TCC_70C)) < 5e-4
        assert abs(parts[ref]["max_uf"] - 10 * 1.1 * (1 - _loss(11.4))) < 5e-4
    # C89 CL10A105KB8NNNC 1 uF, 50 V: no curve of its own, the 25 V curve at the same fraction of rated voltage (A-CBIAS);
    # the minimum takes 1.5 times that loss, at most 90 %
    assert abs(parts["C89"]["typ_uf"] - (1 - _loss(6.0))) < 5e-4
    assert abs(parts["C89"]["max_uf"] - 1.1 * (1 - _loss(5.7))) < 5e-4
    assert abs(parts["C89"]["min_uf"] - 0.9 * (1 - 0.90) * (1 - TCC_70C)) < 5e-4
    for k in ("min", "typ", "max"):
        assert abs(rail[f"{k}_f"] * 1e6 - sum(p[f"{k}_uf"] for p in rail["parts"])) < 5e-3
    assert abs(rail["nom_f"] - 51e-6) < 1e-9
    # six parts of 1 uF or more in parallel
    assert abs(rail["esr_typ_ohm"] - ESR / 6) < 1e-6
    jack = _ho()["input_capacitance"]["value"]["jack"]
    assert abs(jack["typ_f"] * 1e6 - 10 * (1 - _loss(12.0))) < 5e-4 and abs(jack["esr_typ_ohm"] - ESR) < 1e-6


def test_regulator_tables_match_survey():
    q = _ho()
    s = json.loads((DOM / "sim" / "survey.json").read_text())
    oc, st = q["output_capacitance"]["value"], q["regulator_step_response"]["value"]
    for b in s["buck_loop"]["bucks"].values():
        assert abs(oc[b["ref"]]["typ_f"] - b["caps"]["typ_f"]) < 1e-9
        assert oc[b["ref"]]["min_f"] <= oc[b["ref"]]["typ_f"] <= oc[b["ref"]]["max_f"]
        assert abs(st[b["ref"]]["peak_dev_worst_v"] - b["step_resp"]["worst_v"]) < 1e-5
        assert st[b["ref"]]["peak_dev_worst_v"] >= st[b["ref"]]["peak_dev_typ_v"] > 0
    for r in s["output_caps"]["regs"].values():
        e = oc[r["ref"]]
        assert e["min_f"] <= e["typ_f"] <= e["max_f"]
        assert e["pin_min_f"] <= e["typ_f"]
        assert e["esr_min_ohm"] <= e["esr_max_ohm"]
        assert e["window"]["sheet"] and e["window"]["page"]
    for d in s["ldo_step"]["ldos"].values():
        assert abs(st[d["ref"]]["peak_dev_typ_v"] - d["typ_v"]) < 1e-6
    # every regulator has an output row and a step row
    refs = {"U17", "U18", "U19", "U20", "U21", "U22", "U23", "U24", "U25", "U39"}
    assert refs == set(oc) == set(st)


def test_pa_step_is_the_assumed_current():
    st = _ho()["regulator_step_response"]["value"]
    # PA enable steps U22 and U19 by the QPA9501 current of PWR-02 (A-PA): maximum 0.7635 A, typical 0.6211 A
    for ref in ("U22", "U19"):
        assert abs(st[ref]["step_max_a"] - 0.7635) < 1e-3
        assert abs(st[ref]["step_typ_a"] - 0.6211) < 1e-3
