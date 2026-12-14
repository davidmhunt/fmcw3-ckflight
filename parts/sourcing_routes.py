#!/usr/bin/env python3
"""Sourcing route of every BOM line of a board: JLC stock, global sourcing or a replacement (par-21).

usage: parts/sourcing_routes.py [--project kicad] [--targets NAME] [--boards N] [--live]
                                [--offline | --refresh] [--parts parts/final_parts.csv]
                                [--inventory parts/inventory.csv] [--spares parts/spares.csv]
                                [--watch parts/watch.csv] [--out parts/out/routes.csv] [--check]

Reads parts/final_parts.csv (the fitted rows of the project's board that name a purchasable part:
`kicad` is the 2-RX, the 1-RX is shelved and not run; mechanical rows (RF vias, pads, holes, the
printed coupler) have no route and are left out),the JLC parts database (local, by LCSC number), the DigiKey answers
cached under parts/cache/digikey/ (by MPN; --live also asks DigiKey, with the keys in .env, for
every line the cache has no answer for, and caches the answer), parts/inventory.csv (held in the JLC parts
library) and parts/spares.csv. Writes parts/out/routes.csv, one row per fitted line.

Quantities (never a default spare count):
  need     refs per board x boards (`board_quantity` of the target set, or --boards)
  spares   from parts/spares.csv, row (board, mpn); a line with no row has no spares
  buy_qty  need + spares: the quantity the rules below compare stock against

Route, first rule that holds:
  digikey-direct       the line is hand-soldered (final_parts.csv route `hand-solder`: the SMAs):
                       bought from DigiKey by the user, whatever the stock
  jlc-stock            JLC stock (database stock plus what is held in the JLC parts library) is at
                       or above need + spares
  global-sourcing      otherwise the hand-kept global-sourcing stock (parts/global_stock.csv, by MPN,
                       newest row) or else DigiKey stock is at or above need + spares: ordered
                       through JLC global sourcing. A global_stock.csv row is one sighting by a
                       person; it carries its date and who, the note repeats them, and a row older
                       than the stock check (the JLC database date) is shown with its age in days.
                       Sources are compared one at a time, never summed
  needs-replacement    otherwise: neither source has the build; the candidates are the substitute
                       rows of parts/watch.csv for the same refs, with their drop_in verdict. A
                       line with no DigiKey answer in the cache is also here, and says so in `note`

`at_risk` is "at risk" whatever the route when the lifecycle is not Active (DigiKey: not for new
designs or obsolete) or when DigiKey stock is known and under twice the need; `risk` says which.
Every line is asked (cache first, then live with --live). A line with no DigiKey answer (an offline
run with an empty cache, or no matching part) is not flagged for stock, only for lifecycle; the
`dk_checked` column is blank for it and the report says "not asked", never "none".

Stock numbers carry their date: `jlc_db_date` is the file date of the JLC database and `dk_checked`
the time of the cached DigiKey answer (a daily JLC snapshot can lag the live site).

Purchase list (step 4): after the routes, writes parts/out/purchase_list.csv (the lines to buy:
buy_qty less what parts/inventory.csv holds; unit and extended price; a `buy now` mark) and
regenerates the table between the purchase-list markers of docs/par-03-choices.md.
`--purchase-only` does just that from the existing routes.csv, offline and without a stock check.

API: need_qty, buy_qty, route_for(...), risk_for(...), load_spares(path), check_spares(rows, parts),
     candidates(row, watch), evaluate(row, boards, spares, jlc, dk, inv, watch) -> dict.
Nothing here writes under kicad/ and nothing logs in, quotes or orders: it reads stock data only.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))

import final_parts as fp  # noqa: E402

SPARES = HERE / "spares.csv"
WATCH = HERE / "watch.csv"
GLOBAL_STOCK = HERE / "global_stock.csv"
SPARES_COLS = ["board", "mpn", "spares", "source"]
ROUTES = ("jlc-stock", "global-sourcing", "needs-replacement", "digikey-direct")
THIN_FACTOR = 5           # JLC stock under this many times buy_qty: DigiKey is asked live too
RISK_FACTOR = 2          # DigiKey stock under this many times the need is at risk
COLS = ["board", "refs", "role", "mpn", "lcsc", "per_board", "boards", "need", "spares", "buy_qty",
        "jlc_stock", "held", "jlc_library", "jlc_unit_price", "jlc_db_date",
        "global_stock", "global_date", "global_who",
        "dk_stock", "dk_unit_price", "dk_pn", "lifecycle", "lead_weeks", "dk_checked",
        "route", "at_risk", "risk", "candidates", "note"]


# ---------------------------------------------------------------- rules

def need_qty(per_board: int, boards: int) -> int:
    return per_board * boards


def buy_qty(per_board: int, boards: int, spares: int) -> int:
    return need_qty(per_board, boards) + spares


def route_for(hand_soldered: bool, jlc_stock: int, dk_stock, buy: int, global_stock: int = 0) -> str:
    """The route of one line. `jlc_stock` counts what JLC holds for the user; `global_stock` is
    the hand-kept global-sourcing stock (parts/global_stock.csv); `dk_stock` is None when DigiKey
    has no answer (then it cannot cover the line). Each source is compared alone, never summed."""
    if hand_soldered:
        return "digikey-direct"
    if jlc_stock >= buy:
        return "jlc-stock"
    if global_stock >= buy:
        return "global-sourcing"
    if dk_stock is not None and dk_stock >= buy:
        return "global-sourcing"
    return "needs-replacement"


def risk_for(lifecycle: str, dk_stock, need: int) -> str:
    """'' when the line is not at risk, else why: lifecycle other than Active, or DigiKey stock
    known and under RISK_FACTOR x need."""
    why = []
    if lifecycle and lifecycle != "Active":
        why.append({"NFND": "not for new designs"}.get(lifecycle, lifecycle.lower()))
    if dk_stock is not None and dk_stock < RISK_FACTOR * need:
        why.append(f"DigiKey stock {dk_stock} under {RISK_FACTOR} x need {need}")
    return "; ".join(why)


# ---------------------------------------------------------------- inputs

def load_global_stock(path: Path = GLOBAL_STOCK) -> dict[str, dict]:
    """parts/global_stock.csv -> {mpn: newest row}. Lines starting # are comments."""
    p = Path(path)
    if not p.is_file():
        return {}
    with p.open(newline="") as fh:
        lines = [ln for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]
    out: dict[str, dict] = {}
    for r in csv.DictReader(lines):
        r = {k: (v or "").strip() for k, v in r.items()}
        r["stock"] = int(r["stock"])
        if r["mpn"] not in out or r["date"] >= out[r["mpn"]]["date"]:
            out[r["mpn"]] = r
    return out


