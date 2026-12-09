#!/usr/bin/env python3
"""ana-03 step 5 (finding R4): overload and protection of the receive path against the TX leakage, the LNA's absolute maximum
as a rule for bring-up, the antenna ports' ESD and DC return, and the LO level with the PA off.

What it computes (2-RX, 5.8 GHz):

  1. The TX power at the SMA in three cases: typ (the stage table's typical figures), low (every stage at its minimum: the
     VCO's -1 dBm, the PA's 29.5 dB, the pad's 3.5 dB) and high (every stage at its maximum: the PA's 36 dB, the pad's 2.5 dB,
     the lossless blocks and coupler; the PA is then 1.0 dB inside its 1 dB input point, so the level is a linear one). The
     overload cases (tol_high, temp_high) take the highest TX power over the ambient from tx.json instead, the splitter's bound
     for the unterminated ADF4158 input (finding R5) included: the bound drives the PA past its 1 dB point, a compressed PA
     delivers at least its 1 dB output power, and its saturated power is unpublished, so the PA is taken at its typical 1 dB output
     point (33 dBm), the highest the datasheet supports. That makes the worst leakage a lower bound, settled by the PA's saturated
     power or the bench. Without the bound the maximum is tx.py's linear maxima at the cold ambient (tx_max.no_bound).
     The handover's lowest leakage (tol_low) takes tx.py's lowest no-bound case over the ambient (the minima at the hot ambient).
  2. The leakage at the receive antenna port, TX power less the isolation (the target set's 40 dB is a placeholder: the
     isolation is the user's antenna design; limits.yaml `tx_rx_isolation_min_db` is open and this model reports it).
  3. The receive chain from the antenna port to the mixer for that leakage, per case (`typ`; `tol_high`: the sheets' extremes in
     the overload direction, the supply at the gain block's pin and the ambient 0 to 70 C; `temp_high`: the same with the local
     temperature of the parts clamped at their rated maximum): running level, input 1 dB point and absolute maximum of each
     stage, the margins, and the isolation that gives the criterion's margin (3 dB under the 1 dB point, `LP.MARGIN_OK_DB`:
     limits.yaml `tx_rx_isolation_min_db`) at the limiting stage. Levels after a stage that compresses are overstated (small
     signal); the first stage to compress is the headline. The mixer's input 1 dB point is published at VSET 5 V only (Fig. 60);
     the board's VSET is unknown (R11), so the isolation is given with the published point and with the lowest point derived over
     the sheet's VSET span (rx_path.py's rule), and the bring-up rule takes the larger.
  4. The bring-up rules that follow (LNA +1 dBm, the TX load, the LO only with the PA on, handling).
  5. ESD and DC return at the antenna ports: the ratings of the LNA (RX ports) and the PA (TX port) against stress levels, the
     netlist's proof that the port nets hold only the connector, the shunt capacitor and the chip pin, and the options (a shorted
     quarter-wave stub, a shunt inductor, a low-capacitance diode) with their loss and match at 5.6, 5.8 and 5.9 GHz.
  6. The LO level at the mixer with the PA on and off, with the stage table's 15 dB coupler and with the openEMS coupler Z1.
  7. The handover to ana-04 and ana-06: the leakage level at the antenna port and at the mixer, and the delay with its beat
     frequency, each with its bounds.

Run (one evaluation, alone; prints its table):

    ./run --native uv run python analysis/33_rf_chain/overload.py [--show] [--check] [--verbose] [--set NAME=VALUE ...]

NAME is a refdes of the netlist (R22, R23, C48, C57, R9, ...), `tx_rx_isolation_db` (the target set's isolation), `margin_db`
(the margin criterion, default 3 dB), `vset` (the mixer's VSET, V), `ambient`, `ambient_cold`, `leak_delay_ns` (the typical delay of
the leakage path), `pa_off_gain_db` (the PA's through gain when disabled: unpublished, default 0 dB = the best case), `esd_kv` (the
stress of the headline row), `shunt_l_nh` and `esd_c_pf` (the element of the headline option row). The run prints what changed
against the committed `overload.json`; `--check` compares and never writes. Without --show or --check it writes `overload.json` and
`overload.csv` (the `handover` block is what ana-04 and ana-06 read).
"""
from __future__ import annotations

import csv
import importlib.util
import io
import json
import math
import statistics
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
import targets as tgt  # noqa: E402

DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
JSON_OUT = DATA / "overload.json"
CSV_OUT = DATA / "overload.csv"
IMP_CSV = ROOT / "analysis" / "18_impedance" / "data" / "impedance_2rx.csv"
COUPLER_JSON = HERE / "coupler.json"
C_M_S = 299792458.0
PATHS = {"rx_p1": "p1", "rx_p2": "p2"}
CASES = ("typ", "tol_high", "temp_high")     # the cases judged; `tol_low` carries the lowest gains for the handover only
RL_CAP_DB = 60.0                             # return losses above this are reported as 60 (an ideal open)
READ_OP1DB_DB = 0.5                       # stages.csv p1_gain op1db_src: read from the graph at 5.8 GHz, +-0.5 dB


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


RP = _load("rfchain_rx_path_ov", HERE / "rx_path.py")
OD = _load("rfchain_overdata", HERE / "overdata.py")
RX, LP, NET = RP.RX, RP.LP, RP.NET
SP = LP.splitter_module()
fnum = RP.fnum
db, undb = LP.db, LP.undb


# ---- the board, read from the netlist ---------------------------------------------------------------------------------
# What the model was written for; the build stops when the schematic differs (tests/test_rf_chain.py checks the same lists).
PORT_NODES = {                       # the antenna-port nets hold only these pins: no diode, resistor or inductor to ground
    "Net-(U11-RF_IN)": {("P1", "1"), ("C48", "1"), ("U11", "3")},
    "Net-(U16-RF_IN)": {("P2", "1"), ("C57", "1"), ("U16", "3")},
    "Net-(U15-Pad1)": {("U15", "1"), ("Z1", "2")},
}
EXPECTED_NETS = {
    ("U14", "13"): "Net-(U14-RFOUT)", ("Z1", "1"): "Net-(U14-RFOUT)",
    ("U11", "1"): "Net-(U11-V_ENABLE)", ("R22", "1"): "Net-(U11-V_ENABLE)", ("U16", "1"): "Net-(U16-V_ENABLE)", ("R23", "1"): "Net-(U16-V_ENABLE)",
    ("R22", "2"): "Net-(C49-Pad1)", ("L2", "2"): "Net-(C49-Pad1)", ("FB6", "2"): "Net-(C49-Pad1)",
    ("R23", "2"): "Net-(C58-Pad1)", ("L4", "2"): "Net-(C58-Pad1)", ("FB8", "2"): "Net-(C58-Pad1)",
    ("U11", "6"): "Net-(U11-VCC)", ("L2", "1"): "Net-(U11-VCC)", ("U16", "6"): "Net-(U16-VCC)", ("L4", "1"): "Net-(U16-VCC)",
    ("U11", "4"): "Net-(U11-RF_OUT)", ("C46", "1"): "Net-(U11-RF_OUT)", ("C46", "2"): "Net-(U9-RFIN)", ("U9", "2"): "Net-(U9-RFIN)",
    ("U16", "4"): "Net-(U16-RF_OUT)", ("C55", "1"): "Net-(U16-RF_OUT)", ("C55", "2"): "Net-(U13-RFIN)", ("U13", "2"): "Net-(U13-RFIN)",
}
EXPECTED_VALUES = {"C48": "0.5p", "C57": "0.5p", "R22": "100", "R23": "100"}
EXPECTED_MPN = {"U11": "SKY65404-31", "U16": "SKY65404-31", "U14": "QPA9501TR13", "U9": "TRF37A73IDSGR", "U13": "TRF37A73IDSGR",
                "U29": "ADL5802ACPZ-R7", "U27": "5400BL15B0050001E", "U28": "5400BL15B0050001E"}


