"""ana-12 step 3: the rail-voltage table (analysis/31_power/rail_voltage.py).

The rail corners are re-worked here from the datasheet figures and the netlist's divider values with the formulas written out
again (not read from the module); the datasheet ranges of the parts the findings rest on are typed here from the sheets; the
verdict logic is tried on made-up numbers; the committed data and CSV are the module's output; each crossing has its register
row and the numbers in the row are the table's.
"""
import copy
import csv
import importlib
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "31_power"
NAMES = ("netlist", "consumers", "limits", "bucks", "regulators", "rail_voltage")


@pytest.fixture(scope="module")
def rv():
    saved = {n: sys.modules.pop(n) for n in NAMES if n in sys.modules}
    sys.path.insert(0, str(HERE))
    try:
        mod = importlib.import_module("rail_voltage")
        nl = importlib.import_module("netlist")
    finally:
        sys.path.remove(str(HERE))
        for n in NAMES:
            sys.modules.pop(n, None)
        sys.modules.update(saved)
    mod.NL = nl.read()
    return mod


@pytest.fixture(scope="module")
def data(rv):
    return rv.evaluate(rv.NL)


def _row(data, ref, rail=None, what=None):
    hit = [r for r in data["rows"] if r["ref"] == ref and (rail is None or r["rail"] == rail) and (what is None or what in r["what"])]
    assert len(hit) == 1, (ref, rail, what, [(r["rail"], r["what"]) for r in hit])
    return hit[0]


# ---- the netlist and the table ----------------------------------------------------------------------------------
def test_the_table_matches_the_netlist_and_covers_every_ic_on_every_rail(rv):
    assert rv.check_expected(rv.NL) == []


def test_the_check_fails_when_a_part_has_no_row_or_a_pin_is_off_the_rail(rv, monkeypatch):
    monkeypatch.setattr(rv, "ROWS", [r for r in rv.ROWS if r["ref"] != "U29"])
    bad = rv.check_expected(rv.NL)
    assert any("U29" in b and "no row" in b for b in bad), bad
    monkeypatch.undo()
    wrong = [dict(r, pins=["99"]) if r["ref"] == "U40" else r for r in rv.ROWS]
    monkeypatch.setattr(rv, "ROWS", wrong)
    assert any("U40 pin 99" in b for b in rv.check_expected(rv.NL))


def test_every_row_has_a_sheet_and_page_for_its_range_and_its_absolute_maximum(data):
    for r in data["rows"]:
        sheet, page, text = r["rec"]["src"]
        assert sheet.endswith("-datasheet") and isinstance(page, int) and page >= 1 and text, r["ref"]
        if r["abs"]["max"] is not None:
            sheet, page, text = r["abs"]["src"]
            assert sheet.endswith("-datasheet") and isinstance(page, int) and page >= 1 and text, r["ref"]
            assert r["abs"]["max"] >= r["rec"]["max"], r["ref"]


def test_every_rail_is_covered_with_its_part_list(data):
    by = {}
    for r in data["rows"]:
        by.setdefault(r["rail"], set()).add(r["ref"])
    assert set(by) == set(data["rails"])
    # the parts named in the step: the FPGA's three supplies, the PLL and IF amplifier, the mixer and PA, the LNAs and gain
    # blocks, and the input of U22
    assert {"U30"} <= by["1V0"] and {"U30"} <= by["1V8"] and {"U30", "U8", "U33", "U40"} <= by["3V3D"]
    assert {"U1", "U45"} == by["3V3A"]
    assert {"U29", "U14", "U1"} == by["5V"]
    assert {"U9", "U13", "U10", "U11", "U16"} == by["3V0"]
    assert "U22" in by["5V6"] and {"U20", "U39", "U23", "U24", "U25"} <= by["3V8"]


