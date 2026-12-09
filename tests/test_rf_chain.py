"""ana-03: the RF chain, 2-RX (analysis/33_rf_chain).

Step 1 (this file so far): the stage table `stages.csv` carries a minimum and a maximum beside the typical
value of every stage, the temperature range of the requirements, the rated range and local temperature of
each part, and the vendor S-parameter value where a file is on record. Each headline is checked against an
independent calculation (a hand calculation or a second method written here), not against the model's output:

  - the splitter bounds by nodal analysis (numpy) over the corners, the model uses a closed form;
  - the IF amplifier gain bounds by the tolerance corners of the netlist resistors;
  - the QPA9501 vendor gain from the S2P file read by a second parser, and from the datasheet's own typical;
  - the rated range of the PA from its datasheet text;
  - the netlist dependency: every refdes, value and MPN the table depends on is in the 2-RX netlist export and
    equals what the table says (a change in the schematic fails here, not silently).
Later steps of ana-03 add their tests below.
"""
import csv
import importlib.util
import itertools
import math
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "analysis" / "33_rf_chain"
STAGES = DIR / "stages.csv"

needs_kicad = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not on PATH")
needs_vendor = pytest.mark.skipif(
    not (ROOT / "datasheets" / "files" / "qorvo" / "qpa9501.s2p").exists(),
    reason="vendor files missing (datasheets/files is not committed)")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def bs():
    return _load("build_stages_rfchain", DIR / "build_stages.py")


@pytest.fixture(scope="module")
def rows():
    return [r for r in csv.DictReader(STAGES.open()) if "2rx" in r["boards"].split(",")]


@pytest.fixture(scope="module")
def by(rows):
    return {r["stage_id"]: r for r in rows}


def f(x):
    return None if x == "" else float(x)


# ---- minimum and maximum --------------------------------------------------------------------------------------
PAIRS = [("gain_db", "gain_min_db", "gain_max_db"), ("nf_db", "nf_min_db", "nf_max_db"),
         ("op1db_dbm", "op1db_min_dbm", "op1db_max_dbm"), ("out_level_dbm", "out_level_min_dbm", "out_level_max_dbm")]


def test_typical_lies_between_minimum_and_maximum(rows):
    for r in rows:
        for typ, lo, hi in PAIRS:
            t, a, b = f(r[typ]), f(r[lo]), f(r[hi])
            if t is None:
                assert a is None and b is None, f"{r['stage_id']}: {lo} or {hi} without {typ}"
                continue
            if a is not None:
                assert a <= t + 1e-9, f"{r['stage_id']}: {lo} {a} above typical {t}"
            if b is not None:
                assert t <= b + 1e-9, f"{r['stage_id']}: {hi} {b} below typical {t}"


def test_every_typical_value_has_its_bounds_or_the_reason_they_are_missing(rows):
    for r in rows:
        for typ, lo, hi in PAIRS:
            if f(r[typ]) is None:
                continue
            if f(r[lo]) is None or f(r[hi]) is None:
                src = r["minmax_src"]
                assert "unpublished" in src or "pending:" in src, f"{r['stage_id']}: blank {lo}/{hi} with no reason: {src!r}"
        if any(f(r[t]) is not None for t, _, _ in PAIRS):
            assert r["minmax_src"], r["stage_id"]


def test_bounds_name_a_datasheet_page_or_a_computation(rows):
    for r in rows:
        if any(f(r[c]) is not None for _, lo, hi in PAIRS for c in (lo, hi)):
            s = r["minmax_src"]
            assert s.startswith(("computed:", "passives.csv")) or "-datasheet p" in s, f"{r['stage_id']}: {s[:80]!r}"


def test_datasheet_bounds_of_the_active_stages(by):
    pa = by["pa"]       # qorvo-qpa9501-datasheet p2, 5800 MHz row: gain 29.5 / 32 / 36 dB, P1dB min +29.5 dBm
    assert (f(pa["gain_min_db"]), f(pa["gain_db"]), f(pa["gain_max_db"])) == (29.5, 32, 36)
    assert f(pa["op1db_min_dbm"]) == 29.5 and f(pa["op1db_max_dbm"]) is None
    lna = by["p1_lna"]  # skyworks-sky65404-datasheet p3 Table 4: gain 11 / 13 / 16 dB, NF 0.8 / 1.0 / 1.5 dB, IP1dB -5 / -4 / -2 dBm
    assert (f(lna["gain_min_db"]), f(lna["gain_max_db"]), f(lna["nf_min_db"]), f(lna["nf_max_db"])) == (11, 16, 0.8, 1.5)
    assert f(lna["op1db_min_dbm"]) == -5 + 11 - 1 and f(lna["op1db_max_dbm"]) == -2 + 16 - 1
    assert (f(by["pad_tx"]["gain_min_db"]), f(by["pad_tx"]["gain_max_db"])) == (-3.5, -2.5)    # yat-3a p2: 2.5 / 2.98 / 3.5 dB
    assert (f(by["pad_lo"]["gain_min_db"]), f(by["pad_lo"]["gain_max_db"])) == (-6.3, -5.7)    # pat1220 p1: +-0.3 dB
    assert f(by["vco"]["out_level_min_dbm"]) == -1 and f(by["vco"]["out_level_dbm"]) == 2      # hmc431lp4 p1
    # the TRF37A73 range is from the temperature curves (read from the graph): the table value at 5.8 GHz lies inside
    g = by["p1_gain"]
    assert f(g["gain_min_db"]) <= 10.5 <= f(g["gain_max_db"]) and f(g["gain_min_db"]) < f(g["gain_db"]) < f(g["gain_max_db"])
    assert "unpublished" in g["minmax_src"]            # noise figure over temperature


