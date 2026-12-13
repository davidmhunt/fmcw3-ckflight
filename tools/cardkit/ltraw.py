"""Minimal binary LTspice .raw reader (transient float64/float32 and AC complex128), split by .step."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_raw(path: str | Path) -> dict:
    """Read a binary LTspice .raw file and split stepped runs where the sweep axis restarts."""
    b = Path(path).read_bytes()
    marker = "Binary:\n".encode("utf-16-le")
    i = b.find(marker)
    if i < 0:
        raise ValueError(f"{path}: not a binary LTspice raw file")
    hdr = b[:i].decode("utf-16-le")
    data = b[i + len(marker):]
    nvar = int(re.search(r"No\. Variables:\s*(\d+)", hdr).group(1))
    npts = int(re.search(r"No\. Points:\s*(\d+)", hdr).group(1))
    flags = re.search(r"Flags:\s*(.*)", hdr).group(1)
    names = []
    for ln in hdr.split("Variables:")[-1].strip().splitlines():
        t = ln.split()
        if len(t) >= 3:
            names.append(t[1])
    names = names[:nvar]
    if "complex" in flags:
        arr = np.frombuffer(data[:npts * nvar * 16], dtype=np.complex128).reshape(npts, nvar)
        x = np.abs(arr[:, 0].real)
        cols = {n: arr[:, k] for k, n in enumerate(names)}
    else:
        dt = np.dtype([("t", "<f8")] + [(f"v{k}", "<f4") for k in range(1, nvar)])
        arr = np.frombuffer(data[:npts * dt.itemsize], dtype=dt)
        x = np.abs(arr["t"])
        cols = {names[0]: x}
        for k in range(1, nvar):
            cols[names[k]] = arr[f"v{k}"].astype(float)
    starts = [0] + [int(k) + 1 for k in np.where(np.diff(x) < 0)[0]] + [len(x)]
    steps = []
    for a, z in zip(starts[:-1], starts[1:]):
        steps.append({n: v[a:z] for n, v in cols.items()})
    return dict(names=names, flags=flags, steps=steps, header=hdr)


def verified_raw(sim_dir: Path, raw_dir: Path, name: str, cache_file: str = "ltspice.json") -> dict:
    """Load `<raw_dir>/out_<name>/<name>.raw`, refusing if `<sim_dir>/<name>.cir` changed since the cached run."""
    cache_path = raw_dir / cache_file
    if cache_path.is_file():
        cache = json.loads(cache_path.read_text())
        want = sha256_file(sim_dir / f"{name}.cir")
        got = cache.get(name, {}).get("sha", "")[:64]
        if got and got != want:
            raise RuntimeError(
                f"{name}: stored .raw output does not match committed {name}.cir (sha mismatch); rerun LTspice first"
            )
    return read_raw(raw_dir / f"out_{name}" / f"{name}.raw")
