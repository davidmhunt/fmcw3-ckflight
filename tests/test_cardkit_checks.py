"""cardkit report checks (tools/cardkit/report_checks.py) and the cardkit fixes of brd-02's open list: small fixtures only, no deck build."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import coverage as COV  # noqa: E402
from cardkit import report_checks as RC, schema as SC, visuals as VIS  # noqa: E402


# ---------------------------------------------------------------------------------------------- every evaluation has a card
def _bundle(dom, cards):
    return {"analysis_dir": str(ROOT / "analysis" / dom), "cards": cards}


def test_every_evaluation_of_a_domain_needs_a_card():
    import evaluations as EV
    cov = EV.load_coverage(ROOT, "thermal")
    all_rows = [str(r["id"]) for r in cov["rows"]]
    assert RC.evaluation_problems(_bundle("thermal", [{"id": "all", "rows": all_rows}])) == []
    probs = RC.evaluation_problems(_bundle("thermal", [{"id": "none", "rows": []}]))
    reg = EV.load_register(ROOT)
    assert len(probs) == len(EV.of_domain(reg, "thermal"))
    assert all(p.startswith("evaluation THM-") and "has no card" in p for p in probs)


def test_an_evaluation_whose_rows_are_on_no_card_names_the_rows():
    import evaluations as EV
    cov = EV.load_coverage(ROOT, "thermal")
    ans = EV.answering(cov)
    eid = sorted(ans)[0]
    keep = [str(r["id"]) for r in cov["rows"] if str(r["id"]) not in {str(x["id"]) for x in ans[eid]}]
    probs = RC.evaluation_problems(_bundle("thermal", [{"id": "c", "rows": keep}]))
    mine = [p for p in probs if p.startswith(f"evaluation {eid} ")]
    assert mine and "are on no card" in mine[0]


def test_a_fixture_outside_the_register_has_nothing_to_check(tmp_path):
    d = tmp_path / "analysis" / "fx"
    d.mkdir(parents=True)
    assert RC.evaluation_problems({"analysis_dir": str(d), "cards": []}) == []


# ---------------------------------------------------------------------------------------------- fonts and cut cells in a deck
def _deck(path, runs=(), table=None):
    from pptx import Presentation
    from pptx.util import Inches, Pt
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = "Card one: result"
    for i, (txt, pt) in enumerate(runs):
        tb = s.shapes.add_textbox(Inches(0.5), Inches(2 + i * 0.5), Inches(5), Inches(0.4))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = txt
        r.font.size = Pt(pt)
    if table:
        widths, rows, pt, rh = table
        shp = s.shapes.add_table(len(rows), len(widths), Inches(0.5), Inches(4), Inches(sum(widths)), Inches(rh * len(rows)))
        for ci, w in enumerate(widths):
            shp.table.columns[ci].width = Inches(w)
        for ri, row in enumerate(rows):
            shp.table.rows[ri].height = Inches(rh)
            for ci, v in enumerate(row):
                p = shp.table.cell(ri, ci).text_frame.paragraphs[0]
                p.text = v
                p.font.size = Pt(pt)
                for r in p.runs:
                    r.font.size = Pt(pt)
    prs.save(str(path))
    return path


def test_a_font_under_the_minimum_fails_and_names_the_slide(tmp_path):
    p = _deck(tmp_path / "a.pptx", runs=[("readable text", 10), ("tiny label", 7)])
    probs = RC.pptx_problems(p)
    assert len(probs) == 1
    assert "slide 1 (Card one: result)" in probs[0] and "7 pt is below the 9 pt minimum" in probs[0] and "tiny label" in probs[0]
    assert RC.pptx_problems(_deck(tmp_path / "b.pptx", runs=[("nine", 9), ("ten", 10.5)])) == []


def test_a_long_part_number_in_a_narrow_table_column_is_a_cut_cell(tmp_path):
    rows = [["U1", "LMR51420YFDDCR"], ["U2", "W25Q128JVPIQ"]]
    cut = RC.pptx_problems(_deck(tmp_path / "c.pptx", table=([0.8, 0.9], rows, 11, 0.4)))
    assert cut and all("table cell cut" in m and "slide 1" in m for m in cut)
    assert any("LMR51420YFDDCR" in m for m in cut)
    ok = RC.pptx_problems(_deck(tmp_path / "d.pptx", table=([0.8, 2.2], rows, 11, 0.4)))
    assert ok == []


def test_a_cell_with_more_text_than_its_row_holds_is_cut(tmp_path):
    rows = [["a", "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen"]]
    probs = RC.pptx_problems(_deck(tmp_path / "e.pptx", table=([0.8, 1.6], rows, 11, 0.3)))
    assert any("needs" in m and "table cell cut" in m for m in probs)


def test_column_widths_keep_the_longest_unbroken_word():
    head = ["Part", "MPN", "Rating"]
    rows = [["U29", "HMC431LP4E", "85 C"], ["U18", "LMR51420YFDDCR", "125 C"], ["U8", "W25Q128JVPIQ", "85 C"]]
    w = RC.column_widths(head, rows, 12.6, 11.0)
    assert abs(sum(w) - 12.6) < 1e-6
    for r in rows:
        assert RC.cut_words(r, w, 11.0, 0.12, True) == []
    equal = [12.6 / 3] * 3
    assert RC.cut_words(rows[1], [0.8, 1.0, 0.8], 11.0)          # a 1.0 in column cuts the 14-character part number
    assert equal and RC.cut_words(rows[1], equal, 11.0) == []


def test_chart_text_under_the_minimum_is_found():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots()
    ax.set_xlabel("time (s)", fontsize=9)
    ax.annotate("limit 100 C", (0, 0), fontsize=7)
    try:
        probs = RC.small_chart_text(fig)
    finally:
        plt.close(fig)
    assert probs == ["chart text 7 pt is below the 9 pt minimum: 'limit 100 C'"]


def test_cardkit_charts_draw_no_text_under_the_minimum():
    import re
    src = (ROOT / "tools" / "cardkit" / "charts.py").read_text()
    sizes = [float(x) for x in re.findall(r"fontsize=([0-9.]+)", src)]
    assert sizes and min(sizes) >= RC.MIN_FONT_PT


# ---------------------------------------------------------------------------------------------- the open cardkit items of brd-02
def _row(unit="C Tj", worst=98.0, typ=80.0, limit=100.0, margin=2.0, rel=2.0, status="Marginal"):
    n = lambda v: NS(value=v, text=f"{v:g}")
    return NS(spec={"unit": unit, "digits": 1, "limit": {"type": "max"}}, method="calculation", unresolved="", typ=n(typ), worst=n(worst),
              limit=n(limit), margin=margin, margin_rel=rel, uncertainty=None, status=status, lo=None, hi=None)


def test_a_margin_to_a_celsius_limit_is_not_a_percent():
    for u in ("C Tj", "C local", "°C", "C", "K"):
        assert SC.is_temperature(u)
    for u in ("V", "dBm", "W", "A", "mm"):
        assert not SC.is_temperature(u)
    assert "%" not in SC.margin_text(_row())
    assert SC.margin_text(_row()).strip() == "2.0 C Tj"
    assert "(2 %)" in SC.margin_text(_row(unit="V"))
    assert "%" not in SC.verdict_short(_row())
    assert "%" in SC.verdict_short(_row(unit="V"))
    assert "% of limit" not in " ".join(SC.verdict(_row(), {})["lines"])


def test_a_verdict_line_shows_both_cases_and_can_lead_with_the_cooling_needed():
    labels = {"typical": "vented, typical dissipation", "worst": "still air, worst-case dissipation"}
    short = SC.verdict_short(_row(), labels, "Needs 85 W/m2K per face.")
    assert short.startswith("Needs 85 W/m2K per face. ")
    assert "still air, worst-case dissipation 98.0 C Tj" in short and "vented, typical dissipation 80.0 C Tj" in short
    v = SC.verdict(_row(), {}, labels, "Needs 85 W/m2K per face.")
    assert v["lines"][0] == "Needs 85 W/m2K per face."
    assert "vented, typical dissipation 80 C Tj; still air, worst-case dissipation 98 C Tj" in v["lines"][1]
    plain = SC.verdict(_row(), {})["lines"]
    assert plain[0].startswith("Result: typical ") and "worst" in plain[0]
    assert SC.verdict_short(_row()).startswith("Worst 98.0 C Tj vs 100 C Tj max")


def test_the_equation_panel_is_drawn_at_the_size_it_is_placed(tmp_path):
    eqs = VIS.split_equations([r"a = b, \qquad c = \frac{d}{e}", r"T_j = T_a + P\,\theta"])
    assert eqs == ["a = b", r"c = \frac{d}{e}", r"T_j = T_a + P\,\theta"]
    h = VIS.equation_panel_height(len(eqs), 1, 4.2)
    got = VIS.draw_equation_panel(tmp_path / "eq.png", eqs, 4.2, h, 1)
    assert got["fits"] and got["pt"] >= 9 and got["png"].is_file()
    from PIL import Image
    assert Image.open(got["png"]).size == (840, int(round(h * 200)))      # exactly the placed size: not scaled down on the slide
    crowded = VIS.draw_equation_panel(tmp_path / "eq2.png", [r"x = " + r"\frac{a}{b} + " * 40 + "c"], 4.2, 0.9, 1)
    assert not crowded["fits"] and crowded["pt"] == 9.0
