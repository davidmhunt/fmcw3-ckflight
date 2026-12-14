"""The design-review deck standard (docs/design-review-decks.md, the user 2026-12-08).

Applies to every analysis deck whose deck.yaml sets `standard: design-review`.
"""
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
DECKS = sorted(p for p in [*(ROOT / "analysis").glob("*/deck.yaml"), *(ROOT / "parts/reports").glob("*/deck.yaml")]
               if (yaml.safe_load(p.read_text()) or {}).get("standard") == "design-review")
_ID = (r"\b(?:spec|ana|lay|par|rf|rx1|sim|fnd)-\d\d\b|\bREQ-\d\d\b|\bBP-\d\d\b"
       r"|\b[a-z]+_[a-z]+(?:_[a-z0-9]+)+\b|\bC\d{4,}\b|\d\d:\d\d(?::\d\d)?\s*UTC|\b\w+/\w+\.(?:py|csv|md|yaml)\b")
ID = re.compile(_ID + r"|\b[PTN]\d{1,2}\b")   # a finding id of the register (P18): the body carries the result, not the id
# The parts reference decks (13, 14; `reference: true`) carry no finding ids but name parts by refdes, and the
# board has refdes of that shape (P1, P2: the SMA connectors), so only the other identifiers are checked there.
REFERENCE_ID = re.compile(_ID)
DECISION_COLUMNS = ("decision", "options", "cost", "consequence", "recommendation", "needed by", "evidence")
# Decks built before the system picture, the corners slides and the decision table (ana-12 step 8) and the
# directive that adds theirs; it removes its entry.
SYSTEM_PENDING: dict[str, str] = {}
TOPIC_TITLES = ("Level table", "Route ", "Table", "Outline")
# Decks built before the methods rule (the user, 2026-12-08) and the directive that adds theirs;
# that directive removes its entry (ana-10 removed 31_power).
METHODS_PENDING: dict[str, str] = {}
# Decks built before the order "methods first, then results and decisions" and the named method
# tags (the user, 2026-12-08) and the directive that reorders them; it removes its entry.
ORDER_PENDING: dict[str, str] = {}
RESULTS = "Results and decisions"
# Decks built before the survey-first rule (the user, 2026-12-12, after the audit of analyses 31 to 35): the commit that
# brings an analysis up to it (trailer `Directive: <id>-audit`) completes its coverage.yaml and removes its entry.
SURVEY_PENDING: dict[str, str] = {
    "35_supply_noise": "2026-12-12: survey to be written (ana-05-audit)",
}
SURVEY_FIRST = "Survey: what was looked at"
SURVEY_TABLE = "Survey: each item and its result"
SURVEY_FLAGS = "What the survey flags"


def survey_problems(deck) -> list[str]:
    """The Survey section right after the purpose: 'What was looked at', the coverage table over one or more slides, then
    'What the survey flags', all before 'How it was checked' and the Methods (docs/design-review-decks.md)."""
    titles = [str(x.get("title", "")) for x in deck["slides"]]
    if len(titles) < 3 or titles[2] != SURVEY_FIRST:
        return [f"slide 3 is {SURVEY_FIRST!r} (the survey follows the purpose), not {titles[2] if len(titles) > 2 else None!r}"]
    i = 3
    table = 0
    while i < len(titles) and titles[i].startswith(SURVEY_TABLE):
        table, i = table + 1, i + 1
    flags = 0
    while i < len(titles) and titles[i].startswith(SURVEY_FLAGS):
        flags, i = flags + 1, i + 1
    probs = []
    if not table:
        probs.append(f"no {SURVEY_TABLE!r} slide after {SURVEY_FIRST!r}")
    if not flags:
        probs.append(f"no {SURVEY_FLAGS!r} slide after the coverage table")
    if "Methods" in titles and i > titles.index("Methods"):
        probs.append("the survey runs into the Methods section")
    if any(t.startswith(("Survey:", SURVEY_FLAGS)) for t in titles[i:]):
        probs.append("a survey slide stands outside the section")
    return probs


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


def _methods_span(deck):
    """(first, end) slide indices of the Methods section, or None. It runs from the "Methods" divider to the
    "Results and decisions" divider (methods first, the user 2026-12-08) or, in a deck of the earlier order, to
    "Backup"."""
    s = deck["slides"]
    titles = [x.get("title") for x in s]
    if "Methods" not in titles:
        return None
    a = titles.index("Methods")
    ends = [titles.index(e) for e in (RESULTS, "Backup") if e in titles and titles.index(e) > a]
    return a, (min(ends) if ends else len(s))


