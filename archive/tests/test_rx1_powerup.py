"""rx1-05 step 5: the pass check on fixture waveforms, the order map on a fixture netlist, and the LD39200
ramp fit against the points read from the datasheet figure (st-ld39200-datasheet p.13, Figure 23).

No simulator and no KiCad: the waveforms are built here, the netlist is a dict of components and nets in the
form rx2_dnp.netlist() returns.
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1] / "analysis" / "15_rx1_powerup"


def _load(name):
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(HERE.parent / "11_board_1rx"))
    spec = importlib.util.spec_from_file_location("rx1pu_" + name, HERE / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PC = _load("passcheck")
SEQ = _load("sequence")
SIM = _load("powerup_sim")


# ---- waveform fixtures ------------------------------------------------------------------------
T = np.linspace(0.0, 0.040, 40001)          # 40 ms, 1 us steps


def ramp(t0, t_rise, v_end):
    """0 until t0, linear to v_end over t_rise, then flat."""
    return np.clip((T - t0) / t_rise, 0.0, 1.0) * v_end


NOMINAL = {"3V0": 3.0, "3V3A": 3.3, "1V8": 1.8, "3V3D": 3.3, "1V0": 1.008}


def good_rails():
    """1V0 first, then 3V0, then 1V8, then 3V3D (the DS181 order, 3V0 before the rest)."""
    return {"1V0": ramp(0.002, 0.003, 1.008), "3V0": ramp(0.004, 0.003, 3.0), "3V3A": ramp(0.008, 0.002, 3.3),
            "1V8": ramp(0.008, 0.002, 1.8), "3V3D": ramp(0.012, 0.002, 3.3)}


def test_pin_inside_the_limit_passes():
    avdd = ramp(0.004, 0.003, 3.0)
    pin = np.minimum(avdd + 0.25, 3.25)     # follows AVDD at +0.25 V
    r = PC.pin_check(T, pin, avdd)
    assert r["ok"] and r["over_max_v"] < 0.0


def test_pin_above_avdd_plus_0p3_fails():
    avdd = ramp(0.004, 0.003, 3.0)
    pin = avdd + 0.35                        # 50 mV over AVDD + 0.3 V
    r = PC.pin_check(T, pin, avdd)
    assert not r["ok"]
    assert r["over_max_v"] == pytest.approx(0.05, abs=1e-9)


def test_pin_driven_before_avdd_fails():
    """CLK at 3.3 V while AVDD is still 0: the power-up failure the directive is about."""
    avdd = ramp(0.010, 0.003, 3.0)
    clk = ramp(0.002, 0.001, 3.3)
    assert not PC.pin_check(T, clk, avdd)["ok"]


def test_pin_below_agnd_minus_0p3_fails():
    avdd = np.full_like(T, 3.0)
    assert not PC.pin_check(T, np.full_like(T, -0.31), avdd)["ok"]
    assert PC.pin_check(T, np.full_like(T, -0.29), avdd)["ok"]


def test_clk_steady_state_3v3_on_3v0_fails_by_its_margin():
    """3V3D 3.3 V on a pin against AVDD 3.0 V: 3.3 V is exactly AVDD + 0.3 V, so a 2 % high 3V3D fails."""
    avdd = np.full_like(T, 3.0)
    assert PC.pin_check(T, np.full_like(T, 3.3), avdd)["ok"]
    assert not PC.pin_check(T, np.full_like(T, 3.3 * 1.02), avdd)["ok"]


def test_good_start_order_passes():
    r = good_rails()
    starts = {k: PC.first_cross(T, r[k], 0.1 * NOMINAL[k]) for k in ("3V3A", "1V8", "3V3D")}
    assert PC.start_check(T, r["3V0"], starts)["ok"]
    assert PC.order_check(T, r, NOMINAL, ["1V0", "1V8", "3V3D"])["ok"]


def test_rail_starting_before_3v0_fails():
    r = good_rails()
    r["3V3A"] = ramp(0.001, 0.002, 3.3)       # 3V3A starts at 1 ms, 3V0 passes 1.2 V near 5.2 ms
    starts = {k: PC.first_cross(T, r[k], 0.1 * NOMINAL[k]) for k in ("3V3A", "1V8", "3V3D")}
    res = PC.start_check(T, r["3V0"], starts)
    assert not res["ok"]
    assert res["per_rail"] == {"3V3A": False, "1V8": True, "3V3D": True}


def test_rail_that_never_starts_does_not_fail_the_start_check():
    r = good_rails()
    assert PC.start_check(T, r["3V0"], {"3V3A": None, "1V8": None, "3V3D": None})["ok"]


def test_fpga_rail_out_of_order_fails():
    r = good_rails()
    r["1V8"] = ramp(0.001, 0.002, 1.8)        # VCCAUX before VCCINT (1V0 up at ~5 ms)
    res = PC.order_check(T, r, NOMINAL, ["1V0", "1V8", "3V3D"])
    assert not res["ok"] and res["out_of_order"] == [("1V0", "1V8")]
    r = good_rails()
    r["3V3D"] = ramp(0.004, 0.002, 3.3)       # VCCO before VCCAUX
    res = PC.order_check(T, r, NOMINAL, ["1V0", "1V8", "3V3D"])
    assert not res["ok"] and ("1V8", "3V3D") in res["out_of_order"]


def test_fpga_rail_missing_while_a_later_one_is_up_fails():
    r = good_rails()
    r["1V0"] = np.zeros_like(T)
    assert not PC.order_check(T, r, NOMINAL, ["1V0", "1V8", "3V3D"])["ok"]


def test_vcco_minus_vccaux_above_limit_too_long_fails():
    vcco = np.full_like(T, 3.3)
    vccaux = np.full_like(T, 0.5)             # difference 2.8 V, over 2.625 V
    # 40 ms is under 300 ms: passes the time, so stretch the axis to 0.5 s
    t = np.linspace(0.0, 0.5, 5001)
    vcco, vccaux = np.full_like(t, 3.3), np.full_like(t, 0.5)
    res = PC.vcco_vccaux_check(t, vcco, vccaux)
    assert not res["ok"] and res["max_v"] == pytest.approx(2.8)
    assert res["t_above_s"] > PC.T_VCCO2VCCAUX_S


def test_vcco_minus_vccaux_above_limit_briefly_passes():
    vcco = np.full_like(T, 3.3)
    vccaux = np.full_like(T, 0.5)             # 40 ms above the limit, under 300 ms
    assert PC.vcco_vccaux_check(T, vcco, vccaux)["ok"]


def test_vcco_minus_vccaux_within_limit_passes_for_any_time():
    t = np.linspace(0.0, 2.0, 2001)
    vcco, vccaux = np.full_like(t, 3.3), np.full_like(t, 1.0)     # 2.3 V
    assert PC.vcco_vccaux_check(t, vcco, vccaux)["ok"]


def test_good_ramp_keeps_vcco_minus_vccaux_inside():
    r = good_rails()
    res = PC.vcco_vccaux_check(T, r["3V3D"], r["1V8"])
    assert res["ok"] and res["max_v"] <= PC.VCCO_VCCAUX_MAX_V


def test_limits_match_the_sources():
    assert PC.VCCO_VCCAUX_MAX_V == SIM.VCCO_VCCAUX_MAX == SEQ.VCCO_VCCAUX_MAX == 2.625
    assert PC.ABS_OVER_V == SIM.ABS_OVER == 0.3
    assert PC.EN_VIH_V == SEQ.EN_VIH["LD39200"]


# ---- the order map on a fixture netlist -------------------------------------------------------
def fixture_netlist(en23, en25):
    """12 V bucks U17 (1V0) and U18 (3V8), U39 (3V0) from 3V8, LD39200 U24 (3V3A, EN on 3V8), U23 (1V8) and U25 (3V3D) from 3V8.
    en23 / en25 name the nets on the EN pin of U23 / U25; 'via R996' puts R996 10k to 3V0 in front of U23 EN."""
    comps = {"U17": "LMR51420", "U18": "LMR51420", "U39": "LP5907-3.0", "U23": "LD3920", "U25": "LD3920", "U24": "LD3920"}
    comps = {k: dict(value=v, fp="x", sheet="/") for k, v in comps.items()}
    for r in ("R32", "R33", "R100", "R101", "R996"):
        comps[r] = dict(value="10k", fp="SMD_0402", sheet="/")
    nets = {
        "/power/12V": [("U17", "3"), ("U17", "5"), ("U18", "3"), ("U18", "5")],
        "Net-FB17": [("U17", "4"), ("R32", "2"), ("R33", "1")],
        "/1V0": [("R32", "1")],
        "Net-FB18": [("U18", "4"), ("R100", "2"), ("R101", "1")],
        "/3V8": [("R100", "1"), ("U39", "1"), ("U39", "3"), ("U23", "7"), ("U23", "8"), ("U25", "7"), ("U25", "8"),
                  ("U24", "7"), ("U24", "8"), ("U24", "6")],
        "/fpga/adc/3V0": [("U39", "5")],
        "/1V8": [("U23", "1")],
        "/3V3D": [("U25", "1")],
        "/3V3A": [("U24", "1")],
        "Net-PG23": [("U23", "5")],
        "Net-PG25": [("U25", "5")],
        "GND": [("R33", "2"), ("R101", "2")],
    }

    def tie(unit, where):
        if where == "12V":
            nets["/power/12V"].append((unit, "6"))
        elif where == "PG23":
            nets["Net-PG23"].append((unit, "6"))
        elif where == "via R996":
            nets["Net-(%s-EN)" % unit] = [(unit, "6"), ("R996", "2")]
            nets["/fpga/adc/3V0"].append(("R996", "1"))
        else:
            raise ValueError(where)

    tie("U23", en23)
    tie("U25", en25)
    return comps, nets


def classes(en23, en25):
    comps, nets = fixture_netlist(en23, en25)
    regs = SEQ.regulators(comps, nets)
    return {o[0]: SEQ.classify(o, regs, comps, nets)[0] for o in SEQ.ORDERS}, regs


def test_fixture_regulators_are_found():
    _, regs = classes("12V", "12V")
    assert regs["U17"]["out"] == "/1V0" and regs["U18"]["out"] == "/3V8"
    assert regs["U39"]["out"] == "/fpga/adc/3V0" and regs["U23"]["pg"] == "Net-PG23"


def test_en_on_12v_is_timing():
    c, _ = classes("12V", "12V")
    assert c["on-3V0-1V8"] == "timing"           # U23 EN on 12 V: nothing ties it to U39
    assert c["on-VCCINT-VCCAUX"] == "timing"
    assert c["on-VCCAUX-VCCO"] == "timing"       # U25 EN on 12 V as well


def test_en_on_a_pg_is_design():
    c, _ = classes("12V", "PG23")
    assert c["on-VCCAUX-VCCO"] == "design"       # U25 EN on the U23 PG
    assert c["on-VCCINT-VCCAUX"] == "timing"     # U23 EN still on 12 V


def test_en_on_3v0_through_a_resistor_is_design_and_the_pg_chain_follows():
    c, regs = classes("via R996", "PG23")
    assert c["on-3V0-1V8"] == "design"           # series R996 followed to U39
    assert c["on-3V0-3V3D"] == "design"          # U25 <- U23 PG <- U39
    assert c["on-VCCAUX-VCCO"] == "design"
    assert c["on-VCCINT-VCCAUX"] == "timing"     # 1V0 (U17) is not in the chain
    assert SEQ.en_source(regs["U23"], regs, *fixture_netlist("via R996", "PG23"))[:2] == ("rail", "U39")
    assert SEQ.en_source(regs["U25"], regs, *fixture_netlist("via R996", "PG23"))[:2] == ("pg", "U23")


def test_power_off_orders_are_timing_without_a_feed():
    c, _ = classes("via R996", "PG23")
    for oid in ("off-3V3D-3V0", "off-VCCO-VCCAUX", "off-VCCAUX-VCCINT"):
        assert c[oid] == "timing"


def test_order_map_file_marks_every_timing_row_with_a_fix():
    import csv
    rows = list(csv.DictReader(open(HERE / "sequence.csv")))
    assert rows
    for r in rows:
        assert r["class_rx1"] in ("design", "timing")
        if r["class_rx1"] == "timing":
            assert r["fixes"], r["id"]


# ---- the LD39200 ramp fit against the figure points -------------------------------------------
def test_fig23_points_are_a_rising_ramp_to_3v3():
    t, v = SIM.read_fig23()
    assert len(t) >= 20
    assert np.all(np.diff(t) > 0)
    assert np.all(np.diff(v) >= -0.02)           # read-off noise only
    assert v[0] < 0.1 and 3.1 < v[-1] < 3.4      # 3.3 V output (Figure 23: 3.7 V in, 3.3 V out)


def test_ld39200_ramp_fit_matches_the_plot_points():
    t, v = SIM.read_fig23()
    f = SIM.fit_ld39200(t, v)
    assert f["rms_v"] < 0.15 and f["max_err_v"] < 0.3
    model = SIM.ramp_model(t, f["td_us"], f["tau_us"])
    assert np.sqrt(np.mean((model - v) ** 2)) == pytest.approx(f["rms_v"], abs=1e-9)
    assert f["t90_us"] == pytest.approx(f["td_us"] + f["tau_us"] * np.log(10))
    # the EN-to-90 % time against the 0.1 to 0.3 ms band sequence.py and the simulation use
    assert 100.0 <= f["t90_us"] <= 300.0
    # the 90 % point of the plot itself (first point at or above 0.9 x 3.3 V) is close to the model's
    t90_plot = t[np.nonzero(v >= 0.9 * 3.3)[0][0]]
    assert abs(t90_plot - f["t90_us"]) < 40.0


def test_ld39200_fit_recovers_a_known_ramp():
    t = np.arange(0.0, 800.0, 10.0)
    v = SIM.ramp_model(t, 30.0, 60.0)
    f = SIM.fit_ld39200(t, v)
    assert f["td_us"] == pytest.approx(30.0, abs=1.0) and f["tau_us"] == pytest.approx(60.0, abs=1.0)
    assert f["rms_v"] < 0.01


def test_ld39200_fit_default_reads_the_csv():
    assert SIM.fit_ld39200()["rms_v"] < 0.15


# ---- step 6: the chosen set (F1c, F3a, F4e), its models and its results ------------------------
import csv       # noqa: E402
import json      # noqa: E402
import math      # noqa: E402

ROOT = HERE.parents[1]
BAT = _load("bat54c")
JIT = _load("clock_jitter")


@pytest.fixture(scope="module")
def changes():
    return {r["id"]: r for r in csv.DictReader(open(ROOT / "parts" / "rx1_changes.csv"))}


@pytest.fixture(scope="module")
def chosen():
    return json.loads((HERE / "sim" / "chosen.json").read_text())


@pytest.fixture(scope="module")
def clock():
    return json.loads((HERE / "sim" / "clock.json").read_text())


@pytest.fixture(scope="module")
def jitter():
    return json.loads((HERE / "sim" / "clock_jitter.json").read_text())


def by_refs(changes, ref):
    rows = [r for r in changes.values() if ref in r["refs"].split(";")]
    assert len(rows) == 1, ref
    return rows[0]


# the chosen fixes are rows of rx1_changes.csv with the nets of step 2
def test_f1c_row_is_the_tps3808_with_its_nets(changes):
    r = by_refs(changes, "U50")
    assert r["status"] == "decided" and r["kind"] == "new"
    t = r["to"]
    assert "TPS3808G09DBVR" in t and "C24584" in t and "SOT-23-6" in t
    for net in ("pin 5 SENSE on /1V0", "pin 1 RESET", "U23 EN node", "R996 10k to 3V0", "pin 6 VDD on /3V8",
                "pin 2 GND", "pin 3 MR and pin 4 CT not connected"):
        assert net in t, net
    assert "ti-tps3808-datasheet" in r["evidence"]


def test_f3a_rows_are_r15_68_and_r997_680_to_gnd(changes):
    r15, r997 = by_refs(changes, "R15"), by_refs(changes, "R997")
    assert r15["status"] == r997["status"] == "decided"
    assert r15["kind"] == "value" and r15["from"].startswith("33 ohm") and r15["to"].startswith("68 ohm 0402")
    assert r997["kind"] == "new" and r997["to"].startswith("680 ohm 0402")
    assert "C25130" in r997["to"] and "AD9237 pin 2" in r997["to"] and "to GND" in r997["to"]
    assert "C25131" in r15["to"]


def test_f4e_rows_are_two_bat54c_on_the_pin_nets_with_cathodes_on_3v0(changes):
    d8, d9 = by_refs(changes, "D8"), by_refs(changes, "D9")
    for r in (d8, d9):
        assert r["status"] == "decided" and r["kind"] == "new"
        assert "BAT54C,215" in r["to"] and "C37704" in r["to"] and "common cathode" in r["to"]
        assert "pin 3 cathodes on /fpga/adc/3V0" in r["to"] and "AD9237 AVDD decoupling" in r["to"]
    assert "pins 27, 32" in d8["to"]
    assert "anode on VIN+ (U8 pin 29" in d8["to"] and "pin 2 anode on VIN- (pin 30" in d8["to"]
    assert "anode on CLK (U8 pin 2" in d9["to"] and "pin 2 anode on PDWN (U8 pin 4" in d9["to"]


def test_chosen_rows_match_the_simulation_inputs(chosen):
    assert (chosen["f3a"]["r15"], chosen["f3a"]["rsh"]) == (68.0, 680.0)
    assert set(chosen["tps3808"]) == {"typ", "early", "late"}
    assert set(chosen["bat54c"]) >= {"typ", "weak", "strong"}
    for c in chosen["cases"].values():
        assert c["params"]["r15"] == 68.0 and c["params"]["rsh"] == 680.0 and c["params"]["tps"]["vit"] == 0.84


# the BAT54C model reproduces the datasheet points within its stated error
@pytest.mark.parametrize("name, fset", [("typ", "fwd_typ_25c"), ("weak", "fwd_max_25c"), ("strong", "fwd_typ_125c"),
                                        ("t85", "fwd_typ_85c")])
def test_bat54c_forward_fit_reproduces_the_sheet_points(name, fset):
    m, d = BAT.models()[name], BAT.read_curves()
    v, i = d[fset]
    err = (BAT.vf_model(i * 1e-3, m["Is"], m["N"], m["Rs"]) - v) * 1e3        # mV
    assert float(np.sqrt(np.mean(err ** 2))) == pytest.approx(m["rms_mv"], abs=1e-6)
    assert float(np.max(np.abs(err))) == pytest.approx(m["max_mv"], abs=1e-6)
    # the stated error: typ 1 mV rms (2.3 max), strong 2.9 (6.4), weak (the Table 7 limit curve) 6.2 (11.3)
    assert m["rms_mv"] <= {"typ": 1.1, "weak": 6.5, "strong": 3.0, "t85": 0.4}[name]
    assert m["max_mv"] <= {"typ": 2.5, "weak": 12.0, "strong": 6.5, "t85": 0.5}[name]


def test_bat54c_table7_points():
    """Table 7: VF max 0.24 V at 0.1 mA, 0.32 V at 1 mA, 0.40 V at 10 mA, 0.50 V at 30 mA, 0.80 V at 100 mA, so the
    weak model (fitted to them) lies within its stated 12 mV of them, and the typical model lies below them."""
    d = BAT.read_curves()
    v, i = d["fwd_max_25c"]
    assert list(i) == [0.1, 1, 10, 30, 100] and list(v) == [0.24, 0.32, 0.40, 0.50, 0.80]
    mods = BAT.models()
    w = BAT.vf_model(i * 1e-3, mods["weak"]["Is"], mods["weak"]["N"], mods["weak"]["Rs"])
    assert np.max(np.abs(w - v)) < 0.012
    t = BAT.vf_model(i * 1e-3, mods["typ"]["Is"], mods["typ"]["N"], mods["typ"]["Rs"])
    assert np.all(t[:-1] < v[:-1])           # typical below the maximum over the points it was read at (0.1 to 30 mA)


def test_bat54c_capacitance_and_reverse_current_against_the_sheet():
    d = BAT.read_curves()
    m = BAT.models()
    vr, c = d["cap_typ_25c"]
    ok = vr <= BAT.CAP_FIT_VMAX
    cj = BAT.cj_model(vr[ok], m["typ"]["Cjo_pf"], m["typ"]["Vj"], m["typ"]["M"])
    assert np.max(np.abs(cj - c[ok])) == pytest.approx(m["typ"]["cap_max_pf"], abs=1e-9) and m["typ"]["cap_max_pf"] < 0.35
    # Table 7: Cd max 10 pF at VR 1 V (weak model sits on it)
    assert BAT.cj_model(1.0, m["weak"]["Cjo_pf"], m["weak"]["Vj"], m["weak"]["M"]) == pytest.approx(10.0, abs=1e-6)
    assert BAT.cj_model(1.0, m["typ"]["Cjo_pf"], m["typ"]["Vj"], m["typ"]["M"]) < 10.0
    # Figure 2, 25 C typical: 0.245 uA at 1 V; the model's reverse current (about Is) is within 5 %
    assert m["typ"]["reverse_check"]["ir_model_ua"] == pytest.approx(0.245, rel=0.05)
    assert m["weak"]["reverse_check"]["ir_model_ua"] < 2.0           # Table 7 IR max 2 uA at 25 V
    assert "Is=" in BAT.spice_model("DX", m["typ"]) and "Cjo=" in BAT.spice_model("DX", m["typ"])


def test_chosen_json_carries_the_same_bat54c_fit(chosen):
    for k, m in BAT.models().items():
        assert chosen["bat54c"][k]["Is"] == pytest.approx(m["Is"], rel=1e-9)
        assert chosen["bat54c"][k]["rms_mv"] == pytest.approx(m["rms_mv"], rel=1e-9)


# the TPS3808 parameters match step 1 (ti-tps3808-datasheet p.3, p.6, p.7)
def test_tps3808_parameters_match_the_sheet():
    assert SIM.TPS_VIT == pytest.approx((0.84 * 0.985, 0.84, 0.84 * 1.015))      # G09 VIT 0.84 V +/-1.5 %
    assert SIM.TPS_HYS == (0.0, 0.01, 0.025)                                      # 1 % typ, 2.5 % max
    assert SIM.TPS_TD_MS == (12.0, 20.0, 28.0)                                    # CT open
    assert SIM.TPS_VPOR == 0.8
    assert "vpor=0.8" in SIM.TPS3808 and "vit=0.84" in SIM.TPS3808 and "td=20m" in SIM.TPS3808


def test_tps3808_ends_in_the_result(chosen):
    t = chosen["tps3808"]
    assert t["typ"] == {"vit": 0.84, "hys": 0.01, "td_ms": 20.0}
    assert t["early"]["td_ms"] == 12.0 and t["late"]["td_ms"] == 28.0
    assert t["early"]["vit"] < 0.84 < t["late"]["vit"] and t["late"]["hys"] == 0.025
    assert chosen["tps3808_fixed"]["vpor_v"] == 0.8


def test_u23_en_is_released_td_after_1v0_passes_vit(chosen):
    """RESET held low until td after SENSE passes VIT + VHYS: U23 EN follows at the CT-open delay of the end modelled."""
    for sname, td in (("tps_early", 12.0), ("tps_late", 28.0)):
        for tag, s in chosen["sets"][sname].items():
            assert s["t_u23_en_ms"] - s["t_1v0_vit_ms"] == pytest.approx(td, abs=0.5), (sname, tag)
    for tag, s in chosen["sets"]["main"].items():
        assert s["t_u23_en_ms"] - s["t_1v0_vit_ms"] == pytest.approx(20.0, abs=0.5), tag


def test_f1c_holds_the_fpga_power_up_order_by_design(chosen):
    """1V0 reaches its threshold before U23 (1V8) starts in every case, and 1V8 starts after it."""
    for sname in ("main", "tps_early", "tps_late"):
        for tag, s in chosen["sets"][sname].items():
            assert s["t_u23_en_ms"] > s["t_1v0_vit_ms"], (sname, tag)
            assert s["t_up90_ms"]["1V0"] < s["t_up90_ms"]["1V8"] < s["t_up90_ms"]["3V3D"], (sname, tag)


# the pass check holds on the chosen-set result
I_LIMIT_MA = 10e-3          # 10 uA logic input current (adi-ad9237-datasheet p.4); the pass mark of chosen_sim.py


def test_pass_check_holds_on_the_chosen_set(chosen):
    """No current into the AD9237 clamps (peak under 10 uA) on any pin, power-up and 12 V removal, over the 8 power
    corners x IF zero / full scale x both U39 modes, and at the weak and strong ends of the BAT54C and the TPS3808."""
    assert len(chosen["sets"]["main"]) == 32
    for sname in ("main", "tps_early", "tps_late", "bat_weak", "bat_strong"):
        for tag, s in chosen["sets"][sname].items():
            assert s["adc_clamp_ok"], (sname, tag)
            for ph in ("up", "down"):
                for pin in ("vinp", "vinn", "clk", "pdwn"):
                    assert s[ph][pin]["i_adc_ma"] < I_LIMIT_MA, (sname, tag, ph, pin)
                    assert s[ph][pin]["under_v"] >= 0.25, (sname, tag, ph, pin)    # no dip below AGND - 0.3 V + 50 mV
            assert s["vcco_minus_vccaux_max_v"] <= PC.VCCO_VCCAUX_MAX_V


def test_pass_check_agrees_with_passcheck_on_the_saved_traces(chosen):
    """The recorded per-pin over_v of the case is the one in the set summary the pass check reads."""
    tag, c = next((t, c) for t, c in chosen["cases"].items() if "iffs_ti" in t)
    for pin in ("clk", "pdwn"):
        for ph in ("up", "down"):
            s = c["pins"][pin][ph]
            assert s["over_max_v"] == pytest.approx(chosen["sets"]["main"][tag][ph][pin]["over_v"])
    assert not c["log_warn"]


def test_power_up_never_over_avdd_plus_0p3_with_the_chosen_set(chosen):
    for tag, s in chosen["sets"]["main"].items():
        for pin in ("vinp", "vinn", "clk", "pdwn"):
            assert s["up"][pin]["over_v"] <= 0.0, (tag, pin)


def test_the_extreme_combinations_that_do_not_pass_are_the_documented_ones(chosen):
    """The weak BAT54C (Table 7 VF max) together with the strong AD9237 clamp lets the AD9237 clamp share the removal
    current: those cases are not hidden, they are the only ones that fail, and only on the removal."""
    bad = {sn: sorted(t for t, s in tags.items() if not s["adc_clamp_ok"]) for sn, tags in chosen["sets"].items()}
    for sn, tags in bad.items():
        if sn not in ("bat_weak_clamp_strong", "vpgmin"):
            assert not tags, sn
    assert all("batweakclampstrong" in t for t in bad["vpgmin"])
    assert all(s["up"][p]["i_adc_ma"] < I_LIMIT_MA for s in chosen["sets"]["bat_weak_clamp_strong"].values()
               for p in ("vinp", "vinn", "clk", "pdwn"))


def test_pdwn_low_level_against_vil(chosen):
    """PDWN driven low through R992 with D9B: the BAT54C reverse current raises it; typ, weak and 85 C stay under VIL max
    0.8 V (adi-ad9237-datasheet p.4); the 125 C typical curve does not (recorded, not hidden)."""
    p = chosen["pdwn_low"]
    for m in ("typ", "weak", "t85"):
        assert p[m]["ok"] and p[m]["v_pdwn"] < 0.8
    assert not p["strong"]["ok"] and p["strong"]["v_pdwn"] > 0.8
    # V = R992 x I: 10 kohm times the diode reverse current
    for m in p.values():
        assert m["v_pdwn"] == pytest.approx(10e3 * m["i_d9b_ua"] * 1e-6, rel=0.02, abs=1e-5)


# the clock analysis numbers follow the formula
@pytest.mark.parametrize("f_mhz, ps, db", [(0.2, 0.5, 124.04), (1.0, 0.5, 110.0), (5.0, 0.5, 96.1), (20.0, 0.5, 84.0)])
def test_snr_jitter_formula(f_mhz, ps, db):
    assert JIT.snr_jitter_db(f_mhz * 1e6, ps * 1e-12) == pytest.approx(-20 * math.log10(2 * math.pi * f_mhz * 1e6 * ps * 1e-12))
    assert JIT.snr_jitter_db(f_mhz * 1e6, ps * 1e-12) == pytest.approx(db, abs=0.1)


def test_jitter_inverse_functions_round_trip():
    f, tj = 5e6, 0.3e-12
    assert JIT.allowed_tj_s(f, JIT.snr_jitter_db(f, tj)) == pytest.approx(tj)
    assert JIT.f_at_snr_hz(tj, JIT.snr_jitter_db(f, tj)) == pytest.approx(f)
    assert JIT.degradation_db(f, 0.0, 66.6) == 0.0
    loss = JIT.degradation_db(f, 1e-12, 66.6)
    assert JIT.f_at_degradation_hz(1e-12, 66.6, loss) == pytest.approx(f)
    assert JIT.tj_for_loss_s(f, 66.6, loss) == pytest.approx(1e-12)


def test_clock_jitter_table_follows_the_formula(jitter):
    assert jitter["formula"] == "SNR_jitter = -20 log10(2 pi f tj)" and jitter["tj_adc_ps"] == 0.5
    assert [r["fin_mhz"] for r in jitter["table"]] == [0.2, 1.0, 5.0, 20.0]
    src = jitter["source_jitter_fs_12k"]
    assert src == pytest.approx(math.hypot(jitter["y2_jitter_fs"]["12 kHz"], jitter["pl133_add_fs"]))
    for r in jitter["table"]:
        f = r["fin_mhz"] * 1e6
        assert r["snr_aperture_0p5ps_db"] == pytest.approx(-20 * math.log10(2 * math.pi * f * 0.5e-12))
        assert r["snr_source_only_db"] == pytest.approx(-20 * math.log10(2 * math.pi * f * src * 1e-15))
        assert r["allowed_tj_ps_for_snr_typ"] == pytest.approx(10 ** (-66.6 / 20) / (2 * math.pi * f) * 1e12)
        assert r["allowed_tj_ps_for_snr_min"] == pytest.approx(10 ** (-65.3 / 20) / (2 * math.pi * f) * 1e12)
        for n in (1.0, 5.0, 10.0):
            for kind in ("nominal", "worst"):
                add = jitter["added_jitter_fs"]["f3a_bat"][str(n)][kind + "_fs"]
                cp = r["clock_path"]["f3a_bat"][str(n)][kind]
                assert cp["tj_fs"] == pytest.approx(math.hypot(src, add))
                assert cp["snr_db"] == pytest.approx(-20 * math.log10(2 * math.pi * f * cp["tj_fs"] * 1e-15))
                assert cp["total_rss_snr_db"] == pytest.approx(
                    -20 * math.log10(2 * math.pi * f * math.hypot(0.5e-12, cp["tj_fs"] * 1e-15)))
                assert cp["loss_db_typ"] >= 0.0


def test_added_jitter_is_noise_over_slew(jitter):
    for fix, sl in jitter["slew"].items():
        for n in (1.0, 5.0, 10.0):
            a = jitter["added_jitter_fs"][fix][str(n)]
            assert a["nominal_fs"] == pytest.approx(n * 1e-3 / (sl["nominal_v_per_ns"] * 1e9) * 1e15)
            assert a["worst_fs"] == pytest.approx(n * 1e-3 / (sl["worst_v_per_ns"] * 1e9) * 1e15)
            assert a["worst_fs"] >= a["nominal_fs"]
    # the diode slows the edge a little: more added jitter with it than without, less than 2 x
    s, w = jitter["slew"]["f3a_bat"]["nominal_v_per_ns"], jitter["slew"]["f3a"]["nominal_v_per_ns"]
    assert s < w < 2 * s


def test_clock_starts_to_matter_frequencies_follow_from_the_jitter(jitter):
    fm = jitter["f_matter_mhz"]
    assert fm["aperture_alone_equals_adc_snr_typ_mhz"] == pytest.approx(
        10 ** (-66.6 / 20) / (2 * math.pi * 0.5e-12) / 1e6)
    for k, v in fm["per_noise"].items():
        tj = v["tj_fs"] * 1e-15
        for key, loss in (("f_0p1db_typ_mhz", 0.1), ("f_1db_typ_mhz", 1.0), ("f_3db_typ_mhz", 3.0)):
            assert JIT.degradation_db(v[key] * 1e6, tj, 66.6) == pytest.approx(loss, abs=1e-6), (k, key)
    # nothing above Nyquist at 40 MSPS (20 MHz) is needed for the source alone: it costs under 0.1 dB at 20 MHz
    assert fm["nyquist_mhz_at_40_msps"] == 20.0 and fm["source_only_0p1db_typ_mhz"] > 20.0
    assert jitter["table"][-1]["loss_db_source_only_typ"] < 0.1


def test_mode_level_is_two_thirds_avdd(jitter):
    assert jitter["mode"]["fraction_of_avdd"]["nominal"] == pytest.approx(2 / 3, abs=0.005)
    assert JIT.mode_level()["fraction_of_avdd"]["nominal"] == pytest.approx(
        jitter["mode"]["fraction_of_avdd"]["nominal"])


def test_clock_steady_state_rows_follow_their_definitions(clock):
    rows = [r for r in clock["rows"] if r["fix"] == "f3a_bat" and r["set"] == "main"]
    assert sorted({r["rate_msps"] for r in rows}) == [20, 30, 40]
    assert sorted({r["supply"] for r in rows}) == ["hi2", "hi5", "lo2", "lo5", "nom"]
    assert len(rows) == 15
    for r in rows:
        assert r["limit_v"] == pytest.approx(r["v3v0"] + 0.3)
        assert r["over_v"] == pytest.approx(r["hi_v"] - r["limit_v"], abs=1e-6)
        assert r["duty"] == pytest.approx(r["pw_high_ns"] / r["period_ns"], abs=2e-3)
        assert r["period_ns"] == pytest.approx(1000.0 / r["rate_msps"])
        assert r["pw_min_ns"] == pytest.approx(min(r["pw_high_ns"], r["pw_low_ns"]))
        assert r["pw_ok"] == (r["pw_min_ns"] >= clock["pw_min_ns"])
        assert r["pw_high_ns"] + r["pw_low_ns"] == pytest.approx(r["period_ns"], rel=0.02)
        assert r["vih_ok"] and r["vil_ok"]
        assert r["hi_v"] > clock["vih_min"] and r["lo_v"] < clock["vil_max"]
        assert r["over_v"] < 0.0                       # F3a: the CLK high level stays under AVDD + 0.3 V at every supply end
    assert clock["pw_min_ns"] == 8.8                   # adi-ad9237-datasheet p.5


def test_clock_before_f3a_is_over_the_limit_at_the_supply_ends(clock):
    """The 'before' rows (R15 33 ohm, no divider, no diode) are the case F3a answers: over at +/-5 %."""
    rows = [r for r in clock["rows"] if r["fix"] == "before"]
    assert rows and max(r["over_v"] for r in rows) > 0.0
    rows_f = [r for r in clock["rows"] if r["fix"] == "f3a_bat"]
    assert max(r["over_v"] for r in rows_f) < 0.0


# ---- step 7: the report on the CPSL@Duke template -------------------------------------------------
import re        # noqa: E402

import yaml      # noqa: E402

sys.path.insert(0, str(ROOT / "tools"))
import deck_template as DT   # noqa: E402


@pytest.fixture(scope="module")
def deck():
    return yaml.safe_load((HERE / "deck.yaml").read_text())


@pytest.fixture(scope="module")
def deck_template():
    return yaml.safe_load((HERE / "deck.template.yaml").read_text())


def test_deck_is_on_the_template_with_known_layouts(deck):
    assert deck["template"] == "reports/templates/CPSL@Duke_Template.pptx"
    slides = deck["slides"]
    assert slides[0]["layout"] == "title"
    assert all(s["layout"] in DT.TEMPLATE_LAYOUTS for s in slides)
    assert all(s.get("title") for s in slides)
    assert "{{" not in json.dumps(slides), "an unfilled placeholder is left in deck.yaml"


def test_deck_covers_the_sections_the_directive_asks_for(deck):
    titles = " | ".join(s["title"] for s in deck["slides"])
    for needle in ("What the ADC needs", "What the FPGA needs", "Power tree", "Power-up, step by step",
                   "Power-down at 12 V removal, step by step", "Power-up orders", "Power-down orders", "F1c:", "F3a:", "F4e:",
                   "where the supervisor can go", "Pins and clamp currents before and after", "CLK at 20, 30 and 40 MSPS",
                   "Clock jitter", "Where the clock path starts to matter", "Declined", "Remaining assumptions",
                   "Bring-up measurements"):
        assert needle in titles, needle
    # a follow-up slide for each chosen fix with something open
    follow = [s["title"] for s in deck["slides"] if s["layout"] == "followup"]
    assert any(t.startswith("F1c") for t in follow) and any(t.startswith("F3a") for t in follow) \
        and any(t.startswith("F4e") for t in follow)


def test_deck_template_placeholders_are_facts_of_the_report(deck_template):
    """Every {{key}} of the deck template and of writeup.md is a fact the last figures.py run wrote (build/facts.json,
    untracked: skipped on a checkout that has not built the report yet)."""
    facts_file = HERE / "build" / "facts.json"
    if not facts_file.is_file():
        pytest.skip("build/facts.json not built")
    facts = json.loads(facts_file.read_text())
    pat = re.compile(r"\{\{(?:fact:)?([A-Za-z0-9_\-]+)\}\}")
    keys = set(pat.findall(yaml.safe_dump(deck_template))) | set(pat.findall((HERE / "writeup.md").read_text()))
    assert len(keys) > 50
    missing = sorted(k for k in keys if k not in facts and k not in ("targets",))
    assert not missing, missing


def test_deck_numbers_come_from_the_facts_not_the_text(deck_template):
    """The result numbers of the deck are placeholders: no bare '-0.013' style number is typed where a fact exists."""
    text = yaml.safe_dump(deck_template)
    for typed in ("2.922", "10.94", "27.1 uA", "18.6 mA", "4.97 nA", "0.204"):
        assert typed not in text, typed


def test_every_case_is_shown_pin_by_pin_and_diode_by_diode(deck):
    """Acceptance 2 of rx1-05: each pin's peak voltage and clamp current, and each diode's current, in every case."""
    titles = [s["title"] for s in deck["slides"]]
    for needle in ("Power-up, every case", "Removal, every case", "Every case: BAT54C currents", "Sets pin by pin"):
        assert any(needle in t for t in titles), needle
    build = HERE / "build"
    if not (build / "cases_down_chosen.csv").is_file():
        pytest.skip("build/ not built")
    import csv as _csv
    for name in ("cases_up_chosen.csv", "cases_down_chosen.csv"):
        rows = list(_csv.reader((build / name).open()))
        assert len(rows) == 33                                   # header and the 32 main cases
        assert all(p in " ".join(rows[0]) for p in ("VIN+", "VIN-", "CLK", "PDWN"))
    rows = list(_csv.reader((build / "cases_diodes_chosen.csv").open()))
    assert len(rows) == 33 and all(k in " ".join(rows[0]) for k in ("D8A", "D8B", "D9A", "D9B"))


def test_a6_case_is_in_the_fpga_needs_and_the_order_table(deck):
    text = json.dumps(deck["slides"])
    assert "A6" in text and "before 1V0" in text


def test_top_side_search_keeps_the_pads_off_the_board_edge():
    """The first search ignored the board outline (a spot 0.01 mm from the edge). chosen_space.py now keeps every
    pad EDGE_CL mm inside it; no reported spot is nearer."""
    import csv as _csv
    place = list(_csv.DictReader((HERE / "place_chosen.csv").open()))
    assert any(r["part"] == "SUP1_top" and r["found"] == "False" for r in place)   # none at 1.0 mm
    src = (HERE / "chosen_space.py").read_text()
    assert "EDGE_CL" in src and "edge_clear" in src


def test_writeup_follows_the_deck_sections():
    w = (HERE / "writeup.md").read_text()
    for head in ("# 3. What the ADC and the FPGA need", "# 4. Power tree and rail order", "# 6. F1c", "# 7. F3a", "# 8. F4e",
                 "# 9. Pins and clamp currents, before and after", "# 10. Clock analysis: jitter", "# 12. Declined or replaced fixes",
                 "# 13. The waveforms lay-03 should match at bring-up"):
        assert head in w, head
    for table in ("md_order_on", "md_order_off", "md_pins_after", "md_cases_up", "md_cases_down", "md_cases_diodes",
                  "md_sets", "md_sets_pins", "md_clk_ss", "md_jitter", "md_matter",
                  "md_declined", "md_assumptions", "md_lay03", "md_placement", "md_records"):
        assert "{{fact:" + table + "}}" in w, table


# ---- step 11: F1d (U51, TPS3808G18 on 1V8) -- records, parameters, the order on the step 10 result ---------------
CS = _load("chosen_sim")


@pytest.fixture(scope="module")
def f1d():
    return json.loads((HERE / "sim" / "chosen_f1d.json").read_text())


F1D_ORDER_ON = ("on-3V0-3V3A", "on-3V0-1V8", "on-3V0-3V3D", "on-VCCINT-VCCAUX", "on-VCCINT-VCCO", "on-VCCAUX-VCCO")


def test_f1d_row_is_the_tps3808g18_with_its_nets(changes):
    r = by_refs(changes, "U51")
    assert r["status"] == "decided" and r["kind"] == "new" and r["id"] == "rx1-103"
    t = r["to"]
    assert "TPS3808G18DBVR" in t and "C129330" in t and "SOT-23-6" in t
    for net in ("pin 5 SENSE on /1V8", "threshold 1.67 V", "pin 1 RESET", "U25 EN node", "Net-(U23-PG)",
                "R104 10k to /3V8", "pin 6 VDD on /3V8", "pin 2 GND", "pin 3 MR and pin 4 CT not connected"):
        assert net in t, net
    assert "ti-tps3808-datasheet" in r["evidence"] and "G18 VIT 1.67 V" in r["evidence"]
    assert "pending" not in r["check"] and "chosen_f1d.json" in r["check"]          # step 9 and 10 results are in the record
    # the F1c row has the same sources and its top-edge result
    u50 = by_refs(changes, "U50")
    assert "pending" not in u50["check"] and "moved up 1 mm" in u50["check"]


def test_f1d_row_sits_on_the_same_nets_as_the_pg_node(changes):
    """The RESET node is the net the LD39200 U23 PG and the U25 EN share (pull-up R104 to 3V8), not the U23 EN node."""
    u50, u51 = by_refs(changes, "U50"), by_refs(changes, "U51")
    assert "U23 EN node" in u50["to"] and "U25 EN node" in u51["to"]
    assert "pin 5 SENSE on /1V0" in u50["to"] and "pin 5 SENSE on /1V8" in u51["to"]


def test_tps3808g18_parameters_match_the_sheet():
    """ti-tps3808-datasheet p.3 Table 4-1: G18 VIT 1.67 V; p.6: accuracy +/-1.5 %, VPOR 0.8 V; p.7: CT open 12 / 20 / 28 ms."""
    assert CS.G18_VIT == 1.67
    assert CS.TPS18["typ"] == {"vit": 1.67, "hys": 0.01, "td_ms": 20.0}
    assert CS.TPS18["early"]["vit"] == pytest.approx(1.67 * 0.985) and CS.TPS18["late"]["vit"] == pytest.approx(1.67 * 1.015)
    assert (CS.TPS18["early"]["hys"], CS.TPS18["late"]["hys"]) == (SIM.TPS_HYS[0], SIM.TPS_HYS[2]) == (0.0, 0.025)
    assert (CS.TPS18["early"]["td_ms"], CS.TPS18["late"]["td_ms"]) == (12.0, 28.0)
    assert SIM.TPS_VPOR == 0.8 and CS.G18_VIT / 0.84 == pytest.approx(1.67 / 0.84)


def test_f1d_json_carries_the_g18_ends_and_the_supervisor_wiring(f1d):
    g = f1d["tps3808_g18"]
    assert g["typ"] == {"vit": 1.67, "hys": 0.01, "td_ms": 20.0}
    assert g["early"]["td_ms"] == 12.0 and g["late"]["td_ms"] == 28.0
    assert g["early"]["vit"] < 1.67 < g["late"]["vit"] and g["late"]["hys"] == 0.025
    assert f1d["tps3808_g09"]["typ"]["vit"] == 0.84 and f1d["tps3808_fixed"]["vpor_v"] == 0.8
    assert (f1d["f3a"]["r15"], f1d["f3a"]["rsh"]) == (68.0, 680.0)
    assert len(f1d["sets"]["main"]) == 32 and len(f1d["sets"]["vpgmin"]) == 18
    assert sum(len(v) for k, v in f1d["sets"].items() if k.startswith("ends_")) == 64
    for c in f1d["cases"].values():
        assert c["params"]["tps2"]["vit"] == 1.67 and c["params"]["tps"]["vit"] == 0.84 and c["params"]["r15"] == 68.0


def test_u25_en_is_released_td_after_1v8_passes_vit(f1d):
    """RESET of U51 is held until td after SENSE passes VIT + VHYS: U25 EN follows at the CT-open delay of the end modelled."""
    for sname, s_ in f1d["sets"].items():
        if sname == "vpgmin":
            continue
        td = {"main": 20.0}.get(sname)
        for tag, s in s_.items():
            want = td if td else {"early": 12.0, "late": 28.0}[sname.split("_u51")[1]]
            assert s["t_u25_en_ms"] - s["t_1v8_vit_ms"] == pytest.approx(want, abs=0.5), (sname, tag)
            want50 = td if td else {"early": 12.0, "late": 28.0}[sname.split("_u51")[0].split("u50")[1]]
            assert s["t_u23_en_ms"] - s["t_1v0_vit_ms"] == pytest.approx(want50, abs=0.5), (sname, tag)


def test_f1d_holds_the_fpga_power_up_order_in_every_case(f1d):
    """Main, supervisor-end and A6 runs: 1V0 before 1V8 before 3V3D (90 % points), U25 starts after 1V8 passed U51's VIT,
    3V3D starts after 1V0 passed 0.84 V and after 1V8 started, and VCCO - VCCAUX stays under 2.625 V."""
    n = 0
    for sname, s_ in f1d["sets"].items():
        for tag, s in s_.items():
            n += 1
            assert s["t_up90_ms"]["1V0"] < s["t_up90_ms"]["1V8"] < s["t_up90_ms"]["3V3D"], (sname, tag)
            assert s["t_u25_en_ms"] > s["t_1v8_vit_ms"], (sname, tag)
            assert s["t_start_ms"]["3V3D"] > max(s["t_1v0_vit_ms"], s["t_start_ms"]["1V8"]), (sname, tag)
            assert s["vcco_minus_vccaux_max_v"] <= PC.VCCO_VCCAUX_MAX_V, (sname, tag)
    assert n == 114
    for g, o in f1d["order"].items():
        for rid in F1D_ORDER_ON:
            assert o["rows"][rid]["holds_all_corners"], (g, rid)
            assert o["rows"][rid]["worst_ms"] > 0.0, (g, rid)


def test_f1d_closes_a6_that_f1c_alone_left_open(chosen, f1d):
    """The step 4 A6 runs (F1c only) start 3V3D before 1V0 passes 0.84 V; the same runs with F1d start it after 1V8."""
    for tag, s4 in chosen["sets"]["vpgmin"].items():
        s1 = f1d["sets"]["vpgmin"][tag]
        if "_vpg2p0_" in tag or "_vpg2p8_" in tag:
            assert s4["t_start_ms"]["3V3D"] < s4["t_1v0_vit_ms"], tag            # the open case of step 4
            assert s4["vcco_minus_vccaux_max_v"] > 1.7, tag
        assert s1["t_start_ms"]["3V3D"] > s1["t_start_ms"]["1V8"] > s1["t_1v0_vit_ms"], tag
        assert s1["vcco_minus_vccaux_max_v"] == pytest.approx(1.498, abs=0.005), tag
    # DS181 p.8: 2.625 V is the limit; the A6 case of step 4 was within 0.03 V of it, with F1d it is 1.1 V away
    assert max(s["vcco_minus_vccaux_max_v"] for s in chosen["sets"]["vpgmin"].values()) > 2.6
    assert max(s["vcco_minus_vccaux_max_v"] for s in f1d["sets"]["vpgmin"].values()) < 1.6


def test_f1d_pass_check_holds_at_power_up_and_in_the_documented_removal_cases(f1d):
    """No pin over AVDD + 0.3 V and no AD9237 clamp current at power-up in any run; at removal only the weak BAT54C with
    a strong clamp (A1, A11) passes current, as in step 4."""
    for sname, s_ in f1d["sets"].items():
        for tag, s in s_.items():
            for pin in ("vinp", "vinn", "clk", "pdwn"):
                assert s["up"][pin]["i_adc_ma"] < I_LIMIT_MA, (sname, tag, pin)
                assert s["up"][pin]["over_v"] <= 0.0, (sname, tag, pin)
                assert s["up"][pin]["under_v"] >= 0.25 and s["down"][pin]["under_v"] >= 0.25, (sname, tag, pin)
            if not s["adc_clamp_ok"]:
                assert sname == "vpgmin" and "batweakclampstrong" in tag, (sname, tag)
    assert all(c["ok"] for c in f1d["checks"]) and len(f1d["checks"]) == 672
    assert max(s["up"][p]["i_adc_ma"] for s_ in f1d["sets"].values() for s in s_.values()
               for p in ("vinp", "vinn", "clk", "pdwn")) * 1e6 < 1.0              # nA: worst PDWN 0.78 nA


def test_f1d_power_up_pins_are_those_of_step_4(chosen, f1d):
    for tag, s in f1d["sets"]["main"].items():
        for pin in ("vinp", "vinn", "clk", "pdwn"):
            assert s["up"][pin]["peak_v"] == pytest.approx(chosen["sets"]["main"][tag]["up"][pin]["peak_v"], abs=0.005), (tag, pin)


def test_pass_check_on_the_saved_f1d_traces(f1d):
    """passcheck.py on the 400-point traces of the 32 main cases: FPGA order, start after 3V0, CLK and PDWN inside the limit,
    VCCO - VCCAUX inside 2.625 V."""
    names = {"1V0": "v1v0", "3V0": "v3v0", "3V3A": "v3v3a", "1V8": "v1v8", "3V3D": "v3v3d"}
    for tag, c in f1d["cases"].items():
        tr, p = c["traces"]["up"], c["params"]
        n = len(tr["v3v0"])
        t = np.linspace(0.0, (p["t_off"] - 1) * 1e-3, n)
        rails = {k: np.array(tr[v]) for k, v in names.items()}
        assert PC.order_check(t, rails, NOMINAL, ["1V0", "1V8", "3V3D"])["ok"], tag
        # the traces are 0.2 ms apart: the 3V0-first order is checked on the 90 % points (the start check of the run
        # itself is the 672 sanity checks, on the full waveforms)
        assert PC.order_check(t, rails, NOMINAL, ["3V0", "3V3A"])["ok"], tag
        assert PC.order_check(t, rails, NOMINAL, ["3V0", "1V8", "3V3D"])["ok"], tag
        assert PC.vcco_vccaux_check(t, rails["3V3D"], rails["1V8"])["ok"], tag
        for pin in ("clk", "pdwn"):
            assert PC.pin_check(t, np.array(tr[pin]), rails["3V0"])["ok"], (tag, pin)


# the top-edge search of step 9 and the pick-one options
def _edge_rows():
    return list(csv.DictReader(open(HERE / "place_edge.csv")))


def test_top_edge_search_gives_the_minimum_extension_for_each_supervisor():
    rows = _edge_rows()

    def first(ref, ext):
        r = [x for x in rows if x["part"] == ref and x["ext_mm"] == str(ext)]
        return r[0] if r else None
    # U50: only a far spot at the edge as it is, a near one from 1 mm
    far, near = first("U50", 0), first("U50", 1)
    assert far["found"] == "True" and float(far["dist_from_anchor_mm"]) > 20
    assert near["found"] == "True" and float(near["dist_from_anchor_mm"]) < 12
    # U51: only a far spot at 0 mm (the same place as U50's far spot: review fix, the first search stepped over it on a
    # 0.1 mm grid anchored at U25 pin 5), a near spot from 1 mm
    far51, near51 = first("U51", 0), first("U51", 1)
    assert far51["found"] == "True" and float(far51["dist_from_anchor_mm"]) > 25, far51
    assert near51["found"] == "True" and float(near51["dist_from_anchor_mm"]) < 25
    assert (far51["part_x"], far51["part_y"], far51["rot"]) == (far["part_x"], far["part_y"], far["rot"])
    assert float(far51["pad_edge_min_mm"]) >= 0.3
    # both supervisors are searched on the same board-fixed grid
    assert "SUP_GRID = 0.05" in (HERE / "chosen_space.py").read_text()
    # the near spot is the same place at 1, 2 and 3 mm, for both supervisors, and the pads stay 0.3 mm inside the outline
    for ref in ("U50", "U51"):
        spots = {(first(ref, e)["part_x"], first(ref, e)["part_y"], first(ref, e)["rot"]) for e in (1, 2, 3)}
        assert len(spots) == 1, ref
    for r in rows:
        if r["found"] == "True":
            assert float(r["pad_edge_min_mm"]) >= 0.3 or r["in_extension"] == "True", r
            assert r["all_pads_route"] == "True"
    # the best top spots of U50 and U51 at 1 mm are the same place (within 0.2 mm): they cannot both take it
    a, b = first("U50", 1), first("U51", 1)
    assert abs(float(a["part_x"]) - float(b["part_x"])) < 0.2 and abs(float(a["part_y"]) - float(b["part_y"])) < 0.2
    # U51 near spot routes: RESET, SENSE and VDD each reach their nets
    assert {r["role"] for r in rows if r["part"] == "U51" and r["ext_mm"] == "1"} == {"RESET", "GND", "SENSE", "VDD"}


def test_f1d_part_is_in_the_chosen_space_search():
    place = list(csv.DictReader(open(HERE / "place_chosen.csv")))
    assert any(r["part"] == "U51_bottom" and r["found"] == "True" for r in place)
    assert any(r["part"] == "U51_top" and r["found"] == "False" for r in place)       # none with pads 1.0 mm from the edge
    src = (HERE / "chosen_space.py").read_text()
    assert "SWEEP_EDGE = 0.3" in src and "pair_sweep" in src


def test_deck_has_the_f1d_section_and_the_pick_one_options(deck, deck_template):
    titles = [s["title"] for s in deck["slides"]]
    for needle in ("F1d: supervisor U51", "F1d: simulated power-up and the A6 sweep", "F1d against step 4", "A6 with F1d",
                   "F1d: where U51 can go", "Top-edge search", "Top edge up 1 mm", "Pick one per supervisor"):
        assert any(needle in t for t in titles), needle
    follow = [s["title"] for s in deck["slides"] if s["layout"] == "followup"]
    assert any(t.startswith("F1d") for t in follow)
    text = json.dumps(deck["slides"])
    assert "A6 is covered" in text and "before 1V0" in text            # A6 moves from open to covered; step 4 case kept as the before
    assert "TPS3808G18DBVR" in text and "C129330" in text
    # every table file of the deck is one figures.py writes
    names = {s["table"] for s in deck["slides"] if s.get("table")}
    assert {"f1d_vs_step4.csv", "vpgmin_f1d.csv", "place_edge_table.csv", "sup_pick.csv", "cases_f1d.csv"} <= names


def test_both_supervisors_fit_the_top_side_together_only_with_the_edge_moved():
    """place_edge_pair.csv, both orders at every extension. At 0 mm neither order fits both (U50 and U51 have only the one far
    spot, the same place); from 1 mm both fit in both orders, but the part placed second sits far: with U50 first U51 is more
    than 25 mm from U25 pin 5, with U51 first U50 is more than 15 mm from U23 pin 6 (25.2 mm at 1 and 2 mm, 17.7 mm at 3 mm)."""
    pair = list(csv.DictReader(open(HERE / "place_edge_pair.csv")))
    orders = ("U50 then U51", "U51 then U50")
    for ext in (0, 1, 2, 3):
        assert {r["order"] for r in pair if r["ext_mm"] == str(ext)} == set(orders), ext      # both orders at every extension
    for ext in (1, 2, 3):
        for order in orders:
            rows = sorted((r for r in pair if r["ext_mm"] == str(ext) and r["order"] == order), key=lambda r: int(r["position"]))
            assert len(rows) == 2 and all(r["found"] == "True" for r in rows), (ext, order)
            first, second = rows
            near = {"U50": 12, "U51": 22}          # the near spots of the one-at-a-time search: 10.3 and 21.0 mm
            assert float(first["dist_from_anchor_mm"]) < near[first["part"]], (ext, order)
            # the part placed second is further than its own near spot: U51 above 25 mm, U50 above 15 mm (17.7 mm at 3 mm)
            assert float(second["dist_from_anchor_mm"]) > {"U50": 15, "U51": 25}[second["part"]], (ext, order)
            assert math.hypot(float(first["part_x"]) - float(second["part_x"]), float(first["part_y"]) - float(second["part_y"])) >= 2.0, ext
    for order in orders:
        rows0 = [r for r in pair if r["ext_mm"] == "0" and r["order"] == order]
        assert not all(r["found"] == "True" for r in rows0) and rows0[0]["found"] == "True", order
        assert len(rows0) == 2 and rows0[1]["found"] == "False", order     # the far spot of the first part blocks the second


def test_writeup_has_the_f1d_section():
    w = (HERE / "writeup.md").read_text()
    assert "# 6b. F1d" in w
    for table in ("md_f1d_vs_step4", "md_vpgmin_f1d", "md_place_edge", "md_sup_pick", "md_cases_f1d"):
        assert "{{fact:" + table + "}}" in w, table
    assert "A6 is covered" in w and "Pick one per supervisor" in w
