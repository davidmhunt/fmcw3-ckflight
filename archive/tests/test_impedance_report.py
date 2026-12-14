"""rf-02 step 5: the 18_impedance report and deck (figures.py, report_data.py, deck_gen.py, writeup_gen.py,
board_images.py). The numbers come from the committed data files; these tests recompute the headline ones
independently from the CSV and JSON, check that every net and segment is listed, that the deck fits (at most 20
slides) and that the report has the "JLC stackup and calculator" section with the points the directive names."""
from __future__ import annotations

import csv
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "analysis" / "18_impedance"
sys.path.insert(0, str(A))
sys.path.insert(0, str(ROOT / "tools"))

import board_images as bi  # noqa: E402
import deck_gen  # noqa: E402
import report_data as rd  # noqa: E402
import writeup_gen  # noqa: E402

# Other analyses have a deck_gen module too (tests/test_par13_deck.py imports analysis/13_parts_final's by
# name): drop this one from the module cache so a later test gets its own, not 18_impedance's.
sys.modules.pop("deck_gen", None)

TEMPLATE = ROOT / "reports" / "templates" / "CPSL@Duke_Template.pptx"


@pytest.fixture(scope="module")
def D():
    return rd.load()


@pytest.fixture(scope="module")
def F(D):
    return rd.facts(D)


@pytest.fixture(scope="module")
def figs(D):
    out = {"board_2rx": "board_2rx.png", "board_1rx": "board_1rx.png"}
    for k in rd.GROUPS:
        out[f"group_{k}"] = f"group_{k}.png"
    for n in D["extract"]["2rx"]["nets"]:
        out[f"net_{rd.slug(n['net'])}"] = f"net_{rd.slug(n['net'])}.png"
    return out


def csv_rows(board):
    return list(csv.DictReader((A / "data" / f"impedance_{board}.csv").open(newline="")))


# ------------------------------------------------------------------------------------------ nets and groups
def test_groups_cover_every_net_of_both_boards_exactly_once(D):
    grouped = sorted(n for g in rd.GROUPS.values() for n in g["nets"])
    assert len(grouped) == len(set(grouped))
    for b in rd.BOARDS:
        assert sorted(n["net"] for n in D["extract"][b]["nets"]) == grouped


def test_the_board_files_are_the_nets_of_the_directive_step_1(D):
    names = " ".join(rd.GROUPS["tx"]["nets"] + rd.GROUPS["lo"]["nets"] + rd.GROUPS["rx1"]["nets"] + rd.GROUPS["rx2"]["nets"])
    for needle in ("/LO", "U10-RFOUT", "U15-Pad1", "U11-RF_IN", "U16-RF_IN", "U26-OUTP", "U27-OUTN", "U28-OUTP", "U29-LOIP"):
        assert needle in names


def test_net_table_has_one_row_per_2rx_net_and_the_1rx_column(D):
    rows = rd.net_table(D)
    assert len(rows) == len(D["extract"]["2rx"]["nets"]) == 35
    col = {r[1]: r[8] for r in rows}
    assert col["/RF2"] == "not fitted"
    assert col["U16-RF_IN"] == "not fitted"
    assert col["/RF1"] == "same"
    # a net whose rows are all not fitted on the 1-RX board is exactly the receive-chain-2 list
    nf = sorted(n for n in (x[1] for x in rows) if col[n] == "not fitted")
    want = sorted(rd.short(n) for n in D["summary"]["boards"]["1rx"]["not_fitted_nets"])
    assert nf == want


def test_every_segment_row_is_listed_in_the_net_sections(D, figs):
    text = writeup_gen.net_sections(D, figs)
    total = 0
    for g in rd.GROUPS.values():
        for net in g["nets"]:
            s = rd.net_summary(D, "2rx", net)
            rows = writeup_gen.seg_rows(s["rows"])
            assert len(rows) == len(s["rows"]) > 0
            total += len(rows)
            assert f"{net} on the 2-RX board" in text
    assert total == len(csv_rows("2rx"))


