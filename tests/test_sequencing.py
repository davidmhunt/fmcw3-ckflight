"""ana-02 step 1: the 2-RX sequencing model in analysis/32_sequencing against its own netlist and the LTC2292 sheet.

No simulator here. The netlist is the export of kicad/ (kicad-cli, through ./run); the model text is generated and
inspected; the hand calculations are written in the test, not read from the model's stored output. Later steps of
ana-02 add the start-up time constants, the supervisor times and the netlist / .asc agreement to this file.
"""
import importlib.util
import json
import math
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


def test_shared_models_are_the_same_code_in_both_folders():
    """The five shared 1-RX models were copied to 32_sequencing and stay in 15_rx1_powerup (the retired 1-RX record imports
    them): apart from the folder name in a line and the docstring added in 32, the code is the same, so a fix to one that
    is not made to the other fails here."""
    import difflib
    old = ROOT / "analysis" / "15_rx1_powerup"
    for f in ("powerup_sim", "chosen_sim", "sequence", "bat54c", "passcheck"):
        a = (old / (f + ".py")).read_text().replace("15_rx1_powerup", "32_sequencing").splitlines()
        b = (HERE / (f + ".py")).read_text().splitlines()
        ops = [o for o in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if o[0] != "equal"]
        assert all(tag == "insert" and i1 < 10 for tag, i1, _, _, _ in ops), (f, ops)      # only the docstring lines added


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


def test_snapshot_writes_the_board_value_under_a_what_if(B, nl, tmp_path, monkeypatch):
    """A `--set REF=VALUE` override (whatif.Overridden) is put back to the value it replaced in the snapshot."""
    fake = B.NLM.Netlist({k: dict(v) for k, v in nl.comps.items()}, nl.nets)
    board = fake.comps["C97"]["value"]
    fake.comps["C97"]["value"] = B.NLM.whatif.Overridden("100n", board)
    monkeypatch.setattr(B, "SNAPSHOT", tmp_path / "netlist.json")
    snap = json.loads(B.snapshot(fake).read_text())
    assert snap["comps"]["C97"]["value"] == board != "100n"
    assert snap["comps"] == nl.comps


def _tree_digest(d: Path) -> dict:
    import hashlib
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*")) if p.is_file()}


