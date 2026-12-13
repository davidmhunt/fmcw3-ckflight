"""cardkit: the medium-priority fixes M1-M3 of the independent audit (reports/temp/format_trial/AGY_AUDIT.md) and the test gaps of its
section 3 (board, HTML and Markdown renderers, PPTX layout, ltraw, checks), on the synthetic fixture analysis
(tests/fixtures/cardkit/fx). The PPTX tests need reports/templates/CPSL@Duke_Template.pptx (untracked in the repository, so they are
skipped in a clone without it, exactly as in tests/test_cardkit.py)."""
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))

from cardkit import board, checks as CHK, cli, ltraw, render_html, render_md, render_pptx as RP, schema as SC  # noqa: E402
from test_cardkit import _write_raw, needs_template, TEMPLATE  # noqa: E402,F401
from test_cardkit_agy import edit  # noqa: E402
from test_cardkit_fixes import fx, injected  # noqa: E402,F401  (fx is a fixture)

DS = {"DS1": {"title": "Part <1> datasheet", "url": "https://example.com/ds1.pdf", "file": None}}


def load(fx_dir, **kw):
    inj = injected()
    inj["datasheets"] = DS
    return SC.load_bundle(fx_dir / "cards.yaml", fig_dir=fx_dir / "_fig", injected=inj, **kw)


def rich(raw):
    """The fixture plus a table card, a deep dive, a datasheet link, a corner table and text that needs HTML escaping."""
    c0 = raw["cards"][0]
    c0["title"] = "Gain <b>& TX</b> level"
    c0["inputs"].append({"text": "The part <U1> data", "sheet": "DS1", "page": 3})
    c0["corner_table"] = {"title": "Corners <x>", "headers": ["A", "B"], "rows": [["1", "2|3"]]}
    c0["result"]["table"] = {"title": "Result", "headers": ["Item", "Value"], "rows": [["gain row", "{row: amp.worst}"]]}
    raw["cards"].append({
        "id": "tbl", "short": "Budget", "kind": "table", "title": "Budget table card", "rows": [],
        "question": "What is the budget?", "commands": ["./run python3 model.py"],
        "visual": {"type": "table", "headers": ["Stage", "Level"], "rows": [["LNA", "{row: amp.typ}"]]},
        "result": {"table": {"headers": ["Total"], "rows": [["{row: amp2.typ}"]]}, "note": "The budget note."},
    })
    raw["cards"].append({
        "id": "dd", "short": "Deep", "kind": "deep_dive", "title": "Deep dive of the TX level", "raised_by": ["amp2"],
        "question": "Why short?", "model": "Hand calc.", "commands": ["./run python3 model.py"],
        "dd_verdict": "The shortfall is real.", "moved": "It moved by 1 dB.",
    })
    raw["cards"][0]["deep"] = "dd"


@pytest.fixture
def rb(fx):
    edit(fx, rich)
    b = load(fx)
    assert b["validation_errors"] == [], b["validation_errors"]
    return fx, b


# --- board.py ------------------------------------------------------------------------------------------------------------------

def test_board_from_netlist_reads_the_refs_of_the_export(tmp_path, monkeypatch):
    monkeypatch.setattr(board.shutil, "which", lambda n: "/usr/bin/kicad-cli")

    def fake_run(argv, **kw):
        Path(argv[argv.index("-o") + 1]).write_text('(export (components (comp (ref "R1") (value 1k)) (comp (ref "U7"))))')
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(board.subprocess, "run", fake_run)
    assert board._from_netlist(tmp_path / "x.kicad_sch") == {"R1", "U7"}
    monkeypatch.setattr(board.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(argv, 1, "", "boom"))
    assert board._from_netlist(tmp_path / "x.kicad_sch") is None
    monkeypatch.setattr(board.shutil, "which", lambda n: None)
    assert board._from_netlist(tmp_path / "x.kicad_sch") is None


SHEET = '''(kicad_sch (lib_symbols (symbol "Device:R" (property "Reference" "R" (at 0 0 0)) (symbol "R_0_1")))
 (symbol (lib_id "Device:R") (instances (project "p" (path "/a" (reference "R12") (unit 1)))))
 (symbol (lib_id "power:GND") (instances (project "p" (path "/a" (reference "#PWR04") (unit 1)))))
 (symbol (lib_id "Device:U") (instances (project "p" (path "/a" (reference "U?") (unit 1))))))'''


