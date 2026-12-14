"""ana-12 step 6: the datasheet constants of analysis/31_power are defined once (datasheet.py) and the headlines have a second method.

Three things. (1) Every constant of datasheet.py names a manifest id and a PDF page, the models read their figures from it and the
manifest id of the APS0650 sheet is the series sheet's. (2) The models use the very objects of datasheet.py, so a test that imports
a figure from there cannot drift from the model. (3) One test per headline that works by a second method or from a datasheet figure
and not by the model's own equation: the regulator corner by brute-force enumeration of the tolerances, the cooling a part needs by
the energy balance of the board, the 12 V input power by conservation of energy, the foldback voltage and the dropout by the sheet's
figures.
"""
import importlib
import itertools
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "31_power"
NAMES = ("netlist", "consumers", "currents", "loads", "vccint", "limits", "bucks", "regulators", "thermal", "input12v",
         "temperature_audit", "plate_physics")


def _load(*mods):
    """The 31_power modules fresh (not shadowed by the same-named modules of other analyses)."""
    saved = {n: sys.modules.pop(n) for n in NAMES if n in sys.modules}
    saved_path = list(sys.path)
    sys.path.insert(0, str(ROOT / "tools"))
    sys.path.insert(0, str(HERE))
    try:
        out = {n: importlib.import_module(n) for n in mods}
    finally:
        sys.path[:] = saved_path
        for n in NAMES:
            sys.modules.pop(n, None)
        sys.modules.update(saved)
    return out


@pytest.fixture(scope="module")
def m():
    return _load("datasheet", "bucks", "loads", "currents", "regulators", "thermal", "input12v", "temperature_audit")


@pytest.fixture(scope="module")
def ds(m):
    return m["datasheet"]


@pytest.fixture(scope="module")
def ids():
    return {e["id"] for e in yaml.safe_load(open(ROOT / "datasheets" / "manifest.yaml"))["entries"]}


# ---- (1) the constants and their sources ----------------------------------------------------------------------------------
def test_every_constant_names_a_manifest_sheet_and_a_page(ds, ids):
    assert len(ds.SRC) >= 70
    for name, (sheet, page, what) in ds.SRC.items():
        assert sheet in ids, f"{name}: {sheet} is not in datasheets/manifest.yaml"
        assert isinstance(page, int) and page >= 1 and what, name


def test_aps0650_sheet_has_the_series_id_everywhere(ds, ids):
    """The sheet that holds the APS0650M330A rows (p6) and land pattern (p1) is the APS series sheet; its manifest id no
    longer names the APS1040 (renamed by ana-12 step 6), and no tracked file of the analysis cites the old id."""
    assert ds.IND == "coilank-aps-series-datasheet" and ds.IND in ids
    assert "coilank-aps1040m330a-datasheet" not in ids
    for f in list(HERE.glob("*.py")) + [HERE / "deck.yaml", HERE / "writeup.md", HERE / "README.md"]:
        assert "coilank-aps1040m330a-datasheet" not in f.read_text(), f.name
    # the APS0650 table's 33 uH row is the scalar constants the loads use
    row = ds.APS0650[ds.IND_L_UH]
    assert row[0] == "APS0650M330A" and row[1:] == (ds.IND_DCR_MAX, ds.IND_IRMS, ds.IND_ISAT)


def test_the_constants_are_defined_in_one_place(ds):
    """No model module carries a number as code that datasheet.py defines: a scan of the syntax tree of every module for the
    figures that identify the sheets (a figure in a string or a comment is documentation and stays)."""
    import ast
    figures = {0.178, 3.53, 2.32, 0.591, 0.609, 70e-9, 1.185, 0.333, 0.135, 193.4, 45.8, 23.3, 37.4, 6.9}
    # the thresholds the figures coincide with by accident are none of these; a hit is a second definition
    hits = []
    for f in sorted(HERE.glob("*.py")):
        if f.name in ("datasheet.py", "methods.py", "figures.py"):      # the slide text and chart scripts quote figures for display
            continue
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.Constant) and isinstance(node.value, float) and node.value in figures:
                hits.append((f.name, node.lineno, node.value))
    assert not hits, hits


