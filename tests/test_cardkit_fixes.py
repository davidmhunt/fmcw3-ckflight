"""cardkit: the fixes of the independent check (F1-F8), on a fully synthetic analysis (tests/fixtures/cardkit/fx) and on the
tracked coverage.yaml files; nothing here needs gitignored build data, LTspice or the PPTX template."""
import json
import shutil
import sys
import time
from functools import partial
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import coverage as COV  # noqa: E402
from cardkit import charts as CH, checks as CHK, cli, expr as EX, numbers as NUM, schema as SC, visuals as VIS  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "cardkit" / "fx"
MINI = ROOT / "tests" / "fixtures" / "coverage" / "mini.net"

REGISTER = {"X1": {
    "id": "X1", "what": "The fixture TX level is short", "severity": "B", "status": "open",
    "decision": {"question": "Raise the TX level from {row: amp2.typ} dBm (typical) and {row: amp2.worst} dBm (worst)?",
                 "recommendation": "Add gain.", "gate": "before the fixture review"},
    "proposed_change": {"area": "Gain stage", "change": "Add a stage.", "effect": "Recovers {expr: row(amp2.limit_val) - row(amp2.typ):.1f} dB.",
                        "cost": "One part.", "owner": "User", "gate": "fixture review"}}}


def injected():
    return {"netlist": COV.parse_netlist(MINI.read_text()), "register": REGISTER, "datasheets": {}, "evaluations": ({}, {}),
            "board_refs": {"R1", "C3"}}


@pytest.fixture
def fx(tmp_path):
    d = tmp_path / "fx"
    shutil.copytree(FIXTURE, d)
    CHK.FR.write_record(d)
    return d


def load(fx_dir, **kw):
    return SC.load_bundle(fx_dir / "cards.yaml", fig_dir=fx_dir / "_fig", injected=injected(), **kw)


# --- the fixture itself: check, HTML, Markdown, charts, verdicts, freshness ---------------------------------------------------

def test_fixture_passes_strict_check_and_renders_html_and_markdown(fx):
    b = load(fx, strict_numbers=True)
    assert b["validation_errors"] == [], b["validation_errors"]
    assert b["typed_number_warnings"] == []
    from cardkit import render_html, render_md
    out = fx / "out"
    h = render_html.render_html(b, out / "x.html")
    m = render_md.render_md(b, out / "x.md")
    html, md = h.read_text(), m.read_text()
    assert "Gain and TX level" in html and "TX typical 23.6 dBm is 0.8 dB short." in html
    assert "/home/" not in md and str(fx) not in md                           # F8: image paths are relative to the file
    assert "](../_fig/" in md or "](fig/" in md or "](../" in md


def test_fixture_charts_and_verdict_text(fx):
    b = load(fx)
    ch = {c["id"]: c["result_chart"] for c in b["cards"] if c.get("result_chart")}
    assert set(ch) == {"gain", "rail"}
    assert all(Path(v["file"]).stat().st_size > 500 for v in ch.values())
    assert b["rows"]["amp2"].status == "Gap" and b["rows"]["zero"].status == "Gap" and b["rows"]["dec"].status == COV.DECIDE
    v = b["cards"][0]["verdicts"]["amp2"]
    assert "-17.4 dB" in " ".join(v["lines"]) and "dBm." not in v["lines"][-2]            # F4: a difference of dBm is dB


def test_fixture_freshness_covers_every_data_file_it_reads(fx):
    b = load(fx)
    assert b["validation_errors"] == []
    reads = {Path(p).name for p in b["data_reads"]}
    assert {"survey.json", "curve.json"} <= reads
    assert not [w for w in b["warnings"] if "not covered" in w]


def test_uncovered_data_file_warns_and_is_an_error_when_strict(fx):
    (fx / "sim" / "extra.json").write_text(json.dumps({"k": 1.0}))
    cards = yaml.safe_load((fx / "cards.yaml").read_text())
    cards["cards"][2]["question"] = "Is it {data: sim/extra.json#k:.1f} V?"
    (fx / "cards.yaml").write_text(yaml.safe_dump(cards, sort_keys=False))
    b = load(fx)
    w = [x for x in b["warnings"] if "extra.json" in x]
    assert len(w) == 1 and "read by card 'dec'" in w[0] and "not covered by freshness.yaml" in w[0]
    assert not [e for e in b["validation_errors"] if "extra.json" in e]
    b = load(fx, strict_freshness=True)
    assert [e for e in b["validation_errors"] if "extra.json" in e]


