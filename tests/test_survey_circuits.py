"""ana-01 audit (survey stage 1): the LTspice circuits of the power survey (analysis/31_power/survey_circuits.py) and the
numbers of sim/survey.json.

- the committed .cir / .asc / .asy files are what the generator writes, every schematic is drawn with wires and describes the
  same circuit as its netlist (read back from its geometry);
- the values in the circuits are the netlist's (refdes, divider resistors, inductors) and the sheets' constants;
- the LMR51420 loop gain, written here a second way (Ridley's simplified peak-current-mode model, not the averaged model of
  survey_circuits.py), gives the phase margin LTspice gives, on the sheet's own design first and then on the board;
- LTspice agrees with the analytic loop gain of every loop circuit;
- the headline rows are recomputed here from netlist values and datasheet constants typed in this file.
"""
import cmath
import importlib
import json
import math
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "31_power"
SIM = HERE / "sim"

# datasheet constants, typed here (not read from the model)
VFB = (0.591, 0.600, 0.609)          # ti-lmr51420-datasheet p5, VFB min / typ / max
TON_MIN_NS = 70.0                    # ti-lmr51420-datasheet p5, tON_MIN
FSW_Y = (0.95e6, 1.1e6, 1.25e6)      # ti-lmr51420-datasheet p5, fSW2(CCM)
LD_VDO_MAX, LD_IOUT_MAX = 0.250, 2.0  # st-ld39200-datasheet p6, dropout at 2 A
LD_VADJ = 0.5                        # st-ld39200-datasheet p6
ISAT_33UH = 3.53                     # coilank-aps-series-datasheet p6, APS0650M330A


@pytest.fixture(scope="module")
def mods():
    names = ("netlist", "limits", "bucks", "loads", "currents", "consumers", "vccint", "input12v", "datasheet", "hotplug_circuit",
             "survey_spice", "survey_circuits", "survey")
    saved = {n: sys.modules.pop(n) for n in names if n in sys.modules}
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        sc = importlib.import_module("survey_circuits")
        sp = importlib.import_module("survey_spice")
        nl = importlib.import_module("netlist").read()
    finally:
        sys.path.remove(str(HERE))
        sys.path.remove(str(ROOT / "tools"))
    yield sc, sp, nl
    for n in names:
        sys.modules.pop(n, None)
    sys.modules.update(saved)


def _j(name):
    return json.loads((SIM / name).read_text())


def test_the_committed_files_are_what_the_generator_writes(mods):
    sc, _, _ = mods
    files = sc.files()
    assert len([f for f in files if f.endswith(".cir")]) >= 20
    for fn, text in files.items():
        assert (SIM / fn).read_text() == text, fn


def test_every_schematic_has_wires_and_is_its_netlist(mods):
    sc, sp, _ = mods
    syms = {p.stem: p.read_text() for p in SIM.glob("sv_*.asy")}
    for cir in sorted(SIM.glob("sv_*.cir")):
        asc = cir.with_suffix(".asc").read_text()
        assert asc.count("\nWIRE ") >= 4, cir.name
        assert sp.same_circuit(cir.read_text(), asc, syms) == [], cir.name


def test_the_board_refdes_and_values_are_the_netlists(mods):
    sc, _, nl = mods
    val = lambda r: nl.comps[r]["value"].split()[0]  # noqa: E731
    for ref, b in sc.BUCKS.items():
        step = (SIM / f"sv_buck_{ref.lower()}_step.cir").read_text()
        for r, par in ((b["rt"], "rtp"), (b["rb"], "rbp")):
            ohm = float(re.sub(r"[kK]$", "", val(r))) * (1e3 if val(r)[-1] in "kK" else 1)
            assert re.search(rf"^{r} \S+ \S+ {{{par}}}", step, re.M), (ref, r)
            m = re.search(rf"^\.param {par}=(\S+)", step, re.M)
            assert m and math.isclose(float(m.group(1)), ohm, rel_tol=1e-6), (ref, r)
        assert val(b["l"]).startswith("33u")
        assert re.search(rf"^{b['l']} \S+ \S+ {{lp}}", step, re.M) and "lp=table(case,1,3.3e-05" in step, ref
    for ref, d in sc.LDOS.items():
        if not d.get("rt"):
            continue
        txt = (SIM / f"sv_ldo_{ref.lower()}_step.cir").read_text()
        for r in (d["rt"], d["rb"]):
            v = val(r)
            ohm = float(v.rstrip("kK")) * (1e3 if v[-1] in "kK" else 1)
            m = re.search(rf"^{r} \S+ \S+ (\S+)", txt, re.M)
            assert m and math.isclose(float(m.group(1)), ohm, rel_tol=1e-6), (ref, r)
    board = (SIM / "sv_board_12v.cir").read_text()
    for c in ("C64", "C70", "C71", "C60", "C61", "C62", "C89"):
        assert re.search(rf"^{c} ", board, re.M) and c in nl.comps
    assert "XFB11 con n12" in board


