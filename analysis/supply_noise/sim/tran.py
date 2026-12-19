#!/usr/bin/env python3
"""ngspice transient runner of `analysis/supply_noise/` (SNS-04, the PA keying step): a deck in, the waveform at each probe out, cached by content hash.

    ./run uv run python analysis/supply_noise/sim/tran.py --plan       # list the decks `models/keying.py` needs, and which are cached
    ./run uv run python analysis/supply_noise/sim/tran.py --run        # run the decks that have no stored result (ngspice, tools image)
    ./run uv run python analysis/supply_noise/sim/tran.py --write-deck # write sim/pa_keying.cir (the typical single-event deck)

The deck has `.tran` and no control block (the runner adds `run`, `linearize` and `wrdata`). Every run starts from the deck's own `.op` (no `uic`): the regulators' impedance is a parallel
R and L (zero at DC), so the operating point is the nominal rail voltage with no load. A result stores the waveform on the deck's uniform grid, down-sampled by `keep_every`, from
`t_from` on (the whole run for the single event, the last eight periods for the periodic deck), 6 significant digits. The domain build only reads `sim/tran/<hash>.json`.
"""
from __future__ import annotations

import argparse
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared.sim import cache as CACHE  # noqa: E402

TRAN_DIR = HERE / "tran"
LIB_FILES = [ROOT / "analysis/_shared/sim/spice/regulators_ripple.lib", ROOT / "datasheets/files/murata/blm18pg181sn1d.mod"]


def key_of(deck: str, meta: str = "") -> str:
    return CACHE.content_hash(deck + "\n" + meta, extra_files=LIB_FILES)


def cached(job: dict) -> dict | None:
    return CACHE.read_json(TRAN_DIR, f"{key_of(job['deck'], job['meta'])}.json")


def load(job: dict) -> dict:
    r = cached(job)
    if r is None:
        raise FileNotFoundError("transient run not cached: ./run uv run python analysis/supply_noise/sim/tran.py --run")
    return r


def _ngspice() -> list[str]:
    exe = shutil.which("ngspice")
    return [exe] if exe else [str(ROOT / "run"), "--docker", "ngspice"]


def run(job: dict) -> dict:
    """Run one job {deck, probes, t_from, keep_every, meta} and store the waveform."""
    k = key_of(job["deck"], job["meta"])
    out = TRAN_DIR / f"{k}.dat"
    TRAN_DIR.mkdir(exist_ok=True)
    rel = out.relative_to(ROOT).as_posix()
    text = job["deck"] + "\n.control\nrun\nlinearize\nwrdata " + rel + " " + " ".join(f"v({p})" for p in job["probes"]) + "\n.endc\n.end\n"
    cir = TRAN_DIR / f"{k}.cir"
    cir.write_text(text)
    r = subprocess.run(_ngspice() + ["-b", cir.relative_to(ROOT).as_posix()], cwd=ROOT, capture_output=True, text=True, timeout=1800)
    if not out.is_file():
        raise RuntimeError(f"ngspice produced no output for {k}: {r.stdout[-400:]} {r.stderr[-400:]}")
    n = len(job["probes"])
    t, cols = [], [[] for _ in range(n)]
    for line in out.read_text().splitlines():
        v = line.split()
        if len(v) != 2 * n:
            continue
        t.append(float(v[0]))
        for i in range(n):
            cols[i].append(float(v[2 * i + 1]))
    out.unlink()
    cir.unlink()
    idx = [i for i in range(0, len(t)) if t[i] >= job["t_from"]][::job["keep_every"]]
    res = {"deck_hash": k, "t_s": [float(f"{t[i]:.9g}") for i in idx], "v": {p: [float(f"{cols[j][i]:.7g}") for i in idx] for j, p in enumerate(job["probes"])}}
    CACHE.write_json(TRAN_DIR, f"{k}.json", res)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--write-deck", action="store_true")
    a = ap.parse_args(argv)
    from analysis.supply_noise.models import keying as KY
    from analysis.supply_noise.models import pins as PN
    from analysis.supply_noise import inputs as IN
    from analysis._shared import netlist as NL
    jobs = KY.jobs(PN.analyse(NL.read(), IN.rail_nets(), IN.rail_at_pin, IN.v12_input_caps()["jack"]["esr_ohm"])["groups"])
    if a.write_deck:
        (HERE / "pa_keying.cir").write_text(next(j for j in jobs if j["name"] == "event/typ")["deck"] + "\n")
        print("wrote pa_keying.cir")
        return 0
    todo = [j for j in jobs if cached(j) is None]
    print(f"{len(jobs)} decks, {len(todo)} without a stored result")
    if a.run:
        for j in todo:
            run(j)
            print("ran", j["name"])
    elif a.plan:
        for j in jobs:
            print(("cached  " if cached(j) else "missing ") + j["name"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
