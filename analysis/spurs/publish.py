#!/usr/bin/env python3
"""Publish `analysis/_shared/handover/spurs.yaml`, the one file `analysis/spurs/` owns (`brd-10` step 5).

Every number is read from `survey.analyses()` and `sim/survey.json`, never typed.
Quantities:
  spur_table                spur table: source, frequency, band, level (typ/worst), limit, margin, validity_range
  frequency_plan            SPR-01 coincidences per source with band, verdict, ISM and twice-chirp-band hits, excluded sources
  not_published             sources and levels not published by any hand-over (flagged, never estimated)
  tx_harmonics_vs_regulatory  TX harmonic levels against each text in spec/regulatory.md ("if this rule applies")
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import handover as HO  # noqa: E402

from analysis.spurs import inputs as IN  # noqa: E402
from analysis.spurs import survey  # noqa: E402

PRODUCER = "analysis/spurs/publish.py"
SURVEY_JSON = HERE / "sim" / "survey.json"

VALID_SPURS = (
    "as-built 2-RX board, as-built ADC and decimator, as-built chirp and PFD (clocks.yaml), "
    "levels from supply_noise.yaml and rf_chain.yaml only; spur_limit_dbm is open in spec/limits.yaml "
    "and evaluated on the published if_adc floor curve at each spur's fold and the as-built ramp"
)


def _r(x: Any, n: int = 2) -> float | None:
    return None if x is None else round(float(x), n)


def _plan_rows(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per source of the frequency plan with its coincidences (SPR-01) and its verdict, all from `models/plan.py`."""
    out = []
    for s in plan["sources"]:
        n_if = len(s["harmonics_in_dec_1m"]) if s["category"] != "prf" else s["harmonics_in_dec_1m"][1] - s["harmonics_in_dec_1m"][0] + 1
        out.append({
            "id": s["id"], "source": s["name"], "category": s["category"],
            "frequency_min_hz": s["f_min_hz"], "frequency_max_hz": s["f_max_hz"],
            "if_hits_decimated": n_if,
            "ism_hits": len(s["rf_ism_hits"]), "ism_first_n": s["rf_ism_hits"][0]["n"] if s["rf_ism_hits"] else None,
            "ism_last_n": s["rf_ism_hits"][-1]["n"] if s["rf_ism_hits"] else None,
            "ism_reason_no_hits": None if s["rf_ism_hits"] else s.get("rf_ism_reason", "no harmonic of this source lies in the ISM band"),
            "twice_chirp_band_hits": len(s["rf_2x_hits"]),
            "verdict": s["verdict"],
        })
    return out


