"""rx1-05 step 5: the clock jitter arithmetic and the duty-cycle protection check (no simulator needed).

Run from the repo root:  ./run uv run python analysis/15_rx1_powerup/clock_jitter.py
Reads sim/clock.json (clock_sim.py: the slew at the receiver threshold, per case) and writes sim/clock_jitter.json.

Formula (adi-ad9237-datasheet p.19, "Clock Input Considerations"):  SNR_jitter = -20 log10(2 pi f_in t_J), t_J the
rss of all jitter sources.
Numbers (manifest id, PDF page):
  AD9237BCP-40 aperture uncertainty 0.5 ps rms (adi-ad9237-datasheet p.5 Table 4); SNR 66.6 dBc typ, 65.3 min at
  19.6 MHz, 66.5 typ at 2.4 MHz (p.4 Table 3)
  Y2 Epson TG2520SMN phase noise at 40 MHz, 25 C, chart (14) of epson-tg2520smn-datasheet p.11: -63 dBc/Hz at 1 Hz,
  -92 at 10 Hz, -117 at 100 Hz, -137 at 1 kHz, -154 at 10 kHz, -160 at 100 kHz, -162 at 1 MHz (the sheet states no rms jitter)
  U6 PL133-37 additive phase jitter 70 fs typ (26 MHz, 12 kHz to 5 MHz) and 80 fs typ (100 MHz, 12 kHz to 20 MHz)
  (microchip-pl133-37-datasheet p.4); no 40 MHz figure, 80 fs is used
  Rise and fall 2 ns typ, 3 ns max at 15 pF (p.3)
  MODE pin internal pull-down 70 kohm to AGND and Table 10 levels (adi-ad9237-datasheet p.21); R91 5.1k, R92 12k
  from 3V0 (rx1-004)
The jitter added by amplitude noise vn on the clock net is vn / (dV/dt) at the receiver threshold (the sheet gives
none; 1.4 V is the middle of VIL max and VIH min, p.4), the standard slew-noise conversion, so it needs no model.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CLOCK = HERE / "sim" / "clock.json"
OUT = HERE / "sim" / "clock_jitter.json"
FIN_MHZ = (0.2, 1.0, 5.0, 20.0)
NOISE_MV = (1.0, 5.0, 10.0)
TJ_ADC_PS = 0.5                              # p.5 Table 4
SNR_ADC_DB = {"typ": 66.6, "min": 65.3}      # 19.6 MHz, AD9237BCP-40 (p.4 Table 3)
PL133_ADD_FS = 80.0                          # p.4
F0_HZ = 40e6                                 # Y2 output frequency (epson-tg2520smn-datasheet p.1)
Y2_PN = ((1, -63.0), (10, -92.0), (100, -117.0), (1e3, -137.0), (1e4, -154.0), (1e5, -160.0), (1e6, -162.0))
Y2_FLAT_TO = 5e6                             # the table ends at 1 MHz; held flat to 5 MHz (assumption)
R91, R92, R_MODE_PD = 5.1e3, 12e3, 70e3      # p.21 and rx1-004


def snr_jitter_db(f_hz: float, tj_s: float) -> float:
    """SNR_jitter = -20 log10(2 pi f tj) (adi-ad9237-datasheet p.19)."""
    return -20.0 * math.log10(2.0 * math.pi * f_hz * tj_s)


def allowed_tj_s(f_hz: float, snr_db: float) -> float:
    """The jitter at which the jitter-limited SNR equals snr_db at f_hz."""
    return 10.0 ** (-snr_db / 20.0) / (2.0 * math.pi * f_hz)


def f_at_snr_hz(tj_s: float, snr_db: float) -> float:
    """The input frequency at which jitter tj_s alone limits the SNR to snr_db."""
    return allowed_tj_s(1.0, snr_db) / tj_s


def degradation_db(f_hz: float, tj_clk_s: float, snr_adc_db: float) -> float:
    """SNR loss of an ADC with SNR snr_adc_db (noise power 10^-SNR/10) when the clock path adds jitter tj_clk_s."""
    n_adc = 10.0 ** (-snr_adc_db / 10.0)
    n_clk = (2.0 * math.pi * f_hz * tj_clk_s) ** 2
    return 10.0 * math.log10(1.0 + n_clk / n_adc)


def f_at_degradation_hz(tj_clk_s: float, snr_adc_db: float, loss_db: float) -> float:
    n_adc = 10.0 ** (-snr_adc_db / 10.0)
    x = (10.0 ** (loss_db / 10.0) - 1.0) * n_adc
    return math.sqrt(x) / (2.0 * math.pi * tj_clk_s)


def tj_for_loss_s(f_hz: float, snr_adc_db: float, loss_db: float) -> float:
    """The clock-path jitter that costs loss_db at f_hz."""
    return f_at_degradation_hz(1.0, snr_adc_db, loss_db) / f_hz       # f * tj is constant at a given loss


def y2_jitter_fs(f_lo: float, f_hi: float = Y2_FLAT_TO, pn=Y2_PN) -> float:
    """rms jitter, fs, of the Y2 phase noise L(f) (dBc/Hz) integrated f_lo to f_hi: sqrt(2 int 10^(L/10) df) / (2 pi f0),
    L interpolated linearly in dB against log f between the sheet points, flat above the last."""
    f = np.logspace(math.log10(f_lo), math.log10(f_hi), 20001)
    fx = np.log10([p[0] for p in pn])
    ly = np.interp(np.log10(f), fx, [p[1] for p in pn])
    s = 10.0 ** (ly / 10.0)
    area = float(np.trapezoid(s, f))
    return math.sqrt(2.0 * area) / (2.0 * math.pi * F0_HZ) * 1e15


def mode_level() -> dict:
    """MODE pin level of R91 / R92 with the 70 kohm internal pull-down (p.21), as a fraction of AVDD, at 1 % resistors."""
    out = {}
    for name, k1, k2, k3 in (("nominal", 1, 1, 1), ("low", 1.01, 0.99, 1.0), ("high", 0.99, 1.01, 1.0)):
        r1, r2, r3 = R91 * k1, R92 * k2, R_MODE_PD * k3
        rb = 1.0 / (1.0 / r2 + 1.0 / r3)
        out[name] = rb / (r1 + rb)
    return {"fraction_of_avdd": out, "table10_levels": {"AVDD": 1.0, "2/3 AVDD": 2 / 3, "1/3 AVDD": 1 / 3, "AGND": 0.0},
            "dcs": "enabled at 2/3 AVDD and 1/3 AVDD (adi-ad9237-datasheet p.21 Table 10)",
            "nearest_other_levels_distance": min(abs(out["nominal"] - 1.0), abs(out["nominal"] - 1 / 3))}


def main() -> int:
    ck = json.loads(CLOCK.read_text())
    rows = ck["rows"]
    # slew at the receiver threshold per fix: nominal (40 MSPS, nominal supply, 2 ns edge) and the worst over the runs
    slew = {}
    for fix in ("f3a_bat", "f3a", "before"):
        sel = [r for r in rows if r["fix"] == fix]
        mn = lambda r: min(r["slew_rise_v_per_ns"], r["slew_fall_v_per_ns"])
        nom = [mn(r) for r in sel if r["set"] == "main" and r["supply"] == "nom" and r["rate_msps"] == 40]
        slew[fix] = {"nominal_v_per_ns": nom[0], "worst_v_per_ns": min(mn(r) for r in sel),
                     "best_v_per_ns": max(mn(r) for r in sel), "n_runs": len(sel)}
    y2 = {k: y2_jitter_fs(lo) for k, lo in (("12 kHz", 12e3), ("1 kHz", 1e3), ("100 Hz", 100.0))}
    y2["12 kHz to 20 MHz (flat -162 dBc/Hz above 1 MHz)"] = y2_jitter_fs(12e3, 20e6)
    src_fs = math.hypot(y2["12 kHz"], PL133_ADD_FS)
    src_fs_wide = math.hypot(y2["100 Hz"], PL133_ADD_FS)
    # jitter added by vn on the clock net: vn / slew (V/ns -> V/s)
    added = {fix: {str(n): {"nominal_fs": n * 1e-3 / (s["nominal_v_per_ns"] * 1e9) * 1e15,
                            "worst_fs": n * 1e-3 / (s["worst_v_per_ns"] * 1e9) * 1e15} for n in NOISE_MV}
             for fix, s in slew.items()}

    def path_fs(fix, n, kind):
        """The clock path: the source jitter (Y2 12 kHz to 5 MHz rss the PL133 additive) rss the slew-noise jitter."""
        return math.hypot(src_fs, added[fix][str(n)][kind + "_fs"])

    table = []
    for f in FIN_MHZ:
        fh = f * 1e6
        table.append({
            "fin_mhz": f, "snr_aperture_0p5ps_db": snr_jitter_db(fh, TJ_ADC_PS * 1e-12),
            "snr_source_only_db": snr_jitter_db(fh, src_fs * 1e-15),
            "loss_db_source_only_typ": degradation_db(fh, src_fs * 1e-15, SNR_ADC_DB["typ"]),
            "allowed_tj_ps_for_snr_typ": allowed_tj_s(fh, SNR_ADC_DB["typ"]) * 1e12,
            "allowed_tj_ps_for_snr_min": allowed_tj_s(fh, SNR_ADC_DB["min"]) * 1e12,
            "added_only_db": {fix: {str(n): {k: snr_jitter_db(fh, added[fix][str(n)][k + "_fs"] * 1e-15)
                                            for k in ("nominal", "worst")} for n in NOISE_MV} for fix in added},
            "clock_path": {fix: {str(n): {k: {
                "tj_fs": path_fs(fix, n, k), "snr_db": snr_jitter_db(fh, path_fs(fix, n, k) * 1e-15),
                "loss_db_typ": degradation_db(fh, path_fs(fix, n, k) * 1e-15, SNR_ADC_DB["typ"]),
                "total_rss_snr_db": snr_jitter_db(fh, math.hypot(TJ_ADC_PS * 1e-12, path_fs(fix, n, k) * 1e-15))}
                for k in ("nominal", "worst")} for n in NOISE_MV} for fix in added}})
    f_matter = {"aperture_alone_equals_adc_snr_typ_mhz": f_at_snr_hz(TJ_ADC_PS * 1e-12, SNR_ADC_DB["typ"]) / 1e6,
                "source_only_0p1db_typ_mhz": f_at_degradation_hz(src_fs * 1e-15, SNR_ADC_DB["typ"], 0.1) / 1e6,
                "source_only_1db_typ_mhz": f_at_degradation_hz(src_fs * 1e-15, SNR_ADC_DB["typ"], 1.0) / 1e6,
                "nyquist_mhz_at_40_msps": 20.0, "per_noise": {}, "noise_for_0p1db_mv": {}}
    for fix in ("f3a_bat", "f3a"):
        for n in NOISE_MV:
            for k in ("nominal", "worst"):
                tj = path_fs(fix, n, k) * 1e-15
                f_matter["per_noise"]["%s %g mV %s" % (fix, n, k)] = {
                    "tj_fs": tj * 1e15,
                    "f_0p1db_typ_mhz": f_at_degradation_hz(tj, SNR_ADC_DB["typ"], 0.1) / 1e6,
                    "f_1db_typ_mhz": f_at_degradation_hz(tj, SNR_ADC_DB["typ"], 1.0) / 1e6,
                    "f_3db_typ_mhz": f_at_degradation_hz(tj, SNR_ADC_DB["typ"], 3.0) / 1e6}
    # the clock-net noise that costs 0.1 dB at an input frequency (the diode fitted, nominal slew, the source jitter taken out first)
    sl = slew["f3a_bat"]["nominal_v_per_ns"] * 1e9
    for f in FIN_MHZ:
        tj_tot = tj_for_loss_s(f * 1e6, SNR_ADC_DB["typ"], 0.1)
        add = math.sqrt(max(tj_tot ** 2 - (src_fs * 1e-15) ** 2, 0.0))
        f_matter["noise_for_0p1db_mv"][str(f)] = add * sl * 1e3
    res = {"source": "analysis/15_rx1_powerup/clock_jitter.py", "formula": "SNR_jitter = -20 log10(2 pi f tj)",
           "tj_adc_ps": TJ_ADC_PS, "snr_adc_db": SNR_ADC_DB, "y2_jitter_fs": y2, "pl133_add_fs": PL133_ADD_FS,
           "source_jitter_fs_12k": src_fs, "source_jitter_fs_100hz": src_fs_wide, "slew": slew, "added_jitter_fs": added,
           "table": table, "f_matter_mhz": f_matter, "mode": mode_level()}
    OUT.write_text(json.dumps(res, indent=1, default=float))
    print("Y2 jitter (fs rms): " + ", ".join("%s %.0f" % kv for kv in y2.items()))
    print("source (Y2 12 kHz-5 MHz rss PL133 80 fs) %.0f fs; with Y2 from 100 Hz %.0f fs" % (src_fs, src_fs_wide))
    for fix, s in slew.items():
        print("%-8s slew at 1.4 V: nominal %.3f V/ns, worst %.3f, best %.3f (%d runs); added jitter at 1/5/10 mV, nominal / worst slew: %s fs"
              % (fix, s["nominal_v_per_ns"], s["worst_v_per_ns"], s["best_v_per_ns"], s["n_runs"],
                 " / ".join("%.0f|%.0f" % (added[fix][str(n)]["nominal_fs"], added[fix][str(n)]["worst_fs"]) for n in NOISE_MV)))
    for k, v in f_matter["per_noise"].items():
        print("%-22s clock path %7.0f fs: 0.1 dB at %6.2f MHz, 1 dB at %6.2f MHz, 3 dB at %6.2f MHz"
              % (k, v["tj_fs"], v["f_0p1db_typ_mhz"], v["f_1db_typ_mhz"], v["f_3db_typ_mhz"]))
    for r in table:
        c = r["clock_path"]["f3a_bat"]
        print("fin %5.1f MHz: aperture 0.5 ps -> %.1f dB; source %.0f fs -> %.1f dB (loss %.4f dB); diode, nominal slew, 1/5/10 mV: %s dB (loss %s dB); allowed tj for 66.6 dBc %.1f ps"
              % (r["fin_mhz"], r["snr_aperture_0p5ps_db"], src_fs, r["snr_source_only_db"], r["loss_db_source_only_typ"],
                 " / ".join("%.1f" % c[str(n)]["nominal"]["snr_db"] for n in NOISE_MV),
                 " / ".join("%.3f" % c[str(n)]["nominal"]["loss_db_typ"] for n in NOISE_MV), r["allowed_tj_ps_for_snr_typ"]))
    print("source only: 0.1 dB at %.1f MHz, 1 dB at %.1f MHz; aperture alone equals the ADC SNR at %.1f MHz; noise for 0.1 dB (mV): %s"
          % (f_matter["source_only_0p1db_typ_mhz"], f_matter["source_only_1db_typ_mhz"],
             f_matter["aperture_alone_equals_adc_snr_typ_mhz"],
             json.dumps({k: round(v, 3) for k, v in f_matter["noise_for_0p1db_mv"].items()})))
    print("MODE level (fraction of AVDD): " + json.dumps({k: round(v, 4) for k, v in res["mode"]["fraction_of_avdd"].items()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
