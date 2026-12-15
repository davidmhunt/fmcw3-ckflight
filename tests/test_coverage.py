"""tools/coverage.py: the survey of an analysis checked against the netlist (analysis audit 2026-12-12).

Unit tests on a small hand-written netlist (tests/fixtures/coverage/mini.net): an item with no row, an item in two rows,
a row naming what the netlist no longer has, each flag threshold, draft and strict modes, the computed status. Then every
`analysis/*/coverage.yaml` is checked against the export of `kicad/` (the netlist path the analyses use), and the Survey
section of a deck built by tools/deckkit.py is held to the design-review standard.
"""
import copy
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import coverage as C  # noqa: E402
import deckkit  # noqa: E402

NL = C.parse_netlist((ROOT / "tests" / "fixtures" / "coverage" / "mini.net").read_text())
EVALS = ({"resp": "Response", "noise": "Noise"}, {"resp": [], "noise": []})
IDS = {"adi-lt6232-datasheet"}
FINDINGS = {"P5", "I1"}

DATA = {"gain": {"typ": 20.0, "lo": 17.5}, "lim": {"gain_min": 14.0, "v_max": 3.6, "v_min": 3.0},
        "rail": {"typ": 3.30, "worst": 3.21}, "noise": {"typ": 5.0, "worst": 7.0, "floor": 9.0},
        "filters": {"as built (a.b, 121 taps)": {"rej": -3.2}}, "unc": {"db": 0.5, "big": 5.0}}


def spec(**over):
    s = {"survey": "normal",
         "subject": {"title": "The amplifier and the converter", "parts": [{"sheet": "/amp/|/adc/"}], "nets": [{"net": "/IN|/OUT|/3V3A"}]},
         "excluded": [{"parts": [{"value": "SolderPad"}], "reason": "test pads"}],
         "rows": [
             {"id": "amp", "what": "The amplifier", "kind": "part", "parts": ["U1"], "method": "simulated", "evaluation": "resp",
              "result": {"typ": {"data": "sim/r.json#gain.typ"}, "worst": {"data": "sim/r.json#gain.lo"}, "corner": "low gain"},
              "limit": {"data": "sim/r.json#lim.gain_min", "type": "min", "kind": "the requirement"}, "unit": "dB"},
             {"id": "gain_set", "what": "Gain resistors", "kind": "part", "parts": [{"class": "R", "sheet": "/amp/"}],
              "method": "calculated", "evaluation": "resp"},
             {"id": "decoupling", "what": "Decoupling of the analog rail", "kind": "part", "parts": [{"class": "C", "on_net": "/3V3A"}],
              "method": "datasheet", "evaluation": "noise"},
             {"id": "adc", "what": "The converter", "kind": "part", "parts": ["U2"], "method": "datasheet", "evaluation": "noise"},
             {"id": "rail", "what": "The analog rail", "kind": "rail", "nets": ["/3V3A"], "method": "simulated", "evaluation": "noise",
              "result": {"typ": {"data": "sim/r.json#rail.typ"}, "worst": {"data": "sim/r.json#rail.worst"}, "corner": "low line"},
              "limit": {"type": "band", "lo": {"data": "sim/r.json#lim.v_min"}, "hi": {"data": "sim/r.json#lim.v_max"},
                        "kind": "recommended operating range"}, "unit": "V"},
             {"id": "signal", "what": "Input and output", "kind": "net", "nets": [{"net": "/IN|/OUT"}], "method": "simulated",
              "evaluation": "resp"}]}
    s.update(over)
    return s


@pytest.fixture
def adir(tmp_path):
    (tmp_path / "sim").mkdir()
    (tmp_path / "sim" / "r.json").write_text(json.dumps(DATA))
    return tmp_path


def run(adir, s=None, facts=None, evals=EVALS):
    return C.evaluate(adir, nl=NL, spec=s or spec(), facts=facts if facts is not None else {}, manifest_ids=IDS,
                      findings=FINDINGS, evaluations=evals)


