"""The stored results of the models of this folder and the facts of the report and deck (ana-04 step 8).

Nothing here computes a result: `J(name)` reads a committed JSON of `sim/` written by a model (if_chain.json, noise.json, range.json,
headroom.json, decimator.json, options.json), `V(...)` turns one stored number into the text a slide or the report prints and records
where it came from, `D(...)` records a fact derived from stored numbers, `S(...)` a word. The record is `build/facts_sources.csv`:
fact, value, data file and key, the model that writes the file and the line where the key is set.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE / "sim"

F: dict[str, str] = {}
SRC: list[dict] = []
_cache: dict = {}
MODEL = {"if_chain.json": "if_chain.py", "if_sim.json": "adc_input_sim.py", "noise.json": "noise.py", "range.json": "range_model.py",
         "headroom.json": "headroom.py", "decimator.json": "decimator.py", "options.json": "options.py"}


def J(name: str):
    if name not in _cache:
        _cache[name] = json.loads((SIM / name).read_text())
    return _cache[name]


def _line_of(model: str, key: str) -> str:
    """The first line of the model file where `key` is assigned or named as a dictionary key (a pointer, not a proof)."""
    p = HERE / model
    if not p.exists():
        return ""
    k = re.sub(r"[^\w]", "", str(key))
    if not k or k.isdigit():
        return ""
    pat = re.compile(rf"""(["']{re.escape(k)}["']\s*[:=,)\]]|\b{re.escape(k)}\s*=(?!=)|\[["']{re.escape(k)}["']\]|\b{re.escape(k)}=)""")
    for i, ln in enumerate(p.read_text().splitlines(), 1):
        if pat.search(ln):
            return f"{model}:{i}"
    return model


def get(file: str, path: tuple):
    x = J(file)
    for p in path:
        x = x[p]
    return x


def V(name: str, file: str, path: tuple, fmt: str = "{:.1f}", scale: float = 1.0, neg: bool = False) -> str:
    """The stored number at `path` of `file`, printed with `fmt` (x scale, sign flipped when neg), recorded as fact `name`."""
    v = float(get(file, path)) * scale * (-1 if neg else 1)
    text = fmt.format(v)
    F[name] = text
    SRC.append(dict(fact=name, value=text, file=file, key=".".join(str(p) for p in path) + (" (sign flipped)" if neg else "") +
                    (f" (x{scale:g})" if scale != 1.0 else ""), model=MODEL.get(file, ""),
                    line=_line_of(MODEL.get(file, ""), path[-1] if path else "")))
    return text


def D(name: str, text, how: str, *files: str) -> str:
    """A fact derived from stored numbers (a difference, a rounding): `how` says from what."""
    F[name] = str(text)
    SRC.append(dict(fact=name, value=str(text), file="; ".join(files), key=f"derived: {how}", model="; ".join(MODEL.get(f, "") for f in files), line=""))
    return str(text)


def S(name: str, text, source: str) -> str:
    F[name] = str(text)
    SRC.append(dict(fact=name, value=str(text), file=source, key="text", model="", line=""))
    return str(text)


def write_sources(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["fact", "value", "file", "key", "model", "line", "inputs"], lineterminator="\n")
        w.writeheader()
        for r in SRC:
            w.writerow({"inputs": "kicad/fmcw3.kicad_sch; analysis/targets/*.yaml; " + r["file"] if r["model"] else "", **r})
