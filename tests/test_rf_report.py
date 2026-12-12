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


def _equals_at_quoted_decimals(text, x):
    """A quoted fact equals the model's number at the decimals it is quoted to."""
    d = _decimals(text)
    return abs(float(text) - x) <= 0.5 * 10 ** -d + 1e-9


def _worst_case_spec():
    """Each fact the report calls a worst case (or the end of a range over the cases), with the set it is the extreme of.
    ALL: the extreme over every computed case (datasheet corners, temperature cases, the splitter bound). EXCLUDED: an extreme over a
    stated subset, with the reason and the words of the writeup that state it."""
    tx = J("tx.json")
    all_tx = {**tx["cases"], **tx["bound_cases"]}
    lp = J("level_plan.json")["boards"]["2rx"]
    lo, pll = lp["lo"]["on"], lp["pll"]["corners"]
    rx = J("rx_path.json")
    p = rx["paths"]["rx_p1"]
    ov = J("overload.json")
    ovc = ov["rx"]["rx_p1"]
    t_lo, t_hi = tx["inputs"]["ambient_cold_c"], tx["inputs"]["ambient_hot_c"]
    amb = {k: v for k, v in tx["cases"].items() if t_lo <= v["t_c"] <= t_hi}            # no bound, over the ambient
    stage = lambda c, ref: next(s for s in ovc[c]["stages"] if s["refdes"] == ref)  # noqa: E731
    shared = {k: v for k, v in rx["dc"]["cases"].items() if k.endswith("_shared")}
    ALL = {
        "tx_worst": min(v["sma_dbm"] for v in tx["judged"].values()),
        "tx_margin_worst": -min(v["margin_db"] for v in tx["judged"].values()),
        "pa_in_worst": max(v["pa_in_dbm"] for v in all_tx.values()),
        "pa_abs_margin": min(v["pa_margin_abs_in_db"] for v in all_tx.values()),
        "lo_worst": min(v["p_mixer_pins_dbm"] for v in lo.values()),
        "lo_worst_margin": min(v["margin_db"] for v in lo.values()),
        "lo_bound_high_cold": max(v["p_mixer_pins_dbm"] for v in lo.values()),      # the top of the LO span
        "rfin_worst": min(v["rfin_dbm"] for v in pll.values()),
        "rfin_worst_margin": min(v["margin_db"] for v in pll.values()),
        "rfin_bound_high": max(v["rfin_dbm"] for v in pll.values()),                # the top of the PLL input span
        "rx_gain_lo": min(v["gain_to_mixer_output_db"] for v in p.values()),
        "rx_gain_hi": max(v["gain_to_mixer_output_db"] for v in p.values()),
        "rx_nf_hi": max(v["nf_both_sidebands_db"] for v in p.values()),
        "mix_nf_hi": max(v["nf_ssb_db"] for v in rx["mixer_bounds"].values()),
        "split_tx_lo": J("splitter.json")["tx"]["min_db"],
        "split_tx_hi": J("splitter.json")["tx"]["max_db"],
    }
    amb_words = "the worst over tolerance, supply, the splitter bound and the ambient"
    iso_ph = ov["inputs"]["isolation_db"]
    # the overload worst case over every case at 0 to 70 C, the splitter bound included: where the bound drives the PA past its
    # 1 dB point, the PA at its typical 1 dB output point (the highest the datasheet supports; a lower bound, stated in the writeup)
    st = stages()
    p_comp = float(st["pa"]["op1db_dbm"]) + float(st["coupler"]["gain_max_db"])
    comp = [v for v in tx["bound_cases"].values() if t_lo <= v["t_c"] <= t_hi and v.get("linear_overstated")]
    tx_high = max([v["sma_dbm"] for v in amb.values()] + ([p_comp] if comp else []))
    ALL.update({
        "ov_tx_high": tx_high, "ho_tx_high": tx_high, "leak_high": tx_high - iso_ph,
        "att_absmax": tx_high - ov["rules"]["lna_abs_max_dbm"],
        "att_absmax_m": tx_high - ov["rules"]["lna_abs_max_dbm"] + ov["inputs"]["margin_db"],
        "tx_load_w": 10 ** (tx_high / 10) / 1000,
        "iso_worst": max(v["at_margin_db"] for v in ov["isolation"].values()),
        "iso_derived": max(v["derived_at_margin_db"] for v in ov["isolation"].values()),
        # (the low case tol_low carries the stages only: the lowest TX and gain, the far side of every margin)
        "u9_m_worst": min(v["limiting_p1db"]["margin_db"] for v in ovc.values() if "limiting_p1db" in v),
        "u9_ip1_worst": min(stage(c, "U9")["ip1db_in_dbm"] for c in ovc),
        "lna_abs_margin": min(stage(c, "U11")["margin_abs_db"] for c in ovc),
    })
    for k in ("iso_worst", "iso_derived", "u9_m_worst"):                  # and they are at that TX power
        assert ov["isolation"]["tol_high"]["p_tx_dbm"] == pytest.approx(tx_high, abs=1e-3), k
    EXCLUDED = {
        # the handover's low end: over the ambient, without the bound
        "ho_tx_low": (min(v["sma_dbm"] for v in amb.values()), "The low end is over\nthe ambient and without the splitter bound"),
        # named subsets: the worst over the ambient (the local-temperature worst is quoted beside it), the LO without the bound
        "tx_worst_amb": (min(v["sma_dbm"] for k, v in tx["judged"].items() if all_tx[k]["t_c"] <= t_hi), amb_words),
        "tx_margin_worst_amb": (-min(v["margin_db"] for k, v in tx["judged"].items() if all_tx[k]["t_c"] <= t_hi), amb_words),
        "lo_worst_amb": (min(v["p_mixer_pins_dbm"] for k, v in lo.items() if not k.endswith("_local")), amb_words),
        "lo_worst_amb_margin": (min(v["margin_db"] for k, v in lo.items() if not k.endswith("_local")), amb_words),
        "rfin_worst_amb": (min(v["rfin_dbm"] for k, v in pll.items() if not k.endswith("_local")), amb_words),
        "rfin_worst_amb_margin": (min(v["margin_db"] for k, v in pll.items() if not k.endswith("_local")), amb_words),
        "ov_tx_nb": (max(v["sma_dbm"] for v in amb.values()), "dBm without the bound"),            # quoted beside the worst case by name
        "leak_low": (min(v["sma_dbm"] for v in amb.values()) - iso_ph, "The low end is over\nthe ambient and without the splitter bound"),
        "rx_lo_worst_nb": (min(v["p_mixer_pins_dbm"] for k, v in lo.items() if not k.startswith("bound")), "without the splitter bound"),
        # the mixer's DC point: the pull-up-alone rows leave out the mixer's own 100 ohm loads the datasheet states
        "mix_dc_lo": (min(v["v_out"] for v in shared.values()), "pull-up-alone rows leave those loads out"),
        "pullup_mw": (1000 * max(v["p_pullup_w"] for v in shared.values()), "pull-up-alone rows leave those loads out"),
        # the maximum corner by name; the bound's high end is quoted beside it as compressed
        "tx_max_w": (max(v["sma_w"] for v in tx["cases"].values()), "With the splitter bound on the\nmaximum"),
    }
    # the facts named like a worst case or a range end that are neither: a named corner, the words of a verdict, an input range
    NOT_EXTREMES = {"tx_at_pa_p1db_lo", "tx_at_pa_p1db_hi", "lo_at_pa_p1db_lo", "lo_at_pa_p1db_hi", "rfin_worst_verdict", "lo_worst_verdict",
                    "split_pll_lo", "split_pll_hi", "z1_band_lo", "z1_band_hi", "gb_pin_lo", "gb_pin_hi", "delay_lo", "delay_hi",
                    "z1_cpl_stage_lo", "z1_cpl_stage_hi", "ov_tx_max_t"}
    return ALL, EXCLUDED, NOT_EXTREMES