def _nodal_s(ra, rb, rc, z0=50.0):
    """S21 and S31 of the star by nodal analysis (numpy solve of the two-node network), a second method."""
    import numpy as np
    # nodes: 1 = input terminal (after the source's z0), 2 = star centre; source 1 V behind z0
    g = lambda r: 1.0 / r  # noqa: E731
    y = np.array([[g(z0) + g(ra), -g(ra)],
                  [-g(ra), g(ra) + g(rb + z0) + g(rc + z0)]])
    i = np.array([g(z0), 0.0])
    v = np.linalg.solve(y, i)
    vb = v[1] * z0 / (rb + z0)
    vc = v[1] * z0 / (rc + z0)
    return 20 * math.log10(2 * vb), 20 * math.log10(2 * vc)


def test_splitter_bounds_by_nodal_analysis(by, bs):
    nl = bs.N.read()
    r = nl.r("R9")
    assert nl.r("R11") == nl.r("R12") == r
    tol = 0.01                                     # 0402WGF: F = 1 %
    s21, s31 = [], []
    for sa, sb, sc in itertools.product((1 - tol, 1 + tol), repeat=3):
        a, b = _nodal_s(r * sa, r * sb, r * sc)
        s21.append(a)
        s31.append(b)
    assert f(by["split_tx"]["gain_min_db"]) == pytest.approx(min(s21), abs=0.006)
    assert f(by["split_tx"]["gain_max_db"]) == pytest.approx(max(s21), abs=0.006)
    assert f(by["split_pll"]["gain_min_db"]) == pytest.approx(min(s31), abs=0.006)
    assert f(by["split_pll"]["gain_max_db"]) == pytest.approx(max(s31), abs=0.006)
    typ, _ = _nodal_s(r, r, r)
    assert f(by["split_tx"]["gain_db"]) == pytest.approx(typ, abs=0.006) and typ == pytest.approx(-6.051, abs=0.001)
    # the noise figure of a matched passive is its loss, so the bounds mirror
    assert f(by["split_tx"]["nf_min_db"]) == pytest.approx(-f(by["split_tx"]["gain_max_db"]), abs=0.006)


def test_unequal_arms_of_the_star_against_nodal_analysis(bs):
    for ra, rb, rc in [(16.9, 16.9, 16.9), (16.9, 17.1, 16.7), (10.0, 25.0, 40.0), (0.01, 16.9, 100.0)]:
        got = bs.star_arms(ra, rb, rc)
        want = _nodal_s(ra, rb, rc)
        assert got == pytest.approx(want, abs=1e-9)


def test_if_amplifier_gain_bounds_from_the_netlist_resistors(bs, by):
    nl = bs.N.read()
    for sid, rin, rfb in (("if2_amp", ("R26", "R28"), ("R29", "R30")), ("if1_amp", ("R31", "R38"), ("R39", "R40"))):
        ri = sum(nl.r(x) for x in rin)
        rf = sum(nl.r(x) for x in rfb)
        assert (ri, rf) == (2000.0, 20000.0)            # 1 k and 10 k per leg, read from the schematic
        assert f(by[sid]["gain_db"]) == pytest.approx(20.0, abs=1e-9)
        assert f(by[sid]["gain_min_db"]) == pytest.approx(20 * math.log10(0.99 * 20000 / (1.01 * 2000)), abs=0.006)
        assert f(by[sid]["gain_max_db"]) == pytest.approx(20 * math.log10(1.01 * 20000 / (0.99 * 2000)), abs=0.006)


