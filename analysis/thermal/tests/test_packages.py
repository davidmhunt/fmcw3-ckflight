"""brd-02 step 2: thermal resistance of every heat-making part, with its page, board and source kind.

Expected numbers are typed here from the sheets (PDF page in the comment), not read from the model.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.thermal.models import inputs as I  # noqa: E402
from analysis.thermal.models import packages as PK  # noqa: E402


@pytest.fixture(scope="module")
def rows():
    return PK.build(I.load())


def _manifest():
    return yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]


def test_every_sheet_is_a_manifest_id_and_every_page_an_integer():
    ids = {e["id"] for e in _manifest()}
    assert PK.TABLE.problems(ids) == []


def test_table_numbers_are_on_their_cited_pdf_page():
    errs = PK.TABLE.verify_pdf_tables(_manifest(), require_pdfs=False)
    assert errs == []


@pytest.mark.parametrize("ref,ja,jc,jb,tj", [
    ("U30", 18.2, 3.34, 6.9, 100.0),      # UG475 Table 5-1 p310 FTG256 XC7A100T; DS181 p3 industrial
    ("U9", 79.3, 19.2, 49.0, 125.0),      # TRF37A73 p4 DSG
    ("U17", 107.8, 52.4, 23.3, 150.0),    # LMR51420 p5 DDC
    ("U20", 193.4, 102.1, 45.8, 125.0),   # LP5907 p5 DBV
    ("U22", 40.0, 4.0, None, 125.0),      # LD39200 p5 DFN8
    ("U25", 55.0, 10.0, None, 125.0),     # LD39200 p5 DFN6
    ("U29", 26.5, 8.7, None, 150.0),      # ADL5802 p5
    ("U33", 37.66, 8.39, None, 125.0),    # FT2232H p49 FT2232HL
    ("U14", None, 17.0, None, 170.0),     # QPA9501 p2
])
def test_sheet_numbers_of_the_main_heat_makers(rows, ref, ja, jc, jb, tj):
    r = rows[ref]
    for key, want in (("theta_ja", ja), ("theta_jc", jc), ("theta_jb", jb)):
        if want is None:
            assert r[key] is None, (ref, key)
        else:
            assert r[key]["c_per_w"] == pytest.approx(want), (ref, key)
    assert r["tj_limit"]["c"] == pytest.approx(tj)


def test_u30_is_taken_at_its_mpn_and_the_grade_is_stated(rows):
    r = rows["U30"]
    g = r["grade"]
    assert r["mpn"] == "XC7A100T-1FTG256I" and g["value_field"].endswith("C")
    assert g["grade_applied"] == "I" and g["tj_limit_c"] == 100.0 and g["tj_limit_c_if_commercial"] == 85.0
    assert r["tj_limit"]["c"] == g["tj_limit_c"]
    # the corners.yaml bound the rest of the directive tests against is the same number
    assert yaml.safe_load((ROOT / "analysis/_shared/corners.yaml").read_text())["thermal"]["fpga_tj_max_c"] == g["tj_limit_c"]
    assert "JEDEC" in r["test_board"]


def test_every_heat_making_part_has_a_row(rows):
    inp = I.load()
    want = {k for k, v in inp["parts"].items() if v["heat"] in ("published", "flagged_no_row", "flagged_unknown")}
    assert set(rows) == want and len(rows) == 70 + 11 + 1
    # the whole set carries heat class and ref
    assert all(rows[k]["heat"] == inp["parts"][k]["heat"] for k in rows)


def test_each_row_has_page_board_and_source_kind(rows):
    for ref, r in rows.items():
        assert r["test_board"], ref
        for key in ("theta_ja", "theta_jc", "theta_jb"):
            t = r[key]
            if t is not None:
                assert isinstance(t["page"], int) and t["page"] >= 1, (ref, key)
                assert t["source_kind"] in ("table", "derived"), (ref, key)
                assert t["sheet"], (ref, key)
        if r["tj_limit"]:
            assert isinstance(r["tj_limit"]["page"], int) and r["tj_limit"]["kind"] in ("operating", "absolute", "channel", "ambient_only"), ref


def test_physical_sense_of_thermal_resistances(rows):
    for ref, r in rows.items():
        ja, jc, jb = (r[k]["c_per_w"] if r[k] else None for k in ("theta_ja", "theta_jc", "theta_jb"))
        if ja is not None:
            assert 10 < ja < 300, (ref, ja)           # no IC here is below 10 or above 300 C/W on its own board
        if ja is not None and jc is not None and r["jc_to"] == "pad":
            assert jc <= ja, (ref, jc, ja)             # a pad term cannot exceed the whole path
        if ja is not None and jb is not None:
            assert jb <= ja, (ref, jb, ja)
        if r["package_term"]:
            assert r["package_term"]["c_per_w"] > 0, ref


def test_package_term_rule(rows):
    # pad with a junction-to-pad term: that term; no pad: theta JB; only theta JA: none and a flag
    assert rows["U9"]["package_term"]["basis"] == "theta_jc_pad" and rows["U9"]["package_term"]["c_per_w"] == pytest.approx(19.2)
    assert rows["U17"]["package_term"]["basis"] == "theta_jb" and rows["U17"]["package_term"]["c_per_w"] == pytest.approx(23.3)
    assert rows["U30"]["package_term"]["basis"] == "theta_jb" and rows["U30"]["package_term"]["c_per_w"] == pytest.approx(6.9)
    for ref in ("U1", "U8", "U45", "U33"):
        assert rows[ref]["package_term"] is None and rows[ref]["flag"], ref


def test_parts_whose_sheet_gives_no_thermal_resistance_are_flagged(rows):
    for ref in ("U11", "U16", "U32", "U40", "U6", "Y2", "U12", "U3", "R25", "D3", "L5", "FB4"):
        r = rows[ref]
        assert r["theta_ja"] is None and r["theta_jc"] is None and r["theta_jb"] is None, ref
        assert r["flag"] and r["flags"], ref
    # the sheet's own TJ = TA statement is kept, not turned into a number
    assert rows["U50"]["tj_equals_local_by_sheet"] and rows["U50"]["package_term"] is None and not rows["U50"]["flag"]


def test_hmc431_term_is_derived_and_says_the_sheet_disagrees(rows):
    t = rows["U10"]["theta_jc"]
    assert t["source_kind"] == "derived" and t["c_per_w"] == pytest.approx(1 / 6.28e-3, abs=0.1)
    assert "does not match" in t["what"]


def test_pa_row_keeps_the_open_coupling_and_the_part_mismatch(rows):
    n = rows["U14"]["note"]
    assert "not fed back" in n and "TQP5525" in n
    assert "SOT-23-5" in rows["U21"]["note"]
