"""openEMS set-up and result cache (`analysis/_shared/sim/rf/em.py`), shared by `layout` (brd-07) and `rf_chain` (brd-04).

Two jobs, both usable without openEMS installed (the domain build runs in the plain tools image and
only reads cached results; the runs themselves go through `./run --sim`):

  - Stackup: `load_stackup()` reads `analysis/_shared/stackup.yaml`; `layer_z()` turns it into the
    z position of every layer (mm, L1 top surface at z = 0, growing downward is negative z).
  - Cache: a run is keyed by a hash of its full parameter dict plus the stackup file, so a changed
    geometry, mesh or stackup is a miss. `cached_run(key_params, run_fn, cache_dir)` returns the
    stored JSON on a hit and calls `run_fn()` (which needs openEMS) only on a miss.

`mesh_pair()` gives the (fine, coarse) mesh settings every structure is run with; the coarse mesh
shows the result has settled when the two agree within a stated tolerance (`settled()`).
"""
from __future__ import annotations

import pathlib
from typing import Any, Callable

from ..cache import content_hash, read_json, write_json

ROOT = pathlib.Path(__file__).resolve().parents[4]
STACKUP_FILE = ROOT / "analysis" / "_shared" / "stackup.yaml"

SCHEMA = "em-cache-1"


def openems_available() -> bool:
    """True when the openEMS and CSXCAD Python modules import (the `fmcw3-sim` image)."""
    try:
        import CSXCAD  # noqa: F401
        import openEMS  # noqa: F401
    except ImportError:
        return False
    return True


def load_stackup(path: pathlib.Path = STACKUP_FILE) -> dict[str, Any]:
    import yaml

    return yaml.safe_load(pathlib.Path(path).read_text())


def layer_z(stackup: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Each layer with `z_top_mm` and `z_bot_mm`; the top surface of L1 copper is z = 0, below it is negative."""
    st = stackup or load_stackup()
    z = 0.0
    out = []
    for lay in st["layers"]:
        t = float(lay["thickness_mm"])
        out.append({**lay, "z_top_mm": z, "z_bot_mm": z - t})
        z -= t
    return out


def total_thickness_mm(stackup: dict[str, Any] | None = None) -> float:
    return sum(float(lay["thickness_mm"]) for lay in (stackup or load_stackup())["layers"])


def mesh_pair(lambda_min_mm: float, *, fine_div: int = 20, coarse_div: int = 10) -> dict[str, dict[str, float]]:
    """Fine and coarse maximum cell size (mm) from the shortest wavelength in the model (cells per wavelength)."""
    return {
        "fine": {"cells_per_wavelength": fine_div, "max_cell_mm": lambda_min_mm / fine_div},
        "coarse": {"cells_per_wavelength": coarse_div, "max_cell_mm": lambda_min_mm / coarse_div},
    }


def settled(fine: float, coarse: float, tol: float) -> bool:
    """The coarse result agrees with the fine one within `tol` (same unit as the values)."""
    return abs(fine - coarse) <= tol


def cache_key(params: dict[str, Any], *, stackup_file: pathlib.Path = STACKUP_FILE, salt: str = "") -> str:
    """Hash of the full parameter dict (geometry, ports, mesh, boundaries, frequencies) and the stackup file."""
    import json

    payload = json.dumps(params, sort_keys=True, default=str)
    return content_hash(payload, extra_files=[stackup_file], salt=f"{SCHEMA}:{salt}")


def read_cached(cache_dir: pathlib.Path, name: str, params: dict[str, Any]) -> dict[str, Any] | None:
    """The stored result of run `name` for exactly these parameters, or None (never a stale result)."""
    rec = read_json(cache_dir, f"{name}.json")
    if rec and rec.get("key") == cache_key(params):
        return rec
    return None


def write_cached(cache_dir: pathlib.Path, name: str, params: dict[str, Any], result: dict[str, Any]) -> pathlib.Path | None:
    rec = {"schema": SCHEMA, "name": name, "key": cache_key(params), "params": params, "result": result}
    return write_json(cache_dir, f"{name}.json", rec)


def cached_run(
    name: str,
    params: dict[str, Any],
    run_fn: Callable[[], dict[str, Any]],
    cache_dir: pathlib.Path,
    *,
    allow_run: bool = True,
) -> dict[str, Any]:
    """Return the cached result for `params`; on a miss run `run_fn()` (needs openEMS) and store it.

    With `allow_run=False` (the domain build) a miss raises `LookupError` so the caller can flag the
    evaluation as "EM run not cached" rather than start a long run inside the build.
    """
    rec = read_cached(cache_dir, name, params)
    if rec is not None:
        return rec["result"]
    if not allow_run:
        raise LookupError(f"no cached EM result for {name} with these parameters")
    if not openems_available():
        raise RuntimeError("openEMS is not importable here; run through `./run --sim`")
    result = run_fn()
    write_cached(cache_dir, name, params, result)
    return result
