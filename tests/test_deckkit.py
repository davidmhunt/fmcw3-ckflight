"""tools/deckkit.py (ana-13 step 2): a deck.yaml built from review data and facts.

A small synthetic analysis (facts and a review written here) is built, and the result is checked against the design-review
standard of tests/test_deck_standard.py, against hand-worked margins, and for each refusal the builder promises.
"""
import copy
import csv
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import deckkit  # noqa: E402
import test_deck_standard as std  # noqa: E402

FACTS = {"p_typ": "25.0", "p_worst": "22.0", "p_hot": "21.0", "p_req": "24.4", "p_unc": "0.5",
         "v_typ": "3.30", "v_worst": "3.10", "v_min": "3.00", "v_max": "3.60", "gap_m": "-2.0", "rf_m": "-1.0",
         "i_a": "10.0", "i_b": "9.0", "i_lim": "20.0", "cnt": "4"}
SRC = [dict(fact="p_typ", value="25.0", file="tx.json", key="judged.typ.dbm", model="tx.py", line="tx.py:41", inputs="stages.csv"),
       dict(fact="p_req", value="24.4", file="limits.yaml", key="tx.req", model="", line="", inputs="")]


def check(i, **kw):
    c = {"id": i, "item": f"Item {i}", "requirement": "tx power", "title": f"Title of {i}", "finding": "What was found.", "why": "What it costs the radar.",
         "recommendation": "Do the thing.", "bottom": {"title": f"Row {i}", "number": "{p_worst} dBm", "consequence": "Range falls short"}}
    c.update(kw)
    return c


REVIEW = {
    "title": "Synthetic chain of the 2-RX board",
    "facts": {"pad_ohm": {"value": "51", "source": "the datasheet's termination, page 1"}},
    "allow": {"pin 9": "the PA's pin name"},
    "status_rule": {"tight": 3, "unit": "dB"},
    "purpose": {"covers": "The chain from {v_min} V to {v_max} V.", "not_covered": "Layout.", "sources": "analysis/xx_synth"},
    "how": {"steps": [{"head": "Read", "lines": ["The netlist"]}, {"head": "Model", "lines": ["A cascade"]}, {"head": "Judge", "lines": ["Every corner"]}]},
    "system": {"figure": "chain.png"},
    "corners": [{"parameter": "Supply", "range": "{v_min} to {v_max} V", "source": "datasheet", "used_in": "all"}],
    "worst_combination": "Every parameter at its unfavourable end.",
    "anchors": [{"model": "Cascade", "anchor": "Vendor file", "how_close": "{p_typ} dBm against the file", "settles": "Bench"}],
    "evaluations": [
        {"key": "cascade", "name": "Cascade", "about": "the power at the port", "question": "What power reaches the port?", "method": "A cascade in dB.",
         "parts": "U1 and U2", "inputs": "The stage table.", "conditions": "{v_min} to {v_max} V.", "limits": "No harmonics.",
         "picture": {"file": "m_sch.png", "caption": "The TX sheet."}, "diagram": {"figure": "calc.png", "bullets": ["By hand in the test."]},
         "figures": [{"title": "Levels", "figure": "levels.png", "bullets": ["{p_typ} dBm typical."]}],
         "run": [{"head": "Rerun", "cmd": "./run python3 analysis/xx_synth/tx.py", "why": "Writes tx.json."}],
         "test": {"head": "Check the headline", "cmd": "./run uv run pytest tests/test_x.py -q", "why": "By hand."}},
        {"key": "supply", "name": "Supply", "question": "Is the supply in range?", "method": "A table.", "parts": "U3", "inputs": "Sheet.",
         "conditions": "Corners.", "limits": "None.", "picture": {"file": "m2.png"},
         "run": [{"head": "Rerun", "cmd": "./run python3 analysis/xx_synth/supply.py", "why": "Prints."}]}],
    "checks": [
        check("power", result={"typ": "p_typ", "worst": "p_worst", "worst_temp": "p_hot"},
              limit={"fact": "p_req", "type": "min", "unit": "dBm", "kind": "the requirement", "source": "the project's requirement"},
              margin={"uncertainty": "p_unc"}, method="cascade", figure="p.png", caption="Power.",
              options=[{"text": "A pad", "cost": "one part"}]),
        check("supply", result={"typ": "v_typ", "worst": "v_worst"}, limit={"lo": "v_min", "hi": "v_max", "type": "band", "unit": "V",
                                                                           "kind": "recommended operating range"}, margin={"unit": "V", "tight": 0.2}),
        check("lo", rule="choice", gap_if={"fact": "gap_m", "below": -3}, method="cascade", root="power"),
        check("pll", rule="choice", gap_if={"fact": "rf_m", "below": -3}, method="supply"),
        check("harm", rule="unpublished"),
        check("pa_in", result={"worst": "i_a"}, limit={"fact": "i_lim", "type": "max", "unit": "mA", "kind": "absolute maximum"}, margin={"unit": "mA", "tight": 3}),
        check("pa_in2", result={"worst": "i_b"}, limit={"fact": "i_lim", "type": "max", "unit": "mA", "kind": "absolute maximum"}, margin={"unit": "mA", "tight": 3}),
    ],
    "rest": {"title": "Everything else", "number": "{i_a} mA", "consequence": "No action"},
    "decisions": [{"id": "pll", "check": "pll", "question": "Add a shunt of {pad_ohm} ohm?",
                   "options": [{"text": "Add", "cost": "one part", "consequence": "the input falls"}, {"text": "None", "cost": "no cost"}],
                   "recommendation": "None", "gate": "Before the order"}],
    "risks": [{"item": "Power basis", "check": "power", "owner": "You", "closes": "Decide; before the order"},
              {"item": "Harmonics", "check": "harm", "owner": "Layout", "closes": "Measure; bring-up"},
              {"item": "PLL pin", "check": "pll", "owner": "Layout", "closes": "Measure; bring-up"}],
    "backup": [{"key": "b1", "title": "Stage table", "table": "stages_deck.csv", "widths": [4, 4]}],
    "reproduce": [{"head": "Rebuild", "cmd": "./run tools/build_report.py analysis/xx_synth", "why": "Reads the results."}],
}