# ---- the datasheet figures the findings rest on (typed from the sheets) -----------------------------------------
DS = {  # (rail, ref, what): (recommended min, max, absolute max, rec page)
    ("5V", "U29", "mixer"): (4.75, 5.25, 5.5, 3),            # adi-adl5802-datasheet p3 power interface; p5 Table 2
    ("5V", "U14", "PA"): (3.15, 5.5, 6.0, 2),                # qorvo-qpa9501-datasheet p2
    ("3V3A", "U1", "AVDD"): (2.7, 3.3, 4.0, 4),              # adi-adf4158-datasheet p4, p7 (VDD to GND +4 V)
    ("3V3A", "U45", "LT6232"): (3.0, 12.6, 12.6, 1),         # adi-lt6232-datasheet p1, p2
    ("1V8", "U30", "VCCAUX"): (1.71, 1.89, 2.0, 2),          # amd-ds181-artix7-datasheet Table 2 p2, Table 1 p1
    ("1V0", "U30", "VCCINT"): (0.95, 1.05, 1.1, 2),          # same sheet, -1 device
    ("3V3D", "U30", "VCCO"): (1.14, 3.465, 3.6, 2),
    ("3V0", "U9", "TRF37A73"): (3.0, 3.45, 3.6, 4),          # ti-trf37a73-datasheet p4
    ("3V0", "U10", "HMC431"): (2.75, 3.25, 3.5, 3),          # adi-hmc431lp4-datasheet p3
    ("5V6", "U22", "LD39200"): (1.25, 6.0, 7.0, 6),          # st-ld39200-datasheet Table 5 p6, Table 3 p5
    ("3V8", "U23", "LD39200"): (1.25, 6.0, 7.0, 6),
    ("3V8", "U20", "LP5907"): (2.2, 5.5, 6.0, 4),            # ti-lp5907-datasheet p4
    ("12V", "U21", "TPS7A4901"): (3.0, 35.0, 36.0, 5),       # ti-tps7a49-datasheet p5
    ("12V", "U17", "LMR51420"): (4.5, 36.0, 38.0, 4),        # ti-lmr51420-datasheet p4
    ("3V3D", "U33", "VCCIO"): (2.97, 3.63, 4.0, 47),         # ftdi-ft2232h-datasheet p47
    ("3V3D", "U40", "W25Q128JV"): (2.7, 3.6, 4.6, 61),       # winbond-w25q128jv-datasheet p61
}


@pytest.mark.parametrize("key", list(DS))
def test_the_ranges_are_the_datasheet_figures(data, key):
    rail, ref, what = key
    lo, hi, ab, page = DS[key]
    r = _row(data, ref, rail, what if what in ("VCCAUX", "VCCINT", "VCCO", "VCCIO", "AVDD") else None)
    assert (r["rec"]["min"], r["rec"]["max"], r["abs"]["max"], r["rec"]["src"][1]) == (lo, hi, ab, page)


# ---- the rail corners, worked again --------------------------------------------------------------------------------
def _div(rt, rb, vref, tol_ref, tol_r, tcr, dt, i_fb, which):
    """Output of a divider-set regulator at one corner: the formulas written here (reference, divider tolerance, drift from
    25 C by dt kelvin, feedback current), the datasheet reference and tolerance given."""
    s = -1 if which == "min" else 1
    rt_s = rt * (1 + s * tol_r) * (1 + s * tcr * dt)
    rb_s = rb * (1 - s * tol_r) * (1 - s * tcr * dt)
    return vref * (1 + s * tol_ref) * (1 + rt_s / rb_s) + s * i_fb * rt_s


def test_typical_outputs_are_the_dividers_and_the_datasheet_references(data):
    # LD39200 VADJ 0.5 V (st p6); dividers R43/R44 18k/2k, R45/R46 49.9k/18.7k, R47/R48 18.7k/3.3k (the netlist values)
    assert data["rails"]["5V"]["typ"] == pytest.approx(0.5 * (1 + 18 / 2))
    assert data["rails"]["1V8"]["typ"] == pytest.approx(0.5 * (1 + 49.9 / 18.7))
    assert data["rails"]["3V3A"]["typ"] == pytest.approx(0.5 * (1 + 18.7 / 3.3))
    assert data["rails"]["3V0"]["typ"] == 3.0 and data["rails"]["3V3D"]["typ"] == 3.3
    assert data["rails"]["1V0"]["typ"] == pytest.approx(0.6 * (1 + 68 / 100))      # LMR51420 Vfb 0.6 V (p5), R32/R33
    assert data["rails"]["3V8"]["typ"] == pytest.approx(0.6 * (1 + 100 / 18.7))
    assert data["rails"]["5V6"]["typ"] == pytest.approx(0.6 * (1 + 100 / 12))


