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
    import asc_draw  # tools/asc_draw.py: the shared drawer's reader and comparison (ana-01 audit review)
    sc, sp, _ = mods
    syms = sp.symbols_of(SIM)
    for cir in sorted(SIM.glob("sv_*.cir")):
        asc = cir.with_suffix(".asc").read_text()
        els, dirs, info = asc_draw.read_asc(asc, syms)
        assert info["wires"] >= 4, cir.name
        assert asc_draw.check_files(asc, cir.read_text(), syms) == [], cir.name
        assert asc_draw.layout_problems(asc, syms) == [], cir.name
        # labelled only where needed: some nets are joined by wires alone (no label), every net an expression or a
        # directive names by V(...) is labelled (LTspice resolves it by name)
        flagged = {line.split()[3] for line in asc.splitlines() if line.startswith("FLAG ")}
        assert info["unnamed"], cir.name
        assert sp.named_nets(sc.all_descs()[cir.stem]) <= flagged, cir.name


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
    return _ridley_cross(p, comp)[1]


def _ridley_fc(p, comp):
    return _ridley_cross(p, comp)[0]


def _ridley_cross(p, comp):
    """(crossover Hz, phase margin deg) of the loop gain: modulator Gvc = (R / Ri) / (1 + R Ts / L (Mc (1 - D) - 0.5)) x
    (1 + s C ESR) / (1 + s / wp) / (1 + s / (wn Q) + s^2 / wn^2), with wp = 1 / (C R) + Ts / (L C) (Mc (1 - D) - 0.5),
    wn = pi / Ts, Q = 1 / (pi (Mc (1 - D) - 0.5)), Mc = 1 + Se / Sn (Ridley 1991); times the divider and the
    transconductance amplifier with its network."""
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
            return f, (180 + ph if ph <= 0 else ph - 180)
        f *= 1.01
    return None, None


def _typ_case_from_the_circuit_file(ref, nl):
    """The typical case (step 1) of a loop circuit, read from the committed .cir text that LTspice runs and cross-checked
    here against the netlist (L, divider) and the sheet (fSW typical 1.1 MHz, Vfb 0.600 V): not from the model's json."""
    txt = (SIM / f"sv_buck_{ref.lower()}_loop.cir").read_text()
    first = lambda name: float(re.search(rf"^\.param {name}=table\(case,1,(\S+?),", txt, re.M).group(1))  # noqa: E731
    one = lambda name: float(re.search(rf"^\.param {name}=(\S+)", txt, re.M).group(1))  # noqa: E731
    val = lambda r: nl.comps[r]["value"].split()[0]  # noqa: E731
    ohm = lambda s: float(s.rstrip("kK")) * (1e3 if s[-1] in "kK" else 1.0)  # noqa: E731
    rt, rb = {"U17": ("R32", "R33"), "U18": ("R34", "R35"), "U19": ("R36", "R37")}[ref]
    p = dict(vin=first("vinp"), vo=one("vop"), l=first("lp"), cout=first("coutp"), fsw=first("fswp"), ks=first("ksp"),
             se_ref=one("serefp"), rfbt=one("rtp"), rfbb=one("rbp"), esr=one("esrp"), rload=one("rldp"))
    assert p["rfbt"] == ohm(val(rt)) and p["rfbb"] == ohm(val(rb))                       # the netlist's dividers
    assert p["vo"] == pytest.approx(VFB[1] * (1 + p["rfbt"] / p["rfbb"]), rel=1e-3)      # Vout = Vfb (1 + Rt / Rb)
    assert p["l"] == pytest.approx(33e-6) and p["fsw"] == FSW_Y[1] and p["vin"] == 12.0
    return p