def test_board_from_sheets_does_not_take_library_prefixes_for_refdes(tmp_path):
    (tmp_path / "a.kicad_sch").write_text(SHEET)
    refs = board._from_sheets(tmp_path)
    assert "R12" in refs and "R" not in refs and "U" not in refs          # the audit feared lib_symbols leaks: none exist in this format


def test_board_refdes_filters_power_flags_and_unannotated_parts(tmp_path, monkeypatch):
    (tmp_path / "a.kicad_sch").write_text(SHEET)
    monkeypatch.setattr(board.shutil, "which", lambda n: None)            # no kicad-cli: the sheet files are read
    board.board_refdes.cache_clear()
    try:
        assert board.board_refdes(str(tmp_path)) == frozenset({"R12"})   # '#PWR04' and 'U?' are not refdes
    finally:
        board.board_refdes.cache_clear()


# --- HTML and Markdown ---------------------------------------------------------------------------------------------------------

def test_html_page_script_keeps_the_status_filter_and_the_search_together(rb):
    fx_dir, b = rb
    html = render_html.render_html(b, fx_dir / "out" / "x.html").read_text()
    assert "var activeStatus" in html and "activeQuery=''" in html and "function applyRows" in html
    sf = html[html.index("function searchAll"):html.index("function copyCmd")]
    assert "applyRows()" in sf and "style.display" in sf and "activeStatus" not in sf.split("applyRows()")[0]
    assert "document.execCommand('copy')" in html                          # file:// has no navigator.clipboard


def test_html_sidebar_search_text_has_the_refdes_of_the_rows(rb):
    fx_dir, b = rb
    html = render_html.render_html(b, fx_dir / "out" / "x.html").read_text()
    m = re.search(r"<a class='card-link' href='#gain' data-search='([^']*)'", html)
    assert m and "u1" in m.group(1) and "c3" not in m.group(1).split()[0:0] and "amp2" in m.group(1)


def test_html_escapes_card_text_and_renders_table_deep_dive_corner_table_and_datasheet_links(rb):
    fx_dir, b = rb
    html = render_html.render_html(b, fx_dir / "out" / "x.html").read_text()
    assert "Gain <b>& TX</b>" not in html and "Gain &lt;b&gt;&amp; TX&lt;/b&gt; level" in html
    assert "The part &lt;U1&gt; data" in html
    assert "<summary>Corners &lt;x&gt;</summary>" in html and "2|3" in html                  # corner table
    assert "class='card table-card' id='tbl'" in html and "Budget / summary table card" in html
    assert "Stage" in html and "LNA" in html and "Total" in html                              # visual table and result table
    assert "class='card deep' id='dd'" in html and "Deep dive &middot; raised by" in html and "It moved by 1 dB." in html
    assert "href='https://example.com/ds1.pdf'" in html and ">DS1 p.3</a>" in html and "Part &lt;1&gt; datasheet" in html


def test_markdown_has_the_table_and_deep_dive_cards_corner_table_and_datasheet_ref(rb):
    fx_dir, b = rb
    md = render_md.render_md(b, fx_dir / "out" / "x.md").read_text()
    assert "## Budget table card [TABLE]" in md and "| Stage | Level |" in md and "| Total |" in md
    assert "## Deep dive of the TX level [DEEP DIVE]" in md and "*Raised by:* `amp2`" in md
    assert "**Deep-dive verdict:** The shortfall is real." in md and "How the number moved:" in md
    assert "**Corners <x>**" in md and "2\\|3" in md                                          # a pipe in a cell is escaped
    assert "(`DS1, p. 3`)" in md


def test_a_row_without_a_corner_has_no_empty_parentheses(fx):
    b = load(fx)
    b["rows"]["amp"].spec["result"]["corner"] = ""
    html = render_html.render_html(b, fx / "out" / "x.html").read_text()
    md = render_md.render_md(b, fx / "out" / "x.md").read_text()
    assert " ()" not in html and " ()" not in md
    b["rows"]["amp"].spec["result"]["corner"] = "low supply"
    assert "17.5 dB (low supply)" in render_md.render_md(b, fx / "out" / "y.md").read_text()


SVG = '<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="5" height="5"/></svg>'


def _svg_cards(raw):
    raw["cards"][2]["visual"] = {"type": "image", "file": "sim/x.svg"}
    raw["cards"][2]["result"] = {"figure": "sim/x.svg"}
    raw["context"]["system_figure"] = "sim/x.svg"