def test_dc_block_bounds_use_the_passive_model_and_the_lossless_limit(by):
    pas = {r["id"]: r for r in csv.DictReader((DIR / "passives.csv").open())}
    assert f(by["dcblock_pa"]["gain_min_db"]) == pytest.approx(float(pas["dc10"]["s21_db"]), abs=0.006)
    assert f(by["p1_dc1"]["gain_min_db"]) == pytest.approx(float(pas["dc18"]["s21_db"]), abs=0.006)
    assert f(by["dcblock_pa"]["gain_max_db"]) == 0.0
    # the conservative loss is a real loss of a 10 pF part with 0.42 nH and 1.1 ohm: 0.16 dB, above the 0.1 assumed
    assert 0.1 < -f(by["dcblock_pa"]["gain_min_db"]) < 0.2


# ---- the vendor S-parameter value -----------------------------------------------------------------------------
def _qpa_s21_at_5p8():
    """|S21| in dB at 5.8 GHz of qpa9501.s2p, read by a second parser (the file is 'f S11 S21 S12 S22', dB / degree)."""
    lines = (ROOT / "datasheets" / "files" / "qorvo" / "qpa9501.s2p").read_text(errors="ignore").splitlines()
    pts = []
    for ln in lines:
        tok = ln.split()
        if not tok or ln.startswith(("!", "#")):
            continue
        pts.append((float(tok[0]), float(tok[3])))     # frequency, S21 magnitude in dB (third pair)
    for (f0, a), (f1, b) in zip(pts, pts[1:]):
        if f0 <= 5.8e9 <= f1:
            return a + (b - a) * (5.8e9 - f0) / (f1 - f0)
    raise AssertionError("5.8 GHz is outside the file")


@needs_vendor
def test_the_qpa9501_file_gives_a_lower_gain_than_the_datasheet_typical(by):
    pa = by["pa"]
    want = _qpa_s21_at_5p8()
    assert f(pa["vendor_gain_db"]) == pytest.approx(want, abs=0.006)
    assert want < 32                                   # datasheet typical, qorvo-qpa9501-datasheet p2
    assert f(pa["vendor_minus_typ_db"]) == pytest.approx(want - 32, abs=0.006)
    assert f(pa["vendor_minus_typ_db"]) < -1.0
    assert f(pa["gain_min_db"]) <= want <= f(pa["gain_max_db"])    # the file lies inside the datasheet's min and max


def test_vendor_value_only_where_a_file_is_on_record(rows):
    for r in rows:
        assert (r["vendor_gain_db"] != "") == (r["sparam_file"] != ""), r["stage_id"]
        if r["vendor_gain_db"] != "":
            assert f(r["vendor_minus_typ_db"]) == pytest.approx(f(r["vendor_gain_db"]) - f(r["gain_db"]), abs=0.006)


# ---- temperature ----------------------------------------------------------------------------------------------
def test_the_ambient_columns_are_the_requirements_ambient(rows):
    d = yaml.safe_load((ROOT / "analysis" / "targets" / "default.yaml").read_text())   # read by hand, not through tools/targets.py
    p = {**d["design"], **d["performance"]}
    assert (p["ambient_min_c"]["value"], p["ambient_max_c"]["value"]) == (0, 70)        # REQ-05
    for r in rows:
        assert f(r["t_amb_min_c"]) == p["ambient_min_c"]["value"] and f(r["t_amb_max_c"]) == p["ambient_max_c"]["value"]


def test_corner_temperature_is_clamped_at_the_rated_maximum(rows):
    for r in rows:
        hi, rated = f(r["t_local_max_c"]), f(r["t_rated_max_c"])
        if rated is None:
            assert r["t_corner_max_c"] == "" and r["t_status"] in {"unrated", "no local temperature"}
            assert "no rating read" in r["t_rated_src"]
            continue
        if hi is None:
            continue
        assert f(r["t_corner_max_c"]) == min(hi, rated), r["stage_id"]
        assert r["t_status"] == ("above rating" if hi > rated else "within rating"), r["stage_id"]


def test_local_temperature_is_the_ana01_value():
    local = {r["refdes"]: r for r in csv.DictReader((ROOT / "analysis" / "31_power" / "local_temperature.csv").open())}
    row = next(r for r in csv.DictReader(STAGES.open()) if r["stage_id"] == "pa" and "2rx" in r["boards"])
    assert f(row["t_local_max_c"]) == float(local["U14"]["t_local_max_c"])
    assert f(row["t_local_min_c"]) == float(local["U14"]["t_local_min_c"])


def _pdf_text(path, page):
    if shutil.which("pdftotext") is None or not path.exists():
        pytest.skip("pdftotext or the datasheet is missing")
    return subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(path), "-"],
                          capture_output=True, text=True).stdout


