"""ana-05 step 5: three options the analysis evaluates and does not apply (no schematic change is made or asked for here; the choice is the user's).

    ./run --native python3 analysis/35_supply_noise/options.py [--check] [--show] [--verbose] [--set NAME=VALUE]

  1. The clock supply (finding P5: TCXO Y2 and buffer U6 on /3V3D behind FB1).  Fed from 3V3A with FB1 kept; fed from 3V3A with no bead; the bead
     replaced by a resistor (an RC with the capacitors C1, C17 and C12 already at the pins).  Each is solved by the model of paths.py (every
     corner, the same search) with the one series part replaced, and judged by the ripple at the clock pins, the phase it makes on the reference
     through the TCXO's one published coefficient (effects.py; the dynamic sensitivity is unpublished, so only the ratio to the as-built board is
     meaningful) and the DC drop at the maximum current of U6 and Y2 against the room the rail leaves them (rail_voltage.csv).  The regulators
     are ideal in this model (no output impedance is published), so 3V3A and 3V3D are the same source: a clock fed from 3V3A with FB1 kept is
     the as-built network, and what 3V3A would change (the switching of the loads of the other rail) is not in the model.
  2. FB4 (the PA) with the part the schematic names (BLM18PG181SN1D, the value field of the netlist) in place of the one fitted by the part choice
     (BLM18KG221SN1D, its MPN).  The resonance of the bead with the capacitors behind it, the tone at the PA pin, and the PA node of the load
     step of loadstep.py (run again with the part swapped in memory) against the committed result.
  3. The 10 V rail from the LP2985A-10 in place of the TPS7A4901 (the no-layout-change fallback of par-03): the ripple at the tune-line amplifier
     U7 with the LP2985's own supply-rejection curve, the tune-line effect of effects.py on that ripple, and the regulator's noise through U7's
     supply rejection to the phase noise of the tune line.

Nothing is written outside sim/options.json.  Sources of each constant are beside it.
"""
from __future__ import annotations

import contextlib
import csv
import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
for p in (ROOT / "analysis" / "31_power", HERE):
    sys.path.insert(0, str(p))
import paths as P  # noqa: E402
import effects as E  # noqa: E402
import loadstep as LS  # noqa: E402
import regulators as RG  # noqa: E402

DATA = whatif.data_dir(HERE)
OUT = DATA / "sim" / "options.json"
PATHS = DATA / "sim" / "paths.json"
EFFECTS = DATA / "sim" / "effects.json"
LOADSTEP = DATA / "sim" / "loadstep.json"
COMPARE = DATA / "sim" / "compare.json"
CASES = ("typ", "ambient", "local_worst")
CASE_TEXT = E.CASE_TEXT
RAIL_CSV = ROOT / "analysis" / "31_power" / "rail_voltage.csv"
CURRENTS = ROOT / "analysis" / "31_power" / "sim" / "currents.json"
CLOCK_PINS = ("U6", "Y2")
CLOCK_TAP = "Net-(U6-VDD)"
R_TABLE = (1.0, 2.2, 4.7, 10.0, 22.0)      # ohm: the resistors tried in place of FB1 (a table of options, not a choice)
FB4_ORIGINAL_MPN = "BLM18PG181SN1D"        # the value field of FB4 in the netlist; its MPN field is the BLM18KG221SN1D fitted by the part choice
SHORT_OHM = 1e-6

# LP2985A-10 (the legacy die: the new chip stops at 5 V out, ti-lp2985-datasheet p4), ripple rejection of Fig. 5-18 p10 (1, 50, 150 mA; the
# lowest of the three at each frequency; 5 V in, 3.3 V out, 10 uF, no bypass) up to 800 kHz and of Figs. 5-20, 5-22 and 5-24 p11 at 1 MHz (all
# three end at about 28 dB); read on 500 dpi and 110 dpi renders, +-3 dB; the graphs end at 1 MHz where the curve is still falling about 35 dB per
# decade, so the reading error carries a further 1 dB for the 1.25 MHz tone: 4 dB.  (Hz, dB of gain, negative).
LP2985 = dict(points=[(10.0, -43.5), (100.0, -44.0), (1e3, -45.0), (4e3, -43.0), (1e4, -38.0), (2.5e4, -25.5), (4e4, -30.0), (6e4, -28.0),
                      (9e4, -26.0), (2e5, -31.0), (2.7e5, -37.0), (3.5e5, -44.0), (5e5, -40.0), (8e5, -31.0), (1e6, -28.0)],
              unc_db=4.0, src="ti-lp2985-datasheet Fig. 5-18 p10 and Figs. 5-20, 5-22, 5-24 p11 (legacy chip, 5 V to 3.3 V, lowest load curve), "
                              "+-3 dB read, +1 dB for the fall at the graph's end; the board runs 12 V to 10 V at 2 mA (not the graph's)",
              note="the sheet has no graph above 1 MHz; the tones at 1.1 and 1.25 MHz hold the 1 MHz reading")
