"""ana-03 step 7: the report and deck of analysis/33_rf_chain against the models' data.

figures.py (with methods.py) reads the committed results through rfdata.py and writes build/facts.json, build/uncertainty.json,
the charts and tables in build/ and deck.yaml. These tests run it once, then check by a different route: every fact of
writeup.md is defined; the headline facts against the data files (and against a second model where one exists); the deck
carries its figures and tables; no level is quoted more finely than its uncertainty; the parts the deck names are on the
schematic; freshness.yaml names the data the report reads and its check (run.py --check) passes. The design-review standard is
tests/test_deck_standard.py; the physics of each model is tests/test_rf_chain.py and tests/test_level_plan.py.
Needs kicad-cli and Ghostscript for the schematic crops (run through ./run).
"""
import csv
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "analysis" / "33_rf_chain"
BUILD = DIR / "build"

if not shutil.which("kicad-cli") or not shutil.which("gs"):
    pytest.skip("kicad-cli and Ghostscript are needed for the schematic crops (run through ./run)", allow_module_level=True)


def J(name):
    return json.loads((DIR / name).read_text())


@pytest.fixture(scope="module")
def built():
    r = subprocess.run([sys.executable, str(DIR / "figures.py")], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-2500:]
    facts = json.loads((BUILD / "facts.json").read_text())
    deck = yaml.safe_load((DIR / "deck.yaml").read_text())
    return facts, deck


def f(facts, key):
    return float(facts[key])


def levels(scenario):
    return {r["stage_id"]: r for r in csv.DictReader((DIR / "levels.csv").open()) if r["board"] == "2rx" and r["scenario"] == scenario}


def stages():
    return {r["stage_id"]: r for r in csv.DictReader((DIR / "stages.csv").open()) if "2rx" in r["boards"].split(",")}


# ----------------------------------------------------------------------------------- the report text resolves
def test_every_fact_and_table_of_the_writeup_is_defined(built):
    facts, _ = built
    text = (DIR / "writeup.md").read_text()
    used = set(re.findall(r"\{\{fact:(\w+)\}\}", text))
    assert used, "writeup.md quotes no fact"
    assert not used - set(facts), f"facts used in writeup.md but not defined: {sorted(used - set(facts))}"
    for t in re.findall(r"\{\{table:([\w.]+)\}\}", text):
        assert (BUILD / t).exists(), t
    for img in re.findall(r"\]\((build/[\w.]+)\)", text):
        assert (DIR / img).exists(), img


def test_report_shows_the_sheets_of_the_simulated_circuits_with_their_refdes(built):
    """The Simulated-circuits rule: the writeup shows the KiCad sheets the LTspice passives bench (sim/passives.asc and .net) comes
    from, with the refdes each bench part stands for, and every refdes it names is on the schematic through the benches' own list."""
    text = (DIR / "writeup.md").read_text()
    imgs = re.findall(r"\]\(build/(m_sch_p\d\.png)\)", text)
    assert imgs == ["m_sch_p1.png", "m_sch_p2.png", "m_sch_p3.png"]
    for name in imgs:
        assert (BUILD / name).stat().st_size > 5000
    for bench in ("dc18", "dc10", "sh05", "chk99", "split", "pad3", "pad6"):
        assert f"`{bench}`" in text, bench
    for ref in ("C42", "C46", "C300", "C11", "C109", "C112", "C48", "L1", "R9", "R11", "R12", "U12", "U3"):
        assert re.search(rf"\b{ref}\b", text), ref
    assert (DIR / "sim" / "passives.asc").is_file() and (DIR / "sim" / "passives.net").is_file()
    sheets = {"m_sch_p1.png": "tx", "m_sch_p2.png": "rx1", "m_sch_p3.png": "mixer"}
    meth = (DIR / "methods.py").read_text()
    for key, sheet in zip(("p1", "p2", "p3"), sheets.values()):
        assert f'"{key}": ("{sheet}"' in meth, key


def test_every_fact_has_a_recorded_source(built):
    facts, _ = built
    rows = {r["fact"] for r in csv.DictReader((BUILD / "facts_sources.csv").open())}
    missing = sorted(k for k in facts if k not in rows and k != "n_slides")     # the slide count is the deck's own
    assert not missing, f"facts without a source row: {missing}"