def test_a_what_if_case_leaves_the_committed_sim_folder_unchanged():
    """`run.py --case C --set C97=100n --show` (the override path, native): sim/ is byte for byte what it was, and the
    committed block prints the committed analytic row, not the what-if one."""
    import shutil
    import subprocess
    if not shutil.which("kicad-cli"):
        pytest.skip("needs kicad-cli (the native override path re-exports the netlist)")
    before = _tree_digest(HERE / "sim")
    r = subprocess.run([sys.executable, str(HERE / "run.py"), "--case", "u17s_u18s_ldos", "--set", "C97=100n", "--show"],
                       cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _tree_digest(HERE / "sim") == before
    what_if, committed = r.stdout.split("committed ", 1)
    row = lambda text: [ln for ln in text.splitlines() if ln.startswith("analytic")][0].split()
    assert row(what_if)[3] != row(committed)[3]          # the 1V8 90 % time moves with C97; the committed row does not
    pw = json.loads((HERE / "sim" / "powerup.json").read_text())["sets"]["main"]["u17s_u18s_ldos_if0_nosink_none"]
    assert abs(float(row(committed)[3]) - pw["t_up90_ms"]["1V8"]) < 1.0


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


def test_the_100_ma_of_note_3_is_typed_a_latch_up_test_and_judges_nothing():
    """ana-02 audit A8. Note 3 (p.5): "This product can handle input currents of greater than 100mA below GND or above VDD
    without latchup": a latch-up immunity figure, not a continuous clamp rating. Every limit carries its type; the 100 mA is
    typed a latch-up test; the check row of the analog clamp current is a decision for the user, never "Meets"; the voltage
    limit it sits beside is an absolute maximum."""
    Lm = _load("limits")
    assert Lm.LIMIT_TYPE["i_clamp_analog_a"] == "latch-up test"
    assert Lm.LIMIT_TYPE["abs_over_v"] == Lm.LIMIT_TYPE["abs_under_v"] == "absolute maximum"
    assert Lm.LIMIT_TYPE["fpga_pin_i_clamp_a"] == "recommended operating"      # DS181 Table 2 (IIN) is a recommended figure
    assert set(Lm.LTC2292) <= set(Lm.LIMIT_TYPE)
    assert all(len(r) == 6 and r[5] for r in Lm.table())
    assert "assumed" in Lm.ADC_DIODE_BASIS
    import csv
    f = HERE / "build" / "checks.csv"
    if not f.is_file():
        pytest.skip("build/checks.csv is written by the report build")
    rows = {r["Check"]: r for r in csv.DictReader(f.open())}
    r = rows["Analog pin clamp current"]
    assert r["Result"] == "Decision needed" and "latch-up" in r["Limit"], r
    lim = {r["Limit"]: r for r in csv.DictReader((HERE / "build" / "limits_used.csv").open())}
    assert lim["i_clamp_analog_a"]["Type"] == "latch-up test"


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
    vcm = {"a": U.caps_on_net(nl, "/ADC_VCMA"), "b": U.caps_on_net(nl, "/ADC_VCMB")}
    P = U.P
    p = U.params(if_amp=0.1, **kw)
    t, pins, bat = U.netlist(p, U.load_table(nl), P.fit_ld39200(), U.S.load_inputs(), U.avdd_ma(), v, vcm)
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


def test_if_envelope_is_the_peak_current_into_each_inverting_input(U, nl):
    """The 200 kHz IF is replaced by its peak envelope (powerup.py docstring): each LT6232 section takes half the differential
    peak over R26 (1 kohm) + the mixer source (49.9 // 120 ohm = 35.24 ohm), scaled by 5VF; one section of a chain takes it
    in, the other out. At 0.1 V peak: 0.05 / 1035.24 = 48.3 uA. No 200 kHz source remains."""
    t, _, _ = _text(U, nl)
    lines = {ln.split()[0]: ln for ln in t.splitlines() if ln and ln[0] not in "*.+ "}
    i = 0.5 * 0.1 / (1000.0 + 1 / (1 / 49.9 + 1 / 120.0))
    assert i * 1e6 == pytest.approx(48.30, abs=0.01)
    assert lines["BenvA"].split()[1:3] == ["0", "invA"] and lines["BenvB"].split()[1:3] == ["invB", "0"]
    assert float(lines["BenvA"].split("I=")[1].split("*")[0]) == pytest.approx(i, rel=1e-4)
    assert "sin(" not in t and lines["Bctl"].endswith("V=0")


def test_committed_netlist_parts_and_nets_are_the_kicad_export(B, nl):
    """sim/powerup_asbuilt.cir against the kicad-cli export of kicad/fmcw3.kicad_sch: every two-pin board part of the netlist
    (refdes as in KiCad) has the board's value and sits between the nets KiCad gives it (the model's node names mapped to
    the export's net names here)."""
    node = {"0": "GND", "v1v8": "/1V8", "v5v": "/5V", "v3v3a": "/3V3A", "v3v8": "/3V8", "v3v0": "/fpga/adc/3V0",
            "adj22": "Net-(U22-ADJ)", "adj23": "Net-(U23-ADJ)", "adj24": "Net-(U24-ADJ)", "en23": "Net-(U23-EN)",
            "pg23": "Net-(U23-PG)", "mode": "Net-(U8-MODE)", "clk": "/ADC_CLK", "mux": "Net-(U8-MUX)",
            "u6o": "Net-(U6-CLK2)", "pinpa": "Net-(U8-AINA+)", "pinna": "Net-(U8-AINA-)", "pinpb": "Net-(U8-AINB+)",
            "pinnb": "Net-(U8-AINB-)", "adcA+": "/ADC2+", "adcA-": "/ADC2-", "adcB+": "/ADC1+", "adcB-": "/ADC1-"}
    checked = []
    for ln in (HERE / "sim" / "powerup_asbuilt.cir").read_text().splitlines():
        f = ln.split()
        if len(f) < 4 or f[0] not in nl.comps or f[0][0] not in "RC" or f[1] not in node or f[2] not in node:
            continue
        ref = f[0]
        assert {node[f[1]], node[f[2]]} == set(nl.byref[ref].values()), (ref, f[1:3], nl.byref[ref])
        want = B.NLM.ohms(nl.comps[ref]["value"]) if ref[0] == "R" else B.NLM.farads(nl.comps[ref]["value"])
        assert float(f[3]) == pytest.approx(want, rel=1e-4), (ref, f[3], nl.comps[ref]["value"])
        checked.append(ref)
    assert {"R43", "R44", "R45", "R46", "R47", "R48", "C96", "C97", "C99", "R308", "R104", "R91", "R92", "R15", "R21",
            "R97", "R98", "R99", "R100", "C163", "C165", "C166", "C168"} <= set(checked)


def test_the_1rx_models_are_kept_only_as_a_source(U):
    """The moved 1-RX files say so; the 2-RX runner imports only the shared models from powerup_sim."""
    head = (HERE / "powerup_sim.py").read_text()[:1200]
    assert "shelved" in head and "step 6" in head
    src = (HERE / "powerup.py").read_text()
    assert "AD9238" not in src.split('"""', 2)[2] and "RT9013" not in src.split('"""', 2)[2]


# ---- step 2: the start-up as built ---------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def S(B):
    sys.modules["powerup_board"] = B
    return _load("startup")


@pytest.fixture(scope="module")
def inp(S):
    return S.load_inputs()


@pytest.fixture(scope="module")
def sim():
    return json.loads((HERE / "sim" / "startup.json").read_text())


def _fig24():
    import csv
    rows = list(csv.DictReader(open(HERE / "ld39200_fig24.csv")))
    return [float(r["t_ms"]) for r in rows], [float(r["vout_v"]) for r in rows]


def test_the_startup_inputs_are_the_current_export(S, nl, inp):
    """sim/startup_inputs.json (which the sim image reads) is what a fresh read of the export gives."""
    assert json.loads(json.dumps(S.inputs(nl), default=float)) == inp


# the board values, written here from the schematic (the model reads them from the export; verify() ties the two)
BYPASS = {"U22": ("R43", 18e3, "R44", 2e3, "C96", 5.0), "U23": ("R45", 49.9e3, "R46", 18.7e3, "C97", 1.8),
          "U24": ("R47", 18.7e3, "R48", 3.3e3, "C99", 3.3)}


def test_bypass_time_constants_by_hand(inp, nl):
    """tau = R1 x CBYP, with the divider and the capacitor read from the netlist and multiplied here: U22 18 kohm x
    470 nF = 8.46 ms, U23 49.9 kohm x 470 nF = 23.45 ms, U24 18.7 kohm x 470 nF = 8.79 ms."""
    for reg, (r1, r1v, r2, r2v, cb, vnom) in BYPASS.items():
        assert nl.comps[r1]["value"] and abs(inp["ldo_adj"][reg]["top"]["ohm"] - r1v) < 1e-6
        assert abs(inp["ldo_adj"][reg]["bot"]["ohm"] - r2v) < 1e-6
        assert nl.comps[cb]["value"] == "470n"
        tau = r1v * 470e-9
        assert inp["ldo_adj"][reg]["tau_s"]["typ"] == pytest.approx(tau, rel=1e-9)
    assert BYPASS["U22"][1] * 470e-9 * 1e3 == pytest.approx(8.46, abs=0.005)
    assert BYPASS["U23"][1] * 470e-9 * 1e3 == pytest.approx(23.453, abs=0.001)
    assert BYPASS["U24"][1] * 470e-9 * 1e3 == pytest.approx(8.789, abs=0.001)


def test_rise_times_by_hand(inp):
    """Enable to 90 % of the output: t = tau ln((Vf - VREF) / (Vf - 0.9 Vnom)), Vf = VREF (1 + R1 / R2), VREF 0.5 V.
    U22: Vf 5.0 V, ln 9 = 2.197; U23: Vf 1.834 V; U24: Vf 3.333 V."""
    for reg, (r1, r1v, r2, r2v, cb, vnom) in BYPASS.items():
        vf = 0.5 * (1 + r1v / r2v)
        t = r1v * 470e-9 * math.log((vf - 0.5) / (vf - 0.9 * vnom))
        assert inp["ldo_adj"][reg]["t90_s"]["typ"] == pytest.approx(t, rel=1e-9)
    assert 0.5 * (1 + 18e3 / 2e3) == 5.0 and math.log(9.0) == pytest.approx(2.1972, abs=1e-4)
    assert 18e3 * 470e-9 * math.log(9.0) * 1e3 == pytest.approx(18.59, abs=0.01)


def test_figure_24_time_scale(sim):
    """Figure 24 of the sheet (CBYP 470 nF, VOUT 3.3 V; the sheet's own test divider R2 10 kohm, R1 56 kohm, p.6): hand
    tau = 26.3 ms, t90 = 56.3 ms; the figure read from the PDF gives 56.7 ms; the model (LTspice, no fitting to the
    figure) 56.65 ms."""
    t, v = _fig24()
    i = next(k for k, x in enumerate(v) if x >= 0.9 * 3.3)
    t90_fig = t[i - 1] + (t[i] - t[i - 1]) * (0.9 * 3.3 - v[i - 1]) / (v[i] - v[i - 1])
    tau = 56e3 * 470e-9
    t90_hand = tau * math.log((3.3 - 0.5) / (3.3 - 0.9 * 3.3))
    assert tau * 1e3 == pytest.approx(26.32, abs=0.01) and t90_hand * 1e3 == pytest.approx(56.28, abs=0.02)
    assert abs(t90_fig - t90_hand * 1e3) < 1.5                                  # figure against the hand solution
    assert abs(sim["fig24"]["t90_ms"] - t90_fig) < 1.5                            # the model against the figure
    assert sim["fig24"]["rms_vs_figure_v"] < 0.05
    # Figure 23 (no CBYP): 0.18 ms, the time scale the earlier 0.1 / 0.3 ms corners were scaled from
    assert sim["fig23"]["t90_ms"] == pytest.approx(0.18, abs=0.02)


def test_simulated_startup_of_each_adjustable_ldo_against_the_hand_time(inp, sim):
    """The stored LTspice runs of U22, U23, U24 at the fast, typical and slow corners against t90 worked out here from the
    corner's own R1, R2, VADJ, IADJ and CBYP. The simulation also carries the reference ramp of Figure 23 (about 0.2 ms),
    so it is later by that much (td + tau = 0.1 ms) and by the model's load regulation, a static error of the final value of
    a few mV; near the slow corner the final value sits only 0.11 V above the 90 % level, so 1 mV there moves t90 by
    tau / (Vf - 0.9 VNOM) = 0.25 ms. The model's static error of the final value is known: its EN switch (1 ohm against
    1 kohm) scales the reference by 0.999 (0.1 % of the output), and the error amplifier (gm 1000 A/V) needs ILOAD / gm at
    ADJ, times 1 + R1 / R2 at the output. The run may be later than the hand time by the reference's 0.1 ms plus 0.05 ms plus
    that error (and 1 mV more) mapped through the sensitivity (U23 typical: 0.50 ms in all, the 0.5 ms the test held
    before). The fast corner has a bypass capacitor too (its bounded minimum)."""
    load = {"U22": 0.220, "U23": 0.097, "U24": 0.036}          # startup.LOAD_A, the bench loads (ana-01)
    for reg, (r1, r1v, r2, r2v, cb, vnom) in BYPASS.items():
        for corner in ("fast", "typ", "slow"):
            c = inp["ldo_adj"][reg]["corners"][corner]
            vf = c["vref"] * (1 + c["r1"] / c["r2"]) + c["iadj"] * c["r1"]
            tau = c["r1"] * c["c"] * 1e3
            hand = tau * math.log((vf - c["vref"]) / (vf - 0.9 * vnom))
            s = sim["board"][reg][corner]["t90_ms"]
            dv = 1e-3 * vf + load[reg] / 1000.0 * (1 + c["r1"] / c["r2"]) + 1e-3
            allowed = 0.1 + 0.05 + dv * tau / (vf - 0.9 * vnom)
            assert 0.0 <= s - hand < allowed, (reg, corner, s, hand, allowed)
            assert c["c"] > 0.0


def _bias_loss(v, rated):
    """The bounded DC-bias loss written again: twice the CL21A106 curve's loss at the same fraction of the rating, at most 80 %."""
    import csv
    import numpy as np
    rows = [(float(r["dc_volts"]), float(r["delta_c_percent"])) for r in
            csv.DictReader(open(ROOT / "analysis" / "31_power" / "dcbias_cl21a106.csv"))]
    xs, ys = zip(*rows)
    return min(0.80, 2.0 * -float(np.interp(v / rated * 25.0, xs, ys)) / 100.0)


def test_bypass_capacitor_corners(inp):
    """470 nF 10 V, +-10 % (K), X5R +-15 %. The physical maximum is the nominal plus tolerance, 470 x 1.10 = 517 nF (a
    class II capacitor does not rise above its nominal with temperature or bias: no +15 %). With no DC-bias curve on file the
    minimum is never zero: 470 x 0.90 x 0.85 x (1 - loss), the loss bounded at twice the 25 V curve's at the same fraction of
    the rating (the bias across CBYP is VOUT - 0.5 V: 4.5, 1.3 and 2.8 V)."""
    for reg, (r1, r1v, r2, r2v, cb, vnom) in BYPASS.items():
        c = inp["ldo_adj"][reg]["cbyp"]
        assert c["has_curve"] is False and c["rated_v"] == 10.0
        assert c["typ_f"] == pytest.approx(470e-9)
        assert c["max_f"] == pytest.approx(470e-9 * 1.10, rel=1e-12)
        loss = _bias_loss(vnom - 0.5, 10.0)
        assert c["min_f"] == pytest.approx(470e-9 * 0.90 * 0.85 * (1 - loss), rel=1e-9)
        assert c["min_f"] > 0.0
    assert inp["ldo_adj"]["U23"]["cbyp"]["max_f"] * 1e9 == pytest.approx(517.0)


def test_worst_corner_is_searched_over_every_sign(inp):
    """The audit rule: the worst corner is found, not assumed. Every sign of R1 and R2 tolerance (1 %) and TCR (100 ppm/C,
    either sign), VADJ (+-2 %), IADJ (+-100 nA), C97 at its minimum or maximum and the board cold or hot (each resistor at its
    own local temperature, clamped at 155 C, the worst-case board) is enumerated here, independently of startup.adj_corners
    and of its constants; the slowest t90 and the lowest final 1V8 match the model's corners. The corner the old analysis
    assumed (R1 high, C high, nothing else) is not the slowest."""
    import itertools
    rec = inp["ldo_adj"]["U23"]
    r1n, r2n = 49.9e3, 18.7e3
    t1 = inp["part_temps"]["R45"]["local_worst"]
    t2 = inp["part_temps"]["R46"]["local_worst"]
    cs = (rec["cbyp"]["min_f"], rec["cbyp"]["max_f"])
    best_t, best_v = 0.0, 9.0
    for s1, k1, s2, k2, sv, si in itertools.product((-1, 1), repeat=6):
        for c in cs:
            for b in (0, 1):
                r1 = r1n * (1 + 0.01 * s1) * (1 + k1 * 100e-6 * (t1[b] - 25.0))
                r2 = r2n * (1 + 0.01 * s2) * (1 + k2 * 100e-6 * (t2[b] - 25.0))
                vref = 0.5 * (1 + 0.02 * sv)
                vf = vref * (1 + r1 / r2) + si * 100e-9 * r1
                if vf > 1.62:
                    best_t = max(best_t, r1 * c * math.log((vf - vref) / (vf - 1.62)))
                best_v = min(best_v, vf)
    assert rec["corners"]["slow"]["t90_s"] == pytest.approx(best_t, rel=1e-9)
    assert rec["corners"]["vf_min"]["vf"] == pytest.approx(best_v, rel=1e-9)
    assert t1[1] <= 155.0 and t2[1] <= 155.0
    r1o = r1n * 1.01 * (1 + 100e-6 * (max(t1) - 25.0))
    vfo = 0.5 * (1 + r1o / r2n)
    old = r1o * cs[1] * math.log((vfo - 0.5) / (vfo - 1.62))
    assert old < best_t - 2e-3                                   # the old corner misses the slowest by more than 2 ms


def test_u51_release_margin_by_hand(inp):
    """U51 (TPS3808G18) releases 3V3D when 1V8 passes VIT + VHYS: at most 1.67 x 1.015 x 1.025 = 1.7375 V (p.3, p.6). The
    lowest final 1V8 of the sign search, at the ambient range (R45 and R46 at 0 or 70 C), is worked here: VADJ - 2 %, IADJ
    100 nA lowering it, R45 -1 % and R46 +1 % with 100 ppm/C of opposite sign at the worse end of 0 to 70 C."""
    rel = 1.67 * 1.015 * 1.025
    assert rel == pytest.approx(1.7375, abs=1e-4)
    best = min(0.49 * (1 + 49.9e3 * 0.99 * (1 + s * 100e-6 * (tc - 25)) / (18.7e3 * 1.01 * (1 - s * 100e-6 * (tc - 25))))
               - 100e-9 * 49.9e3 * 0.99 * (1 + s * 100e-6 * (tc - 25)) for s in (-1, 1) for tc in (0.0, 70.0))
    by = inp["ldo_adj"]["U23"]["by_case"]
    assert by["ambient"]["vf_min"]["vf"] == pytest.approx(best, abs=2e-3)


def test_rail_capacitance_with_the_dc_bias_curve(inp, nl):
    """3V8: eight CL21A106KAYNNNE 10 uF; typical = 80 uF x (1 + bias(3.809 V)) with the bias read from the vendor curve
    by interpolating the CSV here; minimum = that x 0.90 x 0.85 (K tolerance, X5R class)."""
    import csv
    rows = [(float(r["dc_volts"]), float(r["delta_c_percent"])) for r in
            csv.DictReader(open(ROOT / "analysis" / "31_power" / "dcbias_cl21a106.csv"))]
    xs, ys = zip(*rows)
    bias = float(__import__("numpy").interp(3.809, xs, ys)) / 100.0
    r = inp["rails"]["3V8"]
    assert r["curve_refs"] == r["refs"] and len(r["refs"]) == 8
    assert r["uF"]["typ"] == pytest.approx(80.0 * (1 + bias), rel=1e-9)
    assert r["uF"]["min"] == pytest.approx(80.0 * (1 + bias) * 0.90 * 0.85, rel=1e-9)
    assert r["uF"]["max"] == pytest.approx(80.0 * 1.10, rel=1e-9)            # physical maximum: nominal + tolerance
    assert bias < -0.3                                   # a 10 uF 0805 X5R part at 3.8 V keeps well under 70 % of its value
    # a rail whose capacitors have no curve takes the bounded loss, never zero: 3V0 is 4 x 100 nF X7R 16 V (CL05B104KO5)
    # and 2 x 1 uF X5R 50 V (CL10A105KB8), at 3.0 V
    caps = inp["rails"]["3V0"]["caps"]
    want = sum(c["nominal_f"] * 0.90 * 0.85 * (1 - _bias_loss(3.0, c["rated_v"])) for c in caps) * 1e6
    assert {c["mpn"] for c in caps} == {"CL05B104KO5NNNC", "CL10A105KB8NNNC"}
    assert inp["rails"]["3V0"]["uF"]["min"] == pytest.approx(want, rel=1e-9) and want > 1.0
    assert inp["rails"]["3V0"]["uF"]["typ"] == pytest.approx(2.4)


def test_tps7a49_soft_start_by_hand(inp, nl, sim):
    """tSS = 1.4 ms per nF (ti-tps7a49-datasheet p.12, equation 1): C95 10 nF -> 14 ms, where the ramp ends; the model's
    reference is exponential with tau in proportion to C95, fitted to Figure 20 (p10) at 10 nF (startup.fit_fig20; the fit
    itself is recomputed by hand in tests/test_sequencing_survey.py). Vout = 1.185 (1 + 150k / 20k) = 10.07 V; R306 x C309 =
    1.5 ms. The simulated 10 to 90 % ramp is that of the reference through the divider with C309 across R306 (C95 and C309 at
    the same end of their range in each corner): Vout / Vend = ((1 - e^(-t/tau1)) + k (1 - (tau1 e^(-t/tau1) - tau2
    e^(-t/tau2)) / (tau1 - tau2))) / (1 + k), k = R306 / R307, tau2 = R306 x C309; tau ln 9 without C309."""
    t = inp["tps"]
    assert nl.comps["C95"]["value"] == "10n" and nl.comps["R306"]["value"] == "150k" and nl.comps["C309"]["value"] == "10n"
    assert t["tss_s"]["typ"] == pytest.approx(1.4e-3 * 10.0, rel=1e-9)
    assert t["vout_typ_v"] == pytest.approx(1.185 * (1 + 150.0 / 20.0), rel=1e-9)
    assert t["tau_cff_s"] == pytest.approx(150e3 * 10e-9, rel=1e-9)
    k = t["fig20"]["tau_ms"] / 10.0
    kd = 150e3 / 20e3

    def hand_ramp(tau1, tau2):
        def v(x):
            lp = 1 - (tau1 * math.exp(-x / tau1) - tau2 * math.exp(-x / tau2)) / (tau1 - tau2)
            return ((1 - math.exp(-x / tau1)) + kd * lp) / (1 + kd)

        def cross(f):
            lo, hi = 0.0, 50 * tau1
            for _ in range(80):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if v(mid) < f else (lo, mid)
            return lo
        return cross(0.9) - cross(0.1)
    for corner, c, cf in (("fast", t["css"]["min_f"], t["cff"]["min_f"]), ("typ", t["css"]["typ_f"], t["cff"]["typ_f"]),
                          ("slow", t["css"]["max_f"], t["cff"]["max_f"])):
        assert t["tau_s"][corner] == pytest.approx(k * c * 1e9 * 1e-3, rel=1e-9)
        hand = hand_ramp(t["tau_s"][corner] * 1e3, 150e3 * cf * 1e3)
        assert sim["tps"][corner]["ramp_10_90_ms"] == pytest.approx(hand, rel=0.02)
        assert sim["tps"][corner]["ramp_10_90_ms"] > math.log(9.0) * t["tau_s"][corner] * 1e3   # C309 lags the reference
    assert t["css"]["max_f"] == pytest.approx(10e-9 * 1.10, rel=1e-9)        # C95 at its physical maximum


def test_netlist_carries_the_bypass_networks_and_every_regulator(U, nl):
    t, _, _ = _text(U, nl)
    lines = {ln.split()[0]: ln.split() for ln in t.splitlines() if ln and ln[0] not in "*.+ "}
    for reg, (r1, r1v, r2, r2v, cb, vnom) in BYPASS.items():
        out = {"U22": "v5v", "U23": "v1v8", "U24": "v3v3a"}[reg]
        adj = "adj" + reg[1:]
        assert lines[r1][1:3] == [out, adj] and float(lines[r1][3]) == pytest.approx(r1v)
        assert lines[r2][1:3] == [adj, "0"] and float(lines[r2][3]) == pytest.approx(r2v)
        assert lines[cb][1:3] == [out, adj] and float(lines[cb][3]) == pytest.approx(470e-9)
        assert "LD39ADJ" in lines["X" + reg]
        assert lines["Dadj" + reg][1:4] == ["0", adj, "DADJ"]               # the ADJ pin's ESD diode (assumed)
    assert "LD39" in lines["XU25"] and "adj25" not in t                      # the fixed part has no ADJ, no bypass
    assert "TPS7A49" in lines["XU21"] and "XU20" in lines and "XU39" in lines
    assert lines["XU21"][1:4] == ["v12", "v10", "fb21"]                       # U21's FB, with the board's divider and C309
    assert lines["R306"][1:3] == ["v10", "fb21"] and lines["R307"][1:3] == ["fb21", "0"]
    assert lines["C309"][1:3] == ["v10", "fb21"] and float(lines["C309"][3]) == pytest.approx(10e-9)
    # every corner has the bypass capacitors: the fast corner at the bounded minimum, the slow at the physical maximum
    tf, _, _ = _text(U, nl, corner="fast")
    c97f = next(ln.split() for ln in tf.splitlines() if ln.startswith("C97 "))
    assert 0.0 < float(c97f[3]) < 470e-9 * 0.90 * 0.85
    ts, _, _ = _text(U, nl, corner="slow")
    c97 = next(ln.split() for ln in ts.splitlines() if ln.startswith("C97 "))
    assert float(c97[3]) == pytest.approx(470e-9 * 1.10, rel=1e-5)


# ---- step 3: the limits, written before any result ------------------------------------------------------------------
@pytest.fixture(scope="module")
def Lm():
    return _load("limits")


def test_limits_are_the_datasheet_figures(Lm):
    """DS181 Table 7 (p.9) and the power-on text (p.8), written here again: ramp 0.2 to 50 ms for VCCINT, VCCBRAM,
    VCCAUX, VCCO; VCCO - VCCAUX 2.625 V for at most 800 / 500 / 300 ms at Tj 85 / 100 / 125 C."""
    assert Lm.RAMP_MS == {k: (0.2, 50.0) for k in ("VCCINT", "VCCBRAM", "VCCAUX", "VCCO")}
    assert Lm.RAMP_SOURCE == ("amd-ds181-artix7-datasheet", 9) and Lm.ORDER_SOURCE == ("amd-ds181-artix7-datasheet", 8)
    assert Lm.VCCO_MINUS_VCCAUX_V == 2.625
    assert dict(Lm.TVCCO2VCCAUX_MS) == {85.0: 800.0, 100.0: 500.0, 125.0: 300.0}
    assert Lm.POWER_ON_ORDER == ("1V0", "1V8", "3V3D") and Lm.POWER_OFF_ORDER == ("3V3D", "1V8", "1V0")
    assert (Lm.VCCO_ABS_MAX_V, Lm.VCCAUX_ABS_MAX_V, Lm.VCCO_REC_MAX_V, Lm.VCCAUX_REC_MAX_V) == (3.6, 2.0, 3.465, 1.89)
    assert Lm.FPGA_PIN_I_CLAMP_A == 0.010


def test_fpga_supplies_sit_on_the_rails_of_the_netlist(Lm, B, nl):
    """U30's VCCINT (1V0), VCCAUX (1V8) and every VCCO ball (3V3D) are the rails the order is written for."""
    on = {}
    for pin, net in nl.byref["U30"].items():
        on.setdefault(net, []).append(pin)
    assert len(on["/1V0"]) == 9 and len(on["/1V8"]) == 5 and len(on["/3V3D"]) == 23
    assert {B.RAILS[r] for r in Lm.POWER_ON_ORDER} == {"/1V0", "/1V8", "/3V3D"}
    assert set(Lm.FPGA_SUPPLY_RAIL.values()) == set(Lm.POWER_ON_ORDER)


def test_vcco_minus_vccaux_steady_state_is_inside_the_limit(Lm):
    """Nominal 3.3 - 1.8 = 1.5 V; at the recommended maxima 3.465 - 1.71 = 1.755 V: 2.625 V is exceeded only if
    VCCO is up and VCCAUX is not, so the window is a time, not a level."""
    assert 3.3 - 1.8 == pytest.approx(1.5) and 3.465 - 1.71 < Lm.VCCO_MINUS_VCCAUX_V
    assert 3.6 - 0.0 > Lm.VCCO_MINUS_VCCAUX_V


def test_tvcco2vccaux_by_junction_temperature(Lm):
    assert Lm.tvcco2vccaux_max_ms(25.0) == 800.0 and Lm.tvcco2vccaux_max_ms(85.0) == 800.0
    assert Lm.tvcco2vccaux_max_ms(85.1) == 500.0 and Lm.tvcco2vccaux_max_ms(100.0) == 500.0
    assert Lm.tvcco2vccaux_max_ms(110.0) == 300.0 and Lm.tvcco2vccaux_max_ms(125.0) == 300.0
    with pytest.raises(ValueError):
        Lm.tvcco2vccaux_max_ms(125.5)


def test_time_above_threshold_against_a_hand_waveform(Lm):
    """VCCO ramps 0 to 3.3 V in 10 ms (0.33 V/ms). Case 1: VCCAUX starts at 4 ms (0.18 V/ms): the difference peaks at
    2.22 V at 10 ms and never reaches 2.625 V, so 0 ms. Case 2: VCCAUX starts at 10 ms: the difference is above 2.625 V
    from 2.625 / 0.33 = 7.955 ms until 3.3 - 0.18 (t - 10) = 2.625, t = 13.75 ms, so 5.795 ms."""
    import numpy as np
    t = np.linspace(0.0, 30.0, 30001)
    vco = np.minimum(3.3, 0.33 * t)
    case1 = np.clip(0.18 * (t - 4.0), 0.0, 1.8)
    assert Lm.time_above_ms(t, vco, case1) == pytest.approx(0.0, abs=1e-3)
    case2 = np.clip(0.18 * (t - 10.0), 0.0, 1.8)
    hand = 10.0 + (3.3 - 2.625) / 0.18 - 2.625 / 0.33
    assert hand == pytest.approx(5.795, abs=0.001)
    assert Lm.time_above_ms(t, vco, case2) == pytest.approx(hand, abs=0.005)


def test_rail_order_and_ramp_window_checks(Lm):
    assert Lm.order_violations({"1V0": 5.0, "1V8": 20.0, "3V3D": 60.0}) == []
    v = Lm.order_violations({"1V0": 5.0, "1V8": 70.0, "3V3D": 60.0})
    assert v == [("1V8", "3V3D", pytest.approx(10.0))]
    assert Lm.ramp_ok("1V8", 0.2) and Lm.ramp_ok("1V8", 50.0)
    assert not Lm.ramp_ok("1V8", 0.19) and not Lm.ramp_ok("3V3D", 50.1)


def test_ltc2292_pin_window_follows_vdd(Lm):
    """-0.3 V to VDD + 0.3 V (adi p.2): 3V0 at 3.0 V gives -0.3 to 3.3 V; with 3V0 down (0 V) a 3.3 V logic high on a pin
    is 3.0 V over the window."""
    assert Lm.pin_voltage_window(3.0) == pytest.approx((-0.3, 3.3))
    assert Lm.pin_voltage_window(0.0) == pytest.approx((-0.3, 0.3))
    assert Lm.pin_margin_v(3.3, 0.0) == pytest.approx(-3.0)
    assert Lm.pin_margin_v(1.5, 3.0) == pytest.approx(1.8)
    assert Lm.pin_margin_v(-0.1, 3.0) == pytest.approx(0.2)
    assert Lm.LTC2292["vdd_abs_max_v"][0] == 4.0 and 3.0 * 1.05 < 4.0


def test_logic_clamp_current_is_open_and_not_chosen(Lm):
    """The clamp current of CLK, MUX, OE, SHDN is in no datasheet on file: no value, no pass or fail; the proposal
    (the 10 mA of DS181 IIN) is recorded as a proposal and used by nothing."""
    assert Lm.clamp_limit_a("analog") == 0.1 and Lm.clamp_ok("analog", 0.05) is True
    for kind in ("clock", "control"):
        assert Lm.clamp_limit_a(kind) is None and Lm.clamp_ok(kind, 5e-3) is None
    assert Lm.LOGIC_CLAMP_STATUS == "open" and Lm.LOGIC_CLAMP_PROPOSED_A == 10e-3


def test_every_limit_cites_a_manifest_id_and_a_page(Lm):
    import yaml
    ids = {d["id"] for d in yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]}
    assert Lm.AMD in ids and Lm.ADI in ids
    for k, (v, ds, page, what) in Lm.LTC2292.items():
        assert ds in ids and isinstance(page, int) and page > 0 and what, k
    assert len(Lm.table()) > 20


