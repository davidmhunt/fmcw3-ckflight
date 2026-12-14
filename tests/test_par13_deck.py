"""par-22 step 4: the slide list of "Changes to the existing 2-RX board" (analysis/13_parts_final/deck_gen.py).

The slide list is made from decisions.yaml, the target set, parts/out/routes.csv and the diff of
upstream's schematic against kicad/ (net_changes.py, kicad-cli). The last test draws the committed
deck.yaml on the template when the template file and the figures of a build are present.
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
ROWS, ERRORS = deck_gen.net_diff()
SLIDES = deck_gen.slides(DEC, TS, {"variants_1rx": {}})
TITLES = [s["title"] for s in SLIDES]
CHANGES = [s for s in SLIDES if str(s.get("tag", "")).startswith("Change ")]
BACKUP = TITLES.index("Backup")
SHELVED = [s for s in SLIDES if s["title"].startswith("The 1-RX items, shelved")]


def test_the_build_diff_is_clean():
    """A change with no decision, or a decision with no change, fails the build."""
    assert not ERRORS, ERRORS


def test_opening_slides_in_order():
    assert SLIDES[0]["layout"] == "title" and SLIDES[0]["subtitle"] == "Prepared by: David Hunt"
    assert SLIDES[0]["title"] == "Changes to the existing 2-RX board"
    assert SLIDES[1]["title"] == "Purpose and decisions needed"
    assert SLIDES[2]["title"].startswith("Bottom line") and SLIDES[3]["title"].startswith("Bottom line")
    assert len(SLIDES[1]["bullets"]) == 3 + len(DEC["review"]["asks"])      # purpose, scope, then each ask
    assert all(a["rec"].startswith("Recommend") for a in DEC["review"]["asks"])


def test_change_list_equals_the_net_diff():
    """Deck 13's change slides are exactly the decisions the diff of upstream against kicad/ matched."""
    assert {s["change"] for s in CHANGES} == deck_gen.change_ids(ROWS)
    assert len(CHANGES) == len(deck_gen.change_ids(ROWS))
    assert [s["tag"] for s in CHANGES] == [f"Change {k}" for k in range(1, len(CHANGES) + 1)]
    # the summary row of the diff: field-only changes are not slides
    structural = {r["ref"] for r in ROWS if r["kind"] != "fields"}
    fields = {r["ref"] for r in ROWS if r["kind"] == "fields"}
    assert structural and fields
    assert not structural & fields


def test_every_structural_change_is_on_a_slide_of_its_decision():
    on_slide = {s["change"] for s in CHANGES}
    for r in ROWS:
        if r["kind"] != "fields":
            assert r["items"] and set(r["items"]) <= on_slide, r


def test_changes_with_a_decision_or_a_risk_come_first():
    rank = [deck_gen.PILL_RANK[DEC["review"]["changes"][s["change"]]["pill"]] for s in CHANGES]
    assert rank == sorted(rank)
    first_meets = next(i for i, r in enumerate(rank) if r == 2)
    assert all(r < 2 for r in rank[:first_meets]) and all(r == 2 for r in rank[first_meets:])
    assert rank[0] == 0                     # a decision is the first change


def test_every_change_shows_upstream_now_why_fallback_sourcing_and_status():
    for s in CHANGES:
        assert s["layout"] == "followup" and s["figure"]
        labels = [f[0] for f in s["fields"]]
        for want in ("Upstream", "Now", "Why", "Fallback", "Sourcing", "Status"):
            assert want in labels, (s["title"], want)
        for lab, val in s["fields"]:
            assert str(val).strip(), (s["title"], lab)
        ch = DEC["review"]["changes"][s["change"]]
        assert ("Decision" in labels or "Risk" in labels) == bool(ch["open"]), s["title"]
        assert ch["pill"] in deck_gen.PILL_FILL


def test_sourcing_rows_carry_the_day_of_the_check_and_u30_is_held():
    rt = deck_gen.rd.load()
    for s in CHANGES:
        sourcing = dict(s["fields"])["Sourcing"]
        assert f"checked {rt.db}" in sourcing or "Not bought" in sourcing, s["title"]
        assert "UTC" not in sourcing
    fpga = next(s for s in CHANGES if s["title"].startswith("FPGA"))
    assert "4 held" in dict(fpga["fields"])["Sourcing"]
    assert "XC7A100T-1FTG256I" in dict(fpga["fields"])["Sourcing"]


def test_bottom_line_lists_every_change_once_with_its_slide():
    rows = [r for s in SLIDES[2:4] for r in s["rows"] if r[0].startswith("Change ")]
    assert [r[0] for r in rows] == [s["tag"] for s in CHANGES]
    for r, s in zip(rows, CHANGES):
        assert int(r[4]) == SLIDES.index(s) + 1, r
        assert r[2] == DEC["review"]["changes"][s["change"]]["pill"]
    assert all(len(s["rows"]) <= 12 for s in SLIDES[2:4])
    allrow = SLIDES[3]["rows"][-1]
    assert allrow[0] == "All" and str(deck_gen.field_summary(ROWS)[1]) in allrow[1]     # the field-only summary row


