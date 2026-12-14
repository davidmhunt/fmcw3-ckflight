"""ana-05 step 1: the sources of supply noise on the 2-RX board: the ripple of each buck at its output, with the derated
capacitors, at the switching frequency and in the fold-back case of the 1.0 V buck, and the ripple the three bucks put on the
12 V input.

Nothing here is typed from the schematic: the inductor, the output and input capacitors, the dividers and the converter variant
come from the netlist through analysis/31_power/bucks.py (ana-01, step 2), whose `evaluate()` supplies the output voltage corners
of each temperature case, the derated capacitance (Samsung DC-bias curve, tolerance letter, X5R class), the ESR bound and the
inductor current ripple; this file adds the spectrum. The 12 V input capacitance is analysis/31_power/input12v.py's (step 6 of
ana-01). The source of every datasheet constant is analysis/31_power/datasheet.py (sheet and page beside it).

What it computes, per buck (U17 1V0, U18 3V8, U19 5V6) and per case (typ; worst over tolerance, supply and ambient; worst at the
local temperature of the typical board; worst at the local temperature of the worst-case board, clamped at the rated maximum):

  inductor current   the triangle of dIL = Vout (VIN - Vout) / (VIN L fsw) (ti-lmr51420 eq. 10, p18) with the duty D = Vout / VIN.
                     Its Fourier amplitude at harmonic n is dIL sin(n pi D) / (n^2 pi^2 D (1 - D)) (the second derivative of the
                     waveform is two impulses per period; for D = 1/2 it is the familiar 4 dIL / (n pi)^2). These are the current
                     sources of the AC models of step 2.
  output ripple      peak to peak: dIL / (8 fsw C) + dIL ESR (eq. 12 and 13, p18, the same as ana-01's `output_ripple`, an upper
                     bound because the two terms are in quadrature), C the derated output capacitance (`min`: curve parts
                     only; `typ`: all parts, the curve parts at bias), ESR the 10 mohm bound per capacitor of ana-01 divided over
                     the curve parts. At the switching frequency (n = 1) the voltage amplitude is the inductor-current fundamental
                     times |ESR + 1 / (j w C)|; ESL is left out here and comes with the vendor capacitor models of step 2.
  worst corner       every combination of VIN (min, typ, max), fsw (min, typ, max), L (-20 %, nominal, +20 %), Vout (the case's
                     min, typ, max) and C (min, typ, max) is evaluated and the largest is reported with the combination that
                     gives it (the corner is found, not assumed). The fold-back below is applied in every combination.
  fold-back          the converter cannot switch with an on-time below tON(min) (70 ns typical, p5, no minimum or maximum in the
                     sheet), so above VIN = Vout / (fsw tON(min)) the frequency falls to fsw_fold = Vout / (VIN tON(min)) and the
                     current ripple becomes (VIN - Vout) tON(min) / L, independent of the frequency. For the 1.0 V buck this
                     happens inside the input range (the 1.25 MHz corner folds from 11.5 V); the other two bucks never fold.
                     The frequency at which it settles is a tone for the paths of step 2 below the nominal one. The sheet gives
                     no maximum for tON(min); `tmin_for_fold_to_fmin_ns` is the on-time at which the fold-back reaches the lowest
                     frequency of the sheet, and the table `ton_sensitivity` is a sensitivity (not a corner).

  12 V input         each buck draws a pulse train of Iout for D / fsw, supplied by its local input capacitors (input12v.py,
                     derated at 12 V). The sawtooth of the charge balance is Iout D (1 - D) / (C fsw) (the model of ana-01) and
                     the fundamental of the pulse train is 2 Iout sin(pi D) / pi; the voltage at the switching frequency is that
                     current times |ESR + 1 / (j w C)| with C the local derated capacitance and the ESR bound of ana-01 over the
                     capacitors counted. The three converters switch at their own frequencies (0.95 to 1.25 MHz), so each is a tone;
                     the sum of the three amplitudes is the bound in phase, the root-sum-square the unrelated one.

What it does not show: the loop's response (stability and the closed-loop output impedance are step 2's and the bench's), the real
current waveform at light load (the Y variant's forced-PWM behaviour is in ana-01's `stability`), the capacitors that have no
DC-bias curve on file (they count in `typ` and not in `min`, as in ana-01), and the board's layout parasitics (layout-review).

Run: ./run python3 analysis/35_supply_noise/sources.py [--check] [--show] [--verbose] [--set NAME=VALUE]   (writes sim/sources.json)
"""
import itertools
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
POWER = ROOT / "analysis" / "31_power"
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
sys.path.insert(0, str(POWER))
import bucks as B  # noqa: E402
import input12v as I12  # noqa: E402

