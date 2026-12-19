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


def test_committed_procedure_equals_the_rendering_and_is_marked_generated():
    doc, _, _ = SV.build_survey()
    text = (ROOT / VW.PROCEDURE_PATH).read_text()
    assert text == VW.render_procedure(doc)
    assert text.startswith("<!-- GENERATED, DO NOT EDIT. Generator: analysis/bringup/views.py")
    tail = text.split("## 6. verify_on_bringup", 1)[1]
    assert "empty" in tail and "- " not in tail.replace("(empty: the checklist and the finding dispositions are filled by Step 5 of the plan, not by this analysis.)", "")


def test_the_procedure_is_listed_as_data_of_the_freshness_manifest_with_the_four_handovers_and_the_board_as_inputs():
    cfg = yaml.safe_load((HERE / "freshness.yaml").read_text())
    assert "../../docs/bringup-procedure.md" in cfg["data"]
    for want in ("power", "sequencing", "clocks", "digital_io"):
        assert f"../_shared/handover/{want}.yaml" in cfg["inputs"]
    assert "../../kicad/fmcw3.kicad_pcb" in cfg["inputs"]