def test_ambient_corners_of_the_linear_regulators_by_the_formula_written_here(data):
    # ambient case: the divider at 0 and 70 C, so at most 45 K from 25 C; reference +-2 %, resistors +-1 %, 100 ppm/C, IADJ 100 nA
    for rail, (rt, rb) in {"5V": (18e3, 2e3), "1V8": (49.9e3, 18.7e3), "3V3A": (18.7e3, 3.3e3)}.items():
        hi = _div(rt, rb, 0.5, 0.02, 0.01, 100e-6, 45, 100e-9, "max")
        lo = _div(rt, rb, 0.5, 0.02, 0.01, 100e-6, 45, 100e-9, "min")
        c = data["rails"][rail]["cases"]["ambient"]
        assert c["max"] == pytest.approx(hi, abs=1e-6), rail
        assert c["set_min"] == pytest.approx(lo, abs=1e-6), rail


def test_a_regulator_out_of_regulation_gives_its_input_less_the_dropout(data):
    # U22 in the worst-case board case: Vin_min 5.2940 V (the 5V6 buck, less half its ripple) and 250 mV maximum dropout
    # (st-ld39200 p6 Table 5): the unit with the highest set point gives about 5.044 V, above the lowest set-point corner, so the
    # low end of the rail stays the set-point minimum; the dropout figure is carried in the case
    c = data["rails"]["5V"]["cases"]["local_worst"]
    assert c["dropout_output"] == pytest.approx(data["rails"]["5V6"]["cases"]["local_worst"]["min"] - 0.250, abs=1e-6)
    assert c["margin_v"] < 0
    assert c["min"] == pytest.approx(min(c["set_min"], c["dropout_output"]))


def test_a_dropout_output_below_the_set_point_minimum_is_the_low_end(rv):
    regs = json.loads((HERE / "sim" / "regulators.json").read_text())
    bucks = json.loads((HERE / "sim" / "bucks.json").read_text())
    regs["regulators"]["U22"]["headroom"]["cases"]["local_worst"]["dropout_output_v"] = 4.5
    rc = rv.rail_corners("5V", bucks, regs)
    assert rc["cases"]["local_worst"]["min"] == 4.5 and rc["cases"]["local_worst"]["min_is_dropout"]
    assert not rc["cases"]["ambient"]["min_is_dropout"]


def test_each_case_is_at_least_as_wide_as_the_one_before(data):
    for n, rc in data["rails"].items():
        if rc["kind"] == "input":
            continue
        a, t, w = (rc["cases"][c] for c in ("ambient", "local_typ", "local_worst"))
        assert w["max"] >= t["max"] - 1e-9 >= a["max"] - 2e-9, n
        assert w["min"] <= t["min"] + 1e-9 <= a["min"] + 2e-9, n


# ---- the bead drop -------------------------------------------------------------------------------------------------
def test_the_bead_drop_is_the_sheets_maximum_resistance_times_the_maximum_current(rv, data):
    # murata p1: BLM18PG181SN1D 0.18 ohm max; the mixer draws 300 mA max (adi-adl5802 p3): 54 mV; the TRF37A73 65 mA: 11.7 mV
    assert rv.bead_drop("FB13")[0] == pytest.approx(0.18 * 0.300)
    assert rv.bead_drop("FB5")[0] == pytest.approx(0.18 * 0.065)
    assert rv.bead_drop("FB12")[0] == pytest.approx(0.18 * 0.060)           # FT2232H Iccphy 60 mA max (p49)
    assert rv.bead_drop("FB4")[0] == 0.0                                    # no sheet on file: not corrected
    r = _row(data, "U29")
    c = r["cases"]["local_worst"]
    assert c["min_pin"] == pytest.approx(c["min"] - 0.054) and c["max"] == data["rails"]["5V"]["cases"]["local_worst"]["max"]


# ---- the verdicts --------------------------------------------------------------------------------------------------
SPEC = dict(rec_lo=2.7, rec_hi=3.3, abs_hi=4.0, abs_lo=None)


@pytest.mark.parametrize("lo,hi,want", [
    (3.0, 3.2, "inside"), (2.7, 3.3, "inside"), (3.0, 3.31, "above the recommended maximum"),
    (2.69, 3.2, "below the recommended minimum"), (2.6, 3.4, "above the recommended maximum; below the recommended minimum"),
    (3.0, 4.01, "above the absolute maximum; above the recommended maximum")])
