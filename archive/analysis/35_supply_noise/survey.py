"""ana-05 audit, stage 1: the whole-board survey of supply noise (coverage.yaml), every rail, regulator, bead and supply-sensitive
pin with a level, an effect, a reference and a method.

    ./run --native python3 analysis/35_supply_noise/survey.py [--check] [--show] [--worst] [--set NAME=VALUE ...]

Writes sim/survey.json (rows.<id>: typ, worst, lim, the corner of the worst, the method's numbers) and sim/fmcw_td.json (the
independent time-domain check of the effect chain, fmcw_td.py). `--show` prints the survey table from the committed data;
`--worst` prints, for each effect row, every factor of data/corners.yaml at the corner that gives its worst; `--set NAME=VALUE`
moves one row of data/corners.yaml (NAME its key, VALUE the value used as typ and both ends, or NAME.lo= / NAME.hi= one end) and
prints what changes, writing nothing.

Inputs (read, never copied): the tones at each tap (sim/paths.json, every case and corner of paths.py), the buck ripple
(sim/sources.json), the effects of effects.py for the post-mixer rows (sim/effects.json: the referral to the antenna port at the
folded output frequency and both gain directions), the PA load step (sim/loadstep.json), the reference floor (sim/compare.json),
the LTspice supply transfer of the IF stage (sim/if_supply.json, vendor LT6232 model), analysis 31's rail table
(rail_voltage.csv), its switching board circuit of the three bucks on the 12 V node (sim/survey_ltspice.json sv_board_12v: the
second method for the 12 V tones) and its survey rows (sim/survey.json), the RF figures of record through
analysis/34_if_adc/rf_inputs.py, the target set and limits, and every factor of data/corners.yaml.

The effects at the antenna port (dBm, against the reference floor of compare.json: a reference, not a limit):
  FM (VCO supply pushing, tune line): beta = K v / fm; each sideband of the leakage beat 20 log10(J1(b) / J0(b)),
      b = 2 beta |sin(pi fm tau)|; spur = leakage + sideband. Tune line: v at /10V through U7's rejection times its gain 1 + R6/R5.
  AM (gain blocks U9 / U13, LNAs U11 / U16, PA U14, VCO output, mixer gain): m = S v / 8.686 (S in dB/V); each sideband
      20 log10(m / 2) of the leakage; not range-correlated (no delay term).
  Post-mixer (ADC supply, IF amplifier supply, pull-up rail): the level at the converter in dBFS plus effects.py's full scale
      at the antenna port of that row (p_fs_dbm: the low receive and IF gains, the folded output frequency).
Worst case: `search` evaluates every combination of the corner-table rows the effect depends on (each tone of every case and
corner of the tap, the sensitivity's ends, the delays, the TX power) and keeps the largest level in dBm. The placeholder
isolation is held at its typical 40 dB (as analysis 34's headlines); each row states the level at the low end (30 dB) beside it.
"""
from __future__ import annotations

import argparse
import copy
import csv
import itertools
import json
import math
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT / "tools", ROOT / "analysis" / "34_if_adc", ROOT / "analysis" / "31_power", HERE):
    sys.path.insert(0, str(p))

SIM = HERE / "sim"
OUT = SIM / "survey.json"
PW = ROOT / "analysis" / "31_power"
CORNERS = HERE / "data" / "corners.yaml"
CASES = ("typ", "ambient", "local_typ", "local_worst")

