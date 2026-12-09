#!/usr/bin/env python3
"""Trace a number, or a slide, of an analysis deck to the data key that holds it, the model line that writes it and the
inputs that model reads (ana-12 step 7; the index is `build/sources.csv`, written by the analysis's figures.py).

    ./run python3 tools/where.py analysis/31_power 12.76          one number, as printed (the unit text is optional)
    ./run python3 tools/where.py analysis/31_power "69 mA"        the unit scales the match: mA and A, mV and V, % and fraction
    ./run python3 tools/where.py analysis/31_power --slide 12     every number of slide 12 of deck.yaml (1 = the first slide of the file)
    ./run python3 tools/where.py analysis/31_power --build        write build/sources.csv: every number of every slide

The data are the numbers of `sim/*.json` and of the CSV files of the analysis folder (keys: `file:path.to.value`, or
`file:row.column` for a CSV). A printed number matches a stored one when it is the stored value rounded to the digits printed,
at the printed unit or at a unit prefix away (x1000, /1000, x100). The match is a candidate, not a proof: the same rounded
number can be stored under several keys, so every candidate is listed with its model line and inputs. The model is the script
of the analysis folder that has the same name as the data file (`sim/loads.json` is `loads.py`; the CSV files of the audit are
`temperature_audit.py`). The model line is where the key's last name is assigned in that script. The inputs are the data
files, the netlist and the limits the model reads.

Numbers with fewer than three significant digits and no decimal point (`5 V`, `70 C`) are not looked up: they are names and
requirements more often than results.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
NUM = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?(?:[eE][-+]?\d+)?")
SCALES = (1.0, 1e3, 1e-3, 100.0)
DECIMALS = (0, 1, 2, 3, 4)
CSV_FILES = ("temperature_audit.csv", "local_temperature.csv", "rail_voltage.csv",
             "stages.csv", "levels.csv", "passives.csv", "splitter_cases.csv", "rx_path.csv", "overload.csv", "tx.csv")   # 33_rf_chain (ana-03)
MODEL_OF = {"local_temperature.csv": "temperature_audit", "temperature_audit.csv": "temperature_audit", "rail_voltage.csv": "rail_voltage",
            "thermal_geom.json": "thermal", "part_positions.json": "temperature_audit",      # the `--geom` outputs of two models
            "stages.csv": "build_stages", "levels.csv": "level_plan", "splitter_cases.csv": "splitter"}      # 33_rf_chain: one model, two files


def leaves(adir: Path):
    """(file label, key path, value) of every number of the analysis's committed data."""
    # the results of the models: sim/*.json (31_power), or *.json beside the models (33_rf_chain: tx.json, coupler.json, ...)
    for label, p in [(f"sim/{q.name}", q) for q in sorted((adir / "sim").glob("*.json"))] + \
                    [(q.name, q) for q in sorted(adir.glob("*.json")) if q.name != "freshness.sha256.json"]:
        def walk(x, path, label=label):
            if isinstance(x, bool):
                return
            if isinstance(x, (int, float)):
                if math.isfinite(x):
                    yield label, path, float(x)
            elif isinstance(x, dict):
                for k, v in x.items():
                    yield from walk(v, f"{path}.{k}" if path else str(k))
            elif isinstance(x, list):
                for i, v in enumerate(x):
                    yield from walk(v, f"{path}[{i}]")
        yield from walk(json.loads(p.read_text()), "")
    for name in CSV_FILES:
        p = adir / name
        if p.exists():
            with p.open(newline="") as f:
                for i, row in enumerate(csv.DictReader(f), start=1):
                    ident = next(iter(row.values()), "")
                    for col, v in row.items():
                        try:
                            x = float(v)
                        except (TypeError, ValueError):
                            continue
                        if math.isfinite(x):
                            yield name, f"{ident or i}.{col}", x


class Index:
    def __init__(self, adir: Path):
        self.adir = adir
        self.table: dict = {}
        for file, path, v in leaves(adir):
            for s in SCALES:
                for nd in DECIMALS:
                    self.table.setdefault((nd, round(v * s, nd)), []).append((s, file, path, v))

    def find(self, number: str, unit: str = "") -> list:
        """Candidates [(scale, file, path, value)] for a printed number, best first."""
        text = number.replace(",", "")
        nd = len(text.split(".")[1].split("e")[0]) if "." in text else 0
        digits = len(re.sub(r"^[-+0.]+", "", text.split("e")[0].replace(".", "")))
        if nd > max(DECIMALS) or (nd == 0 and digits < 3):
            return []
        x = float(text)
        want = {"mA": (1e3,), "mV": (1e3,), "mW": (1e3,), "mohm": (1e3,), "ns": (1e9,), "uF": (1e6,), "%": (100.0,)}.get(unit.strip(), ())
        hits = self.table.get((nd, round(x, nd)), [])
        seen, out = set(), []
        for s, file, path, v in hits:
            if (file, path) in seen:
                continue
            seen.add((file, path))
            out.append((s, file, path, v))
        out.sort(key=lambda h: (0 if h[0] == 1.0 else (1 if h[0] in want else 2), path_depth(h[2]), h[1], h[2]))
        return out

    def model(self, file: str) -> str | None:
        name = MODEL_OF.get(Path(file).name) or Path(file).stem
        return f"{name}.py" if (self.adir / f"{name}.py").exists() else None

    def model_line(self, file: str, path: str) -> str:
        m = self.model(file)
        if not m:
            return "no model script (the file is measured, read or exported, not computed here)"
        key = re.split(r"[.\[]", path.rstrip("]"))[-1].rstrip("]") or path
        key = re.sub(r"[^\w]", "", key)
        if not key or key.isdigit():
            key = re.split(r"[.\[]", path)[0] if "." in path or "[" in path else path
            key = re.sub(r"[^\w]", "", key)
        pat = re.compile(rf"""(["']{re.escape(key)}["']\s*:|\b{re.escape(key)}\s*=(?!=)|\[["']{re.escape(key)}["']\])""")
        lines = (self.adir / m).read_text().splitlines()
        hit = [i + 1 for i, ln in enumerate(lines) if pat.search(ln)]
        return f"{m}:{hit[0]}" + (f" (+{len(hit) - 1} more)" if len(hit) > 1 else "") if hit else f"{m} (key {key!r} not found by name)"

    def inputs(self, file: str) -> str:
        m = self.model(file)
        if not m:
            return ""
        src = (self.adir / m).read_text()
        out = []
        for name in sorted(set(re.findall(r'"([\w.]+\.(?:json|csv|rpt))"', src))):
            if name == Path(file).name:
                continue
            for cand in (self.adir / "sim" / name, self.adir / name):
                if cand.exists():
                    out.append(str(cand.relative_to(self.adir)))
                    break
        if re.search(r"^import netlist|^import netlist as|import netlist\b", src, re.M) or "netlist" in src[:3000]:
            out.append("kicad/fmcw3.kicad_sch")
        if re.search(r"\blimits\b", src):
            out.append("analysis/targets/limits.yaml")
        return "; ".join(dict.fromkeys(out))


