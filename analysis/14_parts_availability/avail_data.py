"""The sourcing routes of the 2-RX and the follow-up record, as figures.py, deck_gen.py and
writeup_gen.py read them (par-14, rewritten by par-21 step 5).

load() reads parts/out/routes.csv (one row per fitted line of the 2-RX: need, spares, JLC and
DigiKey stock, lifecycle, route, at-risk flag; parts/sourcing_routes.py writes it), the purchase
list parts/out/purchase_list.csv, and the latest snapshot folder under parts/out/availability/
for the date and time of the stock check, the previous snapshot and its changes.csv (the 2-RX
rows). Env FMCW_ROUTES, FMCW_PURCHASE name other files; FMCW_AVAIL_DIR another snapshot base
folder and FMCW_AVAIL_SNAPSHOT one snapshot folder.

The 1-RX is shelved (the user, 2026-12-08): it has no route and no count here; the snapshot
files still hold its lines, and this module ignores them.

match() pairs the lines that need words with the entries of actions.yaml:
  - a line needs an entry when its route is needs-replacement, when it is at risk, or when the
    purchase list marks it buy now;
  - an entry covers the lines of its `refs`;
  - a line that needs an entry and has none is an error (the build stops); an entry that covers
    no such line is a warning.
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
import sourcing_routes as sr  # noqa: E402

BOARD = "2rx"
ROUTES = sr.ROUTES                      # jlc-stock, global-sourcing, needs-replacement, digikey-direct
ROUTE_LABEL = {"jlc-stock": "JLC stock", "global-sourcing": "JLC global sourcing",
               "needs-replacement": "Needs a replacement", "digikey-direct": "DigiKey, hand-solder"}
ROUTE_MEANS = {
    "jlc-stock": "JLC holds the need plus the spares (what is already in the JLC library counts)",
    "global-sourcing": "JLC is short or does not list it, DigiKey has the need plus the spares: ordered through "
                       "JLC global sourcing",
    "needs-replacement": "neither JLC nor DigiKey has the need plus the spares",
    "digikey-direct": "hand-soldered by the user (the SMA connectors): bought from DigiKey",
}
ACTIONS = HERE / "actions.yaml"
REQUIRED = ("key", "refs", "title", "name", "why", "ways", "closes", "decision", "followup_title")
CLOSEST = 12                            # the JLC-stock table lists the 12 lowest stock / buy quantity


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


def fmt(n) -> str:
    return "none" if n is None else f"{n:,}"


def dk_text(r: dict) -> str:
    """DigiKey stock of a route line in words: the number; `not listed` when DigiKey was asked and has
    no such part; `not asked` when no DigiKey answer exists (never `none`, which would read as zero)."""
    if r["dk_stock"] is not None:
        return fmt(r["dk_stock"])
    return "not listed" if r.get("dk_checked") else "not asked"


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def usd(v) -> str:
    return "-" if v is None else (f"{v:,.2f}" if v >= 1 else f"{v:.3f}".rstrip("0").rstrip("."))


def refs_text(refs: str) -> str:
    items = [x.strip() for x in refs.split(";")]
    return refs.replace(";", ", ") if len(items) <= 4 else f"{', '.join(items[:3])} ... ({len(items)})"


def when(iso: str) -> str:
    """'2026-12-08T20:45+00:00' -> '2026-12-08 20:45 UTC' (what the check recorded)."""
    if not iso:
        return ""
    t = dt.datetime.fromisoformat(iso)
    off = t.utcoffset()
    zone = "UTC" if not off else f"{'+' if off >= dt.timedelta(0) else '-'}{abs(off) // dt.timedelta(hours=1):02d}"
    return f"{t:%Y-%m-%d %H:%M} {zone}"


# ------------------------------------------------------------------------------ files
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
    """A routes.csv record with numbers as numbers and the plain-language columns."""
    r = dict(r)
    for k in ("per_board", "boards", "need", "spares", "buy_qty", "jlc_stock", "held", "dk_stock", "lead_weeks"):
        r[k] = _int(r.get(k))
    for k in ("jlc_unit_price", "dk_unit_price"):
        r[k] = _float(r.get(k))
    r["held"] = r["held"] or 0
    r["route_label"] = ROUTE_LABEL[r["route"]]
    r["refs_list"] = av.fp.split_refs(r["refs"])
    r["ratio"] = None if not r["buy_qty"] else r["jlc_stock"] / r["buy_qty"]
    r["dk_ratio"] = None if r["dk_stock"] is None or not r["buy_qty"] else r["dk_stock"] / r["buy_qty"]
    r["candidate_list"] = [c.strip() for c in (r.get("candidates") or "").split(";") if c.strip()]
    return r


def read_csv(path: Path) -> list[dict]:
    with Path(path).open(newline="") as fh:
        return list(csv.DictReader(fh))


class Data:
    """The routes of the 2-RX, the purchase list and the stock check they came from."""

    def __init__(self, snap: Path, routes: Path, purchase: Path):
        self.snap, self.name = snap, snap.name
        self.routes_path, self.purchase_path = routes, purchase
        self.summary = json.loads((snap / "summary.json").read_text())
        self.lines = [normalise(r) for r in read_csv(routes) if r["board"] == BOARD]
        if not self.lines:
            raise SystemExit(f"error: {routes} has no 2-RX line: run parts/sourcing_routes.py")
        self.boards = int(self.lines[0]["boards"])
        self.db = self.lines[0]["jlc_db_date"]
        self.purchase = [p for p in read_csv(purchase) if p["board"] == BOARD]
        self.by_refs = {r["refs"]: r for r in self.lines}
        self.buy = {p["refs"]: p for p in self.purchase}
        self.checked_at = self.summary.get("checked_at", "")
        self.provenance = (snap / "provenance.md").read_text() if (snap / "provenance.md").is_file() else ""
        self.prev_name = self.summary.get("previous_snapshot") or ""
        prev = snap.parent / self.prev_name if self.prev_name else None
        self.prev = prev if prev is not None and (prev / "lines.csv").is_file() else None
        ch = snap / "changes.csv"
        self.changes = [c for c in read_csv(ch) if c["board"] == BOARD] if ch.is_file() else []
        self.sources_text = (f"parts/out/routes.csv and parts/out/purchase_list.csv (parts/sourcing_routes.py); JLC database "
                             f"{self.db}; DigiKey answers {self.dk_window()}; stock check {self.check_window()}")

    # -- dates
    def dk_times(self) -> list[str]:
        return sorted({r["dk_checked"] for r in self.lines if r["dk_checked"]})

    def dk_window(self) -> str:
        t = self.dk_times()
        return "none cached" if not t else (when(t[0]) if len(t) == 1 else f"{when(t[0])} to {when(t[-1])[11:]}")

    def check_window(self) -> str:
        for ln in self.provenance.splitlines():
            if ln.startswith("- checked:"):
                return ln[len("- checked:"):].strip().split(" (")[0].replace("between ", "").replace(" and ", " to ")
        return self.checked_at or self.name

    def stamp(self) -> str:
        """How stock numbers are dated in the text."""
        return f"JLC database of {self.db}, DigiKey {self.dk_window()}"

    # -- selections
    def of(self, route: str) -> list[dict]:
        return [r for r in self.lines if r["route"] == route]

    def to_buy(self, r: dict) -> dict | None:
        return self.buy.get(r["refs"])

    def at_risk(self) -> list[dict]:
        return [r for r in self.lines if r["at_risk"]]

    def buy_now(self) -> list[dict]:
        return [p for p in self.purchase if p["buy_now"]]

    def counts(self) -> dict[str, dict]:
        """Per route: lines, lines still to buy, units to buy, USD, lines with no price."""
        tot = sr.totals(self.purchase)
        return {k: {"lines": len(self.of(k)), "to_buy_lines": tot[k]["lines"], "units": tot[k]["units"],
                    "usd": tot[k]["price"], "unpriced": tot[k]["unpriced"],
                    "bought": sum(1 for r in self.of(k) if self.to_buy(r) is None)} for k in ROUTES}

    def closest(self, n: int = CLOSEST) -> list[dict]:
        rs = [r for r in self.of("jlc-stock") if r["ratio"] is not None]
        return sorted(rs, key=lambda r: (r["ratio"], r["refs"]))[:n]

    def changes_rows(self, every: bool = False) -> tuple[list[dict], int]:
        """Changes shown: new or removed lines, status changes and stock moves while under 100 x need
        (every change with `every`); and the count of the other moves."""
        rows, other = [], 0
        for c in self.changes:
            shown = every or c["change"] != "changed" or c["old_status"] != c["new_status"] or c.get("under_100x") == "yes"
            if shown:
                rows.append(c)
            else:
                other += 1
        return rows, other


def load() -> Data:
    routes = Path(os.environ.get("FMCW_ROUTES", ROOT / "parts" / "out" / "routes.csv"))
    purchase = Path(os.environ.get("FMCW_PURCHASE", ROOT / "parts" / "out" / "purchase_list.csv"))
    return Data(snapshot_folder(), routes, purchase)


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
    return items


def needs_words(data: Data) -> list[dict]:
    """The lines that need an actions.yaml entry: a replacement to find, an at-risk line, a buy-now line."""
    now = {p["refs"] for p in data.buy_now()}
    return [r for r in data.lines if r["route"] == "needs-replacement" or r["at_risk"] or r["refs"] in now]


class Item:
    """One follow-up of the report: an actions.yaml entry and the route line it covers."""

    def __init__(self, n: int, entry: dict, data: Data):
        self.n, self.e, self.data = n, entry, data
        want = set(av.fp.split_refs(entry["refs"]))
        self.lines = [r for r in data.lines if r["refs"] == entry["refs"]] or \
                     [r for r in data.lines if want <= set(r["refs_list"])]
        self.line = self.lines[0] if self.lines else None

    @property
    def covers_something(self) -> bool:
        return self.line is not None and self.line in needs_words(self.data)

    @property
    def purchase(self) -> dict | None:
        return self.data.to_buy(self.line) if self.line else None

    def chips(self) -> list[str]:
        out = [self.line["route_label"]]
        return out

    def rank(self) -> int:
        """Importance (par-22 step 5): 0 a decision (buy now, or needs a replacement); 1 a real supply risk
        (at risk, JLC the only source and under THIN_FACTOR x the buy quantity, not yet bought); 2 a line
        flagged only for a missing second source (or already bought)."""
        r = self.line
        if r["route"] == "needs-replacement" or (self.purchase and self.purchase["buy_now"]):
            return 0
        if r["at_risk"] and self.purchase is not None and r["ratio"] is not None and r["ratio"] < sr.THIN_FACTOR:
            return 1
        return 2

    def pill(self) -> str:
        """Status vocabulary of docs/design-review-decks.md."""
        return {0: "Decision needed", 1: "Marginal"}.get(self.rank()) or ("Meets" if self.purchase is None else "Information")

    def sort_key(self, index: int) -> tuple:
        r = self.line
        return (self.rank(), 0 if self.purchase is None else 1, r["ratio"] if r["ratio"] is not None else 0, index)

    def marks(self) -> list[str]:
        out = []
        if self.purchase and self.purchase["buy_now"]:
            out.append("buy now")
        if self.line["at_risk"]:
            out.append("at risk")
        if self.line["route"] == "needs-replacement":
            out.append("needs a replacement")
        return out

    def tokens(self) -> dict:
        d, r = self.data, self.line
        p = self.purchase or {}
        return {"refs": self.e["refs"], "mpn": r["mpn"], "lcsc": r["lcsc"] or "none", "role": r["role"],
                "need": fmt(r["need"]), "spares": fmt(r["spares"]), "buy": fmt(r["buy_qty"]),
                "held": fmt(r["held"]), "to_buy": fmt(_int(p.get("buy_qty")) if p else 0),
                "jlc_stock": fmt(r["jlc_stock"]), "dk_stock": dk_text(r),
                "jlc_price": usd(r["jlc_unit_price"]), "dk_price": usd(r["dk_unit_price"]),
                "lead_weeks": "unknown" if r["lead_weeks"] is None else str(r["lead_weeks"]),
                "lifecycle": r["lifecycle"] or "unknown", "risk": r["risk"] or "none",
                "candidates": "; ".join(r["candidate_list"]) or "none", "db": d.db, "boards": str(d.boards),
                "snapshot": d.name, "dk_window": d.dk_window(), "route": r["route_label"],
                "ext": p.get("ext_price", "") or "-"}

    def text(self, field: str, default: str = "") -> str:
        """An entry field with its {token}s filled from the route line (an unknown token stops the build)."""
        raw = self.e.get(field, default)
        return "" if raw is None else self.text_of(raw, field)

    def text_of(self, raw, field: str = "text") -> str:
        toks = self.tokens()
        names = [f for _, f, _, _ in string.Formatter().parse(str(raw)) if f]
        miss = [f for f in names if f not in toks]
        if miss:
            raise ActionsError(f"actions.yaml entry {self.e['key']!r}, {field}: unknown token(s) "
                               f"{', '.join('{' + m + '}' for m in miss)}; known: {', '.join(sorted(toks))}")
        return " ".join(str(raw).format_map(toks).split())


def match(entries: list[dict], data: Data) -> tuple[list[Item], list[str], list[str]]:
    """(items in actions.yaml order for the entries that cover a line needing words, errors, warnings)."""
    all_items = [Item(0, e, data) for e in entries]
    errors, warnings = [], []
    for r in needs_words(data):
        if not any(it.line is r for it in all_items):
            why = r["route"] if r["route"] == "needs-replacement" else ("at risk" if r["at_risk"] else "buy now")
            errors.append(f"{r['refs']} ({r['mpn']}) is {why} and has no entry in actions.yaml "
                          f"(an entry with refs: {r['refs']})")
    items = []
    for it in all_items:
        if not it.covers_something:
            warnings.append(f"actions.yaml entry {it.e['key']!r} ({it.e['refs']}) covers no needs-replacement, "
                            f"at-risk or buy-now line in {data.routes_path.name}: drop it, or keep it for a later check")
            continue
        items.append(it)
    # most important first: decisions, then real supply risks, then the lines flagged only for a second source
    items = [it for _, it in sorted(((it.sort_key(i), it) for i, it in enumerate(items)), key=lambda p: p[0])]
    for n, it in enumerate(items, 1):
        it.n = n
    for it in items:   # every token must resolve
        for f in ("title", "issue", "known", "why", "ways", "closes", "decision", "followup_title", "map_note"):
            try:
                it.text(f)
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
        raise SystemExit("error: actions.yaml does not cover the routes:\n  " + "\n  ".join(errors) +
                         "\nAdd an entry to analysis/14_parts_availability/actions.yaml for each line above "
                         "(see the header of that file and MANUAL.md).")
    return items