# sensitivities of the victims (the corner table's rows; each with its sheet and page there): (typ, hi)
SENS = {
    "trf37a73": (0.33, 0.56),          # dB/V, ti-trf37a73-datasheet Fig. 1 p6
    "sky65404": (0.33, 1.32),          # dB/V, ASSUMED (no curve on skyworks-sky65404-datasheet)
    "tqp5525": (0.53, 1.74),           # dB/V, qorvo-tqp5525-datasheet p5, p7; 8.686 / 5 V saturated bound
    "hmc431_am": (0.1, 1.0),           # dB/V, ASSUMED (adi-hmc431lp4-datasheet gives no output power vs Vcc)
    "adl5802": (0.04, 0.1),            # dB/V, adi-adl5802-datasheet Fig. 8 and Fig. 5 p7
    "adl5802_ipos_leg": (0.0, 8.0e-3),  # A/V per IF output leg, adi-adl5802-datasheet Fig. 5 p7 (32 mA/V total; share ASSUMED <= 1/4)
    "fpga_iload_ma": (50.0, 300.0),    # mA, ASSUMED 3V3D digital load current step (no FPGA design current profile)
}
LT_SPLIT = (0.0, 1.0)                  # x leg: typical the LTspice difference with resistor mismatch, worst one section's whole error
SHEET = {   # value, sheet, page, what
    "tps3808_g09_vit": (0.84, "ti-tps3808-datasheet", 3, "TPS3808G09 threshold 0.84 V (Table 4-1)"),
    "tps3808_g18_vit": (1.67, "ti-tps3808-datasheet", 3, "TPS3808G18 threshold 1.67 V (Table 4-1)"),
    "tps3808_vit_acc": (0.015, "ti-tps3808-datasheet", 6, "threshold accuracy +-1.5 % (VIT <= 3.3 V)"),
    "ltc2292_ovdd_max": (3.6, "adi-ltc2293-2292-2291-datasheet", 5, "OVDD 0.5 to 3.6 V"),
    "ds181_vccint": ((0.95, 1.05), "amd-ds181-artix7-datasheet", 2, "VCCINT, VCCBRAM 0.95 to 1.05 V (-1 speed grade)"),
    "ds181_vccaux": ((1.71, 1.89), "amd-ds181-artix7-datasheet", 2, "VCCAUX, VCCADC 1.71 to 1.89 V"),
}


def sv(k):
    return SHEET[k][0]


def J(name, folder=SIM):
    return json.loads((folder / name).read_text())


CORNERS_34 = ROOT / "analysis" / "34_if_adc" / "data" / "corners.yaml"
FROM_34 = ("leak_delay_ns", "tx_rx_isolation_db")      # the leakage's delay and isolation: analysis 34's corner table is the record


def corners():
    """The corner table of this folder, with the rows FROM_34 read from analysis 34's table (typ, lo, hi): one value per quantity
    across the analyses (the ana-05 audit, stage 2: the leakage level and delay are not held separately here)."""
    cf = yaml.safe_load(CORNERS.read_text())["factors"]
    c34 = yaml.safe_load(CORNERS_34.read_text())["factors"]
    for k in FROM_34:
        cf[k].update({e: c34[k][e] for e in ("typ", "lo", "hi")})
    return cf


def rail_row(rail, part):
    for r in csv.DictReader(open(PW / "rail_voltage.csv")):
        if r["rail"] == rail and r["part"] == part:
            lo = min(float(r[c]) for c in ("min_ambient_v", "min_local_typ_v", "min_local_worst_v"))
            hi = max(float(r[c]) for c in ("max_ambient_v", "max_local_typ_v", "max_local_worst_v"))
            return {"typ_v": float(r["typ_v"]), "min_v": lo, "max_v": hi, "rec_min_v": float(r["rec_min_v"]),
                    "rec_max_v": float(r["rec_max_v"])}
    raise KeyError((rail, part))


def db(x):
    return 20 * math.log10(max(abs(x), 1e-300))


def j0(x):
    return sum((-1) ** k * (x / 2) ** (2 * k) / math.factorial(k) ** 2 for k in range(30))


def j1(x):
    return sum((-1) ** k * (x / 2) ** (2 * k + 1) / (math.factorial(k) * math.factorial(k + 1)) for k in range(30))


def fm_sideband_db(beta, fm, tau):
    b = 2 * beta * abs(math.sin(math.pi * fm * tau))
    return 20 * math.log10(max(abs(j1(b) / j0(b)), 1e-300))


# ---- the tones at a tap ----------------------------------------------------------------------------------------------------
def tap_tones(paths, key, tap, cases=CASES):
    """[(case, f, V peak, row)] of every tone of a tap in the given cases (each case's worst corner of paths.py: a state of the board)."""
    out = []
    for c in cases:
        for r in paths["paths"][key]["taps"][tap]["cases"][c]["tones"]:
            out.append((c, float(r["f_hz"]), float(r["level_v"]), r))
    return out


def tap_level(paths, key, tap):
    t = tap_tones(paths, key, tap)
    return {"typ_v": max(v for c, _, v, _ in t if c == "typ"), "worst_v": max(v for _, _, v, _ in t)}


