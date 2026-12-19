"""SPR-02: in-band spur levels, as supply_noise publishes them, against the range-bin floor at the spur's own folded frequency.

Pure functions only. `spur_limit_dbm` is open in `spec/limits.yaml` (formula `spur <= kT0 + NF + 10 log10(1/T)`, a spur under the
board floor in one range bin of the as-built ramp). It is evaluated the way the owner of the spurs, `analysis/supply_noise/`
(`models/paths.py bin_floor_dbm`), evaluates it: the floor is the per-frequency floor curve of `if_adc.yaml board_noise_figure`
(`floor_curve_dbm_hz`, RX1 vented, as built) read at the frequency the spur folds to, plus `10 log10(1/T)` with T the as-built ramp.
Each row's worst-corner limit is the `bin_floor_dbm` supply_noise publishes with the row, and the curve is read at the same fold
as a consistency check. The band-average form (`kT0 + band NF + 10 log10(1/T)`, one number for the whole 20 kHz to 1 MHz band) is kept
as a stated reference only: the NF it uses is the band mean, the floor at the 1/f-rich low end is higher and at 900 kHz lower.
A level no hand-over publishes is listed as "not published" and flagged, never computed here. The TX-RX leakage beat is the wanted
path and is reported with its published level, not compared with the spur limit.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

CONSISTENCY_TOL_DB = 0.1


def eval_spur_limit_dbm(kt0_dbm_hz: float, nf_db: float, ramp_s: float) -> float:
    """Evaluate the band-average form `kT0 + NF + 10*log10(1/T)` in dBm at the antenna port (a reference)."""
    if ramp_s <= 0:
        raise ValueError("ramp_s must be positive")
    return float(kt0_dbm_hz) + float(nf_db) + 10.0 * math.log10(1.0 / float(ramp_s))


def bin_floor_dbm(freqs_hz: list[float], floor_dbm_hz: list[float], f_hz: float, ramp_s: float) -> float:
    """The board floor of if_adc at `f_hz` (linear in log f, held at the ends) in one beat bin of `ramp_s`: curve + 10 log10(1/T)."""
    v = float(np.interp(math.log(max(f_hz, 1e-9)), np.log(freqs_hz), floor_dbm_hz))
    return v + 10.0 * math.log10(1.0 / ramp_s)


def analyse(
    *,
    kt0_dbm_hz: float,
    board_nf: dict[str, Any],
    chirps: dict[str, dict[str, Any]],
    supply_spurs: dict[str, dict[str, Any]],
    leakage: dict[str, Any],
    not_published_items: list[dict[str, str]],
) -> dict[str, Any]:
    """Judge every published supply-tone spur against the bin floor at its fold; list unpublished coincidences; report the leakage beat."""
    ramp_s = float(chirps["asbuilt@main"]["ramp_s"])
    freqs = [float(f) for f in board_nf["frequency_hz"]]
    ch = board_nf["channels"]["RX1"]["vented"]
    curve = [float(x) for x in ch["floor_curve_dbm_hz"]["as_built"]]
    nf_band = float(ch["nf_db"]["band"]["as_built"])
    nf_ideal = float(ch["nf_db"]["band"]["ideal"])
    band_ref = round(eval_spur_limit_dbm(kt0_dbm_hz, nf_band, ramp_s), 2)
    band_ref_ideal = round(eval_spur_limit_dbm(kt0_dbm_hz, nf_ideal, ramp_s), 2)

    rows: list[dict[str, Any]] = []
    worst_gap = 0.0
    for key, sp in supply_spurs.items():
        typ_dbm, worst_dbm = float(sp["row_typ_dbm"]), float(sp["row_worst_dbm"])
        f_typ, f_worst = float(sp["typ"]["f_fold_hz"]), float(sp["worst"]["f_fold_hz"])
        fl_typ = bin_floor_dbm(freqs, curve, f_typ, ramp_s)
        fl_worst_curve = bin_floor_dbm(freqs, curve, f_worst, ramp_s)
        pub = sp.get("bin_floor_dbm")
        fl_worst = float(pub) if pub is not None else fl_worst_curve
        gap = abs(fl_worst_curve - float(pub)) if pub is not None else 0.0
        worst_gap = max(worst_gap, gap)
        m_typ, m_worst = fl_typ - typ_dbm, fl_worst - worst_dbm
        rows.append({
            "id": key,
            "mechanism": sp["mechanism"],
            "rail": sp["rail"],
            "through_tx": bool(sp["through_tx"]),
            "f_typ_hz": f_typ,
            "f_worst_hz": f_worst,
            "typ_dbm": typ_dbm,
            "worst_dbm": worst_dbm,
            "tx_dbc_typ": sp["typ"].get("tx_dbc"),
            "tx_dbc_worst": sp["worst"].get("tx_dbc"),
            "limit_typ_dbm": fl_typ,
            "limit_worst_dbm": fl_worst,
            "limit_worst_from_curve_dbm": fl_worst_curve,
            "floor_published_dbm": None if pub is None else float(pub),
            "margin_typ_db": m_typ,
            "margin_worst_db": m_worst,
            "over_at_typ": m_typ < 0.0,
            "over_at_worst": m_worst < 0.0,
            "band_ref_margin_typ_db": band_ref - typ_dbm,
            "band_ref_margin_worst_db": band_ref - worst_dbm,
            "placeholder": bool(sp.get("placeholder", False)),
            "upstream_finding": sp.get("finding"),
        })

    unpublished_rows = [it for it in not_published_items if it["id"] in ("clk_digital_spur_levels", "pll_pfd_and_ib_spur_levels")]

    lk = leakage["level_at_lna_input_dbm"]
    leak = {
        "id": "tx_rx_leakage_beat",
        "typ_dbm": float(lk["typ"]),
        "high_dbm": float(lk["high"]),
        "beat_typ_hz": float(leakage["beat_hz"]["typ"]),
        "beat_worst_hz": float(leakage["beat_hz"]["worst"]),
        "isolation_db": float(leakage["isolation_db"]),
        "isolation_status": str(leakage["isolation_status"]),
        "handled_by": "if_adc (overload of the receive chain) and supply_noise R3 (the leakage the supply spurs ride on); the level is the wanted-path leakage, not a spur",
    }

    over_typ = [r for r in rows if r["over_at_typ"]]
    over_worst = [r for r in rows if r["over_at_worst"]]
    return {
        "limit_basis": {
            "formula": "bin floor(f_fold) = if_adc floor_curve_dbm_hz(f_fold) + 10*log10(1/T)",
            "kt0_dbm_hz": round(kt0_dbm_hz, 3),
            "ramp_s": ramp_s,
            "nf_as_built_band_db": nf_band,
            "nf_ideal_band_db": nf_ideal,
            "band_average_reference_dbm": band_ref,
            "band_average_ideal_reference_dbm": band_ref_ideal,
            "published_floor_vs_curve_max_gap_db": worst_gap,
            "status": "open (spec/limits.yaml spur_limit_dbm)",
        },
        "published": rows,
        "unpublished": unpublished_rows,
        "leakage": leak,
        "summary": {
            "published_count": len(rows),
            "over_at_typ_count": len(over_typ),
            "over_at_worst_count": len(over_worst),
            "over_at_typ_ids": [r["id"] for r in over_typ],
            "over_at_worst_ids": [r["id"] for r in over_worst],
            "unpublished_count": len(unpublished_rows),
        },
    }
