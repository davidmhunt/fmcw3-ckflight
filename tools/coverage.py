#!/usr/bin/env python3
"""The survey of an analysis (`analysis/NN_name/coverage.yaml`) checked against the netlist (analysis audit 2026-12-12).

Every analysis first surveys its whole subject: one row for every part, rail and net the subject holds, the subject read
from the netlist by selectors (never typed as a list of parts). This tool reads the file, exports the netlist of `kicad/`
the way the analyses do (`analysis/_shared/netlist.py`), and reports:

  * items of the subject in no row and not excluded (`--missing` lists them by sheet, to help write the file);
  * items in two rows, or in a row and an exclusion (a row's `also:` items, evaluated there in a second aspect such as
    a junction temperature, are shown with it and do not count for this rule);
  * rows (or exclusions) that name something the netlist, or the subject, no longer has;
  * the numbers of each row resolved from `fact:` (build/facts.json) or `data: file#key` references, the margin and the
    status computed (the status words of tools/deckkit.py), and the row FLAGGED when its worst-case margin is under 3 dB
    (a dB unit) or under 10 % of its limit (any other unit), when it is out of range, not evaluated or has no runnable
    model, or when its uncertainty exceeds its margin. A row whose limit has `role: reference` takes no margin rule:
    it is flagged only when its worst case is on the wrong side of the reference (or it is not evaluated, out of
    range or has no runnable model). A flagged row names its `deep_dive` or a `finding`;
  * evaluations of review.yaml with no row behind them (a warning; an error with `survey: strict`).

    ./run --native python3 tools/coverage.py analysis/34_if_adc              counts by method and status, problems
    ./run --native python3 tools/coverage.py analysis/34_if_adc --check      exit 1 on an error; writes nothing
    ./run --native python3 tools/coverage.py analysis/34_if_adc --show [--flagged] [--method M] [--status S]
    ./run --native python3 tools/coverage.py analysis/34_if_adc --missing    the subject's items with no row, by sheet
    ./run --native python3 tools/coverage.py analysis/34_if_adc --build      write build/coverage*.csv (the writeup tables)

`survey: draft` marks a file being written: missing items, flagged rows without a deep dive and not-evaluated rows
without a finding are warnings, and tools/deckkit.py leaves the Survey section out of the deck. The schema is SCHEMA below.
"""
from __future__ import annotations

import argparse
import csv
import functools
import importlib.util
import json
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

METHODS = ("simulated", "behavioural", "calculated", "datasheet", "not evaluated")
KINDS = ("part", "rail", "net", "interface")
MODES = ("draft", "normal", "strict")
ROLES = ("limit", "reference")
LIMIT_TYPES = ("min", "max", "band")
TIGHT_DB, TIGHT_PCT = 3.0, 10.0
PART_KEYS = {"sheet", "ref", "class", "value", "mpn", "footprint", "on_net"}
NET_KEYS = {"net", "sheet", "of_part", "auto"}
ROW_KEYS = {"id", "what", "kind", "parts", "nets", "result", "limit", "margin", "uncertainty", "unit", "method", "reason",
            "finding", "evaluation", "deep_dive", "status", "out_of_range", "runnable", "note", "digits", "also",
            "answers"}
ALSO_KEYS = {"parts", "nets"}
# the status words of tools/deckkit.py (kept equal by tests/test_coverage.py)
MEETS, MARGINAL, GAP, NOTYET, DECIDE, INFO = "Meets", "Marginal", "Gap", "Not checked yet", "Decision needed", "Information"
ABOVE_REF, BELOW_REF, AT_REF = "Above reference floor", "Below reference floor", "At reference floor"
# against a minimum-type reference the wrong side is below it: the words name the side, the severity is the same
MIN_BELOW_REF, MIN_ABOVE_REF, MIN_AT_REF = "Below reference minimum", "Above reference minimum", "At reference minimum"
UNRESOLVED = "Unresolved"      # a number could not be read (build/facts.json not built): not a status of the deck