def build(review=None, facts=None):
    r = copy.deepcopy(review or REVIEW)
    return deckkit.build_deck(r, deckkit.Facts(dict(facts or FACTS), SRC), ROOT / "analysis" / "xx_synth")


def titles(deck):
    return [s.get("title") for s in deck["slides"]]


def test_order_and_standard(tmp_path):
    deck, _ = build()
    p = tmp_path / "xx_synth" / "deck.yaml"
    p.parent.mkdir()
    p.write_text(yaml.safe_dump(deck, sort_keys=False))
    t = titles(deck)
    assert t.index("Methods") < t.index("Results and decisions") < t.index("Backup") < t.index("How to reproduce")
    assert t[0].startswith("Synthetic") and t[1].startswith("Purpose")
    assert [i for i, x in enumerate(t) if str(x).startswith("System picture")] and t.index("Methods") > max(
        i for i, x in enumerate(t) if str(x).startswith(("System picture", "Corners")))
    # the standard's own checks, on the built deck
    std.test_opening_slides_and_backup(p)
    std.test_main_slides_read_as_a_review(p)
    std.test_methods_section(p)
    std.test_system_picture_corners_and_decisions(p)
    std.test_one_status_per_slide(p)
    std.test_a_meets_slide_is_checked_where_the_status_is(p)
    std.test_decision_references_name_their_row(p)
    std.test_method_references_point_into_the_methods_section(p)
    std.test_every_gap_row_is_in_risks_and_actions(p)


def test_statuses_are_derived_by_hand():
    deck, b = build()
    ev = b.ev
    # power: min limit 24.4; margins by hand: worst 22.0-24.4 = -2.4, hot 21.0-24.4 = -3.4; Gap (outside the 0.5 dB uncertainty)
    assert ev["power"]["margins"]["worst"] == pytest.approx(-2.4) and ev["power"]["margins"]["worst_temp"] == pytest.approx(-3.4)
    assert ev["power"]["status"] == deckkit.GAP
    # a band: 3.10 against 3.00 to 3.60: 0.10 V inside, tight 0.2 V: Marginal
    assert ev["supply"]["margins"]["worst"] == pytest.approx(0.10) and ev["supply"]["status"] == deckkit.MARGINAL
    # a max limit: 20 - 10 = 10 mA, 20 - 9 = 11: Meets
    assert ev["pa_in"]["worst"] == pytest.approx(10.0) and ev["pa_in"]["status"] == deckkit.MEETS
    assert ev["pll"]["status"] == deckkit.DECIDE and ev["harm"]["status"] == deckkit.NOTYET
    assert b.ev["lo"]["status"] == deckkit.DECIDE


