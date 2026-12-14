"""ana-05 audit, stage 2 (tune-line deep dive): the spectrum of the 12 V ripple at U21's input pin from analysis 31's switching
circuit of the three bucks (LTspice), and the same harmonics by an independent numpy nodal solve of the 12 V ladder.

    ./run --sim-batch python3 -u analysis/35_supply_noise/tune_board.py      # LTspice (cached by netlist hash); writes sim/tune_board.json
    ./run --native python3 analysis/35_supply_noise/tune_board.py --check    # the committed file matches the cache and the nodal solve
    ./run --native python3 analysis/35_supply_noise/tune_board.py --show     # the harmonic table of the committed file

Why: the survey's second method took the 105 mV peak to peak of V(n21) (analysis 31, case 2: trace inductance, clocks in
phase) as one sine at the worst tone's frequency. A peak-to-peak value of a switching waveform is not the amplitude of one
tone: the waveform is a sum of harmonics of the switching frequency, and U21, U7 and the PLL loop treat each harmonic
differently. This script gives the amplitude of each harmonic so the chain (deep_dives.py) can be applied per frequency.

The circuit is analysis 31's committed `analysis/31_power/sim/sv_board_12v.cir` (its drawing `sv_board_12v.asc`, read back by
LTspice in analysis 31's tests), read unchanged, with three edits that change what is saved, never the circuit (and, for case 4
only, the three load resistors Rl17, Rl18, Rl19 set to Vout / the maximum load current of analysis 31's bucks.json: the load
corner the first pass left at typical): each `.step`
case is run as its own netlist (`.param case=N`), `.options plotwinsize=0` (no waveform compression, so the spectrum is not
distorted) and a `.save` of the 12 V nodes and the buck outputs. The TDK bead model is inlined from datasheets/files (fetched by
tools/fetch_sources.py; not committed). The window is the last 200 us (1.4 to 1.6 ms, 220 periods of the 1.1 MHz clock the
circuit uses), resampled on a uniform grid of 256 points per period, so harmonic n is FFT bin 220 n.

Second method (independent of LTspice, `nodal()`): each buck's input current as a rectangular pulse of its output current over
the duty cycle D = (Vout + Iout (RDS + DCR)) / VIN (the values of the same .cir), Fourier coefficient
I_n = Iout (1 - exp(-j 2 pi n D)) / (j 2 pi n) with each clock's phase, injected into an AC nodal solve of the 12 V ladder (the
capacitors with their series resistance, the trace inductances of the case, `load` typical or maximum); FB11 and the input branch are left open (the bead
is several ohms at 1 MHz against tens of milliohms of C70 and C71; a stated approximation).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "analysis" / "34_if_adc"))

CIR = ROOT / "analysis" / "31_power" / "sim" / "sv_board_12v.cir"
MOD = ROOT / "datasheets" / "files" / "tdk" / "mpz2012s101at000_p.mod"
OUT = HERE / "sim" / "tune_board.json"
CACHE = HERE / "build" / "cache" / "tune_board"
VERSION = "tb-1"
NODES = ("V(n12)", "V(n17)", "V(n18)", "V(n19)", "V(n21)", "V(o17)", "V(o18)", "V(o19)")
NHARM = 20                      # harmonics kept (to 22 MHz: U21's graph ends at 10 MHz, the 12 V ripple above is small)
T0, T1 = 1.4e-3, 1.6e-3         # the window of the circuit's own .meas
PER_PT = 256                    # points per clock period on the uniform grid
CASES = {1: "one 12 V node (no trace inductance), clocks in phase", 2: "trace inductance, clocks in phase",
         3: "trace inductance, clocks a third of a period apart",
         4: "trace inductance, clocks in phase, every converter at its maximum load current"}
BUCKS_JSON = ROOT / "analysis" / "31_power" / "sim" / "bucks.json"
RAIL = {"17": "1V0", "18": "3V8", "19": "5V6"}          # converter -> rail of analysis 31's bucks.json (load_a: typ and max, A)


def base_text():
    return CIR.read_text()


def si(x):
    """A SPICE number with an optional scale letter (1m, 2.2n)."""
    x = str(x)
    sc = {"m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "k": 1e3}
    return float(x[:-1]) * sc[x[-1]] if x[-1] in sc else float(x)


def params(text):
    """The circuit's numbers the nodal solve needs, read from the .cir text (no copy): capacitors, series resistances, trace
    inductance per segment, the clock period and phases, the loads and the dividers' outputs."""
    num = r"([-+0-9.eE]+[munpk]?)"
    caps = {m.group(1): (m.group(2), m.group(3), m.group(4), m.group(5))
            for m in re.finditer(r"^(C\d+)\s+(\S+)\s+(\S+)\s+" + num + r"\s+Rser=" + num, text, re.M)}
    ltr = {m.group(1): (m.group(2), m.group(3), m.group(4), m.group(5))
           for m in re.finditer(r"^(Ltr\d+)\s+(\S+)\s+(\S+)\s+\{ktr\*" + num + r"\+1p\}\s+Rser=" + num, text, re.M)}
    rin21 = float(re.search(r"^RinU21\s+\S+\s+\S+\s+" + num, text, re.M).group(1))
    per = float(re.search(r"^Vclk17 .*PULSE\(0 1 \{ph17\} 2n 2n " + num + r"\s+" + num, text, re.M).group(2))
    ktr = [float(x) for x in re.search(r"\.param ktr=table\(case,1,(\S+),2,(\S+),3,(\S+)\)", text).groups()]
    ph = {k: [float(x) for x in re.search(r"\.param %s=table\(case,1,(\S+),2,(\S+),3,(\S+)\)" % k, text).groups()]
          for k in ("ph17", "ph18", "ph19")}
    for k in ph:                                        # case 4 is case 2 with the maximum loads (netlist())
        ph[k].append(ph[k][1])
    ktr.append(ktr[1])
    rails = json.loads(BUCKS_JSON.read_text())["rails"]
    load_a = {b: (rails[r]["load_a"]["typ"], rails[r]["load_a"]["max"]) for b, r in RAIL.items()}
    bucks = {}
    for b, l in (("17", "L5"), ("18", "L6"), ("19", "L7")):
        rds = float(re.search(r"^Rds%s\s+\S+\s+\S+\s+%s" % (b, num), text, re.M).group(1))
        dcr = float(re.search(r"^%s\s+\S+\s+\S+\s+\S+\s+Rser=%s" % (l, num), text, re.M).group(1))
        rl = float(re.search(r"^Rl%s\s+\S+\s+\S+\s+%s" % (b, num), text, re.M).group(1))
        rt = float(re.search(r"^R(?:32|34|36)\s+o%s\s+fb%s\s+%s" % (b, b, num), text, re.M).group(1))
        rb = float(re.search(r"^R(?:33|35|37)\s+fb%s\s+0\s+%s" % (b, num), text, re.M).group(1))
        bucks[b] = dict(rds=rds, dcr=dcr, rl=rl, vout=0.6 * (1 + rt / rb))
    vin = float(re.search(r"^V1\s+\S+\s+\S+\s+PWL\(0 0 \S+ " + num + r"\)", text, re.M).group(1))
    caps = {k: (a, b, si(c), si(r)) for k, (a, b, c, r) in caps.items()}
    ltr = {k: (a, b, si(l), si(r)) for k, (a, b, l, r) in ltr.items()}
    return dict(caps=caps, ltr=ltr, rin21=rin21, period_s=per, ktr=ktr, ph=ph, bucks=bucks, vin=vin, load_a=load_a)