# output noise (white density from the sheet's rms over its bandwidth)
NOISE = {"TPS7A4901": dict(v_rms=21.15e-6, band_hz=(10.0, 100e3), src="ti-tps7a49-datasheet p6: 21.15 uVrms, 10 Hz to 100 kHz, 5 V out, CNR = CFF = 10 nF"),
         "LP2985A-10": dict(v_rms=30e-6, band_hz=(300.0, 50e3), src="ti-lp2985-datasheet p7: 30 uVrms, 300 Hz to 50 kHz, legacy chip, 3.3 V out, "
                                                                   "10 nF bypass, 2.2 uF")}


@contextlib.contextmanager
def patch(obj, name, value):
    old = getattr(obj, name)
    setattr(obj, name, value)
    try:
        yield
    finally:
        setattr(obj, name, old)


@contextlib.contextmanager
def fb1_replaced(r_ohm):
    """paths.elements with the bead FB1 of the 3V3D path replaced by a resistor (a short at SHORT_OHM)."""
    orig = P.elements

    def el(topo, corner):
        out = orig(topo, corner)
        if topo["key"] != "3V3D":
            return out
        _ref, a, b = [e for e in topo["edges"] if e[0] == "FB1"][0]
        out = [e for e in out if e["ref"] != "FB1"]
        out.append(dict(name="RFB1X", kind="R", nodes=(P.node_of(a), P.node_of(b)), value=r_ohm, ref="FB1"))
        return out
    with patch(P, "elements", el):
        yield


@contextlib.contextmanager
def lp2985_at_u21():
    """The supply-rejection curve of U21 from the LP2985 table (the regulator's rail voltage model keeps the TPS7A4901's)."""
    po, bc = P.psrr_points, P.beyond_curve

    def swap(fn):
        def f(*a, **k):
            fam = RG.REGS["U21"]["family"]
            RG.REGS["U21"]["family"] = "LP2985"
            try:
                return fn(*a, **k)
            finally:
                RG.REGS["U21"]["family"] = fam
        return f
    P.CURVES["LP2985"] = LP2985
    try:
        with patch(P, "psrr_points", swap(po)), patch(P, "beyond_curve", swap(bc)):
            yield
    finally:
        P.CURVES.pop("LP2985", None)


@contextlib.contextmanager
def mpn_of(ref, mpn):
    old = P.NL.comps[ref]["mpn"]
    P.NL.comps[ref]["mpn"] = mpn
    try:
        yield
    finally:
        P.NL.comps[ref]["mpn"] = old


# ---- 1. the clock supply ---------------------------------------------------------------------------------------------------------
def clock_room():
    """(maximum current A of U6 + Y2, allowed DC drop V of the series part, who limits it): the room the 3V3D rail leaves the part with the
    least, before FB1's own drop (rail_voltage.csv: margin to the recommended minimum plus the bead drop it already includes)."""
    rows = [r for r in csv.DictReader(RAIL_CSV.open()) if r["part"] in CLOCK_PINS]
    cur = {r["ref"]: r for r in json.loads(CURRENTS.read_text())["rows"]}
    i_max = sum(cur[x]["max"] for x in CLOCK_PINS) * 1e-3
    room = {r["part"]: (float(r["margin_low_mv"]) + float(r["bead_drop_mv"])) * 1e-3 for r in rows}
    who = min(room, key=room.get)
    return i_max, room[who], who, room


def ref_dev_hz_per_v():
    return E.EPSON_FV_PPM * 1e-6 * E.XO_HZ / (E.EPSON_VCC_BAND * E.XO_VCC_V)


