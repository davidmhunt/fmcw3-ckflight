#!/usr/bin/env python3
"""ngspice AC runner of `analysis/supply_noise/` (SNS-01, SNS-02, SNS-05): a deck in, the magnitude at each probe node out, cached by content hash.

    ./run uv run python analysis/supply_noise/sim/ripple_ac.py --plan      # list the decks `models/paths.py` and `models/tune.py` need, and which are cached
    ./run uv run python analysis/supply_noise/sim/ripple_ac.py --run       # run the decks that have no stored result (ngspice, tools image)
    ./run uv run python analysis/supply_noise/sim/ripple_ac.py --write-deck  # write sim/ripple_ac.cir (the typical-corner 3V8 deck) and sim/tune_line.cir (the typical tune-line deck)

The domain build only reads `sim/ac/<hash>.json`; a changed deck or library shows as "ac run not cached" until `--run`. A result stores |V| (volts per ampere or per volt of AC drive:
the deck says which) at each probe, 6 significant digits, on the deck's own frequency grid.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (ROOT,):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis._shared.sim import cache as CACHE  # noqa: E402

AC_DIR = HERE / "ac"
LIB_FILES = [ROOT / "analysis/_shared/sim/spice/regulators_ripple.lib"]


def key_of(deck: str) -> str:
    return CACHE.content_hash(deck, extra_files=LIB_FILES + [ROOT / m for m in ("datasheets/files/murata/blm18pg181sn1d.mod", "datasheets/files/murata/blm18kg221sn1d.mod",
                                                                                "datasheets/files/tdk/mpz2012s101at000_p.mod")])


def cached(deck: str) -> dict | None:
    return CACHE.read_json(AC_DIR, f"{key_of(deck)}.json")


def load(deck: str) -> dict:
    r = cached(deck)
    if r is None:
        raise FileNotFoundError("ac run not cached: ./run uv run python analysis/supply_noise/sim/ripple_ac.py --run")
    return r


def _ngspice() -> list[str]:
    exe = shutil.which("ngspice")
    if exe:
        return [exe]
    return [str(ROOT / "run"), "--docker", "ngspice"]


def run(deck: str, probes: list[str]) -> dict:
    """Run one deck (its text has `.ac` and no control block) and store |V| at each probe."""
    k = key_of(deck)
    out = AC_DIR / f"{k}.dat"
    AC_DIR.mkdir(exist_ok=True)
    rel = out.relative_to(ROOT).as_posix()
    text = deck + "\n.control\nrun\nwrdata " + rel + " " + " ".join(f"vm({p})" for p in probes) + "\n.endc\n.end\n"
    cir = AC_DIR / f"{k}.cir"
    cir.write_text(text)
    r = subprocess.run(_ngspice() + ["-b", cir.relative_to(ROOT).as_posix()], cwd=ROOT, capture_output=True, text=True, timeout=600)
    if not out.is_file():
        raise RuntimeError(f"ngspice produced no output for {k}: {r.stdout[-400:]} {r.stderr[-400:]}")
    f, cols = [], [[] for _ in probes]
    for line in out.read_text().splitlines():
        v = line.split()
        if len(v) != 2 * len(probes):
            continue
        f.append(float(v[0]))
        for i in range(len(probes)):
            cols[i].append(float(v[2 * i + 1]))
    out.unlink()
    cir.unlink()
    res = {"deck_hash": k, "f_hz": [float(f"{x:.6g}") for x in f], "mag": {p: [float(f"{x:.6g}") for x in c] for p, c in zip(probes, cols)}}
    CACHE.write_json(AC_DIR, f"{k}.json", res)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--write-deck", action="store_true")
    a = ap.parse_args(argv)
    from analysis.supply_noise.models import paths as PA
    from analysis.supply_noise import inputs as IN
    from analysis._shared import netlist as NL
    from analysis.supply_noise.models import pins as PN
    groups = PN.analyse(NL.read(), IN.rail_nets(), IN.rail_at_pin, IN.v12_input_caps()["jack"]["esr_ohm"])["groups"]
    jobs = PA.jobs(groups)
    try:
        from analysis.supply_noise.models import tune as TU
        jobs += TU.jobs(groups)
    except ImportError:
        pass
    from analysis.supply_noise.models import modulation as MO
    jobs += MO.jobs(groups)
    if a.write_deck:
        for name, j in (("ripple_ac.cir", next(j for j in jobs if j["name"] == "3V8/typ")), ("tune_line.cir", next((j for j in jobs if j["name"] == "tune/chain/typ/typ"), None))):
            if j:
                (HERE / name).write_text(j["deck"] + "\n")
                print("wrote", name)
        return 0
    todo = [j for j in jobs if cached(j["deck"]) is None]
    print(f"{len(jobs)} decks, {len(todo)} without a stored result")
    if a.run:
        for j in todo:
            run(j["deck"], j["probes"])
            print("ran", j["name"])
    elif a.plan:
        for j in jobs:
            print(("cached  " if cached(j["deck"]) else "missing ") + j["name"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
