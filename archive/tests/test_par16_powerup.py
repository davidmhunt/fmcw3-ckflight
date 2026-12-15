"""par-16 step 4: the 2-RX power-up / 12 V removal check of the AD9238 with U39 RT9013-30 at AVDD 3.0 V
(analysis/20_adc_2rx_apply/powerup.py, powerup_board.py) and its stored result sim/powerup.json.

No simulator and no KiCad here: the board facts are the stored sim/powerup_board.json (read from kicad/ by
powerup_board.py), the simulation result is the stored sim/powerup.json.
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "20_adc_2rx_apply"
I_LIMIT_MA = 10e-3                     # 10 uA logic input current (adi-ad9238-datasheet p.6 Table 3)


def _load(name, path):
    sys.path.insert(0, str(ROOT / "analysis" / "15_rx1_powerup"))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def pu():
    return _load("par16_powerup", HERE / "powerup.py")


@pytest.fixture(scope="module")
def pb():
    return _load("par16_powerup_board", HERE / "powerup_board.py")


@pytest.fixture(scope="module")
def board():
    return json.loads((HERE / "sim" / "powerup_board.json").read_text())


@pytest.fixture(scope="module")
def res():
    return json.loads((HERE / "sim" / "powerup.json").read_text())


# ---- the board read headless is the circuit simulated ---------------------------------------------------------------
def test_power_tree_nets_are_the_simulated_ones(board):
    p = board["pins"]
    assert p["U39.1"]["net"] == p["U39.3"]["net"] == "/3V8"          # RT9013 IN and EN on 3V8
    assert p["U39.5"]["net"] == "/fpga/adc/3V0"
    assert p["U24.6"]["net"] == "/3V8"                                  # 3V3A not ordered after 3V0 on the 2-RX
    assert p["U23.6"]["nodes"] == ["R308.2", "U23.6", "U50.1"] and p["R308.1"]["net"] == "/3V8"
    assert p["U25.5"]["nodes"] == ["R104.2", "U23.5", "U25.5", "U51.1"] and p["R104.1"]["net"] == "/3V8"
    assert p["U50.5"]["net"] == "/1V0" and p["U51.5"]["net"] == "/1V8"
    assert p["U50.6"]["net"] == p["U51.6"]["net"] == "/3V8"
    assert p["FB1.1"]["net"] == "/3V3D" and "U6.5" in p["U6.5"]["nodes"]  # U6 (clock) on 3V3D through FB1
    assert p["U22.6"]["net"] == p["U22.7"]["net"] == "/power/5V6"
    assert p["U45.4"]["net"] == "/3V3A"


def test_driven_adc_nets_are_the_simulated_ones(board):
    p, v = board["pins"], board["values"]
    assert p["R15.1"]["net"] == "/ADC_CLK" and p["U6.6"]["nodes"] == ["R15.2", "U6.6"]
    assert v["R15"] == "33" and v["R21"] == "33"
    for r in ("R97", "R98", "R99", "R100"):
        assert v[r] == "49.9"
    assert {p["R97.2"]["net"], p["R99.2"]["net"], p["R98.2"]["net"], p["R100.2"]["net"]} == {"/ADC2+", "/ADC2-", "/ADC1-", "/ADC1+"}
    for c in ("C163", "C164", "C165", "C166", "C167", "C168"):
        assert v[c] == "100p"
    # the four control balls go straight to U8 (no series resistor on the 2-RX) and PUDC_B is tied low
    for ball in ("U30.B1", "U30.B2", "U30.N2", "U30.P1"):
        assert len(p[ball]["nodes"]) == 2 and any(n.startswith("U8.") for n in p[ball]["nodes"]), ball
    assert p["R70.2"]["net"] == "GND" and v["R70"] == "0"
    # both IF chains have the rx1-05 values (1k / 10k / 5p, 10 nF, 2.2 nF, 2.2 uH)
    for r in ("R26", "R28", "R31", "R38"):
        assert v[r] == "1k"
    for r in ("R29", "R30", "R39", "R40"):
        assert v[r] == "10k"
    for c in ("C33", "C34", "C39", "C40"):
        assert v[c] == "5p"
    for c in ("C9", "C16", "C37", "C38"):
        assert v[c] == "10n"
    assert v["C36"] == "2.2n" and v["C13"] == "2.2n"


def test_cap_parser(pb):
    assert pb.cap_value_f("100n") == pytest.approx(1e-7)
    assert pb.cap_value_f("2.2u") == pytest.approx(2.2e-6)
    assert pb.cap_value_f("10uF 16V") == pytest.approx(1e-5)
    assert pb.cap_value_f("DNP") is None


def test_caps_with_the_par16_changes(pu, board):
    c = pu.caps(board)
    assert board["caps_uF"]["3V0"]["refs"] == ["C24", "C27", "C222", "C223", "C224", "C249"]
    assert c["3V0_today"] == pytest.approx(2.4)
    assert c["3V0"] == pytest.approx(2.4 - 1.0 + 10.0)                 # C222 1 uF -> 10 uF (par-15 placement)
    assert c["3V3D"] == pytest.approx(board["caps_uF"]["3V3D"]["uF"] + 10.1)


def test_loads_take_the_ad9238(pu):
    power = json.loads((ROOT / "analysis" / "16_adc_2rx" / "sim" / "power.json").read_text())
    assert pu.avdd_ma() == {"typ": power["ad9238"]["avdd_typ_mA"], "bound": power["ad9238"]["avdd_bound_mA"]}
    loads = pu.load_table()
    assert loads["1V0"] == pytest.approx(0.159006)
    assert 0.09 < loads["3V3D"] < 0.12 and 0.8 < loads["5V6"] < 1.0


# ---- the model numbers are the datasheets' ---------------------------------------------------------------------------
def test_ad9238_numbers(pu):
    assert pu.ABS_OVER == 0.3 and pu.I_LOGIC_MAX == 10e-6                    # p.7 Table 5, p.6 Table 3
    assert pu.C_VIN == 7e-12 and pu.C_LOGIC == 2e-12                          # p.4 Table 1, p.6 Table 3
    assert pu.CLK_PW_MIN_NS == 6.2 and (pu.VIH_MIN, pu.VIL_MAX) == (2.0, 0.8)  # p.6 Tables 3, 4 (-65)
    assert pu.PIN_NO == {"vinpa": 2, "vinna": 3, "vinpb": 15, "vinnb": 14, "clka": 63, "clkb": 18, "oeba": 59,
                         "oebb": 22, "pdwna": 60, "pdwnb": 21}                  # p.9 Table 6


def test_rt9013_numbers_and_model(pu):
    assert pu.RT_TOL == 0.02 and pu.RT_ILIM == (0.5, 0.6, 0.85)               # richtek-rt9013-datasheet p.3
    assert pu.RT_RON == (0.5, 0.8)                                           # 250 / 400 mV at 500 mA (p.3)
    assert (pu.RT_EN_VIL, pu.RT_EN_VIH, pu.RT_VIN_MIN) == (0.6, 1.6, 2.2)    # p.4, p.3
    assert pu.RT_T90_US[1] == 40.0                                           # "less than 40 us" (p.1)
    m = pu.RT9013
    assert "Dbody out in DBODY" in m and "Sdis out 0 0 enb SWDIS" in m and "ilim" in m


def test_corners_tie_the_rt9013_to_the_ldo_end(pu):
    cs = dict(pu.corners())
    assert len(cs) == 8
    for nm, kw in cs.items():
        slow = nm.endswith("ldos")
        assert kw["rt_von"] == (2.2 if slow else 1.6) and kw["rt_t90"] == (40.0 if slow else 15.0)


def test_netlist_has_every_driven_pin_and_the_fix_sets(pu):
    fit = {"td_us": 30.0, "tau_us": 55.0, "t90_us": 156.6}
    cap = {"12V": 51, "3V8": 80, "5V6": 50, "1V0": 178, "3V0": 11.4, "3V0_today": 2.4, "3V3A": 10.4, "1V8": 68,
           "3V3D": 82.7}
    loads = {"1V0": 0.159, "1V8": 0.097, "3V3A": 0.023, "3V3D": 0.107, "3V8": 0.168, "5V6": 0.889}
    ia = {"typ": 191.7, "bound": 232.7}
    txt, pins, bat = pu.netlist(pu.params(fix="none"), loads, fit, cap, ia)
    assert set(pins) == set(pu.PIN_LABEL) and not bat and "R15 u6o clk 33" in txt and "R997" not in txt
    assert "Rpuoeba v3v3d oeba" in txt and "XU24 v3v8 v3v8 v3v3a" in txt and "R308 v3v8 en23 10k" in txt
    txt, pins, bat = pu.netlist(pu.params(fix="chosen"), loads, fit, cap, ia)
    assert "R15 u6o clk 68" in txt and "R997 clk 0 680" in txt and set(bat) == set(pu.BAT_NODES)
    txt, pins, bat = pu.netlist(pu.params(fix="strap"), loads, fit, cap, ia)
    assert set(pins) == set(pu.VIN_PINS) | set(pu.CLK_PINS)
    assert set(bat) == {"pinpa", "pinna", "pinpb", "pinnb", "clk"} and "oeba" not in txt
    txt, pins, bat = pu.netlist(pu.params(fix="f4e"), loads, fit, cap, ia)
    assert "R15 u6o clk 33" in txt and "R997" not in txt and set(bat) == set(pu.BAT_NODES)
    txt, *_ = pu.netlist(pu.params(fix="none", ctl="high"), loads, fit, cap, ia)
    assert "Rdroeba v3v3d oeba 40" in txt


# ---- the stored result ------------------------------------------------------------------------------------------------
def test_stored_run_is_complete_and_sane(res):
    assert len(res["sets"]["main"]) == 96                       # 8 corners x IF 0 / full scale x 2 U39 modes x 3 fix sets
    assert all(c["ok"] for c in res["checks"]), [c["what"] for c in res["checks"] if not c["ok"]][:5]
    assert len(res["checks"]) > 500
    assert res["caps_uf"]["3V0"] == pytest.approx(11.4) and res["t_off_ms"] == 80.0
    for s in res["sets"]["main"].values():
        assert abs(s["v_settled"]["3V0"] - 3.0) < 0.06
        assert s["t_up90_ms"]["1V0"] < s["t_up90_ms"]["1V8"] < s["t_up90_ms"]["3V3D"]
        assert s["vcco_minus_vccaux_max_v"] <= 2.625
        assert s["avdd_minus_dvdd_max_v"] < res["ad9238"]["avdd_drvdd_max_v"]


def test_without_a_fix_the_pins_take_clamp_current(res):
    """The AD9238 on the 2-RX as it is (R15 33 ohm, no diode) puts more than 10 uA into its clamps."""
    none = [s for t, s in res["sets"]["main"].items() if t.endswith("_none")]
    assert len(none) == 32 and not any(s["adc_clamp_ok"] for s in none)


def test_with_the_chosen_set_or_the_straps_no_clamp_current_in_the_main_set(res):
    for t, s in res["sets"]["main"].items():
        if t.endswith(("_chosen", "_strap")):
            assert s["adc_clamp_ok"], t
            for ph in ("up", "down"):
                for pin, m in s[ph].items():
                    if pin == "bat_ma":
                        continue
                    assert m["i_adc_ma"] < I_LIMIT_MA, (t, ph, pin)
                    assert m["under_v"] >= 0.25, (t, ph, pin)


def test_verdict_rows(res, pu):
    v = res["verdict"]
    assert set(pu.PIN_LABEL) <= set(v)
    for pin in pu.PIN_LABEL:
        r = v[pin]
        assert r["chosen_ok"], pin
        n = r["none"]
        assert r["needs_f4e"] == (max(n["up"]["i_adc_ma"], n["down"]["i_adc_ma"]) >= I_LIMIT_MA)
    for pin in pu.CTL_PINS:
        assert v[pin]["strap"] is None                        # strapped to AGND: not driven
    # every driven pin takes clamp current without a fix: VIN at power-up, CLK and the control pins at removal
    assert all(v[p]["needs_f4e"] for p in pu.PIN_LABEL)
    for p in pu.VIN_PINS:
        assert v[p]["none"]["up"]["i_adc_ma"] > 1.0 and v[p]["none"]["down"]["i_adc_ma"] < I_LIMIT_MA
    for p in pu.CLK_PINS:
        assert v[p]["none"]["down"]["i_adc_ma"] > 1.0 and v[p]["none"]["up"]["i_adc_ma"] < I_LIMIT_MA
    for p in pu.CTL_PINS:
        assert v[p]["none"]["down"]["i_adc_ma"] > I_LIMIT_MA


def test_verdict_is_the_one_the_stored_sets_give(res, pu):
    assert json.loads(json.dumps(pu.pin_verdicts(res["sets"], res["steady"]), default=float)) == res["verdict"]


def test_f3a_is_needed_with_and_without_the_diode(res):
    f = res["verdict"]["_f3a"]
    assert f["needed"] and f["needed_without_diode"] and f["needed_with_diode"]
    assert f["worst_hi2"]["before"]["over_v"] > 0.1                          # R15 33 ohm: 3V3D +2 % over 3V0 -2 % + 0.3
    assert f["worst_hi2"]["bat"]["over_v"] > 0 and f["worst_hi2"]["bat"]["bat_model"] == "weak"
    assert f["worst_hi2"]["f3a_bat"]["over_v"] < -0.2 and f["worst_hi5"]["f3a_bat"]["over_v"] < 0
    assert f["bat_only_bat_mean_ua"]["nom"] > 100                             # the diode alone conducts every clock high


def test_vin_power_up_case_is_3v3a_before_3v0(res):
    """VIN takes current at power-up because U24 (3V3A, EN on 3V8) starts before U39 (3V0) on the 2-RX."""
    for t, s in res["sets"]["main"].items():
        if t.endswith("_none"):
            assert s["t_start_ms"]["3V3A"] < s["t_start_ms"]["3V0"], t


def test_only_the_documented_extreme_fails_with_a_fix(res):
    """With F3a and F4e (or the straps) every set passes except the weak BAT54C (Table 7 VF max) with the strong AD9238
    clamp (both assumptions at their ends), as on the 1-RX; it fails by a few uA at power-up on VIN."""
    for k, s in res["verdict"]["_sets"].items():
        if k.endswith(" none"):
            assert s["n_ok"] == 0, k
            continue
        if k.startswith("sweep_bat_weak_clamp_strong"):
            assert s["worst_pin"].startswith("vin") and s["worst_phase"] == "up" and s["worst_i_adc_ua"] < 20, k
            continue
        assert s["n_ok"] == s["n"], k


def test_strap_option(res):
    st = res["verdict"]["_straps"]
    assert st["strap_set_ok"] and st["bat54c_parts"] == {"driven": 5, "strapped": 3}
    assert st["balls_freed"] == ["B2", "P1", "B1", "N2"]
    assert st["driven_high_hi2_over_v_max"] > 0.1


def test_users_choice_control_pins_driven(res, pu):
    """The user, 2026-12-02: OEB_A, OEB_B, PDWN_A, PDWN_B stay on U30 (B2, P1, B1, N2), each with a BAT54C anode."""
    d = res["decision"]
    assert json.loads(json.dumps(pu.decision(res), default=float)) == d
    assert d["choice"] == "driven" and d["date"] == "2026-12-02"
    assert {k: v["u30_ball"] for k, v in d["pins"].items()} == {"OEB_A": "B2", "OEB_B": "P1", "PDWN_A": "B1",
                                                                 "PDWN_B": "N2"}
    assert {k: v["pin_no"] for k, v in d["pins"].items()} == {"OEB_A": 59, "OEB_B": 22, "PDWN_A": 60, "PDWN_B": 21}
    assert d["bat_anodes"] == 9 and d["bat54c_parts"] == 5 and len(d["bat_nodes"]) == 9
    assert d["f3a_needed"] and d["main_chosen_ok"] == "32/32"
    # before DONE the pins are pulled up: inside the limit with the diode, which takes well under 0.1 mA
    assert d["pre_config"]["pin_over_v_max"] < -0.1 and d["pre_config"]["bat_ma_max"] < 0.1
    # driven high: the diode current from the U30 output is inside the LVCMOS33 DRIVE 12 rating (ds181 p.9-10)
    h = d["driven_high"]
    assert 8.0 < h["bat_ma_max"] < 12.0 and h["worst_supply"] == "hi5" and h["drive_min_ma"] == 12
    assert h["u30_drop_v"] < pu.FPGA_VOH_DROP and h["pin_over_v_max"] < 0
    assert h["bank_ma_all_four"] < h["bank_ma_limit"]
    # back-feed into 3V0 with both channels down stays inside the AVDD operating range (p.4)
    assert h["backfeed_ok"] and all(b["v3v0"] < b["v3v3d"] for b in h["backfeed_3v0"].values())
    b = h["backfeed_3v0"]["nom"]
    assert b["i_load_ma"] == pytest.approx(b["n_high"] * b["i_pin_ma"], rel=1e-6)


def test_bat_vf_matches_the_simulated_driven_high_pin(res, pu):
    """The hand diode drop used for the back-feed agrees with the LTspice control-pin run at nominal supplies."""
    r = next(r for r in res["steady"]["ctl"] if r["drive"] == "high" and r["supply"] == "nom" and r["bat"]
             and r["adc_clamp"] == "typ")
    vf = pu.bat_vf(r["i_bat_ma"] * 1e-3, res["bat54c"]["typ"])
    assert vf == pytest.approx(r["v_pin"] - r["v3v0"], abs=0.005)


def test_clock_steady_state(res):
    rows = [r for r in res["steady"]["clk"] if r["set"] == "main"]
    assert {r["fix"] for r in rows} == {"before", "f3a", "f3a_bat", "bat"}
    for r in res["steady"]["clk"]:
        assert r["over_v"] == pytest.approx(r["hi_v"] - (r["v3v0"] + 0.3), abs=1e-9)
        assert r["pw_ok"] and r["vih_ok"] and r["vil_ok"]             # pulse width >= 6.2 ns (p.6), VIH / VIL (p.6)
        if r["fix"] in ("f3a", "f3a_bat"):
            assert r["over_v"] < 0.0 and r["clamp_ok"], r           # F3a: inside at every supply, model and clamp end
    assert max(r["over_v"] for r in rows if r["fix"] == "before") > 0.0


def test_control_pin_steady_state(res):
    ctl = res["steady"]["ctl"]
    assert {r["drive"] for r in ctl} == {"pullup330", "pullup90", "high"}
    for r in ctl:
        assert r["over_v"] == pytest.approx(r["v_pin"] - (r["v3v0"] + 0.3), abs=1e-9)
    # driven high from 3V3D +2 % against 3V0 -2 % the pin is over AVDD + 0.3 V with or without the diode
    hi = [r for r in ctl if r["drive"] == "high" and r["supply"] == "hi2" and not r["bat"]]
    assert hi and all(r["over_v"] > 0 for r in hi)
