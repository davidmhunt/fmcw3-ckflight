"""ana-01 step 5: the temperature audit of the 2-RX (analysis/31_power/temperature_audit.py, temperature_audit.csv,
local_temperature.csv).

Every fitted BOM line has a row with its rated range, the source of the rating and the local temperature at both ends; a part
hand-checked from its datasheet per class (capacitor, resistor, bead and inductor, IC); the verdicts re-derived from the
numbers of the row; the local temperature against the thermal model's own file and its own board-rise function; the findings
that follow from the flags; the netlist dependency; and that the committed CSV files are what the model computes."""
import contextlib
import csv
import importlib
import json
import math
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "31_power"
AUDIT = HERE / "temperature_audit.csv"
LOCAL = HERE / "local_temperature.csv"
NAMES = ("netlist", "limits", "bucks", "regulators", "loads", "consumers", "currents", "vccint", "thermal", "temperature_audit")


@contextlib.contextmanager
def power_path():
    """The 31_power modules importable (and not shadowed by the same-named modules of other analyses) inside the block."""
    saved = {n: sys.modules.pop(n) for n in NAMES if n in sys.modules}
    saved_path = list(sys.path)
    sys.path.insert(0, str(ROOT / "tools"))
    sys.path.insert(0, str(HERE))
    try:
        yield
    finally:
        sys.path[:] = saved_path
        for n in NAMES:
            sys.modules.pop(n, None)
        sys.modules.update(saved)


@pytest.fixture(scope="module")
def ds():
    """analysis/31_power/datasheet.py: the datasheet constants, defined once with sheet and page (ana-12 step 6)."""
    with power_path():
        return importlib.import_module("datasheet")


@pytest.fixture(scope="module")
def ta():
    """(module, netlist): imported once; every call that imports lazily runs inside power_path()."""
    with power_path():
        mod = importlib.import_module("temperature_audit")
        nl = mod.N.read()
    return mod, nl


@pytest.fixture(scope="module")
def rows():
    with AUDIT.open() as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def by_ref(rows):
    out = {}
    for r in rows:
        for ref in r["line_refs"].split(";"):
            out[ref] = r
    return out


@pytest.fixture(scope="module")
def loc():
    with LOCAL.open() as f:
        return {r["refdes"]: r for r in csv.DictReader(f)}


def num(x):
    return float(x)


# ---- every fitted line has a row ----------------------------------------------------------------------------------
def test_every_fitted_bom_line_of_the_2rx_has_a_row(rows, ta):
    _, nl = ta
    with open(ROOT / "parts" / "final_parts.csv", newline="") as f:
        lines = [r for r in csv.DictReader(f) if r["board"] == "2rx" and r["fitted"] == "yes"]
    assert len(lines) == len(rows) == 91
    assert [r["line_refs"] for r in rows] == [r["refs"] for r in lines]
    assert all(r["board"] == "2-RX" for r in rows)
    for r in lines:
        for ref in r["refs"].split(";"):
            assert ref in nl.comps, ref                       # the line's refdes are parts of today's netlist
    # a DNP line is not a row
    assert not any(ref in {"R10", "R50", "R69", "C29"} for r in rows for ref in r["line_refs"].split(";"))


def test_every_row_has_a_rating_with_its_source_and_both_local_temperatures(rows):
    for r in rows:
        if r["class"] == "mechanical":
            assert r["rating_basis"] == "mechanical" and r["rated_min_c"] == "" and r["finding"] == ""
            continue
        assert r["rating_basis"] in ("datasheet", "jlc", "none"), r["line_refs"]
        if r["rating_basis"] == "none":
            assert "NO_RATING" in r["flags"] and r["rated_min_c"] == "" and "T3" in r["finding"]
        else:
            assert num(r["rated_min_c"]) < num(r["rated_max_c"]), r["line_refs"]
            assert r["rating_source"] and r["rating_note"], r["line_refs"]
            if r["rating_basis"] == "datasheet":
                assert int(r["rating_page"]) >= 1, r["line_refs"]          # a datasheet id with its page
            else:
                assert r["rating_source"].startswith("jlc:C"), r["line_refs"]      # a JLC attribute, marked as such
        assert num(r["t_local_min_c"]) <= num(r["t_local_typ_max_c"]) <= num(r["t_local_max_c"]), r["line_refs"]
        assert num(r["t_goal_min_c"]) < num(r["t_goal_max_c"])


