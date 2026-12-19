#!/usr/bin/env python3
"""Breadth assembler for `analysis/spurs/` (`brd-10`: SPR-01 to SPR-03).

Runs the pure models under `models/`, hands their results to `views.py`, and writes `sim/survey.json`.
No physics here and no hand-typed result.

    ./run uv run python analysis/spurs/survey.py             # write sim/survey.json
    ./run uv run python analysis/spurs/survey.py --check     # recompute in memory, compare, write nothing
    ./run uv run python analysis/spurs/survey.py --show      # print the committed survey, write nothing
    ./run uv run python analysis/spurs/survey.py --coverage  # rewrite coverage.yaml from views.py
    ./run uv run python analysis/spurs/survey.py --set antenna_gain_dbi=12   # what-if on a target or limit: print the rows, write nothing
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import whatif  # noqa: E402

from analysis.spurs import inputs as IN  # noqa: E402
from analysis.spurs import views  # noqa: E402
from analysis.spurs.models import harmonics as HM  # noqa: E402
from analysis.spurs.models import levels as LV  # noqa: E402
from analysis.spurs.models import plan as PL  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"
COVERAGE_YAML = HERE / "coverage.yaml"


def analyses() -> dict[str, Any]:
    """Run all three pure models using only `inputs.py`."""
    plan_res = PL.analyse(
        bucks=IN.bucks(),
        clocks=IN.clock_frequencies(),
        pfd_rates=IN.pfd_rates(),
        pll_positions=IN.pll_spur_positions(),
        ref_accuracy=IN.reference_accuracy(),
        chirps=IN.chirp_timing(),
        leakage=IN.tx_rx_leakage(),
        if_min_hz=IN.target("design", "if_min_hz")["value"],
        if_max_hz=IN.target("design", "if_max_hz")["value"],
        if_stretch_hz=IN.target("design", "if_max_stretch_hz")["value"],
        ism_band_hz=IN.ISM_BAND_HZ,
        decim_rate=IN.firmware_decimator()["items"]["decimation_rate"]["value"],
        req_output_hz=IN.limit("output_rate_hz"),
        req_output_stretch_hz=IN.limit("output_rate_hz", goal=True),
        chirp_req_min_hz=IN.target("design", "freq_min_ghz")["value"] * 1e9,
        chirp_req_max_hz=IN.target("design", "freq_max_ghz")["value"] * 1e9,
        excluded=IN.excluded_sources(),
        level_owner=IN.level_owner(),
    )
    levels_res = LV.analyse(
        kt0_dbm_hz=IN.limit("noise_density_dbm_hz"),
        board_nf=IN.board_noise_figure(),
        chirps=IN.chirp_timing(),
        supply_spurs=IN.supply_tone_spurs(),
        leakage=IN.tx_rx_leakage(),
        not_published_items=IN.not_published(),
    )
    harm_res = HM.analyse(
        tx_power=IN.tx_power(),
        tx_harmonics=IN.tx_harmonics(),
        antenna_gain_fund_dbi=IN.target("performance", "antenna_gain_dbi")["value"],
        fundamental_freq_ghz=IN.target("design", "rx_match_freq_ghz")["value"],
        harmonic_freq_ghz=2.0 * IN.target("design", "rx_match_freq_ghz")["value"],
    )
    return {"plan": plan_res, "levels": levels_res, "harmonics": harm_res}


def build_survey(a: dict[str, Any] | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if a is None:
        a = analyses()
    rows, meta = views.build(a["plan"], a["levels"], a["harmonics"])
    doc = {
        "domain": "spurs",
        "directive": "brd-10",
        "rows": rows,
        "plan": a["plan"],
        "levels": a["levels"],
        "harmonics": a["harmonics"],
        "not_published": IN.not_published(),
    }
    return doc, meta


def _show(doc: dict[str, Any]) -> None:
    print(f"spurs breadth survey ({len(doc['rows'])} rows)")
    for rid, r in doc["rows"].items():
        print(f"  {rid:34s} | typ={r['typ']} | worst={r['worst']} | lim={r['limit']} | {r['status']} | {r['finding']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Assemble or check analysis/spurs/sim/survey.json.")
    ap.add_argument("--check", action="store_true", help="Recompute and compare against committed survey.json")
    ap.add_argument("--show", action="store_true", help="Print committed survey rows")
    ap.add_argument("--coverage", action="store_true", help="Write coverage.yaml from views")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if override of a target or limit (antenna_gain_dbi=12); print the rows, write nothing")
    args = ap.parse_args(argv)

    if args.set:
        prev = os.environ.get(whatif.ENV)
        try:
            os.environ[whatif.ENV] = whatif.env_for(HERE, whatif.sets_from(args.set), direct=True)[whatif.ENV]
            IN._limits_loaded.cache_clear()
            doc, _ = build_survey()
            _show(doc)
        finally:
            if prev is None:
                os.environ.pop(whatif.ENV, None)
            else:
                os.environ[whatif.ENV] = prev
            IN._limits_loaded.cache_clear()
        return 0

    if args.show:
        _show(json.loads(SURVEY_JSON.read_text()))
        return 0

    doc, meta = build_survey()
    text = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    if args.check:
        if not SURVEY_JSON.is_file():
            print(f"missing {SURVEY_JSON}", file=sys.stderr)
            return 1
        if SURVEY_JSON.read_text() != text:
            print("survey.json differs from recomputed output", file=sys.stderr)
            return 1
        cov_text = views.coverage_yaml(meta)
        if not COVERAGE_YAML.is_file() or COVERAGE_YAML.read_text() != cov_text:
            print("coverage.yaml differs from views.coverage_yaml()", file=sys.stderr)
            return 1
        return 0

    if args.coverage:
        COVERAGE_YAML.write_text(views.coverage_yaml(meta))
        return 0

    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    SURVEY_JSON.write_text(text)
    if not COVERAGE_YAML.is_file():
        COVERAGE_YAML.write_text(views.coverage_yaml(meta))
    return 0


if __name__ == "__main__":
    sys.exit(main())
