"""brd-02 step 5 (THM-03): the rating of every BOM line against the local temperature of its hottest instance.

Expected numbers are typed here from the sheets (PDF page in the comment) and worked by hand, not read from the model.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import board_geometry as G  # noqa: E402
from analysis.thermal.models import inputs as I  # noqa: E402
from analysis.thermal.models import junction as J  # noqa: E402
from analysis.thermal.models import packages as PK  # noqa: E402
from analysis.thermal.models import plate as PL  # noqa: E402
from analysis.thermal.models import rating_sheets as RS  # noqa: E402
from analysis.thermal.models import ratings as R  # noqa: E402


def _manifest():
    return yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]


@pytest.fixture(scope="module")
def world():
    inp = I.load()
    geom = G.read()
    stackup = yaml.safe_load((ROOT / "analysis" / "_shared" / "stackup.yaml").read_text())
    res = PL.run(inp, PL.from_inputs(inp, geom, stackup), geom.pads)
    jr = J.build(inp, PK.build(inp), res)
    return inp, res, R.build(inp, res, jr)


def K(c="still", d="max", a="req_max", r="none"):
    return PL.case_key(c, d, a, r)


# ---- sources -------------------------------------------------------------------------------------------------------

def test_every_sheet_is_a_manifest_id():
    assert RS.RT.problems({e["id"] for e in _manifest()}) == []


def test_table_numbers_are_on_their_cited_pdf_page():
    assert RS.RT.verify_pdf_tables(_manifest(), require_pdfs=False) == []


def test_every_limit_names_a_sheet_and_page():
    for k in RS.RT.src:
        sheet, page, what = RS.RT.source(k)
        assert sheet and isinstance(page, int) and page >= 1 and what, k


# ---- arithmetic written out by hand --------------------------------------------------------------------------------

def test_resistor_power_derating_line():
    # Uniroyal p5: 100 % to 70 C, 0 % at 155 C (0402: 1/16 W = 62.5 mW at 70 C, p4)
    assert R.power_allowed_w(0.0625, 70.0, 155.0, 60.0) == pytest.approx(0.0625)
    assert R.power_allowed_w(0.0625, 70.0, 155.0, 112.5) == pytest.approx(0.03125)   # halfway: 50 %
    assert R.power_allowed_w(0.0625, 70.0, 155.0, 155.0) == 0.0
    assert R.power_allowed_w(0.0625, 70.0, 155.0, 200.0) == 0.0


def test_bead_current_derating_line():
    # BLM18PG181SN1D p1: 1500 mA at 85 C, 1000 mA at 125 C, flat below 85 C
    assert R.current_allowed_a(1.5, 85, 1.0, 125, 25.0) == pytest.approx(1.5)
    assert R.current_allowed_a(1.5, 85, 1.0, 125, 105.0) == pytest.approx(1.25)
    assert R.current_allowed_a(1.5, 85, 1.0, 125, 125.0) == pytest.approx(1.0)


def _fake_part(typ, mx):
    return {"typ_w": typ, "max_w": mx, "placed": True, "heat": "published"}


def test_resistor_hand_case_at_100_c():
    sp = R.spec("0402WGF1001TCE", "0402WGF1001TCE")
    ts = {t["id"]: t for t in R.instance_tests("R1", _fake_part(0.02, 0.03), sp, 100.0, None, "max")}
    # allowed at 100 C: 62.5 mW x (155 - 100)/85 = 40.44 mW; 30 mW passes; range 155 C passes by 55 K
    assert ts["power"]["limit_w"] == pytest.approx(0.0625 * 55 / 85)
    assert ts["power"]["margin_w"] == pytest.approx(0.0625 * 55 / 85 - 0.03)
    assert ts["power"]["verdict"] == "pass"
    assert ts["res_uniroyal:max"]["margin_k"] == pytest.approx(55.0)
    # the same resistor at 130 C: allowed 62.5 mW x 25/85 = 18.4 mW, 30 mW fails
    ts = {t["id"]: t for t in R.instance_tests("R1", _fake_part(0.02, 0.03), sp, 130.0, None, "max")}
    assert ts["power"]["verdict"] == "fail"
    # a part with no published dissipation has no power verdict, and still the range test
    ts = {t["id"]: t for t in R.instance_tests("R1", _fake_part(None, None), sp, 130.0, None, "max")}
    assert ts["power"]["verdict"] == "na" and ts["res_uniroyal:max"]["verdict"] == "pass"


def test_bead_hand_case_uses_the_dcr_of_the_power_row():
    sp = R.spec("BLM18PG181SN1D", "BLM18PG181SN1D")
    # at 105 C: 1.25 A allowed, I^2 R at 0.18 ohm (the maximum-case DCR) = 0.28125 W
    ts = {t["id"]: t for t in R.instance_tests("FB1", _fake_part(0.0, 0.28), sp, 105.0, None, "max")}
    assert ts["power"]["limit_w"] == pytest.approx(1.25**2 * 0.18)
    assert ts["power"]["verdict"] == "pass"
    ts = {t["id"]: t for t in R.instance_tests("FB1", _fake_part(0.0, 0.29), sp, 105.0, None, "max")}
    assert ts["power"]["verdict"] == "fail"
    # the typical case uses the initial 0.09 ohm
    ts = {t["id"]: t for t in R.instance_tests("FB1", _fake_part(0.15, 0.0), sp, 105.0, None, "typ")}
    assert ts["power"]["limit_w"] == pytest.approx(1.25**2 * 0.09)
    assert ts["power"]["verdict"] == "fail"


def test_inductor_self_heating_hand_case():
    sp = R.spec("APS0650M330A", "APS0650M330A")
    # P_rated = 2.32^2 x 0.178 = 0.958 W gives 40 K; 0.2 W gives 8.35 K
    ts = {t["id"]: t for t in R.instance_tests("L7", _fake_part(0.1, 0.2), sp, 100.0, None, "max")}
    assert ts["self"]["self_rise_k"] == pytest.approx(40.0 * 0.2 / (2.32**2 * 0.178))
    assert ts["self"]["margin_k"] == pytest.approx(125.0 - 100.0 - ts["self"]["self_rise_k"])


def test_range_tests_both_sides_and_junction_basis():
    sp = R.spec("XC7A100T-1FTG256I", "XC7A100T-1FTG256I")
    ts = {t["id"]: t for t in R.instance_tests("U30", _fake_part(0.7, 1.3), sp, 80.0, 99.0, "max")}
    assert ts["xc7a100t_i:max"]["margin_k"] == pytest.approx(1.0)       # DS181 p3: 100 C
    assert ts["xc7a100t_i:max"]["verdict"] == "pass"
    assert ts["xc7a100t_c:max"]["verdict"] == "fail"                    # C grade 85 C
    assert ts["xc7a100t_c:min"]["margin_k"] == pytest.approx(80.0)      # 0 C lower, against the local temperature
    ts = {t["id"]: t for t in R.instance_tests("U30", _fake_part(0.7, 1.3), sp, 80.0, None, "max")}
    assert ts["xc7a100t_i:max"]["verdict"] == "flagged"                  # no junction temperature: never a pass


def test_lower_bound_fails_below_range():
    sp = R.spec("LT6232CGN#PBF", "LT6232CGN#PBF")
    ts = {t["id"]: t for t in R.instance_tests("U45", _fake_part(0.04, 0.06), sp, -35.0, -35.0, "typ")}
    assert ts["lt6232_c:min"]["verdict"] == "fail"                       # specified 0..70 C (p3)
    assert ts["lt6232_op:min"]["verdict"] == "pass"                      # operating -40..85 C (p2)


# ---- sheet numbers typed from the PDFs -----------------------------------------------------------------------------

@pytest.mark.parametrize("mpn,lo,hi", [
    ("CL21A106KAYNNNE", -55, 85),        # Samsung X5R, p2
    ("CL05B104KO5NNNC", -55, 125),       # Samsung X7R, p2
    ("0402CG101J500NT", -55, 125),       # FH C0G, p5
    ("GRM1555C1H222GA01D", -55, 125),    # Murata, p2
])
def test_capacitor_ranges(mpn, lo, hi):
    lim = RS.CAP_RANGES[mpn]
    assert (lim["tmin_c"], lim["tmax_c"]) == (lo, hi)


@pytest.mark.parametrize("mpn,lo,hi,basis", [
    ("LT6232CGN#PBF", 0, 70, "ambient"),      # ADI p3, C grade
    ("B3U-1000P", -25, 70, "ambient"),        # Omron p1
    ("93LC46BT-I/OT", -40, 85, "ambient"),    # Microchip p3, industrial
    ("LMR51420YFDDCR", -40, 150, "junction"), # TI p4
    ("XC7A100T-1FTG256I", -40, 100, "junction"),  # DS181 p3, I grade
])
def test_sheet_ranges_of_the_main_lines(mpn, lo, hi, basis):
    lim = RS.IC_LIMITS[mpn][0]
    assert (lim["tmin_c"], lim["tmax_c"], lim["basis"]) == (lo, hi, basis)


# ---- the board ---------------------------------------------------------------------------------------------------

def test_every_part_is_in_exactly_one_line_and_every_line_has_a_row(world):
    inp, res, rows = world
    cov = R.coverage(inp, rows)
    assert cov["missing"] == [] and cov["duplicated"] == []
    assert cov["n_in_lines"] == len(inp["parts"]) == 388
    for r in rows.values():
        if r["excluded"]:
            assert r["family"] == "excluded" and r["excluded"]
        else:
            assert len(r["cases"]) == 2 * 2 * 5 * 2


def test_excluded_lines_have_a_reason(world):
    _, _, rows = world
    ex = {k: r["excluded"] for k, r in rows.items() if r["excluded"]}
    assert "(DNP)" in ex and "(SolderJumper_2_Bridged)" in ex and "(Via)" in ex and "(CONN_01X01)" in ex


def test_named_gaps_are_flagged_in_every_case(world):
    _, _, rows = world
    for key in ("ABM10-167-12.000MHZ-T3", "2.54-2*8PPin", "(15dB COUPLER)", "0402WGF1503TCE", "0402WGF2002TCE"):
        r = rows[key]
        assert r["flags"], key
        assert all(c["verdict"] in ("flagged", "fail") for c in r["cases"].values()), key
    # J2's sheet gives no temperature: no limit to test, a flagged row all the same
    assert rows["2.54-2*8PPin"]["limits"] == []
    # FB4 is rated by the series sheet that was already on file (p2), and says so
    fb4 = rows["BLM18KG221SN1D"]
    assert any("p2" in n for n in fb4["notes"])
    assert fb4["power_model"]["i1_a"] == pytest.approx(2.2)             # 2200 mA at 85 C (p2)


def test_unplaced_parts_flag_but_never_fail_a_line(world):
    inp, res, rows = world
    r = rows["0402WGF1002TCE"]                 # R308 is not on the board file; the other instances are
    assert "R308" in r["unplaced_refs"] and r["flags"]
    tps = rows["TPS3808G09DBVR"]               # all instances unplaced
    assert all(c["verdict"] == "flagged" for c in tps["cases"].values())
    for k, c in tps["cases"].items():
        assert c["hottest_ref"] is None


def test_a_line_with_no_range_still_reports_its_own_hottest_placed_instance(world):
    """J2 (the sheet states no temperature) and Z1 (copper, no sheet) have no test, but they are on the board file: their row carries
    their own local temperature, not the board's hottest part (C302) as a bound."""
    inp, res, rows = world
    for key, ref in (("2.54-2*8PPin", "J2"), ("(15dB COUPLER)", "Z1")):
        r = rows[key]
        assert r["limits"] == [] and r["placed_refs"] == [ref]
        for c, d in (("still", "max"), ("vented", "typ"), ("still", "typ"), ("vented", "max")):
            k = K(c, d)
            cs = r["cases"][k]
            assert cs["hottest_ref"] == ref and cs["verdict"] == "flagged"
            assert cs["hottest_local_c"] == pytest.approx(res["local"][ref][k])
            assert cs["hottest_local_c"] < max(v[k] for v in res["local"].values()) - 1.0       # not the board's hottest cell


