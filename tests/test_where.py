"""ana-12 step 7: tools/where.py traces a printed number or a slide of analysis/31_power to its data key, the model line that
writes it and the inputs it reads; build/sources.csv is the index of every slide; build_report stops on stale data and names a
missing deck template."""
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
POWER = ROOT / "analysis" / "31_power"
sys.path.insert(0, str(ROOT / "tools"))
import build_report as br  # noqa: E402
import freshness as fr  # noqa: E402
import where  # noqa: E402


@pytest.fixture(scope="module")
def idx():
    return where.Index(POWER)


def test_a_printed_number_finds_the_key_that_holds_it_with_its_model_line_and_inputs(idx):
    loads = json.loads((POWER / "sim" / "loads.json").read_text())
    p12 = loads["budget"]["with_floor"]["max"]["p12_W"]
    hits = idx.find(f"{p12:g}")
    keys = {(f, p) for _, f, p, _ in hits}
    assert ("sim/loads.json", "budget.with_floor.max.p12_W") in keys
    s, f, p, v = next(h for h in hits if h[1] == "sim/loads.json")
    assert v == pytest.approx(p12)
    line = idx.model_line(f, p)
    name, n = line.split(" ")[0].split(":")
    assert name == "loads.py" and "p12_W" in (POWER / name).read_text().splitlines()[int(n) - 1]
    assert "sim/vccint.json" in idx.inputs(f)                       # loads.py reads the FPGA core current
    assert idx.model("sim/thermal.json") == "thermal.py" and idx.model("local_temperature.csv") == "temperature_audit.py"


def test_a_unit_prefix_away_still_matches_and_a_bare_small_number_is_not_looked_up(idx):
    regs = json.loads((POWER / "sim" / "regulators.json").read_text())
    mv = regs["summary"]["U22"]["headroom_worst_mv"]                     # printed in mV, stored in volts
    assert abs(mv) >= 100
    hits = idx.find(f"{mv}", "mV")
    assert any(f == "sim/regulators.json" and s == 1e3 and p.endswith("margin_v") for s, f, p, _ in hits)
    assert hits[0][0] in (1.0, 1e3)                                      # the printed unit's scale ranks ahead of the others
    v = regs["regulators"]["U22"]["vout_v"]["typ"]
    assert any(f == "sim/regulators.json" and s == 1.0 for s, f, _, _ in idx.find(f"{v:.3f}"))
    assert idx.find("70") == [] and idx.find("5") == []                  # fewer than three digits, no decimal point: a name


def test_a_slide_traces_its_numbers(idx):
    slides = where.deck_slides(POWER)
    n = next(i for i, s in enumerate(slides, 1) if "rows" in s or s.get("table"))
    rows = where.trace_slide(idx, slides[n - 1])
    assert all(set(r) >= {"number", "key", "stored", "model_line", "inputs"} for r in rows)
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "where.py"), str(POWER), "--slide", str(n)], capture_output=True, text=True)
    assert r.returncode == 0 and f"slide {n}:" in r.stdout


def test_the_cli_prints_a_trace_and_says_when_nothing_matches():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "where.py"), str(POWER), "12.76"], capture_output=True, text=True)
    assert r.returncode == 0 and "model" in r.stdout and "inputs" in r.stdout and "loads.json" in r.stdout
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "where.py"), str(POWER), "123456.789"], capture_output=True, text=True)
    assert r.returncode == 1 and "no stored number" in r.stdout


def test_sources_csv_lists_every_slide_number_with_a_model_line(tmp_path):
    out = where.build_sources(POWER, tmp_path / "sources.csv")
    with out.open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows and list(rows[0]) == where.SOURCES_COLS
    assert {int(r["slide"]) for r in rows} <= set(range(1, len(where.deck_slides(POWER)) + 1))
    assert all(r["key"] and r["model_line"] for r in rows)


# ---- build_report: stale data and a missing template -------------------------------------------------------------------------
def tree(tmp_path, check="true", repo=None):
    """An analysis folder with its record written as if `repo` (default: tmp_path) were the repository root."""
    a = tmp_path / "an"
    (a / "sim").mkdir(parents=True)
    (a / "model.py").write_text("x = 1\n")
    (a / "sim" / "out.json").write_text("{}")
    (a / "freshness.yaml").write_text(yaml.safe_dump({"data": ["sim/*.json"], "inputs": ["model.py"], "check": check}))
    fr.write_record(a, repo or tmp_path)
    return a


def test_a_failing_model_check_is_stale_and_shows_its_output(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "REPO", tmp_path)
    ok = br.freshness_problems(tree(tmp_path / "ok", check="python3 -c pass", repo=tmp_path))
    assert ok == []
    bad = br.freshness_problems(tree(tmp_path / "bad", check="python3 -c \"import sys; print('thermal.json differs'); sys.exit(1)\"", repo=tmp_path))
    assert len(bad) == 1 and "model check failed" in bad[0] and "thermal.json differs" in bad[0]
    assert br.freshness_problems(tmp_path) == []                                            # no freshness.yaml: nothing to check


