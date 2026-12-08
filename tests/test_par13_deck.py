"""par-13 step 6: the slide list of the final parts deck (analysis/13_parts_final/deck_gen.py).

The slide list is made from decisions.yaml, the target set and the figure manifest, so these tests
need no KiCad. The last test draws the committed deck.yaml on the template when the template file
and the figures of a build are present.
"""
import importlib
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
ADIR = ROOT / "analysis/13_parts_final"
sys.path[:0] = [str(ADIR), str(ROOT / "tools")]
deck_gen = importlib.import_module("deck_gen")
tg = importlib.import_module("targets")
br = importlib.import_module("build_report")

DEC = yaml.safe_load((ADIR / "decisions.yaml").read_text())
TS = tg.load("default")
SLIDES = deck_gen.slides(DEC, TS, {"variants_1rx": {}})


assert SLIDES[-1]["title"] == "How to reproduce"        # par-19: the last slide, after the item sections
assert SLIDES[-2]["title"].startswith("The 1-RX items, shelved")
ITEM_SLIDES = SLIDES[8:-2]
SHELVED = {it["id"] for it in DEC["items"] if it.get("shelved")}


def item_of(title: str) -> int:
    return int(title.split(". ", 1)[0])


def test_opening_slides_in_order():
    """par-21: the deck opens on the answer (counts per route), then the purchase list, the decisions, the targets."""
    assert [s["layout"] for s in SLIDES[:8]] == ["title", "table", "table", "table", "table", "outline", "outline", "outline"]
    assert SLIDES[1]["title"].startswith("In JLC stock")
    assert SLIDES[2]["title"] == "Purchase list: buy now"
    assert SLIDES[3]["title"].startswith("Decisions of 2026-12-03")
    assert SLIDES[4]["targets"] is True and SLIDES[4]["title"] == "Design targets"
    assert SLIDES[5]["title"].startswith("Outline (1 of 3)")
    assert SLIDES[7]["title"].startswith("Outline (3 of 3)")
    assert len(SLIDES) <= 30


def test_answer_counts_per_route_and_purchase_list():
    rt = deck_gen.rd.load()
    rows = {r[0]: r for r in SLIDES[1]["rows"]}
    c = rt.counts()
    for k in deck_gen.rd.ROUTES:
        assert rows[deck_gen.rd.LABEL[k]][1] == str(c[k]["lines"]), k
    assert rows["All"][1] == str(len(rt.lines))
    bought = {p["mpn"] for p in rt.buy_now()}
    assert {r[1] for r in SLIDES[2]["rows"]} == bought
    assert "JLC database of " + rt.db in SLIDES[1]["note"]       # the date of the check
    assert "shelved" in SLIDES[1]["note"]


def test_sourcing_decisions_with_reason_and_fallback():
    s = SLIDES[3]
    assert s["head"] == ["Date", "Decision", "Why", "Fallback"]
    text = json.dumps(s["rows"])
    for want in ("LTC2292", "AD9238", "LP5907", "LP2985A", "PAT1220", "shelved"):
        assert want in text, want
    for r in s["rows"]:
        assert all(c.strip() for c in r), r


def test_no_consign_or_jlc_stock_only_wording():
    text = json.dumps(SLIDES) + (ADIR / "writeup.md").read_text() + (ADIR / "decisions.yaml").read_text()
    assert not re.search(r"(?i)consign", text)
    assert "JLC stock only" not in text


def test_targets_in_plain_words_with_parameter_names():
    rows = {r[2]: r for r in SLIDES[4]["rows"] if r[1]}
    for key in tg.params(TS):
        assert key in rows, key
    assert rows["tx_power_dbm"][0] == "Transmit power"
    assert rows["tx_power_dbm"][1] == "24.4 dBm (275 mW)"      # set 2026-12-08 (was 25 dBm)
    assert rows["chirp_bandwidth_hz"][1] == "300 MHz"
    heads = [r[0] for r in SLIDES[4]["rows"] if not r[1]]       # design group first, then the optional one
    assert heads[0].startswith("Required") and heads[1].startswith("Optional")
    assert "Range resolution" in [r[0] for r in SLIDES[4]["rows"]]


