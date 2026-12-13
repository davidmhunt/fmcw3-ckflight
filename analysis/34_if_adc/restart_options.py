"""ana-04 audit, stage 2: the TX-leakage step at the start of each ramp (finding I9) and the options against it, evaluated in the
linear model and none applied.

    ./run --native python3 analysis/34_if_adc/restart_options.py [--check] [--show]

What it does. The chain's response to the leakage of the as-built chirp (100 us sawtooth ramp, 10 us gap, the PA off in the gap,
docs/firmware-asbuilt.md) is the steady periodic response of the nodal model (if_model.gain, the typical corner, channel A) to
one period of the mixer-output waveform, by its Fourier series on the 40 MHz sample grid (the period is 4400 samples). The
restart residual is that response minus the steady tone response H(f_b) of a continuous beat; the worst over the beat's phase at
the ramp start (24 phases). It is counted two ways: at the converter pins at the output rate (2 MSPS, as large_signal.py counts
it in LTspice), and after the firmware's FIR (fir_hpf_400khz_gain16.coe, a 400 kHz high-pass, decimate by 20), referred back
to the pins by the FIR's passband gain, which is what the host receives when the pins are not clipped. A sample is clean when
the residual is under 1 LSB of the converter.

The amplitudes are large_signal.py's (TX and receive gain of ana-03's survey cascade at the placeholder isolation): the typical
and the worst (TX and receive gain high). The linear model is valid while the pins stay inside full scale; when the linear peak
is above full scale the pins clip (LTspice, large_signal.py: 0 clean samples at the worst case), and the linear count is a
lower bound on what is lost.

The options, each evaluated and none applied (decisions of the user):
  isolation      the TX-to-RX isolation for the step to stay under full scale, and for every sample to be clean
  discard        the firmware discarding the first N output samples of each ramp: N for typical and worst at the placeholder
                 isolation and at the isolation that keeps the step under full scale; the cost in range resolution (the ramp
                 bandwidth used falls with the samples kept) and in SNR (fewer samples integrated)
  pa_on          the PA kept on through the gap: the leakage does not stop; the synthesizer holds its frequency in the gap
                 (beat 0), so the mixer output holds a DC level and the step moves to the frequency return. Two readings of
                 the ADF4158's ramp delay (hold at the start or at the end frequency: not checked against its sheet, as
                 docs/firmware-asbuilt.md says) are both run
  dc_block       a smaller DC-block time constant (C9, C16, C37, C38 divided by k): the transient dies faster and the
                 passband at the lowest beat loses gain

Second method: the restart peak per volt of V200 at each as-built beat is compared with LTspice's (large_signal.json,
lin_gated minus lin_cont) and must agree within 10 %.

Writes sim/restart_options.json.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

import if_model as M  # noqa: E402
import noise as N  # noqa: E402

OUT = HERE / "sim" / "restart_options.json"
FS = 40e6                       # the converter's clock (docs/firmware-asbuilt.md, adc.vhd)
DECIM = 20                      # fir_compiler_0.xci Decimation_Rate
RAMP_S, GAP_S = 100e-6, 10e-6   # FMCW3_record.py lines 20, 21 (as built)
B_AS_BUILT_HZ = 800e6           # the host-default chirp, 5.20 GHz + 800 MHz (docs/firmware-asbuilt.md section 3)
LSB_V = 2.0 / 4096
FS_DBFS_V = 1.0
N_PHASE = 24
K_DC = (1, 2, 4, 10)
C_LIGHT = 299792458.0


def _period_response(H, x):
    """Steady periodic response to one period x (length n) through H on the FFT grid."""
    return np.fft.irfft(np.fft.rfft(x) * H, n=len(x))


def _grid(vals, n):
    f = np.fft.rfftfreq(n, 1 / FS)
    H = np.zeros(len(f), complex)
    H[1:] = M.gain(vals, f[1:], "a")
    return f, H


def residuals(H, vals, fb, amp, gap="off", phases=None):
    """Worst over the restart phase: the restart residual at the pins at 2 MSPS and after the FIR, per sample of the ramp."""
    n = int(round((RAMP_S + GAP_S) * FS))
    ng = int(round(GAP_S * FS))
    t = np.arange(n) / FS
    tr = t[ng:] - t[ng]                                      # time in the ramp (the gap comes first in the period)
    h = N.load_coe()
    gpass = math.sqrt(float(N.fir_power(h, np.array([5e6]))[0]))
    Hfir = np.fft.rfft(np.r_[h, np.zeros(n - len(h))])
    idx_out = np.arange(0, n - ng, DECIM)                    # 2 MSPS samples of the ramp
    hb = M.gain(vals, np.array([fb]), "a")[0]
    gfir_b = (h * np.exp(-2j * np.pi * fb * np.arange(len(h)) / FS)).sum()
    worst_pin = np.zeros(len(idx_out))
    worst_fir = np.zeros(len(idx_out))
    peak = 0.0
    for ph in (np.linspace(0, 2 * np.pi, N_PHASE, endpoint=False) if phases is None else phases):
        x = np.zeros(n)
        x[ng:] = np.cos(2 * np.pi * fb * tr + ph)
        if gap == "hold_start":
            x[:ng] = math.cos(ph)
        elif gap == "hold_end":
            x[:ng] = math.cos(2 * np.pi * fb * RAMP_S + ph)
        x *= amp
        y = _period_response(H, x)
        steady = amp * np.real(hb * np.exp(1j * (2 * np.pi * fb * tr + ph)))
        r_pin = np.abs(y[ng:] - steady)[idx_out]
        yf = _period_response(Hfir, y)
        # the FIR is causal: its output in the ramp, in real time (the firmware stores it while the ramp runs), against the
        # steady tone through the same FIR (its delay is in the phase of gfir_b)
        yf_r = yf[ng:]
        steady_f = amp * np.real(hb * gfir_b * np.exp(1j * (2 * np.pi * fb * tr + ph)))
        r_fir = np.abs(yf_r - steady_f)[idx_out] / gpass
        worst_pin = np.maximum(worst_pin, r_pin)
        worst_fir = np.maximum(worst_fir, r_fir)
        peak = max(peak, float(np.abs(y[ng:]).max()))
    return {"pin": worst_pin, "fir": worst_fir, "linear_peak_v": peak}


def first_clean(r):
    """Samples to discard: the index after which every sample is under 1 LSB."""
    bad = np.nonzero(r > LSB_V)[0]
    return int(bad[-1] + 1) if len(bad) else 0


def derive():
    ls = json.loads((HERE / "sim" / "large_signal.json").read_text())
    meta = ls["meta"]["chirp"]
    iso = meta["isolation_db"]
    amps = {c: meta["levels"][c]["v200_peak_v"] for c in ("typ", "tol_high")}
    beats = meta["chirps"]["as_built"]["beats"]
    n = int(round((RAMP_S + GAP_S) * FS))
    typ = M.values("a", None, 25.0)
    f, H = _grid(typ, n)
    n_out = int(round(RAMP_S * FS)) // DECIM
    out = {"source": "analysis/34_if_adc/restart_options.py", "isolation_db_placeholder": iso, "samples_per_ramp": n_out,
           "ramp_s": RAMP_S, "gap_s": GAP_S, "fs_out_hz": FS / DECIM, "levels_v200_peak": amps, "beats_hz": beats,
           "check_vs_ltspice": {}, "baseline": {}, "discard": {}, "pa_on": {}, "dc_block": {}}
    # ---- second method: restart peak per V200 against LTspice (pins, every output sample of the ramp)
    for bk, fb in beats.items():
        r = residuals(H, typ, fb, 1.0, phases=[0.0])        # LTspice starts each ramp at cos(0)
        lt =ls["chirp"]["as_built %s" % bk]["restart_peak_per_v200"]
        out["check_vs_ltspice"][bk] = {"nodal": float(r["pin"].max()), "ltspice": lt, "ratio": float(r["pin"].max() / lt)}
    # ---- baseline (PA off in the gap, as built) and the isolation needed
    for bk, fb in beats.items():
        r = residuals(H, typ, fb, 1.0)
        row = {}
        for c, a in amps.items():
            rp, rf = r["pin"] * a, r["fir"] * a
            row[c] = {"linear_peak_dbfs": 20 * math.log10(r["linear_peak_v"] * a / FS_DBFS_V),
                      "restart_peak_dbfs": 20 * math.log10(rp.max() / FS_DBFS_V),
                      "discard_pins": first_clean(rp), "discard_after_fir": first_clean(rf),
                      "restart_peak_after_fir_dbfs": 20 * math.log10(max(rf.max(), 1e-12) / FS_DBFS_V)}
        row["iso_no_clip_db"] = iso + 20 * math.log10(r["linear_peak_v"] * amps["tol_high"] / FS_DBFS_V)
        row["iso_all_clean_pins_db"] = iso + 20 * math.log10(r["pin"].max() * amps["tol_high"] / LSB_V)
        row["iso_all_clean_after_fir_db"] = iso + 20 * math.log10(r["fir"].max() * amps["tol_high"] / LSB_V)
        out["baseline"][bk] = row
    # ---- discard N: at the placeholder and at the isolation that keeps the worst step under full scale; cost
    iso_fs = max(v["iso_no_clip_db"] for v in out["baseline"].values())
    out["iso_no_clip_db"] = iso_fs
    out["iso_all_clean_pins_db"] = max(v["iso_all_clean_pins_db"] for v in out["baseline"].values())
    out["iso_all_clean_after_fir_db"] = max(v["iso_all_clean_after_fir_db"] for v in out["baseline"].values())
    for tag, iso_x in (("placeholder", iso), ("no_clip", iso_fs)):
        d = {}
        for c in ("typ", "tol_high"):
            a = amps[c] * 10 ** ((iso - iso_x) / 20)
            nn = {bk: residuals(H, typ, fb, a) for bk, fb in beats.items()}
            npin = max(first_clean(v["pin"]) for v in nn.values())
            nfir = max(first_clean(v["fir"]) for v in nn.values())
            clipped = max(v["linear_peak_v"] for v in nn.values()) > FS_DBFS_V * 1.001     # at the no-clip isolation the peak is full scale
            d[c] = {"isolation_db": iso_x, "n_pins": npin, "n_after_fir": nfir, "pins_clip": bool(clipped)}
            for k in ("n_pins", "n_after_fir"):
                u = (n_out - d[c][k]) / n_out
                d[c][k.replace("n_", "cost_") ] = {
                    "kept_fraction": u, "resolution_as_built_m": (C_LIGHT / (2 * B_AS_BUILT_HZ * u)) if u > 0 else None,
                    "resolution_full_m": C_LIGHT / (2 * B_AS_BUILT_HZ), "snr_loss_db": (-10 * math.log10(u)) if u > 0 else None,
                    "range_factor": u ** 0.25 if u > 0 else 0.0}
        out["discard"][tag] = d
    # ---- the PA on through the gap (two readings of the ramp delay)
    for gap in ("hold_start", "hold_end"):
        row = {}
        for bk, fb in beats.items():
            r = residuals(H, typ, fb, amps["tol_high"], gap=gap)
            row[bk] = {"linear_peak_dbfs": 20 * math.log10(r["linear_peak_v"] / FS_DBFS_V),
                       "restart_peak_dbfs": 20 * math.log10(r["pin"].max() / FS_DBFS_V),
                       "discard_pins": first_clean(r["pin"]), "discard_after_fir": first_clean(r["fir"])}
        out["pa_on"][gap] = row
    # ---- smaller DC-block time constant
    m = M.CH["a"]
    fmin = beats["min"]
    g_ref = abs(M.gain(typ, np.array([fmin]), "a")[0])
    for k in K_DC:
        v = dict(typ)
        for s in ("p", "n"):
            v[m[s]["cdc"]] = typ[m[s]["cdc"]] / k
        _, Hk = _grid(v, n)
        g_min = abs(M.gain(v, np.array([fmin]), "a")[0])
        fg = np.logspace(3, 6, 400)
        gd = 20 * np.log10(np.abs(M.gain(v, fg, "a")))
        f3 = float(fg[np.argmax(gd > gd.max() - 3)])
        row = {"c_dc_f": v[m["p"]["cdc"]], "low_3db_hz": f3, "gain_change_at_min_beat_db": 20 * math.log10(g_min / g_ref)}
        for c, a in amps.items():
            nn = {bk: residuals(Hk, v, fb, a) for bk, fb in beats.items()}
            row[c] = {"n_pins": max(first_clean(x["pin"]) for x in nn.values()), "n_after_fir": max(first_clean(x["fir"]) for x in nn.values()),
                      "linear_peak_dbfs": 20 * math.log10(max(x["linear_peak_v"] for x in nn.values()) / FS_DBFS_V)}
        out["dc_block"]["x%g" % k] = row
    return out


def show(d):
    L = ["restart options (linear nodal model, worst over the restart phase; the placeholder isolation %g dB)" % d["isolation_db_placeholder"]]
    for bk, v in d["check_vs_ltspice"].items():
        L.append("  check %s beat: restart peak per V200 nodal %.3f, LTspice %.3f (ratio %.3f)" % (bk, v["nodal"], v["ltspice"], v["ratio"]))
    L.append("  isolation: step under full scale %.1f dB; every sample clean at the pins %.1f dB, after the FIR %.1f dB" % (
        d["iso_no_clip_db"], d["iso_all_clean_pins_db"], d["iso_all_clean_after_fir_db"]))
    for tag, dd in d["discard"].items():
        for c, v in dd.items():
            L.append("  discard at %s (%.1f dB), %s: N %d at the pins, %d after the FIR (of %d); pins clip: %s; after the FIR: SNR loss %s dB, resolution %s m" % (
                tag, v["isolation_db"], c, v["n_pins"], v["n_after_fir"], d["samples_per_ramp"], v["pins_clip"],
                "%.2f" % v["cost_after_fir"]["snr_loss_db"] if v["cost_after_fir"]["snr_loss_db"] is not None else "-",
                "%.3f" % v["cost_after_fir"]["resolution_as_built_m"] if v["cost_after_fir"]["resolution_as_built_m"] else "-"))
    for g, row in d["pa_on"].items():
        for bk, v in row.items():
            L.append("  PA on (%s) %s: linear peak %+.1f dBFS, restart %+.1f dBFS, N %d pins / %d after FIR" % (
                g, bk, v["linear_peak_dbfs"], v["restart_peak_dbfs"], v["discard_pins"], v["discard_after_fir"]))
    for k, v in d["dc_block"].items():
        L.append("  DC block %s (%.2g F, -3 dB %.1f kHz, %+.2f dB at the lowest beat): worst N %d pins / %d after FIR; typ N %d / %d" % (
            k, v["c_dc_f"], v["low_3db_hz"] / 1e3, v["gain_change_at_min_beat_db"], v["tol_high"]["n_pins"], v["tol_high"]["n_after_fir"],
            v["typ"]["n_pins"], v["typ"]["n_after_fir"]))
    return "\n".join(L)


def _close(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    return a == b


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--show" in argv:
        print(show(json.loads(OUT.read_text())))
        return 0
    d = derive()
    for bk, v in d["check_vs_ltspice"].items():
        assert abs(v["ratio"] - 1) < 0.10, "restart peak %s: nodal and LTspice differ by %.1f %%" % (bk, 100 * (v["ratio"] - 1))
    text = json.dumps(d, indent=1)
    if "--check" in argv:
        # numbers compared to a relative 1e-9, not the text: the FFTs of the periodic model differ in the last digits between
        # numpy builds (the tools image against the host), which is not staleness
        ok = OUT.exists() and _close(json.loads(OUT.read_text()), json.loads(text))
        print("restart_options: %s" % ("check ok" if ok else "sim/restart_options.json is stale"))
        return 0 if ok else 1
    OUT.write_text(text)
    print(show(d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
