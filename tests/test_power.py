"""ana-01: the power tree of the 2-RX board (analysis/31_power).

Step 1 (loads): the netlist dependency, the load rows, the rail sums and the ripple against hand
calculations written here from datasheet numbers, not from the model's stored output. Step 2 (bucks):
on-time and foldback, ripple ratio, peak and saturation, derated output capacitance and output ripple,
stability limits and the options, each against a calculation written in the test. Later steps of
ana-01 add their tests to this file.
"""
import importlib
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "31_power"
NAMES = ("netlist", "consumers", "currents", "loads", "vccint", "limits", "bucks")


def _load_power():
    """Import the 31_power modules fresh, so the same-named modules of other analyses do not shadow them."""
    saved = {n: sys.modules.pop(n) for n in NAMES if n in sys.modules}
    sys.path.insert(0, str(HERE))
    try:
        mods = {n: importlib.import_module(n)
                for n in ("netlist", "consumers", "vccint", "currents", "loads", "bucks")}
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
    assert V["1V0"] == pytest.approx(0.6 * (1 + 68 / 100))
    assert V["3V8"] == pytest.approx(0.6 * (1 + 100 / 18.7))
    assert V["5V6"] == pytest.approx(0.6 * (1 + 100 / 12))
    assert V["1V8"] == pytest.approx(0.5 * (1 + 49.9 / 18.7))
    assert V["3V3A"] == pytest.approx(0.5 * (1 + 18.7 / 3.3))
    assert V["5V"] == pytest.approx(0.5 * (1 + 18 / 2))
    assert V["10V"] == pytest.approx(1.185 * (1 + 150 / 20))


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
    assert (r["typ"], r["max"]) == (78, 95)
    assert r["src"][0][:2] == ["adi-ltc2293-2292-2291-datasheet", 5]
    # OVDD: plot 4.9 mA at OVDD 1.8 V scaled to 3.3 V; max = 24 pins x 10 pF x 3.3 V x 40 MHz = 31.68 mA
    o = _rows(table[1], "U8", ["3V8", "U25"])[0]
    assert o["typ"] == pytest.approx(4.9 * 3.3 / 1.8, abs=0.01)
    assert o["max"] == pytest.approx(24 * 10e-12 * 3.3 * 40e6 * 1e3, abs=0.01)


def test_qpa9501_current_is_unknown_with_the_22dbm_floor(mods, table, loads):
    u14 = _rows(table[1], "U14")[0]
    assert u14["mpn"] == "QPA9501TR13" and u14["how"] == "unknown"
    assert u14["typ"] is None and u14["max"] is None
    assert u14["floor"]["typ"] == 520.0 and u14["floor"]["max"] == 650.0 and u14["floor"]["at_dbm"] == 22.0
    assert u14["floor"]["src"][0][:2] == ["qorvo-qpa9501-datasheet", 2]
    # the required power is the limit of REQ-04, read from limits.yaml, and is above the 22 dBm of the floor
    assert mods["currents"].TX_DBM == pytest.approx(24.4) and mods["currents"].TX_DBM > u14["floor"]["at_dbm"]
    assert loads["complete"] is False and [u["ref"] for u in loads["unknown_rows"]] == ["U14"]
    r = loads["rails"]["5V6"]
    assert r["complete"] is False
    assert r["dc_typ_with_floor_a"] - r["dc_typ_a"] == pytest.approx(0.520)
    assert r["dc_max_with_floor_a"] - r["dc_max_a"] == pytest.approx(0.650)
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
    v10 = 1.185 * (1 + 150 / 20)
    typ = 9.9 + 0.049 + v10 / 170 + 1.6
    mx = 10.8 + 0.8 + v10 / 170 + 2.3
    c = mods["currents"]
    assert c.total(table[1], "12V", "typ") == pytest.approx(typ, abs=2e-3)
    assert c.total(table[1], "12V", "max") == pytest.approx(mx, abs=2e-3)


