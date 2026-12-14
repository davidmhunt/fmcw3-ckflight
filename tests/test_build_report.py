"""Tests of tools/build_report.py and tools/deck_template.py on a tiny fixture analysis."""
import shutil
import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_report as br  # noqa: E402
import deck_template as dt  # noqa: E402

FIGURES = textwrap.dedent("""
    from pathlib import Path
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    b = Path("build"); b.mkdir(exist_ok=True)
    plt.bar(["a", "b"], [1, 2]); plt.savefig(b / "fig.png"); plt.close()
    (b / "t.csv").write_text("name,count\\nx,1\\ny,2\\n")
""")
DECK = textwrap.dedent("""
    slides:
      - {layout: title, title: Fixture, bullets: [sub]}
      - {layout: bullet, title: Points, bullets: [one, two], note: hello}
      - {layout: figure, title: Fig, figure: fig.png}
      - {layout: table, title: Tab, table: t.csv}
      - {layout: decisions, title: Decide, bullets: [pick one]}
""")
REPORT = "# Fixture\n\n![fig](build/fig.png)\n"


@pytest.fixture
def fixture(tmp_path):
    d = tmp_path / "99_fix"
    d.mkdir()
    (d / "figures.py").write_text(FIGURES)
    (d / "deck.yaml").write_text(DECK)
    (d / "writeup.md").write_text(REPORT)
    return d


def test_overflow_flags_long_bullets():
    ok = {"layout": "bullet", "title": "T", "bullets": ["short"] * 4}
    bad = {"layout": "bullet", "title": "T", "bullets": ["word " * 60] * 8}
    assert dt.overflow_problems(ok) == []
    assert any("bullets overflow" in m for m in dt.overflow_problems(bad))


def test_overflow_flags_long_title():
    s = {"layout": "bullet", "title": "x" * 400, "bullets": []}
    assert any("title overflows" in m for m in dt.overflow_problems(s))


def test_bigger_font_overflows_sooner():
    paras = ["word " * 20] * 6
    small = dt.estimate_height_in(paras, 12.1, 14)
    big = dt.estimate_height_in(paras, 12.1, 28)
    assert big > small


def test_check_ok(fixture, capsys):
    assert br.main([str(fixture), "--check"]) == 0
    assert "check ok" in capsys.readouterr().out


def test_archive_key_picks_output_dir(fixture, tmp_path):
    out = tmp_path / "reports"
    assert not br.is_archived(fixture)
    assert br.output_dir(fixture, out) == out
    (fixture / "deck.yaml").write_text("archive: true\n" + DECK)
    assert br.is_archived(fixture)
    assert br.output_dir(fixture, out) == out / "archive"
    assert br.main([str(fixture), "--check"]) == 0


def test_repo_archive_set():
    root = Path(__file__).resolve().parent.parent / "analysis"
    old = {"00_baseline", "01_parts", "02_pa", "03_sourcing", "11_board_1rx", "12_rail_loads",
           "15_rx1_powerup", "20_adc_2rx_apply"}
    for d in sorted(root.glob("[0-9][0-9]_*")):
        if (d / "deck.yaml").is_file():
            assert br.is_archived(d) == (d.name in old), d.name


def test_fallback_analysis_is_not_in_build_all(tmp_path):
    import build_all
    for name, extra in (("01_a", ""), ("02_b", "fallback: true\n")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "deck.yaml").write_text(extra + "slides: []\n")
    assert [d.name for d in build_all.find_analyses(tmp_path)] == ["01_a"]
    root = Path(__file__).resolve().parent.parent / "analysis"
    # superseded analyses leave the build_all set: 20_adc_2rx_apply (ana-?), 12_rail_loads (ana-01, by 31_power)
    names = [d.name for d in build_all.find_analyses(root)]
    assert "20_adc_2rx_apply" not in names and "12_rail_loads" not in names
    assert "15_rx1_powerup" not in names           # retired by ana-02 (superseded by 32_sequencing)
    assert "31_power" in names and "32_sequencing" in names


def test_check_missing_figure(fixture, capsys):
    (fixture / "deck.yaml").write_text(DECK.replace("fig.png", "nope.png"))
    assert br.main([str(fixture), "--check"]) == 1
    assert "missing figure build/nope.png" in capsys.readouterr().err


def test_check_unresolved_reference(fixture, capsys):
    (fixture / "writeup.md").write_text(REPORT + "\n![x](build/gone.png)\n")
    assert br.main([str(fixture), "--check"]) == 1
    assert "unresolved reference build/gone.png" in capsys.readouterr().err


