"""The stored results of the models of this folder and the facts of the report and deck (ana-05 step 7).

Nothing here computes a result: `J(name)` reads a committed JSON of `sim/` written by a model (sources.json, paths.json, effects.json,
loadstep.json, compare.json, options.json), `V(...)` turns one stored number into the text a slide or the report prints and records
where it came from, `D(...)` a fact derived from stored numbers, `S(...)` a word. The record is `build/facts_sources.csv`.
The lookup is the one of 34_if_adc/ifdata.py, pointed at this folder.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

_spec = importlib.util.spec_from_file_location("ifdata_kit", REPO / "analysis" / "34_if_adc" / "ifdata.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
_mod.HERE = HERE
_mod.SIM = HERE / "sim"
_mod._cache.clear()
_mod.MODEL.clear()
_mod.MODEL.update({"sources.json": "sources.py", "paths.json": "paths.py", "effects.json": "effects.py", "loadstep.json": "loadstep.py",
                   "compare.json": "compare.py", "options.json": "options.py", "deep_dives.json": "deep_dives.py",
                   "tune_board.json": "tune_board.py", "survey.json": "survey.py"})

F, SRC, J, get, D, S, write_sources = _mod.F, _mod.SRC, _mod.J, _mod.get, _mod.D, _mod.S, _mod.write_sources

ROUND_LOSS = 0.2      # a printed number further than this (fraction) from the stored one has lost its meaning (1.4 printed as 1)


def V(name: str, file: str, path: tuple, fmt: str = "{:.1f}", scale: float = 1.0, neg: bool = False) -> str:
    """ifdata's V, refusing a format that prints a non-zero stored number as zero ("0", "0.0", "-0.0") or as a number more than
    `ROUND_LOSS` away from it: the format of each fact is chosen to its significant figures (review fix of ana-05)."""
    text = _mod.V(name, file, path, fmt, scale, neg)
    raw = float(get(file, path)) * scale * (-1 if neg else 1)
    try:
        shown = float(text)
    except ValueError:
        return text
    if raw != 0 and (shown == 0 or abs(shown - raw) > ROUND_LOSS * abs(raw)):
        raise ValueError(f"fact {name}: the format {fmt!r} prints the stored {raw!r} ({file} {path}) as {text!r}; give it more digits")
    return text

CASES = {"typ": "typ", "w": "ambient", "wt": "local_worst"}      # fact suffix -> key in the stored files
