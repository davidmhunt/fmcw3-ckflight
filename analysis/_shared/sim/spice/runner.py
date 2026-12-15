"""Deterministic, content-hash-cached SPICE runner (`ngspice` + LTspice hook).

Uses the simulator-agnostic `analysis/_shared/sim/cache.py` so cache files live inside
the calling domain's gitignored `build/sim_cache/` directory and `--check` / `pytest`
never mutate tracked files.
"""
from __future__ import annotations

import math
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
from typing import Any

import numpy as np

from .. import cache as SIM_CACHE

ROOT = pathlib.Path(__file__).resolve().parents[4]
RUNNER_VERSION = "ngspice-runner-v2"

_UIC_TRAN_RE = re.compile(r"^\s*\.?tran\b.*\buic\b", re.I)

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


def check_no_uic(cir_text: str, *, startup_transient: bool = False) -> None:
    """Reject SPICE transient `uic` unless `startup_transient=True` (PLAN.md Step 3 / Rubric C).

    `uic` bypasses `.op` DC initialization and injects artificial LC startup ringing that
    corrupts steady-state ripple and operating-point measurements.
    """
    if startup_transient:
        return
    for lineno, raw in enumerate(cir_text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("*"):
            continue
        code = stripped.split(";", 1)[0]
        if _UIC_TRAN_RE.search(code):
            raise ValueError(
                f"SPICE deck line {lineno} uses 'uic' ({stripped!r}); pass startup_transient=True "
                "only when startup transient behavior is the phenomenon under study"
            )


def _trapz_mean(t: np.ndarray, y: np.ndarray) -> float:
    span = float(t[-1] - t[0])
    if span <= 0.0:
        return float(np.mean(y))
    trap = getattr(np, "trapezoid", None) or np.trapz
    return float(trap(y, t) / span)


def check_transient_settling(
    waveforms: dict[str, list[float]],
    signals: list[str],
    *,
    mode: str,
    period_s: float | None = None,
    max_tau_s: float | None = None,
    settle_start_s: float | None = None,
) -> dict[str, dict[str, Any]]:
    """Mode-separated, period- & time-scale-aware transient settling proof (PLAN.md Step 3 / Rubric C).

    Modes:
      - `mode="dc"`: splits the sampled window in half and asserts
        `|mean_2 - mean_1| <= max(1e-4 * |mean|, 1e-6)`.
      - `mode="ripple"`: requires `period_s > 0`, aligns two consecutive equal half-windows
        to exact integer multiples of `period_s` (ending at `t[-1]`, resampled uniformly to
        remove non-uniform SPICE timestep bias), and asserts BOTH:
          * DC drift: `|mean_2 - mean_1| <= max(0.02 * pp, 1e-9)`
          * Cycle-to-cycle amplitude stability: `|pp_2 - pp_1| <= max(0.02 * pp, 1e-9)`
        so a multi-volt DC bias never swallows sub-mV ripple.
    If `max_tau_s` is provided, also asserts `settle_start >= 5 * max_tau_s`.
    """
    if mode not in ("dc", "ripple"):
        raise ValueError(f"unsupported settling mode {mode!r} (expected 'dc' or 'ripple')")
    t = np.asarray(waveforms.get("time", []), dtype=float)
    if t.size < 4:
        raise ValueError("transient waveform must contain at least 4 time samples")
    if not np.all(np.diff(t) >= 0):
        raise ValueError("transient time axis must be monotonically non-decreasing")

    t0 = float(t[0])
    t1 = float(t[-1])
    span = t1 - t0
    if span <= 0.0:
        raise ValueError("transient waveform has zero time span")

    eff_start = float(t0 if settle_start_s is None else settle_start_s)
    if max_tau_s is not None:
        if max_tau_s < 0:
            raise ValueError(f"max_tau_s must be non-negative (got {max_tau_s})")
        req_start = 5.0 * float(max_tau_s)
        if eff_start + 1e-15 < req_start:
            raise RuntimeError(
                f"Unsettled transient time-scale: settle_start={eff_start:.3e} s < 5 * max_tau_s={req_start:.3e} s "
                f"(max_tau_s={max_tau_s:.3e} s)"
            )

    report: dict[str, dict[str, Any]] = {}
    if mode == "dc":
        t_mid = 0.5 * (t0 + t1)
        g1 = np.linspace(t0, t_mid, 256)
        g2 = np.linspace(t_mid, t1, 256)
        for sig in signals:
            if sig not in waveforms:
                raise KeyError(f"signal {sig!r} not found in transient waveforms")
            y = np.asarray(waveforms[sig], dtype=float)
            y1 = np.interp(g1, t, y)
            y2 = np.interp(g2, t, y)
            m1 = _trapz_mean(g1, y1)
            m2 = _trapz_mean(g2, y2)
            m_all = 0.5 * (m1 + m2)
            drift = abs(m2 - m1)
            lim = max(1e-4 * abs(m_all), 1e-6)
            if drift > lim:
                raise RuntimeError(
                    f"Unsettled DC transient on {sig!r}: |mean_2 - mean_1|={drift:.3e} > limit {lim:.3e} "
                    f"(mean_1={m1:.6g}, mean_2={m2:.6g})"
                )
            report[sig] = {
                "mode": "dc",
                "mean": m_all,
                "mean_1": m1,
                "mean_2": m2,
                "dc_drift": drift,
                "dc_limit": lim,
                "settle_start_s": eff_start,
                "max_tau_s": max_tau_s,
                "settled": True,
            }
        return report

    # mode == "ripple"
    if period_s is None or period_s <= 0.0:
        raise ValueError("mode='ripple' requires a positive period_s")
    n_cycles = int(math.floor((span / period_s) + 1e-9))
    half_cycles = n_cycles // 2
    if half_cycles < 1:
        raise RuntimeError(
            f"Ripple settling window ({span:.3e} s) covers fewer than 2 full cycles of period_s={period_s:.3e} s"
        )
    half_span = half_cycles * period_s
    t_end = t1
    t_mid = t_end - half_span
    t_start = t_end - 2.0 * half_span
    n_pts = max(256, 64 * half_cycles + 1)
    g1 = np.linspace(t_start, t_mid, n_pts)
    g2 = np.linspace(t_mid, t_end, n_pts)

    for sig in signals:
        if sig not in waveforms:
            raise KeyError(f"signal {sig!r} not found in transient waveforms")
        y = np.asarray(waveforms[sig], dtype=float)
        y1 = np.interp(g1, t, y)
        y2 = np.interp(g2, t, y)
        m1 = _trapz_mean(g1, y1)
        m2 = _trapz_mean(g2, y2)
        pp1 = float(np.max(y1) - np.min(y1))
        pp2 = float(np.max(y2) - np.min(y2))
        pp = max(pp1, pp2)
        dc_drift = abs(m2 - m1)
        pp_drift = abs(pp2 - pp1)
        lim = max(0.02 * pp, 1e-9)
        if dc_drift > lim:
            raise RuntimeError(
                f"Unsettled ripple DC drift on {sig!r}: |mean_2 - mean_1|={dc_drift:.3e} > 2% of pp ({lim:.3e}, pp={pp:.3e})"
            )
        if pp_drift > lim:
            raise RuntimeError(
                f"Unsettled ripple amplitude on {sig!r}: |pp_2 - pp_1|={pp_drift:.3e} > 2% of pp ({lim:.3e}, pp1={pp1:.3e}, pp2={pp2:.3e})"
            )
        report[sig] = {
            "mode": "ripple",
            "mean": 0.5 * (m1 + m2),
            "mean_1": m1,
            "mean_2": m2,
            "dc_drift": dc_drift,
            "pp": pp,
            "pp_1": pp1,
            "pp_2": pp2,
            "pp_drift": pp_drift,
            "limit": lim,
            "half_cycles": half_cycles,
            "period_s": period_s,
            "settle_start_s": eff_start,
            "max_tau_s": max_tau_s,
            "settled": True,
        }
    return report


def run_ngspice_tran(
    cir_text: str,
    signal_names: list[str],
    *,
    cwd: pathlib.Path | None = None,
    cache_dir: pathlib.Path | None = None,
    extra_files: list[pathlib.Path] | None = None,
    timeout: float = 45.0,
    startup_transient: bool = False,
    settle_mode: str | None = None,
    settle_signals: list[str] | None = None,
    period_s: float | None = None,
    max_tau_s: float | None = None,
    settle_start_s: float | None = None,
) -> dict[str, Any]:
    """Run an `ngspice -b` transient deck whose `.control` block executes `wrdata __WRDATA__ ...`.

    Enforces:
      - `uic` rejected unless `startup_transient=True`.
      - Optional mode-separated settling check (`settle_mode="dc" | "ripple"`, `period_s`, `max_tau_s`).
    """
    check_no_uic(cir_text, startup_transient=startup_transient)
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
        if settle_mode is not None:
            hit["settling"] = check_transient_settling(
                hit["waveforms"],
                settle_signals or signal_names,
                mode=settle_mode,
                period_s=period_s,
                max_tau_s=max_tau_s,
                settle_start_s=settle_start_s,
            )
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

    out: dict[str, Any] = {"waveforms": waves, "hash": key, "returncode": r.returncode, "cached": False}
    if settle_mode is not None:
        out["settling"] = check_transient_settling(
            waves,
            settle_signals or signal_names,
            mode=settle_mode,
            period_s=period_s,
            max_tau_s=max_tau_s,
            settle_start_s=settle_start_s,
        )
    SIM_CACHE.write_json(cache_dir, cname, out)
    return out