def netlist(case):
    """Analysis 31's circuit for one case, unchanged in its elements (see the module text); case 4 is case 2 with the three load
    resistors set to the maximum load current of analysis 31's bucks.json (Rl = Vout / Imax, the only element value changed)."""
    t = base_text()
    t = re.sub(r"^\.step param case 1 3 1\s*$", ".param case=%d" % (2 if case == 4 else case), t, flags=re.M)
    if case == 4:
        p = params(t)
        for b, q in p["bucks"].items():
            t = re.sub(r"^(Rl%s\s+\S+\s+\S+\s+)\S+" % b, lambda m, b=b, q=q: m.group(1) + "%.6g" % (q["vout"] / p["load_a"][b][1]), t, flags=re.M)
    t = re.sub(r"^\.include mpz2012s101at000_p\.mod\s*$", lambda m: "* TDK bead model, inlined at run time\n" + MOD.read_text(),
               t, flags=re.M)
    t = re.sub(r"^\.save .*$", ".save " + " ".join(NODES), t, flags=re.M)
    t = re.sub(r"^\.tran ", ".options plotwinsize=0\n.tran ", t, flags=re.M)
    return t


def spectrum(t, v, period):
    """Peak amplitudes and phases of harmonics 1..NHARM of v(t) over the window (uniform resampling, one FFT)."""
    n_per = int(round((T1 - T0) / period))
    tt = T0 + np.arange(n_per * PER_PT) * (period / PER_PT)
    vv = np.interp(tt, t, v)
    X = np.fft.rfft(vv - vv.mean()) * 2 / len(vv)
    k = n_per * np.arange(1, NHARM + 1)
    return {"f_hz": (np.arange(1, NHARM + 1) / period).tolist(), "amp_v": np.abs(X[k]).tolist(),
            "phase_deg": np.degrees(np.angle(X[k])).tolist(), "pp_v": float(vv.max() - vv.min()),
            "rss_v": float(np.sqrt(np.sum(np.abs(X[1:]) ** 2) / 2))}