def test_derived_build_files_are_dated_and_build_tables_warn(fx):
    (fx / "build").mkdir()
    (fx / "build" / "facts.json").write_text(json.dumps({"f": "1.0"}))
    (fx / "build" / "t.csv").write_text("a,b\n1,2\n")
    cards = yaml.safe_load((fx / "cards.yaml").read_text())
    cards["cards"][2]["question"] = "Is it {fact: f} V?"
    cards["cards"][2]["visual"] = {"type": "table", "csv": "build/t.csv"}
    (fx / "cards.yaml").write_text(yaml.safe_dump(cards, sort_keys=False))
    b = load(fx)
    assert any("build/t.csv is a table read from build/" in w for w in b["warnings"])
    assert not [e for e in b["validation_errors"] if "older than" in e]
    old = time.time() - 3600
    import os
    os.utime(fx / "build" / "facts.json", (old, old))
    (fx / "sim" / "survey.json").write_text((fx / "sim" / "survey.json").read_text() + "\n")     # newer data, untracked tree
    CHK.FR.write_record(fx)
    b = load(fx)
    errs = [e for e in b["validation_errors"] if "facts.json" in e and "older than" in e]
    assert errs and "rebuild it with" in errs[0]


def test_check_writes_nothing_and_prints_a_final_status(fx, monkeypatch, capsys):
    monkeypatch.setattr(cli.SC, "load_bundle", partial(SC.load_bundle, injected=injected()))
    monkeypatch.setattr(cli, "layout_problems", lambda b: [])
    out = SC.default_out_dir(fx)
    assert not out.exists()
    rc = cli.main([str(fx / "cards.yaml"), "--check", "--strict-numbers"])
    cap = capsys.readouterr()
    assert rc == 0 and not out.exists() and not (fx / "_fig").exists()
    assert "validation OK" in cap.out and "check passed: nothing was written" in cap.out


def test_build_prints_ok_only_for_validation_and_a_failing_pdf_ends_with_failed(fx, monkeypatch, capsys):
    monkeypatch.setattr(cli.SC, "load_bundle", partial(SC.load_bundle, injected=injected()))
    def boom(*a, **k):
        raise cli.PdfError("no engine")
    monkeypatch.setattr(cli, "md_to_pdf", boom)
    rc = cli.main([str(fx / "cards.yaml"), "--md", "--out", str(fx / "o")])
    cap = capsys.readouterr()
    assert rc == 1 and "validation OK" in cap.out and "build FAILED" in cap.out and "report PDF: no engine" in cap.err


# --- F1 literal matching at token boundaries ----------------------------------------------------------------------------------

@pytest.mark.parametrize("text,lit,expect", [
    ("23.6 dBm", "6 dB", ["23.6 dBm"]), ("0.6 dB", "6 dB", ["0.6 dB"]), ("1.24 V", "24 V", ["1.24 V"]),
    ("15 %", "5 %", ["15 %"]), ("150 ms", "50 ms", ["150 ms"]), ("-6 dB", "6 dB", ["-6 dB"]),
    ("the 6 dB pad", "6 dB", []), ("a 24 V rail.", "24 V", []), ("4.7-10 nF", "10 nF", []), ("50 ms and 150 ms", "50 ms", ["150 ms"]),
])
def test_literals_match_whole_tokens_only(text, lit, expect):
    assert NUM.scan(text, [lit]) == expect


def test_names_follow_the_same_boundaries():
    raw = {"names": ["24 V"], "summary": "the 24 V jack, not 1.24 V", "cards": []}
    assert [w["text"] for w in NUM.typed_numbers(raw)] == ["1.24 V"]


# --- F2 expressions cannot hang --------------------------------------------------------------------------------------------------

def test_expression_denial_of_service_is_an_error_not_a_hang():
    acc = lambda k, a: 2.0  # noqa: E731
    t0 = time.time()
    for bad in ["9**9**9", "2**1000", "10**60 * 10**60", "1" + "+1" * 300, "-" * 100 + "1", "1e308 * 10"]:
        with pytest.raises(EX.ExprError):
            EX.evaluate(bad, acc)
    assert time.time() - t0 < 5
    assert EX.evaluate("2 ** 3 ** 2", acc) == 512.0 and EX.evaluate("2 ** -1", acc) == 0.5


