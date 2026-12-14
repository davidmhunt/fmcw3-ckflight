"""ana-01 step 6: the 12 V input of the 2-RX (finding P4): the derated input capacitance against the LMR51420 and TPS7A49
recommendations, a hot-plug overshoot estimate against the 25 V capacitors, the jack and the regulator maximum, what a
reversed or over-voltage adapter does, and the protection options for the register.

Every part value, net and part number comes from the netlist (netlist.py); the position of each part from
sim/part_positions.json (step 5, read from the board file); the 12 V input range from limits.yaml (REQ-06); the loads from
sim/loads.json and the U21 headroom from sim/regulators.json. The checks:

  input capacitance  Per consumer of the 12 V rail (U17, U18, U19 and U21), the capacitors within LOCAL_MM of it on the board
                     (the netlist does not say which capacitor serves which converter), derated: the Samsung DC-bias curve at
                     the 12 V input (dcbias_cl21a106.csv, bucks.py), the tolerance letter, the X5R class limit and the
                     curve's reading error (as regulators.py: a capacitor with no curve takes the bounded loss of bucks.keep_min,
                     never zero). Against the LMR51420's "4.7 uF or higher" high-frequency decoupling capacitor (ti-lmr51420,
                     9.2.2.6, p19) and the TPS7A49's CIN of 2.2 uF minimum (ti-tps7a49 p5); the net total (all capacitors on
                     the rail, after the bead) is given beside it, with the 10 uF at the jack before FB11. The voltage rating
                     against the maximum input voltage and against the sheet's "twice the maximum input voltage" (p19). The
                     input ripple of each buck, dV = Iout D (1 - D) / (C fsw), at the derated local capacitance (an estimate:
                     the equation is the usual charge balance of a buck's input capacitor, not a sheet equation).
  hot plug           A series L (the adapter cable), R (cable and the jack contact) and the capacitance behind the jack, stepped
                     to the supply at its highest voltage. The capacitance is the DC-bias curve's: the charge is Q(v) = integral
                     of C(v) dv, so a ceramic that loses 82 % at 12 V rings harder than a constant C. Two nodes: the jack node
                     (C64 alone, before FB11) and the whole input lumped (C64 and the rail's capacitors, the bead ignored).
                     The BOUND is R = 0: the energy balance Vin Q(vp) = integral of v dQ, independent of L (and, for a constant
                     capacitance, the familiar 2 Vin). The ESTIMATE is an RLC step with a cable L and R the sheets do not give
                     (assumed ranges, stated in `assumptions`); the series resistance that holds the peak under 24 V (the jack)
                     and 25 V (the capacitors) is given, which needs no knowledge of the cable.
  faults             The over-voltage at which each part on the 12 V net reaches its limit (the lowest first), and a reversed
                     adapter against each part's minimum voltage; what the sheets do not say (the reverse current a pin
                     survives).
  options            Series Schottky, series P-FET, TVS, fuse, an electrolytic damper (Middlebrook) and more ceramics, each with
                     the number that sizes it and its effect on the checks above and on the U21 headroom (the closest to its
                     limit at the lowest input). Part choice is the user's: these are sizing windows, not parts.

Run: ./run python3 analysis/31_power/input12v.py [--check] [--show]   (writes sim/input12v.json)
"""
import argparse
import bisect
import csv
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
import bucks as B  # noqa: E402
import datasheet as DS  # noqa: E402
import netlist  # noqa: E402

NL = B.NL
DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
OUT = DATA / "sim" / "input12v.json"
LOADS = DATA / "sim" / "loads.json"
REGS = DATA / "sim" / "regulators.json"
POS = DATA / "sim" / "part_positions.json"
AUDIT = DATA / "temperature_audit.csv"

RAIL = "/power/12V"
VIN_MIN, VIN_TYP, VIN_MAX = B.VIN_MIN, B.VIN_TYP, B.VIN_MAX
LOCAL_MM = 8.0                       # a capacitor within this distance of a converter is that converter's (board position)

LMR, TPS, CUI, KT, CL21, CL10, TDK = ("ti-lmr51420-datasheet", "ti-tps7a49-datasheet", "cui-pj-102ah-datasheet",
                                      "kento-kt-0603-led-datasheet", "dk-cl21a106kaynnne", "dk-cl10a105kb8nnnc",
                                      "tdk-mpz2012s101a-datasheet")
# what the model depends on, from the netlist: checked when this builds (tests/test_power.py repeats it)
EXPECTED_RAIL_CAPS = {"C60": "10u", "C61": "10u", "C62": "10u", "C70": "10u", "C71": "10u", "C89": "1u"}
EXPECTED_JACK_CAPS = {"C64": "10u"}
CONSUMERS = ("U17", "U18", "U19", "U21")
RAIL_OF = {"U17": "1V0", "U18": "3V8", "U19": "5V6"}
RATED_V = {"CL21A106KAYNNNE": (25.0, CL21, 1), "CL10A105KB8NNNC": (50.0, CL10, 1)}
# recommended input capacitance (uF): (value, source, page, text)
REC = {r: (DS.LMR_CIN_REC_UF, LMR, 19, "9.2.2.6: high frequency decoupling capacitor 4.7 uF or higher, X5R or X7R, voltage rating above the "
                         "maximum input voltage and, to allow for derating, twice the maximum input voltage")
       for r in ("U17", "U18", "U19")}
REC["U21"] = (DS.TPS_CIN_MIN, TPS, 5, "6.3 recommended operating conditions: CIN 2.2 uF minimum, 10 uF nominal")
ABS = {"LMR": dict(vin_op_max=DS.LMR_VIN_OP_MAX, vin_abs_max=DS.LMR_VIN_ABS_MAX, vin_abs_min=DS.LMR_VIN_ABS_MIN, src=[LMR, 4, "7.1 VIN -0.3 to 38 V; recommended VIN 4.5 to 36 V"]),
       "TPS": dict(vin_op_max=DS.TPS_VIN_OP[1], vin_abs_max=DS.TPS_VIN_ABS_MAX, vin_abs_min=DS.TPS_VIN_ABS_MIN, src=[TPS, 5, "6.1 IN pin to GND -0.3 to 36 V; 6.3 VIN 3 to 35 V"])}