# ---- step 4: the runs judged against the limits --------------------------------------------------------------------
@pytest.fixture(scope="module")
def V():
    return _load("verdicts")


def _case(t90, t01, fall10, pin_over=-0.1, i_ma=1e-6):
    pin = {"peak_v": 3.0, "over_v": pin_over, "under_v": 0.3, "i_adc_ma": i_ma, "t_over_us": 0.0}
    names = ("ainpa", "ainna", "ainpb", "ainnb", "clka", "clkb", "mux", "oea", "oeb", "shdna", "shdnb")
    ph = {n: dict(pin) for n in names}
    ph["bat_ma"] = {}
    return {"t_up90_ms": t90, "t_up01_ms": t01, "t_fall10_ms": fall10, "t_u23_en_ms": 23.0, "t_1v0_vit_ms": 3.0,
            "t_u25_en_ms": 43.0, "t_1v8_vit_ms": 23.2, "vcco_minus_vccaux_max_v": 1.5, "t_vcco_vccaux_above_ms": 0.0,
            "up": ph, "down": {n: dict(x) for n, x in ph.items()}}


def test_ramp_time_and_order_on_a_hand_case(V):
    """1V0 rises 0.1 to 3.3 ms (3.2 ms), 1V8 20 to 23 ms (3 ms), 3V3D 40 to 44 ms (4 ms); the window is 0.2 to 50 ms.
    The supervisor delays are the differences of the crossing times: U50 23.0 - 3.0 = 20 ms, U51 43.0 - 23.2 = 19.8 ms."""
    s = _case({"1V0": 3.3, "1V8": 23.0, "3V3D": 44.0}, {"1V0": 0.1, "1V8": 20.0, "3V3D": 40.0},
              {"1V0": 100.0, "1V8": 90.0, "3V3D": 80.0})
    r = V.case_row(s)
    assert r["ramp_ms"]["1V0"] == pytest.approx(3.2) and r["ramp_ms"]["1V8"] == pytest.approx(3.0)
    assert r["ramp_ms"]["3V3D"] == pytest.approx(4.0)
    assert r["order_up"] == [] and r["order_off"] == []
    assert r["t_u50_ms"] == pytest.approx(20.0) and r["t_u51_ms"] == pytest.approx(19.8)
    s2 = _case({"1V0": 30.0, "1V8": 23.0, "3V3D": 44.0}, {"1V0": 0.1, "1V8": 20.0, "3V3D": 40.0},
               {"1V0": 80.0, "1V8": 90.0, "3V3D": 100.0})
    r2 = V.case_row(s2)
    assert [x[:2] for x in r2["order_up"]] == [("1V0", "1V8")] and r2["order_up"][0][2] == pytest.approx(7.0)
    # 3V3D is still up (10 % at 100 ms) after 1V8 (90 ms) and 1V0 (80 ms); 1V8 after 1V0
    assert [(a, b, pytest.approx(d)) for a, b, d in r2["order_off"]] == [
        ("3V3D", "1V8", pytest.approx(10.0)), ("3V3D", "1V0", pytest.approx(20.0)), ("1V8", "1V0", pytest.approx(10.0))]


