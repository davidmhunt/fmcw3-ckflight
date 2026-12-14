"""ana-10 step 2: the Methods section of the power deck (analysis/31_power/methods.py): six groups, one per evaluation,
each with the parts picture, the model, the results and the commands that rerun it; the commands name files and tests that
exist; the hot-plug waveforms are the committed netlists integrated again and agree with the model; the tag of the steps,
figure and table layouts is drawn."""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "31_power"
SIM = HERE / "sim"
TEMPLATE = ROOT / "reports" / "templates" / "CPSL@Duke_Template.pptx"
GROUPS = [("Method 1: Rail loads", "Rail loads"), ("Method 2: Bucks", "Bucks"), ("Method 3: Regulators", "Regulators"),
          ("Method 4: Thermal model", "Thermal model"), ("Method 5: Temperature audit", "Temperature audit"),
          ("Method 6: Hot plug", "Hot plug"), ("Method 7: Rail voltage", "Rail voltage")]
HOT, VOLT = "Method 6: Hot plug", "Method 7: Rail voltage"
WHAT_ROWS = ["Question", "Method", "Parts included", "Inputs", "Conditions", "Limits of the model"]


@pytest.fixture(scope="module")
def deck():
    r = subprocess.run([sys.executable, str(HERE / "figures.py")], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    return yaml.safe_load((HERE / "deck.yaml").read_text())


def _section(deck):
    titles = [s.get("title") for s in deck["slides"]]
    a, b = titles.index("Methods"), titles.index("Results and decisions")
    return deck["slides"][a + 1:b], a, b, titles


def _groups(deck):
    out = {}
    for s in _section(deck)[0]:
        out.setdefault(s["tag"], []).append(s)
    return out


def test_methods_come_before_the_results_and_the_backup(deck):
    _, a, b, titles = _section(deck)
    risks = next(i for i, t in enumerate(titles) if str(t).startswith("Risks and actions"))
    assert a < b < risks < titles.index("Backup")


def test_seven_groups_in_the_order_of_the_directive(deck):
    g = _groups(deck)
    assert list(g) == [t for t, _ in GROUPS]
    for tag, name in GROUPS:
        assert all(s["title"].startswith(name) for s in g[tag]), tag


@pytest.mark.parametrize("tag,name", GROUPS)
def test_a_group_has_what_was_done_the_model_the_results_and_how_to_run_it(deck, tag, name):
    sls = _groups(deck)[tag]
    first, last = sls[0], sls[-1]
    assert first["layout"] == "summary" and first.get("figure"), "what was done, with the picture of the parts"
    assert [r[0] for r in first["rows"]] == WHAT_ROWS
    assert last["layout"] == "steps" and len(last["steps"]) >= 2, "how to run it"
    middle = sls[1:-1]
    assert len(middle) >= 2, "the model and the results"
    assert all(s["layout"] in ("figure", "table") for s in middle)
    assert any(s["layout"] == "figure" for s in middle)
    assert any("results" in s["title"].lower() or "against" in s["title"].lower() or "peak" in s["title"].lower()
               or "dissipat" in s["title"].lower() or "outside" in s["title"].lower() or "waveform" in s["title"].lower()
               or "film coefficient" in s["title"].lower() for s in middle)


def test_every_figure_of_the_section_was_drawn(deck):
    for s in _section(deck)[0]:
        if s.get("figure"):
            assert (HERE / "build" / s["figure"]).stat().st_size > 5000, s["figure"]
        if s.get("table"):
            assert (HERE / "build" / s["table"]).is_file(), s["table"]


def _commands(deck):
    for s in _section(deck)[0]:
        if s["layout"] == "steps":
            for st in s["steps"]:
                yield s["tag"], st["cmd"]


def test_the_commands_name_files_and_tests_that_exist(deck):
    n = 0
    for tag, cmd in _commands(deck):
        for path in re.findall(r"(?:analysis|tests|tools)/[\w./-]+\.(?:py|asc|json|csv)", cmd):
            assert (ROOT / path).is_file(), f"{tag}: {path} in {cmd!r}"
            n += 1
        m = re.search(r"pytest (\S+)(.*)", cmd)
        if m:
            files = re.findall(r"tests/\S+\.py", cmd)
            names = [ln for f in files for ln in (ROOT / f).read_text().splitlines() if ln.startswith("def test_")]
            k = re.search(r'-k "([^"]+)"', cmd)
            for term in (k.group(1).split(" or ") if k else []):
                assert any(term.strip().lower() in nm.lower() for nm in names), f"{tag}: -k term {term!r} selects no test"
    assert n >= 12


def test_each_group_runs_its_own_model_and_the_hot_plug_group_opens_ltspice(deck):
    own = {"Method 1: Rail loads": "loads.py", "Method 2: Bucks": "bucks.py", "Method 3: Regulators": "regulators.py",
           "Method 4: Thermal model": "thermal.py", "Method 5: Temperature audit": "temperature_audit.py",
           HOT: "input12v.py", VOLT: "rail_voltage.py"}
    for tag, script in own.items():
        assert any(script in cmd for t, cmd in _commands(deck) if t == tag), tag
    assert any("--sim-gui ltspice" in c and c.endswith("hotplug_input.asc") for t, c in _commands(deck) if t == HOT)
    # the LTspice launcher the command goes through exists
    assert (ROOT / "tools" / "sim_gui_ltspice.sh").is_file()


def _methods():
    spec = importlib.util.spec_from_file_location("power_methods", HERE / "methods.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("key", ["jack", "input"])
def test_waveform_of_the_committed_netlist_peaks_where_the_model_does(key):
    """The waveform drawn is the committed .cir integrated (semi-implicit Euler on the voltage and current); its first peak is
    the RK4 peak of input12v.py within 3 %, and it passes the capacitors' 25 V and the jack's 24 V."""
    m = _methods()
    t, v, i = m.waveform(SIM / f"hotplug_{key}.cir")
    want = json.loads((SIM / "input12v.json").read_text())["hot_plug"]["nodes"][key]["central"]["v_peak"]
    assert max(v) == pytest.approx(want, rel=0.03)
    assert max(v) > 25.0 > 24.0
    # the circuit equation at the peak of the current: the inductor voltage is zero where i peaks, so v = Vin - R i there
    k = i.index(max(i))
    vin = 12.6
    assert v[k] == pytest.approx(vin - 0.1 * i[k], abs=0.05 * vin)


def test_the_circuit_diagrams_name_the_refdes_each_model_part_stands_for(deck):
    """Both circuit slides draw the committed netlist; the picture files exist and the pictures module labels the parts."""
    sls = [s for s in _groups(deck)[HOT] if str(s.get("figure", "")).startswith("m_circuit_")]
    assert [s["figure"] for s in sls] == ["m_circuit_jack.png", "m_circuit_input.png"]
    text = (HERE / "methods.py").read_text()
    assert '"V1": "adapter behind CON2"' in text and '"Lcable": "lead of CON2"' in text and '"Rcable": "contact of CON2"' in text


def test_the_board_rise_of_the_thermal_block_diagram_by_hand():
    """The board rise P / (2 h A) of each case, with the film coefficient of that case computed here from the physics (open
    still air at the board's own rise: plate correlations plus radiation, the worse orientation, tests/test_power.py
    _still_air_hand), not the worst case's h for both: the typical board dissipates less, rises less and has the lower h."""
    sys.path.insert(0, str(ROOT / "tests"))
    from test_power import _still_air_hand
    th = json.loads((SIM / "thermal.json").read_text())
    inp = th["inputs"]
    area = inp["board_area_mm2"] * 1e-6
    bb = sorted(x * 1e-3 for x in inp["board_bbox_mm"])
    hs = {}
    for case in ("typ", "worst"):
        total = th["cases"][case]["board_total_w"]
        h, rise_iter = min(_still_air_hand(total, inp["ambient_c"]["required"], area, bb, o) for o in ("horizontal", "vertical"))
        hs[case] = h
        rise = total / (2 * h * area)
        assert rise == pytest.approx(rise_iter, rel=1e-3)
        assert rise == pytest.approx(th["cases"][case]["board_avg_rise_c"], abs=0.02 * rise + 0.1), case
    assert hs["typ"] < hs["worst"]                       # 15.9 against 17.75 W/m^2 K at 70 C


@pytest.mark.skipif(not TEMPLATE.is_file(), reason="deck template not present")
def test_steps_figure_and_table_layouts_draw_the_tag(tmp_path):
    sys.path.insert(0, str(ROOT / "tools"))
    import deck_template as dt
    from PIL import Image
    Image.new("RGB", (400, 200), "white").save(tmp_path / "f.png")
    (tmp_path / "t.csv").write_text("A,B\n1,2\n")
    slides = [{"layout": "steps", "title": "s", "tag": "Method 7", "steps": [{"n": 1, "head": "h", "cmd": "c", "why": "w"}]},
              {"layout": "figure", "title": "f", "tag": "Method 7", "figure": "f.png"},
              {"layout": "table", "title": "t", "tag": "Method 7", "table": "t.csv"},
              {"layout": "table", "title": "u", "table": "t.csv"}]
    deck = dt.draw_template_deck(TEMPLATE, slides, tmp_path)
    assert deck.problems == []
    tagged = [any(sh.has_text_frame and sh.text_frame.text == "Method 7" for sh in sl.shapes) for sl in deck.prs.slides]
    assert tagged == [True, True, True, False]
