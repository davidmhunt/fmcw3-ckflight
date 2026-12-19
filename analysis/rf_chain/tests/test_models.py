"""Guards of `models/`: every model imports and its structure holds (not the hand checks: those import nothing from the models)."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import math

import numpy as np

from analysis.rf_chain.models import bias, cascade, common, harmonics, levels, ports, receive, stability


def test_touchstone_files_read_and_match_their_sheets():
    f, S = common.read_touchstone("datasheets/files/qorvo/qpa9501.s2p")
    assert abs(common.db(common.at(f, S, 5.8)[1, 0]) - 30.94) < 0.05
    fb, Sb = common.read_touchstone("datasheets/files/johanson/5400bl15b050.s3p")
    s = common.at(fb, Sb, 5.8)
    assert abs(-10 * math.log10(abs(s[1, 0]) ** 2 + abs(s[2, 0]) ** 2) - 0.73) < 0.02


def test_star_splitter_and_cascade_algebra():
    S = common.star3(50 / 3)
    assert abs(common.db(S[1, 0]) + 6.02) < 0.01 and abs(S[0, 0]) < 1e-9
    a = common.atten(3.0)
    c = common.cascade(a, a)
    assert abs(common.db(c[1, 0]) + 6.0) < 1e-6 and abs(c[0, 0]) < 1e-12


def test_thermal_edge_reading_is_flagged_not_extrapolated():
    t = common.eval_t("U14", "hot", -40, 85)
    assert t["t_eval_c"] == 85 and t["beyond"] and t["t_local_c"] > 200


def test_phase_search_finds_the_extreme_of_the_final_quantity():
    v, ph = common.gen_phase_search(lambda g: abs(1 + g), [0.5], n_grid=6, want="min")
    assert abs(v - 0.5) < 0.01 and abs(ph[0] - 180) < 6


def test_cascade_without_em_cache_flags_the_sma_and_orders_the_cases():
    a = cascade.analyse()
    q = a["quantities"]
    if a["em"] is None:
        assert q["sma"] is None
    assert q["pa_out"]["corner_min"]["value"] < q["pa_out"]["spread_min"]["value"] <= q["pa_out"]["nominal_vented_5p8"] + 1e-9
    assert q["pa_out"]["corner_max"]["value"] >= q["pa_out"]["spread_max"]["value"] - 1e-9


def test_bias_and_receive_analyses_run():
    b = bias.analyse()
    assert b["pin9"]["fed_by_supply"] is False
    r = receive.analyse()
    assert set(r["channels"]) == {"RX1", "RX2"} and r["channels"]["RX1"]["typ"]["vented"]["gain_db"] > 10
    assert bias.rated_mw(70) == 62.5 and bias.rated_mw(160) == 0.0


def test_steps_7_to_9_models_structure():
    """Structure only (the hand checks are in test_levels_ports_harmonics.py): the models run on the committed cascade and receive results and carry their sources."""
    cas, rx = cascade.analyse(), receive.analyse()
    lv = levels.analyse(cas, rx)
    assert lv["tx"]["plane"].startswith(("SMA", "PA-output plane")) and set(lv["channels"]) == {"RX1", "RX2"}
    assert all(d.kind == "curve" for d in (levels.GB_OP1DB["min"], levels.GB_OIP3["min"], receive.MIX_GAIN_DS["worst"], receive.MIX_NF_DS["worst"]))
    assert set(ports.analyse()["ports"]) == {"P1", "P2", "U15"}
    assert set(stability.analyse()["no_file"]) == {"U11", "U16", "U9", "U13"}
    h = harmonics.analyse(cas)
    assert h["h3"]["dbm_ceiling"] is None and "missing" in h["pa_own"]
