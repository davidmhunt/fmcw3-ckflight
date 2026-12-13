"""Minimal binary LTspice .raw reader (transient float64/float32 and AC complex128), split by .step."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np

_TOOLS = str(Path(__file__).resolve().parents[1])
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import asc_draw as A  # noqa: E402  (spice_float: the one SPICE number parser of the repository)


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
        vt = "<f8" if "double" in flags.lower() else "<f4"        # `.options numdgt=7` writes every trace in double precision
        dt = np.dtype([("t", "<f8")] + [(f"v{k}", vt) for k in range(1, nvar)])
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


def check_against_cir(raw_path: Path, cir_path: Path) -> tuple[str, str]:
    """Compare the hash recorded for a stored run with the committed `.cir` of the circuit.

    LTspice runs of `analysis/NN/survey_*.py` are stored as `<run>/out_<name>/<name>.raw` beside `<run>/ltspice.json`,
    which holds {name: {sha: <sha256 of the .cir at the time of the run>, ...}}. Returns (state, message): state is
    `verified` (hash equal), `mismatch` (the .cir changed since the run: message says so), or `unchecked` (no record of
    the run, or no .cir to compare with; message says why)."""
    raw_path, cir_path = Path(raw_path), Path(cir_path)
    name = raw_path.stem
    cache = raw_path.parent.parent / "ltspice.json"
    if not cache.is_file():
        return "unchecked", f"no ltspice.json beside {raw_path.parent.parent.name}/ records this run"
    if not cir_path.is_file():
        return "unchecked", f"{cir_path} not found"
    rec = json.loads(cache.read_text()).get(name, {})
    got = str(rec.get("sha", ""))[:64]
    if not got:
        return "unchecked", f"{cache.name} has no hash for {name}"
    if got != sha256_file(cir_path):
        return "mismatch", f"{name}: the stored .raw is not of the committed {cir_path.name} (hash differs); rerun LTspice first"
    return "verified", ""


def _param_lines(cir_path: Path) -> list[str]:
    """The `.param` statements of a `.cir` (a `+` line continues the one above; comments and other cards are left out)."""
    lines: list[str] = []
    for ln in Path(cir_path).read_text().splitlines():
        if ln.startswith("+") and lines:
            lines[-1] += " " + ln[1:]
        else:
            lines.append(ln)
    return [ln.split(";")[0] for ln in lines if re.match(r"\s*\.param\b", ln, re.I)]


def cir_case_tables(cir_path: Path) -> dict[str, list[float]]:
    """{param: [value of case 1, case 2, ...]} of the `.param name=table(case, 1,v1, 2,v2, ...)` lines of a `.cir`
    (values may carry SPICE suffixes: 100n, 10u, 1meg)."""
    out: dict[str, list[float]] = {}
    for ln in _param_lines(cir_path):
        for m in re.finditer(r"(\w+)\s*=\s*table\(\s*case\s*,([^)]*)\)", ln, re.I):
            vals = []
            for x in m.group(2).split(","):
                v = A.spice_float(x)
                if v is None:
                    raise ValueError(f"{cir_path}: {m.group(1)} has the value '{x.strip()}', which is not a number")
                vals.append(v)
            out[m.group(1)] = vals[1::2]
    return out


def cir_param_value(cir_path: Path, name: str) -> float:
    """A scalar `.param` of a `.cir` (`.param t1=0.0055 t2=...`), signed, with SPICE suffixes (k, m, u, n, meg). Only `.param`
    statements are searched, so a comment or a device attribute of the same name is not taken for it."""
    for ln in _param_lines(cir_path):
        m = re.search(rf"(?<![\w.]){re.escape(name)}\s*=\s*([^\s,)]+)", ln)
        if m:
            v = A.spice_float(m.group(1))
            if v is None:
                raise ValueError(f"{cir_path}: parameter {name}={m.group(1)} is not a plain number")
            return v
    raise ValueError(f"{cir_path}: no parameter '{name}'")