def test_a_second_loop_model_gives_the_phase_margin_ltspice_gives(mods):
    """A phase margin by a second method. The sheet gives no loop equations (the LMR51420 is internally compensated; the
    only loop figures are Table 9-1 / 9-2 L and C pairs and Figure 9-6), so the second method is Ridley's published
    peak-current-mode modulator typed in this file (_ridley_pm) with the board's own values from the netlist and the sheet.
    The error-amplifier network is the fit to Figure 9-6 (a placeholder: sim/survey_fit.json), the same in both methods,
    and the ramp is the assumed 0.75 of the sheet's Table 9-1 ramp. LTspice runs the averaged model (survey_circuits.buck_T);
    Ridley's simplified model is the other bracket. The test checks that the two agree on the sheet's own design first and
    differ on the board by the survey's stated uncertainty, which it recomputes; it does not say whether either passes."""
    sc, _, nl = mods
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
        p = _typ_case_from_the_circuit_file(ref, nl)
        pm_hand = _ridley_pm(p, comp)
        diff = pm_hand - r["steps"][0]["pm_deg"]
        assert 0 <= diff < 20, (ref, diff)
        assert math.isclose(_j("survey.json")["rows"][f"{ref.lower()}_loop"]["unc"], diff, abs_tol=0.5), ref
        # the hand model's crossover (|T| = 1) is where LTspice's is, to the modulator's difference (15 %)
        assert _ridley_fc(p, comp) == pytest.approx(r["steps"][0]["fc_hz"], rel=0.15), ref
        # and the survey row's typical margin is LTspice's, the lower of the two by the stated uncertainty
        assert _j("survey.json")["rows"][f"{ref.lower()}_loop"]["typ"] == pytest.approx(pm_hand - diff, abs=0.01), ref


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
    assert row["lim"] == TON_MIN_NS                              # the sheet's tON_MIN; the verdict is the coverage row's, not pinned here


def _divider_dt(*refs):
    """Largest temperature step from 25 C over both ends of the parts `refs` (local_temperature.csv: the 0 C cold end and the
    hot end clamped at the resistors' rated 155 C, dk-0402wgf6802tce p5)."""
    import csv
    with (HERE / "local_temperature.csv").open() as f:
        loc = {r["refdes"]: r for r in csv.DictReader(f)}
    return max(max(abs(float(loc[r]["t_local_min_c"]) - 25.0), abs(min(float(loc[r]["t_local_max_c"]), 155.0) - 25.0)) for r in refs)


def _div_out(top, bot, vref, sign, dt, tol_ref=0.0, ifb=0.0):
    """Output of a feedback divider at a corner: Vref +- tol_ref, the resistors +-1 % with 100 ppm/C over dt kelvin from 25 C
    (dk-0402wgf6802tce p5-6), the feedback-pin current through the top resistor."""
    rt = top * (1 + sign * 0.01) * (1 + sign * 100e-6 * dt)
    rb = bot * (1 - sign * 0.01) * (1 - sign * 100e-6 * dt)
    return vref * (1 + sign * tol_ref) * (1 + rt / rb) + sign * ifb * rt


def test_regulator_headroom_by_hand_from_the_netlist_and_the_sheets(mods):
    """Headroom = Vin_min - Vout_max - Vdo at the worst corner with the local temperature of the worst-case board (the
    survey row's definition), worked here with the netlist's dividers and the sheets' constants. U24 (LD39200 adjustable,
    from the 3V8 buck, p4 and p6: VADJ 0.5 V +-2 %, dropout 250 mV at the rated current) and U21 (TPS7A4901 from the 12 V
    through FB11, p6: VFB 1.185 V, +-2.5 %, dropout 600 mV at 150 mA; FB11 0.020 ohm max, TDK p1). Half the buck's output ripple
    (0.25 mV, bucks.json) is the one number taken from the model: it is under the tolerance below. The local temperatures of
    the divider resistors are the temperature audit's (local_temperature.csv)."""
    _, _, nl = mods
    rows = _j("survey.json")["rows"]
    val = lambda r: nl.comps[r]["value"].split()[0].lower()  # noqa: E731
    ohm = lambda s: float(s.rstrip("kK")) * (1e3 if s[-1] in "kK" else 1.0)  # noqa: E731
    # U24: the 3V8 buck (R34 100k / R35 18.7k, Vfb min 0.591) feeds it; its divider R47 18.7k / R48 3.3k
    assert (val("R34"), val("R35"), val("R47"), val("R48")) == ("100k", "18.7k", "18.7k", "3.3k")
    vin = _div_out(ohm(val("R34")), ohm(val("R35")), VFB[0], -1, _divider_dt("R34", "R35")) - 0.25e-3
    vmax = _div_out(ohm(val("R47")), ohm(val("R48")), LD_VADJ, +1, _divider_dt("R47", "R48"), tol_ref=0.02, ifb=100e-9)
    hand = (vin - vmax - LD_VDO_MAX) * 1e3
    assert rows["u24_headroom"]["margin_mv"] == pytest.approx(hand, abs=1.5), (rows["u24_headroom"]["margin_mv"], hand)
    assert rows["u24_headroom"]["lim"] == pytest.approx(vmax + LD_VDO_MAX, abs=1e-4)
    assert rows["u24_headroom"]["worst"] == pytest.approx(vin, abs=1e-3)
    # U21: 12 V at 11.4 V less FB11 (0.020 ohm) at the 12 V current of the lowest supply (loads.json, the hand-summed rail
    # budget: 1.1186 A), the divider R306 150k / R307 20k
    assert (val("R306"), val("R307")) == ("150k", "20k")
    i12 = _j("loads.json")["fb11"]["i12_max_at_min_supply_mA"] / 1000.0
    vin = 11.4 - 0.020 * i12
    vmax = _div_out(ohm(val("R306")), ohm(val("R307")), 1.185, +1, _divider_dt("R306", "R307"), tol_ref=0.025, ifb=100e-9)
    hand = (vin - vmax - 0.600) * 1e3
    assert rows["u21_headroom"]["margin_mv"] == pytest.approx(hand, abs=0.5), (rows["u21_headroom"]["margin_mv"], hand)