def test_the_ratings_of_the_non_hand_checked_lines_come_from_a_sheet_or_say_jlc(rows):
    jlc = sorted(r["mpn"] for r in rows if r["rating_basis"] == "jlc")
    assert jlc == ["0402WGF1503TCE", "0402WGF2002TCE", "2.54-2*8PPin"]
    assert [r["mpn"] for r in rows if r["rating_basis"] == "none"] == ["BLM18KG221SN1D"]


# ---- hand checks per class, from the datasheets -----------------------------------------------------------------
def test_capacitor_x7r_x5r_c0g_classes_from_the_samsung_and_walsin_sheets(by_ref):
    # dk-cl05b104ko5nnnc p2: "X7R (From -55 C to 125 C, capacitance change within +-15 %)", 16 V; 12.6 V is the highest on C1's nets
    c = by_ref["C1"]
    assert (num(c["rated_min_c"]), num(c["rated_max_c"]), c["dielectric"], c["diel_change"]) == (-55, 125, "X7R", "+-15 %")
    assert (c["rating_source"], c["rating_page"]) == ("dk-cl05b104ko5nnnc", "2") and num(c["v_rated_v"]) == 16.0
    # dk-cl21a106kaynnne p2: X5R, -55 to 85 C, +-15 %; 25 V; its 0805 part has a DC-bias curve, no other capacitor has
    c = by_ref["C26"]
    assert (num(c["rated_min_c"]), num(c["rated_max_c"]), c["dielectric"]) == (-55, 85, "X5R") and num(c["v_rated_v"]) == 25.0
    assert c["dc_bias_curve_on_file"] == "yes" and by_ref["C1"]["dc_bias_curve_on_file"] == "no"
    assert num(c["v_applied_v"]) == pytest.approx(12.6) and num(c["v_ratio"]) == pytest.approx(12.6 / 25.0, abs=1e-3)   # on 12 V
    # dk-0402cg101j500nt p5: C0G, 0 +-30 ppm/C, -55 to 125 C; 50 V
    c = by_ref["C117"]
    assert (num(c["rated_min_c"]), num(c["rated_max_c"]), c["dielectric"], c["diel_change"]) == (-55, 125, "C0G", "0 +-30 ppm/C")
    assert (c["rating_source"], c["rating_page"]) == ("dk-0402cg101j500nt", "5")
    # a 10 V part on the 3V8 rail: 3.96 V is below the rating, a 25 V part on 12.6 V at half
    assert num(by_ref["C22"]["v_rated_v"]) == 10.0 and num(by_ref["C22"]["v_ratio"]) < 0.5
    assert all(num(r["v_ratio"]) < 1.0 for r in by_ref.values() if r["class"] == "capacitor")


