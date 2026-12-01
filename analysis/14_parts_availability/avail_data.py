"""The parts-availability snapshot and the follow-up record, as figures.py, deck_gen.py and
writeup_gen.py read them (par-14 step 3).

load() reads the latest snapshot folder under parts/out/availability/ (env FMCW_AVAIL_DIR names
another base folder; FMCW_AVAIL_SNAPSHOT one folder), with its lines.csv, shared.csv, changes.csv,
summary.json and provenance.md. A snapshot written before the Rev A statuses (short, thin; no
build_need column, no shared.csv) is read with the statuses mapped by
parts/availability_report.py (`map_old_status`), the build need taken as refs per board x
boards, and the check across both boards made from its lines and parts/inventory.csv.

match() pairs the flagged lines with the entries of actions.yaml:
  - a line is flagged when its status is anything but ok (lines that are not a part, pads and
    holes, are not checked);
  - a part on both boards (shared.csv) is flagged when its combined status is low-margin or worse;
  - an entry covers the lines of its `refs` on each of its `boards`, and the shared part those
    refs are on when `boards` names both boards.
A flagged line or shared part with no entry is an error (the build stops); an entry that covers
nothing flagged is a warning.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import string
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT / "parts"), str(ROOT / "tools")]
import availability_report as av  # noqa: E402

BOARDS = ("2rx", "1rx")
BOARD = {"2rx": "2-RX", "1rx": "1-RX"}
ORDER = ("cannot-build", "no-spare", "low-margin", "unknown", "ok", "no part")
FLAG_LINE = ("cannot-build", "no-spare", "low-margin", "unknown")
FLAG_SHARED = av.FLAGGED
BOUGHT = {"jlc-stock": "JLC stock", "jlc-library": "JLC stock (pre-bought)",
          "jlc-sourcing": "JLC global sourcing", "hand-solder": "DigiKey, hand-solder", "": "Not bought"}
ACTIONS = HERE / "actions.yaml"
REQUIRED = ("key", "boards", "refs", "title", "name", "outline", "action", "why", "ways", "closes",
            "decision", "followup_title")
SHARED_LIST_BELOW = 10   # the shared-stock slide lists parts with stock under 10 x the combined need
CLOSEST = 12             # the closest-calls slide lists the 12 lowest stock / need among ok lines


class ActionsError(Exception):
    pass


def local(name: str):
    """This folder's module `name` (deck_gen, writeup_gen) under its own module name par14_<name>:
    par-13 has modules of the same names, and one process (a test run) may load both."""
    import importlib.util
    key = f"par14_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return sys.modules[key]


def status_label(code: str, boards: int) -> str:
    return {"cannot-build": f"Cannot build {boards}", "no-spare": "No spare", "low-margin": "Low margin",
            "unknown": "No stock data", "ok": "In stock", "no part": "Not a part"}.get(code, code)


def fmt(n) -> str:
    return "no data" if n is None else f"{n:,}"


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def worst(codes) -> str:
    codes = [c for c in codes if c]
    return min(codes, key=ORDER.index) if codes else "ok"


# ------------------------------------------------------------------------------ snapshot
def snapshot_folder() -> Path:
    one = os.environ.get("FMCW_AVAIL_SNAPSHOT")
    if one:
        p = Path(one)
        if not (p / "lines.csv").is_file():
            raise SystemExit(f"error: FMCW_AVAIL_SNAPSHOT {p} has no lines.csv")
        return p
    base = Path(os.environ.get("FMCW_AVAIL_DIR", av.OUT))
    snaps = [p for p in av.snapshots(base) if (p / "lines.csv").is_file() and (p / "summary.json").is_file()]
    if not snaps:
        raise SystemExit(f"error: no snapshot under {base}: run parts/availability_report.py first")
    return snaps[-1]


def normalise(r: dict) -> dict:
    """A lines.csv record with numbers as ints, today's status words and the plain-language columns."""
    r = dict(r)
    for k in ("per_board", "boards", "spares", "need", "jlc_stock", "inventory", "inventory_used", "dk_stock", "stock"):
        r[k] = _int(r.get(k))
    r["inventory_used"] = r["inventory_used"] or 0
    if _int(r.get("build_need")) is None:
        r["build_need"] = (r["per_board"] or 0) * (r["boards"] or 0) if r["status"] != "no part" else 0
    else:
        r["build_need"] = _int(r["build_need"])
    r["status_raw"] = r["status"]
    r["status"] = av.map_old_status({**r, "stock": "" if r["stock"] is None else r["stock"]})
    r["how"] = BOUGHT.get(r["route"], r["route"])
    if r["route"] in av.DK_ROUTES:
        r["where"] = "DigiKey"
    elif r["route"] == "jlc-library" and r["inventory_used"]:
        r["where"] = "bought + JLC"
    elif r["route"]:
        r["where"] = "JLC"
    else:
        r["where"] = ""
    r["ratio"] = None if r["stock"] is None or not r["need"] else r["stock"] / r["need"]
    r["refs_list"] = av.fp.split_refs(r["refs"])
    return r