# ---- the search on the effect ---------------------------------------------------------------------------------------------
def search(points, factors, level):
    """The largest `level(point, **corner)` over every point and every combination of `factors` ({name: (values...)}); returns
    (level, point, corner)."""
    best = None
    names = list(factors)
    for p in points:
        for combo in itertools.product(*[factors[n] for n in names]):
            kw = dict(zip(names, combo))
            v = level(p, **kw)
            if best is None or v > best[0]:
                best = (v, p, kw)
    return best


class Ctx:
    """Every input of the survey, read once (`over` is a what-if: {corner-table row: (typ, lo, hi)})."""

    def __init__(self, over=None):
        import effects as E
        import rf_inputs as RFI
        import targets as T
        self.E, self.RFI = E, RFI
        self.cf = corners()
        for k, v in (over or {}).items():
            self.cf[k].update(dict(zip(("typ", "lo", "hi"), v)))
        self.paths, self.src, self.eff = J("paths.json"), J("sources.json"), J("effects.json")
        self.cmp, self.ls = J("compare.json"), J("loadstep.json")
        self.ifs = J("if_supply.json") if (SIM / "if_supply.json").is_file() else None
        self.pw = json.loads((PW / "sim" / "survey.json").read_text())["rows"]
        self.board = json.loads((PW / "sim" / "survey_ltspice.json").read_text())["circuits"]["sv_board_12v"]["meas"]
        ts = T.load("default")
        self.iso = self.cf["tx_rx_isolation_db"]
        self.tx = {"typ": RFI.tx_dbm("typ"), "high": RFI.tx_dbm("high")}
        self.floor = float(self.cmp["reference"]["floor_dbm"])
        self.delays = dict(zip(("lo", "typ", "hi"), (self.cf["leak_delay_ns"][k] * 1e-9 for k in ("lo", "typ", "hi"))))
        self.slope = float(json.loads((ROOT / "analysis" / "33_rf_chain" / "overload.json").read_text())["handover"]["slope_hz_per_s"]["as_built"])
        self.g_tune = float(self.eff["inputs"]["tune_gain"])
        self.ts = ts

    def leak(self, tx_end, iso=None):
        return self.tx[tx_end] - (self.iso["typ"] if iso is None else iso)

    def s(self, row, end):
        c = self.cf[row]
        return c[end] if end in ("typ", "lo", "hi") else end


# ---- the rows --------------------------------------------------------------------------------------------------------------
def am_row(cx, key, tap, sens_row, what):
    """AM of the leakage by a ripple on an amplifier's supply: typ (typical tones, sensitivity, TX) and the searched worst."""
    tones = tap_tones(cx.paths, key, tap)

    def lvl(p, s, tx):
        _c, f, v, _r = p
        m = cx.s(sens_row, s) * v / 8.686
        return cx.leak(tx) + 20 * math.log10(max(m / 2, 1e-300))
    typ = max(lvl(p, "typ", "typ") for p in tones if p[0] == "typ")
    w, p, kw = search(tones, {"s": ("typ", "hi"), "tx": ("typ", "high")}, lvl)
    lev = tap_level(cx.paths, key, tap)
    return {"what": what, "typ": typ, "worst": w, "lim": cx.floor, "margin_db": cx.floor - w, "v_typ_v": lev["typ_v"], "v_worst_v": lev["worst_v"],
            "corner": {"case": p[0], "f_hz": p[1], "v_v": p[2], "sens_db_per_v": cx.s(sens_row, kw["s"]), "tx_dbm": cx.tx[kw["tx"]],
                       "isolation_db": cx.iso["typ"]},
            "worst_iso_low": w + (cx.iso["typ"] - cx.iso["lo"]), "sens_row": sens_row}