def check_netlist(nl) -> None:
    errs = []
    for net, nodes in PORT_NODES.items():
        got = set(nl.nets.get(net, []))
        if got != nodes:
            errs.append(f"net {net}: pins {sorted(got)}, the model was written for exactly {sorted(nodes)}")
    for (ref, pin), net in EXPECTED_NETS.items():
        got = nl.byref.get(ref, {}).get(pin)
        if got != net:
            errs.append(f"{ref} pin {pin}: net {got!r}, the model was written for {net!r}")
    for ref, val in EXPECTED_VALUES.items():
        if ref not in nl.comps or nl.comps[ref]["value"] != val:
            errs.append(f"{ref}: value {nl.comps.get(ref, {}).get('value')!r}, the model was written for {val!r}")
    for ref, mpn in EXPECTED_MPN.items():
        if nl.comps.get(ref, {}).get("mpn") != mpn:
            errs.append(f"{ref}: MPN {nl.comps.get(ref, {}).get('mpn')!r}, the model was written for {mpn!r}")
    if errs:
        raise SystemExit("overload: the schematic differs from what this model was written for:\n  " + "\n  ".join(errs))


# ---- TX power at the SMA ----------------------------------------------------------------------------------------------
def srange(row: dict) -> tuple[float, float, float]:
    """(typical, lowest, highest) gain of a table stage; a bound the table does not give is the typical."""
    typ = fnum(row["gain_db"]) or 0.0
    lo, hi = fnum(row["gain_min_db"]), fnum(row["gain_max_db"])
    return typ, typ if lo is None else lo, typ if hi is None else hi


def split_range() -> tuple[float, float, float]:
    """TX-arm gain of the matched star: typical and the resistor-tolerance corners (splitter.py's own solver, ports at 50 ohm)."""
    val, tol, _ = SP.read_board()
    typ = SP.typical(val["R9"], val["R11"], val["R12"])["tx_db"]
    b = SP.bounds(val["R9"], val["R11"], val["R12"], tol, 0.0, 0.0, 0.0)
    return typ, b["tx_min_db"], b["tx_max_db"]


def pa_past_p1db_with_bound() -> dict:
    """How far the splitter bound (finding R5) drives the PA past its 1 dB input point, read from the level plan (levels.csv,
    written by level_plan.py before this model runs): the PA row of the bound's high corners at 25 C and cold, and the
    TX-arm gain of the bound. The overload worst case takes the PA at its typical 1 dB output point there for this reason."""
    want = {"tx_bound_high", "tx_bound_high_cold"}
    path = HERE / "levels.csv"
    if (DATA / "levels.csv").exists():                 # a what-if's own level plan, when its scratch copy has the bound rows
        scratch = list(csv.DictReader((DATA / "levels.csv").open()))
        if want <= {r["scenario"] for r in scratch}:
            path = DATA / "levels.csv"
    rows = list(csv.DictReader(path.open()))

    def pick(scen, sid, col):
        return next(float(r[col]) for r in rows if r["board"] == "2rx" and r["scenario"] == scen and r["stage_id"] == sid)
    out = {scen: dict(pa_past_p1db_db=-pick(scen, "pa", "margin_p1db_db"), split_tx_db=pick(scen, "split_tx", "gain_db"),
                      pa_out_linear_dbm=pick(scen, "pa", "p_out_dbm"))
           for scen in ("tx_bound_high", "tx_bound_high_cold")}
    out["source"] = f"{path.relative_to(ROOT)}: the PA (U14) and the TX splitter arm rows of tx_bound_high and tx_bound_high_cold"
    return out


def _tx_ambient_cases():
    """tx.json (the what-if's scratch copy when it has the cases, else the committed one) and its no-bound cases inside the ambient
    range of the requirements (0 to 70 C): the handover's bounds are both over the ambient, the local-temperature case is left out."""
    path = HERE / "tx.json"
    if (DATA / "tx.json").exists():                     # a what-if's own TX result, when its scratch copy has the cases
        scratch = json.loads((DATA / "tx.json").read_text())
        if "cases" in scratch:
            path = DATA / "tx.json"
    t = json.loads(path.read_text())
    lo, hi = t["inputs"]["ambient_cold_c"], t["inputs"]["ambient_hot_c"]
    amb = [c for c, v in t["cases"].items() if lo <= v["t_c"] <= hi]
    return path, t, amb


def tx_min_over_ambient() -> dict:
    """The lowest TX power at the SMA over tx.py's no-bound cases at 0 to 70 C (the minima at the hot ambient): the handover's
    lowest leakage."""
    path, t, amb = _tx_ambient_cases()
    name = min(amb, key=lambda c: t["cases"][c]["sma_dbm"])
    c = t["cases"][name]
    return dict(case=name, t_c=c["t_c"], sma_dbm=c["sma_dbm"], source=f"{path.relative_to(ROOT)} cases.{name}")


def tx_max_no_bound(rows: dict) -> dict:
    """The highest TX power at the SMA over tx.py's no-bound cases at 0 to 70 C (tx.py runs before this model: run.py order rx_path,
    tx, overload): the maxima at the cold ambient, a linear level. There the PA is inside its 1 dB input point at its minimum 1 dB
    point and below its typical one, so compression would only lower it."""
    path, t, amb = _tx_ambient_cases()
    name = max(amb, key=lambda c: t["cases"][c]["sma_dbm"])
    c = t["cases"][name]
    pa = rows["pa"]
    return dict(case=name, t_c=c["t_c"], sma_dbm=c["sma_dbm"], sma_w=c["sma_w"], pa_out_dbm=c["pa_out_dbm"], pa_gain_db=c["pa_gain_db"],
                pa_past_p1db_db=c["pa_past_p1db_db"], pa_out_minus_op1db_min_db=c["pa_out_dbm"] - fnum(pa["op1db_min_dbm"]),
                pa_out_minus_op1db_typ_db=c["pa_out_dbm"] - fnum(pa["op1db_dbm"]), source=f"{path.relative_to(ROOT)} cases.{name}")