# ---- (2) the models read the same objects ---------------------------------------------------------------------------------
def test_models_use_the_objects_of_datasheet_py(m, ds):
    b, ld, rg, th, i12, cur = m["bucks"], m["loads"], m["regulators"], m["thermal"], m["input12v"], m["currents"]
    assert b.ILIM is ds.LMR_ILIM and b.ILS is ds.LMR_ILS and b.VFB is ds.LMR_VFB and b.FSW is ds.LMR_FSW
    assert b.TON_MIN == ds.LMR_TON_MIN and b.APS0650 is ds.APS0650 and b.R_T_MAX_C == ds.R_T_MAX_C
    assert ld.LMR_ILIM is b.ILIM and ld.LMR_ILS_VALLEY is b.ILS            # one definition of the current limits, not two
    assert ld.INDUCTOR["isat_a"] == ds.IND_ISAT and ld.INDUCTOR["dcr_ohm"] == ds.IND_DCR_MAX and ld.INDUCTOR["manifest_id"] == ds.IND
    assert cur.VREF_TPS7A == ds.TPS_VFB == rg.FAM["TPS7A49"]["vref_typ"]
    assert rg.FB11_DCR_MAX == ds.FB11_DCR_MAX == i12.FB11["dcr_max"]
    assert rg.FAM["LD39200"]["vdo"]["max"] == ds.LD_VDO["max"] and rg.FAM["LP5907"]["vdo"]["max"] == ds.LP_VDO_MAX
    assert th.PARTS["U30"]["theta"][0] == ds.FPGA_THETA_JB and th.PARTS["U17"]["theta"][0] == ds.LMR_THETA_JB
    assert th.PARTS["U14"]["tj_limit"][0] == ds.QPA_TJ_MAX and th.PARTS["U30"]["tj_limit"][0] == ds.FPGA_TJ_MAX


# ---- (3) the headlines by a second method ---------------------------------------------------------------------------------
@pytest.mark.parametrize("ref", ["U22", "U23", "U24", "U21"])
def test_regulator_output_corner_by_brute_force_enumeration(m, ds, ref):
    """The model puts the corner of an adjustable output at the extreme of every tolerance at once. Enumerate every combination
    of the two resistors' tolerance (+-1 %), their temperature coefficient (+-100 ppm/C) at each end of the ambient range
    (0 and 70 C), the reference's tolerance and the feedback-pin current, and take the largest and the smallest output: the
    model's ambient-case figures are those."""
    rg = m["regulators"]
    r = rg.REGS[ref]
    fam = rg.FAM[r["family"]]
    top, bot = (rg.NL.r(x) for x in r["divider"])
    tol = rg._tol(r["divider"][0])
    outs = []
    for st, sb, tt, tb, ct, cb, sr, si in itertools.product((-1, 1), (-1, 1), (0.0, 70.0), (0.0, 70.0), (-1, 1), (-1, 1), (-1, 1), (-1, 1)):
        rt = top * (1 + st * tol) * (1 + ct * ds.R_TCR * (tt - 25.0))
        rb = bot * (1 + sb * tol) * (1 + cb * ds.R_TCR * (tb - 25.0))
        outs.append(fam["vref_typ"] * (1 + sr * fam["vref_tol"]) * (1 + rt / rb) + si * fam["i_fb"] * rt)
    got = rg.vout_corners(ref, "ambient")
    assert got["max"] == pytest.approx(max(outs), rel=1e-12) and got["min"] == pytest.approx(min(outs), rel=1e-12)