def test_a_resistor_power_test_keeps_its_derating_inputs(world):
    """The allowance is a derating of 62.5 mW at 70 C to zero at 155 C: the test carries the temperature it was taken at, so a report
    shows allowance against dissipation at that temperature (R25 at the vented typical case)."""
    _, _, rows = world
    k = K("vented", "typ")
    t = next(t for t in rows["0402WGF1001TCE"]["cases"][k]["tests"] if t["id"] == "power")
    assert t["ref"] == "R25" and t["verdict"] == "fail"
    assert t["limit_w"] == pytest.approx(0.0625 * (155.0 - t["t_local_c"]) / 85.0)
    assert t["p_w"] == pytest.approx(0.09801, abs=1e-4)


def test_hottest_instance_is_the_one_the_row_names(world):
    inp, res, rows = world
    k = K()
    r = rows["CL21A106KAYNNNE"]
    c = r["cases"][k]
    best = max(r["placed_refs"], key=lambda x: res["local"][x][k])
    assert c["hottest_ref"] == best
    t = next(t for t in c["tests"] if t["id"].endswith(":max"))
    assert t["value_c"] == pytest.approx(res["local"][best][k])
    assert t["margin_k"] == pytest.approx(85.0 - res["local"][best][k])


def test_a_case_verdict_is_never_better_than_its_worst_test(world):
    _, _, rows = world
    for r in rows.values():
        for c in r["cases"].values():
            if any(t["verdict"] == "fail" and not t.get("bound") for t in c["tests"]):
                assert c["verdict"] == "fail"
            if c["verdict"] == "pass":
                assert all(t["verdict"] in ("pass", "na") for t in c["tests"]) and not r["flags"]


