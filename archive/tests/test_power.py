"""ana-01: the power tree of the 2-RX board (analysis/31_power).

Step 1 (loads): the netlist dependency, the load rows, the rail sums and the ripple against hand
calculations written here from datasheet numbers, not from the model's stored output. Step 2 (bucks):
on-time and foldback, ripple ratio, peak and saturation, derated output capacitance and output ripple,
stability limits and the options, each against a calculation written in the test. Step 3 (regulators):
output corners, headroom, load against rating, dissipation and the derated output capacitance against
each sheet's stability range, each worked here from datasheet figures. Later steps of ana-01 add their
tests to this file.
"""
import importlib
import json
import math
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "31_power"
NAMES = ("netlist", "consumers", "currents", "loads", "vccint", "limits", "bucks", "regulators")

# Every datasheet constant of the analysis is defined once, in analysis/31_power/datasheet.py (sheet and page beside it); the
# models import it and so do these tests (ana-12 step 6). A test of the physics works from the sheet's figure, not from a number
# typed again here, so a changed figure moves model and test together and what is left to check is the equation.
sys.path.insert(0, str(HERE))
try:
    import datasheet as DS
finally:
    sys.path.remove(str(HERE))


def _load_power():
    """Import the 31_power modules fresh, so the same-named modules of other analyses do not shadow them."""
    saved = {n: sys.modules.pop(n) for n in NAMES if n in sys.modules}
    sys.path.insert(0, str(HERE))
    try:
        mods = {n: importlib.import_module(n)
                for n in ("netlist", "consumers", "vccint", "currents", "loads", "bucks", "regulators")}
    finally:
        sys.path.remove(str(HERE))
        for n in NAMES:
            sys.modules.pop(n, None)
        sys.modules.update(saved)
    return mods


@pytest.fixture(scope="module")
def mods():
    return _load_power()


@pytest.fixture(scope="module")
def nl(mods):
    return mods["netlist"].read()


@pytest.fixture(scope="module")
def table(mods):
    cons = mods["consumers"].build()
    rows, problems = mods["currents"].table(cons)
    return cons, rows, problems


@pytest.fixture(scope="module")
def loads(mods):
    return mods["loads"].build()


def _rows(rows, ref, path=None):
    return [r for r in rows if r["ref"] == ref and (path is None or r["path"] == path)]


# ---- the netlist dependency -------------------------------------------------------------------------------------
# Written out here, independently of consumers.EXPECTED: the parts the load model and its numbers depend on.
NETLIST_FACTS = {
    "U8": "LTC2292", "U39": "LP5907-3.0", "U20": "LP5907-3.0", "U14": "TQP5525",   # U14 value is the symbol name
    "U17": "LMR51420", "U18": "LMR51420", "U19": "LMR51420",
    "R32": "68k", "R33": "100k", "R34": "100k", "R35": "18.7K", "R36": "100k", "R37": "12k",
    "R306": "150k", "R307": "20k", "R308": "10k", "U50": "TPS3808G09DBVR", "U51": "TPS3808G18DBVR",
}
NET_FACTS = [("U39", "5", "/fpga/adc/3V0"), ("U8", "7", "/fpga/adc/3V0"), ("U8", "32", "/3V3D"),
             ("U18", "3", "/power/12V"), ("L6", "2", "/3V8"), ("U50", "5", "/1V0"), ("U51", "5", "/1V8"),
             ("U21", "1", "/10V"), ("U22", "6", "/power/5V6")]
MPN_FACTS = {"U14": "QPA9501TR13", "U8": "LTC2292IUP#PBF", "U39": "LP5907MFX-3.0/NOPB", "L5": "APS0650M330A",
             "U17": "LMR51420YFDDCR"}


def test_netlist_has_the_parts_the_model_depends_on(nl):
    for ref, value in NETLIST_FACTS.items():
        assert nl.comps[ref]["value"] == value, ref
    for ref, pin, net in NET_FACTS:
        assert nl.byref[ref][pin] == net, (ref, pin)
    for ref, mpn in MPN_FACTS.items():
        assert nl.comps[ref]["mpn"] == mpn, ref


def test_model_expectations_hold_and_fail_when_the_netlist_differs(mods, nl):
    cons = mods["consumers"]
    assert cons.check_expected(nl) == []
    # a changed value, a moved net and a swapped part number each fail the check
    bad_value = mods["netlist"].Netlist({**nl.comps, "R34": {**nl.comps["R34"], "value": "82k"}}, nl.nets)
    assert any("R34" in m and "82k" in m for m in cons.check_expected(bad_value))
    nets = {n: [(r, p) for r, p in nodes if not (r == "U50" and p == "5")] for n, nodes in nl.nets.items()}
    nets["/3V8"] = nets["/3V8"] + [("U50", "5")]
    assert any("U50 pin 5" in m for m in cons.check_expected(mods["netlist"].Netlist(nl.comps, nets)))
    comps = {k: dict(v) for k, v in nl.comps.items()}
    comps["U14"]["mpn"] = "TQP5525"
    assert any("U14" in m for m in cons.check_expected(mods["netlist"].Netlist(comps, nl.nets)))
    missing = {k: v for k, v in nl.comps.items() if k != "U51"}
    assert any("U51" in m for m in cons.check_expected(mods["netlist"].Netlist(missing, nl.nets)))
    with pytest.raises(AssertionError):
        cons.analyse(mods["netlist"].Netlist(comps, nl.nets))


def test_rail_voltages_come_from_the_netlist_dividers(mods):
    V = mods["currents"].V
    assert V["1V0"] == pytest.approx(DS.LMR_VFB["typ"] * (1 + 68 / 100))
    assert V["3V8"] == pytest.approx(DS.LMR_VFB["typ"] * (1 + 100 / 18.7))
    assert V["5V6"] == pytest.approx(DS.LMR_VFB["typ"] * (1 + 100 / 12))
    assert V["1V8"] == pytest.approx(DS.LD_VADJ * (1 + 49.9 / 18.7))
    assert V["3V3A"] == pytest.approx(DS.LD_VADJ * (1 + 18.7 / 3.3))
    assert V["5V"] == pytest.approx(DS.LD_VADJ * (1 + 18 / 2))
    assert V["10V"] == pytest.approx(DS.TPS_VFB * (1 + 150 / 20))


# ---- the load rows ----------------------------------------------------------------------------------------------
def test_every_consumer_has_exactly_one_row_and_every_row_a_consumer(table):
    assert table[2] == []


def test_rail_membership_of_the_parts(table):
    cons = table[0]["summary"]
    assert cons["1V0"]["ics"] == ["U30", "U50"]
    assert cons["3V8"]["ldos"] == ["U20", "U23", "U24", "U25", "U39"]
    assert cons["5V6"]["ldos"] == ["U22"] and cons["12V"]["ldos"] == ["U21"]
    assert {"U14", "U29", "U1"} == set(cons["5V6"]["ics"])
    assert {"U8", "U50", "U51"} <= set(cons["3V8"]["ics"])
    assert cons["12V"]["resistors"] == ["R25", "R306"]      # R306 loads /10V, the output of U21


def test_every_row_has_typ_max_and_a_datasheet_page(mods, table):
    ids = {e["id"] for e in yaml.safe_load(open(ROOT / "datasheets" / "manifest.yaml"))["entries"]}
    for r in table[1]:
        where = f"{r['ref']} {r['path']}"
        if r["how"] in ("computed", "bound"):
            assert r["why"], where
            assert r["typ"] is not None and 0 <= r["typ"] <= r["max"], where
        elif r["how"] == "datasheet":
            assert 0 <= r["typ"] <= r["max"], where
            assert r["src"], where
            for sid, page, what in r["src"]:
                assert sid in ids and isinstance(page, int) and page >= 1 and what, where
        else:
            assert r["how"] in ("step3", "unknown"), where
            assert r["typ"] is None and r["max"] is None
    assert mods["currents"].check(table[0])


def test_rows_are_for_the_parts_in_todays_netlist(table):
    rows = table[1]
    text = json.dumps(rows)
    # the LTC2292 with the LP5907-3.0 at U39 (par-20), not the AD9238 / RT9013 of the fallback
    u8 = _rows(rows, "U8")
    assert {tuple(r["path"]) for r in u8} == {("3V8", "U39"), ("3V8", "U25")}
    assert all(r["mpn"] == "LTC2292IUP#PBF" and "adi-ltc2293-2292-2291-datasheet" in json.dumps(r["src"]) for r in u8)
    u39 = _rows(rows, "U39")[0]
    assert u39["mpn"].startswith("LP5907") and u39["src"][0][0] == "ti-lp5907-datasheet"
    for stale in ("AD9238", "AD9237", "RT9013", "TQP5525", "ECS-TXO"):
        assert stale not in text, stale
    # the sequencing parts of the netlist have rows
    for ref in ("U50", "U51", "R308", "R104"):
        assert _rows(rows, ref), ref


def test_ltc2292_u39_rows_against_the_sheet(table):
    # adi-ltc2293-2292-2291-datasheet p5: IVDD 78 typ / 95 max mA (both ADCs at 40 MHz); hand-copied
    r = _rows(table[1], "U8", ["3V8", "U39"])[0]
    assert (r["typ"], r["max"]) == (DS.LTC_IVDD["typ"], DS.LTC_IVDD["max"])
    assert r["src"][0][:2] == ["adi-ltc2293-2292-2291-datasheet", 5]
    # OVDD: plot 4.9 mA at OVDD 1.8 V scaled to 3.3 V; max = 24 pins x 10 pF x 3.3 V x 40 MHz = 31.68 mA
    o = _rows(table[1], "U8", ["3V8", "U25"])[0]
    assert o["typ"] == pytest.approx(4.9 * 3.3 / 1.8, abs=0.01)
    assert o["max"] == pytest.approx(24 * 10e-12 * 3.3 * 40e6 * 1e3, abs=0.01)


def test_qpa9501_current_is_unknown_with_the_22dbm_floor(mods, table, loads):
    u14 = _rows(table[1], "U14")[0]
    assert u14["mpn"] == "QPA9501TR13" and u14["how"] == "unknown"
    assert u14["typ"] is None and u14["max"] is None
    assert (u14["floor"]["typ"], u14["floor"]["max"], u14["floor"]["at_dbm"]) == (
        DS.QPA_FLOOR["typ_mA"], DS.QPA_FLOOR["max_mA"], DS.QPA_FLOOR["at_dbm"])
    assert u14["floor"]["src"][0][:2] == ["qorvo-qpa9501-datasheet", 2]
    # the required power is the limit of REQ-04, read from limits.yaml, and is above the 22 dBm of the floor
    assert mods["currents"].TX_DBM == pytest.approx(24.4) and mods["currents"].TX_DBM > u14["floor"]["at_dbm"]
    assert loads["complete"] is False and [u["ref"] for u in loads["unknown_rows"]] == ["U14"]
    r = loads["rails"]["5V6"]
    assert r["complete"] is False
    assert r["dc_typ_with_floor_a"] - r["dc_typ_a"] == pytest.approx(DS.QPA_FLOOR["typ_mA"] / 1e3)
    assert r["dc_max_with_floor_a"] - r["dc_max_a"] == pytest.approx(DS.QPA_FLOOR["max_mA"] / 1e3)
    assert loads["rails"]["1V0"]["complete"] and loads["rails"]["3V8"]["complete"]


# ---- rail sums, hand calculation --------------------------------------------------------------------------------
def test_5v6_rail_hand_sum(loads):
    # known loads, mA: R27 LED (5.6 - 2.1) / 1k, R36 5.6 / (100k + 12k), U22 IQ, R43 5.0 / 20k, U29 220 / 300
    typ = (5.6 - 2.1) / 1.0 + 5.6 / 112 + 1.0 + 5.0 / 20 + 220.0
    mx = (5.6 - 1.8) / 1.0 + 5.6 / 112 + 3.0 + 5.0 / 20 + 5.0 / 2.0 + 5.0 + 300.0   # R49 bound 2.5 mA, U1 VP 5 mA
    assert loads["rails"]["5V6"]["dc_typ_a"] * 1e3 == pytest.approx(typ, abs=1e-6)
    assert loads["rails"]["5V6"]["dc_max_a"] * 1e3 == pytest.approx(mx, abs=1e-6)


def test_12v_direct_loads_hand_sum(mods, table):
    # R25 + LED: (12 - 2.1)/1k typ, (12.6 - 1.8)/1k max; U21 IGND 49 uA / 0.8 mA; R306 + R307: 10.07 V / 170 k;
    # U7 TLV172 1.6 / 2.3 mA
    v10 = DS.TPS_VFB * (1 + 150 / 20)
    typ = 9.9 + 0.049 + v10 / 170 + 1.6
    mx = 10.8 + 0.8 + v10 / 170 + 2.3
    c = mods["currents"]
    assert c.total(table[1], "12V", "typ") == pytest.approx(typ, abs=2e-3)
    assert c.total(table[1], "12V", "max") == pytest.approx(mx, abs=2e-3)


def test_1v0_rail_adds_the_fpga_core(mods, table, loads):
    v3 = json.load(open(mods["loads"].VCCINT))["estimate"]
    small = (1.008 / 168) + 0.0  # R32 + R33 divider, mA; the U50 SENSE is 0 typ / 1.7 uA max
    assert loads["rails"]["1V0"]["dc_typ_a"] * 1e3 == pytest.approx(v3["typ_mA"] + small, abs=1e-3)
    assert loads["rails"]["1V0"]["dc_max_a"] * 1e3 == pytest.approx(v3["max_mA"] + small + 0.0017, abs=1e-3)


def test_fpga_core_current_follows_the_junction_by_the_static_law_hand(mods, monkeypatch, tmp_path):
    """ana-12 step 4: core current = dynamic + static(Tj). The report's 79 mA of Vccint dynamic (Vivado, section 1.2), static
    of DS181 Table 5 (155 + 4 mA, typical process, 85 C, p5 and p7) carried by the exponential through Vivado's own 16 mA at
    26.3 C: it doubles every (85 - 26.3) ln 2 / ln(155 / 16) = 17.92 C. Worked here, with the junction fixed."""
    v = mods["vccint"]
    p = v.parse(v.RPT.read_text())
    assert (p["vccint"]["dynamic_mA"], p["vccint"]["static_mA"], p["tj_c"]) == (79, 16, 26.3)
    t_double = (DS.FPGA_STATIC_TJ_C - 26.3) * math.log(2) / math.log(DS.FPGA_ICCINTQ / 16)
    assert t_double == pytest.approx(17.92, abs=0.01)
    for tj in (60.0, 85.0, 100.0):
        static = (DS.FPGA_ICCINTQ + DS.FPGA_ICCBRAMQ) * 2 ** ((tj - DS.FPGA_STATIC_TJ_C) / t_double)
        monkeypatch.setattr(v, "model_tj", lambda tj=tj: ({"typ": tj, "max": tj}, {"typ": tj, "max": tj}, "test"))
        e = v.estimate(p)
        assert e["typ_mA"] == round(79 + static)
        assert e["max_mA"] == 4 * 79 + round(static * 2.0)          # the toggle allowance 4, the process allowance 2
    assert e["typ_mA"] == round(79 + 159 * 2 ** (15 / t_double)) == 363
    monkeypatch.undo()
    # at the sheet's own condition (85 C) the typical static is the sheet's 159 mA, and the report's own junction gives the
    # report's 16 mA of Vccint static (plus the 1 mA of Vccbram, which the law scales with the same factor)
    assert v.static_typ_ma(p, DS.FPGA_STATIC_TJ_C) == pytest.approx(DS.FPGA_ICCINTQ + DS.FPGA_ICCBRAMQ)
    assert v.static_typ_ma(p, 26.3) == pytest.approx((DS.FPGA_ICCINTQ + DS.FPGA_ICCBRAMQ) * 16 / DS.FPGA_ICCINTQ)
    # a junction above the part's rating is clamped (a thermal finding of thermal.py, not an electrical corner): the model's
    # 234 C is used as 100 C, DS181 p3 industrial grade
    fake = {"cases": {"typ": {"by_ambient": {"required": {"U30": {"tj_c": 148.8}}}},
                      "worst": {"by_ambient": {"required": {"U30": {"tj_c": 234.2}}}}}}
    (tmp_path / "thermal.json").write_text(json.dumps(fake))
    monkeypatch.setattr(v, "THERMAL", tmp_path / "thermal.json")
    used, raw, _ = v.model_tj()
    assert used == {"typ": DS.FPGA_TJ_MAX, "max": DS.FPGA_TJ_MAX} and raw == {"typ": 148.8, "max": 234.2}
    fake["cases"]["typ"]["by_ambient"]["required"]["U30"]["tj_c"] = 72.5
    (tmp_path / "thermal.json").write_text(json.dumps(fake))
    assert v.model_tj()[0] == {"typ": 72.5, "max": DS.FPGA_TJ_MAX}


