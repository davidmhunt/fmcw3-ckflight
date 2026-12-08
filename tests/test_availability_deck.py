"""par-14, reworked by par-21 step 5: the sourcing deck and report (analysis/14_parts_availability).

The slide list is made from parts/out/routes.csv, the purchase list, the latest snapshot and
actions.yaml, so these tests need no KiCad. The overflow test draws the committed deck.yaml on the
template when the template file and the figures of a build are present.
"""
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
ADIR = ROOT / "analysis/14_parts_availability"
sys.path[:0] = [str(ADIR), str(ROOT / "tools")]
import avail_data as ad  # noqa: E402
import build_report as br  # noqa: E402

dg = ad.local("deck_gen")
wg = ad.local("writeup_gen")
SECOND_PERSON = re.compile(r"\byou(r|rs|rself)?\b", re.I)
OLD_WORDING = re.compile(r"consign|JLC stock only", re.I)


@pytest.fixture(scope="module")
def built():
    data = ad.load()
    items = ad.items_or_die(data, warn=lambda m: None)
    return data, items, dg.slides(data, items)


def item_of(title: str):
    head = title.split(". ", 1)[0]
    return int(head) if head.isdigit() else None


# ------------------------------------------------------------------------------ the answer
def test_deck_opens_on_the_answer_and_the_purchase_list(built):
    data, _, slides = built
    assert [s["layout"] for s in slides[:4]] == ["title", "table", "table", "method"]
    ans, buy = slides[1], slides[2]
    assert ans["title"] == dg.answer_title(data) and ans["title"].startswith("In JLC stock")
    assert [r[0] for r in ans["rows"]] == [ad.ROUTE_LABEL[k] for k in ad.ROUTES] + ["All"]
    assert buy["title"] == "Purchase list: buy now"
    assert {r[0] for r in buy["rows"]} == {ad.refs_text(p["refs"]) for p in data.purchase if p["buy_now"]}


def test_the_counts_recompute_from_the_routes_and_the_purchase_list(built):
    data, _, slides = built
    rows = {r[0]: r for r in slides[1]["rows"]}
    for k in ad.ROUTES:
        mine = [r for r in data.lines if r["route"] == k]
        row = rows[ad.ROUTE_LABEL[k]]
        assert int(row[1]) == len(mine)
        buy = [p for p in data.purchase if p["route"] == k]
        assert int(row[2]) == len(buy) and int(row[3]) == sum(int(p["buy_qty"]) for p in buy)
        assert float(row[4].split()[0].replace(",", "")) == pytest.approx(sum(float(p["ext_price"] or 0) for p in buy), abs=0.006)
    assert int(rows["All"][1]) == len(data.lines)
    assert int(rows["All"][3]) == sum(int(p["buy_qty"]) for p in data.purchase)


def test_every_line_is_in_exactly_one_route_and_stock_carries_its_date(built):
    data, _, slides = built
    assert all(r["route"] in ad.ROUTES for r in data.lines)
    assert len({r["refs"] for r in data.lines}) == len(data.lines)
    note = slides[1]["note"]
    assert data.db in note and "UTC" in note and data.name in data.check_window()
    assert "shelved" in note and "2026-12-08" in note and "not checked" in note


def test_the_1rx_is_one_line_and_nothing_else(built):
    data, _, slides = built
    for s in slides:
        txt = json.dumps({k: v for k, v in s.items() if k != "sources"})
        if s is slides[1]:
            assert txt.count("1-RX") == 1
        elif "1-RX" in txt:
            # a follow-up may name the 1-RX only as history of a part choice
            assert s["layout"] == "followup", s["title"]
    assert all(r["board"] == "2rx" for r in data.lines)


def test_the_old_wording_is_gone(built):
    data, items, slides = built
    for s in slides:
        assert not OLD_WORDING.search(json.dumps(s)), s["title"]
    for name in ("actions.yaml", "writeup.md", "deck_gen.py"):
        text = "\n".join(l for l in (ADIR / name).read_text().splitlines() if not l.lstrip().startswith("#"))
        assert not OLD_WORDING.search(text), name


def test_the_deck_has_at_most_30_slides(built):
    _, _, slides = built
    assert len(slides) <= dg.MAX_SLIDES