def tx_max_over_temperature(rows: dict) -> dict:
    """The highest TX power at the SMA the data supports, over every case of tx.py at 0 to 70 C, the splitter bound (finding R5)
    included. With the bound's high end the cascade drives the PA past its 1 dB input point; a compressed PA delivers at least its
    1 dB output power and its saturated power (the true maximum) is unpublished, so the highest level the datasheet supports is the
    PA at its typical 1 dB output point (tx.py's sma_at_pa_op1db_dbm[1]). Taken when it is above the no-bound linear maximum: then it
    is a lower bound on the worst leakage, settled by the PA's saturated power or the bench."""
    nb = tx_max_no_bound(rows)
    path, t, _ = _tx_ambient_cases()
    lo_t, hi_t = t["inputs"]["ambient_cold_c"], t["inputs"]["ambient_hot_c"]
    comp = {k: v for k, v in t.get("bound_cases", {}).items() if v.get("linear_overstated") and lo_t <= v["t_c"] <= hi_t}
    if not comp:
        return dict(nb, basis="no_bound_linear", lower_bound=False,
                    compression_note="the no-bound maximum, a linear level (no case past the PA's 1 dB point): compression would only lower it")
    name = max(comp, key=lambda k: (comp[k]["sma_at_pa_op1db_dbm"][1], -comp[k]["t_c"]))
    c = comp[name]
    sma = c["sma_at_pa_op1db_dbm"][1]
    if sma <= nb["sma_dbm"]:
        return dict(nb, basis="no_bound_linear", lower_bound=False,
                    compression_note="the no-bound linear maximum is above the PA's typical 1 dB output point with the bound")
    pa = rows["pa"]
    return dict(case=name, t_c=c["t_c"], sma_dbm=sma, sma_w=undb(sma) * 1e-3, pa_out_dbm=fnum(pa["op1db_dbm"]), pa_gain_db=c["pa_gain_db"],
                pa_past_p1db_db=c["pa_past_p1db_db"], basis="bound_at_pa_op1db_typ", lower_bound=True,
                source=f"{path.relative_to(ROOT)} bound_cases.{name}.sma_at_pa_op1db_dbm[1] (the PA at its typical 1 dB output point)",
                no_bound=nb,
                compression_note=(f"with the splitter bound (finding R5) the cascade drives the PA {c['pa_past_p1db_db']:.1f} dB past its 1 dB input point "
                                  f"(linear {c['sma_dbm']:.1f} dBm, overstated); a compressed PA delivers at least its 1 dB output power, and the "
                                  f"highest the datasheet supports is its typical 1 dB output point ({fnum(pa['op1db_dbm']):g} dBm, no maximum published), "
                                  f"{sma:.1f} dBm at the port. The saturated power is unpublished, so this is a lower bound on the worst leakage; "
                                  f"the PA's saturated power or the bench settles it"))


def tx_power(rows: dict, split: tuple) -> dict:
    """TX power at the SMA and the drive of the PA, per case, from the stage table's typical, minimum and maximum."""
    out = {}
    vco = rows["vco"]
    v_typ, v_low = fnum(vco["out_level_dbm"]), fnum(vco["out_level_min_dbm"])
    pa = rows["pa"]
    for k, name in enumerate(("typ", "low", "high")):
        p = v_low if name == "low" else v_typ
        g = {"split_tx": split[k]}
        for sid in ("pad_tx", "dcblock_pa", "pa", "coupler"):
            g[sid] = srange(rows[sid])[k]
        pa_in = p + g["split_tx"] + g["pad_tx"] + g["dcblock_pa"]
        pa_out = pa_in + g["pa"]
        sma = pa_out + g["coupler"]
        ip1_in = fnum(pa["op1db_min_dbm"] if name != "typ" else pa["op1db_dbm"]) - g["pa"] + 1
        out[name] = dict(vco_dbm=p, gains_db=g, pa_in_dbm=pa_in, pa_out_dbm=pa_out, sma_dbm=sma, pa_margin_p1db_db=ip1_in - pa_in,
                         sma_w=undb(sma) * 1e-3)
    return out


# ---- the receive chain ----------------------------------------------------------------------------------------------------
def trf_combos(row: dict, pin: dict, temps: dict, kind: str) -> list[dict]:
    """The gain block at each end of the temperature range and each end of its supply at the pin (gain, output and input 1 dB point)."""
    t_hot = temps["hot"] if kind == "tol" else temps["trf_hot_clamped"]
    typ = (fnum(row["gain_db"]), fnum(row["nf_db"]), fnum(row["op1db_dbm"]))
    out = []
    # the ends of the range and the 25 C point of the sheet's figures (the input 1 dB point against temperature is not monotonic)
    for t in sorted({temps["cold"], t_hot, *([25] if temps["cold"] <= 25 <= t_hot else [])}):
        for v in (pin["min"], pin["max"]):
            f = RX.trf_at(v, min(t, RX.TRF_T_MAX_DATA_C), *typ)
            out.append(dict(t_c=t, vcc=round(v, 3), gain_db=f["gain_db"], op1db_dbm=f["op1db_dbm"],
                            ip1db_in_dbm=f["op1db_dbm"] - f["gain_db"] + 1))
    return out


def mixer_ip1(temps: dict, kind: str, vset) -> tuple[float, float]:
    """(lowest derived, lowest published) input 1 dB point of the mixer in the case, referred to the board's own balun output:
    the sheet's figure is referenced to its test balun's input, so the balun's loss (the board's U27 row) comes off."""
    t_hot = temps["hot"] if kind == "tol" else temps["mixer_hot_clamped"]
    add = LP.mixer_addback_db()
    derived = RX.adl_bounds(temps["cold"], t_hot, vset)["ip1db_min_dbm"] - add
    published = RX.adl_bounds(temps["cold"], t_hot, RX.P60_VSET)["ip1db_min_dbm"] - add
    return derived, published


def rx_chain(rows: dict, pref: str, case: str, temps: dict, pin: dict, vset, p_ant: float, margin_db: float) -> dict:
    """Stages from the antenna port to the mixer's RF pins for a level `p_ant` at the port. Gains in the overload direction (`high`)
    or the lowest (`low`); the input 1 dB point of each stage at its lowest."""
    kind, direction = ("typ", "typ") if case == "typ" else case.split("_")
    stages, p, g_cum = [], p_ant, 0.0
    for key in ("lna", "dc1", "gain", "dc2", "balun", "dc3", "mixer"):
        row = rows["mixer"] if key == "mixer" else rows[f"{pref}_{key}"]
        extra = {}
        der = None                          # the derived (below the published VSET) input 1 dB point, where it differs from `ip1`
        if key == "mixer":
            gain = 0.0
            if kind == "typ":
                ip1 = der = RX.ADL_TABLE["ip1db_dbm"] - LP.mixer_addback_db()
            else:
                der, ip1 = mixer_ip1(temps, kind, vset)              # ip1: published (Fig. 60, VSET 5 V); der: the lowest over the VSET span (R11)
        elif key == "gain" and kind != "typ":
            combos = trf_combos(row, pin, temps, kind)
            gains = [c["gain_db"] for c in combos]
            gain = min(gains) if direction == "low" else max(gains)
            ip1 = min(c["ip1db_in_dbm"] for c in combos)
            extra["combos"] = [{k: round(v, 3) for k, v in c.items()} for c in combos]
        else:
            typ, lo, hi = srange(row)
            gain = typ if direction == "typ" else (lo if direction == "low" else hi)
            ip1 = None
            if key == "lna":                                   # the sheet's input 1 dB point: output point less gain plus 1 (stages.csv)
                ip1 = fnum(row["op1db_dbm"]) - typ + 1 if kind == "typ" else fnum(row["op1db_min_dbm"]) - lo + 1
            elif key == "gain":
                ip1 = fnum(row["op1db_dbm"]) - fnum(row["gain_db"]) + 1
        max_in = fnum(row["max_in_dbm"])
        der = ip1 if der is None else der
        st = dict(stage=row["stage_id"], refdes=row["refdes"], role=row["role"], p_in_dbm=p, gain_db=gain, p_out_dbm=p + gain,
                  g_before_db=g_cum, ip1db_in_dbm=ip1, ip1db_derived_in_dbm=der, max_in_dbm=max_in,
                  margin_p1db_db=None if ip1 is None else ip1 - p, margin_p1db_derived_db=None if der is None else der - p,
                  margin_abs_db=None if max_in is None else max_in - p,
                  ant_limit_p1db_dbm=None if ip1 is None else ip1 - g_cum, ant_limit_p1db_derived_dbm=None if der is None else der - g_cum,
                  ant_limit_abs_dbm=None if max_in is None else max_in - g_cum, **extra)
        st["status_p1db"] = status(st["margin_p1db_db"], margin_db) if ip1 is not None else "n/a"
        st["status_abs"] = status(st["margin_abs_db"], margin_db) if max_in is not None else "n/a"
        stages.append(st)
        p += gain
        g_cum += gain
    return dict(case=case, p_ant_dbm=p_ant, stages=stages, g_to_mixer_pins_db=g_cum, p_mixer_pins_dbm=p)