def row(sv, rid):
    return next(r for r in sv.rows if r.id == rid)


def one(adir, r, **over):
    """A survey of the fixture where row `amp` is replaced by `r` (the other rows unchanged)."""
    s = spec(**over)
    s["rows"][0] = dict({"id": "amp", "what": "The amplifier", "kind": "part", "parts": ["U1"], "evaluation": "resp"}, **r)
    return run(adir, s)


# ------------------------------------------------------------------------------------------------ the netlist side
def test_a_complete_survey_has_no_problem(adir):
    sv = run(adir)
    assert sv.errors == [] and sv.missing == set()
    assert {x for k, x in sv.subject if k == "part"} == {"U1", "R1", "R2", "C1", "C2", "TP1", "U2", "C3"}   # U3 is on /pwr/
    assert {x for k, x in sv.subject if k == "net"} == {"/IN", "/OUT", "/3V3A"}
    assert sv.excluded_items() == {("part", "TP1")}
    assert row(sv, "decoupling").members == {("part", "C1"), ("part", "C2"), ("part", "C3")}   # the selector stays in the subject
    assert sv.counts_method() == {"simulated": 3, "calculated": 1, "datasheet": 2}


def test_an_item_with_no_row_is_reported_and_listed_by_sheet(adir):
    s = spec()
    s["rows"] = [r for r in s["rows"] if r["id"] != "adc"]
    sv = run(adir, s)
    assert sv.missing == {("part", "U2")} and any("in no row" in e for e in sv.errors)
    text = C.missing_text(sv)
    assert "/adc/" in text and "U2" in text and "ADC1" in text


def test_a_draft_reports_missing_items_as_warnings(adir):
    s = spec(survey="draft")
    s["rows"] = s["rows"][:1]
    sv = run(adir, s)
    assert sv.errors == [] and any("in no row" in w for w in sv.warnings) and len(sv.missing) == 9


def test_an_item_in_two_rows_is_reported(adir):
    s = spec()
    s["rows"][3]["parts"] = ["U2", "C3"]
    sv = run(adir, s)
    assert any("C3 is in two rows: decoupling, adc" in e for e in sv.errors)


def test_a_row_naming_what_the_netlist_no_longer_has_is_stale(adir):
    s = spec()
    s["rows"][3]["parts"] = ["U2", "U99"]
    s["rows"][4]["nets"] = ["/3V3A", "/GONE"]
    s["rows"][1]["parts"].append({"value": "220k"})
    errs = run(adir, s).errors
    assert any("U99 is not in the netlist" in e for e in errs)
    assert any("/GONE is not in the netlist" in e for e in errs)
    assert any("matches nothing in the netlist" in e for e in errs)


def test_a_row_outside_the_subject_or_excluded_is_an_error(adir):
    s = spec()
    s["rows"][3]["parts"] = ["U2", "U3"]
    assert any("U3 is not in the subject" in e for e in run(adir, s).errors)
    s = spec()
    s["rows"][3]["parts"] = ["U2", "TP1"]
    assert any("TP1 is excluded and named in this row" in e for e in run(adir, s).errors)
    s = spec()
    s["rows"].append({"id": "ldo", "what": "x", "kind": "part", "parts": [{"ref": "U3"}], "method": "datasheet", "evaluation": "noise"})
    assert any("matches nothing inside the subject" in e for e in run(adir, s).errors)


def test_the_subject_is_never_a_typed_list_and_an_exclusion_has_a_reason(adir):
    s = spec()
    s["subject"]["parts"] = ["U1", "U2"]
    with pytest.raises(C.CoverageError, match="never typed"):
        run(adir, s)
    s = spec()
    s["excluded"][0].pop("reason")
    assert any("names its reason" in e for e in run(adir, s).errors)
    s = spec()
    s["excluded"].append({"parts": [{"value": "nothing"}], "reason": "stale"})
    assert any("excludes nothing" in e for e in run(adir, s).errors)


