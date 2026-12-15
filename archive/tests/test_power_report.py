"""ana-01 step 7: the report and deck of analysis/31_power against the models, and BP-27 / BP-28 against the model.

The figures script runs here (seconds); it writes build/facts.json and deck.yaml, both reproducible.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "31_power"
SIM = HERE / "sim"


@pytest.fixture(scope="module")
def facts():
    r = subprocess.run([sys.executable, str(HERE / "figures.py")], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads((HERE / "build" / "facts.json").read_text())


def test_deck_follows_the_design_review_standard_with_its_methods_section():
    """No slide cap (the user, 2026-12-08: expand as needed for depth); the main section keeps its 17 slides and the Methods
    section follows it (tests/test_power_methods.py checks the groups)."""
    d = yaml.safe_load((HERE / "deck.yaml").read_text())
    titles = [s.get("title") for s in d["slides"]]
    assert d["standard"] == "design-review"
    assert titles.index("Methods") < titles.index("Results and decisions") < titles.index("Backup")


def test_on_time_headline_by_hand(facts):
    """On-time = Vout / (Vin fsw): 1.008 V at 12 V and 1.1 MHz is 76 ns; the worst case is below the 70 ns minimum."""
    assert float(facts["ton_typ"]) == pytest.approx(1.008 / (12.0 * 1.1e6) * 1e9, abs=0.6)
    assert float(facts["ton_worst"]) < 70 < float(facts["ton_typ"])


def test_12v_current_and_power_agree(facts):
    """The typical 12 V current times 12 V is the typical power the thermal model starts from (the typical case's 12 V power
    of sim/thermal.json, 7.3 W in BP-27 after ana-12 step 4)."""
    thermal = json.loads((SIM / "thermal.json").read_text())
    assert float(facts["i12_typ"]) * 12.0 == pytest.approx(thermal["powers"]["typ"]["p12_w"], abs=0.15)
    assert float(facts["i12_min"]) > float(facts["i12_typ"])                 # worst case at 11.4 V with maxima
    assert float(facts["i12_min"]) < float(facts["i_goal"])                  # far under the 3 A goal


def test_hot_part_counts_follow_the_thermal_model(facts):
    """The counts and limits of the deck are the model's (sim/thermal.json), recounted here: a part is over its limit when its
    junction exceeds the limit its sheet gives. No count is pinned (ana-12 step 6: tests of the physics, not of the conclusion)."""
    th = json.loads((SIM / "thermal.json").read_text())
    assert int(facts["n_parts"]) == len(th["parts"])
    typ = th["cases"]["typ"]["by_ambient"]["required"]
    assert int(facts["n_over_typ"]) == sum(v["tj_c"] > th["parts"][ref]["tj_limit"][0] for ref, v in typ.items())
    assert float(facts["pa_lim"]) == th["parts"]["U14"]["tj_limit"][0]
    worst = facts["pa_tj_worst"]                      # "above 175" when the junction is beyond the model's range
    assert worst.startswith("above ") or float(worst) == pytest.approx(th["cases"]["worst"]["by_ambient"]["required"]["U14"]["tj_c"], abs=0.51)


def test_bp27_and_bp28_carry_the_analysis_value_and_source():
    rows = {}
    for line in (ROOT / "docs" / "board-parameters.md").read_text().splitlines():
        if line.startswith("| BP-"):
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            rows[c[0]] = c
    bp27, bp28 = rows["BP-27"], rows["BP-28"]
    assert "ana-01" in bp27[-1] and "ana-01" in bp28[-1]
    assert "1.12 A" in bp27[2] and "11.4 to 12.6 V" in bp27[2]
    assert bp27[5] == "provisional" and bp28[5] == "verified"               # BP-27 is a lower bound (P12)
    assert "not met in still air" in bp28[2]
    # the headline is the cooling each part needs, not a temperature above the model's range (ana-12 step 1)
    assert "above 175" not in bp28[2] and "-84 C" not in bp28[2]


def test_bp_values_match_the_facts(facts):
    text = (ROOT / "docs" / "board-parameters.md").read_text()
    assert f"{facts['i12_min']} A" in text and f"{facts['i12_typ']} A" in text
    thermal = json.loads((SIM / "thermal.json").read_text())
    assert thermal                                                           # the source file of BP-28 exists and loads
    # BP-28 quotes the cooling each part needs (ana-12 step 9): the film coefficients of the thermal model
    row = next(l for l in text.splitlines() if l.startswith("| BP-28"))
    for ref, key in (("U14", "h_pa"), ("U30", "h_fpga")):
        assert f"{round(thermal['cooling'][ref]['h_required'])}" == facts[key]
        assert f"{facts[key]} (" in row
    assert f"{facts['h_reg_lo']} to {facts['h_reg_hi']} W/m^2 K" in row