def main_slides(deck):
    """Every slide before Backup that is not in the Methods section."""
    s = deck["slides"]
    titles = [x.get("title") for x in s]
    end = titles.index("Backup") if "Backup" in titles else len(s)
    span = _methods_span(deck)
    return [x for i, x in enumerate(s[:end]) if not (span and span[0] <= i < span[1])]


def method_slides(deck):
    span = _methods_span(deck)
    return deck["slides"][span[0] + 1: span[1]] if span else []


def has_methods(deck):
    return not deck.get("reference") and not str(deck.get("methods", "")).startswith("none")


def test_some_deck_follows_the_standard():
    assert DECKS, "analysis/30_requirements at least sets standard: design-review"


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_opening_slides_and_backup(path):
    deck = yaml.safe_load(path.read_text())
    s = deck["slides"]
    assert s[0]["layout"] == "title" and str(s[0].get("subtitle", "")) == "Prepared by: David Hunt"
    assert s[1]["title"].startswith("Purpose"), "slide 2 is the purpose"
    titles = [x.get("title") for x in s]
    if has_methods(deck) and path.parent.name not in ORDER_PENDING:
        # Methods first, then the results and the decisions (the user, 2026-12-08).
        assert RESULTS in titles, f"a {RESULTS!r} divider follows the Methods section"
        bottom = next(i for i, x in enumerate(titles) if str(x).startswith("Bottom line"))
        risks = next(i for i, x in enumerate(titles) if str(x).startswith("Risks and actions"))
        assert titles.index("Methods") < titles.index(RESULTS) < bottom < risks < titles.index("Backup")
        assert bottom == titles.index(RESULTS) + 1, "the bottom line opens the results"
    else:
        assert s[2]["title"].startswith("Bottom line"), "slide 3 is the bottom line"
    assert "Backup" in titles, "a Backup divider ends the main deck"
    assert any(str(t).startswith("Risks and actions") for t in titles)
    # No slide cap for now (the user, 2026-12-08: expand as needed for depth).


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_survey_section(path):
    """An analysis deck opens its evidence with the survey of its whole subject (the user, 2026-12-12)."""
    deck = yaml.safe_load(path.read_text())
    if not has_methods(deck):
        return
    if path.parent.name in SURVEY_PENDING:
        pytest.skip(f"survey pending: {SURVEY_PENDING[path.parent.name]}")
    assert survey_problems(deck) == []


def test_survey_checker_on_synthetic_decks():
    s = lambda *t: {"slides": [{"title": x} for x in t]}      # noqa: E731
    good = s("T", "Purpose", SURVEY_FIRST, SURVEY_TABLE + " (1 of 2)", SURVEY_TABLE + " (2 of 2)", SURVEY_FLAGS + ": x",
             "How it was checked", "Methods", RESULTS, "Backup")
    assert survey_problems(good) == []
    assert survey_problems(s("T", "Purpose", "How it was checked", SURVEY_FIRST, SURVEY_TABLE, SURVEY_FLAGS, "Methods"))
    assert survey_problems(s("T", "Purpose", SURVEY_FIRST, SURVEY_FLAGS, "Methods"))
    assert survey_problems(s("T", "Purpose", SURVEY_FIRST, SURVEY_TABLE, "Methods"))
    assert survey_problems(s("T", "Purpose", SURVEY_FIRST, SURVEY_TABLE, SURVEY_FLAGS, "Methods", SURVEY_TABLE))


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_main_slides_read_as_a_review(path):
    deck = yaml.safe_load(path.read_text())
    ident = REFERENCE_ID if deck.get("reference") else ID
    for sl in main_slides(deck):
        title = str(sl.get("title", ""))
        if sl["layout"] != "outline":
            assert not title.startswith(TOPIC_TITLES), f"topic title, not a result: {title!r}"
        for t in body_texts(sl):
            assert not ident.search(t), f"{title!r}: identifier in {t!r} (Sources line or Backup)"
        assert float(sl.get("size", 12)) >= 12, f"{title!r}: text under 12 pt"
        rows = sl.get("rows") or []
        if sl["layout"] in ("table", "figure_table") and isinstance(rows, list):
            assert len(rows) <= 12, f"{title!r}: more than 12 rows on a main slide"


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_methods_section(path):
    """A group of slides per evaluation, ahead of the results and decisions, each tagged with its number and a
    one- or two-word name (the user, 2026-12-08)."""
    deck = yaml.safe_load(path.read_text())
    if path.parent.name in METHODS_PENDING:
        pytest.skip(f"methods slides pending: {METHODS_PENDING[path.parent.name]}")
    if deck.get("reference"):
        return
    if str(deck.get("methods", "")).startswith("none"):
        assert len(str(deck["methods"]).strip()) > len("none"), "methods: none needs its reason"
        return
    titles = [x.get("title") for x in deck["slides"]]
    assert "Methods" in titles, "a Methods divider opens the methods section"
    assert titles.index("Methods") < titles.index("Backup")
    named = path.parent.name not in ORDER_PENDING
    groups = {}
    for sl in method_slides(deck):
        tag = str(sl.get("tag", ""))
        assert re.match(r"Method \d+", tag), f"{sl.get('title')!r}: method slide without a 'Method N' tag"
        if named:
            assert re.fullmatch(r"Method \d+: \S+(?: \S+){0,2}", tag), \
                f"{sl.get('title')!r}: the tag names the method in a word or two ('Method 3: Regulators'), not {tag!r}"
        groups.setdefault(tag, []).append(sl)
    assert groups, "at least one evaluation"
    for tag, sls in groups.items():
        assert any(x["layout"] == "steps" for x in sls), f"{tag}: no how-to-run slide (steps layout)"
        assert any(x.get("figure") for x in sls), f"{tag}: no picture of the parts or diagram"


