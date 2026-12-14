"""par-16 step 3: supply noise and the 3V8 buck ripple spur at the AD9238 (U8) AVDD, RT9013-30 (U39) against the LP5907-3.0.

Datasheet values only. Every number below carries its source; graph readings say so and give the reading method.

Corrected 2026-12-02 (the user): U17-U19 on both schematics are LMR51420YFDDCR, the 1.1 MHz FPWM variant
(kicad/power.kicad_sch, kicad-1rx/power.kicad_sch, docs/par-03-choices.md row lmr). The first run of this step
(commit 4dcc0b9) also carried a 500 kHz case; it is dropped: no 500 kHz part is fitted.

AD9238 (adi-ad9238-datasheet, Rev. D):
  PSRR       Table 1 p.4, "POWER SUPPLIES, PSRR", +-0.01 % FSR, test level V (typical only), Full temperature, all
             speed grades. Definition p.15 ("Power Supply Rejection"): the maximum change in FULL SCALE from the supply
             at its minimum limit to its maximum limit (AVDD 2.7 to 3.6 V, Table 1). It is a DC gain sensitivity.
             The datasheet gives no AC (frequency) PSRR, no curve among Figures 5-28 (p.10-13), and no additive
             (offset or noise) rejection. So the supply-to-input-referred transfer at the noise and ripple frequencies
             is NOT given, and the broadband-noise criterion cannot be settled from the datasheet (the user,
             2026-12-02: recorded as unresolved, not a stop; settled by the lay-03 bring-up measurement below).
             This script reports:
               (1) the multiplicative path the datasheet does give, k = 0.01 % / 0.9 V, applied at DC only;
               (2) the no-rejection bound (supply voltage 1:1 at the input, 0 dB ADC rejection credited), which is not
                   a datasheet value but the case with nothing assumed about the ADC; and
               (3) the ADC rejection each LDO would need to meet the criterion.
  Noise      Table 1 p.4, input-referred noise 0.27 LSB rms at 2.0 V span, 25 C (test level V). LSB = 2 V / 4096.
  SFDR       Table 2 p.5, 86.0 dBc at fIN 2.4 MHz, 25 C, AIN -0.5 dBFS (AD9238-65): a spur must be below
             -0.5 - 86.0 = -86.5 dBFS. Full scale 2 V p-p differential = 1 V peak.
  Criterion (par-16 step 3): broadband supply noise at least 20 dB below the ADC noise; any spur below the SFDR.

Buck U18 (/3V8), LMR51420YFDDCR, ti-lmr51420-datasheet SLUSEF6C:
  fsw        p.5 fSW2(CCM), 1.1-MHz trim option: 0.95 min, 1.1 typ, 1.25 max MHz. All three are evaluated; 0.95 MHz
             lies inside the 1 MHz band after the firmware's decimation by 20 with no aliasing needed.
  dIL        eq. 10 (p.18) as analysis/12_rail_loads/loads.py: Vout 3.809 V (R/F divider, 0.6 V Vfb), VIN 12 V,
             L 33 uH less 20 % (26.4 uH). Checked against analysis/12_rail_loads/sim/loads.json at 1.1 MHz.
  ripple     eq. 13 (p.18): dV = dIL / (8 fsw COUT), COUT = the 8 x 10 uF 0805 (CL21A106KAYNNNE) on /3V8 in the 2-RX
             netlist, 80 uF nominal. Not included, for lack of datasheet values on file: DC-bias derating at 3.8 V and
             ESR (eq. 12); a sensitivity at 25 % of nominal C and the ESR that would break the limit are reported,
             labelled as such.
  spectrum   Fundamental: the bound for any waveform within +-dV/2, (4 / pi) x dV / 2 peak (no waveform assumed).
             Harmonics n >= 2: eq. 13's own model (triangular inductor current, duty D = Vout / VIN, into an ideal C):
             I_n = dIL |sin(n pi D)| / (n^2 pi^2 D (1 - D)) peak, V_n = I_n / (2 pi n fsw C). With an ESR R the term
             becomes I_n sqrt(R^2 + (1 / (2 pi n fsw C))^2).
  alias      The firmware decimates 40 MSPS by 20 (2 MSPS, 1 MHz band; analysis/11_board_1rx/data_path.py, 21-tap FIR).
             A supply tone is additive at the ADC, so the analog IF filter does not act on it; it folds to
             |f - k x 2 MHz| unless the FIR rejects it. The FIR's rejection is not evaluated here (coefficients in the
             firmware repo): 0 dB is credited.

U39 options:
  RT9013-30 (richtek-rt9013-datasheet DS9013-10): noise 30 uVrms, VOUT 1.5 V, COUT 1 uF, IOUT 0 mA, bandwidth not
             stated (p.3); PSRR -50 dB at 10 kHz, 100 mA (p.4). The p.7 PSRR graph (VIN 2.5 to 2.6 V, RT9013-15,
             10 Hz to 1 MHz, ILOAD 10/100/300 mA) read by pixel colour on a 600 dpi render (axes calibrated on the 10 Hz
             and 1 MHz gridlines and the +20 / -70 dB gridlines; reading error about +-1.5 dB): 300 mA -9.8 dB at
             0.95 MHz, -9.5 dB at 1 MHz (still rising at the graph edge); 100 mA -21.6 dB at 0.95 MHz with its
             resonance peak -2.9 dB at 614 kHz; 10 mA peak -19.5 dB at 244 kHz. The peak moves up in frequency with
             load (244 kHz at 10 mA, 614 kHz at 100 mA, beyond 1 MHz at 300 mA), so at U39's 195 to 236 mA it can sit on
             the 0.95 to 1.25 MHz buck band; nothing is given above 1 MHz. Three rejection cases are reported:
             "curve" (the 300 mA curve at 0.95 to 1 MHz, -9.5 dB, the graph's last point, used for 1.1 and 1.25 MHz too),
             "peak" (the drawn resonance peak, -2.9 dB) and "none" (0 dB).
  LP5907-3.0 (ti-lp5907-datasheet SNVS798Q): noise 6.5 uVrms, 10 Hz to 100 kHz, 250 mA (p.5); PSRR 90/82/65/60 dB at
             100 Hz/1 kHz/10 kHz/100 kHz, 20 mA (p.5); Fig. 5-20 p.10 (VIN 3.7 V, VOUT 2.8 V, 20 to 250 mA, 10 Hz to
             10 MHz) read the same way on a 600 dpi render, the least rejection over all drawn curves (top-most curve
             pixel): 0.95 MHz -37.0, 1.1 MHz -35.6, 1.25 MHz -34.1, 2.2 MHz -24.9, 3.3 MHz -7.8 (the curves' resonance
             near 3 MHz), 4.4 MHz -11.7 dB.
  U39 carries 194.7 mA typ, 235.7 mA bound (analysis/16_adc_2rx/sim/power.json).
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LOADS = ROOT / "analysis/12_rail_loads/sim/loads.json"
POWER = ROOT / "analysis/16_adc_2rx/sim/power.json"
OUT = HERE / "sim/psrr.json"

# AD9238
SPAN_VPP = 2.0
LSB_V = SPAN_VPP / 4096
ADC_NOISE_LSB = 0.27                      # p.4
ADC_NOISE_V = ADC_NOISE_LSB * LSB_V
FS_PEAK_V = SPAN_VPP / 2
SFDR_DBC, AIN_DBFS = 86.0, -0.5           # p.5
SPUR_LIMIT_DBFS = AIN_DBFS - SFDR_DBC
SPUR_LIMIT_V = FS_PEAK_V * 10 ** (SPUR_LIMIT_DBFS / 20)
PSRR_FS_FRAC = 0.01e-2                    # p.4, change in full scale
AVDD_RANGE_V = 3.6 - 2.7                  # p.4
K_GAIN_PER_V = PSRR_FS_FRAC / AVDD_RANGE_V
NOISE_MARGIN_DB = 20.0

# Buck U18, LMR51420YFDDCR (ti-lmr51420-datasheet p.5, eq. 10 and 13 p.18)
BUCK = "LMR51420YFDDCR"
FSW = {"min": 0.95e6, "typ": 1.1e6, "max": 1.25e6}
VIN, VREF, DIV = 12.0, 0.6, (100.0, 18.7)        # analysis/12_rail_loads/loads.py
VOUT = VREF * (1 + DIV[0] / DIV[1])
L_H = 33e-6 * (1 - 0.20)
C_3V8_F = 8 * 10e-6
C_SENS = 0.25
HARMONICS = (2, 3, 4)

# Decimation (analysis/11_board_1rx/data_path.py: fir_compiler_0 Decimation_Rate 20, 40 MSPS)
FS_ADC, DECIM = 40e6, 20
FS_OUT = FS_ADC / DECIM
BAND_HZ = FS_OUT / 2

LDO = {
    "RT9013-30": {
        "noise_uVrms": 30.0,
        "noise_src": "richtek-rt9013-datasheet p.3: VOUT 1.5 V, COUT 1 uF, IOUT 0 mA, bandwidth not stated",
        "psrr_src": "richtek-rt9013-datasheet p.7 PSRR graph (VIN 2.5 to 2.6 V, RT9013-15, 10 Hz to 1 MHz), read; "
                    "p.4 -50 dB at 10 kHz, 100 mA",
        "psrr_readings_dB": {"300 mA": {"0.95 MHz": -9.8, "1 MHz": -9.5},
                             "100 mA": {"0.95 MHz": -21.6, "1 MHz": -22.2, "peak 614 kHz": -2.9},
                             "10 mA": {"0.95 MHz": -39.3, "1 MHz": -39.1, "peak 244 kHz": -19.5}},
        "psrr_note": "the resonance peak moves up with load (244 kHz at 10 mA, 614 kHz at 100 mA, beyond 1 MHz at "
                     "300 mA); at U39's 195 to 236 mA it can sit on the 0.95 to 1.25 MHz buck band; the graph ends at "
                     "1 MHz, nothing is given above it",
        # rejection credited at the fundamental per case; harmonics (>= 1.9 MHz) are off the graph: 0 dB
        "cases": {"curve": {f: -9.5 for f in FSW} | {"min": -9.8}, "peak": {f: -2.9 for f in FSW},
                  "none": {f: 0.0 for f in FSW}},
        "harmonic_psrr_dB": {n: 0.0 for n in HARMONICS},
        "harmonic_src": "above 1 MHz not given (graph ends at 1 MHz): 0 dB credited",
    },
    "LP5907-3.0": {
        "noise_uVrms": 6.5,
        "noise_src": "ti-lp5907-datasheet p.5: 10 Hz to 100 kHz, 250 mA",
        "psrr_src": "ti-lp5907-datasheet p.10 Fig. 5-20 (VIN 3.7 V, VOUT 2.8 V, 20 to 250 mA, 10 Hz to 10 MHz), "
                    "least rejection over the drawn curves, read",
        "psrr_readings_dB": {"0.95 MHz": -37.0, "1.1 MHz": -35.6, "1.25 MHz": -34.1, "2.2 MHz": -24.9,
                             "3.3 MHz": -7.8, "4.4 MHz": -11.7},
        "psrr_note": "the curves overlap within 2 dB near 1 MHz; the least rejection over all of them is used",
        "cases": {"curve": {"min": -37.0, "typ": -35.6, "max": -34.1}},
        # harmonics of 1.1 MHz typ; at fsw min/max the same readings are used (the curve is within a few dB)
        "harmonic_psrr_dB": {2: -24.9, 3: -7.8, 4: -11.7},
        "harmonic_src": "Fig. 5-20 at 2.2 / 3.3 / 4.4 MHz (harmonics of 1.1 MHz), read",
    },
}

BRINGUP = (
    "lay-03 bring-up measurement (2-RX, U39 = RT9013-30): with the ADC inputs terminated (U45 outputs at VCM, no IF "
    "signal), (1) the AVDD tone at the buck frequency (about 1.1 MHz, 0.95 to 1.25 MHz) and its harmonics on "
    "/fpga/adc/3V0 at U8, with a short ground spring on the probe; (2) the ADC output spectrum and noise floor, raw at "
    "40 MSPS and after the decimation by 20 (the 1.1 MHz tone folds to 0.9 MHz, 2.2 MHz to 0.2 MHz). Pass: no "
    "supply tone above -86.5 dBFS, and a noise floor no higher than in the LP5907 case (supply noise 20 dB below the "
    "ADC noise adds 0.04 dB; the RT9013's 30 uVrms with no ADC rejection would add 0.2 dB, so compare spectra, not "
    "a single rms figure). The LP5907 case is the same measurement with an LP5907-3.0 on U39. "
    "ADI can be asked for the AD9238 AVDD PSRR (AC, additive) before bring-up."
)


def db20(x):
    return 20 * math.log10(x)


def ripple_case(fsw):
    d = VOUT / VIN
    dil = VOUT * (VIN - VOUT) / (VIN * L_H * fsw)
    dv = dil / (8 * fsw * C_3V8_F)
    harm = {}
    for n in (1,) + HARMONICS:
        i_n = dil * abs(math.sin(n * math.pi * d)) / (n ** 2 * math.pi ** 2 * d * (1 - d))
        v_n = i_n / (2 * math.pi * n * fsw * C_3V8_F)
        harm[n] = {"f_MHz": n * fsw / 1e6, "I_pk_A": i_n, "V_ideal_C_uV_pk": v_n * 1e6,
                   "alias_MHz_after_decimation": alias(n * fsw) / 1e6}
    return {"fsw_MHz": fsw / 1e6, "duty": d, "dIL_pp_A": dil, "dV_pp_mV": dv * 1e3,
            "dV_pp_mV_at_25pct_C": dv / C_SENS * 1e3,
            "fundamental_bound_mV_peak": 4 / math.pi * dv / 2 * 1e3,
            "alias_MHz_after_decimation": alias(fsw) / 1e6, "in_decimated_band": fsw <= BAND_HZ,
            "harmonics": harm}


def alias(f):
    return abs(f - round(f / FS_OUT) * FS_OUT)


def spur(v_in_pk, rej_db):
    v = v_in_pk * 10 ** (rej_db / 20)
    dbfs = db20(v / FS_PEAK_V)
    return {"ldo_psrr_dB": rej_db, "avdd_uV_peak": v * 1e6, "dBFS_no_adc_rejection": dbfs,
            "pass": dbfs < SPUR_LIMIT_DBFS, "margin_dB": SPUR_LIMIT_DBFS - dbfs}


def compute(loads, power):
    r3v8 = loads["boards"]["2rx"]["3V8"]
    i_u39 = {k: power["budget"]["ad9238"][k]["u39_out_mA"] for k in ("typ", "max")}
    out = {
        "source": "analysis/20_adc_2rx_apply/psrr.py (par-16 step 3, corrected to the fitted 1.1 MHz buck)",
        "ad9238": {
            "psrr_table1": "+-0.01 % FSR, full-scale change over AVDD 2.7 to 3.6 V (adi-ad9238-datasheet p.4, def. p.15)",
            "ac_psrr_given": False,
            "gain_sensitivity_per_V": K_GAIN_PER_V,
            "noise_uVrms": ADC_NOISE_V * 1e6,
            "noise_limit_uVrms": ADC_NOISE_V * 1e6 / 10 ** (NOISE_MARGIN_DB / 20),
            "spur_limit_dBFS": SPUR_LIMIT_DBFS,
            "spur_limit_uV_peak": SPUR_LIMIT_V * 1e6,
        },
        "buck": {"part": BUCK, "refdes": "U18 (/3V8)", "fsw_MHz": {k: v / 1e6 for k, v in FSW.items()},
                 "fsw_src": "ti-lmr51420-datasheet p.5 fSW2(CCM), 1.1-MHz trim option",
                 "fitted_src": "kicad/power.kicad_sch, kicad-1rx/power.kicad_sch, docs/par-03-choices.md (lmr A)",
                 "vout_V": VOUT, "L_uH": L_H * 1e6, "C_uF": C_3V8_F * 1e6,
                 "loads_json_dIL_1p1MHz_A": r3v8["ripple_pp_a"]["1.1 MHz"]},
        "decimation": {"fs_adc_MSPS": FS_ADC / 1e6, "factor": DECIM, "band_MHz": BAND_HZ / 1e6,
                       "fir_rejection_credited_dB": 0.0,
                       "src": "analysis/11_board_1rx/data_path.py (fir_compiler_0 Decimation_Rate 20, 21 taps)"},
        "u39_load_mA": i_u39,
        "ripple_3v8": {k: ripple_case(f) for k, f in FSW.items()},
        "ldo": {},
    }

    # ESR that would bring each harmonic (no LDO, no ADC rejection) to the SFDR limit, typ fsw
    typ = out["ripple_3v8"]["typ"]
    esr = {}
    for n in HARMONICS:
        h = typ["harmonics"][n]
        xc = 1 / (2 * math.pi * n * FSW["typ"] * C_3V8_F)
        z = SPUR_LIMIT_V / h["I_pk_A"]
        esr[n] = math.sqrt(z ** 2 - xc ** 2) * 1e3 if z > xc else 0.0
    out["esr_limit_mohm_no_ldo_rejection"] = esr

    for ldo, p in LDO.items():
        noise_v = p["noise_uVrms"] * 1e-6
        res = {k: p[k] for k in ("noise_uVrms", "noise_src", "psrr_src", "psrr_note", "psrr_readings_dB",
                                 "harmonic_src")}
        res["noise_vs_adc_dB_no_rejection"] = db20(noise_v / ADC_NOISE_V)
        res["noise_pass_no_rejection"] = db20(noise_v / ADC_NOISE_V) <= -NOISE_MARGIN_DB
        res["adc_rejection_needed_noise_dB"] = max(0.0, db20(noise_v / ADC_NOISE_V) + NOISE_MARGIN_DB)
        res["noise_gain_path_dBc"] = db20(K_GAIN_PER_V * noise_v)
        res["noise_verdict"] = ("unresolved from the datasheet (no AD9238 AC PSRR); passes even with no ADC "
                                "rejection" if res["noise_pass_no_rejection"] else
                                "unresolved from the datasheet (no AD9238 AC PSRR); fails if the ADC rejects nothing")
        fund = {}
        for case, rej in p["cases"].items():
            fund[case] = {}
            for k in FSW:
                r = out["ripple_3v8"][k]
                v_in = r["fundamental_bound_mV_peak"] * 1e-3
                s = spur(v_in, rej[k])
                s["dBFS_at_25pct_C"] = db20(v_in / C_SENS * 10 ** (rej[k] / 20) / FS_PEAK_V)
                s["gain_path_dBc"] = db20(K_GAIN_PER_V * s["avdd_uV_peak"] * 1e-6 / 2)
                fund[case][k] = s
        res["spur_fundamental"] = fund
        res["spur_harmonics_typ"] = {
            n: spur(typ["harmonics"][n]["V_ideal_C_uV_pk"] * 1e-6, p["harmonic_psrr_dB"][n]) | {
                "f_MHz": typ["harmonics"][n]["f_MHz"],
                "alias_MHz": typ["harmonics"][n]["alias_MHz_after_decimation"]}
            for n in HARMONICS}
        out["ldo"][ldo] = res

    rt = out["ldo"]["RT9013-30"]["spur_fundamental"]
    out["verdict"] = {
        "noise": "unresolved from the datasheet: the AD9238 gives only a DC full-scale PSRR. With no ADC rejection "
                 "the RT9013 noise is {:.1f} dB below the ADC noise against the 20 dB criterion (fails by {:.1f} dB); "
                 "the LP5907 is {:.1f} dB below (passes) but is thermally marginal (par-16 step 2, par-15).".format(
                     -out["ldo"]["RT9013-30"]["noise_vs_adc_dB_no_rejection"],
                     out["ldo"]["RT9013-30"]["adc_rejection_needed_noise_dB"],
                     -out["ldo"]["LP5907-3.0"]["noise_vs_adc_dB_no_rejection"]),
        "spur_rt9013": {case: {k: v["pass"] for k, v in d.items()} for case, d in rt.items()},
        "spur_lp5907": {k: v["pass"] for k, v in out["ldo"]["LP5907-3.0"]["spur_fundamental"]["curve"].items()},
        "decision": "the user, 2026-12-02: keep U39 = RT9013-30GB(Z00); settle on the bring-up board (lay-03)",
    }
    out["bringup_measurement"] = BRINGUP
    return out


def main():
    out = compute(json.loads(LOADS.read_text()), json.loads(POWER.read_text()))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + "\n")

    a = out["ad9238"]
    print(f"AD9238 noise {a['noise_uVrms']:.1f} uVrms (20 dB limit {a['noise_limit_uVrms']:.1f}), spur limit "
          f"{a['spur_limit_dBFS']:.1f} dBFS = {a['spur_limit_uV_peak']:.1f} uV pk; AC PSRR given: {a['ac_psrr_given']}")
    for k, r in out["ripple_3v8"].items():
        h = r["harmonics"]
        print(f"3V8 ripple fsw {k} {r['fsw_MHz']} MHz (alias {r['alias_MHz_after_decimation']:.2f} MHz): dIL "
              f"{r['dIL_pp_A']:.4f} A pp, dV {r['dV_pp_mV']:.4f} mV pp ({r['dV_pp_mV_at_25pct_C']:.3f} at 25 % C), "
              f"fundamental <= {r['fundamental_bound_mV_peak'] * 1e3:.1f} uV pk (ideal C {h[1]['V_ideal_C_uV_pk']:.1f}); "
              + ", ".join(f"H{n} {h[n]['f_MHz']:.2f} MHz {h[n]['V_ideal_C_uV_pk']:.2f} uV" for n in HARMONICS))
    print("ESR for a harmonic at the limit with no LDO rejection (mohm): "
          + ", ".join(f"H{n} {v:.2f}" for n, v in out["esr_limit_mohm_no_ldo_rejection"].items()))
    for ldo, r in out["ldo"].items():
        print(f"{ldo}: noise {r['noise_uVrms']} uVrms = {r['noise_vs_adc_dB_no_rejection']:.1f} dB vs ADC "
              f"(ADC rejection needed {r['adc_rejection_needed_noise_dB']:.1f} dB): {r['noise_verdict']}")
        for case, d in r["spur_fundamental"].items():
            print(f"   fundamental, LDO {case}: " + "; ".join(
                f"{k} {s['ldo_psrr_dB']} dB -> {s['avdd_uV_peak']:.1f} uV = {s['dBFS_no_adc_rejection']:.1f} dBFS "
                f"({'pass' if s['pass'] else 'FAIL'}, 25 % C {s['dBFS_at_25pct_C']:.1f})" for k, s in d.items()))
        print("   harmonics (typ): " + "; ".join(
            f"H{n} {s['f_MHz']:.1f} MHz -> {s['alias_MHz']:.1f} MHz, {s['dBFS_no_adc_rejection']:.1f} dBFS "
            f"({'pass' if s['pass'] else 'FAIL'})" for n, s in r["spur_harmonics_typ"].items()))


if __name__ == "__main__":
    main()