def check_global_stock(path: Path = GLOBAL_STOCK) -> list[str]:
    """Problems of global_stock.csv: a bad date or stock, or a row with no who or where."""
    p = Path(path)
    if not p.is_file():
        return []
    with p.open(newline="") as fh:
        lines = [ln for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]
    problems = []
    for i, r in enumerate(csv.DictReader(lines), start=1):
        where = f"global_stock.csv row {i} ({r.get('mpn')})"
        try:
            dt.date.fromisoformat((r.get("date") or "").strip())
        except ValueError:
            problems.append(f"{where}: date {r.get('date')!r} is not YYYY-MM-DD")
        try:
            if int(r.get("stock", "")) < 0:
                raise ValueError
        except ValueError:
            problems.append(f"{where}: stock {r.get('stock')!r} is not a whole number")
        for c in ("mpn", "where_seen", "who"):
            if not (r.get(c) or "").strip():
                problems.append(f"{where}: no {c}")
    return problems


def global_age_days(row_date: str, check_date: str):
    """Days the row is older than the stock check (JLC database date); None when either is
    missing or malformed, 0 or negative when the row is not older."""
    try:
        return (dt.date.fromisoformat(check_date) - dt.date.fromisoformat(row_date)).days
    except ValueError:
        return None


def load_spares(path: Path = SPARES) -> dict[tuple[str, str], int]:
    with Path(path).open(newline="") as fh:
        return {(r["board"], r["mpn"].strip()): int(r["spares"]) for r in csv.DictReader(fh)}


def check_spares(rows: list[dict], parts: list[dict]) -> list[str]:
    """Problems of spares.csv: a malformed row, a duplicate (board, mpn), or a row naming an MPN
    that no fitted line of that board has (a stale row would hide a spare count)."""
    problems: list[str] = []
    seen: set[tuple[str, str]] = set()
    have = {(r["board"], r["chosen_mpn"].strip()) for r in parts if r["fitted"] == "yes"}
    for i, r in enumerate(rows, start=2):
        where = f"spares.csv line {i} ({r.get('board')} {r.get('mpn')})"
        if r.get("board") not in fp.BOARDS:
            problems.append(f"{where}: board is not one of {sorted(fp.BOARDS)}")
        try:
            if int(r.get("spares", "")) < 0:
                raise ValueError
        except ValueError:
            problems.append(f"{where}: spares {r.get('spares')!r} is not a whole number")
        if not (r.get("source") or "").strip():
            problems.append(f"{where}: no source for the count")
        key = (r.get("board"), (r.get("mpn") or "").strip())
        if key in seen:
            problems.append(f"{where}: duplicate row")
        seen.add(key)
        if key not in have:
            problems.append(f"{where}: no fitted line of that board has this MPN")
    return problems


def clean_mpn(text: str) -> str:
    """'CL05B104KO5NNNC (100n)' -> 'CL05B104KO5NNNC'; a text naming no part ('(part named by...)') -> ''."""
    t = re.sub(r"\s*\(.*\)\s*$", "", text or "").strip()
    return t if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9#./+\-]*", t) and not t.lower().startswith("10 nf") else ""


def candidates(row: dict, watch: list[dict]) -> str:
    """Other parts of parts/watch.csv for the same refs as `row` (the original part and the
    substitutes; the part the line already has is left out), `mpn [drop_in] JLC n DigiKey m; ...`.
    The stocks come from the watch run (parts/out/watch.csv) when the row carries them."""
    refs = set(fp.split_refs(row["refs"]))
    own = row["chosen_mpn"].strip()
    out = []
    for w in watch:
        if w["mpn"] == own or w["role"] not in ("self", "substitute"):
            continue
        if refs & {x.strip() for x in w["refdes"].split(";")}:
            stock = (f" JLC {w['jlc_stock'] or 0} DigiKey {w['dk_stock'] or 0}"
                     if "jlc_stock" in w else "")
            out.append(f"{w['mpn']} [{w['drop_in']}]{stock}")
    return "; ".join(out)