# ----------------------------------------------------------------------------------- headline facts by a second route
def test_tx_power_agrees_between_the_tx_model_and_the_level_model(built):
    """tx.json is the TX analysis of record; the level model's cascade (levels.csv) reaches the same typical power within the
    TX uncertainty, and the margin is the power minus the requirement."""
    facts, _ = built
    tx = J("tx.json")
    assert f(facts, "tx_typ") == pytest.approx(tx["judged"]["typ"]["sma_dbm"], abs=0.05)
    assert f(facts, "tx_typ") == pytest.approx(float(levels("tx_typ")["tx_out"]["p_out_dbm"]), abs=tx["uncertainty"]["rss_db"])
    assert f(facts, "tx_margin_typ") == pytest.approx(f(facts, "tx_typ") - f(facts, "tx_req"), abs=0.11)
    assert f(facts, "tx_temp_low") < f(facts, "tx_tol_low") < f(facts, "tx_min25") < f(facts, "tx_typ")   # hotter and lower is worse
    # hot with a matched splitter, and the worst case with every extreme at once (the splitter bound of R5 on top of the hot minima)
    assert f(facts, "tx_margin_hot") == pytest.approx(f(facts, "tx_req") - f(facts, "tx_temp_low"), abs=0.11)
    assert f(facts, "tx_worst") < f(facts, "tx_worst_amb") < f(facts, "tx_temp_low")
    assert f(facts, "tx_margin_worst") == pytest.approx(f(facts, "tx_req") - f(facts, "tx_worst"), abs=0.11)


def test_lo_drive_by_hand_from_the_pa_output_and_the_coupler(built):
    """LO at the mixer = PA output - the field-solved drop from the PA output to the LO pad (coupler.json) + the gains of the LO
    pad, the balun and the DC block (stages.csv)."""
    facts, _ = built
    st = stages()
    pa_out = float(levels("lo_pa_on_typ")["pa"]["p_out_dbm"])
    drop = J("coupler.json")["lo_drop_from_pa_output_db"]["5.80"]
    lo = pa_out - drop + sum(float(st[k]["gain_db"]) for k in ("pad_lo", "balun_lo", "dcblock_lo"))
    assert f(facts, "lo_typ") == pytest.approx(lo, abs=0.15)
    assert f(facts, "lo_low_margin") == pytest.approx(f(facts, "lo_low") - f(facts, "lo_min"), abs=0.11)


def test_isolation_needed_follows_from_the_margin_at_the_placeholder(built):
    """Every dB of isolation is a dB of margin: the isolation for a 3 dB margin = placeholder - margin at the placeholder + 3."""
    facts, _ = built
    for iso, m in (("iso_typ", "u9_m_typ"), ("iso_worst", "u9_m_worst")):
        assert f(facts, iso) == pytest.approx(f(facts, "iso_placeholder") - f(facts, m) + 3.0, abs=0.15)
    assert f(facts, "iso_worst") > f(facts, "iso_placeholder") > 0       # the placeholder is short at the worst case


def test_splitter_and_receive_facts_match_their_files(built):
    facts, _ = built
    sp, rx = J("splitter.json"), J("rx_path.json")
    assert f(facts, "split_tx_lo") == pytest.approx(sp["tx"]["min_db"], abs=0.05)
    assert f(facts, "split_tx_hi") == pytest.approx(sp["tx"]["max_db"], abs=0.05)
    assert f(facts, "split_tx_lo") < f(facts, "split_typ") < f(facts, "split_tx_hi")
    typ = rx["paths"]["rx_p1"]["typ"]
    assert f(facts, "rx_gain_typ") == pytest.approx(typ["gain_to_mixer_output_db"], abs=0.05)
    # both sidebands of the front-end noise count: higher than counted once, by the stored difference
    assert f(facts, "rx_nf_typ") - f(facts, "rx_nf_single") == pytest.approx(typ["both_minus_single_db"], abs=0.11)
    assert f(facts, "mix_dc_typ") < f(facts, "mix_dc_min")                # the finding: below the asked bias


# ----------------------------------------------------------------------------------- the deck carries the figures and tables
def _all_strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, list):
        for v in x:
            yield from _all_strings(v)
    elif isinstance(x, dict):
        for v in x.values():
            yield from _all_strings(v)