def test_1v0_rail_adds_the_fpga_core(mods, table, loads):
    v3 = json.load(open(mods["loads"].VCCINT))["estimate"]
    # vccint: typ = Vccint + Vccbram of the report = 96 mA; max = 155 + 4 + 4 x 79 = 475 mA (DS181 Table 5, p5 and p7)
    assert (v3["typ_mA"], v3["max_mA"]) == (96, 475)
    small = (1.008 / 168) + 0.0  # R32 + R33 divider, mA; the U50 SENSE is 0 typ / 1.7 uA max
    assert loads["rails"]["1V0"]["dc_typ_a"] * 1e3 == pytest.approx(96 + small, abs=1e-3)
    assert loads["rails"]["1V0"]["dc_max_a"] * 1e3 == pytest.approx(475 + small + 0.0017, abs=1e-3)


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
    assert loads["l_low_uh"] == pytest.approx(26.4)
    # 3V8: Vout 3.8D = 0.6 (1 + 100/18.7); 1V0 1.008
    v38 = 0.6 * (1 + 100 / 18.7)
    assert loads["rails"]["3V8"]["ripple_pp_a"]["500 kHz"] == pytest.approx(
        v38 * (12 - v38) / (12 * 26.4e-6 * 500e3), rel=1e-9)
    assert loads["rails"]["1V0"]["ripple_pp_a"]["500 kHz"] == pytest.approx(
        1.008 * (12 - 1.008) / (12 * 26.4e-6 * 500e3), rel=1e-9)


def test_peak_is_dc_plus_half_ripple_and_pass_marks(loads):
    lim = loads["limits"]
    assert lim["peak_a"] == pytest.approx(0.6 * 3.53) and lim["dc_a"] == pytest.approx(2 / 3 * 2.32)
    for r in loads["rails"].values():
        for f in ("500 kHz", "1.1 MHz"):
            assert r["peak_max_a"][f] == pytest.approx(r["dc_max_with_floor_a"] + r["ripple_pp_a"][f] / 2)
        assert r["peak_ok"] == (r["peak_worst_a"] <= 0.6 * 3.53)
        assert r["dc_ok"] == (r["dc_max_with_floor_a"] <= 2 / 3 * 2.32)
    assert loads["fault"]["saturates_at"] == dict(min=False, typ=False, max=True)


def test_buck_efficiency_at_a_curve_point_and_input_current(mods, loads):
    L = mods["loads"]
    assert L.eff("3V8", "typ", 0.5) == pytest.approx(0.935)       # ti-lmr51420 p7 Fig 7-1 at 0.5 A (graph read)
    assert L.eff("5V6", "max", 1.0) == pytest.approx(0.929)       # Fig 7-2 at 1 A
    b = loads["budget"]["known"]["typ"]
    # the input current is the buck input power over 12 V plus the direct loads; at 11.4 V it is larger by 12 / 11.4
    p = sum(L.vout(r) * b["rails_mA"][r] / 1e3 / b["buck_eff"][r] for r in ("1V0", "3V8", "5V6"))
    assert b["i12_mA"] == pytest.approx(p / 12 * 1e3 + b["direct_12v_mA"], abs=0.1)
    assert b["i12_at_min_supply_mA"] == pytest.approx(p / 11.4 * 1e3 + b["direct_12v_mA"], abs=0.1)
    assert 0.5 < min(b["buck_eff"].values()) and max(b["buck_eff"].values()) < 0.96
    # the PA floor raises the 12 V current by at least its 5 V power over 12 V
    f = loads["budget"]["with_floor"]["typ"]
    assert f["i12_mA"] - b["i12_mA"] > 0.520 * 5.0 / 12


# ---- step 2: the bucks ------------------------------------------------------------------------------------------
# Every expected number below is worked here from datasheet figures (ti-lmr51420-datasheet p5, p13, p14, p18;
# coilank-aps1040m330a-datasheet p1, p2, p6; the Samsung sheet's plot read by eye), not read from sim/bucks.json.
VIN_LO, VIN_TYP, VIN_HI = 11.4, 12.0, 12.6            # REQ-06, 12 V +-5 %
TON = 70e-9                                            # p5 typical, no min or max
F_MIN, F_TYP, F_MAX = 0.95e6, 1.1e6, 1.25e6            # p5 fSW2(CCM)
RAILS = {"1V0": (68e3, 100e3), "3V8": (100e3, 18.7e3), "5V6": (100e3, 12e3)}


@pytest.fixture(scope="module")
def bk(mods):
    return mods["bucks"].build()


def _vout_hand(top, bot, vfb, sign, dt):
    """Output voltage with the divider at +-1 % and 100 ppm/C over dt kelvin from 25 C, worked here."""
    rt = top * (1 + sign * 0.01) * (1 + sign * 100e-6 * dt)
    rb = bot * (1 - sign * 0.01) * (1 - sign * 100e-6 * dt)
    return vfb * (1 + rt / rb)


def _dt(mods, ref):
    cold, hot = mods["bucks"].part_temps(ref)
    return max(abs(cold - 25.0), abs(hot - 25.0))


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
        dt = _dt(mods, "R32")      # same temperature for every divider part until step 5 gives local values
        v = bk["rails"][rail]["vout_v"]
        assert v["typ"] == pytest.approx(0.6 * (1 + top / bot))
        assert v["min"] == pytest.approx(_vout_hand(top, bot, 0.591, -1, dt), rel=1e-9)
        assert v["max"] == pytest.approx(_vout_hand(top, bot, 0.609, +1, dt), rel=1e-9)


