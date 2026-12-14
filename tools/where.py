#!/usr/bin/env python3
"""Trace a number, a fact or a slide of an analysis deck to the data key that holds it, the model line that writes it and the
command that reruns the model.

    ./run python3 tools/where.py analysis/34_if_adc 13.96         a number as printed; a unit is optional ("808 m", "0.27 uV")
    ./run python3 tools/where.py analysis/34_if_adc --slide 12    every fact of slide 12 (1 = the first slide of deck.yaml)
    ./run python3 tools/where.py analysis/34_if_adc --fact rg_top the one fact, by its name in review.yaml
    ./run python3 tools/where.py analysis/31_power --build        write the old-format build/sources.csv (31 and 32 only)

Exact first. The kit analyses (33, 34, 35) have `build/sources.csv`, written by `tools/deckkit.py` with the deck: one row per
fact printed on a slide, columns `slide,title,fact,value,file,key,model,line,inputs` (`SOURCES_COLS` in deckkit.py). A query is
looked up there and every hit is labelled `exact`: slide(s), fact, value as printed, data file and key, model file and line (when
known) and `./run --native python3 analysis/NN/MODEL --show` to rerun the model. A unit in the query ranks the hits whose key or
fact name carries that unit first (dB, mA, uV, ...); a hit without that mark says `unit not checked`.

Guess only as a fallback, labelled `guess`: when the analysis has no exact index (31 and 32 write the older format, columns
`slide,title,number,key,stored,scale,model_line,inputs`, itself a value match, so it is read as guesses), or when the exact
index has no hit (`--guess` lists them anyway). The guess matches a printed number against every number of `sim/*.json`, the
`*.json` beside the models and the CSV files that `freshness.yaml` lists as data: the stored value rounded to the digits printed,
at the printed unit or a prefix away (x1000, /1000, x100). It is a candidate, not a proof. Its model is the script named like the
data file, else the one script whose source names the file. Numbers with fewer than three significant digits and no decimal
point (`5 V`) are not guessed: they are names more often than results.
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


def csv_files(adir: Path) -> list[str]:
    """The CSV data files of the analysis folder: those freshness.yaml lists as data (else every CSV of the folder)."""
    fy = adir / "freshness.yaml"
    names = []
    if fy.exists():
        data = (yaml.safe_load(fy.read_text()) or {}).get("data") or []
        names = [d for d in data if str(d).endswith(".csv") and "/" not in str(d)]
    return names or sorted(q.name for q in adir.glob("*.csv"))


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
    for name in csv_files(adir):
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
        base = Path(file).name
        if (self.adir / f"{Path(base).stem}.py").exists():
            return f"{Path(base).stem}.py"
        # else the script that writes the file: the one with most lines that name it beside a writing word
        wr = re.compile(r"write|dump|\bOUT\b|OUT_|DictWriter|to_csv|\.open\(|open\([^)]*[\"']w")
        best, score = None, 0
        for q in sorted(self.adir.glob("*.py")):
            if q.name == "figures.py":
                continue
            n = sum(10 if re.match(rf"\s*OUT\w*\s*=.*{re.escape(base)}", ln) else 1
                    for ln in q.read_text().splitlines() if base in ln and wr.search(ln))
            if n > score:
                best, score = q.name, n
        return best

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


# ------------------------------------------------------------------------------------------------ the exact index
# unit -> a pattern the key or the fact name of a value in that unit tends to carry (a rank, never a filter)
UNIT_HINT = {"db": r"db", "dbm": r"dbm|_dbm", "dbc": r"dbc", "dbfs": r"dbfs", "ma": r"(^|[._])ma($|[._])|_ma|current", "a": r"(^|[._])a($|[._])|_a$",
             "mv": r"mv|_v($|[._])|volt", "uv": r"uv|noise", "nv": r"nv", "v": r"_v($|[._])|volt|^v", "mw": r"mw|_w($|[._])", "w": r"_w($|[._])|watt",
             "m": r"_m($|[._])|range|rg_", "km": r"km", "hz": r"hz", "khz": r"khz", "mhz": r"mhz", "ms": r"ms", "us": r"us", "ns": r"ns",
             "c": r"_c($|[._])|temp|ambient", "%": r"pct|percent|frac", "mohm": r"mohm|ohm", "ohm": r"ohm", "bits": r"bit|enob"}


def exact_rows(adir: Path) -> list[dict] | None:
    """The rows of build/sources.csv when it is in deckkit's format (a `fact` column); None when absent or in the older format."""
    p = adir / "build" / "sources.csv"
    if not p.exists():
        return None
    with p.open(newline="") as f:
        rd = csv.DictReader(f)
        if not rd.fieldnames or "fact" not in rd.fieldnames:
            return None
        return list(rd)


def group_hits(rows: list[dict]) -> list[dict]:
    """One hit per (fact, data file, key): the slides it is printed on are merged."""
    out: dict = {}
    for r in rows:
        k = (r["fact"], r["file"], r["key"], r["line"])
        h = out.setdefault(k, dict(r, slides=[]))
        if int(r["slide"]) not in h["slides"]:
            h["slides"].append(int(r["slide"]))
    return list(out.values())


