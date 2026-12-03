"""par-14 step 3: the parts-availability deck and report (analysis/14_parts_availability).

The slide list is made from the latest snapshot under parts/out/availability/ and actions.yaml, so
these tests need no KiCad. The overflow test draws the committed deck.yaml on the template when the
template file and the figures of a build are present.
"""
import csv
import datetime as dt
import json
import re
import shutil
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
SECOND_PERSON = re.compile(r"\byou(r|rs|rself)?\b", re.I)


@pytest.fixture(scope="module")
def built():
    data = ad.load()
    items = ad.items_or_die(data, warn=lambda m: None)
    return data, items, dg.slides(data, items)


def item_of(title: str):
    head = title.split(". ", 1)[0]
    return int(head) if head.isdigit() else None


# ------------------------------------------------------------------------------ coverage
def test_every_flagged_line_has_an_outline_row_a_section_and_a_followup(built):
    data, items, slides = built
    outline = [r for s in slides if s["layout"] == "outline_status" for r in s["rows"]]
    flagged = [("line", r) for r in data.flagged_lines()] + [("shared", s) for s in data.flagged_shared()]
    assert flagged, "the snapshot flags nothing: the test has nothing to check"
    for kind, x in flagged:
        it = next(i for i in items if (x in i.flagged if kind == "line" else i.shared is x))
        row = next(r for r in outline if r["n"] == it.n)
        assert row["title"] == it.text("title")
        assert row["status"] == data.label(it.status)
        mine = [s for s in slides if item_of(s["title"]) == it.n]
        assert mine[0]["layout"] == "summary", it.e["key"]
        assert mine[-1]["layout"] == "followup", it.e["key"]
        labels = [f[0] for f in mine[-1]["fields"]]
        assert labels == ["Issue", "Why it matters", "What is known", "Ways to close it", "Where it closes",
                          "Decision needed"]
        assert any(s["layout"] in ("figure", "figure_bullets") for s in mine[1:-1]) or not dg.chart_name(it)


def test_sections_follow_the_outline_order_and_the_mockup_order(built):
    data, items, slides = built
    lay = [s["layout"] for s in slides]
    assert lay[:3] == ["title", "glance", "method"]
    first_item = next(i for i, s in enumerate(slides) if item_of(s["title"]) == 1)
    assert set(lay[3:first_item - 1]) == {"outline_status"}
    assert slides[first_item - 1]["title"] == "Stock margin of every line"
    nums = [item_of(s["title"]) for s in slides if item_of(s["title"])]
    assert nums == sorted(nums) and set(nums) == {it.n for it in items}
    tail = [s["title"] for s in slides[first_item:] if item_of(s["title"]) is None]
    assert tail[0].startswith("Closest calls") and tail[1].startswith("Both boards draw")
    assert tail[2] == "Parts bought outside JLC stock" and tail[3].startswith("What changed since")
    assert tail[4] == "How to reproduce: rerun the check"
    assert [t for t in tail[5:]] == ["Appendix: every line on the 2-RX", "Appendix: every line on the 1-RX"]


def test_built_deck_adds_no_target_slides_between_title_and_glance(built, tmp_path):
    data, items, slides = built
    assert yaml.safe_load(dg.render(data, items))["targets"] is False
    assert br.with_targets_slide(slides, tmp_path, {"name": "x"}, enabled=False) == slides
    assert br.wants_targets(ADIR) is False


def test_appendix_lists_every_line_of_each_board(built):
    data, _, slides = built
    for s in (x for x in slides if x["title"].startswith("Appendix")):
        board = "2rx" if "2-RX" in s["title"] else "1rx"
        assert len(s["rows"]) == sum(r["board"] == board for r in data.all_lines)


def test_closest_calls_are_the_lowest_ok_ratios(built):
    data, _, slides = built
    rows = next(s for s in slides if s["title"].startswith("Closest calls"))["rows"]
    ok = sorted(r["ratio"] for r in data.lines if r["status"] == "ok" and r["ratio"] is not None)
    assert len(rows) == min(ad.CLOSEST, len(ok))
    assert [float(r[-1].split()[0]) for r in rows] == [float(f"{x:.0f}") for x in ok[:len(rows)]]


def test_glance_and_report_name_the_database_date_its_lag_and_the_digikey_source(built):
    data, _, slides = built
    facts = dict(slides[1]["facts"])
    assert data.db in facts["JLC stock"] and "can lag" in facts["JLC stock"]
    assert facts["DigiKey stock"].startswith(("live on", "cached answers only"))


# ------------------------------------------------------------------------------ actions.yaml rules
def test_a_flagged_line_without_an_entry_stops_the_build(built):
    data, items, _ = built
    entries = ad.load_actions()
    drop = items[0].e["key"]
    with pytest.raises(SystemExit) as e:
        ad.items_or_die(data, [x for x in entries if x["key"] != drop], warn=lambda m: None)
    assert "no entry in actions.yaml" in str(e.value)
    assert items[0].e["refs"] in str(e.value)