def test_status_of_a_plain_net_and_of_the_balanced_legs(D):
    assert rd.net_summary(D, "2rx", "/RF1")["n_out"] == 0
    leg = rd.net_summary(D, "2rx", "Net-(U27-OUTN)")
    assert leg["n_out"] >= 1 and leg["target"] == 25.0 and leg["status"].startswith("out")
    neck = rd.net_summary(D, "1rx", "/RF2")
    assert neck["not_fitted"] and neck["status"] == "not fitted"


# ------------------------------------------------------------------------------------------ the flagged table
@pytest.mark.parametrize("board", rd.BOARDS)
def test_flagged_table_accounts_for_every_flagged_piece(D, board):
    rows = rd.flagged_table(D, board)
    want = [r for r in csv_rows(board) if r["flag"] == "True" and r["negligible"] != "True" and r["status"] != "not fitted"]
    assert sum(int(r[7]) for r in rows) == len(want)
    assert abs(sum(float(r[8]) for r in rows) - sum(float(r["length_mm"]) for r in want)) < 0.02 * len(rows)
    # length in wavelengths is the sum of the pieces' own, as the CSV has it
    assert abs(sum(float(r[9]) for r in rows) - sum(float(r["lambda_fraction"]) for r in want)) < 0.0006 * len(rows)


def test_flagged_counts_and_facts_are_the_csv_counts(D, F):
    for b in rd.BOARDS:
        want = [r for r in csv_rows(b) if r["flag"] == "True" and r["negligible"] != "True" and r["status"] != "not fitted"]
        assert int(F[f"out_pieces_{b}"]) == len(want)
        assert int(F[f"out_nets_{b}"]) == len({r["net"] for r in want})
        stubs = [r for r in csv_rows(b) if r["flag"] == "True" and r["negligible"] == "True"]
        assert int(F[f"stubs_{b}"]) == len(stubs)


def test_sma_pads_and_balanced_legs_are_among_the_flagged(D):
    nets = [r[1] for r in rd.flagged_table(D, "2rx")]
    for n in ("U15-Pad1", "U11-RF_IN", "U16-RF_IN", "U26-OUTN", "U27-OUTP", "U28-OUTN", "U29-RF1+"):
        assert n in nets
    # the 25 ohm legs are targeted at 25, the SMA pads at 50
    byn = {r[1]: r for r in rd.flagged_table(D, "2rx")}
    assert byn["U26-OUTN"][5] == "25" and byn["U15-Pad1"][5] == "50"


# ------------------------------------------------------------------------------------------ headline numbers
def test_headline_numbers_are_recomputed_from_the_csv_and_the_sims(D, F):
    plain = [float(r["z_jlc_ohm"]) for r in csv_rows("2rx")
             if r["kind"] == "track" and r["width_mm"] == "0.17" and r["layer"] == "B.Cu" and r["z_jlc_ohm"]]
    assert plain and F["z017"] == f"{plain[0]:.1f}" == "47.1"
    legs = [float(r["z_jlc_ohm"]) for r in csv_rows("2rx") if r["net"] == "Net-(U27-OUTN)" and r["width_mm"] == "0.4"]
    assert abs(sum(legs) / len(legs) - float(F["z040"])) < 0.1
    sim = json.loads((A / "data" / "sim_launch.json").read_text())
    assert F["launch_s11"] == f"{sim['as_built']['summary']['s11_db_at_5p8GHz']:.1f}" == "-25.9"
    via = json.loads((A / "data" / "sim_via.json").read_text())
    assert F["f1_s11"] == f"{via['F1']['summary']['s11_db_at_5p8GHz']:.1f}"
    assert float(F["z015"]) == pytest.approx(50.0, abs=0.1)
    assert float(F["w_ms"]) == pytest.approx(0.1509)
    assert float(F["w_leg"]) == pytest.approx(0.494, abs=0.001)