def test_sections_and_closing_slide():
    i = {t: n for n, t in enumerate(TITLES)}
    assert i["Backup"] > TITLES.index(next(t for t in TITLES if t.startswith("Risks and actions")))
    closing = SLIDES[BACKUP - 1]
    assert "analys" in closing["title"].lower() and "added to this deck" in closing["title"]
    assert "one review of changes" in json.dumps(closing["bullets"])
    assert SLIDES[BACKUP - 2]["title"].startswith("Risks and actions")
    assert SLIDES[BACKUP - 3]["title"].startswith("Decisions of 2026-12-03")
    assert SLIDES[-1]["title"] == "How to reproduce"
    assert "Design targets" in TITLES[BACKUP + 1:]


def test_decisions_of_2026_12_03_carry_their_fallbacks():
    s = next(x for x in SLIDES if x["title"].startswith("Decisions of 2026-12-03"))
    assert s["head"] == ["Date", "Decision", "Why", "Fallback"]
    text = json.dumps(s["rows"])
    for want in ("LTC2292", "AD9238", "LP5907", "LP2985A", "PAT1220"):
        assert want in text, want
    assert all(all(c.strip() for c in r) for r in s["rows"])


def test_the_1rx_is_one_backup_slide():
    assert len(SHELVED) == 1 and SLIDES.index(SHELVED[0]) > BACKUP
    for s in SLIDES:
        if s is not SHELVED[0]:
            assert "1-RX" not in json.dumps(s), s["title"]
    shelved_ids = {it["id"] for it in DEC["items"] if it.get("shelved")}
    assert {int(r[0]) for r in SHELVED[0]["rows"]} == shelved_ids


def test_every_risk_has_an_owner_and_a_gate():
    s = next(x for x in SLIDES if x["title"].startswith("Risks and actions"))
    assert len(s["rows"]) <= 12
    for r in s["rows"]:
        assert r[1] in ("You", "Analysis", "Firmware", "Layout") and r[2].strip() and r[3].strip(), r


def test_deck_is_a_reference_design_review_deck():
    data = yaml.safe_load((ADIR / "deck.yaml").read_text())
    assert data["standard"] == "design-review" and data["reference"] is True


def test_targets_in_plain_words_with_parameter_names():
    s = next(x for x in SLIDES if x.get("targets"))
    rows = {r[2]: r for r in s["rows"] if r[1]}
    for key in tg.params(TS):
        assert key in rows, key
    assert rows["tx_power_dbm"][0] == "Transmit power"
    assert rows["tx_power_dbm"][1] == "24.4 dBm (275 mW)"      # set 2026-12-08 (was 25 dBm)
    assert rows["chirp_bandwidth_hz"][1] == "300 MHz"
    heads = [r[0] for r in s["rows"] if not r[1]]
    assert heads[0].startswith("Required") and heads[1].startswith("Optional")


def test_parts_table_lists_every_2rx_line():
    rt = deck_gen.rd.load()
    s = next(x for x in SLIDES if x["title"].startswith("Every 2-RX line"))
    assert len(s["rows"]) == len(rt.lines)
    assert {r[1] for r in s["rows"]} == {r["mpn"] for r in rt.lines}


def test_no_consign_or_jlc_stock_only_wording():
    text = json.dumps(SLIDES) + (ADIR / "writeup.md").read_text() + (ADIR / "decisions.yaml").read_text()
    assert not re.search(r"(?i)consign", text)
    assert "JLC stock only" not in text


def test_no_second_person_in_slide_text():
    words = re.compile(r"\byou(r|rs)?\b", re.I)
    for s in SLIDES:
        s = dict(s)
        if s["title"].startswith("Risks and actions"):      # the owner column uses "You" (docs/design-review-decks.md)
            s["rows"] = [[c for i, c in enumerate(r) if i != 1] for r in s["rows"]]
        txt = json.dumps({k: v for k, v in s.items() if k != "sources"})
        assert not words.search(txt), (s.get("title"), words.search(txt).group(0))


def test_deck_gen_stops_on_a_change_without_a_slide_or_a_slide_without_a_change():
    rows = list(ROWS)
    extra = dict(rows[0], items=["no-such-change"])
    with pytest.raises(SystemExit, match="no-such-change"):
        deck_gen.ordered_changes(DEC, rows + [extra], [])
    cut = [r for r in rows if 3 not in r["items"]]
    with pytest.raises(SystemExit, match="review.changes has 3"):
        deck_gen.ordered_changes(DEC, cut, [])
    with pytest.raises(SystemExit, match="boom"):
        deck_gen.ordered_changes(DEC, rows, ["boom"])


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
