"""Shared pieces of the openEMS runs of rf-02 step 4 (`sim_launch.py`, `sim_via.py`). Runs in `fmcw3-sim`
(`./run --sim`), whose Python has openEMS and CSXCAD but neither yaml nor a working matplotlib: the stackup is
repeated here (tests/test_impedance.py checks it against `stackups.yaml`) and the geometry comes from
`data/sim_geometry.json` (written by `sim_geometry.py`).

Modelling, all runs:
- metal is zero-thickness PEC at the dielectric interfaces (copper thickness and the etched trapezoid are not
  modelled; solder mask is not modelled), dielectrics lossless, layer thicknesses and Dk of JLC06161H-3313;
- planes with a hole or a void are built from rectangles (the antipad is the square of the measured radius);
- ports are openEMS microstrip ports (the line's own mode and impedance); S-parameters are relative to each
  port's own line impedance, so S11 is the reflection of the transition itself.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent

# JLC06161H-3313 dielectrics, outer layer L1 down (mm, relative permittivity), from stackups.yaml
JLC_DIELECTRICS = [
    ("prepreg 3313", 0.0994, 4.1),   # L1-L2
    ("core 0.55", 0.5500, 4.6),      # L2-L3
    ("prepreg 2116", 0.1088, 4.16),  # L3-L4
    ("core 0.55", 0.5500, 4.6),      # L4-L5
    ("prepreg 3313", 0.0994, 4.1),   # L5-L6
]

F_BAND = (5.5e9, 6.1e9)  # the VCO tuning range the board uses, with margin around 5.8 GHz
F_SPOT = 5.8e9


def geometry() -> dict:
    return json.loads((HERE / "data" / "sim_geometry.json").read_text())


def third(res: float) -> np.ndarray:
    """Mesh lines beside a strip edge (the openEMS microstrip tutorial's 1/3 - 2/3 rule)."""
    return np.array([2 * res / 3, -res / 3]) / 4


def merge_lines(groups: list, tol: float = 0.02) -> list[float]:
    """Mesh lines from several lists in priority order, dropping any line within `tol` mm of one already kept
    (a 0.004 mm cell would cut the FDTD timestep by a factor of five for nothing)."""
    kept: list[float] = []
    for grp in groups:
        for v in np.atleast_1d(grp):
            if all(abs(v - k) >= tol for k in kept):
                kept.append(float(v))
    return sorted(kept)


def rect_plane_with_holes(metal, z: float, box: tuple[float, float, float, float],
                          holes: list[tuple[float, float, float, float]], prio: int = 5) -> None:
    """A PEC sheet at height z over box = (x0, x1, y0, y1) with rectangular holes (non-overlapping, inside
    the box), built from the strips left around the holes."""
    x0, x1, y0, y1 = box
    if not holes:
        metal.AddBox([x0, y0, z], [x1, y1, z], priority=prio)
        return
    xs = sorted({x0, x1, *[h[0] for h in holes], *[h[1] for h in holes]})
    for xa, xb in zip(xs, xs[1:]):
        # cells of the column [xa, xb]: y-intervals not covered by a hole spanning this column
        cuts = sorted([(h[2], h[3]) for h in holes if h[0] <= xa + 1e-9 and h[1] >= xb - 1e-9])
        y = y0
        for ca, cb in cuts:
            if ca > y + 1e-9:
                metal.AddBox([xa, y, z], [xb, ca, z], priority=prio)
            y = max(y, cb)
        if y < y1 - 1e-9:
            metal.AddBox([xa, y, z], [xb, y1, z], priority=prio)


def z_levels(thicknesses: list[tuple[str, float, float]], z0: float = 0.0) -> list[float]:
    """Interface heights from z0 up through the dielectric list."""
    z = [z0]
    for _, t, _ in thicknesses:
        z.append(z[-1] + t)
    return z


def add_z_lines(mesh, levels: list[float], thicknesses, max_dz_prepreg: float = 0.03, max_dz_core: float = 0.12):
    for (name, t, _), a, b in zip(thicknesses, levels, levels[1:]):
        n = max(2, math.ceil(t / (max_dz_core if "core" in name else max_dz_prepreg)))
        mesh.AddLine("z", np.linspace(a, b, n + 1))


def sparams(ports, work: str, freqs: np.ndarray) -> dict:
    """S11 and S21 (port 1 excited), each relative to its port's own line impedance, plus the line
    impedances (real part, mean over the band) and the power left over (radiated or absorbed)."""
    for p in ports:
        p.CalcPort(work, freqs)
    s11 = ports[0].uf_ref / ports[0].uf_inc
    # power-wave S21: the two ports have different line impedances, so the voltage ratio is scaled by
    # sqrt(Z1 / Z2) (a = V+ / sqrt(Z)); with equal impedances this is the plain ratio
    s21 = ports[1].uf_ref / ports[0].uf_inc * np.sqrt(np.real(ports[0].Z_ref) / np.real(ports[1].Z_ref))
    return {
        "f_hz": freqs.tolist(),
        "s11_db": (20 * np.log10(np.abs(s11) + 1e-12)).tolist(),
        "s21_db": (20 * np.log10(np.abs(s21) + 1e-12)).tolist(),
        "z_port1_ohm": float(np.mean(np.real(ports[0].Z_ref))),
        "z_port2_ohm": float(np.mean(np.real(ports[1].Z_ref))),
        "power_left_pct": (100 * (1 - np.abs(s11) ** 2 - np.abs(s21) ** 2)).tolist(),
    }


def summarise(res: dict) -> dict:
    f = np.array(res["f_hz"])
    out = {}
    for key in ("s11_db", "s21_db", "power_left_pct"):
        v = np.array(res[key])
        out[key + "_at_5p8GHz"] = float(np.interp(F_SPOT, f, v))
        band = (f >= F_BAND[0]) & (f <= F_BAND[1])
        out[key + "_band_worst"] = float(v[band].max() if key != "s21_db" else v[band].min())
    out["z_port1_ohm"], out["z_port2_ohm"] = res["z_port1_ohm"], res["z_port2_ohm"]
    return out