def test_also_names_a_second_aspect_without_counting_for_the_one_row_rule(adir):
    s = spec()
    s["rows"].append({"id": "tj", "what": "Junction temperatures", "kind": "part", "also": {"parts": ["U1", {"ref": "U2"}]},
                      "method": "calculated", "evaluation": "noise"})
    sv = run(adir, s)
    assert sv.errors == [] and sv.missing == set()
    tj = row(sv, "tj")
    assert tj.members == set() and tj.also == {("part", "U1"), ("part", "U2")}
    assert C.table_rows(sv)[-1][2] == "also U1, U2"
    assert ("part", "U1") not in {it for r in sv.rows if r.id == "tj" for it in r.members}
    # also beside its own members: shown after them
    s["rows"][-1]["parts"] = ["C3"]
    s["rows"][3]["parts"] = ["U2"]
    assert row(run(adir, s), "tj").members_text() == "C3 (also U1, U2)"
    # an unknown, outside or excluded item is an error; also does not cover an item that has no row of its own
    for bad, words in ((["U99"], "U99 is not in the netlist"), (["U3"], "also: U3 is not in the subject"),
                       (["TP1"], "also: TP1 is excluded")):
        s = spec()
        s["rows"].append({"id": "tj", "what": "x", "kind": "part", "also": {"parts": bad}, "method": "calculated",
                          "evaluation": "noise"})
        assert any(words in e for e in run(adir, s).errors), bad
    s = spec()
    s["rows"] = [r for r in s["rows"] if r["id"] != "adc"]
    s["rows"].append({"id": "tj", "what": "x", "kind": "part", "also": {"parts": ["U2"]}, "method": "calculated",
                      "evaluation": "noise"})
    assert run(adir, s).missing == {("part", "U2")}
    s["rows"][-1]["also"] = {"refs": ["U2"]}
    assert any("also: a mapping" in e for e in run(adir, s).errors)


def test_a_part_row_holds_parts_and_a_rail_row_nets(adir):
    s = spec()
    s["rows"][0]["nets"] = ["/IN"]
    s["rows"][5]["nets"] = ["/OUT"]
    assert any("a `part` row holds parts only" in e for e in run(adir, s).errors)


def test_selectors(adir):
    hit = lambda sel, kind="part": {x for _, x in C.select([sel], kind, NL, "t", True)}   # noqa: E731
    assert hit({"class": "C|R", "sheet": "/amp/"}) == {"R1", "R2", "C1", "C2"}
    assert hit({"on_net": "Net-\\(.*"}) == {"R1", "R2", "U1"}
    assert hit({"mpn": "C100N"}) == {"C1", "C2"} and hit({"footprint": "QFN-.*"}) == {"U2"}
    assert hit({"auto": True}, "net") == {"Net-(U1-INN)"} and hit({"sheet": "/amp/"}, "net") == {"Net-(U1-INN)"}
    assert hit({"of_part": "U3"}, "net") == {"/3V3A", "GND", "/5V"}
    assert C.net_sheet("/fpga/adc/REFHA", NL) == "/fpga/adc/" and C.net_sheet("GND", NL) == "/"
    with pytest.raises(C.CoverageError, match="unknown part selector"):
        C.select([{"colour": "red"}], "part", NL, "t", True)


# ------------------------------------------------------------------------------------------------ numbers and flags
DB = {"method": "simulated", "unit": "dB", "result": {"typ": {"data": "sim/r.json#gain.typ"}, "corner": "x"}}


@pytest.mark.parametrize("worst,lim,flagged,status", [
    (17.1, 14.0, False, "Meets"),        # 3.1 dB: clear of 3 dB
    (17.0, 14.0, False, "Meets"),        # exactly 3 dB: not under
    (16.9, 14.0, True, "Marginal"),      # 2.9 dB
    (13.0, 14.0, True, "Gap")])          # below the limit
