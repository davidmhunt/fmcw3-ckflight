"""ana-01 step 1: per rail, the DC load, the inductor ripple and peak against the APS0650M330A pass marks, and
the 12 V input power budget (2-RX).

Moved from analysis/12_rail_loads/loads.py (par-11 step 4) and the rail tables of analysis/16_adc_2rx/power.py
(par-15: buck efficiency, direct 12 V loads, rail budget, margins), reading today's netlist. The AD9238 and
U39-option content of the par-15 file is the fallback record and is not moved.

DC load per rail: the sum of every consumer row of the rail (currents.py), each once. An LDO's own row is
its ground current and its children are its loads, so the sum is the current the buck delivers (an LDO
passes its load plus its ground current back to the buck). The 1V0 rail adds the FPGA core (vccint.py).
Typical and maximum are summed separately. The QPA9501 (U14, 5V6 rail) has no datasheet current at the
required TX power (currents.py how "unknown"): every rail total is reported twice, `known` without the row and
`with_floor` with the datasheet's 22 dBm figure in its place, which is a lower bound; a pass mark is judged on
the larger and carries the flag `complete: false` until the current at the required power is on file.

Ripple, ti-lmr51420 equation 10 (PDF page 18, section 9.2.2.4):
    dIL = Vout * (VIN - Vout) / (VIN * L * fsw)
with VIN = 12 V (the net /power/12V on pin 3 of U17-U19, checked in consumers.py), Vout from the feedback
dividers (netlist values, 0.6 V reference, ti-lmr51420 p5 Vfb), L = the inductor of the netlist (33 uH) less
20 %, fsw 500 kHz and 1.1 MHz. The suffix of U17-U19 in the netlist MPN is YFDD (the 1.1 MHz variant, recorded
as `mpn`); both frequencies are still reported here and ana-01 step 2 judges each rail at the ones its part
allows. The ripple does not depend on the load in continuous conduction. The peak is DC + ripple / 2.

Pass marks (APS0650M330A, manifest coilank-aps-series-datasheet, PDF page 6 row APS0650M330A:
33 uH, DCR 178 mohm max, Irms 2.32 A, Isat 3.53 A; page 1: Isat is the current at which L drops about
40 %, Irms the current for about a 40 C rise):
    peak     <= 0.60 * Isat  (2.118 A)
    DC load  <= 2/3 * Irms   (1.547 A), and <= 2 A (the LMR51420 rating, ti-lmr51420 p1)
Copper loss at the typical load: I_typ^2 * DCR (the DCR is the maximum, so the loss is an upper figure).

Fault case (no pass mark): the high-side peak current limit 2.7 / 3.5 / 5.1 A min / typ / max
(ti-lmr51420 p5, IHS_PK(OC)) against Isat, the maximum output current of equation 8 (p14), and hiccup (p14).

Input power (ana-12 step 4): the bucks fitted are the 1.1 MHz FPWM variant (LMR51420YF, netlist MPN), so every rail
reads the 1.1 MHz curves of ti-lmr51420-datasheet p7 (VIN 12 V, FPWM, READ FROM THE GRAPHS; the PFM variant is higher
at light load, so FPWM is the lower figure). The 500 kHz curve (Fig. 7-1) is on file but is not the fitted part's:
  3V8  Fig. 7-3 (3.3 V out, 1.1 MHz), typical and maximum; the sheet has no 3.8 V curve.
  5V6  Fig. 7-2 (5 V out, 1.1 MHz); the sheet has no 5.6 V curve and no 500 kHz 5 V curve.
  1V0  no 1 V curve: the loss of the 3.3 V curve at the same current, Ploss = 3.3 I (1/eta - 1), is kept and
       applied to the 1 V rail (eta = Pout / (Pout + Ploss)); an estimate, stated as such.
The inductor, once. The sheet states no inductor for its curves, so the graph's loss is the converter's with a
reference inductor of unknown, small resistance: the fitted APS0650M330A's resistance is NOT in it. Input power
is therefore the graph's input power, Pout / eta, PLUS the fitted inductor's copper loss I^2 DCR (DCR 0.178 ohm
maximum, coilank p6, the only figure on file, used for typical and maximum); the converter's own loss for the
thermal model is the graph's loss alone (Pout / eta - Pout), not that less the copper (ana-12 audit item 3: the
copper had been subtracted from a loss that does not contain it, so the buck's loss was too low and the 12 V
budget short). The reference inductor's own copper stays inside the graph's loss (small, not separable).
The 12 V current is that input power over 12 V (and over the lowest input, 11.4 V, REQ-06) plus the direct 12 V loads
of currents.py (rail "12V": U21 with U7 and R306/R307, R25 with D3).

Run: ./run python3 analysis/31_power/loads.py [--check] [--show]   (writes sim/loads.json)
"""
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
import currents  # noqa: E402
import datasheet as DS  # noqa: E402
import limits as _limits  # noqa: E402
import netlist  # noqa: E402

DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
OUT = DATA / "sim" / "loads.json"
VCCINT = DATA / "sim" / "vccint.json"

NL = netlist.read()
VIN = currents.V12_TYP                         # V, /power/12V nominal (REQ-06 12 V +-5 %)
VIN_MIN = round(_limits.value(currents._LIM, "supply_min_v"), 6)   # 11.4 V
VIN_MAX = currents.V12_MAX                     # 12.6 V
VREF = currents.VREF_LMR                       # V, ti-lmr51420 p5 Vfb typ
# feedback dividers (top, bottom) of the three bucks, from the netlist
DIVIDERS = {"1V0": ("R32", "R33"), "3V8": ("R34", "R35"), "5V6": ("R36", "R37")}
L_NOM_UH = round(netlist.henries(NL.value("L5")) * 1e6, 6)      # "33u (APS0650M330A)"
assert all(round(netlist.henries(NL.value(r)) * 1e6, 6) == L_NOM_UH for r in ("L5", "L6", "L7")), \
    "the three bucks share one inductor value in this model: set L5, L6 and L7 together (`--set L5..L7=4.7u`)"
L_DROP = 0.20                  # inductance 20 % low
FSW = {"500 kHz": 500e3, "1.1 MHz": 1.1e6}

# The APS0650 row of the netlist's inductance, coilank-aps-series-datasheet PDF page 6 (datasheet.py; 33 uH is the APS0650M330A
# fitted today). A value with no row of the sheet stops the build: the inductor's DCR, Irms and Isat come from that row, not
# from the 33 uH part (ana-12 step 7: `--set L5..L7=4.7u` takes the APS0650M4R7A row).
if L_NOM_UH not in DS.APS0650:
    raise SystemExit(f"loads: no APS0650 row for {L_NOM_UH:g} uH (coilank p6 lists {sorted(DS.APS0650)} uH)")
_ROW = DS.APS0650[L_NOM_UH]
INDUCTOR = dict(part=_ROW[0], manifest_id=DS.IND, page=6, L_uH=L_NOM_UH, dcr_ohm=_ROW[1], irms_a=_ROW[2], isat_a=_ROW[3])
PEAK_FRAC, DC_FRAC = DS.PEAK_FRAC, DS.DC_FRAC
LMR_RATING_A = DS.LMR_I_RATING             # ti-lmr51420 p1: 2 A converter
LMR_ILIM = DS.LMR_ILIM                     # IHS_PK(OC), p5
LMR_ILS_VALLEY = DS.LMR_ILS                # ILS_V(OC), p5/6
PEAK_LIMIT_A = PEAK_FRAC * INDUCTOR["isat_a"]
DC_LIMIT_A = min(DC_FRAC * INDUCTOR["irms_a"], LMR_RATING_A)
LMR = "ti-lmr51420-datasheet"

# Graph reads of ti-lmr51420 p.7, FPWM VIN = 12 V curves: (load A, efficiency)
EFF = {
    "fig7-1": [(0.1, 0.846), (0.2, 0.904), (0.5, 0.935), (1.0, 0.925), (2.0, 0.895)],   # 3.3 V, 500 kHz
    "fig7-3": [(0.1, 0.783), (0.2, 0.866), (0.5, 0.910), (1.0, 0.905), (2.0, 0.870)],   # 3.3 V, 1.1 MHz
    "fig7-2": [(0.1, 0.838), (0.2, 0.900), (0.5, 0.931), (1.0, 0.929), (2.0, 0.902)],   # 5 V, 1.1 MHz
}
EFF_SRC = {"fig7-1": "Fig. 7-1, 3.3 V out, 500 kHz", "fig7-3": "Fig. 7-3, 3.3 V out, 1.1 MHz",
           "fig7-2": "Fig. 7-2, 5 V out, 1.1 MHz"}
