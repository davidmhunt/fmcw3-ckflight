"""SPR-03: TX harmonics and fundamental from `rf_chain.yaml` against each cited text, row by row "if this rule applies".

Pure functions only. Texts: `spec/regulatory.md` (FCC 15.247, 15.249, ETSI EN 300 440) and `spec/regulatory-restricted-bands.md`
(FCC 15.205, 15.209, and the 15.247(d) sentence that sends restricted-band emissions to 15.209(a)). Which rule applies is the user's
position (`brd-11`). The harmonic level is the VCO-sourced ceiling at the PA output plane that rf_chain publishes (the PA's own
harmonics and the Z1/U15 loss above 8.5 GHz are not published); the antenna gain at the harmonic is nobody's: it is evaluated at
0 dBi and at the fundamental's placeholder gain, both named as assumptions.
"""
from __future__ import annotations

import math
from typing import Any

FCC_DIST_M = 3.0
FCC_15209_ABOVE_960_UV_M = 500.0          # 15.209(a) table, "Above 960 | 500 | 3"; also 15.249(a) harmonics (5725-5875 MHz)
FCC_15249_FUND_MV_M = 50.0                # 15.249(a) table, fundamental 5725-5875 MHz
FCC_PEAK_OFFSET_DB = 20.0                 # 15.249(e): peak at most 20 dB above the average limit
FCC_15247_DBC_PEAK = -20.0                # 15.247(d)
FCC_15247_DBC_RMS = -30.0                 # 15.247(d), when the power is measured with RMS averaging
FCC_15247_B3_W = 1.0                      # 15.247(b)(3)
FCC_15247_B4_GAIN_DBI = 6.0               # 15.247(b)(4): conducted limit reduced by the gain above 6 dBi
ETSI_FUND_EIRP_MW = 25.0                  # EN 300 440 Table 2
# 15.205(a) restricted bands near the harmonics of 5.8 GHz (GHz), as quoted in spec/regulatory-restricted-bands.md
RESTRICTED_GHZ = ((10.6, 12.7), (13.25, 13.4), (14.47, 14.5), (15.35, 16.2), (17.7, 21.4))


def in_restricted_band(f_ghz: float) -> bool:
    """True when `f_ghz` lies in a 15.205(a) restricted band listed above."""
    return any(lo <= f_ghz <= hi for lo, hi in RESTRICTED_GHZ)


def field_strength_to_eirp_dbm(e_uv_m: float, dist_m: float = FCC_DIST_M) -> float:
    """Convert free-space field strength (uV/m) at `dist_m` to EIRP in dBm: P = (E * d)^2 / 30."""
    p_w = (float(e_uv_m) * 1e-6 * float(dist_m)) ** 2 / 30.0
    return 10.0 * math.log10(p_w * 1000.0)


def _verdict(margin: float) -> str:
    return f"Above the limit by {-margin:.2f} dB" if margin < 0 else f"Below the limit by {margin:.2f} dB"


