"""rf-01 step 5: the report and deck of analysis/33_rf_chain against the level model.

The facts, tables and deck are written by analysis/33_rf_chain/figures.py from the level model (rfdata.Data).
These tests read the committed model files (level_plan.json, levels.csv, passives.csv) by a different route and
compare every headline number with the facts, the deck and the tables; check the status of the LO-drive and
RX-compression checks, the ranking of the findings, that every recommendation is tied to a finding and labelled,
that the report text resolves, that the deck has at most 20 slides as drawn on the template, and that the build
follows a changed target set. Needs kicad-cli and Ghostscript for the sheet crops (run through ./run).
"""
import csv
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "analysis" / "33_rf_chain"
TEMPLATE = ROOT / "reports" / "templates" / "CPSL@Duke_Template.pptx"
sys.path.insert(0, str(DIR))
sys.path.insert(0, str(ROOT / "tools"))

if not shutil.which("kicad-cli") or not shutil.which("gs"):
    pytest.skip("kicad-cli and Ghostscript are needed for the sheet crops (run through ./run)", allow_module_level=True)

import build_report  # noqa: E402
import targets as tgt  # noqa: E402


def _load_figures():
    spec = importlib.util.spec_from_file_location("rf17_figures", DIR / "figures.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def built():
    fig = _load_figures()
    return fig, fig.build("default")


@pytest.fixture(scope="module")
def plan():
    return json.loads((DIR / "level_plan.json").read_text())


def f2(x):
    return f"{x:.2f}"


# ---------------------------------------------------------------- headline numbers against the committed model
def test_headline_facts_match_the_committed_model(built, plan):
    F = built[1]["facts"]
    b2, b1 = plan["boards"]["2rx"], plan["boards"]["1rx"]
    rx2, rx1 = b2["rx"]["rx_p1"], b1["rx"]["rx"]
    assert F["target_set"] == plan["target_set"] == "default"
    assert F["tx_typ"] == f2(b2["tx"]["typ_sma_dbm"]) == "24.43"
    assert F["tx_short"] == f2(b2["tx"]["shortfall_db"])
    assert F["tx_low"] == f2(b2["tx"]["low_sma_dbm"]) and F["tx_high"] == f2(b2["tx"]["high_sma_dbm"])
    assert F["pa_m_high"] == f2(b2["tx"]["pa_margin_p1db_db"]["high"])
    for k in ("typ", "low", "high"):
        assert F[f"lo_{k}"] == f2(b2["lo"]["on"][k]["p_mixer_pins_dbm"])
        assert F[f"lo_{k}_1"] == f2(b1["lo"]["on"][k]["p_mixer_pins_dbm"])
    assert F["lo_off"] == f2(b2["lo"]["off"]["p_mixer_pins_dbm"])
    assert F["pll_typ"] == f2(b2["pll"]["corners"]["typ"]["rfin_dbm"])
    assert F["pll_low"] == f2(b2["pll"]["corners"]["low"]["rfin_dbm"])
    assert F["leak_margin"] == f2(rx2["leakage"]["worst"]["margin_db"]) == "2.20"   # 2.17 at the 25 dBm-era 24.43 dBm; 24.4 dBm since 2026-12-08
    assert F["leak_margin_1"] == f2(rx1["leakage"]["worst"]["margin_db"])
    assert F["adc_strong_margin"] == f2(rx2["strong"]["adc_margin_db"])
    assert F["adc_strong_margin_1"] == f2(rx1["strong"]["adc_margin_db"])
    assert F["nf_mix_in"] == f2(rx2["nf"]["to_mixer_input_db"])
    assert F["nf_ideal"] == f2(rx2["nf"]["with_if_amp_and_adc_db"])
    assert F["nf_built_1"] == f2(rx1["nf"]["as_built_with_folding_db"])
    assert F["range_as_built"] == f"{rx2['sensitivity']['as_built']['max_range_m']:.0f}"
    assert F["range_ideal_filter_1"] == f"{rx1['sensitivity']['ideal_filter']['max_range_m']:.0f}"
    assert F["pfd_mhz"] == "40" and F["pfd_limit"] == "32" and F["pfd_over"] == "8"
    assert F["pfd_new"] == "20" and F["pfd_n_new"] == "290"
    assert F["beat_target"] == f"{b2['beat']['target_max_range']['beat_hz'] / 1e6:.2f}" == "3.00"
    assert F["r_nyq"] == f"{b2['beat']['range_at_output_nyquist_m']:.1f}"


def test_hand_worked_report_numbers(built):
    """Numbers worked by hand from the stage values, not through the model."""
    F = built[1]["facts"]
    # TX at the SMA: VCO +2.0 dBm, splitter arm -6.05, pad -2.92, C300 -0.1, PA +32.0, coupler -0.5
    assert F["tx_typ"] == f2(2.0 - 6.05 - 2.92 - 0.1 + 32.0 - 0.5)
    # PFD: 40 MHz reference, R counter 1, 8 MHz over the 32 MHz limit; R = 2 gives 20 MHz and N 5800 / 20
    assert float(F["pfd_over"]) == 40 - 32 and float(F["pfd_new"]) == 40 / 2
    assert int(F["pfd_n_now"]) == 5800 // 40 and int(F["pfd_n_new"]) == 5800 // 20
    # leakage at the antenna port: 24.4 dBm (the target set) - 40 dB isolation; the U9 1 dB point is OP1dB 9.3 - gain 10.8 + 1
    assert F["leak_ant"] == f2(24.4 - 40)
    in_u9 = 24.4 - 40 + 13.0 - 0.1                         # after the LNA (+13.0 dB) and the C46 DC block
    assert F["leak_margin"] == f2((9.3 - 10.8 + 1) - in_u9)


def test_every_level_row_of_the_report_is_in_levels_csv(built):
    """levels_txlo.csv and levels_rx.csv rows carry the in, gain and out numbers of levels.csv."""
    rows = list(csv.DictReader((DIR / "levels.csv").open()))
    key = {(r["board"], r["scenario"], r["stage_id"]): r for r in rows}
    fig = built[0]
    for sid in fig.TXS:
        r = key[("2rx", "tx_typ", sid)]
        line = next(x for x in csv.reader((fig.BUILD / "levels_txlo.csv").open()) if x[1] == fig.NAME[sid] and x[2] == r["refdes"])
        assert line[3] == f"{float(r['p_in_dbm']):.2f}" and line[4] == f"{float(r['gain_db']):.2f}" and line[5] == f"{float(r['p_out_dbm']):.2f}"
    for sid in fig.RXS:
        r = key[("2rx", "rx_p1_leakage", sid)]
        line = next(x for x in csv.reader((fig.BUILD / "levels_rx.csv").open()) if x[0] == fig.NAME[sid] and x[1] == r["refdes"])
        assert line[4] == f"{float(r['p_in_dbm']):.2f}" and line[3] == f"{float(r['cum_nf_db']):.2f}"


# ---------------------------------------------------------------- explicit pass, marginal or fail
def test_lo_drive_and_rx_compression_have_an_explicit_status(built, plan):
    rows = {r[0]: r for r in csv.reader((built[0].BUILD / "checks.csv").open())}
    lo_on, lo_off = rows["LO drive at the ADL5802, PA on"], rows["LO drive at the ADL5802, PA off"]
    comp = rows["RX compression, TX leakage"]
    allowed = {"pass", "marginal", "fail"}
    assert lo_on[3] in allowed and lo_off[3] in allowed and comp[3] in allowed
    b2 = plan["boards"]["2rx"]
    assert lo_on[3] == b2["lo"]["status"] == "fail"       # worst case incl. the splitter bound (ana-03 step 2); the datasheet-spread high corner alone is marginal
    assert lo_off[3] == b2["lo"]["off"]["status"] == "fail"
    assert comp[3] == b2["rx"]["rx_p1"]["compression"]["status"] == "marginal"
    # the rule: fail below 0 dB, marginal below 3 dB, else pass, on the typical and worst numbers
    assert b2["lo"]["on"]["typ"]["status"] == "pass" and b2["lo"]["on"]["high"]["status"] == "marginal"
    assert 0 <= b2["rx"]["rx_p1"]["leakage"]["worst"]["margin_db"] < 3


def test_every_check_has_a_status_word(built):
    for r in csv.reader((built[0].BUILD / "checks.csv").open()):
        if r[0] != "Check":
            assert r[3] in {"pass", "marginal", "fail", "info"}, r


# ---------------------------------------------------------------- findings and decisions
def test_findings_ranked_by_risk_with_sources(built):
    fs = built[1]["findings"]
    order = {"high": 0, "medium": 1, "low": 2}
    assert [order[f["risk"]] for f in fs] == sorted(order[f["risk"]] for f in fs)
    assert [f["rank"] for f in fs] == list(range(1, len(fs) + 1))
    assert {f["id"] for f in fs} >= {"pfd", "lo_off", "compress", "range", "tx_power", "sens", "adc_fs", "drive", "passives", "labels"}
    for f in fs:
        assert f["what"].strip() and f["where"].strip() and f["source"].strip() and f["short"].strip()
        assert f["boards"] in ("2-RX", "1-RX", "Both")
        # findings are kept apart from recommendations
        assert "recommend" not in f["what"].lower() and "should" not in f["what"].lower().split()
    by = {f["id"]: f for f in fs}
    assert by["pfd"]["risk"] == by["lo_off"]["risk"] == "high"
    assert by["labels"]["risk"] == "low"


def test_every_finding_source_names_a_file_or_a_datasheet_page(built):
    manifest = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())
    ids = {e["id"] for e in manifest["entries"]}
    for f in built[1]["findings"]:
        cited = [w for w in f["source"].replace(";", " ").replace(",", " ").split() if w.startswith(("adi-", "ti-", "qorvo-", "skyworks", "tdk-"))]
        for c in cited:
            assert c in ids or any(i.startswith(c) for i in ids), f"{f['id']}: {c} is not a par-02 manifest id"
        assert cited or "level_plan.json" in f["source"] or "stages.csv" in f["source"] or "passives" in f["source"], f["id"]