DATA = whatif.data_dir(HERE)
OUT = DATA / "sim" / "sources.json"

RAILS = tuple(B.BUCKS)                    # "1V0", "3V8", "5V6"
CASES = ("typ",) + B.CASES                # typical, then the three worst cases of ana-01
HARMONICS = (1, 2, 3, 4, 5)
TON_MIN = B.TON_MIN                       # s, ti-lmr51420 p5 (analysis/31_power/datasheet.py)
FSW = B.FSW["Y"]                          # Hz, min / typ / max, ti-lmr51420 p5
L_TOL = B.L_TOL
SRC = {"lmr": "ti-lmr51420-datasheet", "inductor": B.IND, "eq": "ti-lmr51420 eq. 10 p18, eq. 12 and 13 p18",
       "ton_min": "ti-lmr51420 p5 tON(min) 70 ns typical, no minimum or maximum",
       "esr": "bucks.ESR_BOUND, the 10 mohm bound per capacitor of ana-01"}


# ---- the waveforms --------------------------------------------------------------------------------------------------
def fold(vout, vin, f):
    """Switching frequency after the minimum on-time: min(f, Vout / (VIN tON(min)))."""
    return min(f, vout / (vin * TON_MIN))


def ripple_pp(vout, vin, l_h, f):
    """Inductor current ripple, A peak to peak (eq. 10, p18)."""
    return vout * (vin - vout) / (vin * l_h * f)


def current_harmonic(di_pp, d, n):
    """Amplitude (peak, A) of harmonic n of a triangular inductor current of peak to peak di_pp and duty d."""
    return di_pp * abs(math.sin(n * math.pi * d)) / (n * n * math.pi ** 2 * d * (1 - d))


def z_cap(c_f, esr, f):
    """|ESR + 1 / (j 2 pi f C)|, ohm."""
    return math.hypot(esr, 1.0 / (2 * math.pi * f * c_f))


def one_point(vout, vin, l_h, fsw, c_uf, esr):
    """Everything one corner gives: the folded frequency, current ripple, duty, output pp, the harmonics and the fundamental voltage."""
    f = fold(vout, vin, fsw)
    di = ripple_pp(vout, vin, l_h, f)
    d = vout / vin
    c = c_uf * 1e-6
    i_n = {n: current_harmonic(di, d, n) for n in HARMONICS}
    return dict(vin_v=vin, vout_v=vout, l_uh=l_h * 1e6, fsw_nominal_hz=fsw, f_hz=f, folded=f < fsw, c_uf=c_uf, duty=d,
                di_pp_a=di, pp_c_v=di / (8 * f * c), pp_esr_v=di * esr, pp_v=di / (8 * f * c) + di * esr,
                i_harm_a=i_n, v1_v=i_n[1] * z_cap(c, esr, f), z1_ohm=z_cap(c, esr, f))


