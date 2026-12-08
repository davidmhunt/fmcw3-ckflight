"""spec-01 step 6: the plain-language text and the deck slide list of analysis/30_requirements.

The deck reads like the final parts deck: numbered outline, one slide per requirement, plain titles, no
parameter names or directive ids in titles or body text (they belong in the Sources line), at most 30 slides.
figures.py writes deck.yaml from plain.yaml and the records; these tests read both files without building.
"""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "analysis" / "30_requirements"
PLAIN = yaml.safe_load((A / "plain.yaml").read_text())
DECK = yaml.safe_load((A / "deck.yaml").read_text())
ID = re.compile(r"\b(?:spec|ana|lay|par|rf|rx1|sim|fnd)-\d\d\b|\bREQ-\d\d\b|\bBP-\d\d\b|\b[a-z]+_[a-z]+(?:_[a-z0-9]+)+\b")


def texts(slide):
    out = [slide.get("title", ""), slide.get("note", ""), slide.get("caption", "")]
    out += [str(b) for b in slide.get("bullets") or []]
    for r in slide.get("rows") or []:
        if isinstance(r, dict):  # outline row: the small line under "Checked by" may carry the ids
            out += [r.get("title", ""), r.get("why", ""), r.get("section", "")]
        else:
            out += [str(c) for c in r]
    return out


def test_deck_has_at_most_30_slides_and_starts_with_the_title():
    s = DECK["slides"]
    assert len(s) <= 30
    assert s[0]["layout"] == "title"
    main = [x["title"] for x in s]
    # the main deck ends on the risks and actions; Backup (with How to reproduce) follows (docs/design-review-decks.md)
    assert main[main.index("Backup") - 1].startswith("Risks and actions") and "How to reproduce" in main[main.index("Backup"):]


def test_no_identifiers_in_titles_or_body_text():
    for s in DECK["slides"]:
        for t in texts(s):
            assert not ID.search(t), f"{s.get('title')!r}: identifier in {t!r} (put it in the Sources line)"


def test_outline_has_one_row_per_requirement_with_kind_and_board_today():
    rows = [r for s in DECK["slides"] if s["layout"] == "outline" for r in s["rows"] if "n" in r]
    assert sorted(r["n"] for r in rows) == list(range(1, 12))
    for r in rows:
        assert r["boards"] in ("Requirement", "Requirement and goal", "Planning value", "Firmware requirement", "Deliverable")
        assert r["change"] in ("Meets", "Meets, thin margin", "Gap", "Not checked yet", "Not applicable")
        assert len(r["title"]) <= 55 and len(r["why"]) <= 72


def test_plain_text_covers_every_requirement_slide_and_group():
    assert len(PLAIN["requirements"]) == 11
    assert {r["section"] for r in PLAIN["requirements"].values()} == {s["key"] for s in PLAIN["sections"]}
    covered = {q for s in PLAIN["slides"] for q in s["reqs"]}
    # REQ-11 (the parameter sheet) has the four sheet slides instead of one requirement slide
    assert covered == set(PLAIN["requirements"]) - {"REQ-11"}, "every requirement has a slide"
    assert len(PLAIN["sheet_groups"]) == 4
    for s in PLAIN["slides"]:
        assert len(s["title"]) <= 53


def test_every_finding_and_parameter_row_has_plain_text():
    reg = yaml.safe_load((A / "findings_register.yaml").read_text())["findings"]
    assert sorted(PLAIN["findings"]) == sorted(f["id"] for f in reg)
    for f in reg:
        assert (PLAIN["findings"][f["id"]]["impact"] == "closed") == (f["status"] == "closed"), f["id"]
        assert len(PLAIN["findings"][f["id"]]["line"]) <= 80
    sheet = [l.split("|")[1].strip() for l in (ROOT / "docs" / "board-parameters.md").read_text().splitlines() if l.startswith("| BP-")]
    assert sorted(PLAIN["sheet_labels"]) == sorted(sheet)
    assert sorted(b for g in PLAIN["sheet_groups"] for b in g["rows"]) == sorted(sheet)


def test_every_directive_named_in_the_register_has_words():
    reg = (A / "findings_register.yaml").read_text()
    for d in set(re.findall(r"\b(?:ana-0\d|lay-0\d)\b", reg)):
        assert d in PLAIN["directive_words"], d