def test_decisions_are_recommendations_tied_to_findings(built):
    fs, ds, F = built[1]["findings"], built[1]["decisions"], built[1]["facts"]
    ids = {f["id"] for f in fs}
    assert len(ds) == int(F["n_decisions"]) >= 7
    for x in ds:
        assert x["finding"] in ids and x["options"].strip() and x["rec"].strip() and x["closes"].strip()
    assert F["decisions_md"].count("Recommendation (labelled; the choice is yours)") == len(ds)
    # the user's decisions are not made by the report: no decision text says it was applied
    assert "applied" not in F["decisions_md"].lower()


# ---------------------------------------------------------------- report text and deck
def test_report_text_resolves(built):
    ts = tgt.load("default")
    assert build_report.check_report(DIR, ts) == []
    text = build_report.expand_report((DIR / "writeup.md").read_text(), DIR / "build", ts)
    assert "{{" not in text
    assert "Target set used" in text and "default" in text
    for must in ("Findings ranked by risk", "Open decisions and recommendations", "LO-drive check", "RX compression check"):
        assert must in text


def test_report_shows_the_sheets_with_refdes(built):
    text = (DIR / "writeup.md").read_text()
    crops = built[1]["crops"]
    assert len(crops) == 6
    for name in crops:
        assert f"build/{name}" in text
        assert (DIR / "build" / name).stat().st_size > 5000
    for ref in ("U10", "U14", "Z1", "U3", "U9", "U11", "U29", "U26", "U45", "U1"):
        assert ref in text
    assert crops["sch_mixer_1rx.png"]["sheet"].startswith("kicad-1rx/")
    assert crops["sch_tx_pa.png"]["sheet"].startswith("kicad/")