def _shared_rows(snap: Path, raw: list[dict]) -> tuple[list[dict], str]:
    """shared.csv of the snapshot, or the check across boards made now from its lines (older
    snapshots): returns the rows and where they came from."""
    p = snap / "shared.csv"
    if p.is_file():
        with p.open(newline="") as fh:
            return list(csv.DictReader(fh)), f"parts/out/availability/{snap.name}/shared.csv"
    lines = []
    for r in raw:
        n = normalise(r)
        if n["status"] == "no part":
            continue
        lines.append({**r, "build_need": n["build_need"], "jlc_stock": r.get("jlc_stock", "")})
    inv: dict[str, int] = {}
    for r in av.fp.load_inventory():
        if r.get("lcsc", "").strip():
            inv[r["lcsc"].strip()] = inv.get(r["lcsc"].strip(), 0) + int(r["qty"])
    return av.shared_lines(lines, inv), "made from lines.csv and parts/inventory.csv (the snapshot has no shared.csv)"


def _norm_shared(r: dict) -> dict:
    r = dict(r)
    for k in ("need_2rx", "need_1rx", "combined_need", "build_need_2rx", "build_need_1rx", "combined_build_need",
              "jlc_stock", "inventory", "stock"):
        r[k] = _int(r.get(k))
    r["inventory"] = r["inventory"] or 0
    r["ratio"] = None if r["stock"] is None or not r["combined_need"] else r["stock"] / r["combined_need"]
    return r


def _changes(snap: Path, prev: Path | None) -> tuple[list[dict], str]:
    p = snap / "changes.csv"
    if p.is_file():
        with p.open(newline="") as fh:
            rows = list(csv.DictReader(fh))
        if prev is None or (rows and "under_100x" in rows[0]) or (not rows and "under_100x" in p.read_text()):
            return rows, f"parts/out/availability/{snap.name}/changes.csv"
    if prev is None:
        return [], "no previous snapshot"
    return (av.diff_lines(av.read_lines(prev), av.read_lines(snap)),
            f"made now from {prev.name} and {snap.name} lines.csv (the snapshot's changes.csv predates Rev A)")


class Data:
    """One snapshot, read and normalised."""

    def __init__(self, snap: Path):
        self.snap = snap
        self.name = snap.name
        self.summary = json.loads((snap / "summary.json").read_text())
        raw = av.read_lines(snap)
        self.all_lines = [normalise(r) for r in raw]
        self.lines = [r for r in self.all_lines if r["status"] != "no part"]
        self.boards = int(self.summary.get("boards") or (self.lines[0]["boards"] if self.lines else 3))
        self.spares = int(self.summary.get("spares", 2))
        self.db = self.summary.get("jlc_database_date", "?")
        self.dk_mode = self.summary.get("digikey", "?")
        prev_name = self.summary.get("previous_snapshot") or ""
        self.prev = snap.parent / prev_name if prev_name and (snap.parent / prev_name / "lines.csv").is_file() else None
        self.prev_name = prev_name
        shared, self.shared_source = _shared_rows(snap, raw)
        self.shared = [_norm_shared(r) for r in shared]
        self.changes, self.changes_source = _changes(snap, self.prev)
        self.prev_lines = {(r["board"], r["refs"]): normalise(r) for r in av.read_lines(self.prev)} if self.prev else {}
        prov = snap / "provenance.md"
        self.provenance = prov.read_text() if prov.is_file() else ""

    # -- labels
    def label(self, code: str) -> str:
        return status_label(code, self.boards)

    def dk_text(self) -> str:
        return f"live on {self.name}" if self.dk_mode.startswith("live") else "cached answers only (no live query)"

    def lag_days(self) -> int | None:
        try:
            return (dt.date.fromisoformat(self.name[:10]) - dt.date.fromisoformat(self.db)).days
        except ValueError:
            return None

    def db_text(self) -> str:
        lag = self.lag_days()
        when = "" if lag is None else (" (same day as the snapshot" if lag == 0 else f" ({lag} days before the snapshot")
        return f"database of {self.db}{when}{'; ' if when else ' ('}daily, can lag the JLC site)"

    def sources(self) -> str:
        files = "lines.csv, shared.csv, summary.json" if (self.snap / "shared.csv").is_file() else "lines.csv, summary.json"
        return (f"parts/availability_report.py snapshot {self.name} ({files}); "
                f"JLC database {self.db}; DigiKey {'live ' + self.name if self.dk_mode.startswith('live') else 'cache only'}")

    # -- lookups
    def line(self, board: str, refs: str) -> dict | None:
        return next((r for r in self.all_lines if r["board"] == board and r["refs"] == refs), None)

    def lines_of(self, board: str, refs: str) -> list[dict]:
        """Lines on `board` whose refs are `refs`, or hold every ref of it."""
        want = set(av.fp.split_refs(refs))
        exact = [r for r in self.lines if r["board"] == board and r["refs"] == refs]
        return exact or [r for r in self.lines if r["board"] == board and want <= set(r["refs_list"])]

    def shared_of(self, refs: str) -> dict | None:
        want = set(av.fp.split_refs(refs))
        for s in self.shared:
            if want <= set(av.fp.split_refs(s["refs_2rx"])) or want <= set(av.fp.split_refs(s["refs_1rx"])):
                return s
        return None

    def flagged_lines(self) -> list[dict]:
        return [r for r in self.lines if r["status"] in FLAG_LINE]

    def flagged_shared(self) -> list[dict]:
        return [s for s in self.shared if s["status"] in FLAG_SHARED]

    def counts(self, board: str) -> list[tuple[str, int]]:
        return [(self.label(c), sum(r["board"] == board and r["status"] == c for r in self.lines)) for c in ORDER[:5]]


