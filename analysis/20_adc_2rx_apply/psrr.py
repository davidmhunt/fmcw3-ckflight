"""par-16 step 3: supply noise and the buck ripple spur at the AD9238 (U8) AVDD, RT9013-30 (U39) against the LP5907-3.0.

Datasheet values only. Every number below carries its source; graph readings say so and give the reading method.

AD9238 (adi-ad9238-datasheet, Rev. D):
  PSRR       Table 1 p.4, "POWER SUPPLIES, PSRR", +-0.01 % FSR, test level V (typical only), Full temperature, all
             speed grades. Definition p.15 ("Power Supply Rejection"): the maximum change in FULL SCALE from the supply
             at its minimum limit to its maximum limit (AVDD 2.7 to 3.6 V, Table 1). It is a DC gain sensitivity.
             The datasheet gives no AC (frequency) PSRR, no curve among Figures 5-28 (p.10-13), and no additive
             (offset or noise) rejection. So the supply-to-input-referred transfer at the noise and ripple frequencies
             is NOT given. This script therefore reports:
               (1) the multiplicative path the datasheet does give, k = 0.01 % / 0.9 V, applied at DC only;
               (2) the no-rejection bound (supply voltage 1:1 at the input, 0 dB ADC rejection credited), which is not
                   a datasheet value but the case with nothing assumed about the ADC; and
               (3) the ADC rejection each LDO would need to meet the criterion.
  Noise      Table 1 p.4, input-referred noise 0.27 LSB rms at 2.0 V span, 25 C (test level V). LSB = 2 V / 4096.
  SFDR       Table 2 p.5, 86.0 dBc at fIN 2.4 MHz, 25 C, AIN -0.5 dBFS (AD9238-65): a spur must be below
             -0.5 - 86.0 = -86.5 dBFS. Full scale 2 V p-p differential = 1 V peak.
  Criterion (par-16 step 3): broadband supply noise at least 20 dB below the ADC noise; any spur below the SFDR.

U39 options:
  RT9013-30 (richtek-rt9013-datasheet DS9013-10): noise 30 uVrms, VOUT 1.5 V, COUT 1 uF, IOUT 0 mA, bandwidth not
             stated (p.3); PSRR -50 dB at 10 kHz, 100 mA (p.4); the p.7 PSRR graph (VIN 2.5 to 2.6 V, RT9013-15,
             10 Hz to 1 MHz, ILOAD 10/100/300 mA) read by pixel colour on a 400 dpi render (axes calibrated on the
             10 Hz / 1 MHz and +20 / -70 dB gridlines; reading error about +-1.5 dB). The graph ends at 1 MHz.
  LP5907-3.0 (ti-lp5907-datasheet SNVS798Q): noise 6.5 uVrms, 10 Hz to 100 kHz, 250 mA (p.5); PSRR 90/82/65/60 dB at
             100 Hz/1 kHz/10 kHz/100 kHz, 20 mA (p.5); Fig. 5-20 p.10 (VIN 3.7 V, VOUT 2.8 V, 20 to 250 mA, 10 Hz to
             10 MHz) read the same way on a 900 dpi render (gridlines -20/-40/-60 dB, 100 kHz and 1 MHz).
  The least rejection over the load curves is used (U39 carries 194.7 mA typ, 235.7 mA bound, power.json).

3V8 ripple at U39's input (U18, LMR51420 buck, analysis/12_rail_loads):
  inductor ripple dIL = analysis/12_rail_loads/sim/loads.json boards.2rx.3V8.ripple_pp_a (ti-lmr51420 eq. 10, L 33 uH
  less 20 %), 500 kHz (X/XF suffix) and 1.1 MHz (Y/YF suffix); the suffix is still unresolved (parts/decisions.csv).
  Output ripple, ti-lmr51420 eq. 13 (p.18): dV = dIL / (8 fsw COUT), COUT = the 10 uF 0805 capacitors on /3V8 in the
  2-RX netlist (8 x 10 uF = 80 uF nominal; CL21A106KAYNNNE). Not included, for lack of datasheet values on file: the
  capacitors' DC-bias derating at 3.8 V and their ESR (eq. 12); the S-parameter model is a user-fetch row
  (mlcc-cl21a106kaynnne-model). A sensitivity at 25 % of nominal C is reported, labelled as such.
  The spur amplitude at fsw uses the bound for the fundamental of any waveform bounded within +-dV/2:
  (4 / pi) x dV / 2 peak.
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

# AD9238
SPAN_VPP = 2.0
LSB_V = SPAN_VPP / 4096
ADC_NOISE_LSB = 0.27                      # p.4
ADC_NOISE_V = ADC_NOISE_LSB * LSB_V
FS_PEAK_V = SPAN_VPP / 2
SFDR_DBC, AIN_DBFS = 86.0, -0.5           # p.5
SPUR_LIMIT_DBFS = AIN_DBFS - SFDR_DBC
PSRR_FS_FRAC = 0.01e-2                    # p.4, change in full scale
AVDD_RANGE_V = 3.6 - 2.7                  # p.4
K_GAIN_PER_V = PSRR_FS_FRAC / AVDD_RANGE_V
NOISE_MARGIN_DB = 20.0

LDO = {
    "RT9013-30": {
        "noise_uVrms": 30.0,
        "noise_src": "richtek-rt9013-datasheet p.3: VOUT 1.5 V, COUT 1 uF, IOUT 0 mA, bandwidth not stated",
        # least rejection over 10/100/300 mA, p.7 graph reading (100 mA / 300 mA curves given for reference)
        "psrr_db": {"500 kHz": -15.8, "1.1 MHz": -9.9},
        "psrr_curves": {"500 kHz": {"100 mA": -15.8, "300 mA": -25.3, "10 mA": -32.8},
                        "1.1 MHz": {"note": "graph ends at 1 MHz; 1 MHz values used",
                                    "100 mA": -23.6, "300 mA": -9.9, "10 mA": -40.2}},
        "psrr_src": "richtek-rt9013-datasheet p.7 PSRR graph (VIN 2.5 to 2.6 V, RT9013-15), read; p.4 -50 dB at 10 kHz",
        "psrr_note": "the 100 mA curve peaks at -5.3 dB near 600 kHz, next to the 500 kHz buck frequency",
    },
    "LP5907-3.0": {
        "noise_uVrms": 6.5,
        "noise_src": "ti-lp5907-datasheet p.5: 10 Hz to 100 kHz, 250 mA",
        "psrr_db": {"500 kHz": -44.4, "1.1 MHz": -36.4},
        "psrr_curves": {"500 kHz": {"20 mA": -45.2, "50 mA": -44.4, "150 mA": -46.4, "200 mA": -46.0},
                        "1.1 MHz": {"20 mA": -38.0, "50 mA": -36.4}},
        "psrr_src": "ti-lp5907-datasheet p.10 Fig. 5-20 (VIN 3.7 V, VOUT 2.8 V, 20 to 250 mA), read",
        "psrr_note": "the curves overlap within 2 dB at these frequencies; hidden curves lie under the drawn ones",
    },
}

FSW = {"500 kHz": 500e3, "1.1 MHz": 1.1e6}
C_3V8_F = 8 * 10e-6
C_SENS = 0.25


def db20(x):
    return 20 * math.log10(x)


def main():
    loads = json.loads((ROOT / "analysis/12_rail_loads/sim/loads.json").read_text())
    r3v8 = loads["boards"]["2rx"]["3V8"]
    power = json.loads((ROOT / "analysis/16_adc_2rx/sim/power.json").read_text())
    i_u39 = {k: power["budget"]["ad9238"][k]["u39_out_mA"] for k in ("typ", "max")}

    out = {
        "source": "analysis/20_adc_2rx_apply/psrr.py (par-16 step 3)",
        "ad9238": {
            "psrr_table1": "+-0.01 % FSR, full-scale change over AVDD 2.7 to 3.6 V (adi-ad9238-datasheet p.4, def. p.15)",
            "ac_psrr_given": False,
            "gain_sensitivity_per_V": K_GAIN_PER_V,
            "noise_uVrms": ADC_NOISE_V * 1e6,
            "noise_limit_uVrms": ADC_NOISE_V * 1e6 / 10 ** (NOISE_MARGIN_DB / 20),
            "spur_limit_dBFS": SPUR_LIMIT_DBFS,
            "spur_limit_uV_peak": FS_PEAK_V * 10 ** (SPUR_LIMIT_DBFS / 20) * 1e6,
        },
        "u39_load_mA": i_u39,
        "ripple_3v8": {},
        "ldo": {},
    }
    for name, f in FSW.items():
        dil = r3v8["ripple_pp_a"][name]
        dv = dil / (8 * f * C_3V8_F)
        out["ripple_3v8"][name] = {
            "dIL_pp_A": dil, "dV_pp_mV": dv * 1e3, "dV_pp_mV_at_25pct_C": dv / C_SENS * 1e3,
            "fundamental_bound_mV_peak": 4 / math.pi * dv / 2 * 1e3,
        }

    for ldo, p in LDO.items():
        noise_v = p["noise_uVrms"] * 1e-6
        res = {k: p[k] for k in ("noise_uVrms", "noise_src", "psrr_src", "psrr_note", "psrr_curves")}
        res["noise_vs_adc_dB_no_rejection"] = db20(noise_v / ADC_NOISE_V)
        res["noise_pass_no_rejection"] = db20(noise_v / ADC_NOISE_V) <= -NOISE_MARGIN_DB
        res["adc_rejection_needed_noise_dB"] = max(0.0, db20(noise_v / ADC_NOISE_V) + NOISE_MARGIN_DB)
        res["noise_gain_path_dBFS_at_fullscale"] = db20(K_GAIN_PER_V * noise_v)  # sidebands, relative to carrier
        res["spur"] = {}
        for name in FSW:
            a_in = out["ripple_3v8"][name]["fundamental_bound_mV_peak"] * 1e-3
            a_avdd = a_in * 10 ** (p["psrr_db"][name] / 20)
            dbfs = db20(a_avdd / FS_PEAK_V)
            a_in25 = a_in / C_SENS
            dbfs25 = db20(a_in25 * 10 ** (p["psrr_db"][name] / 20) / FS_PEAK_V)
            res["spur"][name] = {
                "ldo_psrr_dB": p["psrr_db"][name],
                "avdd_uV_peak": a_avdd * 1e6,
                "dBFS_no_rejection": dbfs,
                "pass_no_rejection": dbfs < SPUR_LIMIT_DBFS,
                "adc_rejection_needed_dB": max(0.0, dbfs - SPUR_LIMIT_DBFS),
                "dBFS_no_rejection_at_25pct_C": dbfs25,
                "gain_path_dBc": db20(K_GAIN_PER_V * a_avdd / 2),  # each AM sideband of a carrier
            }
        out["ldo"][ldo] = res

    (HERE / "sim").mkdir(exist_ok=True)
    (HERE / "sim/psrr.json").write_text(json.dumps(out, indent=1) + "\n")

    a = out["ad9238"]
    print(f"AD9238 noise {a['noise_uVrms']:.1f} uVrms (limit {a['noise_limit_uVrms']:.1f}), spur limit "
          f"{a['spur_limit_dBFS']:.1f} dBFS = {a['spur_limit_uV_peak']:.1f} uV pk; AC PSRR given: {a['ac_psrr_given']}")
    for name, r in out["ripple_3v8"].items():
        print(f"3V8 ripple {name}: dIL {r['dIL_pp_A']:.3f} A pp, dV {r['dV_pp_mV']:.3f} mV pp "
              f"({r['dV_pp_mV_at_25pct_C']:.2f} at 25 % C), fundamental <= {r['fundamental_bound_mV_peak']:.3f} mV pk")
    for ldo, r in out["ldo"].items():
        print(f"{ldo}: noise {r['noise_uVrms']} uVrms = {r['noise_vs_adc_dB_no_rejection']:.1f} dB vs ADC "
              f"(pass {r['noise_pass_no_rejection']}, ADC rejection needed {r['adc_rejection_needed_noise_dB']:.1f} dB); "
              f"gain path {r['noise_gain_path_dBFS_at_fullscale']:.0f} dBc")
        for name, s in r["spur"].items():
            print(f"   spur {name}: LDO {s['ldo_psrr_dB']} dB -> {s['avdd_uV_peak']:.1f} uV pk = "
                  f"{s['dBFS_no_rejection']:.1f} dBFS (pass {s['pass_no_rejection']}, needed "
                  f"{s['adc_rejection_needed_dB']:.1f} dB; 25 % C {s['dBFS_no_rejection_at_25pct_C']:.1f} dBFS); "
                  f"gain path {s['gain_path_dBc']:.0f} dBc")


if __name__ == "__main__":
    main()