def test_3v8_rail_ldo_children_pass_through(table, loads, mods):
    rows = table[1]
    c = mods["currents"]
    # the buck delivers every consumer row once: the LDO ground currents plus what their children draw
    assert c.total(rows, "3V8", "max") == pytest.approx(sum(r["max"] for r in rows if r["rail"] == "3V8"))
    # U39 carries LTC2292 VDD + the MODE divider: 78 + 3.0 / 14.7 mA typ
    assert loads["ldo_loads_mA"]["U39"]["typ"] == pytest.approx(78 + 3.0 / 14.7, abs=1e-3)
    assert loads["ldo_loads_mA"]["U39"]["max"] == pytest.approx(95 + 3.0 / 14.7, abs=1e-3)
    # U23 (VCCAUX + VCCADC of the report, the 1V8 divider and the U51 sense input)
    u23 = loads["ldo_loads_mA"]["U23"]
    assert u23["typ"] == pytest.approx(97 + 1.8337 / 68.6, abs=0.02)


# ---- ripple and pass marks, hand calculation ---------------------------------------------------------------------
def test_ripple_hand_worked_5v6_500khz(mods, loads):
    # Vout = 0.6 (1 + 100/12) = 5.6 V; L = 33 uH - 20 % = 26.4 uH; fsw 500 kHz; VIN 12 V
    # dIL = 5.6 (12 - 5.6) / (12 x 26.4e-6 x 500e3) = 35.84 / 158.4 = 0.226263 A (ti-lmr51420 eq. 10)
    assert loads["rails"]["5V6"]["ripple_pp_a"]["500 kHz"] == pytest.approx(35.84 / 158.4, rel=1e-9)
    assert loads["rails"]["5V6"]["ripple_pp_a"]["1.1 MHz"] == pytest.approx(35.84 / (12 * 26.4e-6 * 1.1e6), rel=1e-9)
    assert loads["l_low_uh"] == pytest.approx(DS.IND_L_UH * (1 - DS.IND_TOL))
    # 3V8: Vout 3.8D = 0.6 (1 + 100/18.7); 1V0 1.008
    v38 = DS.LMR_VFB["typ"] * (1 + 100 / 18.7)
    assert loads["rails"]["3V8"]["ripple_pp_a"]["500 kHz"] == pytest.approx(
        v38 * (12 - v38) / (12 * 26.4e-6 * 500e3), rel=1e-9)
    assert loads["rails"]["1V0"]["ripple_pp_a"]["500 kHz"] == pytest.approx(
        1.008 * (12 - 1.008) / (12 * 26.4e-6 * 500e3), rel=1e-9)


def test_peak_is_dc_plus_half_ripple_and_pass_marks(loads):
    lim = loads["limits"]
    assert lim["peak_a"] == pytest.approx(DS.PEAK_FRAC * DS.IND_ISAT) and lim["dc_a"] == pytest.approx(DS.DC_FRAC * DS.IND_IRMS)
    for r in loads["rails"].values():
        for f in ("500 kHz", "1.1 MHz"):
            assert r["peak_max_a"][f] == pytest.approx(r["dc_max_with_floor_a"] + r["ripple_pp_a"][f] / 2)
        assert r["peak_ok"] == (r["peak_worst_a"] <= DS.PEAK_FRAC * DS.IND_ISAT)
        assert r["dc_ok"] == (r["dc_max_with_floor_a"] <= DS.DC_FRAC * DS.IND_IRMS)
    assert loads["fault"]["saturates_at"] == dict(min=False, typ=False, max=True)


def test_buck_efficiency_at_a_curve_point_and_input_current(mods, loads):
    L = mods["loads"]
    # the fitted bucks are the 1.1 MHz variant: both columns of 3V8 read Fig 7-3 (3.3 V, 1.1 MHz), not the 500 kHz Fig 7-1
    assert L.eff("3V8", "typ", 0.5) == pytest.approx(0.910)       # ti-lmr51420 p7 Fig 7-3 at 0.5 A (graph read)
    assert L.eff("3V8", "max", 0.5) == pytest.approx(0.910)
    assert L.eff("5V6", "max", 1.0) == pytest.approx(0.929)       # Fig 7-2 (5 V, 1.1 MHz) at 1 A
    assert L.EFF_USE["1V0"] == L.EFF_USE["3V8"] == {"typ": "fig7-3", "max": "fig7-3"}
    b = loads["budget"]["known"]["typ"]
    # the input power is the graph's Pout / eta PLUS the fitted inductor's I^2 DCR (0.178 ohm max, coilank p6), once; the input
    # current is that over 12 V plus the direct loads; at 11.4 V it is larger by 12 / 11.4
    p = sum(L.vout(r) * b["rails_mA"][r] / 1e3 / b["buck_eff"][r] + (b["rails_mA"][r] / 1e3) ** 2 * DS.IND_DCR_MAX
            for r in ("1V0", "3V8", "5V6"))
    assert b["i12_mA"] == pytest.approx(p / 12 * 1e3 + b["direct_12v_mA"], abs=0.1)
    assert b["i12_at_min_supply_mA"] == pytest.approx(p / 11.4 * 1e3 + b["direct_12v_mA"], abs=0.1)
    for r in ("1V0", "3V8", "5V6"):
        i = b["rails_mA"][r] / 1e3
        pout = L.vout(r) * i
        # the converter's own loss is the graph's loss alone: the inductor copper is neither taken off it nor in it
        # (buck_eff is stored to four decimals: 5e-4 W of tolerance at the largest input power)
        assert b["buck_ic_loss_W"][r] == pytest.approx(pout / b["buck_eff"][r] - pout, abs=5e-4)
        assert b["buck_pin_W"][r] == pytest.approx(pout / b["buck_eff"][r] + i * i * DS.IND_DCR_MAX, abs=5e-4)
        assert b["buck_pin_W"][r] - pout == pytest.approx(b["buck_ic_loss_W"][r] + b["buck_inductor_cu_W"][r], abs=2e-4)
    assert 0.5 < min(b["buck_eff"].values()) and max(b["buck_eff"].values()) < 0.96
    # the PA floor raises the 12 V current by at least its 5 V power over 12 V
    f = loads["budget"]["with_floor"]["typ"]
    assert f["i12_mA"] - b["i12_mA"] > 0.520 * 5.0 / 12


# ---- step 2: the bucks ------------------------------------------------------------------------------------------
# Every expected number below is worked here from datasheet figures (ti-lmr51420-datasheet p5, p13, p14, p18;
# coilank-aps-series-datasheet p1, p2, p6; the Samsung sheet's plot read by eye), not read from sim/bucks.json.
VIN_LO, VIN_TYP, VIN_HI = 11.4, 12.0, 12.6            # REQ-06, 12 V +-5 %
TON = DS.LMR_TON_MIN                                   # p5 typical, no min or max
F_MIN, F_TYP, F_MAX = (DS.LMR_FSW["Y"][k] for k in ("min", "typ", "max"))     # p5 fSW2(CCM)
RAILS = {"1V0": (68e3, 100e3), "3V8": (100e3, 18.7e3), "5V6": (100e3, 12e3)}


@pytest.fixture(scope="module")
def bk(mods):
    return mods["bucks"].build()


def _vout_hand(top, bot, vfb, sign, dt):
    """Output voltage with the divider at +-1 % and 100 ppm/C over dt kelvin from 25 C, worked here."""
    rt = top * (1 + sign * 0.01) * (1 + sign * DS.R_TCR * dt)
    rb = bot * (1 - sign * 0.01) * (1 - sign * DS.R_TCR * dt)
    return vfb * (1 + rt / rb)


RAIL_REFS = {"1V0": ("R32", "R33"), "3V8": ("R34", "R35"), "5V6": ("R36", "R37")}     # divider pair of each buck
REG_REFS = {"U22": ("R43", "R44"), "U23": ("R45", "R46"), "U24": ("R47", "R48"), "U21": ("R306", "R307")}


def _dt(mods, *refs, case="local_worst"):
    """Temperature step from 25 C of the divider parts `refs`: the largest over both ends of every part (the models take the
    worst of the four ends of a divider). Case "ambient" is the ambient range alone, written here (0 and 70 C: 45 K); the
    local cases read step 5's local_temperature.csv, the hot end clamped at the resistors' rated maximum, 155 C
    (dk-0402wgf6802tce p5), written here."""
    if case == "ambient":
        return max(abs(0.0 - 25.0), abs(70.0 - 25.0))
    csv_col = {"local_worst": "t_local_max_c", "local_typ": "t_local_typ_max_c"}[case]
    import csv
    with (HERE / "local_temperature.csv").open() as f:
        rows = {r["refdes"]: r for r in csv.DictReader(f)}
    return max(max(abs(float(rows[r]["t_local_min_c"]) - 25.0), abs(min(float(rows[r][csv_col]), DS.R_T_MAX_C) - 25.0)) for r in refs)


def test_buck_model_depends_on_the_netlist_and_fails_when_it_differs(mods, nl):
    b = mods["bucks"]
    assert b.check_expected(nl) == []
    # a part removed from a rail's output net, a swapped MPN and a moved inductor each fail the check
    nets = {n: [(r, p) for r, p in nodes if r != "C77"] for n, nodes in nl.nets.items()}
    assert any("3V8" in m for m in b.check_expected(mods["netlist"].Netlist(nl.comps, nets)))
    comps = {k: dict(v) for k, v in nl.comps.items()}
    comps["U17"]["mpn"] = "LMR51420XFDDCR"
    assert any("U17" in m for m in b.check_expected(mods["netlist"].Netlist(comps, nl.nets)))
    comps = {k: dict(v) for k, v in nl.comps.items()}
    comps["R35"]["mpn"] = "0402WGJ1872TCE"
    assert any("R35" in m for m in b.check_expected(mods["netlist"].Netlist(comps, nl.nets)))


def test_every_buck_is_the_1p1_mhz_fpwm_variant_from_the_mpn(bk, nl):
    assert bk["variant_of"] == {"U17": "Y", "U18": "Y", "U19": "Y"}
    for u in ("U17", "U18", "U19"):
        assert nl.comps[u]["mpn"] == "LMR51420YFDDCR"     # p3 Device Comparison Table: Y = 1.1 MHz, F = FPWM
        assert nl.byref[u]["3"] == nl.byref[u]["5"] == "/power/12V"       # VIN and EN on the same net


def test_output_voltage_corners_hand(mods, bk):
    for rail, (top, bot) in RAILS.items():
        dt = _dt(mods, *RAIL_REFS[rail])      # the local temperature of the pair (step 5's local_temperature.csv)
        v = bk["rails"][rail]["vout_v"]
        assert v["typ"] == pytest.approx(DS.LMR_VFB["typ"] * (1 + top / bot))
        assert v["min"] == pytest.approx(_vout_hand(top, bot, DS.LMR_VFB["min"], -1, dt), rel=1e-9)
        assert v["max"] == pytest.approx(_vout_hand(top, bot, DS.LMR_VFB["max"], +1, dt), rel=1e-9)


def test_p1_on_time_and_foldback_1v0_hand(mods, bk):
    r = bk["rails"]["1V0"]["on_time"]
    v = DS.LMR_VFB["typ"] * (1 + 68 / 100)                                       # 1.008 V
    assert r["t_on_typ_s"] == pytest.approx(v / (VIN_TYP * F_TYP), rel=1e-9)       # 76.4 ns
    assert round(r["t_on_typ_s"] * 1e9, 1) == 76.4
    # worst: lowest Vout, highest VIN, highest fsw (p5 1.25 MHz)
    v_lo = _vout_hand(68e3, 100e3, DS.LMR_VFB["min"], -1, _dt(mods, *RAIL_REFS["1V0"]))
    assert r["t_on_worst_s"] == pytest.approx(v_lo / (VIN_HI * F_MAX), rel=1e-9)
    assert r["t_on_worst_s"] < TON < r["t_on_typ_s"]
    # input voltage at which foldback starts, eq. 6: Vout / (fsw tON_MIN)
    assert r["vin_foldback_v"]["typ"] == pytest.approx(v / (F_TYP * TON), rel=1e-9)     # 13.09 V
    assert r["vin_foldback_v"]["max"] == pytest.approx(v / (F_MAX * TON), rel=1e-9)     # 11.52 V
    assert round(r["vin_foldback_v"]["max"], 2) == 11.52
    assert r["vin_foldback_v"]["typ"] > VIN_HI                      # the typical part does not fold back at 12.6 V
    assert r["foldback_in_range_at_fsw_max"] and r["foldback_in_range_worst"]    # a fast, low-Vout unit does
    assert r["ok_worst"] == (r["t_on_worst_s"] >= TON) and r["ok_typ"] == (r["t_on_typ_s"] >= TON)    # the check is the comparison


def test_p1_other_rails_have_ample_on_time(bk):
    for rail in ("3V8", "5V6"):
        r = bk["rails"][rail]["on_time"]
        assert r["ok_worst"] and not r["foldback_in_range_worst"]
        assert r["t_on_worst_s"] > 3 * TON                         # more than 200 ns even at the worst corner
    # eq. 7: the lowest VIN without off-time foldback for 5V6 at 1.25 MHz is Vout / (1 - fsw tOFF_MIN) = 6.9 V < 11.4 V
    assert bk["rails"]["5V6"]["on_time"]["vin_min_no_foldback_off_time_v"]["max"] < 11.4
    assert bk["rails"]["5V6"]["on_time"]["off_time_ok"]


def test_p2_ripple_ratio_hand(mods, bk):
    for rail, (top, bot) in RAILS.items():
        v = DS.LMR_VFB["typ"] * (1 + top / bot)
        typ = v * (VIN_TYP - v) / (VIN_TYP * 33e-6 * F_TYP)         # eq. 10, nominal everything
        r = bk["rails"][rail]["ripple"]
        assert r["pp_typ_a"] == pytest.approx(typ, rel=1e-9)
        assert r["k_typ"] == pytest.approx(typ / 2.0, rel=1e-9)     # K_IND against the 2 A rating (p18)
        vmax = _vout_hand(top, bot, DS.LMR_VFB["max"], +1, _dt(mods, *RAIL_REFS[rail]))
        worst = vmax * (VIN_HI - vmax) / (VIN_HI * 26.4e-6 * F_MIN)  # VIN max, L -20 %, fsw min
        assert r["pp_max_a"] == pytest.approx(worst, rel=1e-9)
        assert tuple(r["k_range"]) == DS.LMR_K_RANGE
    # the finding P2: 1 to 5 % of 2 A against the 20 to 60 % asked, on every rail
    for rail in RAILS:
        r = bk["rails"][rail]["ripple"]
        lo, hi = DS.LMR_K_RANGE
        assert r["all_in_range"] == (r["k_min"] >= lo and r["k_max"] <= hi) and r["below_range"] == (r["k_max"] < lo)
        assert r["k_typ"] < 0.06
    assert bk["rails"]["1V0"]["ripple"]["k_typ"] == pytest.approx(0.0128, abs=0.0005)
    assert bk["rails"]["3V8"]["ripple"]["k_typ"] == pytest.approx(0.0361, abs=0.0005)
    # eq. 11 at VIN max for K = 0.3: LMIN = (VIN - Vout) / (2 A x 0.3) x Vout / (VIN fsw), 3V8 at 1.1 MHz
    v = DS.LMR_VFB["typ"] * (1 + 100 / 18.7)
    lmin = (12.6 - v) / (2 * 0.3) * v / (12.6 * F_TYP) * 1e6
    assert bk["rails"]["3V8"]["ripple"]["l_min_for_k_uh"]["0.3"] == pytest.approx(lmin, rel=1e-9)
    assert 3.5 < lmin < 4.5          # 4.0 uH at 3.8 V; the sheet's table has 3.3 uH at 3.3 V and 4.7 uH at 5 V