def status(margin: float, margin_db: float) -> str:
    """fail below 0 dB, marginal below the criterion's margin, pass otherwise (level_plan's rule with the criterion as a parameter)."""
    return "fail" if margin < 0 else ("marginal" if margin < margin_db else "pass")


def limiting(stages: list[dict], key: str) -> dict | None:
    c = [s for s in stages if s[key] is not None]
    if not c:
        return None
    s = min(c, key=lambda x: x[key])
    return dict(stage=s["stage"], refdes=s["refdes"], margin_db=s[key])


def isolation_needed(stages: list[dict], p_tx: float, margin_db: float) -> dict:
    """The isolation that leaves `margin_db` under each stage's 1 dB point and under its absolute maximum: P_tx less the
    antenna-referred limit plus the margin; the largest is the stage that sets it."""
    out = {}
    for tag, key in (("p1db", "ant_limit_p1db_dbm"), ("p1db_derived", "ant_limit_p1db_derived_dbm"), ("abs", "ant_limit_abs_dbm")):
        c = [s for s in stages if s[key] is not None]
        excluded = []
        if tag == "abs":
            # a stage reaches its absolute maximum at the level where an earlier stage is already past its 1 dB point only in the
            # small-signal model: the level there is overstated, so the stage is left out (and named)
            def valid(s):
                return all(e["ip1db_in_dbm"] is None or e["ip1db_in_dbm"] - (s[key] + e["g_before_db"]) >= 0 for e in stages[:stages.index(s)])
            excluded = [s["refdes"] for s in c if not valid(s)]
            c = [s for s in c if valid(s)]
        s = max(c, key=lambda x: p_tx - x[key])
        out[tag] = dict(stage=s["stage"], refdes=s["refdes"], ant_limit_dbm=s[key], at_margin_db=p_tx - s[key] + margin_db,
                        at_zero_db=p_tx - s[key], **({"excluded_overstated": excluded} if tag == "abs" else {}))
    return out


# ---- the LO level ---------------------------------------------------------------------------------------------------------
def lo_levels(rows: dict, chain: dict, z1_drop_db: float, off_gain_db: float, nominal_db: float = 15.0) -> dict:
    """The LO level at the mixer's LO pins: PA on at the three corners and PA off (the PA's through gain `off_gain_db`: its
    disabled isolation is unpublished, 0 dB is the best case, an upper bound). `z1_computed` is the stage table, which carries Z1
    from the openEMS run (the coupler with its line loss, and the /LO route and the two vias: coupler.json); `assumed_15db` is the
    level plan before that run: the footprint name's 15 dB coupling and no route loss, kept for comparison."""
    lo_min, lo_max = fnum(rows["mixer_lo"]["min_in_dbm"]), fnum(rows["mixer_lo"]["max_in_dbm"])
    corners = LP.corners(rows)
    res = dict(limits=dict(min_dbm=lo_min, max_dbm=lo_max, typ_dbm=LP.LO_TYP_DBM), z1_drop_db=z1_drop_db, pa_off_gain_db=off_gain_db,
               nominal_coupling_db=nominal_db)
    for variant in ("z1_computed", "assumed_15db"):
        v = {}
        for name in ("typ", "low", "high"):
            st = LP.build_stages("2rx", chain, rows, "lo", corners[name])
            if variant == "assumed_15db":
                st = [s.copy(gain_db=-nominal_db) if s.sid == "coupler" else (s.copy(gain_db=0.0) if s.sid == "lo_vias" else s) for s in st]
            tab = LP.cascade(st, LP.vco_dbm(rows, corners[name]))
            pins = tab[-1]["p_out_dbm"]
            v[f"on_{name}"] = dict(pins_dbm=pins, margin_low_db=pins - lo_min, margin_high_db=lo_max - pins)
            if name == "typ":
                pa_i = next(i for i, s in enumerate(st) if s.sid == "pa")
                off = [s.copy(gain_db=off_gain_db, nf_db=None, ip1db=None, max_in=None) if i == pa_i else s for i, s in enumerate(st)]
                tab_off = LP.cascade(off, LP.vco_dbm(rows, corners["typ"]))
                p_off = tab_off[-1]["p_out_dbm"]
                v["off"] = dict(pins_dbm=p_off, margin_low_db=p_off - lo_min, drive_at_pa_dbm=next(r for r in tab if r["stage"] == "pa")["p_in_dbm"])
        res[variant] = v
    return res


# ---- protection --------------------------------------------------------------------------------------------------------------
def hbm_stress(v: float) -> dict:
    """The human body model's discharge of a body at `v` volts: peak current through 1.5 kohm and the energy of 100 pF."""
    return dict(kv=v / 1000.0, i_peak_a=v / OD.HBM_R_OHM, energy_uj=0.5 * OD.HBM_C_F * v * v * 1e6)


def shunt_b(kind: str, value: float, f_hz: float, z_stub: float = OD.Z0_OHM) -> float:
    """Normalised susceptance magnitude b = |Y| Z0 of a shunt element on a 50 ohm line: inductor (nH), capacitor (pF), or a shorted
    stub of electrical length 90 degrees at the design frequency (`value` ignored)."""
    w = 2 * math.pi * f_hz
    if kind == "L":
        return OD.Z0_OHM / (w * value * 1e-9)
    if kind == "C":
        return w * value * 1e-12 * OD.Z0_OHM
    if kind == "stub":
        theta = math.pi / 2 * f_hz / (OD.F_DESIGN_GHZ * 1e9)
        return OD.Z0_OHM / (z_stub * math.tan(theta))
    raise ValueError(kind)


def mismatch(b: float) -> dict:
    """A shunt susceptance of magnitude b (normalised) in a matched 50 ohm line: |S21|^2 = 4 / (4 + b^2), |S11|^2 = b^2 / (4 + b^2)."""
    return dict(loss_db=-10 * math.log10(4 / (4 + b * b)) + 0.0,
                return_loss_db=min(-10 * math.log10(b * b / (4 + b * b)) if b else math.inf, RL_CAP_DB))   # a stub is an open exactly at its design frequency


def stub_length_mm() -> tuple[float, float]:
    """Quarter-wave length (mm) of a 0.17 mm F.Cu microstrip stub at the design frequency on JLC06161H-3313: eps_eff from analysis 18."""
    rows = [r for r in csv.DictReader(IMP_CSV.open()) if r["board"] == "2rx" and r["layer"] == "F.Cu" and r["width_mm"] == "0.17"
            and r["model"] == "microstrip" and r["er_eff"]]
    eeff = statistics.median(float(r["er_eff"]) for r in rows)
    return C_M_S / (4 * OD.F_DESIGN_GHZ * 1e9 * math.sqrt(eeff)) * 1e3, eeff