def test_resistor_power_tcr_and_the_dividers_from_the_uniroyal_sheet(by_ref, loc):
    # dk-0402wgf1001tce: p4 1/16 W (0402) at 70 C, p5 -55 to 155 C and derating to zero at 155 C (figure 1), p6 TCR +-100 ppm/C
    # above 10 ohm, +-200 ppm/C from 1 to 10 ohm
    r = by_ref["R4"]
    assert (num(r["rated_min_c"]), num(r["rated_max_c"]), num(r["p_rated_70c_w"])) == (-55, 155, 0.0625)
    assert (r["rating_source"], r["rating_page"]) == ("dk-0402wgf1001tce", "5") and num(r["tcr_ppm"]) == 100
    t = num(r["t_local_typ_max_c"])
    assert num(r["p_rated_local_typ_w"]) == pytest.approx(0.0625 * (155 - t) / (155 - 70), abs=5e-5)    # t is printed to 0.1 C
    assert num(by_ref["R303"]["tcr_ppm"]) == 200 and num(by_ref["R303"]["p_rated_70c_w"]) == 0.1     # 2 ohm 0603, 1/10 W
    assert by_ref["R7"]["tcr_ppm"] == ""                                                                # a 0 ohm link has none
    # R25: 1 kohm from 12.6 V through D3 (Vf >= 1.8 V): (12.6 - 1.8)^2 / 1000 = 116.64 mW, 1.87 times 62.5 mW
    r = by_ref["R25"]
    assert num(r["p_applied_w"]) == pytest.approx((12.6 - 1.8) ** 2 / 1000, abs=1e-6)
    assert num(r["p_ratio_70c"]) == pytest.approx(0.11664 / 0.0625, abs=2e-3) and "POWER_OVER_RATING_70C" in r["flags"]
    # a divider: U17's R32 (68k) over R33 (100k) from 1.008 V... the supply is the 1V0 rail; the power is tiny
    assert num(by_ref["R32"]["p_applied_w"]) < 1e-5
    # TCR shift of the U17 feedback divider: 2 x 100 ppm x dT x Rt/(Rt + Rb), dT from 25 C to the line's hottest temperature
    r = by_ref["R32"]                                                              # a line of its own (68k)
    dt = max(num(r["t_local_max_c"]) - 25.0, 25.0 - 0.0)
    assert num(r["tcr_shift_pct"]) == pytest.approx(100 * 2 * 100e-6 * dt * 68 / (68 + 100), abs=2e-3)
    # RSET (R1) sets a current: the shift is TCR x dT, and R1 is named as such
    r = by_ref["R1"]
    dt = max(num(r["t_local_max_c"]) - 25.0, 25.0)
    assert "RSET" in r["tcr_sets"] and num(r["tcr_shift_pct"]) == pytest.approx(100 * 100e-6 * dt, abs=2e-3)
    # every regulator feedback divider, RSET, the LTC2292 MODE divider and the LNA enable resistors are named
    for ref in ("R32", "R33", "R34", "R35", "R36", "R37", "R43", "R44", "R45", "R46", "R47", "R48", "R306", "R307", "R1", "R91",
                "R92", "R22", "R23", "R71"):
        assert ref + ":" in by_ref[ref]["tcr_sets"], ref


def test_bead_and_inductor_current_rating_at_temperature(ta, by_ref, ds):
    mod, _ = ta
    # murata-blm18pg181sn1d p1/p4: 1500 mA at 85 C, 1000 mA at 125 C, linear: 1.25 A at 105 C
    assert mod.RATED_I["BLM18PG181SN1D"](105.0) == pytest.approx(1.25)
    assert mod.RATED_I["BLM18PG181SN1D"](70.0) == 1.5 and mod.RATED_I["BLM18PG181SN1D"](126.0) == 0.0
    # tdk-mpz2012s101a p1 graph: 4 A to 85 C, 2 A at 125 C: 3 A at 105 C
    assert mod.RATED_I["MPZ2012S101AT000"](105.0) == pytest.approx(3.0)
    # dk-lqw15an9n9j80d p6/p8: 1400 mA, 100 % to 85 C, 50 % at 125 C: 1.05 A at 105 C
    assert mod.RATED_I["LQW15AN9N9J80D"](105.0) == pytest.approx(1.05)
    # coilank p6/p1: Irms 2.32 A for a 40 C rise, rated to 125 C with the rise: at 105 C the rise allowed is 20 C, I x sqrt(20/40)
    assert mod.RATED_I["APS0650M330A"](105.0) == pytest.approx(ds.IND_IRMS * math.sqrt(0.5))
    assert mod.RATED_I["APS0650M330A"](85.0) == ds.IND_IRMS and mod.RATED_I["APS0650M330A"](125.0) == 0.0
    r = by_ref["FB11"]                                  # the 12 V bead: 4 A at 70 C against the 12 V current at the lowest supply
    i12 = json.loads((HERE / "sim" / "loads.json").read_text())["fb11"]["i12_max_at_min_supply_mA"] / 1000
    assert num(r["i_rated_70c_a"]) == ds.FB11_I_RATED and num(r["i_applied_a"]) == pytest.approx(i12, abs=0.001) and 1.0 < i12 < 1.2
    assert num(r["i_ratio_70c"]) == pytest.approx(num(r["i_applied_a"]) / ds.FB11_I_RATED, abs=1e-3)
    r = by_ref["L5"]                                    # the buck inductors: the DC load of the rails at 2.32 A
    assert num(r["i_rated_70c_a"]) == ds.IND_IRMS and num(r["i_applied_a"]) < ds.IND_IRMS
    r = by_ref["FB4"]
    assert r["flags"] == "NO_RATING;NO_CURRENT_RATING" and r["finding"] == "T3" and num(r["i_applied_a"]) == pytest.approx(0.65)