JACK = dict(v_rated=DS.JACK_V_RATED, i_rated=5.0, r_contact=(0.030, 0.050), src=[CUI, 1, "rated input voltage 24 Vdc, rated current 5 A, "
                                                                               "contact resistance 30 mohm (closed circuit) to 50 mohm (to the plug)"])
LED = dict(vr=5.0, if_dc=25e-3, vf_max=2.4, src=[KT, 3, "VR 5 V, DC forward current 25 mA; VF 1.8 to 2.4 V at 20 mA (p1, p2)"])
FB11 = dict(i_rated=DS.FB11_I_RATED, dcr_max=DS.FB11_DCR_MAX, src=[TDK, 1, "MPZ2012S101AT000: rated current 4 A, DC resistance 0.020 ohm max; no rated "
                                                      "voltage in the sheet"])
# the cable of the adapter is not on file: assumed ranges (an estimate; the R = 0 bound does not use them)
ASSUME = dict(
    l_uh=(0.5, 1.0, 2.0), r_ohm=(0.03, 0.10, 0.20, 0.40), l_central_uh=1.0, r_central_ohm=0.10,
    basis="no adapter or cable data is on file. L: a twisted two-wire lead is about 0.5 to 1 uH per metre, so 0.5 to 2 uH for "
          "a lead of about 1 to 2 m (general figure, not a sheet). R: the jack contact 30 to 50 mohm (cui p1) plus the "
          "conductors of a 22 AWG lead of about 1.5 m (about 0.1 ohm out and back) plus the adapter's output impedance; "
          "0.03 ohm is the contact alone, the least that can be in the path.")


def check_expected(nl=NL):
    bad = []
    for net, want in ((RAIL, EXPECTED_RAIL_CAPS), (nl.byref["FB11"]["1"], EXPECTED_JACK_CAPS)):
        have = {}
        for r, p in nl.nets[net]:
            if r[0] == "C" and [n for pp, n in nl.byref[r].items() if pp != p] == ["GND"]:
                have[r] = nl.comps[r]["value"]
        if have != want:
            bad.append(f"capacitors to ground on {net}: {sorted(have.items())} differ from the model's {sorted(want.items())}")
    if nl.byref["FB11"].get("2") != RAIL:
        bad.append("FB11 pin 2 is not on /power/12V")
    if nl.byref.get("CON2", {}).get("1") != nl.byref["FB11"]["1"]:
        bad.append("CON2 pin 1 is not on the jack side of FB11")
    if nl.comps["CON2"]["mpn"] != "PJ-102AH":
        bad.append(f"CON2: MPN {nl.comps['CON2']['mpn']!r}, model expects PJ-102AH")
    if nl.comps["FB11"]["mpn"] != "MPZ2012S101AT000":
        bad.append(f"FB11: MPN {nl.comps['FB11']['mpn']!r}, model expects MPZ2012S101AT000")
    for ref in CONSUMERS:
        if RAIL not in nl.byref[ref].values():
            bad.append(f"{ref} is not on {RAIL}")
    for ref in ("U17", "U18", "U19"):
        if nl.comps[ref]["mpn"] != "LMR51420YFDDCR":
            bad.append(f"{ref}: MPN {nl.comps[ref]['mpn']!r}, model expects LMR51420YFDDCR")
    if nl.comps["U21"]["mpn"] != "TPS7A4901DGNR":
        bad.append("U21 is not the TPS7A4901DGNR")
    for ref, mpn in (("C60", "CL21A106KAYNNNE"), ("C64", "CL21A106KAYNNNE"), ("C89", "CL10A105KB8NNNC")):
        if nl.comps[ref]["mpn"] != mpn:
            bad.append(f"{ref}: MPN {nl.comps[ref]['mpn']!r}, model expects {mpn}")
    # the LED branch: R25 from 12V to D3, D3 to ground (a reversed supply puts 12 V across it the wrong way)
    if nl.byref["R25"].get("1") != RAIL or nl.byref["R25"].get("2") != nl.byref["D3"].get("2") or nl.byref["D3"].get("1") != "GND":
        bad.append("R25 / D3 is not the 12 V LED branch the model expects")
    return bad


# ---------------------------------------------------------------- capacitance
def cap_corners(ref, v_hi=VIN_MAX, v_typ=VIN_TYP, v_lo=VIN_MIN):
    """One capacitor of the netlist, uF: nominal, typ (at the typical bias), min_shown (bucks.keep_min for a part with no curve, at the highest
    input, worst tolerance and class), min_upper (a part with no curve at tolerance and class only) and max. The convention
    of regulators.out_caps."""
    c = netlist.farads(NL.comps[ref]["value"]) * 1e6
    tol, cls, rd = B.cap_tol(ref), B.X5R_TCC, 0.02
    curve = NL.comps[ref]["mpn"] == B.BIAS_CURVE_MPN
    if curve:
        lo = max(0.0, c * (1 + B.bias_change(v_hi) - rd) * (1 - tol) * (1 - cls))
        return dict(ref=ref, nominal=c, typ=c * (1 + B.bias_change(v_typ)), min_shown=lo, min_upper=lo,
                    max=c * (1 + B.bias_change(v_lo) + rd) * (1 + tol) * (1 + cls), has_curve=True, tol=tol,
                    mpn=NL.comps[ref]["mpn"], bias_at_typ=B.bias_change(v_typ), bias_at_max_in=B.bias_change(v_hi))
    # ana-01 audit: a part with no curve takes the bounded rule of bucks.keep_min (never zero)
    return dict(ref=ref, nominal=c, typ=c, min_shown=c * B.keep_min(ref, v_hi) * (1 - tol) * (1 - cls), min_upper=c * (1 - tol) * (1 - cls), max=c * (1 + tol) * (1 + cls),
                has_curve=False, tol=tol, mpn=NL.comps[ref]["mpn"], bias_at_typ=None, bias_at_max_in=None)


