"""Helpers of the hand checks: they read committed model OUTPUT (sim/survey.json), the layout hand-over and datasheet values typed in; nothing imports `models`."""
from __future__ import annotations

import json
import math
import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
SURVEY = ROOT / "analysis" / "rf_chain" / "sim" / "survey.json"


def rows() -> dict:
    return json.loads(SURVEY.read_text())["rows"]


def survey() -> dict:
    return json.loads(SURVEY.read_text())


def layout_loss(net: str) -> float:
    seg = yaml.safe_load((ROOT / "analysis/_shared/handover/layout.yaml").read_text())["quantities"]["rf_line_segments"]["value"].get(net)
    return 0.0 if seg is None else float(seg["loss_db"])


def s21_db(path: str, f_hz: float) -> float:
    """S21 (dB) of a 'Hz S dB' two-port file at the exact frequency point (columns: f, S11 dB, ang, S21 dB, ang, ...)."""
    for ln in (ROOT / path).read_text().splitlines():
        if ln.startswith(("!", "#")) or not ln.strip():
            continue
        c = ln.split()
        if abs(float(c[0]) - f_hz) < 1.0:
            return float(c[3])
    raise ValueError(f_hz)


def star_s21_db(r: float, z0: float = 50.0) -> float:
    zin = z0 + r + (r + z0) / 2
    return 20 * math.log10(z0 / zin)