SCHEMA = """coverage.yaml (one per analysis folder, beside review.yaml):
survey: draft | normal | strict    draft: being written (missing items are warnings, no deck section); strict: every
                                   evaluation of review.yaml needs a row behind it
kicad: kicad                       the project whose netlist is read (default kicad)
subject:                           WHAT the analysis covers, read from the netlist; never a typed list of parts
  title: "words for the deck"      e.g. "The IF filter, amplifier and converter of both receive channels"
  parts: [SELECTOR...]             a part is in the subject when any selector matches it
  nets:  [SELECTOR...]             a net likewise
excluded: [{parts: [..], nets: [..], reason: "why"}]    items of the subject left out, each group with its reason
method_changes: {PWR-07: "why"}    a planned evaluation answered by a weaker method than spec/evaluations.yaml plans, and why
                                   (checked by tools/evaluations.py)
rows:                              every item of the subject lands in exactly one row or one exclusion
  - id: u45_noise                  lower case, unique; review.yaml evaluations may list it under `rows: [ids]`
    answers: [PWR-01]              the evaluations of spec/evaluations.yaml this row answers (tools/evaluations.py)
    what: "plain words"            what the item is (deck prose: numbers as {fact}, as in review.yaml)
    kind: part | rail | net | interface
    parts: [U45 | SELECTOR...]     the members: a refdes, or a selector (matched inside the subject; like items grouped)
    nets:  [/3V3A | SELECTOR...]   a net name, or a selector
    method: simulated | behavioural | calculated | datasheet | not evaluated
    evaluation: KEY | path.py      the review.yaml evaluation key or the model script that produced the result
    result: {typ: REF, worst: REF, corner: "the corner of the worst case, in words" | {data: "sim/x.json#key.corner"}}
                                   (a `data:` corner is the words a model script wrote beside the number, read as text)
    limit: {REF | lo: REF, hi: REF, type: min|max|band, role: limit|reference, kind: "absolute maximum ..."}
    margin: REF                    optional: given, else computed from worst (or typ) and the limit
    uncertainty: REF               optional, in the row's unit
    unit: dB                       the unit of result, limit, margin and uncertainty (dB* units judge 3 dB, others 10 %)
    reason: "why not"              required for `not evaluated`, with `finding`
    finding: P5                    a finding id of spec/findings.yaml
    deep_dive: KEY | path.py       the evaluation that goes deeper (required for a flagged row without a finding)
    out_of_range: "why"            the result is outside its model's validity (flags the row)
    runnable: false                the model of the row cannot be run (vendor model encrypted or not fetched; flags it)
    status: Decision needed        only for a row without a limit; every other status is computed
    digits: 2                      decimals of a `data:` number (default: three significant figures)
    also: {parts: [..], nets: [..]}  items this row evaluates in a second aspect (e.g. the junction temperature of a
                                   regulator whose own row is its electrical function): names or selectors, resolved
                                   against the subject (an unknown or excluded one is an error), shown with the row
                                   ("Items": "U20 (also ...)"), not counted for the one-row-per-item rule
    note: "anything else"          free text for the file's reader (not printed in the deck)
REF:  {fact: NAME} (build/facts.json) | {data: "sim/x.json#key.sub.0"} (file under the folder, or a repo path) |
      {value: 3.6, sheet: MANIFEST_ID, page: N} (a typed number: results only on `datasheet` rows; a limit or an
      uncertainty on any row; the sheet an id of datasheets/manifest.yaml)
SELECTOR (keys ANDed, values are regular expressions matched in full):
  part: sheet ("/fpga/adc/"), ref, class (refdes letters: "C|R"), value, mpn, footprint, on_net (a pin on a matching net)
  net:  net (the name), sheet (the sheet path the name carries, or the sheet of the part an auto name is named after),
        of_part (a part on the net), auto (true: only auto names "Net-(..)"; false: only named nets)"""


class CoverageError(Exception):
    pass


class Unresolved(Exception):
    """A `fact:` reference while build/facts.json is not built."""