def test_the_build_stops_on_stale_data_and_stamps_it_when_allowed(tmp_path):
    a = tree(tmp_path, check="python3 -c \"import sys; sys.exit(1)\"")
    (a / "deck.yaml").write_text("slides: [{layout: summary, title: T}]")
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "build_report.py"), str(a), "--check"], capture_output=True, text=True)
    assert r.returncode == 1 and "stale data" in r.stderr and "--allow-stale" in r.stderr and "rerun the models" in r.stderr


def test_a_missing_deck_template_is_named_with_what_to_do(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "REPO", tmp_path)
    a = tmp_path / "an"
    a.mkdir()
    (a / "deck.yaml").write_text("template: reports/templates/Nope.pptx\nslides: []\n")
    with pytest.raises(SystemExit) as e:
        br.load_template(a)
    msg = str(e.value)
    assert "reports/templates/Nope.pptx" in msg and "not committed" in msg and "--no-template" in msg and "copy the template" in msg
    assert str(tmp_path / "reports" / "templates" / "Nope.pptx") in msg                       # the path to put it at


def test_the_power_analysis_declares_its_data_and_its_check():
    cfg = yaml.safe_load((POWER / "freshness.yaml").read_text())
    assert cfg["check"] == "python3 analysis/31_power/run.py --check"
    for g in cfg["data"] + cfg["inputs"]:
        assert list(POWER.glob(g)), f"{g} names no file"
    assert "sim/thermal.json" in cfg["data"] and "thermal.py" in cfg["inputs"]


# ---------------------------------------------------------------------- the exact index (deckkit's build/sources.csv)
EXACT_HEAD = "slide,title,fact,value,file,key,model,line,inputs\n"
EXACT_ROWS = (
    "2,Purpose,tx_typ,24.4,range.json,cases.typical.tx_dbm,range_model.py,range_model.py:198,range.json\n"
    "7,Again,tx_typ,24.4,range.json,cases.typical.tx_dbm,range_model.py,range_model.py:198,range.json\n"
    "7,Again,i_typ,24.4,loads.json,budget.i_ma,,,\n"
    "7,Again,n_taps,121,decimator.json,filters.taps,decimator.py,,decimator.json\n")


@pytest.fixture
def kit(tmp_path):
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "sources.csv").write_text(EXACT_HEAD + EXACT_ROWS)
    (tmp_path / "deck.yaml").write_text("slides:\n- {title: Purpose}\n- {title: A}\n- {title: B}\n- {title: C}\n- {title: D}\n- {title: E}\n- {title: Again}\n")
    return tmp_path


def cli(adir, *args):
    return subprocess.run([sys.executable, str(ROOT / "tools" / "where.py"), str(adir), *args], capture_output=True, text=True)


def test_exact_index_is_read_by_number_fact_and_slide_and_labelled_exact(kit):
    r = cli(kit, "121")
    assert r.returncode == 0 and r.stdout.count("exact  slide") == 1 and "guess" not in r.stdout
    assert "decimator.json : filters.taps" in r.stdout and "decimator.py --show" in r.stdout
    r = cli(kit, "--fact", "tx_typ")
    assert "slide 2, 7" in r.stdout and "range_model.py:198" in r.stdout and "range_model.py --show" in r.stdout
    r = cli(kit, "--slide", "7")
    assert "3 exact facts" in r.stdout and r.stdout.count("exact  slide") == 3
    assert cli(kit, "--fact", "nope").returncode == 1


def test_a_unit_ranks_the_hits_that_carry_it_first(kit):
    hits = where.exact_find(where.exact_rows(kit), "24.4", "dBm")
    assert [h["fact"] for h in hits] == ["tx_typ", "i_typ"] and hits[0]["unit_ok"] and not hits[1]["unit_ok"]
    out = cli(kit, "24.4 dBm").stdout
    assert "(unit not checked)" in out.split("fact i_typ")[1] and "(unit not checked)" not in out.split("fact i_typ")[0]


def test_no_exact_hit_says_so_and_the_older_format_is_read_as_guesses(kit):
    r = cli(kit, "99999.5")
    assert r.returncode == 1 and "no stored number" in r.stdout
    old = kit / "old"
    (old / "build").mkdir(parents=True)
    (old / "build" / "sources.csv").write_text("slide,title,number,key,stored,scale,model_line,inputs\n1,T,12.76,sim/x.json:a,12.76,1,x.py:1,\n")
    assert where.exact_rows(old) is None                      # the older format (a `number` column) is no exact index
    r = cli(POWER, "123.456")                                 # no fact of the 31 deck: guesses (none here) after no exact hit
    assert r.returncode == 1 and "guess" not in r.stdout.split("where:")[0] and "no fact and no stored number" in r.stdout