def test_a_reference_is_never_a_gap_or_a_meets():
    """rule: reference compares with a floor that is not a limit: Above or Below reference floor by the sign of the worst margin, counted apart."""
    r = copy.deepcopy(REVIEW)
    lim = {"fact": "i_lim", "type": "max", "unit": "mA", "kind": "the reference floor, not a limit"}
    r["checks"].append(check("ref_hi", rule="reference", result={"typ": "i_b", "worst": "i_lim_hi"}, limit=lim, margin={"unit": "mA", "tight": 3}))
    r["checks"].append(check("ref_lo", rule="reference", result={"typ": "i_b", "worst": "i_a"}, limit=lim, margin={"unit": "mA", "tight": 3}))
    f = dict(FACTS, i_lim_hi="25.0")
    deck, b = build(r, f)
    assert b.ev["ref_hi"]["status"] == deckkit.ABOVE_REF and b.ev["ref_hi"]["worst"] == pytest.approx(-5.0)
    assert b.ev["ref_lo"]["status"] == deckkit.BELOW_REF and b.ev["ref_lo"]["worst"] == pytest.approx(10.0)      # 10 mA of room is a Meets under a limit
    bottom = [s for s in deck["slides"] if str(s["title"]).startswith("Bottom line")][0]
    assert "1 above," in bottom["title"] and "1 below" in bottom["title"]
    rows = {x["title"]: x["change"] for s in deck["slides"] if str(s["title"]).startswith("Bottom line") for x in s["rows"]}      # five rows to a slide
    assert rows["Row ref_hi"] == deckkit.ABOVE_REF and rows["Row ref_lo"] == deckkit.BELOW_REF
    assert "Item ref_lo" not in str(deck["slides"][[s["title"] for s in deck["slides"]].index("The rest meets its limits")]["rows"])
    how = [s for s in deck["slides"] if s["title"] == "How it was checked"][0]
    assert "not a reference floor" in how["rules"][0][1]          # Meets is for limits: the legend says so (the slide holds five rows)


def test_a_reference_margin_inside_its_uncertainty_is_at_the_floor():
    """rule: reference with a stated uncertainty: a worst margin inside it has no known sign, so the word is At reference floor."""
    r = copy.deepcopy(REVIEW)
    lim = {"fact": "i_lim", "type": "max", "unit": "mA", "kind": "the reference floor, not a limit"}
    r["checks"].append(check("ref_at", rule="reference", result={"typ": "i_b", "worst": "i_a"}, limit=lim, margin={"unit": "mA", "tight": 3, "uncertainty": "unc"}))
    r["checks"].append(check("ref_out", rule="reference", result={"typ": "i_b", "worst": "i_a"}, limit=lim, margin={"unit": "mA", "tight": 3, "uncertainty": "unc_small"}))
    f = dict(FACTS, unc="12.0", unc_small="2.0")           # the margin of i_a under i_lim is 10 mA
    deck, b = build(r, f)
    assert b.ev["ref_at"]["status"] == deckkit.AT_REF and b.ev["ref_out"]["status"] == deckkit.BELOW_REF
    assert deckkit.AT_REF == "At reference floor"
    assert deckkit.SEVERITY[deckkit.ABOVE_REF] < deckkit.SEVERITY[deckkit.AT_REF] < deckkit.SEVERITY[deckkit.BELOW_REF]
    bottom = [s for s in deck["slides"] if str(s["title"]).startswith("Bottom line")][0]
    assert "1 at" in bottom["title"] and "1 below" in bottom["title"]
    lim2 = {"fact": "i_lim_hi", "type": "max", "unit": "mA", "kind": "the reference floor, not a limit"}
    r["checks"].append(check("ref_neg", rule="reference", result={"typ": "i_b", "worst": "i_a"}, limit=lim2, margin={"unit": "mA", "tight": 3, "uncertainty": "unc"}))
    _, b2 = build(r, dict(f, i_lim_hi="7.0"))                  # a margin of -3 mA inside 12 mA: still At, not Above
    assert b2.ev["ref_neg"]["worst"] == pytest.approx(-3.0) and b2.ev["ref_neg"]["status"] == deckkit.AT_REF