def test_deck_has_at_most_20_slides_as_drawn_and_fits(built):
    deck = yaml.safe_load((DIR / "deck.yaml").read_text())
    slides = deck["slides"]
    ts = tgt.load("default")
    with_t = build_report.with_targets_slide(slides, DIR / "build", ts, True, template=True)
    assert len(with_t) <= 20
    titles = [s["title"] for s in with_t]
    assert any("How to reproduce" in t for t in titles)
    assert any(t.startswith("Design targets") for t in titles)          # the target set is printed
    assert titles[0].startswith("RF level plan")
    if not TEMPLATE.is_file():
        pytest.skip("reports/templates/CPSL@Duke_Template.pptx is not committed; keep a copy there")
    d = build_report.dt.draw_template_deck(TEMPLATE, with_t, DIR / "build")
    assert d.problems == []
    assert len(d.prs.slides) <= 20, f"{len(d.prs.slides)} slides as drawn (a long table is split over slides)"


def test_deck_is_current(built):
    fig, r = built
    head = "# Written by figures.py from the level model and findings.py; edit those, not this file.\n"
    want = head + yaml.safe_dump({"template": fig.TEMPLATE, "slides": r["slides"]}, sort_keys=False, allow_unicode=True, width=10_000)
    assert (DIR / "deck.yaml").read_text() == want