def test_expand_targets_table_and_fact(tmp_path):
    import targets as tg
    (tmp_path / "t.csv").write_text("a,b\n1,x|y\n")
    (tmp_path / "facts.json").write_text('{"n": 7}')
    ts = tg.load("default")
    out = br.expand_report("{{targets}}\n\n{{table:t.csv}}\n\nn={{fact:n}}", tmp_path, ts)
    assert "max_range_m" in out and tg.describe(ts) in out and "range_resolution_m" in out
    assert "| 1 | x\\|y |" in out and "n=7" in out


def test_expand_unknown_placeholder_fails(tmp_path):
    import targets as tg
    ts = tg.load("default")
    for bad in ("{{table:nope.csv}}", "{{fact:nope}}", "{{wat}}"):
        with pytest.raises(ValueError):
            br.expand_report(bad, tmp_path, ts)


def test_check_unresolved_placeholder(fixture, capsys):
    (fixture / "writeup.md").write_text(REPORT + "\n{{table:gone.csv}}\n")
    assert br.main([str(fixture), "--check"]) == 1
    assert "missing table build/gone.csv" in capsys.readouterr().err


def test_check_overflow(fixture, capsys):
    (fixture / "deck.yaml").write_text(
        "slides:\n  - layout: bullet\n    title: T\n    bullets: [%s]\n" % ("word " * 400))
    assert br.main([str(fixture), "--check"]) == 1
    assert "overflow" in capsys.readouterr().err


def test_build_pptx(fixture, tmp_path):
    from pptx import Presentation
    out = tmp_path / "out"
    br.run_figures(fixture, "default")
    out.mkdir()
    br.build_pptx(br.load_deck(fixture), fixture / "build", out / "x.pptx")
    prs = Presentation(str(out / "x.pptx"))
    assert len(prs.slides) == 5  # build_pptx draws exactly the slides it is given
    assert prs.slide_width / prs.slide_height == pytest.approx(16 / 9, rel=1e-3)
    assert prs.slides[1].notes_slide.notes_text_frame.text == "hello"


# ---------------------------------------------------------------------------------------------
# Template decks (`template:` in deck.yaml)
# ---------------------------------------------------------------------------------------------
REAL_TEMPLATE = Path(__file__).resolve().parent.parent / "reports" / "templates" / "CPSL@Duke_Template.pptx"

TEMPLATE_DECK = textwrap.dedent("""
    template: tpl.pptx
    slides:
      - {layout: title, title: Fixture, subtitle: sub}
      - layout: outline
        title: "Outline (1 of 1)"
        rows:
          - {section: Same on both boards}
          - {n: 1, title: First decision, why: because, boards: Both, change: New footprint, bought: JLC stock}
          - {n: 2, title: Second, why: split, boards: Both, change: [No board change, New footprint],
             bought: ["1-RX: JLC stock", "2-RX: JLC global sourcing"]}
        followups:
          heading: Follow-ups
          rows: [{what: Check the pads, frm: "1", where: par-12}]
      - {layout: summary, title: "1. Summary", rows: [[Change, a to b], [Why, because]], figure: fig.png,
         caption: where it sits, sources: [par-03]}
      - {layout: figure, title: "1. Fig", figure: fig.png, bullets: [one, two], sources: x}
      - {layout: figure_pair, title: "1. Pair", figures: [fig.png, fig.png], caption: both}
      - {layout: figure_bullets, title: "1. Fig and bullets", figure: fig.png, bullets: [one]}
      - {layout: table, title: "1. Table", table: t.csv, note: n}
      - {layout: followup, title: "1. Follow-up", fields: [[Issue, text], [Decision needed, who]], figure: fig.png}
""")


def make_template(path):
    """A stand-in for the real template: a title slide plus two sample slides to be dropped."""
    from pptx import Presentation
    prs = Presentation()
    prs.slides.add_slide(prs.slide_layouts[0])
    prs.slides.add_slide(prs.slide_layouts[1])
    prs.slides.add_slide(prs.slide_layouts[1])
    prs.save(str(path))


@pytest.fixture
def tfix(fixture):
    make_template(fixture / "tpl.pptx")
    (fixture / "deck.yaml").write_text(TEMPLATE_DECK)
    br.run_figures(fixture, "default")
    return fixture


def _template_slides(d):
    return br.load_deck(d)


def test_template_key_is_read(tfix, fixture):
    assert br.load_template(tfix) == (tfix / "tpl.pptx").resolve()
    (tfix / "deck.yaml").write_text(DECK)
    assert br.load_template(tfix) is None
    (tfix / "deck.yaml").write_text("template: nope.pptx\n" + DECK)
    with pytest.raises(SystemExit):
        br.load_template(tfix)


def test_template_deck_check_ok(tfix, capsys):
    assert br.main([str(tfix), "--check"]) == 0
    assert "check ok" in capsys.readouterr().out


