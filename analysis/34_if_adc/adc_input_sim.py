"""ana-04 step 1: the LTspice stage of the IF chain (moved from analysis/11_board_1rx/adc_input_sim.py and analysis/16_adc_2rx/adc_input.py,
rebuilt on the 2-RX netlist and the kit's cached runner; the circuit comes from if_model.elements).

Two stages (the sim image has no yaml and no kicad-cli; the native side has no LTspice):

    ./run --native python3 analysis/34_if_adc/if_cases.py
        reads the netlist and the targets, finds the gain corners (if_model.envelope), writes the netlists of every case to
        build/cases.json and the committed circuit sim/if_chain.net and sim/if_chain.asc (the typical-corner AC bench)
    ./run --sim-batch python3 -u analysis/34_if_adc/adc_input_sim.py [--cold] [--jobs N]
        this file: runs every netlist of build/cases.json in LTspice, post-processes (gain, noise, settling, swing) and writes
        sim/if_sim.json. Every distinct netlist runs once and is cached by its hash in build/cache/sim/ (--cold empties it);
        at most 4 jobs at a time.
    ./run --native python3 analysis/34_if_adc/if_chain.py [--check] [--show]
        reads sim/if_sim.json, adds the analytic model and the datasheet figures, writes sim/if_chain.json

Runs (channel A, the channels have the same values, a test checks it; channel B runs once at the typical corner):
  ac     typical, and every corner that is lowest or highest gain at a probe frequency (the 2**11 tolerance and temperature sign
         combinations of the analytic model are searched first, if_model.envelope; the combinations that win are simulated)
  noise  typical and the highest-gain corner (output noise at the ADC pins, the pins loaded with the ADC's input network)
  op     the DC operating point at the bias-output corners (VCM 1.475 / 1.5 / 1.525 V), the ADC pin common mode
  tran   -1 dBFS at 1 MHz: the static load (reference), the switched load holding the previous sample ("keep") and from 0 V ("reset"),
         and "reset" with the switch resistance at its swept values; full scale and 3x full scale in the passband, at the supply
         limits, for the output swing and the clip level.
Assumed (in no sheet): the switch on-resistance and what the sampling capacitor holds at the start of a track phase (adc_numbers).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import adc_numbers as AN  # noqa: E402

SIM = HERE / "sim"
CACHE = HERE / "build" / "cache" / "sim"
VERSION = "ifadc-1"
WORK = Path(os.environ.get("IFADC_SIM_WORK", "/tmp/ifadc_sim"))
PREFIX_BAKED = Path(os.environ.get("LTSPICE_PREFIX", "/opt/wineprefix"))
LT_DIR = PREFIX_BAKED / "drive_c/Program Files/ADI/LTspice"
FS = AN.LTC2292_FS_MAX_HZ[0]
TCLK = 1 / FS
SPAN = AN.v(AN.LTC2292, "span_vpp")
LSB = AN.lsb_v(SPAN)
AC_LINE = ".ac dec 100 1k 100Meg"
TRAN_STEP = "0.05n"


# ---- LTspice through spicelib; an AC raw is split into real traces so the kit's cache can hold it ----------------------------
class _Trace:
    def __init__(self, a):
        self.a = np.asarray(a)

    def get_wave(self, i=0):
        return self.a


class _SplitRaw:
    """An AC or noise raw as real traces: `freq`, and `X.re`, `X.im` for every complex trace X."""

    def __init__(self, raw):
        names = raw.get_trace_names()
        self.t = {"freq": np.abs(np.real(np.asarray(raw.get_trace(names[0]).get_wave(0))))}
        for n in names[1:]:
            w = np.asarray(raw.get_trace(n).get_wave(0))
            self.t[n.lower() + ".re"] = np.real(w)
            self.t[n.lower() + ".im"] = np.imag(w)

    def get_trace_names(self):
        return list(self.t)

    def get_trace(self, name):
        return _Trace(self.t[name])


class Backend:
    work = WORK

    def setup(self):
        pre = WORK / "wineprefix"
        pre.mkdir(parents=True, exist_ok=True)
        for p in list(PREFIX_BAKED.iterdir()):
            link = pre / p.name
            if not link.exists() and not link.is_symlink():
                link.symlink_to(p)
        os.environ.update(WINEPREFIX=str(pre), WINEDEBUG="-all", USER="root",
                          LTSPICEFOLDER=str(LT_DIR), LTSPICEEXECUTABLE="LTspice.exe")

    def run(self, text, label, timeout=300.0):
        from spicelib import RawRead, SimRunner
        from spicelib.simulators.ltspice_simulator import LTspice
        d = WORK / label
        d.mkdir(parents=True, exist_ok=True)
        (WORK / "src").mkdir(exist_ok=True)
        net = WORK / "src" / (label + ".net")
        net.write_text(text)
        runner = SimRunner(output_folder=str(d), simulator=LTspice)
        rawf, logf = runner.run_now(str(net), run_filename=label + ".net", timeout=timeout)
        main = d / (label + ".raw")
        log = Path(logf).read_text(errors="replace") if logf and Path(logf).exists() else ""
        if not main.exists():
            raise RuntimeError("no raw file for %s; log: %s" % (label, log[-1500:]))
        raw = RawRead(str(main))
        if ".ac" in text.lower() or ".noise" in text.lower():
            return _SplitRaw(raw), log
        return raw, log

    def time_axis(self, raw):
        names = raw.get_trace_names()
        return np.abs(np.real(np.asarray(raw.get_trace(names[0]).get_wave(0))))


def make_runner():
    import analysis_kit
    return analysis_kit.SimRunner(CACHE, VERSION, Backend())


def trace(r, name):
    """A stored trace by name, whatever case the raw file gave it."""
    low = {k.lower(): k for k in r}
    return np.asarray(r[low[name.lower()]], float)


def cplx(r, name):
    n = name.lower()
    return r[n + ".re"].astype(float) + 1j * r[n + ".im"].astype(float)


# ---- post-processing (numpy only) --------------------------------------------------------------------------------------------
def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-300))


def settling(w, ref, hold, ron, freq, window=False):
    """Sampled-value error and pin kickback with the switched load against the static load (analysis 11's method).

    The error is split into a linear part (a gain and delay, fitted as a*v + b*dv/dt + c) and the rest; the rest at the end of each
    track phase is the settling within half a clock."""
    t, tr = w["t"], ref["t"]
    t0 = 4e-6
    k = np.arange(math.ceil(t0 / TCLK), math.floor(t[-1] / TCLK))
    ts = k * TCLK + TCLK / 2 - 0.15e-9
    held = np.interp(ts, t, w["sp"] - w["sn"])
    qref = np.interp(ts, tr, ref["sp"] - ref["sn"])          # the static run tracks through Ron: its sampling capacitor is the ideal sample
    err = (held - qref) / LSB
    A = np.column_stack([qref, np.gradient(qref, ts), np.ones_like(ts)])
    coef, *_ = np.linalg.lstsq(A, held - qref, rcond=None)
    resid = (held - qref - A @ coef) / LSB
    m = t >= t0
    d = w["pinp"] - w["pinn"]
    cm = (w["pinp"] + w["pinn"]) / 2
    pd = d[m] - np.interp(t[m], tr, ref["pinp"] - ref["pinn"])
    pc = cm[m] - np.interp(t[m], tr, (ref["pinp"] + ref["pinn"]) / 2)
    res_d, res_c = np.interp(ts, t[m], pd), np.interp(ts, t[m], pc)
    out = {"hold": hold, "ron_ohm": ron, "f_hz": freq, "err_lsb_max": float(np.max(np.abs(err))),
           "lin_gain_err_db": float(20 * math.log10(abs(1 + coef[0]))), "lin_delay_ps": float(-coef[1] * 1e12),
           "nonlin_resid_lsb_max": float(np.max(np.abs(resid))), "kick_diff_mv_max": float(np.max(np.abs(pd)) * 1e3),
           "kick_cm_mv_max": float(np.max(np.abs(pc)) * 1e3), "resid_diff_lsb_max": float(np.max(np.abs(res_d)) / LSB),
           "resid_cm_mv_max": float(np.max(np.abs(res_c)) * 1e3), "cm_mean_v": float(np.mean(cm[m])),
           "pin_min_v": float(min(w["pinp"][m].min(), w["pinn"][m].min())),
           "pin_max_v": float(max(w["pinp"][m].max(), w["pinn"][m].max()))}
    if window:
        w0 = ts[len(ts) // 2] - TCLK * 1.5
        mw = (t >= w0) & (t <= w0 + 3 * TCLK)
        out["window"] = {"t_ns": ((t[mw] - w0) * 1e9).round(4).tolist(), "pin_diff_v": d[mw].round(6).tolist(),
                         "pin_cm_v": cm[mw].round(6).tolist(),
                         "ref_diff_v": np.interp(t[mw], tr, ref["pinp"] - ref["pinn"]).round(6).tolist(),
                         "track_edges_ns": [float((x - w0) * 1e9) for x in ts if w0 <= x <= w0 + 3 * TCLK]}
    return out


def swing(w):
    m = w["t"] >= 30e-6
    d = (w["pinp"] - w["pinn"])[m]
    outs = np.concatenate([w["qp"][m], w["qn"][m]])
    pins = np.concatenate([w["pinp"][m], w["pinn"][m]])
    return {"diff_peak_v": float(np.max(np.abs(d))), "out_min_v": float(outs.min()), "out_max_v": float(outs.max()),
            "pin_min_v": float(pins.min()), "pin_max_v": float(pins.max())}



def run_cases(cases, jobs=3, cold=False):
    if cold and CACHE.exists():
        shutil.rmtree(CACHE)
    R = make_runner()
    J = cases["jobs"]
    meta = cases["meta"]
    keys = list(J)
    ac_keys = [k for k in keys if k.startswith(("ac_", "noise_"))]
    R.run(J[ac_keys[0]], None)          # the first run alone: several LTspice starts at once on a cold Wine prefix race to start the server
    out_ac = R.pmap(lambda k: R.run(J[k], None), ac_keys, jobs=jobs, label="ac/noise", est_s=8)
    raw = dict(zip(ac_keys, out_ac))
    res = {"version": VERSION, "meta": meta, "corners": {}, "noise": {}, "op": {}}
    for k in ac_keys:
        r = raw[k]
        if k.startswith("ac_"):
            h = cplx(r, "V(pinp)") - cplx(r, "V(pinn)")
            res["corners"][k[3:]] = {**cases["corners"].get(k[3:], {}), "f": r["t"].round(3).tolist(),
                                     "gain_db": db(h).round(5).tolist(), "phase_deg": np.degrees(np.angle(h)).round(3).tolist()}
        else:
            on = np.abs(cplx(r, "V(onoise)"))
            res["noise"][k[6:]] = {"f": r["t"].round(3).tolist(), "onoise_nv": (on * 1e9).round(5).tolist()}
    op_keys = [k for k in keys if k.startswith("op_")]
    for k, r in zip(op_keys, R.pmap(lambda k: R.run(J[k], None), op_keys, jobs=jobs, label="op", est_s=3)):
        g = lambda n: float(trace(r, n)[0])  # noqa: E731
        res["op"][k[3:]] = {"vcm": g("V(vcm)"), "pinp": g("V(pinp)"), "pinn": g("V(pinn)"), "outp": g("V(qp)"), "outn": g("V(qn)"),
                            "pin_cm": (g("V(pinp)") + g("V(pinn)")) / 2, "pin_diff_mv": (g("V(pinp)") - g("V(pinn)")) * 1e3}
    tr_keys = [k for k in keys if k.startswith("tran_")]
    outs = R.pmap(lambda k: R.run(J[k], None, timeout=900), tr_keys, jobs=jobs, label="tran", est_s=60)
    W = {}
    for k, r in zip(tr_keys, outs):
        sp, sn = ("hp", "hn") if any(k.lower() == "v(hp)" for k in r) else ("bp", "bn")        # the sampling capacitor's nodes (static run: through Ron)
        W[k[5:]] = {"t": np.asarray(r["t"], float), "pinp": trace(r, "v(pinp)"), "pinn": trace(r, "v(pinn)"),
                    "qp": trace(r, "v(qp)"), "qn": trace(r, "v(qn)"), "sp": trace(r, "v(%s)" % sp), "sn": trace(r, "v(%s)" % sn)}
    res["tran"] = {"settling": [], "swing": {}}
    for k, (hold, ron) in meta["settle_cases"].items():
        res["tran"]["settling"].append({"case": k, **settling(W[k], W["ref"], hold, ron, meta["f_tone_hz"], window=(k == "reset"))})
    for k in meta["swing_cases"]:
        res["tran"]["swing"][k] = swing(W[k])
    res["ltspice_runs"] = R.stats["runs"]
    res["cache_hits"] = R.stats["hits"]
    (SIM / "if_sim.json").write_text(json.dumps(res))
    print("wrote sim/if_sim.json; %s" % R.summary())
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cold", action="store_true", help="empty the run cache first")
    ap.add_argument("--jobs", type=int, default=3, help="parallel LTspice jobs, at most 4")
    a = ap.parse_args(argv)
    cases = json.loads((HERE / "build" / "cases.json").read_text())
    return run_cases(cases, a.jobs, a.cold)


if __name__ == "__main__":
    sys.exit(main())
