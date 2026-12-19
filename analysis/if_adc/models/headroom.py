"""IFA-04: the TX leakage over several ramps of the as-built chirp, the step at each ramp start, headroom to full scale and overdrive at the ADC pins.

The leakage reaches the mixer's IF output as a beat tone (`rf_chain.yaml` `tx_rx_leakage`: 8.0 kHz for the assumed 0.3 m path, 80 kHz for 3 m; level
`mixer_if_source.leakage_level_dbm`, a placeholder that scales one dB per dB of TX-RX isolation). The power amplifier is off in the 10 us gap between ramps
(the directive's case), so the source is the tone gated by the ramp: `v(t) = A cos(phi0 + 2 pi f_b t')` for `t'` in `[0, 100 us]` after the ramp start, zero in the gap.
The tone's phase at the ramp start, `phi0 = 2 pi f_start tau`, depends on the path to a fraction of a wavelength (nothing on file): it is swept.

The mixer is a Norton source of output resistance `R_out` (differential, 240 ohm at 200 MHz, swept 120 ohm to open as in IFA-01) behind the board's pull-ups; the
amplitude `A` is set so the source puts `leakage_level_dbm` into the sheet's 200 ohm differential load (the basis of the level). The circuit is the netlist's own
IF network and U45 (`models/if_network.py`), simulated in LTspice with the LT6231 subcircuit (`sim/leakage_step.py`, the deck is `sim/leakage_step.cir`).

Time domain, starting from the DC operating point (the gate is 0 at t = 0, so the SPICE `.op` is the quiescent state: coupling capacitors charged to
5VF - VCM, no `uic`), `N_RAMPS` ramps are run and the result is read from the last. Settling is shown, not assumed: for each ramp the largest difference of the
differential pin voltage from the ramp before it must stay under half a converter LSB for the last `SETTLE_RAMPS` ramps, and the run must be at least
`SETTLE_TAUS` coupling time constants past the first ramp (`settled`). The runner stores, per job, the per-ramp extremes and differences and the last ramp's waveform.

Limits: the converter's +-1 V differential range with SENSE strapped to 3V0 (ltc2292 p3), and the analog pin voltage of VDD + 0.3 V on 3V0 (ltc2292 p2, absolute
maximum; the pin's ESD diodes would carry the excess, no model on file). The ADC and its sampling switch are not simulated (the pins see the 100 pF and 49.9 ohm only).
"""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
from typing import Any

from analysis.if_adc import inputs as IN
from analysis.if_adc.models import if_network as N
from analysis._shared.parts import ltc2292 as ADC
from analysis._shared.parts import lt6232 as OPA

HERE = pathlib.Path(__file__).resolve().parent
SPICE_DIR = HERE.parent / "sim" / "leakage"
Z_LOAD = N.Z_REF
LSB_V = 2 * ADC.VIN_MAX_V / 2 ** ADC.RESOLUTION_BITS     # 0.488 mV
SETTLE_TOL_V = 0.5 * LSB_V                               # half an LSB
SETTLE_RAMPS = 3                                         # consecutive ramps under the tolerance
SETTLE_TAUS = 5.0                                        # run length past the first ramp, in the slowest coupling time constants
N_RAMPS = 100
N_RAMPS_LONG = 400                                       # the two runs that never meet the half-LSB criterion in N_RAMPS are repeated this long
EDGE_S = 10e-9                                           # PA turn-on and turn-off edge: not on file, fast edges are the conservative choice
DT_MAX_S = 5e-9
ISO_TYP_DB = 40.0                                        # the hand-over's isolation (a placeholder); the level scales one dB per dB from it
ISO_SWEEP_DB = (20.0, 30.0, 40.0, 41.0, 42.5, 45.0, 50.0, 52.5, 55.0, 60.0, 70.0)
PHASES_DEG = (0.0, 90.0, 180.0, 270.0)
REF_ISO_DB = 60.0
R_OUT_OPEN = "open"
# rails: (3V3A at U45, ADC VDD on 3V0, VCM) typical, and the case that gives the least room (highest swing, lowest pin limit, highest common mode)
_V45, _VDD = IN.rail_v("U45", "3V3A"), IN.rail_v("U8", "ADC_3V0")       # power.yaml rail_voltage_at_pin
RAILS = {"typ": {"v3v3a": _V45["typ"], "vdd": _VDD["typ"], "vcm": ADC.VCM_OUT_TYP_V}, "worst": {"v3v3a": _V45["max"], "vdd": _VDD["min"], "vcm": ADC.VCM_OUT_MAX_V}}