# ------------------------------------------------------------------------------------------------------ the netlist
def _netlist_module():
    spec = importlib.util.spec_from_file_location("netlist_shared", ROOT / "analysis" / "_shared" / "netlist.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@functools.lru_cache(maxsize=None)
def read_netlist(kicad: str = "kicad"):
    """The netlist export of `kicad/fmcw3.kicad_sch` (or another project folder), through analysis/_shared/netlist.py."""
    return _netlist_module().read(ROOT / kicad / "fmcw3.kicad_sch")


def parse_netlist(text: str):
    """A Netlist from the text of a kicadsexpr netlist (the fixture of the tests)."""
    mod = _netlist_module()
    return mod.Netlist(*mod.parse(text))


def part_class(ref: str) -> str:
    m = re.match(r"[A-Za-z_#]+", ref)
    return m.group(0) if m else ""


AUTO = re.compile(r"^(?:Net|unconnected)-\(([^-)]+)-")


def net_sheet(name: str, nl) -> str:
    """The sheet a net belongs to: the path its name carries (`/fpga/adc/REFHA` -> `/fpga/adc/`), the sheet of the part an
    auto name is named after (`Net-(U8-AINA+)` -> U8's sheet), else the root `/`."""
    m = AUTO.match(name)
    if m:
        return nl.comps.get(m.group(1), {}).get("sheet", "/") or "/"
    if name.startswith("/"):
        return name[:name.rfind("/") + 1]
    return "/"


def _full(pat, s) -> bool:
    try:
        return re.fullmatch(str(pat), str(s or "")) is not None
    except re.error as e:
        raise CoverageError(f"bad regular expression {pat!r}: {e}")


def match_part(sel: dict, ref: str, nl) -> bool:
    c = nl.comps[ref]
    for k, v in sel.items():
        if k == "sheet" and not _full(v, c.get("sheet", "")):
            return False
        if k == "ref" and not _full(v, ref):
            return False
        if k == "class" and not _full(v, part_class(ref)):
            return False
        if k == "value" and not _full(v, c.get("value", "")):
            return False
        if k == "mpn" and not _full(v, c.get("mpn", "")):
            return False
        if k == "footprint" and not _full(v, c.get("fp", "")):
            return False
        if k == "on_net" and not any(_full(v, n) for n in nl.byref.get(ref, {}).values()):
            return False
    return True


def match_net(sel: dict, name: str, nl) -> bool:
    for k, v in sel.items():
        if k == "net" and not _full(v, name):
            return False
        if k == "sheet" and not _full(v, net_sheet(name, nl)):
            return False
        if k == "of_part" and not any(_full(v, r) for r, _ in nl.nets.get(name, [])):
            return False
        if k == "auto" and bool(AUTO.match(name)) != bool(v):
            return False
    return True


def _check_selector(sel, kind: str, where: str) -> None:
    keys = PART_KEYS if kind == "part" else NET_KEYS
    if not isinstance(sel, dict) or not sel:
        raise CoverageError(f"{where}: a {kind} selector is a mapping of {sorted(keys)}")
    bad = set(sel) - keys
    if bad:
        raise CoverageError(f"{where}: unknown {kind} selector key(s) {sorted(bad)}; known: {sorted(keys)}")


def select(entries, kind: str, nl, where: str, allow_names: bool, problems: list | None = None) -> set:
    """Items (('part', ref) or ('net', name)) matched by a list of selectors or names. A name the netlist does not have,
    or a selector that matches nothing in the netlist, is added to `problems`."""
    out = set()
    pool = nl.comps if kind == "part" else nl.nets
    for i, e in enumerate(entries or []):
        w = f"{where}[{i}]"
        if isinstance(e, str):
            if not allow_names:
                raise CoverageError(f"{w}: {e!r} is a typed {kind}; the subject is selected from the netlist "
                                    f"(sheet, name pattern, class), never typed as a list")
            if e not in pool:
                if problems is not None:
                    problems.append(f"{w}: {e} is not in the netlist")
                continue
            out.add((kind, e))
            continue
        _check_selector(e, kind, w)
        hit = {(kind, x) for x in pool if (match_part(e, x, nl) if kind == "part" else match_net(e, x, nl))}
        if not hit and problems is not None:
            problems.append(f"{w}: selector {e} matches nothing in the netlist")
        out |= hit
    return out


# ------------------------------------------------------------------------------------------------------ numbers
def fmt(v: float, digits: int | None = None, sig: int = 3) -> str:
    """A number as printed: `digits` decimals, else three significant figures (never in exponent form)."""
    if digits is not None:
        return f"{v:.{int(digits)}f}"
    if v == 0 or not math.isfinite(v):
        return f"{v:g}"
    d = max(0, sig - 1 - int(math.floor(math.log10(abs(v)))))
    return f"{v:.{d}f}"


def _num(text) -> float:
    m = re.match(r"\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)", str(text).replace("−", "-"))
    if not m:
        raise CoverageError(f"{text!r} is not a number")
    return float(m.group(1))


def walk(obj, key: str, where: str):
    """obj[key] for a dotted key; a key holding dots itself is matched greedily (`filters.as built (x.y).rej`)."""
    parts = key.split(".") if key else []
    cur, i = obj, 0
    while i < len(parts):
        if isinstance(cur, list):
            try:
                cur, i = cur[int(parts[i])], i + 1
                continue
            except (ValueError, IndexError):
                raise CoverageError(f"{where}: {parts[i]!r} is not an index of the list at {'.'.join(parts[:i]) or 'top'}")
        if not isinstance(cur, dict):
            raise CoverageError(f"{where}: {'.'.join(parts[:i])} is not a mapping")
        for j in range(len(parts), i, -1):
            k = ".".join(parts[i:j])
            if k in cur:
                cur, i = cur[k], j
                break
        else:
            raise CoverageError(f"{where}: no key {parts[i]!r} under {'.'.join(parts[:i]) or 'the top'}")
    return cur


@dataclass
class Num:
    value: float
    text: str
    fact: str = ""          # the fact name, when it came from build/facts.json
    source: str = ""        # file#key, fact name, or sheet and page


class Resolver:
    """Numbers of the references of an analysis folder. `facts` is {name: printed text} (build/facts.json when None)."""

    def __init__(self, adir: Path, facts: dict | None = None, manifest_ids: set | None = None):
        self.adir = Path(adir)
        if facts is None:
            p = self.adir / "build" / "facts.json"
            facts = {k: str(v) for k, v in json.loads(p.read_text()).items()} if p.is_file() else None
        self.facts = facts
        self.manifest_ids = manifest_ids
        self._files: dict[Path, object] = {}

    def _load(self, rel: str, where: str):
        p = (ROOT / rel) if rel.startswith(("analysis/", "tools/", "docs/", "parts/")) else (self.adir / rel)
        if p not in self._files:
            if not p.is_file():
                raise CoverageError(f"{where}: data file {rel} does not exist")
            self._files[p] = json.loads(p.read_text()) if p.suffix == ".json" else yaml.safe_load(p.read_text())
        return self._files[p]

    def ids(self) -> set:
        if self.manifest_ids is None:
            m = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())
            self.manifest_ids = {e["id"] for e in m.get("entries", [])}
        return self.manifest_ids

    def text(self, ref, where: str) -> str:
        """The words of a {data: file#key} reference (a row's `corner` written by its model script)."""
        if not isinstance(ref, dict) or "data" not in ref or "#" not in str(ref["data"]):
            raise CoverageError(f"{where}: words are a string or {{data: file#key}}, not {ref!r}")
        rel, key = str(ref["data"]).split("#", 1)
        v = walk(self._load(rel, where), key, f"{where} ({ref['data']})")
        if not isinstance(v, str) or not v.strip():
            raise CoverageError(f"{where}: {ref['data']} is {v!r}, not words")
        return v

    def num(self, ref, where: str, typed_ok: bool, digits=None) -> Num:
        if not isinstance(ref, dict):
            raise CoverageError(f"{where}: a number is {{fact: NAME}}, {{data: file#key}} or {{value, sheet, page}}, not {ref!r}")
        if "fact" in ref:
            name = str(ref["fact"])
            if self.facts is None:
                raise Unresolved(f"{where}: fact {name} (build/facts.json is not built: run the analysis's figures step)")
            if name not in self.facts:
                raise CoverageError(f"{where}: {name!r} is not a fact of build/facts.json")
            return Num(_num(self.facts[name]), self.facts[name], fact=name, source=f"fact {name}")
        if "data" in ref:
            spec = str(ref["data"])
            if "#" not in spec:
                raise CoverageError(f"{where}: data reference {spec!r} is file#key")
            rel, key = spec.split("#", 1)
            v = walk(self._load(rel, where), key, f"{where} ({spec})")
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise CoverageError(f"{where}: {spec} is {v!r}, not a number")
            return Num(float(v), fmt(float(v), digits), source=spec)
        if "value" in ref:
            if not typed_ok:
                raise CoverageError(f"{where}: a typed number is allowed only on a `datasheet` row (a result) or for a limit "
                                    f"or an uncertainty; use {{fact: NAME}} or {{data: file#key}}")
            if not ref.get("sheet") or not isinstance(ref.get("page"), int):
                raise CoverageError(f"{where}: a typed number needs `sheet` (a datasheets/manifest.yaml id) and `page`")
            if ref["sheet"] not in self.ids():
                raise CoverageError(f"{where}: sheet {ref['sheet']!r} is not an id of datasheets/manifest.yaml")
            v = float(ref["value"])
            return Num(v, fmt(v, digits) if digits is not None else f"{ref['value']}", source=f"{ref['sheet']} p{ref['page']}")
        raise CoverageError(f"{where}: a number is {{fact: NAME}}, {{data: file#key}} or {{value, sheet, page}}, not {ref!r}")


