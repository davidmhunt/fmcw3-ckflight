"""Tests of parts/final_parts.py (par-13): the --check failures on a fixture, the real record, archive routing."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "parts"))
sys.path.insert(0, str(ROOT / "tools"))
import build_report as br  # noqa: E402
import final_parts as fp  # noqa: E402

MANIFEST = {"ds-a", "ds-b"}


def row(**kw):
    base = {c: "" for c in fp.COLUMNS}
    base.update(board="2rx", refs="U1", role="role", original_mpn="A", chosen_mpn="A", change="none",
                route="jlc-stock", status="applied", fitted="yes", lcsc="C1")
    base.update(kw)
    return base


def run(rows, inventory=(), placed=None):
    return fp.check(rows, list(inventory), MANIFEST, lambda c: True, placed)


def test_good_fixture_passes():
    rows = [row(), row(refs="U2", change="fields", reason="why", evidence="ds-a p.3")]
    assert run(rows, placed={"2rx": {"U1": False, "U2": False}}) == []


def test_unknown_manifest_id():
    rows = [row(change="fields", reason="why", evidence="ds-a p.3; nope p.1")]
    probs = run(rows)
    assert len(probs) == 1 and "'nope'" in probs[0]


def test_changed_row_citing_pdfs_needs_a_page():
    def go(evidence):
        return fp.check([row(change="fields", reason="why", evidence=evidence)], [], MANIFEST,
                        lambda c: True, None, pdf_ids={"ds-a"})
    probs = go("ds-a; ds-b")
    assert len(probs) == 1 and "no page" in probs[0]
    assert go("ds-a p.2; ds-b") == []
    assert go("ds-b") == []          # a data file has no pages


def test_ref_in_no_row():
    probs = run([row()], placed={"2rx": {"U1": False, "U9": False}})
    assert any("2rx U9" in p and "no row" in p for p in probs)


def test_ref_in_two_rows():
    probs = run([row(), row(role="other")], placed={"2rx": {"U1": False}})
    assert any("2rx U1" in p and "2 rows" in p for p in probs)


def test_change_without_reason_or_evidence():
    probs = run([row(change="design", evidence="ds-a")])
    assert len(probs) == 1 and "no reason" in probs[0]
    probs = run([row(change="design", reason="why")])
    assert len(probs) == 1 and "no evidence" in probs[0]


def test_library_row_without_inventory():
    rows = [row(route="jlc-library", lcsc="C77")]
    assert any("no inventory row" in p for p in run(rows))
    inv = [{"mpn": "A", "lcsc": "C77", "qty": "3", "date": "", "held": "jlc-library", "for": "x"}]
    assert run(rows, inv) == []


CHIPS = {"boards": ["Both", "2-RX"], "board_change": ["Part number only"], "route": ["JLC stock"]}


def item(n, refs, **kw):
    base = {"id": n, "key": f"k{n}", "title": "t", "reason": "r", "page": 1, "boards": "Both",
            "board_change": "Part number only", "route": "JLC stock", "refs": refs, "status": "decided",
            "decided": ["2026-11-24 par-03"], "summary": {"rows": [["Change", "x"]], "sources": []},
            "schematic": {"figure": "f"}, "slides": [{"type": "figure", "role": "options"}],
            "followups": [], "sources": ["ds-a p.3"]}
    base.update(kw)
    return base


def items_problems(items, rows, pdf_ids=frozenset({"ds-a"})):
    return fp.check_items({"chips": CHIPS, "items": items}, rows, MANIFEST, set(pdf_ids))


def changed(refs, board="2rx", **kw):
    return row(refs=refs, board=board, change="fields", reason="why", evidence="ds-a p.1", **kw)


def test_items_good_fixture():
    rows = [changed("U1;U2"), changed("U3"), row(refs="U9")]
    items = [item(1, {"2rx": ["U1", "U2"]}), item(2, {"2rx": ["U3", "U9"]})]
    assert items_problems(items, rows) == []


def test_changed_row_in_no_item_or_two_items():
    rows = [changed("U1"), changed("U2")]
    probs = items_problems([item(1, {"2rx": ["U1"]})], rows)
    assert len(probs) == 1 and "U2" in probs[0] and "in no item" in probs[0]
    probs = items_problems([item(1, {"2rx": ["U1", "U2"]}), item(2, {"2rx": ["U2"]})], rows)
    assert len(probs) == 1 and "in 2 items (1, 2)" in probs[0]


def test_changed_row_only_partly_named():
    probs = items_problems([item(1, {"2rx": ["U1"]})], [changed("U1;U2")])
    assert len(probs) == 1 and "only part of the row (not U2)" in probs[0]


def test_unchanged_row_may_be_in_no_item_or_two():
    rows = [row(refs="U1")]
    assert items_problems([item(1, {"2rx": ["U1"]}), item(2, {"2rx": ["U1"]})], rows) == []
    assert items_problems([item(1, {})], rows) == []


def test_item_names_ref_without_row_on_that_board():
    rows = [changed("U1")]
    probs = items_problems([item(1, {"2rx": ["U1", "U7"], "1rx": ["U1"]})], rows)
    assert any("2rx U7" in p and "no row" in p for p in probs)
    assert any("1rx U1" in p and "no row" in p for p in probs)


def test_item_needs_summary_schematic_and_analysis_slide():
    bad = item(1, {}, slides=[{"role": "map"}], summary={})
    del bad["schematic"]
    probs = items_problems([bad], [row()])
    assert any("no schematic" in p for p in probs)
    assert any("no options or analysis slide" in p for p in probs)
    assert any("summary has no rows" in p for p in probs)
    ok = item(1, {}, no_schematic="a board-level decision")
    del ok["schematic"]
    assert items_problems([ok], [row()]) == []


def test_chip_labels_and_ids_are_checked():
    probs = items_problems([item(1, {}, route="Mailed")], [row()])
    assert any("route 'Mailed'" in p for p in probs)
    probs = items_problems([item(2, {})], [row()])
    assert any("item ids" in p for p in probs)


def test_followup_needs_its_fields():
    fu = {"id": "fu-1", "slide_title": "s", "outline": "o", "closes_short": "c", "issue": "i", "known": "k",
          "closes": "c", "decision": "d", "sources": ["ds-a p.1"]}
    assert items_problems([item(1, {}, followups=[fu])], [row()]) == []
    probs = items_problems([item(1, {}, followups=[{**fu, "decision": ""}])], [row()])
    assert len(probs) == 1 and "missing 'decision'" in probs[0]
    probs = items_problems([item(1, {}, followups=[fu, dict(fu)])], [row()])
    assert any("id used twice" in p for p in probs)


def test_sources_are_manifest_ids_with_pages_or_repo_files():
    def one(src):
        return items_problems([item(1, {}, sources=[src])], [row()])
    assert one("ds-a p.3") == [] and one("ds-b") == [] and one("parts/final_parts.csv (CON2 row)") == []
    assert one("parts") == []                       # a folder
    assert any("needs a page" in p for p in one("ds-a"))
    assert any("takes no page" in p for p in one("parts/final_parts.csv p.2"))
    assert any("neither a manifest id" in p for p in one("no/such/file.md"))
    assert any("is not 'id p.N'" in p for p in one("par-03 report"))      # free text is not a source


def test_real_register_covers_every_changed_row():
    pytest.importorskip("yaml")
    data = fp.load_decisions()
    rows = fp.load_parts()
    assert fp.check_items(data, rows, fp.manifest_ids(), fp.manifest_pdf_ids()) == []
    assert [it["id"] for it in data["items"]] == list(range(1, 19))
    assert sum(len(it["followups"]) for it in data["items"]) >= 15
    # dropping an item leaves its changed rows in no item
    data["items"] = [it for it in data["items"] if it["key"] != "fb4"]
    probs = fp.check_items(data, rows, fp.manifest_ids(), fp.manifest_pdf_ids())
    assert any("FB4" in p and "in no item" in p for p in probs)


def test_real_files_pass(tmp_path, capsys):
    pytest.importorskip("yaml")
    rc = fp.main(["--check", "--offline", "--build", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "final parts record is consistent" in out


def test_archive_key_routes_output(tmp_path):
    a = tmp_path / "01_old"
    a.mkdir()
    (a / "deck.yaml").write_text("archive: true\nslides: []\n")
    b = tmp_path / "02_new"
    b.mkdir()
    (b / "deck.yaml").write_text("slides: []\n")
    out = tmp_path / "reports"
    assert br.is_archived(a) and not br.is_archived(b)
    assert br.output_dir(a, out) == out / "archive"
    assert br.output_dir(b, out) == out
