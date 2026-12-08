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
the lines JLC cannot cover or covers with under 5 x the buy quantity, and caches the answer), parts/inventory.csv (held in the JLC parts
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
  global-sourcing      otherwise DigiKey stock is at or above need + spares: ordered through JLC
                       global sourcing
  needs-replacement    otherwise: neither source has the build; the candidates are the substitute
                       rows of parts/watch.csv for the same refs, with their drop_in verdict. A
                       line with no DigiKey answer in the cache is also here, and says so in `note`

`at_risk` is "at risk" whatever the route when the lifecycle is not Active (DigiKey: not for new
designs or obsolete) or when DigiKey stock is known and under twice the need; `risk` says which.
A line DigiKey does not answer for (not cached) is not flagged for stock, only for lifecycle.

Stock numbers carry their date: `jlc_db_date` is the file date of the JLC database and `dk_checked`
the time of the cached DigiKey answer (a daily JLC snapshot can lag the live site).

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
SPARES_COLS = ["board", "mpn", "spares", "source"]
ROUTES = ("jlc-stock", "global-sourcing", "needs-replacement", "digikey-direct")
THIN_FACTOR = 5           # JLC stock under this many times buy_qty: DigiKey is asked live too
RISK_FACTOR = 2          # DigiKey stock under this many times the need is at risk
COLS = ["board", "refs", "role", "mpn", "lcsc", "per_board", "boards", "need", "spares", "buy_qty",
        "jlc_stock", "held", "jlc_library", "jlc_unit_price", "jlc_db_date",
        "dk_stock", "dk_unit_price", "dk_pn", "lifecycle", "lead_weeks", "dk_checked",
        "route", "at_risk", "risk", "candidates", "note"]


# ---------------------------------------------------------------- rules

def need_qty(per_board: int, boards: int) -> int:
    return per_board * boards


def buy_qty(per_board: int, boards: int, spares: int) -> int:
    return need_qty(per_board, boards) + spares


def route_for(hand_soldered: bool, jlc_stock: int, dk_stock, buy: int) -> str:
    """The route of one line. `jlc_stock` counts what JLC holds for the user; `dk_stock` is None
    when DigiKey has no answer (then it cannot cover the line)."""
    if hand_soldered:
        return "digikey-direct"
    if jlc_stock >= buy:
        return "jlc-stock"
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
             jlc_db_date: str = "") -> dict:
    """One fitted final_parts row -> a routes.csv record.

    `jlc(lcsc) -> {'stock','library','price'} | None`; `dk(mpn_or_pn, need) -> dict | None`
    (keys stock, unit_price, pn, lifecycle, lead_weeks, checked; None when not answered);
    `inv` {lcsc: qty held in the JLC library}; `spares` {(board, mpn): n}."""
    refs = fp.split_refs(row["refs"])
    mpn = row["chosen_mpn"].strip()
    lcsc = row["lcsc"].strip()
    n_spare = spares.get((row["board"], mpn), 0)
    need, buy = need_qty(len(refs), boards), buy_qty(len(refs), boards, n_spare)
    j = jlc(lcsc) if lcsc else None
    held = inv.get(lcsc, 0) if lcsc else 0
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
        out.update(dk_stock=d["stock"], dk_unit_price="" if d.get("unit_price") is None else d["unit_price"],
                   dk_pn=d.get("pn", ""), lifecycle=d.get("lifecycle", ""),
                   lead_weeks=d.get("lead_weeks", ""), dk_checked=d.get("checked", ""))
    dstock = d["stock"] if d else None
    out["route"] = route_for(hand, jstock, dstock, buy)
    out["risk"] = risk_for(out["lifecycle"], dstock, need)
    out["at_risk"] = "at risk" if out["risk"] else ""
    notes = []
    if not lcsc:
        notes.append("not in the JLC library (no LCSC number)")
    elif j is None:
        notes.append("LCSC number not in the JLC database")
    if not term and not lcsc:
        notes.append("part not named yet in final_parts.csv")
    elif d is None and out["route"] in ("needs-replacement", "digikey-direct"):
        notes.append("no DigiKey answer cached")
    if out["route"] == "needs-replacement":
        out["candidates"] = candidates(row, watch) or ""
        if not out["candidates"]:
            notes.append("no candidate in parts/watch.csv")
    out["note"] = "; ".join(notes)
    return out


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
        stock = int(res["dk_stock"] or 0) if res["dk_match"] == "exact" else 0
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    import bom
    bom.add_project_arg(ap)
    ap.add_argument("--targets", default="default", help="target set giving board_quantity")
    ap.add_argument("--boards", type=int, default=None, help="override board_quantity")
    ap.add_argument("--parts", type=Path, default=fp.PARTS)
    ap.add_argument("--inventory", type=Path, default=fp.INVENTORY)
    ap.add_argument("--spares", type=Path, default=SPARES)
    ap.add_argument("--watch", type=Path, default=WATCH)
    ap.add_argument("--out", type=Path, default=None, help="default: <project>/parts/out/routes.csv")
    ap.add_argument("--cache", type=Path, default=None, help="JLCPCB database cache directory")
    ap.add_argument("--live", action="store_true",
                    help="ask DigiKey (keys in .env) for the lines JLC cannot cover and cache the answer")
    ap.add_argument("--check", action="store_true", help="validate the inputs only; write nothing")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--refresh", action="store_true", help="download the JLCPCB database again")
    g.add_argument("--offline", action="store_true", help="caches only; never touch the network")
    a = ap.parse_args(argv)

    proj = bom.project_from(a)
    board = next((b for b, d in fp.BOARDS.items() if d == proj.dir.name), None)
    if board is None:
        print(f"error: no board in final_parts.csv for {proj.dir.name}", file=sys.stderr)
        return 1
    parts = [r for r in fp.load_parts(a.parts)
             if r["board"] == board and r["fitted"] == "yes" and r["route"]]
    with a.spares.open(newline="") as fh:
        spare_rows = list(csv.DictReader(fh))
    problems = check_spares(spare_rows, fp.load_parts(a.parts))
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
    inv: dict[str, int] = {}
    for r in fp.load_inventory(a.inventory):
        if r.get("lcsc", "").strip():
            inv[r["lcsc"].strip()] = inv.get(r["lcsc"].strip(), 0) + int(r["qty"])
    spares = load_spares(a.spares)
    watch = _load_watch(a.watch, proj.parts_out / "watch.csv")

    recs = []
    for r in parts:
        # JLC first: DigiKey is asked live only for a line JLC cannot cover
        lc = r["lcsc"].strip()
        j = jlc(lc) if lc else None
        stock = (j["stock"] if j else 0) + (inv.get(lc, 0) if lc else 0)
        n = buy_qty(len(fp.split_refs(r["refs"])), boards, spares.get((board, r["chosen_mpn"].strip()), 0))
        short = stock < THIN_FACTOR * n or r["route"] == "hand-solder"
        recs.append(evaluate(r, boards, spares, jlc,
                             lambda term, buy, s=short: look(term, buy, live=s), inv, watch, db_date))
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
    return 0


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