def fm_row(cx, kind):
    """VCO supply (pushing) or tune line (U7 through its rejection): spur at the antenna port, searched."""
    E = cx.E
    key, tap = ("3V0", "Net-(U10-VCC)") if kind == "vco" else ("10V", "/10V")
    tones = tap_tones(cx.paths, key, tap)

    def k_of(end):
        if kind == "vco":
            return cx.cf["push_mhz_per_v"][end] * 1e6
        return cx.cf["kv_mhz_per_v"][end] * 1e6

    def v_dev(f, v, shift):
        if kind == "vco":
            return v
        psrr = E.interp_log(E.TLV_PSRR, f, tail_db_per_dec=20.0) - cx.cf["tlv172_psrr_shift_db"][shift]
        return v * 10 ** (-psrr / 20) * cx.g_tune

    def lvl(p, k, tau, tx, shift="typ"):
        _c, f, v, _r = p
        beta = k_of(k) * v_dev(f, v, shift) / f
        return cx.leak(tx) + fm_sideband_db(beta, f, cx.delays[tau])
    fac = {"k": ("typ", "hi"), "tau": ("lo", "typ", "hi"), "tx": ("typ", "high")}
    if kind == "tune":
        fac["shift"] = ("typ", "hi")
    typ = max(lvl(p, "typ", "typ", "typ", "typ") for p in tones if p[0] == "typ")
    w, p, kw = search(tones, fac, lvl)
    f, v = p[1], p[2]
    beta = k_of(kw["k"]) * v_dev(f, v, kw.get("shift", "typ")) / f
    out = {"typ": typ, "worst": w, "lim": cx.floor, "margin_db": cx.floor - w,
           "corner": {"case": p[0], "f_hz": f, "v_v": v, "k_hz_per_v": k_of(kw["k"]), "tau_s": cx.delays[kw["tau"]], "tx_dbm": cx.tx[kw["tx"]],
                      "isolation_db": cx.iso["typ"], "beta": beta, **({"u7_shift_db": cx.cf["tlv172_psrr_shift_db"][kw["shift"]]} if kind == "tune" else {})},
           "worst_iso_low": w + (cx.iso["typ"] - cx.iso["lo"]), "effects_py_worst": max(cx.eff["effects"][kind]["cases"][c]["worst"]["spur_antenna_dbm"]
                                                                                        for c in ("ambient", "local_worst"))}
    if kind == "tune":
        # second method of the 12 V source: analysis 31's switching board circuit gives the ripple at U21's input pin (peak to peak, three
        # cases: one node; trace inductance, clocks in phase; trace, clocks a third apart); half of it, through U21's worst rejection at
        # the worst tone's frequency, replaces the model's /10V level
        import paths as P
        n21 = cx.board["rip_n21"]
        g21 = float(P.psrr_gain(P.psrr_points("U21", "worst"), [f])[0])
        v10 = max(n21) / 2 * g21
        beta2 = k_of(kw["k"]) * v_dev(f, v10, kw.get("shift", "typ")) / f
        out["board_sim"] = {"u21_input_pp_v": n21, "u21_gain_worst": g21, "v_10v_v": v10, "model_v_10v_v": v,
                            "spur_dbm": cx.leak(kw["tx"]) + fm_sideband_db(beta2, f, cx.delays[kw["tau"]])}
        out["uncertainty_db"] = math.sqrt(cx.cf["tps7a49_psrr_read_db"]["hi"] ** 2 + E.TLV_PSRR_READ_ERR_DB ** 2 + E.TUNE_KV_READ_ERR_DB ** 2)
    return out


def post_row(cx, eff_key, transfer=None):
    """A ripple entering after the mixer: effects.py's rows (level at the converter and its full scale at the antenna port per tone, case and
    gain direction). `transfer(row, end)` replaces the level at the pins (V) with another method's; the worst is searched over the rows
    (every case, tone and gain direction) and the transfer's ends."""
    rows = [(c, r) for c in ("typ", "ambient", "local_worst") for r in cx.eff["effects"][eff_key]["cases"][c]["rows"]]
    vfs = float(cx.eff["inputs"]["v_peak_full_scale_v"])

    def lvl(p, end="typ"):
        _c, r = p
        if transfer is None:
            return float(r["level_antenna_dbm"])
        return db(transfer(r, end) / vfs) + float(r["p_fs_dbm"])
    typ = max(lvl(p) for p in rows if p[0] == "typ")
    w, p, kw = search(rows, {"end": ("typ", "hi")} if transfer else {}, lvl)
    c, r = p
    return {"typ": typ, "worst": w, "lim": cx.floor, "margin_db": cx.floor - w,
            "corner": {"case": c, "f_hz": r["f_hz"], "f_out_hz": r["f_out_hz"], "gain_corner": r["gain_corner"], "p_fs_dbm": r["p_fs_dbm"],
                       "v_ripple_v": r["v_ripple_v"], **kw}}


