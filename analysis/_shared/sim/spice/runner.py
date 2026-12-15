"""Deterministic, content-hash-cached SPICE runner (`ngspice` + LTspice hook).

Uses the simulator-agnostic `analysis/_shared/sim/cache.py` so cache files live inside
the calling domain's gitignored `build/sim_cache/` directory and `--check` / `pytest`
never mutate tracked files.
"""
from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess
import tempfile
from typing import Any

from .. import cache as SIM_CACHE

ROOT = pathlib.Path(__file__).resolve().parents[4]
RUNNER_VERSION = "ngspice-runner-v2"

_OP_LINE_RE = re.compile(r"^\s*([a-zA-Z0-9_.\(\)#]+)\s+([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*$")
_MEAS_LINE_RE = re.compile(
    r"^\s*(?:v\(([a-zA-Z0-9_.]+)\)|([a-zA-Z_][a-zA-Z0-9_]*))\s*=\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)",
    re.M | re.I,
)


def ngspice_cmd() -> list[str]:
    """Return command prefix to invoke `ngspice` directly or through `./run --docker`."""
    exe = shutil.which("ngspice")
    if exe:
        return [exe]
    run_sh = ROOT / "run"
    if run_sh.is_file():
        return [str(run_sh), "--docker", "ngspice"]
    raise RuntimeError("ngspice not found on PATH and ./run wrapper not available")


def _parse_op_log(stdout: str) -> dict[str, float]:
    """Parse `print` / `.op` node voltages and `.meas` outputs from ngspice batch stdout."""
    nodes: dict[str, float] = {}
    in_table = False
    for line in stdout.splitlines():
        if "Node" in line and "Voltage" in line:
            in_table = True
            continue
        if in_table:
            if line.strip().startswith("---"):
                continue
            if not line.strip():
                in_table = False
                continue
            m = _OP_LINE_RE.match(line)
            if m:
                k = m.group(1).lower()
                if k.startswith("v(") and k.endswith(")"):
                    k = k[2:-1]
                nodes[k] = float(m.group(2))
    for m in _MEAS_LINE_RE.finditer(stdout):
        k = (m.group(1) or m.group(2)).lower()
        if k not in ("temp", "tnom", "total"):
            nodes[k] = float(m.group(3))
    return nodes


