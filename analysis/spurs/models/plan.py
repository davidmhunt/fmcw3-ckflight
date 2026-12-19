"""SPR-01: Frequency plan — every periodic source on the 2-RX board against the IF and RF bands, aliasing included.

Pure functions only; reads nothing from disk unless called via `analyse(...)` with inputs from `inputs.py`.
Checks:
  1. Harmonics of every source (bucks U17-U19 with spread and U17 fold-back; Y2/U6/FPGA/ADC 40 MHz; FPGA 100 MHz;
     USB Y1 12 MHz, FT2232H 60 MHz CLKOUT & 480 MHz PLL; ADF4158 PFD 40 MHz main & 20 MHz special; chirp PRF;
     TX-RX leakage beat) up to stated orders.
  2. Aliasing through the 40 MSPS ADC (Nyquist 20 MHz), then the as-built decimate-by-20 FIR (output 2 MSPS,
     Nyquist 1 MHz) and the REQ-03 required 5 MSPS (Nyquist 2.5 MHz) / 8 MSPS stretch (Nyquist 4 MHz) rates.
  3. Direct coincidence and chirp-mixing products against:
     - IF band of REQ-02: 20 kHz to 2 MHz (and 3 MHz stretch goal), plus as-built decimated passband 20 kHz to 1 MHz.
     - ISM RF band: passed in by the caller (5.725 to 5.875 GHz of spec/regulatory.md).
     - Chirp bands (as-built 5.20 to 6.00 GHz; planning 5.60 to 5.90 GHz) and 2x chirp bands.
"""
from __future__ import annotations

from typing import Any

# Stated harmonic orders for IF/ADC/decimator coincidence checks
BUCK_MAX_HARMONIC = 10
CLOCK_IF_MAX_HARMONIC = 10


def fold_freq(f_hz: float, fs_hz: float) -> float:
    """Fold a real tone at `f_hz` into the first Nyquist zone [0, fs_hz / 2] of sample rate `fs_hz`."""
    if fs_hz <= 0:
        raise ValueError("fs_hz must be positive")
    r = abs(float(f_hz)) % float(fs_hz)
    return r if r <= 0.5 * fs_hz else fs_hz - r