def _results_deck(path):
    """The deck, or None when it is exempt from the results-section checks (a reference deck, one without methods,
    or one of the pending lists)."""
    deck = yaml.safe_load(path.read_text())
    name = path.parent.name
    if not has_methods(deck) or name in ORDER_PENDING or name in SYSTEM_PENDING:
        return None
    return deck


def _status_words(slide):
    return [str(x) for x in slide.get("pills", []) or []]


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_system_picture_corners_and_decisions(path):
    """A system picture and the corner slides ahead of the results; a decision table with the cost and the
    consequence of each option, the recommendation, when it is needed and the evidence."""
    deck = _results_deck(path)
    if deck is None:
        pytest.skip("pending or exempt")
    s = deck["slides"]
    titles = [str(x.get("title", "")) for x in s]
    sysp = [x for x in s if str(x.get("title", "")).startswith("System picture")]
    assert sysp and sysp[0].get("figure"), "a 'System picture' slide with a drawn figure"
    corners = [x for x in s if str(x.get("title", "")).startswith("Corners")]
    assert len(corners) >= 2, "a 'Corners' slide for the parameters varied and one for the anchor"
    assert any("anchor" in t.lower() for t in titles if t.startswith("Corners")), "a corner slide with the anchor"
    assert max(i for i, t in enumerate(titles) if t.startswith(("System picture", "Corners"))) < titles.index("Methods")
    dec = [x for x in s if str(x.get("title", "")).startswith("Decisions")]
    assert dec, "a decision table titled 'Decisions'"
    for d in dec:
        head = " | ".join(str(h) for h in d["head"]).lower()
        for col in DECISION_COLUMNS:
            assert col in head, f"decision table {d['title']!r}: no {col!r} column in {head!r}"
    assert titles.index("Bottom line (2 of 2)") < titles.index(dec[0]["title"]) if "Bottom line (2 of 2)" in titles else True


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_one_status_per_slide(path):
    """A slide has one status (a 'Result:' pill or chip); a Meets slide carries no Gap row."""
    deck = _results_deck(path)
    if deck is None:
        pytest.skip("pending or exempt")
    for sl in main_slides(deck):
        results = [str(r[0]) for r in (sl.get("rows") or []) if not isinstance(r, dict) and r and str(r[0]).startswith("Result")]
        chips = [x for x in (sl.get("chips") or [])]
        assert len(results) <= 1 and len(chips) <= 1, f"{sl.get('title')!r}: more than one status"
        pills = [p for p in _status_words(sl) if str(p).startswith("Result")]
        assert len(pills) <= 1, f"{sl.get('title')!r}: more than one status pill"
        if slide_status(sl) == "Meets":
            for r in sl.get("rows") or []:
                if not isinstance(r, dict):
                    assert not any(str(c).split(" ")[0] == "Gap" for c in r), f"{sl.get('title')!r}: a Meets slide holds a Gap row"


STATUS_PENDING: dict[str, str] = {}   # a deck that fails the Meets check: "date: why" (like METHODS_PENDING)


def slide_status(sl):
    """The status of a slide where the decks put it: a 'status' key, a 'Result: X' pill, or a note starting
    'Result: X'."""
    if sl.get("status"):
        return str(sl["status"])
    for t in list(sl.get("pills") or []) + [sl.get("note", "")]:
        m = re.match(r"\s*Result:\s*(Meets|Marginal|Gap|Not checked yet|Decision needed|Information|Above reference floor|At reference floor|Below reference floor|Below reference minimum|At reference minimum|Above reference minimum)", str(t))
        if m:
            return m.group(1)
    return None