def test_ic_ranges_against_their_sheets(by_ref):
    expect = {"U1": (-40, 125, 35), "U8": (-40, 85, 2), "U14": (-40, 105, 2), "U30": (-40, 100, 3), "U45": (0, 70, 3),
              "U6": (-40, 85, 3), "U29": (-40, 85, 5), "U10": (-40, 85, 3), "U17": (-40, 150, 4), "U22": (-40, 125, 5),
              "U33": (-40, 85, 47), "U40": (-40, 85, 61)}
    for ref, (lo, hi, page) in expect.items():
        r = by_ref[ref]
        assert (num(r["rated_min_c"]), num(r["rated_max_c"]), int(r["rating_page"])) == (lo, hi, page), ref
    assert by_ref["U45"]["grade"].startswith("commercial") and "COMMERCIAL" in by_ref["U45"]["flags"] and "T2" in by_ref["U45"]["finding"]
    assert by_ref["U30"]["tj_limit_c"] == "100.0" and by_ref["U14"]["tj_limit_c"] == "170.0"
    y1 = by_ref["Y1"]
    assert (num(y1["rated_min_c"]), num(y1["rated_max_c"])) == (-10, 60) and "RATING_CONFLICT" in y1["flags"] \
        and y1["ambient_only_70c"] == "outside"


def test_verdicts_follow_from_the_numbers_of_the_row(rows):
    """Re-derived here: inside is rated_min <= 0 C (the switch-on) and the hottest temperature <= rated_max; a part of the hot list
    is also judged against its junction limit, so only the other lines are re-derived for the heated cases."""
    for r in rows:
        if r["class"] == "mechanical" or r["rating_basis"] == "none":
            continue
        lo, hi = num(r["rated_min_c"]), num(r["rated_max_c"])
        assert (r["ambient_only_70c"] == "inside") == (lo <= 0 and 70 <= hi), r["line_refs"]
        assert (r["ambient_only_goal"] == "inside") == (lo <= -40 and 85 <= hi), r["line_refs"]
        if not r["tj_limit_c"]:
            assert (r["typical_70c"] == "inside") == (lo <= 0 and num(r["t_local_typ_max_c"]) <= hi), r["line_refs"]
            assert (r["worst_70c"] == "inside") == (lo <= 0 and num(r["t_local_max_c"]) <= hi), r["line_refs"]
        if r["worst_70c"] == "inside":
            assert r["typical_70c"] == "inside"
    # 85 rated lines. History of the counts: at the fixed h = 10 W/m2K the worst case left none inside and the typical case 24;
    # with the computed open-air film coefficient (ana-01 audit, about 16 typical, 18 worst) the worst case leaves 5 and the
    # typical case 52 inside (read from the committed table, not asserted).
    # The counts are not pinned: they are recounted here from each row's own rated range and local temperature (a part with a
    # junction limit also needs its hottest local temperature, which is its junction, under that limit), so the film
    # coefficient or the powers moving changes the count and the test follows it; the row column must agree with the recount.
    rated = [r for r in rows if r["class"] != "mechanical" and r["rating_basis"] != "none"]
    assert len(rated) == 85                                    # the rated lines of the 2-RX BOM

    def inside(r, t_col):
        ok = num(r["rated_min_c"]) <= 0 and num(r[t_col]) <= num(r["rated_max_c"])
        if r["tj_limit_c"]:
            ok = ok and num(r[t_col]) <= num(r["tj_limit_c"])
        return ok

    for col, t_col in (("worst_70c", "t_local_max_c"), ("typical_70c", "t_local_typ_max_c")):
        by_row = [r["line_refs"] for r in rated if r[col] == "inside"]
        by_hand = [r["line_refs"] for r in rated if inside(r, t_col)]
        assert by_row == by_hand, (col, set(by_row) ^ set(by_hand))
    assert [r["mpn"] for r in rated if r["ambient_only_70c"] == "outside"] == ["ABM10-167-12.000MHZ-T3"]


