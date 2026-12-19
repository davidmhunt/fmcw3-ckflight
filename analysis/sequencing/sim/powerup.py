#!/usr/bin/env python3
"""ngspice transient runner of `analysis/sequencing/` (SEQ-01, the power-up): a deck in, the waveform at each probe out, cached by content hash.

    ./run uv run python analysis/sequencing/sim/powerup.py --plan        # the decks `models/powerup.py` needs, and which have a stored result
    ./run uv run python analysis/sequencing/sim/powerup.py --run         # run the decks that have no stored result (ngspice, tools image)
    ./run uv run python analysis/sequencing/sim/powerup.py --run typ     # run one corner again
    ./run uv run python analysis/sequencing/sim/powerup.py --write-deck  # write sim/powerup.cir (the typical deck)

The deck has `.tran` and no control block; `sim/tran.py` (shared with the removal decks) adds `run`, `linearize` and `wrdata`, thins the waveform and keeps the statistics of the full run. Every run starts from the deck's own `.op`
(no `uic`): all sources are 0 V at t = 0, so the operating point is the all-off state, and the start from zero is the transient. The domain build only reads `sim/powerup/<hash>.json`.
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

OUT_DIR = HERE / "powerup"


def cached(job: dict) -> dict | None:
    return TRAN.cached(OUT_DIR, job)


def load(job: dict) -> dict:
    return TRAN.load(OUT_DIR, job, "powerup.py")


def run(job: dict) -> dict:
    return TRAN.run(OUT_DIR, job)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--run", nargs="*", metavar="CORNER", default=None)
    ap.add_argument("--write-deck", action="store_true")
    a = ap.parse_args(argv)
    from analysis.sequencing.models import powerup as PU
    js = PU.jobs()
    if a.write_deck:
        (HERE / "powerup.cir").write_text(next(j for j in js if j["name"] == "typ")["deck"])
        print("wrote powerup.cir")
        return 0
    if a.run is not None:
        todo = [j for j in js if (j["name"] in a.run if a.run else cached(j) is None)]
        for j in todo:
            run(j)
            print("ran", j["name"], flush=True)
        return 0
    for j in js:
        print(("cached  " if cached(j) else "missing ") + j["name"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