def test_peak_current_saturation_and_current_limit_hand(mods, bk, loads):
    for rail in RAILS:
        r = bk["rails"][rail]
        i_max = loads["rails"][rail]["dc_max_with_floor_a"]
        assert r["peak"]["peak_max_a"] == pytest.approx(i_max + r["ripple"]["pp_max_a"] / 2, rel=1e-9)
        assert r["peak"]["peak_max_a"] < DS.LMR_ILIM["min"]                        # below the minimum peak limit (p5): never limits
        assert r["peak"]["peak_max_a"] < DS.IND_ISAT * DS.PEAK_FRAC                 # and inside 60 % of the inductor Isat
        # eq. 8: (ILS + ISC) / 2 = (1.7 + 2.7) / 2 = 2.2 A at the minimum limits
        assert r["peak"]["iout_max_eq8_a"]["min"] == pytest.approx((DS.LMR_ILS["min"] + DS.LMR_ILIM["min"]) / 2)
        assert r["peak"]["iout_max_eq8_a"]["typ"] == pytest.approx((DS.LMR_ILS["typ"] + DS.LMR_ILIM["typ"]) / 2)
        assert r["peak"]["iout_max_eq8_a"]["max"] == pytest.approx((DS.LMR_ILS["max"] + DS.LMR_ILIM["max"]) / 2)
        # fault: the typical current limit 3.5 A is 0.8 % below Isat 3.53 A (so no saturation), the maximum 5.1 A is
        # 44 % above it; the sheet says Isat must be above the current limit (p18)
        assert r["peak"]["ilim_over_isat"]["typ"] == pytest.approx(DS.LMR_ILIM["typ"] / DS.IND_ISAT)
        assert r["peak"]["ilim_over_isat"]["max"] == pytest.approx(DS.LMR_ILIM["max"] / DS.IND_ISAT)
        assert not r["peak"]["fault_saturates_at_ilim_typ"] and r["peak"]["fault_saturates_at_ilim_max"]
        assert r["peak"]["isat_above_ilim"] == dict(min=True, typ=True, max=False)
    # Irms: sqrt(I^2 + dI^2 / 12) against the 2.32 A of the APS0650M330A
    r = bk["rails"]["3V8"]
    i = loads["rails"]["3V8"]["dc_max_with_floor_a"]
    assert r["peak"]["irms_a"] == pytest.approx((i ** 2 + r["ripple"]["pp_max_a"] ** 2 / 12) ** 0.5)
    assert r["peak"]["irms_rating_a"] == DS.IND_IRMS


def test_dc_bias_curve_read_from_the_vendor_plot():
    import csv

    import numpy as np
    rows = list(csv.DictReader(open(HERE / "dcbias_cl21a106.csv")))
    v = np.array([float(x["dc_volts"]) for x in rows])
    c = np.array([float(x["delta_c_percent"]) for x in rows])
    # values read by eye from the Samsung CL21A106KAYNNN plot (samsung-cl21a106kaynnne-sheet): 0 % at 0 V,
    # -40 % at 4 V, -77 % at 10 V, -90 % at 20 V; "about -80 % at 12 V" of docs/board-changes.md
    for volts, pct in ((0.0, 0.0), (4.0, -40.0), (10.0, -77.0), (12.0, -81.0), (20.0, -90.5)):
        assert np.interp(volts, v, c) == pytest.approx(pct, abs=2.5), volts
    assert (np.diff(c) <= 0.5).all()                               # capacitance only falls with the bias


def test_output_capacitance_and_ripple_hand(mods, bk):
    import csv

    import numpy as np
    rows = list(csv.DictReader(open(HERE / "dcbias_cl21a106.csv")))
    v = np.array([float(x["dc_volts"]) for x in rows])
    c = np.array([float(x["delta_c_percent"]) for x in rows]) / 100
    for rail, n_caps, extra in (("3V8", 8, 0.0), ("5V6", 5, 0.0)):
        vo = DS.LMR_VFB["typ"] * (1 + RAILS[rail][0] / RAILS[rail][1])
        keep = 1 + float(np.interp(vo, v, c))
        o = bk["rails"][rail]["output_ripple"]
        assert o["c_typ_uF"] == pytest.approx(n_caps * 10 * keep, rel=2e-3)                      # curve at the rail voltage
        assert o["c_min_uF"] == pytest.approx(n_caps * 10 * keep * 0.9 * 0.85, rel=2e-3)          # -10 %, X5R -15 %
        assert o["c_max_uF"] == pytest.approx(n_caps * 10 * 1.1, rel=1e-9)                        # no derating credited
        # eq. 13 plus eq. 12 with the 10 mohm per capacitor bound
        r = bk["rails"][rail]["ripple"]["pp_max_a"]
        dv = r / (8 * F_MIN * o["c_min_uF"] * 1e-6) + r * 0.010 / n_caps
        assert o["dv_worst_v"] == pytest.approx(dv, rel=1e-9)
    # the 3.8 V rail loses about 37 % and the 5.6 V rail about 55 % of the 10 uF: the old "80 uF" is 50 uF
    assert 45 < bk["rails"]["3V8"]["output_ripple"]["c_typ_uF"] < 55
    assert 20 < bk["rails"]["5V6"]["output_ripple"]["c_typ_uF"] < 25
    # 1V0: only the two 10 uF 0805 parts have a curve (1 V: about -2 %); the others take the bounded rule (ana-01 audit):
    # twice the curve's loss at the same fraction of their rated voltage (Samsung voltage code), at most 80 %, C0G none
    o = bk["rails"]["1V0"]["output_ripple"]
    vcode = {"R": 4.0, "Q": 6.3, "P": 10.0, "O": 16.0, "A": 25.0, "L": 35.0, "B": 50.0, "C": 100.0}
    hand = 0.0
    for c in o["caps"]:
        m = re.match(r"CL\d\d([ABC])\d\d\d[KMJ]([A-Z])", c["mpn"])
        if c["mpn"] == "CL21A106KAYNNNE":
            keep = 1 + _bias(1.0)
        elif m is None or m.group(1) == "C":
            keep = 1.0
        else:
            keep = 1 - min(0.8, -2 * _bias(1.0 * 25.0 / vcode[m.group(2)]))
        hand += c["value_uF"] * keep * (1 - c["tol"]) * 0.85
    assert o["n_curve_caps"] == 2 and o["c_min_uF"] == pytest.approx(hand, rel=0.03) and o["c_min_uF"] > 2 * 10 * 0.98 * 0.9 * 0.85
    nominal = 100 + 4.7 + 47 + 4.7 + 4 * 0.47 + 10 + 10
    assert o["c_max_uF"] > nominal                                  # the maximum adds the tolerances
    # the ripple is a few mV or less: under 0.1 % of the rail; the sheet's 0.5 % is an example, not a limit
    for rail in RAILS:
        assert bk["rails"][rail]["output_ripple"]["dv_worst_pct_of_vout"] < 0.1


def test_stability_is_not_demonstrated_and_the_sheet_pairs_are_far_from_the_fit(bk):
    for rail, row in (("1V0", 3.3), ("3V8", 3.3), ("5V6", 5.0)):
        s = bk["rails"][rail]["stability"]
        assert s["demonstrated"] is False
        assert s["table_row_vout"] == row
        # Table 9-2: 3.3 uH at 3.3 V and 4.7 uH at 5 V, 2 x 10 uF; the fitted 33 uH is 10x and 7x
        assert s["table_l_uh"] == {3.3: 3.3, 5.0: 4.7}[row]
        assert s["l_ratio"] == pytest.approx(33 / s["table_l_uh"])
        assert s["l_ratio"] >= 7 and s["l_in_validated_set"] is False
        assert s["f0_table_hz"] == pytest.approx(1 / (2 * 3.14159265 * (s["table_l_uh"] * 1e-6 * 20e-6) ** 0.5), rel=1e-5)
    assert len(bk["cannot_show"]) >= 4 and "encrypted" in " ".join(bk["cannot_show"])
    assert any(p == 16 for _, p, _ in bk["stability_statements"])


def test_option_500khz_variant_for_u17_hand(mods, bk):
    o = bk["options"]["1V0"]["variant_500khz"]["33 uH"]
    v_lo = _vout_hand(68e3, 100e3, DS.LMR_VFB["min"], -1, _dt(mods, *RAIL_REFS["1V0"]))
    assert o["variant"] == "X" and o["fsw_hz"]["max"] == DS.LMR_FSW["X"]["max"]               # p5 fSW1(CCM) 450 / 500 / 560 kHz
    assert o["on_time"]["t_on_worst_s"] == pytest.approx(v_lo / (VIN_HI * DS.LMR_FSW["X"]["max"]), rel=1e-9)   # about 139 ns
    assert o["on_time"]["ok_worst"] and not o["on_time"]["foldback_in_range_worst"]
    # ripple doubles for the same L, still below the 20 % ratio at 33 uH; 3.3 uH puts it inside 20 to 60 %
    assert o["ripple"]["pp_typ_a"] == pytest.approx(1.008 * (12 - 1.008) / (12 * 33e-6 * 500e3), rel=1e-9)
    assert not bk["options"]["1V0"]["variant_500khz"]["33 uH"]["ripple"]["all_in_range"]
    assert bk["options"]["1V0"]["variant_500khz"]["3.3 uH"]["ripple"]["all_in_range"]


def test_option_u17_from_5v6_hand(mods, bk, nl, loads):
    f = bk["options"]["1V0"]["fed_from_5v6"]
    v56 = DS.LMR_VFB["typ"] * (1 + 100 / 12)
    assert f["vin_v"]["typ"] == pytest.approx(v56)
    t = f["u17"]["33 uH"]["on_time"]
    assert t["t_on_typ_s"] == pytest.approx(1.008 / (v56 * F_TYP), rel=1e-9)          # 163 ns
    assert t["ok_worst"] and not t["foldback_in_range_worst"]
    # the EN pin of U17 is on the 12 V net: with VIN on 5V6 it would be 6.4 V above VIN (p4: VIN + 0.3 V maximum)
    assert nl.byref["U17"]["5"] == "/power/12V" == f["en_pin"]["en_net_today"]
    assert 12.0 - v56 > 0.3
    # U19 takes the added load: U17 output power over (5.6 V x efficiency); at least 1.008 x I(1V0) / 5.6 A at max
    i10 = loads["rails"]["1V0"]["dc_max_with_floor_a"]
    assert f["added_load_on_5v6_a"]["max"] > 1.008 * i10 / 5.6
    assert f["added_load_on_5v6_a"]["max"] < 1.008 * i10 / 5.6 / 0.7
    u19 = f["u19_with_extra_load"]["33 uH"]
    assert u19["load_a"]["max"] == pytest.approx(bk["rails"]["5V6"]["load_a"]["max"] + f["added_load_on_5v6_a"]["max"])


def test_inductor_options_move_the_ripple_ratio_into_range_where_the_sheet_says(bk):
    # at 1.1 MHz: 3V8 3.3 uH and 5V6 4.7 uH sit inside 20 to 60 % at every corner (the sheet's table: 3.3 and 4.7 uH);
    # 1V0 needs about 2.2 uH and still has its low corner at 14 %
    assert bk["options"]["3V8"]["inductor"]["3.3 uH"]["ripple"]["all_in_range"]
    assert bk["options"]["5V6"]["inductor"]["4.7 uH"]["ripple"]["all_in_range"]
    assert not bk["options"]["1V0"]["inductor"]["2.2 uH"]["ripple"]["all_in_range"]
    assert 0.12 < bk["options"]["1V0"]["inductor"]["2.2 uH"]["ripple"]["k_min"] < 0.15
    # a smaller L raises the peak current but every APS0650 row of 15 uH or less keeps Isat above the 5.1 A limit
    for rail in RAILS:
        for l in ("2.2", "3.3", "4.7", "6.8", "8.2", "10"):
            p = bk["options"][rail]["inductor"][f"{l} uH"]["peak"]
            assert not p["fault_saturates_at_ilim_max"], (rail, l)
        assert bk["options"][rail]["inductor"]["15 uH"]["peak"]["fault_saturates_at_ilim_max"]


def test_sources_cited_by_the_buck_model_are_in_the_manifest(bk):
    ids = {e["id"] for e in yaml.safe_load(open(ROOT / "datasheets" / "manifest.yaml"))["entries"]}
    for sid in ("ti-lmr51420-datasheet", "coilank-aps-series-datasheet", "samsung-cl21a106kaynnne-sheet",
                "dk-0402wgf6802tce", "ti-lmr51420xf-pspice"):
        assert sid in ids, sid
    assert bk["inductor"]["manifest_id"] in ids
    assert "ambient only" in bk["local_temperature"] or "local_temperature.csv" in bk["local_temperature"]


# ---- step 3: the regulators U20 to U25 and U39 ------------------------------------------------------------------
@pytest.fixture(scope="module")
def rg(mods):
    return mods["regulators"].build()


def _bias(volts):
    """Change of capacitance of the CL21A106KAYNNN at a DC voltage (fraction), read from the vendor-plot CSV."""
    import csv

    import numpy as np
    rows = list(csv.DictReader(open(HERE / "dcbias_cl21a106.csv")))
    v = np.array([float(x["dc_volts"]) for x in rows])
    c = np.array([float(x["delta_c_percent"]) for x in rows]) / 100
    return float(np.interp(volts, v, c))


def _adj(top, bot, vref, tol_ref, ifb, sign, dt):
    """Adjustable output at a corner: the reference +-tol_ref, the divider +-1 % with 100 ppm/C over dt kelvin from 25 C,
    and the feedback-pin current through the top resistor; worked here."""
    rt = top * (1 + sign * 0.01) * (1 + sign * DS.R_TCR * dt)
    rb = bot * (1 - sign * 0.01) * (1 - sign * DS.R_TCR * dt)
    return vref * (1 + sign * tol_ref) * (1 + rt / rb) + sign * ifb * rt


def _ldo_inputs(mods, bk, loads, case="local_worst"):
    """Input voltage corners of the source rails, worked here: buck Vfb corners less / plus half the ripple; the 12 V
    less the FB11 drop (0.020 ohm max, tdk sheet p1) at the 12 V current at the lowest supply."""
    out = {}
    for rail, (top, bot) in (("3V8", (100e3, 18.7e3)), ("5V6", (100e3, 12e3))):
        dt = _dt(mods, *RAIL_REFS[rail], case=case)
        dv = bk["rails"][rail]["by_case"][case]["dv_worst_v"]
        out[rail] = dict(min=_vout_hand(top, bot, DS.LMR_VFB["min"], -1, dt) - dv / 2, typ=DS.LMR_VFB["typ"] * (1 + top / bot),
                         max=_vout_hand(top, bot, DS.LMR_VFB["max"], +1, dt) + dv / 2)
    i12 = loads["fb11"]["i12_max_at_min_supply_mA"] / 1000
    out["12V"] = dict(min=11.4 - DS.FB11_DCR_MAX * i12, typ=12.0, max=12.6)
    return out