def test_every_worst_case_the_report_quotes_is_the_extreme_over_all_computed_cases(built):
    """Audit rule: a worst case is the extreme over every computed case (cases, bound_cases and the temperature cases). A fact
    named like a worst case or a range end is either checked against that extreme, or on the exclusion list with its reason
    stated in the writeup, or listed as not an extreme (a named corner, the words of a verdict)."""
    facts, _ = built
    ALL, EXCLUDED, NOT_EXTREMES = _worst_case_spec()
    for k, x in ALL.items():
        assert _equals_at_quoted_decimals(facts[k], x), f"{k} = {facts[k]}, the extreme over all cases is {x:.3f}"
    wu = (DIR / "writeup.md").read_text()
    for k, (x, words) in EXCLUDED.items():
        assert _equals_at_quoted_decimals(facts[k], x), f"{k} = {facts[k]}, the extreme over its stated subset is {x:.3f}"
        assert words in wu, f"{k}: the exclusion ({words!r}) is not stated in the writeup"
    named = re.compile(r"worst|abs_margin|_lo$|_hi$|^leak_(high|low)$|^ho_tx_|^ov_tx_|^pullup_mw$|^mix_dc_lo$|_max_w$")
    unclassified = sorted(k for k in facts if named.search(k) and k not in ALL and k not in EXCLUDED and k not in NOT_EXTREMES)
    assert not unclassified, f"worst-case facts not checked against the extreme over the cases nor excluded with a reason: {unclassified}"