def _caps(net):
    out = []
    for r, p in sorted(NL.nets[net], key=lambda x: (len(x[0]), x[0])):
        if r[0] == "C" and [n for pp, n in NL.byref[r].items() if pp != p] == ["GND"] and NL.comps[r]["value"] != "DNP":
            out.append(r)
    return out


def _sum(rows, k):
    return sum(r[k] for r in rows)


def _positions():
    return json.loads(POS.read_text())["parts"]


def _dist(pos, a, b):
    return math.hypot(pos[a]["x_mm"] - pos[b]["x_mm"], pos[a]["y_mm"] - pos[b]["y_mm"])


def ripple_in_pp(vout, vin, iout, c_uf, fsw):
    """Input-capacitor ripple of a buck, V p-p: the charge it supplies in the on-time, Iout D (1 - D) / (C fsw) (ESR and
    ESL left out); D = Vout / Vin."""
    d = vout / vin
    return iout * d * (1 - d) / (c_uf * 1e-6 * fsw)


def input_capacitance():
    pos = _positions()
    jack_net = NL.byref["FB11"]["1"]
    rail_caps = {r: cap_corners(r) for r in _caps(RAIL)}
    jack_caps = {r: cap_corners(r) for r in _caps(jack_net)}
    loads = json.loads(LOADS.read_text())
    rails_a = {k: v / 1000.0 for k, v in loads["budget"]["with_floor"]["max"]["rails_mA"].items()}
    res = dict(local_mm=LOCAL_MM, consumers={})
    for ref in CONSUMERS:
        loc = [rail_caps[r] for r in rail_caps if _dist(pos, r, ref) <= LOCAL_MM]
        for x in loc:
            x["dist_mm"] = round(_dist(pos, x["ref"], ref), 1)
        rec, src, page, text = REC[ref]
        mn, up, ty, nom, mx = (_sum(loc, k) for k in ("min_shown", "min_upper", "typ", "nominal", "max"))
        rated = [RATED_V[x["mpn"]][0] for x in loc]
        d = dict(ref=ref, recommendation_uF=rec, recommendation_src=[src, page, text], local=loc, nominal_uF=nom,
                 typ_uF=ty, min_shown_uF=mn, min_upper_uF=up, max_uF=mx,
                 nominal_meets=nom >= rec, typ_meets=ty >= rec, worst_meets=mn >= rec, worst_possible=up >= rec,
                 short_by_worst_uF=max(0.0, rec - mn), ratio_typ=ty / rec, ratio_worst=mn / rec,
                 rating_v=min(rated) if rated else None)
        if ref in RAIL_OF:
            rail = RAIL_OF[ref]
            vo = B.vout_corners(rail)["typ"]
            fmin = B.FSW["Y"]["min"]
            i = rails_a[rail]
            d["ripple"] = dict(rail=rail, vout_v=vo, iout_max_a=i, fsw_hz=fmin,
                               at_typ_mv=ripple_in_pp(vo, VIN_TYP, i, ty, fmin) * 1e3,
                               at_worst_mv=ripple_in_pp(vo, VIN_MAX, i, mn, fmin) * 1e3 if mn > 0 else None,
                               basis="Iout D (1 - D) / (C fsw), Iout the maximum rail current with the QPA9501 floor, C the derated "
                                     "local capacitance, fsw the minimum (0.95 MHz); D at the input voltage of the case")
        res["consumers"][ref] = d
    # the net totals
    rail_list = list(rail_caps.values())
    jack_list = list(jack_caps.values())
    res["rail_total"] = dict(refs=list(rail_caps), nominal_uF=_sum(rail_list, "nominal"), typ_uF=_sum(rail_list, "typ"),
                             min_shown_uF=_sum(rail_list, "min_shown"), min_upper_uF=_sum(rail_list, "min_upper"),
                             max_uF=_sum(rail_list, "max"))
    res["jack_node"] = dict(refs=list(jack_caps), nominal_uF=_sum(jack_list, "nominal"), typ_uF=_sum(jack_list, "typ"),
                            min_shown_uF=_sum(jack_list, "min_shown"), max_uF=_sum(jack_list, "max"),
                            bead_note="C64 sits before FB11; behind it the rail's capacitors are reached through the bead "
                                      "(0.020 ohm max DC, a few ohm at the ring frequency's harmonics)")
    need = sum(REC[r][0] for r in ("U17", "U18", "U19")) + REC["U21"][0]
    res["all_consumers"] = dict(recommended_total_uF=need, rail_typ_meets=res["rail_total"]["typ_uF"] >= need,
                                rail_worst_meets=res["rail_total"]["min_shown_uF"] >= need,
                                rail_typ_with_jack_uF=res["rail_total"]["typ_uF"] + res["jack_node"]["typ_uF"],
                                rail_worst_with_jack_uF=res["rail_total"]["min_shown_uF"] + res["jack_node"]["min_shown_uF"])
    # the voltage rating of every capacitor on the input
    v = []
    for r in list(rail_caps) + list(jack_caps):
        rv, sid, pg = RATED_V[NL.comps[r]["mpn"]]
        v.append(dict(ref=r, value=NL.comps[r]["value"], rated_v=rv, applied_max_v=VIN_MAX, ratio=rv / VIN_MAX,
                      above_max=rv > VIN_MAX, twice_max_v=2 * VIN_MAX, meets_twice=rv >= 2 * VIN_MAX,
                      short_of_twice_v=max(0.0, 2 * VIN_MAX - rv), src=[sid, pg, "rated voltage of the part number"]))
    res["voltage_rating"] = v
    res["claim_check"] = dict(
        text="P4: the 25 V ceramics act as about 2 uF each at 12 V",
        typ_uF_each_at_12v=cap_corners("C60")["typ"], min_uF_each_at_12p6v=cap_corners("C60")["min_shown"],
        loss_typ_pct=-B.bias_change(VIN_TYP) * 100)
    # the number of the fitted part needed per converter to reach the recommendation at the worst case
    one = cap_corners("C60")["min_shown"]
    res["more_ceramics"] = dict(part="CL21A106KAYNNNE (10 uF 25 V X5R 0805, the part fitted)", min_each_uF=one,
                                n_for_4p7_worst=math.ceil(4.7 / one), n_for_2p2_worst=math.ceil(2.2 / one),
                                note="only this part has a DC-bias curve on file, so only it can be sized; a 50 V part of the "
                                     "same value loses less at 12 V (the bias loss falls with the rated voltage) but has no "
                                     "curve here")
    return res