# ------------------------------------------------------------------------------------------------------ the survey
@dataclass
class Row:
    id: str
    spec: dict
    members: set = field(default_factory=set)
    also: set = field(default_factory=set)   # items evaluated in a second aspect (`also:`): shown, not counted
    typ: Num | None = None
    worst: Num | None = None
    limit: Num | None = None
    lo: Num | None = None
    hi: Num | None = None
    margin: float | None = None
    margin_rel: float | None = None      # percent of the limit (non-dB units)
    uncertainty: Num | None = None
    status: str = ""
    flags: list = field(default_factory=list)
    unresolved: str = ""

    @property
    def method(self) -> str:
        return self.spec.get("method", "")

    @property
    def flagged(self) -> bool:
        return bool(self.flags)

    def members_text(self, n: int = 3) -> str:
        names = sorted((x for _, x in self.members), key=_natural)
        text = ", ".join(names) if len(names) <= n + 1 else ", ".join(names[:n]) + f" and {len(names) - n} more"
        if self.also:
            extra = sorted((x for _, x in self.also), key=_natural)
            atext = ", ".join(extra) if len(extra) <= n + 1 else ", ".join(extra[:n]) + f" and {len(extra) - n} more"
            text = f"{text} (also {atext})" if text else f"also {atext}"
        return text