def test_p1_on_time_and_foldback_1v0_hand(mods, bk):
    r = bk["rails"]["1V0"]["on_time"]
    v = 0.6 * (1 + 68 / 100)                                       # 1.008 V
    assert r["t_on_typ_s"] == pytest.approx(v / (VIN_TYP * F_TYP), rel=1e-9)       # 76.4 ns
    assert round(r["t_on_typ_s"] * 1e9, 1) == 76.4
    # worst: lowest Vout, highest VIN, highest fsw (p5 1.25 MHz)
    v_lo = _vout_hand(68e3, 100e3, 0.591, -1, _dt(mods, "R32"))
    assert r["t_on_worst_s"] == pytest.approx(v_lo / (VIN_HI * F_MAX), rel=1e-9)
    assert r["t_on_worst_s"] < TON < r["t_on_typ_s"]
    # input voltage at which foldback starts, eq. 6: Vout / (fsw tON_MIN)
    assert r["vin_foldback_v"]["typ"] == pytest.approx(v / (F_TYP * TON), rel=1e-9)     # 13.09 V
    assert r["vin_foldback_v"]["max"] == pytest.approx(v / (F_MAX * TON), rel=1e-9)     # 11.52 V
    assert round(r["vin_foldback_v"]["max"], 2) == 11.52
    assert r["vin_foldback_v"]["typ"] > VIN_HI                      # the typical part does not fold back at 12.6 V
    assert r["foldback_in_range_at_fsw_max"] and r["foldback_in_range_worst"]    # a fast, low-Vout unit does
    assert not r["ok_worst"] and r["ok_typ"]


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
        v = 0.6 * (1 + top / bot)
        typ = v * (VIN_TYP - v) / (VIN_TYP * 33e-6 * F_TYP)         # eq. 10, nominal everything
        r = bk["rails"][rail]["ripple"]
        assert r["pp_typ_a"] == pytest.approx(typ, rel=1e-9)
        assert r["k_typ"] == pytest.approx(typ / 2.0, rel=1e-9)     # K_IND against the 2 A rating (p18)
        vmax = _vout_hand(top, bot, 0.609, +1, _dt(mods, "R32"))
        worst = vmax * (VIN_HI - vmax) / (VIN_HI * 26.4e-6 * F_MIN)  # VIN max, L -20 %, fsw min
        assert r["pp_max_a"] == pytest.approx(worst, rel=1e-9)
        assert r["k_range"] == (0.2, 0.6) or tuple(r["k_range"]) == (0.2, 0.6)
    # the finding P2: 1 to 5 % of 2 A against the 20 to 60 % asked, on every rail
    for rail in RAILS:
        r = bk["rails"][rail]["ripple"]
        assert r["k_max"] < 0.2 and not r["all_in_range"] and r["below_range"]
        assert r["k_typ"] < 0.06
    assert bk["rails"]["1V0"]["ripple"]["k_typ"] == pytest.approx(0.0128, abs=0.0005)
    assert bk["rails"]["3V8"]["ripple"]["k_typ"] == pytest.approx(0.0361, abs=0.0005)
    # eq. 11 at VIN max for K = 0.3: LMIN = (VIN - Vout) / (2 A x 0.3) x Vout / (VIN fsw), 3V8 at 1.1 MHz
    v = 0.6 * (1 + 100 / 18.7)
    lmin = (12.6 - v) / (2 * 0.3) * v / (12.6 * F_TYP) * 1e6
    assert bk["rails"]["3V8"]["ripple"]["l_min_for_k_uh"]["0.3"] == pytest.approx(lmin, rel=1e-9)
    assert 3.5 < lmin < 4.5          # 4.0 uH at 3.8 V; the sheet's table has 3.3 uH at 3.3 V and 4.7 uH at 5 V