@pytest.fixture(scope="module")
def run4():
    return json.loads((HERE / "sim" / "powerup.json").read_text())


def test_stored_runs_slowest_1v8_ramp_by_hand(V, run4, inp):
    """Slowest corner of U23 (1V8), the one the sign search finds (test_worst_corner_is_searched_over_every_sign): R1, R2,
    VADJ, IADJ and C97 of that corner; Vf = VADJ (1 + R1 / R2) + IADJ R1, t90 = R1 C ln((Vf - VADJ) / (Vf - 1.62)), worked
    here. The run gives the ramp (1 % to 90 %) within 1 ms of that, and so above the 50 ms of DS181 Table 7."""
    c = inp["ldo_adj"]["U23"]["corners"]["slow"]
    vf = c["vref"] * (1 + c["r1"] / c["r2"]) + c["iadj"] * c["r1"]
    hand = c["r1"] * c["c"] * math.log((vf - c["vref"]) / (vf - 0.9 * 1.8)) * 1e3
    assert 55.0 < hand < 65.0
    row = V.case_row(run4["sets"]["main"]["u17s_u18s_ldos_if0_nosink_none"])
    assert abs(row["ramp_ms"]["1V8"] - hand) < 1.0


def test_stored_runs_supervisor_release_is_the_sheet_delay(V, run4):
    """U50 and U51 (TPS3808) hold the reset for td after the rail passes its threshold: 12 to 28 ms (typical 20 ms) at the
    ends of the sheet; the runs of the supervisor-end set give those ends and nothing else."""
    w = V.worst_case(run4["sets"]["main"], "none")
    for k in ("t_u50_ms", "t_u51_ms"):
        assert w[k]["min"] == pytest.approx(12.0, abs=0.1) and w[k]["max"] == pytest.approx(28.0, abs=0.1)
    typ = V.case_row(run4["sets"]["main"]["u17f_u18f_ldof_if0_nosink_none"])
    assert typ["t_u50_ms"] == pytest.approx(20.0, abs=0.1)


def test_stored_runs_3v3d_ramp_is_the_fixed_ldo_without_bypass(V, run4, inp):
    """U25 has no bypass capacitor, so its ramp is the reference of Figure 23 (exponential, tau 61.5 us after the delay; the
    sheet gives no spread) unless the current limit is slower: 1 % to 90 % of an exponential takes tau ln(0.99 / 0.10) =
    0.141 ms; the current limit (ISC 3.5 A typical, the only figure) charges the largest 3V3D capacitance to 90 % no
    faster than C x 2.97 V / 3.5 A. Every run lies between the two bounds, and below the 0.2 ms minimum of Table 7."""
    tau = 61.5e-3
    lo = tau * math.log(0.99 / 0.10)
    cmax = inp["rails"]["3V3D"]["uF"]["max"] * 1e-6
    hi = lo + cmax * 2.97 / 3.5 * 1e3
    assert lo == pytest.approx(0.141, abs=0.001)
    w = V.worst_case(run4["sets"]["main"], "none")
    r = w["ramp_ms"]["3V3D"]
    assert 0.95 * lo < r["min"] and r["max"] < hi


def test_stored_runs_no_rail_is_out_of_order_at_power_up_and_vcco_vccaux_never_reaches_2v625(V, run4):
    """Power-up: the 90 % times of 1V0 < 1V8 < 3V3D in every case (the supervisors release in that order). VCCO - VCCAUX:
    3V3D never rises ahead of 1V8 by 2.625 V (maximum difference is 3.3 - 1.8 = 1.5 V plus the tolerance of both, under 1.7)."""
    w = V.worst_case(run4["sets"]["main"], "none")
    assert w["order_up_bad"] == [] and w["vcco_vccaux_above_ms"]["max"] == 0.0
    assert 1.4 < w["vcco_minus_vccaux_max_v"] < 1.7


def test_stored_runs_pin_over_voltage_matches_the_diode_drop(V, run4):
    """As built, a pin driven while 3V0 is down is held by the LTC2292's clamp near VDD plus a diode drop, 0.3 to 0.5 V above
    the VDD + 0.3 V limit; the largest analog clamp current is 10 to 20 mA, below the 100 mA of Note 3; with the BAT54C set
    no pin is more than 0.06 V over the limit; the pulled-up control pins carry well under 1 mA."""
    none = V.worst_case(run4["sets"]["main"], "none")
    chosen = V.worst_case(run4["sets"]["main"], "chosen")
    assert 10.0 < max(p["up"]["i_ma"] for n, p in none["pins"].items() if p["kind"] == "analog") < 20.0
    # the injected current by hand, from the clamp and the series resistance (audit review fix: the physics, not the status):
    # an analog pin sits at its clamped level and the source behind R97 (49.9 ohm, the netlist) drives it, so the current is
    # (V source - V pin) / R, and the V source it implies is a rail level: not above 3V3A plus 5 % (3.465 V)
    raw = run4["sets"]["main"]
    tag, c = max(((t, c) for t, c in raw.items() if t.endswith("_none")), key=lambda tc: tc[1]["up"]["ainpa"]["i_adc_ma"])
    pin = c["up"]["ainpa"]
    v_source = pin["peak_v"] + pin["i_adc_ma"] * 1e-3 * 49.9
    assert pin["peak_v"] < v_source <= 3.3 * 1.05, (tag, v_source)
    # the status comes from the data: a pin's i_ok is its largest current against the latch-up figure, 100 mA (Note 3, p.5)
    for p in none["pins"].values():
        if p["kind"] == "analog":
            assert p["i_limit_ma"] == pytest.approx(100.0)
            assert p["i_ok"] == (max(p["up"]["i_ma"], p["down"]["i_ma"]) <= p["i_limit_ma"])
    assert max(max(p["up"]["over_v"], p["down"]["over_v"]) for p in chosen["pins"].values()) < 0.06
    assert max(p["down"]["over_v"] for p in none["pins"].values()) > 0.3                 # as built: 0.3 to 0.5 V over
    ctl = [p for n, p in none["pins"].items() if n in V.CTL]
    assert all(p["i_ok"] is None and p["down"]["i_ma"] < 1.0 for p in ctl)             # pulled-up pins: sub-mA


def test_worst_case_takes_the_extreme_over_the_set_and_judges_each_pin(V):
    a = _case({"1V0": 3.3, "1V8": 23.0, "3V3D": 44.0}, {"1V0": 0.1, "1V8": 20.0, "3V3D": 40.0},
              {"1V0": 100.0, "1V8": 90.0, "3V3D": 80.0})
    b = _case({"1V0": 3.3, "1V8": 60.0, "3V3D": 91.0}, {"1V0": 0.1, "1V8": 5.0, "3V3D": 40.0},
              {"1V0": 100.0, "1V8": 90.0, "3V3D": 80.0}, pin_over=0.4, i_ma=150.0)
    w = V.worst_case({"x_none": a, "y_none": b}, "none")
    assert w["cases"] == 2
    assert w["ramp_ms"]["1V8"] == {"min": 3.0, "max": 55.0, "ok": False}        # 60 - 5 = 55 ms is above 50 ms
    assert w["ramp_ms"]["3V3D"]["ok"] is False and w["ramp_ms"]["1V0"]["ok"] is True
    assert w["pins"]["ainpa"]["i_ok"] is False and w["pins"]["ainpa"]["i_limit_ma"] == pytest.approx(100.0)
    assert w["pins"]["oea"]["i_ok"] is None and w["pins"]["oea"]["v_ok"] is False      # logic pin: current not judged
    assert w["vcco_vccaux_above_ms"]["limit_ms"] == 300.0


# ---- step 6: the 1-RX sequencing fixes sized for the 2-RX (F3a, F4e, the 3V0 enables) -------------------------------
@pytest.fixture(scope="module")
def PT(B, U):
    sys.modules["powerup_board"] = B
    return _load("port")


@pytest.fixture(scope="module")
def PR(PT):
    return _load("port_rows")


@pytest.fixture(scope="module")
def run6():
    return json.loads((HERE / "sim" / "port.json").read_text())


def test_port_references_are_free_on_the_board_and_the_nets_are_the_ones_the_rows_name(PR, nl):
    """The new parts take the next free references of kicad/: R309 and R310 (R308 is the highest R), D8 to D12 (D7 is the
    highest D). The pins they join are read from the export: U24 EN (pin 6) shares /3V8 with its input pins 7 and 8 today;
    the pull-up R308 sits on /3V8; the five BAT54C go on nine pin nets of U8 and their cathodes on the U8 AVDD net."""
    free = PR.free_refs(nl)
    assert free == {"R": ["R309", "R310"], "D": ["D8", "D9", "D10", "D11", "D12"]}
    assert all(r not in nl.comps for r in free["R"] + free["D"])
    assert max(int(k[1:]) for k in nl.comps if k[0] == "R" and k[1:].isdigit()) == 308
    assert max(int(k[1:]) for k in nl.comps if k[0] == "D" and k[1:].isdigit()) == 7
    assert [nl.byref["U24"][p] for p in ("6", "7", "8")] == ["/3V8"] * 3
    assert nl.byref["R308"]["1"] == "/3V8" and nl.byref["R308"]["2"] == "Net-(U23-EN)"
    nets = {nl.byref["U8"][p] for p in ("1", "2", "16", "15", "8", "9", "58", "23", "59", "22")}
    assert nets == {"Net-(U8-AINA+)", "Net-(U8-AINA-)", "Net-(U8-AINB+)", "Net-(U8-AINB-)", "/ADC_CLK", "/fpga/ADC_OE1",
                    "/fpga/ADC_OE2", "/fpga/ADC_SHDN1", "/fpga/ADC_SHDN2"}
    assert len(nets) == 9                                      # nine nodes = four and a half BAT54C: five parts, one half spare
    assert {p for r, p in nl.nets["/fpga/adc/3V0"] if r == "U8"} == {"7", "10", "18", "63"}
    assert nl.comps["R15"]["value"] == "33" and nl.comps["R308"]["value"] == "10k"
    assert nl.comps["U24"]["sheet"] == "/power/" and nl.comps["U39"]["sheet"] != "/power/"      # 3V0 has to cross sheets


