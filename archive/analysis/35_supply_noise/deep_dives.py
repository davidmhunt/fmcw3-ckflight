"""ana-05 audit, stage 2: the deep dives of the survey's flagged rows (coverage.yaml), each naming the row it comes from.

    ./run --native python3 analysis/35_supply_noise/deep_dives.py [--check] [--show]

Writes sim/deep_dives.json. Reads (never copies): sim/tune_board.json (analysis 31's switching circuit of the 12 V node in LTspice,
per harmonic, and the independent nodal solve, tune_board.py), sim/effects.json, sim/loadstep.json, sim/loadstep_sim.json,
sim/if_supply.json, sim/survey.json, sim/paths.json, the corner table data/corners.yaml (survey.corners: the leakage's delay and
isolation from analysis 34's table), the netlist (the PLL loop filter, U7's gain, RSET), analysis 31's buck step circuit results
(sim/survey_ltspice.json sv_buck_u19_step) and rail table, and the RF figures of record (analysis/34_if_adc/rf_inputs.py).

tune (row tune, finding P33).  The 12 V node with the board's trace inductance (analysis 31's circuit) resonates at about 0.68 MHz
    (at 0.7 nH/mm), the switching tones sit on its skirt; the ripple at U21's pin is a sum of harmonics of the switching frequency. Per harmonic n: the amplitude at U21's pin
    (the nodal solve of the ladder, checked against LTspice case by case), U21's rejection (Fig. 18 p9), U7's rejection (Fig. 6 p11,
    -20 dB per decade above 1 MHz), U7's gain 1 + R6 / R5, the PLL loop's disturbance transfer |S(f)| = |1 / (1 + G)| (a linear
    behavioural loop: charge pump current from RSET and the firmware's code, the loop filter C14, C10, R4 of the netlist, N from the
    PFD and the VCO frequency, the tuning gain; U7's closed-loop pole), the tuning gain Kv, then the FM sideband of the leakage beat
    (range correlation 2 sin(pi f tau)) at the antenna port. Typical: the largest single converter (free-running clocks give separate
    lines), analysis 31's trace inductance, capacitors and typical loads, every factor typical. Worst (the headline): at analysis 31's
    0.7 nH/mm (a labelled assumption), searched over the clock frequency (0.95 to 1.25 MHz, 10 kHz steps), the capacitors' ESR and
    value, the three converters' loads (typical and maximum, analysis 31's bucks.json), the three converters in phase on one frequency
    (they drift through it) or one alone, six harmonics, U21 and U7 at their low rejection, Kv at both ends (it moves the loop too),
    the delay and the TX power at their worst. The same search is repeated for every trace inductance 0.10 to 0.90 nH/mm in 0.05
    steps (trace_sweep, trace_range): the range is stated beside the headline and added to its uncertainty. Earlier figures are kept
    beside it (the nodal model without trace inductance; the survey's peak-to-peak conversion; the stage-2 search with the loads at
    typical).
pa_step (row pa_step, P35).  The chirp-rate tone: loadstep.py's harmonics against the FFT of the committed LTspice transient
    (sim/loadstep_sim.json) through the same IF referral; the buck's response by analysis 31's averaged current-mode loop of U19
    against loadstep.py's eight-cycle lag (the dip per ampere of each, the ratio as the sensitivity of the tone).
ifamp (row ifamp, P34).  The datasheet curve is the record (typical: the curve; worst: the curve less its reading error and the
    gain-bandwidth spread), with no credit for cancellation between the two sections (one section's whole error at the pins, a
    conservative choice); the vendor LTspice model is the second method; their difference is the uncertainty.
adc_supply (row adc_supply, P34).  The fifth harmonic at 6.25 MHz rests on U39's rejection beyond its graph (0 dB, the bound): the
    level with the last reading held instead; the converter's own rejection is unpublished (0 dB credited).
gain_blocks (row gain_blocks, new).  The level against the TRF37A73 sensitivity over its reading range; the sensitivity that puts the
    level on the floor; the isolation case.
ldo_u23, sup_u51, adc_ovdd (rows ldo_u23 P16, sup_u51 P26, adc_ovdd I13).  The margin split into the DC set point (analysis 31), the
    ripple (paths.py) and a load step through the regulator's output impedance (the full load current as the step, a bound).
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT / "tools", ROOT / "analysis" / "34_if_adc", ROOT / "analysis" / "31_power", HERE):
    sys.path.insert(0, str(p))

SIM = HERE / "sim"
OUT = SIM / "deep_dives.json"
PW = ROOT / "analysis" / "31_power"

# ---- the PLL loop (behavioural, linear) -----------------------------------------------------------------------------------------
ADF = "adi-adf4158-datasheet"
ICP_CODE = 14                    # runs/fnd-01/fw .../FMCW3_App/src/helloworld.c line 601 (R2 [27:24] = 14), fw commit cb7f097
ICP_TABLE_MA = [0.31, 0.63, 0.94, 1.25, 1.57, 1.88, 2.19, 2.5, 2.81, 3.13, 3.44, 3.75, 4.06, 4.38, 4.69, 5.0]   # adi-adf4158 p18, RSET 5.1k
ICP_RSET_REF = 5100.0            # adi-adf4158 p8: ICPmax = 25.5 / RSET
PFD_MAX_SHEET = 32e6             # adi-adf4158-datasheet p4 Table 1 and p25: the phase-detector frequency is at most 32 MHz
F_PFD = 40e6                     # docs/firmware-asbuilt.md (PFD 40 MHz, helloworld.c lines 107-108)
F_VCO = 5.8e9                    # the band centre of the as-built chirp
TLV172_GBW = 10e6                # ti-tlv172-datasheet p9 (typical); U7's closed-loop pole at GBW / gain
LOOP_UNC_DB = 2.0                # ASSUMED uncertainty of the linear loop model at the buck tones (Kv along the band, Icp +-2.5 %
                                 # and the capacitors' tolerance move the peaking by a decibel or two)


def own(name):
    """A module of this folder by path (analyses 31 and 34 have modules of the same names on sys.path)."""
    import importlib.util
    m = sys.modules.get(name)
    if m is not None and Path(getattr(m, "__file__", "")).resolve().parent == HERE:
        return m
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def J(name, folder=SIM):
    return json.loads((folder / name).read_text())


def cap_value(s):
    sc = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3}
    s = s.strip()
    return float(s[:-1]) * sc[s[-1]] if s[-1] in sc else float(s)


class Loop:
    """G(s) = Icp Z(s) g Kv / (s N) / (1 + s / wU7): charge pump into C14 || (R4 + C10), U7 gain g, VCO Kv (Hz/V), divider N."""

    def __init__(self, nl):
        import if_model as M
        r = {k: float(M.NET.ohms(nl.comps[k]["value"])) for k in ("R1", "R4", "R5", "R6")}
        self.c14, self.c10 = cap_value(nl.comps["C14"]["value"]), cap_value(nl.comps["C10"]["value"])
        self.r4 = r["R4"]
        self.g = 1 + r["R6"] / r["R5"]
        self.icp = ICP_TABLE_MA[ICP_CODE] * 1e-3 * ICP_RSET_REF / r["R1"]
        self.n = F_VCO / F_PFD
        self.rset = r["R1"]

    def G(self, f, kv):
        s = 2j * np.pi * np.asarray(f, float)
        z = 1 / (s * self.c14 + 1 / (self.r4 + 1 / (s * self.c10)))
        return self.icp * z * self.g * kv / (s * self.n) / (1 + s / (2 * np.pi * TLV172_GBW / self.g))

    def S(self, f, kv):
        return np.abs(1 / (1 + self.G(f, kv)))

    def crossover(self, kv):
        fs = np.logspace(4, 7, 3001)
        g = self.G(fs, kv)
        i = int(np.argmin(np.abs(np.abs(g) - 1)))
        return float(fs[i]), float(180 + np.degrees(np.angle(g[i])))


# ---- tune ----------------------------------------------------------------------------------------------------------------------
LOADS = ("typ", "max")                                   # every converter at analysis 31's typical or maximum load current (bucks.json load_a)
SWEEP_KTR = [round(0.10 + 0.05 * i, 2) for i in range(17)]    # nH/mm: the trace-inductance sweep, 0.10 to 0.90 (the headline's 0.7 is a point of it)
NH = 6                                                   # harmonics searched (to 7.5 MHz: at a low trace inductance the fourth lands on the ladder's resonance)
N_FSW = 31                                               # clock frequencies searched, 0.95 to 1.25 MHz in 10 kHz steps (a resonance is a narrow peak)


def tune_dive(cx, nl):
    import functools
    E = own("effects")
    P = own("paths")
    SV = own("survey")
    TB = own("tune_board")
    tb = J("tune_board.json")
    p = TB.params(TB.base_text())
    loop = Loop(nl)
    cf = cx.cf
    kv = {e: cf["kv_mhz_per_v"][e] * 1e6 for e in ("typ", "hi")}
    delays = cx.delays

    @functools.lru_cache(maxsize=None)
    def at_f(f, u21, u7, k):
        """The factors of the chain that depend on the tone's frequency only (U21's rejection, U7's rejection, the loop's |S|)."""
        g21 = float(P.psrr_gain(P.psrr_points("U21", u21), [f])[0])
        u7db = E.interp_log(E.TLV_PSRR, f, tail_db_per_dec=20.0) - cf["tlv172_psrr_shift_db"][u7]
        return g21, u7db, float(loop.S(f, kv[k]))

    def chain(f, v21, u21="typ", u7="typ", k="typ", tau="typ", tx="typ", iso=None):
        g21, u7db, s = at_f(f, u21, u7, k)
        vt = v21 * g21 * 10 ** (-max(u7db, 0.0) / 20) * loop.g * s
        beta = kv[k] * vt / f
        spur = cx.leak(tx, iso) + SV.fm_sideband_db(beta, f, delays[tau])
        return dict(f_hz=f, v_u21_in_v=v21, u21_gain_db=20 * math.log10(g21), u7_psrr_db=u7db, u7_gain=loop.g, loop_s_db=20 * math.log10(s),
                    v_tune_v=vt, beta=beta, spur_dbm=spur)

    # the circuit of record against LTspice: the same harmonics by both methods, case by case
    agree = {}
    for c, rec in tb["cases"].items():
        lt, nd = rec["nodes"]["V(n21)"]["amp_v"], rec["nodal"]["n21_amp_v"]
        agree[c] = {"pp_mv": rec["nodes"]["V(n21)"]["pp_v"] * 1e3, "h_mv_ltspice": [x * 1e3 for x in lt[:5]], "h_mv_nodal": [x * 1e3 for x in nd[:5]],
                    "diff_db_h1_h3": [20 * math.log10(nd[i] / lt[i]) for i in range(3)]}
    # LTspice cases 2 and 4 (analysis 31's values, clocks in phase; case 4 at the maximum loads) through the worst chain
    case_lt = {}
    for cname, c in (("case2_ltspice", "2"), ("case4_ltspice", "4")):
        cn = tb["cases"][c]["nodes"]["V(n21)"]
        res = {}
        for lab, kw in (("typ_chain", {}), ("worst_chain", dict(u21="worst", u7="hi", k="hi", tau="hi", tx="high"))):
            rows = [chain(f, v, **kw) for f, v in zip(cn["f_hz"][:6], cn["amp_v"][:6])]
            res[lab] = {"rows": rows, "worst": max(rows, key=lambda r: r["spur_dbm"])}
        case_lt[cname] = res
    # typical: analysis 31's ladder, the largest single converter, typical loads, every factor typical
    def typical(ktr):
        rows = []
        for b in ("17", "18", "19"):
            nd = TB.nodal(2, p, ktr=ktr, only=b, nharm=NH)
            rows += [dict(chain(f, v), converter="U" + b) for f, v in zip(nd["f_hz"], nd["n21_amp_v"])]
        return max(rows, key=lambda r: r["spur_dbm"]), rows
    typ, typ_rows = typical(p["ktr"][1])
    typ_10ns = max((dict(chain(r["f_hz"], r["v_u21_in_v"], tau="hi"), converter=r["converter"]) for r in typ_rows), key=lambda r: r["spur_dbm"])
    # worst: the network corners searched (the clock frequency, ESR and capacitance, one converter or all three in phase, the load of the
    # three converters), the chain's monotonic factors at their worst, Kv at both ends; at one trace inductance
    grid = dict(fsw=tuple(np.linspace(cf["fsw_hz"]["lo"], cf["fsw_hz"]["hi"], N_FSW)),
                esr=(cf["esr_ohm"]["lo"], cf["esr_ohm"]["typ"], cf["esr_ohm"]["hi"]), cscale=(0.85, 1.0, 1.15), only=("17", "18", "19", None), load=LOADS)

    def worst_at(ktr, loads=LOADS):
        best = None
        for fsw, esr, cs, only, load in itertools.product(grid["fsw"], grid["esr"], grid["cscale"], grid["only"], loads):
            nd = TB.nodal(2, p, ktr=ktr, period=1 / fsw, esr=esr, cscale=cs, only=only, nharm=NH, load=load)
            for f, v in zip(nd["f_hz"], nd["n21_amp_v"]):
                for k in ("typ", "hi"):
                    r = chain(f, v, u21="worst", u7="hi", k=k, tau="hi", tx="high")
                    if best is None or r["spur_dbm"] > best["spur_dbm"]:
                        best = dict(r, corner=dict(ktr_nh_per_mm=ktr, fsw_hz=fsw, esr_ohm=esr, cscale=cs, load=load, kv=k,
                                                   converters="all in phase" if only is None else "U" + only))
        return best
    ktr0 = p["ktr"][1]
    worst = worst_at(ktr0)                              # the headline: analysis 31's 0.7 nH/mm, every corner including the load
    worst_typ_load = worst_at(ktr0, ("typ",))           # the first stage-2 figure: the same search with the loads held at typical
    # the trace inductance swept (the headline's value is a labelled assumption of analysis 31: 0.7 nH/mm, one value)
    sweep = {"ktr_nh_per_mm": [], "worst_dbm": [], "worst_f_hz": [], "worst_v_u21_v": [], "worst_load": [], "worst_converters": [], "worst_fsw_hz": [],
             "typ_dbm": [], "typ_f_hz": [], "typ_converter": [], "resonance_hz": []}
    for ktr in SWEEP_KTR:
        w = worst_at(ktr)
        t, _ = typical(ktr)
        fres, _z = TB.resonance(2, p, ktr=ktr, n=800)
        for key, val in (("ktr_nh_per_mm", ktr), ("worst_dbm", w["spur_dbm"]), ("worst_f_hz", w["f_hz"]), ("worst_v_u21_v", w["v_u21_in_v"]),
                         ("worst_load", w["corner"]["load"]), ("worst_converters", w["corner"]["converters"]), ("worst_fsw_hz", w["corner"]["fsw_hz"]),
                         ("typ_dbm", t["spur_dbm"]), ("typ_f_hz", t["f_hz"]), ("typ_converter", t["converter"]), ("resonance_hz", fres)):
            sweep[key].append(val)
    iw = int(np.argmax(sweep["worst_dbm"]))
    il = int(np.argmin(sweep["worst_dbm"]))
    trace_range = {"lo_dbm": sweep["worst_dbm"][il], "lo_at_nh_per_mm": sweep["ktr_nh_per_mm"][il], "hi_dbm": sweep["worst_dbm"][iw],
                   "hi_at_nh_per_mm": sweep["ktr_nh_per_mm"][iw], "typ_lo_dbm": min(sweep["typ_dbm"]), "typ_hi_dbm": max(sweep["typ_dbm"]),
                   "headline_nh_per_mm": ktr0, "below_headline_db": worst["spur_dbm"] - sweep["worst_dbm"][il], "above_headline_db": sweep["worst_dbm"][iw] - worst["spur_dbm"],
                   "resonance_at_headline_hz": TB.resonance(2, p, ktr=ktr0)[0], "min_over_floor_db": sweep["worst_dbm"][il] - cx.floor,
                   "typ_min_over_floor_db": min(sweep["typ_dbm"]) - cx.floor}
    # the options (evaluated, not applied): an RC on U7's supply pin; a damping capacitor on the 12 V node at U21
    rc = {"r_ohm": 100.0, "c_f": 1e-6, "esl_h": 0.5e-9}
    w = 2 * math.pi * worst["f_hz"]
    zc = abs(1 / (1j * w * rc["c_f"]) + 1j * w * rc["esl_h"])
    rc_db = 20 * math.log10(zc / abs(rc["r_ohm"] + 1 / (1j * w * rc["c_f"]) + 1j * w * rc["esl_h"]))
    damp = {"c_f": 47e-6, "esr_ohm": 0.1}
    cw = worst["corner"]
    kw = dict(period=1 / cw["fsw_hz"], esr=cw["esr_ohm"], cscale=cw["cscale"], only=None if cw["converters"] == "all in phase" else cw["converters"][1:],
              nharm=NH, load=cw["load"], ktr=cw["ktr_nh_per_mm"])
    nd_d = TB.nodal(2, p, extra=[("n21", damp["c_f"], damp["esr_ohm"])], **kw)
    nd_0 = TB.nodal(2, p, **kw)
    i = int(np.argmin(np.abs(np.asarray(nd_0["f_hz"]) - worst["f_hz"])))
    damp_db = 20 * math.log10(nd_d["n21_amp_v"][i] / nd_0["n21_amp_v"][i])
    unc = math.sqrt(cf["tps7a49_psrr_read_db"]["hi"] ** 2 + E.TLV_PSRR_READ_ERR_DB ** 2 + E.TUNE_KV_READ_ERR_DB ** 2 + LOOP_UNC_DB ** 2)
    unc_up = math.sqrt(unc ** 2 + trace_range["above_headline_db"] ** 2)
    unc_down = math.sqrt(unc ** 2 + trace_range["below_headline_db"] ** 2)
    fc_t, pm_t = loop.crossover(kv["typ"])
    fc_w, pm_w = loop.crossover(kv["hi"])
    old = cx.sv["rows"]["tune"]
    return {
        "row": "tune", "finding": "P33",
        "typ": typ["spur_dbm"], "worst": worst["spur_dbm"], "lim": cx.floor, "margin_db": cx.floor - worst["spur_dbm"],
        "typ_row": typ, "worst_row": worst, "typ_10ns": typ_10ns["spur_dbm"], "worst_iso_low": worst["spur_dbm"] + cf["tx_rx_isolation_db"]["typ"] - cf["tx_rx_isolation_db"]["lo"],
        "uncertainty_db": unc, "uncertainty_with_trace_up_db": unc_up, "uncertainty_with_trace_down_db": unc_down,
        "uncertainty_with_trace_db": max(unc_up, unc_down),
        "trace_sweep": sweep, "trace_range": trace_range,
        "worst_typ_load": worst_typ_load["spur_dbm"], "worst_typ_load_row": worst_typ_load, "load_effect_db": worst["spur_dbm"] - worst_typ_load["spur_dbm"],
        "load_a": {b: {"typ": p["load_a"][b][0], "max": p["load_a"][b][1]} for b in p["load_a"]},
        "trace_note": "the 12 V route's inductance per millimetre is analysis 31's one assumed value (0.7 nH/mm), the headline's labelled assumption; "
                      "the sweep 0.10 to 0.90 nH/mm moves the worst case by trace_range; the value must come from the layout (layout review) or from a "
                      "measurement of the ripple at U21's input pin",
        "case2_ltspice": case_lt["case2_ltspice"], "case4_ltspice": case_lt["case4_ltspice"], "methods_agree": agree,
        "earlier": {"nodal_no_trace_worst": old["effects_py_worst"], "nodal_no_trace_typ": old["typ"], "survey_pp_conversion": old["board_sim"]["spur_dbm"],
                    "survey_pp_conversion_note": "the 105 mV peak to peak at U21's pin taken as one sine at 1.25 MHz"},
        "loop": {"icp_a": loop.icp, "rset_ohm": loop.rset, "n": loop.n, "u7_gain": loop.g, "c14_f": loop.c14, "c10_f": loop.c10, "r4_ohm": loop.r4,
                 "fc_typ_hz": fc_t, "pm_typ_deg": pm_t, "fc_hi_hz": fc_w, "pm_hi_deg": pm_w,
                 "s_db_at": {"%.2f" % (f / 1e6): {k: 20 * math.log10(float(loop.S(f, kv[k]))) for k in kv} for f in (0.95e6, 1.1e6, 1.25e6, 2.2e6, 3.3e6)},
                 "firmware": {"csr": "on (R2 bit 28)", "icp_code": ICP_CODE, "rdiv2": "off (R2 bit 21 = 0)", "doubler": "off (R2 bit 20 = 0)", "f_pfd_hz": F_PFD, "f_pfd_max_hz": PFD_MAX_SHEET,
                              "sheet": "adi-adf4158-datasheet: PFD at most 32 MHz (p4 Table 1, p25); cycle slip reduction needs the charge-pump current at its minimum "
                                       "(R2 register text, p17) and a 45 to 55 % duty cycle at the PFD (p26), which the reference divide-by-2 can provide",
                              "status": "to be confirmed in ana-06: the loop numbers here are conditional on the firmware's programming as built"}},
        "options": {"rc_u7": dict(rc, atten_db=rc_db, note="an RC in U7's 10 V supply pin (100 ohm, 1 uF): the ripple at U7 falls by atten_db at the worst tone; "
                                                             "U7's supply current times 100 ohm is its DC drop (TLV172 about 0.5 mA: 0.05 V)"),
                    "damp_12v": dict(damp, change_db=damp_db, note="a 47 uF, 0.1 ohm bulk capacitor at U21's input damps the node's resonance at the worst corner")},
        "grid": {k: [x if not isinstance(x, float) else float(x) for x in v] for k, v in grid.items()},
    }


# ---- pa_step -------------------------------------------------------------------------------------------------------------------
def pa_step_dive(cx):
    LS = own("loadstep")
    ls = J("loadstep.json")
    sim = J("loadstep_sim.json")
    ts = LS.tone_setup()
    # the LTspice transient's harmonics at the mixer rail (one period of the committed run) through loadstep.py's referral
    lt = {}
    for k, case in (("worst_dropout", "local_worst"), ("worst_regulated", "local_worst"), ("typ", "typ")):
        m = np.asarray(sim["cases"][k]["nodes"]["mixer_5vf"], float)
        X = np.fft.rfft(m - m.mean()) * 2 / len(m)
        rows = LS.tone_levels(np.abs(X[1:]), ts, case)
        lt[k] = max(rows, key=lambda r: r["level_antenna_dbm"])
    model = {c: ls["tones"][c]["worst"] for c in ("typ", "ambient", "local_worst")}
    # the buck's response: analysis 31's averaged current-mode loop of U19 (dip per ampere) against loadstep.py's lag (eq. 14 charge)
    pw = J("survey_ltspice.json", PW / "sim")["circuits"]["sv_buck_u19_step"]["steps"]
    import re as _re
    cir = (PW / "sim" / "sv_buck_u19_step.cir").read_text()

    def tab(name):
        return [float(x) for x in _re.search(r"\.param %s=table\(case,1,([^,\s]+),2,([^,\s)]+)" % name, cir).groups()]   # cases 1 and 2
    dip_a = float(_re.search(r"dip=([0-9.eE+-]+)", cir).group(1))
    cout, fsw = tab("coutp"), tab("fswp")
    ncyc = ls["inputs"]["ncyc"]
    ratio = []
    # analysis 31's row caps_5v6: its worst corner (the weakest loop margin) does not settle (finding P18), so no figure is given there;
    # the worst is the worst SETTLED corner's dip, read from 31's data
    r31 = J("survey.json", PW / "sim")["rows"]["caps_5v6"]
    assert r31["worst"] is None and r31["worst_settled_mv"] > 0
    dips_mv = (abs(pw[0]["dev1_mv"]), r31["worst_settled_mv"])
    for i in range(2):                   # typical and the worst settled corner
        loop_mv_per_a = dips_mv[i] / dip_a
        lag_mv_per_a = ncyc / (2 * fsw[i] * cout[i]) * 1e3
        ratio.append(dict(case=("typical", "worst settled")[i], loop_mv_per_a=loop_mv_per_a, lag_mv_per_a=lag_mv_per_a,
                          ratio_db=20 * math.log10(loop_mv_per_a / lag_mv_per_a)))
    typ, wst = model["typ"]["level_antenna_dbm"], max(model[c]["level_antenna_dbm"] for c in ("ambient", "local_worst"))
    reg = lt["worst_regulated"]["level_antenna_dbm"]
    return {"row": "pa_step", "finding": "P35", "typ": typ, "worst": wst, "lim": cx.floor, "margin_db": cx.floor - wst,
            "worst_f_hz": model["local_worst"]["f_hz"], "ltspice": lt, "ltspice_vs_model_db": lt["worst_dropout"]["level_antenna_dbm"] - model["local_worst"]["level_antenna_dbm"],
            "worst_regulated": reg, "dropout_share_db": lt["worst_dropout"]["level_antenna_dbm"] - reg,
            "buck_loop": ratio, "typ_with_loop": typ + ratio[0]["ratio_db"], "worst_with_loop": wst + ratio[1]["ratio_db"],
            "unsettled_corner_mv": None, "unsettled_note": "at analysis 31's worst loop corner the 5.6 V buck does not settle (limit cycle, phase margin %.1f deg, finding P18), so no figure is given there" % r31["worst_pm_deg"],
            "note": "the buck loop scaling is a first estimate: the tone scaled by the ratio of the dips per ampere (analysis 31's loop model over "
                    "this model's eight-cycle lag); the merged circuit (31's loop inside the load-step network) is not simulated"}


# ---- ifamp and adc_supply ------------------------------------------------------------------------------------------------------
def ifamp_dive(cx):
    E = own("effects")
    IS = own("if_supply_sim")
    eff = cx.eff
    g = float(eff["inputs"]["if_noise_gain"])
    vfs = float(eff["inputs"]["v_peak_full_scale_v"])
    shift = E.LT_PSRR_READ_ERR_DB + E.LT_GBW_SPREAD_DB

    def lvl(r, sh):
        psrr = E.interp_log(E.LT_PSRR, float(r["f_hz"])) - sh
        return 20 * math.log10(float(r["v_ripple_v"]) * 10 ** (-psrr / 20) * g / vfs) + float(r["p_fs_dbm"])

    def lt_lvl(r):
        return 20 * math.log10(float(r["v_ripple_v"]) * IS.transfer(cx.ifs, "va", "low", float(r["f_hz"]), "leg") / vfs) + float(r["p_fs_dbm"])
    rows = {c: eff["effects"]["ifamp"]["cases"][c]["rows"] for c in ("typ", "ambient", "local_worst")}
    typ = max(lvl(r, 0.0) for r in rows["typ"])
    wr = max(((lvl(r, shift), r, c) for c in ("ambient", "local_worst") for r in rows[c]), key=lambda x: x[0])
    lt = max(((lt_lvl(r), r) for c in ("ambient", "local_worst") for r in rows[c]), key=lambda x: x[0])
    lt_typ = max(lt_lvl(r) for r in rows["typ"])
    f11 = 1.1e6
    curve_leg = g * 10 ** (-E.interp_log(E.LT_PSRR, f11) / 20)
    model_leg = IS.transfer(cx.ifs, "va", "typ", f11, "leg")
    diff_w = 20 * math.log10(IS.transfer(cx.ifs, "va", "low", float(wr[1]["f_hz"]), "leg") / (g * 10 ** (-E.interp_log(E.LT_PSRR, float(wr[1]["f_hz"])) / 20)))
    diff_11 = 20 * math.log10(model_leg / curve_leg)
    return {"row": "ifamp", "finding": "P34", "uncertainty_db": max(diff_w, diff_11), "typ": typ, "worst": wr[0], "lim": cx.floor, "margin_db": cx.floor - wr[0],
            "worst_corner": {"case": wr[2], "f_hz": wr[1]["f_hz"], "f_out_hz": wr[1]["f_out_hz"], "gain_corner": wr[1]["gain_corner"], "shift_db": shift},
            "ltspice_worst": lt[0], "ltspice_typ": lt_typ, "ltspice_minus_record_worst_db": lt[0] - wr[0],
            "diff_at_worst_tone_db": 20 * math.log10(IS.transfer(cx.ifs, "va", "low", float(wr[1]["f_hz"]), "leg") / (g * 10 ** (-E.interp_log(E.LT_PSRR, float(wr[1]["f_hz"])) / 20))),
            "at_1p1mhz": {"curve_leg_v_per_v": curve_leg, "model_leg_v_per_v": model_leg, "diff_db": 20 * math.log10(model_leg / curve_leg)},
            "cancellation": "none credited: one section's whole error at the pins (the LTspice difference with 1 % resistors is 2 % of a leg; two real sections' rejection need not match)",
            "model_psrr": "LTC2.lib LT6231 (the LT6232's die): the supply enters only through the mid-supply node (G2, G4 into N008, 200 pF || 1 kohm, a pole "
                          "near 0.8 MHz) and the output stage's rail-referred devices and capacitances (C2, C11, C13); no element is fitted to the sheet's "
                          "rejection curve and no vendor note on file says the rejection is modelled, so the curve is the record and the model the second method"}


def adc_dive(cx):
    P = own("paths")
    sv = cx.sv["rows"]["adc_supply"]
    c = sv["corner"]
    pts = P.CURVES["LP5907"]["points"]
    last = pts[-1][1] + P.CURVES["LP5907"]["unc_db"]           # the last reading at its low-rejection end (the worst curve)
    held = sv["worst"] + last                                   # the level with the last reading held at the fifth harmonic instead of 0 dB
    tb = J("tune_board.json")
    o18 = tb["cases"]["2"]["nodes"]["V(o18)"]
    return {"row": "adc_supply", "finding": "P34", "typ": sv["typ"], "worst": sv["worst"], "lim": cx.floor, "margin_db": cx.floor - sv["worst"],
            "corner": c, "u39_last_reading": {"f_hz": pts[-1][0], "db": last}, "worst_held": held, "margin_held_db": cx.floor - held,
            "hold_limit_hz": pts[-1][0] * P.HOLD, "uncertainty_db": -last,
            "board_3v8_h5_uv": o18["amp_v"][4] * 1e6, "board_3v8_h1_uv": o18["amp_v"][0] * 1e6,
            "adc_psrr": "unpublished (adi-ltc2293-2292-2291): 0 dB credited; any rejection of the converter lowers the level dB for dB"}


def gain_block_dive(cx):
    sv = cx.sv["rows"]["gain_blocks"]
    c = sv["corner"]
    s_hi, s_typ = cx.cf["trf37a73_db_per_v"]["hi"], cx.cf["trf37a73_db_per_v"]["typ"]
    at = {}
    for s in (0.11, s_typ, s_hi):
        m = s * c["v_v"] / 8.686
        at["%.2f" % s] = cx.leak("high") + 20 * math.log10(m / 2)
    s_floor = s_hi * 10 ** ((cx.floor - sv["worst"]) / 20)
    return {"row": "gain_blocks", "finding": "new", "typ": sv["typ"], "worst": sv["worst"], "lim": cx.floor, "margin_db": cx.floor - sv["worst"],
            "corner": c, "level_by_sensitivity": at, "sensitivity_on_floor_db_per_v": s_floor, "worst_iso_low": sv["worst_iso_low"],
            "uncertainty_db": 20 * math.log10(s_hi / s_typ), "td_difference_db": sv.get("td_difference_db"),
            "note": "AM is not range-correlated: the delay does not enter; the sensitivity is one curve read (Fig. 1 p6, 0.15 dB typical, 0.25 dB "
                    "at most over 0.45 V); the worst stacks the curve's steepest reading, the highest TX power and the tap's worst corner"}


def dc_dives(cx):
    SV = own("survey")
    sv = cx.sv["rows"]
    zout = cx.cf["u25_zout_ohm"]["hi"]
    aux = next(r for r in J("currents.json", PW / "sim")["rows"] if r.get("ref") == "U30" and "VCCAUX" in r.get("part", ""))
    step_aux = aux["max"] * 1e-3 * zout                            # the whole VCCAUX + VCCADC maximum as a step through U23 (a bound)
    r18 = SV.rail_row("1V8", "U30")
    u23 = {"row": "ldo_u23", "finding": "P16", "dc_worst_v": r18["max_v"], "ripple_v": sv["ldo_u23"]["worst"] * 1e-6, "step_v": step_aux,
           "total_v": r18["max_v"] + sv["ldo_u23"]["worst"] * 1e-6 + step_aux, "lim_v": sv["ldo_u23"]["lim_hi_v"],
           "dc_over_v": r18["max_v"] - sv["ldo_u23"]["lim_hi_v"], "i_aux_max_ma": aux["max"]}
    u51 = {"row": "sup_u51", "finding": "P26", "dc_low_v": SV.rail_row("1V8", "U51")["min_v"], "ripple_v": sv["sup_u51"]["ripple_pk_v"], "step_v": step_aux,
           "lim_v": sv["sup_u51"]["lim"]}
    u51["total_v"] = u51["dc_low_v"] - u51["ripple_v"] - u51["step_v"]
    u51["margin_v"] = u51["total_v"] - u51["lim_v"]
    u51["margin_dc_v"] = u51["dc_low_v"] - u51["lim_v"]
    ro = SV.rail_row("3V3D", "U8")
    ov = sv["adc_ovdd"]
    ovdd = {"row": "adc_ovdd", "finding": "I13", "dc_high_v": ro["max_v"], "ripple_v": sv["ldo_u25"]["worst"] * 1e-6,
            "step_v": ov["ripple_pk_v"] - sv["ldo_u25"]["worst"] * 1e-6, "total_v": ov["worst"], "lim_v": ov["lim"],
            "margin_v": ov["lim"] - ov["worst"], "margin_dc_v": ov["lim"] - ro["max_v"], "margin_pct": 100 * (ov["lim"] - ov["worst"]) / ov["lim"]}
    return u23, u51, ovdd


class Cx:
    def __init__(self):
        SV = own("survey")
        self.SV = SV
        base = SV.Ctx()
        self.cf, self.delays, self.floor, self.tx, self.iso = base.cf, base.delays, base.floor, base.tx, base.iso
        self.leak = base.leak
        self.eff, self.ifs = base.eff, base.ifs
        self.sv = J("survey.json")


def build():
    import if_model as M
    cx = Cx()
    nl = M.netlist()
    out = {"source": "analysis/35_supply_noise/deep_dives.py (ana-05 audit, stage 2)", "reference_floor_dbm": cx.floor}
    out["tune"] = tune_dive(cx, nl)
    out["pa_step"] = pa_step_dive(cx)
    out["ifamp"] = ifamp_dive(cx)
    out["adc_supply"] = adc_dive(cx)
    out["gain_blocks"] = gain_block_dive(cx)
    out["ldo_u23"], out["sup_u51"], out["adc_ovdd"] = dc_dives(cx)
    return out


def show(d):
    t = d["tune"]
    tr = t["trace_range"]
    print("tune (P33): typ %.1f dBm, worst %.1f dBm at %.2f nH/mm (margin %.1f dB; +-%.1f dB without the trace term, -%.1f / +%.1f dB with it); "
          "trace 0.10 to 0.90 nH/mm: %.1f to %.1f dBm; typ at 10 ns %.1f; loads held typical %.1f; earlier: nodal %.1f, p-p conversion %.1f" % (
              t["typ"], t["worst"], tr["headline_nh_per_mm"], t["margin_db"], t["uncertainty_db"], t["uncertainty_with_trace_down_db"],
              t["uncertainty_with_trace_up_db"], tr["lo_dbm"], tr["hi_dbm"], t["typ_10ns"], t["worst_typ_load"], t["earlier"]["nodal_no_trace_worst"],
              t["earlier"]["survey_pp_conversion"]))
    print("   LTspice case 2, worst chain: %.1f dBm at %.2f MHz" % (t["case2_ltspice"]["worst_chain"]["worst"]["spur_dbm"], t["case2_ltspice"]["worst_chain"]["worst"]["f_hz"] / 1e6))
    for k in ("pa_step", "ifamp", "adc_supply", "gain_blocks"):
        r = d[k]
        print("%-11s typ %.1f  worst %.1f dBm  margin %.1f dB" % (k, r["typ"], r["worst"], r["margin_db"]))
    print("ifamp uncertainty %.1f dB; " % d["ifamp"]["uncertainty_db"], end="")
    print("pa_step with 31's loop: typ %.1f worst %.1f; ifamp LTspice worst %.1f; adc held %.1f; gain blocks on floor at %.2f dB/V" % (
        d["pa_step"]["typ_with_loop"], d["pa_step"]["worst_with_loop"], d["ifamp"]["ltspice_worst"], d["adc_supply"]["worst_held"],
        d["gain_blocks"]["sensitivity_on_floor_db_per_v"]))
    for k in ("ldo_u23", "sup_u51", "adc_ovdd"):
        print(k, {kk: (round(v, 4) if isinstance(v, float) else v) for kk, v in d[k].items()})



def stable(o, sig=12):
    """Every float rounded to `sig` significant digits (a `*difference*` key to 6 decimals), so the committed JSON is the same bytes under the native Python and the
    venv (numpy and BLAS versions differ in the last digits of a sum or an FFT)."""
    if isinstance(o, dict):                 # a difference of two near-equal levels keeps only about 9 digits: 6 decimals
        return {k: (round(float(v), 6) if "difference" in str(k) and isinstance(v, float) else stable(v, sig)) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [stable(v, sig) for v in o]
    if isinstance(o, bool) or o is None or isinstance(o, (str, int)):
        return o
    try:
        x = float(o)
    except (TypeError, ValueError):
        return o
    return 0.0 if x == 0 else float(f"{x:.{sig}g}")

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)
    if a.show:
        show(J("deep_dives.json"))
        return 0
    d = build()
    text = json.dumps(stable(d), indent=1, sort_keys=True, default=float) + "\n"
    if a.check:
        ok = OUT.is_file() and OUT.read_text() == text
        print("deep_dives: the committed data match" if ok else "stale: deep_dives.json")
        return 0 if ok else 1
    OUT.write_text(text)
    show(d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