def path_depth(path: str) -> int:
    return path.count(".") + path.count("[")


# ------------------------------------------------------------------------------------------------ the deck
def slide_texts(adir: Path, slide: dict) -> list[str]:
    """Every string of a slide, and the cells of its table file."""
    out = []

    def walk(x):
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, dict):
            for k, v in x.items():
                if k not in ("figure", "layout", "tag"):
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(slide)
    t = slide.get("table")
    if t and (adir / "build" / t).is_file():
        with (adir / "build" / t).open(newline="") as f:
            for row in csv.reader(f):
                out += row
    return out


def numbers_in(text: str) -> list[tuple[str, str]]:
    """[(number, unit)] printed in a text."""
    out = []
    for m in NUM.finditer(text):
        unit = re.match(r"\s*(mA|mV|mW|mohm|ns|uF|%)", text[m.end():])
        out.append((m.group(0), unit.group(1) if unit else ""))
    return out


def deck_slides(adir: Path) -> list[dict]:
    data = yaml.safe_load((adir / "deck.yaml").read_text())
    return data["slides"]


def trace_slide(idx: Index, slide: dict) -> list[dict]:
    rows, seen = [], set()
    for text in slide_texts(idx.adir, slide):
        for number, unit in numbers_in(text):
            if (number, unit) in seen:
                continue
            seen.add((number, unit))
            for s, file, path, v in idx.find(number, unit)[:5]:
                rows.append(dict(number=number + (f" {unit}" if unit else ""), key=f"{file}:{path}", stored=v, scale=s,
                                 model_line=idx.model_line(file, path), inputs=idx.inputs(file)))
    return rows


SOURCES_COLS = ["slide", "title", "number", "key", "stored", "scale", "model_line", "inputs"]


def build_sources(adir: Path, out: Path | None = None) -> Path:
    """Write build/sources.csv: for every number printed on a slide of deck.yaml, the data keys that hold it (up to five)."""
    adir = Path(adir)
    idx = Index(adir)
    out = out or adir / "build" / "sources.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SOURCES_COLS, lineterminator="\n")
        w.writeheader()
        for i, s in enumerate(deck_slides(adir), start=1):
            for r in trace_slide(idx, s):
                w.writerow(dict(slide=i, title=str(s.get("title", ""))[:60], **r))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("analysis_dir")
    ap.add_argument("number", nargs="?", help='a printed number, with its unit if it has one: 12.76, "69 mA"')
    ap.add_argument("--slide", type=int, help="the numbers of slide N of deck.yaml (1 is the first slide of the file)")
    ap.add_argument("--build", action="store_true", help="write build/sources.csv")
    a = ap.parse_args(argv)
    adir = Path(a.analysis_dir).resolve()
    if a.build:
        p = build_sources(adir)
        print(f"wrote {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
        return 0
    idx = Index(adir)
    if a.slide:
        slides = deck_slides(adir)
        if not 1 <= a.slide <= len(slides):
            print(f"where: deck.yaml has {len(slides)} slides", file=sys.stderr)
            return 2
        s = slides[a.slide - 1]
        rows = trace_slide(idx, s)
        print(f"slide {a.slide}: {s.get('title', '')}: {len(rows)} candidate sources")
        for r in rows:
            print(f"  {r['number']:>12}  {r['key']} = {r['stored']:g} (x{r['scale']:g})  <- {r['model_line']}  reads {r['inputs']}")
        return 0
    if not a.number:
        ap.error("give a number, --slide N or --build")
    m = re.match(r"\s*(\S+)\s*(\S*)", a.number)
    hits = idx.find(m.group(1), m.group(2))
    if not hits:
        print(f"where: no stored number rounds to {a.number!r} (a number with fewer than three digits and no decimal point is not looked up)")
        return 1
    for s, file, path, v in hits[:8]:
        print(f"{file}:{path} = {v:g} (x{s:g})\n    model  {idx.model_line(file, path)}\n    inputs {idx.inputs(file)}")
    if len(hits) > 8:
        print(f"({len(hits) - 8} more candidates)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
