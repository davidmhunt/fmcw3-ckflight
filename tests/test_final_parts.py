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
    assert [it["id"] for it in data["items"]] == list(range(1, 20))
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


ADIR = ROOT / "analysis/13_parts_final"
TEMPLATE = ROOT / "reports/templates/CPSL@Duke_Template.pptx"


def committed_deck():
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load((ADIR / "deck.yaml").read_text()), fp.load_decisions()


def item_no(slide):
    head = slide.get("title", "").split(". ", 1)[0]
    return int(head) if head.isdigit() else None


def test_register_keeps_every_followup_with_its_decision_and_closing():
    """par-22: the deck is the review of changes (a slide per change, risks and actions on one slide); each follow-up
    stays in the register with its decision and where it closes, and the report prints them in full."""
    _, dec = committed_deck()
    ids = []
    for it in dec["items"]:
        for fu in it["followups"]:
            ids.append(fu["id"])
            assert fu["outline"] and fu["decision"] and fu["closes"] and fu["closes_short"], fu["id"]
    assert len(ids) == len(set(ids))


def test_deck_every_change_has_a_slide_and_every_item_stays_in_the_register_in_full():
    """par-22: each change of the 2-RX board has one slide tagged "Change N"; the shelved items are on one backup slide
    and have no slide of their own. Every item keeps its summary, schematic (or the reason) and sources in the
    register, which the report prints in full. No slide cap (the user, 2026-12-08)."""
    data, dec = committed_deck()
    shelved_ids = {it["id"] for it in dec["items"] if it.get("shelved")}
    assert shelved_ids == set(dec["shelved_items"])
    changes = [s for s in data["slides"] if str(s.get("tag", "")).startswith("Change ")]
    assert [s["tag"] for s in changes] == [f"Change {k}" for k in range(1, len(changes) + 1)]
    assert {s["change"] for s in changes} == set(dec["review"]["changes"])
    shelved_slide = [s for s in data["slides"] if s["title"].startswith("The 1-RX items, shelved")]
    assert len(shelved_slide) == 1 and {int(r[0]) for r in shelved_slide[0]["rows"]} == shelved_ids
    for it in dec["items"]:
        assert it.get("summary"), it["id"]
        if not it.get("schematic"):
            assert it.get("no_schematic"), it["id"]
        assert it.get("sources"), f"item {it['id']}: no sources"


def test_committed_deck_builds_on_the_template_and_passes_the_overflow_check(tmp_path):
    pytest.importorskip("pptx")
    data, _ = committed_deck()
    build = ADIR / "build"
    if not TEMPLATE.is_file() or not (build / "figures.json").is_file():
        pytest.skip("needs the template file and a build of figures.py")
    assert data["template"]
    assert br.check_deck(data["slides"], build, TEMPLATE) == []
    from pptx import Presentation
    out = tmp_path / "t.pptx"
    br.build_pptx(data["slides"], build, out, TEMPLATE)
    prs = Presentation(str(out))
    assert len(prs.slides) >= len(data["slides"])
    assert {s.slide_layout.name for s in list(prs.slides)[1:]} == {"Body slide Type 1"}


def test_other_decks_carry_no_template_key():
    """A deck without `template:` takes the old path; the pptx output of that path is pinned in test_build_report.
    The decks drawn on the template (parts decks 13 and 14, power-up 15, ADC 16 and 20, schematic changes 19,
    runbooks 22) are listed. Before par-21 the list lacked 16, 20 and 22, which had moved to the template: the cause
    of this test failing before the directive."""
    yaml = pytest.importorskip("yaml")
    n = 0
    for d in sorted((ROOT / "analysis").glob("[0-9][0-9]_*")):
        f = d / "deck.yaml"
        if f.is_file() and d.name not in ("13_parts_final", "14_parts_availability", "15_rx1_powerup",
                                              "16_adc_2rx", "19_schematic_changes", "20_adc_2rx_apply",
                                              "22_runbooks", "33_rf_chain", "18_impedance", "30_requirements", "31_power",
                                              "32_sequencing", "34_if_adc", "35_supply_noise"):
            assert "template" not in (yaml.safe_load(f.read_text()) or {}), d.name
            assert br.load_template(d) is None
            n += 1
    assert n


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