def run_ngspice_op(
    cir_text: str,
    *,
    cwd: pathlib.Path | None = None,
    cache_dir: pathlib.Path | None = None,
    extra_files: list[pathlib.Path] | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Run an `ngspice -b` DC operating-point netlist, cached by content hash.

    Returns `{"nodes": {name_lower: float}, "cached": bool, "hash": str, "returncode": int}`.
    """
    key = SIM_CACHE.content_hash(cir_text, extra_files=extra_files, salt=RUNNER_VERSION)
    cname = f"op_{key}.json"
    hit = SIM_CACHE.read_json(cache_dir, cname)
    if hit is not None:
        hit["cached"] = True
        return hit

    work_base = cwd or ROOT
    with tempfile.TemporaryDirectory(prefix="ngspice_op_") as tmp:
        cir_path = pathlib.Path(tmp) / "deck.cir"
        cir_path.write_text(cir_text)
        cmd_prefix = ngspice_cmd()
        if "--docker" in cmd_prefix:
            rel_tmp_dir = pathlib.Path(cache_dir) if cache_dir else (work_base / "build" / "sim_cache")
            rel_tmp_dir.mkdir(parents=True, exist_ok=True)
            deck = rel_tmp_dir / f".tmp_{os.getpid()}_{key[:8]}.cir"
            deck.write_text(cir_text)
            try:
                rel_deck = deck.resolve().relative_to(ROOT.resolve()).as_posix()
                r = subprocess.run(
                    [*cmd_prefix, "-b", rel_deck],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
            finally:
                deck.unlink(missing_ok=True)
        else:
            r = subprocess.run(
                [*cmd_prefix, "-b", str(cir_path)],
                cwd=work_base,
                capture_output=True,
                text=True,
                timeout=timeout,
            )

    if r.returncode != 0:
        tail = (r.stderr.strip() or r.stdout.strip())[-1500:]
        raise RuntimeError(f"ngspice -b failed (exit {r.returncode}):\n{tail}")

    nodes = dict(sorted(_parse_op_log(r.stdout).items()))
    if not nodes:
        raise RuntimeError(f"ngspice -b produced no parsed operating-point nodes:\n{r.stdout[-1200:]}")

    out = {"nodes": nodes, "hash": key, "returncode": r.returncode, "cached": False}
    SIM_CACHE.write_json(cache_dir, cname, out)
    return out


def _parse_wrdata(path: pathlib.Path, signal_names: list[str]) -> dict[str, list[float]]:
    """Parse `ngspice` `wrdata` whitespace table (`t s0 t s1 ...` or `t s0 s1 ...`)."""
    t_vals: list[float] = []
    cols: dict[str, list[float]] = {n: [] for n in signal_names}
    for line in path.read_text().splitlines():
        parts = line.split()
        if not parts:
            continue
        try:
            nums = [float(x) for x in parts]
        except ValueError:
            continue
        # ngspice `wrdata file v(a) v(b)` writes pairs: (time, v(a), time, v(b))
        if len(nums) == 2 * len(signal_names):
            t_vals.append(nums[0])
            for idx, name in enumerate(signal_names):
                cols[name].append(nums[2 * idx + 1])
        elif len(nums) == len(signal_names) + 1:
            t_vals.append(nums[0])
            for idx, name in enumerate(signal_names):
                cols[name].append(nums[idx + 1])
    return {"time": t_vals, **cols}


def run_ngspice_tran(
    cir_text: str,
    signal_names: list[str],
    *,
    cwd: pathlib.Path | None = None,
    cache_dir: pathlib.Path | None = None,
    extra_files: list[pathlib.Path] | None = None,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Run an `ngspice -b` transient deck whose `.control` block executes `wrdata __WRDATA__ ...`.

    Replaces the `__WRDATA__` placeholder with a temporary output path, parses the resulting
    time-domain waveforms into `{time: [...], sig: [...]}`, caches deterministically in
    `cache_dir`, and returns `{"waveforms": ..., "hash": ..., "cached": bool}`.
    """
    if "__WRDATA__" not in cir_text:
        raise ValueError("transient deck must contain __WRDATA__ placeholder for wrdata output")
    key = SIM_CACHE.content_hash(
        cir_text + "\n--SIGS--" + ",".join(signal_names),
        extra_files=extra_files,
        salt=RUNNER_VERSION + "-tran",
    )
    cname = f"tran_{key}.json"
    hit = SIM_CACHE.read_json(cache_dir, cname)
    if hit is not None:
        hit["cached"] = True
        return hit

    work_base = cwd or ROOT
    cmd_prefix = ngspice_cmd()
    use_docker = "--docker" in cmd_prefix
    if use_docker:
        rel_tmp_dir = pathlib.Path(cache_dir) if cache_dir else (work_base / "build" / "sim_cache")
        rel_tmp_dir.mkdir(parents=True, exist_ok=True)
        deck = rel_tmp_dir / f".tmp_tr_{os.getpid()}_{key[:8]}.cir"
        wfile = rel_tmp_dir / f".tmp_tr_{os.getpid()}_{key[:8]}.dat"
        rel_w = wfile.resolve().relative_to(ROOT.resolve()).as_posix()
        deck.write_text(cir_text.replace("__WRDATA__", rel_w))
        try:
            rel_deck = deck.resolve().relative_to(ROOT.resolve()).as_posix()
            r = subprocess.run(
                [*cmd_prefix, "-b", rel_deck],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if r.returncode != 0 or not wfile.is_file():
                tail = (r.stderr.strip() or r.stdout.strip())[-1500:]
                raise RuntimeError(f"ngspice tran failed (exit {r.returncode}):\n{tail}")
            waves = _parse_wrdata(wfile, signal_names)
        finally:
            deck.unlink(missing_ok=True)
            wfile.unlink(missing_ok=True)
    else:
        with tempfile.TemporaryDirectory(prefix="ngspice_tran_") as tmp:
            tdir = pathlib.Path(tmp)
            wfile = tdir / "out.dat"
            deck = tdir / "deck.cir"
            deck.write_text(cir_text.replace("__WRDATA__", str(wfile)))
            r = subprocess.run(
                [*cmd_prefix, "-b", str(deck)],
                cwd=work_base,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if r.returncode != 0 or not wfile.is_file():
                tail = (r.stderr.strip() or r.stdout.strip())[-1500:]
                raise RuntimeError(f"ngspice tran failed (exit {r.returncode}):\n{tail}")
            waves = _parse_wrdata(wfile, signal_names)

    if not waves.get("time"):
        raise RuntimeError("ngspice tran produced 0 waveform samples")

    out = {"waveforms": waves, "hash": key, "returncode": r.returncode, "cached": False}
    SIM_CACHE.write_json(cache_dir, cname, out)
    return out