def _ridley_pm(p, comp):
    """Phase margin of Ridley's simplified peak-current-mode loop gain (written here, independent of survey_circuits.buck_T)."""
    ts, d = 1 / p["fsw"], p["vo"] / p["vin"]
    sn = (p["vin"] - p["vo"]) / p["l"]
    mc = 1 + p["ks"] * p["se_ref"] / sn
    r, c = p["rload"], p["cout"]
    wp = 1 / (c * r) + ts / (p["l"] * c) * (mc * (1 - d) - 0.5)
    wn, q = math.pi / ts, 1 / (math.pi * (mc * (1 - d) - 0.5))
    k = (r / comp["ri"]) / (1 + r * ts / p["l"] * (mc * (1 - d) - 0.5))
    beta = p["rfbb"] / (p["rfbt"] + p["rfbb"])

    def t(f):
        s = 2j * math.pi * f
        gvc = k * (1 + s * c * p["esr"]) / (1 + s / wp) / (1 + s / (wn * q) + (s / wn) ** 2)
        zc = 1 / (1 / comp["ro"] + 1 / (comp["rc"] + 1 / (s * comp["cc"])) + s * comp["cp"])
        return comp["gm"] * beta * zc * gvc

    f = 10.0
    while f < 5e6:
        if abs(t(f)) < 1:
            ph = math.degrees(cmath.phase(t(f)))       # (-180, 180]: a positive value here is a phase past -180
            return 180 + ph if ph <= 0 else ph - 180
        f *= 1.01
    return None


def test_a_second_loop_model_gives_the_phase_margin_ltspice_gives(mods):
    sc, _, _ = mods
    comp = _j("survey_fit.json")["buck"]["comp"]
    lt = _j("survey_ltspice.json")["circuits"]
    anchor = lt["sv_buck_anchor_loop"]
    pm_r = _ridley_pm(sc.anchor_case(), comp)
    assert abs(pm_r - anchor["steps"][0]["pm_deg"]) < 8, (pm_r, anchor["steps"][0]["pm_deg"])
    # On the board the 33 uH inductors make the ramp four times the inductor's down-slope (mc about 4): the current loop is
    # then weak, the output filter's two poles come back, and the simplified model's one pole flatters the margin. The two
    # models bracket the margin; the survey row carries their difference as its uncertainty (sim/survey.json).
    for ref in sc.BUCKS:
        r = lt[f"sv_buck_{ref.lower()}_loop"]
        p = r["cases"][0]
        diff = _ridley_pm(p, comp) - r["steps"][0]["pm_deg"]
        assert 0 <= diff < 20, (ref, diff)
        assert math.isclose(_j("survey.json")["rows"][f"{ref.lower()}_loop"]["unc"], diff, abs_tol=0.5), ref
        assert _ridley_pm(p, comp) < 45, ref        # under the 45 deg rule by either model (P18)


def test_ltspice_agrees_with_the_analytic_loop_of_every_loop_circuit():
    lt = _j("survey_ltspice.json")["circuits"]
    loops = {k: v for k, v in lt.items() if k.endswith("_loop")}
    assert len(loops) == 11
    for name, r in loops.items():
        assert not r.get("error"), name
        assert r["agreement_pm_deg"] is not None and r["agreement_pm_deg"] < 3.0, (name, r["agreement_pm_deg"])