# ---------------------------------------------------------------- one line

def evaluate(row: dict, boards: int, spares: dict, jlc, dk, inv: dict, watch: list[dict],
             jlc_db_date: str = "", glob: dict | None = None) -> dict:
    """One fitted final_parts row -> a routes.csv record.

    `jlc(lcsc) -> {'stock','library','price'} | None`; `dk(mpn_or_pn, need) -> dict | None`
    (keys stock, unit_price, pn, lifecycle, lead_weeks, checked; None when not answered);
    `inv` {lcsc: qty held in the JLC library}, or `held_lookup(...)`; `spares` {(board, mpn): n}."""
    refs = fp.split_refs(row["refs"])
    mpn = row["chosen_mpn"].strip()
    lcsc = row["lcsc"].strip()
    n_spare = spares.get((row["board"], mpn), 0)
    need, buy = need_qty(len(refs), boards), buy_qty(len(refs), boards, n_spare)
    j = jlc(lcsc) if lcsc else None
    held = inv(lcsc, mpn) if callable(inv) else (inv.get(lcsc, 0) if lcsc else 0)
    jstock = (j["stock"] if j else 0) + held
    out = dict.fromkeys(COLS, "")
    out.update(board=row["board"], refs=row["refs"], role=row["role"], mpn=mpn, lcsc=lcsc,
               per_board=len(refs), boards=boards, need=need, spares=n_spare, buy_qty=buy,
               jlc_stock=jstock, held=held or "", jlc_library=j["library"] if j else "",
               jlc_unit_price="" if not j or j.get("price") is None else j["price"],
               jlc_db_date=jlc_db_date)
    hand = row["route"] == "hand-solder"
    term = clean_mpn(mpn) or row["digikey_pn"].strip()
    d = dk(term, buy) if term else None
    if d:
        out.update(dk_stock="" if d["stock"] is None else d["stock"], dk_unit_price="" if d.get("unit_price") is None else d["unit_price"],
                   dk_pn=d.get("pn", ""), lifecycle=d.get("lifecycle", ""),
                   lead_weeks=d.get("lead_weeks", ""), dk_checked=d.get("checked", ""))
    dstock = d["stock"] if d else None
    if d and dstock is None:
        out["note"] = "not listed at DigiKey"
    g = (glob or {}).get(mpn)
    gnote = ""
    if g:
        out.update(global_stock=g["stock"], global_date=g["date"], global_who=g["who"])
        gnote = f"global-sourcing stock {g['stock']} seen {g['date']} by {g['who']} ({g['where_seen']})"
        age = global_age_days(g["date"], jlc_db_date)
        if age is not None and age > 0:
            gnote += f", {age} day{'s' if age != 1 else ''} older than the stock check"
    out["route"] = route_for(hand, jstock, dstock, buy, g["stock"] if g else 0)
    out["risk"] = risk_for(out["lifecycle"], dstock, need)
    out["at_risk"] = "at risk" if out["risk"] else ""
    notes = [out["note"]] if out["note"] else []
    if gnote and out["route"] != "jlc-stock":
        notes.append(gnote)
    if not lcsc:
        notes.append("not in the JLC library (no LCSC number)")
    elif j is None:
        notes.append("LCSC number not in the JLC database")
    if not term and not lcsc:
        notes.append("part not named yet in final_parts.csv")
    elif not term:
        notes.append("no manufacturer part number to ask DigiKey for (DigiKey not asked)")
    elif d is None and out["route"] in ("needs-replacement", "digikey-direct"):
        notes.append("no DigiKey answer cached")
    if out["route"] == "needs-replacement":
        out["candidates"] = candidates(row, watch) or ""
        if not out["candidates"]:
            notes.append("no candidate in parts/watch.csv")
    out["note"] = "; ".join(notes)
    return out


def held_lookup(inventory: list[dict]):
    """`held(lcsc, mpn)`: what parts/inventory.csv holds or has on order for a line. A row counts
    when its LCSC number is the line's, or its MPN is the line's (global-sourcing parts have no
    LCSC number in final_parts.csv, or one JLC assigned at order time). Each row counts once."""
    def held(lcsc: str, mpn: str) -> int:
        m = clean_mpn(mpn) or mpn
        return sum(int(r["qty"]) for r in inventory
                   if (lcsc and r.get("lcsc", "").strip() == lcsc)
                   or (m and (clean_mpn(r.get("mpn", "")) or r.get("mpn", "").strip()) == m))
    return held


def sort_key(rec: dict):
    return (ROUTES.index(rec["route"]), rec["at_risk"] == "", rec["refs"])


# ---------------------------------------------------------------- lookups