def test_deck_carries_its_figures_and_tables(built):
    _, deck = built
    slides = deck["slides"]
    figs = [s["figure"] for s in slides if s.get("figure")]
    for fig in figs:
        assert (BUILD / fig).exists(), fig
    for name in ("rf_chain.png", "tx_cases.png", "iso.png", "split_options.png", "lo.png", "mixer_dc.png", "esd_options.png", "harm_filter.png"):
        assert name in figs, f"the deck does not show {name}"
    tables = [s["table"] for s in slides if s.get("table")]
    for t in tables:
        assert (BUILD / t).exists(), t
    for name in ("stages_deck.csv", "levels_deck.csv", "tx_cases.csv", "rx_cases.csv", "handover.csv", "coupler_spots.csv", "passives_deck.csv"):
        assert name in tables, f"the deck does not carry {name}"
    # one Methods group per evaluation, each with a schematic crop or board picture and a chart
    tags = {}
    for s in slides:
        m = re.match(r"Method (\d+): ", str(s.get("tag", "")))
        if m:
            tags.setdefault(int(m.group(1)), []).append(s)
    assert sorted(tags) == [1, 2, 3, 4, 5, 6]
    for n, group in tags.items():
        pics = [s["figure"] for s in group if s.get("figure")]
        assert any(p.startswith(("m_sch_", "m_board_")) for p in pics), f"Method {n} pictures no part"
        assert len(pics) >= 2, f"Method {n} has no chart beside its picture"
    assert deck["standard"] == "design-review" and deck["targets"] is False


def test_slide_numbers_are_all_substituted(built):
    _, deck = built
    left = [s for s in _all_strings(deck["slides"]) if "@@" in s]
    assert not left, left[:3]


# ----------------------------------------------------------------------------------- no level finer than its uncertainty
def _decimals(text):
    m = re.search(r"\.(\d+)$", text.strip())
    return len(m.group(1)) if m else 0


def test_no_level_fact_is_quoted_finer_than_its_uncertainty(built):
    """Each level fact carries the decimals of its uncertainty's first significant digit, no more (0.55 dB: one decimal)."""
    unc = json.loads((BUILD / "uncertainty.json").read_text())
    assert {"tx_typ", "lo_typ", "rfin_typ", "iso_worst", "z1_cpl", "rx_gain_typ", "rx_nf_typ"} <= set(unc)
    for k, v in unc.items():
        u = v["uncertainty_db"]
        allowed = max(0, -math.floor(math.log10(u)))
        assert _decimals(v["value"]) <= allowed, f"{k} = {v['value']} quoted finer than its {u} dB uncertainty"
    assert J("tx.json")["uncertainty"]["rss_db"] >= 0.1         # so no TX level carries two decimals


def _isolation_figures(text):
    """Numbers in dB inside a clause that names an isolation or a TX-to-RX attenuation (to the clause's end), not an uncertainty
    (+-x dB) and not the coupler's own isolation."""
    out = []
    for m in re.finditer(r"(isolation|attenuation)", text, re.I):
        clause = re.split(r"[.;](?:\s|$)|\|", text[m.start():])[0]
        if "coupler" in clause.lower() or "Z1" in clause:
            continue
        out += [n.group(1) for n in re.finditer(r"(?<!\+-)(?<![\d.])(\d+(?:\.\d+)?) dB\b", clause)]
    return out


def test_isolation_and_its_margins_are_quoted_to_whole_db(built):
    """overload.json says isolation and its margins are quoted to whole dB (the gain block's graph readings, +-0.5 dB): the facts,
    and every isolation figure in the deck, the writeup, the findings register (R4) and the board parameters (BP-22), carry no
    decimal (docs/design-review-decks.md: not finer than the uncertainty)."""
    facts, deck = built
    assert "whole dB" in J("overload.json")["inputs"]["uncertainty_basis"]
    for k in ("iso_typ", "iso_worst", "iso_derived", "u9_m_typ", "u9_m_worst", "att_absmax", "att_absmax_m"):
        assert _decimals(facts[k]) == 0, (k, facts[k])
    texts = {"deck": " | ".join(_all_strings(deck["slides"]))}          # each deck string its own clause
    wu = (DIR / "writeup.md").read_text()
    texts["writeup"] = re.sub(r"\{\{fact:(\w+)\}\}", lambda m: str(facts.get(m.group(1), "")), wu)
    reg = {x["id"]: x for x in yaml.safe_load((ROOT / "analysis/30_requirements/findings_register.yaml").read_text())["findings"]}
    texts["R4"] = " ".join(" ".join(str(reg["R4"][k]).split()) for k in ("what", "evidence", "options"))
    texts["BP-22"] = next(l for l in (ROOT / "docs/board-parameters.md").read_text().splitlines() if l.startswith("| BP-22 |"))
    seen = 0
    for name, t in texts.items():
        nums = _isolation_figures(t)
        seen += len(nums)
        fine = [n for n in nums if "." in n]
        assert not fine, f"{name}: isolation figures finer than whole dB: {fine[:6]}"
    assert seen >= 8
    # and they are the model's numbers
    iso = J("overload.json")["isolation"]
    assert f"{round(iso['tol_high']['at_margin_db']):.0f} worst case" in texts["BP-22"]
    assert f"{round(iso['tol_high']['at_margin_db']):.0f} dB at the worst case" in " ".join(reg["R4"]["what"].split())