def ladder(p, f, ktr, esr=None, cscale=1.0, extra=()):
    """The admittance matrix of the 12 V ladder (nodes n12, n17, n18, n19, n21) at frequency f: every capacitor with its series
    resistance, the trace inductances (ktr nH/mm), U21's input resistance and the `extra` capacitors [(node, C, ESR)]."""
    nodes = ["n12", "n17", "n18", "n19", "n21"]
    ix = {n: i for i, n in enumerate(nodes)}
    w = 2 * np.pi * f
    Y = np.zeros((5, 5), complex)
    for _c, (a, b, c, rs) in p["caps"].items():
        if a in ix and b == "0":
            Y[ix[a], ix[a]] += 1 / ((rs if esr is None else esr) + 1 / (1j * w * c * cscale))
    for _l, (a, b, l, rs) in p["ltr"].items():
        y = 1 / (rs + 1j * w * (ktr * l + 1e-12))
        i, j = ix[a], ix[b]
        Y[i, i] += y
        Y[j, j] += y
        Y[i, j] -= y
        Y[j, i] -= y
    Y[ix["n21"], ix["n21"]] += 1 / p["rin21"]
    for node, c, rs in extra:
        Y[ix[node], ix[node]] += 1 / (rs + 1 / (1j * w * c))
    return Y, ix


def resonance(case=2, p=None, ktr=None, esr=None, cscale=1.0, f_lo=2e5, f_hi=5e6, n=2000):
    """Frequency of the ladder's resonance at U21's input: the highest local peak of |V(n21)| per ampere with the three converters'
    currents in phase and equal (a unit current into each of n17, n18, n19), over f_lo to f_hi (None when the curve has no peak there);
    the resonance of the trace inductance with the capacitors that the switching tones sit on the skirt of."""
    p = p or params(base_text())
    ktr = p["ktr"][case - 1] if ktr is None else ktr
    fs = np.geomspace(f_lo, f_hi, n)
    z = []
    for f in fs:
        Y, ix = ladder(p, f, ktr, esr, cscale)
        I = np.zeros(5, complex)
        for b in ("17", "18", "19"):
            I[ix["n" + b]] = 1.0
        z.append(abs(np.linalg.solve(Y, I)[ix["n21"]]))
    z = np.asarray(z)
    peaks = [i for i in range(1, n - 1) if z[i] > z[i - 1] and z[i] > z[i + 1]]
    if not peaks:                                       # no peak in the range (the ladder is capacitive all through it)
        return None, None
    i = max(peaks, key=lambda j: z[j])
    return float(fs[i]), float(z[i])


