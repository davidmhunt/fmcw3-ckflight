#!/usr/bin/env python3
"""Thin breadth assembler for `analysis/digital_io/` (`brd-09`: DIO-01 to DIO-07).

Loads live inputs (`netlist.py`, `power.yaml`, `spec/firmware/digital_io/`, `spec/limits.yaml`),
calls pure physics modules under `models/`, delegates presentation tables & hand-over serialization
to `views.py`, and writes `sim/survey.json` + `analysis/_shared/handover/digital_io.yaml`.

Usage:
  ./run uv run python analysis/digital_io/survey.py                  # build sim/survey.json + handover/digital_io.yaml
  ./run uv run python analysis/digital_io/survey.py --check          # recompute in memory & compare; writes nothing
  ./run uv run python analysis/digital_io/survey.py --show           # print aligned tables; writes nothing
  ./run uv run python analysis/digital_io/survey.py --set R300=2.2k  # what-if run without mutating committed files
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from typing import Any

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import handover as HO  # noqa: E402
import whatif  # noqa: E402

from analysis._shared import netlist as NL  # noqa: E402
from analysis.digital_io import views  # noqa: E402
from analysis.digital_io.models import (  # noqa: E402
    adc_bus,
    boot,
    common,
    decoupling_count,
    overstress,
    pins,
    protection,
    throughput,
)

SURVEY_JSON = HERE / "sim" / "survey.json"


def compute(nl: NL.Netlist | None = None) -> dict[str, Any]:
    """Assemble the full `digital_io` breadth dataset from pure models and `views.py`."""
    nl = nl or NL.read()
    setpoints, pin_map = common.load_power_rails()

    pin_data = pins.evaluate(nl, setpoints, pin_map)
    adc_data = adc_bus.evaluate(nl, setpoints, pin_map)
    ov_data = overstress.evaluate(nl, setpoints, pin_map)
    boot_data = boot.evaluate(nl, setpoints, pin_map)
    tp_data = throughput.evaluate(nl)
    prot_data = protection.evaluate(nl, setpoints, pin_map)
    dec_data = decoupling_count.evaluate(nl)

    rows_by_id = views.build_rule9_rows(pin_data, adc_data, ov_data, boot_data, tp_data, prot_data, dec_data)
    return {
        "domain": "digital_io",
        "stage": "breadth",
        "schematic_hash": NL.schematic_hash(),
        "headline_case": common.HEADLINE_CASE,
        "consumed_handovers": ["power"],
        "summary": views.build_summary(rows_by_id, pin_data),
        "pins": pin_data,
        "adc_bus": adc_data,
        "overstress": ov_data,
        "boot": boot_data,
        "throughput": tp_data,
        "protection": prot_data,
        "decoupling": dec_data,
        "tables": views.build_tables(pin_data, adc_data, ov_data, boot_data, tp_data, prot_data, dec_data),
        "rows": rows_by_id,
    }


def _producer_input_files() -> list[pathlib.Path]:
    return [
        HERE / "survey.py",
        HERE / "views.py",
        *sorted((HERE / "models").glob("*.py")),
        ROOT / "analysis" / "_shared" / "netlist.py",
        ROOT / "analysis" / "_shared" / "parts" / "digital_io_parts.py",
        ROOT / "analysis" / "_shared" / "handover" / "power.yaml",
        ROOT / "spec" / "limits.yaml",
        ROOT / "spec" / "firmware" / "digital_io" / "pinout.xdc",
        ROOT / "spec" / "firmware" / "digital_io" / "top_module.vhd",
        ROOT / "spec" / "firmware" / "digital_io" / "adc.vhd",
        ROOT / "spec" / "firmware" / "digital_io" / "usb_sync.vhd",
        ROOT / "spec" / "firmware" / "digital_io" / "control.vhd",
        ROOT / "datasheets" / "files" / "amd" / "xc7a100tftg256pkg.txt",
        *sorted((ROOT / "kicad").glob("*.kicad_sch")),
    ]


def _print_show(data: dict[str, Any]) -> None:
    s = data["summary"]
    print(f"=== Digital I/O Breadth Survey ({data['headline_case']}; {s['total_rows']} rows, {s['flagged_rows']} flagged) ===")
    print(f"U30 pins: {s['u30_pins_total']} total ({s['u30_pins_connected']} signals, {s['u30_pins_power_gnd']} power/GND, {s['u30_pins_unconnected']} unconnected)")
    print("\n-- Banks --")
    for b in data["tables"]["banks"]:
        print(f"  Bank {b['bank']:3s}: VCCO={b['vcco_rail']} {b['vcco_v']:22s} total={b['total']:>2s} sig={b['signals']:>2s} unconn={b['unconnected']:>2s}")
    print("\n-- Flagged Rows --")
    for rid, r in data["rows"].items():
        if r["needs_depth"]:
            print(f"  {rid:24s} worst={r['worst']} lim={r['limit']} status={r['status']:8s} [{r['finding']}]  {r['note']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Digital I/O breadth survey (DIO-01 to DIO-07).")
    ap.add_argument("--check", action="store_true", help="Recompute in memory and compare with committed outputs; write nothing")
    ap.add_argument("--show", action="store_true", help="Print aligned tables; write nothing")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="What-if component override")
    args = ap.parse_args(argv)

    if args.set:
        sets_ = whatif.sets_from(args.set)
        prev = os.environ.get(whatif.ENV)
        try:
            os.environ[whatif.ENV] = whatif.env_for(HERE, sets_, direct=True)[whatif.ENV]
            NL.read.cache_clear()
            _print_show(compute())
        finally:
            if prev is None:
                os.environ.pop(whatif.ENV, None)
            else:
                os.environ[whatif.ENV] = prev
            NL.read.cache_clear()
        return 0

    data = compute()
    if args.show:
        _print_show(data)
        return 0

    rendered_json = json.dumps(data, indent=2, sort_keys=False) + "\n"
    phash = HO.producer_hash(_producer_input_files())
    ho_qtys = views.build_handover_quantities(data)

    if args.check:
        errs: list[str] = []
        if not SURVEY_JSON.is_file():
            errs.append(f"missing {SURVEY_JSON.relative_to(ROOT)}")
        elif SURVEY_JSON.read_text() != rendered_json:
            errs.append(f"{SURVEY_JSON.relative_to(ROOT)} differs from live recomputation; re-run survey.py")
        hp = HO.handover_path("digital_io")
        if not hp.is_file():
            errs.append(f"missing {hp.relative_to(ROOT)}")
        elif (yaml.safe_load(hp.read_text()) or {}).get("quantities") != ho_qtys:
            errs.append(f"{hp.relative_to(ROOT)} quantities differ from live recomputation; re-run survey.py")
        if errs:
            for e in errs:
                print(f"[digital_io/survey] {e}", file=sys.stderr)
            return 1
        print(f"[digital_io/survey] check OK ({data['summary']['total_rows']} rows, {data['summary']['flagged_rows']} flagged)")
        return 0

    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != rendered_json:
        SURVEY_JSON.write_text(rendered_json)
    hp = HO.write_handover(
        "digital_io",
        producer="analysis/digital_io/survey.py",
        producer_hash_val=phash,
        quantities=ho_qtys,
        consumes=["power"],
    )
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({data['summary']['total_rows']} rows, {data['summary']['flagged_rows']} flagged)")
    print(f"wrote {hp.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