def fold_interval(lo_hz: float, hi_hz: float, fs_hz: float) -> list[tuple[float, float]]:
    """The image of the interval [lo, hi] under `fold_freq` at `fs_hz`: the intervals of [0, fs/2] it covers (a reflection per half sample rate)."""
    half = fs_hz / 2.0
    out: list[tuple[float, float]] = []
    for k in range(int(lo_hz // half), int(hi_hz // half) + 1):
        s, e = max(lo_hz, k * half), min(hi_hz, (k + 1) * half)
        if e < s:
            continue
        a, b = s - k * half, e - k * half
        out.append((a, b) if k % 2 == 0 else (half - b, half - a))
    return out


def folded_overlaps(lo_hz: float, hi_hz: float, fs_hz: float, b0: float, b1: float) -> bool:
    """True when the interval [lo, hi], folded at `fs_hz`, covers any of [b0, b1]."""
    return any(interval_overlaps(a, b, b0, b1) for a, b in fold_interval(lo_hz, hi_hz, fs_hz))


def in_band(f_hz: float, f_min_hz: float, f_max_hz: float) -> bool:
    """True when `f_hz` falls inside [f_min_hz, f_max_hz] inclusive."""
    return f_min_hz <= f_hz <= f_max_hz


def interval_overlaps(a0: float, a1: float, b0: float, b1: float) -> bool:
    """True when [a0, a1] and [b0, b1] have a non-empty intersection."""
    return max(a0, b0) <= min(a1, b1)


def _rf_harmonics_in_band(f_fund_hz: float, band_min_hz: float, band_max_hz: float) -> list[dict[str, Any]]:
    """All integer harmonics n * f_fund_hz inside [band_min_hz, band_max_hz]."""
    if f_fund_hz <= 0:
        return []
    n_min = max(1, int(band_min_hz // f_fund_hz))
    while n_min * f_fund_hz < band_min_hz:
        n_min += 1
    n_max = int(band_max_hz // f_fund_hz)
    return [{"n": n, "f_hz": n * f_fund_hz} for n in range(n_min, n_max + 1)]


def _hz(f: float) -> str:
    return f"{f / 1e9:.3f} GHz" if f >= 1e9 else (f"{f / 1e6:.3f} MHz" if f >= 1e6 else f"{f / 1e3:.2f} kHz")


def analyse(
    *,
    bucks: dict[str, dict[str, Any]],
    clocks: dict[str, dict[str, Any]],
    pfd_rates: dict[str, dict[str, Any]],
    pll_positions: dict[str, dict[str, Any]],
    ref_accuracy: dict[str, Any],
    chirps: dict[str, dict[str, Any]],
    leakage: dict[str, Any],
    if_min_hz: float,
    if_max_hz: float,
    if_stretch_hz: float,
    ism_band_hz: tuple[float, float],
    decim_rate: int,
    req_output_hz: float,
    req_output_stretch_hz: float,
    chirp_req_min_hz: float,
    chirp_req_max_hz: float,
    excluded: list[dict[str, str]],
    level_owner: dict[str, str],
) -> dict[str, Any]:
    """Compute the full SPR-01 frequency plan across IF, ADC, decimator, ISM RF, and 2x chirp bands.

    `level_owner` maps a source id to what publishes its level (a text) or "" when no hand-over does: it sets the verdict of each coincidence.
    """
    ism_min, ism_max = ism_band_hz
    f_adc_hz = float(clocks["adc_sample_rate"]["hz"])
    f_dec_out_hz = float(clocks["adc_output_rate"]["hz"])
    if abs(f_adc_hz / decim_rate - f_dec_out_hz) > 1.0:
        raise ValueError(f"ADC rate {f_adc_hz} / {decim_rate} != {f_dec_out_hz}")
    nyq_dec = f_dec_out_hz / 2.0

    chirp_asb_min, chirp_asb_max = float(chirps["asbuilt@main"]["start_hz"]), float(chirps["asbuilt@main"]["stop_hz"])
    chirp_plan_min, chirp_plan_max = float(chirps["planning@main"]["start_hz"]), float(chirps["planning@main"]["stop_hz"])

    def verdict(sid: str, in_if: bool, in_ism: bool, in_2x: bool) -> str:
        owner = level_owner.get(sid, "")
        if not (in_if or in_ism or in_2x):
            return "no coincidence with the IF band, the ISM band or twice the chirp band"
        where = [w for w, on in (("IF band", in_if), ("ISM band", in_ism), ("twice the chirp band", in_2x)) if on]
        if owner:
            return f"in band ({', '.join(where)}): level judged in SPR-02 ({owner})"
        return f"in band ({', '.join(where)}): level not published by any hand-over, flagged (SP3)"

    sources: list[dict[str, Any]] = []

    # 1. Bucks: the spread, harmonics and the folded image of the spread
    b_if_2m = b_if_3m = b_dec = b_dec_typ = 0
    for ref in sorted(bucks):
        b = bucks[ref]
        f_min, f_typ, f_max = b["fsw_min_hz"], b["fsw_typ_hz"], b["fsw_max_hz"]
        harmonics, in_if_2m, in_if_3m, in_dec_1m, in_dec_typ = [], [], [], [], []
        for n in range(1, BUCK_MAX_HARMONIC + 1):
            lo, typ_h, hi = n * f_min, n * f_typ, n * f_max
            adc_typ = fold_freq(typ_h, f_adc_hz)
            dec_typ = fold_freq(adc_typ, f_dec_out_hz)
            hit_2m = interval_overlaps(lo, hi, if_min_hz, if_max_hz)
            hit_3m = interval_overlaps(lo, hi, if_min_hz, if_stretch_hz)
            hit_dec = folded_overlaps(lo, hi, f_dec_out_hz, if_min_hz, nyq_dec)
            hit_dec_typ = in_band(dec_typ, if_min_hz, nyq_dec)
            for flag, lst in ((hit_2m, in_if_2m), (hit_3m, in_if_3m), (hit_dec, in_dec_1m), (hit_dec_typ, in_dec_typ)):
                if flag:
                    lst.append(n)
            harmonics.append({"n": n, "f_min_hz": lo, "f_typ_hz": typ_h, "f_max_hz": hi, "adc_alias_typ_hz": adc_typ, "dec_alias_typ_hz": dec_typ,
                              "in_if_2m": hit_2m, "in_if_3m": hit_3m, "in_dec_1m": hit_dec, "in_dec_1m_typ": hit_dec_typ})
        b_if_2m += len(in_if_2m)
        b_if_3m += len(in_if_3m)
        b_dec += len(in_dec_1m)
        b_dec_typ += len(in_dec_typ)
        sid = f"buck_{ref.lower()}"
        fold_txt = f"folds back in the board input range to {_hz(b['f_fold_worst_hz'])}" if b["folds_in_range"] else "does not fold back in the board input range of power.yaml"
        sources.append({
            "id": sid, "name": f"Buck {ref} ({b['rail']}, {b['inductor']})", "category": "buck",
            "f_nom_hz": f_typ, "f_min_hz": f_min, "f_max_hz": f_max,
            "folds_in_range": b["folds_in_range"], "f_fold_worst_hz": b["f_fold_worst_hz"], "max_order_if": BUCK_MAX_HARMONIC,
            "harmonics_if": harmonics, "harmonics_in_if_2m": in_if_2m, "harmonics_in_if_3m": in_if_3m,
            "harmonics_in_dec_1m": in_dec_1m, "harmonics_in_dec_1m_typ": in_dec_typ,
            "rf_ism_hits": [], "rf_2x_hits": [], "chirp_mix_if": False,
            "rf_ism_reason": "no harmonic order of a 1 MHz switching tone is judged in RF here: its sidebands on the carrier are the VCO-spur path of supply_noise",
            "verdict": verdict(sid, bool(in_dec_1m), False, False),
            "note": f"Spread {_hz(f_min)} to {_hz(f_max)}; {fold_txt}.",
        })

    # 2. Buck-to-buck beat
    f_b_min = min(b["fsw_min_hz"] for b in bucks.values())
    f_b_max = max(b["fsw_max_hz"] for b in bucks.values())
    beat_max = f_b_max - f_b_min
    beat_in_if = interval_overlaps(0.0, beat_max, if_min_hz, if_max_hz)
    sources.append({
        "id": "buck_beat", "name": "Buck-to-buck beat |f_sw,i - f_sw,j| (U17/U18/U19)", "category": "buck_beat",
        "f_nom_hz": 0.0, "f_min_hz": 0.0, "f_max_hz": beat_max, "folds_in_range": False, "max_order_if": 1,
        "harmonics_if": [{"n": 1, "f_min_hz": 0.0, "f_typ_hz": 0.0, "f_max_hz": beat_max, "adc_alias_typ_hz": 0.0, "dec_alias_typ_hz": 0.0,
                          "in_if_2m": beat_in_if, "in_if_3m": beat_in_if, "in_dec_1m": beat_in_if}],
        "harmonics_in_if_2m": [1] if beat_in_if else [], "harmonics_in_if_3m": [1] if beat_in_if else [], "harmonics_in_dec_1m": [1] if beat_in_if else [],
        "rf_ism_hits": [], "rf_2x_hits": [], "chirp_mix_if": False,
        "rf_ism_reason": "a difference frequency of the switching tones, at most the spread; no RF content",
        "verdict": verdict("buck_beat", beat_in_if, False, False),
        "note": f"Independent LMR51420 oscillators span {_hz(f_b_min)} to {_hz(f_b_max)}; the difference beat spans 0 to {_hz(beat_max)}, directly in the IF band.",
    })

    # 3. Fixed-frequency digital, clock, USB and PFD sources
    y1_ppm = float(ref_accuracy["y1"]["tolerance_linear_ppm"])
    y2_ppm = float(ref_accuracy["y2"]["budget_ppm"]["year10"]["linear"])
    ppm_sum = y1_ppm + y2_ppm
    ib_main = pll_positions["asbuilt@main"]["integer_boundary"]["crossings"]
    ib_special = pll_positions["asbuilt@special"]["integer_boundary"]["crossings"]
    fixed_defs = [
        ("y2_u6_fpga_40m", "Y2 TCXO / U6 CLK0-2 / FPGA / ADC 40 MHz", float(clocks["y2"]["hz"]), "clock", True,
         "Synchronous to the ADC clock: every harmonic aliases to DC at the ADC and the decimator."),
        ("fpga_microblaze_100m", "FPGA MicroBlaze clock (100 MHz)", float(clocks["fpga_microblaze_clock"]["hz"]), "fpga", True,
         "Synchronous to Y2 (MMCM): aliases to the ADC Nyquist at 40 MSPS and to DC at the decimator output."),
        ("usb_y1_12m", "USB crystal Y1 (12 MHz)", float(clocks["usb_crystal_y1"]["hz"]), "usb", False,
         f"Asynchronous to Y2 (Y1 {y1_ppm:.0f} ppm + Y2 {y2_ppm:.1f} ppm): harmonics that alias to DC drift by up to the ppm sum times the harmonic."),
        ("ft2232h_clkout_60m", "FT2232H CLKOUT (60 MHz, FIFO mode assumed)", float(clocks["ft2232h_clkout"]["hz"]), "usb", False,
         "Asynchronous to Y2: a harmonic n*60 MHz is a multiple of the 2 MHz output rate, so it aliases to DC and drifts by the ppm sum times n*60 MHz."),
        ("ft2232h_pll_480m", "FT2232H internal USB HS PLL (480 MHz)", float(clocks["ft2232h_internal_pll"]["hz"]), "usb", False,
         "Asynchronous to Y2: the 480 MHz PLL is a multiple of 2 MHz, so it aliases to DC and drifts by the ppm sum times 480 MHz."),
        ("pfd_main_40m", "ADF4158 PFD main (40 MHz, as built, R=1)", float(pfd_rates["main"]["pfd_hz"]), "pfd", True,
         f"Same frequency as Y2 (REFIN = PFD); mixes with the chirp at integer boundaries: {ib_main} crossings of the as-built sweep (clocks.yaml chirp_timing)."),
        ("pfd_special_20m", "ADF4158 PFD special (20 MHz, R=2)", float(pfd_rates["special"]["pfd_hz"]), "pfd", True,
         f"Special case, not the board as built; {ib_special} integer-boundary crossings of the sweep in clocks.yaml."),
    ]
    for sid, sname, f0, cat, sync_y2, note in fixed_defs:
        harmonics, in_if_2m, in_if_3m, in_dec_1m, drift_in_if = [], [], [], [], []
        for n in range(1, CLOCK_IF_MAX_HARMONIC + 1):
            fh = n * f0
            adc_a = fold_freq(fh, f_adc_hz)
            dec_a = fold_freq(adc_a, f_dec_out_hz)
            req_a = fold_freq(fh, req_output_hz)
            req_s = fold_freq(fh, req_output_stretch_hz)
            drift_hz = 0.0 if sync_y2 else fh * ppm_sum * 1e-6
            dec_eff = dec_a if dec_a > 0 else drift_hz
            hit_2m = in_band(dec_eff, if_min_hz, if_max_hz) or in_band(req_a, if_min_hz, if_max_hz)
            hit_3m = hit_2m or in_band(dec_eff, if_min_hz, if_stretch_hz) or in_band(req_s, if_min_hz, if_stretch_hz)
            hit_dec = in_band(dec_eff, if_min_hz, nyq_dec)
            if dec_a == 0 and not sync_y2 and hit_dec:
                drift_in_if.append(n)
            for flag, lst in ((hit_2m, in_if_2m), (hit_3m, in_if_3m), (hit_dec, in_dec_1m)):
                if flag:
                    lst.append(n)
            harmonics.append({"n": n, "f_hz": fh, "adc_alias_hz": adc_a, "dec_alias_hz": dec_a, "drift_hz": round(drift_hz, 1),
                              "req5m_alias_hz": req_a, "req8m_alias_hz": req_s, "in_if_2m": hit_2m, "in_if_3m": hit_3m, "in_dec_1m": hit_dec})
        ism_hits = _rf_harmonics_in_band(f0, ism_min, ism_max)
        rf2x_asb = _rf_harmonics_in_band(f0, 2.0 * chirp_asb_min, 2.0 * chirp_asb_max)
        rf2x_plan = _rf_harmonics_in_band(f0, 2.0 * chirp_plan_min, 2.0 * chirp_plan_max)
        chirp_asb_hits = _rf_harmonics_in_band(f0, chirp_asb_min, chirp_asb_max)
        chirp_plan_hits = _rf_harmonics_in_band(f0, chirp_plan_min, chirp_plan_max)
        chirp_mix_if = len(chirp_asb_hits) > 0 or len(chirp_plan_hits) > 0
        drift_txt = ""
        if drift_in_if:
            d = [h["drift_hz"] for h in harmonics if h["n"] in drift_in_if]
            drift_txt = f" Harmonics n={drift_in_if[0]}..{drift_in_if[-1]} land at {_hz(min(d))} to {_hz(max(d))} inside the IF band."
        sources.append({
            "id": sid, "name": sname, "category": cat, "f_nom_hz": f0, "f_min_hz": f0, "f_max_hz": f0, "synchronous_to_y2": sync_y2,
            "max_order_if": CLOCK_IF_MAX_HARMONIC, "harmonics_if": harmonics, "harmonics_in_if_2m": in_if_2m, "harmonics_in_if_3m": in_if_3m,
            "harmonics_in_dec_1m": in_dec_1m, "drift_in_if": drift_in_if, "rf_ism_hits": ism_hits,
            "rf_chirp_asbuilt_hits": chirp_asb_hits, "rf_chirp_planning_hits": chirp_plan_hits,
            "rf_2x_hits": rf2x_asb, "rf_2x_planning_hits": rf2x_plan, "chirp_mix_if": chirp_mix_if,
            "verdict": verdict(sid, bool(in_dec_1m), bool(ism_hits), bool(rf2x_asb)),
            "note": note + drift_txt + (f" Harmonics n={ism_hits[0]['n']}..{ism_hits[-1]['n']} lie in the ISM band." if ism_hits else " No harmonic lies in the ISM band."),
        })

    # 4. Chirp repetition rates
    prf_ids = {"asbuilt@main": "prf_asbuilt", "host250@main": "prf_host250", "planning@main": "prf_planning"}
    for ckey, label in (("asbuilt@main", "Chirp PRF as built"), ("host250@main", "Chirp PRF host250"), ("planning@main", "Chirp PRF planning")):
        c = chirps[ckey]
        prf_hz = float(c["repetition_hz"])
        n_max_2m = int(if_max_hz // prf_hz)
        n_min_20k = int((if_min_hz + prf_hz - 1e-6) // prf_hz)
        n_max_1m = int(nyq_dec // prf_hz)
        n_max_3m = int(if_stretch_hz // prf_hz)
        sid = prf_ids[ckey]
        sources.append({
            "id": sid, "name": f"{label} ({prf_hz:.2f} Hz)", "category": "prf", "f_nom_hz": prf_hz, "f_min_hz": prf_hz, "f_max_hz": prf_hz,
            "max_order_if": n_max_3m,
            "harmonics_in_if_2m": [n_min_20k, n_max_2m], "harmonics_in_if_3m": [n_min_20k, n_max_3m], "harmonics_in_dec_1m": [n_min_20k, n_max_1m],
            "rf_ism_hits": [], "rf_2x_hits": [], "chirp_mix_if": False,
            "rf_ism_reason": "a baseband repetition rate (PA keying, 3V3D load edges), no RF content",
            "verdict": verdict(sid, True, False, False),
            "note": f"PRF {prf_hz:.2f} Hz; harmonics k={n_min_20k}..{n_max_2m} fall in the IF band (k={n_min_20k}..{n_max_1m} in the decimated passband, k={n_min_20k}..{n_max_3m} to the 3 MHz goal).",
        })

    # 5. TX-to-RX leakage beat
    beat_typ, beat_worst = float(leakage["beat_hz"]["typ"]), float(leakage["beat_hz"]["worst"])
    sources.append({
        "id": "tx_rx_leakage_beat", "name": "TX-to-RX leakage beat (as-built chirp)", "category": "leakage",
        "f_nom_hz": beat_typ, "f_min_hz": beat_typ, "f_max_hz": beat_worst, "max_order_if": 1,
        "harmonics_in_if_2m": [1] if in_band(beat_worst, if_min_hz, if_max_hz) else [],
        "harmonics_in_if_3m": [1] if in_band(beat_worst, if_min_hz, if_stretch_hz) else [],
        "harmonics_in_dec_1m": [1] if in_band(beat_worst, if_min_hz, nyq_dec) else [],
        "rf_ism_hits": [], "rf_2x_hits": [], "chirp_mix_if": False,
        "rf_ism_reason": "a beat frequency of the delayed chirp, no RF content",
        "verdict": verdict("tx_rx_leakage_beat", in_band(beat_worst, if_min_hz, nyq_dec), False, False),
        "note": f"Typ {beat_typ:.1f} Hz ({'inside' if in_band(beat_typ, if_min_hz, if_max_hz) else 'below'} the {_hz(if_min_hz)} IF minimum); worst {beat_worst:.1f} Hz ({'inside' if in_band(beat_worst, if_min_hz, nyq_dec) else 'outside'} the decimated passband); the path lengths are assumptions of rf_chain.",
    })

    # Summary counts
    ism_all = [(s["id"], h["n"], h["f_hz"]) for s in sources for h in s["rf_ism_hits"]]
    ism_distinct = sorted({round(f) for _, _, f in ism_all})
    rf2x_total = sum(len(s["rf_2x_hits"]) for s in sources)
    rf2x_distinct = len({round(h["f_hz"]) for s in sources for h in s["rf_2x_hits"]})
    return {
        "adc_fs_hz": f_adc_hz, "decim_rate": decim_rate, "decim_out_hz": f_dec_out_hz, "decim_nyquist_hz": nyq_dec,
        "if_band_hz": [if_min_hz, if_max_hz], "if_stretch_hz": if_stretch_hz, "ism_band_hz": [ism_min, ism_max],
        "chirp_asbuilt_hz": [chirp_asb_min, chirp_asb_max], "chirp_planning_hz": [chirp_plan_min, chirp_plan_max],
        "chirp_req_hz": [chirp_req_min_hz, chirp_req_max_hz],
        "pfd_crossings": {"main": ib_main, "special": ib_special},
        "async_drift_ppm": {"y1": y1_ppm, "y2_year10": y2_ppm, "sum": ppm_sum},
        "excluded": excluded,
        "sources": sources,
        "summary": {
            "total_sources": len(sources),
            "in_if_or_chirp_mix": sum(1 for s in sources if s["harmonics_in_if_2m"] or s["chirp_mix_if"]),
            "in_ism_rf": sum(1 for s in sources if s["rf_ism_hits"]),
            "in_2x_chirp": sum(1 for s in sources if s["rf_2x_hits"]),
            "ism_hits_total": len(ism_all),
            "ism_hits_distinct_frequencies": len(ism_distinct),
            "rf_2x_hits_total": rf2x_total,
            "rf_2x_hits_distinct_frequencies": rf2x_distinct,
            "buck_if_2m_hits": b_if_2m, "buck_if_3m_hits": b_if_3m, "buck_dec_hits": b_dec, "buck_dec_hits_typ": b_dec_typ,
        },
    }