# --- F4 verdict text derived from coverage._judge ---------------------------------------------------------------------------------

def _all_rows():
    out = []
    # Include the synthetic cardkit fixture (always present) plus any live domain coverage files
    if (FIXTURE / "coverage.yaml").is_file():
        nl = COV.parse_netlist(MINI.read_text())
        sv = COV.evaluate(FIXTURE, nl=nl, findings=set(REGISTER))
        out += [("fx", r) for r in sv.rows]
    for adir in sorted((ROOT / "analysis").glob("*/coverage.yaml")):
        sv = COV.evaluate(adir.parent)
        out += [(adir.parent.name, r) for r in sv.rows]
    return out


def test_every_row_verdict_names_its_status_and_the_rule_coverage_applies():
    rows = _all_rows()
    assert len(rows) >= 4
    kinds = set()
    for an, r in rows:
        v = SC.verdict(r, {})
        text = " ".join(v["lines"])
        where = f"{an}/{r.id}"
        assert v["status"] == r.status and r.status in text, where
        if r.status != COV.INFO:
            assert "status is Information" not in text, where
        rule = v["rule"]
        kinds.add(rule["kind"])
        short = SC.verdict_short(r)
        if rule["kind"] == "limit":
            assert COV._judge(rule["m"], rule["tight"], rule["unc"]) == r.status, where
            if rule["basis"] == "db":
                assert "< 3 dB Marginal" in text, where
            elif rule["basis"] == "pct":
                assert "< 10 % Marginal" in text, where
            else:
                assert "limit is zero" in text and "< 0 is Gap, else Meets" in text, where
        elif rule["kind"] == "reference":
            assert COV.ref_status(rule["m"], rule["unc"], rule["limit_type"]) == r.status, where
        elif rule["kind"] == "no limit":
            assert r.status in (COV.INFO, COV.DECIDE), where
            if r.status == COV.DECIDE:
                assert "Decision needed" in text and "no limit set (Decision needed)" in short, where
        if COV.is_db(SC.row_unit(r)) and "Margin =" in text:
            tail = [ln for ln in v["lines"] if ln.startswith("Margin =")][0].split("=")[-1]
            assert "dBm" not in tail and "dBc" not in tail and "dBFS" not in tail, where
            if r.margin is not None and rule["kind"] != "no limit":
                assert not any(u in short.split("margin")[-1] for u in ("dBm", "dBc", "dBFS")) or "margin" not in short, where
    assert {"limit", "no limit"} <= kinds


def test_dbm_margin_unit_and_zero_limit_rule_on_the_fixture(fx):
    b = load(fx)
    amp2, zero, dec = (SC.verdict(b["rows"][i], {}) for i in ("amp2", "zero", "dec"))
    assert SC.margin_unit("dBm") == "dB" and SC.margin_unit("dBc/Hz") == "dB" and SC.margin_unit("°C") == "°C"
    assert "Margin = worst - limit = 7.0 - 24.4 = -17.4 dB." in amp2["lines"]
    assert any("limit is zero" in ln and "< 0 is Gap, else Meets" in ln for ln in zero["lines"])
    assert not any("10 %" in ln for ln in zero["lines"])
    assert "Decision needed" in dec["lines"][-1] and "Information" not in dec["lines"][-1]
    assert SC.verdict_short(b["rows"]["amp2"]).endswith("margin -17.4 dB.")


# --- F5/F6 table from data, row formats and defaults, limits, short, wrapping ----------------------------------------------------

def test_table_from_json_data_with_formats(fx):
    b = load(fx)
    res = SC.Resolver(fx, fx, b["rows"], {})
    t = SC.load_table({"data": "sim/survey.json#rows", "columns": [{"key": "_key", "label": "Row"}, {"key": "typ", "fmt": ".1f", "default": "-"},
                                                             {"key": "worst", "label": "Worst", "fmt": ".2f", "default": "-"}]}, res, "t")
    assert t["headers"] == ["Row", "typ", "Worst"] and ["amp2", "23.6", "7.00"] in t["rows"] and ["zero", "-", "1.42"] in t["rows"]
    assert res.errors == []
    SC.load_table({"data": "sim/survey.json#rows", "columns": ["nope"]}, res, "t")
    assert res.errors and "no key 'nope'" in res.errors[0]