def test_regulator_model_depends_on_the_netlist_and_fails_when_it_differs(mods, nl):
    g = mods["regulators"]
    assert g.check_expected(nl) == []
    # the MPN, a moved input pin, a removed output capacitor, a changed divider value and an added capacitor each fail
    comps = {k: dict(v) for k, v in nl.comps.items()}
    comps["U39"]["mpn"] = "LP5907MFX-2.8/NOPB"
    assert any("U39" in m for m in g.check_expected(mods["netlist"].Netlist(comps, nl.nets)))
    nets = {n: [(r, p) for r, p in nodes if r != "C100"] for n, nodes in nl.nets.items()}
    assert any("U22" in m for m in g.check_expected(mods["netlist"].Netlist(nl.comps, nets)))
    comps = {k: dict(v) for k, v in nl.comps.items()}
    comps["R307"]["value"] = "10k"
    assert any("U21" in m for m in g.check_expected(mods["netlist"].Netlist(comps, nl.nets)))
    comps = {k: dict(v) for k, v in nl.comps.items()}
    comps["C104"]["value"] = "10u"                       # a DNP capacitor of the 1V8 output is fitted
    assert any("U23" in m for m in g.check_expected(mods["netlist"].Netlist(comps, nl.nets)))
    # the netlist facts the model rests on, written here: the regulator nets
    assert nl.byref["U21"]["1"] == "/10V" and nl.byref["U21"]["5"] == "/power/12V"
    assert nl.byref["U22"]["6"] == "/power/5V6" and nl.byref["U22"]["1"] == "/5V"
    assert nl.byref["U23"]["1"] == "/1V8" and nl.byref["U24"]["1"] == "/3V3A" and nl.byref["U25"]["1"] == "/3V3D"
    assert nl.byref["U20"]["5"] == "/3V0" and nl.byref["U39"]["5"] == "/fpga/adc/3V0"
    for u in ("U20", "U39", "U23", "U24", "U25"):
        assert "/3V8" in nl.byref[u].values()


def test_regulator_output_voltage_corners_hand(mods, rg):
    for ref, (top, bot) in (("U22", (18e3, 2e3)), ("U23", (49.9e3, 18.7e3)), ("U24", (18.7e3, 3.3e3))):
        dt = _dt(mods, *REG_REFS[ref])
        v = rg["regulators"][ref]["vout_v"]
        assert v["typ"] == pytest.approx(DS.LD_VADJ * (1 + top / bot))                       # R1 = R2 (VOUT / VADJ - 1), p4
        assert v["min"] == pytest.approx(_adj(top, bot, DS.LD_VADJ, DS.LD_VOUT_TOL, 100e-9, -1, dt), rel=1e-9)
        assert v["max"] == pytest.approx(_adj(top, bot, DS.LD_VADJ, DS.LD_VOUT_TOL, 100e-9, +1, dt), rel=1e-9)
    # TPS7A4901: VFB 1.185 V (ti-tps7a49 p6, equation 2 of p14), +-2.5 % of VOUT (p6): the one reference of the analysis
    # (ana-12 step 4: the model had also used 1.188 V, the NR/SS-pin reference of the same table)
    v = rg["regulators"]["U21"]["vout_v"]
    dt = _dt(mods, *REG_REFS["U21"])
    assert mods["currents"].VREF_TPS7A == DS.TPS_VFB
    assert mods["currents"].V["10V"] == pytest.approx(DS.TPS_VFB * (1 + 150 / 20))
    assert "VREF_TPS" not in "".join(l for l in open(HERE / "regulators.py") if "vref_typ=" in l and "1.18" in l)
    assert v["typ"] == pytest.approx(DS.TPS_VFB * (1 + 150 / 20)) and round(v["typ"], 2) == 10.07
    assert rg["regulators"]["U21"]["vout_v"]["typ"] == pytest.approx(mods["currents"].V["10V"], rel=1e-12)
    assert v["min"] == pytest.approx(_adj(150e3, 20e3, DS.TPS_VFB, DS.TPS_VOUT_TOL, 100e-9, -1, dt), rel=1e-9)
    assert v["max"] == pytest.approx(_adj(150e3, 20e3, DS.TPS_VFB, DS.TPS_VOUT_TOL, 100e-9, +1, dt), rel=1e-9)
    for ref, nom in (("U20", 3.0), ("U39", 3.0), ("U25", 3.3)):                        # fixed: +-2 % over temperature
        v = rg["regulators"][ref]["vout_v"]
        tol = DS.LD_VOUT_TOL if ref == "U25" else DS.LP_VOUT_TOL
        assert (v["min"], v["typ"], v["max"]) == pytest.approx((nom * (1 - tol), nom, nom * (1 + tol)))


HEADROOM = {  # ref: (input rail, the highest set point at a divider temperature step, divider refs, Vdo typ V, Vdo max V)
    # dropout (ana-12 step 2): the sheet's figure at the rated current at every load: LD39200 p6 (Table 5: 135 typ, 250 max
    # mV at 2 A; Table 6, p7: 130 typ for the fixed 3.3 V), LP5907 p5 (250 mV max, no typical for SOT-23), TPS7A49 p6
    # (333 typ, 600 max mV at 150 mA)
    "U24": ("3V8", lambda dt: _adj(18.7e3, 3.3e3, DS.LD_VADJ, DS.LD_VOUT_TOL, 100e-9, +1, dt), "U24", DS.LD_VDO["typ"], DS.LD_VDO["max"]),
    "U22": ("5V6", lambda dt: _adj(18e3, 2e3, DS.LD_VADJ, DS.LD_VOUT_TOL, 100e-9, +1, dt), "U22", DS.LD_VDO["typ"], DS.LD_VDO["max"]),
    "U25": ("3V8", lambda dt: 3.3 * (1 + DS.LD_VOUT_TOL), None, DS.LD_VDO["typ_fixed"], DS.LD_VDO["max"]),
    "U20": ("3V8", lambda dt: 3.0 * (1 + DS.LP_VOUT_TOL), None, DS.LP_VDO_MAX, DS.LP_VDO_MAX),
    "U21": ("12V", lambda dt: _adj(150e3, 20e3, DS.TPS_VFB, DS.TPS_VOUT_TOL, 100e-9, +1, dt), "U21", DS.TPS_VDO["typ"], DS.TPS_VDO["max"]),
}


def test_headroom_hand_in_the_typical_and_the_three_temperature_cases(mods, bk, loads, rg):
    """Vin_min - Vout_max - Vdo with the sheet's dropout at every load, at typical, over tolerance/supply/ambient, and with
    the local temperature of the typical and of the worst-case board on top (the divider clamped at 155 C)."""
    for ref, (rail, vmax, div, vdo_typ, vdo_max) in HEADROOM.items():
        h = rg["regulators"][ref]["headroom"]
        for case in ("ambient", "local_typ", "local_worst"):
            vin = _ldo_inputs(mods, bk, loads, case)
            dt = _dt(mods, *REG_REFS[div], case=case) if div else 0.0
            hand = vin[rail]["min"] - vmax(dt) - vdo_max
            assert h["cases"][case]["margin_v"] == pytest.approx(hand, rel=1e-9), (ref, case)
            assert h["cases"][case]["ok"] == (hand >= 0)
        # the headline is the worst case, the over-tolerance figure is the ambient case
        assert h["margin_worst_v"] == pytest.approx(h["cases"]["local_worst"]["margin_v"], rel=1e-12)
        assert h["margin_tol_v"] == pytest.approx(h["cases"]["ambient"]["margin_v"], rel=1e-12)
        # nothing is scaled with the load: the dropout used is the sheet's maximum, whatever the current
        assert h["vdo_max_at_max_load_v"] == vdo_max
        # each case is at least as bad as the one before it
        hc = h["cases"]
        assert hc["typ"]["margin_v"] >= hc["ambient"]["margin_v"] >= hc["local_typ"]["margin_v"] >= hc["local_worst"]["margin_v"]
    # the typical case: typical input and set point and the typical dropout; 3V8 typ 3.809 V into 3.3 V less 130 mV (U25)
    assert rg["regulators"]["U25"]["headroom"]["cases"]["typ"]["margin_v"] == pytest.approx(DS.LMR_VFB["typ"] * (1 + 100 / 18.7) - 3.3 - DS.LD_VDO["typ_fixed"],
                                                                                         rel=1e-9)
    assert rg["regulators"]["U25"]["headroom"]["margin_typ_v"] == pytest.approx(
        rg["regulators"]["U25"]["headroom"]["cases"]["typ"]["margin_v"], rel=1e-12)
    # the 3V8 and 12 V inputs are far below the operating maximum of every sheet; the 5V6 into the LD39200 is 6.0 V max (p6)
    vin = _ldo_inputs(mods, bk, loads)
    h = {r: rg["regulators"][r]["headroom"] for r in HEADROOM}
    assert h["U22"]["vin_max_margin_v"] == pytest.approx(DS.LD_VIN_OP[1] - vin["5V6"]["max"], rel=1e-9)
    assert h["U20"]["vin_max_margin_v"] == pytest.approx(DS.LP_VIN_OP[1] - vin["3V8"]["max"], rel=1e-9)
    assert h["U21"]["vin_max_margin_v"] == pytest.approx(DS.TPS_VIN_OP[1] - 12.6)
    # the sheets specify the accuracy band for VIN >= VOUT + 1 V: only U21 and U23 (and none of the 3V8 to 3V0 and 3V3
    # rails) have that margin at the lowest input
    assert [r for r in rg["regulators"] if rg["regulators"][r]["headroom"]["accuracy_condition_met"]] == ["U21", "U23"]


def test_the_output_of_a_regulator_out_of_regulation_follows_its_input_hand(mods, bk, loads, rg):
    """When the margin is negative the output is Vin_min - Vdo, against the lowest supply of the loads on the output:
    ADL5802 4.75 V (adi-adl5802 p3; QPA9501 3.15 V p2, ADF4158 VP 3.3 V p4) on 5 V, LT6232 3.0 V (p4; ADF4158 2.7 V p4) on 3V3A."""
    for ref, floor in (("U22", 4.75), ("U24", 3.0)):
        h = rg["regulators"][ref]["headroom"]
        rail = HEADROOM[ref][0]
        assert h["load_floor"]["v"] == floor
        for case in ("ambient", "local_typ", "local_worst"):
            c = h["cases"][case]
            vin_min = _ldo_inputs(mods, bk, loads, case)[rail]["min"]
            assert c["dropout_output_v"] == pytest.approx(vin_min - DS.LD_VDO["max"], rel=1e-9)
            if c["margin_v"] < 0:          # a unit with the highest set point cannot hold it; its output is the input less dropout
                assert c["dropout_output_v"] < c["vout_v"]
                assert c["load_margin_v"] == pytest.approx(vin_min - DS.LD_VDO["max"] - floor, rel=1e-9)
                assert c["load_ok"] == (c["load_margin_v"] >= 0)
            else:
                assert c["load_margin_v"] is None
    # an output whose loads are not on file has no judgement (U25: step 3 lists its loads)
    assert rg["regulators"]["U25"]["headroom"]["load_floor"] is None


def test_dropout_curve_of_the_sheet_beside_the_bound_hand(mods, bk, loads, rg):
    """Where the sheet prints a typical dropout curve down to the load, the margin with it: TPS7A49 Figure 10 at 10 mA
    (125 mV at 125 C, p8) for U21's few mA; LD39200 Figure 9 at 1 A (85 mV at 125 C, p11) for loads up to 1 A; the LP5907
    has no curve."""
    vin = _ldo_inputs(mods, bk, loads)
    for ref, vdo in (("U21", 0.125), ("U22", 0.085), ("U24", 0.085), ("U25", 0.085)):
        rail, vmax, div, _t, _m = HEADROOM[ref]
        h = rg["regulators"][ref]["headroom"]
        dt = _dt(mods, *REG_REFS[div]) if div else 0.0
        assert h["margin_curve_v"] == pytest.approx(vin[rail]["min"] - vmax(dt) - vdo, rel=1e-9)
        assert h["margin_curve_v"] > h["margin_worst_v"]           # the curve is below the sheet's maximum
    assert rg["regulators"]["U20"]["headroom"]["margin_curve_v"] is None
    # a load above the curve's current has no curve margin (U23 is at 288 mA of the 1 A the curve covers: it has one;
    # a load above 1 A would not)
    assert rg["regulators"]["U23"]["headroom"]["dropout_curve"]["upto_a"] == 1.0


def test_electrical_corners_clamp_the_local_temperature_at_the_rated_maximum(mods):
    """The divider resistors are rated to 155 C (dk-0402wgf6802tce p5): a hotter local temperature is a thermal finding, not
    an electrical corner. Typical case and worst case are clamped; the ambient case never reaches it."""
    import csv
    with (HERE / "local_temperature.csv").open() as f:
        rows = {r["refdes"]: r for r in csv.DictReader(f)}
    B = mods["bucks"]
    assert B.R_T_MAX_C == DS.R_T_MAX_C
    for ref in [r for pair in list(RAIL_REFS.values()) + list(REG_REFS.values()) for r in pair]:
        raw_worst, raw_typ = float(rows[ref]["t_local_max_c"]), float(rows[ref]["t_local_typ_max_c"])
        assert B.part_temps(ref, "local_worst") == (0.0, min(raw_worst, DS.R_T_MAX_C))
        assert B.part_temps(ref, "local_typ") == (0.0, min(raw_typ, DS.R_T_MAX_C))
        assert B.part_temps(ref, "local_worst", clamp=False) == (0.0, raw_worst)
        assert B.part_temps(ref, "ambient") == (0.0, 70.0)
        assert B.part_temps(ref, "local_worst")[1] <= DS.R_T_MAX_C
    # a part with no rated maximum in an electrical corner (a capacitor) is not clamped
    assert B.part_temps("C76", "local_worst") == B.part_temps("C76", "local_worst", clamp=False)
    # the clamp bites: the output corner of a divider above the rating equals the one computed at exactly 155 C
    top, bot = "R43", "R44"
    if float(rows[top]["t_local_max_c"]) > DS.R_T_MAX_C and float(rows[bot]["t_local_max_c"]) > DS.R_T_MAX_C:
        assert mods["regulators"].vout_corners("U22", "local_worst")["max"] == pytest.approx(
            _adj(18e3, 2e3, DS.LD_VADJ, DS.LD_VOUT_TOL, 100e-9, +1, DS.R_T_MAX_C - 25.0), rel=1e-9)


def test_regulator_power_does_not_depend_on_the_local_temperature(mods, monkeypatch):
    """The loop regulators.json -> thermal.json -> local_temperature.csv -> regulators.json is broken at the power: the
    dissipation thermal.py reads is the ambient case, so a hotter board changes the worst-board output voltages and
    headroom but not the power (run.py then reaches its fixed point)."""
    B, G = mods["bucks"], mods["regulators"]
    base = {r: G.evaluate(r) for r in ("U22", "U24", "U21")}
    hotter = {k: (v[0], v[1] + 10.0, v[2] + 10.0) for k, v in B.LOCAL.items()}
    monkeypatch.setattr(B, "LOCAL", hotter)
    for ref, r0 in base.items():
        r1 = G.evaluate(ref)
        assert r1["dissipation"]["p_worst_w"] == r0["dissipation"]["p_worst_w"], ref
        assert r1["dissipation"]["p_typ_w"] == r0["dissipation"]["p_typ_w"], ref
        assert r1["headroom"]["cases"]["ambient"]["margin_v"] == r0["headroom"]["cases"]["ambient"]["margin_v"], ref
    # while the local case does move (U24's divider is below the clamp at the typical board: 10 K more moves its output)
    assert G.evaluate("U24")["headroom"]["cases"]["local_typ"]["margin_v"] != base["U24"]["headroom"]["cases"]["local_typ"]["margin_v"]


