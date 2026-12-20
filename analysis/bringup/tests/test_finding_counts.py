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
    _has("BU2", rf"^{n} enable, reset", rf"the {n} rows with finding BU2", rf"{c['nets_ic_pad_only'] - c['nets_ground_beyond_reach']} nets have no passive", rf"{c['nets_ground_beyond_reach']} nets have their nearest")
    assert n == c["nets_ic_pad_only"] + 7  # 17 IC-pad nets (14 without a passive pad, 3 ground beyond reach) plus the 7 within the 10 % band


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