def test_the_model_of_a_csv_is_found_without_a_table_of_names(idx):
    assert idx.model("local_temperature.csv") == "temperature_audit.py" and idx.model("sim/thermal.json") == "thermal.py"
    assert "local_temperature.csv" in where.csv_files(POWER)


IF_ADC = ROOT / "analysis" / "34_if_adc"


@pytest.fixture(scope="module")
def if_adc_rows():
    if not (IF_ADC / "build" / "sources.csv").exists():
        subprocess.run([sys.executable, str(ROOT / "tools" / "build_report.py"), str(IF_ADC), "--check"], capture_output=True, timeout=900)
    rows = where.exact_rows(IF_ADC)
    if not rows:
        pytest.skip("analysis/34_if_adc has no build/sources.csv (./run tools/build_report.py analysis/34_if_adc --check)")
    return rows


@pytest.mark.parametrize("unit,fact", [("dBm", "txr_typ"), ("dB", "fl_adc_w"), ("m", "rg_top")])
def test_three_numbers_of_the_if_adc_deck_resolve_to_one_exact_hit_each(if_adc_rows, unit, fact):
    # the number is the fact's current value (build/facts.json), so a rerun that moves it does not break the lookup test
    number = json.loads((IF_ADC / "build" / "facts.json").read_text())[fact]
    hits = where.exact_find(if_adc_rows, number, unit)
    assert [h["fact"] for h in hits] == [fact]
    assert hits[0]["file"].endswith(".json") and hits[0]["slides"]


# ---- the exact index of the 31 deck (analysis/31_power/deck_index.py, written by its figures.py; ana-01 audit review)
@pytest.fixture(scope="module")
def power_rows():
    rows = where.exact_rows(POWER)
    if rows is None:
        subprocess.run([sys.executable, str(ROOT / "tools" / "build_report.py"), str(POWER), "--check"], capture_output=True, timeout=900)
        rows = where.exact_rows(POWER)
    if not rows:
        pytest.skip("analysis/31_power has no exact build/sources.csv (./run tools/build_report.py analysis/31_power --check)")
    return rows


def _key(path):
    """The value at a dotted key of a json file of 31 (a `*` takes the first entry)."""
    file, key = path.split("#")
    x = json.loads((POWER / file).read_text())
    for k in key.split("."):
        x = next(iter(x.values())) if k == "*" else x[k]
    return x


@pytest.mark.parametrize("number,fact,file,key", [
    ("45.5", "rise_typ1", "sim/thermal.json", "board_rise.typ.avg_c"),           # the board rise, typical, still air at 70 C
    ("23", "rows.u18_loop.typ", "sim/survey.json", "rows.u18_loop.typ"),         # U18's phase margin, typical (the survey row)
])
def test_the_board_rise_and_a_buck_phase_margin_of_the_power_deck_resolve_to_one_exact_hit_each(power_rows, number, fact, file, key):
    hits = where.exact_find(power_rows, number)
    assert [(h["fact"], h["file"], h["key"]) for h in hits] == [(fact, file, key)]
    assert f"{_key(f'{file}#{key}'):.{len(number.split('.')[1]) if '.' in number else 0}f}" == number    # the key holds it
    assert hits[0]["model"] and hits[0]["line"].startswith(hits[0]["model"] + ":")
    out = cli(POWER, number).stdout
    assert out.count("exact  slide") == 1 and "guess" not in out


def test_the_hot_plug_peak_of_the_power_deck_resolves_exactly(power_rows):
    """39.2 V is printed by two rows: the jack's peak (`hp_central`, the item slides and the survey row con2) and the
    capacitors' peak, rows.c12.typ = max(peak at C64, peak on the rail) = the same LTspice peak at C64 (survey.py). The item
    slide that headlines it has exactly one hit, hp_central, from the survey's data key."""
    hits = where.exact_find(power_rows, "39.2")
    assert {h["fact"] for h in hits} == {"hp_central", "rows.c12.typ"}
    hp = next(h for h in hits if h["fact"] == "hp_central")
    assert (hp["file"], hp["key"]) == ("sim/survey.json", "rows.con2.typ") and round(_key("sim/survey.json#rows.con2.typ"), 1) == 39.2
    slides = yaml.safe_load((POWER / "deck.yaml").read_text())["slides"]
    item = next(i for i, s in enumerate(slides, 1) if s.get("title") == "The 12 V input has no protection against a hot plug")
    on_item = [h for h in hits if item in h["slides"]]
    assert [h["fact"] for h in on_item] == ["hp_central"]


def test_every_fact_of_the_power_index_is_printed_on_its_slide_and_names_its_source(power_rows):
    slides = where.deck_slides(POWER)
    for r in power_rows:
        nums = {n for t in where.slide_texts(POWER, slides[int(r["slide"]) - 1]) for n, _ in where.numbers_in(t)}
        assert any(where.same_value(n, r["value"]) for n in nums), r
        assert r["file"] and r["key"], r