def same_value(printed: str, stored: str) -> bool:
    a, b = printed.strip().replace(",", ""), stored.strip().replace(",", "")
    if a == b:
        return True
    try:
        return float(a) == float(b)
    except ValueError:
        return False


def exact_find(rows: list[dict], number: str, unit: str = "") -> list[dict]:
    """Hits for a printed number: the facts whose value as printed is that number, those that carry the unit ranked first."""
    hits = group_hits([r for r in rows if same_value(number, r["value"])])
    hint = UNIT_HINT.get(unit.strip().lower())
    for h in hits:
        h["unit_ok"] = bool(hint and re.search(hint, f"{h['fact']} {h['key']}".lower()))
    hits.sort(key=lambda h: (0 if (h["unit_ok"] or not hint) else 1, h["slides"][0], h["fact"]))
    return hits


def print_exact(adir: Path, h: dict, unit_note: bool = False) -> None:
    rel = adir.relative_to(ROOT) if adir.is_relative_to(ROOT) else adir
    slides = ", ".join(str(s) for s in h["slides"])
    note = "  (unit not checked)" if unit_note and not h.get("unit_ok") else ""
    print(f"exact  slide {slides}  fact {h['fact']}  value {h['value']}{note}")
    print(f"       data   {h['file']} : {h['key']}")
    model = h["line"] or h["model"]
    print(f"       model  {model or 'none: a declared or derived value, see the key'}")
    if h["model"]:
        print(f"       rerun  ./run --native python3 {rel}/{h['model']} --show")


def print_guess_slide(idx: Index, n: int, s: dict) -> None:
    rows = trace_slide(idx, s)
    print(f"guess  slide {n}: {s.get('title', '')}: {len(rows)} candidate sources (value matches, not an index)")
    for r in rows:
        print(f"  guess {r['number']:>12}  {r['key']} = {r['stored']:g} (x{r['scale']:g})  <- {r['model_line']}  reads {r['inputs']}")


def print_guess_number(idx: Index, number: str, unit: str) -> int:
    hits = idx.find(number, unit)
    for s, file, path, v in hits[:8]:
        print(f"guess  {file}:{path} = {v:g} (x{s:g})\n       model  {idx.model_line(file, path)}\n       inputs {idx.inputs(file)}")
    if len(hits) > 8:
        print(f"({len(hits) - 8} more guesses)")
    return len(hits)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("analysis_dir")
    ap.add_argument("number", nargs="?", help='a printed number, with its unit if it has one: 12.76, "69 mA"')
    ap.add_argument("--slide", type=int, help="the facts of slide N of deck.yaml (1 is the first slide of the file)")
    ap.add_argument("--fact", help="one fact, by its name in review.yaml")
    ap.add_argument("--guess", action="store_true", help="also list the value-match guesses after the exact hits")
    ap.add_argument("--build", action="store_true", help="write the old-format build/sources.csv (31 and 32; the kit analyses get theirs from deckkit.py)")
    a = ap.parse_args(argv)
    adir = Path(a.analysis_dir).resolve()
    if a.build:
        if (adir / "review.yaml").exists():
            print("where: build/sources.csv of a kit analysis is written by tools/deckkit.py with the deck (tools/build_report.py)", file=sys.stderr)
            return 2
        p = build_sources(adir)
        print(f"wrote {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
        return 0
    rows = exact_rows(adir)
    if a.fact:
        if rows is None:
            print("where: no exact index (build/sources.csv in deckkit's format); build the analysis first", file=sys.stderr)
            return 2
        hits = group_hits([r for r in rows if r["fact"] == a.fact])
        for h in hits:
            print_exact(adir, h)
        if not hits:
            print(f"where: no fact named {a.fact!r} in build/sources.csv")
        return 0 if hits else 1
    if a.slide:
        slides = deck_slides(adir)
        if not 1 <= a.slide <= len(slides):
            print(f"where: deck.yaml has {len(slides)} slides", file=sys.stderr)
            return 2
        if rows is not None:
            hits = group_hits([r for r in rows if int(r["slide"]) == a.slide])
            print(f"slide {a.slide}: {slides[a.slide - 1].get('title', '')}: {len(hits)} exact facts")
            for h in hits:
                print_exact(adir, h)
            if a.guess:
                print_guess_slide(Index(adir), a.slide, slides[a.slide - 1])
        else:
            print_guess_slide(Index(adir), a.slide, slides[a.slide - 1])
        return 0
    if not a.number:
        ap.error("give a number, --slide N, --fact NAME or --build")
    m = re.match(r"\s*(\S+)\s*(.*?)\s*$", a.number)
    number, unit = m.group(1), m.group(2)
    n_exact = 0
    if rows is not None:
        hits = exact_find(rows, number, unit)
        n_exact = len(hits)
        for h in hits[:12]:
            print_exact(adir, h, unit_note=bool(unit))
        if len(hits) > 12:
            print(f"({len(hits) - 12} more exact hits)")
    if rows is None or a.guess or n_exact == 0:
        n = print_guess_number(Index(adir), number, unit)
        if n == 0 and n_exact == 0:
            print(f"where: no fact and no stored number rounds to {a.number!r} (a number with fewer than three digits and no decimal point is not guessed)")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