def test_inductor_peak_by_hand_from_the_rail_currents_and_the_sheet():
    """Worst peak = the rail's maximum current (loads.json, the hand-summed budget) + half the ripple at the inductor's lowest
    value (33 uH -20 %, APS0650) and the lowest frequency (0.95 MHz, LMR51420 p5), Vout at 12.6 V in; the survey row is that
    number, against the APS0650M330A's Isat (coilank p6)."""
    rows = _j("survey.json")["rows"]
    mx = _j("loads.json")["budget"]["with_floor"]["max"]["rails_mA"]
    for l, rail, (top, bot) in (("l5", "1V0", (68e3, 100e3)), ("l6", "3V8", (100e3, 18.7e3)), ("l7", "5V6", (100e3, 12e3))):
        vo = VFB[1] * (1 + top / bot)
        ripple = vo * (1 - vo / 12.6) / (33e-6 * 0.8 * FSW_Y[0])
        hand = mx[rail] / 1000.0 + ripple / 2
        assert rows[f"{l}_peak"]["worst"] == pytest.approx(hand, rel=0.01), l
        assert rows[f"{l}_peak"]["lim"] == ISAT_33UH


def _bias_curve():
    import csv

    import numpy as np
    rows = list(csv.DictReader(open(HERE / "dcbias_cl21a106.csv")))      # the vendor plot of the CL21A106KAYNNN, read once
    return (np.array([float(x["dc_volts"]) for x in rows]), np.array([float(x["delta_c_percent"]) for x in rows]) / 100)


def _lc_energy_bound(c_curve_uf, c_flat_uf, vin=12.6):
    """Peak voltage of a lossless LC step into a capacitor whose capacitance falls with voltage: the supply's charge Q(v)
    times Vin equals the energy in the capacitors, Vin Q(vp) = integral of v dQ, with dQ = C(v) dv from the vendor curve (held
    at its 25 V value above its end). No L, R or C0 in it: any series resistance, the bead and the cable's R only take
    energy out, so no real peak can pass it. Written here on a fine grid."""
    import numpy as np
    bv, bc = _bias_curve()
    v = np.linspace(0.0, 60.0, 60001)
    c = c_curve_uf * (1 + np.interp(np.minimum(v, 25.0), bv, bc)) + c_flat_uf
    q = np.concatenate(([0.0], np.cumsum((c[1:] + c[:-1]) / 2 * np.diff(v))))
    u = np.concatenate(([0.0], np.cumsum((v[1:] + v[:-1]) / 2 * (q[1:] - q[:-1]))))
    f = vin * q - u
    k = int(np.argmax((v > vin) & (f < 0)))
    return float(v[k - 1] + (v[k] - v[k - 1]) * f[k - 1] / (f[k - 1] - f[k]))