def v200_peak(dbm: float) -> float:
    """Peak differential volts a tone of `dbm` average power puts into the 200 ohm sheet load: sqrt(2 P R)."""
    return math.sqrt(2.0 * 10 ** (dbm / 10.0) * 1e-3 * Z_LOAD)


def leakage_inputs() -> dict[str, Any]:
    lk, src = IN.leakage(), IN.mixer_if_source()
    ch = IN.chirp()["main"]
    return {"beat_hz": {"typ": float(lk["beat_hz"]["typ"]), "worst": float(lk["beat_hz"]["worst"])},
            "level_dbm": {"typ": float(src["leakage_level_dbm"]["typ"]), "high": float(src["leakage_level_dbm"]["high"])},
            "isolation_db": float(lk["isolation_db"]), "level_p1db_dbm": float(src["level_at_input_p1db_dbm"]),
            "isolation_required_db": {k: float(v) for k, v in lk["isolation_required_db"].items()},
            "ramp_s": ch["ramp_s"], "delay_s": ch["delay_s"], "period_s": ch["ramp_s"] + ch["delay_s"], "slope_hz_per_s": ch["slope_hz_per_s"],
            "placeholder": bool(lk["placeholder"]) or bool(src["placeholder"])}


def job_specs() -> list[dict[str, Any]]:
    """The runs: a name, the channel, the leakage case (`typ` level and 8 kHz beat, `high` level and 80 kHz beat), isolation, phase, R_out and rails."""
    base = {"channel": "RX1", "level": "typ", "beat": "typ", "iso_db": ISO_TYP_DB, "phi_deg": 0.0, "rout": N.R_OUT_SHEET, "rails": "typ"}
    specs = []

    def add(name, **kw):
        specs.append({**base, **kw, "name": name})
    for iso in ISO_SWEEP_DB:
        add(f"iso{iso:g}", iso_db=iso)
    for phi in PHASES_DEG[1:]:
        add(f"phi{phi:g}", phi_deg=phi)
    add("high_8k", level="high")
    add("high_80k", level="high", beat="worst")
    add("high_80k_phi90", level="high", beat="worst", phi_deg=90.0)
    add("high_80k_long", level="high", beat="worst", n_ramps=N_RAMPS_LONG)
    add("high_80k_phi90_long", level="high", beat="worst", phi_deg=90.0, n_ramps=N_RAMPS_LONG)
    add("typ_80k", beat="worst")
    add("rails_worst", rails="worst")
    add("high_rails_worst", level="high", rails="worst")
    add("rout120", rout=N.R_OUT_STATES[0])
    add("rout_open", rout=R_OUT_OPEN)
    add("high_rout_open", level="high", rout=R_OUT_OPEN)
    add("rx2", channel="RX2")
    add("high_rx2", channel="RX2", level="high")
    # unclipped references: the same cases at 60 dB isolation (the typical level 19.8 dB lower), where U45 stays linear; the clipped runs above are scaled from these
    for beat in ("typ", "worst"):
        tag = "8k" if beat == "typ" else "80k"
        for phi in PHASES_DEG:
            if beat == "typ" and phi == 0.0:
                continue                                           # iso60
            add(f"ref_{tag}_phi{phi:g}", iso_db=REF_ISO_DB, beat=beat, phi_deg=phi)
        add(f"ref_{tag}_rout120", iso_db=REF_ISO_DB, beat=beat, rout=N.R_OUT_STATES[0])
        add(f"ref_{tag}_rout_open", iso_db=REF_ISO_DB, beat=beat, rout=R_OUT_OPEN)
    add("ref_8k_rx2", iso_db=REF_ISO_DB, channel="RX2")
    return specs


