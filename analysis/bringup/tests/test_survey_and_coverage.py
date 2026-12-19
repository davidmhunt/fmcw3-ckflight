"""Survey and coverage consistency of `analysis/bringup/`."""
from __future__ import annotations

import json
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.bringup import survey as SV
from analysis.bringup import views as VW


def test_committed_survey_and_coverage_match_models():
    doc, meta, subject = SV.build_survey()
    assert json.loads((HERE / "sim" / "survey.json").read_text())["rows"] == doc["rows"]
    assert (HERE / "coverage.yaml").read_text() == VW.coverage_yaml(meta, subject)


def test_every_flagged_row_carries_a_finding_of_the_register():
    doc, _, _ = SV.build_survey()
    ids = {f["id"] for f in yaml.safe_load((ROOT / "spec" / "findings.yaml").read_text())["findings"]}
    flagged = [r for r in doc["rows"].values() if r["needs_depth"]]
    assert flagged and all(r["finding"] in ids and r["finding"].startswith("BU") for r in flagged)


def test_every_net_of_the_subject_is_one_row_or_excluded():
    doc, meta, subject = SV.build_survey()
    row_nets = [n for m in meta for n in m["nets"]]
    assert len(row_nets) == len(set(row_nets))
    assert set(row_nets) | {x["net"] for x in subject["excluded"]} == set(subject["nets"]) | {x["net"] for x in subject["excluded"]}
    assert doc["counts"]["nets_in_rows"] == len(row_nets) == len(subject["nets"]) and doc["counts"]["nets_covered"] <= len(row_nets)


def test_no_handover_is_published_for_bringup():
    assert not (ROOT / "analysis" / "_shared" / "handover" / "bringup.yaml").exists()