def _lines(text):
    return {ln.split()[0]: ln.split() for ln in text.splitlines() if ln and ln[0] not in "*.+ "}


def test_each_fix_changes_only_its_own_part_of_the_generated_circuit(U, nl):
    """none is the board as built; f3a changes R15 and adds the shunt; f4e adds nine BAT54C and nothing else; en moves R308
    and U24's enable to 3V0; all is the three. The pins the diodes serve are the nine nodes of the pin list."""
    t0, p0, b0 = _text(U, nl, fix="none")
    L0 = _lines(t0)
    assert L0["R308"][1] == "v3v8" and "Ren24" not in L0 and L0["XU24"][2] == "v3v8" and b0 == []
    for fix, f3a, f4e, en in (("f3a", 1, 0, 0), ("f4e", 0, 1, 0), ("en", 0, 0, 1), ("en_f4e", 0, 1, 1),
                              ("en_f3a", 1, 0, 1), ("chosen", 1, 1, 0), ("all", 1, 1, 1)):
        t, p, b = _text(U, nl, fix=fix)
        L = _lines(t)
        assert (L["R15"][3] == "68") == bool(f3a) and (("R997" in L) == bool(f3a))
        if f3a:
            assert L["R997"][3] == "680"
        assert len(b) == (9 if f4e else 0)
        assert (L["R308"][1] == "v3v0") == bool(en) and (("Ren24" in L) == bool(en))
        if en:
            assert L["Ren24"][1:4] == ["v3v0", "en24", "10000"] and L["XU24"][2] == "en24"
            assert L["XU23"][2] == "en23" and L["R104"][1] == "v3v8"          # U23 EN node, R104 stays on 3V8
        assert L["R308"][3] == "10000" and L["R21"][3] == "33"
    assert sorted(b) == sorted(["pinpa", "pinna", "pinpb", "pinnb", "clk", "oea", "oeb", "shdna", "shdnb"])


def test_f3a_clock_levels_by_hand(PT, run6):
    """Without F3a the 3V3D high level reaches the pin unchanged: at 3V3D +2 % (3.366 V) and 3V0 -2 % (2.94 V) it is
    3.366 - (2.94 + 0.3) = 0.126 V over the limit (the 1-RX figure). With R15 68 ohm and the 680 ohm shunt the open-circuit
    level is V x 680 / (680 + 68 + 20) (20 ohm output resistance of U6, the model's value): 2.922 V at 3.3 V."""
    rows = {(r["fix"], r["rcorner"], r["supply"]): r for r in run6["steady"]}
    r = rows[("before", "nom", "hi2")]
    assert r["over_v"] == pytest.approx(3.3 * 1.02 - (3.0 * 0.98 + 0.3), abs=0.004)
    assert rows[("before", "nom", "nom")]["over_v"] == pytest.approx(0.0, abs=0.004)
    hand = 3.3 * 680.0 / (680.0 + 68.0 + 20.0)
    assert hand == pytest.approx(2.922, abs=0.001)
    assert rows[("f3a", "nom", "nom")]["hi_v"] == pytest.approx(hand, abs=0.01)
    hand2 = 3.3 * 1.02 * 680.0 / (680.0 + 68.0 + 20.0)
    assert rows[("f3a", "nom", "hi2")]["hi_v"] == pytest.approx(hand2, abs=0.01)
    # the divider current out of U6: V / (20 + 68 + 680) = 4.3 mA at 3.3 V, 4.5 mA at +5 %: under IOSD 12 mA (p.3)
    assert 3.3 / 768.0 * 1e3 == pytest.approx(4.30, abs=0.01) and 3.465 / 768.0 * 1e3 < 12.0


def test_f3a_clock_stays_inside_the_ltc2292_clock_limits_over_the_corners(PT, run6):
    """With F3a every supply pair and resistor corner: high level at or above VIH 2.0 V, low level at or below VIL 0.8 V,
    shortest pulse at least the 5 ns of the sheet, and the level inside VDD + 0.3 V at the 2 % band."""
    b = PT.steady_by_band(run6["steady"], "f3a")
    for band in ("nom", "2pct", "5pct"):
        assert b[band]["vih_ok"] and b[band]["vil_ok"] and b[band]["pw_ok"]
    assert b["2pct"]["margin_v"] > 0.2 and b["5pct"]["margin_v"] > 0.05
    assert PT.steady_by_band(run6["steady"], "before")["2pct"]["margin_v"] < -0.1
    # the resistor spans: 68 ohm at 1 % and 100 ppm/C over the local temperature of R15 on the worst-case board, clamped at
    # the resistor's rated 155 C as ana-12 does (205.7 C unclamped): +-1 % +- 1.3 %
    t_lo, t_hi = PT.S.load_inputs()["part_temps"]["R15"]["local_worst"]
    assert t_hi == pytest.approx(155.0)
    dt = max(abs(t_lo - 25.0), t_hi - 25.0)
    lo, nom, hi = run6["r_spans_ohm"]["R15_68"]
    assert nom == 68.0 and lo == pytest.approx(68 * 0.99 * (1 - 100e-6 * dt), rel=1e-9)
    assert hi == pytest.approx(68 * 1.01 * (1 + 100e-6 * dt), rel=1e-9)


def test_every_variant_ran_the_corner_set_and_every_check_passed(PT, run6):
    """Eight variants (none, each fix, each pair, all three), each with the 8 power corners x IF off (16 cases with the U39
    model) and the IF at full scale at 4 corners (8 cases): 24 cases; en and all add the 8 supervisor-end cases."""
    assert set(run6["sets"]) == set(PT.VARIANTS) == {"none", "f3a", "f4e", "en", "en_f4e", "en_f3a", "chosen", "all"}
    for vn in PT.VARIANTS:
        assert len(PT.main_cases(run6["sets"], vn)) == 24, vn
        assert len(PT.main_cases(run6["sets"], vn, True)) == (8 if vn in PT.SUP_VARIANTS else 0), vn
    assert all(c["ok"] for c in run6["checks"]) and len(run6["checks"]) >= 8 * 24 + 16
    assert len(run6["steady"]) == 4 * 3 * 5                      # 4 fix sets x 3 resistor corners x 5 supply pairs


def test_power_up_order_is_held_by_every_variant_and_the_fixes_do_not_touch_the_ramps(PT, run6):
    """1V0 < 1V8 < 3V3D at 90 % in every case (DS181 p.8), and the ramps of the three FPGA rails are those of step 4: the fixes
    sit on the pins and the enables, not on the regulators' ramp."""
    base = PT.order_summary(run6["sets"], "none")
    for vn in PT.VARIANTS:
        o = PT.order_summary(run6["sets"], vn)
        assert o["order_up_bad"] == [], vn
        for k in ("1V0", "1V8", "3V3D"):
            assert o["ramp_" + k] == pytest.approx(base["ramp_" + k], abs=0.02), (vn, k)
        assert o["vcco_vccaux_above_ms"] == 0.0 and o["vcco_minus_vccaux_max_v"] < 2.625
    for vn in PT.SUP_VARIANTS:                                     # the supervisor ends: 12 to 28 ms either side of the typical 20 ms
        s = PT.order_summary(run6["sets"], vn, True)
        assert s["t_u50_ms"] == pytest.approx((12.0, 28.0), abs=0.1) and s["order_up_bad"] == []


def test_the_3v0_enables_start_3v3a_after_3v0_passes_the_ld39200_en_level(PT, run6):
    """As built 3V3A (EN on 3V8) starts 0.3 to 1.3 ms before 3V0 reaches 0.5 V (the EN low level, the earliest start the
    sheet allows, st-ld39200-datasheet p.7); with U24 EN from 3V0 through 10k it starts after it, in all 24 cases: the EN
    node is 3V0 less 10 nA x 10k = 0.1 mV, so it crosses 0.5 V when 3V0 does and the regulator adds its own 20 us."""
    assert 10e-9 * 10e3 == pytest.approx(1e-4)
    for vn in ("none", "f3a", "f4e", "chosen"):
        a, b = PT.order_summary(run6["sets"], vn)["3V3A_start_minus_3V0_vil_ms"]
        assert b < 0.0, vn
    for vn in ("en", "en_f4e", "en_f3a", "all"):
        a, b = PT.order_summary(run6["sets"], vn)["3V3A_start_minus_3V0_vil_ms"]
        assert 0.0 < a and b < 0.3, vn
    # 1V8 and 3V3D are held by the 20 ms of U50 and U51: the 3V0 enable moves them by under 0.1 ms
    n, e = PT.order_summary(run6["sets"], "none"), PT.order_summary(run6["sets"], "en")
    assert e["1V8_start_minus_3V0_vil_ms"][0] == pytest.approx(n["1V8_start_minus_3V0_vil_ms"][0], abs=0.1)


def test_f4e_removes_the_ltc2292_clamp_current_and_leaves_a_diode_drop_over_the_limit(PT, run6):
    """Without a clamp the analog pins sit 0.3 to 0.5 V over VDD + 0.3 V at power-up and removal with 10 to 20 mA in the
    LTC2292's own diodes (under the 100 mA of Note 3); with the BAT54C to 3V0 the current is below 1 uA and the pins are within
    0.06 V of the limit (VF of the Schottky at the clamp current). The OE and SHDN pins end inside the limit with F4e."""
    n, e = PT.pin_summary(run6["sets"], "none"), PT.pin_summary(run6["sets"], "f4e")
    assert 0.3 < n["analog"]["up"]["over_v"] < 0.6 and 0.3 < n["analog"]["down"]["over_v"] < 0.6
    assert 10.0 < n["analog"]["up"]["i_adc_ma"] < 20.0
    assert e["analog"]["up"]["i_adc_ma"] < 1e-3 and e["analog"]["down"]["i_adc_ma"] < 1e-3
    assert 0.0 < e["analog"]["up"]["over_v"] < 0.06 and 0.0 < e["analog"]["down"]["over_v"] < 0.06
    assert e["control"]["down"]["over_v"] < 0.0 and e["control"]["up"]["over_v"] < 0.0
    # the diode current is bounded by the Thevenin source of U6: 3V3D / (20 + R15) without F3a, with the divider
    # (3V3D x 680 / (680 + 68 + 20)) / ((20 + 68) in parallel with 680)
    i_no = 3.3 / (20.0 + 33.0) * 1e3
    i_f3a = 3.3 * 680.0 / (680.0 + 68.0 + 20.0) / (88.0 * 680.0 / (88.0 + 680.0)) * 1e3
    assert e["bat_ma"]["down"] <= i_no and PT.pin_summary(run6["sets"], "chosen")["bat_ma"]["down"] <= i_f3a
    assert e["bat_ma"]["down"] < 200.0 and e["bat_ma"]["up"] < 200.0           # IF of the BAT54C, nexperia p.2


def test_all_three_fixes_leave_only_the_removal_diode_drop_over_the_limit(PT, run6):
    a = PT.pin_summary(run6["sets"], "all")
    assert a["analog"]["up"]["over_v"] < 0.0 and a["clock"]["up"]["over_v"] < 0.0 and a["control"]["up"]["over_v"] < 0.0
    assert a["control"]["down"]["over_v"] < 0.0
    assert 0.0 < a["analog"]["down"]["over_v"] < 0.06 and 0.0 < a["clock"]["down"]["over_v"] < 0.06
    assert a["analog"]["down"]["i_adc_ma"] < 1e-3 and a["clock"]["down"]["i_adc_ma"] < 1e-3