def rail_case(rail, case, l_nom_uh):
    """One rail in one case: the typical point, or the worst of every combination of the case's corners."""
    ev = B.evaluate(rail, l_nom_uh, "Y", case="ambient" if case == "typ" else case)
    vo, ov = ev["vout_v"], ev["output_ripple"]
    esr = ov["esr_ohm"]
    l_nom = l_nom_uh * 1e-6
    if case == "typ":
        p = one_point(vo["typ"], B.VIN_TYP, l_nom, FSW["typ"], ov["c_typ_uF"], esr)
        return dict(point=p, vout_v=vo["typ"], c_uf=ov["c_typ_uF"], esr_ohm=esr, n_corners=1)
    best = {}
    n = 0
    for vin, fsw, lt, v, c in itertools.product((B.VIN_MIN, B.VIN_TYP, B.VIN_MAX), (FSW["min"], FSW["typ"], FSW["max"]),
                                                (1 - L_TOL, 1.0, 1 + L_TOL), (vo["min"], vo["typ"], vo["max"]),
                                                (ov["c_min_uF"], ov["c_typ_uF"], ov["c_max_uF"])):
        n += 1
        p = one_point(v, vin, l_nom * lt, fsw, c, esr)
        for key in ("v1_v", "pp_v", "di_pp_a"):
            if key not in best or p[key] > best[key][key]:
                best[key] = p
    return dict(worst_v1=best["v1_v"], worst_pp=best["pp_v"], worst_di=best["di_pp_a"], vout_v=vo, c_uf=ov["c_min_uF"],
                esr_ohm=esr, n_corners=n)


# ---- the fold-back case of the 1.0 V buck -----------------------------------------------------------------------------
def foldback(rail="1V0", l_nom_uh=None):
    """The fold-back of a buck: the frequency and ripple at the three input voltages and the converter's nominal frequencies, the
    input voltage it starts at, the on-time at which it reaches the lowest sheet frequency, and a sensitivity to tON(min)."""
    l_nom_uh = l_nom_uh or B._loads.L_NOM_UH
    ev = B.evaluate(rail, l_nom_uh, "Y", case="local_worst")
    ov = ev["output_ripple"]
    vo = ev["vout_v"]
    l_h = l_nom_uh * 1e-6
    esr = ov["esr_ohm"]
    rows = []
    for vin in (B.VIN_MIN, B.VIN_TYP, B.VIN_MAX):
        for k in ("min", "typ", "max"):
            p = one_point(vo["typ"], vin, l_h, FSW[k], ov["c_min_uF"], esr)
            rows.append(dict(vin_v=vin, fsw_kind=k, fsw_nominal_hz=FSW[k], f_hz=p["f_hz"], folded=p["folded"],
                             di_pp_a=p["di_pp_a"], pp_v=p["pp_v"], v1_v=p["v1_v"]))
    start = {k: vo["typ"] / (FSW[k] * TON_MIN) for k in ("min", "typ", "max")}
    # the lowest frequency the loop settles at, over the corners (VIN max, Vout min, tON(min) typical): a tone for step 2
    f_low = fold(vo["min"], B.VIN_MAX, FSW["max"])
    sens = []
    for t_ns in (70.0, 80.0, 90.0, 100.0):
        t = t_ns * 1e-9
        f = min(FSW["max"], vo["typ"] / (B.VIN_MAX * t))
        di = (B.VIN_MAX - vo["typ"]) * t / l_h if f < FSW["max"] else ripple_pp(vo["typ"], B.VIN_MAX, l_h, f)
        sens.append(dict(ton_min_ns=t_ns, f_hz=f, di_pp_a=di, below_sheet_fsw_min=f < FSW["min"]))
    return dict(
        rail=rail, rows=rows, vin_start_v=start, f_low_typ_ton_hz=f_low,
        f_fold_at_vin_max_vout_typ_hz=vo["typ"] / (B.VIN_MAX * TON_MIN),
        tmin_for_fold_to_fmin_ns=vo["typ"] / (B.VIN_MAX * FSW["min"]) * 1e9,
        di_fold_pp_a=(B.VIN_MAX - vo["typ"]) * TON_MIN / l_h,
        ton_sensitivity=sens, ton_min_ns=TON_MIN * 1e9,
        note="tON(min) is a typical figure (70 ns, ti-lmr51420 p5) with no minimum or maximum, so a unit above it folds at a lower "
             "input voltage and to a lower frequency; ton_sensitivity is that sensitivity (the 80 to 100 ns rows are not a "
             "sheet limit). In the fold-back the on-time is the minimum, so the current ripple is (VIN - Vout) tON(min) / L and "
             "grows with VIN instead of falling with the frequency.")


