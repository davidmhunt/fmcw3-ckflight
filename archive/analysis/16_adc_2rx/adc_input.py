"""par-15 step 4: does the U45 stage drive the AD9238 input on both 2-RX channels, with a VCM bias divider?

The analysis 11 method (analysis/11_board_1rx/adc_input_sim.py, adc_numbers.py): an LTspice model of the IF chain
from the mixer port to the ADC pins with a switched-capacitor load, an AC, a noise and transient runs, judged against
the datasheet; then the dynamic range from the ADC SNR and the simulated front-end noise. Here both channels of the
2-RX board are in one netlist (the AD9238 samples both on the same clock edge, CLK_A = CLK_B), so a shared bias node
and the common clock are modelled.

Two stages (the sim image has no yaml, the native side has no LTspice):
    ./run --sim sh -c "xvfb-run -a python3 -u analysis/16_adc_2rx/adc_input.py --sim"
        LTspice runs (spicelib, parallel), writes sim/adc_input_sim.json (raw results).
    ./run --native python3 analysis/16_adc_2rx/adc_input.py [--check] [--figures]
        reads sim/adc_input_sim.json, adds the datasheet numbers and the derived results, writes sim/adc_input.json;
        --figures writes build/adc_input_*.png; --check asserts the hand-calculation and traceability checks.

Circuit (kicad/ netlist of the 2-RX, read-only; both channels have the same values):
  ADC channel A (pins 1/2) <- RX2: mixer U29 IF2 -> R57/R58 (0) -> L13/L12 2.2 uH -> C13 2.2 nF across -> C16/C9 10 nF
      -> R28/R26 1 k -> U45 B/A (inverting, R30/R29 10 k || C34/C33 5 pF, + inputs on /ADC_VCMB) -> R42/R41 (0)
      -> R97/R99 49.9 ohm -> C163/C165 100 pF to GND, C164 100 pF across -> U8 pins 1/2.
  ADC channel B (pins 16/15) <- RX1: mixer IF1 -> R56/R55 (0) -> L15/L14 -> C36 -> C38/C37 -> R38/R31 -> U45 D/C
      (R40/R39 || C40/C39, + inputs on /ADC_VCMA) -> R64/R63 (0) -> R100/R98 -> C168/C166, C167 -> U8 pins 16/15.
  (U45 C/D on /ADC_VCMA drive ADC channel B and U45 A/B on /ADC_VCMB drive channel A: the upstream cross, kept.)
  Today /ADC_VCMA and /ADC_VCMB are the LTC2292 VCMA (pin 61) and VCMB (pin 20) outputs, decoupled by C63, C216, C219
  and C30, C31, C41. The AD9238 has no VCM output, so it needs a bias: the cases below.

Cases
  today      LTC2292 load (adi-ltc2293-2292-2291-datasheet p.16: 15 ohm, 1 pF, 4 pF switched); VCMA/VCMB 1.5 V, 4 ohm
             (p.4), one per channel.
  ad9238     AD9238 load (adi-ad9238-datasheet p.4: 7 pF per pin; p.16 Fig. 32: 5 pF switched per side, so 2 pF fixed);
             PROPOSAL: one 1 k / 1 k divider from 3V0 per channel (as the 1-RX R990/R991), each node keeping today's
             decoupling (2.2 uF + 100 nF + 100 nF).
  shared     as ad9238 with one shared 1 k / 1 k divider: /ADC_VCMA and /ADC_VCMB joined, all six capacitors on it.
  ad9238_33  as ad9238 with AVDD = 3.3 V (step 2's recommended U39 option): the dividers give 1.65 V.
Assumptions (in neither datasheet, as analysis 11): the sampling-switch on-resistance RON (10 ohm, swept 50 and
200 ohm), what the sample capacitor holds when a track phase starts ("keep" the previous sample, best case; "reset" to
0 V, worst case), the mixer IF port as a Thevenin source of 49.9 ohm || 120 ohm per side (adi-adl5802-datasheet p.3);
the mixer's own noise and the RF chain are not modelled (rf-01). U45 is LTspice's LT6231 model (fnd-05).
"""
from __future__ import annotations

import json
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
A11 = ROOT / "analysis" / "11_board_1rx"
sys.path.insert(0, str(A11))
import adc_numbers as N  # noqa: E402  (analysis 11 datasheet numbers: LTC2292, LSB, noise from SNR)

RAW = HERE / "sim" / "adc_input_sim.json"
OUT = HERE / "sim" / "adc_input.json"
BUILD = HERE / "build"
DS = "adi-ad9238-datasheet"
LTC = "adi-ltc2293-2292-2291-datasheet"
LT6 = "adi-lt6232-datasheet"

# --- AD9238BSTZ-65 (adi-ad9238-datasheet, Rev. D; PDF page = printed "Page N of 46") ---------------------------------
AD9238 = {
    "span_vpp": (2.0, DS, 4, "Table 1 analog input span 2 V p-p (VREF 1.0 V: SENSE to AGND, p.19 Table 7)"),
    "cin_pf": (7.0, DS, 4, "Table 1 input capacitance 7 pF, one differential input pin to AVSS (note 3, Fig. 29)"),
    "csample_pf": (5.0, DS, 16, "Fig. 32 switched-capacitor input, 5 pF per side; settle within one-half clock"),
    "avdd_v": (3.0, DS, 4, "Table 1 AVDD 2.7 / 3.0 / 3.6 V"),
    "vref_v": (1.0, DS, 19, "Table 7 SENSE to AGND: VREF 1.0 V, span 2.0 V p-p"),
    "vin_absmax_over_avdd_v": (0.3, DS, 7, "Table 5 VINA, VINB to AGND -0.3 V to AVDD + 0.3 V"),
    "snr_dbc": (70.3, DS, 5, "Table 2 SNR -65 grade typ, fIN 2.4 MHz, 25 C, AIN -0.5 dBFS, 65 MSPS"),
    "snr_min_dbc": (68.7, DS, 5, "Table 2 SNR -65 grade min, fIN 32.5 MHz, 25 C"),
    "ain_dbfs": (-0.5, DS, 5, "Table 2 conditions, AIN = -0.5 dBFS; p.15: SNR is relative to the input signal"),
    "sfdr_dbc": (86.0, DS, 5, "Table 2 SFDR -65 grade typ, fIN 2.4 MHz (p.15: input signal to peak spur)"),
    "sfdr_min_dbc": (72.5, DS, 5, "Table 2 SFDR -65 grade min, fIN 32.5 MHz, 25 C"),
    "crosstalk_db": (-85.0, DS, 5, "Table 2 crosstalk, full temperature (p.15: onto a -0.5 dBFS channel from a "
                                   "full-scale one, all spurs from coupling and mixing)"),
    "noise_lsb_rms": (0.27, DS, 4, "Table 1 input referred noise, 2.0 V span, 25 C"),
    "gain_match_pct": (0.05, DS, 4, "Table 1 matching gain error +-0.05 % FSR, 25 C"),
    "fs_hz": (40e6, "board", 0, "Y2 40.000 MHz, the 2-RX ADC clock (analysis/16_adc_2rx/power.py F_S)"),
}
# p.10 Fig. 8 (AD9238-65, fIN 32.5 MHz): SNR about 70 dBc and SFDR 88-89 dBc from 40 to 50 MSPS, READ FROM THE GRAPH;
# the SNR of the -65 grade at 40 MSPS is the 65 MSPS figure (the per-sample noise is the same, so its density at 40
# MSPS is higher by sqrt(65/40), which noise_from_snr() at fs = 40 MSPS already does).
FIG8 = (DS, 10, "Fig. 8 AD9238-65 SNR/SFDR vs FS at fIN 32.5 MHz: SNR about 70 dBc flat 40-65 MSPS, SFDR 88-89 dBc "
                "at 40 MSPS; read from the graph")