def test_change_rows_come_from_the_runs_and_name_free_references(PR, PT, nl):
    rows = PR.rows()
    assert [r["row"] for r in rows] == ["ana02-F3a", "ana02-F4e", "ana02-EN"]
    assert [r["finding"] for r in rows] == ["N4", "N5", "N6"]
    stored = list(__import__("csv").DictReader((HERE / "port_rows.csv").open()))
    assert stored == rows                                       # port_rows.csv is the output of the runs, not typed
    parts = " ".join(r["parts"] for r in rows)
    for needle in ("C25131", "C25130", "C37704", "C25744", "R309", "R310", "D8-D12"):
        assert needle in parts
    for r in rows:
        assert r["margin_without"] and r["margin_with"] and r["margin_alone"] and r["status"].startswith("proposed")
        assert not any(ref in nl.comps for ref in ("R309", "R310", "D8"))
    for pn, lc in (("0402WGF680JTCE", "C25131"), ("0402WGF6800TCE", "C25130"), ("0402WGF1002TCE", "C25744"),
                   ("BAT54C,215", "C37704")):
        assert any(p["mpn"] == pn and p["lcsc"] == lc for p in PT.PARTS.values())


# ---- step 7: the netlist and the LTspice schematic of every simulated circuit are one circuit -----------------------------
@pytest.fixture(scope="module")
def CI(B):
    sys.modules["powerup_board"] = B
    sys.path.insert(0, str(HERE))
    return _load("circuits")


def test_every_simulated_circuit_has_a_committed_netlist_and_schematic(CI):
    keys = set(CI.CIRCUITS)
    # one pair for every circuit the runs simulate: the tree (as built, F3a + F4e, all fixes), each regulator bench
    # (U22, U23, U24, U21) and the datasheet's Figures 23 and 24 (the corners of a circuit change values only)
    assert keys == {"board_asbuilt", "board_chosen", "board_all", "ldo_u22", "ldo_u23", "ldo_u24", "tps_u21",
                    "ldo_fig23", "ldo_fig24"}
    for k in keys:
        base = CI.CIRCUITS[k]["cir"]
        for ext in (".cir", ".asc"):
            assert (HERE / "sim" / (base + ext)).is_file(), base + ext


def test_committed_schematics_are_the_files_the_generator_writes(CI):
    """No file is edited by hand: the three kinds (.cir, .asc, .asy) equal what circuits.py writes from the netlist."""
    for k in CI.CIRCUITS:
        for fn, text in CI.files_of(k).items():
            assert (HERE / "sim" / fn).read_text() == text, fn


def _asd():
    sys.path.insert(0, str(ROOT / "tools"))
    import asc_draw
    return asc_draw


def test_netlist_and_schematic_describe_the_same_circuit(CI):
    """Each committed .asc, read back by the shared reader (tools/asc_draw.py: wires, pins on wires, labels), is its .cir;
    drawn with wires, labels only where the drawing needs them, no overlap and no crossing."""
    AD = _asd()
    syms = {p.stem: p.read_text() for p in (HERE / "sim").glob("seq_*.asy")}
    for k in CI.CIRCUITS:
        base = CI.CIRCUITS[k]["cir"]
        cir = (HERE / "sim" / (base + ".cir")).read_text()
        asc = (HERE / "sim" / (base + ".asc")).read_text()
        assert AD.check_files(asc, cir, syms) == [], base
        assert AD.layout_problems(asc, syms) == [], base
        _, _, info = AD.read_asc(asc, syms)
        n_el = len(AD.parse_netlist(cir)[0])
        assert info["wires"] >= n_el, base                          # wired, not joined by labels
        flags = [ln.split()[3] for ln in asc.splitlines() if ln.startswith("FLAG")]
        assert len([f for f in flags if f != "0"]) < n_el, base     # fewer labels than parts (ground symbols apart)


def test_a_changed_schematic_is_reported(CI):
    """The agreement test has teeth: a value, a wire and a deleted part each give a difference."""
    AD = _asd()
    base = "ldo_u23"
    cir = (HERE / "sim" / (base + ".cir")).read_text()
    asc = (HERE / "sim" / (base + ".asc")).read_text()
    syms = {p.stem: p.read_text() for p in (HERE / "sim").glob("seq_*.asy")}
    assert AD.check_files(asc, cir, syms) == []
    lines = asc.splitlines()
    i = next(n for n, ln in enumerate(lines) if ln.startswith("SYMATTR InstName R45"))
    assert lines[i + 1].startswith("SYMATTR Value")
    changed = list(lines)
    changed[i + 1] = "SYMATTR Value 47k"
    bad = AD.check_files("\n".join(changed) + "\n", cir, syms)
    assert any(m.startswith("R45: value") for m in bad), bad
    j = max(n for n in range(i) if lines[n].startswith("SYMBOL "))
    gone = lines[:j] + lines[i + 2:]           # the SYMBOL line, its windows and both attributes of the part
    bad = AD.check_files("\n".join(gone) + "\n", cir, syms)
    assert any("R45" in m for m in bad), bad
    bad = AD.check_files(asc, cir.replace("R46 adj23 0 18700", "R46 adj23 out 18700"), syms)
    assert any("R46" in m for m in bad), bad


def test_ltspice_itself_read_every_committed_schematic_back(CI):
    """ana-02 audit A9: LTspice (circuits.py --ltspice, in the sim image) wrote the netlist of every committed .asc and it is
    the committed .cir, element by element, node by node and value by value. The record names the sha256 of the files LTspice
    read, so a schematic or netlist changed since makes this fail until the read-back is run again."""
    import hashlib
    rec = json.loads((HERE / "sim" / "ltspice_readback.json").read_text())
    assert rec["ltspice"].startswith("LTspice ")
    assert set(rec["circuits"]) == set(CI.CIRCUITS)
    for k, r in rec["circuits"].items():
        base = CI.CIRCUITS[k]["cir"]
        assert r["asc_sha256"] == hashlib.sha256((HERE / "sim" / (base + ".asc")).read_bytes()).hexdigest(), base
        assert r["cir_sha256"] == hashlib.sha256((HERE / "sim" / (base + ".cir")).read_bytes()).hexdigest(), base
        assert r["differences"] == [], (k, r["differences"])
        assert r["elements"] == len(_asd().parse_netlist((HERE / "sim" / (base + ".cir")).read_text())[0]) > 3


def test_the_ltspice_readback_comparison_has_teeth(CI):
    """What LTspice writes (X§ names, µ, the ;§pnba comment, its diode default model) normalises to the committed netlist, and a
    changed value, node or missing part is still reported."""
    cir = (HERE / "sim" / "ldo_u23.cir").read_text()
    body = cir.replace("C97 out adj23 4.7e-07", "C97 out adj23 0.47µ").replace("XU23 ", "X§U23 ", 1)
    head, tail = body.rsplit("\n.end", 1)
    lt = ("* Z:\\work\\ldo_u23.asc\n* Generated by LTspice 26.1.1 for Windows.\n" + head +
          "\n.model D D\n.lib C:\\lib\\cmp\\standard.dio\n.backanno\n.end" + tail)
    lt = re.sub(r"^(X§U23 .*)$", r"\1 ;§pnba in)en)out)adj)pg", lt, count=1, flags=re.M)
    AD = _asd()
    rd = lambda a, b: AD.readback_diff(a, b, CI.IGNORE_DIRECTIVES)  # noqa: E731
    assert rd(cir.replace("4.7e-07", "0.47u"), lt) == [] and rd(cir, lt) == []
    assert any(m.startswith("C97: value") for m in rd(cir.replace("4.7e-07", "0.47u"), lt.replace("0.47µ", "0.1µ")))
    assert any(m.startswith("R46") for m in rd(cir, lt.replace("R46 adj23 0 ", "R46 adj23 out ")))
    assert any("R45" in m for m in rd(cir, re.sub(r"^R45 .*\n", "", lt, flags=re.M)))
    assert rd(cir, lt.replace(".model D D\n", ".model D D(Is=1)\n"))           # only LTspice's own default is ignored


# ---- ana-02 audit: the items the first pass did not cover (uncovered.py) -------------------------------------------------------
@pytest.fixture(scope="module")
def UC():
    sys.path.insert(0, str(HERE))
    return _load("uncovered")


def test_uncovered_items_read_the_parts_the_board_has(UC, nl):
    """Every refdes, value and net the hand items rest on, against today's export."""
    by, comps = nl.byref, nl.comps
    usb = by["R82"]["1"]
    assert comps["R82"]["value"] == "4.7k" and comps["R83"]["value"] == "10k"
    assert {by["J1"][p] for p in ("A4", "A9", "B4", "B9")} == {usb}
    assert by["R82"]["2"] == by["R83"]["1"] == by["U33"]["59"] and by["R83"]["2"] == "GND"
    assert sum(1 for r, pins in by.items() for n in pins.values() if n == usb) == 5      # J1 VBUS x4 and R82 only
    assert by["U33"]["50"] == by["U33"]["20"] == "/3V3D"                                    # FT2232H VREGIN, VCCIO
    pudc = by["U30"]["L15"]
    assert "PUDC_B" in pudc and by["R70"]["1"] == pudc and by["R70"]["2"] == "GND" and comps["R70"]["value"] == "0"
    assert by["R69"]["2"] == pudc and by["R69"]["1"] == "/3V3D" and comps["R69"]["value"] == "DNP"
    assert by["U30"]["T2"] == "/PA_EN" and comps["R300"]["value"] == "1k" and set(by["R300"].values()) == {"/PA_EN", "GND"}
    assert by["R118"]["1"] == "/3V3D" and by["R118"]["2"] == by["U40"]["1"] == "/fpga/SPI_CS" and by["U40"]["8"] == "/3V3D"
    assert comps["L6"]["value"].split()[0] == "33u" and by["L6"]["2"] == "/3V8"
    assert by["U8"]["32"] == by["U8"]["49"] == "/3V3D" and by["U8"]["7"] == "/fpga/adc/3V0"   # OVDD on 3V3D, VDD on 3V0
    assert (comps["R45"]["value"], comps["R46"]["value"]) == ("49.9k", "18.7k")
    assert (UC.R82, UC.R83, UC.R300, UC.R45, UC.R46, UC.L6_H) == (4.7e3, 10e3, 1e3, 49.9e3, 18.7e3, 33e-6)


def test_usb_with_12v_absent_by_hand(UC):
    """Thevenin of R82 / R83 from VBUS: 10 / 14.7 of 4.75 to 5.25 V = 3.231 to 3.571 V behind 3.197 kohm; at most 5.25 / 4.7k
    = 1.117 mA can reach 3V3D through any path, and 3V3D passes 2.625 V only if all of 3V3D draws under 0.19 to 0.30 mA."""
    h = UC.hand()["usb"]
    assert h["rth_ohm"] == pytest.approx(4700 * 10000 / 14700)
    assert h["vth_v"][0] == pytest.approx(3.2313, abs=1e-4) and h["vth_v"][2] == pytest.approx(3.5714, abs=1e-4)
    assert h["i_into_3v3d_max_ma"] == pytest.approx(1.117, abs=1e-3)
    lo, _, hi = h["load_below_which_3v3d_passes_2v625_ma"]
    assert lo == pytest.approx((3.2313 - 2.625) / 3.1973, abs=2e-3) and hi == pytest.approx(0.296, abs=1e-3)


def test_brownout_trips_the_supervisor_before_configuration_is_lost(UC):
    """U50 trips at 0.84 V x 0.985 = 0.827 V, above VDRINT 0.75 V; U51 at 1.645 V, above VDRI 1.5 V. C97 (517 nF max) through
    49.9k || 18.7k = 13.60 kohm: tau 7.03 ms, so after U50's 12 ms at most 1.43 V x e^(-12 / 7.03) = 0.26 V is left, and the
    next 1V8 ramp is about 12 % shorter, still far above 0.2 ms."""
    h = UC.hand()["brownout"]
    assert h["u50_vit_min_v"] == pytest.approx(0.8274) and h["u50_above_vdrint_v"] > 0.07
    assert h["u51_above_vdri_v"] == pytest.approx(1.67 * 0.985 - 1.5)
    assert h["tau_ms"] == pytest.approx(517e-9 * (49.9e3 * 18.7e3 / 68.6e3) * 1e3, rel=1e-3)
    assert h["v_residual_v"] == pytest.approx(h["vc97_max_v"] * math.exp(-12 / h["tau_ms"]))
    assert 0.2 < h["v_residual_v"] < 0.3 and 5 < h["ramp_shorter_pct"] < 15
    assert h["ramp_1v8_lo_after_ms"] > 0.2 * 40


