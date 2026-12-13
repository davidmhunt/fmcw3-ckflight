#!/usr/bin/env python3
"""spec-01 step 1: the capability brief, from the existing models.

    ./run uv run python analysis/30_requirements/capability.py [--targets NAME] [--out DIR]

What the boards as designed can do, and what trades against what, before any requirement is set. It
adds no model: every receive-chain number comes from analysis/33_rf_chain/level_plan.py (the rf-01
level model: stage table, IF response, firmware FIR, noise folding, radar equation), the ADC numbers
from analysis/11_board_1rx/adc_numbers.py and the firmware data-path ceiling from
analysis/11_board_1rx/data_path.py. What is new here is arithmetic over those results (beat frequency
grids, windows, resolution, velocity, the radar equation over gain and RCS) and a Python copy of the
firmware's ADF4158 register arithmetic (tests/test_capability.py checks each against a hand
calculation).

The target set (tools/targets.py, --targets NAME, default `default`) supplies the chosen chirp
bandwidth, chirp time, antenna gain and TX power so that the figures can be redrawn for another set.
For the default set the files are written to analysis/30_requirements/capability/ (committed); for
another set to analysis/30_requirements/build/NAME/ (git-ignored).

Everything printed or plotted as an ESTIMATE comes from the 2026-12-03 review
(reports/temp/design_plan_review_2026-12-03.md), not from a model, and says so (ESTIMATES below).

Outputs (PNG beside CSV or JSON, same stem):
  beat_vs_range, range_window, if_response, range_resolution, velocity, max_range, noise_floor,
  ism_band, and capability.json (the headline numbers), firmware_chirp_registers.csv.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import limits as lim  # noqa: E402  (tools/limits.py: the derived limits and the IF trade)
import targets as tgt  # noqa: E402  (tools/targets.py)


def _load(name: str, path: Path):
    """Import a module by file path under a private name (the analysis folders are not packages and
    two of them have generic module names)."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


lp = _load("cap_level_plan", ROOT / "analysis" / "33_rf_chain" / "level_plan.py")        # rf-01 level model
adcn = _load("cap_adc_numbers", ROOT / "analysis" / "11_board_1rx" / "adc_numbers.py")   # rx1-02 ADC numbers
dpath = _load("cap_data_path", ROOT / "analysis" / "11_board_1rx" / "data_path.py")      # rx1-02 data path

C = lp.C_M_S
SURVEY_JSON = ROOT / "analysis" / "33_rf_chain" / "sim" / "survey_cascade.json"   # the TX typical of record (ana-03 audit)
FIR_LP_COE = HERE / "data" / "fir20.coe"      # firmware fir20.coe (low-pass), copy; see data/README.md
FW_COMMIT = dpath.FW_COMMIT                    # cb7f097..., read-only checkout of davidmhunt/fmcw3-ckflight-fw
HOST_COMMIT = "9cb3c7e8cc75de9ceffed1ef78a6ac3c04d1018e"   # ckflight/FMCW_RADAR_2v2, FMCW3_record.py

# ---- the as-built chirp: set by the host script, not by the Microblaze firmware (docs/firmware-asbuilt.md) ----
ASBUILT = dict(label="as built (FMCW3_record.py, TEST_MUX=0)", t_s=100e-6, gap_s=10e-6, bw_hz=800e6, f0_hz=5.20e9,
               fs_out_hz=2e6)
HOST_250US = dict(label="250 us (FMCW3_record.py, TEST_MUX=1; the review's 'firmware chirp')", t_s=250e-6,
                  gap_s=10e-6, bw_hz=800e6, f0_hz=5.20e9, fs_out_hz=2e6)
F_C_HZ = 5.8e9                       # carrier for wavelength (rf-01 F_RF)
ISM_HZ = (5.725e9, 5.875e9)          # the allocation the brief is checked against
FCC_247_HZ = (5.725e9, 5.850e9)      # 47 CFR 15.247 band as published (title of the section)

# grids of the sweep figures
T_GRID_S = [50e-6, 100e-6, 250e-6, 500e-6, 1e-3, 2e-3]
B_GRID_HZ = [50e6, 100e6, 150e6, 300e6, 500e6, 800e6]
GAINS_DBI = [6.0, 10.0, 15.0, 20.0]
RCS_M2 = [0.01, 0.1, 1.0, 10.0]
N_CHIRPS = [16, 32, 64, 128, 256, 512, 1024]
PRI_GRID_S = [60e-6, 110e-6, 260e-6, 510e-6, 1.01e-3, 2.01e-3]

# ESTIMATES: from the 2026-12-03 review, not modelled anywhere in the repo. Each is labelled where it is shown.
ESTIMATES = {
    "leak_phase_noise_dbm_hz": (-152.0, "review R3: about -152 dBm/Hz at the LNA from phase noise on the TX leakage "
                                        "(medium confidence; depends on leakage delay and isolation); rf-01's thermal floors "
                                        "are -159 (as built) and -167 dBm/Hz (filtered)"),
    "pll_loop_40mhz": ("crossover about 690 kHz, phase margin about 32 deg", "review R2, the reviewer's loop arithmetic "
                       "with the fitted filter (C14 220 pF, C10 2.2 nF + R4 1 k, RSET 5.49 k, CP code 14 = 4.36 mA)"),
    "pll_loop_20mhz": ("crossover about 410 kHz, phase margin about 44 deg", "review R2, same filter at a 20 MHz PFD"),
    "cp_code_lever": ("charge-pump code 3 to 6 at 20 MHz PFD: loop 140 to 220 kHz, 8 to 13 dB less noise at 700 kHz",
                      "review R3, a firmware lever, not simulated"),
    "isolation_corner_db": ("about 41 dB typical, 48 dB at corners", "review R4 (the rf-01 model gives the typical case only)"),
}


# ======================================================================================================
# arithmetic over the existing models (each headline function has a hand-calculation test)
# ======================================================================================================
def beat_hz(r_m: float, bw_hz: float, t_s: float) -> float:
    """FMCW beat frequency 2 R B / (c T): rf-01 beat_hz."""
    return lp.beat_hz(r_m, bw_hz, t_s)


def range_from_beat_m(f_hz: float, bw_hz: float, t_s: float) -> float:
    """Range whose beat frequency is f_hz: c T f / (2 B)."""
    return lp.range_for_beat_m(f_hz, bw_hz, t_s)


def range_resolution_m(bw_hz: float) -> float:
    """c / (2 B), derived from the chirp bandwidth, never set (tools/targets.py convention)."""
    return C / (2.0 * bw_hz)


def pri_s(t_s: float, gap_s: float) -> float:
    """Chirp repetition interval: ramp time plus the ramp delay the firmware programs."""
    return t_s + gap_s


def prf_hz(t_s: float, gap_s: float) -> float:
    return 1.0 / pri_s(t_s, gap_s)


def wavelength_m(f_hz: float = F_C_HZ) -> float:
    return C / f_hz


def unambiguous_velocity_ms(pri: float, f_hz: float = F_C_HZ) -> float:
    """Largest unambiguous radial speed (plus or minus) from chirp-to-chirp phase: lambda / (4 PRI)."""
    return wavelength_m(f_hz) / (4.0 * pri)


def velocity_resolution_ms(pri: float, n_chirps: int, f_hz: float = F_C_HZ) -> float:
    """Velocity resolution of an N chirp frame: lambda / (2 N PRI)."""
    return wavelength_m(f_hz) / (2.0 * n_chirps * pri)


