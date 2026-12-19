#!/usr/bin/env python3
"""Breadth assembler for `analysis/supply_noise/` (`brd-06`: SNS-01 to SNS-08).

Runs the pure models under `models/`, hands their results to `views.py` and writes `sim/survey.json`, the file `coverage.yaml` reads.
No physics here and no hand-typed result. ngspice results are read from the cache `sim/ac/` (the decks run in the tools image).

    ./run uv run python analysis/supply_noise/survey.py             # write sim/survey.json
    ./run uv run python analysis/supply_noise/survey.py --check     # recompute in memory, compare, write nothing
    ./run uv run python analysis/supply_noise/survey.py --show      # print the committed survey, write nothing
    ./run uv run python analysis/supply_noise/survey.py --coverage  # rewrite coverage.yaml from views.META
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
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import whatif  # noqa: E402

from analysis._shared import netlist as NL  # noqa: E402
from analysis.supply_noise import inputs as IN  # noqa: E402
from analysis.supply_noise import views  # noqa: E402

SURVEY_JSON = HERE / "sim" / "survey.json"


def analyses() -> dict[str, Any]:
    from analysis.supply_noise.models import pins
    out: dict[str, Any] = {}
    out["pins"] = pins.analyse(NL.read(), IN.rail_nets(), IN.rail_at_pin, IN.v12_input_caps()["jack"]["esr_ohm"])
    out["regs"] = regs_analysis()
    from analysis.supply_noise.models import paths
    r = paths.analyse(out["pins"]["groups"])
    if r["missing"]:
        raise RuntimeError("; ".join(r["missing"]))
    out["ripple"] = r
    out["converter"] = paths.converter_analysis(r)
    from analysis.supply_noise.models import tune
    nl = NL.read()
    r5, r6 = (_ohms(nl.comps[x]["value"]) for x in ("R5", "R6"))
    t = tune.analyse(r5, r6)
    if t["missing"]:
        raise RuntimeError("; ".join(t["missing"]))
    out["tune"] = t
    out["resonance"] = {k: paths.resonance(next(g for g in out["pins"]["groups"] if g["key"] == k)) for k in paths.RESONANCES}
    out["mod"] = modulation_analysis(out)
    from analysis.supply_noise.models import keying
    k = keying.analyse(out["pins"]["groups"])
    if k["missing"]:
        raise RuntimeError("; ".join(k["missing"]))
    out["keying"] = k
    from analysis.supply_noise.models import floors
    fl = floors.analyse(out["pins"]["groups"], t["gain"])
    if fl["missing"]:
        raise RuntimeError("; ".join(fl["missing"]))
    out["floors"] = fl
    return out


def modulation_analysis(a: dict[str, Any]) -> dict[str, Any]:
    """SNS-03 and SNS-06: the pin tones of `ripple` through the sensitivities of `models/sheets.py`; the clock tones as FM, reference and ADC-clock spurs; the 3V3D load noise."""
    from analysis.supply_noise.models import modulation as MO
    rip, groups = a["ripple"], a["pins"]["groups"]
    out: dict[str, Any] = {"am": {}, "vco": {}, "clock": {}, "load": {}}
    for c in ("typ", "worst"):
        out["vco"][c] = MO.vco_fm(rip, c)
        for part, keys in (("U14", ["U14:18,19", "U14:20"]), ("U9", ["U9:1"]), ("U13", ["U13:1"]), ("U11", ["U11:6"]), ("U16", ["U16:6"]), ("U29", ["U29:6,13,24"]), ("U29V", ["U29:6,13,24"]), ("U29T", ["U29:6,13,24"])):
            out["am"].setdefault(part, {})[c] = MO.am_stage(rip, keys, part, c)
        out["clock"][c] = MO.clock_effects(MO.pin_tones(rip, "Y2:4", c), c)
        res = MO.transfer(c, groups)
        lt = MO.load_tones(c, groups, res)
        out["load"][c] = {**{k: v for k, v in lt.items() if k != "tones"}, "tones": lt["tones"], "effects": MO.clock_effects(lt["tones"], c)}
    return out


def _ohms(text: str) -> float:
    import re
    m = re.match(r"^\s*([0-9.]+)\s*([kKMR]?)", text)
    return float(m.group(1)) * {"": 1.0, "R": 1.0, "k": 1e3, "K": 1e3, "M": 1e6}[m.group(2)]


def regs_analysis() -> dict[str, Any]:
    """SNS-01 inventory: the rejection of each regulator curve at the buck's switching tone and its harmonics, the output impedance pair and the beads."""
    from analysis.supply_noise.models import regulators as RG
    f = IN.fsw_hz()
    fig = RG.curves()
    rej = {}
    for ref, key in RG.CURVE_OF.items():
        if key in {v["key"] for v in rej.values()}:
            continue
        pts = fig[key]["points"]
        rej[ref] = {"key": key, "refs": [r for r, k in RG.CURVE_OF.items() if k == key], "sheet": fig[key]["sheet"], "page": fig[key]["page"], "figure": fig[key]["figure"],
                    "last_hz": pts[-1][0], "last_db": pts[-1][1], "slope_db_dec": RG.last_slope(pts),
                    "fsw_typ_db": RG.rejection_db(key, f["typ"]), "h2_db": RG.rejection_db(key, 2 * f["typ"]), "h5_flat_db": RG.rejection_db(key, 5 * f["max"], 0),
                    "h5_bound_db": RG.rejection_db(key, 5 * f["max"], 2), "fsw_min_db": RG.rejection_db(key, f["min"])}
        from analysis.supply_noise.models import paths as _p
        grid = [f["min"] * (_p.N_HARM * f["max"] / f["min"]) ** (i / 400) for i in range(401)]          # the tones span the switching frequency to its 8th harmonic at the highest one (10 MHz)
        rej[ref]["worst_db"], rej[ref]["worst_hz"] = min((RG.rejection_db(key, x, 2), x) for x in grid)
        rej[ref]["top_hz"] = grid[-1]
        rej[ref]["worst_flat_db"] = RG.rejection_db(key, rej[ref]["worst_hz"], 0)
    zout = {r: {"typ": RG.zout_pair(IN.step(r), "typ"), "worst": RG.zout_pair(IN.step(r), "worst"), "rail": IN.step(r)["rail"]} for r in ("U21", "U20", "U39", "U22", "U23", "U24", "U25")}
    beads = {m: {"z_1mhz": abs(RG.bead_z(m, 1e6)), "z_1p1mhz": abs(RG.bead_z(m, f["typ"])), "z_5mhz": abs(RG.bead_z(m, 5e6)), "z_100mhz": abs(RG.bead_z(m, 100e6))} for m in RG.BEAD_FILES}
    return {"rejection": rej, "zout": zout, "beads": beads}