def test_flash_is_ready_long_before_the_power_on_reset_ends(UC):
    """3V3D ramps in at most 0.149 ms; the flash needs tVSL 20 us after VCC min: ready by 0.169 ms against TPOR 10 ms min."""
    h = UC.hand()["flash"]
    assert h["ready_after_3v3d_start_ms"] == pytest.approx(0.1693, abs=1e-3) and h["margin_ms"] > 9.8


def test_inrush_bound_from_the_charge_tables(UC):
    """Lossless LC charge to 12.6 V: (1/2) L I^2 = integral of Q dV (the source gives V Q, the capacitors keep integral V dQ). Six
    10 uF tables and C89 0.765 uF; integral = 2.39 mJ, so 98 / 69 / 49 A at 0.5 / 1 / 2 uH, against the 5 A continuous of CON2.
    A linear 1 F capacitor integrates to V^2 / 2: the integrator is exact on a straight table."""
    assert UC.int_q_dv([(0, 0.0), (10, 10.0)], 4.0) == pytest.approx(8.0)
    h = UC.hand()["inrush"]
    assert h["n_tables"] == 6 and h["c_linear_f"] == pytest.approx(0.765e-6)
    assert h["int_q_dv_j"] == pytest.approx(2.39e-3, rel=0.01)
    assert h["i_peak_bound_a"]["1.0 uH"] == pytest.approx(math.sqrt(2 * h["int_q_dv_j"] / 1e-6))
    assert min(h["i_peak_bound_a"].values()) > 9 * h["con2_a"]


def test_3v8_dip_and_bat54_side_effects_by_hand(UC):
    """3V8: 1.86 A average into the largest 3V3D capacitance, L6 slews at (11.4 - 3.8) / 33 uH = 0.23 A/us, 8.1 us to follow,
    7.5 uC short, 0.195 V on the smallest 38.5 uF. BAT54C: 10 pF per side moves the differential pole 10.49 -> 10.16 MHz
    (1 / (2 pi x 99.8 ohm x (100 pF + 104 pF / 2))); hot leakage 20 uA x 49.9 ohm = 1.0 mV at 85 C (2 LSB); the CLK divider
    61.8 ohm x 13 pF = 0.80 ns against the 5 ns high time."""
    h = UC.hand()
    d = h["dip3v8"]
    assert d["slew_a_per_us"] == pytest.approx(7.6 / 33)
    assert d["dip_bound_v"] == pytest.approx(0.5 * d["i_avg_a"] ** 2 / (d["slew_a_per_us"] * 1e6) / (d["c3v8_min_uf"] * 1e-6))
    assert 0.15 < d["dip_bound_v"] < 0.25
    b = h["bat54"]
    assert b["f_dm_mhz"] == pytest.approx(1e-6 / (2 * math.pi * 99.8 * (100e-12 + 52e-12)), rel=1e-6)
    assert b["f_dm_with_mhz"] == pytest.approx(1e-6 / (2 * math.pi * 99.8 * (100e-12 + 57e-12)), rel=1e-6)
    assert b["leak_offset_mv"][85] == pytest.approx(0.998) and b["leak_offset_mv"][85] / b["lsb_mv"] == pytest.approx(2.04, abs=0.01)
    assert b["clk_rc_ns"] == pytest.approx(68 * 680 / 748 * 13e-3, rel=1e-6) and b["clk_rc_ns"] < b["clk_pw_min_ns"] / 5
    assert h["pa_en"]["v_max"] == pytest.approx(0.33)


def test_ovdd_against_vdd_and_the_bat54_back_power_runs():
    """sim/uncovered.json (uncovered.py --runs, 96 cases): OVDD rises above VDD at 12 V removal by up to 2.33 V (U39 able to
    sink) for up to 4.7 ms over 0.5 V, unchanged by the fixes; VDD is above OVDD by up to 3.0 V at power-up until 3V3D comes
    up; in steady state OVDD - VDD = 0.29 V. 3V0 never exceeds 3V8 (LP5907 VOUT abs max VIN + 0.3 V), with or without the
    BAT54C. The absolute maximum table of the LTC2292 is stated at OVDD = VDD, so none of this can be judged on the sheet."""
    d = json.loads((HERE / "sim" / "uncovered.json").read_text())
    assert {w["cases"] for w in d["worst"].values()} == {32} and len(d["cases"]) == 96
    for fx, w in d["worst"].items():
        assert 2.2 < w["ovdd_minus_vdd_down_max_v"] < 2.4, fx
        assert 4.0 < w["ovdd_above_vdd_05_down_ms"] < 5.0, fx
        assert 2.9 < w["vdd_minus_ovdd_up_max_v"] < 3.1
        assert w["ovdd_minus_vdd_steady_v"] == pytest.approx(3.29 - 2.99, abs=0.03)
        assert w["v3v0_minus_v3v8_max_v"] < 0.3 - 0.29                       # at least 0.29 V inside VIN + 0.3 V
    assert "OVDD = VDD" in d["ltc2292_abs_max_header"]
    t = [k for k in d["cases"] if k.endswith("_ti_none")]
    assert max(d["cases"][k]["ovdd_minus_vdd_down_max_v"] for k in t) == d["worst"]["none"]["ovdd_minus_vdd_down_max_v"]


def _expand(tokens):
    out = []
    for t in tokens:
        m = re.fullmatch(r"([A-Z]+)(\d+)-([A-Z]+)?(\d+)", t)
        if m:
            out += [m.group(1) + str(n) for n in range(int(m.group(2)), int(m.group(4)) + 1)]
        else:
            out.append(t)
    return out


def test_model_parts_name_refdes_that_are_in_the_kicad_netlist(CI, nl):
    """The table that ties a model element to the sheets: every refdes it names (apart from the proposed new parts and
    the ball names of the FPGA) is in today's export; the proposed ones are not."""
    n_checked = 0
    for elem, refs, sheet, what in CI.MODEL_PARTS:
        if "(new)" in refs:
            for r in re.findall(r"\bR\d+\b|\bD\d+\b", refs):
                assert r not in nl.comps, r
            continue
        head = refs.split("(")[0] if ("pins" in refs or "ball" in refs) else refs
        if "via" in refs:
            head = refs.split("via")[0]
        tokens = _expand(re.findall(r"[A-Z]+\d+(?:-[A-Z]*\d+)?", head))
        if elem.startswith("Rpu"):
            tokens = ["U30"]
        for r in tokens:
            assert r in nl.comps, (elem, r)
            n_checked += 1
    assert n_checked > 60


def test_model_part_values_are_the_boards(nl):
    """The simulated U23 circuit carries the values the export carries (R45, R46, C97), written by hand here."""
    cir = (HERE / "sim" / "ldo_u23.cir").read_text()
    assert nl.comps["R45"]["value"] == "49.9k" and "R45 out adj23 49900" in cir
    assert nl.comps["R46"]["value"] == "18.7k" and "R46 adj23 0 18700" in cir
    assert nl.comps["C97"]["value"] == "470n"
    assert re.search(r"^C97 out adj23 4\.7e-0?7$", cir, re.M)


# ---- step 7: the report, the deck, the findings, the correction note, the retirements --------------------------------------
def test_figure_24_time_scale_matches_each_time_constant_by_hand(inp):
    """Figure 24 (R1 56k, R2 10k, CBYP 470 nF, 3.3 V): tau = R1 CBYP = 26.32 ms, Vf = 0.5 (1 + R1 / R2) = 3.3 V, so 90 % of
    3.3 V comes at tau ln((Vf - 0.5) / (Vf - 0.9 x 3.3)) = 56.3 ms; the datasheet figure reads 56.67 ms."""
    r1, r2, c = 56e3, 10e3, 470e-9
    vf = 0.5 * (1 + r1 / r2)
    tau = r1 * c
    t90 = tau * math.log((vf - 0.5) / (vf - 0.9 * 3.3))
    assert abs(vf - 3.3) < 1e-9 and abs(tau * 1e3 - 26.32) < 1e-9
    assert abs(t90 * 1e3 - 56.3) < 0.1
    st = json.loads((HERE / "sim" / "startup.json").read_text())["fig24"]
    assert abs(st["t90_ms"] - t90 * 1e3) < 0.7 and abs(st["t90_figure_ms"] - t90 * 1e3) < 0.7


def test_every_rail_ramp_is_stated_against_the_table_7_window(CI):
    import csv
    rows = list(csv.DictReader((HERE / "build" / "checks.csv").open())) if (HERE / "build" / "checks.csv").is_file() else None
    if rows is None:
        pytest.skip("build/checks.csv is written by the report build")
    text = " ".join(r["Check"] + " " + r["Limit"] for r in rows)
    for rail in ("1V0", "1V8", "3V3D"):
        assert "Ramp time of " + rail in text
    assert "DS181 Table 7" in " ".join(r["Source"] for r in rows)


def test_the_deck_has_its_six_methods_timing_diagrams_and_runbook_slide():
    """No slide cap (the user, 2026-12-08); the six evaluations of the Purpose slide are the six Methods groups, the system
    picture holds the enable chain and the two timing diagrams, and the deck ends on How to reproduce."""
    import yaml
    deck = yaml.safe_load((HERE / "deck.yaml").read_text())
    slides = deck["slides"]
    titles = [s["title"] for s in slides]
    assert "Methods" in titles and any(t.lower().startswith("how to reproduce") for t in titles)
    tags = {str(s.get("tag")) for s in slides if str(s.get("tag", "")).startswith("Method ")}
    assert tags == {"Method 1: Start-up", "Method 2: Timing", "Method 3: Whole tree", "Method 4: Fixes", "Method 5: Bypass options",
                    "Method 6: Added checks"}
    purpose = " ".join(str(c) for r in slides[1]["rows"] for c in (r[1] if isinstance(r[1], list) else [r[1]]))
    for t in tags:
        assert t.split(": ")[1] in purpose, t
    sysp = [s for s in slides if s["title"].startswith("System picture")]
    assert [s["figure"] for s in sysp] == ["system.png", "timing_up.png", "timing_down.png"]
    assert any(t.startswith("Bottom line") for t in titles)


# Typed-in numbers the deck code may carry: names that contain a number (the 12 V input, the supply bands of port.py's clock
# sweep) and the 90 % point that defines a rail's ramp and rise; anything else with a unit must be a fact.
LITERAL_NAMES = ("12 V", "+-2 %", "+-5 %", "90 %")
RAIL_NAMES = re.compile(r"\b(?:5V|10V)\b")          # the 5 V and 10 V rails by their net names (1V0, 3V3D carry no unit)
LITERAL = re.compile(r"(?<![\w.+-])[+-]?\d+(?:\.\d+)?\s?(?:ms|us|ns|s|mA|uA|A|mV|V|nF|uF|pF|F|Hz|kHz|MHz|ohm|kohm|k|%|C|W|dB|cases)(?![\w])")


def _string_literals(path):
    """Every string constant of a module (the constant parts of f-strings included), with its line."""
    import ast
    tree = ast.parse(path.read_text())
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.append((node.lineno, node.value))
    return out


def test_the_deck_code_types_in_no_number():
    """The audit (rerun item 6): with the ramp limit changed the build printed '1V8 ramp is -13 % over' and kept '52.0 ms
    against 50 ms'. Every number of the report and deck is a fact of sim/facts.json, formatted in figures.py and the deck
    modules; a number with a unit typed into their text is a defect. Docstrings and comments are not printed."""
    import ast
    bad = []
    for name in ("figures.py", "deck_charts.py", "deck_system.py", "deck_methods.py"):
        path = HERE / name
        tree = ast.parse(path.read_text())
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)
                and isinstance(n.body[0].value, ast.Constant)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
                text = node.value
                for nm in LITERAL_NAMES:
                    text = text.replace(nm, "")
                for m in LITERAL.finditer(RAIL_NAMES.sub("", text)):
                    bad.append(f"{name}:{node.lineno}: {m.group(0)!r} in {node.value[:70]!r}")
    assert not bad, "typed-in numbers (use a fact of sim/facts.json):\n" + "\n".join(bad)