def nodal(case, p=None, ktr=None, period=None, esr=None, cscale=1.0, only=None, nharm=NHARM, extra=(), load="typ"):
    """Harmonic amplitudes at n21 (and n12) by the independent AC nodal solve (module text). The keywords move one corner for the
    deep dive's search (deep_dives.py): `ktr` the trace inductance per mm (the case's by default), `period` the clock period,
    `esr` every 12 V capacitor's series resistance, `cscale` their capacitance, `only` one converter ("17", "18", "19") alone, `extra`
    added capacitors [(node, C, ESR)] (an option, not the board), `load` "typ" (the circuit's loads) or "max" (every converter at the
    maximum load current of analysis 31's bucks.json: the output current, and so the input current pulse and the duty, scale)."""
    p = p or params(base_text())
    if case == 4:
        case, load = 2, "max"
    ktr = p["ktr"][case - 1] if ktr is None else ktr
    period = p["period_s"] if period is None else period
    out = {"f_hz": [], "n21_amp_v": [], "n12_amp_v": []}
    duty = {}
    for b, q in p["bucks"].items():
        iout = q["vout"] / q["rl"]
        if load == "max":
            iout = p["load_a"][b][1] * iout / p["load_a"][b][0]
        duty[b] = ((q["vout"] + iout * (q["rds"] + q["dcr"])) / p["vin"], iout)
    for n in range(1, nharm + 1):
        f = n / period
        Y, ix = ladder(p, f, ktr, esr, cscale, extra)
        I = np.zeros(5, complex)
        for b, (d, iout) in duty.items():
            if only is not None and b != only:
                continue
            ph = p["ph"]["ph" + b][case - 1] / p["period_s"]
            cn = iout * (1 - np.exp(-2j * np.pi * n * d)) / (2j * np.pi * n) * 2       # peak of harmonic n of the pulse train
            I[ix["n" + b]] -= cn * np.exp(-2j * np.pi * n * ph)                         # the converter draws the current from the node
        V = np.linalg.solve(Y, I)
        out["f_hz"].append(f)
        out["n21_amp_v"].append(float(abs(V[ix["n21"]])))
        out["n12_amp_v"].append(float(abs(V[ix["n12"]])))
    out["duty"] = {b: d for b, (d, _i) in duty.items()}
    out["iout_a"] = {b: i for b, (_d, i) in duty.items()}
    return out


def run():
    import analysis_kit
    import adc_input_sim as S
    Rn = analysis_kit.SimRunner(CACHE, VERSION, S.Backend())
    p = params(base_text())
    res = {"source": "analysis/35_supply_noise/tune_board.py: analysis/31_power/sim/sv_board_12v.cir in LTspice, per case; "
                     "the nodal solve as the second method", "circuit": "analysis/31_power/sim/sv_board_12v.cir", "cases": {}}
    for case, what in CASES.items():
        r = Rn.run(netlist(case), list(NODES), timeout=3000)
        t = np.asarray(r["t"], float)
        low = {k.lower(): k for k in r}
        rec = {"what": what, "nodes": {}}
        for nm in NODES:
            rec["nodes"][nm] = spectrum(t, np.asarray(r[low[nm.lower()]], float), p["period_s"])
        rec["nodal"] = nodal(case, p)
        res["cases"][str(case)] = rec
    res["period_s"] = p["period_s"]
    res["ltspice_runs"], res["cache_hits"] = Rn.stats["runs"], Rn.stats["hits"]
    return res


def show(d):
    for c, rec in d["cases"].items():
        s, nd = rec["nodes"]["V(n21)"], rec["nodal"]
        print("case %s (%s): V(n21) %.1f mV p-p, rss %.1f mV" % (c, rec["what"], s["pp_v"] * 1e3, s["rss_v"] * 1e3))
        for i in range(10):
            print("   %5.2f MHz  LTspice %7.3f mV  nodal %7.3f mV" % (s["f_hz"][i] / 1e6, s["amp_v"][i] * 1e3, nd["n21_amp_v"][i] * 1e3))


def stable(o, sig=12):
    """Every float rounded to `sig` significant digits (the rounding of survey.stable and deep_dives.stable, repeated here because the
    LTspice stage runs under a Python without PyYAML), so the last digits of an FFT or a sum, which differ between runs and numpy
    versions, do not make `--check` report stale."""
    if isinstance(o, dict):
        return {k: stable(v, sig) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [stable(v, sig) for v in o]
    if isinstance(o, bool) or o is None or isinstance(o, (str, int)):
        return o
    x = float(o)
    return 0.0 if x == 0 else float(f"{x:.{sig}g}")


def dumps(d):
    return json.dumps(stable(d), indent=1, sort_keys=True) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)
    if a.show:
        show(json.loads(OUT.read_text()))
        return 0
    d = run()
    text = dumps(d)
    if a.check:
        ok = OUT.is_file() and OUT.read_text() == text
        print("tune_board: the committed data match" if ok else "stale: tune_board.json")
        return 0 if ok else 1
    OUT.write_text(text)
    show(d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