def load() -> Data:
    return Data(snapshot_folder())


# ------------------------------------------------------------------------------ actions.yaml
def load_actions(path: Path = ACTIONS) -> list[dict]:
    data = yaml.safe_load(path.read_text()) or {}
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ActionsError(f"{path.name}: no 'items' list")
    keys = set()
    for e in items:
        miss = [k for k in REQUIRED if not e.get(k)]
        if miss:
            raise ActionsError(f"{path.name}: entry {e.get('key', '?')!r} lacks {', '.join(miss)}")
        if e["key"] in keys:
            raise ActionsError(f"{path.name}: entry key {e['key']!r} used twice")
        keys.add(e["key"])
        bad = [b for b in e["boards"] if b not in BOARDS]
        if bad:
            raise ActionsError(f"{path.name}: entry {e['key']!r}: boards {bad} not in {BOARDS}")
    return items


class Item:
    """One section of the deck: an actions.yaml entry and the snapshot lines it covers."""

    def __init__(self, n: int, entry: dict, data: Data):
        self.n, self.e, self.data = n, entry, data
        self.boards = [b for b in BOARDS if b in entry["boards"]]
        self.lines = [r for b in self.boards for r in data.lines_of(b, entry["refs"])]
        self.flagged = [r for r in self.lines if r["status"] in FLAG_LINE]
        sh = data.shared_of(entry["refs"]) if set(self.boards) == set(BOARDS) else None
        self.shared = sh
        self.shared_flagged = sh is not None and sh["status"] in FLAG_SHARED
        self.related = []
        for spec in entry.get("related") or []:
            b, _, refs = str(spec).partition(":")
            self.related += data.lines_of(b, refs)

    @property
    def covers_something(self) -> bool:
        return bool(self.flagged) or self.shared_flagged

    @property
    def status(self) -> str:
        codes = [r["status"] for r in self.flagged]
        if self.shared_flagged:
            codes.append(self.shared["status"])
        return worst(codes)

    @property
    def primary(self) -> dict | None:
        """The flagged line the section is about (the worst; with stock data first), else the first line."""
        cands = sorted(self.flagged, key=lambda r: (ORDER.index(r["status"]), r["stock"] is None))
        return cands[0] if cands else (self.lines[0] if self.lines else None)

    def boards_chip(self) -> str:
        return "Both" if len(self.boards) == 2 else BOARD[self.boards[0]]

    def bought_chips(self):
        hows = {r["board"]: r["how"] for r in self.lines}
        vals = list(dict.fromkeys(hows.values()))
        if len(vals) <= 1:
            return vals[0] if vals else "JLC stock"
        return [f"{BOARD[b]}: {h}" for b, h in hows.items()]

    def status_phrase(self) -> str:
        """The status in the section title (the entry's title says when it is both boards together)."""
        return self.data.label(self.status).lower()

    def fallback(self) -> str:
        """The fallback of final_parts.csv (through the snapshot), or the entry's when it has none."""
        for r in self.lines:
            f = (r.get("fallback") or "").strip()
            if f and not f.lower().startswith("none"):
                return f
        return str(self.e.get("fallback") or "")

    def needs_fallback_text(self) -> bool:
        return not any((r.get("fallback") or "").strip() and not r["fallback"].strip().lower().startswith("none")
                       for r in self.lines)

    def tokens(self) -> dict:
        d = self.data
        t = {"db": d.db, "snapshot": d.name, "boards": str(d.boards), "spares": str(d.spares), "refs": self.e["refs"]}
        p = self.primary
        if p:
            t.update(stock=fmt(p["stock"]), need=fmt(p["need"]), build=fmt(p["build_need"]),
                     spares_line=fmt(p["spares"]), jlc_stock=fmt(p["jlc_stock"]), inventory=fmt(p["inventory_used"]),
                     dk_stock=fmt(p["dk_stock"]), mpn=p["chosen_mpn"], lcsc=p["lcsc"] or "none",
                     board=BOARD[p["board"]])
        for r in self.lines + self.related:
            b = r["board"]
            t.setdefault(f"stock_{b}", fmt(r["stock"]))
            t.setdefault(f"need_{b}", fmt(r["need"]))
            t.setdefault(f"build_{b}", fmt(r["build_need"]))
            t.setdefault(f"jlc_stock_{b}", fmt(r["jlc_stock"]))
            t.setdefault(f"inventory_{b}", fmt(r["inventory_used"]))
            t.setdefault(f"dk_stock_{b}", fmt(r["dk_stock"]))
            t.setdefault(f"mpn_{b}", r["chosen_mpn"])
        if self.shared:
            s = self.shared
            t.update(combined_need=fmt(s["combined_need"]), combined_build=fmt(s["combined_build_need"]),
                     combined_stock=fmt(s["stock"]), shared_jlc_stock=fmt(s["jlc_stock"]),
                     shared_inventory=fmt(s["inventory"]))
        return t

    def text(self, field: str, default: str = "") -> str:
        """An entry field with its {token}s filled from the snapshot (an unknown token stops the build)."""
        raw = self.e.get(field, default)
        return "" if raw is None else self.text_of(raw, field)

    def text_of(self, raw, field: str = "chart_note") -> str:
        toks = self.tokens()
        names = [f for _, f, _, _ in string.Formatter().parse(str(raw)) if f]
        miss = [f for f in names if f not in toks]
        if miss:
            raise ActionsError(f"actions.yaml entry {self.e['key']!r}, {field}: unknown token(s) "
                               f"{', '.join('{' + m + '}' for m in miss)}; known: {', '.join(sorted(toks))}")
        return " ".join(str(raw).format_map(toks).split())