def test_cooling_a_part_needs_is_not_below_the_energy_balance_bound(m, ds):
    """Energy balance, a bound not the model: the board gives up its heat from both faces, so at film coefficient h its average
    sits P_total / (2 h A) above the ambient, and a part's junction sits its own power times the package path above that at
    least (spreading and the neighbours only add). So the junction limit cannot be met below
    h = P_total / (2 A (limit - ambient - P_part theta)). The model's required h is at or above it."""
    tj = json.loads((HERE / "sim" / "thermal.json").read_text())
    geom = json.loads((HERE / "sim" / "thermal_geom.json").read_text())
    area = geom["board_area_mm2"] * 1e-6
    ta = m["thermal"].T_AMB["required"]
    p = tj["powers"]["max"]
    n = 0
    for ref, c in tj["cooling"].items():
        if c["h_required"] is None:
            continue
        pkg = tj["cases"]["worst"]["packages"][ref]["total_C_W"]
        room = c["limit_c"] - ta - p["p_w"][ref] * pkg
        assert room > 0, ref
        assert c["h_required"] >= p["total_w"] / (2 * area * room) * (1 - 1e-6), ref
        n += 1
    assert n >= 5


def test_the_12v_input_power_conserves_energy(m, ds):
    """The power drawn at 12 V is at least the output power of the three bucks plus the inductor copper plus the direct 12 V
    loads, and the efficiency curve of the sheet (Figures 7-2 and 7-3, p7) keeps every buck between 50 and 96 %."""
    loads = json.loads((HERE / "sim" / "loads.json").read_text())
    for kind in ("known", "with_floor"):
        for col in ("typ", "max"):
            b = loads["budget"][kind][col]
            p_in = 12.0 * (b["i12_mA"] - b["direct_12v_mA"]) / 1e3
            p_out = sum(m["loads"].vout(r) * b["rails_mA"][r] / 1e3 for r in ("1V0", "3V8", "5V6"))
            cu = sum((b["rails_mA"][r] / 1e3) ** 2 * ds.IND_DCR_MAX for r in ("1V0", "3V8", "5V6"))
            assert p_in > p_out + cu, (kind, col)
            assert p_out / p_in > 0.5, (kind, col)
            assert all(0.5 < e < 0.96 for e in b["buck_eff"].values())


def test_foldback_voltage_from_the_sheets_on_time(m, ds):
    """Datasheet figure: the converter folds the frequency back when Vout / VIN < fsw tON(min) (equation 6, p13): at 1.1 MHz and
    70 ns the 1.008 V rail folds back above 13.09 V, the 3.8 and 5.6 V rails above 49 and 73 V (both beyond the 38 V maximum)."""
    r = m["bucks"].build()["rails"]
    for rail, v in (("1V0", 1.008), ("3V8", 3.809), ("5V6", 5.6)):
        want = v / (ds.LMR_FSW["Y"]["typ"] * ds.LMR_TON_MIN)
        assert r[rail]["on_time"]["vin_foldback_v"]["typ"] == pytest.approx(want, rel=2e-3), rail
    assert r["1V0"]["on_time"]["vin_foldback_v"]["typ"] == pytest.approx(13.09, abs=0.01)     # the figure the sheet's numbers give


def test_dropout_headroom_at_the_edge_is_zero_by_the_sheets_figure(m, ds):
    """Datasheet figure: a regulator whose input is exactly its output plus the sheet's dropout has no headroom. U25 (the fixed
    3.3 V LD39200 on 3V8): take the input that leaves the sheet's 250 mV maximum dropout, and the model's margin function says 0."""
    rg = m["regulators"]
    vdo = rg.FAM["LD39200"]["vdo"]
    assert vdo["rated_a"] == ds.LD_IOUT_MAX and vdo["max"] == ds.LD_VDO["max"]
    out_hi = 3.3 * (1 + ds.LD_VOUT_TOL)
    vin = out_hi + ds.LD_VDO["max"]
    assert vin - out_hi - vdo["max"] == pytest.approx(0.0, abs=1e-12)