def clock_variant(name, desc, src, r_ohm=None, i_max=0.0, allowed=0.0):
    dfv = ref_dev_hz_per_v()
    ctx = fb1_replaced(r_ohm) if r_ohm is not None else contextlib.nullcontext()
    with ctx:
        res, _ = P.build_path("3V3D", src)
    tap = res["taps"][CLOCK_TAP]
    cases = {}
    for c in CASES:
        rows = tap["cases"][c]["tones"]
        worst = max(rows, key=lambda r: r["level_v"])
        beta = max(dfv * r["level_v"] / r["f_hz"] for r in rows)
        cases[c] = dict(level_v=tap["cases"][c]["level_v"], f_hz=worst["f_hz"], ref_phase_rad=beta, ref_sideband_dbc=E.sideband_dbc(beta))
    fb = [r for r in res["resonance"] if r["bead"] == "FB1"][0]
    drop = None if r_ohm is None else r_ohm * i_max
    return dict(name=name, description=desc, r_ohm=r_ohm, cases=cases, peak_gain_db=fb["peak_gain_db"], f_peak_hz=fb["f_peak_hz"],
                band_peak_db=fb["band_peak_db"], dc_drop_v=drop, allowed_drop_v=allowed,
                within_supply_range=None if drop is None else bool(drop <= allowed), upstream_tap_v=res["taps"]["/3V3D"]["cases"]["ambient"]["level_v"])


def clock_options(src):
    i_max, allowed, who, room = clock_room()
    out = dict(max_current_a=i_max, allowed_drop_v=allowed, limited_by=who, room_v=room, ref_hz_per_v=ref_dev_hz_per_v(), variants=[])
    out["variants"].append(clock_variant("as built", "FB1 (BLM18PG181SN1D) from 3V3D", src, None, i_max, allowed))
    out["variants"].append(clock_variant("fed from 3V3A, FB1 kept", "the same network on a second ideal source: the model cannot tell 3V3A from 3V3D "
                                         "(the other rail's loads are not modelled)", src, None, i_max, allowed))
    out["variants"].append(clock_variant("fed from 3V3A, no bead", "FB1 replaced by a wire", src, SHORT_OHM, i_max, allowed))
    for r in R_TABLE:
        out["variants"].append(clock_variant(f"RC, {r:g} ohm", f"FB1 replaced by {r:g} ohm, C1, C17 and C12 as built", src, r, i_max, allowed))
    out["variants"][1].update(cases=out["variants"][0]["cases"], peak_gain_db=out["variants"][0]["peak_gain_db"],
                              f_peak_hz=out["variants"][0]["f_peak_hz"], band_peak_db=out["variants"][0]["band_peak_db"])
    for v in out["variants"]:
        v["delta_db"] = {c: 20 * math.log10(v["cases"][c]["level_v"] / out["variants"][0]["cases"][c]["level_v"]) for c in CASES}
        v["rc_corner_hz"] = None
    c_tot = sum(len(x["refs"]) * x["c_f"]["typ"] for x in json.loads(PATHS.read_text())["paths"]["3V3D"]["lumps"][CLOCK_TAP])
    out["c_clock_typ_f"] = c_tot
    for v in out["variants"]:
        if v["r_ohm"] and v["r_ohm"] > SHORT_OHM:
            v["rc_corner_hz"] = 1.0 / (2 * math.pi * v["r_ohm"] * c_tot)
    return out


# ---- 2. FB4 ------------------------------------------------------------------------------------------------------------------------
def fb4_row(res, ls, name, mpn):
    tap = res["taps"]["Net-(U14-VCC2)"]
    fb = [r for r in res["resonance"] if r["bead"] == "FB4"][0]
    nodes = {}
    for k in ("pa", "rail", "mixer"):
        n = ls["nodes"][k]
        nodes[k] = {c: {x: n["cases"][c][x] for x in ("dip_v", "over_v", "low_v", "high_v", "margin_low_v", "margin_high_v") if x in n["cases"][c]}
                    for c in CASES}
    return dict(name=name, mpn=mpn, model=fb["model"], peak_gain_db=fb["peak_gain_db"], f_peak_hz=fb["f_peak_hz"], band_peak_db=fb["band_peak_db"],
                zout_damps_ohm=fb["zout_damps_ohm"], peak_db_vs_zout=fb["peak_db_vs_zout"], resonates=fb["resonates"],
                tone_v={c: tap["cases"][c]["level_v"] for c in CASES}, load_step=nodes, fb4_dc_ohm=ls["inputs"]["fb4_dc_ohm"])