def level_dbm(spec: dict[str, Any], li: dict[str, Any] | None = None) -> float:
    li = li or leakage_inputs()
    return li["level_dbm"][spec["level"]] + (li["isolation_db"] - spec["iso_db"])


def beat_hz(spec: dict[str, Any], li: dict[str, Any] | None = None) -> float:
    li = li or leakage_inputs()
    return li["beat_hz"][spec["beat"]]


def source_params(spec: dict[str, Any], li: dict[str, Any] | None = None) -> dict[str, Any]:
    """The Norton source: open-circuit differential amplitude (peak, V) and the short-circuit differential current (peak, A) for a tone of `level_dbm` in 200 ohm."""
    p = level_dbm(spec, li)
    v200 = v200_peak(p)
    i_n = v200 / Z_LOAD
    if spec["rout"] == R_OUT_OPEN:
        return {"level_dbm": p, "v200_peak_v": v200, "voc_peak_v": None, "i_peak_a": i_n}
    return {"level_dbm": p, "v200_peak_v": v200, "voc_peak_v": v200 * (spec["rout"] + Z_LOAD) / Z_LOAD, "i_peak_a": i_n}


# ---------------------------------------------------------------------------------------------------------------------- the deck
def _nodes(circ):
    names: dict[str, str] = {"0": "0"}

    def node(n):
        if n not in names:
            names[n] = "n" + "".join(ch if ch.isalnum() else "_" for ch in n.replace("+", "p").replace("-", "m").replace("/", "_"))
        return names[n]
    return node


def deck(spec: dict[str, Any], li: dict[str, Any] | None = None) -> tuple[str, dict[str, Any]]:
    """The LTspice netlist of one run and the node names it saves: board parts by reference, U45 as LT6231 subcircuits, the leakage as a gated tone."""
    li = li or leakage_inputs()
    circ = N.build(spec["channel"])
    P = N.typical_params()
    if spec["rout"] != R_OUT_OPEN:
        P = {**P, "rout": spec["rout"]}
    sp = source_params(spec, li)
    rails = RAILS[spec["rails"]]
    node = _nodes(circ)
    cn = N._canon(circ, spice=True)
    tp, tr = li["period_s"], li["ramp_s"]
    fb = beat_hz(spec, li)
    L = [f"* if_adc IFA-04: {spec['name']} ({spec['channel']}); leakage level {sp['level_dbm']:.3f} dBm in 200 ohm, beat {fb:.1f} Hz, phase {spec['phi_deg']:g} deg, PA off in the gap",
         "* nets are the KiCad nets (analysis/_shared/netlist.py); 0 ohm jumpers are merged nodes; U45 is the LT6232 quad, LTspice's LTC2.lib holds the LT6231 of the same die",
         f"* rails: 3V3A {rails['v3v3a']} V, ADC VCM {rails['vcm']} V, 5VF 5.0 V; the gate is 0 at t = 0 so the .op is the quiescent point (no uic)"]
    mp, mm = (cn(n) for n in circ["mixer"])
    for el in N.elements(circ, P, spice=True):
        if el["kind"] == "V" or el["name"] in ("ROP", "ROM"):
            continue                                                                    # the mixer source is written below
        L.append(f"{el['name']} {node(el['n1'])} {node(el['n2'])} {N._eng(el['value'])}")
    L += ["* leakage: tone gated by the ramp (PA on for the ramp, off for the gap), the phase restarts at every ramp",
          f"Vgate gate 0 PULSE(0 1 0 {EDGE_S:g} {EDGE_S:g} {tr - EDGE_S:g} {tp:g})",
          f"Btone tone 0 V=cos({math.radians(spec['phi_deg']):.9g}+2*pi*{fb:.9g}*(time-{tp:g}*floor(time/{tp:g})))"]
    if spec["rout"] == R_OUT_OPEN:
        L += [f"* mixer output resistance open: the Norton current of {sp['i_peak_a']:.6g} A peak into the legs (+ and - half each)",
              f"BIP 0 {node(mp)} I=0.5*{sp['i_peak_a']:.9g}*V(tone)*V(gate)", f"BIM 0 {node(mm)} I=-0.5*{sp['i_peak_a']:.9g}*V(tone)*V(gate)"]
    else:
        half = P["rout"] / 2.0
        L += [f"* mixer: open-circuit differential {sp['voc_peak_v']:.6g} V peak behind {P['rout']:g} ohm (two legs of {half:g} ohm)",
              f"BSP nsp 0 V=0.5*{sp['voc_peak_v']:.9g}*V(tone)*V(gate)", f"BSM nsm 0 V=-0.5*{sp['voc_peak_v']:.9g}*V(tone)*V(gate)",
              f"ROP nsp {node(mp)} {half:g}", f"ROM nsm {node(mm)} {half:g}"]
    for a in circ["amps"]:
        L.append(f"X{a['name']} {node(cn(a['inp']))} {node(cn(a['inm']))} {node(cn(a['out']))} {node(cn('/3V3A'))} 0 LT6231")
    vcm_net = "/ADC_VCMA" if spec["channel"] == "RX1" else "/ADC_VCMB"
    body = "\n".join(L)
    for net, nm, v in (("/3V3A", "VCC", rails["v3v3a"]), ("/mixer/5VF", "V5VF", 5.0), (vcm_net, "VVCM", rails["vcm"])):
        if node(cn(net)) in body.split():
            L.append(f"{nm} {node(cn(net))} 0 {v}")
    saves = {"pin_p": node(cn(circ["adc"][0])), "pin_m": node(cn(circ["adc"][1])),
             "out_p": node(cn(next(a["out"] for a in circ["amps"] if a["leg"] == "+"))), "out_m": node(cn(next(a["out"] for a in circ["amps"] if a["leg"] == "-"))),
             "src_p": node(mp), "src_m": node(mm)}
    n_run = spec.get("n_ramps", N_RAMPS) * tp
    L += [".lib LTC2.lib", f".tran 0 {n_run:.9g} 0 {DT_MAX_S:g}", ".options plotwinsize=0 numdgt=7 reltol=1e-5 vntol=1e-9 abstol=1e-12",
          ".save " + " ".join(f"V({n})" for n in saves.values()) + " V(gate)", ".end", ""]
    return "\n".join(L), saves