def match(entries: list[dict], data: Data) -> tuple[list[Item], list[str], list[str]]:
    """(items in actions.yaml order for the entries that cover something flagged, errors, warnings)."""
    all_items = [Item(0, e, data) for e in entries]
    errors, warnings = [], []
    for r in data.flagged_lines():
        if not any(r in it.flagged for it in all_items):
            errors.append(f"{BOARD[r['board']]} {r['refs']} ({r['chosen_mpn']}) is {data.label(r['status']).lower()} "
                          f"and has no entry in actions.yaml (an entry with boards: [{r['board']}] and refs: {r['refs']})")
    for s in data.flagged_shared():
        if not any(it.shared is s for it in all_items):
            errors.append(f"{s['mpn']} on both boards (2-RX {s['refs_2rx']}, 1-RX {s['refs_1rx']}) is "
                          f"{data.label(s['status']).lower()} across both boards and has no entry in actions.yaml "
                          f"(an entry with boards: [2rx, 1rx] and refs: {s['refs_2rx']})")
    items = []
    for it in all_items:
        if not it.covers_something:
            warnings.append(f"actions.yaml entry {it.e['key']!r} ({it.e['refs']} on {', '.join(it.boards)}) covers no "
                            f"flagged line in snapshot {data.name}: drop it, or keep it for a later snapshot")
            continue
        if it.needs_fallback_text() and not it.e.get("fallback"):
            errors.append(f"actions.yaml entry {it.e['key']!r}: parts/final_parts.csv has no fallback for "
                          f"{it.e['refs']}, so the entry needs a 'fallback' text")
            continue
        it.n = len(items) + 1
        items.append(it)
    for it in items:   # every token must resolve
        for f in ("title", "outline", "action", "issue", "why", "known", "ways", "closes", "decision", "fallback",
                  "followup_title", "map_note"):
            try:
                it.text(f)
            except ActionsError as e:
                errors.append(str(e))
        for t in it.e.get("chart_note") or []:
            try:
                it.text_of(t)
            except ActionsError as e:
                errors.append(str(e))
    return items, errors, warnings


def items_or_die(data: Data, entries: list[dict] | None = None, warn=print) -> list[Item]:
    try:
        entries = load_actions() if entries is None else entries
    except ActionsError as e:
        raise SystemExit(f"error: {e}")
    items, errors, warnings = match(entries, data)
    for w in warnings:
        warn(f"warning: {w}")
    if errors:
        raise SystemExit("error: actions.yaml does not cover the snapshot:\n  " + "\n  ".join(errors) +
                         "\nAdd an entry to analysis/14_parts_availability/actions.yaml for each line above "
                         "(see the header of that file and MANUAL.md).")
    return items