# ------------------------------------------------------------------------------ sections
def test_one_section_per_route_in_order(built):
    _, _, slides = built
    titles = [s["title"] for s in slides]
    pos = [next(i for i, t in enumerate(titles) if t.startswith(f"Route {n}")) for n in (1, 2, 3, 4)]
    assert pos == sorted(pos) and pos[0] > 3
    assert "Route 1, JLC stock" in titles[pos[0]] and "Route 3, needs a replacement" in titles[pos[2]]
    assert titles[-3].startswith("What changed since") and titles[-2] == "Open decisions and next actions"
    assert titles[-1] == "How to reproduce"


def test_every_line_that_needs_words_has_a_followup_with_the_six_fields(built):
    data, items, slides = built
    need = ad.needs_words(data)
    assert need, "nothing needs words: the test has nothing to check"
    for r in need:
        it = next(i for i in items if i.line is r)
        mine = [s for s in slides if item_of(s["title"]) == it.n]
        assert len(mine) == 1 and mine[0]["layout"] == "followup", it.e["key"]
        assert [f[0] for f in mine[0]["fields"]] == ["Issue", "Why it matters", "What is known", "Ways to close it",
                                                      "Where it closes", "Decision needed"]
    nums = [item_of(s["title"]) for s in slides if item_of(s["title"])]
    assert nums == sorted(nums) and set(nums) == {it.n for it in items}


def test_each_needs_replacement_line_lists_its_candidates_or_says_none(built):
    data, _, slides = built
    sec = next(s for s in slides if s["title"].startswith("Route 3"))
    rows = {r[0]: r for r in sec["rows"]}
    for r in data.of("needs-replacement"):
        cell = rows[ad.refs_text(r["refs"])][5]
        assert cell == (r["candidates"] or "none on record")


def test_the_closest_calls_are_the_lowest_stock_to_buy_quantity(built):
    data, _, slides = built
    sec = next(s for s in slides if s["title"].startswith("Route 1"))
    ratios = sorted(r["jlc_stock"] / r["buy_qty"] for r in data.of("jlc-stock"))
    assert len(sec["rows"]) == min(ad.CLOSEST, len(ratios))
    assert [float(r[7].split()[0]) for r in sec["rows"]] == [float(f"{x:.1f}") for x in ratios[:len(sec["rows"])]]


def test_changes_are_the_2rx_rows_of_the_snapshot(built):
    data, _, slides = built
    sec = slides[-3]
    assert sec["title"] == f"What changed since {data.prev_name}"
    assert all(c["board"] == "2rx" for c in data.changes)
    refs = {r[0] for r in sec["rows"]}
    for c in data.changes:
        if c["change"] != "changed":
            assert ad.refs_text(c["refs"]) in refs


# ------------------------------------------------------------------------------ actions.yaml rules
def test_a_line_that_needs_words_but_has_no_entry_stops_the_build(built):
    data, items, _ = built
    entries = ad.load_actions()
    drop = items[0].e["key"]
    with pytest.raises(SystemExit) as e:
        ad.items_or_die(data, [x for x in entries if x["key"] != drop], warn=lambda m: None)
    assert "no entry in actions.yaml" in str(e.value) and items[0].e["refs"] in str(e.value)


def test_an_entry_on_a_line_that_needs_no_words_warns(built):
    data, items, _ = built
    plain = next(r for r in data.lines if r["route"] == "jlc-stock" and not r["at_risk"] and data.to_buy(r)
                 and not data.to_buy(r)["buy_now"])
    extra = dict(items[0].e, key="stale", refs=plain["refs"])
    warned = []
    got = ad.items_or_die(data, ad.load_actions() + [extra], warn=warned.append)
    assert [i.e["key"] for i in got] == [i.e["key"] for i in items]
    assert any("'stale'" in w and "covers no" in w for w in warned)


def test_an_unknown_token_or_a_missing_field_stops_the_build(built, tmp_path):
    data, _, _ = built
    bad = [dict(e) for e in ad.load_actions()]
    bad[0]["why"] = "{no_such_token}"
    with pytest.raises(SystemExit, match="no_such_token"):
        ad.items_or_die(data, bad, warn=lambda m: None)
    short = [dict(e) for e in ad.load_actions()]
    del short[0]["decision"]
    p = tmp_path / "actions.yaml"
    p.write_text(yaml.safe_dump({"items": short}))
    with pytest.raises(ad.ActionsError, match="lacks decision"):
        ad.load_actions(p)