def dk_lookup(cdk_cache, cdk_live=None, cache_dir=None):
    """`look(term, need, live=False)`: the cached DigiKey answer for an MPN or DigiKey number, else
    (when `live` and `cdk_live` is given) a live one, cached for the next run."""
    import check_digikey as dkm

    def one(cdk, term, need):
        group = {"class": "mpn", "refs": ["X"], "MPN": term, "DigiKey PN": "", "Value": term,
                 "Footprint": "", "LCSC": "", "qty": 1}
        try:
            res = dkm.check_group(cdk, group, need)
        except RuntimeError:        # OfflineMiss and DigiKeyError: no answer
            return None
        return res

    def look(term, need, live=False):
        res = one(cdk_cache, term, need)
        if res is None and live and cdk_live is not None:
            res = one(cdk_live, term, need)
        if res is None:
            return None
        # None: DigiKey was asked and lists no such part (a stock of 0 is a listed part with none)
        stock = int(res["dk_stock"] or 0) if res["dk_match"] == "exact" else None
        path = (cache_dir or Path(cdk_cache.cache)) / (hashlib.sha1(f"{term}|10".encode()).hexdigest() + ".json")
        checked = (dt.datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="minutes")
                   if path.is_file() else "")
        return {"stock": stock, "unit_price": res["dk_unit_price"], "pn": res["dk_pn"],
                "lifecycle": res["dk_lifecycle"],
                "lead_weeks": res["dk_lead_weeks"], "checked": checked}
    return look


def jlc_lookup(db):
    import check_jlc as jl

    def look(lcsc):
        recs = db.by_lcsc(lcsc)
        if not recs:
            return None
        r = recs[0]
        return {"stock": r["stock"], "library": r["library"],
                "price": jl.price_at(r["breaks"], 1)}
    return look


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- purchase list

PURCHASE = HERE / "out" / "purchase_list.csv"
CHOICES_DOC = ROOT / "docs" / "par-03-choices.md"
DOC_START, DOC_END = "<!-- purchase-list:start (generated by parts/sourcing_routes.py) -->", "<!-- purchase-list:end -->"
PCOLS = ["board", "refs", "role", "mpn", "lcsc", "boards", "need", "spares", "held", "buy_qty",
         "route", "source", "jlc_db_stock", "dk_stock", "unit_price", "ext_price", "buy_now",
         "at_risk", "jlc_db_date", "dk_checked", "note"]
SOURCES = {"jlc-stock": "JLC parts library, with the assembly order",
           "global-sourcing": "JLC global sourcing",
           "digikey-direct": "DigiKey, bought by the user",
           "needs-replacement": "none: needs a replacement"}


def _num(text):
    return None if text in ("", None) else float(text)


def purchase_row(r: dict) -> dict | None:
    """One routes.csv record -> a purchase_list.csv record, or None when the line is already
    bought in full (held in the JLC library >= need + spares).

    to buy   buy_qty - held (what parts/inventory.csv says is bought is left out)
    unit     the JLC price at quantity 1 for jlc-stock; the DigiKey price for global-sourcing and
             digikey-direct (what the user pays at the source); none for needs-replacement
    buy now  global-sourcing lines, and a jlc-stock line where JLC is the only source (DigiKey
             stock none or unknown) and its stock is under THIN_FACTOR x buy_qty (need + spares)"""
    held = int(r["held"] or 0)
    to_buy = int(r["buy_qty"]) - held
    if to_buy <= 0:
        return None
    jdb = int(r["jlc_stock"]) - held
    dks = _num(r["dk_stock"])
    unit = {"jlc-stock": _num(r["jlc_unit_price"]), "global-sourcing": _num(r["dk_unit_price"]),
            "digikey-direct": _num(r["dk_unit_price"])}.get(r["route"])
    now = r["route"] == "global-sourcing" or (
        r["route"] == "jlc-stock" and not dks and int(r["jlc_stock"]) < THIN_FACTOR * int(r["buy_qty"]))
    return {"board": r["board"], "refs": r["refs"], "role": r["role"], "mpn": r["mpn"], "lcsc": r["lcsc"],
            "boards": r["boards"], "need": r["need"], "spares": r["spares"], "held": held or "",
            "buy_qty": to_buy, "route": r["route"], "source": SOURCES[r["route"]],
            "jlc_db_stock": jdb, "dk_stock": r["dk_stock"],
            "unit_price": "" if unit is None else f"{unit:g}",
            "ext_price": "" if unit is None else f"{unit * to_buy:.2f}",
            "buy_now": "buy now" if now else "", "at_risk": r["at_risk"],
            "jlc_db_date": r["jlc_db_date"], "dk_checked": r["dk_checked"], "note": r["note"]}


def purchase_list(routes: list[dict]) -> list[dict]:
    rows = [p for p in (purchase_row(r) for r in routes) if p]
    rows.sort(key=lambda p: (p["buy_now"] == "", ROUTES.index(p["route"]), p["refs"]))
    return rows


def totals(rows: list[dict]) -> dict[str, dict]:
    """Per route: lines, units to buy, extended price, and the lines with no price."""
    out = {k: {"lines": 0, "units": 0, "price": 0.0, "unpriced": 0} for k in ROUTES}
    for p in rows:
        t = out[p["route"]]
        t["lines"] += 1
        t["units"] += int(p["buy_qty"])
        if p["ext_price"] == "":
            t["unpriced"] += 1
        else:
            t["price"] += float(p["ext_price"])
    return out


def write_purchase(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=PCOLS)
        w.writeheader()
        w.writerows(rows)


def _refs_short(refs: str) -> str:
    items = [x.strip() for x in refs.split(";")]
    return refs.replace(";", ",") if len(items) <= 4 else f"{', '.join(items[:3])} ... ({len(items)})"