def test_svg_images_are_inlined_in_html_and_named_as_errors_for_pptx_and_pdf(fx):
    (fx / "sim" / "x.svg").write_text(SVG)
    edit(fx, _svg_cards)
    b = load(fx)
    assert b["validation_errors"] == [], b["validation_errors"]
    html = render_html.render_html(b, fx / "out" / "x.html").read_text()
    assert html.count("<rect width='5'") + html.count('<rect width="5"') >= 3 and "<?xml" not in html and "data:image/png;base64,PD94" not in html
    probs = SC.svg_problems(b)
    assert len(probs) == 3 and all("x.svg" in p and "convert it to PNG" in p for p in probs)
    assert any("card 'dec' visual" in p for p in probs) and any("card 'dec' result.figure" in p for p in probs)
    assert any("context.system_figure" in p for p in probs)
    with pytest.raises(ValueError, match="convert it to PNG"):
        RP.render_pptx(b, fx / "out" / "x.pptx")


def test_html_picks_the_mime_type_from_the_file(tmp_path):
    from PIL import Image
    Image.new("RGB", (4, 4), "white").save(tmp_path / "a.jpg")
    Image.new("RGB", (4, 4), "white").save(tmp_path / "a.png")
    assert "data:image/jpeg;base64," in render_html._img64(tmp_path / "a.jpg")
    assert "data:image/png;base64," in render_html._img64(tmp_path / "a.png")


def test_report_pdf_links_rewrite_only_image_targets_and_allow_spaces(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "REPO_ROOT", tmp_path)
    md_dir = tmp_path / "reports" / "x"
    md_dir.mkdir(parents=True)
    text = (f"Prose names {tmp_path}/secret and a path ![not](an image) here.\n\n"
            "![chart](fig/my chart.png)\n[the data](data/a b.csv) and [web](https://example.com/x) and [top](#top)\n"
            f"```\ncat {tmp_path}/foo.txt\n```\n")
    out = cli._repo_relative_images(text, md_dir / "r.md")
    assert "![chart](reports/x/fig/my chart.png)" in out and "[the data](data/a b.csv)" in out
    assert "[web](https://example.com/x)" in out and "[top](#top)" in out
    assert f"Prose names {tmp_path}/secret" in out and f"cat {tmp_path}/foo.txt" in out        # prose and code are not rewritten


# --- ltraw ---------------------------------------------------------------------------------------------------------------------

def test_cir_case_tables_take_spice_suffixes(tmp_path):
    cir = tmp_path / "a.cir"
    cir.write_text("* c\n.param cc=table(case,1,100n,2,10u,3,1meg)\n.param rr=table(case, 1,4.7k, 2,-2m)\n")
    t = ltraw.cir_case_tables(cir)
    assert t["cc"] == pytest.approx([1e-7, 1e-5, 1e6]) and t["rr"] == pytest.approx([4700.0, -2e-3])


def test_cir_param_value_takes_negative_numbers_and_only_param_lines(tmp_path):
    cir = tmp_path / "a.cir"
    cir.write_text("* t1=99 in a comment\nRload out 0 t1=7\n.param t1=-5.5m tr=1u\n.param gm=0.001\n+ vref=2.5meg\n")
    assert ltraw.cir_param_value(cir, "t1") == pytest.approx(-5.5e-3)
    assert ltraw.cir_param_value(cir, "tr") == pytest.approx(1e-6)
    assert ltraw.cir_param_value(cir, "vref") == pytest.approx(2.5e6)            # a `+` continuation line
    with pytest.raises(ValueError, match="no parameter 'zz'"):
        ltraw.cir_param_value(cir, "zz")
    (tmp_path / "b.cir").write_text("Rload out 0 t1=7\n* .param t1=3\n")
    with pytest.raises(ValueError, match="no parameter 't1'"):
        ltraw.cir_param_value(tmp_path / "b.cir", "t1")


def test_read_raw_reads_a_double_precision_file(tmp_path):
    names, n = ["time", "V(out)"], 4
    t = np.linspace(0, 1e-3, n)
    v = np.array([0.1234567891234, 1.0000000001, 2.5, 3.3333333333333])
    hdr = (f"Title: t\nFlags: real forward double\nNo. Variables: 2\nNo. Points: {n}\nVariables:\n"
           "\t0\ttime\ttime\n\t1\tV(out)\tvoltage\nBinary:\n")
    body = b"".join(np.float64(t[k]).tobytes() + np.float64(v[k]).tobytes() for k in range(n))
    (tmp_path / "d.raw").write_bytes(hdr.encode("utf-16-le") + body)
    r = ltraw.read_raw(tmp_path / "d.raw")
    assert r["steps"][0]["V(out)"] == pytest.approx(v, rel=0, abs=1e-15)
    _write_raw(tmp_path / "s.raw", names, [{"time": t, "V(out)": v}])                      # single precision stays as it was
    assert ltraw.read_raw(tmp_path / "s.raw")["steps"][0]["V(out)"] == pytest.approx(v, rel=1e-6)