def subject() -> tuple[list[str], list[str]]:
    """The parts and nets of the domain from the netlist: every sensitive part, the series element and capacitor of each of its supply paths, and the nets of those paths."""
    a = analyses()["pins"]
    parts: set[str] = set()
    nets: set[str] = set()
    for g in a["groups"]:
        parts.add(g["part"])
        parts.update(g["series"])
        for n, cs in g["caps"].items():
            nets.add(n)
            parts.update(c["ref"] for c in cs)
    from analysis.supply_noise.models import regulators as RG
    parts.update(RG.CURVE_OF)                                       # the regulators and the two amplifiers whose supply rejection is read
    parts.update(RG.BEAD_OF)                                        # every bead of the supply tree (FB11 at the 12 V input)
    parts.update(("U17", "U18", "U19"))                             # the bucks
    key = lambda s: (s[0], int("".join(c for c in s if c.isdigit()) or 0))  # noqa: E731
    return sorted(parts, key=key), sorted(nets)


def compute() -> dict[str, Any]:
    a = analyses()
    rows, _ = views.build_rows(a)
    return {"domain": "supply_noise", "stage": "breadth", "schematic_hash": NL.schematic_hash(),
            "headline_case": "typical case: typical capacitors, flat extrapolation of every regulator curve, 1.1 MHz switching; the worst corner is stated in each row",
            "consumed_handovers": ["power", "layout", "clocks", "rf_chain", "if_adc"], "summary": views.build_summary(rows),
            "excluded_pins": {f"{p}.{n}": why for (p, n), why in sorted(__import__("analysis.supply_noise.models.pins", fromlist=["x"]).EXCLUDED_PINS.items())}, "rows": rows}


def render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, default=float) + "\n"


def _show(data: dict[str, Any]) -> None:
    s = data["summary"]
    print(f"=== supply_noise breadth survey ({data['headline_case']}; {s['total_rows']} rows, {s['flagged_rows']} flagged) ===")
    for rid, r in data["rows"].items():
        lim = "-" if r["limit"] is None else f"{r['limit_type']} {r['limit']}"
        print(f"  {rid:24s} typ={r['typ']!s:>10.10} worst={r['worst']!s:>10.10} {r['unit']:6s} lim={lim:>12s} {r['status']:22s} {r['finding']:4s} {r['method']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="supply_noise breadth survey.")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--coverage", action="store_true", help="rewrite coverage.yaml from views")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="what-if netlist override (C93=22u); print the rows, write nothing")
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
        _, meta = views.build_rows(analyses())
        parts, nets = subject()
        (HERE / "coverage.yaml").write_text(views.coverage_yaml(meta, parts, nets, views.EXCLUDED, mode="normal"))
        print("wrote coverage.yaml")
        return 0
    text = render(compute())
    if args.check:
        if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
            print("[supply_noise/survey] sim/survey.json is missing or differs from the live recomputation; re-run survey.py", file=sys.stderr)
            return 1
        print("[supply_noise/survey] check OK")
        return 0
    SURVEY_JSON.parent.mkdir(parents=True, exist_ok=True)
    if not SURVEY_JSON.is_file() or SURVEY_JSON.read_text() != text:
        SURVEY_JSON.write_text(text)
    d = json.loads(text)
    print(f"wrote {SURVEY_JSON.relative_to(ROOT)} ({d['summary']['total_rows']} rows, {d['summary']['flagged_rows']} flagged)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