def test_the_buck_model_reproduces_the_sheets_load_step_first():
    """Figure 9-6 of ti-lmr51420-datasheet (p20), read: 236 mV over, 226 mV under, 44 us recovery (+-20 mV, +-15 us); the
    fitted model and LTspice running it on the sheet's design both land inside the reading error."""
    m = _j("survey_fit.json")["buck"]["observed"]
    assert abs(m["over_mv"] - 236) <= 20 and abs(m["under_mv"] - 226) <= 20 and abs(m["recover_us"] - 44) <= 15
    st = _j("survey_ltspice.json")["circuits"]["sv_buck_anchor_step"]["steps"][0]
    assert abs(st["dev1_abs_mv"] - 236) <= 25 and abs(st["dev2_abs_mv"] - 226) <= 25


def test_u17_on_time_from_the_divider_and_the_sheet(mods):
    _, _, nl = mods
    rt, rb = 68e3, 100e3                       # R32, R33 of the netlist
    assert nl.comps["R32"]["value"].startswith("68k") and nl.comps["R33"]["value"].startswith("100k")
    vo_typ = VFB[1] * (1 + rt / rb)
    vo_min = VFB[0] * (1 + rt * 0.99 / (rb * 1.01))
    ton_typ = vo_typ / (12.0 * FSW_Y[1]) * 1e9
    ton_worst = vo_min / (12.6 * FSW_Y[2]) * 1e9
    row = _j("survey.json")["rows"]["u17_ontime"]
    assert math.isclose(row["typ"], ton_typ, rel_tol=0.01)
    assert abs(row["worst"] - ton_worst) / ton_worst < 0.02     # the model adds the divider's temperature drift
    assert row["worst"] < TON_MIN_NS < row["typ"]               # P1: under the minimum at the worst case


def test_regulator_headroom_is_the_fixed_dropout_of_the_record(mods):
    # ana-01 audit: the survey's headroom is the record's (regulators.py): the sheet's fixed maximum dropout (250 mV for the
    # LD39200, p6) at every load, not scaled to zero with the load (the ana-12 rule); one number per regulator
    _, _, nl = mods
    regs = _j("regulators.json")["regulators"]
    rows = _j("survey.json")["rows"]
    # U22: the set point from R43, R44 of the netlist and the sheet's VADJ
    assert math.isclose(LD_VADJ * (1 + 18e3 / 2e3), regs["U22"]["vout_v"]["typ"], rel_tol=1e-6)
    assert nl.comps["R43"]["value"].startswith("18k") and nl.comps["R44"]["value"].startswith("2k")
    for ref in ("U22", "U23", "U24", "U25"):
        c = regs[ref]["headroom"]["cases"]["local_worst"]
        assert c["vdo_v"] == LD_VDO_MAX
        assert math.isclose(rows[f"{ref.lower()}_headroom"]["lim"], c["vout_v"] + LD_VDO_MAX, rel_tol=1e-6), ref
        assert math.isclose(rows[f"{ref.lower()}_headroom"]["margin_mv"], c["margin_v"] * 1e3, abs_tol=0.01), ref
        assert math.isclose(c["margin_v"], c["vin_v"] - c["vout_v"] - LD_VDO_MAX, abs_tol=1e-9), ref
    assert rows["u22_headroom"]["margin_mv"] < 0                # P10 at the worst case


def test_inductor_peak_is_inside_saturation():
    rows = _j("survey.json")["rows"]
    for l in ("l5", "l6", "l7"):
        assert rows[f"{l}_peak"]["lim"] == ISAT_33UH and rows[f"{l}_peak"]["worst"] < ISAT_33UH


def test_hot_plug_peak_is_bounded_by_the_lossless_charge_balance():
    """Energy balance of a lossless cable into C64 alone (the jack node), with the capacitance falling with voltage (the
    charge table of input12v.py): the bound input12v.py states. The bead, the rest of the rail and the cable's resistance
    only take energy out, so every LTspice case is under it, the least resistance nearest, and over the 24 V jack rating
    at the central cable (P22)."""
    rows = _j("survey.json")["rows"]
    bound = _j("input12v.json")["summary"]["hot_plug"]["bound_v"]
    assert rows["con2"]["typ"] <= rows["con2"]["worst"] <= bound
    assert rows["con2"]["worst"] > 0.9 * bound
    assert rows["con2"]["typ"] > 24.0