SHARED_REF = (DS, 19, "SHARED_REF low: the references decoupled independently 'can provide superior isolation between "
                      "the dual channels'; SHARED_REF high with REFT_A-REFT_B and REFB_A-REFB_B shorted gives superior "
                      "gain and offset matching")
VCM_RANGE = (DS, 16, "VCMMIN = VREF/2, VCMMAX = (AVDD + VREF)/2; common mode of midsupply recommended")
FIG33 = (DS, 17, "Fig. 33 differential transformer coupling: the input common mode from a 1 k / 1 k divider from AVDD "
                 "with 0.1 uF")

# --- LTC2292 (today), adi-ltc2293-2292-2291-datasheet ------------------------------------------------------------------
LTC2292 = {
    "snr_dbc": (71.4, LTC, 3, "SNR LTC2292 typ, 5 MHz input, AIN = -1 dBFS"),
    "ain_dbfs": (-1.0, LTC, 3, "dynamic accuracy conditions AIN = -1 dBFS; p.15: SNR is relative to the fundamental"),
    "snr_min_dbc": (69.6, LTC, 3, "SNR LTC2292 min, 20 MHz input, full temperature"),
    "sfdr_dbfs": (90.0, LTC, 3, "SFDR 2nd or 3rd harmonic typ, 5 MHz (p.15: relative to a full-scale signal)"),
    "sfdr_min_dbfs": (74.0, LTC, 3, "SFDR 2nd or 3rd harmonic min, 20 MHz input"),
    "crosstalk_db": (-110.0, LTC, 3, "crosstalk, fIN = Nyquist (p.15: onto a -1 dBFS channel from a full-scale one)"),
    "span_vpp": (2.0, LTC, 3, "analog input range +-1 V (2 V p-p, SENSE = VDD)"),
    "vin_absmax_over_vdd_v": (0.3, LTC, 2, "analog input voltage -0.3 V to VDD + 0.3 V"),
    "vcm_in_min_v": (1.0, LTC, 3, "VIN,CM differential input 1 / 1.5 / 1.9 V"),
    "vcm_in_max_v": (1.9, LTC, 3, "VIN,CM differential input 1 / 1.5 / 1.9 V"),
    "vdd_v": (3.0, LTC, 5, "VDD typ"),
}
IB_A = (5e-6, LT6, 3, "LT6232 input bias current 5 uA typ (analysis 11 hand check)")
TOL_AVDD = 0.02                  # ti-lp5907-datasheet p.5 output tolerance +-2 % (power.py TOL_LDO)

FS = AD9238["fs_hz"][0]
TCLK = 1 / FS
SPAN = 2.0
LSB = N.lsb_v(SPAN)
RS = 1 / (1 / 49.9 + 1 / 120.0)  # mixer source per side (analysis 11)
RON = 10.0
F_TONE = 1e6                     # top of the decimated band (2 MSPS / 2)
F_SWING = 200e3                  # top of the beat band (analysis 11; 100 m at 2 kHz/m)
DECIM = 20
BAND_HZ = 1e6
R_TOP = R_BOT = 1000.0           # PROPOSAL: the bias divider, as the 1-RX R990/R991

# Channel element names (refdes from the 2-RX netlist; p side first). The "vcm" net feeds both amps' + inputs.
CH = {
    "a": dict(adc="A", pins=(1, 2), rx="RX2", vcm_net="/ADC_VCMB", l=("L13", "L12"), cf="C13", cc=("C16", "C9"),
              rin=("R28", "R26"), rf=("R30", "R29"), cfb=("C34", "C33"), amp=("XU45B", "XU45A"),
              rs=("R97", "R99"), cg=("C163", "C165"), cx="C164", vcm_caps=(("C31", "2.2u"), ("C30", "100n"),
                                                                          ("C41", "100n"))),
    "b": dict(adc="B", pins=(16, 15), rx="RX1", vcm_net="/ADC_VCMA", l=("L15", "L14"), cf="C36", cc=("C38", "C37"),
              rin=("R38", "R31"), rf=("R40", "R39"), cfb=("C40", "C39"), amp=("XU45D", "XU45C"),
              rs=("R100", "R98"), cg=("C168", "C166"), cx="C167", vcm_caps=(("C216", "2.2u"), ("C219", "100n"),
                                                                           ("C63", "100n"))),
}
CASES = {
    "today": dict(adc="ltc2292", bias="ltc", avdd=3.0, label="today: LTC2292, VCMA/VCMB outputs"),
    "ad9238": dict(adc="ad9238", bias="sep", avdd=3.0, label="AD9238, one 1 k / 1 k divider per channel (proposal)"),
    "shared": dict(adc="ad9238", bias="shared", avdd=3.0, label="AD9238, one shared 1 k / 1 k divider"),
    "ad9238_33": dict(adc="ad9238", bias="sep", avdd=3.3, label="AD9238, AVDD 3.3 V, divider per channel"),
}


def v(d, k):
    return d[k][0]


def src(d, k):
    x = d[k]
    return [x[1], x[2], x[3]]


# ===================================================================================================== LTspice stage
def vnode(case, ch):
    return "vcm" if CASES[case]["bias"] == "shared" else "vcm" + ch


def netlist(case: str, analysis: str, src_a: str, src_b: str, load: str = "track", ron: float = RON,
            hold: str = "keep", save: str = "") -> str:
    c = CASES[case]
    L = ["* par-15 step 4: %s, %s load, %s" % (case, load, analysis.split()[0]),
         ".lib LTC2.lib", "V3V3A va 0 3.3", "V5 v5 0 5"]
    for ch, m in CH.items():
        s = src_a if ch == "a" else src_b
        vc = vnode(case, ch)
        L += ["Vin%s ctl%s 0 %s" % (ch, ch, s),
              "Esp%s sp%s v5 ctl%s 0 0.5" % (ch, ch, ch), "Esn%s sn%s v5 ctl%s 0 -0.5" % (ch, ch, ch),
              "Rsp%s sp%s mp%s %.4f" % (ch, ch, ch, RS), "Rsn%s sn%s mn%s %.4f" % (ch, ch, ch, RS),
              "%s mp%s fp%s 2.2u" % (m["l"][0], ch, ch), "%s mn%s fn%s 2.2u" % (m["l"][1], ch, ch),
              "%s fn%s fp%s 2.2n" % (m["cf"], ch, ch),
              "%s fp%s ap%s 10n" % (m["cc"][0], ch, ch), "%s fn%s an%s 10n" % (m["cc"][1], ch, ch),
              "%s ap%s ip%s 1k" % (m["rin"][0], ch, ch), "%s an%s in%s 1k" % (m["rin"][1], ch, ch),
              "%s ip%s op%s 10k" % (m["rf"][0], ch, ch), "%s in%s on%s 10k" % (m["rf"][1], ch, ch),
              "%s ip%s op%s 5p" % (m["cfb"][0], ch, ch), "%s in%s on%s 5p" % (m["cfb"][1], ch, ch),
              "%s %s ip%s op%s va 0 LT6231" % (m["amp"][0], vc, ch, ch),
              "%s %s in%s on%s va 0 LT6231" % (m["amp"][1], vc, ch, ch),
              "%s op%s pinp%s 49.9" % (m["rs"][0], ch, ch), "%s on%s pinn%s 49.9" % (m["rs"][1], ch, ch),
              "%s pinp%s 0 100p" % (m["cg"][0], ch), "%s pinn%s 0 100p" % (m["cg"][1], ch),
              "%s pinp%s pinn%s 100p" % (m["cx"], ch, ch)]
        L += ["%s %s 0 %s" % (name, vc, val) for name, val in m["vcm_caps"]]
        if c["bias"] == "ltc":
            L += ["Vvcm%s vs%s 0 %g" % (ch, ch, N.v(N.LTC2292, "vcm_v")),
                  "Rvcm%s vs%s %s %g" % (ch, ch, vc, N.v(N.LTC2292, "vcm_rout_ohm"))]
        elif c["bias"] == "sep":
            L += ["RB%s1 v30 %s %g" % (ch, vc, R_TOP), "RB%s2 %s 0 %g" % (ch, vc, R_BOT)]
    if c["bias"] == "shared":
        L += ["RB1 v30 vcm %g" % R_TOP, "RB2 vcm 0 %g" % R_BOT]
    if c["bias"] != "ltc":
        L.append("V3V0 v30 0 %g" % c["avdd"])
    if c["adc"] == "ltc2292":
        rin, cpar, cs = (N.v(N.LTC2292, "rin_ohm"), N.v(N.LTC2292, "cpar_pf"), N.v(N.LTC2292, "csample_pf"))
    else:
        rin, cs = 0.0, v(AD9238, "csample_pf")
        cpar = v(AD9238, "cin_pf") - cs
    if load == "track":
        L += ["Vtrk trk 0 1", "Vhld hld 0 0"]
    else:
        # track while the clock is low, sample on its rising edge (ad9238 p.16; ltc2292 p.14), both channels together
        L += ["Vtrk trk 0 PULSE(0 1 0 0.1n 0.1n %gn %gn)" % (TCLK / 2 * 1e9 - 0.1, TCLK * 1e9),
              "Vhld hld 0 PULSE(1 0 0 0.1n 0.1n %gn %gn)" % (TCLK / 2 * 1e9 - 0.1, TCLK * 1e9)]
    for ch in CH:
        for s in ("p", "n"):
            node = "pin%s%s" % (s, ch)
            if rin:
                L.append("Rin%s%s %s x%s%s %g" % (s, ch, node, s, ch, rin))
                node = "x%s%s" % (s, ch)
            L += ["Cpar%s%s %s 0 %gp" % (s, ch, node, cpar),
                  "Ssw%s%s %s q%s%s trk 0 SWT" % (s, ch, node, s, ch),
                  "Cs%s%s q%s%s 0 %gp" % (s, ch, s, ch, cs)]
            if hold == "reset":
                L.append("Srst%s%s q%s%s 0 hld 0 SWT" % (s, ch, s, ch))
    L += [".model SWT SW(Ron=%g Roff=1G Vt=0.5 Vh=0)" % ron, ".options plotwinsize=0", save, analysis, ".end", ""]
    return "\n".join(x for x in L if x)