def test_crosscheck_table_lists_every_jlc_row_with_its_difference(D):
    rows = rd.crosscheck_rows(D)
    assert len(rows) == 8 == len(D["stackups"]["jlc06161h_3313"]["calculator_rows"])
    for r in rows:
        assert abs(float(r[3])) > 0.01  # every row exceeds the limit, and the report says so
        assert float(r[3]) == pytest.approx(float(r[2]) - float(r[1]), abs=2e-4)


def test_formula_table_names_the_references_and_the_agreement(D):
    rows = rd.formula_rows()
    refs = " | ".join(r[0] for r in rows)
    for name in ("KiCad 10.0.5", "Hammerstad 1975", "Wheeler 1977", "Textbook CPW", "Hand value"):
        assert name in refs
    kicad = [r for r in rows if r[0].startswith("KiCad")]
    assert len(kicad) == 5  # the three named cases and two extra
    assert all(float(r[4]) < 1e-5 for r in kicad)
    for r in rows:
        if r[0].startswith(("Hammerstad", "Wheeler")):
            assert float(re.search(r"([\d.]+) %", r[3]).group(1)) < 1.5


def test_the_layer_table_is_the_jlc_capture(D):
    rows = rd.layer_rows(D)
    assert [r[0] for r in rows][:1] == ["L1"] and rows[-1][0] == "L6"
    assert sum(float(r[2]) for r in rows) == pytest.approx(1.5, abs=0.1)  # JLC06161H-3313, finished 1.54 mm +-10 %
    assert any("0.0994" in r[2] and r[3] == "4.1" for r in rows)


# ------------------------------------------------------------------------------------------ fab text, decisions
def test_fab_text_carries_the_stackup_the_widths_and_the_coupon(D, F):
    text = " ".join(f"{a} {b}" for a, b in rd.fab_text(D, F))
    for needle in ("JLC06161H-3313", F["w_target"], F["w_ms"], F["w_leg"], "TDR", "L1", "L6", "25 ohm per leg"):
        assert needle in text
    assert text.isascii()


def test_decisions_are_for_the_user_and_name_no_applied_change(D, F):
    rows = rd.decisions(D, F)
    assert [r[0] for r in rows] == ["1", "2", "3", "4", "5", "6"]
    assert "out of scope" in " ".join(r[3] for r in rows)  # the stackup setting is not changed here


# ------------------------------------------------------------------------------------------ the report text
def test_writeup_has_the_jlc_section_and_resolves_every_placeholder(D, F, figs, tmp_path):
    import build_report as br
    F2 = dict(F)
    F2.update(writeup_gen.blocks(D, F, figs))
    (tmp_path / "facts.json").write_text(json.dumps(F2))
    text = (A / "writeup.md").read_text()
    expanded = br.expand_report(text, tmp_path, {"name": "?"})
    assert "{{" not in expanded
    assert "# 3. JLC stackup and calculator" in text
    sect = text.split("# 3. JLC stackup and calculator")[1].split("\n# 4.")[0]
    for needle in ("How the JLC values were generated", "Inputs", "JLC06161H-3313", "jlcpcb.com/impedance", "Dk source",
                   "layer by layer", "does not show", "cross-check"):
        assert needle.lower() in sect.lower(), needle
    for ph in ("fact:crosscheck_md", "fact:layers_md"):
        assert ph in sect
    assert expanded.isascii()
    for needle in ("Answer first", "Text to give the fab", "Open decisions", "Follow along in KiCad", "How to reproduce"):
        assert needle.lower() in text.lower()


def test_ipc_commands_cover_every_flagged_net(D):
    lines = writeup_gen.ipc_lines(D)
    for b in rd.BOARDS:
        flagged = {r[1] for r in rd.flagged_table(D, b)}
        got = {re.search(r"--nets '(.+)'", ln.split("\t")[1]).group(1) for ln in lines if ln.startswith(b)}
        assert {rd.short(n) for n in got} == flagged


