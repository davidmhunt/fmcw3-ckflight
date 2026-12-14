"""par-14, reworked by par-21 step 5 and par-22 step 5: the sourcing deck and report (analysis/14_parts_availability).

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
sys.path[:0] = [str(ADIR), str(ROOT / "tools"), str(ROOT / "tests")]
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
def backup_at(slides) -> int:
    return next(i for i, s in enumerate(slides) if s["title"] == "Backup")


def test_deck_opens_on_purpose_the_answer_and_the_purchase_list(built):
    data, _, slides = built
    assert [s["layout"] for s in slides[:5]] == ["title", "bullet", "table", "table", "method"]
    assert slides[0]["subtitle"] == "Prepared by: David Hunt" and slides[1]["title"].startswith("Purpose")
    ans, buy = slides[2], slides[3]
    c = data.counts()
    assert ans["title"] == (f"Bottom line: {c['jlc-stock']['lines']} in stock, {c['global-sourcing']['lines']} to source, "
                            f"{c['needs-replacement']['lines']} to replace")
    assert [r[0] for r in ans["rows"]] == [ad.ROUTE_LABEL[k] for k in ad.ROUTES] + ["All"]
    assert buy["title"].startswith("Bottom line (2): buy now")
    now = {ad.refs_text(p["refs"]) for p in data.purchase if p["buy_now"]}
    assert {r[0] for r in buy["rows"]} == now | {"Total"}


def test_the_deck_is_a_reference_deck_of_the_design_review_standard():
    deck = yaml.safe_load((ADIR / "deck.yaml").read_text())
    assert deck["standard"] == "design-review" and deck["reference"] is True


def test_the_counts_recompute_from_the_routes_and_the_purchase_list(built):
    data, _, slides = built
    rows = {r[0]: r for r in slides[2]["rows"]}
    for k in ad.ROUTES:
        mine = [r for r in data.lines if r["route"] == k]
        row = rows[ad.ROUTE_LABEL[k]]
        assert int(row[1]) == len(mine)
        buy = [p for p in data.purchase if p["route"] == k]
        assert int(row[2]) == len(buy) and int(row[3]) == sum(int(p["buy_qty"]) for p in buy)
        assert float(row[4].split()[0].replace(",", "")) == pytest.approx(sum(float(p["ext_price"] or 0) for p in buy), abs=0.006)
    assert int(rows["All"][1]) == len(data.lines)
    assert int(rows["All"][3]) == sum(int(p["buy_qty"]) for p in data.purchase)
    total = [r for r in slides[3]["rows"] if r[0] == "Total"][0]
    assert float(total[5].replace(",", "")) == pytest.approx(sum(float(p["ext_price"] or 0) for p in data.purchase if p["buy_now"]), abs=0.006)


def test_every_line_is_in_exactly_one_route_and_main_slides_carry_the_day_not_the_time(built):
    data, _, slides = built
    assert all(r["route"] in ad.ROUTES for r in data.lines)
    assert len({r["refs"] for r in data.lines}) == len(data.lines)
    assert data.name in slides[2]["note"] and data.name in slides[1]["bullets"][0]
    main = json.dumps([{k: v for k, v in s.items() if k != "sources"} for s in slides[:backup_at(slides)]])
    assert not re.search(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d", main) and "UTC" not in main, "the time of a check is only in Backup"
    # the time is in Backup, in the zone the check recorded (UTC up to 2026-12-08, -05 from 2026-12-14)
    assert re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d (?:UTC|[+-]\d\d)", json.dumps(slides[backup_at(slides):]))


def test_the_1rx_is_one_backup_slide_and_nothing_else(built):
    data, _, slides = built
    hits = [i for i, s in enumerate(slides) if "1-RX" in json.dumps({k: v for k, v in s.items() if k != "sources"})]
    assert len(hits) == 1 and hits[0] > backup_at(slides) and "shelved" in slides[hits[0]]["title"]
    assert all(r["board"] == "2rx" for r in data.lines)


def test_the_old_wording_is_gone(built):
    data, items, slides = built
    for s in slides:
        assert not OLD_WORDING.search(json.dumps(s)), s["title"]
    for name in ("actions.yaml", "writeup.md", "deck_gen.py"):
        text = "\n".join(l for l in (ADIR / name).read_text().splitlines() if not l.lstrip().startswith("#"))
        assert not OLD_WORDING.search(text), name


def test_no_slide_cap():
    assert not hasattr(dg, "MAX_SLIDES"), "the slide cap is void (the user, 2026-12-08)"


def test_follow_up_text_has_no_identifier_on_main_slides(built):
    from test_deck_standard import REFERENCE_ID as ID     # a reference deck: refdes such as P1 are allowed
    _, _, slides = built
    for s in slides[:backup_at(slides)]:
        for f in s.get("fields") or []:
            assert not ID.search(f[1]), (s["title"], f[0], ID.search(f[1]).group(0))


# ------------------------------------------------------------------------------ sections
def test_backup_holds_one_table_per_route_then_reproduce(built):
    _, _, slides = built
    titles = [s["title"] for s in slides]
    b = backup_at(slides)
    pos = [next(i for i, t in enumerate(titles) if t.startswith(f"Route {n}")) for n in (1, 2, 3, 4)]
    assert pos == sorted(pos) and pos[0] > b
    assert "Route 1, JLC stock" in titles[pos[0]] and "Route 3, needs a replacement" in titles[pos[2]]
    assert titles[-1] == "How to reproduce" and titles[-2].startswith("The 1-RX")
    assert any(t.startswith("Risks and actions") for t in titles[:b])
    assert any(t.startswith("The FPGA is bought") for t in titles[:b])


def test_every_line_that_needs_words_has_one_slide_with_the_six_fields_most_important_first(built):
    data, items, slides = built
    need = ad.needs_words(data)
    assert need, "nothing needs words: the test has nothing to check"
    follow = [s for s in slides if s["layout"] == "followup"]
    assert [s["tag"] for s in follow] == [f"Line {i}" for i in range(1, len(follow) + 1)]
    assert len(follow) == len(items) == len(need)
    for s in follow:
        assert [f[0] for f in s["fields"]] == ["Finding", "Why it matters", "Evidence", "Options", "Recommendation", "Status"]
    assert [slides.index(s) for s in follow] == list(range(dg.FRONT, dg.FRONT + len(follow)))
    ranks = [it.rank() for it in items]
    # 2026-12-14: every decision line is ordered (inventory.csv), so the deck may have no rank-0 line; the order holds
    assert ranks == sorted(ranks), "decisions first, then real risks, then second-source flags"
    decisions = {r["refs"] for r in need if r["route"] == "needs-replacement" or (data.to_buy(r) and data.to_buy(r)["buy_now"])}
    assert {it.line["refs"] for it in items if it.rank() == 0} == decisions


def test_the_fpga_is_held_and_not_on_the_purchase_list(built):
    data, items, slides = built
    u30 = data.by_refs["U30"]
    assert u30["held"] >= u30["need"] and data.to_buy(u30) is None
    assert "U30" not in {p["refs"] for p in data.purchase}
    it = next(i for i in items if i.line is u30)
    s = next(x for x in slides if x["layout"] == "followup" and x["title"] == it.text("title"))
    assert s["pill"] == "Meets" and "bought" in s["title"]
    ch = next(x for x in slides if x["title"].startswith("The FPGA is bought"))
    assert ch["rows"][0][0] == "U30" and "bought" in ch["rows"][0][2]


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
    secs = dg.changes_slides(data)
    assert secs[0]["title"].startswith("The FPGA is bought") and data.prev_name in secs[0]["note"] and len(secs[0]["rows"]) <= dg.MAIN_ROWS
    assert all(c["board"] == "2rx" for c in data.changes)
    refs = {r[0] for s in secs for r in s["rows"]}
    for c in data.changes:
        if c["change"] == "new line":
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
        # the owner column of Risks and actions uses the standard's owner "You" (docs/design-review-decks.md)
        txt = json.dumps({k: ([[c for c in r if c != "You"] for r in v] if k == "rows" else v)
                          for k, v in s.items() if k != "sources"})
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
    dt.draw_template_deck(template, deck["slides"], build)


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