def test_run_driver_orders_the_models_and_names_the_loop():
    """analysis/31_power/run.py: every model it names exists, the loop is the five-file cycle, and its help works."""
    import subprocess
    sys.path.insert(0, str(HERE))
    try:
        run = importlib.import_module("run")
    finally:
        sys.path.remove(str(HERE))
        sys.modules.pop("run", None)
    for name in run.PRE + run.LOOP + run.POST:
        assert (HERE / f"{name}.py").exists(), name
    # the FPGA core current is in the loop: vccint.py reads the junction temperature thermal.json gives (ana-12 step 4)
    assert run.LOOP == ["vccint", "loads", "bucks", "regulators", "thermal", "temperature_audit"]
    assert {p.name for p in run.LOOP_FILES} == {"vccint.json", "loads.json", "bucks.json", "regulators.json", "thermal.json",
                                                "local_temperature.csv", "temperature_audit.csv"}
    out = subprocess.run([sys.executable, str(HERE / "run.py"), "--help"], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0 and "--max-iter" in out.stdout and "--from" in out.stdout


def test_regulator_loads_against_ratings_hand(table, loads, rg):
    cons, rows, problems = table
    kids = lambda u: [r for r in rows if len(r["path"]) > 1 and r["path"][-1] == u]
    for u, rating in (("U20", DS.LP_IOUT_MAX), ("U39", DS.LP_IOUT_MAX), ("U21", DS.TPS_IOUT_MAX), ("U22", DS.LD_IOUT_MAX), ("U23", DS.LD_IOUT_MAX), ("U24", DS.LD_IOUT_MAX), ("U25", DS.LD_IOUT_MAX)):
        mx = sum(r["max"] or 0 for r in kids(u)) / 1000
        lc = rg["regulators"][u]["load_check"]
        if u != "U22":                                                     # U22 adds the QPA9501 floor (650 mA)
            assert lc["max_a"] == pytest.approx(mx, abs=1e-6), u
        assert lc["rating_a"] == rating
        assert lc["max_fraction"] == pytest.approx(lc["max_a"] / rating)
        assert lc["ok"] and lc["margin_a"] == pytest.approx(rating - lc["max_a"])
    lc = rg["regulators"]["U22"]["load_check"]
    assert lc["max_a"] == pytest.approx(0.65 + sum(r["max"] or 0 for r in kids("U22")) / 1000)   # the 22 dBm floor
    assert lc["complete"] is False and lc["max_known_only_a"] < 0.35
    assert all(rg["regulators"][u]["load_check"]["complete"] for u in ("U20", "U21", "U23", "U24", "U25", "U39"))
    # U20 carries 200 mA of 250 mA; its short-circuit limit minimum equals the rating (p5: 250 mA min at 25 C)
    assert rg["regulators"]["U20"]["load_check"]["max_a"] == pytest.approx(0.065 + 0.034 + 0.018 + 0.065 + 0.018)
    assert rg["regulators"]["U20"]["load_check"]["ilim_min_a"] == DS.LP_ISC_MIN
    assert rg["regulators"]["U39"]["load_check"]["max_a"] == pytest.approx(0.095204)


def test_dissipation_hand(mods, bk, loads, rg):
    # the power is the ambient case (highest input, lowest set point, no local temperature: it is what makes the local
    # temperature, ana-12 step 2), not the worst-board case
    dt = _dt(mods, *REG_REFS["U23"], case="ambient")
    vin = _ldo_inputs(mods, bk, loads, "ambient")
    ld = loads["ldo_loads_mA"]
    # U23, 3V8 to 1.8 V in a DFN8 (40 C/W): pass element plus the maximum quiescent current at the load (linear
    # between 0.3 mA at 0 A and 3 mA at 2 A, p7)
    i = ld["U23"]["max_with_floor"] / 1000
    vmin = _adj(49.9e3, 18.7e3, DS.LD_VADJ, DS.LD_VOUT_TOL, 100e-9, -1, dt)
    iq = DS.LD_IQ[0][2] + (DS.LD_IQ[1][2] - DS.LD_IQ[0][2]) * i / DS.LD_IOUT_MAX
    p = (vin["3V8"]["max"] - vmin) * i + vin["3V8"]["max"] * iq
    d = rg["regulators"]["U23"]["dissipation"]
    assert d["p_worst_w"] == pytest.approx(p, rel=1e-9) and 0.6 < p < 0.7
    # the junction is the board under the part (local_temperature.csv, worst case, without the part's own rise) plus p x theta
    import csv
    with (HERE / "local_temperature.csv").open() as f:
        plate = next(float(r["t_plate_worst_max_c"]) for r in csv.DictReader(f) if r["refdes"] == "U23")
    assert d["tj_hot_c"] == pytest.approx(plate + DS.LD_RTH_JA["DFN8 4x4"] * p, rel=1e-9) and d["ok"] == (d["tj_hot_c"] <= DS.LD_TJ_MAX)
    # U20, SOT-23 (193.4 C/W): 3.96 V to 2.94 V at 200 mA, IQ 25 uA at 0 and 425 uA at 250 mA (p5)
    i = ld["U20"]["max_with_floor"] / 1000
    iq = DS.LP_IQ[0][2] + (DS.LP_IQ[1][2] - DS.LP_IQ[0][2]) * i / DS.LP_IOUT_MAX
    p = (vin["3V8"]["max"] - 3.0 * 0.98) * i + vin["3V8"]["max"] * iq
    d = rg["regulators"]["U20"]["dissipation"]
    assert d["p_worst_w"] == pytest.approx(p, rel=1e-9)
    with (HERE / "local_temperature.csv").open() as f:
        plate = next(float(r["t_plate_worst_max_c"]) for r in csv.DictReader(f) if r["refdes"] == "U20")
    assert d["tj_hot_c"] == pytest.approx(plate + DS.LP_RTH_JA * p, rel=1e-9)
    assert d["ta_max_c"] == pytest.approx(DS.LP_TJ_MAX - DS.LP_RTH_JA * p, rel=1e-9)
    assert d["margin_k"] == pytest.approx(125.0 - (plate + DS.LP_RTH_JA * p), rel=1e-9)
    # U25 is a DFN6 (55 C/W), U22 a DFN8; the typical power is below the worst case for every regulator
    assert rg["regulators"]["U25"]["dissipation"]["rth_ja_c_per_w"] == DS.LD_RTH_JA["DFN6 3x3"]
    assert rg["regulators"]["U22"]["dissipation"]["rth_ja_c_per_w"] == DS.LD_RTH_JA["DFN8 4x4"]
    for ref, r in rg["regulators"].items():
        assert r["dissipation"]["p_worst_w"] > r["dissipation"]["p_typ_w"] > 0, ref
        # at the worst-case board temperature (150 C and more under every part) no regulator is inside its limit; at the 70 C
        # ambient alone every bound was (ta_max_c above 70 C)
        d = r["dissipation"]
        assert d["ok"] == (d["tj_hot_c"] <= d["tj_max_c"]) and d["margin_k"] == pytest.approx(d["tj_max_c"] - d["tj_hot_c"]), ref
    assert "ambient" in rg["local_temperature"] or "local_temperature.csv" in rg["local_temperature"]


def test_output_capacitance_u20_lp5907_hand(mods, rg):
    # 10 uF 0805 X5R at 2.94 to 3.06 V; limits 0.7 to 10 uF (ti-lp5907 p6)
    c = rg["regulators"]["U20"]["capacitance"]
    lo = 10 * (1 + _bias(3.06) - 0.02) * 0.9 * (1 - DS.X5R_TCC)           # -10 %, X5R class -15 %, reading error -2 %
    hi = 10 * (1 + _bias(2.94) + 0.02) * 1.1 * 1.15
    assert c["c_min_shown_uF"] == pytest.approx(lo, rel=1e-9) and 5 < lo < 6
    assert c["c_max_uF"] == pytest.approx(hi, rel=1e-9) and hi < 10                 # just inside the 10 uF maximum
    assert c["c_typ_uF"] == pytest.approx(10 * (1 + _bias(3.0)), rel=1e-9)
    assert c["min_demonstrated"] and c["max_ok"] and c["hi_is_stated_limit"]
    assert 10 * 1.1 > 10          # without the derating the +10 % part is 11 uF: the DC bias keeps it under the maximum


def test_output_capacitance_u21_tps7a49_fails_its_minimum_hand(mods, rg):
    # 10 uF 25 V X5R at 10.1 V loses about 77 %: the TPS7A49 minimum is 2.2 uF (p5, p14)
    dt = _dt(mods, *REG_REFS["U21"])
    vmax = _adj(150e3, 20e3, DS.TPS_VFB, DS.TPS_VOUT_TOL, 100e-9, +1, dt)
    c = rg["regulators"]["U21"]["capacitance"]
    lo = 10 * (1 + _bias(vmax) - 0.02) * 0.9 * 0.85
    assert lo < DS.TPS_COUT_MIN
    # the 100 nF 16 V part (no curve on file) adds its bounded share (ana-01 audit): twice the curve's loss at 10.1 x 25/16 V,
    # capped at 80 %; the upper bound takes it at tolerance and class only, no bias loss
    assert c["c_min_shown_uF"] == pytest.approx(lo + 0.1 * (1 - min(0.8, -2 * _bias(vmax * 25 / 16))) * 0.9 * 0.85, rel=1e-6)
    assert c["c_min_shown_uF"] < DS.TPS_COUT_MIN
    upper = 10 * (1 + _bias(vmax) - 0.02) * 0.9 * 0.85 + 0.1 * 0.9 * 0.85
    assert c["c_min_upper_uF"] == pytest.approx(upper, rel=1e-9) and upper < DS.TPS_COUT_MIN
    assert not c["min_demonstrated"] and not c["min_possible"]
    # typical: 10 uF at 10.1 V plus 0.1 uF, close to the minimum
    assert c["c_typ_uF"] == pytest.approx(10 * (1 + _bias(DS.TPS_VFB * 8.5)) + 0.1, rel=1e-9)
    assert DS.TPS_COUT_MIN < c["c_typ_uF"] < 2.5
    assert "below the sheet's minimum" in c["verdict"]
    # the feedback network passes more than the 5 uA the sheet asks for (p6 note 2): 10.1 V / 170 kohm
    fb = rg["regulators"]["U21"]["feedback_current"]
    assert fb["i_a"] == pytest.approx(DS.TPS_VFB * 8.5 / 170e3) and fb["i_a"] > 5e-6


def test_output_capacitance_option_adds_capacitors_to_u21_hand(mods, rg):
    dt = _dt(mods, *REG_REFS["U21"])
    vmax = _adj(150e3, 20e3, DS.TPS_VFB, DS.TPS_VOUT_TOL, 100e-9, +1, dt)
    one = 10 * (1 + _bias(vmax) - 0.02) * 0.9 * 0.85
    base = rg["regulators"]["U21"]["capacitance"]["c_min_shown_uF"]
    for k in (1, 2, 3):
        o = rg["options"]["U21"][f"+{k} x 10 uF 25 V X5R 0805 (CL21A106KAYNNNE)"]
        assert o["c_min_shown_uF"] == pytest.approx(base + k * one, rel=1e-9)
    # one added 10 uF is enough: 2 x 1.45 uF from the curve plus the 100 nF is above 2.2 uF
    assert rg["options"]["U21"]["+1 x 10 uF 25 V X5R 0805 (CL21A106KAYNNNE)"]["min_demonstrated"]
    assert base + one > DS.TPS_COUT_MIN > base


def test_output_capacitance_u39_has_no_curve_and_the_allowed_loss_is_stated_hand(rg):
    # 2 x 1 uF 0603 (50 V) and 4 x 100 nF 0402: no DC-bias curve on file for either, so nothing is shown; the upper
    # bound of the minimum is the nominal total at tolerance and class; the LP5907 minimum is 0.7 uF (p6)
    # ana-01 audit: they now take the bounded rule (twice the curve's loss at the same fraction of the rating, at most 80 %):
    # the 1 uF 50 V parts at 3.08 V x 25/50, the 100 nF 16 V parts at the 80 % cap; that shows the 0.7 uF minimum, on an
    # assumed rule (the curve of either part settles it)
    c = rg["regulators"]["U39"]["capacitance"]
    upper = (2 * 1.0 + 4 * 0.1) * 0.9 * 0.85
    assert c["c_min_upper_uF"] == pytest.approx(upper, rel=1e-9)
    assert DS.LP_COUT[0] < c["c_min_shown_uF"] < upper and c["min_demonstrated"] and c["min_possible"]
    assert c["c_min_shown_uF"] == pytest.approx(sum(x["c_min_shown"] for x in c["caps"]), rel=1e-9)
    assert c["uncurved_loss_allowed"] is None
    assert "met" in c["verdict"]
    assert c["n_curve_caps"] == 0 and c["c_max_uF"] < 10


def test_output_capacitance_ld39200_against_figure_20_hand(mods, rg):
    dt = _dt(mods, *REG_REFS["U22"])
    # U22: 10 uF at 4.8 to 5.2 V (derated about 50 %): inside 1 to 22 uF; ceramic ESR below the plot's lower edge
    vmax = _adj(18e3, 2e3, DS.LD_VADJ, DS.LD_VOUT_TOL, 100e-9, +1, dt)
    vmin = _adj(18e3, 2e3, DS.LD_VADJ, DS.LD_VOUT_TOL, 100e-9, -1, dt)
    c = rg["regulators"]["U22"]["capacitance"]
    assert c["c_min_shown_uF"] == pytest.approx(10 * (1 + _bias(vmax) - 0.02) * 0.9 * 0.85, rel=1e-9)
    assert c["c_max_uF"] == pytest.approx(10 * (1 + _bias(vmin) + 0.02) * 1.1 * 1.15, rel=1e-9)
    assert DS.LD_COUT[0] < c["c_min_shown_uF"] < c["c_typ_uF"] < c["c_max_uF"] < DS.LD_COUT[1] and c["min_demonstrated"] and c["max_ok"]
    assert c["limit_src"][1] == 13 and c["hi_is_stated_limit"] is False
    # the lower ESR edge of Figure 20 at about 5 uF is about 21 mohm (read from the plot), 10 mohm from 10 uF up; a
    # ceramic (3 to 10 mohm) lies below it
    assert 0.018 < c["esr_lower_edge_at_typ_c_ohm"] < 0.024 and c["mlcc_esr_ohm"][1] <= 0.010 < c["esr_lower_edge_at_typ_c_ohm"]
    assert "do not agree" in c["esr_note"]
    # U23 and U25 carry 68 and 73 uF of capacitors on the output net: beyond the 22 uF edge of the plot (not a stated
    # maximum), with the minimum met by the 10 uF part alone
    for ref, nominal in (("U23", 10 + 47 + 2 * 4.7 + 4 * 0.47), ("U25", 10 + 47 + 2 * 4.7 + 11 * 0.47 + 10 * 0.1)):
        c = rg["regulators"][ref]["capacitance"]
        assert c["nominal_uF"] == pytest.approx(nominal, rel=1e-6)
        assert c["min_demonstrated"] and not c["max_ok"] and "beyond the 22 uF edge" in c["verdict"]
        assert c["hi_is_stated_limit"] is False
    # U24: 10 uF plus 4 x 100 nF and 2 x 10 pF; U24's minimum is met
    c = rg["regulators"]["U24"]["capacitance"]
    assert c["min_demonstrated"] and c["max_ok"]


def test_regulator_sources_cited_are_in_the_manifest(rg):
    ids = {e["id"] for e in yaml.safe_load(open(ROOT / "datasheets" / "manifest.yaml"))["entries"]}
    for sid in ("ti-lp5907-datasheet", "ti-tps7a49-datasheet", "st-ld39200-datasheet", "tdk-mpz2012s101a-datasheet",
                "samsung-cl21a106kaynnne-sheet"):
        assert sid in ids, sid
    for ref, r in rg["regulators"].items():
        assert r["sheet"] in ids
        assert r["headroom"]["src"][0][0] in ids and r["capacitance"]["limit_src"][0] in ids, ref
        for src in (r["load_check"]["rating_src"], r["dissipation"]["rth_src"], r["dissipation"]["iq_src"]):
            assert src[0] in ids and isinstance(src[1], int) and src[1] >= 1, (ref, src)
    assert rg["fb11"]["src"][0] in ids


# ---- step 4: thermal --------------------------------------------------------------------------------------------
import math  # noqa: E402


@pytest.fixture(scope="module")
def th():
    """thermal.py imported fresh (it imports bucks, limits and the 20 file's plate model) with the committed outputs."""
    names = ("netlist", "limits", "bucks", "loads", "currents", "consumers", "vccint", "thermal")
    saved = {n: sys.modules.pop(n) for n in names if n in sys.modules}
    sys.path.insert(0, str(HERE))
    try:
        mod = importlib.import_module("thermal")
    finally:
        sys.path.remove(str(HERE))
        for n in names:
            sys.modules.pop(n, None)
        sys.modules.update(saved)
    return mod


@pytest.fixture(scope="module")
def tj(th):
    return json.loads(th.OUT.read_text())


@pytest.fixture(scope="module")
def geom(th):
    return json.loads(th.GEOM.read_text())


def _fd_plate(kt, h, a, b, r_eval=None, n=4000):
    """Second method for the plate of thermal.py: the radial fin equation T'' + T'/r = m^2 T (m^2 = 2 h / (k t)) from the
    source disc (radius a, flux P at r = a) to the insulated edge b, by RK4 on two basis solutions. Returns the
    temperature rise at a per watt, and at r_eval when given (C/W)."""
    m2 = 2.0 * h / kt

    def run(t0, d0):
        r, dr = a, (b - a) / n
        t, d, ts = t0, d0, [(a, t0)]
        for _ in range(n):
            def f(rr, tt, dd):
                return dd, m2 * tt - dd / rr
            k1 = f(r, t, d)
            k2 = f(r + dr / 2, t + dr / 2 * k1[0], d + dr / 2 * k1[1])
            k3 = f(r + dr / 2, t + dr / 2 * k2[0], d + dr / 2 * k2[1])
            k4 = f(r + dr, t + dr * k3[0], d + dr * k3[1])
            t += dr / 6 * (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0])
            d += dr / 6 * (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1])
            r += dr
            ts.append((r, t))
        return t, d, ts

    _, d1, ts1 = run(1.0, 0.0)           # u1: T(a) = 1, T'(a) = 0
    _, d2, ts2 = run(0.0, 1.0)           # u2: T(a) = 0, T'(a) = 1
    # T = A u1 + B u2 with T'(a) = B = -P / (2 pi a k t) at P = 1 W and T'(b) = 0
    big_b = -1.0 / (2 * math.pi * a * kt)
    big_a = -big_b * d2 / d1
    res = big_a
    if r_eval is None:
        return res
    i = min(range(len(ts1)), key=lambda k: abs(ts1[k][0] - r_eval))
    return res, big_a * ts1[i][1] + big_b * ts2[i][1]


