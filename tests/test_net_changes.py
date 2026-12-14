"""par-22 step 3: the net diff of the upstream 2-RX schematic against kicad/, matched to decisions.yaml."""
import copy
import importlib.util
import shutil
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("net_changes", ROOT / "analysis/13_parts_final/net_changes.py")
nc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nc)

needs_cli = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not available")


def comp(value="1k", footprint="fp", part="R", fields=None, props=None):
    return {"value": value, "footprint": footprint, "part": part,
            "fields": fields or {}, "props": props or {}}


def test_diff_kinds():
    up = {"R1": comp(), "R2": comp(), "R3": comp(), "C1": comp(fields={"MPN": "a"})}
    cur = {"R1": comp(value="2k"), "R3": comp(), "R4": comp(), "C1": comp(fields={"MPN": "b", "LCSC": "C1"})}
    rows = {r["ref"]: r for r in nc.diff(up, cur)}
    assert rows["R1"]["kind"] == "changed" and rows["R1"]["what"] == "value"
    assert rows["R2"]["kind"] == "removed"
    assert rows["R4"]["kind"] == "added"
    assert rows["C1"]["kind"] == "fields" and rows["C1"]["field_names"] == "LCSC;MPN"
    assert "R3" not in rows


DECISIONS = {"items": [
    {"id": 1, "key": "a", "board_change": "New footprint", "refs": {"2rx": ["R1"]}},
    {"id": 2, "key": "b", "board_change": "No board change", "refs": {"2rx": ["R9"]}},
    {"id": 3, "key": "c", "board_change": "Part number only", "refs": {"2rx": ["C1"]}},
]}


def test_match_ok():
    rows = nc.diff({"R1": comp(), "C1": comp()}, {"R1": comp(value="2k"), "C1": comp(fields={"MPN": "x"})})
    rows, errors = nc.match(rows, DECISIONS)
    assert errors == []
    assert rows[0]["items"] == [3] or rows[0]["items"] == [1]


def test_change_without_decision_fails():
    rows = nc.diff({"R5": comp(), "C1": comp()}, {"R5": comp(value="2k"), "C1": comp(fields={"MPN": "x"})})
    _, errors = nc.match(rows, DECISIONS)
    assert any("change with no decision: R5" in e for e in errors)
    assert any("item 1" in e for e in errors)  # R1 never changed: decision with no change


def test_decision_without_change_fails():
    rows = nc.diff({"R1": comp()}, {"R1": comp(value="2k")})
    _, errors = nc.match(rows, DECISIONS)
    assert not any("change with no decision" in e for e in errors)
    assert any("decision with no change: item 3" in e for e in errors)
    assert not any("item 2" in e for e in errors)  # "No board change" claims nothing


@needs_cli
def test_build_matches_decisions():
    rows, errors = nc.net_changes()
    assert errors == []
    structural = {r["ref"]: r for r in rows if r["kind"] != "fields"}
    # headline changes against upstream 5fba6a3
    assert structural["U12"]["now"].startswith("YAT-3A+")
    assert structural["U21"]["kind"] == "changed"
    assert {"L5", "L6", "L7", "SW1", "SW2", "R19", "C308", "C309", "R306", "R307"} <= set(structural)
    assert structural["R19"]["kind"] == "removed" and structural["C308"]["kind"] == "added"
    fields = [r for r in rows if r["kind"] == "fields"]
    assert len(fields) > 100  # par-04 MPN, DigiKey and LCSC fields: one summary row in the deck


@needs_cli
def test_removing_a_decision_item_fails_the_build(tmp_path):
    data = yaml.safe_load(nc.DECISIONS.read_text())
    data["net_change_decisions"] = []
    p = tmp_path / "decisions.yaml"
    p.write_text(yaml.safe_dump(data))
    _, errors = nc.net_changes(p)
    assert any("SW1" in e for e in errors)
