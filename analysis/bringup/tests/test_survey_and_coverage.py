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


def test_the_cards_are_generated_current_and_every_coverage_row_is_on_a_card():
    """The tracked generator `gen_cards.py --check` fails when the committed cards differ from its output or a coverage row is on no card."""
    import subprocess
    r = subprocess.run([sys.executable, str(HERE / "gen_cards.py"), "--check"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr


def test_every_stage_has_a_safety_row_against_the_sequencing_rule_and_a_current_row_of_its_own():
    doc, _, _ = SV.build_survey()
    for st in doc["stages"]["stages"]:
        sid = st["id"].lower()
        safety, current = doc["rows"][f"bru03_stage_{sid}"], doc["rows"][f"bru03_current_{sid}"]
        if st["running"]:
            assert safety["limit"] == 0.0 and safety["limit_type"] == "max" and (safety["status"] == "Meets") == (st["seq_verdict"] == "safe")
        else:
            assert safety["limit"] is None and safety["status"] == "Information"      # nothing connected: no entry or removal to judge, so no rule applies
        assert current["limit"] == doc["stages"]["stages"][0]["current"]["goal_a"] and current["status"] == "Meets"
    rails = [r for r in doc["rows"].values() if r.get("cls") == "rail" and not r.get("tp_row")]
    tps = {r["net"]: r for r in doc["rows"].values() if r.get("tp_row")}
    assert len(rails) == len(tps) == 11 and all(r["status"] == "Gap" and r["out_of_range"] and r["finding"] == "BU1" for r in tps.values())    # Rule 9 shows on the rail's own row


def test_every_row_has_the_status_that_tools_coverage_computes():
    """The deck and cards show the status tools/coverage.py computes from a row's limit alone; the survey says the same for every row (a condition that
    is not the row's limit is a row of its own with its own limit)."""
    import copy
    sys.path.insert(0, str(ROOT / "tools"))
    import evaluations as EV
    cov = EV.load_coverage(ROOT, "bringup")
    survey = json.loads((HERE / "sim" / "survey.json").read_text())["rows"]
    res = EV.COV.Resolver(HERE)
    rows = EV._rows(cov)
    assert {r["id"] for r in rows} == set(survey)
    for row in rows:
        r = EV.COV.Row(str(row["id"]), copy.deepcopy(row))
        EV.COV._numbers(r, res, [], [], [], {}, None, HERE)
        assert r.status == survey[row["id"]]["status"], (row["id"], r.status, survey[row["id"]]["status"])
    # the conditions behind the old mismatches are rows of their own
    assert any(k.endswith("_boarddiff") for k in survey) and any(k.endswith("_passive") for k in survey) and any(k.endswith("_screened") for k in survey)
