"""The RF-chain figures this analysis takes from ana-03, one number per quantity across analyses (ana-04 audit, 2026-12-12).

    ./run --native python3 analysis/34_if_adc/rf_inputs.py          the table of the five receive cases and the TX cases

The model of record of the RF chain is ana-03's survey S-parameter cascade (`analysis/33_rf_chain/sim/survey_cascade.json`,
`summary`, judged over REQ-01 5.6 to 5.9 GHz; 33's README "What other analyses read from this one"). Its older files
(`tx.csv`, `rx_path.csv`, the `overload.json` levels) are now the second method there and are not read for a level here.
What the cascade does not give is read from `rx_path.json` (the mixer's own conversion gain and SSB noise figure per case,
the ADL5802's Table 1 and curves: the cascade stops at the mixer's RF pins) and from `overload.json` handover (the assumed
leakage delays and the beat frequencies: geometry and chirp, not levels).

Keys read (each case of this analysis, the key of the source in brackets):

  front end, antenna port to the mixer RF pins (survey_cascade.json summary):
    typ        gain rx1_gain_typ_5p8_db (RX1, the record's headline; RX2 rx2_gain_typ_5p8_db is printed beside it),
               noise figure rx1_nf_fe_typ_db
    high       gain max(rx1_gain_high_max_db, rx2_gain_high_max_db) (worst for headroom and leakage, either channel),
               noise figure rx1_nf_fe_typ_db (the cascade gives no best-case figure; the floor of this case uses it)
    low        gain min(rx1_gain_low_min_db, rx2_gain_low_min_db) (worst for range and noise, either channel),
               noise figure max(rx1_nf_fe_worst_db, rx2_nf_fe_worst_db)
  mixer core (rx_path.json paths.rx_p2.<case>): g_core_db and nf_core_ssb_db of typ, tol_low, tol_high, temp_low, temp_high
  TX power at the TX SMA (survey_cascade.json summary):
    typ        tx_typ_5p8_dbm
    high       tx_high_max_dbm (every part high, 0 C, the PA held at its 1 dB output point; the same for both worst cases:
               the cold end is the highest power, a local temperature only lowers it)
    tol_low    tx_low_min_dbm (every part low, 70 C ambient)
    temp_low   tx_low_local_min_dbm (every part low, the 85 C local clamp of 33)

Cases of this analysis (the names noise.py, headroom.py and range_model.py use): typ; tol_high and temp_high (front end high
with the mixer's tol_high / temp_high core); tol_low and temp_low (front end low with the mixer's tol_low / temp_low core).
The cascade has one low and one high front-end corner (its factors at their ends over the band, the ambient and the local
clamp together), so the two worst cases differ only in the mixer core and the TX power.

The noise figure to the mixer output counts the front end's noise at both sidebands (rx_path.nf_both_sidebands, the formula
written again here): F = 2 F_fe + (F_ssb - 2) / G_fe; the single-count figure F_fe + (F_ssb - 1) / G_fe is kept beside it.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RF = ROOT / "analysis" / "33_rf_chain"
CASCADE = RF / "sim" / "survey_cascade.json"
RX_JSON = RF / "rx_path.json"
OVERLOAD = RF / "overload.json"
CASES = ("typ", "tol_low", "tol_high", "temp_low", "temp_high")
FRONT = {"typ": "typ", "tol_low": "low", "temp_low": "low", "tol_high": "high", "temp_high": "high"}
TX_CASE = {"typ": "typ", "tol_high": "high", "temp_high": "high", "tol_low": "tol_low", "temp_low": "temp_low"}
# the source key of every figure (the README and the tests name them; a test reads each key from the source)
KEYS = {
    "front_gain_db": {"typ": "summary.rx1_gain_typ_5p8_db", "high": "max(summary.rx1_gain_high_max_db, summary.rx2_gain_high_max_db)",
                      "low": "min(summary.rx1_gain_low_min_db, summary.rx2_gain_low_min_db)"},
    "front_nf_db": {"typ": "summary.rx1_nf_fe_typ_db", "high": "summary.rx1_nf_fe_typ_db",
                    "low": "max(summary.rx1_nf_fe_worst_db, summary.rx2_nf_fe_worst_db)"},
    "tx_dbm": {"typ": "summary.tx_typ_5p8_dbm", "high": "summary.tx_high_max_dbm", "tol_low": "summary.tx_low_min_dbm",
               "temp_low": "summary.tx_low_local_min_dbm"},
    "mixer_core": "rx_path.json paths.rx_p2.<case>.g_core_db, nf_core_ssb_db",
}


def _db(x):
    return 10 * math.log10(x)


def _lin(x):
    return 10 ** (x / 10)


def summary() -> dict:
    return json.loads(CASCADE.read_text())["summary"]


def front_end() -> dict:
    s = summary()
    return {"typ": {"gain_db": s["rx1_gain_typ_5p8_db"], "nf_db": s["rx1_nf_fe_typ_db"]},
            "high": {"gain_db": max(s["rx1_gain_high_max_db"], s["rx2_gain_high_max_db"]), "nf_db": s["rx1_nf_fe_typ_db"]},
            "low": {"gain_db": min(s["rx1_gain_low_min_db"], s["rx2_gain_low_min_db"]),
                    "nf_db": max(s["rx1_nf_fe_worst_db"], s["rx2_nf_fe_worst_db"])},
            "rx2_typ_gain_db": s["rx2_gain_typ_5p8_db"]}


def tx() -> dict:
    s = summary()
    return {"typ": s["tx_typ_5p8_dbm"], "high": s["tx_high_max_dbm"], "tol_low": s["tx_low_min_dbm"],
            "temp_low": s["tx_low_local_min_dbm"]}


def tx_dbm(case: str) -> float:
    """TX power at the SMA (dBm) of a case of this analysis (typ, tol_low, tol_high, temp_low, temp_high, or high)."""
    t = tx()
    return t[TX_CASE.get(case, case)]


def row(case: str) -> dict:
    """The receive figures of a case at the mixer output, in the columns rx_path.csv had (gain, noise figures)."""
    fe = front_end()[FRONT[case]]
    core = json.loads(RX_JSON.read_text())["paths"]["rx_p2"][case]
    g_fe, f_fe, f_ssb = _lin(fe["gain_db"]), _lin(fe["nf_db"]), _lin(core["nf_core_ssb_db"])
    return {"case": case, "front": FRONT[case], "g_pre_db": fe["gain_db"], "nf_fe_db": fe["nf_db"],
            "g_core_db": core["g_core_db"], "nf_core_ssb_db": core["nf_core_ssb_db"],
            "gain_to_mixer_output_db": fe["gain_db"] + core["g_core_db"],
            "nf_both_sidebands_db": _db(2 * f_fe + (f_ssb - 2) / g_fe),
            "nf_single_count_db": _db(f_fe + (f_ssb - 1) / g_fe)}


def handover() -> dict:
    """The leakage geometry of ana-03 (delays and beat frequencies; no level is read from it)."""
    return json.loads(OVERLOAD.read_text())["handover"]


def table() -> dict:
    return {"source": "analysis/34_if_adc/rf_inputs.py", "keys": KEYS, "front_end": front_end(), "tx_dbm": tx(),
            "cases": {c: row(c) for c in CASES}}


def main() -> int:
    t = table()
    print("RF inputs of record (analysis/33_rf_chain/sim/survey_cascade.json summary; mixer core rx_path.json):")
    print("%-10s %8s %8s %8s %8s %10s %10s %8s" % ("case", "G_fe", "NF_fe", "G_core", "NF_ssb", "G_mixout", "NF_both", "TX"))
    for c, r in t["cases"].items():
        print("%-10s %8.2f %8.2f %8.2f %8.2f %10.2f %10.2f %8.2f" % (c, r["g_pre_db"], r["nf_fe_db"], r["g_core_db"], r["nf_core_ssb_db"],
                                                               r["gain_to_mixer_output_db"], r["nf_both_sidebands_db"], tx_dbm(c)))
    print("RX2 typical front-end gain %.2f dB (RX1 %.2f, the typical of record)" % (t["front_end"]["rx2_typ_gain_db"], t["front_end"]["typ"]["gain_db"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