def test_template_deck_builds_on_template_slides(tfix, tmp_path):
    from pptx import Presentation
    out = tmp_path / "t.pptx"
    br.build_pptx(_template_slides(tfix), tfix / "build", out, br.load_template(tfix))
    prs = Presentation(str(out))
    # title + outline + summary + figure + pair + fig_bullets + table + follow-up; sample slides dropped
    assert len(prs.slides) == 8
    assert prs.slides[0].slide_layout.name == prs.slide_layouts[0].name
    assert all(s.slide_layout.name == prs.slide_layouts[1].name for s in list(prs.slides)[1:])
    assert prs.slides[1].shapes.title.text == "Outline (1 of 1)"
    assert prs.slides[0].shapes[0].text_frame.text == "Fixture"


def test_template_drops_shape_shadows(tfix, tmp_path):
    from pptx import Presentation
    out = tmp_path / "t.pptx"
    br.build_pptx(_template_slides(tfix), tfix / "build", out, br.load_template(tfix))
    ns = "{http://schemas.openxmlformats.org/presentationml/2006/main}style"
    for s in Presentation(str(out)).slides:
        assert not [sh for sh in s.shapes if sh._element.find(ns) is not None]


def test_template_layouts_need_the_key(tfix, capsys):
    (tfix / "deck.yaml").write_text(TEMPLATE_DECK.replace("template: tpl.pptx\n", ""))
    assert br.main([str(tfix), "--check"]) == 1
    assert "layout 'outline' not one of" in capsys.readouterr().err


def test_template_title_on_one_line(tfix):
    slides = [{"layout": "bullet", "title": "x" * 80, "bullets": ["a"]}]
    msgs = br.check_deck(slides, tfix / "build", br.load_template(tfix))
    assert any("title wraps" in m for m in msgs)
    ok = [{"layout": "bullet", "title": "1. FPGA (U30): industrial grade instead of commercial", "bullets": ["a"]}]
    assert br.check_deck(ok, tfix / "build", br.load_template(tfix)) == []


def test_template_text_inside_its_box(tfix):
    long = "word " * 1500
    for slide in (
        {"layout": "summary", "title": "S", "rows": [["Why", long]]},
        {"layout": "followup", "title": "F", "fields": [["Issue", long]]},
        {"layout": "figure", "title": "G", "figure": "fig.png", "caption": long},
        {"layout": "outline", "title": "O", "rows": [{"n": 1, "title": "t" * 120, "why": "w",
                                                      "boards": "Both", "change": "Not fitted", "bought": "Not bought"}]},
    ):
        msgs = br.check_deck([slide], tfix / "build", br.load_template(tfix))
        assert msgs, slide["layout"]


def test_template_unknown_chip_figure_and_table(tfix):
    tpl = br.load_template(tfix)
    bad_chip = {"layout": "outline", "title": "O", "rows": [{"n": 1, "title": "t", "boards": "Nobody",
                                                             "change": "Not fitted", "bought": "Not bought"}]}
    assert any("unknown chip 'Nobody'" in m for m in br.check_deck([bad_chip], tfix / "build", tpl))
    assert any("missing figure build/no.png" in m for m in
               br.check_deck([{"layout": "figure", "title": "F", "figure": "no.png"}], tfix / "build", tpl))
    assert any("missing table build/no.csv" in m for m in
               br.check_deck([{"layout": "table", "title": "T", "table": "no.csv"}], tfix / "build", tpl))
    assert any("not one of" in m for m in br.check_deck([{"layout": "wat", "title": "T"}], tfix / "build", tpl))


def test_template_table_splits_and_colours(tfix, tmp_path):
    from pptx import Presentation
    rows = [[f"R{i}", "decided" if i % 2 else "proposed", str(i - 10)] for i in range(40)]
    slide = {"layout": "table", "title": "Big", "head": ["Ref", "Status", "Margin"], "rows": rows,
             "widths": [2, 4, 2], "fill": {1: {"decided": "good", "proposed": "warn"}}, "fill_sign": [2]}
    out = tmp_path / "t.pptx"
    br.build_pptx([slide], tfix / "build", out, br.load_template(tfix))
    prs = Presentation(str(out))
    titles = [s.shapes.title.text for s in prs.slides]
    assert len(titles) > 1 and titles[0] == f"Big (1 of {len(titles)})" and titles[-1].endswith(f"({len(titles)} of {len(titles)})")
    fills = set()
    for s in prs.slides:
        for sh in s.shapes:
            if sh.shape_type == 1 and sh.fill.type == 1:
                fills.add(str(sh.fill.fore_color.rgb))
    assert {"D8EED8", "FFF0C7", "F6D0D0"} <= fills  # good, warn, bad
    # every row is on exactly one page
    texts = [sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame]
    assert all(texts.count(f"R{i}") == 1 for i in range(40))