def options(c_match_pf: float, l_nh: float, c_pf: float) -> dict:
    """The DC-return and ESD options at the antenna port, each as an ideal shunt element (no parasitics, no loss of its own: an
    inductor's or diode's own loss adds to these figures): loss and return loss over the band, and the change of the shunt capacitance the
    LNA's match uses (the 0.5 pF of C48)."""
    out = {}
    stub_mm, eeff = stub_length_mm()
    cases = [("stub", "shorted quarter-wave stub (a track, no part)", None),
             *[("L", f"shunt inductor {x:g} nH", x) for x in sorted({*OD.SHUNT_L_NH, l_nh})],
             *[("C", f"low-capacitance diode {x:g} pF", x) for x in sorted({*OD.ESD_DIODE_C_PF, c_pf})]]
    for kind, label, val in cases:
        per = {}
        for fg in OD.BAND_GHZ:
            f = fg * 1e9
            b = shunt_b(kind, val, f)
            m = mismatch(b)
            w = 2 * math.pi * f
            if kind == "L":
                dc = -1 / (w * w * val * 1e-9) * 1e12            # effective shunt capacitance change, pF (an inductor takes susceptance away)
            elif kind == "C":
                dc = val
            else:
                dc = -b / (w * OD.Z0_OHM) * 1e12                 # the stub's own susceptance is inductive: equivalent pF taken away
            per[f"{fg:.2f}"] = dict(loss_db=m["loss_db"], return_loss_db=m["return_loss_db"], delta_c_eff_pf=dc, delta_c_eff_of_match=dc / c_match_pf)
        key = "stub" if kind == "stub" else f"{kind}_{val:g}{'nh' if kind == 'L' else 'pf'}"
        out[key] = dict(kind=kind, label=label, value=val, bands=per,
                        worst_loss_db=max(p["loss_db"] for p in per.values()), worst_return_loss_db=min(p["return_loss_db"] for p in per.values()),
                        dc_return={"stub": "yes: a DC short to ground", "L": "yes: a DC short to ground", "C": "no: only the diode's leakage"}[kind],
                        discharge_path={"stub": "a short to ground for the low-frequency content of a discharge; clamp level and the stub's inductance not quantified here",
                                        "L": "a short to ground for the low-frequency content; the inductor's current rating and pulse behaviour are the part's",
                                        "C": "a clamp: its clamping voltage and the pulse (TLP) data are the part's"}[kind])
    out["_stub"] = dict(length_mm=stub_mm, eps_eff=eeff, design_ghz=OD.F_DESIGN_GHZ)
    return out


def esd_table(kv_head: float) -> dict:
    rx = []
    for kv in sorted({*OD.STRESS_KV, kv_head}):
        s = hbm_stress(kv * 1000)
        rx.append(dict(s, ratio_to_rating=kv * 1000 / OD.LNA_ESD["hbm_v"], over_rating=kv * 1000 > OD.LNA_ESD["hbm_v"]))
    tx = []
    for kv in sorted({*OD.STRESS_KV, kv_head}):
        s = hbm_stress(kv * 1000)
        tx.append(dict(s, ratio_to_class_floor=kv * 1000 / OD.PA_ESD["hbm_v_min"], over_guarantee=kv * 1000 > OD.PA_ESD["hbm_v_min"]))
    return dict(
        rx=dict(parts="U11, U16 (SKY65404-31)", hbm_v=OD.LNA_ESD["hbm_v"], hbm_class=OD.LNA_ESD["hbm_class"], cdm_v=OD.LNA_ESD["cdm_v"],
                mm_v=OD.LNA_ESD["mm_v"], source=f"{OD.LNA} p2 Table 2", note=OD.LNA_ESD_NOTE, stress=rx,
                input_dc_blocked=OD.LNA_INPUT_DC_BLOCKED, input_dc_source=f"{OD.LNA} p1 Figure 1"),
        tx=dict(parts="U14 (QPA9501)", hbm_class=OD.PA_ESD["hbm_class"], hbm_v_min=OD.PA_ESD["hbm_v_min"], hbm_v_max=OD.PA_ESD["hbm_v_max"],
                cdm_class=OD.PA_ESD["cdm_class"], source=f"{OD.PA} p10 Handling Precautions", stress=tx,
                output_dc_blocked=OD.PA_OUTPUT_DC_BLOCKED, output_dc_source=f"{OD.PA} p1 Functional Block Diagram"),
        standard=dict(hbm=f"JS-001 network {OD.HBM_C_F * 1e12:g} pF through {OD.HBM_R_OHM:g} ohm; {OD.HBM_CLASS_LIMITS}",
                      stress_levels="IEC 61000-4-2 contact-discharge levels 1 to 4 (2, 4, 6, 8 kV): what-if levels, not requirements; the project has no "
                                    "ESD requirement, so the user sets the level"))