def test_thermal_depends_on_the_netlist_and_fails_when_it_differs(th, nl):
    assert th.check_expected(nl) == []

    class NL2:
        comps = {**nl.comps, "U14": {**nl.comps["U14"], "mpn": "QPA9502TR13"}}
        byref, nets = nl.byref, nl.nets
    assert any("U14" in b for b in th.check_expected(NL2))
    class NL3:
        comps = {**nl.comps, "U22": {**nl.comps["U22"], "fp": "DFN-8-1EP_3x3mm_P0.8mm"}}
        byref, nets = nl.byref, nl.nets
    assert any("U22" in b for b in th.check_expected(NL3))


def test_bessel_k_with_fewer_steps_matches_the_fine_integration(th):
    pl = th.PL
    for nu in (0, 1):
        for x in (0.003, 0.05, 0.5, 3.0, 12.0):
            assert pl.bessel_k(nu, x) == pytest.approx(pl.bessel_k(nu, x, 4000), rel=1e-9)


def test_bessel_functions_against_tabulated_values(th):
    """Abramowitz & Stegun Table 9.8: K0(1) = 0.4210244382, K1(1) = 0.6019072302, I0(1) = 1.2660658778, I1(1) = 0.5651591040."""
    pl = th.PL
    assert pl.bessel_k(0, 1.0) == pytest.approx(0.4210244382, rel=1e-8)
    assert pl.bessel_k(1, 1.0) == pytest.approx(0.6019072302, rel=1e-8)
    assert pl.bessel_i(0, 1.0) == pytest.approx(1.2660658778, rel=1e-9)
    assert pl.bessel_i(1, 1.0) == pytest.approx(0.5651591040, rel=1e-9)


def test_plate_resistance_and_coupling_against_a_finite_difference_solution(th, tj, geom):
    """The Bessel solution of plate_physics.py against a second method (RK4 on the fin equation), the copper of the worst case."""
    b = math.sqrt(geom["board_area_mm2"] * 1e-6 / math.pi)
    kt = 385.0 * 2 * 17.5e-6                      # L2 and L5, 17.5 um each (the stack-up of the board)
    for a_mm, h in ((2.26, 10.0), (9.58, 10.0), (0.8, 7.0)):
        a = a_mm * 1e-3
        assert th.PL.plate_resistance(kt, h, a, b) == pytest.approx(_fd_plate(kt, h, a, b), rel=2e-4)
    # temperature above the average at r from a small source: full field less 1 / (2 h A)
    a, r, h = 0.0005, 0.02, 10.0
    full = _fd_plate(kt, h, a, b, r)[1]
    assert th.PL.plate_coupling(kt, h, r, b) == pytest.approx(full - 1.0 / (2 * h * math.pi * b * b), rel=0.02)


AIR_TABLE = ((300.0, 0.0263, 15.89e-6, 0.707), (350.0, 0.0300, 20.92e-6, 0.700),     # T (K), k (W/m K), nu (m2/s), Pr
             (400.0, 0.0338, 26.41e-6, 0.690), (450.0, 0.0373, 31.71e-6, 0.686))      # air at 1 atm, Incropera Table A.4


def _air(t_k):
    for (t0, k0, n0, p0), (t1, k1, n1, p1) in zip(AIR_TABLE, AIR_TABLE[1:]):
        if t0 <= t_k <= t1:
            f = (t_k - t0) / (t1 - t0)
            return k0 + f * (k1 - k0), n0 + f * (n1 - n0), p0 + f * (p1 - p0)
    raise ValueError(t_k)


def _still_air_hand(p_w, ta_c, area, bbox, orientation, eps=0.9, sigma=5.670e-8):
    """The board in open air as one plate with both faces: film coefficient (natural convection plus radiation) and the
    rise P / (2 h A), iterated to its fixed point; returns (h, rise)."""
    ta = ta_c + 273.15
    dt = p_w / (10.0 * 2 * area)
    for _ in range(500):
        ts = ta + dt
        tf = (ts + ta) / 2
        k, nu, pr = _air(tf)
        if orientation == "horizontal":
            lc = area / (2 * (bbox[0] + bbox[1]))
            ra = 9.81 / tf * dt * lc ** 3 / nu ** 2 * pr
            upper = 0.54 * ra ** 0.25 if ra < 1e7 else 0.15 * ra ** (1 / 3)
            hc = 0.5 * (upper + 0.27 * ra ** 0.25) * k / lc
        else:
            lc = bbox[1]
            ra = 9.81 / tf * dt * lc ** 3 / nu ** 2 * pr
            hc = (0.825 + 0.387 * ra ** (1 / 6) / (1 + (0.492 / pr) ** (9 / 16)) ** (8 / 27)) ** 2 * k / lc
        hr = eps * sigma * (ts ** 2 + ta ** 2) * (ts + ta)
        new = p_w / ((hc + hr) * 2 * area)
        if abs(new - dt) < 1e-7:
            break
        dt = 0.5 * dt + 0.5 * new
    return hc + hr, dt


def test_board_average_rise_and_powers_hand(th, tj, geom, loads, rg):
    area = geom["board_area_mm2"] * 1e-6
    # the RF subtracted is the output level the PA's supply current is specified for (22 dBm, qorvo p2), not the 24.4 dBm
    # required at the SMA: the current and the RF it delivers are one operating point
    p_rf = 10 ** (DS.QPA_FLOOR["at_dbm"] / 10) * 1e-3
    assert tj["inputs"]["p_rf_w"] == pytest.approx(p_rf, rel=1e-3) and 0.15 < p_rf < 0.16
    assert tj["inputs"]["rf_at_icc_dbm"] == DS.QPA_FLOOR["at_dbm"] and tj["inputs"]["tx_power_min_dbm"] == 24.4
    for case, key in (("typ", "typ"), ("worst", "max")):
        total = loads["budget"]["with_floor"][key]["p12_W"] - p_rf
        assert tj["powers"][key]["total_w"] == pytest.approx(total, abs=1e-3)
        h = tj["cases"][case]["h"]
        assert tj["cases"][case]["board_avg_rise_c"] == pytest.approx(total / (2 * h * area), abs=0.06)
    # ana-01 audit: the film coefficient of record is open still air at the board's own rise. Worked here by hand from the
    # board's area and bounding box and the textbook plate correlations (Incropera and DeWitt, Table A.4 air properties
    # interpolated, not the model's power laws; 9.6 horizontal plate, upper face 0.54 Ra^1/4 and lower face 0.27 Ra^1/4 with
    # L = A / perimeter; 9.4 vertical plate, Churchill-Chu with the long side upright), plus radiation eps sigma (Ts^2 +
    # Ta^2)(Ts + Ta) to the ambient, eps 0.9: the rise is P / (2 h A) at the h of that rise, iterated. The board is taken in
    # the worse of the two orientations (the lower h). Stated uncertainty of the correlations 10 %; the two agree to 1 %.
    bb = sorted(x * 1e-3 for x in geom["board_bbox_mm"])
    for case, key in (("typ", "typ"), ("worst", "max")):
        p_w = tj["powers"][key]["total_w"]
        by_orientation = {o: _still_air_hand(p_w, 70.0, area, bb, o) for o in ("horizontal", "vertical")}
        h_hand, rise_hand = min(by_orientation.values())            # the worse orientation: the lower h
        h, rise = tj["cases"][case]["h"], tj["cases"][case]["board_avg_rise_c"]
        assert h == pytest.approx(h_hand, rel=0.02), (case, by_orientation)
        assert rise == pytest.approx(rise_hand, abs=0.02 * rise_hand + 0.1), (case, by_orientation)
        assert rise == pytest.approx(p_w / (2 * h_hand * area), rel=0.02)
        # the model's own two orientations each against the hand value of the same one
        for o, (hh, _) in by_orientation.items():
            assert tj["inputs"]["h_still"][key][o]["h"] == pytest.approx(hh, rel=0.02), (case, o)
    # the film coefficient scales it: h = 7 and 15
    hw = tj["cases"]["worst"]["h"]
    assert tj["cases"]["worst_h7"]["board_avg_rise_c"] == pytest.approx(tj["cases"]["worst"]["board_avg_rise_c"] * hw / 7, abs=0.2)
    assert tj["cases"]["worst_h15"]["board_avg_rise_c"] == pytest.approx(tj["cases"]["worst"]["board_avg_rise_c"] * hw / 15, abs=0.2)
    # the listed parts do not dissipate more than the board
    for key in ("typ", "max"):
        assert 0 <= tj["powers"][key]["rest_w"] < tj["powers"][key]["total_w"]
        assert sum(tj["powers"][key]["p_w"].values()) + tj["powers"][key]["rest_w"] == pytest.approx(tj["powers"][key]["total_w"], abs=2e-3)


def test_pa_enabled_a_fraction_of_the_time_scales_its_heat_hand(th, tj, loads, rg):
    """Duty 0.5: the PA's own dissipation and RF halve; U22 carries half the PA current across its drop; the 5V6 buck loses
    half the PA's share; the board total is the 12 V input power less half the PA's input power and half its RF."""
    p_rf = 10 ** (DS.QPA_FLOOR["at_dbm"] / 10) * 1e-3
    full, half = th.part_powers(1.0)["max"], th.part_powers(0.5)["max"]
    i_pa = DS.QPA_FLOOR["max_mA"] / 1e3
    v_pa = full["pa_v"]
    assert half["p_w"]["U14"] == pytest.approx(0.5 * (v_pa * i_pa - p_rf), abs=1e-9)
    vin22 = rg["regulators"]["U22"]["vin_v"]["max"]
    assert full["p_w"]["U22"] - half["p_w"]["U22"] == pytest.approx(0.5 * i_pa * (vin22 - v_pa), abs=1e-6)
    eff = loads["budget"]["with_floor"]["max"]["buck_eff"]["5V6"]
    v56 = loads["rails"]["5V6"]["vout_v"]
    assert full["p_w"]["U19"] - half["p_w"]["U19"] == pytest.approx(0.5 * i_pa * v56 * (1 / eff - 1), abs=1e-6)
    # the 12 V power: the graph's input power for the PA's current plus the change of the inductor copper, DCR (I^2 - (I - d)^2)
    i56 = loads["budget"]["with_floor"]["max"]["rails_mA"]["5V6"] / 1000
    d = 0.5 * i_pa
    assert full["p12_w"] - half["p12_w"] == pytest.approx(d * v56 / eff + DS.IND_DCR_MAX * (i56 ** 2 - (i56 - d) ** 2), abs=1e-6)
    assert half["total_w"] == pytest.approx(half["p12_w"] - 0.5 * p_rf, abs=1e-9)
    assert full["total_w"] == pytest.approx(full["p12_w"] - p_rf, abs=1e-9)


def test_part_dissipations_hand(mods, tj, loads, rg):
    p_rf = 10 ** (DS.QPA_FLOOR["at_dbm"] / 10) * 1e-3
    p = {k: tj["powers"][k]["p_w"] for k in ("typ", "max")}
    # the PA: the 22 dBm floor current (520 typ / 650 max mA, qorvo p2) from U22 (5.0 V typ, its high corner at the max)
    v_hi = _adj(18e3, 2e3, DS.LD_VADJ, DS.LD_VOUT_TOL, 100e-9, +1, _dt(mods, *REG_REFS["U22"]))
    assert p["typ"]["U14"] == pytest.approx(5.0 * DS.QPA_FLOOR["typ_mA"] / 1e3 - p_rf, abs=1e-4)
    assert p["max"]["U14"] == pytest.approx(v_hi * DS.QPA_FLOOR["max_mA"] / 1e3 - p_rf, abs=1e-4)
    # the FPGA at the maximum: VCCINT + VCCBRAM at the junction of the model (vccint.json: typ and max, mA) at 1.008 V, VCCAUX +
    # VCCADC 288 mA at the 1V8 high corner, VCCO 204 mA at 3V3D high
    v3 = json.load(open(HERE / "sim" / "vccint.json"))["estimate"]
    v18 = _adj(49.9e3, 18.7e3, DS.LD_VADJ, DS.LD_VOUT_TOL, 100e-9, +1, _dt(mods, *REG_REFS["U23"]))
    assert p["max"]["U30"] == pytest.approx(v3["max_mA"] / 1e3 * 1.008 + 0.288 * v18 + 0.204 * 3.3 * 1.02, abs=2e-4)
    assert p["typ"]["U30"] == pytest.approx(v3["typ_mA"] / 1e3 * 1.008 + 0.097 * (DS.LD_VADJ * (1 + 49.9 / 18.7)) + 0.01192 * 3.3, abs=2e-4)
    # the ADC: VDD 95 mA at 3.06 V and OVDD 31.68 mA at 3.366 V (maximum)
    assert p["max"]["U8"] == pytest.approx(0.095 * 3.06 + 0.03168 * 3.3 * 1.02, abs=2e-4)
    # a buck: the efficiency graph's loss, Pout / eta - Pout, and nothing subtracted from it: the fitted inductor's copper
    # (0.178 ohm maximum, coilank p6) is not in the graph, so it is a separate loss outside the IC, in the input power
    # (ana-12 step 4, audit item 3: it had been taken off the graph's loss)
    r5 = loads["rails"]["5V6"]
    b = loads["budget"]["with_floor"]["max"]
    i = b["rails_mA"]["5V6"] / 1000
    eta = b["buck_eff"]["5V6"]
    assert p["max"]["U19"] == pytest.approx(5.6 * i / eta - 5.6 * i, abs=2e-4)
    assert b["buck_pin_W"]["5V6"] == pytest.approx(5.6 * i / eta + i ** 2 * DS.IND_DCR_MAX, abs=2e-4)
    assert p["max"]["U19"] > b["buck_pin_W"]["5V6"] - 5.6 * i - i ** 2 * DS.IND_DCR_MAX - 1e-3
    # an LDO: the regulators.py worst-case dissipation, and U22 carries the PA
    assert p["max"]["U22"] == pytest.approx(rg["regulators"]["U22"]["dissipation"]["p_worst_w"], abs=1e-4)
    assert r5["complete"] is False


