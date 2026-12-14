"""cardkit: the high-priority fixes H1-H7 of the independent audit (reports/temp/format_trial/AGY_AUDIT.md), on the synthetic
fixture analysis (tests/fixtures/cardkit/fx) and small in-memory contexts; nothing here needs gitignored data or LTspice."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))

from cardkit import charts as CH, expr as EX, numbers as NUM, schema as SC, visuals as VIS  # noqa: E402
from test_cardkit import FakeCovRow, _write_raw, cctx  # noqa: E402,F401  (cctx is a fixture)
from test_cardkit_fixes import fx, load  # noqa: E402,F401  (fx is a fixture)


def edit(fx_dir, fn):
    raw = yaml.safe_load((fx_dir / "cards.yaml").read_text())
    fn(raw)
    (fx_dir / "cards.yaml").write_text(yaml.safe_dump(raw, sort_keys=False))


def _build(cctx, spec, tmp_path):
    return CH.build_chart(spec, cctx, tmp_path / "fig" / "c.png")["panels"][0]


# --- H1: a second circuit and the corner table reach the Markdown -------------------------------------------------------------

def test_h1_markdown_has_the_second_visual_and_a_corner_table_without_other_what_was_run_items(fx):
    def f(raw):
        c = raw["cards"][2]                                      # the card `dec`: no model, inputs, corners or commands
        c["visual"] = {"type": "asc", "file": "sim/fx.asc", "board_pat": "R1|C3"}
        c["visual2"] = {"type": "asc", "file": "sim/fx.asc", "board_pat": "R1"}
        c["model"], c["commands"] = "", []
        c["corner_table"] = {"title": "Corners of dec", "headers": ["A", "B"], "rows": [["1", "2"]]}
    edit(fx, f)
    b = load(fx)
    card = next(c for c in b["cards"] if c["id"] == "dec")
    assert card["visual2"] and card["visual2"]["png"]
    from cardkit import render_md
    md = render_md.render_md(b, fx / "out" / "x.md").read_text()
    sect = md[md.index("Bypass capacitor choice"):]
    assert sect.count("![Bypass choice]") == 2
    assert "Corners of dec" in sect and "### 3. What Was Run" in sect


# --- H2: expression runtime crashes -------------------------------------------------------------------------------------------

def test_h2_d_format_prints_the_nearest_whole_number():
    assert EX.render("2.6 * 2:d", lambda k, a: 0) == "5"
    assert EX.render("1234.4:,d", lambda k, a: 0) == "1,234"


def test_h2_round_takes_a_whole_number_of_digits():
    assert EX.render("round(1.2345, 2):.2f", lambda k, a: 0) == "1.23"
    assert EX.render("round(7.6)", lambda k, a: 0) == "8.00"
    with pytest.raises(EX.ExprError):
        EX.evaluate("round(1.2, 1.5)", lambda k, a: 0)


def test_h2_nan_and_infinity_are_out_of_range():
    for src in ("max(0, 1) * data(x)", "data(x) - data(x)"):
        with pytest.raises(EX.ExprError):
            EX.evaluate(src, lambda k, a: float("nan") if k == "data" else 0.0)
    with pytest.raises(EX.ExprError):
        EX.evaluate("data(x) * 2", lambda k, a: float("inf"))


def test_h2_d_format_works_in_a_data_template(fx):
    r = SC.Resolver(fx, fx, {}, {})
    assert r.expand("{data: sim/survey.json#rows.amp2.typ:d}", "t") == "24" and r.errors == []


# --- H3: grouped register entries with from: ----------------------------------------------------------------------------------

def _reg():
    d = {"question": "Q?", "recommendation": "R.", "gate": "g"}
    return {"A": {"id": "A", "decision": dict(d)}, "B": {"id": "B"}, "C": {"id": "C", "decision": {"see": "A"}},
            "D": {"id": "D", "decision": dict(d, question="Another?")}, "E": {"id": "E", "decision": dict(d)},
            "F": {"id": "F", "decision": {"see": "D"}}}


def _table(items, tmp_path):
    res = SC.Resolver(tmp_path, tmp_path, {}, {})
    rows = SC.build_register_table(items, "decision", _reg(), res, "decisions", [])
    return rows, res.errors


def test_h3_a_member_without_an_entry_is_accepted_and_listed(tmp_path):
    rows, errs = _table([{"findings": ["A", "B", "C"], "from": "A"}], tmp_path)
    assert errs == [] and len(rows) == 1 and rows[0]["findings"] == ["A", "B", "C"] and rows[0]["question"] == "Q?"


def test_h3_a_member_missing_from_the_register_is_an_error(tmp_path):
    rows, errs = _table([{"findings": ["A", "ZZ"], "from": "A"}], tmp_path)
    assert any("'ZZ' not in findings_register.yaml" in e for e in errs)


def test_h3_a_member_with_its_own_different_text_or_a_see_elsewhere_is_an_error(tmp_path):
    _, errs = _table([{"findings": ["A", "D"], "from": "A"}], tmp_path)
    assert any("'D' has its own" in e for e in errs)
    _, errs = _table([{"findings": ["A", "F"], "from": "A"}], tmp_path)
    assert any("'F' points" in e for e in errs)
    _, errs = _table([{"findings": ["A", "E"], "from": "A"}], tmp_path)           # identical own text: no conflict
    assert errs == []


# --- H4: charts ---------------------------------------------------------------------------------------------------------------

def test_h4_bode_uses_the_axis_labels_of_the_spec(cctx, tmp_path):
    f = list(np.logspace(1, 5, 80))
    (tmp_path / "b.json").write_text(json.dumps({"f": f, "g": list(40 - 20 * np.log10(np.array(f) / 10)),
                                                 "p": list(-20 - 40 * np.log10(np.array(f) / 10))}))
    import matplotlib.pyplot as plt
    seen = []
    orig = plt.Figure.savefig
    plt.Figure.savefig = lambda self, *a, **k: (seen.append([ax.get_ylabel() for ax in self.axes]), orig(self, *a, **k))[1]
    try:
        _build(cctx, dict(type="bode", curves={"freq": "b.json#f", "gain_db": "b.json#g", "phase_deg": "b.json#p"},
                          y={"label": "output impedance", "unit": "dB"}, phase_axis={"label": "angle (deg)"}), tmp_path)
    finally:
        plt.Figure.savefig = orig
    assert seen[0][:2] == ["output impedance (dB)", "angle (deg)"]


def test_h4_xy_points_scale_x_and_legend_false(cctx, tmp_path):
    (tmp_path / "p.json").write_text(json.dumps({"g": {"f 1": 1.0, "f 2": 2.0}}))
    import matplotlib.pyplot as plt
    seen = []
    orig = plt.Figure.savefig
    plt.Figure.savefig = lambda self, *a, **k: (seen.append(self.axes[0].get_legend()), orig(self, *a, **k))[1]
    try:
        m = _build(cctx, dict(type="xy", x={"scale": 1000}, legend=False,
                              series=[{"points": {"data": "p.json#g", "key": r"f (\d)"}, "label": "g"}]), tmp_path)
    finally:
        plt.Figure.savefig = orig
    assert m["series"][0]["x"] == [1000.0, 2000.0] and seen[0] is None


def test_h4_bars_mark_a_band_limit_and_an_empty_chart_is_a_chart_error(cctx, tmp_path):
    band = FakeCovRow("band", 3.3, 3.2, 0.0, ltype="band")
    band.limit = None
    band.lo, band.hi = type("N", (), {"value": 3.0, "text": "3"})(), type("N", (), {"value": 3.6, "text": "3.6"})()
    cctx.rows["band"] = band
    m = _build(cctx, dict(type="bars", rows=["band"], normalise="none"), tmp_path)
    assert sorted(l["value"] for l in m["limits"]) == [3.0, 3.6] and all(l["row"] == "band" for l in m["limits"])
    empty = FakeCovRow("empty", 1.0, 1.0, 2.0)
    empty.typ = empty.worst = None
    cctx.rows["empty"] = empty
    with pytest.raises(CH.ChartError, match="no row has a typical or worst value"):
        _build(cctx, dict(type="bars", rows=["empty"], normalise="none"), tmp_path)


def _steps_raw(tmp_path, peaks):
    t = np.linspace(0, 1e-3, 50)
    _write_raw(tmp_path / "build/run/out_c/c.raw", ["time", "V(out)"], [{"time": t, "V(out)": np.sin(np.pi * t / 1e-3) * pk} for pk in peaks])


def test_h4_waveform_check_has_no_floor_on_the_reference_and_an_abs_tol(cctx, tmp_path):
    _steps_raw(tmp_path, [0.003, 0.009])
    spec = dict(type="waveform", raw="build/run/out_c/c.raw", trace="V(out)")
    (tmp_path / "r.json").write_text(json.dumps({"v": [0.0031, 0.009], "short": [0.003]}))
    with pytest.raises(CH.ChartError, match="differ"):                       # 3 % off at 3 mV: was inside 0.5 % of a floor of 1
        _build(cctx, dict(spec, check={"value": "r.json#v"}), tmp_path)
    m = _build(cctx, dict(spec, check={"value": "r.json#v", "abs_tol": 0.0002}), tmp_path)
    assert m["type"] == "waveform"
    with pytest.raises(CH.ChartError, match="1 values for 2 steps"):
        _build(cctx, dict(spec, check={"value": "r.json#short"}), tmp_path)


def test_h4_pick_chooses_among_the_used_steps_only(cctx, tmp_path):
    _steps_raw(tmp_path, [3.0, 9.0, 4.5])
    spec = dict(type="waveform", raw="build/run/out_c/c.raw", trace="V(out)", use_steps=[0, 2],
                highlight={"worst": {"rule": "max_peak"}})
    m = _build(cctx, spec, tmp_path)
    assert m["marked"]["worst"]["step"] == 3                                   # step 2 (index 1, 9 V) is not drawn


def test_h4_a_fact_read_by_a_chart_is_noted_for_data_coverage(cctx, tmp_path):
    cctx.res.facts = {"k": "2.5"}
    assert cctx.ref({"fact": "k"}, "x") == 2.5
    assert any(p.name == "facts.json" and "fact" in kinds for p, kinds in cctx.res.reads.items())


def test_h4_a_failing_chart_leaves_no_open_figure(cctx, tmp_path):
    import matplotlib.pyplot as plt
    before = len(plt.get_fignums())
    with pytest.raises(CH.ChartError):
        _build(cctx, dict(type="bars", rows=["nope"]), tmp_path)
    assert len(plt.get_fignums()) == before


# --- H5: LaTeX literals -------------------------------------------------------------------------------------------------------

def test_h5_a_literal_used_only_inside_latex_is_not_reported_unused():
    raw = {"literal": ["23.6 dBm"], "cards": [{"id": "a", "short": "s", "question": r"Is it $23.6\,\mathrm{dBm}$ or not?"},
                                               {"id": "b", "short": "s", "question": r"Again $23.6\,\mathrm{dBm}$."}]}
    assert not [w for w in NUM.literal_warnings(raw, {}) if "not used" in w]


# --- H6: validation edge cases ------------------------------------------------------------------------------------------------

def test_h6_duplicate_card_ids_are_an_error(fx):
    edit(fx, lambda raw: raw["cards"][1].update(id="gain"))
    assert any("duplicate card id 'gain'" in e for e in load(fx)["validation_errors"])


def test_h6_unknown_kind_and_rows_on_a_deep_dive_are_errors(fx):
    edit(fx, lambda raw: raw["cards"][2].update(kind="surveyy"))
    assert any("unknown kind 'surveyy'" in e for e in load(fx)["validation_errors"])
    edit(fx, lambda raw: raw["cards"][2].update(kind="deep_dive", rows=["dec"]))
    assert any("a deep_dive has no `rows:`" in e for e in load(fx)["validation_errors"])


def test_h6_the_kind_of_a_card_survives_row_data_references(fx):
    assert [c["kind"] for c in load(fx)["cards"]] == ["survey"] * 3                 # a loop variable once overwrote it with "data"


def test_h6_a_limit_without_a_page_and_a_hi_bound_with_a_sheet(fx):
    r = type("R", (), {"spec": {"limit": {"sheet": "ds1"}}})()
    assert SC.row_limit_source_text(r) == "ds1"
    r = type("R", (), {"spec": {"limit": {"type": "band", "lo": {"data": "x"}, "hi": {"sheet": "ds2", "page": 7}}}})()
    assert SC.row_limit_source_text(r) == "ds2, p. 7"


def test_h6_csv_columns_that_do_not_exist_are_an_error(tmp_path):
    (tmp_path / "t.csv").write_text("a,b\n1,2\n")
    res = SC.Resolver(tmp_path, tmp_path, {}, {})
    t = SC.load_table({"csv": "t.csv", "columns": ["a", "bb"]}, res, "w")
    assert t["headers"] == ["a"] and any("'bb'" in e for e in res.errors)


def test_h6_default_applies_to_a_missing_key_or_a_null_value(fx):
    (fx / "sim" / "n.json").write_text(json.dumps({"nul": None, "ok": 2.0}))
    r = SC.Resolver(fx, fx, {}, {"nul": None, "ok": "2.0"})
    for src, want in (("{data: sim/n.json#nul|n/a}", "n/a"), ("{data: sim/n.json#gone|n/a}", "n/a"),
                      ("{fact: nul|n/a}", "n/a"), ("{fact: gone|n/a}", "n/a"), ("{data: sim/n.json#ok:.1f|n/a}", "2.0")):
        assert r.expand(src, "t") == want, src
    assert r.errors == []
    r.expand("{data: sim/n.json#gone}", "t")
    r.expand("{fact: gone}", "t")
    assert len(r.errors) == 2


def test_h6_a_tiny_number_that_prints_as_zero_gets_one_more_digit():
    r = type("R", (), {"spec": {"digits": 2}})()
    n = type("N", (), {"value": 0.001, "text": "1e-03"})()
    assert SC._tx(r, n) == "0.001"
    z = type("N", (), {"value": 0.0, "text": "0"})()
    assert SC._tx(r, z) == "0"


# --- H7: one colour for model elements; formula cards never run off the bottom ------------------------------------------------

def test_h7_model_elements_are_grey_in_the_drawing_the_note_and_the_html_legend():
    assert "Grey: model elements" in VIS.roles_note({"type": "asc", "board": ["R1"], "assumed": [], "model": ["B1"]})
    from cardkit import render_html
    assert render_html._ROLE_COL["Grey"] == VIS.MODEL_C and "Red" not in render_html._ROLE_COL
    assert not hasattr(VIS, "SYM_C")
    html = render_html._roles_html(VIS.roles_note({"type": "asc", "board": ["R1"], "assumed": [], "model": ["B1"]}))
    assert VIS.MODEL_C in html


def test_h7_formula_card_keeps_every_line_inside_the_axes(tmp_path):
    import matplotlib.pyplot as plt
    seen = []
    orig = plt.Figure.savefig
    plt.Figure.savefig = lambda self, *a, **k: (seen.append([t.get_position()[1] for t in self.axes[0].texts]), orig(self, *a, **k))[1]
    try:
        VIS.draw_formula(tmp_path / "f.png", "T", [f"x_{i} = {i}" for i in range(6)], [f"note {i}" for i in range(9)])
    finally:
        plt.Figure.savefig = orig
    assert len(seen[0]) == 16 and min(seen[0]) > 0 and seen[0] == sorted(seen[0], reverse=True)