# ---- the whole evaluation ----------------------------------------------------------------------------------------------------
def build() -> dict:
    nl = NET.read()
    check_netlist(nl)
    rows = LP.load_rows("2rx")
    chain = yaml.safe_load(LP.CHAINS["2rx"].read_text())
    ts = tgt.load("default")           # `--set tx_rx_isolation_db=45` and the other targets reach the model here
    P = tgt.params(ts)
    iso = P["tx_rx_isolation_db"]["value"]
    bw, t_chirp = P["chirp_bandwidth_hz"]["value"], P["chirp_duration_s"]["value"]
    margin_db = whatif.number("margin_db", LP.MARGIN_OK_DB)
    vset_s = whatif.get("vset")
    vset = None if vset_s is None else float(vset_s)
    off_gain = whatif.number("pa_off_gain_db", 0.0)
    delay_typ_ns = whatif.number("leak_delay_ns", LP.ASSUMED["leak_delay_s"][0] * 1e9)
    esd_kv = whatif.number("esd_kv", OD.HEADLINE_STRESS_KV)
    l_nh = whatif.number("shunt_l_nh", OD.HEADLINE_L_NH)
    c_pf = whatif.number("esd_c_pf", OD.HEADLINE_C_PF)
    temps = RP.temperatures(rows)
    rails = RP.rail_rows()
    pins = {"p1": RP.pin_voltages(rails["U9"]), "p2": RP.pin_voltages(rails["U13"])}
    split = split_range()
    tx = tx_power(rows, split)
    bound_pa = pa_past_p1db_with_bound()
    tx_max = tx_max_over_temperature(rows)
    # the overload cases take the highest TX power over the ambient, the splitter bound included (with it the PA at its typical 1 dB output
    # point, a lower bound); the local temperature only heats the PA and lowers its gain, so temp_high keeps the same TX power with the
    # receive parts at their clamped local temperature
    tx_min = tx_min_over_ambient()       # the handover's lowest leakage: tx.py's minima at the hot ambient
    p_tx = {"typ": tx["typ"]["sma_dbm"], "tol_high": tx_max["sma_dbm"], "temp_high": tx_max["sma_dbm"], "tol_low": tx_min["sma_dbm"]}

    rx = {}
    for path, pref in PATHS.items():
        res = {}
        for case in (*CASES, "tol_low"):
            p_ant = p_tx[case] - iso
            ch = rx_chain(rows, pref, case, temps, pins[pref], vset, p_ant, margin_db)
            if case in CASES:
                ch["limiting_p1db"] = limiting(ch["stages"], "margin_p1db_db")
                ch["limiting_p1db_derived"] = limiting(ch["stages"], "margin_p1db_derived_db")
                ch["limiting_abs"] = limiting(ch["stages"], "margin_abs_db")
                ch["isolation_needed"] = isolation_needed(ch["stages"], p_tx[case], margin_db)
                first = next((i for i, s in enumerate(ch["stages"]) if s["margin_p1db_db"] is not None and s["margin_p1db_db"] < 0), None)
                ch["first_compressing_stage"] = None if first is None else ch["stages"][first]["refdes"]
                ch["overstated_after"] = None if first is None else [s["refdes"] for s in ch["stages"][first + 1:]]
            res[case] = ch
        rx[path] = res

    p1 = rx["rx_p1"]
    unc = math.hypot(READ_OP1DB_DB, RX.READ_DB)
    iso_rows = {c: dict(p_tx_dbm=p_tx[c], at_margin_db=p1[c]["isolation_needed"]["p1db"]["at_margin_db"],
                        at_zero_margin_db=p1[c]["isolation_needed"]["p1db"]["at_zero_db"], stage=p1[c]["isolation_needed"]["p1db"]["refdes"],
                        derived_at_margin_db=p1[c]["isolation_needed"]["p1db_derived"]["at_margin_db"],
                        derived_at_zero_margin_db=p1[c]["isolation_needed"]["p1db_derived"]["at_zero_db"],
                        derived_stage=p1[c]["isolation_needed"]["p1db_derived"]["refdes"],
                        abs_at_zero_db=p1[c]["isolation_needed"]["abs"]["at_zero_db"], abs_at_margin_db=p1[c]["isolation_needed"]["abs"]["at_margin_db"],
                        abs_stage=p1[c]["isolation_needed"]["abs"]["refdes"]) for c in CASES}
    lna_abs = fnum(rows["p1_lna"]["max_in_dbm"])
    assert lna_abs == OD.LNA_ABS_MAX_ENABLED_DBM, "stages.csv and overdata.py disagree on the LNA's absolute maximum"
    worst_tx = p_tx["tol_high"]
    rules = dict(
        lna_abs_max_dbm=lna_abs, lna_abs_max_disabled_dbm=OD.LNA_ABS_MAX_DISABLED_DBM,
        lna_always_enabled=True,
        lna_enable_basis="V_ENABLE (U11 pin 1, U16 pin 1) is R22 / R23 (100 ohm) to the LNA's own supply net behind L2 / L4 and FB6 / FB8: the "
                         "pin is high whenever the 3V0 rail is up, so the enabled rating (+1 dBm) holds whenever the board is powered; the +10 dBm "
                         "disabled rating holds only unpowered",
        attenuation_for_abs_max_db=worst_tx - lna_abs, attenuation_for_abs_max_with_margin_db=worst_tx - lna_abs + margin_db,
        attenuation_for_any_abs_max_db=max(iso_rows["tol_high"]["abs_at_zero_db"], iso_rows["temp_high"]["abs_at_zero_db"]),
        any_abs_max_stage=iso_rows["tol_high"]["abs_stage"],
        attenuation_for_lna_linear_db=worst_tx - (p1["tol_high"]["stages"][0]["ip1db_in_dbm"] - margin_db),
        attenuation_for_linear_db=max(iso_rows["tol_high"]["at_margin_db"], iso_rows["temp_high"]["at_margin_db"]),
        attenuation_for_linear_derived_db=max(iso_rows["tol_high"]["derived_at_margin_db"], iso_rows["temp_high"]["derived_at_margin_db"]),
        tx_load_w=tx_max["sma_w"], tx_load_dbm=worst_tx,
        tx_load_basis=f"the PA's enable must follow a rated 50 ohm load at the TX connector (the highest TX power over the ambient, tx.py case {tx_max['case']} at "
                      f"{tx_max['t_c']:g} C" + (", the PA at its typical 1 dB output point: a lower bound, the saturated power unpublished)" if tx_max.get("lower_bound") else ")"),
        lo_needs_pa=True, pa_mode_note="the host script runs PA mode 1 (PA on during the ramp, off in the gap: docs/firmware-asbuilt.md section 2), so the LO is absent in the gap")
    coupler = json.loads(COUPLER_JSON.read_text())
    z1_drop = coupler["lo_drop_from_pa_output_db"]["5.80"]
    lo = lo_levels(rows, chain, z1_drop, off_gain, coupler["nominal_coupling_db"])
    esd = esd_table(esd_kv)
    c_match_pf = NET.farads(nl.comps["C48"]["value"]) * 1e12
    opts = options(c_match_pf, l_nh, c_pf)
    dc_return = dict(
        nets={n: sorted(f"{r}.{p}" for r, p in nodes) for n, nodes in PORT_NODES.items()},
        verdict="no DC path to ground on any of the three antenna ports: each net holds the connector, the 0.5 pF shunt (C48, C57) and the chip pin; "
                "RF_IN of the LNA and RFOUT of the PA are capacitor-coupled inside the parts",
        match_c_pf=c_match_pf)

    # the handover: leakage level and delay with their bounds
    tau = dict(typ=delay_typ_ns * 1e-9, min=OD.LEAK_PATH_M[0] / C_M_S, max=OD.LEAK_PATH_M[1] / C_M_S)
    slopes = dict(target_set=bw / t_chirp, as_built=OD.AS_BUILT_CHIRP["bandwidth_hz"] / OD.AS_BUILT_CHIRP["duration_s"])
    handover = dict(
        isolation_db=dict(value=iso, status="placeholder of the target set (open limit): the user's antenna design",
                          source="analysis/targets/default.yaml tx_rx_isolation_db"),
        leak_at_antenna_port_dbm=dict(low=p_tx["tol_low"] - iso, typ=p_tx["typ"] - iso, high=p_tx["tol_high"] - iso),
        leak_at_mixer_pins_dbm=dict(low=p1["tol_low"]["p_mixer_pins_dbm"], typ=p1["typ"]["p_mixer_pins_dbm"], high=p1["tol_high"]["p_mixer_pins_dbm"]),
        gain_antenna_to_mixer_pins_db=dict(low=p1["tol_low"]["g_to_mixer_pins_db"], typ=p1["typ"]["g_to_mixer_pins_db"], high=p1["tol_high"]["g_to_mixer_pins_db"]),
        tx_dbm=dict(low=p_tx["tol_low"], typ=p_tx["typ"], high=p_tx["tol_high"]),
        tx_basis=f"low: tx.py's lowest no-bound TX case over the 0 to 70 C ambient ({tx_min['source']} at {tx_min['t_c']:g} C); high: the highest TX "
                 f"power over the ambient ({tx_max['source']} at {tx_max['t_c']:g} C" +
                 ("; with the splitter bound the PA compresses, so this is its typical 1 dB output point, a lower bound on the highest leakage" if tx_max.get("lower_bound") else "") +
                 "); the receive gains of the same direction (tol_low, tol_high)",
        delay_ns={k: v * 1e9 for k, v in tau.items()},
        delay_basis=OD.LEAK_PATH_SOURCE,
        beat_hz={name: {k: s * v for k, v in tau.items()} for name, s in slopes.items()},
        slope_hz_per_s=slopes, as_built_chirp=OD.AS_BUILT_CHIRP["source"],
        isolation_for_margin_db=dict(typ=iso_rows["typ"]["at_margin_db"], worst=max(iso_rows["tol_high"]["at_margin_db"], iso_rows["temp_high"]["at_margin_db"])),
        note="levels are small-signal (not limited by compression); the small-signal level at the mixer is overstated once a stage compresses")
    return dict(
        inputs=dict(isolation_db=iso, isolation_status="placeholder, open limit", margin_db=margin_db, esd_kv=esd_kv, ambient_cold_c=temps["cold"], ambient_hot_c=temps["hot"],
                    t_hot_gain_block_clamped_c=temps["trf_hot_clamped"], t_hot_mixer_clamped_c=temps["mixer_hot_clamped"], vset_v=vset,
                    split_tx_db=dict(typ=split[0], low=split[1], high=split[2]),
                    cases="typ: the stage table's typical figures; tol_high: every figure at its overload-direction extreme over the sheets' minimum and maximum, the supply at the "
                          "gain block's pin and the ambient 0 to 70 C; temp_high: the same with the local temperature clamped at the rated maximum; tol_low: the lowest gains and the lowest TX "
                          "power over the ambient (handover only); the TX power of tol_high is the highest over tx.py's cases at 0 to 70 C with the splitter "
                          "bound (the PA at its typical 1 dB output point where the bound compresses it), that of tol_low tx.py's lowest no-bound case at 0 to 70 C",
                    figures_at_25c_only="TX chain (VCO, PA, pad, coupler), LNA, balun, DC blocks: the same figures in tol and temp (stage table)",
                    uncertainty_db=unc, uncertainty_basis=f"the gain block's output 1 dB point read from its graph (+-{READ_OP1DB_DB} dB, stages.csv) and its gain (+-{RX.READ_DB} dB): "
                                                           "isolation and its margins are quoted to whole dB"),
        tx=tx, leakage_p_tx_dbm=p_tx, rx=rx, isolation=iso_rows, rules=rules, lo=lo, esd=esd, dc_return=dc_return, options=opts, handover=handover,
        tx_max=tx_max, tx_min=tx_min,
        splitter_bound=bound_pa,
        splitter_bound_note=(f"the overload worst case includes the splitter bound of finding R5: with the bound (TX arm up to "
                             f"{bound_pa['tx_bound_high']['split_tx_db']:+.1f} dB) the PA is {bound_pa['tx_bound_high']['pa_past_p1db_db']:.1f} dB past its 1 dB "
                             f"input point at 25 C and {bound_pa['tx_bound_high_cold']['pa_past_p1db_db']:.1f} dB cold (level plan), so its output is taken at its "
                             f"typical 1 dB output point ({tx_max['pa_out_dbm']:.1f} dBm), the highest the datasheet supports; the saturated power is "
                             f"unpublished, so the worst leakage is a lower bound until the PA's saturated power or the bench gives it")
                            if tx_max.get("lower_bound") else "the no-bound linear maximum is the highest TX power; the splitter bound does not raise it")