# ---- the 12 V input -----------------------------------------------------------------------------------------------------
def input_tones(case, inp):
    """The 12 V input ripple of each buck in one case, from the local derated input capacitance of input12v.py."""
    out = {}
    for ref, rail in I12.RAIL_OF.items():
        c = inp["consumers"][ref]
        loads = B.rail_loads(rail)
        vo = B.vout_corners(rail, "ambient" if case == "typ" else case)
        n_caps = len(c["local"])
        esr = B.ESR_BOUND / max(n_caps, 1)
        if case == "typ":
            pts = [(vo["typ"], B.VIN_TYP, FSW["typ"], c["typ_uF"], loads["typ"])]
        else:
            pts = [(v, vin, f, cc, i) for v in (vo["min"], vo["typ"], vo["max"]) for vin in (B.VIN_MIN, B.VIN_TYP, B.VIN_MAX)
                   for f in (FSW["min"], FSW["typ"], FSW["max"]) for cc in (c["min_shown_uF"], c["typ_uF"])
                   for i in (loads["max"],) if cc > 0]
        best = None
        for v, vin, f_nom, c_uf, iout in pts:
            f = fold(v, vin, f_nom)
            d = v / vin
            i1 = 2 * iout * abs(math.sin(math.pi * d)) / math.pi
            cf = c_uf * 1e-6
            r = dict(vout_v=v, vin_v=vin, f_hz=f, c_uf=c_uf, iout_a=iout, duty=d, i1_a=i1,
                     pp_v=iout * d * (1 - d) / (cf * f), v1_v=i1 * z_cap(cf, esr, f), esr_ohm=esr)
            if best is None or r["v1_v"] > best["v1_v"]:
                best = r
        out[ref] = dict(rail=rail, n_caps=n_caps, local_caps=[x["ref"] for x in c["local"]], **best)
    return out


def input_currents(case, inp):
    """The input-current fundamental of each buck at each frequency of its range (ana-05 review fix). Per converter and per switching
    frequency (the sheet's minimum, typical and maximum; the typical case only the typical one) the corner of the case (Vout, VIN, and
    the maximum rail current) that gives the largest fundamental i1 = 2 Iout sin(pi D) / pi of the pulse train drawn from the 12 V node
    (the fold-back moves the frequency of a converter that folds: the row carries its own frequency). `v1_local_v` is the voltage that
    current makes across the local capacitors only (input12v.py's `local`, ana-01's ESR bound over them, no ESL): the upper bound used
    when the layout isolates those capacitors from the rest of the 12 V node (paths.py gives the model value on every capacitor of the
    netlist's /power/12V net)."""
    out = {}
    kinds = ("typ",) if case == "typ" else ("min", "typ", "max")
    for ref, rail in I12.RAIL_OF.items():
        c = inp["consumers"][ref]
        loads = B.rail_loads(rail)
        vo = B.vout_corners(rail, "ambient" if case == "typ" else case)
        esr = B.ESR_BOUND / max(len(c["local"]), 1)
        rows = []
        for k in kinds:
            if case == "typ":
                pts = [(vo["typ"], B.VIN_TYP, loads["typ"], c["typ_uF"])]
            else:
                pts = [(v, vin, loads["max"], cc) for v in (vo["min"], vo["typ"], vo["max"]) for vin in (B.VIN_MIN, B.VIN_TYP, B.VIN_MAX)
                       for cc in (c["min_shown_uF"], c["typ_uF"]) if cc > 0]
            best = None
            for v, vin, iout, c_uf in pts:
                f = fold(v, vin, FSW[k])
                d = v / vin
                i1 = 2 * iout * abs(math.sin(math.pi * d)) / math.pi
                r = dict(kind=k, f_nominal_hz=FSW[k], f_hz=f, folded=f < FSW[k], vout_v=v, vin_v=vin, iout_a=iout, duty=d, i1_a=i1,
                         c_local_uf=c_uf, esr_local_ohm=esr, v1_local_v=i1 * z_cap(c_uf * 1e-6, esr, f))
                if best is None or (round(i1, 12), r["v1_local_v"]) > (round(best["i1_a"], 12), best["v1_local_v"]):
                    best = r
            rows.append(best)
        out[ref] = rows
    return out


