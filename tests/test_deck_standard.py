"""The design-review deck standard (docs/design-review-decks.md, the user 2026-12-08).

Applies to every analysis deck whose deck.yaml sets `standard: design-review`.
"""
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
DECKS = sorted(p for p in (ROOT / "analysis").glob("*/deck.yaml")
               if (yaml.safe_load(p.read_text()) or {}).get("standard") == "design-review")
ID = re.compile(r"\b(?:spec|ana|lay|par|rf|rx1|sim|fnd)-\d\d\b|\bREQ-\d\d\b|\bBP-\d\d\b"
                r"|\b[a-z]+_[a-z]+(?:_[a-z0-9]+)+\b|\bC\d{4,}\b|\d\d:\d\d(?::\d\d)?\s*UTC|\b\w+/\w+\.(?:py|csv|md|yaml)\b")
TOPIC_TITLES = ("Level table", "Route ", "Table", "Outline")
# Decks built before the methods rule (the user, 2026-12-08) and the directive that adds theirs;
# that directive removes its entry.
METHODS_PENDING = {"31_power": "ana-10 adds the power deck's methods slides"}


def body_texts(slide):
    """Visible text of a slide, without its Sources line or notes."""
    out = [str(slide.get(k, "")) for k in ("title", "subtitle", "caption")]
    for k in ("bullets", "pills"):
        out += [str(x) for x in slide.get(k, []) or []]
    for r in slide.get("rows", []) or []:
        if isinstance(r, dict):
            out += [str(v) for kk, v in r.items() if kk not in ("bought", "n")]
            if isinstance(r.get("bought"), dict):
                out.append(str(r["bought"].get("text", "")))
        else:
            out += [str(c) for c in r]
    return [t for t in out if t]


def main_slides(deck):
    s = deck["slides"]
    titles = [x.get("title") for x in s]
    for end in ("Methods", "Backup"):
        if end in titles:
            return s[: titles.index(end)]
    return s


def method_slides(deck):
    s = deck["slides"]
    titles = [x.get("title") for x in s]
    if "Methods" not in titles:
        return []
    a = titles.index("Methods") + 1
    b = titles.index("Backup") if "Backup" in titles else len(s)
    return s[a:b]


def test_some_deck_follows_the_standard():
    assert DECKS, "analysis/30_requirements at least sets standard: design-review"


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_opening_slides_and_backup(path):
    deck = yaml.safe_load(path.read_text())
    s = deck["slides"]
    assert s[0]["layout"] == "title" and str(s[0].get("subtitle", "")) == "Prepared by: David Hunt"
    assert s[1]["title"].startswith("Purpose"), "slide 2 is Purpose and decisions needed"
    assert s[2]["title"].startswith("Bottom line"), "slide 3 is the bottom line"
    titles = [x.get("title") for x in s]
    assert "Backup" in titles, "a Backup divider ends the main deck"
    assert any(str(t).startswith("Risks and actions") for t in titles)
    if not deck.get("reference"):  # reference decks keep one slide per part or decision (the user, 2026-12-08)
        assert len(main_slides(deck)) <= 30


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_main_slides_read_as_a_review(path):
    deck = yaml.safe_load(path.read_text())
    for sl in main_slides(deck):
        title = str(sl.get("title", ""))
        if sl["layout"] != "outline":
            assert not title.startswith(TOPIC_TITLES), f"topic title, not a result: {title!r}"
        for t in body_texts(sl):
            assert not ID.search(t), f"{title!r}: identifier in {t!r} (Sources line or Backup)"
        assert float(sl.get("size", 12)) >= 12, f"{title!r}: text under 12 pt"
        rows = sl.get("rows") or []
        if sl["layout"] in ("table", "figure_table") and isinstance(rows, list):
            assert len(rows) <= 12, f"{title!r}: more than 12 rows on a main slide"


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_methods_section(path):
    """A group of slides per evaluation between Risks and actions and Backup (the user, 2026-12-08)."""
    deck = yaml.safe_load(path.read_text())
    if path.parent.name in METHODS_PENDING:
        pytest.skip(f"methods slides pending: {METHODS_PENDING[path.parent.name]}")
    if deck.get("reference"):
        return
    if str(deck.get("methods", "")).startswith("none"):
        assert len(str(deck["methods"]).strip()) > len("none"), "methods: none needs its reason"
        return
    titles = [x.get("title") for x in deck["slides"]]
    assert "Methods" in titles, "a Methods divider follows Risks and actions"
    risks = next(i for i, t in enumerate(titles) if str(t).startswith("Risks and actions"))
    assert risks < titles.index("Methods") < titles.index("Backup")
    groups = {}
    for sl in method_slides(deck):
        tag = str(sl.get("tag", ""))
        assert re.match(r"Method \d+", tag), f"{sl.get('title')!r}: method slide without a 'Method N' tag"
        groups.setdefault(tag, []).append(sl)
    assert groups, "at least one evaluation"
    for tag, sls in groups.items():
        assert any(x["layout"] == "steps" for x in sls), f"{tag}: no how-to-run slide (steps layout)"
        assert any(x.get("figure") for x in sls), f"{tag}: no picture of the parts or diagram"