def test_the_literal_search_finds_a_typed_in_number():
    """The search above catches the audit's example and leaves names and formatted facts alone."""
    for s in ("52.0 ms against 50 ms", "C97 at 100 nF", "10 mA proposed", "0.04 to 0.05 V"):
        assert LITERAL.search(s), s
    for s in ("{S['lim_ramp_hi_ms']:.0f} ms", "1V8 and 3V3D", "Figure 24", "p.9", "decision 3", "R15 and R309"):
        assert not LITERAL.search(s), s


def test_the_report_text_has_every_fact_it_quotes():
    facts = json.loads((HERE / "build" / "facts.json").read_text()) if (HERE / "build" / "facts.json").is_file() else None
    if facts is None:
        pytest.skip("build/facts.json is written by the report build")
    text = (HERE / "writeup.md").read_text()
    used = set(re.findall(r"\{\{fact:(\w+)\}\}", text))
    assert used and used <= set(facts), sorted(used - set(facts))
    # the headline numbers follow the stored runs (sim/facts.json, verdicts.py --facts): the 1V8 slow end and its excess over
    # 50 ms, and the typical 90 % time by hand (42.9 ms, which the audit did not move)
    sf = json.loads((HERE / "sim" / "facts.json").read_text())
    # one value per quantity (audit review fix): the report quotes the survey's 1V8 ramp at the parts' rated temperature
    # (59.2 ms, 18 % over); the 48-case set's 60.8 ms exists only on the local-worst board, above the dividers' rating
    hi = json.loads((HERE / "sim" / "survey.json").read_text())["rows"]["t7_1v8"]["worst"]
    assert facts["ramp_1v8_hi"] == "%.1f" % hi and facts["ramp_1v8_over_pct"] == "%.0f" % (100 * (hi / 50.0 - 1))
    assert facts["ramp_1v8_hi"] == "59.2" and facts["ramp_1v8_over_pct"] == "18"
    assert facts["ramp_1v8_lw"] == "%.1f" % sf["ramp_1v8_none_hi_ms"]["value"] == "60.8"     # the labelled above-rating figure
    assert facts["t90_hand_typ"] == "%.1f" % sf["u23_t90_typ_ms"]["value"] == "42.9"


def test_findings_p3_confirmed_and_new_rows_and_options_each_have_a_result():
    reg = (ROOT / "analysis" / "30_requirements" / "findings_register.yaml").read_text()
    import yaml
    by = {f["id"]: f for f in yaml.safe_load(reg)["findings"]}
    sf = json.loads((HERE / "sim" / "facts.json").read_text())
    hi = "%.1f ms" % sf["ramp_1v8_none_hi_ms"]["value"]
    sv = json.loads((HERE / "sim" / "survey.json").read_text())["rows"]["t7_1v8"]
    head = "%.1f ms" % sv["worst"]
    ev = by["P3"]["evidence"]
    # the headline (rated temperature) once; the local-worst 60.8 ms only as a labelled clause
    assert by["P3"]["status"] == "confirmed" and head == "59.2 ms" and head in ev and hi == "60.8 ms"
    assert ev.count(hi) == 1 and ("only on the local-worst board" in ev.split(hi)[0][-200:] or "local-worst" in ev.split(hi)[1][:120])
    assert "%.0f %% over" % (100 * (sv["worst"] / 50.0 - 1)) in ev and "22 %" not in ev and "22 %" not in by["P3"]["options"]
    assert "52.0" not in by["P3"]["evidence"].split("first pass")[0]          # the old end is quoted only as the first pass's
    assert "%.3f to %.3f ms" % (sf["ramp_3v3d_none_lo_ms"]["value"], sf["ramp_3v3d_none_hi_ms"]["value"]) in by["P23"]["evidence"]
    assert "0.08 to 0.25 ms" not in by["P23"]["what"]
    for opt in ("C97 at 100 nF", "C96 and C99 at 100 nF"):
        assert opt in by["P3"]["evidence"] or opt.replace(" at 100 nF", "") in by["P3"]["evidence"]
    assert {"P23", "P24", "P25"} <= set(by)
    assert "docs/findings.md" and (ROOT / "docs" / "findings.md").read_text().count("| P3 |") >= 1


def test_the_correction_note_lists_each_statement_with_old_and_new_value():
    text = (ROOT / "docs" / "board-changes.md").read_text()
    assert "## Correction note, 2026-12-09 (ana-02)" in text
    note = text.split("## Correction note, 2026-12-09 (ana-02)", 1)[1]
    rows = [ln for ln in note.splitlines() if ln.startswith("| ") and not ln.startswith("| Row above") and not ln.startswith("|---")]
    assert len(rows) == 11
    for ln in rows:
        cells = [c.strip() for c in ln.strip("|").split("|")]
        assert len(cells) == 4 and all(cells), ln
    sf = json.loads((HERE / "sim" / "facts.json").read_text())
    ramp = "%.1f to %.1f ms" % (sf["ramp_1v8_none_lo_ms"]["value"], sf["ramp_1v8_none_hi_ms"]["value"])
    t90 = "%.1f to %.1f ms" % (sf["t90_3v3d_none_lo_ms"]["value"], sf["t90_3v3d_none_hi_ms"]["value"])
    r3 = "%.3f to %.3f ms" % (sf["ramp_3v3d_none_lo_ms"]["value"], sf["ramp_3v3d_none_hi_ms"]["value"])
    assert "0.10 to 0.30 ms" in note and ramp == "11.2 to 60.8 ms" and ramp in note and t90 in note and r3 in note
    # the first pass's numbers appear only in the sentence that says the audit corrected them, never in a "Now" cell
    now = [ln.strip("|").split("|")[3] for ln in rows]
    assert not any(old in c for c in now for old in ("35.0 to 52.0", "0.08 to 0.25", "27 to 133"))
    # the rows named in the note are rows of the part-changes table
    table = text.split("## Part changes", 1)[1].split("## Correction note", 1)[0]
    for ref in ("U24, U23 enables from 3V0", "U50 and U51", "D8, D9", "R15, R997"):
        assert ref.split(",")[0] in table, ref


def test_the_runbook_is_in_the_manual_and_the_old_power_up_analyses_are_retired():
    import yaml
    manual = (ROOT / "MANUAL.md").read_text()
    assert "`analysis/32_sequencing`" in manual and "analysis/32_sequencing/README.md" in manual
    deck15 = yaml.safe_load((ROOT / "analysis" / "15_rx1_powerup" / "deck.yaml").read_text())
    assert deck15["archive"] is True and deck15["fallback"] is True
    assert "analysis/32_sequencing" in (ROOT / "analysis" / "15_rx1_powerup" / "README.md").read_text()
    assert "analysis/32_sequencing" in (ROOT / "analysis" / "20_adc_2rx_apply" / "README.md").read_text()


def test_the_timing_diagram_traces_are_the_stored_cases():
    """sim/traces.json (traces.py, the deck's timing diagram) holds the waveforms of cases the corner set already summarises:
    as built from sim/powerup.json main, with all three fixes from sim/port.json all. The analog and control pins' largest
    excess over VDD + 0.3 V in each 10 ms window equals the stored figure wherever that is over the limit, the clock pin's (a
    40 MHz edge sampled every 25 us) never exceeds it, and 1V8 reaches 90 % when the stored case says."""
    tr = json.loads((HERE / "sim" / "traces.json").read_text())["cases"]
    pu = json.loads((HERE / "sim" / "powerup.json").read_text())["sets"]["main"]
    port = json.loads((HERE / "sim" / "port.json").read_text())["sets"]["all"]
    assert len(tr) == 6 and {k.rsplit("_", 1)[1] for k in tr} == {"none", "all"}
    for name, c in tr.items():
        s = pu[name] if name.endswith("_none") else port[name]
        for w in ("up", "down"):
            x = c[w]
            for pin in ("ainpa", "oea", "clka"):
                over = max(a - b for a, b in zip(x[pin], x["v3v0"])) - 0.3
                if s[w][pin]["over_v"] > 0:         # every peak over the limit falls in the window drawn
                    if pin == "clka":
                        assert over <= s[w][pin]["over_v"] + 0.01, (name, w, pin)
                    else:
                        assert abs(over - s[w][pin]["over_v"]) < 0.01, (name, w, pin, over)
        r = c["rails"]
        t90 = next(t for t, v in zip(r["t_ms"], r["v1v8"]) if v >= 0.9 * 1.8)
        assert abs(t90 - s["t_up90_ms"]["1V8"]) < 0.3, (name, t90)


def test_order_is_counted_only_where_the_rails_came_up():
    """The power-up order is counted over the cases where every FPGA rail reached 90 % (a case where 3V3D never comes up
    neither holds nor breaks it), and each removal pair over the cases where both rails came up: a rail that was never up has
    no fall (its stored 10 % time is the removal instant), so its fall facts are empty. Counted again here from powerup.json."""
    sf = {k: v["value"] for k, v in json.loads((HERE / "sim" / "facts.json").read_text()).items()}
    pu = json.loads((HERE / "sim" / "powerup.json").read_text())
    rails = ("1V0", "1V8", "3V3D")
    for fix in ("none", "chosen"):
        sub = [s for t, s in pu["sets"]["main"].items() if t.endswith("_" + fix)]
        up = [s for s in sub if all(s["t_up90_ms"][k] is not None for k in rails)]
        assert sf["n_all_up_%s" % fix] == len(up) == len(sub) - sf["never_up_%s" % fix]
        assert sf["order_up_ok_%s" % fix] == sum(1 for s in up if s["t_up90_ms"]["1V0"] < s["t_up90_ms"]["1V8"] < s["t_up90_ms"]["3V3D"])
        both = [s for s in sub if s["t_up90_ms"]["3V3D"] is not None]
        assert sf["n_both_up_3v3d_1v0_%s" % fix] == len(both)
        assert sf["n_off_3v3d_after_1v0_%s" % fix] == sum(1 for s in both if s["t_fall10_ms"]["3V3D"] > s["t_fall10_ms"]["1V0"])
        assert sf["n_off_1v8_after_1v0_%s" % fix] == sum(1 for s in sub if s["t_fall10_ms"]["1V8"] > s["t_fall10_ms"]["1V0"])
    assert sf["never_up_none"] > 0 and sf["n_all_up_none"] < sf["n_cases_main"]       # the case the counts exist for
    # x_vfmin: 3V3D never came up, so no fall time is stated for it (it would be the removal instant, T_OFF)
    assert sf["vfmin_u17s_u18s_ldos_t90_3v3d_ms"] is None and sf["vfmin_u17s_u18s_ldos_fall10_3v3d_ms"] is None
    # the register and the deck state the count over the cases where every rail came up, never "all 48"
    reg = (ROOT / "analysis" / "30_requirements" / "findings_register.yaml").read_text()
    p25 = reg.split("- id: P25", 1)[1].split("- id: P26", 1)[0]
    assert "%d of the %d cases where every rail came up" % (sf["order_up_ok_none"], sf["n_all_up_none"]) in p25
    assert "in all 48 cases" not in p25 and "holds in all" not in p25
    deck = (HERE / "deck.yaml").read_text()
    assert "3V3D in every case" not in deck and "of %d cases, with and without" % sf["n_cases_main"] not in deck


def test_the_deck_quotes_figure_23_typical_and_the_largest_agreement_difference():
    """The LD39200 start-up the tree uses is Figure 23's typical time at every corner (powerup.LD_T90_MS), so no start-up
    corners are quoted; the tree's agreement with the analytic engine is the largest absolute difference."""
    import yaml
    sf = {k: v["value"] for k, v in json.loads((HERE / "sim" / "facts.json").read_text()).items()}
    assert "ld_t90_fast_ms" not in sf and "ld_t90_slow_ms" not in sf
    assert abs(sf["ld_t90_tree_ms"] - sf["ld_fig23_t90_ms"]) < 1e-9
    for f in ("figures.py", "deck_methods.py", "verdicts.py"):
        assert "T90_LD_MS[" not in (HERE / f).read_text(), f
    slides = yaml.safe_load((HERE / "deck.yaml").read_text())["slides"]
    text = json.dumps(slides)
    assert "start-up %.2f ms to 90 %%" % sf["ld_t90_tree_ms"] in text and "no spread published" in text
    worst = max(abs(sf["agree_t90_%s_ms" % r]) for r in ("1v0", "1v8", "3v3d"))
    assert "within %.2f ms" % worst in text