# --- checks.py -----------------------------------------------------------------------------------------------------------------

def test_porcelain_z_reads_renames_and_paths_with_spaces(monkeypatch):
    out = " M a/b.json\0R  new name.json\0old name.json\0?? c d.csv\0"
    monkeypatch.setattr(CHK, "_git", lambda *a: out)
    assert CHK._dirty_paths(["x"]) == {"a/b.json", "new name.json", "old name.json", "c d.csv"}
    monkeypatch.setattr(CHK, "_git", lambda *a: None)
    assert CHK._dirty_paths(["x"]) is None


def test_git_dates_are_looked_up_once_per_file_version(tmp_path, monkeypatch):
    f = tmp_path / "d.json"
    f.write_text("{}")
    calls = []

    def fake_git(*a):
        calls.append(a[0])
        return "" if a[0] == "status" else "1700000000\n"
    monkeypatch.setattr(CHK, "_git", fake_git)
    CHK._TIMES.clear()
    first = CHK._data_times([f])
    again = CHK._data_times([f])
    assert first == again and first[f][1] == 1700000000.0
    assert calls == ["status", "log"]                                   # the second figure check asks git nothing
    f.write_text('{"a": 1}')                                            # a changed file is looked up again
    CHK._data_times([f])
    assert calls == ["status", "log", "status", "log"]
    CHK._TIMES.clear()


def test_data_sources_follow_freshness_yaml_else_sim_json(fx):
    (fx / "sim" / "extra.csv").write_text("a\n1\n")
    names = lambda: sorted(p.name for p in CHK.data_sources(fx))  # noqa: E731
    assert names() == ["curve.json", "survey.json"]
    cfg = yaml.safe_load((fx / "freshness.yaml").read_text())
    cfg["data"].append("sim/extra.csv")
    (fx / "freshness.yaml").write_text(yaml.safe_dump(cfg))
    assert names() == ["curve.json", "extra.csv", "survey.json"]
    (fx / "freshness.yaml").unlink()
    assert names() == ["curve.json", "survey.json"]                       # no record: sim/*.json


# --- PPTX ----------------------------------------------------------------------------------------------------------------------

def _titles(path_or_deck):
    prs = path_or_deck.prs if hasattr(path_or_deck, "prs") else path_or_deck
    return [s.shapes.title.text_frame.text if s.shapes.title is not None else "" for s in prs.slides]


def _texts(slide):
    out = []
    for sh in slide.shapes:
        if sh.has_text_frame:
            out.append(sh.text_frame.text)
        if getattr(sh, "has_table", False) and sh.has_table:
            out += [c.text for r in sh.table.rows for c in r.cells]
    return " | ".join(out)


@needs_template
def test_mini_verdict_table_lists_every_row_of_a_card_with_more_than_three(rb):
    fx_dir, b = rb
    deck = RP.CardDeck(TEMPLATE, fx_dir / "fig")
    s = deck.new_slide("t")
    ids = list(b["rows"])
    assert len(ids) > 3
    y = RP._draw_mini_verdict_table(deck, s, 0.4, 1.4, 6.0, ids, b["rows"], b["short_labels"], max_h=4.0)
    tbl = next(sh.table for sh in s.shapes if getattr(sh, "has_table", False) and sh.has_table)
    assert len(tbl.rows) == len(ids) + 1 and tbl.cell(1, 0).text == "Gain" and y > 1.4
    assert deck.problems == []
    deck2 = RP.CardDeck(TEMPLATE, fx_dir / "fig")
    deck2.new_slide("t")
    RP._draw_mini_verdict_table(deck2, deck2.prs.slides[-1], 0.4, 1.4, 6.0, ids * 6, b["rows"], b["short_labels"], max_h=1.0)
    assert any("verdict table needs" in p for p in deck2.problems)            # what does not fit is reported, not cut