def test_row_templates_take_formats_and_defaults_and_missing_numbers_are_errors(fx):
    b = load(fx)
    res = SC.Resolver(fx, fx, b["rows"], {"f": "2.5"})
    assert res.expand("{row: amp2.typ:.1f}|{row: amp2.worst:.0f}|{row: zero.typ|n/a}|{row: amp.margin_rel|n/a}") == "23.6|7|n/a|n/a"
    assert res.expand("{data: sim/survey.json#rows.amp2.typ:.0f}|{fact: f:.2f}|{fact: missing|none}") == "24|2.50|none"
    assert res.errors == []
    assert res.expand("{row: zero.typ}", "w").startswith("{row:") and "has no typ" in res.errors[0]
    res.expand("{row: amp2.status:.2f}", "w")
    assert "not numeric" in res.errors[1]


def test_the_same_limit_prints_the_same_in_every_row():
    mk = lambda v, d: type("N", (), {"value": v, "text": f"{v:.{d}f}"})()  # noqa: E731
    r1 = type("R", (), {"limit": mk(50.0, 2), "lo": None, "hi": None, "spec": {"unit": "ms", "limit": {"type": "max"}}})()
    r2 = type("R", (), {"limit": mk(50.0, 1), "lo": None, "hi": None, "spec": {"unit": "ms", "limit": {"type": "max"}}})()
    assert CH.limit_text(r1) == CH.limit_text(r2) == "at most 50 ms"
    assert CH.limit_num(mk(7.258871, 1)) == "7.2589" and CH.limit_num(mk(-0.0, 2)) == "0"


def test_card_without_short_is_an_error_and_the_title_is_used(fx):
    cards = yaml.safe_load((fx / "cards.yaml").read_text())
    del cards["cards"][2]["short"]
    (fx / "cards.yaml").write_text(yaml.safe_dump(cards, sort_keys=False))
    b = load(fx)
    assert any("card 'dec' has no short:" in e for e in b["validation_errors"])
    assert b["cards"][2]["short"] == "Bypass capacitor choice"


def test_bar_labels_wrap_and_are_never_truncated(fx):
    b = load(fx)
    marks = b["cards"][0]["result_chart"]["panels"][0]
    assert marks  # drawn
    long_what = "x" * 10 + " " + "word " * 20
    row = type("R", (), {"id": "q", "spec": {"what": long_what}})()
    lab = CH._wrap(str(row.spec["what"]), 34)
    assert "..." not in lab and "\n" in lab and lab.replace("\n", " ").split() == long_what.split()


def test_a_legend_below_one_panel_never_touches_the_panel_under_it():
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(5, 6))
    gs = fig.add_gridspec(2, 1, hspace=0.05)
    a, b = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
    for k in range(4):
        a.plot([0, 1], [0, k], label="a long legend entry %d" % k)
    b.set_title("the title under the legend")
    a.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2))
    CH._separate_legends(fig, gs, 0.05)
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    assert not a.get_legend().get_window_extent(r).overlaps(b.get_tightbbox(r))
    plt.close(fig)


def test_legend_text_matches_the_drawing_colours():
    note = VIS.roles_note({"type": "asc", "board": ["U1"], "assumed": ["V1"], "model": ["Bsw"]})
    assert "Grey: model elements Bsw" in note and "Red" not in note and VIS.MODEL_C == "#6b6b6b"


# --- F7 the typed-number rule reaches more forms and more fields -----------------------------------------------------------------

@pytest.mark.parametrize("text,hit", [
    (r"$P = 23.6\,\mathrm{dBm}$", "23.6 dBm"), (r"$V = 3.3\text{ V}$", "3.3 V"), ("(3.3) V", "(3.3) V"), ("1.2e3 Hz", "1.2e3 Hz"),
    ("2 Vpp", "2 Vpp"), ("1 Vrms", "1 Vrms"), ("5 fs", "5 fs"), ("3 µm", "3 µm"), ("2 mil", "2 mil"), ("10 MSPS", "10 MSPS"),
    ("2 kSPS", "2 kSPS"), ("1 LSB", "1 LSB"), ("12 bits", "12 bits"), ("5 dBi", "5 dBi"), ("-160 dBm/Hz", "-160 dBm/Hz"),
    ("-100 dBc/Hz", "-100 dBc/Hz"), ("3 nV/√Hz", "3 nV/√Hz"), ("2 V/µs", "2 V/µs"), ("5 mA/V", "5 mA/V"), ("40 °C/W", "40 °C/W"),
    ("20 ppm/°C", "20 ppm/°C"), ("24V", "24V"),
])
def test_typed_number_forms(text, hit):
    assert NUM.scan(text) == [hit]
    assert NUM.scan(text, [hit]) == []


