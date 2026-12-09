"""par-19 step 6: the report `analysis/22_runbooks` against its data files and the runbooks."""
import csv
import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "22_runbooks"


def rows(name):
    with open(HERE / name, newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def facts():
    spec = importlib.util.spec_from_file_location("par19_figures", HERE / "figures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main()
    return json.loads((HERE / "build" / "facts.json").read_text())


def test_every_analysis_folder_is_indexed_once():
    folders = sorted(p.name for p in (ROOT / "analysis").iterdir() if p.is_dir() and re.match(r"\d\d_", p.name))
    assert sorted(r["folder"] for r in rows("analyses.csv")) + ["22_runbooks"] == sorted(folders + [])
    assert len(set(r["folder"] for r in rows("analyses.csv"))) == len(rows("analyses.csv"))


def test_headline_counts_follow_the_run_results(facts):
    res = rows("run_results.csv")
    tally = Counter(r["result"] for r in res)
    assert facts["commands"] == len(res) == 86
    assert (facts["passed"], facts["passed_changed"], facts["exit1"]) == (71, 7, 1)
    assert (facts["failed"], facts["failed_fixed"], facts["failed_total"]) == (6, 1, 7)
    assert sum(tally.values()) == facts["commands"]


def test_every_run_command_is_in_its_runbook():
    for r in rows("run_results.csv"):
        text = (ROOT / "analysis" / r["folder"] / "README.md").read_text()
        script = re.findall(r"[\w/.-]+\.(?:py|sh)\b", r["command"])
        assert script, r
        key = script[0].replace("pytest ", "")
        if not (ROOT / key).exists() and r["folder"] == "12_rail_loads":
            # the command was recorded by par-19; ana-01 retired the folder and removed its test file: the runbook says so
            assert Path(key).stem in text and "removed" in text, f"{r['folder']}: {r['command']}"
            continue
        assert key in text or Path(key).name in text, f"{r['folder']}: {r['command']}"


def test_no_runbook_offers_a_gui_command_so_the_deck_says_so(facts):
    assert facts["sims_with_gui"] == 0
    for r in rows("analyses.csv"):
        text = (ROOT / "analysis" / r["folder"] / "README.md").read_text()
        assert "./run --sim-gui" not in text, r["folder"]
        if int(r["simulations"]):
            assert r["gui"].startswith("no ")


def test_every_simulating_analysis_has_a_gap_line():
    gapped = {g["folder"] for g in rows("gaps.csv") if g["kind"] == "No openable LTspice schematic"}
    assert gapped == {r["folder"] for r in rows("analyses.csv") if int(r["simulations"])}


def test_deck_is_written_from_the_facts(facts):
    deck = yaml.safe_load((HERE / "deck.yaml").read_text())
    text = json.dumps(deck)
    assert f"All {facts['commands']} runbook commands" in text
    assert any("how to reproduce" in s["title"].lower() for s in deck["slides"])