def input_12v(inp):
    res = {}
    for case in CASES:
        t = input_tones(case, inp)
        v1 = [x["v1_v"] for x in t.values()]
        pp = [x["pp_v"] for x in t.values()]
        res[case] = dict(tones=t, v1_sum_v=sum(v1), v1_rss_v=math.sqrt(sum(x * x for x in v1)), pp_sum_v=sum(pp),
                         currents=input_currents(case, inp))
    return dict(cases=res, rail_net=I12.RAIL, cap_rated_v=25.0,
                note="`tones`: per converter, the voltage on the local derated capacitance of input12v.py only (the netlist does not say "
                     "which capacitor serves which converter; those within 8 mm on the board), the ESR bound of ana-01 over the capacitors "
                     "counted, ESL and the board's inductance left out: an upper bound on the 12 V ripple that holds when the layout "
                     "isolates those capacitors from the rest of the node. `currents`: the input-current fundamental of each converter at "
                     "each frequency of its range (0.95 to 1.25 MHz), which paths.py drives into every capacitor the netlist puts on "
                     "/power/12V (the model value). The three converters are separate tones (each at its own frequency).")


# ---- build ------------------------------------------------------------------------------------------------------------------
def build():
    bad = B.check_expected()
    assert not bad, bad
    l_nom = B._loads.L_NOM_UH
    inp = I12.input_capacitance()
    out = dict(source="analysis/31_power/bucks.py and input12v.py (ana-01), spectrum and fold-back in this file",
               cases=B.CASE_TEXT, rated_max_c=B.R_T_MAX_C, harmonics=list(HARMONICS), sources=SRC,
               vin_v=dict(min=B.VIN_MIN, typ=B.VIN_TYP, max=B.VIN_MAX), fsw_hz=dict(FSW), ton_min_s=TON_MIN, l_nom_uh=l_nom,
               l_tol=L_TOL, rails={})
    for rail in RAILS:
        out["rails"][rail] = dict(buck=B.BUCKS[rail], inductor=B.INDUCTOR_OF[rail],
                                  cases={c: rail_case(rail, c, l_nom) for c in CASES})
    out["foldback_1v0"] = foldback("1V0", l_nom)
    out["foldback_all"] = {r: foldback(r, l_nom)["vin_start_v"] for r in RAILS}
    out["input_12v"] = input_12v(inp)
    out["summary"] = summary(out)
    return out