# ---- local temperature ------------------------------------------------------------------------------------------
def test_local_temperature_has_every_refdes_and_the_columns_the_models_read(loc, ta):
    _, nl = ta
    assert set(loc) == set(nl.comps)
    r = next(iter(loc.values()))
    for c in ("refdes", "t_local_min_c", "t_local_max_c"):                         # what bucks.py and regulators.py read
        assert c in r
    for ref, v in loc.items():
        assert num(v["t_local_min_c"]) < num(v["t_local_typ_max_c"]) <= num(v["t_local_max_c"]) + 1e-9, ref
        assert num(v["t_local_min_c"]) == 0.0 <= num(v["t_local_typ_min_c"]), ref


def test_local_temperature_against_the_thermal_files(loc):
    tj = json.loads((HERE / "sim" / "thermal.json").read_text())
    # a hot part: ambient + its junction rise (self heating included) of the thermal model, worst case at 70 C; the minimum is the
    # ambient minimum plus the typical-case rise
    for ref in ("U14", "U8", "U30", "U39", "U22", "U19", "U21"):
        w = tj["cases"]["worst"]["by_ambient"]["required"][ref]["tj_c"]
        t = tj["cases"]["typ"]["by_ambient"]["required"][ref]["tj_c"]
        assert num(loc[ref]["t_local_max_c"]) == pytest.approx(w, abs=0.06), ref
        assert num(loc[ref]["t_local_typ_max_c"]) == pytest.approx(t, abs=0.06), ref
        assert num(loc[ref]["t_local_typ_min_c"]) == pytest.approx(0.0 + (t - 70.0), abs=0.06), ref
        assert num(loc[ref]["t_local_min_c"]) == 0.0, ref                # the cold corner is the ambient minimum, no heating
        assert loc[ref]["hot"] == "yes"
    # a part that is not in the hot list sits at least at the board average above the ambient and below the hottest plate
    avg_w = tj["cases"]["worst"]["board_avg_rise_c"]
    avg_t = tj["cases"]["typ"]["board_avg_rise_c"]
    plate_hot = max(v["t_plate_c"] for v in tj["cases"]["worst"]["by_ambient"]["required"].values())
    for ref, v in loc.items():
        if v["hot"] == "no":
            assert num(v["t_plate_worst_max_c"]) >= 70 + avg_w - 0.06, ref
            assert num(v["t_plate_typ_max_c"]) >= 70 + avg_t - 0.06, ref
            assert num(v["t_plate_worst_max_c"]) <= plate_hot + 1.0, ref
    # the goal columns are the same rises at -40 and 85 C
    for ref in ("C1", "U14"):
        assert num(loc[ref]["t_goal_max_c"]) - num(loc[ref]["t_local_max_c"]) == pytest.approx(85 - 70, abs=0.15)
        assert num(loc[ref]["t_local_min_c"]) - num(loc[ref]["t_goal_min_c"]) == pytest.approx(0 - (-40), abs=0.15)
        assert num(loc[ref]["t_local_typ_min_c"]) - num(loc[ref]["t_goal_typ_min_c"]) == pytest.approx(0 - (-40), abs=0.15)
        assert num(loc[ref]["t_goal_min_c"]) == -40.0


def test_local_temperature_of_a_cold_part_matches_the_plate_function_of_the_thermal_model(ta, loc):
    """The audit sums the plate couplings itself (memoised); the thermal model's own board_rise gives the same number."""
    mod, nl = ta
    with power_path():
        th = importlib.import_module("thermal")
        geom = json.loads(th.GEOM.read_text())
        pos = json.loads(mod.POS.read_text())["parts"]
        pws = th.part_powers()
        for case, pk, cu, key in (("typ", "typ", "typ", "t_plate_typ_max_c"), ("worst", "max", "worst", "t_plate_worst_max_c")):
            pl = th.Plate(geom, cu, th.h_case(pk))
            for ref in ("C1", "R25", "L5", "U45", "FB4", "Y1"):
                x, y = pos[ref]["x_mm"], pos[ref]["y_mm"]
                rise = pl.board_rise(pws[pk]["p_w"], pws[pk]["total_w"], x, y)
                assert num(loc[ref][key]) == pytest.approx(70.0 + rise, abs=0.06), (case, ref)