def _decision_table(deck):
    """{number: row} of the 'Decisions' table, over every slide of it (a long table runs on 'Decisions ... (2 of 3)');
    the first cell reads '3. The question'."""
    out = {}
    for dec in (x for x in deck["slides"] if str(x.get("title", "")).startswith("Decisions")):
        for r in dec.get("rows", []) or []:
            m = re.match(r"(\d+)\.", str(r[0]))
            if m:
                assert int(m.group(1)) not in out, f"decision {m.group(1)} is numbered twice"
                out[int(m.group(1))] = r
    return out


def _slide_groups(deck):
    """Slide numbers (1-based) that share a bottom-line row: its 'Slides 25, 26' evidence."""
    groups = []
    for x in deck["slides"]:
        if str(x.get("title", "")).startswith("Bottom line") and x["layout"] == "outline":
            for r in x["rows"]:
                ev = str((r.get("bought") or {}).get("small", "")) if isinstance(r, dict) else ""
                nums = {int(n) for n in re.findall(r"\d+", ev)}
                if nums:
                    groups.append(nums)
    return groups


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_a_meets_slide_is_checked_where_the_status_is(path):
    """The status is read from the pill or the note, so the check runs: deck 31 has Meets slides, and no Gap row is on one."""
    deck = _results_deck(path)
    if deck is None:
        pytest.skip("pending or exempt")
    if path.parent.name in STATUS_PENDING:
        pytest.skip(f"status check pending: {STATUS_PENDING[path.parent.name]}")
    statuses = [slide_status(x) for x in main_slides(deck)]
    assert any(statuses), "no slide carries a 'Result: <status>' (pill or note): the status check would run on nothing"


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_decision_references_name_their_row(path):
    """Every '(decision N)' on a slide is the row of the decision table whose evidence is that slide, or a slide
    of the same bottom-line row (the dependents listed under it)."""
    deck = _results_deck(path)
    if deck is None:
        pytest.skip("pending or exempt")
    table = _decision_table(deck)
    groups = _slide_groups(deck)
    for i, sl in enumerate(deck["slides"], 1):
        if str(sl.get("title", "")).startswith("Decisions"):
            continue
        for t in body_texts(sl) + [str(sl.get("note", ""))]:
            for n in re.findall(r"\(decision (\d+)", t):
                n = int(n)
                assert n in table, f"slide {i} {sl.get('title')!r}: decision {n} is not a row of the decision table {sorted(table)}"
                m = re.search(r"Slide (\d+)", str(table[n][-1]))
                assert m, f"decision {n}: its evidence cell names no slide"
                ev = int(m.group(1))
                same = i == ev or any(i in g and ev in g for g in groups)
                assert same, (f"slide {i} {sl.get('title')!r} says 'decision {n}' ({table[n][0]!r}), whose evidence is slide {ev}, "
                              "not this slide or one of its bottom-line row")


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_method_references_point_into_the_methods_section(path):
    """'Method N: name, slide K' points at a slide of the Methods section (between its divider and the results
    divider) that carries the tag 'Method N'."""
    deck = _results_deck(path)
    if deck is None:
        pytest.skip("pending or exempt")
    span = _methods_span(deck)
    assert span
    found = 0
    for i, sl in enumerate(deck["slides"], 1):
        for t in body_texts(sl):
            for n, k in re.findall(r"Method (\d+)[^,;]*, slide (\d+)", t):
                found += 1
                k = int(k)
                assert span[0] + 1 < k <= span[1], f"slide {i}: 'Method {n}, slide {k}' is outside the Methods section {span[0] + 2} to {span[1]}"
                assert str(deck["slides"][k - 1].get("tag", "")).startswith(f"Method {n}"), \
                    f"slide {i}: slide {k} does not carry the tag 'Method {n}'"
    assert found, "no 'Method N, slide K' reference to check"


@pytest.mark.parametrize("path", DECKS, ids=[p.parent.name for p in DECKS])
def test_every_gap_row_is_in_risks_and_actions(path):
    """Each Gap or Not-checked-yet row of the bottom line has its row number in the Risks and actions table."""
    deck = _results_deck(path)
    if deck is None:
        pytest.skip("pending or exempt")
    s = deck["slides"]
    gaps = set()
    for x in s:
        if str(x.get("title", "")).startswith("Bottom line") and x["layout"] == "outline":
            for r in x["rows"]:
                if str(r.get("change")) in ("Gap", "Not checked yet"):
                    gaps.add(str(r["n"]))
    assert gaps, "the bottom line has rows"
    risks = [x for x in s if str(x.get("title", "")).startswith("Risks and actions")]
    assert risks
    rows = [str(r[1]) for x in risks for r in x["rows"]]
    listed = {n.strip() for cell in rows for n in re.split(r"[,;/ ]+", cell) if n.strip()}
    assert gaps <= listed, f"bottom-line rows missing from Risks and actions: {sorted(gaps - listed)}"