# ---- output ----------------------------------------------------------------------------------------------------------------
def _round(o, n=4):
    if isinstance(o, dict):
        return {k: _round(v, n) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_round(v, n) for v in o]
    if isinstance(o, float):
        return round(o, n) if math.isfinite(o) else str(o)
    return o


CSV_COLUMNS = ["path", "case", "stage", "refdes", "p_in_dbm", "gain_db", "ip1db_in_dbm", "margin_p1db_db", "status_p1db", "max_in_dbm", "margin_abs_db", "status_abs"]


def csv_text(d: dict) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, lineterminator="\n")
    w.writeheader()
    for path, res in d["rx"].items():
        for case, ch in res.items():
            for s in ch["stages"]:
                row = {"path": path, "case": case, **{k: s[k] for k in CSV_COLUMNS[2:]}}
                w.writerow({k: (round(v, 2) if isinstance(v, float) else ("" if v is None else v)) for k, v in row.items()})
    return buf.getvalue()


def build_files(d: dict) -> dict:
    return {JSON_OUT: whatif.dumps(_round(d)), CSV_OUT: csv_text(_round(d))}


def headlines(snap: dict) -> list:
    """The numbers the table shows (label, value, unit), rounded to the uncertainty behind them (the gain block's readings: isolation and its
    margins to whole dB; the table-only levels to 0.1 dB)."""
    r1 = lambda x: round(x, 1) + 0.0   # noqa: E731
    r0 = lambda x: round(x) + 0.0   # noqa: E731
    p1 = snap["rx"]["rx_p1"]
    rows = []
    for c in ("low", "typ", "high"):
        rows.append((f"TX power at the SMA, {c}", r1(snap["tx"][c]["sma_dbm"]), "dBm"))
    rows.append(("TX power at the SMA, high, in watts", round(snap["tx"]["high"]["sma_w"], 2), "W"))
    iso = snap["inputs"]["isolation_db"]
    for c in CASES:
        ch = p1[c]
        rows.append((f"leakage at the RX port, {c}, at the target-set isolation", r1(ch["p_ant_dbm"]), "dBm"))
    for c in CASES:
        lim = p1[c]["limiting_p1db"]
        rows.append((f"margin to the 1 dB point at the target-set isolation, {c}", r0(lim["margin_db"]), "dB"))
        rows.append((f"stage that limits the margin at the target-set isolation, {c}", lim["refdes"], ""))
    for c in CASES:
        i = snap["isolation"][c]
        rows.append((f"isolation for the margin criterion to the 1 dB point, {c}", r0(i["at_margin_db"]), "dB"))
        rows.append((f"stage that sets that isolation, {c}", i["stage"], ""))
    for c in ("tol_high", "temp_high"):
        i = snap["isolation"][c]
        rows.append((f"isolation for the margin with the mixer's derived 1 dB point (VSET 2 V), {c}", r0(i["derived_at_margin_db"]), "dB"))
    rows.append(("isolation to the 1 dB point exactly (no margin), tol_high", r0(snap["isolation"]["tol_high"]["at_zero_margin_db"]), "dB"))
    ru = snap["rules"]
    rows.append(("LNA absolute maximum input, enabled (always, when powered)", ru["lna_abs_max_dbm"], "dBm"))
    rows.append(("attenuation TX to RX for the LNA's absolute maximum, no margin", r0(ru["attenuation_for_abs_max_db"]), "dB"))
    rows.append(("attenuation TX to RX for the LNA's absolute maximum with the margin", r0(ru["attenuation_for_abs_max_with_margin_db"]), "dB"))
    rows.append(("attenuation TX to RX for the first stage to reach its absolute maximum, no margin", r0(ru["attenuation_for_any_abs_max_db"]), "dB"))
    rows.append(("attenuation TX to RX that keeps the LNA under its 1 dB point with the margin", r0(ru["attenuation_for_lna_linear_db"]), "dB"))
    rows.append(("attenuation TX to RX for a linear receiver (margin to the 1 dB point)", r0(ru["attenuation_for_linear_db"]), "dB"))
    rows.append(("same with the mixer's derived 1 dB point (until VSET is measured)", r0(ru["attenuation_for_linear_derived_db"]), "dB"))
    rows.append(("TX load rating the PA needs before it is enabled", r1(ru["tx_load_w"]), "W"))
    mx = p1["tol_high"]["stages"][-1]
    rows.append(("mixer margin to its published 1 dB point, tol_high, small signal (overstated after U9)", r0(mx["margin_p1db_db"]), "dB"))
    rows.append(("mixer margin to its derived 1 dB point, tol_high, small signal (overstated after U9)", r0(mx["margin_p1db_derived_db"]), "dB"))
    lo = snap["lo"]
    for v in ("z1_computed", "assumed_15db"):
        rows.append((f"LO at the mixer, PA on, typ, {v.replace('_', ' ')}", r1(lo[v]["on_typ"]["pins_dbm"]), "dBm"))
        rows.append((f"LO at the mixer, PA off, upper bound, {v.replace('_', ' ')}", r1(lo[v]["off"]["pins_dbm"]), "dBm"))
    rows.append(("LO minimum of the mixer", lo["limits"]["min_dbm"], "dBm"))
    e = snap["esd"]
    kv = snap["inputs"]["esd_kv"]
    head = next(s for s in e["rx"]["stress"] if abs(s["kv"] - kv) < 1e-9)
    rows.append(("LNA HBM rating", e["rx"]["hbm_v"], "V"))
    rows.append(("PA HBM guaranteed (class floor)", e["tx"]["hbm_v_min"], "V"))
    rows.append((f"{kv:g} kV body discharge over the LNA's rating", r0(head["ratio_to_rating"]), "times"))
    rows.append((f"{kv:g} kV body discharge, HBM peak current", round(head["i_peak_a"], 2), "A"))
    o = snap["options"]
    rows.append(("shorted stub, quarter wave at 5.8 GHz, length", r1(o["_stub"]["length_mm"]), "mm"))
    rows.append(("shorted stub, worst loss over 5.6 to 5.9 GHz", round(o["stub"]["worst_loss_db"], 3), "dB"))
    for k, v in o.items():
        if k.startswith(("L_", "C_")):
            rows.append((f"{v['label']}, worst loss over the band", round(v["worst_loss_db"], 2), "dB"))
    h = snap["handover"]
    rows.append(("leakage delay, typ", round(h["delay_ns"]["typ"], 2), "ns"))
    rows.append(("leakage beat, typ, target-set chirp", r0(h["beat_hz"]["target_set"]["typ"]), "Hz"))
    rows.append(("leakage beat, typ, as-built chirp", r0(h["beat_hz"]["as_built"]["typ"]), "Hz"))
    return rows


