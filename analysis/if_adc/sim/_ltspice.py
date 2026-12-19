"""LTspice batch helper for the sim-image runners of `analysis/if_adc/sim/` (the image has numpy and spicelib but no yaml, so the decks are planned in the tools image).

`run_decks(jobs, out, post, only)` runs every job (`{"key", "names", "deck", ...}`) with no stored result in `out`, calls `post(raw_path, job)` for the dict to store and writes
`out/<key>.json`. Imported by name from the runner scripts that sit beside it."""
from __future__ import annotations

import json
import os
import pathlib
import tempfile
from typing import Callable


def run_decks(jobs: list[dict], out: pathlib.Path, post: Callable[[str, dict], dict], only: list[str], root: pathlib.Path, timeout: int = 3000) -> None:
    work = pathlib.Path(tempfile.mkdtemp(prefix="ifadc_"))
    prefix = pathlib.Path(os.environ.get("LTSPICE_PREFIX", "/opt/wineprefix"))
    lt_dir = prefix / "drive_c/Program Files/ADI/LTspice"
    pre = work / "wineprefix"
    pre.mkdir(parents=True, exist_ok=True)
    for q in list(prefix.iterdir()):                      # the baked prefix belongs to root: link its top level into one this user owns
        link = pre / q.name
        if not link.exists() and not link.is_symlink():
            link.symlink_to(q)
    os.environ.update(WINEPREFIX=str(pre), WINEDEBUG="-all", USER="root", LTSPICEFOLDER=str(lt_dir), LTSPICEEXECUTABLE="LTspice.exe")
    from spicelib import SimRunner
    from spicelib.simulators.ltspice_simulator import LTspice
    out.mkdir(parents=True, exist_ok=True)
    for j in jobs:
        key = j["key"]
        if only and key not in only:
            continue
        dest = out / f"{key}.json"
        if dest.is_file() and not only:
            continue
        d = work / key
        d.mkdir(exist_ok=True)
        net = work / f"{key}.net"
        net.write_text(j["deck"])
        runner = SimRunner(output_folder=str(d), simulator=LTspice)
        rawf, logf = runner.run_now(str(net), run_filename=f"{key}.net", timeout=timeout)
        raw = d / f"{key}.raw"
        if not raw.exists():
            log = pathlib.Path(logf).read_text(errors="replace") if logf and pathlib.Path(logf).exists() else ""
            raise RuntimeError(f"no raw file for {key} ({j['names']}); log: {log[-1500:]}")
        res = {"key": key, "names": j["names"], **{k: j[k] for k in j.get("keep", [])}, **post(str(raw), j)}
        dest.write_text(json.dumps(res, separators=(",", ":")))
        print(f"stored {dest.relative_to(root)} ({j['names']})", flush=True)


def interp3(t, v, tq):
    """Cubic (4-point Lagrange) interpolation of raw samples `v(t)` onto `tq` (numpy arrays)."""
    import numpy as np
    i = np.clip(np.searchsorted(t, tq) - 2, 0, len(t) - 4)
    out = np.zeros_like(tq)
    for a in range(4):
        w = np.ones_like(tq)
        for b in range(4):
            if b != a:
                w *= (tq - t[i + b]) / (t[i + a] - t[i + b])
        out += w * v[i + a]
    return out
