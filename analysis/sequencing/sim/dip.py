#!/usr/bin/env python3
"""ngspice transient runner of `analysis/sequencing/` (SEQ-06, a short 12 V dip and off-on): the decks of `models/dip.py`, run through `sim/tran.py`, cached by content hash.

    ./run uv run python analysis/sequencing/sim/dip.py --plan          # the decks and which have a stored result
    ./run uv run python analysis/sequencing/sim/dip.py --run           # run the decks that have no stored result (ngspice, tools image)
    ./run uv run python analysis/sequencing/sim/dip.py --run u_typ_1ms # run one corner again
    ./run uv run python analysis/sequencing/sim/dip.py --write-deck    # write sim/dip.cir (the typical deck, a 1 ms dip)

Each run starts from the all-off state, brings the board up, interrupts 12 V at 0.6 s for the dip length and restores it (see `models/dip.py`). The domain build only reads `sim/dip/<hash>.json`.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.sequencing.sim import tran as TRAN  # noqa: E402

OUT_DIR = HERE / "dip"


def cached(job: dict) -> dict | None:
    return TRAN.cached(OUT_DIR, job)


def load(job: dict) -> dict:
    return TRAN.load(OUT_DIR, job, "dip.py")


def run(job: dict) -> dict:
    return TRAN.run(OUT_DIR, job)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--run", nargs="*", metavar="CORNER", default=None)
    ap.add_argument("--write-deck", action="store_true")
    a = ap.parse_args(argv)
    from analysis.sequencing.models import dip as DP
    js = DP.jobs()
    if a.write_deck:
        (HERE / "dip.cir").write_text(next(j for j in js if j["name"] == DP.TYP)["deck"])
        print("wrote dip.cir")
        return 0
    if a.run is not None:
        for j in [j for j in js if (j["name"] in a.run if a.run else cached(j) is None)]:
            run(j)
            print("ran", j["name"], flush=True)
        return 0
    for j in js:
        print(("cached  " if cached(j) else "missing ") + j["name"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