def test_the_rated_ranges_are_the_datasheets(by):
    ds = ROOT / "datasheets" / "files"
    t = _pdf_text(ds / "qorvo" / "qpa9501.pdf", 2)
    assert "TAMB" in t and "+105" in t                       # recommended operating conditions: -40 to +105 C
    assert (f(by["pa"]["t_rated_min_c"]), f(by["pa"]["t_rated_max_c"])) == (-40, 105)
    t = _pdf_text(ds / "adi" / "adl5802.pdf", 5)
    assert "Operating Temperature Range" in t and "+85" in t
    assert (f(by["mixer"]["t_rated_min_c"]), f(by["mixer"]["t_rated_max_c"])) == (-40, 85)
    t = _pdf_text(ds / "skyworks" / "sky65404-31.pdf", 2)
    assert "Operating temperature" in t and "+85" in t
    assert (f(by["p1_lna"]["t_rated_min_c"]), f(by["p1_lna"]["t_rated_max_c"])) == (-40, 85)


def test_parts_with_no_rating_are_marked_for_a_finding(by):
    for sid in ("dcblock_pa", "coupler", "split_tx", "p1_dc1", "tx_out"):
        assert by[sid]["t_rated_max_c"] == "" and "no rating read" in by[sid]["t_rated_src"]


def test_active_parts_say_what_temperature_their_figures_hold_at(by):
    assert "25 C only" in by["pa"]["values_at"] and "not guaranteed" in by["pa"]["values_at"]
    assert "25 C only" in by["mixer"]["values_at"] and "25 C" in by["vco"]["values_at"]
    assert "-40 to 85" in by["p1_gain"]["values_at"] and "operating temperature range" in by["balun_lo"]["values_at"]


# ---- netlist dependency ---------------------------------------------------------------------------------------
@needs_kicad
def test_table_depends_on_the_netlist_and_fails_when_it_differs(bs, by):
    nl = bs.N.read()
    # the parts the stage table names are in the export, with the MPN the row carries
    assert nl.comps["U14"]["mpn"] == by["pa"]["part"] == "QPA9501TR13"
    assert nl.comps["U8"]["mpn"] == "LTC2292IUP#PBF"
    # the ADC figures are still the fallback AD9238's (ana-04's to replace) and the row says so, so nobody reads them as the LTC2292's
    for k in ("adc_a", "adc_b"):
        assert by[k]["part"].startswith("LTC2292IUP#PBF") and "AD9238" in by[k]["part"] and "NOT the board's ADC" in by[k]["adc_src"]
    assert nl.comps["U45"]["mpn"] == by["if2_amp"]["part"] == by["if1_amp"]["part"]
    for ref in ("R9", "R11", "R12"):
        assert nl.comps[ref]["value"] == "16.9" and nl.comps[ref]["mpn"].startswith("0402WGF")
    assert by["split_tx"]["part"].startswith(nl.comps["R9"]["mpn"])
    for ref, val in (("R26", 1e3), ("R28", 1e3), ("R31", 1e3), ("R38", 1e3), ("R29", 10e3), ("R30", 10e3), ("R39", 10e3), ("R40", 10e3)):
        assert nl.r(ref) == val and nl.comps[ref]["mpn"].startswith("0402WGF")
    # each refdes of every 2-RX row exists in the netlist (a deleted or renumbered part fails here)
    missing = {x for r in by.values() for x in r["refdes"].split(",") if x not in nl.comps}
    assert not missing, f"refdes of the stage table not in the netlist: {sorted(missing)}"


def test_the_model_refuses_unequal_splitter_arms(bs, monkeypatch):
    nl = bs.N.read()
    real = nl.comps["R12"]["value"]
    monkeypatch.setitem(nl.comps["R12"], "value", "20")
    try:
        with pytest.raises(ValueError, match="differ"):
            bs.build()
    finally:
        nl.comps["R12"]["value"] = real


def test_the_model_refuses_a_resistor_with_an_unknown_tolerance(bs):
    with pytest.raises(ValueError, match="tolerance"):
        bs.resistor_tol("RC0402FR-0716R9L")


@needs_vendor
def test_stage_table_is_what_build_stages_writes(bs, rows):
    want = [r for r in bs.build() if "2rx" in r["boards"].split(",")]
    assert len(want) == len(rows)
    for w, got in zip(want, rows):
        for col in bs.COLUMNS:
            assert str(w[col]) == got[col], f"{w['stage_id']}: column {col}"


# ---- corners come from the table ------------------------------------------------------------------------------
def test_tx_and_lo_corners_are_read_from_the_minimum_and_maximum_columns(by):
    lp = _load("level_plan_rfchain", DIR / "level_plan.py")
    c = lp.corners(lp.load_rows("2rx"))
    assert c["low"] == dict(vco=-1.0, pa_gain=29.5, pa_p1db=29.5)
    assert c["high"] == dict(vco=None, pa_gain=36.0, pa_p1db=29.5)
    assert c["low"]["pa_gain"] == f(by["pa"]["gain_min_db"]) and c["high"]["pa_gain"] == f(by["pa"]["gain_max_db"])