def _ring_hand(vin, l, r, c_curve_uf, c_flat_uf, scale, dt, n=400000):
    """The ring by a second integrator: v and i as the states, C(v) dv/dt = i, L di/dt = Vin - R i - v, semi-implicit Euler,
    the capacitance scale x (curve part x (1 + bias(v)) + flat part); returns the first peak of v."""
    import numpy as np
    bv, bc = _bias_curve()
    v = i = peak = 0.0
    for _ in range(n):
        i += dt * (vin - r * i - v) / l
        v += dt * i / (scale * 1e-6 * (c_curve_uf * (1 + float(np.interp(min(v, 25.0), bv, bc))) + c_flat_uf))
        if v > peak:
            peak = v
        elif v < 0.98 * peak and peak > vin:
            break
    return peak


def test_hot_plug_peaks_by_the_lc_energy_bound_and_a_second_integrator():
    """The whole-network hot plug (sv_hotplug_fb11: 9 cables, FB11 and every 12 V capacitor, charge tables of the vendor curve)
    against two hand calculations: (1) the lossless energy bound of C64 alone for the jack node and of the six 10 uF parts
    plus C89 for the rail, which no real case can pass; (2) the ring of the same circuit with the bead taken open (C64 alone)
    and shorted (all capacitors lumped) by a second integrator, which bracket the central cable (1 uH, 0.1 ohm; the bead is
    neither: it is TDK's small-signal model, and a real bead saturates at the plug-in current)."""
    lt = _j("survey_ltspice.json")["circuits"]["sv_hotplug_fb11"]["meas"]
    rows = _j("survey.json")["rows"]
    bound_jack = _lc_energy_bound(10.0, 0.0)                      # C64 alone: 10 uF at 12 V of the vendor curve
    bound_rail = _lc_energy_bound(60.0, 1.0 / 0.765)              # C60 C61 C62 C64 C70 C71 and C89 (1 uF at the same corner)
    assert bound_jack == pytest.approx(49.3, abs=0.2)
    assert all(v <= bound_jack for v in lt["vpk_con"]) and all(v <= bound_rail for v in lt["vpk_n12"])
    # the least cable resistance is the nearest to the bound; the survey rows are the central and worst cases of the nine
    assert max(lt["vpk_con"]) == pytest.approx(rows["con2"]["worst"], abs=1e-6) and max(lt["vpk_con"]) > 0.9 * bound_jack
    assert rows["con2"]["typ"] == pytest.approx(lt["vpk_con"][4], abs=1e-6)
    corner = 0.9 * 0.85                                            # K tolerance 10 %, X5R class 15 % (as the circuit's tables)
    open_bead = _ring_hand(12.6, 1e-6, 0.1, 10.0, 0.0, corner, 0.5e-9)
    shorted = _ring_hand(12.6, 1e-6, 0.1, 60.0, 1.0, corner, 2e-9)
    assert shorted < lt["vpk_con"][4] < open_bead and shorted < lt["vpk_n12"][4] < open_bead, (shorted, open_bead)
    # the bead's own effect, with its rail capacitors behind it, is to take the jack node below the bead-open ring
    assert lt["vpk_con"][4] == pytest.approx(open_bead, rel=0.15)


def test_12v_node_ripple_by_charge_balance():
    """The three bucks switching in phase on the one 12 V node (sv_board_12v step 1: no trace inductance), ripple by charge
    balance written here: each buck draws its load current in a pulse of width D T from the node (D = (Vout + I (RDS(on) +
    DCR)) / Vin, RDS(on) 95 mohm typ and DCR 0.178 ohm from the sheets), the pulses start together, and the capacitors
    (five 10 uF at the derated 1.88 uF plus C89 1 uF = 10.4 uF, the DC-bias curve at 12 V) supply the difference to their
    mean: the peak-to-peak of the integral of (mean - demand) / C over one period. ESR (5 mohm) and the trace are left out,
    which is why the survey's step 2 (0.7 nH/mm) is higher; the hand value is within 3 % of LTspice's step 1."""
    import numpy as np
    bv, bc = _bias_curve()
    c_each = 10e-6 * (1 + float(np.interp(12.0, bv, bc)))                  # the vendor curve at 12 V: 1.88 uF
    c_tot = 5 * c_each + 1e-6
    typ = _j("loads.json")["budget"]["with_floor"]["typ"]["rails_mA"]       # the rail currents of the hand-summed budget
    rails = []
    for rail, (top, bot) in (("1V0", (68e3, 100e3)), ("3V8", (100e3, 18.7e3)), ("5V6", (100e3, 12e3))):
        i = typ[rail] / 1000.0
        vo = VFB[1] * (1 + top / bot)
        rails.append((i, (vo + i * (0.095 + 0.178)) / 12.0))
    n, ts = 200000, 1 / FSW_Y[1]
    t = (np.arange(n) + 0.5) / n * ts
    demand = sum(np.where(t < d * ts, i, 0.0) for i, d in rails)
    v = np.cumsum(demand.mean() - demand) * ts / n / c_tot
    hand_mv = float((v.max() - v.min()) * 1e3)
    sim = _j("survey_ltspice.json")["circuits"]["sv_board_12v"]["meas"]["rip_n12"]
    assert hand_mv == pytest.approx(sim[0] * 1e3, rel=0.03), (hand_mv, sim)
    assert _j("survey.json")["rows"]["ripple_12v"]["typ"] == pytest.approx(sim[0] * 1e3, abs=1e-3)