# ------------------------------------------------------------------------------------------ the deck
def test_deck_fits_in_twenty_slides_and_has_the_required_sections(D, F, figs, tmp_path):
    if not TEMPLATE.is_file():
        pytest.skip("reports/templates/CPSL@Duke_Template.pptx is not committed; keep a copy at that path")
    from PIL import Image
    for name in set(figs.values()):
        Image.new("RGB", (1200, 560), "white").save(tmp_path / name)
    slides = deck_gen.build(D, F, figs, tmp_path)
    titles = [s["title"] for s in slides]
    assert any(t.startswith("JLC stackup and calculator") for t in titles)
    assert titles[1] == "Answer first"
    assert any("fab" in t.lower() for t in titles) and any("Open decisions" in t for t in titles)
    assert any("Recommendation" in t for t in titles) and titles[-1] == "How to reproduce"
    import deck_template as dt
    deck = dt.draw_template_deck(TEMPLATE, slides, tmp_path)
    assert deck.problems == []
    assert len(deck.prs.slides) <= 20


def test_committed_deck_yaml_is_what_the_generator_writes(D, F, figs, tmp_path):
    slides = deck_gen.build(D, F, figs, tmp_path)
    out = tmp_path / "deck.yaml"
    deck_gen.write(slides, out)
    committed = yaml.safe_load((A / "deck.yaml").read_text())
    assert yaml.safe_load(out.read_text()) == committed


def test_net_table_slide_numbers_are_the_tables(D, F, figs, tmp_path):
    deck_gen.build(D, F, figs, tmp_path)
    rows = list(csv.reader((tmp_path / "nets_2rx.csv").open()))
    assert len(rows) == 36 and rows[0] == rd.NET_HEAD
    rows = list(csv.reader((tmp_path / "sims.csv").open()))
    assert any("as built" in r[0] and r[1] == F["launch_s11"] for r in rows)


# ------------------------------------------------------------------------------------------ images
def test_segment_classes():
    mk = lambda **k: {"status": "fitted", "kind": "track", "flag": "False", "negligible": "False", **k}  # noqa: E731
    assert bi.seg_class([mk()]) == "ok"
    assert bi.seg_class([mk(flag="True")]) == "out"
    assert bi.seg_class([mk(flag="True", negligible="True")]) == "stub"
    assert bi.seg_class([mk(flag="True", negligible="True"), mk(flag="True")]) == "out"
    assert bi.seg_class([mk(kind="via region")]) == "via"
    assert bi.seg_class([mk(status="not fitted", flag="True")]) == "notfitted"


def test_net_bbox_has_the_minimum_span(D):
    box = bi.nets_bbox(D["extract"]["2rx"], ["Net-(U11-RF_OUT)"], pad=0.5, min_span=9.0)
    assert box[2] - box[0] >= 9.0 - 1e-9 and box[3] - box[1] >= 9.0 - 1e-9


@pytest.mark.skipif(not all(shutil.which(t) for t in ("kicad-cli", "soffice", "gs")),
                    reason="needs kicad-cli, LibreOffice and Ghostscript (run through ./run)")
def test_background_image_is_registered_to_the_board(tmp_path):
    """The rendered F.Cu side maps millimetres to pixels: the SMA signal pad of U15 (4.06 x 1.52 mm, copper) is dark at
    its centre and the F1 drill (0.26 mm hole of the LO via) is light, and the picture's shape is the board's."""
    png, bb = bi.render_side("2rx", "F", tmp_path)
    img = bi.load_bg(png)
    h, w = img.shape
    assert (w / h) == pytest.approx((bb[2] - bb[0]) / (bb[3] - bb[1]), rel=0.01)
    px = lambda x, y: img[int((y - bb[1]) / (bb[3] - bb[1]) * h), int((x - bb[0]) / (bb[2] - bb[0]) * w)]  # noqa: E731
    cx, cy = json.loads((A / "data" / "impedance_summary.json").read_text())["checks"]["sma_launch"]["geometry"]["centre_board_mm"]
    assert px(cx - 1.0, cy) < 0.7  # copper (dark grey) on the pad
    assert px(165.425, 94.25) > 0.9  # the drilled hole of F1 is white