def ifamp_transfer(cx):
    import if_supply_sim as IS

    def tr(r, end):
        f = float(r["f_hz"])
        corner = "typ" if r.get("gain_corner") is None else "low"
        leg = IS.transfer(cx.ifs, "va", "low", f, "leg")
        diff = IS.transfer(cx.ifs, "va", "low", f, "diff")
        split = cx.cf["lt6232_psrr_split"][end]
        return float(r["v_ripple_v"]) * max(diff, split * leg)
    return tr


def mixer_transfer(cx, extra):
    """LTspice (if_supply_sim, the 5VF injection): the difference at the pins with 1 % resistor mismatch, times (1 + the VSET bias-current
    term `extra`)."""
    import if_supply_sim as IS

    def tr(r, end):
        f = float(r["f_hz"])
        return float(r["v_ripple_v"]) * IS.transfer(cx.ifs, "v5", "low", f, "diff") * (1 + extra[end])
    return tr


def build(over=None):
    import if_model as M
    import paths as P
    cx = Ctx(over)
    nl = M.netlist()
    rows = {}

    # ---------------------------------------------------------------- the sources: bucks and the 12 V node
    s = cx.src["rails"]
    for rail, low in (("1V0", "17"), ("3V8", "18"), ("5V6", "19")):
        cs = s[rail]["cases"]
        pp_t = cs["typ"]["point"]["pp_v"]
        pp_w = max(cs[c]["worst_pp"]["pp_v"] for c in ("ambient", "local_typ", "local_worst"))
        if rail == "1V0":
            pp_w = max(pp_w, max(r["pp_v"] for r in cx.src["foldback_1v0"]["rows"]))
        sim = cx.board["rip_o%s" % low]
        rows["buck_" + rail.lower()] = {"typ": pp_t * 1e3, "worst": max(pp_w, max(sim)) * 1e3, "model_worst_mv": pp_w * 1e3,
                                        "board_sim_pp_mv": [x * 1e3 for x in sim], "unit": "mV p-p"}
    r10 = rail_row("1V0", "U30")
    band = sv("ds181_vccint")
    rows["buck_1v0"].update(lim=(band[1] - r10["max_v"]) * 2e3, dc_worst_v=r10["max_v"],
                            lim_text="twice the band left between the highest DC (analysis 31, local worst) and the VCCINT maximum")
    # the 12 V node: the model (paths.py, every capacitor of /power/12V, the three converters' currents) against analysis 31's switching circuit
    tune_rows = [r for c in ("typ",) for r in cx.eff["effects"]["tune"]["cases"][c]["rows"]]
    by_f = {}
    for r in tune_rows:
        by_f.setdefault(round(r["f_hz"]), []).append(r["v_node_v"])
    f_nom = min(by_f, key=lambda f: abs(f - 1.1e6))
    model_pp = 2 * sum(by_f[f_nom])                    # the three converters' fundamentals in phase at the nominal frequency
    n12 = cx.board["rip_n12"]
    rows["node_12v"] = {"typ": model_pp * 1e3, "worst": max(max(n12), max(cx.board["rip_n21"]), max(cx.board["rip_n18"])) * 1e3,
                        "model_in_phase_pp_mv": model_pp * 1e3, "board_sim_n12_pp_mv": [x * 1e3 for x in n12],
                        "board_sim_u21_pin_pp_mv": [x * 1e3 for x in cx.board["rip_n21"]],
                        "ratio_model_to_sim_db": db(model_pp / n12[0]), "unit": "mV p-p"}
    rows["jack"] = {"typ": cx.board["rip_con"][0] * 1e3, "worst": max(cx.board["rip_con"]) * 1e3, "unit": "mV p-p",
                    "attenuation_db": db(max(cx.board["rip_con"]) / max(n12))}

    # ---------------------------------------------------------------- the linear regulators' outputs (Information) and the 1V8 rail
    for key, tap, rid in (("10V", "/10V", "ldo_u21"), ("3V3A", "/3V3A", "ldo_u24"), ("3V3D", "/3V3D", "ldo_u25"),
                          ("ADC3V0", "/fpga/adc/3V0", "ldo_u39"), ("1V8", "/1V8", "ldo_u23")):
        lv = tap_level(cx.paths, key, tap)
        rows[rid] = {"typ": lv["typ_v"] * 1e6, "worst": lv["worst_v"] * 1e6, "unit": "uV"}
    for key, rid in (("3V0", "ldo_u20"), ("5V", "ldo_u22")):
        taps = cx.paths["paths"][key]["taps"]
        lvs = [tap_level(cx.paths, key, t) for t in taps]
        rows[rid] = {"typ": max(x["typ_v"] for x in lvs) * 1e6, "worst": max(x["worst_v"] for x in lvs) * 1e6, "unit": "uV",
                     "note": "the largest at any pin behind the regulator's beads (the regulator's own output is ideal in the model)"}
    r18 = rail_row("1V8", "U30")
    rows["ldo_u23"].update(dc_worst_v=r18["max_v"], dc_typ_v=r18["typ_v"], lim_hi_v=sv("ds181_vccaux")[1],
                           worst_v_total=r18["max_v"] + rows["ldo_u23"]["worst"] * 1e-6, typ_v_total=r18["typ_v"] + rows["ldo_u23"]["typ"] * 1e-6)

    # ---------------------------------------------------------------- supervisors: the lowest sense level with ripple against the threshold
    for rid, rail, ref, vit, buck_row in (("sup_u50", "1V0", "U50", "tps3808_g09_vit", "buck_1v0"), ("sup_u51", "1V8", "U51", "tps3808_g18_vit", None)):
        rr = rail_row(rail, ref)
        rip = rows[buck_row]["worst"] * 1e-3 / 2 if buck_row else rows["ldo_u23"]["worst"] * 1e-6
        rip_t = rows[buck_row]["typ"] * 1e-3 / 2 if buck_row else rows["ldo_u23"]["typ"] * 1e-6
        rows[rid] = {"typ": rr["typ_v"] - rip_t, "worst": rr["min_v"] - rip, "lim": sv(vit) * (1 + sv("tps3808_vit_acc")), "ripple_pk_v": rip,
                     "unit": "V"}

    # ---------------------------------------------------------------- digital 3V3D: load current through U25's output impedance
    zout = cx.cf["u25_zout_ohm"]
    il = cx.cf["fpga_iload_ma"]
    v_load = {"typ": zout["typ"] * il["typ"] * 1e-3, "hi": zout["hi"] * il["hi"] * 1e-3}
    # the clock pin and the FT2232H's PHY / PLL behind their beads: the ratio of tap to rail at the worst tone of paths.py
    taps3 = cx.paths["paths"]["3V3D"]["taps"]

    def ratio(tap):
        a, b = tap_level(cx.paths, "3V3D", tap), tap_level(cx.paths, "3V3D", "/3V3D")
        return a["worst_v"] / b["worst_v"]
    rows["digital_3v3d"] = {"typ": v_load["typ"] * 1e3, "worst": v_load["hi"] * 1e3, "unit": "mV",
                            "at_clock_mv": v_load["hi"] * ratio("Net-(U6-VDD)") * 1e3,
                            "at_vphy_mv": v_load["hi"] * ratio("Net-(U33-VPHY)") * 1e3, "zout_ohm": zout, "iload_ma": il,
                            "note": "behavioural: R_hf of the LD39200 times an assumed load step; the buck ripple at the rail is ldo_u25"}
    lv_phy = [tap_level(cx.paths, "3V3D", t) for t in ("Net-(U33-VPHY)", "Net-(U33-VPLL)")]
    rows["usb_phy"] = {"typ": max(x["typ_v"] for x in lv_phy) * 1e6, "worst": max(x["worst_v"] for x in lv_phy) * 1e6, "unit": "uV",
                       "with_load_step_uv": rows["digital_3v3d"]["at_vphy_mv"] * 1e3}
    ro = rail_row("3V3D", "U8")
    rip3 = rows["ldo_u25"]["worst"] * 1e-6 + v_load["hi"]
    rows["adc_ovdd"] = {"typ": ro["typ_v"] + rows["ldo_u25"]["typ"] * 1e-6 + v_load["typ"], "worst": ro["max_v"] + rip3,
                        "lim": sv("ltc2292_ovdd_max"), "unit": "V", "ripple_pk_v": rip3}
    clk = tap_level(cx.paths, "3V3D", "Net-(U6-VDD)")
    rows["clock"] = {"typ": clk["typ_v"] * 1e6, "worst": clk["worst_v"] * 1e6, "unit": "uV", "with_load_step_uv": rows["digital_3v3d"]["at_clock_mv"] * 1e3}
    for rid, key, tap in (("pll_avdd", "3V3A", "/3V3A"), ("pll_vp", "5V", "Net-(U1-VP)")):
        lv = tap_level(cx.paths, key, tap)
        rows[rid] = {"typ": lv["typ_v"] * 1e6, "worst": lv["worst_v"] * 1e6, "unit": "uV"}

    # ---------------------------------------------------------------- RF supplies: AM of the leakage, FM of the VCO
    rows["gain_blocks"] = am_row(cx, "3V0", "Net-(U9-VCC)", "trf37a73_db_per_v", "TRF37A73 gain against VCC (AM of the leakage)")
    g13 = am_row(cx, "3V0", "Net-(U13-VCC)", "trf37a73_db_per_v", "")
    if g13["worst"] > rows["gain_blocks"]["worst"]:
        rows["gain_blocks"] = dict(g13, what=rows["gain_blocks"]["what"])
    rows["lnas"] = am_row(cx, "3V0", "Net-(U11-VCC)", "sky65404_db_per_v", "SKY65404 gain against VCC (AM, assumed sensitivity)")
    rows["pa_supply"] = am_row(cx, "5V", "Net-(U14-VCC2)", "tqp5525_db_per_v", "TQP5525 gain against VCC (AM of the TX)")
    rows["vco"] = fm_row(cx, "vco")
    vam = am_row(cx, "3V0", "Net-(U10-VCC)", "hmc431_am_db_per_v", "")
    rows["vco"]["am_worst_dbm"] = vam["worst"]
    rows["tune"] = fm_row(cx, "tune")
    rows["mixer_am"] = am_row(cx, "5V", "/mixer/5VF", "adl5802_db_per_v", "ADL5802 conversion gain against VPOS and VSET")

    # ---------------------------------------------------------------- post-mixer: ADC supply, IF amplifier, pull-up rail
    rows["adc_supply"] = post_row(cx, "adc")
    if cx.ifs is not None:
        rows["ifamp"] = post_row(cx, "ifamp", ifamp_transfer(cx))
        rows["ifamp"]["curve_model_worst"] = post_row(cx, "ifamp")["worst"]
        import if_supply_sim as IS
        rows["ifamp"]["ltspice_at_1p1mhz"] = {w: IS.transfer(cx.ifs, "va", "typ", 1.1e6, w) for w in ("leg", "diff", "cm")}
        r49 = M.nominal("R49", nl)
        ipos = SENS["adl5802_ipos_leg"]
        r_pull = M.nominal("R54", nl)
        extra = {"typ": ipos[0] * r_pull, "hi": ipos[1] * r_pull}     # the VSET current per volt of 5VF (VSET follows 5VF at most 1:1) over the pull-up's 1 / R
        mix = post_row(cx, "mixer")
        mix_lt = post_row(cx, "mixer", mixer_transfer(cx, extra))
        rows["mixer_pullups"] = dict(mix, ltspice_worst=mix_lt["worst"], ltspice_typ=mix_lt["typ"], vset_term=extra, r49_ohm=r49)
        if mix_lt["worst"] > mix["worst"]:
            rows["mixer_pullups"].update(worst=mix_lt["worst"], margin_db=cx.floor - mix_lt["worst"], corner=mix_lt["corner"])
    st = [r for r in cx.cmp["rows"] if r["effect"] == "pa_step"]
    rows["pa_step"] = {"typ": next(r["level_dbm"] for r in st if r["case"] == "typ"), "worst": max(r["level_dbm"] for r in st), "lim": cx.floor}
    nodes = cx.ls["nodes"]
    rows["pa_step_rails"] = {"nodes": {k: {kk: v.get(kk) for kk in ("ref", "net") if kk in v} for k, v in nodes.items()}}

    # ---------------------------------------------------------------- the independent time-domain check (behavioural)
    import fmcw_td as TD
    cases = {}
    for rid in ("tune", "vco"):
        c = rows[rid]["corner"]
        cases[rid] = {"kind": "fm", "f_hz": c["f_hz"], "beta": c["beta"], "tau_s": c["tau_s"], "leak_dbm": c["tx_dbm"] - c["isolation_db"],
                      "slope_hz_per_s": cx.slope}
    c = rows["gain_blocks"]["corner"]
    cases["gain_blocks"] = {"kind": "am", "f_hz": c["f_hz"], "m": c["sens_db_per_v"] * c["v_v"] / 8.686, "tau_s": cx.delays["typ"],
                            "leak_dbm": c["tx_dbm"] - c["isolation_db"], "slope_hz_per_s": cx.slope}
    td = TD.run(cases)
    for k, v in td["cases"].items():
        rows[k]["td_dbm"] = v["spur_antenna_dbm_td"]
        rows[k]["td_difference_db"] = v["spur_antenna_dbm_td"] - rows[k]["worst"]
    for r in rows.values():
        if "lim" in r and "worst" in r and "margin_db" not in r and r.get("unit") in (None, "dBm"):
            r["margin_db"] = r["lim"] - r["worst"]
    out = {"source": "analysis/35_supply_noise/survey.py (ana-05 audit, stage 1)", "reference_floor_dbm": cx.floor,
           "isolation_db": cx.iso, "tx_dbm": cx.tx, "sheet": {k: {"value": v[0], "sheet": v[1], "page": v[2], "what": v[3]} for k, v in SHEET.items()},
           "sens": SENS, "lt_split": LT_SPLIT, "rows": rows}
    return out, td