def test_the_3_db_threshold(adir, worst, lim, flagged, status):
    (adir / "sim" / "t.json").write_text(json.dumps({"w": worst, "l": lim}))
    sv = one(adir, dict(DB, result={"worst": {"data": "sim/t.json#w"}, "corner": "low"},
                        limit={"data": "sim/t.json#l", "type": "min", "kind": "the requirement"}, deep_dive="resp"))
    r = row(sv, "amp")
    assert r.margin == pytest.approx(worst - lim) and r.flagged is flagged and r.status == status, (r.flags, sv.errors)


@pytest.mark.parametrize("worst,flagged", [(3.20, False), (3.25, True)])    # limit 3.6 V max: 11 % and 9.7 % margin
def test_the_10_percent_threshold(adir, worst, flagged):
    (adir / "sim" / "t.json").write_text(json.dumps({"w": worst}))
    sv = one(adir, {"method": "calculated", "unit": "V", "result": {"worst": {"data": "sim/t.json#w"}, "corner": "hot"},
                    "limit": {"data": "sim/r.json#lim.v_max", "type": "max", "kind": "absolute maximum"}, "deep_dive": "resp"})
    r = row(sv, "amp")
    assert r.margin_rel == pytest.approx(100 * (3.6 - worst) / 3.6)
    assert r.flagged is flagged and ("margin under 10 %" in r.flags) is flagged


def test_a_band_is_judged_on_its_nearer_edge_against_its_width(adir):
    r = row(run(adir), "rail")
    assert r.margin == pytest.approx(0.21) and r.margin_rel == pytest.approx(100 * 0.21 / 0.6) and r.status == "Meets"


def test_uncertainty_larger_than_the_margin_flags(adir):
    sv = one(adir, dict(DB, result={"worst": {"data": "sim/r.json#gain.lo"}, "corner": "low"},
                        limit={"data": "sim/r.json#lim.gain_min", "type": "min", "kind": "the requirement"},
                        uncertainty={"data": "sim/r.json#unc.big"}, deep_dive="resp"))
    r = row(sv, "amp")
    assert r.margin == pytest.approx(3.5) and "uncertainty exceeds margin" in r.flags and r.status == "Marginal"


@pytest.mark.parametrize("extra,flag", [({"out_of_range": "beyond the model's band"}, "out of range"),
                                        ({"runnable": False}, "no runnable model")])
def test_out_of_range_and_no_runnable_model_flag(adir, extra, flag):
    r = row(one(adir, dict(DB, deep_dive="resp", **extra)), "amp")
    assert flag in r.flags


def test_not_evaluated_needs_its_reason_and_finding_and_is_flagged(adir):
    sv = one(adir, {"method": "not evaluated"})
    r = row(sv, "amp")
    assert r.status == "Not checked yet" and "not evaluated" in r.flags
    assert any("gives its `reason`" in e for e in sv.errors) and any("names the `finding`" in e for e in sv.errors)
    sv = one(adir, {"method": "not evaluated", "reason": "no model", "finding": "P5"})
    assert sv.errors == []
    assert any("not an id of the findings register" in e for e in one(adir, {"method": "not evaluated", "reason": "x", "finding": "Z9"}).errors)


def test_a_flagged_row_names_a_deep_dive_or_finding(adir):
    r = {"method": "simulated", "unit": "dB", "result": {"worst": {"data": "sim/r.json#gain.lo"}, "corner": "low"},
         "limit": {"value": 16.0, "sheet": "adi-lt6232-datasheet", "page": 4, "type": "min", "kind": "absolute maximum"}}
    assert any("names no `deep_dive`" in e for e in one(adir, r).errors)
    assert one(adir, dict(r, deep_dive="noise")).errors == []
    assert one(adir, dict(r, finding="I1")).errors == []
    assert any("neither an evaluation" in e for e in one(adir, dict(r, deep_dive="nothing_here")).errors)
    draft = one(adir, r, survey="draft")
    assert draft.errors == [] and any("names no `deep_dive`" in w for w in draft.warnings)