# the fitted bucks are 1.1 MHz parts (LMR51420YFDDCR): typical and maximum read the same 1.1 MHz curve
EFF_USE = {"3V8": {"typ": "fig7-3", "max": "fig7-3"}, "5V6": {"typ": "fig7-2", "max": "fig7-2"},
           "1V0": {"typ": "fig7-3", "max": "fig7-3"}}

# current ratings of the parts that carry a load (rating in mA)
RATING = {
    "U20": dict(mA=250.0, src=[["ti-lp5907-datasheet", 4, "IOUT 0 to 250 mA (recommended operating)"]]),
    "U39": dict(mA=250.0, src=[["ti-lp5907-datasheet", 4, "IOUT 0 to 250 mA (recommended operating)"],
                               ["ti-lp5907-datasheet", 5, "ISC short-circuit current limit 250 mA min, 500 typ, TA 25 C"]]),
    "U21": dict(mA=150.0, src=[["ti-tps7a49-datasheet", 1, "TPS7A4901 150 mA output current"]]),
    "U22": dict(mA=2000.0, src=[["st-ld39200-datasheet", 1, "2 A guaranteed output current"]]),
    "U23": dict(mA=2000.0, src=[["st-ld39200-datasheet", 1, "2 A guaranteed output current"]]),
    "U24": dict(mA=2000.0, src=[["st-ld39200-datasheet", 1, "2 A guaranteed output current"]]),
    "U25": dict(mA=2000.0, src=[["st-ld39200-datasheet", 1, "2 A guaranteed output current"]]),
    "FB11": dict(mA=4000.0, src=[["tdk-mpz2012s101a-datasheet", 1, "MPZ2012S101AT000 rated current 4 A "
                                  "(the bead every 12 V load passes, CON2 to /power/12V)"]]),
}


def vout(rail):
    top, bot = DIVIDERS[rail]
    return VREF * (1 + NL.r(top) / NL.r(bot))


def ripple(v_out, l_uh, fsw, vin=VIN):
    """ti-lmr51420 equation 10, amperes peak to peak."""
    return v_out * (vin - v_out) / (vin * l_uh * 1e-6 * fsw)


def interp_eff(curve, i_a):
    pts = EFF[curve]
    if i_a <= pts[0][0]:
        return pts[0][1]
    if i_a >= pts[-1][0]:
        return pts[-1][1]
    for (i0, e0), (i1, e1) in zip(pts, pts[1:]):
        if i0 <= i_a <= i1:
            t = (math.log10(i_a) - math.log10(i0)) / (math.log10(i1) - math.log10(i0))
            return e0 + t * (e1 - e0)


def eff(rail, which, i_a):
    e = interp_eff(EFF_USE[rail][which], i_a)
    if rail == "1V0":
        v = vout("1V0")
        ploss = 3.3 * i_a * (1 / e - 1)
        return v * i_a / (v * i_a + ploss) if i_a > 0 else e
    return e


def rail_ma(rows, rail, which, step3, floor):
    """DC load of one rail, mA."""
    ma = currents.total(rows, rail, which, floor)
    if rail == "1V0":
        ma += step3[which]
    return ma