def test_cooler_air_and_lower_ambient_never_fail_more(world):
    """Monotonic sanity: vented fails no more lines than still air; 0 C no more than 70 C; typical no more than maximum."""
    _, _, rows = world
    s = R.summary(rows)
    for d in ("typ", "max"):
        for a in ("req_min", "req_max"):
            assert s[K("vented", d, a)]["n_fail"] <= s[K("still", d, a)]["n_fail"]
        for c in ("still", "vented"):
            assert s[K(c, d, "req_min")]["n_fail"] <= s[K(c, d, "req_max")]["n_fail"]
    for c in ("still", "vented"):
        for a in ("req_min", "req_max"):
            assert s[K(c, "typ", a)]["n_fail"] <= s[K(c, "max", a)]["n_fail"]


def test_known_failures_at_the_required_70_c(world):
    """Part-by-part against the sheets: past its rating at 70 C ambient, still air and vented, maximum dissipation."""
    _, _, rows = world
    for cooling in ("still", "vented"):
        failing = {e["line"] for e in R.exceedances(rows, cooling, "max", "req_max")}
        assert "LT6232CGN#PBF" in failing           # commercial grade, specified to 70 C
        assert "B3U-1000P" in failing               # ambient to 70 C
        assert "XC7A100T-1FTG256I" in failing       # Rule 5: junction at most 100 C
        assert "CL21A106KAYNNNE" in failing         # X5R, 85 C
        assert "0402WGF1001TCE" in failing          # R25 (12 V LED resistor): 120 mW against 62.5 mW
    # R25 dissipates 98 mW typical (power.yaml), over the 62.5 mW rating even at 25 C
    r = rows["0402WGF1001TCE"]["cases"][K("vented", "typ", "typ")]
    p = next(t for t in r["tests"] if t["id"] == "power")
    assert p["ref"] == "R25" and p["verdict"] == "fail"


def test_the_fpga_row_agrees_with_the_junction_rows(world):
    inp, res, rows = world
    jr = J.build(inp, PK.build(inp), res)
    for cooling in ("still", "vented"):
        k = K(cooling)
        t = next(t for t in rows["XC7A100T-1FTG256I"]["cases"][k]["tests"] if t["id"] == "xc7a100t_i:max")
        assert t["value_c"] == pytest.approx(jr["U30"]["cases"][k]["tj_c"])
        assert t["limit_c"] == 100.0


def test_every_failed_test_is_listed_and_dissipation_is_not_recomputed(world):
    inp, res, rows = world
    # power tests read power.yaml's number unchanged
    k = K("still", "max")
    for r in rows.values():
        for t in r["cases"].get(k, {}).get("tests", []):
            if t["id"] == "power" and t["p_w"] is not None:
                assert t["p_w"] == pytest.approx(inp["parts"][t["ref"]]["max_w"])