def _register():
    return {x["id"]: x for x in yaml.safe_load((ROOT / "analysis/30_requirements/findings_register.yaml").read_text())["findings"]}


def _flat(x):
    return " ".join(str(x).split())


def test_overload_worst_case_includes_the_bound_high_case_at_the_pas_typical_1db_point(built):
    """With the splitter bound the PA is past compression; the overload worst case takes it at its typical 1 dB output point (the
    stage table's OP1dB plus the coupler's highest through gain), says that this is a lower bound, and every place that quotes
    the bring-up rule (writeup, deck, R4, BP-22) gives the same attenuation with the margin and the same load rating."""
    facts, deck = built
    ov = J("overload.json")
    st = stages()
    p_comp = float(st["pa"]["op1db_dbm"]) + float(st["coupler"]["gain_max_db"])
    assert ov["tx_max"]["sma_dbm"] == pytest.approx(p_comp, abs=1e-3) and ov["tx_max"]["lower_bound"] is True
    assert ov["tx_max"]["pa_out_dbm"] == pytest.approx(float(st["pa"]["op1db_dbm"]), abs=1e-3)
    assert ov["leakage_p_tx_dbm"]["tol_high"] == pytest.approx(p_comp, abs=1e-3)
    assert ov["handover"]["leak_at_antenna_port_dbm"]["high"] == pytest.approx(p_comp - ov["inputs"]["isolation_db"], abs=1e-3)
    att_m = round(p_comp - ov["rules"]["lna_abs_max_dbm"] + ov["inputs"]["margin_db"])
    att = round(p_comp - ov["rules"]["lna_abs_max_dbm"])
    load = f"{10 ** (p_comp / 10) / 1000:.1f}"
    assert (facts["att_absmax_m"], facts["att_absmax"], facts["tx_load_w"]) == (str(att_m), str(att), load)
    wu = _flat(re.sub(r"\{\{fact:(\w+)\}\}", lambda m: str(facts.get(m.group(1), "")), (DIR / "writeup.md").read_text()))
    sec6 = wu.split("# 6. Overload")[1].split("# 7.")[0]
    assert f"no antenna with less than {att_m} dB of attenuation" in sec6 and f"at least {load} W" in sec6
    assert "lower bounds" in sec6 and "saturated power" in sec6
    r4 = _register()["R4"]
    r4_text = _flat(r4["options"])
    assert f"less than {att_m} dB of TX-to-RX attenuation" in r4_text and f"at least {load} W" in r4_text
    assert f"absolute maximum at {att} dB" in r4_text
    iso = round(ov["isolation"]["tol_high"]["at_margin_db"])
    assert f"at least {iso} dB at the worst case" in _flat(r4["what"]) and f"at least {iso} dB" in r4_text
    bp22 = next(l for l in (ROOT / "docs/board-parameters.md").read_text().splitlines() if l.startswith("| BP-22 |"))
    assert f"{iso} worst case, a lower bound" in bp22 and f"no antenna under {att_m} dB" in bp22
    deck_text = " | ".join(_all_strings(deck["slides"]))
    assert f"At least {iso} dB as the antenna requirement" in deck_text and "without the splitter bound: PA output at most" not in deck_text


def test_r8_quotes_the_mixer_dc_point_with_the_mixers_own_loads(built):
    """R8 gives the shared rows of rx_path.json (the mixer's own 100 ohm loads counted, as the writeup does), not the pull-up-alone ones."""
    facts, _ = built
    dc = J("rx_path.json")["dc"]
    sh = {k[:-7]: v for k, v in dc["cases"].items() if k.endswith("_shared")}
    r8 = _flat(_register()["R8"]["evidence"])
    lo_v, under = min(v["v_out"] for v in sh.values()), sorted(v["below_bias_min_v"] for v in sh.values())
    assert f"{sh['typ']['v_out']:.2f} V typical and {lo_v:.2f} V at the lowest 5VF" in r8
    assert f"{under[0]:.1f} to {under[-1]:.1f} V under the bias range ({sh['typ']['below_bias_min_v']:.1f} V typical)" in r8
    assert f"{1000 * max(v['p_pullup_w'] for v in sh.values()):.0f} mW in each pull-up" in r8
    assert facts["mix_dc_lo"] == f"{lo_v:.2f}"