def test_peak_current_saturation_and_current_limit_hand(mods, bk, loads):
    for rail in RAILS:
        r = bk["rails"][rail]
        i_max = loads["rails"][rail]["dc_max_with_floor_a"]
        assert r["peak"]["peak_max_a"] == pytest.approx(i_max + r["ripple"]["pp_max_a"] / 2, rel=1e-9)
        assert r["peak"]["peak_max_a"] < 2.7                        # below the minimum peak limit (p5): never limits
        assert r["peak"]["peak_max_a"] < 3.53 * 0.6                 # and inside 60 % of the inductor Isat
        # eq. 8: (ILS + ISC) / 2 = (1.7 + 2.7) / 2 = 2.2 A at the minimum limits
        assert r["peak"]["iout_max_eq8_a"]["min"] == pytest.approx(2.2)
        assert r["peak"]["iout_max_eq8_a"]["typ"] == pytest.approx(3.0)
        assert r["peak"]["iout_max_eq8_a"]["max"] == pytest.approx(4.25)
        # fault: the typical current limit 3.5 A is 0.8 % below Isat 3.53 A (so no saturation), the maximum 5.1 A is
        # 44 % above it; the sheet says Isat must be above the current limit (p18)
        assert r["peak"]["ilim_over_isat"]["typ"] == pytest.approx(3.5 / 3.53)
        assert r["peak"]["ilim_over_isat"]["max"] == pytest.approx(5.1 / 3.53)
        assert not r["peak"]["fault_saturates_at_ilim_typ"] and r["peak"]["fault_saturates_at_ilim_max"]
        assert r["peak"]["isat_above_ilim"] == dict(min=True, typ=True, max=False)
    # Irms: sqrt(I^2 + dI^2 / 12) against the 2.32 A of the APS0650M330A
    r = bk["rails"]["3V8"]
    i = loads["rails"]["3V8"]["dc_max_with_floor_a"]
    assert r["peak"]["irms_a"] == pytest.approx((i ** 2 + r["ripple"]["pp_max_a"] ** 2 / 12) ** 0.5)
    assert r["peak"]["irms_rating_a"] == 2.32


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
        vo = 0.6 * (1 + RAILS[rail][0] / RAILS[rail][1])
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
    # 1V0: only the two 10 uF 0805 parts have a curve (1 V: about -2 %), the others are not counted in the minimum
    o = bk["rails"]["1V0"]["output_ripple"]
    assert o["n_curve_caps"] == 2 and o["c_min_uF"] == pytest.approx(2 * 10 * 0.98 * 0.9 * 0.85, rel=0.03)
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
    v_lo = _vout_hand(68e3, 100e3, 0.591, -1, _dt(mods, "R32"))
    assert o["variant"] == "X" and o["fsw_hz"]["max"] == 0.56e6               # p5 fSW1(CCM) 450 / 500 / 560 kHz
    assert o["on_time"]["t_on_worst_s"] == pytest.approx(v_lo / (VIN_HI * 0.56e6), rel=1e-9)   # about 139 ns
    assert o["on_time"]["ok_worst"] and not o["on_time"]["foldback_in_range_worst"]
    # ripple doubles for the same L, still below the 20 % ratio at 33 uH; 3.3 uH puts it inside 20 to 60 %
    assert o["ripple"]["pp_typ_a"] == pytest.approx(1.008 * (12 - 1.008) / (12 * 33e-6 * 500e3), rel=1e-9)
    assert not bk["options"]["1V0"]["variant_500khz"]["33 uH"]["ripple"]["all_in_range"]
    assert bk["options"]["1V0"]["variant_500khz"]["3.3 uH"]["ripple"]["all_in_range"]


def test_option_u17_from_5v6_hand(mods, bk, nl):
    f = bk["options"]["1V0"]["fed_from_5v6"]
    v56 = 0.6 * (1 + 100 / 12)
    assert f["vin_v"]["typ"] == pytest.approx(v56)
    t = f["u17"]["33 uH"]["on_time"]
    assert t["t_on_typ_s"] == pytest.approx(1.008 / (v56 * F_TYP), rel=1e-9)          # 163 ns
    assert t["ok_worst"] and not t["foldback_in_range_worst"]
    # the EN pin of U17 is on the 12 V net: with VIN on 5V6 it would be 6.4 V above VIN (p4: VIN + 0.3 V maximum)
    assert nl.byref["U17"]["5"] == "/power/12V" == f["en_pin"]["en_net_today"]
    assert 12.0 - v56 > 0.3
    # U19 takes the added load: U17 output power over (5.6 V x efficiency); at least 1.008 x 0.475 / 5.6 A at max
    assert f["added_load_on_5v6_a"]["max"] > 1.008 * 0.475 / 5.6
    assert f["added_load_on_5v6_a"]["max"] < 1.008 * 0.475 / 5.6 / 0.7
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
    for sid in ("ti-lmr51420-datasheet", "coilank-aps1040m330a-datasheet", "samsung-cl21a106kaynnne-sheet",
                "dk-0402wgf6802tce", "ti-lmr51420xf-pspice"):
        assert sid in ids, sid
    assert bk["inductor"]["manifest_id"] in ids
    assert "ambient only" in bk["local_temperature"] or "local_temperature.csv" in bk["local_temperature"]
