"""ana-05 audit (survey): an independent time-domain check of the effect chain (behavioural model, numpy).

    ./run --native python3 analysis/35_supply_noise/fmcw_td.py [--check]     writes sim/fmcw_td.json

What it checks. The survey (survey.py) and effects.py turn a ripple on the transmitter into a spur at the antenna port with closed
forms: for frequency modulation of the VCO (supply pushing, tune line) each sideband of the leakage beat is
20 log10(J1(b) / J0(b)) with b = 2 beta |sin(pi fm tau)| (range correlation), and for amplitude modulation in the receive chain
(gain blocks, LNAs) or the PA it is 20 log10(m / 2). The referral to the antenna port is the leakage level plus that sideband.
This file builds the signals instead: an FMCW transmitter of the as-built slope with a sinusoidal frequency deviation (or a gain
modulated at fm), the leakage delayed by tau, an ideal mixer against the undelayed LO, the IF sampled, and a reference target
injected at the antenna port at a known power and at the beat frequency where the spur lands, so that whatever the IF chain does
at that frequency it does to both. The spur in dBm is the reference target's power plus the spur-to-target ratio of the FFT.
Nothing of effects.py or survey.py is called; the cases (tone, deviation, delay, modulation depth) are the survey's worst rows,
passed in as numbers by survey.py and stored here with the result.

Model (behavioural, labelled so): complex baseband of the beat (the carrier and the chirp cancel in the mixer except for the
delay terms), sample rate FS, record N samples with a Hann window; the beat of the leakage f_b = slope x tau. Validity: a single
tone, small and large index alike (the Bessel functions are not assumed, the FFT measures the sideband).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / "sim" / "fmcw_td.json"
FS = 64e6                 # Hz, sample rate of the simulated IF (above every tone of the buck band and its fifth harmonic)
N = 1 << 18               # samples (4.1 ms at FS): bins of 244 Hz


def _db(x):
    return 20 * math.log10(max(abs(x), 1e-300))


def beat_signal(t, tau, fb, beta=0.0, fm=0.0, m=0.0, fm_am=0.0, amp=1.0):
    """The leakage beat at the mixer output: the transmitter's phase phi(t) = 2 pi slope t^2 / 2 + beta sin(2 pi fm t) mixed with its
    copy delayed by tau gives exp(j (2 pi fb t + beta sin(2 pi fm t) - beta sin(2 pi fm (t - tau)))) (the quadratic term's constant
    dropped); an amplitude modulation 1 + m cos(2 pi fm_am t) in the receive path multiplies it."""
    ph = 2 * np.pi * fb * t + beta * (np.sin(2 * np.pi * fm * t) - np.sin(2 * np.pi * fm * (t - tau)))
    return amp * (1 + m * np.cos(2 * np.pi * fm_am * t)) * np.exp(1j * ph)


def measure(case: dict) -> dict:
    """One case: {kind: fm | am, f_hz, beta or m, tau_s, leak_dbm, slope_hz_per_s}. Returns the spur at the antenna port (dBm) measured
    against an injected reference target, and the closed form for comparison (written here from the physics, not imported)."""
    t = np.arange(N) / FS
    fb = case["slope_hz_per_s"] * case["tau_s"]
    fm = case["f_hz"]
    # snap the tones to bins so the window's leakage does not bias the comparison
    df = FS / N
    fb = round(fb / df) * df
    fm = round(fm / df) * df
    if case["kind"] == "fm":
        sig = beat_signal(t, case["tau_s"], fb, beta=case["beta"], fm=fm)
        closed = 20 * math.log10(abs(_j1(2 * case["beta"] * abs(math.sin(math.pi * fm * case["tau_s"]))) /
                                     _j0(2 * case["beta"] * abs(math.sin(math.pi * fm * case["tau_s"])))))
    else:
        sig = beat_signal(t, case["tau_s"], fb, m=case["m"], fm_am=fm)
        closed = 20 * math.log10(case["m"] / 2)
    f_spur = fb + fm
    # the reference target: a tone of known power at the antenna port, at the spur's beat frequency, 60 dB under the leakage
    ref_rel_db = -60.0
    sig = sig + 10 ** (ref_rel_db / 20) * np.exp(1j * 2 * np.pi * (f_spur + 4 * df) * t)     # four bins beside the spur
    w = np.hanning(N)
    spec = np.fft.fft(sig * w) / np.sum(w)
    f = np.fft.fftfreq(N, 1 / FS)

    def amp_at(fx):
        k = int(round(fx / df)) % N
        return float(np.max(np.abs(spec[[k - 1, k, (k + 1) % N]])))
    a_carrier, a_spur, a_ref = amp_at(fb), amp_at(f_spur), amp_at(f_spur + 4 * df)
    spur_rel_db = _db(a_spur / a_carrier)
    spur_vs_ref_db = _db(a_spur / a_ref)
    p_ref_dbm = case["leak_dbm"] + ref_rel_db
    return dict(case, f_beat_hz=fb, f_tone_snapped_hz=fm, spur_dbc_td=spur_rel_db, spur_dbc_closed=closed,
                spur_antenna_dbm_td=p_ref_dbm + spur_vs_ref_db, spur_antenna_dbm_closed=case["leak_dbm"] + closed,
                difference_db=spur_rel_db - closed, f_axis_hz=[float(f[1]), float(f[-1])])


def _j0(x):
    return sum((-1) ** k * (x / 2) ** (2 * k) / math.factorial(k) ** 2 for k in range(30))


def _j1(x):
    return sum((-1) ** k * (x / 2) ** (2 * k + 1) / (math.factorial(k) * math.factorial(k + 1)) for k in range(30))


def run(cases: dict) -> dict:
    return {"source": "analysis/35_supply_noise/fmcw_td.py (behavioural time-domain FMCW beat, numpy)", "fs_hz": FS, "n": N,
            "cases": {k: measure(c) for k, c in cases.items()}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    d = json.loads(OUT.read_text())
    new = run({k: {kk: c[kk] for kk in ("kind", "f_hz", "beta", "m", "tau_s", "leak_dbm", "slope_hz_per_s") if kk in c}
               for k, c in d["cases"].items()})
    if a.check:
        bad = [k for k in d["cases"] if abs(d["cases"][k]["spur_antenna_dbm_td"] - new["cases"][k]["spur_antenna_dbm_td"]) > 1e-6]
        print("stale: " + ", ".join(bad) if bad else "fmcw_td: the committed results match")
        return 1 if bad else 0
    for k, c in new["cases"].items():
        print("%-14s %s at %.3g Hz: time domain %.2f dBc, closed form %.2f dBc (%.2f dB)" %
              (k, c["kind"], c["f_tone_snapped_hz"], c["spur_dbc_td"], c["spur_dbc_closed"], c["difference_db"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