def test_every_prose_field_is_scanned_but_ids_files_and_commands_are_not():
    raw = {"cards": [{
        "id": "c", "short": "ok", "commands": ["./run x --t 5 ms"], "netlist": "sim/5 V.cir", "open_tool": "show 5 V",
        "visual": {"type": "table", "headers": ["h"], "rows": [["a 7 ms"]], "file": "x 5 V.png"},
        "result": {"chart": {"type": "bars", "rows": ["r_5ms"], "short_labels": ["9 mV"], "unsettled_label": "swing of 8 mV",
                             "panels": [{"title": "a 4 kHz tone", "raw": "build/x 3 V.raw", "limit": {"label": "6 A max"}}]}},
        "corners": ["3 ns jitter"],
    }], "short_labels": {"r": "a 2 mm part"}, "groups": [{"name": "the 1 µs group", "rows": ["x"]}], "conclusions": ["done in 2 s"]}
    got = {(w["where"], w["text"]) for w in NUM.typed_numbers(raw)}
    assert got == {("card:c.visual.rows[0][0]", "7 ms"), ("card:c.result.chart.short_labels[0]", "9 mV"),
                   ("card:c.result.chart.unsettled_label", "8 mV"), ("card:c.result.chart.panels[0].title", "4 kHz"),
                   ("card:c.result.chart.panels[0].limit.label", "6 A"), ("card:c.corners[0]", "3 ns"),
                   ("short_labels.r", "2 mm"), ("groups[0].name", "1 µs"), ("conclusions[0]", "2 s")}


def test_hand_written_assumptions_none_conflicts_with_the_generated_note(fx):
    cards = yaml.safe_load((fx / "cards.yaml").read_text())
    cards["cards"][0]["visual_note"] = "Assumptions: NONE."
    (fx / "cards.yaml").write_text(yaml.safe_dump(cards, sort_keys=False))
    b = load(fx)
    assert any("card 'gain'" in e and "assumptions are none" in e and "V1" in e for e in b["validation_errors"])


def test_pdf_build_gets_repo_relative_image_links(tmp_path):
    md = ROOT / "reports" / "temp" / "x" / "r.md"
    t = cli._repo_relative_images("![a](fig/c.png)\n![b](https://x/y.png)\n[l](fig/c.png)", md)
    assert "![a](reports/temp/x/fig/c.png)" in t and "(https://x/y.png)" in t and "[l](fig/c.png)" in t


# --- Step 1.7: the 4 open cardkit layout fixes -------------------------------------------------------------------------------

def test_bars_log_axis_scales_and_rejects_nonpositive(fx, tmp_path):
    b = load(fx)
    res = SC.Resolver(fx, fx, b["rows"], {})
    ctx = CH.Ctx(res, fx, b["rows"], SC.STATUS_EDGE, [], "test")
    (fx / "sim" / "log_test.json").write_text(json.dumps({"a_t": 18.0, "a_w": 22.0, "b_t": 53.0, "b_w": 750.0, "z": 0.0, "lim": 17.8}))
    spec = {
        "type": "bars",
        "orient": "v",
        "value_axis": {"label": "film coefficient", "unit": "W/m2K", "log": True},
        "items": [
            {"label": "A", "typ": "sim/log_test.json#a_t", "worst": "sim/log_test.json#a_w"},
            {"label": "B", "typ": "sim/log_test.json#b_t", "worst": "sim/log_test.json#b_w"},
        ],
        "limit": {"value": "sim/log_test.json#lim", "label": "still-air limit 17.8 W/m2K"},
    }
    out = tmp_path / "log_bars.png"
    meta = CH.build_chart(spec, ctx, out)
    assert out.is_file() and out.stat().st_size > 2000
    assert meta["panels"][0]["type"] == "bars"

    bad = dict(spec, items=[{"label": "A", "typ": "sim/log_test.json#z", "worst": "sim/log_test.json#a_w"}])
    with pytest.raises(CH.ChartError, match="strictly positive"):
        CH.build_chart(bad, ctx, tmp_path / "bad.png")


