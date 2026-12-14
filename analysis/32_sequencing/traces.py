"""The waveforms of the timing diagram (ana-02 audit, deck item 1): the worst cases of the corner set, as built and with all
three fixes, from the same netlists powerup.py and port.py simulate (so every case is a hit of simcache.py and nothing new is
simulated when the cache is warm).

Three cases, each as built ("none") and with the three fixes ("all"); the case names are those of sim/powerup.json and
sim/port.json:
  u17s_u18s_ldos_if0_ti        the slow power corner: the slowest 1V8 ramp and the latest 3V3D (the power-up rails)
  u17s_u18s_ldof_if0_ti        the largest over-voltage of the analog pins at power-up (3V3A up before 3V0)
  supE_u17s_u18s_ldos_if0_ti   the largest over-voltage of every pin at 12 V removal, and the widest wrong removal order
Each is stored as three windows: the rails from 0 to the removal (0.25 ms step), the first 10 ms of the power-up and the
first 10 ms after 12 V is removed (0.025 ms step, with the LTC2292's VDD (3V0) and three of its driven pins).

    ./run --sim-batch python3 -u analysis/32_sequencing/traces.py      -> sim/traces.json (natively too when the cache is warm)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
OUT = HERE / "sim" / "traces.json"
RAILS = ("v12", "v3v8", "v1v0", "v1v8", "v3v3d", "v3v0", "v3v3a")
PINS = ("ainpa", "clka", "oea")                  # one pin of each group: analog, clock, control
CASES = {"rails_up": "u17s_u18s_ldos_if0_ti", "pins_up": "u17s_u18s_ldof_if0_ti", "down": "supE_u17s_u18s_ldos_if0_ti"}


def params_of(PU, name: str, fix: str) -> dict:
    """powerup.params exactly as powerup.jobs_of and port.jobs_main build the case (the netlist, and so its cache key, is the
    same)."""
    cd = dict(PU.corners())
    if name.startswith("supE_"):
        nm = name[len("supE_"):].replace("_if0_ti", "")
        return PU.params(**dict(cd[nm], **PU.sup_kw(0, 0)), u39="ti", fix=fix)
    nm = name.replace("_if0_ti", "")
    return PU.params(**cd[nm], if_amp=0.0, u39="ti", fix=fix)


def windows(t_ms, w, pins, t_off) -> dict:
    out = {}
    g = np.arange(0.0, t_off + 1e-9, 0.25)
    out["rails"] = {"t_ms": g.round(3).tolist(), **{n: np.interp(g, t_ms, w[n]).round(4).tolist() for n in RAILS}}
    for ph, t0 in (("up", 0.0), ("down", t_off - 0.5)):
        g = np.arange(t0, t0 + 10.5 + 1e-9, 0.025)
        tr = {"t_ms": g.round(3).tolist()}
        for n in RAILS:
            tr[n] = np.interp(g, t_ms, w[n]).round(4).tolist()
        for n in PINS:
            tr[n] = np.interp(g, t_ms, w[pins[n]]).round(4).tolist()
        out[ph] = tr
    return out


def main() -> int:
    import powerup as PU
    import simcache
    nl, inp, vcm_c, v = PU.build_inputs()
    loads, ia, fit = PU.load_table(nl), PU.avdd_ma(), PU.P.fit_ld39200()
    res = {"source": "analysis/32_sequencing/traces.py (the netlists of powerup.py and port.py, through simcache.py)",
           "cases": {}, "roles": CASES, "pins": list(PINS)}
    for role, name in CASES.items():
        for fix in ("none", "all"):
            p = params_of(PU, name, fix)
            text, pins, _ = PU.netlist(p, loads, fit, inp, ia, v, vcm_c)
            sim = simcache.run(text, None, ton_us=p["ton"], timeout=p["timeout_s"])
            low = {k.lower(): np.asarray(x, dtype=float) for k, x in sim.items() if k not in ("log_warn", "meas")}
            t_ms = np.abs(low["t"]) * 1e3
            w = {n: low["v(%s)" % n] for n in RAILS + tuple(sorted(set(pins.values())))}
            res["cases"]["%s_%s" % (name, fix)] = {"t_off_ms": p["t_off"], **windows(t_ms, w, pins, p["t_off"])}
            print("%-34s %s" % ("%s_%s" % (name, fix), role), flush=True)
    OUT.write_text(json.dumps(res, separators=(",", ":")))
    print("wrote %s (%s)" % (OUT.relative_to(HERE.parents[1]), simcache.summary()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