def test_an_entry_on_a_line_that_is_not_flagged_warns(built):
    data, items, _ = built
    ok = next(r for r in data.lines if r["status"] == "ok" and data.shared_of(r["refs"]) is None)
    extra = dict(items[0].e, key="stale", boards=[ok["board"]], refs=ok["refs"])
    warned = []
    got = ad.items_or_die(data, ad.load_actions() + [extra], warn=warned.append)
    assert [i.e["key"] for i in got] == [i.e["key"] for i in items]
    assert any("'stale'" in w and "covers no flagged line" in w for w in warned)


def test_an_unknown_token_or_a_missing_field_stops_the_build(built):
    data, _, _ = built
    entries = ad.load_actions()
    bad = [dict(e) for e in entries]
    bad[0]["why"] = "{no_such_token}"
    with pytest.raises(SystemExit, match="no_such_token"):
        ad.items_or_die(data, bad, warn=lambda m: None)
    short = [dict(e) for e in entries]
    del short[0]["decision"]
    with pytest.raises(ad.ActionsError, match="lacks decision"):
        tmp = ADIR / "build" / "_actions_test.yaml"
        tmp.parent.mkdir(exist_ok=True)
        tmp.write_text(yaml.safe_dump({"items": short}))
        try:
            ad.load_actions(tmp)
        finally:
            tmp.unlink()


def test_a_line_without_a_recorded_fallback_needs_one_in_actions_yaml(built):
    data, items, _ = built
    it = next(i for i in items if i.needs_fallback_text())
    entries = [dict(e) for e in ad.load_actions()]
    next(e for e in entries if e["key"] == it.e["key"]).pop("fallback")
    with pytest.raises(SystemExit, match="needs a 'fallback'"):
        ad.items_or_die(data, entries, warn=lambda m: None)


# ------------------------------------------------------------------------------ the record files
def test_committed_deck_yaml_is_the_generated_one(built):
    data, items, _ = built
    assert (ADIR / "deck.yaml").read_text() == dg.render(data, items)
    assert yaml.safe_load((ADIR / "deck.yaml").read_text())["template"] == dg.TEMPLATE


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


# ------------------------------------------------------------------------------ snapshot formats
def test_a_rev_a_snapshot_reads_the_same_as_the_older_one(tmp_path, monkeypatch):
    """The latest snapshot may predate the Rev A statuses; one written by today's tool (with
    shared.csv and the new changes.csv) gives the same flagged lines and items."""
    old = ad.snapshot_folder()
    base = tmp_path / "availability"
    shutil.copytree(old, base / old.name)
    raw = ad.av.read_lines(old)
    lines = []
    for r in raw:
        n = ad.normalise(r)
        lines.append({**r, "build_need": n["build_need"], "status": n["status"]})
    inv = {}
    for r in ad.av.fp.load_inventory():
        inv[r["lcsc"]] = inv.get(r["lcsc"], 0) + int(r["qty"])
    summ = json.loads((old / "summary.json").read_text())
    ad.av.write_snapshot(base, dt.date(2099, 1, 1), lines,
                         {"jlc_db_date": summ["jlc_database_date"], "dk_mode": summ["digikey"],
                          "boards": summ["boards"], "spares": summ["spares"], "inventory": inv}, "test")
    monkeypatch.setenv("FMCW_AVAIL_DIR", str(base))
    monkeypatch.delenv("FMCW_AVAIL_SNAPSHOT", raising=False)
    new = ad.load()
    assert new.name == "2099-01-01" and new.prev_name == old.name
    assert new.shared_source.endswith("shared.csv")
    monkeypatch.setenv("FMCW_AVAIL_DIR", str(base))
    monkeypatch.setenv("FMCW_AVAIL_SNAPSHOT", str(base / old.name))
    prev = ad.load()
    key = lambda r: (r["board"], r["refs"], r["status"])  # noqa: E731
    assert sorted(map(key, new.flagged_lines())) == sorted(map(key, prev.flagged_lines()))
    assert sorted(s["mpn"] for s in new.flagged_shared()) == sorted(s["mpn"] for s in prev.flagged_shared())
    a = ad.items_or_die(new, warn=lambda m: None)
    b = ad.items_or_die(prev, warn=lambda m: None)
    assert [i.e["key"] for i in a] == [i.e["key"] for i in b]
    slides = dg.slides(new, a)
    ch = next(s for s in slides if s["title"].startswith("What changed since"))
    assert ch["title"] == f"What changed since {old.name}"
    with open(base / "2099-01-01" / "changes.csv", newline="") as fh:
        assert "under_100x" in next(csv.reader(fh))