def test_outline_lists_every_item_once_in_order_with_its_route():
    rows = [r for s in SLIDES[5:8] for r in s["rows"] if "n" in r]
    assert [r["n"] for r in rows] == list(range(1, 20))
    labels = set(deck_gen.rd.LABEL.values()) | {deck_gen.rd.SHELVED_CHIP}
    for r in rows:
        assert r["boards"] in ("Both", "2-RX", "1-RX")
        assert r["bought"] and set(r["bought"]) <= labels, r
    by = {r["n"]: r for r in rows}
    for n in SHELVED:
        assert by[n]["bought"] == [deck_gen.rd.SHELVED_CHIP], n
    assert by[13]["bought"] == ["JLC global sourcing"]
    assert "Needs a replacement" in by[1]["bought"]                  # the FPGA: no stock


def test_every_followup_has_an_outline_row():
    fus = [(it["id"], fu) for it in DEC["items"] for fu in it["followups"]]
    assert fus
    table = SLIDES[7]["followups"]["rows"]
    assert [(r["what"], r["frm"]) for r in table] == [(fu["outline"], str(i)) for i, fu in fus]
    assert not [s for s in SLIDES if s["layout"] == "followup"]


def test_sections_run_item_by_item_one_slide_each():
    order = [item_of(s["title"]) for s in ITEM_SLIDES]
    assert order == sorted(order) and set(order) == set(range(1, 20)) - SHELVED
    for s in ITEM_SLIDES:
        assert s["layout"] in ("summary", "figure", "bullet")
    shelved = SLIDES[-2]
    assert {int(r[0]) for r in shelved["rows"]} == SHELVED


def test_awaiting_review_is_marked_where_it_appears():
    sub = SLIDES[0]["subtitle"]
    for it in DEC["items"]:
        for r in it.get("awaiting_review") or []:
            assert r in sub
            first = next(s for s in SLIDES[8:-2] if item_of(s["title"]) == it["id"])
            assert f"Not accepted yet: " in json.dumps(first) and r in json.dumps(first), (it["id"], r)


def test_items_citing_a_directive_not_accepted_are_marked_with_its_status():
    """While par-14 is not done, an item that prints its stock snapshot is marked; each mark gives the Status line."""
    par14 = (ROOT / "docs/directives/par-14.md").read_text().splitlines()[1]
    for it in DEC["items"]:
        text = yaml.safe_dump({k: v for k, v in it.items() if k != "awaiting_review"})
        if "par-14 snapshot" in text or "availability/2026-11-25" in text:
            marked = "par-14" in (it.get("awaiting_review") or [])
            assert marked == (par14 != "Status: done"), (it["id"], par14)
    for it in DEC["items"]:
        for r in it.get("awaiting_review") or []:
            assert r in DEC["review_status"], r
            first = next(s for s in SLIDES[8:-2] if item_of(s["title"]) == it["id"])
            assert f"{r} ({DEC['review_status'][r].split(':')[0]})" in json.dumps(first)
    for r, status in DEC["review_status"].items():
        directive = (ROOT / f"docs/directives/{r}.md").read_text().splitlines()[1]
        assert directive == f"Status: {status}", (r, directive)


def test_no_second_person_in_slide_text():
    words = re.compile(r"\byou(r|rs)?\b", re.I)
    for s in SLIDES:
        txt = json.dumps({k: v for k, v in s.items() if k != "sources"})
        assert not words.search(txt), (s.get("title"), words.search(txt).group(0))


def test_committed_deck_yaml_is_the_generated_one():
    manifest = ADIR / "build/figures.json"
    mf = json.loads(manifest.read_text()) if manifest.is_file() else {}
    assert (ADIR / "deck.yaml").read_text() == deck_gen.render(DEC, TS, mf)


def test_deck_draws_on_the_template_inside_its_boxes():
    template = ROOT / "reports/templates/CPSL@Duke_Template.pptx"
    build = ADIR / "build"
    if not template.is_file() or not (build / "figures.json").is_file():
        pytest.skip("needs the template file and a build of figures.py")
    data = yaml.safe_load((ADIR / "deck.yaml").read_text())
    assert data["template"] == deck_gen.TEMPLATE
    assert br.check_deck(data["slides"], build, template) == []