def budget(rows, step3, floor):
    out = {}
    for which in ("typ", "max"):
        rails = {r: rail_ma(rows, r, which, step3, floor) for r in ("1V0", "3V8", "5V6")}
        p_in, eff_used, p_out, p_graph, p_cu, p_ic = {}, {}, {}, {}, {}, {}
        for rail, ma in rails.items():
            i_a = ma / 1000
            e = eff(rail, which, i_a)
            eff_used[rail] = round(e, 4)
            p_out[rail] = vout(rail) * i_a
            p_graph[rail] = p_out[rail] / e                     # the graph's input power: converter + reference inductor
            p_cu[rail] = i_a ** 2 * INDUCTOR["dcr_ohm"]         # the fitted inductor's copper, counted once, on top
            p_in[rail] = p_graph[rail] + p_cu[rail]
            p_ic[rail] = p_graph[rail] - p_out[rail]            # the converter's own loss: the graph's, no copper taken off
        direct = currents.total(rows, "12V", which, floor)
        p_sum = sum(p_in.values())
        r4 = lambda d: {k: round(v, 4) for k, v in d.items()}
        out[which] = dict(rails_mA={k: round(v, 2) for k, v in rails.items()},
                          buck_eff=eff_used, buck_pin_W=r4(p_in), buck_pout_W=r4(p_out), buck_graph_pin_W=r4(p_graph),
                          buck_inductor_cu_W=r4(p_cu), buck_ic_loss_W=r4(p_ic),
                          buck_eff_with_inductor={k: round(p_out[k] / p_in[k], 4) for k in p_in},
                          direct_12v_mA=round(direct, 2),
                          p_bucks_in_W=round(p_sum, 4),
                          i12_mA=round(p_sum / VIN * 1000 + direct, 1),
                          i12_at_min_supply_mA=round(p_sum / VIN_MIN * 1000 + direct, 1),
                          p12_W=round(p_sum + direct * VIN / 1000, 3))
    return out


def ldo_loads(rows):
    """Load on each LDO output (what its children draw), mA, known and with the floors."""
    res = {}
    for ldo in ("U20", "U21", "U22", "U23", "U24", "U25", "U39"):
        res[ldo] = {}
        for which in ("typ", "max"):
            for floor in (False, True):
                s = 0.0
                for r in rows:
                    if len(r["path"]) > 1 and r["path"][-1] == ldo:
                        v = r[which]
                        if v is None and floor and r["floor"]:
                            v = r["floor"][which]
                        s += v or 0
                res[ldo][f"{which}{'_with_floor' if floor else ''}"] = round(s, 3)
    return res