def fb4_options(src):
    paths = json.loads(PATHS.read_text())
    ls = json.loads(LOADSTEP.read_text())
    cur = P.NL.comps["FB4"]["mpn"]
    rows = [fb4_row(paths["paths"]["5V"], ls, "as fitted", cur)]
    with mpn_of("FB4", FB4_ORIGINAL_MPN):
        res, _ = P.build_path("5V", src)
        ls2 = LS.build()
    rows.append(fb4_row(res, ls2, "the part the schematic names", FB4_ORIGINAL_MPN))
    for r in rows[1:]:
        r["delta_tone_db"] = {c: 20 * math.log10(r["tone_v"][c] / rows[0]["tone_v"][c]) for c in CASES}
    return dict(variants=rows, net="Net-(U14-VCC2)")


# ---- 3. the 10 V rail ------------------------------------------------------------------------------------------------------------
_trapz = getattr(np, "trapezoid", None) or np.trapz


class _Text:
    def __init__(self, d):
        self.d = d

    def read_text(self):
        return json.dumps(self.d)


def tune_options(src):
    ts = json.loads(PATHS.read_text())
    eff = json.loads(EFFECTS.read_text())
    cmp_ = json.loads(COMPARE.read_text())
    floor = cmp_["reference"]["floor_dbm"]
    g_tune = eff["inputs"]["tune_gain"]
    base = ts["paths"]["10V"]
    with lp2985_at_u21():
        res, _ = P.build_path("10V", src)
        beyond = {c: res["taps"]["/10V"]["cases"][c]["beyond_curve"] for c in CASES}
    paths2 = json.loads(json.dumps(ts))
    paths2["paths"]["10V"] = res
    with patch(E, "PATHS", _Text(paths2)):
        eff2 = E.build()

    def variant(name, reg, path_res, effect, vn, curve_note):
        cases = {}
        for c in CASES:
            w = effect["cases"][c]["worst"]
            # every figure of a row is the one of the worst tone of effects.py (`worst`, chosen by the level at the antenna port): the ripple on the
            # 10 V rail and the sideband at that tone's own frequency, not the largest ripple or sideband over all the tones (which can be another tone)
            cases[c] = dict(level_v=w["v_ripple_v"], f_hz=w["f_hz"], sideband_dbc=w["sideband_dbc"],
                            spur_dbfs=w["spur_dbfs"], spur_antenna_dbm=w["spur_antenna_dbm"], margin_db=floor - w["spur_antenna_dbm"])
        phi = {}
        for st in ("typ", "worst"):
            f0, f1 = vn["band_hz"]
            dens = vn["v_rms"] / math.sqrt(f1 - f0)
            f = np.logspace(math.log10(f0), math.log10(f1), 2000)
            psrr = np.array([E.tlv_psrr_db(x, st) for x in f])
            kv = E.kv_hz_per_v("typ" if st == "typ" else "worst")
            dev = kv * g_tune * dens * 10 ** (-psrr / 20)
            phi[st] = math.sqrt(float(_trapz((dev / f) ** 2, f)))
        return dict(name=name, regulator=reg, cases=cases, curve=curve_note, noise_src=vn["src"], noise_v_rms=vn["v_rms"],
                    noise_band_hz=list(vn["band_hz"]), noise_phase_rms_rad=phi, noise_phase_dbc={k: 20 * math.log10(v) for k, v in phi.items()})
    rows = [variant("as built", "TPS7A4901", base, eff["effects"]["tune"], NOISE["TPS7A4901"], "ti-tps7a49-datasheet Fig. 18 p9"),
            variant("LP2985A-10", "LP2985A-10", res, eff2["effects"]["tune"], NOISE["LP2985A-10"], LP2985["src"])]
    for c in CASES:
        rows[1]["cases"][c]["delta_db"] = 20 * math.log10(rows[1]["cases"][c]["level_v"] / rows[0]["cases"][c]["level_v"])
    rows[1]["beyond_curve_hz"] = beyond
    return dict(variants=rows, floor_dbm=floor, lp2985=dict(points=LP2985["points"], unc_db=LP2985["unc_db"], src=LP2985["src"], note=LP2985["note"]),
                tlv_gain=g_tune)


# ---- the build ------------------------------------------------------------------------------------------------------------------------
def build():
    src = P.load_sources()
    return dict(source="analysis/35_supply_noise/options.py (ana-05 step 5); paths.py, effects.py, loadstep.py models with one part replaced in memory",
                case_text=CASE_TEXT, applied=False, clock=clock_options(src), fb4=fb4_options(src), tune=tune_options(src))