def test_ldo_capacitor_rows_judge_the_worse_of_window_and_loop():
    """ana-01 audit review S1, S4: an LP5907 / TPS7A4901 output-capacitor row judges the worse of the sheet's capacitance window
    (a limit) and the loop's phase margin (against the 45 deg reference); today the window is the worse for all three, so the
    row judges the window, and the loop must sit at or above the reference (else the row would have to change). The LD39200 rows
    are not evaluated: the fit scores ST's own stable 10 uF / 5 mohm case under 45 deg, so it cannot decide."""
    import yaml  # noqa: PLC0415
    rows = {r["id"]: r for r in yaml.safe_load((HERE / "coverage.yaml").read_text())["rows"]}
    sv = _j("survey.json")
    for rid, ref in (("caps_3v0", "u20"), ("caps_adc_3v0", "u39"), ("caps_10v", "u21")):
        r, cap, loop = rows[rid], sv["rows"][ref + "_cap"], sv["rows"][ref + "_loop"]
        assert r["unit"] == "uF" and ref + "_cap" in r["result"]["worst"]["data"], rid
        assert loop["worst"] >= sv["pm_rule_deg"] - 2.0, (rid, loop["worst"])      # the loop is not the worse (U21 46.5 deg)
        m = min(cap["c_min"] - cap["lo"], cap["hi"] - cap["c_max"])
        assert cap["worst"] == (cap["c_min"] if cap["c_min"] - cap["lo"] < cap["hi"] - cap["c_max"] else cap["c_max"])
        assert m / (cap["hi"] - cap["lo"]) < 0.10, rid                              # Marginal or Gap: never better than the loop
    assert _j("survey_fit.json")["ld39200"]["pm_check20_deg"] < sv["pm_rule_deg"]
    for rid in ("caps_5v", "caps_1v8", "caps_3v3a", "caps_3v3d"):
        assert rows[rid]["method"] == "not evaluated" and rows[rid]["finding"] == "P36", rid


def test_survey_has_a_junction_row_for_every_hot_part():
    """ana-01 audit review S4: sim/survey.json carries the junction of each of the 13 hot parts of thermal.py, clamped at the
    model's 175 C range with the flag set, and the cooling each needs."""
    th, sv = _j("thermal.json"), _j("survey.json")["rows"]
    assert len(th["parts"]) == 13
    for ref in th["parts"]:
        r = sv["tj_" + ref.lower()]
        t = th["cases"]["worst"]["by_ambient"]["required"][ref]["tj_c"]
        assert r["worst"] == pytest.approx(min(t, 175.0)) and r["worst_above_range"] == (t > 175.0), ref
        assert r["h_required_wm2k"] == th["cooling"][ref]["h_required"]


# ---- load-step settling and the worst corner of the jack ripple (ana-01 audit) ------------------------------------------
def _ring(t, t1, t2, level, amp, tau, f):
    """A load step at t1 that rings: level + amp exp(-(t - t1)/tau) sin(2 pi f (t - t1)) until t2 (tau None: a sustained ring)."""
    import numpy as np
    env = np.ones_like(t) if tau is None else np.exp(-(t - t1) / tau)
    return np.where((t >= t1) & (t < t2), level + amp * env * np.sin(2 * math.pi * f * (t - t1)), level)