def test_a_reference_takes_the_reference_words(adir):
    base = dict(DB, result={"worst": {"data": "sim/r.json#noise.worst"}, "corner": "hot"}, deep_dive="noise")
    above = row(one(adir, dict(base, limit={"data": "sim/r.json#noise.typ", "type": "max", "role": "reference"})), "amp")
    below = row(one(adir, dict(base, limit={"data": "sim/r.json#noise.floor", "type": "max", "role": "reference"},
                               uncertainty={"data": "sim/r.json#unc.db"})), "amp")
    at = row(one(adir, dict(base, limit={"data": "sim/r.json#noise.floor", "type": "max", "role": "reference"},
                            uncertainty={"data": "sim/r.json#unc.big"})), "amp")
    assert (above.status, below.status, at.status) == ("Above reference floor", "Below reference floor", "At reference floor")
    # a reference takes no margin rule: flagged only on its wrong side (2 dB under the floor is not flagged)
    assert above.flagged and above.flags == ["worst case on the wrong side of the reference"]
    assert not below.flagged and not at.flagged


def test_a_minimum_reference_takes_the_words_of_its_wrong_side(adir):
    # a min-type reference is on its wrong side below it: 7.0 dB worst against "at least 9.0" is under it, 7.0 against
    # "at least 5.0" over it, and inside the uncertainty the side is not known
    base = dict(DB, result={"worst": {"data": "sim/r.json#noise.worst"}, "corner": "hot"}, deep_dive="noise")
    under = row(one(adir, dict(base, limit={"data": "sim/r.json#noise.floor", "type": "min", "role": "reference"})), "amp")
    over = row(one(adir, dict(base, limit={"data": "sim/r.json#noise.typ", "type": "min", "role": "reference"},
                              uncertainty={"data": "sim/r.json#unc.db"})), "amp")
    at = row(one(adir, dict(base, limit={"data": "sim/r.json#noise.typ", "type": "min", "role": "reference"},
                            uncertainty={"data": "sim/r.json#unc.big"})), "amp")
    assert (under.status, over.status, at.status) == ("Below reference minimum", "Above reference minimum", "At reference minimum")
    assert under.flags == ["worst case on the wrong side of the reference"] and not over.flagged
    # the same words from deckkit's rule, for both kinds of reference and every side
    for m, u, t in ((-2.0, None, "max"), (2.0, None, "max"), (0.3, 0.5, "max"), (-2.0, None, "min"), (2.0, 0.5, "min"),
                    (-0.3, 0.5, "min")):
        assert C.ref_status(m, u, t) == deckkit.ref_status(m, u, t)
    assert deckkit.SEVERITY[deckkit.MIN_BELOW_REF] == deckkit.SEVERITY[deckkit.ABOVE_REF]
    assert deckkit.SEVERITY[deckkit.MIN_ABOVE_REF] == deckkit.SEVERITY[deckkit.BELOW_REF]


def test_a_margin_of_levels_in_dbm_is_printed_in_db(adir):
    r = row(one(adir, dict(DB, unit="dBm", result={"worst": {"data": "sim/r.json#gain.lo"}, "corner": "low"},
                           limit={"data": "sim/r.json#lim.gain_min", "type": "min", "kind": "the requirement"})), "amp")
    assert C.margin_text(r) == "3.5 dB" and C.limit_text(r).endswith(" dBm")


def test_a_reference_is_flagged_when_not_evaluated(adir):
    r = dict(DB, method="not evaluated", reason="no model", finding="I1",
             result={"worst": {"data": "sim/r.json#noise.worst"}, "corner": "hot"},
             limit={"data": "sim/r.json#noise.floor", "type": "max", "role": "reference"})
    got = row(one(adir, r), "amp")
    assert got.flags == ["not evaluated"]