def test_no_dbm_level_on_the_deck_or_in_the_report_has_two_decimals(built):
    facts, deck = built
    texts = list(_all_strings(deck["slides"]))
    text = (DIR / "writeup.md").read_text()
    texts.append(re.sub(r"\{\{fact:(\w+)\}\}", lambda m: str(facts.get(m.group(1), "")), text))
    fine = sorted({m.group(0) for t in texts for m in re.finditer(r"-?\d+\.\d{2,} ?dBm", t)})
    assert not fine, f"dBm levels quoted to two decimals or more: {fine[:6]}"
    for t in ("levels_deck.csv", "tx_cases.csv", "handover.csv"):
        for row in csv.reader((BUILD / t).open()):
            for cell in row[1:]:
                assert not re.fullmatch(r"-?\d+\.\d{2,}", cell), f"{t}: {cell}"


# ----------------------------------------------------------------------------------- the deck follows the netlist
def _schematic_refs():
    refs = set()
    for p in (ROOT / "kicad").glob("*.kicad_sch"):
        refs |= set(re.findall(r'\(property "Reference" "([A-Z]+\d+)"', p.read_text()))
    return refs


def test_the_parts_the_deck_names_are_on_the_schematic_through_the_chain_file(built):
    """The system picture's refdes come from stages.csv, whose chain file tests/test_level_plan.py holds against the netlist; here
    each refdes the deck draws or crops is on today's schematic and in chain.yaml."""
    sys.path.insert(0, str(DIR))
    import methods
    refs = _schematic_refs()
    chain = (DIR / "chain.yaml").read_text()
    st = stages()
    drawn = {x for sid in ("vco", "split_in", "split_tx", "split_pll", "pad_tx", "pa", "coupler", "tx_out", "pll", "pad_lo", "balun_lo",
                           "p1_sma", "p1_lna", "p1_gain", "p1_balun", "mixer") for x in re.split(r"[ ,]+", st[sid]["refdes"]) if x}
    cropped = {r for _, rs, _ in methods.SCH.values() for r in rs}
    for r in sorted(drawn | cropped):
        assert r in refs, f"{r} is not on kicad/*.kicad_sch"
    for r in sorted(drawn):
        assert re.search(rf"\b{r}\b", chain), f"{r} is drawn but not in chain.yaml"


# ----------------------------------------------------------------------------------- freshness and the one command
def test_freshness_names_the_data_the_report_reads_and_run_py_as_its_check():
    fr = yaml.safe_load((DIR / "freshness.yaml").read_text())
    read = set(re.findall(r'R\.J\(n\) for n in \(([^)]*)\)', (DIR / "figures.py").read_text(), re.S)[0].replace('"', "").replace("\n", " ").replace(" ", "").split(","))
    read |= {"stages.csv", "levels.csv"}
    assert {x for x in read if x} <= set(fr["data"]), sorted({x for x in read if x} - set(fr["data"]))
    assert fr["check"].split()[:2] == ["python3", "analysis/33_rf_chain/run.py"] and "--check" in fr["check"]
    for p in fr["data"] + [i for i in fr["inputs"] if "*" not in i]:
        assert (DIR / p).exists(), p


def test_run_py_check_passes_on_the_committed_data():
    r = subprocess.run([sys.executable, str(DIR / "run.py"), "--check"], cwd=ROOT, capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-2500:] + r.stderr[-1500:]
    assert "up to date" in r.stdout
