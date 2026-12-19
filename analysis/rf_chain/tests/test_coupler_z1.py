"""brd-04 step 3: the Z1 model's geometry, its S-parameter handling and the LO-level code (synthetic four-port, hand arithmetic)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis.rf_chain.sim import coupler_z1 as Z  # noqa: E402


def _res(S, z=50.0):
    f = [5.6e9, 5.75e9, 5.9e9]
    own = {f"s{i + 1}{j + 1}": [[S[i, j].real] * 3, [S[i, j].imag] * 3] for i in range(4) for j in range(4)}
    return {"f_hz": f, "s_own": own, "z_line_ohm": [[z] * 3] * 4}


def _ideal(c_db=15.0, leak=0.0):
    c, t = 10 ** (-c_db / 20), math.sqrt(1 - 10 ** (-c_db / 10))
    S = np.zeros((4, 4), complex)
    for a, b in ((0, 1), (2, 3)):
        S[a, b] = S[b, a] = -1j * t
    for a, b in ((0, 2), (1, 3)):
        S[a, b] = S[b, a] = c
    S[1, 2] = S[2, 1] = leak          # port 2 (through) to port 3 (coupled): the directivity error
    return S


def test_geometry_is_read_from_the_footprint_and_states_its_assumptions():
    g = Z.geometry()
    assert len(g["polys"]) == 2 and set(g["pads"]) == {"1", "2", "3", "4"}
    assert [p["n"] for p in g["ports"]] == [1, 2, 3, 4]
    assert all(p["ref_layer"] == "In1.Cu" for p in g["ports"])
    assert set(g["statement"]) == {"copper_thickness_mm", "mask_over_the_gap", "ground_pour"}
    # gap between the two lines as drawn: main line y in [-0.369, -0.2], coupled line from -0.061 -> 0.139 mm
    ys_main = sorted({y for _, y in g["polys"][0]})
    ys_coup = sorted({y for _, y in g["polys"][1]})
    assert abs((min(ys_coup) + 0.0) - ys_main[-1] - 0.139) < 0.01 or abs(min(ys_coup) - ys_main[-1] - 0.139) < 0.01


def test_matched_load_lo_level_is_the_ideal_coupling_minus_the_path():
    r = Z.lo_cases(_res(_ideal()), 33.0, pad_db=6.0, line_db=0.795, balun_il_db=1.0)
    assert r["matched"]["lo_dbm"] == pytest.approx(33.0 - 15.0 - 6.0 - 0.795 - 1.0, abs=1e-6)
    assert r["open"]["lo_dbm"] == pytest.approx(r["matched"]["lo_dbm"], abs=1e-6)       # infinite directivity: no dependence on the load


def test_finite_directivity_moves_the_lo_level_with_the_tx_load():
    c, t = 10 ** (-15 / 20), math.sqrt(1 - 10 ** (-15 / 10))
    eps = c / 10 ** (20 / 20)                                 # leak 20 dB below the coupling
    r = Z.lo_cases(_res(_ideal(leak=eps)), 33.0)
    g = 1 / 3                                                 # VSWR 2
    ripple = eps * t * g / c                                  # first-order amplitude change of b3 at VSWR 2
    assert r["vswr"]["lo_dbm_max"] - r["matched"]["lo_dbm"] == pytest.approx(20 * math.log10(1 + ripple), abs=0.05)
    assert r["vswr"]["lo_dbm_min"] - r["matched"]["lo_dbm"] == pytest.approx(20 * math.log10(1 - ripple), abs=0.05)
    dev = abs(r["open"]["lo_dbm"] - r["matched"]["lo_dbm"])         # open is a full reflection: at most three times the VSWR 2 ripple
    assert 0.0 <= dev <= 20 * math.log10(1 + 3 * ripple) + 0.05


def test_renormalising_a_matched_line_changes_nothing_and_metrics_read_the_four_ports():
    m = Z.metrics(_res(_ideal()))
    assert m["coupling_db"][1] == pytest.approx(-15.0, abs=1e-6)
    assert m["through_loss_db"][1] == pytest.approx(-10 * math.log10(1 - 10 ** -1.5) , abs=1e-6)
    assert m["match_s11_db"][1] < -100 and m["directivity_db"][1] > 100


def test_cached_result_if_present_is_settled_between_meshes():
    r = Z.results()
    if set(r) != {"fine", "coarse"}:
        pytest.skip("the EM run of Z1 is not cached yet (runs/brd-04/notes.md has its PID and log)")
    s = Z.settled(r["fine"], r["coarse"])
    # measured (detail 0.07 vs 0.047 mm): through loss 0.07 dB apart, coupling 0.81 dB apart, directivity 3.5 dB apart
    assert s["through_loss_db"]["settled"] and s["through_loss_db"]["max_diff_db"] < 0.15, s
    assert s["coupling_db"]["settled"] and s["coupling_db"]["max_diff_db"] < 1.0, s
    assert s["directivity_db"]["max_diff_db"] < 5.0, s       # not settled at 1.5 dB: stated, not asserted away (see settled())
    m = Z.metrics(r["fine"])
    ib = [i for i, b in enumerate(m["in_band"]) if b]
    assert all(-20.0 < m["coupling_db"][i] < -16.0 for i in ib) and all(m["through_loss_db"][i] < 0.6 for i in ib), m
    assert all(m["match_s11_db"][i] < -9.0 for i in ib)