def job_key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def jobs() -> list[dict[str, Any]]:
    """Every run with its deck, key and saved nodes (the title line is not part of the key, so two names with one circuit share a run)."""
    li = leakage_inputs()
    out: list[dict[str, Any]] = []
    for spec in job_specs():
        txt, saves = deck(spec, li)
        k = job_key(txt.split("\n", 1)[1] + json.dumps(RAILS[spec["rails"]], sort_keys=True))
        for j in out:
            if j["key"] == k:
                j["names"].append(spec["name"])
                break
        else:
            out.append({"key": k, "names": [spec["name"]], "spec": spec, "deck": txt, "saves": saves,
                        "run": {"n_ramps": spec.get("n_ramps", N_RAMPS), "period_s": li["period_s"], "ramp_s": li["ramp_s"], "tol_v": SETTLE_TOL_V, "settle_ramps": SETTLE_RAMPS, "dt_s": 20e-9}})
    return out


def coupling_tau_s() -> float:
    """The slowest coupling time constant: the 10 nF coupling capacitor behind the 1 k input resistor and the source (pull-ups 2 x 49.9 ohm, R_out 240 ohm)."""
    P = N.typical_params()
    circ = N.build("RX1")
    els = {e["name"]: e for e in circ["elements"]}
    c = els["C37"]["value"]
    r_in = els["R31"]["value"]
    r_src = (P["rout"] / 2.0) * els["R51"]["value"] / (P["rout"] / 2.0 + els["R51"]["value"])
    return (r_in + r_src) * c


# ------------------------------------------------------------------------------------------------------------------- the results
def cached(key: str) -> dict[str, Any] | None:
    p = SPICE_DIR / f"{key}.json"
    return json.loads(p.read_text()) if p.is_file() else None


