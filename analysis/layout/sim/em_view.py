"""LAY-03: the geometry primitives and stored S-parameters of the EM runs, in the form `tools/cardkit/emfig.py` draws
(`type: em` visuals of `cards.yaml`).

Nothing here runs the solver: the set-up code (`sma_launch.py`, `rf_via.py`, `common.py`) builds the parameter set of
a run from the board file, and the stored result of that exact parameter set is looked up (`common.lookup`). A run that
is not stored is an error that says which.

    structure(name)   the modelled copper, plane cut-outs, ports, reference planes, stack-up and mesh lines of launch
                      or via `name` (P1, P2, U15, F1, F2), on the mesh of the answer
    response(name)    |S11| and |S21| of the view that answers the row, on the answer mesh and on its check mesh
"""
from __future__ import annotations

import functools
import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402
from analysis.layout.sim import common as C  # noqa: E402
from analysis.layout.sim import rf_via as RV  # noqa: E402
from analysis.layout.sim import sma_launch as SL  # noqa: E402

KINDS = {"sma_launch": (SL, SL.VIEW, C.LEVELS_DEFAULT, "SMA launch"),
         "rf_via": (RV, RV.VIEW, RV.LEVELS, "RF via")}


@functools.lru_cache(maxsize=1)
def _board() -> EX.Board:
    return EX.read_board()


@functools.lru_cache(maxsize=None)
def _groups(kind: str) -> list[dict]:
    return KINDS[kind][0].structures(_board())


def _find(name: str) -> tuple[str, dict]:
    for kind in KINDS:
        for gr in _groups(kind):
            if name in gr["members"]:
                return kind, gr
    raise ValueError(f"no distinct SMA launch or RF via has {name} as a member")


def structure(name: str) -> dict:
    kind, gr = _find(name)
    mod, view, levels, kname = KINDS[kind]
    st = C.stack()
    params = mod.params_for(gr["geometry"], levels[0], st)
    g = params["geometry"]
    win = g["window"]
    layers = [{"name": ly, "z": st["sheets"][ly], "rects": g["layers"][ly]} for ly in C.COPPER]
    ports, planes = [], []
    for n, p in enumerate(params["ports"], start=1):
        ports.append({"label": f"Port {n} ({p['layer']})", "axis": p["axis"], "centre": p["centre"], "width": p["width"],
                      "start": p["start"], "stop": p["stop"], "layer": p["layer"], "ref_layer": p["ref_layer"]})
        side = C.port_side(p, win)
        at = win[{"u0": 0, "u1": 1, "v0": 2, "v1": 3}[side]]
        planes.append({"axis": p["axis"], "at": at, "label": f"reference plane {n}"})
    keys, third = C.mesh_key_lines(params)
    mesh = {a: sorted({round(x, 4) for x in keys[a] + third[a] if -30 < x < 30}) for a in ("u", "v")}
    info = gr["infos"][gr["rep"]]
    members = ", ".join(gr["members"])
    cap = (f"Window {win[1] - win[0]:g} x {win[3] - win[2]:g} mm; outside it every layer continues as at the window edge, out through the "
           f"absorbing boundary. Zero-thickness copper, no solder mask, mesh '{params['mesh']['name']}' ({params['mesh']['detail_mm']:g} mm detail cell).")
    note = SL.CONNECTOR_NOTE if kind == "sma_launch" else (
        "the tracks are carried on straight past the board's first bend, so parts on them are not modelled")
    others = info.get("not_modelled_pads") or []
    if others:
        note += "; pads of other nets in the window: " + ", ".join(others)
    return {
        "title": f"LAY-03 {kname} {members}: what the openEMS run models",
        "window": win, "layers": layers,
        "signal": g["signal"], "barrels": g["ground_barrels"], "holes": g.get("holes", []),
        "ports": ports, "ref_planes": planes,
        "slabs": [{"z_top": s["z_top"], "z_bot": s["z_bot"], "er": s["er"]} for s in st["slabs"]],
        "mesh": mesh, "section": {"axis": "u", "at": 0.0},
        "caption": cap, "not_modelled": note,
    }


def response(name: str) -> dict:
    kind, gr = _find(name)
    mod, view, levels, kname = KINDS[kind]
    st = C.stack()
    top = mod.params_for(gr["geometry"], levels[0], st)
    raw = C.port_checks(kind, [top], st, levels[0], raw=True)
    keys = [C.port_line_key(p) for p in top["ports"]]
    z_lines = None
    if all(raw.get(k) is not None for k in keys):
        z_lines = np.column_stack([C.check_z(raw[k]) for k in keys])
    elif view == "line":
        raise ValueError(f"{name}: the plain-line port check is not stored; run --plan then --run")
    curves, f = [], None
    for role, which in zip(("answer", "check"), levels):
        params = top if role == "answer" else mod.params_for(gr["geometry"], which, st)
        res = C.lookup(f"{kind}_{gr['rep']}_{which}", params)
        if res is None:
            raise ValueError(f"{name}: the {which} mesh run is not stored for the current geometry; run --plan then --run")
        S = C.views(res, z_lines)[view]
        f = np.asarray(res["f_hz"], float)
        db = lambda x: [round(float(v), 4) for v in 20 * np.log10(np.abs(x) + 1e-15)]  # noqa: E731
        curves.append({"label": f"{which} mesh ({'answer' if role == 'answer' else 'mesh check'})", "role": role,
                       "s11_db": db(S[:, 0, 0]), "s21_db": db(S[:, 1, 0])})
    return {
        "title": f"LAY-03 {kname} {', '.join(gr['members'])}: S-parameters from the stored openEMS runs",
        "f_hz": [float(x) for x in f], "band_hz": list(C.BAND), "curves": curves,
        "view_label": f"View '{view}': " + (SL.VIEW_MEANING if kind == "sma_launch" else RV.VIEW_MEANING) + ".",
    }