def render_doc(rows: list[dict], routes: list[dict]) -> str:
    """The markdown block of docs/par-03-choices.md, from the purchase rows and the routes."""
    checked = sorted({r["dk_checked"] for r in routes if r["dk_checked"]})
    dbdate = routes[0]["jlc_db_date"] if routes else ""
    boards = routes[0]["boards"] if routes else ""
    when = (f"JLC parts database of {dbdate}; DigiKey answers of {checked[0].replace('T', ' ')} to "
            f"{checked[-1].replace('T', ' ')}" if checked else f"JLC parts database of {dbdate}")
    L = [DOC_START, "",
         f"Purchase list for the 2-RX, {boards} boards, from the stock check ({when}). Generated by "
         "`./run parts/sourcing_routes.py --purchase-only` from `parts/out/routes.csv` into "
         "`parts/out/purchase_list.csv`; do not edit by hand. Spares are the user's, in "
         "`parts/spares.csv`; what is already bought is `parts/inventory.csv` (lines bought in full are "
         "left out). Unit prices: JLC at quantity 1 for JLC lines, DigiKey at the quantity asked for the "
         "others. **buy now**: global-sourcing lines, and JLC-stock lines where JLC is the only source "
         f"and its stock is under {THIN_FACTOR} x need + spares.", "",
         "| Buy now | Refs | Part (LCSC) | Boards | Need | Spares | Held | To buy | Route and source "
         "| Stock JLC / DigiKey | Unit USD | Ext USD | Risk |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in rows:
        part = p["mpn"] + (f" ({p['lcsc']})" if p["lcsc"] else "")
        dks = p["dk_stock"] if p["dk_stock"] != "" else "n/a"
        L.append(f"| {'**buy now**' if p['buy_now'] else ''} | {_refs_short(p['refs'])} | {part} | "
                 f"{p['boards']} | {p['need']} | {p['spares']} | {p['held']} | {p['buy_qty']} | "
                 f"{p['route']}: {p['source']} | {p['jlc_db_stock']} / {dks} | {p['unit_price']} | "
                 f"{p['ext_price']} | {p['at_risk']} |")
    L += ["", "| Route | Lines | Units to buy | Extended USD | Lines without a price |", "|---|---|---|---|---|"]
    t = totals(rows)
    for k in ROUTES:
        L.append(f"| {k} | {t[k]['lines']} | {t[k]['units']} | {t[k]['price']:.2f} | {t[k]['unpriced']} |")
    L.append(f"| all | {sum(v['lines'] for v in t.values())} | {sum(v['units'] for v in t.values())} | "
             f"{sum(v['price'] for v in t.values()):.2f} | {sum(v['unpriced'] for v in t.values())} |")
    left = [r for r in routes if purchase_row(r) is None]
    L += ["", "- Already bought in full, left out (`parts/inventory.csv`): "
          + ("; ".join(f"{r['mpn']} {r['refs']} (held {r['held']} for {r['buy_qty']})" for r in left) or "none")
          + ".",
          "- Needs a replacement, nothing to buy until the user decides: "
          + ("; ".join(f"{r['mpn']} {r['refs']}" for r in routes if r["route"] == "needs-replacement") or "none")
          + ".",
          "- Everything with route jlc-stock and no buy-now mark is bought with the assembly order.",
          "", DOC_END]
    return "\n".join(L)


def update_doc(path: Path, block: str) -> None:
    text = path.read_text()
    a, b = text.find(DOC_START), text.find(DOC_END)
    if a < 0 or b < 0:
        raise SystemExit(f"error: {path} has no purchase-list markers")
    path.write_text(text[:a] + block + text[b + len(DOC_END):])


# ---------------------------------------------------------------- order pack

# Every line the user has to buy before the assembly order, one file per place it is bought:
#   jlc_global_sourcing.csv   route global-sourcing: JLC does not stock enough; JLC buys it from a
#                             distributor (upload under Parts Manager > Global Sourcing)
#   jlc_prebuy.csv            route jlc-stock but JLC's own stock is low (under THIN_FACTOR x what
#                             is bought): buy it into the JLC parts library now, by LCSC number
#   digikey.csv               route digikey-direct: bought from DigiKey by the user (hand-soldered)
# needs-replacement lines cannot be ordered: they are listed in order_summary.md as blockers.
# Everything else (jlc-stock with ample stock) is bought with the assembly order.

ORDERS = ("jlc_global_sourcing", "jlc_prebuy", "digikey")
ORDER_COLS = {
    "jlc_global_sourcing": ["Quantity", "Manufacturer Part Number", "Manufacturer", "Description",
                            "Designator", "Digi-Key Part Number"],
    "jlc_prebuy": ["LCSC Part Number", "Quantity", "Manufacturer Part Number", "Manufacturer",
                   "Description", "Designator"],
    "digikey": ["Digi-Key Part Number", "Manufacturer Part Number", "Quantity", "Customer Reference"],
}
ORDER_TITLES = {"jlc_global_sourcing": "JLC global sourcing (JLC does not stock enough)",
                "jlc_prebuy": f"JLC parts library pre-buy (JLC stock under {THIN_FACTOR} x the quantity)",
                "digikey": "DigiKey, bought by the user (hand-soldered)"}


def order_for(p: dict) -> str | None:
    """The order file a purchase-list row goes in, or None (bought with the assembly order, or not
    orderable). jlc_db_stock is JLC's own stock, what the user holds left out."""
    if p["route"] == "global-sourcing":
        return "jlc_global_sourcing"
    if p["route"] == "digikey-direct":
        return "digikey"
    if p["route"] == "jlc-stock" and int(p["jlc_db_stock"]) < THIN_FACTOR * int(p["buy_qty"]):
        return "jlc_prebuy"
    return None


def order_pack(rows: list[dict], manufacturers: dict | None = None) -> dict[str, list[dict]]:
    """Purchase-list rows -> {order: [file rows]}. `manufacturers` maps (board, refs) to the
    manufacturer in final_parts.csv (JLC global sourcing asks for it)."""
    mf = manufacturers or {}
    pack: dict[str, list[dict]] = {k: [] for k in ORDERS}
    for p in rows:
        o = order_for(p)
        if o is None:
            continue
        refs = p["refs"].replace(";", ",")
        mfr = mf.get((p["board"], p["refs"]), "")
        mpn = clean_mpn(p["mpn"]) or p["mpn"]
        if o == "jlc_global_sourcing":
            rec = {"Quantity": p["buy_qty"], "Manufacturer Part Number": mpn, "Manufacturer": mfr,
                   "Description": p["role"], "Designator": refs, "Digi-Key Part Number": p.get("dk_pn", "")}
        elif o == "jlc_prebuy":
            rec = {"LCSC Part Number": p["lcsc"], "Quantity": p["buy_qty"],
                   "Manufacturer Part Number": mpn, "Manufacturer": mfr, "Description": p["role"],
                   "Designator": refs}
        else:
            rec = {"Digi-Key Part Number": p.get("dk_pn", ""), "Manufacturer Part Number": mpn,
                   "Quantity": p["buy_qty"], "Customer Reference": refs}
        pack[o].append(rec)
    return pack


def check_order_pack(routes: list[dict], pack: dict[str, list[dict]]) -> list[str]:
    """Problems of an order pack against the routes it came from (empty: the pack is complete):
    every line to buy that belongs in an order is in exactly that order with need + spares - held;
    each file row has what its site needs (MPN and manufacturer; LCSC number; a part number);
    a global-sourcing quantity does not exceed the DigiKey stock; no ref is in two rows."""
    problems: list[str] = []
    by_refs = {r["refs"].replace(";", ","): r for r in routes}
    want = {}
    for p in purchase_list(routes):  # the same rule as order_pack, recomputed from the routes
        o = order_for(p)
        if o:
            want[(o, p["refs"].replace(";", ","))] = int(p["buy_qty"])
    got = {}
    refs_seen: list[str] = []
    for o, recs in pack.items():
        for rec in recs:
            key = rec.get("Designator") or rec.get("Customer Reference")
            got[(o, key)] = int(rec["Quantity"])
            refs_seen += key.split(",")
            if o == "jlc_global_sourcing" and not (rec["Manufacturer Part Number"] and rec["Manufacturer"]):
                problems.append(f"{o} {key}: no manufacturer part number or manufacturer")
            if o == "jlc_prebuy" and not rec["LCSC Part Number"]:
                problems.append(f"{o} {key}: no LCSC number")
            if o == "digikey" and not (rec["Digi-Key Part Number"] or rec["Manufacturer Part Number"]):
                problems.append(f"{o} {key}: no part number")
            r = by_refs.get(key)
            if o == "jlc_global_sourcing" and r and r["dk_stock"] != "" and int(rec["Quantity"]) > int(r["dk_stock"]) \
                    and int(rec["Quantity"]) > int(r.get("global_stock") or 0):
                # the route stands on one source alone: DigiKey or the hand-kept global stock (par-22)
                problems.append(f"{o} {key}: quantity {rec['Quantity']} over DigiKey stock {r['dk_stock']}"
                                + (f" and global-sourcing stock {r['global_stock']}" if r.get("global_stock") else ""))
    for k in sorted(set(want) | set(got)):
        if k not in got:
            problems.append(f"{k[0]} {k[1]}: missing (should buy {want[k]})")
        elif k not in want:
            problems.append(f"{k[0]} {k[1]}: not a line to buy in that order")
        elif got[k] != want[k]:
            problems.append(f"{k[0]} {k[1]}: quantity {got[k]}, should be {want[k]}")
    dup = sorted({x for x in refs_seen if refs_seen.count(x) > 1})
    if dup:
        problems.append(f"refs in more than one order row: {', '.join(dup)}")
    return problems


def render_order_summary(routes: list[dict], rows: list[dict], pack: dict, problems: list[str],
                         command: str) -> str:
    checked = sorted({r["dk_checked"] for r in routes if r["dk_checked"]})
    boards = routes[0]["boards"] if routes else ""
    dbdate = routes[0]["jlc_db_date"] if routes else ""
    byref = {p["refs"].replace(";", ","): p for p in rows}
    L = [f"# Order pack: 2-RX, {boards} boards", "",
         f"Generated by `{command}` on {dt.date.today().isoformat()}. JLC parts database of {dbdate}"
         + (f"; DigiKey answers of {checked[0]} to {checked[-1]}" if checked else "")
         + ". Quantities are refs per board x boards + `parts/spares.csv` - `parts/inventory.csv`. "
         "The JLC database is a daily snapshot: check each JLC line on the JLC site before ordering.", ""]
    for o in ORDERS:
        recs = pack[o]
        L += [f"## {ORDER_TITLES[o]}: `{o}.csv`", ""]
        if not recs:
            L += ["Nothing to buy.", ""]
            continue
        L += ["| Refs | Part | LCSC | Qty | Need | Spares | Held | JLC / DigiKey stock | Unit USD | Ext USD | Risk |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        total = 0.0
        for rec in recs:
            p = byref[rec.get("Designator") or rec["Customer Reference"]]
            total += float(p["ext_price"] or 0)
            L.append(f"| {_refs_short(p['refs'])} | {p['mpn']} | {p['lcsc']} | {p['buy_qty']} | {p['need']} | "
                     f"{p['spares']} | {p['held']} | {p['jlc_db_stock']} / {p['dk_stock'] or 'n/a'} | "
                     f"{p['unit_price']} | {p['ext_price']} | {p['at_risk']} |")
        L += ["", f"Total about {total:.2f} USD at the listed unit prices (before JLC fees and shipping).", ""]
    blockers = [r for r in routes if r["route"] == "needs-replacement"]
    L += ["## Cannot be ordered (needs a replacement)", ""]
    L += [f"- {r['mpn']} {r['refs']}: JLC {r['jlc_stock']}, DigiKey {r['dk_stock'] or 'n/a'}; "
          f"candidates: {r['candidates'] or 'none'}" for r in blockers] or ["None."]
    held = [r for r in routes if purchase_row(r) is None]
    L += ["", "## Already held in full (`parts/inventory.csv`)", ""]
    L += [f"- {r['mpn']} {r['refs']}: held {r['held']} for {r['buy_qty']}" for r in held] or ["None."]
    rest = sum(1 for p in rows if order_for(p) is None and p["route"] == "jlc-stock")
    L += ["", f"## Bought with the assembly order", "",
          f"{rest} JLC-stock lines with stock of at least {THIN_FACTOR} x need + spares.", "",
          "## Check", ""]
    L += [f"- PROBLEM: {x}" for x in problems] or ["Every line to buy is in its order file with need + spares - held; no ref twice."]
    return "\n".join(L) + "\n"


def manufacturers(parts_path: Path = fp.PARTS) -> dict:
    return {(r["board"], r["refs"]): r.get("manufacturer", "") for r in fp.load_parts(parts_path)}


def new_dir(base: Path) -> Path:
    """base/<today>, or base/<today>-2, -3 ... when that exists: never overwritten."""
    day = dt.date.today().isoformat()
    d, n = base / day, 2
    while d.exists():
        d, n = base / f"{day}-{n}", n + 1
    return d


def write_order_pack(routes: list[dict], base: Path, command: str, parts_path: Path = fp.PARTS) -> tuple[Path, list[str]]:
    dk_pn = {r["refs"]: r["dk_pn"] for r in routes}
    rows = [dict(p, dk_pn=dk_pn.get(p["refs"], "")) for p in purchase_list(routes)]
    pack = order_pack(rows, manufacturers(parts_path))
    problems = check_order_pack(routes, pack)
    d = new_dir(base)
    d.mkdir(parents=True)
    for o in ORDERS:
        with (d / f"{o}.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=ORDER_COLS[o])
            w.writeheader()
            w.writerows(pack[o])
    (d / "order_summary.md").write_text(render_order_summary(routes, rows, pack, problems, command))
    return d, problems


def load_routes(path: Path) -> list[dict]:
    with Path(path).open(newline="") as fh:
        return list(csv.DictReader(fh))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    import bom
    bom.add_project_arg(ap)
    ap.add_argument("--targets", default="default", help="target set giving board_quantity")
    ap.add_argument("--boards", type=int, default=None, help="override board_quantity")
    ap.add_argument("--parts", type=Path, default=fp.PARTS)
    ap.add_argument("--inventory", type=Path, default=fp.INVENTORY)
    ap.add_argument("--spares", type=Path, default=SPARES)
    ap.add_argument("--global-stock", type=Path, default=GLOBAL_STOCK, dest="global_stock",
                    help="hand-kept global-sourcing stock (default parts/global_stock.csv)")
    ap.add_argument("--watch", type=Path, default=WATCH)
    ap.add_argument("--out", type=Path, default=None, help="default: <project>/parts/out/routes.csv")
    ap.add_argument("--cache", type=Path, default=None, help="JLCPCB database cache directory")
    ap.add_argument("--live", action="store_true",
                    help="ask DigiKey (keys in .env) for the lines JLC cannot cover and cache the answer")
    ap.add_argument("--check", action="store_true", help="validate the inputs only; write nothing")
    ap.add_argument("--purchase-only", action="store_true",
                    help="no stock check: rebuild the purchase list and its docs table from the routes file")
    ap.add_argument("--purchase", type=Path, default=None, help="default: <project>/parts/out/purchase_list.csv")
    ap.add_argument("--doc", type=Path, default=CHOICES_DOC, help="markdown file with the purchase-list markers")
    ap.add_argument("--orders", type=Path, default=None,
                    help="order pack folder (default: <project>/parts/out/orders; a dated subfolder per run)")
    ap.add_argument("--no-orders", action="store_true", help="do not write the order pack")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--refresh", action="store_true", help="download the JLCPCB database again")
    g.add_argument("--offline", action="store_true", help="caches only; never touch the network")
    a = ap.parse_args(argv)

    proj = bom.project_from(a)
    if a.purchase_only:
        routes = load_routes(a.out or proj.parts_out / "routes.csv")
        rows = purchase_list(routes)
        write_purchase(a.purchase or proj.parts_out / "purchase_list.csv", rows)
        update_doc(a.doc, render_doc(rows, routes))
        t = totals(rows)
        print(f"{len(rows)} lines to buy, {sum(1 for p in rows if p['buy_now'])} marked buy now")
        for k in ROUTES:
            print(f"  {k:17} {t[k]['lines']:>3} lines {t[k]['units']:>5} units {t[k]['price']:>9.2f} USD")
        return _orders(a, proj, routes)
    board = next((b for b, d in fp.BOARDS.items() if d == proj.dir.name), None)
    if board is None:
        print(f"error: no board in final_parts.csv for {proj.dir.name}", file=sys.stderr)
        return 1
    parts = [r for r in fp.load_parts(a.parts)
             if r["board"] == board and r["fitted"] == "yes" and r["route"]]
    with a.spares.open(newline="") as fh:
        spare_rows = list(csv.DictReader(fh))
    problems = check_spares(spare_rows, fp.load_parts(a.parts)) + check_global_stock(a.global_stock)
    for p in problems:
        print(f"input: {p}", file=sys.stderr)
    if a.check:
        print(f"{len(parts)} fitted lines, {len(spare_rows)} spares rows: "
              f"{'inputs ok' if not problems else str(len(problems)) + ' problem(s)'}")
        return 1 if problems else 0
    if problems:
        return 1

    import check_digikey as dkm
    import check_jlc as jl
    boards = bom.board_count(a.targets, a.boards)
    try:
        db_path = jl.ensure_db(a.cache or jl.CACHE, a.offline, a.refresh)
    except jl.JlcError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    db_date = dt.date.fromtimestamp(db_path.stat().st_mtime).isoformat()
    cache = bom.CachedDigiKey(None)
    live = None
    if a.live and not a.offline:
        try:
            live = bom.CachedDigiKey(dkm.Client.from_env())
        except dkm.DigiKeyError as e:
            print(f"DigiKey keys not available, cached answers only: {e}", file=sys.stderr)
    look = dk_lookup(cache, live)
    jlc = jlc_lookup(jl.Db(db_path))
    inv = held_lookup(fp.load_inventory(a.inventory))
    spares = load_spares(a.spares)
    watch = _load_watch(a.watch, proj.parts_out / "watch.csv")
    glob = load_global_stock(a.global_stock)

    recs = []
    for r in parts:
        # every line gets a DigiKey answer (stock, lifecycle, lead time): cached, else live
        recs.append(evaluate(r, boards, spares, jlc,
                             lambda term, buy: look(term, buy, live=True), inv, watch, db_date, glob))
    recs.sort(key=sort_key)
    out = a.out or proj.parts_out / "routes.csv"
    write_csv(out, recs)

    c = Counter(r["route"] for r in recs)
    print(f"{board}: {len(recs)} lines, {boards} boards, JLC database {db_date}, "
          f"DigiKey {'live and cached' if live else 'cached answers'}")
    print("  " + ", ".join(f"{k} {c[k]}" for k in ROUTES) + f"; at risk {sum(bool(r['at_risk']) for r in recs)}")
    for r in recs:
        if r["route"] != "jlc-stock" or r["at_risk"]:
            print(f"  {r['route']:17} {r['refs'][:22]:22} {r['mpn'][:24]:24} buy {r['buy_qty']:>3} "
                  f"JLC {r['jlc_stock']!s:>5} DK {r['dk_stock']!s:>5} {r['at_risk']} {r['risk']}")
            if r["candidates"]:
                print(f"      candidates: {r['candidates'][:120]}")
    print(f"wrote {out}")
    rows = purchase_list(recs)
    write_purchase(a.purchase or proj.parts_out / "purchase_list.csv", rows)
    update_doc(a.doc, render_doc(rows, recs))
    print(f"purchase list: {len(rows)} lines, {sum(1 for p in rows if p['buy_now'])} buy now")
    return _orders(a, proj, [{k: str(v) for k, v in r.items()} for r in recs])


def _orders(a, proj, routes: list[dict]) -> int:
    """Writes the order pack (unless --no-orders); exit 1 when its check finds a problem."""
    if a.no_orders:
        return 0
    command = "./run parts/sourcing_routes.py " + " ".join(sys.argv[1:])
    d, problems = write_order_pack(routes, a.orders or proj.parts_out / "orders", command.strip(), a.parts)
    try:
        shown = d.relative_to(ROOT)
    except ValueError:
        shown = d
    print(f"order pack: {shown}/ ({', '.join(f'{o}.csv' for o in ORDERS)}, order_summary.md)")
    for p in problems:
        print(f"  order pack PROBLEM: {p}", file=sys.stderr)
    return 1 if problems else 0


def _load_watch(path: Path, results: Path | None = None) -> list[dict]:
    """The watch rows; with the watch run's results file, each row also carries jlc_stock and
    dk_stock (checked in the same window as the rest of the stock check)."""
    def rd(p):
        with Path(p).open(newline="") as fh:
            return [{k: (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(fh)]
    rows = rd(path)
    if results and Path(results).is_file():
        got = {(r["mpn"], r["refdes"]): r for r in rd(results)}
        for r in rows:
            g = got.get((r["mpn"], r["refdes"]))
            if g:
                r["jlc_stock"], r["dk_stock"] = g.get("jlc_stock", ""), g.get("dk_stock", "")
    return rows


if __name__ == "__main__":
    sys.exit(main())