def range_window_m(bw_hz: float, t_s: float, f_lo_hz: float, f_hi_hz: float) -> tuple[float, float]:
    """Ranges whose beat frequency lies between f_lo_hz (the high-pass side) and f_hi_hz (the upper side)."""
    return range_from_beat_m(f_lo_hz, bw_hz, t_s), range_from_beat_m(f_hi_hz, bw_hz, t_s)


def thermal_floor_dbm(bandwidth_hz: float, nf_db: float) -> float:
    """kT0 B F in dBm: rf-01 noise_floor_dbm."""
    return lp.noise_floor_dbm(bandwidth_hz, nf_db)


def floor_dbm(nf_db: float, t_s: float, leak_dbm_hz: float | None = None) -> float:
    """Receive noise floor referred to the antenna port in one range bin (bin width 1/T, as rf-01).
    leak_dbm_hz (an ESTIMATE, see ESTIMATES) adds a leakage phase-noise density in the same bin, power sum."""
    th = thermal_floor_dbm(1.0 / t_s, nf_db)
    if leak_dbm_hz is None:
        return th
    lk = leak_dbm_hz + 10 * math.log10(1.0 / t_s)
    return 10 * math.log10(10 ** (th / 10) + 10 ** (lk / 10))


def max_range_m(p_tx_dbm: float, g_dbi: float, rcs_m2: float, nf_db: float, t_s: float, snr_db: float,
                leak_dbm_hz: float | None = None, f_hz: float = F_C_HZ) -> float:
    """Range at which the received echo equals floor + detection SNR (radar equation with the same antenna
    gain for TX and RX, rf-01 radar_range_m). No window limit is applied here (see window columns)."""
    s_min = floor_dbm(nf_db, t_s, leak_dbm_hz) + snr_db
    return lp.radar_range_m(p_tx_dbm, g_dbi, g_dbi, rcs_m2, s_min, f_hz)


def nf_with_folds(nf: dict, folds: dict) -> float:
    """Receive noise figure (dB) with a decimation filter whose noise folding is `folds` (analog, adc),
    from the rf-01 pieces: F = fa (F_rf + dF_amp / G_pre) + fb dF_adc / G_pre. folds of 1 and 1 is an ideal
    band-limiting filter; the firmware high-pass is lp.fold_factors(f_ref, hpf taps)."""
    g_pre = lp.undb(nf["rf_gain_to_mixer_input_db"])
    f_rf = lp.undb(nf["to_mixer_output_db"])
    f = folds["analog"] * (f_rf + nf["if_amp_excess_factor"] / g_pre) + folds["adc"] * nf["adc_excess_factor"] / g_pre
    return lp.db(f)


def nf_with_adc_snr(nf: dict, folds: dict, snr_old_dbfs: float, snr_new_dbfs: float) -> float:
    """As nf_with_folds with the ADC replaced by one of another SNR (same full scale): the ADC excess noise
    factor scales as 10^((old - new) / 10)."""
    n = dict(nf)
    n["adc_excess_factor"] = nf["adc_excess_factor"] * 10 ** ((snr_old_dbfs - snr_new_dbfs) / 10)
    return nf_with_folds(n, folds)


def dbm_to_mw(p_dbm: float) -> float:
    return 10 ** (p_dbm / 10)


def mw_to_dbm(p_mw: float) -> float:
    return 10 * math.log10(p_mw)


def eirp_dbm(p_dbm: float, g_dbi: float, loss_db: float = 0.0) -> float:
    return p_dbm + g_dbi - loss_db


def eirp_from_field_dbm(e_v_m: float, d_m: float) -> float:
    """Free-space conversion of a field strength E at distance d to e.i.r.p.: P = (E d)^2 / 30, in dBm."""
    return mw_to_dbm((e_v_m * d_m) ** 2 / 30.0 * 1e3)


def overlap_hz(f0_hz: float, bw_hz: float, band_hz: tuple[float, float]) -> float:
    """Width of the sweep f0 .. f0 + bw that lies inside band_hz."""
    return max(0.0, min(f0_hz + bw_hz, band_hz[1]) - max(f0_hz, band_hz[0]))


def stream_rate_mbyte_s(fs_out_hz: float, t_s: float, gap_s: float, word_bytes: int = 4) -> float:
    """Average rate of the FPGA-to-USB stream: one word (both channels, 16 bit each) per output sample during
    the ramp, nothing in the gap."""
    return fs_out_hz * word_bytes * t_s / pri_s(t_s, gap_s) / 1e6


def _f32(x: float) -> float:
    return float(np.float32(x))