def test_template_table_from_csv_and_bad_colour(tfix):
    tpl = br.load_template(tfix)
    assert br.check_deck([{"layout": "table", "title": "T", "table": "t.csv"}], tfix / "build", tpl) == []
    bad = {"layout": "table", "title": "T", "rows": [["a", "b"]], "fill": {1: {"b": "purple"}}}
    assert any("purple" in m for m in br.check_deck([bad], tfix / "build", tpl))


def test_template_targets_slide_flag(tfix):
    import targets as tg
    ts = tg.load("default")
    slides = [{"layout": "title", "title": "T"}, {"layout": "table", "title": "Mine", "targets": True,
                                                  "rows": [["a", "b"]]}]
    out = br.with_targets_slide(slides, tfix / "build", ts)
    assert out == slides
    plain = br.with_targets_slide([slides[0]], tfix / "build", ts)
    # the design table is one file when it fits a slide, else one file per page (the whole table stays in TARGETS_CSV)
    assert plain[1]["table"] in (br.TARGETS_CSV, "targets_design_1.csv")
    assert (tfix / "build" / br.TARGETS_CSV).is_file()


def test_deck_without_template_is_as_before(fixture, tmp_path):
    from pptx import Presentation
    br.run_figures(fixture, "default")
    assert br.load_template(fixture) is None
    out = tmp_path / "x.pptx"
    br.build_pptx(br.load_deck(fixture), fixture / "build", out, None)
    prs = Presentation(str(out))
    assert len(prs.slides) == 5 and prs.slide_width / prs.slide_height == pytest.approx(16 / 9, rel=1e-3)
    assert prs.slides[1].notes_slide.notes_text_frame.text == "hello"
    # the template layouts are not available without the key
    assert set(dt.LAYOUTS) == {"title", "bullet", "figure", "table", "decisions"}
    assert br.check_deck([{"layout": "summary", "title": "S"}], fixture / "build")


@pytest.mark.skipif(not REAL_TEMPLATE.is_file(), reason="reports/templates/CPSL@Duke_Template.pptx not present")
def test_real_template_deck(tfix, tmp_path):
    from pptx import Presentation
    shutil.copy(REAL_TEMPLATE, tfix / "tpl.pptx")
    tpl = br.load_template(tfix)
    assert br.check_deck(_template_slides(tfix), tfix / "build", tpl) == []
    out = tmp_path / "t.pptx"
    br.build_pptx(_template_slides(tfix), tfix / "build", out, tpl)
    prs = Presentation(str(out))
    assert len(prs.slides) == 8
    assert prs.slides[2].slide_layout.name == "Body slide Type 1"
    # a title that fits on the template's 28 pt title line, and one that does not
    assert br.check_deck([{"layout": "bullet", "title": "x" * 70}], tfix / "build", tpl)


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc not installed (use ./run)")
def test_full_build(fixture, tmp_path):
    out = tmp_path / "out"
    assert br.main([str(fixture), "--out", str(out)]) == 0
    assert (out / "99_fix.pdf").stat().st_size > 0
    assert (out / "99_fix.pptx").stat().st_size > 0
    assert (out / "99_fix_ppt.pdf").stat().st_size > 0


def _spy_build(monkeypatch, fixture, tmp_path, *flags):
    """Run br.main with the two slow exporters replaced by recorders; return which of them ran."""
    ran = []
    monkeypatch.setattr(br, "build_pdf", lambda adir, out, ts, stamp: ran.append("report_pdf"))
    monkeypatch.setattr(br, "build_deck_pdf", lambda pptx, out: ran.append("deck_pdf"))
    assert br.main([str(fixture), "--out", str(tmp_path / "out"), *flags]) == 0
    return ran, tmp_path / "out"


def test_deck_only_builds_the_pptx_and_skips_pandoc_and_libreoffice(fixture, tmp_path, monkeypatch):
    ran, out = _spy_build(monkeypatch, fixture, tmp_path, "--deck-only")
    assert ran == []
    assert (out / "99_fix.pptx").stat().st_size > 0


def test_no_pdf_skips_only_the_deck_pdf(fixture, tmp_path, monkeypatch):
    ran, out = _spy_build(monkeypatch, fixture, tmp_path, "--no-pdf")
    assert ran == ["report_pdf"]
    assert (out / "99_fix.pptx").stat().st_size > 0


def test_default_build_runs_both_exporters(fixture, tmp_path, monkeypatch):
    ran, _ = _spy_build(monkeypatch, fixture, tmp_path)
    assert ran == ["report_pdf", "deck_pdf"]