def test_the_pa_input_is_judged_at_the_splitter_bound_maximum(built):
    """The PA input's worst case is the maximum corner with the splitter bound (the pad ahead of the PA is linear), not the
    no-bound maximum, and its margin to the +5 dBm absolute maximum is the one the deck and the writeup quote."""
    facts, deck = built
    tx = J("tx.json")
    b = tx["bound_cases"]
    hi = max({**tx["cases"], **b}.values(), key=lambda v: v["pa_in_dbm"])
    assert hi is b["bound_max_25"] or hi is b["bound_tol_high"]
    assert hi["pa_margin_abs_in_db"] == pytest.approx(5.0 - hi["pa_in_dbm"], abs=1e-3)
    assert float(facts["pa_in_worst"]) == pytest.approx(hi["pa_in_dbm"], abs=0.05)
    assert float(facts["pa_abs_margin"]) == pytest.approx(5.0 - hi["pa_in_dbm"], abs=0.05)
    deck_text = " | ".join(_all_strings(deck["slides"]))
    assert f"PA input {facts['pa_abs_margin']} dB under its maximum" in deck_text
    assert f"{facts['pa_in_worst']} dBm worst (maximum corner with the splitter bound)" in deck_text
    assert "in every case" not in re.sub(r"\s+", " ", (DIR / "writeup.md").read_text()).split("pa_abs_margin")[1][:40]


def _coupler_spread():
    u = J("coupler.json")["uncertainty"]
    return u["mesh_spread_coupling_db_5p8"], u["mesh_spread_directivity_db_5p8"]


def test_coupler_figures_are_quoted_to_their_mesh_spread(built):
    """The coupler's coupling carries the decimals of its mesh spread (0.5 dB: one), its directivity and isolation those of the
    directivity's spread (over 1 dB: none), in the facts, the corners row, the stage table and both coupler tables."""
    facts, deck = built
    u_cpl, u_dir = _coupler_spread()
    n_cpl, n_dir = (max(0, -math.floor(math.log10(u))) for u in (u_cpl, u_dir))
    unc = json.loads((BUILD / "uncertainty.json").read_text())
    for k in ("z1_cpl", "z1_mask_thick", "z1_mask_thin", "z1_cpl_stage", "z1_cpl_stage_lo", "z1_cpl_stage_hi"):
        assert k in unc and _decimals(facts[k]) <= n_cpl, (k, facts[k])
    for k in ("z1_dir", "z1_dir_mask"):
        assert _decimals(facts[k]) <= n_dir, (k, facts[k])
    st = stages()["coupler_cpl"]
    assert _equals_at_quoted_decimals(facts["z1_cpl_stage_lo"], float(st["gain_min_db"]))
    assert _equals_at_quoted_decimals(facts["z1_cpl_stage_hi"], float(st["gain_max_db"]))
    corner = next(r for s in deck["slides"] if s.get("rows") for r in s["rows"] if isinstance(r, list) and r and r[0] == "Coupler Z1, coupled port")
    for n in re.findall(r"-?\d+\.\d+", corner[1]):
        assert _decimals(n) <= n_cpl, corner[1]
    row = next(r for r in csv.reader((BUILD / "stages_deck.csv").open()) if r[1] == "coupler Z1, coupled port")
    for n in re.findall(r"-?\d+\.\d+", row[2] + " " + row[3]):
        assert _decimals(n) <= n_cpl, row
    for t, cpl_cols, dir_cols in (("coupler_spots.csv", ("Coupling (dB)", "With line loss (dB)"), ("Directivity (dB)", "Isolation (dB)")),
                                  ("m_coupler.csv", ("Coupling at 5.8 GHz (dB)",), ("Directivity (dB)",))):
        rows = list(csv.DictReader((BUILD / t).open()))
        assert rows
        for r in rows:
            for c in cpl_cols:
                assert _decimals(r[c]) <= n_cpl, (t, c, r[c])
            for c in dir_cols:
                assert _decimals(r[c]) <= n_dir, (t, c, r[c])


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
    for e in yaml.safe_load((DIR / "review.yaml").read_text())["evaluations"]:          # the six evaluations' crops moved to review.yaml (ana-13)
        cropped |= set(e["picture"].get("sch_crop") or [])          # (the board pictures name footprints of the board file, as before)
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