def summary(d):
    s = {}
    for rail, r in d["rails"].items():
        c = r["cases"]
        s[rail] = dict(
            pp_typ_mv=c["typ"]["point"]["pp_v"] * 1e3, v1_typ_mv=c["typ"]["point"]["v1_v"] * 1e3,
            pp_worst_ambient_mv=c["ambient"]["worst_pp"]["pp_v"] * 1e3, pp_worst_local_mv=c["local_worst"]["worst_pp"]["pp_v"] * 1e3,
            v1_worst_ambient_mv=c["ambient"]["worst_v1"]["v1_v"] * 1e3, v1_worst_local_mv=c["local_worst"]["worst_v1"]["v1_v"] * 1e3,
            di_worst_local_ma=c["local_worst"]["worst_di"]["di_pp_a"] * 1e3,
            f_tone_hz=dict(min=FSW["min"], max=FSW["max"]),
            v1_worst_corner=dict(f_mhz=c["local_worst"]["worst_v1"]["f_hz"] / 1e6, vin_v=c["local_worst"]["worst_v1"]["vin_v"],
                                 c_uf=c["local_worst"]["worst_v1"]["c_uf"], folded=c["local_worst"]["worst_v1"]["folded"]))
    fb = d["foldback_1v0"]
    s["foldback_1v0"] = dict(vin_start_fsw_max_v=fb["vin_start_v"]["max"], vin_start_fsw_typ_v=fb["vin_start_v"]["typ"],
                             f_fold_vin_max_mhz=fb["f_fold_at_vin_max_vout_typ_hz"] / 1e6, f_low_mhz=fb["f_low_typ_ton_hz"] / 1e6,
                             di_fold_ma=fb["di_fold_pp_a"] * 1e3, tmin_to_fmin_ns=fb["tmin_for_fold_to_fmin_ns"])
    i12 = d["input_12v"]["cases"]
    s["input_12v"] = {c: dict(v1_sum_mv=i12[c]["v1_sum_v"] * 1e3, v1_rss_mv=i12[c]["v1_rss_v"] * 1e3, pp_sum_mv=i12[c]["pp_sum_v"] * 1e3,
                              per_buck_v1_mv={u: t["v1_v"] * 1e3 for u, t in i12[c]["tones"].items()}) for c in CASES}
    return s


def check(d):
    assert not B.check_expected()
    order = ("ambient", "local_typ", "local_worst")
    for rail, r in d["rails"].items():
        c = r["cases"]
        assert c["typ"]["point"]["pp_v"] > 0, rail
        for key in ("worst_v1", "worst_pp", "worst_di"):
            v = [c[k][key]["v1_v" if key == "worst_v1" else "pp_v" if key == "worst_pp" else "di_pp_a"] for k in order]
            assert v[0] <= v[1] * (1 + 1e-12) <= v[2] * (1 + 2e-12), (rail, key, v)
        assert c["typ"]["point"]["pp_v"] <= c["ambient"]["worst_pp"]["pp_v"], rail
        assert c["typ"]["point"]["v1_v"] <= c["ambient"]["worst_v1"]["v1_v"], rail
        # the corner search agrees with ana-01's output ripple where the fold-back does not bind (the worst is at the lowest frequency)
        ev = B.evaluate(rail, B._loads.L_NOM_UH, "Y", case="local_worst")["output_ripple"]
        assert math.isclose(c["local_worst"]["worst_pp"]["pp_v"], ev["dv_worst_v"], rel_tol=1e-9), (rail, ev["dv_worst_v"])
    assert d["foldback_1v0"]["vin_start_v"]["max"] < B.VIN_MAX, "the 1V0 buck is expected to fold back inside the input range"
    for rail in ("3V8", "5V6"):
        assert d["foldback_all"][rail]["max"] > B.VIN_MAX, f"{rail} would fold back inside the input range"
    for c in CASES:
        assert d["input_12v"]["cases"][c]["v1_sum_v"] >= d["input_12v"]["cases"][c]["v1_rss_v"] > 0
    assert (d["input_12v"]["cases"]["typ"]["v1_sum_v"] <= d["input_12v"]["cases"]["ambient"]["v1_sum_v"])
    return True