def show(d):
    print("survey of %s; reference floor %.1f dBm (as-built 100 us ramp)" % (d["source"], d["reference_floor_dbm"]))
    for k, r in d["rows"].items():
        if "typ" not in r:
            continue
        u = r.get("unit", "dBm")
        lim = ("  ref/limit %.4g" % r["lim"]) if "lim" in r else ""
        mg = ("  margin %.1f dB" % r["margin_db"]) if "margin_db" in r else ""
        print("%-16s typ %10.4g  worst %10.4g %-6s%s%s" % (k, r["typ"], r["worst"], u, lim, mg))


def worst(d):
    for k, r in d["rows"].items():
        if "corner" in r:
            print("%-14s %8.1f dBm at %s" % (k, r["worst"], json.dumps(r["corner"])))


def _parse_set(items):
    cf = corners()
    over = {}
    for it in items:
        name, val = it.split("=", 1)
        row, _, end = name.partition(".")
        v = float(val)
        t, lo, hi = cf[row]["typ"], cf[row]["lo"], cf[row]["hi"]
        if end == "lo":
            lo = v
        elif end == "hi":
            hi = v
        else:
            t = lo = hi = v
        over[row] = (t, lo, hi)
    return over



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
    ap.add_argument("--worst", action="store_true")
    ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args(argv)
    if a.show or a.worst:
        d = J("survey.json")
        show(d) if a.show else worst(d)
        return 0
    if a.set:
        base = J("survey.json")
        d, _ = build(_parse_set(a.set))
        print("what-if %s (nothing written):" % ", ".join(a.set))
        for k, r in d["rows"].items():
            if "worst" in r and k in base["rows"] and abs(r["worst"] - base["rows"][k]["worst"]) > 1e-9:
                print("  %-16s worst %.4g -> %.4g" % (k, base["rows"][k]["worst"], r["worst"]))
        return 0
    d, td = build()
    text = json.dumps(stable(d), indent=1, sort_keys=True) + "\n"
    ttext = json.dumps(stable(td), indent=1, sort_keys=True) + "\n"
    if a.check:
        bad = [p.name for p, t in ((OUT, text), (SIM / "fmcw_td.json", ttext)) if not p.is_file() or p.read_text() != t]
        print("stale: " + ", ".join(bad) if bad else "survey: the committed data match")
        return 1 if bad else 0
    OUT.write_text(text)
    (SIM / "fmcw_td.json").write_text(ttext)
    show(d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