def test_deck_numbers_are_the_models(built, plan):
    deck = yaml.safe_load((DIR / "deck.yaml").read_text())
    text = json.dumps(deck["slides"])
    b2 = plan["boards"]["2rx"]
    for want in (f2(b2["tx"]["typ_sma_dbm"]), f2(b2["lo"]["on"]["typ"]["p_mixer_pins_dbm"]), f2(b2["lo"]["off"]["p_mixer_pins_dbm"]),
                 f2(b2["rx"]["rx_p1"]["leakage"]["worst"]["margin_db"]), "40 MHz", "32 MHz"):
        assert want in text, want
    slide_titles = [s["title"] for s in deck["slides"]]
    for need in ("Result at a glance", "Block diagram", "Level table", "Margins", "Findings ranked by risk", "Open decisions"):
        assert any(need in t for t in slide_titles), need


# ---------------------------------------------------------------- the target set drives the numbers
def test_build_follows_a_changed_target_set(tmp_path, monkeypatch, built):
    base = yaml.safe_load((ROOT / "analysis" / "targets" / "default.yaml").read_text())
    alt = json.loads(json.dumps(base))
    alt["name"] = "rfcheck"
    alt["performance"]["tx_rx_isolation_db"]["value"] = 50
    alt["design"]["tx_power_dbm"]["value"] = 20
    (tmp_path / "rfcheck.yaml").write_text(yaml.safe_dump(alt))
    monkeypatch.setattr(tgt, "TARGETS_DIR", tmp_path)
    fig = built[0]
    out = DIR / "build" / "rfcheck"
    try:
        d = fig.rfdata.Data("rfcheck")
        fs, ds = fig.prepare(d)
        F = fig.facts(d, fs, ds, built[1]["crops"])
        assert F["target_set"] == "rfcheck" and F["iso"] == "50" and F["tx_target"] == "20"
        # leakage at the antenna: the PA does not reach 25 dBm, so min(20, 24.43) = 20 dBm less 50 dB isolation
        assert F["leak_ant"] == f2(20 - 50)
        assert F["leak_margin"] != built[1]["facts"]["leak_margin"]
        assert float(F["leak_margin"]) > 3                              # 20 dB less leakage: the gain block passes
        assert F["leak_status"] == "pass"
        assert (out / "levels.csv").is_file() and (out / "level_plan.json").is_file()
        # a finding whose check passes under this set drops to low risk
        assert {f["id"]: f["risk"] for f in fs}["compress"] == "low"
        # the checks table follows too
        rows = {r[0]: r for r in fig.checks_rows(d)}
        assert rows["RX compression, TX leakage"][3] == "pass"
    finally:
        shutil.rmtree(out, ignore_errors=True)


def test_default_set_files_unchanged_by_the_build(built):
    """Building the default set writes no levels.csv or level_plan.json (they are committed and tested)."""
    assert not (DIR / "build" / "default").exists()