def build_quantities(a: dict[str, Any], rows: dict[str, Any]) -> dict[str, Any]:
    """Build the `quantities` mapping for `analysis/_shared/handover/spurs.yaml`."""
    lv = a["levels"]
    hm = a["harmonics"]
    pl = a["plan"]
    lb = lv["limit_basis"]
    band_txt = f"IF {pl['if_band_hz'][0] / 1e3:.0f} kHz to {pl['decim_nyquist_hz'] / 1e6:.0f} MHz decimated passband (REQ-02 band to {pl['if_band_hz'][1] / 1e6:.0f} MHz)"
    S = {s["id"]: s for s in pl["sources"]}

    spur_rows = []
    for p in lv["published"]:
        spur_rows.append({
            "id": p["id"], "source": p["mechanism"], "rail": p["rail"],
            "frequency_typ_hz": _r(p["f_typ_hz"], 0), "frequency_worst_hz": _r(p["f_worst_hz"], 0),
            "band": band_txt,
            "level_typ_dbm": _r(p["typ_dbm"]), "level_worst_dbm": _r(p["worst_dbm"]),
            "limit_typ_dbm": _r(p["limit_typ_dbm"]), "limit_worst_dbm": _r(p["limit_worst_dbm"]),
            "margin_typ_db": _r(p["margin_typ_db"]), "margin_worst_db": _r(p["margin_worst_db"]),
            "over_at_typ": p["over_at_typ"], "over_at_worst": p["over_at_worst"],
            "placeholder": p["placeholder"], "owner_finding": p["upstream_finding"],
            "validity_range": "as-built chirp (100 us ramp); limit = if_adc bin floor at the spur's fold, spur_limit_dbm open",
        })
    unpub_freq = {
        "clk_digital_spur_levels": [S[k]["f_nom_hz"] for k in ("y2_u6_fpga_40m", "fpga_microblaze_100m", "usb_y1_12m", "ft2232h_clkout_60m", "ft2232h_pll_480m")],
        "pll_pfd_and_ib_spur_levels": [S["pfd_main_40m"]["f_nom_hz"], S["pfd_special_20m"]["f_nom_hz"]],
    }
    for u in lv["unpublished"]:
        fr = unpub_freq[u["id"]]
        spur_rows.append({
            "id": u["id"], "source": u["item"], "rail": u["owner"],
            "frequencies_hz": fr, "frequency_typ_hz": min(fr), "frequency_worst_hz": max(fr),
            "band": f"{band_txt} and ISM RF ({pl['ism_band_hz'][0] / 1e9:.3f} - {pl['ism_band_hz'][1] / 1e9:.3f} GHz)",
            "level_typ_dbm": None, "level_worst_dbm": None, "limit_typ_dbm": None, "limit_worst_dbm": None,
            "margin_typ_db": None, "margin_worst_db": None, "over_at_typ": None, "over_at_worst": None,
            "placeholder": True, "validity_range": "level not published in any hand-over; flagged (SP3)",
        })

    return {
        "spur_table": {
            "value": {"limit_basis": lb, "rows": spur_rows, "leakage": lv["leakage"]},
            "unit": "Hz, dBm, dB",
            "case": "typ | worst against the bin floor at each spur's fold (spur_limit_dbm open)",
            "validity_range": VALID_SPURS, "placeholder": True,
            "depends_on": ["supply_noise.tone_spurs", "if_adc.board_noise_figure", "clocks.chirp_timing", "rf_chain.tx_rx_leakage"],
        },
        "frequency_plan": {
            "value": {
                "bands": {"if_hz": pl["if_band_hz"], "if_goal_hz": pl["if_stretch_hz"], "decimated_nyquist_hz": pl["decim_nyquist_hz"], "ism_hz": pl["ism_band_hz"],
                          "chirp_asbuilt_hz": pl["chirp_asbuilt_hz"], "chirp_planning_hz": pl["chirp_planning_hz"],
                          "twice_chirp_asbuilt_hz": [2 * x for x in pl["chirp_asbuilt_hz"]]},
                "sources": _plan_rows(pl), "excluded": pl["excluded"], "summary": pl["summary"],
            },
            "unit": "Hz, hits",
            "case": "harmonics n=1..10 at the IF band, all orders in the RF bands; a coincidence is judged by level in spur_table or flagged unpublished",
            "validity_range": VALID_SPURS, "placeholder": False,
            "depends_on": ["power.buck_operating_point", "clocks.clock_frequencies", "clocks.pll_spur_positions", "clocks.chirp_timing", "supply_noise.tone_spurs"],
        },
        "not_published": {
            "value": IN.not_published(), "unit": "-", "case": "sources or levels omitted by all upstream hand-overs",
            "validity_range": VALID_SPURS, "placeholder": False,
            "depends_on": ["clocks.missing_quantities", "rf_chain.tx_harmonics"],
        },
        "tx_harmonics_vs_regulatory": {
            "value": {"rows": hm["rows"], "missing": hm["missing"], "restricted_band_2f0": hm["restricted_band_2f0"], "restricted_band_3f0": hm["restricted_band_3f0"]},
            "unit": "GHz, dBc, dBm EIRP, dBm conducted, dB",
            "case": "VCO-sourced 2nd harmonic ceiling and the fundamental, row by row 'if this rule applies'",
            "validity_range": "11.6 GHz VCO-sourced ceiling at the PA output plane only; PA own harmonics and Z1/U15 above 8.5 GHz not published; antenna gain at the harmonic assumed",
            "placeholder": True,
            "depends_on": ["rf_chain.tx_harmonics", "rf_chain.tx_power"],
        },
    }


def main() -> int:
    a = survey.analyses()
    rows = json.loads(SURVEY_JSON.read_text())["rows"]
    quantities = build_quantities(a, rows)
    files = [
        HERE / "publish.py",
        HERE / "survey.py",
        HERE / "inputs.py",
        HERE / "views.py",
        *sorted((HERE / "models").glob("*.py")),
    ]
    HO.write_handover(
        "spurs",
        producer=PRODUCER,
        producer_hash_val=HO.producer_hash(files),
        quantities=quantities,
        consumes=["clocks", "if_adc", "power", "rf_chain", "supply_noise"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
