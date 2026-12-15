"""rf-02 step 3: stackups.yaml against the board files and the JLC capture, and the zcalc-against-JLC cross-check."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis" / "18_impedance"))

import stackups as sk  # noqa: E402
from sexpr import find, findall, parse  # noqa: E402

REF = (ROOT / "docs" / "references" / "jlc-impedance-2026-12-02.md").read_text()


@pytest.mark.parametrize("pcb", ["kicad/fmcw3.kicad_pcb", "kicad-1rx/fmcw3_1rx.kicad_pcb"])
def test_board_file_entry_matches_file(pcb):
    stack = find(find(parse((ROOT / pcb).read_text()), "setup"), "stackup")
    got = []
    for l in findall(stack, "layer"):
        typ = find(l, "type")[1]
        if typ not in ("copper", "prepreg", "core"):
            continue
        er, tg = find(l, "epsilon_r"), find(l, "loss_tangent")
        got.append((l[1], float(find(l, "thickness")[1]), float(er[1]) if er else None, float(tg[1]) if tg else None))
    want = [(l["name"], l["thickness"], l.get("er"), l.get("tand")) for l in sk.load()["board_file"]["layers"]]
    assert got == want
    g = sk.rf_outer("board_file")
    assert (g["h"], g["er"], g["t_outer"]) == (0.1107, 4.5, 0.0432)


def test_jlc_layers_match_capture():
    st = sk.load()["jlc06161h_3313"]
    th = [l["thickness"] for l in st["layers"]]
    assert th == [0.035, 0.0994, 0.0152, 0.55, 0.0152, 0.1088, 0.0152, 0.55, 0.0152, 0.0994, 0.035]
    assert abs(sum(th) - 1.5384) < 1e-3  # JLC's finished thickness 1.54 mm +-10 %
    for t in th:  # every thickness is printed in the capture
        assert f"{t:.4f}" in REF
    assert [l["er"] for l in st["layers"] if "er" in l] == [4.1, 4.6, 4.16, 4.6, 4.1]
    assert st["rf_outer"]["h"] == 0.0994 and st["rf_outer"]["er"] == 4.1
    assert "2026-12-02" in st["source"] and "jlc-impedance-2026-12-02.md" in st["source"]


def test_calculator_rows_match_capture():
    """Every row of the capture's results table is in the yaml, with JLC's width."""
    rows = sk.load()["jlc06161h_3313"]["calculator_rows"]
    assert len(rows) == 8
    for r in rows:
        assert f"{r['width_mm']:.4f}" in REF
    table = REF.split("## Calculator results")[1]
    assert table.count("| Coplanar") == 5 and table.count("| Single ended") == 3


def test_crosscheck_every_row_and_difference_stated():
    rows = sk.crosscheck()
    assert len(rows) == 8
    for r in rows:
        assert r["difference_mm"] == pytest.approx(r["zcalc_width_mm"] - r["jlc_width_mm"], abs=1.5e-4)
        assert r["zcalc_width_mm"] > r["jlc_width_mm"]  # zcalc is wider, every row
        assert r["exceeds_0p01_mm"]  # all rows exceed 0.01 mm, so the explanation is required
    ms = [r["difference_mm"] for r in rows if r["type"] == "microstrip"]
    assert all(0.030 <= d <= 0.038 for d in ms)  # near the 0.035 mm copper thickness
    cp = [r["difference_mm"] for r in rows if r["type"] == "coplanar"]
    assert all(0.060 <= d <= 0.080 for d in cp)
    assert "0.035" in sk.EXPLANATION and "JLC's calculator is the reference" in sk.EXPLANATION


def test_crosscheck_hand_values():
    """The 50 ohm microstrip row: zcalc 0.1837 mm against JLC 0.1509 mm; at JLC's width zcalc reads 55.6 ohm."""
    r = [x for x in sk.crosscheck() if x["type"] == "microstrip" and x["target_ohm"] == 50][0]
    assert r["zcalc_width_mm"] == pytest.approx(0.1837, abs=5e-4)
    assert r["zcalc_z0_at_jlc_width_ohm"] == pytest.approx(55.6, abs=0.2)


def test_jlc_microstrip_interpolation():
    assert sk.jlc_microstrip_z(0.1509) == pytest.approx(50.0)
    assert sk.jlc_microstrip_z(0.1857) == pytest.approx(45.0)
    assert 47.0 < sk.jlc_microstrip_z(0.17) < 48.5  # today's 0.17 mm track reads about 47.3 ohm by JLC's rows