# ------------------------------------------------------------------------------ the record files
def test_committed_deck_yaml_is_the_generated_one(built):
    data, items, _ = built
    assert (ADIR / "deck.yaml").read_text() == dg.render(data, items)
    assert yaml.safe_load((ADIR / "deck.yaml").read_text())["template"] == dg.TEMPLATE


def test_built_deck_adds_no_target_slides(built, tmp_path):
    data, items, slides = built
    assert yaml.safe_load(dg.render(data, items))["targets"] is False
    assert br.with_targets_slide(slides, tmp_path, {"name": "x"}, enabled=False) == slides
    assert br.wants_targets(ADIR) is False


def test_report_text_carries_the_answer_the_routes_and_the_appendix(built):
    data, items, _ = built
    facts = wg.facts_for(data, items)
    assert dg.answer_title(data).replace("-", "-") in facts["title_answer"]
    for key in ("t_counts", "t_buy_now", "t_closest", "t_global", "t_replace", "t_direct", "t_risk", "decisions_md",
                "a_lines", "a_purchase", "a_changes", "a_provenance"):
        assert facts[key].strip(), key
    assert facts["a_lines"].count("\n|") >= len(data.lines)
    text = (ADIR / "writeup.md").read_text()
    for k in re.findall(r"\{\{fact:(\w+)\}\}", text):
        assert k in facts, k
    assert not OLD_WORDING.search(json.dumps(facts))


def test_no_second_person_in_slide_text_or_actions(built):
    _, _, slides = built
    for s in slides:
        txt = json.dumps({k: v for k, v in s.items() if k != "sources"})
        m = SECOND_PERSON.search(txt)
        assert not m, (s.get("title"), m and m.group(0))
    m = SECOND_PERSON.search("\n".join(l for l in (ADIR / "actions.yaml").read_text().splitlines()
                                       if not l.lstrip().startswith("#")))
    assert not m, m and m.group(0)


def test_deck_draws_on_the_template_inside_its_boxes(built):
    data, _, _ = built
    template = ROOT / "reports/templates/CPSL@Duke_Template.pptx"
    build = ADIR / "build"
    mf = build / "figures.json"
    if not template.is_file() or not mf.is_file() or json.loads(mf.read_text()).get("snapshot") != data.name:
        pytest.skip("needs the template file and a build of figures.py on the latest snapshot")
    deck = yaml.safe_load((ADIR / "deck.yaml").read_text())
    assert br.check_deck(deck["slides"], build, template) == []
    import deck_template as dt
    assert len(dt.draw_template_deck(template, deck["slides"], build).prs.slides) <= dg.MAX_SLIDES


def test_new_layouts_report_overflow():
    template = ROOT / "reports/templates/CPSL@Duke_Template.pptx"
    if not template.is_file():
        pytest.skip("needs the template file")
    import deck_template as dt
    long = "word " * 60
    rows = [{"n": i, "title": f"Line {i}", "why": "w", "boards": "Both", "bought": "JLC stock",
             "status": "Cannot build 3", "action": "a"} for i in range(1, 7)]
    probs = dt.template_problems(template, [
        {"layout": "outline_status", "title": "O", "rows": rows, "also": {"rows": ["x"] * 7}},
        {"layout": "steps", "title": "S", "steps": [{"n": 1, "head": "h", "cmd": long, "why": "w"}]},
        {"layout": "method", "title": "M", "steps": [{"head": "h", "lines": [long] * 3}], "rules": []},
        {"layout": "glance", "title": "G", "facts": [["a", "b"]], "boards": [{"name": "B", "counts": [["Nope", 1]]}]},
    ], ADIR / "build")
    assert any("rows run past" in p for p in probs)
    assert any("must stay on one line" in p for p in probs)
    assert any("text overflows" in p for p in probs)
    assert any("unknown status tile" in p for p in probs)
    assert dt.chip_key("Cannot build 3") == "Cannot build" and dt.chip_key("1-RX: JLC stock") == "JLC stock"
    assert dt.chip_key("Needs a replacement") in dt.CHIPS
