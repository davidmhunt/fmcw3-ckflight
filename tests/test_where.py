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
def tree(tmp_path, check="true", data_age=0, tol_ok=True):
    a = tmp_path / "an"
    (a / "sim").mkdir(parents=True)
    (a / "model.py").write_text("x = 1\n")
    (a / "sim" / "out.json").write_text("{}")
    (a / "freshness.yaml").write_text(yaml.safe_dump({"data": ["sim/*.json"], "inputs": ["model.py"], "check": check}))
    now = time.time()
    os.utime(a / "model.py", (now, now))
    os.utime(a / "sim" / "out.json", (now - data_age, now - data_age))
    return a


def test_data_older_than_its_inputs_is_stale_and_names_the_files(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "REPO", tmp_path)
    a = tree(tmp_path, data_age=br.MTIME_TOLERANCE_S + 60)
    probs = br.freshness_problems(a, run_check=False)
    assert len(probs) == 1 and "sim/out.json is older than its input" in probs[0] and "model.py" in probs[0]
    assert br.freshness_problems(tree(tmp_path / "b", data_age=5), run_check=False) == []     # inside the tolerance of a fresh clone


def test_a_failing_model_check_is_stale_and_shows_its_output(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "REPO", tmp_path)
    ok = br.freshness_problems(tree(tmp_path / "ok", check="python3 -c pass"))
    assert ok == []
    bad = br.freshness_problems(tree(tmp_path / "bad", check="python3 -c \"import sys; print('thermal.json differs'); sys.exit(1)\""))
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