def check(d: dict) -> None:
    """The model's own checks (--check): the ordering of the cases, the level continuity along the chain, the isolation formula, the
    LNA rule against the margin rule and the LO ordering."""
    tx = d["tx"]
    assert tx["low"]["sma_dbm"] <= tx["typ"]["sma_dbm"] <= tx["high"]["sma_dbm"]
    for path, res in d["rx"].items():
        for case, ch in res.items():
            st = ch["stages"]
            for a, b in zip(st, st[1:]):
                assert abs(a["p_out_dbm"] - b["p_in_dbm"]) < 1e-9, (path, case, a["stage"])
        t, w = res["typ"], res["tol_high"]
        for a, b in zip(t["stages"], w["stages"]):
            if a["margin_p1db_db"] is not None:
                assert b["margin_p1db_db"] <= a["margin_p1db_db"] + 1e-9, (path, a["stage"])
        assert res["temp_high"]["limiting_p1db"]["margin_db"] <= t["limiting_p1db"]["margin_db"], path
        for case in CASES:
            ch = res[case]
            need = ch["isolation_needed"]["p1db"]
            p_tx = d["leakage_p_tx_dbm"][case]
            assert abs(need["at_margin_db"] - (p_tx - need["ant_limit_dbm"] + d["inputs"]["margin_db"])) < 1e-9
            # at the isolation that gives the margin the limiting stage's margin is the criterion
            ch2 = rx_chain_from(d, path, case, p_tx - need["at_margin_db"])
            assert abs(ch2 - d["inputs"]["margin_db"]) < 1e-6, (path, case, ch2)
    assert d["isolation"]["typ"]["at_margin_db"] <= d["isolation"]["tol_high"]["at_margin_db"]
    assert d["rules"]["attenuation_for_abs_max_db"] < d["rules"]["attenuation_for_linear_db"], \
        "the LNA's absolute maximum must be reached at a lower isolation than the first compression point"
    for v in ("z1_computed", "assumed_15db"):
        assert d["lo"][v]["off"]["pins_dbm"] <= d["lo"][v]["on_typ"]["pins_dbm"] - d["lo"]["pa_off_gain_db"] + 1e-9


def rx_chain_from(d: dict, path: str, case: str, p_ant: float) -> float:
    """The smallest margin to a 1 dB point at antenna level p_ant, from the stored stages (levels shift one for one)."""
    return min(s["ip1db_in_dbm"] - (s["p_in_dbm"] - d["rx"][path][case]["p_ant_dbm"] + p_ant) for s in d["rx"][path][case]["stages"]
               if s["ip1db_in_dbm"] is not None)


def show(d: dict) -> None:
    print("\nTX power at the SMA:")
    for c, t in d["tx"].items():
        g = t["gains_db"]
        print(f"  {c:5s} VCO {t['vco_dbm']:6.2f}  split {g['split_tx']:6.2f}  pad {g['pad_tx']:6.2f}  dc {g['dcblock_pa']:5.2f}  PA {g['pa']:5.1f}  "
              f"coupler {g['coupler']:5.2f}  -> PA in {t['pa_in_dbm']:6.2f}, out {t['pa_out_dbm']:6.2f}, SMA {t['sma_dbm']:6.2f} dBm  (PA {t['pa_margin_p1db_db']:+.2f} dB to its 1 dB input point)")
    for path in ("rx_p1",):
        print(f"\nreceive chain {path}, leakage at {d['inputs']['isolation_db']:g} dB isolation (levels dBm, margins dB):")
        for case in CASES:
            ch = d["rx"][path][case]
            print(f"  {case}: at the port {ch['p_ant_dbm']:.2f} dBm; first compressing stage {ch['first_compressing_stage']}")
            for s in ch["stages"]:
                if s["ip1db_in_dbm"] is None and s["max_in_dbm"] is None:
                    continue
                m1 = "" if s["margin_p1db_db"] is None else f"{s['margin_p1db_db']:+6.2f} ({s['status_p1db']})"
                m2 = "" if s["margin_abs_db"] is None else f"{s['margin_abs_db']:+6.2f} ({s['status_abs']})"
                print(f"     {s['refdes']:10s} in {s['p_in_dbm']:6.2f}  1 dB point {'' if s['ip1db_in_dbm'] is None else format(s['ip1db_in_dbm'], '6.2f')}  margin {m1:18s}  abs max "
                      f"{'' if s['max_in_dbm'] is None else format(s['max_in_dbm'], '5.1f')}  margin {m2}")
    print("\nisolation that leaves the margin (and exactly the 1 dB point, and the absolute maximum):")
    for c, i in d["isolation"].items():
        print(f"  {c:9s} P_tx {i['p_tx_dbm']:.2f} dBm: {i['at_margin_db']:.1f} dB ({i['stage']}), at the 1 dB point {i['at_zero_margin_db']:.1f} dB, "
              f"absolute maximum {i['abs_at_zero_db']:.1f} dB ({i['abs_stage']})")
    print("\nLO at the mixer pins (dBm; the mixer's range is {min_dbm:g} to {max_dbm:g}):".format(**d["lo"]["limits"]))
    for v in ("z1_computed", "assumed_15db"):
        lo = d["lo"][v]
        print(f"  {v:12s} PA on typ {lo['on_typ']['pins_dbm']:6.2f}, low {lo['on_low']['pins_dbm']:6.2f}, high {lo['on_high']['pins_dbm']:6.2f}; PA off <= {lo['off']['pins_dbm']:6.2f}")
    print("\noptions at the antenna port (worst over 5.6 to 5.9 GHz, ideal elements):")
    for k, v in d["options"].items():
        if k.startswith("_"):
            continue
        print(f"  {v['label']:48s} loss {v['worst_loss_db']:.3f} dB, return loss {v['worst_return_loss_db']:.1f} dB, DC return: {v['dc_return']}")


def main(argv=None) -> int:
    a = whatif.parser(__doc__, extra=(("tx_rx_isolation_db", "the target set's isolation, dB"), ("margin_db", "margin criterion, dB"), ("vset", "the mixer's VSET, V"),
                                     ("leak_delay_ns", "typical leakage delay, ns"), ("pa_off_gain_db", "PA through gain when disabled, dB"),
                                     ("esd_kv", "headline ESD stress, kV"), ("shunt_l_nh", "headline shunt inductor, nH"), ("esd_c_pf", "headline diode capacitance, pF"))
                      ).parse_args(argv)
    return whatif.run(a, name="overload", here=HERE, build=build, check=check, headlines=headlines, files=build_files, show=show)


if __name__ == "__main__":
    sys.exit(main())
