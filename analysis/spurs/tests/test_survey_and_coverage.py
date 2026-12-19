"""Survey, coverage, and hand-over consistency tests for `analysis/spurs/`."""
from __future__ import annotations

import json
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.spurs import inputs as IN
from analysis.spurs import survey as SV
from analysis.spurs import views as VW


def test_committed_survey_and_coverage_match_models():
    doc, meta = SV.build_survey()
    committed_survey = json.loads((HERE / "sim" / "survey.json").read_text())
    assert committed_survey["rows"] == doc["rows"]
    committed_cov = (HERE / "coverage.yaml").read_text()
    assert committed_cov == VW.coverage_yaml(meta)


def test_spurs_handover_exists_and_matches_owner():
    ho = yaml.safe_load((ROOT / "analysis" / "_shared" / "handover" / "spurs.yaml").read_text())
    assert ho["owner"] == "spurs"
    assert set(ho["consumes"]) == {"clocks", "if_adc", "power", "rf_chain", "supply_noise"}
    assert len(ho["quantities"]["spur_table"]["value"]["rows"]) == 18
    plan = ho["quantities"]["frequency_plan"]["value"]
    assert plan["summary"]["rf_2x_hits_total"] > 0 and plan["excluded"]
    assert all(r["frequency_typ_hz"] is not None for r in ho["quantities"]["spur_table"]["value"]["rows"])
    assert len(IN.not_published()) == 7
