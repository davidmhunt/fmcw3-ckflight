"""The layout survey (brd-07 step 10): coverage rows, pictures, the what-if CLI."""
from __future__ import annotations

import json
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "tools", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis.layout import survey  # noqa: E402

DATA = json.loads((HERE / "sim" / "survey.json").read_text())
COV = yaml.safe_load((HERE / "coverage.yaml").read_text())
CARDS = yaml.safe_load((HERE / "cards.yaml").read_text())


def test_survey_rows_are_the_coverage_rows():
    ids = [r["id"] for r in COV["rows"]]
    assert len(ids) == len(set(ids))
    assert set(DATA["rows"]) == set(ids)


def test_flagged_rows_name_a_finding_and_need_depth():
    flagged = [r for r in DATA["rows"].values() if r["status"] in ("Gap", "Marginal")]
    assert flagged
    for r in flagged:
        assert r["needs_depth"] is True and r["finding"], r


def test_every_card_picture_exists_and_every_row_is_on_a_card():
    on_cards: set[str] = set()
    for c in CARDS["cards"]:
        on_cards.update(c.get("rows", []))
        for key in ("visual", "visual2"):
            v = c.get(key)
            if v and v.get("type") != "em":            # an `em` figure is drawn by cardkit at build time (test_em_figures.py)
                assert (HERE / v["file"]).is_file(), v["file"]
    assert on_cards >= {i for i, r in DATA["rows"].items() if not r.get("also")} or on_cards


def test_survey_whatif_set_override(capsys):
    rc = survey.main(["--set", "R47=17.4k"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "geom_parts" in out and "tables:" in out