@needs_template
def test_context_decisions_changes_and_table_slides_and_slide_numbers_after_a_long_table(rb, monkeypatch):
    fx_dir, b = rb
    b["cards"][-2]["visual"]["table"]["rows"] = [[f"stage {i}", f"{i}.0"] for i in range(60)]        # the table card: several pages
    seen = []
    orig = RP.CardDeck.new_slide

    def spy(self, title):
        s = orig(self, title)
        m = re.fullmatch(r"slide (\d+)", self.where)
        if m:
            seen.append((int(m.group(1)), len(self.prs.slides)))
        return s
    monkeypatch.setattr(RP.CardDeck, "new_slide", spy)
    out, probs = RP.render_pptx(b, fx_dir / "out" / "x.pptx")
    from pptx import Presentation
    prs = Presentation(str(out))
    titles = _titles(prs)
    assert "Scope and system context" in titles and "Decisions needed" in titles and "Proposed changes and action plan" in titles
    pages = [t for t in titles if re.search(r"\(\d+ of \d+\)$", t)]
    assert len(pages) >= 2 and any(t.startswith("Budget") for t in pages) or any("Budget table card" in t for t in pages)
    assert seen and all(n == total for n, total in seen)                       # `slide N` in a message is the slide's real number
    assert max(total for _, total in seen) > len(titles) - 3
    body = " ".join(_texts(s) for s in prs.slides)
    assert probs == [], probs
    assert "stage 59" in body and "The budget note." in body
    assert "gain row" in body                                                  # the survey card's result.table is in the deck too
    assert any(t.endswith("result table") or "result table" in t for t in titles)


@needs_template
def test_overview_map_with_more_than_five_groups_spreads_over_slides(rb):
    fx_dir, b = rb
    rid = list(b["rows"])
    b["groups"] = [dict(name=f"Group {i}", rows=[rid[i % len(rid)]], outside=False) for i in range(7)]
    out, probs = RP.render_pptx(b, fx_dir / "out" / "x.pptx")
    from pptx import Presentation
    titles = _titles(Presentation(str(out)))
    ov = [t for t in titles if t.startswith("Survey overview")]
    assert ov == ["Survey overview: what was checked, by group (1 of 2)", "Survey overview: what was checked, by group (2 of 2)"]


@needs_template
def test_a_wide_chart_gets_a_result_slide_and_a_verdict_slide_whose_extra_text_fits(rb, monkeypatch):
    fx_dir, b = rb
    monkeypatch.setattr(RP, "_is_wide", lambda p: True)
    c = b["cards"][0]
    c["inputs"] = c["inputs"] * 12 + [{"text": "A very long input line " * 8, "sheet": None}]
    c["corners"] = c["corners"] * 6
    c["commands"] = ["./run python3 model.py --with-a-very-long-command-line " * 3] * 8
    out, probs = RP.render_pptx(b, fx_dir / "out" / "x.pptx")
    from pptx import Presentation
    prs = Presentation(str(out))
    titles = _titles(prs)
    i = next(k for k, t in enumerate(titles) if t.startswith("Gain") and t.endswith(": result"))
    assert "verdict" in titles[i + 1]
    assert probs == [], probs                                                  # the "(and N more...)" line is part of what is fitted
    assert "more in the HTML and the report" in _texts(prs.slides[i + 1])


@needs_template
def test_a_visual_note_beside_a_wide_diagram_is_cut_at_a_sentence(rb, monkeypatch):
    fx_dir, b = rb
    c = b["cards"][0]
    from PIL import Image
    Image.new("RGB", (2000, 700), "white").save(fx_dir / "wide.png")
    c["visual"] = dict(c["visual"], png=fx_dir / "wide.png", board=[], assumed=[], model=[])
    monkeypatch.setattr(RP.VIS, "roles_note", lambda *a, **k: "")
    c["visual_note"] = " ".join(f"Sentence number {i} of a very long note about the diagram." for i in range(30))
    out, probs = RP.render_pptx(b, fx_dir / "out" / "x.pptx")
    from pptx import Presentation
    prs = Presentation(str(out))
    txt = _texts(next(s for s in prs.slides if s.shapes.title is not None and s.shapes.title.text_frame.text.endswith(": what was checked") and "Gain" in (s.shapes.title.text_frame.text if s.shapes.title is not None else "")))
    assert "Sentence number 0 of" in txt and "Sentence number 29" not in txt and "…" not in txt
    assert not [p for p in probs if "overflow" in p and "Diagram notes" in p]
