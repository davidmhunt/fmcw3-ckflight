"""Simulator-agnostic content-hash caching utilities (`analysis/_shared/sim/cache.py`).

Shared across all simulation engines in the analysis suite:
  - SPICE (`ngspice` / LTspice under `analysis/_shared/sim/spice/`)
  - RF / EM (`scikit-rf` Touchstone cascades & `openEMS` 3D EM under `analysis/_shared/sim/rf/`)

Keeping cache hashing and atomic JSON I/O here ensures every domain hits Rule 6 (`< 60 s`)
deterministically without copying cache boilerplate.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
from typing import Any


def content_hash(
    payload: str | bytes,
    *,
    extra_files: list[pathlib.Path] | None = None,
    salt: str = "",
) -> str:
    """Return a 24-hex-char SHA-256 cache key over `payload`, `salt`, and sorted `extra_files`."""
    h = hashlib.sha256()
    if salt:
        h.update(salt.encode("utf-8"))
        h.update(b"\n--SALT--\n")
    h.update(payload.encode("utf-8") if isinstance(payload, str) else payload)
    for fp in sorted((pathlib.Path(p) for p in (extra_files or [])), key=lambda p: p.as_posix()):
        if fp.is_file():
            h.update(b"\n--FILE:" + fp.name.encode("utf-8") + b"--\n")
            h.update(fp.read_bytes())
    return h.hexdigest()[:24]


def read_json(cache_dir: pathlib.Path | None, name: str) -> dict[str, Any] | None:
    """Read a cached JSON record if present; return None on miss."""
    if cache_dir is None:
        return None
    p = pathlib.Path(cache_dir) / name
    if not p.is_file():
        return None
    return json.loads(p.read_text())


def write_json(cache_dir: pathlib.Path | None, name: str, data: dict[str, Any]) -> pathlib.Path | None:
    """Atomically write a deterministic (`sort_keys=True`) JSON cache entry."""
    if cache_dir is None:
        return None
    cdir = pathlib.Path(cache_dir)
    cdir.mkdir(parents=True, exist_ok=True)
    target = cdir / name
    tmp = target.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, target)
    return target