# ---------------------------------------------------------------- hot plug
def _interp(x, xs, ys):
    """Linear interpolation, held at the ends (numpy-free: the model runs with ./run python3)."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    k = bisect.bisect_right(xs, x)
    x0, x1 = xs[k - 1], xs[k]
    return ys[k - 1] + (ys[k] - ys[k - 1]) * (x - x0) / (x1 - x0)


_STEP = 0.005
_V = [i * _STEP for i in range(int(60.0 / _STEP) + 1)]
_BV, _BC = [x[0] for x in B.BIAS], [x[1] / 100 for x in B.BIAS]
_BIAS = [_interp(min(v, 25.0), _BV, _BC) for v in _V]


class Node:
    """The capacitance behind the jack as a charge-voltage curve: c_curve uF of the DC-bias part (C(v) = c (1 + b(v)), the
    curve held at its 25 V value above 25 V) and c_flat uF of constant capacitance, both times `scale` (the tolerance and class
    corner). Q(v) = integral of C dv, in coulomb (trapezoid on a 5 mV grid); v(q) by interpolation."""

    def __init__(self, c_curve_uf, c_flat_uf=0.0, scale=1.0):
        self.c_curve, self.c_flat, self.scale = c_curve_uf, c_flat_uf, scale
        c = [scale * 1e-6 * (c_curve_uf * (1.0 + b) + c_flat_uf) for b in _BIAS]
        self.q = [0.0]
        self.u = [0.0]
        for k in range(1, len(_V)):
            self.q.append(self.q[-1] + (c[k] + c[k - 1]) / 2 * _STEP)
            self.u.append(self.u[-1] + (_V[k] + _V[k - 1]) / 2 * (self.q[k] - self.q[k - 1]))
        self.c0 = c[0]

    def v_of_q(self, q):
        return _interp(q, self.q, _V)

    def q_of_v(self, v):
        return _interp(v, _V, self.q)

    def energy(self, v):
        """integral of v dQ from 0 to v: the energy stored at v, J."""
        return _interp(v, _V, self.u)


def scale_c(node, v):
    return node.scale * 1e-6 * (node.c_curve * (1.0 + _interp(min(v, 25.0), _BV, _BC)) + node.c_flat)


def hot_plug(node, vin, l_h, r_ohm, damper=None, periods=3.0):
    """Step vin into series L and R and the node (damper = (Cd farad, Rd ohm) a series-RC branch across the node). RK4 on
    (i, q, vd). Returns the first peak voltage, the peak current and the time of the peak. The end of the run is the first
    maximum of the node voltage (it falls by 2 % of the peak) or `periods` periods of the undamped ring."""
    c_fast = scale_c(node, 12.0)
    t_ring = 2 * math.pi * math.sqrt(l_h * max(c_fast, 1e-9))
    dt = t_ring / 600.0
    cd, rd = damper if damper else (None, None)

    def f(s):
        i, q, vd = s
        v = node.v_of_q(q)
        di = (vin - r_ohm * i - v) / l_h
        if damper:
            idamp = (v - vd) / rd
            return (di, i - idamp, idamp / cd)
        return (di, i, 0.0)

    def axpy(a, x, y):
        return tuple(ai * a + yi for ai, yi in zip(x, y))

    s = (0.0, 0.0, 0.0)
    vmax, imax, tpk, t = 0.0, 0.0, 0.0, 0.0
    t_end = periods * t_ring * (1.0 if not damper else 6.0)
    while t < t_end:
        k1 = f(s)
        k2 = f(axpy(dt / 2, k1, s))
        k3 = f(axpy(dt / 2, k2, s))
        k4 = f(axpy(dt, k3, s))
        s = tuple(si + dt / 6 * (a + 2 * b + 2 * c + d) for si, a, b, c, d in zip(s, k1, k2, k3, k4))
        t += dt
        v = node.v_of_q(s[1])
        imax = max(imax, s[0])
        if v > vmax:
            vmax, tpk = v, t
        elif v < 0.98 * vmax and vmax > vin:
            break
    return dict(v_peak=vmax, i_peak=imax, t_peak_s=tpk)


def bound_energy(node, vin):
    """The R = 0 peak by the energy balance Vin Q(vp) = integral of v dQ (bisection): independent of L."""
    lo, hi = vin, 59.9
    f = lambda vp: vin * node.q_of_v(vp) - node.energy(vp)
    for _ in range(60):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def r_for_peak(node, vin, l_h, target):
    """Series resistance at which the first peak is `target` volts (bisection; the peak falls as R rises)."""
    lo, hi = 0.0, 5.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if hot_plug(node, vin, l_h, mid)["v_peak"] > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def hot_plug_analysis():
    corner = (1 - 0.10) * (1 - B.X5R_TCC)             # tolerance letter K and the X5R class: the least capacitance
    nodes = dict(
        jack=dict(label="jack node (C64 alone, before FB11)", n_curve=1, n_flat=0.0),
        input=dict(label="whole input lumped (C64 and the rail's capacitors, the bead ignored)", n_curve=6, n_flat=1.0))
    out = dict(vin_v=VIN_MAX, scale_min=corner, assumptions=ASSUME, nodes={},
               curve_note="the Samsung curve is a small-signal capacitance at a static bias, read to 25 V (the rated voltage); a "
                          "ring above 25 V uses its 25 V value held flat (an assumption: the ceramic is outside its rating "
                          "there), and the charge is taken as the integral of that capacitance. The peaks above 25 V are "
                          "therefore estimates with an uncertainty of tens of percent; that the peak exceeds 25 V is not "
                          "sensitive to it (the constant-capacitance bound alone is 25.2 V)")
    limits = dict(jack_v=JACK["v_rated"], cap_v=25.0, buck_v=ABS["LMR"]["vin_abs_max"], buck_op_v=ABS["LMR"]["vin_op_max"],
                  u21_v=ABS["TPS"]["vin_abs_max"], u21_op_v=ABS["TPS"]["vin_op_max"])
    out["limits"] = dict(**limits, srcs=dict(jack=JACK["src"], caps=[CL21, 1, "rated voltage 25 V"], buck=ABS["LMR"]["src"],
                                             u21=ABS["TPS"]["src"]))
    for key, spec in nodes.items():
        nom = Node(spec["n_curve"] * 10.0, spec["n_flat"], 1.0)
        low = Node(spec["n_curve"] * 10.0, spec["n_flat"], corner)
        linear = Node(0.0, spec["n_curve"] * 10.0 + spec["n_flat"], 1.0)
        rec = dict(label=spec["label"], c_zero_bias_uF=nom.c0 * 1e6, c_at_12v_nominal_uF=scale_c(nom, 12.0) * 1e6,
                   c_at_12v_min_uF=scale_c(low, 12.0) * 1e6,
                   bound_linear_v=2 * VIN_MAX, bound_dcbias_v=bound_energy(nom, VIN_MAX),
                   bound_dcbias_ratio=bound_energy(nom, VIN_MAX) / VIN_MAX, grid=[])
        for l_uh in ASSUME["l_uh"]:
            for r in ASSUME["r_ohm"]:
                h = hot_plug(low, VIN_MAX, l_uh * 1e-6, r)
                rec["grid"].append(dict(l_uh=l_uh, r_ohm=r, **{k: h[k] for k in ("v_peak", "i_peak", "t_peak_s")}))
        c = hot_plug(low, VIN_MAX, ASSUME["l_central_uh"] * 1e-6, ASSUME["r_central_ohm"])
        rec["central"] = dict(l_uh=ASSUME["l_central_uh"], r_ohm=ASSUME["r_central_ohm"], **c)
        rec["r_for_24v_l1_ohm"] = r_for_peak(low, VIN_MAX, 1e-6, limits["jack_v"])
        rec["r_for_25v_l1_ohm"] = r_for_peak(low, VIN_MAX, 1e-6, limits["cap_v"])
        rec["r_for_24v_l2_ohm"] = r_for_peak(low, VIN_MAX, 2e-6, limits["jack_v"])
        rec["linear_check"] = dict(
            v_peak_rlc_closed_form=_rlc_peak(VIN_MAX, 1e-6, 0.10, scale_c(Node(0.0, spec["n_curve"] * 10.0 + spec["n_flat"], corner), 0.0)),
            v_peak_model=hot_plug(Node(0.0, spec["n_curve"] * 10.0 + spec["n_flat"], corner), VIN_MAX, 1e-6, 0.10)["v_peak"])
        out["nodes"][key] = rec
    out["headline"] = dict(
        bound_v=max(n["bound_dcbias_v"] for n in out["nodes"].values()),
        bound_linear_v=2 * VIN_MAX,
        estimate_central_v=max(n["central"]["v_peak"] for n in out["nodes"].values()),
        estimate_range_v=(min(g["v_peak"] for n in out["nodes"].values() for g in n["grid"]),
                          max(g["v_peak"] for n in out["nodes"].values() for g in n["grid"])),
        r_for_24v_ohm=max(n["r_for_24v_l1_ohm"] for n in out["nodes"].values()),
        exceeds_jack_at_bound=max(n["bound_dcbias_v"] for n in out["nodes"].values()) > limits["jack_v"],
        exceeds_caps_at_bound=max(n["bound_dcbias_v"] for n in out["nodes"].values()) > limits["cap_v"],
        below_buck_abs_max_at_bound=max(n["bound_dcbias_v"] for n in out["nodes"].values()) < limits["buck_v"],
        buck_margin_at_bound_v=limits["buck_v"] - max(n["bound_dcbias_v"] for n in out["nodes"].values()))
    return out


def _rlc_peak(vin, l, r, c):
    """First peak of the series RLC step with constant C (the closed form: Vin (1 + exp(-pi zeta / sqrt(1 - zeta^2))))."""
    zeta = r / 2 * math.sqrt(c / l)
    if zeta >= 1:
        return vin
    return vin * (1 + math.exp(-math.pi * zeta / math.sqrt(1 - zeta ** 2)))


# ---------------------------------------------------------------- faults
def faults():
    audit = {r["line_refs"]: r for r in csv.DictReader(AUDIT.open())}
    r25 = next(v for k, v in audit.items() if "R25" in k.split(";"))
    p_r25 = float(r25["p_rated_70c_w"])
    fwd = [
        dict(part="CON2 (PJ-102AH jack)", limit_v=JACK["v_rated"], kind="rated input voltage", src=JACK["src"]),
        dict(part="C60 C61 C62 C64 C70 C71 (10 uF)", limit_v=25.0, kind="rated voltage", src=[CL21, 1, "rated voltage 25 V"]),
        dict(part="U21 (TPS7A4901) recommended maximum", limit_v=ABS["TPS"]["vin_op_max"], kind="recommended operating maximum",
             src=ABS["TPS"]["src"]),
        dict(part="U21 absolute maximum", limit_v=ABS["TPS"]["vin_abs_max"], kind="absolute maximum", src=ABS["TPS"]["src"]),
        dict(part="U17 to U19 (LMR51420) recommended maximum", limit_v=ABS["LMR"]["vin_op_max"], kind="recommended operating maximum",
             src=ABS["LMR"]["src"]),
        dict(part="U17 to U19 absolute maximum", limit_v=ABS["LMR"]["vin_abs_max"], kind="absolute maximum", src=ABS["LMR"]["src"]),
        dict(part="D3 LED branch (R25 1 kohm)", limit_v=LED["if_dc"] * 1e3 + LED["vf_max"], kind="LED DC current 25 mA at VF 2.4 V",
             src=LED["src"]),
        dict(part="C89 (1 uF)", limit_v=50.0, kind="rated voltage", src=[CL10, 1, "rated voltage 50 V"]),
    ]
    for f in fwd:
        f["margin_v"] = f["limit_v"] - VIN_MAX
        f["ratio_to_max_input"] = f["limit_v"] / VIN_MAX
    fwd.sort(key=lambda f: f["limit_v"])
    fwd.append(dict(part="R25 (0402, 1 kohm)", limit_v=math.sqrt(p_r25 * 1000.0), kind=f"power rating {p_r25 * 1e3:.1f} mW at 70 C "
                    "(finding T5: already exceeded at 12.6 V)", src=[r25["rating_source"], int(r25["rating_page"]), "power rating "
                    "derated to the 70 C ambient"], margin_v=math.sqrt(p_r25 * 1000.0) - VIN_MAX,
                    ratio_to_max_input=math.sqrt(p_r25 * 1000.0) / VIN_MAX))
    lowest = fwd[0]
    r_path = (JACK["r_contact"][0] + FB11["dcr_max"], JACK["r_contact"][1] + FB11["dcr_max"])
    rev = dict(
        v_applied=-VIN_MAX,
        parts=[
            dict(part="U17 to U19 (LMR51420) VIN", limit_v=ABS["LMR"]["vin_abs_min"], excess_v=ABS["LMR"]["vin_abs_min"] + VIN_MAX,
                 src=ABS["LMR"]["src"], outcome="outside the absolute maximum; the sheet gives no reverse-current rating"),
            dict(part="U21 (TPS7A4901) IN", limit_v=ABS["TPS"]["vin_abs_min"], excess_v=ABS["TPS"]["vin_abs_min"] + VIN_MAX,
                 src=ABS["TPS"]["src"], outcome="outside the absolute maximum (IN pin to GND -0.3 V); no reverse-current rating"),
            dict(part="D3 (LED) behind R25", limit_v=-LED["vr"], excess_v=VIN_MAX - LED["vr"], src=LED["src"],
                 outcome=f"VR 5 V exceeded; the current is set by R25 at up to {VIN_MAX / 1000.0 * 1e3:.1f} mA and R25 dissipates "
                         f"{VIN_MAX ** 2 / 1000.0 * 1e3:.0f} mW against {p_r25 * 1e3:.1f} mW"),
            dict(part="C60 to C64, C70, C71, C89 (ceramic)", limit_v=None, excess_v=0.0, src=[CL21, 1, "ceramic capacitors have no "
                 "polarity; the rated voltage applies to either sign"], outcome="no polarity: no effect below 25 V"),
            dict(part="FB11 bead, CON2 jack", limit_v=None, excess_v=0.0, src=FB11["src"],
                 outcome="no polarity; the current is the issue (rated 4 A and 5 A)")],
        path_resistance_ohm=r_path,
        current_bound_a=(VIN_MAX - 0.7) / r_path[1],
        current_bound_note="the first-order bound with a 0.7 V diode drop in the IC and only the jack contact and FB11 in the "
                           "path (no cable): the adapter's own current limit and the IC's internal diode set the real "
                           "current, and the sheets give neither a survivable reverse current nor a body-diode rating",
        rated_current_a=dict(fb11=FB11["i_rated"], jack=JACK["i_rated"]))
    rev["verdict"] = ("every IC on the input is outside its absolute minimum by 12.3 V; whether it is destroyed is set by "
                      "the adapter's current limit and not shown by the sheets; P4's 'destroys the three bucks and U21' is "
                      "not proven but is the likely outcome of an adapter that can supply more than the bead's 4 A")
    return dict(forward=fwd, lowest_forward=lowest, reverse=rev)


# ---------------------------------------------------------------- options
def options(hp, inp):
    regs = json.loads(REGS.read_text())["regulators"]
    loads = json.loads(LOADS.read_text())
    i_max = loads["fb11"]["i12_max_at_min_supply_mA"] / 1000.0
    h21 = regs["U21"]["headroom"]
    # U21 carries 2.4 mA: the sheet's typical dropout curve at 125 C for that load (regulators.py), with the maximum at the
    # rated current (a bound, h21["margin_worst_v"]) beside it
    head = h21["margin_curve_v"] if h21["margin_curve_v"] is not None else h21["margin_worst_v"]
    head_bound = h21["margin_worst_v"]
    peak = hp["headline"]
    ipk = hp["nodes"]["jack"]["central"]["i_peak"]
    out = {}
    out["series_schottky"] = dict(
        what="a series Schottky diode in the 12 V path (reverse polarity only)",
        i_max_a=i_max, allowed_vf_v=head,
        sizing=f"forward drop at {i_max:.2f} A and the part's hottest local temperature at most {head * 1e3:.0f} mV (the whole "
               f"U21 worst-case headroom with the sheet's typical dropout curve at 125 C for its load, regulators.py), so a "
               f"0.45 V part leaves {head * 1e3 - 450:.0f} mV; with the sheet's maximum dropout at the rated current, a bound "
               f"for a {regs['U21']['load_check']['max_a'] * 1e3:.1f} mA load, the headroom is already "
               f"{head_bound * 1e3:.0f} mV; reverse rating "
               f"at least {1.5 * VIN_MAX:.1f} V (1.5 x the 12.6 V input)",
        dissipation_w_per_vf_v=i_max, effect_on_headroom="U21 headroom falls by the drop; it is the closest check to its limit",
        reverse="blocks a reversed adapter", over_voltage="none", hot_plug="none (the peak is at the jack, before it)")
    out["series_pfet"] = dict(
        what="a series P-channel MOSFET (reverse polarity only), gate to ground with a Zener or divider to hold Vgs inside its limit",
        sizing=f"Rds(on) at most {0.05 / i_max * 1e3:.0f} mohm for a 50 mV drop at {i_max:.2f} A (dissipation "
               f"{i_max ** 2 * 0.05 / i_max * 1e3:.0f} mW); Vds at least 20 V; gate drive: |Vgs| at 11.4 V input is 11.4 V, so a "
               f"part with Vgs rating of 20 V needs no clamp at 12.6 V and at a 24 V over-voltage needs one",
        effect_on_headroom="costs the drop of about 50 mV or less of the U21 headroom",
        reverse="blocks a reversed adapter", over_voltage="none unless the gate is clamped", hot_plug="none")
    out["tvs"] = dict(
        what="a unidirectional TVS diode across the jack side of FB11 (over-voltage and the hot-plug ring; with a fuse also a reversed adapter)",
        sizing=f"standoff VRWM at least {VIN_MAX:.1f} V; clamping voltage Vc at the surge current at most {JACK['v_rated']:.0f} V (the "
               f"jack's rating; the capacitors' 25 V); the surge current at least the ring's {ipk:.0f} A (central estimate, "
               f"L {ASSUME['l_central_uh']} uH, R {ASSUME['r_central_ohm']} ohm, jack node) for a few microseconds; the ratio Vc / "
               f"VRWM must be at most {JACK['v_rated'] / VIN_MAX:.2f}: a part whose sheet gives a larger ratio does not fit",
        effect_on_headroom="none", reverse="conducts in reverse at about a diode drop: it needs a fuse ahead of it, which then opens",
        over_voltage="clamps at Vc up to the surge rating; a sustained 24 V adapter needs the fuse too",
        hot_plug=f"holds the ring at Vc instead of the {peak['estimate_central_v']:.1f} V estimate and the {peak['bound_v']:.1f} V bound")
    out["fuse"] = dict(
        what="a fuse or resettable fuse in series ahead of the TVS and FB11",
        sizing=f"hold current above {i_max:.2f} A at the part's hottest local temperature (the maximum 12 V input current at "
               f"11.4 V, loads.py, with the QPA9501 at its floor; larger when the PA current at the required power is known) and "
               f"opening before the bead's 4 A and the jack's 5 A on a short or a reversed adapter that supplies them",
        effect_on_headroom="its resistance times the current (a few tens of mV for a surface-mount fuse; from its sheet)",
        reverse="with a TVS or diode across: opens", over_voltage="with a TVS: opens when the clamp conducts", hot_plug="none")
    # Middlebrook damper: Cd = n C, Rd = Z0 sqrt((2 + n)(4 + 3 n) / (2 n^2 (4 + n)))
    n = 4.0
    cj = hp["nodes"]["jack"]
    c_f = cj["c_at_12v_min_uF"] * 1e-6
    out_d = {}
    for l_uh in (0.5, 1.0, 2.0):
        z0 = math.sqrt(l_uh * 1e-6 / c_f)
        rd = z0 * math.sqrt((2 + n) * (4 + 3 * n) / (2 * n ** 2 * (4 + n)))
        cd = n * c_f
        out_d[f"L {l_uh} uH"] = dict(z0_ohm=z0, rd_ohm=rd, cd_uF=cd * 1e6)
    # the peak with a damper chosen for the central cable, at the central cable and at the least resistance
    node = Node(10.0, 0.0, hp["scale_min"])
    zc = out_d["L 1.0 uH"]
    dmp = (zc["cd_uF"] * 1e-6, zc["rd_ohm"])
    out["electrolytic_damper"] = dict(
        what="a bulk electrolytic (or any capacitor with ESR) at the jack, in parallel with C64 (the hot-plug ring only)",
        sizing=f"Middlebrook: Cd = {n:g} x C, Rd = Z0 sqrt((2 + n)(4 + 3n) / (2 n^2 (4 + n))), Z0 = sqrt(L / C); C the jack node's "
               f"derated capacitance at 12 V ({c_f * 1e6:.2f} uF at the minimum), so the electrolytic's ESR is Rd and its "
               "capacitance Cd; Rd scales with the square root of the (unknown) cable inductance",
        by_cable=out_d, voltage="rated at least 25 V (35 V gives margin on a 24 V adapter)",
        peak_with_damper_central_v=hot_plug(node, VIN_MAX, 1e-6, ASSUME["r_central_ohm"], damper=dmp)["v_peak"],
        peak_with_damper_r_min_v=hot_plug(node, VIN_MAX, 1e-6, ASSUME["r_ohm"][0], damper=dmp)["v_peak"],
        peak_without_damper_r_min_v=hot_plug(node, VIN_MAX, 1e-6, ASSUME["r_ohm"][0])["v_peak"],
        effect_on_headroom="none", reverse="none (an electrolytic is polarised: a reversed adapter damages it)", over_voltage="none")
    out["more_ceramics"] = dict(
        what="more of the fitted 10 uF 25 V ceramic (or a part with a smaller bias loss) at each converter",
        sizing=f"{inp['more_ceramics']['n_for_4p7_worst']} of the fitted part per buck reach 4.7 uF at the worst case "
               f"({inp['more_ceramics']['min_each_uF']:.2f} uF each at 12.6 V), {inp['more_ceramics']['n_for_2p2_worst']} reach "
               "2.2 uF at U21 (against the fitted 1 uF 50 V part at U21 that has no curve)",
        effect_on_headroom="none", reverse="none", over_voltage="none",
        hot_plug="more ceramic lowers the ring's impedance and raises its peak current; the peak voltage is set by the damping")
    return out


# ---------------------------------------------------------------- the model
def build():
    bad = check_expected()
    assert not bad, bad
    inp = input_capacitance()
    hp = hot_plug_analysis()
    fa = faults()
    out = dict(
        step="ana-01 step 6", source="analysis/31_power/input12v.py; netlist, part_positions.json, loads.json, regulators.json",
        local_temperature=B.LOCAL_NOTE, vin_v=dict(min=VIN_MIN, typ=VIN_TYP, max=VIN_MAX),
        input_capacitance=inp, hot_plug=hp, faults=fa, options=options(hp, inp))
    out["summary"] = summary(out)
    return out


def summary(d):
    inp, hp, fa = d["input_capacitance"], d["hot_plug"], d["faults"]
    s = dict(
        input_c={r: dict(rec_uF=c["recommendation_uF"], nominal_uF=round(c["nominal_uF"], 2), typ_uF=round(c["typ_uF"], 2),
                         min_uF=round(c["min_shown_uF"], 2), meets_nominal=c["nominal_meets"], meets_typ=c["typ_meets"],
                         meets_worst=c["worst_meets"]) for r, c in inp["consumers"].items()},
        rail_total_uF=dict(nominal=round(inp["rail_total"]["nominal_uF"], 1), typ=round(inp["rail_total"]["typ_uF"], 1),
                           min=round(inp["rail_total"]["min_shown_uF"], 1)),
        rating_vs_twice=dict(rated_v=25.0, twice_max_v=2 * VIN_MAX, short_by_v=round(2 * VIN_MAX - 25.0, 2)),
        hot_plug=dict(bound_v=round(hp["headline"]["bound_v"], 1), bound_linear_v=round(hp["headline"]["bound_linear_v"], 1),
                      estimate_central_v=round(hp["headline"]["estimate_central_v"], 1),
                      estimate_range_v=[round(x, 1) for x in hp["headline"]["estimate_range_v"]],
                      r_for_24v_ohm=round(hp["headline"]["r_for_24v_ohm"], 3)),
        lowest_forward_limit=dict(part=fa["lowest_forward"]["part"], v=fa["lowest_forward"]["limit_v"]),
        reverse_excess_v=round(VIN_MAX - ABS["LMR"]["vin_abs_min"], 1))
    return s


def check(d):
    assert not check_expected()
    hp = d["hot_plug"]
    for k, n in hp["nodes"].items():
        # no ring above the energy bound, and an R > 0 ring is below it
        assert all(g["v_peak"] <= n["bound_dcbias_v"] + 0.2 for g in n["grid"]), k
        assert n["bound_dcbias_v"] >= 2 * VIN_MAX - 1e-6 or n["bound_dcbias_v"] > VIN_MAX, k
        assert abs(n["linear_check"]["v_peak_rlc_closed_form"] - n["linear_check"]["v_peak_model"]) < 0.15, k
    for r, c in d["input_capacitance"]["consumers"].items():
        assert c["min_shown_uF"] <= c["min_upper_uF"] + 1e-12 and c["min_shown_uF"] <= c["typ_uF"] + 1e-12 or not c["local"], r
    return True


def show(d):
    inp, hp, fa = d["input_capacitance"], d["hot_plug"], d["faults"]
    print(f"12 V input {d['vin_v']['min']} to {d['vin_v']['max']} V; temperature: {d['local_temperature'][:60]}")
    for r, c in inp["consumers"].items():
        loc = ", ".join(f"{x['ref']} {x['value_uF'] if 'value_uF' in x else x['nominal']:g} uF" for x in c["local"])
        print(f"{r}: local {loc}; recommended {c['recommendation_uF']} uF; nominal {c['nominal_uF']:.2f}, typ {c['typ_uF']:.2f}, "
              f"min shown {c['min_shown_uF']:.2f} (upper {c['min_upper_uF']:.2f}) uF; worst meets {c['worst_meets']}")
        if "ripple" in c:
            rp = c["ripple"]
            print(f"     input ripple {rp['at_typ_mv']:.0f} mV typ, "
                  f"{(rp['at_worst_mv'] if rp['at_worst_mv'] is not None else float('nan')):.0f} mV worst")
    rt = inp["rail_total"]
    print(f"rail total {rt['nominal_uF']:.0f} nominal / {rt['typ_uF']:.1f} typ / {rt['min_shown_uF']:.1f} min uF; jack node "
          f"{inp['jack_node']['typ_uF']:.1f} typ / {inp['jack_node']['min_shown_uF']:.1f} min; the four consumers recommend "
          f"{inp['all_consumers']['recommended_total_uF']:.1f} uF")
    for n, x in hp["nodes"].items():
        print(f"hot plug {n}: C {x['c_zero_bias_uF']:.0f} uF at 0 V, {x['c_at_12v_nominal_uF']:.1f} at 12 V; bound {x['bound_dcbias_v']:.1f} V "
              f"(linear 2 Vin {x['bound_linear_v']:.1f}); central {x['central']['v_peak']:.1f} V, {x['central']['i_peak']:.0f} A; "
              f"R for 24 V at L 1 uH: {x['r_for_24v_l1_ohm'] * 1e3:.0f} mohm")
    print("lowest forward limit:", fa["lowest_forward"]["part"], fa["lowest_forward"]["limit_v"], "V")
    print("reverse:", fa["reverse"]["verdict"])


def headlines(d):
    s = d["summary"]
    out = []
    for r, c in s["input_c"].items():
        out += [(f"{r}: input capacitance, minimum shown", c["min_uF"], "uF"), (f"{r}: recommended", c["rec_uF"], "uF"),
                (f"{r}: meets the recommendation at the worst case", c["meets_worst"], "")]
    t = s["rail_total_uF"]
    h = s["hot_plug"]
    out += [("rail input capacitance, typical", t["typ"], "uF"), ("rail input capacitance, minimum shown", t["min"], "uF"),
            ("hot plug: energy bound (R = 0)", h["bound_v"], "V"), ("hot plug: constant-capacitance bound", h["bound_linear_v"], "V"),
            ("hot plug: central estimate", h["estimate_central_v"], "V"), ("hot plug: estimate, lowest cable", h["estimate_range_v"][0], "V"),
            ("hot plug: estimate, highest cable", h["estimate_range_v"][1], "V"),
            ("series resistance that holds the peak at 24 V", h["r_for_24v_ohm"], "ohm"),
            ("rating short of twice the maximum input", s["rating_vs_twice"]["short_by_v"], "V"),
            ("lowest over-voltage limit on the 12 V net", s["lowest_forward_limit"]["v"], "V"), ("  part", s["lowest_forward_limit"]["part"], ""),
            ("reversed adapter: excess over the LMR51420 minimum", s["reverse_excess_v"], "V")]
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="input12v", here=HERE, build=build, check=check, headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d)}, show=show)


if __name__ == "__main__":
    sys.exit(main())