def analyse(*, tx_power: dict[str, Any], tx_harmonics: dict[str, Any], antenna_gain_fund_dbi: float, harmonic_freq_ghz: float, fundamental_freq_ghz: float) -> dict[str, Any]:
    """Compare published TX harmonic and fundamental levels against each regulatory text."""
    h2 = tx_harmonics["second_11p6ghz"]
    h2_dbm = float(h2["ceiling_dbm_at_pa_output_plane"])
    h2_dbc = float(h2["ceiling_dbc"])
    sma_typ = float(tx_power["at_sma"]["typ_dbm"])
    sma_high = float(tx_power["at_sma"]["high_dbm"])
    g = float(antenna_gain_fund_dbi)

    harm_limit_dbm = round(field_strength_to_eirp_dbm(FCC_15209_ABOVE_960_UV_M), 2)       # -41.25 dBm EIRP, average
    harm_limit_peak_dbm = round(harm_limit_dbm + FCC_PEAK_OFFSET_DB, 2)
    fund_limit_dbm = round(field_strength_to_eirp_dbm(FCC_15249_FUND_MV_M * 1e3), 2)      # 50 mV/m at 3 m
    b3_dbm = round(10.0 * math.log10(FCC_15247_B3_W * 1000.0), 2)
    b4_dbm = round(b3_dbm - (g - FCC_15247_B4_GAIN_DBI), 2)
    etsi_dbm = round(10.0 * math.log10(ETSI_FUND_EIRP_MW), 2)
    restricted = in_restricted_band(harmonic_freq_ghz)
    third_ghz = 3.0 * fundamental_freq_ghz

    def row(rid, rule, note, f_ghz, typ, worst, limit, unit, assumption, peak=None, **extra):
        margin, margin_w = round(limit - typ, 2), round(limit - worst, 2)
        return {"id": rid, "rule": rule, "applies_note": note, "frequency_ghz": f_ghz, "level_value": round(typ, 2), "level_worst_value": round(worst, 2),
                "limit_value": limit, "limit_peak_value": peak, "unit": unit, "margin": margin, "margin_worst": margin_w, "assumption": assumption,
                "status_if_applies": _verdict(min(margin, margin_w)), **extra}

    h_assume = f"VCO-sourced 2*f0 ceiling at the PA output plane ({h2_dbm:.2f} dBm, {h2_dbc:.2f} dBc); PA own harmonics and Z1/U15 loss above 8.5 GHz are not published"
    rows = [
        row("spr03_fcc_15247_2f0", "FCC 47 CFR 15.247(d), in-band rule (5725-5850 MHz, digital modulation)",
            "If this rule applies: out-of-band power at least 20 dB (peak) or 30 dB (RMS averaging) below the in-band 100 kHz maximum; not the binding limit at this frequency, see the next row",
            harmonic_freq_ghz, h2_dbc, h2_dbc, FCC_15247_DBC_RMS, "dBc", h_assume, peak=FCC_15247_DBC_PEAK, restricted_band=restricted),
        row("spr03_fcc_15247_2f0_restricted", "FCC 47 CFR 15.247(d) last sentence via 15.205(a), 15.209(a) (500 uV/m at 3 m, average detector above 1 GHz)",
            f"If this rule applies: {harmonic_freq_ghz} GHz lies in the restricted band 10.6-12.7 GHz of 15.205(a), so the emission must also meet 15.209(a): 500 uV/m at 3 m ({harm_limit_dbm} dBm EIRP), average detector above 1000 MHz (15.209(d), 15.205(b))",
            harmonic_freq_ghz, h2_dbm, h2_dbm, harm_limit_dbm, "dBm EIRP", f"{h_assume}; antenna gain at the harmonic assumed 0 dBi", restricted_band=restricted),
        row("spr03_fcc_15249_2f0_0dbi", "FCC 47 CFR 15.249(a),(c) (5725-5875 MHz, harmonics 500 uV/m at 3 m)",
            f"If this rule applies: harmonic field strength at most 500 uV/m average at 3 m ({harm_limit_dbm} dBm EIRP; peak at most {harm_limit_peak_dbm} dBm, 15.249(e))",
            harmonic_freq_ghz, h2_dbm, h2_dbm, harm_limit_dbm, "dBm EIRP", f"{h_assume}; antenna gain at the harmonic assumed 0 dBi",
            peak=harm_limit_peak_dbm, restricted_band=restricted),
        row("spr03_fcc_15249_2f0_18dbi", "FCC 47 CFR 15.249(a),(c) (5725-5875 MHz, harmonics 500 uV/m at 3 m), placeholder gain",
            "If this rule applies: as the row above with the fundamental's placeholder antenna gain at the harmonic",
            harmonic_freq_ghz, h2_dbm + g, h2_dbm + g, harm_limit_dbm, "dBm EIRP", f"{h_assume}; antenna gain at the harmonic assumed {g:.0f} dBi (the fundamental's placeholder)",
            peak=harm_limit_peak_dbm, restricted_band=restricted),
        row("spr03_fcc_15249_fund", "FCC 47 CFR 15.249(a),(c) (5725-5875 MHz, fundamental 50 mV/m at 3 m)",
            f"If this rule applies: fundamental field strength at most 50 mV/m at 3 m ({fund_limit_dbm} dBm EIRP)",
            fundamental_freq_ghz, sma_typ + g, sma_high + g, fund_limit_dbm, "dBm EIRP",
            f"TX at SMA U15 typ {sma_typ:.2f} dBm (high corner {sma_high:.2f} dBm) plus the {g:.0f} dBi placeholder antenna gain; 0 dB loss after the SMA", restricted_band=False),
        row("spr03_fcc_15247_b3", "FCC 47 CFR 15.247(b)(3) (5725-5850 MHz, digital modulation, 1 W conducted)",
            f"If this rule applies: conducted output power at most 1 W ({b3_dbm} dBm) with antennas of at most 6 dBi",
            fundamental_freq_ghz, sma_typ, sma_high, b3_dbm, "dBm conducted", f"TX at SMA U15 typ {sma_typ:.2f} dBm, high corner {sma_high:.2f} dBm (rf_chain, an estimate: PA held at its typical P1dB)", restricted_band=False),
        row("spr03_fcc_15247_b4", "FCC 47 CFR 15.247(b)(4) (conducted limit reduced by the antenna gain above 6 dBi)",
            f"If this rule applies and the system is not fixed point-to-point in 5725-5850 MHz (15.247(c)(1)(ii) removes the reduction): conducted limit {b3_dbm} dBm less ({g:.0f} - {FCC_15247_B4_GAIN_DBI:.0f}) dB = {b4_dbm} dBm",
            fundamental_freq_ghz, sma_typ, sma_high, b4_dbm, "dBm conducted", f"{g:.0f} dBi placeholder antenna gain (spec/targets.yaml antenna_gain_dbi, open); TX at SMA U15 as above", restricted_band=False),
        row("spr03_etsi_300440_fund", "ETSI EN 300 440 V2.1.1 Table 2 (5725-5875 MHz, 25 mW EIRP)",
            f"If this rule applies: fundamental at most 25 mW ({etsi_dbm} dBm) EIRP; the spurious-emission limits are not quoted in spec/regulatory.md",
            fundamental_freq_ghz, sma_typ + g, sma_high + g, etsi_dbm, "dBm EIRP", f"TX at SMA U15 typ {sma_typ:.2f} dBm (high {sma_high:.2f}) plus the {g:.0f} dBi placeholder antenna gain", restricted_band=False),
    ]
    missing_items = [
        {"id": "tx_harm2_at_sma", "text": str(tx_harmonics["at_sma"])},
        {"id": "tx_harm3_17p4ghz", "text": str(tx_harmonics["third_17p4ghz"]),
         "note": f"{third_ghz:.1f} GHz is {'in' if in_restricted_band(third_ghz) else 'not in'} a 15.205(a) restricted band; its limit would be the 15.247(d) dBc rule or the 15.249 harmonic limit"},
        {"id": "pa_own_harmonics", "text": str(tx_harmonics["pa_own_harmonics"])},
    ]
    return {
        "h2_pa_plane_dbm": round(h2_dbm, 3), "h2_dbc": round(h2_dbc, 3),
        "restricted_band_2f0": restricted, "restricted_band_3f0": in_restricted_band(third_ghz),
        "fcc_harmonic_eirp_avg_dbm": harm_limit_dbm, "fcc_harmonic_eirp_peak_dbm": harm_limit_peak_dbm,
        "fcc_15249_fund_eirp_dbm": fund_limit_dbm, "fcc_15247_b3_dbm": b3_dbm, "fcc_15247_b4_dbm": b4_dbm,
        "fcc_15247_dbc_rms": FCC_15247_DBC_RMS, "fcc_15247_dbc_peak": FCC_15247_DBC_PEAK, "etsi_fund_eirp_dbm": etsi_dbm,
        "rows": rows, "missing": missing_items,
    }