def test_verdict_logic(rv, lo, hi, want):
    assert rv.verdict(lo, hi, SPEC) == want


# ---- the crossings and the register --------------------------------------------------------------------------------
def test_each_crossing_is_in_the_data_with_its_case_and_the_margin_is_the_difference(data):
    for r in data["rows"]:
        for c, x in r["cases"].items():
            assert x["margin_hi"] == pytest.approx(r["rec"]["max"] - x["max"])
            assert x["margin_lo"] == pytest.approx(x["min_pin"] - r["rec"]["min"])
            crossed = (x["margin_hi"] < -1e-12 or x["margin_lo"] < -1e-12 or (x["margin_abs"] is not None and x["margin_abs"] < -1e-12))
            assert crossed == (x["verdict"] != "inside"), (r["ref"], c)
        assert (r["verdict"] != "inside") == bool(r["crossed_in"])
    assert {c["ref"] for c in data["crossings"]} == {r["ref"] for r in data["rows"] if r["verdict"] != "inside"}


def test_a_regulator_with_a_crossing_has_a_register_row_with_the_tables_numbers(data):
    reg = {f["id"]: f for f in yaml.safe_load((ROOT / "analysis/30_requirements/findings_register.yaml").read_text())["findings"]}
    sources = {data["rails"][c["rail"]]["source"] for c in data["crossings"]}
    rows = [reg[i] for i in ("P14", "P15", "P16", "P17")]
    for src in sources:
        hit = [f for f in rows if src in f["what"] + f["evidence"]]
        assert hit, f"{src} makes a rail with a range crossing and has no row P14 to P17"
    for c in data["crossings"]:
        rc = data["rails"][c["rail"]]["cases"]["local_worst"]
        row = next(f for f in rows if data["rails"][c["rail"]]["source"] in f["evidence"] + f["what"])
        assert f"{rc['min']:.3f}" in row["evidence"] and f"{rc['max']:.3f}" in row["evidence"], (c["ref"], row["id"])
    assert all(f["status"] == "open" and f["severity"] == "B" and "ana-12" in f["evidence"] for f in rows)


def test_the_load_ranges_of_regulators_py_are_the_rows_of_this_table(rv, data):
    """regulators.LOAD_RANGES (what a regulator that drops out gives its loads) and ROWS are two lists of the same sheet figures:
    they agree until step 6 makes it one."""
    saved = {n: sys.modules.pop(n) for n in NAMES if n in sys.modules}
    sys.path.insert(0, str(HERE))
    try:
        reg = importlib.import_module("regulators")
        for reg_ref, parts in reg.LOAD_RANGES.items():
            for part, vmin, _vmax, sheet, page, _text in parts:
                ref = part.split()[0]
                rail = {"U22": "5V", "U24": "3V3A"}[reg_ref]
                hit = [r for r in data["rows"] if r["ref"] == ref and r["rail"] == rail]
                assert hit, (reg_ref, part)
                assert hit[0]["rec"]["min"] == vmin and hit[0]["rec"]["src"][0] == sheet, (reg_ref, part)
                assert hit[0]["rec"]["src"][1] == page or ref == "U45", (reg_ref, part)   # the LT6232 minimum is also on p4
    finally:
        sys.path.remove(str(HERE))
        for n in NAMES:
            sys.modules.pop(n, None)
        sys.modules.update(saved)


# ---- the committed output ------------------------------------------------------------------------------------------
def test_the_committed_json_and_csv_are_the_modules_output(rv, data):
    committed = json.loads((HERE / "sim" / "rail_voltage.json").read_text())
    assert committed == json.loads(json.dumps(data, default=str)), "sim/rail_voltage.json is stale: run rail_voltage.py"
    with (HERE / "rail_voltage.csv").open() as f:
        have = list(csv.DictReader(f))
    want = list(rv.csv_rows(data))
    assert have == [{k: str(v) for k, v in w.items()} for w in want]
    assert len(have) == len(data["rows"]) == len(rv.ROWS)


def test_the_module_check_passes_and_fails_on_a_bad_table(rv, data):
    assert rv.check(data, rv.NL)
    bad = copy.deepcopy(data)
    bad["rows"][0]["rec"]["src"][1] = "p4"
    with pytest.raises(AssertionError):
        rv.check(bad, rv.NL)