def adf4158_words(start_hz: float, bw_hz: float, ramp_s: float, delay_s: float, ref_hz: float = 40e6,
                  r_counter: int = 1, cp_code: int = 14) -> dict:
    """The firmware's ADF4158 arithmetic (helloworld.c ADF4158_Init and ADF4158_Configure_Sweep, commit
    cb7f097) in Python: the register words it writes, in its write order R7 .. R0, and the derived
    numbers. The firmware keeps the ramp and delay times as 32 bit floats (helloworld.c line 376-377); that
    is copied. FREQ_PFD there is FREQ_REF / R."""
    pfd = ref_hz / r_counter
    fres = pfd / (1 << 25)
    ramp = _f32(_f32(round(ramp_s * 1e6)) / _f32(1e6))
    delay = _f32(_f32(round(delay_s * 1e6)) / _f32(1e6))
    n_frac = start_hz / pfd
    n = int(n_frac)
    frac_msb = int((n_frac - n) * (1 << 12))
    frac_lsb = int((((n_frac - n) * (1 << 12)) - frac_msb) * (1 << 13))
    delay_counts = max(1, int(round(delay * pfd)))
    if delay_counts <= 4095:
        clk1, delay_word = 1, delay_counts
    else:
        clk1 = min(4095, max(1, (delay_counts + 4094) // 4095))
        delay_word = min(4095, max(1, delay_counts // clk1))
    timer = clk1 / pfd
    steps = min(1048575, max(1, int(round(ramp / timer))))
    fdev = bw_hz / steps
    ratio = fdev / (fres * (1 << 15))
    dev_offset = min(15, max(0, int(math.ceil(math.log2(ratio))) if ratio > 1.0 else 0))
    dev = min(65535, max(1, int(round(fdev / (fres * (1 << dev_offset))))))
    r7 = (1 << 18) | (1 << 17) | (1 << 16) | (1 << 15) | (delay_word << 3) | 7
    r6 = (steps << 3) | 6
    r5 = (dev_offset << 19) | (dev << 3) | 5
    r4 = (3 << 21) | (3 << 19) | (1 << 7) | 4          # CLK2 = 1
    r3 = (1 << 6) | 3                                    # sawtooth (ramp mode 00), PD polarity bit
    r2 = (1 << 28) | (cp_code << 24) | (1 << 22) | (r_counter << 15) | (clk1 << 3) | 2
    r1 = (frac_lsb << 15) | 1
    r0 = (1 << 31) | (15 << 27) | (n << 15) | (frac_msb << 3)
    fdev_actual = dev * (1 << dev_offset) * fres
    return dict(pfd_hz=pfd, fres_hz=fres, n=n, frac_msb=frac_msb, frac_lsb=frac_lsb, clk1=clk1,
                delay_word=delay_word, steps=steps, step_s=timer, dev_offset=dev_offset, dev=dev,
                fdev_hz=fdev_actual, bw_actual_hz=fdev_actual * steps, ramp_actual_s=steps * timer,
                words={"R7": r7, "R6": r6, "R5": r5, "R4": r4, "R3": r3, "R2": r2, "R1": r1, "R0": r0})


# ---- the IF band, per board --------------------------------------------------------------------------------
def if_edges(res_board: dict) -> dict:
    """The corners that bound the usable beat band of one board, from the rf-01 IF model result."""
    b = res_board["if_band"]
    return dict(analog_low_3db_hz=b["analog"]["low_3db_hz"], analog_high_3db_hz=b["analog"]["high_3db_hz"],
                fir_nominal_hz=lp.FW_HPF_HZ, fir_3db_hz=b["fir_corner_3db_hz"],
                nyquist_hz=b["output_nyquist_hz"], output_rate_hz=b["output_rate_hz"],
                adc_clock_hz=b["adc_clock_hz"], decimation=b["decimation"])


def window_rows(edges: dict, bw_hz: float, t_s: float) -> dict:
    """Range window at one chirp: nominal (400 kHz high-pass name to the 1 MHz output Nyquist) and the
    modelled -3 dB band (firmware FIR -3 dB corner to the analog IF -3 dB corner)."""
    lo_n, hi_n = range_window_m(bw_hz, t_s, edges["fir_nominal_hz"], edges["nyquist_hz"])
    lo_m, hi_m = range_window_m(bw_hz, t_s, edges["fir_3db_hz"], min(edges["analog_high_3db_hz"], edges["nyquist_hz"]))
    return dict(r_lo_nominal_m=lo_n, r_hi_nominal_m=hi_n, r_lo_3db_m=lo_m, r_hi_3db_m=hi_m)


# ======================================================================================================
# run
# ======================================================================================================
def _chirp_set(ts: dict) -> dict:
    """The chirps the figures mark: as built, the 250 us value, and the target set's."""
    bw = tgt.value(ts, "chirp_bandwidth_hz")
    t = tgt.params(ts).get("chirp_duration_s", {"value": 1e-3})["value"]
    open_t = tgt.params(ts).get("chirp_duration_s", {}).get("status") == "open"
    target = dict(label=f"REQ-01 band {bw / 1e6:g} MHz, ramp {_fmt_t(t)}" + (" (placeholder, open)" if open_t else ""),
                  t_s=t, gap_s=ASBUILT["gap_s"], bw_hz=bw,
                  f0_hz=tgt.value(ts, "freq_min_ghz") * 1e9, fs_out_hz=ASBUILT["fs_out_hz"])
    return {"asbuilt": ASBUILT, "host250": HOST_250US, "target": target}


def analyse(ts: dict) -> dict:
    """All numbers of the brief for a target set (plain data; the figures are drawn from it)."""
    chirps = _chirp_set(ts)
    boards = {b: lp.analyse_board(b, ts) for b in ("2rx", "1rx")}
    # the range and e.i.r.p. arithmetic is at the requirement (REQ-04, the target set): what the requirement buys, not a unit's
    # level; the typical of record (the survey cascade of analysis 33, ana-03 audit) is quoted beside it in the regulatory table
    p_tx = tgt.value(ts, "tx_power_dbm")
    p_tx_record = json.loads(SURVEY_JSON.read_text())["summary"]["tx_typ_5p8_dbm"]
    snr_det = lp.ASSUMED["snr_detect_db"][0]
    f_ref = lp.ASSUMED["f_ref_hz"][0]
    taps_hpf = lp.read_coe()
    taps_lp = lp.read_coe(FIR_LP_COE)
    folds = {"as_built": lp.fold_factors(f_ref, taps_hpf), "fir20_lowpass": lp.fold_factors(f_ref, taps_lp),
             "ideal": {"analog": 1.0, "adc": 1.0}}
    snr_ad9238 = adcn.snr_dbfs(70.3, -0.5)         # stages.csv adc_a snr_dbc 70.3 at -0.5 dBFS, as rf-01 reads it
    snr_ltc = adcn.v(adcn.LTC2292, "snr_db_ltc2294")

    out = dict(target_set=ts["name"], firmware_commit=FW_COMMIT, host_commit=HOST_COMMIT, chirps=chirps,
               tx_dbm=p_tx, snr_detect_db=snr_det, f_ref_hz=f_ref, folds=folds,
               estimates={k: list(v) for k, v in ESTIMATES.items()})
    # --- per board noise figure variants and IF edges ---
    nfs, edges = {}, {}
    for b, res in boards.items():
        path = "rx_p1" if b == "2rx" else "rx"
        nf = res["rx"][path]["nf"]
        v = {"rf_only": nf["to_mixer_output_db"]}
        for k, fo in folds.items():
            v[k] = nf_with_folds(nf, fo)
        if b == "2rx":
            for k, fo in folds.items():
                v[k + "_ltc2292"] = nf_with_adc_snr(nf, fo, snr_ad9238, snr_ltc)
        nfs[b] = v
        edges[b] = if_edges(res)
        out.setdefault("nf_inputs", {})[b] = {k: nf[k] for k in ("rf_gain_to_mixer_input_db", "to_mixer_output_db",
                                                                  "if_amp_excess_factor", "adc_excess_factor")}
    out["nf_db"] = nfs
    out["if_edges"] = edges
    # --- the chosen values (spec-01, REQ-01 to REQ-08) that the figures mark, and what each IF limit costs ---
    v = lambda k: tgt.value(ts, k)  # noqa: E731
    out["requirements"] = dict(
        f_min_hz=v("freq_min_ghz") * 1e9, f_max_hz=v("freq_max_ghz") * 1e9, bw_hz=v("chirp_bandwidth_hz"), if_min_hz=v("if_min_hz"),
        if_max_hz=v("if_max_hz"), if_max_stretch_hz=v("if_max_stretch_hz"), fs_hz=v("sample_rate_hz"), tx_dbm=v("tx_power_dbm"),
        speed_ms=v("platform_speed_ms"), prf_min_any_beam_hz=lim.doppler_prf_min_hz(v("platform_speed_ms"), lim.wavelength_m(ts)),
        use_case_range_m=lim.USE_CASE_RANGE_M)
    out["if_trade"] = [lim.if_trade(ts, f) for f in (1e6, v("if_max_hz"), v("if_max_stretch_hz"), 5e6)]
    out["model_check"] = {b: dict(as_built=boards[b]["rx"]["rx_p1" if b == "2rx" else "rx"]["nf"]["as_built_with_folding_db"],
                                  ideal=boards[b]["rx"]["rx_p1" if b == "2rx" else "rx"]["nf"]["with_if_amp_and_adc_db"])
                          for b in boards}
    out["compression_isolation_db"] = {
        b: dict(target_set_db=boards[b]["rx"]["rx_p1" if b == "2rx" else "rx"]["compression"]["isolation_db"],
                for_3db_margin_db=boards[b]["rx"]["rx_p1" if b == "2rx" else "rx"]["compression"]["isolation_for_3db_margin_db"])
        for b in boards}
    # --- beat, window, resolution, velocity for the named chirps ---
    rows = {}
    for key, c in chirps.items():
        r = dict(c)
        r["beat_hz_at"] = {m: beat_hz(m, c["bw_hz"], c["t_s"]) for m in (10, 50, 100, 200, 500, 1000)}
        r["range_res_m"] = range_resolution_m(c["bw_hz"])
        r["pri_s"] = pri_s(c["t_s"], c["gap_s"])
        r["prf_hz"] = prf_hz(c["t_s"], c["gap_s"])
        r["v_unamb_ms"] = unambiguous_velocity_ms(r["pri_s"])
        r["v_res_ms_n128"] = velocity_resolution_ms(r["pri_s"], 128)
        r["window"] = {b: window_rows(edges[b], c["bw_hz"], c["t_s"]) for b in boards}
        r["stream_mbyte_s"] = stream_rate_mbyte_s(c["fs_out_hz"], c["t_s"], c["gap_s"])
        r["adf4158"] = adf4158_words(c["f0_hz"], c["bw_hz"], c["t_s"], c["gap_s"])
        rows[key] = r
    out["chirp_rows"] = rows
    out["fw_stream_ceiling"] = dpath.firmware_ceiling()
    # --- radar equation grid ---
    grid = []
    for b in boards:
        for variant in ("as_built", "fir20_lowpass", "ideal"):
            nf_db = nfs[b][variant]
            for t in (100e-6, 250e-6, 500e-6, 1e-3):
                for g in GAINS_DBI:
                    for s in RCS_M2:
                        grid.append(dict(board=b, filter=variant, t_s=t, gain_dbi=g, rcs_m2=s, nf_db=nf_db,
                                         floor_dbm=floor_dbm(nf_db, t),
                                         max_range_m=max_range_m(p_tx, g, s, nf_db, t, snr_det),
                                         est_leak_max_range_m=max_range_m(p_tx, g, s, nf_db, t, snr_det,
                                                                          ESTIMATES["leak_phase_noise_dbm_hz"][0])))
    out["range_grid"] = grid
    # --- regulatory arithmetic (cited text is in docs and REGULATORY below; no verdict) ---
    reg = {"tx_dbm": p_tx_record, "tx_mw": dbm_to_mw(p_tx_record), "target_tx_dbm": tgt.value(ts, "tx_power_dbm"),
           "sweeps": {}}
    for key, c in chirps.items():
        reg["sweeps"][key] = dict(f0_hz=c["f0_hz"], f1_hz=c["f0_hz"] + c["bw_hz"], bw_hz=c["bw_hz"],
                                  inside_ism_hz=overlap_hz(c["f0_hz"], c["bw_hz"], ISM_HZ),
                                  inside_fcc247_hz=overlap_hz(c["f0_hz"], c["bw_hz"], FCC_247_HZ))
    reg["eirp_dbm"] = {g: eirp_dbm(p_tx, g) for g in GAINS_DBI}
    reg["quoted_limits_dbm"] = dict(
        etsi_en300440_eirp_dbm=mw_to_dbm(25.0), fcc247_conducted_dbm=mw_to_dbm(1000.0),
        fcc249_fundamental_eirp_equiv_dbm=eirp_from_field_dbm(0.050, 3.0))
    reg["ism_widest_sweep_hz"] = dict(ism=ISM_HZ[1] - ISM_HZ[0], fcc247=FCC_247_HZ[1] - FCC_247_HZ[0],
                                      res_ism_m=range_resolution_m(ISM_HZ[1] - ISM_HZ[0]),
                                      res_fcc247_m=range_resolution_m(FCC_247_HZ[1] - FCC_247_HZ[0]))
    out["regulatory"] = reg
    return out


def headline(d: dict) -> dict:
    """The numbers the report quotes, in one place."""
    ab, t250, tg_ = d["chirp_rows"]["asbuilt"], d["chirp_rows"]["host250"], d["chirp_rows"]["target"]
    g = {(r["board"], r["filter"], r["t_s"], r["gain_dbi"], r["rcs_m2"]): r for r in d["range_grid"]}
    return dict(
        asbuilt_chirp=dict(t_us=ab["t_s"] * 1e6, gap_us=ab["gap_s"] * 1e6, bw_mhz=ab["bw_hz"] / 1e6,
                           start_ghz=ab["f0_hz"] / 1e9, stop_ghz=(ab["f0_hz"] + ab["bw_hz"]) / 1e9,
                           slope_hz_per_s=ab["bw_hz"] / ab["t_s"], prf_hz=ab["prf_hz"], pri_us=ab["pri_s"] * 1e6),
        beat_khz_at_10_50_100_m={k: [ab["beat_hz_at"][m] / 1e3 for m in (10, 50, 100)] for k in ("asbuilt",)}
        | {"host250": [t250["beat_hz_at"][m] / 1e3 for m in (10, 50, 100)],
           "target": [tg_["beat_hz_at"][m] / 1e3 for m in (10, 50, 100)]},
        window_m={k: {b: d["chirp_rows"][k]["window"][b] for b in d["if_edges"]} for k in d["chirp_rows"]},
        range_res_m={k: d["chirp_rows"][k]["range_res_m"] for k in d["chirp_rows"]},
        v_unamb_ms={k: d["chirp_rows"][k]["v_unamb_ms"] for k in d["chirp_rows"]},
        v_res_ms_n128={k: d["chirp_rows"][k]["v_res_ms_n128"] for k in d["chirp_rows"]},
        max_range_1m2_10dbi_m={
            f"{b}_{f}_T{int(t * 1e6)}us": g[(b, f, t, 10.0, 1.0)]["max_range_m"]
            for b in ("2rx", "1rx") for f in ("as_built", "ideal") for t in (100e-6, 1e-3)},
        nf_db=d["nf_db"],
        floor_dbm_hz={b: {k: lp.noise_floor_dbm(1.0, v) for k, v in d["nf_db"][b].items()} for b in d["nf_db"]},
        stream_ceiling_mbyte_s=d["fw_stream_ceiling"]["ctrl_ceiling_mbyte_s"])


# ======================================================================================================
# output
# ======================================================================================================
def _csv(path: Path, header: list[str], rows: list[list]):
    with path.open("w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def _r(x, n=4):
    return round(float(x), n)


def _fmt_t(t):
    return f"{t * 1e6:g} us" if t < 1e-3 else f"{t * 1e3:g} ms"


def write_outputs(d: dict, out: Path, ts: dict) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    ch = d["chirp_rows"]
    ed = d["if_edges"]["2rx"]
    tgt_c = ch["target"]
    rq = d["requirements"]
    title_set = f"target set '{d['target_set']}'"

    def save(fig, stem):
        p = out / f"{stem}.png"
        fig.tight_layout()
        fig.savefig(p, dpi=130)
        plt.close(fig)
        files.append(p)

    # ---- 1. beat frequency against range ---------------------------------------------------------
    ranges = np.logspace(0, math.log10(2000), 120)
    grid_rows = []
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    for ax, (mode, label) in zip(axs, (("T", f"chirp time, bandwidth {tgt_c['bw_hz'] / 1e6:g} MHz"),
                                       ("B", f"bandwidth, chirp time {_fmt_t(tgt_c['t_s'])}"))):
        values = T_GRID_S if mode == "T" else B_GRID_HZ
        for v in values:
            t, bw = (v, tgt_c["bw_hz"]) if mode == "T" else (tgt_c["t_s"], v)
            f = [beat_hz(r, bw, t) / 1e6 for r in ranges]
            ax.loglog(ranges, f, label=_fmt_t(v) if mode == "T" else f"{v / 1e6:g} MHz", lw=1.3)
        if mode == "T":
            ax.loglog(ranges, [beat_hz(r, ASBUILT["bw_hz"], ASBUILT["t_s"]) / 1e6 for r in ranges], "k--", lw=2,
                      label="as built 100 us / 800 MHz")
            ax.loglog(ranges, [beat_hz(r, HOST_250US["bw_hz"], HOST_250US["t_s"]) / 1e6 for r in ranges], "k:", lw=2,
                      label="250 us / 800 MHz")
        for fl, txt, col, k, lw in ((ed["fir_nominal_hz"], "as built: 400 kHz high-pass", "tab:red", 1.07, 1),
                                    (ed["analog_high_3db_hz"], f"as built: analog IF -3 dB {ed['analog_high_3db_hz'] / 1e3:.0f} kHz", "tab:orange", 0.80, 1),
                                    (ed["nyquist_hz"], "as built: output Nyquist 1 MHz", "tab:purple", 1.10, 1),
                                    (rq["if_max_hz"], f"REQ-02 IF maximum {rq['if_max_hz'] / 1e6:g} MHz", "tab:green", 1.08, 2.2),
                                    (rq["if_max_stretch_hz"], f"REQ-02 goal {rq['if_max_stretch_hz'] / 1e6:g} MHz", "tab:olive", 1.08, 1.6),
                                    (rq["if_min_hz"], f"REQ-02 IF minimum {rq['if_min_hz'] / 1e3:g} kHz", "tab:green", 1.08, 2.2)):
            ax.axhline(fl / 1e6, color=col, lw=lw, alpha=.8)
            ax.text(1.1, fl / 1e6 * k, txt, color=col, fontsize=7)
        ax.set_xlabel("range (m)")
        ax.set_title(label, fontsize=9)
        ax.grid(True, which="both", alpha=.3)
        ax.legend(fontsize=7, ncol=2, loc="lower right")
    axs[0].set_ylabel("beat frequency (MHz)")
    fig.suptitle(f"Beat frequency against range ({title_set})", fontsize=10)
    save(fig, "beat_vs_range")
    for t in T_GRID_S:
        for bw in B_GRID_HZ:
            for r in (5, 10, 20, 50, 100, 200, 500, 1000, 1500):
                grid_rows.append([t * 1e6, bw / 1e6, r, _r(beat_hz(r, bw, t))])
    for k, c in (("as_built", ASBUILT), ("host250", HOST_250US)):
        for r in (10, 50, 100):
            grid_rows.append([c["t_s"] * 1e6, c["bw_hz"] / 1e6, r, _r(beat_hz(r, c["bw_hz"], c["t_s"]))])
    p = out / "beat_vs_range.csv"
    _csv(p, ["chirp_time_us", "bandwidth_mhz", "range_m", "beat_hz"], grid_rows)
    files.append(p)

    # ---- 2. IF response and range window ----------------------------------------------------------
    taps = lp.read_coe()
    taps_lp = lp.read_coe(FIR_LP_COE)
    fs = np.logspace(4, math.log10(2e7), 220)
    ana = np.array([lp.if_gain_db(f) for f in fs])
    firh = np.array([20 * math.log10(lp.fir_gain(f, taps)) for f in fs])
    firl = np.array([20 * math.log10(lp.fir_gain(f, taps_lp)) for f in fs])
    ana_n = ana - lp.if_gain_db(100e3)
    firh_n = firh - 20 * math.log10(lp.fir_gain(10e6, taps))
    firl_n = firl - 20 * math.log10(lp.fir_gain(7e5, taps_lp))
    fig, ax = plt.subplots(figsize=(8, 4.6))
    ax.semilogx(fs / 1e6, ana_n, label="analog IF (L12/L13, C13, LT6232), re 100 kHz")
    ax.semilogx(fs / 1e6, firh_n, label="firmware FIR as built (high-pass), re 10 MHz")
    ax.semilogx(fs / 1e6, ana_n + firh_n, "k", lw=2, label="analog + firmware FIR")
    ax.semilogx(fs / 1e6, firl_n, "g--", label="firmware fir20.coe (low-pass), re 700 kHz (not loaded today)")
    ax.axvspan(ed["fir_nominal_hz"] / 1e6, ed["nyquist_hz"] / 1e6, color="tab:blue", alpha=.12, label="nominal window 0.4 to 1 MHz")
    ax.axvline(ed["nyquist_hz"] / 1e6, color="tab:purple", lw=1)
    ax.axvspan(rq["if_min_hz"] / 1e6, rq["if_max_hz"] / 1e6, color="tab:green", alpha=.13,
               label=f"REQ-02 IF band {rq['if_min_hz'] / 1e3:g} kHz to {rq['if_max_hz'] / 1e6:g} MHz")
    ax.axvline(rq["if_max_stretch_hz"] / 1e6, color="tab:olive", lw=1.5, ls="--", label=f"REQ-02 goal {rq['if_max_stretch_hz'] / 1e6:g} MHz")
    ax.axvline(rq["fs_hz"] / 2e6, color="tab:green", lw=1.5, label=f"Nyquist of the REQ-03 rate {rq['fs_hz'] / 1e6:g} MSPS")
    ax.set_ylim(-70, 15)
    ax.set_xlabel("beat frequency before decimation (MHz); the as-built output Nyquist is 1 MHz")
    ax.set_ylabel("gain (dB)")
    ax.grid(True, which="both", alpha=.3)
    ax.legend(fontsize=7, loc="lower left")
    ax.set_title("IF response and firmware filters against the requirement (the IF network is the same on both boards)", fontsize=9)
    save(fig, "if_response")
    _csv(out / "if_response.csv", ["freq_hz", "analog_db_re_100khz", "fir_hpf_asbuilt_db_re_10mhz", "fir20_lowpass_db_re_700khz",
                                   "analog_plus_hpf_db"],
         [[_r(f, 1), _r(a, 3), _r(h, 3), _r(lw, 3), _r(a + h, 3)] for f, a, h, lw in zip(fs, ana_n, firh_n, firl_n)])
    files.append(out / "if_response.csv")

    win_rows, bars = [], []
    for T in T_GRID_S:
        for bw in (150e6, 300e6, 800e6):
            for b in d["if_edges"]:
                w = window_rows(d["if_edges"][b], bw, T)
                win_rows.append([b, T * 1e6, bw / 1e6] + [_r(w[k], 2) for k in ("r_lo_nominal_m", "r_hi_nominal_m",
                                                                                  "r_lo_3db_m", "r_hi_3db_m")])
    for key, c in ch.items():
        for b in d["if_edges"]:
            w = c["window"][b]
            win_rows.append([b, c["t_s"] * 1e6, c["bw_hz"] / 1e6] + [_r(w[k], 2) for k in ("r_lo_nominal_m", "r_hi_nominal_m",
                                                                                            "r_lo_3db_m", "r_hi_3db_m")])
    _csv(out / "range_window.csv", ["board", "chirp_time_us", "bandwidth_mhz", "r_lo_nominal_m", "r_hi_nominal_m",
                                     "r_lo_3db_m", "r_hi_3db_m"], win_rows)
    files.append(out / "range_window.csv")
    rw = []
    for T in T_GRID_S:
        for bw in (150e6, 300e6, 800e6):
            lo, hi = range_window_m(bw, T, rq["if_min_hz"], rq["if_max_hz"])
            _, hi3 = range_window_m(bw, T, rq["if_min_hz"], rq["if_max_stretch_hz"])
            rw.append([T * 1e6, bw / 1e6, _r(lo, 2), _r(hi, 1), _r(hi3, 1)])
    _csv(out / "req_window.csv", ["chirp_time_us", "bandwidth_mhz", "r_at_if_min_m", "r_at_if_max_m", "r_at_if_max_stretch_m"], rw)
    files.append(out / "req_window.csv")
    fig, ax = plt.subplots(figsize=(9, 5))
    labels, y = [], 0
    for T in T_GRID_S:
        for bw in (300e6, 800e6):
            w = window_rows(d["if_edges"]["2rx"], bw, T)
            ax.barh(y, w["r_hi_nominal_m"] - w["r_lo_nominal_m"], left=w["r_lo_nominal_m"], color="tab:blue", alpha=.5, height=.6)
            ax.barh(y, w["r_hi_3db_m"] - w["r_lo_3db_m"], left=w["r_lo_3db_m"], color="tab:blue", height=.3)
            r_lo, r_hi = range_window_m(bw, T, rq["if_min_hz"], rq["if_max_hz"])
            ax.barh(y + .33, r_hi - r_lo, left=r_lo, color="tab:green", height=.16)
            labels.append(f"{_fmt_t(T)}, {bw / 1e6:g} MHz")
            y += 1
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=7)
    ax.set_xscale("log")
    ax.set_xlabel("range (m); blue, as built: light 0.4 to 1 MHz nominal, dark modelled -3 dB band; "
                  f"green, REQ-02: {rq['if_min_hz'] / 1e3:g} kHz to {rq['if_max_hz'] / 1e6:g} MHz")
    ax.set_title("Range window by chirp: as built and the REQ-02 IF band (2-RX; the 1-RX IF network is the same)", fontsize=9)
    ax.grid(True, which="both", axis="x", alpha=.3)
    save(fig, "range_window")

    # ---- 3. range resolution ---------------------------------------------------------------------
    bws = np.logspace(math.log10(10e6), math.log10(1e9), 100)
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    ax.loglog(bws / 1e6, [range_resolution_m(b) for b in bws], lw=2)
    for bw, txt in ((150e6, "150 MHz = whole 5.725-5.875 GHz"), (125e6, ""), (300e6, "300 MHz (REQ-01, the chosen band)"),
                    (800e6, "800 MHz (as built host default)")):
        if txt:
            ax.plot([bw / 1e6], [range_resolution_m(bw)], "o")
            ax.annotate(f"{txt}: {range_resolution_m(bw):.3f} m", (bw / 1e6, range_resolution_m(bw)), fontsize=7,
                        xytext=(5, 6), textcoords="offset points")
    ax.set_xlabel("chirp bandwidth (MHz)")
    ax.set_ylabel("range resolution c / 2B (m)")
    ax.grid(True, which="both", alpha=.3)
    ax.set_title("Range resolution against bandwidth (derived, not set)", fontsize=9)
    save(fig, "range_resolution")
    _csv(out / "range_resolution.csv", ["bandwidth_mhz", "range_resolution_m"],
         [[b / 1e6, _r(range_resolution_m(b), 4)] for b in (10e6, 25e6, 50e6, 75e6, 100e6, 125e6, 150e6, 200e6, 250e6, 300e6,
                                                           400e6, 500e6, 800e6, 1000e6)])
    files.append(out / "range_resolution.csv")

    # ---- 4. repetition and velocity --------------------------------------------------------------
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.4))
    pris = np.logspace(math.log10(50e-6), math.log10(5e-3), 80)
    axs[0].loglog(pris * 1e6, [unambiguous_velocity_ms(p) for p in pris], lw=2)
    for key, c in ch.items():
        axs[0].plot([c["pri_s"] * 1e6], [c["v_unamb_ms"]], "o")
        axs[0].annotate(f"{key}: {c['v_unamb_ms']:.1f} m/s", (c["pri_s"] * 1e6, c["v_unamb_ms"]), fontsize=7,
                        xytext=(5, 5), textcoords="offset points")
    axs[0].axhline(rq["speed_ms"], color="tab:green", lw=1.5)
    axs[0].axvline(1e6 / rq["prf_min_any_beam_hz"], color="tab:green", lw=1.5, ls="--")
    axs[0].text(52, rq["speed_ms"] * 1.06, f"REQ-08 planning speed {rq['speed_ms']:g} m/s", color="tab:green", fontsize=7)
    axs[0].text(1e6 / rq["prf_min_any_beam_hz"] * 0.95, 2.8, f"longest interval for any beam at {rq['speed_ms']:g} m/s: "
                f"{1e6 / rq['prf_min_any_beam_hz']:.0f} us ({rq['prf_min_any_beam_hz']:.0f} Hz)", color="tab:green", fontsize=7, rotation=90,
                ha="right", va="bottom")
    axs[0].set_xlabel("chirp repetition interval (us)")
    axs[0].set_ylabel("unambiguous velocity, +/- (m/s)")
    axs[0].grid(True, which="both", alpha=.3)
    for p in PRI_GRID_S:
        axs[1].loglog(N_CHIRPS, [velocity_resolution_ms(p, n) for n in N_CHIRPS], marker="o", ms=3, label=f"PRI {_fmt_t(p)}")
    axs[1].set_xlabel("chirps per frame N")
    axs[1].set_ylabel("velocity resolution (m/s)")
    axs[1].grid(True, which="both", alpha=.3)
    axs[1].legend(fontsize=7)
    fig.suptitle("Unambiguous velocity lambda/(4 PRI) and velocity resolution lambda/(2 N PRI) at 5.8 GHz", fontsize=9)
    save(fig, "velocity")
    vrows = [[_r(p * 1e6, 1), _r(1 / p, 1), _r(unambiguous_velocity_ms(p), 3)] + [_r(velocity_resolution_ms(p, n), 4) for n in N_CHIRPS]
             for p in PRI_GRID_S + [c["pri_s"] for c in ch.values()]]
    _csv(out / "velocity.csv", ["pri_us", "prf_hz", "v_unamb_ms"] + [f"v_res_ms_n{n}" for n in N_CHIRPS], vrows)
    files.append(out / "velocity.csv")

    # ---- 5. maximum range against gain and RCS ---------------------------------------------------
    t_plot = tgt_c["t_s"]
    fig, axs = plt.subplots(1, 4, figsize=(15, 4.6), sharey=True)
    gg = np.linspace(4, 22, 40)
    for ax, s in zip(axs, RCS_M2):
        for b, ls in (("2rx", "-"), ("1rx", ":")):
            for variant, col in (("as_built", "tab:red"), ("ideal", "tab:green")):
                nf_db = d["nf_db"][b][variant]
                ax.semilogy(gg, [max_range_m(d["tx_dbm"], g, s, nf_db, t_plot, d["snr_detect_db"]) for g in gg], ls, color=col,
                            label=f"{b} {'as built' if variant == 'as_built' else 'band-limited'}")
        nf_db = d["nf_db"]["2rx"]["as_built"]
        ax.semilogy(gg, [max_range_m(d["tx_dbm"], g, s, nf_db, t_plot, d["snr_detect_db"],
                                     ESTIMATES["leak_phase_noise_dbm_hz"][0]) for g in gg], "--", color="tab:blue",
                    label="ESTIMATE 2rx as built + leakage phase noise")
        for g in GAINS_DBI:
            ax.axvline(g, color="grey", lw=.5, alpha=.5)
        ax.set_title(f"RCS {s:g} m$^2$", fontsize=9)
        ax.set_xlabel("antenna gain, TX and RX each (dBi)")
        ax.grid(True, which="both", alpha=.3)
    axs[0].set_ylabel("maximum range (m)")
    axs[0].legend(fontsize=6)
    hi = range_from_beat_m(rq["if_max_hz"], tgt_c["bw_hz"], t_plot)
    for ax in axs:
        ax.axhline(hi, color="tab:green", lw=1.5)
    axs[3].text(4.2, hi * 1.08, f"REQ-02 IF window top {hi:.0f} m at this ramp ({rq['if_max_hz'] / 1e6:g} MHz)", color="tab:green", fontsize=7)
    fig.suptitle(f"Illustration, not a requirement (range and antennas are the user's link budget): radar equation with TX "
                 f"{d['tx_dbm']:.1f} dBm (REQ-04), SNR {d['snr_detect_db']:g} dB (rf-01 assumption), placeholder ramp {_fmt_t(t_plot)}", fontsize=9)
    save(fig, "max_range")
    _csv(out / "max_range.csv", ["board", "filter", "chirp_time_us", "gain_dbi", "rcs_m2", "nf_db", "floor_dbm", "max_range_m",
                                  "ESTIMATE_leak_limited_max_range_m"],
         [[r["board"], r["filter"], r["t_s"] * 1e6, r["gain_dbi"], r["rcs_m2"], _r(r["nf_db"], 3), _r(r["floor_dbm"], 2),
           _r(r["max_range_m"], 1), _r(r["est_leak_max_range_m"], 1)] for r in d["range_grid"]])
    files.append(out / "max_range.csv")

    # ---- 6. noise floor --------------------------------------------------------------------------
    fig, axs = plt.subplots(1, 2, figsize=(11.5, 4.6))
    ts_ = np.logspace(math.log10(50e-6), math.log10(2e-3), 40)
    for b, col in (("2rx", "tab:blue"), ("1rx", "tab:orange")):
        for variant, ls in (("as_built", "-"), ("fir20_lowpass", "-."), ("ideal", ":")):
            nf_db = d["nf_db"][b][variant]
            axs[0].semilogx(ts_ * 1e6, [floor_dbm(nf_db, t) for t in ts_], ls, color=col,
                            label=f"{b} {variant.replace('_', ' ')} (NF {nf_db:.1f} dB)")
    axs[0].semilogx(ts_ * 1e6, [floor_dbm(d["nf_db"]["2rx"]["as_built"], t, ESTIMATES["leak_phase_noise_dbm_hz"][0]) for t in ts_],
                    "--", color="k", label="ESTIMATE 2rx as built + leakage phase noise")
    axs[0].set_xlabel("chirp time (us); bin width 1/T")
    axs[0].set_ylabel("noise floor at the antenna port in one range bin (dBm)")
    axs[0].grid(True, which="both", alpha=.3)
    axs[0].legend(fontsize=6)
    names, vals = [], []
    for b in ("2rx", "1rx"):
        for variant in ("as_built", "fir20_lowpass", "ideal", "rf_only"):
            names.append(f"{b}\n{variant.replace('_', ' ')}")
            vals.append(d["nf_db"][b][variant])
    axs[1].bar(range(len(vals)), vals, color=["tab:red", "tab:olive", "tab:green", "grey"] * 2)
    axs[1].set_xticks(range(len(vals)))
    axs[1].set_xticklabels(names, fontsize=6)
    axs[1].set_ylabel("receive noise figure (dB)")
    for i, v in enumerate(vals):
        axs[1].text(i, v + .2, f"{v:.1f}", ha="center", fontsize=7)
    axs[1].set_title("NF to the ADC output: firmware high-pass only, fir20.coe low-pass, ideal band-limit, RF only", fontsize=8)
    fig.suptitle("Receive noise floor (rf-01 model, AD9238 on the 2-RX as drawn today, AD9237 on the 1-RX)", fontsize=9)
    save(fig, "noise_floor")
    nrows = []
    for b in d["nf_db"]:
        for k, v in d["nf_db"][b].items():
            nrows.append([b, k, _r(v, 3), _r(lp.noise_floor_dbm(1.0, v), 2)] + [_r(floor_dbm(v, t), 2) for t in (100e-6, 250e-6, 1e-3)])
    _csv(out / "noise_floor.csv", ["board", "filter", "nf_db", "floor_dbm_per_hz", "floor_dbm_bin_100us", "floor_dbm_bin_250us",
                                    "floor_dbm_bin_1ms"], nrows)
    files.append(out / "noise_floor.csv")

    # ---- 7. ISM band -----------------------------------------------------------------------------
    reg = d["regulatory"]
    fig, ax = plt.subplots(figsize=(10, 3.4))
    ax.axvspan(ISM_HZ[0] / 1e9, ISM_HZ[1] / 1e9, color="tab:green", alpha=.2, label="5.725-5.875 GHz (ETSI Table 1, FCC 15.249)")
    ax.axvspan(FCC_247_HZ[0] / 1e9, FCC_247_HZ[1] / 1e9, ymin=0, ymax=.35, color="tab:blue", alpha=.3, label="5.725-5.850 GHz (FCC 15.247 title)")
    for i, (key, s) in enumerate(reg["sweeps"].items()):
        ax.hlines(1 + i, s["f0_hz"] / 1e9, s["f1_hz"] / 1e9, lw=6, color=("k", "tab:gray", "tab:red")[i])
        ax.text(s["f0_hz"] / 1e9, 1.12 + i, f"{ch[key]['label']}: {s['f0_hz'] / 1e9:g}-{s['f1_hz'] / 1e9:g} GHz, "
                f"{s['inside_ism_hz'] / 1e6:.0f} of {s['bw_hz'] / 1e6:.0f} MHz inside", fontsize=7)
    ax.set_ylim(0.4, 4.2)
    ax.set_yticks([])
    ax.set_xlabel("frequency (GHz)")
    ax.legend(fontsize=7, loc="upper right")
    ax.set_title("Configured sweeps against the allocation (arithmetic only; limits are cited in docs, not interpreted)", fontsize=9)
    save(fig, "ism_band")
    rr = [["sweep", "start_ghz", "stop_ghz", "bandwidth_mhz", "inside_5725_5875_mhz", "inside_5725_5850_mhz"]]
    for key, s in reg["sweeps"].items():
        rr.append([key, s["f0_hz"] / 1e9, s["f1_hz"] / 1e9, s["bw_hz"] / 1e6, _r(s["inside_ism_hz"] / 1e6, 3), _r(s["inside_fcc247_hz"] / 1e6, 3)])
    _csv(out / "ism_band.csv", rr[0], rr[1:])
    files.append(out / "ism_band.csv")
    erow = [["quantity", "dbm", "mw", "source"],
            ["TX power at the SMA, typical of record at 5.8 GHz", _r(reg["tx_dbm"], 2), _r(reg["tx_mw"], 1),
             "analysis/33_rf_chain sim/survey_cascade.json summary.tx_typ_5p8_dbm"],
            ["TX power, target set", reg["target_tx_dbm"], _r(dbm_to_mw(reg["target_tx_dbm"]), 1), "target set"]]
    for g, e in reg["eirp_dbm"].items():
        erow.append([f"e.i.r.p. at {g:g} dBi (TX power plus gain, no loss)", _r(e, 2), _r(dbm_to_mw(e), 1), "arithmetic"])
    erow += [["quoted: ETSI EN 300 440 Table 2, 5 725-5 875 MHz, e.i.r.p.", _r(reg["quoted_limits_dbm"]["etsi_en300440_eirp_dbm"], 2), 25.0,
              "ETSI EN 300 440 V2.1.1 (2017-03) clause 4.2.2.4"],
             ["quoted: FCC 15.247(b)(3), conducted, digital modulation", _r(reg["quoted_limits_dbm"]["fcc247_conducted_dbm"], 2), 1000.0,
              "47 CFR 15.247(b)(3); (b)(4) reduces by the antenna gain over 6 dBi"],
             ["quoted: FCC 15.249(a), 50 mV/m at 3 m, as e.i.r.p. P=(Ed)^2/30", _r(reg["quoted_limits_dbm"]["fcc249_fundamental_eirp_equiv_dbm"], 2),
              _r(dbm_to_mw(reg["quoted_limits_dbm"]["fcc249_fundamental_eirp_equiv_dbm"]), 3), "47 CFR 15.249(a), (c); conversion is arithmetic"]]
    _csv(out / "power_vs_quoted_limits.csv", erow[0], erow[1:])
    files.append(out / "power_vs_quoted_limits.csv")

    # ---- firmware chirp registers --------------------------------------------------------------------
    regrows = []
    for key, c in ch.items():
        a = c["adf4158"]
        regrows.append([key, c["t_s"] * 1e6, c["gap_s"] * 1e6, c["bw_hz"] / 1e6, c["f0_hz"] / 1e9, a["pfd_hz"] / 1e6, a["n"], a["frac_msb"],
                        a["frac_lsb"], a["clk1"], a["delay_word"], a["steps"], a["dev_offset"], a["dev"], _r(a["fdev_hz"], 1),
                        _r(a["bw_actual_hz"] / 1e6, 4)] + [f"0x{a['words'][r]:08X}" for r in ("R7", "R6", "R5", "R4", "R3", "R2", "R1", "R0")])
    _csv(out / "firmware_chirp_registers.csv",
         ["chirp", "ramp_us", "delay_us", "bandwidth_mhz", "start_ghz", "pfd_mhz", "N", "frac_msb", "frac_lsb", "clk1", "delay_word", "steps",
          "dev_offset", "dev", "step_dev_hz", "bandwidth_actual_mhz", "R7", "R6", "R5", "R4", "R3", "R2", "R1", "R0"], regrows)
    files.append(out / "firmware_chirp_registers.csv")

    # ---- the IF-max trade: what each IF limit costs for the use case (not a requirement) -----------------
    ts_ = ts
    f_grid = np.logspace(math.log10(0.5e6), math.log10(6e6), 60)
    tr = [lim.if_trade(ts_, f) for f in f_grid]
    fig, axs = plt.subplots(1, 3, figsize=(13, 4.2))
    axs[0].loglog(f_grid / 1e6, [x["t_s"] * 1e3 for x in tr], lw=2)
    axs[0].set_ylabel("shortest ramp time (ms)")
    axs[1].semilogx(f_grid / 1e6, [x["prf_hz"] for x in tr], lw=2, label="repetition rate at that ramp")
    axs[1].axhline(rq["prf_min_any_beam_hz"], color="tab:green", ls="--", label=f"any beam: {rq['prf_min_any_beam_hz']:.0f} Hz")
    axs[1].set_ylabel("repetition rate (Hz)")
    axs[1].legend(fontsize=7)
    axs[2].semilogx(f_grid / 1e6, [x["beam_deg"] for x in tr], lw=2)
    axs[2].set_ylabel("widest antenna beam the rate samples (degrees)")
    for ax in axs:
        for f, c, t in ((rq["if_max_hz"], "tab:green", "REQ-02"), (rq["if_max_stretch_hz"], "tab:olive", "goal")):
            ax.axvline(f / 1e6, color=c, lw=1.5)
        ax.set_xlabel("IF maximum (MHz)")
        ax.set_xticks([0.5, 1, 2, 3, 5])
        ax.xaxis.set_major_formatter(plt.ScalarFormatter())
        ax.xaxis.set_minor_formatter(plt.NullFormatter())
        ax.grid(True, which="both", alpha=.3)
    axs[0].set_yticks([0.7, 1, 2, 4, 8])
    axs[0].yaxis.set_major_formatter(plt.ScalarFormatter())
    axs[0].yaxis.set_minor_formatter(plt.NullFormatter())
    fig.suptitle(f"What each IF limit costs for the use case: {rq['use_case_range_m'] / 1e3:g} km at {rq['bw_hz'] / 1e6:g} MHz, "
                 f"{ASBUILT['gap_s'] * 1e6:g} us gap, {rq['speed_ms']:g} m/s (a use case, not a requirement)", fontsize=9)
    save(fig, "if_max_trade")
    _csv(out / "if_max_trade.csv", ["if_max_mhz", "ramp_time_ms", "repetition_rate_hz", "widest_beam_deg", "sample_rate_msps", "host_stream_mb_s"],
         [[x["f_if_hz"] / 1e6, _r(x["t_s"] * 1e3, 3), _r(x["prf_hz"], 0), "any" if x["any_beam"] else _r(x["beam_deg"], 0),
           _r(x["fs_actual_hz"] / 1e6, 2), _r(x["stream_mbyte_s"], 1)] for x in d["if_trade"]])   # integer decimation of 40 MSPS
    files.append(out / "if_max_trade.csv")

    # ---- headline json ---------------------------------------------------------------------------
    h = headline(d)
    jp = out / "capability.json"
    jp.write_text(json.dumps(dict(headline=h, estimates=d["estimates"], firmware_commit=d["firmware_commit"],
                                  host_commit=d["host_commit"], target_set=d["target_set"], regulatory=d["regulatory"],
                                  if_edges=d["if_edges"], fw_stream_ceiling=d["fw_stream_ceiling"],
                                  compression_isolation_db=d["compression_isolation_db"], model_check=d["model_check"]),
                         indent=1, sort_keys=True, default=float) + "\n")
    files.append(jp)
    return files


def run(target_name: str = "default", out: Path | None = None, write: bool = True):
    ts = tgt.load(target_name)
    d = analyse(ts)
    if write:
        out = out or (HERE / "capability" if target_name == "default" else HERE / "build" / target_name)
        write_outputs(d, out, ts)
    return d


def format_summary(d: dict) -> str:
    h = headline(d)
    a = h["asbuilt_chirp"]
    L = [f"capability brief, target set '{d['target_set']}', firmware {d['firmware_commit'][:7]}, host script {d['host_commit'][:7]}",
         f"as built chirp: {a['t_us']:g} us ramp + {a['gap_us']:g} us delay, {a['bw_mhz']:g} MHz from {a['start_ghz']:g} GHz, PRF {a['prf_hz']:.0f} Hz",
         "beat at 10/50/100 m (kHz), as built: " + ", ".join(f"{x:.0f}" for x in h["beat_khz_at_10_50_100_m"]["asbuilt"])]
    for k in ("asbuilt", "host250", "target"):
        w = d["chirp_rows"][k]["window"]["2rx"]
        L.append(f"window [{k}]: nominal {w['r_lo_nominal_m']:.1f} to {w['r_hi_nominal_m']:.1f} m, modelled -3 dB "
                 f"{w['r_lo_3db_m']:.1f} to {w['r_hi_3db_m']:.1f} m; resolution {h['range_res_m'][k]:.3f} m; "
                 f"v_unamb {h['v_unamb_ms'][k]:.1f} m/s")
    for b, v in d["nf_db"].items():
        L.append(f"NF {b}: " + ", ".join(f"{k} {x:.2f}" for k, x in v.items()))
    L.append("max range, 1 m2 and 10 dBi: " + ", ".join(f"{k} {x:.0f} m" for k, x in h["max_range_1m2_10dbi_m"].items()))
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--targets", default="default")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--print", action="store_true", help="print the summary only; write nothing")
    a = ap.parse_args(argv)
    try:
        d = run(a.targets, a.out, write=not a.print)
    except tgt.TargetError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(format_summary(d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