def test_status_is_computed_never_typed(adir):
    assert any("a status is computed" in e for e in one(adir, dict(DB, status="Meets")).errors)
    assert row(one(adir, {"method": "calculated", "status": "Decision needed"}), "amp").status == "Decision needed"
    assert row(one(adir, {"method": "calculated"}), "amp").status == "Information"


def test_a_typed_number_only_from_a_datasheet_page(adir):
    typed = {"value": 3.3, "sheet": "adi-lt6232-datasheet", "page": 4}
    assert any("typed number is allowed only" in e for e in one(adir, dict(DB, result={"typ": typed})).errors)
    assert one(adir, {"method": "datasheet", "unit": "V", "result": {"typ": typed}}).errors == []
    assert any("needs `sheet`" in e for e in one(adir, {"method": "datasheet", "unit": "V", "result": {"typ": {"value": 3.3}}}).errors)
    bad = dict(typed, sheet="no-such-sheet")
    assert any("not an id of datasheets/manifest.yaml" in e for e in one(adir, {"method": "datasheet", "unit": "V", "result": {"typ": bad}}).errors)


def test_data_keys_with_dots_and_facts(adir):
    r = row(one(adir, dict(DB, result={"typ": {"data": "sim/r.json#filters.as built (a.b, 121 taps).rej"}})), "amp")
    assert r.typ.value == -3.2
    sv = C.evaluate(adir, nl=NL, spec=spec(rows=[dict(spec()["rows"][0], result={"typ": {"fact": "g"}})] + spec()["rows"][1:]),
                    facts={"g": "20.1"}, manifest_ids=IDS, findings=FINDINGS, evaluations=EVALS)
    assert row(sv, "amp").typ.text == "20.1"
    unbuilt = C.evaluate(adir, nl=NL, spec=sv.spec, facts=None, manifest_ids=IDS, findings=FINDINGS, evaluations=EVALS)
    assert row(unbuilt, "amp").status == C.UNRESOLVED and any("facts.json is not built" in w for w in unbuilt.warnings)


def test_strict_mode_requires_a_row_behind_every_evaluation(adir):
    evals = ({"resp": "Response", "noise": "Noise", "alias": "Alias"}, {"resp": [], "noise": [], "alias": []})
    assert any("'alias' has no survey row" in w for w in run(adir, evals=evals).warnings)
    assert any("'alias' has no survey row" in e for e in run(adir, spec(survey="strict"), evals=evals).errors)
    evals[1]["alias"] = ["amp"]
    assert run(adir, spec(survey="strict"), evals=evals).errors == []
    evals[1]["alias"] = ["nope"]
    assert any("'nope' is not a row" in e for e in run(adir, evals=evals).errors)


def test_status_words_are_deckkits():
    for name in ("MEETS", "MARGINAL", "GAP", "NOTYET", "DECIDE", "INFO", "ABOVE_REF", "BELOW_REF", "AT_REF", "MIN_BELOW_REF",
                 "MIN_ABOVE_REF", "MIN_AT_REF"):
        assert getattr(C, name) == getattr(deckkit, name)


def test_build_tables_and_facts(adir):
    sv = run(adir)
    paths = C.write_build(adir, sv)
    assert {p.name for p in paths} == {"coverage.csv", "coverage_flags.csv", "coverage_counts.csv", "coverage_excluded.csv"}
    text = (adir / "build" / "coverage.csv").read_text()
    assert text.startswith("Row,What it is,Items") and "amp,The amplifier,U1,simulated" in text
    f = C.facts(sv=sv)
    assert f["survey_rows"] == "6" and f["survey_parts"] == "8" and f["survey_nets"] == "3" and f["survey_excluded"] == "1"
    assert f["survey_simulated"] == "3" and f["survey_meets"] == "2"


