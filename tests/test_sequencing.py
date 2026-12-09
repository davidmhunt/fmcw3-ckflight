"""ana-02 step 1: the 2-RX sequencing model in analysis/32_sequencing against its own netlist and the LTC2292 sheet.

No simulator here. The netlist is the export of kicad/ (kicad-cli, through ./run); the model text is generated and
inspected; the hand calculations are written in the test, not read from the model's stored output. Later steps of
ana-02 add the start-up time constants, the supervisor times and the netlist / .asc agreement to this file.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "analysis" / "32_sequencing"


def _load(name):
    sys.path.insert(0, str(HERE))
    spec = importlib.util.spec_from_file_location("seq32_" + name, HERE / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def B():
    return _load("powerup_board")


@pytest.fixture(scope="module")
def U(B):
    sys.modules["powerup_board"] = B          # powerup.py imports it by name
    return _load("powerup")


@pytest.fixture(scope="module")
def nl(B):
    return B.read()


def test_moved_files_are_in_the_folder():
    for f in ("powerup_sim.py", "chosen_sim.py", "sequence.py", "bat54c.py", "passcheck.py", "powerup.py",
              "powerup_board.py", "bat54c_curves.csv", "ld39200_fig23.csv"):
        assert (HERE / f).is_file(), f


def test_the_model_depends_only_on_what_the_netlist_has(B, nl):
    """Every refdes, value, MPN fragment and pin net the model assumes is in the export (a difference lists here)."""
    assert B.verify(nl) == []


def test_verify_reports_a_changed_value_and_a_missing_part(B, nl):
    class Fake:
        comps = {k: dict(v) for k, v in nl.comps.items()}
        nets = nl.nets
        byref = nl.byref
    Fake.comps["R15"]["value"] = "47"
    del Fake.comps["U51"]
    bad = B.verify(Fake)
    assert any(m.startswith("R15: value '47'") for m in bad)
    assert any(m.startswith("U51: missing") for m in bad)


def test_snapshot_for_the_sim_image_is_the_current_export(B, nl):
    snap = json.loads((HERE / "sim" / "netlist.json").read_text())
    assert snap["comps"] == nl.comps
    assert {k: [tuple(x) for x in v] for k, v in snap["nets"].items()} == nl.nets


def test_the_u8_pins_of_the_model_are_ltc2292_pins(B, nl):
    """Pin numbers against adi-ltc2293-2292-2291-datasheet p.11 and p.12 (the pin functions)."""
    sheet = {"AINA+": 1, "AINA-": 2, "AINB-": 15, "AINB+": 16, "CLKA": 8, "CLKB": 9, "MUX": 21, "SHDNB": 22,
             "OEB": 23, "OEA": 58, "SHDNA": 59}
    got = {v[0]: int(v[1]) for v in B.ADC_PINS.values()}
    assert got == sheet
    assert nl.comps["U8"]["value"] == "LTC2292"
    nets = B.adc_pin_nets(nl)
    assert nets["clka"]["net"] == nets["clkb"]["net"] == "/ADC_CLK"
    assert nets["mux"]["others"] == ["R21.1"]
    for k, ball in B.CONTROL_BALLS.items():
        assert nets[k]["others"] == ["U30.%s" % ball]


def test_caps_per_rail_are_the_sum_of_the_export(B, nl):
    """3V0: C24 C27 C222 C223 C224 C249 = 0.1 + 0.1 + 1 + 0.1 + 0.1 + 1 uF, summed by hand from the values."""
    caps = B.caps_per_rail(nl)
    assert caps["3V0"]["refs"] == ["C24", "C27", "C222", "C223", "C224", "C249"]
    assert caps["3V0"]["uF"] == pytest.approx(2.4, abs=1e-9)
    assert caps["3V8"]["uF"] == pytest.approx(80.0, abs=1e-9)          # 8 parts, C248 10 uF among them


def test_ltc2292_limits_against_the_sheet(U):
    """The numbers of adi-ltc2293-2292-2291-datasheet, written again here with their pages."""
    L = U.LIMITS
    assert (L["abs_over_v"][0], L["abs_over_v"][2]) == (0.3, 2)          # -0.3 V to VDD + 0.3 V
    assert (L["vdd_abs_max_v"][0], L["vdd_abs_max_v"][2]) == (4.0, 2)
    assert (L["i_clamp_analog_a"][0], L["i_clamp_analog_a"][2]) == (0.1, 5)   # Note 3: more than 100 mA
    assert L["i_logic_in_a"][0] == 10e-6 and L["i_logic_in_a"][2] == 4
    assert (L["vih_min_v"][0], L["vil_max_v"][0]) == (2.0, 0.8)
    assert (L["c_ain_f"][0], L["c_logic_f"][0]) == (4e-12, 3e-12)
    assert (L["vcm_v"][0], L["vcm_rout_ohm"][0]) == (1.5, 4.0)
    assert L["clk_pw_min_ns"][0] == 5.0
    assert all(x[1] == "adi-ltc2293-2292-2291-datasheet" for x in L.values())


def test_no_clamp_current_is_assumed_for_the_logic_pins(U):
    """Note 3 names the analog inputs only: the criterion for CLK, MUX, OE, SHDN is open, not chosen here."""
    assert U.I_CLAMP["analog"] == 0.1
    assert U.I_CLAMP["clock"] is None and U.I_CLAMP["control"] is None
    assert U.clamp_ok("analog", 0.05) is True and U.clamp_ok("analog", 0.2) is False
    assert U.clamp_ok("control", 1e-3) is None


def test_mode_divider_selects_the_duty_cycle_stabilizer_on(U, nl):
    """MODE at 2/3 VDD (p.12): R91 4.7k over R92 10k from 3V0 is 0.680 VDD, which the 5 ns CLK limit assumes."""
    v = U.vals(nl)
    ratio = v["R92"] / (v["R91"] + v["R92"])
    assert ratio == pytest.approx(10.0 / 14.7, rel=1e-9)
    assert abs(ratio - 2.0 / 3.0) < 0.02


def test_if_full_scale_from_the_amplifier_gain(U, nl):
    """+/-1 V at the ADC (SENSE on VDD, R93 and R20 are 0 ohm) over the gain R29 / (R26 + mixer source)."""
    v = U.vals(nl)
    rs = 1.0 / (1.0 / 49.9 + 1.0 / 120.0)
    assert U.amp_fs_v(v) == pytest.approx(1.0 * (1000.0 + rs) / 10000.0, rel=1e-9)
    assert v["R93"] == 0.0 and v["R20"] == 0.0


def test_loads_are_the_ana01_rows_summed_by_hand(U, nl):
    rows = json.loads((ROOT / "analysis" / "31_power" / "sim" / "currents.json").read_text())["rows"]
    # 3V0 is the LTC2292 VDD (78 mA typ) and the MODE divider R91 + R92 (3 V / 14.7k = 0.2041 mA)
    assert U.load_table(nl)["3V0"] == pytest.approx((78.0 + 0.2041) * 1e-3, rel=1e-6)
    assert 3.0 / 14.7e3 * 1e3 == pytest.approx(0.2041, abs=1e-4)
    typ = sum(r["typ"] for r in rows if r["path"][-1] == "U25" and r["typ"] is not None) * 1e-3
    assert U.load_table(nl)["3V3D"] == pytest.approx(typ, rel=1e-9)
    assert U.avdd_ma() == {"typ": 78, "max": 95}


def _text(U, nl, **kw):
    v = U.vals(nl)
    cap = {k: x["uF"] for k, x in U.B.caps_per_rail(nl).items()}
    vcm = {"a": U.caps_on_net(nl, "/ADC_VCMA"), "b": U.caps_on_net(nl, "/ADC_VCMB")}
    P = U.P
    p = U.params(if_amp=0.1, **kw)
    t, pins, bat = U.netlist(p, U.load_table(nl), P.fit_ld39200(), cap, U.avdd_ma(), v, vcm)
    return t, pins, bat


def test_generated_netlist_has_the_board_parts_as_built(U, nl):
    t, pins, bat = _text(U, nl)
    lines = {ln.split()[0]: ln.split() for ln in t.splitlines() if ln and ln[0] not in "*.+ "}
    assert lines["R15"][3] == "33" and "R997" not in lines                # R15 33 ohm, no shunt as built
    assert lines["R21"][3] == "33"
    assert lines["R91"][3] == "4700" and lines["R92"][3] == "10000"
    assert lines["R308"][3] == "10000" and lines["R104"][3] == "10000"
    assert lines["R97"][3] == "49.9" and lines["C163"][3] == "1e-10"
    assert "XU39" in lines and "LP5907_3P0_TRANS" in " ".join(lines["XU39"])
    assert bat == [] and len(pins) == 11
    # VCMB capacitors (C30 100n, C31 2.2u, C41 100n) and VCMA (C63, C216, C219)
    assert sorted(float(lines["CVb%d" % i][3]) for i in range(3)) == [1e-7, 1e-7, 2.2e-6]
    assert sorted(float(lines["CVa%d" % i][3]) for i in range(3)) == [1e-7, 1e-7, 2.2e-6]
    # one up and one down clamp per pin, 4 pF on the analog pins, 3 pF on the logic pins
    for k in pins:
        assert "D%su" % k in lines and "D%sd" % k in lines
    assert lines["Cainpa"][3] == "4p" and lines["Cclka"][3] == "3p" and lines["Cshdna"][3] == "3p"


def test_chosen_fix_set_adds_f3a_and_nine_bat54c(U, nl):
    t, pins, bat = _text(U, nl, fix="chosen")
    lines = {ln.split()[0]: ln.split() for ln in t.splitlines() if ln and ln[0] not in "*.+ "}
    assert lines["R15"][3] == "68" and lines["R997"][3] == "680"
    assert sorted(bat) == sorted(["pinpa", "pinna", "pinpb", "pinnb", "clk", "oea", "oeb", "shdna", "shdnb"])
    assert all(lines["Db%s" % n][2] == "v3v0" for n in bat)               # cathodes on 3V0
    # F3a at the CLK pin: 3V3D * 680 / (680 + 68 + 20 ohm) = 2.92 V (hand), inside VDD + 0.3 V at 3.0 V
    assert 3.3 * 680.0 / (680.0 + 68.0 + 20.0) == pytest.approx(2.922, abs=1e-3)


def test_the_1rx_models_are_kept_only_as_a_source(U):
    """The moved 1-RX files say so; the 2-RX runner imports only the shared models from powerup_sim."""
    head = (HERE / "powerup_sim.py").read_text()[:1200]
    assert "shelved" in head and "step 6" in head
    src = (HERE / "powerup.py").read_text()
    assert "AD9238" not in src.split('"""', 2)[2] and "RT9013" not in src.split('"""', 2)[2]