def test_ep_path_hand(th, tj, geom):
    """theta JC plus the pad copper in parallel with the GND vias: U22 (DFN8, 6 vias) and U14 (QFN20, 9 vias in the footprint)."""
    for ref, jc, n in (("U22", DS.LD_RTH_JC["DFN8 4x4"], 6), ("U14", DS.QPA_THETA_JC, 9)):
        ep = geom["parts"][ref]["ep"]
        assert len(ep["vias"]) == n
        # one barrel to the L2 GND plane: F.Cu mid to In1 mid = 43.2/2 + 110.7 + 17.5/2 um of copper, 18 um plated wall
        length = (0.0432 / 2 + 0.1107 + 0.0175 / 2) * 1e-3
        pk = tj["cases"]["worst"]["packages"][ref]
        r = ep["vias"][0]["drill_mm"] / 2 * 1e-3
        area = math.pi * (r ** 2 - (r - 18e-6) ** 2)
        r_via = length / (385.0 * area)
        assert pk["r_via_each_C_W"] == pytest.approx(r_via, rel=1e-6)
        r_leads = 1.0 / (1.0 / pk["r_top_C_W"] + n / r_via)
        assert pk["r_leads_C_W"] == pytest.approx(r_leads, rel=1e-9)
        assert pk["total_C_W"] == pytest.approx(jc + r_leads, rel=1e-9) and pk["n_vias"] == n
        assert r_leads < r_via / n * 1.001          # the pad copper only adds a path
    # the PA's 17 C/W to the paddle is on page 2 of the sheet; the 9 vias bring the path to the plane to about 2.4 C/W
    assert tj["parts"]["U14"]["theta"][:3] == [DS.QPA_THETA_JC, DS.QPA, 2]
    assert 2.0 < tj["cases"]["worst"]["packages"]["U14"]["r_leads_C_W"] < 3.0


def test_corr_path_hand(th, tj, geom):
    """U8: theta JA 20 C/W less the plate resistance of the JEDEC board (76.2 x 114.3 mm, two 35 um planes) for the 9 x 9 mm body."""
    a = 9.0 * 1e-3 / math.sqrt(math.pi)
    b = math.sqrt(76.2e-3 * 114.3e-3 / math.pi)
    kt = 385.0 * 70e-6
    pk = tj["cases"]["worst"]["packages"]["U8"]
    assert pk["jedec_plane_C_W"] == pytest.approx(_fd_plate(kt, 10.0, a, b), rel=2e-4)
    assert pk["total_C_W"] == pytest.approx(DS.LTC_THETA_JA - pk["jedec_plane_C_W"], rel=1e-9)
    assert pk["h_jedec"] == 10.0                    # the JEDEC still-air condition, not the film coefficient of the case
    # the lead method for U39: theta JB 45.8 C/W (ti-lp5907 p5) plus the GND lead
    pl = tj["cases"]["worst"]["packages"]["U39"]
    assert pl["total_C_W"] == pytest.approx(DS.LP_THETA_JB + pl["r_leads_C_W"], rel=1e-9)


def test_package_term_does_not_depend_on_the_film_coefficient(th, tj, geom):
    """Audit item 1: the package term of every part is the same at every film coefficient (it was computed at the swept h,
    so it grew with the cooling). Stored cases at h 7, 10, 15 and a freshly built plate at h 3 and 400."""
    for ref in th.PARTS:
        stored = {c: tj["cases"][c]["packages"][ref]["total_C_W"] for c in ("worst", "worst_h7", "worst_h15")}
        assert max(stored.values()) == min(stored.values()), (ref, stored)
        for h in (3.0, 400.0):
            assert th.Plate(geom, "worst", h).pkg[ref]["total_C_W"] == pytest.approx(stored["worst"], rel=1e-12), (ref, h)
    # the plate under the part does get better with h: the spreading term falls
    assert th.Plate(geom, "worst", 400.0).r_plane["U30"] < th.Plate(geom, "worst", 10.0).r_plane["U30"]


def test_jb_parts_use_the_sheets_theta_jb_as_the_package_term(tj):
    """U30 (UG475 Table 5-1: theta JB 6.9 C/W), U17 to U19 (LMR51420 p5: 23.3), U21 (TPS7A49 DGN p6: 37.4)."""
    for ref, jb in (("U30", DS.FPGA_THETA_JB), ("U17", DS.LMR_THETA_JB), ("U18", DS.LMR_THETA_JB), ("U19", DS.LMR_THETA_JB), ("U21", DS.TPS_THETA_JB)):
        assert tj["parts"][ref]["method"] == "jb" and tj["parts"][ref]["theta"][0] == jb
        assert tj["cases"]["worst"]["packages"][ref]["total_C_W"] == jb
    # with theta JB 6.9 C/W the FPGA sits 6.9 C/W x its power above the plate under it: 12 C at 1.73 W (audit item 1)
    v = tj["cases"]["worst"]["by_ambient"]["required"]["U30"]
    assert v["rise_package_c"] == pytest.approx(DS.FPGA_THETA_JB * v["p_w"], abs=0.06)


def test_junction_temperature_is_the_sum_of_its_parts_and_matches_a_recomputation(th, tj, geom):
    """Tj = ambient + board average + neighbours + own spreading + package; the pieces re-added, and the whole re-solved."""
    for case in ("typ", "worst", "worst_h7", "worst_h15"):
        for amb, ta in (("required", 70.0), ("goal", 85.0)):
            for ref, v in tj["cases"][case]["by_ambient"][amb].items():
                assert v["tj_c"] == pytest.approx(ta + v["rise_avg_c"] + v["rise_neighbours_c"] + v["rise_spreading_c"]
                                                  + v["rise_package_c"], abs=0.31), (case, amb, ref)
                assert v["margin_c"] == pytest.approx(tj["parts"][ref]["tj_limit"][0] - v["tj_c"], abs=0.15)
                # the package rise is its power times the package path of the case
                assert v["rise_package_c"] == pytest.approx(v["p_w"] * tj["cases"][case]["packages"][ref]["total_C_W"], abs=0.1)
    pl = th.Plate(geom, "worst", tj["cases"]["worst"]["h"])
    pw = th.part_powers()["max"]
    sol = pl.solve(pw["p_w"], pw["total_w"], 70.0)
    for ref, v in tj["cases"]["worst"]["by_ambient"]["required"].items():
        assert sol[ref]["tj_c"] == pytest.approx(v["tj_c"], abs=0.06), ref
    # 15 K per 15 K ambient: every Tj rises by the ambient step (the model is linear in the ambient)
    for ref in th.PARTS:
        d = tj["cases"]["worst"]["by_ambient"]["goal"][ref]["tj_c"] - tj["cases"]["worst"]["by_ambient"]["required"][ref]["tj_c"]
        assert d == pytest.approx(15.0, abs=0.11)


def test_the_requirement_is_not_met_in_still_air_and_the_cooling_it_implies(th, tj, geom):
    """REQ-05: Tj at the 70 C ambient against each limit; the film coefficient that meets it (checked by solving again)."""
    cool = tj["cooling"]
    limits = {"U14": DS.QPA_TJ_MAX, "U8": DS.LTC_TJ_MAX, "U30": DS.FPGA_TJ_MAX, "U39": DS.LP_TJ_MAX, "U20": DS.LP_TJ_MAX,
              "U22": DS.LD_TJ_MAX, "U23": DS.LD_TJ_MAX, "U24": DS.LD_TJ_MAX, "U25": DS.LD_TJ_MAX, "U21": DS.TPS_TJ_MAX,
              "U17": DS.LMR_TJ_MAX, "U18": DS.LMR_TJ_MAX, "U19": DS.LMR_TJ_MAX}
    for ref, lim in limits.items():
        assert cool[ref]["limit_c"] == lim
        assert cool[ref]["tj_still_air_c"] == tj["cases"]["worst"]["by_ambient"]["required"][ref]["tj_c"]
        assert cool[ref]["ta_max_c"] == pytest.approx(lim - (cool[ref]["tj_still_air_c"] - 70.0), abs=0.11)
    # every part that needs cooling has a film coefficient at which its Tj is its limit (solved again here), and no
    # headline is a temperature above the model's range
    pw = th.part_powers()["max"]
    for ref, c in cool.items():
        if c["h_required"] is None:
            continue
        assert isinstance(c["h_required"], float), (ref, c)            # reachable: the package term no longer grows with h
        sol = th.Plate(geom, "worst", c["h_required"]).solve(pw["p_w"], pw["total_w"], 70.0)
        assert sol[ref]["tj_c"] == pytest.approx(c["limit_c"], abs=0.3), ref
        assert c["tj_at_need_c"] == pytest.approx(c["limit_c"], abs=0.3) and c["tj_at_need_c"] <= th.MODEL_TJ_MAX_C
        assert c["tj_still_air_report"] == (f"{c['tj_still_air_c']:.0f}" if c["tj_still_air_c"] <= th.MODEL_TJ_MAX_C
                                            else f"above {th.MODEL_TJ_MAX_C:g}")
    # the FPGA (limit 100 C) is reachable: its package term is 6.9 C/W, not 18.2 less a plate resistance that grew with h
    assert isinstance(cool["U30"]["h_required"], float)
    # the PA needs more than forced air over a board (a heat sink or a conduction path)
    for c in cool.values():
        if c["h_required"] is not None:
            assert c["beyond_forced_air"] == (c["h_required"] > th.H_FORCED_MAX)
    # a hotter part leaves less room: the ambient at which each part just meets its limit in still air is below 70 C
    assert all((c["ta_max_c"] < 70.0) == (c["tj_still_air_c"] > c["limit_c"]) for c in cool.values())


def test_anchor_the_upstream_condition_is_the_model_run_at_room_ambient(th, tj, geom):
    """Typical powers and copper at a 25 C room: re-solved here, ordered by duty and by film coefficient, and the board
    average is the ambient plus P / (2 h A)."""
    a = tj["anchor"]
    assert a["ambient_c"] == 25.0 and set(a["duties"]) == {"1", "0.5"}
    area = geom["board_area_mm2"] * 1e-6
    pw = th.part_powers(1.0)["typ"]
    sol = th.Plate(geom, "typ", 10.0).solve(pw["p_w"], pw["total_w"], 25.0)
    d1 = a["duties"]["1"]["by_h"]["10"]
    for ref, v in sol.items():
        assert d1["tj_c"][ref] == pytest.approx(v["tj_c"], abs=0.06)
    assert d1["board_avg_c"] == pytest.approx(25.0 + pw["total_w"] / (2 * 10.0 * area), abs=0.06)
    for duty in a["duties"].values():
        for ref in th.PARTS:
            assert duty["by_h"]["7"]["tj_c"][ref] > duty["by_h"]["10"]["tj_c"][ref] > duty["by_h"]["15"]["tj_c"][ref]
    for h in ("7", "10", "15"):
        assert all(a["duties"]["0.5"]["by_h"][h]["tj_c"][r] < a["duties"]["1"]["by_h"][h]["tj_c"][r] for r in th.PARTS)


def test_pa_current_limit_is_linear_and_below_the_floor_hand(th, tj, geom, loads, rg):
    lim = tj["pa_current_limit_ma"]
    # the slope from the thermal resistance, worked here (ana-01 audit review: not the model's own sensitivity). One mA more
    # PA current puts V_PA x 1 mA more into the PA (the RF out is held at its 22 dBm point), V_PA the highest output of U22;
    # that heat sees the package path (theta JC, 17 C/W, qorvo p2, plus the 9 GND vias to L2, vias only: the pad copper
    # lowers it by under 1 C/W, so it is bracketed) and the plate's own resistance from the PA's 4 x 4 mm body (RK4 on the
    # fin equation, the worst copper L2 + L5, the board as a disc of its area, still air at the floor's board power, which
    # already holds the board-average rise of that heat). The rest of the extra 12 V power (U22's drop, the 5V6 buck's
    # loss, the inductor copper) raises the board average, 1 / (2 h A) per watt.
    area = geom["board_area_mm2"] * 1e-6
    bb = sorted(x * 1e-3 for x in geom["board_bbox_mm"])
    h = min(_still_air_hand(tj["powers"]["max"]["total_w"], 70.0, area, bb, o) for o in ("horizontal", "vertical"))[0]
    kt = 385.0 * 2 * 17.5e-6
    r_self = _fd_plate(kt, h, math.sqrt(4e-3 * 4e-3 / math.pi), math.sqrt(area / math.pi))
    ep = geom["parts"]["U14"]["ep"]
    r = ep["vias"][0]["drill_mm"] / 2 * 1e-3
    r_via = (0.0432 / 2 + 0.1107 + 0.0175 / 2) * 1e-3 / (385.0 * math.pi * (r ** 2 - (r - 18e-6) ** 2))
    v_pa = rg["regulators"]["U22"]["vout_v"]["max"]
    eff = loads["budget"]["with_floor"]["max"]["buck_eff"]["5V6"]
    v56 = loads["rails"]["5V6"]["vout_v"]
    i56 = loads["budget"]["with_floor"]["max"]["rails_mA"]["5V6"] / 1000
    dp_board = v56 / eff + DS.IND_DCR_MAX * 2 * i56                 # W per A at the 12 V input, less the RF held constant
    slopes = [1e-3 * (v_pa * (DS.QPA_THETA_JC + r_leads + r_self) + (dp_board - v_pa) / (2 * h * area))
              for r_leads in (r_via / len(ep["vias"]) - 1.0, r_via / len(ep["vias"]))]            # C per mA, bracketed
    assert slopes[0] * 0.99 <= lim["sensitivity_c_per_100ma"] / 100.0 <= slopes[1] * 1.01
    limits = [lim["floor_ma"] - (lim["tj_at_floor_c"] - DS.QPA_TJ_MAX) / s for s in slopes]
    assert min(limits) - 3.0 <= lim["limit_ma"] <= max(limits) + 3.0, (limits, lim)
    slope = sum(slopes) / 2                                          # C per mA, for the curvature bound below
    # Tj rises linearly with the PA current; the current that reaches 170 C from the Tj at the 650 mA floor. The one curve is the
    # 5V6 inductor's copper, DCR x I^2 (ana-12 step 4): over the 580 mA between the floor and the limit it adds DCR d^2 =
    # 0.178 x 0.58^2 = 0.06 W to the board, 0.6 K at 10 K/W, about 2 mA of the extrapolated current
    d = lim["floor_ma"] - lim["limit_ma"]
    curve_ma = DS.IND_DCR_MAX * (d / 1000) ** 2 * 10.1 / slope
    assert curve_ma < 3.0
    assert lim["limit_ma"] == pytest.approx(lim["floor_ma"] - (lim["tj_at_floor_c"] - 170.0) / slope, abs=3.0 + curve_ma)
    assert lim["floor_ma"] == DS.QPA_FLOOR["max_mA"]


def test_thermal_sources_cited_are_in_the_manifest(th, tj):
    ids = {e["id"] for e in yaml.safe_load(open(ROOT / "datasheets" / "manifest.yaml"))["entries"]}
    for ref, part in tj["parts"].items():
        for key in ("theta", "tj_limit"):
            assert part[key][1] in ids and isinstance(part[key][2], int) and part[key][2] >= 1, (ref, key)


# ---- step 6: the 12 V input ---------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def i12():
    """input12v.py imported fresh (it imports bucks, limits and netlist) and its model built."""
    names = ("netlist", "limits", "bucks", "loads", "currents", "consumers", "vccint", "input12v")
    saved = {n: sys.modules.pop(n) for n in names if n in sys.modules}
    sys.path.insert(0, str(HERE))
    try:
        mod = importlib.import_module("input12v")
    finally:
        sys.path.remove(str(HERE))
        for n in names:
            sys.modules.pop(n, None)
        sys.modules.update(saved)
    return mod


@pytest.fixture(scope="module")
def inp(i12):
    return i12.build()


def test_input_model_depends_on_the_netlist_and_fails_when_it_differs(i12, mods, nl):
    assert i12.check_expected(nl) == []
    nets = {n: [(r, p) for r, p in nodes if r != "C61"] for n, nodes in nl.nets.items()}
    assert any("capacitors to ground" in m for m in i12.check_expected(mods["netlist"].Netlist(nl.comps, nets)))
    comps = {k: dict(v) for k, v in nl.comps.items()}
    comps["C64"]["value"] = "22u"
    assert any("capacitors to ground" in m for m in i12.check_expected(mods["netlist"].Netlist(comps, nl.nets)))
    comps = {k: dict(v) for k, v in nl.comps.items()}
    comps["CON2"]["mpn"] = "DC-005"
    assert any("CON2" in m for m in i12.check_expected(mods["netlist"].Netlist(comps, nl.nets)))
    # the facts the model rests on, written here: the jack, the bead, the rail and the LED branch
    assert nl.byref["CON2"]["1"] == nl.byref["FB11"]["1"] == nl.byref["C64"]["1"]
    assert nl.byref["FB11"]["2"] == "/power/12V"
    assert nl.byref["R25"]["1"] == "/power/12V" and nl.byref["D3"]["1"] == "GND"
    for ref in ("C60", "C61", "C62", "C70", "C71", "C89"):
        assert nl.byref[ref]["1"] == "/power/12V" and nl.byref[ref]["2"] == "GND", ref
    assert {nl.comps[r]["mpn"] for r in ("C60", "C61", "C62", "C64", "C70", "C71")} == {"CL21A106KAYNNNE"}
    assert nl.comps["C89"]["mpn"] == "CL10A105KB8NNNC"