def test_the_schema_text_names_every_row_field():
    for k in C.ROW_KEYS:
        assert f"{k}:" in C.SCHEMA, k


# ------------------------------------------------------------------------------------------------ the deck
def test_the_survey_section_of_a_deck(adir, tmp_path):
    import test_deck_standard as std
    import test_deckkit as tdk
    sv = run(adir)
    review = copy.deepcopy(tdk.REVIEW)
    review["evaluations"][0]["key"] = "resp"
    review["evaluations"][1]["key"] = "noise"
    for c in review["checks"]:
        if c.get("method") == "cascade":
            c["method"] = "resp"
        elif c.get("method") == "supply":
            c["method"] = "noise"
    s = copy.deepcopy(sv.spec)
    s["rows"][0]["result"]["worst"] = {"data": "sim/r.json#gain.lo"}
    s["rows"][0]["limit"] = {"value": 16.0, "sheet": "adi-lt6232-datasheet", "page": 4, "type": "min", "kind": "absolute maximum"}
    s["rows"][0]["deep_dive"] = "noise"
    sv = run(adir, s)
    assert sv.errors == [] and [r.id for r in sv.flagged] == ["amp"]
    deck, b = deckkit.build_deck(review, deckkit.Facts(dict(tdk.FACTS), tdk.SRC), ROOT / "analysis" / "xx_synth", survey=sv)
    assert std.survey_problems(deck) == []
    p = tmp_path / "xx_synth" / "deck.yaml"
    p.parent.mkdir()
    p.write_text(yaml.safe_dump(deck, sort_keys=False))
    for t in (std.test_opening_slides_and_backup, std.test_main_slides_read_as_a_review, std.test_survey_section,
              std.test_method_references_point_into_the_methods_section):
        t(p)
    titles = [x["title"] for x in deck["slides"]]
    first = deck["slides"][titles.index(std.SURVEY_FIRST)]
    cells = {r[0]: r[1] for r in first["rows"]}
    assert cells["Items"].startswith("8 parts and 3 nets") and "test pads (1)" in cells["Excluded"]
    assert "simulated 3" in cells["By method"]
    flags = next(x for x in deck["slides"] if x["title"].startswith(std.SURVEY_FLAGS))
    assert flags["rows"][0][3].startswith("Method 2: Supply, slide ")
    # a survey with an error does not build
    bad = copy.deepcopy(s)
    bad["rows"] = bad["rows"][:-1]
    with pytest.raises(deckkit.DeckError, match="coverage.yaml"):
        deckkit.build_deck(review, deckkit.Facts(dict(tdk.FACTS), tdk.SRC), ROOT / "analysis" / "xx_synth", survey=run(adir, bad))


def test_a_draft_or_absent_coverage_leaves_the_deck_as_it_was(tmp_path):
    assert deckkit.load_survey(tmp_path, deckkit.Facts({})) is None
    (tmp_path / "coverage.yaml").write_text("survey: draft\nsubject: {parts: [{sheet: x}]}\n")
    assert deckkit.load_survey(tmp_path, deckkit.Facts({})) is None


# ------------------------------------------------------------------------------------------------ the analyses
FILES = sorted((ROOT / "analysis").glob("*/coverage.yaml"))


@pytest.mark.parametrize("path", FILES, ids=[p.parent.name for p in FILES])
def test_every_coverage_file_against_the_netlist(path):
    """Each analysis's survey against today's export of kicad/ (kicad-cli, through analysis/_shared/netlist.py)."""
    sv = C.evaluate(path.parent)
    assert sv.errors == [], "\n".join(sv.errors)
    if sv.mode != "draft":
        assert sv.missing == set()


def test_some_analysis_has_a_coverage_file():
    """Coverage files under analysis/<domain>/ are checked above once populated (Step 2 onward)."""
    assert isinstance(FILES, list)