def check(d):
    ck = d["clock"]["variants"]
    assert ck[0]["name"] == "as built"
    for v in ck:
        lv = [v["cases"][c]["level_v"] for c in CASES]
        assert lv[0] <= min(lv[1:]) * (1 + 1e-9), (v["name"], "typical above a worst case")
    # a short puts the clock pins on the unfiltered rail: the level equals the 3V3D tap of the same variant
    sh = [v for v in ck if v["name"] == "fed from 3V3A, no bead"][0]
    assert abs(sh["cases"]["ambient"]["level_v"] / sh["upstream_tap_v"] - 1) < 0.05, "a short does not give the rail's own ripple"
    t = d["tune"]["variants"]
    assert t[0]["cases"]["ambient"]["level_v"] > 0 and t[1]["cases"]["ambient"]["level_v"] > 0
    return True


def files(d):
    return {OUT: P.dumps(d)}


def show(d):
    ck = d["clock"]
    print(f"clock supply (P5), ripple at the clock pins, uV (typical / worst over tolerance / worst with local temperature); U6 + Y2 draw {ck['max_current_a'] * 1e3:.1f} mA at the maximum, "
          f"room for a series drop {ck['allowed_drop_v'] * 1e3:.0f} mV (set by {ck['limited_by']})")
    for v in ck["variants"]:
        lv = " / ".join(f"{v['cases'][c]['level_v'] * 1e6:9.3f}" for c in CASES)
        dc = "" if v["dc_drop_v"] is None else f", DC drop {v['dc_drop_v'] * 1e3:6.1f} mV ({'inside' if v['within_supply_range'] else 'OUTSIDE'} the room)"
        rc = "" if not v["rc_corner_hz"] else f", RC corner {v['rc_corner_hz'] / 1e3:.1f} kHz"
        print(f"   {v['name']:26s} {lv} uV, {v['delta_db']['ambient']:+6.1f} dB vs as built (worst){dc}{rc}")
    print("FB4 (the PA): resonance with the capacitors behind it, tone at the PA pin, PA node of the load step")
    for v in d["fb4"]["variants"]:
        pa = v["load_step"]["pa"]["local_worst"]
        print(f"   {v['name']:30s} {v['mpn']:16s} peak {v['peak_gain_db']:+5.1f} dB at {v['f_peak_hz'] / 1e3:6.1f} kHz (resonates: {v['resonates']}; damped by "
              f"{v['zout_damps_ohm']} ohm), tone {v['tone_v']['ambient'] * 1e9:7.2f} nV, PA node {pa['low_v']:.2f} to {pa['high_v']:.2f} V "
              f"(margin {pa['margin_low_v'] * 1e3:+.0f} / {pa['margin_high_v'] * 1e3:+.0f} mV)")
    print(f"10 V rail, tune line (reference floor {d['tune']['floor_dbm']:.1f} dBm)")
    for v in d["tune"]["variants"]:
        w = v["cases"]["ambient"]
        print(f"   {v['name']:12s} ripple {w['level_v'] * 1e3:6.3f} mV, FM sideband {w['sideband_dbc']:6.1f} dBc, spur {w['spur_dbfs']:7.1f} dBFS, margin {w['margin_db']:7.1f} dB; "
              f"noise phase {v['noise_phase_rms_rad']['worst']:.2e} rad rms worst ({v['noise_phase_dbc']['worst']:.0f} dBc)")


def headlines(d):
    out = []
    for v in d["clock"]["variants"]:
        out.append((f"clock: ripple at the pins, {v['name']}, worst", v["cases"]["ambient"]["level_v"] * 1e6, "uV"))
    for v in d["fb4"]["variants"]:
        out += [(f"FB4 {v['mpn']}: resonance peak", v["peak_gain_db"], "dB"), (f"FB4 {v['mpn']}: PA node, high end worst", v["load_step"]["pa"]["local_worst"]["high_v"], "V")]
    for v in d["tune"]["variants"]:
        out += [(f"tune line, {v['name']}: ripple, worst", v["cases"]["ambient"]["level_v"] * 1e3, "mV"),
                (f"tune line, {v['name']}: spur margin to the reference floor, worst", v["cases"]["ambient"]["margin_db"], "dB")]
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="options", here=HERE, build=build, check=check, headlines=headlines, files=files, show=show)


if __name__ == "__main__":
    sys.exit(main())
