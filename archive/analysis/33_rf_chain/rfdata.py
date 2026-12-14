"""The results of the models of this folder, read once, and the facts of the report and deck (ana-03 step 7).

Nothing here computes a result: `J(name)` reads a committed JSON written by a model (tx.json, overload.json, rx_path.json,
splitter.json, coupler.json, level_plan.json), `T(name)` a committed CSV, and `V(...)` turns one stored number into the text a slide or the
report prints (rounded to what its uncertainty allows) and records where it came from. The record is `build/facts_sources.csv`: for
every fact, the value printed, the data file and key it was read from, the model that writes that file and the line of the model
where the key is set, and what the model reads (tools/where.py gives the same trace from the other end, a number on a slide).

    F    fact name -> printed text   (the {{fact:NAME}} of writeup.md, and the numbers of deck.yaml)
    SRC  one row per fact: fact, value, file, key, model, model line
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent

F: dict[str, str] = {}
SRC: list[dict] = []
_cache: dict = {}
MODEL = {"tx.json": "tx.py", "overload.json": "overload.py", "rx_path.json": "rx_path.py", "splitter.json": "splitter.py",
         "coupler.json": "coupler.py", "level_plan.json": "level_plan.py", "passives.json": "passives.py", "stages.csv": "build_stages.py",
         "levels.csv": "level_plan.py", "passives.csv": "passives.py", "splitter_cases.csv": "splitter.py", "tx.csv": "tx.py",
         "rx_path.csv": "rx_path.py", "overload.csv": "overload.py", "sim/survey_cascade.json": "survey_cascade.py",
         "sim/coupler_lines.json": "coupler_lines.py", "data/coupler_sim.json": "coupler_sim.py"}


def J(name: str):
    if name not in _cache:
        _cache[name] = json.loads((HERE / name).read_text())
    return _cache[name]


def T(name: str) -> list[dict]:
    if name not in _cache:
        with (HERE / name).open(newline="") as fh:
            _cache[name] = list(csv.DictReader(fh))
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
    v = get(file, path)
    v = float(v) * scale * (-1 if neg else 1)
    text = fmt.format(v)
    F[name] = text
    SRC.append(dict(fact=name, value=text, file=file, key=".".join(str(p) for p in path) + (" (sign flipped)" if neg else "") +
                    (f" (x{scale:g})" if scale != 1.0 else ""), model=MODEL.get(file, ""),
                    line=_line_of(MODEL.get(file, ""), path[-1] if path else "")))
    return text


def D(name: str, text, how: str, *files: str) -> str:
    """A fact derived from stored numbers (a difference, a count): `how` says from what."""
    F[name] = str(text)
    SRC.append(dict(fact=name, value=str(text), file="; ".join(files), key=f"derived: {how}", model="; ".join(MODEL.get(f, "") for f in files), line=""))
    return str(text)


def S(name: str, text, source: str) -> str:
    """A fact that is a name or a word read from a file (a status, a refdes list)."""
    F[name] = str(text)
    SRC.append(dict(fact=name, value=str(text), file=source, key="text", model="", line=""))
    return str(text)


def write_sources(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["slide", "fact", "value", "file", "key", "model", "line", "inputs"], lineterminator="\n")
        w.writeheader()
        for r in SRC:
            w.writerow({"inputs": inputs_of(r["model"]), **r})


def inputs_of(model: str) -> str:
    """What a model file reads: the JSON and CSV files it names, the netlist when it reads it, the limits."""
    out = []
    for m in [x for x in model.split("; ") if x]:
        p = HERE / m
        if not p.exists():
            continue
        src = p.read_text()
        for name in sorted(set(re.findall(r'"([\w.]+\.(?:json|csv|coe))"', src))):
            for cand in (HERE / name, HERE / "data" / name):
                if cand.exists() and name != m:
                    out.append(cand.name)
                    break
        if "NET.read" in src or "N.read" in src or "netlist" in src[:4000]:
            out.append("kicad/fmcw3.kicad_sch")
        if "limits" in src or "targets" in src:
            out.append("analysis/targets/*.yaml")
    return "; ".join(dict.fromkeys(out))


def stages() -> dict:
    """stages.csv rows of the 2-RX board by stage id."""
    return {r["stage_id"]: r for r in T("stages.csv") if "2rx" in r["boards"].split(",")}


def levels(scenario: str) -> dict:
    """levels.csv rows of one scenario of the 2-RX board by stage id."""
    return {r["stage_id"]: r for r in T("levels.csv") if r["board"] == "2rx" and r["scenario"] == scenario}


def f0(x) -> str:
    return f"{float(x):.0f}"


def f1(x) -> str:
    return f"{float(x):.1f}"


def f2(x) -> str:
    return f"{float(x):.2f}"