def sim_stage() -> int:
    import adc_input_sim as S   # analysis 11 runner: wine prefix, spicelib run, trace access
    S.WORK = Path(os.environ.get("PAR15_SIM_WORK", "/tmp/par15_adc_sim"))
    S.WORK.mkdir(parents=True, exist_ok=True)
    S.setup_wine()
    workers = int(os.environ.get("PAR15_SIM_JOBS", "6"))

    def batch(jobs):
        """jobs: {tag: netlist}; runs them in parallel, returns {tag: raw}.

        The first job runs alone: several LTspice starts at once on a cold prefix race to create the wineserver."""
        items = list(jobs.items())
        out = {items[0][0]: S.run(items[0][1], items[0][0])[0]}
        with ThreadPoolExecutor(max_workers=workers) as ex:
            fut = {t: ex.submit(S.run, txt, t) for t, txt in items[1:]}
            out.update({t: f.result()[0] for t, f in fut.items()})
        return out

    W = lambda raw, n: np.real(S.wave(raw, n))  # noqa: E731
    res = {"source": "analysis/16_adc_2rx/adc_input.py --sim", "ron_ohm": RON, "rs_ohm": RS, "f_tone_hz": F_TONE,
           "f_swing_hz": F_SWING, "fs_hz": FS, "lsb_uv": LSB * 1e6, "cases": {}}
    # ---- phase 1: operating point, AC, crosstalk, noise
    jobs = {}
    for case in CASES:
        jobs["op_" + case] = netlist(case, ".op", "0", "0")
        jobs["ac_" + case] = netlist(case, ".ac dec 40 1k 100Meg", "0 AC 1", "0 AC 1")
        jobs["xt_" + case] = netlist(case, ".ac dec 40 1k 100Meg", "0 AC 1", "0")
        for ch in CH:
            jobs["noise%s_%s" % (ch, case)] = netlist(
                case, ".noise V(pinp%s,pinn%s) Vin%s dec 40 1k 100Meg" % (ch, ch, ch), "0 AC 1", "0 AC 1")
    raws = batch(jobs)
    for case in CASES:
        c = res["cases"][case] = {"label": CASES[case]["label"]}
        r = raws["op_" + case]
        g = lambda n: float(W(r, n)[0])  # noqa: E731
        c["op"] = {ch: {"vcm": g("V(%s)" % vnode(case, ch)), "pinp": g("V(pinp%s)" % ch), "pinn": g("V(pinn%s)" % ch),
                        "outp": g("V(op%s)" % ch), "outn": g("V(on%s)" % ch),
                        "pin_cm": (g("V(pinp%s)" % ch) + g("V(pinn%s)" % ch)) / 2,
                        "pin_diff_mv": (g("V(pinp%s)" % ch) - g("V(pinn%s)" % ch)) * 1e3} for ch in CH}
        if CASES[case]["bias"] != "ltc":
            c["op"]["i_3v0_ma"] = -g("I(V3V0)") * 1e3
        ra = raws["ac_" + case]
        f = S.axis(ra)
        c["ac"] = {"f_hz": f.round(3).tolist()}
        for ch in CH:
            h = S.wave(ra, "V(pinp%s)" % ch) - S.wave(ra, "V(pinn%s)" % ch)
            c["ac"][ch] = {"gain_db": S.db(h).round(4).tolist(), "phase_deg": np.degrees(np.angle(h)).round(3).tolist()}
        rx = raws["xt_" + case]
        ha = S.wave(rx, "V(pinpa)") - S.wave(rx, "V(pinna)")
        hb = S.wave(rx, "V(pinpb)") - S.wave(rx, "V(pinnb)")
        ratio = np.abs(hb) / np.maximum(np.abs(ha), 1e-30)
        c["xt"] = {"f_hz": S.axis(rx).round(3).tolist(),
                   "b_over_a_db": (20 * np.log10(np.maximum(ratio, 1e-15))).round(2).tolist()}
        c["noise"] = {}
        for ch in CH:
            rn = raws["noise%s_%s" % (ch, case)]
            fn, on = S.axis(rn), np.abs(S.wave(rn, "V(onoise)"))
            c["noise"][ch] = {"f_hz": fn.round(3).tolist(), "onoise_nv": (on * 1e9).round(4).tolist(),
                              "rms_to_20MHz_uv": S.integ(fn, on ** 2, 1e3, 20e6) * 1e6,
                              "rms_to_100MHz_uv": S.integ(fn, on ** 2, 1e3, 100e6) * 1e6,
                              "rms_in_1MHz_uv": S.integ(fn, on ** 2, 1e3, 1e6) * 1e6}

    def gain_at(case, ch, x):
        c = res["cases"][case]
        return float(np.interp(math.log10(x), np.log10(c["ac"]["f_hz"]), c["ac"][ch]["gain_db"]))

    # ---- phase 2: transients. -1 dBFS at the pins at F_TONE (and F_SWING), both channels driven in phase.
    def save_for(case):
        vc = sorted({vnode(case, ch) for ch in CH})
        return ".save " + " ".join("V(%s%s)" % (n, ch) for ch in CH for n in ("pinp", "pinn", "qp", "qn", "op", "on")) \
            + "".join(" V(%s)" % x for x in vc)

    plan = {   # case: [(tag, tone frequency, hold, ron)], switched load
        "today": [("keep", F_TONE, "keep", RON), ("reset", F_TONE, "reset", RON), ("keep200k", F_SWING, "keep", RON)],
        "ad9238": [("keep", F_TONE, "keep", RON), ("reset", F_TONE, "reset", RON), ("reset_r50", F_TONE, "reset", 50.0),
                   ("reset_r200", F_TONE, "reset", 200.0), ("keep200k", F_SWING, "keep", RON)],
        "shared": [("keep", F_TONE, "keep", RON), ("reset", F_TONE, "reset", RON)],
        "ad9238_33": [("keep", F_TONE, "keep", RON), ("reset", F_TONE, "reset", RON)],
    }
    amps, jobs = {}, {}
    for case, runs in plan.items():
        SAVE = save_for(case)
        for f0 in sorted({p[1] for p in runs}):
            # the channels have the same values, so one amplitude; checked against channel b
            a = (SPAN / 2) * 10 ** (-1 / 20) / 10 ** (gain_at(case, "a", f0) / 20)
            amps[(case, f0)] = a
            s = "SINE(0 %g %g)" % (a, f0)
            jobs["ref%g_%s" % (f0 / 1e3, case)] = netlist(case, ".tran 0 6u 0 0.05n", s, s, "track", save=SAVE)
        for tag, f0, hold, ron in runs:
            s = "SINE(0 %g %g)" % (amps[(case, f0)], f0)
            jobs["tr_%s_%s" % (case, tag)] = netlist(case, ".tran 0 6u 0 0.05n", s, s, "switched", ron, hold, SAVE)
        if case in ("today", "ad9238", "ad9238_33"):
            fs_amp = (SPAN / 2) / 10 ** (gain_at(case, "a", F_SWING) / 20)
            for tag, k in (("swing3x", 3.0), ("swingfs", 1.0)):
                s = "SINE(0 %g %g)" % (k * fs_amp, F_SWING)
                jobs["%s_%s" % (tag, case)] = netlist(case, ".tran 0 40u 0 2n", s, s, "track", save=SAVE)
    raws = batch(jobs)

    def waves(raw):
        out = {"t": S.axis(raw)}
        names = {n.lower() for n in raw.get_trace_names()}
        for ch in CH:
            for n in ("pinp", "pinn", "qp", "qn", "op", "on"):
                out[n + ch] = W(raw, "V(%s%s)" % (n, ch))
        for n in ("vcma", "vcmb", "vcm"):
            if "v(%s)" % n in names:
                out[n] = W(raw, "V(%s)" % n)
        return out

    for case, runs in plan.items():
        c = res["cases"][case]
        c["tone_src_amp_v"] = {"%g" % f0: a for (cs_, f0), a in amps.items() if cs_ == case}
        refs = {f0: waves(raws["ref%g_%s" % (f0 / 1e3, case)]) for f0 in {p[1] for p in runs}}
        c["settling"] = []
        for tag, f0, hold, ron in runs:
            w = waves(raws["tr_%s_%s" % (case, tag)])
            for ch in CH:
                c["settling"].append(settling(w, refs[f0], ch, hold, ron, f0, window=(tag == "reset" and ch == "a")))
        if case in ("today", "ad9238", "ad9238_33"):
            c["swing"] = {ch: swing(waves(raws["swing3x_" + case]), waves(raws["swingfs_" + case]), ch) for ch in CH}
    res["ltspice_runs"] = S._RUN["n"]
    RAW.parent.mkdir(parents=True, exist_ok=True)
    RAW.write_text(json.dumps(res, indent=0))
    print("wrote %s (%d LTspice runs)" % (RAW.relative_to(ROOT), S._RUN["n"]))
    return 0


