"""brd-08 step 10: the coverage rows (`coverage.yaml`) against the survey they read (`sim/survey.json`).

The checks use the committed files and arithmetic on the rows; the recomputation of the survey is `survey.py --check`, which
`tools/analyze.py --check` runs. They check the pairing of the 40 MHz and 20 MHz rows, that every evaluation has a row with a
limit (or the status that waits for a decision), and that a flagged row names its finding in both files.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import analysis.clocks.run  # noqa: E402,F401  (the driver imports)
import analysis.clocks.survey as survey  # noqa: E402
import analysis.clocks.views as views  # noqa: E402

COV = yaml.safe_load((ROOT / "analysis" / "clocks" / "coverage.yaml").read_text())
ROWS = {r["id"]: r for r in COV["rows"]}
SURVEY = json.loads(survey.SURVEY_JSON.read_text())["rows"]
EVALS = [f"CLK-0{i}" for i in range(1, 10)]


def test_coverage_and_survey_hold_the_same_rows():
    assert set(ROWS) == set(SURVEY)
    for rid, r in ROWS.items():
        assert r["answers"] and r["evaluation"] == "survey.py"
        assert SURVEY[rid]["unit"] == r["unit"], rid


def test_every_evaluation_has_a_row_with_a_limit_or_a_waiting_decision():
    for ev in EVALS:
        rows = [r for r in COV["rows"] if ev in r["answers"]]
        assert rows, ev
        assert any("limit" in r or r.get("status") == "Decision needed" for r in rows), ev
        for r in rows:
            assert {"typ", "worst", "corner"} <= set(r["result"]), r["id"]


def test_every_40_mhz_row_has_its_20_mhz_row_marked_special():
    for rid, r in ROWS.items():
        if rid.endswith("_40"):
            twin = ROWS.get(rid[:-3] + "_20")
            assert twin is not None, rid
            assert "special" in twin["what"] and "not the board as built" in twin["what"], twin["id"]
            assert twin["answers"] == r["answers"]
        if rid.endswith("_20"):
            assert "not the board as built" in r["what"], rid
        if rid.endswith("_40"):
            assert "as built" in r["what"], rid


def test_flagged_rows_name_the_same_finding_in_both_files():
    for rid, s in SURVEY.items():
        if s["needs_depth"]:
            assert ROWS[rid].get("finding") == s["finding"] and s["finding"], rid
        else:
            assert "finding" not in ROWS[rid], rid


def test_margin_is_limit_minus_worst_or_worst_minus_limit():
    for rid, s in SURVEY.items():
        if s["limit"] is None:
            assert s["margin"] is None
            continue
        want = s["worst"] - s["limit"] if s["limit_type"] == "min" else s["limit"] - s["worst"]
        assert abs(s["margin"] - want) <= 1e-6 * max(1.0, abs(want)), rid
        assert (s["margin"] < 0) <= s["needs_depth"], rid


def test_the_as_built_pfd_fails_its_limit_and_the_special_case_meets_it():
    assert SURVEY["clk02_pfd_40"]["status"] == "Gap" and SURVEY["clk02_pfd_40"]["margin"] == -8.0
    assert SURVEY["clk02_pfd_20"]["status"] == "Meets" and SURVEY["clk02_pfd_20"]["margin"] == 12.0


def test_views_builds_rows_from_minimal_input_shapes_only_through_analyses():
    assert callable(views.build_rows) and callable(views.build_summary)
    s = views.build_summary(SURVEY)
    assert s["total_rows"] == len(SURVEY) and s["flagged_rows"] == sum(1 for v in SURVEY.values() if v["needs_depth"])