def settled(res: dict[str, Any]) -> dict[str, Any]:
    """Settling of one stored run: the first ramp from which the ramp-to-ramp difference of the pin voltage stays under the tolerance for `settle_ramps`
    ramps to the end, and whether the run is long enough (at least SETTLE_TAUS coupling time constants past it, and `settle_ramps` ramps to read)."""
    run = res["run"]
    d = res["ramp_diff_pin_v"]                                    # d[k] = max |v_k - v_{k-1}| over the ramp, k >= 1 (d[0] is None)
    n = run["n_ramps"]
    first = None
    for k in range(1, n):
        if all(x is not None and x < run["tol_v"] for x in d[k:]) and n - k >= run["settle_ramps"]:
            first = k
            break
    tau = coupling_tau_s()
    ok = first is not None and (n - 1 - first) * run["period_s"] >= SETTLE_TAUS * tau
    peaks = [max(abs(q["diff_max"]), abs(q["diff_min"])) for q in res["ramps"]]
    peak_ok = (max(peaks[-10:]) - min(peaks[-10:])) < run["tol_v"]            # the quantity read (the peak) is constant over the last ten ramps
    return {"peak_settled": bool(peak_ok), "first_settled_ramp": first, "settled": bool(ok), "tau_s": tau, "run_after_settle_s": None if first is None else (n - 1 - first) * run["period_s"],
            "last_diff_v": d[-1], "tol_v": run["tol_v"]}


def read_job(j: dict[str, Any]) -> dict[str, Any] | None:
    res = cached(j["key"])
    if res is None:
        return None
    s = settled(res)
    last = res["ramps"][-1]
    li = leakage_inputs()
    rails = RAILS[j["spec"]["rails"]]
    pin_max_se = max(last["pin_p_max"], last["pin_m_max"])
    pin_min_se = min(last["pin_p_min"], last["pin_m_min"])
    peak_diff = max(abs(last["diff_max"]), abs(last["diff_min"]))
    sp = source_params(j["spec"], li)
    return {"key": j["key"], "names": j["names"], "spec": j["spec"], "level_dbm": sp["level_dbm"], "v200_peak_v": sp["v200_peak_v"], "beat_hz": beat_hz(j["spec"], li),
            "settling": s, "peak_diff_v": peak_diff, "diff_max_v": last["diff_max"], "diff_min_v": last["diff_min"],
            "headroom_db": 20 * math.log10(ADC.VIN_MAX_V / peak_diff), "headroom_v": ADC.VIN_MAX_V - peak_diff,
            "pin_max_v": pin_max_se, "pin_min_v": pin_min_se, "pin_limit_v": rails["vdd"] + ADC.AIN_ABS_OVER_V, "pin_low_limit_v": -ADC.AIN_ABS_OVER_V,
            "overdrive_v": pin_max_se - (rails["vdd"] + ADC.AIN_ABS_OVER_V), "step_v": last["step_first_us_v"], "mean_diff_v": last["diff_mean"],
            "out_max_v": max(last["out_p_max"], last["out_m_max"]), "out_min_v": min(last["out_p_min"], last["out_m_min"]),
            "supply_v": rails["v3v3a"], "n_ramps": res["run"]["n_ramps"], "ramp_peaks_v": [max(abs(r["diff_max"]), abs(r["diff_min"])) for r in res["ramps"]],
            "ramp_diff_pin_v": res["ramp_diff_pin_v"]}


def analyse() -> dict[str, Any]:
    """All stored runs read, with what is missing; the survey reads the extremes."""
    li = leakage_inputs()
    rd: dict[str, Any] = {}
    missing: list[str] = []
    for j in jobs():
        r = read_job(j)
        if r is None:
            missing.append("+".join(j["names"]))
            continue
        for nm in j["names"]:
            rd[nm] = r
    return {"inputs": li, "runs": rd, "missing": missing, "tau_s": coupling_tau_s(), "lsb_v": LSB_V, "tol_v": SETTLE_TOL_V, "limits": {
        "full_scale_v": ADC.VIN_MAX_V, "pin_over_v": ADC.AIN_ABS_OVER_V, "vout_headroom_max_mv": OPA.VOH_3V3_15MA_MAX_MV}}