def test_the_settling_test_tells_a_decaying_ring_from_a_limit_cycle(mods):
    """survey_ltspice.settling: the swing of the last quarter of the hold against the first quarter's. A ring with a 100 us
    time constant is gone by the end of a 1 ms hold; one with 1 ms time constant (a 1.5 deg margin) and a sustained one are not."""
    import numpy as np
    sys.path.insert(0, str(HERE))
    import survey_ltspice as SL
    t = np.linspace(0, 6.9e-3, 40000)
    t1, t2 = 5.5e-3, 6.5e-3
    quick = SL.settling(t, _ring(t, t1, t2, 3.8, 0.2, 100e-6, 14e3), t1, t2)
    slow = SL.settling(t, _ring(t, t1, t2, 3.8, 0.2, 1e-3, 14e3), t1, t2)
    cycle = SL.settling(t, _ring(t, t1, t2, 3.8, 0.2, None, 14e3), t1, t2)
    flat = SL.settling(t, np.full_like(t, 1.0), t1, t2)
    assert quick["settled"] and quick["settle_ratio"] < 0.01
    assert not slow["settled"] and 0.3 < slow["settle_ratio"] < 0.6          # exp(-0.75 ms / 1 ms) = 0.47 of the first swing
    assert not cycle["settled"] and cycle["settle_ratio"] == pytest.approx(1.0, abs=0.1)
    assert flat["settled"]


def test_the_load_step_rows_report_the_worst_corner_that_does_not_settle(mods):
    """caps_1v0, caps_3v8, caps_5v6: the worst corner's run does not settle, so the row gives no worst dip (only the typical
    one and the worst settled corner's), and the 3V8 ring decays as the loop's own margin says it should."""
    rows = _j("survey.json")["rows"]
    lt = _j("survey_ltspice.json")["circuits"]
    for rk, u in (("1v0", "u17"), ("3v8", "u18"), ("5v6", "u19")):
        r, st = rows["caps_" + rk], lt["sv_buck_%s_step" % u]["steps"]
        assert [s["settled"] for s in st] == [True, False, True], rk                 # typical, worst loop corner, weakest other
        assert r["worst"] is None and r["worst_text"] and r["worst_settles"] is False, rk
        assert r["worst_settled_mv"] > r["typ"] and r["worst_settled_mv"] < st[1]["dev1_abs_mv"], rk
    # an oscillating loop (negative margin) keeps its swing: the swing before the step is as large as after
    s17, s19 = lt["sv_buck_u17_step"]["steps"][1], lt["sv_buck_u19_step"]["steps"][1]
    assert s17["swing_pre_mv"] > 0.5 * s17["swing_first_mv"] and s19["swing_pre_mv"] > 0.5 * s19["swing_first_mv"]
    # 3V8 at the worst corner: a 1.5 deg margin is a damping ratio of about 0.015; its crossover (13.8 kHz) gives the decay rate
    # zeta wn, and the swing falls by exp(-zeta wn 0.75 ms) between the middles of the first and the last quarter of the hold
    loop = lt["sv_buck_u18_loop"]["steps"][1]
    zeta, wn = loop["pm_deg"] / 100.0, 2 * math.pi * loop["fc_hz"]
    assert lt["sv_buck_u18_step"]["steps"][1]["settle_ratio"] == pytest.approx(math.exp(-zeta * wn * 0.75e-3), rel=0.15)


def test_the_jack_ripple_worst_corner_is_the_largest_of_its_three_cases():
    """net_jack: the worst ripple at the jack is the largest of the three cases of sv_board_12v (1: one node, in phase;
    2: trace, in phase; 3: trace, clocks a third of a period apart), and its corner text names that case."""
    import yaml
    rip = _j("survey_ltspice.json")["circuits"]["sv_board_12v"]["meas"]["rip_con"]
    case = max(range(3), key=lambda i: rip[i]) + 1
    assert case == 3 and rip[2] > rip[0] > rip[1]
    assert _j("survey.json")["rows"]["net_jack"]["worst"] == pytest.approx(rip[2] * 1e3, abs=1e-6)
    cov = yaml.safe_load((HERE / "coverage.yaml").read_text())["rows"]
    row = next(r for r in cov if r["id"] == "jack_node")
    assert "third of a period apart" in row["result"]["corner"] and "in phase, trace" not in row["result"]["corner"]
    cir = (SIM / "sv_board_12v.cir").read_text()                     # case 3 is the staggered one (phases 0, T/3, 2T/3)
    assert re.search(r"^\.param ph18=table\(case,1,0,2,0,3,[0-9.e-]+\)", cir, re.M)