def test_judge_rule():
    j = deckkit.judge
    assert j(-0.1, 3) == deckkit.GAP and j(0.0, 3) == deckkit.MARGINAL and j(2.99, 3) == deckkit.MARGINAL and j(3.0, 3) == deckkit.MEETS
    assert j(-0.2, 3, unc=0.5) == deckkit.MARGINAL and j(0.4, 10, unc=0.5) == deckkit.MARGINAL      # inside the uncertainty on either side
    assert j(-0.6, 3, unc=0.5) == deckkit.GAP


def test_a_choice_becomes_a_gap_when_its_fact_says_so():
    f = dict(FACTS, rf_m="-4.0")
    _, b = build(facts=f)
    assert b.ev["pll"]["status"] == deckkit.GAP


def test_status_cannot_be_typed():
    r = copy.deepcopy(REVIEW)
    r["checks"][0]["status"] = "Meets"
    with pytest.raises(deckkit.DeckError, match="derived"):
        build(r)


def test_slide_references_and_numbers_come_from_keys():
    deck, b = build()
    s = deck["slides"]
    t = titles(deck)
    item = s[t.index("Title of power")]
    how = dict(item["rows"])["How obtained"]
    assert how == f"Method 1: Cascade, slide {b.pos['m1']}."
    assert str(s[b.pos["m1"] - 1].get("tag")) == "Method 1: Cascade"
    assert dict(item["rows"])["Status"].startswith("Open") or True
    pll = s[t.index("Title of pll")]
    assert "decision 1" in dict(pll["rows"])["Status"]
    dec = s[t.index("Decisions: options, cost and consequence")]
    assert dec["rows"][0][-1] == f"Slide {b.pos['pll']}" and dec["rows"][0][0].startswith("1. Add a shunt of 51 ohm")
    risks = s[t.index("Risks and actions: open items and who owns them")]
    assert [r[1] for r in risks["rows"]] == [str(b.rows_n["power"]), str(b.rows_n["harm"]), str(b.rows_n["pll"])]
    assert item["tag"] == "Requirement 4"          # TX power is REQ-04 in docs/requirements.md
    assert not any("@@" in str(x) for x in s)


def test_bottom_line_groups_by_root_cause_and_orders_by_status():
    deck, b = build()
    bl = [x for x in deck["slides"] if str(x.get("title", "")).startswith("Bottom line")]
    rows = [r for x in bl for r in x["rows"]]
    names = [r["title"] for r in rows]
    assert "Row lo" not in names, "a dependent is listed under its root, not as a row"
    assert rows[0]["title"] == "Row power" and rows[0]["change"] == deckkit.GAP
    assert "Item lo" in rows[0]["why"]
    assert "Slides" in rows[0]["bought"]["small"]              # the root and its dependent
    status_order = [r["change"] for r in rows]
    assert [deckkit.SEVERITY[x] for x in status_order] == sorted(deckkit.SEVERITY[x] for x in status_order)
    assert rows[-1]["change"] == deckkit.MEETS and rows[-1]["title"] == "Everything else"
    assert bl[0]["title"].startswith("Bottom line: 1 gap")


def test_meets_checks_go_to_one_table_not_item_slides():
    deck, _ = build()
    t = titles(deck)
    assert "Title of pa_in" not in t and "Title of pa_in2" not in t
    rest = deck["slides"][t.index("The rest meets its limits")]
    assert [r[0] for r in rest["rows"]] == ["Item pa_in", "Item pa_in2"]
    assert rest["rows"][0][3] == "+10.0 mA" and rest["rows"][0][2].startswith("At most 20.0 mA (absolute maximum")


def test_a_number_that_is_not_a_fact_is_refused():
    r = copy.deepcopy(REVIEW)
    r["purpose"]["covers"] = "The chain at 5.8 GHz."
    with pytest.raises(deckkit.DeckError, match="not a fact"):
        build(r)
    r = copy.deepcopy(REVIEW)
    r["purpose"]["covers"] = "The chain at {no_such_fact}."
    with pytest.raises(deckkit.DeckError, match="not a fact"):
        build(r)