def settling(w, ref, ch, hold, ron, freq, window=False):
    """Sampled-value error and pin kickback with the switched load against the static load (analysis 11 method).

    Linear part (gain and delay, fitted as a * v + b * dv/dt + c) is split from the rest; the residual at the end of
    each track phase is the settling within half a clock."""
    t, tr = w["t"], ref["t"]
    t0 = 4e-6
    k = np.arange(math.ceil(t0 / TCLK), math.floor(t[-1] / TCLK))
    ts = k * TCLK + TCLK / 2 - 0.15e-9
    held = np.interp(ts, t, w["qp" + ch] - w["qn" + ch])
    href = np.interp(ts, tr, ref["qp" + ch] - ref["qn" + ch])
    err = (held - href) / LSB
    A = np.column_stack([href, np.gradient(href, ts), np.ones_like(ts)])
    coef, *_ = np.linalg.lstsq(A, held - href, rcond=None)
    resid = (held - href - A @ coef) / LSB
    m = t >= t0
    d = w["pinp" + ch] - w["pinn" + ch]
    cm = (w["pinp" + ch] + w["pinn" + ch]) / 2
    pd = d[m] - np.interp(t[m], tr, ref["pinp" + ch] - ref["pinn" + ch])
    pc = cm[m] - np.interp(t[m], tr, (ref["pinp" + ch] + ref["pinn" + ch]) / 2)
    res_d, res_c = np.interp(ts, t[m], pd), np.interp(ts, t[m], pc)
    out = {"ch": ch, "hold": hold, "ron_ohm": ron, "f_hz": freq,
           "err_lsb_max": float(np.max(np.abs(err))), "err_lsb_rms": float(np.sqrt(np.mean(err ** 2))),
           "lin_gain_err_db": float(20 * math.log10(abs(1 + coef[0]))), "lin_delay_ps": float(-coef[1] * 1e12),
           "nonlin_resid_lsb_max": float(np.max(np.abs(resid))),
           "kick_diff_mv_max": float(np.max(np.abs(pd)) * 1e3), "kick_cm_mv_max": float(np.max(np.abs(pc)) * 1e3),
           "resid_diff_lsb_max": float(np.max(np.abs(res_d)) / LSB), "resid_cm_mv_max": float(np.max(np.abs(res_c)) * 1e3),
           "cm_mean_v": float(np.mean(cm[m])), "pin_min_v": float(min(w["pinp" + ch][m].min(), w["pinn" + ch][m].min())),
           "pin_max_v": float(max(w["pinp" + ch][m].max(), w["pinn" + ch][m].max()))}
    vn = "vcm" if "vcm" in w else "vcm" + ch
    if vn in w:
        out["vcm_ripple_uv_pp"] = float(np.ptp(w[vn][m]) * 1e6)
    if window:
        w0 = ts[len(ts) // 2] - TCLK * 1.5
        mw = (t >= w0) & (t <= w0 + 3 * TCLK)
        out["window"] = {"t_ns": ((t[mw] - w0) * 1e9).round(4).tolist(), "pin_diff_v": d[mw].round(6).tolist(),
                         "pin_cm_v": cm[mw].round(6).tolist(),
                         "ref_diff_v": np.interp(t[mw], tr, ref["pinp" + ch] - ref["pinn" + ch]).round(6).tolist(),
                         "track_edges_ns": [float((x - w0) * 1e9) for x in ts if w0 <= x <= w0 + 3 * TCLK]}
    return out


def swing(w3, w1, ch):
    """3x full-scale overdrive (where the chain clips) and full scale (op-amp and pin range)."""
    m = w3["t"] >= 30e-6
    d = (w3["pinp" + ch] - w3["pinn" + ch])[m]
    m2 = w1["t"] >= 30e-6
    outs = np.concatenate([w1["op" + ch][m2], w1["on" + ch][m2]])
    pins = np.concatenate([w1["pinp" + ch][m2], w1["pinn" + ch][m2]])
    return {"clip_diff_peak_v": float(np.max(np.abs(d))),
            "clip_pin_max_v": float(max(w3["pinp" + ch][m].max(), w3["pinn" + ch][m].max())),
            "clip_pin_min_v": float(min(w3["pinp" + ch][m].min(), w3["pinn" + ch][m].min())),
            "fs_diff_peak_v": float(np.max(np.abs((w1["pinp" + ch] - w1["pinn" + ch])[m2]))),
            "fs_out_min_v": float(outs.min()), "fs_out_max_v": float(outs.max()),
            "fs_pin_min_v": float(pins.min()), "fs_pin_max_v": float(pins.max())}


# ===================================================================================================== numbers stage
def adc_noise(snr_dbfs, span=SPAN, fs=FS):
    vfs, vn, dens = N.noise_from_snr(span, snr_dbfs, fs)
    return {"snr_dbfs": snr_dbfs, "vfs_rms_v": vfs, "noise_rms_uv": vn * 1e6, "density_nv_rthz": dens * 1e9,
            "band_uv": dens * math.sqrt(BAND_HZ) * 1e6}


def dyn_range(fe_nyq_uv, fe_band_uv, adc):
    tot = math.hypot(fe_nyq_uv, adc["noise_rms_uv"])
    tot_b = math.hypot(fe_band_uv, adc["band_uv"])
    return {"fe_nyq_uv": fe_nyq_uv, "fe_band_uv": fe_band_uv, "total_nyq_uv": tot, "total_band_uv": tot_b,
            "dr_nyq_db": 20 * math.log10(adc["vfs_rms_v"] / (tot * 1e-6)),
            "dr_band_db": 20 * math.log10(adc["vfs_rms_v"] / (tot_b * 1e-6))}


def targets():
    sys.path.insert(0, str(ROOT / "tools"))
    import targets as T
    ts = T.load("default")
    p = T.params(ts)
    return {k: p[k]["value"] for k in ("sample_rate_hz", "chirp_duration_s", "chirp_bandwidth_hz", "freq_min_ghz",
                                       "freq_max_ghz")}, {k: p[k]["status"] for k in p}


def derive(raw):
    d = {"source": "analysis/16_adc_2rx/adc_input.py (LTspice stage: sim/adc_input_sim.json)",
         "raw": RAW.name, "ltspice_runs": raw["ltspice_runs"], "assumptions": {
             "ron_ohm": RON, "ron_sweep_ohm": [50.0, 200.0], "hold": "keep (best) and reset (worst)",
             "mixer_source_ohm": RS, "f_tone_hz": F_TONE, "f_swing_hz": F_SWING,
             "not_modelled": "mixer and RF-chain noise (rf-01); charge injection; U45 die and package coupling"},
         "datasheet": {"ad9238": AD9238, "ltc2292": LTC2292, "fig8": FIG8, "shared_ref": SHARED_REF,
                       "vcm_range": VCM_RANGE, "fig33": FIG33, "ib": IB_A}}
    C = raw["cases"]
    # ---------------- VCM bias (proposal) and its 3V0 current
    i_div = v(AD9238, "avdd_v") / (R_TOP + R_BOT) * 1e3
    d["vcm_bias"] = {
        "proposal": "one 1 k / 1 k divider from 3V0 per channel, on /ADC_VCMA and /ADC_VCMB, each node keeping "
                    "today's decoupling (C216 2.2 uF, C219 100 nF, C63 100 nF on /ADC_VCMA; C31 2.2 uF, C30 100 nF, "
                    "C41 100 nF on /ADC_VCMB), as the 1-RX R990/R991 with C30, C31, C41. A proposal: values and "
                    "refdes are par-16's, the choice is the user's.",
        "scheme": "per_channel", "count": 2, "r_top_ohm": R_TOP, "r_bot_ohm": R_BOT,
        "decoupling": {"/ADC_VCMA": ["C216 2.2u", "C219 100n", "C63 100n"],
                       "/ADC_VCMB": ["C31 2.2u", "C30 100n", "C41 100n"]},
        "i_3v0_ma": {"per_channel": 2 * i_div, "shared": i_div,
                     "per_channel_avdd_3v3": 2 * 3.3 / (R_TOP + R_BOT) * 1e3},
        "i_3v0_sim_ma": {k: C[k]["op"]["i_3v0_ma"] for k in ("ad9238", "shared", "ad9238_33")},
        "corner_hz": {"per_channel": 1 / (2 * math.pi * (R_TOP * R_BOT / (R_TOP + R_BOT)) * 2.4e-6),
                      "shared": 1 / (2 * math.pi * (R_TOP * R_BOT / (R_TOP + R_BOT)) * 4.8e-6)},
        "why": "per channel: the two inputs keep separate bias nodes as today (VCMA, VCMB), so nothing couples the "
               "channels through the bias; the shared divider saves one divider and 1.5 mA but joins the nodes. "
               "In the model both give the same settling, common mode and noise (see cases), so the choice rests on "
               "isolation against 1.5 mA and two 0402s.",
        "src": [list(VCM_RANGE), list(FIG33)],
    }
    # ---------------- common mode, limits
    lim = {}
    for case in ("ad9238", "shared", "ad9238_33"):
        avdd = CASES[case]["avdd"]
        vref = v(AD9238, "vref_v")
        lim[case] = {"avdd_v": avdd, "vcm_min_v": vref / 2, "vcm_max_v": (avdd + vref) / 2,
                     "pin_absmax_v": avdd + 0.3, "pin_absmax_at_avdd_min_v": avdd * (1 - TOL_AVDD) + 0.3,
                     "pin_absmin_v": -0.3}
    lim["today"] = {"avdd_v": v(LTC2292, "vdd_v"), "vcm_min_v": v(LTC2292, "vcm_in_min_v"),
                    "vcm_max_v": v(LTC2292, "vcm_in_max_v"), "pin_absmax_v": v(LTC2292, "vdd_v") + 0.3,
                    "pin_absmax_at_avdd_min_v": v(LTC2292, "vdd_v") * (1 - TOL_AVDD) + 0.3, "pin_absmin_v": -0.3}
    d["limits"] = lim
    d["half_period_ns"] = 0.5e9 / FS
    d["half_lsb_uv"] = 0.5 * LSB * 1e6
    # ---------------- per case summary
    cases = {}
    for case, c in C.items():
        L = lim[case]
        st = c["settling"]
        main = [s for s in st if s["f_hz"] == F_TONE and s["ron_ohm"] == RON]
        s = {"label": c["label"],
             "op": c["op"],
             "pin_cm_v": {ch: c["op"][ch]["pin_cm"] for ch in CH},
             "cm_in_range": all(L["vcm_min_v"] <= c["op"][ch]["pin_cm"] <= L["vcm_max_v"] for ch in CH),
             "settle_resid_diff_lsb_max": max(x["resid_diff_lsb_max"] for x in main),
             "settle_err_lsb_max": max(x["err_lsb_max"] for x in main),
             "settle_nonlin_lsb_max": max(x["nonlin_resid_lsb_max"] for x in main),
             "kick_diff_mv_max": max(x["kick_diff_mv_max"] for x in main),
             "kick_cm_mv_max": max(x["kick_cm_mv_max"] for x in main),
             "resid_cm_mv_max": max(x["resid_cm_mv_max"] for x in main),
             "cm_mean_v": {x["ch"] + "_" + x["hold"]: x["cm_mean_v"] for x in main},
             "settle_by_hold": {h: {"resid_diff_lsb_max": max(x["resid_diff_lsb_max"] for x in main if x["hold"] == h),
                                    "nonlin_lsb_max": max(x["nonlin_resid_lsb_max"] for x in main if x["hold"] == h),
                                    "lin_gain_err_db": min(x["lin_gain_err_db"] for x in main if x["hold"] == h),
                                    "lin_delay_ps": max((x["lin_delay_ps"] for x in main if x["hold"] == h), key=abs)}
                                for h in ("keep", "reset")},
             # the judgement of analysis 11: what is left after the linear (gain and delay) fit, against 1/2 LSB.
             # The linear part is a fixed gain and delay, the same on both channels; it does not reduce the range.
             "settled_half_lsb": all(x["nonlin_resid_lsb_max"] <= 0.5 for x in main),
             "noise": {ch: {k: c["noise"][ch][k] for k in ("rms_to_20MHz_uv", "rms_in_1MHz_uv", "rms_to_100MHz_uv")}
                       for ch in CH},
             "gain_db_at": {ch: {str(int(x)): float(np.interp(math.log10(x), np.log10(c["ac"]["f_hz"]),
                                                              c["ac"][ch]["gain_db"])) for x in (1e4, 2e5, 1e6, 2e7)}
                            for ch in CH},
             # -300 dB is the floor of the ratio: no coupling path between the channels in the model (the bias
             # node carries no signal current: the op-amp + inputs only draw bias current). Real paths (U45's own
             # die and package, the ADC) are outside the model; the ADC's is the datasheet crosstalk in "spurs".
             "xt_model_db_max_to_1MHz": float(max(y for f, y in zip(c["xt"]["f_hz"], c["xt"]["b_over_a_db"])
                                                  if f <= BAND_HZ)),
             "ron_sweep": [{"ch": x["ch"], "ron_ohm": x["ron_ohm"], "resid_diff_lsb_max": x["resid_diff_lsb_max"],
                            "err_lsb_max": x["err_lsb_max"]} for x in st if x["ron_ohm"] != RON],
             "at_200k": [{"ch": x["ch"], "err_lsb_max": x["err_lsb_max"], "resid_diff_lsb_max": x["resid_diff_lsb_max"]}
                         for x in st if x["f_hz"] == F_SWING]}
        if "swing" in c:
            sw = c["swing"]
            s["swing"] = sw
            pmax = max(sw[ch]["clip_pin_max_v"] for ch in CH)
            pmin = min(sw[ch]["clip_pin_min_v"] for ch in CH)
            s["clip"] = {"pin_max_v": pmax, "pin_min_v": pmin, "diff_peak_v": max(sw[ch]["clip_diff_peak_v"] for ch in CH),
                         "over_fs_db": 20 * math.log10(max(sw[ch]["clip_diff_peak_v"] for ch in CH) / (SPAN / 2)),
                         "margin_hi_v": L["pin_absmax_v"] - pmax, "margin_hi_at_avdd_min_v": L["pin_absmax_at_avdd_min_v"] - pmax,
                         "margin_lo_v": pmin - L["pin_absmin_v"],
                         "fs_pin_min_v": min(sw[ch]["fs_pin_min_v"] for ch in CH),
                         "fs_pin_max_v": max(sw[ch]["fs_pin_max_v"] for ch in CH),
                         "fs_out_min_v": min(sw[ch]["fs_out_min_v"] for ch in CH),
                         "fs_out_max_v": max(sw[ch]["fs_out_max_v"] for ch in CH)}
            s["clip"]["within_absmax"] = s["clip"]["margin_hi_v"] >= 0 and s["clip"]["margin_lo_v"] >= 0
        cases[case] = s
    d["cases"] = cases
    # ---------------- dynamic range (analysis 11 method), before and after decimation by 20
    ad_dbfs = v(AD9238, "snr_dbc") - v(AD9238, "ain_dbfs")
    ltc_dbfs = v(LTC2292, "snr_dbc") - v(LTC2292, "ain_dbfs")
    ltc_a11 = v(LTC2292, "snr_dbc")    # analysis 11 and the temporary deck took 71.4 dB as dBFS
    adcs = {"ad9238": adc_noise(ad_dbfs), "ltc2292": adc_noise(ltc_dbfs), "ltc2292_as_a11": adc_noise(ltc_a11)}
    fe = {case: {"nyq": max(C[case]["noise"][ch]["rms_to_20MHz_uv"] for ch in CH),
                 "band": max(C[case]["noise"][ch]["rms_in_1MHz_uv"] for ch in CH)} for case in C}
    dr = {"decimation": DECIM, "band_hz": BAND_HZ, "decim_gain_db": 10 * math.log10(DECIM),
          "snr_dbfs": {"ad9238": ad_dbfs, "ltc2292": ltc_dbfs, "ltc2292_as_a11": ltc_a11},
          "snr_note": ("both datasheets give SNR relative to the signal (adi-ad9238-datasheet p.15; "
                       "adi-ltc2293-2292-2291-datasheet p.15) at -0.5 and -1 dBFS, so referred to full scale they are "
                       "%.1f and %.1f dBFS. Analysis 11 and the temporary deck took the LTC2292's 71.4 dB as dBFS, "
                       "which understates it by 1 dB; both readings are shown." % (ad_dbfs, ltc_dbfs)),
          "adc": adcs, "front_end_uv": fe}
    dr["ad9238"] = {case: dyn_range(fe[case]["nyq"], fe[case]["band"], adcs["ad9238"])
                    for case in ("ad9238", "shared", "ad9238_33")}
    dr["ltc2292"] = dyn_range(fe["today"]["nyq"], fe["today"]["band"], adcs["ltc2292"])
    dr["ltc2292_as_a11"] = dyn_range(fe["today"]["nyq"], fe["today"]["band"], adcs["ltc2292_as_a11"])
    a, lt, l11 = dr["ad9238"]["ad9238"], dr["ltc2292"], dr["ltc2292_as_a11"]
    dr["loss_db"] = {"nyq": lt["dr_nyq_db"] - a["dr_nyq_db"], "band": lt["dr_band_db"] - a["dr_band_db"],
                     "nyq_as_a11": l11["dr_nyq_db"] - a["dr_nyq_db"], "band_as_a11": l11["dr_band_db"] - a["dr_band_db"]}
    # the temporary deck's +0.18 dB, reproduced from its inputs (analysis 11 rx1 front end, LTC 71.4 as dBFS)
    a11 = json.loads((A11 / "sim" / "adc_input.json").read_text())["cases"]["rx1"]["noise"]
    t_ad = dyn_range(a11["rms_to_20MHz_uv"], a11["rms_in_1MHz_uv"], adcs["ad9238"])
    t_lt = dyn_range(a11["rms_to_20MHz_uv"], a11["rms_in_1MHz_uv"], adcs["ltc2292_as_a11"])
    dr["temp_deck_repro"] = {"band_loss_db": t_lt["dr_band_db"] - t_ad["dr_band_db"],
                             "nyq_loss_db": t_lt["dr_nyq_db"] - t_ad["dr_nyq_db"],
                             "inputs": "analysis/11_board_1rx/sim/adc_input.json rx1 front end, LTC2292 71.4 dBFS"}
    d["dynamic_range"] = dr
    # ---------------- SFDR and crosstalk in context
    tv, tstat = targets()
    n_fft = int(round(tv["sample_rate_hz"] * tv["chirp_duration_s"]))
    pg = 10 * math.log10(n_fft / 2)
    slope = tv["chirp_bandwidth_hz"] / tv["chirp_duration_s"]
    hz_per_m = 2 * slope / 299792458.0
    lam = 299792458.0 / ((tv["freq_min_ghz"] + tv["freq_max_ghz"]) / 2 * 1e9)
    sp = {"ad9238": {"sfdr_dbfs": v(AD9238, "sfdr_dbc") - v(AD9238, "ain_dbfs"), "xt_db": v(AD9238, "crosstalk_db")},
          "ltc2292": {"sfdr_dbfs": v(LTC2292, "sfdr_dbfs"), "xt_db": v(LTC2292, "crosstalk_db")}}
    for k, x in sp.items():
        floor = -(dr["ad9238"]["ad9238"]["dr_band_db"] if k == "ad9238" else dr["ltc2292"]["dr_band_db"]) - pg
        x["per_bin_floor_dbfs"] = floor
        x["ghost_dbfs"] = -x["sfdr_dbfs"]
        x["ghost_above_floor_db"] = -x["sfdr_dbfs"] - floor
        eps = 10 ** (x["xt_db"] / 20)
        x["phase_err_deg"] = math.degrees(math.atan(eps))
        x["angle_err_deg"] = {"0": math.degrees(math.atan(eps) / math.pi),
                              "60": math.degrees(math.atan(eps) / (math.pi * math.cos(math.radians(60))))}
    d["spurs"] = {
        "targets": tv, "target_status": {k: tstat[k] for k in tv}, "n_fft": n_fft, "fft_gain_db": pg,
        "beat_hz_per_m": hz_per_m, "lambda_m": lam,
        "ghost_band": {"h2_max_range_m": BAND_HZ / 2 / hz_per_m, "h3_max_range_m": BAND_HZ / 3 / hz_per_m},
        "ad9238": sp["ad9238"], "ltc2292": sp["ltc2292"],
        "ghost_delta_db": sp["ad9238"]["ghost_dbfs"] - sp["ltc2292"]["ghost_dbfs"],
        "assumptions": ("FFT of one chirp after decimation (N = sample_rate x chirp_duration, both target values), no "
                        "window loss; ghost = the 2nd or 3rd harmonic of a near-full-scale beat tone at 2x or 3x its "
                        "range, at the datasheet SFDR; angle error for two RX antennas lambda/2 apart (an assumption: "
                        "the spacing is not set) and equal channel amplitudes, worst-case coupling phase: "
                        "phase error atan(10^(xt/20)), angle error = phase error / (pi cos theta)"),
        "shared_ref": list(SHARED_REF),
        "shared_ref_low": ("SHARED_REF to AGND (independent references, each channel's REFT/REFB decoupled on its own, "
                           "as step 3's scratch placement does) for the isolation p.19 names; gain mismatch "
                           "(+-0.05 %% FSR matched, p.4) is a fixed amplitude error the angle calibration removes, "
                           "crosstalk is not. Datasheet crosstalk %g dB is not stated per SHARED_REF setting."
                           % v(AD9238, "crosstalk_db")),
        "src": {"sfdr_ad9238": src(AD9238, "sfdr_dbc"), "sfdr_ltc2292": src(LTC2292, "sfdr_dbfs"),
                "xt_ad9238": src(AD9238, "crosstalk_db"), "xt_ltc2292": src(LTC2292, "crosstalk_db"),
                "fig8": list(FIG8)},
    }
    d["checks"] = hand_checks(raw)
    d["verdict"] = verdict(d)
    return d


def hand_checks(raw):
    out = []
    for case, c in raw["cases"].items():
        hand_mid = 20 * math.log10(10 * 1000 / (1000 + RS))
        f = c["ac"]["f_hz"]
        fhp = 1 / (2 * math.pi * (1000 + RS) * 10e-9)
        for ch in CH:
            g = c["ac"][ch]["gain_db"]
            mid = float(np.interp(math.log10(2e5), np.log10(f), g))
            out.append(("%s ch %s midband gain %.2f dB vs hand %.2f dB" % (case, ch, mid, hand_mid),
                        abs(mid - hand_mid) < 0.5))
            gmax = max(g)
            flo = min(x for x, y in zip(f, g) if y >= gmax - 3)
            out.append(("%s ch %s low -3 dB %.0f Hz vs R-C corner %.0f Hz" % (case, ch, flo, fhp), 0.7 < flo / fhp < 1.4))
            op = c["op"][ch]
            hand_cm = op["vcm"] + IB_A[0] * 10e3
            out.append(("%s ch %s DC pin CM %.4f V vs hand %.4f V (bias + IB x 10 k)" % (case, ch, op["pin_cm"], hand_cm),
                        abs(op["pin_cm"] - hand_cm) < 0.01))
            bias = CASES[case]["bias"]
            if bias == "ltc":
                hv = N.v(N.LTC2292, "vcm_v")
            elif bias == "sep":
                hv = CASES[case]["avdd"] / 2 - 2 * IB_A[0] * (R_TOP * R_BOT / (R_TOP + R_BOT))
            else:
                hv = CASES[case]["avdd"] / 2 - 4 * IB_A[0] * (R_TOP * R_BOT / (R_TOP + R_BOT))
            out.append(("%s ch %s bias node %.4f V vs hand %.4f V" % (case, ch, op["vcm"], hv), abs(op["vcm"] - hv) < 0.003))
        if CASES[case]["bias"] != "ltc":
            n = 1 if CASES[case]["bias"] == "shared" else 2
            hi = n * CASES[case]["avdd"] / (R_TOP + R_BOT) * 1e3
            out.append(("%s divider current %.3f mA vs hand %.3f mA" % (case, c["op"]["i_3v0_ma"], hi),
                        abs(c["op"]["i_3v0_ma"] - hi) < 0.05))
        # channels are identical: same settling within 0.05 LSB
        for hold in ("keep", "reset"):
            r = {x["ch"]: x["resid_diff_lsb_max"] for x in c["settling"]
                 if x["hold"] == hold and x["ron_ohm"] == RON and x["f_hz"] == F_TONE}
            out.append(("%s %s channels a/b settle alike (%.3f / %.3f LSB)" % (case, hold, r["a"], r["b"]),
                        abs(r["a"] - r["b"]) < 0.05))
    # cross-check: one channel of the two-channel model equals analysis 11's single-channel runs (the same network;
    # analysis 11 "today" is this board, its "rx1" the AD9237 load, which is the AD9238 load per pin)
    a11 = json.loads((A11 / "sim" / "adc_input.json").read_text())["cases"]
    for mine, theirs in (("today", "today"), ("ad9238", "rx1")):
        for hold in ("keep", "reset"):
            x = next(s for s in raw["cases"][mine]["settling"]
                     if s["ch"] == "a" and s["hold"] == hold and s["ron_ohm"] == RON and s["f_hz"] == F_TONE)
            y = next(s for s in a11[theirs]["settling"] if s["hold"] == hold and s["ron_ohm"] == RON
                     and s["f_hz"] == F_TONE)
            out.append(("%s %s residual %.3f LSB vs analysis 11 %s %.3f LSB" % (
                mine, hold, x["resid_diff_lsb_max"], theirs, y["resid_diff_lsb_max"]),
                abs(x["resid_diff_lsb_max"] - y["resid_diff_lsb_max"]) < 0.02))
        n1 = raw["cases"][mine]["noise"]["a"]["rms_to_20MHz_uv"]
        n2 = a11[theirs]["noise"]["rms_to_20MHz_uv"]
        out.append(("%s noise %.2f uV vs analysis 11 %s %.2f uV" % (mine, n1, theirs, n2), abs(n1 - n2) < 0.5))
    return [{"what": w, "ok": ok} for w, ok in out]


def verdict(d):
    a = d["cases"]["ad9238"]
    t = d["cases"]["today"]
    return {
        "settles_half_period": a["settled_half_lsb"],
        "settle_basis": "after the linear (gain and delay) fit, worst of keep and reset, against 1/2 LSB (analysis 11)",
        "settle_nonlin_lsb": {"ad9238": a["settle_nonlin_lsb_max"], "today": t["settle_nonlin_lsb_max"]},
        "settle_keep_total_lsb": {"ad9238": a["settle_by_hold"]["keep"]["resid_diff_lsb_max"],
                                  "today": t["settle_by_hold"]["keep"]["resid_diff_lsb_max"]},
        "cm_ok": a["cm_in_range"] and d["cases"]["shared"]["cm_in_range"] and d["cases"]["ad9238_33"]["cm_in_range"],
        "clip_within_absmax": {k: d["cases"][k]["clip"]["within_absmax"] for k in ("today", "ad9238", "ad9238_33")},
        "dr_loss_db": d["dynamic_range"]["loss_db"],
        "temp_deck_band_loss_db": d["dynamic_range"]["temp_deck_repro"]["band_loss_db"],
    }


def show(d):
    print("VCM bias (proposal): %s" % d["vcm_bias"]["proposal"])
    print("  3V0 current: per channel %.2f mA, shared %.2f mA (sim %s)" % (
        d["vcm_bias"]["i_3v0_ma"]["per_channel"], d["vcm_bias"]["i_3v0_ma"]["shared"],
        {k: round(x, 3) for k, x in d["vcm_bias"]["i_3v0_sim_ma"].items()}))
    for case, s in d["cases"].items():
        L = d["limits"][case]
        print("== %s (%s)" % (case, s["label"]))
        print("  pin CM a/b %.4f / %.4f V (range %.2f to %.2f V); settle residual %.3f LSB at %.1f ns; err max %.3f LSB; "
              "kick diff %.1f mV cm %.1f mV" % (s["pin_cm_v"]["a"], s["pin_cm_v"]["b"], L["vcm_min_v"], L["vcm_max_v"],
                                                s["settle_resid_diff_lsb_max"], d["half_period_ns"],
                                                s["settle_err_lsb_max"], s["kick_diff_mv_max"], s["kick_cm_mv_max"]))
        for h, x in s["settle_by_hold"].items():
            print("  %-5s: total %.3f LSB = linear (gain %+.4f dB, delay %.0f ps) + rest %.3f LSB (target 0.5)" % (
                h, x["resid_diff_lsb_max"], x["lin_gain_err_db"], x["lin_delay_ps"], x["nonlin_lsb_max"]))
        print("  noise a: %.1f uV to 20 MHz, %.1f uV in 1 MHz; model crosstalk b/a to 1 MHz %.1f dB" % (
            s["noise"]["a"]["rms_to_20MHz_uv"], s["noise"]["a"]["rms_in_1MHz_uv"], s["xt_model_db_max_to_1MHz"]))
        for r in s["ron_sweep"]:
            print("  Ron %g ch %s: residual %.3f LSB" % (r["ron_ohm"], r["ch"], r["resid_diff_lsb_max"]))
        if "clip" in s:
            c = s["clip"]
            print("  clip: pins %.3f..%.3f V (abs max %.2f, %.2f at AVDD -2 %%), margin hi %.3f / %.3f V; fs pins "
                  "%.3f..%.3f V" % (c["pin_min_v"], c["pin_max_v"], L["pin_absmax_v"], L["pin_absmax_at_avdd_min_v"],
                                    c["margin_hi_v"], c["margin_hi_at_avdd_min_v"], c["fs_pin_min_v"], c["fs_pin_max_v"]))
    dr = d["dynamic_range"]
    print("SNR dBFS: AD9238 %.1f, LTC2292 %.1f (as analysis 11: %.1f)" % (
        dr["snr_dbfs"]["ad9238"], dr["snr_dbfs"]["ltc2292"], dr["snr_dbfs"]["ltc2292_as_a11"]))
    for k in ("ltc2292", "ltc2292_as_a11"):
        print("  %s: DR %.2f dB (20 MHz), %.2f dB (1 MHz)" % (k, dr[k]["dr_nyq_db"], dr[k]["dr_band_db"]))
    for k, x in dr["ad9238"].items():
        print("  AD9238 %s: DR %.2f dB (20 MHz), %.2f dB (1 MHz)" % (k, x["dr_nyq_db"], x["dr_band_db"]))
    print("  loss vs LTC2292: %s; temporary deck repro %.2f dB" % (
        {k: round(x, 2) for k, x in dr["loss_db"].items()}, dr["temp_deck_repro"]["band_loss_db"]))
    sp = d["spurs"]
    for k in ("ad9238", "ltc2292"):
        x = sp[k]
        print("  %s: SFDR %.1f dBFS, ghost %.1f dB above the per-bin floor (%.1f dBFS); crosstalk %g dB: phase %.5f deg,"
              " angle %.5f deg at broadside" % (k, x["sfdr_dbfs"], x["ghost_above_floor_db"], x["per_bin_floor_dbfs"],
                                                x["xt_db"], x["phase_err_deg"], x["angle_err_deg"]["0"]))
    for c in d["checks"]:
        print("CHECK %s %s" % ("PASS" if c["ok"] else "FAIL", c["what"]))


def figures(d, raw):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    BUILD.mkdir(exist_ok=True)
    cols = {"today": "#616161", "ad9238": "#1565c0", "shared": "#2e7d32", "ad9238_33": "#b26a00"}
    fig, axs = plt.subplots(1, 2, figsize=(12.4, 4.4))
    for case in ("today", "ad9238"):
        w = next(x for x in raw["cases"][case]["settling"] if "window" in x)["window"]
        axs[0].plot(w["t_ns"], np.array(w["pin_diff_v"]) - np.array(w["ref_diff_v"]), color=cols[case],
                    label=raw["cases"][case]["label"])
        for e in w["track_edges_ns"]:
            axs[0].axvline(e, color="#bbbbbb", lw=0.8, ls=":")
    axs[0].axhspan(-LSB / 2, LSB / 2, color="#c8e6c9", alpha=0.6, label="+-1/2 LSB")
    axs[0].set_xlabel("time (ns); dotted: end of each track phase (sample)")
    axs[0].set_ylabel("pin differential minus static load (V)")
    axs[0].set_title("Kickback and settling, channel A, reset hold (worst case)", fontsize=10)
    axs[0].legend(fontsize=7.5)
    for case in ("today", "ad9238"):
        n = raw["cases"][case]["noise"]["a"]
        axs[1].loglog(n["f_hz"], n["onoise_nv"], color=cols[case], label=raw["cases"][case]["label"])
    for k, x in d["dynamic_range"]["adc"].items():
        if k != "ltc2292_as_a11":
            axs[1].axhline(x["density_nv_rthz"], ls="--", color=cols["today" if k == "ltc2292" else "ad9238"], lw=1,
                           label="%s ADC noise density (%.1f dBFS SNR)" % (k.upper(), x["snr_dbfs"]))
    axs[1].set_xlabel("frequency (Hz)")
    axs[1].set_ylabel("noise at the pins (nV/rtHz)")
    axs[1].set_title("U45 stage noise at the ADC pins against the ADC's own", fontsize=10)
    axs[1].set_xlim(1e3, 1e8)
    axs[1].legend(fontsize=7)
    axs[1].grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(BUILD / "adc_input_settling_noise.png", dpi=200)
    plt.close(fig)
    print("wrote %s" % (BUILD / "adc_input_settling_noise.png").relative_to(ROOT))


def main() -> int:
    if "--sim" in sys.argv:
        return sim_stage()
    raw = json.loads(RAW.read_text())
    d = derive(raw)
    OUT.write_text(json.dumps(d, indent=1, sort_keys=True) + "\n")
    show(d)
    print("wrote %s" % OUT.relative_to(ROOT))
    if "--figures" in sys.argv:
        figures(d, raw)
    if "--check" in sys.argv:
        bad = [c["what"] for c in d["checks"] if not c["ok"]]
        assert not bad, bad
        import yaml
        ids = {e["id"] for e in yaml.safe_load(open(ROOT / "datasheets" / "manifest.yaml"))["entries"]}
        for tab in (AD9238, LTC2292):
            for k, x in tab.items():
                assert x[1] == "board" or (x[1] in ids and isinstance(x[2], int) and x[2] > 0 and x[3]), k
        for x in (FIG8, SHARED_REF, VCM_RANGE, FIG33, IB_A[1:]):
            sid, page = (x[0], x[1]) if isinstance(x[1], int) else (x[1], x[2])
            assert sid in ids and isinstance(page, int), x
        print("adc_input: check ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