def _natural(s: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


@dataclass
class Survey:
    adir: Path
    spec: dict
    mode: str
    subject: set
    excluded: list            # [(reason, set of items)]
    rows: list
    missing: set
    errors: list
    warnings: list
    evaluations: dict         # review.yaml key -> name
    nl: object = None

    @property
    def flagged(self) -> list:
        return [r for r in self.rows if r.flagged]

    @property
    def covered(self) -> set:
        out = set()
        for r in self.rows:
            out |= r.members
        return out

    def counts_method(self) -> dict:
        c = Counter(r.method for r in self.rows)
        return {m: c[m] for m in METHODS if c[m]}

    def counts_status(self) -> dict:
        c = Counter(r.status for r in self.rows)
        order = [GAP, ABOVE_REF, MIN_BELOW_REF, MARGINAL, DECIDE, NOTYET, AT_REF, MIN_AT_REF, BELOW_REF, MIN_ABOVE_REF, MEETS,
                 INFO, UNRESOLVED]
        return {s: c[s] for s in order if c[s]}

    def excluded_items(self) -> set:
        out = set()
        for _, s in self.excluded:
            out |= s
        return out


def load_spec(adir: Path) -> dict:
    p = Path(adir) / "coverage.yaml"
    if not p.is_file():
        raise CoverageError(f"{p} does not exist")
    spec = yaml.safe_load(p.read_text()) or {}
    if not isinstance(spec, dict):
        raise CoverageError(f"{p}: not a mapping")
    return spec


def mode_of(adir: Path) -> str | None:
    """The `survey:` mode of a folder's coverage.yaml, or None when it has none (no netlist read)."""
    p = Path(adir) / "coverage.yaml"
    if not p.is_file():
        return None
    return str((yaml.safe_load(p.read_text()) or {}).get("survey", "normal"))


def _evaluations(adir: Path) -> tuple[dict, dict]:
    """({key: name}, {key: [row ids]}) of review.yaml's evaluations."""
    p = Path(adir) / "review.yaml"
    if not p.is_file():
        return {}, {}
    r = yaml.safe_load(p.read_text()) or {}
    evs = r.get("evaluations") or []
    return ({e["key"]: e.get("name", e["key"]) for e in evs if e.get("key")},
            {e["key"]: list(e.get("rows") or []) for e in evs if e.get("key")})


def _findings() -> set | None:
    p = ROOT / "spec" / "findings.yaml"
    if not p.is_file():
        return None
    return {str(f["id"]) for f in (yaml.safe_load(p.read_text()) or {}).get("findings", [])}


def ref_status(m: float, unc: float | None, ltype: str = "max") -> str:
    """The words of a comparison with a reference (as tools/deckkit.py ref_status): `m` the margin, negative on the wrong
    side. A max-type reference (a floor) is wrong above it; a min-type reference is wrong below it."""
    minimum = ltype == "min"
    if unc is not None and abs(m) <= unc:
        return MIN_AT_REF if minimum else AT_REF
    if minimum:
        return MIN_BELOW_REF if m < 0 else MIN_ABOVE_REF
    return ABOVE_REF if m < 0 else BELOW_REF


def _judge(m: float, tight: float, unc: float | None) -> str:
    if unc is not None and abs(m) < unc:
        return MARGINAL
    if m < 0:
        return GAP
    return MARGINAL if m < tight else MEETS


def is_db(unit: str) -> bool:
    return str(unit).startswith("dB")


def _ref_exists(adir: Path, ref: str, evals: dict) -> bool:
    if ref in evals:
        return True
    return (Path(adir) / ref).is_file() or (ROOT / ref).is_file()


def evaluate(adir, nl=None, facts: dict | None = None, spec: dict | None = None, manifest_ids: set | None = None,
             findings: set | None = None, evaluations: tuple | None = None) -> Survey:
    """The survey of a folder against a netlist (the project's export when `nl` is None). Problems are collected, not
    raised; a CoverageError is raised only for a file that cannot be read at all."""
    adir = Path(adir)
    spec = spec if spec is not None else load_spec(adir)
    errors, warnings = [], []
    mode = str(spec.get("survey", "normal"))
    if mode not in MODES:
        raise CoverageError(f"survey: {mode!r} is one of {MODES}")
    soft = warnings if mode == "draft" else errors
    if nl is None:
        nl = read_netlist(str(spec.get("kicad", "kicad")))
    res = Resolver(adir, facts, manifest_ids)
    evals, eval_rows = evaluations if evaluations is not None else _evaluations(adir)
    findings = findings if findings is not None else _findings()

    sub = spec.get("subject") or {}
    if not isinstance(sub, dict) or not (sub.get("parts") or sub.get("nets")):
        raise CoverageError("subject: needs `parts:` and/or `nets:` selectors")
    if not sub.get("title"):
        soft.append("subject.title: the words the deck uses for the subject are missing")
    subject = select(sub.get("parts"), "part", nl, "subject.parts", False, errors) | \
        select(sub.get("nets"), "net", nl, "subject.nets", False, errors)

    excluded, ex_items = [], set()
    for i, ex in enumerate(spec.get("excluded") or []):
        w = f"excluded[{i}]"
        if not isinstance(ex, dict) or not ex.get("reason"):
            errors.append(f"{w}: an exclusion names its reason")
            continue
        got = (select(ex.get("parts"), "part", nl, f"{w}.parts", True, errors) |
               select(ex.get("nets"), "net", nl, f"{w}.nets", True, errors)) & subject
        if not got:
            errors.append(f"{w} ({ex['reason']}): excludes nothing of the subject")
        got -= ex_items
        ex_items |= got
        excluded.append((str(ex["reason"]), got))

    rows, seen_ids, owner = [], set(), {}
    for i, rs in enumerate(spec.get("rows") or []):
        if not isinstance(rs, dict) or not rs.get("id"):
            errors.append(f"rows[{i}]: a row has an `id`")
            continue
        rid = str(rs["id"])
        w = f"rows.{rid}"
        if not re.fullmatch(r"[a-z][a-z0-9_]*", rid):
            errors.append(f"{w}: the id is lower case letters, digits and underscores")
        if rid in seen_ids:
            errors.append(f"{w}: the id is used twice")
        seen_ids.add(rid)
        row = Row(rid, rs)
        rows.append(row)
        bad = set(rs) - ROW_KEYS
        if bad:
            errors.append(f"{w}: unknown field(s) {sorted(bad)}")
        for k in ("what", "kind", "method"):
            if not rs.get(k):
                errors.append(f"{w}: `{k}` is missing")
        if rs.get("kind") and rs["kind"] not in KINDS:
            errors.append(f"{w}: kind {rs['kind']!r} is one of {KINDS}")
        if rs.get("method") and rs["method"] not in METHODS:
            errors.append(f"{w}: method {rs['method']!r} is one of {METHODS}")
        # members
        stale = []
        named = {("part", x) for x in rs.get("parts") or [] if isinstance(x, str)} | \
                {("net", x) for x in rs.get("nets") or [] if isinstance(x, str)}
        try:
            found = select(rs.get("parts"), "part", nl, f"{w}.parts", True, stale) | \
                select(rs.get("nets"), "net", nl, f"{w}.nets", True, stale)
        except CoverageError as e:
            errors.append(str(e))
            found = set()
        errors += stale
        for it in sorted(named & found):
            if it in ex_items:
                errors.append(f"{w}: {it[1]} is excluded and named in this row")
            elif it not in subject:
                errors.append(f"{w}: {it[1]} is not in the subject")
        row.members = (found & subject) - ex_items
        also = rs.get("also")
        if also is not None:
            if not isinstance(also, dict) or not also or set(also) - ALSO_KEYS:
                errors.append(f"{w}.also: a mapping of {sorted(ALSO_KEYS)} (names or selectors)")
            else:
                astale = []
                try:
                    agot = select(also.get("parts"), "part", nl, f"{w}.also.parts", True, astale) | \
                        select(also.get("nets"), "net", nl, f"{w}.also.nets", True, astale)
                except CoverageError as e:
                    errors.append(str(e))
                    agot = set()
                errors += astale
                for it in sorted(agot, key=lambda t: _natural(t[1])):
                    if it in ex_items:
                        errors.append(f"{w}.also: {it[1]} is excluded")
                    elif it not in subject:
                        errors.append(f"{w}.also: {it[1]} is not in the subject")
                row.also = (agot & subject) - ex_items
                if not agot and not astale:
                    errors.append(f"{w}.also: names nothing")
        if not row.members and not row.also and not stale:
            errors.append(f"{w}: names nothing of the subject (a stale row)")
        for sel_list, kind in ((rs.get("parts") or [], "part"), (rs.get("nets") or [], "net")):
            for j, e in enumerate(sel_list):
                if isinstance(e, dict):
                    try:
                        hit = select([e], kind, nl, f"{w}.{kind}s[{j}]", True) & subject
                    except CoverageError:
                        continue
                    if not hit and select([e], kind, nl, "", True):
                        errors.append(f"{w}.{kind}s[{j}]: selector {e} matches nothing inside the subject")
        kinds = {k for k, _ in row.members}
        if rs.get("kind") == "part" and "net" in kinds:
            errors.append(f"{w}: a `part` row holds parts only (a net is its own row, or the row is an `interface`)")
        if rs.get("kind") in ("rail", "net") and "part" in kinds:
            errors.append(f"{w}: a `{rs['kind']}` row holds nets only (the parts on it are their own row, or an `interface`)")
        for it in row.members:
            owner.setdefault(it, []).append(rid)
        _numbers(row, res, errors, warnings, soft, evals, findings, adir)

    for it, ids in sorted(owner.items()):
        if len(ids) > 1:
            errors.append(f"{it[0]} {it[1]} is in two rows: {', '.join(ids)}")
    covered = set(owner)
    missing = subject - covered - ex_items
    if missing:
        soft.append(f"{len(missing)} item(s) of the subject in no row (tools/coverage.py --missing lists them)")

    row_ids = {r.id for r in rows}
    backed = {r.spec.get("evaluation") for r in rows} | {r.spec.get("deep_dive") for r in rows}
    for key, ids in eval_rows.items():
        for x in ids:
            if x not in row_ids:
                errors.append(f"review.yaml evaluations.{key}.rows: {x!r} is not a row of coverage.yaml")
        if not ids and key not in backed:
            (errors if mode == "strict" else warnings).append(
                f"review.yaml evaluation {key!r} has no survey row behind it (a row naming it as evaluation or deep_dive, "
                f"or `rows:` on the evaluation)")
    return Survey(adir, spec, mode, subject, excluded, rows, missing, errors, warnings, evals, nl)


def _numbers(row: Row, res: Resolver, errors, warnings, soft, evals, findings, adir) -> None:
    rs, w = row.spec, f"rows.{row.id}"
    method = rs.get("method")
    digits = rs.get("digits")
    try:
        r = rs.get("result") or {}
        if r and not isinstance(r, dict):
            raise CoverageError(f"{w}.result: a mapping of typ, worst, corner")
        if r.get("typ") is not None:
            row.typ = res.num(r["typ"], f"{w}.result.typ", method == "datasheet", digits)
        if isinstance(r.get("corner"), dict):        # words from the data: every reader of the row then sees a string
            r["corner"] = res.text(r["corner"], f"{w}.result.corner")
        if r.get("worst") is not None:
            row.worst = res.num(r["worst"], f"{w}.result.worst", method == "datasheet", digits)
            if not r.get("corner"):
                errors.append(f"{w}.result: a worst case names its `corner`")
        lim = rs.get("limit") or {}
        if lim:
            if lim.get("type") not in LIMIT_TYPES:
                raise CoverageError(f"{w}.limit: type is one of {LIMIT_TYPES}")
            if lim.get("role", "limit") not in ROLES:
                raise CoverageError(f"{w}.limit: role is limit or reference")
            if lim["type"] == "band":
                row.lo = res.num(lim.get("lo"), f"{w}.limit.lo", True, digits)
                row.hi = res.num(lim.get("hi"), f"{w}.limit.hi", True, digits)
            else:
                row.limit = res.num({k: v for k, v in lim.items() if k in ("fact", "data", "value", "sheet", "page")},
                                    f"{w}.limit", True, digits)
            if lim.get("role", "limit") == "limit" and not lim.get("kind"):
                errors.append(f"{w}.limit: `kind` (absolute maximum, recommended operating range, the requirement, ...)")
        if rs.get("uncertainty") is not None:
            row.uncertainty = res.num(rs["uncertainty"], f"{w}.uncertainty", True, digits)
        given = res.num(rs["margin"], f"{w}.margin", False, digits) if rs.get("margin") is not None else None
    except Unresolved as e:
        row.unresolved = str(e)
        warnings.append(str(e))
        given = None
        lim = rs.get("limit") or {}
    except CoverageError as e:
        errors.append(str(e))
        row.status = UNRESOLVED
        return
    if (row.typ or row.worst or lim) and not rs.get("unit") and not row.unresolved:
        errors.append(f"{w}: `unit` is missing")
    unit = str(rs.get("unit", ""))
    # the margin, worst case first
    v = row.worst or row.typ
    ref = None
    if lim and not row.unresolved:
        if lim["type"] == "band":
            ref = row.hi.value - row.lo.value
            if v is not None:
                row.margin = min(v.value - row.lo.value, row.hi.value - v.value)
        else:
            ref = abs(row.limit.value)
            if v is not None:
                row.margin = (v.value - row.limit.value) if lim["type"] == "min" else (row.limit.value - v.value)
        if given is not None:
            row.margin = given.value
        if row.margin is not None and not is_db(unit):
            row.margin_rel = 100.0 * row.margin / ref if ref else None
    unc = row.uncertainty.value if row.uncertainty else None
    # status
    typed = rs.get("status")
    if typed is not None and (typed != DECIDE or lim):
        errors.append(f"{w}: a status is computed; only `status: {DECIDE}` may be written, on a row without a limit")
    if method == "not evaluated":
        row.status = NOTYET
    elif row.unresolved:
        row.status = UNRESOLVED
    elif not lim:
        row.status = DECIDE if typed == DECIDE else INFO
    elif row.margin is None:
        row.status = NOTYET
        errors.append(f"{w}: a limit with no result to judge (give result.worst or result.typ)")
    else:
        if is_db(unit):
            m, tight, u = row.margin, TIGHT_DB, unc
        elif row.margin_rel is not None:
            m, tight, u = row.margin_rel, TIGHT_PCT, (100.0 * unc / ref if unc is not None and ref else None)
        else:
            m, tight, u = row.margin, 0.0, unc
            row.flags.append("the limit is zero: a margin in percent has no meaning (use a dB unit or a non-zero reference)")
        if lim.get("role", "limit") == "reference":
            row.status = ref_status(m, u, lim["type"])
        else:
            row.status = _judge(m, tight, u)
    # flags
    if method == "not evaluated":
        row.flags.append("not evaluated")
        if not rs.get("reason"):
            errors.append(f"{w}: `not evaluated` gives its `reason`")
        if not rs.get("finding"):
            soft.append(f"{w}: `not evaluated` names the `finding` that owns it")
    if rs.get("runnable") is False:
        row.flags.append("no runnable model")
    if rs.get("out_of_range"):
        row.flags.append("out of range")
    if row.margin is not None and lim and lim.get("role", "limit") == "reference":
        # a reference is not a limit: no margin rule, flagged only on its wrong side
        if row.margin < 0:
            row.flags.append("worst case on the wrong side of the reference")
    elif row.margin is not None:
        if is_db(unit) and row.margin < TIGHT_DB:
            row.flags.append(f"margin under {TIGHT_DB:g} dB")
        elif not is_db(unit) and row.margin_rel is not None and row.margin_rel < TIGHT_PCT:
            row.flags.append(f"margin under {TIGHT_PCT:g} %")
        if unc is not None and unc > abs(row.margin):
            row.flags.append("uncertainty exceeds margin")
    # references
    if method and method != "not evaluated" and not rs.get("evaluation"):
        errors.append(f"{w}: `evaluation` (the review.yaml evaluation or model script that produced the result) is missing")
    for k in ("evaluation", "deep_dive"):
        if rs.get(k) and not _ref_exists(adir, str(rs[k]), evals):
            errors.append(f"{w}.{k}: {rs[k]!r} is neither an evaluation of review.yaml nor a script of the folder")
    if rs.get("finding") and findings is not None and str(rs["finding"]) not in findings:
        errors.append(f"{w}.finding: {rs['finding']!r} is not an id of the findings register")
    if row.flags and not (rs.get("deep_dive") or rs.get("finding")):
        soft.append(f"{w}: flagged ({'; '.join(row.flags)}) and names no `deep_dive` or `finding`")


# ------------------------------------------------------------------------------------------------------ outputs
def _cell(n: Num | None) -> str:
    return n.text if n else ""


def limit_text(row: Row) -> str:
    lim = row.spec.get("limit") or {}
    if not lim:
        return ""
    u = row.spec.get("unit", "")
    word = "reference " if lim.get("role") == "reference" else ""
    if lim["type"] == "band":
        return f"{word}{_cell(row.lo)} to {_cell(row.hi)} {u}".strip()
    return f"{word}{'at least' if lim['type'] == 'min' else 'at most'} {_cell(row.limit)} {u}".strip()


def margin_text(row: Row) -> str:
    if row.margin is None:
        return ""
    u = row.spec.get("unit", "")
    if is_db(u):
        u = "dB"                # a margin between two levels in dBm (or dBc) is a ratio: dB
    nd = row.spec.get("digits")
    s = f"{fmt(row.margin, nd) if nd is not None else fmt(row.margin, sig=2)} {u}".strip()
    if row.margin_rel is not None:
        s += f" ({row.margin_rel:.0f} %)"
    return s


def result_text(row: Row) -> str:
    u = row.spec.get("unit", "")
    parts = []
    if row.typ:
        parts.append(f"{row.typ.text} {u}".strip())
    if row.worst:
        corner = (row.spec.get("result") or {}).get("corner", "")
        parts.append(f"{row.worst.text} {u} ({corner})".strip() if corner else f"{row.worst.text} {u}".strip())
    return "; ".join(parts)


TABLE_HEAD = ["Row", "What it is", "Items", "Method", "Typical; worst (corner)", "Limit or reference", "Margin", "Status",
              "Evaluation", "Deep dive"]


def table_rows(sv: Survey, method=None, status=None, flagged=False) -> list[list[str]]:
    out = []
    for r in sv.rows:
        if method and r.method != method or status and r.status != status or flagged and not r.flagged:
            continue
        out.append([r.id, str(r.spec.get("what", "")), r.members_text(), r.method, result_text(r), limit_text(r),
                    margin_text(r), r.status + (" *" if r.flagged else ""), str(r.spec.get("evaluation", "")),
                    str(r.spec.get("deep_dive") or r.spec.get("finding") or "")])
    return out


def counts_text(d: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in d.items()) or "none"


def facts(adir=None, sv: Survey | None = None) -> dict:
    """The survey's summary numbers for writeup.md (`{{fact:survey_rows}}`): an analysis's facts step merges them into
    build/facts.json (`F.update(coverage.facts(HERE))`)."""
    sv = sv or evaluate(adir)
    parts = {x for k, x in sv.subject if k == "part"}
    nets = {x for k, x in sv.subject if k == "net"}
    out = {"survey_rows": len(sv.rows), "survey_items": len(sv.subject), "survey_parts": len(parts), "survey_nets": len(nets),
           "survey_excluded": len(sv.excluded_items()), "survey_missing": len(sv.missing), "survey_flagged": len(sv.flagged)}
    cm = Counter(r.method for r in sv.rows)
    for m in METHODS:
        out["survey_" + m.replace(" ", "_")] = cm[m]
    cs = Counter(r.status for r in sv.rows)
    for s in (MEETS, MARGINAL, GAP, NOTYET, DECIDE, INFO, ABOVE_REF, BELOW_REF, AT_REF, MIN_BELOW_REF, MIN_ABOVE_REF, MIN_AT_REF):
        out["survey_" + s.lower().replace(" ", "_").replace("-", "_")] = cs[s]
    return {k: str(v) for k, v in out.items()}


def write_build(adir, sv: Survey) -> list[Path]:
    """build/coverage.csv (every row), build/coverage_flags.csv (the flagged rows and why), build/coverage_counts.csv
    (by method and by status) and build/coverage_excluded.csv: tables for writeup.md (`{{table:coverage.csv}}`)."""
    b = Path(adir) / "build"
    b.mkdir(parents=True, exist_ok=True)
    out = []

    def w(name, head, rows):
        p = b / name
        with p.open("w", newline="") as fh:
            cw = csv.writer(fh, lineterminator="\n")
            cw.writerow(head)
            cw.writerows(rows)
        out.append(p)
    w("coverage.csv", TABLE_HEAD, table_rows(sv))
    w("coverage_flags.csv", ["Row", "What it is", "Why it is flagged", "Deep dive or finding"],
      [[r.id, str(r.spec.get("what", "")), "; ".join(r.flags), str(r.spec.get("deep_dive") or r.spec.get("finding") or "")]
       for r in sv.flagged])
    w("coverage_counts.csv", ["Counted by", "Value", "Rows"],
      [["method", k, v] for k, v in sv.counts_method().items()] + [["status", k, v] for k, v in sv.counts_status().items()])
    w("coverage_excluded.csv", ["Excluded", "Items", "Count"],
      [[reason, ", ".join(sorted((x for _, x in items), key=_natural)), len(items)] for reason, items in sv.excluded])
    return out


def for_writeup(adir, facts_text: dict | None = None) -> dict:
    """The one call of an analysis's facts step (figures.py): evaluate the survey, write build/coverage*.csv and return the
    summary facts to merge into build/facts.json, so writeup.md can say `{{fact:survey_rows}}` and `{{table:coverage.csv}}`.
    Works for a draft too."""
    sv = evaluate(adir, facts=facts_text)
    write_build(adir, sv)
    return facts(sv=sv)


def _aligned(head, rows) -> str:
    widths = [min(max(len(str(x)) for x in col), 48) for col in zip(head, *rows)] if rows else [len(h) for h in head]
    clip = lambda s, n: s if len(s) <= n else s[:n - 1] + "~"      # noqa: E731
    lines = ["  ".join(clip(str(c), n).ljust(n) for c, n in zip(r, widths)).rstrip() for r in [head] + rows]
    lines.insert(1, "  ".join("-" * n for n in widths))
    return "\n".join(lines)


def missing_text(sv: Survey) -> str:
    """The subject's items in no row, by sheet; like parts (class, value, nets) on one line, to help write rows."""
    nl = sv.nl
    by_sheet: dict[str, list] = {}
    for kind, x in sv.missing:
        sh = nl.comps[x].get("sheet", "/") if kind == "part" else net_sheet(x, nl)
        by_sheet.setdefault(sh or "/", []).append((kind, x))
    out = []
    for sh in sorted(by_sheet):
        items = by_sheet[sh]
        out.append(f"{sh}  ({len(items)})")
        groups: dict[tuple, list] = {}
        for kind, x in items:
            if kind == "part":
                c = nl.comps[x]
                nets = tuple(sorted(set(nl.byref.get(x, {}).values())))
                groups.setdefault((part_class(x), c.get("value", ""), c.get("mpn", ""), nets), []).append(x)
        for (cls, val, mpn, nets), refs in sorted(groups.items(), key=lambda kv: _natural(sorted(kv[1], key=_natural)[0])):
            refs = sorted(refs, key=_natural)
            nets_s = ", ".join(nets[:4]) + (f" (+{len(nets) - 4})" if len(nets) > 4 else "")
            out.append(f"  part  {', '.join(refs):28s} {val} {mpn}  on {nets_s}")
        for kind, x in sorted(items, key=lambda t: _natural(t[1])):
            if kind == "net":
                pins = nl.nets.get(x, [])
                out.append(f"  net   {x:28s} {len(pins)} pins: {', '.join(f'{r}.{p}' for r, p in pins[:5])}"
                           + (" ..." if len(pins) > 5 else ""))
    return "\n".join(out) if out else "nothing: every item of the subject is in a row or excluded"


def summary_text(sv: Survey) -> str:
    parts = sum(1 for k, _ in sv.subject if k == "part")
    nets = len(sv.subject) - parts
    lines = [f"{sv.adir.name}: survey {sv.mode}; subject {parts} parts and {nets} nets; {len(sv.rows)} rows cover "
             f"{len(sv.covered)}; {len(sv.excluded_items())} excluded; {len(sv.missing)} in no row; {len(sv.flagged)} flagged",
             f"  by method: {counts_text(sv.counts_method())}",
             f"  by status: {counts_text(sv.counts_status())}"]
    for reason, items in sv.excluded:
        lines.append(f"  excluded ({len(items)}): {reason}")
    return "\n".join(lines)


def problems_text(sv: Survey) -> str:
    out = [f"error: {e}" for e in sv.errors] + [f"warning: {w}" for w in sv.warnings]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], epilog=SCHEMA,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("analysis_dir", help="the analysis folder holding coverage.yaml")
    ap.add_argument("--check", action="store_true", help="exit 1 on an error (warnings are printed); writes nothing")
    ap.add_argument("--show", action="store_true", help="the rows as an aligned table, with their computed status")
    ap.add_argument("--flagged", action="store_true", help="with --show: only the flagged rows")
    ap.add_argument("--method", choices=METHODS, help="with --show: only the rows of this method")
    ap.add_argument("--status", help="with --show: only the rows of this status (Meets, Marginal, Gap, ...)")
    ap.add_argument("--missing", action="store_true", help="the subject's items in no row and not excluded, by sheet")
    ap.add_argument("--build", action="store_true", help="write build/coverage*.csv for the writeup and print the facts")
    a = ap.parse_args(argv)
    adir = Path(a.analysis_dir).resolve()
    try:
        sv = evaluate(adir)
    except CoverageError as e:
        print(f"coverage: {e}", file=sys.stderr)
        return 1
    print(summary_text(sv))
    if a.show:
        print()
        print(_aligned(TABLE_HEAD[:8], [r[:8] for r in table_rows(sv, a.method, a.status, a.flagged)]))
        print("(* flagged: " + "; ".join(f"{r.id}: {', '.join(r.flags)}" for r in sv.flagged) + ")" if sv.flagged else "")
    if a.missing:
        print()
        print(missing_text(sv))
    if a.build:
        for p in write_build(adir, sv):
            print(f"wrote {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
        print(json.dumps(facts(sv=sv), indent=1))
    probs = problems_text(sv)
    if probs:
        print()
        print(probs)
    if sv.errors:
        print(f"\ncoverage: {len(sv.errors)} error(s)", file=sys.stderr)
        return 1 if (a.check or not (a.show or a.missing or a.build)) else 0
    if a.check:
        print("coverage: check ok" + (f" ({len(sv.warnings)} warning(s))" if sv.warnings else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