def build():
    cons = json.load(open(currents.CONSUMERS))
    v3 = json.load(open(VCCINT))["estimate"]
    step3 = {"typ": v3["typ_mA"], "max": v3["max_mA"]}
    rows, problems = currents.table(cons)
    assert not problems, problems
    unknown = [dict(ref=r["ref"], rail=r["rail"], part=r["part"], floor=r["floor"]) for r in rows
               if r["how"] == "unknown"]
    l_low = L_NOM_UH * (1 - L_DROP)
    out = {"source": "analysis/31_power/loads.py; currents from currents.py, FPGA core from vccint.py; A",
           "vin_v": VIN, "vin_min_v": VIN_MIN, "vin_max_v": VIN_MAX,
           "l_nom_uh": L_NOM_UH, "l_low_uh": l_low, "inductor": INDUCTOR,
           "buck_mpn": {u: NL.comps[u]["mpn"] for u in ("U17", "U18", "U19")},
           "limits": dict(peak_a=PEAK_LIMIT_A, dc_a=DC_LIMIT_A, peak_frac=PEAK_FRAC, dc_frac=DC_FRAC,
                          lmr_rating_a=LMR_RATING_A),
           "unknown_rows": unknown, "complete": not unknown, "rails": {}}
    worst_peak = worst_dc = 0.0
    for rail in ("1V0", "3V8", "5V6"):
        v = vout(rail)
        typ = {k: rail_ma(rows, rail, "typ", step3, k == "with_floor") / 1000.0 for k in ("known", "with_floor")}
        mx = {k: rail_ma(rows, rail, "max", step3, k == "with_floor") / 1000.0 for k in ("known", "with_floor")}
        rip = {name: ripple(v, l_low, f) for name, f in FSW.items()}
        rip_nom = {name: ripple(v, L_NOM_UH, f) for name, f in FSW.items()}
        peak_max = {n: mx["with_floor"] + r / 2 for n, r in rip.items()}
        peak_typ = {n: typ["with_floor"] + r / 2 for n, r in rip.items()}
        pk = max(peak_max.values())
        has_unknown = any(u["rail"] == rail for u in unknown)
        out["rails"][rail] = dict(
            vout_v=v, dc_typ_a=typ["known"], dc_max_a=mx["known"],
            dc_typ_with_floor_a=typ["with_floor"], dc_max_with_floor_a=mx["with_floor"],
            complete=not has_unknown,
            ripple_pp_a=rip, ripple_nominal_L_pp_a=rip_nom,
            peak_typ_a=peak_typ, peak_max_a=peak_max, peak_worst_a=pk,
            copper_loss_typ_w=typ["with_floor"] ** 2 * INDUCTOR["dcr_ohm"],
            copper_loss_max_w=mx["with_floor"] ** 2 * INDUCTOR["dcr_ohm"],
            peak_ok=pk <= PEAK_LIMIT_A, dc_ok=mx["with_floor"] <= DC_LIMIT_A,
            peak_margin_a=PEAK_LIMIT_A - pk, dc_margin_a=DC_LIMIT_A - mx["with_floor"],
            ripple_worst_a=max(rip.values()))
        worst_peak, worst_dc = max(worst_peak, pk), max(worst_dc, mx["with_floor"])
    out["peak_max_a"], out["dc_max_a"] = worst_peak, worst_dc
    out["aps0650_ok"] = int(all(r["peak_ok"] and r["dc_ok"] for r in out["rails"].values()))
    isat = INDUCTOR["isat_a"]
    out["fault"] = dict(
        ihs_pk_oc_a=LMR_ILIM, ils_valley_a=LMR_ILS_VALLEY,
        iout_max_eq8_a={k: (LMR_ILS_VALLEY[k] + LMR_ILIM[k]) / 2 for k in ("min", "typ", "max")},
        isat_a=isat,
        peak_limit_over_isat={k: v / isat for k, v in LMR_ILIM.items()},
        saturates_at={k: v > isat for k, v in LMR_ILIM.items()},
        hiccup=dict(trigger="FB below 40 % of VREF and the low-side switch at ILS_LIMIT for 256 consecutive cycles",
                    action="the converter shuts down and stays off for tHICCUP, 135 ms typ, then restarts; "
                           "it repeats while the fault remains",
                    blanking="tOCP_BLK 33 ms at power-up, so the soft-start inrush does not trigger it",
                    page=14, note="hiccup is on PDF page 14 (section 8.3.6); p.18 holds the inductor equation 10"),
        overload="an overload that keeps FB above 40 % of VREF is limited cycle by cycle at the peak limit, "
                 "not hiccup; the inductor then carries up to the peak limit")
    out["efficiency"] = dict(points=EFF, source={k: [LMR, 7, v + ", FPWM, VIN 12 V, read from the graph"]
                                                 for k, v in EFF_SRC.items()}, use=EFF_USE,
                             curve_frequency="1.1 MHz: the fitted LMR51420YFDDCR (netlist MPN), not the 500 kHz curve",
                             inductor_rule="input power = Pout / eta (graph, no stated inductor) + I^2 DCR of the fitted "
                                           f"inductor ({INDUCTOR['dcr_ohm']} ohm max, coilank p6), counted once; the converter's "
                                           "own loss is the graph's loss with nothing subtracted")
    out["budget"] = {"known": budget(rows, step3, False), "with_floor": budget(rows, step3, True)}
    out["ldo_loads_mA"] = ldo_loads(rows)
    out["ratings"] = RATING
    i12 = out["budget"]["with_floor"]["max"]["i12_at_min_supply_mA"]
    out["fb11"] = dict(rating_mA=RATING["FB11"]["mA"], i12_max_at_min_supply_mA=i12,
                       margin_mA=round(RATING["FB11"]["mA"] - i12, 1))
    return out


def check(d):
    for rail, r in d["rails"].items():
        assert r["dc_typ_a"] <= r["dc_max_a"], rail
        assert r["dc_typ_with_floor_a"] >= r["dc_typ_a"] and r["dc_max_with_floor_a"] >= r["dc_max_a"], rail
        assert r["peak_worst_a"] >= r["dc_max_with_floor_a"], rail
    ind = d["inductor"]       # the pass marks follow the inductor row of the sheet (33 uH today: 2.118 A and 1.547 A)
    assert abs(d["limits"]["peak_a"] - PEAK_FRAC * ind["isat_a"]) < 1e-9
    assert abs(d["limits"]["dc_a"] - min(DC_FRAC * ind["irms_a"], LMR_RATING_A)) < 1e-9
    assert d["peak_max_a"] == max(r["peak_worst_a"] for r in d["rails"].values())
    for x in d["budget"].values():
        for w in x.values():
            assert w["i12_at_min_supply_mA"] >= w["i12_mA"]
    return True