def test_formula_panel_wraps_long_notes_without_extreme_aspect(tmp_path):
    from PIL import Image

    out = tmp_path / "formula.png"
    long_note = (
        "Worst-case regulator headroom uses the minimum upstream rail voltage minus the maximum LDO "
        "dropout voltage at rated load current and junction temperature across all specified operating "
        "corners and tolerances without extrapolating outside the datasheet envelope."
    )
    VIS.draw_formula(out, "Headroom equation across all regulated rails and load corners",
                     ["V_headroom = V_in,min - V_out,max - V_drop,max"], [long_note, long_note])
    w, h = Image.open(out).size
    aspect = w / max(h, 1)
    assert 1.5 <= aspect <= 4.5, f"unexpected formula panel aspect {aspect:.2f} ({w}x{h})"


def test_zero_line_label_grammar_and_horizontal_edge_alignment(fx, tmp_path):
    b = load(fx)
    res = SC.Resolver(fx, fx, b["rows"], {})
    ctx = CH.Ctx(res, fx, b["rows"], SC.STATUS_EDGE, [], "test")
    spec_v = {"type": "bars", "orient": "v", "normalise": "margin", "rows": ["amp2", "zero"]}
    meta_v = CH.build_chart(spec_v, ctx, tmp_path / "zv.png")
    z_v = [lim["label"] for lim in meta_v["panels"][0]["limits"] if lim["value"] == 0.0][0]
    assert "to the above" not in z_v and "inside above" in z_v

    spec_h = {"type": "bars", "orient": "h", "normalise": "margin", "rows": ["amp2", "zero"]}
    meta_h = CH.build_chart(spec_h, ctx, tmp_path / "zh.png")
    z_h = [lim["label"] for lim in meta_h["panels"][0]["limits"] if lim["value"] == 0.0][0]
    assert "inside to the right" in z_h


def test_pptx_renders_visual2_table(fx, tmp_path):
    from cardkit import render_pptx as RP
    from pptx import Presentation

    b = load(fx)
    # Inject a table card carrying both visual (table) and visual2 (table)
    b["cards"].append({
        "id": "dual_tbl",
        "kind": "table",
        "short": "Dual table",
        "title": "Dual table audit",
        "question": "Check both tables appear in PPTX.",
        "model": "",
        "inputs": [],
        "corners": [],
        "commands": [],
        "open_tool": "",
        "rows": [],
        "outside": False,
        "raised_by": [],
        "visual": {"type": "table", "table": {"headers": ["ColA", "ValA"], "rows": [["r1", "10"]]}},
        "visual2": {"type": "table", "table": {"title": "Flagged detail lines", "headers": ["Ref", "Note"], "rows": [["U99", "SentinelValue"]]}},
        "visual_note": "",
        "result_figure": None,
        "result_chart": None,
        "result_table": None,
        "result_note": "",
        "corner_table": None,
        "notes": [],
        "findings": [],
        "verdict_rows": [],
    })
    out = tmp_path / "dual.pptx"
    RP.render_pptx(b, out)
    prs = Presentation(str(out))
    all_text = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                all_text.append(shape.text_frame.text)
            if shape.has_table:
                for row in shape.table.rows:
                    all_text.extend(cell.text for cell in row.cells)
    joined = "\n".join(all_text)
    assert "Flagged detail lines" in joined and "SentinelValue" in joined


def test_html_renders_row_no_follow_with_short_label(fx):
    """Regression: a card with a row-level row_no_follow crashed render_html with a NameError (short_labels was not in scope)."""
    from cardkit import render_html, render_md
    b = load(fx)
    card = next(c for c in b["cards"] if c["id"] == "rail")
    card["row_no_follow"] = {"rail": "RowNoFollowSentinel: benign, closes here"}
    b["short_labels"] = {**(b.get("short_labels") or {}), "rail": "RailShortLabel"}
    html = render_html.render_html(b, fx / "out" / "nf.html").read_text()
    assert "RailShortLabel</b> (no follow): RowNoFollowSentinel" in html
    md = render_md.render_md(b, fx / "out" / "nf.md").read_text()
    assert "RowNoFollowSentinel" in md