def test_input_capacitance_derated_hand(inp):
    # each 10 uF 25 V X5R at 12 V: the vendor curve, the K tolerance and the X5R class, worked here
    b12, b126 = _bias(12.0), _bias(12.6)
    typ = 10.0 * (1 + b12)
    worst = 10.0 * (1 + b126 - 0.02) * (1 - 0.10) * (1 - 0.15)
    assert typ == pytest.approx(1.88, abs=0.02)               # the register's "about 2 uF each at 12 V"
    assert inp["input_capacitance"]["claim_check"]["typ_uF_each_at_12v"] == pytest.approx(typ, rel=1e-9)
    assert worst == pytest.approx(1.21, abs=0.02)
    cons = inp["input_capacitance"]["consumers"]
    # one 10 uF within 8 mm of each buck (C60, C61, C62 at about 3.5 mm), the 1 uF C89 at U21
    assert [c["ref"] for c in cons["U17"]["local"]] == ["C60"]
    assert [c["ref"] for c in cons["U18"]["local"]] == ["C61"]
    assert [c["ref"] for c in cons["U19"]["local"]] == ["C62"]
    assert [c["ref"] for c in cons["U21"]["local"]] == ["C89"]
    for ref in ("U17", "U18", "U19"):
        c = cons[ref]
        assert c["recommendation_uF"] == DS.LMR_CIN_REC_UF and c["recommendation_src"][:2] == ["ti-lmr51420-datasheet", 19]
        assert c["typ_uF"] == pytest.approx(typ, rel=1e-9) and c["min_shown_uF"] == pytest.approx(worst, rel=1e-9)
        rec = c["recommendation_uF"]
        assert (c["nominal_meets"], c["typ_meets"], c["worst_meets"]) == (
            10.0 >= rec, c["typ_uF"] >= rec, c["min_shown_uF"] >= rec)
    u21 = cons["U21"]
    assert u21["recommendation_uF"] == DS.TPS_CIN_MIN and u21["nominal_uF"] == 1.0 and not u21["nominal_meets"]
    # no curve on file for the 1 uF: the bounded rule (ana-01 audit) at 12.6 V x 25/50 reaches the 80 % cap
    assert 0.0 < u21["min_shown_uF"] < u21["min_upper_uF"] and u21["min_upper_uF"] == pytest.approx(1.0 * 0.9 * 0.85)   # no curve on file for the 1 uF
    # the net: five 10 uF (C60 to C62, C70, C71) and C89; 51 uF nominal, all four converters recommend 3 x 4.7 + 2.2
    rt = inp["input_capacitance"]["rail_total"]
    assert rt["nominal_uF"] == pytest.approx(51.0) and rt["typ_uF"] == pytest.approx(5 * typ + 1.0)
    assert rt["min_shown_uF"] == pytest.approx(5 * worst + u21["min_shown_uF"])   # C89 (1 uF) by the bounded rule
    assert inp["input_capacitance"]["all_consumers"]["recommended_total_uF"] == pytest.approx(3 * DS.LMR_CIN_REC_UF + DS.TPS_CIN_MIN)
    assert not inp["input_capacitance"]["all_consumers"]["rail_typ_meets"]
    # the part count that reaches 4.7 uF
    assert inp["input_capacitance"]["more_ceramics"]["n_for_4p7_worst"] == math.ceil(4.7 / worst) == 4


def test_input_voltage_rating_against_twice_the_maximum_hand(inp):
    v = {r["ref"]: r for r in inp["input_capacitance"]["voltage_rating"]}
    # 25 V parts at a 12.6 V input: above the maximum (1.98 x) but 0.2 V short of the sheet's "twice the maximum"
    for ref in ("C60", "C61", "C62", "C64", "C70", "C71"):
        assert v[ref]["rated_v"] == DS.CAP_RATED_V and v[ref]["above_max"] and not v[ref]["meets_twice"]
        assert v[ref]["short_of_twice_v"] == pytest.approx(2 * 12.6 - DS.CAP_RATED_V)
        assert v[ref]["ratio"] == pytest.approx(DS.CAP_RATED_V / 12.6)
    assert v["C89"]["rated_v"] == 50.0 and v["C89"]["meets_twice"]


def test_buck_input_ripple_hand(inp):
    # dV = Iout D (1 - D) / (C fsw) at 12 V, D = Vout / 12, the 3V8 rail at its maximum current, fsw 0.95 MHz, C derated
    loads = json.loads((HERE / "sim" / "loads.json").read_text())
    i = loads["budget"]["with_floor"]["max"]["rails_mA"]["3V8"] / 1000.0
    vout = DS.LMR_VFB["typ"] * (1 + 100e3 / 18.7e3)
    d = vout / 12.0
    c = 10e-6 * (1 + _bias(12.0))
    dv = i * d * (1 - d) / (c * DS.LMR_FSW["Y"]["min"])
    assert inp["input_capacitance"]["consumers"]["U18"]["ripple"]["at_typ_mv"] == pytest.approx(dv * 1e3, rel=1e-6)


def _bias_arrays():
    import csv

    import numpy as np
    rows = list(csv.DictReader(open(HERE / "dcbias_cl21a106.csv")))
    return (np.array([float(x["dc_volts"]) for x in rows]), np.array([float(x["delta_c_percent"]) for x in rows]) / 100)


def _ring_peak_vi(vin, l, r, c_curve_uf, c_flat_uf, scale, dt=0.5e-9):
    """A second method for the hot-plug ring: the voltage v and the current i as the states, C(v) dv/dt = i and
    L di/dt = Vin - R i - v (semi-implicit Euler), with the capacitance C(v) = scale (c_curve (1 + b(v)) + c_flat) from the
    vendor-plot CSV; the model integrates the charge with RK4 instead. Returns the first peak of v."""
    import numpy as np
    bv, bc = _bias_arrays()
    v = i = peak = 0.0
    for _ in range(400000):
        i += dt * (vin - r * i - v) / l
        c = scale * 1e-6 * (c_curve_uf * (1 + float(np.interp(min(v, 25.0), bv, bc))) + c_flat_uf)
        v += dt * i / c
        if v > peak:
            peak = v
        elif v < 0.98 * peak and peak > vin:
            break
    return peak


def test_hot_plug_linear_circuit_against_the_closed_form(i12):
    # constant capacitance: the first peak of a series RLC step is Vin (1 + exp(-pi z / sqrt(1 - z^2))), z = R/2 sqrt(C/L)
    c, l, r = 47e-6, 1e-6, 0.1
    z = r / 2 * math.sqrt(c / l)
    want = 12.6 * (1 + math.exp(-math.pi * z / math.sqrt(1 - z * z)))
    node = i12.Node(0.0, 47.0, 1.0)
    assert i12.hot_plug(node, 12.6, l, r)["v_peak"] == pytest.approx(want, abs=0.05)
    # no resistance: the ring reaches 2 Vin, whatever L and C are
    assert i12.bound_energy(node, 12.6) == pytest.approx(25.2, abs=0.05)
    assert i12.hot_plug(node, 12.6, 3e-6, 0.0)["v_peak"] == pytest.approx(25.2, abs=0.3)


def test_hot_plug_bound_with_dc_bias_by_the_energy_balance(i12, inp):
    # Vin Q(vp) = integral of v dQ with dQ = C(v) dv, worked here on a fine grid from the vendor-plot CSV; no L, no R, no C0
    import numpy as np
    bv, bc = _bias_arrays()
    v = np.linspace(0.0, 60.0, 60001)
    c = 10e-6 * (1 + np.interp(np.minimum(v, 25.0), bv, bc))
    q = np.concatenate(([0.0], np.cumsum((c[1:] + c[:-1]) / 2 * np.diff(v))))
    u = np.concatenate(([0.0], np.cumsum((v[1:] + v[:-1]) / 2 * (q[1:] - q[:-1]))))
    f = 12.6 * q - u
    k = int(np.argmax((v > 12.6) & (f < 0)))
    vp = v[k - 1] + (v[k] - v[k - 1]) * f[k - 1] / (f[k - 1] - f[k])
    assert inp["hot_plug"]["nodes"]["jack"]["bound_dcbias_v"] == pytest.approx(vp, abs=0.15)
    assert vp > 36.0                         # a ceramic that loses 82 % at 12 V rings far past twice the input
    # and every case of the grid is under that bound
    for n in inp["hot_plug"]["nodes"].values():
        assert all(g["v_peak"] <= n["bound_dcbias_v"] + 0.1 for g in n["grid"])
    # the total of the input has a higher share of constant capacitance (C89): its bound is lower, still above 38 V
    assert 36.0 < inp["hot_plug"]["nodes"]["input"]["bound_dcbias_v"] < inp["hot_plug"]["nodes"]["jack"]["bound_dcbias_v"]


def test_hot_plug_ring_with_dc_bias_against_a_second_integrator(i12, inp):
    corner = 0.9 * 0.85
    for l_uh, r in ((1.0, 0.10), (0.5, 0.20)):
        want = _ring_peak_vi(12.6, l_uh * 1e-6, r, 10.0, 0.0, corner)
        got = next(g["v_peak"] for g in inp["hot_plug"]["nodes"]["jack"]["grid"] if g["l_uh"] == l_uh and g["r_ohm"] == r)
        assert got == pytest.approx(want, rel=0.01), (l_uh, r)
    # the lumped input: six 10 uF curve parts and the 1 uF C89 at constant capacitance
    want = _ring_peak_vi(12.6, 1e-6, 0.10, 60.0, 1.0, corner, dt=2e-9)
    assert inp["hot_plug"]["nodes"]["input"]["central"]["v_peak"] == pytest.approx(want, rel=0.01)


def test_hot_plug_series_resistance_that_holds_24_v(i12, inp):
    n = inp["hot_plug"]["nodes"]["jack"]
    r = n["r_for_24v_l1_ohm"]
    assert _ring_peak_vi(12.6, 1e-6, r, 10.0, 0.0, 0.9 * 0.85) == pytest.approx(24.0, abs=0.3)
    # more series resistance, a lower peak; the cable's 0.03 to 0.4 ohm range does not reach it for the jack node
    peaks = [g["v_peak"] for g in n["grid"] if g["l_uh"] == 1.0]
    assert peaks == sorted(peaks, reverse=True)
    # the headline: the bound is above the 25 V capacitors, the 24 V jack and the 38 V maximum of the bucks
    h = inp["hot_plug"]["headline"]
    assert h["bound_linear_v"] == pytest.approx(2 * 12.6)
    worst = max(x["bound_dcbias_v"] for x in inp["hot_plug"]["nodes"].values())      # the flags are against the DC-bias bound
    assert h["exceeds_caps_at_bound"] == (worst > DS.CAP_RATED_V) and h["exceeds_jack_at_bound"] == (worst > DS.JACK_V_RATED)
    assert h["below_buck_abs_max_at_bound"] == (worst < DS.LMR_VIN_ABS_MAX)


def test_faults_forward_and_reverse_hand(inp, rg):
    f = inp["faults"]
    # the lowest over-voltage limit on the 12 V net is the jack's 24 V rating, the 25 V capacitors next
    assert f["lowest_forward"]["limit_v"] == DS.JACK_V_RATED and "CON2" in f["lowest_forward"]["part"]
    lim = {x["part"]: x["limit_v"] for x in f["forward"]}
    assert lim["C60 C61 C62 C64 C70 C71 (10 uF)"] == DS.CAP_RATED_V
    assert lim["U17 to U19 absolute maximum"] == DS.LMR_VIN_ABS_MAX and lim["U21 absolute maximum"] == DS.TPS_VIN_ABS_MAX
    assert lim["D3 LED branch (R25 1 kohm)"] == pytest.approx(25.0 + DS.LED_VF["max"])             # 25 mA through 1 kohm plus VF 2.4 V
    assert lim["R25 (0402, 1 kohm)"] == pytest.approx(math.sqrt(0.0625 * 1000), rel=0.01)    # 62.5 mW at 70 C: 7.9 V
    # reversed: -12.6 V against the -0.3 V minimum of the LMR51420 and TPS7A49 input pins: 12.3 V outside
    rev = {x["part"]: x for x in f["reverse"]["parts"]}
    assert rev["U17 to U19 (LMR51420) VIN"]["excess_v"] == pytest.approx(12.6 + DS.LMR_VIN_ABS_MIN)
    assert rev["U21 (TPS7A4901) IN"]["excess_v"] == pytest.approx(12.6 + DS.LMR_VIN_ABS_MIN)
    assert rev["D3 (LED) behind R25"]["excess_v"] == pytest.approx(12.6 - 5.0)
    assert "158" in rev["D3 (LED) behind R25"]["outcome"] or "159" in rev["D3 (LED) behind R25"]["outcome"]    # 12.6^2 / 1 kohm
    assert f["reverse"]["current_bound_a"] == pytest.approx((12.6 - 0.7) / (0.050 + DS.FB11_DCR_MAX))


def test_options_hand(inp, rg):
    o = inp["options"]
    # the series drop a Schottky may have is the U21 worst-case headroom (regulators model, tested above)
    # (with the sheet's typical dropout curve for U21's few mA, regulators.py; the maximum at the rated current is a bound)
    assert o["series_schottky"]["allowed_vf_v"] == pytest.approx(rg["regulators"]["U21"]["headroom"]["margin_curve_v"])
    i12 = json.load(open(HERE / "sim" / "loads.json"))["fb11"]["i12_max_at_min_supply_mA"] / 1000.0
    assert o["series_schottky"]["i_max_a"] == pytest.approx(i12, abs=1e-3)
    assert f"{50 / i12:.0f} mohm" in o["series_pfet"]["sizing"]          # 50 mV over the worst-case 12 V current
    assert f"{24 / 12.6:.2f}" in o["tvs"]["sizing"] or "1.90" in o["tvs"]["sizing"]    # Vc / VRWM window
    # Middlebrook damper: Cd = 4 C, Rd = Z0 sqrt((2 + 4)(4 + 12) / (2 x 16 x 8)) = 0.612 Z0
    c_f = inp["hot_plug"]["nodes"]["jack"]["c_at_12v_min_uF"] * 1e-6
    z0 = math.sqrt(1e-6 / c_f)
    d = o["electrolytic_damper"]["by_cable"]["L 1.0 uH"]
    assert d["z0_ohm"] == pytest.approx(z0, rel=1e-9) and d["rd_ohm"] == pytest.approx(z0 * math.sqrt(96 / 256), rel=1e-9)
    assert d["cd_uF"] == pytest.approx(4 * c_f * 1e6, rel=1e-9)
    # the damper takes the ring from over 40 V to under the 25 V of the capacitors
    od = o["electrolytic_damper"]
    assert od["peak_with_damper_r_min_v"] < od["peak_without_damper_r_min_v"]
    assert od["peak_with_damper_central_v"] < od["peak_with_damper_r_min_v"] + 0.5


def test_input_sources_cited_are_in_the_manifest(i12, inp):
    ids = {e["id"] for e in yaml.safe_load(open(ROOT / "datasheets" / "manifest.yaml"))["entries"]}
    for ref, c in inp["input_capacitance"]["consumers"].items():
        assert c["recommendation_src"][0] in ids and isinstance(c["recommendation_src"][1], int), ref
    for row in inp["input_capacitance"]["voltage_rating"]:
        assert row["src"][0] in ids, row["ref"]
    for f in inp["faults"]["forward"]:
        assert f["src"][0] in ids and isinstance(f["src"][1], int) and f["src"][1] >= 1, f["part"]
    for p in inp["faults"]["reverse"]["parts"]:
        assert p["src"][0] in ids, p["part"]
    for s in inp["hot_plug"]["limits"]["srcs"].values():
        assert s[0] in ids
