"""Counts written into the BU finding text equal the committed survey (a changed survey fails here until the text is updated)."""
from __future__ import annotations

import json
import pathlib
import re

import yaml

HERE = pathlib.Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
DOC = json.loads((HERE / "sim" / "survey.json").read_text())
FINDINGS = {f["id"]: f for f in yaml.safe_load((ROOT / "spec" / "findings.yaml").read_text())["findings"]}


def _text(fid: str) -> str:
    f = FINDINGS[fid]
    return " ".join(str(f.get(k, "")) for k in ("what", "evidence")).replace("\n", " ")


def _rows(fid: str) -> int:
    return sum(1 for r in DOC["rows"].values() if r["finding"] == fid)


def _has(fid: str, *phrases: str) -> None:
    t = _text(fid)
    for p in phrases:
        assert re.search(p, t), (fid, p)


def test_bu1_rail_and_net_counts():
    c = DOC["counts"]
    _has("BU1", rf"all {c['rails']} rails", rf"{c['dedicated_test_points_in_board']} dedicated test points\s+on the\s+{c['nets_covered']} nets", rf"each of the {c['rails']} rails")
    assert c["rails_without_dedicated_tp"] == c["rails"]


def test_bu2_counts():
    c = DOC["counts"]
    n = _rows("BU2")
    _has("BU2", rf"^{n} enable, reset", rf"the {n} rows with finding BU2", rf"{c['nets_ic_pad_only']} nets have no passive", rf"{c['nets_ground_beyond_reach']} nets have their nearest")
    assert n == c["nets_ic_pad_only"] + c["nets_ground_beyond_reach"] + 7  # IC-pad nets, ground beyond reach, and the 7 within the 10 % band


def test_bu3_counts():
    c = DOC["counts"]
    _has("BU3", rf"^The board file is behind the schematic: {c['parts_no_geometry']} parts", rf"has {c['parts_no_geometry']} parts the board file does not", rf"{c['nets_board_differs']} nets are joined differently")
    assert len(DOC["board_gaps"]["no_geometry"]) == c["parts_no_geometry"]


def test_bu4_to_bu7_state_counts():
    iso = DOC["isolation"]
    n, built = iso["n_sequencing_states"], len(iso["built_states"])
    _has("BU4", rf"exactly {built}\s+of its {n} states", rf"0 of the {built} states are judged safe", rf"all {len(iso['all_rails'])} rails|{len(iso['all_rails'])} rails")
    _has("BU5", rf"every one of the {len(iso['all_rails'])} rails", rf"has the same {len(iso['all_rails'])} rails on")


def test_bu9_bu10_counts():
    b = DOC["bench"]["counts"]
    _has("BU9", rf"{b['rf_points_with_access']} of the {b['rf_points']}|{b['rf_points_without_access']} of the {b['rf_points']}", rf"the {_rows('BU9')} rows with finding BU9",
         rf"{b['rf_points_with_access']} points have access today", rf"{b['rf_points_without_access']} do not", rf"{len(b['connector_footprints'])} connector")
    _has("BU10", rf"Of the {b['measurements']} bench", rf"{b['with_access']} can be taken", rf"{b['without_access']} name at least one net", rf"{b['not_stated']} name no net",
         rf"the {_rows('BU10')} rows with finding BU10 and the {_rows('BU9') - b['rf_points_without_access']} with BU9")
    ms = DOC["bench"]["measurements"]
    assert len(ms) == b["measurements"]


def test_bu6_bu7_bu8_counts_and_stage_verdicts():
    """The stage verdicts written into BU7 and the option counts written into BU6 equal the committed survey."""
    stg = DOC["stages"]["stages"]
    b = DOC["rows"]["bru02_option_b"]                                       # the option row carries its states and counts
    nj = sorted(len(x["rails_on"]) for x in b["states"] if x["seq_verdict"] == "not judged")          # the two single-side states: RF/PA side and digital side
    _has("BU6", rf"One break on the 12 V node", rf"Digital side only: {nj[1]} rails on", rf"RF/PA side only: {nj[0]} rails on")
    assert [s["state"] for s in stg] == ["off", "D1", "D2", "D3", "D3A", "D3AR", "D3ARP"]
    assert b["counts"]["not judged"] == 2                                  # BU6: the two single-side states
    rf = next(x for x in b["states"] if x["seq_verdict"] == "not judged" and x["seq_nearest"] == "D0P")
    assert rf["seq_nearest_verdict"] == "unsafe"                           # BU6: the nearest state of the RF/PA side is unsafe by the enter, sit and leave rule, not "not screened"
    _has("BU6", r"D0P, judged `unsafe` under the enter, sit and leave rule \(entering n/a, sitting not screened, leaving unsafe by P27\)", r"D0P, is judged unsafe: leaving it by a 12 V removal is unsafe, P27")
    assert "D0P, `not screened`" not in _text("BU6") and "D0P, is not screened" not in _text("BU6")
    ph = {s["id"]: s["seq_phases"] for s in stg}
    assert ph["S1"] == {"enter": "n/a", "sit": "safe", "leave": "not screened"} and ph["S2"] == {"enter": "n/a", "sit": "safe", "leave": "unsafe"}
    assert all(ph[f"S{i}"]["sit"] == "unsafe" for i in (3, 4, 5)) and ph["S6"]["enter"] == "unsafe" and ph["S6"]["leave"] == "unsafe"
    for s in stg[1:]:                                       # BU7 names each partial stage with its state, and the phases of S1 to S5 as the survey has them
        order = ", ".join(s["seq_phases"][p] for p in ("enter", "sit", "leave"))
        _has("BU7", rf"{s['id']} {s['state']} " + (re.escape(order) if s["id"] in ("S1", "S2") else ""))
    assert {s["id"] for s in stg if s["seq_verdict"] != "safe"} == {f"S{i}" for i in range(1, 7)}
    assert _rows("BU7") == 5 and _rows("BU4") == 2                         # S1..S5 carry BU7 (the as-built ramp S6 and its current row carry BU4)
    _has("BU8", rf"{len(DOC['stages']['gaps'])} values|Three values", rf"S3 to S5 have the same limit as S2")
    assert DOC["rows"]["bru03_gaps"]["finding"] == "BU8" and len(DOC["stages"]["gaps"]) == 3