def show(d):
    lim = d["limits"]
    print(f"VIN {d['vin_v']} V (min {d['vin_min_v']}), L {d['l_nom_uh']} uH -20 % = {d['l_low_uh']:.1f} uH; "
          f"peak limit {lim['peak_a']:.3f} A, DC limit {lim['dc_a']:.3f} A; bucks {d['buck_mpn']}")
    for rail, r in d["rails"].items():
        rp = r["ripple_pp_a"]
        print(f"  {rail} Vout {r['vout_v']:.3f}: DC typ {r['dc_typ_a']:.3f} max {r['dc_max_a']:.3f} A "
              f"(with floor {r['dc_typ_with_floor_a']:.3f} / {r['dc_max_with_floor_a']:.3f}) | "
              f"ripple 500k {rp['500 kHz']:.3f} 1.1M {rp['1.1 MHz']:.3f} A | "
              f"peak max 500k {r['peak_max_a']['500 kHz']:.3f} 1.1M {r['peak_max_a']['1.1 MHz']:.3f} A | "
              f"peak {'ok' if r['peak_ok'] else 'FAIL'} dc {'ok' if r['dc_ok'] else 'FAIL'}"
              f"{'' if r['complete'] else '  (PA current unknown: floor only)'}")
    for k, b in d["budget"].items():
        print(f"  12 V input, PA {k}: " + "; ".join(
            f"{w} {x['i12_mA']} mA ({x['p12_W']} W), {x['i12_at_min_supply_mA']} mA at {d['vin_min_v']} V"
            for w, x in b.items()))
    print("  LDO loads (mA):", {k: (v["typ_with_floor"], v["max_with_floor"]) for k, v in d["ldo_loads_mA"].items()})
    print(f"  FB11: {d['fb11']}")
    f = d["fault"]
    print("fault: IHS_PK(OC) min/typ/max", f["ihs_pk_oc_a"], "vs Isat", f["isat_a"],
          "-> ratio", {k: round(v, 2) for k, v in f["peak_limit_over_isat"].items()})
    print(f"aps0650_ok = {d['aps0650_ok']}  peak_max_a = {d['peak_max_a']:.3f}  dc_max_a = {d['dc_max_a']:.3f}")


def headlines(d):
    out = [("inductor (APS0650 row)", d["inductor"]["part"], ""), ("peak limit, 60 % of Isat", d["limits"]["peak_a"], "A"),
           ("DC limit", d["limits"]["dc_a"], "A")]
    for rail, r in d["rails"].items():
        out += [(f"{rail}: DC load, typical", r["dc_typ_with_floor_a"], "A"), (f"{rail}: DC load, maximum", r["dc_max_with_floor_a"], "A"),
                (f"{rail}: inductor ripple, 1.1 MHz", r["ripple_pp_a"]["1.1 MHz"], "A pp"), (f"{rail}: peak, worst", r["peak_worst_a"], "A"),
                (f"{rail}: peak within the pass mark", r["peak_ok"], ""), (f"{rail}: DC within the pass mark", r["dc_ok"], "")]
    for w in ("typ", "max"):
        b = d["budget"]["with_floor"][w]
        out += [(f"12 V input, {w}: current at 12 V", b["i12_mA"], "mA"), (f"12 V input, {w}: current at {d['vin_min_v']} V", b["i12_at_min_supply_mA"], "mA"),
                (f"12 V input, {w}: power", b["p12_W"], "W"), (f"12 V input, {w}: buck input power", b["p_bucks_in_W"], "W")]
    out += [("FB11 margin at the lowest input", d["fb11"]["margin_mA"], "mA"), ("all three inductors pass", bool(d["aps0650_ok"]), "")]
    for ldo, v in d["ldo_loads_mA"].items():
        out.append((f"{ldo}: load, maximum with the PA floor", v["max_with_floor"], "mA"))
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="loads", here=HERE, build=build, check=check, headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d)}, show=show)


if __name__ == "__main__":
    sys.exit(main())