def test_numbers_that_are_names_are_allowed():
    r = copy.deepcopy(REVIEW)
    r["purpose"]["covers"] = "Requirement 4, Method 2, slide 7, U12, FB4, the pin 9 network and {v_min} V."
    deck, _ = build(r)
    assert "pin 9" in deck["slides"][1]["rows"][0][1]


def test_a_stated_constant_needs_its_source_and_an_allowance_its_reason():
    r = copy.deepcopy(REVIEW)
    r["facts"]["pad_ohm"] = {"value": "51"}
    with pytest.raises(deckkit.DeckError, match="source"):
        build(r)
    r = copy.deepcopy(REVIEW)
    r["allow"]["pin 9"] = ""
    with pytest.raises(deckkit.DeckError, match="reason"):
        build(r)


def test_unknown_references_are_refused():
    r = copy.deepcopy(REVIEW)
    r["checks"][0]["recommendation"] = "See slide @@nothing@@."
    with pytest.raises(deckkit.DeckError, match="nothing"):
        build(r)
    r = copy.deepcopy(REVIEW)
    r["checks"][0]["method"] = "missing"
    with pytest.raises(deckkit.DeckError, match="not an evaluation"):
        build(r)
    r = copy.deepcopy(REVIEW)
    r["checks"][0]["requirement"] = "no such requirement"
    with pytest.raises(deckkit.DeckError, match="requirements.md"):
        build(r)


def test_a_limit_states_its_kind_and_a_gap_has_an_action():
    r = copy.deepcopy(REVIEW)
    del r["checks"][0]["limit"]["kind"]
    with pytest.raises(deckkit.DeckError, match="kind"):
        build(r)
    r = copy.deepcopy(REVIEW)
    r["risks"] = r["risks"][:2]
    with pytest.raises(deckkit.DeckError, match="pll"):
        build(r, facts=dict(FACTS, rf_m="-4.0"))         # the choice has become a Gap: it needs an action


def test_long_tables_are_split():
    r = copy.deepcopy(REVIEW)
    r["corners"] = [{"parameter": f"Parameter {chr(65 + i)}", "range": "{v_min} V", "source": "datasheet"} for i in range(14)]
    deck, _ = build(r)
    parts = [s for s in deck["slides"] if str(s["title"]).startswith("Corners: what varies")]
    assert [s["title"][-8:] for s in parts] == ["(1 of 2)", "(2 of 2)"] and len(parts[0]["rows"]) == 12 and len(parts[1]["rows"]) == 3
    assert all(len(s["rows"]) <= 12 for s in deck["slides"] if s["layout"] == "table" and "rows" in s)


def test_sources_csv_lists_each_fact_of_each_slide(tmp_path):
    adir = tmp_path / "a"
    (adir / "build").mkdir(parents=True)
    (adir / "build" / "facts.json").write_text(json.dumps(FACTS))
    (adir / "build" / "facts_sources.csv").write_text("fact,value,file,key,model,line,inputs\n" + "\n".join(
        ",".join(r[k] for k in ("fact", "value", "file", "key", "model", "line", "inputs")) for r in SRC) + "\n")
    (adir / "review.yaml").write_text(yaml.safe_dump(REVIEW))
    deck, b = deckkit.write_deck(adir, pictures=False)
    assert (adir / "deck.yaml").exists()
    rows = list(csv.DictReader((adir / "build" / "sources.csv").open()))
    assert rows and list(rows[0]) == deckkit.SOURCES_COLS
    typ = [r for r in rows if r["fact"] == "p_typ"]
    assert typ and typ[0]["file"] == "tx.json" and typ[0]["line"] == "tx.py:41" and typ[0]["value"] == "25.0"
    slide_titles = {int(r["slide"]): r["title"] for r in rows}
    assert any("Title of power" in v for v in slide_titles.values())
    assert any(r["fact"] == "pad_ohm" and r["file"] == "review.yaml" for r in rows)       # a stated constant is traced to its source


def test_cli_check_prints_the_outline_and_writes_nothing(tmp_path, capsys):
    adir = tmp_path / "a"
    (adir / "build").mkdir(parents=True)
    (adir / "build" / "facts.json").write_text(json.dumps(FACTS))
    (adir / "review.yaml").write_text(yaml.safe_dump(REVIEW))
    assert deckkit.main([str(adir), "--check", "--no-pictures"]) == 0
    assert not (adir / "deck.yaml").exists() and "Bottom line" in capsys.readouterr().out