def test_positions_are_the_board_footprints(ta):
    mod, nl = ta
    pos = json.loads(mod.POS.read_text())["parts"]
    # the schematic is ahead of the board for the F1c/F4 changes: seven parts of the netlist are not on the board yet (R19 is, and
    # is no longer in the netlist); those take the board average only (no position, so no hot-spot coupling)
    assert sorted(r for r in nl.comps if r not in pos) == ["C308", "C309", "R306", "R307", "R308", "U50", "U51"]
    assert sorted(r for r in pos if r not in nl.comps) == ["R19"]
    xs = [p["x_mm"] for p in pos.values()]
    assert max(xs) - min(xs) < 120                                   # the board is 104 mm wide (thermal.json board_bbox_mm)


# ---- findings ---------------------------------------------------------------------------------------------------
def test_every_out_of_range_commercial_and_unrated_line_is_a_finding(rows):
    reg = {f["id"]: f for f in yaml.safe_load((ROOT / "analysis" / "30_requirements" / "findings_register.yaml").read_text())["findings"]}
    md = (ROOT / "docs" / "findings.md").read_text()
    for r in rows:
        flags = set(r["flags"].split(";")) - {""}
        if flags & {"OUT_AMBIENT", "OUT_TYP", "OUT_WORST"}:
            assert "T1" in r["finding"], r["line_refs"]
        if "COMMERCIAL" in flags:
            assert "T2" in r["finding"]
        if flags & {"NO_RATING", "NO_CURRENT_RATING"}:
            assert "T3" in r["finding"]
        if flags & {"RATING_CONFLICT", "RATING_FROM_JLC"}:
            assert "T4" in r["finding"]
        if flags & {"POWER_OVER_RATING_70C", "POWER_OVER_AT_TYP_LOCAL"}:
            assert "T5" in r["finding"]
        if "POWER_UNKNOWN" in flags:
            assert "T6" in r["finding"]
        for fid in filter(None, r["finding"].split(";")):
            assert fid in reg and reg[fid]["board"] == "2-RX" and "ana-01" in reg[fid]["answered_by"], fid
            assert f"| {fid} |" in md
    assert {f for r in rows for f in r["finding"].split(";") if f} == {"T1", "T2", "T3", "T4", "T5", "T6"}
    # R25 is one of the T5 lines, and the three lines below the 85 C of the goal ambient and the commercial part are named in T1/T2
    assert "R25" in reg["T5"]["evidence"] and "U45" in reg["T2"]["what"] and "FB4" in reg["T3"]["what"]


# ---- the netlist dependency --------------------------------------------------------------------------------------
def test_the_audit_depends_on_the_netlist_and_fails_when_it_differs(ta):
    mod, nl = ta
    assert mod.check_expected(nl) == []
    N = mod.N
    comps = {k: dict(v) for k, v in nl.comps.items()}
    comps["R25"]["value"] = "10k"
    assert any("R25" in m for m in mod.check_expected(N.Netlist(comps, nl.nets)))
    comps = {k: dict(v) for k, v in nl.comps.items()}
    comps["FB13"]["mpn"] = "BLM18KG121TN1D"
    assert any("FB13" in m for m in mod.check_expected(N.Netlist(comps, nl.nets)))
    nets = {n: [(r, p) for r, p in nodes if r != "FB13"] for n, nodes in nl.nets.items()}       # a bead removed from its nets
    assert any("FB13" in m for m in mod.check_expected(N.Netlist(nl.comps, nets)))
    comps = {k: dict(v) for k, v in nl.comps.items()}
    del comps["R306"]
    assert any("R306" in m for m in mod.check_expected(N.Netlist(comps, nl.nets)))


# ---- the files are what the model computes -------------------------------------------------------------------------
def test_committed_csv_files_are_what_the_model_computes(ta):
    mod, _ = ta
    with power_path():
        rows, loc = mod.build()
        assert mod._csv(mod.AUDIT_COLS, rows) == AUDIT.read_text()
        assert mod._csv(mod.LOCAL_COLS, loc) == LOCAL.read_text()


def test_the_bucks_and_regulators_read_local_temperature_csv():
    for name in ("bucks.json", "regulators.json"):
        d = json.loads((HERE / "sim" / name).read_text())
        assert d["local_temperature"].startswith("local_temperature.csv"), name
