#!/usr/bin/env python3
"""Breadth assembler for `analysis/if_adc/` (`brd-05`: IFA-01 to IFA-09).

Runs the pure models under `models/`, hands their results to `views.py` and writes `sim/survey.json`, the file `coverage.yaml` reads.
No physics here and no hand-typed result. LTspice results are read from the cache `sim/ltspice/` (never run here: LTspice runs in the
`fmcw3-sim` image, `./run --sim-batch python3 analysis/if_adc/sim/<script>.py --run`).

    ./run uv run python analysis/if_adc/survey.py             # write sim/survey.json
    ./run uv run python analysis/if_adc/survey.py --check     # recompute in memory, compare, write nothing
    ./run uv run python analysis/if_adc/survey.py --show      # print the committed survey, write nothing
    ./run uv run python analysis/if_adc/survey.py --coverage  # rewrite coverage.yaml from views.META
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import sys
from typing import Any

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import whatif  # noqa: E402

from analysis._shared import netlist as NL  # noqa: E402
from analysis.if_adc import inputs as IN  # noqa: E402
from analysis.if_adc import views  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"


def analyses() -> dict[str, Any]:
    from analysis.if_adc.models import if_network
    from analysis.if_adc.models import decimator
    return {"if_network": if_network.analyse(), "decimator": decimator_analysis(decimator)}


def decimator_analysis(D) -> dict[str, Any]:
    """IFA-03: the as-built filter (the firmware's .coe through the core's coefficient quantisation) and its references."""
    d = IN.decimator()["items"]
    v = lambda k: d[k]["value"]  # noqa: E731
    fs_in = float(v("input_sample_rate_mhz")) * 1e6
    m = int(v("decimation_rate"))
    fs_out = fs_in / m
    raw = D.read_coe(ROOT / IN.decimator()["coefficient_file_local"])
    h = D.quantise(raw, int(v("coefficient_fractional_bits")), int(v("coefficient_width_bits")))
    if len(raw) != int(v("taps")):
        raise ValueError(f"the coefficient file has {len(raw)} taps, decimator.yaml says {v('taps')}")
    f_lo, f_hi, f_goal = IN.target("if_min_hz"), IN.target("if_max_hz"), IN.target("if_max_stretch_hz")
    nyq_out = fs_out / 2
    freqs = np.geomspace(1e3, fs_in / 2, 4000)
    out: dict[str, Any] = {"fs_in_hz": fs_in, "m": m, "fs_out_hz": fs_out, "taps": len(h), "sum_quantised": float(h.sum()), "max_quantised": float(np.abs(h).max()),
                           "quantisation_peak_db": float(np.max(np.abs(20 * np.log10(np.abs(D.response(h, freqs, fs_in)) / np.abs(D.response(raw, freqs, fs_in)))))),
                           "f_lo_hz": f_lo, "if_max_hz": f_hi, "if_goal_hz": f_goal, "nyquist_out_hz": nyq_out}
    out["passband"] = D.passband(h, fs_in, f_lo, nyq_out)
    out["passband_gain"] = out["passband"]["peak_db"]
    out["alias_as_built"] = D.alias_rejection_db(h, fs_in, fs_out, nyq_out, f_lo)
    out["alias_at_if_max"] = D.alias_rejection_db(h, fs_in, fs_out, min(f_hi, nyq_out), f_lo)
    # references: the brick wall at the output Nyquist frequency at the as-built 2 MSPS and at the 5 MSPS of REQ-03
    out["ideal"] = {"2msps": D.ideal_reference(fs_out, f_hi, f_goal), "5msps": D.ideal_reference(5e6, f_hi, f_goal)}
    out["required_db_as_built_m"] = D.required_rejection_db(m)
    out["required_db_limit"] = IN.limit("alias_rejection_db")
    out["required_db_goal"] = IN.limit("alias_rejection_db", goal=True)
    out["words"] = D.words(h, int(v("accumulator_width_bits")), int(v("output_width_bits")), int(v("coefficient_fractional_bits")), int(v("data_width_bits")),
                           int(v("data_fractional_bits")), int(v("adc_word_bits")), 10 ** (out["passband_gain"] / 20))
    for fk, fr in (("f_100k", 1e5), ("f_300k", 3e5), ("f_900k", 9e5)):
        ff = np.array([fr])
        g = float(D.folded_gain(h, ff, fs_in, fs_out)[0])
        hh = float(abs(D.response(h, ff, fs_in)[0]) ** 2)
        out[fk] = {"f_hz": fr, "folded_gain_db": 10 * math.log10(g), "signal_gain_db": 10 * math.log10(hh), "penalty_db": 10 * math.log10(g / hh)}
    return out


def compute() -> dict[str, Any]:
    a = analyses()
    rows, _ = views.build_rows(a)
    return {"domain": "if_adc", "stage": "breadth", "schematic_hash": NL.schematic_hash(),
            "headline_case": "vented typical case (25 C ambient), 40 MHz ADC clock, as-built decimator (firmware cb7f097); parts beyond their sheet's range read at its edge and flagged",
            "consumed_handovers": ["power", "thermal", "clocks", "rf_chain"], "summary": views.build_summary(rows), "rows": rows}


def render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, default=float) + "\n"


def _show(data: dict[str, Any]) -> None:
    s = data["summary"]
    print(f"=== if_adc breadth survey ({data['headline_case']}; {s['total_rows']} rows, {s['flagged_rows']} flagged) ===")
    for rid, r in data["rows"].items():
        lim = "-" if r["limit"] is None else f"{r['limit_type']} {r['limit']}"
        print(f"  {rid:24s} typ={r['typ']!s:>10.10} worst={r['worst']!s:>10.10} {r['unit']:6s} lim={lim:>12s} {r['status']:22s} {r['finding']:4s} {r['method']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="if_adc breadth survey.")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if netlist override (R29=12k); print the rows, write nothing")
    ap.add_argument("--coverage", action="store_true", help="rewrite coverage.yaml from views")
    args = ap.parse_args(argv)
    if args.set:
        prev = os.environ.get(whatif.ENV)
        try:
            os.environ[whatif.ENV] = whatif.env_for(HERE, whatif.sets_from(args.set), direct=True)[whatif.ENV]
            NL.read.cache_clear()
            _show(compute())
        finally:
            if prev is None:
                os.environ.pop(whatif.ENV, None)
            else:
                os.environ[whatif.ENV] = prev
            NL.read.cache_clear()
        return 0
    if args.show:
        _show(json.loads(SURVEY_JSON.read_text()))
        return 0
    if args.coverage:
        print("coverage.yaml is written once the rows of every evaluation exist (step 11)")
        return 0
    text = render(compute())
    if args.check:
        if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
            print("[if_adc/survey] sim/survey.json is missing or differs from the live recomputation; re-run survey.py", file=sys.stderr)
            return 1
        print("[if_adc/survey] check OK")
        return 0
    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
        SURVEY_JSON.write_text(text)
    d = json.loads(text)
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({d['summary']['total_rows']} rows, {d['summary']['flagged_rows']} flagged)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