def show(d):
    for rail, r in d["rails"].items():
        c = r["cases"]
        print(f"{rail} {r['buck']} L {r['inductor']}: ripple at the switching frequency")
        p = c["typ"]["point"]
        print(f"   typ: VIN {p['vin_v']:g} V fsw {p['f_hz'] / 1e6:.2f} MHz dIL {p['di_pp_a'] * 1e3:.1f} mA, C {p['c_uf']:.0f} uF, "
              f"pp {p['pp_v'] * 1e3:.3f} mV, fundamental {p['v1_v'] * 1e3:.3f} mV; current harmonics (mA) "
              + " ".join(f"{n}:{a * 1e3:.1f}" for n, a in p["i_harm_a"].items()))
        for k in ("ambient", "local_typ", "local_worst"):
            w, q = c[k]["worst_v1"], c[k]["worst_pp"]
            print(f"   {k:11s}: fundamental {w['v1_v'] * 1e3:.3f} mV (VIN {w['vin_v']:g} V, {w['f_hz'] / 1e6:.2f} MHz"
                  f"{' folded' if w['folded'] else ''}, C {w['c_uf']:.1f} uF, L {w['l_uh']:.1f} uH, Vout {w['vout_v']:.3f} V); "
                  f"pp {q['pp_v'] * 1e3:.3f} mV ({q['c_uf']:.1f} uF, {q['f_hz'] / 1e6:.2f} MHz)")
    fb = d["foldback_1v0"]
    print("1V0 fold-back: starts above VIN " + ", ".join(f"{v:.2f} V (fsw {k})" for k, v in fb["vin_start_v"].items())
          + f"; at VIN max settles at {fb['f_fold_at_vin_max_vout_typ_hz'] / 1e6:.3f} MHz, dIL {fb['di_fold_pp_a'] * 1e3:.1f} mA; "
          f"reaches the sheet's {FSW['min'] / 1e6:g} MHz at tON(min) {fb['tmin_for_fold_to_fmin_ns']:.0f} ns")
    for r in fb["rows"]:
        print(f"   VIN {r['vin_v']:g} V, fsw {r['fsw_kind']:3s} {r['fsw_nominal_hz'] / 1e6:.2f} -> {r['f_hz'] / 1e6:.3f} MHz"
              f"{' (fold)' if r['folded'] else ''}: dIL {r['di_pp_a'] * 1e3:.1f} mA, pp {r['pp_v'] * 1e3:.3f} mV")
    for c in CASES:
        i = d["input_12v"]["cases"][c]
        print(f"12 V input, {c}: " + ", ".join(f"{u} {t['v1_v'] * 1e3:.1f} mV (pp {t['pp_v'] * 1e3:.1f}, {t['f_hz'] / 1e6:.2f} MHz, "
                                              f"C {t['c_uf']:.2f} uF)" for u, t in i["tones"].items())
              + f"; sum {i['v1_sum_v'] * 1e3:.1f} mV, rss {i['v1_rss_v'] * 1e3:.1f} mV")


def headlines(d):
    s = d["summary"]
    out = []
    for rail in RAILS:
        x = s[rail]
        out += [(f"{rail}: ripple pp, typical", x["pp_typ_mv"], "mV"),
                (f"{rail}: ripple pp, worst over tolerance, supply, ambient", x["pp_worst_ambient_mv"], "mV"),
                (f"{rail}: ripple pp, worst at the local temperature", x["pp_worst_local_mv"], "mV"),
                (f"{rail}: tone at the switching frequency, typical", x["v1_typ_mv"], "mV"),
                (f"{rail}: tone at the switching frequency, worst", x["v1_worst_local_mv"], "mV"),
                (f"{rail}: inductor current ripple, worst", x["di_worst_local_ma"], "mA")]
    f = s["foldback_1v0"]
    out += [("1V0 fold-back starts above (fsw max)", f["vin_start_fsw_max_v"], "V"),
            ("1V0 fold-back frequency at VIN max", f["f_fold_vin_max_mhz"], "MHz"),
            ("1V0 current ripple in fold-back at VIN max", f["di_fold_ma"], "mA")]
    for c in CASES:
        x = s["input_12v"][c]
        out += [(f"12 V input tones, sum of three, {c}", x["v1_sum_mv"], "mV"), (f"12 V input, sawtooth pp sum, {c}", x["pp_sum_mv"], "mV")]
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="sources", here=HERE, build=build, check=check, headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d)}, show=show)


if __name__ == "__main__":
    sys.exit(main())