# --------------------------------------------------------------------------------------------------------- the quantities of the rows
FORTY_DB_CLASS = ("iso40", "phi90", "phi180", "phi270", "high_8k", "high_80k", "high_80k_phi90", "typ_80k", "rails_worst", "high_rails_worst", "rout120", "rout_open",
                  "high_rout_open", "rx2", "high_rx2")


def linear_peak_v(ref_peak_v: float, ref_level_dbm: float, level_dbm_: float) -> float:
    """The peak U45 would give without clipping at `level_dbm_`, scaled from an unclipped run at `ref_level_dbm` (20 dB per decade of amplitude)."""
    return ref_peak_v * 10 ** ((level_dbm_ - ref_level_dbm) / 20.0)


def isolation_for_peak(ref_peak_v: float, ref_iso_db: float, target_v: float) -> float:
    """Isolation (dB) at which the unclipped peak equals `target_v`, from a run at `ref_iso_db` of the same case."""
    return ref_iso_db + 20.0 * math.log10(ref_peak_v / target_v)


def summary(a: dict[str, Any]) -> dict[str, Any]:
    """The extremes the rows report, from `analyse()`: the clipped runs at the placeholder isolation, the unclipped references and what they scale to."""
    if a["missing"]:
        raise ValueError(f"leakage runs not stored: {a['missing']}")
    R = a["runs"]
    li = a["inputs"]
    cl = {k: R[k] for k in FORTY_DB_CLASS}
    refs = {k: v for k, v in R.items() if k.startswith("ref_") or k == "iso60"}
    out: dict[str, Any] = {"typ": R["iso40"], "class": cl, "inputs": li, "tau_s": a["tau_s"]}
    worst = lambda key, fn: fn(cl.values(), key=lambda r: r[key])  # noqa: E731
    out["peak_worst"] = worst("peak_diff_v", max)
    out["pin_max_worst"] = worst("pin_max_v", max)
    out["pin_min_worst"] = worst("pin_min_v", min)
    out["step_worst"] = worst("step_v", max)
    out["overdrive_worst"] = worst("overdrive_v", max)
    out["mean_abs_worst_mv"] = max(abs(r["mean_diff_v"]) for r in cl.values()) * 1e3
    # unclipped references: every one must be linear (the amplifier outputs stay 0.3 V inside the rails)
    lin = {}
    for k, r in refs.items():
        rails = RAILS[r["spec"]["rails"]]
        lin[k] = (r["out_max_v"] < rails["v3v3a"] - 0.3 and r["out_min_v"] > 0.3)
    out["refs_linear"] = lin
    iso = {k: R[k] for k in R if k.startswith("iso")}
    out["iso_sweep"] = {float(k[3:]): {"peak_v": v["peak_diff_v"], "pin_max_v": v["pin_max_v"], "step_v": v["step_v"], "level_dbm": v["level_dbm"]} for k, v in iso.items()}
    lim_typ = RAILS["typ"]["vdd"] + ADC.AIN_ABS_OVER_V
    over = sorted(i for i, v in out["iso_sweep"].items() if v["pin_max_v"] > lim_typ)
    ok = sorted(i for i, v in out["iso_sweep"].items() if v["pin_max_v"] <= lim_typ)
    out["overdrive_onset_db"] = (max(over) if over else None, min(i for i in ok if not over or i > max(over)) if ok else None)   # highest isolation that overdrives, lowest above it that does not
    by_beat = {"typ": [r for k, r in refs.items() if r["spec"]["beat"] == "typ"], "worst": [r for k, r in refs.items() if r["spec"]["beat"] == "worst"]}
    out["ref_peak_max"] = {b: max(rs, key=lambda r: r["peak_diff_v"]) for b, rs in by_beat.items()}
    out["ref_peak_min"] = {b: min(rs, key=lambda r: r["peak_diff_v"]) for b, rs in by_beat.items()}
    lvl = {"typ": li["level_dbm"]["typ"], "high": li["level_dbm"]["high"]}
    res = {}
    for case, beat in (("typ", "typ"), ("high", "worst")):
        ref = out["ref_peak_max"][beat]                                                    # the least favourable of the unclipped references (phase, R_out, channel)
        ref_t = R["iso60"] if beat == "typ" else R["ref_80k_phi0"]                         # the typical one: phase 0, R_out 240 ohm, RX1
        d = lvl[case] - li["level_dbm"]["typ"]
        res[case] = {"level_dbm": lvl[case], "beat_hz": li["beat_hz"][beat], "ref_name": ref["names"][0], "ref_peak_v": ref["peak_diff_v"], "ref_level_dbm": ref["level_dbm"],
                     "ref_typ_name": ref_t["names"][0], "ref_typ_peak_v": ref_t["peak_diff_v"],
                     "lin_peak_40db_v": linear_peak_v(ref["peak_diff_v"], ref["level_dbm"], lvl[case]), "lin_peak_typ_ref_v": linear_peak_v(ref_t["peak_diff_v"], ref_t["level_dbm"], lvl[case]),
                     "iso_full_scale_db": isolation_for_peak(ref["peak_diff_v"], REF_ISO_DB, ADC.VIN_MAX_V) + d,
                     "iso_full_scale_typ_db": isolation_for_peak(ref_t["peak_diff_v"], REF_ISO_DB, ADC.VIN_MAX_V) + d}
        res[case]["lin_peak_40db_dbfs"] = 20 * math.log10(res[case]["lin_peak_40db_v"] / ADC.VIN_MAX_V)
        res[case]["lin_peak_typ_ref_dbfs"] = 20 * math.log10(res[case]["lin_peak_typ_ref_v"] / ADC.VIN_MAX_V)
    out["linear"] = res
    out["peak_unsettled"] = sorted("+".join(r["names"]) for r in {id(x): x for x in R.values()}.values() if not r["settling"]["peak_settled"])
    out["unsettled"] = sorted("+".join(r["names"]) for r in {id(x): x for x in R.values()}.values() if not r["settling"]["settled"])
    out["settle_ramps_max"] = max((r["settling"]["first_settled_ramp"] for r in R.values() if r["settling"]["first_settled_ramp"] is not None), default=None)
    out["peak_unsettled"] = [x for x in out["peak_unsettled"] if not x.endswith("_long")]
    out["never_settled"] = sorted("+".join(r["names"]) for r in {id(x): x for x in R.values()}.values() if r["settling"]["first_settled_ramp"] is None)
    out["never_settled"] = [x for x in out["never_settled"] if not x.endswith("_long")]
    lr = {k[:-5]: r for k, r in R.items() if k.endswith("_long")}
    out["long_runs"] = {k: {"n_ramps": r["n_ramps"], "first_settled": r["settling"]["first_settled_ramp"], "peak_settled": r["settling"]["peak_settled"],
                            "diff_min_mv": min(x for x in r["ramp_diff_pin_v"][-100:] if x is not None) * 1e3, "diff_max_mv": max(x for x in r["ramp_diff_pin_v"][-100:] if x is not None) * 1e3,
                            "peak_spread_uv": (max(r["ramp_peaks_v"][-10:]) - min(r["ramp_peaks_v"][-10:])) * 1e6} for k, r in lr.items()}
    out["settle_ramps_linear_max"] = max(r["settling"]["first_settled_ramp"] for k, r in R.items() if k in refs or k in ("iso45", "iso50", "iso52.5", "iso55", "iso60", "iso70"))
    return out


def describe_run(r: dict[str, Any]) -> str:
    s = r["spec"]
    rout = "open" if s["rout"] == R_OUT_OPEN else f"{s['rout']:g} ohm"
    return (f"{s['channel']}, leakage {r['level_dbm']:.1f} dBm (isolation {s['iso_db']:g} dB, {s['level']} level), beat {r['beat_hz'] / 1e3:.1f} kHz, phase {s['phi_deg']:g} deg, "
            f"mixer R_out {rout}, 3V3A {RAILS[s['rails']]['v3v3a']} V and VCM {RAILS[s['rails']]['vcm']} V")
